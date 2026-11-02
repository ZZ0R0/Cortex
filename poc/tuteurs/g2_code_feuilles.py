"""G2 de PLAN-TUTEUR : les tuteurs qui remplissent les feuilles du code (cas 6, 7, 10, 21, 24, 26, 28, 29, 30, 32, 36, 37).

À quoi ça sert : à un pas où le pilote doit écrire une FEUILLE (un nom, un littéral, un opérateur, une borne, un nom d'exception…), le
tuteur rend la liste fermée des options avec leur score ; le réseau n'a plus qu'à désigner. Esprit « logique » : d'abord ce qui est exact
(la portée, le type, la règle du langage : `x is 0` est refusé par Python, une borne de `range` est un entier), puis le compte (ce que le
corpus d'entraînement fait à cette place).

Exemple : `open(chemin, ⟨?⟩)` → tuteur_litteral({"appelé": "open", "place": "#1", ...}) →
[Option("'r'", 0.41, "comptes"), Option("'w'", 0.33, "comptes"), Option("'rb'", 0.11, "comptes"), …].

Organisation :
- `evenements_du_fichier(texte, chemin)` lit un fichier Python (module `ast`) et rend, par tuteur, la liste des (contexte, attendu) qu'il
  contient. La même fonction sert aux deux côtés : sur un fichier de train, les événements sont COMPTÉS (`Comptes.ajouter`) ; sur un
  fichier de dev ou de test, ils deviennent des `Exemple` tenus à part. Ce qui sert à compter n'est donc jamais ce qui sert à mesurer.
- `Comptes` : les comptes du train, rangés par tuteur puis par clé de contexte (du plus précis au plus général : le repli).
- `tuteur_<nom>(contexte, comptes)` : la liste d'options d'un cas. `TUTEURS` les nomme par numéro du plan.
- Le cas 6 (quelle variable dans quel argument) se mesure sur les trous de P3 (`poc/data/jeux/trous/`), pas sur les fichiers :
  `contexte_de_feuille(trou, i, j)` et `tuteur_variable`.
"""

from __future__ import annotations

import ast
import builtins
import hashlib
import keyword
import math
import pathlib
import re
from collections import Counter, defaultdict

from tuteurs import Option

# ═══════════════════════════════ outils sur l'arbre ═══════════════════════════════


def h64(texte: str) -> int:
    """Hachage stable de 64 bits (blake2b), pour tirer sans hasard de processus. Exemple : h64("a") → toujours le même entier."""
    return int.from_bytes(hashlib.blake2b(texte.encode("utf-8"), digest_size=8).digest(), "little")


def nom_pointe(e: ast.AST) -> str | None:
    """Le nom pointé d'une expression faite de noms et d'attributs. Exemple : `os.path.join` → "os.path.join" ; `f().x` → None."""
    if isinstance(e, ast.Name):
        return e.id
    if isinstance(e, ast.Attribute):
        b = nom_pointe(e.value)
        return None if b is None else f"{b}.{e.attr}"
    return None


def appele(appel: ast.Call) -> str | None:
    """Ce qu'un appel appelle, écrit comme une clé de compte. Exemple : `json.dumps(x)` → "json.dumps" ; `", ".join(l)` → "?.join"
    (méthode sur une valeur qui n'est pas un nom) ; `f()(x)` → None."""
    n = nom_pointe(appel.func)
    if n is not None:
        return n
    if isinstance(appel.func, ast.Attribute):
        return "?." + appel.func.attr
    return None


def dernier(nom: str) -> str:
    """Le dernier morceau d'un nom pointé. Exemple : "os.path.join" → "join"."""
    return nom.rsplit(".", 1)[-1]


def litteral_canonique(e: ast.AST) -> str | None:
    """Le texte canonique d'un littéral simple (repr de la valeur), ou None. Exemple : `"r"` et `'r'` → "'r'" ; `-1` → "-1" ;
    `None` → "None" ; un f-chaîne, une liste → None."""
    if isinstance(e, ast.Constant) and isinstance(e.value, (str, bytes, int, float, bool, type(None))):
        if isinstance(e.value, (str, bytes)) and len(e.value) > 80:
            return None
        return repr(e.value)
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub) and isinstance(e.operand, ast.Constant) \
            and type(e.operand.value) in (int, float):
        return repr(-e.operand.value)
    return None


def parents_de(arbre: ast.AST) -> dict[int, ast.AST]:
    """id(nœud) → parent, pour tout l'arbre."""
    p = {}
    for n in ast.walk(arbre):
        for c in ast.iter_child_nodes(n):
            p[id(c)] = n
    return p


def ids_du_sous_arbre(n: ast.AST) -> set[int]:
    return {id(x) for x in ast.walk(n)}


def fonctions_de(arbre: ast.AST) -> list[ast.AST]:
    return [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def noeuds_du_corps(fonction: ast.AST) -> list[ast.AST]:
    """Les nœuds du corps d'une fonction, sans descendre dans les fonctions, classes et lambdas imbriquées (leur portée est autre)."""
    sortie, pile = [], list(fonction.body)
    while pile:
        n = pile.pop()
        sortie.append(n)
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                pile.append(c)
    return sortie


def position(n: ast.AST) -> tuple[int, int]:
    return (getattr(n, "lineno", 0), getattr(n, "col_offset", 0))


def noms_du_fichier(arbre: ast.Module) -> set[str]:
    """Les noms liés au niveau du module : imports, définitions, affectations. Exemple : `import os.path` → "os"."""
    noms = set()
    for n in arbre.body:
        for x in ast.walk(n) if isinstance(n, (ast.If, ast.Try)) else [n]:
            if isinstance(x, ast.Import):
                noms |= {(a.asname or a.name.split(".")[0]) for a in x.names}
            elif isinstance(x, ast.ImportFrom):
                noms |= {(a.asname or a.name) for a in x.names if a.name != "*"}
            elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                noms.add(x.name)
            elif isinstance(x, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                cibles = x.targets if isinstance(x, ast.Assign) else [x.target]
                for c in cibles:
                    for y in ast.walk(c):
                        if isinstance(y, ast.Name):
                            noms.add(y.id)
    return noms


class PorteeDeFonction:
    """Les noms d'une fonction et où ils apparaissent, pour ranger les candidats par proximité.

    À quoi ça sert : les tuteurs 24, 28 et 36 proposent des noms visibles au site ; le plus récemment lu ou écrit est le plus probable.
    Exemple : dans `def f(chemin): lignes = lire(chemin); for ⟨?⟩ in lignes: …`, au `for` : `lignes` (ligne précédente), `chemin`.
    Ce qu'elle fait : relève les paramètres, chaque occurrence d'un `Name` (lu ou écrit) du corps avec sa position, et les attributs
    `self.x` ; `candidats(site, exclus)` rend les noms visibles (paramètres, noms du corps, noms du fichier) avec la distance en lignes de
    leur dernière occurrence AVANT le site, hors des nœuds `exclus` (le sous-arbre à remplir).
    """

    def __init__(self, fonction: ast.AST, noms_fichier: set[str], attributs_self: dict[str, set[int]] | None = None):
        self.attributs_self = attributs_self or {}
        a = fonction.args
        self.parametres = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + \
            ([a.vararg.arg] if a.vararg else []) + ([a.kwarg.arg] if a.kwarg else [])
        self.debut = fonction.lineno
        self.occurrences: list[tuple[tuple[int, int], str, int]] = []
        for n in noeuds_du_corps(fonction):
            if isinstance(n, ast.Name):
                self.occurrences.append((position(n), n.id, id(n)))
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self":
                self.occurrences.append((position(n), "self." + n.attr, id(n)))
        self.occurrences.sort()
        self.noms_fichier = noms_fichier

    def candidats(self, site: tuple[int, int], exclus: set[int], avec_self: bool = False) -> dict[str, float]:
        """nom → distance en lignes à la dernière occurrence avant le site (paramètre jamais relu : distance au `def` ; nom vu
        seulement après : 1 000 + distance ; nom du fichier seulement : 10 000)."""
        dist: dict[str, float] = {}
        for p in self.parametres:
            dist[p] = site[0] - self.debut
        for pos, nom, i in self.occurrences:
            if i in exclus or (nom.startswith("self.") and not avec_self):
                continue
            if pos < site:
                dist[nom] = site[0] - pos[0]
            elif nom not in dist:
                dist[nom] = 1000 + pos[0] - site[0]
        if avec_self:
            for nom, ids in self.attributs_self.items():
                if ids - exclus:
                    dist.setdefault(nom, 5_000)
        for nom in self.noms_fichier:
            dist.setdefault(nom, 10_000)
        return dist


# ═══════════════════════════════ le vocabulaire exact ═══════════════════════════════

EXCEPTIONS_NATIVES = sorted(n for n in dir(builtins) if isinstance(getattr(builtins, n), type)
                            and issubclass(getattr(builtins, n), BaseException))
NATIFS = set(dir(builtins))
MEMBRES_PATH = sorted({m for m in dir(pathlib.Path) if not m.startswith("_")} | {"/"})
OPERATEURS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Is: "is",
              ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in"}
TOUS_LES_OPERATEURS = list(OPERATEURS.values())

# Les unités lues dans les noms (cas 28) : suffixe → (dimension, facteur vers l'unité de base de la dimension).
UNITES = {
    "ns": ("temps", 1e-9), "us": ("temps", 1e-6), "ms": ("temps", 1e-3), "s": ("temps", 1.0), "sec": ("temps", 1.0),
    "secs": ("temps", 1.0), "seconds": ("temps", 1.0), "min": ("temps", 60.0), "mins": ("temps", 60.0), "minutes": ("temps", 60.0),
    "h": ("temps", 3600.0), "hours": ("temps", 3600.0), "days": ("temps", 86400.0), "jours": ("temps", 86400.0),
    "b": ("taille", 1.0), "bytes": ("taille", 1.0), "octets": ("taille", 1.0), "kb": ("taille", 1e3), "ko": ("taille", 1e3),
    "kib": ("taille", 1024.0), "mb": ("taille", 1e6), "mo": ("taille", 1e6), "mib": ("taille", 1024.0 ** 2), "gb": ("taille", 1e9),
    "go": ("taille", 1e9), "gib": ("taille", 1024.0 ** 3),
    "mm": ("longueur", 1e-3), "cm": ("longueur", 1e-2), "m": ("longueur", 1.0), "km": ("longueur", 1e3),
    "deg": ("angle", math.pi / 180), "degrees": ("angle", math.pi / 180), "rad": ("angle", 1.0), "radians": ("angle", 1.0),
    "px": ("pixels", 1.0), "pct": ("pourcent", 1.0), "percent": ("pourcent", 1.0),
}


def unite_du_nom(nom: str) -> str | None:
    """L'unité portée par un nom, par son dernier morceau après `_` (au moins deux morceaux, pour ne pas lire `s` ou `m` seuls).
    Exemple : "delai_ms" → "ms" ; "timeout_s" → "s" ; "taille" → None ; "ms" → None."""
    nom = nom.rsplit(".", 1)[-1].lower()
    if "_" not in nom.strip("_"):
        return None
    suffixe = nom.rsplit("_", 1)[1]
    return suffixe if suffixe in UNITES else None


def conversion(depuis: str, vers: str) -> str | None:
    """Le texte qui convertit une valeur en unité `depuis` vers l'unité `vers` (même dimension), ou None. Exemple :
    conversion("s", "ms") → "* 1000" ; conversion("ms", "s") → "/ 1000" ; conversion("s", "sec") → "" (même unité)."""
    d1, f1 = UNITES[depuis]
    d2, f2 = UNITES[vers]
    if d1 != d2:
        return None
    r = f1 / f2
    if abs(r - 1) < 1e-12:
        return ""
    if r > 1:
        k = round(r)
        return f"* {k}" if abs(k - r) < 1e-9 * r else f"* {r!r}"
    k = round(1 / r)
    return f"/ {k}" if abs(k - 1 / r) < 1e-9 / r else f"* {r!r}"


# ═══════════════════════════════ les formes (cas 21, 29, 30, 24) ═══════════════════════════════

NATIFS_TYPES = {
    "isinstance": "bool", "issubclass": "bool", "hasattr": "bool", "callable": "bool", "all": "bool", "any": "bool", "bool": "bool",
    "len": "int", "int": "int", "sum": "nombre", "hash": "int", "ord": "int", "abs": "nombre", "round": "nombre", "max": None,
    "min": None, "str": "str", "repr": "str", "format": "str", "chr": "str", "list": "list", "sorted": "list", "dict": "dict",
    "set": "set", "frozenset": "set", "tuple": "tuple", "float": "float", "bytes": "bytes", "type": "type", "id": "int",
}


def forme_de_retour(e: ast.AST) -> str:
    """La forme d'une expression rendue, au grain où le type de retour la contraint (cas 21).
    Exemple : `x == 1` → "comparaison" ; `isinstance(x, int)` → "appel:isinstance" ; `not ok` → "non" ; `", ".join(l)` → "méthode:join" ;
    `f"{a}"` → "f-chaîne" ; `True` → "constante:True" ; `[x]` → "liste"."""
    if isinstance(e, ast.Compare):
        return "comparaison"
    if isinstance(e, ast.UnaryOp):
        return "non" if isinstance(e.op, ast.Not) else "unaire"
    if isinstance(e, ast.BoolOp):
        return "et/ou"
    if isinstance(e, ast.Constant):
        v = e.value
        if isinstance(v, bool) or v is None:
            return f"constante:{v}"
        return "littéral:" + type(v).__name__
    if isinstance(e, ast.JoinedStr):
        return "f-chaîne"
    if isinstance(e, (ast.List, ast.ListComp)):
        return "liste"
    if isinstance(e, (ast.Dict, ast.DictComp)):
        return "dict"
    if isinstance(e, (ast.Set, ast.SetComp)):
        return "ensemble"
    if isinstance(e, ast.Tuple):
        return "n-uplet"
    if isinstance(e, ast.GeneratorExp):
        return "générateur"
    if isinstance(e, ast.Lambda):
        return "lambda"
    if isinstance(e, ast.Call):
        if isinstance(e.func, ast.Name) and e.func.id in NATIFS_TYPES:
            return "appel:" + e.func.id
        if isinstance(e.func, ast.Attribute) and e.func.attr in ("join", "format", "strip", "lower", "upper", "replace",
                                                                  "startswith", "endswith", "get", "copy", "items", "keys"):
            return "méthode:" + e.func.attr
        return "appel"
    if isinstance(e, ast.BinOp):
        return "binop:" + type(e.op).__name__
    if isinstance(e, ast.Name):
        return "nom"
    if isinstance(e, ast.Attribute):
        return "attribut"
    if isinstance(e, ast.Subscript):
        return "indice"
    if isinstance(e, ast.IfExp):
        return "si-sinon"
    if isinstance(e, ast.Await):
        return "await"
    return "autre"


# Ce qu'une forme produit à coup sûr ; absent = inconnu (permis partout).
TYPES_DES_FORMES = {
    "comparaison": {"bool"}, "non": {"bool"}, "constante:True": {"bool"}, "constante:False": {"bool"}, "constante:None": {"None"},
    "littéral:int": {"int"}, "littéral:float": {"float"}, "littéral:str": {"str"}, "littéral:bytes": {"bytes"},
    "littéral:complex": {"complex"}, "f-chaîne": {"str"}, "liste": {"list"}, "dict": {"dict"}, "ensemble": {"set"},
    "n-uplet": {"tuple"}, "générateur": {"generator"}, "lambda": {"callable"},
    "méthode:join": {"str"}, "méthode:format": {"str"}, "méthode:strip": {"str", "bytes"}, "méthode:lower": {"str", "bytes"},
    "méthode:upper": {"str", "bytes"}, "méthode:replace": {"str", "bytes"}, "méthode:startswith": {"bool"},
    "méthode:endswith": {"bool"},
}
for _n, _t in NATIFS_TYPES.items():
    if _t == "nombre":
        TYPES_DES_FORMES["appel:" + _n] = {"int", "float"}
    elif _t is not None:
        TYPES_DES_FORMES["appel:" + _n] = {_t}

# Ce qu'une annotation de retour accepte (ce que la forme peut produire) ; absent = tout.
ACCEPTE = {
    "bool": {"bool"}, "int": {"int", "bool"}, "float": {"float", "int", "bool"}, "complex": {"complex", "float", "int"},
    "str": {"str"}, "bytes": {"bytes"}, "None": {"None"}, "list": {"list"}, "List": {"list"}, "dict": {"dict"},
    "Dict": {"dict"}, "set": {"set"}, "Set": {"set"}, "frozenset": {"set"}, "FrozenSet": {"set"}, "tuple": {"tuple"},
    "Tuple": {"tuple"}, "Iterator": {"generator"}, "Generator": {"generator"}, "Callable": {"callable"},
    "Sequence": {"list", "tuple", "str", "bytes"}, "Iterable": {"list", "tuple", "set", "dict", "str", "bytes", "generator"},
    "Mapping": {"dict"}, "type": {"type"}, "Type": {"type"},
}


def annotation_normale(a: ast.AST | None) -> str | None:
    """Le nom de tête d'une annotation de retour. Exemple : `-> bool` → "bool" ; `-> Optional[str]` → "Optional" ; `-> list[int]` →
    "list" ; `-> "Foo"` → "Foo" ; `-> int | None` → "Union" ; `-> None` → "None"."""
    if a is None:
        return None
    if isinstance(a, ast.Constant):
        if a.value is None:
            return "None"
        if isinstance(a.value, str):
            try:
                return annotation_normale(ast.parse(a.value, mode="eval").body)
            except SyntaxError:
                return None
        return None
    if isinstance(a, ast.Name):
        return a.id
    if isinstance(a, ast.Attribute):
        return a.attr
    if isinstance(a, ast.Subscript):
        return annotation_normale(a.value)
    if isinstance(a, ast.BinOp) and isinstance(a.op, ast.BitOr):
        return "Union"
    return None


def forme_permise(annotation: str, forme: str) -> bool:
    """Règle exacte du cas 21 : la forme peut-elle produire une valeur que l'annotation accepte ? Exemple : ("bool", "f-chaîne") →
    False ; ("bool", "appel") → True (type inconnu) ; ("Optional", "constante:None") → True."""
    produit = TYPES_DES_FORMES.get(forme)
    accepte = ACCEPTE.get(annotation)
    if produit is None or accepte is None:
        return True
    return bool(produit & accepte)


def forme_d_operande(e: ast.AST) -> str:
    """La forme d'un opérande de comparaison (cas 29). Exemple : `None` → "None" ; `0` → "0" ; `"a"` → "str" ; `len(x)` → "len()" ;
    `type(x)` → "type()" ; `(1, 2)` → "collection" ; `x.y` → "attribut"."""
    if isinstance(e, ast.Constant):
        v = e.value
        if v is None:
            return "None"
        if isinstance(v, bool):
            return "bool"
        if isinstance(v, int):
            return "0" if v == 0 else "int"
        if isinstance(v, float):
            return "float"
        if isinstance(v, (str, bytes)):
            return "str"
        return "autre"
    if isinstance(e, ast.UnaryOp) and isinstance(e.operand, ast.Constant) and isinstance(e.operand.value, (int, float)):
        return "int"
    if isinstance(e, ast.Call):
        if isinstance(e.func, ast.Name) and e.func.id in ("len", "type", "isinstance", "id", "int", "str", "min", "max", "sum"):
            return e.func.id + "()"
        return "appel"
    if isinstance(e, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return "collection"
    if isinstance(e, ast.Name):
        return "nom"
    if isinstance(e, ast.Attribute):
        return "attribut"
    if isinstance(e, ast.Subscript):
        return "indice"
    if isinstance(e, ast.BinOp):
        return "binop"
    return "autre"


def operateurs_permis(gauche: str, droite: str) -> list[str]:
    """Règle exacte du cas 29 : les opérateurs que le langage et l'usage permettent. `x is 0`, `x is "a"` lèvent un SyntaxWarning
    depuis Python 3.8 (comparaison d'identité à un littéral) : `is` / `is not` sortent dès qu'un côté est un littéral nombre ou chaîne.
    Comparer à `None` : PEP 8 impose `is` / `is not` ; `==` / `!=` restent permis (le corpus en a), au dernier rang (score / 10).
    Exemple : ("nom", "int") → tous sauf `is`, `is not`."""
    ops = list(TOUS_LES_OPERATEURS)
    if {"0", "int", "float", "str"} & {gauche, droite}:
        ops = [o for o in ops if o not in ("is", "is not")]
    if "None" in (gauche, droite) or "bool" in (gauche, droite):
        ops = [o for o in ops if o in ("is", "is not", "==", "!=")]
    if droite == "collection":
        ops = [o for o in ops if o in ("in", "not in", "==", "!=")]
    return ops


def forme_normale_de_borne(e: ast.AST) -> str:
    """La forme d'une borne d'indice, les noms remplacés par `N`, les entiers au-delà de 2 par `K` (cas 30). Exemple :
    `len(lignes) - 1` → "len(N) - 1" ; `-1` → "-1" ; `i + 1` → "N + 1" ; `self.n` → "N" ; `10` → "K"."""
    class Remplace(ast.NodeTransformer):
        def visit_Name(self, n):
            return ast.copy_location(ast.Name("N", ast.Load()), n)

        def visit_Attribute(self, n):
            if nom_pointe(n) is not None:
                return ast.copy_location(ast.Name("N", ast.Load()), n)
            return self.generic_visit(n)

        def visit_Call(self, n):
            if isinstance(n.func, ast.Name) and n.func.id in ("len", "range", "min", "max", "int", "abs"):
                return ast.Call(n.func, [self.visit(a) for a in n.args], [])
            return ast.copy_location(ast.Name("N", ast.Load()), n)

        def visit_Constant(self, n):
            if isinstance(n.value, int) and not isinstance(n.value, bool) and abs(n.value) > 2:
                return ast.copy_location(ast.Name("K", ast.Load()), n)
            return n
    try:
        return ast.unparse(Remplace().visit(ast.parse(ast.unparse(e), mode="eval").body))
    except (SyntaxError, ValueError, RecursionError):
        return "?"


def decaler_borne(texte: str, k: int) -> str:
    """La borne `texte` décalée de k (±1), écrite simplement. Exemple : ("len(x)", -1) → "len(x) - 1" ; ("len(x) - 1", +1) → "len(x)" ;
    ("-1", -1) → "-2" ; ("i + 1", -1) → "i" ; ("0", +1) → "1"."""
    e = ast.parse(texte, mode="eval").body
    if isinstance(e, ast.Constant) and isinstance(e.value, int):
        return repr(e.value + k)
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub) and isinstance(e.operand, ast.Constant) \
            and isinstance(e.operand.value, int):
        return repr(-e.operand.value + k)
    if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Sub)) and isinstance(e.right, ast.Constant) \
            and isinstance(e.right.value, int) and not isinstance(e.right.value, bool):
        c = e.right.value if isinstance(e.op, ast.Add) else -e.right.value
        c += k
        g = ast.unparse(e.left)
        return g if c == 0 else f"{g} + {c}" if c > 0 else f"{g} - {-c}"
    g = ast.unparse(e)
    if isinstance(e, (ast.BinOp, ast.IfExp, ast.BoolOp, ast.Compare, ast.Lambda)):
        g = f"({g})"
    return f"{g} + {k}" if k > 0 else f"{g} - {-k}"


def gabarit_d_iterable(e: ast.AST) -> tuple[str, str | None]:
    """Le gabarit d'un itérable de `for` et le nom (chaîne de noms) qu'il enveloppe (cas 24). Exemple : `lignes` → ("{n}", "lignes") ;
    `d.items()` → ("{n}.items()", "d") ; `enumerate(self.x)` → ("enumerate({n})", "self.x") ; `range(len(l))` →
    ("range(len({n}))", "l") ; `os.listdir(p)` → ("⟨autre⟩", None)."""
    n = nom_pointe(e)
    if n is not None:
        return "{n}", n
    if isinstance(e, ast.Call) and not e.keywords:
        if isinstance(e.func, ast.Attribute) and not e.args:
            b = nom_pointe(e.func.value)
            if b is not None:
                return "{n}." + e.func.attr + "()", b
        if isinstance(e.func, ast.Name) and len(e.args) == 1:
            a = e.args[0]
            b = nom_pointe(a)
            if b is not None:
                return e.func.id + "({n})", b
            if isinstance(a, ast.Call) and isinstance(a.func, ast.Name) and len(a.args) == 1 and not a.keywords:
                b = nom_pointe(a.args[0])
                if b is not None:
                    return f"{e.func.id}({a.func.id}({{n}}))", b
    return "⟨autre⟩", None


def singulier(mot: str) -> list[str]:
    """Les singuliers plausibles d'un nom de collection, anglais et français. Exemple : "fichiers" → ["fichier"] ; "entries" →
    ["entry"] ; "journaux" → ["journal"] ; "boxes" → ["boxe", "box"] ; "data" → []."""
    m = mot.lower()
    sortie = []
    if m.endswith("ies") and len(m) > 4:
        sortie.append(mot[:-3] + "y")
    if m.endswith("aux") and len(m) > 4:
        sortie.append(mot[:-3] + "al")
    if m.endswith("s") and not m.endswith("ss") and len(m) > 2:
        sortie.append(mot[:-1])
        if m.endswith(("ses", "xes", "ches", "shes", "zes")):
            sortie.append(mot[:-2])
    if m.endswith("x") and len(m) > 3 and not m.endswith("aux"):
        sortie.append(mot[:-1])
    if m.endswith("list") and len(m) > 4:
        sortie.append(mot[:-4].rstrip("_"))
    return [s for s in dict.fromkeys(sortie) if s and s.isidentifier()]


# ═══════════════════════════════ les événements d'un fichier ═══════════════════════════════

STYLES = ("f", "%", "format", "+")


def style_de_format(n: ast.AST) -> str | None:
    """Le style de mise en forme d'une chaîne construite à partir de valeurs (cas 36). Exemple : `f"{a}-{b}"` → "f" ;
    `"%s" % x` → "%" ; `"{}".format(x)` → "format" ; `"a" + x` → "+" ; `"ab"` → None."""
    if isinstance(n, ast.JoinedStr) and any(isinstance(v, ast.FormattedValue) for v in n.values):
        return "f"
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and isinstance(n.left, ast.Constant) \
            and isinstance(n.left.value, str) and "%" in n.left.value:
        return "%"
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format" \
            and isinstance(n.func.value, ast.Constant) and isinstance(n.func.value.value, str):
        return "format"
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        cotes = [n.left, n.right]
        if any(isinstance(c, ast.Constant) and isinstance(c.value, str) for c in cotes) and \
                any(not isinstance(c, (ast.Constant, ast.BinOp, ast.JoinedStr)) for c in cotes):
            return "+"
    return None


RE_CONSTANTE = re.compile(r"^_?[A-Z][A-Z0-9_]*$")
PRODUCTEURS_DE_PATH = ("Path", "pathlib.Path", "PurePath", "pathlib.PurePath", "PosixPath", "WindowsPath", "Path.cwd", "Path.home",
                       "pathlib.Path.cwd", "pathlib.Path.home")
METHODES_QUI_RENDENT_PATH = {"parent", "with_suffix", "with_name", "with_stem", "resolve", "absolute", "joinpath", "expanduser",
                             "relative_to", "readlink"}


def evenements_du_fichier(texte: str, chemin: str = "", pour_compter: bool = False) -> dict[str, list[tuple[dict, object]]]:
    """Tous les (contexte, attendu) d'un fichier, par tuteur.

    À quoi ça sert : compter côté train, fabriquer les exemples côté dev / test, avec la même lecture.
    Exemple : sur `f = open(p, "rb")`, l'événement du cas 7 est ({"appelé": "open", "place": "#1", "littéraux du fichier": …}, "'rb'").
    Ce qu'elle fait : analyse le texte (`ast`) ; rend {} si le fichier ne s'analyse pas (Python 2, fichier tronqué). Avec
    `pour_compter`, les contextes ne portent que ce que `Comptes.ajouter` lit (pas de noms visibles, pas de littéraux du fichier).
    """
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return {}
    ev: dict[str, list] = defaultdict(list)
    try:
        _evenements(arbre, texte, chemin, ev, pour_compter)
    except RecursionError:
        return {}
    return dict(ev)


def _evenements(arbre: ast.Module, texte: str, chemin: str, ev: dict, pour_compter: bool) -> None:
    parents = parents_de(arbre)
    noms_fichier = noms_du_fichier(arbre)
    attributs_self: dict[str, set[int]] = defaultdict(set)
    for n in ast.walk(arbre):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self":
            attributs_self["self." + n.attr].add(id(n))
    est_test = "test" in chemin.rsplit("/", 1)[-1].lower()

    # ── cas 7 : le littéral à une place d'appel ; les littéraux du fichier (comptés) pour le témoin et le repli
    litteraux_fichier = Counter()
    for n in ast.walk(arbre):
        c = litteral_canonique(n)
        if c is not None and not (isinstance(n, ast.Constant) and isinstance(parents.get(id(n)), ast.UnaryOp)):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and isinstance(parents.get(id(n)), ast.Expr):
                continue  # docstring
            litteraux_fichier[c] += 1
    for n in ast.walk(arbre):
        if not isinstance(n, ast.Call):
            continue
        cle = appele(n)
        if cle is None:
            continue
        places = [(f"#{i}", a) for i, a in enumerate(n.args)] + [(k.arg, k.value) for k in n.keywords if k.arg]
        for place, a in places:
            c = litteral_canonique(a)
            if c is None:
                continue
            if pour_compter:
                ev["7"].append(({"appelé": cle, "place": place}, c))
                continue
            autres = litteraux_fichier.copy()
            autres[c] -= 1
            if autres[c] <= 0:
                del autres[c]
            ev["7"].append(({"appelé": cle, "place": place, "nombre d'arguments": len(n.args),
                             "littéraux du fichier": dict(autres.most_common(48)), "ligne": n.lineno}, c))

    # ── cas 32 : la constante nommée du module
    constantes: dict[str, str] = {}
    for x in arbre.body:
        if isinstance(x, ast.Assign) and len(x.targets) == 1 and isinstance(x.targets[0], ast.Name) \
                and RE_CONSTANTE.match(x.targets[0].id):
            c = litteral_canonique(x.value)
            if c is not None and c not in ("None", "True", "False", "''", "0", "1"):
                constantes[x.targets[0].id] = c
    if constantes:
        par_valeur: dict[str, list[str]] = defaultdict(list)
        for nom, c in constantes.items():
            par_valeur[c].append(nom)
        sites = []  # (valeur, attendu, id du nœud)
        for f in fonctions_de(arbre):
            for n in noeuds_du_corps(f):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in constantes:
                    sites.append((constantes[n.id], n.id, n.lineno))
                else:
                    c = litteral_canonique(n)
                    if c in par_valeur and not isinstance(parents.get(id(n)), ast.UnaryOp):
                        sites.append((c, "⟨littéral⟩", n.lineno))
        usages = Counter(a for _, a, _ in sites)
        for valeur, attendu, ligne in sites:
            u = usages.copy()
            u[attendu] -= 1
            ev["32"].append(({"valeur": valeur, "constantes": {k: v for k, v in constantes.items()},
                              "usages dans le fichier": {k: v for k, v in u.items() if v > 0},
                              "littéraux égaux dans le fichier": u["⟨littéral⟩"] if "⟨littéral⟩" in u else 0, "ligne": ligne},
                             attendu))

    # ── cas 36 : le style de mise en forme des chaînes
    sites_format = []
    for n in ast.walk(arbre):
        s = style_de_format(n)
        if s is not None:
            if s == "+" and isinstance(parents.get(id(n)), ast.BinOp) and style_de_format(parents[id(n)]) == "+":
                continue
            sites_format.append((n, s))
    styles_fichier = Counter(s for _, s in sites_format)
    for n, s in sites_format:
        autres = styles_fichier.copy()
        autres[s] -= 1
        ev["36"].append(({"styles du fichier": {k: v for k, v in autres.items() if v > 0}, "ligne": n.lineno}, s))

    # ── cas 10 b : le nom d'une fonction neuve
    for conteneur in [arbre] + [c for c in ast.walk(arbre) if isinstance(c, ast.ClassDef)]:
        defs = [x for x in conteneur.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for f in defs:
            if f.name.startswith("__") and f.name.endswith("__"):
                continue
            soeurs = [x.name for x in defs if x is not f]
            mots_du_corps = Counter()
            for n in noeuds_du_corps(f):
                if isinstance(n, ast.Name):
                    mots_du_corps[n.id] += 1
                elif isinstance(n, ast.Attribute):
                    mots_du_corps[n.attr] += 1
            mots_du_corps.pop(f.name, None)
            doc = ast.get_docstring(f) or ""
            ev["10b"].append(({"sœurs": soeurs, "mots du corps": dict(mots_du_corps.most_common(40)),
                               "paramètres": [a.arg for a in f.args.args if a.arg not in ("self", "cls")],
                               "docstring": doc.split("\n", 1)[0][:200], "fichier de test": est_test, "méthode": conteneur is not arbre},
                              f.name))

    # ── par fonction : 10 a, 21, 24, 26, 28, 29, 30, 36 b, 37
    for f in fonctions_de(arbre):
        portee = PorteeDeFonction(f, noms_fichier, attributs_self)
        corps = noeuds_du_corps(f)
        corps_ids = {id(n) for n in corps}
        ann = annotation_normale(f.returns)
        lies_avant: dict[str, int] = {p: f.lineno for p in portee.parametres}
        types_path = types_path_de_la_fonction(f, corps)
        for n in sorted((n for n in corps if isinstance(n, ast.stmt)), key=position):
            # 10 a : nom de la variable qui reçoit le résultat d'un appel, première liaison dans la fonction
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                    and isinstance(n.value, ast.Call):
                cible = n.targets[0].id
                cle = appele(n.value)
                if cle is not None and cible not in lies_avant:
                    ev["10a"].append(({"appelé": cle, "ligne": n.lineno}, cible))
            for x in noeuds_propres(n):
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                    lies_avant.setdefault(x.id, n.lineno)
            if isinstance(n, (ast.For, ast.AsyncFor)):
                gab, base = gabarit_d_iterable(n.iter)
                if pour_compter:
                    ev["24a"].append(({}, ast.unparse(n.iter)))
                else:
                    site = position(n)
                    exclus = ids_du_sous_arbre(n.iter) | ids_du_sous_arbre(n.target)
                    for corps_ in n.body + n.orelse:
                        exclus |= ids_du_sous_arbre(corps_)
                    visibles = portee.candidats(site, exclus, avec_self=True)
                    ev["24a"].append(({"visibles": {k: v for k, v in visibles.items() if v < 10_000}, "ligne": n.lineno},
                                      ast.unparse(n.iter)))
                ev["24b"].append(({"itérable": ast.unparse(n.iter), "gabarit": gab, "base": base, "ligne": n.lineno},
                                  ast.unparse(n.target)))
        for n in corps:
            if isinstance(n, ast.Return) and n.value is not None and ann is not None:
                ev["21"].append(({"annotation": ann, "ligne": n.lineno}, forme_de_retour(n.value)))
            elif isinstance(n, ast.Try) and n.handlers:
                appels = []
                for b in n.body:
                    for x in ast.walk(b):
                        if isinstance(x, ast.Call):
                            c = appele(x)
                            if c is not None:
                                appels.append(c)
                types = []
                for h in n.handlers:
                    if h.type is None:
                        types.append("⟨except nu⟩")
                    else:
                        for t in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]):
                            types.append(ast.unparse(t))
                if appels:
                    ev["26"].append(({"appels": appels[:30], "noms du fichier": sorted(noms_fichier), "ligne": n.lineno},
                                     types))
            elif isinstance(n, ast.Compare) and len(n.ops) == 1:
                g, d = forme_d_operande(n.left), forme_d_operande(n.comparators[0])
                ev["29"].append(({"gauche": g, "droite": d, "ligne": n.lineno}, OPERATEURS[type(n.ops[0])]))
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "range" and 1 <= len(n.args) <= 3:
                noms_places = {1: ["arrêt"], 2: ["début", "arrêt"], 3: ["début", "arrêt", "pas"]}[len(n.args)]
                for place, a in zip(noms_places, n.args):
                    if place != "pas":
                        _borne(ev, "range:" + place, a, chemin, n.lineno)
            elif isinstance(n, ast.Subscript):
                s = n.slice
                if isinstance(s, ast.Slice):
                    if s.lower is not None:
                        _borne(ev, "tranche:début", s.lower, chemin, n.lineno)
                    if s.upper is not None:
                        _borne(ev, "tranche:fin", s.upper, chemin, n.lineno)
                elif _est_borne(s):
                    _borne(ev, "indice", s, chemin, n.lineno)
            elif isinstance(n, ast.JoinedStr) and not pour_compter:
                for v in n.values:
                    if isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name):
                        visibles = portee.candidats(position(n), ids_du_sous_arbre(n))
                        ev["36b"].append(({"visibles": {k: d for k, d in visibles.items() if d < 10_000}, "ligne": n.lineno},
                                          v.value.id))
            elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name) \
                    and n.value.id in types_path and id(parents.get(id(n))) in corps_ids | {id(f)}:
                ev["37"].append(({"producteur": types_path[n.value.id], "ligne": n.lineno}, n.attr))
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and isinstance(n.left, ast.Name) \
                    and n.left.id in types_path:
                ev["37"].append(({"producteur": types_path[n.left.id], "ligne": n.lineno}, "/"))
            # 37, le mélange : une variable Path passée à os.path.* ou concaténée à une chaîne
            if isinstance(n, ast.Call) and (appele(n) or "").startswith("os.path.") and \
                    any(isinstance(a, ast.Name) and a.id in types_path for a in n.args):
                ev["37m"].append(({"site": appele(n), "ligne": n.lineno}, "os.path"))
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and \
                    any(isinstance(c, ast.Name) and c.id in types_path for c in (n.left, n.right)) and \
                    any(isinstance(c, ast.Constant) and isinstance(c.value, str) for c in (n.left, n.right)):
                ev["37m"].append(({"site": "+", "ligne": n.lineno}, "+"))
            # 28 : un côté porte une unité, l'autre est un nom (ou un nom converti)
            for contexte_unite, autre, sorte in _paires_d_unites(n):
                u = unite_du_nom(contexte_unite)
                if u is None:
                    continue
                attendu = _operande_simple(autre)
                if attendu is None:
                    continue
                if pour_compter:
                    ev["28"].append(({"unité": u, "sorte": sorte}, attendu))
                    continue
                visibles = portee.candidats(position(autre), ids_du_sous_arbre(autre), avec_self=True)
                ev["28"].append(({"unité": u, "nom porteur": contexte_unite, "sorte": sorte,
                                  "visibles": {k: d for k, d in visibles.items() if d < 10_000 and k != contexte_unite},
                                  "ligne": getattr(autre, "lineno", 0)}, attendu))


def noeuds_propres(stmt: ast.stmt):
    """Les nœuds d'une instruction sans descendre dans les instructions qu'elle contient (le corps d'un `for`, d'un `if`…) : ce que
    l'instruction elle-même lie ou lit. Exemple : `for x in l: y = 1` → `x`, `l`, pas `y`."""
    pile = [stmt]
    while pile:
        n = pile.pop()
        yield n
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, (ast.stmt, ast.excepthandler)):
                pile.append(c)


def types_path_de_la_fonction(f: ast.AST, corps: list[ast.AST]) -> dict[str, str]:
    """Les variables de la fonction qui sont des `Path`, avec leur production (cas 37) : une variable est un `Path` si TOUTES ses
    affectations produisent un `Path` (`producteur_de_path`), ou si c'est un paramètre annoté `Path` jamais réaffecté autrement.
    Exemple : `racine = Path(x); f = racine / "a"` → {"racine": "Path()", "f": "/"} ; `p = Path(x); p = str(p)` → {}."""
    types: dict[str, str] = {}
    for a in f.args.posonlyargs + f.args.args + f.args.kwonlyargs:
        if a.annotation is not None and annotation_normale(a.annotation) in ("Path", "PurePath", "PosixPath"):
            types[a.arg] = "paramètre annoté"
    affectations = [n for n in corps if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)]
    autres_liaisons = set()
    for n in corps:
        if isinstance(n, (ast.For, ast.AsyncFor, ast.AugAssign, ast.AnnAssign)):
            autres_liaisons |= {x.id for x in ast.walk(n.target) if isinstance(x, ast.Name)}
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            autres_liaisons |= {x.id for x in ast.walk(n.optional_vars) if isinstance(x, ast.Name)}
        elif isinstance(n, ast.Assign) and not (len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)):
            autres_liaisons |= {x.id for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)}
    for _ in range(3):
        refus = set(autres_liaisons)
        neufs = dict(types)
        for n in affectations:
            prod = producteur_de_path(n.value, types)
            if prod is None:
                refus.add(n.targets[0].id)
            else:
                neufs.setdefault(n.targets[0].id, prod)
        types = {k: v for k, v in neufs.items() if k not in refus}
    return types


def _est_borne(e: ast.AST) -> bool:
    if isinstance(e, ast.Constant):
        return isinstance(e.value, int) and not isinstance(e.value, bool)
    if isinstance(e, ast.UnaryOp):
        return isinstance(e.op, ast.USub) and isinstance(e.operand, ast.Constant) and isinstance(e.operand.value, int)
    if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Sub)):
        return isinstance(e.right, ast.Constant) and isinstance(e.right.value, int) and not isinstance(e.right.value, bool)
    if isinstance(e, ast.Call):
        return isinstance(e.func, ast.Name) and e.func.id == "len"
    return False


def _borne(ev: dict, site: str, e: ast.AST, chemin: str, ligne: int) -> None:
    """Un événement du cas 30 : la borne vraie est l'attendu ; le contexte porte la borne MUTÉE d'un cran (+1 ou −1, tiré par hachage),
    comme une réparation la verrait."""
    if not (_est_borne(e) or isinstance(e, ast.Name) or nom_pointe(e) is not None):
        return
    vraie = ast.unparse(e)
    k = 1 if h64(f"{chemin}:{ligne}:{site}:{vraie}") % 2 else -1
    try:
        mutee = decaler_borne(vraie, k)
    except (SyntaxError, ValueError):
        return
    ev["30"].append(({"site": site, "borne mutée": mutee, "ligne": ligne}, vraie))


def _paires_d_unites(n: ast.AST):
    """Les paires (nom qui porte l'unité, autre côté, sorte) du cas 28. Exemple : `delai_ms + attente` → ("delai_ms", attente, "+") ;
    `f(timeout_s=t)` → ("timeout_s", t, "argument") ; `duree_ms = x` → ("duree_ms", x, "=")."""
    if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
        for a, b in ((n.left, n.right), (n.right, n.left)):
            na = nom_pointe(a)
            if na is not None and unite_du_nom(na) and _operande_simple(b) is not None:
                yield na, b, "+-"
                return
    elif isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
        for a, b in ((n.left, n.comparators[0]), (n.comparators[0], n.left)):
            na = nom_pointe(a)
            if na is not None and unite_du_nom(na) and _operande_simple(b) is not None:
                yield na, b, "<>"
                return
    elif isinstance(n, ast.keyword) and n.arg and unite_du_nom(n.arg):
        yield n.arg, n.value, "argument"
    elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
            and unite_du_nom(n.targets[0].id):
        yield n.targets[0].id, n.value, "="


def _operande_simple(e: ast.AST) -> str | None:
    """Le texte d'un opérande que le tuteur 28 sait proposer : un nom, `self.x`, ou l'un d'eux multiplié / divisé par un nombre.
    Exemple : `attente_s * 1000` → "attente_s * 1000" ; `f(x)` → None."""
    if nom_pointe(e) is not None and (isinstance(e, ast.Name) or (isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name)
                                                                  and e.value.id == "self")):
        return ast.unparse(e)
    if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Mult, ast.Div)) and isinstance(e.right, ast.Constant) \
            and isinstance(e.right.value, (int, float)) and _operande_simple(e.left) is not None:
        return ast.unparse(e)
    return None


def producteur_de_path(e: ast.AST, types_path: dict[str, str]) -> str | None:
    """Si l'expression produit un `Path`, le nom de sa production ; sinon None (cas 37). Exemple : `Path(x)` → "Path()" ;
    `racine / "a"` (racine de type Path) → "/" ; `p.parent` → ".parent" ; `os.path.join(a, b)` → None."""
    if isinstance(e, ast.Call):
        c = appele(e)
        if c in PRODUCTEURS_DE_PATH:
            return dernier(c) + "()"
        if isinstance(e.func, ast.Attribute) and e.func.attr in METHODES_QUI_RENDENT_PATH and isinstance(e.func.value, ast.Name) \
                and e.func.value.id in types_path:
            return "." + e.func.attr + "()"
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div) and isinstance(e.left, ast.Name) and e.left.id in types_path:
        return "/"
    if isinstance(e, ast.Attribute) and e.attr == "parent" and isinstance(e.value, ast.Name) and e.value.id in types_path:
        return ".parent"
    return None


# ═══════════════════════════════ les comptes du train ═══════════════════════════════


def cles_de_contexte(tuteur: str, contexte: dict) -> list[tuple]:
    """Les clés sous lesquelles un événement est compté, de la plus précise à la plus générale (le repli). Le tuteur relit les mêmes.
    Exemple (cas 7) : {"appelé": "self.open", "place": "#1"} → [("appel", "self.open", "#1"), ("dernier", "open", "#1"),
    ("place", "#1")]."""
    c = contexte
    if tuteur == "7":
        cles = [("appel", c["appelé"], c["place"]), ("dernier", dernier(c["appelé"]), c["place"])]
        if not c["place"].startswith("#"):
            cles.append(("mot-clé", c["place"]))
        return cles
    if tuteur == "10a":
        return [("appel", c["appelé"]), ("dernier", dernier(c["appelé"]))]
    if tuteur == "21":
        return [("annotation", c["annotation"]), ("tout",)]
    if tuteur == "24b":
        base = dernier(c["base"]) if c.get("base") else None
        return [("gabarit+base", c["gabarit"], base), ("base", base), ("gabarit", c["gabarit"])]
    if tuteur == "29":
        return [("deux", c["gauche"], c["droite"]), ("droite", c["droite"]), ("tout",)]
    if tuteur == "30":
        return [("site+forme", c["site"], forme_normale_de_borne_texte(c["borne mutée"])), ("site", c["site"])]
    if tuteur == "36":
        return [("tout",)]
    if tuteur == "37":
        return [("producteur", c["producteur"]), ("tout",)]
    return []


def forme_normale_de_borne_texte(texte: str) -> str:
    try:
        return forme_normale_de_borne(ast.parse(texte, mode="eval").body)
    except (SyntaxError, ValueError):
        return "?"


class Comptes:
    """Les comptes du train, par tuteur, par clé de contexte : `self.t[tuteur][clé]` est un `Counter` attendu → nombre.

    À quoi ça sert : les scores « comptes » de tous les tuteurs de ce groupe.
    Exemple : `comptes.t["7"][("appel", "open", "#1")]` → Counter({"'r'": 812, "'w'": 640, "'rb'": 233, …}).
    Ce qu'elle fait : `ajouter(événements)` compte un fichier de train ; `fusionner` additionne deux comptes (un par base) ; `elaguer`
    garde les 64 valeurs les plus fréquentes par clé pour tenir en mémoire. Les cas 10 b, 24 a, 26, 30 (formes), 36 b ont des comptes
    particuliers rangés sous des noms à eux (`"10b-préfixe"`, `"24a-gabarit"`, `"26-appel"`, …).
    """

    def __init__(self):
        self.t: dict[str, dict[tuple, Counter]] = defaultdict(lambda: defaultdict(Counter))

    def compter(self, tuteur: str, cle: tuple, valeur, n: int = 1) -> None:
        self.t[tuteur][cle][valeur] += n

    def lire(self, tuteur: str, cle: tuple) -> Counter:
        d = self.t.get(tuteur)
        return d.get(cle, Counter()) if d is not None else Counter()

    def ajouter(self, evenements: dict[str, list]) -> None:
        for tuteur, liste in evenements.items():
            for contexte, attendu in liste:
                for cle in cles_de_contexte(tuteur, contexte):
                    self.compter(tuteur, cle, attendu)
                if tuteur == "10b":
                    morceaux = attendu.lstrip("_").split("_")
                    self.compter("10b-préfixe", ("préfixe",), morceaux[0] + "_" if len(morceaux) > 1 else "⟨aucun⟩")
                    mots = set(contexte["mots du corps"]) | set(contexte["paramètres"])
                    self.compter("10b-mot", ("dans le corps",), any(m in mots for m in morceaux[1:] or morceaux))
                elif tuteur == "24a":
                    gab, _ = gabarit_d_iterable(ast.parse(attendu, mode="eval").body)
                    self.compter("24a-gabarit", ("tout",), gab)
                elif tuteur == "26":
                    for exc in set(attendu):
                        self.compter("26-exception", ("tout",), exc)
                        for appel in set(contexte["appels"]):
                            self.compter("26", ("appel", appel), exc)
                            self.compter("26", ("dernier", dernier(appel)), exc)
                    for appel in set(contexte["appels"]):
                        self.compter("26-appel", ("appel", appel), "n")
                        self.compter("26-appel", ("dernier", dernier(appel)), "n")
                elif tuteur == "32":
                    self.compter("32", ("sorte", _sorte_de_valeur(contexte["valeur"])), "nom" if attendu != "⟨littéral⟩"
                                 else "⟨littéral⟩")
                elif tuteur == "36":
                    majorite = max(contexte["styles du fichier"].items(), key=lambda kv: (kv[1], kv[0]))[0] \
                        if contexte["styles du fichier"] else "⟨aucun⟩"
                    self.compter("36-majorité", ("majorité", majorite), attendu)

    def fusionner(self, autre: "Comptes") -> None:
        for tuteur, d in autre.t.items():
            for cle, c in d.items():
                self.t[tuteur][cle].update(c)

    def elaguer(self, garder: int = 64) -> None:
        for d in self.t.values():
            for cle in list(d):
                if len(d[cle]) > garder:
                    d[cle] = Counter(dict(d[cle].most_common(garder)))

    def en_dict(self) -> dict:
        return {t: dict(d) for t, d in self.t.items()}

    @classmethod
    def depuis_dict(cls, d: dict) -> "Comptes":
        c = cls()
        for t, dd in d.items():
            for cle, cnt in dd.items():
                c.t[t][cle] = cnt
        return c


def _sorte_de_valeur(valeur: str) -> str:
    """Exemple : "512" → "int" ; "'utf-8'" → "str" ; "0.5" → "float"."""
    try:
        return type(ast.literal_eval(valeur)).__name__
    except (ValueError, SyntaxError):
        return "?"


def repli(comptes: Comptes, tuteur: str, contexte: dict, poids: tuple = (1.0, 0.3, 0.1, 0.03)) -> Counter:
    """Les comptes d'un contexte, du plus précis au plus général, chaque niveau normalisé puis pondéré (un repli à la Katz, simple).
    Exemple : cas 7, `self.open` jamais vu, `open` vu : les valeurs viennent de la clé ("dernier", "open", "#1") au poids 0,3.
    Ce qu'elle fait : rend valeur → score dans [0, somme des poids] ; un niveau vide ne compte pas."""
    score: Counter = Counter()
    for w, cle in zip(poids, cles_de_contexte(tuteur, contexte)):
        c = comptes.lire(tuteur, cle)
        total = sum(c.values())
        if total:
            for v, n in c.items():
                score[v] += w * n / total
    return score


def options_triees(score: dict, source: str, limite: int | None = None) -> list[Option]:
    """Les options rangées par score décroissant (puis par valeur, pour un ordre stable)."""
    rangees = sorted(score.items(), key=lambda kv: (-kv[1], str(kv[0])))
    if limite is not None:
        rangees = rangees[:limite]
    return [Option(v, float(s), source) for v, s in rangees]


# ═══════════════════════════════ les tuteurs ═══════════════════════════════


def tuteur_litteral(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 7 : le littéral à une place d'appel.

    À quoi ça sert : `open(p, ⟨?⟩)` → "'r'", "'w'", "'rb'" ; `json.dumps(x, indent=⟨?⟩)` → "2", "4" ; `encoding=⟨?⟩` → "'utf-8'".
    Exemple : tuteur_litteral({"appelé": "open", "place": "#1", "littéraux du fichier": {"'w'": 2}}, comptes)
    → [Option("'r'", 0.53, "comptes"), Option("'w'", 0.47, "comptes"), …].
    Ce qu'elle fait : les comptes du train à cette place (appel exact, puis son dernier nom, puis le mot-clé seul) ; puis, au rang
    suivant, les littéraux du fichier (le témoin), rangés par fréquence dans le fichier. La liste est bornée à 40.
    """
    score = repli(comptes, "7", contexte)
    sortie = {v: 10.0 + s for v, s in score.items()}
    fichier = contexte.get("littéraux du fichier", {})
    total = sum(fichier.values()) or 1
    for v, n in fichier.items():
        sortie[v] = max(sortie.get(v, 0.0), n / total)
        if v in score:
            sortie[v] += n / total
    return options_triees(sortie, "comptes", 40)


def temoin_litteral(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 7 : ce que le pilote voit sans tuteur — les littéraux du fichier (≤ 48), rangés par fréquence dans le fichier."""
    return options_triees(contexte.get("littéraux du fichier", {}), "état")


def decouper_identifiant(nom: str) -> list[str]:
    """Les mots d'un identifiant. Exemple : "charger_base" → ["charger", "base"] ; "getConfigFile" → ["get", "config", "file"] ;
    "HTTPServer" → ["http", "server"]."""
    morceaux = []
    for p in nom.strip("_").split("_"):
        morceaux += [m.lower() for m in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|[A-Z]+|\d+", p)]
    return [m for m in morceaux if m]


def tuteur_nom_de_variable(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 10 a : le nom de la variable qui reçoit le résultat d'un appel, à sa première liaison.

    Exemple : `⟨?⟩ = re.match(motif, ligne)` → [Option("m", …), Option("match", …), Option("mo", …)] ;
    `⟨?⟩ = charger_config(chemin)` → "config" (mot de l'appel, sans le verbe).
    Ce qu'elle fait : les comptes du train (appel exact, puis dernier nom) ; puis les noms dérivés de l'appel (son dernier nom en minuscules,
    en serpent, sans le verbe de tête `get_`, `load_`, `charger_`…, son initiale). Liste bornée à 30.
    """
    score = Counter({v: 10.0 + s for v, s in repli(comptes, "10a", contexte).items()})
    for v, s in _noms_derives_de_l_appel(contexte["appelé"]).items():
        score[v] = max(score.get(v, 0.0), s) + (1.0 if v in score else 0.0)
    return options_triees(score, "comptes", 30)


VERBES_DE_TETE = {"get", "load", "read", "make", "create", "build", "new", "fetch", "find", "compute", "parse", "open", "init",
                  "charger", "lire", "creer", "construire", "calculer", "trouver", "obtenir", "faire", "extraire", "to", "as"}


def _noms_derives_de_l_appel(appelé: str) -> dict[str, float]:
    d = dernier(appelé).lstrip("?.")
    mots = decouper_identifiant(d)
    sortie: dict[str, float] = {}
    if not mots:
        return sortie
    serpent = "_".join(mots)
    sortie[serpent] = 0.5
    sans_verbe = mots[1:] if mots[0] in VERBES_DE_TETE and len(mots) > 1 else mots
    sortie["_".join(sans_verbe)] = 0.6
    sortie[sans_verbe[-1]] = 0.4
    sortie[mots[0][0]] = 0.2
    sortie[d.lower()] = max(sortie.get(d.lower(), 0), 0.3)
    return {k: v for k, v in sortie.items() if k.isidentifier() and not keyword.iskeyword(k)}


MOTS_VIDES = {"the", "a", "an", "of", "to", "and", "or", "for", "in", "on", "is", "be", "this", "that", "with", "if", "it", "as",
              "by", "from", "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "à", "au", "aux", "pour", "par",
              "sur", "dans", "qui", "que", "est", "self", "cls", "return", "returns"}


def tuteur_nom_de_fonction(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 10 b : le nom d'une fonction neuve, par les conventions du fichier et les mots de son corps.

    À quoi ça sert : les fonctions `charger_base`, `charger_jeu` du fichier → une nouvelle fonction qui lit un modèle s'appelle
    `charger_modele` ; dans un fichier de test, `test_<fonction appelée>`.
    Exemple : sœurs ["charger_base", "charger_jeu"], corps {"modele": 3, "torch": 1} → [Option("charger_modele", …), …].
    Ce qu'elle fait : les préfixes = premier mot + `_` des sœurs (comptés), plus `test_` dans un fichier de test, plus le préfixe vide ;
    les mots = mots du corps, des paramètres et de la première ligne de la docstring, sans les mots vides ; les candidats = préfixe + mot,
    préfixe + deux mots qui se suivent dans la docstring, et les identifiants du corps (pour `test_<f>`). Score = part du préfixe chez
    les sœurs × poids du mot. Liste bornée à 50.
    """
    prefixes = Counter()
    for s in contexte["sœurs"]:
        if s.startswith("__") and s.endswith("__"):
            continue                       # `__init__`, `__repr__` : pas une convention de nommage du fichier
        prive = "_" if s.startswith("_") else ""
        m = s.lstrip("_").split("_")
        prefixes[prive + (m[0] + "_" if len(m) > 1 else "")] += 1
    if contexte.get("fichier de test"):
        prefixes["test_"] += 3
    prefixes[""] += 0.5
    total_p = sum(prefixes.values())
    mots = Counter()
    for m, n in contexte["mots du corps"].items():
        for x in decouper_identifiant(m):
            if x not in MOTS_VIDES and len(x) > 1:
                mots[x] += n
    for p in contexte["paramètres"]:
        for x in decouper_identifiant(p):
            if x not in MOTS_VIDES and len(x) > 1:
                mots[x] += 2
    doc = [x for x in re.findall(r"[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]*", contexte.get("docstring", "").lower())]
    doc_utiles = [x for x in doc if x not in MOTS_VIDES and len(x) > 1]
    for i, x in enumerate(doc_utiles[:8]):
        mots[x] += 4 - i * 0.4
    total_m = sum(mots.values()) or 1
    score: Counter = Counter()
    for p, np_ in prefixes.most_common(6):
        for m, nm in mots.most_common(25):
            if p.rstrip("_").endswith(m) or not (p + m).isidentifier():
                continue
            score[p + m] = max(score[p + m], (np_ / total_p) * (nm / total_m))
        for a, b in zip(doc_utiles[:6], doc_utiles[1:7]):
            if (p + a + "_" + b).isidentifier():
                score[p + a + "_" + b] = max(score[p + a + "_" + b], (np_ / total_p) * 0.5 * (mots[a] + mots[b]) / total_m)
    for m, n in contexte["mots du corps"].items():
        if contexte.get("fichier de test") and m.isidentifier():
            score["test_" + m] = max(score["test_" + m], 0.5 * n / total_m)
    return options_triees(score, "comptes", 50)


def temoin_nom_de_fonction(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 10 b : les identifiants du corps tels quels, par fréquence (sans convention de nommage)."""
    return options_triees(contexte["mots du corps"], "état", 50)


FORMES_DE_RETOUR = ("comparaison", "non", "et/ou", "constante:True", "constante:False", "constante:None", "littéral:int",
                    "littéral:float", "littéral:str", "littéral:bytes", "f-chaîne", "liste", "dict", "ensemble", "n-uplet",
                    "générateur", "lambda", "appel", "nom", "attribut", "indice", "si-sinon", "await", "binop:Add", "binop:Sub",
                    "binop:Mult", "binop:Div", "binop:Mod", "binop:BitOr", "unaire", "autre") + \
    tuple("appel:" + n for n in NATIFS_TYPES) + tuple("méthode:" + m for m in ("join", "format", "strip", "lower", "upper",
                                                                                  "replace", "startswith", "endswith", "get",
                                                                                  "copy", "items", "keys"))


def tuteur_forme_de_retour(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 21 : le type de retour déclaré impose la forme de l'expression rendue.

    Exemple : `-> bool` → [Option("comparaison", …), Option("appel", …), Option("nom", …), Option("constante:False", …),
    Option("appel:isinstance", …), Option("non", …), …] ; "f-chaîne", "liste", "littéral:str" sortent de la liste (règle exacte
    `forme_permise`).
    Ce qu'elle fait : (1) exact : ne garde que les formes qui peuvent produire une valeur du type annoncé ; (2) compte : rang par les
    comptes du train pour cette annotation, puis toutes annotations confondues.
    """
    ann = contexte["annotation"]
    score = repli(comptes, "21", contexte, poids=(1.0, 0.05))
    sortie = {f: score.get(f, 0.0) for f in set(FORMES_DE_RETOUR) | set(score) if forme_permise(ann, f)}
    return options_triees(sortie, "types")


def temoin_forme_de_retour(contexte: dict, comptes: Comptes) -> list[Option]:
    """Le témoin du cas 21 : toutes les formes, rangées par leur fréquence toutes annotations confondues (sans le type)."""
    tout = comptes.lire("21", ("tout",))
    return options_triees({f: tout.get(f, 0) for f in set(FORMES_DE_RETOUR) | set(tout)}, "comptes")


def tuteur_iterable(contexte: dict, comptes: Comptes, limite: int = 60) -> list[Option]:
    """Cas 24 a : l'itérable d'un `for`, parmi les collections visibles enveloppées des gabarits attestés.

    Exemple : visibles {"lignes": 1, "chemin": 3, "self.items": 5} → [Option("lignes", …), Option("enumerate(lignes)", …),
    Option("self.items", …), Option("range(len(lignes))", …), …].
    Ce qu'elle fait : (1) exact : seuls les noms visibles au site (paramètres, noms liés ou lus dans la fonction, `self.x` lus) ;
    (2) compte : chaque nom × les 12 gabarits les plus fréquents du train (`{n}`, `{n}.items()`, `enumerate({n})`…) ; score = part du
    gabarit × proximité du nom (1 / (1 + distance en lignes)) × bonus pluriel (×2 si le nom finit par « s »).
    """
    gabarits = comptes.lire("24a-gabarit", ("tout",))
    total = sum(gabarits.values()) or 1
    gabs = [(g, n / total) for g, n in gabarits.most_common(13) if g != "⟨autre⟩"][:12] or [("{n}", 1.0)]
    score = {}
    for nom, d in contexte["visibles"].items():
        if nom in NATIFS or keyword.iskeyword(nom):
            continue
        proche = 1.0 / (1.0 + max(d, 0)) if d < 1000 else 0.2 / (1.0 + d - 1000)
        pluriel = 2.0 if dernier(nom).endswith("s") else 1.0
        for g, part in gabs:
            score[g.replace("{n}", nom)] = part * proche * pluriel
    return options_triees(score, "comptes", limite)


def temoin_iterable(contexte: dict, comptes: Comptes) -> list[Option]:
    """Le témoin du cas 24 a : les noms visibles seuls, par ordre alphabétique (sans gabarit ni proximité)."""
    return [Option(n, 0.0, "état") for n in sorted(contexte["visibles"]) if n not in NATIFS]


def tuteur_variable_de_boucle(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 24 b : le nom de la variable de boucle, l'itérable connu.

    Exemple : `for ⟨?⟩ in fichiers` → [Option("fichier", …), Option("f", …)] ; `for ⟨?⟩ in d.items()` → [Option("k, v", …),
    Option("key, value", …)] ; `for ⟨?⟩ in range(n)` → [Option("i", …), …].
    Ce qu'elle fait : les comptes du train (gabarit + dernier nom de la base, puis le nom seul, puis le gabarit seul) ; plus les
    singuliers du nom de base (`singulier`), mis dans le gabarit (`enumerate` → "(i, <singulier>)" ; `.items()` n'est pas inventé :
    seuls les comptes le donnent), placés au-dessus du repli « gabarit seul ». Liste bornée à 30.
    """
    score = Counter({v: 10.0 + s for v, s in repli(comptes, "24b", contexte, poids=(1.0, 0.4, 0.15)).items()})
    base = contexte.get("base")
    if base:
        for s in singulier(dernier(base)):
            v = s if contexte["gabarit"] in ("{n}", "sorted({n})", "reversed({n})", "set({n})", "list({n})") else \
                f"(i, {s})" if contexte["gabarit"] == "enumerate({n})" else None
            if v is not None:
                # au-dessus du repli « gabarit seul » (≤ 10,15), sous les comptes propres au nom de base quand ils sont nets
                score[v] = max(score.get(v, 0.0), 10.0) + 0.3
    return options_triees(score, "comptes", 30)


def tuteur_exceptions(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 26 : les exceptions qu'un `try` attrape, selon les appels de son corps.

    Exemple : corps qui appelle `int` et `json.loads` → [Option("ValueError", …), Option("json.JSONDecodeError", …), …] ; pas `KeyError`.
    Ce qu'elle fait : (1) exact : une exception native, un nom du fichier, ou `module.X` dont `module` est un nom du fichier ; (2) compte :
    pour chaque appel du corps, P(exception | appel) au train (appel exact, sinon son dernier nom au poids 0,3), sommées sur les
    appels ; ajout d'un petit a priori (fréquence de l'exception tous appels confondus, × 0,05). Liste bornée à 40.
    """
    noms = set(contexte["noms du fichier"])
    score: Counter = Counter()
    for appel in dict.fromkeys(contexte["appels"]):
        for sorte, cle, w in (("appel", appel, 1.0), ("dernier", dernier(appel), 0.3)):
            n = comptes.lire("26-appel", (sorte, cle)).get("n", 0)
            if n:
                for exc, k in comptes.lire("26", (sorte, cle)).items():
                    score[exc] += w * k / n
    a_priori = comptes.lire("26-exception", ("tout",))
    total = sum(a_priori.values()) or 1
    for exc, k in a_priori.most_common(200):
        score[exc] += 0.05 * k / total
    sortie = {e: s for e, s in score.items() if exception_visible(e, noms)}
    return options_triees(sortie, "comptes", 40)


def exception_visible(exc: str, noms_du_fichier: set[str]) -> bool:
    """Règle exacte du cas 26 : peut-on écrire ce nom d'exception dans ce fichier ? Exemple : "ValueError" → oui ;
    "json.JSONDecodeError" → oui si `json` est importé ; "requests.HTTPError" sans import de `requests` → non."""
    if exc == "⟨except nu⟩":
        return True
    tete = exc.split(".", 1)[0]
    if "." not in exc:
        return exc in EXCEPTIONS_NATIVES or exc in noms_du_fichier
    return tete in noms_du_fichier


def temoin_exceptions(contexte: dict, comptes: Comptes) -> list[Option]:
    """Le témoin du cas 26 : toutes les exceptions visibles (règle exacte), rangées par fréquence globale, sans regarder les appels."""
    noms = set(contexte["noms du fichier"])
    a_priori = comptes.lire("26-exception", ("tout",))
    sortie = {e: float(k) for e, k in a_priori.items() if exception_visible(e, noms)}
    for e in EXCEPTIONS_NATIVES:
        sortie.setdefault(e, 0.0)
    for n in noms:
        if n.endswith(("Error", "Exception", "Warning")):
            sortie.setdefault(n, 0.0)
    return options_triees(sortie, "comptes")


def tuteur_unites(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Cas 28 : à côté d'un nom qui porte une unité, les noms visibles rangés par accord d'unité ; une unité de même dimension mais
    différente est proposée AVEC sa conversion.

    Exemple : `delai_ms + ⟨?⟩`, visibles {"attente_s": 2, "n": 1, "delai_ms": 4} → [Option("attente_s * 1000", …), Option("n", …), …].
    Ce qu'elle fait : (1) exact : même unité → le nom tel quel, rang 1 ; même dimension → le nom converti (`conversion`), rang 1 aussi ;
    sans unité → rang 2 ; autre dimension → sort de la liste ; (2) dans un rang, la proximité (1 / (1 + distance en lignes)).
    """
    u = contexte["unité"]
    dim = UNITES[u][0]
    score = {}
    for nom, d in contexte["visibles"].items():
        if nom in NATIFS or keyword.iskeyword(nom):
            continue
        proche = 1.0 / (1.0 + d) if d < 1000 else 0.01 / (1.0 + d - 1000)
        v = unite_du_nom(nom)
        if v is None:
            score[nom] = 1.0 + proche
        elif UNITES[v][0] != dim:
            continue
        else:
            conv = conversion(v, u)
            score[nom if not conv else f"{nom} {conv}"] = 3.0 + proche
    return options_triees(score, "types")


def temoin_unites(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 28 : les mêmes noms visibles, rangés par proximité seule, sans lire les unités ni proposer de conversion."""
    score = {}
    for nom, d in contexte["visibles"].items():
        if nom in NATIFS or keyword.iskeyword(nom):
            continue
        score[nom] = 1.0 / (1.0 + d) if d < 1000 else 0.01 / (1.0 + d - 1000)
    return options_triees(score, "état")


def tuteur_operateur(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 29 : l'opérateur de comparaison selon la forme des deux côtés.

    Exemple : `x ⟨op⟩ None` → [Option("is", …), Option("is not", …), Option("==", …), Option("!=", …)] ; `len(x) ⟨op⟩ 0` → "==", ">",
    "!=", … sans `is`.
    Ce qu'elle fait : (1) exact : `operateurs_permis` (`is` à un littéral refusé par Python ; à `None`, `is` / `is not` d'abord, `==` /
    `!=` divisés par 10) ; (2) compte : les comptes du train (deux côtés, puis le côté droit, puis tout).
    """
    g, d = contexte["gauche"], contexte["droite"]
    permis = operateurs_permis(g, d)
    score = repli(comptes, "29", contexte, poids=(1.0, 0.3, 0.05))
    sortie = {o: score.get(o, 0.0) for o in permis}
    if "None" in (g, d):
        for o in ("==", "!="):
            if o in sortie:
                sortie[o] /= 10
    return options_triees(sortie, "comptes")


def temoin_operateur(contexte: dict, comptes: Comptes) -> list[Option]:
    """Le témoin du cas 29 : les dix opérateurs, rangés par fréquence globale (ni règle ni forme)."""
    tout = comptes.lire("29", ("tout",))
    return options_triees({o: tout.get(o, 0) for o in TOUS_LES_OPERATEURS}, "comptes")


def tuteur_borne(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 30 : les variantes d'une borne d'indice, pour réparer une erreur d'un cran.

    Exemple : borne mutée `len(x) - 1` à la fin de `range` → [Option("len(x)", …), Option("len(x) - 1", …), Option("len(x) - 2", …)] ;
    les comptes du train disent que `range(..., len(N))` est bien plus fréquent que `len(N) - 1` et `len(N) - 2`.
    Ce qu'elle fait : (1) exact : la liste est {borne − 1, borne, borne + 1} (et, pour une tranche, la borne omise) ; (2) compte : chaque
    variante rangée par la fréquence au train de sa forme normale (`forme_normale_de_borne`) à ce site (range:début, range:arrêt,
    indice, tranche:début, tranche:fin).
    """
    m = contexte["borne mutée"]
    variantes = [m]
    for k in (-1, 1):
        try:
            variantes.append(decaler_borne(m, k))
        except (SyntaxError, ValueError):
            pass
    formes = comptes.lire("30", ("site", contexte["site"]))
    total = sum(formes.values()) or 1
    sortie = {}
    for v in dict.fromkeys(variantes):
        sortie[v] = (formes.get(forme_normale_de_borne_texte(v), 0) + 0.5) / total
    return options_triees(sortie, "comptes")


def temoin_borne(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 30 : les mêmes trois variantes, dans un ordre fixe (−1, +1, telle quelle), sans compte."""
    m = contexte["borne mutée"]
    vs = []
    for k in (-1, 1):
        try:
            vs.append(decaler_borne(m, k))
        except (SyntaxError, ValueError):
            pass
    vs.append(m)
    return [Option(v, float(-i), "état") for i, v in enumerate(dict.fromkeys(vs))]


def tuteur_constante(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 32 : à un littéral égal à la valeur d'une constante du module, proposer le nom de la constante ; ou garder le littéral.

    Exemple : `TAILLE_LOT = 512` en tête de module, `⟨512⟩` dans une fonction → [Option("TAILLE_LOT", …), Option("⟨littéral⟩", …)].
    Ce qu'elle fait : (1) exact : seules les constantes du module dont la valeur est ÉGALE ; (2) compte : dans le fichier hors du site,
    combien de fois chaque constante est écrite par son nom et combien de fois la valeur est écrite en littéral ; a priori du train par
    sorte de valeur (entier, chaîne…) : part des sites écrits par le nom.
    """
    v = contexte["valeur"]
    usages = contexte["usages dans le fichier"]
    a_priori = comptes.lire("32", ("sorte", _sorte_de_valeur(v)))
    total = sum(a_priori.values()) or 1
    p_nom = (a_priori.get("nom", 0) + 1) / (total + 2)
    sortie = {}
    egales = [k for k, x in contexte["constantes"].items() if x == v]
    for k in egales:
        sortie[k] = usages.get(k, 0) + p_nom / len(egales)
    sortie["⟨littéral⟩"] = usages.get("⟨littéral⟩", 0) + (1 - p_nom)
    return options_triees(sortie, "comptes")


def temoin_constante(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 32 : garder le littéral d'abord, puis toutes les constantes du module (sans comparer leur valeur)."""
    return [Option("⟨littéral⟩", 1.0, "état")] + [Option(k, 0.0, "état") for k in sorted(contexte["constantes"])]


def tuteur_style_de_format(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 36 : le style de mise en forme d'une chaîne (f-chaîne, `%`, `.format`, `+`), celui du fichier d'abord.

    Exemple : un fichier qui a 12 `%` et 1 f-chaîne → [Option("%", …), Option("f", …), Option("format", …), Option("+", …)].
    Ce qu'elle fait : score = part du style dans le fichier hors du site + 0,1 × part au train (toutes les mises en forme du corpus).
    """
    fichier = contexte["styles du fichier"]
    total_f = sum(fichier.values())
    tout = comptes.lire("36", ("tout",))
    total = sum(tout.values()) or 1
    return options_triees({s: (fichier.get(s, 0) / total_f if total_f else 0) + 0.1 * tout.get(s, 0) / total for s in STYLES}, "comptes")


def temoin_style_de_format(contexte: dict, comptes: Comptes) -> list[Option]:
    """Le témoin du cas 36 : les quatre styles par fréquence au train, sans regarder le fichier."""
    tout = comptes.lire("36", ("tout",))
    return options_triees({s: tout.get(s, 0) for s in STYLES}, "comptes")


def tuteur_champ_de_format(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Cas 36 b : le nom d'un champ `{x}` d'une f-chaîne, parmi les noms visibles, le plus récent d'abord.
    Exemple : `f"{⟨?⟩} lignes"` après `n = len(lignes)` → [Option("n", 1.0, "état"), Option("lignes", 0.5, "état"), …]."""
    return temoin_unites({"visibles": contexte["visibles"]})


def temoin_champ_de_format(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 36 b : les noms visibles par ordre alphabétique."""
    return [Option(n, 0.0, "état") for n in sorted(contexte["visibles"]) if n not in NATIFS]


def tuteur_chemin(contexte: dict, comptes: Comptes) -> list[Option]:
    """Cas 37 : sur une variable de type `Path`, l'attribut ou l'opérateur suivant.

    Exemple : `p = Path(x)` puis `p.⟨?⟩` → [Option("exists", …), Option("open", …), Option("/", …), Option("name", …), …].
    Ce qu'elle fait : (1) exact : seulement les membres publics de `pathlib.Path` et l'opérateur `/` ; (2) compte : comptes du train
    sachant comment la variable a été produite (`Path()`, `/`, `.parent`, paramètre annoté), puis tous producteurs confondus.
    """
    score = repli(comptes, "37", contexte, poids=(1.0, 0.3))
    return options_triees({m: score.get(m, 0.0) for m in MEMBRES_PATH}, "types")


def temoin_chemin(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 37 : les membres publics de `Path`, par ordre alphabétique (le type seul, sans compte)."""
    return [Option(m, 0.0, "types") for m in MEMBRES_PATH]


# ═══════════════════════════════ cas 6 : quelle variable dans quel argument (trous de P3) ═══════════════════════════════

ORIGINES_DE_PORTEE = ("portée",)
RE_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def contexte_de_feuille(trou: dict, i: int, j: int, avec_feuilles_avant: bool = True, analyse: "AnalyseDuTrou | None" = None) -> dict:
    """Le contexte du tuteur 6 pour la feuille j du nœud i de la cible d'un trou de P3, au squelette du corrigé.

    À quoi ça sert : rejouer, sans réseau, la décision « quelle définition visible va à cette feuille » mesurée par F4 (62,6 % au réseau
    g2m, plafond 97,2 %).
    Exemple : trou `print(⟨TROU⟩(text))`, feuille `nom` du nœud `nom@objet` → {"sorte": "référence", "rôle": "objet", "type": "nom",
    "type du parent": "attribut", "attribut du parent": "join", "analyse": <AnalyseDuTrou>, …}.
    Ce qu'elle fait : relève le rôle et le type du nœud, ceux de son parent dans la cible (ou le site du trou pour la racine), l'appel qui
    l'entoure et la place d'argument ; avec `avec_feuilles_avant`, les valeurs des feuilles écrites avant elle (ordre préfixe de la
    cible) — ce que le pilote aurait déjà choisi ; sans, seulement le squelette (types et rôles). `analyse` : l'analyse partagée par
    toutes les feuilles du trou (la fonction et le fichier hors du trou).
    """
    cible = trou["cible"]
    noeud = cible[i]
    feuille = noeud["feuilles"][j]
    parent_de = {}
    for k, n in enumerate(cible):
        for e in n["enfants"]:
            parent_de[e] = k
    p = parent_de.get(i)
    if p is None:
        type_parent, role_parent, attr_parent = trou["trou"]["type_parent"], trou["trou"]["rôle"], None
    else:
        type_parent = cible[p]["type"]
        role_parent = cible[p]["rôle"]
        attr_parent = next((f["valeur"] for f in cible[p]["feuilles"] if f["clé"] == "nom"), None) \
            if cible[p]["type"] == "attribut" else None
    avant = []
    if avec_feuilles_avant:
        for k in range(i + 1):
            for jj, f in enumerate(cible[k]["feuilles"]):
                if k < i or jj < j:
                    avant.append((cible[k]["type"], cible[k]["rôle"], f["valeur"]))
    texte = trou["texte_avec_trou"]
    pos = trou["position"]
    appel = None
    if p is None and trou["trou"]["type_parent"] in ("appel", "argument_nommé"):
        appel = _appel_englobant(texte, pos)
    elif p is not None and cible[p]["type"] == "appel" and noeud["rôle"].startswith("argument") and avec_feuilles_avant:
        fonction = next((k for k in cible[p]["enfants"] if cible[k]["rôle"] == "fonction"), None)
        if fonction is not None and fonction < i and cible[fonction]["type"] in ("nom", "attribut"):
            # l'appelé est la feuille du nœud `fonction` lui-même : `isinstance` ; pour `task.__trace__(…)`, l'attribut `__trace__`
            appel = next((f["valeur"] for f in cible[fonction]["feuilles"] if f["clé"] == "nom"), None)
    if analyse is None:
        analyse = AnalyseDuTrou(trou)
    return {"sorte": feuille["sorte"], "clé": feuille["clé"], "type": noeud["type"], "rôle": noeud["rôle"],
            "attributs": noeud.get("attributs", {}), "type du parent": type_parent, "rôle du parent": role_parent,
            "attribut du parent": attr_parent if avec_feuilles_avant else None, "rôle du trou": trou["trou"]["rôle"],
            "texte": texte, "position": pos, "appel": appel, "avant": avant,
            "portée": {"fonction": trou["portée"]["fonction"], "lus": trou["portée"]["lus"],
                       "englobantes": trou["portée"]["englobantes"], "membres": trou["portée"]["membres"]},
            "noms du fichier": trou.get("_noms du fichier", []), "analyse": analyse}


class AnalyseDuTrou:
    """Ce que la fonction et le fichier disent des noms, HORS du trou (rien ne vient de la cible).

    À quoi ça sert : les signes du tuteur 6. Un nom lié (paramètre, affectation, `for`, `as`) et jamais lu ailleurs dans la fonction doit
    être lu quelque part : très souvent dans le trou. Le nom lu juste avant, celui lié juste avant, l'ordre où les noms se suivent
    ailleurs (`task, uuid, args` dans la signature), l'usage de `self.x` dans le fichier.
    Exemple : `def f(task, uuid): r = g(task); return ⟨TROU⟩` → lies = {task, uuid, r}, lus = {task: 1, g: 1} : `uuid` et `r` sont liés
    et jamais lus.
    Ce qu'elle fait : remplace la marque par un nom neutre et analyse la fonction (`ast`) ; à défaut (texte qui ne s'analyse pas),
    relève les identifiants à l'expression régulière. Positions en lignes par rapport à la ligne du trou.
    """

    MARQUE = "__TROU_G2__"

    def __init__(self, trou: dict, texte_du_fichier: str | None = None):
        texte = trou["texte_avec_trou"]
        pos = trou["position"]
        self.ligne_trou = texte.count("\n", 0, pos) + 1
        marque = trou.get("marque", "⟨TROU⟩")
        source = texte.replace(marque, self.MARQUE)
        self.lectures: dict[str, list[int]] = defaultdict(list)      # nom → lignes où il est lu
        self.liaisons: dict[str, list[int]] = defaultdict(list)      # nom → lignes où il est lié
        self.appeles: Counter = Counter()                            # nom → fois où il est appelé `nom(`
        self.suite: Counter = Counter()                              # (nom, nom suivant) dans l'ordre du texte, hors mots-clés
        self.ok = True
        try:
            arbre = ast.parse(source)
        except (SyntaxError, ValueError, RecursionError):
            arbre = None
            self.ok = False
        if arbre is not None:
            for n in ast.walk(arbre):
                if isinstance(n, ast.Name) and n.id != self.MARQUE:
                    (self.liaisons if isinstance(n.ctx, (ast.Store, ast.Del)) else self.lectures)[n.id].append(n.lineno)
                elif isinstance(n, ast.arg):
                    self.liaisons[n.arg].append(n.lineno)
                elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                    self.appeles[n.func.id] += 1
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        self.liaisons[(a.asname or a.name).split(".")[0]].append(n.lineno)
                elif isinstance(n, ast.ExceptHandler) and n.name:
                    self.liaisons[n.name].append(n.lineno)
        else:
            for m in RE_IDENT.finditer(texte):
                if m.start() > 0 and texte[m.start() - 1] == ".":
                    continue
                self.lectures[m.group()].append(texte.count("\n", 0, m.start()) + 1)
        jetons = [(m.group(), m.start()) for m in RE_IDENT.finditer(texte)
                  if not keyword.iskeyword(m.group()) and not (m.start() > 0 and texte[m.start() - 1] == ".")]
        for (a, _), (b, _) in zip(jetons, jetons[1:]):
            self.suite[(a, b)] += 1
        self.avant_trou = next((a for a, s in reversed(jetons) if s < pos), None)
        self.apres_trou = next((a for a, s in jetons if s > pos), None)
        ligne = texte[texte.rfind("\n", 0, pos) + 1: (texte.find("\n", pos) if texte.find("\n", pos) >= 0 else len(texte))]
        self.chaines_de_la_ligne = set(re.findall(r"['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]", ligne))
        self.attributs_lus = Counter(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)", texte))
        self.membres_fichier: Counter = Counter()
        if texte_du_fichier:
            self.membres_fichier = Counter(re.findall(r"\bself\.([A-Za-z_][A-Za-z0-9_]*)", texte_du_fichier))
        self.membres_fonction = Counter(re.findall(r"\bself\.([A-Za-z_][A-Za-z0-9_]*)", texte))

    def traits(self, nom: str) -> dict[str, float]:
        """Les signes d'un nom candidat, chacun dans [0, 1] ou un compte en log."""
        lt = self.ligne_trou
        lus = self.lectures.get(nom, [])
        lies = self.liaisons.get(nom, [])
        lus_avant = [x for x in lus if x <= lt]
        lies_avant = [x for x in lies if x <= lt]
        lus_apres = [x for x in lus if x > lt]
        return {
            "proche": 1.0 / (1.0 + lt - max(lus_avant)) if lus_avant else 0.0,
            "lié proche": 1.0 / (1.0 + lt - max(lies_avant)) if lies_avant else 0.0,
            "après": 1.0 / (1.0 + min(lus_apres) - lt) if lus_apres else 0.0,
            "compte": math.log1p(len(lus)),
            "jamais lu": 1.0 if lies and not lus else 0.0,
            "lié non relu": 1.0 if lies_avant and not [x for x in lus if x >= max(lies_avant)] else 0.0,
            "absent": 1.0 if not lus and not lies else 0.0,
            "appelé": math.log1p(self.appeles.get(nom, 0)),
            "à définir ici": 1.0 if lus_apres and not lies_avant and not [x for x in lus if x <= lt] else 0.0,
            "lié seulement après": 1.0 if lies and not lies_avant else 0.0,
        }


def _appel_englobant(texte: str, pos: int) -> str | None:
    """Le texte de ce qui est appelé autour de la marque. Exemple : `shutil.copy(src, ⟨TROU⟩)` → "shutil.copy"."""
    prof = 0
    k = pos - 1
    while k >= 0:
        c = texte[k]
        if c in ")]}":
            prof += 1
        elif c in "([{":
            if prof == 0:
                if c != "(":
                    return None
                m = re.search(r"([A-Za-z_][A-Za-z0-9_.]*)\s*$", texte[:k])
                return m.group(1) if m else None
            prof -= 1
        k -= 1
    return None


SIGNES_VARIABLE = ("proche", "lié proche", "après", "compte", "jamais lu", "lié non relu", "absent", "appelé", "à définir ici",
                   "lié seulement après", "lié", "suite", "chaîne", "attribut", "self", "ressemblance", "répété", "appelé lui-même",
                   "fonction appelée", "natif appelé", "natif non lu", "cible déjà liée", "a priori", "cible à définir",
                   "membre fonction", "membre fichier", "membre privé")


def signes_des_candidats(contexte: dict, comptes: Comptes | None = None) -> tuple[list[str], list[list[float]], str]:
    """Les candidats du cas 6 et leurs signes, avant tout poids : (noms, matrice candidats × SIGNES_VARIABLE, source).

    À quoi ça sert : le score du tuteur est matrice · poids ; le réglage des poids (sur des trous de train) ne recalcule pas les signes.
    Exemple : feuille `uuid` de `task.run(⟨?⟩)` → noms ["task", "uuid", …], ligne de `uuid` : {"jamais lu": 1, "suite": log 2, …}.
    Ce qu'elle fait : (1) exact, par la sorte de la feuille : une constante → `None`, `True`, `False` ; un attribut de `self` → les
    membres de la classe ; une référence ou une définition → les noms visibles (liés dans la fonction, lus, englobantes, fichier) et,
    pour une référence, les natifs ; (2) pour chaque candidat, les signes lus HORS du trou (`AnalyseDuTrou.traits`) et ceux de la place
    (attribut du parent, mot-clé, appelé, feuille d'avant, a priori compté sur les trous de train).
    """
    sorte = contexte["sorte"]
    portee = contexte["portée"]
    an: AnalyseDuTrou = contexte["analyse"]
    idx = {k: i for i, k in enumerate(SIGNES_VARIABLE)}

    def ligne():
        return [0.0] * len(SIGNES_VARIABLE)
    if sorte == "constante":
        noms = ["None", "True", "False"]
        lignes = []
        a_priori = a_priori_de_feuille(comptes, contexte) if comptes is not None else {}
        for k, v in enumerate(noms):
            l_ = ligne()
            l_[idx["a priori"]] = a_priori.get(v, (3 - k) / 3)
            lignes.append(l_)
        return noms, lignes, "schéma"
    if contexte["type"] == "attribut" and sorte in ("attribut", "définition"):
        noms = list(dict.fromkeys(portee["membres"]))
        lignes = []
        for m in noms:
            l_ = ligne()
            l_[idx["membre fonction"]] = math.log1p(an.membres_fonction.get(m, 0))
            l_[idx["membre fichier"]] = math.log1p(an.membres_fichier.get(m, 0))
            l_[idx["membre privé"]] = 1.0 if m.startswith("_") else 0.0
            lignes.append(l_)
        return noms, lignes, "état"
    noms = list(dict.fromkeys(portee["fonction"] + portee["lus"] + portee["englobantes"] + list(contexte["noms du fichier"])))
    if sorte == "référence":
        noms += [n for n in NATIFS_FREQUENTS if n not in noms]
    deja = [v for (_, _, v) in contexte["avant"]]
    precedent = deja[-1] if deja else an.avant_trou
    attr = contexte.get("attribut du parent")
    mots_cle = _mots_de_place(contexte)
    appel_dernier = dernier(contexte["appel"]) if contexte.get("appel") else None
    a_priori = a_priori_de_feuille(comptes, contexte) if comptes is not None else {}
    est_cible = contexte["type"] == "nom" and contexte["rôle"].startswith("cible")
    lignes = []
    for nom in noms:
        l_ = ligne()
        t = an.traits(nom)
        for k, v in t.items():
            l_[idx[k]] = v
        l_[idx["lié"]] = 1.0 if nom in portee["fonction"] else 0.0
        suite = 0.0
        if precedent and an.suite.get((precedent, nom)):
            suite += math.log1p(an.suite[(precedent, nom)])
        if an.apres_trou and an.suite.get((nom, an.apres_trou)):
            suite += math.log1p(an.suite[(nom, an.apres_trou)])
        l_[idx["suite"]] = suite
        l_[idx["chaîne"]] = 1.0 if nom in an.chaines_de_la_ligne else 0.0
        l_[idx["attribut"]] = 1.0 if attr and an.attributs_lus.get((nom, attr)) else 0.0
        l_[idx["self"]] = 1.0 if attr and nom == "self" and (attr in portee["membres"] or an.membres_fichier.get(attr)) else 0.0
        l_[idx["ressemblance"]] = max((_ressemblance(nom, m) for m in mots_cle), default=0.0)
        l_[idx["répété"]] = 1.0 if deja and nom == deja[-1] else 0.0
        l_[idx["appelé lui-même"]] = 1.0 if appel_dernier and nom == appel_dernier else 0.0
        if contexte["rôle"] == "fonction":
            l_[idx["fonction appelée"]] = t["appelé"]
            l_[idx["natif appelé"]] = 1.0 if nom in NATIFS else 0.0
        elif nom in NATIFS and not an.lectures.get(nom):
            l_[idx["natif non lu"]] = 1.0
        if est_cible:
            l_[idx["cible déjà liée"]] = 1.0 if an.liaisons.get(nom) else 0.0
            l_[idx["cible à définir"]] = t["à définir ici"]
        l_[idx["a priori"]] = a_priori.get(nom, 0.0)
        lignes.append(l_)
    return noms, lignes, "état"


def vecteur_de_poids(poids: dict | None = None) -> list[float]:
    p = POIDS_VARIABLE if poids is None else poids
    return [p.get(k, 0.0) for k in SIGNES_VARIABLE]


def tuteur_variable(contexte: dict, comptes: Comptes | None = None, poids: dict | None = None) -> list[Option]:
    """Cas 6 : quelle définition visible va à cette feuille (une variable dans un argument, l'objet d'un attribut, une cible…).

    À quoi ça sert : le maillon faible de F4 — au squelette du corrigé, le réseau g2m pointe la bonne définition visible pour 62,6 % des
    feuilles « portée » (plafond 97,2 %).
    Exemple : `def trace_task(task, uuid, args, kwargs): … task.__trace__(⟨?⟩, …)` → [Option("uuid", …), Option("args", …), …] :
    `uuid` est un paramètre jamais lu ailleurs et il suit `task` dans la signature.
    Ce qu'elle fait : les candidats et leurs signes (`signes_des_candidats` : d'abord la règle exacte de la sorte de feuille, puis les
    signes lus hors du trou), score = somme pondérée des signes. Les poids (`POIDS_VARIABLE`) sont réglés sur des trous de TRAIN
    (`g2_code_feuilles_banc.regler_poids`) ; l'a priori par rôle est compté sur d'autres trous de train.
    """
    noms, lignes, source = signes_des_candidats(contexte, comptes)
    w = vecteur_de_poids(poids)
    return options_triees({n: sum(a * b for a, b in zip(l_, w)) for n, l_ in zip(noms, lignes)}, source)


def cle_de_feuille(contexte: dict) -> list[tuple]:
    """Les clés des comptes du cas 6 : (rôle sans rang, type du parent), puis le rôle seul. Exemple : rôle `argument#2` d'un `appel`
    → [("rôle", "argument", "appel"), ("rôle", "argument")]."""
    r = contexte["rôle"].split("#")[0]
    return [("rôle", r, contexte["type du parent"]), ("rôle", r)]


def a_priori_de_feuille(comptes: Comptes, contexte: dict) -> dict[str, float]:
    """L'a priori compté sur les trous de train : à ce rôle, quelles valeurs reviennent (`self` comme objet d'un attribut, `isinstance`,
    `len` comme appelés). Rend nom → log(1 + compte) / log(1 + compte du premier), dans [0, 1]."""
    for cle in cle_de_feuille(contexte):
        c = comptes.lire("6", cle)
        if sum(c.values()) >= 50:
            haut = math.log1p(max(c.values()))
            return {v: math.log1p(n) / haut for v, n in c.items()}
    return {}


# Réglés le 2 novembre 2026 sur 3 000 trous de TRAIN de P3 (`g2_code_feuilles_banc.regler_poids`, descente coordonnée sur la couverture
# à 1 : 47,6 % au réglage, 3 tours) ; l'a priori par rôle est compté sur 40 000 autres trous de train.
POIDS_VARIABLE = {"a priori": 0.5, "à définir ici": -1.0, "lié seulement après": -0.5, "proche": -1.0, "lié proche": 2.5, "après": 0.5,
                  "compte": 0.3, "jamais lu": 1.5, "lié non relu": 2.5, "absent": -1.5, "appelé": -1.0, "lié": 0.0, "suite": 0.5,
                  "chaîne": 1.0, "attribut": 7.0, "self": 6.0, "ressemblance": 1.5, "répété": 0.0, "appelé lui-même": -5.0,
                  "fonction appelée": 7.0, "natif appelé": 4.8, "natif non lu": -1.0, "cible déjà liée": 0.0, "cible à définir": 7.0,
                  "membre fonction": 3.0, "membre fichier": 1.0, "membre privé": 0.3}


NATIFS_FREQUENTS = ["len", "isinstance", "str", "int", "list", "dict", "range", "print", "super", "set", "tuple", "getattr",
                    "hasattr", "type", "sorted", "enumerate", "zip", "min", "max", "open", "bool", "float", "any", "all", "sum",
                    "repr", "iter", "next", "map", "setattr", "id", "callable", "abs", "object", "Exception", "ValueError",
                    "TypeError", "KeyError", "NotImplementedError", "RuntimeError", "AttributeError", "IndexError", "OSError",
                    "bytes", "frozenset", "filter", "reversed", "round", "vars", "hash", "format", "issubclass", "chr", "ord",
                    "StopIteration", "property", "staticmethod", "classmethod", "NotImplemented", "Ellipsis", "__name__",
                    "__file__", "AssertionError", "ImportError", "IOError", "UnicodeDecodeError", "slice", "divmod", "pow",
                    "memoryview", "bytearray", "globals", "locals", "compile", "eval", "exec", "input", "dir", "delattr",
                    "complex", "BaseException", "Warning", "DeprecationWarning", "UserWarning", "LookupError", "ZeroDivisionError",
                    "FileNotFoundError", "PermissionError", "TimeoutError", "ConnectionError", "OverflowError", "SystemExit",
                    "KeyboardInterrupt", "GeneratorExit", "StopAsyncIteration", "RecursionError", "UnicodeEncodeError",
                    "UnicodeError", "EOFError", "MemoryError", "NameError", "SyntaxError", "SystemError", "ReferenceError",
                    "BufferError", "ArithmeticError", "FloatingPointError", "ModuleNotFoundError", "UnboundLocalError",
                    "IndentationError", "TabError", "BlockingIOError", "ChildProcessError", "BrokenPipeError",
                    "ConnectionAbortedError", "ConnectionRefusedError", "ConnectionResetError", "FileExistsError",
                    "InterruptedError", "IsADirectoryError", "NotADirectoryError", "ProcessLookupError", "ResourceWarning",
                    "RuntimeWarning", "SyntaxWarning", "FutureWarning", "PendingDeprecationWarning", "ImportWarning",
                    "UnicodeWarning", "BytesWarning", "EncodingWarning", "ascii", "bin", "hex", "oct", "help", "breakpoint",
                    "aiter", "anext", "__import__", "__debug__", "__doc__", "__build_class__", "__loader__", "__spec__",
                    "__package__", "copyright", "credits", "license", "exit", "quit"]


def _mots_de_place(contexte: dict) -> list[str]:
    """Les mots de la place à remplir : le mot-clé d'un argument nommé (dans la cible), le dernier nom de l'appel. Exemple :
    `copy(src, dst=⟨?⟩)` → ["dst", "copy"]."""
    mots = []
    for (t, r, v) in contexte["avant"][-1:]:
        if t == "argument_nommé":
            mots.append(v)
    if contexte.get("appel"):
        mots.append(dernier(contexte["appel"].split()[-1]))
    return [m for m in mots if m]


def _ressemblance(a: str, b: str) -> float:
    """Part des mots de b présents dans a (identifiants découpés), ou préfixe commun ≥ 3 lettres. Exemple : ("destination", "dst") →
    0,5 (préfixe « d » trop court, mais « dst » ⊂ consonnes) ; ("chemin_source", "source") → 1,0."""
    ma, mb = set(decouper_identifiant(a)), set(decouper_identifiant(b))
    if not ma or not mb:
        return 0.0
    commun = len(ma & mb) / len(mb)
    if commun:
        return commun
    al, bl = a.lower(), b.lower()
    k = 0
    while k < min(len(al), len(bl)) and al[k] == bl[k]:
        k += 1
    return 0.5 if k >= 3 else 0.0


def temoin_variable(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Le témoin du cas 6 : les noms que la règle exacte permet, par ordre alphabétique (ce que le masque du pilote offre, sans score)."""
    sorte = contexte["sorte"]
    portee = contexte["portée"]
    if sorte == "constante":
        return [Option(v, 0.0, "schéma") for v in ("False", "None", "True")]
    if contexte["type"] == "attribut" and sorte in ("attribut", "définition"):
        noms = portee["membres"]
    else:
        noms = portee["fonction"] + portee["lus"] + portee["englobantes"] + list(contexte["noms du fichier"])
        if sorte == "référence":
            noms = noms + NATIFS_FREQUENTS
    return [Option(n, 0.0, "état") for n in sorted(set(noms))]


def temoin_variable_proximite(contexte: dict, comptes: Comptes | None = None) -> list[Option]:
    """Un second témoin du cas 6 : la seule proximité (le nom lu le plus près avant la marque d'abord), sans les autres signes."""
    poids = {k: 0.0 for k in POIDS_VARIABLE}
    poids["proche"] = 1.0
    poids["après"] = 0.01
    return tuteur_variable(contexte, None, poids)


# Les tuteurs par numéro du plan (§2) : (fonction, témoin, nom).
TUTEURS = {
    "7": (tuteur_litteral, temoin_litteral, "littéral à une place"),
    "10a": (tuteur_nom_de_variable, None, "nom d'une variable neuve (résultat d'un appel)"),
    "10b": (tuteur_nom_de_fonction, temoin_nom_de_fonction, "nom d'une fonction neuve"),
    "21": (tuteur_forme_de_retour, temoin_forme_de_retour, "le type de retour impose la dernière expression"),
    "24a": (tuteur_iterable, temoin_iterable, "itérable d'une boucle"),
    "24b": (tuteur_variable_de_boucle, None, "variable de boucle"),
    "26": (tuteur_exceptions, temoin_exceptions, "exceptions qu'un appel peut lever"),
    "28": (tuteur_unites, temoin_unites, "unités portées par les noms"),
    "29": (tuteur_operateur, temoin_operateur, "opérateur de comparaison selon la valeur"),
    "30": (tuteur_borne, temoin_borne, "bornes d'indices"),
    "32": (tuteur_constante, temoin_constante, "constante nommée du projet"),
    "36": (tuteur_style_de_format, temoin_style_de_format, "format de chaîne du fichier"),
    "36b": (tuteur_champ_de_format, temoin_champ_de_format, "champ d'une f-chaîne"),
    "37": (tuteur_chemin, temoin_chemin, "chemins (Path)"),
}
