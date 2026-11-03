"""I2 de PLAN-RAISONNEMENT : la recherche dirigée par les valeurs — exécuter le programme partiel à chaque pas, ranger par l'écart au but.

À quoi ça sert : le solveur de l'énoncé (`enonce.solveur_enonce`, la recherche meilleur d'abord de C3 dans les listes du tuteur de
l'énoncé ; 45 justes au juge strict sur MBPP test à 10 000 programmes) range les programmes par ce qui vient d'habitude à chaque place,
jamais par ce que le programme CALCULE. Ce module fait voir les valeurs à la recherche : chaque fois qu'une instruction du corps est
complète, le début du programme est exécuté dans le bac sur les entrées des assertions visibles, et ce qu'il calcule (la valeur de
chaque variable) est comparé à la sortie attendue.

Le cas réel qui fixe les idées (MBPP 12, `def sort_matrix(M):`, assertion visible `sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]]) ==
[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`). Le **but** = les couples (entrée, sortie attendue) lus dans les assertions. Après l'instruction
`v1 = sorted(M)`, le début `def f(M): v1 = sorted(M)` est exécuté sur les trois entrées : `v1` vaut `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`
sur la première (égale à la sortie attendue), `[[-2, 4, -5], [1, -1, 1], [1, 2, 3]]` sur la deuxième (même contenu que l'attendu, dans
le même ordre ici)… La **proximité** d'une valeur à la sortie attendue est un nombre entre 0 et 1 : 1 si elles sont égales ; sinon une
somme de propriétés partagées (même sorte de valeur — liste, chaîne, nombre… —, même longueur, même contenu dans un autre ordre, éléments
communs, écart numérique). La **valeur de branche** V d'un programme partiel = la meilleure proximité moyenne d'une de ses variables.

Ce que la recherche en fait (chaque mécanisme est une option, pour mesurer ce qu'il apporte seul) :
1. **ranger** : la priorité d'un programme partiel dans la file devient log-score des tuteurs + λ · V (λ réglé sur MBPP validation) ; au
   trou « valeur rendue » (`return ⟨nom⟩` au niveau du corps), chaque nom est noté aussi par la proximité de SA valeur (déjà connue :
   le début du programme a été exécuté) : log-score + λ_o · proximité ;
2. **couper** (`coupe_exec`) : un début de programme (au niveau du corps, aucun bloc ouvert) qui lève une exception ou dépasse le délai
   sur une entrée visible est coupé — tout programme qui le prolonge exécute d'abord ces instructions et échoue au même endroit ; un
   `return` déjà exécuté qui rend une valeur différente de l'attendue est coupé de même ;
3. **couper par la sorte** (`coupe_sorte`) : au `return` du corps, une forme dont la sorte de valeur ne peut pas être égale à la sortie
   attendue est retirée (une comparaison rend un booléen, l'attendu est une liste ; `len(…)` rend un nombre ; `map(…)` ne vaut jamais
   une liste écrite) ;
4. **dédoublonner par les valeurs** (`equivalence`) : deux débuts de programme dont toutes les variables ont les mêmes valeurs, sur les
   entrées visibles ET sur 4 entrées tirées (sans sortie : les entrées seulement, pour ne pas confondre `sorted(M, key=sum)` et
   `sorted(M, key=sorted)`, égaux sur les trois entrées visibles de MBPP 12), font la même chose pour toute suite : on garde le premier ;
   une instruction qui ne change aucune valeur est coupée ;
5. **code mort** (`code_mort`) : après un `return`, `break` ou `continue` d'un bloc, seule la fin du bloc est permise (le solveur de C3
   proposait d'autres instructions, inaccessibles, qui faisaient des programmes distincts au texte mais identiques à l'exécution).

Le **budget** compte, comme pour le solveur de C3, les programmes complets distincts exécutés avec les assertions visibles ; les
exécutions des débuts de programme sont comptées à part (`executions_partielles`) et leur temps est dans `secondes`.

Les exécutions passent par `Bac.appels` (processus fils sous `unshare -rn`, sans réseau, borné en temps et en mémoire) : un lot de débuts
de programme devient UN programme (une fonction `__p<k>` par début, plus l'aide `AIDE` qui calcule dans le fils la sorte, la proximité
et une empreinte de chaque variable), et chaque couple (début, entrée) un appel `__eval(lambda: __p<k>(<entrée>), <k-ième attendu>)`.

Commandes (depuis `poc/`) :
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.recherche_valeurs lancer --cote validation --budget 1000 --lam 4
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.recherche_valeurs lancer --cote test --budget 10000 --ouvriers 2
"""

from __future__ import annotations

import argparse
import ast
import heapq
import json
import math
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, fields, replace
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.listes import FIN  # noqa: E402
from code_sachable.solveur import LOT, POPS_MAX, Etat, analyser_gabarit  # noqa: E402

MESURES = RACINE_POC / "data" / "raisonnement" / "i2-recherche-valeurs"
BUDGETS = (10, 100, 1000, 10_000)
ENTREES_SUP = 4            # entrées tirées (sans sortie) ajoutées aux visibles pour l'empreinte des valeurs
ATTENTE = 32               # débuts de programme exécutés ensemble (un appel au bac)
DELAI_PARTIEL = 0.2        # secondes par appel d'un début de programme

MARQUE_RETOUR = "⟨retour⟩"        # trou : la valeur entière rendue par un `return` du corps (niveau 0)
MARQUE_FONCTION = "⟨fonction⟩"    # trou : le nom appelé quand l'appel EST la valeur rendue (`return ⟨f⟩(…)`)
MARQUE_METHODE = "⟨méthode⟩"      # trou : la méthode appelée quand l'appel est la valeur rendue (`return x.⟨m⟩(…)`)


# ═══════════════════════════════ 1. le but : les couples (entrée, sortie attendue) des assertions visibles ═══════════════════════════════

def _est_appel_entree(n, entree: str) -> bool:
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in (entree, "candidate") and not n.keywords \
        and not any(isinstance(a, ast.Starred) for a in n.args)


def _litteral(n):
    try:
        return True, ast.literal_eval(n)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return False, None


def lire_but(tache: dict) -> dict:
    """Le but d'une tâche, lu dans ses assertions visibles (`tache["tests"]`, protocole A) : {"entrees": [texte des arguments],
    "attendus": [texte de la sortie attendue | None], "classe": sorte commune des attendus | None}.

    Exemple (MBPP 12) : entrées `([[1, 2, 3], [2, 4, 5], [1, 1, 1]],)`…, attendus `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`…, classe « list ».
    Une assertion `assert f(x) == y` (ou `y == f(x)`, `f(x) is y`, `math.isclose(f(x), y)`) donne une entrée et son attendu ; un appel
    de la fonction écrit autrement (`assert set(f(x)) == …`, `assert f(x)`) donne une entrée sans attendu (il sert à couper sur une
    exception, pas à mesurer l'écart)."""
    entree = tache["entree"]
    entrees, attendus, vus = [], [], set()
    for texte in tache.get("tests") or []:
        try:
            arbre = ast.parse(texte)
        except SyntaxError:
            continue
        for st in ast.walk(arbre):
            if not isinstance(st, ast.Assert):
                continue
            attendu = None
            appel = None
            t = st.test
            if isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], (ast.Eq, ast.Is)):
                g, d = t.left, t.comparators[0]
                for a, b in ((g, d), (d, g)):
                    if _est_appel_entree(a, entree):
                        ok, v = _litteral(b)
                        if ok:
                            appel, attendu = a, repr(v)
                        break
            elif isinstance(t, ast.Call) and isinstance(t.func, ast.Attribute) and t.func.attr == "isclose" and len(t.args) >= 2 \
                    and _est_appel_entree(t.args[0], entree):
                ok, v = _litteral(t.args[1])
                if ok:
                    appel, attendu = t.args[0], repr(v)
            if appel is None:
                for n in ast.walk(t):
                    if _est_appel_entree(n, entree):
                        appel = n
                        break
            if appel is None:
                continue
            args = "(" + ", ".join(ast.unparse(a) for a in appel.args) + ("," if len(appel.args) == 1 else "") + ")"
            if args in vus:
                continue
            vus.add(args)
            entrees.append(args)
            attendus.append(attendu)
    classes = set()
    for a in attendus:
        if a is None:
            classes.add(None)
        else:
            classes.add(classe_de(ast.literal_eval(a)))
    classe = classes.pop() if len(classes) == 1 else None
    return {"entrees": entrees, "attendus": attendus, "classe": classe}


def entrees_tirees(tache: dict, n: int = ENTREES_SUP) -> list[str]:
    """n entrées tirées par le générateur du juge strict (`juge_strict.entrees_generees`) à partir des SEULES assertions visibles, avec une
    autre graine (l'identifiant de la tâche suivi de « #i2 ») : aucune sortie n'est lue, aucune entrée des assertions cachées."""
    from code_sachable.juge_strict import entrees_generees
    copie = dict(tache, id=str(tache["id"]) + "#i2", tests_caches=[], exemples_docstring=[])
    try:
        appels = entrees_generees(copie, visees=4 * n)
    except Exception:  # noqa: BLE001 — un générateur qui échoue sur une tâche : pas d'entrée tirée
        return []
    entree = tache["entree"]
    sortie = []
    for texte, niveau in appels:
        if niveau in ("proche", "large") and texte.startswith(entree + "("):
            sortie.append("(" + texte[len(entree) + 1:-1] + ("," if not texte.endswith(",)") else "") + ")")
        if len(sortie) >= n:
            break
    return sortie


# ═══════════════════════════════ 2. les sortes de valeur et la proximité ═══════════════════════════════

def classe_de(v) -> str:
    """La sorte d'une valeur, pour l'égalité de Python : « num » (booléen, entier, flottant, complexe : `1 == True`), « str », « list »,
    « tuple », « set » (ensemble et ensemble figé), « dict », « none », « bytes », « jamais » (itérateur, générateur, `map`, `range` : jamais
    égal à une valeur écrite), « autre »."""
    if isinstance(v, (bool, int, float, complex)):
        return "num"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    if isinstance(v, tuple):
        return "tuple"
    if isinstance(v, (set, frozenset)):
        return "set"
    if isinstance(v, dict):
        return "dict"
    if v is None:
        return "none"
    if isinstance(v, (bytes, bytearray)):
        return "bytes"
    if hasattr(v, "__next__") or isinstance(v, range):
        return "jamais"
    return "autre"


def compatibles(classe: str | None, attendue: str | None) -> bool:
    """Une valeur de sorte `classe` peut-elle être égale à une valeur de sorte `attendue` ? Inconnu (None, « autre ») : oui."""
    if classe is None or attendue is None or classe == "autre" or attendue == "autre":
        return True
    return classe == attendue


# L'aide exécutée dans le fils : la sorte, la proximité à l'attendu et une empreinte de chaque variable (ou de la valeur rendue).
# `__eval(appel, attendu)` rend, écrit en JSON, ["env", [[nom, sorte, proximité, empreinte], …]] quand le début du programme va jusqu'au
# bout, ["ret", sorte, proximité, empreinte, égal] quand il rend une valeur avant ; l'exception passe (le bac l'écrit « exception »).
AIDE = r'''
import hashlib as __hl
import json as __js

class __Cap:
    def __init__(self, l):
        self.l = l

def __norm(v, p=0):
    if p > 20:
        return v
    if isinstance(v, dict) and type(v) is not dict:
        return {k: __norm(x, p + 1) for k, x in v.items()}
    if type(v) is list:
        return [__norm(x, p + 1) for x in v]
    if type(v) is tuple:
        return tuple(__norm(x, p + 1) for x in v)
    if type(v) is dict:
        return {k: __norm(x, p + 1) for k, x in v.items()}
    return v

def __classe(v):
    if isinstance(v, (bool, int, float, complex)): return "num"
    if isinstance(v, str): return "str"
    if isinstance(v, list): return "list"
    if isinstance(v, tuple): return "tuple"
    if isinstance(v, (set, frozenset)): return "set"
    if isinstance(v, dict): return "dict"
    if v is None: return "none"
    if isinstance(v, (bytes, bytearray)): return "bytes"
    if hasattr(v, "__next__") or isinstance(v, range): return "jamais"
    return "autre"

def __egal(a, b):
    try:
        if isinstance(a, (float, complex)) or isinstance(b, (float, complex)):
            if isinstance(a, (int, float, complex)) and isinstance(b, (int, float, complex)) and not isinstance(a, bool) and not isinstance(b, bool):
                return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and type(a) is type(b):
            return len(a) == len(b) and all(__egal(x, y) for x, y in zip(a, b))
        return bool(a == b)
    except BaseException:
        return False

def __cle(x):
    try:
        return repr(x)[:200]
    except BaseException:
        return "?"

def __proche(v, y):
    """0 à 1 : 1 si égal ; sinon sorte commune 0,2 + propriétés partagées."""
    if __egal(v, y):
        return 1.0
    cv, cy = __classe(v), __classe(y)
    if cv != cy:
        if cy in ("list", "tuple", "set", "str") and cv not in ("jamais", "autre"):
            try:
                if v in y:
                    return 0.1
            except BaseException:
                pass
        return 0.0
    s = 0.2
    try:
        if cv == "num":
            if isinstance(v, complex) or isinstance(y, complex):
                return s
            return s + 0.6 / (1.0 + abs(float(v) - float(y)) / (abs(float(y)) + 1.0))
        if cv in ("list", "tuple", "str", "set", "dict"):
            lv, ly = len(v), len(y)
            if lv == ly:
                s += 0.15
            else:
                s += 0.1 / (1.0 + abs(lv - ly))
            if cv in ("set", "dict"):
                a, b = set(map(__cle, v)), set(map(__cle, y))
                return s + 0.5 * len(a & b) / max(1, len(a | b))
            a, b = {}, {}
            for x in v:
                k = __cle(x); a[k] = a.get(k, 0) + 1
            for x in y:
                k = __cle(x); b[k] = b.get(k, 0) + 1
            if a == b:
                return s + 0.5
            com = sum(min(n, b.get(k, 0)) for k, n in a.items())
            return s + 0.35 * com / max(1, lv, ly)
    except BaseException:
        return s
    return s

def __emp(v):
    try:
        t = repr(__norm(v))
    except BaseException:
        t = type(v).__name__
    if len(t) > 20000:
        t = type(v).__name__ + str(len(t))
    return __hl.blake2b((type(v).__name__ + ":" + t).encode("utf-8", "replace"), digest_size=6).hexdigest()

__SANS = ("__",)

def __eval(appel, attendu=None, a_attendu=False):
    r = appel()
    if isinstance(r, __Cap):
        sortie = []
        for nom, v in sorted(r.l.items()):
            if nom.startswith("__") or callable(v) and not isinstance(v, type) and __classe(v) == "autre":
                continue
            if type(v).__name__ == "module":
                continue
            v = __norm(v)
            sortie.append((nom, __classe(v), round(__proche(v, attendu), 4) if a_attendu else -1.0, __emp(v)))
        return __js.dumps(["env", sortie], ensure_ascii=True, separators=(",", ":"))
    r = __norm(r)
    return __js.dumps(["ret", __classe(r), round(__proche(r, attendu), 4) if a_attendu else -1.0, __emp(r),
                       bool(a_attendu and __egal(r, attendu))], ensure_ascii=True, separators=(",", ":"))
'''


def proximite(v, y) -> float:
    """La même proximité que dans le fils (`AIDE`), calculée ici (tests, rangement des noms sans exécution)."""
    espace: dict = {}
    exec(AIDE, espace)  # noqa: S102 — notre propre code, pas celui d'une tâche
    return espace["__proche"](v, y)


# ═══════════════════════════════ 3. les sortes que rend une forme de `return` ═══════════════════════════════

CLASSE_DES_FONCTIONS = {
    "sorted": "list", "list": "list", "tuple": "tuple", "set": "set", "frozenset": "set", "dict": "dict",
    "str": "str", "chr": "str", "repr": "str", "format": "str", "bin": "str", "hex": "str", "oct": "str", "ascii": "str",
    "len": "num", "sum": "num", "abs": "num", "round": "num", "int": "num", "float": "num", "ord": "num", "pow": "num",
    "bool": "num", "any": "num", "all": "num", "isinstance": "num", "callable": "num", "hash": "num", "complex": "num",
    "divmod": "tuple", "map": "jamais", "filter": "jamais", "zip": "jamais", "reversed": "jamais", "enumerate": "jamais",
    "range": "jamais", "iter": "jamais", "print": "none",
}
CLASSE_DES_METHODES = {
    "split": "list", "rsplit": "list", "splitlines": "list",
    "join": "str", "upper": "str", "lower": "str", "strip": "str", "lstrip": "str", "rstrip": "str", "replace": "str", "title": "str",
    "capitalize": "str", "swapcase": "str", "casefold": "str", "center": "str", "ljust": "str", "rjust": "str", "zfill": "str",
    "count": "num", "find": "num", "rfind": "num", "index": "num", "startswith": "num", "endswith": "num", "isdigit": "num",
    "isalpha": "num", "isalnum": "num", "isupper": "num", "islower": "num", "isspace": "num", "istitle": "num", "isnumeric": "num",
    "isdecimal": "num", "append": "none", "extend": "none", "sort": "none", "reverse": "none", "insert": "none", "clear": "none",
    "remove": "none", "add": "none", "update": "none", "discard": "none", "values": "jamais",
}


def classe_du_gabarit(spec) -> str | None:
    """La sorte que rend une forme d'expression (racine du gabarit), si elle ne dépend pas des feuilles. `Compare(…)` → « num » (un
    booléen) ; `ListComp(…)` → « list » ; `GeneratorExp(…)` → « jamais » ; `Call(…)` → None (dépend du nom appelé)."""
    if not isinstance(spec, tuple):
        return None
    cls, _ctx, op, sorte, _enfants = spec
    if cls in ("Compare", "BoolOp"):
        return "num" if cls == "Compare" else None        # `a or b` rend a ou b, pas un booléen
    if cls == "UnaryOp":
        return "num"
    if cls in ("List", "ListComp"):
        return "list"
    if cls == "Tuple":
        return "tuple"
    if cls in ("Set", "SetComp"):
        return "set"
    if cls in ("Dict", "DictComp"):
        return "dict"
    if cls in ("GeneratorExp", "Lambda"):
        return "jamais"
    if cls == "JoinedStr":
        return "str"
    if cls == "Constant":
        return {"int": "num", "float": "num", "bool": "num", "complex": "num", "str": "str", "NoneType": "none",
                "bytes": "bytes"}.get(sorte or "")
    return None


def _attributs_dans(spec) -> int:
    if not isinstance(spec, tuple):
        return 0
    n = 1 if spec[0] == "Attribute" else 0
    return n + sum(_attributs_dans(e) for _, e in spec[4])


# ═══════════════════════════════ 4. le solveur ═══════════════════════════════

@dataclass
class EtatV(Etat):
    """L'état du solveur de C3 plus ce que l'exécution a appris : `bonus` = V (meilleure proximité moyenne d'une variable),
    `env` = {nom: (sorte, proximité moyenne)} au dernier début exécuté, `evalue` = nombre d'instructions de ce début."""
    bonus: float = 0.0
    env: dict | None = None
    evalue: int = -1


REGLAGES_DEFAUT = {"lam": 4.0, "lam_o": 4.0, "coupe_exec": True, "coupe_sorte": True, "equivalence": True, "code_mort": True,
                   "evaluer": True, "entrees_sup": ENTREES_SUP, "effets": 0, "lam_e": 0.0, "effets_filtre": True}

MODULES_DES_EFFETS = ("math", "functools", "operator", "re", "heapq", "itertools", "collections", "string", "statistics", "bisect",
                      "cmath", "copy")


def programme_d_effet(texte: str, parametres: list[str], litteraux: list) -> str | None:
    """Le corps qu'une proposition du calque des effets (I1, `effets.Proposition.texte`) devient pour la tâche : les entrées A, B…
    deviennent les paramètres, L0, L1… les littéraux, et les modules nommés sont importés. Exemple (MBPP 12) : `sorted(A, key=sum)` →
    `return sorted(M, key=sum)` ; `math.fsum(A)` → `import math` puis `return math.fsum(test_tup)`."""
    noms = [p.lstrip("*") for p in parametres]
    manque = []

    def entree(m):
        k = "ABCDEFGH".index(m.group(0))
        if k >= len(noms):
            manque.append(m.group(0))
            return m.group(0)
        return noms[k]

    def litteral(m):
        k = int(m.group(1))
        if k >= len(litteraux):
            manque.append(m.group(0))
            return m.group(0)
        return repr(litteraux[k])

    # les modules sont lus dans le texte d'I1 AVANT d'y mettre les paramètres (défaut signalé par I5) : MBPP 557, `def
    # toggle_string(string)`, `A.swapcase()` → `return string.swapcase()` sans `import string`, qui masquerait le paramètre ; un module
    # nommé comme un paramètre ne peut pas être importé sans le masquer : la proposition est écartée
    imports = sorted({m for m in re.findall(r"(?<![\w.])([a-z_]+)\.", texte) if m in MODULES_DES_EFFETS})
    if any(m in noms for m in imports):
        return None
    expr = re.sub(r"(?<![\w.'\"])[A-H](?![\w'\"])", entree, texte)
    expr = re.sub(r"(?<![\w.])L(\d+)\b", litteral, expr)
    if manque:
        return None
    corps = "".join(f"    import {m}\n" for m in imports) + f"    return {expr}\n"
    try:
        ast.parse("def f():\n" + corps)
    except SyntaxError:
        return None
    return corps


def solveur_valeurs(T, budget: int = 10_000, temps_max: float = 90.0, **reglages):
    """Le solveur de l'énoncé (`enonce.solveur_enonce`) avec les valeurs (voir le docstring du module). `reglages` : `lam` (λ, poids de
    V dans la priorité), `lam_o` (poids de la proximité d'un nom au trou de la valeur rendue), `coupe_exec`, `coupe_sorte`,
    `equivalence`, `code_mort`, `evaluer` (False : aucune exécution partielle — le témoin, qui doit refaire le solveur de l'énoncé),
    `entrees_sup`, `effets` (k > 0 : branche le calque des effets d'I1 — ses k premières propositions exactes sur les assertions visibles
    sont essayées d'abord, comme programmes `return <proposition>`), `lam_e` (poids ajouté, au trou du nom appelé ou de la méthode de la
    valeur rendue, aux opérations que le calque des effets propose)."""
    from code_sachable.enonce import solveur_enonce
    Base = type(solveur_enonce(T, "tuteurs", budget, temps_max))
    R = dict(REGLAGES_DEFAUT, **reglages)

    class SolveurValeurs(Base):
        reglages = R

        def depart(self, tache: dict):
            e = super().depart(tache)
            return EtatV(**{f.name: getattr(e, f.name) for f in fields(e)})

        # --- les marques des trous de la valeur rendue ---

        def appliquer(self, e, valeur, logp: float, rang_: int, n_options: int):
            t = e.pile[0]
            n = super().appliquer(e, valeur, logp, rang_, n_options)
            if n is None or not self.reglages["coupe_sorte"] and not self.reglages["lam_o"] and not self.reglages["lam_e"]:
                return n
            nouveaux = len(n.pile) - (len(e.pile) - 1)
            if nouveaux <= 0:
                return n
            pile = list(n.pile)
            if t.sorte == "instr" and t.profondeur == 0 and isinstance(valeur, str) and valeur.startswith("renvoi{valeur"):
                if pile[0].sorte == "expr" and pile[0].site == "Return.value":
                    pile[0] = replace(pile[0], ref2=MARQUE_RETOUR)
            elif t.sorte == "expr" and t.ref2 == MARQUE_RETOUR:
                spec = self._spec(valeur)
                if isinstance(spec, tuple):
                    if spec[0] == "Name" and pile[0].sorte == "nom":
                        pile[0] = replace(pile[0], ref2=MARQUE_RETOUR)
                    elif spec[0] == "Call":
                        f = dict(spec[4]).get("func")
                        if isinstance(f, tuple) and f[0] == "Name" and pile[0].sorte == "nom" and pile[0].site == "Call.func":
                            pile[0] = replace(pile[0], ref2=MARQUE_FONCTION)
                        elif isinstance(f, tuple) and f[0] == "Attribute":
                            k = _attributs_dans(f)
                            vus = 0
                            for j in range(nouveaux):
                                if pile[j].sorte == "attr":
                                    vus += 1
                                    if vus == k:
                                        pile[j] = replace(pile[j], ref2=MARQUE_METHODE)
                                        break
            n.pile = tuple(pile)
            return n

        def _spec(self, valeur: str):
            cle = ("spec", valeur)
            if cle not in self._parse:
                try:
                    self._parse[cle] = analyser_gabarit(valeur)
                except Exception:  # noqa: BLE001
                    self._parse[cle] = None
            return self._parse[cle]

        # --- les options, rangées et coupées par les valeurs ---

        def options_valeurs(self, e) -> list:
            opts = self.options(e)
            t = e.pile[0]
            R = self.reglages
            if t.sorte == "instr" and R["code_mort"] and isinstance(t.f1, str) \
                    and (t.f1.startswith("renvoi") or t.f1 in ("interrompre", "continuer")):
                # après `return` / `break` / `continue` dans un bloc : le reste du bloc est inaccessible
                garde = [o for o in opts if o[0] == FIN]
                if len(garde) != len(opts):
                    self.stats["coupés code mort"] += len(opts) - len(garde)
                return garde
            marque = t.ref2 if t.sorte in ("expr", "nom", "attr") else ""
            if marque not in (MARQUE_RETOUR, MARQUE_FONCTION, MARQUE_METHODE):
                return opts
            attendue = self.but["classe"] if R["coupe_sorte"] else None
            nouvelles = []
            change = False
            for o in opts:
                valeur, lp = o[0], o[1]
                classe = None
                bonus = 0.0
                if t.sorte == "expr":
                    classe = classe_du_gabarit(self._spec(valeur))
                elif t.sorte == "nom" and marque == MARQUE_FONCTION:
                    if e.portee.chercher(valeur) is None or getattr(e.portee.chercher(valeur), "sorte", "") == "global":
                        classe = CLASSE_DES_FONCTIONS.get(valeur)
                    if valeur in self.noms_effets:
                        bonus = R["lam_e"]
                elif t.sorte == "attr":
                    classe = CLASSE_DES_METHODES.get(valeur)
                    if valeur in self.noms_effets:
                        bonus = R["lam_e"]
                elif t.sorte == "nom" and marque == MARQUE_RETOUR and e.env is not None and valeur in e.env:
                    classe, prox = e.env[valeur]
                    if prox >= 0:
                        bonus = R["lam_o"] * prox
                if not compatibles(classe, attendue):
                    self.stats["coupés sorte"] += 1
                    change = True
                    continue
                if bonus:
                    change = True
                nouvelles.append((valeur, lp + bonus) + tuple(o[2:]))
            if not change:
                return opts
            if not nouvelles:
                return []
            nouvelles.sort(key=lambda o: -o[1])
            m = max(o[1] for o in nouvelles)
            z = math.log(sum(math.exp(o[1] - m) for o in nouvelles)) + m
            return [(o[0], o[1] - z) + tuple(o[2:]) for o in nouvelles]

        # --- l'exécution des débuts de programme ---

        def a_evaluer(self, n) -> bool:
            if not self.reglages["evaluer"] or not n.pile:
                return False
            t = n.pile[0]
            return t.sorte == "instr" and t.profondeur == 0 and n.instructions > n.evalue \
                and not (isinstance(t.f1, str) and t.f1.startswith("renvoi"))

        def evaluer(self, etats: list, bac) -> list:
            """Exécute les débuts de programme de `etats` sur les entrées (visibles + tirées) ; fixe `bonus`, `env`, `evalue` ; rend
            ceux qui ne sont pas coupés."""
            but = self.but
            entrees = but["entrees"] + self.sup
            n_vis = len(but["entrees"])
            defs, gardes = [], []
            for k, e in enumerate(etats):
                prog = self.rendre(e)
                corps = prog.split("\n", 1)[1] if "\n" in prog else ""
                src = f"def __p{k}({', '.join(self.tache['parametres'])}):\n{corps}    return __Cap(locals())\n"
                try:
                    compile(src, "<début>", "exec")
                except (SyntaxError, ValueError):
                    self.stats["coupés invalides"] += 1
                    continue
                defs.append(src)
                gardes.append((k, e))
            if not gardes:
                return []
            attendus = [f"__A{j} = {a}" for j, a in enumerate(but["attendus"]) if a is not None]
            programme = (self.tache.get("setup") or "") + "\n" + AIDE + "\n" + "\n".join(attendus) + "\n" + "\n".join(defs)
            appels = []
            for k, _ in gardes:
                for j, args in enumerate(entrees):
                    a = but["attendus"][j] if j < n_vis else None
                    att = f", __A{j}, True" if a is not None else ""
                    appels.append(f"__eval(lambda: __p{k}{args}{att})")
            ancien = bac.delai
            bac.delai = DELAI_PARTIEL
            try:
                res = bac.appels(programme, appels, delai_programme=3.0)
            finally:
                bac.delai = ancien
            self.stats["exécutions partielles"] += len(gardes)
            if isinstance(res, str):
                # le programme du lot entier a échoué (délai du fils) : on ne sait rien, rien n'est coupé ni relevé
                self.stats["lots inconnus"] += 1
                for _, e in gardes:
                    e.evalue = e.instructions
                return [e for _, e in gardes]
            sortie = []
            R = self.reglages
            for i, (k, e) in enumerate(gardes):
                r = res[i * len(entrees):(i + 1) * len(entrees)]
                e.evalue = e.instructions
                coupe = False
                cle = []
                envs = []
                for j, (sorte, texte) in enumerate(r):
                    vis = j < n_vis
                    if sorte != "valeur":
                        if vis and R["coupe_exec"]:
                            coupe = True
                            self.stats["coupés exception" if sorte == "exception" else "coupés délai"] += 1
                            break
                        cle.append((sorte, texte))
                        envs.append(None)
                        continue
                    try:
                        v = json.loads(ast.literal_eval(texte))
                    except (ValueError, SyntaxError, MemoryError, RecursionError, TypeError):
                        cle.append(("?", texte))
                        envs.append(None)
                        continue
                    if v[0] == "ret":
                        if vis and R["coupe_exec"] and but["attendus"][j] is not None and not v[4]:
                            coupe = True
                            self.stats["coupés retour faux"] += 1
                            break
                        cle.append(("ret", v[3]))
                        envs.append(("ret", v[1], v[2]))
                    else:
                        cle.append(tuple((x[0], x[3]) for x in v[1]))
                        envs.append(("env", {x[0]: (x[1], x[2]) for x in v[1]}))
                if coupe:
                    continue
                # V et l'environnement des noms : proximité moyenne sur les entrées visibles qui ont un attendu
                avec = [j for j in range(n_vis) if but["attendus"][j] is not None and j < len(envs) and envs[j] is not None]
                env: dict = {}
                if avec and all(envs[j][0] == "env" for j in avec):
                    noms = set.intersection(*(set(envs[j][1]) for j in avec))
                    for nom in noms:
                        classes = {envs[j][1][nom][0] for j in avec}
                        prox = sum(envs[j][1][nom][1] for j in avec) / len(avec)
                        env[nom] = (classes.pop() if len(classes) == 1 else "autre", prox)
                elif n_vis and envs and envs[0] is not None and envs[0][0] == "env":
                    env = {nom: (c, -1.0) for nom, (c, _) in envs[0][1].items()}
                e.env = env
                e.bonus = max((p for _, p in env.values() if p >= 0), default=0.0)
                if R["equivalence"]:
                    pile = tuple((t.sorte, t.place, t.profondeur) for t in e.pile)
                    cle_e = (tuple(cle), pile, e.a_rendu)
                    if cle_e in self.vus_valeurs:
                        self.stats["coupés équivalents"] += 1
                        continue
                    self.vus_valeurs.add(cle_e)
                sortie.append(e)
            return sortie

        # --- le calque des effets (I1) ---

        def propositions_des_effets(self, tache: dict, bac) -> list[str]:
            """Interroge le calque des effets avec les couples (entrées, sortie attendue) des assertions visibles ; rend les corps des
            `effets` premières propositions exactes sur tous les couples, et remplit `noms_effets` (les noms d'opération des 20
            premières : `sorted`, `sum` pour `sorted(A, key=sum)`, `upper` pour `A.upper()`)."""
            but = self.but
            couples = []
            for args, att in zip(but["entrees"], but["attendus"]):
                if att is None:
                    continue
                try:
                    couples.append((list(ast.literal_eval(args)), ast.literal_eval(att)))
                except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                    continue
            if not couples or len({len(e) for e, _ in couples}) != 1:
                return []
            E = _effets()
            if E is None:
                self.stats["effets absents"] += 1
                return []
            try:
                props = E.operations_pour_couples(couples, k=20, litteraux=list(self.spec), bac=bac)
            except Exception:  # noqa: BLE001 — une erreur du calque des effets ne doit pas arrêter la recherche
                self.stats["effets en erreur"] += 1
                return []
            for p in props:
                self.noms_effets.add(p.op.rsplit(".", 1)[-1])
                for m in (p.variante.split("+") if p.variante else []):
                    if m.startswith("k:"):
                        self.noms_effets.add(m[2:])
            sortie = []
            if self.reglages["effets_filtre"] and all(isinstance(s, bool) for _, s in couples):
                # trois booléens attendus ne choisissent pas une opération parmi 1 500 : `operator.eq(n, 153)` les passe (MBPP 598,
                # validation) ; seuls les noms sont relevés
                self.stats["effets : sortie booléenne"] += 1
                return []
            for p in props:
                if len(sortie) >= self.reglages["effets"]:
                    break
                if not p.toutes_exactes:
                    continue
                if self.reglages["effets_filtre"] and re.search(r"(?<![\w.])L\d", p.texte):
                    # un littéral pris dans les tests (`heapq.nsmallest(L2, A)`, `operator.ne(A, L0)`) : le programme recopie les tests
                    continue
                corps = programme_d_effet(p.texte, tache["parametres"], list(self.spec))
                if corps:
                    sortie.append(corps)
            return sortie

        # --- la boucle ---

        def resoudre(self, tache: dict, bac, tests_filtre: list[str], tests_caches: list[str] | None = None) -> dict:
            t0 = time.perf_counter()
            self.stats = Counter()
            self.vus_valeurs: set = set()
            self.but = lire_but(tache)
            self.sup = entrees_tirees(tache, self.reglages["entrees_sup"]) if self.reglages["equivalence"] else []
            lam = self.reglages["lam"]
            e0 = self.avancer(self.depart(tache))
            self.noms_effets: set = set()
            programmes_effets = self.propositions_des_effets(tache, bac) if self.reglages["effets"] or self.reglages["lam_e"] else []
            if self.a_evaluer(e0) or (self.reglages["evaluer"] and e0.pile and e0.pile[0].sorte == "instr"):
                garde = self.evaluer([e0], bac)
                e0 = garde[0] if garde else e0
            e0.options = self.options_valeurs(e0)
            file: list = []
            compteur = 0

            def pousser(e, i: int):
                nonlocal compteur
                if i < len(e.options):
                    compteur += 1
                    heapq.heappush(file, (-(e.logp + lam * e.bonus + e.options[i][1]), compteur, e, i))

            pousser(e0, 0)
            vus: set[str] = set()
            lot: list = []
            attente: list = []
            # les propositions du calque des effets (I1) : essayées d'abord, dans l'ordre d'I1, comptées dans le budget
            for corps in programmes_effets:
                prog = f"def {tache['entree']}({', '.join(tache['parametres'])}):\n{corps}"
                try:
                    prog = ast.unparse(ast.parse(prog)) + "\n"
                except SyntaxError:
                    continue
                if prog not in vus:
                    vus.add(prog)
                    lot.append((prog, e0))
            essayes, pops, invalides = 0, 0, 0
            trouve = None
            verts: list = []

            def tester_lot() -> None:
                nonlocal trouve, essayes
                res = bac.tester([p for p, _ in lot], tests_filtre, tache.get("setup", ""), arret_au_premier_vert=True)
                for (p, e), (etat, _) in zip(lot, res):
                    if essayes >= self.budget:
                        break
                    essayes += 1
                    if etat == "vert":
                        verts.append((essayes, p, e))
                        trouve = verts[0]
                        return
                lot.clear()

            def vider_attente() -> None:
                if not attente:
                    return
                garde = self.evaluer(list(attente), bac)
                attente.clear()
                for n in garde:
                    n.options = self.options_valeurs(n)
                    pousser(n, 0)

            if lot:
                self.stats["programmes des effets"] += len(lot)
                tester_lot()
                if trouve is not None:
                    self.stats["vert par les effets"] += 1
            while (file or attente) and trouve is None and essayes + len(lot) < self.budget and pops < POPS_MAX \
                    and time.perf_counter() - t0 < self.temps_max:
                if not file or len(attente) >= ATTENTE:
                    vider_attente()
                    continue
                _, _, e, i = heapq.heappop(file)
                pops += 1
                valeur, logp, rg = e.options[i][:3]
                pousser(e, i + 1)
                n = self.appliquer(e, valeur, logp, rg, len(e.options))
                if n is None:
                    continue
                n = self.avancer(n)
                if not n.pile:
                    prog = self.rendre(n)
                    try:
                        prog = ast.unparse(ast.parse(prog)) + "\n"
                    except SyntaxError:
                        invalides += 1
                        continue
                    if prog in vus:
                        continue
                    vus.add(prog)
                    lot.append((prog, n))
                    if len(lot) >= LOT:
                        tester_lot()
                    continue
                if self.a_evaluer(n):
                    attente.append(n)
                    continue
                n.options = self.options_valeurs(n)
                pousser(n, 0)
            if trouve is None and lot:
                tester_lot()
            if trouve is None and verts:
                trouve = verts[0]
            fin = "vert" if trouve else ("budget" if essayes >= self.budget else "temps" if time.perf_counter() - t0 >= self.temps_max
                                         else "pops" if pops >= POPS_MAX else "file vide")
            sortie = {"id": tache["id"], "resolu": trouve is not None, "essayes": trouve[0] if trouve else essayes,
                      "secondes": round(time.perf_counter() - t0, 2), "pops": pops, "invalides": invalides, "fin": fin,
                      "stats": dict(self.stats)}
            if trouve:
                sortie["programme"] = trouve[1]
                sortie["logp"] = round(trouve[2].logp, 3)
                sortie["choix"] = [list(c) for c in trouve[2].choix]
            return sortie

    return SolveurValeurs(T, "tuteurs", budget, temps_max)


_EFFETS: list = []


def _effets():
    """Le lecteur du calque des effets d'I1 (`code_sachable.effets.Effets`), chargé une fois par processus ; None s'il n'existe pas."""
    if not _EFFETS:
        try:
            from code_sachable.effets import Effets
            _EFFETS.append(Effets())
        except Exception:  # noqa: BLE001 — module ou données absents
            _EFFETS.append(None)
    return _EFFETS[0]


# ═══════════════════════════════ 5. le lancement et la mesure ═══════════════════════════════

def _taches(jeu: str, cote: str, limite: int | None, ids: list[str] | None = None) -> list[dict]:
    from code_sachable.recherche import _taches as taches_c4b
    ts = taches_c4b(jeu, cote, None)
    if ids:
        ts = [t for t in ts if t["id"] in set(ids)]
    return ts[:limite]


def _borner_memoire() -> None:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (6 << 30, 6 << 30))
    except (ValueError, OSError):
        pass


def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.enonce import solveur_enonce, tuteurs_enonce
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    taches = _taches(a["jeu"], a["cote"], a["limite"], a.get("ids"))
    T = tuteurs_enonce()
    if a["temoin"]:
        moteur = solveur_enonce(T, "tuteurs", a["budget"], a["temps"])
    else:
        if a.get("moteur") == "blocs":                  # I2 suite : `recherche_blocs` (valeurs dans les blocs, retours incomplets)
            from code_sachable.recherche_blocs import solveur_blocs
            moteur = solveur_blocs(T, a["budget"], a["temps"], **a["reglages"])
        else:
            moteur = solveur_valeurs(T, a["budget"], a["temps"], **a["reglages"])
    oracle = lire_oracle(a["jeu"])
    faits = set(a.get("faits") or ())
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang or t["id"] in faits:
                continue
            try:
                r = moteur.resoudre(t, bac, t["tests"])
            except Exception as x:  # noqa: BLE001 — une erreur sur une tâche n'arrête pas l'ouvrier
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:300]}
            if r["resolu"]:
                r.update(juger_reponse(t, r["programme"], bac))
                r["juste_ancien"] = r.pop("juste")
                if t["id"] in oracle:
                    js = juger_strict(t, r["programme"], bac, oracle[t["id"]])
                    r["verdict_strict"] = js["verdict"]
                    r["juste_strict"] = js["juste_strict"]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def bilan(resultats: list[dict], n: int) -> dict:
    """Verts, justes (juge ancien, juge strict) par budget ; programmes essayés avant le premier juste ; temps ; coupes."""
    verts = [r for r in resultats if r.get("resolu")]
    st: Counter = Counter()
    for r in resultats:
        st.update(r.get("stats") or {})
    justes_s = [r for r in verts if r.get("juste_strict")]
    ess = sorted(r["essayes"] for r in justes_s)
    secs = sorted(r.get("secondes", 0) for r in resultats)
    return {"tâches": n, "faites": len(resultats),
            "verts par budget": {b: sum(1 for r in verts if r["essayes"] <= b) for b in BUDGETS},
            "justes ancien par budget": {b: sum(1 for r in verts if r.get("juste_ancien") and r["essayes"] <= b) for b in BUDGETS},
            "justes strict par budget": {b: sum(1 for r in verts if r.get("juste_strict") and r["essayes"] <= b) for b in BUDGETS},
            "programmes avant le premier juste strict (médiane)": ess[len(ess) // 2] if ess else None,
            "secondes par tâche (médiane)": secs[len(secs) // 2] if secs else 0,
            "secondes (total)": round(sum(secs)),
            "fins": dict(Counter(r.get("fin", "?") for r in resultats)),
            "erreurs": sum(1 for r in resultats if "erreur" in r),
            "coupes et exécutions": dict(st),
            "justes strict": sorted(r["id"] for r in justes_s)}


def lancer(a: dict) -> dict:
    import multiprocessing as mp
    MESURES.mkdir(parents=True, exist_ok=True)
    n = len(_taches(a["jeu"], a["cote"], a["limite"], a.get("ids")))
    nom = a["sortie"]
    t0 = time.perf_counter()
    anciens = []
    if a.get("reprendre") and (MESURES / f"{nom}.jsonl").exists():
        anciens = [r for r in (json.loads(l) for l in (MESURES / f"{nom}.jsonl").open(encoding="utf-8")) if "erreur" not in r]
        a = dict(a, faits=[r["id"] for r in anciens])
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        chemin = str(MESURES / f"{nom}.part{r}.jsonl")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, chemin))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    resultats = anciens + [json.loads(l) for c in chemins for l in open(c, encoding="utf-8")]
    resultats.sort(key=lambda r: r["id"])
    with (MESURES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    b = bilan(resultats, n)
    b.update(réglages=a["reglages"], témoin=a["temoin"], budget=a["budget"], temps=a["temps"], jeu=a["jeu"], cote=a["cote"],
             secondes_au_mur=round(time.perf_counter() - t0))
    (MESURES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps({k: v for k, v in b.items() if k != "justes strict"}, ensure_ascii=False), flush=True)
    return b


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("lancer")
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--cote", default="test")
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--ids", default=None, help="identifiants séparés par des virgules")
    x.add_argument("--budget", type=int, default=10_000)
    x.add_argument("--temps", type=float, default=90.0)
    x.add_argument("--ouvriers", type=int, default=2)
    x.add_argument("--sortie", default=None)
    x.add_argument("--reprendre", action="store_true")
    x.add_argument("--temoin", action="store_true", help="le solveur de l'énoncé tel quel (même juge, même machine)")
    for cle, v in REGLAGES_DEFAUT.items():
        if isinstance(v, bool):
            x.add_argument(f"--sans-{cle.replace('_', '-')}", dest=cle, action="store_false", default=True)
        else:
            x.add_argument(f"--{cle.replace('_', '-')}", dest=cle, type=type(v), default=v)
    a = vars(p.parse_args())
    a["reglages"] = {k: a.pop(k) for k in list(REGLAGES_DEFAUT)}
    a["ids"] = a["ids"].split(",") if a["ids"] else None
    if not a["sortie"]:
        r = a["reglages"]
        a["sortie"] = (f"{'temoin' if a['temoin'] else 'valeurs'}-{a['jeu']}-{a['cote']}-b{a['budget']}"
                       + ("" if a["temoin"] else f"-lam{r['lam']:g}-lamo{r['lam_o']:g}"
                          + "".join(f"-sans-{k}" for k, v in r.items() if v is False)
                          + (f"-effets{r['effets']}" if r["effets"] else "") + (f"-lame{r['lam_e']:g}" if r["lam_e"] else ""))
                       + (f"-n{a['limite']}" if a["limite"] else ""))
    lancer(a)


if __name__ == "__main__":
    main()
