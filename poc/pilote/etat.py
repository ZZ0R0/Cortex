"""L'état que takalaya présente au pilote, et les actions qu'il permet à chaque pas (PLAN-REFLEXION §7 points 1 et 2, §9, §14).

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

**Le plan 2 dans le pilote (PLAN-REFLEXION §14)** — trois choses de plus, chacune un élément pointable, jamais un nom recopié :

1. **La conversation** (`intellect/conversation.py`) : quand la session porte une conversation rangée dans takalaya, chaque fait des tours
   précédents (`affirmation`, `résultat`, `calcul`), relu dans les calques des tours au début du tour, est un élément de l'état (`Fait`,
   avec son tour, son exécuteur, sa clé et sa valeur en jetons). `recall` est le choix d'UN de ces faits (pas de mots à écrire) : ses
   nœuds deviennent des slots — la valeur d'une affirmation (un texte, « Paule »), le tour où il a été dit (« 17 »), le sujet et la valeur
   d'un résultat (deux nœuds de 2Wiki, suivables). `note` est le choix de deux intervalles de la question (la clé, la valeur). Exemple
   réel (dev, conversation n° 1000005) : au tour 20, « What is my brother called? » ; les faits présentés contiennent `@1 [tour 1 · user]
   my brother = Baptiste` et `@35 [tour 17 · user] my brother = Hortense` ; le pilote pointe le second ; la phrase recopie ses deux slots :
   « Your brother is called [Hortense] (you told me at turn [17]). ».
2. **Les lectures génériques** (`requetes.Lecteur`, toute base à calques : le code de `poc/` et le calque `résultats pytest`) : les sorties
   d'un nœud sont celles que takalaya rend (`exits`, rangs regroupés par `general_role` : `corps#1`, `corps#2` → `corps`), chacune un
   élément, comme les relations de 2Wiki ; `callers`, `readers`, `facts`, `members`, `parts`, `path` sont des sortes d'action à arguments
   pointés ; `resolve` et les trois premières prennent une **portée** pointée : rien, un slot qui est un calque, ou un calque présenté
   d'avance (les racines `root_calques` et les dossiers sous elles, « résultats pytest », « poc/tests »). Chaque nœud porte son chemin de
   calque (en jetons) et sa racine (un trait) : sa provenance.
3. **`resolve` d'un nom de code** : un intervalle de la question (« poc/ingestion/identite.py », « TITRES_CIVILS »), comme pour 2Wiki, plus
   la portée — ou un slot de texte (la valeur d'une affirmation relue : « Who directed my favourite film? » → `resolve The Fj Holden`).

Sans conversation et sur la prose de 2Wiki, l'état, le masque et les blocs sont exactement ceux d'avant (un modèle d'avant le plan 2 rend les
mêmes sorties : `tests/test_pilote_calques.py`).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.requetes import RELATIONS, RELATIONS_TAKALAYA, ROLES_SANS_SORTIE, Session, Valeur  # noqa: E402

SORTES = ("resolve", "follow", "compare", "same", "duration", "answer", "refuse",
          "recall", "note", "callers", "readers", "facts", "members", "parts", "path")
(S_RESOLVE, S_FOLLOW, S_COMPARE, S_SAME, S_DURATION, S_ANSWER, S_REFUSE, S_RECALL, S_NOTE, S_CALLERS, S_READERS, S_FACTS, S_MEMBERS,
 S_PARTS, S_PATH) = range(len(SORTES))
SORTES_D_AVANT = 7           # les sortes d'un modèle d'avant le plan 2 (resolve … refuse) : il se charge sans rien changer à ses sorties
A_DEUX_NOEUDS = (S_COMPARE, S_SAME, S_DURATION)
A_UN_NOEUD = (S_CALLERS, S_READERS, S_FACTS, S_MEMBERS, S_PARTS, S_PATH)     # un slot, puis (pour les trois premières) une portée
AVEC_PORTEE = (S_CALLERS, S_READERS, S_FACTS)
PAS_MAX = 12                 # le budget d'actions exécutées (PLAN-REFLEXION §4.4) ; au-delà, seuls answer et refuse
SLOTS_MAX = 64               # les nœuds présentés au plus (12 actions × 5 valeurs au plus)
ETENDUE_MAX = 64             # un `resolve` désigne au plus 64 jetons consécutifs de la question (les plus longs titres du dev en font 30, le plus
                             # long nom de la base de code 44 ; relevé de 48 le 28 octobre, §16 : aucun coût mesuré)
NOM_MAX = 16                 # jetons d'un nom présentés au réseau
FAITS_MAX = 96               # les faits de la conversation présentés au plus (les plus récents ; 44 en moyenne au tour 20, 62 au plus)
CALQUES_MAX = 32             # les calques présentés d'avance comme portées (racines et dossiers)
SORTIES_GENERIQUES_MAX = 16  # les sorties génériques d'un nœud présentées au plus (les plus comptées)
TOUR_MAX = 22                # l'écart de tour d'un fait, en trait (au-delà : 22)

# la nature d'un nœud (lue dans la base : une quantité `date{valeur}` est une date ; une durée est calculée par `duration`) ; plan 2 : un
# texte dit par l'utilisateur (la valeur d'une affirmation), le tour d'un fait relu, un fait d'un calque (le verdict d'un test), un nombre
# (le « (+3) » d'une liste coupée)
N_ENTITE, N_DATE, N_DUREE, N_TEXTE, N_TOUR, N_FAIT, N_NOMBRE = 1, 2, 3, 4, 5, 6, 7
# la décision rendue par une action, présentée dans l'élément d'historique
DECISIONS = ("", "<", ">", "=", "yes", "no", "vide", "erreur")
# le genre d'une valeur en monde B des égalités (`requetes.Executeur.nature`, affichée par `follow` après le compte : « #42499 Julian
# Richards (1) person ») : 0 = rien de lisible (et toujours 0 en monde A, où l'exécuteur ne la donne pas)
GENRES_DE_VALEUR = ("", "person", "country", "place", "organization", "award", "work")
# la portée d'une action : SANS (aucune), un slot (k ≥ 0), ou le calque présenté j (CALQUE_0 + j)
SANS, CALQUE_0 = -2, 1000
# la racine d'un nœud (trait « racine ») : 0 = la prose de 2Wiki (pas de calque), 1 + rang de sa racine parmi `root_calques`, ou la
# conversation (un nœud venu d'un fait relu)
R_CONVERSATION = 7
# l'exécuteur d'un fait de la conversation → la sorte qui l'a écrit (trait « origine » de l'élément du fait)
ORIGINE_DE_L_EXECUTEUR = {"user": S_NOTE, "follow": S_FOLLOW, "compare": S_COMPARE, "same": S_SAME, "duration": S_DURATION}
# la règle de rendu d'un fait d'un calque (PLAN-REFLEXION §14.3) : la partie qu'une phrase en dit, et sa forme anglaise — le verdict d'un
# test, « réussi » → « passed » (comme le possessif, c'est takalaya qui donne la valeur et une règle qui l'écrit)
PARTIE_DITE = {"résultat_de_test": "verdict"}
EN_ANGLAIS = {"réussi": "passed", "échoué": "failed", "sauté": "skipped", "erreur": "error"}
PLUS = re.compile(r" ; \(\+(\d+)\)$")
AUCUN_FAIT = "no result"     # ce que la phrase dit d'un nœud dont `facts` ne rend aucun fait
# la valeur notée par l'utilisateur (`note`) finit à une limite de phrase ou de syntagme : le jeton suivant est l'une de ces ponctuations,
# ou la question est finie (PLAN-REFLEXION §16 ; avant, « You'Ve Got To Walk It Like You Talk It Or You » coupé devant « 'Ll Lose That Beat »)
LIMITES_DE_SYNTAGME = frozenset(".,;:!?")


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


def descriptif_de_sortie(sortie: str) -> str:
    """Le texte d'une sortie générique : son nom, les `/` et `_` en blancs. « résultat_de_test/test/verdict » → « résultat de test test
    verdict » ; « paramètre » → « paramètre »."""
    return re.sub(r"[/_:]+", " ", sortie).strip()


def jetons_de_sortie(tok, sortie: str) -> tuple[list[int], list[int]]:
    """Les deux noms d'une sortie générique de la prose (§16), en jetons : (la tête et le rôle du nœud, l'autre rôle) ; un rôle de lien n'a
    que le premier. Le réseau lit un nom comme la moyenne de ses jetons, donc sans leur ordre : en un seul nom, `parent/enfant/pere` (le
    père du nœud) et `parent/pere/enfant` (ses enfants) auraient le même vecteur — c'était le défaut du premier pilote sans table, qui
    suivait l'un pour l'autre. Exemple : « parent/enfant/pere » → (« parent enfant », « pere ») ; « lieu_naissance » → (« lieu
    naissance », []) ; l'alias entrant (§16.7) « alias← » → (« alias », « entrant »)."""
    if sortie.endswith("←"):
        return tok.encode(descriptif_de_sortie(sortie[:-1])).ids[:NOM_MAX], tok.encode("entrant").ids[:NOM_MAX]
    morceaux = sortie.split("/")
    if len(morceaux) == 3:
        return (tok.encode(descriptif_de_sortie(f"{morceaux[0]} {morceaux[1]}")).ids[:NOM_MAX],
                tok.encode(descriptif_de_sortie(morceaux[2])).ids[:NOM_MAX])
    return tok.encode(descriptif_de_sortie(sortie)).ids[:NOM_MAX], []


def jetons_d_arrivee(tok, sortie: str) -> list[int]:
    """Le second nom d'un nœud atteint par une sortie générique de la prose : la tête et le rôle que le nœud y tient (« parent/enfant/pere »
    → « parent pere » : atteint comme père) ; pour un rôle de lien, son nom ; par un alias entrant, « alias entrant »."""
    if sortie.endswith("←"):
        return tok.encode(descriptif_de_sortie(sortie[:-1]) + " entrant").ids[:NOM_MAX]
    morceaux = sortie.split("/")
    texte = f"{morceaux[0]} {morceaux[2]}" if len(morceaux) == 3 else sortie
    return tok.encode(descriptif_de_sortie(texte)).ids[:NOM_MAX]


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


class SortiesGeneriques:
    """Ce qu'un nœud d'une base à calques a dans la base, lu par takalaya (plan 2) : ses sorties (`exits`, chaque rôle rangé ramené à son
    rôle général par `general_role` : `corps#1`, `corps#2` → `corps` ; un composé où il tient un rôle : `tête/rôle/autre`), s'il a des
    appelants ou des lecteurs (`Lecteur.appelants`, `Lecteur.lecteurs`), s'il est un calque à membres (une portée possible).

    Exemple (base `code-et-tests.rkyv`) : `est_date` → sorties (corps, attribut:asynchrone, nom, paramètre, retour), appelants oui ;
    un test → … `résultat_de_test/test/verdict` (le fait du calque des résultats qui le nomme). Même liste que `Lecteur.sorties`, vérifié
    sur 615 nœuds tirés au hasard (`tests/test_pilote_calques.py` le vérifie sur la petite base)."""

    def __init__(self, lec) -> None:
        self.lec = lec
        self.b = lec.b
        self.cache: dict[int, tuple[tuple[str, ...], int, bool]] = {}
        self.nom_general: dict[int, str] = {}
        self._racines: list[int] | None = None

    def nom_du_role(self, r: int) -> str:
        if r not in self.nom_general:
            g = self.b.general_role(r) if hasattr(self.b, "general_role") else None
            self.nom_general[r] = (self.b.name(g) if g is not None else None) or self.lec.nom_du_role(r).split("#", 1)[0]
        return self.nom_general[r]

    def sorties(self, n: int) -> list[tuple[str, int, int]]:
        """[(sortie, cibles, compte)], la plus comptée d'abord (l'ordre de `Lecteur.sorties`)."""
        b = self.b
        if not hasattr(b, "exits"):
            return self.lec.sorties(n)
        liens, evenements = b.exits(n)
        d: dict[str, list[int]] = {}
        for r, cibles, compte in liens:
            nom = self.nom_du_role(r)
            if nom in ROLES_SANS_SORTIE:
                continue
            x = d.setdefault(nom, [0, 0])
            x[0] += cibles
            x[1] += compte
        for tete, mien, autre, cibles, compte in evenements:
            nm, na = self.nom_du_role(mien), self.nom_du_role(autre)
            if nm in ROLES_SANS_SORTIE or na in ROLES_SANS_SORTIE:
                continue
            x = d.setdefault(f"{b.name(tete) or '?'}/{nm}/{na}", [0, 0])
            x[0] += cibles
            x[1] += compte
        return sorted(((k, v[0], v[1]) for k, v in d.items()), key=lambda x: (-x[2], -x[1], x[0]))

    def __call__(self, n: int | None) -> tuple[tuple[str, ...], int, bool]:
        """(sorties, drapeaux, calque ?) ; drapeaux : 1 = a des appelants, 2 = a des lecteurs."""
        if n is None:
            return (), 0, False
        if n not in self.cache:
            sorties = tuple(k for k, _, _ in self.sorties(n)[:SORTIES_GENERIQUES_MAX])
            drapeaux = (1 if self.lec.appelants(n) else 0) | (2 if self.lec.lecteurs(n) else 0)
            self.cache[n] = (sorties, drapeaux, self.lec.est_conteneur(n))
        return self.cache[n]

    @property
    def racines(self) -> list[int]:
        """Les calques racines (`root_calques` de takalaya, D134), triés par id."""
        if self._racines is None:
            self._racines = list(self.b.root_calques()) if hasattr(self.b, "root_calques") else list(self.lec.racines)
        return self._racines

    def racine_de(self, n: int) -> int:
        """Le trait « racine » d'un nœud : 1 + le rang de sa racine parmi les racines (0 hors de tout calque)."""
        chemin = self.b.calque_path(n)
        if not chemin:
            return 0
        haut = chemin[-1]
        return 1 + self.racines.index(haut) if haut in self.racines and self.racines.index(haut) < R_CONVERSATION - 1 else 0

    def calques_presentes(self) -> list[tuple[int, str]]:
        """Les calques présentés d'avance comme portées : chaque racine qui n'est pas muette, puis les dossiers sous les racines (en largeur,
        par id), au plus `CALQUES_MAX`. Rend [(id, chemin écrit avec « / » : « résultats pytest », « poc/tests »)]. Le chemin est celui que
        `Lecteur.par_chemin` relit (la racine muette omise)."""
        b, lec = self.b, self.lec
        sortie: list[tuple[int, str]] = []
        file: list[tuple[int, list[str]]] = []
        for r in self.racines:
            nom = b.name(r) or ""
            if nom in lec.racines_muettes:
                file.append((r, []))
            elif lec.est_conteneur(r) and not nom.startswith("schéma:"):
                sortie.append((r, nom))
                file.append((r, [nom]))
        while file and len(sortie) < CALQUES_MAX:
            c, noms = file.pop(0)
            for x in b.calque_members(c, None):
                if lec.type_de(x) in ("dossier", "projet") and b.name(x):
                    chemin = noms + [b.name(x)]
                    sortie.append((x, "/".join(chemin)))
                    file.append((x, chemin))
                    if len(sortie) >= CALQUES_MAX:
                        break
        return sortie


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
    # plan 2 (vides pour la prose de 2Wiki : ses blocs restent ceux d'avant)
    copie: str | None = None     # ce que la phrase écrit quand elle le recopie (son nom : « est_date », « passed », « 17 ») ; sinon `texte`
    chemin: list[int] = field(default_factory=list)      # les jetons de son chemin de calque (« poc › ingestion › dates.py »)
    racine: int = 0              # sa racine (trait), `R_CONVERSATION` pour un nœud venu d'un fait relu
    generiques: tuple[str, ...] = ()                     # ses sorties génériques (`SortiesGeneriques`)
    drapeaux: int = 0            # 1 : a des appelants ; 2 : a des lecteurs
    est_calque: bool = False     # un calque à membres : une portée possible
    tour: int = 0                # le tour du fait d'où il vient (relu), 0 sinon
    noms_generiques: list = field(default_factory=list)  # les jetons de chaque sortie générique

    @property
    def repere(self) -> str:
        return self.valeur.repere

    @property
    def texte(self) -> str:
        return self.valeur.texte

    @property
    def texte_recopie(self) -> str:
        return self.copie if self.copie is not None else self.valeur.texte

    @property
    def sorties(self) -> tuple:
        """Toutes ses sorties suivables : les relations de la table de 2Wiki (entiers) et les sorties génériques (textes)."""
        return tuple(self.disponibles) + tuple(self.generiques)


@dataclass
class FaitPresente:
    """Un fait de la conversation présenté au réseau (plan 2) : le fait relu (`conversation.Fait`), sa place, ce qui le présente."""
    index: int
    fait: object
    origine: int                 # la sorte qui l'a écrit (`ORIGINE_DE_L_EXECUTEUR`)
    ecart: int                   # tour en cours − tour du fait (1 = le tour précédent)
    rang_dans_le_tour: int
    relation: int                # la relation d'un `résultat` (indice), -1 sinon
    cle: list[int]               # les jetons de la clé (affirmation), du sujet (résultat), de la requête (calcul)
    valeur: list[int]            # les jetons de la valeur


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
    portee: int = -1             # plan 2 : la portée (SANS, un slot, CALQUE_0 + j), -1 sans objet
    nom: list = field(default_factory=list)              # plan 2 : les jetons d'une sortie générique suivie


@dataclass
class Action:
    """Une action pointée : la sorte, puis selon la sorte un ou deux slots de nœud, une relation, ou un intervalle de la question
    (indices de jetons, bornes comprises). Plan 2 : `relation` peut être une sortie générique (un texte) ; `portee` (SANS, un slot ou
    CALQUE_0 + j) ; `a` est l'indice d'un fait pour `recall` ; `source` est le slot d'un texte relu que `resolve` résout (au lieu d'un
    intervalle) ; `etendue2` est le second intervalle de `note` (la valeur)."""
    sorte: int
    a: int = -1
    b: int = -1
    relation: object = -1
    etendue: tuple[int, int] | None = None
    portee: int = -1
    source: int = -1
    etendue2: tuple[int, int] | None = None


@dataclass
class Permis:
    """Ce que takalaya permet à un pas : les sortes, et pour chaque sorte les arguments possibles."""
    sortes: list[bool]
    noeuds_follow: list[int] = field(default_factory=list)
    relations: dict[int, list] = field(default_factory=dict)         # slot → relations (ou sorties génériques) encore permises
    premiers: dict[int, list[int]] = field(default_factory=dict)        # sorte à deux nœuds (ou à un nœud, plan 2) → slots permis en premier
    seconds: dict[tuple[int, int], list[int]] = field(default_factory=dict)   # (sorte, slot a) → slots permis en second
    # plan 2
    faits: list[int] = field(default_factory=list)                   # recall : les faits encore permis
    portees: dict[tuple[int, int], list[int]] = field(default_factory=dict)   # (sorte, slot a) → portées permises
    portees_resolve: list[int] = field(default_factory=list)         # resolve dans une base à calques : les portées permises
    sources: list[int] = field(default_factory=list)                 # resolve : les slots de texte permis à la place d'un intervalle
    resolubles: object = None        # base à calques : (début, fin) → portées sous lesquelles takalaya résout ce texte (`Etat.resolubles`)
    fins2: list[int] = field(default_factory=list)                   # note : les fins permises de la valeur (`Etat.fins_de_valeur`)

    def contient(self, action: Action) -> bool:
        s = action.sorte
        if not self.sortes[s]:
            return False
        if s == S_FOLLOW:
            return action.a in self.relations and action.relation in self.relations[action.a]
        if s in A_DEUX_NOEUDS:
            return action.b in self.seconds.get((s, action.a), [])
        if s == S_RECALL:
            return action.a in self.faits
        if s in A_UN_NOEUD:
            if action.a not in self.premiers.get(s, []):
                return False
            return s not in AVEC_PORTEE or action.portee in self.portees.get((s, action.a), [])
        if s == S_RESOLVE:
            if action.source >= 0 and action.source not in self.sources:
                return False
            if action.source < 0 and action.etendue is None:
                return False
            if self.resolubles is not None:
                return action.portee in self.resolubles.get(action.etendue, ())
            return not self.portees_resolve or action.portee in self.portees_resolve
        if s == S_NOTE:
            return action.etendue is not None and action.etendue2 is not None and action.etendue2[1] in self.fins2
        return True


class Etat:
    """L'état d'une réponse en cours : la question en jetons, les nœuds lus, l'historique des actions, la session de l'exécuteur.

    Exemple : `e = Etat("Who directed Blind Shaft?", ex, tok, dispo)` ; `e.jouer(Action(S_RESOLVE, etendue=(2, 3)))` (les jetons « Blind
    Shaft ») ; `e.permis().relations[0]` → les relations du film dans la base ; `e.jouer(Action(S_FOLLOW, a=0, relation=k))`.

    Plan 2 : `ex` peut être un `requetes.Lecteur` (une base à calques : le code et les résultats de tests) ; `dispo` est alors un
    `SortiesGeneriques`. `session` peut porter une conversation (`Session(conversation=…)`, son tour déjà ouvert) : ses faits sont relus
    dans les calques des tours et présentés (`faits`), `recall` et `note` sont permis."""

    def __init__(self, question: str, ex, tok, dispo, relations: tuple[str, ...] = RELATIONS, session: Session | None = None) -> None:
        self.question = question
        self.ex = ex
        self.tok = tok
        self.dispo = dispo
        self.relations = relations
        self.index_relation = {r: k for k, r in enumerate(relations)}
        enc = tok.encode(question)
        self.jetons: list[int] = list(enc.ids)
        self.session = session if session is not None else Session()
        self.noeuds: list[Noeud] = []
        self.historique: list[Historique] = []
        self.resultats = []                    # les `requetes.Resultat`, dans l'ordre (pour les faits lus du juge)
        self.requetes: list[tuple[str, str]] = []
        self.faites: set = set()               # (sorte, repère a, repère b ou relation) déjà exécutées
        self.fin: int | None = None            # S_ANSWER ou S_REFUSE
        # plan 2
        self.generique = isinstance(dispo, SortiesGeneriques)
        self.conversation = self.session.conversation
        self.faits: list[FaitPresente] = self._faits_presentes() if self.conversation is not None else []
        self.calques: list[tuple[int, str]] | None = None
        self.jetons_calques: list[list[int]] = []
        self.racines_calques: list[int] = []
        if self.generique:
            self.calques = dispo.calques_presentes()
            for c, chemin in self.calques:
                v = ex.valeur(c)
                self.session.reperes[v.repere] = v            # un calque présenté se cite comme un repère lu (`resolve … in #c`)
                self.jetons_calques.append(tok.encode(chemin).ids[:NOM_MAX])
                self.racines_calques.append(dispo.racine_de(c))
        self.note_faite = False
        self.cache_resolubles: dict[tuple[str, int | None], bool] = {}
        # §16 : la prose de 2Wiki sans la table des 28 relations — les sorties d'un nœud sont celles que takalaya a pour lui
        from pilote.sorties import SortiesDeLaProse
        self.prose_generique = isinstance(dispo, SortiesDeLaProse)
        self._fins_de_valeur: list[int] | None = None

    # ── la conversation (plan 2) ──
    def _faits_presentes(self) -> list[FaitPresente]:
        """Les faits des tours précédents, relus dans les calques des tours (`Conversation.faits`), les `FAITS_MAX` plus récents."""
        conv = self.conversation
        faits = [f for f in conv.faits() if f.tour < conv.tour][-FAITS_MAX:]
        rangs: dict[int, int] = {}
        sortie = []
        for k, f in enumerate(faits):
            p = f.parties
            if f.sorte == "affirmation":
                cle, valeur, relation = str(p.get("clé", "")), str(p.get("valeur", "")), -1
            elif f.sorte == "résultat":
                cle, valeur = str(p.get("sujet", "")), str(p.get("valeur", ""))
                relation = self.index_relation.get(str(p.get("relation", "")), -1)
                if relation < 0 and p.get("relation"):
                    # une sortie générique (§16 : `direct/patient/agent`) n'a pas de ligne dans la table : son nom en jetons ouvre la clé
                    rel = str(p["relation"]).split("/")
                    cle = f"{descriptif_de_sortie(' '.join(rel[:2]))} : {cle}"     # « parent enfant : X » (X y tient le rôle enfant)
            else:
                cle, valeur, relation = str(p.get("requête", "")), str(p.get("résultat", "")), -1
            rang = rangs.get(f.tour, 0)
            rangs[f.tour] = rang + 1
            sortie.append(FaitPresente(k, f, ORIGINE_DE_L_EXECUTEUR.get(f.executeur, S_NOTE), max(1, conv.tour - f.tour), rang, relation,
                                       self.tok.encode(cle).ids[:NOM_MAX], self.tok.encode(valeur).ids[:NOM_MAX]))
        return sortie

    # ── ce qui est permis ──
    def texte_d_etendue(self, debut: int, fin: int) -> str:
        """Le texte de la question que désigne un intervalle de jetons : « Polish-Russian War (Film) »."""
        return self.tok.decode(self.jetons[debut:fin + 1]).strip()

    def fins_de_valeur(self) -> list[int]:
        """Les jetons où une valeur notée (`note`, second intervalle) peut finir : ceux que suit une limite de phrase ou de syntagme
        (`LIMITES_DE_SYNTAGME`), et le dernier. Exemple : « My favourite film is You'Ve Got To Walk It Like You Talk It Or You'Ll Lose That
        Beat. » → la fin permise est « Beat » (devant « . ») ; « You » (devant « ' ») ne l'est pas."""
        if self._fins_de_valeur is None:
            n = len(self.jetons)
            suivants = [self.tok.decode([t]).strip() for t in self.jetons]
            self._fins_de_valeur = [j for j in range(n) if j == n - 1 or (suivants[j + 1][:1] in LIMITES_DE_SYNTAGME and suivants[j + 1])]
        return self._fins_de_valeur

    def portees_possibles(self, sauf: int | None = None, sans: bool = True) -> list[int]:
        """Les portées d'une action dans une base à calques : SANS, les calques présentés, les slots qui sont des calques."""
        sortie = [SANS] if sans else []
        sortie += [CALQUE_0 + j for j in range(len(self.calques or []))]
        sortie += [x.slot for x in self.noeuds if x.est_calque and x.slot != sauf]
        return sortie

    def code_de_portee(self, portee: int) -> str:
        """La portée écrite dans la requête : « » (SANS), « in #98873 » (un slot), « in poc/tests » (un calque présenté)."""
        if portee == SANS or portee < 0:
            return ""
        if portee >= CALQUE_0:
            return f" in {self.calques[portee - CALQUE_0][1]}"
        return f" in {self.noeuds[portee].repere}"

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
        p.sources = [x.slot for x in self.noeuds if x.nature == N_TEXTE and (S_RESOLVE, x.repere) not in self.faites]
        sortes[S_RESOLVE] = bool(self.jetons) or bool(p.sources)
        if self.generique:
            p.portees_resolve = self.portees_possibles()
            p.resolubles = self.resolubles(p.portees_resolve)
            sortes[S_RESOLVE] = bool(p.resolubles)
        for x in self.noeuds:
            if x.nature != N_ENTITE:
                continue
            rels = [k for k in x.sorties if (S_FOLLOW, x.repere, k) not in self.faites]
            if rels:
                p.relations[x.slot] = rels
        p.noeuds_follow = sorted(p.relations)
        sortes[S_FOLLOW] = bool(p.relations)
        if not self.generique:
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
        if self.conversation is not None:
            p.faits = [f.index for f in self.faits if (S_RECALL, f.index) not in self.faites]
            sortes[S_RECALL] = bool(p.faits)
            sortes[S_NOTE] = bool(self.jetons) and not self.note_faite
            p.fins2 = self.fins_de_valeur()
        if self.generique:
            for sorte in A_UN_NOEUD:
                premiers = []
                for x in self.noeuds:
                    if x.nature != N_ENTITE or x.valeur.noeud is None:
                        continue
                    if sorte == S_CALLERS and not x.drapeaux & 1 or sorte == S_READERS and not x.drapeaux & 2:
                        continue
                    if sorte == S_MEMBERS and not x.est_calque or sorte == S_PARTS and not self.ex.b.is_compound(x.valeur.noeud):
                        continue
                    if sorte in AVEC_PORTEE:
                        portees = [c for c in self.portees_possibles(sauf=x.slot, sans=sorte != S_FACTS)
                                   if (sorte, x.repere, self._cle_de_portee(c)) not in self.faites]
                        if not portees:
                            continue
                        p.portees[(sorte, x.slot)] = portees
                    elif (sorte, x.repere, None) in self.faites:
                        continue
                    premiers.append(x.slot)
                p.premiers[sorte] = premiers
                sortes[sorte] = bool(premiers)
        return p

    def resolubles(self, portees: list[int]) -> dict[tuple[int, int], list[int]]:
        """Base à calques : les intervalles de la question (au plus `ETENDUE_MAX` jetons) que takalaya résout, chacun avec les portées sous
        lesquelles il se résout — SANS : un chemin de calque depuis une racine (`Lecteur.par_chemin`, « poc/ingestion/identite.py ») ; un
        calque (présenté ou slot) : un nom par la portée de ce calque (`resolve_name`, « TITRES_CIVILS » dans `identite.py`). Un intervalle
        qui ne désigne rien n'est pas permis : « poc/tests/test_code_py » (un chemin coupé) n'est pas exprimable. Exemple : pour « Which
        test covers … `TITRES_CIVILS` (defined in `poc/ingestion/identite.py`) … », avant toute action : {« poc/ingestion/identite.py » :
        [SANS], « poc/ingestion » : [SANS], « poc » : [SANS], …} ; après le `resolve` du fichier, « TITRES_CIVILS » : [le slot du fichier]."""
        lec, b = self.ex, self.ex.b
        cles = [(c, self._noeud_de_portee(c)) for c in portees]
        sortie: dict[tuple[int, int], list[int]] = {}
        cache = self.cache_resolubles
        n = len(self.jetons)
        # un nom n'est jamais un morceau de mot : l'intervalle commence après une limite de mot et finit avant une limite (« p » de
        # « p|ar|ame|ters » n'est pas permis, même si un nom `p` est visible dans le calque)
        morceaux = [self.tok.decode([t]) for t in self.jetons]
        limite = [not m or not m[0].isalnum() for m in morceaux]          # le jeton commence par un blanc ou une ponctuation
        fin_nette = [not m or not m[-1].isalnum() for m in morceaux]       # le jeton finit par une ponctuation
        debuts = [k == 0 or limite[k] or fin_nette[k - 1] for k in range(n)]
        fins = [k == n - 1 or limite[k + 1] or fin_nette[k] for k in range(n)]
        for i in range(n):
            if not debuts[i]:
                continue
            for j in range(i, min(n, i + ETENDUE_MAX)):
                if not fins[j]:
                    continue
                texte = self.texte_d_etendue(i, j)
                # ni « pkg/ » ni « /a.py » (un nom n'y commence ni n'y finit), ni « _ » seul (un nom de la question a une lettre)
                if not texte or texte[0] in "`(/." or texte[-1] in "`)?,/." or not any(c.isalnum() for c in texte):
                    continue
                trouves = []
                for c, noeud in cles:
                    k = (texte, noeud)
                    if k not in cache:
                        cache[k] = (lec.par_chemin(texte) if noeud is None else b.resolve_name(texte, noeud)) is not None
                    if cache[k]:
                        trouves.append(c)
                if trouves:
                    sortie[(i, j)] = trouves
        return sortie

    def _noeud_de_portee(self, portee: int) -> int | None:
        if portee == SANS or portee < 0:
            return None
        if portee >= CALQUE_0:
            return self.calques[portee - CALQUE_0][0]
        return self.noeuds[portee].valeur.noeud

    def _cle_de_portee(self, portee: int):
        """La portée comme clé de « déjà fait » : le repère du calque désigné (un slot et un calque présenté qui désignent le même calque
        sont la même portée)."""
        if portee == SANS or portee < 0:
            return None
        if portee >= CALQUE_0:
            return f"#{self.calques[portee - CALQUE_0][0]}"
        return self.noeuds[portee].repere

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
        """La requête en texte d'une action pointée, celle que `requetes.Executeur` (ou `Lecteur`) exécute (et que le juge relit)."""
        s = action.sorte
        if s == S_RESOLVE:
            texte = self.noeuds[action.source].texte if action.source >= 0 else self.texte_d_etendue(*action.etendue)
            if action.portee >= 0 and action.portee != SANS:
                cible = self.noeuds[action.portee].repere if action.portee < CALQUE_0 else f"#{self.calques[action.portee - CALQUE_0][0]}"
                return f"resolve {texte} in {cible}"
            return f"resolve {texte}"
        if s == S_FOLLOW:
            relation = action.relation if isinstance(action.relation, str) else self.relations[action.relation]
            return f"follow {self.noeuds[action.a].repere} {relation}"
        if s == S_RECALL:
            return f"recall @{self.faits[action.a].fait.rang}"
        if s == S_NOTE:
            return f"note {self.texte_d_etendue(*action.etendue)} = {self.texte_d_etendue(*action.etendue2)}"
        if s in A_UN_NOEUD:
            return f"{SORTES[s]} {self.noeuds[action.a].repere}" + self.code_de_portee(action.portee)
        return f"{SORTES[s]} {self.noeuds[action.a].repere} {self.noeuds[action.b].repere}"

    def _rappeler(self, action: Action):
        """`recall` d'un fait pointé : la ligne du fait (relue dans la version, son chemin de calque et son exécuteur), et ses nœuds
        devenus citables. Rend (Resultat, [(Valeur, nature, tour)])."""
        from intellect.requetes import Resultat
        fp = self.faits[action.a]
        f = fp.fait
        valeurs = []
        if f.sorte == "affirmation":
            valeurs.append((Valeur(f"@{f.rang}:valeur", None, str(f.parties.get("valeur", ""))), N_TEXTE))
        else:
            for cle in ("nœud_sujet", "nœud"):
                if f.parties.get(cle) is not None:
                    n = int(f.parties[cle])
                    prose = getattr(self.ex, "natures", False)
                    v = self.ex.valeur(n, None, prose) if hasattr(self.ex, "banc") else self.ex.valeur(n)
                    self.session.reperes[v.repere] = v
                    valeurs.append((v, N_DATE if v.iso is not None else N_ENTITE))
        valeurs.append((Valeur(f"@{f.rang}:tour", None, str(f.tour)), N_TOUR))
        return Resultat(f.rendu(), "recall", [str(f.rang), [f]], [v for v, _ in valeurs]), valeurs

    def _faits_lus(self, action: Action) -> list[tuple[Valeur, int]]:
        """`facts #n in …` : les faits du calque où n tient une partie, chacun un nœud (sa ligne, et ce que la phrase en dit : le verdict
        d'un test en anglais, `PARTIE_DITE`, `EN_ANGLAIS`)."""
        lec = self.ex
        n = self.noeuds[action.a].valeur.noeud
        portee = self.calques[action.portee - CALQUE_0][0] if action.portee >= CALQUE_0 else self.noeuds[action.portee].valeur.noeud
        from intellect.requetes import NOEUDS_MAX
        sortie = []
        for f in lec.faits_dans(n, portee)[:NOEUDS_MAX]:
            v = lec.valeur(f)
            v.texte = lec.ligne_de_fait(f)
            dite = None
            partie = PARTIE_DITE.get(lec.type_de(f) or "")
            if partie is not None and partie in lec.roles:
                x = lec.b.part(f, lec.roles[partie])
                if x is not None and lec.b.name(x):
                    dite = EN_ANGLAIS.get(lec.b.name(x), lec.b.name(x))
            sortie.append((v, dite))
        return sortie

    def jouer(self, action: Action):
        """Exécute une action pointée (supposée permise) : la requête sur la base, l'élément d'historique, les nœuds rendus. Rend le
        `requetes.Resultat` ; answer / refuse ferment l'état."""
        if action.sorte in (S_ANSWER, S_REFUSE):
            self.fin = action.sorte
            return None
        q = self.requete(action)
        s = action.sorte
        rappeles = None
        if s == S_RECALL:
            r, rappeles = self._rappeler(action)
        else:
            r = self.ex.executer(q, self.session)
        self.requetes.append((q, r.texte))
        self.resultats.append(r)
        ne = len(self.historique) + 1
        if s == S_FOLLOW:
            self.faites.add((S_FOLLOW, self.noeuds[action.a].repere, action.relation))
        elif s in A_DEUX_NOEUDS:
            ra, rb = self.noeuds[action.a].repere, self.noeuds[action.b].repere
            self.faites.add((s, ra, rb))
            if s in (S_COMPARE, S_SAME):
                self.faites.add((s, rb, ra))
        elif s == S_RECALL:
            self.faites.add((S_RECALL, action.a))
        elif s == S_NOTE:
            self.note_faite = True
        elif s in A_UN_NOEUD:
            self.faites.add((s, self.noeuds[action.a].repere, self._cle_de_portee(action.portee) if s in AVEC_PORTEE else None))
        elif s == S_RESOLVE and action.source >= 0:
            self.faites.add((S_RESOLVE, self.noeuds[action.source].repere))
        lus = None
        if s == S_FACTS and not r.erreur:
            lus = self._faits_lus(action)
        nombre = len(r.valeurs) if s in (S_RESOLVE, S_FOLLOW, S_DURATION) else 0
        if s in (S_RECALL, S_CALLERS, S_READERS, S_MEMBERS, S_PARTS, S_PATH):
            nombre = len(r.valeurs)
        elif s == S_FACTS:
            nombre = len(lus or [])
        decision = DECISIONS.index(r.decision) if r.decision in DECISIONS else 0
        if r.erreur:
            decision = DECISIONS.index("erreur")
        elif s in (S_RESOLVE, S_FOLLOW, S_DURATION, S_RECALL, S_FACTS) + A_UN_NOEUD and not nombre:
            decision = DECISIONS.index("vide")
        relation = action.relation if isinstance(action.relation, int) and s == S_FOLLOW else -1
        nom_h = [] if not isinstance(action.relation, str) else list(jetons_de_sortie(self.tok, action.relation)) if self.prose_generique \
            else self.tok.encode(descriptif_de_sortie(action.relation)).ids[:NOM_MAX]
        self.historique.append(Historique(s, relation, action.a if s != S_RESOLVE else action.source, action.b, decision, nombre, ne,
                                          action.etendue, action.portee, nom_h))
        if r.erreur:
            return r
        if s in (S_RESOLVE, S_FOLLOW, S_DURATION) or (self.generique and s in (S_CALLERS, S_READERS, S_MEMBERS, S_PARTS, S_PATH)):
            valeurs = r.valeurs
            tete = valeurs[0].compte if valeurs else None
            parent = action.a if s in (S_FOLLOW, S_DURATION) or s in A_UN_NOEUD else -1
            for k, v in enumerate(valeurs):
                nature = N_DUREE if v.annees is not None else N_DATE if v.iso is not None else N_ENTITE
                egal = v.compte is not None and len(valeurs) > 1 and \
                    sum(1 for w in valeurs if w.compte == tete) > 1 and v.compte == tete
                self._ajouter(v, nature, s, relation, k, v.compte, egal, parent, ne,
                              arrivee=action.relation if s == S_FOLLOW and isinstance(action.relation, str) else None)
            plus = PLUS.search(r.texte) if self.generique else None
            if plus:
                self._ajouter(Valeur(f"+{ne}", None, plus.group(1)), N_NOMBRE, s, -1, len(valeurs), None, False, parent, ne)
        elif s == S_RECALL:
            for k, (v, nature) in enumerate(rappeles):
                self._ajouter(v, nature, s, self.faits[action.a].relation if nature == N_ENTITE else -1, k, None, False, -1, ne,
                              tour=self.faits[action.a].fait.tour)
        elif s == S_FACTS:
            for k, (v, dite) in enumerate(lus):
                self._ajouter(v, N_FAIT, s, -1, k, None, False, action.a, ne, copie=dite)
            if not lus:
                # l'absence lue dans le calque est aussi ce que la lecture rend : un slot « no result », rattaché au nœud lu, que la phrase
                # recopie à la place d'un verdict (« _preparer (no result) ») — le verdict d'un autre test n'y est pas recopiable
                self._ajouter(Valeur(f"+vide{ne}", None, AUCUN_FAIT), N_FAIT, s, -1, 0, None, False, action.a, ne, copie=AUCUN_FAIT)
        elif s == S_NOTE:
            # la valeur notée devient un slot de texte : la phrase la recopie (« Noted: your sister is called [Paule]. »)
            self._ajouter(Valeur(f"@note:{ne}", None, self.texte_d_etendue(*action.etendue2)), N_TEXTE, s, -1, 0, None, False, -1, ne)
        return r

    def _ajouter(self, v, nature: int, origine: int, relation: int, rang: int, compte, egal: bool, parent: int, ne: int,
                 tour: int = 0, copie: str | None = None, arrivee: str | None = None) -> None:
        """Un nœud rendu ajouté à l'état (au plus `SLOTS_MAX`), avec ce que la base en dit. `arrivee` : la sortie générique suivie pour
        l'atteindre (§16, la prose sans table : son nom en jetons est le second nom du nœud, comme la relation d'arrivée l'est par la table)."""
        if len(self.noeuds) >= SLOTS_MAX:
            return
        x = Noeud(slot=len(self.noeuds), valeur=v, nature=nature, origine=origine, relation=relation, rang=rang, compte=compte,
                  egalite=egal, parent=parent, ne=ne, disponibles=(), nom=self.tok.encode(v.texte).ids[:NOM_MAX],
                  genre=GENRES_DE_VALEUR.index(v.nature) if getattr(v, "nature", None) in GENRES_DE_VALEUR else 0, tour=tour)
        if nature == N_ENTITE and v.noeud is not None:
            if self.prose_generique:
                x.generiques = self.dispo(v.noeud)
                x.noms_generiques = [list(jetons_de_sortie(self.tok, g)) for g in x.generiques]       # [nom, second nom]
            elif self.generique:
                b = self.ex.b
                x.generiques, x.drapeaux, x.est_calque = self.dispo(v.noeud)
                x.noms_generiques = [self.tok.encode(descriptif_de_sortie(g)).ids[:NOM_MAX] for g in x.generiques]
                x.copie = b.name(v.noeud) or v.texte
                x.chemin = self.tok.encode(self.ex.chemin(v.noeud)).ids[-NOM_MAX:]
                x.racine = self.dispo.racine_de(v.noeud)
            else:
                x.disponibles = self.dispo(v.noeud)
        if arrivee is not None and self.prose_generique:
            x.chemin = jetons_d_arrivee(self.tok, arrivee)
        if origine == S_RECALL:
            x.racine = R_CONVERSATION
        if nature == N_FAIT:
            x.copie = copie if copie is not None else v.texte
            x.chemin = self.tok.encode(self.ex.chemin(v.noeud)).ids[-NOM_MAX:] if v.noeud is not None else []
            x.racine = self.dispo.racine_de(v.noeud) if self.generique and v.noeud is not None else 0
        self.noeuds.append(x)

    # ── ce que le réseau lit ──
    def blocs(self) -> list[tuple[tuple, list[tuple]]]:
        """L'historique en blocs, un par action exécutée : (élément d'historique, [nœuds rendus]), chacun en tuple d'entiers (le format
        des démonstrations, `modele.Encodeur`). Un nœud : (nature, origine, relation, rang, tranche de compte, égalité, slot parent,
        relations disponibles, jetons du nom, genre de la valeur en monde B) et, au plan 2 seulement (rien n'est ajouté pour la prose de
        2Wiki hors conversation : ses blocs sont ceux d'avant), (jetons du chemin, racine, [(sortie générique, ses jetons)], drapeaux,
        calque ?, tour). L'élément d'historique : (sorte, relation, a, b, décision, valeurs) et, au plan 2, (portée, jetons de la sortie)."""
        sortie = []
        par_pas: dict[int, list[Noeud]] = {}
        for x in self.noeuds:
            par_pas.setdefault(x.ne, []).append(x)
        for h in self.historique:
            noeuds = []
            for x in par_pas.get(h.ne, []):
                t = (x.nature, x.origine, x.relation, x.rang, tranche_de_compte(x.compte), int(x.egalite), x.parent,
                     tuple(x.disponibles), list(x.nom), x.genre)
                if x.chemin or x.racine or x.generiques or x.drapeaux or x.est_calque or x.tour:
                    t += (list(x.chemin), x.racine, [(g, [list(k) for k in j] if j and isinstance(j[0], list) else list(j))
                                                     for g, j in zip(x.generiques, x.noms_generiques)], x.drapeaux,
                          int(x.est_calque), x.tour)
                noeuds.append(t)
            hist = (h.sorte, h.relation, h.a, h.b, h.decision, h.valeurs)
            if h.portee != -1 or h.nom:
                hist += (h.portee, list(h.nom))
            sortie.append((hist, noeuds))
        return sortie

    def faits_blocs(self) -> list[tuple]:
        """Les faits présentés, en tuples (origine, écart de tour, rang dans le tour, relation, jetons de la clé, jetons de la valeur)."""
        return [(f.origine, f.ecart, f.rang_dans_le_tour, f.relation, list(f.cle), list(f.valeur)) for f in self.faits]

    def calques_blocs(self) -> list[tuple] | None:
        """Les calques présentés (base à calques), en tuples (racine, jetons du chemin) ; rien pour la prose."""
        if self.calques is None:
            return None
        return [(r, list(j)) for r, j in zip(self.racines_calques, self.jetons_calques)]

    @property
    def pas(self) -> int:
        return len(self.historique)
