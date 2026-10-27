"""La parenté dans l'ingestion : père, mère, conjoint, frère et sœur comme événements entre deux personnes (correction de l'extracteur, §7.4).

À quoi ça sert : l'extracteur du POC relie chaque mot à son gouverneur grammatical. Sur « He is the son of actress Małgorzata Braunek
and director Andrzej Żuławski » (article « Xawery Żuławski »), il écrit `xawery żuławski →identite→ son` et `son →possession→
małgorzata braunek`. Le mot « son » est UNE notion pour tout le corpus : des milliers de fils y passent, le chemin Żuławski → son →
Braunek ne vaut rien, et la mesure de couverture donne 6 % pour « father », 2 % pour « mother », 8 % pour « spouse ». Ici, la même
phrase donne deux événements qui ne contiennent que les deux personnes :

    parent{enfant: xawery żuławski, mere: małgorzata braunek}
    parent{enfant: xawery żuławski, pere: andrzej żuławski}

Les formats des événements sont fixés (un lecteur les relit avec exactement ces noms) :
- `parent` : parties `enfant` et `pere` / `mere` / `parent` (quand le sexe du parent est inconnu) ;
- `conjoint` : deux parties `epoux` ;
- `frere_soeur` : deux parties `membre`.

Les formes reconnues, chacune sur une phrase réelle du jeu 2Wiki :
1. **« X is/was the son/daughter/child of Y and Z »** (la forme de loin la plus fréquente) — le nom de parenté est l'attribut d'une
   copule, ou une apposition (« was an Ottoman prince, the son of Sultan Abdülaziz and his first wife Dürrünev Kadın ») ; les parents
   sont le complément « of » et ce qui lui est coordonné. Le sexe d'un parent vient du titre qui le précède (« actress », « King »,
   « Queen »), ou de « his wife Z » / « her husband Z » ; quand un seul des deux parents est connu, l'autre est de l'autre sexe.
   « his wife Z » à côté de « son of Y » donne aussi `conjoint{epoux: Y, epoux: Z}` (le « his » renvoie à Y, pas au titre).
2. **« his/her father/mother (was) Y »**, **« X's father, Y, »** — le nom de parenté a un possesseur ; le parent est l'attribut de la
   copule ou l'apposition : « His father was Charles François de Virot de Sombreuil », « his mother Mary was hospitalized ».
3. **« X is the father/mother of Y »** — la relation inverse : « the father of film editor David Bretherton ».
4. **« his son/daughter Y »**, **« X's son Y »** — « His parent Elvira Notari and Nicola Notari » ; le sexe du parent vient du pronom
   (« his » → père, « her » → mère), sinon `parent`.
5. **« X married Y »**, **« X was married to Y »**, **« X is the wife/husband/widow/consort of Y »**, **« his wife Y »**, **« her
   marriage to Y »** → `conjoint`.
6. **« X was a brother/sister of Y »**, **« his brother Y »**, **« X was Y's younger brother »** → `frere_soeur`.

Le nom du parent : les noms des nobles sont des désignations (« Leopold I, Prince of Anhalt-Dessau », « Louis X of France ») que la
fusion des noms propres coupe au « of » ou absorbe à moitié (« leopold i prince » puis « anhalt dessau »). Le parent est écrit sous
plusieurs formes (`designations`) : la suite des mots de sa désignation (« leopold i prince of anhalt dessau »), la même sans les mots
outils (« leopold i prince anhalt dessau » — la forme que la mesure obtient par les lemmes), avec et sans le titre qui suit le nom
(« Richard Trench, 2nd Earl of Clancarty »), et chacune sans le titre de tête (« edward iv of england » pour « King Edward IV of
England »). Un événement par forme : les formes sont des alias d'une même personne, à relire comme tels.
"""

from __future__ import annotations

import os
import re
import sys

from cortex.comptage import correction_active
from cortex.extraction import Mot
from ingestion.dates import OEUVRES, ROLE_ALIAS, est_date
from ingestion.entites import PROFESSIONS, forme_du_titre
from ingestion.vers_takalaya import inscrire_regle

ENFANTS = {"son", "daughter", "child", "stepson", "stepdaughter"}
PARENTS = {"father": "pere", "mother": "mere", "parent": "parent"}
CONJOINTS = {"wife": "mere", "consort": "mere", "widow": "mere", "husband": "pere", "widower": "pere", "spouse": "parent"}
# Dans « daughter of King Pelagius and his queen, Gaudiosa », « daughter of Emperor Pedro I and his mistress, Domitila » : la compagne du père,
# nommée dans la filiation, est la mère. Pas des mots de parenté ailleurs (« X was the queen of Y » n'est pas un mariage à coup sûr).
COMPAGNES_DU_PERE = frozenset({"queen", "mistress", "concubine", "khatun"})
COMPAGNES_AJOUTEES = frozenset({"empress"})   # « daughter of Byzantine emperor Justin II and his empress Sophia » (PLAN §8.15, `mere_par_mariage`)
# « a son of George XII … by his second marriage to Mariam Tsitsishvili » : le « by » mène au mariage, le mariage à la mère
MOTS_DU_MARIAGE = frozenset({"marriage", "union", "relationship", "liaison"})
FRATRIE = {"brother", "sister", "sibling", "twin"}
MOTS_PARENTE = ENFANTS | set(PARENTS) | set(CONJOINTS) | FRATRIE
VERBES_MARIAGE = {"marry", "wed"}
# les titres qui disent le sexe d'une personne : devant son nom (« King Edward IV », « actress Małgorzata Braunek »)
TITRES_MASCULINS = {"king", "emperor", "prince", "duke", "count", "earl", "baron", "sultan", "tsar", "tzar", "czar", "lord", "sir", "margrave",
                    "viscount", "marquess", "marquis", "pharaoh", "khan", "shah", "maharaja", "raja", "actor", "mr", "mr.", "archduke",
                    "landgrave", "elector", "infante", "chancellor", "monsieur", "don", "father", "husband", "widower", "nawab", "emir", "caliph"}
TITRES_FEMININS = {"queen", "empress", "princess", "duchess", "countess", "baroness", "actress", "lady", "dame", "margravine", "viscountess",
                   "marchioness", "heiress", "tsarina", "czarina", "sultana", "rani", "maharani", "infanta", "archduchess", "landgravine",
                   "electress", "mrs", "mrs.", "madame", "mother", "wife", "consort", "widow", "begum"}
TITRES_SEXUES = TITRES_MASCULINS | TITRES_FEMININS
TITRES = TITRES_SEXUES | {"saint", "st.", "st", "dr", "dr.", "general", "captain", "cardinal", "bishop", "pope", "chief", "regent", "burgrave",
                          "governor", "president", "senator", "grand", "crown", "hereditary", "dowager", "baronet", "baronetess", "knight",
                          "esquire", "bt", "bart", "kg", "kb", "palatine", "sovereign", "titular"}   # « Sovereign Countess of Rethel » : un titre, pas une mère
# les mots qui, devant « of », prennent le nom de parenté pour objet : « one of the daughters of », « the eldest of the sons of »
QUANTIFIEURS = {"one", "two", "three", "eldest", "youngest", "elder", "younger", "first", "second", "third", "last", "oldest", "many", "several"}
PREPOSITIONS_LIEU = {"in", "at", "from", "near"}
PARTICULES = {"de", "von", "van", "da", "di", "du", "del", "della", "der", "den", "la", "le", "af", "zu", "y", "e"}
ABREVIATIONS_DE_DATE = {"d.", "b.", "c.", "ca.", "fl.", "bapt.", "d", "b"}   # « (d. after October 1305) », « (b. 1920) »
TITRE = -1   # la « position » conventionnelle du sujet de l'article quand la phrase ne le nomme pas (`_sujet_de`, `_nom_x`)
ORDINAUX = ("1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th", "11th", "12th", "13th", "14th", "15th", "16th", "17th",
            "18th", "19th", "20th")


# ───────────────────────────── le parcours de l'arbre ─────────────────────────────

def _parente(base: str) -> str | None:
    """Le mot de parenté que porte un nom, même fusionné avec son adjectif par les groupes nominaux récurrents : « eldest son » → « son »,
    « first wife » → « wife », « survive child » (« only surviving child ») → « child », « cat » → None.

    Sans ce passage par le dernier mot (la tête d'un groupe nominal anglais), la phrase « She was the only surviving child of Louis X of
    France » ne donnait rien dans l'ingestion réelle : la fusion des groupes avait fait de « surviving child » un seul mot.
    """
    dernier = base.split(" ")[-1]
    return dernier if dernier in MOTS_PARENTE else None


def _normaliser(forme: str) -> str:
    """La forme d'un nom comme `forme_du_titre` l'écrit : le tiret devient une espace (« renée saint- cyr » → « renée saint cyr »)."""
    return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", " ", forme)).strip()


def _enfants(mots: list[Mot], k: int, relations: tuple[str, ...] | None = None) -> list[int]:
    """Les positions des mots gouvernés par `k` (dans l'ordre de la phrase), restreintes à `relations` si données."""
    return [i for i, m in enumerate(mots) if m.gouverneur == k and (relations is None or m.relation in relations)]


def _sous_arbre(mots: list[Mot], k: int) -> list[int]:
    """Toutes les positions dominées par `k`, lui compris, dans l'ordre de la phrase."""
    pris = {k}
    frontiere = [k]
    while frontiere:
        g = frontiere.pop()
        for i, m in enumerate(mots):
            if m.gouverneur == g and i not in pris:
                pris.add(i)
                frontiere.append(i)
    return sorted(pris)


def _pobj_de(mots: list[Mot], prep: int) -> list[int]:
    """Les compléments d'une préposition. Si elle n'en a pas, le mot qui la suit quand il est gouverné par lui-même : la fusion des groupes
    nominaux (`fusionner_groupes_contigus`) laisse « prince wilhelm prussia » (« Prince Wilhelm of Prussia ») sans gouverneur valide — sa
    position pointe sur elle-même — et le « of » qui le précède perd son complément. Palliatif local ; le défaut est dans `entites.py`."""
    pobjs = _enfants(mots, prep, ("pobj",))
    s = prep + 1
    if not pobjs and s < len(mots) and mots[s].gouverneur == s and mots[s].est_notion():
        return [s]
    return pobjs


def _conjoints_de(mots: list[Mot], k: int) -> list[int]:
    """La chaîne des mots coordonnés à `k` (« Y and Z », « Y, Z and W »)."""
    sortie: list[int] = []
    frontiere = [k]
    while frontiere:
        g = frontiere.pop()
        for c in _enfants(mots, g, ("conj",)) + _orphelin_apres_and(mots, g):
            if c not in sortie:
                sortie.append(c)
                frontiere.append(c)
    return sorted(sortie)


def _orphelin_apres_and(mots: list[Mot], g: int) -> list[int]:
    """« … and Juliana of Stolberg » quand « juliana of stolberg » est un groupe fusionné gouverné par lui-même (le défaut de
    `fusionner_groupes_contigus`, voir `_pobj_de`) : le mot auto-gouverné qui suit un « and » placé juste après `g` est son coordonné."""
    s = g + 2
    if s < len(mots) and mots[g + 1].categorie == "CCONJ" and mots[s].gouverneur == s and mots[s].est_notion():
        return [s]
    return []


def _nom_propre(mots: list[Mot], k: int) -> bool:
    """Un nom propre utilisable : pas une date, pas un titre seul (« King », « 3rd Earl »), pas un mot de parenté."""
    m = mots[k]
    if m.categorie != "PROPN" or est_date(m.base) or not m.base or _parente(m.base) is not None:
        return False
    if m.base.endswith("-") or not any(c.isalpha() for c in m.base):   # « half- » (de « half-brother », coupé au tiret), « 2 »
        return False
    if correction_active("noms_au_de") and _nom_d_institution(m.base):
        return False   # « a brother of the Order of St. John of Jerusalem » (un nom fusionné par `entites.fusionner_noms_au_de`) : pas une personne
    # « king france », « king bohemia », « grand duke mecklenburg » (« King of France » fusionné par les groupes connus) : un titre et un
    # royaume, personne — la base écrivait `parent{pere: king france}` et `king france →alias→ france`
    return not all(x in TITRES or x.startswith(ORDINAUX) or x in ("the", "of") or _est_lieu_connu(x) for x in m.base.split(" "))


def _racine(mots: list[Mot], k: int) -> int:
    """La racine de l'arbre (la phrase) qui contient la position `k`."""
    g, vus = k, set()
    while 0 <= mots[g].gouverneur < len(mots) and g not in vus:
        vus.add(g)
        g = mots[g].gouverneur
    return g


def _nom_d_institution(base: str) -> bool:
    """« order of st. john of jerusalem », « university of bergen », « st john's college » : un nom d'établissement, d'ordre ou d'édifice
    (`entites.TETES_A_COMPLEMENT`, en tête ou devant « of »), pas une personne."""
    from ingestion.entites import TETES_A_COMPLEMENT, TETES_APRES_POSSESSIF
    morceaux = base.split(" ")
    return morceaux[0] in TETES_A_COMPLEMENT or any(w in TETES_A_COMPLEMENT and i + 1 < len(morceaux) and morceaux[i + 1] == "of"
                                                    for i, w in enumerate(morceaux)) \
        or any(w.endswith("'s") and i + 1 < len(morceaux) and morceaux[i + 1] in TETES_APRES_POSSESSIF for i, w in enumerate(morceaux))


def _est_personne(mots: list[Mot], k: int) -> bool:
    """Un nom propre qui peut désigner une personne, et pas la suite d'une désignation.

    Exemple : « elizabeth woodville » oui ; « navarre » (un mot, aucun « of » à lui) non — c'est la suite de « King of France and » ;
    « margaret » suivi de « of Burgundy » oui ; « dillon » précédé des composants « Robert A. » oui ; « 3rd earl » non.
    """
    if not _nom_propre(mots, k):
        return False
    if len(mots[k].base.split(" ")) >= 2:
        return True
    # un seul mot : une personne s'il porte son propre « of » (« Margaret of Burgundy »), un titre ou un prénom devant lui, ou une
    # épithète derrière lui (« Edward the Elder »)
    if any(mots[p].base == "of" for p in _enfants(mots, k, ("prep",))):
        return True
    if _epithete(mots, k) is not None:
        return True
    return any(mots[c].base in TITRES or mots[c].categorie == "PROPN" for c in _enfants(mots, k, ("compound", "amod", "nmod")))


def _epithete(mots: list[Mot], k: int) -> int | None:
    """« Edward the Elder », « Yaroslav the Wise », « Charles the Bald » : la position de l'épithète qui suit le nom `k` (« the » puis un
    seul mot, nom propre ou adjectif, sans complément), où que l'analyse l'ait accrochée (« the Elder » apposé à « son » dans « the son of
    Edward the Elder and his third wife »), ou `None`."""
    if k + 2 >= len(mots) or mots[k + 1].base != "the" or mots[k + 1].categorie != "DET" or mots[k + 1].gouverneur != k + 2:
        return None
    e = mots[k + 2]
    if e.categorie not in ("PROPN", "ADJ") or " " in e.base or _parente(e.base) is not None or est_date(e.base) or e.base in TITRES:
        return None
    if _enfants(mots, k + 2, ("prep", "compound")):
        return None
    return k + 2


def _morceau_du_titre(mots: list[Mot], x: int, titre: str | None) -> bool:
    """« Yuen » dans l'article « Yuen Woo-ping », « Trench » dans « William Trench, 3rd Earl of Clancarty » : un morceau du titre."""
    if not titre:
        return False
    forme = forme_du_titre(titre)
    morceaux = _normaliser(mots[x].base).split(" ")
    if not any(w not in TITRES and not w.startswith(ORDINAUX) for w in morceaux):   # « lord » seul (« the 11th Lord's son ») ne vaut pas
        return False
    if x == 0 and forme and mots[0].categorie == "PROPN" and morceaux[0] == forme.split(" ")[0] and morceaux[0] not in TITRES:
        return True   # « Hugh of Nesle (d. after 1305), son of … » dans l'article « Hugh, Count of Soissons » : le nom qui ouvre le document
    return bool(forme) and set(morceaux) <= set(forme.replace(",", "").split(" "))


def _distingue_du_titre(formes: list[str], forme_titre: str) -> bool:
    """Une des désignations porte-t-elle un ordinal, un numéral régnal ou une marque de génération absent du titre de l'article ?

    À quoi ça sert : « george compton » est un morceau du titre « George Compton, 6th Earl of Northampton », mais la désignation lue est « george
    compton 4th earl of northampton » — une autre personne (le père) ; le « 4th » le dit.
    Exemple : `_distingue_du_titre(["george compton", "george compton 4th earl of northampton"], "george compton 6th earl of northampton")` → True ;
    `_distingue_du_titre(["george compton"], "george compton 6th earl of northampton")` → False.
    Ce qu'elle fait : un mot d'une désignation qui est un ordinal (`identite.ORDINAL`), un numéral régnal ou une marque de génération
    (`identite.GENERATIONS`) et qui n'est pas un mot du titre."""
    from ingestion.identite import GENERATIONS, NUMERAL_REGNAL, ORDINAL
    mots_titre = set(forme_titre.split(" "))
    return any((ORDINAL.match(w) or (NUMERAL_REGNAL.match(w) and w != "i") or w in GENERATIONS) and w not in mots_titre
               for f in formes for w in f.split(" "))


def _est_personne_x(mots: list[Mot], x: int, titre: str | None) -> bool:
    """La personne dont parle la phrase : une personne au sens de `_est_personne`, un morceau du titre de l'article, ou le titre lui-même
    (`TITRE`, quand la phrase ne nomme pas son sujet)."""
    if x == TITRE:
        return bool(titre) and len(forme_du_titre(titre)) >= 3
    return _nom_propre(mots, x) and (_est_personne(mots, x) or _morceau_du_titre(mots, x, titre))


def _sujet_de(mots: list[Mot], v: int, profondeur: int = 0) -> int | None:
    """Le sujet nom propre d'un verbe (ou d'une copule) ; s'il n'en a pas et qu'il est coordonné, celui du verbe coordonné.

    Exemple : « He was born in New York, was a brother of Robert A. Dillon » : le second « was » n'a pas de sujet, il est `conj` de
    « born », dont le sujet est « john francis dillon » ; « Richard of Shrewsbury (born 17 August 1473), was the sixth child » : la copule
    racine n'a pas de sujet, l'analyse l'a donné à « born » (un `ccomp` placé avant elle).
    """
    if v < 0 or profondeur > 3:
        return None
    for s in _enfants(mots, v, ("nsubj", "nsubjpass")):
        if mots[s].categorie == "PROPN" and not est_date(mots[s].base):
            return s
    if mots[v].relation == "ROOT" and mots[v].categorie == "AUX" and not _enfants(mots, v, ("nsubj", "nsubjpass", "ccomp", "parataxis")):
        return TITRE   # « July 1783, Berlin – … ) was the son of … » : un fragment sans sujet — la personne est le sujet de l'article
    if mots[v].relation in ("aux", "auxpass") and mots[v].categorie == "AUX" and mots[v].gouverneur >= 0:
        # « Princess Stéphanie (born 1 February 1965) is the youngest child of … » : l'analyse fait de « born » la racine, et accroche
        # « the youngest child » à l'auxiliaire « is » ; le sujet est celui du verbe que l'auxiliaire accompagne
        return _sujet_de(mots, mots[v].gouverneur, profondeur + 1)
    if mots[v].relation in ("conj", "advcl") and mots[v].gouverneur >= 0:
        return _sujet_de(mots, mots[v].gouverneur, profondeur + 1)
    if mots[v].relation == "ROOT":
        for c in _enfants(mots, v, ("ccomp", "parataxis", "advcl", "dep")):
            if c < v:
                s = _sujet_de(mots, c, profondeur + 1)
                if s is not None:
                    return s
    return None


def _porteur(mots: list[Mot], k: int) -> int | None:
    """La personne dont parle le nom de parenté `k` quand il n'a pas de possesseur : le sujet de la copule dont il est l'attribut, ou
    le nom propre auquel il est apposé.

    Exemple : « He is the son of … » → `son` est `attr` de « is », dont le sujet est « xawery żuławski » ; « was an Ottoman prince, the
    son of … » → `son` est `appos` de « prince », qui est `attr` → le sujet ; « Lady Elizabeth Stewart, daughter of … » → `daughter` est
    `appos` d'un nom propre → lui ; « born in Castleton, the son of … » → apposé à un lieu (complément de « in ») → le sujet de « born ».
    Ce qu'elle fait : remonte depuis `k` par `conj`, `appos`, et « of » après un quantifieur (« one of the daughters of »), jusqu'à un
    `attr` / `acomp` (→ le sujet de son gouverneur), une apposition à un nom propre, ou un verbe (→ son sujet) ; rien au-delà de six pas.
    """
    g = k
    for _ in range(6):
        m = mots[g]
        gov = m.gouverneur
        if g != k and m.categorie in ("VERB", "AUX"):
            return _sujet_de(mots, g)
        if gov < 0:
            return None
        if m.relation in ("attr", "acomp"):
            return _sujet_de(mots, gov)
        if m.relation == "appos":
            G = mots[gov]
            if G.categorie == "PROPN" and G.base in ABREVIATIONS_DE_DATE and G.gouverneur >= 0:
                g = gov      # « Hugh of Nesle (d. after 1305), son of … » : « son » est apposé à « d. », lui-même apposé au nom
                continue
            if G.categorie == "PROPN" and not est_date(G.base):
                racine_conj = gov
                while mots[racine_conj].relation == "conj" and mots[racine_conj].gouverneur >= 0:
                    racine_conj = mots[racine_conj].gouverneur       # « Castleton, County Kildare, Ireland » : la chaîne coordonnée des lieux
                R = mots[racine_conj]
                if R.relation == "pobj" and R.prefixe in PREPOSITIONS_LIEU and R.gouverneur >= 0:
                    return _sujet_de(mots, mots[R.gouverneur].gouverneur)
                autre = _parente_apposee(mots, racine_conj)
                if autre is not None:
                    g = autre
                    continue
                return gov
            g = gov
            continue
        if m.relation == "conj":
            if mots[gov].categorie in ("VERB", "AUX"):
                return _sujet_de(mots, gov)
            g = gov
            continue
        if m.relation == "pobj" and mots[gov].gouverneur >= 0 and g != k:
            autre = _parente_apposee(mots, g)
            if autre is not None:
                g = autre        # « the great-grandson of Henry Ford and the son of Henry Ford II » : « son » coordonné à « Henry Ford »
                continue
        if m.relation == "pobj" and mots[gov].gouverneur >= 0:
            tete = mots[mots[gov].gouverneur]
            # « one of the daughters of », « the most competent of Y's sons », « born as the seventeenth child of »
            if (mots[gov].base == "of" and (tete.base in QUANTIFIEURS or tete.categorie in ("NUM", "ADJ"))) or mots[gov].base == "as":
                g = mots[gov].gouverneur
                continue
            return None
        if m.relation in ("nsubj", "nsubjpass", "npadvmod", "dep"):
            # « The eldest son of Y and his wife Z, Otto was born » : l'autre sujet du verbe est la personne
            if mots[gov].categorie in ("VERB", "AUX"):
                for s in _enfants(mots, gov, ("nsubj", "nsubjpass")):
                    if s != k and _nom_propre(mots, s):
                        return s
            # « The son of Y was X » : la personne est l'attribut
            for a in _enfants(mots, gov, ("attr",)):
                if _est_personne(mots, a):
                    return a
            return None
        return None
    return None


PARENTES_ELOIGNEES = frozenset({"grandson", "granddaughter", "grandchild", "grandnephew", "grandniece", "nephew", "niece", "stepson",
                                "stepdaughter", "great-grandson", "great-granddaughter", "great grandson", "great granddaughter", "cousin"})


def _parente_apposee(mots: list[Mot], p: int) -> int | None:
    """« He was a grandson of Genghis Khan, the fifth son of Jochi » : l'analyse appose « son » à « Genghis Khan », complément de « grandson
    of » — la personne dont parle « son » est celle dont parle « grandson ». Rend la position du nom de parenté éloignée
    (`PARENTES_ELOIGNEES`) dont `p` (un nom propre) est le complément « of », ou `None`. Témoin : `CORTEX_SANS_CORRECTION=parente_apposee`
    (PLAN §8.15 : Gia Coppola, Edsel Ford II, Mamie Lincoln Isham)."""
    if not correction_active("parente_apposee") or mots[p].relation != "pobj":
        return None
    prep = mots[p].gouverneur
    if not (0 <= prep < len(mots)) or mots[prep].base != "of":
        return None
    tete = mots[prep].gouverneur
    if 0 <= tete < len(mots) and mots[tete].categorie == "NOUN" and (mots[tete].base in PARENTES_ELOIGNEES
                                                                    or mots[tete].base.split(" ")[-1] in PARENTES_ELOIGNEES):
        return tete
    return None


def _possesseur(mots: list[Mot], k: int) -> int | None:
    """Le possesseur nom propre de `k` : « his father » (le pronom ramené au titre), « Biligtü Khan's younger brother »."""
    for p in _enfants(mots, k, ("poss",)):
        if mots[p].categorie == "PROPN" and not est_date(mots[p].base):
            return p
    return None


def _personne_nommee(mots: list[Mot], k: int, exclus: set[int]) -> list[int]:
    """Les personnes que nomme un nom de parenté possédé : « his mother, Belleruth Naparstek », « His father was Charles… »,
    « His parent Elvira Notari and Nicola Notari », « his mother Mary ».

    Ce qu'elle fait : les noms propres apposés ou composés sous `k` (et leurs coordonnés), hors possesseur — un prénom seul suffit ;
    sinon, si `k` est sujet d'une copule, l'attribut ; si `k` est attribut, le sujet.
    """
    trouves: list[int] = []
    for c in _enfants(mots, k, ("appos", "compound", "nmod", "flat")):
        if c in exclus or not _nom_propre(mots, c):
            continue
        trouves.append(c)
        trouves += [x for x in _conjoints_de(mots, c) if _nom_propre(mots, x) and x not in exclus]
    if trouves:
        return trouves
    gov = mots[k].gouverneur
    if gov >= 0 and mots[k].relation == "appos" and gov not in exclus and _nom_propre(mots, gov):
        # « by his wife Anna Louise Föhse », « His parent Elvira Notari and Nicola Notari » après `entites.promouvoir_appositions` : la personne
        # est le gouverneur, le nom de parenté son apposition ; ses coordonnés viennent avec
        return [gov] + [x for x in _conjoints_de(mots, gov) if _nom_propre(mots, x) and x not in exclus]
    if gov >= 0 and mots[k].relation in ("nsubj", "nsubjpass"):
        for a in _enfants(mots, gov, ("attr",)):
            if _nom_propre(mots, a) and a not in exclus:
                trouves.append(a)
                if mots[k].forme.lower() == "parents" and correction_active("mere_par_mariage"):
                    # « Her parents were Judith of Kleve and Waleran IV, Duke of Limburg » : les deux parents (PLAN §8.15)
                    trouves += [x for x in _conjoints_de(mots, a) if _nom_propre(mots, x) and x not in exclus]
            elif _parente(mots[a].base) is None:
                # pas quand l'attribut est lui-même un nom de parenté : « Her father was the son of John I » — John I est le père du père,
                # pas celui de la personne (la base écrivait `parent{enfant: isabella of bourbon, pere: john i}`)
                trouves += [x for x in _sous_arbre(mots, a) if _est_personne(mots, x) and x not in exclus][:1]
    elif gov >= 0 and mots[k].relation == "attr":
        s = _sujet_de(mots, gov)
        if s is not None and s not in exclus and _nom_propre(mots, s):
            trouves.append(s)
    return trouves


def _belle_famille(mots: list[Mot], k: int) -> bool:
    """« daughter-in-law », « brother-in-law » : l'analyse coupe le tiret, le nom de parenté porte « in law »."""
    return any(mots[p].base == "in" and any(mots[q].base == "law" for q in _enfants(mots, p, ("pobj",))) for p in _enfants(mots, k, ("prep",)))


# ───────────────────────────── la désignation d'une personne ─────────────────────────────

def _titre_devant(mots: list[Mot], k: int) -> str | None:
    """Le titre qui précède le nom et dit son sexe : « actress » (composant), le premier mot d'un nom fusionné (« king edward iv »), ou
    le mot juste avant (« Lady » que l'analyse a rattaché ailleurs)."""
    for c in _enfants(mots, k, ("compound", "amod", "nmod")):
        if mots[c].base in TITRES_SEXUES:
            return mots[c].base
    premier = mots[k].base.split(" ")[0]
    if premier in TITRES_SEXUES:
        return premier
    if k > 0 and mots[k - 1].categorie in ("NOUN", "PROPN") and mots[k - 1].base not in MOTS_PARENTE:
        dernier = mots[k - 1].base.split(" ")[-1]      # « american actress » : un groupe fusionné dont la tête est le titre
        if dernier in TITRES_SEXUES:
            return dernier
    return None


def _sexe(titre: str | None) -> str:
    """Le rôle de parent qu'un titre impose : « king » → `pere`, « actress » → `mere`, rien → `parent`."""
    if titre in TITRES_MASCULINS:
        return "pere"
    if titre in TITRES_FEMININS:
        return "mere"
    return "parent"


def _est_titre(mots: list[Mot], c: int) -> bool:
    """« Duke », « 2nd Earl », « King » : un titre de noblesse, qui se place en apposition au nom (« Siemowit III, Duke of Masovia »)."""
    m = mots[c]
    if m.categorie not in ("PROPN", "NOUN") or _parente(m.base) is not None or est_date(m.base) or _enfants(mots, c, ("det",)):
        return False
    return m.base.startswith(ORDINAUX) or m.base.split(" ")[0] in TITRES or (m.categorie == "PROPN" and not _est_personne(mots, c))


def _nmods_coordonnes(mots: list[Mot], q: int) -> list[int]:
    """Les noms propres `nmod` placés avant `q` avec un « and » entre eux et lui : « [Earl of] Lennox and Lady Elizabeth Stewart » — l'analyse
    a fait de « lennox » un modifieur d'« elizabeth stewart » ; c'est le complément du titre qui précède, pas un morceau de son nom."""
    nmods = [c for c in _enfants(mots, q, ("nmod",)) if c < q and mots[c].categorie == "PROPN"]
    if nmods and any(mots[i].categorie == "CCONJ" for i in range(nmods[-1], q)):
        return nmods
    return []


def _absorber(mots: list[Mot], n: int, pris: set[int], personnes: list[int], exclus: set[int]) -> None:
    """Ajoute à `pris` les positions de la désignation dont `n` est la tête ; les personnes coordonnées en bout de chaîne vont dans
    `personnes`.

    Ce qu'elle fait : `n`, ses composants noms propres (ou initiales : « A. »), ses ordinaux ; ses appositions qui sont des titres ;
    ses « of » et leurs compléments, récursivement — sauf quand le complément est une personne coordonnée que l'analyse a mal
    rattachée (« Earl of Lennox and Lady Elizabeth Stewart » : « lennox » est `nmod` de « elizabeth stewart ») ; un coordonné en bout de
    chaîne est une personne (→ `personnes`) ou un morceau de la désignation (« Navarre »).
    """
    pris.add(n)
    for c in _enfants(mots, n, ("compound", "nmod", "flat", "nummod", "amod")):
        if c in exclus or est_date(mots[c].base) or c in _nmods_coordonnes(mots, n):
            continue
        m = mots[c]
        if m.base in ABREVIATIONS_DE_DATE:
            continue   # « Elizabeth Bacon (c. 1600) », « Pepin II (c. 714) » : « c. » n'est pas une initiale
        if m.categorie == "PROPN" or m.base.startswith(ORDINAUX) or (m.categorie == "NOUN" and (m.base.endswith(".") or len(m.base) <= 2)):
            pris.add(c)
    for c in _enfants(mots, n, ("appos",)):
        if c not in exclus and _est_titre(mots, c):
            _absorber(mots, c, pris, personnes, exclus)
        elif c == n + 2 and mots[c].categorie == "PROPN" and " " not in mots[c].base and [mots[d].base for d in _enfants(mots, c, ("det",))] == ["the"] \
                and c not in exclus and not _enfants(mots, c, ("prep", "conj")):
            pris.update({n + 1, c})   # l'épithète : « Henry VIII the Sparrow », « Yaroslav the Wise »
    e = _epithete(mots, n)
    if e is not None and e not in exclus:
        pris.update({n + 1, e})       # la même épithète, accrochée ailleurs par l'analyse : « Edward the Elder and his third wife »
    preps = _enfants(mots, n, ("prep",))
    gov = mots[n].gouverneur
    if mots[n].relation == "appos" and gov >= 0 and mots[gov].categorie == "NOUN":
        # « his wife Marguerite of Rumigny » : l'analyse accroche « of Rumigny » à « wife » ; placé juste après le nom, il est à lui
        preps += [q for q in _enfants(mots, gov, ("prep",)) if mots[q].base == "of" and q == n + 1 and q not in preps]
    for prep in preps:
        if mots[prep].base != "of":
            continue
        for q in _pobj_de(mots, prep):
            if est_date(mots[q].base):
                continue
            # « Earl of Lennox and Lady Elizabeth Stewart » : le lieu est `nmod` du nom coordonné, avec un « and » entre les deux
            nmods = _nmods_coordonnes(mots, q)
            if nmods:
                pris.add(prep)
                for c in nmods:
                    _absorber(mots, c, pris, personnes, exclus)
                if q not in exclus and q not in personnes:
                    personnes.append(q)
                continue
            if q in exclus:
                continue
            pris.add(prep)
            for d in _enfants(mots, q, ("det",)):
                pris.add(d)
            _absorber(mots, q, pris, personnes, exclus)
            for c in _conjoints_de(mots, q):
                if c in exclus:
                    continue
                if _est_personne(mots, c) or (mots[c].categorie == "PROPN" and not est_date(mots[c].base) and not _est_lieu_connu(mots[c].base)):
                    # « Duke of Bourbon and Marie » : Marie est la mère, pas la suite du duché ; « King of France and Navarre » : Navarre est un royaume
                    personnes.append(c)
                    break
                if mots[c].categorie == "PROPN" and not est_date(mots[c].base):
                    pris.update(_enfants(mots, q, ("cc",)))
                    _absorber(mots, c, pris, personnes, exclus)
    # « the son of George Godolphin Osborne, 10th Duke of Leeds and Lady Katherine Frances Lambton » : l'analyse coordonne la mère au titre
    # apposé au père (« duke »), pas au lieu du titre — une personne coordonnée au titre est la personne suivante (`mere_apres_titre`, PLAN
    # §8.15 : 9 mères « non écrit » dites sur 2Wiki, 26 octobre 2026)
    # Seulement une femme nommée par un titre féminin (« Lady », « Princess », « Countess »…), coordonnée directement au titre, sans parenté à
    # elle : « Lord High Treasurer of England » (une fonction) et « sister of Edmund FitzAlan, 9th Earl » (une autre parente) ne sont pas la
    # mère — 4 des 40 opérations nouvelles lues sans cette garde
    if correction_active("mere_apres_titre") and mots[n].relation == "appos" and _est_titre(mots, n):
        for c in _enfants(mots, n, ("conj",)):
            titre_c = _titre_devant(mots, c) or mots[c].base.split(" ")[0]
            if c not in exclus and c not in personnes and c not in pris and _est_personne(mots, c) and _sexe(titre_c) == "mere" \
                    and not any(mots[p].base == "of" for p in _enfants(mots, c, ("prep",)) if _parente(mots[c].base) is not None):
                personnes.append(c)


# les royaumes et provinces des désignations nobles qu'une coordination peut suivre : « King of France and Navarre », « Castile and León »
ROYAUMES = {"navarre", "castile", "león", "leon", "aragon", "burgundy", "lorraine", "brittany", "normandy", "anjou", "provence", "savoy",
            "bavaria", "saxony", "bohemia", "hungary", "poland", "lithuania", "prussia", "flanders", "holland", "brabant", "luxembourg",
            "tuscany", "sicily", "naples", "sardinia", "portugal", "england", "scotland", "ireland", "wales", "france", "spain", "sweden",
            "norway", "denmark", "austria", "styria", "carinthia", "tyrol", "swabia", "franconia", "thuringia", "hesse", "nassau", "orange",
            "jerusalem", "cyprus", "croatia", "dalmatia", "galicia", "pomerania", "silesia", "masovia", "lusatia", "moravia", "cleves",
            "jülich", "berg", "mark", "guelders", "zeeland", "frisia", "friesland", "artois", "champagne", "blois", "toulouse", "foix",
            "armagnac", "bourbon", "valois", "aquitaine", "gascony", "poitou", "maine", "touraine", "auvergne", "nevers", "boulogne", "vermandois",
            "hainaut", "namur", "limburg", "lippe", "waldeck", "anhalt", "brunswick", "lüneburg", "oldenburg", "holstein", "schleswig", "mecklenburg"}


def _est_lieu_connu(base: str) -> bool:
    """Un pays, une région (`lieux.LIEUX_CONNUS`) ou un royaume historique (`ROYAUMES`) : la suite d'une désignation, pas une personne."""
    from ingestion.regles.lieux import LIEUX_CONNUS   # import tardif : lieux.py importe les mêmes modules
    return base in LIEUX_CONNUS or base in ROYAUMES


def _titre_suivant(mots: list[Mot], p: int, fin: int, exclus: set[int]) -> int | None:
    """Le titre qui suit immédiatement une désignation mais que l'analyse a rattaché ailleurs : « Richard Trench, 2nd Earl of Clancarty »
    (« 2nd earl » apposé au lieu de naissance), « Louis X of France, King of France » (« king » coordonné à « child »)."""
    s = fin + 1
    if s >= len(mots) or s in exclus:
        return None
    if mots[s].categorie == "ADJ" and mots[s].base.startswith(ORDINAUX) and mots[s].gouverneur == s + 1 and s + 1 not in exclus:
        s += 1   # « George Compton, 4th Earl of Northampton » : « 4th » est un adjectif de « earl northampton », le titre est le mot suivant
    m = mots[s]
    if (m.relation in ("appos", "conj", "npadvmod", "dep", "attr") or m.gouverneur == s) and m.gouverneur != p and _est_titre(mots, s) \
            and (m.base.startswith(ORDINAUX) or m.base.split(" ")[0] in TITRES):
        return s
    return None


def _etendue(mots: list[Mot], p: int, exclus: set[int]) -> tuple[set[int], list[int], int | None]:
    """Les positions qui forment la désignation d'une personne `p`, les personnes coordonnées trouvées en bout de chaîne, et le titre
    qui suit la désignation s'il y en a un.

    Exemple : « King Edward IV of England and Elizabeth Woodville » → {king edward iv, of, england}, [elizabeth woodville] (coordonnée
    à « England », mais c'est une personne : deux mots), None ; « Richard Trench, 2nd Earl of Clancarty and Henrietta Margaret Staples »
    → {richard trench}, [], « 2nd earl » (dont la chaîne « of Clancarty and Henrietta… » apporte la seconde personne).
    """
    pris: set[int] = set()
    personnes: list[int] = []
    _absorber(mots, p, pris, personnes, exclus)
    return pris, personnes, _titre_suivant(mots, p, max(pris), exclus)


def _formes_de(mots: list[Mot], p: int, pris: set[int], personnes: list[int], exclus: set[int]) -> list[str]:
    """Les formes écrites d'une désignation : la suite contiguë de ses mots (sans déterminant ni ponctuation), la même sans les mots
    outils, chacune sans le titre de tête ; sans doublon."""
    debut, fin = min(pris), max(pris)
    coupure = min([x for x in personnes if x > p], default=fin + 1)
    positions = [i for i in range(debut, min(fin, coupure - 1) + 1)
                 if mots[i].categorie != "PUNCT" and not est_date(mots[i].base) and i not in exclus and i not in personnes
                 and not (mots[i].categorie == "DET" and i not in pris)]   # « the » gardé seulement dans « the Sparrow », « the Two Sicilies »
    while positions and mots[positions[-1]].categorie in ("ADP", "CCONJ", "PART"):   # un « of » dont le complément est exclu
        positions.pop()
    if not positions:
        return []
    ecrite = _normaliser(" ".join(mots[i].base for i in positions))
    notions = _normaliser(" ".join(mots[i].base for i in positions if mots[i].est_notion()))
    # « robert de ferrers » : le résolveur de la mesure lemmatise le nom isolé et perd la particule → « robert ferrers »
    sans_particule = " ".join(w for w in notions.split(" ") if w not in PARTICULES)
    formes: list[str] = []
    tete_seule = _sans_titre_final(_normaliser(mots[p].base))   # « john ii » pour « John II, Prince of Anhalt-Zerbst » : un alias (voir `canonique`)
    for forme in (ecrite, notions, sans_particule, tete_seule):
        for variante in (forme, _sans_titre(forme)):
            variante = _forme_propre(variante)
            if variante and variante not in formes and len(variante) >= 3:
                formes.append(variante)
    return formes


def _forme_propre(forme: str) -> str:
    """Une forme de désignation nettoyée, ou vide si elle ne désigne personne : sans « 's », sans mot outil ni abréviation de date en bout
    (« louis of » → « louis », « john of saint pol d. » → « john of saint pol »), et jamais un seul mot qui est un titre ou un qualificatif
    (« sovereign », « general », « president ») — ces formes faisaient des alias faux (« sovereign countess of rethel →alias→ sovereign »)."""
    from ingestion.entites import nettoyer_alias
    forme = nettoyer_alias(forme.replace(" 's", ""))
    morceaux = [m for m in forme.split(" ") if m]
    while morceaux and (morceaux[-1] in ("of", "de", "von", "van", "the", "and", "du", "des", "di", "da") or morceaux[-1] in ABREVIATIONS_DE_DATE):
        morceaux.pop()
    while morceaux and morceaux[0] in ABREVIATIONS_DE_DATE:
        morceaux.pop(0)
    if len(morceaux) == 1 and (morceaux[0] in TITRES or morceaux[0] in PROFESSIONS or morceaux[0] in ("sovereign", "hereditary", "dowager")):
        return ""
    # « magnus ii duke … and catherine of anhalt bernburg daughter of bernhard iii … », « charles v france and joanna of bourbon » : deux
    # personnes, ou une parenté absorbée — pas une désignation
    if " daughter of " in " ".join(morceaux) or " son of " in " ".join(morceaux) or (len(morceaux) >= 7 and "and" in morceaux):
        return ""
    return " ".join(morceaux)


def canonique(formes: list[str]) -> str:
    """La graphie canonique d'une personne parmi ses désignations : celle qui est le titre d'un article de l'index d'identité s'il y en a une
    (`identite.canonique_connue` : « edward iv of england » plutôt que « edward iv of england king of england », l'apposition absorbée — sinon le
    même père avait deux événements vers deux nœuds), sinon la plus longue (en mots, puis en caractères) — « john ii prince of anhalt zerbst »
    plutôt que « john ii » ; « king edward iv of england » plutôt que « edward iv ». Les autres formes sont ses alias."""
    from ingestion.identite import canonique_connue
    connue = canonique_connue(formes)
    if connue:
        return connue
    return max((f for f in formes if f), key=lambda f: (len(f.split(" ")), len(f)), default="")


def _nom_ambigu(forme: str) -> bool:
    """« john ii », « edward iv », « charles » : un nom qui ne désigne personne sans sa suite (un seul mot, ou un nom suivi d'un numéral) —
    il n'est pas écrit comme forme d'une désignation plus longue. « richard trench », « anne cavendish » ne sont pas ambigus."""
    morceaux = _sans_titre(forme).split(" ")
    return len(morceaux) < 2 or re.fullmatch(r"(?:[ivxl]+|\d+(?:st|nd|rd|th)?)", morceaux[-1]) is not None


def _sans_titre_final(forme: str) -> str:
    """« charles i duke » (la fusion des noms propres a collé le titre apposé au nom) → « charles i » ; « leopold i prince » → « leopold i »."""
    morceaux = forme.split(" ")
    while len(morceaux) > 1 and morceaux[-1] in TITRES:
        morceaux = morceaux[:-1]
    return " ".join(morceaux)


def designations(mots: list[Mot], p: int, exclus: set[int] | None = None) -> tuple[list[str], list[int], str | None]:
    """Les formes sous lesquelles écrire une personne, les personnes coordonnées à sa désignation, et le titre qui la suit.

    Exemple : « King Edward IV of England » → ["king edward iv of england", "king edward iv england", "edward iv of england",
    "edward iv england"], [elizabeth woodville], None ; « małgorzata braunek » → ["małgorzata braunek"], [], None ; « Leopold I,
    Prince of Anhalt-Dessau » (fusionné en « leopold i prince » + « of » + « anhalt dessau ») → ["leopold i prince of anhalt dessau",
    "leopold i prince anhalt dessau"] ; « Louis X of France, King of France and Navarre » → les formes de « louis x of france » puis
    celles de « louis x of france king of france and navarre », et le titre « king ».
    Ce qu'elle fait : l'étendue de la désignation (`_etendue`) et ses formes (`_formes_de`) ; si un titre suit, les formes de la
    désignation étendue à ce titre et à sa chaîne « of » ; sans doublon, les formes courtes d'abord.
    """
    exclus = exclus or set()
    pris, personnes, titre = _etendue(mots, p, exclus)
    formes = _formes_de(mots, p, pris, personnes, exclus)
    if titre is not None:
        etendu = set(pris)
        _absorber(mots, titre, etendu, personnes, exclus)
        formes += [f for f in _formes_de(mots, p, etendu, personnes, exclus) if f not in formes]
    return formes, personnes, (mots[titre].base.split(" ")[0] if titre is not None else None)


def _sans_titre(forme: str) -> str:
    """« king edward iv of england » → « edward iv of england » ; « actress małgorzata braunek » → « małgorzata braunek » ; « u.s. president
    ulysses s. grant » → « ulysses s. grant » (les qualificatifs : `entites.PROFESSIONS`, les titres : `TITRES`)."""
    morceaux = forme.split(" ")
    while len(morceaux) > 1 and (morceaux[0] in TITRES or morceaux[0] in PROFESSIONS):
        morceaux = morceaux[1:]
    return " ".join(morceaux)


def _nom_x(mots: list[Mot], x: int, titre: str | None) -> str:
    """Le nom de la personne dont on parle : si c'est un morceau du titre de l'article (« Yuen », « Trench », « Liu You »), le titre entier."""
    if x == TITRE or _morceau_du_titre(mots, x, titre):
        return forme_du_titre(titre)
    return _normaliser(mots[x].base)


# ───────────────────────────── les règles ─────────────────────────────

Evenement = tuple[str, list[tuple[str, str]], bool]


def _titre_est_une_oeuvre(mots: list[Mot], titre: str | None) -> bool:
    """Le paragraphe parle-t-il d'un film, d'un roman, d'un album… et non d'une personne ? Vrai si une phrase dit « <titre> is a … film »
    (le titre sujet d'une copule dont l'attribut finit par un mot d'œuvre : `OEUVRES` de `dates.py`).

    Pourquoi : « To Live and Die in Mongkok » est un film ; son paragraphe dit « … he is the son of Gaozong Li Zhi » en parlant d'un
    personnage, et `ramener_pronoms` renvoie « he » au titre. Mesuré sur 45 événements tirés au hasard : 7 étaient de ce type.
    """
    if not titre:
        return False
    forme = forme_du_titre(titre)
    for i, m in enumerate(mots[:15]):
        # le sujet est le titre, ou n'importe quel sujet des quinze premiers mots : « Gentleman's Agreement is a 1947 film » — l'analyse
        # coupe « 's » et la fusion du titre échoue, mais un paragraphe Wikipédia commence toujours par « <Titre> is a … »
        if m.relation in ("nsubj", "nsubjpass") and m.gouverneur >= 0 and mots[m.gouverneur].base == "be" and (m.base == forme or i < 15):
            for a in _enfants(mots, m.gouverneur, ("attr",)):
                if mots[a].base.split(" ")[-1] in OEUVRES:
                    return True
    return False


def _corriger_numeraux(mots: list[Mot]) -> list[Mot]:
    """« Oliba I of Carcassonne », « Charles I » : spaCy prend le « I » romain pour le pronom « I » (PRON), et le prénom devient son composant.
    Un tel « I » qui porte un composant nom propre redevient un nom propre de base « i » ; la désignation (« oliba i of carcassonne ») se
    reconstitue ensuite par ses composants comme pour tout nom."""
    corriges = list(mots)
    for i, m in enumerate(mots):
        if m.categorie == "PRON" and m.forme == "I" and any(x.gouverneur == i and x.relation == "compound" and x.categorie == "PROPN" for x in mots):
            corriges[i] = Mot(forme=m.forme, base="i", categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur, traits=m.traits, prefixe=m.prefixe)
    return corriges


def _sexe_de_la_designation(formes: list[str]) -> str:
    """Le rôle de parent qu'impose un titre sexué n'importe où dans la désignation : « arnold duke of guelders » → `pere` ; « catherine
    cleves » → `parent`. Pour « the child of Arnold, Duke of Guelders (1410-1473) and Catherine of Cleves », dont le titre est une
    apposition absorbée dans la désignation et non un titre devant le nom."""
    for forme in formes:
        for mot in forme.split(" "):
            if mot in TITRES_SEXUES and mot not in MOTS_PARENTE:
                return _sexe(mot)
    return "parent"


def _compagnes() -> frozenset[str]:
    """Les mots qui désignent la compagne du père (`COMPAGNES_DU_PERE`, plus `COMPAGNES_AJOUTEES` sauf témoin `mere_par_mariage`)."""
    return COMPAGNES_DU_PERE | COMPAGNES_AJOUTEES if correction_active("mere_par_mariage") else COMPAGNES_DU_PERE


def _parents_par_qui(mots: list[Mot], k: int, candidats: list[int]) -> list[int]:
    """L'autre parent d'une filiation, quand la phrase ne le coordonne pas au premier : « by Y », « by his marriage to Y », « and his queen,
    Y », « and a wealthy heiress, Y » accroché au titre du père.

    À quoi ça sert : 81 à 91 des 97 mères « non écrit » du banc (26 octobre 2026) sont dites par leur phrase ; la forme « son of X and Y »
    est lue, celles-ci non.
    Exemple : « She was a daughter of Gilbert de Bourbon, Count of Montpensier by Clara Gonzaga » → [position de « clara gonzaga »] ;
    « She was the daughter of King Pelagius of Asturias and his queen, Gaudiosa » → [position de « queen »] (la personne est son apposition) ;
    « the daughter of Miles de Gloucester, 1st Earl of Hereford, and a wealthy heiress, Sibyl de Neufmarché » → [position de « heiress »].
    Ce qu'elle fait : seulement si la filiation a déjà un parent (`candidats` non vide : le « of ») ; les « by » du nom de parenté, de la
    tête où il est attribut ou apposé (en remontant les appositions et coordinations, trois crans), et des parents du « of » : leur
    complément s'il est une personne, ou la personne du « to / with » d'un mot de mariage (`MOTS_DU_MARIAGE`) ; les compagnes possédées
    (`COMPAGNES_DU_PERE`) coordonnées aux parents du « of » ; les noms communs coordonnés à une apposition du nom de parenté, s'ils ont
    une personne en apposition. Témoin : `CORTEX_SANS_CORRECTION=mere_par`.
    """
    if not candidats or mots[k].base.split(" ")[-1] in ("children", "child") and mots[k].forme.lower() == "children":
        return []        # « one of the illegitimate children of William IV and his mistress » : l'enfant n'est pas nommé
    tetes = [k]
    g = k
    for _ in range(3):
        if mots[g].relation in ("conj", "appos", "attr", "acomp") and 0 <= mots[g].gouverneur < len(mots) and mots[g].gouverneur != g:
            g = mots[g].gouverneur
            tetes.append(g)
            if mots[g].categorie in ("VERB", "AUX"):
                break
        else:
            break
    tetes += [c for c in candidats if c not in tetes]
    sortie: list[int] = []
    for t in tetes:
        for prep in _enfants(mots, t, ("prep",)):
            # « the youngest daughter of Emperor Henry III from his second marriage with Agnes of Poitou » : « from » ne vaut que pour le
            # mariage (PLAN §8.15)
            if mots[prep].base != "by" and not (mots[prep].base == "from" and correction_active("mere_par_mariage")):
                continue
            for q in _pobj_de(mots, prep):
                if _parente(mots[q].base) in CONJOINTS:
                    continue                                   # « by his wife Z » : déjà pris par `_parents_de`
                if mots[prep].base == "from" and (mots[q].base.split(" ")[-1] not in MOTS_DU_MARIAGE or _possesseur(mots, q) is None
                                                  or mots[_possesseur(mots, q)].forme.lower() != "his"):
                    continue   # « son of Gruoch, from her first marriage to Gille Coemgáin » : le mariage de la mère, l'autre est le père
                if mots[q].base.split(" ")[-1] in MOTS_DU_MARIAGE:
                    if _possesseur(mots, q) is None:
                        continue                               # « Electress of the Palatinate by marriage to Rupert I » : son mariage à elle
                    for p2 in _enfants(mots, q, ("prep",)):
                        if mots[p2].base in ("to", "with"):
                            sortie += [z for z in _pobj_de(mots, p2) if _est_personne(mots, z)]
                elif mots[q].base.split(" ")[-1] in COMPAGNES_DU_PERE and _possesseur(mots, q) is not None:
                    sortie.append(q)
                elif any(w in CONJOINTS or w in COMPAGNES_DU_PERE or w in ENFANTS for w in mots[q].base.split(" ")) \
                        or any(_parente(mots[c].base) is not None for c in _enfants(mots, q, ("appos",))):
                    continue        # « by his second wife Salomea », « by Dorothy Beresford Rowley daughter of … » fusionnés : forme fausse
                elif (_est_personne(mots, q) or (_nom_propre(mots, q) and not _est_lieu_connu(mots[q].base))) and q not in candidats:
                    sortie.append(q)               # « by Audata » : un seul mot, mais le « by » d'une filiation nomme une personne
    for c in candidats:
        for z in _conjoints_de(mots, c):
            if mots[z].base.split(" ")[-1] in _compagnes() and _possesseur(mots, z) is not None:
                sortie.append(z)
    premier = min(candidats)
    for a in _enfants(mots, k, ("appos",)):
        for z in _conjoints_de(mots, a):
            if z > premier and mots[z].categorie == "NOUN" and _parente(mots[z].base) is None \
                    and any(_est_personne(mots, x) for x in _enfants(mots, z, ("appos",))):
                sortie.append(z)
    return [z for z in dict.fromkeys(sortie) if z != k]


def _parents_de(mots: list[Mot], k: int, consommes: set[int], candidats_donnes: list[int] | None = None) -> tuple[list[tuple[int, str, int | None]], list[int]]:
    """Les parents nommés par « son/daughter of … » : des triplets (position, rôle `pere`/`mere`/`parent`, position du mot « wife »
    qui l'introduit ou None) ; et les positions consommées (les « his wife » pris ici ne feront pas un `conjoint` à part).

    Exemple : « the son of Sultan Abdülaziz and his first wife Dürrünev Kadın » → [(abdülaziz, pere, None), (kadın, mere, wife)].
    Ce qu'elle fait : les compléments « of » du nom et leurs coordonnés ; les coordonnés du nom lui-même ; un « by/with his wife Z »
    accroché à la copule ; chaque candidat est une personne (`_est_personne`), ou un nom de conjoint possédé dont la personne est
    l'apposition ; le sexe vient du titre devant le nom, du titre qui le suit, ou du mot de conjoint ; avec exactement deux parents
    dont un seul connu, l'autre est de l'autre sexe.
    """
    candidats: list[int] = list(candidats_donnes or [])   # donnés : « born to Y and Z » (les compléments de « to »)
    tetes = [k]
    if candidats_donnes is None and not any(mots[p].base == "of" for p in _enfants(mots, k, ("prep",))):
        # « the eldest son and heir-apparent of King Philip II » : le « of » pend au nom coordonné (« heir »), pas à « son »
        tetes += [c for c in _conjoints_de(mots, k) if mots[c].categorie in ("NOUN", "ADJ")]
        tetes += [c for c in _enfants(mots, k, ("amod", "compound")) if mots[c].categorie in ("NOUN", "ADJ")]   # « heir- apparent of »
        if mots[k].relation == "conj" and mots[k].gouverneur >= 0 and mots[mots[k].gouverneur].categorie == "NOUN":
            tetes.append(mots[k].gouverneur)
    for prep in [p for t in tetes for p in _enfants(mots, t, ("prep",))] if candidats_donnes is None else []:
        if mots[prep].base != "of":
            continue
        for prep_bis in [prep] + [c for c in _conjoints_de(mots, prep) if mots[c].base == "of"]:   # « son of Y and OF Z »
            for q in _pobj_de(mots, prep_bis):
                candidats.append(q)
                candidats += _conjoints_de(mots, q)
                if mots[q].categorie == "NOUN" and not _enfants(mots, q, ("appos",)):
                    # « the daughter of superstar … singer Donna Summer and songwriter Bruce Sudano » : l'analyse accroche la personne au
                    # nom de parenté lui-même, en apposition après le nom commun ; la première apposition qui suit « singer » est la personne
                    apposee = next((a for a in _enfants(mots, k, ("appos",)) if a > q and _est_personne(mots, a)), None)
                    if apposee is not None:
                        candidats += [apposee] + _conjoints_de(mots, apposee)
    if candidats_donnes is None:
        candidats += _conjoints_de(mots, k)
        # « (born …) is the youngest child of Rainier III, Prince of Monaco, and the American actress Grace Kelly » : l'analyse coordonne la
        # seconde personne au verbe « born » ; un nom coordonné au verbe (ou à l'auxiliaire) qui gouverne le nom de parenté, placé après lui
        g = mots[k].gouverneur
        if mots[k].relation in ("attr", "acomp") and g >= 0:
            verbes = [g] + ([mots[g].gouverneur] if mots[g].relation in ("aux", "auxpass") and mots[g].gouverneur >= 0 else [])
            for v in verbes:
                candidats += [c for c in _enfants(mots, v, ("conj",)) if c > k and mots[c].categorie in ("NOUN", "PROPN")]
    # « son of Charles I and IV, the last Emperor of Austria and King of Hungary, and his wife, Zita » : le « his wife » est enfoui
    candidats += [c for c in _sous_arbre(mots, k) if c != k and _parente(mots[c].base) in CONJOINTS and _possesseur(mots, c) is not None]
    if candidats_donnes is None and mots[k].relation == "appos" and mots[k].gouverneur >= 0:
        # « Hugh of Nesle (d. 1305), son of John IV, Count of Soissons, and his wife Marguerite » : le « his wife » est coordonné à ce à quoi
        # « son » est apposé — c'est l'épouse du père, pas celle de l'article
        candidats += [c for c in _enfants(mots, mots[k].gouverneur, ("conj",)) if c > k and _parente(mots[c].base) in CONJOINTS and _possesseur(mots, c) is not None]
    # « by his wife Z » accroché à la copule dont le nom est l'attribut
    g = k
    for _ in range(3):
        if mots[g].relation in ("attr", "acomp") and mots[g].gouverneur >= 0:
            for prep in _enfants(mots, mots[g].gouverneur, ("prep",)):
                if mots[prep].base in ("by", "with", "through"):
                    for q in _pobj_de(mots, prep):
                        if _parente(mots[q].base) in CONJOINTS:
                            candidats.append(q)
                        else:   # la personne a pris la place du nom (« by his wife Z » → Z pobj, « wife » apposé à Z)
                            candidats += [c for c in _enfants(mots, q, ("appos",)) if _parente(mots[c].base) in CONJOINTS]
            break
        if mots[g].relation in ("conj", "appos") and mots[g].gouverneur >= 0:
            g = mots[g].gouverneur
        else:
            break
    par_qui = _parents_par_qui(mots, k, candidats) if candidats_donnes is None and correction_active("mere_par") else []
    candidats += par_qui
    parents: list[tuple[int, str, int | None]] = []
    vus: set[int] = set()
    consommes_ici: set[int] = set()
    file = list(dict.fromkeys(candidats))
    while file:
        c = file.pop(0)
        if c in vus or c == k or c in consommes:
            continue
        vus.add(c)
        mot = _parente(mots[c].base)
        if c in par_qui and mots[c].base.split(" ")[-1] in _compagnes() and _possesseur(mots, c) is not None:
            nommee = next((z for z in _personne_nommee(mots, c, {k}) if z not in vus), None)
            if nommee is not None:
                parents.append((nommee, "mere", None))
                vus.add(nommee)
            continue
        if mot in CONJOINTS and _possesseur(mots, c) is not None:
            # « his wife Z » → mère ; « her husband Z » → père ; « her consort Z » : le mot ne dit pas le sexe, le pronom le dit
            pronom = mots[_possesseur(mots, c)].forme.lower()
            role = CONJOINTS[mot] if mot not in ("consort", "spouse") else ("mere" if pronom == "his" else "pere" if pronom == "her" else "parent")
            nommees = _personne_nommee(mots, c, {k})
            for z in nommees:
                if z in vus:
                    consommes_ici.add(c)   # « and his third wife, Hildegarde » : la personne est déjà un parent — le « his wife » ne fera pas un conjoint avec le titre
                    continue
                parents.append((z, role, c))
                vus.add(z)
                consommes_ici.add(c)
                break
            continue
        if mot is not None:
            continue
        if not _est_personne(mots, c) and not (c in par_qui and _nom_propre(mots, c)):
            # « daughter of Professor of music, Gro Shetelig Kruse » : un nom commun dont la personne est l'apposition
            if mots[c].categorie == "NOUN" and _possesseur(mots, c) is None:
                # « the son of the actor Richard Harris and socialite Elizabeth Rees-Williams » : la seconde personne est coordonnée à
                # l'apposition, pas au nom commun — elle vient avec
                apposees = [a for a in _enfants(mots, c, ("appos",)) if _est_personne(mots, a) and a not in vus]
                file = apposees + [z for a in apposees for z in _conjoints_de(mots, a) if z not in vus] + file
            continue
        formes_c, coordonnes, titre = designations(mots, c, ({k} | vus) - {c})   # c est déjà dans `vus` : exclu, ses formes seraient vides
        sexe = _sexe(_titre_devant(mots, c) or titre)
        if sexe == "parent":
            sexe = _sexe_de_la_designation(formes_c)
        parents.append((c, sexe, None))
        file += [x for x in coordonnes if x not in vus]
    # « daughter of Philip II by Audata » : la personne du « by » est la mère, celle du « of » le père
    if par_qui and any(p in par_qui for p, _, _ in parents) and not any(r == "mere" and p not in par_qui for p, r, _ in parents):
        parents = [(p, ("mere" if p in par_qui else "pere") if r == "parent" else r, w) for p, r, w in parents]
    # deux parents, un seul sexe connu : l'autre est de l'autre sexe
    if len(parents) == 2:
        roles = [r for _, r, _ in parents]
        if roles.count("parent") == 1:
            connu = next(r for r in roles if r != "parent")
            parents = [(p, r if r != "parent" else ("mere" if connu == "pere" else "pere"), w) for p, r, w in parents]
    return parents, list(consommes_ici)


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[tuple[str, str, str]]]:
    """La règle de parenté : les événements `parent`, `conjoint` et `frere_soeur` d'une phrase. Aucun lien de profil.

    Exemple : « He is the son of actress Małgorzata Braunek and director Andrzej Żuławski. » (titre « Xawery Żuławski ») →
    [("parent", [("enfant", "xawery żuławski"), ("mere", "małgorzata braunek")], False),
     ("parent", [("enfant", "xawery żuławski"), ("pere", "andrzej żuławski")], False)].
    Ce qu'elle fait : parcourt les mots ; pour chaque nom de parenté (`MOTS_PARENTE`) et chaque verbe de mariage, applique la
    forme qui convient (voir la docstring du module) ; chaque personne est écrite sous toutes ses désignations.
    """
    mots = _corriger_numeraux(mots)
    evenements: list[Evenement] = []
    liens: list[tuple[str, str, str]] = []
    consommes: set[int] = set()
    vus: set[tuple] = set()

    def emettre(verbe: str, role_x: str, formes_x: list[str] | str, role_y: str, formes_y: list[str] | str) -> None:
        """UN événement, entre les graphies canoniques des deux personnes (`canonique`) ; chaque autre graphie est un lien `alias` de la
        canonique (« edward iv of england →alias→ edward iv »), jamais un second événement : deux événements pour le même fait sont des
        jumeaux — on en modifie un, l'autre répond encore (le test d'éditabilité du marcheur ratait 14 / 100 pour cela)."""
        formes_x = [formes_x] if isinstance(formes_x, str) else formes_x
        formes_y = [formes_y] if isinstance(formes_y, str) else formes_y
        x, y = canonique(formes_x), canonique(formes_y)
        if not x or not y or x == y:
            return
        cle = (verbe, role_x, x, role_y, y)
        if cle not in vus:
            vus.add(cle)
            evenements.append((verbe, [(role_x, x), (role_y, y)], False))
        for canon, autres in ((x, formes_x), (y, formes_y)):
            for a in autres:
                if a and a != canon and (canon, ROLE_ALIAS, a) not in liens:
                    liens.append((canon, ROLE_ALIAS, a))

    def formes(p: int, exclus: set[int]) -> list[str]:
        """Les désignations de `p` ; le titre de l'article d'abord si `p` en est un morceau (« Tögüs Temür » → « uskhal khan tögüs temür »)."""
        f, _, _ = designations(mots, p, exclus)
        # un morceau de plusieurs mots seulement : « Dillon » dans « John Francis Dillon » est un frère qui porte le même nom, pas l'article
        # (avec le titre en tête, la graphie canonique du frère devenait celle de l'article, et le fait disparaissait)
        # et jamais quand une désignation porte un ordinal, un numéral ou une marque de génération que le titre n'a pas : « George Compton,
        # 4th Earl of Northampton » dans l'article du 6e comte est son père (le titre en tête faisait enfant = parent, et le fait disparaissait)
        if " " in mots[p].base and _morceau_du_titre(mots, p, titre) and not _distingue_du_titre(f, forme_du_titre(titre)):
            f = [forme_du_titre(titre)] + [x for x in f if x != forme_du_titre(titre)]
        return f

    # 1. « son of Y and Z » et les parents coordonnés — d'abord, pour consommer les « his wife Z » qui en font partie
    for k, m in enumerate(mots):
        if _parente(m.base) not in ENFANTS or m.categorie != "NOUN" or _possesseur(mots, k) is not None or _belle_famille(mots, k):
            continue
        x = _porteur(mots, k)
        if x is None or not _est_personne_x(mots, x, titre):
            continue
        parents, pris = _parents_de(mots, k, consommes)
        if not parents:
            continue
        consommes.update(pris)
        consommes.add(k)
        nom_x = _nom_x(mots, x, titre)
        exclus = {k, x} | {p for p, _, _ in parents}
        for p, role, _ in parents:
            emettre("parent", "enfant", nom_x, role, formes(p, exclus - {p}))
        # « son of Y and his wife Z » : Y et Z sont mariés
        epoux = [p for p, _, w in parents if w is None]
        conjoints = [p for p, _, w in parents if w is not None]
        if len(epoux) == 1 and len(conjoints) == 1:
            emettre("conjoint", "epoux", formes(epoux[0], exclus - {epoux[0]}), "epoux", formes(conjoints[0], exclus - {conjoints[0]}))

    # 7. « X was born in L to Y and Z » : les parents sont les compléments de « to » du verbe « bear »
    for k, m in enumerate(mots):
        if m.categorie != "VERB" or m.base != "bear":
            continue
        pour = [q for prep in _enfants(mots, k, ("prep",)) if mots[prep].base == "to" for q in _pobj_de(mots, prep)]
        if not pour:
            continue
        x = _sujet_de(mots, k)
        if x is None and mots[k].relation in ("acl", "relcl") and mots[k].gouverneur >= 0 and _nom_propre(mots, mots[k].gouverneur):
            x = mots[k].gouverneur
        if x is None and mots[k].relation in ("ROOT", "advcl") and titre:
            x = TITRE   # « Born in Holbeck, Leeds, England to Thomas Tomlinson Cussons and his wife » : un fragment, la personne est l'article
        if x is None or not _est_personne_x(mots, x, titre):
            continue
        candidats = [c for q in pour for c in [q] + _conjoints_de(mots, q)]
        parents, pris = _parents_de(mots, k, consommes, candidats)
        if not parents:
            continue
        consommes.update(pris)
        nom_x = _nom_x(mots, x, titre)
        exclus = {k, x} | {p for p, _, _ in parents}
        for p, role, _ in parents:
            emettre("parent", "enfant", nom_x, role, formes(p, exclus - {p}))

    for k, m in enumerate(mots):
        if k in consommes or m.categorie not in ("NOUN", "PROPN", "ADJ", "VERB"):
            continue
        # 5. les verbes de mariage : « X married Y », « X was married to Y »
        if m.base in VERBES_MARIAGE or (m.base == "married" and m.categorie == "ADJ"):
            x = _sujet_de(mots, k) if m.categorie == "VERB" else (_sujet_de(mots, m.gouverneur) if m.gouverneur >= 0 else None)
            if x is None or not _est_personne_x(mots, x, titre):
                continue
            cibles = [c for c in _enfants(mots, k, ("dobj",)) if _est_personne(mots, c)]
            for prep in _enfants(mots, k, ("prep",)):
                if mots[prep].base == "to":
                    cibles += [q for q in _pobj_de(mots, prep) if _est_personne(mots, q)]
            if not cibles:
                # « married to barrister and judge Trygve Lange-Nielsen » : la personne est plus loin dans le sous-arbre — mais pas un
                # complément de lieu ou de temps (« married in Ferghana Valley »)
                cibles = [c for c in _sous_arbre(mots, k) if c != k and c != x and _est_personne(mots, c)
                          and mots[c].relation not in ("nsubj", "nsubjpass", "poss")
                          and not (mots[c].relation == "pobj" and mots[c].prefixe not in ("to", "with"))][:1]
            for c in cibles:
                for y in [c] + [z for z in _conjoints_de(mots, c) if _est_personne(mots, z)]:
                    emettre("conjoint", "epoux", _nom_x(mots, x, titre), "epoux", formes(y, {k, x}))
            continue
        mot = _parente(m.base)
        if m.categorie != "NOUN" or (mot is None and m.base != "marriage") or _belle_famille(mots, k):
            continue
        possesseur = _possesseur(mots, k)
        if m.base == "marriage":
            # « her marriage to Y »
            if possesseur is None:
                continue
            for prep in _enfants(mots, k, ("prep",)):
                if mots[prep].base == "to":
                    for q in _pobj_de(mots, prep):
                        if _est_personne(mots, q):
                            emettre("conjoint", "epoux", _nom_x(mots, possesseur, titre), "epoux", formes(q, {k, possesseur}))
            continue
        if possesseur is not None:
            # 2, 4, 5, 6 : « his father Y », « his son Y », « his wife Y », « his brother Y » — le possesseur est la personne dont on parle
            nom_p = _nom_x(mots, possesseur, titre)
            pronom = mots[possesseur].forme.lower()
            role_p = "pere" if pronom == "his" else "mere" if pronom == "her" else _sexe(_titre_devant(mots, possesseur))
            personnes = _personne_nommee(mots, k, {possesseur, k})
            for y in personnes:
                fy = formes(y, {k, possesseur})
                if mot in PARENTS:
                    emettre("parent", "enfant", nom_p, PARENTS[mot], fy)
                elif mot in ENFANTS:
                    emettre("parent", "enfant", fy, role_p, [nom_p])
                elif mot in CONJOINTS:
                    emettre("conjoint", "epoux", nom_p, "epoux", fy)
                elif mot in FRATRIE:
                    emettre("frere_soeur", "membre", nom_p, "membre", fy)
            if not personnes and mot in ENFANTS:
                # « Shah Jahan was the most competent of Emperor Jahangir's four sons » : l'enfant est le sujet de la phrase
                x = _porteur(mots, k)
                if x is not None and x != possesseur and _est_personne_x(mots, x, titre):
                    emettre("parent", "enfant", _nom_x(mots, x, titre), role_p, formes(possesseur, {k, x}))
            continue
        # 3, 5, 6 sans possesseur : « X is the father/wife/brother of Y »
        if mot == "consort" and (m.base.split(" ")[0] in TITRES or any(mots[c].base in TITRES for c in _enfants(mots, k, ("compound",)))):
            continue   # « the Queen consort of Ferghana Valley » : un royaume, pas un époux
        x = _porteur(mots, k)
        if x is None or not _est_personne_x(mots, x, titre):
            continue
        nom_x = _nom_x(mots, x, titre)
        cibles: list[int] = []
        for prep in _enfants(mots, k, ("prep",)):
            if mots[prep].base == "of":
                for q in _pobj_de(mots, prep):
                    cibles += [c for c in [q] + _conjoints_de(mots, q) if _est_personne(mots, c)]
        for y in cibles:
            fy = formes(y, {k, x} | set(cibles) - {y})
            if mot in PARENTS:
                emettre("parent", "enfant", fy, PARENTS[mot], [nom_x])
            elif mot in CONJOINTS:
                emettre("conjoint", "epoux", nom_x, "epoux", fy)
            elif mot in FRATRIE:
                emettre("frere_soeur", "membre", nom_x, "membre", fy)
    if titre and _titre_est_une_oeuvre(mots, titre):
        forme = forme_du_titre(titre)
        evenements = [e for e in evenements if all(valeur != forme for _, valeur in e[1])]
    return evenements, liens


if os.environ.get("CORTEX_SANS_PARENTE"):
    # aide à la mesure : `CORTEX_SANS_PARENTE=1 python poc/ingestion/vers_takalaya.py …` ingère SANS cette règle, pour chiffrer sa
    # contribution seule (la base de référence « tout sauf la parenté », comparée à la même base avec la règle)
    pass
else:
    inscrire_regle(regle)

# `vers_takalaya.py` est lancé par son chemin (`python poc/ingestion/vers_takalaya.py`) : il tourne sous le nom `__main__`, et l'import
# ci-dessus (`ingestion.vers_takalaya`) charge une SECONDE copie du module, avec sa propre liste `REGLES_RELATIONS`. Sans ce qui suit, la
# règle s'inscrit dans la copie et l'ingestion (qui parcourt la liste du script) ne la voit jamais — mesuré : mêmes compteurs qu'avant.
# La correction propre est dans `vers_takalaya.py` (`charger_regles` doit recopier la liste du module importé) ; ceci est le palliatif local.
_script = sys.modules.get("__main__")
if not os.environ.get("CORTEX_SANS_PARENTE") and _script is not None and hasattr(_script, "inscrire_regle") \
        and getattr(_script, "__file__", "").endswith("vers_takalaya.py"):
    _script.inscrire_regle(regle)
