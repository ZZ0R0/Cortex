"""I7 de PLAN-RAISONNEMENT, partie 1 : les traces de référence — la référence exécutée instruction par instruction, et la valeur de
chaque variable écrite après chaque instruction, avec ses propriétés.

À quoi ça sert : la recherche d'I2 compare la valeur d'un début de programme à la SORTIE FINALE. L'utilisateur veut que chaque ligne soit
vérifiée contre la valeur intermédiaire qu'elle doit produire (PLAN-RAISONNEMENT §5, point 2). À l'entraînement, ces valeurs
intermédiaires sont celles de la référence ; ce module les écrit. Il sert à deux pièces : le prédicteur de valeur intermédiaire et le
vérificateur de ligne (`verif_lignes.py`), et C6, qui ajoutera ces valeurs comme cible au marcheur.

Cas réel (MBPP 12, `sort_matrix`, référence `result = sorted(M, key=sum)` puis `return result`, entrée `M = [[1, 2, 3], [2, 4, 5],
[1, 1, 1]]`, sortie attendue `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`) : la trace a deux pas.
- pas 1, instruction 0 (`result = sorted(M, key=sum)`), sorte « après » : `result` = `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` ; ses
  propriétés : liste ; égale à la sortie ; même longueur que l'entrée (3) ; même contenu que l'entrée (une permutation de M) ; pas
  croissante au sens de Python… ;
- pas 2, instruction 1 (`return result`), sorte « retour » : `__ret` = la même valeur.
Une référence à boucle (`for x in L: acc.append(x * x)`) a, pour l'instruction `for`, un pas « tour » au début de chaque tour (la variable
de boucle `x`), un pas « après » par exécution de `acc.append(…)` (l'accumulateur), et un pas « fin de bloc » quand la boucle est finie
(l'accumulateur entier). Les 6 premières exécutions de chaque instruction sont écrites, les suivantes seulement comptées.

LE FORMAT (lisible par C6) : `poc/data/raisonnement/i7-lignes-verifiees/traces-<source>.jsonl.gz`, une ligne JSON par programme :
    {"id": "mbpp/12", "source": "mbpp-train", "entree": "sort_matrix", "parametres": ["M"],
     "instructions": [{"s": 0, "ligne": 2, "prof": 0, "sorte": "Assign", "texte": "result = sorted(M, key=sum)", "ecrit": ["result"]},
                      {"s": 1, "ligne": 3, "prof": 0, "sorte": "Return", "texte": "return result", "ecrit": ["__ret"]}],
     "executions": [{"args": "([[1, 2, 3], [2, 4, 5], [1, 1, 1]],)", "attendu": "[[1, 1, 1], [1, 2, 3], [2, 4, 5]]", "visible": true,
                     "fin": "ok", "tronquee": false, "comptes": {"0a": 1, "1r": 1},
                     "pas": [{"s": 0, "k": "a", "n": 1, "ecrit": {"result": {"e": "3f2a…", "c": "l", "p": "1111-0-0111000-0-",
                                                                            "o": [], "t": 3, "v": "[[1, 1, 1], [1, 2, 3], [2, 4, 5]]"}}},
                             {"s": 1, "k": "r", "n": 1, "ecrit": {"__ret": {…}}}]}, …]}
- `instructions` : les instructions du corps de la fonction d'entrée, en ordre préfixe (`s` = rang), avec leur profondeur de bloc
  (`prof`), la classe `ast` (`sorte`), la première ligne du texte, et les noms qu'elles écrivent (`ecrit` : cibles d'affectation, objet
  d'un appel de méthode `x.append(…)`, cible de boucle, tout ce qu'un bloc écrit ; `__ret` pour la valeur rendue) ;
- `executions` : une par entrée (les assertions visibles d'abord, puis au plus 10 cachées) ; `fin` = « ok », le nom de l'exception, ou
  « délai » ; `comptes` = nombre total d'exécutions de chaque (instruction, sorte de pas) ;
- un pas : `s` (instruction), `k` (« a » après une instruction simple, « t » au début d'un tour de boucle, « f » à la fin d'un bloc,
  « r » valeur rendue), `n` (rang de l'exécution, 1 à 6), `ecrit` (nom → valeur) ;
- une valeur : `e` empreinte (la même que celle de la recherche d'I2, `recherche_valeurs.AIDE.__emp` : deux valeurs de même empreinte sont
  égales), `c` sorte (`SORTES`), `p` le code des propriétés (un caractère par propriété de `PROPRIETES`, « 1 » vrai, « 0 » faux, « - » ne
  s'applique pas ; lire avec `lire_proprietes`), `o` les opérations d'un pas qui mènent de cette valeur à la sortie attendue (la
  remontée, `OPS_UN_PAS`), `t` la longueur si elle en a une, `v` le texte (`repr`) quand la valeur a au plus 2 000 éléments et 4 000
  caractères, sinon null.
Lecture : `lire_traces(source)` (générateur), `lire_proprietes(code)`.

LES PROPRIÉTÉS (reprises d'I1, `effets.PROPRIETES`, et d'I6, `accord._proprietes_possibles`) : relations de la valeur v à la sortie
attendue y de la même entrée et à l'entrée principale a (le premier argument qui a une longueur, sinon le premier argument) — voir
`PROPRIETES`. Elles sont calculées DANS le fils du bac (`AIDE_PROPRIETES`, du texte Python exécuté là-bas), par le même code pour les traces
et pour la recherche (`verif_lignes.py`) : une ligne de la recherche et une ligne de la référence sont comparées sur des valeurs, jamais
sur des textes (`v1 = sorted(M, key=sum)` puis `return v1` et `return sorted(M, key=sum)` ont les mêmes valeurs).

Tout code exécuté (la référence instrumentée) l'est dans le bac (`bac.Bac.appels` : processus fils sans réseau, borné en temps et en
mémoire). L'instrumentation se fait ici par `ast` (sans rien exécuter) : après chaque instruction simple un appel `__i7t(s, "a",
locals())`, au début de chaque tour de boucle `__i7t(s, "t", locals())`, après chaque bloc `__i7t(s, "f", locals())`, et `return E`
devient `return __i7r(s, E)`. Seule l'exécution la plus extérieure de la fonction est tracée (une fonction récursive ne mêle pas les pas
de ses appels internes).

Commandes (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.traces construire --sources mbpp-train,mbpp-validation,i4-corpus,corpus-io
    ../.venv/bin/python -m code_sachable.traces bilan
"""

from __future__ import annotations

import argparse
import ast
import gzip
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

SORTIE = RACINE_POC / "data" / "raisonnement" / "i7-lignes-verifiees"
SOURCES = ("mbpp-train", "mbpp-validation", "i4-corpus", "corpus-io")
CACHEES_MAX = 10           # entrées cachées tracées en plus des visibles
EXECUTIONS_ECRITES = 6     # exécutions écrites par (instruction, sorte de pas)
TAILLE_TRACE = 600_000     # caractères de trace au plus par programme (toutes entrées)
MORCEAU = 950              # caractères par morceau relu (le bac relit une valeur écrite d'au plus 2 000 caractères)

# Les sortes de valeur (un caractère) : b booléen, n nombre, s chaîne, l liste, t n-uplet, e ensemble, d dictionnaire, 0 None,
# i itérateur (générateur, map, range…), a autre.
SORTES = {"b": "booléen", "n": "nombre", "s": "chaîne", "l": "liste", "t": "n-uplet", "e": "ensemble", "d": "dictionnaire",
          "0": "None", "i": "itérateur", "a": "autre"}

# Les propriétés, dans l'ordre du code. v = la valeur, y = la sortie attendue pour la même entrée, a = l'entrée principale.
PROPRIETES = (
    "égale_sortie",            # v == y
    "même_sorte_sortie",       # même sorte (au sens de SORTES) que y
    "même_longueur_sortie",    # len(v) == len(y)
    "même_contenu_sortie",     # mêmes éléments que y, dans un ordre quelconque (multiensemble)
    "dans_sortie",             # v est un élément de y (une sous-chaîne si les deux sont des chaînes)
    "contient_sortie",         # y est un élément de v (une sous-chaîne)
    "un_pas_sortie",           # une opération de OPS_UN_PAS mène de v à y (la remontée par le calque des effets)
    "égale_entrée",            # v est égale à un des arguments
    "même_longueur_entrée",    # len(v) == len(a)
    "même_contenu_entrée",     # mêmes éléments que a (une permutation de a)
    "sous_ensemble_entrée",    # les éléments de v sont pris dans ceux de a (multiensemble)
    "élément_entrée",          # v est un élément de a
    "croissant",               # suite d'au moins 2 éléments non tous égaux, x[i] <= x[i+1]
    "décroissant",
    "vide",                    # len(v) == 0
    "non_négatif",             # nombre >= 0
    "entier",                  # entier (pas booléen)
)
INDICE = {p: i for i, p in enumerate(PROPRIETES)}

# Le code exécuté dans le fils du bac (et ici, pour les tests et le contexte d'une tâche) : sorte, propriétés, remontée d'un pas.
# OPS_UN_PAS : les opérations à un argument les plus fréquentes du catalogue d'I1 (natifs et méthodes), chacune avec la sorte qu'elle
# rend (« * » : n'importe laquelle) ; une opération n'est essayée que si sa sorte peut être celle de y.
AIDE_PROPRIETES = r'''
import math as __i7math

def __i7s(v):
    if isinstance(v, bool): return "b"
    if isinstance(v, (int, float, complex)): return "n"
    if isinstance(v, str): return "s"
    if isinstance(v, list): return "l"
    if isinstance(v, tuple): return "t"
    if isinstance(v, (set, frozenset)): return "e"
    if isinstance(v, dict): return "d"
    if v is None: return "0"
    if hasattr(v, "__next__") or isinstance(v, range): return "i"
    return "a"

def __i7eq(a, b):
    try:
        if isinstance(a, (float, complex)) or isinstance(b, (float, complex)):
            if isinstance(a, (int, float, complex)) and isinstance(b, (int, float, complex)) and not isinstance(a, bool) and not isinstance(b, bool):
                return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and type(a) is type(b):
            return len(a) == len(b) and all(__i7eq(x, y) for x, y in zip(a, b))
        return bool(a == b)
    except BaseException:
        return False

def __i7len(v):
    if isinstance(v, (str, list, tuple, set, frozenset, dict)):
        return len(v)
    return None

def __i7el(v):
    if isinstance(v, (list, tuple, set, frozenset, str, dict)):
        if len(v) > 2000:
            return None
        return list(v)
    return None

def __i7k(x):
    try:
        return repr(x)[:200]
    except BaseException:
        return "?"

def __i7ms(xs):
    d = {}
    for x in xs:
        k = __i7k(x); d[k] = d.get(k, 0) + 1
    return d

def __i7ord(xs, dec):
    if len(xs) < 2 or len(xs) > 2000:
        return None
    try:
        if all(__i7eq(p, q) for p, q in zip(xs, xs[1:])):
            return None
        return all((p >= q) if dec else (p <= q) for p, q in zip(xs, xs[1:]))
    except BaseException:
        return None

def __i7compat(s, sy):
    if s == "*": return True
    if sy in ("b", "n"): return s in ("b", "n")
    return s == sy

__I7OPS = [
    ("len", "n", lambda v: len(v)), ("sum", "n", lambda v: sum(v)), ("max", "*", lambda v: max(v)), ("min", "*", lambda v: min(v)),
    ("abs", "n", lambda v: abs(v)), ("int", "n", lambda v: int(v)), ("round", "n", lambda v: round(v)), ("float", "n", lambda v: float(v)),
    ("len(set)", "n", lambda v: len(set(v))), ("bool", "b", lambda v: bool(v)), ("not", "b", lambda v: not v),
    ("any", "b", lambda v: any(v)), ("all", "b", lambda v: all(v)), ("[0]", "*", lambda v: v[0]), ("[-1]", "*", lambda v: v[-1]),
    ("sorted", "l", lambda v: sorted(v)), ("sorted_rev", "l", lambda v: sorted(v, reverse=True)), ("list", "l", lambda v: list(v)),
    ("list_rev", "l", lambda v: list(reversed(v))), ("list(set)", "l", lambda v: list(set(v))), ("sorted(set)", "l", lambda v: sorted(set(v))),
    ("[::-1]", "*", lambda v: v[::-1]), ("[1:]", "*", lambda v: v[1:]), ("[:-1]", "*", lambda v: v[:-1]),
    ("tuple", "t", lambda v: tuple(v)), ("tuple(sorted)", "t", lambda v: tuple(sorted(v))), ("set", "e", lambda v: set(v)),
    ("dict", "d", lambda v: dict(v)), ("str", "s", lambda v: str(v)), ("join", "s", lambda v: "".join(v)),
    ("join_espace", "s", lambda v: " ".join(v)), ("upper", "s", lambda v: v.upper()), ("lower", "s", lambda v: v.lower()),
    ("strip", "s", lambda v: v.strip()), ("title", "s", lambda v: v.title()), ("split", "l", lambda v: v.split()),
    ("moyenne", "n", lambda v: sum(v) / len(v)), ("prod", "n", lambda v: __i7math.prod(v)),
]

def __i7unpas(v, y):
    """Les opérations d'un pas qui mènent de v à y (au plus 3 noms) ; None si v est trop grande pour essayer."""
    n = __i7len(v)
    if n is not None and n > 500:
        return None
    if isinstance(v, int) and not isinstance(v, bool) and abs(v) > 10 ** 30:
        return None
    sy = __i7s(y)
    sortie = []
    for nom, s, f in __I7OPS:
        if not __i7compat(s, sy):
            continue
        try:
            r = f(v)
        except BaseException:
            continue
        if __i7s(r) in ("b", "n") and sy in ("b", "n") or __i7s(r) == sy:
            if __i7eq(r, y):
                sortie.append(nom)
                if len(sortie) >= 3:
                    break
    return sortie

def __i7principale(args):
    for x in args:
        if __i7len(x) is not None:
            return x
    return args[0] if args else None

def __i7props(v, args, y, has_y):
    """(code des propriétés, opérations d'un pas) de v."""
    P = ["-"] * 17
    def b(i, x):
        if x is not None:
            P[i] = "1" if x else "0"
    sv = __i7s(v)
    lv = __i7len(v)
    ev = __i7el(v)
    ops = []
    try:
        if has_y:
            sy = __i7s(y)
            ly = __i7len(y)
            ey = __i7el(y)
            eg = __i7eq(v, y)
            b(0, eg)
            b(1, sv == sy)
            if lv is not None and ly is not None:
                b(2, lv == ly)
            if ev is not None and ey is not None and isinstance(v, str) == isinstance(y, str):
                b(3, __i7ms(ev) == __i7ms(ey))
            if isinstance(y, str):
                if isinstance(v, str):
                    b(4, v in y)
            elif ey is not None and not isinstance(y, dict):
                b(4, any(__i7eq(v, x) for x in ey))
            if isinstance(v, str):
                if isinstance(y, str):
                    b(5, y in v)
            elif ev is not None and not isinstance(v, dict):
                b(5, any(__i7eq(y, x) for x in ev))
            if not eg:
                o = __i7unpas(v, y)
                if o is not None:
                    b(6, bool(o))
                    ops = o
        b(7, any(__i7eq(v, x) for x in args))
        a = __i7principale(args)
        la = __i7len(a)
        ea = __i7el(a)
        if lv is not None and la is not None:
            b(8, lv == la)
        if ev is not None and ea is not None and isinstance(v, str) == isinstance(a, str):
            mv, ma = __i7ms(ev), __i7ms(ea)
            b(9, mv == ma)
            b(10, all(ma.get(k, 0) >= n for k, n in mv.items()))
        if isinstance(a, str):
            if isinstance(v, str) and len(v) == 1:
                b(11, v in a)
        elif ea is not None and not isinstance(a, dict):
            b(11, any(__i7eq(v, x) for x in ea))
        if isinstance(v, (list, tuple, str)):
            xs = list(v)
            b(12, __i7ord(xs, False))
            b(13, __i7ord(xs, True))
        if lv is not None:
            b(14, lv == 0)
        if sv == "n" and not isinstance(v, complex):
            b(15, v >= 0)
        if sv in ("n", "b"):
            b(16, isinstance(v, int) and not isinstance(v, bool))
    except BaseException:
        pass
    return "".join(P), ops

def __i7atomes(v, borne=2001):
    """Nombre d'éléments (atomes) de v, compté jusqu'à `borne`."""
    pile, n = [v], 0
    while pile and n < borne:
        x = pile.pop()
        if isinstance(x, (list, tuple, set, frozenset)):
            pile.extend(x)
        elif isinstance(x, dict):
            pile.extend(x.keys()); pile.extend(x.values())
        else:
            n += 1
    return n
'''

# Le traceur exécuté dans le fils (après `recherche_valeurs.AIDE`, qui donne `__emp`, et `AIDE_PROPRIETES`).
AIDE_TRACE = r'''
import json as __i7js
import sys as __i7sys

__I7 = []
__I7C = None
__I7CODE = None
__I7S = None

def __i7val(v, args, y, has_y):
    p, o = __i7props(v, args, y, has_y)
    r = {"e": __emp(v), "c": __i7s(v), "p": p, "o": o}
    n = __i7len(v)
    if n is not None:
        r["t"] = n
    t = None
    try:
        if __i7atomes(v) <= 2000:
            t = repr(v)
            if len(t) > 4000:
                t = None
    except BaseException:
        t = None
    r["v"] = t
    return r

def __i7pas(s, k, loc, valeur=None):
    C = __I7C
    if C is None:
        return
    fr = __i7sys._getframe(2)
    if fr.f_back is None or fr.f_back.f_code is not __I7CODE:
        return                      # un appel interne (récursion) : seule l'exécution la plus extérieure est tracée
    cle = str(s) + k
    n = C["comptes"].get(cle, 0) + 1
    C["comptes"][cle] = n
    if n > __I7EXEC or C["tronquee"]:
        return
    ecrit = {}
    if k == "r":
        ecrit["__ret"] = __i7val(valeur, C["args"], C["y"], C["has"])
    else:
        for nom in __I7N.get(s, ()):
            if nom in loc:
                v = loc[nom]
                if callable(v) and not isinstance(v, type) and __i7s(v) == "a" or type(v).__name__ == "module":
                    continue
                ecrit[nom] = __i7val(v, C["args"], C["y"], C["has"])
    rec = {"s": s, "k": k, "n": n, "ecrit": ecrit}
    t = len(__i7js.dumps(rec, ensure_ascii=True))
    if C["taille"] + t > C["borne"]:
        C["tronquee"] = True
        return
    C["taille"] += t
    C["pas"].append(rec)

def __i7t(s, k, loc):
    __i7pas(s, k, loc)

def __i7r(s, valeur):
    __i7pas(s, "r", None, valeur)
    return valeur

def __i7tracer(appel, args, j, attendu=None, has=False, borne=50000):
    global __I7C, __I7CODE
    __I7C = {"comptes": {}, "pas": [], "taille": 0, "tronquee": False, "args": args, "y": attendu, "has": has, "borne": borne}
    __I7CODE = appel.__code__
    fin = "ok"
    try:
        appel()
    except BaseException as x:
        fin = "délai" if type(x).__name__ == "Delai" else type(x).__name__
        __I7.append({"j": j, "fin": fin, "pas": __I7C["pas"], "comptes": __I7C["comptes"], "tronquee": __I7C["tronquee"]})
        __I7C = None
        raise
    __I7.append({"j": j, "fin": fin, "pas": __I7C["pas"], "comptes": __I7C["comptes"], "tronquee": __I7C["tronquee"]})
    __I7C = None
    return fin

def __i7m(i):
    global __I7S
    if __I7S is None:
        __I7S = __i7js.dumps(__I7, ensure_ascii=True, separators=(",", ":"))
    return __I7S[i * __I7MORCEAU:(i + 1) * __I7MORCEAU]
'''


# ═══════════════════════════════ 1. les propriétés, lues ici ═══════════════════════════════

_ESPACE: dict = {}


def espace_proprietes() -> dict:
    """Le code de `AIDE_PROPRIETES` exécuté ici (notre propre code, pas celui d'une tâche) : `__i7props`, `__i7s`, `__i7unpas`…"""
    if not _ESPACE:
        exec(AIDE_PROPRIETES, _ESPACE)  # noqa: S102
    return _ESPACE


def proprietes(v, args: tuple, y=None, has_y: bool = False) -> tuple[str, list]:
    """Le code des propriétés de v (et les opérations d'un pas vers y), calculé ici par le même code que dans le fils.
    Exemple : `proprietes([1, 2, 3], ([3, 1, 2],), [1, 2, 3], True)` → code dont « égale_sortie » vaut 1, « même_contenu_entrée » 1,
    « croissant » 1."""
    return espace_proprietes()["__i7props"](v, args, y, has_y)


def sorte(v) -> str:
    return espace_proprietes()["__i7s"](v)


def lire_proprietes(code: str) -> dict[str, bool | None]:
    """`"1111-0-0111000-0-"` → {"égale_sortie": True, …, "dans_sortie": None, …}."""
    return {p: (None if c == "-" else c == "1") for p, c in zip(PROPRIETES, code)}


# ═══════════════════════════════ 2. l'instrumentation de la référence ═══════════════════════════════

BLOCS = (ast.For, ast.AsyncFor, ast.While, ast.If, ast.With, ast.AsyncWith, ast.Try) + ((ast.TryStar,) if hasattr(ast, "TryStar") else ()) \
    + ((ast.Match,) if hasattr(ast, "Match") else ())


def _noms_cible(n, sortie: list) -> None:
    if isinstance(n, ast.Name):
        sortie.append(n.id)
    elif isinstance(n, (ast.Tuple, ast.List)):
        for e in n.elts:
            _noms_cible(e, sortie)
    elif isinstance(n, ast.Starred):
        _noms_cible(n.value, sortie)
    elif isinstance(n, (ast.Subscript, ast.Attribute)):
        base = n.value
        while isinstance(base, (ast.Subscript, ast.Attribute)):
            base = base.value
        if isinstance(base, ast.Name):
            sortie.append(base.id)


def noms_ecrits(st: ast.stmt) -> list[str]:
    """Les noms qu'une instruction écrit (dans l'ordre, sans doublon). `v1 = sorted(M)` → [v1] ; `acc.append(x)` → [acc] ;
    `x[i] = 0` → [x] ; `for i, c in enumerate(s): n += 1` → [i, c, n] ; `return E` → [__ret]."""
    sortie: list[str] = []
    if isinstance(st, ast.Return):
        return ["__ret"]
    if isinstance(st, ast.Assign):
        for t in st.targets:
            _noms_cible(t, sortie)
    elif isinstance(st, (ast.AugAssign, ast.AnnAssign)):
        _noms_cible(st.target, sortie)
    elif isinstance(st, ast.Expr):
        v = st.value
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute):
            _noms_cible(v.func.value, sortie) if isinstance(v.func.value, (ast.Name, ast.Subscript, ast.Attribute)) else None
    elif isinstance(st, (ast.For, ast.AsyncFor)):
        _noms_cible(st.target, sortie)
    elif isinstance(st, (ast.With, ast.AsyncWith)):
        for it in st.items:
            if it.optional_vars is not None:
                _noms_cible(it.optional_vars, sortie)
    elif isinstance(st, (ast.Import, ast.ImportFrom)):
        for a in st.names:
            sortie.append((a.asname or a.name).split(".")[0])
    if isinstance(st, BLOCS):
        for champ in ("body", "orelse", "finalbody"):
            for sous in getattr(st, champ, []) or []:
                sortie.extend(x for x in noms_ecrits(sous) if x != "__ret")
        for h in getattr(st, "handlers", []) or []:
            if h.name:
                sortie.append(h.name)
            for sous in h.body:
                sortie.extend(x for x in noms_ecrits(sous) if x != "__ret")
        for cas in getattr(st, "cases", []) or []:
            for sous in cas.body:
                sortie.extend(x for x in noms_ecrits(sous) if x != "__ret")
    vus, uniques = set(), []
    for x in sortie:
        if x not in vus:
            vus.add(x)
            uniques.append(x)
    return uniques


def sorte_de_pas(st: ast.stmt) -> str:
    """La sorte d'une instruction pour le prédicteur (`verif_lignes`) : « affecte » (`=`), « augmente » (`+=`), « mute » (un appel
    de méthode en instruction), « bloc » (for, while, if, try, with), « retour », « autre »."""
    if isinstance(st, (ast.Assign, ast.AnnAssign)):
        return "affecte"
    if isinstance(st, ast.AugAssign):
        return "augmente"
    if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
        return "mute"
    if isinstance(st, BLOCS):
        return "bloc"
    if isinstance(st, ast.Return):
        return "retour"
    return "autre"


def _appel_pas(nom: str, s: int, k: str | None) -> ast.stmt:
    args = [ast.Constant(s)] + ([ast.Constant(k)] if k is not None else []) + [ast.Call(ast.Name("locals", ast.Load()), [], [])]
    return ast.Expr(ast.Call(ast.Name(nom, ast.Load()), args, []))


def instrumenter(code: str, entree: str) -> tuple[str, list[dict]] | None:
    """Le module de la référence avec la fonction `entree` instrumentée, et la liste de ses instructions (format en tête). None si la
    fonction n'est pas au premier niveau du module ou si le code ne s'analyse pas."""
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    f = next((n for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entree), None)
    if f is None:
        return None
    instructions: list[dict] = []
    debut_corps = f.body[0].lineno if f.body else f.lineno

    def decrire(st: ast.stmt, prof: int) -> int:
        s = len(instructions)
        try:
            texte = ast.unparse(st).split("\n", 1)[0][:200]
        except Exception:  # noqa: BLE001
            texte = type(st).__name__
        instructions.append({"s": s, "ligne": st.lineno - debut_corps, "prof": prof, "sorte": type(st).__name__, "texte": texte,
                             "ecrit": noms_ecrits(st)})
        return s

    def liste(sts: list, prof: int) -> list:
        nouvelle = []
        for st in sts:
            if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str):
                nouvelle.append(st)         # une docstring (ou une chaîne seule) : ni instruction listée, ni pas
                continue
            s = decrire(st, prof)
            if isinstance(st, ast.Return):
                st.value = ast.Call(ast.Name("__i7r", ast.Load()), [ast.Constant(s), st.value or ast.Constant(None)], [])
                nouvelle.append(st)
            elif isinstance(st, BLOCS):
                tour = isinstance(st, (ast.For, ast.AsyncFor, ast.While))
                for champ in ("body", "orelse", "finalbody"):
                    sous = getattr(st, champ, None)
                    if sous:
                        corps = liste(sous, prof + 1)
                        if tour and champ == "body":
                            corps = [_appel_pas("__i7t", s, "t")] + corps
                        setattr(st, champ, corps)
                for h in getattr(st, "handlers", []) or []:
                    h.body = liste(h.body, prof + 1)
                for cas in getattr(st, "cases", []) or []:
                    cas.body = liste(cas.body, prof + 1)
                nouvelle.append(st)
                nouvelle.append(_appel_pas("__i7t", s, "f"))
            elif isinstance(st, (ast.Raise, ast.Break, ast.Continue, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                nouvelle.append(st)
            else:
                nouvelle.append(st)
                nouvelle.append(_appel_pas("__i7t", s, "a"))
        return nouvelle

    f.body = liste(f.body, 0)
    ast.fix_missing_locations(arbre)
    try:
        source = ast.unparse(arbre)
        compile(source, "<référence>", "exec")
    except (SyntaxError, ValueError, RecursionError):
        return None
    return source, instructions


# ═══════════════════════════════ 3. tracer une référence dans le bac ═══════════════════════════════

def entrees_de_la_tache(tache: dict, cachees_max: int = CACHEES_MAX) -> list[tuple[str, str | None, bool]]:
    """Les entrées à tracer : [(texte des arguments, sortie attendue ou None, visible)], les assertions visibles d'abord puis au plus
    `cachees_max` cachées. Lues par `recherche_valeurs.lire_but` (même lecture que la recherche : les textes d'arguments sont les mêmes
    que ceux qu'elle exécute)."""
    from code_sachable.recherche_valeurs import lire_but
    vis = lire_but(dict(tache, tests=list(tache.get("tests") or [])))
    sortie = [(e, a, True) for e, a in zip(vis["entrees"], vis["attendus"])]
    vus = set(vis["entrees"])
    cach = lire_but(dict(tache, tests=list(tache.get("tests_caches") or [])))
    for e, a in zip(cach["entrees"], cach["attendus"]):
        if e in vus or len([x for x in sortie if not x[2]]) >= cachees_max:
            continue
        vus.add(e)
        sortie.append((e, a, False))
    return sortie


def tracer(tache: dict, bac, entrees: list[tuple[str, str | None, bool]] | None = None, code: str | None = None) -> dict:
    """La trace d'une référence (format en tête du module). `code` : le texte de la référence (par défaut `tache["code"]`)."""
    from code_sachable.recherche_valeurs import AIDE
    code = tache.get("code") if code is None else code
    sortie = {"id": tache["id"], "entree": tache["entree"], "parametres": tache.get("parametres") or []}
    inst = instrumenter(code or "", tache["entree"])
    if inst is None:
        sortie["erreur"] = "instrumentation"
        return sortie
    source, instructions = inst
    sortie["instructions"] = instructions
    entrees = entrees_de_la_tache(tache) if entrees is None else entrees
    if not entrees:
        sortie["erreur"] = "aucune entrée"
        return sortie
    noms = {d["s"]: [n for n in d["ecrit"] if n != "__ret"] for d in instructions}
    borne = max(2000, TAILLE_TRACE // len(entrees))
    programme = "\n".join([tache.get("setup") or "", AIDE, AIDE_PROPRIETES, AIDE_TRACE,
                           f"__I7N = {noms!r}", f"__I7EXEC = {EXECUTIONS_ECRITES}", f"__I7MORCEAU = {MORCEAU}", source])
    appels = []
    for j, (args, att, _) in enumerate(entrees):
        y = att if att is not None else "None"
        appels.append(f"__i7tracer(lambda: {tache['entree']}{args}, {args}, {j}, {y}, {att is not None}, {borne})")
    n_morceaux = TAILLE_TRACE // MORCEAU + 2 * len(entrees) + 4
    appels += [f"__i7m({i})" for i in range(n_morceaux)]
    res = bac.appels(programme, appels, delai_programme=3.0)
    if isinstance(res, str):
        sortie["erreur"] = f"programme : {res}"
        return sortie
    texte = "".join(t for s, t in res[len(entrees):] if s == "valeur" and t not in ("''", '""'))
    try:
        morceaux = "".join(ast.literal_eval(t) for s, t in res[len(entrees):] if s == "valeur")
        records = json.loads(morceaux) if morceaux else []
    except (ValueError, SyntaxError):
        records = []
        sortie["erreur"] = f"relecture ({len(texte)} caractères)"
    par_j = {r["j"]: r for r in records}
    execs = []
    for j, (args, att, vis) in enumerate(entrees):
        r = par_j.get(j)
        etat = res[j]
        fin = r["fin"] if r else ("délai" if etat[0] == "délai" else etat[1] if etat[0] == "exception" else "?")
        execs.append({"args": args, "attendu": att, "visible": vis, "fin": fin, "tronquee": bool(r and r["tronquee"]),
                      "comptes": r["comptes"] if r else {}, "pas": r["pas"] if r else []})
    sortie["executions"] = execs
    return sortie


# ═══════════════════════════════ 4. les sources : les programmes dont la référence est connue côté entraînement ═══════════════════════════════

def taches_a_tracer(source: str):
    """Les tâches d'une source (générateur) : « mbpp-train » (MBPP train et prompt, 383 références), « mbpp-validation » (90),
    « i4-corpus » (les fonctions du corpus de la fabrique d'I4, une tâche par programme distinct), « corpus-io » (les fonctions courtes
    du corpus de C2 à entrées enregistrées, côté train). Jamais MBPP test ni HumanEval."""
    if source in ("mbpp-train", "mbpp-validation"):
        from code_sachable.taches import lire
        cotes = ("train", "prompt") if source == "mbpp-train" else ("validation",)
        for t in lire("mbpp-full"):
            if t["cote"] in cotes and t.get("reference_verte", True) and t.get("analysable", True):
                yield t
    elif source == "i4-corpus":
        from code_sachable.fabrique import lire_taches
        vus = set()
        for t in lire_taches("corpus"):
            cle = (t.get("code"), t.get("setup"))
            if cle in vus or t.get("cote", "train") != "train":
                continue
            vus.add(cle)
            yield t
    elif source == "corpus-io":
        from code_sachable.taches import lire
        for t in lire("corpus-io"):
            if t.get("cote") == "train" and t.get("tests"):
                yield t
    else:
        raise ValueError(f"source inconnue : {source}")


def chemin_des_traces(source: str) -> Path:
    return SORTIE / f"traces-{source}.jsonl.gz"


def lire_traces(source: str):
    """Les traces d'une source, une par une (générateur)."""
    p = chemin_des_traces(source)
    if not p.exists():
        return
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for l in f:
            yield json.loads(l)


def _borner_memoire() -> None:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (6 << 30, 6 << 30))
    except (ValueError, OSError):
        pass


def construire(sources: list[str], limite: int | None = None, journal=print) -> dict:
    """Trace toutes les références des `sources` ; écrit une ligne par programme, au fil de l'eau (rien n'est gardé en mémoire)."""
    from code_sachable.bac import Bac
    _borner_memoire()
    SORTIE.mkdir(parents=True, exist_ok=True)
    bilan = {}
    with Bac(delai=0.5) as bac:
        for source in sources:
            t0 = time.perf_counter()
            c = Counter()
            tmp = chemin_des_traces(source).with_suffix(".partiel.gz")
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                for k, t in enumerate(taches_a_tracer(source)):
                    if limite and k >= limite:
                        break
                    try:
                        tr = tracer(t, bac)
                        if tr.get("erreur", "").startswith("programme : MemoryError"):
                            # le fils garde la mémoire d'une référence précédente (2 Go au plus) : un fils neuf, un second essai
                            bac._arreter()
                            tr = tracer(t, bac)
                            c["seconds essais (MemoryError)"] += 1
                    except Exception as x:  # noqa: BLE001 — une référence qui casse le traceur n'arrête pas la construction
                        tr = {"id": t["id"], "erreur": f"{type(x).__name__}: {x}"[:200]}
                    tr["source"] = source
                    c["programmes"] += 1
                    if "erreur" in tr:
                        c["erreur : " + tr["erreur"].split(" ")[0]] += 1
                    for e in tr.get("executions", []):
                        c["exécutions"] += 1
                        c["fin " + ("ok" if e["fin"] == "ok" else "exception")] += 1
                        c["pas écrits"] += len(e["pas"])
                        c["tronquées"] += e["tronquee"]
                    f.write(json.dumps(tr, ensure_ascii=False) + "\n")
                    if (k + 1) % 200 == 0:
                        journal(f"{source} : {k + 1} programmes, {time.perf_counter() - t0:.0f} s", flush=True)
            tmp.replace(chemin_des_traces(source))
            c["secondes"] = round(time.perf_counter() - t0)
            bilan[source] = dict(c)
            journal(source, json.dumps(dict(c), ensure_ascii=False), flush=True)
    (SORTIE / "traces.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


def bilan_des_traces(sources=SOURCES) -> dict:
    """Comptes relus dans les fichiers : programmes, entrées tracées, pas, références vertes à toutes leurs entrées tracées."""
    sortie = {}
    for s in sources:
        c = Counter()
        for tr in lire_traces(s):
            c["programmes"] += 1
            if "erreur" in tr:
                c["en erreur"] += 1
                continue
            ex = tr.get("executions", [])
            c["exécutions"] += len(ex)
            c["pas"] += sum(len(e["pas"]) for e in ex)
            ok = all(e["fin"] == "ok" for e in ex)
            c["références sans exception"] += ok
            c["instructions"] += len(tr.get("instructions", []))
        sortie[s] = dict(c)
    return sortie


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("construire")
    x.add_argument("--sources", default=",".join(SOURCES))
    x.add_argument("--limite", type=int, default=None)
    sous.add_parser("bilan")
    a = p.parse_args()
    if a.commande == "construire":
        construire(a.sources.split(","), a.limite)
    else:
        print(json.dumps(bilan_des_traces(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
