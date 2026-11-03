"""I4 de PLAN-RAISONNEMENT : la fabrique de tâches — des milliers de tâches avec juge, pour la boucle d'auto-amélioration (C6).

À quoi ça sert : MBPP train n'a que 374 tâches (372 à référence verte). Une tâche, au sens de C2 (`taches.py`), est un énoncé, une
signature, des assertions qui la spécifient, et une référence qui ne sert qu'à mesurer. Ce module en fabrique d'autres, de deux sources :

1. **Le corpus** (côté train de P3 seulement : bases `code-stdlib`, `code-tiers-1` à `-4` et le côté train de `code-commitpackft` ;
   jamais Cortex, ni les fichiers p3-dev / p3-test / cpft-dev / cpft-test) : une fonction de premier niveau courte (corps de 15 lignes au
   plus), ou une méthode qui ne lit pas son objet, et **pure** devient une tâche. Pure veut dire, vérifié par `ast` : chaque nom qu'elle lit
   est un paramètre, une variable locale, un natif autorisé (pas `open`, `print`, `eval`, `id`…), une constante du module (littéral, ou
   expression qui n'appelle que des natifs et des modules purs : `_find_unsafe = re.compile(r'[^\\w@%+=:,./-]', re.ASCII).search` dans
   `shlex`), une autre fonction pure du module, ou un module sans état ni entrée-sortie (`math`, `re`, `string`, `itertools`… ; pas `os`,
   `time`, `random`) ; aucune constante du module n'est modifiée ; puis vérifié par l'exécution : la fonction rend deux fois la même valeur
   sur chaque entrée, la seconde fois dans l'ordre inverse (`threading._newname` passe l'arbre, mais son compteur caché rend `'Thread-1'`
   puis `'Thread-2'` au même appel : écartée).
2. **Les variantes de MBPP train** : les entrées des tests sont changées (mutées ou tirées du même schéma, `juge_strict.entrees_generees`),
   les sorties recalculées par la référence ; chaque variante a 3 assertions visibles neuves (aucune des valeurs écrites dans MBPP) et au
   moins 20 cachées. Jamais MBPP validation ni test.

Une tâche fabriquée a les champs d'une tâche de C2 (`id`, `jeu`, `cote`, `enonce`, `entree`, `parametres`, `code`, `tests`,
`tests_caches`, `setup`, `litteraux`, `types_parametres`, `types_elements`, `analysable`, `reference_verte`) : le solveur et le marcheur la
lisent sans changement (protocole A : `tests` filtrent, `tests_caches` jugent). Elle a en plus `source` (« corpus » | « mbpp-variante »),
`enonce_source` (« docstring » = première phrase de la docstring ; « nom » = pas de docstring, l'énoncé est le nom de la fonction, mots
séparés), et après le pas de difficulté `profondeur` (choix de la référence dans les listes des tuteurs, méthode de C2) et `tranche`.
La table de l'oracle (au format de `juge_strict.table_oracle` : ≥ 200 entrées quand le domaine le permet) est écrite à côté, pour le juge
strict.

Les entrées d'une fonction du corpus, dans l'ordre :
- les exemples de sa docstring (`>>> f(3)`) ;
- sinon, la sorte de chaque paramètre devinée par son annotation (`n: int`, `items: list[str]`), sa valeur par défaut (`sep=","` → une
  chaîne) et son nom (`n`, `count` → un entier ; `text`, `name` → une chaîne ; `items`, `values` → une liste) ; puis des **essais** : 16
  combinaisons de sortes (la devinée d'abord, puis les voisines), 3 valeurs chacune, exécutées dans le bac ; la première combinaison qui
  rend une valeur littérale sur ses 3 appels (pas trois fois la même) donne les 3 appels de départ ; un **rattrapage** (`--rattrapage`)
  refait les écartées pour leurs entrées avec 64 combinaisons, 4 valeurs et 6 sortes de plus ;
- à partir des appels de départ, `juge_strict.entrees_generees` tire 250 entrées (proches et larges, mutées ou tirées du schéma).
Une fonction est **gardée** quand la référence rend une valeur sur au moins 23 entrées (3 visibles + 20 cachées) et que ses sorties
varient (au moins 3 valeurs distinctes, la plus fréquente sur au plus 85 % des entrées ; un prédicat : 2 valeurs, au plus 95 %, au moins
3 entrées de la sortie rare), et qu'elle ne rend pas un de ses arguments sur plus de 90 % des entrées.

Fichiers : `data/raisonnement/i4-fabrique/taches-<passage>-<morceau>.jsonl.gz` (1 000 tâches par morceau), `oracle-<…>.jsonl.gz` (mêmes
noms), `ecartees-<passage>.jsonl.gz` (id, raison), `bilan*.json`. Rapport : `docs/rapports-agents/2026-11-03-raisonnement-i4-fabrique.md`.
Commandes (depuis `poc/`, dans l'ordre où elles ont été lancées le 3 novembre) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique corpus --ouvriers 2
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique corpus --ouvriers 1 --rattrapage
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique corpus --ouvriers 1 --reprise      # deux fois
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique variantes --par-tache 20
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique variantes --par-tache 20 --sans-variante   # deux fois
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique variantes --par-tache 26 --debut 20
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique profondeur
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique solveur --par-tranche 300 --ouvriers 2
    ./lancer.sh ../.venv/bin/python -m code_sachable.fabrique bilan
"""

from __future__ import annotations

import argparse
import ast
import builtins
import gzip
import hashlib
import json
import random
import re
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

warnings.filterwarnings("ignore", category=SyntaxWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)

SORTIE = RACINE_POC / "data" / "raisonnement" / "i4-fabrique"
BASES_CORPUS = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")   # côté train seulement ; jamais cortex
PAR_MORCEAU = 1000
VISIBLES = 3
CACHEES_MIN = 20
CACHEES_MAX = 40
LONGUEUR_VISIBLE = 160          # caractères au plus d'un appel ou d'une sortie dans une assertion visible
LONGUEUR_CACHEE = 600
ESSAIS = 16                     # combinaisons de sortes essayées par fonction
TRANCHES = ((0, 5, "≤ 5"), (6, 10, "6–10"), (11, 20, "11–20"), (21, 40, "21–40"), (41, 10 ** 9, "> 40"))

# ═══════════════════════════════ 1. la pureté par l'arbre ═══════════════════════════════

# Modules sans état visible ni entrée-sortie : une fonction qui n'appelle qu'eux rend la même valeur pour la même entrée.
MODULES_PURS = frozenset({
    "math", "cmath", "string", "re", "itertools", "functools", "operator", "collections", "collections.abc", "bisect", "heapq",
    "unicodedata", "textwrap", "fractions", "decimal", "statistics", "keyword", "copy", "json", "base64", "binascii", "struct",
    "codecs", "html", "difflib", "fnmatch", "posixpath", "ntpath", "os.path", "colorsys", "numbers", "typing", "zlib", "hashlib",
    "calendar", "ipaddress", "shlex", "urllib.parse", "string", "array", "reprlib", "pprint", "abc", "types", "dataclasses",
    "enum", "math", "quopri", "uu", "html.entities", "unicodedata", "stringprep", "encodings.idna",
})
# Natifs interdits : entrée-sortie, introspection de l'état, exécution de texte, identité d'objet.
NATIFS_INTERDITS = frozenset({
    "open", "print", "input", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "setattr", "delattr", "exit",
    "quit", "help", "breakpoint", "id", "hash", "memoryview", "super", "copyright", "credits", "license", "__build_class__",
    "__loader__", "__spec__", "__file__", "__name__", "__debug__", "__builtins__",
})
NATIFS = frozenset(n for n in dir(builtins) if n not in NATIFS_INTERDITS)
# Attributs qui lisent l'horloge, le hasard, le système ou des fichiers, quel que soit leur objet.
ATTRIBUTS_INTERDITS = frozenset({
    "now", "today", "utcnow", "time", "time_ns", "perf_counter", "monotonic", "process_time", "random", "randint", "randrange",
    "choice", "choices", "shuffle", "sample", "uniform", "urandom", "getrandbits", "getenv", "environ", "system", "popen", "open",
    "read", "readline", "readlines", "write", "writelines", "seek", "tell", "flush", "close", "send", "sendall", "recv", "connect",
    "sleep", "kill", "remove", "unlink", "mkdir", "makedirs", "rmdir", "removedirs", "rename", "replace_file", "walk", "listdir",
    "scandir", "stat", "lstat", "getcwd", "chdir", "exists", "isfile", "isdir", "islink", "ismount", "getsize", "getmtime",
    "getatime", "getctime", "abspath", "realpath", "expanduser", "expandvars", "lexists", "samefile", "glob", "iglob", "getpid",
    "getuid", "cpu_count", "localtime", "gmtime", "mktime", "strftime", "ctime", "asctime", "fromtimestamp", "timestamp",
})
# Méthodes qui modifient leur objet : interdites sur une constante du module (ce serait un état global).
METHODES_MUTANTES = frozenset({
    "append", "extend", "insert", "pop", "popitem", "remove", "clear", "update", "setdefault", "add", "discard", "sort", "reverse",
    "__setitem__", "__delitem__", "appendleft", "extendleft", "rotate", "difference_update", "intersection_update",
    "symmetric_difference_update",
})
OS_PERMIS = frozenset({"path", "sep", "altsep", "extsep", "curdir", "pardir", "linesep", "pathsep", "defpath", "devnull", "fspath"})


def _sans_annotations(f: ast.FunctionDef) -> ast.FunctionDef:
    """Une copie de la fonction sans annotations (elles nomment souvent des classes du projet, absentes du bac)."""
    g = ast.parse(ast.unparse(f)).body[0]
    for a in g.args.posonlyargs + g.args.args + g.args.kwonlyargs + [x for x in (g.args.vararg, g.args.kwarg) if x]:
        a.annotation = None
    g.returns = None
    for n in ast.walk(g):
        if isinstance(n, ast.AnnAssign) and n.value is not None:
            pass
    return g


def _noms_lies(f: ast.AST) -> set[str]:
    """Les noms liés dans la fonction : paramètres, cibles d'affectation, variables de boucle et de compréhension, `as`, lambdas."""
    lies = set()
    for n in ast.walk(f):
        if isinstance(n, ast.arguments):
            for a in n.posonlyargs + n.args + n.kwonlyargs + [x for x in (n.vararg, n.kwarg) if x]:
                lies.add(a.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            lies.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            lies.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                lies.add((a.asname or a.name).split(".")[0])
    return lies


class Module:
    """Ce qu'un fichier offre à ses fonctions : imports (nom local → module, nom importé), constantes et fonctions de premier niveau."""

    def __init__(self, arbre: ast.Module):
        self.imports: dict[str, tuple[str, str | None]] = {}       # nom local → (module, nom importé ou None pour `import m`)
        self.constantes: dict[str, ast.stmt] = {}
        self.fonctions: dict[str, ast.FunctionDef] = {}
        self.autres: set[str] = set()                              # classes, affectations non pures… (un nom lu là : impur)
        for n in arbre.body:
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.asname:
                        self.imports[a.asname] = (a.name, None)
                    else:
                        self.imports[a.name.split(".")[0]] = (a.name.split(".")[0], None)
            elif isinstance(n, ast.ImportFrom):
                for a in n.names:
                    if n.level or not n.module:
                        self.autres.add(a.asname or a.name)
                    else:
                        self.imports[a.asname or a.name] = (n.module, a.name)
            elif isinstance(n, ast.FunctionDef):
                self.fonctions[n.name] = n
                self.constantes.pop(n.name, None)
            elif isinstance(n, (ast.Assign, ast.AnnAssign)):
                cibles = n.targets if isinstance(n, ast.Assign) else [n.target]
                if n.value is not None and all(isinstance(t, ast.Name) for t in cibles):
                    for t in cibles:
                        self.constantes[t.id] = n
                else:
                    for t in cibles:
                        for x in ast.walk(t):
                            if isinstance(x, ast.Name):
                                self.autres.add(x.id)
            elif isinstance(n, (ast.ClassDef, ast.AsyncFunctionDef)):
                self.autres.add(n.name)

    def module_pur(self, nom: str) -> str | None:
        """Le module d'un nom importé s'il est pur (`math` ; `from os.path import join` → `os.path`), sinon None."""
        mod, importe = self.imports[nom]
        if importe is None:
            return mod if mod in MODULES_PURS or mod == "os" else None
        complet = f"{mod}.{importe}"
        if complet in MODULES_PURS:
            return complet
        return mod if mod in MODULES_PURS else None


def _constante_pure(st: ast.stmt, M: Module) -> bool:
    """Une affectation de premier niveau dont la valeur se calcule sans état : un littéral, ou une expression qui n'appelle que des
    natifs et des modules purs (`_RE = re.compile(r"\\s+")`, `DIGITS = frozenset("0123456789")`)."""
    v = st.value
    try:
        ast.literal_eval(v)
        return True
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        pass
    for n in ast.walk(v):
        if isinstance(n, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.NamedExpr, ast.Await)):
            return False
        if isinstance(n, ast.Name):
            if n.id in M.imports:
                if M.module_pur(n.id) is None or M.imports[n.id][0] == "os":
                    return False
            elif n.id not in NATIFS:
                return False
        if isinstance(n, ast.Attribute) and n.attr in ATTRIBUTS_INTERDITS:
            return False
    return True


def purete(f: ast.FunctionDef, M: Module, vues: set[str] | None = None) -> tuple[str | None, set[str], set[str], set[str]]:
    """(raison d'impureté ou None, fonctions du module appelées, constantes lues, imports lus), récursivement sur les fonctions appelées.

    Exemple : `def _is_ascii(s): return all(ord(c) < 128 for c in s)` → (None, ∅, ∅, ∅) ; `def now_str(): return time.ctime()` →
    (« module impur : time », …)."""
    vues = set() if vues is None else vues
    vues.add(f.name)
    g = _sans_annotations(f)
    lies = _noms_lies(g)
    fonctions, constantes, imports = set(), set(), set()
    for n in ast.walk(g):
        if isinstance(n, (ast.Global, ast.Nonlocal, ast.Yield, ast.YieldFrom, ast.Await, ast.AsyncFor, ast.AsyncWith, ast.With)):
            return f"instruction {type(n).__name__}", fonctions, constantes, imports
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                mod = a.name if isinstance(n, ast.Import) else f"{n.module}.{a.name}" if n.module else ""
                if not isinstance(n, ast.Import) and (n.level or (n.module not in MODULES_PURS and mod not in MODULES_PURS)):
                    return f"import impur : {n.module or '.'}", fonctions, constantes, imports
                if isinstance(n, ast.Import) and a.name not in MODULES_PURS:
                    return f"import impur : {a.name}", fonctions, constantes, imports
        if isinstance(n, ast.Attribute):
            if n.attr in ATTRIBUTS_INTERDITS:
                return f"attribut interdit : {n.attr}", fonctions, constantes, imports
            if n.attr.startswith("__") and n.attr not in ("__name__", "__class__", "__len__", "__doc__"):
                return f"attribut spécial : {n.attr}", fonctions, constantes, imports
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.attr in METHODES_MUTANTES and n.func.value.id not in lies and n.func.value.id in M.constantes:
            return f"constante du module modifiée : {n.func.value.id}.{n.func.attr}", fonctions, constantes, imports
        if isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
            racine = n
            while isinstance(racine, (ast.Subscript, ast.Attribute)):
                racine = racine.value
            if isinstance(racine, ast.Name) and racine.id not in lies:
                return f"constante du module modifiée : {racine.id}", fonctions, constantes, imports
        if not (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)) or n.id in lies:
            continue
        nom = n.id
        if nom in M.fonctions and nom not in M.constantes:
            if nom not in vues:
                fonctions.add(nom)
                h = M.fonctions[nom]
                if h.decorator_list or any(isinstance(x, (ast.ClassDef, ast.AsyncFunctionDef)) for x in ast.walk(h)):
                    return f"fonction appelée non prise en charge : {nom}", fonctions, constantes, imports
                r, f2, c2, i2 = purete(h, M, vues)
                if r:
                    return f"{nom} → {r}", fonctions, constantes, imports
                fonctions |= f2
                constantes |= c2
                imports |= i2
        elif nom in M.constantes:
            if not _constante_pure(M.constantes[nom], M):
                return f"constante non pure : {nom}", fonctions, constantes, imports
            constantes.add(nom)
            for x in ast.walk(M.constantes[nom].value):
                if isinstance(x, ast.Name) and x.id in M.imports:
                    imports.add(x.id)
        elif nom in M.imports:
            mod = M.module_pur(nom)
            if mod is None:
                return f"module impur : {M.imports[nom][0]}", fonctions, constantes, imports
            if M.imports[nom][0] == "os" and M.imports[nom][1] is None:
                for x in ast.walk(g):
                    if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == nom and x.attr not in OS_PERMIS:
                        return f"os.{x.attr}", fonctions, constantes, imports
            imports.add(nom)
        elif nom in NATIFS:
            continue
        elif nom in NATIFS_INTERDITS:
            return f"natif interdit : {nom}", fonctions, constantes, imports
        else:
            return f"nom libre : {nom}", fonctions, constantes, imports
    return None, fonctions, constantes, imports


def triviale(f: ast.FunctionDef) -> str | None:
    """La raison pour laquelle la fonction est triviale, ou None : elle rend une constante, un paramètre ou un attribut, ou ne rend rien.

    Exemple : `def get_name(obj): return obj.name` → « rend un attribut » ; `def version(): return "1.0"` → « rend une constante »."""
    corps = f.body[1:] if (f.body and isinstance(f.body[0], ast.Expr) and isinstance(f.body[0].value, ast.Constant)
                           and isinstance(f.body[0].value.value, str)) else f.body
    if not any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(ast.Module(body=corps, type_ignores=[]))):
        return "ne rend rien"
    if len(corps) == 1 and isinstance(corps[0], ast.Return):
        v = corps[0].value
        if isinstance(v, ast.Constant):
            return "rend une constante"
        if isinstance(v, ast.Name):
            return "rend un nom"
        if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name):
            return "rend un attribut"
        if all(isinstance(x, (ast.Name, ast.Constant, ast.Tuple, ast.List, ast.Set, ast.Dict, ast.Starred, ast.expr_context))
               for x in ast.walk(v)):
            return "rend ses arguments emballés"              # `return (a,)`, `return [x, y]`
    return None


def mini_programme(arbre_module: ast.Module, f: ast.FunctionDef, M: Module, fonctions: set[str], constantes: set[str],
                   imports: set[str]) -> tuple[str, str]:
    """(préambule, code) : le préambule = les imports lus, les constantes lues, les fonctions appelées (sans annotations), dans
    l'ordre du fichier ; le code = la fonction sans annotations."""
    morceaux = []
    for nom in sorted(imports):
        mod, importe = M.imports[nom]
        if importe is None:
            morceaux.append(f"import {mod}" + (f" as {nom}" if nom != mod.split(".")[0] else ""))
        else:
            morceaux.append(f"from {mod} import {importe}" + (f" as {nom}" if nom != importe else ""))
    for n in arbre_module.body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)) and any(isinstance(t, ast.Name) and t.id in constantes
                                                               for t in (n.targets if isinstance(n, ast.Assign) else [n.target])):
            if isinstance(n, ast.AnnAssign):
                morceaux.append(f"{n.target.id} = {ast.unparse(n.value)}")
            else:
                morceaux.append(ast.unparse(n))
        elif isinstance(n, ast.FunctionDef) and n.name in fonctions:
            morceaux.append(ast.unparse(_sans_annotations(n)))
    return ("\n".join(morceaux) + "\n") if morceaux else "", ast.unparse(_sans_annotations(f)) + "\n"


# ═══════════════════════════════ 2. les fonctions candidates du corpus ═══════════════════════════════

DECORATEURS_PERMIS = frozenset({"staticmethod", "lru_cache", "cache", "functools.lru_cache", "functools.cache"})


def _decorateur(d: ast.AST) -> str:
    return ast.unparse(d.func if isinstance(d, ast.Call) else d)


def fonctions_du_fichier(arbre: ast.Module, lignes: list[str], ecartees: Counter):
    """Les fonctions courtes d'un fichier, comme fonctions de premier niveau : (nœud, classe ou None).

    - une fonction de premier niveau, décorée seulement par `lru_cache` / `cache` (décorateur retiré) ;
    - une méthode d'une classe de premier niveau qui ne lit pas son objet : `@staticmethod` (décorateur retiré), ou méthode dont le
      premier paramètre (`self`, `cls`) n'est jamais lu (paramètre retiré). Exemple : `class Lexer: def _is_digit(self, c): return
      c in "0123456789"` → `def _is_digit(c): return c in "0123456789"`.
    Courte = corps de 15 lignes au plus hors docstring (`corpus_io.lignes_du_corps`), sans `yield`, `global`, `nonlocal`, sans
    fonction ni classe imbriquée, au moins un paramètre positionnel."""
    from code_sachable.corpus_io import est_candidate

    def copie(f: ast.FunctionDef, retirer_premier: bool) -> ast.FunctionDef:
        g = ast.parse(ast.unparse(f)).body[0]
        g.decorator_list = []
        if retirer_premier:
            if g.args.posonlyargs:
                g.args.posonlyargs = g.args.posonlyargs[1:]
            else:
                g.args.args = g.args.args[1:]
        return ast.parse(ast.unparse(g)).body[0]       # numéros de ligne de la copie (sans commentaires ni décorateurs)

    def courte(g: ast.FunctionDef) -> bool:
        return est_candidate(g, ast.unparse(g).splitlines())

    for n in arbre.body:
        if isinstance(n, ast.FunctionDef):
            if any(_decorateur(d) not in DECORATEURS_PERMIS for d in n.decorator_list):
                ecartees["décorée"] += 1
                continue
            g = copie(n, False)
            if not courte(g):
                ecartees["longue, générateur ou imbriquée"] += 1
                continue
            yield g, None
        elif isinstance(n, ast.ClassDef):
            for m in n.body:
                if not isinstance(m, ast.FunctionDef) or m.name.startswith("__"):
                    continue
                decos = [_decorateur(d) for d in m.decorator_list]
                if any(d not in DECORATEURS_PERMIS for d in decos):
                    ecartees["méthode décorée"] += 1
                    continue
                retirer = "staticmethod" not in decos
                if retirer:
                    a = m.args.posonlyargs + m.args.args
                    if not a or any(isinstance(x, ast.Name) and x.id == a[0].arg for x in ast.walk(m)):
                        ecartees["méthode qui lit son objet"] += 1
                        continue
                g = copie(m, retirer)
                if not courte(g):
                    ecartees["méthode longue, générateur ou imbriquée"] += 1
                    continue
                yield g, n.name

def collecter(base: str, journal=print):
    """Les fonctions candidates d'une base, côté train de P3 seulement : courtes, pures par l'arbre, non triviales. Rend (candidates,
    écartées par raison). Chaque candidate : id, base, chemin, projet, entree, parametres, setup, code, docstring, annotations,
    défauts, exemples de doctest."""
    from types import SimpleNamespace

    import takalaya as tk
    from code_sachable.corpus_io import entrees_de_doctest, est_fichier_de_test
    from connaissance.sources import BASES as DOSSIER_BASES
    from connaissance.successions import charger_preparation, cotes_des_fichiers
    a = tk.Archive.open(str(DOSSIER_BASES / f"code-{base}.rkyv"))
    fichiers = json.loads((DOSSIER_BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))
    cotes = cotes_des_fichiers(base, SimpleNamespace(fichiers=fichiers), charger_preparation())
    ecartees: Counter = Counter()
    sortie = []
    for fi in fichiers:
        if cotes.get(fi["calque"]) != "train":
            ecartees["fichier hors du côté train"] += 1
            continue
        if est_fichier_de_test(fi["chemin"]):
            continue
        texte = a.source(fi["calque"]) or ""
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        lignes = texte.splitlines()
        M = None
        for n, classe in fonctions_du_fichier(arbre, lignes, ecartees):
            args = n.args
            if args.kwonlyargs and any(d is None for d in args.kw_defaults):
                ecartees["paramètre nommé obligatoire"] += 1
                continue
            premiers = [x.arg for x in args.posonlyargs + args.args]
            if premiers and premiers[0] in ("self", "cls", "mcs", "klass"):
                ecartees["méthode (self / cls)"] += 1
                continue
            r = triviale(n)
            if r:
                ecartees[f"triviale : {r}"] += 1
                continue
            if M is None:
                M = Module(arbre)
            try:
                raison, fonctions, constantes, imports = purete(n, M)
            except RecursionError:
                raison = "récursion de l'analyse"
            if raison:
                ecartees["impure : " + raison.split(" : ")[0].split(" → ")[-1]] += 1
                continue
            setup, code = mini_programme(arbre, n, M, fonctions, constantes, imports)
            obligatoires = len(premiers) - len(args.defaults)
            defauts = [None] * obligatoires + [ast.unparse(d) for d in args.defaults]
            doc = ast.get_docstring(n) or ""
            sortie.append({
                "id": f"i4/corpus/{base}/{fi['chemin']}::{classe + '.' if classe else ''}{n.name}", "classe": classe, "base": base, "chemin": fi["chemin"], "projet": fi["projet"],
                "entree": n.name, "parametres": premiers, "obligatoires": obligatoires, "setup": setup, "code": code,
                "docstring": doc, "annotations": [ast.unparse(x.annotation) if x.annotation is not None else None
                                                  for x in args.posonlyargs + args.args],
                "defauts": defauts, "doctest": [e for e, _ in entrees_de_doctest(doc, n.name)][:12],
            })
            ecartees["candidate"] += 1
    journal(f"{base} : {len(fichiers)} fichiers, {len(sortie)} fonctions candidates ; {dict(ecartees.most_common(12))}")
    return sortie, ecartees


# ═══════════════════════════════ 3. les entrées d'essai ═══════════════════════════════

SORTES = ("int", "str", "list_int", "float", "list_str", "bool", "dict_str_int", "tuple_int", "list_float", "bytes",
          "list_list_int", "set_int", "none")
CHAINES = ("hello world", "Hello", "foo_bar", "CamelCaseName", "a,b,c", "  spaced out  ", "x1y2z3", "123", "path/to/file.txt",
           "", "ABC def", "snake_case_name", "3.14", "user@example.com", "The quick brown fox", "aAbB", "key=value", "line1\nline2",
           "été", "0x1f", "a-b-c", "Mixed Case Words", "  ", "abcabc", "racecar", "1,234", "v1.2.3", "<b>bold</b>", "a.b.c")
MOTS = ("apple", "Banana", "cherry", "x", "", "foo bar", "42", "ab", "Zeta", "hello", "a_b", "Q")

NOMS_ENTIERS = re.compile(r"^(n|i|j|k|m|num|number|count|size|length|len|width|height|index|idx|pos|position|start|end|stop|step|"
                          r"depth|level|base|bits|nbits|nbytes|year|month|day|hour|minute|minutes|second|seconds|offset|limit|times|"
                          r"digits|precision|places|ndigits|maxlen|max_len|maxsize|indent|tabsize|lineno|col|row|column|num_\w+|"
                          r"n_\w+|\w+_(count|size|len|length|index|idx|num|width|height|number|level|bits|pos))$")
NOMS_CHAINES = re.compile(r"^(s|st|string|text|txt|name|word|line|path|filename|fname|prefix|suffix|sep|separator|char|c|ch|key|"
                          r"pattern|fmt|format|msg|message|url|uri|title|label|tag|value_str|source|src|data_str|word|token|"
                          r"identifier|ident|host|hostname|domain|email|query|header|content|body|code|encoding|chars|"
                          r"\w+_(name|str|string|text|path|key|prefix|suffix|char|sep|url|id|line|word))$")
NOMS_LISTES = re.compile(r"^(items|values|seq|sequence|lst|list|l|arr|array|elements|elems|nums|numbers|xs|ys|data|iterable|it|"
                         r"vals|args|parts|pieces|chunks|entries|rows|vector|vec|v)$")
NOMS_LISTES_CHAINES = re.compile(r"^(names|words|lines|strings|strs|tokens|keys|labels|tags|paths|fields|columns|headers|args)$")
NOMS_DICTS = re.compile(r"^(d|dct|dic|dict|mapping|mapper|kwargs|attrs|attributes|headers|options|opts|params|config|cfg|env|"
                        r"table|counts|kw|meta|metadata)$")
NOMS_BOOLEENS = re.compile(r"^(flag|strict|reverse|verbose|quiet|force|recursive|(is|has|use|allow|enable|ignore|keep|with|"
                           r"skip|include|exclude|strip|raw|lower|upper|unique)_?\w*)$")
NOMS_FLOTTANTS = re.compile(r"^(x|y|z|t|ratio|rate|alpha|beta|gamma|scale|factor|weight|prob|p|q|angle|theta|temp|temperature|"
                            r"value|val|amount|price|r|g|h|lat|lon|a|b|f|delta|eps|epsilon|tol|tolerance|frac|fraction|percent)$")
NOMS_TUPLES = re.compile(r"^(pair|point|pt|coord|coords|rgb|color|colour|version|tup|tpl|span|interval|range_)$")


def _sorte_d_annotation(texte: str | None) -> list[str]:
    """Les sortes qu'une annotation désigne : `int` → [int] ; `list[str]` → [list_str] ; `Optional[float]` → [float] ;
    `Union[int, float]` → [int, float] ; une classe inconnue → []."""
    if not texte:
        return []
    t = texte.replace("typing.", "").replace(" ", "")
    t = re.sub(r"^Optional\[(.*)\]$", r"\1", t)
    t = re.sub(r"\|None$|^None\|", "", t)
    sortie = []
    for morceau in re.split(r"\|", t) if "[" not in t else [t]:
        m = morceau.lower()
        if m.startswith("union["):
            for x in m[6:-1].split(","):
                sortie += _sorte_d_annotation(x)
            continue
        if m in ("int", "integer", "sizet"):
            sortie.append("int")
        elif m in ("float", "real", "number"):
            sortie += ["float", "int"]
        elif m in ("str", "anystr", "text", "unicode"):
            sortie.append("str")
        elif m == "bool":
            sortie.append("bool")
        elif m in ("bytes", "bytearray", "byteslike"):
            sortie.append("bytes")
        elif re.match(r"^(list|sequence|iterable|collection|mutablesequence|iterator)", m):
            if "[str]" in m:
                sortie.append("list_str")
            elif "[float]" in m:
                sortie.append("list_float")
            elif "[list" in m or "[sequence" in m:
                sortie.append("list_list_int")
            else:
                sortie += ["list_int", "list_str"]
        elif m.startswith("tuple"):
            sortie.append("tuple_int")
        elif m.startswith(("dict", "mapping", "mutablemapping")):
            sortie.append("dict_str_int")
        elif m.startswith(("set", "frozenset", "abstractset")):
            sortie.append("set_int")
    return sortie


def _sorte_d_un_defaut(texte: str | None) -> list[str]:
    if texte is None:
        return []
    try:
        v = ast.literal_eval(texte)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return []
    if isinstance(v, bool):
        return ["bool"]
    if isinstance(v, int):
        return ["int"]
    if isinstance(v, float):
        return ["float"]
    if isinstance(v, str):
        return ["str"]
    if isinstance(v, bytes):
        return ["bytes"]
    if isinstance(v, (list, tuple)):
        return ["list_str" if v and isinstance(v[0], str) else "list_int"]
    if isinstance(v, dict):
        return ["dict_str_int"]
    return []


def _sorte_d_un_nom(nom: str) -> list[str]:
    n = nom.lower().lstrip("_")
    for motif, sortes in ((NOMS_BOOLEENS, ["bool"]), (NOMS_ENTIERS, ["int"]), (NOMS_LISTES_CHAINES, ["list_str"]),
                          (NOMS_CHAINES, ["str"]), (NOMS_DICTS, ["dict_str_int"]), (NOMS_TUPLES, ["tuple_int"]),
                          (NOMS_LISTES, ["list_int", "list_str"]), (NOMS_FLOTTANTS, ["int", "float"])):
        if motif.match(n):
            return sortes
    if len(n) > 3 and n.endswith("s"):
        return ["list_str", "list_int"]
    return []


SORTES_RATTRAPAGE = ("str_nombre", "list_paires", "dict_str_str", "str_mots", "list_str_nombres", "tuple_str")


def sortes_du_parametre(nom: str, annotation: str | None, defaut: str | None, sup: tuple = ()) -> list[str]:
    """Les sortes d'un paramètre, de la plus probable à la moins probable : annotation, défaut, nom, puis toutes les autres
    (`sup` : des sortes ajoutées à la fin, au rattrapage)."""
    vues = []
    for s in _sorte_d_annotation(annotation) + _sorte_d_un_defaut(defaut) + _sorte_d_un_nom(nom) + list(SORTES) + list(sup):
        if s not in vues:
            vues.append(s)
    return vues


def valeur_d_essai(sorte: str, rng: random.Random):
    """Une valeur de la sorte, tirée parmi des valeurs ordinaires (petits entiers, mots, chaînes à séparateurs…)."""
    if sorte == "int":
        return rng.choice([0, 1, 2, 3, 4, 5, 7, 8, 10, 12, 16, 42, 100, 255, -1, -3, 1000, 9, 6, 31])
    if sorte == "float":
        return rng.choice([0.0, 0.5, 1.5, 2.25, -1.75, 3.14159, 10.0, 0.1, 100.5, -0.25, 7.0])
    if sorte == "str":
        return rng.choice(CHAINES)
    if sorte == "bool":
        return rng.random() < 0.5
    if sorte == "bytes":
        return rng.choice([b"hello", b"\x00\x01\xff", b"", b"abc def", b"\x7fELF", b"GIF89a"])
    if sorte == "none":
        return None
    if sorte == "list_int":
        return [rng.randint(-5, 20) for _ in range(rng.randint(0, 7))]
    if sorte == "list_float":
        return [round(rng.uniform(-5, 10), 2) for _ in range(rng.randint(0, 6))]
    if sorte == "list_str":
        return [rng.choice(MOTS) for _ in range(rng.randint(0, 5))]
    if sorte == "list_list_int":
        m = rng.randint(1, 3)
        return [[rng.randint(-3, 9) for _ in range(m)] for _ in range(rng.randint(0, 4))]
    if sorte == "tuple_int":
        return tuple(rng.randint(0, 9) for _ in range(rng.randint(1, 4)))
    if sorte == "dict_str_int":
        return {rng.choice(MOTS) or "k": rng.randint(0, 9) for _ in range(rng.randint(0, 4))}
    if sorte == "set_int":
        return {rng.randint(0, 9) for _ in range(rng.randint(0, 5))}
    if sorte == "str_nombre":
        return rng.choice(["0", "1", "42", "-7", "3.5", "1e3", "007", "255", "12345", "0.25"])
    if sorte == "list_paires":
        return [(rng.choice(MOTS) or "k", rng.randint(0, 9)) for _ in range(rng.randint(0, 4))]
    if sorte == "dict_str_str":
        return {rng.choice(MOTS) or "k": rng.choice(MOTS) for _ in range(rng.randint(0, 4))}
    if sorte == "str_mots":
        return " ".join(rng.choice(MOTS) for _ in range(rng.randint(1, 5)))
    if sorte == "list_str_nombres":
        return [str(rng.randint(-5, 99)) for _ in range(rng.randint(0, 5))]
    if sorte == "tuple_str":
        return tuple(rng.choice(MOTS) for _ in range(rng.randint(1, 4)))
    return None


def combinaisons(listes: list[list[str]], k: int) -> list[tuple[str, ...]]:
    """Les k combinaisons de sortes de plus petit rang total (somme des rangs dans chaque liste), dans l'ordre : la première est la
    devinée pour tous les paramètres. Exemple : [[int, str], [str, int]] → (int, str), (str, str), (int, int), (str, int)."""
    import heapq
    if not listes:
        return [()]
    depart = (0,) * len(listes)
    tas, vus, sortie = [(0, depart)], {depart}, []
    while tas and len(sortie) < k:
        cout, rangs = heapq.heappop(tas)
        sortie.append(tuple(listes[i][r] for i, r in enumerate(rangs)))
        for i in range(len(listes)):
            if rangs[i] + 1 < len(listes[i]):
                r2 = rangs[:i] + (rangs[i] + 1,) + rangs[i + 1:]
                if r2 not in vus:
                    vus.add(r2)
                    heapq.heappush(tas, (cout + 1, r2))
    return sortie


def graine(texte: str) -> int:
    return int(hashlib.blake2b(texte.encode(), digest_size=8).hexdigest(), 16)


# ═══════════════════════════════ 4. l'oracle et la tâche ═══════════════════════════════

def oracle(bac, programme: str, entree: str, appels_textes: list[str], niveaux: list[str], delai: float = 0.5) -> dict:
    """La table de l'oracle (format de `juge_strict.table_oracle`) : chaque appel exécuté deux fois, la seconde dans l'ordre inverse ;
    gardé quand la référence rend deux fois la même valeur littérale."""
    from code_sachable.juge_strict import _executer, _relire, egal
    r1 = _executer(bac, programme, appels_textes, delai)
    garder = [i for i, (e, _) in enumerate(r1) if e == "valeur"]
    inverse = list(reversed(garder))
    r2 = _executer(bac, programme, [appels_textes[i] for i in inverse], delai)
    seconde = {i: r for i, r in zip(inverse, r2)}
    appels, niv, valeurs, instables = [], [], [], []
    for i in garder:
        e2, v2 = seconde[i]
        if e2 != "valeur":
            continue
        if not egal(_relire(r1[i][1]), _relire(v2), 0.0):
            instables.append(appels_textes[i])
            continue
        appels.append(appels_textes[i])
        niv.append(niveaux[i])
        valeurs.append(r1[i][1])
    exceptions = Counter(v for e, v in r1 if e == "exception")
    return {"appels": appels, "niveaux": niv, "valeurs": valeurs, "tirees": len(appels_textes),
            "hors_domaine": len(appels_textes) - len(appels) - len(instables), "non_deterministe": bool(instables),
            "differences_entre_executions": instables[:5], "exceptions": dict(exceptions.most_common(3))}


def _args_de_l_appel(appel: str) -> list | None:
    try:
        e = ast.parse(appel, mode="eval").body
        return [ast.literal_eval(a) for a in e.args]
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError, AttributeError):
        return None


def construire(base_tache: dict, table: dict, rng: random.Random, exclus_visibles: set[str] | None = None,
               visibles_imposes: list[int] | None = None) -> tuple[dict | None, str]:
    """La tâche (3 assertions visibles, 20 à 40 cachées) tirée d'une table de l'oracle, ou (None, raison d'écart).

    Visibles : des entrées de niveau « test » ou « proche » d'abord, aux sorties distinctes, courtes ; cachées : d'autres entrées tirées
    au hasard (graine de la tâche), courtes."""
    from code_sachable.juge_strict import _relire
    from code_sachable.taches import litteraux_et_types
    if table["non_deterministe"]:
        return None, "non déterministe"
    n = len(table["appels"])
    if n < VISIBLES + CACHEES_MIN:
        return None, "moins de 23 entrées dans le domaine"
    sorties = [table["valeurs"][i] for i in range(n)]
    compte = Counter(sorties)
    plus_frequente = compte.most_common(1)[0][1]
    valeurs = [_relire(v) for v in sorties]
    booleen = all(isinstance(v, bool) for v in valeurs)
    # un prédicat est gardé jusqu'à 95 % d'une même sortie, s'il a au moins 3 entrées de l'autre (règle des prédicats, ajoutée au
    # troisième passage : `is_woodall` sur des entiers tirés rend False 9 fois sur 10) ; une autre fonction jusqu'à 85 %
    if booleen:
        if len(compte) < 2 or plus_frequente > 0.95 * n or n - plus_frequente < 3:
            return None, "sorties presque constantes"
    elif len(compte) < 3 or plus_frequente > 0.85 * n:
        return None, "sorties presque constantes"
    # identité : la sortie égale à un argument sur presque toutes les entrées
    args = [_args_de_l_appel(a) for a in table["appels"]]
    if args and all(a is not None for a in args[:50]):
        for p in range(min(len(a) for a in args if a is not None)):
            if sum(1 for a, v in zip(args, valeurs) if a is not None and p < len(a) and type(a[p]) is type(v) and a[p] == v) > 0.9 * n:
                return None, "rend un argument presque toujours"
    entree = base_tache["entree"]

    def assertion(i: int) -> str:
        return f"assert {table['appels'][i]} == {table['valeurs'][i]}"

    exclus_visibles = exclus_visibles or set()
    if visibles_imposes is not None:
        visibles = visibles_imposes
    else:
        ordre = sorted(range(n), key=lambda i: ({"test": 0, "proche": 1, "voisin": 2, "large": 3}.get(table["niveaux"][i], 4),
                                                rng.random()))
        visibles, vues = [], set()
        for i in ordre:
            if len(table["appels"][i]) > LONGUEUR_VISIBLE or len(table["valeurs"][i]) > LONGUEUR_VISIBLE:
                continue
            if table["valeurs"][i] in vues or table["appels"][i] in exclus_visibles:
                continue
            vues.add(table["valeurs"][i])
            visibles.append(i)
            if len(visibles) == VISIBLES:
                break
        # un prédicat n'a que deux sorties (True, False) : la troisième visible répète une sortie déjà montrée (correctif du
        # 3 novembre au soir ; avant, toute fonction à moins de 3 sorties distinctes était écartée ici)
        for i in ordre if len(visibles) < VISIBLES else ():
            if i in visibles or len(table["appels"][i]) > LONGUEUR_VISIBLE or len(table["valeurs"][i]) > LONGUEUR_VISIBLE \
                    or table["appels"][i] in exclus_visibles:
                continue
            visibles.append(i)
            if len(visibles) == VISIBLES:
                break
    if len(visibles) < VISIBLES:
        return None, "pas 3 entrées visibles courtes aux sorties distinctes"
    reste = [i for i in range(n) if i not in visibles and len(assertion(i)) <= LONGUEUR_CACHEE]
    rng.shuffle(reste)
    if booleen:
        # les cachées d'un prédicat contiennent la sortie rare (jusqu'à 5 fois) : sans elle, `return False` passerait le juge
        rare = compte.most_common()[-1][0]
        devant = [i for i in reste if table["valeurs"][i] == rare][:5]
        reste = devant + [i for i in reste if i not in devant]
    caches = sorted(reste[:CACHEES_MAX])
    if len(caches) < CACHEES_MIN:
        return None, "moins de 20 assertions cachées courtes"
    tests = [assertion(i) for i in visibles]
    enonce = base_tache["enonce"]
    lit, types, elements = litteraux_et_types(tests, entree, enonce)
    t = {k: v for k, v in base_tache.items()}
    t.update({"tests": tests, "tests_caches": [assertion(i) for i in caches], "litteraux": [repr(v) for v in lit],
              "types_parametres": types, "types_elements": elements, "analysable": True,
              "sorties_distinctes": len(compte), "entrees_oracle": n})
    return t, "gardée"


def enonce_de(doc: str, nom: str) -> tuple[str, str]:
    """(énoncé, source) : la première phrase de la docstring, sinon le nom de la fonction en mots (`camel_to_snake` → « camel to snake »)."""
    from code_sachable.enonce import premiere_phrase
    if doc.strip():
        p = premiere_phrase(doc).strip()
        if len(p) >= 8:
            return p, "docstring"
    mots = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", nom).replace("_", " ").strip().lower()
    return mots, "nom"


# ═══════════════════════════════ 5. le traitement d'une fonction du corpus ═══════════════════════════════

def traiter_candidate(c: dict, bac, rattrapage: bool = False) -> tuple[dict | None, dict | None, str]:
    """(tâche, table, raison) pour une fonction candidate : appels de départ (doctest, sinon essais), 250 entrées tirées, oracle,
    tâche.

    `rattrapage` (second passage sur les fonctions écartées au premier par « aucune combinaison » ou « sorties presque constantes ») :
    64 combinaisons au lieu de 16, 4 valeurs par combinaison, les sortes de `SORTES_RATTRAPAGE` en plus, et la combinaison gardée est
    celle dont les sorties sont les plus variées (au premier passage : la première dont les 3 sorties ne sont pas toutes égales)."""
    from code_sachable.juge_strict import entrees_generees
    programme = c["setup"] + c["code"]
    entree = c["entree"]
    rng = random.Random(graine(c["id"]) + (1 if rattrapage else 0))
    depart: list[str] = []
    if c.get("doctest"):
        depart = [f"{entree}({a})" for a in c["doctest"]]
        r = bac.appels(programme, depart, delai_programme=5.0)
        if isinstance(r, str):
            return None, None, f"le module ne s'exécute pas : {r}"
        depart = [a for a, (e, _) in zip(depart, r) if e == "valeur"]
        source_entrees = "doctest"
    if len(depart) < 2:
        source_entrees = "essais (rattrapage)" if rattrapage else "essais"
        k = c["obligatoires"]
        if k > 4:
            return None, None, "plus de 4 paramètres obligatoires"
        sup = SORTES_RATTRAPAGE if rattrapage else ()
        listes = [sortes_du_parametre(p, an, d, sup) for p, an, d in zip(c["parametres"][:k], c["annotations"][:k], c["defauts"][:k])]
        combos = combinaisons(listes, 64 if rattrapage else ESSAIS) if k else [()]
        n_par = 4 if rattrapage else 3
        appels, qui = [], []
        for j, combo in enumerate(combos):
            for _ in range(n_par):
                vals = [valeur_d_essai(s, rng) for s in combo]
                appels.append(f"{entree}({', '.join(repr(v) for v in vals)})")
                qui.append(j)
        r = bac.appels(programme, appels, delai_programme=5.0)
        if isinstance(r, str):
            return None, None, f"le module ne s'exécute pas : {r}"
        par_combo: dict[int, list] = {}
        for a, j, (e, v) in zip(appels, qui, r):
            par_combo.setdefault(j, []).append((a, e, v))
        choisi = None
        if rattrapage:
            meilleure = (0, 0)
            for j in range(len(combos)):
                ok = [(a, v) for a, e, v in par_combo.get(j, []) if e == "valeur"]
                note = (len({v for _, v in ok}), len(ok))
                if len(ok) >= 3 and note > meilleure:
                    choisi, meilleure = j, note
        for j in range(len(combos)) if not rattrapage else ():
            res = par_combo.get(j, [])
            ok = [(a, v) for a, e, v in res if e == "valeur"]
            if len(ok) == 3 and (len({v for _, v in ok}) > 1 or choisi is None):
                if len({v for _, v in ok}) > 1:
                    choisi = j
                    break
                choisi = j if choisi is None else choisi
        if choisi is None:
            etats = Counter(e for e, _ in r)
            if etats.get("non_littéral"):
                return None, None, "rend une valeur non littérale"
            return None, None, "aucune combinaison de sortes ne s'exécute"
        depart = [a for a, e, _ in par_combo[choisi] if e == "valeur"]
    enonce, source_enonce = enonce_de(c.get("docstring") or "", entree)
    pseudo = {"id": c["id"], "entree": entree, "tests": [f"assert {a} == 0" for a in depart], "tests_caches": []}
    gen = entrees_generees(pseudo)
    appels = [a for a, _ in gen]
    niveaux = [n for _, n in gen]
    table = oracle(bac, programme, entree, appels, niveaux)
    base_tache = {"id": c["id"], "jeu": "i4-corpus", "cote": "train", "source": "corpus", "enonce": enonce,
                  "enonce_source": source_enonce, "entree": entree, "parametres": c["parametres"], "code": c["code"],
                  "setup": c["setup"], "base": c["base"], "chemin": c["chemin"], "projet": c["projet"],
                  "entrees_de_depart": source_entrees, "reference_verte": True}
    t, raison = construire(base_tache, table, rng)
    if t is None:
        return None, None, raison
    (etat, exc), = bac.tester([c["code"]], t["tests"] + t["tests_caches"], c["setup"])
    if etat != "vert":
        return None, None, f"référence rouge sur ses propres assertions : {etat} {exc}"
    table = {"id": t["id"], **table}
    return t, table, "gardée"


class Ecrivain:
    """Écrit les tâches et les tables par morceaux de `PAR_MORCEAU` (jamais une grande liste en mémoire)."""

    def __init__(self, prefixe: str):
        self.prefixe = prefixe
        self.k = 0
        self.n = 0
        self.f_t = self.f_o = None

    def ecrire(self, t: dict, table: dict) -> None:
        if self.f_t is None or self.n % PAR_MORCEAU == 0:
            self.fermer()
            self.f_t = gzip.open(SORTIE / f"taches-{self.prefixe}-{self.k:03d}.jsonl.gz", "wt", encoding="utf-8")
            self.f_o = gzip.open(SORTIE / f"oracle-{self.prefixe}-{self.k:03d}.jsonl.gz", "wt", encoding="utf-8")
            self.k += 1
        self.f_t.write(json.dumps(t, ensure_ascii=False) + "\n")
        self.f_o.write(json.dumps(table, ensure_ascii=False) + "\n")
        self.n += 1
        if self.n % 50 == 0:
            self.f_t.flush()
            self.f_o.flush()

    def fermer(self) -> None:
        for f in (self.f_t, self.f_o):
            if f is not None:
                f.close()
        self.f_t = self.f_o = None


def _borner_memoire(octets: int = 6 << 30) -> None:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (octets, octets))
    except (ValueError, OSError):
        pass


RAISONS_RATTRAPABLES = ("aucune combinaison de sortes ne s'exécute", "sorties presque constantes", "rend un argument presque toujours",
                        "pas 3 entrées visibles courtes aux sorties distinctes", "moins de 23 entrées dans le domaine")


def ids_a_rattraper(passage: str = "corpus", raisons: tuple = RAISONS_RATTRAPABLES) -> set[str]:
    """Les fonctions écartées au passage `passage` (« corpus » : le premier ; « corpus-rattrapage » : le second) pour une des
    `raisons` (par défaut : celles qui tiennent au choix des entrées, `RAISONS_RATTRAPABLES`)."""
    ids = set()
    for p in sorted(SORTIE.glob(f"ecartees-{passage}-r*.jsonl.gz")):
        if not re.fullmatch(rf"ecartees-{passage}-r\d+\.jsonl\.gz", p.name):
            continue                                    # pas les écartées d'un autre passage
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for l in f:
                e = json.loads(l)
                if e["raison"] in raisons:
                    ids.add(e["id"])
    return ids


def _ouvrier_corpus(rang: int, ouvriers: int, chemin_candidates: str, limite: int | None, rattrapage: bool = False,
                    reprise: bool = False) -> None:
    """`reprise` : troisième passage, après le correctif des prédicats dans `construire` — les fonctions écartées au rattrapage
    parce qu'elles n'avaient pas 3 sorties distinctes à montrer (mode rattrapage)."""
    from code_sachable.bac import Bac
    _borner_memoire()
    nom = "corpus-rattrapage" if rattrapage else "corpus"
    a_rattraper = None
    if reprise:
        # premier correctif (prédicats, 3 visibles) : « corpus-reprise » ; second (prédicats jusqu'à 95 %) : « corpus-predicats »
        premier = not fichiers_de_taches("corpus-reprise")
        nom = "corpus-reprise" if premier else "corpus-predicats"
        a_rattraper = ids_a_rattraper("corpus-rattrapage", ("pas 3 entrées visibles courtes aux sorties distinctes",) if premier
                                      else ("sorties presque constantes",))
        rattrapage = True
    elif rattrapage:
        a_rattraper = ids_a_rattraper()
    ec = Ecrivain(f"{nom}-r{rang}")
    raisons: Counter = Counter()
    t0 = time.perf_counter()
    journal = open(SORTIE / f"journal-{nom}-r{rang}.txt", "w", encoding="utf-8")
    ecartees = gzip.open(SORTIE / f"ecartees-{nom}-r{rang}.jsonl.gz", "wt", encoding="utf-8")
    bac = Bac(delai=0.5)
    try:
        with gzip.open(chemin_candidates, "rt", encoding="utf-8") as f:
            for k, ligne in enumerate(f):
                if limite is not None and k >= limite:
                    break
                if k % ouvriers != rang:
                    continue
                c = json.loads(ligne)
                if a_rattraper is not None and c["id"] not in a_rattraper:
                    continue
                if k % (200 * ouvriers) == rang:
                    bac._arreter()                        # un fils neuf de temps en temps
                try:
                    t, table, raison = traiter_candidate(c, bac, rattrapage)
                except Exception as x:                    # noqa: BLE001 — une erreur sur une fonction n'arrête pas l'ouvrier
                    t, table, raison = None, None, f"erreur : {type(x).__name__}"
                raisons[raison.split(" : ")[0]] += 1
                if t is not None:
                    ec.ecrire(t, table)
                else:
                    ecartees.write(json.dumps({"id": c["id"], "raison": raison}, ensure_ascii=False) + "\n")
                if k % (100 * ouvriers) == rang:
                    journal.write(f"{k} {round(time.perf_counter() - t0)} s {dict(raisons)}\n")
                    journal.flush()
    finally:
        bac._arreter()
        ec.fermer()
        ecartees.close()
        journal.write(f"fin {round(time.perf_counter() - t0)} s {dict(raisons)}\n")
        journal.close()
    (SORTIE / f"bilan-{nom}-r{rang}.json").write_text(json.dumps({"raisons": dict(raisons), "gardées": ec.n,
                                                                   "secondes": round(time.perf_counter() - t0)},
                                                                  ensure_ascii=False, indent=1), encoding="utf-8")


def lancer_corpus(ouvriers: int, limite: int | None, rattrapage: bool = False, reprise: bool = False) -> None:
    """Collecte les candidates (dédoublonnées par le texte de la fonction et de son préambule), puis les traite en `ouvriers`
    processus. `rattrapage` : second passage sur les écartées du premier (`ids_a_rattraper`, `traiter_candidate(rattrapage=True)`)."""
    import multiprocessing as mp
    SORTIE.mkdir(parents=True, exist_ok=True)
    chemin = SORTIE / "candidates-corpus.jsonl.gz"
    t0 = time.perf_counter()
    if not chemin.exists():
        ecarts: Counter = Counter()
        vus: set[str] = set()
        doublons = 0
        with gzip.open(str(chemin) + ".tmp", "wt", encoding="utf-8") as f:
            for base in BASES_CORPUS:
                cands, e = collecter(base)
                ecarts.update(e)
                for c in cands:
                    cle = hashlib.blake2b((c["setup"] + c["code"]).encode(), digest_size=16).hexdigest()
                    if cle in vus:
                        doublons += 1
                        continue
                    vus.add(cle)
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
                del cands
        Path(str(chemin) + ".tmp").rename(chemin)
        (SORTIE / "candidates-corpus.bilan.json").write_text(json.dumps(
            {"écartées par l'arbre": dict(ecarts.most_common()), "doublons": doublons, "candidates uniques": len(vus),
             "secondes": round(time.perf_counter() - t0)}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"candidates : {len(vus)} uniques ({doublons} doublons) en {time.perf_counter() - t0:.0f} s", flush=True)
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_ouvrier_corpus, args=(r, ouvriers, str(chemin), limite, rattrapage, reprise))
             for r in range(ouvriers)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    print(f"corpus fait en {time.perf_counter() - t0:.0f} s", flush=True)


# ═══════════════════════════════ 6. les variantes de MBPP train ═══════════════════════════════

VARIANTES_PAR_TACHE = 12


def lancer_variantes(par_tache: int = VARIANTES_PAR_TACHE, limite: int | None = None, seulement_sans_variante: bool = False,
                     debut: int = 0) -> None:
    """Pour chaque tâche de MBPP train (`mbpp-full`, côté « train », référence verte) : 250 entrées tirées des tests
    (`juge_strict.entrees_generees`), l'oracle de la référence, puis `par_tache` variantes : 3 assertions visibles neuves (niveau
    proche ou large, jamais une entrée écrite dans MBPP, jamais les mêmes visibles d'une variante à l'autre) et 20 à 40 cachées."""
    from code_sachable.bac import Bac
    from code_sachable.juge_strict import entrees_generees
    from code_sachable.taches import lire
    _borner_memoire()
    SORTIE.mkdir(parents=True, exist_ok=True)
    taches = [t for t in lire("mbpp-full") if t["cote"] == "train" and t.get("reference_verte") and t.get("analysable")]
    taches = taches[:limite]
    nom = "mbpp-variantes"
    deja: dict[str, set] = {}
    if seulement_sans_variante:
        # second passage (après le correctif des prédicats) : seulement les tâches qui n'ont encore aucune variante
        faites_avant = {t["origine"] for t in lire_taches("mbpp-variantes")}
        taches = [t for t in taches if t["id"] not in faites_avant]
        nom = "mbpp-variantes-b" if not fichiers_de_taches("mbpp-variantes-b") else "mbpp-variantes-c"
    if debut:
        # un passage qui allonge la liste des variantes (v20, v21… quand v0–v19 sont faites) : les appels déjà montrés par une
        # variante écrite ne sont plus candidats à être visibles
        nom = f"mbpp-variantes-v{debut}"
        deja: dict[str, set] = {}
        for x in lire_taches("mbpp-variantes"):
            for a in x["tests"]:
                deja.setdefault(x["origine"], set()).add(a[len("assert "):].rsplit(" == ", 1)[0])
    ec = Ecrivain(nom)
    raisons: Counter = Counter()
    t0 = time.perf_counter()
    ecartees = gzip.open(SORTIE / f"ecartees-{nom}.jsonl.gz", "wt", encoding="utf-8")
    with Bac(delai=0.5) as bac:
        for k, t in enumerate(taches):
            if k % 100 == 99:
                bac._arreter()
            gen = entrees_generees(t)
            appels = [a for a, _ in gen]
            niveaux = [n for _, n in gen]
            programme = (t.get("setup") or "") + "\n" + t["code"]
            table = oracle(bac, programme, t["entree"], appels, niveaux)
            # les entrées écrites dans MBPP (niveau « test ») ne sont jamais visibles ; une variante = 3 visibles neuves
            rng = random.Random(graine(t["id"]))
            montres = deja.get(t["id"], set())
            candidates = [i for i in range(len(table["appels"])) if table["niveaux"][i] in ("proche", "large", "voisin")
                          and len(table["appels"][i]) <= LONGUEUR_VISIBLE and len(table["valeurs"][i]) <= LONGUEUR_VISIBLE
                          and table["appels"][i] not in montres]
            candidates.sort(key=lambda i: ({"proche": 0, "voisin": 1, "large": 2}[table["niveaux"][i]], rng.random()))
            utilises: set[int] = set()
            faites = 0
            for v in range(debut, par_tache):
                visibles, sorties = [], set()
                for i in candidates:
                    if i in utilises or table["valeurs"][i] in sorties:
                        continue
                    visibles.append(i)
                    sorties.add(table["valeurs"][i])
                    if len(visibles) == VISIBLES:
                        break
                for i in candidates if len(visibles) < VISIBLES else ():      # un prédicat : une sortie répétée (voir `construire`)
                    if i not in utilises and i not in visibles:
                        visibles.append(i)
                        if len(visibles) == VISIBLES:
                            break
                if len(visibles) < VISIBLES:
                    raisons["plus assez d'entrées neuves"] += 1
                    break
                utilises.update(visibles)
                base_tache = {"id": f"i4/mbpp-variante/{t['id'].split('/')[-1]}/v{v}", "jeu": "i4-mbpp-variante", "cote": "train",
                              "source": "mbpp-variante", "origine": t["id"], "enonce": t["enonce"], "enonce_source": "mbpp",
                              "entree": t["entree"], "parametres": t["parametres"], "code": t["code"], "setup": t.get("setup", ""),
                              "reference_verte": True}
                tv, raison = construire(base_tache, table, random.Random(graine(base_tache["id"])), visibles_imposes=visibles)
                raisons[raison] += 1
                if tv is None:
                    ecartees.write(json.dumps({"id": base_tache["id"], "raison": raison}, ensure_ascii=False) + "\n")
                    break
                (etat, exc), = bac.tester([t["code"]], tv["tests"] + tv["tests_caches"], t.get("setup", ""))
                if etat != "vert":
                    raisons["référence rouge sur ses propres assertions"] += 1
                    continue
                ec.ecrire(tv, {"id": tv["id"], **table})
                faites += 1
            raisons[f"tâches MBPP avec au moins une variante"] += faites > 0
    ec.fermer()
    ecartees.close()
    b = {"tâches MBPP train": len(taches), "variantes gardées": ec.n, "raisons": dict(raisons),
         "secondes": round(time.perf_counter() - t0)}
    (SORTIE / f"bilan-{nom}.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False), flush=True)


# ═══════════════════════════════ 7. lire les tâches ═══════════════════════════════

def fichiers_de_taches(source: str | None = None) -> list[Path]:
    motif = f"taches-{source}-*.jsonl.gz" if source else "taches-*.jsonl.gz"
    return sorted(SORTIE.glob(motif))


def lire_taches(source: str | None = None):
    """Les tâches fabriquées, une par une (générateur). `source` : « corpus » ou « mbpp-variantes »."""
    for p in fichiers_de_taches(source):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for l in f:
                yield json.loads(l)


def lire_oracles(ids: set[str] | None = None) -> dict[str, dict]:
    sortie = {}
    for p in sorted(SORTIE.glob("oracle-*.jsonl.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for l in f:
                o = json.loads(l)
                if ids is None or o["id"] in ids:
                    sortie[o["id"]] = o
    return sortie


def tranche(choix: int | None) -> str:
    if choix is None:
        return "non mesurée"
    for lo, hi, nom in TRANCHES:
        if lo <= choix <= hi:
            return nom
    return "non mesurée"


# ═══════════════════════════════ 8. la difficulté : profondeur de la référence ═══════════════════════════════

def lancer_profondeur() -> None:
    """La profondeur de chaque tâche = le nombre de choix de sa référence dans les listes des tuteurs (`couverture.Mesureur`, C2 :
    une instruction, un gabarit ou un étage par expression, une feuille par nom ou littéral, une fin par bloc), avec le tuteur de
    l'énoncé (celui du solveur) ; plus `exprimable` à N = 20 et N = ∞. Réécrit chaque morceau avec `profondeur`, `pas`,
    `exprimable_20`, `exprimable` et `tranche` (= tranche de la profondeur à N = ∞).

    Nettoyage au passage : une tâche du corpus dont la référence est triviale au sens de `triviale` (règle « rend ses arguments
    emballés » ajoutée après le premier passage : `def _just_dispatcher(a, width): return (a,)`) est retirée et comptée."""
    from code_sachable.couverture import Mesureur
    from code_sachable.enonce import tuteurs_enonce
    t0 = time.perf_counter()
    T = tuteurs_enonce()
    print(f"tuteurs chargés en {time.perf_counter() - t0:.0f} s", flush=True)
    M = Mesureur(T)
    compte: Counter = Counter()
    retirees: Counter = Counter()
    for p in fichiers_de_taches():
        tmp = p.with_suffix(".tmp")
        with gzip.open(p, "rt", encoding="utf-8") as f, gzip.open(tmp, "wt", encoding="utf-8") as g:
            for l in f:
                t = json.loads(l)
                if t["source"] == "corpus":
                    f_ast = next((n for n in ast.parse(t["code"]).body if isinstance(n, ast.FunctionDef)), None)
                    r_triv = triviale(f_ast) if f_ast is not None else "illisible"
                    if r_triv:
                        retirees[r_triv] += 1
                        continue
                try:
                    r = M.mesurer(t)
                    t.update(profondeur=r["choix"]["∞"], pas=r["pas"], exprimable_20=r["exprimable"]["20"],
                             exprimable=r["exprimable"]["∞"])
                except Exception as x:                # noqa: BLE001
                    t.update(profondeur=None, pas=None, exprimable_20=False, exprimable=False,
                             erreur_profondeur=f"{type(x).__name__}")
                t["tranche"] = tranche(t["profondeur"])
                compte[t["tranche"]] += 1
                g.write(json.dumps(t, ensure_ascii=False) + "\n")
        tmp.replace(p)
        print(f"{p.name} : {dict(compte)} ; retirées {dict(retirees)} ({time.perf_counter() - t0:.0f} s)", flush=True)
    (SORTIE / "bilan-profondeur.json").write_text(json.dumps({"tranches": dict(compte), "retirées comme triviales": dict(retirees),
                                                             "secondes": round(time.perf_counter() - t0)},
                                                            ensure_ascii=False, indent=1), encoding="utf-8")


# ═══════════════════════════════ 9. la part résolue par le solveur à 100 programmes ═══════════════════════════════

def lancer_solveur(par_tranche: int, budget: int = 100, temps: float = 60.0, ouvriers: int = 1) -> None:
    """Un échantillon par source et par tranche (graine fixe) ; le solveur de l'énoncé (`recherche.py --mode solveur --tuteur enonce`)
    à `budget` programmes, filtré par les 3 assertions visibles ; un vert est jugé : assertions cachées (≥ 20), puis juge strict
    (table de l'oracle de la tâche, `juge_strict.juger_strict`)."""
    import multiprocessing as mp
    rng = random.Random(20261103)
    par_groupe: dict[tuple, list] = {}
    for t in lire_taches():
        par_groupe.setdefault((t["source"], t.get("tranche", "non mesurée")), []).append(t["id"])
    choisis = []
    for cle in sorted(par_groupe):
        ids = sorted(par_groupe[cle])
        rng.shuffle(ids)
        choisis += ids[:par_tranche]
    chemin_ids = SORTIE / f"solveur-b{budget}.ids.json"
    chemin_ids.write_text(json.dumps(choisis), encoding="utf-8")
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_ouvrier_solveur, args=(r, ouvriers, str(chemin_ids), budget, temps)) for r in range(ouvriers)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    resultats = []
    for r in range(ouvriers):
        with open(SORTIE / f"solveur-b{budget}.part{r}.jsonl", encoding="utf-8") as f:
            resultats += [json.loads(l) for l in f]
    with open(SORTIE / f"solveur-b{budget}.jsonl", "w", encoding="utf-8") as f:
        for x in sorted(resultats, key=lambda x: x["id"]):
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(json.dumps(bilan_solveur(resultats), ensure_ascii=False, indent=1), flush=True)


def _ouvrier_solveur(rang: int, ouvriers: int, chemin_ids: str, budget: int, temps: float) -> None:
    from code_sachable.bac import Bac
    from code_sachable.enonce import solveur_enonce, tuteurs_enonce
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict
    _borner_memoire(12 << 30)
    ids = json.loads(Path(chemin_ids).read_text(encoding="utf-8"))
    mien = {i for k, i in enumerate(ids) if k % ouvriers == rang}
    taches = [t for t in lire_taches() if t["id"] in mien]
    tables = lire_oracles(mien)
    T = tuteurs_enonce()
    moteur = solveur_enonce(T, "tuteurs", budget, temps)
    with Bac(delai=0.5) as bac, open(SORTIE / f"solveur-b{budget}.part{rang}.jsonl", "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % 50 == 49:
                bac._arreter()
            try:
                r = moteur.resoudre(t, bac, t["tests"])
            except Exception as x:                    # noqa: BLE001
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:200]}
            r.update(source=t["source"], tranche=t.get("tranche", "non mesurée"), profondeur=t.get("profondeur"))
            if r["resolu"]:
                a = juger_reponse(t, r["programme"], bac)          # l'ancien juge : assertions cachées ET juge par différence
                r["vert_aux_caches"] = a["vert_aux_caches"]
                r["juste_ancien"] = a["juste"]
                j = juger_strict(t, r["programme"], bac, tables[t["id"]])
                r["verdict_strict"] = j["verdict"]
                r["juste_strict"] = j["juste_strict"]
                r["exemples_strict"] = j["exemples"][:1]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def bilan_solveur(resultats: list[dict]) -> dict:
    groupes: dict[str, dict] = {}
    for r in resultats:
        for cle in (f"{r['source']} / {r['tranche']}", f"{r['source']} / toutes", "tout"):
            g = groupes.setdefault(cle, Counter())
            g["tâches"] += 1
            g["vertes aux visibles"] += bool(r["resolu"])
            g["vertes aux cachées"] += bool(r.get("vert_aux_caches"))
            g["justes à l'ancien juge"] += bool(r.get("juste_ancien"))
            g["justes au juge strict"] += bool(r.get("juste_strict"))
            g["erreurs"] += "erreur" in r
    return {k: dict(v) for k, v in sorted(groupes.items())}


# ═══════════════════════════════ 10. le bilan ═══════════════════════════════

def lancer_bilan() -> dict:
    """Tâches valides par source, par tranche, par base ; énoncé par docstring ou par nom ; entrées de départ ; taille des fichiers."""
    par_source, par_tranche, par_base, enonces, departs = Counter(), Counter(), Counter(), Counter(), Counter()
    caches, profondeurs, oracles, references = [], {}, [], {}
    for t in lire_taches():
        oracles.append(t.get("entrees_oracle", 0))
        references.setdefault(t["source"], set()).add(t.get("origine", t["id"]))
        par_source[t["source"]] += 1
        par_tranche[(t["source"], t.get("tranche", "non mesurée"))] += 1
        par_base[t.get("base", "mbpp")] += 1
        enonces[(t["source"], t.get("enonce_source"))] += 1
        departs[t.get("entrees_de_depart", "mbpp")] += 1
        caches.append(len(t["tests_caches"]))
        if t.get("profondeur") is not None:
            profondeurs.setdefault(t["source"], []).append(t["profondeur"])
    caches.sort()
    oracles.sort()
    b = {"tâches valides": sum(par_source.values()), "par source": dict(par_source),
         "références distinctes par source": {s: len(v) for s, v in references.items()},
         "entrées de l'oracle (min / médiane / max)": [oracles[0], oracles[len(oracles) // 2], oracles[-1]] if oracles else None,
         "tâches à au moins 200 entrées d'oracle": sum(1 for x in oracles if x >= 200),
         "par source et tranche": {f"{s} / {tr}": n for (s, tr), n in sorted(par_tranche.items())},
         "par base": dict(par_base), "énoncés": {f"{s} / {e}": n for (s, e), n in enonces.items()},
         "entrées de départ": dict(departs),
         "assertions cachées (min / médiane / max)": [caches[0], caches[len(caches) // 2], caches[-1]] if caches else None,
         "profondeur médiane par source": {s: sorted(v)[len(v) // 2] for s, v in profondeurs.items()},
         "octets": sum(p.stat().st_size for p in SORTIE.glob("*.gz"))}
    for p in sorted(SORTIE.glob("bilan-*.json")):
        b[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    if (SORTIE / "candidates-corpus.bilan.json").exists():
        b["candidates"] = json.loads((SORTIE / "candidates-corpus.bilan.json").read_text(encoding="utf-8"))
    (SORTIE / "bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in b.items() if not k.startswith("bilan-")}, ensure_ascii=False, indent=1), flush=True)
    return b


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("corpus")
    x.add_argument("--ouvriers", type=int, default=2)
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--rattrapage", action="store_true", help="second passage sur les fonctions écartées pour leurs entrées")
    x.add_argument("--reprise", action="store_true", help="troisième passage : les prédicats écartés avant le correctif")
    x = sous.add_parser("variantes")
    x.add_argument("--par-tache", type=int, default=VARIANTES_PAR_TACHE)
    x.add_argument("--sans-variante", action="store_true", help="seulement les tâches MBPP qui n'ont encore aucune variante")
    x.add_argument("--debut", type=int, default=0, help="premier numéro de variante à écrire (les précédentes sont réservées)")
    x.add_argument("--limite", type=int, default=None)
    sous.add_parser("profondeur")
    x = sous.add_parser("solveur")
    x.add_argument("--par-tranche", type=int, default=40)
    x.add_argument("--budget", type=int, default=100)
    x.add_argument("--temps", type=float, default=60.0)
    x.add_argument("--ouvriers", type=int, default=1)
    sous.add_parser("bilan")
    a = p.parse_args()
    if a.commande == "corpus":
        lancer_corpus(a.ouvriers, a.limite, a.rattrapage, a.reprise)
    elif a.commande == "variantes":
        lancer_variantes(a.par_tache, a.limite, a.sans_variante, a.debut)
    elif a.commande == "profondeur":
        lancer_profondeur()
    elif a.commande == "solveur":
        lancer_solveur(a.par_tranche, a.budget, a.temps, a.ouvriers)
    else:
        lancer_bilan()


if __name__ == "__main__":
    main()
