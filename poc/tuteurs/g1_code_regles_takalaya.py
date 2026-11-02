"""G1 des tuteurs, la partie lue dans les arbres de takalaya : cas 1 (le nœud permis par la grammaire), 27 (la portée) et 8 (b) (les
appels à revisiter quand une fonction gagne un paramètre).

À quoi ça sert : ces trois tuteurs ne se contentent pas du texte d'un fichier ; ils lisent ce que takalaya a rangé : les règles-nœuds du
schéma `schéma:python` (`rules_of`, `rule` : quel rôle un type accepte, combien de fois, vers quels types), les noms visibles depuis un
nœud (`visible_names`, D142), les appels connus d'une fonction (les arêtes entrantes `appelle`). Les arbres entiers d'une base sont relus
en colonnes par `connaissance.arbres.ArbreDeBase` (`node_lines`, D150) : rien n'est réanalysé.

Exemple réel (cas 1) : dans `code-commitpackft.rkyv`, un nœud `appel` a la règle `ordonné argument` ; le rôle `argument` a les règles
`vers` qui donnent les 27 types d'expression ; après un premier argument `nom`, le tuteur rend `⟨fin⟩` (l'appel s'arrête là) puis `nom`,
`littéral`, `attribut`… rangés par les comptes du côté train.
"""

from __future__ import annotations

import bisect
import math
from collections import Counter, defaultdict

import numpy as np

from tuteurs import Option
from tuteurs.g1_code_regles import NATIFS, melange, options_de

DEBUT, FIN = "⟨début⟩", "⟨fin⟩"
RECENTS = 30           # cas 27 : les occurrences de noms juste avant la lecture (la récence)
NATIFS_GARDES = 60     # cas 27 : les natifs offerts (les plus lus au train), plus ceux déjà écrits dans le fichier
ROLES_SANS_FIN = ("commentaire", "dans")       # un rôle de mise en forme ou de rangement : pas un pas d'écriture


# ═══════════════════════════════ la grammaire, lue dans les règles-nœuds d'une base ═══════════════════════════════

class Grammaire:
    """Ce que les règles-nœuds de `schéma:python` permettent (takalaya D79–D86), lu dans une base ouverte (`Archive`).

    `roles[T]` : les rôles qu'un nœud de type T accepte, avec `au_plus` et s'ils sont ordonnés ; `vers[R]` : les types qu'une partie de
    rôle R peut viser. Exemple : `roles["appel"]["argument"]` → {« ordonné »: vrai, « au_plus »: None} ; `vers["argument"]` ∋ « nom ».
    """

    def __init__(self, a):
        racines = {a.name(r): r for r in a.root_calques()}
        schema = racines["schéma:python"]
        nature_role, nature_type = set(a.members(a.vocabulary_id("rôle"))), set(a.members(a.vocabulary_id("type")))
        membres = a.calque_members(schema, None)
        self.types = {a.name(m): m for m in membres if m in nature_type}
        roles = {a.name(m): m for m in membres if m in nature_role}
        nom_de_role = {v: k for k, v in roles.items()}
        nom_de_type = {v: k for k, v in self.types.items()}
        sortes = {a.vocabulary_id(n): n for n in ("contient", "accepte", "ordonné", "vers")}
        self.roles: dict[str, dict[str, dict]] = {}
        for t, ident in self.types.items():
            r = {}
            for x in a.rules_of(ident):
                regle = a.rule(x)
                sorte = sortes.get(regle["sorte"])
                if sorte in ("accepte", "ordonné") and regle["cible"] in nom_de_role:
                    nom = nom_de_role[regle["cible"]]
                    if not nom.startswith("attribut:"):
                        r[nom] = {"ordonné": sorte == "ordonné", "au_plus": regle["au_plus"]}
            self.roles[t] = r
        self.vers: dict[str, list[str]] = {}
        for nom, ident in roles.items():
            if "#" in nom or nom.startswith("attribut:"):
                continue
            cibles = [nom_de_type[a.rule(x)["cible"]] for x in a.rules_of(ident)
                      if sortes.get(a.rule(x)["sorte"]) == "vers" and a.rule(x)["cible"] in nom_de_type]
            if cibles:
                self.vers[nom] = sorted(cibles)

    def permis(self, type_: str, role: str) -> list[str] | None:
        """Les types qu'une partie `role` d'un `type_` peut recevoir, plus `⟨fin⟩` (rien de plus dans ce rôle) ; rien si le rôle n'est
        pas accepté."""
        if role not in self.roles.get(type_, {}):
            return None
        return self.vers.get(role, []) + [FIN]


# ═══════════════════════════════ cas 1 : le nœud suivant permis par la grammaire ═══════════════════════════════

def evenements_1(A, G: Grammaire, garder: np.ndarray) -> np.ndarray:
    """Les pas d'écriture d'une base, en colonnes : pour chaque nœud parent de type T et chaque rôle R qu'il accepte, la suite de ses
    enfants dans R par rang ; chaque enfant est un pas (T, R, type du frère précédent ou ⟨début⟩) → son type ; après le dernier enfant
    d'un rôle ordonné, un pas → ⟨fin⟩ ; un rôle accepté sans enfant (une fonction sans paramètre, un `return` sans valeur) → un pas
    (T, R, ⟨début⟩) → ⟨fin⟩. `garder` est le masque des fichiers gardés (indice `A.fichier_index`).

    Rend un tableau (n, 4) d'indices : T, R (dans `A.roles`), précédent, suivant (dans `A.types`, ⟨début⟩ = len(types), ⟨fin⟩ =
    len(types) + 1)."""
    nt = len(A.types)
    i_debut, i_fin = nt, nt + 1
    i_dans = A.roles.index("dans") if "dans" in A.roles else -1
    ok = (A.type >= 0) & (A.parent > 0) & (A.role >= 0) & (A.role != i_dans) & garder[A.fichier_index]
    ids = np.flatnonzero(ok)
    ids = ids[A.type[A.parent[ids]] >= 0]
    P, R, K = A.parent[ids].astype(np.int64), A.role[ids].astype(np.int64), A.rang[ids].astype(np.int64)
    ordre = np.lexsort((K, R, P))
    ids, P, R = ids[ordre], P[ordre], R[ordre]
    T = A.type[P].astype(np.int64)
    suivant = A.type[ids].astype(np.int64)
    meme = np.zeros(len(ids), bool)
    meme[1:] = (P[1:] == P[:-1]) & (R[1:] == R[:-1])
    prec = np.full(len(ids), i_debut, np.int64)
    prec[1:] = np.where(meme[1:], suivant[:-1], i_debut)
    # seuls les rôles que la grammaire accepte pour T comptent (un rôle hors règle n'est pas un pas d'écriture)
    accepte = np.zeros((nt, len(A.roles)), bool)
    ordonne = np.zeros((nt, len(A.roles)), bool)
    for t, roles in G.roles.items():
        if t not in A.types:
            continue
        for r, regle in roles.items():
            if r in A.roles and r not in ROLES_SANS_FIN:
                accepte[A.types.index(t), A.roles.index(r)] = True
                ordonne[A.types.index(t), A.roles.index(r)] = regle["ordonné"]
    m = accepte[T, R]
    morceaux = [np.stack([T[m], R[m], prec[m], suivant[m]], 1)]
    # ⟨fin⟩ après le dernier enfant d'un rôle ordonné
    dernier = np.ones(len(ids), bool)
    dernier[:-1] = ~meme[1:]
    m2 = dernier & ordonne[T, R]
    morceaux.append(np.stack([T[m2], R[m2], suivant[m2], np.full(m2.sum(), i_fin)], 1))
    # un rôle accepté sans aucun enfant
    groupes = np.unique(P * 4096 + R)
    parents = np.flatnonzero((A.type >= 0) & garder[A.fichier_index])
    types_parents = A.type[parents]
    ordre_t = np.argsort(types_parents, kind="stable")
    bornes = np.searchsorted(types_parents[ordre_t], np.arange(nt + 1))
    for t in range(nt):
        roles_t = np.flatnonzero(accepte[t])
        if not len(roles_t):
            continue
        de_t = parents[ordre_t[bornes[t]:bornes[t + 1]]].astype(np.int64)
        if not len(de_t):
            continue
        for r in roles_t:
            cles = de_t * 4096 + r
            j = np.minimum(np.searchsorted(groupes, cles), len(groupes) - 1)
            vides = de_t[groupes[j] != cles]
            if len(vides):
                morceaux.append(np.stack([np.full(len(vides), t), np.full(len(vides), r), np.full(len(vides), i_debut),
                                          np.full(len(vides), i_fin)], 1))
    return np.concatenate(morceaux).astype(np.int32)


def comptes_1(A, ev: np.ndarray) -> dict:
    """Les comptes du cas 1 en noms (indépendants de la base) : {(« plein », T, R, précédent) | (« rôle », T, R) | (« tout »,) :
    Counter(suivant)}."""
    noms = list(A.types) + [DEBUT, FIN]
    sortie: dict = defaultdict(Counter)
    for niveau, colonnes in (("plein", (0, 1, 2)), ("rôle", (0, 1)), ("tout", ())):
        cle = np.zeros(len(ev), np.int64)
        for c in colonnes:
            cle = cle * 4096 + ev[:, c]
        cle = cle * 4096 + ev[:, 3]
        u, n = np.unique(cle, return_counts=True)
        for k, v in zip(u.tolist(), n.tolist()):
            suivant = k % 4096
            k //= 4096
            parts = []
            for c in reversed(colonnes):
                parts.append(k % 4096)
                k //= 4096
            parts = list(reversed(parts))
            if niveau == "plein":
                cle_nom = ("plein", A.types[parts[0]], A.roles[parts[1]], noms[parts[2]])
            elif niveau == "rôle":
                cle_nom = ("rôle", A.types[parts[0]], A.roles[parts[1]])
            else:
                cle_nom = ("tout",)
            sortie[cle_nom][noms[suivant]] += v
    return sortie


def exemples_1(A, ev: np.ndarray) -> list[tuple[dict, str]]:
    noms = list(A.types) + [DEBUT, FIN]
    return [({"type": A.types[t], "rôle": A.roles[r], "précédent": noms[p]}, noms[s]) for t, r, p, s in ev.tolist()]


COMPTES_1: dict | None = None
GRAMMAIRE: Grammaire | None = None


def utiliser_1(comptes: dict, grammaire: Grammaire) -> None:
    global COMPTES_1, GRAMMAIRE
    COMPTES_1, GRAMMAIRE = comptes, grammaire


def tuteur_grammaire(contexte: dict) -> list[Option]:
    """Cas 1 : à une place (un nœud de type T, son rôle R, le frère précédent dans R), quel nœud vient ?

    Exact d'abord : les règles-nœuds de takalaya (`R` accepté par `T` ; `vers[R]` donne les types permis ; `⟨fin⟩` termine le rôle) ;
    un type hors règle n'est jamais offert. Puis les comptes du côté train : P(suivant | T, R, précédent), avec repli sur (T, R), puis
    tout. La liste ne garde que les types attestés à la place (T, R) (plus `⟨fin⟩`) ; si aucun ne l'est, tous les types permis.
    Exemple : (`fonction`, `paramètre`, ⟨début⟩) → `paramètre` (une fonction a un paramètre) puis `⟨fin⟩` (`def f():`)."""
    t, r, p = contexte["type"], contexte["rôle"], contexte["précédent"]
    permis = GRAMMAIRE.permis(t, r)
    if permis is None:
        return []
    c_role = COMPTES_1.get(("rôle", t, r))
    d = melange([COMPTES_1.get(("plein", t, r, p)), c_role, COMPTES_1.get(("tout",))], k=2.0)
    attestes = {x for x, v in (c_role or {}).items() if v > 0} | {FIN}
    gardes = [x for x in permis if x in attestes] or permis
    return [Option(x, d.get(x, 0.0), "schéma" if x == FIN else "comptes") for x in gardes]


def temoin_grammaire_seule(contexte: dict) -> list[Option]:
    """Le témoin « grammaire seule » du cas 1 : les types permis par la règle, rangés par leur fréquence sur tout le corpus (sans la
    place)."""
    permis = GRAMMAIRE.permis(contexte["type"], contexte["rôle"]) or []
    d = melange([COMPTES_1.get(("tout",))])
    return [Option(x, d.get(x, 0.0), "schéma") for x in permis]


def temoin_vocabulaire(contexte: dict) -> list[Option]:
    """Le témoin « tout le vocabulaire » du cas 1 : tous les types du schéma et `⟨fin⟩`, par fréquence globale."""
    d = melange([COMPTES_1.get(("tout",))])
    tous = list(GRAMMAIRE.types) + [FIN]
    return [Option(x, d.get(x, 0.0), "comptes") for x in tous]


# ═══════════════════════════════ cas 27 : la portée ═══════════════════════════════

class Portee:
    """Les lectures de noms d'une base, et ce qui est visible depuis chacune (takalaya `visible_names`, D142).

    Exemple : dans une méthode qui lit `logger`, `visible_names(nœud)` rend les noms de la méthode (ses paramètres, ses variables),
    puis ceux du fichier (imports, fonctions, classes, constantes), puis les natifs que le dépôt emploie ; le `logger` de la méthode
    cache celui du fichier.
    """

    def __init__(self, A):
        self.A = A
        self.t_nom = A.i_type("nom")
        lecture = A.a.id("lecture")
        self.lecture = lecture if lecture is not None else -1
        self.i_natifs = A.i_type("natifs")
        self._occurrences: dict[int, tuple[list, list]] = {}

    def lectures(self, garder: np.ndarray) -> np.ndarray:
        A = self.A
        return np.flatnonzero((A.type == self.t_nom) & (A.attr["attribut:contexte"] == self.lecture) & garder[A.fichier_index])

    def occurrences_du_fichier(self, f: int) -> tuple[list, list]:
        """(débuts triés, noms) de toutes les occurrences `nom` d'un fichier."""
        if f not in self._occurrences:
            if len(self._occurrences) > 256:
                self._occurrences.clear()
            A = self.A
            if not hasattr(self, "_par_fichier"):
                noms = np.flatnonzero(A.type == self.t_nom)
                ordre = np.lexsort((A.debut[noms], A.fichier[noms]))
                self._noms_tries = noms[ordre]
                self._fichiers_tries = A.fichier[self._noms_tries]
                self._par_fichier = True
            lo = int(np.searchsorted(self._fichiers_tries, f, "left"))
            hi = int(np.searchsorted(self._fichiers_tries, f, "right"))
            ids = self._noms_tries[lo:hi]
            A.textes(A.attr["attribut:nom"][ids])
            debuts = A.debut[ids].tolist()
            textes = [A.nom(int(x)) for x in ids]
            self._occurrences[f] = (debuts, textes)
        return self._occurrences[f]

    def contexte(self, n: int, frequences_natifs: Counter) -> dict:
        """Le contexte d'une lecture : les noms visibles par étage (natifs du dépôt retirés), les comptes des noms écrits avant dans le
        fichier, les identifiants du fichier (pour le témoin), la fréquence des natifs dans le corpus d'entraînement."""
        A = self.A
        visibles = A.a.visible_names(int(n), None)
        etages, rang, noms = {}, [], {}
        for nom, noeud, calque in visibles:
            if A.type[calque] == self.i_natifs if calque < A.n else False:
                continue
            if calque not in etages:
                etages[calque] = len(etages)
            noms.setdefault(nom, etages[calque])
        debuts, textes = self.occurrences_du_fichier(int(A.fichier[n]))
        k = bisect.bisect_left(debuts, int(A.debut[n]))
        avant = Counter(textes[:k])
        recents = Counter(textes[max(0, k - RECENTS):k])
        fichier = Counter(textes)
        courant = A.nom(int(n))
        fichier[courant] -= 1
        return {"visibles": noms, "avant": avant, "récents": recents, "fichier": +fichier, "natifs": frequences_natifs}


def tuteur_portee(contexte: dict) -> list[Option]:
    """Cas 27 : quel nom lire ici ? Exact d'abord : seuls les noms que takalaya voit depuis ce nœud (`visible_names` : la portée
    locale, les portées englobantes sans le corps des classes, le fichier, ses imports) et les natifs de Python ; un nom local cache le
    même nom d'un étage plus loin. Puis les comptes : les noms déjà écrits plus haut dans le fichier,
    l'étage le plus proche d'abord (la récence — les 30 dernières occurrences — essayée sur le dev, retirée : −1 point à 1) ; les
    natifs : les 60 plus lus au train et ceux déjà écrits dans le fichier, par leur
    fréquence."""
    avant = contexte["avant"]
    nat = contexte["natifs"]
    total = sum(nat.values()) or 1
    sortie = {}
    for nom, etage in contexte["visibles"].items():
        sortie[nom] = math.log1p(avant.get(nom, 0)) + 1.0 / (1 + etage)
    frequents = {x for x, _ in nat.most_common(NATIFS_GARDES)} if nat else NATIFS
    for nom in NATIFS:
        if nom not in sortie and (nom in frequents or avant.get(nom, 0)):
            sortie[nom] = math.log1p(avant.get(nom, 0)) + 0.05 + 0.5 * nat.get(nom, 0) / total
    return options_de(sortie, "schéma")


def temoin_portee(contexte: dict) -> list[Option]:
    """Le témoin du cas 27 : tous les identifiants écrits dans le fichier (toute portée) et tous les natifs, rangés par les mêmes
    comptes (écrits avant), sans la portée."""
    avant = contexte["avant"]
    nat = contexte["natifs"]
    total = sum(nat.values()) or 1
    sortie = {nom: math.log1p(avant.get(nom, 0)) for nom in contexte["fichier"]}
    for nom in NATIFS:
        sortie.setdefault(nom, math.log1p(avant.get(nom, 0)) + 0.5 * nat.get(nom, 0) / total)
    return options_de(sortie, "état")


# ═══════════════════════════════ cas 8 (b) : les appels à revisiter quand une fonction gagne un paramètre ═══════════════════════════════

def parametres(f) -> list[str]:
    a = f.args
    return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + ([a.vararg.arg] if a.vararg else []) + \
        ([a.kwarg.arg] if a.kwarg else [])


def appels_par_nom(arbre, nom: str) -> list:
    """Les appels dont l'appelé finit par `nom` (`f(…)`, `self.f(…)`, `mod.f(…)`), dans l'ordre du texte."""
    import ast
    sortie = [n for n in ast.walk(arbre) if isinstance(n, ast.Call) and (
        (isinstance(n.func, ast.Name) and n.func.id == nom) or (isinstance(n.func, ast.Attribute) and n.func.attr == nom))]
    return sorted(sortie, key=lambda n: (n.lineno, n.col_offset))


def sites_changes(avant: str, apres: str) -> list[dict]:
    """Dans un commit d'un seul fichier : chaque fonction dont la signature gagne un paramètre, et les lignes (dans le fichier d'avant)
    de ses appels que le commit change. Exemple : `def charger(p)` → `def charger(p, strict)` et `charger(x)` → `charger(x, True)` à la
    ligne 40 → {fonction: charger, ajoutés: [strict], lignes changées: [40], avec défaut: faux}."""
    import ast
    try:
        a, b = ast.parse(avant), ast.parse(apres)
    except (SyntaxError, ValueError, RecursionError):
        return []
    defs_a, defs_b = {}, {}
    for t, d in ((a, defs_a), (b, defs_b)):
        for n in ast.walk(t):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                d.setdefault(n.name, n)
    sortie = []
    for nom, f in defs_a.items():
        if nom not in defs_b:
            continue
        pa, pb = parametres(f), parametres(defs_b[nom])
        ajoutes = [x for x in pb if x not in pa]
        if not ajoutes:
            continue
        ca, cb = appels_par_nom(a, nom), appels_par_nom(b, nom)
        if not ca or len(ca) != len(cb):
            continue
        changes = [x.lineno for x, y in zip(ca, cb) if ast.dump(x) != ast.dump(y)]
        if not changes:
            continue
        g = defs_b[nom].args
        defauts = len(g.defaults) + sum(1 for d in g.kw_defaults if d is not None)
        nommes = [x.arg for x in g.posonlyargs + g.args][-len(g.defaults):] if g.defaults else []
        nommes += [x.arg for x, d in zip(g.kwonlyargs, g.kw_defaults) if d is not None]
        sortie.append({"fonction": nom, "méthode": f.args.args[:1] != [] and f.args.args[0].arg in ("self", "cls"),
                       "ajoutés": ajoutes, "lignes changées": changes, "avec défaut": all(x in nommes for x in ajoutes) and defauts > 0,
                       "appels dans le fichier": len(ca)})
    return sortie


class Appels:
    """Les appels connus d'une fonction dans une base de code (les arêtes entrantes `appelle` que l'analyseur a posées quand l'appelé
    est connu statiquement), en lignes du fichier.

    Exemple : dans `code-cortex.rkyv`, la fonction `champ_ordonne` de `code_python/schema.py` a un appel entrant (ligne 553)."""

    def __init__(self, base):
        self.b = base          # une `connaissance.recherche.Base`
        self.r_nom = base.role("attribut:nom")
        self._sources: dict[int, bytes] = {}

    def lignes(self, fichier: int, nom: str) -> list[int]:
        b = self.b
        if fichier not in self._sources:
            if len(self._sources) > 32:
                self._sources.clear()
            self._sources[fichier] = (b.a.source(fichier) or "").encode("utf-8")
        texte = self._sources[fichier]
        sortie = set()
        for n in b.a.nodes_with_name(nom, [self.r_nom], fichier):
            if b.type_de(n) != "fonction":
                continue
            for appel in b.entrants(n, "appelle"):
                sp = b.a.span(appel)
                if sp is None or sp[0] != fichier:
                    continue
                sortie.add(texte[:sp[1]].count(b"\n") + 1)
        return sorted(sortie)


def tuteur_appels_a_revisiter(contexte: dict) -> list[Option]:
    """Cas 8 (b) : la fonction `f` gagne un paramètre → la liste des appels à revisiter, exacte d'abord : les appels que takalaya
    relie à `f` par l'arête `appelle` (résolus statiquement), puis ceux qui portent le même nom sans être résolus (`obj.f(…)` sur un
    objet de type inconnu), dans l'ordre du texte. Une option est une ligne du fichier d'avant."""
    exacts = contexte["lignes takalaya"]
    sortie = [Option(l, 2.0 - i * 1e-4, "schéma") for i, l in enumerate(exacts)]
    sortie += [Option(l, 1.0 - i * 1e-4, "état") for i, l in enumerate(contexte["lignes du même nom"]) if l not in set(exacts)]
    return sortie


def temoin_appels_a_revisiter(contexte: dict) -> list[Option]:
    """Le témoin du cas 8 (b) : chaque ligne du fichier qui contient un appel, dans l'ordre du texte."""
    return [Option(l, -i, "état") for i, l in enumerate(contexte["lignes avec un appel"])]
