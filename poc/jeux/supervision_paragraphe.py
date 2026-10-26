#!/usr/bin/env python3
"""Le jeu du lecteur au niveau du paragraphe (PLAN-INTELLECT §8.8 étape 3, §7.4 « Le lecteur au niveau du paragraphe »).

    .venv/bin/python poc/jeux/supervision_paragraphe.py --processus 10

À quoi ça sert : le lecteur actuel (`ingestion/lecteur.py`) juge une paire (sujet, objet) DANS UNE PHRASE, après que des règles ont découpé
les noms et ramené certains pronoms. Le lecteur au niveau du paragraphe lit l'article entier : il trouve les noms (débuts et fins), regroupe
les mentions d'une même entité (le titre, « he », « the film », le nom de famille seul) et dit les faits entre entités. Il lui faut, pour
chaque paragraphe, ces trois choses étiquetées. 2Wiki les donne à distance : les faits de preuve des questions (sujet, relation, objet) et
leurs paragraphes.

Exemple : le paragraphe « Xawery Żuławski » (« Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. … He is the son
of actress Małgorzata Braunek and director Andrzej Żuławski. ») avec les faits de preuve (Xawery Żuławski, mother, Małgorzata Braunek) et
(Xawery Żuławski, date of birth, 22 December 1971) donne : les mentions « Xawery Żuławski » [0, 15) et « He » → entité 0 (le titre),
« Małgorzata Braunek » → entité 1, « 22 December 1971 » → entité 2 (une date), « Warsaw », « Polish » (le pays par l'adjectif), « Andrzej
Żuławski » → d'autres entités ; les faits (0, mother, 1) et (0, date of birth, 2) ; le fait mother est marqué « coréférence » : la phrase de
l'objet ne nomme pas le sujet (« He is the son of … »).

Ce qu'il fait :
- **première passe** sur `train.json` : les paires (sujet, objet) connues comme faits de preuve n'importe où dans train
  (`supervision_distante.premiere_passe`, pour ne jamais faire d'une paire connue un négatif) ;
- **deuxième passe** par fichier (train, dev) : chaque paragraphe distinct (titre + texte) reçoit l'union des faits de preuve de toutes les
  questions qui le citent dans leur contexte (2Wiki réutilise le même paragraphe dans des centaines de questions), et l'union de leurs phrases
  de preuve (`supporting_facts`) ; un paragraphe de train dont le texte est aussi un paragraphe de dev est écarté (dev est l'évaluation) ;
- **l'alignement** (`aligner_paragraphe`) sur 10 ouvriers au plus : les mentions du titre, puis celles des noms des faits (du plus long au plus
  court : un nom déjà placé ne se recouvre pas), puis les autres noms propres, dates et adjectifs de pays du texte, puis les pronoms et les
  descriptions (« the film ») ; les faits dont le sujet (le titre, ou un nom écrit) et l'objet se retrouvent ; les paires d'entités à ne pas
  prendre pour des négatifs (connues ailleurs, ou annoncées par « born », « son of », « ( » : `supervision_distante.annonce_une_relation`).
Les appariements des noms sont ceux de la supervision distante (`supervision_distante.chercher_objet` et ses morceaux : nom entier, sans
parenthèse, sans titre de noblesse, pays par l'adjectif, nom court unique, dates sous toutes leurs écritures).

Sorties (`poc/data/jeux/2wiki/supervision_paragraphe/`) : `train.jsonl`, `validation.jsonl` (un paragraphe de train sur 20, tiré par le
hachage du titre : le calage des seuils), `dev.jsonl`, `stats.json`. Une ligne = un paragraphe :
{"titre", "texte", "phrases": [[début, fin], …] (caractères), "mentions": [[début, fin, genre, entité], …] (genre : nom, date, pronom,
description), "entites": [{"nom", "genre"}] (genre : titre, nom, date, pronom ; l'entité 0 est toujours le titre), "faits": [[sujet, relation,
objet, coréférence, fusion, nom du sujet, nom de l'objet], …], "ignorer": [[sujet, objet], …], "source"}.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.lecteur import RELATIONS  # noqa: E402
from ingestion.regles.lieux import PAYS_DE_L_ADJECTIF  # noqa: E402
from jeux.supervision_distante import (DATES, LIAISONS, NOMS_PROPRES, RELATIONS_DANS_SON_ARTICLE, TITRES, annonce_une_relation,  # noqa: E402
                                       SUFFIXES, base_de_date, cle_objet, cles_de_lentite, ecritures_du_pays, est_son_article, lire_questions,
                                       motif, nom_court, nom_court_unique, premiere_passe, sans_parenthese, sans_titre_de_noblesse)

DOSSIER_SORTIE = RACINE_POC / "data" / "jeux" / "2wiki" / "supervision_paragraphe"
PART_VALIDATION = 20                      # un paragraphe de train sur 20 va à la validation
GENRES_MENTION = ("nom", "date", "pronom", "description")

PRONOMS_MASCULINS = frozenset({"he", "him", "his", "himself"})
PRONOMS_FEMININS = frozenset({"she", "her", "hers", "herself"})
PRONOMS_NEUTRES = frozenset({"it", "its", "itself"})
PRONOM = re.compile(r"(?<!\w)(he|him|his|himself|she|her|hers|herself|it|its|itself)(?!\w)", re.IGNORECASE)
NOMS_D_OEUVRE = ("film|movie|album|song|single|novel|book|series|show|play|opera|musical|documentary|game|poem|painting|band|group|"
                 "company|magazine|newspaper|journal|station|programme|program|sitcom|drama|comedy|anime|manga|ep")
DESCRIPTION = re.compile(rf"(?<!\w)(?:the|this|that)\s+(?:{NOMS_D_OEUVRE})(?!\w)", re.IGNORECASE)
# les relations qui font d'un sujet une personne, ou une œuvre
RELATIONS_DE_PERSONNE = frozenset({"date of birth", "date of death", "place of birth", "place of death", "place of burial", "father",
                                   "mother", "spouse", "sibling", "child", "country of citizenship", "educated at", "employer",
                                   "occupation", "cause of death", "award received"})
RELATIONS_D_OEUVRE = frozenset({"director", "performer", "composer", "producer", "publisher", "publication date", "country of origin"})
# les mots qui ouvrent une phrase sans faire partie du nom qui suit (« In Warsaw », « His Majesty » non : seulement ceux-ci)
MOTS_D_OUVERTURE = frozenset({"in", "on", "at", "after", "before", "during", "from", "since", "until", "by", "with", "for", "as", "when",
                              "while", "although", "however", "later", "also", "he", "she", "it", "his", "her", "its", "they", "their",
                              "this", "that", "these", "those", "there", "both", "each", "then", "but", "and", "or", "a", "an", "born",
                              "following", "according", "despite", "because", "if", "though", "upon", "between", "among", "under", "over",
                              "directed", "written", "produced", "starring", "released", "located", "based", "set", "named", "known",
                              "composed", "published", "founded", "originally", "together", "unlike", "like", "throughout", "within"})
LE = frozenset({"the"})
OUVERTURE = re.compile(rf"^\s*({NOMS_PROPRES.pattern})\s*(?:\(|,|is\b|was\b|were\b|are\b|\[)")


# ---------------------------------------------------------------------------------------------------------------------------------
# Les morceaux

def texte_et_phrases(phrases: list[str]) -> tuple[str, list[tuple[int, int]]]:
    """Le texte du paragraphe (les phrases de 2Wiki jointes par une espace) et les bornes de chaque phrase en caractères.

    À quoi ça sert : le lecteur lit le texte entier ; les phrases servent aux marques (coréférence, phrases de preuve).
    Exemple : ["A is B.", "He died."] → ("A is B. He died.", [(0, 7), (8, 16)]).
    """
    bornes, position = [], 0
    for p in phrases:
        bornes.append((position, position + len(p)))
        position += len(p) + 1
    return " ".join(phrases), bornes


def phrase_de(bornes: list[tuple[int, int]], position: int) -> int:
    """Le rang de la phrase qui contient le caractère `position` (la dernière phrase si on est au-delà).
    Exemple : bornes [(0, 7), (8, 16)], position 9 → 1."""
    for i, (d, f) in enumerate(bornes):
        if position < f:
            return i
    return max(0, len(bornes) - 1)


def chevauche(d: int, f: int, occupes: list[tuple[int, int]]) -> bool:
    """Vrai si [d, f) recouvre l'une des plages occupées. Exemple : (3, 8) et [(0, 4)] → vrai ; (4, 8) → faux."""
    return any(d < f2 and f > d2 for d2, f2 in occupes)


def cles_du_nom(nom: str) -> set[str]:
    """Les écritures normalisées sous lesquelles un nom désigne la même entité : entier, sans parenthèse, sans titre de noblesse.

    Exemple : « Prince Rupert of the Rhine (1619) » → {« prince rupert of the rhine 1619 », « prince rupert of the rhine », « rupert of the
    rhine »} ; la ponctuation devient une espace (« Polish-Russian War » → « polish russian war »).
    """
    formes = {nom, sans_parenthese(nom), sans_titre_de_noblesse(sans_parenthese(nom))}
    return {c for c in (normaliser(f) for f in formes) if c}


def normaliser(texte: str) -> str:
    """Minuscules, ponctuation en espaces, espaces simples : « St. Austell, Cornwall » → « st austell cornwall »."""
    return " ".join(re.sub(r"[^\w\s]", " ", texte.lower()).split())


def occurrences_du_nom(texte: str, nom: str, occupes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Toutes les occurrences d'un nom dans le texte, hors des plages occupées, sous ses écritures (les appariements de la supervision
    distante) : le nom entier, sans parenthèse, sans titre de noblesse, le pays par ses autres écritures, le nom court s'il ne désigne que
    lui dans le paragraphe.

    À quoi ça sert : les mentions d'une entité, toutes, pas seulement celle de la phrase de preuve.
    Exemple : « Robert North Bradbury » dans « Robert N. Bradbury( March 23, 1886 …) … Bradbury directed … » → les deux « Bradbury » (le nom
    court, seul de ce nom dans le paragraphe) ; « United States » dans « … an American film director » → « American ».
    Ce qu'elle fait : chaque écriture, de la plus précise à la plus courte ; une occurrence qui recouvre une plage occupée ou une occurrence
    déjà prise est écartée.
    """
    formes = [nom, sans_parenthese(nom), sans_titre_de_noblesse(sans_parenthese(nom))] + ecritures_du_pays(nom)
    court = nom_court_unique(nom, texte)
    if court:
        formes.append(court)
    pris: list[tuple[int, int]] = []
    vus: set[str] = set()
    for forme in formes:
        if not forme or forme.lower() in vus:
            continue
        vus.add(forme.lower())
        m = motif(forme)
        if m is None:
            continue
        for trouve in m.finditer(texte):
            d, f = trouve.start(), trouve.end()
            if not chevauche(d, f, occupes) and not chevauche(d, f, pris):
                pris.append((d, f))
    return sorted(pris)


def occurrences_de_la_date(texte: str, objet: str, bornes: list[tuple[int, int]], preuves: set[int],
                           occupes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Les occurrences d'une date de preuve : même base (« May 13, 1877 » = « 13 May 1877 »), ou même année dans une phrase de preuve
    seulement (« In 2017, she … » ne dit pas la date complète « 7 February 2017 »). Exemple : objet « 22 December 1971 » dans « Xawery
    Żuławski (born 22 December 1971 in Warsaw) » → [(22, 38)]."""
    base = base_de_date(objet)
    if not base:
        return []
    sortie = []
    for d in DATES.finditer(texte):
        if chevauche(d.start(), d.end(), occupes):
            continue
        b = base_de_date(d.group(0))
        if b == base or (b and b[2:6] == base[2:6] and phrase_de(bornes, d.start()) in preuves):
            sortie.append((d.start(), d.end()))
    return sortie


# entre deux morceaux d'un même nom : « Orry- Kelly », « Caliph al-Walid I », « Hajjaj ibn Yusuf »
ENTRE_DEUX_MORCEAUX = re.compile(r"[-–]\s?|\s+(?:al|el|ad|ar|as|at|an|ash|az|ul)[-–]\s?|\s+(?:ibn|bin|bint|ben|abu|bar|ap|mac|mc)\s+")
# « James Tuchet, 5th Baron Audley », « Sir Arthur Gore, 2nd Baronet », « Johann VI, Count of Nassau-Dillenburg » : un nom suivi d'une virgule,
# d'un ordinal facultatif et d'un titre (« … of Lieu » quand il n'y a pas d'ordinal) est UN nom — celui que 2Wiki écrit dans ses preuves
ORDINAL = re.compile(r",\s*(?:the\s+)?(\d+(?:st|nd|rd|th)\s+)?$")
TITRES_DE_RANG = frozenset(TITRES) | {"baronet", "lord", "lady", "elector", "margrave", "landgrave", "marquess", "viscount", "chief", "sultan"}


def noms_propres(texte: str, debut: int = 0) -> list[tuple[int, int]]:
    """Les noms propres d'un texte (`_noms_propres_bruts`), recollés quand deux morceaux forment un nom : séparés par « - » (2Wiki écrit
    « Orry- Kelly », « Tim Berners- Lee ») ou par une particule (« Caliph al-Walid I », « Hajjaj ibn Yusuf ») ; un nom suivi de
    « , 5th Baron Audley » ou « , Count of Nassau-Dillenburg » (`ORDINAL`, `TITRES_DE_RANG`).
    Exemple : « son of James Tuchet, 5th Baron Audley (c. 1398) » → [« James Tuchet, 5th Baron Audley »] ; « born in Paris, France » →
    [« Paris », « France »] (« France » n'est pas un titre)."""
    bruts = _noms_propres_bruts(texte)
    sortie: list[tuple[int, int]] = []
    for d, f in bruts:
        if sortie:
            entre = texte[sortie[-1][1]:d]
            premier = texte[d:f].split()[0].strip(".,").lower() if texte[d:f].split() else ""
            rang = ORDINAL.fullmatch(entre)
            titre_suit = premier in TITRES_DE_RANG and (bool(rang and rang.group(1)) or " of " in texte[d:f])
            if ENTRE_DEUX_MORCEAUX.fullmatch(entre) or (rang and titre_suit):
                sortie[-1] = (sortie[-1][0], f)
                continue
        sortie.append((d, f))
    return [(debut + d, debut + f) for d, f in sortie]


def _noms_propres_bruts(texte: str) -> list[tuple[int, int]]:
    """Les suites de mots à majuscule d'un texte (`supervision_distante.NOMS_PROPRES`), rognées des mots qui ouvrent une phrase sans être
    du nom (« In Warsaw » → « Warsaw », « The film » → rien) ; un « The » qui ouvre un nom de deux mots ou plus est gardé (« The Mask of Fu
    Manchu »). Exemple : « In 1995 he graduated National Film School in Łódź. » → [« National Film School », « Łódź »] (les positions)."""
    sortie = []
    morceaux = []
    for n in NOMS_PROPRES.finditer(texte):
        # « … Orry- Kelly. Yu's film » : un point après un mot de trois lettres ou plus, suivi d'une espace, finit la phrase
        bornes = [0] + [m.end() for m in re.finditer(r"(?<=\w{3})\.\s+", n.group(0))] + [len(n.group(0))]
        morceaux += [(n.start() + a, n.group(0)[a:b]) for a, b in zip(bornes, bornes[1:]) if n.group(0)[a:b].strip()]
    for depart, morceau in morceaux:
        mots = list(re.finditer(r"\S+", morceau))
        while mots:
            premier = mots[0].group(0).strip(".,'’").lower()
            if premier in MOTS_D_OUVERTURE or (premier in LE and len(mots) < 3):
                mots = mots[1:]
            else:
                break
        if not mots:
            continue
        d, f = depart + mots[0].start(), depart + mots[-1].end()
        possessif = re.search(r"['’]s?$", texte[d:f])
        if possessif:
            f = d + possessif.start()
        while f > d and texte[f - 1] in ".,'’":
            f -= 1
        if len(mots) > 1 and mots[-1].group(0).strip(".,").lower() in MOTS_D_OUVERTURE:   # « … Łódź. He »
            f = depart + mots[-2].end()
            while f > d and texte[f - 1] in ".,'’":
                f -= 1
        if len(re.findall(r"\w", texte[d:f])) >= 2:
            sortie.append((d, f))
    return sortie


SYNONYMES_D_OEUVRE = ({"film", "movie", "documentary", "drama", "comedy"}, {"series", "show", "programme", "program", "sitcom"},
                      {"band", "group"}, {"song", "single"}, {"novel", "book"})


def noms_de_l_oeuvre(titre: str, premiere_phrase: str) -> set[str]:
    """Les noms communs par lesquels l'article désigne son œuvre : le nom de la parenthèse du titre, sinon le premier nom d'œuvre de la
    première phrase après « is a » / « was an », avec ses synonymes ; vide si rien ne le dit (aucune description n'est alors rattachée).
    Exemple : (« Tom at the Farm », « Tom at the Farm is a 2013 Canadian psychological thriller film directed by … ») → {film, movie,
    documentary, drama, comedy} : « The film » se rattache au titre, « the play » (la pièce adaptée) non."""
    parenthese = re.search(r"\(([^)]*)\)\s*$", titre)
    trouve = None
    if parenthese:
        m = re.search(rf"\b({NOMS_D_OEUVRE})\b", parenthese.group(1).lower())
        trouve = m.group(1) if m else None
    if trouve is None:
        m = re.search(rf"\b(?:is|was|are|were)\s+(?:a|an|the)\b[^.]{{0,100}}?\b({NOMS_D_OEUVRE})\b", premiere_phrase, re.IGNORECASE)
        trouve = m.group(1).lower() if m else None
    if trouve is None:
        return set()
    return next((groupe for groupe in SYNONYMES_D_OEUVRE if trouve in groupe), {trouve})


def genre_de_l_article(faits_du_titre: list[str], texte: str, titre: str) -> str:
    """« personne », « oeuvre » ou « autre » : de quoi parle l'article, pour savoir à qui renvoient « he », « it », « the film ».

    Exemple : un article dont le titre est le sujet d'un fait « date of birth » → personne ; « director » → œuvre ; sans fait, la parenthèse
    du titre (« (film) ») ou le nombre de pronoms (« he » plus souvent que « it » → personne).
    """
    relations = set(faits_du_titre)
    if relations & RELATIONS_DE_PERSONNE and not relations & RELATIONS_D_OEUVRE:
        return "personne"
    if relations & RELATIONS_D_OEUVRE:
        return "oeuvre"
    parenthese = re.search(r"\(([^)]*)\)\s*$", titre)
    if parenthese and re.search(rf"\b(?:{NOMS_D_OEUVRE})\b", parenthese.group(1).lower()):
        return "oeuvre"
    pronoms = Counter(m.group(1).lower() for m in PRONOM.finditer(texte))
    personne = sum(pronoms[p] for p in PRONOMS_MASCULINS | PRONOMS_FEMININS)
    return "personne" if personne > sum(pronoms[p] for p in PRONOMS_NEUTRES) else "autre"


def est_une_forme_du_titre(nom: str, titre: str) -> bool:
    """Un nom de deux mots ou plus dont tous les mots sont dans le titre, dans le même ordre au début : dans l'article « Ptolemy VI
    Philometor », le sujet « Ptolemy VI » d'un fait est le titre. Exemple : (« Ptolemy VI », « Ptolemy VI Philometor ») → vrai ; (« Ptolemy »,
    « Ptolemy VI Philometor ») → faux (un seul mot) ; (« Ptolemy VIII », …) → faux."""
    mots = normaliser(sans_parenthese(nom)).split()
    du_titre = normaliser(sans_parenthese(titre)).split()
    return len(mots) >= 2 and du_titre[:len(mots)] == mots


def est_un_fusionnable(nom: str, texte: str, occurrences: list[tuple[int, int]]) -> bool:
    """Le cas « fusion » : un nom long ou coupé, que l'analyse en phrase fusionne ou coupe mal — trois mots ou plus, ou une liaison (« Joan
    of France »), ou une occurrence suivie d'une virgule et d'un nom (« Santa Cruz Department, Bolivia »). Exemple : « Lamberto Bava » →
    faux ; « Santa Cruz Department » → vrai (trois mots)."""
    mots = re.findall(r"\w+", sans_parenthese(nom))
    if len(mots) >= 3 or any(m.lower() in LIAISONS - {"and", "the"} for m in mots[1:]):
        return True
    return any(re.match(r"\s*,\s*[A-ZÀ-Ý]", texte[f:f + 4]) for _, f in occurrences)


# ---------------------------------------------------------------------------------------------------------------------------------
# L'alignement d'un paragraphe

def aligner_paragraphe(titre: str, phrases: list[str], faits: list[tuple[str, str, str]], preuves: set[int],
                       paires_connues: dict[str, set[str]] | None = None,
                       declencheurs: list[tuple[int, int, int, str, str]] | None = None) -> dict:
    """Un paragraphe et ses faits de preuve → ses mentions, ses entités, ses faits entre entités et les paires à ne pas prendre pour des
    négatifs (le format d'une ligne du jeu, voir l'en-tête).

    À quoi ça sert : c'est l'étiquette complète que le lecteur au niveau du paragraphe apprend (mentions, regroupement, faits).
    Exemple : titre « Lothair II », phrases [« Lothair II (835 –) was the king of Lotharingia from 855 until his death. », « He was the
    second son of Emperor Lothair I and Ermengarde of Tours. »], fait (Lothair II, mother, Ermengarde of Tours) → mentions « Lothair II »,
    « his », « He » (entité 0), « Ermengarde of Tours » (entité 1), « Lotharingia », « Emperor Lothair I », « 835 », « 855 » ; le fait
    (0, mother, 1), marqué coréférence (la phrase de l'objet dit « He ») et fusion (« of » dans le nom).
    Ce qu'elle fait : (1) les mentions du titre ; si la première phrase n'en a aucune et s'ouvre sur un nom suivi de « ( », « , », « is »,
    « was », ce nom est le titre écrit autrement (« Charles Peckham Day( born … » pour « Charlie Day ») ; (2) les noms des faits, du plus
    long au plus court, puis leurs dates ; (3) les faits retrouvés (le sujet est le titre ou un nom écrit ; un sujet autre que le titre doit
    être dans la phrase de l'objet ou une voisine ; les relations de pays seulement dans l'article du sujet) ; (4) les autres noms propres,
    dates et adjectifs de pays, regroupés par leur écriture, un nom d'un mot rattaché au seul nom plus long qui le finit (« Bradbury ») ;
    (5) les pronoms et descriptions selon le genre de l'article ; (6) les paires ignorées. `declencheurs` : des faits du titre posés par
    les déclencheurs sûrs de la supervision distante (`train.declencheurs.jsonl` : « He was born in Oslo » → place of birth), chacun (rang
    de la phrase, début et fin de l'objet dans la phrase, relation, objet) ; leur objet est placé après les noms des faits.
    """
    texte, bornes = texte_et_phrases(phrases)
    mentions: list[list] = []
    occupes: list[tuple[int, int]] = []
    entites: list[dict] = [{"nom": titre, "genre": "titre"}]
    entite_du_nom: dict[str, int] = {c: 0 for c in cles_du_nom(titre)}
    entite_de_la_date: dict[str, int] = {}

    def ajouter(d: int, f: int, genre: str, e: int) -> None:
        mentions.append([d, f, genre, e])
        occupes.append((d, f))

    # (1) le titre
    for d, f in occurrences_du_nom(texte, titre, occupes):
        ajouter(d, f, "nom", 0)
    if bornes and not any(m[3] == 0 and m[0] < bornes[0][1] for m in mentions):
        ouverture = OUVERTURE.match(texte[:bornes[0][1]])
        if ouverture:
            d, f = ouverture.start(1), ouverture.end(1)
            while f > d and texte[f - 1] in ".,'’ ":
                f -= 1
            if not chevauche(d, f, occupes) and f - d >= 3:
                ajouter(d, f, "nom", 0)
    for d, f in noms_courts_du_titre(titre, texte, bornes, [(m[0], m[1]) for m in mentions if m[3] == 0]):
        if not chevauche(d, f, occupes):
            ajouter(d, f, "nom", 0)

    # (2) les noms et les dates des faits
    faits = [(s, r, o) for s, r, o in faits if r in RELATIONS]
    est_date = {o: bool(re.search(r"\d", o)) and base_de_date(o) is not None for _, _, o in faits}
    noms = set()
    for s, _, o in faits:
        if not est_son_article(titre, s):
            noms.add(s)
        if not est_date[o]:
            noms.add(o)
    occurrences_de: dict[str, list[tuple[int, int]]] = {}
    for nom in sorted(noms, key=lambda n: (-len(n), n)):
        deja = 0 if est_une_forme_du_titre(nom, titre) else next((entite_du_nom[c] for c in cles_du_nom(nom) if c in entite_du_nom), None)
        occ = occurrences_du_nom(texte, nom, occupes)
        if deja is not None:
            occurrences_de[nom] = [(m[0], m[1]) for m in mentions if m[3] == deja] + occ
            for d, f in occ:
                ajouter(d, f, "nom", deja)
            continue
        if not occ:
            continue
        e = len(entites)
        entites.append({"nom": nom, "genre": "nom"})
        for c in cles_du_nom(nom):
            entite_du_nom.setdefault(c, e)
        for d, f in occ:
            ajouter(d, f, "nom", e)
        occurrences_de[nom] = occ
    for _, _, o in faits:
        if not est_date[o] or o in occurrences_de:
            continue
        base = base_de_date(o)
        occ = occurrences_de_la_date(texte, o, bornes, preuves, occupes)
        if base in entite_de_la_date:
            e = entite_de_la_date[base]
        elif occ:
            e = len(entites)
            entites.append({"nom": o, "genre": "date"})
            entite_de_la_date[base] = e
        else:
            continue
        for d, f in occ:
            ajouter(d, f, "date", e)
        occurrences_de[o] = [(m[0], m[1]) for m in mentions if m[3] == e]
    faits_declencheurs: list[tuple[int, str, str]] = []
    for indice, d0, f0, r, objet in declencheurs or []:
        if indice >= len(bornes) or r not in RELATIONS:
            continue
        d, f = bornes[indice][0] + d0, bornes[indice][0] + f0
        meme = next((m for m in mentions if m[0] == d and m[1] == f), None)
        if meme is not None:
            e = meme[3]
        elif chevauche(d, f, occupes):
            continue
        else:
            e = next((entite_du_nom[c] for c in cles_du_nom(objet) if c in entite_du_nom), None)
            if e is None:
                e = len(entites)
                entites.append({"nom": objet, "genre": "nom"})
                for c in cles_du_nom(objet):
                    entite_du_nom.setdefault(c, e)
            ajouter(d, f, "nom", e)
        if e != 0:
            faits_declencheurs.append((e, r, objet))

    def entite_de(nom: str) -> int | None:
        if est_date.get(nom):
            return entite_de_la_date.get(base_de_date(nom))
        return next((entite_du_nom[c] for c in cles_du_nom(nom) if c in entite_du_nom), None)

    # (4) les autres noms propres, dates, adjectifs de pays
    premiere_entite_du_texte = len(entites)
    for d in DATES.finditer(texte):
        if chevauche(d.start(), d.end(), occupes):
            continue
        base = base_de_date(d.group(0)) or d.group(0)
        if base not in entite_de_la_date:
            entite_de_la_date[base] = len(entites)
            entites.append({"nom": d.group(0), "genre": "date"})
        ajouter(d.start(), d.end(), "date", entite_de_la_date[base])
    for d, f in [x for a, b in bornes for x in noms_propres(texte[a:b], a)]:
        if chevauche(d, f, occupes):
            continue
        nom = texte[d:f]
        cle = normaliser(nom)
        pays = PAYS_DE_L_ADJECTIF.get(nom.lower())
        if pays:
            cle = f"pays:{pays}"
        if cle not in entite_du_nom:
            entite_du_nom[cle] = len(entites)
            entites.append({"nom": nom, "genre": "nom"})
        ajouter(d, f, "nom", entite_du_nom[cle])
    _rattacher_les_noms_courts(texte, mentions, entites, premiere_entite_du_texte)

    # (5) les pronoms et les descriptions
    genre = genre_de_l_article([r for s, r, _ in faits if est_son_article(titre, s) or est_une_forme_du_titre(s, titre)] +
                               [r for _, r, _ in faits_declencheurs], texte, titre)
    pronoms = [(m.start(), m.end(), m.group(1).lower()) for m in PRONOM.finditer(texte) if not chevauche(m.start(), m.end(), occupes)]
    masculins = sum(p in PRONOMS_MASCULINS for *_, p in pronoms)
    feminins = sum(p in PRONOMS_FEMININS for *_, p in pronoms)
    du_titre = (PRONOMS_MASCULINS if masculins >= feminins else PRONOMS_FEMININS) if genre == "personne" else PRONOMS_NEUTRES
    for d, f, p in pronoms:
        if p in du_titre:
            ajouter(d, f, "pronom", 0)
        else:
            ajouter(d, f, "pronom", len(entites))
            entites.append({"nom": texte[d:f], "genre": "pronom"})
    if genre == "oeuvre":
        noms = noms_de_l_oeuvre(titre, texte[:bornes[0][1]] if bornes else texte)
        for m in DESCRIPTION.finditer(texte):
            if not chevauche(m.start(), m.end(), occupes) and m.group(0).split()[-1].lower() in noms:
                ajouter(m.start(), m.end(), "description", 0)

    # (3) les faits retrouvés
    sortie_faits: list[list] = []
    vus: set[tuple[int, str, int]] = set()
    for s, r, o, e_objet in [(s, r, o, None) for s, r, o in faits] + [(titre, r, o, e) for e, r, o in faits_declencheurs]:
        h = 0 if est_son_article(titre, s) or est_une_forme_du_titre(s, titre) else entite_de(s)
        t = entite_de(o) if e_objet is None else e_objet
        if h is None or t is None or h == t or (r in RELATIONS_DANS_SON_ARTICLE and h != 0) or entites[h]["genre"] == "date":
            continue
        phrases_t = {phrase_de(bornes, m[0]) for m in mentions if m[3] == t}
        phrases_h = {phrase_de(bornes, m[0]) for m in mentions if m[3] == h}
        nommees_h = {phrase_de(bornes, m[0]) for m in mentions if m[3] == h and m[2] == "nom"}
        if h != 0 and not any(abs(a - b) <= 1 for a in phrases_h for b in phrases_t):
            continue
        if (h, r, t) in vus:
            continue
        vus.add((h, r, t))
        coreference = not (nommees_h & phrases_t)
        fusion = (not est_date.get(o, False) and est_un_fusionnable(o, texte, occurrences_de.get(o, []))) or \
            (h != 0 and est_un_fusionnable(s, texte, occurrences_de.get(s, [])))
        sortie_faits.append([h, r, t, coreference, fusion, s, o])

    mentions.sort()
    return {"titre": titre, "texte": texte, "phrases": bornes, "mentions": mentions, "entites": entites, "faits": sortie_faits,
            "ignorer": paires_ignorees(texte, bornes, mentions, entites, sortie_faits, paires_connues or {}), "genre_article": genre}


def noms_courts_du_titre(titre: str, texte: str, bornes: list[tuple[int, int]], du_titre: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Les noms propres du texte qui contiennent le nom court du titre (`supervision_distante.nom_court` : le nom de famille), quand TOUS
    ceux qui le contiennent sont le titre : une mention déjà rattachée au titre, ou un nom fait des seuls mots du titre (et de liaisons).
    `nom_court_unique` refuse le nom de famille dès qu'un nom plus long le contient, même quand ce nom plus long est le titre écrit en entier.
    Exemple : article « Adolph Menzel », texte « Adolph Friedrich Erdmann von Menzel (1815 – 1905) … known as Adolph von Menzel … Menzel spent
    most of his life in Berlin » → « Adolph von Menzel » et « Menzel » (la première est déjà le titre) ; article « Mario Bava » avec « His son,
    Lamberto Bava » → rien (« Lamberto » n'est pas du titre)."""
    court = nom_court(titre)
    if not court:
        return []
    motif_court = motif(court)
    if motif_court is None:
        return []
    mots_du_titre = {x.lower() for x in re.findall(r"\w+", sans_parenthese(titre))} | LIAISONS | SUFFIXES
    noms = [(d, f) for a, b in bornes for d, f in noms_propres(texte[a:b], a) if motif_court.search(texte[d:f])]
    for d, f in noms:
        dedans = any(d >= d2 and f <= f2 for d2, f2 in du_titre)
        if not dedans and not {x.lower() for x in re.findall(r"\w+", texte[d:f])} <= mots_du_titre:
            return []
    return [(d, f) for d, f in noms if not any(d >= d2 and f <= f2 for d2, f2 in du_titre)]


def _rattacher_les_noms_courts(texte: str, mentions: list[list], entites: list[dict], premiere: int = 1) -> None:
    """Un nom d'un seul mot (une entité du texte, de rang ≥ `premiere` : pas un nom de fait) rattaché à l'entité dont un nom de plusieurs mots
    a ce mot pour nom court (`supervision_distante.nom_court` : le nom de famille, ou la tête avant une liaison), quand une seule entité est
    dans ce cas. Exemple : « Bradbury » après « Robert N. Bradbury » → la même entité ; « Jackson » quand le paragraphe a « Michael Jackson »
    et « Joseph Jackson » → laissé seul (deux candidats) ; « Egypt » n'est pas « Cleopatra I of Egypt » (le nom court est « Cleopatra »).
    Modifie `mentions` en place."""
    textes_de: dict[int, set[str]] = {}
    for d, f, genre, e in mentions:
        if genre == "nom":
            textes_de.setdefault(e, set()).add(texte[d:f])
    textes_de.setdefault(0, set()).add(entites[0]["nom"])
    remplacer: dict[int, int] = {}
    for e, textes in textes_de.items():
        if e < premiere or entites[e]["genre"] != "nom" or any(len(t.split()) > 1 for t in textes):
            continue
        mot = normaliser(next(iter(textes)))
        candidats = set()
        for e2, textes2 in textes_de.items():
            if e2 == e:
                continue
            for t in textes2:
                court = nom_court(t)
                if court and normaliser(court) == mot:
                    candidats.add(e2)
        if len(candidats) == 1:
            remplacer[e] = candidats.pop()
    for m in mentions:
        if m[3] in remplacer:
            m[3] = remplacer[m[3]]


def paires_ignorees(texte: str, bornes: list[tuple[int, int]], mentions: list[list], entites: list[dict], faits: list[list],
                    paires_connues: dict[str, set[str]]) -> list[list[int]]:
    """Les paires (sujet, objet) d'entités qui ne sont pas des faits du paragraphe mais qu'on ne prend pas pour des négatifs : la paire est
    connue comme fait de preuve ailleurs dans train, ou le sujet est le titre et une mention de l'objet est annoncée par ce qui la précède
    (« born 22 December 1971 », « son of Robert I », « directed by … » : `supervision_distante.annonce_une_relation`).

    À quoi ça sert : 2Wiki ne met en preuve qu'une partie des faits d'un paragraphe ; la date de naissance d'un acteur dont aucune question ne
    demande la naissance n'est pas un « aucune ». Exemple : l'article de Xawery Żuławski sans fait « place of birth » : (0, Warsaw) est
    ignorée (« born … in Warsaw » annonce une relation).
    """
    cles: dict[int, set[str]] = {}
    for d, f, genre, e in mentions:
        if genre in ("nom", "date"):
            cles.setdefault(e, set()).update(cles_de_lentite(texte[d:f]) | {cle_objet(texte[d:f])})
    for e, ent in enumerate(entites):
        if ent["genre"] != "pronom":
            cles.setdefault(e, set()).update(cles_de_lentite(ent["nom"]) | {cle_objet(ent["nom"])})
    faits_paires = {(h, t) for h, _, t, *_ in faits}
    annoncees: set[int] = set()
    for d, f, genre, e in mentions:
        if genre in ("nom", "date"):
            i = phrase_de(bornes, d)
            a, _ = bornes[i] if bornes else (0, len(texte))
            if annonce_une_relation(texte[a:bornes[i][1]] if bornes else texte, d - a, f - a, genre):
                annoncees.add(e)
    sortie = []
    for h in cles:
        if entites[h]["genre"] == "date":
            continue
        connus = set()
        for c in cles[h]:
            connus |= paires_connues.get(c, set())
        for t in cles:
            if t == h or (h, t) in faits_paires:
                continue
            if (connus & cles[t]) or (h == 0 and t in annoncees):
                sortie.append([h, t])
    return sortie


# ---------------------------------------------------------------------------------------------------------------------------------
# La construction

def mot_temoin(nom: str) -> str:
    """Le mot le plus long d'un nom (sans parenthèse ni titre), en minuscules : un test rapide de présence avant l'alignement. Pour une date,
    son année. Exemple : « Robert North Bradbury » → « bradbury » ; « March 23, 1886 » → « 1886 »."""
    if re.search(r"\d", nom):
        base = base_de_date(nom)
        if base:
            return base[2:6].lstrip("0") or base[2:6]
    mots = re.findall(r"\w+", sans_titre_de_noblesse(sans_parenthese(nom)).lower()) or re.findall(r"\w+", nom.lower())
    return max(mots, key=len) if mots else nom.lower()


def paragraphes_du_fichier(chemin: Path, exclus: set[str] | None = None) -> tuple[dict[str, dict], int]:
    """Les paragraphes distincts d'un fichier 2Wiki, chacun avec l'union des faits de preuve des questions qui le citent (ceux dont le sujet
    est l'article, ou dont le mot témoin du sujet et celui de l'objet sont dans le texte) et l'union de ses phrases de preuve ; rend aussi le
    nombre de questions. `exclus` : les clés de paragraphes à écarter (ceux de dev quand on lit train).
    Exemple : le paragraphe « Xawery Żuławski » cité par 40 questions de train reçoit (Xawery Żuławski, mother, Małgorzata Braunek) d'une
    question et (Xawery Żuławski, date of birth, 22 December 1971) d'une autre."""
    paragraphes: dict[str, dict] = {}
    n = 0
    for q in lire_questions(chemin):
        n += 1
        preuves = {(t, i) for t, i in q.get("supporting_facts", [])}
        faits = [(s, r, o) for s, r, o in q["evidences"] if r in RELATIONS]
        for titre, phrases in q["context"]:
            texte = " ".join(phrases)
            cle = cle_du_paragraphe(titre, texte)
            if exclus and cle in exclus:
                continue
            p = paragraphes.get(cle)
            if p is None:
                p = paragraphes[cle] = {"titre": titre, "phrases": phrases, "faits": set(), "preuves": set()}
            bas = texte.lower()
            for s, r, o in faits:
                if (est_son_article(titre, s) or mot_temoin(s) in bas) and mot_temoin(o) in bas:
                    p["faits"].add((s, r, o))
            p["preuves"] |= {i for t, i in preuves if t == titre}
    return paragraphes, n


def cle_du_paragraphe(titre: str, texte: str) -> str:
    """L'empreinte d'un paragraphe (titre + texte) : blake2b de 8 octets. Deux questions qui citent le même paragraphe ont la même clé."""
    return hashlib.blake2b(f"{titre}\x1f{texte}".encode("utf-8"), digest_size=8).hexdigest()


def est_de_validation(titre: str) -> bool:
    """Un paragraphe de train sur `PART_VALIDATION` va à la validation, par le hachage de son titre (stable d'une construction à l'autre)."""
    return int(hashlib.blake2b(titre.encode("utf-8"), digest_size=4).hexdigest(), 16) % PART_VALIDATION == 0


_CONTEXTE: dict = {}


def _travail(lot: list[dict]) -> list[dict]:
    """Un ouvrier : l'alignement d'un lot de paragraphes, avec les paires connues héritées du parent (fork)."""
    sortie = []
    for p in lot:
        if not p["faits"] and not p.get("declencheurs"):
            continue
        ligne = aligner_paragraphe(p["titre"], p["phrases"], sorted(p["faits"]), p["preuves"], _CONTEXTE.get("paires"),
                                   p.get("declencheurs"))
        if ligne["faits"]:
            ligne["faits_de_preuve"] = len(p["faits"])
            sortie.append(ligne)
    return sortie


def declencheurs_par_titre(chemin: Path) -> dict[str, list[dict]]:
    """Les positifs des déclencheurs sûrs (`supervision_distante.py --declencheurs`), groupés par titre d'article. Exemple : « Colette
    Brand » → [{phrase « Her son is Noé Roth. », indice 3, objet « Noé Roth » (11–19), child}]."""
    sortie: dict[str, list[dict]] = {}
    if not chemin.exists():
        return sortie
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            x = json.loads(ligne)
            sortie.setdefault(x["titre_article"], []).append(x)
    return sortie


def construire(dossier_jeu: Path, sortie: Path, processus: int = 10, taille_lot: int = 500, chemin_declencheurs: Path | None = None) -> dict:
    """Écrit `train.jsonl`, `validation.jsonl`, `dev.jsonl` et `stats.json` ; rend les statistiques.

    Exemple : `construire(Path("poc/data/jeux/2wiki"), DOSSIER_SORTIE, 10)`.
    Ce qu'elle fait : les paires connues de train ; les paragraphes de dev ; ceux de train hors de dev ; l'alignement par lots sur
    `processus` ouvriers (fork) ; les comptes par relation, par marque (coréférence, fusion), par genre de mention.
    """
    debut = time.time()
    sortie.mkdir(parents=True, exist_ok=True)
    _, paires = premiere_passe([(dossier_jeu / "train.json", "train")])
    _CONTEXTE["paires"] = paires
    stats: dict = {"duree_paires_s": round(time.time() - debut, 1), "sources": {}}
    dev, n_dev = paragraphes_du_fichier(dossier_jeu / "dev.json")
    train, n_train = paragraphes_du_fichier(dossier_jeu / "train.json", exclus=set(dev))
    par_titre = declencheurs_par_titre(chemin_declencheurs or dossier_jeu / "supervision" / "train.declencheurs.jsonl")
    n_declencheurs = 0
    for p in train.values():
        for x in par_titre.get(p["titre"], []):
            if x["indice_phrase"] < len(p["phrases"]) and p["phrases"][x["indice_phrase"]] == x["phrase"]:
                p.setdefault("declencheurs", []).append((x["indice_phrase"], x["debut_objet"], x["fin_objet"], x["relation"], x["objet"]))
                n_declencheurs += 1
    stats["declencheurs_poses"] = n_declencheurs
    stats["paragraphes_lus"] = {"dev": len(dev), "train": len(train), "questions_dev": n_dev, "questions_train": n_train}
    fichiers = {"train": open(sortie / "train.jsonl", "w", encoding="utf-8"), "validation": open(sortie / "validation.jsonl", "w", encoding="utf-8"),
                "dev": open(sortie / "dev.jsonl", "w", encoding="utf-8")}
    comptes = {k: {"paragraphes": 0, "faits": Counter(), "faits_de_preuve": 0, "coreference": Counter(), "fusion": Counter(),
                   "mentions": Counter(), "entites": 0, "ignorees": 0, "genre_article": Counter()} for k in fichiers}
    try:
        for source, paragraphes in (("dev", dev), ("train", train)):
            valeurs = list(paragraphes.values())
            lots = [valeurs[i:i + taille_lot] for i in range(0, len(valeurs), taille_lot)]
            contexte = multiprocessing.get_context("fork")
            with contexte.Pool(processus) as pool:
                for resultat in pool.imap(_travail, lots, chunksize=1):
                    for ligne in resultat:
                        nom = source if source == "dev" else ("validation" if est_de_validation(ligne["titre"]) else "train")
                        ligne["source"] = nom
                        fichiers[nom].write(json.dumps(ligne, ensure_ascii=False) + "\n")
                        c = comptes[nom]
                        c["paragraphes"] += 1
                        c["faits_de_preuve"] += ligne["faits_de_preuve"]
                        c["entites"] += len(ligne["entites"])
                        c["ignorees"] += len(ligne["ignorer"])
                        c["genre_article"][ligne["genre_article"]] += 1
                        for _, r, _, coref, fusion, *_ in ligne["faits"]:
                            c["faits"][r] += 1
                            c["coreference"][r] += bool(coref)
                            c["fusion"][r] += bool(fusion)
                        for m in ligne["mentions"]:
                            c["mentions"][m[2]] += 1
    finally:
        for f in fichiers.values():
            f.close()
    for nom, c in comptes.items():
        stats["sources"][nom] = {"paragraphes": c["paragraphes"], "faits": sum(c["faits"].values()),
                                 "faits_candidats_par_mot_temoin": c["faits_de_preuve"],
                                 "faits_par_relation": dict(c["faits"].most_common()),
                                 "coreference": sum(c["coreference"].values()), "fusion": sum(c["fusion"].values()),
                                 "coreference_par_relation": dict(c["coreference"]), "fusion_par_relation": dict(c["fusion"]),
                                 "mentions": dict(c["mentions"]), "entites": c["entites"], "paires_ignorees": c["ignorees"],
                                 "genre_article": dict(c["genre_article"])}
    stats["duree_totale_s"] = round(time.time() - debut, 1)
    (sortie / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data/jeux/2wiki")
    p.add_argument("--sortie", type=Path, default=DOSSIER_SORTIE)
    p.add_argument("--processus", type=int, default=10)
    a = p.parse_args(argv)
    stats = construire(a.jeu, a.sortie, min(a.processus, 10))
    print(json.dumps({k: v for k, v in stats.items() if k != "sources"}, ensure_ascii=False))
    for nom, s in stats["sources"].items():
        print(f"{nom} : {s['paragraphes']:,} paragraphes, {s['faits']:,} faits (coréférence {s['coreference']:,}, fusion {s['fusion']:,}), "
              f"mentions {s['mentions']}, entités {s['entites']:,}, paires ignorées {s['paires_ignorees']:,}")


if __name__ == "__main__":
    main()
