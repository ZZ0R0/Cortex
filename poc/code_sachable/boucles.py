"""Lot 4 de PLAN-RAISONNEMENT, point 3 : les BOUCLES en coopération, vérifiées ligne par ligne (décisions 1 et 2 de l'utilisateur).

À quoi ça sert. Sur MBPP train et validation, 81 des 237 tâches sans aucun vert ont une référence à boucle (diagnostic du lot 4 :
41 boucles à accumulateur, 13 boucles de recherche, 11 boucles imbriquées, 16 `while`). Les compositions d'I5 n'écrivent pas de
boucle (seulement des compréhensions sur un paramètre), et la recherche d'I2 écrit une boucle choix par choix (41 choix médians pour une
boucle à accumulateur) en ne la notant que par l'écart de ses variables à la SORTIE FINALE. Ici une boucle est UN gabarit composé
(une ossature à trous, nœud composé de takalaya), et chaque trou se remplit contre des VALEURS INTERMÉDIAIRES attendues : la boucle
est exécutée tour par tour sur les entrées visibles, la valeur que la ligne du corps doit produire à chaque tour est déduite de la
sortie attendue, et le trou est cherché par les compositions d'I5 sur ces couples (tour → valeur).

Définitions, sur des cas réels.
- **Une ossature** (`OSSATURES`) : la forme d'une boucle à trous, avec sa règle de déduction. MBPP train 754 (« find common index
  elements from three lists », `extract_index_list([1, 1, 3, 4, 5, 6, 7], [0, 1, 2, 3, 4, 5, 7], [0, 1, 2, 3, 4, 5, 7]) == [1, 7]`),
  ossature « filtre » : `acc = []` / `for v in ⟨IT⟩:` / `if ⟨C⟩:` / `acc.append(v)` / `return acc`. Les autres : « ajout »
  (`acc.append(⟨E⟩)` sans condition), « concat » (chaîne, `acc += v` sous condition), « somme des tours » (`acc = acc + ⟨E⟩` sur
  `range(1, n + 1)`), « pli » (somme, compte, produit, max, min d'une expression sous condition), « recherche » (`if ⟨C⟩: return v`
  puis une valeur par défaut), « tous » (`if ⟨C⟩: return False` puis `return True`), « comptes » (`acc[⟨K⟩] = acc.get(⟨K⟩, 0) + 1`).
- **Un itérable** (`iterables`) : ce sur quoi la boucle tourne, construit sur les paramètres d'après leurs sortes : une liste ou une
  chaîne `P`, `range(len(P))`, `enumerate(P)`, `zip(P, Q)`, `zip(P, Q, R)`, `P.split()` ; un entier `range(P)`, `range(1, P + 1)` ;
  deux entiers `range(P, Q + 1)`. MBPP 754 : `zip(l1, l2, l3)` (trois listes).
- **La boucle tour par tour** : chaque itérable est exécuté dans le bac sur chaque entrée visible ; on obtient la suite des valeurs de
  la variable de boucle. MBPP 754, premier test : `(1, 0, 0)`, `(1, 1, 1)`, `(3, 2, 2)`, …, `(7, 7, 7)`.
- **La valeur intermédiaire attendue** (la déduction, décision 2) : ce que la ligne à trou doit produire à chaque tour pour que la
  sortie soit la bonne. « filtre » : la sortie `[1, 7]` est une sous-suite des valeurs de la boucle ; alignée, elle dit à chaque tour si
  `acc.append(v)` a eu lieu — `(1, 1, 1)` → vrai (l'acc devient `[1]`), `(1, 0, 0)` → faux, `(7, 7, 7)` → vrai : ce sont les valeurs
  attendues de la condition ⟨C⟩. « ajout » : le j-ième élément de la sortie est la valeur attendue de ⟨E⟩ au tour j. « somme des
  tours » : avec deux tests à n et n + 1 (`even_Power_Sum(2) == 272`, `(3) == 1568`), ⟨E⟩(3) = 1568 − 272 = 1296. « recherche » : la
  sortie est la première valeur de la boucle où ⟨C⟩ est vraie ; avant elle, ⟨C⟩ est fausse. On compare des VALEURS : toute écriture de
  ⟨C⟩ qui donne ces valeurs passe.
- **Le remplissage nœud par nœud** : les couples (valeur de la boucle et paramètres → valeur attendue) sont donnés aux compositions
  d'I5 (`compositions.composer`, 1 à 3 opérations, booléens permis ici : 20 à 60 couples séparent les prédicats) ; MBPP 754 : ⟨C⟩ =
  `A[0] == A[1] == A[2]` écrit `v[0] == v[1] == v[2]`. Pour « pli », « tous » et « comptes », la valeur intermédiaire n'est pas
  déductible de la sortie ; le trou est rempli par une petite grammaire (`EXPRESSIONS`, `PREDICATS`, `CLES`) et la boucle entière
  vérifiée contre la sortie.
- **La coopération** (décision 1) : l'ossature (par le haut) et l'itérable (un nœud, par le bas) se choisissent ensemble : le rang d'un
  couple (ossature, itérable) est le compte de ce couple dans les références d'entraînement décomposées (`boucles.rkyv`, calque
  `boucles` : un nœud composé `boucle{sorte, itérable, sortie}` par forme, compte = nombre de références), et un itérable choisi ne
  garde que les ossatures dont la règle de déduction s'applique à ses valeurs (une « filtre » exige une sortie sous-suite des tours).
- **La vérification** : chaque programme complet est criblé sur les assertions visibles (`corps.cribler`) ; seuls les verts vont au
  concours (source « boucles »), qui les départage avec les autres.

INTERFACE :
- `construire(journal=print) -> dict` : décompose les références d'entraînement (MBPP train + prompt, fabrique d'I4, corpus court de C4)
  en (ossature, itérable, sortie) et écrit `data/raisonnement/lot4/boucles.rkyv`.
- `candidats(tache, bac, k=12, appels_max=8, exclure=None) -> {"verts": [{"corps", "texte", "ossature", "iterable"}…], "essayes",
  "secondes", "deductions"}` ; `candidats_boucles(tache, bac, k)` = (corps des verts, essayés) pour `concours.rassembler`.
- `gabarit_de_boucle(code, entree) -> dict | None` : l'ossature d'une référence (pour les comptes et la mesure de la déduction).
- Ligne de commande : `python -m code_sachable.boucles construire` ; `… mesurer --cote train [--ids …]` (verts et justes au juge strict).
Option : `systeme.py lancer --concours … --boucles K`.
"""

from __future__ import annotations

import ast
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot4"
CHEMIN_BASE = DONNEES / "boucles.rkyv"
TOURS_MAX = 200
COUPLES_MAX = 40
TEMPS_COMPOSER = 1.0
NOMS_VAR = ("v", "el", "item", "elem", "x_")

# les grammaires des trous non déductibles (« pli », « tous », « comptes ») : v = la valeur de la boucle, P0, P1… les paramètres
EXPRESSIONS = ("v", "1", "v * v", "v ** 3", "v ** 4", "v ** 5", "2 * v", "(2 * v) ** 2", "(2 * v) ** 3", "(2 * v) ** 4",
               "(2 * v - 1) ** 2", "(2 * v - 1) ** 3", "(2 * v - 1) ** 4", "(2 * v + 1) ** 2", "(2 * v + 1) ** 3", "abs(v)", "int(v)",
               "len(v)", "ord(v)", "v[0]", "v[1]", "v[-1]", "1 / v", "v * P0", "v ** P0", "P0[v]", "v[0] * v[1]", "v[0] + v[1]")
PREDICATS = (None, "v % 2 == 0", "v % 2 != 0", "v > 0", "v < 0", "v >= 0", "v != 0", "v == 0", "v > P1", "v < P1", "v >= P1",
             "v <= P1", "v == P1", "v != P1", "P1 <= v <= P2", "v in P1", "v not in P1", "v.isupper()", "v.islower()", "v.isdigit()",
             "v.isalpha()", "v.isalnum()", "v.isspace()", "v in 'aeiou'", "v in 'aeiouAEIOU'", "v.lower() in 'aeiou'", "v == ' '",
             "v[0] == v[1]", "v[0] != v[1]", "v[0] > v[1]", "v[0] < v[1]", "P0[v] == v", "P0[v] != P1[v]", "P0[v] == P1[v]",
             "v % P1 == 0", "P0 % v == 0", "isinstance(v, int)", "isinstance(v, str)", "isinstance(v, tuple)",
             "not isinstance(v, tuple)", "isinstance(v, list)", "v is None")
CLES = ("v", "v[0]", "v[1]", "len(v)", "v.lower()", "str(v)", "type(v).__name__")
PLIS = ("somme", "compte", "produit", "max", "min")


# ═══════════════════════════════ 1. la décomposition des références (les comptes du calque) ═══════════════════════════════

def _forme_iterable(e: ast.expr, params: list[str]) -> str:
    """La forme abstraite d'un itérable : les paramètres → P0, P1… ; le reste des noms → N. `range(1, n + 1)` → `range(1, P0 + 1)`."""
    class R(ast.NodeTransformer):
        def visit_Name(self, n):
            if n.id in params:
                return ast.Name(id=f"P{params.index(n.id)}", ctx=n.ctx)
            if n.id in ("range", "len", "zip", "enumerate", "str", "list", "sorted", "reversed", "set"):
                return n
            return ast.Name(id="N", ctx=n.ctx)

    try:
        return ast.unparse(R().visit(ast.parse(ast.unparse(e), mode="eval").body))
    except Exception:  # noqa: BLE001
        return "?"


def gabarit_de_boucle(code: str, entree: str) -> dict | None:
    """L'ossature d'une référence dont le corps est « initialisations ; une boucle `for` ; un retour » (voir `OSSATURES` dans
    l'en-tête) : {"sorte", "iterable" (forme abstraite), "condition" (bool)} ; None sinon. MBPP train 754 → {"sorte": "filtre",
    "iterable": "zip(P0, P1, P2)", "condition": True}."""
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == entree), None)
    if f is None:
        return None
    params = [a.arg for a in f.args.args]
    corps = [s for s in f.body if not isinstance(s, (ast.Import, ast.ImportFrom))
             and not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    i = next((k for k, s in enumerate(corps) if isinstance(s, ast.For)), None)
    if i is None or any(isinstance(s, (ast.For, ast.While)) for s in corps[i + 1:]):
        return None
    b = corps[i]
    if any(isinstance(n, (ast.For, ast.While)) for s in b.body for n in ast.walk(s)):
        return None
    it = _forme_iterable(b.iter, params)
    interieur = b.body
    cond = False
    if len(interieur) == 1 and isinstance(interieur[0], ast.If) and not interieur[0].orelse:
        cond = True
        interieur = interieur[0].body
    a_return = any(isinstance(n, ast.Return) for s in b.body for n in ast.walk(s))
    if a_return:
        r = next((n for s in b.body for n in ast.walk(s) if isinstance(n, ast.Return)), None)
        sorte = "tous" if isinstance(getattr(r, "value", None), ast.Constant) and r.value.value is False else "recherche"
        return {"sorte": sorte, "iterable": it, "condition": cond}
    if len(interieur) != 1:
        return {"sorte": "autre", "iterable": it, "condition": cond}
    s = interieur[0]
    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Attribute) \
            and s.value.func.attr == "append":
        arg = s.value.args[0] if s.value.args else None
        tgt = ast.unparse(b.target)
        sorte = "filtre" if cond and arg is not None and ast.unparse(arg) == tgt else ("ajout" if not cond else "ajout filtré")
        return {"sorte": sorte, "iterable": it, "condition": cond}
    if isinstance(s, (ast.AugAssign, ast.Assign)):
        cible = s.target if isinstance(s, ast.AugAssign) else s.targets[0]
        if isinstance(cible, ast.Subscript):
            return {"sorte": "comptes", "iterable": it, "condition": cond}
        v = s.value
        if isinstance(s, ast.AugAssign) and isinstance(v, ast.Name) and v.id == ast.unparse(b.target):
            return {"sorte": "concat" if cond else "pli", "iterable": it, "condition": cond}
        if isinstance(it, str) and it.startswith("range(") and not cond:
            return {"sorte": "somme des tours", "iterable": it, "condition": cond}
        return {"sorte": "pli", "iterable": it, "condition": cond}
    return {"sorte": "autre", "iterable": it, "condition": cond}


def construire(journal=print, chemin: Path = CHEMIN_BASE) -> dict:
    """Décompose les références d'entraînement en (ossature, itérable, sortie) et range chaque forme comme nœud composé du calque
    `boucles` (compte = références) ; lien `fonction` vers chaque référence (pour la retirer quand on mesure sur MBPP train)."""
    import takalaya as tk
    from code_sachable.corps import sortes_des_tests, sources_d_entrainement
    table: dict = {}
    n = Counter()
    for source, ident, code, entree, enonce, tache in sources_d_entrainement():
        g = gabarit_de_boucle(code, entree)
        n["lues"] += 1
        if g is None:
            continue
        st = sortes_des_tests(tache) if tache is not None and tache.get("tests") else None
        cle = (g["sorte"], g["iterable"], st[1] if st else "?")
        table.setdefault(cle, []).append(ident)
        n[g["sorte"]] += 1
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:boucles")
    calque = m.create_calque(None, m.declare_type(schema, "boucles"), "boucles")
    r = {x: m.declare_role(schema, x) for x in ("sorte", "itérable", "sortie", "fonction")}
    tete = m.intern("boucle")
    notions: dict = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    for (sorte_b, it, so), ids in sorted(table.items(), key=lambda x: (-len(x[1]), x[0])):
        nd, _ = m.compound_in(calque, tete, [(r["sorte"], notion("sorte:" + sorte_b)), (r["itérable"], notion("itérable:" + it)),
                                             (r["sortie"], notion("sortie:" + so))], len(ids))
        for ident in ids:
            m.accumulate(nd, r["fonction"], notion("fonction:" + ident), 1)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    sortie = {"références lues": n["lues"], "par ossature": {k: v for k, v in n.items() if k != "lues"}, "formes": len(table),
              "plus fréquentes": [(list(k), len(v)) for k, v in sorted(table.items(), key=lambda x: -len(x[1]))[:12]]}
    journal(json.dumps(sortie, ensure_ascii=False))
    return sortie


_COMPTES: list = []


def comptes() -> dict:
    """{(sorte, itérable, sortie): (compte, fonctions)} relus du calque `boucles` une fois par processus."""
    if _COMPTES:
        return _COMPTES[0]
    out = {}
    if CHEMIN_BASE.exists():
        import takalaya as tk
        m = tk.Takalaya.load(str(CHEMIN_BASE))
        calque = next((c for c in m.root_calques() if m.name(c) == "boucles"), None)
        roles = {m.name(rl): rl for rl in m.roles()}
        if calque is not None:
            for nd in m.calque_members(calque, None):
                if m.name(m.head(nd)) != "boucle":
                    continue
                parts = {m.name(rl): (m.name(x) or ":").split(":", 1)[-1] for rl, x in m.parts(nd)}
                fonctions = tuple((m.name(c) or "").split(":", 1)[1] for c, _ in m.links(nd, roles["fonction"]))
                out[(parts.get("sorte"), parts.get("itérable"), parts.get("sortie"))] = (m.compound_count(nd) or 1, fonctions)
    _COMPTES.append(out)
    return out


def rang_appris(sorte_b: str, it: str, sortie: str, exclure: set | None) -> float:
    """Le compte (ossature, itérable) dans les références, la sortie égale comptant double ; `exclure` retire des références."""
    s = 0.0
    for (so, i, sor), (k, fs) in comptes().items():
        if so == sorte_b and i == it:
            k2 = k - (sum(1 for f in fs if f in exclure) if exclure else 0)
            s += k2 * (2.0 if sor == sortie else 1.0)
    return s


# ═══════════════════════════════ 2. les itérables et la boucle tour par tour ═══════════════════════════════

def _sorte(v) -> str:
    from code_sachable.corps import sorte
    return sorte(v)


def iterables(couples: list[tuple]) -> list[tuple[str, str]]:
    """[(texte en P0, P1…, forme abstraite)] construits d'après les sortes des paramètres du premier couple (voir l'en-tête)."""
    args = couples[0][0]
    out = []
    seqs = [i for i, a in enumerate(args) if _sorte(a) in ("list", "tuple", "str")]
    ints = [i for i, a in enumerate(args) if _sorte(a) == "int"]
    for i in seqs:
        out += [f"P{i}", f"range(len(P{i}))", f"enumerate(P{i})", f"range(len(P{i}) - 1)", f"range(1, len(P{i}))"]
        if _sorte(args[i]) == "str":
            out.append(f"P{i}.split()")
    for i in seqs:
        for j in seqs:
            if i < j:
                out.append(f"zip(P{i}, P{j})")
    if len(seqs) >= 3:
        out.append("zip(" + ", ".join(f"P{i}" for i in seqs[:3]) + ")")
    for i in ints:
        out += [f"range(1, P{i} + 1)", f"range(P{i})", f"range(P{i} + 1)", f"range(2, P{i} + 1)", f"range(1, P{i})",
                f"range(P{i} - 1, 0, -1)"]
    for i in ints:
        for j in ints:
            if i < j:
                out += [f"range(P{i}, P{j} + 1)", f"range(P{i}, P{j})"]
    return [(x, x) for x in out]


AIDE_TOURS = r'''
def __tours(it, args, n):
    env = {"P%d" % i: a for i, a in enumerate(args)}
    out = []
    for v in eval(it, {"range": range, "len": len, "zip": zip, "enumerate": enumerate}, env):
        out.append(v)
        if len(out) >= n:
            return None
    return out
'''


def tours(couples: list[tuple], its: list[str], bac) -> dict:
    """{itérable: [suite des valeurs de la boucle par couple]} (None pour un itérable qui lève ou dépasse `TOURS_MAX` tours)."""
    appels = [f"__tours({it!r}, {list(a)!r}, {TOURS_MAX})" for it in its for a, _ in couples]
    ancien = bac.delai
    try:
        bac.delai = 0.2
        r = bac.appels(AIDE_TOURS, appels, delai_programme=2.0)
    finally:
        bac.delai = ancien
    out = {}
    if isinstance(r, str):
        return out
    n = len(couples)
    for k, it in enumerate(its):
        rs = r[k * n:(k + 1) * n]
        vals = []
        for etat, texte in rs:
            if etat != "valeur" or texte == "None":
                vals = None
                break
            try:
                vals.append(ast.literal_eval(texte))
            except Exception:  # noqa: BLE001
                vals = None
                break
        if vals is not None and all(len(x) > 0 for x in vals):
            out[it] = vals
    return out


# ═══════════════════════════════ 3. la déduction des valeurs intermédiaires ═══════════════════════════════

def _sous_suite(y: list, xs: list) -> list[bool] | None:
    """L'alignement glouton de `y` comme sous-suite de `xs` : [tour gardé ?] ; None si `y` n'en est pas une."""
    out, j = [], 0
    for x in xs:
        if j < len(y) and x == y[j] and type(x) is type(y[j]):
            out.append(True)
            j += 1
        else:
            out.append(False)
    return out if j == len(y) else None


def _sous_chaine(y: str, xs: list) -> list[bool] | None:
    """Comme `_sous_suite` pour une chaîne bâtie par `acc += v` sur des morceaux de chaîne."""
    if not all(isinstance(x, str) for x in xs):
        return None
    out, p = [], 0
    for x in xs:
        if x and y.startswith(x, p):
            out.append(True)
            p += len(x)
        else:
            out.append(False)
    return out if p == len(y) else None


def deduire(sorte_b: str, couples: list[tuple], seqs: list[list]) -> list[tuple] | None:
    """Les couples ((v, *paramètres), valeur attendue du trou) que l'ossature impose tour par tour, ou None si sa règle ne s'applique
    pas à ces valeurs (voir l'en-tête)."""
    out = []
    if sorte_b == "ajout":
        for (args, y), xs in zip(couples, seqs):
            if not isinstance(y, (list, tuple)) or len(y) != len(xs):
                return None
            out += [((x, *args), yj) for x, yj in zip(xs, y)]
        return out
    if sorte_b == "filtre":
        for (args, y), xs in zip(couples, seqs):
            if not isinstance(y, (list, tuple)):
                return None
            al = _sous_suite(list(y), xs)
            if al is None:
                return None
            out += [((x, *args), g) for x, g in zip(xs, al)]
        return out if any(g for _, g in out) and not all(g for _, g in out) else None
    if sorte_b == "concat":
        for (args, y), xs in zip(couples, seqs):
            if not isinstance(y, str):
                return None
            al = _sous_chaine(y, xs)
            if al is None:
                return None
            out += [((x, *args), g) for x, g in zip(xs, al)]
        return out if any(g for _, g in out) and not all(g for _, g in out) else None
    if sorte_b == "recherche":
        for (args, y), xs in zip(couples, seqs):
            if y in xs and not isinstance(y, bool):
                j = xs.index(y)
                out += [((x, *args), False) for x in xs[:j]] + [((xs[j], *args), True)]
            else:
                out += [((x, *args), False) for x in xs]
        return out if any(g for _, g in out) else None
    if sorte_b == "somme des tours":
        # tests à n et n + 1 (le même reste des paramètres) : la valeur du tour n + 1 = y(n + 1) − y(n)
        par_reste: dict = {}
        for (args, y), xs in zip(couples, seqs):
            if not isinstance(y, (int, float)) or isinstance(y, bool) or not xs or not all(type(x) is int for x in xs):
                return None
            par_reste.setdefault(repr(args[1:]), []).append((xs, y, args))
        for groupe in par_reste.values():
            groupe.sort(key=lambda g: len(g[0]))
            for (xa, ya, aa), (xb, yb, ab) in zip(groupe, groupe[1:]):
                if len(xb) == len(xa) + 1 and xb[:-1] == xa:
                    out.append(((xb[-1], *ab), yb - ya))
            if groupe and len(groupe[0][0]) == 1:
                out.append(((groupe[0][0][0], *groupe[0][2]), groupe[0][1]))
        return out if len(out) >= 2 else None
    return None


# ═══════════════════════════════ 4. les programmes ═══════════════════════════════

def _nom_var(params: list[str]) -> str:
    return next(n for n in NOMS_VAR if n not in params)


def _expression(c, var: str, params: list[str]) -> tuple[str, list[str]] | None:
    """Le texte d'une composition (A = la valeur de la boucle, B, C… = les paramètres) écrit avec `var` et les paramètres, et ses
    imports."""
    from code_sachable.compositions import programme_de_composition
    corps = programme_de_composition(c, [var] + params)
    if not corps:
        return None
    lignes = corps.strip().splitlines()
    imports = [l.strip() for l in lignes if l.strip().startswith("import ")]
    ret = [l.strip() for l in lignes if l.strip().startswith("return ")]
    if not ret:
        return None
    return ret[0][len("return "):], imports


def _iterable_texte(it: str, params: list[str]) -> str:
    import re
    return re.sub(r"\bP(\d)\b", lambda m: params[int(m.group(1))], it)


def programme(sorte_b: str, it: str, trou: str, params: list[str], var: str, imports: list[str], sortie_type: str,
              defaut: str = "None") -> str:
    """Le corps de la boucle complète (texte à indenter sous la signature)."""
    iterable = _iterable_texte(it, params)
    tete = "".join(i + "\n" for i in imports)
    if sorte_b == "ajout":
        fin = "tuple(acc)" if sortie_type == "tuple" else "acc"
        return tete + f"acc = []\nfor {var} in {iterable}:\n    acc.append({trou})\nreturn {fin}"
    if sorte_b == "filtre":
        fin = "tuple(acc)" if sortie_type == "tuple" else "acc"
        return tete + f"acc = []\nfor {var} in {iterable}:\n    if {trou}:\n        acc.append({var})\nreturn {fin}"
    if sorte_b == "concat":
        return tete + f"acc = ''\nfor {var} in {iterable}:\n    if {trou}:\n        acc += {var}\nreturn acc"
    if sorte_b == "recherche":
        return tete + f"for {var} in {iterable}:\n    if {trou}:\n        return {var}\nreturn {defaut}"
    if sorte_b == "somme des tours":
        return tete + f"acc = 0\nfor {var} in {iterable}:\n    acc = acc + {trou}\nreturn acc"
    raise ValueError(sorte_b)


AIDE_GRAMMAIRE = r'''
__R = []
def __eg(v, b):
    if (type(v) is bool) != (type(b) is bool):
        return False
    if isinstance(b, float) or isinstance(v, float):
        try:
            return abs(v - b) <= 1e-6 * max(1.0, abs(b))
        except Exception:
            return False
    try:
        return type(v) is type(b) and v == b
    except Exception:
        return False
def __plis(seqs, ys, args_l, exprs, preds, plis):
    out = []
    E = [eval("lambda v, P0=None, P1=None, P2=None, P3=None: " + e) for e in exprs]
    C = [None if p is None else eval("lambda v, P0=None, P1=None, P2=None, P3=None: " + p) for p in preds]
    for ie, e in enumerate(E):
        for ic, c in enumerate(C):
            for pl in plis:
                ok = True
                for xs, y, a in zip(seqs, ys, args_l):
                    try:
                        vals = [e(x, *a) for x in xs if c is None or c(x, *a)]
                        if pl == "somme":
                            r = sum(vals)
                        elif pl == "compte":
                            r = len(vals)
                        elif pl == "produit":
                            r = 1
                            for z in vals:
                                r = r * z
                        elif pl == "max":
                            r = max(vals)
                        else:
                            r = min(vals)
                    except Exception:
                        ok = False
                        break
                    if not __eg(r, y):
                        ok = False
                        break
                if ok:
                    out.append((ie, ic, pl))
                    if len(out) >= 6:
                        return out
    return out
def __tous(seqs, ys, args_l, preds):
    out = []
    C = [eval("lambda v, P0=None, P1=None, P2=None, P3=None: " + p) for p in preds]
    for ic, c in enumerate(C):
        for neg in (False, True):
            ok = True
            for xs, y, a in zip(seqs, ys, args_l):
                try:
                    r = all((not c(x, *a)) if not neg else c(x, *a) for x in xs)
                except Exception:
                    ok = False
                    break
                if r is not y:
                    ok = False
                    break
            if ok:
                out.append((ic, neg))
    return out[:6]
def __comptes(seqs, ys, args_l, cles):
    out = []
    K = [eval("lambda v, P0=None, P1=None, P2=None, P3=None: " + k) for k in cles]
    for ik, k in enumerate(K):
        ok = True
        for xs, y, a in zip(seqs, ys, args_l):
            try:
                d = {}
                for x in xs:
                    kk = k(x, *a)
                    d[kk] = d.get(kk, 0) + 1
            except Exception:
                ok = False
                break
            if d != y:
                ok = False
                break
        if ok:
            out.append(ik)
    return out
'''


def _avec_params(texte: str, params: list[str], var: str) -> str:
    import re
    t = re.sub(r"\bP(\d)\b", lambda m: params[int(m.group(1))] if int(m.group(1)) < len(params) else m.group(0), texte)
    return re.sub(r"(?<![\w.'\"])v(?![\w'\"])", var, t)


def _par_grammaire(sorte_b: str, couples: list[tuple], seqs: list[list], it: str, params: list[str], var: str, bac) -> list[str]:
    """Les programmes « pli », « tous », « comptes » dont la boucle entière rend les sorties visibles (grammaires de l'en-tête)."""
    ys = [y for _, y in couples]
    args_l = [list(a) for a, _ in couples]
    n = len(params)
    exprs = [e for e in EXPRESSIONS if all(f"P{i}" not in e for i in range(n, 4))]
    preds = [p for p in PREDICATS if p is None or all(f"P{i}" not in p for i in range(n, 4))]
    iterable = _iterable_texte(it, params)
    ancien = bac.delai
    out = []
    try:
        bac.delai = 2.0
        if sorte_b == "pli":
            if not all(isinstance(y, (int, float)) and not isinstance(y, bool) for y in ys):
                return []
            r = bac.appels(AIDE_GRAMMAIRE, [f"__plis({seqs!r}, {ys!r}, {args_l!r}, {exprs!r}, {preds!r}, {list(PLIS)!r})"],
                           delai_programme=2.0)
            if isinstance(r, str) or r[0][0] != "valeur":
                return []
            for ie, ic, pl in ast.literal_eval(r[0][1]):
                e = _avec_params(exprs[ie], params, var)
                c = preds[ic]
                gen = f"{e} for {var} in {iterable}" + (f" if {_avec_params(c, params, var)}" if c else "")
                if pl == "somme":
                    out.append(f"acc = 0\nfor {var} in {iterable}:\n" + (f"    if {_avec_params(c, params, var)}:\n        acc += {e}\n"
                               if c else f"    acc += {e}\n") + "return acc")
                elif pl == "compte":
                    out.append(f"acc = 0\nfor {var} in {iterable}:\n" + (f"    if {_avec_params(c, params, var)}:\n        acc += 1\n"
                               if c else "    acc += 1\n") + "return acc")
                elif pl == "produit":
                    out.append(f"acc = 1\nfor {var} in {iterable}:\n" + (f"    if {_avec_params(c, params, var)}:\n        acc *= {e}\n"
                               if c else f"    acc *= {e}\n") + "return acc")
                else:
                    out.append(f"return {pl}(({gen}))")
        elif sorte_b == "tous":
            if not all(isinstance(y, bool) for y in ys):
                return []
            pr = [p for p in preds if p is not None]
            r = bac.appels(AIDE_GRAMMAIRE, [f"__tous({seqs!r}, {ys!r}, {args_l!r}, {pr!r})"], delai_programme=2.0)
            if isinstance(r, str) or r[0][0] != "valeur":
                return []
            for ic, neg in ast.literal_eval(r[0][1]):
                c = _avec_params(pr[ic], params, var)
                cond = f"not ({c})" if neg else c
                out.append(f"for {var} in {iterable}:\n    if {cond}:\n        return False\nreturn True")
        elif sorte_b == "comptes":
            if not all(isinstance(y, dict) for y in ys):
                return []
            r = bac.appels(AIDE_GRAMMAIRE, [f"__comptes({seqs!r}, {ys!r}, {args_l!r}, {list(CLES)!r})"], delai_programme=2.0)
            if isinstance(r, str) or r[0][0] != "valeur":
                return []
            for ik in ast.literal_eval(r[0][1]):
                k = _avec_params(CLES[ik], params, var)
                out.append(f"acc = {{}}\nfor {var} in {iterable}:\n    acc[{k}] = acc.get({k}, 0) + 1\nreturn acc")
    finally:
        bac.delai = ancien
    return out


# ═══════════════════════════════ 5. les candidats d'une tâche ═══════════════════════════════

DEDUCTIBLES = ("filtre", "ajout", "concat", "recherche", "somme des tours")
PAR_GRAMMAIRE = ("pli", "tous", "comptes")


def _sortes_compatibles(y) -> list[str]:
    s = _sorte(y)
    if s in ("list", "tuple"):
        return ["filtre", "ajout"]
    if s == "str":
        return ["concat", "recherche"]
    if s == "bool":
        return ["tous"]
    if s in ("int", "float"):
        return ["somme des tours", "pli", "recherche"]
    if s == "dict":
        return ["comptes"]
    return []


def _defaut(ys: list) -> str:
    s = {_sorte(y) for y in ys}
    if s <= {"int"}:
        return "-1"
    if s <= {"str"}:
        return "''"
    return "None"


def candidats(tache: dict, bac, k: int = 12, appels_max: int = 8, exclure: set | None = None) -> dict:
    """Les boucles vertes d'une tâche (voir l'en-tête)."""
    from code_sachable.compositions import composer, constantes_de_l_enonce, question_de_la_tache
    from code_sachable.corps import cribler
    t0 = time.perf_counter()
    vide = {"verts": [], "essayes": 0, "secondes": 0.0, "deductions": 0}
    params = [p.lstrip("*") for p in tache["parametres"]]
    if any(p.startswith("*") for p in tache["parametres"]):
        return vide
    q = question_de_la_tache(tache, entrees_sup=0)
    if q is None or len(q["couples"][0][0]) != len(params):
        return vide
    couples = q["couples"]
    sortie = _sorte(couples[0][1])
    sortes_b = _sortes_compatibles(couples[0][1])
    if not sortes_b:
        return vide
    its = iterables(couples)
    seqs_par_it = tours(couples, [x for x, _ in its], bac)
    var = _nom_var(params)
    cst = constantes_de_l_enonce(tache.get("enonce", "")) + MOTS_NOMBRES_DE(tache.get("enonce", ""))
    # la coopération : les couples (ossature, itérable) rangés par leur compte dans les références, la règle de déduction filtrant
    essais = []
    for sb in sortes_b:
        for it, forme in its:
            if it not in seqs_par_it:
                continue
            essais.append((rang_appris(sb, forme, sortie, exclure), sb, it))
    essais.sort(key=lambda x: (-x[0], DEDUCTIBLES.index(x[1]) if x[1] in DEDUCTIBLES else 9, x[2]))
    programmes, infos = [], []
    appels = 0
    deductions = 0
    for score, sb, it in essais:
        seqs = seqs_par_it[it]
        if sb in DEDUCTIBLES:
            d = deduire(sb, couples, seqs)
            if d is None:
                continue
            deductions += 1
            if appels >= appels_max:
                continue
            appels += 1
            bool_ok = sb in ("filtre", "concat", "recherche")
            cs = composer(d[:COUPLES_MAX], k=4, constantes=cst, bac=bac, temps=TEMPS_COMPOSER, bool_ok=bool_ok)
            for c in cs:
                x = _expression(c, var, params)
                if x is None or f".index({var})" in x[0]:
                    # `P.index(v)` retrouve la position de la PREMIÈRE occurrence de v : une coïncidence sur les tests sans doublon,
                    # là où `enumerate` ou `zip` donnent la position du tour (MBPP train 682 : `v * nums2[nums1.index(v)]`)
                    continue
                prog = programme(sb, it, x[0], params, var, x[1], sortie, _defaut([y for _, y in couples]))
                programmes.append(prog)
                infos.append((sb, it, x[0]))
        else:
            if appels >= appels_max:
                continue
            appels += 1
            for prog in _par_grammaire(sb, couples, seqs, it, params, var, bac):
                programmes.append(prog)
                infos.append((sb, it, ""))
        if len(programmes) >= 4 * k:
            break
    vus, uniques = set(), []
    for p, i in zip(programmes, infos):
        if p not in vus:
            vus.add(p)
            uniques.append((p, i))
    ok = cribler(tache, [p for p, _ in uniques], bac) if uniques else []
    verts = [{"corps": "".join("    " + l + "\n" for l in p.splitlines()), "texte": p, "ossature": i[0], "iterable": i[1]}
             for (p, i), v in zip(uniques, ok) if v][:k]
    return {"verts": verts, "essayes": len(uniques), "secondes": round(time.perf_counter() - t0, 2), "deductions": deductions}


def MOTS_NOMBRES_DE(enonce: str) -> list[str]:
    """Les nombres écrits en mots dans l'énoncé (« fourth power » → '4', « cube » → '3') : des constantes de l'énoncé."""
    import re
    table = {"square": "2", "squares": "2", "cube": "3", "cubes": "3", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",
             "three": "3", "four": "4", "five": "5", "ten": "10", "hundred": "100"}
    out = []
    for m in re.findall(r"[a-z]+", (enonce or "").lower()):
        if m in table and table[m] not in out:
            out.append(table[m])
    return out


def candidats_boucles(tache: dict, bac, k: int = 12, exclure: set | None = None) -> tuple[list[str], int]:
    """(corps des boucles vertes, programmes criblés) : l'interface de `concours.rassembler` (source « boucles »)."""
    r = candidats(tache, bac, k=k, exclure=exclure)
    return [v["corps"] for v in r["verts"]], r["essayes"]


# ═══════════════════════════════ 6. la mesure de développement (MBPP train et validation) ═══════════════════════════════

def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.recherche_valeurs import _borner_memoire, _taches
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.corps import programme_de
    from code_sachable.juge_strict import juger_strict, lire_oracle
    ts = _taches("mbpp-full", a["cote"], None, a.get("ids"))
    oracle = lire_oracle("mbpp-full")
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for i, t in enumerate(ts):
            if i % ouvriers != rang:
                continue
            try:
                r = candidats(t, bac, k=a["k"], exclure={t["id"]})
            except Exception as x:  # noqa: BLE001
                f.write(json.dumps({"id": t["id"], "erreur": f"{type(x).__name__}: {x}"[:200]}, ensure_ascii=False) + "\n")
                continue
            for v in r["verts"][:3]:
                try:
                    v["juste_strict"] = bool(juger_strict(t, programme_de(t, v["texte"]), bac, oracle[t["id"]])["juste_strict"]) \
                        if t["id"] in oracle else None
                except Exception:  # noqa: BLE001
                    v["juste_strict"] = None
            f.write(json.dumps({"id": t["id"], "verts": r["verts"][:3], "n_verts": len(r["verts"]), "essayes": r["essayes"],
                                "deductions": r["deductions"], "secondes": r["secondes"]}, ensure_ascii=False) + "\n")
            f.flush()


def mesurer(a: dict) -> dict:
    import multiprocessing as mp
    if a["cote"] == "test":
        raise ValueError("pas de mesure sur MBPP test (règle de la passe unique)")
    nom = a.get("sortie") or f"boucles-{a['cote']}"
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        ch = str(DONNEES / f"{nom}.part{r}.jsonl")
        chemins.append(ch)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, ch))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda r: r["id"])
    with (DONNEES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in lignes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    secs = sorted(r.get("secondes", 0) for r in lignes)
    b = {"tâches": len(lignes), "erreurs": sum("erreur" in r for r in lignes), "avec un vert": sum(1 for r in lignes if r.get("verts")),
         "premier vert juste strict": sum(1 for r in lignes if r.get("verts") and r["verts"][0].get("juste_strict")),
         "un juste parmi les 3 premiers": sum(1 for r in lignes if any(v.get("juste_strict") for v in r.get("verts") or [])),
         "avec une déduction": sum(1 for r in lignes if r.get("deductions")),
         "secondes (médiane)": secs[len(secs) // 2] if secs else 0, "secondes (total)": round(sum(secs))}
    (DONNEES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps(b, ensure_ascii=False))
    return b


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("construire")
    m = sous.add_parser("mesurer")
    m.add_argument("--cote", default="train")
    m.add_argument("--ids", default=None)
    m.add_argument("--k", type=int, default=12)
    m.add_argument("--ouvriers", type=int, default=2)
    m.add_argument("--sortie", default=None)
    a = vars(p.parse_args())
    if a["commande"] == "construire":
        construire()
    else:
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        mesurer(a)


if __name__ == "__main__":
    main()
