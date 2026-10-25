#!/usr/bin/env python3
"""Le répondeur composé pour 2Wiki, sans modèle : les questions à plusieurs sauts décomposées en actions takalaya (monde A, §2.4).

    .venv/bin/python poc/intellect/compose.py --base poc/data/takalaya/2wiki-contextes.rkyv --jeu poc/data/jeux/2wiki/dev.json --limite 2000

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

from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402
from mesures.couverture import Resolveur  # noqa: E402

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
    "holy roman empire", "byzantine empire", "ottoman empire", "roman empire", "kingdom of hungary", "kingdom of bohemia",
}
# pour « même pays » : les nations du Royaume-Uni se replient sur lui (« English » et « British » → même pays)
NATION_VERS_ETAT = {"england": "united kingdom", "scotland": "united kingdom", "wales": "united kingdom", "northern ireland": "united kingdom"}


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


def meme_pays(a: str | None, b: str | None) -> bool | None:
    """« English » et « British » → vrai ; « France » et « French » → vrai ; « France » et « Italy » → faux ; un côté vide → rien."""
    if not a or not b:
        return None
    ca, cb = pays_canonique(a), pays_canonique(b)
    if ca is None or cb is None:   # des lieux inconnus de la table : on compare le texte
        return normaliser(a) == normaliser(b)
    return NATION_VERS_ETAT.get(ca, ca) == NATION_VERS_ETAT.get(cb, cb)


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

# les gabarits reconnus dont la relation finale n'a pas de lecteur : (motif → le sujet, le nom de la relation manquante)
SANS_LECTEUR = (
    (r"^where (?:does|did|do) (.+?) (?:work|work at|graduate|graduate from|study|study at|teach|teach at)$", "travail_formation"),
    (r"^(?:where|what) (?:is|was) the place of burial of (.+)$", "sepulture"),
    (r"^(?:what is the award that|which award|what award) (.+?) (?:got|received|won|earned|win|receive)$", "recompense"),
    (r"^what (?:is|was) the cause of death of (.+)$", "cause_mort"),
    (r"^why did (.+?) die$", "cause_mort"),
)


class RepondeurCompose:
    def __init__(self, base) -> None:
        self.base = base
        self.resolveur = Resolveur(base, souple=False)
        self.roles = {r: base.vocabulary_id(r) for r in ("agent", "patient", "lieu", "temps", "naissance", "mort", "publication", "valeur",
                                                        "enfant", "pere", "mere", "parent", "epoux", "membre",
                                                        "lieu_naissance", "lieu_mort", "nationalite", "pays")}
        self.verbes = {v: base.id(v) for v in ("direct", "bear", "die", "release", "write", "produce", "perform", "compose",
                                               "parent", "conjoint", "frere_soeur")}
        self.verbes_sortie = {base.id(v) for v in ("release", "premiere", "air", "publish", "broadcast", "debut", "open") if base.id(v) is not None}

    # ── les sauts ──
    def entite(self, texte: str) -> int | None:
        ids, _ = self.resolveur.resoudre(texte.strip(" .?,"))
        return ids[0] if ids else None

    def evenements(self, e: int, tete: str) -> list[int]:
        """Les événements de tête `tete` où l'entité est une partie, les plus comptés d'abord."""
        verbe = self.verbes.get(tete) or self.base.id(tete)
        if verbe is None:
            return []
        evs = [x for x in self.base.occurrences_all(e) if self.base.head(x) == verbe]
        evs.sort(key=lambda x: -(self.base.compound_count(x) or 0))
        return evs

    def liens(self, e: int, role: str) -> list[int]:
        """Les cibles du lien `role` (« nationalite », « lieu_naissance »…) de l'entité, les plus pesées d'abord ; rien si le rôle
        n'existe pas encore dans la base."""
        r = self.roles.get(role)
        if r is None:
            return []
        cibles = sorted(self.base.links(e, r), key=lambda c: -c[1])
        return [c for c, _ in cibles]

    def agent(self, e: int, verbe: str) -> int | None:
        """L'agent de l'événement `verbe` dont l'entité est une partie : `direct{agent: ?, patient: X}` → le réalisateur."""
        for ev in self.evenements(e, verbe):
            a = self.base.part(ev, self.roles["agent"])
            if a is not None and a != e and not self.base.is_compound(a):
                return a
        return None

    def director(self, e: int) -> int | None:
        return self.agent(e, "direct")

    def directors(self, e: int) -> list[int]:
        """Tous les réalisateurs distincts d'une œuvre (« which film has more directors »)."""
        vus: list[int] = []
        for ev in self.evenements(e, "direct"):
            a = self.base.part(ev, self.roles["agent"])
            if a is not None and a != e and not self.base.is_compound(a) and a not in vus:
                vus.append(a)
        return vus

    def date(self, e: int, role: str) -> float | None:
        """La valeur AAAAMMJJ de la date d'une entité pour un rôle (`naissance`, `mort`, `publication`) : le lien explicite, sinon
        l'événement (`bear`, `die`, `release`) où elle est partie avec une partie `temps`."""
        for q, _ in self.base.links(e, self.roles[role]):
            v = self.valeur_date(q)
            if v is not None:
                return v
        verbe = {"naissance": "bear", "mort": "die", "publication": "release"}[role]
        for ev in self.evenements(e, verbe):
            q = self.base.part(ev, self.roles["temps"])
            if q is not None:
                v = self.valeur_date(q)
                if v is not None:
                    return v
        if role == "publication":
            # « Blind Shaft (2003) », « the 2003 film Blind Shaft » : la date est rattachée au titre par le rôle `temps` (dates.py, règle 4) ;
            # pour une œuvre, c'est sa date de sortie. Un événement de sortie (`premiere`, `air`…) où l'œuvre est partie vaut aussi.
            for q, _ in self.base.links(e, self.roles["temps"]):
                v = self.valeur_date(q)
                if v is not None:
                    return v
            for ev in self.base.occurrences_all(e)[:20]:
                q = self.base.part(ev, self.roles["temps"])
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

    def lieu(self, e: int, verbe: str, large: bool = False) -> int | None:
        """Le lieu de naissance (`bear`) ou de mort (`die`) : le lien `lieu_naissance` / `lieu_mort` d'abord (plusieurs lieux possibles :
        le premier, ou le plus large — un pays — si `large`), sinon la partie `lieu` de l'événement."""
        lieux = self.liens(e, {"bear": "lieu_naissance", "die": "lieu_mort"}[verbe])
        if large:
            pays = [l for l in lieux if pays_canonique(self.base.name(l))]
            if pays:
                return pays[0]
        if lieux:
            return lieux[0]
        for ev in self.evenements(e, verbe):
            l = self.base.part(ev, self.roles["lieu"])
            if l is not None and not self.base.is_compound(l):
                return l
        return None

    def pays(self, e: int) -> int | None:
        """Le pays d'une personne (lien `nationalite`) ou d'une œuvre (lien `pays`), sinon un lieu de naissance qui est un pays."""
        for role in ("nationalite", "pays"):
            cibles = self.liens(e, role)
            if cibles:
                return cibles[0]
        return self.lieu(e, "bear", large=True) if self.liens(e, "lieu_naissance") else None

    def parent(self, e: int, lequel: str) -> int | None:
        """Le père (`father`), la mère (`mother`) ou un parent de genre inconnu (`parent`) : l'événement `parent{enfant: E, pere: ?}` /
        `{…, mere: ?}` / `{…, parent: ?}`, rien sinon. L'ancien repli par les notions de parenté du corpus (« his father Y » donne
        `x →possession→ father` et `y →identite→ father`) rendait n'importe quel Y portant l'identité « father » : la base n'enregistre
        pas la provenance (`base.provenance` est vide), donc rien ne relie Y à E ; un saut vide vaut mieux qu'une réponse fausse."""
        role = {"father": "pere", "mother": "mere", "parent": "parent"}[lequel]
        roles = [role] if lequel != "parent" else ["parent", "pere", "mere"]
        for ev in self.evenements(e, "parent"):
            if self.base.part(ev, self.roles["enfant"]) != e:
                continue
            for r in roles:
                p = self.base.part(ev, self.roles[r]) if self.roles.get(r) is not None else None
                if p is not None and p != e:
                    return p
        return None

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

    def _nom(self, e: int | None) -> str | None:
        return None if e is None else self.base.name(e)

    def _date_texte(self, v: float | None) -> str | None:
        if v is None:
            return None
        s = f"{int(v):08d}"
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"

    def _saut(self, courant: int, s: str):
        """Un saut élémentaire appliqué à une entité : rend un id, une valeur de date, ou rien."""
        if s == "director":
            return self.director(courant)
        if s in ("performer", "composer"):
            return self.agent(courant, {"performer": "perform", "composer": "compose"}[s])
        if s in ("father", "mother", "parent"):
            return self.parent(courant, s)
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
        courant: int | float | None = e
        for s in chaine:
            courant = self._saut(courant, s)
            sauts.append({"saut": s, "resultat": courant if isinstance(courant, float) else self._nom(courant)})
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
        meme = meme_pays(self._nom(pa), self._nom(pb))
        return ("yes" if meme else "no"), ""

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
        v, r = self._chaine(texte, chaine, sauts)
        return (self._nom(v) if nom else v, r) if v is not None else (None, r)

    def _duree(self, texte: str, sauts: list[dict]) -> float | None:
        n, _ = self._chaine(texte, ["naissance"], sauts)
        m, _ = self._chaine(texte, ["mort"], sauts)
        return None if n is None or m is None else m - n


def meme_reponse(obtenu: str | None, attendu: str) -> bool:
    """Deux dates se valent par leur valeur (« 1882-04-17 » et « April 17, 1882 »), avec tolérance quand l'une n'a pas le jour ou le mois ;
    deux pays par leur nom canonique (« american », « America », « United States ») ; un lieu obtenu plus fin que l'attendu est accepté
    (« del norte colorado » pour « Colorado ») ; le reste à la lettre près, sans ponctuation ni casse."""
    if obtenu is None:
        return False
    da, do = analyser_date_texte(attendu), analyser_date_texte(obtenu)
    if da and do:
        return valeur_de_date(da)[:4] == valeur_de_date(do)[:4] and (valeur_de_date(da) == valeur_de_date(do) or "00" in valeur_de_date(da)[4:] or "00" in valeur_de_date(do)[4:])
    pa, po = pays_canonique(attendu), pays_canonique(obtenu)
    if pa is not None and po is not None:
        return pa == po
    no, na = normaliser(obtenu), normaliser(attendu)
    # un lieu écrit plus finement que la réponse attendue : « new york new york » pour « New York », « del norte colorado » pour « Colorado »
    return no == na or (len(na) >= 4 and no.endswith(" " + na))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, default=None)
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    base = takalaya.Takalaya.load(str(args.base))
    rep = RepondeurCompose(base)
    if args.question:
        print(json.dumps(rep.repondre(args.question), ensure_ascii=False, indent=2))
        return
    t0 = time.time()
    questions = json.load(open(args.jeu, encoding="utf-8"))
    if args.limite:
        questions = questions[: args.limite]
    par_type: dict[str, Counter] = {}
    raisons: Counter = Counter()
    sortie = Path(str(args.jeu) + f".compose.{args.base.stem}.jsonl")
    justes = 0
    with open(sortie, "w", encoding="utf-8") as f:
        for q in questions:
            r = rep.repondre(q["question"])
            juste = meme_reponse(r["reponse"], q["answer"])
            justes += juste
            c = par_type.setdefault(q["type"], Counter())
            c["total"] += 1
            c["justes"] += juste
            c["reconnues"] += r["raison"] != "gabarit inconnu"
            if not juste:
                raisons[r["raison"] or "réponse fausse"] += 1
            f.write(json.dumps({**r, "attendu": q["answer"], "type": q["type"], "juste": juste}, ensure_ascii=False) + "\n")
    n = len(questions)
    print(f"{n:,} questions · exact match {justes / n:.1%} ({justes}) · {time.time() - t0:.0f} s → {sortie}")
    for t, c in par_type.items():
        print(f"  {t:<20} {c['justes']:>5} / {c['total']:<6} exacts · gabarit reconnu {c['reconnues'] / c['total']:.0%}")
    for r, nb in raisons.most_common(12):
        print(f"  {nb:>6}  {r}")


if __name__ == "__main__":
    main()
