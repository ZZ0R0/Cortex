"""I1 (PLAN-RAISONNEMENT §2.2) : le calque des effets — ce que font les fonctions de la bibliothèque, appris en les exécutant, et la
lecture « quelles opérations transforment A en B ? ».

À quoi ça sert : le solveur de C3 choisit `sorted(M, key=sorted)` pour « trier les lignes par leur somme » parce qu'il range les options
par leur fréquence, pas par leur effet. Ce module exécute chaque opération (natifs, méthodes de `str` / `list` / `dict` / `set` /
`tuple`, fonctions de `math`, `re`, `collections`, `itertools`, `heapq`, `bisect`, `string`, plus `functools`, `operator`, `statistics`)
sur des entrées tirées par type, garde les couples (entrée, sortie) réussis, en tire des propriétés vraies sur toutes les exécutions,
range le tout dans takalaya, et répond à `operations_pour(A, B)`.

Exemple réel (MBPP 12) : `operations_pour([[1, 2, 3], [2, 4, 5], [1, 1, 1]], [[1, 1, 1], [1, 2, 3], [2, 4, 5]])` exécute dans le bac les
opérations compatibles avec une liste de listes et rend en tête celles dont la sortie est exactement B : `sorted(A, key=sum)`, …

Ce qu'il fait, par étape (chaque étape est une fonction du module) :
1. `entrees_generees()` : ~170 valeurs déterministes (graine 20261103) — entiers (négatifs, zéro, grands), flottants, booléens, chaînes
   (vides, espaces, majuscules, chiffres), listes / tuples / ensembles / dictionnaires de ces types, listes de listes, `Counter`, `deque`.
2. `catalogue()` : les opérations et leurs variantes d'arguments simples (`key=sum`, `reverse=True`, une fonction en premier argument de
   `map` / `filter` / `functools.reduce`) ; l'arité est lue par `inspect.signature`, sinon essayée de 1 à 3.
3. `executer_catalogue()` : chaque variante est exécutée dans le bac (sans réseau, temps et mémoire bornés) sur des entrées compatibles
   tirées au hasard ; au plus 50 couples réussis par variante, au plus 12 par type d'entrée principale.
4. `PROPRIETES` : une liste fermée de propriétés d'un couple (entrée principale, effet), chacune testée en Python sur des valeurs relues ;
   une variante porte une propriété quand elle est vraie sur toutes ses exécutions où elle s'applique, et sur au moins 3.
5. `ecrire_takalaya()` : la base `poc/data/raisonnement/i1-effets/effets.rkyv`, calque `effets`.
6. `Effets.operations_pour(...)` : la lecture (voir la méthode).
La mesure sur les références de MBPP est dans `effets_mesure.py`.
"""

from __future__ import annotations

import ast
import builtins
import inspect
import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.effets_bac import AIDE  # noqa: E402

SORTIE = RACINE_POC / "data" / "raisonnement" / "i1-effets"
GRAINE = 20261103
PAR_VARIANTE = 60          # couples réussis gardés par (variante, arité), répartis également entre les types (au moins 3 par type)
PAR_TYPE = 12              # … et par (variante, arité, type profond de l'entrée principale)
MODULES = ("math", "re", "collections", "itertools", "heapq", "bisect", "string", "functools", "operator", "statistics")
TYPES_A_METHODES = ("str", "list", "dict", "set", "tuple")

# Le code de l'aide est le nôtre : on l'exécute aussi dans ce processus pour avoir les MÊMES fonctions `__nom` (le nom d'une opération)
# et `__src` (une valeur écrite en source) des deux côtés. Rien de ce qu'on mesure n'est exécuté ici.
_AIDE_LOCALE: dict = {"__name__": "effets_aide"}
exec(compile(AIDE, "<aide>", "exec"), _AIDE_LOCALE)  # noqa: S102
nom_operation = _AIDE_LOCALE["__nom"]
source_de = _AIDE_LOCALE["__src"]

NATIFS_EXCLUS = frozenset({"open", "exec", "eval", "compile", "__import__", "input", "exit", "quit", "breakpoint", "help", "globals",
                           "locals", "vars", "delattr", "setattr", "memoryview", "copyright", "credits", "license", "print", "id",
                           "object", "type", "super", "property", "staticmethod", "classmethod", "getattr", "hasattr",
                           "issubclass", "callable", "dir", "aiter", "anext", "__build_class__", "BaseException", "slice",
                           "NotImplemented", "Ellipsis", "hash", "format", "repr", "ascii", "iter", "next"})
NOMS_EXCLUS = frozenset({"re.compile", "re.purge", "re.template", "re.escape_", "collections.namedtuple", "functools.partial",
                         "functools.wraps", "functools.update_wrapper", "functools.lru_cache", "functools.cache",
                         "functools.cached_property", "functools.singledispatch", "functools.singledispatchmethod",
                         "functools.total_ordering", "functools.cmp_to_key", "functools.partialmethod", "operator.attrgetter",
                         "operator.itemgetter", "operator.methodcaller", "collections.UserDict", "collections.UserList",
                         "collections.UserString", "collections.ChainMap", "string.Formatter", "string.Template",
                         "statistics.NormalDist", "statistics.StatisticsError", "re.Pattern", "re.Match", "re.RegexFlag",
                         "re.error", "re.PatternError", "re.NOFLAG", "collections.abc", "itertools.tee", "functools.Placeholder",
                         "functools.reduce_", "operator.call", "statistics.kde", "statistics.kde_random", "re.Scanner",
                         "string.templatelib"})
# Les fonctions offertes en argument (clé de tri, fonction de `map` / `filter` / `reduce`) : nom lisible → source.
CLES = {"len": "len", "sum": "sum", "abs": "abs", "str": "str", "int": "int", "str.lower": "str.lower", "max": "max", "min": "min",
        "x[0]": "lambda x: x[0]", "x[1]": "lambda x: x[1]", "x[-1]": "lambda x: x[-1]", "-x": "lambda x: -x"}
FONCTIONS = {"str": "str", "int": "int", "float": "float", "abs": "abs", "len": "len", "sum": "sum", "bool": "bool",
             "str.upper": "str.upper", "str.lower": "str.lower", "str.strip": "str.strip", "max": "max", "min": "min",
             "sorted": "sorted", "list": "list", "tuple": "tuple", "set": "set", "operator.add": "operator.add",
             "operator.mul": "operator.mul", "None": "None", "x[0]": "lambda x: x[0]", "x[1]": "lambda x: x[1]", "-x": "lambda x: -x",
             "x % 2 == 0": "lambda x: x % 2 == 0", "x * 2": "lambda x: x * 2", "x > 0": "lambda x: x > 0", "str.isdigit": "str.isdigit",
             "dict": "dict", "pow": "pow", "operator.sub": "operator.sub"}
OPS_A_CLE = {"builtins.sorted", "builtins.max", "builtins.min", "list.sort", "heapq.nlargest", "heapq.nsmallest", "itertools.groupby"}
OPS_A_REVERSE = {"builtins.sorted", "list.sort"}
# Les opérations dont un argument est une fonction : sorte de chaque emplacement ('f' fonction, 'v' valeur).
EMPLACEMENTS_FONCTION = {"builtins.isinstance": ("v", "f"), "builtins.map": ("f", "v"), "builtins.filter": ("f", "v"), "functools.reduce": ("f", "v"),
                         "itertools.filterfalse": ("f", "v"), "itertools.takewhile": ("f", "v"), "itertools.dropwhile": ("f", "v"),
                         "itertools.starmap": ("f", "v"), "itertools.accumulate": ("v", "f"), "itertools.groupby": ("v",)}
# L'emplacement de l'entrée principale (celle à laquelle les propriétés se rapportent), quand ce n'est pas le premier.
PRIMAIRE = {"str.join": 1, "heapq.nlargest": 1, "heapq.nsmallest": 1, "re.sub": 2, "re.subn": 2, "builtins.map": 1,
            "builtins.filter": 1, "functools.reduce": 1, "itertools.filterfalse": 1, "itertools.takewhile": 1,
            "itertools.dropwhile": 1, "itertools.starmap": 1, "builtins.isinstance": 0}
for _f in ("findall", "search", "match", "fullmatch", "split", "finditer", "escape"):
    PRIMAIRE[f"re.{_f}"] = 0 if _f == "escape" else 1
MOTIFS_RE = ["\\d+", "[a-z]+", "\\s+", "[aeiou]", "a", " ", ",", "\\w+", "[A-Z]", "^a", "o$", "[^a-z]", "\\d"]


# ═══════════════════════════════ 1. les entrées ═══════════════════════════════

def entrees_generees(graine: int = GRAINE) -> list:
    """Les valeurs d'entrée, fixes puis tirées (déterministe). Exemple : `0`, `-5`, `10**12`, `''`, `'  padded  '`, `[[0, 5], [1, 1]]`."""
    rng = random.Random(graine)
    fixes = [
        0, 1, -1, 2, 3, 7, 10, -5, 42, 100, 255, 1000, 12345, -987, 2 ** 31, 10 ** 12,
        0.0, 1.5, -2.25, 3.14159, 0.001, 1e6, -0.5, 2.0,
        True, False,
        "", " ", "a", "abc", "Hello World", "  padded  ", "UPPER", "MiXeD case", "12345", "a1b2c3", "hello, world", "a-b-c",
        "aaa bbb aaa", "Python3", "tab\tsep", "line1\nline2", "racecar", "the quick brown fox", "3.14", "-42", "x_y_z",
        [], [1], [3, 1, 2], [5, -2, 0, 5, 3], [1, 2, 3, 4, 5], [10, 20, 30], [2, 2, 2], [0, 1, 0, 1, 1], [-3, -1, -2],
        ["b", "a", "c"], ["apple", "Banana", "cherry"], ["a", "b", "a"], ["1", "22", "333"], [1.5, 0.5, 2.0], [True, False, True],
        [[0, 5], [1, 1]], [[1, 2], [3, 4], [5, 6]], [[3, 1], [2]], [[1, 2, 3], [2, 4, 5], [1, 1, 1]], [(1, "a"), (2, "b")],
        [(3, 4), (1, 2)], [("x", 3), ("y", 1)], [[], [1]], ["hello", "world"], [1, "a", 2.5],
        (), (1,), (3, 1, 2), ("a", "b"), (1, 2, 3, 4), ((1, 2), (3, 4)), (5, 5, 1), (1.5, 2.5),
        set(), {1, 2, 3}, {"a", "b"}, {5, -1, 0}, frozenset({1, 2}),
        {}, {"a": 1, "b": 2}, {1: "x", 2: "y"}, {"x": [1, 2], "y": [3]}, {"k": 3, "j": 1, "i": 2}, {"a": 1.5},
        Counter("hello"), Counter([1, 1, 2, 3, 3, 3]), __import__("collections").deque([1, 2, 3]),
        range(5), range(2, 10, 3), range(0), range(10, 0, -2),
        Iterateur([3, 1, 2]), Iterateur(["a", "b"]), Iterateur([]), Iterateur([[1, 2], [3]]), Iterateur([(1, "x"), (2, "y")]),
    ]
    tirees: list = []
    lettres = "abcdeABCDE xyz019,."
    for _ in range(12):
        tirees.append(rng.randint(-10 ** 6, 10 ** 6))
        tirees.append(rng.randint(-50, 50))
        tirees.append(round(rng.uniform(-100, 100), rng.randint(0, 4)))
        tirees.append("".join(rng.choice(lettres) for _ in range(rng.randint(0, 12))))
        tirees.append([rng.randint(-20, 20) for _ in range(rng.randint(0, 8))])
        tirees.append(tuple(rng.randint(0, 9) for _ in range(rng.randint(0, 6))))
    for _ in range(6):
        tirees.append([[rng.randint(-9, 9) for _ in range(rng.randint(1, 4))] for _ in range(rng.randint(2, 5))])
        tirees.append([tuple(rng.randint(0, 20) for _ in range(2)) for _ in range(rng.randint(2, 5))])
        tirees.append([(rng.choice("abcxyz"), rng.randint(0, 9)) for _ in range(rng.randint(2, 4))])
    for _ in range(4):
        tirees.append({rng.randint(0, 30) for _ in range(rng.randint(0, 6))})
        tirees.append({"".join(rng.choice("abcxyz") for _ in range(2)): rng.randint(0, 9) for _ in range(rng.randint(1, 4))})
        tirees.append([[rng.randint(0, 9) for _ in range(rng.randint(1, 3))] for _ in range(rng.randint(2, 4))])
        tirees.append(["".join(rng.choice("abcXYZ") for _ in range(rng.randint(1, 5))) for _ in range(rng.randint(1, 5))])
        tirees.append([round(rng.uniform(-5, 5), 2) for _ in range(rng.randint(1, 6))])
    return fixes + tirees


SECONDAIRES = [0, 1, 2, 3, -1, 5, 10, " ", "", ",", "a", "l", "o", "-", "_", "ab", 0.5, True, False, None, [1, 2], (1, 2), "x"]


# ═══════════════════════════════ 2. le catalogue ═══════════════════════════════

@dataclass
class Operation:
    """Une opération exécutable et ses formes d'appel. `nom` = le nom rendu par `__nom` (le même côté bac, où les appels des
    références sont nommés) ; `expr` = la source qui la désigne dans le programme du bac ; `arites` = nombres d'arguments positionnels
    essayés ; `emplacements` = la sorte de chaque emplacement si un argument est une fonction ; `variantes` = '' ou des mots-clés."""
    nom: str
    sorte: str
    expr: str
    arites: tuple
    emplacements: tuple | None = None
    variantes: tuple = ("",)

    @property
    def primaire(self) -> int:
        return PRIMAIRE.get(self.nom, 0)


def _arites(obj, methode: bool) -> tuple:
    """Les arités positionnelles à essayer (receveur compris pour une méthode) : `str.replace(self, old, new, count)` → (3, 4)."""
    try:
        sig = inspect.signature(obj)
    except (TypeError, ValueError):
        return (1, 2, 3)
    requis, optionnels, etoile = 0, 0, False
    for p in sig.parameters.values():
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            if p.default is p.empty:
                requis += 1
            else:
                optionnels += 1
        elif p.kind == p.VAR_POSITIONAL:
            etoile = True
    haut = requis + min(optionnels, 1) + (3 if etoile else 0)
    arites = tuple(a for a in range(requis, haut + 1) if 1 <= a <= 3)
    return arites or ((1,) if requis == 0 else ())


def _variantes(nom: str) -> tuple:
    v = [""]
    if nom in OPS_A_CLE:
        v += [f"k:{c}" for c in CLES]
    if nom in OPS_A_REVERSE:
        v += ["r"] + [f"k:{c}+r" for c in ("len", "sum", "abs", "x[0]", "x[1]", "str.lower")]
    return tuple(v)


def catalogue() -> list[Operation]:
    """Les opérations : natifs appelables (hors `NATIFS_EXCLUS`), méthodes publiques des cinq types et de `Counter`, fonctions et
    classes publiques des modules de `MODULES` (hors `NOMS_EXCLUS`). Exemple : `Operation('str.replace', 'méthode:str',
    'str.replace', (3, 4))`."""
    import collections
    ops: dict[str, Operation] = {}

    def ajouter(obj, expr: str, sorte: str, methode: bool = False):
        nom = nom_operation(obj)
        if nom is None or nom in ops or nom in NOMS_EXCLUS or expr in NOMS_EXCLUS:
            return
        if isinstance(obj, type) and issubclass(obj, BaseException):
            return
        emp = EMPLACEMENTS_FONCTION.get(nom)
        arites = _arites(obj, methode)
        if nom == "itertools.groupby":
            arites, emp = (1,), ("v",)
        if emp is not None and nom not in ("itertools.accumulate", "itertools.groupby"):
            arites = tuple(a for a in arites if a >= 2) or (2,)
        if not arites:
            return
        ops[nom] = Operation(nom, sorte, expr, arites, emp, _variantes(nom))

    for n in sorted(dir(builtins)):
        o = getattr(builtins, n)
        if n.startswith("_") or n in NATIFS_EXCLUS or not callable(o) or (isinstance(o, type) and issubclass(o, BaseException)):
            continue
        ajouter(o, n, "natif")
    for t in TYPES_A_METHODES:
        T = getattr(builtins, t)
        for n in sorted(dir(T)):
            if not n.startswith("_") and callable(getattr(T, n)):
                ajouter(getattr(T, n), f"{t}.{n}", f"méthode:{t}", True)
    for n in ("most_common", "elements", "total", "subtract", "update"):
        ajouter(getattr(collections.Counter, n), f"collections.Counter.{n}", "méthode:Counter", True)
    import importlib
    for m in MODULES:
        mod = importlib.import_module(m)
        noms = getattr(mod, "__all__", None) or [x for x in dir(mod) if not x.startswith("_")]
        for n in sorted(noms):
            o = getattr(mod, n, None)
            if o is None or not callable(o) or f"{m}.{n}" in NOMS_EXCLUS:
                continue
            ajouter(o, f"{m}.{n}", f"module:{m}")
    return sorted(ops.values(), key=lambda o: o.nom)


# ═══════════════════════════════ relire une source sans l'exécuter ═══════════════════════════════

class Iterateur(list):
    """Un itérateur relu : ses premiers éléments ; son type est « list_iterator » (il est rendu au bac par `iter([…])`)."""
    type_origine = "list_iterator"


def relire(src: str | None):
    """La valeur d'une source écrite par `__src`, relue par l'arbre (jamais `eval`). Exemple : `relire("collections.Counter({'a': 2})")`
    → `Counter({'a': 2})` ; `relire("iter([1, 2])")` → `Iterateur([1, 2])`. Lève ValueError sur une forme inconnue."""
    import collections
    if src is None:
        raise ValueError("source absente")

    def v(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.List):
            return [v(x) for x in n.elts]
        if isinstance(n, ast.Tuple):
            return tuple(v(x) for x in n.elts)
        if isinstance(n, ast.Set):
            return {v(x) for x in n.elts}
        if isinstance(n, ast.Dict):
            return {v(k): v(x) for k, x in zip(n.keys, n.values)}
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            x = v(n.operand)
            return -x if isinstance(n.op, ast.USub) else x
        if isinstance(n, ast.Call):
            f = ast.unparse(n.func)
            a = [v(x) for x in n.args]
            if f == "set":
                return set(*a)
            if f == "frozenset":
                return frozenset(*a)
            if f == "float" and a and a[0] in ("nan", "inf"):
                return float(a[0])
            if f == "complex":
                return complex(*a)
            if f == "range":
                r = range(*a)
                if len(r) > TAILLE_RELUE_MAX:
                    raise ValueError("range trop longue")
                return r
            if f == "iter":
                return Iterateur(a[0])
            if f == "collections.Counter":
                return collections.Counter(*a)
            if f == "collections.deque":
                return collections.deque(*a)
            if f == "collections.OrderedDict":
                return collections.OrderedDict(*a)
        raise ValueError(f"forme non relue : {ast.dump(n)[:80]}")
    return v(ast.parse(src, mode="eval").body)


def nom_de_type(v) -> str:
    if isinstance(v, Iterateur):
        return v.type_origine
    return "NoneType" if v is None else type(v).__name__


def type_profond(v) -> str:
    """Le type et celui des éléments (le plus fréquent) : `[[0, 5], [1, 1]]` → 'list[list]', `'abc'` → 'str', `{}` → 'dict[]'. Sert à
    répartir les essais : chaque sorte de valeur reçoit sa part, les listes de listes autant que les listes d'entiers."""
    t = nom_de_type(v)
    if isinstance(v, (list, tuple, set, frozenset, dict)) or isinstance(v, Iterateur):
        el = Counter(nom_de_type(x) for x in v)
        return f"{t}[{el.most_common(1)[0][0] if el else ''}]"
    return t


def source_valeur(v) -> str | None:
    """La source d'une valeur du côté de Cortex : `__src`, et un `Iterateur` relu s'écrit `iter([…])`."""
    if isinstance(v, Iterateur):
        s = source_de(list(v))
        return None if s is None else "iter(" + s + ")"
    return source_de(v)


FAMILLES = {"int": "nombre", "float": "nombre", "bool": "nombre", "list": "suite", "tuple": "suite", "deque": "suite", "range": "suite",
            "set": "ensemble", "frozenset": "ensemble", "dict": "table", "Counter": "table", "defaultdict": "table",
            "OrderedDict": "table"}


ITERATEURS = frozenset({"generator", "map", "filter", "zip", "enumerate", "reversed", "iterator", "chain", "islice", "count", "cycle",
                        "repeat", "accumulate", "groupby", "permutations", "combinations", "product", "starmap", "takewhile",
                        "dropwhile", "filterfalse", "zip_longest", "compress", "pairwise", "batched",
                        "combinations_with_replacement", "tee", "callable_iterator"})


def famille(t: str) -> str:
    """La famille d'un nom de type : `int` → nombre, `tuple` → suite, `zip` / `list_iterator` → itérateur ; un type hors table est sa
    propre famille (`str`)."""
    if t in ITERATEURS or t.endswith("iterator"):
        return "itérateur"
    return FAMILLES.get(t, t)


# ═══════════════════════════════ 3. l'exécution dans le bac ═══════════════════════════════

def programme_entrees(valeurs_src: list[str], sorties_src: list[str] | None = None, variantes: set | None = None) -> str:
    """Le programme envoyé au bac : l'aide, les entrées `__X`, les sorties attendues `__B`, les mots-clés `__KW` des variantes."""
    kw = {}
    for var in sorted(variantes or ()):
        if not var:
            continue
        morceaux = []
        for m in var.split("+"):
            if m == "r":
                morceaux.append("'reverse': True")
            elif m.startswith("k:"):
                morceaux.append(f"'key': {CLES[m[2:]]}")
        kw[var] = "{" + ", ".join(morceaux) + "}"
    lignes = [AIDE, "__X = [" + ", ".join(valeurs_src) + "]"]
    if sorties_src is not None:
        lignes.append("__B = [" + ", ".join(("__Attendu(" + x[5:-1] + ")") if x.startswith("iter(") else x for x in sorties_src) + "]")
    lignes.append("__KW = {" + ", ".join(f"{k!r}: {v}" for k, v in kw.items()) + "}")
    return "\n".join(lignes)


def expression_appel(op: Operation, positions: list, variante: str, couple: int = -1) -> str:
    """`__app(sorted, (3,), 'k:sum', -1)` ; une fonction en argument s'écrit `('f', len)`."""
    parts = []
    for p in positions:
        parts.append(str(p) if isinstance(p, int) else f"('f', {FONCTIONS[p[1]]})")
    return f"__app({op.expr}, ({', '.join(parts)}{',' if len(parts) == 1 else ''}), {variante!r}, {couple})"


def _morceaux(v) -> list:
    """Les éléments d'une entrée qui peuvent servir d'argument : ceux d'une liste / d'un tuple / d'un ensemble, les clés d'un
    dictionnaire, un caractère et une sous-chaîne de 2 caractères d'une chaîne. Exemple : `'abc'` → 'a', 'b', 'c', 'ab', 'bc'."""
    if isinstance(v, str):
        return list(v[:6]) + [v[i:i + 2] for i in range(min(len(v) - 1, 5))]
    if isinstance(v, (list, tuple, set, frozenset, dict)) or isinstance(v, Iterateur):
        return list(v)[:8]
    return []


def elements_des_entrees(entrees: list, deja: list) -> list:
    """Les éléments des entrées (`_morceaux`) absents de `deja`, une fois chacun, dans l'ordre : ils rejoignent la réserve du bac pour
    la stratégie « élément » (`list.index(l, x)`, `list.remove`, `str.count(s, sub)` ne réussissent qu'avec un élément de l'entrée)."""
    vus = {(type(x), repr(x)) for x in deja}
    sortie = []
    for v in entrees:
        for x in _morceaux(v):
            cle = (type(x), repr(x))
            if cle not in vus and source_valeur(x) is not None:
                vus.add(cle)
                sortie.append(x)
    return sortie


class _Reserve:
    """Les valeurs du bac rangées pour le tirage : par type profond (`list[int]`), par famille de type (`suite`), et les secondaires."""

    def __init__(self, valeurs: list, n_entrees: int):
        self.valeurs = valeurs
        self.par_type: dict[str, list[int]] = defaultdict(list)
        self.par_nom: dict[str, list[int]] = defaultdict(list)
        for i in range(len(valeurs)):
            self.par_nom[nom_de_type(valeurs[i])].append(i)
            if i < n_entrees:
                self.par_type[type_profond(valeurs[i])].append(i)
        self.types = sorted(self.par_type)
        self.secondaires = list(range(n_entrees, len(valeurs)))
        self.motifs = [i for i in self.secondaires if isinstance(valeurs[i], str) and valeurs[i] in MOTIFS_RE]
        self.petits_entiers = [i for i in self.secondaires if type(valeurs[i]) is int]
        self.chaines = [i for i in self.secondaires if type(valeurs[i]) is str]
        index = {}
        for i, x in enumerate(valeurs):
            index.setdefault((type(x), repr(x)), i)
        self.elements = {i: [index[(type(x), repr(x))] for x in _morceaux(valeurs[i]) if (type(x), repr(x)) in index]
                         for i in range(n_entrees)}


def _place(op: Operation, s: int, strategie: str, principale: int, R: _Reserve, rng: random.Random, types_vus=None):
    """La valeur d'une place secondaire. Stratégies : 'même' (même type que la principale), 'entier' (petit entier), 'chaîne'
    (chaîne courte), 'hasard' ; avec `types_vus` (phase 2), un type déjà réussi à cette place."""
    emp = op.emplacements or ()
    sorte = emp[s] if s < len(emp) else "v"
    if sorte == "f":
        return ("f", rng.choice(list(FONCTIONS)))
    if op.nom.startswith("re.") and s == 0:
        return rng.choice(R.motifs)
    if strategie == "élément" or (types_vus and rng.random() < 0.4):
        if R.elements.get(principale):
            return rng.choice(R.elements[principale])
    if types_vus:
        t = rng.choice(types_vus)
        if t.startswith("f:"):
            return ("f", t[2:])
        return rng.choice(R.par_nom[t]) if R.par_nom.get(t) else rng.choice(R.secondaires)
    if strategie == "même":
        return rng.choice(R.par_nom[nom_de_type(R.valeurs[principale])])
    if strategie == "entier":
        return rng.choice(R.petits_entiers)
    if strategie == "chaîne":
        return rng.choice(R.chaines)
    return rng.choice(R.secondaires) if rng.random() < 0.6 else rng.choice(range(len(R.valeurs)))


def _essais_phase1(op: Operation, R: _Reserve, rng: random.Random) -> list[tuple[list, str]]:
    """Exploration : pour chaque variante, chaque arité, chaque type profond de la principale, de 8 à 40 essais (chaque valeur du type
    comme principale, jusqu'à 40 ; places secondaires tirées tour à tour par 'même', 'entier', 'chaîne', 'élément'
    (un élément de la principale), 'hasard')."""
    essais = []
    for v in op.variantes:
        for arite in op.arites:
            for t in R.types:
                prims = list(R.par_type[t])
                rng.shuffle(prims)
                n = max(8, min(40, len(prims)))
                for k in range(n):
                    strategie = ("même", "entier", "chaîne", "élément", "hasard")[k % 5]
                    principale = prims[k % len(prims)]
                    pos = []
                    for s_ in range(arite):
                        sorte = (op.emplacements or ())[s_] if s_ < len(op.emplacements or ()) else "v"
                        if s_ == op.primaire and sorte == "v":
                            pos.append(principale)
                        else:
                            pos.append(_place(op, s_, strategie, principale, R, rng))
                    essais.append((pos, v))
    return essais


def _essais_phase2(op: Operation, R: _Reserve, rng: random.Random, reussis: dict) -> list[tuple[list, str]]:
    """Exploitation : pour chaque case (variante, arité, type profond) qui a réussi en phase 1, des essais dont chaque place
    secondaire reprend un type qui y a réussi, jusqu'à 3 × PAR_TYPE essais par case."""
    essais = []
    for (v, arite, t), places in sorted(reussis.items()):
        for _ in range(3 * PAR_TYPE):
            principale = rng.choice(R.par_type[t])
            pos = []
            for s_ in range(arite):
                sorte = (op.emplacements or ())[s_] if s_ < len(op.emplacements or ()) else "v"
                if s_ == op.primaire and sorte == "v":
                    pos.append(principale)
                else:
                    pos.append(_place(op, s_, "hasard", principale, R, rng, sorted(places[s_])))
            essais.append((pos, v))
    return essais


def _executer(op: Operation, essais: list, programme: str, bac) -> list[tuple[tuple, str, tuple | None, str]]:
    """Exécute les essais (dédoublonnés) : [(positions, variante, (statut, type, source, mutante) | None, erreur)]."""
    vus, uniques = set(), []
    for pos, v in essais:
        cle = (tuple(map(str, pos)), v)
        if cle not in vus:
            vus.add(cle)
            uniques.append((pos, v))
    exprs = [expression_appel(op, pos, v) for pos, v in uniques]
    rep = []
    for i in range(0, len(exprs), 200):
        r = bac.appels(programme, exprs[i:i + 200])
        rep.extend(r if isinstance(r, list) else [("erreur", str(r))] * len(exprs[i:i + 200]))
    sortie = []
    for (pos, v), r in zip(uniques, rep):
        if r[0] != "valeur":
            sortie.append((pos, v, None, r[1] or r[0]))
            continue
        res = ast.literal_eval(r[1])
        sortie.append((pos, v, res, "" if res[0] == "ok" else res[0]))
    return sortie


def executer_catalogue(ops: list[Operation], bac, journal=print, sortie: Path | None = None) -> list[dict]:
    """Exécute chaque variante en deux phases (exploration de toutes les cases arité × type, puis exploitation des cases qui
    réussissent avec les types de places qui ont réussi) ; garde au plus PAR_TYPE couples par case et PAR_VARIANTE par (variante,
    arité). Écrit par morceaux une ligne JSON par variante dans `sortie` : {op, variante, exemples: [{entrees: [[position, type,
    source] | ['f', nom]], principale, type_sortie, sortie, mutante}], essais, erreurs}."""
    valeurs = entrees_generees()
    n_entrees = len(valeurs)
    valeurs = valeurs + SECONDAIRES + MOTIFS_RE
    valeurs = valeurs + elements_des_entrees(valeurs[:n_entrees], valeurs)
    srcs = [source_valeur(x) for x in valeurs]
    assert all(s is not None for s in srcs), [x for x, s in zip(valeurs, srcs) if s is None]
    R = _Reserve(valeurs, n_entrees)
    variantes = {v for op in ops for v in op.variantes}
    programme = programme_entrees(srcs, None, variantes)
    rng = random.Random(GRAINE)
    resultats = []
    f = sortie.open("w", encoding="utf-8") if sortie else None
    t0 = time.time()
    for n, op in enumerate(ops):
        par_variante: dict[str, dict] = {v: {"op": op.nom, "variante": v, "sorte": op.sorte, "expr": op.expr, "exemples": [],
                                             "essais": 0, "erreurs": Counter()} for v in op.variantes}
        reussis: dict = {}

        def ranger(resultats_phase):
            for pos, v, res, err in resultats_phase:
                pv = par_variante[v]
                pv["essais"] += 1
                if res is None or res[0] != "ok":
                    pv["erreurs"][err] += 1
                    continue
                _, ts, s_, mutante = res
                principale = pos[op.primaire] if op.primaire < len(pos) else pos[0]
                tp = type_profond(valeurs[principale]) if isinstance(principale, int) else "fonction"
                cle = (v, len(pos), tp)
                places = reussis.setdefault(cle, [set() for _ in pos])
                for k, x in enumerate(pos):
                    places[k].add(nom_de_type(valeurs[x]) if isinstance(x, int) else "f:" + x[1])
                if len(succes[cle]) >= PAR_TYPE:
                    continue
                entrees = [[x, nom_de_type(valeurs[x]), srcs[x]] if isinstance(x, int) else ["f", x[1]] for x in pos]
                succes[cle].append({"entrees": entrees, "principale": op.primaire, "type_sortie": ts, "sortie": s_,
                                    "mutante": mutante})

        succes: dict = defaultdict(list)
        ranger(_executer(op, _essais_phase1(op, R, rng), programme, bac))
        ranger(_executer(op, _essais_phase2(op, R, rng, reussis), programme, bac))
        # chaque case (arité, type profond) reçoit la même part des PAR_VARIANTE places de son arité, au moins 3
        cases_par_arite: Counter = Counter((v, a) for (v, a, _) in succes)
        for (v, a, t) in sorted(succes):
            quota = max(3, PAR_VARIANTE // cases_par_arite[(v, a)])
            par_variante[v]["exemples"].extend(succes[(v, a, t)][:quota])
        for pv in par_variante.values():
            pv["erreurs"] = dict(pv["erreurs"].most_common(5))
            resultats.append(pv)
            if f:
                f.write(json.dumps(pv, ensure_ascii=False) + "\n")
        if (n + 1) % 50 == 0:
            journal(f"  {n + 1} / {len(ops)} opérations, {time.time() - t0:.0f} s")
    if f:
        f.close()
    return resultats


# ═══════════════════════════════ 4. les propriétés ═══════════════════════════════

TAILLE_RELUE_MAX = 2000     # une valeur relue de plus d'éléments n'est pas mise en liste par les propriétés


def _taille(v):
    import collections
    if isinstance(v, (str, list, tuple, set, frozenset, dict, collections.deque, range)):
        return len(v)
    return None


def _elements(v):
    import collections
    if isinstance(v, (list, tuple, set, frozenset, collections.deque, range, str)):
        if len(v) > TAILLE_RELUE_MAX:
            return None
        return list(v)
    if isinstance(v, dict):
        return list(v)
    return None


def _multiensemble(xs):
    try:
        return Counter(xs)
    except TypeError:
        return Counter(repr(x) for x in xs)


def _seq(v):
    return isinstance(v, (list, tuple, str)) or isinstance(v, Iterateur)


def _ordonne(xs, decroissant=False):
    if len(xs) < 2:
        return None
    try:
        paires = list(zip(xs, xs[1:]))
        if all(a == b for a, b in paires):
            return None
        return all((a >= b) if decroissant else (a <= b) for a, b in paires)
    except TypeError:
        return None


def _nombres(xs):
    return xs is not None and len(xs) > 0 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in xs)


def _egal(a, b):
    try:
        if isinstance(a, float) or isinstance(b, float):
            return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9)
        return a == b and type(a) is type(b)
    except Exception:  # noqa: BLE001
        return False


def _sous_suite(s, e):
    it = iter(e)
    try:
        return all(any(x == y for y in it) for x in s)
    except Exception:  # noqa: BLE001
        return False


def _prop(fonction):
    def enveloppe(e, s, ts):
        try:
            return fonction(e, s, ts)
        except Exception:  # noqa: BLE001
            return None
    return enveloppe


# Chaque propriété : (entrée principale e, effet s, nom du type de l'effet ts) → True / False / None (ne s'applique pas).
PROPRIETES = {
    "rend_booléen": _prop(lambda e, s, ts: ts == "bool"),
    "rend_none": _prop(lambda e, s, ts: ts == "NoneType"),
    "rend_entier": _prop(lambda e, s, ts: ts == "int"),
    "rend_itérateur": _prop(lambda e, s, ts: isinstance(s, Iterateur)),
    "même_type": _prop(lambda e, s, ts: ts == nom_de_type(e)),
    "identité": _prop(lambda e, s, ts: (_egal(e, s) if not isinstance(s, Iterateur) else list(_elements(e) or []) == list(s))),
    "même_longueur": _prop(lambda e, s, ts: None if _taille(e) is None or _taille(s) is None else _taille(e) == _taille(s)),
    "plus_court": _prop(lambda e, s, ts: None if _taille(e) is None or _taille(s) is None else _taille(s) < _taille(e)),
    "plus_long": _prop(lambda e, s, ts: None if _taille(e) is None or _taille(s) is None else _taille(s) > _taille(e)),
    "même_contenu": _prop(lambda e, s, ts: None if _elements(e) is None or _elements(s) is None or isinstance(e, str) != isinstance(s, str)
                          else _multiensemble(_elements(e)) == _multiensemble(_elements(s))),
    "sous_multiensemble": _prop(lambda e, s, ts: None if _elements(e) is None or _elements(s) is None
                                else not (_multiensemble(_elements(s)) - _multiensemble(_elements(e)))),
    "croissant": _prop(lambda e, s, ts: _ordonne(list(s)) if _seq(s) else None),
    "décroissant": _prop(lambda e, s, ts: _ordonne(list(s), True) if _seq(s) else None),
    "inversé": _prop(lambda e, s, ts: None if not (_seq(e) and _seq(s)) or len(e) < 2 or list(e) == list(e)[::-1]
                     else list(s) == list(e)[::-1]),
    "dédoublonné": _prop(lambda e, s, ts: None if _elements(e) is None or _elements(s) is None
                         or len(set(map(repr, _elements(e)))) == len(_elements(e))
                         else (len(set(map(repr, _elements(s)))) == len(_elements(s))
                               and set(map(repr, _elements(s))) == set(map(repr, _elements(e))))),
    "filtré": _prop(lambda e, s, ts: None if not (_seq(e) and _seq(s)) or len(s) >= len(e) else _sous_suite(list(s), list(e))),
    "élément_de_l_entrée": _prop(lambda e, s, ts: None if not _elements(e) or isinstance(e, str) else s in _elements(e)),
    "préfixe": _prop(lambda e, s, ts: None if not (_seq(e) and _seq(s)) or isinstance(e, str) != isinstance(s, str)
                     else list(s) == list(e)[:len(s)]),
    "suffixe": _prop(lambda e, s, ts: None if not (_seq(e) and _seq(s)) or isinstance(e, str) != isinstance(s, str) or len(s) == 0
                     else list(s) == list(e)[-len(s):]),
    "casse_changée": _prop(lambda e, s, ts: None if not (isinstance(e, str) and isinstance(s, str)) or e.lower() == e.upper()
                           else s.lower() == e.lower()),
    "somme": _prop(lambda e, s, ts: None if not _nombres(_elements(e)) else _egal(sum(_elements(e)) * 1.0, s * 1.0)
                   if isinstance(s, (int, float)) and not isinstance(s, bool) else False),
    "produit": _prop(lambda e, s, ts: None if not _nombres(_elements(e)) or len(_elements(e)) < 2
                     else isinstance(s, (int, float)) and not isinstance(s, bool) and _egal(math.prod(_elements(e)) * 1.0, s * 1.0)),
    "compte": _prop(lambda e, s, ts: None if _taille(e) is None else (ts == "int" and s == _taille(e))),
    "maximum": _prop(lambda e, s, ts: None if not _elements(e) or isinstance(e, str) else _egal(s, max(_elements(e)))),
    "minimum": _prop(lambda e, s, ts: None if not _elements(e) or isinstance(e, str) else _egal(s, min(_elements(e)))),
    "contient_l_entrée": _prop(lambda e, s, ts: None if _elements(s) is None else
                               (e in s if isinstance(s, str) and isinstance(e, str) else (not isinstance(s, str)) and e in _elements(s))),
    "non_négatif": _prop(lambda e, s, ts: None if not isinstance(s, (int, float)) or isinstance(s, bool) else s >= 0),
    "longueur_plus_un": _prop(lambda e, s, ts: None if _taille(e) is None or _taille(s) is None else _taille(s) == _taille(e) + 1),
}
MINIMUM_VRAI = 5


def proprietes_du_couple(e, s, ts: str) -> dict[str, bool | None]:
    """Les propriétés d'un couple (entrée principale, effet). Exemple : `([3, 1, 2], [1, 2, 3], 'list')` → même_contenu True,
    croissant True, même_longueur True, identité False…"""
    return {p: f(e, s, ts) for p, f in PROPRIETES.items()}


def tirer_proprietes(variante: dict) -> dict:
    """Pour une variante exécutée : ses propriétés (vraies sur toutes les exécutions où elles s'appliquent, au moins `MINIMUM_VRAI`),
    les types rendus par type d'entrée principale, les types d'entrée acceptés (signatures)."""
    vrai, faux = Counter(), Counter()
    vrai_a: dict[int, Counter] = defaultdict(Counter)
    faux_a: dict[int, Counter] = defaultdict(Counter)
    rend: dict[str, Counter] = defaultdict(Counter)
    signatures: Counter = Counter()
    n = 0
    for ex in variante["exemples"]:
        ent = ex["entrees"]
        p = ex["principale"] if ex["principale"] < len(ent) else 0
        sig = tuple(x[1] if x[0] != "f" else "f:" + x[1] for x in ent)
        signatures[sig] += 1
        tp = ent[p][1] if ent[p][0] != "f" else "fonction"
        rend[tp][ex["type_sortie"]] += 1
        if ent[p][0] == "f" or ex["sortie"] is None:
            continue
        try:
            e = relire(ent[p][2])
            s = relire(ex["sortie"])
        except (ValueError, SyntaxError, TypeError):
            continue
        n += 1
        a = len(ent)
        for nom, val in proprietes_du_couple(e, s, ex["type_sortie"]).items():
            if val is True:
                vrai[nom] += 1
                vrai_a[a][nom] += 1
            elif val is False:
                faux[nom] += 1
                faux_a[a][nom] += 1
    props = sorted(p for p in PROPRIETES if vrai[p] >= MINIMUM_VRAI and faux[p] == 0)
    par_arite = {str(a): sorted(p for p in PROPRIETES if vrai_a[a][p] >= MINIMUM_VRAI and faux_a[a][p] == 0) for a in vrai_a}
    return {"proprietes_par_arite": par_arite, "op": variante["op"], "variante": variante["variante"], "sorte": variante["sorte"], "expr": variante["expr"],
            "executions": len(variante["exemples"]), "relues": n, "proprietes": props, "vrai": dict(vrai), "faux": dict(faux),
            "rend": {k: dict(v) for k, v in rend.items()}, "signatures": [[list(s), c] for s, c in signatures.most_common()]}


# ═══════════════════════════════ fréquences ═══════════════════════════════

def frequences(taches_train: list[dict]) -> dict[str, float]:
    """Le compte de chaque opération : appels dans les références de MBPP train (`ast`, nommés comme `__nom` le ferait) et comptes
    du corpus côté train (`gabarits.pkl` : natifs, attributs, attributs de module). Rend nom → log(1 + corpus) + 2 log(1 + MBPP)."""
    import pickle
    mbpp: Counter = Counter()
    methodes_par_nom: dict[str, list[str]] = defaultdict(list)
    for t in TYPES_A_METHODES + ("Counter",):
        T = getattr(builtins, t, None) or __import__("collections").Counter
        for n in dir(T):
            if not n.startswith("_"):
                methodes_par_nom[n].append(f"{t}.{n}")
    natifs = set(dir(builtins))
    cles: Counter = Counter()
    for t in taches_train:
        try:
            arbre = ast.parse(t["code"])
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            for k in n.keywords:
                if k.arg == "key":
                    c = nom_de_cle(k.value)
                    if c:
                        cles[c] += 1
            if isinstance(f, ast.Name) and f.id in natifs:
                mbpp[f"builtins.{f.id}"] += 1
            elif isinstance(f, ast.Attribute):
                if isinstance(f.value, ast.Name) and f.value.id in MODULES:
                    mbpp[f"{f.value.id}.{f.attr}"] += 1
                else:
                    for q in methodes_par_nom.get(f.attr, ()):
                        mbpp[q] += 1
    corpus: Counter = Counter()
    chemin = RACINE_POC / "data" / "connaissance" / "c2c3" / "gabarits.pkl"
    if chemin.exists():
        with chemin.open("rb") as fh:
            c = pickle.load(fh)
        for site, cnt in c["natifs"].items():
            for n, k in cnt.items():
                corpus[f"builtins.{n}"] += k
        for n, k in c["attributs"].items():
            for q in methodes_par_nom.get(n, ()):
                corpus[q] += k
        for m, cnt in c["attributs_de_module"].items():
            if m in MODULES:
                for n, k in cnt.items():
                    corpus[f"{m}.{n}"] += k
    noms = set(mbpp) | set(corpus)
    sortie = {n: math.log1p(corpus[n]) + 2 * math.log1p(mbpp[n]) for n in noms}
    sortie.update({"clé:" + c: math.log1p(k) for c, k in cles.items()})
    return sortie


# ═══════════════════════════════ 5. l'écriture dans takalaya ═══════════════════════════════

def prior_variante(variante: str, freq: dict) -> float:
    """Le départage des variantes d'une même opération : sans mot-clé d'abord ; une clé de tri vaut le log-compte de cette clé dans
    les références de MBPP train (`clé:sum`), moins 1 ; `reverse=True` moins 1. Exemple : `k:sum` → log(1 + 9) − 1."""
    if not variante:
        return 0.0
    p = 0.0
    for m in variante.split("+"):
        if m == "r":
            p -= 1.0
        elif m.startswith("k:"):
            p += 0.5 * freq.get("clé:" + m[2:], 0.0) - 1.0
    return p


def nom_de_cle(n: ast.AST, noms=None) -> str | None:
    """Le nom d'une fonction écrite (clé de tri, fonction de `map` / `filter`), dans le vocabulaire `noms` (par défaut `CLES`) :
    `sum` → 'sum' ; `str.lower` → 'str.lower' ; `lambda t: t[1]` → 'x[1]' ; `lambda i: len(i)` → 'len' ; `itemgetter(1)` → 'x[1]' ;
    `lambda n: n % 2 == 0` → 'x % 2 == 0' ; sinon None."""
    noms = CLES if noms is None else noms
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        return ast.unparse(n)
    if (isinstance(n, ast.Call) and ast.unparse(n.func) in ("itemgetter", "operator.itemgetter") and len(n.args) == 1
            and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, int)):
        return f"x[{n.args[0].value}]"
    if isinstance(n, ast.Lambda) and len(n.args.args) == 1:
        x = n.args.args[0].arg
        corps = n.body
        if (isinstance(corps, ast.Call) and len(corps.args) == 1 and not corps.keywords and isinstance(corps.args[0], ast.Name)
                and corps.args[0].id == x and ast.unparse(corps.func) in noms):
            return ast.unparse(corps.func)

        class _Renommer(ast.NodeTransformer):
            def visit_Name(self, m):
                return ast.copy_location(ast.Name("x", m.ctx), m) if m.id == x else m
        texte = ast.unparse(_Renommer().visit(ast.parse(ast.unparse(corps), mode="eval")).body)
        return texte if texte in noms else None
    return None


def cle_variante(op: str, variante: str) -> str:
    return op if not variante else f"{op}|{variante}"


def ecrire_takalaya(fiches: list[dict], variantes: list[dict], freq: dict[str, float], chemin: Path, journal=print) -> dict:
    """La base des effets : schéma `schéma:effets` (types `opération`, `type_python`, `propriété`, `exemple` ; rôles `rend_type`,
    `accepte`, `propriété`, `fréquence`, `exécutions`, `exemple`, `entrée`, `sortie`), calque `effets`, une notion par variante
    (`builtins.sorted|k:sum`). Liens comptés : variante →rend_type→ `type:list` (compte = exécutions), →accepte→ `type:list`,
    →propriété→ `propriété:croissant` (compte = exécutions où elle est vraie), →fréquence→ `fréquence` (compte = 100 × log),
    →exécutions→ `exécutions` ; chaque exemple est un composé `exemple{entrée: <source>, sortie: <source>}` relié par →exemple→.
    Les sources des valeurs sont des notions (leur texte)."""
    import takalaya as tk
    t0 = time.perf_counter()
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:effets")
    calque = m.create_calque(None, m.declare_type(schema, "effets"), "effets")
    t_op = m.declare_type(schema, "opération")
    roles = {r: m.declare_role(schema, r) for r in ("rend_type", "accepte", "propriété", "fréquence", "exécutions", "exemple", "entrée",
                                                    "sortie", "sorte")}
    tete_exemple = m.intern("exemple")
    notions: dict[str, int] = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    lot = []
    ops_ids = {}
    for f in fiches:
        cle = cle_variante(f["op"], f["variante"])
        ops_ids[cle] = m.intern_in_calque(calque, cle, t_op)
        o = ops_ids[cle]
        lot.append((o, roles["sorte"], notion("sorte:" + f["sorte"]), 1))
        lot.append((o, roles["exécutions"], notion("exécutions"), max(1, f["executions"])))
        lot.append((o, roles["fréquence"], notion("fréquence"), 1 + int(100 * freq.get(f["op"], 0.0))))
        for tp, sorties in f["rend"].items():
            lot.append((o, roles["accepte"], notion("type:" + tp), sum(sorties.values())))
            for ts, c in sorties.items():
                lot.append((o, roles["rend_type"], notion("type:" + ts), c))
        for p in f["proprietes"]:
            lot.append((o, roles["propriété"], notion("propriété:" + p), f["vrai"].get(p, 1)))
    refus = Counter(x for x in m.accumulate_batch(lot) if x is not None)
    exemples = 0
    refus_ex: Counter = Counter()
    for v in variantes:
        o = ops_ids.get(cle_variante(v["op"], v["variante"]))
        if o is None:
            continue
        for ex in v["exemples"][:20]:
            ent = ex["entrees"]
            p = ex["principale"] if ex["principale"] < len(ent) else 0
            if ent[p][0] == "f" or ex["sortie"] is None:
                continue
            texte_e = " ; ".join(x[2] if x[0] != "f" else "fonction:" + x[1] for x in ent)
            try:
                c, _ = m.compound(tete_exemple, [(roles["entrée"], notion(texte_e)), (roles["sortie"], notion(ex["sortie"]))], 1)
                r = m.accumulate(o, roles["exemple"], c, 1)
                exemples += 1
            except Exception as e:  # noqa: BLE001
                refus_ex[str(e)[:60]] += 1
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    bilan = {"variantes": len(fiches), "liens": len(lot), "refusés": dict(refus), "exemples": exemples, "exemples_refusés": dict(refus_ex),
             "notions": len(notions), "octets": chemin.stat().st_size, "écriture_s": round(time.perf_counter() - t0, 1)}
    journal(f"base des effets : {json.dumps(bilan, ensure_ascii=False)}")
    return bilan


# ═══════════════════════════════ 6. la lecture : operations_pour ═══════════════════════════════

@dataclass
class Proposition:
    """Une opération proposée pour transformer les entrées en la sortie : `texte` = `sorted(A, key=sum)` ; `exactes` = nombre de couples
    où l'exécution rend exactement la sortie (2 points égal et même type, 1 à peu près) ; `violations` = propriétés de l'opération
    contredites par les couples ; `frequence` = log-compte."""
    op: str
    variante: str
    positions: tuple
    texte: str
    exactes: float = 0.0
    toutes_exactes: bool = False
    violations: int = 0
    accord: int = 0
    frequence: float = 0.0

    litteraux: int = 0
    inemployees: int = 0

    @property
    def mots_cles(self) -> int:
        """Le nombre de mots-clés de la variante (`key=sum, reverse=True` → 2) : à exactitude égale, la plus simple d'abord."""
        return len(self.variante.split("+")) if self.variante else 0

    def cle_de_tri(self):
        """(a) exacte sur tous les couples, nombre de couples exacts ; (b) propriétés contredites ; puis la plus simple (entrées
        inemployées, littéraux, mots-clés) ; (c) fréquence."""
        return (-int(self.toutes_exactes), -self.exactes, self.violations, self.inemployees, self.litteraux, self.mots_cles,
                -self.frequence, -self.accord, self.texte)


@dataclass
class FicheLue:
    cle: str
    op: str
    variante: str
    expr: str
    proprietes: frozenset
    rend: dict
    signatures: list
    frequence: float
    operation: Operation | None = None
    par_arite: dict = field(default_factory=dict)

    def proprietes_pour(self, arite: int) -> frozenset:
        """Les propriétés vraies pour cette arité quand elle a été exécutée, sinon celles de la variante (toutes arités)."""
        p = self.par_arite.get(str(arite))
        return frozenset(p) if p is not None else self.proprietes


class Effets:
    """La lecture du calque des effets. Construit depuis la base takalaya (`effets.rkyv`) et le fichier des signatures (`fiches.jsonl`,
    à côté : les tuples de types d'arguments réussis, que takalaya ne range pas comme un tout — besoin noté au rapport)."""

    def __init__(self, dossier: Path = SORTIE, depuis_takalaya: bool = True):
        self.dossier = dossier
        ops = {o.nom: o for o in catalogue()}
        fiches = [json.loads(l) for l in (dossier / "fiches.jsonl").open(encoding="utf-8")]
        freq = json.loads((dossier / "frequences.json").read_text(encoding="utf-8"))
        props_tk, rend_tk, freq_tk = self._lire_takalaya(dossier / "effets.rkyv") if depuis_takalaya else ({}, {}, {})
        self.fiches: list[FicheLue] = []
        for f in fiches:
            if not f["executions"]:
                continue
            cle = cle_variante(f["op"], f["variante"])
            props = frozenset(props_tk.get(cle, f["proprietes"])) if depuis_takalaya else frozenset(f["proprietes"])
            self.fiches.append(FicheLue(cle, f["op"], f["variante"], f["expr"], props, f["rend"], f["signatures"],
                                        freq_tk.get(cle, freq.get(f["op"], 0.0)) + prior_variante(f["variante"], freq),
                                        ops.get(f["op"]), f.get("proprietes_par_arite", {})))
        self.par_cle = {f.cle: f for f in self.fiches}

    @staticmethod
    def _lire_takalaya(chemin: Path):
        """Propriétés, types rendus et fréquences relus dans la base : les membres du calque `effets`, puis leurs liens typés
        (`links_typed` : rôle, cible, compte), le rôle et la cible lus par leur nom."""
        import takalaya as tk
        m = tk.Takalaya.load(str(chemin))
        calque = next(c for c in m.root_calques() if m.name(c) == "effets")
        props, rend, freq = {}, {}, {}
        noms: dict[int, str] = {}

        def nom(i: int) -> str:
            if i not in noms:
                noms[i] = m.name(i)
            return noms[i]

        for o in m.calque_members(calque, None):
            cle = nom(o)
            p, r = [], {}
            for role, cible, compte in m.links_typed(o):
                rn = nom(role)
                if rn == "propriété":
                    p.append(nom(cible).split(":", 1)[1])
                elif rn == "rend_type":
                    r[nom(cible).split(":", 1)[1]] = compte
                elif rn == "fréquence":
                    freq[cle] = (compte - 1) / 100.0
            props[cle], rend[cle] = p, r
        return props, rend, freq

    # --- les candidats ---

    def candidats(self, couples: list[tuple[list, object]], litteraux: list, par_variante: int = 16) -> list[tuple]:
        """Les appels à essayer : (fiche, positions) où chaque position est ('e', j) une entrée, ('l', i) un littéral, ('f', nom) une
        fonction. Pour chaque arité exécutée, chaque place accepte les types qu'elle a reçus dans les exécutions réussies, élargis à leur
        famille (`FAMILLES` : int ≈ float ≈ bool, list ≈ tuple ≈ deque ≈ range, set ≈ frozenset, dict ≈ Counter) ; la principale est
        toujours une entrée ; les entrées passent avant les littéraux. Exemple : `sorted|k:sum` à l'arité 1 sur une entrée
        `list` → `(('e', 0),)`."""
        entrees0 = couples[0][0]
        fam_e = [famille(nom_de_type(x)) for x in entrees0]
        fam_l = [famille(nom_de_type(x)) for x in litteraux]
        sortie = []
        for f in self.fiches:
            op = f.operation
            if op is None:
                continue
            par_arite: dict[int, list] = {}
            for sig, c in f.signatures:
                places = par_arite.setdefault(len(sig), [Counter() for _ in sig])
                for k, t in enumerate(sig):
                    places[k][t] += c
            for arite, places in sorted(par_arite.items()):
                p = op.primaire if op.primaire < arite else 0
                if any(t.startswith("f:") for t in places[p]):
                    continue
                choix = []
                for s_, cnt in enumerate(places):
                    fonctions = [t[2:] for t, _ in cnt.most_common() if t.startswith("f:")]
                    familles = {famille(t) for t in cnt if not t.startswith("f:")}
                    c = [("f", x) for x in fonctions]
                    c += [("e", j) for j, fe in enumerate(fam_e) if fe in familles]
                    if s_ != p:
                        c += [("l", i) for i, fl in enumerate(fam_l) if fl in familles][:8]
                    choix.append(c)
                if any(not c for c in choix):
                    continue
                limite = 40 if op.emplacements else par_variante
                n = 0
                for combo in _produit(choix, 4 * limite):
                    es = [x for x in combo if x[0] == "e"]
                    if not es or len(set(es)) != len(es) or combo[p][0] != "e":
                        continue
                    sortie.append((f, tuple(combo)))
                    n += 1
                    if n >= limite:
                        break
        return sortie

    def operations_pour_couples(self, couples: list[tuple[list, object]], k: int = 20, litteraux: list = (), bac=None,
                                sources: list[tuple[list, str]] | None = None) -> list[Proposition]:
        """Les opérations qui transforment les entrées en la sortie, pour plusieurs couples à la fois (toutes les entrées / sorties
        d'une tâche). `couples` = [(entrées, sortie)] en valeurs Python (mêmes types d'entrées d'un couple à l'autre) ; `litteraux` =
        valeurs prises dans l'énoncé ou les tests ; `sources` = les mêmes couples déjà écrits en source (évite de les réécrire).
        Rangées par (a) exactitude sur tous les couples (exécution réelle dans le bac), (b) nombre de propriétés de l'opération que les
        couples contredisent, (c) fréquence."""
        from code_sachable.bac import Bac
        litteraux = list(litteraux)
        if sources is None:
            sources = [([source_valeur(x) for x in e], source_valeur(s)) for e, s in couples]
        cands = self.candidats(couples, litteraux)
        props_couples = []
        for e, s in couples:
            props_couples.append([(j, proprietes_du_couple(x, s, nom_de_type(s) if not isinstance(s, Iterateur) else "iterator"))
                                  for j, x in enumerate(e)])
        # le programme : entrées de chaque couple puis littéraux
        n_e = len(couples[0][0])
        valeurs_src = [x for e, _ in sources for x in e] + [source_valeur(x) for x in litteraux]
        sorties_src = [s for _, s in sources]
        variantes = {f.variante for f, _ in cands}
        programme = programme_entrees(valeurs_src, sorties_src, variantes)
        exprs = []
        for f, pos in cands:
            for c in range(len(couples)):
                p2 = [(c * n_e + x[1]) if x[0] == "e" else (len(couples) * n_e + x[1]) if x[0] == "l" else ("f", x[1]) for x in pos]
                exprs.append(expression_appel(f.operation, p2, f.variante, c))
        propre = bac is None
        if propre:
            bac = Bac()
        try:
            rep = []
            for i in range(0, len(exprs), 400):
                r = bac.appels(programme, exprs[i:i + 400])
                rep.extend(r if isinstance(r, list) else [("erreur", "")] * len(exprs[i:i + 400]))
        finally:
            if propre:
                bac._arreter()
        props_ok = []
        nc = len(couples)
        for ic, (f, pos) in enumerate(cands):
            score, toutes = 0.0, True
            for c in range(nc):
                r = rep[ic * nc + c]
                eq = 0
                if r[0] == "valeur":
                    try:
                        st, _, _, eq = ast.literal_eval(r[1])
                        eq = eq % 10 if st == "ok" else 0
                    except (ValueError, SyntaxError):
                        eq = 0
                score += 1.0 if eq == 2 else 0.5 if eq == 1 else 0.0
                toutes = toutes and eq > 0
            p = f.operation.primaire if f.operation.primaire < len(pos) else 0
            j = pos[p][1] if pos[p][0] == "e" else 0
            viol, accord = 0, 0
            for pc in props_couples:
                pr = pc[j][1] if j < len(pc) else {}
                for nom in f.proprietes_pour(len(pos)):
                    if pr.get(nom) is False:
                        viol += 1
                    elif pr.get(nom) is True:
                        accord += 1
            ts = nom_de_type(couples[0][1]) if not isinstance(couples[0][1], Iterateur) else None
            tp = nom_de_type(couples[0][0][j]) if couples[0][0] else None
            if ts and tp in f.rend and ts not in f.rend[tp] and not any(t in f.rend[tp] for t in ("list", "tuple") if ts in ("list", "tuple")):
                viol += 1
            n_lit = sum(1 for x in pos if x[0] == "l")
            inemp = n_e - len({x for x in pos if x[0] == "e"})
            props_ok.append(Proposition(f.op, f.variante, pos, texte_proposition(f, pos), score, toutes, viol, accord, f.frequence,
                                        n_lit, inemp))
        props_ok.sort(key=Proposition.cle_de_tri)
        return props_ok[:k] if k else props_ok

    def operations_pour(self, valeur_a, valeur_b, k: int = 20, litteraux: list = (), bac=None) -> list[Proposition]:
        """Les opérations qui transforment A en B. Exemple (MBPP 12) : `operations_pour([[0, 5], [1, 1]], [[1, 1], [0, 5]])` →
        `sorted(A, key=sum)` parmi les premières (avec `sorted(A, key=x[1])`, `sorted(A, key=max)`… : sur un seul couple, plusieurs
        clés donnent le même ordre ; `operations_pour_couples` sur les trois tests de la tâche les sépare). `valeur_a` peut être une
        liste d'entrées : passer `[A]` pour une seule entrée qui est elle-même une liste ? Non : A est toujours UNE valeur ici ; pour
        plusieurs entrées, `operations_pour_couples`."""
        return self.operations_pour_couples([([valeur_a], valeur_b)], k, litteraux, bac)


def _produit(choix: list[list], maximum: int):
    """Le produit cartésien des choix, dans l'ordre, au plus `maximum` éléments."""
    sortie = [[]]
    for c in choix:
        sortie = [s + [x] for s in sortie for x in c][:maximum]
    return sortie


def texte_proposition(f: FicheLue, pos: tuple) -> str:
    """`sorted(A, key=sum)` ; les entrées s'écrivent A, B, C…, les littéraux L0, L1…, les fonctions par leur nom."""
    noms = []
    for x in pos:
        noms.append("ABCDEFGH"[x[1]] if x[0] == "e" else f"L{x[1]}" if x[0] == "l" else x[1])
    kw = []
    for m in (f.variante.split("+") if f.variante else []):
        if m == "r":
            kw.append("reverse=True")
        elif m.startswith("k:"):
            kw.append(f"key={m[2:]}")
    op = f.operation
    if op.sorte.startswith("méthode:") and noms:
        return f"{noms[0]}.{op.nom.split('.', 1)[1]}({', '.join(noms[1:] + kw)})"
    nom = op.nom[len("builtins."):] if op.nom.startswith("builtins.") else op.nom
    return f"{nom}({', '.join(noms + kw)})"


# ═══════════════════════════════ construction ═══════════════════════════════

def borner_memoire(octets: int = 6 << 30) -> None:
    """Borne le tas du processus principal (`RLIMIT_DATA`) : un dépassement lève MemoryError au lieu de pousser la machine en swap."""
    import resource
    resource.setrlimit(resource.RLIMIT_DATA, (octets, octets))


def construire(journal=print) -> dict:
    """Catalogue → exécution → propriétés → takalaya. Sorties dans `SORTIE` : `executions.jsonl` (exemples par variante), `fiches.jsonl`
    (propriétés, types, signatures), `frequences.json`, `effets.rkyv`, `bilan.json`."""
    from code_sachable.bac import Bac
    from code_sachable.taches import lire
    SORTIE.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    ops = catalogue()
    journal(f"catalogue : {len(ops)} opérations, {sum(len(o.variantes) for o in ops)} variantes, "
            f"{dict(Counter(o.sorte.split(':')[0] for o in ops))}")
    with Bac() as bac:
        variantes = executer_catalogue(ops, bac, journal, SORTIE / "executions.jsonl")
    fiches = [tirer_proprietes(v) for v in variantes]
    with (SORTIE / "fiches.jsonl").open("w", encoding="utf-8") as fh:
        for f in fiches:
            fh.write(json.dumps(f, ensure_ascii=False) + "\n")
    taches = [t for t in lire("mbpp-full") if t["cote"] == "train"]
    freq = frequences(taches)
    (SORTIE / "frequences.json").write_text(json.dumps(freq, ensure_ascii=False, indent=0), encoding="utf-8")
    bilan_tk = ecrire_takalaya([f for f in fiches if f["executions"]], variantes, freq, SORTIE / "effets.rkyv", journal)
    vivantes = [f for f in fiches if f["executions"]]
    bilan = {"opérations": len(ops), "variantes": len(fiches), "variantes_exécutées": len(vivantes),
             "opérations_exécutées": len({f["op"] for f in vivantes}),
             "exécutions": sum(f["executions"] for f in fiches), "relues": sum(f["relues"] for f in fiches),
             "propriétés_par_variante": round(sum(len(f["proprietes"]) for f in vivantes) / max(1, len(vivantes)), 2),
             "propriétés": dict(Counter(p for f in vivantes for p in f["proprietes"]).most_common()),
             "takalaya": bilan_tk, "durée_s": round(time.time() - t0, 1)}
    (SORTIE / "bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(bilan, ensure_ascii=False)[:1500])
    return bilan


if __name__ == "__main__":
    borner_memoire()
    construire()
