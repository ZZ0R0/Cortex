"""Le lecteur au niveau du paragraphe : « article entier → mentions, entités, faits » (PLAN-INTELLECT §8.8 étape 3, §7.4).

À quoi ça sert : le lecteur actuel (`lecteur.py`) juge une paire (sujet, objet) dans UNE phrase, sur des noms déjà découpés par les règles
(fusion des noms propres de spaCy) et des pronoms déjà ramenés. Ses manques tracés (audit 2) : le fait est dans une autre phrase que le nom
du sujet (« This film was written by Nino Stresa and directed by Giuseppe Vari » : coréférence, ≈ 375 faits), le nom est mal découpé
(« santa cruz department bolivia » : fusion, ≈ 305), le rôle est lu à l'envers. Ce lecteur lit l'article entier et apprend les trois étapes
que les règles faisaient : (a) où commencent et finissent les noms, (b) quelles mentions désignent la même entité (le titre de l'article est
toujours l'entité 0 ; « he », « the film », le nom de famille seul s'y rattachent), (c) les faits entre entités, sens compris, à partir de
toutes leurs mentions.

Exemple : titre « Il ladro di Bagdad (film) », texte « Il ladro di Bagdad is a 1961 film. This film was written by Nino Stresa and directed
by Giuseppe Vari. » → mentions « Il ladro di Bagdad » (nom), « 1961 » (date), « This film » (description), « Nino Stresa », « Giuseppe
Vari » ; entités : 0 = {Il ladro di Bagdad, This film}, 1 = {1961}, 2 = {Nino Stresa}, 3 = {Giuseppe Vari} ; faits (0, publication date, 1),
(0, director, 3).

L'architecture (la plus simple qui fait les trois choses) : UN encodeur de jetons (attention sur tout le paragraphe, 512 jetons au plus,
découpé en fenêtres qui se recouvrent au-delà) et trois têtes légères sur ses états. Un seul encodeur parce que les trois décisions ont
besoin du même contexte (« directed by » près de « Giuseppe Vari », « This film » qui ouvre la phrase) ; des têtes séparées parce que
chacune a une sortie de forme différente :
- **les mentions** : une étiquette par jeton (BIO : début, intérieur, hors), par genre (nom, date, pronom, description) — la fusion devient
  apprise ;
- **le regroupement** : pour chaque mention, un score contre chaque mention précédente (au plus `ANTECEDENTS_MAX`) et contre le titre, plus
  « nouvelle entité » à 0 (le classement d'antécédents de Lee et al., 2017) ; on suit la meilleure ;
- **les faits** : pour chaque paire ordonnée d'entités (sujet, objet), un score par relation pour chaque paire de leurs mentions (au plus
  `PAIRES_PAR_ENTITES` paires, les plus proches), réunis par logsumexp (la paire de mentions qui dit le fait l'emporte : « directed by Giuseppe
  Vari » avec « This film ») ; 26 sorties indépendantes (sigmoïdes : un film peut avoir « country » et « country of origin »), seuils par
  relation calés pour une précision ≥ 90 % sur la validation.

Le jeton : `\\w+` ou un signe de ponctuation (la virgule et la parenthèse comptent pour les noms : « St Austell, Cornwall ») ; il porte la
table hachée de son mot en minuscules (`lecteur.hacher`), le plongement takalaya du mot quand il est une notion (la table figée du lecteur
actuel), sa forme (minuscule, Majuscule, MAJUSCULES, chiffres, ponctuation), son segment (titre ou texte) et sa position.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.dates import MOIS  # noqa: E402
from ingestion.lecteur import RELATIONS, RELATIONS_DATE, SEAUX, TablePlongements, hacher  # noqa: E402

# ── les sorties ──
INDICE_RELATION = {r: i for i, r in enumerate(RELATIONS)}
EST_RELATION_DATE = np.array([r in RELATIONS_DATE for r in RELATIONS])
# deux relations que 2Wiki emploie l'une pour l'autre : le pays d'un film est « country » dans une question, « country of origin » dans
# une autre ; une paire qui porte l'une n'apprend pas que l'autre est fausse
RELATIONS_VOISINES = {"country": ("country of origin",), "country of origin": ("country",)}
GENRES = ("nom", "date", "pronom", "description", "titre")      # genre d'une mention ; « titre » : la mention du titre en tête
INDICE_GENRE = {g: i for i, g in enumerate(GENRES)}
# les étiquettes BIO des jetons du texte : 0 hors, puis (début, intérieur) pour chacun des quatre premiers genres
ETIQUETTE_HORS = 0
NB_ETIQUETTES = 1 + 2 * 4
IGNORE = -100

# ── le lecteur V2 (PLAN §8.16) : les 100 relations les plus fréquentes du jeu V2 Wikipédia × Wikidata, plus « autre » ──
# l'ordre : les effectifs des faits gardés du dev du jeu V2 (country 20 087 … facet of 163 ; les 100 font 92,9 % des faits gardés) ; les
# 26 relations du lecteur V1 y sont toutes, sous leur nom (« founder », le libellé Wikidata actuel de P112, est renommé « founded by »)
RELATIONS_V2_CENT: tuple[str, ...] = (
    "country", "occupation", "date of birth", "located in the administrative territorial entity", "instance of", "country of citizenship",
    "date of death", "educated at", "place of birth", "member of sports team", "taxon rank", "contains the administrative territorial entity",
    "sport", "publication date", "genre", "inception", "performer", "cast member", "country of origin", "position played on team / speciality",
    "employer", "position held", "award received", "location", "parent taxon", "participant in", "subclass of", "part of",
    "member of political party", "point in time", "director", "field of work", "place of death", "shares border with", "headquarters location",
    "form of creative work", "member of", "record label", "country for sport", "spouse", "author", "father", "named after", "work location",
    "participated in conflict", "heritage designation", "start of work period", "operator", "population", "league or competition",
    "screenwriter", "start time", "historic county", "owned by", "instrument", "date of official opening", "residence", "child", "producer",
    "sibling", "place of burial", "has part(s)", "end time", "platform", "composer", "military branch", "languages spoken, written or signed",
    "publisher", "cause of death", "original broadcaster", "notable work", "main subject", "contains settlement", "applies to jurisdiction",
    "sports discipline competed in", "place of publication", "sports season of league or competition", "part of the series", "creator",
    "manufacturer", "single taken from the album or EP", "founded by", "connecting line", "location of formation", "religion or worldview",
    "follows", "distributed by", "developer", "capital", "mouth of the watercourse", "writing language", "mother", "has use",
    "dissolved, abolished or demolished", "located in/on physical feature", "significant event", "competition class", "student of",
    "different from", "facet of")
RELATION_AUTRE = "autre"
RELATIONS_V2_DATE = frozenset({"date of birth", "date of death", "publication date", "inception", "point in time", "start of work period",
                               "start time", "date of official opening", "end time", "dissolved, abolished or demolished"})
RELATIONS_V2_VALEUR = frozenset({"population"})
RENOMMER_V2 = {"founder": "founded by"}
GENRES_V2 = ("nom", "date", "pronom", "description", "valeur", "titre")
SEAUX_V2 = 1 << 18
PRONOMS_DU_TEXTE = frozenset({"he", "him", "his", "himself", "she", "her", "hers", "herself", "it", "its", "itself", "they", "them", "their",
                              "theirs", "themselves"})
DESCRIPTION_V2 = re.compile(r"(?<!\w)(?:the|this|that)\s+(?:film|movie|album|song|single|novel|book|series|show|play|opera|musical|"
                            r"documentary|game|poem|painting|band|group|company|magazine|newspaper|journal|station|programme|program|"
                            r"sitcom|drama|comedy|anime|manga|ep)(?!\w)", re.IGNORECASE)


_MOIS_ECRITS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_DU_TEXTE = re.compile(rf"\b(?:\d{{1,2}}\s+)?(?:{_MOIS_ECRITS})(?:\s+\d{{1,2}},?)?\s+\d{{3,4}}\b|\b(?:1[0-9]{{3}}|20[0-9]{{2}})\b")
NOMBRE_DU_TEXTE = re.compile(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b|\b\d{5,}\b")


def dates_et_nombres_negatifs(ligne: dict) -> list[tuple[int, int, str]]:
    """Les dates écrites dans un paragraphe V2 que l'alignement n'a pas marquées : (début, fin, « date »).

    À quoi ça sert : l'alignement V2 ne pose une mention de date ou de nombre QUE pour un fait du sujet (toutes les dates et quantités
    Wikidata du sujet y ont été cherchées) ; sans autre date, le lecteur apprend que toute date est un fait (essai du 26 octobre 2026 :
    « In 2002, she also placed first » lu « start of work period 2002 » à 0,99). Une date écrite et non alignée n'est pas une date Wikidata
    du sujet : elle devient une mention et un négatif (sujet, date). Exemple : « born 7 June 1981 (aligné) … In 2002, she … » → [(…, …,
    « date ») pour « 2002 »]. Une date dont l'année est celle d'une date déjà marquée n'est pas prise (« 1981 » plus loin peut être la
    même naissance), ni ce qui recouvre une mention. Les grands nombres (`NOMBRE_DU_TEXTE`) ne sont PAS pris : la population écrite est
    souvent un recensement plus ancien que celle de Wikidata (« Santa Elena de Uairén … 29,795 »), un négatif y serait faux."""
    texte = ligne["texte"]
    occupe = [(d, f) for d, f, *_ in ligne["mentions"]]
    annees = {a for d, f, g, _ in ligne["mentions"] if g in ("date", "valeur") for a in re.findall(r"\d{3,4}", texte[d:f])}
    sortie = []
    for motif, genre in ((DATE_DU_TEXTE, "date"),):
        for m in motif.finditer(texte):
            d, f = m.start(), m.end()
            if any(a < f and d < b for a, b in occupe) or any(a < f and d < b for a, b, _ in sortie):
                continue
            if genre == "date" and set(re.findall(r"\d{3,4}", m.group(0))) & annees:
                continue
            sortie.append((d, f, genre))
    return sortie


@dataclass(frozen=True)
class Schema:
    """Ce que le réseau sait dire : ses relations (et la nature de leur objet), les genres de ses mentions, la taille de sa table hachée.

    À quoi ça sert : le lecteur V1 (26 relations de 2Wiki, 4 genres de mention, 32 768 seaux) et le lecteur V2 (101 classes, un genre
    « valeur » pour les nombres, 262 144 seaux) partagent tout le code ; le schéma est écrit dans le fichier du modèle (`config["schema"]`),
    un fichier sans schéma est un V1. Exemple : `SCHEMA_V2.indice_relation["population"]` → 48 ; `SCHEMA_V2.natures[48]` → « valeur » ;
    la classe « autre » (une paire dont le fait est hors des 100) a la nature « toutes ».
    """
    nom: str
    relations: tuple[str, ...]
    natures: tuple[str, ...]
    genres: tuple[str, ...]
    seaux: int = SEAUX
    renommer: tuple[tuple[str, str], ...] = ()
    autre: str | None = None

    @cached_property
    def indice_relation(self) -> dict[str, int]:
        return {r: i for i, r in enumerate(self.relations)}

    @cached_property
    def indice_genre(self) -> dict[str, int]:
        return {g: i for i, g in enumerate(self.genres)}

    @property
    def nb_etiquettes(self) -> int:
        return 1 + 2 * (len(self.genres) - 1)

    @cached_property
    def tableau_natures(self) -> np.ndarray:
        return np.array(self.natures)

    def relation_apprise(self, relation: str) -> int | None:
        """L'indice d'une relation du jeu : renommée s'il le faut, « autre » hors de la liste (V2), rien (V1). Exemple (V2) : « founder » →
        l'indice de « founded by » ; « taxon common name » → l'indice de « autre »."""
        relation = dict(self.renommer).get(relation, relation)
        i = self.indice_relation.get(relation)
        if i is None and self.autre is not None:
            return self.indice_relation[self.autre]
        return i

    def hacher(self, jeton: str) -> int:
        """L'indice haché d'un jeton : celui du lecteur par phrase (`lecteur.hacher`) pour 32 768 seaux, sinon 1 + crc32 mod (seaux − 1)."""
        if self.seaux == SEAUX:
            return hacher(jeton)
        import zlib
        return 1 + zlib.crc32(jeton.encode()) % (self.seaux - 1)


SCHEMA_V1 = Schema("v1", RELATIONS, tuple("date" if r in RELATIONS_DATE else "nom" for r in RELATIONS), GENRES)
SCHEMA_V2 = Schema("v2", RELATIONS_V2_CENT + (RELATION_AUTRE,),
                   tuple("date" if r in RELATIONS_V2_DATE else "valeur" if r in RELATIONS_V2_VALEUR else "nom" for r in RELATIONS_V2_CENT)
                   + ("toutes",), GENRES_V2, SEAUX_V2, tuple(RENOMMER_V2.items()), RELATION_AUTRE)
SCHEMAS = {"v1": SCHEMA_V1, "v2": SCHEMA_V2}

# ── les jetons ──
JETON = re.compile(r"\w+|[^\w\s]")
FORME_VIDE, FORME_MINUSCULE, FORME_MAJUSCULE, FORME_CAPITALES, FORME_CHIFFRES, FORME_PONCTUATION, FORME_AUTRE, FORME_SPECIALE = range(8)
SEGMENT_SPECIAL, SEGMENT_TITRE, SEGMENT_TEXTE = range(3)

# ── les dimensions ──
D = 384
COUCHES = 6
TETES = 6
JETONS_MAX = 512
TITRE_MAX = 24
RECOUVREMENT = 128              # entre deux fenêtres d'un paragraphe trop long
ANTECEDENTS_MAX = 48
PAIRES_PAR_ENTITES = 8
NEGATIFS_DU_TITRE = 24          # à l'entraînement, par paragraphe : les paires « aucune » dont le sujet est le titre, tirées au sort
NEGATIFS_AUTRES = 24            # et les autres paires « aucune »
# un négatif V2 que le filtre n'a pas gardé (un côté est le sujet : « He worked for … Fox Film », Wikidata n'a pas l'employeur) : faux une
# fois sur deux à l'audit (16 sur 28), mais le filtre n'en garde AUCUN où le sujet est un côté — sans eux, le jeu V2 n'apprendrait jamais
# qu'une paire (sujet, X) peut n'avoir aucune relation. Ils comptent avec ce poids.
POIDS_NEGATIF_FAIBLE = 0.3
MENTIONS_MAX = 160
SEAUX_DISTANCE = (0, 1, 2, 3, 4, 5, 8, 16, 32, 64, 128, 256)   # + un seau « titre »
SEAU_TITRE = len(SEAUX_DISTANCE)
NB_SEAUX = len(SEAUX_DISTANCE) + 1

CHEMIN_MODELE_DEFAUT = RACINE_POC / "data" / "modeles" / "lecteur_paragraphe.pt"
CHEMIN_TABLE_DEFAUT = RACINE_POC / "data" / "modeles" / "lecteur.pt"   # la table des plongements takalaya du lecteur actuel


def jetons_du_texte(texte: str) -> list[tuple[str, int, int]]:
    """Les jetons d'un texte avec leurs positions en caractères : un mot (`\\w+`) ou un signe.
    Exemple : « Bradbury( March 23, 1886) » → [(Bradbury, 0, 8), ((, 8, 9), (March, 10, 15), (23, 16, 18), (,, 18, 19), (1886, 20, 24),
    (), 24, 25)]."""
    return [(m.group(0), m.start(), m.end()) for m in JETON.finditer(texte)]


def forme(jeton: str) -> int:
    """La forme d'un jeton : « paris » minuscule, « Paris » Majuscule, « BBC » MAJUSCULES, « 1886 » chiffres, « , » ponctuation."""
    if not jeton:
        return FORME_VIDE
    if not (jeton[0].isalnum() or jeton[0] == "_"):
        return FORME_PONCTUATION
    if jeton.isdigit():
        return FORME_CHIFFRES
    if jeton.islower():
        return FORME_MINUSCULE
    if jeton.isupper() and len(jeton) > 1:
        return FORME_CAPITALES
    if jeton[0].isupper():
        return FORME_MAJUSCULE
    return FORME_AUTRE


def seau_distance(distance: int) -> int:
    """Le seau d'une distance en jetons : 0, 1, 2, 3, 4, 5–7, 8–15, 16–31, 32–63, 64–127, 128–255, 256 et plus. Exemple : 40 → 8."""
    k = 0
    for i, borne in enumerate(SEAUX_DISTANCE):
        if distance >= borne:
            k = i
    return k


def numeros_de_phrase(jetons: list[tuple[str, int, int]]) -> list[int]:
    """Le rang de phrase de chaque jeton : une phrase finit sur « . », « ! » ou « ? » suivi d'un jeton à majuscule ou d'un chiffre.
    Exemple : « He died. She left in 1900. » → [0, 0, 0, 1, 1, 1, 1, 1]. Le même découpage à l'entraînement et à la lecture."""
    sortie, n = [], 0
    for k, (j, _, _) in enumerate(jetons):
        sortie.append(n)
        if j in ".!?" and k + 1 < len(jetons) and (jetons[k + 1][0][:1].isupper() or jetons[k + 1][0][:1].isdigit()):
            n += 1
    return sortie


# ── un paragraphe encodé ──

@dataclass
class Paragraphe:
    """Un paragraphe prêt pour le réseau : la suite [CLS] titre [SEP] texte en jetons (une fenêtre de `JETONS_MAX` au plus à
    l'entraînement), les traits de chaque jeton, et — à l'entraînement — les étiquettes BIO, les mentions, les entités et les faits.

    `mentions` : (premier jeton, dernier jeton exclu, genre, entité) dans la suite entière ; la mention 0 est toujours le titre (ses jetons en
    tête, genre « titre », entité 0). `entites_genre` : titre, nom, date ou pronom. `faits` : (sujet, objet) → indices des relations.
    """
    titre: str
    texte: str
    jetons: list[tuple[str, int, int]]          # les jetons du texte seul, avec leurs positions dans le texte
    decalage: int                               # le rang du premier jeton du texte dans la suite (2 + jetons du titre)
    haches: np.ndarray
    plong: np.ndarray
    formes: np.ndarray
    segments: np.ndarray
    phrases: np.ndarray                         # rang de phrase par jeton de la suite (−1 pour le titre et les spéciaux)
    etiquettes: np.ndarray | None = None
    mentions: list[tuple[int, int, int, int]] = field(default_factory=list)
    entites_genre: list[str] = field(default_factory=list)
    faits: dict[tuple[int, int], set[int]] = field(default_factory=dict)
    ignorer: set[tuple[int, int]] = field(default_factory=set)
    infos: dict = field(default_factory=dict)
    schema: Schema = SCHEMA_V1
    # le jeu V2 (`negatifs_explicites`) : seules les paires listées sont étiquetées — un fait (positif), un négatif gardé par le filtre
    # (« aucune ») ; une paire non listée n'apprend rien. Un fait que le filtre n'a pas gardé (`incertains`) ne compte ni pour ni contre.
    explicite: bool = False
    negatifs: set[tuple[int, int]] = field(default_factory=set)
    negatifs_faibles: set[tuple[int, int]] = field(default_factory=set)      # les négatifs que le filtre n'a pas gardés : poids réduit
    incertains: dict[tuple[int, int], set[int]] = field(default_factory=dict)
    classes_source: np.ndarray | None = None      # [R] : les classes que la source sait juger (un paragraphe de 2Wiki : les 26 du V1)


def encoder(titre: str, texte: str, table: TablePlongements, jetons_max: int | None = JETONS_MAX, schema: Schema = SCHEMA_V1,
            debut: int = 0) -> Paragraphe:
    """Un titre et un texte → un `Paragraphe` sans étiquettes ; `jetons_max` coupe le texte (à la lecture : `None`, le découpage en fenêtres
    se fait ensuite) ; `debut` : le premier jeton du texte gardé (une fenêtre tirée dans un paragraphe long, à l'entraînement).
    Exemple : (« Lothair II », « Lothair II (835 –) was the king … ») → suite [CLS] lothair ii [SEP] lothair ii ( 835 – ) …, décalage 4."""
    jt_titre = jetons_du_texte(titre)[:TITRE_MAX]
    jt = jetons_du_texte(texte)[debut:]
    decalage = 2 + len(jt_titre)
    if jetons_max is not None:
        jt = jt[:max(0, jetons_max - decalage)]
    suite = ["[CLS]"] + [j for j, _, _ in jt_titre] + ["[SEP]"] + [j for j, _, _ in jt]
    bas = [s.lower() for s in suite]
    formes = [FORME_SPECIALE] + [forme(j) for j, _, _ in jt_titre] + [FORME_SPECIALE] + [forme(j) for j, _, _ in jt]
    segments = [SEGMENT_SPECIAL] + [SEGMENT_TITRE] * len(jt_titre) + [SEGMENT_SPECIAL] + [SEGMENT_TEXTE] * len(jt)
    phrases = [-1] * decalage + numeros_de_phrase(jt)
    return Paragraphe(titre, texte, jt, decalage, np.array([schema.hacher(j) for j in bas], np.int64), np.array(table.indices(bas), np.int64),
                      np.array(formes, np.int64), np.array(segments, np.int64), np.array(phrases, np.int64),
                      mentions=[(1, max(2, decalage - 1), schema.indice_genre["titre"], 0)], schema=schema)


def etendue_en_jetons(jetons: list[tuple[str, int, int]], debut: int, fin: int) -> tuple[int, int] | None:
    """Les jetons (premier, dernier exclu) qui recouvrent les caractères [debut, fin) ; rien si aucun. Recherche dichotomique sur les débuts.
    Exemple : jetons de « Robert N. Bradbury( » et (0, 18) → (0, 4) : Robert, N, ., Bradbury."""
    import bisect
    debuts = [a for _, a, _ in jetons]
    i = bisect.bisect_right(debuts, debut) - 1
    i = max(i, 0)
    while i < len(jetons) and jetons[i][2] <= debut:
        i += 1
    j = i
    while j < len(jetons) and jetons[j][1] < fin:
        j += 1
    return (i, j) if j > i else None


def entites_fusionnees(ligne: dict) -> list[int]:
    """Le rang d'entité de chaque entité d'une ligne V2 après fusion des noms propres non résolus écrits pareil : l'alignement V2 crée une
    entité par occurrence d'un nom sans élément Wikidata (« Paris » deux fois → deux entités) ; le regroupement apprendrait que la seconde
    est une « nouvelle entité ». Exemple : entités [titre, Warsaw (Q270), Arabic (None), arabic (None)] → [0, 1, 2, 2]."""
    sortie, vus = [], {}
    for e, x in enumerate(ligne["entites"]):
        if e and x.get("qid") is None and x.get("genre") == "nom":
            cle = cle_de_nom(x.get("nom") or "")
            sortie.append(vus.setdefault(cle, e))
        else:
            sortie.append(e)
    return sortie


def encoder_ligne(ligne: dict, table: TablePlongements, schema: Schema = SCHEMA_V1, hasard=None) -> Paragraphe:
    """Une ligne du jeu (`jeux/supervision_paragraphe.py`, ou le jeu V2 `jeux/wikidata_aligner.py`) → un `Paragraphe` étiqueté, coupé à
    `JETONS_MAX` jetons.

    Exemple : la ligne « Lothair II » (mentions « Lothair II » → 0, « Ermengarde of Tours » → 1, fait (0, mother, 1)) → étiquettes B-nom
    I-nom sur « Lothair II », B-nom I-nom I-nom sur « Ermengarde of Tours », les mentions en jetons, faits {(0, 1): {mother}}.
    Ce qu'elle fait : chaque mention en caractères devient une étendue de jetons ; une mention coupée par la fin de la fenêtre ou qui recouvre
    une mention déjà placée est écartée ; une entité sans mention restante perd ses faits (sauf le titre, qui a toujours la sienne).
    Une ligne V2 (`negatifs_explicites`) : ses négatifs gardés deviennent les seules paires « aucune » ; un fait non gardé par le filtre est
    incertain (ni positif ni négatif) ; un fait hors des relations du schéma est « autre » ; les jetons hors mention que l'alignement ne
    marque jamais (chiffres, mois, pronoms, « the film ») n'ont pas d'étiquette (ils sont parfois des mentions que V2 n'a pas posées) ; les
    noms propres non résolus écrits pareil sont une seule entité. `hasard` (l'entraînement) : un paragraphe plus long que la fenêtre est lu
    une fois sur deux depuis un jeton tiré au sort (sinon ses faits de la fin ne seraient jamais vus).
    Une ligne V1 lue par le schéma V2 : seules les 26 relations V1 y sont jugées (`classes_source`).
    """
    explicite = bool(ligne.get("negatifs_explicites"))
    debut = 0
    if hasard is not None:
        n_texte = len(jetons_du_texte(ligne["texte"]))
        place = JETONS_MAX - 2 - min(TITRE_MAX, len(jetons_du_texte(ligne["titre"])))
        if n_texte > place and hasard.random() < 0.5:
            debut = hasard.randrange(0, n_texte - place + 1)
    p = encoder(ligne["titre"], ligne["texte"], table, schema=schema, debut=debut)
    p.explicite = explicite
    indice_genre = schema.indice_genre
    n = len(p.jetons)
    etiquettes = np.full(len(p.haches), IGNORE, np.int64)
    etiquettes[p.decalage:] = ETIQUETTE_HORS
    pris = np.zeros(n, bool)
    rang = entites_fusionnees(ligne) if explicite else list(range(len(ligne["entites"])))
    mentions_de_la_ligne = [tuple(m) for m in ligne["mentions"]]
    entites_genre = [x["genre"] for x in ligne["entites"]]
    synthetiques = set()
    if explicite:
        for d, f, genre in dates_et_nombres_negatifs(ligne):
            e = len(rang)
            rang.append(e)
            entites_genre.append(genre)
            synthetiques.add(e)
            mentions_de_la_ligne.append((d, f, genre, e))
    for d, f, genre, e in sorted(mentions_de_la_ligne):
        etendue = etendue_en_jetons(p.jetons, d, f)
        if etendue is None or etendue[1] > n or pris[etendue[0]:etendue[1]].any() or p.jetons[etendue[1] - 1][2] > f + 1 \
                or (debut and p.jetons[etendue[0]][1] > d + 1) or genre not in indice_genre:
            continue
        a, b = etendue
        pris[a:b] = True
        g = indice_genre[genre]
        etiquettes[p.decalage + a] = 1 + 2 * g
        etiquettes[p.decalage + a + 1:p.decalage + b] = 2 + 2 * g
        p.mentions.append((p.decalage + a, p.decalage + b, g, rang[e] if 0 <= e < len(rang) else e))
        if len(p.mentions) >= MENTIONS_MAX:
            break
    if explicite:
        for k, (j, _, _) in enumerate(p.jetons):
            if not pris[k] and (j.isdigit() or j.lower() in MOIS or j.lower() in PRONOMS_DU_TEXTE):
                etiquettes[p.decalage + k] = IGNORE
    elif schema is not SCHEMA_V1:
        # une ligne V1 (2Wiki) ne marque pas les noms communs objets d'un fait (« politician », « village ») : sans étiquette, pour ne
        # pas apprendre au lecteur V2 qu'ils sont « hors » quand le jeu V2 les marque
        for k, (j, _, _) in enumerate(p.jetons):
            if not pris[k] and j[:1].islower():
                etiquettes[p.decalage + k] = IGNORE
        for m in DESCRIPTION_V2.finditer(ligne["texte"]):
            etendue = etendue_en_jetons(p.jetons, m.start(), m.end())
            if etendue:
                for k in range(*etendue):
                    if not pris[k]:
                        etiquettes[p.decalage + k] = IGNORE
    p.etiquettes = etiquettes
    p.entites_genre = entites_genre
    presentes = {m[3] for m in p.mentions}
    v1_dans_v2 = schema is not SCHEMA_V1 and not explicite
    for fait in ligne["faits"]:
        h, r, t = fait[0], fait[1], fait[2]
        h, t = (rang[h], rang[t]) if explicite else (h, t)
        garde = bool(fait[8]) if len(fait) > 8 else True
        k = schema.relation_apprise(r) if not v1_dans_v2 else schema.indice_relation.get(r if r in INDICE_RELATION else "")
        if h not in presentes or t not in presentes or k is None:
            continue
        (p.faits if garde else p.incertains).setdefault((h, t), set()).add(k)
    p.ignorer = {(h, t) for h, t in ligne["ignorer"]}
    if explicite:
        p.negatifs = {(rang[h], rang[t]) for h, t, garde in ligne.get("negatifs", []) if garde and rang[h] in presentes
                      and rang[t] in presentes and (rang[h], rang[t]) not in p.faits}
        p.negatifs |= {(0, e) for e in synthetiques if e in presentes}
        faibles = {(rang[h], rang[t]) for h, t, garde in ligne.get("negatifs", []) if not garde}
        # un nom propre non résolu de l'article : s'il était l'objet d'un fait Wikidata du sujet sous ce nom, l'alignement l'aurait résolu
        # (« FHM », « Peoples 50 » dans l'article d'Anna Kournikova, lus « sports discipline competed in » à 0,8 après une époque sans eux)
        faibles |= {(0, rang[e]) for e, x in enumerate(ligne["entites"]) if e and x.get("qid") is None and x.get("genre") == "nom"}
        p.negatifs_faibles = {(h, t) for h, t in faibles if h != t and h in presentes and t in presentes and (h, t) not in p.faits
                              and (h, t) not in p.negatifs}
    if v1_dans_v2:
        p.classes_source = np.array([r in INDICE_RELATION for r in schema.relations])
    return p


# ── les tableaux d'un lot ──

def paires_d_entites(p: Paragraphe, entites_mentions: dict[int, list[int]], entites_genre: list[str]) -> list[tuple[int, int]]:
    """Les paires ordonnées (sujet, objet) d'entités à juger : le sujet n'est ni une date ni un pronom seul, l'objet n'est pas un pronom
    seul, les deux ont au moins une mention, la paire n'est pas ignorée. Exemple : entités {0 titre, 1 nom, 2 date} → (0, 1), (0, 2), (1, 0),
    (1, 2)."""
    sortie = []
    for h, mh in entites_mentions.items():
        if entites_genre[h] in ("date", "pronom") or not mh:
            continue
        for t, mt in entites_mentions.items():
            if t == h or not mt or entites_genre[t] == "pronom" or (h, t) in p.ignorer:
                continue
            sortie.append((h, t))
    return sortie


def tableaux_du_lot(paragraphes: list[Paragraphe], longueur: int | None = None, avec_etiquettes: bool = True,
                    echantillonner: bool = False, parties: tuple[str, ...] = ("coref", "relations")) -> dict:
    """Les tableaux rectangulaires d'un lot : jetons [B, L] ; mentions à plat (début, fin en indices à plat b·L + t, genre) ; pour le
    regroupement, chaque mention (sauf le titre) et ses antécédents [A, K] ; pour les faits, chaque paire d'entités et ses paires de mentions
    [P, Q] avec les seaux de distance en jetons et en phrases, le masque des classes permises (une date ne porte qu'une relation de date) et,
    à l'entraînement, les étiquettes [A, K+1] et [P, 26]. `echantillonner` (l'entraînement) : toutes les paires qui portent un fait, et
    au plus `NEGATIFS_DU_TITRE` + `NEGATIFS_AUTRES` paires « aucune » par paragraphe, tirées au sort (un paragraphe qui énumère 80 films
    aurait 6 000 paires). `parties` : les tableaux à construire au-delà des jetons et des mentions (à la lecture, le regroupement d'abord,
    les faits ensuite, quand les entités sont connues).

    Exemple : deux paragraphes de 40 et 70 jetons → L = 70 ; la mention « Giuseppe Vari » du second, jetons 31–33, a les indices à plat
    70 + 31 et 70 + 33.
    """
    B = len(paragraphes)
    L = longueur or max(len(p.haches) for p in paragraphes)
    R = len(paragraphes[0].schema.relations) if paragraphes else len(RELATIONS)
    t = {k: np.zeros((B, L), np.int64) for k in ("haches", "plong", "formes", "segments")}
    t["vide"] = np.ones((B, L), bool)
    etiquettes = np.full((B, L), IGNORE, np.int64)
    m_debut, m_fin, m_genre = [], [], []
    base_mention = []
    for b, p in enumerate(paragraphes):
        n = len(p.haches)
        for k in ("haches", "plong", "formes", "segments"):
            t[k][b, :n] = getattr(p, k)
        t["vide"][b, :n] = False
        if p.etiquettes is not None:
            etiquettes[b, :n] = p.etiquettes
        base_mention.append(len(m_debut))
        for a, z, g, _ in p.mentions:
            m_debut.append(b * L + a)
            m_fin.append(b * L + z)
            m_genre.append(g)
    t["etiquettes"] = etiquettes
    t["m_debut"] = np.array(m_debut, np.int64)
    t["m_fin"] = np.array(m_fin, np.int64)
    t["m_genre"] = np.array(m_genre, np.int64)
    # le regroupement : colonne 0 « nouvelle entité », colonne 1 le titre, colonnes 2… les mentions i − K … i − 1 (−1 avant la première)
    K = ANTECEDENTS_MAX
    anaphores, antecedents, distances, cibles = [], [], [], []
    for b, p in enumerate(paragraphes if "coref" in parties else []):
        M = len(p.mentions)
        if M < 2:
            continue
        base = base_mention[b]
        debuts = np.array([m[0] for m in p.mentions])
        fins = np.array([m[1] for m in p.mentions])
        i = np.arange(1, M)
        precedents = i[:, None] - K + np.arange(K)[None, :]
        valides = precedents >= 1
        cand = np.concatenate([np.zeros((M - 1, 1), np.int64), np.where(valides, precedents, 0)], 1)
        ant = np.where(np.concatenate([np.ones((M - 1, 1), bool), valides], 1), base + cand, -1)
        dist = np.searchsorted(SEAUX_DISTANCE, np.maximum(debuts[i][:, None] - fins[cand], 0), side="right") - 1
        dist[:, 0] = SEAU_TITRE
        anaphores.append(base + i)
        antecedents.append(ant)
        distances.append(np.where(ant >= 0, dist, 0))
        if avec_etiquettes:
            ent = np.array([m[3] for m in p.mentions])
            bons = (ent[cand] == ent[i][:, None]) & (ant >= 0)
            cibles.append(np.concatenate([~bons.any(1, keepdims=True), bons], 1))
    t["c_anaphore"] = np.concatenate(anaphores) if anaphores else np.zeros(0, np.int64)
    t["c_antecedents"] = np.concatenate(antecedents) if antecedents else np.zeros((0, K + 1), np.int64)
    t["c_distances"] = np.concatenate(distances) if distances else np.zeros((0, K + 1), np.int64)
    if avec_etiquettes:
        t["c_cibles"] = np.concatenate(cibles) if cibles else np.zeros((0, K + 2), bool)
    # les faits
    Q = PAIRES_PAR_ENTITES
    morceaux: dict[str, list] = {k: [] for k in ("paires", "masque", "dist", "phr", "classes", "etiquettes", "poids")}
    r_qui: list[tuple[int, int, int]] = []
    hasard = np.random.default_rng() if echantillonner else None
    for b, p in enumerate(paragraphes if "relations" in parties else []):
        x = paires_de_mentions(p, base_mention[b], avec_etiquettes, hasard)
        if x is None:
            continue
        for k in morceaux:
            if k in x:
                morceaux[k].append(x[k])
        r_qui += [(b, h, tt) for h, tt in x["qui"]]
    t["r_paires"] = np.concatenate(morceaux["paires"]) if morceaux["paires"] else np.zeros((0, Q, 2), np.int64)
    t["r_masque"] = np.concatenate(morceaux["masque"]) if morceaux["masque"] else np.zeros((0, Q), bool)
    t["r_distances"] = np.concatenate(morceaux["dist"]) if morceaux["dist"] else np.zeros((0, Q), np.int64)
    t["r_phrases"] = np.concatenate(morceaux["phr"]) if morceaux["phr"] else np.zeros((0, Q), np.int64)
    t["r_classes"] = np.concatenate(morceaux["classes"]) if morceaux["classes"] else np.zeros((0, R), bool)
    t["r_qui"] = r_qui
    if avec_etiquettes:
        t["r_etiquettes"] = np.concatenate(morceaux["etiquettes"]) if morceaux["etiquettes"] else np.zeros((0, R), np.float32)
        t["r_poids"] = np.concatenate(morceaux["poids"]) if morceaux["poids"] else np.zeros((0, R), np.float32)
    return t


def paires_de_mentions(p: Paragraphe, base: int, avec_etiquettes: bool, hasard=None) -> dict | None:
    """Les paires d'entités d'un paragraphe (`paires_d_entites`, en numpy) et, pour chacune, ses `PAIRES_PAR_ENTITES` paires de mentions les
    plus proches en jetons (la mention du titre en dernier : elle est loin de tout), avec les seaux de distance en jetons et en phrases,
    le masque des classes et les étiquettes. `hasard` (l'entraînement) : toutes les paires qui portent un fait, et au plus
    `NEGATIFS_DU_TITRE` + `NEGATIFS_AUTRES` paires « aucune » tirées au sort.
    Exemple : entités 0 = {titre, « This film »}, 3 = {« Giuseppe Vari »} → la paire (0, 3) et ses deux paires de mentions, « This film » ×
    « Giuseppe Vari » d'abord (distance 9 jetons), le titre × « Giuseppe Vari » ensuite."""
    Q = PAIRES_PAR_ENTITES
    M = len(p.mentions)
    if M < 2:
        return None
    debuts = np.array([m[0] for m in p.mentions])
    genres = np.array([m[2] for m in p.mentions])
    ent = np.array([m[3] for m in p.mentions])
    E = int(ent.max()) + 1
    if E < 2:
        return None
    schema = p.schema
    indice_genre = schema.indice_genre
    genre_e = list(p.entites_genre) + ["nom"] * max(0, E - len(p.entites_genre))
    tete_ok = np.array([g not in ("date", "pronom", "valeur") for g in genre_e[:E]])
    queue_ok = np.array([g != "pronom" for g in genre_e[:E]])
    nature_e = np.array(["date" if g == "date" else "valeur" if g == "valeur" else "nom" for g in genre_e[:E]], dtype=object)
    for e in range(E):       # une entité dont toutes les mentions sont des dates (des nombres) est une date (une valeur)
        mm = genres[ent == e]
        for g in ("date", "valeur"):
            if g in indice_genre and len(mm) and (mm == indice_genre[g]).all():
                nature_e[e] = g
                tete_ok[e] = False
    I, J = np.meshgrid(np.arange(M), np.arange(M), indexing="ij")
    I, J = I.ravel(), J.ravel()
    garde = (ent[I] >= 0) & (ent[J] >= 0)
    I, J = I[garde], J[garde]
    garde = (ent[I] != ent[J]) & tete_ok[ent[I]] & queue_ok[ent[J]]
    I, J = I[garde], J[garde]
    groupe = ent[I] * E + ent[J]
    if p.ignorer:
        ignores = np.array([h * E + t for h, t in p.ignorer if h < E and t < E], np.int64)
        garde = ~np.isin(groupe, ignores)
        I, J, groupe = I[garde], J[garde], groupe[garde]
    if p.explicite and avec_etiquettes:       # V2 : seules les paires listées (faits gardés, négatifs gardés) sont jugées
        listees = np.array([h * E + t for h, t in list(p.faits) + list(p.negatifs) + list(p.negatifs_faibles) if h < E and t < E],
                           np.int64)
        garde = np.isin(groupe, listees)
        I, J, groupe = I[garde], J[garde], groupe[garde]
    if not len(I):
        return None
    dist = np.where(I == 0, 10 ** 6, np.abs(debuts[I] - debuts[J]))
    ordre = np.lexsort((dist, groupe))
    I, J, groupe, dist = I[ordre], J[ordre], groupe[ordre], dist[ordre]
    groupes, premier, inverse = np.unique(groupe, return_index=True, return_inverse=True)
    rang = np.arange(len(groupe)) - premier[inverse]
    if hasard is not None:
        faits = {h * E + t for h, t in p.faits}
        positifs = [k for k, g in enumerate(groupes) if int(g) in faits]
        du_titre = [k for k, g in enumerate(groupes) if int(g) not in faits and g // E == 0]
        autres = [k for k, g in enumerate(groupes) if int(g) not in faits and g // E != 0]
        if len(du_titre) > NEGATIFS_DU_TITRE:
            du_titre = list(hasard.choice(du_titre, NEGATIFS_DU_TITRE, replace=False))
        if len(autres) > NEGATIFS_AUTRES:
            autres = list(hasard.choice(autres, NEGATIFS_AUTRES, replace=False))
        choisis = np.array(sorted(positifs + du_titre + autres), np.int64)
        nouveau_rang = np.full(len(groupes), -1)
        nouveau_rang[choisis] = np.arange(len(choisis))
        garde = nouveau_rang[inverse] >= 0
        I, J, dist, rang, inverse = I[garde], J[garde], dist[garde], rang[garde], nouveau_rang[inverse[garde]]
        groupes = groupes[choisis]
    garde = rang < Q
    I, J, dist, rang, inverse = I[garde], J[garde], dist[garde], rang[garde], inverse[garde]
    P = len(groupes)
    R = len(schema.relations)
    paires = np.zeros((P, Q, 2), np.int64)
    masque = np.zeros((P, Q), bool)
    seaux = np.zeros((P, Q), np.int64)
    phr = np.zeros((P, Q), np.int64)
    paires[inverse, rang, 0] = base + I
    paires[inverse, rang, 1] = base + J
    masque[inverse, rang] = True
    seaux[inverse, rang] = np.where(I == 0, SEAU_TITRE, np.searchsorted(SEAUX_DISTANCE, np.minimum(dist, 10 ** 5), side="right") - 1)
    a, c = p.phrases[debuts[I]], p.phrases[debuts[J]]
    phr[inverse, rang] = np.where((a < 0) | (c < 0), 3, np.minimum(np.abs(a - c), 2))
    tetes, queues = groupes // E, groupes % E
    natures = schema.tableau_natures
    classes = (natures[None, :] == nature_e[queues].astype(str)[:, None]) | (natures[None, :] == "toutes")
    sortie = {"paires": paires, "masque": masque, "dist": seaux, "phr": phr, "classes": classes,
              "qui": list(zip(tetes.tolist(), queues.tolist()))}
    if avec_etiquettes:
        y = np.zeros((P, R), np.float32)
        poids = np.ones((P, R), np.float32)
        if p.classes_source is not None:
            poids *= p.classes_source[None, :]
        indice = schema.indice_relation
        for k, (h, t) in enumerate(sortie["qui"]):
            for r in p.faits.get((h, t), ()):
                y[k, r] = 1.0
                if not p.explicite:
                    for voisine in RELATIONS_VOISINES.get(schema.relations[r], ()):
                        if voisine in indice:
                            poids[k, indice[voisine]] = 0.0
            for r in p.incertains.get((h, t), ()):
                if not y[k, r]:
                    poids[k, r] = 0.0
            if (h, t) in p.negatifs_faibles:
                poids[k] *= POIDS_NEGATIF_FAIBLE
        sortie["etiquettes"] = y
        sortie["poids"] = poids
    return sortie


# ── le réseau ──

def _torch():
    import torch
    return torch


def construire_reseau(table: TablePlongements, d: int = D, couches: int = COUCHES, tetes: int = TETES, abandon: float = 0.1,
                      seaux: int | None = None, schema: Schema | str = SCHEMA_V1):
    """Le réseau (un `nn.Module` torch) : l'encodeur et ses trois têtes. Taille avec d = 384, 6 couches, schéma V1 : table hachée 12,6 M,
    couches 10,6 M, têtes ≈ 1,5 M — ≈ 25 M de paramètres appris, plus la table figée des plongements takalaya (18 419 × 128). Le schéma
    (`Schema`, ou son nom) fixe le nombre d'étiquettes, de genres et de relations, et la taille de la table hachée."""
    torch = _torch()
    schema = SCHEMAS[schema] if isinstance(schema, str) else schema
    seaux = seaux or schema.seaux
    nn = torch.nn

    def prendre(x, indices):
        """`x[indices]` le long de la première dimension, par `index_select` : son gradient est une addition indexée, quand celui de
        `x[indices]` trie les indices (29 % du temps de la carte à l'entraînement, mesuré le 26 octobre 2026)."""
        return x.index_select(0, indices.reshape(-1)).reshape(*indices.shape, x.shape[-1])

    def ffnn(entree: int, sortie: int):
        return nn.Sequential(nn.Linear(entree, d), nn.GELU(), nn.Dropout(abandon), nn.Linear(d, sortie))

    class Reseau(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.hache = nn.Embedding(seaux, d, padding_idx=0)
            self.plongements = nn.Embedding.from_pretrained(torch.tensor(np.asarray(table.vecteurs, np.float32)), freeze=True, padding_idx=0)
            self.projection = nn.Linear(table.vecteurs.shape[1], d, bias=False)
            self.formes = nn.Embedding(8, d)
            self.segments = nn.Embedding(3, d)
            self.positions = nn.Embedding(JETONS_MAX, d)
            self.norme = nn.LayerNorm(d)
            self.abandon = nn.Dropout(abandon)
            couche = nn.TransformerEncoderLayer(d, tetes, dim_feedforward=4 * d, dropout=abandon, batch_first=True, norm_first=True,
                                                activation="gelu")
            self.encodeur = nn.TransformerEncoder(couche, couches, enable_nested_tensor=False)
            self.norme_finale = nn.LayerNorm(d)
            self.tete_etiquettes = nn.Linear(d, schema.nb_etiquettes)
            self.mention = nn.Sequential(nn.Linear(3 * d, d), nn.GELU(), nn.LayerNorm(d))
            self.genres = nn.Embedding(len(schema.genres), d)
            self.dist_coref = nn.Embedding(NB_SEAUX, 32)
            self.tete_coref = ffnn(3 * d + 32, 1)
            self.dist_rel = nn.Embedding(NB_SEAUX, 32)
            self.phr_rel = nn.Embedding(4, 32)
            self.tete_relations = ffnn(3 * d + 64, len(schema.relations))

        def encoder(self, haches, plong, formes, segments, vide):
            """Les états des jetons [B, L, d]."""
            positions = torch.arange(haches.shape[1], device=haches.device).unsqueeze(0)
            x = self.hache(haches) + self.projection(self.plongements(plong)) + self.formes(formes) + self.segments(segments) \
                + self.positions(positions)
            x = self.abandon(self.norme(x))
            return self.norme_finale(self.encodeur(x, src_key_padding_mask=vide))

        def mentions(self, h, m_debut, m_fin, m_genre):
            """Les vecteurs des mentions [M, d] : début, fin, moyenne des états, plus le genre."""
            plat = h.reshape(-1, h.shape[-1]).float()
            cumul = torch.cat([torch.zeros_like(plat[:1]), plat.cumsum(0)])
            moyenne = (prendre(cumul, m_fin) - prendre(cumul, m_debut)) / (m_fin - m_debut).clamp(min=1).unsqueeze(-1).float()
            x = torch.cat([prendre(plat, m_debut), prendre(plat, m_fin - 1), moyenne], -1).to(h.dtype)
            return self.mention(x) + self.genres(m_genre)

        def coref(self, m, anaphore, antecedents, distances):
            """Les scores [A, K+2] : la colonne 0 est « nouvelle entité » (0), les autres les antécédents (−inf pour le remplissage)."""
            a = prendre(m, anaphore).unsqueeze(1).expand(-1, antecedents.shape[1], -1)
            c = prendre(m, antecedents.clamp(min=0))
            s = self.tete_coref(torch.cat([a, c, a * c, self.dist_coref(distances)], -1)).squeeze(-1).float()
            s = s.masked_fill(antecedents < 0, -1e4)
            return torch.cat([torch.zeros_like(s[:, :1]), s], 1)

        def relations(self, m, paires, masque, distances, phrases, classes, morceau: int = 16384):
            """Les logits [P, 26] des paires d'entités : logsumexp sur leurs paires de mentions ; −1e4 pour les classes interdites. Sans
            gradient, par morceaux de `morceau` paires (un paragraphe de dev a jusqu'à 20 000 paires)."""
            if not torch.is_grad_enabled() and paires.shape[0] > morceau:
                return torch.cat([self.relations(m, paires[k:k + morceau], masque[k:k + morceau], distances[k:k + morceau],
                                                 phrases[k:k + morceau], classes[k:k + morceau]) for k in range(0, paires.shape[0], morceau)])
            i, j = prendre(m, paires[..., 0]), prendre(m, paires[..., 1])
            x = torch.cat([i, j, i * j, self.dist_rel(distances), self.phr_rel(phrases)], -1)
            s = self.tete_relations(x).float().masked_fill(~masque.unsqueeze(-1), -1e4)
            s = torch.logsumexp(s, 1)
            return s.masked_fill(~classes, -1e4)

    return Reseau()


def tenseurs(t: dict, appareil: str) -> dict:
    """Les tableaux numpy d'un lot en tenseurs sur l'appareil (les champs non numériques restent tels quels)."""
    torch = _torch()
    return {k: (torch.as_tensor(v).to(appareil, non_blocking=True) if isinstance(v, np.ndarray) else v) for k, v in t.items()}


# ── la lecture ──

@dataclass
class Lecture:
    """Ce que le lecteur rend pour un paragraphe : les mentions (début et fin en caractères dans le texte, genre, entité — −1 : un pronom ou
    une description qui ne se rattache à rien), les entités (nom représentant, genre, mentions) et les faits (sujet, relation, objet,
    confiance), les entités désignées par leur rang. L'entité 0 est le titre."""
    titre: str
    texte: str
    mentions: list[tuple[int, int, str, int]]
    entites: list[dict]
    faits: list[tuple[int, str, int, float]]

    def faits_nommes(self) -> list[tuple[str, str, str, float]]:
        """Les faits avec les noms représentants : [(« Il ladro di Bagdad (film) », « director », « Giuseppe Vari », 0.98)]."""
        return [(self.entites[h]["nom"], r, self.entites[t]["nom"], c) for h, r, t, c in self.faits]


def decoder_etiquettes(etiquettes: list[int]) -> list[tuple[int, int, int]]:
    """Les mentions (premier jeton, dernier exclu, genre) d'une suite d'étiquettes BIO ; un « intérieur » sans « début » du même genre ouvre
    une mention. Exemple : [0, 1, 2, 0, 3, 4, 4] → [(1, 3, nom), (4, 7, date)]."""
    sortie, courant = [], None
    for k, e in enumerate(list(etiquettes) + [ETIQUETTE_HORS]):
        if e == ETIQUETTE_HORS or e < 0:
            if courant:
                sortie.append(tuple(courant))
            courant = None
            continue
        genre, debut = (e - 1) // 2, (e - 1) % 2 == 0
        if debut or courant is None or courant[2] != genre:
            if courant:
                sortie.append(tuple(courant))
            courant = [k, k + 1, genre]
        else:
            courant[1] = k + 1
    return sortie


def regrouper(scores: np.ndarray, genres: list[int], noms_des_genres: tuple[str, ...] = GENRES) -> list[int]:
    """L'entité de chaque mention depuis les scores d'antécédents [M−1, K+2] (ligne i−1 : la mention i ; colonne 0 « nouvelle », colonne
    1 le titre, colonnes 2… les mentions i − K … i − 1). La mention 0 est le titre (entité 0). Une mention suit son meilleur antécédent ;
    « nouvelle » crée une entité pour un nom ou une date, et rien (−1) pour un pronom ou une description.
    Exemple : trois mentions [titre, « He » (pronom), « Paris » (nom)], « He » → titre, « Paris » → nouvelle → [0, 0, 1]."""
    K = ANTECEDENTS_MAX
    entites = [0]
    suivante = 1
    for i in range(1, len(genres)):
        k = int(np.argmax(scores[i - 1]))
        if k == 0:
            e = -1
        elif k == 1:
            e = 0
        else:
            e = entites[i - K + (k - 2)]
        if e < 0:
            if noms_des_genres[genres[i]] in ("pronom", "description"):
                e = -1
            else:
                e = suivante
                suivante += 1
        entites.append(e)
    return entites


def cle_de_nom(nom: str) -> str:
    """Minuscules, ponctuation en espaces : « John Tuchet, 6th Baron Audley » → « john tuchet 6th baron audley »."""
    return " ".join(re.sub(r"[^\w\s]", " ", (nom or "").lower()).split())


def formes_du_titre(titre: str) -> set[str]:
    """Les écritures du titre qui, écrites dans l'article, le désignent : entier, sans la parenthèse, avant la virgule.
    Exemple : « John Tuchet, 6th Baron Audley » → {john tuchet 6th baron audley, john tuchet} ; « Rush (1991 film) » → {rush 1991 film,
    rush}."""
    sans = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    return {c for c in (cle_de_nom(titre), cle_de_nom(sans), cle_de_nom(sans.split(",")[0])) if c}


def rattacher_au_titre(p: Paragraphe, entites: list[int]) -> list[int]:
    """Une entité dont une mention « nom » est écrite comme le titre (`formes_du_titre`) EST le titre : toutes ses mentions passent à
    l'entité 0. Exemple : l'article « John Tuchet, 6th Baron Audley » où le regroupement a fait de « John Tuchet, 6th Baron Audley, 3rd
    Baron » une autre entité → rattachée. Rend la nouvelle liste des entités par mention."""
    formes = formes_du_titre(p.titre)
    vers_titre = set()
    for (a, z, g, _), e in zip(p.mentions, entites):
        if e > 0 and p.schema.genres[g] == "nom":
            d, f = p.jetons[a - p.decalage][1], p.jetons[z - 1 - p.decalage][2]
            if cle_de_nom(p.texte[d:f]) in formes:
                vers_titre.add(e)
    return [0 if e in vers_titre else e for e in entites]


class LecteurParagraphe:
    """Un modèle entraîné, chargé depuis son fichier, qui lit des paragraphes par lots.

    Exemple : `LecteurParagraphe.charger().lire([(« Pervert! », « Pervert! is a 2005 comedy horror film directed by Jonathan Yudis. »)])`
    → [Lecture(entités [Pervert!, 2005, Jonathan Yudis], faits [(0, publication date, 1, 0.97), (0, director, 2, 0.99)])].
    """

    FENETRES_PAR_PASSE = 48          # fenêtres de `JETONS_MAX` jetons encodées ensemble au plus (la mémoire de la carte)

    def __init__(self, reseau, table: TablePlongements, seuils: dict[str, float], appareil: str, infos: dict,
                 schema: Schema = SCHEMA_V1) -> None:
        self.reseau = reseau
        self.table = table
        self.seuils = seuils
        self.appareil = appareil
        self.infos = infos
        self.schema = schema

    @classmethod
    def charger(cls, chemin: Path | str = CHEMIN_MODELE_DEFAUT, appareil: str | None = None) -> "LecteurParagraphe":
        torch = _torch()
        appareil = appareil or os.environ.get("CORTEX_LECTEUR_APPAREIL") or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(Path(chemin), map_location="cpu", weights_only=False)
        table = TablePlongements(sauve["table_mots"], np.asarray(sauve["table_vecteurs"], np.float16)[1:])
        config = dict(sauve.get("config", {}))
        schema = SCHEMAS[config.pop("schema", "v1")]
        reseau = construire_reseau(table, schema=schema, **config)
        reseau.load_state_dict(sauve["etat"])
        reseau.to(appareil).eval()
        return cls(reseau, table, sauve.get("seuils", {}), appareil, sauve.get("infos", {}), schema)

    def etats(self, paragraphes: list[Paragraphe]):
        """Les états des jetons de chaque paragraphe [B, L, d], L pouvant dépasser `JETONS_MAX` : un paragraphe trop long est lu par
        fenêtres de `JETONS_MAX` (titre répété en tête) qui se recouvrent de `RECOUVREMENT` jetons ; chaque jeton garde l'état de la fenêtre
        où il est le plus loin d'un bord. Les fenêtres passent dans l'encodeur par paquets de `FENETRES_PAR_PASSE` au plus (64 articles
        entiers de Wikipédia, soit plus de 1 000 fenêtres d'un coup, ne tenaient pas dans les 16 Go de la carte)."""
        torch = _torch()
        lignes, origine = [], []
        for b, p in enumerate(paragraphes):
            n_texte = len(p.jetons)
            place = JETONS_MAX - p.decalage
            if n_texte <= place:
                lignes.append(p)
                origine.append((b, 0, n_texte))
                continue
            pas = max(1, place - RECOUVREMENT)
            debut = 0
            while True:
                fin = min(n_texte, debut + place)
                q = Paragraphe(p.titre, p.texte, p.jetons[debut:fin], p.decalage,
                               np.concatenate([p.haches[:p.decalage], p.haches[p.decalage + debut:p.decalage + fin]]),
                               np.concatenate([p.plong[:p.decalage], p.plong[p.decalage + debut:p.decalage + fin]]),
                               np.concatenate([p.formes[:p.decalage], p.formes[p.decalage + debut:p.decalage + fin]]),
                               np.concatenate([p.segments[:p.decalage], p.segments[p.decalage + debut:p.decalage + fin]]),
                               p.phrases[:p.decalage].copy(), schema=p.schema)
                lignes.append(q)
                origine.append((b, debut, fin))
                if fin >= n_texte:
                    break
                debut += pas
        L = max(len(p.haches) for p in paragraphes)
        sortie = meilleur = None
        for k0 in range(0, len(lignes), self.FENETRES_PAR_PASSE):
            paquet = lignes[k0:k0 + self.FENETRES_PAR_PASSE]
            t = tableaux_du_lot(paquet, avec_etiquettes=False, parties=())
            x = tenseurs({k: t[k] for k in ("haches", "plong", "formes", "segments", "vide")}, self.appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                h = self.reseau.encoder(x["haches"], x["plong"], x["formes"], x["segments"], x["vide"])
            h = h.float()
            if sortie is None:
                sortie = torch.zeros((len(paragraphes), L, h.shape[-1]), device=h.device)
                meilleur = torch.full((len(paragraphes), L), -1.0, device=h.device)
            # une seule fenêtre (le cas de presque tous les paragraphes) : aucun bord, la marge vaut l'infini partout et chaque jeton prend
            # l'état de cette fenêtre — une copie, la même que le chemin général ci-dessous, faite pour tout le paquet d'un coup au lieu de dix
            # petits calculs par paragraphe et d'une synchronisation de l'indexation par masque (10,5 s sur 25,6 s pour 4 415 paragraphes
            # de 2Wiki, 28 octobre 2026) ; un paragraphe d'une seule fenêtre n'a qu'une ligne, `meilleur` ne sert qu'aux autres
            seules = [(r, b, paragraphes[b].decalage + fin) for r, (b, debut, fin) in enumerate(origine[k0:k0 + self.FENETRES_PAR_PASSE])
                      if debut == 0 and fin == len(paragraphes[b].jetons)]
            if seules:
                rangs = torch.tensor([r for r, _, _ in seules], device=h.device)
                cibles_b = torch.tensor([b for _, b, _ in seules], device=h.device)
                limites = torch.tensor([n for _, _, n in seules], device=h.device)
                garde = (torch.arange(h.shape[1], device=h.device)[None, :] < limites[:, None])[:, :, None]
                sortie[cibles_b, :h.shape[1]] = torch.where(garde, h[rangs], torch.zeros((), device=h.device))
            for r, (b, debut, fin) in enumerate(origine[k0:k0 + self.FENETRES_PAR_PASSE]):
                p = paragraphes[b]
                if debut == 0 and fin == len(p.jetons):
                    continue
                if debut == 0:
                    sortie[b, :p.decalage] = h[r, :p.decalage]
                n = fin - debut
                k = torch.arange(n, device=h.device)
                infini = torch.full_like(k, 10 ** 6)
                gauche = k if debut > 0 else infini                       # la distance au bord gauche de la fenêtre (aucun bord au début)
                droite = (n - 1 - k) if fin < len(p.jetons) else infini   # au bord droit (aucun bord à la fin du texte)
                marge = torch.minimum(gauche, droite).float()
                cibles = p.decalage + debut + k
                mieux = marge > meilleur[b, cibles]
                sortie[b, cibles[mieux]] = h[r, p.decalage + k[mieux]]
                meilleur[b, cibles[mieux]] = marge[mieux]
        return sortie

    def lire(self, paires: list[tuple[str, str]], lot: int = 64, jetons_par_lot: int = 32768) -> list[Lecture]:
        """Les lectures de paragraphes (titre, texte), par lots de `lot` au plus (triés par longueur) et d'au plus `jetons_par_lot` jetons
        de texte en tout (un article de 10 000 jetons fait un lot à lui seul)."""
        longueurs = [len(JETON.findall(texte)) + TITRE_MAX for _, texte in paires]
        ordre = sorted(range(len(paires)), key=lambda i: longueurs[i])
        sortie: list[Lecture | None] = [None] * len(paires)
        lots, courant = [], []
        for i in ordre:
            if courant and (len(courant) >= lot or (len(courant) + 1) * longueurs[i] > jetons_par_lot):
                lots.append(courant)
                courant = []
            courant.append(i)
        if courant:
            lots.append(courant)
        # le découpage en jetons du lot suivant (`encoder`, sur le processeur) se fait dans un fil pendant que le lot courant attend la carte
        # (la copie `.cpu()` relâche le verrou de Python) ; les lots et leur ordre ne changent pas
        from concurrent.futures import ThreadPoolExecutor
        def preparer(indices: list[int]) -> list[Paragraphe]:
            return [encoder(paires[i][0], paires[i][1], self.table, jetons_max=None, schema=self.schema) for i in indices]
        with ThreadPoolExecutor(max_workers=1) as fil:
            prochain = fil.submit(preparer, lots[0]) if lots else None
            for k, indices in enumerate(lots):
                paragraphes = prochain.result()
                prochain = fil.submit(preparer, lots[k + 1]) if k + 1 < len(lots) else None
                for i, lecture in zip(indices, self._lire_lot([paires[i] for i in indices], paragraphes)):
                    sortie[i] = lecture
        return sortie

    def _lire_lot(self, paires: list[tuple[str, str]], paragraphes: list[Paragraphe] | None = None) -> list[Lecture]:
        """Un lot : (1) les états et les étiquettes → les mentions ; (2) les vecteurs des mentions et les scores d'antécédents → les entités ;
        (3) les paires d'entités → les faits au-dessus des seuils (jamais la classe « autre »). `paragraphes` : les paires déjà découpées en
        jetons (`encoder`), sinon découpées ici."""
        torch = _torch()
        schema = self.schema
        if paragraphes is None:
            paragraphes = [encoder(titre, texte, self.table, jetons_max=None, schema=schema) for titre, texte in paires]
        R = len(schema.relations)
        with torch.no_grad():
            h = self.etats(paragraphes)
            etiquettes = self.reseau.tete_etiquettes(h).argmax(-1).cpu().numpy()
            for b, p in enumerate(paragraphes):
                n = p.decalage + len(p.jetons)
                for a, z, g in decoder_etiquettes(etiquettes[b, p.decalage:n]):
                    p.mentions.append((p.decalage + a, p.decalage + z, g, -1))
            L = h.shape[1]
            t = tableaux_du_lot(paragraphes, longueur=L, avec_etiquettes=False, parties=("coref",))
            x = tenseurs({k: t[k] for k in ("m_debut", "m_fin", "m_genre", "c_anaphore", "c_antecedents", "c_distances")}, self.appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                m = self.reseau.mentions(h, x["m_debut"], x["m_fin"], x["m_genre"])
                scores = self.reseau.coref(m, x["c_anaphore"], x["c_antecedents"], x["c_distances"]).float().cpu().numpy() \
                    if len(t["c_anaphore"]) else np.zeros((0, ANTECEDENTS_MAX + 2), np.float32)
            ligne = 0
            for p in paragraphes:
                n = len(p.mentions)
                entites = regrouper(scores[ligne:ligne + n - 1], [g for _, _, g, _ in p.mentions], schema.genres)
                ligne += n - 1
                entites = rattacher_au_titre(p, entites)
                p.mentions = [(a, z, g, e) for (a, z, g, _), e in zip(p.mentions, entites)]
                genres = {}
                for a, z, g, e in p.mentions:
                    if e < 0:
                        continue
                    genres.setdefault(e, set()).add(schema.genres[g])
                p.entites_genre = ["titre" if e == 0 else ("date" if genres.get(e) == {"date"} else "valeur" if genres.get(e) == {"valeur"}
                                                           else "pronom" if genres.get(e, set()) <= {"pronom", "description"} else "nom")
                                   for e in range(max(genres) + 1 if genres else 1)]
            t = tableaux_du_lot(paragraphes, longueur=L, avec_etiquettes=False, parties=("relations",))
            probabilites = np.zeros((0, R), np.float32)
            if len(t["r_qui"]):
                x = tenseurs({k: t[k] for k in ("m_debut", "m_fin", "m_genre", "r_paires", "r_masque", "r_distances", "r_phrases",
                                                 "r_classes")}, self.appareil)
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                    m = self.reseau.mentions(h, x["m_debut"], x["m_fin"], x["m_genre"])
                    logits = self.reseau.relations(m, x["r_paires"], x["r_masque"], x["r_distances"], x["r_phrases"], x["r_classes"])
                probabilites = torch.sigmoid(logits.float()).cpu().numpy()
        lectures = [self._lecture(p) for p in paragraphes]
        seuils = np.array([2.0 if r == schema.autre else self.seuils.get(r, 0.5) for r in schema.relations])
        for ligne, k in zip(*np.nonzero(probabilites >= seuils[None, :])):
            b, hh, tt = t["r_qui"][ligne]
            noms = lectures[b].entites
            if cle_de_nom(noms[hh]["nom"]) == cle_de_nom(noms[tt]["nom"]):
                continue            # « John Tuchet, 6th Baron Audley » père de lui-même : deux entités du même nom
            lectures[b].faits.append((hh, schema.relations[k], tt, float(probabilites[ligne, k])))
        self.dernieres_probabilites = (t["r_qui"], probabilites)
        return lectures

    @staticmethod
    def _lecture(p: Paragraphe) -> Lecture:
        """Les mentions en caractères et les entités nommées d'un paragraphe lu : le nom représentant d'une entité est le titre pour l'entité
        0, sinon sa mention « nom » la plus longue (ou sa première date, sa première valeur)."""
        mentions = []
        entites: list[dict] = [{"nom": p.titre, "genre": "titre", "mentions": []}]
        for a, z, g, e in p.mentions[1:]:
            d, f = p.jetons[a - p.decalage][1], p.jetons[z - 1 - p.decalage][2]
            mentions.append((d, f, p.schema.genres[g], e))
            if e < 0:
                continue
            while len(entites) <= e:
                entites.append({"nom": None, "genre": p.entites_genre[len(entites)] if len(entites) < len(p.entites_genre) else "nom",
                                "mentions": []})
            entites[e]["mentions"].append(len(mentions) - 1)
        for e, ent in enumerate(entites):
            if e == 0:
                continue
            textes = [(mentions[i][2], p.texte[mentions[i][0]:mentions[i][1]]) for i in ent["mentions"]]
            noms = [x for g, x in textes if g == "nom"]
            dates = [x for g, x in textes if g in ("date", "valeur")]
            ent["nom"] = max(noms, key=len) if noms else (dates[0] if dates else (textes[0][1] if textes else ""))
        return Lecture(p.titre, p.texte, mentions, entites, [])
