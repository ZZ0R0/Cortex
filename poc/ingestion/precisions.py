#!/usr/bin/env python3
"""Les liens `precise` / `generalise` : une passe sur la base, après la consolidation et avant le sommeil, qui relie un nom de personne
à un nom plus long qui le contient (PLAN-INTELLECT §8.8 étape 2, §7.4 « Les liens precise / generalise »).

    .venv/bin/python poc/ingestion/precisions.py --base poc/data/takalaya/2wiki-contextes.rkyv --paires /tmp/paires.jsonl
    .venv/bin/python poc/ingestion/precisions.py --base poc/data/takalaya/2wiki-contextes.precisions.rkyv --chaines

À quoi ça sert : une même personne existe souvent dans la base sous deux nœuds, un nom court et un nom long qui le contient. L'article du
3e prince de Wagram écrit son père `napoléon alexandre berthier` ; la biographie du père est écrite sous le titre de son article,
`napoléon alexandre berthier 2nd prince of wagram`. La question « Qui est le grand-père paternel du 3e prince de Wagram ? » demande deux
faits « père » à la suite : le premier mène au nœud court, qui n'a pas de père ; le second est sur le nœud long. La chaîne est coupée.
Le lecteur n'a pas su dire que les deux noms sont le même homme ; la base garde alors les deux nœuds et les relie :
`napoléon alexandre berthier →precise→ napoléon alexandre berthier 2nd prince of wagram` et le lien inverse `→generalise→`. Passer de
l'un à l'autre est un pas ordinaire pour le marcheur (un lien de profil, qu'il voit dans les sorties du nœud).

Ce qu'elle fait :
1. elle prend les **noms** de la base : les notions (pas les composés ni les dates), écrites en minuscules (les titres de documents ont
   leur casse), sans parenthèse (les clés d'articles de l'étape 1 et leurs formes courtes partagées ne sont pas touchées), qui ont au
   moins un lien, et qui ne sont pas un mot du vocabulaire (une tête d'événement : « parent », « direct ») ;
2. chaque nom est écrit en **mots de graphie** (`mots_de_graphie`) : minuscules, sans accents, l'apostrophe retirée, la ponctuation
   changée en espace, « of » retiré — « Catherine de' Medici » et « catherine de medici » donnent tous deux (catherine, de, medici) ;
   « eleanor of castile » et « eleanor castile » donnent (eleanor, castile) ;
3. elle cherche, pour chaque nom long L, les noms courts N qu'il contient, par six règles (`REGLES`), chacune mesurable seule :
   - **graphie** : N et L ont les mêmes mots de graphie (« david nevins jr. » / « david nevins jr », « catherine de medici » / « catherine
     de' medici ») ;
   - **titres** : mêmes mots une fois les titres retirés, les titres de l'un dans ceux de l'autre, mêmes rangs (« walter iv brienne » /
     « count walter iv brienne », « king adolf frederick sweden » / « adolf frederick king of sweden ») ;
   - **debut** : les mots de N commencent ceux de L, et la suite est un titre de personne (`suite_permise` : « 2nd prince of wagram »,
     « earl of carrick », « of groby ») — « napoléon alexandre berthier » ⊂ « … 2nd prince of wagram » ; N peut être écrit avec ses titres
     de tête (« king abdullah i » ⊂ « abdullah i of jordan », par son cœur `coeur`) ;
   - **fin** : les mots de N finissent ceux de L et le mot qui précède N est un titre ou un métier (« supreme leader kim jong un »,
     « texas governor dan moody ») ; **milieu** : les deux à la fois (« sir henry vane tempest 2nd baronet », « king rana bahadur shah
     nepal ») ;
   - **intercale** : N a deux ou trois mots, L au plus quatre, mêmes premier et dernier mots, et L n'ajoute que des initiales (« william
     wellman » / « william a. wellman ») ;
4. **les limites**, chacune testée (`tests/test_precisions.py`) ou lue sur des paires tirées au hasard :
   - N a au moins deux mots porteurs (`nom_assez_long` : ni titre, ni particule, ni rang) : « björk » seul n'est jamais relié, ni
     « clovis ii » ;
   - deux rangs différents ne sont jamais reliés (2nd / 3rd, II / III, Jr / Sr : `RANG`, le même motif que `marcheur.RANG_DE_NOM`) ; une
     marque de génération (jr, sr, younger…) ou un numéral de règne juste après N n'est jamais une précision : « john smith jr » est le
     fils de « john smith », « louis philippe i » n'est pas « louis philippe » ; un ordinal juste après N l'est s'il est suivi d'un titre
     (« 2nd prince », « 4th earl ») ; un N dont les noms longs portent des rangs différents (« henry nevill » → 6th et 9th baron) n'est
     relié à aucun ;
   - si N est contenu dans plus de `CIBLES_MAX` noms longs, N n'est relié à aucun (nom trop commun) ;
   - pas de chaîne court → long → autre court : un nom long ne garde que des noms courts emboîtés les uns dans les autres (`emboites`) ;
   - sauf pour la graphie : l'un des deux noms porte un fait de personne (`est_une_personne`) ; N n'est ni un lieu, ni une description
     (« television series »), ni un carrefour (trois années de naissance), ni un territoire (« saxe wittenberg ») ; pour debut, fin,
     milieu, intercale, N n'est pas un prénom suivi d'un territoire (`nom_dynastique` : « isabella france ») ; les années de naissance et
     de mort ne se contredisent pas (`dates_compatibles`) ; pour debut, un N qui a ses propres dates n'est relié qu'à un L qui en partage
     une (`biographie_confirmee`) ;
5. elle écrit `N →precise→ L` et `L →generalise→ N` (compte 1). Rien n'est retiré ni fusionné.

Les drapeaux, pour la mesure témoin dans le même état de l'arbre : `CORTEX_SANS_PRECISIONS=1` (rien n'est écrit) ;
`CORTEX_PRECISIONS=graphie,debut` (les règles actives ; par défaut `REGLES_PAR_DEFAUT`).

La mesure (`--chaines`) : `VerificateurDeChaine` suit, pour chaque question du jeu sachable, les faits de preuve bond par bond depuis
l'entité de départ, de nœud atteint en nœud atteint, en autorisant entre deux bonds un saut par `alias`, ou par `precise` / `generalise`.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from cortex.transition_v3 import premieres_sources  # noqa: E402
from ingestion.entites import PROFESSIONS  # noqa: E402
from ingestion.identite import GENERATIONS, TITRES_APPOSES, TITRES_CIVILS, TITRES_DEVANT  # noqa: E402

ROLE_PRECISE = "precise"
ROLE_GENERALISE = "generalise"
REGLES = ("graphie", "titres", "debut", "fin", "milieu", "intercale")
REGLES_PAR_DEFAUT = REGLES
CIBLES_MAX = 3   # un nom court contenu dans plus de noms longs n'est relié à aucun (mesuré : 1 → 53 coupures couvertes, 2 → 57, 3 → 59, 4 et 8 → 59)
# Le rang d'un nom : un ordinal (« 2nd »), un numéral romain (« iii »), une marque de génération (« jr ») — le même motif que
# `intellect.marcheur.RANG_DE_NOM` (vérifié par un test), plus « sr. » / « jr. » après la ponctuation retirée
RANG = re.compile(r"^(?:\d+(?:st|nd|rd|th)|[ivx]+|jr|sr)$")
ORDINAL = re.compile(r"^\d+(?:st|nd|rd|th)$")
NUMERAL_ROMAIN = re.compile(r"^[ivx]+$")
GENERATIONS_GRAPHIE = frozenset(m.rstrip(".") for m in GENERATIONS)
# les titres de personne, écrits en mots de graphie : ce qu'un nom de personne porte devant ou derrière lui sans changer de qui il parle
TITRES = frozenset(m.rstrip(".") for m in TITRES_DEVANT | TITRES_APPOSES | TITRES_CIVILS) | {
    "baronet", "duc", "duchesse", "comte", "comtesse", "marquis", "lord", "dame", "sheikh", "sheikha", "sardar", "highness", "majesty",
    "landgravine", "burgrave", "despot", "voivode", "ban", "prince", "princess", "infanta", "infante", "begum", "nawab", "mirza", "bey",
    "pasha", "agha", "rajah", "maharajah", "chieftain", "chief", "lady"} - GENERATIONS_GRAPHIE
# les métiers et fonctions qui peuvent précéder un nom de personne (« quebec film director », « supreme leader », « country music artist »)
# (les adjectifs de nationalité de `PROFESSIONS` n'en sont pas : « american documentary film », « new zealand actress » — un adjectif seul
# devant un nom en fait une sorte de chose, pas une personne nommée)
NATIONALITES = frozenset({
    "american", "british", "french", "german", "italian", "spanish", "russian", "soviet", "indian", "canadian", "australian", "japanese",
    "chinese", "mexican", "brazilian", "argentine", "dutch", "swedish", "danish", "norwegian", "finnish", "polish", "hungarian", "austrian",
    "swiss", "belgian", "portuguese", "greek", "turkish", "irish", "scottish", "english", "welsh", "korean", "iranian", "israeli", "egyptian",
    "nigerian", "filipino", "pakistani", "bangladeshi", "indonesian", "vietnamese", "thai", "malaysian", "czech", "romanian", "bulgarian",
    "serbian", "croatian", "ukrainian", "yugoslav", "czechoslovak", "cuban", "chilean", "colombian", "peruvian", "venezuelan", "u.s.", "us",
    "uk", "superstar", "legend", "icon", "veteran"})
METIERS = (frozenset(PROFESSIONS) - NATIONALITES) | {
    "leader", "artist", "founder", "cofounder", "co founder", "minister", "premier", "chairman", "chairwoman", "secretary", "mayor",
    "actor", "actress", "presenter", "host", "broadcaster", "commentator", "designer", "illustrator", "cartoonist", "publisher",
    "lyricist", "vocalist", "bassist", "saxophonist", "trumpeter", "cellist", "organist", "frontman", "frontwoman", "drummer",
    "producer", "screenwriter", "novelist", "playwright", "author", "poet", "journalist", "general", "marshal", "admiral", "captain",
    "councillor", "councilor", "mp", "deputy", "speaker", "justice", "chancellor", "vice", "regent", "ruler", "monarch", "player",
    "striker", "midfielder", "defender", "goalkeeper", "pitcher", "quarterback", "jockey", "cyclist", "swimmer", "skier", "runner",
    "sprinter", "tennis", "golfer", "archbishop", "bishop", "cardinal", "pope", "patriarch", "abbot", "abbess", "saint", "emperor",
    "sultan", "king", "queen", "tsar", "khan", "shah", "caliph", "emir", "pharaoh", "duke", "duchess", "count", "countess", "earl",
    "baron", "baroness", "viscount", "prince", "princess", "lord", "sir"}
# les particules : elles comptent comme des mots du nom mais ne le désignent pas
PARTICULES = frozenset({"of", "the", "de", "del", "della", "di", "da", "do", "dos", "das", "von", "van", "der", "den", "du", "des", "la", "le",
                        "y", "e", "al", "el", "bin", "bint", "ibn", "ben", "mac", "mc", "ap", "zu", "and", "in"})
# les rôles qui disent qu'une notion est une personne : un fait de naissance, de mort, de parenté, de mariage, de nationalité
# les rôles dont la cible est un lieu : ce qui peut suivre un nom de roi sans « of » (« king rana bahadur shah nepal »)
ROLES_DE_LIEU = ("nationalite", "pays", "lieu_naissance", "lieu_mort", "dans")
# (pas `nationalite` : l'ingestion en donne aussi aux universités et aux films — « federal university of roraima →nationalite→ brazil »)
ROLES_DE_PERSONNE = ("naissance", "mort", "lieu_naissance", "lieu_mort", "epoux", "enfant", "pere", "mere", "parent", "membre")
APOSTROPHES = re.compile(r"[’'`´]")
PONCTUATION = re.compile(r"[^\w\s]")
EXEMPLES_MAX = 30


# ── les drapeaux ──

def regles_actives() -> set[str]:
    """Les règles à appliquer, lues dans l'environnement.

    À quoi ça sert : le témoin (`CORTEX_SANS_PRECISIONS=1`) et la mesure de chaque règle seule, dans le même état de l'arbre.
    Exemple : sans variable → {"graphie", "debut", "fin", "intercale"} ; `CORTEX_PRECISIONS=graphie` → {"graphie"} ;
    `CORTEX_SANS_PRECISIONS=1` → set().
    Ce qu'elle fait : `CORTEX_SANS_PRECISIONS` non vide et différent de « 0 » coupe tout ; sinon `CORTEX_PRECISIONS` (des noms séparés
    par des virgules) restreint `REGLES` ; sinon `REGLES_PAR_DEFAUT`.
    """
    if os.environ.get("CORTEX_SANS_PRECISIONS", "") not in ("", "0"):
        return set()
    demande = os.environ.get("CORTEX_PRECISIONS", "")
    return {r for r in REGLES if r in demande.split(",")} if demande else set(REGLES_PAR_DEFAUT)


# ── les mots d'un nom ──

def mots_de_graphie(nom: str, garder_of: bool = False) -> tuple[str, ...]:
    """Les mots d'un nom, débarrassés de ce qui n'en change pas la lecture : casse, accents, apostrophes, ponctuation, « of ».

    À quoi ça sert : deux graphies d'une même personne (« catherine de' medici », « catherine de medici » ; « leopoldo torres ríos »,
    « leopoldo torres rios » ; « eleanor of castile », « eleanor castile ») doivent donner la même suite de mots, pour que l'index les
    trouve l'une par l'autre.
    Exemple : « Catherine de' Medici » → ("catherine", "de", "medici") ; « gloc-9 » → ("gloc", "9") ; « nuh i. » → ("nuh", "i") ;
    « robert sidney 4th earl of leicester » → ("robert", "sidney", "4th", "earl", "leicester").
    Ce qu'elle fait : NFKD puis retrait des diacritiques, minuscules, apostrophes retirées, toute autre ponctuation changée en espace,
    découpe, « of » retiré.
    """
    texte = unicodedata.normalize("NFKD", nom or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    texte = PONCTUATION.sub(" ", APOSTROPHES.sub("", texte))
    return tuple(m for m in texte.split() if garder_of or m != "of")


def est_un_rang(mot: str) -> bool:
    """« 2nd », « iii », « jr » → vrai ; « ivan », « 9 » → faux. Exemple : `est_un_rang("4th")` → vrai."""
    return bool(RANG.match(mot))


def mots_porteurs(mots: tuple[str, ...]) -> list[str]:
    """Les mots qui désignent la personne : ni titre, ni particule, ni rang.
    Exemple : ("king", "abdullah", "i") → ["abdullah"] ; ("louis", "x") → ["louis"] ; ("napoleon", "alexandre", "berthier") → les trois."""
    return [m for m in mots if m not in TITRES and m not in PARTICULES and not est_un_rang(m)]


def rangs(mots: tuple[str, ...]) -> set[str]:
    """Les rangs d'un nom : ("william", "douglas", "6th", "earl", "morton") → {"6th"} ; ("david", "nevins", "jr") → {"jr"}."""
    return {m for m in mots if est_un_rang(m)}


def rangs_compatibles(court: tuple[str, ...], long: tuple[str, ...]) -> bool:
    """Deux noms peuvent-ils être la même personne au vu de leurs rangs ?

    À quoi ça sert : « arthur gore 1st earl of arran » et « arthur gore 2nd earl of arran » sont le père et le fils ; « john smith jr » et
    « john smith sr » aussi. Un rang différent ne se relie jamais.
    Exemple : (napoleon alexandre berthier, … 2nd prince wagram) → vrai (le court n'a pas de rang) ; (louis x, louis xi france) → faux ;
    (henry viii, henry viii england) → vrai.
    Ce qu'elle fait : vrai si l'un des deux n'a aucun rang, ou si les rangs du court sont tous dans le long et que le long n'en a pas
    d'autre du même genre (un ordinal de plus pour un court qui a déjà un ordinal, par exemple).
    """
    rc, rl = rangs(court), rangs(long)
    if not rc or not rl:
        return True
    return rc == rl


def suite_permise(suite: tuple[str, ...], of_dans_suite: frozenset[int] = frozenset(), lieux: set | frozenset = frozenset()) -> bool:
    """Ce qu'un nom long ajoute après le nom court est-il le titre d'une personne, et pas un autre nom ?

    À quoi ça sert : « napoléon alexandre berthier » + « 2nd prince of wagram » est le même homme sous son titre ; « john grey » + « of
    groby » aussi ; mais « edward james » + « olmos » est un autre homme (lu sur 40 paires tirées au hasard : « edward james » / « edward
    james olmos », « luis miguel » / « luis miguel hernández », « charles ray » / « charles ray doris may » — une suite qui est un nom de
    famille fait presque toujours une autre personne), et « king carl xvi gustaf » + « queen silvia » en est une autre (un titre suivi d'un
    prénom) ; « john smith » + « jr » est son fils ; « louis philippe » + « i » est un roi qui n'est pas « louis philippe » duc ;
    « fright night » + « part 2 » est un autre film.
    Exemple : ("2nd", "prince", "wagram") → vrai (un ordinal de pairie : ce qui suit le titre est libre) ; ("earl", "carrick") avec un
    « of » devant « carrick » (`of_dans_suite` = {1}) → vrai ; ("mp",) → vrai ; ("queen", "silvia") → faux ; ("queen", "portugal") avec
    `portugal` dans `lieux` → vrai ; ("groby",) avec `of_dans_suite` = {0} → vrai ; ("olmos",) → faux ; ("jr",) → faux ; ("i",) → faux ;
    ("2nd",) → faux ; ("part", "2") → faux ; ("hall",) → faux.
    Ce qu'elle fait : jamais si la suite commence par une marque de génération ou un numéral de règne, ni si elle contient un nombre ou un
    mot d'œuvre (`MOTS_D_OEUVRE`) ; vrai si elle commence après un « of » du nom écrit ; sinon elle doit commencer par un ordinal suivi
    d'un titre (vrai), ou par un ou plusieurs titres (`TITRES`, pas les particules) suivis de rien, d'un « of », ou d'un lieu de `lieux`.
    """
    if not suite:
        return False
    premier = suite[0]
    if premier in GENERATIONS_GRAPHIE or NUMERAL_ROMAIN.match(premier):
        return False
    if any(m.isdigit() for m in suite) or any(m in MOTS_D_OEUVRE for m in suite):
        return False
    if 0 in of_dans_suite:
        return True
    if ORDINAL.match(premier):
        return len(suite) >= 2 and suite[1] in TITRES and suite[1] not in PARTICULES
    j = 0
    while j < len(suite) and suite[j] in TITRES and suite[j] not in PARTICULES:
        j += 1
    if j == 0:
        return False
    reste = suite[j:]
    return not reste or j in of_dans_suite or reste in lieux


def mots_et_of(nom: str) -> tuple[tuple[str, ...], frozenset[int]]:
    """Les mots de graphie d'un nom, et les rangs des mots qu'un « of » précédait dans le nom écrit.
    Exemple : « john grey of groby » → (("john", "grey", "groby"), {2}) ; « louis charles duke of schleswig holstein » →
    (("louis", "charles", "duke", "schleswig", "holstein"), {3})."""
    complets = mots_de_graphie(nom, garder_of=True)
    mots: list[str] = []
    apres: set[int] = set()
    for m in complets:
        if m == "of":
            apres.add(len(mots))
        else:
            mots.append(m)
    return tuple(mots), frozenset(apres)


# les mots qui, ajoutés à un nom, en font une autre chose (une œuvre, un lieu, une liste) : « william holden filmography »,
# « john smith house », « elvis presley songs »
MOTS_D_OEUVRE = frozenset({"filmography", "discography", "bibliography", "house", "hall", "building", "street", "road", "avenue", "bridge",
                           "park", "school", "college", "university", "museum", "stadium", "airport", "station", "award", "awards", "prize",
                           "medal", "trophy", "cup", "song", "songs", "album", "film", "movie", "show", "series", "band", "orchestra",
                           "trio", "quartet", "company", "foundation", "institute", "center", "centre", "library", "memorial", "monument",
                           "statue", "high", "elementary", "county", "township", "city", "village", "river", "lake", "mountain", "island",
                           "part", "chapter", "volume", "vol", "episode", "season", "tour", "live", "collection", "anthology", "family",
                           "dynasty", "affair", "case", "trial", "story", "saga", "years", "era", "day", "law", "act", "theorem", "effect",
                           "syndrome", "disease", "method", "theory", "rule", "group", "club", "team", "fc", "party", "cabinet",
                           "administration", "government", "ministry", "plan", "doctrine", "line", "prison", "hospital", "church",
                           "cathedral", "chapel", "castle", "palace", "estate", "farm", "mill", "mine", "works", "studio", "studios",
                           "records", "productions", "pictures", "press", "books", "magazine", "journal", "newspaper", "times", "post",
                           "news", "radio", "tv", "television", "network", "channel", "experience", "project", "ensemble", "singers",
                           "brothers", "sisters", "and", "&"})


def nom_assez_long(mots: tuple[str, ...]) -> bool:
    """Un nom court peut-il être relié ? Deux mots porteurs au moins (ni titre, ni particule, ni rang).

    À quoi ça sert : un prénom et un rang désignent trop de personnes. Lu sur 100 paires tirées au hasard avec la règle « un porteur et un
    rang » : « albert i » → « albert i duke of brunswick lüneburg », « charles i » → « king charles i », « john vi » → « john vi count of
    harcourt », « geoffrey ii » → « … viscount châteaudun » — un seul nom long dans la base, donc ni la limite des cibles ni celle des rangs
    ne l'arrêtent, et le court parle d'un autre.
    Exemple : (napoleon, alexandre, berthier) → vrai ; (kim, jong, un) → vrai ; (clovis, ii) → faux ; (bjork,) → faux ; (duke, konrad)
    → faux.
    """
    return len(mots) >= 2 and len(mots_porteurs(mots)) >= 2


def coeur(mots: tuple[str, ...]) -> tuple[str, ...]:
    """Le nom sans ses titres de tête : (king, abdullah, i) → (abdullah, i) ; (sir, henry, vane, tempest) → (henry, vane, tempest) ;
    un nom sans titre de tête est rendu tel quel."""
    i = 0
    while i < len(mots) - 1 and mots[i] in TITRES and mots[i] not in PARTICULES:
        i += 1
    return mots[i:]


def titres_de(mots: tuple[str, ...]) -> frozenset[str]:
    """Les titres d'un nom : (count, walter, iv, brienne) → {count} ; (adolf, frederick, king, sweden) → {king}."""
    return frozenset(m for m in mots if m in TITRES and m not in PARTICULES)


def sans_titres(mots: tuple[str, ...]) -> tuple[str, ...]:
    """Le nom sans aucun titre, dans l'ordre : (count, walter, iv, brienne) et (walter, iv, count, brienne) → (walter, iv, brienne) ;
    (king, adolf, frederick, sweden) et (adolf, frederick, king, sweden) → (adolf, frederick, sweden)."""
    return tuple(m for m in mots if m not in TITRES or m in PARTICULES)


def rangs_en_plus_permis(long: tuple[str, ...], i: int, k: int) -> bool:
    """Les rangs que le nom long a hors de la tranche [i, k) sont-ils des ordinaux de pairie dans la suite (« 2nd prince », « 4th earl ») ?
    Exemple : ((henry, vane, tempest, 2nd, baronet), 0, 3) → vrai ; ((louis, x, france), 0, 1) → faux (« x » hors de la tranche, pas un
    ordinal) ; ((john, smith, jr), 0, 2) → faux."""
    for p, m in enumerate(long):
        if i <= p < k or not est_un_rang(m):
            continue
        if p < k or not ORDINAL.match(m) or p + 1 >= len(long) or long[p + 1] not in TITRES:
            return False
    return True


def ajout_intercale_permis(ajoutes: list[str]) -> bool:
    """Ce que le nom long glisse entre le prénom et le nom du court est-il une initiale ?

    À quoi ça sert : « william a. wellman » est « william wellman » ; un deuxième prénom entier ne suffit pas (« mary henrietta williams »
    n'est pas la « mary williams » née en 1967 : lu sur 40 paires tirées au hasard).
    Exemple : ["a"] (« william a. wellman ») → vrai ; ["sayre"] → faux ; ["6th", "earl"] → faux ; ["i"] → faux (un numéral de règne).
    """
    return bool(ajoutes) and all(len(m) == 1 and m.isalpha() and not est_un_rang(m) for m in ajoutes)


def sous_suite(court: tuple[str, ...], long: tuple[str, ...]) -> list[str] | None:
    """Les mots de `long` absents de `court` si `court` est une sous-suite de `long` (dans l'ordre), sinon None.
    Exemple : ((william, wellman), (william, a, wellman)) → ["a"] ; ((william, bell), (bell, william)) → None."""
    i = 0
    ajoutes: list[str] = []
    for m in long:
        if i < len(court) and m == court[i]:
            i += 1
        else:
            ajoutes.append(m)
    return ajoutes if i == len(court) else None


def contient_au_milieu(court: tuple[str, ...], long: tuple[str, ...]) -> bool:
    """`court` est-il une suite contiguë de `long` ? Exemple : ((kim, jong, un), (supreme, leader, kim, jong, un)) → vrai."""
    n = len(court)
    return any(long[i:i + n] == court for i in range(len(long) - n + 1))


# ── la passe ──

class Precisions:
    """La passe des liens `precise` / `generalise` sur une base takalaya vivante.

    À quoi ça sert : porter l'index des noms, les règles actives, les compteurs et les exemples du rapport.
    Exemple : `Precisions(base).appliquer()` → {"paires": 4210, "par_regle": {"debut": 2011, …}, "exemples": {…}} et les liens écrits.
    """

    def __init__(self, base, regles: set[str] | None = None, cibles_max: int = CIBLES_MAX) -> None:
        self.base = base
        self.regles = regles_actives() if regles is None else regles
        self.cibles_max = cibles_max
        self.roles_personne = {r for r in (base.vocabulary_id(n) for n in ROLES_DE_PERSONNE) if r is not None}
        self.role_alias = base.vocabulary_id("alias")
        self.compteurs: Counter = Counter()
        self.exemples: dict[str, list[list[str]]] = defaultdict(list)
        self.lieux: set[tuple[str, ...]] = set()       # les mots de graphie des cibles de `ROLES_DE_LIEU`
        self.roles_dates = {n: r for n, r in ((n, base.vocabulary_id(n)) for n in ("naissance", "mort")) if r is not None}
        self.cache_annees: dict[int, dict[str, set[int]]] = {}
        self.mots_de_territoire: set[str] = set()       # le premier mot après un « of » (« france », « navarre », « brabant »)
        self.territoires: set[tuple[str, ...]] = set()   # ce qui suit un « of » dans un nom (« saxe wittenberg », « brabant lothier »)
        self.ids_lieux: set[int] = set()            # les notions cibles de `ROLES_DE_LIEU` (« los angeles », « new zealand »)
        self.ids_descriptions: set[int] = set()     # les notions cibles de `identite` depuis 3 notions ou plus (« television series »)
        self.descriptions_comptees: Counter = Counter()
        self.role_identite = base.vocabulary_id("identite")
        self.roles_lieu = {r for r in (base.vocabulary_id(n) for n in ROLES_DE_LIEU) if r is not None}
        self.apres_of: dict[int, frozenset[int]] = {}   # par nom : les rangs des mots qu'un « of » précédait (`mots_et_of`)

    # ── la lecture ──
    def noms(self) -> dict[int, tuple[str, ...]]:
        """Les noms de la base que la passe peut relier, avec leurs mots de graphie.

        Exemple : {9151: ("napoleon", "alexandre", "berthier"), 9122: ("napoleon", "alexandre", "berthier", "2nd", "prince", "wagram"), …} ;
        ni `parent` (une tête d'événement), ni « Space Marines (film) » (un titre de document), ni « fame » (forme courte partagée, liens
        d'homonymes), ni un mot seul.
        Ce qu'elle fait : un passage sur tous les ids ; garde les notions non composées, au nom en minuscules sans parenthèse ni chiffre de
        date, d'au moins deux mots de graphie, qui ont au moins un lien de compte non nul, qui ne sont la tête d'aucun événement, et qui n'ont
        aucun lien `alias` ni `precise` vers une clé d'homonyme (`couverture.est_lien_d_homonyme`).
        """
        from mesures.couverture import est_lien_d_homonyme
        base = self.base
        # la forme courte partagée est reliée à chaque clé par `alias` (bases d'avant le 26 octobre au soir) ou par `precise`
        # (`vers_takalaya.operations_a_la_cle`) : dans les deux cas, ce n'est pas un nom de personne à relier
        roles_homonymes = {r for r in (self.role_alias, base.vocabulary_id(ROLE_PRECISE)) if r is not None}
        tetes = set()
        out: dict[int, tuple[str, ...]] = {}
        candidats: list[tuple[int, str]] = []
        for ident in range(base.allocated()):
            if base.is_compound(ident):
                h = base.head(ident)
                if h is not None:
                    tetes.add(h)
                continue
            nom = base.name(ident)
            if not nom or "(" in nom or nom != nom.lower() or not (" " in nom.strip() or "-" in nom):
                continue
            candidats.append((ident, nom))
        for ident, nom in candidats:
            if ident in tetes:
                continue
            liens = base.links_typed(ident)
            if not any(n > 0 for _, _, n in liens):
                continue
            for r, c, n in liens:
                if r in self.roles_lieu and n > 0 and not base.is_compound(c):
                    self.lieux.add(mots_de_graphie(base.name(c) or ""))
                    self.ids_lieux.add(c)
                elif r == self.role_identite and n > 0 and not base.is_compound(c):
                    self.descriptions_comptees[c] += 1
            if any(r in roles_homonymes and est_lien_d_homonyme(nom, base.name(c)) for r, c, _ in liens):
                self.compteurs["exclus_homonymes"] += 1
                continue
            mots, apres_of = mots_et_of(nom)
            for x in apres_of:
                if x < len(mots):
                    self.mots_de_territoire.add(mots[x])
                # « eleanor of aragon queen of portugal » → (aragon), (portugal) : ce qui suit un « of », jusqu'au titre suivant
                y = x
                while y < len(mots) and not (mots[y] in TITRES and mots[y] not in PARTICULES):
                    y += 1
                if y - x >= 2:
                    self.territoires.add(mots[x:y])
            if len(mots) >= 2:
                out[ident] = mots
                self.apres_of[ident] = apres_of
        # une description est dite de plusieurs choses (« television series » : 3 notions ou plus) ; une personne peut être la cible
        # d'un `identite` lu de travers (« … is the son of adolf frederick king of sweden »), rarement de trois
        self.ids_descriptions = {c for c, n in self.descriptions_comptees.items() if n >= 3}
        return out

    def est_une_personne(self, ident: int) -> bool:
        """La notion porte-t-elle un fait de personne (naissance, mort, parenté, mariage, nationalité, fratrie) ?
        Exemple : `napoléon alexandre berthier` (`pere` dans un `parent`) → vrai ; `fright night` → faux."""
        return any(r in self.roles_personne and n > 0 for r, _, n in self.base.links_typed(ident))

    def annees(self, ident: int) -> dict[str, set[int]]:
        """Les années de naissance et de mort que la base écrit pour une notion (liens `naissance`, `mort` de compte non nul).
        Exemple : `barbara of brandenburg` → {"naissance": {1464}, "mort": {1515}} ; une notion sans date → {"naissance": set(), "mort": set()}."""
        if ident in self.cache_annees:
            return self.cache_annees[ident]
        from ingestion.consolidation import valeur_de_date
        out: dict[str, set[int]] = {"naissance": set(), "mort": set()}
        self.cache_annees[ident] = out
        for nom, role in self.roles_dates.items():
            for c, n in self.base.links(ident, role):
                d = valeur_de_date(self.base, c) if n > 0 else ""
                if d and d[:4] != "0000":
                    out[nom].add(int(d[:4]))
        return out

    def nom_dynastique(self, mots: tuple[str, ...]) -> bool:
        """Le nom est-il un prénom suivi d'un territoire (« isabella of france », « blanche navarre », « robert of flanders ») ?

        À quoi ça sert : chaque dynastie réemploie ses prénoms ; « isabella france » est la reine d'Angleterre dans un article et la reine de
        Navarre dans un autre. Lu sur 100 paires tirées au hasard : « isabella france » → « isabella of france queen of navarre » (la mention
        parlait de celle qui déposa Édouard II), « blanche navarre » → « … countess of champagne » (la mention parlait de la duchesse de
        Bretagne), « robert of flanders » → « robert count of flanders », « marie brabant » → « marie of brabant countess of savoy » : le
        nom court ne dit pas laquelle ; seul le paragraphe le dit (§8.8 étape 3).
        Exemple : (isabella, france) → vrai si « france » suit un « of » dans un nom de la base ; (napoleon, alexandre, berthier) → faux ;
        (edmund, butler) → faux.
        Ce qu'elle fait : vrai si le nom a exactement deux mots porteurs et que le dernier est un mot de territoire (`mots_de_territoire` :
        un mot qu'un « of » précède dans un nom de la base).
        """
        porteurs = mots_porteurs(mots)
        return len(porteurs) == 2 and porteurs[-1] in self.mots_de_territoire

    def carrefour(self, ident: int) -> bool:
        """La notion porte-t-elle les dates de plusieurs personnes (trois années de naissance différentes, ou plus) ?
        À quoi ça sert : la lecture écrit des dates de naissance sur des lieux et des mots communs (« los angeles » : trois naissances, deux
        morts ; « national assembly ») ; un tel nœud n'est pas une personne et ne se relie pas. Exemple : `los angeles` → vrai ;
        `william a. wellman` (1896, 1975) → faux ; `kim jong un` (né en 1983, trois années de mort : celles de son père et de son
        grand-père, lues sur lui) → faux — les morts ne comptent pas, la lecture y confond trop souvent le sujet et son père."""
        a = self.annees(ident)
        return len(a["naissance"]) >= 3

    def dates_compatibles(self, a: int, b: int) -> bool:
        """Deux noms peuvent-ils être la même personne au vu de leurs dates ? Faux si tous deux ont une année de naissance (ou de mort) et
        qu'aucune n'est commune.
        À quoi ça sert : « barbara of brandenburg » (1464–1515) n'est pas « barbara of brandenburg duchess of brieg » (1527–1595) : lu sur
        100 paires tirées au hasard. Exemple : (1464, 1527) → faux ; (1464, aucune) → vrai."""
        da, db = self.annees(a), self.annees(b)
        return all(not (da[r] and db[r]) or bool(da[r] & db[r]) for r in da)

    def biographie_confirmee(self, court: int, long: int) -> bool:
        """Un nom court qui a sa propre biographie (une année de naissance ou de mort) n'est relié qu'à un long qui partage une de ces années.

        À quoi ça sert : le court d'une coupure est une mention (le père nommé dans l'article du fils, sans dates) ; un court qui a des dates
        est souvent le sujet d'un autre article. Lu sur 100 paires tirées au hasard : « adam duncan » (1904–1965) → « adam duncan 1st viscount
        duncan », « william parr » (1434–1483) → « william parr 1st marquess of northampton », « bhupinder singh » (né en 1970, joueur) →
        « bhupinder singh of patiala », « michael anderson » (1920–2018, réalisateur) → « michael j. anderson » : le long n'a pas de dates, la
        règle des dates incompatibles (`dates_compatibles`) ne les voit pas.
        Exemple : (adam duncan 1904–1965, adam duncan 1st viscount duncan sans date) → faux ; (john tuchet †1490, john tuchet 6th baron audley
        †1490) → vrai ; (napoléon alexandre berthier sans date, …) → vrai.
        """
        dc = self.annees(court)
        if not dc["naissance"] and not dc["mort"]:
            return True
        dl = self.annees(long)
        return bool(dc["naissance"] & dl["naissance"]) or bool(dc["mort"] & dl["mort"])

    # ── les paires ──
    def paires(self) -> list[tuple[int, int, str]]:
        """Les paires (court, long, règle) à relier, toutes limites appliquées.

        Exemple : [(id de « napoléon alexandre berthier », id de « napoléon alexandre berthier 2nd prince of wagram », "debut"),
        (id de « catherine de medici », id de « catherine de' medici », "graphie"), (id de « walter iv brienne », id de « count walter iv
        brienne », "titres"), …].
        Ce qu'elle fait : trois index des noms — par mots de graphie, par cœur (les mots sans les titres de tête : « king abdullah i » →
        (abdullah, i)) et par mots sans aucun titre ; pour chaque nom long, les morceaux contigus que les règles « debut », « fin », « milieu »
        y trouvent (`courts_de`) et les noms courts qui ont ce morceau pour mots ou pour cœur ; la règle « intercale » ; puis les groupes de
        même graphie (« graphie ») et de mêmes mots sans titres (« titres ») ; enfin les limites : un fait de personne sur l'un des deux noms
        (sauf graphie), le nombre de cibles par nom court (`CIBLES_MAX`), les rangs différents parmi les cibles d'un même court, les
        courts emboîtés par long (`emboites`).
        """
        noms = self.noms()
        self.compteurs["noms"] = len(noms)
        par_mots: dict[tuple[str, ...], list[int]] = defaultdict(list)
        par_coeur: dict[tuple[str, ...], list[int]] = defaultdict(list)
        par_sans_titres: dict[tuple[str, ...], list[int]] = defaultdict(list)
        for ident, mots in noms.items():
            par_mots[mots].append(ident)
            c = coeur(mots)
            if c != mots and nom_assez_long(c):
                par_coeur[c].append(ident)
            par_sans_titres[sans_titres(mots)].append(ident)
        personne: dict[int, bool] = {}

        def est_personne(i: int) -> bool:
            if i not in personne:
                personne[i] = self.est_une_personne(i)
            return personne[i]

        par_bords: dict[tuple[str, str], list[tuple[str, ...]]] = defaultdict(list)
        if "intercale" in self.regles:
            for mots in par_mots:
                if 2 <= len(mots) <= 3:
                    par_bords[(mots[0], mots[-1])].append(mots)
        trouvees: dict[tuple[int, int], str] = {}

        def proposer(court_id: int, long_id: int, regle: str) -> None:
            if court_id == long_id or (court_id, long_id) in trouvees or (long_id, court_id) in trouvees:
                return
            if regle != "graphie" and not (est_personne(court_id) or est_personne(long_id)):
                self.compteurs["refus_pas_une_personne"] += 1
                return
            if regle != "graphie" and (court_id in self.ids_lieux or court_id in self.ids_descriptions or self.carrefour(court_id)
                                       or self.carrefour(long_id)):
                self.compteurs["refus_lieu_description_ou_carrefour"] += 1
                return
            if regle != "graphie" and not self.dates_compatibles(court_id, long_id):
                self.compteurs["refus_dates_incompatibles"] += 1
                return
            if regle == "debut" and not self.biographie_confirmee(court_id, long_id):
                self.compteurs["refus_biographie_du_court"] += 1
                return
            if regle != "graphie" and noms[court_id] in self.territoires:
                self.compteurs["refus_territoire"] += 1
                return
            if regle not in ("graphie", "titres") and self.nom_dynastique(noms[court_id]):
                self.compteurs["refus_nom_dynastique"] += 1
                return
            trouvees[(court_id, long_id)] = regle

        if "graphie" in self.regles:
            for mots, ids in par_mots.items():
                if len(ids) >= 2 and mots_porteurs(mots):
                    ordre = sorted(ids, key=lambda i: (len(self.base.name(i) or ""), i))
                    for a in range(len(ordre)):
                        for b in range(a + 1, len(ordre)):
                            proposer(ordre[a], ordre[b], "graphie")
        if "titres" in self.regles:
            for cle, ids in par_sans_titres.items():
                if len(ids) < 2 or not nom_assez_long(cle):
                    continue
                for a in ids:
                    for b in ids:
                        ta, tb = titres_de(noms[a]), titres_de(noms[b])
                        if a != b and noms[a] != noms[b] and ta <= tb and (ta != tb or a < b) and rangs(noms[a]) == rangs(noms[b]):
                            proposer(a, b, "titres")
        for long_id, long in noms.items():
            for morceau, regle in self.courts_de(long, self.apres_of.get(long_id, frozenset()), par_mots, par_coeur, par_bords):
                for court_id in par_mots.get(morceau, ()):
                    proposer(court_id, long_id, regle)
                for court_id in (par_coeur.get(morceau, ()) if long[:len(morceau)] == morceau else ()):
                    # « king abdullah i » pour « abdullah i of jordan » : les titres de tête du court doivent être dans le long
                    if set(titres_de(noms[court_id])) <= set(long):
                        proposer(court_id, long_id, regle)
        # le nombre de cibles par nom court (la graphie ne compte pas : deux écritures d'un même nom)
        cibles: dict[int, set[int]] = defaultdict(set)
        for (c, l), regle in trouvees.items():
            if regle != "graphie":
                cibles[c].add(l)
        trop = {c for c, ls in cibles.items() if len(ls) > self.cibles_max}
        self.compteurs["noms_courts_trop_communs"] = len(trop)
        self.compteurs["paires_refusees_trop_communs"] = sum(len(cibles[c]) for c in trop)
        # deux noms longs de rangs différents pour un même court (« henry nevill » → « … 6th baron bergavenny » et « … 9th baron
        # bergavenny ») : le court ne dit pas lequel, et le relier aux deux relierait deux rangs par lui
        conflits = {c for c, ls in cibles.items() if c not in trop
                    and len({frozenset(rangs(noms[l]) - rangs(noms[c])) for l in ls} - {frozenset()}) >= 2}
        self.compteurs["noms_courts_a_rangs_differents"] = len(conflits)
        self.compteurs["paires_refusees_rangs_differents"] = sum(len(cibles[c]) for c in conflits)
        exclus = trop | conflits
        gardees = {k: r for k, r in trouvees.items() if r == "graphie" or k[0] not in exclus}
        gardees = self.emboites(gardees, noms)
        return sorted((c, l, r) for (c, l), r in gardees.items())

    def courts_de(self, long: tuple[str, ...], apres_of: frozenset[int], par_mots: dict, par_coeur: dict,
                  par_bords: dict) -> list[tuple[tuple[str, ...], str]]:
        """Les morceaux du nom long (de i à k) qui sont le nom d'une autre notion et qu'une règle permet de relier, avec la règle.

        Exemple : pour (napoleon, alexandre, berthier, 2nd, prince, wagram) → [((napoleon, alexandre, berthier), "debut")] ; pour
        (supreme, leader, kim, jong, un) → [((kim, jong, un), "fin")] ; pour (sir, henry, vane, tempest, 2nd, baronet) → [((henry, vane,
        tempest), "milieu")] ; pour (king, rana, bahadur, shah, nepal) → [((rana, bahadur, shah), "milieu")] si `nepal` est un lieu de la
        base ; pour (william, a, wellman) → [((william, wellman), "intercale")].
        Ce qu'elle fait : pour chaque tranche stricte d'au moins deux mots qui est un nom ou un cœur de nom (`par_mots`, `par_coeur`) et
        assez longue (`nom_assez_long`) : ce qui la précède finit par un titre ou un métier, pas par une particule ni par « of » (« louis
        charles duke of schleswig holstein » : après « of », c'est le territoire) ; ce qui la suit est permis (`suite_permise`, ou un lieu de
        la base) ; les rangs que le long ajoute sont dans la suite, ordinal suivi d'un titre (`rangs_en_plus_permis`). La règle est
        « debut » (rien devant), « fin » (rien derrière) ou « milieu ».
        """
        out: list[tuple[tuple[str, ...], str]] = []
        n = len(long)
        for i in range(n - 1):
            if i > 0:
                precedent = long[i - 1]
                if i in apres_of or precedent in PARTICULES or not (precedent in TITRES or precedent in METIERS) or long[0] in ("the", "a", "an"):
                    continue   # « the return of dr. fu manchu » : un titre d'œuvre, pas une personne titrée
            for k in range(i + 2, n + 1):
                if i == 0 and k == n:
                    continue
                regle = "debut" if i == 0 else ("fin" if k == n else "milieu")
                if regle not in self.regles:
                    continue
                morceau = long[i:k]
                if (morceau not in par_mots and (i > 0 or morceau not in par_coeur)) or not nom_assez_long(morceau):
                    continue
                if i > 0 and morceau[0] in TITRES and morceau[0] not in PARTICULES:
                    continue   # « frederick louis hereditary grand duke of mecklenburg schwerin » : « grand duke mecklenburg schwerin » est le titre
                suite = long[k:]
                of_dans_suite = frozenset(x - k for x in apres_of if x >= k)
                royal = long[0] in TITRES and long[0] not in PARTICULES
                if suite and not (suite_permise(suite, of_dans_suite, self.lieux)
                                  or (royal and suite in self.lieux and not any(m in MOTS_D_OEUVRE for m in suite))):
                    continue   # « king rana bahadur shah nepal » : un lieu seul derrière un nom de roi ; « baltimore orioles hall » non
                if not rangs_en_plus_permis(long, i, k):
                    continue
                out.append((morceau, regle))
        if "intercale" in self.regles and 3 <= n <= 4:
            for court in par_bords.get((long[0], long[-1]), ()):
                if len(court) >= n or len(mots_porteurs(court)) < 2:
                    continue
                ajoutes = sous_suite(court, long)
                if ajoutes is not None and ajout_intercale_permis(ajoutes) and rangs_compatibles(court, long):
                    out.append((court, "intercale"))
        return out

    def emboites(self, paires: dict[tuple[int, int], str], noms: dict[int, tuple[str, ...]]) -> dict[tuple[int, int], str]:
        """Retire, pour chaque nom long, les noms courts qui ne sont pas emboîtés dans le plus long d'entre eux.

        À quoi ça sert : pas de chaîne court → long → autre court. Si « kim jong » et « jong un » étaient tous deux reliés à « kim jong
        un », le marcheur passerait de l'un à l'autre en deux pas : deux personnes différentes faites une.
        Exemple : pour « william douglas 6th earl morton », les courts « william douglas » et « william douglas 6th earl » (emboîtés) restent ;
        pour un long dont les courts sont « kim jong » et « jong un », seul le plus long (à égalité, le premier) reste.
        Ce qu'elle fait : pour chaque long, le court aux mots les plus nombreux est la référence ; un autre court reste s'il est une suite
        contiguë de la référence, ou sa sous-suite, ou de mêmes mots (graphie).
        """
        par_long: dict[int, list[int]] = defaultdict(list)
        for (c, l) in paires:
            par_long[l].append(c)
        out = dict(paires)
        for l, courts in par_long.items():
            if len(courts) < 2:
                continue
            reference = max(courts, key=lambda c: (len(noms[c]), -c))
            mr = noms[reference]
            for c in courts:
                mc = noms[c]
                if c == reference or mc == mr or contient_au_milieu(mc, mr) or sous_suite(mc, mr) is not None:
                    continue
                out.pop((c, l), None)
                self.compteurs["refus_non_emboites"] += 1
        return out

    # ── l'écriture ──
    def appliquer(self) -> dict:
        """Trouve les paires et écrit `court →precise→ long` et `long →generalise→ court` ; rend le rapport.

        Exemple : → {"regles": ["debut", "fin", "graphie", "intercale"], "paires": 4210, "par_regle": {"debut": 2011, …},
        "compteurs": {"noms": 201933, …}, "exemples": {"debut": [["napoléon alexandre berthier", "napoléon alexandre berthier 2nd prince
        of wagram"], …]}, "duree_s": 3.1}.
        """
        debut = time.time()
        if not self.regles:
            return {"regles": [], "paires": 0}
        paires = self.paires()
        precise, generalise = self.base.role(ROLE_PRECISE), self.base.role(ROLE_GENERALISE)
        par_regle: Counter = Counter()
        for court, long, regle in paires:
            self.base.accumulate(court, precise, long, 1)
            self.base.accumulate(long, generalise, court, 1)
            par_regle[regle] += 1
            if len(self.exemples[regle]) < EXEMPLES_MAX:
                self.exemples[regle].append([self.base.name(court) or "", self.base.name(long) or ""])
        return {"regles": sorted(self.regles), "paires": len(paires), "par_regle": dict(par_regle), "cibles_max": self.cibles_max,
                "compteurs": dict(self.compteurs), "exemples": dict(self.exemples), "duree_s": round(time.time() - debut, 1)}


def preciser_si_demande(base) -> dict:
    """L'appel de `vers_takalaya.main`, après la consolidation et avant `base.sleep()` : la passe, sauf `CORTEX_SANS_PRECISIONS=1`.

    À quoi ça sert : une seule ligne dans `main` ; le rapport va dans `<base>.rapport.json` sous la clé « precisions ».
    Exemple : `rapport["precisions"] = preciser_si_demande(base)` → imprime « │  précisions   4 210 paires (debut 2 011 · …) en 3 s ».
    """
    if not regles_actives():
        print("│  précisions   coupées (CORTEX_SANS_PRECISIONS)")
        return {"regles": [], "paires": 0}
    rapport = Precisions(base).appliquer()
    resume = " · ".join(f"{r} {n:,}" for r, n in sorted(rapport["par_regle"].items()))
    print(f"│  précisions   {rapport['paires']:,} paires precise/generalise ({resume}) en {rapport['duree_s']:.0f} s")
    return rapport


# ── la mesure : la chaîne continue ──

class VerificateurDeChaine:
    """Suit les faits de preuve d'une question bond par bond dans la base, de nœud atteint en nœud atteint.

    À quoi ça sert : dire si la base permet la chaîne que la question demande, sans appeler le marcheur. Une question « grand-père
    paternel du 3e prince de Wagram » a deux bonds « father » ; le premier atteint `napoléon alexandre berthier` ; le second doit partir
    de CE nœud. Sans lien entre le nom court et le nom long, il échoue ; avec `precise`, il passe par un saut.
    Exemple : `VerificateurDeChaine(base, sauts=("alias", "precise", "generalise")).suivre(question)` → {"continue": True, "sauts":
    ["direct", "precise"], …}.
    Ce qu'il fait : l'entité de départ est le sujet de la première preuve non encore employée, résolu dans le contexte
    (`Resolveur.resoudre_dans_le_contexte`) ; la chaîne vient de `intellect.marcheur.chaine_de_preuves` ; pour chaque bond, les faits de la
    relation (`Banc.faits_du_role`, la table du banc) depuis les nœuds courants ; un fait dont l'objet est celui de la preuve (même id, alias,
    graphie apparentée, même date) fait avancer, et ses cibles deviennent les nœuds courants. Si aucun, les mêmes faits depuis les voisins
    par `alias` (les deux sens, sans les liens d'homonymes), puis depuis les voisins par `precise` / `generalise` des nœuds courants et de
    leurs alias.
    """

    def __init__(self, base, sauts: tuple[str, ...] = ("alias", "precise", "generalise")) -> None:
        from mesures.banc_extracteur import Banc
        self.base = base
        self.banc = Banc(base)
        self.resolveur = self.banc.resolveur
        self.sauts = sauts
        self.role_alias = base.vocabulary_id("alias") if "alias" in sauts else None
        self.roles_precis = {r for r in (base.vocabulary_id(n) for n in ("precise", "generalise") if n in sauts) if r is not None}

    def objets_de_preuve(self, question: dict, objet: str) -> tuple[set[int], str | None, bool]:
        """Les ids sous lesquels la base écrit l'objet d'une preuve, sa date AAAAMMJJ s'il en est une, et s'il en est une.
        Exemple : (« Xawery Żuławski ») → ({id de xawery żuławski, …}, None, False) ; (« 15 January 1932 ») → ({id de la date}, "19320115", True)."""
        from mesures.banc_extracteur import CHIFFRES, date_de_preuve, titres_apparentes, variantes_date
        titres = [t for t, _ in question.get("context", [])]
        ids, _ = self.resolveur.resoudre_dans_le_contexte(objet, titres, question.get("question"))
        ids = ids + [i for i in self.resolveur.resoudre(objet)[0] if i not in ids]
        est_date = variantes_date(objet) is not None and CHIFFRES.search(objet) is not None
        if not est_date:
            ids += [i for t in titres_apparentes(objet, question) for i in self.resolveur.resoudre(t)[0]]
        valeur = None
        if est_date:
            d = date_de_preuve(objet, annee_seule=True)
            valeur = d[2:].replace("-", "") if d else None
        objets = self.banc.etendre(ids, None if est_date else objet)
        return objets, valeur, est_date

    def est_l_objet(self, cible: int, objet: str, objets: set[int], valeur: str | None) -> bool:
        """La cible d'un fait est-elle l'objet de la preuve ? Les mêmes critères que le banc (`Banc.verdict`, « écrit juste »)."""
        from mesures.banc_extracteur import VALEUR_DATE, Banc, objet_apparente
        if cible in objets or (self.banc.etendre([cible]) & objets):
            return True
        if valeur is None and not self.base.is_compound(cible) and objet_apparente(objet, self.base.name(cible) or ""):
            return True
        if valeur is not None:
            m = VALEUR_DATE.search(self.base.render(cible))
            if m and Banc.meme_date(m.group(1).zfill(8), valeur):
                return True
        return False

    def voisins_alias(self, noeuds: set[int]) -> set[int]:
        """Les nœuds reliés par `alias`, dans les deux sens, sans les liens d'homonymes (« fame » / « fame (1936 film) »)."""
        from mesures.couverture import est_lien_d_homonyme
        if self.role_alias is None:
            return set()
        out: set[int] = set()
        for n in noeuds:
            if self.base.is_compound(n):
                continue
            nom = self.base.name(n)
            for c, k in self.base.links(n, self.role_alias):
                if k > 0 and not est_lien_d_homonyme(nom, self.base.name(c)):
                    out.add(c)
            for s, _ in premieres_sources(self.base, n, 200):
                if self.base.weight(s, self.role_alias, n) and not est_lien_d_homonyme(self.base.name(s), nom):
                    out.add(s)
        return out - noeuds

    def voisins_precis(self, noeuds: set[int]) -> set[int]:
        """Les nœuds reliés par `precise` ou `generalise` (liens sortants : les deux sont écrits)."""
        out: set[int] = set()
        for n in noeuds:
            if self.base.is_compound(n):
                continue
            for r in self.roles_precis:
                out |= {c for c, k in self.base.links(n, r) if k > 0}
        return out - noeuds

    def bond(self, noeuds: set[int], relation: str, objet: str, question: dict) -> tuple[set[int], str]:
        """Un bond : depuis les nœuds courants, les cibles des faits `relation` qui sont l'objet ; et le saut employé.
        Exemple : ({id de napoléon alexandre berthier}, "father", "Louis-Alexandre Berthier") → ({id de louis alexandre berthier}, "precise")."""
        objets, valeur, _ = self.objets_de_preuve(question, objet)

        def essayer(depuis: set[int]) -> set[int]:
            return {c for c, _, _, _, _ in self.banc.faits_du_role(depuis, relation) if self.est_l_objet(c, objet, objets, valeur)}

        atteints = essayer(noeuds)
        if atteints:
            return atteints, "direct"
        alias = self.voisins_alias(noeuds)
        if alias:
            atteints = essayer(alias)
            if atteints:
                return atteints, "alias"
        if self.roles_precis:
            precis = self.voisins_precis(noeuds | alias)
            if precis:
                atteints = essayer(precis)
                if atteints:
                    return atteints, "precise"
        return set(), ""

    def suivre(self, question: dict) -> dict:
        """Suit toutes les chaînes d'une question ; rend {"continue": bool, "sauts": [...], "coupure": {...} ou None}.

        Exemple : pour « Who is the paternal grandfather of Napoléon Berthier, 3rd Prince of Wagram? » → {"continue": True, "sauts":
        ["direct", "precise"], "coupure": None}.
        Ce qu'elle fait : chaque preuve pas encore employée ouvre une chaîne depuis son sujet (`chaine_de_preuves`) ; les bonds de la chaîne
        marquent leurs preuves employées ; au premier bond qui échoue, la coupure est décrite (le bond, les nœuds atteints, et les nœuds
        qui portent vraiment le fait, résolus depuis le sujet de la preuve : `porteurs`).
        """
        from intellect.marcheur import chaine_de_preuves
        preuves = [tuple(e) for e in question.get("evidences", [])]
        employees: set[int] = set()
        titres = [t for t, _ in question.get("context", [])]
        sauts: list[str] = []
        for i, (sujet, _, _) in enumerate(preuves):
            if i in employees:
                continue
            chaine = chaine_de_preuves(question, sujet)
            if not chaine:
                employees.add(i)
                continue
            ids, _ = self.resolveur.resoudre_dans_le_contexte(sujet, titres, question.get("question"))
            noeuds = {x for x in ids if not self.base.is_compound(x)}
            for rang_bond, (relation, objet) in enumerate(chaine):
                j = next((k for k, e in enumerate(preuves) if k not in employees and e[1] == relation and e[2] == objet), None)
                if j is not None:
                    employees.add(j)
                atteints, saut = self.bond(noeuds, relation, objet, question)
                if not atteints:
                    sujet_preuve = preuves[j][0] if j is not None else ""
                    return {"continue": False, "sauts": sauts,
                            "coupure": {"bond": rang_bond, "relation": relation, "objet": objet, "sujet_preuve": sujet_preuve,
                                        "atteints": sorted(self.base.name(x) or str(x) for x in noeuds)[:4],
                                        "porteurs": self.porteurs(question, sujet_preuve, relation, objet, noeuds) if rang_bond else [],
                                        "classe": ""}}
                sauts.append(saut)
                noeuds = {x for x in atteints if not self.base.is_compound(x)}
        return {"continue": True, "sauts": sauts, "coupure": None}

    def porteurs(self, question: dict, sujet: str, relation: str, objet: str, atteints: set[int]) -> list[str]:
        """Les nœuds qui portent le fait de la preuve quand on part du sujet écrit par 2Wiki (et non du nœud atteint).
        Exemple : (« Louis-Alexandre Berthier »? non : « Napoléon Alexandre Berthier, 2nd Prince of Wagram », "father", …) →
        [« napoléon alexandre berthier 2nd prince of wagram »]."""
        if not sujet:
            return []
        titres = [t for t, _ in question.get("context", [])]
        ids, _ = self.resolveur.resoudre_dans_le_contexte(sujet, titres, question.get("question"), True)
        sujets = self.banc.etendre(ids, sujet)
        objets, valeur, _ = self.objets_de_preuve(question, objet)
        return sorted({self.base.name(s) or str(s) for c, _, s, _, _ in self.banc.faits_du_role(sujets, relation)
                       if self.est_l_objet(c, objet, objets, valeur) and s not in atteints})[:4]


def classe_de_coupure(atteints: list[str], porteurs: list[str]) -> str:
    """La classe d'une coupure, par les noms : « plus long » (le nœud atteint contient le porteur), « plus court », « graphie » (mêmes
    mots de graphie, ou mêmes mots dans un autre ordre), « autre » (porteur différent), « sans porteur » (aucun nœud ne porte le fait sous le
    sujet de 2Wiki).
    Exemple : ([« supreme leader kim jong un »], [« kim jong un »]) → "plus long" ; ([« william wellman »], [« william a. wellman »]) →
    "plus court" ; ([« catherine de medici »], [« catherine de' medici »]) → "graphie"."""
    if not porteurs:
        return "sans porteur"
    for a in atteints:
        ma = mots_de_graphie(a)
        for p in porteurs:
            mp = mots_de_graphie(p)
            if ma == mp or sorted(ma) == sorted(mp):
                return "graphie"
            if set(mp) < set(ma) or sous_suite(mp, ma) is not None:
                return "plus long"
            if set(ma) < set(mp) or sous_suite(ma, mp) is not None:
                return "plus court"
    return "autre"


def _ouvrier_chaines(arguments):
    """Un ouvrier de `mesurer_chaines` : ouvre la base en archive (projetée en mémoire, partagée par les ouvriers : `Takalaya.load` en
    faisait une copie de 433 Mo par ouvrier sur 2wiki-contextes, second audit d'optimisation §1.6), suit les questions de sa tranche,
    pour chaque jeu de sauts. Les lectures sont les mêmes (l'archive ne fait que lire)."""
    chemin_base, questions, jeux_de_sauts = arguments
    import takalaya
    base = takalaya.Archive.open(str(chemin_base))
    verificateurs = {nom: VerificateurDeChaine(base, sauts) for nom, sauts in jeux_de_sauts.items()}
    out = []
    for q in questions:
        out.append({"type": q.get("type"), "question": q.get("question"),
                    **{nom: v.suivre(q) for nom, v in verificateurs.items()}})
    return out


JEUX_DE_SAUTS = {"direct": (), "alias": ("alias",), "precise": ("alias", "precise", "generalise")}


def mesurer_chaines(chemin_base: Path, questions: list[dict], processus: int = 8) -> list[dict]:
    """La chaîne continue de chaque question, pour les trois jeux de sauts (`JEUX_DE_SAUTS`), sur `processus` ouvriers « spawn ».
    Exemple : → [{"type": "inference", "question": …, "direct": {"continue": False, …}, "alias": {…}, "precise": {"continue": True, …}}, …]."""
    import multiprocessing as mp
    tranches = [questions[i::processus] for i in range(processus)]
    with mp.get_context("spawn").Pool(processus) as pool:
        morceaux = pool.map(_ouvrier_chaines, [(chemin_base, t, JEUX_DE_SAUTS) for t in tranches])
    return [r for m in morceaux for r in m]


def resumer_chaines(resultats: list[dict]) -> dict:
    """Les comptes par type et par jeu de sauts, les coupures classées et trois exemples par classe.
    Exemple : → {"par_type": {"inference": {"total": 1002, "direct": 640, "alias": 700, "precise": 760}, …}, "coupures": {…}}."""
    par_type: dict[str, Counter] = defaultdict(Counter)
    coupures: Counter = Counter()
    exemples: dict[str, list] = defaultdict(list)
    sauts: Counter = Counter()
    for r in resultats:
        t = r["type"]
        par_type[t]["total"] += 1
        par_type["tout"]["total"] += 1
        for nom in JEUX_DE_SAUTS:
            if r[nom]["continue"]:
                par_type[t][nom] += 1
                par_type["tout"][nom] += 1
        sauts.update(r["precise"]["sauts"])
        c = r["precise"]["coupure"]
        if c is not None:
            classe = classe_de_coupure(c["atteints"], c["porteurs"]) if c["bond"] else "premier bond"
            coupures[classe] += 1
            if len(exemples[classe]) < 3:
                exemples[classe].append({"question": r["question"], **{k: c[k] for k in ("relation", "objet", "sujet_preuve", "atteints",
                                                                                          "porteurs")}})
    return {"par_type": {t: dict(c) for t, c in par_type.items()}, "sauts": dict(sauts), "coupures": dict(coupures),
            "exemples": dict(exemples)}


def main(argv: list[str] | None = None) -> None:
    """La passe sur une base déjà sauvée (`--paires` : les paires trouvées, rien n'est sauvé), ou la mesure des chaînes (`--chaines`)."""
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--paires", type=Path, default=None, help="écrit les paires trouvées (JSONL) sur la base chargée")
    p.add_argument("--echantillon", type=int, default=0, help="avec --paires : N paires tirées au hasard (graine 1), avec leurs faits")
    p.add_argument("--chaines", action="store_true", help="la chaîne continue sur le jeu sachable")
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data/jeux/2wiki/dev.sachable.json")
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--sortie", type=Path, default=None, help="le rapport JSON de --chaines")
    args = p.parse_args(argv)
    import takalaya

    if args.paires:
        base = takalaya.Takalaya.load(str(args.base))
        passe = Precisions(base)
        paires = passe.paires()
        print(f"{len(paires):,} paires ; " + " · ".join(f"{k} {n:,}" for k, n in sorted(Counter(r for _, _, r in paires).items()))
              + " ; " + " · ".join(f"{k} {n:,}" for k, n in sorted(passe.compteurs.items())))
        with args.paires.open("w", encoding="utf-8") as f:
            for c, l, r in paires:
                f.write(json.dumps([base.name(c), base.name(l), r], ensure_ascii=False) + "\n")
        if args.echantillon:
            random.seed(4)
            for c, l, r in random.sample(paires, min(args.echantillon, len(paires))):
                print(f"[{r}] {base.name(c)!r} → {base.name(l)!r}")
                for x in (c, l):
                    faits = [f"{base.name(ro)}:{base.render(ci) if base.is_compound(ci) else base.name(ci)}"
                             for ro, ci, n in base.links_typed(x) if n > 0][:6]
                    print("      " + " ; ".join(faits))
        return
    if args.chaines:
        questions = json.loads(args.jeu.read_text(encoding="utf-8"))
        t0 = time.time()
        resultats = mesurer_chaines(args.base, questions, args.processus)
        resume = resumer_chaines(resultats)
        for t, c in sorted(resume["par_type"].items()):
            print(f"{t:<20} {c['total']:>5}  " + "  ".join(f"{n} {c.get(n, 0):>5} ({c.get(n, 0) / c['total']:.1%})" for n in JEUX_DE_SAUTS))
        print("sauts :", resume["sauts"])
        print("coupures restantes :", resume["coupures"])
        for classe, ex in resume["exemples"].items():
            for e in ex:
                print(f"  [{classe}] {e['question']} | {e['relation']} → {e['objet']} | atteint {e['atteints']} | porteur {e['porteurs']}")
        print(f"({time.time() - t0:.0f} s)")
        if args.sortie:
            args.sortie.write_text(json.dumps({"resume": resume, "questions": resultats}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
