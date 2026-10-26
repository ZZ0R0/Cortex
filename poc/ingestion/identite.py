#!/usr/bin/env python3
"""L'identité des entités : un index des articles, et chaque nom propre d'un paragraphe rattaché au titre de son article.

    .venv/bin/python poc/ingestion/identite.py --construire poc/data/corpus/2wiki-tout.titres.txt
    .venv/bin/python poc/ingestion/identite.py --mesurer 2wiki-contextes --n 200      # un échantillon de rattachements à lire

À quoi ça sert : une personne existe dans takalaya sous plusieurs graphies — « charles joel saunders », « charles saunders »,
« king edward iv of england », « edward iv » — et les règles d'extraction écrivent chaque fait vers la graphie lue dans la phrase. La
biographie d'Edward IV (sa naissance, son lieu de naissance) est sur la graphie de SON article (« edward iv of england »), pendant que le
fait `parent{enfant: richard of shrewsbury, pere: …}` est écrit vers « king edward iv of england », la graphie lue dans l'article de
Richard. Le marcheur arrive alors sur un père sans biographie (« father → place of birth » : 3 justes sur 22 possibles, §7.4 du plan).
Ici, le nœud canonique d'une personne est le TITRE DE SON ARTICLE (sous la forme `entites.forme_du_titre`), et toute autre graphie est un
lien `alias` depuis la canonique.

Trois morceaux :
1. **l'index des articles** (`Index`) : forme normalisée → forme canonique (`forme_du_titre`) → titre. Les formes d'un titre, par niveau :
   0 — le titre normalisé (« edward iv of england ») ; 1 — les formes dérivées sûres : le titre coupé à sa première virgule (« Siemowit III,
   Duke of Masovia » → « siemowit iii »), la forme régnale (« philip ii of spain » → « philip ii »), sans le titre de personne devant
   (« Pope John Paul II » → « john paul ii ») ; 2 — sans le deuxième prénom (« Charles Joel Saunders » → « charles saunders ») ; 3 — les
   homonymes : la coupure qui perdrait un ordinal ou une marque de génération (« John Grey, 1st Baron Grey of Codnor » → « john grey », « Pieter
   Brueghel the Younger » → « pieter brueghel »), jamais une cible, seulement la preuve qu'un nom désigne plusieurs personnes. Deux titres de
   même forme canonique (« Charles Saunders (director) », « Charles Saunders (footballer) ») sont UNE entrée : la base ne les distingue pas
   non plus. Sauvé en tableaux numpy (`<nom>.identite/` : un bloc d'octets trié et ses décalages), rechargé par mmap en quelques
   millisecondes, partagé entre les processus ouvriers de l'ingestion par le cache de pages.
2. **le rattachement d'une mention** (`rattacher`) : la mention telle quelle, puis sans son titre de personne (« king edward iv of england »
   → « edward iv of england »), puis sans son deuxième prénom ; à chaque essai, les candidats de l'index au meilleur niveau ; un seul
   candidat → le titre ; plusieurs → celui qui est l'article courant, sinon `None` (on ne rattache pas au hasard) ; une mention d'un seul
   mot n'est rattachée que par sa forme exacte (« Dillon » dans l'article « John Francis Dillon » est son frère).
3. **dans l'ingestion** (`rattacher_document`, appelé par `vers_takalaya.operations_du_document` après la fusion des noms propres et du
   titre) : chaque nom propre, ou suite « nom propre of nom propre » (« king edward iv » + « of » + « england »), rattaché à un titre prend
   pour base la forme canonique du titre ; la suite est fusionnée en un mot ; la graphie d'origine est écrite une fois par document en lien
   `alias` depuis la canonique (« edward iv of england →alias→ king edward iv of england »). Les règles (parenté, lieux) écrivent donc
   d'emblée vers la canonique. L'index utilisé : la variable d'environnement `CORTEX_IDENTITE` — un dossier d'index, ou `sans` pour
   mesurer sans identité ; absente, l'index de `2wiki-tout` s'il existe (`poc/data/corpus/2wiki-tout.identite/`), sinon rien.

Ce qu'on ne fait pas (26 octobre 2026) : les redirections de Wikipédia (le dump `enwiki-latest-redirect.sql.gz`, 150 Mo, donne des ids de
pages ; les titres de ces ids demandent `page.sql.gz`, 2 Go) — seules les formes dérivables du titre sont dans l'index. Wikipédia entier
comme index principal (`--construire wikipedia.titres.txt --plus 2wiki-tout.titres.txt`) : essayé et écarté le 26 octobre 2026 — 1 715
rattachements de plus sur 2wiki-contextes, mais environ 62 % justes sur 200 lus (« king henry ii » → la page « Henry II », que le dump garde
sans « (disambiguation) » ; « lady margaret hamilton » → l'actrice), et 47 chemins de longueur 0 au lieu de 38 ; il reste le monde.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from cortex.comptage import forme_utile  # noqa: E402
from cortex.extraction import Mot  # noqa: E402
from ingestion.dates import ROLE_ALIAS, est_date  # noqa: E402
from ingestion.entites import _refaire_indices, forme_du_titre  # noqa: E402

DONNEES = RACINE_POC / "data"
INDEX_PAR_DEFAUT = DONNEES / "corpus" / "2wiki-tout.identite"
VARIABLE_INDEX = "CORTEX_IDENTITE"

# Les mots qu'un texte met devant un nom de personne sans changer de qui il parle, et que le titre de l'article ne porte pas (Wikipédia
# écrit « Edward IV of England », pas « King Edward IV of England ») ; ceux que Wikipédia GARDE (« Prince », « Sir », « Saint »,
# « Pope ») sont dans la liste aussi : la mention « Sir Gilbert Chandler » ou « Gilbert Chandler » doit trouver l'article quel que soit
# le choix du titre, puisque l'index porte aussi la forme du titre sans son titre de personne (niveau 1).
TITRES_DEVANT = {"king", "queen", "prince", "princess", "emperor", "empress", "duke", "duchess", "count", "countess", "earl", "baron",
                 "baroness", "lord", "lady", "sir", "dame", "saint", "st.", "st", "pope", "archduke", "archduchess", "infante", "infanta",
                 "grand", "sultan", "shah", "tsar", "tzar", "czar", "khan", "margrave", "margravine", "landgrave", "landgravine", "elector",
                 "electress", "viscount", "viscountess", "marquess", "marquis", "marchioness", "cardinal", "bishop", "archbishop", "crown",
                 "hereditary", "dowager", "emir", "caliph", "maharaja", "maharani", "raja", "rani", "nawab", "pharaoh"}
# « mr. beverly hills » (un surnom), « chief lone wolf », « general lord frederick » : ces mots ne sont pas des titres que Wikipédia retire d'un
# nom ; ils sont retirés de la mention sans servir à chercher, et gardés devant le nom si le reste est rattaché
TITRES_CIVILS = {"general", "captain", "colonel", "major", "admiral", "president", "senator", "governor", "chancellor", "dr.", "dr", "mr.", "mr",
                 "mrs.", "mrs", "ms.", "ms", "actor", "actress", "regent", "chief", "reverend", "monsieur", "madame", "don", "doña", "dom"}
# Les titres qui se collent DERRIÈRE un nom quand la fusion des noms propres a pris l'apposition (« Charles I Duke » pour « Charles I, Duke
# of Milan » dont la virgule a été retirée par l'analyse)
TITRES_DERRIERE = {"king", "queen", "prince", "princess", "emperor", "empress", "duke", "duchess", "count", "countess", "earl", "baron",
                   "baroness", "lord", "lady", "margrave", "landgrave", "elector", "viscount", "marquess", "marquis", "archduke", "archduchess",
                   "infante", "infanta", "sultan", "tsar", "regent"}
# Ce qui peut suivre la virgule d'un titre de PERSONNE (« Siemowit III, Duke of Masovia », « Robert Cullen, Lord Cullen », « Henry III, Holy Roman
# Emperor », « John FitzGerald, de facto 12th Earl of Desmond ») : la coupure à la virgule ne vaut que là — « Plainfield, New Jersey » ou « St.
# Mary, Star of the Sea » ne donnent pas « plainfield » ni « st. mary »
TITRES_APPOSES = TITRES_DEVANT | TITRES_DERRIERE | {"holy", "de", "abbess", "abbot", "steward", "jr.", "sr.", "baronet", "esquire", "knight",
                                                   "mp", "qc", "bishop", "archbishop", "cardinal", "pope", "jure", "titular", "count", "countess"}
ORDINAL = re.compile(r"^\d{1,2}(?:st|nd|rd|th)$")
# Les marques de génération : comme l'ordinal, elles distinguent deux personnes de même nom, souvent le père et le fils (« John Smith Jr. » /
# « John Smith Sr. », « Pieter Brueghel the Younger » / « the Elder ») — aucune forme dérivée ne les retire, aucune mention ne les gagne
GENERATIONS = {"jr", "jr.", "sr", "sr.", "junior", "senior", "younger", "elder"}


def marque_de_generation(suite: list[str]) -> bool:
    """La suite de mots commence-t-elle par une marque de génération ? « jr. » oui ; « the younger » oui ; « the duke » non.

    À quoi ça sert : « pieter brueghel » suivi de « the elder » n'est pas l'article « Pieter Brueghel the Younger » ; la mention tronquée avant
    la marque désigne un autre homme du même nom.
    Exemple : `marque_de_generation(["the", "younger"])` → True ; `marque_de_generation(["bach"])` → False.
    Ce qu'elle fait : le premier mot dans `GENERATIONS`, ou « the » suivi d'un mot de `GENERATIONS`."""
    if not suite:
        return False
    return suite[0] in GENERATIONS or (suite[0] == "the" and len(suite) > 1 and suite[1] in GENERATIONS)
MOTS_OUTILS_EN_TETE = {"of", "and", "or", "the", "a", "an", "in", "on", "at", "for", "to", "by", "with", "from", "de", "von", "van", "du", "des",
                       "del", "della", "di", "da", "le", "la", "les", "y", "e"}
# Les mots de parenté : « X's father John Barrymore », « the cousin of Sir Paul Methuen » — la mention qui les complète est un PARENT du sujet,
# jamais l'article lui-même, même si elle porte le même nom (le père du 4e comte s'appelle comme lui)
MOTS_PARENTE = {"father", "mother", "son", "daughter", "brother", "sister", "husband", "wife", "cousin", "heir", "heiress", "grandfather",
                "grandmother", "grandson", "granddaughter", "uncle", "aunt", "nephew", "niece", "parent", "child", "children", "sibling",
                "widow", "widower", "stepfather", "stepmother", "stepson", "stepdaughter", "ancestor", "descendant", "successor", "predecessor",
                "spouse", "consort", "fiancé", "fiancée", "half-brother", "half-sister", "godfather", "godmother", "mentor", "pupil"}
# Les mots qui ne sont jamais un prénom ni un nom : un titre de trois mots qui en contient un n'est pas une personne « Prénom Deuxième
# Nom », on ne lui retire pas de deuxième prénom (« New York City » ne donne pas « new city »)
MOTS_NON_NOMS = {"of", "the", "and", "de", "von", "van", "da", "di", "du", "del", "della", "der", "den", "la", "le", "les", "y", "e", "a",
                 "an", "in", "on", "at", "for", "to", "by", "with", "from", "or", "city", "county", "river", "island", "islands", "lake",
                 "mountain", "mountains", "valley", "bay", "beach", "park", "street", "road", "avenue", "square", "bridge", "castle", "church",
                 "cathedral", "abbey", "university", "college", "school", "hospital", "station", "airport", "stadium", "museum", "theatre",
                 "theater", "hotel", "house", "hall", "palace", "tower", "fort", "state", "province", "district", "region", "republic",
                 "company", "manufacturing", "corporation", "inc", "ltd", "limited", "pictures", "studios", "records", "press", "championship",
                 "championships", "duchy", "county", "kingdom", "principality", "electorate", "march", "bishopric", "archbishopric", "see",
                 "cathedral", "basilica", "monastery", "convent", "island", "islands", "peninsula", "strait", "sea", "ocean", "canal", "harbour",
                 "harbor", "port", "town", "village", "borough", "parish", "territory", "colony", "line", "railway", "street", "market",
                 "kingdom", "empire", "union", "united", "national", "international", "royal", "new", "old", "north", "south", "east", "west",
                 "upper", "lower", "great", "little", "saint", "st.", "san", "santa", "santo", "los", "las", "el", "al", "film", "films",
                 "movie", "album", "song", "band", "club", "team", "party", "company", "group", "war", "battle", "treaty", "act", "list",
                 "history", "award", "awards", "festival", "championship", "cup", "league", "season", "series", "episode", "game", "games",
                 "world", "european", "american", "british", "french", "german", "italian", "spanish", "russian", "indian", "chinese",
                 "japanese", "national", "first", "second", "third", "one", "two", "three", "day", "night", "love", "life", "death", "man",
                 "woman", "men", "women", "boy", "girl", "king", "queen", "prince", "princess", "duke", "earl", "count", "lord", "lady",
                 "sir", "pope", "emperor", "general", "president", "mr.", "mrs.", "dr.", "jr.", "sr.", "jr", "sr", "ii", "iii", "iv", "v",
                 "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx", "i"}
# Le sexe qu'un titre impose : « Prince Michael of Kent » n'est pas « Princess Michael of Kent » (sa femme), « Lady William Paget » n'est pas
# « Lord William Paget » — quand la mention et le titre de l'article ne se rejoignent qu'en retirant chacun son titre, les deux titres doivent
# être du même sexe
TITRES_FEMININS = {"queen", "princess", "empress", "duchess", "countess", "baroness", "lady", "dame", "archduchess", "infanta", "margravine",
                   "landgravine", "electress", "viscountess", "marchioness", "maharani", "rani", "tsarina", "sultana"}
TITRES_MASCULINS = {"king", "prince", "emperor", "duke", "count", "earl", "baron", "lord", "sir", "archduke", "infante", "margrave", "landgrave",
                    "elector", "viscount", "marquess", "marquis", "maharaja", "raja", "tsar", "tzar", "czar", "sultan", "shah", "khan", "emir",
                    "caliph", "pharaoh", "pope", "nawab"}


def _sexe_du_titre(forme: str) -> str | None:
    """« queen juana de castro » → « f » ; « king edward iv » → « m » ; « grand duke paul » → « m » (le premier titre sexué) ; sans titre → None."""
    for mot in forme.split(" "):
        if mot in TITRES_FEMININS:
            return "f"
        if mot in TITRES_MASCULINS:
            return "m"
        if mot not in TITRES_DEVANT:
            return None
    return None


# Les mots qui disent qu'une forme est un lieu, une organisation ou une œuvre, pas une personne : un titre de personne retiré devant eux (« Saint
# Lawrence River », « Prince Edward Island », « Pope Manufacturing Company », « Grand Duchy of Tuscany ») ne laisse pas un nom de personne
MOTS_DE_CHOSE = {"city", "county", "river", "island", "islands", "lake", "mountain", "mountains", "valley", "bay", "beach", "park", "street", "road",
                 "avenue", "square", "bridge", "castle", "church", "cathedral", "abbey", "university", "college", "school", "hospital", "station",
                 "airport", "stadium", "museum", "theatre", "theater", "hotel", "house", "hall", "palace", "tower", "fort", "state", "province",
                 "district", "region", "republic", "kingdom", "empire", "company", "manufacturing", "corporation", "inc", "ltd", "limited", "pictures",
                 "studios", "records", "press", "championship", "championships", "duchy", "principality", "electorate", "bishopric", "archbishopric",
                 "basilica", "monastery", "convent", "peninsula", "strait", "sea", "ocean", "canal", "harbour", "harbor", "port", "town", "village",
                 "borough", "parish", "territory", "colony", "line", "railway", "market", "film", "films", "movie", "album", "song", "band", "club",
                 "team", "party", "group", "war", "battle", "treaty", "act", "list", "history", "award", "awards", "festival", "cup", "league",
                 "season", "series", "episode", "game", "games", "national", "international", "royal", "united", "new", "north", "south", "east",
                 "west", "upper", "lower", "central", "greater", "little", "old", "mount", "cape", "point", "san", "santa", "santo", "academy",
                 "grammar", "foundation", "institute", "trust", "society", "library", "gallery", "dock", "docks", "barracks", "centre", "center",
                 "building", "memorial", "cemetery", "mine", "mines", "mill", "mills", "farm", "estate", "manor", "inn", "pub", "bar", "cafe",
                 "bibliography", "discography", "filmography", "stomp", "off", "prize", "medal", "trophy", "tournament", "open", "cult", "personality"}
# Le niveau des formes qui ne mènent à aucun article mais disent qu'un nom en désigne plusieurs : la coupure qui perdrait un ordinal (« john grey »
# pour « John Grey, 1st Baron Grey of Codnor »), le nom sans sa marque de génération (« pieter brueghel » pour « Pieter Brueghel the Younger »)
NIVEAU_HOMONYME = 3
NUMERAL_REGNAL = re.compile(r"^(?:[ivxl]{1,5}|\d{1,2}(?:st|nd|rd|th)?)$")
INITIALE = re.compile(r"^[a-z]\.?$")


# ──────────────────────────── 1. les formes d'un titre, les variantes d'une mention ────────────────────────────

def normaliser(forme: str) -> str:
    """Une forme écrite comme `forme_du_titre` l'écrit : minuscules, le tiret devient une espace, les espaces repliées, sans ponctuation
    d'extrémité ni virgule. Exemple : « Renée Saint- Cyr » → « renée saint cyr » ; « Edward IV 's » → « edward iv 's »."""
    forme = forme.replace("-", " ").replace(",", " ")
    return re.sub(r"\s+", " ", forme).strip().strip(".,;:?!").lower()


def sans_titre_devant(forme: str) -> str:
    """« king edward iv of england » → « edward iv of england » ; « pope john paul ii » → « john paul ii » ; « grand duke frederick » →
    « frederick » ; un mot seul ou une forme qui n'est que des titres (« king », « grand duke ») est rendue telle quelle."""
    morceaux = forme.split(" ")
    while len(morceaux) > 1 and morceaux[0] in TITRES_DEVANT:
        if morceaux[0] == "grand" and morceaux[1] not in TITRES_DEVANT:   # « grand duke paul » oui ; « grand national pictures », « grand duchy » non
            break
        morceaux = morceaux[1:]
    return " ".join(morceaux)


def sans_titre_derriere(forme: str) -> str:
    """« charles i duke » → « charles i » ; « leopold i prince » → « leopold i » (le titre apposé que la fusion des noms propres a collé)."""
    morceaux = forme.split(" ")
    while len(morceaux) > 1 and morceaux[-1] in TITRES_DERRIERE:
        morceaux = morceaux[:-1]
    return " ".join(morceaux)


def forme_regnale(forme: str) -> str | None:
    """« philip ii of spain » → « philip ii » ; « louis x of france » → « louis x » ; « edward iv of england » → « edward iv » : un prénom, un
    numéral (romain ou ordinal), « of », un royaume. `None` si la forme n'a pas cette tournure (« mary of teck » : sans numéral, « mary »
    seule désignerait n'importe qui)."""
    morceaux = forme.split(" ")
    if len(morceaux) >= 3 and NUMERAL_REGNAL.match(morceaux[1]) and morceaux[1] != "i" and morceaux[0] not in MOTS_NON_NOMS \
            and morceaux[0] not in TITRES_DEVANT and not any("'" in m or "’" in m or m in MOTS_DE_CHOSE for m in morceaux[2:]) \
            and ((morceaux[2] == "of" and len(morceaux) <= 6) or len(morceaux) <= 4 or (morceaux[2] == "the" and len(morceaux) <= 5)):
        return " ".join(morceaux[:2])
    if len(morceaux) >= 3 and morceaux[1] == "i" and morceaux[2] == "of" and morceaux[0] not in MOTS_NON_NOMS:   # « peter i of portugal »
        return " ".join(morceaux[:2])
    return None


def sans_deuxieme_prenom(forme: str) -> str | None:
    """« charles joel saunders » → « charles saunders » ; « ulysses s. grant » → « ulysses grant » ; « john francis xavier dillon » → « john
    dillon » : trois ou quatre mots, tous des noms (pas de mot outil ni de nom commun de lieu ou d'œuvre : `MOTS_NON_NOMS`), pas de chiffre, le
    premier n'étant pas une initiale (« m. b. sreenivasan » reste tel quel). `None` sinon."""
    morceaux = [m for m in forme.split(" ") if m]
    if not 3 <= len(morceaux) <= 4 or INITIALE.match(morceaux[0]) or INITIALE.match(morceaux[-1]):
        return None
    if any(m in MOTS_NON_NOMS or not re.fullmatch(r"[^\W\d_][^\W\d_'’.-]*\.?", m) for m in morceaux):   # des lettres, une initiale « s. » ; pas « wars: »
        return None
    if any(NUMERAL_REGNAL.match(m) or m in GENERATIONS for m in morceaux):   # « john henry smith junior » ne devient pas « john junior »
        return None
    return f"{morceaux[0]} {morceaux[-1]}"


TITRES_TOUJOURS_PERSONNE = {"sir", "dame", "saint", "st.", "st", "pope", "lord", "lady", "cardinal", "bishop", "archbishop", "infante", "infanta",
                            "archduke", "archduchess", "margrave", "margravine", "landgrave", "landgravine", "elector", "electress", "pharaoh"}


def _designe_une_personne(forme: str, reduit: str) -> bool:
    """Le titre retiré de `forme` laissait-il un nom de personne ? Oui si ce titre ne se met que devant une personne (`TITRES_TOUJOURS_PERSONNE` :
    « sir », « pope »), ou si le reste a la tournure d'un nom noble — un « of » (« alexander of liechtenstein »), un numéral (« john paul ii »), ou
    trois mots au moins (« gilbert lawrence chandler »). « King Kung Fu » → « kung fu » : non (deux mots, ni « of » ni numéral)."""
    titre = forme.split(" ")[0]
    morceaux = reduit.split(" ")
    if any(m in MOTS_DE_CHOSE for m in morceaux) or morceaux[0] in MOTS_OUTILS_EN_TETE:   # « Pope Manufacturing Company », « Saint Lawrence River »
        return False
    return titre in TITRES_TOUJOURS_PERSONNE or " of " in f" {reduit} " or any(NUMERAL_REGNAL.match(m) for m in morceaux[1:]) or len(morceaux) >= 3


def formes_du_titre(titre: str) -> list[tuple[str, int]]:
    """Les formes sous lesquelles un texte peut écrire l'entité d'un article, avec leur niveau (0 exact, 1 dérivée sûre, 2 sans deuxième prénom).

    Exemple : « Edward IV of England » → [("edward iv of england", 0), ("edward iv", 1)] ; « Siemowit III, Duke of Masovia » → [("siemowit iii
    duke of masovia", 0), ("siemowit iii", 1)] ; « Charles Saunders (director) » → [("charles saunders", 0)] ; « Charles Joel Saunders » →
    [("charles joel saunders", 0), ("charles saunders", 2)] ; « Pope John Paul II » → [("pope john paul ii", 0), ("john paul ii", 1)].
    Ce qu'elle fait : la forme canonique (`forme_du_titre`) ; la coupure à la première virgule du titre (hors parenthèse) ; la forme régnale ;
    chacune sans son titre de personne devant ; puis la forme sans deuxième prénom de la canonique et de la coupure ; sans doublon, le
    meilleur niveau gardé ; une forme vide ou plus courte que trois caractères est écartée.
    """
    canonique = forme_du_titre(titre)
    if len(canonique) < 3:
        return []
    niveaux: dict[str, int] = {canonique: 0}

    def ajouter(forme: str | None, niveau: int) -> None:
        if forme and len(forme) >= 3 and forme.split(" ")[0] not in MOTS_OUTILS_EN_TETE and (forme not in niveaux or niveaux[forme] > niveau):
            niveaux[forme] = niveau

    sans_parenthese = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    coupure = homonyme = None
    if "," in sans_parenthese:
        avant, apres = sans_parenthese.split(",", 1)
        premier = normaliser(apres).split(" ")[0] if normaliser(apres) else ""
        # « Siemowit III, Duke of Masovia » → « siemowit iii » ; mais PAS « Alexandre Berthier, 3rd Prince of Wagram » → « alexandre berthier » : l'ordinal
        # distingue le père (2nd) du fils (3rd), une forme qui le perd les confond (125 chemins de longueur 0 père → fils dans une base du 26 octobre)
        distinctif = ORDINAL.match(premier) or any(ORDINAL.match(m) for m in normaliser(apres).split(" ")[:3]) \
            or marque_de_generation(normaliser(apres).split(" "))
        if premier in TITRES_APPOSES and not distinctif:
            coupure = normaliser(avant)
        elif distinctif:
            homonyme = normaliser(avant)
    elif marque_de_generation(canonique.split(" ")[-1:]) or " the younger" in canonique or " the elder" in canonique:
        homonyme = re.sub(r"\s+(?:the\s+)?(?:jr\.?|sr\.?|junior|senior|younger|elder)$", "", canonique)   # « pieter brueghel the younger »
    ajouter(coupure, 1)
    # la coupure qui perdrait l'ordinal (« John Grey, 1st Baron Grey of Codnor » → « john grey ») n'est jamais une cible, mais elle dit que d'autres
    # John Grey existent : niveau 3, lu seulement par la garde des homonymes (`homonyme_connu`, `monde_ambigu`)
    if homonyme and homonyme != canonique:
        ajouter(homonyme, NIVEAU_HOMONYME)
        if sans_titre_devant(homonyme) != homonyme and " " in sans_titre_devant(homonyme):
            ajouter(sans_titre_devant(homonyme), NIVEAU_HOMONYME)
    for base in [canonique, coupure]:
        if not base:
            continue
        ajouter(forme_regnale(base), 1)
        morceaux = base.split(" ")
        if morceaux[0] in TITRES_DEVANT - {"grand", "crown", "hereditary", "dowager"} and " of " in base and len(morceaux) >= 3:
            court = morceaux[:morceaux.index("of")]                  # « prince emmanuel of belgium » → « prince emmanuel »
            if len(court) == 2 and court[1].isalpha() and court[1] not in MOTS_DE_CHOSE and court[1] not in MOTS_NON_NOMS:
                ajouter(" ".join(court), 1)
        reduit = sans_titre_devant(base)
        if reduit != base and _designe_une_personne(base, reduit):
            ajouter(reduit, 1)
            ajouter(forme_regnale(reduit), 1)
        else:
            reduit = base
        ajouter(sans_deuxieme_prenom(reduit), 2)
    return sorted(niveaux.items(), key=lambda fn: (fn[1], fn[0]))


def variantes_de_la_mention(mention: str) -> list[tuple[str, int]]:
    """Les formes sous lesquelles chercher une mention dans l'index, de la plus sûre à la moins sûre, avec leur niveau.

    Exemple : « king edward iv of england » → [("king edward iv of england", 0), ("edward iv of england", 1)] ; « charles joel saunders » →
    [("charles joel saunders", 0), ("charles saunders", 2)] ; « charles i duke » → [("charles i duke", 0), ("charles i", 1)].
    """
    v0 = normaliser(mention)
    if not v0:
        return []
    variantes: list[tuple[str, int]] = [(v0, 0)]
    morceaux = v0.replace(" 's", "").replace("'s", "").split(" ")
    while len(morceaux) > 1 and morceaux[0] in TITRES_CIVILS:      # « general lord frederick cavendish » → « lord frederick cavendish »
        morceaux = morceaux[1:]
    v1 = sans_titre_derriere(sans_titre_devant(" ".join(morceaux)))
    # « prince max » ne donne pas « max » (un mot seul désigne n'importe qui) ; « saint lawrence river », « prince edward island » ne perdent pas leur
    # titre : ce qui reste est un lieu, pas une personne
    if v1 != v0 and " " in v1 and v1.split(" ")[0] not in MOTS_OUTILS_EN_TETE and not any(m in MOTS_DE_CHOSE for m in v1.split(" ")):
        variantes.append((v1, 1))
    v2 = sans_deuxieme_prenom(v1)
    if v2 and v2 not in (v0, v1):
        variantes.append((v2, 2))
    return variantes


# ──────────────────────────────────────── 2. l'index ────────────────────────────────────────

def _bloc(chaines: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Des chaînes → un bloc d'octets utf-8 et ses décalages (`pos[i]:pos[i+1]` est la i-ème chaîne) : la forme compacte et mmap-able."""
    octets = [c.encode("utf-8") for c in chaines]
    pos = np.zeros(len(octets) + 1, dtype=np.int64)
    if octets:
        pos[1:] = np.cumsum([len(o) for o in octets])
    return np.frombuffer(b"".join(octets), dtype=np.uint8), pos


class Index:
    """L'index des articles : forme → (forme canonique, niveau), et forme canonique → titre.

    Exemple : `Index.construire(["Edward IV of England", "Charles Saunders (director)", "Charles Saunders (footballer)"])` : `chercher("edward
    iv")` → `[(0, 1)]` (la canonique 0, par une forme de niveau 1) ; `canonique(0)` → « edward iv of england » ; `titre(0)` → « Edward IV of
    England » ; `chercher("charles saunders")` → `[(1, 0)]` — les deux Charles Saunders sont UNE canonique, celle de la base.
    Ce qu'il porte : `formes` (bloc trié par octets) et `formes_pos` ; pour la i-ème forme, ses cibles `cibles[debut[i]:debut[i+1]]` et leurs
    niveaux ; `canoniques` (bloc) ; `canon_titre` (bloc : le premier titre de chaque canonique, dans l'ordre du fichier).
    """

    def __init__(self, formes: np.ndarray, formes_pos: np.ndarray, debut: np.ndarray, cibles: np.ndarray, niveaux: np.ndarray,
                 canoniques: np.ndarray, canoniques_pos: np.ndarray, titres: np.ndarray, titres_pos: np.ndarray,
                 nus: np.ndarray | None = None) -> None:
        self.formes, self.formes_pos, self.debut, self.cibles, self.niveaux = formes, formes_pos, debut, cibles, niveaux
        self.canoniques, self.canoniques_pos, self.titres, self.titres_pos = canoniques, canoniques_pos, titres, titres_pos
        # nus[c] = 1 si la canonique c a au moins un titre SANS parenthèse (« Edward IV of England ») ; 0 si tous ses titres en ont une
        # (« Edward IV (play) » : le nom désigne d'abord autre chose, que l'index n'a pas) ; absent dans un index ancien → tous nus
        self.nus = nus if nus is not None else np.ones(len(canoniques_pos) - 1, dtype=np.int8)
        self.monde: Index | None = None
        self.n_formes = len(formes_pos) - 1
        self.cache: dict[str, list[tuple[int, int]]] = {}

    def poser_monde(self, titres: Iterable[str] | "Index") -> None:
        """Le « monde » : l'index d'un corpus plus large (les 6,4 M de titres de Wikipédia), posé sur l'index du corpus ingéré. Il sert à voir
        qu'une mention est ambiguë même quand le corpus ingéré n'a qu'un candidat : « richard ii » dans le corpus ne mène qu'à « Richard II,
        Duke of Normandy », mais le monde a aussi « Richard II of England » — la mention n'est pas rattachée (`monde_ambigu`)."""
        self.monde = titres if isinstance(titres, Index) else Index.construire(titres, niveau_max=NIVEAU_HOMONYME)

    def monde_ambigu(self, forme: str, canonique: str) -> str | None:
        """Le monde connaît-il, pour `forme`, un article autre que `canonique` ? Rend le nom de cet autre article, ou `None`.

        Ce qu'elle fait : les candidats du monde pour la forme, aux niveaux 0, 1 (exact, coupure à la virgule, régnal, sans titre de personne) et
        3 (la coupure qui perdrait un ordinal : « John Grey, 1st Baron Grey of Codnor » pour « john grey ») ;
        un titre entre parenthèses (« Edward IV (play) ») ne compte pas : la parenthèse dit que le nom désigne d'abord autre chose. S'il reste une
        canonique différente de `canonique`, c'est elle. Sans monde posé : `None`.
        """
        if self.monde is None:
            return None
        formes = [forme]
        reduit = sans_titre_devant(forme)
        if reduit != forme and " " in reduit:
            formes.append(reduit)      # « sir james douglas » : le monde a « James Douglas, Lord of Douglas »
        for f in formes:
            regnal = NUMERAL_REGNAL.match(f.split(" ")[-1]) is not None
            for c, n in self.monde.chercher(f):
                if n == 2:
                    continue
                titre = self.monde.titre(c)
                if not self.monde.nu(c):
                    if "disambiguation" in titre.lower():
                        return titre                           # « Patrick Stewart (disambiguation) » : le nom désigne plusieurs articles
                    if regnal:
                        continue                               # « Edward IV (play) » : une œuvre sur la personne, pas un homonyme
                autre = self.monde.canonique(c)
                if autre != canonique:
                    return autre
        return None

    @classmethod
    def construire(cls, titres: Iterable[str], niveau_max: int = NIVEAU_HOMONYME) -> "Index":
        """Depuis les titres (un par article, dans l'ordre du corpus) : toutes leurs formes (`formes_du_titre`), triées ; par forme, les
        canoniques distinctes au meilleur niveau. 384 857 titres (2wiki-tout) → 1,5 s ; 6 407 814 (Wikipédia) → mesuré par `--construire`."""
        canon_id: dict[str, int] = {}
        canon_titres: list[str] = []
        nus: list[int] = []
        entrees: list[tuple[bytes, int, int]] = []
        for titre in titres:
            titre = titre.strip()
            if not titre:
                continue
            formes = formes_du_titre(titre)
            if not formes:
                continue
            canonique = formes[0][0]            # le niveau 0 est trié en tête
            nu = 0 if re.search(r"\)\s*$", titre) else 1
            c = canon_id.get(canonique)
            if c is None:
                c = canon_id[canonique] = len(canon_titres)
                canon_titres.append(titre)
                nus.append(nu)
            elif nu and not nus[c]:
                nus[c] = 1
                canon_titres[c] = titre         # le titre nu représente la canonique (« Edward VII » plutôt que « Edward VII (album) »)
            for forme, niveau in formes:
                if niveau <= niveau_max:
                    entrees.append((forme.encode("utf-8"), c, niveau))
        entrees.sort()
        formes_octets: list[bytes] = []
        debut = [0]
        cibles: list[int] = []
        niveaux: list[int] = []
        derniere: bytes | None = None
        vus: dict[int, int] = {}
        for forme, c, niveau in entrees:
            if forme != derniere:
                if derniere is not None:
                    for cc, nn in vus.items():
                        cibles.append(cc)
                        niveaux.append(nn)
                    debut.append(len(cibles))
                formes_octets.append(forme)
                derniere = forme
                vus = {}
            if c not in vus or vus[c] > niveau:
                vus[c] = niveau
        if derniere is not None:
            for cc, nn in vus.items():
                cibles.append(cc)
                niveaux.append(nn)
            debut.append(len(cibles))
        pos = np.zeros(len(formes_octets) + 1, dtype=np.int64)
        if formes_octets:
            pos[1:] = np.cumsum([len(o) for o in formes_octets])
        canoniques, canoniques_pos = _bloc(list(canon_id))
        titres_bloc, titres_pos = _bloc(canon_titres)
        return cls(np.frombuffer(b"".join(formes_octets), dtype=np.uint8), pos, np.asarray(debut, dtype=np.int64),
                   np.asarray(cibles, dtype=np.int32), np.asarray(niveaux, dtype=np.int8), canoniques, canoniques_pos, titres_bloc, titres_pos,
                   np.asarray(nus, dtype=np.int8))

    CHAMPS = ("formes", "formes_pos", "debut", "cibles", "niveaux", "canoniques", "canoniques_pos", "titres", "titres_pos", "nus")

    def sauver(self, dossier: Path) -> None:
        """Un fichier `.npy` par tableau dans `dossier` (écrit dans un dossier provisoire renommé à la fin : un dossier présent est complet)."""
        provisoire = dossier.with_name(dossier.name + ".partiel")
        if provisoire.exists():
            import shutil
            shutil.rmtree(provisoire)
        provisoire.mkdir(parents=True, exist_ok=True)
        for champ in self.CHAMPS:
            np.save(provisoire / f"{champ}.npy", getattr(self, champ))
        if self.monde is not None:
            self.monde.sauver(provisoire / "monde")
        if dossier.exists():
            import shutil
            shutil.rmtree(dossier)
        provisoire.rename(dossier)

    @classmethod
    def charger(cls, dossier: Path) -> "Index":
        """Les tableaux relus par mmap (rien n'est copié en mémoire : les processus ouvriers partagent les mêmes pages)."""
        index = cls(*(np.load(dossier / f"{champ}.npy", mmap_mode="r") for champ in cls.CHAMPS))
        if (dossier / "monde" / "formes.npy").exists():
            index.monde = cls.charger(dossier / "monde")
        return index

    def __len__(self) -> int:
        return len(self.canoniques_pos) - 1

    def _forme(self, i: int) -> bytes:
        return self.formes[self.formes_pos[i]:self.formes_pos[i + 1]].tobytes()

    def chercher(self, forme: str) -> list[tuple[int, int]]:
        """Les (canonique, niveau) d'une forme, ou `[]` : une recherche dichotomique dans le bloc trié (23 comparaisons pour 6 M de formes)."""
        if forme in self.cache:
            return self.cache[forme]
        cle = forme.encode("utf-8")
        bas, haut = 0, self.n_formes
        resultat: list[tuple[int, int]] = []
        while bas < haut:
            milieu = (bas + haut) // 2
            f = self._forme(milieu)
            if f < cle:
                bas = milieu + 1
            elif f > cle:
                haut = milieu
            else:
                a, b = int(self.debut[milieu]), int(self.debut[milieu + 1])
                resultat = [(int(c), int(n)) for c, n in zip(self.cibles[a:b], self.niveaux[a:b])]
                break
        if len(self.cache) < 200_000:
            self.cache[forme] = resultat
        return resultat

    def canonique(self, c: int) -> str:
        return self.canoniques[self.canoniques_pos[c]:self.canoniques_pos[c + 1]].tobytes().decode("utf-8")

    def titre(self, c: int) -> str:
        return self.titres[self.titres_pos[c]:self.titres_pos[c + 1]].tobytes().decode("utf-8")

    def homonyme_connu(self, forme: str, canonique: str) -> str | None:
        """L'index lui-même connaît-il, au niveau des homonymes (`NIVEAU_HOMONYME`), un autre article pour `forme` ? Rend son titre, ou `None`.

        À quoi ça sert : « sir john grey » → « john grey » trouvait l'article « John Grey » ; mais « John Grey, 1st Baron Grey of Codnor » et d'autres
        John Grey existent, et le père d'Edmund Grey, 1st Earl of Kent est l'un d'eux (compose répondait sa date de mort à lui : 1459 au lieu de 1439).
        Exemple : index de « John Grey » et « John Grey, 1st Baron Grey of Codnor » : `homonyme_connu("john grey", "john grey")` → le titre du baron."""
        for c, n in self.chercher(forme):
            if n == NIVEAU_HOMONYME and self.canonique(c) != canonique:
                return self.titre(c)
        return None

    def nu(self, c: int) -> bool:
        """Vrai si la canonique a un titre sans parenthèse (voir `nus`)."""
        return bool(self.nus[c])

    def est_canonique(self, forme: str) -> bool:
        """Vrai si `forme` est exactement la forme canonique d'un article (niveau 0) : « edward iv of england » oui, « king edward iv of england » non."""
        return any(n == 0 and self.canonique(c) == forme for c, n in self.chercher(forme))

    def formes_de(self, canonique: str) -> set[str]:
        """Toutes les formes de l'index qui mènent à cette canonique — par les formes du titre (pas un parcours de l'index)."""
        cibles = self.chercher(canonique)
        return {f for c, _ in cibles if self.canonique(c) == canonique for f, _ in formes_du_titre(self.titre(c))}


# ─────────────────────────────────── 3. rattacher une mention ───────────────────────────────────

@dataclass
class Rattachement:
    """Le résultat détaillé d'un rattachement : le titre et sa canonique, la variante de la mention qui a trouvé (et son niveau), le niveau
    de la forme dans l'index, ou la cause de l'échec (« inconnue », « ambiguë : a | b », « un seul mot »)."""
    mention: str
    titre: str | None
    canonique: str | None
    variante: str | None = None
    niveau_mention: int = -1
    niveau_index: int = -1
    cause: str = ""

    @property
    def change(self) -> bool:
        return self.canonique is not None and self.canonique != normaliser(self.mention)


# les particules de NOM (« humphrey i de bohun », « charles de rohan ») — pas « of » : « grand prize of the danish academy », « part iv of the
# albanian constitution », « aryan brotherhood of texas » ne sont pas la suite d'un nom de personne
PARTICULES = {"de", "von", "van", "der", "den", "da", "di", "du", "del", "della", "le", "la", "d'", "af", "zu", "y"}


def _titre_de_lieu(titre: str) -> bool:
    """« Falmouth, Cornwall », « Plainfield, New Jersey » : une virgule dont la suite n'est pas un titre apposé ni un ordinal — un lieu (ou une œuvre),
    pas une personne. « Siemowit III, Duke of Masovia » : non."""
    sans_parenthese = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    if "," not in sans_parenthese:
        return False
    apres = normaliser(sans_parenthese.split(",", 1)[1])
    premier = apres.split(" ")[0] if apres else ""
    return not (premier in TITRES_APPOSES or ORDINAL.match(premier))


def _partie_du_titre(variante: str, canonique: str) -> bool:
    """« johann christoph » dans l'article « Johann Christoph Bach », « humphrey i » dans « Humphrey I de Bohun », « robert cullen » dans « Robert
    Cullen, Lord Cullen » : la mention (deux mots au moins, dont un qui n'est pas un titre) est un PRÉFIXE du titre, et ce qui suit est la
    suite d'une désignation de personne — un titre, une particule, ou un seul mot (le nom de famille) derrière trois mots au
    moins. « kansas city » n'est pas « Kansas City Stomp », « sherlock holmes » n'est pas « Tom and Jerry Meet Sherlock Holmes » ; et jamais quand
    ce qui suit est un ordinal, un numéral ou une marque de génération : « stephen moore » n'est pas « Stephen Moore, 1st Earl Mount Cashell »
    (son père s'appelle aussi Stephen Moore), « alexandre berthier » n'est pas « Alexandre Berthier, 3rd Prince of Wagram »."""
    mots_v, mots_c = variante.split(" "), canonique.split(" ")
    if len(mots_v) < 2 or len(mots_c) <= len(mots_v) or mots_c[:len(mots_v)] != mots_v:
        return False
    if not any(m not in TITRES_DEVANT and not NUMERAL_REGNAL.match(m) for m in mots_v):
        return False
    reste = mots_c[len(mots_v):]
    suivant = reste[0]
    if marque_de_generation(reste):
        return False                                    # « john smith » n'est pas « John Smith Jr. » : le père porte le même nom
    if suivant in TITRES_APPOSES - {"saint", "st.", "st", "holy"} or suivant in PARTICULES:
        return True
    if re.fullmatch(r"[ivxl]{1,5}", suivant) or ORDINAL.match(suivant):
        return False                                    # « humphrey » n'est pas « Humphrey I de Bohun » : le numéral manque à la mention
    # « johann christoph [bach] », « thomas pierre joseph [taschereau] » ; pas « jawani phir nahi ani [2] », « kansas city [stomp] », « william s.
    # burroughs [bibliography] »
    return (len(reste) == 1 and reste[0].isalpha() and reste[0] not in MOTS_DE_CHOSE and reste[0] not in MOTS_NON_NOMS
            and not any(m in MOTS_NON_NOMS or m in MOTS_DE_CHOSE or not m.isalpha() for m in mots_v))


def rattacher_detail(mention: str, index: Index, contexte: str | None = None) -> Rattachement:
    """`rattacher`, avec le détail (voir `Rattachement`). `contexte` est le titre de l'article courant.

    Ordre : une mention qui est l'une des formes de l'article courant est l'article courant (c'est le `alias` que `ramener_sujet_au_titre`
    pose déjà pour le sujet, étendu à toute mention de l'article) ; puis, pour chaque variante de la mention (`variantes_de_la_mention`), les
    candidats de l'index au meilleur niveau : un seul → lui ; plusieurs → l'article courant s'il en fait partie, sinon on s'arrête (« ambiguë »,
    rien n'est rattaché) ; une mention d'un seul mot n'est cherchée que telle quelle au niveau 0 (« paris » → « Paris » : rien ne change).
    """
    variantes = variantes_de_la_mention(mention)
    if not variantes or est_date(mention) or variantes[0][0].startswith("d:"):
        return Rattachement(mention, None, None, cause="pas un nom")
    un_mot = " " not in variantes[0][0]
    # « st. mary », « st john of jerusalem » : une église, un ordre, une école portent le nom du saint — la mention d'un saint n'est rattachée que
    # par sa forme exacte, comme un mot seul
    if variantes[0][0].split(" ")[0] in ("saint", "st.", "st"):
        un_mot = True
    canon_courant = forme_du_titre(contexte) if contexte else None
    formes_courant = {f for f, n in formes_du_titre(contexte) if n <= 1} if contexte else set()   # pas le niveau 2 : « star wars » n'est pas « Star Wars: Clone Wars »
    # la variante de la mention qui est exactement un titre (niveau 0) vaut mieux qu'une forme dérivée d'un autre titre : « sir philip hoby » →
    # « Philip Hoby » (le titre nu) avant « Sir Philip Hoby, 5th Baronet » (la coupure à la virgule)
    for niveau_index_max in (0, 1, 2):
      for variante, niveau_mention in variantes:
          if un_mot and niveau_mention > 0:
              break
          if canon_courant and not un_mot and (variante in formes_courant or _partie_du_titre(variante, canon_courant)):
              return Rattachement(mention, contexte, canon_courant, variante, niveau_mention, 0 if variante == canon_courant else 1)
          candidats = [(c, n) for c, n in index.chercher(variante) if n <= niveau_index_max]
          if candidats and NUMERAL_REGNAL.match(variante.split(" ")[-1]):
              # « edward iv » dans l'index de Wikipédia : « Edward IV (play) » (niveau 0, sans titre nu) et « Edward IV of England » (niveau 1) — la
              # parenthèse dit que le nom désigne d'abord autre chose : le roi ; une page « (disambiguation) » dit qu'il en désigne plusieurs
              if any(n == 0 and not index.nu(c) and "disambiguation" in index.titre(c).lower() for c, n in candidats):
                  return Rattachement(mention, None, None, variante, niveau_mention, 0, "ambiguë : page d'homonymie")
              candidats = [(c, n) for c, n in candidats if not (n == 0 and not index.nu(c))]
          if not candidats:
              continue
          meilleur = min(n for _, n in candidats)
          if un_mot and meilleur > 0:
              return Rattachement(mention, None, None, variante, niveau_mention, meilleur, "un seul mot")
          retenus = sorted({c for c, n in candidats if n == meilleur})
          if len(retenus) > 1 and canon_courant is not None:
              retenus = [c for c in retenus if index.canonique(c) == canon_courant] or retenus
          if len(retenus) == 1:
              c = retenus[0]
              canonique = index.canonique(c)
              if niveau_mention > 0 and meilleur > 0:
                  sexe_mention, sexe_titre = _sexe_du_titre(normaliser(mention)), _sexe_du_titre(forme_du_titre(index.titre(c)))
                  if sexe_mention and sexe_titre and sexe_mention != sexe_titre:
                      return Rattachement(mention, None, None, variante, niveau_mention, meilleur, f"autre sexe : {index.titre(c)}")
              if niveau_mention > 0 and _titre_de_lieu(index.titre(c)):
                  return Rattachement(mention, None, None, variante, niveau_mention, meilleur, f"un lieu : {index.titre(c)}")
              if canonique != canon_courant:
                  # vers un AUTRE article : jamais par un deuxième prénom retiré (« frank baden powell » n'est pas « Frank Powell ») ; un titre entre
                  # parenthèses (« Richard Cayley (Royal Navy officer) ») n'est atteint que par la mention exacte — la parenthèse dit qu'il y a d'autres
                  # Richard Cayley ; et jamais quand le monde connaît un autre article pour cette forme (« richard ii » : Richard II of England)
                  if niveau_mention > 1 or meilleur > 1:
                      return Rattachement(mention, None, None, variante, niveau_mention, meilleur, "deuxième prénom hors de l'article")
                  if (niveau_mention > 0 or meilleur > 0) and re.search(r"\)\s*$", index.titre(c)):
                      return Rattachement(mention, None, None, variante, niveau_mention, meilleur, f"titre désambiguïsé : {index.titre(c)}")
                  autre = ((index.homonyme_connu(variante, canonique) if niveau_mention > 0 or meilleur > 0 else None)
                           or index.monde_ambigu(variante, canonique))
                  if autre is not None:
                      return Rattachement(mention, None, None, variante, niveau_mention, meilleur, f"homonyme dans le monde : {autre}")
              return Rattachement(mention, index.titre(c), canonique, variante, niveau_mention, meilleur)
          noms = " | ".join(index.canonique(c) for c in retenus[:4])
          return Rattachement(mention, None, None, variante, niveau_mention, meilleur, f"ambiguë : {noms}")
    return Rattachement(mention, None, None, cause="inconnue")


def rattacher(mention: str, index: Index, contexte: str | None = None) -> str | None:
    """Le titre de l'article qu'une mention désigne, ou `None`.

    Exemple (index des titres de 2wiki-tout, article courant « Richard of Shrewsbury, Duke of York ») : « king edward iv of england » → « Edward
    IV of England » ; « edward iv » → « Edward IV of England » ; « charles joel saunders » → « Charles Saunders (director) » ; « philip ii » →
    `None` (Philip II of Spain, of France, of Macedon : ambiguë) ; « paris » → « Paris ».
    """
    return rattacher_detail(mention, index, contexte).titre


# ─────────────────────────────── 4. dans l'ingestion : le document ───────────────────────────────

_INDEX_COURANT: dict[str, object] = {}
STATISTIQUES: Counter = Counter()        # remplies par `rattacher_document` dans le processus courant (pour `--mesurer`)
JOURNAL: list[dict] | None = None        # si une liste est posée ici, chaque rattachement y est écrit (pour l'échantillon à lire)


def index_courant() -> Index | None:
    """L'index de l'ingestion, chargé une fois par processus : `CORTEX_IDENTITE` (un dossier, ou « sans »), sinon `INDEX_PAR_DEFAUT` s'il
    existe, sinon `None` (l'ingestion se fait sans identité)."""
    if "index" not in _INDEX_COURANT:
        choix = os.environ.get(VARIABLE_INDEX, "")
        if choix.lower() == "sans":
            _INDEX_COURANT["index"] = None
        else:
            dossier = Path(choix) if choix else INDEX_PAR_DEFAUT
            _INDEX_COURANT["index"] = Index.charger(dossier) if (dossier / "formes.npy").exists() else None
            if choix and _INDEX_COURANT["index"] is None:
                raise FileNotFoundError(f"{VARIABLE_INDEX}={choix} : pas d'index dans ce dossier (lancer identite.py --construire)")
    return _INDEX_COURANT["index"]  # type: ignore[return-value]


def utiliser_index(index: Index | None) -> None:
    """Impose l'index du processus courant (tests, mesures) ; `None` = sans identité."""
    _INDEX_COURANT["index"] = index


class avec_index:
    """`with avec_index(index): …` : l'index imposé le temps du bloc, puis l'état d'avant rendu (les tests ne changent pas l'index de
    l'ingestion des autres tests)."""

    def __init__(self, index: Index | None) -> None:
        self.index = index

    def __enter__(self) -> Index | None:
        self.avant = dict(_INDEX_COURANT)
        _INDEX_COURANT["index"] = self.index
        return self.index

    def __exit__(self, *exc) -> None:
        _INDEX_COURANT.clear()
        _INDEX_COURANT.update(self.avant)


def _ajout_neutre(longue: str, mots_courte: set[str]) -> bool:
    """La désignation `longue` n'ajoute-t-elle à la courte que des titres et des mots outils ? « edward iv of england king of england » sur
    « edward iv of england » : oui (« king », « of », « england » déjà là) ; « john grey 1st baron grey of codnor » sur « john grey » : non — l'ordinal
    distingue une personne (le père de quelqu'un s'appelle aussi John Grey) ; « john grey earl of tankerville » : non (« tankerville » est un nom)."""
    for m in longue.split(" "):
        if m in mots_courte:
            continue
        if ORDINAL.match(m) or NUMERAL_REGNAL.match(m) or m in GENERATIONS:
            return False
        if m not in TITRES_DEVANT and m not in TITRES_DERRIERE and m not in TITRES_APPOSES and m not in MOTS_OUTILS_EN_TETE:
            return False
    return True


def canonique_connue(formes: list[str]) -> str | None:
    """Parmi les désignations d'une personne, celle qui est exactement la forme canonique d'un article de l'index courant, quand les désignations
    plus longues ne lui ajoutent que des titres et des mots outils (`_ajout_neutre`) ; `None` sans index, ou si aucune ne convient.

    À quoi ça sert : la règle de parenté choisissait la désignation la plus longue (« edward iv of england king of england », l'apposition absorbée)
    pendant que l'identité avait posé « edward iv of england » ; deux événements `parent` vers deux nœuds pour le même père. Avec cette fonction, la
    règle écrit vers la canonique de l'article et met les autres formes en alias.
    Exemple : `canonique_connue(["edward iv of england king of england", "edward iv of england", "edward iv"])` → « edward iv of england » ;
    `canonique_connue(["charles x of france", "charles"])` → None (un mot seul n'est jamais choisi : « charles » est l'article d'un prénom, et
    le père de tous les Charles en devenait un seul nœud — compose 487 → 519 réponses fausses, « ambigu : father » 63 → 72, mesuré le
    26 octobre 2026) ; `canonique_connue(["john grey
    1st baron grey of codnor", "john grey"])` → None (l'ordinal se perdrait) ; `canonique_connue(["sir john grey", "john grey"])` → None quand
    l'index ou le monde connaît d'autres John Grey.
    Ce qu'elle fait : les désignations de deux mots au moins, des plus longues aux plus courtes ; la première qui est une canonique de l'index
    (niveau 0) et que toutes les désignations plus longues n'étendent que de titres.
    """
    index = index_courant()
    if index is None:
        return None
    normales = [(f, normaliser(f)) for f in formes if f]
    for forme, normale in sorted(normales, key=lambda fn: (-len(fn[1].split(" ")), -len(fn[1]))):
        if " " not in normale or not index.est_canonique(normale):
            continue
        mots = set(normale.split(" "))
        plus_longues = [autre for _, autre in normales if len(autre.split(" ")) > len(mots)]
        if not all(_ajout_neutre(autre, mots) for autre in plus_longues):
            continue
        # une forme plus courte que la désignation lue n'est prise que si le nom ne désigne qu'un article : « sir john grey » ne devient pas
        # « john grey » (l'article « John Grey » ; mais « John Grey, 1st Baron Grey of Codnor » existe, et le père d'Edmund Grey est un autre)
        if plus_longues and (index.homonyme_connu(normale, normale) or index.monde_ambigu(normale, normale)):
            continue
        return forme
    return None


def _etendues(mots: list[Mot]) -> Iterator[list[int]]:
    """Les suites de positions à rattacher, les plus longues d'abord pour chaque départ : « king edward iv » + « of » + « england » (+ « of » +
    …), puis le nom propre seul. Un nom propre : catégorie PROPN, pas une date."""
    n = len(mots)
    for i, m in enumerate(mots):
        if m.categorie != "PROPN" or est_date(m.base) or not m.base:
            continue
        chaine = [i]
        k = i
        while k + 2 < n and mots[k + 1].base == "of" and mots[k + 1].categorie == "ADP" and mots[k + 2].categorie == "PROPN" \
                and not est_date(mots[k + 2].base) and len(chaine) < 5:
            chaine += [k + 1, k + 2]
            k += 2
        while len(chaine) > 1:
            yield list(chaine)
            chaine = chaine[:-2]
        yield [i]


def _recomposer(mots: list[Mot], groupes: list[tuple[list[int], str, str | None]]) -> list[Mot]:
    """Recolle la phrase après les rattachements : chaque groupe `(positions contiguës, base canonique, titre devant ou None)` devient UN mot
    PROPN de base canonique, précédé, si un titre de personne a été retiré de la mention, d'un mot NOUN `compound` qui le porte.

    Exemple : [the, son, of, `king edward iv`, of, `england`, and, …] avec le groupe ([3, 4, 5], "edward iv of england", "king") → [the, son, of,
    `king`(NOUN, compound → edward iv of england), `edward iv of england`(PROPN, pobj → of), and, …]. Le mot « king » reste lisible par la règle
    de parenté (`parente._titre_devant` : le sexe du parent), sans être dans la graphie du nœud.
    Ce qu'elle fait : la tête d'un groupe est son membre dont le gouverneur est hors du groupe (sinon le premier) : le mot fusionné prend sa
    relation, son gouverneur, sa forme écrite et son préfixe ; tout gouverneur qui pointait dans un groupe pointe sur le mot fusionné ; les
    positions sont renumérotées (comme `entites._refaire_indices`, qui ne sait pas insérer un mot).
    """
    groupe_de: dict[int, int] = {p: g for g, (positions, _, _) in enumerate(groupes) for p in positions}
    plan: list[tuple[str, int]] = []           # ("mot", position d'origine) | ("titre", groupe) | ("nom", groupe)
    reindex: dict[int, int] = {}
    i = 0
    while i < len(mots):
        g = groupe_de.get(i)
        if g is None:
            reindex[i] = len(plan)
            plan.append(("mot", i))
            i += 1
            continue
        positions, _, titre_devant = groupes[g]
        if titre_devant:
            plan.append(("titre", g))
        for p in positions:
            reindex[p] = len(plan)
        plan.append(("nom", g))
        i = positions[-1] + 1

    def nouveau_gouverneur(ancien: int) -> int:
        return reindex.get(ancien, -1) if ancien >= 0 else -1

    sortie: list[Mot] = []
    for genre, x in plan:
        if genre == "mot":
            m = mots[x]
            sortie.append(Mot(forme=m.forme, base=m.base, categorie=m.categorie, relation=m.relation, gouverneur=nouveau_gouverneur(m.gouverneur),
                              traits=m.traits, prefixe=m.prefixe))
        elif genre == "titre":
            positions, _, titre_devant = groupes[x]
            sortie.append(Mot(forme=titre_devant, base=titre_devant, categorie="NOUN", relation="compound", gouverneur=reindex[positions[0]],
                              traits="", prefixe=""))
        else:
            positions, canonique, _ = groupes[x]
            libres = [p for p in positions if not (positions[0] <= mots[p].gouverneur <= positions[-1])]
            tete = mots[libres[0] if libres else positions[0]]
            sortie.append(Mot(forme=tete.forme, base=canonique, categorie="PROPN", relation=tete.relation, gouverneur=nouveau_gouverneur(tete.gouverneur),
                              traits=tete.traits, prefixe=mots[positions[0]].prefixe or tete.prefixe))
    return sortie


def suite_incomplete(mots: list[Mot], positions: list[int]) -> bool:
    """La mention s'arrête-t-elle avant la fin de la désignation ? « walter aston [1st lord aston of forfar] », « countess matilda [i of
    boulogne] », « frederick magnus count [of solms-laubach] », « richard neville [earl of warwick] », « pieter brueghel [the elder] » : le mot qui
    suit est une marque de génération, un ordinal, un numéral romain, un titre, ou un « of » suivi d'un nom propre. Rattacher la mention tronquée donnerait un autre homme du même nom (le père du 2e lord
    est le 1er) : on la laisse à la règle de parenté, qui lit la désignation entière."""
    s = positions[-1] + 1
    if s >= len(mots):
        return False
    suivant = mots[s].base.split(" ")[0]
    if marque_de_generation([suivant] + ([mots[s + 1].base] if s + 1 < len(mots) else [])):
        return True                                    # « pieter brueghel [the elder] », « john smith [jr.] »
    if ORDINAL.match(suivant) or NUMERAL_REGNAL.match(suivant) and suivant not in ("i",) or suivant in TITRES_DERRIERE or suivant in TITRES_DEVANT:
        return True
    if suivant == "i" and mots[s].categorie in ("PROPN", "NUM", "X", "ADJ"):   # « matilda i » : le « i » pronom est un PRON
        return True
    return suivant == "of" and s + 1 < len(mots) and mots[s + 1].categorie == "PROPN"


def mention_de_parent(mots: list[Mot], positions: list[int]) -> bool:
    """La mention complète-t-elle un mot de parenté ? « John Drew Barrymore's father [John Barrymore] », « the cousin of [Sir Paul Methuen] »,
    « the son of [Edward IV] » : le mot juste avant, ou le mot avant un « of » qui précède, ou le gouverneur de la tête, est dans `MOTS_PARENTE`.
    Une telle mention est un parent du sujet, pas l'article lui-même, même si elle porte le même nom."""
    d = positions[0]
    if d > 0 and mots[d - 1].base.split(" ")[-1] in MOTS_PARENTE:
        return True
    if d > 1 and mots[d - 1].base == "of" and mots[d - 2].base.split(" ")[-1] in MOTS_PARENTE:
        return True
    if d > 0 and mots[d - 1].base == "to" and any(mots[k].base in ("bear", "born") for k in range(max(0, d - 4), d)):
        return True                                    # « born to Edmund S. Newell and Sarah » : les parents
    for p in positions:
        if mots[p].relation == "poss":          # « selim ii 's brother » : la mention est le sujet, le parent est l'autre
            return False
        g = mots[p].gouverneur
        for _ in range(4):
            if not (0 <= g < len(mots)) or g in positions:
                break
            if mots[g].base.split(" ")[-1] in MOTS_PARENTE:
                return True
            if g > 0 and mots[g - 1].base.split(" ")[-1] in MOTS_PARENTE and mots[g].categorie == "PROPN":   # « son Jean-François and Jean-Charles »
                return True
            g = mots[g].gouverneur
    return False


def rattacher_document(mots: list[Mot], titre: str | None, operations: list[tuple] | None = None,
                       index: Index | None = None) -> list[Mot]:
    """Chaque nom propre du document rattaché à un titre prend pour base la forme canonique du titre ; sa graphie d'origine devient un alias.

    Exemple (titre « Richard of Shrewsbury, Duke of York ») : [richard of shrewsbury duke of york, be, the, son, of, `king edward iv`, of, `england`]
    → [richard of shrewsbury duke of york, be, the, son, of, `king`, `edward iv of england`] et `operations` reçoit `("lien", "edward iv of england",
    "alias", "king edward iv of england")`. La règle de parenté lit ensuite `parent{enfant: richard…, pere: edward iv of england}` (le sexe par le
    mot « king » gardé devant) : le père est le nœud qui porte sa biographie.
    Ce qu'elle fait : sans index (`index_courant()` rend `None`), rend `mots` tel quel. Sinon, pour chaque suite candidate (`_etendues`), la
    mention est la suite des bases ; `rattacher_detail` avec le titre courant pour contexte ; une suite de plusieurs mots n'est fusionnée que
    par un rattachement sûr (mention et index de niveau ≤ 1) ; le titre de personne retiré de la mention (« king ») reste un mot devant le nom
    (`_recomposer`). Un alias par graphie et par document, si la graphie a une forme utile et diffère de la canonique.
    """
    if index is None:
        index = index_courant()
    if index is None or not mots:
        return mots
    groupes: list[tuple[list[int], str, str | None]] = []
    traites: set[int] = set()
    alias_vus: set[tuple[str, str]] = set()
    for positions in _etendues(mots):
        if any(p in traites for p in positions):
            continue
        mention = " ".join(mots[p].base for p in positions)
        STATISTIQUES["mentions"] += 1
        if suite_incomplete(mots, positions):
            STATISTIQUES["suite incomplète"] += 1
            continue
        r = rattacher_detail(mention, index, None if mention_de_parent(mots, positions) else titre)
        if r.canonique is None:
            STATISTIQUES["non rattachées"] += 1
            STATISTIQUES[f"cause : {r.cause.split(' :')[0]}"] += 1
            if JOURNAL is not None and len(positions) == 1:
                JOURNAL.append({"titre": titre, "mention": mention, "canonique": None, "cause": r.cause,
                                "phrase": " ".join(m.base for m in mots[max(0, positions[0] - 8):positions[-1] + 9])})
            continue
        if len(positions) > 1 and (r.niveau_mention > 1 or r.niveau_index > 1):
            STATISTIQUES["suite non fusionnée (niveau 2)"] += 1
            continue
        traites.update(positions)
        if not r.change:
            STATISTIQUES["déjà canoniques"] += 1
            if len(positions) == 1:
                continue
            titre_devant = None
        else:
            STATISTIQUES["rattachées"] += 1
            STATISTIQUES[f"niveau {r.niveau_mention}/{r.niveau_index}"] += 1
            if JOURNAL is not None:
                JOURNAL.append({"titre": titre, "mention": mention, "canonique": r.canonique, "titre_cible": r.titre,
                                "niveau": f"{r.niveau_mention}/{r.niveau_index}",
                                "phrase": " ".join(m.base for m in mots[max(0, positions[0] - 8):positions[-1] + 9])})
            graphie = normaliser(mention)
            if operations is not None and (r.canonique, graphie) not in alias_vus and forme_utile(graphie) and graphie != r.canonique:
                alias_vus.add((r.canonique, graphie))
                operations.append(("lien", r.canonique, ROLE_ALIAS, graphie))
            # « king edward iv of england » trouvé par « edward iv of england » : « king » reste devant le nom (le sexe, pour la parenté)
            titre_devant = None
            if r.niveau_mention == 1 and r.variante and graphie.endswith(" " + r.variante):
                devant = graphie[:-len(r.variante)].strip()
                if devant and all(w in TITRES_DEVANT for w in devant.split(" ")):
                    titre_devant = devant
        groupes.append((list(positions), r.canonique, titre_devant))
    if not groupes:
        return mots
    groupes.sort(key=lambda g: g[0][0])
    return _recomposer(mots, groupes)


# ──────────────────────────────────── 5. construire, mesurer ────────────────────────────────────

def construire_index(titres_fichier: Path, sortie: Path | None = None, monde_fichier: Path | None = None,
                     plus: list[Path] | None = None) -> tuple[Index, Path, dict]:
    """Construit l'index d'un fichier de titres et le sauve dans `<nom>.identite/` à côté (ou `sortie`) ; `plus` : d'autres fichiers de titres
    ajoutés à la suite (les titres du corpus ingéré, que le dump de Wikipédia peut manquer : « Selim II », « Louis XIV ») ; `monde_fichier` (les
    titres de Wikipédia) pose le monde (`Index.poser_monde`). Rend l'index, le dossier, les mesures."""
    t0 = time.time()
    with open(titres_fichier, encoding="utf-8") as f:
        titres = [ligne.rstrip("\n") for ligne in f]
    for autre in plus or []:
        with open(autre, encoding="utf-8") as f:
            titres += [ligne.rstrip("\n") for ligne in f]
    index = Index.construire(titres)
    duree_monde = 0.0
    if monde_fichier is not None:
        t1 = time.time()
        with open(monde_fichier, encoding="utf-8") as f:
            index.poser_monde(ligne.rstrip("\n") for ligne in f)
        duree_monde = time.time() - t1
    duree_construction = time.time() - t0 - duree_monde
    dossier = sortie or titres_fichier.with_name(titres_fichier.name.replace(".titres.txt", "") + ".identite")
    t0 = time.time()
    index.sauver(dossier)
    duree_sauvegarde = time.time() - t0
    t0 = time.time()
    relu = Index.charger(dossier)
    relu.chercher("paris")
    duree_chargement = time.time() - t0
    taille = sum(f.stat().st_size for f in dossier.rglob("*.npy"))
    mesures = {"titres": len([t for t in titres if t.strip()]), "canoniques": len(index), "formes": index.n_formes,
               "monde_canoniques": len(index.monde) if index.monde is not None else 0,
               "monde_formes": index.monde.n_formes if index.monde is not None else 0, "monde_s": round(duree_monde, 1),
               "construction_s": round(duree_construction, 1), "sauvegarde_s": round(duree_sauvegarde, 1),
               "chargement_s": round(duree_chargement, 3), "taille_mo": round(taille / 1e6, 1), "dossier": str(dossier)}
    return relu, dossier, mesures


def mesurer(source: str, index: Index, n_echantillon: int = 200, graine: int = 0, parts_max: int | None = None,
            etiquette: str | None = None) -> dict:
    """Rejoue la préparation de l'ingestion sur les documents analysés d'une source et relève tous les rattachements ; écrit le journal
    (`poc/data/mesures/identite.<source>[.<etiquette>].jsonl`) et un échantillon de `n_echantillon` rattachements tirés au sort
    (`.echantillon.jsonl`), à lire un par un. `etiquette` distingue les fichiers de deux index mesurés sur la même source (« wikipedia »).
    Rend les compteurs."""
    from cortex import analyse, parallele
    from ingestion.dates import detecter_dates
    from ingestion.entites import fusionner_noms_propres, fusionner_titre, ramener_pronoms, ramener_sujet_au_titre
    global JOURNAL
    dossier_parts = DONNEES / "analyse" / source
    titres = (DONNEES / "corpus" / f"{source}.titres.txt").read_text(encoding="utf-8").split("\n")
    parts = parallele.parts_analysees(dossier_parts)
    if parts_max is not None:
        parts = parts[:parts_max]
    JOURNAL = []
    STATISTIQUES.clear()
    utiliser_index(index)
    t0 = time.time()
    n = 0
    for part in parts:
        for mots in analyse.lire_analyse(part):
            titre = titres[n] if n < len(titres) else None
            n += 1
            mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
            mots, _ = ramener_sujet_au_titre(mots, titre)
            rattacher_document(mots, titre, [])
    duree = time.time() - t0
    sortie = DONNEES / "mesures"
    sortie.mkdir(parents=True, exist_ok=True)
    nom = f"{source}.{etiquette}" if etiquette else source
    rattaches = [j for j in JOURNAL if j.get("canonique")]
    non_rattaches = [j for j in JOURNAL if not j.get("canonique")]
    with open(sortie / f"identite.{nom}.jsonl", "w", encoding="utf-8") as f:
        for j in rattaches:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    alea = random.Random(graine)
    echantillon = alea.sample(rattaches, min(n_echantillon, len(rattaches)))
    with open(sortie / f"identite.{nom}.echantillon.jsonl", "w", encoding="utf-8") as f:
        for j in echantillon:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    echantillon_non = alea.sample(non_rattaches, min(n_echantillon, len(non_rattaches)))
    with open(sortie / f"identite.{nom}.non-rattachees.jsonl", "w", encoding="utf-8") as f:
        for j in echantillon_non:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    causes = Counter(j["cause"].split(" :")[0] for j in non_rattaches)
    resultat = {"source": source, "documents": n, "duree_s": round(duree), **STATISTIQUES, "causes_non_rattachees": dict(causes),
                "journal": str(sortie / f"identite.{nom}.jsonl"), "echantillon": str(sortie / f"identite.{nom}.echantillon.jsonl")}
    JOURNAL = None
    return resultat


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--construire", type=Path, default=None, help="un fichier de titres (un par ligne) → l'index <nom>.identite/ à côté")
    p.add_argument("--sortie", type=Path, default=None, help="le dossier de l'index (défaut : à côté du fichier de titres)")
    p.add_argument("--monde", type=Path, default=None, help="un fichier de titres plus large (Wikipédia) : la garde contre les homonymes hors corpus")
    p.add_argument("--plus", type=Path, nargs="*", default=None, help="d'autres fichiers de titres ajoutés à l'index (les titres du corpus ingéré)")
    p.add_argument("--mesurer", default=None, help="une source analysée (2wiki-contextes…) : relever les rattachements et tirer un échantillon")
    p.add_argument("--index", type=Path, default=INDEX_PAR_DEFAUT, help="l'index à utiliser pour --mesurer")
    p.add_argument("--etiquette", default=None, help="un suffixe des fichiers de --mesurer (deux index sur la même source)")
    p.add_argument("--n", type=int, default=200, help="la taille de l'échantillon à lire")
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--parts-max", type=int, default=None)
    args = p.parse_args(argv)
    if args.construire:
        _, dossier, mesures = construire_index(args.construire, args.sortie, args.monde, args.plus)
        print(json.dumps(mesures, indent=2, ensure_ascii=False))
    if args.mesurer:
        index = Index.charger(args.index)
        resultat = mesurer(args.mesurer, index, args.n, args.graine, args.parts_max, args.etiquette)
        print(json.dumps(resultat, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
