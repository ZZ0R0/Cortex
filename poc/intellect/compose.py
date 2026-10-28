#!/usr/bin/env python3
"""Le répondeur composé pour 2Wiki, sans modèle : les questions à plusieurs sauts décomposées en actions takalaya (monde A, §2.4).

    .venv/bin/python poc/intellect/compose.py --base poc/data/takalaya/2wiki-contextes.rkyv --jeu poc/data/jeux/2wiki/dev.json --limite 2000
    (« --phrase » : chaque réponse mise aussi en phrase par l'interface générative, `interface_generative.py`, PLAN §8.6)

À quoi ça sert : les questions de 2WikiMultihopQA sont engendrées par une grammaire de gabarits (« Who is the mother of the director of
film X? », « Which film was released first, A or B? », « Where was the director of film X born? », « Are both directors of films A and
B from the same country? »). Un lecteur déterministe les reconnaît et les transforme en une suite de **sauts** sur takalaya :
`director(X)` lit l'événement `direct{agent: ?, patient: X}` ; `father(E)` lit l'événement `parent{enfant: E, pere: ?}` ; `spouse(E)` lit
l'autre partie `epoux` de l'événement `conjoint` ; `date(E, naissance)` lit la quantité `date{valeur: AAAAMMJJ}` au bout du lien
`naissance` ; `lieu(E, bear)` lit le lien `lieu_naissance`, sinon la partie `lieu` de l'événement `bear{patient: E}` ; `pays(E)` lit
le lien `nationalite` (une personne) ou `pays` (une œuvre), sinon le lieu de naissance qui est un pays ; une comparaison lit deux dates
et choisit ; une question « same country » lit deux pays et répond « yes » / « no ». C'est exactement la liste d'actions que la
politique du §2.4 doit apprendre à enchaîner ; ici elle est écrite à la main, pour fixer la référence et montrer où la base manque.

Les relations dérivées se décomposent en sauts élémentaires : « paternal grandmother » = father puis mother ; « father-in-law » =
spouse puis father ; « child-in-law » = child puis spouse ; « uncle » = un frère d'un parent (`frere_soeur`, parties `membre`).

Ce qu'il rend : la réponse (un nom, une date, « yes » / « no »), les sauts faits (chacun avec ce qu'il a trouvé), et la raison quand
il échoue : « gabarit inconnu » (la question n'est pas reconnue), « entité absente », « saut vide » (la base n'a pas le fait).

Sur un jeu : la part de réponses exactes par type de question (une date est comparée par sa valeur, pas par sa graphie ; un pays par
son nom canonique : « American », « America » et « United States » se valent) et le détail dans `<jeu>.compose.<base>.jsonl`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.transition_v3 import premieres_sources  # noqa: E402
from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402
from mesures.couverture import Resolveur, est_lien_d_homonyme  # noqa: E402

try:   # les pays et les régions connus de la règle des lieux (« panama », « california », « bavaria »…) ; la règle peut bouger : on s'en passe
    from ingestion.regles.lieux import PAYS as PAYS_DE_L_INGESTION, REGIONS as REGIONS_DE_L_INGESTION  # noqa: E402
except Exception:  # pragma: no cover
    PAYS_DE_L_INGESTION = REGIONS_DE_L_INGESTION = frozenset()

OEUVRE = r"(?:film|movie|album|song|magazine|book|novel|single|game|play|musical|series|short)"
ENTITE = r"(.+?)"

# ── les pays : adjectif (« american ») et alias (« america ») → le nom canonique en minuscules (« united states ») ──
GENTILES = {
    "american": "united states", "british": "united kingdom", "english": "england", "scottish": "scotland", "welsh": "wales",
    "irish": "ireland", "french": "france", "german": "germany", "canadian": "canada", "spanish": "spain", "italian": "italy",
    "indian": "india", "austrian": "austria", "norwegian": "norway", "chinese": "china", "australian": "australia",
    "swedish": "sweden", "polish": "poland", "russian": "russia", "japanese": "japan", "dutch": "netherlands", "danish": "denmark",
    "mexican": "mexico", "brazilian": "brazil", "argentine": "argentina", "argentinian": "argentina", "swiss": "switzerland",
    "belgian": "belgium", "portuguese": "portugal", "greek": "greece", "turkish": "turkey", "iranian": "iran", "persian": "iran",
    "pakistani": "pakistan", "hungarian": "hungary", "czech": "czech republic", "finnish": "finland", "korean": "south korea",
    "south korean": "south korea", "north korean": "north korea", "filipino": "philippines", "philippine": "philippines",
    "egyptian": "egypt", "israeli": "israel", "soviet": "soviet union", "byzantine": "byzantine empire", "ottoman": "ottoman empire",
    "venezuelan": "venezuela", "chilean": "chile", "colombian": "colombia", "romanian": "romania", "ukrainian": "ukraine",
    "serbian": "serbia", "croatian": "croatia", "bulgarian": "bulgaria", "nigerian": "nigeria", "south african": "south africa",
    "indonesian": "indonesia", "thai": "thailand", "vietnamese": "vietnam", "taiwanese": "taiwan", "cuban": "cuba", "peruvian": "peru",
    "new zealander": "new zealand", "icelandic": "iceland", "estonian": "estonia", "latvian": "latvia", "lithuanian": "lithuania",
    "slovak": "slovakia", "slovenian": "slovenia", "bangladeshi": "bangladesh", "sri lankan": "sri lanka", "nepalese": "nepal",
    "malaysian": "malaysia", "singaporean": "singapore", "hong konger": "hong kong", "moroccan": "morocco", "algerian": "algeria",
    "tunisian": "tunisia", "lebanese": "lebanon", "syrian": "syria", "iraqi": "iraq", "saudi": "saudi arabia", "jamaican": "jamaica",
    "uruguayan": "uruguay", "bolivian": "bolivia", "ecuadorian": "ecuador", "luxembourgish": "luxembourg", "maltese": "malta",
    "cypriot": "cyprus", "georgian": "georgia", "armenian": "armenia", "azerbaijani": "azerbaijan", "kazakh": "kazakhstan",
    "mongolian": "mongolia", "kenyan": "kenya", "ghanaian": "ghana", "ethiopian": "ethiopia", "prussian": "prussia",
    "yugoslav": "yugoslavia", "czechoslovak": "czechoslovakia", "roman": "roman empire", "austro-hungarian": "austria-hungary",
    "west german": "germany", "east german": "germany", "burmese": "myanmar", "afghan": "afghanistan",
    "trinidadian": "trinidad and tobago", "puerto rican": "puerto rico",
}
ALIAS_PAYS = {
    "america": "united states", "usa": "united states", "us": "united states", "u.s.": "united states", "u.s.a.": "united states",
    "united states of america": "united states", "the united states": "united states", "uk": "united kingdom", "u.k.": "united kingdom",
    "britain": "united kingdom", "great britain": "united kingdom", "the united kingdom": "united kingdom", "holland": "netherlands",
    "the netherlands": "netherlands", "ussr": "soviet union", "people's republic of china": "china", "prc": "china",
    "republic of china": "taiwan", "republic of ireland": "ireland", "korea": "south korea", "republic of korea": "south korea",
    "czechia": "czech republic", "west germany": "germany", "east germany": "germany", "nazi germany": "germany",
    "german empire": "germany", "kingdom of italy": "italy", "russian empire": "russia", "russian federation": "russia",
    "kingdom of france": "france", "french republic": "france", "kingdom of england": "england", "kingdom of spain": "spain",
    "empire of japan": "japan", "qing dynasty": "china", "qing": "china", "ming dynasty": "china", "ming": "china",
    "kingdom of the netherlands": "netherlands", "polish–lithuanian commonwealth": "polish-lithuanian commonwealth",
}
PAYS_CONNUS = set(GENTILES.values()) | set(ALIAS_PAYS.values()) | {
    "united states", "united kingdom", "hong kong", "new zealand", "polish-lithuanian commonwealth", "austria-hungary",
    "holy roman empire", "byzantine empire", "ottoman empire", "roman empire", "kingdom of hungary", "kingdom of bohemia", "myanmar",
} | set(PAYS_DE_L_INGESTION)
# pour « même pays » : les nations du Royaume-Uni se replient sur lui (« English » et « British » → même pays)
NATION_VERS_ETAT = {"england": "united kingdom", "scotland": "united kingdom", "wales": "united kingdom", "northern ireland": "united kingdom"}

# Les régions qui désignent un pays sans le nommer : un lieu de naissance « Hartford, Connecticut » répond « United States » à « which
# country is X from » (sur dev.json, 2Wiki attend « American » / « United States » quand la base n'a qu'un État des États-Unis).
ETATS_UNIS = ("alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida", "georgia",
              "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts",
              "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey",
              "new mexico", "new york", "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island",
              "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia",
              "wisconsin", "wyoming", "washington d.c.", "washington, d.c.", "district of columbia", "puerto rico")
REGION_VERS_PAYS = {**{e: "united states" for e in ETATS_UNIS},
                    **{p: "canada" for p in ("ontario", "quebec", "british columbia", "alberta", "manitoba", "saskatchewan", "nova scotia",
                                             "new brunswick", "newfoundland", "newfoundland and labrador", "prince edward island")},
                    **{e: "australia" for e in ("new south wales", "victoria", "queensland", "western australia", "south australia",
                                                "tasmania", "australian capital territory", "northern territory")}}
# tout ce qui, en queue d'un nom de lieu, n'est qu'un englobant : « saginaw michigan » → « saginaw » ; « naples florida united states » → « naples »
LIEUX_ENGLOBANTS = PAYS_CONNUS | set(REGION_VERS_PAYS) | set(REGIONS_DE_L_INGESTION) | {"u.s.", "usa", "uk"}
LONGUEUR_MAX_ENGLOBANT = 4

# Les titres et les particules qui s'ajoutent ou se retirent d'un nom de personne sans changer la personne : « King Talal of Jordan » et
# « Talal of Jordan », « Princess Margriet of the Netherlands » et « princess margriet netherlands » (la fusion des noms propres de
# l'analyse perd « of » et « the »).
TITRES_DE_PERSONNE = frozenset({"king", "queen", "prince", "princess", "emperor", "empress", "sir", "lord", "lady", "duke", "duchess",
                                "count", "countess", "grand", "margrave", "landgrave", "archduke", "archduchess", "infanta", "infante",
                                "dom", "saint", "st", "the", "of", "de", "von", "van", "and"})

# Un agent qui n'est pas un nom : « directed by his older brother N. T. Rama Rao » donne `direct{agent: old brother}` quand la tête du groupe
# fusionné est le nom commun ; « son », « husband », « earl » de même. Ces mots ne désignent jamais la réponse : on passe à l'événement suivant.
MOTS_DE_PARENTE = frozenset({"son", "daughter", "brother", "sister", "husband", "wife", "father", "mother", "parent", "uncle", "aunt",
                             "nephew", "niece", "cousin", "friend", "partner", "child", "children", "grandson", "granddaughter",
                             "grandfather", "grandmother", "widow", "widower", "fiancé", "fiancée", "stepson", "stepdaughter",
                             "earl", "duke", "count", "prince", "princess", "king", "queen", "lord", "lady", "baron", "baroness",
                             "marquess", "emperor", "bishop", "archbishop", "chancellor", "general", "director", "producer", "actor",
                             "actress", "writer", "age", "home", "battle", "accident", "crash", "war"})
ADJECTIFS_DE_PARENTE = frozenset({"old", "older", "elder", "eldest", "younger", "youngest", "late", "second", "first", "third", "half",
                                  "twin", "his", "her", "their", "former", "future", "then", "same", "own", "in", "law", "road", "car"})


def est_nom_commun(nom: str | None) -> bool:
    """« old brother », « son », « husband », « earl », « road accident » → vrai ; « n. t. rama rao », « david » → faux."""
    if not nom:
        return False
    mots = nom.replace("-", " ").split()
    return all(m in MOTS_DE_PARENTE or m in ADJECTIFS_DE_PARENTE for m in mots) and any(m in MOTS_DE_PARENTE for m in mots)


def pays_canonique(texte: str | None) -> str | None:
    """Le nom canonique d'un pays écrit en adjectif, en alias ou en nom : « American » → « united states », « America » → « united
    states », « the United Kingdom » → « united kingdom », « English » → « england », « Paris » → rien."""
    if not texte:
        return None
    t = re.sub(r"\s+", " ", texte.lower().replace("–", "-")).strip(" .")
    t = re.sub(r"^(?:the )", "", t) if t not in ALIAS_PAYS else t
    if t in GENTILES:
        return GENTILES[t]
    if t in ALIAS_PAYS:
        return ALIAS_PAYS[t]
    return t if t in PAYS_CONNUS else None


def pays_de_la_region(texte: str | None) -> str | None:
    """« Connecticut » → « united states », « Ontario » → « canada », « Paris » → rien."""
    if not texte:
        return None
    return REGION_VERS_PAYS.get(re.sub(r"\s+", " ", texte.lower()).strip(" ."))


def meme_pays(a: str | None, b: str | None) -> bool | None:
    """« English » et « British » → vrai ; « France » et « French » → vrai ; « France » et « Italy » → faux ; un côté vide → rien."""
    if not a or not b:
        return None
    ca, cb = pays_canonique(a), pays_canonique(b)
    if ca is None or cb is None:   # des lieux inconnus de la table : on compare le texte
        return normaliser(a) == normaliser(b)
    return NATION_VERS_ETAT.get(ca, ca) == NATION_VERS_ETAT.get(cb, cb)


def normaliser_nom(texte: str | None) -> str:
    """Comme `normaliser`, le tiret en plus traité comme un espace : « Yuen Siu-tien » → « yuen siu tien », pas « yuen siutien » (la base
    écrit les noms sans tiret, `normaliser` le supprime)."""
    return normaliser(re.sub(r"[-–—]", " ", texte or ""))


def formes_sans_englobants(mots: list[str]) -> list[list[str]]:
    """Le nom, puis le nom privé un à un de ses lieux englobants connus, par la fin : [« naples », « florida », « united », « states »] →
    lui-même, [« naples », « florida »], [« naples »] ; [« germany »] → lui seul (jamais vide)."""
    mots = list(mots)
    formes = [mots]
    retire = True
    while retire and len(mots) > 1:
        retire = False
        for taille in range(min(LONGUEUR_MAX_ENGLOBANT, len(mots) - 1), 0, -1):
            if " ".join(mots[-taille:]) in LIEUX_ENGLOBANTS:
                mots = mots[:-taille]
                formes.append(mots)
                retire = True
                break
    return formes


def sans_titres(mots: list[str]) -> list[str]:
    """[« king », « talal », « of », « jordan »] → [« talal », « jordan »]."""
    return [m for m in mots if m not in TITRES_DE_PERSONNE]


def meme_lieu(obtenu: str, attendu: str) -> bool:
    """Deux lieux se valent sans leurs englobants : « saginaw michigan » et « Saginaw, Michigan » ; « hollywood california » et
    « Hollywood » ; « los angeles » et « Los Angeles, California » ; « naples florida united states » et « Florida » (un lieu obtenu plus
    fin que l'attendu est accepté, comme « del norte colorado » pour « Colorado ») ; « istanbul turkey » et « Constantinople » non."""
    for mo in formes_sans_englobants(normaliser_nom(obtenu).split()):
        for ma in formes_sans_englobants(normaliser_nom(attendu).split()):
            if mo == ma or (len(mo) > len(ma) and len(" ".join(ma)) >= 4 and mo[-len(ma):] == ma):
                return True
    return False


def meme_personne(obtenu: str, attendu: str) -> bool:
    """Deux noms se valent sans leurs titres ni leurs particules : « king talal jordan » et « Talal of Jordan » ; « margrave philibert of
    baden baden » et « Philibert, Margrave of Baden-Baden » ; « sir thomas lawley » et « Sir Thomas Lawley, 1st Baronet » non (le 2nd
    baronet porte le même nom)."""
    mo, ma = sans_titres(normaliser_nom(obtenu).split()), sans_titres(normaliser_nom(attendu).split())
    return bool(mo) and len(mo) >= 2 and mo == ma


# ── les relations dérivées → la suite de sauts élémentaires ──
RELATIONS = {
    "director": ["director"], "performer": ["performer"], "composer": ["composer"],
    "father": ["father"], "mother": ["mother"], "parent": ["parent"],
    "spouse": ["spouse"], "husband": ["spouse"], "wife": ["spouse"],
    "child": ["child"], "son": ["child"], "daughter": ["child"], "sibling": ["sibling"], "brother": ["sibling"], "sister": ["sibling"],
    "paternal grandfather": ["father", "father"], "maternal grandfather": ["mother", "father"],
    "paternal grandmother": ["father", "mother"], "maternal grandmother": ["mother", "mother"],
    "grandfather": ["parent", "father"], "grandmother": ["parent", "mother"], "grandchild": ["child", "child"],
    "father-in-law": ["spouse", "father"], "mother-in-law": ["spouse", "mother"], "child-in-law": ["child", "spouse"],
    "sibling-in-law": ["sibling-in-law"], "uncle": ["uncle"], "aunt": ["uncle"],
    "stepmother": ["stepparent"], "stepfather": ["stepparent"],
}
MOTIF_RELATION = "|".join(sorted(RELATIONS, key=len, reverse=True))
SAUTS_VERS_UNE_PERSONNE = frozenset({"director", "performer", "composer", "father", "mother", "parent", "spouse", "child", "sibling",
                                     "sibling-in-law", "uncle", "stepparent"})

# les gabarits reconnus dont la relation finale n'a pas de lecteur : (motif → le sujet, le nom de la relation manquante)
SANS_LECTEUR = (
    (r"^where (?:does|did|do) (.+?) (?:work|work at|graduate|graduate from|study|study at|teach|teach at)$", "travail_formation"),
    (r"^(?:where|what) (?:is|was) the place of burial of (.+)$", "sepulture"),
    (r"^(?:what is the award that|which award|what award) (.+?) (?:got|received|won|earned|win|receive)$", "recompense"),
    (r"^what (?:is|was) the cause of death of (.+)$", "cause_mort"),
    (r"^why did (.+?) die$", "cause_mort"),
)


class _Ambigu:
    """Le résultat d'un saut unique (père, mère) dont la base donne plusieurs valeurs incompatibles : ni une réponse, ni un saut vide."""

    def __repr__(self) -> str:
        return "AMBIGU"


AMBIGU = _Ambigu()


class RepondeurCompose:
    def __init__(self, base) -> None:
        self.base = base
        self.resolveur = Resolveur(base, souple=False)
        # les titres des paragraphes de la question en cours (posés par `main`) : ils ne servent qu'à choisir, pour un nom court partagé par
        # plusieurs articles (« The Uninvited Guest »), la clé de celui que le jeu donne (`couverture.cles_du_contexte`) ; vide → comme avant
        self.titres_contexte: list[str] = []
        self.question_en_cours: str | None = None
        self.roles = {r: base.vocabulary_id(r) for r in ("agent", "patient", "lieu", "moment", "naissance", "mort", "publication", "valeur",
                                                        "enfant", "pere", "mere", "parent", "epoux", "membre",
                                                        "lieu_naissance", "lieu_mort", "nationalite", "pays", "dans", "alias")}
        self.verbes = {v: base.id(v) for v in ("direct", "bear", "die", "release", "write", "produce", "perform", "compose",
                                               "parent", "conjoint", "frere_soeur")}
        self.verbes_sortie = {base.id(v) for v in ("release", "premiere", "air", "publish", "broadcast", "debut", "open") if base.id(v) is not None}

    # ── les sauts ──
    def _links(self, e: int, role: int) -> list[tuple[int, int]]:
        """Les cibles d'un rôle de l'entité, SANS les comptes nuls : un lien remis à 0 (`replace`, une correction humaine) reste listé
        par takalaya (D15 : zéro est un compte valide, l'humain le voit dans le texte), mais il n'est plus un fait pour le répondeur.
        Exemple : après `replace(güneş, naissance, date 2014, 0)`, le lien n'est plus lu ; la date de 1998 l'est."""
        return [(c, n) for c, n in self.base.links(e, role) if n > 0]

    def _occurrences(self, e: int) -> list[int]:
        """Les événements où l'entité est une partie, SANS ceux dont le compte est nul (`set_compound_count(ev, 0)`)."""
        return [ev for ev in self.base.occurrences_all(e) if (self.base.compound_count(ev) or 0) > 0]

    def entite(self, texte: str) -> int | None:
        """L'id d'un nom de la question : la clé de l'article que les titres du contexte désignent s'il y en a une (« The Uninvited Guest » →
        `the uninvited guest (1924 film)`), sinon la notion du nom (`Resolveur.resoudre`)."""
        ids, _ = self.resolveur.resoudre_dans_le_contexte(texte.strip(" .?,"), self.titres_contexte, self.question_en_cours)
        return ids[0] if ids else None

    def evenements(self, e: int, tete: str) -> list[int]:
        """Les événements de tête `tete` où l'entité est une partie, les plus comptés d'abord."""
        verbe = self.verbes.get(tete) or self.base.id(tete)
        if verbe is None:
            return []
        evs = [x for x in self._occurrences(e) if self.base.head(x) == verbe]
        evs.sort(key=lambda x: -(self.base.compound_count(x) or 0))
        return evs

    def liens(self, e: int, role: str) -> list[int]:
        """Les cibles du lien `role` (« nationalite », « lieu_naissance »…) de l'entité, les plus pesées d'abord ; rien si le rôle
        n'existe pas encore dans la base."""
        r = self.roles.get(role)
        if r is None:
            return []
        cibles = sorted(self._links(e, r), key=lambda c: -c[1])
        return [c for c, _ in cibles]

    def agent(self, e: int, verbe: str) -> int | None:
        """L'agent de l'événement `verbe` dont l'entité est une partie : `direct{agent: ?, patient: X}` → le réalisateur. Un agent qui
        n'est pas un nom (« son », « old brother », « husband » : la tête du groupe « his older brother N. T. Rama Rao » mal choisie) est
        passé — sans lui, un saut vide ; avec lui, une réponse fausse."""
        for ev in self.evenements(e, verbe):
            for a in self._agents(ev, e):
                return a
        return None

    def _agents(self, ev: int, e: int) -> list[int]:
        """Les parties `agent` d'un événement qui sont des noms, sans l'entité elle-même : `direct{agent: producer, agent: julian amyes,
        patient: a hill in korea}` → [julian amyes]."""
        return [a for r, a in self.base.parts(ev) if r == self.roles["agent"] and a != e and not self.base.is_compound(a)
                and not est_nom_commun(self.base.name(a))]

    def director(self, e: int) -> int | None:
        return self.agent(e, "direct")

    def directors(self, e: int) -> list[int]:
        """Tous les réalisateurs distincts d'une œuvre (« which film has more directors »)."""
        vus: list[int] = []
        for ev in self.evenements(e, "direct"):
            vus += [a for a in self._agents(ev, e) if a not in vus]
        return vus

    def date(self, e: int, role: str) -> float | None:
        """La valeur AAAAMMJJ de la date d'une entité pour un rôle (`naissance`, `mort`, `publication`) : le lien explicite, sinon
        l'événement (`bear`, `die`, `release`) où elle est partie avec une partie `temps`. Entre plusieurs liens, le plus compté, à compte
        égal le premier (préférer la date la plus précise a été essayé : « Lucrèce Borgia » a « 1953 » et « 2009-05-26 », la précise
        est la fausse)."""
        for q, _ in sorted(self._links(e, self.roles[role]), key=lambda c: -c[1]):
            v = self.valeur_date(q)
            if v is not None:
                return v
        verbe = {"naissance": "bear", "mort": "die", "publication": "release"}[role]
        for ev in self.evenements(e, verbe):
            q = self.base.part(ev, self.roles["moment"])
            if q is not None:
                v = self.valeur_date(q)
                if v is not None:
                    return v
        if role == "publication":
            # « Blind Shaft (2003) », « the 2003 film Blind Shaft » : la date est rattachée au titre par le rôle `temps` (dates.py, règle 4) ;
            # pour une œuvre, c'est sa date de sortie. Un événement de sortie (`premiere`, `air`…) où l'œuvre est partie vaut aussi.
            for q, _ in self._links(e, self.roles["moment"]):
                v = self.valeur_date(q)
                if v is not None:
                    return v
            for ev in self._occurrences(e)[:20]:
                q = self.base.part(ev, self.roles["moment"])
                if q is not None and self.base.head(ev) in self.verbes_sortie:
                    v = self.valeur_date(q)
                    if v is not None:
                        return v
        return None

    def valeur_date(self, quantite: int) -> float | None:
        if not self.base.is_compound(quantite) or self.base.head(quantite) != self.base.id("date"):
            return None
        n = self.base.part(quantite, self.roles["valeur"])
        return None if n is None else self.base.numeric(n)

    @staticmethod
    def comparables(va: float, vb: float) -> bool:
        """Deux dates se comparent si leur partie commune les sépare : « 2015-03-18 » et « 2015-00-00 » ne se comparent pas (George Andreadis
        est mort le 30 décembre 2015, la base n'a gardé que l'année) ; « 2015-03-18 » et « 2016-00-00 » si."""
        sa, sb = f"{int(va):08d}", f"{int(vb):08d}"
        for coupe in (4, 6):   # l'année, puis l'année et le mois
            if (sa[coupe:] == "0" * (8 - coupe) or sb[coupe:] == "0" * (8 - coupe)):
                return sa[:coupe] != sb[:coupe]
        return True

    def lieu(self, e: int, verbe: str) -> int | None:
        """Le lieu de naissance (`bear`) ou de mort (`die`) : le lien `lieu_naissance` / `lieu_mort` d'abord, sinon la partie `lieu` de
        l'événement. La règle des lieux écrit chaque maillon de « born in Saginaw, Michigan » (« saginaw », « michigan ») ET la chaîne
        entière (« saginaw michigan »), tous au même compte ; le tri par compte départageait alors par l'ordre des ids, et « michigan »
        (une notion ancienne) passait devant. La chaîne entière — le lien dont les mots contiennent ceux de tous les autres — est la
        réponse complète : elle passe en premier."""
        lieux = self.liens(e, {"bear": "lieu_naissance", "die": "lieu_mort"}[verbe])
        lieux = [l for l in lieux if not est_nom_commun(self.base.name(l))]   # « died at home », « died in a road accident »
        if lieux:
            mots = {l: set(self.base.name(l).split()) for l in lieux}
            chaines = [l for l in lieux if all(mots[autre] <= mots[l] for autre in lieux)]
            return chaines[0] if chaines else lieux[0]
        for ev in self.evenements(e, verbe):
            l = self.base.part(ev, self.roles["lieu"])
            if l is not None and not self.base.is_compound(l) and not est_nom_commun(self.base.name(l)):
                return l
        return None

    def pays_tous(self, e: int) -> list[str]:
        """Tous les pays d'une entité, en nom canonique, les plus pesés d'abord : les liens `nationalite` (une personne) et `pays` (une
        œuvre) qui sont des pays — « german », « germany » → [« germany »] ; une personne naturalisée en a deux ; sinon un lieu de naissance
        qui est un pays ou une région connue (« hartford connecticut » → « united states »). Un lien qui n'est ni l'un ni l'autre
        (« mihály kertész », le nom de naissance pris pour un lieu) ne compte pas."""
        pays: list[str] = []
        for role in ("nationalite", "pays"):
            for c in self.liens(e, role):
                nom = self.base.name(c)
                # la règle des lieux n'écrit ces liens que pour un adjectif de nationalité ou un pays : un nom hors de nos tables
                # (« panamanian », « kyrgyz republic ») reste un pays, pris tel quel
                p = pays_canonique(nom) or nom
                if p not in pays:
                    pays.append(p)
        # « scottish » et « british » sont écrits ensemble (la règle des lieux ajoute l'État à la nation) : la nation, plus précise, d'abord
        pays.sort(key=lambda p: p not in NATION_VERS_ETAT)
        if not pays:
            for c in self.liens(e, "lieu_naissance"):
                nom = self.base.name(c)
                p = pays_canonique(nom) or pays_de_la_region(nom) or pays_de_la_region(" ".join(nom.split()[-2:])) or pays_de_la_region(nom.split()[-1])
                if p is not None and p not in pays:
                    pays.append(p)
                # « plainfield new jersey →dans→ new jersey » (quatrième campagne de l'extracteur : l'englobant n'est plus un second lien
                # `lieu_naissance`, c'est un lien `dans` depuis la chaîne) : le pays est au bout des englobants
                for englobant in self.liens(c, "dans"):
                    nom_e = self.base.name(englobant)
                    p = pays_canonique(nom_e) or pays_de_la_region(nom_e)
                    if p is not None and p not in pays:
                        pays.append(p)
        return pays

    def pays(self, e: int) -> str | None:
        """Le pays d'une entité, le plus pesé (`pays_tous`) ; rien si la base n'en connaît aucun."""
        return (self.pays_tous(e) or [None])[0]

    def parent(self, e: int, lequel: str, dernier: bool = False):
        """Le père (`father`), la mère (`mother`) ou un parent de genre inconnu (`parent`) : l'événement `parent{enfant: E, pere: ?}` /
        `{…, mere: ?}` / `{…, parent: ?}`, rien sinon. L'ancien repli par les notions de parenté du corpus (« his father Y » donne
        `x →possession→ father` et `y →identite→ father`) rendait n'importe quel Y portant l'identité « father » : la base n'enregistre
        pas la provenance (`base.provenance` est vide), donc rien ne relie Y à E ; un saut vide vaut mieux qu'une réponse fausse.

        Un père est unique : quand la base en donne plusieurs, de noms incompatibles (« henry ii » a pour pères Geoffrey Plantagenet,
        Waleran I et William Marshal — la notion est partagée par tous les Henri II, le titre après la virgule ayant été perdu), on
        ne choisit pas : `AMBIGU`. Deux noms sont compatibles quand les mots de l'un sont dans l'autre (« john cecil » et « john cecil
        5th earl of exeter ») : le plus long est rendu (`_unique`), sauf si un saut suit (`dernier` faux) et que la base ne sait rien
        de lui."""
        role = {"father": "pere", "mother": "mere", "parent": "parent"}[lequel]
        roles = [role] if lequel != "parent" else ["parent", "pere", "mere"]
        candidats: list[int] = []
        for ev in self.evenements(e, "parent"):
            if self.base.part(ev, self.roles["enfant"]) != e:
                continue
            for r in roles:
                p = self.base.part(ev, self.roles[r]) if self.roles.get(r) is not None else None
                if p is not None and p != e and p not in candidats and not est_nom_commun(self.base.name(p)):
                    candidats.append(p)
        return self._unique(candidats, dernier)

    def _unique(self, candidats: list[int], dernier: bool):
        """Un seul candidat, ou des candidats compatibles → le plus long ; des candidats incompatibles → `AMBIGU` ; aucun → rien.
        Le plus long d'abord : « bona » seul est un carrefour (toutes les Bona), « bona of savoy » une personne. Quand un saut suit
        (`dernier` faux), le plus long de ceux dont la base sait quelque chose (`richesse` > 0) : « john hay williams 2nd » (rien d'autre
        que l'événement `parent`) cède à « john hay williams » (dates de naissance et de mort), que le saut suivant peut lire. Mesuré sur
        dev.json : le plus long partout, 3 443 justes et 379 fausses ; le mieux documenté partout, 3 460 et 412 ; l'un pour la réponse et
        l'autre pour les sauts intermédiaires garde les deux gains."""
        if not candidats:
            return None
        mots = {c: set(self.base.name(c).split()) for c in candidats}
        plus_long = max(candidats, key=lambda c: len(mots[c]))
        if all(mots[c] <= mots[plus_long] for c in candidats):
            return plus_long if dernier else max(candidats, key=lambda c: (self.richesse(c) > 0, len(mots[c])))
        return AMBIGU

    def richesse(self, e: int) -> int:
        """Le nombre de rôles biographiques que la base connaît de l'entité : naissance, mort, lieu de naissance, lieu de mort, nationalité,
        et `enfant` (elle est l'enfant d'un événement `parent` : elle a un père ou une mère)."""
        return sum(1 for r in ("naissance", "mort", "lieu_naissance", "lieu_mort", "nationalite", "enfant") if self.liens(e, r))

    def parents(self, e: int) -> list[int]:
        """Les deux parents, tous rôles confondus (pour « uncle », « grandfather » sans côté)."""
        trouves: list[int] = []
        for ev in self.evenements(e, "parent"):
            if self.base.part(ev, self.roles["enfant"]) != e:
                continue
            for r in ("pere", "mere", "parent"):
                p = self.base.part(ev, self.roles[r]) if self.roles.get(r) is not None else None
                if p is not None and p != e and p not in trouves:
                    trouves.append(p)
        return trouves

    def enfants(self, e: int) -> list[int]:
        """Les enfants : les événements `parent` où E est `pere`, `mere` ou `parent` → la partie `enfant`."""
        trouves: list[int] = []
        for ev in self.evenements(e, "parent"):
            enfant = self.base.part(ev, self.roles["enfant"])
            if enfant is None or enfant == e or enfant in trouves:
                continue
            if any(self.roles.get(r) is not None and self.base.part(ev, self.roles[r]) == e for r in ("pere", "mere", "parent")):
                trouves.append(enfant)
        return trouves

    def _autres_parties(self, e: int, tete: str, role: str) -> list[int]:
        """Les autres parties de rôle `role` des événements `tete` où E est une partie de ce rôle : `conjoint{epoux: E, epoux: ?}`."""
        trouves: list[int] = []
        if self.roles.get(role) is None:
            return trouves
        for ev in self.evenements(e, tete):
            ids = [x for r, x in self.base.parts(ev) if r == self.roles[role]]
            if e in ids:
                trouves += [x for x in ids if x != e and x not in trouves]
        return trouves

    def conjoints(self, e: int) -> list[int]:
        return self._autres_parties(e, "conjoint", "epoux")

    def freres_soeurs(self, e: int) -> list[int]:
        return self._autres_parties(e, "frere_soeur", "membre")

    def oncle(self, e: int) -> int | None:
        """Un frère ou une sœur d'un des parents (la base ne donne pas le genre : « uncle » et « aunt » lisent la même chose)."""
        for p in self.parents(e):
            fs = self.freres_soeurs(p)
            if fs:
                return fs[0]
        return None

    def beau_frere(self, e: int) -> int | None:
        """Le frère ou la sœur du conjoint, sinon le conjoint d'un frère ou d'une sœur."""
        for c in self.conjoints(e):
            fs = self.freres_soeurs(c)
            if fs:
                return fs[0]
        for f in self.freres_soeurs(e):
            cs = self.conjoints(f)
            if cs:
                return cs[0]
        return None

    def beau_parent(self, e: int) -> int | None:
        """Le conjoint d'un parent qui n'est pas lui-même un parent de E."""
        parents = self.parents(e)
        for p in parents:
            for c in self.conjoints(p):
                if c not in parents:
                    return c
        return None

    # ── la grammaire ──
    def repondre(self, question: str) -> dict:
        """Les séparateurs des deux entités (« A and B », « A or B ») sont les seuls « and » / « or » en minuscules de la question :
        les noms sont en casse de titre (« Me And You And The World »). On les marque (« & », « | ») avant de passer en minuscules."""
        q = re.sub(r"\s+", " ", question.strip()).rstrip("?").strip()
        marque = q.replace(" and ", " & ").replace(" or ", " | ")
        ql = marque.lower()
        sauts: list[dict] = []
        try:
            r = self._repondre(ql, marque, sauts)
        except Exception as erreur:  # une question mal formée ne doit pas arrêter l'évaluation
            return {"question": question, "reponse": None, "raison": f"erreur : {erreur}", "sauts": sauts}
        if r is None:
            return {"question": question, "reponse": None, "raison": "gabarit inconnu", "sauts": sauts}
        reponse, raison = r
        return {"question": question, "reponse": reponse, "raison": raison, "sauts": sauts}

    def _nom(self, e) -> str | None:
        """Le nom d'un id ; une chaîne (un pays canonique rendu par `pays`) est rendue telle quelle."""
        if e is None or e is AMBIGU:
            return None
        return e if isinstance(e, str) else self.base.name(e)

    def _date_texte(self, v: float | None) -> str | None:
        if v is None:
            return None
        s = f"{int(v):08d}"
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"

    def _saut(self, courant: int, s: str, dernier: bool = False):
        """Un saut élémentaire appliqué à une entité : rend un id, une valeur de date, ou rien. `dernier` : c'est le saut dont le résultat
        est la réponse (le choix entre plusieurs noms d'une même personne en dépend : `_unique`)."""
        if s == "director":
            return self.director(courant)
        if s in ("performer", "composer"):
            return self.agent(courant, {"performer": "perform", "composer": "compose"}[s])
        if s in ("father", "mother", "parent"):
            return self.parent(courant, s, dernier)
        if s == "child":
            return (self.enfants(courant) or [None])[0]
        if s == "spouse":
            return (self.conjoints(courant) or [None])[0]
        if s == "sibling":
            return (self.freres_soeurs(courant) or [None])[0]
        if s == "sibling-in-law":
            return self.beau_frere(courant)
        if s == "uncle":
            return self.oncle(courant)
        if s == "stepparent":
            return self.beau_parent(courant)
        if s in ("naissance", "mort", "publication"):
            return self.date(courant, s)
        if s in ("lieu_bear", "lieu_die"):
            return self.lieu(courant, s.split("_")[1])
        if s == "pays":
            return self.pays(courant)
        raise ValueError(f"saut inconnu : {s}")

    def _chaine(self, texte_entite: str, chaine: list[str], sauts: list[dict]):
        """Applique une suite de sauts (« director », « father », « spouse », « naissance », « lieu_bear », « pays »…) à une entité."""
        e = self.entite(texte_entite)
        sauts.append({"saut": "entite", "texte": texte_entite, "id": e, "nom": self._nom(e)})
        if e is None:
            return None, "entité absente"
        courant = e
        for i, s in enumerate(chaine):
            courant = self._saut(courant, s, dernier=(i == len(chaine) - 1))
            sauts.append({"saut": s, "resultat": courant if isinstance(courant, float) else self._nom(courant)})
            if courant is AMBIGU:
                return None, f"ambigu : {s}"
            if courant is None:
                return None, f"saut vide : {s}"
        return courant, ""

    def _repondre(self, ql: str, marque: str, sauts: list[dict]):
        r = self._meme_pays(ql, marque, sauts)
        if r is not None:
            return r
        r = self._comparaison(ql, sauts)
        if r is not None:
            return r
        return self._composition(ql, sauts)

    # ── « Are A and B from the same country ? » → yes / no ──
    def _meme_pays(self, ql: str, marque: str, sauts: list[dict]):
        """Les deux entités sont les suites de mots en casse de titre ; tout ce qui est en minuscules autour (« are both directors of
        films », « , originate from the same country ») est le cadre. Si le cadre nomme le réalisateur, on saute d'abord par `director`."""
        if not re.search(r"same (?:country|nationality)", ql):
            return None
        mots = marque.split(" ")
        mots[0] = mots[0].lower()   # l'auxiliaire (« Are », « Do ») est en majuscule par la position, pas par le nom
        m = re.match(r"^(?:\w+) (.+?) (?:have|has|share|shares|is|are|of) the same nationality as (.+)$", " ".join(mots))
        if m:
            a, b, cadre = m.group(1), m.group(2), ""
        else:
            if " & " not in marque:
                return None
            gauche, droite = " ".join(mots).split(" & ", 1)
            a, cadre_a = self._sans_cadre(gauche.split(" "), debut=True)
            b, cadre_b = self._sans_cadre(droite.split(" "), debut=False)
            b, cadre_c = self._sans_cadre(b.split(" "), debut=True)   # « & director of film B »
            cadre = " ".join([cadre_a, cadre_b, cadre_c]).lower()
        if not a or not b:
            return None
        chaine = ["director"] if "director" in cadre else []
        pa, ra = self._chaine(a, chaine + ["pays"], sauts)
        pb, rb = self._chaine(b, chaine + ["pays"], sauts)
        if pa is None or pb is None:
            return None, (ra or rb)
        # une personne a souvent deux pays (« German-born American ») : « yes » dès qu'un pays est commun aux deux listes, les nations du
        # Royaume-Uni repliées sur lui ; `pays_tous` relit l'entité au bout de la chaîne (le réalisateur, ou l'entité elle-même)
        ea, eb = self._bout(a, chaine), self._bout(b, chaine)
        tous_a = {NATION_VERS_ETAT.get(p, p) for p in (self.pays_tous(ea) if ea is not None else [pa])}
        tous_b = {NATION_VERS_ETAT.get(p, p) for p in (self.pays_tous(eb) if eb is not None else [pb])}
        return ("yes" if tous_a & tous_b else "no"), ""

    def _bout(self, texte_entite: str, chaine: list[str]) -> int | None:
        """L'id au bout d'une chaîne de sauts entre entités (sans le dernier saut vers une valeur), sans rien noter dans `sauts`."""
        courant = self.entite(texte_entite)
        for s in chaine:
            if courant is None or courant is AMBIGU:
                return None
            courant = self._saut(courant, s)
        return None if courant is AMBIGU else courant

    @staticmethod
    def _sans_cadre(mots: list[str], debut: bool) -> tuple[str, str]:
        """Retire les mots du cadre (en minuscules, ou de ponctuation) au début (`debut`) ou à la fin d'un segment ; rend l'entité et
        le cadre retiré. « Are both directors of films The Princess Bride (Film) » → (« The Princess Bride (Film) », « are both directors of films »)."""
        def est_cadre(mot: str) -> bool:
            return mot == "" or not mot[0].isalnum() or mot[0].islower()
        cadre: list[str] = []
        while mots and est_cadre(mots[0] if debut else mots[-1]):
            cadre.append(mots.pop(0) if debut else mots.pop())
        entite = " ".join(mots).strip(" ,:")
        return entite, " ".join(cadre)

    # ── les comparaisons : « …, A or B » ──
    def _comparaison(self, ql: str, sauts: list[dict]):
        # « which film came out first, A | B » (la virgule sépare la tête des deux entités) ; « who was born first out of A & B » ;
        # « was A | B born first »
        m = re.match(rf"^(.*?),\s+{ENTITE}\s+\|\s+(.+)$", ql) or re.match(rf"^(.*?)\s+(?:out of|between)\s+{ENTITE}\s+&\s+(.+)$", ql)
        if m:
            tete, a, b = m.group(1).strip(" ,"), m.group(2), m.group(3)
        else:
            m = re.match(rf"^((?:was|were|is) ){ENTITE}\s+\|\s+(.+?) ((?:born|died?) (?:first|earlier|later)|older|younger)$", ql)
            if not m:
                return None
            tete, a, b = m.group(1) + m.group(4), m.group(2), m.group(3)
        chaine, cle, sens = None, None, None
        if re.search(rf"which {OEUVRE} has more directors", tete):
            na, ra = self._chaine(a, ["director"], sauts)
            nb, rb = self._chaine(b, ["director"], sauts)
            if na is None or nb is None:
                return None, (ra or rb)
            ca, cb = len(self.directors(self.entite(a))), len(self.directors(self.entite(b)))
            if ca == cb:
                return None, "égalité"
            return (a if ca > cb else b).strip(), ""
        if re.search(rf"which {OEUVRE} (?:was released|came out|was published|was made)", tete):
            chaine, cle = [], "publication"
        elif re.search(rf"which {OEUVRE} (?:has the|whose|has a) director", tete):
            chaine = ["director"]
            cle = "mort" if "die" in tete else "naissance"
        elif re.search(r"^(?:who|which person|was|were|is) ", tete):
            chaine, cle = [], ("mort" if re.search(r"die|death", tete) else "naissance")
        if chaine is None or cle is None:
            return None
        # le sens : « first / earlier / older » → la plus petite date ; « later / more recently / younger » → la plus grande
        if re.search(r"first|earlier|older", tete):
            sens = "min"
        if re.search(r"later|more recently|younger|longer", tete):   # « lived longer » : la plus grande durée
            sens = "max"
        if "younger" in tete or "older" in tete:   # plus jeune = né plus tard
            sens = "max" if "younger" in tete else "min"
        if sens is None:
            return None
        if "lived longer" in tete:
            va = self._duree(a, sauts)
            vb = self._duree(b, sauts)
        else:
            va, ra = self._chaine(a, chaine + [cle], sauts)
            vb, rb = self._chaine(b, chaine + [cle], sauts)
        if va is None or vb is None:
            return None, "saut vide : comparaison"
        if va == vb:
            return None, "égalité"
        if "lived longer" not in tete and not self.comparables(va, vb):
            return None, "dates imprécises"   # « 2015-03-18 » contre « 2015-00-00 » : la base ne permet pas de trancher
        gagnant = a if ((va < vb) == (sens == "min")) else b
        return gagnant.strip(), ""

    # ── les compositions : un sujet (« the director of film X », « X's father ») et une question sur lui ──
    def _composition(self, ql: str, sauts: list[dict]):
        for motif in (rf"^(?:who is|who was) the director of {OEUVRE} (.+)$", rf"^who directed (?:the )?{OEUVRE} (.+)$"):
            m = re.match(motif, ql)
            if m:
                return self._fin(m.group(1), ["director"], sauts, nom=True)
        # « what nationality is the director of film X », « which country X's father is from », « which country is X from »
        m = (re.match(r"^(?:what|which) nationality (?:is|was|does|did|has|had) (.+?)(?: have)?$", ql)
             or re.match(r"^(?:which|what) country (?:is |was |does |did )?(.+?)(?: is| was| does| did)? (?:from|come from|belong to)$", ql))
        if m:
            chaine, texte = self._decomposer(m.group(1))
            if texte is None:
                return None
            return self._fin(texte, chaine + ["pays"], sauts, nom=True)
        # « where was the director of film X born », « where was the place of death of X's father », « when is X's father's birthday »
        m = re.match(r"^(?:where|when) (?:was|were|is|did|does) (.+?) (born|die|died)$", ql)
        if m:
            sujet, evenement, date = m.group(1), ("bear" if m.group(2) == "born" else "die"), ql.startswith("when")
        elif (m := re.match(r"^(?:what|where|when) (?:is|was) the (place|date) of (birth|death) of (.+)$", ql)):
            sujet, evenement, date = m.group(3), ("bear" if m.group(2) == "birth" else "die"), m.group(1) == "date"
        elif (m := re.match(r"^when (?:is|was) (.+?)\s?'s birthday$", ql)):
            sujet, evenement, date = m.group(1), "bear", True
        if m:
            chaine, texte = self._decomposer(sujet)
            if texte is None:
                return None
            if date:
                v, r = self._chaine(texte, chaine + ["naissance" if evenement == "bear" else "mort"], sauts)
                return (self._date_texte(v), r) if v is not None else (None, r)
            v, r = self._chaine(texte, chaine + [f"lieu_{evenement}"], sauts)
            return (self._nom(v), r) if v is not None else (None, r)
        # les formes reconnues dont la relation finale n'a pas de lecteur (le format fixé ne porte ni la sépulture, ni l'employeur, ni
        # les études, ni les récompenses, ni la cause de la mort) : on résout le sujet, puis on échoue avec une raison distincte
        for motif, relation in SANS_LECTEUR:
            m = re.match(motif, ql)
            if m:
                chaine, texte = self._decomposer(m.group(1))
                if texte is None:
                    return None
                v, r = self._chaine(texte, chaine, sauts)
                if v is None:
                    return None, r
                sauts.append({"saut": relation, "resultat": None})
                return None, f"relation sans lecteur : {relation}"
        # « who is the spouse of the director of film X », « who is X's paternal grandmother », « who is the father-in-law of X »
        m = re.match(r"^who (?:is|was|are|were) (?:the )?(.+)$", ql)
        if m:
            chaine, texte = self._decomposer(m.group(1))
            if texte is None or not chaine:
                return None
            return self._fin(texte, chaine, sauts, nom=True)
        return None

    def _decomposer(self, sujet: str) -> tuple[list[str], str | None]:
        """« mother of the director of film X » → (["director", "mother"], "X") ; « X's father-in-law » → (["spouse", "father"], "X") ;
        « the director of film X » → (["director"], "X") ; « X » → ([], "X") ; un sujet avec une relation inconnue → ([], None)."""
        chaine: list[str] = []
        s = sujet.strip()
        while True:
            m = re.match(rf"^(?:the )?({MOTIF_RELATION}) of (?:the )?(?:{OEUVRE} )?(.+)$", s)
            if m:
                chaine.insert(0, m.group(1))
                s = m.group(2)
                continue
            m = re.match(rf"^(.+?)\s?'s ({MOTIF_RELATION})$", s)
            if m:
                chaine.insert(0, m.group(2))
                s = m.group(1)
                continue
            break
        if re.match(r"^(?:the )?(?:award|cause|producer|editor|screenwriter|founder|publisher|writer|cinematographer) of ", s):
            return [], None   # une relation que la base ne porte pas encore : « award », « cause of death », « producer »…
        resolu: list[str] = []
        for c in chaine:
            resolu += RELATIONS[c]
        return resolu, s

    def _fin(self, texte: str, chaine: list[str], sauts: list[dict], nom: bool):
        """La réponse nommée au bout de la chaîne. Une personne désignée par un seul mot (« eleanor » pour « Eleanor of Arborea »,
        « anna » pour « Anna of Hesse ») n'est pas identifiée : sur dev.json, 24 de ces réponses sur 27 étaient fausses, la notion d'un
        prénom seul est le carrefour de toutes ses porteuses. On rend la raison « nom incomplet » plutôt qu'un nom."""
        v, r = self._chaine(texte, chaine, sauts)
        if v is None:
            return None, r
        reponse = self._nom(v) if nom else v
        if nom and chaine and chaine[-1] in SAUTS_VERS_UNE_PERSONNE and isinstance(reponse, str) and len(reponse.split()) == 1:
            return None, f"nom incomplet : {chaine[-1]}"
        return reponse, r

    def _duree(self, texte: str, sauts: list[dict]) -> float | None:
        n, _ = self._chaine(texte, ["naissance"], sauts)
        m, _ = self._chaine(texte, ["mort"], sauts)
        return None if n is None or m is None else m - n


def meme_reponse(obtenu: str | None, attendu: str, base=None) -> bool:
    """Deux dates se valent par leur valeur (« 1882-04-17 » et « April 17, 1882 »), avec tolérance quand l'une n'a pas le jour ou le mois ;
    deux pays par leur nom canonique (« american », « America », « United States ») ; un lieu obtenu plus fin que l'attendu est accepté
    (« del norte colorado » pour « Colorado ») ; le reste à la lettre près, sans ponctuation ni casse. Avec `base` : une graphie liée par un
    lien `alias` à l'attendu, dans un sens ou dans l'autre (« king edward iv of england » obtenu pour « Edward IV of England » attendu : la base
    porte `king edward iv of england →alias→ edward iv of england`), vaut aussi — c'est la quatrième campagne de l'extracteur : une graphie
    canonique par fait, les autres en alias."""
    if obtenu is None:
        return False
    if base is not None and meme_par_alias(obtenu, attendu, base):
        return True
    da, do = analyser_date_texte(attendu), analyser_date_texte(obtenu)
    if da and do:
        return valeur_de_date(da)[:4] == valeur_de_date(do)[:4] and (valeur_de_date(da) == valeur_de_date(do) or "00" in valeur_de_date(da)[4:] or "00" in valeur_de_date(do)[4:])
    pa, po = pays_canonique(attendu), pays_canonique(obtenu)
    if pa is not None and po is not None:
        # « wales » pour « British » : la nation désigne la même nationalité, plus finement (pas l'inverse : « british » pour « Welsh » non)
        return pa == po or NATION_VERS_ETAT.get(po) == pa
    if normaliser_nom(obtenu) == normaliser_nom(attendu):   # « yuen siu tien » pour « Yuen Siu-tien »
        return True
    # un lieu écrit avec ou sans ses englobants : « saginaw michigan » pour « Saginaw, Michigan », « hollywood california » pour « Hollywood »,
    # « los angeles » pour « Los Angeles, California », « del norte colorado » pour « Colorado » (plus fin que l'attendu)
    return meme_lieu(obtenu, attendu) or meme_personne(obtenu, attendu)


def meme_par_alias(obtenu: str, attendu: str, base) -> bool:
    """Vrai si la notion `obtenu` a pour alias une notion dont le nom est l'attendu (à la normalisation près), ou si une notion dont le nom
    est l'attendu a `obtenu` pour alias. Les alias sont lus dans la base (`alias`, les 200 sources les plus comptées à rebours)."""
    role = base.vocabulary_id("alias")
    if role is None:
        return False
    n_obtenu = base.id(obtenu)
    if n_obtenu is None:
        return False
    cible = normaliser_nom(attendu)
    vus, frontiere = {n_obtenu}, [n_obtenu]
    while frontiere:
        n = frontiere.pop()
        if normaliser_nom(base.name(n)) == cible:
            return True
        # pas d'une forme courte partagée vers un autre homonyme (« fame →alias→ fame (2009 film) ») ; la clé vers sa forme courte, oui
        voisins = ([c for c, _ in base.links(n, role) if not est_lien_d_homonyme(base.name(n), base.name(c))]
                   + [s for s, _ in premieres_sources(base, n, 200) if base.weight(s, role, n)])
        for v in voisins:
            if v not in vus:
                vus.add(v)
                frontiere.append(v)
    return False


# Les ouvriers de `main` sur un jeu (second audit d'optimisation §1.7, 28 octobre 2026) : la réponse à une question ne dépend que de la
# base et de la question (les titres du contexte et la question en cours sont posés avant chaque réponse ; les caches du `Resolveur` ne
# gardent que des résultats de fonctions pures). Les tranches de questions sont calculées par des processus « fork » qui héritent du
# répondeur (base ouverte par `Archive.open`, partagée sans copie), relues DANS L'ORDRE (`imap`) et comptées par le principal comme le
# faisait la boucle unique : le fichier `.jsonl` et les comptes sont identiques.
_TRAVAIL_COMPOSE: dict = {}

PROCESSUS_DEFAUT = 16
QUESTIONS_PAR_TRANCHE = 200


def repondre_aux_questions(rep: RepondeurCompose, questions: list[dict], debut: int, fin: int) -> list[tuple[dict, bool]]:
    """Les réponses du répondeur aux questions `debut` à `fin` (exclue), dans l'ordre : (réponse, juste).

    À quoi ça sert : le calcul de `main` sur un jeu, séparé des comptes, pour être fait par tranches sur plusieurs cœurs.
    Exemple : sur la question « Who is the director of Blind Shaft? » (réponse attendue « Li Yang ») → [({"reponse": "li yang", …}, True)].
    Ce qu'elle fait : pose les titres du contexte et la question en cours, `repondre`, puis `meme_reponse` contre l'attendu.
    """
    sortie = []
    for q in questions[debut:fin]:
        rep.titres_contexte, rep.question_en_cours = [t for t, _ in q.get("context", [])], q["question"]
        r = rep.repondre(q["question"])
        sortie.append((r, meme_reponse(r["reponse"], q["answer"], rep.base)))
    return sortie


def _reponses_de_tranche(tranche: tuple[int, int]) -> list[tuple[dict, bool]]:
    return repondre_aux_questions(_TRAVAIL_COMPOSE["rep"], _TRAVAIL_COMPOSE["questions"], tranche[0], tranche[1])


def reponses_en_parallele(rep: RepondeurCompose, questions: list[dict], processus: int):
    """Les réponses à toutes les questions, calculées par `processus` ouvriers, rendues dans l'ordre des questions.

    À quoi ça sert : `compose.py --jeu` sur plusieurs cœurs, avec des réponses identiques question par question.
    Exemple : `list(reponses_en_parallele(rep, questions, 16))` = `repondre_aux_questions(rep, questions, 0, len(questions))`.
    Ce qu'elle fait : avec 1 processus (ou sans `fork` sur le système), la boucle unique ; sinon des tranches de 200 questions passées à
    un `Pool` « fork » (`execution.pool_fork`), relues par `imap` dans l'ordre des tranches.
    """
    import multiprocessing as mp
    from cortex import execution
    if processus <= 1 or len(questions) <= QUESTIONS_PAR_TRANCHE or "fork" not in mp.get_all_start_methods():
        yield from repondre_aux_questions(rep, questions, 0, len(questions))
        return
    tranches = [(i, min(i + QUESTIONS_PAR_TRANCHE, len(questions))) for i in range(0, len(questions), QUESTIONS_PAR_TRANCHE)]
    # le cache des lemmes de spaCy (`couverture.CacheLemmes`) n'est lu sur le disque qu'au premier nom résolu : lu ici, avant le `fork`,
    # il est hérité par les ouvriers au lieu d'être relu par chacun (19 Mo de JSON, ~1 s par ouvrier). Aucun texte n'est analysé.
    rep.resolveur.prechauffer(())
    _TRAVAIL_COMPOSE.update(rep=rep, questions=questions)
    try:
        with execution.pool_fork(min(processus, len(tranches))) as pool:
            for morceau in pool.imap(_reponses_de_tranche, tranches):
                yield from morceau
    finally:
        _TRAVAIL_COMPOSE.clear()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, default=None)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--phrase", action="store_true",
                   help="met aussi la réponse en phrase par l'interface générative (intellect/interface_generative.py)")
    p.add_argument("--processus", type=int, default=PROCESSUS_DEFAUT,
                   help=f"ouvriers pour les réponses d'un jeu (défaut {PROCESSUS_DEFAUT}) ; les réponses sont les mêmes quel que soit le nombre")
    args = p.parse_args(argv)
    import takalaya

    # `Archive.open` (second audit §1.6) : la base est lue sur le disque par mmap, sans copie en mémoire, et partagée par les ouvriers.
    # Le répondeur ne fait que lire.
    base = takalaya.Archive.open(str(args.base))
    rep = RepondeurCompose(base)
    if args.question:
        r = rep.repondre(args.question)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        if args.phrase:
            from intellect.interface_generative import faits_de_trace, mettre_en_phrase
            faits, reponse = faits_de_trace(r, [args.question])
            phrase, verifiee = mettre_en_phrase(args.question, faits, reponse)
            print(f"phrase : {phrase}   [vérifiée : {verifiee}]")
        return
    t0 = time.time()
    questions = json.load(open(args.jeu, encoding="utf-8"))
    if args.limite:
        questions = questions[: args.limite]
    par_type: dict[str, Counter] = {}
    raisons: Counter = Counter()
    sortie = Path(str(args.jeu) + f".compose.{args.base.stem}.jsonl")
    justes = 0
    lignes = []
    for q, (r, juste) in zip(questions, reponses_en_parallele(rep, questions, args.processus)):
        justes += juste
        c = par_type.setdefault(q["type"], Counter())
        c["total"] += 1
        c["justes"] += juste
        c["reconnues"] += r["raison"] != "gabarit inconnu"
        if not juste:
            raisons[r["raison"] or "réponse fausse"] += 1
        lignes.append({**r, "attendu": q["answer"], "type": q["type"], "juste": juste})
    if args.phrase:     # la phrase de chaque réponse, par l'interface générative, en lots
        from intellect.interface_generative import faits_de_trace, mettre_en_phrases, textes_de_question
        demandes = []
        for q, ligne in zip(questions, lignes):
            faits, reponse = faits_de_trace(ligne, textes_de_question(q))
            demandes.append({"question": q["question"], "faits": faits, "reponse": reponse, "type": q["type"]})
        for k in range(0, len(demandes), 512):
            for ligne, phrase in zip(lignes[k:k + 512], mettre_en_phrases(demandes[k:k + 512])):
                ligne["phrase"], ligne["phrase_verifiee"], ligne["phrase_source"] = phrase["phrase"], phrase["verifiee"], phrase["source"]
                # une comparaison dont la réponse contredit les faits de la trace : la phrase dit la conclusion des faits, le désaccord
                # est gardé ici (`interface_generative.mettre_en_phrases`)
                ligne["phrase_desaccord"] = phrase["desaccord"]
    with open(sortie, "w", encoding="utf-8") as f:
        for ligne in lignes:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    n = len(questions)
    print(f"{n:,} questions · exact match {justes / n:.1%} ({justes}) · {time.time() - t0:.0f} s → {sortie}")
    for t, c in par_type.items():
        print(f"  {t:<20} {c['justes']:>5} / {c['total']:<6} exacts · gabarit reconnu {c['reconnues'] / c['total']:.0%}")
    for r, nb in raisons.most_common(12):
        print(f"  {nb:>6}  {r}")


if __name__ == "__main__":
    main()
