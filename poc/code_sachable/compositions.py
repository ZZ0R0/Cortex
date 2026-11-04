"""I5 de PLAN-RAISONNEMENT, partie 2 : composer les effets — trouver une expression de 1 à 3 opérations qui transforme les entrées d'une
tâche en ses sorties attendues.

À quoi ça sert : le calque des effets d'I1 (`effets.Effets.operations_pour_couples`) ne propose qu'UN appel de bibliothèque. Beaucoup de
références de MBPP sont une courte chaîne d'opérations : `sorted(set(A))`, `sum(x * x for x in A)`, `[x for x in A if x % 2 == 0]`,
`2 * (A + B)`, `A[::-1] == A`. Ce module cherche ces chaînes en exécutant les opérations sur les vraies entrées de la tâche.

Exemple (MBPP 112, `perimeter(diameter, height)`, couples `(2, 4) → 12`, `(1, 2) → 6`, `(3, 1) → 8`) :
    composer([((2, 4), 12), ((1, 2), 6), ((3, 1), 8)], k=5)
    → [Composition(texte="(A + B) * 2", cout=2, …), …]       (A, B = les paramètres dans l'ordre)

Ce qu'il fait (tout s'exécute dans le bac, `bac.Bac.appels`, processus fils sans réseau) :
1. **les valeurs de départ** (coût 0) : les paramètres A, B, C… et quelques constantes (0, 1, 2, 10, '', ' ', les nombres écrits dans
   l'énoncé — jamais les littéraux des tests) ;
2. **la montée** : au coût c, chaque opération (unaire, binaire, compréhension avec une fonction tirée d'un petit ensemble) est appliquée
   à des valeurs de coût total c − 1 ; la valeur obtenue est calculée sur les entrées des assertions visibles ET sur 4 entrées tirées (le
   générateur du juge strict, sans sortie) ; deux expressions de même valeur partout n'en font qu'une (la moins chère, puis la plus
   fréquente dans MBPP train) ; on garde les valeurs des coûts 0, 1, 2 ;
3. **le dernier pas, dirigé par la sortie** : au coût 3, on n'énumère que les opérations dont la sorte rendue est celle de la sortie
   attendue (un nombre pour 12 : `len`, `sum`, `+`…), et pour `+`, `-`, `*` on part de la sortie : pour chaque valeur X déjà connue, la
   valeur Y qu'il faudrait (12 − X, 12 / X…) est cherchée dans la table des valeurs connues (rencontre au milieu) — jusqu'au coût 4 ;
4. **le rangement** des expressions égales à la sortie sur tous les couples : paramètres laissés de côté, coût, puis fréquence des
   opérations dans les références de MBPP train (log des comptes), puis longueur du texte.

INTERFACE (stable, pour I2 / C6 / l'assemblage) :
- `propositions_de_retour(tache, bac, k=20, bool_ok=False, temps=6.0) -> list[str]` : les corps `"    return <expr>\\n"` (imports
  compris) à essayer d'abord pour une tâche (dict de `recherche_valeurs._taches`), dans l'ordre ; s'emploie comme les propositions
  d'I1 dans `recherche_valeurs` (programmes `def <entree>(<params>):\\n<corps>` essayés avant la recherche, comptés dans le budget).
  `bool_ok=False` (retenu) : rien quand les trois sorties attendues sont des booléens. Coût : ~1 s par tâche (≤ temps + 1 s).
- `composer(couples, k, constantes, entrees_sup, bac, temps, cout_max=3, bool_ok=True) -> list[Composition]` : la lecture brute.
- `combiner(fichier_compositions, fichier_recherche, k)` : la recherche d'I2 précédée des k compositions, recomposée sans la relancer.
- Ligne de commande : `python -m code_sachable.compositions mesurer --cote validation|test` ; `… bilan <jsonl>` ;
  `… combiner <compositions.jsonl> <recherche.jsonl> --k 5`.

Les fonctions passées aux compréhensions (« lambdas ») viennent d'un ensemble fixé : puissance (`x ** c`, `x * x`), modulo (`x % c`,
`x % c == 0`), comparaison à une constante ou à un paramètre (`x > c`, `x == c`), conversions (`str(x)`, `int(x)`), méthodes de chaîne,
indice (`x[0]`, `x[-1]`), longueur ; c = une valeur de départ (constante, nombre de l'énoncé, paramètre scalaire).
"""

from __future__ import annotations

import ast
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DONNEES = RACINE / "data" / "raisonnement" / "i5-lignes-compositions"
CONSTANTES_FIXES = (0, 1, 2, 10, "", " ")
TEMPS = 6.0          # secondes de recherche dans le fils, par tâche
CAP_NIVEAU = (0, 4000, 40000)   # valeurs gardées aux coûts 1 et 2
PAR_EFFETS = 4       # nœuds du milieu essayés dans le calque des effets d'I1 (parcours à deux sauts)
TEMPS_SAUTS = 2.0    # secondes au plus pour les deux sauts d'une tâche
CLASSES_MAX = 20     # au-delà, les propositions d'au moins 2 opérations sont retirées (ambiguïté, voir `propositions_de_retour`)
ACCORD_MIN = 0.5    # … sauf si leur classe (mêmes valeurs sur les entrées tirées) pèse au moins 0,5 (Σ 2^-coût de ses membres)


@dataclass
class Composition:
    """Une expression proposée : `texte` en entrées A, B… (`sorted(set(A))`) ; `cout` = nombre d'opérations ; `frequence` = Σ log des
    comptes de ses opérations dans MBPP train ; `inemployees` = paramètres absents ; `cles` = les opérations (`sorted`, `set`)."""
    texte: str
    cout: int
    frequence: float
    inemployees: int
    cles: list = field(default_factory=list)
    accord: float = 0.0      # poids de sa classe : somme des 2^-coût des propositions de mêmes valeurs sur les entrées tirées
    classes: int = 0         # nombre de classes distinctes parmi les propositions exactes (1 = aucune ambiguïté)


# ═══════════════════════════════ 1. le code exécuté dans le bac ═══════════════════════════════

AIDE_BAC = r'''
import math as __m, time as __t

def __ok(v, p=0):
    t = type(v)
    if v is None or t is bool:
        return True
    if t is int:
        return -10 ** 18 < v < 10 ** 18
    if t is float:
        return v == v and -1e18 < v < 1e18
    if t is str:
        return len(v) <= 300
    if t is list or t is tuple or t is set:
        if len(v) > 300 or p >= 3:
            return False
        for x in v:
            if not __ok(x, p + 1):
                return False
        return True
    if t is dict:
        if len(v) > 100 or p >= 3:
            return False
        for a in v:
            if not (__ok(a, p + 1) and __ok(v[a], p + 1)):
                return False
        return True
    return False

def __tag(v):
    t = type(v)
    if t is set:
        return ("set", tuple(sorted(map(repr, v))))
    if t is dict:
        return ("dict", tuple(sorted((repr(a), repr(b)) for a, b in v.items())))
    return (t.__name__, v) if t in (int, float, bool, str) or v is None else (t.__name__, repr(v))

def __cle(vec):
    try:
        return hash(tuple(__tag(v) for v in vec))
    except Exception:
        return None

def __eg(v, b):
    if (type(v) is bool) != (type(b) is bool):
        return False
    if isinstance(b, (list, tuple, str, dict, set)) and type(v) is not type(b):
        return False
    try:
        return bool(v == b)
    except Exception:
        return False

def __num(v):
    return type(v) in (int, float)

def __seq(v):
    return type(v) in (list, tuple, str)

def __mul(a, b):
    if type(a) in (list, tuple, str) and type(b) is int and (b < 0 or len(a) * b > 300):
        raise ValueError
    if type(b) in (list, tuple, str) and type(a) is int and (a < 0 or len(b) * a > 300):
        raise ValueError
    if type(a) is int and type(b) is int and abs(a) > 10 ** 9 and abs(b) > 10 ** 9:
        raise ValueError
    return a * b

def __pow(a, b):
    if not (__num(a) and type(b) is int) or b < 0 or b > 64 or abs(a) > 10 ** 6:
        raise ValueError
    return a ** b

def __fact(a):
    if type(a) is not int or a < 0 or a > 20:
        raise ValueError
    return __m.factorial(a)

def __rng1(a):
    if type(a) is not int or a < 0 or a > 300:
        raise ValueError
    return list(range(a))

def __rng2(a, b):
    if type(a) is not int or type(b) is not int or b - a > 300:
        raise ValueError
    return list(range(a, b))

def __joinstr(a):
    if type(a) is str or not all(type(x) is str for x in a):
        raise ValueError
    return "".join(a)

def __jsp(a):
    if type(a) is str or not all(type(x) is str for x in a):
        raise ValueError
    return " ".join(a)

def __si(v):
    if type(v) is not str:
        raise ValueError
    return v

def __sq(v):
    if type(v) not in (list, tuple, str):
        raise ValueError
    return v

def __nu(v):
    if type(v) not in (int, float):
        raise ValueError
    return v

def __it(v):
    if type(v) not in (list, tuple, str, set):
        raise ValueError
    return v

# les opérations unaires : (clé, fonction, gabarit du texte, sortes rendues possibles)
__U = [
 ("len", lambda a: len(__it(a)) if type(a) is not dict else len(a), "len({})", "n"),
 ("sum", lambda a: sum(__it(a)), "sum({})", "n"),
 ("max", lambda a: max(__it(a)), "max({})", "nslt"),
 ("min", lambda a: min(__it(a)), "min({})", "nslt"),
 ("sorted", lambda a: sorted(__it(a)), "sorted({})", "l"),
 ("sorted_r", lambda a: sorted(__it(a), reverse=True), "sorted({}, reverse=True)", "l"),
 ("set", lambda a: set(__it(a)), "set({})", "e"),
 ("list", lambda a: list(__it(a)) if type(a) is not list else 1 / 0, "list({})", "l"),
 ("tuple", lambda a: tuple(__it(a)) if type(a) is not tuple else 1 / 0, "tuple({})", "t"),
 ("abs", lambda a: abs(__nu(a)), "abs({})", "n"),
 ("str", lambda a: str(__nu(a)), "str({})", "s"),
 ("int", lambda a: int(a) if type(a) in (str, float) else 1 / 0, "int({})", "n"),
 ("round", lambda a: round(a) if type(a) is float else 1 / 0, "round({})", "n"),
 ("[::-1]", lambda a: __sq(a)[::-1], "{}[::-1]", "lst"),
 ("[0]", lambda a: __sq(a)[0], "{}[0]", "nslt"),
 ("[-1]", lambda a: __sq(a)[-1], "{}[-1]", "nslt"),
 ("[1:]", lambda a: __sq(a)[1:], "{}[1:]", "lst"),
 ("[:-1]", lambda a: __sq(a)[:-1], "{}[:-1]", "lst"),
 ("not", lambda a: not a, "not {}", "b"),
 ("neg", lambda a: -__nu(a), "-{}", "n"),
 ("join", __joinstr, "''.join({})", "s"),
 ("join_sp", __jsp, "' '.join({})", "s"),
 ("upper", lambda a: __si(a).upper(), "{}.upper()", "s"),
 ("lower", lambda a: __si(a).lower(), "{}.lower()", "s"),
 ("split", lambda a: __si(a).split(), "{}.split()", "l"),
 ("strip", lambda a: __si(a).strip(), "{}.strip()", "s"),
 ("title", lambda a: __si(a).title(), "{}.title()", "s"),
 ("swapcase", lambda a: __si(a).swapcase(), "{}.swapcase()", "s"),
 ("capitalize", lambda a: __si(a).capitalize(), "{}.capitalize()", "s"),
 ("isupper", lambda a: __si(a).isupper(), "{}.isupper()", "b"),
 ("islower", lambda a: __si(a).islower(), "{}.islower()", "b"),
 ("isdigit", lambda a: __si(a).isdigit(), "{}.isdigit()", "b"),
 ("isalpha", lambda a: __si(a).isalpha(), "{}.isalpha()", "b"),
 ("any", lambda a: any(__it(a)), "any({})", "b"),
 ("all", lambda a: all(__it(a)), "all({})", "b"),
 ("sqrt", lambda a: __m.sqrt(__nu(a)), "math.sqrt({})", "n"),
 ("factorial", __fact, "math.factorial({})", "n"),
 ("range", __rng1, "list(range({}))", "l"),
 ("keys", lambda a: list(a.keys()) if type(a) is dict else 1 / 0, "list({}.keys())", "l"),
 ("values", lambda a: list(a.values()) if type(a) is dict else 1 / 0, "list({}.values())", "l"),
 ("items", lambda a: list(a.items()) if type(a) is dict else 1 / 0, "list({}.items())", "l"),
 ("ord", lambda a: ord(a) if type(a) is str else 1 / 0, "ord({})", "n"),
 ("chr", lambda a: chr(a) if type(a) is int and 0 <= a < 1114112 else 1 / 0, "chr({})", "s"),
 ("bin", lambda a: bin(a)[2:] if type(a) is int else 1 / 0, "bin({})[2:]", "s"),
 ("dict", lambda a: dict(a) if type(a) in (list, tuple) else 1 / 0, "dict({})", "d"),
]

def __add(a, b):
    if type(a) is bool or type(b) is bool:
        raise ValueError
    r = a + b
    if type(r) in (list, tuple, str) and len(r) > 300:
        raise ValueError
    return r

def __sub(a, b):
    if type(a) is bool or type(b) is bool:
        raise ValueError
    return a - b

def __mod(a, b):
    if not (__num(a) and __num(b)) or type(a) is bool or type(b) is bool:
        raise ValueError
    return a % b

def __idx(a, b):
    if type(b) is not int or type(a) not in (list, tuple, str, dict):
        raise ValueError
    return a[b]

def __cmp(a, b):
    if type(a) is bool or type(b) is bool:
        raise ValueError
    if __num(a) != __num(b) or (not __num(a) and type(a) is not type(b)):
        raise ValueError
    return a, b

def __in(a, b):
    if type(b) not in (list, tuple, str, set, dict) or (type(b) is str and type(a) is not str):
        raise ValueError
    return a in b

def __setop(f):
    def g(a, b):
        if type(a) is set and type(b) is set:
            return f(a, b)
        if type(a) is int and type(b) is int and type(a) is not bool:
            return f(a, b)
        raise ValueError
    return g

def __count(a, b):
    if type(a) is str:
        if type(b) is not str or not b:
            raise ValueError
    elif type(a) not in (list, tuple):
        raise ValueError
    return a.count(b)

def __split(a, b):
    if type(a) is not str or type(b) is not str or not b:
        raise ValueError
    return a.split(b)

def __joinby(a, b):
    if type(b) is not str or type(a) is str or not all(type(x) is str for x in a):
        raise ValueError
    return b.join(a)

def __round2(a, b):
    if type(a) is not float or type(b) is not int or not 0 <= b <= 10:
        raise ValueError
    return round(a, b)

def __sl1(a, b):
    if type(b) is not int or type(a) not in (list, tuple, str):
        raise ValueError
    return a[:b]

def __sl2(a, b):
    if type(b) is not int or type(a) not in (list, tuple, str):
        raise ValueError
    return a[b:]

def __mx(a, b):
    __cmp(a, b)
    return max(a, b)

def __mn(a, b):
    __cmp(a, b)
    return min(a, b)

def __sw(a, b):
    if type(a) is not str or type(b) is not str:
        raise ValueError
    return a.startswith(b)

def __ew(a, b):
    if type(a) is not str or type(b) is not str:
        raise ValueError
    return a.endswith(b)

def __gcd(a, b):
    if type(a) is not int or type(b) is not int:
        raise ValueError
    return __m.gcd(a, b)

def __div(a, b):
    if not (__num(a) and __num(b)) or type(a) is bool or type(b) is bool:
        raise ValueError
    return a / b

def __fdiv(a, b):
    if not (__num(a) and __num(b)) or type(a) is bool or type(b) is bool:
        raise ValueError
    return a // b

def __ix(a, b):
    if type(a) not in (list, tuple, str):
        raise ValueError
    return a.index(b)

# les opérations binaires : (clé, fonction, gabarit, sortes rendues, commutative, inversible)
__B = [
 ("+", __add, "{} + {}", "nlst", True),
 ("-", __sub, "{} - {}", "ne", False),
 ("*", lambda a, b: __mul(a, b) if type(a) is not bool and type(b) is not bool else 1 / 0, "{} * {}", "nlst", True),
 ("/", __div, "{} / {}", "n", False),
 ("//", __fdiv, "{} // {}", "n", False),
 ("%", __mod, "{} % {}", "n", False),
 ("**", __pow, "{} ** {}", "n", False),
 ("==", lambda a, b: a == b if type(a) is not bool else 1 / 0, "{} == {}", "b", True),
 ("!=", lambda a, b: a != b if type(a) is not bool else 1 / 0, "{} != {}", "b", True),
 ("<", lambda a, b: (lambda x: x[0] < x[1])(__cmp(a, b)), "{} < {}", "b", False),
 (">", lambda a, b: (lambda x: x[0] > x[1])(__cmp(a, b)), "{} > {}", "b", False),
 ("<=", lambda a, b: (lambda x: x[0] <= x[1])(__cmp(a, b)), "{} <= {}", "b", False),
 (">=", lambda a, b: (lambda x: x[0] >= x[1])(__cmp(a, b)), "{} >= {}", "b", False),
 ("in", __in, "{} in {}", "b", False),
 ("not in", lambda a, b: not __in(a, b), "{} not in {}", "b", False),
 ("[i]", __idx, "{}[{}]", "nslt", False),
 ("[:i]", __sl1, "{}[:{}]", "lst", False),
 ("[i:]", __sl2, "{}[{}:]", "lst", False),
 ("max2", __mx, "max({}, {})", "ns", True),
 ("min2", __mn, "min({}, {})", "ns", True),
 ("count", __count, "{}.count({})", "n", False),
 ("index", __ix, "{}.index({})", "n", False),
 ("split_by", __split, "{}.split({})", "l", False),
 ("join_by", __joinby, "{1}.join({0})", "s", False),
 ("&", __setop(lambda a, b: a & b), "{} & {}", "ne", True),
 ("|", __setop(lambda a, b: a | b), "{} | {}", "ne", True),
 ("^", __setop(lambda a, b: a ^ b), "{} ^ {}", "ne", True),
 ("round2", __round2, "round({}, {})", "n", False),
 ("startswith", __sw, "{}.startswith({})", "b", False),
 ("endswith", __ew, "{}.endswith({})", "b", False),
 ("gcd", __gcd, "math.gcd({}, {})", "n", True),
 ("range2", __rng2, "list(range({}, {}))", "l", False),
]

# les fonctions des compréhensions : (clé, fonction(x, c), texte avec x et {c}, coût, prend une constante)
__FM = [
 ("x*x", lambda x, c: __mul(x, x) if __num(x) else 1 / 0, "x * x", 1, False),
 ("x**c", lambda x, c: __pow(x, c), "x ** {c}", 1, True),
 ("x*c", lambda x, c: __mul(__nu(x), c), "x * {c}", 1, True),
 ("x+c", lambda x, c: __add(x, c), "x + {c}", 1, True),
 ("x-c", lambda x, c: __sub(__nu(x), c), "x - {c}", 1, True),
 ("c-x", lambda x, c: __sub(c, __nu(x)), "{c} - x", 1, True),
 ("x%c", lambda x, c: __mod(x, c), "x % {c}", 1, True),
 ("x//c", lambda x, c: __fdiv(x, c), "x // {c}", 1, True),
 ("x/c", lambda x, c: __div(x, c), "x / {c}", 1, True),
 ("abs", lambda x, c: abs(__nu(x)), "abs(x)", 1, False),
 ("neg", lambda x, c: -__nu(x), "-x", 1, False),
 ("str", lambda x, c: str(x) if type(x) is not str else 1 / 0, "str(x)", 1, False),
 ("int", lambda x, c: int(x) if type(x) in (str, float) else 1 / 0, "int(x)", 1, False),
 ("len", lambda x, c: len(__it(x)), "len(x)", 1, False),
 ("sum", lambda x, c: sum(__it(x)), "sum(x)", 1, False),
 ("max", lambda x, c: max(__it(x)), "max(x)", 1, False),
 ("min", lambda x, c: min(__it(x)), "min(x)", 1, False),
 ("sorted", lambda x, c: sorted(__it(x)), "sorted(x)", 1, False),
 ("[0]", lambda x, c: __sq(x)[0], "x[0]", 1, False),
 ("[1]", lambda x, c: __sq(x)[1], "x[1]", 1, False),
 ("[-1]", lambda x, c: __sq(x)[-1], "x[-1]", 1, False),
 ("[::-1]", lambda x, c: __sq(x)[::-1], "x[::-1]", 1, False),
 ("[c]", lambda x, c: __idx(x, c), "x[{c}]", 1, True),
 ("upper", lambda x, c: __si(x).upper(), "x.upper()", 1, False),
 ("lower", lambda x, c: __si(x).lower(), "x.lower()", 1, False),
 ("ord", lambda x, c: ord(x) if type(x) is str else 1 / 0, "ord(x)", 1, False),
 ("list", lambda x, c: list(__it(x)), "list(x)", 1, False),
 ("tuple", lambda x, c: tuple(__it(x)), "tuple(x)", 1, False),
 ("x*x*x", lambda x, c: __mul(__mul(x, x), x) if __num(x) else 1 / 0, "x * x * x", 2, False),
 ("x%c==0", lambda x, c: __mod(x, c) == 0, "x % {c} == 0", 2, True),
 ("x*c+.", lambda x, c: __add(__mul(__nu(x), c), 1), "x * {c} + 1", 2, True),
]

__FP = [
 ("x%c==0", lambda x, c: __mod(x, c) == 0, "x % {c} == 0", 2, True),
 ("x%c!=0", lambda x, c: __mod(x, c) != 0, "x % {c} != 0", 2, True),
 ("x>c", lambda x, c: (lambda z: z[0] > z[1])(__cmp(x, c)), "x > {c}", 1, True),
 ("x<c", lambda x, c: (lambda z: z[0] < z[1])(__cmp(x, c)), "x < {c}", 1, True),
 ("x>=c", lambda x, c: (lambda z: z[0] >= z[1])(__cmp(x, c)), "x >= {c}", 1, True),
 ("x<=c", lambda x, c: (lambda z: z[0] <= z[1])(__cmp(x, c)), "x <= {c}", 1, True),
 ("x==c", lambda x, c: x == c, "x == {c}", 1, True),
 ("x!=c", lambda x, c: x != c, "x != {c}", 1, True),
 ("x in c", lambda x, c: __in(x, c), "x in {c}", 1, True),
 ("x not in c", lambda x, c: not __in(x, c), "x not in {c}", 1, True),
 ("isupper", lambda x, c: __si(x).isupper(), "x.isupper()", 1, False),
 ("islower", lambda x, c: __si(x).islower(), "x.islower()", 1, False),
 ("isdigit", lambda x, c: __si(x).isdigit(), "x.isdigit()", 1, False),
 ("isalpha", lambda x, c: __si(x).isalpha(), "x.isalpha()", 1, False),
 ("isalnum", lambda x, c: __si(x).isalnum(), "x.isalnum()", 1, False),
 ("isspace", lambda x, c: __si(x).isspace(), "x.isspace()", 1, False),
 ("len(x)==c", lambda x, c: len(__it(x)) == c, "len(x) == {c}", 2, True),
 ("len(x)>c", lambda x, c: len(__it(x)) > c, "len(x) > {c}", 2, True),
 ("x", lambda x, c: bool(x), "x", 0, False),
]

__SORTIE = []
__MILIEUX = []

def __prox(v, y):
    if __eg(v, y):
        return 1.0
    kv, ky = __kind(v), __kind(y)
    if kv != ky:
        return 0.0
    p = 0.2
    try:
        if kv == "n":
            return p + 0.6 / (1 + abs(v - y) / (abs(y) + 1))
        if kv in "lste":
            if len(v) == len(y):
                p += 0.15
            a, b = sorted(map(repr, v)), sorted(map(repr, y))
            if a == b:
                return p + 0.5
            communs = len(set(a) & set(b))
            return p + 0.35 * communs / max(len(set(b)), 1)
    except Exception:
        pass
    return p
__NE = [0]

def __kind(v):
    t = type(v)
    if t is bool: return "b"
    if t in (int, float): return "n"
    if t is str: return "s"
    if t is list: return "l"
    if t is tuple: return "t"
    if t is set: return "e"
    if t is dict: return "d"
    return "?"

__ERR = ("⊥erreur",)
__TOL = [False]

def __composer(V, T, X, K, F, tmax=6.0, cmax=3, caps=(0, 4000, 40000), k=20, bool_ok=True, nmid=0, tol=False):
    """V : entrées visibles (liste de tuples) ; T : sorties attendues ; X : entrées tirées (sans sortie) ; K : constantes (textes) ;
    F : log-fréquences des opérations. Rend le nombre de propositions (lues ensuite par __res).
    `tol` (lot 2) : une opération qui échoue (ou sort des bornes) sur une ENTRÉE TIRÉE ne retire plus l'expression : sa valeur y vaut
    `__ERR` (et toute opération sur `__ERR` aussi) ; seules les entrées des assertions visibles doivent réussir. Sans `tol` (défaut,
    la version de la passe du 4 novembre) : `[x ** n for x in nums]` (MBPP train 623) était retirée dès qu'une entrée tirée avait
    n > 64 (`__pow` lève), et seules des écritures détournées (`[x ** n for x in tuple(nums)]`…) restaient."""
    __TOL[0] = tol
    t0 = __t.perf_counter()
    nv = len(V)
    E = list(V) + list(X)
    ne = len(E)
    npar = len(V[0])
    __NE[0] = 0
    # une entrée : (texte, atome, coût, vec, freq, params employés, clés)
    pools = [[] for _ in range(cmax)]
    vues = {}
    parvis = {}     # clé des valeurs visibles → entrées (pour la rencontre au milieu)
    sols = {}
    tk = __kind(T[0])
    if any(__kind(t) != tk for t in T):
        tk = "?"

    def temps():
        return __t.perf_counter() - t0 > tmax

    def solution(txt, cout, freq, used, cles):
        cle = txt
        if cle not in sols:
            sols[cle] = (txt, cout, freq, used, cles)

    def ajouter(txt, atome, cout, vec, freq, used, cles, garder):
        __NE[0] += 1
        okv = True
        if garder:
            for i in range(nv):
                if not __eg(vec[i], T[i]):
                    okv = False
                    break
        if okv and used:
            solution(txt, cout, freq, used, cles)
        if not garder:
            return
        c = __cle(vec)
        if c is None or c in vues:
            return
        if len(pools[cout]) >= caps[cout]:
            return
        vues[c] = True
        ent = (txt, atome, cout, vec, freq, used, cles)
        pools[cout].append(ent)
        cv = __cle(vec[:nv])
        if cv is not None:
            l = parvis.setdefault(cv, [])
            if len(l) < 4:
                l.append(ent)

    def P(ent):
        return ent[0] if ent[1] else "(" + ent[0] + ")"

    def fq(key):
        return F.get(key, 0.0)

    # coût 0 : paramètres et constantes
    for j in range(npar):
        vec = [e[j] for e in E]
        ent = ("ABCDEFGH"[j], True, 0, vec, 0.0, frozenset([j]), ())
        pools[0].append(ent)
        vues[__cle(vec)] = True
        cv = __cle(vec[:nv])
        parvis.setdefault(cv, []).append(ent)
    for kt in K:
        val = eval(kt)
        vec = [val] * ne
        c = __cle(vec)
        if c in vues:
            continue
        ent = (kt, True, 0, vec, 0.0, frozenset(), ())
        vues[c] = True
        pools[0].append(ent)
        parvis.setdefault(__cle(vec[:nv]), []).append(ent)
    scal0 = [p for p in pools[0] if all(__kind(v) in "nsb" for v in p[3])]
    cs_pool = [p for p in pools[0]]

    def appliquer_u(op, a, cout, garder):
        cle, f, fmt, sortes = op
        if not garder and tk not in sortes and tk != "?":
            return
        vec = []
        try:
            if garder:
                for i, v in enumerate(a[3]):
                    if __TOL[0] and i >= nv:
                        if v is __ERR:
                            vec.append(__ERR)
                            continue
                        try:
                            r = f(v)
                        except Exception:
                            r = __ERR
                        vec.append(r if __ok(r) else __ERR)
                        continue
                    r = f(v)
                    if not __ok(r):
                        return
                    vec.append(r)
            else:
                for i in range(nv):
                    r = f(a[3][i])
                    if not __eg(r, T[i]):
                        return
                    vec.append(r)
                if all(__eg(a[3][i], T[i]) for i in range(nv)):
                    return
        except Exception:
            return
        pre = fmt.startswith("{}") or fmt.startswith("-") or fmt.startswith("not")
        txt = fmt.format(P(a) if pre else a[0])
        atome = not (fmt.startswith("-") or fmt.startswith("not"))
        ajouter(txt, atome, cout, vec, a[4] + fq(cle), a[5], a[6] + (cle,), garder)

    def appliquer_b(op, a, b, cout, garder):
        cle, f, fmt, sortes, comm = op
        if not garder and tk not in sortes and tk != "?":
            return
        vec = []
        try:
            if garder:
                for i in range(ne):
                    if __TOL[0] and i >= nv:
                        if a[3][i] is __ERR or b[3][i] is __ERR:
                            vec.append(__ERR)
                            continue
                        try:
                            r = f(a[3][i], b[3][i])
                        except Exception:
                            r = __ERR
                        vec.append(r if __ok(r) else __ERR)
                        continue
                    r = f(a[3][i], b[3][i])
                    if not __ok(r):
                        return
                    vec.append(r)
            else:
                for i in range(nv):
                    r = f(a[3][i], b[3][i])
                    if not __eg(r, T[i]):
                        return
                    vec.append(r)
                if all(__eg(a[3][i], T[i]) for i in range(nv)) or all(__eg(b[3][i], T[i]) for i in range(nv)):
                    return
        except Exception:
            return
        if fmt.startswith("{} "):
            txt, atome = fmt.format(P(a), P(b)), False
        elif fmt.startswith("{}[") or fmt.startswith("{}."):
            txt, atome = fmt.format(P(a), b[0]), True
        elif fmt.startswith("{1}"):
            txt, atome = fmt.format(a[0], P(b)), True
        else:
            txt, atome = fmt.format(a[0], b[0]), True
        ajouter(txt, atome, cout, vec, a[4] + b[4] + fq(cle), a[5] | b[5], a[6] + b[6] + (cle,), garder)

    def comprehensions(it, fcout, cout, garder):
        # [F(x) for x in it] et [x for x in it if P(x)] ; F, P de coût fcout ; it : entrée itérable
        if not all(type(v) in (list, tuple, str, set) for v in it[3]):
            return
        if not garder and tk not in "nlb" and tk != "?":
            return
        for (fam, table) in (("map", __FM), ("filt", __FP)):
            for (cle, f, fmt, fc, prend) in table:
                if fc != fcout:
                    continue
                cands = cs_pool if prend else [None]
                for cst in cands:
                    if temps():
                        return
                    vec = []
                    try:
                        for i in range(ne if garder else nv):
                            cv = cst[3][i] if cst is not None else None
                            if __TOL[0] and i >= nv:
                                if it[3][i] is __ERR or cv is __ERR:
                                    vec.append(__ERR)
                                    continue
                                try:
                                    r = [f(x, cv) for x in it[3][i]] if fam == "map" else [x for x in it[3][i] if f(x, cv)]
                                except Exception:
                                    r = __ERR
                                vec.append(r if __ok(r) else __ERR)
                                continue
                            if fam == "map":
                                r = [f(x, cv) for x in it[3][i]]
                            else:
                                r = [x for x in it[3][i] if f(x, cv)]
                            if not __ok(r) or (not garder and not __eg(r, T[i])):
                                raise ValueError
                            vec.append(r)
                    except Exception:
                        continue
                    corps = fmt.format(c=P(cst) if cst is not None else "")
                    if fam == "map":
                        txt = "[" + corps + " for x in " + P(it) + "]"
                    else:
                        txt = "[x for x in " + P(it) + " if " + corps + "]"
                    used = it[5] | (cst[5] if cst is not None else frozenset())
                    freq = it[4] + fq(fam) + fq("λ:" + cle) + (cst[4] if cst is not None else 0.0)
                    ajouter(txt, True, cout, vec, freq, used, it[6] + (fam, "λ:" + cle), garder)

    def unaires(cout, garder):
        for a in list(pools[cout - 1]):
            if temps():
                return
            for op in __U:
                appliquer_u(op, a, cout, garder)

    def binaires(cout, garder):
        for i in range(cout):
            j = cout - 1 - i
            if not garder and i > 0 and j > 0:
                continue      # au dernier pas, les deux côtés composés passent par la rencontre au milieu
            for a in pools[i]:
                if temps():
                    return
                for b in pools[j]:
                    if not a[5] and not b[5]:
                        continue
                    for op in __B:
                        if op[4] and i == j and id(a) > id(b):
                            continue
                        appliquer_b(op, a, b, cout, garder)

    def compr(cout, garder):
        for i in range(cout):
            fc = cout - 1 - i
            if fc > 2:
                continue
            for it in (pools[i][:300] if i > 0 else pools[i]):
                if temps():
                    return
                comprehensions(it, fc, cout, garder)

    def rencontre():
        # la rencontre au milieu (coût jusqu'à cmax + 1) : X op Y = T, Y cherché dans la table des valeurs visibles
        if tk in "nlst":
            tous = [e for p in pools for e in p]
            for a in tous:
                if temps():
                    break
                for (cle, inv) in (("+", 0), ("-", 1), ("r-", 2), ("*", 3)):
                    besoin = []
                    try:
                        for i in range(nv):
                            x, t = a[3][i], T[i]
                            if inv == 0:
                                if __num(t) and __num(x) and type(x) is not bool:
                                    besoin.append(t - x)
                                elif type(t) in (list, tuple, str) and type(x) is type(t) and t[:len(x)] == x and len(x) < len(t):
                                    besoin.append(t[len(x):])
                                else:
                                    raise ValueError
                            elif inv == 1:
                                if not (__num(t) and __num(x)) or type(x) is bool:
                                    raise ValueError
                                besoin.append(x - t)
                            elif inv == 2:
                                if not (__num(t) and __num(x)) or type(x) is bool:
                                    raise ValueError
                                besoin.append(t + x)
                            else:
                                if not (__num(t) and type(x) is int and x != 0 and type(t) is int and t % x == 0):
                                    raise ValueError
                                besoin.append(t // x)
                    except Exception:
                        continue
                    cv = __cle(besoin)
                    if cv is None:
                        continue
                    for b in parvis.get(cv, ()):
                        cout = a[2] + b[2] + 1
                        if cout > cmax + 1 or not (a[5] | b[5]):
                            continue
                        neutre = 1 if inv == 3 else 0
                        if any(all(type(v) in (int, float) and v == neutre for v in z[3][:nv]) for z in (a, b)):
                            continue      # `X + 0`, `X * 1` : X est déjà la sortie
                        if any(all(__eg(v, T[i]) for i, v in enumerate(z[3][:nv])) for z in (a, b)):
                            continue
                        if inv == 0:
                            txt = P(a) + " + " + P(b)
                            cl = "+"
                        elif inv == 1:
                            txt = P(a) + " - " + P(b)
                            cl = "-"
                        elif inv == 2:
                            txt = P(b) + " - " + P(a)
                            cl = "-"
                        else:
                            txt = P(a) + " * " + P(b)
                            cl = "*"
                        solution(txt, cout, a[4] + b[4] + fq(cl), a[5] | b[5], a[6] + b[6] + (cl,))

    tfin = tmax
    for cout in range(1, cmax):
        tmax = tfin * (0.25 if cout == 1 else 0.6)    # la montée laisse du temps au dernier pas
        unaires(cout, True)
        binaires(cout, True)
        compr(cout, True)
    tmax = tfin
    rencontre()
    compr(cmax, False)
    unaires(cmax, False)
    binaires(cmax, False)
    out = []
    for (txt, cout, freq, used, cles) in sols.values():
        if not bool_ok and type(T[0]) is bool:
            continue
        out.append((npar - len(used), cout, -freq, len(txt), txt, list(cles)))
    out.sort()
    out = out[:400]
    # l'accord entre propositions : chaque proposition est calculée sur les entrées tirées (sans sortie) ; deux propositions qui y rendent
    # les mêmes valeurs sont d'une même classe ; poids d'une classe = somme des 2^-coût de ses membres
    classes = {}
    cles_tirees = []
    for x in out:
        vec = []
        for i in range(nv, ne):
            env = {"ABCDEFGH"[j]: E[i][j] for j in range(npar)}
            env["math"] = __m
            vec.append(__eval_borne(x[4], env))
        c = __cle(vec) if ne > nv else None
        cles_tirees.append(c)
        classes[c] = classes.get(c, 0.0) + 2.0 ** -x[1]
    # les nœuds du milieu pour le parcours à deux sauts dans le calque des effets (I1) : les valeurs C déjà calculées (coût 1 ou 2),
    # rangées par leur proximité à la sortie attendue (même mesure que la recherche d'I2)
    del __MILIEUX[:]
    mids = []
    for c in (1, 2):
        if c >= len(pools):
            break
        for ent in pools[c]:
            if not ent[5]:
                continue
            pr = sum(__prox(ent[3][i], T[i]) for i in range(nv)) / nv
            if pr < 1.0:
                mids.append((-pr, ent[2], -ent[4], ent[0], ent))
    mids.sort(key=lambda m: m[:4])
    for m in mids[:nmid]:
        __MILIEUX.append((m[3], m[1], list(m[4][3][:nv]), round(-m[0], 3)))
    del __SORTIE[:]
    for x, c in list(zip(out, cles_tirees))[:k]:
        __SORTIE.append((x[4], x[1], round(-x[2], 3), x[0], x[5], round(classes[c], 4), len(classes)))
    return len(out)

def __eval_borne(texte, env, dt=0.05):
    """L'évaluation d'une proposition sur une entrée tirée, bornée en temps (50 ms, sans toucher à la borne de l'appel) et en taille
    (`__ok`) : MBPP 55, `a * r * r ** (a + 2)` sur une entrée tirée à grands entiers rendait un entier de milliers de chiffres, puis
    `OverflowError` dans le juge ; une valeur hors bornes ou trop lente vaut une erreur (lot 2, 4 novembre 2026)."""
    import signal as __sig
    reste = __sig.getitimer(__sig.ITIMER_REAL)[0]
    if reste and reste <= dt:
        dt = 0.0
    t0 = __t.perf_counter()
    if dt:
        __sig.setitimer(__sig.ITIMER_REAL, dt)
    try:
        v = eval(texte, env)
        r = v if __ok(v) else ("erreur", "hors bornes")
    except BaseException as er:
        if dt == 0.0 and type(er).__name__ == "Delai":
            raise
        r = ("erreur", type(er).__name__)
    finally:
        if dt:
            ecoule = __t.perf_counter() - t0
            __sig.setitimer(__sig.ITIMER_REAL, max(1e-3, reste - ecoule) if reste else 0)
    return r

def __res(i):
    return __SORTIE[i]

def __mid(i):
    return __MILIEUX[i]

def __stat():
    return __NE[0]
'''


# ═══════════════════════════════ 2. les fréquences des opérations dans MBPP train ═══════════════════════════════

_BINOPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
           ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
_CMPOPS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.Gt: ">", ast.LtE: "<=", ast.GtE: ">=", ast.In: "in", ast.NotIn: "not in"}
_METHODES = {"upper", "lower", "split", "strip", "title", "swapcase", "capitalize", "isupper", "islower", "isdigit", "isalpha",
             "count", "index", "join", "startswith", "endswith", "keys", "values", "items"}


def cles_d_operations(noeud: ast.AST) -> list[str]:
    """Les opérations écrites dans un arbre, avec les clés du catalogue du fils : `sorted(set(A))` → ['sorted', 'set'] ;
    `[x for x in A if x % 2 == 0]` → ['filt', '%', '=='] ; `A[::-1]` → ['[::-1]']."""
    cles = []
    for n in ast.walk(noeud):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                cles.append(f.id + ("2" if f.id in ("max", "min") and len(n.args) == 2 else ""))
            elif isinstance(f, ast.Attribute):
                cles.append(f.attr if f.attr in _METHODES else f.attr)
        elif isinstance(n, ast.BinOp) and type(n.op) in _BINOPS:
            cles.append(_BINOPS[type(n.op)])
        elif isinstance(n, ast.Compare):
            cles.extend(_CMPOPS.get(type(o), "cmp") for o in n.ops)
        elif isinstance(n, ast.UnaryOp):
            cles.append("not" if isinstance(n.op, ast.Not) else "neg")
        elif isinstance(n, ast.Subscript):
            s = n.slice
            if isinstance(s, ast.Slice):
                if s.step is not None and s.lower is None and s.upper is None:
                    cles.append("[::-1]")
                elif s.lower is None:
                    cles.append("[:i]" if not (isinstance(s.upper, ast.UnaryOp)) else "[:-1]")
                else:
                    cles.append("[i:]" if not (isinstance(s.lower, ast.Constant) and s.lower.value == 1) else "[1:]")
            elif isinstance(s, ast.Constant) and s.value in (0, -1):
                cles.append("[0]" if s.value == 0 else "[-1]")
            elif isinstance(s, ast.UnaryOp) and isinstance(s.operand, ast.Constant) and s.operand.value == 1:
                cles.append("[-1]")
            else:
                cles.append("[i]")
        elif isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            cles.append("filt" if any(g.ifs for g in n.generators) else "map")
    return cles


def nombre_d_operations(noeud: ast.AST) -> int:
    """Le coût d'une expression au sens de ce module : une opération par appel, opérateur, comparaison (par opérateur), indice ou
    tranche, compréhension ; `sorted(set(A))` = 2 ; `sum(x * x for x in A)` = 3 ; `A[::-1] == A` = 2 ; un nom ou un littéral = 0."""
    return len(cles_d_operations(noeud)) + sum(1 for n in ast.walk(noeud) if isinstance(n, ast.BoolOp)) \
        + sum(1 for n in ast.walk(noeud) if isinstance(n, ast.IfExp))


_FREQ: dict = {}


def frequences() -> dict:
    """log(1 + compte) de chaque clé d'opération dans les références de MBPP train (et les clés des compréhensions, `λ:x%c==0`, lues
    sur le texte des lambdas et des conditions). Calculé une fois et gardé dans `DONNEES/frequences.json`."""
    if _FREQ:
        return _FREQ
    chemin = DONNEES / "frequences.json"
    if chemin.exists():
        _FREQ.update(json.loads(chemin.read_text(encoding="utf-8")))
        return _FREQ
    from code_sachable.recherche_valeurs import _taches
    c: Counter = Counter()
    for t in _taches("mbpp-full", "train", None) + _taches("mbpp-full", "prompt", None):
        try:
            arbre = ast.parse(t["code"])
        except SyntaxError:
            continue
        c.update(cles_d_operations(arbre))
        for n in ast.walk(arbre):
            if isinstance(n, ast.comprehension):
                for cond in n.ifs:
                    c["λ:" + _cle_lambda(cond)] += 1
            if isinstance(n, (ast.ListComp, ast.GeneratorExp)):
                c["λ:" + _cle_lambda(n.elt)] += 1
    _FREQ.update({k: round(math.log1p(v), 4) for k, v in c.items()})
    DONNEES.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(_FREQ, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    return _FREQ


def _cle_lambda(n: ast.AST) -> str:
    """La clé de lambda du fils la plus proche d'une expression de compréhension : `x % 2 == 0` → `x%c==0`, `x ** 2` → `x**c`."""
    t = ast.unparse(n)
    t = re.sub(r"\b[a-z_]\w*\b", lambda m: m.group(0) if m.group(0) in ("len", "abs", "str", "int", "sum", "max", "min", "ord",
                                                                            "sorted", "list", "tuple", "in", "not", "is")
               else "x", t)
    t = re.sub(r"\bx\.x\(\)", "x.f()", t)
    t = re.sub(r"(?<![\w])\d+(\.\d+)?", "c", t)
    t = t.replace(" ", "")
    if t in ("x*x", "x**c", "x*c", "x+c", "x-c", "c-x", "x%c", "x//c", "x/c", "x%c==0", "x%c!=0", "x>c", "x<c", "x>=c", "x<=c",
             "x==c", "x!=c", "len(x)", "abs(x)", "str(x)", "int(x)", "x[0]", "x[-1]", "x[1]", "x"):
        return t
    if re.fullmatch(r"x(\*\*|\*|\+|-|%|//|/|>|<|>=|<=|==|!=)x", t):
        return "x" + t[1:-1] + "c"
    return t


# ═══════════════════════════════ 3. la lecture `composer` ═══════════════════════════════

def constantes_de_l_enonce(enonce: str) -> list[str]:
    """Les nombres écrits dans l'énoncé (jamais dans les tests) : « Write a function to find the n-th decagonal number » → [] ;
    « remove all elements divisible by 3 » → ['3']."""
    vus = []
    for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", enonce or ""):
        x = m.group(1)
        if x not in vus and len(x) <= 6:
            vus.append(x)
    return vus[:4]


def composer(couples: list[tuple], k: int = 20, constantes: list | None = None, entrees_sup: list[tuple] | None = None, bac=None,
             temps: float = TEMPS, cout_max: int = 3, bool_ok: bool = True, par_effets: int = 0,
             tolerer_tirees: bool = False) -> list[Composition]:
    """Les expressions de 1 à `cout_max` (+ 1 par la rencontre au milieu) opérations qui rendent la sortie de chaque couple à partir de
    ses entrées. `couples` = [(entrées en tuple, sortie)] en valeurs Python ; `constantes` = textes de constantes en plus des fixes ;
    `entrees_sup` = entrées tirées sans sortie (pour séparer deux expressions égales par hasard sur les couples) ; `par_effets` = nombre
    de nœuds du milieu C pour le parcours à deux sauts dans le calque des effets d'I1 (`deux_sauts`), 0 : aucun."""
    from code_sachable.bac import Bac
    if not couples:
        return []
    V = [tuple(e) for e, _ in couples]
    T = [s for _, s in couples]
    if len({len(e) for e in V}) != 1 or not V[0]:
        return []
    X = [tuple(e) for e in (entrees_sup or []) if len(e) == len(V[0])]
    K = [repr(c) for c in CONSTANTES_FIXES] + [c for c in (constantes or []) if c not in ("0", "1", "2", "10")]
    programme = AIDE_BAC + f"\n__ARGS = ({V!r}, {T!r}, {X!r}, {K!r}, {frequences()!r})\n"
    propre = bac is None
    if propre:
        bac = Bac(delai=temps + 3)
    ancien = bac.delai
    try:
        bac.delai = temps + 3
        appel = (f"__composer(*__ARGS, tmax={temps}, cmax={cout_max}, caps={CAP_NIVEAU!r}, k={3 * k}, bool_ok={bool_ok}, "
                 f"nmid={par_effets}, tol={bool(tolerer_tirees)})")
        r = bac.appels(programme, [appel] + [f"__res({i})" for i in range(3 * k)] + [f"__mid({i})" for i in range(par_effets)],
                       delai_programme=5.0)
    finally:
        bac.delai = ancien
        if propre:
            bac._arreter()
    if isinstance(r, str) or not r or r[0][0] != "valeur":
        return []
    mids = []
    if par_effets:
        for etat, texte in r[1 + 3 * k:]:
            if etat == "valeur":
                mids.append(ast.literal_eval(texte))
        r = r[:1 + 3 * k]
    sortie, vues = [], set()
    ncl_tache = 0
    for etat, texte in r[1:]:
        if etat != "valeur":
            break
        t, c, f, ine, cles, poids, ncl = ast.literal_eval(texte)
        ncl_tache = ncl
        if len(sortie) >= 3 * k:
            break
        forme = forme_canonique(t)
        if forme in vues:
            continue
        vues.add(forme)
        sortie.append(Composition(texte=t, cout=c, frequence=f, inemployees=ine, cles=cles, accord=poids, classes=ncl))
    connues = compositions_connues()
    if mids or connues:
        for c in deux_sauts(couples, mids, bac, len(V[0])) if mids else []:
            forme = forme_canonique(c.texte)
            if forme not in vues:
                vues.add(forme)
                c.classes = ncl_tache
                sortie.append(c)
        # un composé déjà rangé dans le calque `compositions` (vérifié sur une tâche d'entraînement) est UN pas : son coût de rang est 1
        sortie.sort(key=lambda c: (c.inemployees, 1 if forme_canonique(c.texte) in connues else c.cout, c.texte.count("="),
                                   -connues.get(forme_canonique(c.texte), 0), -c.frequence, len(c.texte)))
    return sortie[:k]


# une méthode qui modifie son receveur et rend None : écrite comme valeur rendue, elle rend None (`return A.split().sort()`)
MUTANTES = re.compile(r"\.(sort|append|extend|insert|remove|reverse|clear|update|add|discard|setdefault|popitem)\(|"
                      r"heapq\.(heapify|heappush)\(")


# une opération qui rend un itérateur (jamais égal à une liste écrite dans une assertion) : I1 la compte exacte « à un itérateur près »
ITERATEURS = re.compile(r"(map|filter|zip|reversed|enumerate|iter|itertools\.\w+)\(")


def source_d_une_proposition(texte: str) -> str:
    """Le texte d'une proposition d'I1 écrit en Python : ses fonctions en argument ont un nom lisible (`key=x[0]`, `map(x * 2, A)`),
    remplacé par leur source (`key=lambda x: x[0]`, `map(lambda x: x * 2, A)`) ; `sorted(A, key=sum)` reste tel quel."""
    from code_sachable.effets import CLES, FONCTIONS
    for nom, src in sorted({**FONCTIONS, **CLES}.items(), key=lambda kv: -len(kv[0])):
        if src.startswith("lambda") and nom in texte:
            texte = re.sub(r"(?<=[(,=] )" + re.escape(nom) + r"(?=[,)])|(?<=[(=])" + re.escape(nom) + r"(?=[,)])", src, texte)
    return texte


CHEMIN_COMPOSITIONS = DONNEES / "compositions.rkyv"
_CONNUES: list = []


def compositions_connues(chemin: Path = CHEMIN_COMPOSITIONS) -> dict:
    """Les compositions rangées dans le calque `compositions` de takalaya (`ranger_compositions`) : {forme canonique : nombre de tâches
    d'entraînement où elle est verte et juste}. Vide si la base n'existe pas."""
    if _CONNUES:
        return _CONNUES[0]
    sortie: dict = {}
    if chemin.exists():
        import takalaya as tk
        m = tk.Takalaya.load(str(chemin))
        calque = next((c for c in m.root_calques() if m.name(c) == "compositions"), None)
        if calque is not None:
            for n in m.calque_members(calque, None):
                if m.name(m.head(n)) != "composition":
                    continue
                parts = {m.name(r): x for r, x in m.parts(n)}
                if "forme" in parts:
                    sortie[m.name(parts["forme"]).split(":", 1)[1]] = m.compound_count(n)
    _CONNUES.append(sortie)
    return sortie


def ranger_compositions(chemins: list[Path], jeu: str = "mbpp-full", cote: str = "train", chemin: Path = CHEMIN_COMPOSITIONS) -> dict:
    """Range dans takalaya les compositions vertes et justes trouvées sur des tâches d'ENTRAÎNEMENT (fichiers de `mesurer --cote train`) :
    une composition = un NŒUD COMPOSÉ `composition{forme: forme:<texte en A, B…>}` dans le calque `compositions`, de compte = nombre de
    tâches ; ses effets, exécutés une fois, rangés sur le composé : un lien `exemple` vers le composé `exemple{entrée, sortie}` de chaque
    couple visible, un lien `coût`. Exemple : `sorted(set(A))`, verte et juste sur deux tâches, compte 2, exemples
    `([3, 1, 3],) → [1, 3]`…"""
    import takalaya as tk
    from code_sachable.recherche_valeurs import _taches
    taches = {t["id"]: t for t in _taches(jeu, cote, None)}
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:compositions")
    calque = m.create_calque(None, m.declare_type(schema, "compositions"), "compositions")
    r = {x: m.declare_role(schema, x) for x in ("forme", "exemple", "entrée", "sortie", "coût")}
    tete_c, tete_e = m.intern("composition"), m.intern("exemple")
    notions: dict = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    n_comp, n_ex = Counter(), 0
    for ch in chemins:
        for ligne in open(ch, encoding="utf-8"):
            row = json.loads(ligne)
            t = taches.get(row["id"])
            if t is None or row.get("sortie_booleenne"):
                continue
            for v in row.get("verts", []):
                juste = v.get("juste_strict") if "juste_strict" in v else v.get("juste_ancien")
                if not juste or v["rang"] > len(row.get("infos", [])):
                    continue
                info = row["infos"][v["rang"] - 1]
                if len(info) < 4:
                    continue
                forme = forme_canonique(info[3])
                n, _ = m.compound_in(calque, tete_c, [(r["forme"], notion("forme:" + forme))], 1)
                n_comp[forme] += 1
                m.accumulate(n, r["coût"], notion("coût"), max(1, int(info[2])))
                q = question_de_la_tache(t, entrees_sup=0) or {"couples": []}
                for e, sortie in q["couples"]:
                    ex, _ = m.compound(tete_e, [(r["entrée"], notion(repr(e))),
                                                (r["sortie"], notion(repr(sortie)))], 1)
                    m.accumulate(n, r["exemple"], ex, 1)
                    n_ex += 1
                break                   # la première composition juste d'une tâche
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    return {"compositions": len(n_comp), "tâches": sum(n_comp.values()), "exemples": n_ex,
            "plus fréquentes": n_comp.most_common(10)}


def deux_sauts(couples: list[tuple], milieux: list[tuple], bac, npar: int, k_saut: int = 5, temps_max: float = TEMPS_SAUTS) -> list[Composition]:
    """Le parcours à deux sauts dans le calque des effets d'I1 : A → C → B, où C est une valeur déjà calculée par la montée (une
    opération appliquée aux entrées, exécutée) et C → B une opération du calque des effets (`Effets.operations_pour_couples`, ses 300
    opérations de la bibliothèque), cherchée sur les couples (C et les entrées, sortie). Comme un chemin à deux sauts de 2Wiki dont le nœud
    du milieu se calcule. Exemple réel (couples `'b a c'` → `['a', 'b', 'c']`, `'z y'` → `['y', 'z']`, `'m n m'` → `['m', 'm', 'n']`) :
    C = `A.split()` (coût 1, calculé : `['b', 'a', 'c']`…), puis le calque des effets range `sorted(C)` exact sur les trois couples →
    `sorted(A.split())`, coût 2.
    `milieux` = [(texte de C en A, B…, coût, valeurs de C sur les couples, proximité)] ; rend les compositions exactes sur tous les
    couples, de coût = coût(C) + 1."""
    from code_sachable.recherche_valeurs import _effets
    E = _effets()
    if E is None:
        return []
    sortie = []
    lettres = "ABCDEFGH"
    import time as _t
    t0 = _t.perf_counter()
    for texte_c, cout_c, valeurs, _prox in milieux:
        if _t.perf_counter() - t0 > temps_max:
            break          # chaque requête au calque des effets coûte 0,1 à 3 s selon le nombre d'entrées
        couples2 = [([cv] + list(e), s) for cv, (e, s) in zip(valeurs, couples)]
        try:
            props = E.operations_pour_couples(couples2, k=k_saut, litteraux=[], bac=bac)
        except Exception:  # noqa: BLE001 — un saut qui échoue n'arrête pas les autres
            continue
        for p in props:
            if not p.toutes_exactes or re.search(r"(?<![\w.])L\d", p.texte) or MUTANTES.search(p.texte) \
                    or ITERATEURS.match(p.texte):
                continue
            t = source_d_une_proposition(p.texte)
            t = re.sub(r"(?<![\w.'\"])([A-H])(?![\w'\"])", lambda m: f"⟦{lettres.index(m.group(1))}⟧", t)
            if "⟦0⟧" not in t:
                continue          # l'opération n'emploie pas C : ce n'est pas un chemin à deux sauts
            t = t.replace("⟦0⟧", f"({texte_c})")
            t = re.sub(r"⟦(\d)⟧", lambda m: lettres[int(m.group(1)) - 1], t)
            try:
                t = ast.unparse(ast.parse(t, mode="eval"))
            except SyntaxError:
                continue
            employes = {x for x in re.findall(r"(?<![\w.'\"])([A-H])(?![\w'\"])", t)}
            sortie.append(Composition(texte=t, cout=cout_c + 1, frequence=p.frequence, inemployees=npar - len(employes),
                                      cles=["I1:" + p.op]))
    return sortie


class _Canon(ast.NodeTransformer):
    def visit_BinOp(self, n):
        self.generic_visit(n)
        if isinstance(n.op, (ast.Add, ast.Mult, ast.BitAnd, ast.BitOr, ast.BitXor)):
            g, d = ast.unparse(n.left), ast.unparse(n.right)
            if isinstance(n.op, ast.Add) and not all(isinstance(x, (ast.Name, ast.Constant, ast.BinOp)) for x in (n.left, n.right)):
                return n      # `A + B` sur des listes ou des chaînes n'est pas commutatif
            if g > d:
                n.left, n.right = n.right, n.left
        return n

    def visit_Compare(self, n):
        self.generic_visit(n)
        if len(n.ops) == 1 and isinstance(n.ops[0], (ast.Eq, ast.NotEq)):
            g, d = ast.unparse(n.left), ast.unparse(n.comparators[0])
            if g > d:
                n.left, n.comparators = n.comparators[0], [n.left]
        return n


def forme_canonique(texte: str) -> str:
    """Le texte d'une expression où les deux côtés de `+` (nombres), `*`, `&`, `|`, `^`, `==`, `!=` sont mis dans l'ordre : `2 * (B + A)`
    et `(A + B) * 2` ont la même forme `(A + B) * 2` (deux propositions qui calculent la même chose ne coûtent qu'un programme)."""
    try:
        return ast.unparse(_Canon().visit(ast.parse(texte, mode="eval")))
    except SyntaxError:
        return texte


def programme_de_composition(c: Composition, parametres: list[str]) -> str | None:
    """Le corps `return <expression>` de la tâche (entrées A, B… → paramètres, variable de compréhension renommée si un paramètre
    s'appelle `x`, modules importés) ; None si l'expression ne s'écrit pas. Les modules sont lus dans le texte AVANT d'y mettre les
    paramètres : MBPP 557, `def toggle_string(string)`, `A.swapcase()` → `return string.swapcase()` sans `import string` (qui
    masquerait le paramètre : c'est ce que fait `recherche_valeurs.programme_d_effet`, qui lit les modules après)."""
    from code_sachable.recherche_valeurs import MODULES_DES_EFFETS
    noms = [p.lstrip("*") for p in parametres]
    texte = c.texte
    imports = sorted({m for m in re.findall(r"(?<![\w.])([a-z_]+)\.", texte) if m in MODULES_DES_EFFETS})
    if any(m in noms for m in imports):
        return None
    if "x" in noms:
        libre = next(n for n in ("el", "y", "z", "w", "item") if n not in noms)
        texte = re.sub(r"(?<![\w.'\"])x(?![\w'\"])", libre, texte)
    manque = []

    def entree(m):
        k = "ABCDEFGH".index(m.group(0))
        if k >= len(noms):
            manque.append(k)
            return m.group(0)
        return noms[k]

    texte = re.sub(r"(?<![\w.'\"])[A-H](?![\w'\"])", entree, texte)
    if manque:
        return None
    corps = "".join(f"    import {m}\n" for m in imports) + f"    return {texte}\n"
    try:
        ast.parse("def f():\n" + corps)
    except SyntaxError:
        return None
    return corps


# ═══════════════════════════════ 4. la mesure sur MBPP ═══════════════════════════════

def expression_de_reference(tache: dict):
    """L'expression rendue par la référence quand son corps est `return E` ou `v = E` puis `return v` (docstring et imports à part) ;
    None sinon. MBPP 12 : `result = sorted(M, key=sum)` / `return result` → `sorted(M, key=sum)`."""
    try:
        arbre = ast.parse(tache["code"])
    except SyntaxError:
        return None
    for d in arbre.body:
        if isinstance(d, ast.FunctionDef) and d.name == tache["entree"]:
            corps = [s for s in d.body if not isinstance(s, (ast.Import, ast.ImportFrom))
                     and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
            if len(corps) == 1 and isinstance(corps[0], ast.Return) and corps[0].value is not None:
                return corps[0].value
            if len(corps) == 2 and isinstance(corps[0], ast.Assign) and len(corps[0].targets) == 1 \
                    and isinstance(corps[0].targets[0], ast.Name) and isinstance(corps[1], ast.Return) \
                    and isinstance(corps[1].value, ast.Name) and corps[1].value.id == corps[0].targets[0].id:
                return corps[0].value
    return None


def question_de_la_tache(tache: dict, entrees_sup: int = 4) -> dict | None:
    """Les couples visibles (entrées, attendu), les entrées tirées sans sortie, les constantes de l'énoncé : ce que `composer` reçoit
    pour une tâche. None quand les assertions visibles n'ont pas d'attendu lisible."""
    from code_sachable.recherche_valeurs import entrees_tirees, lire_but
    but = lire_but(tache)
    couples = []
    for args, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            couples.append((tuple(ast.literal_eval(args)), ast.literal_eval(att)))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
    if not couples or len({len(e) for e, _ in couples}) != 1:
        return None
    sup = []
    for texte in (entrees_tirees(tache, entrees_sup) if entrees_sup else []):
        try:
            sup.append(tuple(ast.literal_eval(texte)))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
    return {"couples": couples, "entrees_sup": sup, "constantes": constantes_de_l_enonce(tache.get("enonce", ""))}


def _parametres(tache: dict) -> list[str]:
    p = tache["parametres"]
    return ast.literal_eval(p) if isinstance(p, str) else list(p)


def propositions_de_retour(tache: dict, bac, k: int = 20, bool_ok: bool = False, temps: float = TEMPS, details: bool = False,
                           classes_max: int | None = CLASSES_MAX, par_effets: int = PAR_EFFETS, tolerer_tirees: bool = False):
    """L'INTERFACE pour une recherche (I2, C6, l'assemblage) : les corps `return <composition>` à essayer pour une tâche, dans l'ordre,
    au plus k. `bool_ok=False` : rien quand toutes les sorties attendues sont des booléens (trois booléens ne choisissent pas une
    expression parmi des milliers : `A[1] == 2` passe `[1, 2, 3] → True`, `[1, 1, 2] → False`…). Exemple (MBPP 112) :
    `["    return (diameter + height) * 2\\n", …]`. `classes_max` (retenu sur MBPP validation : 20) : une proposition d'au moins
    2 opérations est retirée quand les propositions exactes de la tâche se partagent en plus de `classes_max` classes sur les entrées
    tirées et que sa propre classe pèse moins de `ACCORD_MIN` = 0,5 (beaucoup d'expressions différentes passent les trois couples :
    `V // coins[10 % m]`, `(n * arr[1]) & 10`) ; None : aucun retrait. `par_effets` : nœuds du milieu du parcours à deux sauts (I1).
    `tolerer_tirees` (lot 2 ; défaut False = la passe du 4 novembre) : voir `__composer` (`tol`)."""
    q = question_de_la_tache(tache)
    if q is None or (not bool_ok and all(isinstance(s, bool) for _, s in q["couples"])):
        return ([], []) if details else []
    comps = composer(q["couples"], k=k, constantes=q["constantes"], entrees_sup=q["entrees_sup"], bac=bac, temps=temps,
                     bool_ok=bool_ok, par_effets=par_effets, tolerer_tirees=tolerer_tirees)
    params = _parametres(tache)
    sortie, info = [], []
    for c in comps:
        if classes_max is not None and c.cout >= 2 and c.classes > classes_max and c.accord < ACCORD_MIN:
            continue
        corps = programme_de_composition(c, params)
        if corps and corps not in sortie:
            sortie.append(corps)
            info.append((c.accord, c.classes, c.cout, c.texte))
    return (sortie, info) if details else sortie


def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    import resource
    import time as _t
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (6 << 30, 6 << 30))
    except (ValueError, OSError):
        pass
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    from code_sachable.recherche_valeurs import _taches
    taches = _taches(a["jeu"], a["cote"], a.get("limite"))
    oracle = lire_oracle(a["jeu"])
    frequences()
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for i, t in enumerate(taches):
            if i % ouvriers != rang:
                continue
            t0 = _t.perf_counter()
            r = {"id": t["id"]}
            ref = expression_de_reference(t)
            r["operations_reference"] = nombre_d_operations(ref) if ref is not None else None
            r["reference"] = ast.unparse(ref) if ref is not None else None
            try:
                corps, comps_info = propositions_de_retour(t, bac, k=a["k"], bool_ok=True, temps=a["temps"], details=True,
                                                           classes_max=None)
            except Exception as x:  # noqa: BLE001
                corps, comps_info = [], []
                r["erreur"] = f"{type(x).__name__}: {x}"[:200]
            q_bool = False
            try:
                q = question_de_la_tache(t, entrees_sup=0)
                q_bool = bool(q) and all(isinstance(s, bool) for _, s in q["couples"])
            except Exception:  # noqa: BLE001
                pass
            r["sortie_booleenne"] = q_bool
            progs = [f"def {t['entree']}({', '.join(_parametres(t))}):\n{c}" for c in corps]
            r["propositions"] = progs
            r["infos"] = [list(x) for x in comps_info]
            res = bac.tester(progs, t["tests"], t.get("setup", "")) if progs else []
            verts = []
            for j, (p, (etat, _)) in enumerate(zip(progs, res)):
                if etat != "vert":
                    continue
                v = {"rang": j + 1, "programme": p, "accord": comps_info[j][0], "classes": comps_info[j][1],
                     "cout": comps_info[j][2]}
                v["juste_ancien"] = bool(juger_reponse(t, p, bac).get("juste"))
                if t["id"] in oracle:
                    js = juger_strict(t, p, bac, oracle[t["id"]])
                    v["verdict_strict"] = js["verdict"]
                    v["juste_strict"] = js["juste_strict"]
                verts.append(v)
            r["verts"] = verts
            r["secondes"] = round(_t.perf_counter() - t0, 2)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def mesurer(jeu: str = "mbpp-full", cote: str = "validation", k: int = 20, ouvriers: int = 2, temps: float = TEMPS,
            limite: int | None = None) -> Path:
    """Pour chaque tâche : les k compositions, leurs programmes `return …` testés sur les assertions visibles, chaque vert jugé
    (ancien juge et juge strict). Écrit `DONNEES/compositions-<jeu>-<cote>-k<k>.jsonl`."""
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    frequences()
    nom = f"compositions-{jeu}-{cote}-k{k}" + (f"-n{limite}" if limite else "")
    a = {"jeu": jeu, "cote": cote, "k": k, "temps": temps, "limite": limite}
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for rg in range(ouvriers):
        chemin = str(DONNEES / f"{nom}.part{rg}.jsonl")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(rg, ouvriers, a, chemin))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda r: r["id"])
    sortie = DONNEES / f"{nom}.jsonl"
    with sortie.open("w", encoding="utf-8") as f:
        for r in lignes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    return sortie


def _filtrer(r: dict, classes_max: int | None, bool_ok: bool) -> tuple[int, list[dict]]:
    """Les propositions d'une ligne de mesure après les retraits de `propositions_de_retour` (sorties booléennes, ambiguïté) : (nombre
    gardé, verts gardés avec leur rang renuméroté parmi les gardées)."""
    if not bool_ok and r.get("sortie_booleenne"):
        return 0, []
    infos = r.get("infos") or [[0.0, 0, 0]] * len(r["propositions"])
    garde = [j for j, (acc, ncl, cout, *_) in enumerate(infos)
             if classes_max is None or not (cout >= 2 and ncl > classes_max and acc < ACCORD_MIN)]
    nouveau = {j + 1: i + 1 for i, j in enumerate(garde)}
    verts = [dict(v, rang=nouveau[v["rang"]]) for v in r["verts"] if v["rang"] in nouveau]
    return len(garde), verts


def bilan_compositions(chemin: Path, bool_ok: bool = False, classes_max: int | None = None) -> dict:
    """(a) part des références d'au plus 3 opérations (corps `return E`) dont une composition des k premières est juste au juge strict,
    à 1 / 5 / 20 ; (b) programmes `return <composition>` seuls : premier vert et sa justesse aux rangs ≤ 1 / 5 / 20."""
    lignes = [json.loads(l) for l in open(chemin, encoding="utf-8")]
    for r in lignes:
        r["verts_filtres"] = _filtrer(r, classes_max, bool_ok)[1]
    garde = [r for r in lignes if bool_ok or not r.get("sortie_booleenne")]
    petites = [r for r in lignes if r.get("operations_reference") is not None and r["operations_reference"] <= 3]
    out = {"tâches": len(lignes), "références return E": sum(1 for r in lignes if r.get("operations_reference") is not None),
           "références ≤ 3 opérations": len(petites)}
    for n in (1, 5, 20):
        out[f"références ≤ 3 retrouvées (juste strict) à {n}"] = sum(
            1 for r in petites if any(v.get("juste_strict") and v["rang"] <= n for v in r["verts"]))
        out[f"références ≤ 3, un vert à {n}"] = sum(1 for r in petites if any(v["rang"] <= n for v in r["verts"]))
    for n in (1, 5, 20):
        prem = [next((v for v in r["verts_filtres"] if v["rang"] <= n), None) for r in garde]
        out[f"premier vert à {n}"] = sum(1 for v in prem if v)
        out[f"premier vert juste strict à {n}"] = sum(1 for v in prem if v and v.get("juste_strict"))
        out[f"premier vert juste ancien à {n}"] = sum(1 for v in prem if v and v.get("juste_ancien"))
    out["sorties booléennes exclues"] = len(lignes) - len(garde)
    out["classes_max"] = classes_max
    out["secondes par tâche (médiane)"] = sorted(r["secondes"] for r in lignes)[len(lignes) // 2] if lignes else 0
    return out


def combiner(chemin_comp: Path, chemin_recherche: Path, k: int = 5, bool_ok: bool = False,
             classes_max: int | None = CLASSES_MAX) -> dict:
    """La recherche d'I2 précédée des k premières compositions, essayées d'abord comme programmes `return …` et comptées dans le budget
    (le même branchement que les propositions d'I1 dans `recherche_valeurs`). Recomposé sans relancer la recherche : si l'une des k
    compositions est verte, le premier vert est la première d'entre elles (rang = son rang) ; sinon c'est le premier vert de la recherche,
    au rang r + (nombre de compositions essayées). Borne prudente : la recherche relancée sauterait les programmes déjà essayés
    (doublons), son vert viendrait donc au plus à ce rang ; la borne de 90 s n'est pas recomptée."""
    from code_sachable.recherche_valeurs import BUDGETS
    comp = {r["id"]: r for r in (json.loads(l) for l in open(chemin_comp, encoding="utf-8"))}
    rech = [json.loads(l) for l in open(chemin_recherche, encoding="utf-8")]
    lignes = {}
    for r in rech:
        c = comp.get(r["id"])
        n = 0
        v = None
        if c is not None:
            ng, vg = _filtrer(c, classes_max, bool_ok)
            n = min(k, ng)
            v = next((x for x in vg if x["rang"] <= k), None)
        if v is not None:
            lignes[r["id"]] = {"resolu": True, "essayes": v["rang"], "juste_strict": bool(v.get("juste_strict")),
                               "juste_ancien": v["juste_ancien"], "par": "composition", "programme": v["programme"]}
        elif r.get("resolu"):
            lignes[r["id"]] = {"resolu": True, "essayes": r["essayes"] + n, "juste_strict": bool(r.get("juste_strict")),
                               "juste_ancien": bool(r.get("juste_ancien")), "par": "recherche", "programme": r.get("programme")}
        else:
            lignes[r["id"]] = {"resolu": False, "essayes": r["essayes"] + n}
    verts = [x for x in lignes.values() if x["resolu"]]
    out = {"tâches": len(lignes), "k": k, "bool_ok": bool_ok, "classes_max": classes_max,
           "verts par budget": {b: sum(1 for x in verts if x["essayes"] <= b) for b in BUDGETS},
           "justes strict par budget": {b: sum(1 for x in verts if x["juste_strict"] and x["essayes"] <= b) for b in BUDGETS},
           "justes ancien par budget": {b: sum(1 for x in verts if x["juste_ancien"] and x["essayes"] <= b) for b in BUDGETS},
           "verts par les compositions": sum(1 for x in verts if x["par"] == "composition"),
           "justes strict par les compositions": sum(1 for x in verts if x["par"] == "composition" and x["juste_strict"])}

    def juste(x, b):
        return bool(x.get("resolu") and x.get("juste_strict") and x["essayes"] <= b)

    base = {x["id"]: x for x in rech}
    for b in (1000, 10000):
        out[f"gagnées à {b}"] = sorted(i for i, x in lignes.items() if juste(x, b) and not juste(base[i], b))
        out[f"perdues à {b}"] = sorted(i for i, x in lignes.items() if juste(base[i], b) and not juste(x, b))
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    m = sous.add_parser("mesurer")
    m.add_argument("--jeu", default="mbpp-full")
    m.add_argument("--cote", default="validation")
    m.add_argument("--k", type=int, default=20)
    m.add_argument("--ouvriers", type=int, default=2)
    m.add_argument("--temps", type=float, default=TEMPS)
    m.add_argument("--limite", type=int, default=None)
    rg = sous.add_parser("ranger")
    rg.add_argument("chemins", nargs="+")
    rg.add_argument("--cote", default="train")
    b = sous.add_parser("bilan")
    b.add_argument("chemin")
    b.add_argument("--bool-ok", action="store_true")
    b.add_argument("--classes-max", type=int, default=None)
    c = sous.add_parser("combiner")
    c.add_argument("compositions")
    c.add_argument("recherche")
    c.add_argument("--k", type=int, default=5)
    c.add_argument("--bool-ok", action="store_true")
    c.add_argument("--classes-max", type=int, default=CLASSES_MAX, help="-1 : aucun retrait")
    a = p.parse_args()
    if a.commande == "mesurer":
        s = mesurer(a.jeu, a.cote, a.k, a.ouvriers, a.temps, a.limite)
        print(s)
        print(json.dumps(bilan_compositions(s), ensure_ascii=False, indent=1))
        print(json.dumps(bilan_compositions(s, classes_max=CLASSES_MAX), ensure_ascii=False, indent=1))
    elif a.commande == "ranger":
        print(json.dumps(ranger_compositions([Path(x) for x in a.chemins], cote=a.cote), ensure_ascii=False, indent=1))
    elif a.commande == "bilan":
        print(json.dumps(bilan_compositions(Path(a.chemin), a.bool_ok, a.classes_max), ensure_ascii=False, indent=1))
    else:
        cm = None if a.classes_max is not None and a.classes_max < 0 else a.classes_max
        print(json.dumps(combiner(Path(a.compositions), Path(a.recherche), a.k, a.bool_ok, cm), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
