"""Les tuteurs du groupe G5 — texte, lecture et cohérence des faits (PLAN-TUTEUR §3, cas 1, 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 23, 24).

Un tuteur rend une liste fermée d'options avec un score (`tuteurs.Option`). Ici, l'esprit demandé par l'utilisateur est la COHÉRENCE : chaque
tuteur s'appuie sur les faits déjà en base pour écarter, ou ranger en dernier, ce qui les contredit.

Deux familles :

1. **Les tuteurs de valeur** (cas 14, 15, 16, 17, 18, 23, 24). Le pas : un lecteur cherche la valeur d'une relation pour un sujet (« le père
   de Cleopatra IV »). La liste brute est ce que la base a écrit pour ce sujet et cette relation, chaque valeur avec son compte (le nombre de
   fois qu'elle a été lue). Le témoin naïf range par compte. Chaque tuteur range autrement, à partir d'autres faits de la base : les dates
   (une mort avant la naissance), les lieux (le pays des autres lieux), les types (l'objet de `director` est une personne), l'unicité (deux
   graphies d'un même père), les relations inverses (le père d'un frère), la négation (un fait lu dans « n'est pas né à »), la source (l'article
   du sujet plutôt qu'une mention ailleurs).
   Le contexte d'un tuteur de valeur : {"relation", "sujets": [ids], "valeurs": [{"id", "compte", "evenements": [{"id", "compte",
   "provenance"}]}], "titres_propres": [titres de l'article du sujet], "lecteur": un `Lecteur`}.
2. **Les tuteurs de lecture** (cas 1, 2, 3, 4, 5, 19) : la mention → le nœud, la paire d'entités → la relation, la question → la relation, le
   pronom → la personne, la date → le format, le nom court → le nom long du même document.

Le `Lecteur` est l'accès à takalaya (`LecteurTakalaya`, sur une archive ouverte en mmap) ; les tests lui substituent un lecteur fabriqué.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from tuteurs import Option

# ── le schéma des relations : ce que chaque relation attend ──

RELATIONS_DATES = ("date of birth", "date of death", "publication date", "inception")
# au_plus 1 : une seule valeur vraie par sujet (une personne a un père, un lieu de naissance)
FONCTIONNELLES = frozenset({"father", "mother", "date of birth", "date of death", "place of birth", "place of death", "place of burial"})
LIEUX = ("place of birth", "place of death", "place of burial")
PAYS = ("country of citizenship", "country of origin", "country")
PARENTE = ("father", "mother", "child", "spouse", "sibling")
# la nature du sujet de chaque relation (None : toute nature) ; l'objet : `requetes.NATURES_ATTENDUES`, « date » pour les dates
SUJET_ATTENDU: dict[str, frozenset[str] | None] = {
    **{r: frozenset({"work"}) for r in ("director", "performer", "composer", "producer", "publisher", "editor", "publication date",
                                        "country of origin")},
    **{r: frozenset({"person"}) for r in ("date of birth", "date of death", "place of birth", "place of death", "place of burial", "father",
                                          "mother", "child", "spouse", "sibling", "country of citizenship", "educated at", "employer",
                                          "award received", "cause of death", "occupation")},
    "founded by": frozenset({"organization", "work"}), "inception": None, "creator": None, "country": None,
}


def natures_objet(relation: str) -> frozenset[str] | None:
    """La nature attendue de l'objet : « date » pour les relations de date, celle de `requetes.NATURES_ATTENDUES` sinon, None si libre.
    Exemple : director → {person} ; place of birth → {place, country} ; date of death → {date} ; cause of death → None."""
    if relation in RELATIONS_DATES:
        return frozenset({"date"})
    from intellect.requetes import NATURES_ATTENDUES
    attendues = NATURES_ATTENDUES.get(relation)
    return None if attendues is None else attendues | TOLERANCES.get(relation, frozenset())


# Ce que la lecture du dev a montré comme valeurs justes d'une autre nature que celle de `requetes.NATURES_ATTENDUES` (2 novembre 2026) :
# un lieu d'inhumation ou de mort est souvent une abbaye, un hôpital (« westminster abbey » : organisation) ; une nationalité ou un pays
# s'écrit par une région (« western france » : lieu).
TOLERANCES = {**{r: frozenset({"organization"}) for r in ("place of birth", "place of death", "place of burial")},
              **{r: frozenset({"place"}) for r in ("country of citizenship", "country of origin", "country")}}


GENRE_ATTENDU = {"father": "m", "mother": "f"}
TETES_DE_PERSONNE_EN_TETE = frozenset({"king", "queen", "prince", "princess", "duke", "duchess", "emperor", "empress", "sultan", "pope",
                                       "sir", "lady", "lord", "countess", "earl", "baron", "baroness", "tsar", "infante",
                                       "infanta", "archduke", "archduchess", "margrave", "landgrave", "elector"})
MOTS_FEMININS = frozenset("""actress queen princess wife daughter mother sister woman girl countess duchess empress baroness lady dame
widow heiress consort_f nun abbess marchioness viscountess archduchess grand_duchess actresses singer_f she her""".split())
MOTS_MASCULINS = frozenset("""actor king prince husband son father brother man boy count duke emperor baron lord sir earl marquess viscount
archduke monk abbot pope bishop tsar sultan pharaoh he his""".split())


# ── l'accès à takalaya ──

class Lecteur:
    """Ce que les tuteurs lisent dans la base. `LecteurTakalaya` le fait sur une archive ; un test le fabrique avec des dictionnaires.

    Exemple : `lecteur.nature(3150)` → « person » ; `lecteur.genre(3150)` → « m » ; `lecteur.annee(id de date{valeur: 15160612})` → 1516 ;
    `lecteur.pays(id de vienna)` → {« austria »} ; `lecteur.valeurs([3118], "father")` → [(3150, 1)].
    """

    def nature(self, noeud: int) -> str | None: ...
    def genre(self, noeud: int) -> str | None: ...
    def est_date(self, noeud: int) -> bool: ...
    def annee(self, noeud: int) -> int | None: ...
    def precision_date(self, noeud: int) -> int: ...
    def pays(self, noeud: int) -> set[str]: ...
    def valeurs(self, sujets: list[int], relation: str) -> list[tuple[int, int]]: ...
    def nom(self, noeud: int) -> str: ...
    def nom_de_document(self, noeud: int) -> str: ...
    def nie(self, evenement: int) -> bool: ...
    def meme_chose(self, a: int, b: int) -> bool: ...


class LecteurTakalaya(Lecteur):
    """Le lecteur sur une base takalaya (2Wiki, archive mmap) : nature et genre d'un nœud, dates, pays d'un lieu, valeurs d'une relation.

    Exemple : `LecteurTakalaya(takalaya.Archive.open("data/takalaya/2wiki-contextes.rkyv"))`.
    Ce qu'il fait : s'appuie sur le banc d'ingestion (`Banc` : résolution, extension aux alias, faits du rôle) et sur l'exécuteur des
    requêtes (`Executeur.nature`) ; met tout en cache (un nœud est lu une fois).
    """

    def __init__(self, base, banc=None) -> None:
        from intellect.requetes import Executeur
        from mesures.banc_extracteur import Banc
        self.base = base
        self.banc = banc or Banc(base)
        self.executeur = Executeur(base, banc=self.banc)
        self.role_dans = base.vocabulary_id("dans")
        self.role_identite = base.vocabulary_id("identite")
        self.role_pere, self.role_mere = base.vocabulary_id("pere"), base.vocabulary_id("mere")
        self.tete_parent = base.id("parent")
        self.cache: dict = {}

    def _cache(self, cle, calcul):
        if cle not in self.cache:
            self.cache[cle] = calcul()
        return self.cache[cle]

    def nature(self, noeud: int) -> str | None:
        """La nature d'un nœud par les signaux FORTS de `Executeur.nature` seulement : une date, un pays de la table, la tête du nom, les
        tête du nom (« university of bergen » → organization, « queen » → person). Les deux derniers signaux de l'exécuteur sont laissés :
        l'ingestion écrit des naissances sur des lieux (« moscow », « denver » portent des dates de naissance) et des liens `identite` de
        ville à personne (« nice →identite→ edmond t. gréville ») ; avec eux, 225 lieux de naissance ou de mort justes du dev sortaient
        comme « personnes », 74 encore avec les liens `identite` seuls (mesuré le 2 novembre 2026)."""
        if self.est_date(noeud):
            return "date"
        return self._cache(("nature", noeud), lambda: self._nature_forte(noeud))

    def _nature_forte(self, noeud: int) -> str | None:
        from intellect.compose import pays_canonique
        from intellect.requetes import cle_de_mots, nature_d_une_tete, tete_du_nom
        b = self.base
        if b.is_compound(noeud):
            return None
        nom = b.name(noeud) or ""
        if pays_canonique(nom) is not None or pays_canonique(cle_de_mots(nom)) is not None:
            return "country"
        nom = re.sub(r"\s*\([^)]*\)\s*$", "", nom)       # « muhammad shah (sayyid dynasty) » : la parenthèse ne dit pas la tête
        premier = nom.split()[0] if nom.split() else ""
        if premier in TETES_DE_PERSONNE_EN_TETE:            # « king william iv united kingdom », « princess alice united kingdom »
            return "person"
        return nature_d_une_tete(tete_du_nom(nom), metiers=False)

    def est_date(self, noeud: int) -> bool:
        return self.executeur.date_iso(noeud) is not None

    def _iso(self, noeud: int) -> str | None:
        return self._cache(("iso", noeud), lambda: self.executeur.date_iso(noeud))

    def annee(self, noeud: int) -> int | None:
        iso = self._iso(noeud)
        if iso is None:
            return None
        signe = -1 if iso.startswith("-") else 1
        return signe * int(iso.lstrip("-").split("-")[0])

    def precision_date(self, noeud: int) -> int:
        """3 = jour, 2 = mois, 1 = année seule, 0 = pas une date."""
        iso = self._iso(noeud)
        return 0 if iso is None else len(iso.lstrip("-").split("-"))

    def genre(self, noeud: int) -> str | None:
        """« m », « f » ou None, lu dans la base : le rôle tenu dans les événements `parent` (`pere` → m, `mere` → f) et les têtes des liens
        `identite` (« actress », « queen » → f ; « king », « actor » → m) ; la majorité gagne, une égalité rend None.
        Exemple : `antiochus ix cyzicenus` (pere de cleopatra iv, identite → king) → « m »."""
        return self._cache(("genre", noeud), lambda: self._genre(noeud))

    def _genre(self, noeud: int) -> str | None:
        b = self.base
        if b.is_compound(noeud):
            return None
        votes = Counter()
        for ev in b.occurrences_all(noeud)[:400]:
            if b.head(ev) != self.tete_parent:
                continue
            for r, p in b.parts(ev):
                if p == noeud and r == self.role_pere:
                    votes["m"] += 1
                elif p == noeud and r == self.role_mere:
                    votes["f"] += 1
        if self.role_identite is not None:
            for cible, n in b.links(noeud, self.role_identite):
                if n <= 0 or b.is_compound(cible):
                    continue
                mots = set((b.name(cible) or "").split())
                if mots & MOTS_FEMININS:
                    votes["f"] += n
                if mots & MOTS_MASCULINS:
                    votes["m"] += n
        haut, bas = max(votes["m"], votes["f"]), min(votes["m"], votes["f"])
        if haut < 2 * bas + 1:
            return None      # égalité, ou deux contre un : l'ingestion se trompe parfois de rôle (`pere` pour `mere`)
        return "m" if votes["m"] > votes["f"] else "f"

    def pays(self, noeud: int) -> set[str]:
        """Les pays (noms canoniques) d'un lieu : lui-même s'il est un pays, puis en remontant les liens `dans` (deux étages, les englobants
        les plus comptés). Exemple : `vienna` → {« austria »} ; `chicago` → {« united states »} (par illinois) ; `paris` → {« france »}."""
        return self._cache(("pays", noeud), lambda: self._pays(noeud))

    def _pays(self, noeud: int) -> set[str]:
        from intellect.compose import NATION_VERS_ETAT, pays_canonique, pays_de_la_region
        b = self.base
        if b.is_compound(noeud):
            return set()

        def canon(nom: str) -> str | None:
            p = pays_canonique(nom) or pays_de_la_region(nom)
            return NATION_VERS_ETAT.get(p, p) if p else None
        trouves: set[str] = set()
        p = canon(b.name(noeud) or "")
        if p:
            trouves.add(p)
        if self.role_dans is None:
            return trouves
        frontiere = [noeud]
        for _ in range(2):
            suivante = []
            for n in frontiere:
                liens = sorted(((c, k) for c, k in b.links(n, self.role_dans) if k > 0 and not b.is_compound(c)), key=lambda x: -x[1])[:2]
                for c, _ in liens:
                    p = canon(b.name(c) or "")
                    if p:
                        trouves.add(p)
                    suivante.append(c)
            frontiere = suivante
        return trouves

    def valeurs(self, sujets: list[int], relation: str) -> list[tuple[int, int]]:
        """Les valeurs de la relation pour ces sujets (et leurs alias) : [(id, compte)], du plus compté au moins compté ; la lecture du banc
        (`faits_avec_evenement`)."""
        def calcul():
            from tuteurs.g5_texte_lecture_donnees import faits_avec_evenement
            etendus: set[int] = set()
            for s in sujets:
                nom = None if self.base.is_compound(s) else self.base.name(s)
                etendus |= self.banc.etendre([s], nom)
            comptes: Counter = Counter()
            for cible, _, s, _, compte in faits_avec_evenement(self.banc, etendus, relation):
                if cible not in etendus:
                    comptes[cible] += max(1, compte)
            return sorted(comptes.items(), key=lambda x: (-x[1], x[0]))
        return self._cache(("valeurs", tuple(sorted(sujets)), relation), calcul)

    def nom(self, noeud: int) -> str:
        b = self.base
        return (b.render(noeud) if b.is_compound(noeud) else b.name(noeud)) or str(noeud)

    def nom_de_document(self, noeud: int) -> str:
        return self.base.name(noeud) or ""

    def nie(self, evenement: int) -> bool:
        return bool(self.base.is_negated(evenement))

    def meme_chose(self, a: int, b: int) -> bool:
        """Deux nœuds sont-ils la même chose écrite autrement (alias, englobant `dans` exclu) ou deux graphies du même nom ?
        Exemple : « john stuart » et « john stuart lord mount stuart » → vrai ; deux dates de même année dont l'une sans jour → vrai."""
        if a == b:
            return True
        ya, yb = self.annee(a), self.annee(b)
        if ya is not None or yb is not None:
            if ya is None or yb is None or ya != yb:
                return False
            ia, ib = self._iso(a), self._iso(b)
            return ia.startswith(ib) or ib.startswith(ia)
        from mesures.banc_extracteur import meme_nom_a_peu_pres
        na, nb = self.base.name(a) or "", self.base.name(b) or ""
        if meme_nom_a_peu_pres(na, nb):
            return True
        return False


# ── les tuteurs de valeur ──

def _options(contexte: dict, score, source: str) -> list[Option]:
    """Applique `score(valeur) -> float | None` à chaque valeur du contexte (None : la valeur sort de la liste)."""
    sortie = []
    for v in contexte["valeurs"]:
        s = score(v)
        if s is not None:
            sortie.append(Option(v["id"], s + 1e-9 * (1e6 - v["id"] % 1000000), source))   # égalité : l'id le plus petit d'abord, déterministe
    return sortie


def tuteur_valeurs_par_compte(contexte: dict) -> list[Option]:
    """Le TÉMOIN des tuteurs de valeur : toutes les valeurs que la base a pour (sujet, relation), rangées par compte, sans rien d'autre.
    Exemple : père de Cleopatra IV → [antiochus ix cyzicenus (1)]."""
    return _options(contexte, lambda v: float(v["compte"]), "comptes")


BONUS_NATURE = 0.5   # à compte égal, une valeur de nature attendue passe devant une valeur de nature inconnue
MARQUE = 1e-4   # une valeur qui contredit un fait de la base reste dans la liste, rangée après toutes les autres (« marquée »)


def tuteur_types(contexte: dict) -> list[Option]:
    """Cas 16, la cohérence des types : l'objet de `director` est une personne, celui de `place of birth` un lieu, celui de `date of death`
    une date ; un père est un homme, une mère une femme.

    Exemple : (Alfred Hitchcock, country of citizenship) a pour valeurs `england` (3), `united kingdom` (1), `lady` (1) ; `lady` a pour nature
    « person » (tête de personne) alors que la relation attend un pays → `lady` sort ; reste [england, united kingdom].
    Ce qu'il fait : la nature de chaque valeur (`Lecteur.nature` : date, pays, lieu, personne, organisation, distinction, œuvre, ou inconnue) ;
    une nature connue hors de `natures_objet(relation)` sort de la liste ; pour father / mother, un genre connu contraire sort ; une nature
    inconnue reste ; à compte égal, la nature attendue passe devant l'inconnue.
    """
    lecteur: Lecteur = contexte["lecteur"]
    relation = contexte["relation"]
    attendues = natures_objet(relation)
    genre_attendu = GENRE_ATTENDU.get(relation)

    def score(v):
        nature = lecteur.nature(v["id"])
        if attendues is not None and nature is not None and nature not in attendues:
            return None
        if attendues is None and nature == "date":
            return None
        if genre_attendu is not None:
            g = lecteur.genre(v["id"])
            if g is not None and g != genre_attendu:
                return None
        return v["compte"] + (BONUS_NATURE if nature is not None else 0.0)
    return _options(contexte, score, "schéma")


ECART_PARENT_ENFANT = 12      # ans au moins entre la naissance d'un parent et celle de son enfant
VIE_MAX = 120                 # ans au plus entre naissance et mort
ECART_CREATEUR_OEUVRE = 10    # ans au moins entre la naissance d'un réalisateur (interprète, compositeur) et la sortie de l'œuvre


def _annee_lue(lecteur: Lecteur, sujets: list[int], relation: str) -> int | None:
    """L'année de la valeur la plus comptée de la relation, si elle est seule en tête ; sinon None (un fait douteux ne contredit rien)."""
    vals = [(i, n) for i, n in lecteur.valeurs(sujets, relation) if lecteur.annee(i) is not None]
    if not vals or (len(vals) > 1 and vals[1][1] == vals[0][1]):
        return None
    return lecteur.annee(vals[0][0])


def contradictions_de_date(lecteur: Lecteur, sujets: list[int], relation: str, annee: int) -> list[str]:
    """Les faits de la base que l'année `annee` de la relation contredit, en clair.

    Exemple : (Ernest I, date of death, 1416) avec une naissance lue en 1496 → ["mort 1416 avant la naissance 1496"].
    Ce qu'elle fait : naissance ≤ mort ≤ naissance + 120 ; un parent naît au moins 12 ans avant son enfant ; une œuvre sort au moins 10 ans
    après la naissance de son réalisateur, interprète, compositeur ou producteur.
    """
    sortie = []
    if relation == "date of death":
        n = _annee_lue(lecteur, sujets, "date of birth")
        if n is not None and annee < n:
            sortie.append(f"mort {annee} avant la naissance {n}")
        if n is not None and annee - n > VIE_MAX:
            sortie.append(f"mort {annee} plus de {VIE_MAX} ans après la naissance {n}")
    elif relation == "date of birth":
        m = _annee_lue(lecteur, sujets, "date of death")
        if m is not None and annee > m:
            sortie.append(f"naissance {annee} après la mort {m}")
        if m is not None and m - annee > VIE_MAX:
            sortie.append(f"naissance {annee} plus de {VIE_MAX} ans avant la mort {m}")
        for enfant, _ in lecteur.valeurs(sujets, "child")[:6]:
            e = _annee_lue(lecteur, [enfant], "date of birth")
            if e is not None and e < annee + ECART_PARENT_ENFANT:
                sortie.append(f"naissance {annee} : enfant né en {e}")
        for rel in ("father", "mother"):
            for parent, _ in lecteur.valeurs(sujets, rel)[:1]:
                p = _annee_lue(lecteur, [parent], "date of birth")
                if p is not None and annee < p + ECART_PARENT_ENFANT:
                    sortie.append(f"naissance {annee} : {rel} né en {p}")
    elif relation == "publication date":
        for rel in ("director", "performer", "composer", "producer"):
            for createur, _ in lecteur.valeurs(sujets, rel)[:1]:
                c = _annee_lue(lecteur, [createur], "date of birth")
                if c is not None and annee < c + ECART_CREATEUR_OEUVRE:
                    sortie.append(f"sortie {annee} : {rel} né en {c}")
    return sortie


def tuteur_dates(contexte: dict) -> list[Option]:
    """Cas 14, la cohérence des dates : une date qui contredit un autre fait daté de la base est marquée (rangée en dernier, gardée).

    Exemple : (She Wore a Yellow Ribbon, publication date) a 1949 (compte 1) ; son réalisateur John Ford est né en 1894 → rien à redire.
    Une mort lue en 1416 pour un homme né en 1496 → marquée.
    Ce qu'il fait : pour chaque valeur datée, `contradictions_de_date` ; une valeur contredite reçoit compte × 0,0001 ; les autres gardent leur
    compte. Le tuteur ne marque que s'il reste au moins une valeur non contredite : quand TOUTES les valeurs contredisent l'autre fait, c'est
    l'autre fait qu'il faut soupçonner (Fritz Lang, né le 5 décembre 1890, a pour « enfant » Gustaf Gründgens, né en 1899, dans la base :
    une lecture fausse de l'ingestion ; marquer la seule date de naissance, juste, faisait perdre 63 naissances justes sur la moitié mesure).
    Ces contradictions sans alternative sont rendues par `contradictions_sans_alternative`, pour être signalées. Une relation qui n'est pas
    une date : le témoin.
    """
    lecteur: Lecteur = contexte["lecteur"]
    relation, sujets = contexte["relation"], contexte["sujets"]
    if relation in ("father", "mother", "child"):
        return _dates_de_parente(contexte)
    if relation not in RELATIONS_DATES:
        return tuteur_valeurs_par_compte(contexte)
    contredites = {v["id"] for v in contexte["valeurs"]
                   if lecteur.annee(v["id"]) is None or contradictions_de_date(lecteur, sujets, relation, lecteur.annee(v["id"]))}
    if len(contredites) == len(contexte["valeurs"]):
        contredites = {v["id"] for v in contexte["valeurs"] if lecteur.annee(v["id"]) is None}
        if len(contredites) == len(contexte["valeurs"]):
            contredites = set()
    return _options(contexte, lambda v: v["compte"] * (MARQUE if v["id"] in contredites else 1.0), "état")


def _dates_de_parente(contexte: dict) -> list[Option]:
    """Le cas 14 appliqué au choix d'un parent ou d'un enfant : un père (une mère) né moins de 12 ans avant le sujet, ou une mère morte
    avant la naissance du sujet, est marqué ; un enfant né moins de 12 ans après le sujet aussi. Même règle que pour les dates : on ne
    marque que s'il reste une valeur non contredite.
    Exemple : père de S (né en 1450) : [A né en 1460 (2), B né en 1420 (1)] → A marqué, [B (1), A (0,0002)]."""
    lecteur: Lecteur = contexte["lecteur"]
    relation, sujets = contexte["relation"], contexte["sujets"]
    n_sujet = _annee_lue(lecteur, sujets, "date of birth")
    contredites, datees = set(), set()
    if n_sujet is not None:
        for v in contexte["valeurs"]:
            n_v = _annee_lue(lecteur, [v["id"]], "date of birth")
            if n_v is not None:
                datees.add(v["id"])
            if relation in ("father", "mother"):
                if n_v is not None and n_v > n_sujet - ECART_PARENT_ENFANT:
                    contredites.add(v["id"])
                m_v = _annee_lue(lecteur, [v["id"]], "date of death")
                if relation == "mother" and m_v is not None and m_v < n_sujet:
                    contredites.add(v["id"])
                if relation == "father" and m_v is not None and m_v < n_sujet - 1:
                    contredites.add(v["id"])
            elif n_v is not None and n_v < n_sujet + ECART_PARENT_ENFANT:
                contredites.add(v["id"])
    if not (datees - contredites):
        contredites = set()      # aucune autre valeur datée et cohérente : le désaccord peut venir de la date du sujet, on ne marque pas
    return _options(contexte, lambda v: v["compte"] * (MARQUE if v["id"] in contredites else 1.0), "état")


def contradictions_sans_alternative(contexte: dict) -> list[str]:
    """Les contradictions de la valeur la plus comptée quand aucune valeur de la relation n'y échappe : le tuteur ne les départage pas, il
    les signale (le fait contredit, ou l'autre, est faux). Exemple : Fritz Lang → ["naissance 1890 : enfant né en 1899"]."""
    lecteur: Lecteur = contexte["lecteur"]
    if contexte["relation"] not in RELATIONS_DATES or not contexte["valeurs"]:
        return []
    annees = [lecteur.annee(v["id"]) for v in contexte["valeurs"]]
    toutes = [contradictions_de_date(lecteur, contexte["sujets"], contexte["relation"], a) if a is not None else ["pas une date"]
              for a in annees]
    if all(toutes):
        return toutes[0]
    return []


def pays_du_contexte(lecteur: Lecteur, sujets: list[int], relation: str) -> Counter:
    """Les pays que les AUTRES faits du sujet désignent, pondérés par compte : sa nationalité, les pays de ses lieux de naissance, de mort,
    d'inhumation (sans la relation demandée). Exemple : pour le lieu de mort de quelqu'un né à Vienne et de nationalité autrichienne →
    {austria: 4}."""
    from intellect.compose import NATION_VERS_ETAT, pays_canonique
    c: Counter = Counter()
    for rel in ("country of citizenship",) + LIEUX:
        if rel == relation:
            continue
        for v, n in lecteur.valeurs(sujets, rel)[:3]:
            if rel == "country of citizenship":
                p = pays_canonique(lecteur.nom(v))
                ps = {NATION_VERS_ETAT.get(p, p)} if p else lecteur.pays(v)
            else:
                ps = lecteur.pays(v)
            for p in ps:
                c[p] += n
    return c


ACCORD_LIEU, DESACCORD_LIEU = 1.5, 1.0   # multiplicateurs du compte, réglés sur les questions de rang pair (grille 1–2 × 0,5–1 : +4 net)


def tuteur_lieux(contexte: dict) -> list[Option]:
    """Cas 15, la cohérence des lieux : un lieu (ou un pays) qui s'accorde avec les autres lieux et la nationalité du sujet passe devant.

    Exemple : (Ludwig X, place of death) a `paris` (1) et `vienna` (1) ; né à Linz, autrichien → pays du contexte {austria} ; vienna est
    dans austria → 1,5 ; paris dans france → 1 : vienna d'abord.
    Ce qu'il fait : `pays_du_contexte` ; pour chaque valeur, ses pays (`Lecteur.pays`, par les liens `dans`) ; compte × 1,5 si un pays commun,
    × 1 sinon (le désaccord n'est pas puni : × 0,5 perdait plus qu'il ne gagnait au réglage). Seulement pour les personnes (lieux,
    nationalité) : pour un film, « country of origin » se lit par les mêmes liens que la nationalité, le contexte serait la valeur elle-même.
    """
    lecteur: Lecteur = contexte["lecteur"]
    relation, sujets = contexte["relation"], contexte["sujets"]
    if relation not in LIEUX + ("country of citizenship",):
        return tuteur_valeurs_par_compte(contexte)
    ctx = pays_du_contexte(lecteur, sujets, relation)

    def score(v):
        if not ctx:
            return float(v["compte"])
        ps = lecteur.pays(v["id"])
        if not ps:
            return float(v["compte"])
        return v["compte"] * (ACCORD_LIEU if ps & set(ctx) else DESACCORD_LIEU)
    return _options(contexte, score, "état")


SEUIL_CONFLIT = 0.5   # deuxième groupe ≥ moitié du premier : conflit signalé


def groupes_de_valeurs(contexte: dict) -> list[dict]:
    """Les valeurs regroupées quand elles sont la même chose écrite autrement (`Lecteur.meme_chose`), le compte du groupe = la somme.
    Exemple : [john stuart (2), john stuart lord mount stuart (1), william douglas (2)] → [{ids: (john stuart, john stuart lord…), compte: 3},
    {ids: (william douglas,), compte: 2}]."""
    lecteur: Lecteur = contexte["lecteur"]
    groupes: list[dict] = []
    for v in contexte["valeurs"]:
        g = next((g for g in groupes if any(lecteur.meme_chose(v["id"], i) for i in g["ids"])), None)
        if g is None:
            groupes.append({"ids": [v["id"]], "compte": v["compte"]})
        else:
            g["ids"].append(v["id"])
            g["compte"] += v["compte"]
    for g in groupes:
        g["ids"] = tuple(g["ids"])
    return sorted(groupes, key=lambda g: (-g["compte"], g["ids"][0]))


def conflit(contexte: dict) -> bool:
    """Vrai si la relation n'a droit qu'à une valeur et que la base en a deux, la deuxième comptée au moins moitié autant que la première."""
    if contexte["relation"] not in FONCTIONNELLES:
        return False
    g = groupes_de_valeurs(contexte)
    return len(g) >= 2 and g[1]["compte"] >= SEUIL_CONFLIT * g[0]["compte"]


def tuteur_unicite(contexte: dict) -> list[Option]:
    """Cas 17, l'unicité : une relation à une seule valeur (père, mère, dates et lieux de naissance et de mort, inhumation) ; les graphies
    d'une même valeur sont regroupées et leurs comptes additionnés, puis rangées par compte ; `conflit` dit quand le départage est fragile.

    Exemple : père de James Douglas, 3rd Earl of Angus : `william douglas` (1), `william douglas 2nd earl of angus` (1), `george douglas` (1)
    → [(william douglas, william douglas 2nd earl of angus) 2, (george douglas) 1] ; conflit (1 ≥ 0,5 × 2).
    Ce qu'il fait : `groupes_de_valeurs` ; une option par groupe, sa valeur = le tuple des ids du groupe. Hors des relations fonctionnelles : le
    témoin (une option par valeur).
    """
    if contexte["relation"] not in FONCTIONNELLES:
        return tuteur_valeurs_par_compte(contexte)
    return [Option(g["ids"], g["compte"] - 1e-9 * k, "comptes") for k, g in enumerate(groupes_de_valeurs(contexte))]


INVERSES = {   # la relation demandée → les chemins de deux faits qui donnent la même chose (relation 1, relation 2)
    "father": (("mother", "spouse"), ("sibling", "father")),
    "mother": (("father", "spouse"), ("sibling", "mother")),
    "sibling": (("father", "child"), ("mother", "child")),
    "spouse": (("child", "father"), ("child", "mother")),
    "child": (("spouse", "child"),),
}
POIDS_INVERSE = 0.5


def valeurs_par_l_inverse(lecteur: Lecteur, sujets: list[int], relation: str) -> Counter:
    """Les valeurs que des chemins de deux faits donnent pour la relation : le mari de la mère est le père, l'enfant du père est un frère ou
    une sœur, l'autre parent d'un enfant est un conjoint. Exemple : sibling de S, S a pour père P, P a pour enfants S et T → {T: 1}.
    Ce qu'elle fait : pour chaque chemin de `INVERSES`, les 3 premières valeurs de la première relation, puis leurs valeurs de la seconde ;
    le sujet lui-même est retiré ; chaque chemin qui atteint une valeur lui ajoute 1."""
    sortie: Counter = Counter()
    exclus = set(sujets)
    for r1, r2 in INVERSES.get(relation, ()):
        for milieu, _ in lecteur.valeurs(sujets, r1)[:3]:
            if milieu in exclus:
                continue
            for v, _ in lecteur.valeurs([milieu], r2)[:6]:
                if v not in exclus and v != milieu:
                    sortie[v] += 1
    return sortie


def tuteur_inverses(contexte: dict) -> list[Option]:
    """Cas 18, les relations inverses : aux valeurs lues directement s'ajoutent celles que donnent deux faits (le mari de la mère, l'enfant du
    père) ; une valeur lue des deux façons passe devant.

    Exemple : sibling de Caterina Visconti (rien d'écrit directement) : père Bernabò Visconti, ses enfants lus [Caterina, Taddea, Marco] →
    options [taddea visconti (0,5), marco visconti (0,5)].
    Ce qu'il fait : score = compte direct + 0,5 × nombre de chemins de `valeurs_par_l_inverse` ; une valeur seulement inverse entre avec
    0,5 × chemins. Hors des relations de parenté : le témoin.
    """
    lecteur: Lecteur = contexte["lecteur"]
    relation, sujets = contexte["relation"], contexte["sujets"]
    if relation not in INVERSES:
        return tuteur_valeurs_par_compte(contexte)
    inverses = valeurs_par_l_inverse(lecteur, sujets, relation)
    directs = {v["id"] for v in contexte["valeurs"]}
    sortie = _options(contexte, lambda v: v["compte"] + POIDS_INVERSE * inverses.get(v["id"], 0), "état")
    for v, n in inverses.items():
        if v not in directs and not any(lecteur.meme_chose(v, d) for d in directs):
            sortie.append(Option(v, POIDS_INVERSE * n, "état"))
    return sortie


def tuteur_negation(contexte: dict) -> list[Option]:
    """Cas 23, la négation : un fait lu dans une phrase niée (« X was not born in Y » : l'événement porte `polarité: non`) ne compte pas
    pour la valeur ; une valeur qui n'a que des événements niés sort de la liste.

    Exemple : les valeurs de (S, director) = [A (2, dont 1 nié), B (1)] → [A (1), B (1)].
    Ce qu'il fait : retire du compte de chaque valeur les comptes de ses événements niés (`Lecteur.nie`) ; une valeur tombée à 0 sort.
    """
    lecteur: Lecteur = contexte["lecteur"]

    def score(v):
        nies = sum(e["compte"] for e in v.get("evenements", []) if lecteur.nie(e["id"]))
        reste = v["compte"] - nies
        return float(reste) if reste > 0 else None
    return _options(contexte, score, "état")


POIDS_SOURCE_PROPRE = 1.0   # réglé sur les questions de rang pair (0,5 / 1 / 2 / 100 : +16, +20, +20, +16 net)


def provenance_propre(contexte: dict, valeur: dict) -> bool | None:
    """Vrai si un événement de la valeur vient de l'article du sujet ; faux si ses événements viennent tous d'autres articles ; None si la
    valeur n'a que des liens de profil (sans provenance)."""
    lecteur: Lecteur = contexte["lecteur"]
    propres = {t.lower() for t in contexte.get("titres_propres", [])}
    docs = {lecteur.nom_de_document(p).lower() for e in valeur.get("evenements", []) for p in e.get("provenance", [])}
    if not docs:
        return None
    return bool(docs & propres)


def desaccord(contexte: dict) -> bool:
    """Vrai si deux valeurs distinctes viennent d'articles disjoints (« selon A … selon B »)."""
    lecteur: Lecteur = contexte["lecteur"]
    vus: list[set[str]] = []
    for v in contexte["valeurs"]:
        docs = {lecteur.nom_de_document(p) for e in v.get("evenements", []) for p in e.get("provenance", [])}
        if docs:
            vus.append(docs)
    return any(not (a & b) for i, a in enumerate(vus) for b in vus[i + 1:])


def tuteur_sources(contexte: dict) -> list[Option]:
    """Cas 24, les sources en désaccord : chaque valeur porte les articles d'où viennent ses événements (`provenance`) ; celle que dit
    l'article du sujet passe devant celles lues dans d'autres articles.

    Exemple : père de Cleopatra IV : `antiochus ix cyzicenus` vient de l'article « Antiochus X Eusebes » (pas celui de Cleopatra IV) ; s'il y
    avait une valeur venue de « Cleopatra IV of Egypt », elle passerait devant.
    Ce qu'il fait : score = compte + 1 si la valeur vient de l'article du sujet ; `desaccord` dit si deux valeurs viennent d'articles
    disjoints.
    """
    return _options(contexte, lambda v: v["compte"] + (POIDS_SOURCE_PROPRE if provenance_propre(contexte, v) else 0.0), "état")


def tuteur_coherence(contexte: dict) -> list[Option]:
    """Les tuteurs de cohérence combinés (types, négation, dates, lieux, source, inverses, unicité) : la liste qu'un lecteur recevrait.

    Exemple : une nationalité « lady » (type faux) sort, une mort avant la naissance est marquée, la valeur de l'article du sujet passe devant,
    le mari de la mère s'ajoute aux pères lus, deux graphies du même père s'additionnent.
    Ce qu'il fait : part des valeurs que le tuteur des types garde, retire les valeurs niées ; score = compte (+ 0,5 si nature attendue)
    × facteur des dates (1 ou 0,0001) × facteur des lieux (1 ou 1,5) + 1 si l'article du sujet la dit + 0,5 par chemin inverse ; ajoute les
    valeurs que seul l'inverse donne ; pour une relation fonctionnelle, regroupe les graphies (option = tuple d'ids, score = somme).
    """
    lecteur: Lecteur = contexte["lecteur"]
    relation = contexte["relation"]
    types = {o.valeur: o.score for o in tuteur_types(contexte)}
    nies = {o.valeur for o in tuteur_negation(contexte)}
    comptes = {v["id"]: max(v["compte"], 1e-9) for v in contexte["valeurs"]}
    dates = {o.valeur: round(o.score / comptes[o.valeur], 4) for o in tuteur_dates(contexte)}
    lieux = {o.valeur: round(o.score / comptes[o.valeur], 4) for o in tuteur_lieux(contexte)}
    inverses = valeurs_par_l_inverse(lecteur, contexte["sujets"], relation) if relation in INVERSES else Counter()
    scores: dict[int, float] = {}
    for v in contexte["valeurs"]:
        i = v["id"]
        if i not in types or i not in nies:
            continue
        s = types[i] * dates.get(i, 1.0) * lieux.get(i, 1.0)
        s += POIDS_SOURCE_PROPRE if provenance_propre(contexte, v) else 0.0
        s += POIDS_INVERSE * inverses.get(i, 0)
        scores[i] = s
    attendues = natures_objet(relation)
    for i, n in inverses.items():
        if i in comptes or any(lecteur.meme_chose(i, d) for d in comptes):
            continue
        nature = lecteur.nature(i)
        if attendues is not None and nature is not None and nature not in attendues:
            continue
        scores[i] = POIDS_INVERSE * n
    if relation not in FONCTIONNELLES:
        return [Option(i, s, "état") for i, s in scores.items()]
    groupes: list[list[int]] = []
    for i in sorted(scores, key=lambda x: -scores[x]):
        g = next((g for g in groupes if any(lecteur.meme_chose(i, j) for j in g)), None)
        if g is None:
            groupes.append([i])
        else:
            g.append(i)
    return [Option(tuple(g), sum(scores[i] for i in g), "état") for g in groupes]


NEGATIONS = ("not", "never", "n't", "no longer", "neither", "nor", "without")
PORTEE_NEGATION = 5   # mots au plus entre la négation et le mot de relation, sans virgule ni point-virgule entre les deux


def portee_de_negation(phrase: str, declencheur: str) -> bool:
    """La négation porte-t-elle sur le mot de relation ? Vrai si une négation le précède de 5 mots au plus dans la même proposition
    (aucune virgule, aucun point-virgule, aucun « but » / « and » entre les deux).
    Exemple : (« He was not born in Paris but in Lyon », born) → vrai ; (« Born in Paris, he never returned », born) → faux."""
    bas = phrase.lower().replace("n't", " n't")
    m = re.search(rf"\b{re.escape(declencheur.lower())}", bas)
    if m is None:
        return False
    avant = bas[:m.start()]
    coupe = max(avant.rfind(","), avant.rfind(";"), avant.rfind(" but "), avant.rfind(" and "), avant.rfind("("))
    proposition = avant[coupe + 1:]
    jetons = re.findall(r"[a-z']+", proposition)[-PORTEE_NEGATION:]
    texte = " " + " ".join(jetons) + " "
    return any(f" {n} " in texte for n in NEGATIONS)


def tuteur_polarite(contexte: dict) -> list[Option]:
    """Cas 23, la négation à la lecture : deux options pour la polarité d'un fait lu, « positif » ou « négatif ».

    Exemple : (« Despite starring in the film, Jackie Chan does not appear until 1 hour into the movie. », « starring ») → la négation porte
    sur « appear », pas sur « starring » → [positif 0,95, négatif 0,05] ; (« He was never married », married) → [négatif 0,9, positif 0,1].
    Ce qu'il fait : `portee_de_negation(phrase, mot de relation)`.
    """
    if portee_de_negation(contexte["phrase"], contexte["declencheur"]):
        return [Option("négatif", 0.9, "état"), Option("positif", 0.1, "état")]
    return [Option("positif", 0.95, "état"), Option("négatif", 0.05, "état")]


# ── les tuteurs de lecture ──

MOT = re.compile(r"[a-z]+")
VIDES = frozenset("""a an the of in on at to and or for by with from is was were are be been as that this which who whom whose what when
where why how did does do it its his her he she they their s""".split())


def mots(texte: str) -> list[str]:
    """Les mots en minuscules (lettres a-z seulement). Exemple : « Who directed Blind Shaft? » → [who, directed, blind, shaft]."""
    return MOT.findall(texte.lower())


def mots_de_question(question: str) -> list[str]:
    """Les mots d'une question sans les noms propres : un mot à majuscule qui n'est pas le premier est retiré (« Who is the director of film
    Blind Shaft? » → [who, is, the, director, of, film]) ; une question en casse de titre perd aussi ses mots de relation, d'où le repli :
    s'il reste moins de 3 mots, tous les mots."""
    jetons = re.findall(r"[A-Za-z]+", question)
    garde = [j.lower() for k, j in enumerate(jetons) if k == 0 or not j[0].isupper()]
    return garde if len(garde) >= 3 else [j.lower() for j in jetons]


@dataclass
class Bayes:
    """Un classeur de Bayes naïf : P(classe) × Π P(mot | classe), lissé (Laplace), appris par comptes.

    Exemple : `b.ajouter("director", ["directed", "film"])` ; `b.rang(["directed"])` → [("director", 0.97), …].
    """

    classes: Counter = field(default_factory=Counter)
    mots: dict = field(default_factory=dict)
    totaux: Counter = field(default_factory=Counter)
    vocabulaire: set = field(default_factory=set)

    def ajouter(self, classe: str, liste: list[str]) -> None:
        self.classes[classe] += 1
        c = self.mots.setdefault(classe, Counter())
        for m in set(liste):
            c[m] += 1
            self.totaux[classe] += 1
            self.vocabulaire.add(m)

    def rang(self, liste: list[str], permises=None) -> list[tuple[str, float]]:
        """Les classes permises avec leur probabilité a posteriori, de la plus probable à la moins probable."""
        n = sum(self.classes.values())
        v = len(self.vocabulaire) + 1
        logs = {}
        uniques = [m for m in set(liste) if m in self.vocabulaire]
        for c, k in self.classes.items():
            if permises is not None and c not in permises:
                continue
            lp = math.log(k / n)
            cm, tot = self.mots.get(c, Counter()), self.totaux[c]
            for m in uniques:
                lp += math.log((cm.get(m, 0) + 0.1) / (tot + 0.1 * v))
            logs[c] = lp
        if not logs:
            return []
        haut = max(logs.values())
        z = sum(math.exp(x - haut) for x in logs.values())
        return sorted(((c, math.exp(x - haut) / z) for c, x in logs.items()), key=lambda x: -x[1])

    def vers_json(self) -> dict:
        return {"classes": dict(self.classes), "mots": {c: dict(m) for c, m in self.mots.items()}}

    @classmethod
    def depuis_json(cls, d: dict) -> "Bayes":
        b = cls()
        b.classes = Counter(d["classes"])
        b.mots = {c: Counter(m) for c, m in d["mots"].items()}
        b.totaux = Counter({c: sum(m.values()) for c, m in b.mots.items()})
        b.vocabulaire = {m for c in b.mots.values() for m in c}
        return b


SEUIL_LISTE = 0.01   # une option sous 1 % de probabilité a posteriori sort de la liste (la liste reste fermée et courte)


def tuteur_relation_question(contexte: dict) -> list[Option]:
    """Cas 3, la relation demandée par une question : les mots de la question (sans les noms propres) → relations, par comptes appris sur les
    questions du train de 2Wiki.

    Exemple : « Who is the mother of the director of film Polish-Russian War? » → mots [who, is, the, mother, of, the, director, of, film] →
    [director 0,52, mother 0,47, …].
    Ce qu'il fait : `Bayes.rang` sur `mots_de_question` ; garde les relations au-dessus de 1 %.
    """
    bayes: Bayes = contexte["bayes"]
    return [Option(r, p, "comptes") for r, p in bayes.rang(mots_de_question(contexte["question"])) if p >= SEUIL_LISTE]


def relations_permises(nature_sujet: str | None, nature_objet: str | None, relations) -> list[str]:
    """Les relations du schéma compatibles avec les natures lues des deux entités (une nature inconnue est compatible avec tout).
    Exemple : (person, date) → [date of birth, date of death] ; (work, person) → [director, performer, composer, producer, …]."""
    sortie = []
    for r in relations:
        s, o = SUJET_ATTENDU.get(r), natures_objet(r)
        if nature_sujet is not None and s is not None and nature_sujet not in s:
            continue
        if nature_objet == "date" and (o is None or "date" not in o):
            continue
        if nature_objet is not None and nature_objet != "date" and o is not None and nature_objet not in o:
            continue
        if nature_objet is not None and nature_objet != "date" and o is not None and "date" in o:
            continue
        sortie.append(r)
    return sortie


def tuteur_relation_paire(contexte: dict) -> list[Option]:
    """Cas 2, la relation entre deux entités lues dans une phrase : restreinte aux relations du schéma entre leurs natures, puis départagée
    par les mots de la phrase (comptes appris sur les phrases du train de 2Wiki).

    Exemple : (« Maung Wunna » person, « Myanmar Motion Picture Academy Awards » award, « … Academy Awards-winning Burmese director … ») →
    permises [award received] → [award received 1,0].
    Ce qu'il fait : `Bayes.rang` sur `traits_de_paire` (les mots de la phrase hors des noms des deux entités, et la place de l'objet) ; une
    relation hors de `relations_permises(nature du sujet, nature de l'objet)` voit sa probabilité multipliée par 0,01 (le schéma est un a
    priori, pas un filtre : les natures lues dans la base sont parfois fausses ; filtre dur 85,4 % à 1, a priori 0,01 88,0 %, sur les
    questions de rang pair) ; renormalise ; garde ≥ 1 %.
    """
    bayes: Bayes = contexte["bayes"]
    permises = set(relations_permises(contexte.get("nature_sujet"), contexte.get("nature_objet"), list(bayes.classes)))
    liste = traits_de_paire(contexte["phrase"], contexte.get("sujet", ""), contexte.get("objet", ""))
    scores = [(r, p * (1.0 if r in permises else FACTEUR_HORS_SCHEMA)) for r, p in bayes.rang(liste)]
    z = sum(p for _, p in scores) or 1.0
    return [Option(r, p / z, "comptes") for r, p in scores if p / z >= SEUIL_LISTE]


FACTEUR_HORS_SCHEMA = 0.01


def position_de_l_objet(phrase: str, objet: str) -> tuple[int, int] | None:
    """Où la phrase écrit l'objet : (début, fin) en caractères, ou None. Une date : son année ; un nom : le nom entier, sinon son dernier mot.
    Exemple : (« born 12 June 1516 in Dessau », « 12 June 1516 ») → la place de « 1516 »."""
    bas = phrase.lower()
    m = re.fullmatch(r".*?(\d{3,4})\s*$", objet.strip())
    if m and re.search(r"\d", objet):
        t = re.search(rf"(?<!\d){m.group(1)}(?!\d)", bas)
        return (t.start(), t.end()) if t else None
    for forme in (objet.lower(), objet.lower().split(",")[0], (objet.lower().split() or [""])[-1]):
        if len(forme) >= 3:
            i = bas.find(forme)
            if i >= 0:
                return i, i + len(forme)
    return None


def traits_de_paire(phrase: str, sujet: str, objet: str) -> list[str]:
    """Ce que le classeur du cas 2 lit dans la phrase : ses mots (hors des noms des deux entités et des mots vides) et la place de l'objet.

    Exemple : (« Ernest I ( 20 October 1496 – 12 June 1516 ) was a German prince », Ernest I, « 12 June 1516 ») → [german, prince,
    <1:–>, <2:1496>, date:2/2] : le mot juste avant l'objet est « – », c'est la deuxième date de la phrase sur deux (la mort, pas la
    naissance) ; « son of Henry and Anne » pour la mère → <1:and>.
    """
    noms = set(mots(sujet)) | set(mots(objet))
    traits = [m for m in mots(phrase) if m not in noms and m not in VIDES]
    place = position_de_l_objet(phrase, objet)
    if place is None:
        return traits
    avant = re.findall(r"[a-z]+|\d+|[^\sa-z\d]", phrase[:place[0]].lower())
    avant = [a for a in avant if a not in ("the", "a", "an")]
    if re.fullmatch(r"\d+", phrase[place[0]:place[1]]):
        # le jour et le mois qui précèdent l'année font partie de la date : on regarde avant eux
        while avant and (re.fullmatch(r"\d{1,2}|,", avant[-1]) or avant[-1] in MOIS_RE.split("|")):
            avant.pop()
        annees = [x.start() for x in re.finditer(r"(?<!\d)\d{3,4}(?!\d)", phrase)]
        rang = sum(1 for a in annees if a < place[0]) + 1
        traits.append(f"date:{min(rang, 3)}/{min(len(annees), 3)}")
    for k, a in enumerate(reversed(avant[-2:]), start=1):
        traits.append(f"<{k}:{a}>")
    return traits


# ── cas 5 : le format d'une date ──

MOIS_RE = ("january|february|march|april|may|june|july|august|september|october|november|december")
ABR_RE = "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
FORMATS = ("J Mois AAAA", "Mois J, AAAA", "Mois AAAA", "AAAA", "AAAA-MM-JJ", "J Mois", "J Mois. AAAA", "Mois. J, AAAA")
PRECISION_FORMAT = {"J Mois AAAA": 3, "Mois J, AAAA": 3, "Mois AAAA": 2, "AAAA": 1, "AAAA-MM-JJ": 3, "J Mois": 3, "J Mois. AAAA": 3,
                    "Mois. J, AAAA": 3}


def format_de_date(phrase: str, annee: int | None = None) -> str | None:
    """Le format dans lequel la phrase écrit une date (celle de l'année `annee` si donnée, sinon la première date à jour).

    Exemple : « born 12 June 1516 » → « J Mois AAAA » ; « released on June 12, 1980 » → « Mois J, AAAA » ; « a 2003 film » (annee=2003) →
    « AAAA » ; « in March 1932 » → « Mois AAAA » ; « 1995-03-20 » → « AAAA-MM-JJ ».
    """
    bas = phrase.lower()
    a = rf"(?<!\d){annee}(?!\d)" if annee is not None else r"(?<!\d)\d{3,4}(?!\d)"
    motifs = [
        ("AAAA-MM-JJ", rf"{a}-\d{{2}}-\d{{2}}"),
        ("J Mois AAAA", rf"(?<!\d)\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:{MOIS_RE}),?\s+{a}"),
        ("Mois J, AAAA", rf"\b(?:{MOIS_RE})\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+{a}"),
        ("J Mois. AAAA", rf"(?<!\d)\d{{1,2}}\s+(?:{ABR_RE})\.?\s+{a}"),
        ("Mois. J, AAAA", rf"\b(?:{ABR_RE})\.?\s+\d{{1,2}},?\s+{a}"),
        ("Mois AAAA", rf"\b(?:{MOIS_RE}|{ABR_RE})\.?,?\s+{a}"),
    ]
    for nom, motif in motifs:
        if re.search(motif, bas):
            return nom
    if annee is not None and re.search(a, bas):
        return "AAAA"
    return None


def style_du_document(phrases: list[str], sauf: str | None = None) -> str | None:
    """Le format à jour le plus fréquent des AUTRES dates du paragraphe (« J Mois AAAA » ou « Mois J, AAAA »…), ou None s'il n'y en a pas.
    Exemple : un paragraphe qui écrit « ( 3 May 1931 – 12 June 1980 ) » plus haut → « J Mois AAAA »."""
    c: Counter = Counter()
    for p in phrases:
        if p == sauf:
            continue
        for m in re.finditer(r"(?<!\d)\d{3,4}(?!\d)", p):
            f = format_de_date(p[max(0, m.start() - 25): m.end() + 2], int(m.group()))
            if f is not None and PRECISION_FORMAT[f] == 3:
                c[f] += 1
    return c.most_common(1)[0][0] if c else None


def tuteur_format_date(contexte: dict) -> list[Option]:
    """Cas 5, le format d'une date : les formats attestés pour la relation, à la précision de la valeur, rangés par compte — d'abord parmi
    les documents du même style (le format des autres dates du paragraphe).

    Exemple : (date of birth, valeur au jour, style « Mois J, AAAA ») → [Mois J, AAAA 0,80 ; AAAA 0,12 ; J Mois AAAA 0,05 …].
    Ce qu'il fait : comptes (relation, style, format) appris sur les phrases du train ; repli (relation, format) quand le style est inconnu ;
    seuls les formats de précision ≤ celle de la valeur.
    """
    comptes: dict = contexte["comptes"]
    rel, style, precision = contexte["relation"], contexte.get("style"), contexte.get("precision", 3)
    table = comptes.get(f"{rel}|{style}") if style else None
    if not table or sum(table.values()) < 20:
        table = comptes.get(f"{rel}|") or {}
    total = sum(table.values()) or 1
    return [Option(f, n / total, "comptes") for f, n in table.items() if PRECISION_FORMAT.get(f, 3) <= precision]


# ── cas 4 : le référent d'un pronom ; cas 19 : le même nom dans un document ; cas 1 : la mention ──

PRONOMS = {"he": "m", "him": "m", "his": "m", "she": "f", "her": "f", "hers": "f"}
NOM_PROPRE = re.compile(r"(?:[A-Z][\w'’.-]+)(?:\s+(?:of|de|von|van|der|da|di|the|del|la|le)?\s*[A-Z][\w'’.-]+)*")


def mentions_de_personnes(phrases: list[str], resoudre) -> list[tuple[int, int, str, int]]:
    """Les noms propres des phrases, résolus en nœuds : [(rang de la phrase, position, texte, id)], dans l'ordre du texte.
    `resoudre(texte) -> id | None`. Exemple : [« Maung Wunna was a … director. »] → [(0, 0, « Maung Wunna », id de maung wunna)]."""
    sortie = []
    for k, p in enumerate(phrases):
        for m in NOM_PROPRE.finditer(p):
            t = m.group().strip(" .")
            if t.lower() in PRONOMS or t.lower() in VIDES:
                continue
            i = resoudre(t)
            if i is not None:
                sortie.append((k, m.start(), t, i))
    return sortie


def tuteur_pronom(contexte: dict) -> list[Option]:
    """Cas 4, le référent d'un pronom : « he » → les personnes déjà nommées dans le paragraphe, de genre masculin (genre lu dans la base) ;
    le sujet de l'article d'abord (`sujet_d_abord`, vrai par défaut), puis la plus récente. La règle du plan (« la plus récente d'abord »,
    `sujet_d_abord=False`) est mesurée à part : dans un article encyclopédique, un pronom en tête de phrase désigne surtout le sujet de
    l'article (voir le rapport du cas 4).

    Exemple : « Etan Boritzer (born 1950) is an American writer … His best selling … » → « His » : [etan boritzer (m)].
    Ce qu'il fait : candidats = le titre de l'article et les noms propres des phrases précédentes (`mentions_de_personnes`) de nature
    personne ou de genre connu ; un genre connu contraire au pronom sort ; score = rang de récence (le plus récent le plus haut) + 1 000 si le
    genre est connu et accordé (+ 10 000 au titre avec `sujet_d_abord`).
    """
    lecteur: Lecteur = contexte["lecteur"]
    genre = PRONOMS.get(contexte["pronom"].lower())
    candidats: dict[int, float] = {}
    ordre = [(-1, 0, contexte["titre_id"])] if contexte.get("titre_id") is not None else []
    ordre += [(k, pos, i) for k, pos, _, i in contexte["mentions"]]
    for rang, (k, pos, i) in enumerate(ordre):
        if contexte.get("filtre_genre", True):
            g = lecteur.genre(i)
            if g is not None and genre is not None and g != genre:
                continue
            if g is None and lecteur.nature(i) not in ("person", None):
                continue
            bonus = 1000.0 if (g is not None and g == genre) else 0.0
        else:
            bonus = 0.0
        if contexte.get("sujet_d_abord", True) and k == -1:
            bonus += 10000.0
        candidats[i] = max(candidats.get(i, -1e18), rang + bonus)
    return [Option(i, s, "état") for i, s in candidats.items()]


def tuteur_meme_nom(contexte: dict) -> list[Option]:
    """Cas 19, le même nom dans un document : un nom court (« Boritzer ») désigne d'abord une personne au nom long déjà nommée dans le
    même document (« Etan Boritzer ») — le sujet de l'article d'abord, puis les autres, la plus récente d'abord ; viennent ensuite les nœuds
    que le nom court désigne dans toute la base.

    Exemple : article « Etan Boritzer », phrase 3 « Boritzer gained national critical acclaim … » → [etan boritzer (2 000), boritzer (1)].
    Ce qu'il fait : antécédents = le titre et les noms propres des phrases précédentes dont les mots contiennent le nom court ; score 2 000
    pour le titre (`titre_d_abord`, vrai par défaut), 1 000 + récence pour les autres ; puis les nœuds de la résolution globale (`globaux`,
    dans leur ordre) à 1 / rang. Avec `titre_d_abord=False` (la récence seule), « Grand Duke Vladimir Alexandrovich of Russia » nommé à la
    phrase 2 passait devant le sujet de l'article « Grand Duke Kirill Vladimirovich of Russia » pour « Kirill ».
    """
    court = set(mots(contexte["mention"]))
    sortie: dict[int, float] = {}
    antecedents = [(-1, contexte["titre"], contexte.get("titre_id"))] + [(k, t, i) for k, _, t, i in contexte["mentions"]]
    for rang, (k, texte, i) in enumerate(antecedents):
        if i is None:
            continue
        m = set(mots(texte))
        if court and court <= m and len(m) > len(court):
            sortie[i] = max(sortie.get(i, 0), (2000.0 if k == -1 and contexte.get("titre_d_abord", True) else 1000.0) + rang)
    for rang, i in enumerate(contexte.get("globaux", [])):
        if i not in sortie:
            sortie[i] = 1.0 / (rang + 1)
    return [Option(i, s, "état") for i, s in sortie.items()]


def tuteur_mention(contexte: dict) -> list[Option]:
    """Cas 1, le nœud désigné par une mention : les nœuds que le nom désigne (résolution, articles homonymes), rangés par ce qu'ils
    partagent avec le paragraphe où la mention est lue.

    Exemple : « Julia » lu dans l'article de « Cornelia » (épouse de César) → candidats [julia (forme courte partagée), julia (daughter of
    caesar), julia (mother of mark antony), julia (wife of sulla)] ; « julia (daughter of caesar) » a pour voisin `caesar`, que le paragraphe
    de Cornelia nomme → elle d'abord ; la forme courte `julia` (le nœud où l'ingestion range les mentions des homonymes) passe après les
    articles.
    Ce qu'il fait : score = 10 × |voisins du candidat ∩ entités du paragraphe| + 5 si le candidat est un article (clé d'un titre) − 50 si
    c'est une forme courte partagée et qu'un article homonyme est candidat + log(1 + poids) / 100. Les voisins d'un nœud : ses liens de
    profil et les parties de ses événements ; les entités du paragraphe : celles du sujet du paragraphe et ses noms propres résolus.
    """
    voisins = contexte.get("voisins", {})
    entites = contexte.get("entites_paragraphe", set())
    articles = contexte.get("articles", set())
    partagees = contexte.get("formes_partagees", set())
    poids = contexte.get("poids", {})
    un_article = any(i in articles for i in contexte["candidats"])
    sortie = []
    for k, i in enumerate(contexte["candidats"]):
        s = 10.0 * len(voisins.get(i, set()) & entites) + 5.0 * (i in articles)
        s -= 50.0 * (i in partagees and un_article)
        sortie.append(Option(i, s + math.log1p(poids.get(i, 0)) / 100.0 - 1e-6 * k, "état"))
    return sortie


def tuteur_mention_temoin(contexte: dict) -> list[Option]:
    """Le témoin du cas 1 : les mêmes candidats dans l'ordre de la résolution, sans le paragraphe."""
    return [Option(i, -float(k), "comptes") for k, i in enumerate(contexte["candidats"])]
