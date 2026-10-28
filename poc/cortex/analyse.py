"""L'analyse grammaticale et son cache sur disque.

Seul module qui connaît spaCy. Il rend des `Mot` (voir `extraction.py`), ce qui
permet de changer d'analyseur sans toucher à la logique d'extraction.

**Trois choix de stack, avec leur raison :**

1. **spaCy `en_core_web_lg`.** Stanza est réputé plus précis mais environ dix
   fois plus lent : 30 h au lieu de 1,7 h sur ce corpus. Disqualifiant.
2. **Reconnaissance d'entités désactivée.** Mesuré : 11 571 → 15 863 mots/s,
   soit 37 % de gain sur un composant qu'on n'utilise pas.
3. **Parallélisation de spaCy désactivée** (`n_process=1`). La nôtre est déjà
   mesurée et réglée ; deux niveaux se marcheraient dessus.

**Le corpus analysé** est un fichier de travail, **pas un composant du système**.
Il n'existe qu'entre l'analyse et le comptage :

    corpus texte -> [analyse] -> corpus analysé -> [comptage] -> graphe
                      2,2 h         21 Go            6 min

Il existe parce que le comptage fait deux passes — une pour le vocabulaire, une
pour les arêtes — et que ré-analyser coûterait deux fois 2,2 h. Il rend surtout
le recalibrage praticable : changer le seuil de récurrence ou la table des rôles
coûte 6 minutes au lieu d'une demi-journée.

**À ne pas confondre avec la mémoire courte durée du projet**, qui est une
couche de superposition au-dessus du savoir, active pendant qu'on interroge le
système. Le corpus analysé, lui, n'existe qu'à la construction et le système en
marche ne le voit jamais. (Le terme « cache » a d'abord été employé ici par
erreur — il appartient à l'architecture, pas à l'outillage de build.)

**Il stocke les traits morphologiques.** Ils ne servent pas à construire le
graphe — les traits vont dans le chemin, pas dans le savoir (3bis.3) — mais les
omettre reviendrait à parier qu'on ne reconstruira jamais un chemin depuis le
corpus. Le pari coûte 7 Go s'il est perdu ; le regagner coûte 2,2 h.
"""

from __future__ import annotations

import gzip
from pathlib import Path
from typing import Iterable, Iterator

from .extraction import Mot

MODELE = "en_core_web_lg"
DESACTIVES = ["ner", "senter"]

# Un document par ligne, un mot par champ séparé par une espace, six attributs
# séparés par « | ». Format texte compressé plutôt que binaire : le gzip ramène
# ~20 octets par mot à ~4, soit moins qu'un format binaire non compressé, et il
# reste lisible en cas de doute.
SEPARATEUR_MOT = " "
SEPARATEUR_CHAMP = "|"

_NLP = None


def analyseur():
    """Charge le modèle une fois par processus."""
    global _NLP
    if _NLP is None:
        import spacy

        _NLP = spacy.load(MODELE, disable=DESACTIVES)
    return _NLP


def _prefixe(jeton) -> str:
    """Le mot outil qui introduit un mot et décide de son rôle.

    Deux familles, même mécanisme :

    - **une préposition**, pour un complément : « in the kitchen » est un lieu,
      « with a knife » un instrument ;
    - **un marqueur de subordination ou de coordination**, pour une proposition :
      « **pendant qu**'il chante » est simultané, « **si** il pleut » est une
      condition, « **puis** il dort » est une séquence.

    Sans le marqueur, trois relations très différentes produisent la même arête
    et **la phrase cesse d'être reconstituable** : on sait que deux actions sont
    liées, on ne sait plus comment.

    Le mot outil disparaît ensuite — consommé par l'extraction, pas supprimé par
    une liste.
    """
    if jeton.dep_ in ("advcl", "acl", "conj", "dep", "relcl"):
        for enfant in jeton.children:
            if enfant.dep_ in ("mark", "cc", "advmod") and enfant.pos_ in (
                    "SCONJ", "CCONJ", "ADV", "ADP"):
                return enfant.lemma_.lower()
        return ""
    if jeton.dep_ != "pobj":
        return ""
    if jeton.head.dep_ == "agent":
        # Le « par » d'un passif porte la relation `agent`, pas `prep`. Marqué à
        # part pour que `role()` rende « agent » et non un rôle de préposition.
        return "\x00agent"
    if jeton.head.dep_ == "prep":
        return jeton.head.lemma_.lower()
    return ""


def _convertir(doc) -> list[Mot]:
    """Un document analysé en liste de `Mot`, ponctuation retirée.

    **Les indices de gouverneur sont recalculés.** C'est le point délicat :
    l'analyseur numérote les mots dans le document complet, ponctuation
    comprise. Retirer la ponctuation sans renuméroter décale tous les indices
    qui la suivent — chaque virgule fait pointer les gouverneurs un cran trop
    loin, et les triplets deviennent faux **sans qu'aucune erreur ne se
    déclenche**. Une phrase se terminant par un point restait juste par hasard,
    ce qui rend le défaut d'autant plus facile à manquer.

    Un gouverneur qui était lui-même de la ponctuation devient une racine :
    il n'y a rien de sensé vers quoi le rediriger.
    """
    gardes = [j for j in doc if not j.is_space and not j.is_punct]
    nouvel_indice = {j.i: n for n, j in enumerate(gardes)}
    return [
        Mot(
            forme=j.text,
            base=j.lemma_.lower(),
            categorie=j.pos_,
            relation=j.dep_,
            gouverneur=-1 if j.head.i == j.i else nouvel_indice.get(j.head.i, -1),
            traits=str(j.morph),
            prefixe=_prefixe(j),
        )
        for j in gardes
    ]


# Longueur maximale d'un morceau soumis à l'analyseur, en caractères.
#
# **Ce n'est pas un réglage de confort : sans lui la machine sature.** Le parseur
# de dépendances alloue de la mémoire proportionnellement à la longueur du
# document, de l'ordre du gigaoctet par tranche de 100 000 caractères. Or les
# articles de Wikipédia vont jusqu'à 435 000 caractères — un seul suffit à faire
# tomber un processus, et seize processus qui en rencontrent ensemble font
# tomber la machine. Constaté en vrai : saturation mémoire et redémarrage.
#
# Le découpage est **sans perte pour ce qu'on en fait** : il coupe entre deux
# phrases, et aucune relation syntaxique ne traverse une frontière de phrase.
LONGUEUR_MAX = 40_000

# Nombre de documents traités ensemble. Petit exprès : la mémoire d'un lot est
# la somme de ses documents, et un lot de 64 gros articles suffit à saturer.
LOT = 16

# Budget de caractères d'un lot, en plus du nombre de morceaux. **C'est lui qui borne la mémoire d'un ouvrier.** Mesuré le
# 25 octobre 2026 sur les 200 articles les plus longs des 20 000 premiers de Wikipédia anglais (82 000 caractères en moyenne,
# donc des morceaux de 40 000) : avec 16 morceaux par lot (640 000 caractères), le pic de mémoire résidente d'un ouvrier monte à
# 3 040 Mo contre 1 260 Mo après le chargement du modèle ; avec 4 morceaux (160 000 caractères), 1 800 Mo ; la vitesse est la même
# (39 s contre 38 s pour 25 articles). Le vocabulaire (`nlp.vocab.strings`, qui garde chaque chaîne vue) ne pèse rien en
# comparaison : +214 000 chaînes et +0 Mo de RSS après 20 000 articles de Wikipédia simplifié. Un ouvrier qui a traité un lot de
# 16 longs morceaux garde ce pic (glibc ne rend pas toujours la mémoire) : c'est la croissance 1,3 → 2,5 Go observée après une heure.
# Avec ce budget, un lot de courts documents compte toujours jusqu'à `LOT` morceaux, et un lot de longs morceaux s'arrête avant.
CARACTERES_PAR_LOT = 100_000


def _morceaux(texte: str, maximum: int = LONGUEUR_MAX) -> Iterator[str]:
    """Découpe un document trop long, sur des frontières de phrase."""
    if len(texte) <= maximum:
        yield texte
        return
    debut = 0
    while debut < len(texte):
        fin = min(debut + maximum, len(texte))
        if fin < len(texte):
            # On recule jusqu'à la dernière fin de phrase, pour ne pas couper au
            # milieu d'une construction. Si aucune n'est trouvée dans la moitié
            # basse du morceau, on coupe net — un texte sans ponctuation sur
            # 20 000 caractères n'a de toute façon pas de structure à préserver.
            coupe = texte.rfind(". ", debut + maximum // 2, fin)
            if coupe > 0:
                fin = coupe + 1
        yield texte[debut:fin]
        debut = fin


def _lots(documents: Iterable[str], lot: int, caracteres_par_lot: int) -> Iterator[list[tuple[str, int]]]:
    """Les morceaux à analyser, groupés en lots d'au plus `lot` morceaux et `caracteres_par_lot` caractères.

    Exemple : avec `lot` 16 et 100 000 caractères, seize articles de 2 000 caractères font un lot ; trois morceaux de 40 000 font un
    lot de deux (80 000) puis un lot d'un seul. Un morceau plus long que le budget part seul dans son lot.
    Ce qu'elle fait : parcourt les documents dans l'ordre, découpe les trop longs (`_morceaux`), accumule `(morceau, numéro du
    document)` et rend le lot courant dès que le morceau suivant dépasserait l'un des deux plafonds.
    """
    lot_courant: list[tuple[str, int]] = []
    taille = 0
    for n, texte in enumerate(documents):
        for morceau in _morceaux(texte):
            if lot_courant and (len(lot_courant) >= lot or taille + len(morceau) > caracteres_par_lot):
                yield lot_courant
                lot_courant, taille = [], 0
            lot_courant.append((morceau, n))
            taille += len(morceau)
    if lot_courant:
        yield lot_courant


def analyser(documents: Iterable[str], lot: int = LOT, caracteres_par_lot: int = CARACTERES_PAR_LOT) -> Iterator[list[Mot]]:
    """Analyse une suite de documents. Rend une liste de `Mot` par document.

    Un document trop long est découpé, analysé par morceaux, puis recollé : la
    sortie reste **un document en entrée, un en sortie**. Les indices de
    gouverneur sont décalés à la jonction pour rester cohérents, et les mots à
    cheval sur une frontière deviennent des racines — c'est le comportement
    correct, ils n'ont plus de gouverneur dans leur morceau.

    Les morceaux sont soumis à l'analyseur par lots bornés en nombre (`lot`) ET en caractères (`caracteres_par_lot`, voir
    `CARACTERES_PAR_LOT`) : la mémoire d'un lot est proportionnelle à ses caractères, pas à son nombre de documents.
    """
    nlp = analyseur()

    courant, mots = None, []
    for lot_morceaux in _lots(documents, lot, caracteres_par_lot):
        for doc, n in nlp.pipe(lot_morceaux, batch_size=len(lot_morceaux), n_process=1, as_tuples=True):
            if courant is not None and n != courant:
                yield mots
                mots = []
            courant = n
            decalage = len(mots)
            for m in _convertir(doc):
                mots.append(m if m.gouverneur < 0 else Mot(
                    forme=m.forme, base=m.base, categorie=m.categorie,
                    relation=m.relation, gouverneur=m.gouverneur + decalage,
                    traits=m.traits, prefixe=m.prefixe,
                ))
    if courant is not None:
        yield mots


# --- Le cache ----------------------------------------------------------

def _encoder(mots: list[Mot]) -> str:
    """Un document en une ligne, sept champs par mot (six avant le 25 octobre 2026 : les anciennes parts se relisent).

    **Les traits sont réécrits avec une virgule.** L'analyseur les sépare par
    « | » — le même caractère que nos champs. Sans substitution, un mot fléchi
    produit sept champs au lieu de six, le décodeur le rejette, et **tous les
    indices de gouverneur qui suivent sont décalés**. Aucune erreur n'est levée :
    seulement des triplets faux. Mesuré : sept mots encodés, quatre décodés.
    """
    return SEPARATEUR_MOT.join(
        SEPARATEUR_CHAMP.join((
            m.base.replace(SEPARATEUR_CHAMP, "").replace(SEPARATEUR_MOT, ""),
            m.categorie,
            m.relation,
            str(m.gouverneur),
            m.prefixe,
            m.traits.replace(SEPARATEUR_CHAMP, ","),
            # septième champ (25 octobre 2026) : la forme écrite en minuscules, vide quand elle est égale à la base. Sans elle,
            # « Destinies » relu du cache est « destiny », et le titre « Tangled Destinies » n'est jamais retrouvé dans la phrase.
            "" if m.forme.lower() == m.base else m.forme.lower().replace(SEPARATEUR_CHAMP, "").replace(SEPARATEUR_MOT, ""),
        ))
        for m in mots
    )


def _decoder(ligne: str) -> list[Mot]:
    """L'inverse. Un mot qui ne se décode pas est **une erreur, pas un saut**.

    Sauter silencieusement un mot décale tous les indices suivants. Mieux vaut
    une racine isolée qu'un gouverneur qui pointe sur le mauvais mot.
    """
    mots = []
    for brut in ligne.rstrip("\n").split(SEPARATEUR_MOT):
        if not brut:
            continue
        # maxsplit : un trait resté avec un « | » ne casse plus le découpage,
        # il finit simplement dans le dernier champ.
        champs = brut.split(SEPARATEUR_CHAMP, 6)
        if len(champs) not in (6, 7):
            mots.append(Mot(forme="", base="", categorie="X",
                            relation="dep", gouverneur=-1))
            continue
        base, categorie, relation, gouverneur, prefixe, traits = champs[:6]
        forme = champs[6] if len(champs) == 7 and champs[6] else base   # les parts d'avant le septième champ : la forme est la base
        # positionnel, dans l'ordre des champs de `Mot` (forme, base, categorie, relation, gouverneur, traits, prefixe) : 280 ns
        # au lieu de 560 par mots-clés ; la relecture d'une part est faite de ces constructions (second audit §1.2).
        mots.append(Mot(forme, base, categorie, relation, int(gouverneur), traits, prefixe))
    return mots


def ecrire_analyse(documents: Iterable[str], chemin: Path, lot: int = LOT) -> int:
    """Analyse et écrit le corpus analysé. Rend le nombre de documents.

    **L'écriture est atomique** : on écrit dans un fichier provisoire, on le
    renomme à la fin. Le renommage est indivisible, donc une part présente sur
    le disque est forcément complète.

    Sans ça, un processus tué pendant l'écriture laisse un fichier tronqué que
    la reprise saute en le croyant bon : les documents de cette part sont perdus
    **sans que rien ne le signale**. C'est exactement ce qui s'est produit — deux
    arrêts pour ajuster le nombre de processus ont laissé des parts incomplètes.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    provisoire = chemin.with_suffix(".partiel")
    n = 0
    with gzip.open(provisoire, "wt", encoding="utf-8", compresslevel=1) as f:
        for mots in analyser(documents, lot):
            f.write(_encoder(mots))
            f.write("\n")
            n += 1
    provisoire.replace(chemin)
    return n


def part_valide(chemin: Path) -> bool:
    """Une part est-elle lisible de bout en bout ?

    Protège contre les parts écrites avant l'écriture atomique. Une part
    tronquée lève une erreur à la lecture ; on la détecte ici plutôt qu'au
    milieu du comptage, où elle ferait tout échouer.
    """
    try:
        with gzip.open(chemin, "rb") as f:
            while f.read(1 << 20):
                pass
        return True
    except (OSError, EOFError):
        return False


def lire_analyse(chemin: Path) -> Iterator[list[Mot]]:
    """Relit un corpus analysé. 21x plus rapide que ré-analyser. Lit la forme binaire de la part (`cortex.parts_binaires`, à côté dans
    `binaire/`) si elle existe et vient de cette part telle qu'elle est ; sinon le texte gzip. Les documents sont les mêmes."""
    from cortex.parts_binaires import chemin_binaire_valide, lire_binaire
    binaire = chemin_binaire_valide(Path(chemin))
    if binaire is not None:
        yield from lire_binaire(binaire)
        return
    yield from lire_analyse_texte(chemin)


def lire_analyse_texte(chemin: Path) -> Iterator[list[Mot]]:
    """Relit une part d'analyse dans sa forme texte (gzip), la forme d'origine."""
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        for ligne in f:
            yield _decoder(ligne)
