#!/usr/bin/env python3
"""Aligne les faits Wikidata sur le texte de Wikipédia anglais : le corrigé d'ingestion V2 (PLAN-INTELLECT §8.11, étapes 3 et 5).

    .venv/bin/python poc/jeux/wikidata_aligner.py exclus                 # les articles des jeux d'évaluation (2Wiki, MuSiQue, HotpotQA, PopQA)
    .venv/bin/python poc/jeux/wikidata_aligner.py aligner --processus 40 # les 512 parts du corpus, reprise par part
    .venv/bin/python poc/jeux/wikidata_aligner.py stats                  # les comptes par relation, par partage

À quoi ça sert : le lecteur V2 apprend à écrire les faits que disent les phrases. Son corrigé est fabriqué à distance (la méthode de
T-REx, 2Wiki, MuSiQue) : pour chaque article (sujet S, élément Q), chaque fait Wikidata (Q, relation r, objet O) est cherché dans le
texte ; trouvé, il entre au corrigé avec sa phrase et son paragraphe ; pas trouvé, le texte ne le dit pas et il reste dehors.

Exemple : « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. » ; Wikidata : place of birth = Warsaw (Q270),
date of birth = 1971-12-22, country of citizenship = Poland (gentilé « Polish »), mother = Małgorzata Braunek → trois faits alignés
(« Warsaw » [41, 47), « 22 December 1971 » [24, 40), « Polish » [55, 61)) ; la mère n'est pas écrite → hors du corrigé.

Ce qu'il fait, pour chaque article :
- les paragraphes (le corpus exporté a remplacé chaque saut de ligne par une espace : deux espaces ou plus séparent deux paragraphes)
  et les phrases (`decouper_phrases` : un point, un point d'exclamation ou d'interrogation suivi d'une majuscule, hors abréviations) ;
- les mentions du sujet : son titre, son libellé et ses alias anglais, son nom de famille s'il ne désigne que lui ; « he » / « she »
  selon le sexe Wikidata (P21) pour une personne (P31 = Q5) ;
- chaque fait du sujet : un élément par son libellé, ses alias, le titre de son article, son gentilé (P1549 : « Polish ») — une occurrence
  comprise dans un nom propre plus long (« Warsaw » dans « University of Warsaw ») n'est pas l'objet ; une date par les dates écrites
  (`date_concorde` : le dump « truthy » n'a pas la précision ; une année seule n'est prise que si la phrase l'annonce : « born »,
  parenthèse…) ; une quantité par son nombre écrit (100 ou plus, ou à
  virgule) ; une chaîne par elle-même (4 caractères au moins). La première occurrence dans l'article est gardée ;
- les faits entre deux autres entités d'une même phrase : seulement entre entités résolues sans ambiguïté — un objet d'un fait du sujet
  (le contexte le désigne), ou un nom propre qui est le titre d'un seul article (`titre_unique` de la base) ;
- les NÉGATIFS : deux entités résolues d'une même phrase entre lesquelles Wikidata n'a aucun fait (élément vers élément), dans aucun
  sens → « aucune relation » (Wikidata est incomplet : ce négatif est bruité, l'audit le mesure) ;
- les drapeaux pour les filtres et l'audit : le sujet est-il dans la phrase (« nom », « pronom », « aucun »), l'objet est-il partagé par
  plusieurs faits, les motifs « S est un N <préposition> Y » et « <œuvre> by X ».
Le partage (`partage_de`) : par article, hachage stable du titre — train 98 %, dev 1 %, test 1 % ; les articles des jeux d'évaluation
externes vont dans `eval-externes`.

Sorties, par partage et par part (`poc/data/jeux/wikidata-aligne/<partage>/`) :
- `faits-partNNNN.jsonl.gz` : un fait aligné par ligne {titre, qid_sujet, paragraphe (rang dans l'article), phrase, relation, pid,
  objet {libelle, qid} ou {valeur}, forme (telle qu'écrite), position {debut, fin} dans la phrase, sorte (« sujet » ou « tiers »), …} ;
- `negatifs-partNNNN.jsonl.gz` : une paire sans fait par ligne {titre, qid_sujet, paragraphe, phrase, a, b} ;
- `paragraphes-partNNNN.jsonl.gz` : le format de `supervision_paragraphe.py` (entité 0 = le titre), un paragraphe aligné par ligne, avec
  en plus `negatifs` (triplets [h, t, gardé par le filtre] « aucune relation », explicites : les autres paires non listées ne sont PAS
  des négatifs) et, dans
  chaque fait, après les sept champs de supervision_paragraphe, le Pid et le drapeau du filtre.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import multiprocessing
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from jeux.supervision_distante import DATES, MOTS_COMMUNS, annonce_une_relation, base_de_date, nom_court, sans_parenthese  # noqa: E402
from jeux.supervision_paragraphe import OUVERTURE, est_un_fusionnable, noms_propres  # noqa: E402
from ingestion.regles.lieux import PAYS_DE_L_ADJECTIF  # noqa: E402

# les mots courants qui ne sont jamais une écriture d'entité (« He », « One ») ; les gentilés de `MOTS_COMMUNS` (« Polish ») en sont retirés
MOTS_VIDES = frozenset(m for m in MOTS_COMMUNS if m not in PAYS_DE_L_ADJECTIF)

CORPUS = RACINE_POC / "data" / "corpus" / "wikipedia.txt"
COMPTES_PARTS = RACINE_POC / "data" / "analyse" / "wikipedia" / "comptes.json"
EXTRAIT = RACINE_POC / "data" / "jeux" / "wikidata" / "extrait"
BASE = RACINE_POC / "data" / "jeux" / "wikidata" / "wikidata_enwiki.sqlite"
SORTIE = RACINE_POC / "data" / "jeux" / "wikidata-aligne"
PARTS = 512
PARTAGES = ("train", "dev", "test", "eval-externes")

Q_HUMAIN, Q_HOMME, Q_FEMME = 5, 6581097, 6581072
P_NATURE, P_SEXE = 31, 21
LONGUEUR_PARAGRAPHE_MIN = 30

ABREVIATIONS = frozenset({"mr", "mrs", "ms", "dr", "st", "jr", "sr", "no", "nos", "vs", "etc", "inc", "ltd", "co", "corp", "gen", "col",
                          "lt", "sgt", "capt", "rev", "prof", "hon", "fr", "ft", "mt", "vol", "pp", "ca", "c", "approx", "dept", "univ",
                          "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "op", "fig", "al", "e.g",
                          "i.e", "u.s", "u.k", "gov", "sen", "rep", "pres", "adm", "maj", "cpl", "pvt", "bros", "esq", "viz", "cf", "b", "d"})
FIN_DE_PHRASE = re.compile(r"[.!?][\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-Z0-9À-Ý])")
PRONOMS_MASCULINS = re.compile(r"(?<!\w)(?:He|he|His|his|Him|him|Himself|himself)(?!\w)")
PRONOMS_FEMININS = re.compile(r"(?<!\w)(?:She|she|Her|her|Hers|hers|Herself|herself)(?!\w)")
OUVERTURE_NEUTRE = re.compile(r"^(?:It|Its|The (?:[a-z]+ ){0,2}[a-z]+)\b")
NOMBRE = re.compile(r"(?<![\w.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w,]\d)|(?<![\w.,])\d+(?:\.\d+)?(?![\w]|[.,]\d)")
# « Campbell is a city in Santa Clara County » : S est un N <préposition> Y (motif relevé par le banc MuSiQue, PLAN §8.9)
MOTIF_N_PREPOSITION = re.compile(r"\b(?:is|was|are|were)\s+(?:a|an|the)\s+(?:[\w’'-]+\s+){1,5}?(?:in|of|on|at|near|from|within|for)\s+"
                                 r"(?:the\s+)?$", re.IGNORECASE)
# « an oil painting by Titian » : <œuvre> by X
MOTIF_OEUVRE_BY = re.compile(r"\b(?:painting|portrait|sculpture|statue|fresco|drawing|novel|novella|book|story|poem|play|opera|film|movie|"
                             r"documentary|song|single|album|symphony|concerto|sonata|composition|piece|work|series|show|musical|ballet|"
                             r"comic|manga|game|photograph|mural|building|design)s?\s+(?:[\w’'-]+\s+){0,2}?by\s+$", re.IGNORECASE)


# ---------------------------------------------------------------------------------------------------------------------------------
# Le texte

FIN_DE_PROSE = re.compile(r"[.!?:;][\"'”’)\]]*$")
SUITE_DE_PHRASE = re.compile(r"^[a-z–—\-),;:(]")


def decouper_paragraphes(texte: str) -> list[tuple[int, int]]:
    """Les paragraphes de prose d'un article du corpus exporté. Le corpus a remplacé chaque saut de ligne par une espace : deux espaces ou
    plus séparent deux morceaux. Un morceau qui ne finit pas par une ponctuation de fin (« . ! ? : ; ») et dont le suivant commence par
    une minuscule ou une ponctuation est recollé au suivant (« William Grut (17 September 1914  – 20 November 2012) was … » : un modèle
    retiré a laissé deux espaces) ; un morceau qui ne finit toujours pas par une ponctuation de fin n'est pas de la prose — titre de
    section (« History »), liste, ligne des catégories (« 1984 births Living people People from Yeongju ») — et il est écarté, comme un
    paragraphe de moins de 30 caractères.

    Exemple : « Anarchism is a philosophy of the left wing.  History  Humans have lived without states for a long time.  1984 births
    Living people » → [(0, 43), (54, 103)] : le titre de section et la ligne des catégories sont écartés.
    """
    morceaux = [(m.start(), m.end()) for m in re.finditer(r"\S+(?: \S+)*", texte)]
    sortie = []
    courant = None
    for k, (d, f) in enumerate(morceaux):
        courant = (courant[0], f) if courant else (d, f)
        if FIN_DE_PROSE.search(texte[courant[0]:courant[1]]):
            if courant[1] - courant[0] >= LONGUEUR_PARAGRAPHE_MIN:
                sortie.append(courant)
            courant = None
        elif k + 1 < len(morceaux) and SUITE_DE_PHRASE.match(texte[morceaux[k + 1][0]:morceaux[k + 1][1]]):
            continue
        else:
            courant = None
    return sortie


def decouper_phrases(texte: str) -> list[tuple[int, int]]:
    """Les phrases d'un paragraphe : coupe après « . », « ! » ou « ? » (et un guillemet ou une parenthèse fermante) suivis d'une espace
    et d'une majuscule ou d'un chiffre, sauf après une abréviation ou une initiale (« Dr. », « J. R. R. Tolkien », « U.S. »).

    Exemple : « Dr. Smith was born in 1950. He died in St. Louis. » → [(0, 27), (28, 49)].
    """
    bornes = []
    debut = 0
    for m in FIN_DE_PHRASE.finditer(texte):
        if texte[m.start()] == ".":
            avant = re.search(r"([\w.]+)$", texte[debut:m.start()])
            mot = avant.group(1).lower() if avant else ""
            if mot in ABREVIATIONS or (len(mot) == 1 and mot.isalpha()) or re.fullmatch(r"(?:\w\.)+\w", mot):
                continue
        fin = m.start() + 1
        while fin < len(texte) and texte[fin] in "\"'”’)]":
            fin += 1
        bornes.append((debut, fin))
        debut = m.end()
    if debut < len(texte):
        bornes.append((debut, len(texte.rstrip())))
    return [(d, f) for d, f in bornes if f > d]


def occurrences(texte: str, forme: str) -> list[tuple[int, int]]:
    """Les occurrences d'une écriture dans le texte, bornées par des non-alphanumériques ; une écriture en minuscule est aussi cherchée
    avec sa majuscule initiale (« Film director » en début de phrase) ; jamais l'inverse (« Bush » ne retrouve pas « bush »).

    Exemple : (« Born in Warsaw. Warsawian », « Warsaw ») → [(8, 14)] (« Warsawian » n'est pas borné).
    """
    sortie = []
    variantes = {forme}
    if forme[:1].islower():
        variantes.add(forme[0].upper() + forme[1:])
    n = len(forme)
    for v in variantes:
        i = texte.find(v)
        while i >= 0:
            fin = i + n
            if (i == 0 or not texte[i - 1].isalnum()) and (fin >= len(texte) or not texte[fin].isalnum()):
                sortie.append((i, fin))
            i = texte.find(v, i + 1)
    return sorted(sortie)


def chevauche(d: int, f: int, plages) -> bool:
    """Vrai si [d, f) recouvre l'une des plages. Exemple : (3, 8) et [(0, 4)] → vrai ; (4, 8) → faux."""
    return any(d < f2 and f > d2 for d2, f2 in plages)


def ecritures_utiles(noms: list[tuple[str, str]], pour_le_sujet: bool = False) -> list[str]:
    """Les écritures d'une entité qu'on cherche dans le texte, de la plus longue à la plus courte : libellé (L), alias (A), titre
    (T, et le titre sans sa parenthèse), gentilé (D, pas pour le sujet) ; écartées : moins de 3 caractères (sauf un sigle en
    majuscules : « UK »), un nombre seul, un mot courant (« He », « One »).

    Exemple : [(« Warsaw », L), (« Warszawa », A), (« Warsaw », T), (« WAW », A)] → [« Warszawa », « Warsaw », « WAW »].
    """
    formes = set()
    for forme, sorte in noms:
        if pour_le_sujet and sorte == "D":
            continue
        for f in {forme.strip(), sans_parenthese(forme).strip()} if sorte == "T" else {forme.strip()}:
            if len(f) < 3 and not (len(f) == 2 and f.isupper() and f.isalpha()):
                continue
            if re.fullmatch(r"[\d\s.,]+", f) or f.lower() in MOTS_VIDES:
                continue
            formes.add(f)
    return sorted(formes, key=lambda f: (-len(f), f))


# ---------------------------------------------------------------------------------------------------------------------------------
# Les valeurs

def lire_date_wikidata(valeur: str) -> tuple[int, int, int] | None:
    """Une date du dump « truthy » → (année, mois, jour) ; None avant notre ère (« 44 BC » n'est pas cherché).
    Exemple : « 1971-12-22T00:00:00Z » → (1971, 12, 22) ; « -0044-03-15T00:00:00Z » → None."""
    m = re.match(r"^\+?(\d{1,4})-(\d\d)-(\d\d)T", valeur)
    if not m or valeur.startswith("-"):
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def date_concorde(base_texte: str, date_wd: tuple[int, int, int], annoncee: bool) -> str | None:
    """La précision écrite (« jour », « mois », « annee ») si la date écrite dit la date Wikidata, sinon None.

    Le dump « truthy » n'a pas la précision : 1971 à l'année y est « 1971-01-01 ». Donc : l'année doit être la même ; le mois écrit, le
    même (ou Wikidata au 1er janvier : précision à l'année) ; le jour écrit, le même (ou Wikidata au 1er du mois). Une année seule n'est
    prise que si la phrase l'annonce (`annoncee` : « born », « released », parenthèse…) : « Havana, 1920-1940 » dans une bibliographie
    n'est pas une date de naissance de 1920 (vu sur l'essai du 26 octobre).
    Exemple : (« d:1971-12-22 », (1971, 12, 22), faux) → « jour » ; (« d:1971-00-00 », (1971, 12, 22), faux) → None ;
    (« d:1971-00-00 », (1971, 12, 22), vrai) → « annee » ; (« d:1971-00-00 », (1971, 1, 1), faux) → None ;
    (« d:1971-03-00 », (1971, 1, 1), faux) → « mois ».
    """
    m = re.match(r"d:(\d{4})-(\d\d)-(\d\d)", base_texte)
    if not m:
        return None
    a, mo, j = (int(x) for x in m.groups())
    y, mw, dw = date_wd
    if a != y:
        return None
    annee_seule_wd = (mw, dw) == (1, 1)
    if mo == 0:
        return "annee" if annoncee else None
    if mo != mw and not annee_seule_wd:
        return None
    if j == 0:
        return "mois"
    if j != dw and dw != 1:
        return None
    return "jour"


def lire_quantite(valeur: str) -> Decimal | None:
    """Une quantité du dump → un nombre, si une phrase peut l'écrire sans ambiguïté : 100 ou plus, ou avec des décimales non nulles.
    Exemple : « +11825551 » → 11825551 ; « +3 » → None (« 3 » est partout) ; « +2.5 » → 2.5."""
    try:
        v = Decimal(valeur)
    except InvalidOperation:
        return None
    if abs(v) >= 100 or (v != v.to_integral_value()):
        return abs(v)
    return None


def nombres_du_texte(texte: str) -> dict[Decimal, list[tuple[int, int]]]:
    """Les nombres écrits d'un texte → leurs positions. Exemple : « 11,825,551 inhabitants in 2021 » → {11825551: [(0, 10)], 2021: …}."""
    sortie: dict[Decimal, list[tuple[int, int]]] = defaultdict(list)
    for m in NOMBRE.finditer(texte):
        try:
            sortie[Decimal(m.group(0).replace(",", ""))].append((m.start(), m.end()))
        except InvalidOperation:
            pass
    return sortie


# ---------------------------------------------------------------------------------------------------------------------------------
# La base

class Fiches:
    """L'accès en lecture à `wikidata_enwiki.sqlite` (une connexion par ouvrier), avec un petit cache des faits entre éléments.

    Exemple : `Fiches(BASE).faits(8061542)` → [(19, 'e', '270'), (569, 't', '1971-12-22T00:00:00Z'), …] ;
    `.noms([270])` → {270: [('Warsaw', 'L'), ('Warszawa', 'A'), ('Warsaw', 'T')]} ; `.titres_uniques(['Warsaw', 'Foo'])` → {'Warsaw': 270}.
    """

    def __init__(self, base: Path = BASE) -> None:
        self.db = sqlite3.connect(f"file:{base}?mode=ro&immutable=1", uri=True)
        self.db.execute("PRAGMA cache_size=-200000")
        self.libelles = {p: l for p, l in self.db.execute("SELECT pid, libelle FROM propriete")}
        self._elements: dict[int, dict[int, list[int]]] = {}

    def faits(self, q: int) -> list[tuple[int, str, str]]:
        return self.db.execute("SELECT pid, sorte, valeur FROM fait WHERE q = ?", (q,)).fetchall()

    def noms(self, qs) -> dict[int, list[tuple[str, str]]]:
        sortie: dict[int, list[tuple[str, str]]] = defaultdict(list)
        qs = list(set(qs))
        for i in range(0, len(qs), 500):
            lot = qs[i:i + 500]
            for q, forme, sorte in self.db.execute(f"SELECT q, forme, sorte FROM nom WHERE q IN ({','.join('?' * len(lot))})", lot):
                sortie[q].append((forme, sorte))
        return sortie

    def titres_uniques(self, formes) -> dict[str, int]:
        formes = list(set(formes))
        sortie = {}
        for i in range(0, len(formes), 500):
            lot = formes[i:i + 500]
            sortie.update(self.db.execute(f"SELECT forme, q FROM titre_unique WHERE forme IN ({','.join('?' * len(lot))})", lot))
        return sortie

    def faits_elements(self, q: int) -> dict[int, list[int]]:
        """Les faits élément → élément de q, par objet : {objet : [pid, …]}. Exemple : 8061542 → {270: [19], 55: [27], …}."""
        if q not in self._elements:
            if len(self._elements) > 20000:
                self._elements.clear()
            par_objet: dict[int, list[int]] = defaultdict(list)
            for pid, valeur in self.db.execute("SELECT pid, valeur FROM fait WHERE q = ? AND sorte = 'e'", (q,)):
                par_objet[int(valeur)].append(pid)
            self._elements[q] = dict(par_objet)
        return self._elements[q]

    def libelle(self, pid: int) -> str:
        return self.libelles.get(pid, f"P{pid}")


# ---------------------------------------------------------------------------------------------------------------------------------
# L'alignement d'un article

# Les relations qu'une phrase ne dit pas : le sexe (dit par les pronoms, et ses alias « man », « girl » se trouvent partout), le prénom
# et le nom de famille (ils sont le nom du sujet lui-même), « instance of: human » (« People » dans n'importe quelle phrase).
RELATIONS_DU_NOM = frozenset({21, 734, 735, 1559})


def relation_du_nom(pid: int, sorte: str, valeur: str) -> bool:
    """Vrai pour un fait qu'on ne cherche pas dans le texte (`RELATIONS_DU_NOM`, et P31 = Q5).
    Exemple : (21, "e", "6581097") → vrai ; (31, "e", "5") → vrai ; (31, "e", "11424") (film) → faux."""
    return pid in RELATIONS_DU_NOM or (pid == P_NATURE and valeur == str(Q_HUMAIN))


def phrase_de(bornes: list[tuple[int, int]], position: int) -> int:
    """Le rang de la phrase qui contient `position`. Exemple : bornes [(0, 7), (8, 16)], position 9 → 1."""
    for i, (d, f) in enumerate(bornes):
        if position < f:
            return i
    return max(0, len(bornes) - 1)


def compris_dans_un_nom_plus_long(d: int, f: int, noms: list[tuple[int, int]]) -> bool:
    """Vrai si un nom propre du texte recouvre [d, f) et déborde : « Warsaw » dans « University of Warsaw », « the United States »
    devant « Army » (« United States Army »). Exemple : (14, 20) et [(0, 20)] → vrai ; (0, 17) et [(4, 22)] → vrai ; (14, 20) et
    [(14, 20)] → faux ; (0, 17) et [(4, 17)] → faux (« the » devant le nom propre)."""
    return any(d < f2 and f > d2 and (d2 < d or f2 > f) for d2, f2 in noms)


def motifs_de(phrase: str, debut_objet: int) -> list[str]:
    """Les motifs repérés juste avant l'objet. Exemple : (« Campbell is a city in Santa Clara County », 22) → [« N_preposition »] ;
    (« It is an oil painting by Titian », 25) → [« oeuvre_by »]."""
    avant = phrase[max(0, debut_objet - 80):debut_objet]
    sortie = []
    if MOTIF_N_PREPOSITION.search(avant):
        sortie.append("N_preposition")
    if MOTIF_OEUVRE_BY.search(avant):
        sortie.append("oeuvre_by")
    return sortie


def aligner_article(titre: str, q: int, texte: str, fiches: Fiches) -> dict:
    """Un article → ses faits alignés, ses négatifs, ses paragraphes au format de supervision_paragraphe, ses comptes (voir l'en-tête).

    Exemple : (« Xawery Żuławski », 8061542, « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. … », fiches)
    → faits [place of birth Warsaw, date of birth 22 December 1971, country of citizenship Polish, occupation film director …].
    """
    comptes: Counter = Counter()
    faits_bruts = fiches.faits(q)
    natures = {int(v) for p, s, v in faits_bruts if p == P_NATURE and s == "e"}
    sexe = next((int(v) for p, s, v in faits_bruts if p == P_SEXE and s == "e"), None)
    faits_s = list(dict.fromkeys(f for f in faits_bruts if not relation_du_nom(*f)))
    comptes["faits_wikidata"] = len(faits_s)
    par_pid_wd = Counter(p for p, _, _ in faits_s)
    objets = [int(v) for p, s, v in faits_s if s == "e"]
    noms = fiches.noms(objets + [q])
    personne = Q_HUMAIN in natures
    paragraphes = decouper_paragraphes(texte)
    phrases_par_paragraphe = [[(a + d, a + f) for d, f in decouper_phrases(texte[a:b])] for a, b in paragraphes]
    toutes_phrases = [(i, j, d, f) for i, ph in enumerate(phrases_par_paragraphe) for j, (d, f) in enumerate(ph)]
    noms_par_paragraphe: list[list[tuple[int, int]] | None] = [None] * len(paragraphes)

    def noms_propres_du(i: int) -> list[tuple[int, int]]:
        if noms_par_paragraphe[i] is None:
            noms_par_paragraphe[i] = [x for d, f in phrases_par_paragraphe[i] for x in noms_propres(texte[d:f], d)]
        return noms_par_paragraphe[i]

    def paragraphe_de(position: int) -> int:
        for i, (a, b) in enumerate(paragraphes):
            if position < b:
                return i if position >= a else -1
        return -1

    # les mentions du sujet
    formes_s = ecritures_utiles(noms.get(q, []) + [(titre, "T")], pour_le_sujet=True)
    mentions_s: list[tuple[int, int]] = []
    for forme in formes_s:
        for d, f in occurrences(texte, forme):
            if not chevauche(d, f, mentions_s):
                mentions_s.append((d, f))
    # le nom de famille seul, dans l'article d'une personne : la convention de Wikipédia (« Davis was born in Cushing, Maine ») ;
    # un autre membre de la famille est écrit en entier (« George Davis ») et n'est pas pris : seul le nom propre réduit au nom court l'est
    court = nom_court(titre) if personne else None
    if court and len(court) >= 3:
        for i in range(len(paragraphes)):
            for d, f in noms_propres_du(i):
                if texte[d:f] == court and not chevauche(d, f, mentions_s):
                    mentions_s.append((d, f))
    # une première phrase qui s'ouvre sur un nom suivi de « ( », « , », « is », « was » : le titre écrit autrement (« Bahavu Usanase
    # Jeannette is a Rwandan actress » dans l'article « Bahavu Jeannette »)
    if phrases_par_paragraphe and phrases_par_paragraphe[0]:
        d0, f0 = phrases_par_paragraphe[0][0]
        if not any(d0 <= d < f0 for d, _ in mentions_s):
            ouverture = OUVERTURE.match(texte[d0:f0])
            if ouverture and ouverture.end(1) - ouverture.start(1) >= 3:
                mentions_s.append((d0 + ouverture.start(1), d0 + ouverture.end(1)))
    mentions_s.sort()
    pronoms_s: list[tuple[int, int]] = []
    if personne and sexe in (Q_HOMME, Q_FEMME):
        motif = PRONOMS_MASCULINS if sexe == Q_HOMME else PRONOMS_FEMININS
        pronoms_s = [(m.start(), m.end()) for m in motif.finditer(texte)]

    def sujet_dans(d: int, f: int) -> str:
        if any(d <= a < f for a, _ in mentions_s):
            return "nom"
        if any(d <= a < f for a, _ in pronoms_s) or (not personne and OUVERTURE_NEUTRE.match(texte[d:f])):
            return "pronom"
        return "aucun"

    # les occurrences des objets éléments (toutes : ce sont les mentions résolues par le contexte)
    mentions_objet: dict[int, list[tuple[int, int]]] = {}
    for o in set(objets):
        if o == q:
            continue
        occ = []
        for forme in ecritures_utiles(noms.get(o, [])):
            for d, f in occurrences(texte, forme):
                if chevauche(d, f, mentions_s) or chevauche(d, f, occ):
                    continue
                i = paragraphe_de(d)
                if i < 0 or (texte[d].isupper() and compris_dans_un_nom_plus_long(d, f, noms_propres_du(i))):
                    continue
                occ.append((d, f))
        if occ:
            mentions_objet[o] = sorted(occ)
    # un même passage pris par deux objets : il va au plus long nom (« New York City » plutôt que « New York »)
    prises: dict[tuple[int, int], int] = {}
    for o, occ in sorted(mentions_objet.items(), key=lambda x: -max(f - d for d, f in x[1])):
        garde = []
        for d, f in occ:
            if any(d < f2 and f > d2 for (d2, f2) in prises):
                continue
            prises[(d, f)] = o
            garde.append((d, f))
        mentions_objet[o] = garde
    nombres = None

    faits_alignes: list[dict] = []
    objets_vus = Counter(int(v) for p, s, v in faits_s if s == "e")

    def poser(pid: int, sorte: str, valeur: str, d: int, f: int, forme: str, objet: dict, extra: dict | None = None) -> None:
        i = paragraphe_de(d)
        j = next(k for k, (a, b) in enumerate(phrases_par_paragraphe[i]) if d < b) if i >= 0 else -1
        if i < 0 or j < 0:
            return
        a, b = phrases_par_paragraphe[i][j]
        phrase = texte[a:b]
        enregistrement = {"titre": titre, "qid_sujet": f"Q{q}", "paragraphe": i, "rang_phrase": j, "phrase": phrase,
                          "relation": fiches.libelle(pid), "pid": f"P{pid}", "objet": objet, "forme": forme,
                          "position": {"debut": d - a, "fin": f - a}, "position_article": {"debut": d, "fin": f},
                          "sorte": "sujet", "sorte_valeur": sorte, "sujet_dans_la_phrase": sujet_dans(a, b),
                          "objet_partage": sorte == "e" and objets_vus[int(valeur)] > 1, "motifs": motifs_de(phrase, d - a)}
        if extra:
            enregistrement.update(extra)
        faits_alignes.append(enregistrement)

    for pid, sorte, valeur in faits_s:
        if sorte == "e":
            o = int(valeur)
            occ = mentions_objet.get(o)
            if not occ:
                continue
            d, f = occ[0]
            poser(pid, sorte, valeur, d, f, texte[d:f], {"qid": f"Q{o}", "libelle": next((n for n, s in noms.get(o, []) if s == "L"),
                                                                                       next((n for n, s in noms.get(o, []) if s == "T"), ""))})
        elif sorte == "t":
            date_wd = lire_date_wikidata(valeur)
            if date_wd is None:
                continue
            for i, j, a, b in toutes_phrases:
                phrase = texte[a:b]
                trouve = None
                for m in DATES.finditer(phrase):
                    if chevauche(a + m.start(), a + m.end(), mentions_s):
                        continue
                    base = base_de_date(m.group(0))
                    if not base:
                        continue
                    precision = date_concorde(base, date_wd, annonce_une_relation(phrase, m.start(), m.end(), "date"))
                    if precision:
                        trouve = (a + m.start(), a + m.end(), precision)
                        break
                if trouve:
                    d, f, precision = trouve
                    poser(pid, sorte, valeur, d, f, texte[d:f], {"valeur": valeur}, {"precision_ecrite": precision})
                    break
        elif sorte == "q":
            v = lire_quantite(valeur)
            if v is None:
                continue
            if nombres is None:
                nombres = nombres_du_texte(texte)
            occ = [x for x in nombres.get(v, []) if paragraphe_de(x[0]) >= 0]
            if occ:
                d, f = occ[0]
                poser(pid, sorte, valeur, d, f, texte[d:f], {"valeur": valeur})
        else:
            chaine = valeur.split(":", 1)[1] if sorte == "m" else valeur
            if len(chaine) < 4 or not re.search(r"[^\W\d_]", chaine):
                continue
            occ = [x for x in occurrences(texte, chaine) if not chevauche(x[0], x[1], mentions_s) and paragraphe_de(x[0]) >= 0]
            if occ:
                d, f = occ[0]
                poser(pid, sorte, valeur, d, f, texte[d:f], {"valeur": valeur})

    # les entités résolues de chaque phrase : objets du sujet (contexte) et titres uniques ; faits entre tiers et négatifs
    candidats_uniques = {texte[d:f] for i in range(len(paragraphes)) if any(x["paragraphe"] == i for x in faits_alignes)
                         for d, f in noms_propres_du(i)}
    uniques = fiches.titres_uniques(candidats_uniques) if candidats_uniques else {}
    resolues_par_phrase: dict[tuple[int, int], dict[int, tuple[int, int]]] = defaultdict(dict)
    paragraphes_alignes = {x["paragraphe"] for x in faits_alignes}
    for o, occ in mentions_objet.items():
        for d, f in occ:
            i = paragraphe_de(d)
            if i in paragraphes_alignes:
                j = phrase_de(phrases_par_paragraphe[i], d)
                resolues_par_phrase[(i, j)].setdefault(o, (d, f))
    occupes = [x for occ in mentions_objet.values() for x in occ] + mentions_s
    for i in paragraphes_alignes:
        for d, f in noms_propres_du(i):
            o = uniques.get(texte[d:f])
            if o is None or o == q or chevauche(d, f, occupes):
                continue
            j = phrase_de(phrases_par_paragraphe[i], d)
            resolues_par_phrase[(i, j)].setdefault(o, (d, f))
            mentions_objet.setdefault(o, [])
            if (d, f) not in mentions_objet[o]:
                mentions_objet[o].append((d, f))
    faits_s_par_objet: dict[int, set[int]] = defaultdict(set)
    for pid, sorte, valeur in faits_s:
        if sorte == "e":
            faits_s_par_objet[int(valeur)].add(pid)
    negatifs: list[dict] = []
    paires_vues: set[tuple] = set()
    tiers_vus: set[tuple] = set()
    for (i, j), entites in sorted(resolues_par_phrase.items()):
        a, b = phrases_par_paragraphe[i][j]
        phrase = texte[a:b]
        s_present = sujet_dans(a, b) != "aucun"
        liste = sorted(entites.items(), key=lambda x: x[1])
        # le sujet face à une entité résolue sans fait Wikidata entre eux
        if s_present:
            for o, (d, f) in liste:
                if o in faits_s_par_objet or q in fiches.faits_elements(o):
                    continue
                if (i, q, o) in paires_vues:
                    continue
                paires_vues.add((i, q, o))
                cote_sujet = {"qid": f"Q{q}", "nom": titre, "sujet": True}
                mention = next(((ds, fs) for ds, fs in mentions_s + pronoms_s if a <= ds < b), None)
                if mention:
                    cote_sujet.update({"nom": texte[mention[0]:mention[1]], "debut": mention[0] - a, "fin": mention[1] - a})
                negatifs.append({"titre": titre, "qid_sujet": f"Q{q}", "paragraphe": i, "rang_phrase": j, "phrase": phrase,
                                 "a": cote_sujet,
                                 "b": {"qid": f"Q{o}", "nom": texte[d:f], "debut": d - a, "fin": f - a}})
        for x in range(len(liste)):
            for y in range(x + 1, len(liste)):
                (oa, (da, fa)), (ob, (db, fb)) = liste[x], liste[y]
                rel_ab = fiches.faits_elements(oa).get(ob, [])
                rel_ba = fiches.faits_elements(ob).get(oa, [])
                if not rel_ab and not rel_ba:
                    if (i, oa, ob) not in paires_vues:
                        paires_vues.add((i, oa, ob))
                        negatifs.append({"titre": titre, "qid_sujet": f"Q{q}", "paragraphe": i, "rang_phrase": j, "phrase": phrase,
                                         "a": {"qid": f"Q{oa}", "nom": texte[da:fa], "debut": da - a, "fin": fa - a},
                                         "b": {"qid": f"Q{ob}", "nom": texte[db:fb], "debut": db - a, "fin": fb - a}})
                    continue
                for h, (dh, fh), t, (dt, ft), pids in ((oa, (da, fa), ob, (db, fb), rel_ab), (ob, (db, fb), oa, (da, fa), rel_ba)):
                    for pid in pids:
                        if (h, pid, t) in tiers_vus:
                            continue
                        tiers_vus.add((h, pid, t))
                        faits_alignes.append({"titre": titre, "qid_sujet": f"Q{q}", "paragraphe": i, "rang_phrase": j, "phrase": phrase,
                                              "relation": fiches.libelle(pid), "pid": f"P{pid}",
                                              "sujet_tiers": {"qid": f"Q{h}", "nom": texte[dh:fh], "debut": dh - a, "fin": fh - a},
                                              "objet": {"qid": f"Q{t}", "libelle": texte[dt:ft]}, "forme": texte[dt:ft],
                                              "position": {"debut": dt - a, "fin": ft - a}, "position_article": {"debut": dt, "fin": ft},
                                              "sorte": "tiers", "sorte_valeur": "e", "sujet_dans_la_phrase": "tiers",
                                              "objet_partage": False, "motifs": motifs_de(phrase, dt - a)})
    for x in faits_alignes:
        x["garde_par_filtre"] = garder(x)
    for x in negatifs:
        x["garde_par_filtre"] = garder_negatif(x)
    comptes["faits_alignes"] = len(faits_alignes)
    comptes["negatifs"] = len(negatifs)
    lignes_paragraphes = [paragraphe_au_format(titre, q, texte, paragraphes[i], phrases_par_paragraphe[i], mentions_s, pronoms_s,
                                               mentions_objet, noms_propres_du(i), [x for x in faits_alignes if x["paragraphe"] == i],
                                               [x for x in negatifs if x["paragraphe"] == i], faits_s_par_objet, fiches, i)
                          for i in sorted(paragraphes_alignes | {x["paragraphe"] for x in faits_alignes})]
    return {"faits": faits_alignes, "negatifs": negatifs, "paragraphes": lignes_paragraphes, "comptes": comptes,
            "faits_wikidata_par_pid": par_pid_wd}


# ---------------------------------------------------------------------------------------------------------------------------------
# Les filtres (étape 4 : réglés par l'audit)

# Les filtres de la version filtrée, posés après la première vague de l'audit (26 octobre 2026, 300 faits lus,
# poc/mesures/audit_wikidata.vague1.jugements.tsv) : bruit global 21 % ; faits du sujet nommé dans la phrase 10 %, repris par un pronom
# 27 %, absent 29 % ; faits entre tiers 35 % ; négatifs dont un côté est le sujet 57 % faux (Wikidata n'a pas l'employeur, l'équipe…),
# négatifs entre tiers 1 % faux. Une relation dont le bruit dépassait 20 % reçoit ici les mots qui doivent être dans la phrase (ou, `AVANT`,
# juste avant l'objet ; `INTERDITS_AVANT` : ce qui ne doit pas y être).
def _mots(*mots: str) -> re.Pattern:
    return re.compile(r"(?<!\w)(?:" + "|".join(mots) + r")(?!\w)", re.IGNORECASE)


MOTS_DE_LANGUE = _mots("languages?", "speaks?", "spoke", "spoken", "speaking", "fluent(?:ly)?", "wr(?:o|i)tes?", "written", "writing",
                       "published", "translat\\w*", "dialects?", "tongue", "dubbed", "subtitled", "native", "lyrics", "sung", "sings?")
FILTRES_PAR_RELATION: dict[str, re.Pattern] = {
    "P19": _mots("born", "birth", "birthplace", "native", "b\\.", "natives?"),
    "P20": _mots("died", "dies", "death", "killed", "murdered", "executed", "assassinated", "passed away", "perished", "drowned",
                 "buried", "suicide", "d\\."),
    "P119": _mots("buried", "burial", "interred", "grave", "cemetery", "tomb", "laid to rest", "mausoleum", "entombed"),
    "P509": _mots("died", "dies", "death", "killed", "succumbed", "suffered", "complications"),
    "P1412": MOTS_DE_LANGUE, "P103": MOTS_DE_LANGUE, "P364": MOTS_DE_LANGUE, "P407": MOTS_DE_LANGUE,
    "P69": _mots("stud(?:y|ied|ies|ying|ent|ents)", "attend(?:ed|s|ing)?", "graduat\\w*", "alumn\\w*", "alma mater", "degree",
                 "educated", "education", "enrolled", "train(?:ed|ing)?", "ph\\.?d\\.?", "b\\.a\\.", "m\\.a\\.", "doctorate",
                 "school", "schooling", "college", "university", "academy", "pupil", "scholarship", "master's", "bachelor's"),
    "P641": _mots("players?", "teams?", "clubs?", "leagues?", "play(?:s|ed|ing)?", "compet\\w*", "athletes?", "championships?",
                  "seasons?", "career", "coach\\w*", "professional", "international", "olympics?", "olympian", "tournaments?",
                  "matche?s?", "cups?", "medal\\w*", "sportsm[ae]n", "records?", "events?", "races?", "racing", "world"),
    "P1532": _mots("national", "represent\\w*", "international", "capped", "caps", "for"),
    "P527": _mots("includ\\w*", "consists?", "consisting", "compris\\w*", "composed", "made up", "members?", "led by", "formed by",
                  "divided", "contains?", "containing", "parts?", "line-?up"),
    "P26": _mots("married", "marriage", "wife", "husband", "spouse", "widow\\w*", "wed", "wedding", "consort", "divorced", "remarried"),
    "P22": _mots("sons?", "daughters?", "child(?:ren)?", "father", "born to", "parents?", "heir", "fathered", "sired?"),
    "P25": _mots("sons?", "daughters?", "child(?:ren)?", "mother", "born to", "parents?", "heir"),
    "P40": _mots("sons?", "daughters?", "child(?:ren)?", "father", "mother", "fathered", "had", "heir", "parents?"),
    "P3373": _mots("brothers?", "sisters?", "siblings?", "twins?", "half-brother", "half-sister"),
    # ajouté après la deuxième vague (2 employeurs faux sur 4 : « earned her Ph.D. at Stanford », « played Rugby fives for Oxford »)
    "P108": _mots("professor", "professorship", "lecturer", "lectured", "taught", "teach(?:es|ing)?", "work(?:ed|s|ing)?", "employ\\w*",
                  "joined", "hired", "director", "fellow", "faculty", "staff", "research(?:er)?", "appointed", "position", "chair",
                  "dean", "curator", "engineer", "career", "emeritus", "editor", "reporter", "correspondent", "columnist", "manager",
                  "president", "executive", "officer", "served", "head", "founded", "consultant", "analyst", "designer"),
}
AVANT: dict[str, re.Pattern] = {
    # le métier dit en attribut ou en apposition : « is an American actor », « became a lawyer », « worked as a journalist »
    "P106": _mots("is", "was", "are", "were", "became", "becomes", "become", "as", "worked", "works", "served", "career", "turned"),
}
# ajouté après la deuxième vague : le gentilé du pays d'origine qualifie une personne (« by the American heavy metal band Manowar »,
# « recorded by American country music artist George Strait ») — l'origine de l'œuvre n'est pas dite
INTERDITS_APRES: dict[str, re.Pattern] = {
    "P495": _mots("singers?", "bands?", "artists?", "musicians?", "rappers?", "groups?", "actors?", "actress(?:es)?", "directors?",
                  "composers?", "writers?", "authors?", "novelists?", "poets?", "songwriters?", "producers?", "duo", "DJ", "comedians?"),
}
INTERDITS_AVANT: dict[str, re.Pattern] = {
    # « a 4–1 loss against RB Leipzig », « assistant manager of FC Den Bosch »
    "P54": _mots("against", "versus", "vs\\.?", "defeat\\w*", "beat", "beating", "lost to", "over", "manager", "coach\\w*",
                 "chairman", "president", "owner"),
}
# les faits entre tiers gardés : l'appartenance d'un lieu, dite par une chaîne « A, B » ou « A in B » (« Chennai, Tamil Nadu, India ») ;
# les autres relations entre tiers étaient fausses une fois sur trois (« American thrash metal band » n'est pas l'origine du thrash metal)
RELATIONS_TIERS_GARDEES = frozenset({"P131", "P17", "P150", "P361", "P276", "P706", "P206", "P30", "P527"})
ENTRE_UNE_CHAINE_DE_LIEUX = re.compile(r"^(?:[\s,()–-]|in|of|the|at|near|on|and|(?:north|south|east|west|central)(?:ern)?(?:-\w+)?|"
                                        r"[A-ZÀ-Ý][\w'’.-]*)*$")


def garder(fait: dict) -> bool:
    """Le filtre de la version filtrée (voir les comptes de l'audit ci-dessus).

    Un fait du sujet est gardé si la phrase nomme le sujet ou le reprend par un pronom, et, pour une relation de `FILTRES_PAR_RELATION`,
    si la phrase a l'un de ses mots (`AVANT` : juste avant l'objet ; `INTERDITS_AVANT` / `INTERDITS_APRES` : pas juste avant / juste
    après). Un fait entre tiers est gardé
    si c'est l'appartenance d'un lieu (`RELATIONS_TIERS_GARDEES`) et que les deux noms ne sont séparés que par une chaîne de lieux.
    Exemple : « He was born in Warsaw » → gardé ; « Simic-Mitrovic was born in Belgrade » pour un lieu de mort → écarté (ni « died », ni
    « death ») ; « … in Chennai, Tamil Nadu, India » (Tamil Nadu, country, India) → gardé ; « an American thrash metal band » (thrash
    metal, country of origin, American) → écarté.
    """
    phrase = fait["phrase"]
    debut_objet = fait["position"]["debut"]
    if fait["sorte"] == "tiers":
        if fait["pid"] not in RELATIONS_TIERS_GARDEES:
            return False
        a, b = sorted([(fait["sujet_tiers"]["debut"], fait["sujet_tiers"]["fin"]), (debut_objet, fait["position"]["fin"])])
        return b[0] - a[1] <= 80 and bool(ENTRE_UNE_CHAINE_DE_LIEUX.match(phrase[a[1]:b[0]]))
    if fait["sujet_dans_la_phrase"] == "aucun":
        return False
    motif = FILTRES_PAR_RELATION.get(fait["pid"])
    if motif is not None and not motif.search(phrase):
        return False
    avant = phrase[max(0, debut_objet - 60):debut_objet]
    motif = AVANT.get(fait["pid"])
    if motif is not None and not motif.search(avant):
        return False
    motif = INTERDITS_APRES.get(fait["pid"])
    if motif is not None and motif.search(phrase[fait["position"]["fin"]:fait["position"]["fin"] + 40]):
        return False
    motif = INTERDITS_AVANT.get(fait["pid"])
    return motif is None or not motif.search(phrase[max(0, debut_objet - 40):debut_objet])


def garder_negatif(negatif: dict) -> bool:
    """Le filtre des négatifs : seulement ceux entre deux entités dont aucune n'est le sujet de l'article (1 faux sur 72 lus) ; ceux du
    sujet face à une autre entité sont faux une fois sur deux (« He worked for … Fox Film » : Wikidata n'a pas l'employeur).
    Exemple : (Cullen Landis, Alice Calhoun), deux acteurs d'un même film → gardé ; (sujet « He », Fox Film) → écarté."""
    return not negatif["a"].get("sujet")


# ---------------------------------------------------------------------------------------------------------------------------------
# Le format de supervision_paragraphe

def paragraphe_au_format(titre: str, q: int, texte: str, bornes_paragraphe: tuple[int, int], phrases: list[tuple[int, int]],
                         mentions_s, pronoms_s, mentions_objet, noms_du_paragraphe, faits: list[dict], negatifs: list[dict],
                         faits_s_par_objet: dict[int, set[int]], fiches: Fiches, rang: int) -> dict:
    """Un paragraphe aligné → une ligne au format de `supervision_paragraphe.py` (positions relatives au paragraphe, entité 0 = le titre).

    Exemple : le premier paragraphe de « Xawery Żuławski » → mentions [[0, 15, "nom", 0], [24, 40, "date", 2], [44, 50, "nom", 1], …],
    entités [{"nom": "Xawery Żuławski", "genre": "titre", "qid": "Q8061542"}, {"nom": "Warsaw", "genre": "nom", "qid": "Q270"}, …],
    faits [[0, "place of birth", 1, false, false, "Xawery Żuławski", "Warsaw", "P19", true], …].
    """
    a, b = bornes_paragraphe
    dedans = lambda d, f: a <= d and f <= b  # noqa: E731
    entites: list[dict] = [{"nom": titre, "genre": "titre", "qid": f"Q{q}"}]
    mentions: list[list] = []
    occupes: list[tuple[int, int]] = []
    rang_de_q: dict[int, int] = {q: 0}

    def ajouter(d: int, f: int, genre: str, e: int) -> None:
        mentions.append([d - a, f - a, genre, e])
        occupes.append((d, f))

    for d, f in mentions_s:
        if dedans(d, f):
            ajouter(d, f, "nom", 0)
    for d, f in pronoms_s:
        if dedans(d, f) and not chevauche(d, f, occupes):
            ajouter(d, f, "pronom", 0)
    for o, occ in mentions_objet.items():
        for d, f in occ:
            if dedans(d, f) and not chevauche(d, f, occupes):
                if o not in rang_de_q:
                    rang_de_q[o] = len(entites)
                    entites.append({"nom": texte[d:f], "genre": "nom", "qid": f"Q{o}"})
                ajouter(d, f, "nom", rang_de_q[o])
    rang_de_valeur: dict[str, int] = {}
    sortie_faits = []
    for x in faits:
        d, f = x["position_article"]["debut"], x["position_article"]["fin"]
        if x["sorte"] == "tiers":
            h = rang_de_q.get(int(x["sujet_tiers"]["qid"][1:]))
            t = rang_de_q.get(int(x["objet"]["qid"][1:]))
        else:
            h = 0
            if x["sorte_valeur"] == "e":
                t = rang_de_q.get(int(x["objet"]["qid"][1:]))
            else:
                cle = x["objet"]["valeur"]
                if cle not in rang_de_valeur:
                    rang_de_valeur[cle] = len(entites)
                    entites.append({"nom": x["forme"], "genre": "date" if x["sorte_valeur"] == "t" else "valeur", "valeur": cle})
                    ajouter(d, f, "date" if x["sorte_valeur"] == "t" else "valeur", rang_de_valeur[cle])
                t = rang_de_valeur[cle]
        if h is None or t is None:
            continue
        j = x["rang_phrase"]
        pd, pf = phrases[j]
        nommees_h = any(pd <= m[0] + a < pf for m in mentions if m[3] == h and m[2] == "nom")
        fusion = x["sorte_valeur"] == "e" and est_un_fusionnable(x["forme"], texte[a:b], [(d - a, f - a)])
        nom_h = titre if h == 0 else entites[h]["nom"]
        sortie_faits.append([h, x["relation"], t, not nommees_h, bool(fusion), nom_h, x["forme"], x["pid"], x["garde_par_filtre"]])
    # les autres noms propres du paragraphe : des mentions sans entité Wikidata résolue (ni positifs, ni négatifs)
    for d, f in noms_du_paragraphe:
        if not chevauche(d, f, occupes):
            e = len(entites)
            entites.append({"nom": texte[d:f], "genre": "nom", "qid": None})
            ajouter(d, f, "nom", e)
    paires_negatives = []
    for n in negatifs:
        h = 0 if n["a"].get("sujet") else rang_de_q.get(int(n["a"]["qid"][1:]))
        t = rang_de_q.get(int(n["b"]["qid"][1:]))
        if h is not None and t is not None:
            paires_negatives.append([h, t, n["garde_par_filtre"]])
    paires_faits = {(h, t) for h, _, t, *_ in sortie_faits}
    ignorer = []
    for o, e in rang_de_q.items():
        if e and o in faits_s_par_objet and (0, e) not in paires_faits:
            ignorer.append([0, e])     # un fait Wikidata du sujet vers cet objet, aligné ailleurs : ni positif ici, ni négatif
    mentions.sort()
    return {"titre": titre, "qid": f"Q{q}", "paragraphe": rang, "texte": texte[a:b],
            "phrases": [[d - a, f - a] for d, f in phrases], "mentions": mentions, "entites": entites, "faits": sortie_faits,
            "ignorer": ignorer, "negatifs": paires_negatives, "negatifs_explicites": True}


# ---------------------------------------------------------------------------------------------------------------------------------
# Les partages

def partage_de(titre: str, exclus: set[str], q: int | None = None, qids_exclus: set[int] | frozenset = frozenset()) -> str:
    """Le partage d'un article : « eval-externes » s'il sert à un jeu d'évaluation, sinon par le hachage stable du titre : 1 sur 100 en
    dev, 1 sur 100 en test, le reste en train. Exemple : « Xawery Żuławski » (paragraphe de contexte du dev de 2Wiki) → « eval-externes »."""
    if titre in exclus or (q is not None and q in qids_exclus):
        return "eval-externes"
    h = int(hashlib.blake2b(titre.encode("utf-8"), digest_size=8).hexdigest(), 16) % 100
    return "dev" if h == 0 else "test" if h == 1 else "train"


def titres_exclus(racine_jeux: Path = RACINE_POC / "data" / "jeux") -> dict[str, set[str]]:
    """Les titres d'articles des jeux d'évaluation externes, par jeu : paragraphes de contexte du dev de 2Wiki, du dev de MuSiQue, de la
    validation de HotpotQA (distractor), sujets de PopQA (colonne s_wiki_title).
    Exemple : {"2wiki-dev": {"Xawery Żuławski", …}, "musique-dev": {…}, "hotpotqa-validation": {…}, "popqa": {"George Rankin", …}}."""
    import csv

    sortie: dict[str, set[str]] = {}
    dev = json.loads((racine_jeux / "2wiki" / "dev.json").read_text(encoding="utf-8"))
    sortie["2wiki-dev"] = {t for q in dev for t, _ in q["context"]}
    musique = set()
    with open(racine_jeux / "musique" / "musique_ans_v1.0_dev.jsonl", encoding="utf-8") as f:
        for ligne in f:
            musique |= {p["title"] for p in json.loads(ligne)["paragraphs"]}
    sortie["musique-dev"] = musique
    import pyarrow.parquet as pq

    hotpot = set()
    for chemin in sorted((racine_jeux / "hotpotqa" / "distractor").glob("validation-*.parquet")):
        for contexte in pq.read_table(chemin, columns=["context"]).column("context").to_pylist():
            hotpot |= set(contexte["title"])
    sortie["hotpotqa-validation"] = hotpot
    with open(racine_jeux / "popqa" / "test.tsv", encoding="utf-8") as f:
        sortie["popqa"] = {x["s_wiki_title"] for x in csv.DictReader(f, delimiter="\t")}
    return sortie


# ---------------------------------------------------------------------------------------------------------------------------------
# La passe parallèle

_CONTEXTE: dict = {}


def _travail_part(i: int) -> dict:
    """Un ouvrier : la part i du corpus (la même découpe en plages d'octets que l'analyse spaCy) → ses fichiers par partage."""
    from cortex.corpus import fichier

    sortie: Path = _CONTEXTE["sortie"]
    fin_part = sortie / "parts" / f"part{i:04d}.json"
    if fin_part.exists():
        return json.loads(fin_part.read_text(encoding="utf-8"))
    debut = time.time()
    fiches = Fiches(_CONTEXTE["base"])
    q_du_rang = _CONTEXTE["q_du_rang"]
    titres = _CONTEXTE["titres"]
    exclus = _CONTEXTE["exclus"]
    rang = _CONTEXTE["debuts"][i]
    ecrits: dict[tuple[str, str], gzip.GzipFile] = {}

    def ecrire(partage: str, nom: str, x: dict) -> None:
        cle = (partage, nom)
        if cle not in ecrits:
            (sortie / partage).mkdir(parents=True, exist_ok=True)
            ecrits[cle] = gzip.open(sortie / partage / f"{nom}-part{i:04d}.jsonl.gz.tmp", "wt", encoding="utf-8", compresslevel=5)
        ecrits[cle].write(json.dumps(x, ensure_ascii=False) + "\n")

    comptes: Counter = Counter()
    wd_par_pid: Counter = Counter()
    alignes_par_pid: Counter = Counter()
    filtres_par_pid: Counter = Counter()
    tiers_par_pid: Counter = Counter()
    motifs_par_pid: dict[str, Counter] = {"N_preposition": Counter(), "oeuvre_by": Counter()}
    par_partage: Counter = Counter()
    for texte in fichier(_CONTEXTE["corpus"], (i, PARTS)):
        titre = titres[rang]
        q = int(q_du_rang[rang])
        rang += 1
        comptes["articles"] += 1
        if q == 0:
            comptes["articles_sans_element"] += 1
            continue
        try:
            resultat = aligner_article(titre, q, texte.rstrip("\n"), fiches)
        except Exception as erreur:  # noqa: BLE001 — un article qui casse ne tue pas la part
            comptes["articles_en_erreur"] += 1
            if comptes["articles_en_erreur"] <= 5:
                comptes[f"erreur:{titre}:{type(erreur).__name__}:{erreur}"[:200]] += 1
            continue
        partage = partage_de(titre, exclus, q, _CONTEXTE["qids_exclus"])
        comptes.update(resultat["comptes"])
        for p, n in resultat["faits_wikidata_par_pid"].items():
            wd_par_pid[p] += n
        if resultat["faits"]:
            comptes["articles_avec_un_fait"] += 1
            par_partage[partage + ":articles"] += 1
        for x in resultat["faits"]:
            ecrire(partage, "faits", x)
            p = int(x["pid"][1:])
            if x["sorte"] == "sujet":
                alignes_par_pid[p] += 1
                filtres_par_pid[p] += x["garde_par_filtre"]
            else:
                tiers_par_pid[p] += 1
            for m in x["motifs"]:
                motifs_par_pid[m][p] += 1
            par_partage[partage + ":faits"] += 1
            par_partage[partage + ":faits_gardes"] += x["garde_par_filtre"]
        for x in resultat["negatifs"]:
            ecrire(partage, "negatifs", x)
            par_partage[partage + ":negatifs"] += 1
            par_partage[partage + ":negatifs_gardes"] += x["garde_par_filtre"]
        for x in resultat["paragraphes"]:
            ecrire(partage, "paragraphes", x)
            par_partage[partage + ":paragraphes"] += 1
    for (partage, nom), f in ecrits.items():
        f.close()
        provisoire = sortie / partage / f"{nom}-part{i:04d}.jsonl.gz.tmp"
        provisoire.replace(provisoire.with_suffix(""))
    stats = {"part": i, "comptes": dict(comptes), "wikidata_par_pid": dict(wd_par_pid), "alignes_par_pid": dict(alignes_par_pid),
             "filtres_par_pid": dict(filtres_par_pid), "tiers_par_pid": dict(tiers_par_pid),
             "motifs_par_pid": {k: dict(v) for k, v in motifs_par_pid.items()}, "par_partage": dict(par_partage),
             "duree_s": round(time.time() - debut, 1)}
    fin_part.parent.mkdir(parents=True, exist_ok=True)
    fin_part.write_text(json.dumps(stats), encoding="utf-8")
    return stats


def preparer_contexte(sortie: Path, base: Path, corpus: Path, extrait: Path) -> None:
    """Le contexte hérité par les ouvriers (fork) : Q de chaque rang d'article (tableau numpy, 0 = pas d'élément), les titres, les débuts
    des parts, les titres exclus."""
    import numpy as np

    titres, qs = [], []
    with open(extrait / "titres_qid.tsv", encoding="utf-8") as f:
        for ligne in f:
            _, titre, q, _ = ligne.rstrip("\n").split("\t")
            titres.append(titre)
            qs.append(int(q) if q else 0)
    comptes = json.loads(COMPTES_PARTS.read_text(encoding="utf-8"))
    debuts = [0]
    for c in comptes:
        debuts.append(debuts[-1] + c)
    exclus_par_jeu = json.loads((sortie / "exclus.json").read_text(encoding="utf-8"))
    _CONTEXTE.update({"sortie": sortie, "base": base, "corpus": corpus, "q_du_rang": np.array(qs, dtype=np.int64), "titres": titres,
                      "debuts": debuts, "exclus": set().union(*map(set, exclus_par_jeu["titres"].values())),
                      "qids_exclus": set(exclus_par_jeu["qids"])})


def aligner_tout(processus: int = 40, sortie: Path = SORTIE, base: Path = BASE, corpus: Path = CORPUS, extrait: Path = EXTRAIT,
                 parts: list[int] | None = None) -> None:
    """Les 512 parts sur `processus` ouvriers ; une part finie (son `parts/partNNNN.json`) est sautée à la relance ; journal dans
    `sortie/alignement.journal`."""
    preparer_contexte(sortie, base, corpus, extrait)
    a_faire = parts if parts is not None else list(range(PARTS))
    debut = time.time()
    with open(sortie / "alignement.journal", "a", encoding="utf-8") as journal, \
            multiprocessing.get_context("fork").Pool(processus, maxtasksperchild=8) as pool:
        for n, stats in enumerate(pool.imap_unordered(_travail_part, a_faire), 1):
            journal.write(f"{time.strftime('%H:%M:%S')} part {stats['part']} ({n}/{len(a_faire)}, {time.time() - debut:,.0f} s) : "
                          f"{stats['comptes'].get('articles', 0):,} articles, {stats['comptes'].get('faits_alignes', 0):,} faits, "
                          f"{stats['comptes'].get('articles_en_erreur', 0)} en erreur\n")
            journal.flush()


def elements_par_l_api(titres: list[str]) -> dict[str, int]:
    """Les éléments Wikidata de titres de Wikipédia anglais, redirections suivies, par l'API de Wikipédia (50 titres par requête).

    À quoi ça sert : un titre d'un jeu d'évaluation écrit en 2017 (HotpotQA) peut avoir été renommé ; l'article est alors dans notre
    corpus sous un autre titre — exclure par l'élément évite cette fuite. Exemple : [« Foo (band) »] → {« Foo (band) » : 42} si la
    page redirige vers « Foo (American band) », élément Q42.
    """
    import requests

    sortie: dict[str, int] = {}
    session = requests.Session()
    session.headers["User-Agent"] = "Cortex-POC/0.1 (recherche ; robinfelez@gmail.com)"
    for i in range(0, len(titres), 50):
        lot = titres[i:i + 50]
        for essai in range(5):
            try:
                r = session.get("https://en.wikipedia.org/w/api.php", timeout=60, params={
                    "action": "query", "format": "json", "formatversion": 2, "redirects": 1, "prop": "pageprops",
                    "ppprop": "wikibase_item", "titles": "|".join(lot)}).json()
                break
            except Exception:  # noqa: BLE001 — réseau
                time.sleep(5 * (essai + 1))
        else:
            continue
        requete = r.get("query", {})
        vers = {x["from"]: x["to"] for x in requete.get("normalized", [])}
        redirige = {x["from"]: x["to"] for x in requete.get("redirects", [])}
        element = {p["title"]: int(p["pageprops"]["wikibase_item"][1:]) for p in requete.get("pages", [])
                   if p.get("pageprops", {}).get("wikibase_item", "").startswith("Q")}
        for t in lot:
            u = vers.get(t, t)
            u = redirige.get(u, u)
            if u in element:
                sortie[t] = element[u]
    return sortie


def ecrire_exclus(sortie: Path = SORTIE, extrait: Path = EXTRAIT) -> dict:
    """`exclus.json` : les titres exclus par jeu, leurs comptes (et combien sont des titres de notre corpus), et les éléments Wikidata
    de ces titres (par `titres_qid.tsv` pour ceux du corpus, par l'API pour les autres) : un article du corpus dont l'élément est exclu
    va aussi dans `eval-externes`, même sous un autre titre."""
    sortie.mkdir(parents=True, exist_ok=True)
    par_jeu = titres_exclus()
    q_du_titre = {}
    with open(extrait / "titres_qid.tsv", encoding="utf-8") as f:
        for ligne in f:
            _, titre, q, _ = ligne.rstrip("\n").split("\t")
            if q:
                q_du_titre[titre] = int(q)
    tous = set().union(*par_jeu.values())
    hors_corpus = sorted(t for t in tous if t not in q_du_titre)
    par_api = elements_par_l_api(hors_corpus)
    qids = sorted({q_du_titre[t] for t in tous if t in q_du_titre} | set(par_api.values()))
    comptes = {nom: {"titres": len(t), "dans_le_corpus": len({x for x in t if x in q_du_titre})} for nom, t in par_jeu.items()}
    comptes["union"] = {"titres": len(tous), "dans_le_corpus": len({x for x in tous if x in q_du_titre}),
                        "hors_corpus": len(hors_corpus), "hors_corpus_relies_par_l_api": len(par_api), "elements": len(qids)}
    (sortie / "exclus.json").write_text(json.dumps({"comptes": comptes, "titres": {k: sorted(v) for k, v in par_jeu.items()},
                                                    "qids": qids}, ensure_ascii=False), encoding="utf-8")
    return comptes


def rassembler_stats(sortie: Path = SORTIE, base: Path = BASE) -> dict:
    """Les comptes des 512 parts → `stats.json` : par relation, faits Wikidata des articles reliés, faits alignés (sujet), part alignée,
    gardés par le filtre, faits entre tiers, motifs ; par partage, articles, faits, négatifs, paragraphes."""
    libelles = dict(sqlite3.connect(f"file:{base}?mode=ro&immutable=1", uri=True).execute("SELECT pid, libelle FROM propriete"))
    total: dict = {"comptes": Counter(), "wikidata_par_pid": Counter(), "alignes_par_pid": Counter(), "filtres_par_pid": Counter(),
                   "tiers_par_pid": Counter(), "par_partage": Counter(), "motifs": {"N_preposition": Counter(), "oeuvre_by": Counter()}}
    parts = sorted((sortie / "parts").glob("part*.json"))
    for chemin in parts:
        s = json.loads(chemin.read_text(encoding="utf-8"))
        total["comptes"].update(s["comptes"])
        for cle in ("wikidata_par_pid", "alignes_par_pid", "filtres_par_pid", "tiers_par_pid"):
            total[cle].update({int(k): v for k, v in s[cle].items()})
        total["par_partage"].update(s["par_partage"])
        for m, c in s["motifs_par_pid"].items():
            total["motifs"][m].update({int(k): v for k, v in c.items()})
    par_relation = []
    for p, n_wd in total["wikidata_par_pid"].most_common():
        n = total["alignes_par_pid"][p]
        par_relation.append({"pid": f"P{p}", "relation": libelles.get(p, ""), "faits_wikidata": n_wd, "alignes": n,
                             "part_alignee": round(n / n_wd, 4) if n_wd else 0, "gardes_par_filtre": total["filtres_par_pid"][p],
                             "tiers": total["tiers_par_pid"][p], "motif_N_preposition": total["motifs"]["N_preposition"][p],
                             "motif_oeuvre_by": total["motifs"]["oeuvre_by"][p]})
    par_relation.sort(key=lambda x: -x["alignes"])
    stats = {"parts": len(parts), "comptes": dict(total["comptes"]), "par_partage": dict(total["par_partage"]),
             "faits_wikidata": sum(total["wikidata_par_pid"].values()), "faits_alignes_sujet": sum(total["alignes_par_pid"].values()),
             "faits_gardes_par_filtre": sum(total["filtres_par_pid"].values()), "faits_tiers": sum(total["tiers_par_pid"].values()),
             "motifs": {m: sum(c.values()) for m, c in total["motifs"].items()}, "par_relation": par_relation}
    (sortie / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("etape", choices=["exclus", "aligner", "stats"])
    p.add_argument("--processus", type=int, default=40)
    p.add_argument("--parts", type=str, default=None, help="« 0-3,10 » : seulement ces parts (essai)")
    a = p.parse_args(argv)
    if a.etape == "exclus":
        print(json.dumps(ecrire_exclus(), ensure_ascii=False, indent=1))
    elif a.etape == "aligner":
        parts = None
        if a.parts:
            parts = []
            for morceau in a.parts.split(","):
                x, _, y = morceau.partition("-")
                parts += list(range(int(x), int(y or x) + 1))
        aligner_tout(a.processus, parts=parts)
    else:
        s = rassembler_stats()
        print(json.dumps({k: v for k, v in s.items() if k != "par_relation"}, ensure_ascii=False, indent=1))
        for x in s["par_relation"][:40]:
            print(f"{x['pid']:>7} {x['relation'][:40]:<40} {x['alignes']:>10,} / {x['faits_wikidata']:>10,} ({100 * x['part_alignee']:.1f} %)")


if __name__ == "__main__":
    main()
