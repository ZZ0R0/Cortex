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
    if re.search(r"\b(a|an|the|and|by|with|from)\s*[.;:]?\s*$", phrase.strip(), flags=re.I) or not phrase.strip():
        defauts.append("phrase tronquée")
    if phrase[:1].islower():
        defauts.append("minuscule initiale")
    # (articles en minuscules seulement : « Samuel A. Lewis », « U.S.A » ne sont pas des articles)
    if re.search(r"(?<![\w.])(a|an|the)\s+(of|in|for|by|on|at|and|with|from|is|was)\b|(?<![\w.])(a|an|the)\s*[,;:)]"
                 r"|^(The|A|An)\s+(is|was|of)\b", phrase):
        defauts.append("mot manquant")              # « USS Protector was a of the United States Navy. », « At the , Kozköy… »
    if entree is not None and entree.faits:
        sujets = {cle(s) for s, _, _ in entree.faits if s != INCONNU}
        texte = f" {cle(phrase)} "
        for objet in sorted({cle(o) for _, _, o in entree.faits if o != INCONNU and cle(o) not in sujets}, key=len, reverse=True):
            texte = texte.replace(f" {objet} ", " ")          # « Olin » de « Franklin W. Olin » ne nomme pas John M. Olin
        if sujets and not any(any(f" {m} " in texte for m in sj.split() if m not in MOTS_OUTILS and len(m) > 2) or f" {sj} " in texte
                              for sj in sujets):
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
                self._ajouter(alias)
                for g in gentiles["vers_gentiles"].get(alias, ()):
                    self._ajouter(g)
            for g in gentiles["vers_gentiles"].get(cle(v), ()):
                self._ajouter(g)
            for p in gentiles["vers_pays"].get(cle(v), ()):
                self._ajouter(p)

    def _ajouter(self, valeur: str) -> None:
        mots = tuple(cle(valeur).split())
        self.mots.update(m for m in mots if not m.isdigit())
        self.suites.add(mots)
        for i in range(len(mots)):
            for j in range(i + 1, min(len(mots), i + 10) + 1):
                self.suites.add(mots[i:j])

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
    while k < len(mots):
        meilleur = 0
        for n in range(min(10, len(mots) - k), 0, -1):
            if tuple(cle(w) for w, _, _ in mots[k:k + n]) in entree.suites:
                meilleur = n
                break
        if meilleur:
            a, z = mots[k][1], mots[k + meilleur - 1][2]
            couvert[a:z] = [True] * (z - a)
            k += meilleur
        else:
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
    return inventions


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

    @property
    def sans_invention(self) -> bool:
        return not self.inventions_mots and not self.inventions_relues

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
                    qui.append(k)
        lectures = self.lecteur.lire(demandes) if (self.lecteur and demandes) else [None] * len(demandes)
        lus: list[list[tuple[str, str, str]]] = [[] for _ in phrases]
        for k, lecture in zip(qui, lectures):
            if lecture is None:
                continue
            for h, r, t, _ in lecture.faits_nommes():
                lus[k].append((h, r, t))
        sortie = []
        for k, (phrase, e) in enumerate(zip(phrases, entrees)):
            relues = []
            vus = set()
            for h, r, t in lus[k]:
                if (cle(h), r, cle(t)) in vus:
                    continue
                vus.add((cle(h), r, cle(t)))
                if (re.fullmatch(r"\d{1,2}", t.strip()) or re.fullmatch(rf"(?:{MOIS})\s+\d{{1,2}}|\d{{1,2}}\s+(?:{MOIS})", t.strip())) \
                        and t.strip() in phrase:
                    continue                  # un morceau de date lu seul (« 3 » de « died 3 May 1885 ») : la date est relue par les mots
                if set(cle(t).split()) <= MOTS_DES_GABARITS and any(r in f for f in FAMILLES_TOLEREES):
                    continue                  # « citizen of » de « is a citizen of … » : un mot du gabarit, pas une valeur
                if not e.valeur_couverte(t) or not e.valeur_couverte(h):
                    relues.append((h, r, t))
                    continue
                # toléré seulement si aucun fait de l'entrée ne relie ces deux valeurs par une relation stricte d'une autre famille
                # (« Aktan Abdykalykov is a citizen of Sokuluk District » quand Sokuluk District est son lieu de naissance : invention)
                # (sauf si la phrase dit aussi la relation stricte par ses mots : « who was born in Chillán, Chile » lu « citizen of
                # Chile » est une lecture du lecteur, pas une invention)
                bas = f" {cle(phrase)} "
                lien_strict = any(not any(r2 in f for f in FAMILLES_TOLEREES) and not meme_famille(r, r2)
                                  and ((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2)))
                                  and not any(f" {m} " in bas for m in MOTS_DE_RELATION.get(r2, ())) for s2, r2, o2 in e.faits)
                if any(r in f for f in FAMILLES_TOLEREES) and not lien_strict:
                    continue
                relie = any((meme_famille(r, r2) and ((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2))))
                            or (inverses(r, r2) and _meme(h, o2) and _meme(t, s2)) for s2, r2, o2 in e.faits)
                if not relie:
                    relie = sujet_intermediaire(phrase, h, r, t, e)
                if not relie:
                    relues.append((h, r, t))
            connus = [(s, r, o) for s, r, o in e.faits if INCONNU not in (s, o)]
            relus = sum(any(meme_famille(r, r2) and _meme(s, h) and _meme(o, t) for h, r2, t in lus[k]) for s, r, o in connus)
            sortie.append(Relecture(phrase, relire_mots(phrase, e), relues, omissions(phrase, e), relus, len(connus),
                                    defauts_d_ecriture(phrase, e)))
        return sortie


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
