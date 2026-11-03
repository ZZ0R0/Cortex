"""I3 de PLAN-RAISONNEMENT : les fonctions apprises — les morceaux qui reviennent dans des solutions vérifiées deviennent des fonctions
nommées, rangées dans un calque `appris`, et offertes comme options dans les listes des tuteurs.

À quoi ça sert : une solution de MBPP compte ~17 choix (forme de l'instruction, gabarit de chaque expression, chaque feuille) ; il suffit
d'un choix hors des N premiers de sa liste pour que la solution ne soit pas exprimable à N. Quand un même morceau revient dans plusieurs
solutions, l'écrire d'un coup (un choix : « la fonction apprise ») plus ses seules parties variables (ses paramètres) raccourcit la
solution. C'est la bibliothèque apprise de DreamCoder (Ellis et al. 2021), sur les listes de C2.

Les définitions, sur un cas réel :
- une **solution vérifiée** : un corps de fonction dont on sait qu'il est juste — une référence de MBPP train (verte dans le bac), un
  programme du solveur jugé juste au juge strict sur MBPP train, une fonction du jeu du corpus de C2 avec ses entrées / sorties
  enregistrées ; plus, comptées à part (poids 0,1), les 12 000 fonctions courtes du corpus de C4 (sans tests) ;
- la **forme canonique** d'une expression (`Forme`) : son arbre, où chaque nom lié DANS l'expression (variable d'une compréhension,
  paramètre d'une lambda) est remplacé par la place de sa liaison. `sum(x for x in L if x % 2 == 0)` et `sum(v for v in xs if v % 2 == 0)`
  ont la même forme aux noms libres près (`L`, `xs`) ;
- l'**anti-unification** de deux formes (`anti_unifier`) : la forme la plus précise qui les couvre toutes les deux — elles sont gardées là
  où elles sont égales, un **trou** (un paramètre) est mis là où elles diffèrent. Les deux sommes ci-dessus donnent le **motif**
  `sum(b for b in ?0 if b % 2 == 0)` : un paramètre (la liste), le reste fixé. Un nom libre qui n'est ni un natif (`sum`, `len`) ni un
  module importé (`math`) devient toujours un trou, même s'il s'écrit pareil (`n` dans deux solutions n'est pas « le même n ») ;
- un **usage** d'un motif : une expression d'une solution qui a la forme du motif, chaque trou recevant une sous-expression (`L`, `xs`) ;
- l'**économie** d'un usage : le nombre de choix de feuilles que le motif fixe, moins un choix de structure par paramètre (le paramètre
  doit recevoir son propre gabarit). `sum(x for x in L if x % 2 == 0)` : 7 feuilles (`sum`, `x` ×3, `L`, `2`, `0`), le motif en fixe 6 et a
  1 paramètre → économie 5 ;
- le **score de compression** d'un motif : Σ sur ses usages de l'économie, au plus 2 usages comptés par tâche, poids 1 pour les solutions
  vérifiées et 0,1 pour le corpus sans tests ; on garde, l'un après l'autre, le motif au plus haut score, et ses usages ne comptent plus
  pour les motifs suivants qui recouvrent les mêmes nœuds (glouton paresseux) ;
- une **fonction apprise** : le motif écrit en Python, `def appris_3_even(p0): return sum(b0 for b0 in p0 if b0 % 2 == 0)` ; elle n'est
  gardée que si, mise à la place de chacun de ses usages exécutables, la solution réécrite redonne les mêmes sorties (juge strict de C4c
  pour MBPP : ~260 entrées tirées ; tests enregistrés pour le jeu du corpus) ;
- dans les listes (`ListesAppris`) : à la place d'une expression, la liste des gabarits reçoit en plus une option `appris:<nom>` par
  fonction apprise (score = sa part parmi les expressions de cette place dans les solutions, comme un gabarit) ; la choisir coûte un choix,
  puis chaque paramètre se choisit comme une expression ordinaire.

Fichiers : `data/raisonnement/i3-fonctions-apprises/` — `appris.json` (les fonctions, leurs motifs, usages, vérifications), `appris.py`
(les fonctions en Python), `appris.rkyv` (le calque `appris` dans une base takalaya neuve), `mesure-*.json[l]`.
Commandes (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.abstractions extraire
    ./lancer.sh ../.venv/bin/python -m code_sachable.abstractions verifier
    ./lancer.sh ../.venv/bin/python -m code_sachable.abstractions mesurer
"""

from __future__ import annotations

import ast
import builtins
import heapq
import json
import math
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.gabarits import _champs_expr, enfants_expression_d_instruction  # noqa: E402

SORTIE = RACINE_POC / "data" / "raisonnement" / "i3-fonctions-apprises"
CONNAISSANCE = RACINE_POC / "data" / "connaissance"
TAILLE_MIN, TAILLE_MAX = 3, 30          # nœuds d'une expression candidate
PARAMS_MAX = 4
ECONOMIE_MIN = 1                        # choix économisés par usage, au moins
POIDS_CORPUS = 0.1                      # poids d'une fonction du corpus sans tests (12 000) face à une solution vérifiée (~650)
PAIRES_PAR_ANCRE = 40
RACINES_EXCLUES = (ast.Slice, ast.Starred)     # pas une valeur qu'une fonction peut rendre telle quelle (`a:b`, `*xs`)
INTERDITS = (ast.NamedExpr, ast.Await, ast.Yield, ast.YieldFrom)
NATIFS_SURS = frozenset(n for n in dir(builtins) if not n.startswith("_")) - frozenset(
    {"open", "exec", "eval", "compile", "__import__", "input", "exit", "quit", "breakpoint", "help", "globals", "locals", "vars",
     "delattr", "setattr", "memoryview", "copyright", "credits", "license", "print"})


class Impossible(Exception):
    """Une expression qu'on ne sait pas mettre en forme canonique (walrus, `await`, lambda à défauts…)."""


# ═══════════════════════════════ 1. la forme canonique ═══════════════════════════════

class Forme:
    """Un nœud de la forme canonique. `lab` : l'étiquette (type ast + champs simples : opérateur, nom d'attribut, mot-clé, longueurs
    des listes) ; `kids` : les enfants ; `expr` : vrai si c'est une expression (seules les expressions peuvent devenir un trou) ;
    `libres` : les places de liaison (internes à la racine) que ce sous-arbre lit sans les lier ; `pares` : sous un ancêtre évalué
    paresseusement (branche d'un `a if c else b`, opérande droit d'un `and` / `or`) ; `propre` : choix de feuille de ce nœud
    (un nom, un littéral, un attribut, un mot-clé : 1) ; `ast` : le nœud d'origine.

    Étiquettes : ("N", nom, sorte) un nom libre (sorte « natif », « import:<instruction> » ou « local ») ; ("B", place) un nom lié dans
    l'expression ; ("T",) la variable liée par une compréhension ; ("C", type, repr) un littéral ; ("?", i) un trou (motifs)."""

    __slots__ = ("lab", "kids", "expr", "libres", "pares", "propre", "ast", "_cle", "_taille", "_feuilles")

    def __init__(self, lab, kids=(), expr=True, libres=frozenset(), pares=False, propre=0, noeud=None):
        self.lab, self.kids, self.expr, self.libres, self.pares, self.propre, self.ast = lab, kids, expr, libres, pares, propre, noeud
        self._cle = None
        self._taille = None
        self._feuilles = None

    @property
    def cle(self) -> str:
        if self._cle is None:
            self._cle = repr(self.lab) + ("(" + ",".join(k.cle for k in self.kids) + ")" if self.kids else "")
        return self._cle

    @property
    def taille(self) -> int:
        if self._taille is None:
            self._taille = 1 + sum(k.taille for k in self.kids)
        return self._taille

    @property
    def feuilles(self) -> int:
        if self._feuilles is None:
            self._feuilles = self.propre + sum(k.feuilles for k in self.kids)
        return self._feuilles

    def trou(self) -> bool:
        return self.lab[0] == "?"


def _sorte_du_nom(nom: str, contexte: "Contexte") -> str:
    if nom in contexte.imports:
        return "import:" + contexte.imports[nom]
    if nom in NATIFS_SURS and nom not in contexte.lies:
        return "natif"
    return "local"


@dataclass
class Contexte:
    """Ce qui fixe le sens d'un nom libre dans une solution : les imports du module (nom → instruction) et les noms liés ailleurs
    (paramètres, affectations : un `sum = 0` fait de `sum` une variable)."""
    imports: dict = field(default_factory=dict)
    lies: frozenset = frozenset()


def contexte_du_module(arbre: ast.Module, setup: str = "") -> Contexte:
    imports, lies = {}, set()
    noeuds = list(ast.walk(arbre))
    try:
        noeuds += list(ast.walk(ast.parse(setup))) if setup else []
    except SyntaxError:
        pass
    for n in noeuds:
        if isinstance(n, ast.Import):
            for a in n.names:
                nom = a.asname or a.name.split(".")[0]
                imports[nom] = f"import {a.name}" + (f" as {a.asname}" if a.asname else "")
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                if a.name != "*":
                    imports[a.asname or a.name] = f"from {n.module} import {a.name}" + (f" as {a.asname}" if a.asname else "")
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            lies.add(n.id)
        elif isinstance(n, ast.arg):
            lies.add(n.arg)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            lies.add(n.name)
    for nom in list(imports):
        if nom in lies:                    # un nom importé puis réaffecté : son sens n'est plus fixe
            del imports[nom]
    return Contexte(imports, frozenset(lies))


COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
OPS = (ast.operator, ast.unaryop, ast.boolop, ast.cmpop)


def canoniser(racine: ast.AST, contexte: Contexte) -> Forme:
    """La forme canonique d'une expression (voir `Forme`). Lève `Impossible` sur ce qu'on ne prend pas en charge."""

    def f(n, portee: dict, chemin: tuple, pares: bool) -> Forme:
        if isinstance(n, INTERDITS):
            raise Impossible(type(n).__name__)
        if isinstance(n, ast.Name):
            if not isinstance(n.ctx, ast.Load):
                raise Impossible("nom écrit hors d'une compréhension")
            if n.id in portee:
                return Forme(("B", portee[n.id]), (), True, frozenset({portee[n.id]}), pares, 1, n)
            return Forme(("N", n.id, _sorte_du_nom(n.id, contexte)), (), True, frozenset(), pares, 1, n)
        if isinstance(n, ast.Constant):
            v = n.value
            return Forme(("C", type(v).__name__, repr(v)), (), True, frozenset(), pares, 1, n)
        if isinstance(n, ast.Lambda):
            a = n.args
            if a.defaults or a.kw_defaults or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs:
                raise Impossible("lambda à défauts")
            p = dict(portee)
            lies = set()
            for i, x in enumerate(a.args):
                p[x.arg] = chemin + (-1 - i,)
                lies.add(p[x.arg])
            corps = f(n.body, p, chemin + (0,), pares)
            return Forme(("Lambda", len(a.args)), (corps,), True, corps.libres - lies, pares, len(a.args), n)
        if isinstance(n, COMPREHENSIONS):
            kids, p, lies, forme_lab = [], dict(portee), set(), [type(n).__name__]
            for i, g in enumerate(n.generators):
                if g.is_async:
                    raise Impossible("compréhension asynchrone")
                kids.append(f(g.iter, p if i else portee, chemin + (len(kids),), pares))
                k = len(kids)
                kids.append(cible(g.target, p, chemin + (k,), pares, lies))
                for c in g.ifs:
                    kids.append(f(c, p, chemin + (len(kids),), pares))
                forme_lab.append(len(g.ifs))
            if isinstance(n, ast.DictComp):
                kids.append(f(n.key, p, chemin + (len(kids),), pares))
                kids.append(f(n.value, p, chemin + (len(kids),), pares))
            else:
                kids.append(f(n.elt, p, chemin + (len(kids),), pares))
            libres = frozenset().union(*(k.libres for k in kids)) - lies
            return Forme(tuple(forme_lab), tuple(kids), True, libres, pares, 0, n)
        # le cas général : une étiquette faite du type et des champs simples, des enfants dans l'ordre d'`ast`
        lab, kids, propre = [type(n).__name__], [], 0
        if isinstance(n, ast.Attribute):
            propre = 1
        if isinstance(n, ast.keyword):
            propre = 1 if n.arg is not None else 0
        for champ in n._fields:
            v = getattr(n, champ, None)
            if isinstance(v, ast.expr_context):
                if not isinstance(v, ast.Load):
                    lab.append("écrit")         # `x[0] = …` n'a pas la forme de `x[0]` lu
                continue
            if isinstance(v, OPS):
                lab.append(type(v).__name__)
            elif isinstance(v, ast.AST):
                pp = pares or (isinstance(n, ast.IfExp) and champ in ("body", "orelse"))
                kids.append(f(v, portee, chemin + (len(kids),), pp))
            elif isinstance(v, list):
                lab.append(len(v))
                for j, x in enumerate(v):
                    if x is None:
                        kids.append(Forme(("∅",), (), False, frozenset(), pares, 0, None))
                    elif isinstance(x, OPS):
                        lab.append(type(x).__name__)
                    elif isinstance(x, ast.AST):
                        pp = pares or (isinstance(n, ast.BoolOp) and j > 0)
                        kids.append(f(x, portee, chemin + (len(kids),), pp))
                    else:
                        lab.append(repr(x))
            else:
                lab.append(v if isinstance(v, (str, int, type(None))) else repr(v))
        libres = frozenset().union(*(k.libres for k in kids)) if kids else frozenset()
        return Forme(tuple(lab), tuple(kids), isinstance(n, ast.expr), libres, pares, propre, n)

    def cible(t, p: dict, chemin: tuple, pares: bool, lies: set) -> Forme:
        """La cible d'une compréhension : un nom (lié à sa place) ou un n-uplet de noms."""
        if isinstance(t, ast.Name):
            p[t.id] = chemin
            lies.add(chemin)
            return Forme(("T",), (), False, frozenset(), pares, 1, t)
        if isinstance(t, (ast.Tuple, ast.List)):
            kids = tuple(cible(x, p, chemin + (j,), pares, lies) for j, x in enumerate(t.elts))
            return Forme((type(t).__name__ + "*", len(kids)), kids, False, frozenset(), pares, 0, t)
        raise Impossible("cible de compréhension complexe")

    return f(racine, {}, (), False)


# ═══════════════════════════════ 2. l'anti-unification et l'appariement ═══════════════════════════════

class Echec(Exception):
    pass


def _local(lab: tuple) -> bool:
    return lab[0] == "N" and lab[2] == "local"


def anti_unifier(a: Forme, b: Forme) -> Forme | None:
    """Le motif le plus précis qui couvre `a` et `b` : égal là où ils sont égaux, un trou ("?", i) ailleurs ; une même paire de
    sous-arbres différents reçoit le même trou (`n * n` et `m * m` → `?0 * ?0`). Rien si la racine serait un trou, si un trou tomberait
    sur une liaison ou une place paresseuse, ou s'il y aurait plus de `PARAMS_MAX` trous."""
    trous: dict = {}

    def au(x: Forme, y: Forme) -> Forme:
        if x.lab == y.lab and len(x.kids) == len(y.kids) and not _local(x.lab):
            kids = tuple(au(u, v) for u, v in zip(x.kids, y.kids))
            return Forme(x.lab, kids, x.expr, frozenset(), x.pares, x.propre, x.ast)
        if not (x.expr and y.expr) or x.libres or y.libres or x.pares or y.pares:
            raise Echec
        cle = (x.cle, y.cle)
        if cle not in trous:
            if len(trous) >= PARAMS_MAX:
                raise Echec
            trous[cle] = len(trous)
        return Forme(("?", trous[cle]), (), True, frozenset(), x.pares, 0, None)

    if a.lab != b.lab:
        return None
    try:
        return au(a, b)
    except Echec:
        return None


def apparier(motif: Forme, c: Forme, liaison: dict) -> bool:
    """Vrai si `c` a la forme du motif ; `liaison` reçoit trou → sous-forme de `c`."""
    if motif.lab[0] == "?":
        if not c.expr or c.libres or c.pares:
            return False
        i = motif.lab[1]
        if i in liaison:
            return liaison[i].cle == c.cle
        liaison[i] = c
        return True
    if motif.lab != c.lab or len(motif.kids) != len(c.kids):
        return False
    return all(apparier(m, k, liaison) for m, k in zip(motif.kids, c.kids))


def fixes(motif: Forme, c: Forme, sortie: list) -> None:
    """Les nœuds ast de `c` couverts par la partie fixe du motif (pour les recouvrements entre fonctions apprises)."""
    if motif.lab[0] == "?":
        return
    if c.ast is not None:
        sortie.append(id(c.ast))
    for m, k in zip(motif.kids, c.kids):
        fixes(m, k, sortie)


def feuilles_fixes(motif: Forme) -> int:
    return 0 if motif.lab[0] == "?" else motif.propre + sum(feuilles_fixes(k) for k in motif.kids)


def nb_params(motif: Forme) -> int:
    vus = set()

    def v(m):
        if m.lab[0] == "?":
            vus.add(m.lab[1])
        for k in m.kids:
            v(k)
    v(motif)
    return len(vus)


def economie(motif: Forme, c: Forme, liaison: dict) -> int:
    """Choix économisés par un usage : feuilles de `c` − Σ sur les paramètres distincts (1 + feuilles du paramètre)."""
    return c.feuilles - sum(1 + p.feuilles for p in liaison.values())


def feuilles_etiquettes(m: Forme, sortie: set) -> None:
    """Les étiquettes des feuilles fixes du motif (pour l'index inversé)."""
    if m.lab[0] == "?":
        return
    if not m.kids and m.lab[0] in ("N", "C", "B", "T"):
        sortie.add(m.lab)
    elif m.propre and m.lab[0] in ("Attribute", "keyword"):
        sortie.add(m.lab)
    for k in m.kids:
        feuilles_etiquettes(k, sortie)


def vers_json(m: Forme):
    return [list(m.lab), [vers_json(k) for k in m.kids], m.expr, m.propre]


def _tuple(x):
    return tuple(_tuple(y) for y in x) if isinstance(x, list) else x


def depuis_json(j) -> Forme:
    lab, kids, expr, propre = j
    return Forme(_tuple(lab), tuple(depuis_json(k) for k in kids), expr, frozenset(), False, propre, None)


# ═══════════════════════════════ 3. le corpus des solutions ═══════════════════════════════

@dataclass
class Solution:
    """Une solution : `sid` unique, `tache` (l'id de la tâche ; deux solutions d'une même tâche comptent pour une tâche), `source`
    (« mbpp-ref », « solveur », « corpus-io », « corpus-court »), le code, la tâche d'origine (pour juger)."""
    sid: int
    tache: str
    source: str
    code: str
    tache_dict: dict
    poids: float = 1.0
    arbre: ast.Module | None = None
    contexte: Contexte | None = None
    sites: dict = field(default_factory=dict)        # id(nœud ast) → place (comme `couverture.Mesureur`)


def charger_solutions(avec_corpus_court: bool = True, journal=print) -> list[Solution]:
    """Les solutions côté entraînement (aucune tâche de MBPP validation ou test) : références de MBPP train et prompt, programmes du
    solveur justes au juge strict sur MBPP train (C4c), jeu du corpus de C2 côté train, et (poids 0,1) les fonctions courtes de C4."""
    from code_sachable.taches import lire
    sortie: list[Solution] = []
    mbpp = {t["id"]: t for t in lire("mbpp-full")}
    for t in mbpp.values():
        if t["cote"] in ("train", "prompt") and t.get("reference_verte", True) and t.get("analysable"):
            sortie.append(Solution(len(sortie), t["id"], "mbpp-ref", t["code"], t))
    vus = set()
    chemin = CONNAISSANCE / "c4c" / "verts-solveur-enonce-train-b1000.etiquete.jsonl"
    if chemin.exists():
        for l in chemin.open(encoding="utf-8"):
            d = json.loads(l)
            t = mbpp.get(d["id"])
            if t is None or t["cote"] not in ("train", "prompt"):
                continue
            for v in d["verts"]:
                if v.get("juste_strict") and (d["id"], v["programme"]) not in vus:
                    vus.add((d["id"], v["programme"]))
                    sortie.append(Solution(len(sortie), t["id"], "solveur", v["programme"], t))
    for t in lire("corpus-io"):
        if t["cote"] == "train" and t.get("analysable", True):
            sortie.append(Solution(len(sortie), t["id"], "corpus-io", t["code"], t))
    if avec_corpus_court:
        for l in (CONNAISSANCE / "c4" / "taches-corpus-court.jsonl").open(encoding="utf-8"):
            t = json.loads(l)
            if t["cote"] == "train":
                sortie.append(Solution(len(sortie), t["id"], "corpus-court", t["code"], t, POIDS_CORPUS))
    journal(f"solutions : {dict(Counter(s.source for s in sortie))}")
    return sortie


def sites_du_module(arbre: ast.Module) -> dict:
    """id(expression) → place, exactement comme `couverture.Mesureur` les nomme : `Return.value`, `Call.args`, `comprehension.iter`,
    `ListComp.elt`, `Lambda.body`, `Call.keywords`, `keyword.value`…"""
    sites: dict = {}

    def expr(e, site):
        sites[id(e)] = site
        cls = type(e).__name__
        if isinstance(e, (ast.Name, ast.Constant)):
            return
        if isinstance(e, COMPREHENSIONS):
            for g in e.generators:
                expr(g.iter, "comprehension.iter")
                expr(g.target, "comprehension.target")
                for c in g.ifs:
                    expr(c, "comprehension.ifs")
            if isinstance(e, ast.DictComp):
                expr(e.key, "DictComp.key")
                expr(e.value, "DictComp.value")
            else:
                expr(e.elt, f"{cls}.elt")
            return
        if isinstance(e, ast.Lambda):
            expr(e.body, "Lambda.body")
            return
        for champ, c in _champs_expr(e):
            if c is not None:
                expr(c, f"{cls}.{champ}")

    for st in ast.walk(arbre):
        if not isinstance(st, ast.stmt):
            continue
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in st.args.defaults + [x for x in st.args.kw_defaults if x is not None]:
                expr(d, "arguments.defaults")
            continue
        if isinstance(st, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.Global, ast.Nonlocal)):
            continue
        cls = type(st).__name__
        for champ, e in enfants_expression_d_instruction(st):
            if isinstance(st, ast.AugAssign) and champ == "target" and isinstance(e, ast.Name):
                continue
            expr(e, f"{cls}.{champ}")
        if isinstance(st, ast.Try):
            for h in st.handlers:
                if h.type is not None:
                    expr(h.type, "ExceptHandler.type")
    return sites


@dataclass
class Instance:
    """Une expression d'une solution, prête à apparier : sa forme canonique et sa place."""
    sol: int
    forme: Forme
    site: str


def instances(sol: Solution) -> list[Instance]:
    """Toutes les expressions de la solution de `TAILLE_MIN` à `TAILLE_MAX` nœuds, mises en forme canonique."""
    try:
        sol.arbre = ast.parse(sol.code)
    except (SyntaxError, ValueError, RecursionError):
        return []
    sol.contexte = contexte_du_module(sol.arbre, sol.tache_dict.get("setup", ""))
    sol.sites = sites_du_module(sol.arbre)
    sortie = []
    for n in ast.walk(sol.arbre):
        if not isinstance(n, ast.expr) or id(n) not in sol.sites or isinstance(n, RACINES_EXCLUES) \
                or isinstance(getattr(n, "ctx", None), (ast.Store, ast.Del)):
            continue
        k = sum(1 for _ in ast.walk(n))
        if k < TAILLE_MIN or k > TAILLE_MAX * 2:
            continue
        try:
            fo = canoniser(n, sol.contexte)
        except (Impossible, RecursionError):
            continue
        if TAILLE_MIN <= fo.taille <= TAILLE_MAX:
            sortie.append(Instance(sol.sid, fo, sol.sites[id(n)]))
    return sortie


# ═══════════════════════════════ 4. l'extraction ═══════════════════════════════

@dataclass
class Usage:
    sol: int
    racine: int            # id du nœud ast
    fixes: tuple           # ids des nœuds ast couverts par la partie fixe
    economie: int
    site: str
    params: tuple          # nœuds ast des paramètres, dans l'ordre des trous


@dataclass
class Candidat:
    motif: Forme
    usages: list = field(default_factory=list)       # après la sélection : les usages gardés (sans recouvrement)
    score: float = 0.0
    tous: list = field(default_factory=list)         # tous les usages (pour les comptes par place)


class Index:
    """Les instances rangées par étiquette de racine, avec un index inversé étiquette de feuille → instances."""

    def __init__(self, inst: list[Instance]):
        self.par_racine: dict = defaultdict(list)
        self.inverse: dict = defaultdict(lambda: defaultdict(set))
        for x in inst:
            lst = self.par_racine[x.forme.lab]
            k = len(lst)
            lst.append(x)
            ens: set = set()
            feuilles_etiquettes(x.forme, ens)
            for e in ens:
                self.inverse[x.forme.lab][e].add(k)

    def usages(self, motif: Forme, solutions: list[Solution]) -> list[Usage]:
        lst = self.par_racine.get(motif.lab, [])
        if not lst:
            return []
        ens: set = set()
        feuilles_etiquettes(motif, ens)
        inv = self.inverse[motif.lab]
        cands = None
        for e in sorted(ens, key=lambda e: len(inv.get(e, ()))):
            s = inv.get(e, set())
            cands = set(s) if cands is None else cands & s
            if not cands:
                return []
        idx = sorted(cands) if cands is not None else range(len(lst))
        sortie = []
        for k in idx:
            x = lst[k]
            liaison: dict = {}
            if apparier(motif, x.forme, liaison):
                fx: list = []
                fixes(motif, x.forme, fx)
                params = tuple(liaison[i].ast for i in sorted(liaison))
                sortie.append(Usage(x.sol, id(x.forme.ast), tuple(fx), economie(motif, x.forme, liaison), x.site, params))
        return sortie


def _melange(k: int, graine: int) -> int:
    return (k * 2654435761 + graine * 40503) & 0xFFFFFFFF


def _signature(fo: Forme) -> tuple:
    """L'étiquette de la racine et celles de ses enfants (un nom local réduit à « local », un enfant non feuille à son étiquette) :
    `range(1, n + 1)` → (Call 2 args ; range ; 1 ; BinOp Add). Deux expressions de même signature s'anti-unifient en un motif utile
    bien plus souvent que deux expressions qui n'ont que la racine en commun."""
    return (fo.lab,) + tuple(("N", "local") if _local(k.lab) else k.lab for k in fo.kids)


def candidats(ancres: list[Instance], autres: list[Instance], journal=print) -> dict[str, Forme]:
    """Les motifs : anti-unification de chaque ancre (une expression d'une solution vérifiée) avec d'autres expressions de même
    signature (au plus `PAIRES_PAR_ANCRE`), puis de même étiquette de racine (au plus la moitié) — les ancres d'abord, puis le corpus —,
    choisies de façon déterministe."""
    groupes = []
    for cle_de in (_signature, lambda fo: fo.lab):
        par_a: dict = defaultdict(list)
        par_c: dict = defaultdict(list)
        for x in ancres:
            par_a[cle_de(x.forme)].append(x)
        for x in autres:
            k = cle_de(x.forme)
            if k in par_a:
                par_c[k].append(x)
        groupes.append((par_a, par_c))
    motifs: dict[str, Forme] = {}
    paires = 0
    t0 = time.perf_counter()
    for niveau, (par_a, par_c) in enumerate(groupes):
        quota = PAIRES_PAR_ANCRE if niveau == 0 else PAIRES_PAR_ANCRE // 2
        for k, lst in par_a.items():
            pool = lst + par_c.get(k, [])
            for i, a in enumerate(lst):
                if len(pool) - 1 <= quota:
                    autres_i = [j for j in range(len(pool)) if j != i]
                else:
                    ordre = sorted(range(len(pool)), key=lambda j: (j >= len(lst), _melange(j, i)))
                    autres_i = [j for j in ordre if j != i][:quota]
                for j in autres_i:
                    b = pool[j]
                    if b.sol == a.sol:
                        continue
                    paires += 1
                    m = anti_unifier(a.forme, b.forme)
                    if m is None or feuilles_fixes(m) - nb_params(m) < ECONOMIE_MIN:
                        continue
                    motifs.setdefault(m.cle, m)
    journal(f"candidats : {paires} paires anti-unifiées, {len(motifs)} motifs distincts ({time.perf_counter() - t0:.0f} s)")
    return motifs


def selectionner(motifs: dict[str, Forme], solutions: list[Solution], index: Index, k_max: int = 400,
                 score_min: float = 4.0, journal=print) -> list[Candidat]:
    """Le glouton paresseux de compression (voir le docstring du module)."""
    t0 = time.perf_counter()
    cands = []
    for m in motifs.values():
        us = [u for u in index.usages(m, solutions) if u.economie >= ECONOMIE_MIN]
        if us:
            cands.append(Candidat(m, us, tous=us))
    journal(f"usages comptés : {len(cands)} motifs avec au moins un usage ({time.perf_counter() - t0:.0f} s)")
    couverts: set = set()          # (sol, id ast)

    def evaluer(c: Candidat, appliquer: bool = False) -> tuple[float, list]:
        par_tache: dict = defaultdict(list)
        pris_local: set = set()
        gardes = []
        for u in sorted(c.usages, key=lambda u: (u.sol, u.racine)):
            cles = {(u.sol, x) for x in u.fixes}
            if cles & couverts or cles & pris_local:
                continue
            pris_local |= cles
            gardes.append(u)
            par_tache[solutions[u.sol].tache].append(u)
        score, taches_verifiees, n_corpus = 0.0, set(), 0
        for t, us in par_tache.items():
            s = solutions[us[0].sol]
            score += s.poids * sum(u.economie for u in sorted(us, key=lambda u: -u.economie)[:2])
            if s.source != "corpus-court":
                taches_verifiees.add(t)
            else:
                n_corpus += 1
        if not (len(taches_verifiees) >= 2 or (taches_verifiees and n_corpus >= 3)):
            score = 0.0
        if appliquer:
            couverts.update(pris_local)
        return score, gardes

    tas = []
    for k, c in enumerate(cands):
        c.score, _ = evaluer(c)
        if c.score >= score_min:
            heapq.heappush(tas, (-c.score, k))
    choisis: list[Candidat] = []
    while tas and len(choisis) < k_max:
        _, k = heapq.heappop(tas)
        c = cands[k]
        s, _ = evaluer(c)
        if s < score_min:
            continue
        if tas and s < -tas[0][0]:
            heapq.heappush(tas, (-s, k))
            continue
        c.score, c.usages = evaluer(c, appliquer=True)
        choisis.append(c)
    journal(f"sélection : {len(choisis)} fonctions apprises ({time.perf_counter() - t0:.0f} s)")
    return choisis


# ═══════════════════════════════ 5. en Python ═══════════════════════════════

def copier(n, subs: dict):
    """Copie profonde d'un arbre ast où les nœuds dont l'id est dans `subs` sont remplacés (`subs[id]` est une fonction → nœud)."""
    if id(n) in subs:
        return subs[id(n)]()
    if isinstance(n, list):
        return [copier(x, subs) for x in n]
    if not isinstance(n, ast.AST):
        return n
    nouveau = type(n).__new__(type(n))
    for champ in n._fields:
        setattr(nouveau, champ, copier(getattr(n, champ, None), subs))
    for a in ("lineno", "col_offset", "end_lineno", "end_col_offset"):
        if hasattr(n, a):
            setattr(nouveau, a, getattr(n, a))
    return nouveau


def _exemple(motif: Forme, sol: Solution, racine_id: int) -> Forme:
    """La forme canonique de l'usage `racine_id` dans la solution (pour écrire la fonction depuis un vrai exemple)."""
    for n in ast.walk(sol.arbre):
        if id(n) == racine_id:
            return canoniser(n, sol.contexte)
    raise KeyError(racine_id)


def source_python(nom: str, motif: Forme, exemple: Forme) -> tuple[str, list[str]]:
    """Le texte `def <nom>(p0, …): return …` du motif, écrit depuis un usage réel ; et les imports qu'il demande."""
    liaison: dict = {}
    assert apparier(motif, exemple, liaison)
    subs: dict = {}
    # les noms liés dans l'expression : renommés b0, b1… (ils ne doivent pas rencontrer un paramètre)
    renom: dict = {}
    imports: set = set()

    def vis_motif(m: Forme, c: Forme):
        if m.lab[0] == "?":           # chaque occurrence d'un trou (un trou réemployé en a plusieurs) devient le paramètre
            subs[id(c.ast)] = (lambda i=m.lab[1]: ast.Name(id=f"p{i}", ctx=ast.Load()))
            return
        if c.lab[0] == "T":
            renom.setdefault(c.ast.id, f"b{len(renom)}")
        if c.lab[0] == "N" and c.lab[2].startswith("import:"):
            imports.add(c.lab[2][len("import:"):])
        if isinstance(c.ast, ast.Lambda):
            for a in c.ast.args.args:
                renom.setdefault(a.arg, f"b{len(renom)}")
        for mk, ck in zip(m.kids, c.kids):
            vis_motif(mk, ck)

    vis_motif(motif, exemple)
    corps = copier(exemple.ast, subs)

    class Renommer(ast.NodeTransformer):
        def visit_Name(self, n):
            if n.id in renom:
                n.id = renom[n.id]
            return n

        def visit_arg(self, n):
            if n.arg in renom:
                n.arg = renom[n.arg]
            return n

    # renommer seulement dans la partie fixe : les paramètres sont déjà des `p<i>` neufs
    corps = Renommer().visit(corps)
    params = ", ".join(f"p{i}" for i in range(nb_params(motif)))
    texte = f"def {nom}({params}):\n    return {ast.unparse(corps)}\n"
    return texte, sorted(imports)


def reecrire(sol: Solution, usages: list[tuple[str, "Usage"]]) -> str:
    """Le code de la solution où chaque usage (nom de la fonction apprise, usage) est remplacé par l'appel `nom(params…)`."""
    subs: dict = {}
    for nom, u in usages:
        def faire(nom=nom, u=u):
            return ast.Call(func=ast.Name(id=nom, ctx=ast.Load()), args=[copier(p, subs) for p in u.params], keywords=[])
        subs[u.racine] = faire
    return ast.unparse(ast.fix_missing_locations(copier(sol.arbre, subs)))


def nom_depuis_enonces(c: Candidat, solutions: list[Solution]) -> str | None:
    """Le mot dominant des énoncés des tâches de MBPP qui emploient la fonction (présent dans au moins la moitié, 2 tâches au moins)."""
    from code_sachable.enonce import mots_de_l_enonce
    taches = {}
    for u in c.usages:
        s = solutions[u.sol]
        if s.source in ("mbpp-ref", "solveur"):
            taches[s.tache] = mots_de_l_enonce(s.tache_dict.get("enonce", ""), "")
    if len(taches) < 2:
        return None
    compte = Counter(w for ws in taches.values() for w in ws)
    w, n = max(compte.items(), key=lambda x: (x[1], -len(x[0]), x[0])) if compte else (None, 0)
    return w if w and n * 2 >= len(taches) and w.isidentifier() else None


# ═══════════════════════════════ 6. l'extraction complète, la vérification, le rangement ═══════════════════════════════

def _limiter_memoire(octets: int = 6 * 1024 ** 3) -> None:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (octets, octets))
    except (ValueError, OSError):
        pass


def extraire(k_max: int = 400, avec_corpus_court: bool = True, journal=print) -> tuple[dict, list[Solution]]:
    """Corpus → instances → motifs → sélection → fonctions Python (non encore vérifiées)."""
    t0 = time.perf_counter()
    sols = charger_solutions(avec_corpus_court, journal)
    inst_v, inst_c = [], []
    for s in sols:
        xs = instances(s)
        (inst_c if s.source == "corpus-court" else inst_v).extend(xs)
    journal(f"instances : {len(inst_v)} dans les solutions vérifiées, {len(inst_c)} dans le corpus ({time.perf_counter() - t0:.0f} s)")
    motifs = candidats(inst_v, inst_c, journal)
    index = Index(inst_v + inst_c)
    choisis = selectionner(motifs, sols, index, k_max, journal=journal)
    fonctions = []
    for n, c in enumerate(choisis):
        mot = nom_depuis_enonces(c, sols)
        nom = f"appris_{n}_{mot}" if mot else f"appris_{n}"
        u0 = next((u for u in c.usages if sols[u.sol].source != "corpus-court"), c.usages[0])
        try:
            ex = _exemple(c.motif, sols[u0.sol], u0.racine)
            src, imports = source_python(nom, c.motif, ex)
            compile(src, nom, "exec")
            liaison: dict = {}
            apparier(c.motif, ex, liaison)
            sites_params = [sols[u0.sol].sites.get(id(liaison[i].ast), "Call.args") for i in sorted(liaison)]
        except Exception as e:  # noqa: BLE001
            journal(f"  {nom} : écriture impossible ({type(e).__name__}: {e})")
            continue
        exemples = []
        for u in c.usages[:6]:
            s = sols[u.sol]
            racine = next(x for x in ast.walk(s.arbre) if id(x) == u.racine)
            exemples.append({"tache": s.tache, "source": s.source, "expression": ast.unparse(racine)[:200]})
        sites_dom = Counter(u.site for u in c.tous if sols[u.sol].source == "mbpp-ref")
        sites_cor = Counter(u.site for u in c.tous if sols[u.sol].source in ("corpus-io", "corpus-court"))
        fonctions.append({
            "nom": nom, "source": src, "imports": imports, "motif": vers_json(c.motif), "motif_cle": c.motif.cle,
            "racine": c.motif.lab[0], "parametres": nb_params(c.motif), "feuilles_fixes": feuilles_fixes(c.motif),
            "sites_parametres": sites_params,
            "score": round(c.score, 2), "usages_gardes": len(c.usages), "usages_tous": len(c.tous),
            "taches": sorted({sols[u.sol].tache for u in c.usages}),
            "taches_mbpp": sorted({sols[u.sol].tache for u in c.usages if sols[u.sol].source in ("mbpp-ref", "solveur")}),
            "sites_domaine": dict(sites_dom), "sites_corpus": dict(sites_cor), "exemples": exemples,
            "_usages": [(u.sol, u.racine) for u in c.usages if sols[u.sol].source != "corpus-court"]})
    # les totaux par place (le dénominateur des parts, comme pour les gabarits)
    tot_dom, tot_cor = Counter(), Counter()
    for s in sols:
        if s.source == "mbpp-ref":
            tot_dom.update(s.sites.values())
        elif s.source in ("corpus-io", "corpus-court"):
            tot_cor.update(s.sites.values())
    sortie = {"fonctions": fonctions, "totaux_domaine": dict(tot_dom), "totaux_corpus": dict(tot_cor),
              "solutions": dict(Counter(s.source for s in sols)), "instances": {"vérifiées": len(inst_v), "corpus": len(inst_c)},
              "motifs_candidats": len(motifs), "secondes": round(time.perf_counter() - t0, 1)}
    journal(f"extraction : {len(fonctions)} fonctions en {sortie['secondes']} s")
    return sortie, sols


def verifier(brut: dict, sols: list[Solution], journal=print) -> dict:
    """Chaque fonction mise à la place de chacun de ses usages exécutables (un usage à la fois) : la solution réécrite doit redonner les
    sorties de la solution d'origine — juge strict de C4c pour MBPP (la référence et les programmes justes du solveur ont les sorties
    de l'oracle), tests enregistrés pour le jeu du corpus. Une fonction est gardée si tous ses usages exécutables passent."""
    from code_sachable.bac import Bac
    from code_sachable.juge_strict import juger_strict, lire_oracle
    from code_sachable.recherche import tache_du_protocole
    oracle = lire_oracle("mbpp-full")
    t0 = time.perf_counter()
    gardees, rejetees = [], []
    with Bac() as bac:
        for f in brut["fonctions"]:
            prelude = "".join(i + "\n" for i in f["imports"]) + f["source"] + "\n"
            motif = depuis_json(f["motif"])
            res: Counter = Counter()
            echecs = []
            for sid, racine in f["_usages"]:
                s = sols[sid]
                noeud = next(x for x in ast.walk(s.arbre) if id(x) == racine)
                liaison: dict = {}
                if not apparier(motif, canoniser(noeud, s.contexte), liaison):
                    res["non apparié"] += 1
                    continue
                u = Usage(sid, racine, (), 0, "", tuple(liaison[i].ast for i in sorted(liaison)))
                prog = prelude + reecrire(s, [(f["nom"], u)])
                if s.source in ("mbpp-ref", "solveur"):
                    v = juger_strict(tache_du_protocole(s.tache_dict), prog, bac, oracle[s.tache])
                    ok = v["verdict"] == "juste"
                else:
                    tests = s.tache_dict.get("tests", []) + s.tache_dict.get("tests_caches", [])
                    ok = bool(tests) and all(e == "vert" for e, _ in bac.tester([prog], tests, s.tache_dict.get("setup", "")))
                res["juste" if ok else "faux"] += 1
                if not ok and len(echecs) < 2:
                    echecs.append(s.tache)
            f["verification"] = dict(res)
            f["verification_echecs"] = echecs
            if res["juste"] >= 1 and res["faux"] == 0:
                gardees.append(f)
            else:
                rejetees.append({k: f[k] for k in ("nom", "source", "verification", "verification_echecs", "exemples")})
                journal(f"  rejetée : {f['nom']} {dict(res)} {f['source'].splitlines()[1].strip()}")
    journal(f"vérification : {len(gardees)} / {len(brut['fonctions'])} gardées ({time.perf_counter() - t0:.0f} s)")
    sortie = dict(brut)
    sortie["fonctions_brutes"] = len(brut["fonctions"])
    sortie["fonctions"] = gardees
    sortie["rejetees"] = rejetees
    return sortie


ROLES_CALQUE = ("nom", "texte", "motif", "paramètres", "racine", "employée_à", "employée_par")


def ecrire_calque(appris: dict, chemin: Path, journal=print) -> dict:
    """Le calque `appris` dans une base takalaya neuve : un composé `fonction_apprise{nom, texte, motif, paramètres, racine}` par
    fonction, compté par ses usages, et des liens comptés `→employée_à→ place` et `→employée_par→ tâche`. Écriture dans l'ordre des
    fonctions (déterministe)."""
    import takalaya as tk
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:appris")
    t_cal = m.declare_type(schema, "appris")
    t_f = m.declare_type(schema, "fonction_apprise")
    r = {nom: m.declare_role(schema, nom) for nom in ROLES_CALQUE}
    calque = m.create_calque(None, t_cal, "appris")
    for f in appris["fonctions"]:
        parties = [(r["nom"], m.intern(f["nom"])), (r["texte"], m.intern(f["source"])), (r["motif"], m.intern(f["motif_cle"])),
                   (r["paramètres"], m.intern(str(f["parametres"]))), (r["racine"], m.intern(f["racine"]))]
        noeud, _ = m.compound_in(calque, t_f, parties, max(1, f["usages_tous"]))
        sites = Counter(f["sites_domaine"]) + Counter(f["sites_corpus"])
        lot = [(noeud, r["employée_à"], m.intern(s), n) for s, n in sorted(sites.items())]
        lot += [(noeud, r["employée_par"], m.intern(t), 1) for t in f["taches"]]
        refus = [x for x in m.accumulate_batch(lot) if x is not None]
        if refus:
            raise RuntimeError(f"liens refusés pour {f['nom']} : {refus[:3]}")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    bilan = {"fonctions": len(appris["fonctions"]), "octets": chemin.stat().st_size}
    journal(f"calque écrit : {bilan}")
    return bilan


def lire_calque(chemin: Path) -> list[dict]:
    """Relit le calque `appris` : pour chaque composé `fonction_apprise`, son nom, le texte de la fonction, la clé du motif, et ses
    places d'emploi comptées (contrôle : la base dit ce que dit `appris.json`)."""
    import takalaya as tk
    a = tk.Archive.open(str(chemin))
    racines = {a.name(x): x for x in a.root_calques()}
    schema = racines["schéma:appris"]
    nature_role = a.vocabulary_id("rôle")
    r = {nom: a.resolve_name_as("vocabulaire", nom, schema, nature_role) for nom in ROLES_CALQUE}
    inv = {v: k for k, v in r.items()}
    sortie = []
    for x in a.calque_members(racines["appris"]):
        d = {inv[ro]: a.name(v) for ro, v in a.parts(x) if ro in inv}
        d["employée_à"] = {a.name(c): n for c, n in a.links_in_family(x, 1, r["employée_à"])}
        sortie.append(d)
    return sortie


# ═══════════════════════════════ 7. les listes avec les fonctions apprises ═══════════════════════════════

class Fonction:
    """Une fonction apprise telle que les listes l'offrent."""

    def __init__(self, d: dict):
        self.nom = d["nom"]
        self.valeur = "appris:" + d["nom"]
        self.motif = depuis_json(d["motif"])
        self.racine = d["racine"]
        self.sites_dom = Counter(d["sites_domaine"])
        self.sites_cor = Counter(d["sites_corpus"])
        self.d = d


class ListesAppris:
    """Enveloppe des tuteurs (`listes.Tuteurs` ou `enonce.TuteursEnonce`, sans les modifier) : la liste des gabarits d'une place reçoit
    une option `appris:<nom>` par fonction apprise dont la racine est permise. Score = part_entiers × ((1 − λ) · part au corpus + λ · part
    dans MBPP train) à cette place (λ = la part du domaine des tuteurs) ; une fonction jamais vue à cette place garde `REPLI` fois sa part
    sur toutes les places ; avec le tuteur de l'énoncé, × exp(relèvement de l'événement `g:appris:<nom>` par les mots de l'énoncé)."""

    REPLI = 0.05

    def __init__(self, base, appris: dict | None, avec_enonce: bool = True):
        self._b = base
        self.fonctions = [Fonction(d) for d in (appris or {}).get("fonctions", [])]
        self.par_lab: dict = defaultdict(list)
        for f in self.fonctions:
            self.par_lab[f.motif.lab].append(f)
        self.tot_dom = Counter((appris or {}).get("totaux_domaine", {}))
        self.tot_cor = Counter((appris or {}).get("totaux_corpus", {}))
        self.sum_dom = sum(self.tot_dom.values()) or 1
        self.sum_cor = sum(self.tot_cor.values()) or 1
        self._cache: dict = {}
        self.assoc_dom = self.assoc_cor = None
        if avec_enonce and self.fonctions and hasattr(base, "releve"):
            self.assoc_dom, self.assoc_cor = associations_appris(appris)

    def __getattr__(self, k):
        return getattr(self._b, k)

    def pour_tache(self, tache: dict):
        self._b.pour_tache(tache)
        self._cache.clear()
        return self

    def _releve(self, e: str) -> float:
        b = self._b
        mots = getattr(b, "mots_enonce", None)
        if not mots or self.assoc_dom is None:
            return 0.0
        s = 0.0
        if b.beta_d:
            s += b.beta_d * self.assoc_dom.releve(e, mots, b.alpha, b.plancher, b.exclure)
        if b.beta_c and self.assoc_cor is not None:
            s += b.beta_c * self.assoc_cor.releve(e, mots, b.alpha, b.plancher)
        return max(-b.borne, min(b.borne, s))

    def score(self, f: Fonction, site: str) -> float:
        b = self._b
        lam = b.part_domaine if getattr(b, "domaine", None) is not None else 0.0
        pe = getattr(b, "part_entiers", 0.9)
        pd = f.sites_dom.get(site, 0) / self.tot_dom[site] if self.tot_dom.get(site) else 0.0
        pc = f.sites_cor.get(site, 0) / self.tot_cor[site] if self.tot_cor.get(site) else 0.0
        s = pe * ((1 - lam) * pc + lam * pd)
        if s <= 0:
            g = (1 - lam) * sum(f.sites_cor.values()) / self.sum_cor + lam * sum(f.sites_dom.values()) / self.sum_dom
            s = pe * self.REPLI * g
        return s * math.exp(self._releve("g:" + f.valeur))

    def formes(self, site: str, racines: frozenset | None = None):
        cle = (site, racines)
        if cle not in self._cache:
            from tuteurs import Option
            base = self._b.formes(site, racines)
            if not self.fonctions:
                self._cache[cle] = base
            else:
                ajout = [Option(f.valeur, self.score(f, site), "appris") for f in self.fonctions
                         if racines is None or f.racine in racines]
                sortie = list(base) + ajout
                sortie.sort(key=lambda o: (-o.score, str(o.valeur)))
                self._cache[cle] = sortie
        return self._cache[cle]


def associations_appris(appris: dict):
    """Les comptes mots de l'énoncé ↔ fonction apprise employée, sur MBPP train (un document par tâche, toutes les tâches de train
    comptées même sans fonction apprise) et sur les docstrings des fonctions courtes du corpus."""
    from code_sachable.enonce import Association, mots_de_l_enonce
    from code_sachable.taches import lire
    par_tache: dict = defaultdict(set)
    for f in appris["fonctions"]:
        for t in f["taches"]:
            par_tache[t].add("g:appris:" + f["nom"])
    dom = Association()
    for t in lire("mbpp-full"):
        if t["cote"] in ("train", "prompt") and t.get("analysable"):
            dom.ajouter(t["id"], mots_de_l_enonce(t.get("enonce", ""), t["entree"]), {"·"} | par_tache.get(t["id"], set()))
    cor = Association()
    chemin = CONNAISSANCE / "c4" / "taches-corpus-court.jsonl"
    if chemin.exists():
        for l in chemin.open(encoding="utf-8"):
            t = json.loads(l)
            if t.get("enonce"):
                cor.ajouter(None, mots_de_l_enonce(t["enonce"], t["entree"]), {"·"} | par_tache.get(t["id"], set()), garder=False)
    return dom, cor


# ═══════════════════════════════ 8. la mesure : la profondeur avec et sans le calque ═══════════════════════════════

class Env:
    """Une expression mesurée : son nœud de structure (`couverture.Noeud`, enfants = des `Env`), ses choix de feuille propres, et les
    fonctions apprises qui la couvrent (rang de l'option, enveloppes des paramètres, nom)."""

    __slots__ = ("noeud", "evs", "alts", "_memo")

    def __init__(self, noeud, evs):
        self.noeud, self.evs, self.alts, self._memo = noeud, evs, [], {}

    def feuilles(self) -> list:
        return list(self.evs) + [x for c in self.noeud.enfants for x in c.feuilles()]

    def meilleur(self, n) -> tuple:
        """(exprimable à n, nombre de choix du chemin le plus court, fonctions apprises employées). Trois chemins : le gabarit entier
        (1 + toutes les feuilles), l'étage (1 + feuilles propres + le meilleur de chaque enfant), une fonction apprise (1 + le
        meilleur de chaque paramètre)."""
        if n in self._memo:
            return self._memo[n]
        from code_sachable.couverture import _dans
        opts = []
        nd = self.noeud
        fe = self.feuilles()
        if _dans(nd.r_entier, n) and all(_dans(r, n) for _, r, _, _ in fe):
            opts.append((1 + len(fe), ()))
        if _dans(nd.r_etage, n) and all(_dans(r, n) for _, r, _, _ in self.evs):
            sub = [c.meilleur(n) for c in nd.enfants]
            if all(o for o, _, _ in sub):
                opts.append((1 + len(self.evs) + sum(c for _, c, _ in sub), tuple(x for _, _, u in sub for x in u)))
        for r, params, nom in self.alts:
            if _dans(r, n):
                sub = [p.meilleur(n) for p in params]
                if all(o for o, _, _ in sub):
                    opts.append((1 + sum(c for _, c, _ in sub), (nom,) + tuple(x for _, _, u in sub for x in u)))
        res = (True, *min(opts, key=lambda o: (o[0], len(o[1])))) if opts else (False, 1 + len(fe), ())
        self._memo[n] = res
        return res


def mesureur_appris(T, avec_fonctions: bool = True):
    """Le `couverture.Mesureur` de C2, où chaque expression peut aussi s'écrire par une fonction apprise (sous-classe : `couverture.py`
    n'est pas modifié)."""
    from code_sachable.couverture import COUPES, Mesureur, _dans, rang

    class MesureurAppris(Mesureur):
        def mesurer(self, tache: dict) -> dict:
            self._pile: list = []
            self._env: dict = {}
            try:
                self._contexte = contexte_du_module(ast.parse(tache["code"]), tache.get("setup", ""))
            except SyntaxError:
                self._contexte = Contexte()
            return super().mesurer(tache)

        def ev(self, sorte, r, detail, taille):
            if self._pile:
                self._pile[-1].append((sorte, r, detail, taille))
            else:
                super().ev(sorte, r, detail, taille)

        def _structure(self, e, site, racines, portee):
            self._pile.append([])
            noeud = super()._structure(e, site, racines, portee)
            w = Env(noeud, self._pile.pop())
            self._env[id(e)] = w
            fonctions = getattr(self.T, "par_lab", None)
            if avec_fonctions and fonctions and isinstance(e, ast.expr) and not isinstance(getattr(e, "ctx", None), (ast.Store, ast.Del)):
                try:
                    fo = canoniser(e, self._contexte)
                except (Impossible, RecursionError):
                    fo = None
                if fo is not None:
                    for f in fonctions.get(fo.lab, ()):
                        liaison: dict = {}
                        if apparier(f.motif, fo, liaison):
                            params = [self._env.get(id(liaison[i].ast)) for i in sorted(liaison)]
                            if all(p is not None for p in params):
                                w.alts.append((rang(self.T.formes(site, racines), f.valeur), params, f.nom))
            return w

        def resultat(self, tache: dict) -> dict:
            sortie = {"id": tache["id"], "jeu": tache["jeu"], "cote": tache["cote"], "pas": self.k, "exprimable": {}, "choix": {},
                      "appris": {}}
            for n in COUPES:
                cle = str(n) if n else "∞"
                ok = all(_dans(r, n) for _, r, _, _ in self.evenements)
                total = len(self.evenements)
                emplois: list = []
                for st in self.structures:
                    if isinstance(st, Env):
                        o, c, u = st.meilleur(n)
                    else:
                        o, c, u = st.manque(n) is None, st.choix(n), ()
                    ok = ok and o
                    total += c
                    emplois += list(u)
                sortie["exprimable"][cle] = ok
                sortie["choix"][cle] = total
                sortie["appris"][cle] = emplois
            sortie["couvrables"] = sorted({nom for w in self._env.values() for _, _, nom in w.alts})
            return sortie

    return MesureurAppris(T)


def agreger_profondeur(res: list[dict]) -> dict:
    n = len(res) or 1
    sortie: dict = {"tâches": len(res)}
    for c in ("20", "100", "∞"):
        ex = [r for r in res if r["exprimable"][c]]
        ch = sorted(r["choix"][c] for r in ex)
        sortie[f"N = {c}"] = {"exprimables": len(ex), "part": round(len(ex) / n, 4),
                              "choix médian (exprimables)": ch[len(ch) // 2] if ch else None,
                              "avec une fonction apprise": sum(1 for r in ex if r["appris"][c])}
    return sortie


def mesurer_profondeur(T_base, appris: dict | None, taches: list[dict]) -> tuple[dict, list[dict]]:
    T = ListesAppris(T_base, appris)
    M = mesureur_appris(T, avec_fonctions=bool(appris and appris.get("fonctions")))
    res = []
    for t in taches:
        try:
            res.append(M.mesurer(t))
        except (SyntaxError, RecursionError):
            pass
    return agreger_profondeur(res), res


def taches_mbpp(cote: str) -> list[dict]:
    from code_sachable.taches import appliquer_protocole, lire
    return [appliquer_protocole(t, "A") for t in lire("mbpp-full")
            if t["cote"] == cote and t.get("analysable") and t.get("reference_verte", True)]


def tuteurs_c2():
    """La variante principale de C2 (`corpus+demande+mbpp-train`)."""
    from code_sachable.couverture import regler
    from code_sachable.listes import ComptesDomaine, Tuteurs
    from code_sachable.taches import lire
    T = Tuteurs()
    regler(T, "corpus+demande+mbpp-train", ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train"]))
    return T


def garder_k(appris: dict, k: int | None) -> dict:
    return dict(appris, fonctions=appris["fonctions"][:k] if k else appris["fonctions"])


def mesurer(journal=print, coupes_k=(25, 50, 100, 200, None)) -> dict:
    """La profondeur des références de MBPP (validation pour choisir le nombre de fonctions offertes, puis test) avec et sans le calque,
    pour les deux tuteurs : C2 (variante principale) et l'énoncé (C4 suite)."""
    from code_sachable.enonce import tuteurs_enonce
    appris = json.loads((SORTIE / "appris.json").read_text(encoding="utf-8"))
    Tc2 = tuteurs_c2()
    Ten = tuteurs_enonce(base=Tc2)
    val, test = taches_mbpp("validation"), taches_mbpp("test")
    bilan: dict = {"fonctions": len(appris["fonctions"])}
    for nom_t, Tb in (("C2", Tc2), ("énoncé", Ten)):
        b = bilan[nom_t] = {}
        sans_v, _ = mesurer_profondeur(Tb, None, val)
        b["validation sans"] = sans_v
        journal(f"{nom_t} validation sans : {json.dumps(sans_v, ensure_ascii=False)}")
        meilleur, crit = None, None
        for k in coupes_k:
            a, _ = mesurer_profondeur(Tb, garder_k(appris, k), val)
            b[f"validation k = {k or 'tout'}"] = a
            x = (a["N = 20"]["part"] + a["N = 100"]["part"], -(a["N = ∞"]["choix médian (exprimables)"] or 0))
            journal(f"{nom_t} validation k = {k or 'tout'} : N = 20 / 100 / ∞ {a['N = 20']['part']:.1%} / {a['N = 100']['part']:.1%} / "
                    f"{a['N = ∞']['part']:.1%}, choix médian {a['N = ∞']['choix médian (exprimables)']}")
            if crit is None or x > crit:
                meilleur, crit = k, x
        b["k retenu (validation)"] = meilleur or "tout"
        sans, r_sans = mesurer_profondeur(Tb, None, test)
        avec, r_avec = mesurer_profondeur(Tb, garder_k(appris, meilleur), test)
        tout, r_tout = mesurer_profondeur(Tb, appris, test)
        b["test sans"], b["test avec (k retenu)"], b["test avec (toutes)"] = sans, avec, tout
        for nom_m, r in (("sans", r_sans), ("avec", r_avec), ("toutes", r_tout)):
            with (SORTIE / f"mesure-{nom_t}-test-{nom_m}.jsonl").open("w", encoding="utf-8") as f:
                for x in r:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
        par_id = {x["id"]: x for x in r_sans}
        for nom_m, r in (("k retenu", r_avec), ("toutes", r_tout)):
            devenues = {c: sorted(x["id"] for x in r if x["exprimable"][c] and not par_id[x["id"]]["exprimable"][c])
                        for c in ("20", "100", "∞")}
            perdues = {c: sorted(x["id"] for x in r if not x["exprimable"][c] and par_id[x["id"]]["exprimable"][c])
                       for c in ("20", "100", "∞")}
            communs = [(par_id[x["id"]]["choix"]["∞"], x["choix"]["∞"]) for x in r
                       if x["exprimable"]["∞"] and par_id[x["id"]]["exprimable"]["∞"]]
            b[f"comparaison ({nom_m})"] = {
                "devenues exprimables": devenues, "perdues": perdues,
                "choix à N = ∞ sur les mêmes tâches (somme sans → avec)": [sum(a for a, _ in communs), sum(c for _, c in communs)],
                "tâches raccourcies à N = ∞": sum(1 for a, c in communs if c < a), "tâches communes": len(communs)}
            journal(f"{nom_t} test {nom_m} : devenues exprimables {[len(v) for v in devenues.values()]}, perdues "
                    f"{[len(v) for v in perdues.values()]}, raccourcies {b[f'comparaison ({nom_m})']['tâches raccourcies à N = ∞']}")
        journal(f"{nom_t} test sans : {json.dumps(sans, ensure_ascii=False)}")
        journal(f"{nom_t} test avec (k = {meilleur or 'tout'}) : {json.dumps(avec, ensure_ascii=False)}")
        journal(f"{nom_t} test avec (toutes) : {json.dumps(tout, ensure_ascii=False)}")
    (SORTIE / "mesure-profondeur.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


# ═══════════════════════════════ 9. le solveur avec les fonctions apprises offertes ═══════════════════════════════

def solveur_appris(T: ListesAppris, budget: int, temps_max: float):
    """Le solveur de l'énoncé (`enonce.solveur_enonce`, celui de C4 suite) dont les listes de gabarits contiennent les fonctions
    apprises : choisir `appris:<nom>` à un trou d'expression écrit `<nom>(⟨?⟩, …)`, chaque paramètre devenant un trou d'expression à
    la place qu'il occupe dans le motif (`Call.args`, `comprehension.iter`…) ; le programme rendu commence par les définitions des
    fonctions apprises qu'il emploie (il s'exécute seul dans le bac)."""
    from code_sachable.enonce import solveur_enonce
    from code_sachable.solveur import Trou
    base = solveur_enonce(T, "tuteurs", budget, temps_max)
    fonctions = {f.nom: f for f in T.fonctions}

    class SolveurAppris(type(base)):
        def _constructible(self, g, profondeur):
            if isinstance(g, str) and g.startswith("appris:"):
                return profondeur < 2
            return super()._constructible(g, profondeur)

        def _modele(self, valeur, site, profondeur):
            if isinstance(valeur, str) and valeur.startswith("appris:"):
                f = fonctions[valeur[len("appris:"):]]
                n = f.d["parametres"]
                sites = f.d.get("sites_parametres") or ["Call.args"] * n
                trous = tuple(Trou("expr", i + 1, site=sites[i], profondeur=profondeur + 1) for i in range(n))
                return (f"{f.nom}(" + ", ".join(f"__h{i + 1}__" for i in range(n)) + ")", trous, n, 0)
            return super()._modele(valeur, site, profondeur)

        def rendre(self, e):
            prog = super().rendre(e)
            emplois = [f for nom, f in fonctions.items() if nom + "(" in prog]
            if not emplois:
                return prog
            imports = sorted({i for f in emplois for i in f.d["imports"]})
            return "".join(i + "\n" for i in imports) + "".join(f.d["source"] for f in emplois) + prog

    base.__class__ = SolveurAppris
    return base


def _ouvrier_solveur(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    _limiter_memoire()
    from code_sachable.bac import Bac
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    from code_sachable.recherche import tache_du_protocole
    from code_sachable.solveur import tests_du_filtre
    appris = json.loads((SORTIE / "appris.json").read_text(encoding="utf-8")) if a["avec"] else None
    if appris and a.get("k"):
        appris = garder_k(appris, a["k"])
    T = ListesAppris(tuteurs_enonce(), appris)
    S = solveur_appris(T, a["budget"], a["temps"])
    oracle = lire_oracle("mbpp-full")
    taches = [tache_du_protocole(t) for t in taches_mbpp(a["cote"])]
    if a.get("limite"):
        taches = taches[:a["limite"]]
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            filtre, caches = tests_du_filtre(t)
            try:
                r = S.resoudre(t, bac, filtre)
            except Exception as x:  # noqa: BLE001
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:200]}
            if r["resolu"]:
                r.update(juger_reponse(t, r["programme"], bac))
                v = juger_strict(t, r["programme"], bac, oracle[t["id"]])
                r["verdict_strict"], r["juste_strict"] = v["verdict"], v["juste_strict"]
                r["emploie_appris"] = sorted(n for n in (x.nom for x in T.fonctions) if n + "(" in r["programme"].split("\ndef " + t["entree"])[-1])
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def lancer_solveur(avec: bool, budget: int = 1000, cote: str = "test", ouvriers: int = 2, temps: float = 60.0,
                   k: int | None = None, limite: int | None = None, journal=print) -> dict:
    """Le solveur de l'énoncé sur MBPP (protocole A), avec ou sans les fonctions apprises ; justes au juge strict et à l'ancien juge
    (challenge + différence) par budget."""
    import multiprocessing as mp
    nom = f"solveur-{'appris' if avec else 'sans'}{'-k' + str(k) if k else ''}-{cote}-b{budget}"
    chemins = [str(SORTIE / f"{nom}.part{i}.jsonl") for i in range(ouvriers)]
    a = {"avec": avec, "budget": budget, "cote": cote, "temps": temps, "k": k, "limite": limite}
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_ouvrier_solveur, args=(i, ouvriers, a, chemins[i])) for i in range(ouvriers)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    res = [json.loads(l) for c in chemins for l in open(c, encoding="utf-8")]
    with (SORTIE / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in sorted(res, key=lambda r: r["id"]):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    budgets = [b for b in (10, 100, 1000, 10_000) if b <= budget]
    verts = [r for r in res if r["resolu"]]
    bilan = {"tâches": len(res), "budget": budget, "avec fonctions apprises": avec, "k": k,
             "verts": {b: sum(1 for r in verts if r["essayes"] <= b) for b in budgets},
             "justes (juge strict)": {b: sum(1 for r in verts if r.get("juste_strict") and r["essayes"] <= b) for b in budgets},
             "justes (ancien juge)": {b: sum(1 for r in verts if r.get("juste") and r["essayes"] <= b) for b in budgets},
             "verts qui emploient une fonction apprise": sum(1 for r in verts if r.get("emploie_appris")),
             "justes stricts qui emploient une fonction apprise": sum(1 for r in verts if r.get("emploie_appris") and r.get("juste_strict")),
             "justes stricts": sorted(r["id"] for r in verts if r.get("juste_strict")),
             "erreurs": sum(1 for r in res if "erreur" in r), "secondes": round(time.perf_counter() - t0)}
    (SORTIE / f"{nom}.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(f"{nom} : {json.dumps({k2: v for k2, v in bilan.items() if k2 != 'justes stricts'}, ensure_ascii=False)}")
    return bilan


# ═══════════════════════════════ 10. le diagnostic : combien de répétition y a-t-il entre train et test ? ═══════════════════════════════

def potentiel(journal=print) -> dict:
    """Pour chaque expression (3 à 30 nœuds) des références de MBPP test : existe-t-il une expression des solutions d'entraînement
    avec laquelle elle s'anti-unifie en un motif qui économise au moins 1 / 2 / 3 choix ? Et une solution de MBPP train au moins ? C'est
    le plafond de ce qu'une bibliothèque d'expressions apprise sur ce corpus peut raccourcir (une fonction apprise demande en plus ≥ 2
    tâches d'entraînement). Lecture seule de MBPP test : rien n'en sort vers l'extraction."""
    from code_sachable.taches import lire
    sols = charger_solutions(True, journal)
    inst = [x for s in sols for x in instances(s)]
    par_lab: dict = defaultdict(list)
    for x in inst:
        par_lab[_signature(x.forme)].append(x)
        par_lab[x.forme.lab].append(x)
    tests = [t for t in lire("mbpp-full") if t["cote"] == "test" and t.get("analysable") and t.get("reference_verte", True)]
    stats: Counter = Counter()
    taches_touchees: dict = defaultdict(set)
    for k, t in enumerate(tests):
        s = Solution(-1, t["id"], "test", t["code"], t)
        for x in instances(s):
            stats["expressions"] += 1
            meilleur = {"tout": 0, "mbpp": 0}
            vus = 0
            for cle in (_signature(x.forme), x.forme.lab):
                for y in par_lab.get(cle, [])[:400]:
                    vus += 1
                    m = anti_unifier(x.forme, y.forme)
                    if m is None:
                        continue
                    liaison: dict = {}
                    if not apparier(m, x.forme, liaison):
                        continue
                    e = economie(m, x.forme, liaison)
                    meilleur["tout"] = max(meilleur["tout"], e)
                    if sols[y.sol].source in ("mbpp-ref", "solveur"):
                        meilleur["mbpp"] = max(meilleur["mbpp"], e)
            for src in ("tout", "mbpp"):
                for seuil in (1, 2, 3):
                    if meilleur[src] >= seuil:
                        stats[f"{src} ≥ {seuil}"] += 1
                        taches_touchees[f"{src} ≥ {seuil}"].add(t["id"])
    sortie = {"expressions de MBPP test (3 à 30 nœuds)": stats["expressions"],
              "part avec un motif commun qui économise ≥ k choix": {k2: round(v / max(1, stats["expressions"]), 4)
                                                                      for k2, v in stats.items() if k2 != "expressions"},
              "tâches touchées": {k2: len(v) for k2, v in taches_touchees.items()}}
    (SORTIE / "potentiel.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(sortie, ensure_ascii=False))
    return sortie


def _texte_normalise(st: ast.AST, contexte: Contexte, litteraux: bool) -> str:
    """Le texte d'une instruction (blocs compris) où chaque nom local est renommé v0, v1… dans l'ordre d'apparition (natifs et modules
    gardés) ; avec `litteraux` faux, chaque littéral devient `K`. `for i in range(len(xs)): s += xs[i]` et
    `for j in range(len(L)): t += L[j]` ont le même texte."""
    noms: dict = {}

    class N(ast.NodeTransformer):
        def visit_Name(self, n):
            if _sorte_du_nom(n.id, contexte) == "local":
                noms.setdefault(n.id, f"v{len(noms)}")
                return ast.copy_location(ast.Name(id=noms[n.id], ctx=n.ctx), n)
            return n

        def visit_arg(self, n):
            noms.setdefault(n.arg, f"v{len(noms)}")
            n.arg = noms[n.arg]
            return n

        def visit_Constant(self, n):
            return n if litteraux else ast.copy_location(ast.Name(id="K", ctx=ast.Load()), n)

    arbre = N().visit(copier(st, {}))
    try:
        return ast.unparse(arbre)
    except (ValueError, AttributeError):           # un littéral effacé dans une f-chaîne : le texte n'est plus écrivable
        return ast.dump(arbre)


def potentiel_instructions(journal=print) -> dict:
    """Le plafond des fonctions apprises sur des INSTRUCTIONS : part des instructions des références de MBPP test (une instruction
    composée compte avec tout son bloc) dont le texte, noms locaux renommés (et littéraux effacés), est identique à celui d'une
    instruction des solutions d'entraînement — une répétition exacte, sans trou. Lecture seule de MBPP test."""
    from code_sachable.taches import lire
    sols = charger_solutions(True, journal)
    vus = {True: defaultdict(set), False: defaultdict(set)}
    taches_par: dict = defaultdict(set)
    for s in sols:
        try:
            arbre = ast.parse(s.code)
        except SyntaxError:
            continue
        ctx = contexte_du_module(arbre, s.tache_dict.get("setup", ""))
        for st in ast.walk(arbre):
            if isinstance(st, ast.stmt) and not isinstance(st, (ast.FunctionDef, ast.Import, ast.ImportFrom, ast.ClassDef)):
                for lit in (True, False):
                    vus[lit][_texte_normalise(st, ctx, lit)].add(s.source)
                if s.source != "corpus-court":
                    taches_par[_texte_normalise(st, ctx, True)].add(s.tache)
    stats: Counter = Counter()
    gain: Counter = Counter()
    frequentes: Counter = Counter()
    for t in lire("mbpp-full"):
        if t["cote"] != "test" or not t.get("analysable") or not t.get("reference_verte", True):
            continue
        arbre = ast.parse(t["code"])
        ctx = contexte_du_module(arbre, t.get("setup", ""))
        couverts: set = set()
        for st in ast.walk(arbre):
            if isinstance(st, ast.stmt) and not isinstance(st, (ast.FunctionDef, ast.Import, ast.ImportFrom, ast.ClassDef)):
                # l'économie estimée d'une instruction répétée dans ≥ 2 tâches vérifiées : feuilles + formes + fins de bloc − 1 − noms locaux
                texte = _texte_normalise(st, ctx, True)
                if len(taches_par.get(texte, ())) >= 2 and id(st) not in couverts:
                    c = sum(1 for n in ast.walk(st) if isinstance(n, (ast.Name, ast.Constant, ast.Attribute, ast.keyword, ast.arg, ast.stmt)))
                    c += sum(1 for n in ast.walk(st) for ch in ("body", "orelse") if isinstance(getattr(n, ch, None), list) and getattr(n, ch)
                             and isinstance(getattr(n, ch)[0], ast.stmt))
                    locaux = {n.id for n in ast.walk(st) if isinstance(n, ast.Name) and _sorte_du_nom(n.id, ctx) == "local"}
                    g = c - 1 - len(locaux)
                    if g >= 2:
                        gain[t["id"]] += g
                        frequentes[texte[:100]] += 1
                        couverts |= {id(x) for x in ast.walk(st)}
                compose = bool(getattr(st, "body", None))
                cle = "composées" if compose else "simples"
                stats[cle] += 1
                for lit in (True, False):
                    srcs = vus[lit].get(_texte_normalise(st, ctx, lit), set())
                    if srcs:
                        stats[f"{cle} répétées ({'littéraux gardés' if lit else 'littéraux effacés'})"] += 1
                    if srcs & {"mbpp-ref", "solveur"}:
                        stats[f"{cle} répétées dans MBPP train ({'littéraux gardés' if lit else 'littéraux effacés'})"] += 1
    sortie = dict(stats)
    sortie["bibliothèque d'instructions (estimation) : tâches de test raccourcies"] = len(gain)
    sortie["bibliothèque d'instructions (estimation) : choix économisés"] = sum(gain.values())
    sortie["instructions répétées les plus fréquentes"] = dict(frequentes.most_common(25))
    journal(json.dumps(sortie, ensure_ascii=False))
    (SORTIE / "potentiel-instructions.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    return sortie


def mesurer_humaneval(k: int = 25, journal=print) -> dict:
    """Le contrôle hors de MBPP : la profondeur des 164 références de HumanEval avec et sans les k premières fonctions apprises
    (k choisi sur MBPP validation), pour les deux tuteurs."""
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.taches import appliquer_protocole, lire
    appris = json.loads((SORTIE / "appris.json").read_text(encoding="utf-8"))
    taches = [appliquer_protocole(t, "A") for t in lire("humaneval") if t.get("analysable") and t.get("reference_verte", True)]
    Tc2 = tuteurs_c2()
    bilan: dict = {"k": k}
    for nom_t, Tb in (("C2", Tc2), ("énoncé", tuteurs_enonce(base=Tc2))):
        sans, r_sans = mesurer_profondeur(Tb, None, taches)
        avec, r_avec = mesurer_profondeur(Tb, garder_k(appris, k), taches)
        par_id = {x["id"]: x for x in r_sans}
        communs = [(par_id[x["id"]]["choix"]["∞"], x["choix"]["∞"]) for x in r_avec
                   if x["exprimable"]["∞"] and par_id[x["id"]]["exprimable"]["∞"]]
        bilan[nom_t] = {"sans": sans, "avec": avec,
                        "choix à N = ∞ sur les mêmes tâches (somme sans → avec)": [sum(a for a, _ in communs), sum(c for _, c in communs)],
                        "raccourcies": sum(1 for a, c in communs if c < a)}
        journal(f"HumanEval {nom_t} : {json.dumps(bilan[nom_t], ensure_ascii=False)}")
    (SORTIE / "mesure-humaneval.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


def ecrire_python(appris: dict, chemin: Path) -> None:
    imports = sorted({i for f in appris["fonctions"] for i in f["imports"]})
    texte = '"""Les fonctions apprises (I3) : écrites par `code_sachable.abstractions`, vérifiées dans le bac."""\n\n'
    texte += "".join(i + "\n" for i in imports) + "\n"
    for f in appris["fonctions"]:
        texte += f"\n# usages : {f['usages_tous']} ; tâches : {', '.join(f['taches'][:6])}\n" + f["source"] + "\n"
    chemin.write_text(texte, encoding="utf-8")


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("commande", choices=("extraire", "mesurer", "solveur", "potentiel", "humaneval"))
    p.add_argument("--k-max", type=int, default=400)
    p.add_argument("--sans-corpus-court", action="store_true")
    p.add_argument("--sans-appris", action="store_true", help="solveur : le témoin, sans fonctions apprises")
    p.add_argument("--budget", type=int, default=1000)
    p.add_argument("--cote", default="test")
    p.add_argument("--ouvriers", type=int, default=2)
    p.add_argument("--temps", type=float, default=60.0)
    p.add_argument("--k", type=int, default=None)
    p.add_argument("--limite", type=int, default=None)
    a = p.parse_args()
    _limiter_memoire()
    SORTIE.mkdir(parents=True, exist_ok=True)
    if a.commande == "extraire":
        brut, sols = extraire(a.k_max, not a.sans_corpus_court)
        appris = verifier(brut, sols)
        for f in appris["fonctions"]:
            f.pop("_usages", None)
        ecrire_python(appris, SORTIE / "appris.py")
        appris["calque"] = ecrire_calque(appris, SORTIE / "appris.rkyv")
        (SORTIE / "appris.json").write_text(json.dumps(appris, ensure_ascii=False, indent=1), encoding="utf-8")
    elif a.commande == "humaneval":
        mesurer_humaneval(a.k or 25)
    elif a.commande == "potentiel":
        potentiel()
        potentiel_instructions()
    elif a.commande == "solveur":
        lancer_solveur(not a.sans_appris, a.budget, a.cote, a.ouvriers, a.temps, a.k, a.limite)
    else:
        mesurer()


if __name__ == "__main__":
    main()
