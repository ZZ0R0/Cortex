"""I1 : le code envoyé au bac par le calque des effets (`effets.py`) — écrire une valeur en source relisible, appeler une opération,
comparer, enregistrer les appels d'une référence instrumentée.

À quoi ça sert : le bac (`bac.py`, opération `appels`) exécute un programme puis évalue des expressions et ne rend une valeur que si son
`repr` est un littéral de moins de 2 000 caractères. Ce module est ce programme : il est envoyé en TEXTE au fils du bac (jamais exécuté
dans le processus de Cortex), et chaque expression évaluée rend un petit tuple de chaînes et d'entiers.

Exemple : programme `AIDE + "__X = [[3, 1, 2]]"`, expression `__app(sorted, (0,), '', -1)` → `('ok', 'list', '[1, 2, 3]', 0)` ; avec
`__B = ['[1, 2, 3]']`, `__app(sorted, (0,), '', 0)` → `('ok', 'list', None, 2)` (2 = égal et même type).

Ce qu'il fait :
- `__src(v)` écrit une valeur en source Python que `effets.relire` relit sans exécuter : littéraux, `set()`, `frozenset({…})`,
  `collections.Counter({…})`, `collections.deque([…])`, `range(a, b, c)`, `float('nan')` ; un itérateur est écrit par ses 200 premiers
  éléments `iter([…])` ; ce qui ne s'écrit pas (un `re.Match`, un objet d'une classe de l'utilisateur) rend None ;
- `__app(f, positions, mots_cles, couple)` copie les entrées `__X[i]`, appelle `f`, prend l'effet (la valeur rendue, ou le receveur
  modifié quand une méthode rend None et change son receveur : `list.sort`, `list.append`, `heapq.heapify`) ; avec `couple ≥ 0`, compare
  à la sortie attendue `__B[couple]` et rend 2 (égal, même type), 1 (égal après mise en liste d'un itérateur, ou liste ≈ tuple, ou
  flottants à 10⁻⁶ près), 0 (différent) ;
- `__appel(i, f, *a, **k)` remplace chaque appel d'une référence instrumentée : enregistre (site, nom de l'opération, entrées, mots-clés,
  sortie, receveur après) au plus 3 fois par site, puis rend la même valeur (un itérateur est rendu par `chain(premiers, reste)` : la
  référence le consomme comme avant) ;
- `__lancer(tests)` exécute les assertions et met les enregistrements en JSON dans `__J`, lu par morceaux de 1 500 caractères (`__m(k)`).
"""

AIDE = r'''
import math, re, collections, itertools, heapq, bisect, string, functools, operator, statistics, copy, json, types as __types

__MODULES = {"builtins", "math", "re", "collections", "itertools", "heapq", "bisect", "string", "functools", "operator", "statistics"}
__TYPES = {"str", "list", "dict", "set", "tuple", "frozenset", "Counter", "deque", "defaultdict", "OrderedDict", "int", "float"}
__RISQUE = {"math.factorial", "math.comb", "math.perm", "builtins.pow", "operator.pow", "operator.mul", "operator.lshift",
            "operator.imul", "operator.ipow", "str.zfill", "str.center", "str.ljust", "str.rjust", "str.expandtabs",
            "builtins.bytes", "builtins.bytearray", "itertools.repeat", "math.prod",
            "itertools.product", "itertools.permutations", "itertools.combinations", "itertools.combinations_with_replacement",
            "list.__mul__", "str.__mul__", "math.lcm"}
__ENUMERE = {"itertools.permutations", "itertools.combinations", "itertools.combinations_with_replacement", "itertools.product",
             "itertools.repeat", "itertools.cycle", "itertools.count", "operator.mul", "operator.imul", "builtins.pow",
             "operator.pow", "operator.ipow", "math.prod"}
__MUTANTES = {"list.sort", "list.append", "list.extend", "list.insert", "list.remove", "list.reverse", "list.clear",
              "dict.update", "dict.clear", "set.add", "set.discard", "set.remove", "set.update", "set.clear",
              "set.difference_update", "set.intersection_update", "set.symmetric_difference_update", "heapq.heapify",
              "heapq.heappush", "Counter.update", "Counter.subtract", "deque.append", "deque.appendleft", "deque.extend",
              "deque.rotate", "deque.reverse", "deque.clear", "deque.extendleft"}
__ITER_MAX = 200
__SRC_MAX = 1200


def __nom(f):
    """Le nom d'une opération : 'builtins.sorted', 'str.split', 'math.sqrt', 'collections.Counter', 'Counter.most_common' ; None pour
    une fonction de l'utilisateur."""
    try:
        if isinstance(f, type):
            m = (f.__module__ or "").lstrip("_")
            return (m if m in __MODULES else f.__module__) + "." + f.__qualname__
        s = getattr(f, "__self__", None)
        if s is not None and not isinstance(s, __types.ModuleType):
            if isinstance(s, type):
                return s.__name__ + "." + f.__name__
            return type(s).__name__ + "." + f.__name__
        o = getattr(f, "__objclass__", None)
        if o is not None:
            return o.__name__ + "." + f.__name__
        m = getattr(f, "__module__", None) or ""
        if m == "__bac__" or f.__name__ == "<lambda>":
            return None
        q = getattr(f, "__qualname__", f.__name__)
        if "." in q and "<" not in q:
            return q
        m2 = m.lstrip("_")
        return (m2 if m2 in __MODULES else m) + "." + f.__name__
    except Exception:
        return None


def __src(v, d=0):
    if d > 6:
        return None
    t = type(v)
    try:
        if v is None or t in (bool, str, bytes):
            r = repr(v)
        elif t is int:
            r = repr(v) if abs(v) < 10 ** 300 else None
        elif t is float:
            r = "float('nan')" if v != v else ("float('inf')" if v == float("inf") else ("-float('inf')" if v == -float("inf") else repr(v)))
        elif t is complex:
            r = "complex(%r, %r)" % (v.real, v.imag)
        elif t in (list, tuple):
            p = [__src(x, d + 1) for x in v]
            if any(x is None for x in p):
                return None
            r = ("[" + ", ".join(p) + "]") if t is list else ("(" + ", ".join(p) + ("," if len(p) == 1 else "") + ")")
        elif t in (set, frozenset):
            p = [__src(x, d + 1) for x in v]
            if any(x is None for x in p):
                return None
            p.sort()
            corps = "{" + ", ".join(p) + "}"
            r = ("set()" if not p else corps) if t is set else ("frozenset()" if not p else "frozenset(" + corps + ")")
        elif isinstance(v, dict):
            p = []
            for k, x in v.items():
                a, b = __src(k, d + 1), __src(x, d + 1)
                if a is None or b is None:
                    return None
                p.append(a + ": " + b)
            corps = "{" + ", ".join(p) + "}"
            if t is dict or t is collections.defaultdict:
                r = corps
            elif t is collections.Counter:
                r = "collections.Counter(" + corps + ")"
            elif t is collections.OrderedDict:
                r = "collections.OrderedDict(" + corps + ")"
            else:
                return None
        elif t is collections.deque:
            p = [__src(x, d + 1) for x in v]
            if any(x is None for x in p):
                return None
            r = "collections.deque([" + ", ".join(p) + "])"
        elif t is range:
            if len(v) > 2000:
                return None
            r = "range(%d, %d, %d)" % (v.start, v.stop, v.step)
        else:
            return None
    except Exception:
        return None
    if r is not None and len(r) > __SRC_MAX:
        return None
    return r


def __est_iterateur(v):
    return hasattr(v, "__next__") and hasattr(v, "__iter__") and not isinstance(v, (str, bytes))


def __materialiser(v):
    """(type, valeur à comparer, source) d'un effet ; un itérateur est lu jusqu'à 200 éléments."""
    t = type(v).__name__
    if __est_iterateur(v):
        l = list(itertools.islice(v, __ITER_MAX))
        s = __src(l)
        return t, l, (None if s is None else "iter(" + s + ")")
    return t, v, __src(v)


def __proche(a, b):
    if type(a) in (int, float) and type(b) in (int, float) and not isinstance(a, bool) and not isinstance(b, bool):
        if a == b:
            return True
        if isinstance(a, float) or isinstance(b, float):
            try:
                return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)
            except Exception:
                return False
        return False
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(__proche(x, y) for x, y in zip(a, b))
    try:
        return a == b
    except Exception:
        return False


class __Attendu(list):
    """Une sortie attendue qui était un itérateur : ses éléments ; un candidat itérateur aux mêmes éléments vaut 2, une liste 1."""


def __comparer(v, b, iterateur=False):
    """2 : égal et même type ; 1 : égal à peu près (itérateur mis en liste, liste ≈ tuple, flottants à 10⁻⁶) ; 0 sinon."""
    if type(b) is __Attendu:
        if isinstance(v, (list, tuple)) and __proche(list(v), list(b)):
            return 2 if iterateur else 1
        return 0
    try:
        if type(v) is type(b) and v == b:
            return 2
    except Exception:
        pass
    a = list(v) if isinstance(v, (list, tuple)) else v
    c = list(b) if isinstance(b, (list, tuple)) else b
    return 1 if __proche(a, c) else 0


def __copie(v):
    try:
        return copy.deepcopy(v)
    except Exception:
        return v


__X = []
__B = []
__KW = {}


def __app(f, positions, kw, couple):
    """Appelle f sur des copies des entrées ; rend ('ok', type, source, mutante) ou, avec couple ≥ 0, ('ok', type, None, égalité)."""
    nom = __nom(f)
    args = [__X[i] if isinstance(i, int) else i[1] for i in positions]
    args = [a if callable(a) and not isinstance(a, type) and not hasattr(a, "__len__") else __copie(a) for a in args]
    k = __KW.get(kw, {})
    if nom in __ENUMERE:
        for a in list(args) + list(k.values()):
            if hasattr(a, "__len__") and not isinstance(a, (dict,)) and len(a) > 6:
                return ("refusé", "", None, 0)
    if nom in __RISQUE:
        for a in list(args) + list(k.values()):
            if type(a) is int and abs(a) > 10000:
                return ("refusé", "", None, 0)
            if isinstance(a, (str, list, tuple)) and len(a) > 200 and nom in ("operator.mul", "itertools.product"):
                return ("refusé", "", None, 0)
    avant = __src(args[0]) if args else None
    r = f(*args, **k)
    mutante = 0
    if r is None and args and avant is not None:
        apres = __src(args[0])
        if apres != avant or nom in __MUTANTES:
            r, mutante = args[0], 1
    iterateur = __est_iterateur(r)
    if couple >= 0:
        if iterateur:
            valeur = list(itertools.islice(r, __ITER_MAX))
        else:
            valeur = r
        return ("ok", type(r).__name__, None, __comparer(valeur, __B[couple], iterateur) + 10 * mutante)
    t, valeur, s = __materialiser(r)
    return ("ok", t, s, mutante)


__REC = []
__PAR_SITE = {}
__ENREGISTRE_MAX = 400


def __decrire_arg(a):
    if type(a) is type(iter([])):
        try:
            l = copy.copy(a)
            s = __src(list(l))
            return ["v", "list_iterator", None if s is None else "iter(" + s + ")"]
        except Exception:
            return ["v", "list_iterator", None]
    if callable(a) and not isinstance(a, (type,)) and __src(a) is None:
        n = __nom(a)
        return ["f", n if n is not None else "lambda"]
    if isinstance(a, type):
        return ["f", __nom(a)]
    s = __src(a)
    return ["v", type(a).__name__, s]


def __fige(x):
    """Un argument itérateur (générateur, `map`…) lu en entier (au plus 2 000 éléments) et rendu par `iter(liste)` : la fonction
    appelée le consomme comme avant, et l'entrée s'écrit `iter([…])`. Plus long : rendu tel quel (enchaîné), non écrivible."""
    if not __est_iterateur(x):
        return x, True
    l = list(itertools.islice(x, 2001))
    if len(l) > 2000:
        return itertools.chain(l, x), False
    return iter(l), True


def __appel(i, f, *a, **k):
    nom = __nom(f)
    if nom is None or __PAR_SITE.get(i, 0) >= 3 or len(__REC) >= __ENREGISTRE_MAX:
        return f(*a, **k)
    figes = [__fige(x) for x in a]
    a = tuple(x for x, _ in figes)
    rec = None
    s = getattr(f, "__self__", None)
    if s is not None and not isinstance(s, (__types.ModuleType, type)):
        if type(s).__module__ == "__bac__":
            return f(*a, **k)
        rec = s
    premier = rec if rec is not None else (a[0] if a else None)
    try:
        entrees = ([__decrire_arg(rec)] if rec is not None else []) + [__decrire_arg(x) for x in a]
        mots = {n: __decrire_arg(x) for n, x in k.items()}
        avant = __src(premier) if premier is not None else None
    except Exception:
        return f(*a, **k)
    r = f(*a, **k)
    try:
        t = type(r).__name__
        if __est_iterateur(r):
            premiers = list(itertools.islice(r, __ITER_MAX))
            s_r = __src(premiers)
            s_r = None if s_r is None else "iter(" + s_r + ")"
            r = itertools.chain(premiers, r)
        else:
            s_r = __src(r)
        apres = __src(premier) if (premier is not None and r is None) else None
        mutee = apres is not None and (apres != avant or nom in __MUTANTES)
        __REC.append([i, nom, entrees, mots, t, s_r, apres if mutee else None, rec is not None])
        __PAR_SITE[i] = __PAR_SITE.get(i, 0) + 1
    except Exception:
        pass
    return r


__J = ""


def __lancer(tests):
    global __J
    etats = []
    for t in tests:
        __PAR_SITE.clear()      # au plus 3 enregistrements par site ET par test : des couples venus de chaque test
        try:
            exec(compile(t, "<test>", "exec"), globals())
            etats.append("vert")
        except Exception as e:
            etats.append(type(e).__name__)
    __J = json.dumps({"tests": etats, "rec": __REC}, ensure_ascii=True)
    while len(__J) > 170000 and __REC:
        del __REC[len(__REC) // 2:]
        __J = json.dumps({"tests": etats, "rec": __REC, "tronque": True}, ensure_ascii=True)
    return len(__J)


def __m(k):
    return __J[k * 1500:(k + 1) * 1500]


_i1_appel = __appel     # le nom employé dans le code instrumenté : sans « __ » devant, il n'est pas transformé dans un corps de classe
_i1_lancer = __lancer
_i1_m = __m
'''
