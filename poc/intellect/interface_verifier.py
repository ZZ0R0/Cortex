"""La vérification par relecture de l'interface générative : le garde-fou contre l'invention (PLAN-INTELLECT §8.6).

À quoi ça sert : l'interface générative écrit une phrase à partir de faits ; rien n'empêche un réseau d'écrire un nom, une date ou une
relation qu'on ne lui a pas donnés. Chaque phrase produite est donc **relue** avant de sortir, et rejetée si elle dit quelque chose que
l'entrée ne dit pas. Exemple : entrée (Kátia Lund, date of birth, 1966-03-13), (Kátia Lund, occupation, film director) ; la phrase
« Kátia Lund (born March 13, 1966 in Rio de Janeiro) is a Brazilian film director. » est rejetée : « Rio de Janeiro » et « Brazilian »
ne sont dans aucun fait, et le lecteur y lit (Kátia Lund, place of birth, Rio de Janeiro) et (Kátia Lund, country of citizenship,
Brazilian), deux faits absents de l'entrée.

Deux relectures, et ce qu'elles comptent :
1. **la relecture des mots** (`relire_mots`) : chaque nom propre de la phrase (mot à majuscule hors du premier mot-outil, « I » et les
   pronoms admis), chaque nombre et chaque date doit venir de l'entrée — une suite de mots qui est une suite contiguë des mots d'une valeur
   de l'entrée (le sujet, un objet, la question ; « Story » pour « Tim Story »), le gentilé d'un pays de l'entrée (« Norwegian » pour
   Norway) ou le pays d'un gentilé, une date dont l'année, et le mois et le jour s'ils sont écrits, sont ceux d'une date de l'entrée (« 1966 »
   pour 1966-03-13 ; « 12 May 1966 » pour 1966 seul est une invention). Ce qui reste est une **invention de mots** ;
2. **la relecture par le lecteur V2** (`Verificateur.relire`) : la phrase est lue par le lecteur au niveau du paragraphe
   (`ingestion/lecteur_paragraphe.py`, modèle `lecteur_paragraphe_v2.pt`), titre = chaque sujet de l'entrée tour à tour ; chaque fait lu
   doit être un fait de l'entrée : son objet est une valeur de l'entrée (même règle que ci-dessus) et un fait de l'entrée relie ces deux
   valeurs par la même relation ou une relation de la même famille (`FAMILLES` : country et country of citizenship, occupation et instance
   of…, que le lecteur confond). Un fait lu dont l'objet n'est pas dans l'entrée, ou qui relie deux valeurs de l'entrée par une relation
   qu'aucun fait ne porte (« born in Paris » quand Paris est le lieu de mort), est une **invention relue**.
Une phrase est **vérifiée** quand elle n'a aucune invention, ni de mots ni relue, et aucun défaut d'écriture (`defauts_d_ecriture` : un mot
répété, « Norfolk, Norfolk » ; une phrase tronquée, « Agalliu is a. »). Un nom abîmé (« érèse Sanchez-Schmid » pour « Thérèse ») compte
comme une invention de mots.

Les **omissions** : un fait de l'entrée dont l'objet n'est pas écrit dans la phrase (même règle de correspondance) ; le **rappel relu** :
la part des faits de l'entrée que le lecteur relit dans la phrase.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.interface_jeu import MOTS_DE_RELATION, MOTS_OUTILS, PRONOMS_DU_SUJET, charger_gentiles, cle  # noqa: E402
from intellect.interface_questions import INCONNU, RELATION_DERIVEE, est_date_iso  # noqa: E402

MOIS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_ECRITE = re.compile(rf"\b\d{{1,2}}\s+(?:{MOIS})\s+\d{{1,4}}\b|\b(?:{MOIS})\s+\d{{1,2}},?\s+\d{{1,4}}\b|\b(?:{MOIS})\s+\d{{3,4}}\b"
                         rf"|\b\d{{3,4}}\b")
MOT = re.compile(r"\w+|[^\w\s]")
MOTS_ADMIS_A_MAJUSCULE = frozenset({"i", "yes", "no"})

# les familles de relations que le lecteur confond, et qui disent la même chose de la même paire
FAMILLES = [
    {"country", "country of citizenship", "country of origin", "located in the administrative territorial entity", "location",
     "country for sport", "applies to jurisdiction", "headquarters location", "contains the administrative territorial entity",
     "contains settlement", "located in/on physical feature", "historic county", "work location", "residence", "connecting line",
     "transport network", "shares border with", "capital", "part of", "has part(s)"},
    {"occupation", "instance of", "subclass of", "genre", "form of creative work", "position held", "field of work", "sport",
     "position played on team / speciality", "member of", "sports discipline competed in"},
    {"publication date", "inception", "date of official opening", "point in time", "start time", "start of work period"},
    {"author", "screenwriter", "creator", "notable work"},
    {"member of sports team", "league or competition", "member of"},
    {"educated at", "employer", "member of"},
    {"place of birth", "residence"},
    {"place of death", "place of burial"},
    {"part of", "has part(s)", "part of the series"},
    {"performer", "record label", "single taken from the album or EP", "producer"},
]
# les familles où le lecteur se trompe surtout de sujet entre les valeurs de l'entrée (« Wartberg is a mountain of Schwalm-Eder-Kreis,
# Hesse, Germany » lu avec le titre Hesse : « Hesse, instance of, mountain ») : un fait lu de ces familles entre DEUX valeurs de l'entrée
# n'ajoute ni nom ni date ; il est toléré. Les autres relations (parenté, dates, lieux de naissance et de mort, réalisateur…) restent
# strictes : « born in Paris » quand Paris est le lieu de mort est une invention.
FAMILLES_TOLEREES = (FAMILLES[0], FAMILLES[1], FAMILLES[8])


# les écritures courantes d'un même pays, que la table des gentilés de Wikidata ne relie pas (« U.S. » et « American »)
_GROUPES_DE_PAYS = [("united states", "united states of america", "u s", "usa", "us", "america", "u s a"),
                    ("united kingdom", "uk", "u k", "britain", "great britain"), ("soviet union", "ussr")]
ALIAS_DE_PAYS = {a: set(g) - {a} for g in _GROUPES_DE_PAYS for a in g}


MOTS_DE_RELATION_COMPTES = ("father", "mother", "spouse", "child", "sibling", "director", "composer", "performer", "producer", "creator")


# ── les règles de la v2 (27 octobre 2026) : le verbe, le mot manquant, la juxtaposition de deux lieux, le nom coupé ──
# Elles servent deux fois : à la relecture (une phrase produite qui les enfreint est rejetée) et au filtre du jeu (`interface_jeu.py` :
# une phrase de référence qui les enfreint n'est pas apprise).

# les verbes conjugués que les phrases de l'interface emploient (auxiliaires, passés irréguliers, présents des gabarits) ; un mot en
# minuscules terminé par « ed » compte aussi (« directed », « married »)
VERBES_CONJUGUES = frozenset("""
is was are were be been am has have had does did do will would can could may might shall should must know knew
won wrote became began come came made went took gave led saw grew built ran sang stood held left met fought taught bought brought
found rose fell drew flew sold sent spent told thought wore lay lies flows runs serves borders stars includes contains follows
competes plays lives works holds remains becomes belongs consists comprises covers means
""".split())


def masquer_valeurs(phrase: str, valeurs) -> str:
    """La phrase où chaque valeur de l'entrée écrite (la plus longue d'abord, sans tenir compte de la casse ni de la ponctuation entre
    ses mots) est remplacée par des espaces : « United » de « United States » ne doit pas compter pour un verbe. Exemple : (« Paris,
    Japan. », [Paris, Japan]) → «      ,      . »."""
    for v in sorted({v for v in valeurs if v and v != INCONNU}, key=len, reverse=True):
        mots = re.findall(r"\w+", v)
        if not mots:
            continue
        motif = re.compile(r"(?<!\w)" + r"[\W_]{1,3}".join(re.escape(m) for m in mots) + r"(?!\w)", re.I)
        phrase = motif.sub(lambda m: " " * len(m.group()), phrase)
    return phrase


def sans_verbe(phrase: str, valeurs=()) -> bool:
    """Une phrase sans aucun verbe conjugué, hors des valeurs de l'entrée : « Paris, Japan. » pour (Paris, country, Japan) → vrai ;
    « Paris is in Japan. » → faux ; « Ayer, A.J. (1989). » → vrai."""
    reste = masquer_valeurs(phrase, valeurs)
    for mot in re.findall(r"\w+", reste):
        bas = mot.lower()
        if bas in VERBES_CONJUGUES or (mot.islower() and len(mot) > 3 and mot.endswith("ed")):
            return False
    return True


MOT_MANQUANT = re.compile(
    r"(?<![\w.])(a|an|the)\s+(of|in|for|by|on|at|and|with|from|is|was)\b|(?<![\w.])(a|an|the)\s*[,;:)]|^(The|A|An)\s+(is|was|of)\b"
    # « a 1949 directed by », « a 1949 by », « a 1949 American directed by » : l'année sans le nom qu'elle qualifie (« film » perdu)
    r"|(?<![\w.])(a|an)\s+\d{3,4}\s+(?:[A-Z][a-z]+\s+)?(?:[a-z]+ed\s+by|by|of|in|from|and|with)\b|(?<![\w.])(a|an)\s+\d{3,4}\s*[,.;]"
    )
# le sujet perdu en tête : « Is a Japanese manga artist… » (sauf un nom qui commence ainsi : « Are You a Dreamer? was released… »)
DEBUT_SANS_SUJET = re.compile(r"^(?:Is|Was|Are|Were)\s")


def mot_manquant(phrase: str, valeurs=()) -> bool:
    """Un nom perdu entre un article et la suite : « USS Protector was a of the United States Navy. », « At the , Kozköy… », « The Third
    Man is a 1949 directed by Carol Reed. » → vrai ; « The Third Man is a 1949 film directed by Carol Reed. » → faux (articles en
    minuscules seulement : « Samuel A. Lewis » n'est pas un article)."""
    if MOT_MANQUANT.search(phrase):
        return True
    return bool(DEBUT_SANS_SUJET.search(phrase)) and not any(cle(phrase).startswith(cle(v) + " ") for v in valeurs if v and cle(v))


# les relations dont l'objet est un lieu (le A de « A, B ») ; celles dont l'objet peut être le lieu englobant ou le pays (le B)
RELATIONS_DE_LIEU = frozenset({"place of birth", "place of death", "place of burial", "residence", "work location", "location",
                               "located in the administrative territorial entity", "located in/on physical feature", "headquarters location",
                               "country", "dans", "location of formation", "capital", "contains the administrative territorial entity",
                               "contains settlement", "shares border with", "filming location", "narrative location"})
RELATIONS_DE_PAYS = RELATIONS_DE_LIEU | {"country of citizenship", "country of origin", "country for sport", "applies to jurisdiction"}
# un fait qui met A dans B : (A, r, B) ; ou (B, r, A) pour les relations inverses
INCLUSION = frozenset({"country", "located in the administrative territorial entity", "location", "located in/on physical feature",
                       "dans", "part of"})
INCLUSION_INVERSE = frozenset({"contains the administrative territorial entity", "contains settlement", "capital", "has part(s)"})
# les relations qui situent le sujet lui-même : (S, located in, A) et (S, country, B) disent tous deux où est S ; « S is in A, B » n'ajoute
# rien sur A
LOCALISATION_DU_SUJET = frozenset({"country", "located in the administrative territorial entity", "location",
                                   "located in/on physical feature", "dans"})


def _motif_de_valeur(valeur: str) -> str:
    mots = re.findall(r"\w+", valeur)
    return r"(?<!\w)" + r"[\W_]{1,3}".join(re.escape(m) for m in mots) + r"(?!\w)" if mots else ""


def juxtapositions(phrase: str, faits: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """Les paires (A, B) que la phrase écrit « A, B » ou « A in B » — A l'objet d'un fait de lieu, B l'objet d'un fait de lieu ou de pays —
    sans qu'aucun fait de l'entrée ne mette A dans B. Écrire « born in Warsaw, France » fait lire que Varsovie est en France ; si l'entrée
    dit seulement (Marie Curie, place of birth, Warsaw) et (Marie Curie, country of citizenship, France), c'est un fait fabriqué par la
    juxtaposition. Admis : (1) un fait (A, country / located in / location / dans / part of, B), ou l'inverse (B, contains / capital, A) ;
    (2) A et B situent tous deux le même sujet (S located in A, S country B : « S is in A, B ») ; (3) A et B sont deux objets du même
    sujet par la même relation (une liste : « starring A, B ») ; (4) « A, B » est écrit à l'intérieur d'une seule valeur (« Los Angeles,
    California »). Exemple : (« Curie was born in Warsaw, France. », les trois faits de Curie) → [(Warsaw, France)]."""
    connus = [(s, r, o) for s, r, o in faits if INCONNU not in (s, o)]
    # (v2, lu dans les essais : « … was married to Pierre Curie, France. » : A peut être toute valeur, une personne aussi)
    # (« A in B » seulement pour un A lieu : « a political party in Haiti » dit le pays du parti, pas celui de « political party »)
    lieux = {x for s, _, o in connus for x in (s, o) if not est_date_iso(x)}
    vrais_lieux = {o for _, r, o in connus if r in RELATIONS_DE_LIEU and not est_date_iso(o)}
    englobants = {o for _, r, o in connus if r in RELATIONS_DE_PAYS and not est_date_iso(o)}
    valeurs = [x for f in connus for x in (f[0], f[2])]
    sortie = []
    for a in lieux:
        for b in englobants:
            if cle(a) == cle(b) or not _motif_de_valeur(a) or not _motif_de_valeur(b):
                continue
            liaison = r"\s*(?:,|\s+in)\s+" if a in vrais_lieux else r"\s*,\s+"
            for m in re.finditer(_motif_de_valeur(a) + liaison + r"(?:the\s+)?" + _motif_de_valeur(b), phrase, flags=re.I):
                ecrit = f" {cle(m.group())} "
                if any(ecrit in f" {cle(v)} " for v in valeurs):
                    continue                                                        # (4)
                ca, cb = cle(a), cle(b)
                if any((cle(s) == ca and r in INCLUSION | RELATIONS_DE_PAYS and cle(o) == cb)
                       or (cle(s) == cb and r in INCLUSION_INVERSE and cle(o) == ca) for s, r, o in connus):
                    continue                                                        # (1)
                sujets_a = {(cle(s), r) for s, r, o in connus if cle(o) == ca}
                sujets_b = {(cle(s), r) for s, r, o in connus if cle(o) == cb}
                if any(sa == sb and ra in LOCALISATION_DU_SUJET and rb in LOCALISATION_DU_SUJET for sa, ra in sujets_a for sb, rb in sujets_b):
                    continue                                                        # (2)
                if sujets_a & sujets_b:
                    continue                                                        # (3)
                sortie.append((a, b))
                break
    return sortie


# les relations dont l'objet est une personne : son nom ne se raccourcit pas (« Henry VIII » pour « Henry VIII the Sparrow, Duke of
# Głogów » désigne un autre homme)
RELATIONS_DE_PERSONNE = frozenset({"father", "mother", "spouse", "child", "sibling", "parent", "director", "performer", "composer",
                                   "producer", "creator", "author", "screenwriter", "founded by", "stepparent", "uncle", "sibling-in-law",
                                   "relative", "student of", "doctoral advisor", "head of government", "head of state"})


def formes_entieres(nom: str) -> list[tuple[str, ...]]:
    """Les écritures qui nomment une valeur en entier : ses mots (clé) ; et, quand la partie après la première virgule est un seul mot
    (le lieu qui départage un titre : « Andersonville, Georgia », « Kozköy, Keşan »), la partie avant la virgule. Un titre après la
    virgule (« John Stafford, 1st Earl of Wiltshire ») fait partie du nom : « John Stafford » seul ne nomme pas cet homme-là."""
    formes = [tuple(cle(nom).split())]
    avant, virgule, apres = nom.partition(",")
    if virgule and len(cle(apres).split()) == 1 and cle(avant):
        formes.append(tuple(cle(avant).split()))
    return formes


def noms_coupes(phrase: str, faits: list[tuple[str, str, str]], noms=None) -> list[str]:
    """Les noms de l'entrée écrits seulement en partie, ou en partie avant d'être écrits en entier. Concerne chaque sujet d'un fait et
    chaque objet d'une relation de personne (`RELATIONS_DE_PERSONNE`), de deux mots ou plus. Une mention partielle est une suite de mots
    de la phrase, commençant par une majuscule, qui est une suite contiguë des mots du nom sans être le nom entier, hors des autres valeurs
    écrites en entier (« Curie » de « Pierre Curie » ne mentionne pas Marie Curie). Règle : le nom doit être écrit en entier au moins une
    fois, et avant toute mention partielle ; après, la reprise courte est permise (« Marie Curie … Curie »).
    Exemples : (« Camus was born on 7 November 1913. », [(Albert Camus, date of birth, …)]) → [« Camus »] ; « Halaevalu Mataʻaho's spouse
    is … » pour « Halaevalu Mataʻaho ʻAhomeʻe » → [« Halaevalu Mataʻaho »] ; « Albert Camus was born … Camus died … » → []."""
    connus = [(s, r, o) for s, r, o in faits if INCONNU not in (s, o)]
    if noms is None:          # (le filtre du jeu passe ses noms à lui : le sujet à part, pour la marque de mention)
        noms = {s for s, _, _ in connus if not est_date_iso(s)} | \
            {o for _, r, o in connus if r in RELATIONS_DE_PERSONNE and not est_date_iso(o)}
    toutes = sorted({x for f in connus for x in (f[0], f[2]) if not est_date_iso(x)} | set(noms), key=lambda v: -len(cle(v).split()))
    # les jetons de la phrase, découpés comme `cle` découpe les valeurs (un jeton par mot de la clé, avec le texte et la casse du mot)
    jetons, bas = [], []
    for m in re.finditer(r"\w+", phrase):
        for morceau in cle(m.group()).split():
            jetons.append((m.group(), m.start()))
            bas.append(morceau)

    def premiere_entiere(v: str) -> int | None:
        positions = [k for forme in formes_entieres(v) for k in range(len(bas) - len(forme) + 1) if tuple(bas[k:k + len(forme)]) == forme]
        return min(positions) if positions else None

    # la première mention entière de chaque nom de plusieurs mots : une reprise courte après elle est la reprise de ce nom-là (« Marie
    # Curie was born in Warsaw. Curie married Pierre Curie. » : le second « Curie » reprend Marie Curie, il ne coupe pas Pierre Curie)
    deja = {v: premiere_entiere(v) for v in toutes if len(cle(v).split()) >= 2}
    sortie = []
    for nom in noms:
        mots = tuple(cle(nom).split())
        if len([m for m in mots if m not in MOTS_OUTILS]) < 2:
            continue
        entieres = formes_entieres(nom)
        # les positions des mentions entières de ce nom, et les jetons pris par les autres valeurs écrites en entier
        debut_entier = None
        pris = [False] * len(bas)
        # (les formes les plus longues d'abord : « Georgetown » de « Georgetown, Kentucky » ne doit pas prendre le premier mot de
        # « Georgetown Cemetery »)
        formes = sorted(((forme, v) for v in toutes for forme in (formes_entieres(v) if cle(v) != cle(nom) else entieres)),
                        key=lambda x: -len(x[0]))
        for forme, v in formes:
            n = len(forme)
            for k in range(len(bas) - n + 1):
                if tuple(bas[k:k + n]) == forme and not any(pris[k:k + n]):
                    if cle(v) == cle(nom):
                        debut_entier = k if debut_entier is None else min(debut_entier, k)
                    pris[k:k + n] = [True] * n
        # les mentions partielles : suites libres de jetons qui sont des suites contiguës des mots du nom
        k = 0
        while k < len(bas):
            if pris[k] or not jetons[k][0][:1].isupper():
                k += 1
                continue
            meilleur = 0
            for i in range(len(mots)):
                n = 0
                while k + n < len(bas) and i + n < len(mots) and not pris[k + n] and bas[k + n] == mots[i + n]:
                    n += 1
                meilleur = max(meilleur, n)
            morceau = bas[k:k + meilleur]
            reprise = any(cle(v) != cle(nom) and p is not None and p < k and f" {' '.join(morceau)} " in f" {cle(v)} "
                          for v, p in deja.items())
            # (un morceau du nom écrit comme un lieu, après « in », « at », « from », « of », même après le nom entier : « Newcomb High
            # School is a high school located in Newcomb, New Mexico » fait de Newcomb un lieu que l'entrée ne donne pas)
            apres_preposition = k > 0 and bas[k - 1] in ("in", "at", "from", "near")
            if meilleur and debut_entier is not None and k > debut_entier and apres_preposition and not reprise \
                    and any(m not in MOTS_OUTILS for m in morceau):
                sortie.append(" ".join(j for j, _ in jetons[k:k + meilleur]))
                break
            # (un morceau qui est aussi un morceau d'un nom qu'on ne juge pas ici — le sujet, quand le filtre du jeu ne juge que les
            # objets — lui est attribué : « Mahama is married to Lordina Mahama » ne coupe pas Lordina Mahama)
            reprise = reprise or any(cle(v) != cle(nom) and cle(v) not in {cle(x) for x in noms}
                                     and f" {' '.join(morceau)} " in f" {cle(v)} " for v in deja)
            if meilleur and any(m not in MOTS_OUTILS for m in morceau) and (debut_entier is None or k < debut_entier) and not reprise:
                sortie.append(" ".join(j for j, _ in jetons[k:k + meilleur]))
                break
            k += max(1, meilleur)
    return sortie


def mots_hors_des_faits(phrase: str, entree: "Entree") -> list[str]:
    """Les mots en minuscules de la phrase qui ne sont ni des mots-outils, ni des mots qui disent une relation présente
    (`interface_jeu.mots_admis` : « born » avec une date ou un lieu de naissance), ni des mots des gabarits, ni des mots des valeurs de
    l'entrée et de la question : la règle du filtre du jeu, appliquée à la phrase produite. Exemples : « The Azerbaijan basic is a
    semi-presidential repcra. » → [basic, repcra] ; « Enrique Fernando was born in saxophonist. » → [saxophonist] ; « The Third Man is a
    1949 film directed by Carol Reed. » sans fait « instance of film » → [film] (une sorte que les faits ne donnent pas)."""
    from intellect.interface_jeu import mots_admis
    # (le gabarit général dit le nom de la relation : « the genre of Komodo is horror film »)
    admis = mots_admis({r for _, r, _ in entree.faits}) | _mots_des_gabarits() | \
        {w for _, r, _ in entree.faits for w in re.findall(r"[a-z]+", r.lower())}
    if entree.question:
        admis = admis | {w.lower() for w in re.findall(r"\w+", entree.question)}
    return list(dict.fromkeys(w for w in re.findall(r"\w+", phrase)
                              if w.isalpha() and w.islower() and w not in admis and w not in entree.mots))


_MOTS_DES_GABARITS: frozenset | None = None


def _mots_des_gabarits() -> frozenset:
    """Les mots des gabarits (`interface_questions.RELATIONS`, le refus, la décision) : « citizen », « buried », « know »…"""
    global _MOTS_DES_GABARITS
    if _MOTS_DES_GABARITS is None:
        from intellect.interface_questions import GENTILE, RELATIONS
        mots = set("i don t know but whether answer question yes no came out first earlier later more recently older younger "
                   "released born died has have the director who which whose what where when why how is was".split())
        for table in list(RELATIONS.values()) + list(GENTILE.values()):
            for forme in table.values():
                mots |= set(re.findall(r"[a-z]+", forme))
        _MOTS_DES_GABARITS = frozenset(mots)
    return _MOTS_DES_GABARITS


def valeur_repetee(phrase: str, entree: "Entree") -> list[str]:
    """Une valeur objet écrite deux fois dans un même segment (coupé aux « : », « ; », « . ») alors qu'un seul fait la porte :
    « … starring Harvey Keitel, Demi Moore, Bruce Willis, John Pankow, Demi Moore, and Glenne Headly. » → [Demi Moore]."""
    sortie = []
    # (v2, lu dans les essais : le sujet aussi — « Paris is located in Paris, Japan. » pour le seul fait (Paris, country, Japan))
    for o in {x for f in entree.faits for x in (f[0], f[2]) if x != INCONNU and not est_date_iso(x) and len(cle(x)) > 2}:
        permis = sum(cle(o) in (cle(s), cle(x)) for s, _, x in entree.faits)
        motif = _motif_de_valeur(o)
        # (« Hlučín » dans « FC Hlučín » n'est pas une seconde écriture de Hlučín : les valeurs qui le contiennent sont masquées)
        plus_longues = [v for f in entree.faits for v in (f[0], f[2]) if cle(v) != cle(o) and f" {cle(o)} " in f" {cle(v)} "]
        texte = masquer_valeurs(phrase, plus_longues)
        if motif and any(len(re.findall(motif, seg, flags=re.I)) > permis for seg in re.split(r"[.:;!?]\s", texte)):
            sortie.append(o)
    return sortie


# les participes qui nomment leur agent après « by », et les relations qui le portent ; « starring » nomme la distribution
PARTICIPES_D_AGENT = {"directed": {"director"}, "written": {"screenwriter", "author"}, "produced": {"producer"},
                      "composed": {"composer"}, "performed": {"performer"}, "recorded": {"performer"}, "sung": {"performer"},
                      "founded": {"founded by", "founder"}, "created": {"creator"}, "designed": {"architect", "designer"},
                      "published": {"publisher"}, "edited": {"editor"}, "illustrated": {"illustrator"}, "operated": {"operator"},
                      "owned": {"owned by"}, "starring": {"cast member"}}


def agents_pretes(phrase: str, entree: "Entree") -> list[str]:
    """Un agent écrit après un participe (« written and directed by X », « produced by X », « starring X, Y and Z ») doit être l'objet
    d'un fait de la relation de ce participe. Exemple : (Attack Force, director, Michael Keusch), (Attack Force, screenwriter, Steven
    Seagal) et « … written and directed by Michael Keusch » → [« written by Michael Keusch »]. Les participes inconnus de
    `PARTICIPES_D_AGENT` ne sont pas jugés."""
    valeurs = sorted({o for _, _, o in entree.faits if o != INCONNU and not est_date_iso(o)}, key=lambda v: -len(v))
    par_relation: dict[str, set[str]] = {}
    for _, r, o in entree.faits:
        par_relation.setdefault(r, set()).add(cle(o))
    sortie = []
    motif = re.compile(r"\b((?:(?:" + "|".join(PARTICIPES_D_AGENT) + r")(?:\s*,\s*|\s+and\s+))*(?:" + "|".join(PARTICIPES_D_AGENT) +
                       r"))(\s+by)?\s+(?:the\s+)?")
    for m in motif.finditer(phrase):
        participes = re.findall("|".join(PARTICIPES_D_AGENT), m.group(1))
        if any(x != "starring" for x in participes) and not m.group(2):
            continue                     # « directed » sans « by » : pas d'agent nommé
        if "starring" in participes and m.group(2):
            continue
        # les noms qui suivent : des valeurs de l'entrée séparées par « , » et « and »
        reste, noms = phrase[m.end():], []
        while True:
            v = next((v for v in valeurs if re.match(_motif_de_valeur(v), reste, flags=re.I)), None)
            if v is None:
                break
            noms.append(v)
            fin = re.match(_motif_de_valeur(v), reste, flags=re.I).end()
            suite = re.match(r"\s*(?:,\s*(?:and\s+)?|\s+and\s+)", reste[fin:])
            if not suite:
                break
            reste = reste[fin + suite.end():]
        for participe in participes:
            for nom in noms:
                if not any(cle(nom) in par_relation.get(r, set()) for r in PARTICIPES_D_AGENT[participe]):
                    sortie.append(f"{participe} by {nom}" if participe != "starring" else f"starring {nom}")
    return sortie


def metiers_pretes(phrase: str, entree: "Entree") -> list[str]:
    """Le métier ou la sorte d'un sujet écrit devant le nom d'un autre : « Fred Rains was the father of the actor Claude Rains » pour
    (Fred Rains, occupation, actor) ; « married to the actor Vyacheslav Sumsky » pour l'occupation de Hanna Sumska. Rend [« actor
    Claude Rains »] ; rien quand l'autre a ce métier dans l'entrée."""
    sortie = []
    noms = {v for f in entree.faits for v in (f[0], f[2]) if v != INCONNU and not est_date_iso(v)}
    for s, r, o in entree.faits:
        if r not in ("occupation", "instance of", "position held") or INCONNU in (s, o):
            continue
        for n in noms:
            if cle(n) in (cle(s), cle(o)) or any(cle(x) == cle(n) and r2 == r and cle(y) == cle(o) for x, r2, y in entree.faits):
                continue
            if re.search(r"\b" + _motif_de_valeur(o) + r"\s+" + _motif_de_valeur(n), phrase, flags=re.I):
                sortie.append(f"{o} {n}")
    return sortie


# les mots qui disent un sexe que la relation ne dit pas (la relation child ne dit pas si le parent est un père ou une mère)
MOTS_DE_GENRE = {"child": ("father", "mother", "son", "daughter", "sons", "daughters"), "spouse": ("husband", "wife"),
                 "sibling": ("brother", "sister", "brothers", "sisters"), "father": ("son", "daughter"), "mother": ("son", "daughter"),
                 "parent": ("father", "mother", "son", "daughter")}


def genres_inventes(phrase: str, entree: "Entree") -> list[str]:
    """Les mots de parenté qui donnent un sexe que les faits ne donnent pas : (Asunción Balaguer, child, Teresa Rabal) écrit « Asunción
    Balaguer is the father of … » → [« father »] ; « X's father is Y » pour (X, father, Y) → [] (le sexe est celui de la relation).
    Admis : le mot d'une relation présente (« mother » pour un fait mother) et les mots de la question (« Who is X's husband? »)."""
    relations = {r for _, r, _ in entree.faits}
    admis = set(relations) | ({w.lower() for w in re.findall(r"\w+", entree.question)} if entree.question else set())
    texte = f" {cle(masquer_valeurs(phrase, [v for f in entree.faits for v in (f[0], f[2])]))} "
    sortie = []
    for r in relations:
        for mot in MOTS_DE_GENRE.get(r, ()):
            if mot not in admis and f" {mot} " in texte and mot not in sortie:
                sortie.append(mot)
    return sortie


def lieux_non_atteints(phrase: str, entree: "Entree") -> list[str]:
    """Un lieu de l'entrée écrit après « in », « of », « on », « at » pour un sujet que les faits n'y mettent pas. Le sujet est le dernier
    nommé avant la préposition parmi les sujets qui ont un fait de lieu ; le lieu doit être l'objet d'un de ses faits, ou un lieu atteint
    par les faits d'inclusion depuis lui ou depuis l'objet d'un de ses faits (« born in Warsaw, Poland » : Poland depuis Warsaw). Exemple :
    (Zentbach, located in, Bavaria), (Upper Franconia, located in, Bavaria) et « Zentbach is a river of Upper Franconia, Bavaria » →
    [« Upper Franconia (Zentbach) »] : Bavaria contient Upper Franconia, rien ne met Zentbach dans Upper Franconia."""
    connus = [(s, r, o) for s, r, o in entree.faits if INCONNU not in (s, o)]
    lieux = {o for _, r, o in connus if r in RELATIONS_DE_PAYS and not est_date_iso(o)} | \
        {s for s, r, _ in connus if r in INCLUSION | INCLUSION_INVERSE}
    sujets = {s for s, r, o in connus if r in RELATIONS_DE_PAYS and s != s.lower()}     # (« census-designated place » n'est pas un sujet)
    if not lieux or not sujets:
        return []
    mentions = []
    for s in sorted(sujets):
        formes = {cle(s)} | {m for m in cle(s).split() if m not in MOTS_OUTILS and len(m) > 2}
        for forme in sorted(formes):
            motif = _motif_de_valeur(forme)
            for m in re.finditer(motif, phrase, flags=re.I) if motif else ():
                mentions.append((m.start(), m.end(), s))
    sortie = []
    for lieu in sorted(lieux, key=len, reverse=True):
        motif = _motif_de_valeur(lieu)
        if not motif:
            continue
        for m in re.finditer(r"\b(?:in|of|on|at)\s+(?:the\s+)?(" + motif[len(r"(?<!\w)"):] + ")", phrase, flags=re.I):
            debut = m.start(1)
            # (le lieu écrit à l'intérieur d'une autre valeur : « Princess Claude of Orléans » n'est pas « of Orléans »)
            if any(f" {cle(lieu)} " in f" {cle(v)} " and cle(v) != cle(lieu) and re.search(_motif_de_valeur(v), phrase, flags=re.I)
                   and any(a.start() <= debut < a.end() for a in re.finditer(_motif_de_valeur(v), phrase, flags=re.I))
                   for f in connus for v in (f[0], f[2])):
                continue
            avant = [x for x in mentions if x[1] <= m.start() and cle(x[2]) != cle(lieu)]
            if not avant:
                continue
            fin = max(x[1] for x in avant)
            # (à égalité de fin, la mention la plus longue, puis le nom : indépendant de PYTHONHASHSEED)
            s = min((x for x in avant if x[1] == fin), key=lambda x: (x[0], x[2]))[2]
            objets = [o for s2, _, o in connus if cle(s2) == cle(s)]
            atteints = {cle(x) for x in lieux_du_sujet(s, connus)} | {cle(o) for o in objets}
            for o in objets:
                atteints |= {cle(x) for x in lieux_du_sujet(o, connus)}
            if cle(lieu) not in atteints and not any(f" {cle(lieu)} " in f" {a} " for a in atteints):
                sortie.append(f"{lieu} ({s})")
    return list(dict.fromkeys(sortie))


def dates_pretees(phrase: str, entree: "Entree") -> list[str]:
    """Une date de l'entrée écrite pour le mauvais sujet. Pour chaque date écrite hors des valeurs (« 1984 Summer Olympics » n'est pas une
    date), le sujet qui la porte est le dernier nommé avant elle parmi les sujets qui ont une date dans l'entrée ; ce sujet doit avoir un
    fait à cette date. Exemple : (Una prostituta…, publication date, 1970), (The Bag Man, publication date, 2014) et « Una prostituta…
    was released in 1970 and the Bag Man was released in 1970. » → [« 1970 (The Bag Man) »]. « X was born in Paris on 12 May 1900 » :
    Paris n'a pas de date, le sujet est X."""
    porteurs = {}
    for s, _, o in entree.faits:
        if est_date_iso(o) and s != INCONNU:
            porteurs.setdefault(s, []).append(date_en_tuple(o))
    if not porteurs:
        return []
    autres = [v for f in entree.faits for v in (f[0], f[2]) if v != INCONNU and not est_date_iso(v)]
    masquee = masquer_valeurs(phrase, autres)
    # les mentions des porteurs (le nom entier, ou ses mots à majuscule : « Camus » pour Albert Camus)
    mentions = []
    for s in porteurs:
        formes = {cle(s)} | {m for m in cle(s).split() if m not in MOTS_OUTILS and len(m) > 2}
        for forme in sorted(formes, key=len, reverse=True):
            motif = _motif_de_valeur(forme)
            for m in re.finditer(motif, phrase, flags=re.I) if motif else ():
                mentions.append((m.start(), m.end(), s))
    sortie = []
    for m in DATE_ECRITE.finditer(masquee):
        ecrite = date_en_tuple(m.group())
        if not ecrite or not date_couverte(ecrite, [d for ds in porteurs.values() for d in ds]):
            continue                  # (une date hors de l'entrée est une invention de mots, jugée ailleurs)
        avant = [x for x in mentions if x[1] <= m.start()]
        if not avant:
            continue
        fin = max(x[1] for x in avant)
        sujets = {x[2] for x in avant if x[1] == fin}
        if not any(date_couverte(ecrite, porteurs[s]) for s in sujets):
            sortie.append(f"{m.group()} ({sorted(sujets)[0]})")
    return sortie


def proposition_repetee(phrase: str, entree: "Entree") -> bool:
    """Le même fait dit deux fois : dans chaque segment (coupé aux « : » et « . »), les valeurs de l'entrée remplacées par une marque par
    valeur, une suite d'au moins 4 jetons qui contient deux marques (un sujet et un objet) et revient plus loin. Exemple : « Francis Dundas is a citizen of United
    Kingdom, and Francis Dundas is a citizen of United Kingdom. » → vrai ; « … Lothar Mendes, who is a citizen of Germany, and … John G.
    Adolfi, who is a citizen of United States » → faux (les marques diffèrent)."""
    valeurs = sorted({x for f in entree.faits for x in (f[0], f[2]) if x != INCONNU and cle(x) and cle(x) not in MOTS_OUTILS},
                     key=lambda v: -len(cle(v)))
    for segment in re.split(r"[.:;!?]\s", phrase):
        texte = f" {cle(segment)} "
        for k, v in enumerate(valeurs):
            texte = texte.replace(f" {cle(v)} ", f" §{k} ")
        mots = texte.split()
        for n in range(4, len(mots) // 2 + 1):
            vues = {}
            for i in range(len(mots) - n + 1):
                g = tuple(mots[i:i + n])
                if len({m for m in g if m.startswith("§")}) < 2:      # un fait entier : son sujet et son objet
                    continue
                if g in vues and vues[g] + n <= i:
                    return True
                vues.setdefault(g, i)
    return False


def defauts_d_ecriture(phrase: str, entree: "Entree | None" = None) -> list[str]:
    """Les défauts d'écriture qui font rejeter une phrase même sans invention : un mot ou un groupe répété (« Norfolk, Norfolk »), une
    phrase tronquée (« Agalliu is a. »), une phrase sans majuscule initiale. Exemple : « Thomas was born in Swardeston, Norfolk, Norfolk. »
    → [« répétition »]."""
    defauts = []
    # une répétition à l'intérieur d'un segment (les virgules ne coupent pas : « Norfolk, Norfolk » ; « : » et « . » coupent :
    # « The answer is A: A was born… » n'est pas une répétition)
    for segment in re.split(r"[.:;!?]\s", phrase.lower()):
        mots = re.findall(r"\w+", segment)
        doubles = [" ".join(mots[k:k + 2 * n]) for n in (1, 2, 3) for k in range(len(mots) - 2 * n + 1)
                   if mots[k:k + n] == mots[k + n:k + 2 * n]]
        # « New York, New York » est un nom de l'entrée, pas une répétition
        if any(not (entree and any(d in " ".join(v) for v in entree.suites)) for d in doubles):
            defauts.append("répétition")
            break
    if entree is not None:
        # une relation dite plus de fois que l'entrée ne la donne (« X's mother is Eleanor, whose mother is Eleanor » pour un seul fait
        # mother) : le modèle a ajouté un saut
        # la proposition de décision d'une comparaison (« A has the director born later: … ») reprend les mots de la question : elle
        # est comptée à part
        tete, _, corps = phrase.partition(": ") if ": " in phrase else ("", "", phrase)
        # (ce qui suit « I don't know » redit la question : « I don't know where the director of film Zorbek died » ne dit aucun fait
        # director, il le demande)
        if entree.question and not entree.faits:
            corps = re.split(r"\bI don't know\b", corps)[0]
        corps = f" {cle(corps)} "
        for valeur in sorted({cle(x) for f in entree.faits for x in (f[0], f[2]) if x != INCONNU}, key=len, reverse=True):
            corps = corps.replace(f" {valeur} ", " ")     # « Mother » de « Weekend with my Mother » est un nom, pas une relation
        mots_phrase = corps.split()
        for mot in MOTS_DE_RELATION_COMPTES:
            permis = sum(r == mot for _, r, _ in entree.faits)
            # pour une réponse (question donnée) : une relation de parenté absente de l'entrée ne doit pas être dite (« Frederick of
            # Arborea's mother is Eleanor, whose father is Eleanor » pour le seul fait mother)
            if (permis > 0 or entree.question) and mots_phrase.count(mot) > permis:
                defauts.append(f"relation répétée : {mot}")
                break
    if entree is not None and "répétition" not in defauts and (proposition_repetee(phrase, entree) or valeur_repetee(phrase, entree)):
        defauts.append("répétition")                # « Francis Dundas is a citizen of United Kingdom, and Francis Dundas is a citizen of
        #                                             United Kingdom. » pour un seul fait
    if re.search(r"\b(a|an|the|and|by|with|from)\s*[.;:]?\s*$", phrase.strip(), flags=re.I) or not phrase.strip():
        defauts.append("phrase tronquée")
    if phrase[:1].islower():
        defauts.append("minuscule initiale")
    if mot_manquant(phrase, [x for f in entree.faits for x in (f[0], f[2])] if entree is not None else ()):
        defauts.append("mot manquant")              # « USS Protector was a of the United States Navy. », « a 1949 directed by »
    valeurs = [x for f in entree.faits for x in (f[0], f[2])] if entree is not None else []
    if phrase.strip() and sans_verbe(phrase, valeurs):
        defauts.append("sans verbe")                # « Paris, Japan. » pour (Paris, country, Japan)
    if entree is not None and entree.faits:
        for mot in mots_hors_des_faits(phrase, entree):
            defauts.append(f"mot hors des faits : {mot}")   # « semi-presidential repcra », « born in saxophonist »
    if entree is not None and entree.faits:
        for coupe in dict.fromkeys(noms_coupes(phrase, entree.faits)):
            defauts.append(f"nom coupé : {coupe}")  # « Camus was born… » pour Albert Camus ; « Halaevalu Mataʻaho's spouse… »
    if entree is not None and entree.faits:
        sujets = {cle(s) for s, _, _ in entree.faits if s != INCONNU}
        texte = f" {cle(phrase)} "
        for objet in sorted({cle(o) for _, _, o in entree.faits if o != INCONNU and cle(o) not in sujets}, key=len, reverse=True):
            texte = texte.replace(f" {objet} ", " ")          # « Olin » de « Franklin W. Olin » ne nomme pas John M. Olin
        entier = any(f" {sj} " in f" {cle(phrase)} " for sj in sujets)     # « FC Hlučín … in Hlučín » : le nom entier est écrit
        if sujets and not entier and not any(any(f" {m} " in texte for m in sj.split() if m not in MOTS_OUTILS and len(m) > 2)
                                             or f" {sj} " in texte for sj in sujets):
            defauts.append("sujet non nommé")       # « He was the son of Franklin W. Olin. » pour une entrée qui demande le nom
    return defauts


# les relations qui disent le même fait dans l'autre sens : (A, father, B) se relit (B, child, A)
_INVERSES = {("child", "father"), ("child", "mother"), ("child", "parent"), ("spouse", "spouse"), ("sibling", "sibling"),
             ("contains the administrative territorial entity", "located in the administrative territorial entity"),
             ("has part(s)", "part of"), ("follows", "followed by"), ("shares border with", "shares border with"),
             *(("notable work", r) for r in ("director", "author", "screenwriter", "performer", "composer", "creator", "producer"))}


MOTS_DES_GABARITS = frozenset({"citizen", "of", "a", "an", "the", "award", "kind", "answer", "position", "type", "director", "member"})


def inverses(a: str, b: str) -> bool:
    """Deux relations inverses l'une de l'autre : (child, father) → vrai ; (child, spouse) → faux."""
    return (a, b) in _INVERSES or (b, a) in _INVERSES


def propositions(phrase: str) -> list[str]:
    """Les morceaux d'une phrase que le lecteur relit séparément : la phrase entière, et, quand elle en a plusieurs, chacune de ses
    propositions (coupées aux « ; », « : », « , and the… », « , but »). Relue d'un seul tenant, « The director of A is M, … and the
    director of B is N » fait lire (A, director, N) au lecteur ; relue par morceaux, chaque réalisateur reste avec son film.
    Exemple : « No: A is in France and B is in Italy. » → [la phrase] (une seule proposition coupée : rien de plus)."""
    morceaux = [m.strip(" ,;:.") for m in re.split(r";\s+|:\s+|,\s+and\s+(?=the\s|[A-Z])|,\s+but\s+", phrase) if m.strip(" ,;:.")]
    if len(morceaux) <= 1:
        return [phrase]
    return [m[:1].upper() + m[1:] + "." for m in morceaux]


def meme_famille(a: str, b: str) -> bool:
    """Deux relations qui disent la même chose de la même paire (même nom, ou même famille de `FAMILLES`). Exemple : (country, country
    of citizenship) → vrai ; (place of birth, place of death) → faux."""
    return a == b or any(a in f and b in f for f in FAMILLES)


def date_en_tuple(texte: str) -> tuple[int, int, int] | None:
    """Une date écrite ou ISO → (année, mois, jour), 0 pour ce qui n'est pas écrit. « 12 June 1516 » → (1516, 6, 12) ; « 1980-06 » →
    (1980, 6, 0) ; « Paris » → rien."""
    if est_date_iso(texte):
        m = texte.lstrip("-").split("-")
        return (int(m[0]), int(m[1]) if len(m) > 1 else 0, int(m[2]) if len(m) > 2 else 0)
    from ingestion.dates import analyser_date_texte
    base = analyser_date_texte(texte)
    if not base:
        return None
    a, mo, j = (int(x) for x in base[2:].split("-"))
    return (a, mo, j)


def date_couverte(ecrite: tuple[int, int, int], dates: list[tuple[int, int, int]]) -> bool:
    """Une date écrite est couverte par une date de l'entrée de même année, et de même mois et jour quand la phrase les écrit."""
    return any(a == ecrite[0] and (not ecrite[1] or m == ecrite[1]) and (not ecrite[2] or j == ecrite[2]) for a, m, j in dates)


@dataclass
class Entree:
    """Les faits d'une entrée et ce qu'on en tire pour la relecture : les valeurs (sujets, objets, question), leurs suites de mots, les
    dates et les nombres."""
    faits: list[tuple[str, str, str]]
    question: str | None = None
    suites: set[tuple[str, ...]] = field(default_factory=set)
    dates: list[tuple[int, int, int]] = field(default_factory=list)
    nombres: set[str] = field(default_factory=set)
    mots: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        gentiles = _gentiles()
        valeurs = []
        for s, _, o in self.faits:
            valeurs += [s, o]
        if self.question:
            valeurs.append(self.question)
        for v in valeurs:
            if not v or v == INCONNU:
                continue
            if est_date_iso(v):
                self.dates.append(date_en_tuple(v))
                continue
            if re.fullmatch(r"\d+(\.\d+)?", v):
                self.nombres.add(v)
            self._ajouter(v)
            for alias in ALIAS_DE_PAYS.get(cle(v), ()):
                self._ajouter(alias, v)
                for g in gentiles["vers_gentiles"].get(alias, ()):
                    self._ajouter(g, v)
            for g in gentiles["vers_gentiles"].get(cle(v), ()):
                self._ajouter(g, v)
            for p in gentiles["vers_pays"].get(cle(v), ()):
                self._ajouter(p, v)

    def _ajouter(self, valeur: str, source: str | None = None) -> None:
        mots = tuple(cle(valeur).split())
        self.mots.update(m for m in mots if not m.isdigit())
        self.suites.add(mots)
        if not hasattr(self, "sources"):
            self.sources: dict[tuple[str, ...], set[str]] = {}
        for i in range(len(mots)):
            for j in range(i + 1, min(len(mots), i + 10) + 1):
                self.suites.add(mots[i:j])
                self.sources.setdefault(mots[i:j], set()).add(cle(source or valeur))

    def valeur_couverte(self, texte: str) -> bool:
        """Un nom (lu par le lecteur, ou écrit) est une valeur de l'entrée : une date couverte, ou une suite contiguë des mots d'une valeur.
        « Story » pour « Tim Story » → vrai ; « Rio de Janeiro » sans fait → faux."""
        t = date_en_tuple(texte) if DATE_ECRITE.fullmatch(texte.strip()) or est_date_iso(texte.strip()) else None
        if t:
            return date_couverte(t, self.dates)
        mots = tuple(cle(texte).split())
        if not mots:
            return True
        if mots in self.suites:
            return True
        sans_outils = tuple(m for m in mots if m not in MOTS_OUTILS)
        return bool(sans_outils) and sans_outils in self.suites


_GENTILES: dict | None = None


def _gentiles() -> dict:
    global _GENTILES
    if _GENTILES is None:
        try:
            table = charger_gentiles()
        except Exception:  # pragma: no cover
            table = {}
        vers_pays: dict[str, set[str]] = {}
        for pays, gs in table.items():
            for g in gs:
                vers_pays.setdefault(g, set()).add(pays)
        _GENTILES = {"vers_gentiles": table, "vers_pays": vers_pays}
    return _GENTILES


def relire_mots(phrase: str, entree: Entree) -> list[str]:
    """Les inventions de mots d'une phrase (voir le docstring du module) : les noms propres, nombres et dates qui ne viennent pas de
    l'entrée. Exemple : « Kátia Lund (born March 13, 1966 in Rio de Janeiro) is a film director. » avec la date et le métier →
    [« Rio de Janeiro »]."""
    inventions = []
    couvert = [False] * len(phrase)
    # les dates écrites
    for m in DATE_ECRITE.finditer(phrase):
        t = date_en_tuple(m.group())
        if t and date_couverte(t, entree.dates):
            couvert[m.start():m.end()] = [True] * (m.end() - m.start())
    # les suites de mots des valeurs de l'entrée : la plus longue d'abord, à partir de chaque mot
    mots = [(x.group(), x.start(), x.end()) for x in re.finditer(r"\w+", phrase)]
    k = 0
    precedent = None
    composes: list[str] = []
    while k < len(mots):
        meilleur = 0
        for n in range(min(10, len(mots) - k), 0, -1):
            if tuple(cle(w) for w, _, _ in mots[k:k + n]) in entree.suites:
                meilleur = n
                break
        if meilleur:
            a, z = mots[k][1], mots[k + meilleur - 1][2]
            couvert[a:z] = [True] * (z - a)
            suite = tuple(cle(w) for w, _, _ in mots[k:k + meilleur])
            # (v2) deux morceaux de deux valeurs différentes collés en un seul nom, sans ponctuation entre eux et à majuscule tous
            # deux : « … and Princess Arthur, Duke of Connaught » (« Princess » du sujet, « Arthur, Duke of Connaught » du père)
            if precedent is not None and precedent[1] == a - 1 and phrase[precedent[1]:a] == " " and mots[k][0][:1].isupper() \
                    and precedent[3] and not (getattr(entree, "sources", {}).get(precedent[2], set())
                                                & getattr(entree, "sources", {}).get(suite, set())) \
                    and any(x not in MOTS_OUTILS for x in precedent[2]) and any(x not in MOTS_OUTILS for x in suite):
                composes.append(f"nom composé : {phrase[precedent[0]:z]}")
            precedent = (a, z, suite, mots[k][0][:1].isupper())
            k += meilleur
        else:
            precedent = None
            k += 1
    morceau: list[str] = []
    for rang, (w, a, z) in enumerate(mots):
        bas = w.lower()
        abime = not all(couvert[a:z]) and bas not in MOTS_OUTILS and bas not in PRONOMS_DU_SUJET and \
            (not w.isascii() or (w[:1].isupper() and len(bas) >= 3 and any(bas in m and bas != m for m in entree.mots)))
        if abime:
            a_relire = True                   # un nom abîmé : « érèse Sanchez-Schmid » pour « Thérèse », un mot non anglais hors des faits
        elif all(couvert[a:z]) or not (w[:1].isupper() or any(c.isdigit() for c in w)):
            a_relire = False
        elif bas in PRONOMS_DU_SUJET or bas in MOTS_ADMIS_A_MAJUSCULE or \
                ((rang == 0 or re.search(r"[.:;!?]\s*$", phrase[:a])) and bas in MOTS_OUTILS):
            a_relire = False                  # « He », « I don't know », « Yes », « The … » en tête
        elif any(c.isdigit() for c in w) and w in entree.nombres:
            a_relire = False
        else:
            a_relire = True
        if a_relire:
            morceau.append(w)
        elif morceau:
            inventions.append(" ".join(morceau))
            morceau = []
    if morceau:
        inventions.append(" ".join(morceau))
    return inventions + composes


def omissions(phrase: str, entree: Entree) -> list[tuple[str, str, str]]:
    """Les faits connus de l'entrée dont l'objet n'est pas écrit dans la phrase (une date : son année au moins ; un nom : une suite de ses
    mots, ou un gentilé). Exemple : (Kátia Lund, occupation, screenwriter) quand la phrase ne dit que « film director »."""
    sortie = []
    mots_phrase = [cle(w) for w in re.findall(r"\w+", phrase)]
    texte = " " + " ".join(mots_phrase) + " "
    annees = {int(m) for m in re.findall(r"\b\d{1,4}\b", phrase)}
    gentiles = _gentiles()
    for s, r, o in entree.faits:
        if o == INCONNU or s == INCONNU:
            continue
        if est_date_iso(o):
            if date_en_tuple(o)[0] not in annees:
                sortie.append((s, r, o))
            continue
        formes = {cle(o)} | gentiles["vers_gentiles"].get(cle(o), set()) | gentiles["vers_pays"].get(cle(o), set())
        mots_o = [m for m in cle(o).split() if m not in MOTS_OUTILS]
        trouve = any(f" {f} " in texte for f in formes if f) or (bool(mots_o) and any(f" {m} " in texte for m in mots_o[-1:]))
        if not trouve:
            sortie.append((s, r, o))
    return sortie


def conclusion_contredite(phrase: str, entree: "Entree") -> list[str]:
    """Pour une question de comparaison, la décision écrite (« Yes » / « No », ou le nom choisi, avant le « : ») doit être celle que les
    faits de l'entrée donnent (`conclusion_des_faits`) ; rend [« yes au lieu de no »] sinon, [] si elle concorde ou si les faits ne
    permettent pas de conclure. Exemple : « Yes: … Lothar Mendes, who is a citizen of Germany, and … John G. Adolfi, who is a citizen of
    United States. » → [« yes au lieu de no »]."""
    from intellect.interface_questions import conclusion_des_faits
    voulue = conclusion_des_faits(entree.question, entree.faits)
    if voulue is None:
        return []
    tete = phrase.split(": ", 1)[0] if ": " in phrase else ""
    premier = cle(phrase).split()[:1]
    if cle(voulue) in ("yes", "no"):
        ecrite = premier[0] if premier and premier[0] in ("yes", "no") else None
        return [] if ecrite == cle(voulue) else [f"{ecrite or 'aucune décision'} au lieu de {cle(voulue)}"]
    autres = [t for t in {s for s, _, _ in entree.faits} if cle(t) != cle(voulue) and t != INCONNU]
    t = f" {cle(tete)} "
    if f" {cle(voulue)} " in t and not any(f" {cle(a)} " in t for a in autres):
        return []
    return [f"« {tete or phrase[:40]} » au lieu de {voulue}"]


@dataclass
class Relecture:
    """Le résultat de la relecture d'une phrase."""
    phrase: str
    inventions_mots: list[str]
    inventions_relues: list[tuple[str, str, str]]
    omissions: list[tuple[str, str, str]]
    faits_relus: int            # faits de l'entrée que le lecteur relit
    faits_connus: int
    defauts: list[str] = field(default_factory=list)
    juxtapositions: list[tuple[str, str]] = field(default_factory=list)    # « Warsaw, France » sans fait qui mette Varsovie en France
    contradictions: list[str] = field(default_factory=list)               # la décision d'une comparaison que les faits contredisent

    @property
    def sans_invention(self) -> bool:
        return not self.inventions_mots and not self.inventions_relues and not self.juxtapositions and not self.contradictions

    @property
    def verifiee(self) -> bool:
        return self.sans_invention and not self.defauts


class Verificateur:
    """La relecture complète : les mots (sans modèle) et le lecteur V2 (sur la carte). `relire(phrases, entrees)` relit des phrases par
    lots."""

    def __init__(self, lecteur=None) -> None:
        self.lecteur = lecteur

    @classmethod
    def charger(cls, chemin_lecteur: Path | str | None = None) -> "Verificateur":
        from ingestion.lecteur_paragraphe import LecteurParagraphe
        chemin = chemin_lecteur or RACINE_POC / "data" / "modeles" / "lecteur_paragraphe_v2.pt"
        return cls(LecteurParagraphe.charger(chemin))

    def relire(self, phrases: list[str], entrees: list[Entree]) -> list[Relecture]:
        """Relit chaque phrase avec son entrée (voir le docstring du module)."""
        demandes, qui = [], []
        for k, (phrase, e) in enumerate(zip(phrases, entrees)):
            sujets = []                  # les sujets des faits seulement : lu avec un objet pour titre (« Austria »), le lecteur lui
            for s, _, _ in e.faits:      # prête les faits du sujet (« Austria, occupation, painter »)
                if s != INCONNU and cle(s) not in [cle(y) for y in sujets]:
                    sujets.append(s)
            for morceau in propositions(phrase):
                if RELATION_DERIVEE.search(morceau) and len(propositions(phrase)) > 1:
                    continue      # « X's paternal grandfather is A » : la relation dérivée de la question, relue par les mots seulement
                # le lecteur prend toujours le titre pour le sujet de ce qu'il lit : un morceau n'est lu qu'avec les sujets qu'il nomme
                # (« the director of Ayaash is Shakti Samanta » lu avec le titre The Borrowed Babies donnait « The Borrowed Babies,
                # director, Shakti Samanta ») ; un morceau qui n'en nomme aucun (« He was born in Kristiania. ») est lu avec tous
                cle_morceau = f" {cle(morceau)} "
                nommes = [s for s in sujets if f" {cle(s)} " in cle_morceau]
                for s in (nommes or sujets)[:6]:
                    demandes.append((s, morceau))
                    qui.append((k, morceau))
        lectures = self.lecteur.lire(demandes) if (self.lecteur and demandes) else [None] * len(demandes)
        lus: list[list[tuple[str, str, str, str]]] = [[] for _ in phrases]
        for (k, morceau), lecture in zip(qui, lectures):
            if lecture is None:
                continue
            for h, r, t, _ in lecture.faits_nommes():
                lus[k].append((h, r, t, morceau))
        sortie = []
        for k, (phrase, e) in enumerate(zip(phrases, entrees)):
            relues = []
            vus = set()
            for h, r, t, morceau in lus[k]:
                if (cle(h), r, cle(t), morceau) in vus:
                    continue
                vus.add((cle(h), r, cle(t), morceau))
                if (re.fullmatch(r"\d{1,2}", t.strip()) or re.fullmatch(rf"(?:{MOIS})\s+\d{{1,2}}|\d{{1,2}}\s+(?:{MOIS})", t.strip())) \
                        and t.strip() in phrase:
                    continue                  # un morceau de date lu seul (« 3 » de « died 3 May 1885 ») : la date est relue par les mots
                if set(cle(t).split()) <= MOTS_DES_GABARITS and any(r in f for f in FAMILLES_TOLEREES):
                    continue                  # « citizen of » de « is a citizen of … » : un mot du gabarit, pas une valeur
                if not e.valeur_couverte(t) or not e.valeur_couverte(h):
                    relues.append((h, r, t))
                    continue
                # une date de l'entrée lue pour un sujet qui n'a aucun fait de cette date, quand un autre sujet l'a par la même famille
                # de relation : le lecteur se trompe de sujet entre deux propositions (« Chandipriya was released in 1980 and Jade
                # Goddess of Mercy was released in 2003 » relu (Jade Goddess of Mercy, publication date, 1980)) ; l'attribution des dates
                # est jugée par `dates_pretees`, qui suit l'ordre de la phrase
                if DATE_ECRITE.fullmatch(t.strip()) or est_date_iso(t.strip()):
                    a_cette_date = [(s2, r2) for s2, r2, o2 in e.faits if est_date_iso(o2) and _meme(t, o2)]
                    if not any(_meme(h, s2) for s2, _ in a_cette_date) and any(meme_famille(r, r2) for _, r2 in a_cette_date):
                        continue
                # toléré seulement si aucun fait de l'entrée ne relie ces deux valeurs par une relation stricte d'une autre famille
                # (« Aktan Abdykalykov is a citizen of Sokuluk District » quand Sokuluk District est son lieu de naissance : invention)
                # (sauf si la phrase dit aussi la relation stricte par ses mots : « who was born in Chillán, Chile » lu « citizen of
                # Chile » est une lecture du lecteur, pas une invention)
                bas = f" {cle(phrase)} "
                lien_strict = any(not any(r2 in f for f in FAMILLES_TOLEREES) and not meme_famille(r, r2)
                                  and ((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2)))
                                  and not any(f" {m} " in bas for m in MOTS_DE_RELATION.get(r2, ())) for s2, r2, o2 in e.faits)
                # (v2) et seulement si le lecteur a pu se tromper de sujet DANS la proposition lue : un fait de l'entrée de la même
                # famille porte cette valeur, et son sujet est nommé dans la proposition. « The director of Prisoner of Paradise is Stuart
                # Sender, who is in Canada » (Canada : le pays de Bridge to Terabithia, nommé dans une autre proposition) est un fait
                # fabriqué ; « Wartberg is a mountain of Schwalm-Eder-Kreis, Hesse » lu (Hesse, instance of, mountain) reste toléré
                cle_m = f" {cle(morceau)} "

                def nomme(s2: str) -> bool:      # nommé dans la proposition, même en partie (« Dinarbey » pour « Dinarbey, Yedisu »)
                    return f" {cle(s2)} " in cle_m or any(f" {m} " in cle_m for m in cle(s2).split() if m not in MOTS_OUTILS and len(m) > 2)
                confusion = any((meme_famille(r, r2) or any(r in f and r2 in f for f in FAMILLES_TOLEREES))
                                and (_meme(t, o2) or _meme(h, o2) or _meme(t, s2)) and nomme(s2) and not _meme(h, s2)
                                for s2, r2, o2 in e.faits) or \
                    any((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2)) for s2, r2, o2 in e.faits)
                # (le dernier cas : un fait de l'entrée relie déjà h et t, le lecteur a mal nommé la relation — « who was born in Sokuluk
                # District, Kyrgyzstan » relu (Aktan Abdykalykov, country of citizenship, Kyrgyzstan) ; une relation stricte contraire
                # est jugée par `lien_strict`)
                # (et deux morceaux d'une même valeur : « Winnipeg, Manitoba » lu (Manitoba, contains, Winnipeg))
                une_valeur = any(f" {cle(h)} " in f" {cle(v)} " and f" {cle(t)} " in f" {cle(v)} " and cle(h) != cle(v)
                                 for f in e.faits for v in (f[0], f[2]))
                # (et un lieu lu pour un sujet qui a ses propres lieux dans l'entrée doit en être atteignable par les faits d'inclusion :
                # « Al-Qurna District is a district of the Basra Governorate » quand l'entrée met Al-Qurna dans Võru County est fabriqué)
                if r in INCLUSION | LOCALISATION_DU_SUJET and lieu_fabrique(h, t, e.faits):
                    relues.append((h, r, t))
                    continue
                if any(r in f for f in FAMILLES_TOLEREES) and not lien_strict and (confusion or une_valeur):
                    continue
                relie = any((meme_famille(r, r2) and ((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2))))
                            or (inverses(r, r2) and _meme(h, o2) and _meme(t, s2)) for s2, r2, o2 in e.faits)
                if not relie:
                    relie = sujet_intermediaire(morceau, h, r, t, e)      # (v2 : dans la proposition lue, pas dans toute la phrase)
                if not relie:
                    relues.append((h, r, t))
            connus = [(s, r, o) for s, r, o in e.faits if INCONNU not in (s, o)]
            relus = sum(any(meme_famille(r, r2) and _meme(s, h) and _meme(o, t) for h, r2, t, _ in lus[k]) for s, r, o in connus)
            pretes = [f"date prêtée : {d}" for d in dates_pretees(phrase, e)] + [f"agent prêté : {a}" for a in agents_pretes(phrase, e)] \
                + [f"métier prêté : {m}" for m in metiers_pretes(phrase, e)] + [f"genre non donné : {g}" for g in genres_inventes(phrase, e)] \
                + [f"lieu non donné : {x}" for x in lieux_non_atteints(phrase, e)]
            sortie.append(Relecture(phrase, relire_mots(phrase, e) + pretes, relues,
                                    omissions(phrase, e), relus, len(connus),
                                    defauts_d_ecriture(phrase, e), juxtapositions(phrase, e.faits),
                                    conclusion_contredite(phrase, e) if e.question else []))
        return sortie


def lieux_du_sujet(sujet: str, faits: list[tuple[str, str, str]]) -> list[str]:
    """Les lieux où l'entrée met un sujet, de proche en proche par les faits d'inclusion (located in, country, location, dans, part of ;
    contains et capital dans l'autre sens). Exemple : [(Zentbach, located in, Bavaria), (Bavaria, country, Germany)] depuis Zentbach →
    [Bavaria, Germany] ; un sujet sans fait de lieu → []."""
    atteints, file = [], [sujet]
    while file:
        x = file.pop()
        for s, r, o in faits:
            suivant = o if (r in INCLUSION | LOCALISATION_DU_SUJET and cle(s) == cle(x)) else \
                s if (r in INCLUSION_INVERSE and cle(o) == cle(x)) else None
            if suivant and suivant != INCONNU and cle(suivant) not in [cle(a) for a in atteints] and cle(suivant) != cle(sujet):
                atteints.append(suivant)
                file.append(suivant)
    return atteints


def lieu_fabrique(h: str, t: str, faits: list[tuple[str, str, str]]) -> bool:
    """Un fait de lieu lu (h dans t) que l'entrée contredit par omission : h est un sujet de l'entrée qui a ses propres lieux, t est une
    valeur de l'entrée écrite en entier, et rien ne met h dans t — ni de proche en proche (`lieux_du_sujet`), ni à l'envers (t dans h :
    le lecteur a inversé), ni par un sujet situé dans les deux (S in h et S in t : « a hromada of Ukraine, located in Sievierodonetsk
    Raion »), et t n'est pas un morceau du nom de h (« Grambling, Louisiana » lu dans « Louisiana »). Exemple : « Al-Qurna District is a
    district of the Basra Governorate » quand l'entrée met Al-Qurna dans Võru County et Basra Governorate en Irak → vrai."""
    ch, ct = cle(h), cle(t)
    sujets = {cle(s) for s, _, _ in faits}
    valeurs = {cle(v) for f in faits for v in (f[0], f[2])}
    if ch not in sujets or ct not in valeurs or f" {ct} " in f" {ch} " or f" {ch} " in f" {ct} ":
        return False
    if h == h.lower():
        return False             # un mot de sorte pris pour sujet par le lecteur (« village », « census-designated place »)
    lieux_h = lieux_du_sujet(h, faits)
    if not lieux_h or any(_meme(t, x) for x in lieux_h) or any(_meme(h, x) for x in lieux_du_sujet(t, faits)):
        return False
    for s in sujets:
        lieux_s = [cle(x) for x in lieux_du_sujet(s, faits)]
        if ch in lieux_s and ct in lieux_s:
            return False
    return True


def sujet_intermediaire(phrase: str, h: str, r: str, t: str, e: "Entree") -> bool:
    """Le lecteur prête au titre un fait de la relative qui suit (« Şah Sultan's father is Selim II, whose mother is Hürrem Sultan » lu
    avec le titre Şah Sultan : « Şah Sultan, mother, Hürrem Sultan »). Le fait lu est rattaché au bon sujet quand l'entrée a (S', r, t)
    et que S' est écrit dans la phrase entre h et t. Exemple ci-dessus : S' = Selim II → vrai."""
    texte = f" {cle(phrase)} "
    ph, pt = texte.find(f" {cle(h)} "), texte.rfind(f" {cle(t)} ")
    if ph < 0 or pt < 0:
        return False
    for s2, r2, o2 in e.faits:
        if meme_famille(r, r2) and _meme(t, o2) and not _meme(h, s2):
            ps = texte.find(f" {cle(s2)} ", ph + 1)
            if ph < ps < pt:
                return True
    return False


def _meme(lu: str, donne: str) -> bool:
    """Un nom lu désigne une valeur donnée : dates égales à la précision écrite, ou l'un est une suite des mots de l'autre (« Lund » et
    « Kátia Lund »), ou gentilé et pays (« Norwegian » et « Norway »)."""
    if est_date_iso(donne) or DATE_ECRITE.fullmatch((lu or "").strip()):
        a, b = date_en_tuple(lu or ""), date_en_tuple(donne or "")
        return bool(a and b) and date_couverte(a, [b])
    cl, cd = cle(lu), cle(donne)
    if not cl or not cd:
        return False
    if f" {cl} " in f" {cd} " or f" {cd} " in f" {cl} ":
        return True
    g = _gentiles()
    return cl in g["vers_gentiles"].get(cd, ()) or cd in g["vers_gentiles"].get(cl, ())
