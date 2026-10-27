#!/usr/bin/env python3
"""Le jeu « faits → phrase » de l'interface générative : le jeu V2 Wikipédia × Wikidata lu à l'envers (PLAN-INTELLECT §8.6).

    .venv/bin/python poc/intellect/interface_jeu.py --partage train --processus 40
    .venv/bin/python poc/intellect/interface_jeu.py --explorer --parts 8        # les mots du reste, pour régler la liste des mots admis

À quoi ça sert : l'interface générative apprend à écrire une phrase anglaise à partir d'une liste de faits. Le jeu V2 (§8.12) donne, pour
chaque phrase d'un article de Wikipédia, les faits Wikidata que la phrase écrit (titre, phrase, relation, objet, forme écrite, position).
Lu à l'envers, c'est une paire d'entraînement : entrée = les faits, sortie = la phrase. Mais la plupart des phrases disent PLUS que leurs
faits alignés (« … was a Norwegian military officer and government official » : « government official » n'est pas un fait aligné) ; un
modèle appris sur elles apprendrait à ajouter ce qu'on ne lui a pas donné, c'est-à-dire à inventer. D'où le **filtre de fidélité** : une
phrase n'est gardée que si tout ce qu'elle dit est couvert par les faits fournis.

Exemple (partage train, gardée) : titre « The Underground Man (novel) », phrase « The Underground Man (1997) is a novel by Mick Jackson. »,
faits (gardés par le filtre du jeu V2) publication date 1997, form of creative work novel, author Mick Jackson → entrée
« <m> nom <f> The Underground Man <r> publication date <o> 1997 <f> The Underground Man <r> form of creative work <o> novel <f> The
Underground Man <r> author <o> Mick Jackson », sortie = la phrase. Ce qui reste hors des faits : « ( ) is a by . » — des mots-outils.

Ce que fait le filtre, sur chaque phrase (`juger_phrase`) :
1. **les étendues couvertes** : la forme écrite de chaque fait gardé par le filtre du jeu V2 (`garde_par_filtre`), le sujet tiers d'un fait
   entre tiers, et le sujet lui-même (son titre sans la parenthèse, ou une suite contiguë de ses mots : « Quinn » pour « Wayne Quinn ») ;
2. **la réduction des parenthèses** : une parenthèse dont rien n'est couvert est retirée (« Mandelieu-la-Napoule (; ; locally spelled
   Mandelieu-La Napoule) is … ») ; dans une parenthèse qui a du couvert, les morceaux séparés par « ; » sans rien de couvert sont retirés
   (« (Arbërisht: Zef Serembe; 6 March 1844 – 31 December 1901) » → « (6 March 1844 – 31 December 1901) ») ;
3. **le reste** (les jetons hors des étendues couvertes) ne doit contenir : aucun chiffre ; aucun mot à majuscule (sauf le premier mot de
   la phrase quand c'est un mot-outil : « The », « In », « He ») ; que des mots de la liste admise — les mots-outils (`MOTS_OUTILS`) et
   les mots qui disent une relation (`MOTS_DE_RELATION` : « born » n'est admis que si la phrase a une date ou un lieu de naissance parmi
   ses faits, « directed » que si elle a un réalisateur). « politician », « former », « independent » ne sont dans aucune liste : une phrase
   qui les a sans fait qui les couvre est écartée ;
4. **le sujet** doit être nommé ou repris par un pronom (`sujet_dans_la_phrase` ≠ « aucun ») ; une phrase qui ne le nomme pas (« The
   district covers an area of 299.5 square kilometres. ») ne dit pas de qui elle parle.

L'entrée du modèle (`entree_des_faits`) : une marque de la mention du sujet (`<m> nom`, ou le pronom écrit : `<m> he`, pour ne pas lui
faire deviner le sexe), puis chaque fait `<f> sujet <r> relation <o> objet`. L'objet est le libellé Wikidata quand la forme écrite s'en
déduit (forme comprise dans le libellé, « Newcastle United » pour « Newcastle United F.C. », ou gentilé, « Norwegian » pour « Norway »),
la forme écrite sinon (« Kristiania » n'est pas « Christiania » : le modèle ne doit pas apprendre à changer un nom) ; une date est écrite
AAAA-MM-JJ tronquée à la précision écrite (« 1817-07-12 », « 1997 ») ; un nombre sans ses virgules. L'ordre des faits est tiré au sort.

Sorties : `poc/data/jeux/interface/<partage>.jsonl.gz` (une paire par ligne : titre, entree, sortie, faits, relations) et
`<partage>.stats.json` (phrases lues, gardées, raisons du rejet, faits par phrase, relations).
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER_V2 = RACINE_POC / "data" / "jeux" / "wikidata-aligne"
DOSSIER_SORTIE = RACINE_POC / "data" / "jeux" / "interface"
BASE_WIKIDATA = RACINE_POC / "data" / "jeux" / "wikidata" / "wikidata_enwiki.sqlite"
CHEMIN_GENTILES = DOSSIER_SORTIE / "gentiles.json"

JETON = re.compile(r"\w+|[^\w\s]")

# ── les mots-outils : ils ne disent aucun fait (déterminants, prépositions, conjonctions, auxiliaires, pronoms, ponctuation) ──
MOTS_OUTILS = frozenset("""
a an the this that these those it its he she him her his hers they them their theirs who whom whose which what where when
is was are were be been being has have had having do does did will would shall should may might can could must
of in on at by for from to into onto with within without as than then also and or but nor both either neither
s t
""".split()) | frozenset(list("()[],.;:-–—'\"’‘“”/&"))

# Les pronoms qui reprennent le sujet : admis partout (la phrase « He was born in Kristiania » parle du sujet).
PRONOMS_DU_SUJET = frozenset({"he", "she", "it", "they", "his", "her", "its", "their", "him", "them"})

# ── les mots qui disent une relation : admis seulement quand un fait de cette relation est fourni ──
# (chaque entrée : la relation → les mots que la phrase emploie pour la dire ; « born » pour une date de naissance, « directed » pour un
# réalisateur). La liste vient de la lecture des mots les plus fréquents du reste par relation (`--explorer`), relue à la main : un nom de
# sorte (« film », « village ») ou un métier n'y est jamais — ce sont des faits, ils doivent être fournis.
MOTS_DE_RELATION: dict[str, frozenset] = {}


def _mots(relations: str, mots: str) -> None:
    for r in relations.split("|"):
        MOTS_DE_RELATION[r.strip()] = MOTS_DE_RELATION.get(r.strip(), frozenset()) | frozenset(mots.split())


_mots("date of birth|place of birth", "born birth native")
_mots("date of death|place of death|cause of death", "died death dead killed")
_mots("place of burial", "buried interred burial")
_mots("director", "directed director directing")
_mots("screenwriter", "written writer screenplay wrote")
_mots("author", "written writer wrote")
_mots("producer", "produced producer")
_mots("composer", "composed composer music")
_mots("performer", "performed recorded sung singer artist")
_mots("cast member", "starring starred stars star")
_mots("publication date", "released published release")
_mots("inception", "founded established formed opened created")
_mots("date of official opening", "opened")
_mots("founded by", "founded established")
_mots("spouse", "married wife husband spouse marriage")
_mots("father|mother", "son daughter child born father mother parents")
_mots("child", "son daughter children child father mother")
_mots("sibling", "brother sister siblings sibling")
_mots("educated at", "educated studied graduated attended")
_mots("employer", "worked works employed taught")
_mots("member of sports team", "played plays playing joined signed")
_mots("position held", "served elected appointed")
_mots("participant in|sports discipline competed in", "competed participated represented")
_mots("shares border with", "borders bordered border")
_mots("inception", "built")
_mots("located in the administrative territorial entity|country|location|located in/on physical feature",
      "located situated")
_mots("headquarters location", "headquartered based headquarters")
_mots("award received", "won awarded received")
_mots("member of political party", "member")
_mots("member of", "member")
_mots("record label", "released label")
_mots("named after", "named")
_mots("capital", "capital")
_mots("population", "population")
_mots("country of citizenship", "citizen")


def jetons(texte: str) -> list[tuple[str, int, int]]:
    """Les jetons (mot ou signe) d'un texte avec leurs positions en caractères. Exemple : « Born 1950. » → [(Born, 0, 4), (1950, 5, 9),
    (., 9, 10)]."""
    return [(m.group(), m.start(), m.end()) for m in JETON.finditer(texte)]


def cle(texte: str) -> str:
    """Minuscules, ponctuation en espaces, espaces simples : « Newcastle United F.C. » → « newcastle united f c »."""
    # (« İ » turc : sa minuscule Python est « i » + un point combinant, que la ponctuation couperait : « İkinci » → « i kinci »)
    return " ".join(re.sub(r"[^\w\s]", " ", (texte or "").replace("İ", "I").lower()).split())


def nom_du_sujet(titre: str) -> str:
    """Le titre sans sa parenthèse finale : « The Underground Man (novel) » → « The Underground Man »."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", titre).strip() or titre


def etendues_du_sujet(phrase: str, titre: str) -> list[tuple[int, int]]:
    """Les étendues de la phrase qui nomment le sujet : le nom entier (titre sans parenthèse, ou avant la virgule : « John Tuchet » pour
    « John Tuchet, 6th Baron Audley »), ou une suite contiguë de ses mots qui commence par une majuscule (« Quinn » pour « Wayne Quinn »,
    « Mackay Jr. » pour « Leo Mackay Jr. »). Exemple : (« In 2001 Quinn was loaned… », « Wayne Quinn ») → [(8, 13)]."""
    nom = nom_du_sujet(titre)
    mots_du_nom = [m.lower() for m, _, _ in jetons(nom)]
    if not mots_du_nom:
        return []
    js = jetons(phrase)
    sortie = []
    k = 0
    while k < len(js):
        meilleur = 0
        # la plus longue suite de jetons de la phrase qui est une suite contiguë des mots du nom
        for debut_nom in range(len(mots_du_nom)):
            n = 0
            while (k + n < len(js) and debut_nom + n < len(mots_du_nom) and js[k + n][0].lower() == mots_du_nom[debut_nom + n]):
                n += 1
            meilleur = max(meilleur, n)
        if meilleur and js[k][0][:1].isupper():
            # une suite qui ne finit pas sur un mot-outil seul (« The » de « The Underground Man » écrit seul n'est pas le sujet)
            while meilleur and js[k + meilleur - 1][0].lower() in MOTS_OUTILS and meilleur < len(mots_du_nom):
                meilleur -= 1
            if meilleur and not (meilleur == 1 and js[k][0].lower() in MOTS_OUTILS):
                sortie.append((js[k][1], js[k + meilleur - 1][2]))
                k += meilleur
                continue
        k += 1
    return sortie


@dataclass
class Jeton:
    """Un jeton de la phrase : son texte, ses positions, l'espace qui le précède, s'il est couvert par un fait, s'il est gardé."""
    texte: str
    debut: int
    fin: int
    espace: str
    couvert: bool = False
    garde: bool = True
    accorder: bool = False          # un article dont le mot suivant a été retiré : « a » ou « an » à revoir


def jetons_marques(phrase: str, etendues: list[tuple[int, int]]) -> list[Jeton]:
    """Les jetons d'une phrase, chacun marqué couvert s'il touche une étendue couverte. Exemple : (« The Plague is a novel. », [(0, 10)])
    → The (couvert), Plague (couvert), is, a, novel, ."""
    sortie, precedent = [], 0
    for mot, a, z in jetons(phrase):
        sortie.append(Jeton(mot, a, z, phrase[precedent:a], any(x < z and a < y for x, y in etendues)))
        precedent = z
    return sortie


def _gardes(js: list[Jeton]) -> list[int]:
    return [k for k, j in enumerate(js) if j.garde]


def reduire_parentheses(js: list[Jeton]) -> None:
    """Retire (marque non gardés) les parenthèses sans rien de couvert et, dans une parenthèse qui a du couvert, ses morceaux séparés par
    « ; » sans rien de couvert. Exemple : « Giuseppe Serembe (Arbërisht: Zef Serembe; 6 March 1844 – 31 December 1901) was … » avec les
    deux dates couvertes → « Giuseppe Serembe (6 March 1844 – 31 December 1901) was … »."""
    pile = []
    paires = []
    for k, j in enumerate(js):
        if j.texte == "(":
            pile.append(k)
        elif j.texte == ")" and pile:
            paires.append((pile.pop(), k))
    for a, z in paires:                      # les parenthèses intérieures d'abord (fermées plus tôt)
        if not any(js[k].couvert for k in range(a + 1, z) if js[k].garde):
            for k in range(a, z + 1):
                js[k].garde = False
            continue
        morceau: list[int] = []
        for k in list(range(a + 1, z)) + [z]:
            if k == z or js[k].texte == ";":
                if morceau and not any(js[i].couvert for i in morceau):
                    for i in morceau:
                        js[i].garde = False
                    if k < z:
                        js[k].garde = False
                morceau = []
            elif js[k].garde:
                morceau.append(k)


MOTS_JAMAIS_RETIRES = frozenset("""
first second third fourth fifth sixth seventh eighth ninth tenth last only sole main chief principal largest oldest youngest
not no non never none one two three four five six seven eight nine ten many several few some most all both each every other another
eldest elder younger older same different
during after before until since via through between among near under over against around about across along behind beyond despite
toward towards upon without throughout including like unlike per plus except outside inside within onto off up down out
also later then now once still again formerly originally currently previously already
""".split())


def _est_mot_retirable(j: Jeton, admis: frozenset, gentiles_ecrits: frozenset) -> bool:
    """Un mot qu'on peut retirer sans changer ce que la phrase dit du reste : un mot en lettres minuscules hors des mots admis et des mots
    jamais retirés (ordinaux, superlatifs, négation, quantités), ou un gentilé non couvert (« American » de « an American song »)."""
    if j.couvert or not j.garde or not j.texte.isalpha():
        return False
    bas = j.texte.lower()
    if bas in MOTS_JAMAIS_RETIRES or bas.endswith("est"):
        return False
    if j.texte.islower():
        return bas not in admis
    return bas in gentiles_ecrits


def retirer_coordonnes(js: list[Jeton], admis: frozenset) -> None:
    """Retire un dernier élément coordonné non couvert : « … an American actor and singer. » (actor couvert, singer non) → « … an American
    actor. » ; dans une liste, la virgule avant le dernier élément gardé devient « and » : « teacher, writer, philosopher, and reformer »
    → « teacher, writer and philosopher »."""
    g = _gardes(js)
    for pos, k in enumerate(g):
        if js[k].texte.lower() not in ("and", "or") or not js[k].garde:
            continue
        # le mot couvert juste avant (une virgule tolérée entre les deux)
        p = pos - 1
        virgule = None
        if p >= 0 and js[g[p]].texte == ",":
            virgule = g[p]
            p -= 1
        if p < 0 or not js[g[p]].couvert:
            continue
        # la suite de mots non couverts, minuscules, hors des mots admis, jusqu'à la ponctuation ou la fin
        q = pos + 1
        suite = []
        while q < len(g) and js[g[q]].texte.isalpha() and js[g[q]].texte.islower() and not js[g[q]].couvert \
                and js[g[q]].texte.lower() not in admis and js[g[q]].texte.lower() not in MOTS_JAMAIS_RETIRES:
            suite.append(g[q])
            q += 1
        if not suite or len(suite) > 4 or (q < len(g) and js[g[q]].texte not in (".", ",", ";", ")")):
            continue
        for i in suite + [k] + ([virgule] if virgule is not None else []):
            js[i].garde = False
        # la liste : remonter le nom couvert juste avant ; s'il suit une virgule précédée d'un mot couvert, la virgule devient « and »
        r = p
        while r > 0 and js[g[r - 1]].couvert:
            r -= 1
        if r > 0 and js[g[r - 1]].texte == "," and r > 1 and js[g[r - 2]].couvert:
            js[g[r - 1]].texte = "and"
            js[g[r - 1]].espace = " "
        return retirer_coordonnes(js, admis)


def retirer_modificateurs(js: list[Jeton], admis: frozenset, gentiles_ecrits: frozenset) -> None:
    """Retire les mots qualifiants non couverts juste avant un nom couvert, quand ils suivent un article, une virgule, « and » ou un mot
    couvert : « Adam of Bremen was a German medieval chronicler » (German, chronicler couverts) → « … was a German chronicler » ; « an
    illustrated book » → « a book » (l'article est accordé ensuite)."""
    g = _gardes(js)
    pos = 0
    while pos < len(g):
        k = g[pos]
        if not _est_mot_retirable(js[k], admis, gentiles_ecrits):
            pos += 1
            continue
        fin = pos
        while fin < len(g) and _est_mot_retirable(js[g[fin]], admis, gentiles_ecrits):
            fin += 1
        avant = js[g[pos - 1]] if pos > 0 else None
        apres = js[g[fin]] if fin < len(g) else None
        bon_avant = avant is not None and (avant.couvert or avant.texte.lower() in ("a", "an", "the", ",", "and", "his", "her", "its",
                                                                                      "their"))
        colle = (apres is not None and apres.espace == "") or (pos > 0 and js[k].espace == "")    # « high-precision » : pas un mot seul
        # le mot couvert qui suit est un nom commun (« chronicler », « book ») : retirer avant un nom propre (« the American indie rock
        # band The Walkmen », « a transit agency serving Lancaster County ») emporterait la tête du groupe
        if bon_avant and apres is not None and apres.couvert and apres.texte.isalpha() and apres.texte.islower() and not colle:
            for i in g[pos:fin]:
                js[i].garde = False
            if avant.texte.lower() in ("a", "an"):
                avant.accorder = True
        pos = fin


def accorder_articles(js: list[Jeton]) -> None:
    """« a » ou « an » selon le mot gardé qui suit (après un retrait : « an illustrated book » → « a book »)."""
    g = _gardes(js)
    for pos, k in enumerate(g[:-1]):
        bas = js[k].texte.lower()
        if bas not in ("a", "an") or not js[k].accorder:
            continue
        suivant = js[g[pos + 1]].texte.lower()
        voyelle = suivant[:1] in "aeiou" and not suivant.startswith(("uni", "use", "usu", "eu", "one", "ur")) \
            or suivant.startswith(("hour", "honest", "honor", "honour", "heir"))
        voulu = "an" if voyelle else "a"
        if bas != voulu:
            js[k].texte = voulu if js[k].texte.islower() else voulu.capitalize()


def nettoyer_ponctuation(js: list[Jeton]) -> None:
    """Après les retraits : une virgule ou un « ; » suivi d'une autre ponctuation de fin, ou juste après « ( », est retiré ; « ( ) »
    vide est retiré."""
    change = True
    while change:
        change = False
        g = _gardes(js)
        for pos, k in enumerate(g):
            t = js[k].texte
            suivant = js[g[pos + 1]].texte if pos + 1 < len(g) else None
            precedent = js[g[pos - 1]].texte if pos > 0 else None
            if t in (",", ";") and (suivant in (",", ".", ";", ")", ":", None) or precedent in ("(", None)):
                js[k].garde = False
                change = True
                break
            if t == "(" and suivant == ")":
                js[k].garde = js[g[pos + 1]].garde = False
                change = True
                break


def texte_garde(js: list[Jeton]) -> str:
    """Le texte des jetons gardés : l'espace d'origine entre deux jetons voisins, une espace là où des jetons ont été retirés (aucune
    devant une ponctuation fermante, aucune après « ( »)."""
    morceaux = []
    precedent = None
    for k, j in enumerate(js):
        if not j.garde:
            continue
        if precedent is None:
            sep = ""
        elif precedent == k - 1:
            sep = j.espace
        else:
            trou = "".join(js[i].espace for i in range(precedent + 1, k + 1))
            sep = " " if trou else ""
            if j.texte in (",", ".", ";", ":", ")") or js[precedent].texte == "(":
                sep = ""
        morceaux.append(sep + j.texte)
        precedent = k
    texte = "".join(morceaux).strip()
    return texte[:1].upper() + texte[1:] if texte else texte


def date_tronquee(valeur: str, precision: str | None) -> str:
    """Une date Wikidata (« 1844-03-06T00:00:00Z », « -0044-03-15T… ») tronquée à la précision écrite dans la phrase : jour → « 1844-03-06 »,
    mois → « 1844-03 », année → « 1844 »."""
    m = re.match(r"([+-]?)(\d+)-(\d{2})-(\d{2})", valeur)
    if not m:
        return valeur
    signe = "-" if m.group(1) == "-" else ""
    annee = f"{signe}{int(m.group(2)):04d}"
    if precision == "jour":
        return f"{annee}-{m.group(3)}-{m.group(4)}"
    if precision == "mois":
        return f"{annee}-{m.group(3)}"
    return annee


def date_ecrite(fait: dict) -> str | None:
    """La date d'un fait telle que la phrase l'écrit, en AAAA, AAAA-MM ou AAAA-MM-JJ, si la forme écrite est UNE date dont l'année est celle
    de Wikidata ; rien sinon (la phrase ne serait pas fidèle à l'entrée). Wikidata écrit une année seule « 1901-01-01 » : la forme « 31
    December 1901 » donne « 1901-12-31 » (ce que la phrase dit). Exemple : forme « 1895–1972 » → rien (deux années : la seconde ne serait
    couverte par aucun fait)."""
    from ingestion.dates import analyser_date_texte
    forme = fait.get("forme") or ""
    nombres = re.findall(r"\d+", forme)
    base = analyser_date_texte(forme)
    m = re.match(r"([+-]?)(\d+)-", str(fait["objet"].get("valeur", "")))
    if not base or not m:
        return None
    annee, mois, jour = (int(x) for x in base[2:].split("-"))
    if m.group(1) == "-" or annee != int(m.group(2)) or len(nombres) != (1 + (jour > 0)):
        return None
    return f"{annee:04d}" + (f"-{mois:02d}" if mois else "") + (f"-{jour:02d}" if jour else "")


def valeur_de_l_objet(fait: dict, gentiles: dict[str, set[str]], hasard: random.Random | None = None) -> str | None:
    """L'objet d'un fait tel que l'entrée le donne, ou rien si la forme écrite ne peut pas être fidèle à une valeur. Une entité : le
    libellé Wikidata si la forme écrite s'en déduit (forme comprise dans le libellé, ou gentilé du libellé), sinon la forme écrite ; avec
    `hasard`, la forme écrite une fois sur quatre même quand le libellé convient (les bases takalaya rendent l'une ou l'autre). Une date :
    `date_ecrite`. Un nombre : le nombre écrit, sans virgules. Exemple : country of citizenship {Norway} écrit « Norwegian » → « Norway » ;
    place of birth {Christiania} écrit « Kristiania » → « Kristiania »."""
    objet, forme = fait["objet"], fait.get("forme") or ""
    if "qid" in objet:
        libelle = objet.get("libelle") or forme
        cf, cl = cle(forme), cle(libelle)
        deductible = bool(cf) and (f" {cf} " in f" {cl} " or cf in gentiles.get(cl, ()))
        if not deductible or (hasard is not None and hasard.random() < 0.25):
            return re.sub(r"^the\s+", "", forme, flags=re.I)
        return libelle
    if fait.get("sorte_valeur") == "t":
        return date_ecrite(fait)
    if fait.get("sorte_valeur") == "q":
        nombre = re.fullmatch(r"\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*", forme)
        return (nombre.group(1).replace(",", "") + (nombre.group(2) or "")) if nombre else None
    return re.sub(r"^[a-z]{2,3}:", "", str(objet.get("valeur", "")))     # un texte monolingue « fr:Mandelieu » → « Mandelieu »


def entree_des_faits(faits: list[tuple[str, str, str]], mention: str = "nom", question: str | None = None) -> str:
    """L'entrée du modèle : la question éventuelle, la marque de mention du sujet, puis les faits (sujet, relation, objet).
    Exemple : [(« Adolph Frederik Munthe », « date of birth », « 1817-07-12 »)] → « <m> nom <f> Adolph Frederik Munthe <r> date of
    birth <o> 1817-07-12 »."""
    morceaux = []
    if question:
        morceaux.append(f"<q> {question}")
    morceaux.append(f"<m> {mention}")
    for s, r, o in faits:
        morceaux.append(f"<f> {s} <r> {r} <o> {o}")
    return " ".join(morceaux)


def mots_admis(relations: set[str]) -> frozenset:
    """Les mots du reste admis pour une phrase dont les faits ont ces relations : les mots-outils, les pronoms, et les mots de chaque
    relation. Exemple : {director} → mots-outils + {directed, director, directing}."""
    admis = set(MOTS_OUTILS) | PRONOMS_DU_SUJET
    for r in relations:
        admis |= MOTS_DE_RELATION.get(r, frozenset())
    return frozenset(admis)


# les relations Wikidata « de sorte » cherchées dans le reste de la phrase (`realigner_sortes`) : « district », « film », « footballer »
INCLUSION_WIKIDATA = {17: "country", 131: "located in the administrative territorial entity", 276: "location",
                      706: "located in/on physical feature"}
RELATIONS_DE_SORTE = {31: "instance of", 106: "occupation", 279: "subclass of", 7937: "form of creative work", 136: "genre"}


class SortesWikidata:
    """Les objets des relations de sorte (instance of, occupation…) de chaque sujet, lus dans la base Wikidata, avec leurs noms (libellé et
    alias). Exemple : Q861603 (Giuseppe Serembe) → [(occupation, « poet », {poet, poetess…})]."""

    def __init__(self, chemin: Path = BASE_WIKIDATA) -> None:
        self.c = sqlite3.connect(f"file:{chemin}?mode=ro", uri=True)
        self.noms: dict[int, tuple[str, set[str]]] = {}

    def _noms(self, q: int) -> tuple[str, set[str]]:
        if q not in self.noms:
            libelle, alias = None, set()
            for forme, sorte in self.c.execute("select forme, sorte from nom where q = ? and sorte in ('L', 'A')", (q,)):
                if sorte == "L":
                    libelle = forme
                alias.add(cle(forme))
            self.noms[q] = (libelle or "", alias)
        return self.noms[q]

    def inclusion(self, qid_a: str | None, qid_b: str | None) -> str | None:
        """La relation Wikidata qui met le lieu A dans B (country P17, located in the administrative territorial entity P131, location
        P276, located in/on physical feature P706), ou rien. Exemple : (Aarhus, Denmark) → « country »."""
        try:
            qa, qb = int(str(qid_a).lstrip("Q")), str(qid_b).lstrip("Q")
        except (ValueError, TypeError):
            return None
        for (pid,) in self.c.execute("select pid from fait where q = ? and pid in (17, 131, 276, 706) and valeur = ?", (qa, qb)):
            return INCLUSION_WIKIDATA[pid]
        return None

    def sortes(self, qid: str) -> list[tuple[str, str, set[str]]]:
        """[(relation, libellé, clés des noms)] des relations de sorte du sujet."""
        try:
            q = int(qid.lstrip("Q"))
        except (ValueError, AttributeError):
            return []
        sortie = []
        for pid, valeur in self.c.execute("select pid, valeur from fait where q = ? and sorte = 'e'", (q,)):
            if pid in RELATIONS_DE_SORTE and not (pid == 31 and valeur == "5"):
                libelle, noms = self._noms(int(valeur))
                if libelle:
                    sortie.append((RELATIONS_DE_SORTE[pid], libelle, noms))
        return sortie


def realigner_sortes(js: list[Jeton], sortes: list[tuple[str, str, set[str]]]) -> list[tuple[str, str, str]]:
    """Les mots de sorte du reste (« district », « film », « footballer ») qui nomment l'objet d'une relation de sorte du sujet dans
    Wikidata : le fait est ajouté à l'entrée et les mots deviennent couverts. Une suite de mots non couverts correspond si sa clé est un
    nom de l'objet (libellé ou alias : « footballer » pour « association football player ») ou le début ou la fin de son libellé
    (« district » pour « district of Nepal », « film » pour « feature film »). Rend [(relation, libellé ou forme, forme écrite)].
    Exemple : « Andersonville is a city in Sumter County » et instance of « city of the United States » → [(instance of, city of the
    United States, city)]."""
    trouves = []
    if not sortes:
        return trouves
    k = 0
    while k < len(js):
        if js[k].couvert or not js[k].texte.isalpha() or not js[k].texte.islower() or js[k].texte in MOTS_OUTILS:
            k += 1
            continue
        fin = k
        while fin < len(js) and not js[fin].couvert and js[fin].texte.isalpha() and js[fin].texte.islower() \
                and js[fin].texte not in MOTS_OUTILS:
            fin += 1
        pris = False
        for longueur in range(fin - k, 0, -1):
            for debut in range(k, fin - longueur + 1):
                cle_suite = " ".join(j.texte for j in js[debut:debut + longueur])
                for relation, libelle, noms in sortes:
                    cl = cle(libelle)
                    exact = cle_suite in noms
                    bord = cl.startswith(cle_suite + " ") or cl.endswith(" " + cle_suite) or cl == cle_suite
                    if exact or bord:
                        for j in js[debut:debut + longueur]:
                            j.couvert = True
                        forme = " ".join(j.texte for j in js[debut:debut + longueur])
                        trouves.append((relation, libelle if bord else forme, forme))
                        pris = True
                        break
                if pris:
                    break
            if pris:
                break
        k = fin if not pris else k
    return trouves


def juger_phrase(faits: list[dict], gentiles: dict[str, set[str]] | None = None, hasard: random.Random | None = None,
                 sortes: list[tuple[str, str, set[str]]] | None = None, wikidata: "SortesWikidata | None" = None) -> dict:
    """Le verdict du filtre de fidélité sur une phrase et ses faits (tous de la même phrase du jeu V2). Rend {garde, raison, phrase (réduite),
    faits [(sujet, relation, objet)], mention, reste (les mots du reste)}. Raisons du rejet : « sujet absent », « aucun fait gardé »,
    « valeur infidèle » (une date écrite qui n'est pas UNE date de l'année Wikidata), « chiffre hors des faits », « nom propre hors des
    faits », « mot hors de la liste ».
    Exemple : la phrase de Munthe avec ses quatre faits → « … was a Norwegian military officer. » (« and government official » retiré)."""
    gentiles = gentiles or {}
    gentiles_ecrits = frozenset(g for v in gentiles.values() for g in v if " " not in g)
    premier = faits[0]
    titre, phrase = premier["titre"], premier["phrase"]
    if premier.get("sujet_dans_la_phrase") == "aucun" and all(f["sorte"] == "sujet" for f in faits):
        return {"garde": False, "raison": "sujet absent"}
    gardes = [f for f in faits if f.get("garde_par_filtre")]
    if not gardes:
        return {"garde": False, "raison": "aucun fait gardé"}
    nom = nom_du_sujet(titre)
    triplets: list[tuple[str, str, str]] = []
    qids = {cle(nom): premier.get("qid_sujet")}          # les qids des valeurs, pour réaligner une juxtaposition (`inclusion`)
    for f in gardes:
        s = f["sujet_tiers"]["nom"] if f["sorte"] == "tiers" and f.get("sujet_tiers") else nom
        o = valeur_de_l_objet(f, gentiles, hasard)
        if o is None:
            return {"garde": False, "raison": "valeur infidèle"}
        if f["sorte"] == "tiers" and f.get("sujet_tiers"):
            qids.setdefault(cle(s), f["sujet_tiers"].get("qid"))
        if "qid" in f["objet"]:
            qids.setdefault(cle(o), f["objet"]["qid"])
        if (s, f["relation"], o) not in triplets:
            triplets.append((s, f["relation"], o))
    etendues = [(f["position"]["debut"], f["position"]["fin"]) for f in gardes]
    for f in gardes:
        if f["sorte"] == "tiers" and f.get("sujet_tiers"):
            etendues.append((f["sujet_tiers"]["debut"], f["sujet_tiers"]["fin"]))
    sujet = etendues_du_sujet(phrase, titre)
    js = jetons_marques(phrase, etendues + sujet)
    for relation, objet, _ in realigner_sortes(js, sortes or []):
        if (nom, relation, objet) not in triplets:
            triplets.append((nom, relation, objet))
    relations = {r for _, r, _ in triplets}
    admis = mots_admis(relations)
    reduire_parentheses(js)
    retirer_coordonnes(js, admis)
    retirer_modificateurs(js, admis, gentiles_ecrits)
    accorder_articles(js)
    nettoyer_ponctuation(js)
    reste = []
    raison = None
    g = _gardes(js)
    for pos, k in enumerate(g):
        j = js[k]
        if j.couvert:
            continue
        reste.append(j.texte)
        if raison:
            continue
        bas = j.texte.lower()
        if any(c.isdigit() for c in j.texte):
            raison = "chiffre hors des faits"
        elif j.texte[:1].isupper() and not (pos == 0 and (bas in MOTS_OUTILS or bas in PRONOMS_DU_SUJET)) and bas not in PRONOMS_DU_SUJET:
            raison = "nom propre hors des faits"
        elif bas not in admis:
            raison = "mot hors de la liste"
    sujet_garde = any(js[k].couvert and any(a <= js[k].debut and js[k].fin <= z for a, z in sujet) for k in g)
    if not raison and not sujet_garde and premier.get("sujet_dans_la_phrase") == "nom" and all(f["sorte"] == "sujet" for f in gardes):
        raison = "sujet non retrouvé"
    if not raison and js[g[-1]].texte not in (".", "!", "?"):
        raison = "phrase coupée"
    if raison:
        return {"garde": False, "raison": raison, "reste": reste, "relations": sorted(relations)}
    phrase_reduite = " ".join(texte_garde(js).split())
    # les règles v2 (les mêmes que la relecture, `interface_verifier.py`) : un mot perdu à l'export du corpus (« was a of the », « At the ,
    # Wamboin had… »), une phrase sans verbe (« Ayer, A.J. (1989). »), deux lieux juxtaposés sans fait qui les relie (« born in Aarhus,
    # Denmark » avec seulement le lieu de naissance et la nationalité : le fait (Aarhus, country, Denmark) est réaligné depuis Wikidata,
    # sinon la phrase est écartée), un nom de personne écrit en partie (« Pierre » pour l'entrée « Pierre Curie »)
    from intellect.interface_verifier import juxtapositions, mot_manquant, noms_coupes, sans_verbe, formes_entieres, RELATIONS_DE_PERSONNE
    raison_v2 = None
    if mot_manquant(phrase_reduite, [nom] + [x for f in triplets for x in (f[0], f[2])]):
        raison_v2 = "mot manquant"
    elif sans_verbe(phrase_reduite, [nom] + [x for f in triplets for x in (f[0], f[2])]):
        raison_v2 = "sans verbe"
    else:
        for a, b in juxtapositions(phrase_reduite, triplets):
            relation = wikidata.inclusion(qids.get(cle(a)), qids.get(cle(b))) if wikidata is not None else None
            if relation is None:
                raison_v2 = "juxtaposition"
                break
            triplets.append((a, relation, b))
        if raison_v2 is None and juxtapositions(phrase_reduite, triplets):
            raison_v2 = "juxtaposition"
    if raison_v2 is None:
        autres = {s for s, _, _ in triplets if cle(s) != cle(nom)} | \
            {o for _, r, o in triplets if r in RELATIONS_DE_PERSONNE and cle(o) != cle(nom)}
        if noms_coupes(phrase_reduite, triplets, noms=autres):
            raison_v2 = "nom coupé"
    if raison_v2:
        return {"garde": False, "raison": raison_v2, "reste": reste, "relations": sorted(relations)}
    # la mention du sujet : « nom » s'il est écrit en entier (et pas d'abord en partie), « court » s'il n'est écrit qu'en partie
    # (« Korzybski studied… » pour Alfred Korzybski : à l'usage, l'entrée demande toujours « nom », et le modèle apprend à écrire le nom
    # entier), sinon le premier pronom qui le reprend
    texte_cle = f" {cle(phrase_reduite)} "
    entier = any(f" {' '.join(f)} " in texte_cle for f in formes_entieres(nom))
    coupe = bool(noms_coupes(phrase_reduite, triplets, noms={nom}))
    mention = "nom" if entier and not coupe else "court" if coupe else "nom"
    if not entier and not coupe:
        sujet_garde = False                # le sujet n'est écrit que dans une autre valeur (« Palaiologos » de « Michael IX Palaiologos »)
    if not sujet_garde:
        mention = "nom"
        for k in g:
            bas = js[k].texte.lower()
            if bas in ("he", "she", "it", "they", "his", "her", "its", "their", "him", "them"):
                mention = {"his": "he", "him": "he", "her": "she", "its": "it", "their": "they", "them": "they"}.get(bas, bas)
                break
    if mention == "nom" and not sujet_garde and any(f["sorte"] == "sujet" for f in gardes):
        # ni le nom ni un pronom : « is an athletic stadium in Aizuwakamatsu… » (le nom japonais perdu à l'export du corpus)
        return {"garde": False, "raison": "sujet non retrouvé", "reste": reste, "relations": sorted(relations)}
    if hasard is not None:
        hasard.shuffle(triplets)
    return {"garde": True, "raison": None, "phrase": phrase_reduite, "faits": triplets, "mention": mention,
            "reste": reste, "relations": sorted(relations), "originale": phrase}


def phrases_d_une_part(chemin: Path):
    """Les faits d'une part regroupés par phrase (titre, paragraphe, rang de la phrase), dans l'ordre du fichier."""
    groupes: dict[tuple, list[dict]] = defaultdict(list)
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            groupes[(d["titre"], d["paragraphe"], d["rang_phrase"])].append(d)
    return groupes


def charger_gentiles(chemin: Path = CHEMIN_GENTILES) -> dict[str, set[str]]:
    """Les gentilés : clé du libellé d'un pays ou d'un lieu → clés de ses gentilés (« norway » → {« norwegian »}). Lus une fois dans la
    base Wikidata (écritures de sorte D, P1549) et gardés en JSON."""
    if not chemin.exists():
        chemin.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(f"file:{BASE_WIKIDATA}?mode=ro", uri=True)
        par_q: dict[int, set[str]] = defaultdict(set)
        for q, forme in c.execute("select q, forme from nom where sorte = 'D'"):
            par_q[q].add(cle(forme))
        sortie: dict[str, set[str]] = defaultdict(set)
        qs = list(par_q)
        for i in range(0, len(qs), 900):
            morceau = qs[i:i + 900]
            for q, forme in c.execute(f"select q, forme from nom where sorte = 'L' and q in ({','.join('?' * len(morceau))})", morceau):
                sortie[cle(forme)] |= par_q[q]
        json.dump({k: sorted(v) for k, v in sortie.items()}, open(chemin, "w", encoding="utf-8"), ensure_ascii=False)
    return {k: set(v) for k, v in json.load(open(chemin, encoding="utf-8")).items()}


def _traiter_part(args) -> tuple[list[dict], Counter, Counter, Counter]:
    chemin, partage, graine = args
    gentiles = charger_gentiles()
    wikidata = SortesWikidata()
    hasard = random.Random(f"{graine}:{chemin.name}")
    paires, raisons, relations, nb_faits = [], Counter(), Counter(), Counter()
    for (titre, para, rang), faits in phrases_d_une_part(chemin).items():
        v = juger_phrase(faits, gentiles, hasard, wikidata.sortes(faits[0].get("qid_sujet")), wikidata)
        raisons[v["raison"] or "gardée"] += 1
        if not v["garde"]:
            continue
        nb_faits[len(v["faits"])] += 1
        for _, r, _ in v["faits"]:
            relations[r] += 1
        paires.append({"titre": titre, "paragraphe": para, "rang": rang, "entree": entree_des_faits(v["faits"], v["mention"]),
                       "sortie": v["phrase"], "faits": v["faits"], "mention": v["mention"], "originale": v["originale"]})
    return paires, raisons, relations, nb_faits


def construire(partage: str, processus: int, parts_max: int | None = None, graine: int = 0) -> dict:
    """Le jeu d'un partage : chaque part du jeu V2 jugée en parallèle, les paires gardées écrites dans `<partage>.jsonl.gz`, les
    statistiques dans `<partage>.stats.json`."""
    charger_gentiles()
    chemins = sorted((DOSSIER_V2 / partage).glob("faits-part*.jsonl.gz"))[:parts_max]
    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    sortie = DOSSIER_SORTIE / f"{partage}.jsonl.gz"
    t0 = time.time()
    raisons, relations, nb_faits = Counter(), Counter(), Counter()
    n = 0
    with gzip.open(str(sortie) + ".tmp", "wt", encoding="utf-8") as f, Pool(processus) as pool:
        for k, (paires, r, rel, nf) in enumerate(pool.imap(_traiter_part, [(c, partage, graine) for c in chemins])):
            for p in paires:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
            n += len(paires)
            raisons.update(r)
            relations.update(rel)
            nb_faits.update(nf)
            if k % 32 == 0:
                print(f"  {partage} part {k + 1}/{len(chemins)} · {n:,} paires · {time.time() - t0:.0f} s", flush=True)
    Path(str(sortie) + ".tmp").rename(sortie)
    lues = sum(raisons.values())
    stats = {"partage": partage, "parts": len(chemins), "phrases_lues": lues, "paires_gardees": n,
             "part_gardee": n / max(1, lues), "raisons": dict(raisons.most_common()),
             "faits_par_phrase": {str(k): v for k, v in sorted(nb_faits.items())},
             "faits_par_phrase_moyen": sum(k * v for k, v in nb_faits.items()) / max(1, n),
             "relations": dict(relations.most_common()), "duree_s": round(time.time() - t0, 1)}
    json.dump(stats, open(DOSSIER_SORTIE / f"{partage}.stats.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{partage} : {lues:,} phrases lues, {n:,} gardées ({n / max(1, lues):.1%}) en {time.time() - t0:.0f} s → {sortie}")
    return stats


def explorer(parts: int) -> None:
    """Les mots du reste qui font rejeter une phrase, en tout et par relation (les phrases qui n'échouent que par des mots hors de la
    liste) : la matière pour régler `MOTS_DE_RELATION`."""
    chemins = sorted((DOSSIER_V2 / "train").glob("faits-part*.jsonl.gz"))[:parts]
    gentiles = charger_gentiles()
    wikidata = SortesWikidata()
    tout, par_relation, raisons = Counter(), defaultdict(Counter), Counter()
    for c in chemins:
        for _, faits in phrases_d_une_part(c).items():
            v = juger_phrase(faits, gentiles, None, wikidata.sortes(faits[0].get("qid_sujet")))
            raisons[v["raison"] or "gardée"] += 1
            if v["raison"] != "mot hors de la liste":
                continue
            admis = mots_admis(set(v["relations"]))
            mots = {m.lower() for m in v["reste"] if m.lower() not in admis}
            tout.update(mots)
            for r in v["relations"]:
                par_relation[r].update(mots)
    print(raisons.most_common())
    print("en tout :", tout.most_common(150))
    for r, c in sorted(par_relation.items(), key=lambda x: -sum(x[1].values()))[:30]:
        print(f"{r} :", c.most_common(25))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--partage", choices=("train", "dev", "test", "eval-externes"), action="append")
    p.add_argument("--processus", type=int, default=40)
    p.add_argument("--parts-max", type=int, default=None)
    p.add_argument("--explorer", action="store_true")
    p.add_argument("--parts", type=int, default=8)
    args = p.parse_args(argv)
    if args.explorer:
        explorer(args.parts)
        return
    for partage in args.partage or ("dev", "test", "eval-externes", "train"):
        construire(partage, args.processus, args.parts_max)


if __name__ == "__main__":
    main()
