"""Normalisation du texte — support des étapes 3.1 et 3.2 de SPEC-POC.md.

Les trois décisions ouvertes de 3.1.2 (casse, lemmatisation, filtrage) sont des
paramètres réglables, pas des choix figés : l'étape 3.3 doit pouvoir comparer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Mots de liaison — liste fermée (5.6.4). Retirés avant tout comptage, sinon ils
# co-occurrent avec tout et saturent le graphe.
MOTS_DE_LIAISON: frozenset[str] = frozenset("""
the of and to in a is that it for on as with was by at from or an be this which
are were has have had but not they you we he she his her its their our your my me
him them us who whom whose what when where why how all any both each few more most
other some such no nor only own same so than too very can will just should now
into out up down over under again further then once here there about above below
between through during before after against off out under while do does did doing
been being am if because until unless although though whether either neither
these those i one two three also may might must shall would could ought
re ve ll st nd rd th etc ie eg vs per via upon among within without across
""".split())

MOT_RE = re.compile(r"[a-z]{2,}")

# Même découpage, mais sur le texte non converti : sert à savoir si une forme
# porte une majuscule. C'est le seul moyen de reconnaître un nom propre, et donc
# de ne pas transformer « Kansas » en « kansa » (voir `construire_lemmatiseur`).
MOT_CASSE_RE = re.compile(r"[A-Za-z]{2,}")

# Au-delà de cette proportion d'occurrences en majuscule, une forme est tenue
# pour un nom propre. Un nom commun n'atteint jamais ce taux : il ne porte la
# majuscule qu'en début de phrase, ce qui plafonne autour de 10 à 20 %.
PART_MAJUSCULE_NOM_PROPRE = 0.80

# Pour une forme majoritairement capitalisée, la base doit atteindre cette part
# de sa fréquence pour qu'on accepte la fusion. Sépare « References » (base
# `reference` à 3,5 %, donc vrai pluriel) de « United » (base `unite` à 0,5 %,
# donc nom propre dans ce corpus).
RATIO_BASE_NOM_PROPRE = 0.02

# Formes irrégulières — les règles de suffixe ci-dessous ne peuvent pas les traiter.
IRREGULIERS: dict[str, str] = {
    "men": "man", "women": "woman", "children": "child", "people": "person",
    "teeth": "tooth", "feet": "foot", "mice": "mouse", "geese": "goose",
    "lives": "life", "knives": "knife", "wives": "wife", "leaves": "leaf",
    "wolves": "wolf", "halves": "half", "shelves": "shelf", "thieves": "thief",
    "went": "go", "gone": "go", "goes": "go", "going": "go",
    "made": "make", "making": "make", "makes": "make",
    "said": "say", "saying": "say", "says": "say",
    "took": "take", "taken": "take", "taking": "take", "takes": "take",
    "came": "come", "coming": "come", "comes": "come",
    "saw": "see", "seen": "see", "seeing": "see", "sees": "see",
    "knew": "know", "known": "know", "knowing": "know", "knows": "know",
    "gave": "give", "given": "give", "giving": "give", "gives": "give",
    "found": "find", "finding": "find", "finds": "find",
    "thought": "think", "thinking": "think", "thinks": "think",
    "became": "become", "becoming": "become", "becomes": "become",
    "left": "leave", "leaving": "leave", "leaves_v": "leave",
    "held": "hold", "holding": "hold", "holds": "hold",
    "brought": "bring", "bringing": "bring", "brings": "bring",
    "wrote": "write", "written": "write", "writing": "write", "writes": "write",
    "built": "build", "building": "build", "builds": "build",
    "lost": "lose", "losing": "lose", "loses": "lose",
    "sold": "sell", "selling": "sell", "sells": "sell",
    "told": "tell", "telling": "tell", "tells": "tell",
    "felt": "feel", "feeling": "feel", "feels": "feel",
    "kept": "keep", "keeping": "keep", "keeps": "keep",
    "began": "begin", "begun": "begin", "beginning": "begin", "begins": "begin",
    "ran": "run", "running": "run", "runs": "run",
    "used": "use", "using": "use", "uses": "use",
    "better": "good", "best": "good", "worse": "bad", "worst": "bad",
}

# Mots courts qui ne doivent jamais être raccourcis par les règles de suffixe.
_PROTEGES: frozenset[str] = frozenset("""
his its was has does goes gas bus class glass less mass pass press process
news series species analysis basis crisis thesis focus status virus census
this yes gods
""".split())


def lemmatiser(mot: str) -> tuple[str, bool]:
    """Ramène une forme fléchie à sa forme de base.

    Rend `(candidat, elision)`. `elision` dit que la règle a coupé un suffixe
    **devant lequel l'anglais fait tomber un « e » final** — c'est le cas de
    `-ed` et `-ing`, jamais du pluriel `-s`.

    Cette distinction est ce qui sépare `united` de `units` :

    - `united` vient de `unite` (le « e » est tombé devant `-ed`) ;
    - `units` vient de `unit` (rien n'est tombé).

    La règle de suffixe produit `unit` dans les deux cas. Seul le drapeau permet
    ensuite de préférer `unite` pour le premier et `unit` pour le second.

    Point ouvert n°3 de SPEC-POC.md.
    """
    if mot in IRREGULIERS:
        return IRREGULIERS[mot], False
    if mot in _PROTEGES or len(mot) <= 3:
        return mot, False

    # Pluriels et 3e personne du singulier : aucune élision.
    if mot.endswith("ies") and len(mot) > 4:
        return mot[:-3] + "y", False
    if mot.endswith(("ses", "xes", "zes", "ches", "shes")):
        return mot[:-2], False
    if mot.endswith("s") and not mot.endswith(("ss", "us", "is")):
        return mot[:-1], False

    # Participes et gérondifs : le « e » de la base a pu tomber.
    if mot.endswith("ing") and len(mot) > 5:
        base = mot[:-3]
        if len(base) > 2 and base[-1] == base[-2] and base[-1] not in "lsz":
            return base[:-1], False    # running -> run, la consonne était doublée
        return base, True              # creating -> create, uniting -> unite
    if mot.endswith("ed") and len(mot) > 4:
        base = mot[:-2]
        if len(base) > 2 and base[-1] == base[-2] and base[-1] not in "lsz":
            return base[:-1], False    # stopped -> stop
        if base.endswith("i"):
            return base[:-1] + "y", False   # studied -> study
        return base, True              # created -> create, united -> unite

    return mot, False


@dataclass(frozen=True, slots=True)
class Reglages:
    """Les trois décisions ouvertes de 3.1.2, rendues comparables."""

    minuscules: bool = True
    lemmatiser: bool = True
    filtrer_liaison: bool = True
    longueur_min: int = 3

    def nom(self) -> str:
        """Identifiant court, pour nommer les graphes produits et les comparer."""
        return (
            f"min{int(self.minuscules)}"
            f"_lem{int(self.lemmatiser)}"
            f"_fil{int(self.filtrer_liaison)}"
            f"_len{self.longueur_min}"
        )


DEFAUT = Reglages()


def construire_lemmatiseur(
    freqs_brutes: dict[str, int],
    majuscules: dict[str, int] | None = None,
    ratio_min: float = 0.001,
) -> dict[str, str]:
    """Construit la table de lemmatisation à partir des fréquences observées.

    Les règles de suffixe seules produisent des mots qui n'existent pas :
    « bottling » donne « bottl », « including » donne « includ ». Le corpus, lui,
    contient « bottle » et « include ».

    **La garde est une comparaison de fréquences, pas un test d'existence.**
    Première version : « la forme candidate existe-t-elle au moins 3 fois ». Ça
    marche sur 12 millions de mots ; sur 1,8 **milliard**, n'importe quelle suite
    de lettres apparaît trois fois et la garde ne garde plus rien. Constaté en
    vrai : `released/releases/releasing` fusionnaient vers `releas`, devenu la
    94ᵉ notion du graphe.

    Le principe qui remplace le test d'existence : **un lemme n'est jamais
    beaucoup plus rare que la forme fléchie dont il vient.** Si `release` apparaît
    400 000 fois et `releas` 200 fois, `releas` n'est pas un lemme, c'est un
    déchet. On exige donc que la candidate atteigne une fraction de la fréquence
    de la forme de départ, sinon on ne fusionne pas.

    **Le seuil est très bas — un millième — et c'est voulu.** Il ne sert qu'à
    écarter le déchet, pas à arbitrer entre deux mots plausibles. Un seuil élevé
    casserait des fusions légitimes : dans Wikipédia, « References » et
    « External links » sont des titres de section, donc le pluriel y est **plus
    fréquent que le singulier**, et exiger 20 % empêcherait
    `references → reference`.

    **L'ordre d'essai vient du drapeau d'élision**, pas de la fréquence :
    pour `-ed` et `-ing` on tente d'abord la forme en « e », pour le pluriel on
    tente d'abord la base nue. C'est ce qui donne `united → unite` et
    `units → unit` à partir du même candidat brut.
    """
    majuscules = majuscules or {}
    # Un lemme plausible ne peut pas être ultra-rare dans l'absolu. Le plancher
    # suit la taille du corpus : dix millionièmes du total, soit ~180 occurrences
    # sur Wikipédia anglais.
    plancher_absolu = sum(freqs_brutes.values()) / 1e7
    table: dict[str, str] = {}
    for forme, n in freqs_brutes.items():
        candidat, elision = lemmatiser(forme)
        if candidat == forme:
            table[forme] = forme
            continue

        essais = [candidat]
        if not candidat.endswith("e"):
            essais.append(candidat + "e")
            if elision:
                essais.reverse()       # united -> unite avant unit

        # Deux signaux, dont aucun ne suffit seul — mesuré sur Wikipédia :
        #
        #   kansas  100,0 % maj.   base kansa      0,0023   nom propre
        #   united   98,9 % maj.   base unite      0,0054   nom propre ici
        #   states   86,7 % maj.   base state      1,08     vrai pluriel
        #   refs     98,3 % maj.   base reference  0,035    vrai pluriel
        #
        # La majuscule seule classe `references` comme nom propre — il est
        # capitalisé parce que c'est un titre de section, pas parce qu'il en est
        # un. La fréquence seule ne sépare pas `united` de `paris`, leurs ratios
        # se chevauchent. Ensemble ils tranchent : un nom propre est écrit en
        # majuscule **et** sa base est quasi inexistante.
        tres_capitalise = n and majuscules.get(forme, 0) / n >= PART_MAJUSCULE_NOM_PROPRE

        if tres_capitalise:
            # Le test strict porte sur le **seul** candidat préféré. S'il échoue,
            # la forme est un nom propre et on n'y touche pas — on ne se rabat
            # pas sur le candidat suivant. Sans cette règle, `united` échoue sur
            # `unite` puis retombe sur `unit`, ce qui est précisément l'erreur
            # qu'on cherchait à supprimer.
            prefere = essais[0]
            if freqs_brutes.get(prefere, 0) >= n * RATIO_BASE_NOM_PROPRE:
                table[forme] = prefere
            else:
                table[forme] = forme
            continue

        table[forme] = forme
        for essai in essais:
            frequence = freqs_brutes.get(essai, 0)
            # Deux planchers. Le relatif écarte les candidats bien plus rares que
            # la forme dont ils viennent. L'absolu écarte ce qu'une forme source
            # rare laisserait passer : `includs` est rare, donc son plancher
            # relatif est presque nul, et `includ` (39 occurrences sur 1,8
            # milliard de mots) suffirait à passer.
            if frequence >= n * ratio_min and frequence >= plancher_absolu:
                table[forme] = essai
                break
    return table


def mots(
    texte: str,
    reglages: Reglages = DEFAUT,
    table: dict[str, str] | None = None,
) -> list[str]:
    """Transforme un texte brut en suite de notions candidates.

    C'est le seul point d'entrée : le corpus et les questions posées au système
    doivent passer exactement par ici (étape 3.4), sinon les mots de la question
    ne retombent pas sur les nœuds du graphe.

    Sans `table`, les formes sont rendues brutes — c'est ce que fait la première
    passe, dont les comptages servent justement à construire la table.
    """
    source = texte.lower() if reglages.minuscules else texte
    sortie: list[str] = []
    for brut in MOT_RE.findall(source):
        if reglages.filtrer_liaison and brut in MOTS_DE_LIAISON:
            continue
        mot = table.get(brut, brut) if table is not None else brut
        if len(mot) < reglages.longueur_min:
            continue
        # La lemmatisation peut retomber sur un mot de liaison : « goes » -> « go ».
        if reglages.filtrer_liaison and mot in MOTS_DE_LIAISON:
            continue
        sortie.append(mot)
    return sortie
