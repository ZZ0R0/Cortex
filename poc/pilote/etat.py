"""L'état que takalaya présente au pilote, et les actions qu'il permet à chaque pas (PLAN-REFLEXION §7 points 1 et 2, §9).

À quoi ça sert : le modèle d'interaction actuel écrit ses requêtes en texte (`follow #317 director`) ; il peut écrire un id qu'il n'a jamais
lu, une relation qui n'existe pas, une requête mal formée (48 sur 53 950). Ici, le réseau ne fait que CHOISIR dans une liste que ce module
calcule depuis la base :

- **un nœud est un pointeur** : chaque valeur rendue par takalaya devient un élément de l'état (`Noeud`), avec ce que la base en dit — sa
  nature (entité, date, durée), son nom en jetons, l'action et la relation par lesquelles on y est arrivé, son rang et son compte dans le
  résultat, s'il est à égalité avec le premier, et les relations qu'il a réellement dans la base. Le réseau désigne un nœud par sa place
  (`slot`) dans l'état ; il ne recopie jamais de chiffres.
- **takalaya dit ce qui est permis** (`Etat.permis`) : `follow` seulement d'un nœud présent vers une relation dont `requetes.Executeur.suivre`
  rend au moins une valeur (calculé sur la base, `Disponibles`) ; `compare` de deux dates ou de deux durées ; `same` de deux entités ;
  `duration` de deux dates ; `resolve` d'un morceau de la question (un intervalle de ses jetons) ; `answer` dès qu'une action a été faite ;
  `refuse` toujours. Une action mal formée est impossible par construction : il n'existe aucun moyen de l'exprimer.

Exemple réel (dev de 2Wiki, base `2wiki-contextes.rkyv`) : la question « Who is the mother of the director of film Polish-Russian War
(Film)? » ; état initial : les jetons de la question, rien d'autre ; permis : resolve (un intervalle de la question), refuse. Après
`resolve` de « Polish-Russian War (Film) » : un nœud (slot 0, `#317 Polish-Russian War`, entité, rang 1, relations disponibles : director,
country of origin, publication date…) ; permis : follow (slot 0, l'une de ces relations), answer, refuse, resolve. `follow (slot 0,
director)` → un nœud (slot 1, `#57 Xawery Żuławski`, compte 3, relations : mother, father, date of birth…) ; `follow (slot 1, mother)` →
slot 2, `Małgorzata Braunek` ; `answer` → la phrase.

L'exécution passe par `requetes.Executeur` (les mêmes requêtes que le modèle actuel, rendues en texte depuis l'action pointée :
`follow #317 director`) : les valeurs, les comptes, les graphies et le regroupement sont exactement ceux des trajectoires de référence.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.requetes import RELATIONS, RELATIONS_TAKALAYA, Session  # noqa: E402

SORTES = ("resolve", "follow", "compare", "same", "duration", "answer", "refuse")
S_RESOLVE, S_FOLLOW, S_COMPARE, S_SAME, S_DURATION, S_ANSWER, S_REFUSE = range(len(SORTES))
A_DEUX_NOEUDS = (S_COMPARE, S_SAME, S_DURATION)
PAS_MAX = 12                 # le budget d'actions exécutées (PLAN-REFLEXION §4.4) ; au-delà, seuls answer et refuse
SLOTS_MAX = 64               # les nœuds présentés au plus (12 actions × 5 valeurs au plus)
ETENDUE_MAX = 48             # un `resolve` désigne au plus 48 jetons consécutifs de la question (les plus longs titres du dev en font 30)
NOM_MAX = 16                 # jetons d'un nom présentés au réseau

# la nature d'un nœud (lue dans la base : une quantité `date{valeur}` est une date ; une durée est calculée par `duration`)
N_ENTITE, N_DATE, N_DUREE = 1, 2, 3
# la décision rendue par une action, présentée dans l'élément d'historique
DECISIONS = ("", "<", ">", "=", "yes", "no", "vide", "erreur")
# le genre d'une valeur en monde B des égalités (`requetes.Executeur.nature`, affichée par `follow` après le compte : « #42499 Julian
# Richards (1) person ») : 0 = rien de lisible (et toujours 0 en monde A, où l'exécuteur ne la donne pas)
GENRES_DE_VALEUR = ("", "person", "country", "place", "organization", "award", "work")


def tranche_de_compte(compte: int | None) -> int:
    """Le compte d'une valeur en 8 tranches : 0 sans compte, 1 à 4 tels quels, 5 pour 5–9, 6 pour 10–49, 7 au-delà."""
    if compte is None:
        return 0
    if compte <= 4:
        return max(1, compte)
    return 5 if compte < 10 else 6 if compte < 50 else 7


def descriptif_de_relation(relation: str) -> str:
    """Le texte qui présente une relation au réseau : son nom et les rôles de takalaya qui la portent (la table du banc). Exemple :
    « date of birth » → « date of birth : naissance bear moment » ; « director » → « director : direct agent ». Le réseau voit ce texte
    en jetons, jamais un numéro de relation : une relation nouvelle est un élément de plus, pas un paramètre de plus."""
    table = RELATIONS_TAKALAYA[relation]
    morceaux = list(table["liens"])
    for tete, _, roles_objet in table["evenements"][:3]:
        morceaux.append(tete)
        morceaux += sorted(roles_objet)[:2]
    return f"{relation} : " + " ".join(dict.fromkeys(morceaux))


class Disponibles:
    """Les relations qu'un nœud a réellement dans la base : celles pour lesquelles `Executeur.suivre` rend au moins une valeur. C'est
    takalaya qui le dit (les mêmes règles que l'exécution : graphies `alias` / `dans`, repli `precise` / `generalise`, rôles stricts),
    pas une table. Exemple : pour « xawery żuławski » → (date of birth, place of birth, father, mother, occupation, …)."""

    def __init__(self, ex, relations: tuple[str, ...] = RELATIONS) -> None:
        self.ex = ex
        self.relations = relations
        self.cache: dict[int, tuple[int, ...]] = {}
        banc = ex.banc
        # les rôles de profil lus par au moins une relation, et pour chaque tête d'événement les relations qui la lisent
        self.liens: dict[int, list[tuple[int, bool]]] = {}           # id de rôle → [(relation, rôle strict ?)]
        self.tetes: dict[int, list[tuple[int, set, set, bool, set | None]]] = {}
        for k, r in enumerate(relations):
            table = RELATIONS_TAKALAYA[r]
            stricts = table.get("stricts")
            for role in table["liens"]:
                rid = banc.role_id.get(role)
                if rid is not None:
                    self.liens.setdefault(rid, []).append((k, stricts is None or role in stricts))
            tetes_strictes = {banc.tete(t) for t in table.get("tetes_strictes", ())} if "tetes_strictes" in table else None
            for t, rs, ro in table["evenements"]:
                h = banc.tete(t)
                if h is not None:
                    self.tetes.setdefault(h, []).append((k, rs, ro, tetes_strictes is None or h in tetes_strictes, stricts))

    def __call__(self, noeud: int | None) -> tuple[int, ...]:
        if noeud is None:
            return ()
        if noeud not in self.cache:
            self.cache[noeud] = self.calculer(noeud)
        return self.cache[noeud]

    def par_suivre(self, noeud: int) -> tuple[int, ...]:
        """La définition : les relations dont `Executeur.suivre` rend au moins une valeur (28 appels ; ~80 ms par nœud sur 2wiki-tout).
        `calculer` rend la même chose en un seul passage (vérifié par `tests/test_pilote_etat.py`)."""
        if self.ex.base.is_compound(noeud) or self.ex.date_iso(noeud) is not None:
            return ()
        return tuple(k for k, r in enumerate(self.relations) if self.ex.suivre(noeud, r))

    def _faits(self, sujets: set[int], voulues: set[int]) -> tuple[set[int], set[int], set[int]]:
        """Un seul passage sur les liens et les occurrences des sujets, pour toutes les relations `voulues` à la fois (les règles de
        `Banc.faits_du_role`). Rend (relations avec au moins un fait, avec un fait strict hors des sujets, avec un fait non strict hors
        des sujets)."""
        b, banc = self.ex.base, self.ex.banc
        brut, stricts, autres = set(), set(), set()
        for s in sujets:
            if b.is_compound(s):
                continue
            for rid, rels in self.liens.items():
                rels = [x for x in rels if x[0] in voulues]
                if not rels:
                    continue
                for cible, n in b.links(s, rid):
                    if n <= 0:
                        continue
                    for k, strict in rels:
                        brut.add(k)
                        if cible not in sujets:
                            (stricts if strict else autres).add(k)
            for ev in b.occurrences_all(s)[: banc.OCCURRENCES_MAX]:
                regles = self.tetes.get(b.head(ev))
                if regles is None or (b.compound_count(ev) or 0) <= 0:
                    continue
                parties = None
                for k, rs, ro, tete_stricte, stricts_rel in regles:
                    if k not in voulues:
                        continue
                    if parties is None:
                        parties = [(banc.roles.get(r, ""), p) for r, p in b.parts(ev)]
                    if not any(p == s and r in rs for r, p in parties):
                        continue
                    for r, p in parties:
                        if p != s and r in ro:
                            brut.add(k)
                            if p not in sujets:
                                strict = tete_stricte and (stricts_rel is None or r in stricts_rel)
                                (stricts if strict else autres).add(k)
        return brut, stricts, autres

    def calculer(self, noeud: int) -> tuple[int, ...]:
        """Les relations disponibles d'un nœud, en un passage (les règles de `Executeur.suivre`, sans en exécuter aucune) : le nœud étendu
        à ses graphies ; un fait strict, ou un fait non strict pour une relation qui accepte le repli (pas father / mother) ; et, pour
        une relation sans aucun fait, les noms plus longs ou plus courts (`precise` / `generalise`), comme `suivre`."""
        from intellect.requetes import SANS_REPLI
        ex, b = self.ex, self.ex.base
        if b.is_compound(noeud) or ex.date_iso(noeud) is not None:
            return ()
        nom = b.name(noeud)
        tout = set(range(len(self.relations)))
        sujets = ex.banc.etendre([noeud], nom)
        brut, stricts, autres = self._faits(sujets, tout)
        sortie = {k for k in tout if k in stricts or (self.relations[k] not in SANS_REPLI and k in autres)}
        sans_fait = tout - brut
        if sans_fait and nom is not None:
            voisins = set()
            for role in (ex.role_precise, ex.role_generalise):
                if role is not None:
                    voisins |= {c for c, n in b.links(noeud, role) if n > 0}
            if voisins:
                sujets2 = ex.banc.etendre(sorted(voisins))
                _, stricts2, autres2 = self._faits(sujets2, sans_fait)
                sortie |= {k for k in sans_fait if k in stricts2 or (self.relations[k] not in SANS_REPLI and k in autres2)}
        return tuple(sorted(sortie))

    def oublier(self) -> None:
        self.cache.clear()


@dataclass
class Noeud:
    """Un nœud présenté au réseau (voir le docstring du module). `valeur` est la `requetes.Valeur` rendue par l'exécuteur."""
    slot: int
    valeur: object
    nature: int
    origine: int                 # la sorte de l'action qui l'a rendu
    relation: int                # la relation suivie (indice dans `relations`), -1 sinon
    rang: int                    # 0 = le premier du résultat
    compte: int | None
    egalite: bool                # son compte est celui d'un autre en tête du résultat (deux valeurs à égalité)
    parent: int                  # le slot du nœud d'où vient l'action, -1 sinon
    ne: int                      # le pas où il est apparu (1 + l'indice de l'action)
    disponibles: tuple[int, ...]
    nom: list[int]               # les jetons de son texte affiché
    genre: int = 0               # la nature de la valeur en monde B (`GENRES_DE_VALEUR`), 0 sinon

    @property
    def repere(self) -> str:
        return self.valeur.repere

    @property
    def texte(self) -> str:
        return self.valeur.texte


@dataclass
class Historique:
    """Une action exécutée, présentée au réseau : sa sorte, la relation suivie, les slots de ses arguments, la décision rendue (« < »,
    « yes », « vide » quand le résultat n'a aucune valeur, « erreur »), le nombre de valeurs."""
    sorte: int
    relation: int
    a: int
    b: int
    decision: int
    valeurs: int
    ne: int
    etendue: tuple[int, int] | None = None


@dataclass
class Action:
    """Une action pointée : la sorte, puis selon la sorte un ou deux slots de nœud, une relation, ou un intervalle de la question
    (indices de jetons, bornes comprises)."""
    sorte: int
    a: int = -1
    b: int = -1
    relation: int = -1
    etendue: tuple[int, int] | None = None


@dataclass
class Permis:
    """Ce que takalaya permet à un pas : les sortes, et pour chaque sorte les arguments possibles."""
    sortes: list[bool]
    noeuds_follow: list[int] = field(default_factory=list)
    relations: dict[int, list[int]] = field(default_factory=dict)       # slot → relations encore permises
    premiers: dict[int, list[int]] = field(default_factory=dict)        # sorte à deux nœuds → slots permis en premier
    seconds: dict[tuple[int, int], list[int]] = field(default_factory=dict)   # (sorte, slot a) → slots permis en second

    def contient(self, action: Action) -> bool:
        if not self.sortes[action.sorte]:
            return False
        if action.sorte == S_FOLLOW:
            return action.a in self.relations and action.relation in self.relations[action.a]
        if action.sorte in A_DEUX_NOEUDS:
            return action.b in self.seconds.get((action.sorte, action.a), [])
        return True


class Etat:
    """L'état d'une réponse en cours : la question en jetons, les nœuds lus, l'historique des actions, la session de l'exécuteur.

    Exemple : `e = Etat("Who directed Blind Shaft?", ex, tok, dispo)` ; `e.jouer(Action(S_RESOLVE, etendue=(2, 3)))` (les jetons « Blind
    Shaft ») ; `e.permis().relations[0]` → les relations du film dans la base ; `e.jouer(Action(S_FOLLOW, a=0, relation=k))`."""

    def __init__(self, question: str, ex, tok, dispo: Disponibles, relations: tuple[str, ...] = RELATIONS) -> None:
        self.question = question
        self.ex = ex
        self.tok = tok
        self.dispo = dispo
        self.relations = relations
        self.index_relation = {r: k for k, r in enumerate(relations)}
        enc = tok.encode(question)
        self.jetons: list[int] = list(enc.ids)
        self.session = Session()
        self.noeuds: list[Noeud] = []
        self.historique: list[Historique] = []
        self.resultats = []                    # les `requetes.Resultat`, dans l'ordre (pour les faits lus du juge)
        self.requetes: list[tuple[str, str]] = []
        self.faites: set = set()               # (sorte, repère a, repère b ou relation) déjà exécutées
        self.fin: int | None = None            # S_ANSWER ou S_REFUSE

    # ── ce qui est permis ──
    def texte_d_etendue(self, debut: int, fin: int) -> str:
        """Le texte de la question que désigne un intervalle de jetons : « Polish-Russian War (Film) »."""
        return self.tok.decode(self.jetons[debut:fin + 1]).strip()

    def permis(self) -> Permis:
        n = len(self.historique)
        budget = n < PAS_MAX and len(self.noeuds) < SLOTS_MAX
        sortes = [False] * len(SORTES)
        p = Permis(sortes)
        sortes[S_REFUSE] = True
        sortes[S_ANSWER] = n > 0
        if not budget:
            return p
        sortes[S_RESOLVE] = bool(self.jetons)
        for x in self.noeuds:
            if x.nature != N_ENTITE:
                continue
            rels = [k for k in x.disponibles if (S_FOLLOW, x.repere, k) not in self.faites]
            if rels:
                p.relations[x.slot] = rels
        p.noeuds_follow = sorted(p.relations)
        sortes[S_FOLLOW] = bool(p.relations)
        for sorte in A_DEUX_NOEUDS:
            premiers = []
            for x in self.noeuds:
                # deux slots distincts (deux chaînes peuvent finir sur le même nœud : `same #290 #290` → yes)
                seconds = [y.slot for y in self.noeuds if y.slot != x.slot and self.compatibles(sorte, x, y)
                           and (sorte, x.repere, y.repere) not in self.faites]
                if seconds:
                    premiers.append(x.slot)
                    p.seconds[(sorte, x.slot)] = seconds
            p.premiers[sorte] = premiers
            sortes[sorte] = bool(premiers)
        return p

    @staticmethod
    def compatibles(sorte: int, x: Noeud, y: Noeud) -> bool:
        """Deux nœuds acceptés par une action à deux nœuds : compare — deux dates ou deux durées ; same — deux entités ; duration — deux
        dates (l'exécuteur rendrait une erreur sinon)."""
        if sorte == S_COMPARE:
            return (x.nature == y.nature == N_DATE) or (x.nature == y.nature == N_DUREE)
        if sorte == S_SAME:
            return x.nature == y.nature == N_ENTITE
        return x.nature == y.nature == N_DATE

    # ── l'exécution ──
    def requete(self, action: Action) -> str:
        """La requête en texte d'une action pointée, celle que `requetes.Executeur` exécute (et que le juge relit)."""
        s = action.sorte
        if s == S_RESOLVE:
            return f"resolve {self.texte_d_etendue(*action.etendue)}"
        if s == S_FOLLOW:
            return f"follow {self.noeuds[action.a].repere} {self.relations[action.relation]}"
        return f"{SORTES[s]} {self.noeuds[action.a].repere} {self.noeuds[action.b].repere}"

    def jouer(self, action: Action):
        """Exécute une action pointée (supposée permise) : la requête sur la base, l'élément d'historique, les nœuds rendus. Rend le
        `requetes.Resultat` ; answer / refuse ferment l'état."""
        if action.sorte in (S_ANSWER, S_REFUSE):
            self.fin = action.sorte
            return None
        q = self.requete(action)
        r = self.ex.executer(q, self.session)
        self.requetes.append((q, r.texte))
        self.resultats.append(r)
        ne = len(self.historique) + 1
        s = action.sorte
        if s == S_FOLLOW:
            self.faites.add((S_FOLLOW, self.noeuds[action.a].repere, action.relation))
        elif s in A_DEUX_NOEUDS:
            ra, rb = self.noeuds[action.a].repere, self.noeuds[action.b].repere
            self.faites.add((s, ra, rb))
            if s in (S_COMPARE, S_SAME):
                self.faites.add((s, rb, ra))
        decision = DECISIONS.index(r.decision) if r.decision in DECISIONS else 0
        if r.erreur:
            decision = DECISIONS.index("erreur")
        elif s in (S_RESOLVE, S_FOLLOW, S_DURATION) and not r.valeurs:
            decision = DECISIONS.index("vide")
        self.historique.append(Historique(s, action.relation, action.a, action.b, decision,
                                          len(r.valeurs) if s in (S_RESOLVE, S_FOLLOW, S_DURATION) else 0, ne, action.etendue))
        if s in (S_RESOLVE, S_FOLLOW, S_DURATION) and not r.erreur:
            valeurs = r.valeurs
            tete = valeurs[0].compte if valeurs else None
            for k, v in enumerate(valeurs):
                if len(self.noeuds) >= SLOTS_MAX:
                    break
                nature = N_DUREE if v.annees is not None else N_DATE if v.iso is not None else N_ENTITE
                egal = v.compte is not None and len(valeurs) > 1 and \
                    sum(1 for w in valeurs if w.compte == tete) > 1 and v.compte == tete
                self.noeuds.append(Noeud(
                    slot=len(self.noeuds), valeur=v, nature=nature, origine=s, relation=action.relation if s == S_FOLLOW else -1,
                    rang=k, compte=v.compte, egalite=egal, parent=action.a if s in (S_FOLLOW, S_DURATION) else -1, ne=ne,
                    disponibles=self.dispo(v.noeud) if nature == N_ENTITE else (), nom=self.tok.encode(v.texte).ids[:NOM_MAX],
                    genre=GENRES_DE_VALEUR.index(v.nature) if getattr(v, "nature", None) in GENRES_DE_VALEUR else 0))
        return r

    # ── ce que le réseau lit ──
    def blocs(self) -> list[tuple[tuple, list[tuple]]]:
        """L'historique en blocs, un par action exécutée : (élément d'historique, [nœuds rendus]), chacun en tuple d'entiers (le format
        des démonstrations, `modele.Encodeur`). Un nœud : (nature, origine, relation, rang, tranche de compte, égalité, slot parent,
        relations disponibles, jetons du nom, genre de la valeur en monde B)."""
        sortie = []
        par_pas: dict[int, list[Noeud]] = {}
        for x in self.noeuds:
            par_pas.setdefault(x.ne, []).append(x)
        for h in self.historique:
            noeuds = [(x.nature, x.origine, x.relation, x.rang, tranche_de_compte(x.compte), int(x.egalite), x.parent,
                       tuple(x.disponibles), list(x.nom), x.genre) for x in par_pas.get(h.ne, [])]
            sortie.append(((h.sorte, h.relation, h.a, h.b, h.decision, h.valeurs), noeuds))
        return sortie

    @property
    def pas(self) -> int:
        return len(self.historique)
