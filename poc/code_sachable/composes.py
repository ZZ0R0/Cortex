"""Lot 2 de PLAN-RAISONNEMENT, point 4 : les compositions par les NŒUDS COMPOSÉS de takalaya (décision 3 de l'utilisateur, 3 novembre
2026 vers 20 h 45 : « un composé est un seul nœud, donc un assemblage complexe se choisit en un seul pas ; ses feuilles se remplissent
ensuite »).

À quoi ça sert : les compositions d'I5 (`compositions.py`) montent pas à pas, au plus 3 opérations (4 par la rencontre au milieu), avec un
petit ensemble fixé de fonctions de compréhension. Beaucoup de corps de MBPP sont une expression plus longue mais FRÉQUENTE dans le code
déjà écrit : `sum(x for x in A if x % 2 == 0)`, `''.join(sorted(A))`, `[x for x in A if x not in B]`, `len(set(A)) == len(A)`. Ce module
range ces expressions, vues dans les fonctions côté entraînement, comme nœuds composés d'un calque de takalaya, et les propose à une tâche
en un seul pas : un composé choisi = un pas, quel que soit son nombre d'opérations ; ses feuilles (les entrées A, B…) se remplissent par
les paramètres de la tâche.

Définitions, sur un cas réel.
- **Un gabarit composé** : une expression d'une fonction d'entraînement dont tous les noms libres sont des paramètres de la fonction, des
  natifs purs (`len`, `sorted`, `sum`…) ou des modules de la bibliothèque standard (`math`, `re`, `collections`…), et qui contient au
  moins une opération. Les paramètres sont renommés A, B, C dans l'ordre où l'expression les lit ; les variables liées dans l'expression
  (compréhension, lambda) sont renommées x, y, z. Exemple : MBPP train `def sum_even(nums): return sum(n for n in nums if n % 2 == 0)`
  donne le gabarit `sum((x for x in A if x % 2 == 0))` (et ses sous-expressions closes : `x % 2 == 0` n'est PAS close — elle lit x,
  lié plus haut — donc n'est pas un gabarit). Son **compte** = nombre de fonctions distinctes où il apparaît ; ses **mots** = les mots
  des noms de ces fonctions (`sum`, `even`), comptés.
- **Les sources** (toutes côté entraînement) : les références de MBPP train et prompt (382), les 12 000 fonctions courtes du corpus de C4
  (`connaissance/c4/taches-corpus-court.jsonl`, lues par C4 dans les bases `code-*.rkyv` de takalaya, côté train de P3), les fonctions
  du corpus de la fabrique d'I4 (`raisonnement/i4-fabrique/taches-corpus-*.jsonl.gz`, côté train). Jamais MBPP validation ni test, ni
  HumanEval.
- **Le calque** : la base `poc/data/raisonnement/lot2/composes.rkyv`, calque `composés` ; un gabarit = un nœud composé
  `composé{forme: forme:<texte>}` de compte = son compte, avec les liens comptés `mot` (→ `mot:<w>`), `source` (→ `source:mbpp` |
  `source:corpus` | `source:fabrique`), `arité` (→ `arité:<k>`), `coût` (→ `coût:<n>`, nombre d'opérations au sens de
  `compositions.nombre_d_operations`), `ordre` (→ `ordre:<motif>`, l'ordre dans lequel les fonctions lisent leurs paramètres rapporté à
  la signature, `ordre_de_lecture` : « 01 » pour `[x for x in a if x in b]` dans `intersection(a, b)`). Les EFFETS d'un composé exécuté sur les tâches d'entraînement où il est vert et juste (MBPP train)
  se rangent sur le composé : un lien `vert_juste` vers `tâche:<id>`.
- **Proposer à une tâche** (`candidats_composes`) : chaque gabarit d'arité ≤ nombre de paramètres reçoit chaque affectation injective de
  ses entrées A, B… aux paramètres (MBPP 249, `intersection_array(array_nums1, array_nums2)`, gabarit `[x for x in A if x in B]` →
  `[x for x in array_nums1 if x in array_nums2]` et `[x for x in array_nums2 if x in array_nums1]`) ; toutes les instances sont
  exécutées dans le bac (un appel par instance, 50 ms au plus chacun) sur les entrées des assertions visibles ; celles qui rendent les
  trois sorties attendues sont rangées par (paramètres laissés de côté, mots de la tâche partagés avec les mots du composé, compte, coût).

Pourquoi pas les formes D138 (`form_key`, `nodes_of_form`) directement : la forme d'un composé de `code-*.rkyv` abstrait toutes ses
feuilles, noms appelés compris (`sorted(set(a))` et `list(map(b))` ont la même forme : appel d'un nom sur un appel d'un nom sur un nom), et
une compréhension est un calque dont la forme ne lit pas le contenu (`[x for x in a if x in b]` et `[f(y) for y in a]` ont la même
forme). Une forme D138 ne s'instancie donc pas en expression exécutable ; les textes sont lus par la source des fonctions (D161,
`source_of` / `Archive.source`, déjà fait par C4 pour le jeu court), et les gabarits sont rangés comme composés d'un calque à nous (noté
« à takalaya » au rapport du lot 2).

INTERFACE :
- `construire(journal=print) -> dict` : extrait les gabarits et écrit `composes.rkyv` (une fois ; ~1 min).
- `gabarits() -> list[Gabarit]` : relit le calque (une fois par processus) ; vide si la base n'existe pas.
- `candidats_composes(tache, bac, k=10, temps=3.0) -> list[dict]` : les k meilleures instances exactes sur les assertions visibles,
  chacune {"texte" (en A, B…), "expression" (avec les paramètres), "corps" (`    return …\\n`, imports compris), "compte", "mots",
  "cout", "gabarit"}.
- Ligne de commande : `python -m code_sachable.composes construire` ; `… essayer --ids mbpp/514,…` (une fumée, sans juge).
"""

from __future__ import annotations

import ast
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import permutations
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot2"
CHEMIN_BASE = DONNEES / "composes.rkyv"
# la même base SANS les références de MBPP train : pour régler le concours SUR MBPP train sans que le calque contienne la référence de
# la tâche (fuite) ; `utiliser_base(CHEMIN_SANS_MBPP)` la rend active dans un processus
CHEMIN_SANS_MBPP = DONNEES / "composes-sans-mbpp.rkyv"
# lot 3 : la base SANS les fonctions de la fabrique d'I4 (ni celles du corpus de C4 qui ont le même code qu'une fonction de la fabrique) :
# pour collecter le concours SUR les tâches de la fabrique sans que le calque contienne leur référence
CHEMIN_SANS_FABRIQUE = RACINE_POC / "data" / "raisonnement" / "lot3" / "composes-sans-fabrique.rkyv"
BASE_ACTIVE = [CHEMIN_BASE]


def utiliser_base(chemin: Path) -> None:
    """Rend `chemin` la base lue par `gabarits()` dans ce processus (et oublie la table déjà lue)."""
    BASE_ACTIVE[0] = Path(chemin)
    _GABARITS.clear()
COURT = RACINE_POC / "data" / "connaissance" / "c4" / "taches-corpus-court.jsonl"
FABRIQUE = RACINE_POC / "data" / "raisonnement" / "i4-fabrique"

NATIFS_PURS = frozenset(("abs", "all", "any", "bin", "bool", "chr", "dict", "divmod", "enumerate", "filter", "float", "frozenset", "hex",
                         "int", "isinstance", "len", "list", "map", "max", "min", "oct", "ord", "pow", "range", "reversed", "round",
                         "set", "sorted", "str", "sum", "tuple", "zip", "True", "False", "None", "type"))
MODULES = frozenset(("math", "re", "collections", "heapq", "itertools", "functools", "operator", "string", "statistics", "bisect"))
LIES = ("x", "y", "z", "w", "u", "t")
OPERATIONS_MAX = 10           # au-delà, l'expression n'est pas gardée comme gabarit
TEXTE_MAX = 140
COMPTE_MIN = 2                # un gabarit du corpus doit revenir dans au moins 2 fonctions (1 suffit pour MBPP train)
ARITE_MAX = 3
INSTANCES_MAX = 40_000        # instances exécutées au plus par tâche
DELAI_INSTANCE = 0.05         # secondes par instance dans le bac
MOTS_VIDES = frozenset(("the", "and", "for", "with", "from", "into", "that", "this", "write", "function", "python", "given", "find",
                        "get", "check", "whether", "using", "list", "number", "numbers", "string", "strings", "of", "to", "in", "a",
                        "an", "is", "or", "by", "on", "all", "two", "its", "are", "be", "which", "element", "elements", "value",
                        "values", "return", "returns", "program", "if", "not", "it", "as", "at", "array", "tuple", "tuples"))


@dataclass
class Gabarit:
    """Un composé du calque `composés` : `texte` en A, B… (`sum((x for x in A if x % 2 == 0))`), `arite`, `compte`, `mots`
    {mot: compte}, `cout` (opérations), `sources` {source: compte}, `modules` (à importer), `noeud` (id takalaya)."""
    texte: str
    arite: int
    compte: int
    cout: int
    mots: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    modules: tuple = ()
    noeud: int = 0
    ordres: dict = field(default_factory=dict)   # {motif d'ordre de lecture : fonctions} (`ordre_de_lecture`)


# ═══════════════════════════════ 1. l'extraction des gabarits ═══════════════════════════════

def mots_d_un_nom(nom: str) -> list[str]:
    """Les mots d'un nom de fonction en minuscules (`sum_even` → sum, even ; `getMaxValue` → get, max, value), sans les mots vides."""
    morceaux = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", nom or "")
    return [m.lower() for m in morceaux if len(m) >= 3 and m.lower() not in MOTS_VIDES]


def mots_de_la_tache(tache: dict) -> set[str]:
    """Les mots d'une tâche : son nom d'entrée et les mots de l'énoncé (≥ 3 lettres, hors mots vides), en minuscules ; les pluriels en
    « s » donnent aussi leur singulier. MBPP 249 « find the intersection of two arrays using lambda function », `intersection_array` →
    {intersection, lambda}."""
    ms = set(mots_d_un_nom(tache.get("entree", "")))
    ms |= {m for m in re.findall(r"[a-z]+", (tache.get("enonce") or "").lower()) if len(m) >= 3 and m not in MOTS_VIDES}
    ms |= {m[:-1] for m in ms if m.endswith("s") and len(m) > 3}
    return ms


class _Renommer(ast.NodeTransformer):
    """Les paramètres → A, B, C dans l'ordre de lecture ; les variables liées (compréhension, lambda) → x, y, z dans l'ordre de liaison."""

    def __init__(self, params: dict, lies: dict):
        self.params, self.lies = params, lies

    def visit_Name(self, n):
        if n.id in self.lies:
            return ast.copy_location(ast.Name(id=self.lies[n.id], ctx=n.ctx), n)
        if n.id in self.params:
            return ast.copy_location(ast.Name(id=self.params[n.id], ctx=n.ctx), n)
        return n

    def visit_arg(self, a):
        if a.arg in self.lies:
            a.arg = self.lies[a.arg]
        return a


def _noms_lies(e: ast.AST) -> list[str]:
    """Les noms liés DANS l'expression (cibles de compréhension, arguments de lambda), dans l'ordre du texte."""
    out = []
    for n in ast.walk(e):
        if isinstance(n, ast.comprehension):
            for c in ast.walk(n.target):
                if isinstance(c, ast.Name) and c.id not in out:
                    out.append(c.id)
        elif isinstance(n, ast.Lambda):
            for a in n.args.args:
                if a.arg not in out:
                    out.append(a.arg)
        elif isinstance(n, ast.NamedExpr):
            return ["⊥"]                      # une affectation dans l'expression : pas un gabarit
    return out


def gabarit_d_expression(e: ast.expr, params: list[str]) -> tuple[str, int, tuple] | None:
    """(texte en A, B…, arité, modules) d'une expression close sur les paramètres, ou None. Exemple : `sum(n for n in nums if n % 2 ==
    0)` avec params `['nums']` → (`sum((x for x in A if x % 2 == 0))`, 1, ())."""
    from code_sachable.compositions import nombre_d_operations
    if isinstance(e, (ast.Name, ast.Constant, ast.Starred, ast.Slice)) or isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name):
        return None
    if isinstance(e, (ast.Await, ast.Yield, ast.YieldFrom, ast.JoinedStr, ast.FormattedValue)):
        return None
    lies = _noms_lies(e)
    if "⊥" in lies or len(lies) > len(LIES):
        return None
    libres = []
    modules = set()
    for n in sorted((n for n in ast.walk(e) if isinstance(n, ast.Name)), key=lambda n: (n.lineno, n.col_offset)):
        if n.id in lies:
            continue
        if not isinstance(n.ctx, ast.Load):
            return None
        if n.id in params:
            if n.id not in libres:
                libres.append(n.id)
        elif n.id in MODULES:
            modules.add(n.id)
        elif n.id not in NATIFS_PURS:
            return None
    if not libres or len(libres) > ARITE_MAX:
        return None
    for n in ast.walk(e):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in (
                "sort", "append", "extend", "insert", "remove", "reverse", "clear", "update", "add", "discard", "pop",
                "setdefault", "popitem", "heappush", "heapify", "heappop"):
            return None                    # une méthode qui modifie son receveur
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("map", "filter", "zip", "reversed",
                                                                                      "enumerate") and n is e:
            return None                    # un itérateur rendu tel quel n'est jamais égal à une liste écrite
    ops = nombre_d_operations(e)
    if ops < 1 or ops > OPERATIONS_MAX:
        return None
    try:
        e2 = _Renommer({p: "ABCDEFGH"[i] for i, p in enumerate(libres)}, {l: LIES[i] for i, l in enumerate(lies)}).visit(
            ast.parse(ast.unparse(e), mode="eval").body)
        texte = ast.unparse(e2)
        ast.parse(texte, mode="eval")
    except Exception:  # noqa: BLE001 — une sous-expression qui ne s'écrit pas seule (`(:, ::2)`, un indice multiple)
        return None
    if len(texte) > TEXTE_MAX:
        return None
    return texte, len(libres), tuple(sorted(modules))


def ordre_de_lecture(e: ast.expr, params: list[str]) -> str:
    """Le motif d'ordre dans lequel l'expression lit ses paramètres, rapporté à la signature : « 01 » quand l'entrée A (la première lue)
    est avant B dans la signature, « 10 » sinon ; « 0 » pour une entrée. MBPP 249, `def intersection_array(array_nums1, array_nums2)` :
    `[x for x in array_nums2 if x in array_nums1]` → « 10 » ; le corpus (`intersection(a, b)`, `list_intersection(l1, l2)` de la
    fabrique) écrit `[x for x in a if x in b]` → « 01 »."""
    lus = []
    for n in sorted((n for n in ast.walk(e) if isinstance(n, ast.Name) and n.id in params), key=lambda n: (n.lineno, n.col_offset)):
        if n.id not in lus:
            lus.append(n.id)
    rangs = [params.index(x) for x in lus]
    ordre = sorted(range(len(rangs)), key=lambda i: rangs[i])
    motif = [0] * len(rangs)
    for place, i in enumerate(ordre):
        motif[i] = place
    return "".join(str(m) for m in motif)


def gabarits_d_une_fonction(code: str, entree: str | None, ordres: dict | None = None) -> set[tuple[str, int, tuple]]:
    """Les gabarits d'une fonction (toutes ses sous-expressions closes sur ses paramètres), sans doublon."""
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return set()
    out = set()
    for f in ast.walk(arbre):
        if not isinstance(f, ast.FunctionDef) or (entree and f.name != entree):
            continue
        params = [a.arg for a in f.args.posonlyargs + f.args.args + f.args.kwonlyargs]
        if f.args.vararg:
            params.append(f.args.vararg.arg)
        # un paramètre réaffecté dans le corps n'est plus l'entrée : ses lectures après l'affectation ne disent rien de l'entrée
        reaffectes = {c.id for st in ast.walk(f) for c in (st.targets if isinstance(st, ast.Assign) else
                                                           [st.target] if isinstance(st, (ast.AugAssign, ast.AnnAssign, ast.For))
                                                           else []) for c in ast.walk(c) if isinstance(c, ast.Name)}
        params = [p for p in params if p not in reaffectes and p != "self"]
        if not params:
            continue
        for st in f.body:
            for n in ast.walk(st):
                if isinstance(n, ast.expr) and not isinstance(n, (ast.Name, ast.Constant)):
                    g = gabarit_d_expression(n, params)
                    if g:
                        out.add(g)
                        if ordres is not None:
                            ordres.setdefault(g[0], set()).add(ordre_de_lecture(n, params))
        break
    return out


def _sources_d_entrainement():
    """(source, identifiant, code, entrée) de chaque fonction côté entraînement."""
    from code_sachable.recherche_valeurs import _taches
    for cote in ("train", "prompt"):
        for t in _taches("mbpp-full", cote, None):
            yield "mbpp", t["id"], t["code"], t["entree"]
    if COURT.exists():
        for l in COURT.open(encoding="utf-8"):
            t = json.loads(l)
            if t.get("cote", "train") == "train":
                yield "corpus", t["id"], t["code"], t["entree"]
    vus = set()
    for ch in sorted(FABRIQUE.glob("taches-corpus-*.jsonl.gz")):
        with gzip.open(ch, "rt", encoding="utf-8") as f:
            for l in f:
                t = json.loads(l)
                cle = (t.get("chemin"), t["entree"], t["code"])
                if t.get("cote", "train") != "train" or cle in vus:
                    continue
                vus.add(cle)
                yield "fabrique", t["id"], t["code"], t["entree"]


def cle_de_code(code: str, entree: str | None) -> str | None:
    """Le texte de la fonction `entree` sans sa docstring (lot 3) : deux copies d'une même fonction (une dans le corpus de C4, une dans la
    fabrique d'I4) ont la même clé."""
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    for f in ast.walk(arbre):
        if isinstance(f, ast.FunctionDef) and (entree is None or f.name == entree):
            corps = list(f.body)
            if corps and isinstance(corps[0], ast.Expr) and isinstance(getattr(corps[0], "value", None), ast.Constant) \
                    and isinstance(corps[0].value.value, str):
                corps = corps[1:]
            try:
                return f.name + "|" + "\n".join(ast.unparse(st) for st in corps)
            except Exception:  # noqa: BLE001
                return None
    return None


def cles_de_la_fabrique() -> set[str]:
    """Les clés (`cle_de_code`) de toutes les fonctions du corpus de la fabrique d'I4."""
    out = set()
    for ch in sorted(FABRIQUE.glob("taches-corpus-*.jsonl.gz")):
        with gzip.open(ch, "rt", encoding="utf-8") as f:
            for l in f:
                t = json.loads(l)
                k = cle_de_code(t["code"], t["entree"])
                if k:
                    out.add(k)
    return out


def extraire(journal=print, sources: tuple = ("mbpp", "corpus", "fabrique"), exclure: set | None = None) -> dict:
    """{texte: {"arite", "modules", "fonctions" (ensemble d'empreintes), "mots": Counter, "sources": Counter}} sur toutes les sources.
    `exclure` (lot 3) : les clés `cle_de_code` des fonctions à ne pas lire (None : aucune, le comportement du lot 2)."""
    from code_sachable.compositions import nombre_d_operations
    table: dict = {}
    n_f = Counter()
    n_exclues = 0
    for source, ident, code, entree in _sources_d_entrainement():
        if source not in sources:
            continue
        if exclure and cle_de_code(code, entree) in exclure:
            n_exclues += 1
            continue
        ordres_f: dict = {}
        gs = gabarits_d_une_fonction(code, entree, ordres_f)
        n_f[source] += 1
        cle_f = hash(code)
        mots = mots_d_un_nom(entree)
        for texte, arite, modules in gs:
            d = table.setdefault(texte, {"arite": arite, "modules": modules, "fonctions": set(), "mots": Counter(),
                                         "sources": Counter(), "ordres": Counter()})
            if cle_f in d["fonctions"]:
                continue
            d["fonctions"].add(cle_f)
            d["ordres"].update(ordres_f.get(texte, ()))
            d["mots"].update(mots)
            d["sources"][source] += 1
    garde = {t: d for t, d in table.items() if len(d["fonctions"]) >= COMPTE_MIN or d["sources"].get("mbpp")}
    for t, d in garde.items():
        d["cout"] = nombre_d_operations(ast.parse(t, mode="eval"))
    journal(f"fonctions lues {dict(n_f)} ; exclues {n_exclues} ; gabarits vus {len(table)}, gardés {len(garde)}")
    return garde


def construire(journal=print, chemin: Path = CHEMIN_BASE, sources: tuple = ("mbpp", "corpus", "fabrique"),
               exclure: set | None = None) -> dict:
    """Extrait les gabarits et les range comme nœuds composés du calque `composés` (voir l'en-tête) ; écrit `composes.rkyv`."""
    import takalaya as tk
    table = extraire(journal, sources, exclure)
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:composés")
    calque = m.create_calque(None, m.declare_type(schema, "composés"), "composés")
    r = {x: m.declare_role(schema, x) for x in ("forme", "mot", "source", "arité", "coût", "module", "vert_juste", "ordre")}
    tete = m.intern("composé")
    notions: dict = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    for texte in sorted(table, key=lambda t: (-len(table[t]["fonctions"]), t)):
        d = table[texte]
        n, _ = m.compound_in(calque, tete, [(r["forme"], notion("forme:" + texte))], len(d["fonctions"]))
        m.accumulate(n, r["arité"], notion(f"arité:{d['arite']}"), 1)
        m.accumulate(n, r["coût"], notion(f"coût:{d['cout']}"), 1)
        for mod in d["modules"]:
            m.accumulate(n, r["module"], notion("module:" + mod), 1)
        for w, c in d["mots"].items():
            m.accumulate(n, r["mot"], notion("mot:" + w), c)
        for s, c in d["sources"].items():
            m.accumulate(n, r["source"], notion("source:" + s), c)
        for o, c in d["ordres"].items():
            m.accumulate(n, r["ordre"], notion("ordre:" + o), c)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    plus = sorted(table, key=lambda t: -len(table[t]["fonctions"]))[:15]
    sortie = {"gabarits": len(table), "par arité": dict(Counter(d["arite"] for d in table.values())),
              "par coût": dict(sorted(Counter(d["cout"] for d in table.values()).items())),
              "plus fréquents": [(t, len(table[t]["fonctions"])) for t in plus]}
    journal(json.dumps(sortie, ensure_ascii=False))
    return sortie


_GABARITS: list = []


def gabarits(chemin: Path | None = None) -> list[Gabarit]:
    """Les composés du calque `composés`, relus dans takalaya une fois par processus (rangés par compte décroissant)."""
    if _GABARITS:
        return _GABARITS[0]
    chemin = Path(chemin or BASE_ACTIVE[0])
    out: list[Gabarit] = []
    if chemin.exists():
        import takalaya as tk
        m = tk.Takalaya.load(str(chemin))
        calque = next((c for c in m.root_calques() if m.name(c) == "composés"), None)
        roles = {m.name(rl): rl for rl in m.roles()}
        if calque is not None:
            for n in m.calque_members(calque, None):
                if m.name(m.head(n)) != "composé":
                    continue
                parts = {m.name(rl): x for rl, x in m.parts(n)}
                if "forme" not in parts:
                    continue
                liens = defaultdict(dict)
                for nom_r in ("arité", "coût", "mot", "source", "module", "ordre"):
                    if nom_r not in roles:
                        continue
                    for cible, compte in m.links(n, roles[nom_r]):
                        texte_c = m.name(cible) or ""
                        if ":" in texte_c:
                            liens[nom_r][texte_c.split(":", 1)[1]] = compte
                g = Gabarit(texte=m.name(parts["forme"]).split(":", 1)[1],
                            arite=int(next(iter(liens["arité"]), "1")), compte=m.compound_count(n) or 1,
                            cout=int(next(iter(liens["coût"]), "1")), mots=dict(liens["mot"]), sources=dict(liens["source"]),
                            modules=tuple(sorted(liens["module"])), noeud=n, ordres=dict(liens["ordre"]))
                out.append(g)
    out.sort(key=lambda g: (-g.compte, g.cout, g.texte))
    _GABARITS.append(out)
    return out


# ═══════════════════════════════ 2. proposer à une tâche ═══════════════════════════════

AIDE_BAC = r'''
import math, re, collections, heapq, itertools, functools, operator, string, statistics, bisect
__V = []
__T = []
__F = []

def __eg(v, b):
    if (type(v) is bool) != (type(b) is bool):
        return False
    if isinstance(b, (list, tuple, str, dict, set)) and type(v) is not type(b):
        return False
    if isinstance(b, float) or isinstance(v, float):
        try:
            return abs(v - b) <= 1e-6 * max(1.0, abs(b))
        except Exception:
            return False
    try:
        return bool(v == b)
    except Exception:
        return False

def __prepa(V, T, textes):
    __V[:] = V
    __T[:] = T
    __F[:] = []
    for t in textes:
        try:
            __F.append(eval("lambda A=None, B=None, C=None: " + t))
        except Exception:
            __F.append(None)
    return len(__F)

def __essai(i, perm):
    f = __F[i]
    if f is None:
        return False
    for e, s in zip(__V, __T):
        a = [e[j] for j in perm]
        try:
            v = f(*a)
        except Exception:
            return False
        if not __eg(v, s):
            return False
    return True
'''


def _assignations(arite: int, npar: int) -> list[tuple[int, ...]]:
    return list(permutations(range(npar), arite))


def expression_pour_la_tache(texte: str, perm: tuple, params: list[str]) -> str | None:
    """Le gabarit avec ses entrées remplacées par les paramètres (A → params[perm[0]]…) ; les variables liées renommées si un paramètre
    porte leur nom. Exemple : `[x for x in A if x in B]`, perm (1, 0), params [`a1`, `a2`] → `[x for x in a2 if x in a1]`."""
    noms = [p.lstrip("*") for p in params]
    try:
        e = ast.parse(texte, mode="eval").body
    except SyntaxError:
        return None
    lies = {n for n in LIES if any(isinstance(x, ast.Name) and x.id == n for x in ast.walk(e))}
    libres = [m for m in ("x_", "y_", "z_", "el", "item", "val", "w_", "u_", "t_") if m not in noms]
    renom = {}
    for l in sorted(lies):
        if l in noms:
            renom[l] = libres.pop(0)
    carte = {"ABC"[i]: noms[perm[i]] for i in range(len(perm))}

    class R(ast.NodeTransformer):
        def visit_Name(self, n):
            if n.id in renom:
                n.id = renom[n.id]
            elif n.id in carte:
                n.id = carte[n.id]
            return n

        def visit_arg(self, a):
            if a.arg in renom:
                a.arg = renom[a.arg]
            return a

    try:
        return ast.unparse(R().visit(e))
    except Exception:  # noqa: BLE001
        return None


def candidats_composes(tache: dict, bac, k: int = 10, temps: float = 3.0, journal=None) -> list[dict]:
    """Les k meilleures instances de composés exactes sur les assertions visibles de la tâche (voir l'en-tête). Rien quand les sorties
    attendues sont toutes booléennes (trois booléens ne choisissent pas une expression : comme les compositions d'I5)."""
    import time as _t
    from code_sachable.compositions import _parametres, question_de_la_tache
    gs = gabarits()
    if not gs:
        return []
    q = question_de_la_tache(tache, entrees_sup=0)
    if q is None or all(isinstance(s, bool) for _, s in q["couples"]):
        return []
    params = _parametres(tache)
    if any(p.startswith("*") for p in params):
        return []
    noms = [p.lstrip("*") for p in params]
    npar = len(q["couples"][0][0])
    if npar != len(noms):
        return []
    mots = mots_de_la_tache(tache)
    instances = []
    textes = []
    for i, g in enumerate(gs):
        if g.arite > npar or any(m in noms for m in g.modules):
            continue
        textes.append(g.texte)
        for perm in _assignations(g.arite, npar):
            instances.append((len(textes) - 1, perm, g))
            if len(instances) >= INSTANCES_MAX:
                break
        if len(instances) >= INSTANCES_MAX:
            break
    V = [list(e) for e, _ in q["couples"]]
    T = [s for _, s in q["couples"]]
    programme = AIDE_BAC + f"\n__prepa({V!r}, {T!r}, {textes!r})\n"
    ancien = bac.delai
    t0 = _t.perf_counter()
    exactes = []
    try:
        bac.delai = DELAI_INSTANCE
        PAS = 4000
        for d in range(0, len(instances), PAS):
            if _t.perf_counter() - t0 > temps:
                break
            lot = instances[d:d + PAS]
            r = bac.appels(programme, [f"__essai({j}, {perm!r})" for j, perm, _ in lot], delai_programme=5.0)
            if isinstance(r, str):
                break
            for (j, perm, g), (etat, texte) in zip(lot, r):
                if etat == "valeur" and texte == "True":
                    exactes.append((perm, g))
    finally:
        bac.delai = ancien
    sortie, vues = [], set()
    for perm, g in exactes:
        expr = expression_pour_la_tache(g.texte, perm, params)
        if expr is None or expr in vues:
            continue
        vues.add(expr)
        commun = sum(min(c, 3) for w, c in g.mots.items() if w in mots)
        imports = "".join(f"    import {m}\n" for m in g.modules)
        sortie.append({"texte": g.texte, "perm": list(perm), "expression": expr, "corps": imports + f"    return {expr}\n",
                       "compte": g.compte, "mots": commun, "cout": g.cout, "inemployees": npar - g.arite, "gabarit": g.noeud,
                       "sources": g.sources})
    sortie.sort(key=lambda c: (c["inemployees"], -c["mots"], -c["compte"], c["cout"], c["expression"]))
    if journal:
        journal(f"{tache['id']} : {len(instances)} instances, {len(exactes)} exactes, {_t.perf_counter() - t0:.2f} s")
    return sortie[:k]


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    cs = sous.add_parser("construire")
    cs.add_argument("--sans-mbpp", action="store_true", help="sans les références de MBPP train (base de réglage sur train)")
    cs.add_argument("--sans-fabrique", action="store_true",
                    help="lot 3 : sans les fonctions de la fabrique d'I4 ni leurs copies du corpus de C4 (collecte sur la fabrique)")
    e = sous.add_parser("essayer")
    e.add_argument("--ids", required=True)
    e.add_argument("--cote", default="validation")
    a = p.parse_args()
    if a.commande == "construire":
        if a.sans_mbpp:
            construire(chemin=CHEMIN_SANS_MBPP, sources=("corpus", "fabrique"))
        elif a.sans_fabrique:
            construire(chemin=CHEMIN_SANS_FABRIQUE, sources=("mbpp", "corpus"), exclure=cles_de_la_fabrique())
        else:
            construire()
        return
    from code_sachable.bac import Bac
    from code_sachable.recherche_valeurs import _taches
    ids = a.ids.split(",")
    with Bac(delai=0.5) as bac:
        for t in _taches("mbpp-full", a.cote, None, ids):
            for c in candidats_composes(t, bac, k=5, journal=print):
                print("   ", c["expression"], c["compte"], c["mots"], c["cout"])


if __name__ == "__main__":
    main()
