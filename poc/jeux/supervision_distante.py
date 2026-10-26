#!/usr/bin/env python3
"""8.3.1 — le jeu de phrases étiquetées par supervision distante, depuis les faits de preuve de 2Wiki.

    .venv/bin/python poc/jeux/supervision_distante.py --jeu poc/data/jeux/2wiki --sortie poc/data/jeux/2wiki/supervision --processus 4

À quoi ça sert : le lecteur appris (PLAN-INTELLECT §8.3.2) est un classifieur « phrase avec deux entités marquées → relation ou
aucune ». Il lui faut des phrases étiquetées. 2Wiki en donne gratuitement : chaque question porte ses faits de preuve
(sujet, relation, objet) et les paragraphes où ils sont écrits. « Supervision distante » : on ne lit pas la phrase pour l'étiqueter,
on suppose que la phrase du paragraphe du sujet qui contient le sujet et l'objet exprime la relation. C'est faux une fois sur dix
environ (la phrase cite les deux noms sans dire la relation) : l'audit (§7.4) mesure ce bruit.

Exemple : la preuve (« Polish-Russian War », director, « Xawery Żuławski ») et la phrase « Polish-Russian War is a 2009 Polish film
directed by Xawery Żuławski. » donnent un positif : sujet [0, 18), objet [48, 63), relation director. Dans la même phrase, aucun
autre nom propre : pas de négatif. Avec « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. » et la preuve
(Xawery Żuławski, date of birth, 22 December 1971) : positif sur la date ; « Warsaw » est un autre candidat de la phrase, il n'est
dans aucun fait de preuve de 2Wiki pour ce sujet → négatif (relation « aucune »).

Ce qu'il fait : lit `train.json` puis `dev.json` en flux (le décodeur JSON par blocs : train fait 708 Mo) ; première passe, compte
les relations et retient toutes les paires (sujet, objet) connues (pour ne jamais produire un négatif qui est un fait ailleurs) ;
deuxième passe, par question et par fait de preuve, cherche dans chaque paragraphe du contexte les phrases qui contiennent le sujet
(écrit, ou un pronom he/she/it dans l'article du sujet, ou implicite — le titre — dans l'article du sujet) et l'objet (écrit, sans
parenthèse, sans titre de noblesse, nom court unique dans le paragraphe, pays par son adjectif, date sous toutes ses écritures) ;
pour chaque positif, tire au plus un négatif parmi les autres noms propres et dates de la phrase ; dédoublonne (2Wiki réutilise les
mêmes paragraphes dans des milliers de questions) ; écrit `train.jsonl`, `dev.jsonl` (jamais mélangés : dev est l'évaluation de
8.3.2) et `stats.json` (exemples par relation et par source, part des faits sans phrase par relation).

Deux filtres, posés après la lecture d'un premier échantillon de dev (§7.4) : un sujet implicite (le titre, sans nom ni pronom dans
la phrase) n'est accepté que dans la première phrase de l'article ou dans une phrase de `supporting_facts` (sinon « In 2003 Hai Yan
also produced a TV serial » devenait la date de publication d'un autre roman) ; une date reconnue par sa seule année (la preuve dit
« 7 February 2017 », la phrase « In 2017 ») n'est acceptée que dans une phrase de `supporting_facts`. Et pour les négatifs, un
candidat précédé d'un mot qui annonce une relation typée (« son of », « his mother, », « produced by », « born », une date après « ( »
ou « – », une année suivie d'un nom d'œuvre : « is a 2019 comedy film ») est écarté : c'est presque toujours un vrai fait que 2Wiki
n'a pas mis en preuve (« His mother, Consort Xu » était un négatif ; 76 % des négatifs-dates étaient l'année d'une œuvre). Et les
trois relations de pays (country of citizenship, country of origin, country) ne se lisent que dans l'article du sujet : « Zero Days
is a 2016 American documentary film directed by Alex Gibney » ne dit pas la nationalité de Gibney. Troisième lecture (audit 2) : la
nationalité par pronom hors phrase de preuve (« He was president of the Royal Society of New Zealand », 7 099 exemples, 4 faux sur 5
lus) est écartée, et un objet pris dans la suite de noms propres qui ouvre la phrase quand le sujet est sous-entendu (« Michael
Joseph Jackson » → père « Joseph Jackson », 89 exemples, tous faux) aussi.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import random
import re
import sys
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Iterator

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.dates import analyser_date_texte  # noqa: E402
from ingestion.entites import forme_du_titre  # noqa: E402
from ingestion.regles.lieux import AUTRES_NOMS_DU_PAYS, PAYS_DE_L_ADJECTIF  # noqa: E402
from intellect.compose import pays_canonique  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402

RELATION_AUCUNE = "aucune"
MINIMUM_PAR_RELATION = 200          # une relation gardée a au moins 200 faits de preuve dans train

# Les titres de noblesse et de civilité qu'une preuve écrit et qu'une phrase omet : « Prince Rupert of the Rhine » → « Rupert ».
TITRES = frozenset({"prince", "princess", "king", "queen", "emperor", "empress", "duke", "duchess", "count", "countess", "earl", "baron",
                    "baroness", "sir", "lord", "lady", "saint", "st", "pope", "archduke", "archduchess", "margrave", "landgrave",
                    "elector", "infante", "infanta", "dom", "don", "dame", "viscount", "viscountess", "marquess", "marquis", "marchioness",
                    "cardinal", "bishop", "archbishop", "sultan", "shah", "tsar", "czar", "khan", "maharaja", "raja", "rani", "dr", "mr",
                    "mrs", "ms"})
# Les mots qui relient les morceaux d'un nom (« Ermengarde of Tours », « Ludwig van Beethoven ») : ils ne commencent jamais un nom.
LIAISONS = frozenset({"of", "de", "da", "di", "del", "della", "der", "van", "von", "la", "le", "du", "des", "y", "e", "the", "and", "al",
                      "bin", "ibn", "zu", "af", "av", "do", "dos", "das", "ap", "mac", "mc"})
# Ce qui suit un nom sans le désigner : « Lothair II », « Noah Beery Sr. ».
SUFFIXES = frozenset({"jr", "sr", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi"})
# Ce qui commence une phrase par une majuscule sans être un nom : on l'écarte des candidats négatifs.
MOTS_COMMUNS = frozenset({"he", "she", "it", "his", "her", "its", "him", "they", "their", "them", "the", "a", "an", "in", "on", "at",
                          "after", "before", "during", "from", "since", "until", "by", "with", "for", "as", "this", "that", "these",
                          "those", "there", "here", "when", "while", "although", "however", "later", "born", "died", "directed",
                          "produced", "written", "released", "also", "known", "one", "two", "three", "first", "second", "third",
                          "early", "late", "many", "most", "some", "other", "both", "each", "then", "today", "now", "originally",
                          "following", "according", "despite", "because", "but", "and", "or", "nor", "yet", "so", "if", "though",
                          "who", "which", "what", "where", "why", "how", "i", "we", "you", "upon", "into", "over", "under", "between",
                          "among", "through", "throughout", "within", "without", "about", "against", "along", "around", "beyond",
                          "besides", "except", "like", "near", "off", "out", "per", "than", "toward", "towards", "via", "mr", "mrs",
                          "ms", "dr", "sir", "lady", "lord", "january", "february", "march", "april", "may", "june", "july", "august",
                          "september", "october", "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday",
                          "saturday", "sunday", "film", "films", "movie", "series", "song", "album", "band", "world", "war", "ii",
                          "iii", "iv", "university", "college", "school", "award", "awards", "best", "new", "old", "united", "states",
                          "american", "british", "french", "german", "italian", "english", "indian", "canadian", "australian", "south",
                          "north", "east", "west", "st", "de", "la", "le", "van", "von", "der", "of", "da", "di", "du", "del",
                          "television", "tv", "fc", "cup", "league", "championship", "festival", "church", "street", "county", "city",
                          "state", "province", "district", "region", "river", "lake", "mount", "island", "islands", "king", "queen",
                          "prince", "princess", "duke", "emperor", "earl", "count", "baron", "pope", "saint", "president", "general",
                          "captain", "major", "colonel", "professor", "doctor", "father", "mother", "son", "daughter", "brother",
                          "sister", "wife", "husband", "god", "christ", "jesus"}) | frozenset(PAYS_DE_L_ADJECTIF)
PRONOMS = re.compile(r"(?<!\w)(He|She|It|His|Her|Hers|Him|Its)(?!\w)")
MOIS = "January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
# Les écritures d'une date dans une phrase : « May 13, 1877 », « 13 May 1877 », « May 1877 », « 1877 », « 20 March 851 » ; une année
# seule a 4 chiffres (« 125 movies » n'est pas une date) ; l'alternance essaie la plus longue d'abord.
DATES = re.compile(rf"(?<!\w)(?<!\d\.)(?:(?:{MOIS})\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{3,4}}|\d{{1,2}}(?:st|nd|rd|th)? (?:{MOIS})\.?,? \d{{3,4}}"
                   rf"|(?:{MOIS})\.?,? \d{{3,4}}|\d{{4}})(?!\w|\.\d)")
# Une suite de mots à majuscule, reliés par des espaces ou des liaisons (« Hugh of Tours », « Robert N. Bradbury », « Maraj-Petty »).
MOT_MAJUSCULE = r"[A-ZÀ-ÝŒŠŻŁĆŚ][\w'’.]*"
NOMS_PROPRES = re.compile(rf"(?<!\w){MOT_MAJUSCULE}(?:(?:[ \-–]|,? (?:{'|'.join(sorted(LIAISONS - {'and', 'y', 'e'}))}) ){MOT_MAJUSCULE})*(?:,? (?:Jr|Sr)\.?)?(?!\w)")
# Ce qui, juste avant un candidat négatif, annonce une relation typée : le candidat est alors presque toujours un vrai fait (le père, la
# mère, le lieu ou la date de naissance…) que 2Wiki n'a pas mis en preuve ; on ne le prend pas pour un « aucune ».
DECLENCHEURS_NOM = re.compile(r"(?:\b(?:son|daughter|child|children|father|mother|parents?|wife|husband|spouse|married|widow|brother|sister|"
                              r"siblings?|born|died|directed|director|composed|composer|performed|performer|educated|studied|graduated|"
                              r"citizen|citizenship|native|nationality|buried|interred|founded|founder|employed|worked|produced|producer|"
                              r"production|published|publisher)\b(?:\W+\w{1,6}){0,2}\W+|\bborn\b(?:\W+\w+){0,6}\W+|\(\W{0,3}|\d{4}\W+in\W+)$",
                              re.IGNORECASE)
DECLENCHEURS_DATE = re.compile(r"(?:[(–—-]\W{0,3}|\b(?:born|b\.|died|d\.|birth|death|released|premiered|published|founded|established|"
                               r"formed|opened|completed|created|built)\b(?:\W+\w{1,6}){0,2}\W+|\bborn\b(?:\W+\w+){0,6}\W+|"
                               r"\b(?:is|was)\W+an?\W+(?:\w+\W+){0,2})$", re.IGNORECASE)
# Ce qui, juste après une date, en fait la date d'une œuvre ou le début d'une parenthèse biographique : « 2019 comedy film », « 1875 – ».
DATE_SUIVIE = re.compile(r"^(?:\W*[–—-]|\W*(?:\w+\W+){0,5}(?:film|movie|song|album|novel|play|series|single|book|documentary|short|comedy|"
                         r"drama|thriller|western|musical|opera|operetta|painting|poem|game|anime|manga|release|version|remake|sequel)\b)",
                         re.IGNORECASE)
# Les relations dont l'objet est un pays écrit en adjectif : « a 2017 American film directed by X » parle du film, pas de X. On ne
# les lit que dans l'article du sujet (37,5 % des positifs « country of citizenship » venaient d'un autre article, presque tous faux).
RELATIONS_DANS_SON_ARTICLE = frozenset({"country of citizenship", "country of origin", "country"})


# ---------------------------------------------------------------------------------------------------------------------------------
# Lecture en flux

def lire_questions(chemin: Path, taille_bloc: int = 1 << 24) -> Iterator[dict]:
    """Les questions d'un fichier 2Wiki (une liste JSON), une par une, sans charger le fichier.

    Exemple : `train.json` fait 708 Mo ; `json.load` en prendrait 4 Go en mémoire. Ici on lit des blocs de 16 Mo et on décode
    les objets un par un avec `JSONDecoder.raw_decode`, qui dit où chaque objet finit.
    Ce qu'elle fait : saute le « [ » d'ouverture, puis boucle : saute les blancs et la virgule, décode un objet ; si le bloc est
    coupé au milieu d'un objet (`JSONDecodeError`), lit le bloc suivant et recommence ; s'arrête au « ] ».
    """
    decodeur = json.JSONDecoder()
    separateur = re.compile(r"[\s,]*")
    with open(chemin, encoding="utf-8") as f:
        tampon = f.read(taille_bloc)
        position = tampon.index("[") + 1
        while True:
            position = separateur.match(tampon, position).end()
            if position >= len(tampon):
                suite = f.read(taille_bloc)
                if not suite:
                    return
                tampon, position = tampon[position:] + suite, 0
                continue
            if tampon[position] == "]":
                return
            try:
                objet, fin = decodeur.raw_decode(tampon, position)
            except json.JSONDecodeError:
                suite = f.read(taille_bloc)
                if not suite:
                    raise
                tampon, position = tampon[position:] + suite, 0
                continue
            yield objet
            position = fin


# ---------------------------------------------------------------------------------------------------------------------------------
# Les formes d'un nom, et sa recherche dans une phrase

def mots_du_nom(nom: str) -> list[str]:
    """Les mots d'un nom, sans ponctuation : « Robert N. Bradbury » → [Robert, N, Bradbury] ; « Maraj-Petty » → [Maraj, Petty]."""
    return re.findall(r"\w+", nom)


@lru_cache(maxsize=200_000)
def motif(nom: str) -> re.Pattern | None:
    """Le motif qui retrouve un nom dans une phrase, quelle que soit la ponctuation entre ses mots, sans distinguer la casse.

    Exemple : « God's Gift to Women » → les mots God, s, Gift, to, Women séparés par n'importe quelle ponctuation : il retrouve
    « God’s Gift to Women » ; « Fu Manchu » retrouve « Dr. Fu Manchu( 1929) ».
    Ce qu'elle fait : chaque mot échappé, joints par `\\W+` (au moins un caractère non alphanumérique), bornés par « pas un
    caractère de mot » des deux côtés ; un nom d'un seul mot de moins de 3 lettres (« Li », « Al ») garde la casse pour éviter les
    faux « al ».
    """
    mots = mots_du_nom(nom)
    if not mots:
        return None
    corps = r"\W+".join(re.escape(m) for m in mots)
    drapeaux = 0 if (len(mots) == 1 and len(mots[0]) < 3) else re.IGNORECASE
    return re.compile(rf"(?<!\w){corps}(?!\w)", drapeaux)


def sans_parenthese(nom: str) -> str:
    """« Charles Saunders (director) » → « Charles Saunders »."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", nom).strip()


def sans_titre_de_noblesse(nom: str) -> str:
    """« Prince Rupert of the Rhine » → « Rupert of the Rhine » ; « Siemowit III, Duke of Masovia » → « Siemowit III » ; « Sir John
    Gielgud » → « John Gielgud » ; « Lothair II » → inchangé."""
    nom = nom.split(",")[0].strip()
    mots = nom.split()
    while len(mots) > 1 and mots[0].strip(".").lower() in TITRES:
        mots = mots[1:]
    return " ".join(mots)


def nom_court(nom: str) -> str | None:
    """Le mot d'un nom qui le désigne seul : le nom de famille (« Bradbury » pour « Robert North Bradbury »), ou la tête avant une
    liaison (« Ermengarde » pour « Ermengarde of Tours »), ou rien si le nom n'a qu'un mot ou si ce mot est trop court."""
    mots = sans_titre_de_noblesse(sans_parenthese(nom)).split()
    if len(mots) < 2:
        return None
    bas = [m.lower() for m in mots]
    if any(m in LIAISONS for m in bas[1:]):
        court = mots[0]
    else:
        court = mots[-1]
        if court.strip(".").lower() in SUFFIXES:   # « Lothair II », « Noah Beery Sr. » : le numéro n'est pas un nom
            court = mots[-2]
    court = court.strip(".,")
    return court if len(court) >= 3 and court.lower() not in TITRES and court.lower() not in LIAISONS and court.lower() not in SUFFIXES else None


def nom_court_unique(nom: str, paragraphe: str) -> str | None:
    """Le nom court de `nom` s'il ne désigne que lui dans le paragraphe, sinon rien.

    Exemple : « Bradbury » dans un paragraphe qui ne parle que de Robert N. Bradbury → « Bradbury » ; « Beery » quand le paragraphe
    écrit « Noah Beery, Sr. and Noah Beery, Jr. » et que le nom est « Noah Beery Sr. » → rien (le mot désigne deux personnes).
    Ce qu'elle fait : relève chaque suite de mots à majuscule du paragraphe qui contient le mot court ; si l'une d'elles a un mot
    qui n'est pas dans le nom complet, le mot court est ambigu.
    """
    court = nom_court(nom)
    if not court:
        return None
    m = motif(court)
    if m is None or not m.search(paragraphe):
        return None
    propres = {x.lower() for x in mots_du_nom(nom)}
    # « Noah Beery Sr. » et « Noah Beery Jr. » sont deux personnes : si le nom porte un suffixe, un autre suffixe n'est pas le même nom
    mots_du_nom_complet = propres | LIAISONS | (set() if propres & SUFFIXES else SUFFIXES)
    for suite in NOMS_PROPRES.finditer(paragraphe):
        if m.search(suite.group(0)) and any(x.lower() not in mots_du_nom_complet for x in mots_du_nom(suite.group(0))):
            return None
    return court


def base_de_date(texte: str) -> str | None:
    """Une date écrite → sa base « d:AAAA-MM-JJ » (`analyser_date_texte`), avec les années de 3 chiffres que celle-ci refuse :
    « 20 March 851 » → « d:0851-03-20 » ; « Nicki Minaj » → rien."""
    base = analyser_date_texte(texte)
    if base:
        return base
    if not re.search(r"\d", texte):
        return None
    mots = re.findall(r"[A-Za-z]+|\d+", texte.lower())
    noms_de_mois = {m.lower(): i % 12 + 1 for i, m in enumerate(MOIS.split("|"))}
    annee = mois = jour = 0
    for m in mots:
        if m in noms_de_mois and not mois:
            mois = noms_de_mois[m]
        elif m.isdigit():
            if len(m) in (3, 4) and not annee and 100 <= int(m) <= 2100:
                annee = int(m)
            elif 1 <= int(m) <= 31 and not jour:
                jour = int(m)
    if not annee or not mois or len(mots) > 4:
        return None
    return f"d:{annee:04d}-{mois:02d}-{jour:02d}"


def ecritures_du_pays(objet: str) -> list[str]:
    """Les autres écritures d'un pays dans une phrase : « United States » → [American, America, U.S., USA…] ; « Paris » → []."""
    canonique = pays_canonique(objet) or normaliser(objet)
    ecritures = [adjectif for adjectif, pays in PAYS_DE_L_ADJECTIF.items() if pays == canonique]
    ecritures += list(AUTRES_NOMS_DU_PAYS.get(canonique, ()))
    if canonique != normaliser(objet):
        ecritures.append(canonique)
    return [e for e in ecritures if normaliser(e) != normaliser(objet)]


def _hors_de(zone: tuple[int, int] | None):
    """Le filtre « ne chevauche pas `zone` » pour les occurrences d'un motif : avec zone = (12, 29), (0, 8) passe, (20, 28) non."""
    if zone is None:
        return lambda m: True
    return lambda m: m.end() <= zone[0] or m.start() >= zone[1]


def _premiere(motif_compile: re.Pattern, phrase: str, eviter: tuple[int, int] | None) -> re.Match | None:
    """La première occurrence du motif dans la phrase hors de la zone à éviter, ou rien."""
    return next(filter(_hors_de(eviter), motif_compile.finditer(phrase)), None)


def chercher_objet(phrase: str, objet: str, paragraphe: str, eviter: tuple[int, int] | None = None) -> tuple[int, int, str] | None:
    """La position de l'objet d'une preuve dans une phrase, et comment on l'a reconnu, ou rien.

    Exemple : objet « December 24, 1886 » dans « …; December 24, 1886 April 11, 1962) was a Hungarian-born… » → (…, « date ») ;
    objet « 1886 » dans la même phrase → l'écriture complète d'abord (« annee » : la phrase est plus précise que la preuve) ;
    objet « United States » dans « was an American film director » → « pays » sur « American » ; objet « Robert North Bradbury »
    dans « Robert N. Bradbury( March 23, 1886 » → « nom_court » sur « Bradbury », s'il est seul de ce nom dans le paragraphe.
    Ce qu'elle fait : si la preuve est une date, compare les bases des dates de la phrase à la sienne (égales, ou même année) ;
    sinon essaie dans l'ordre le nom entier, sans parenthèse, sans titre de noblesse, les écritures du pays, le nom court unique.
    `eviter` : une zone de la phrase où ne pas chercher — la position de l'objet quand on cherche le sujet : dans « He succeeded his
    father Benjamin Vulliamy », le nom court « Vulliamy » du sujet « Benjamin Lewis Vulliamy » ne doit pas être pris dans le père.
    """
    base = base_de_date(objet) if re.search(r"\d", objet) else None
    if base:
        meilleur = None
        for d in filter(_hors_de(eviter), DATES.finditer(phrase)):
            b = base_de_date(d.group(0))
            if b == base:
                return d.start(), d.end(), "date"
            if b and b[2:6] == base[2:6] and meilleur is None:
                meilleur = (d.start(), d.end(), "annee")
        return meilleur
    essais = [(objet, "exact"), (sans_parenthese(objet), "sans_parenthese"), (sans_titre_de_noblesse(sans_parenthese(objet)), "sans_titre")]
    essais += [(e, "pays") for e in ecritures_du_pays(objet)]
    vus = set()
    for forme, comment in essais:
        if not forme or forme.lower() in vus:
            continue
        vus.add(forme.lower())
        m = motif(forme)
        if m is not None:
            trouve = _premiere(m, phrase, eviter)
            if trouve:
                return trouve.start(), trouve.end(), comment
    court = nom_court_unique(objet, paragraphe)
    if court:
        trouve = _premiere(motif(court), phrase, eviter)
        if trouve:
            return trouve.start(), trouve.end(), "nom_court"
    return None


def chercher_sujet(phrase: str, sujet: str, paragraphe: str, dans_son_article: bool,
                   eviter: tuple[int, int] | None = None) -> tuple[int | None, int | None, str] | None:
    """La position du sujet d'une preuve dans une phrase, ou la façon dont il est sous-entendu, ou rien.

    Exemple : « Charles Peckham Day( born February 9, 1976) is an American actor » pour le sujet « Charlie Day », dans son article :
    aucun des noms ne s'y trouve, mais c'est son article → (None, None, « titre ») ; « He directed classic films » → « pronom » sur
    « He » ; « directed by Michael Curtiz » dans l'article du film → « explicite ».
    Ce qu'elle fait : le nom (toutes les formes de `chercher_objet`) ; sinon, dans l'article du sujet seulement, un pronom
    personnel ; sinon, dans l'article du sujet seulement, le titre (sujet implicite).
    """
    trouve = chercher_objet(phrase, sujet, paragraphe, eviter)
    if trouve:
        return trouve[0], trouve[1], "explicite"
    if not dans_son_article:
        return None
    pronom = _premiere(PRONOMS, phrase, eviter)
    if pronom:
        return pronom.start(), pronom.end(), "pronom"
    return None, None, "titre"


def est_son_article(titre: str, sujet: str) -> bool:
    """« Polish-Russian War (film) » est l'article de « Polish-Russian War » ; « Snow White and the Seven Dwarfs (1955 film) » n'est
    pas celui de « Snow White »."""
    return forme_du_titre(titre) == forme_du_titre(sujet) or normaliser(sans_parenthese(titre)) == normaliser(sans_parenthese(sujet))


# ---------------------------------------------------------------------------------------------------------------------------------
# Les candidats négatifs

def candidats(phrase: str) -> list[tuple[int, int, str, str]]:
    """Les noms propres et les dates d'une phrase, avec leurs positions : ce qu'un lecteur pourrait prendre pour un objet.

    Exemple : « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. » → [(0, 15, Xawery Żuławski, nom),
    (22, 38, 22 December 1971, date), (42, 48, Warsaw, nom)] ; « Polish » est écarté (adjectif de nationalité, mot commun).
    Ce qu'elle fait : les dates d'abord ; puis les suites de mots à majuscule qui ne chevauchent pas une date, dont on retire les
    mots communs en tête et en queue (« In Warsaw » → « Warsaw »), gardées si un mot reste.
    """
    sortie = []
    pris = []
    for d in DATES.finditer(phrase):
        sortie.append((d.start(), d.end(), d.group(0), "date"))
        pris.append((d.start(), d.end()))
    for n in NOMS_PROPRES.finditer(phrase):
        debut, fin = n.start(), n.end()
        if any(debut < f and fin > d for d, f in pris):
            continue
        texte = n.group(0)
        # on rogne les mots communs en tête (« In Warsaw ») et en queue (« Warsaw Film »)
        mots = list(re.finditer(r"\S+", texte))
        while mots and mots[0].group(0).strip(".,'’").lower() in MOTS_COMMUNS:
            mots = mots[1:]
        while mots and mots[-1].group(0).strip(".,'’").lower() in MOTS_COMMUNS:
            mots = mots[:-1]
        if not mots:
            continue
        d2, f2 = debut + mots[0].start(), debut + mots[-1].end()
        if len(re.findall(r"\w", phrase[d2:f2])) < 3:   # « Re » dans « (Re) Assignment »
            continue
        sortie.append((d2, f2, phrase[d2:f2].rstrip(".,"), "nom"))
    return sortie


def annonce_une_relation(phrase: str, debut: int, fin: int, genre: str) -> bool:
    """Vrai si ce qui entoure le candidat annonce une relation typée : « His mother, Consort Xu » (mother), « son of Robert I » (father),
    « Helen Robson Walton (December 3, 1919 » (date de naissance), « is a 2019 comedy film » (publication date), « produced by Oliver
    Morosco » (producer) ; « In 1948 Kaniewska finished » et « between 1918 and 1941 » : non."""
    avant = phrase[max(0, debut - 40):debut]
    if genre == "date":
        return bool(DECLENCHEURS_DATE.search(avant) or DATE_SUIVIE.search(phrase[fin:fin + 60]))
    return bool(DECLENCHEURS_NOM.search(avant))


def cle_objet(texte: str) -> str:
    """La clé d'un objet pour les paires connues : une date par son année (« December 24, 1886 » → « a:1886 »), un nom normalisé."""
    base = base_de_date(texte) if re.search(r"\d", texte) else None
    return f"a:{base[2:6]}" if base else normaliser(sans_parenthese(texte))


def cles_de_lentite(nom: str) -> set[str]:
    """Toutes les clés sous lesquelles une entité est connue : « Robert North Bradbury (director) » → {robert north bradbury,
    bradbury} ; « United States » → {united states, american, america, u.s., usa…}."""
    cles = {normaliser(nom), normaliser(sans_parenthese(nom)), normaliser(sans_titre_de_noblesse(sans_parenthese(nom)))}
    court = nom_court(nom)
    if court:
        cles.add(normaliser(court))
    cles |= {normaliser(e) for e in ecritures_du_pays(nom)}
    return {c for c in cles if c}


# ---------------------------------------------------------------------------------------------------------------------------------
# La construction

def exemples_de_la_question(question: dict, source: str, relations: set[str], paires_connues: dict[str, set[str]],
                            hasard: random.Random) -> tuple[list[dict], list[dict], list[tuple[str, bool]]]:
    """Les positifs, les négatifs et, par fait de preuve, s'il a trouvé au moins une phrase.

    Exemple : la question « Who is the mother of the director of film Polish-Russian War (Film)? » porte deux faits ; le premier
    (Polish-Russian War, director, Xawery Żuławski) est trouvé dans la phrase 1 de l'article du film, le second (Xawery Żuławski,
    mother, Małgorzata Braunek) dans la phrase 2 de l'article du réalisateur ; chacun donne un positif, et un négatif si la phrase
    a un autre nom ou une autre date qui n'est fait de preuve de ce sujet nulle part dans 2Wiki.
    Ce qu'elle fait : pour chaque fait d'une relation gardée, parcourt les paragraphes (l'article du sujet avec les trois modes de
    sujet, les autres avec le sujet écrit seulement), garde chaque phrase qui a le sujet et l'objet, note si c'est une phrase de
    `supporting_facts` ; les candidats négatifs sont les noms et dates de la phrase hors des deux positions, hors des clés du sujet
    et de ses objets connus ; un au plus, tiré au sort.
    """
    positifs, negatifs, trouves = [], [], []
    preuves = {(t, i) for t, i in question.get("supporting_facts", [])}
    paragraphes = [(titre, phrases, " ".join(phrases)) for titre, phrases in question["context"]]
    for sujet, relation, objet in question["evidences"]:
        if relation not in relations:
            continue
        trouve = False
        cles_sujet = cles_de_lentite(sujet)
        connus = set()
        for c in cles_sujet:
            connus |= paires_connues.get(c, set())
        for titre, phrases, paragraphe in paragraphes:
            son_article = est_son_article(titre, sujet)
            if relation in RELATIONS_DANS_SON_ARTICLE and not son_article:
                continue
            for indice, phrase in enumerate(phrases):
                pos_objet = chercher_objet(phrase, objet, paragraphe)
                if not pos_objet:
                    continue
                pos_sujet = chercher_sujet(phrase, sujet, paragraphe, son_article, eviter=(pos_objet[0], pos_objet[1]))
                if not pos_sujet:
                    continue
                if pos_sujet[0] is not None and pos_sujet[0] < pos_objet[1] and pos_objet[0] < pos_sujet[1]:
                    continue   # le sujet et l'objet au même endroit (« Georgia » pays de « Georgia ») : pas une relation
                de_preuve = (titre, indice) in preuves
                if pos_sujet[2] == "titre" and not (de_preuve or indice == 0):
                    continue   # le sujet sous-entendu hors de la première phrase et des phrases de preuve : trop souvent un autre sujet
                if pos_objet[2] == "annee" and not de_preuve:
                    continue   # la seule année d'une date complète, hors phrase de preuve : « In 2017, she collaborated with… »
                if relation == "country of citizenship" and pos_sujet[2] == "pronom" and not de_preuve:
                    continue   # « He was president of the Royal Society of New Zealand » : le pays cité n'est pas la nationalité
                if pos_sujet[2] == "titre" and pos_objet[2] not in ("date", "annee"):
                    ouverture = NOMS_PROPRES.match(phrase)
                    if ouverture and ouverture.start() <= pos_objet[0] and pos_objet[1] <= ouverture.end() and (pos_objet[1] - pos_objet[0]) < (ouverture.end() - ouverture.start()):
                        continue   # « Michael Joseph Jackson (…) », « Luis Vigoreaux Lorenzana (…) » : le père est un morceau du nom complet du sujet
                trouve = True
                commun = {"phrase": phrase, "titre_article": titre, "indice_phrase": indice, "sujet": sujet,
                          "debut_sujet": pos_sujet[0], "fin_sujet": pos_sujet[1], "sujet_mode": pos_sujet[2],
                          "phrase_de_preuve": de_preuve, "source": source, "question": question["question"],
                          "_id": question.get("_id")}
                positifs.append({**commun, "objet": objet, "relation": relation, "debut_objet": pos_objet[0], "fin_objet": pos_objet[1],
                                 "appariement": pos_objet[2]})
                occupes = [(pos_objet[0], pos_objet[1])] + ([(pos_sujet[0], pos_sujet[1])] if pos_sujet[0] is not None else [])
                exclus = cles_sujet | connus | {cle_objet(objet)}
                choix = []
                for d, f, texte, genre in candidats(phrase):
                    if any(d < f2 and f > d2 for d2, f2 in occupes):
                        continue
                    cle = cle_objet(texte)
                    if cle in exclus or not cle or (genre == "nom" and (cle in normaliser(sujet) or normaliser(sujet) in cle)):
                        continue
                    if genre == "nom" and any(normaliser(x) in exclus for x in mots_du_nom(texte)):
                        continue   # un mot du candidat est le nom court du sujet ou d'un objet connu
                    if annonce_une_relation(phrase, d, f, genre):
                        continue
                    choix.append((d, f, texte, genre))
                if choix:
                    d, f, texte, genre = hasard.choice(choix)
                    negatifs.append({**commun, "objet": texte, "relation": RELATION_AUCUNE, "debut_objet": d, "fin_objet": f,
                                     "appariement": f"candidat_{genre}"})
        trouves.append((relation, trouve))
    return positifs, negatifs, trouves


def premiere_passe(chemins: list[tuple[Path, str]]) -> tuple[Counter, dict[str, set[str]]]:
    """`premiere_passe_depuis` sur les questions des fichiers, lus en flux l'un après l'autre."""
    return premiere_passe_depuis(question for chemin, _source in chemins for question in lire_questions(chemin))


def premiere_passe_depuis(questions) -> tuple[Counter, dict[str, set[str]]]:
    """Compte les relations des faits de preuve et retient toutes les paires (sujet, objet) connues, dans les deux sens.

    Exemple : sur train + dev, « director » a 80 000 faits ; la paire (xawery żuławski → małgorzata braunek) est connue, ainsi que
    (małgorzata braunek → xawery żuławski) et (prince rené of bourbon parma → robert) pour le père « Robert I, Duke of Parma » :
    aucun négatif ne les opposera.
    """
    compte: Counter = Counter()
    paires: dict[str, set[str]] = defaultdict(set)
    for question in questions:
        for sujet, relation, objet in question["evidences"]:
            compte[relation] += 1
            cles_objet = cles_de_lentite(objet) | {cle_objet(objet)}
            cles_sujet = cles_de_lentite(sujet) | {cle_objet(sujet)}
            for cs in cles_sujet:
                paires[cs] |= cles_objet
            for cs in cles_objet:
                paires[cs] |= cles_sujet
    return compte, dict(paires)


_CONTEXTE: dict = {}


def _travail(lot: list[tuple[dict, str]]) -> tuple[list[dict], list[dict], list[tuple[str, bool]]]:
    """Le travail d'un ouvrier : les exemples d'un lot de questions, avec les relations et les paires connues héritées du parent."""
    hasard = random.Random(lot[0][0].get("_id", "") if lot else 0)
    positifs, negatifs, trouves = [], [], []
    for question, source in lot:
        p, n, t = exemples_de_la_question(question, source, _CONTEXTE["relations"], _CONTEXTE["paires"], hasard)
        positifs += p
        negatifs += n
        trouves += t
    return positifs, negatifs, trouves


def _lots(chemin: Path, source: str, taille: int) -> Iterator[list[tuple[dict, str]]]:
    lot = []
    for question in lire_questions(chemin):
        lot.append((question, source))
        if len(lot) >= taille:
            yield lot
            lot = []
    if lot:
        yield lot


def construire(dossier_jeu: Path, sortie: Path, processus: int = 4, minimum: int = MINIMUM_PAR_RELATION, graine: int = 0,
               taille_lot: int = 200, sources: tuple[str, ...] = ("train", "dev")) -> dict:
    """Construit `train.jsonl`, `dev.jsonl` et `stats.json` dans `sortie` ; rend les statistiques.

    Exemple : `construire(Path("poc/data/jeux/2wiki"), Path("poc/data/jeux/2wiki/supervision"), processus=4)`.
    Ce qu'elle fait : première passe (comptes, paires connues), choix des relations à ≥ `minimum` faits dans train ; deuxième passe
    par lots de questions sur `processus` ouvriers (fork : le contexte est hérité) ; dédoublonne sur (phrase, sujet, objet,
    relation) ; les négatifs sont ramenés à au plus autant que les positifs par source ; écrit les fichiers et les statistiques.
    """
    debut = time.time()
    sortie.mkdir(parents=True, exist_ok=True)
    chemins = [(dossier_jeu / f"{s}.json", s) for s in sources]
    compte_train, paires = premiere_passe(chemins)
    relations = {r for r, n in compte_train.items() if n >= minimum}
    stats: dict = {"relations": sorted(relations), "faits_par_relation_total": dict(compte_train.most_common()),
                   "duree_premiere_passe_s": round(time.time() - debut, 1), "sources": {}}
    _CONTEXTE.update(relations=relations, paires=paires)
    for chemin, source in chemins:
        t0 = time.time()
        vus: set = set()
        exemples_par_relation: Counter = Counter()
        faits: Counter = Counter()
        sans_phrase: Counter = Counter()
        modes: Counter = Counter()
        appariements: Counter = Counter()
        n_pos = n_neg = 0
        negatifs_en_attente: list[dict] = []
        hasard = random.Random(graine)
        with open(sortie / f"{source}.jsonl", "w", encoding="utf-8") as f:
            def ecrire(ex: dict) -> None:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")

            def traiter(resultat):
                nonlocal n_pos
                positifs, negatifs, trouves = resultat
                for relation, trouve in trouves:
                    faits[relation] += 1
                    if not trouve:
                        sans_phrase[relation] += 1
                for ex in positifs:
                    cle = (ex["phrase"], ex["sujet"], ex["objet"], ex["relation"])
                    if cle in vus:
                        continue
                    vus.add(cle)
                    exemples_par_relation[ex["relation"]] += 1
                    modes[ex["sujet_mode"]] += 1
                    appariements[ex["appariement"]] += 1
                    n_pos += 1
                    ecrire(ex)
                for ex in negatifs:
                    cle = (ex["phrase"], ex["sujet"], ex["objet"], ex["relation"])
                    if cle in vus:
                        continue
                    vus.add(cle)
                    negatifs_en_attente.append(ex)

            if processus > 1:
                with multiprocessing.get_context("fork").Pool(processus) as pool:
                    for resultat in pool.imap_unordered(_travail, _lots(chemin, source, taille_lot), chunksize=1):
                        traiter(resultat)
            else:
                for lot in _lots(chemin, source, taille_lot):
                    traiter(_travail(lot))
            # l'équilibre : au plus un négatif par positif ; le tri rend le tirage reproductible malgré l'ordre des ouvriers
            negatifs_en_attente.sort(key=lambda ex: (ex["phrase"], ex["sujet"], ex["objet"]))
            hasard.shuffle(negatifs_en_attente)
            for ex in negatifs_en_attente[:n_pos]:
                ecrire(ex)
                n_neg += 1
        stats["sources"][source] = {
            "positifs": n_pos, "negatifs": n_neg, "negatifs_candidats": len(negatifs_en_attente),
            "exemples_par_relation": dict(exemples_par_relation.most_common()),
            "faits_de_preuve": dict(faits.most_common()),
            "faits_sans_phrase": {r: sans_phrase[r] for r, _ in faits.most_common()},
            "part_sans_phrase": {r: round(sans_phrase[r] / faits[r], 4) for r, _ in faits.most_common()},
            "part_sans_phrase_totale": round(sum(sans_phrase.values()) / max(1, sum(faits.values())), 4),
            "sujet_mode": dict(modes), "appariement": dict(appariements), "duree_s": round(time.time() - t0, 1)}
    stats["duree_totale_s"] = round(time.time() - debut, 1)
    (sortie / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


# ---------------------------------------------------------------------------------------------------------------------------------
# Les déclencheurs sûrs (26 octobre 2026) : davantage d'exemples pour les relations faibles du lecteur
#
# Les relations faibles du petit lecteur sur dev (F1) : place of birth 0,69, place of death 0,55, mother 0,79, sibling 0,53, child 0,51,
# employer 0,41, educated at 0,77, composer 0,78 — peu d'exemples (sibling 269, employer 250, child 195 sur train) et un rappel bas
# (place of death → aucune 238 fois). Les faits de preuve n'étiquettent qu'une phrase par fait ; les paragraphes de train en disent bien
# plus, avec une tournure qui ne trompe pas : « He was born in Oslo », « She died at her home in Bergen », « his mother, Anna Holm »,
# « son of Hugo Brandt and Ida Berg », « his brother Erik », « studied at the University of Oslo », « worked for the BBC », « The music
# was composed by X ». Ici, chaque phrase de l'article d'une entité (le titre du paragraphe) où le sujet est l'article (son nom écrit, un
# pronom he/she/it, ou sous-entendu dans la première phrase) et où un nom propre suit immédiatement un tel déclencheur donne un positif ;
# rien d'autre n'est étiqueté dans la phrase (pas de négatifs : « born in St Austell, Cornwall » — Cornwall n'est ni positif ni négatif).

# un mot de personne permis entre le déclencheur et le nom : « his mother, actress Jane Doe », « father of King Erik »
MOTS_DE_PERSONNE = ("actor|actress|singer|director|filmmaker|producer|writer|poet|novelist|painter|artist|composer|musician|politician|"
                    "footballer|player|king|queen|prince|princess|emperor|empress|duke|duchess|count|countess|lord|lady|sir|saint|"
                    "general|president|chief|sultan|shah|tsar|pharaoh|bishop|archbishop|pope|rabbi|dr|the|future|later|late|famous|noted")
_PERSONNE = rf"(?:(?:{MOTS_DE_PERSONNE})\s+){{0,2}}"
# relation → motifs qui doivent FINIR juste avant le nom propre (le texte entre le déclencheur et le nom n'a aucun autre nom propre)
DECLENCHEURS_SURS: dict[str, list[re.Pattern]] = {
    "place of birth": [re.compile(r"\bborn\b(?P<ecart>[^.;:()\[\]]{0,50}?)\b(?:in|at)\s+(?:the\s+)?$")],
    "place of death": [re.compile(r"\b(?:died|dies)\b(?P<ecart>[^.;:()\[\]]{0,50}?)\b(?:in|at)\s+(?:the\s+)?$")],
    "place of burial": [re.compile(r"\b(?:buried|interred|entombed)\b(?P<ecart>[^.;:()\[\]]{0,40}?)\b(?:in|at)\s+(?:the\s+)?$")],
    "mother": [re.compile(rf"\b(?:his|her)\s+mother(?:\s*,|\s+was|\s+is)?\s+{_PERSONNE}$", re.I)],
    "father": [re.compile(rf"\b(?:his|her)\s+father(?:\s*,|\s+was|\s+is)?\s+{_PERSONNE}$", re.I)],
    "sibling": [re.compile(rf"\b(?:his|her)\s+(?:(?:younger|older|elder|twin|half|half-|step|step-|only)\s*)?(?:brother|sister)s?(?:\s*,|\s+was|\s+is)?\s+{_PERSONNE}$", re.I),
                re.compile(rf"\b(?:younger|older|elder|twin)?\s*(?:brother|sister)\s+of\s+{_PERSONNE}$", re.I)],
    "child": [re.compile(rf"\b(?:his|her|their)\s+(?:(?:eldest|elder|older|younger|youngest|only|first|second|third|illegitimate)\s+)?(?:son|daughter|child)(?:\s*,|\s+was|\s+is)?\s+{_PERSONNE}$", re.I),
              re.compile(r"\b(?:father|mother)\s+of\s+(?:(?:actor|actress|singer|director|writer|poet|painter|king|queen|prince|princess|emperor|empress)\s+)?$")],
    "employer": [re.compile(r"\b(?:worked|works|working)\s+(?:as\s+(?:an?\s+)?[a-z\- ]{1,30}?\s+)?(?:for|at)\s+(?:the\s+)?$"),
                 re.compile(r"\b(?:employed|hired|recruited)\s+(?:as\s+(?:an?\s+)?[a-z\- ]{1,30}?\s+)?(?:by|at)\s+(?:the\s+)?$")],
    "educated at": [re.compile(r"\b(?:studied|studying|educated|trained)\s+(?:[a-z\-]+\s+){0,3}?at\s+(?:the\s+)?$"),
                    re.compile(r"\b(?:graduated|graduating|graduate)\s+(?:[a-z\-]+\s+){0,3}?from\s+(?:the\s+)?$"),
                    re.compile(r"\b(?:attended|attending|alumnus\s+of|alumna\s+of|enrolled\s+(?:at|in))\s+(?:the\s+)?$")],
    "composer": [re.compile(r"\b(?:music|score|soundtrack|songs)\b(?P<ecart>[^.;:()\[\]]{0,30}?)\b(?:composed|scored|by)\s+(?:by\s+)?$", re.I)],
}
# « son of A and B » / « born to A and B » : A est le père, B la mère (l'ordre de Wikipédia)
FILS_DE = re.compile(r"\b(?:son|daughter|child|born)\s+(?:of|to)\s+" + _PERSONNE + r"$", re.I)
ET_SA_FEMME = re.compile(r"^\s*,?\s*and\s+(?:his\s+(?:first\s+|second\s+|third\s+)?wife\s*,?\s+)?" + _PERSONNE + r"$", re.I)
# entre le sujet et le déclencheur : un de ces mots dit que le déclencheur porte sur quelqu'un d'autre (« His son was born in … »)
AUTRE_PERSONNE = re.compile(r"\b(?:son|daughter|sons|daughters|child|children|wife|husband|father|mother|brother|sister|brothers|sisters|parents|who|whom|whose|married|"
                            r"which|that|family|grandson|granddaughter|nephew|niece|uncle|aunt|cousin|friend|partner)\b", re.I)
# « The film's music was composed by X » : `entites.ramener_references` ramène « the film » à l'article ; le lecteur y voit le sujet
REFERENCE_A_L_OEUVRE = re.compile(r"^(?:The|This)\s+(film|movie|series|song|album|novel|play|opera|show|single)\b")
# l'écart entre le déclencheur et le lieu ne doit pas ouvrir une autre proposition (« He died in 1910, and is buried in Belfast » : Belfast
# n'est pas le lieu de mort ; « born in Chicago and died in Hollywood » : Hollywood n'est pas le lieu de naissance)
ECART_INTERDIT = {
    "place of birth": re.compile(r"\b(?:and|died|buried|interred|but|moved|raised)\b", re.I),
    "place of death": re.compile(r"\b(?:and|buried|interred|entombed|born|but|succeeded)\b", re.I),
    "place of burial": re.compile(r"\b(?:and|born|died)\b", re.I),
    "composer": re.compile(r"\b(?:performed|sung|poem|lyrics|written|released|produced|directed|starring)\b", re.I),
}
RELATIONS_DE_PARENTE = frozenset({"mother", "father", "sibling", "child"})
NI_PARENT_NI_ENFANT = frozenset(set(PAYS_DE_L_ADJECTIF) | {"sultan", "manager", "king", "queen", "emperor", "empress", "lord", "lady",
                                                          "prince", "princess", "duke", "count", "pope", "president", "nation"})
# l'objet d'un employeur : une organisation (un sigle, ou un mot d'organisation), ou un nom d'un seul mot (« Vitagraph », « Disney ») ;
# « working for P. Venu » (une personne) n'est pas un employeur au sens de 2Wiki
ORGANISATION = re.compile(r"(?:\b[A-Z]{2,}\b|\b(?:Studios?|Company|Corporation|Corp|Inc|Ltd|University|College|Laborator(?:y|ies)|Labs|Office|"
                          r"Network|Television|Radio|Records|Pictures|Films|Bank|Ministry|Agency|Department|Times|News|Post|Channel|"
                          r"Institute|Museum|Theatre|Theater|Group|Society|Service|Council|Commission|Board|Press|Magazine|Journal|Club|"
                          r"Entertainment|Productions|Broadcasting|Airlines|Railway|Workshops|Foundation|Center|Centre|Organi[sz]ation|"
                          r"Association|Party|Army|Navy|Force|Police|Court|Parliament|Government|Archives|Hospital|School|Wrestling)\b)")
# le nom propre continue après le candidat : « Cairo University », « Mexico City », « Highland Lawn Cemetery of Terre Haute »
SUITE_DU_NOM = re.compile(r"^(?:\s+(?:City|High\s+School|School|University|College|Academy|Institute|Cemetery|Cathedral|Church|Abbey|"
                          r"Hospital|Studios?|Conservatory|Seminary|Gymnasium|Polytechnic|Monastery|Castle|Palace)\b)+"
                          r"(?:\s+of\s+(?:the\s+)?[A-Z][\w'’\-]*(?:\s+[A-Z][\w'’\-]*)*)?")
# après l'objet : il n'était qu'un morceau d'un nom à tiret (« Alma- Ata »), un possessif (« Eva Marie Saint's character »), un adjectif
# (« Sydney jockeys », « Zürn family »)
APRES_INTERDIT = re.compile(r"^(?:\s?[-–]\s?[A-Z\w]|'s\b|’s\b|\s+(?:family|jockeys?|character|politician|founder|brand|dynasty)\b)")
RELATIONS_DES_DECLENCHEURS = sorted(set(DECLENCHEURS_SURS) | {"father", "mother"})
DECLENCHEURS_PAR_RELATION_MAX = 20_000   # au plus, tirés au sort, pour ne pas noyer les exemples des faits de preuve


def sujet_de_l_article(phrase: str, titre: str, paragraphe: str, indice: int) -> tuple[int | None, int | None, str] | None:
    """Le sujet d'une phrase de l'article `titre`, quand c'est l'article : le nom écrit (`chercher_objet`), sinon un pronom he/she/it
    au début de la phrase (dans les 20 premiers caractères), sinon — première phrase seulement — sous-entendu. Rien sinon.
    Exemple : (« He was born in Oslo. », « Karl Brandt », …, 3) → (0, 2, « pronom ») ; (« The town was founded in 1200. », …, 3) → rien."""
    nom = sans_parenthese(titre)
    trouve = chercher_objet(phrase, nom, paragraphe)
    # le nom court pris dans un autre nom (« Brandt » dans « Erik Brandt » pour l'article « Karl Brandt ») n'est pas le sujet
    if trouve and not any(c[3] == "nom" and c[0] <= trouve[0] and c[1] >= trouve[1] and c[1] - c[0] > trouve[1] - trouve[0]
                          for c in candidats(phrase)):
        return trouve[0], trouve[1], "explicite"
    reference = REFERENCE_A_L_OEUVRE.match(phrase)
    if reference:
        return reference.start(1), reference.end(1), "explicite"
    pronom = PRONOMS.search(phrase[:20])
    if pronom:
        return pronom.start(), pronom.end(), "pronom"
    if indice == 0:
        return None, None, "titre"
    return None


def exemples_par_declencheurs(titre: str, phrases: list[str], source: str = "train") -> list[dict]:
    """Les positifs des déclencheurs sûrs d'un paragraphe (l'article `titre`).

    Exemple : (« Karl Brandt », [« Karl Brandt (1904–1948) was a German physician. », « He was born in Mülhausen, Alsace. »]) → un exemple
    « place of birth » : phrase 2, sujet « He » (pronom), objet « Mülhausen » (Alsace n'est pas étiqueté).
    Ce qu'elle fait : pour chaque phrase, le sujet (`sujet_de_l_article`) ; pour chaque nom propre de la phrase (`candidats`, genre « nom »)
    après le sujet, le texte qui le précède depuis le sujet : un motif de `DECLENCHEURS_SURS` doit y finir, sans autre nom propre entre le
    déclencheur et le nom, sans mot d'autre personne (`AUTRE_PERSONNE`) entre le sujet et le déclencheur (hors du déclencheur lui-même pour
    les relations de parenté) ; « son of A and B » donne father A et mother B.
    """
    sortie: list[dict] = []
    paragraphe = " ".join(phrases)
    for indice, phrase in enumerate(phrases):
        sujet = sujet_de_l_article(phrase, titre, paragraphe, indice)
        if sujet is None:
            continue
        debut_sujet, fin_sujet, mode = sujet
        depuis = fin_sujet or 0
        tous = candidats(phrase)
        noms = [c for c in tous if c[3] == "nom" and c[0] >= depuis]

        def objet_complet(c: tuple) -> tuple | None:
            """Le candidat allongé de la suite de son nom (`SUITE_DU_NOM`), sans point final ; rien s'il n'est qu'un morceau d'un autre nom."""
            debut, fin = c[0], c[1]
            suite = SUITE_DU_NOM.match(phrase[fin:])
            if suite:
                fin += suite.end()
            while fin > debut and phrase[fin - 1] in ".,;:":
                fin -= 1
            if APRES_INTERDIT.match(phrase[fin:]):
                return None
            return (debut, fin, phrase[debut:fin], c[3])

        def ajouter(relation: str, c: tuple, declencheur: str) -> None:
            c = objet_complet(c)
            if c is None or (relation == "employer" and not ORGANISATION.search(c[2])) or re.search(r"['’]s$", c[2]):
                return
            if relation in RELATIONS_DE_PARENTE and c[2].lower() in NI_PARENT_NI_ENFANT:
                return   # « His father was Puerto Rican », « his father, the Kurdish nationalist », « His father was Sultan »
            sortie.append({"phrase": phrase, "titre_article": titre, "indice_phrase": indice, "sujet": sans_parenthese(titre),
                           "debut_sujet": debut_sujet, "fin_sujet": fin_sujet, "sujet_mode": mode, "phrase_de_preuve": False,
                           "source": source, "objet": c[2], "relation": relation, "debut_objet": c[0], "fin_objet": c[1],
                           "appariement": "declencheur", "declencheur": declencheur})

        # le pronom possessif fait partie du déclencheur de parenté (« His mother, Anna Holm ») : on cherche depuis le pronom
        origine = debut_sujet if mode == "pronom" else depuis
        for k, c in enumerate(noms):
            avant = phrase[origine:c[0]]
            if debut_sujet is not None and debut_sujet <= c[0] < fin_sujet:
                continue
            # « son of A and B »
            if k > 0:
                a = noms[k - 1]
                entre = phrase[a[1]:c[0]]
                fils = FILS_DE.search(phrase[depuis:a[0]])
                if ET_SA_FEMME.match(entre) and fils and not AUTRE_PERSONNE.search(phrase[depuis:depuis + fils.start()]) \
                        and not any(x[3] == "nom" and depuis <= x[0] < depuis + fils.start() for x in tous):
                    ajouter("father", a, "fils de A et B")
                    ajouter("mother", c, "fils de A et B")
                    continue
            for relation, motifs in DECLENCHEURS_SURS.items():
                for m in motifs:
                    trouve = m.search(avant)
                    if not trouve:
                        continue
                    debut_declencheur = origine + trouve.start()
                    # aucun autre nom propre entre le déclencheur et ce nom (« born in Oslo, Norway » : Norway n'est pas pris)
                    if any(debut_declencheur <= x[0] < c[0] for x in tous if x is not c and x[3] == "nom"):
                        continue
                    if debut_declencheur > depuis and AUTRE_PERSONNE.search(phrase[depuis:debut_declencheur]):
                        continue
                    ecart = trouve.groupdict().get("ecart")
                    if ecart and relation in ECART_INTERDIT and ECART_INTERDIT[relation].search(ecart):
                        continue
                    # parenté : le possessif est celui du sujet — aucun nom propre entre le sujet et le déclencheur (« It was written by
                    # Dahl and his brother Rick » : le frère est celui de Dahl)
                    if relation in RELATIONS_DE_PARENTE and any(x[3] == "nom" and depuis <= x[0] < debut_declencheur for x in tous):
                        continue
                    ajouter(relation, c, m.pattern[:24])
                    break
                else:
                    continue
                break
    return sortie


def _travail_declencheurs(lot: list[tuple[dict, str]]) -> list[dict]:
    """Un ouvrier : les exemples des déclencheurs de tous les paragraphes d'un lot de questions."""
    sortie = []
    for question, source in lot:
        for titre, phrases in question["context"]:
            sortie += exemples_par_declencheurs(titre, phrases, source)
    return sortie


def construire_declencheurs(dossier_jeu: Path, sortie: Path, processus: int = 4, maximum: int = DECLENCHEURS_PAR_RELATION_MAX,
                            graine: int = 0) -> dict:
    """Écrit `train.declencheurs.jsonl` dans `sortie` : les positifs des déclencheurs sûrs des paragraphes de `train.json`, hors des phrases
    déjà dans `train.jsonl` (même phrase et même objet, quelle que soit l'étiquette) et hors des phrases des paragraphes de `dev.json` (dev
    reste l'évaluation : aucune de ses phrases n'est apprise par ce chemin), dédoublonnés, au plus `maximum` par relation (tirage au sort
    reproductible) ; rend les statistiques (aussi dans `stats.declencheurs.json`)."""
    t0 = time.time()
    deja: set = set()
    with open(sortie / "train.jsonl", encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            deja.add((d["phrase"], d["objet"]))
    phrases_dev: set = set()
    for question in lire_questions(dossier_jeu / "dev.json"):
        for _, phrases in question["context"]:
            phrases_dev.update(phrases)
    vus: set = set()
    par_relation: dict[str, list[dict]] = defaultdict(list)
    ecartes = Counter()
    with multiprocessing.get_context("fork").Pool(processus) as pool:
        for exemples in pool.imap_unordered(_travail_declencheurs, _lots(dossier_jeu / "train.json", "train", 200), chunksize=1):
            for ex in exemples:
                cle = (ex["phrase"], ex["objet"], ex["relation"])
                if cle in vus:
                    continue
                vus.add(cle)
                if (ex["phrase"], ex["objet"]) in deja:
                    ecartes["deja_dans_train"] += 1
                    continue
                if ex["phrase"] in phrases_dev:
                    ecartes["phrase_de_dev"] += 1
                    continue
                par_relation[ex["relation"]].append(ex)
    hasard = random.Random(graine)
    stats = {"trouves": {r: len(v) for r, v in sorted(par_relation.items())}, "ecartes": dict(ecartes), "gardes": {}}
    with open(sortie / "train.declencheurs.jsonl", "w", encoding="utf-8") as f:
        for relation in sorted(par_relation):
            exemples = sorted(par_relation[relation], key=lambda e: (e["phrase"], e["objet"]))
            hasard.shuffle(exemples)
            for ex in exemples[:maximum]:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
            stats["gardes"][relation] = min(maximum, len(exemples))
    stats["duree_s"] = round(time.time() - t0, 1)
    (sortie / "stats.declencheurs.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


# ---------------------------------------------------------------------------------------------------------------------------------
# Les lexiques du lecteur (26 octobre 2026) : ce qu'est un lieu, un pays, un prénom d'homme ou de femme, d'après les faits de train
#
# Le banc tracé (audit 2) attribue au lecteur ≈ 305 vrais faux sur la base canonique : la mère écrite comme père (« pere: constance »), une
# nationalité vers une région (« bengal »), un lieu de naissance vers ce qui n'est pas un lieu (« festival paris cinéma », « future »,
# « collins english dictionary »). Le lecteur n'a pas de sens du type de l'objet ; ces lexiques le lui donnent à l'écriture. Ils sont tirés
# des faits de preuve de train.json (jamais de dev) : tous les objets de place of birth / death / burial (et chacun de leurs maillons
# séparés par une virgule : « Plainfield, New Jersey » donne « plainfield new jersey », « plainfield », « new jersey ») sont des lieux ;
# ceux des trois relations de pays sont des pays ; le premier prénom des objets de father et de mother (sans les titres « King »,
# « Princess ») est compté de chaque côté.

TITRES_DE_PRENOM = frozenset({"king", "queen", "prince", "princess", "duke", "duchess", "count", "countess", "lord", "lady", "sir", "dame",
                              "emperor", "empress", "baron", "baroness", "marquess", "marquis", "earl", "grand", "archduke",
                              "archduchess", "saint", "st", "dr", "don", "doña", "madame", "mrs", "mr", "infante", "infanta", "margrave",
                              "landgrave", "sultan", "shah", "tsar", "pharaoh", "consort", "crown", "the", "of", "elector", "electress",
                              "viscount", "viscountess", "general", "rabbi", "chief", "noble", "nobleman", "noblewoman"})


def normaliser_lexique(texte: str) -> str:
    """« St. Austell, Cornwall » → « st austell cornwall » : minuscules, ponctuation en espaces, espaces simples."""
    return " ".join(re.sub(r"[^\w\s]", " ", texte.lower()).split())


def premier_prenom(nom: str) -> str | None:
    """Le premier mot d'un nom qui n'est pas un titre : « Queen Rania » → « rania » ; « Prince Aly Khan » → « aly »."""
    for mot in normaliser_lexique(nom).split():
        if mot not in TITRES_DE_PRENOM:
            return mot
    return None


def construire_lexiques(dossier_jeu: Path, sortie: Path) -> dict:
    """Écrit `lexiques.json` dans `sortie` : {"lieux": [...], "pays": [...], "prenoms": {prénom: [fois père, fois mère]}} ; rend les
    tailles. Exemple : « Bernice Layne Brown » mère de Jerry Brown → prenoms["bernice"] = [0, 1] (et plus avec les autres faits)."""
    lieux: set[str] = set()
    pays: set[str] = set()
    prenoms: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for question in lire_questions(dossier_jeu / "train.json"):
        for _, relation, objet in question["evidences"]:
            if relation in ("place of birth", "place of death", "place of burial"):
                lieux.add(normaliser_lexique(objet))
                lieux.update(normaliser_lexique(m) for m in objet.split(",") if m.strip())
            elif relation in ("country of citizenship", "country", "country of origin"):
                pays.add(normaliser_lexique(objet))
            elif relation in ("father", "mother"):
                prenom = premier_prenom(objet)
                if prenom:
                    prenoms[prenom][0 if relation == "father" else 1] += 1
    # les objets des exemples de lieux de la supervision de train (faits de preuve et déclencheurs sûrs), chaîne comprise
    from ingestion.lecteur import fin_de_la_chaine_de_lieux
    for fichier in ("train.jsonl", "train.declencheurs.jsonl"):
        chemin = sortie / fichier
        if not chemin.exists():
            continue
        with open(chemin, encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                if d["relation"] in ("place of birth", "place of death", "place of burial"):
                    chaine = d["phrase"][d["debut_objet"]:fin_de_la_chaine_de_lieux(d["phrase"], d["fin_objet"])]
                    lieux.add(normaliser_lexique(chaine))
                    lieux.update(normaliser_lexique(m) for m in chaine.split(",") if m.strip())
    lieux.discard("")
    resultat = {"lieux": sorted(lieux), "pays": sorted(pays), "prenoms": dict(sorted(prenoms.items()))}
    (sortie / "lexiques.json").write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
    return {"lieux": len(lieux), "pays": len(pays), "prenoms": len(prenoms)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data/jeux/2wiki", help="le dossier qui contient train.json et dev.json")
    p.add_argument("--sortie", type=Path, default=RACINE_POC / "data/jeux/2wiki/supervision")
    p.add_argument("--processus", type=int, default=4)
    p.add_argument("--minimum", type=int, default=MINIMUM_PAR_RELATION, help="faits de preuve dans train pour garder une relation")
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--declencheurs", action="store_true",
                   help="n'écrire que train.declencheurs.jsonl (les positifs des déclencheurs sûrs, à côté de train.jsonl)")
    p.add_argument("--lexiques", action="store_true", help="n'écrire que lexiques.json (lieux, pays, prénoms des faits de train)")
    a = p.parse_args(argv)
    if a.lexiques:
        print(construire_lexiques(a.jeu, a.sortie))
        return
    if a.declencheurs:
        stats = construire_declencheurs(a.jeu, a.sortie, a.processus, graine=a.graine)
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        return
    stats = construire(a.jeu, a.sortie, a.processus, a.minimum, a.graine)
    print(f"relations gardées ({len(stats['relations'])}) : {', '.join(stats['relations'])}")
    for source, s in stats["sources"].items():
        print(f"{source} : {s['positifs']} positifs, {s['negatifs']} négatifs (sur {s['negatifs_candidats']} candidats), "
              f"part des faits sans phrase {100 * s['part_sans_phrase_totale']:.1f} %, {s['duree_s']} s")
        for relation, n in s["exemples_par_relation"].items():
            print(f"  {relation:24s} {n:7d} positifs   faits {s['faits_de_preuve'][relation]:7d}   sans phrase {100 * s['part_sans_phrase'][relation]:5.1f} %")
    print(f"durée totale {stats['duree_totale_s']} s")


if __name__ == "__main__":
    main()
