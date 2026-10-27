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
Une phrase est **vérifiée** quand elle n'a aucune invention, ni de mots ni relue.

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

from intellect.interface_jeu import MOTS_OUTILS, PRONOMS_DU_SUJET, charger_gentiles, cle  # noqa: E402
from intellect.interface_questions import INCONNU, est_date_iso  # noqa: E402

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
            for g in gentiles["vers_gentiles"].get(cle(v), ()):
                self._ajouter(g)
            for p in gentiles["vers_pays"].get(cle(v), ()):
                self._ajouter(p)

    def _ajouter(self, valeur: str) -> None:
        mots = tuple(cle(valeur).split())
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
        if all(couvert[a:z]) or not (w[:1].isupper() or any(c.isdigit() for c in w)):
            a_relire = False
        elif bas in PRONOMS_DU_SUJET or bas in MOTS_ADMIS_A_MAJUSCULE or (rang == 0 and bas in MOTS_OUTILS):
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

    @property
    def verifiee(self) -> bool:
        return not self.inventions_mots and not self.inventions_relues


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
            for s in sujets[:6]:
                demandes.append((s, phrase))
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
                if not e.valeur_couverte(t) or not e.valeur_couverte(h):
                    relues.append((h, r, t))
                    continue
                if any(r in f for f in FAMILLES_TOLEREES):
                    continue
                relie = any(meme_famille(r, r2) and ((_meme(h, s2) and _meme(t, o2)) or (_meme(h, o2) and _meme(t, s2)))
                            for s2, r2, o2 in e.faits)
                if not relie:
                    relues.append((h, r, t))
            connus = [(s, r, o) for s, r, o in e.faits if INCONNU not in (s, o)]
            relus = sum(any(meme_famille(r, r2) and _meme(s, h) and _meme(o, t) for h, r2, t in lus[k]) for s, r, o in connus)
            sortie.append(Relecture(phrase, relire_mots(phrase, e), relues, omissions(phrase, e), relus, len(connus)))
        return sortie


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
