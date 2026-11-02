"""G1 b des tuteurs (docs/PLAN-TUTEUR.md §2) : la suite du groupe G1 (code, règles et flux de données).

À quoi ça sert : G1 (`g1_code_regles.py`) a construit douze tuteurs ; plusieurs étaient limités par ce qu'il ne savait pas de la valeur
manipulée. Ce module branche sur eux ce que C0 et C1 (`connaissance/successions.py`, `connaissance/typage.py`) ont rangé depuis :

- **les types de C1** (typeshed, paquets tiers relus, modules du dépôt) dans les cas 23 (garde avant usage), 31 (muter ou rendre),
  34 (attributs de `self`), 38 (`await`). Exemple réel : `m = re.match(p, s)` ; G1 lisait le corps de `re.match` dans `re/__init__.py`
  (`return _compile(pattern, flags).match(string)`, une méthode écrite en C) et concluait « ne rend jamais None » — faux. C1 lit la
  signature de typeshed (`stdlib/re.pyi` : `def match(...) -> Match[str] | None`) : « peut rendre None », exact ;
- **les successions de C0** dans les cas 27 (portée) et 34 (attributs) : ranger les noms visibles par le compte de succession au
  contexte. Exemple : à `if ⟨?⟩:`, une variable `m` produite juste avant par `re.match` et jamais lue depuis est le nom le plus probable,
  parce qu'après `re.match` le premier usage est `⟨si.condition⟩` dans la majorité des cas au train ;
- **le cas 18 sur les opérations d'un commit** (définition avant usage, import avant appel), et **le cas 8 au-delà de l'import et du
  paramètre** (renommer, changer un type de retour) : plus bas dans ce module.

Les tuteurs de G1 sont importés, jamais réécrits : une variante « types » reçoit le même contexte que G1, plus le fait que C1 ajoute.
"""

from __future__ import annotations

import ast
import math
from collections import Counter

from connaissance import typage as ty
from tuteurs import Option
from tuteurs import g1_code_regles as g

INFINI = 10 ** 6


# ═══════════════════════════════ C1 : le type d'un appel, lu à la demande ═══════════════════════════════

class AnalyseParesseuse(ty.Analyse):
    """L'inférence de types de C1 (`typage.Analyse`), sur l'arbre `ast` d'un `g.Fichier`, appel par appel.

    À quoi ça sert : `typage.Analyse` type TOUS les appels d'un fichier à sa construction ; les tuteurs n'en demandent que quelques-uns
    (le producteur d'une variable, l'appelé d'un `await`). Celle-ci ne type rien d'avance et partage l'arbre du `Fichier` de G1 (mêmes
    nœuds, donc mêmes positions).
    Exemple : `an = AnalyseParesseuse(index, "pkg.mod", F)` ; `an.appel_de(appel)` → `Appel(cible="re.match", valeur={"re.Match"})`.
    Ce qu'elle fait : retrouve la pile des portées et la classe d'un nœud en remontant `_parent` (comme `Analyse._parcourir` les
    passerait), puis appelle `Analyse.appel`.
    """

    def __init__(self, index: ty.Index, module: str, F: g.Fichier):
        self.ix, self.module = index, module
        self.arbre = F.arbre
        octets = F.texte.encode("utf-8")
        debuts, i = [0], octets.find(b"\n")
        while i >= 0:
            debuts.append(i + 1)
            i = octets.find(b"\n", i + 1)
        self.debuts_de_ligne = debuts
        self.appels = {}
        self._locaux = {}
        self._pile_types = set()

    def pile_de(self, n) -> tuple[list, str | None]:
        """La pile des portées (module, puis fonctions et lambdas englobantes) et le nom qualifié de la classe, au nœud `n`."""
        chemin = []
        x = n
        while x is not None:
            chemin.append(x)
            x = getattr(x, "_parent", None)
        chemin.reverse()
        pile, classe = [self.arbre], None
        for a, c in zip(chemin, chemin[1:]):
            if isinstance(a, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                dehors = list(getattr(a, "decorator_list", [])) + a.args.defaults + [d for d in a.args.kw_defaults if d is not None]
                if not any(c is d for d in dehors):
                    pile.append(a)
            elif isinstance(a, ast.ClassDef):
                if any(c is d for d in a.decorator_list + a.bases):
                    continue
                q = f"{classe}.{a.name}" if classe else f"{self.module}.{a.name}"
                classe = q if (len(pile) == 1 or classe) else None
        return pile, classe

    def appel_de(self, appel: ast.Call) -> ty.Appel:
        pile, classe = self.pile_de(appel)
        try:
            return self.appel(appel, pile, classe)
        except RecursionError:
            return ty.Appel(raison="récursion")

    def type_de_l_expression(self, e) -> set[str]:
        pile, classe = self.pile_de(e)
        try:
            return self.type_de(e, pile, classe)
        except RecursionError:
            return set()

    def symbole(self, ap: ty.Appel | None) -> ty.Symbole | None:
        """Le symbole que vise un appel résolu (fonction ou classe de l'index), ou rien."""
        if ap is None or ap.cible is None:
            return None
        return self.ix.fonctions.get(ap.cible) or self.ix.classes.get(ap.cible)


def surcharges_compatibles(s: ty.Symbole, appel: ast.Call) -> list:
    """Les signatures (surcharges `@overload`, branches de version) d'une fonction compatibles avec le nombre d'arguments et les mots-clés
    d'un appel ; toutes si aucune ne l'est.

    Exemple : `d.get(k)` → la surcharge `def get(self, key, default=None, /) -> _VT | None` ; `d.get(k, 0)` → les deux autres
    (`-> _VT`, `-> _VT | _T`)."""
    noeuds = [n for n in s.noeuds if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if any(isinstance(a, ast.Starred) for a in appel.args) or any(k.arg is None for k in appel.keywords):
        return noeuds
    npos = len(appel.args)
    kws = {k.arg for k in appel.keywords}
    ok = []
    for n in noeuds:
        a = n.args
        pos = a.posonlyargs + a.args
        statique = any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in n.decorator_list)
        if s.classe and pos and not statique and pos[0].arg in ("self", "cls"):
            pos = pos[1:]
        nmin = len(pos) - len(a.defaults)
        nmax = INFINI if a.vararg else len(pos)
        if npos > nmax:
            continue
        noms = {x.arg for x in pos} | {x.arg for x in a.kwonlyargs}
        if any(x.arg not in kws for x in pos[npos:max(npos, nmin)]):
            continue
        if not a.kwarg and any(k not in noms for k in kws):
            continue
        if any(d is None and x.arg not in kws for x, d in zip(a.kwonlyargs, a.kw_defaults)):
            continue
        # un paramètre annoté `None` (la surcharge « sans défaut » de `dict.get`) n'accepte pas un littéral autre que None
        if any(isinstance(v, ast.Constant) and v.value is not None and isinstance(x.annotation, ast.Constant)
               and x.annotation.value is None for x, v in zip(pos, appel.args)):
            continue
        ok.append(n)
    return ok or noeuds


def nature_none(ann) -> str | None:
    """Ce qu'une annotation de retour dit de `None` : « toujours » (`-> None`), « possible » (`X | None`, `Optional[X]`), « maybe »
    (`MaybeNone` de typeshed : peut-être `None`, sans obliger à le vérifier), « jamais » (une autre annotation) ; rien sans annotation.

    Exemple : `Match[str] | None` → « possible » ; `None` → « toujours » ; `str` → « jamais »."""
    if ann is None:
        return None
    if isinstance(ann, ast.Constant):
        if ann.value is None:
            return "toujours"
        if isinstance(ann.value, str):
            try:
                return nature_none(ast.parse(ann.value, mode="eval").body)
            except SyntaxError:
                return "jamais"
        return "jamais"
    if isinstance(ann, ast.Name):
        return {"None": "toujours", "MaybeNone": "maybe"}.get(ann.id, "jamais")
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        return combiner_natures([nature_none(ann.left), nature_none(ann.right)])
    if isinstance(ann, ast.Subscript):
        tete = ann.value.id if isinstance(ann.value, ast.Name) else ann.value.attr if isinstance(ann.value, ast.Attribute) else ""
        args = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
        if tete == "Optional":
            return "possible"
        if tete == "Union":
            return combiner_natures([nature_none(a) for a in args])
        if tete == "Annotated":
            return nature_none(args[0])
    return "jamais"


def combiner_natures(natures: list) -> str | None:
    """Plusieurs branches (une union, ou plusieurs surcharges) : toutes « toujours » → « toujours » ; un `None` d'un côté, une valeur de
    l'autre → « possible » ; sinon « maybe » s'il y en a un, sinon « jamais »."""
    natures = [x for x in natures if x is not None]
    if not natures:
        return None
    if all(x == "toujours" for x in natures):
        return "toujours"
    if any(x in ("toujours", "possible") for x in natures):
        return "possible"
    if "maybe" in natures:
        return "maybe"
    return "jamais"


IMMUABLES = frozenset({"builtins.str", "builtins.bytes", "builtins.tuple", "builtins.int", "builtins.float", "builtins.complex",
                       "builtins.bool", "builtins.frozenset", "datetime.date", "datetime.datetime", "datetime.time",
                       "datetime.timedelta", "decimal.Decimal", "fractions.Fraction"})
ATTENDABLES = ("Coroutine", "Awaitable", "Future", "Task", "AsyncGenerator", "AsyncIterator")


class Typage:
    """Ce que C1 dit d'un fichier tenu à part ou compté : l'index de son projet (typeshed + paquets tiers + les autres fichiers du
    dépôt), l'analyse paresseuse de ses appels, et les arbres complets des fichiers du dépôt (l'index de C1 jette les corps).

    Exemple : `T = Typage(index, F, "pkg.mod", ix_projet, arbres_projet)` ; `T.fait_none(appel)` → « possible » pour `re.match(…)`.
    """

    def __init__(self, index: ty.Index, F: g.Fichier, module: str, arbres_du_projet: dict | None = None):
        self.ix = index
        self.F = F
        self.module = module
        self.an = AnalyseParesseuse(index, module, F)
        self.arbres = arbres_du_projet or {}
        self.arbres.setdefault(module, F.arbre)

    # --- ce que le corps dit, quand la signature ne dit rien ---

    def definition_du_corps(self, s: ty.Symbole):
        """Le `def` complet d'une fonction sans annotation : dans un fichier du dépôt (arbre gardé), ou dans les paquets tiers lus dans
        takalaya (`g.Bibliotheque`)."""
        reste = s.qual[len(s.module) + 1:] if s.qual.startswith(s.module + ".") else None
        if not reste:
            return None
        if s.source == "dépôt":
            arbre = self.arbres.get(s.module)
            corps = arbre.body if arbre is not None else []
            n = None
            for nom in reste.split("."):
                n = next((x for x in corps if isinstance(x, g.DEFS + (ast.ClassDef,)) and x.name == nom), None)
                if n is None:
                    return None
                corps = n.body
            return n if isinstance(n, g.DEFS) else None
        if g.BIBLIOTHEQUE is not None:
            d = g.BIBLIOTHEQUE.definition(s.module, reste)
            return d if isinstance(d, g.DEFS) else None
        return None

    # --- cas 23 : peut-il rendre None ? ---

    def fait_none(self, appel: ast.Call) -> tuple[str | None, str]:
        """(nature, d'où) : la nature de `None` dans ce que rend l'appel. Une classe appelée rend son instance (« jamais ») ; une fonction
        annotée : ses surcharges compatibles (`nature_none`) ; une fonction sans annotation : son corps (`g.peut_rendre_none`) ; rien sinon.
        Exemple : `re.match(p, s)` → (« possible », « typeshed-stdlib ») ; `d.get(k)` sur un `dict` → (« possible », …)."""
        ap = self.an.appel_de(appel)
        s = self.an.symbole(ap)
        if s is None:
            return None, ap.raison or "non résolu"
        if s.sorte == "classe":
            return "jamais", s.source
        surch = surcharges_compatibles(s, appel)
        natures = [nature_none(n.returns) for n in surch]
        if any(x is not None for x in natures):
            return combiner_natures(natures), s.source
        d = self.definition_du_corps(s)
        if d is not None:
            r = g.peut_rendre_none(d)
            if r is not None:
                return ("possible" if r else "jamais"), s.source + ", corps"
        return None, s.source + ", ni annotation ni corps"

    # --- cas 31 : muter ou rendre ---

    def fait_methode(self, appel: ast.Call | None, recepteur=None, methode: str | None = None) -> tuple[str | None, str | None]:
        """(sorte, classe) d'une méthode appelée sur une valeur typée : « rend None » (toutes ses surcharges annotées `-> None` :
        `list.sort`, `list.append`, `dict.update`), « valeur neuve » (une méthode d'un type immuable qui rend une valeur : `str.strip`,
        `str.replace`, `tuple.count`), « rend une valeur » (annotée, autre chose que `None`, sur un type modifiable : `dict.pop`) ; rien si
        C1 ne connaît pas la méthode. Sans appel écrit (`y = sorted(x)` où l'on veut juger `x.sort()`), le type de `recepteur` et
        `methode` suffisent."""
        if appel is not None:
            s = self.an.symbole(self.an.appel_de(appel))
            surch = surcharges_compatibles(s, appel) if s is not None and s.sorte == "fonction" else []
        else:
            s = None
            for t in sorted(self.an.type_de_l_expression(recepteur)):
                m = self.an.membre(t, methode)
                if m is not None and m.sorte == "fonction":
                    s = m
                    break
            surch = [n for n in s.noeuds if isinstance(n, g.DEFS)] if s is not None else []
        if s is None or s.sorte != "fonction" or not s.classe or not surch:
            return None, None
        natures = [nature_none(n.returns) for n in surch]
        if any(x is None for x in natures):
            return None, s.classe
        if all(x == "toujours" for x in natures):
            return "rend None", s.classe
        if all(x == "jamais" for x in natures):
            return ("valeur neuve" if s.classe in IMMUABLES else "rend une valeur"), s.classe
        return None, s.classe

    # --- cas 34 : les membres d'une classe ---

    def qual_de_classe(self, c: ast.ClassDef) -> str | None:
        """Le nom qualifié d'une classe du fichier dans l'index (`pkg.mod.Classe`, `pkg.mod.Externe.Interne`) ; rien pour une classe
        définie dans une fonction (C1 ne la range pas)."""
        noms = [c.name]
        p = getattr(c, "_parent", None)
        while p is not None and not isinstance(p, ast.Module):
            if isinstance(p, ast.ClassDef):
                noms.append(p.name)
            elif isinstance(p, g.DEFS + (ast.Lambda,)):
                return None
            p = getattr(p, "_parent", None)
        q = self.module + "." + ".".join(reversed(noms))
        return q if q in self.ix.classes else None

    def membres_de_classe(self, c: ast.ClassDef) -> frozenset:
        """Les noms qu'une instance de la classe a d'après C1 : ses membres et ceux de ses classes de base (ordre de résolution lu dans
        l'index : typeshed, paquets tiers, autres fichiers du dépôt), `self.x` posés dans les méthodes compris."""
        q = self.qual_de_classe(c)
        if q is None:
            return frozenset()
        try:
            noms = set()
            for x in self.ix.mro(q):
                if x != "builtins.object":          # `__class__`, `__dict__`, `__eq__`… de `object` : 23 noms que toute classe a
                    # ni les `__dunder__` des bases (`__call__`, `__hash__` de `unittest.TestCase`) : on ne les lit pas par `self.`
                    noms |= {m for m in self.ix.classes[x].membres if not m.startswith("<")
                             and not (m.startswith("__") and m.endswith("__") and x != q)}
            return frozenset(noms)
        except RecursionError:
            return frozenset()

    # --- cas 38 : une coroutine ? ---

    def fait_coroutine(self, appel: ast.Call) -> tuple[bool | str | None, str]:
        """(vrai | « attendable » | faux | rien, d'où) : l'appelé est un `async def` (vrai), un `def` annoté qui rend un
        `Awaitable` / `Future` / `Task` (« attendable » : `asyncio.gather`, `loop.run_in_executor`), un autre `def` ou une classe (faux)."""
        ap = self.an.appel_de(appel)
        s = self.an.symbole(ap)
        if s is None:
            return None, ap.raison or "non résolu"
        if s.sorte == "classe":
            return False, s.source
        surch = surcharges_compatibles(s, appel)
        if any(isinstance(n, ast.AsyncFunctionDef) for n in surch):
            return True, s.source
        if any(n.returns is not None and any(a in ast.unparse(n.returns) for a in ATTENDABLES) for n in surch):
            return "attendable", s.source
        return False, s.source


# ═══════════════════════════════ les événements de G1, enrichis du fait de C1 ═══════════════════════════════
# Chaque fonction refait la boucle de G1 À L'IDENTIQUE (mêmes événements, même ordre, même contexte) et ajoute le fait de C1 ;
# `tests/test_tuteurs_g1b_code_regles_suite.py` vérifie que le contexte sans les clés ajoutées est celui de G1.

CLES_AJOUTEES = ("c1", "c1_source", "rend_none_g1", "coroutine_g1", "fait_type", "classe_type", "hérités_c1")


def fait_combine_23(rend_none_g1, nature_c1: str | None):
    """Le fait « peut rendre None » du cas 23 une fois C1 branché : la signature typée d'abord (« possible » ou « toujours » → vrai,
    « jamais » → faux, « maybe » → « maybe »), le corps lu par G1 sinon."""
    if nature_c1 in ("possible", "toujours"):
        return True
    if nature_c1 == "jamais":
        return False
    if nature_c1 == "maybe":
        return "maybe"
    return rend_none_g1


def evenements_23_types(F: g.Fichier, T: Typage | None) -> list:
    """Les événements de `g.evenements_23` ; le contexte reçoit en plus `c1` (la nature de None dans la signature de l'appelé),
    `c1_source`, `rend_none_g1` (le fait de G1) et `rend_none` devient le fait combiné (`fait_combine_23`)."""
    sortie = []
    portees = [(f, c) for f, c in F.fonctions()] + [(F.arbre, None)]
    for racine, classe in portees:
        noeuds = g.Fichier.noeuds_de_portee(racine)
        noms = {}
        for n in noeuds:
            if isinstance(n, ast.Name):
                noms.setdefault(n.id, []).append(n)
        for n in noeuds:
            if not (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                    and isinstance(n.value, ast.Call)):
                continue
            v = n.targets[0].id
            apres = g.fin(n)
            usage = next((u for u in noms.get(v, []) if isinstance(u.ctx, ast.Load) and g.pos(u) >= apres), None)
            if usage is None:
                continue
            prod = g.texte_pointe(n.value.func)
            dern = g.dernier_nom(n.value.func)
            if dern is None:
                continue
            r_g1 = g.rend_none_du_producteur(F, n.value, classe)
            nature, source = T.fait_none(n.value) if T is not None else (None, "sans C1")
            ctx = {"producteur": prod or ("?." + dern), "dernier": dern, "rend_none": fait_combine_23(r_g1, nature),
                   "rend_none_g1": r_g1, "c1": nature, "c1_source": source}
            sortie.append((ctx, g.categorie_d_usage(usage)))
    return sortie


def contexte_g1_23(ctx: dict) -> dict:
    """Le contexte tel que G1 l'avait (le fait de G1 seul)."""
    return {"producteur": ctx["producteur"], "dernier": ctx["dernier"], "rend_none": ctx["rend_none_g1"]}


def evenements_31_types(F: g.Fichier, T: Typage | None) -> list:
    """Les événements de `g.evenements_31` (code réel, attendu « tel quel »), avec `fait_type` (la sorte de la méthode lue dans C1) et
    `classe_type`."""
    sortie = []
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            p = n._parent
            cible_x = isinstance(p, ast.Assign) and len(p.targets) == 1 and \
                ast.dump(p.targets[0]).replace("Store()", "Load()") == ast.dump(n.func.value)
            fait, classe = T.fait_methode(n) if T is not None else (None, None)
            sortie.append(({"méthode": n.func.attr, "place": g.place_d_un_appel(n), "cible_est_x": cible_x, "fait_type": fait,
                            "classe_type": classe}, "tel quel"))
    return sortie


def mutations_31_types(F: g.Fichier, T: Typage | None) -> list:
    """Les erreurs fabriquées de `g.mutations_31`, avec le fait de C1 sur la méthode : pour `y = sorted(x)` → `y = x.sort()`, la méthode
    `sort` du type de `x` ; pour les deux autres, la méthode appelée elle-même."""
    sortie = []
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("sorted",) and len(n.args) == 1 \
                and isinstance(n.args[0], (ast.Name, ast.Attribute)) and not isinstance(n._parent, ast.Expr):
            fait, classe = T.fait_methode(None, n.args[0], "sort") if T is not None else (None, None)
            sortie.append(({"méthode": "sort", "place": "valeur", "cible_est_x": False, "mutation": "sorted→sort", "fait_type": fait,
                            "classe_type": classe}, "sorted(x)"))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            p = n._parent
            if isinstance(p, ast.Assign) and len(p.targets) == 1 and \
                    ast.dump(p.targets[0]).replace("Store()", "Load()") == ast.dump(n.func.value):
                fait, classe = T.fait_methode(n) if T is not None else (None, None)
                sortie.append(({"méthode": n.func.attr, "place": "instruction", "cible_est_x": False, "mutation": "x = x.m()→x.m()",
                                "fait_type": fait, "classe_type": classe}, "x = x.m()"))
            elif isinstance(p, ast.Expr) and isinstance(n.func.value, ast.Name):
                fait, classe = T.fait_methode(n) if T is not None else (None, None)
                sortie.append(({"méthode": n.func.attr, "place": "valeur", "cible_est_x": True, "mutation": "x.m()→x = x.m()",
                                "fait_type": fait, "classe_type": classe}, "x.m() seul"))
    return sortie


def evenements_34_types(F: g.Fichier, T: Typage | None) -> list:
    """Les événements de `g.evenements_34` ; la classe reçoit en plus `hérités_c1` (les membres que C1 lui connaît, bases comprises)."""
    sortie = g.evenements_34(F)
    if not sortie:
        return sortie
    classes = [n for n in ast.walk(F.arbre) if isinstance(n, ast.ClassDef)]
    # `g.evenements_34` parcourt les classes dans l'ordre d'`ast.walk` et ne garde que celles qui lisent `self.X` : on retrouve la
    # classe de chaque événement par l'identité de son dictionnaire `classe` (partagé par les lectures d'une même classe)
    par_classe: dict[int, dict] = {}
    i = 0
    for c in classes:
        lectures = sum(1 for f in c.body if isinstance(f, g.DEFS) and f.args.args and f.args.args[0].arg == "self"
                       for n in ast.walk(f) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                       and n.value.id == "self" and isinstance(n.ctx, ast.Load))
        if not lectures:
            continue
        cd = sortie[i][0]["classe"]
        if id(cd) not in par_classe:
            cd["hérités_c1"] = T.membres_de_classe(c) if T is not None else frozenset()
            cd["producteurs"] = tuple(x for x in [g.texte_pointe(b) for b in c.bases] + [c.name] if x and x != "object")
            par_classe[id(cd)] = cd
        i += lectures
    return sortie


def evenements_38_types(F: g.Fichier, T: Typage | None) -> list:
    """Les événements de `g.evenements_38` ; `coroutine` devient le fait combiné (C1 d'abord, G1 sinon), `coroutine_g1` garde celui de
    G1, `c1` / `c1_source` disent ce que C1 a lu."""
    sortie = []
    for f, classe in F.fonctions():
        if not isinstance(f, ast.AsyncFunctionDef):
            continue
        for n in g.Fichier.noeuds_de_portee(f):
            if not isinstance(n, ast.Call):
                continue
            dern = g.dernier_nom(n.func)
            if dern is None:
                continue
            p = n._parent
            attendu = "await" if isinstance(p, ast.Await) else "sans await"
            asynchrone, source = g.asynchrone_de_l_appele(F, n, classe)
            c1, c1_source = T.fait_coroutine(n) if T is not None else (None, "sans C1")
            place = "argument" if isinstance(p, (ast.Call, ast.keyword)) else "autre"
            ctx = {"appelé": g.texte_pointe(n.func) or ("?." + dern), "dernier": dern,
                   "coroutine": c1 if c1 is not None else asynchrone, "source": source if c1 is None else "C1:" + c1_source,
                   "place": place, "coroutine_g1": asynchrone, "source_g1": source, "c1": c1, "c1_source": c1_source}
            sortie.append((ctx, attendu))
    return sortie


def contexte_g1_38(ctx: dict) -> dict:
    return {"appelé": ctx["appelé"], "dernier": ctx["dernier"], "coroutine": ctx["coroutine_g1"], "source": ctx["source_g1"],
            "place": ctx["place"]}


# ═══════════════════════════════ les tuteurs « types » ═══════════════════════════════

def tuteur_garde_types(contexte: dict) -> list[Option]:
    """Cas 23 avec C1 : le même mélange de comptes que `g.tuteur_garde`, mais le fait « peut rendre None » vient d'abord de la signature
    typée de l'appelé (typeshed, paquets tiers, dépôt ; `re.match`, `dict.get` à un argument, `os.environ.get` → vrai) et les comptes
    par fait sont refaits au train avec ce fait (table `23t`)."""
    d = g.melange([g._c("23t", k) for k in g.cles_23(contexte)])
    return g.options_de({x: d.get(x, 0.0) for x in g.GARDES}, "types" if contexte.get("c1") else "comptes")


def tuteur_muter_ou_rendre_types(contexte: dict) -> list[Option]:
    """Cas 31 avec C1 : quand C1 connaît la méthode sur le type de l'objet, la réponse est exacte.
    - « rend None » (`list.sort`, `list.append`, `dict.update`) : employée comme valeur, c'est une erreur → la correction d'abord
      (`sorted(x)` pour `sort`, « x.m() seul » si la cible est l'objet lui-même) ; seule, « tel quel » ;
    - « valeur neuve » sur un type immuable (`str.strip`, `str.replace`) : seule, l'appel ne fait rien → « x = x.m() » d'abord ;
      employée comme valeur, « tel quel » ;
    - sinon (méthode inconnue, ou qui modifie ET rend une valeur, `dict.pop`) : les comptes de G1 (`g.tuteur_muter_ou_rendre`)."""
    fait, place = contexte.get("fait_type"), contexte["place"]
    if fait == "rend None":
        if place == "instruction":
            return [Option("tel quel", 1.0, "types")]
        if contexte.get("cible_est_x"):
            return [Option("x.m() seul", 1.0, "types"), Option("tel quel", 0.0, "types")]
        m = contexte["méthode"]
        if m in g.CONTREPARTIES_31:
            return [Option(g.CONTREPARTIES_31[m], 1.0, "types"), Option("x.m() puis y = x", 0.5, "types"), Option("tel quel", 0.0, "types")]
        return [Option("x.m() puis y = x", 1.0, "types"), Option("tel quel", 0.0, "types")]
    if fait == "valeur neuve":
        if place == "instruction":
            return [Option("x = x.m()", 1.0, "types"), Option("tel quel", 0.0, "types")]
        return [Option("tel quel", 1.0, "types")]
    return g.tuteur_muter_ou_rendre(contexte)


def tuteur_attributs_self_types(contexte: dict) -> list[Option]:
    """Cas 34 avec C1 : les noms hérités de G1 (classes du fichier, bibliothèque lue dans takalaya) plus les membres que C1 connaît à la
    classe (typeshed, paquets tiers, autres fichiers du dépôt), puis le rangement de G1."""
    c = dict(contexte["classe"])
    c["hérités"] = c["hérités"] | c.get("hérités_c1", frozenset())
    return g.tuteur_attributs_self({**contexte, "classe": c})


def tuteur_await_types(contexte: dict) -> list[Option]:
    """Cas 38 avec C1 : le fait coroutine vient d'abord de C1 (un `async def` de typeshed, des paquets tiers, du dépôt, ou une méthode
    `async` sur un objet typé : `session.get` d'aiohttp) ; vrai et pas en argument → « await » exact ; « attendable » (un `def` qui rend
    un `Future`) → les comptes ; les comptes par fait sont refaits au train avec ce fait (table `38t`)."""
    if contexte["coroutine"] is True and contexte["place"] == "autre":
        return [Option("await", 1.0, "types"), Option("sans await", 0.0, "types")]
    d = g.melange([g._c("38t", k) for k in g.cles_38(contexte)])
    return g.options_de({"await": d.get("await", 0.0), "sans await": d.get("sans await", 0.0)}, "comptes")


def compter_types(F: g.Fichier, T: Typage | None, C: g.Comptes) -> None:
    """Les comptes refaits au train avec le fait de C1 : `23t` (garde, fait combiné) et `38t` (await, fait combiné)."""
    for ctx, att in evenements_23_types(F, T):
        C.ajouter("23t", g.cles_23(ctx), att)
        C.divers["23 c1 " + str(ctx["c1"])] += 1
    for ctx, att in evenements_38_types(F, T):
        C.ajouter("38t", g.cles_38(ctx), att)
        C.divers["38 c1 " + str(ctx["c1"])] += 1
    C.divers["fichiers"] += 1


def projet_type(index: ty.Index, fichiers: list[tuple[str, str, bool]], courant: str | None = None) -> tuple[ty.Index, dict]:
    """L'index d'un projet : `fichiers` = [(module, texte, est un `__init__.py`)] du même dépôt, le fichier `courant` (un module) ajouté en premier (un autre
    texte du même module — une autre version du même fichier — n'est alors pas lu). Rend (index, arbres complets par module)."""
    ix = index.projet()
    arbres = {}
    ordre = sorted(fichiers, key=lambda mt: mt[0] != courant)
    for module, texte, paquet in ordre:
        if module in arbres:
            continue
        try:
            arbres[module] = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        ix.ajouter_module(module, texte, "dépôt", paquet)
    return ix, arbres


def log_securise(x: float) -> float:
    return math.log(x) if x > 0 else -50.0


# ═══════════════════════════════ cas 18 (suite) : l'ordre des opérations d'un commit ═══════════════════════════════
# De quoi on parle : un commit est écrit en opérations sur les nœuds (`code_python/differences.py`) : `créer` un nœud (ses enfants
# d'abord), `créer_calque` (une fonction, une classe), `lier` une partie d'un calque (`corps#3`), `remplacer` un nœud existant, etc. Dans
# les opérations de référence, une LECTURE d'un nom neuf est souvent créée avant sa DÉFINITION (`readme` lu avant `readme = …`), et
# le pilote, qui les imite, ne peut pas pointer le nom neuf (il n'existe pas encore dans la version). Le tuteur propose un ordre où la
# définition vient d'abord (et l'import avant l'appel), sans toucher au résultat.

CONTEXTES_DE_DEFINITION = frozenset({"écriture", "importation", "paramètre", "définition", "capture", "déclaration"})
OPS_DE_CREATION = ("créer", "créer_calque", "renommer")


def noms_du_texte(texte: str) -> set[str] | None:
    """Tous les noms qu'un fichier écrit (lus ou liés : variables, paramètres, fonctions, classes, imports) ; rien s'il ne s'analyse pas."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    noms = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name):
            noms.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            noms.add(n.name)
        elif isinstance(n, ast.arg):
            noms.add(n.arg)
        elif isinstance(n, ast.alias):
            noms.add(n.asname or n.name.split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            noms.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            noms.update(n.names)
    return noms


def references(o: dict) -> list:
    """Les nœuds neufs (`"$k"`) qu'une opération lit : ses parties, son calque, son parent, le `de` / `vers` d'un lien, etc."""
    sortie = []
    for cle in ("calque", "parent", "de", "vers", "nœud", "ancien", "nouveau"):
        x = o.get(cle)
        if isinstance(x, str) and x.startswith("$"):
            sortie.append(x)
    for _, x in o.get("parties") or []:
        if isinstance(x, str) and x.startswith("$"):
            sortie.append(x)
    return sortie


ROLES_DE_BLOC = ("corps", "sinon", "finalement", "gestionnaire", "cas")


def est_role_de_bloc(role: str) -> bool:
    return role.split("#", 1)[0] in ROLES_DE_BLOC


def cle_de_structure(o: dict, ordre_complet: bool = True):
    """Deux opérations sur la même place gardent leur ordre relatif (un `délier corps#3` puis un `lier corps#3`). Avec
    `ordre_complet=False`, un `lier` et un `délier` d'un rôle de bloc (`corps#3`) ne sont plus ordonnés entre eux : la règle (5) de
    `contraintes_d_ordre` met le `lier` d'abord, pour qu'un corps ne soit jamais vide."""
    sorte = o["op"]
    if sorte in ("lier", "délier"):
        if not ordre_complet and est_role_de_bloc(o["rôle"]):
            return ("partie", sorte, str(o["de"]), o["rôle"])
        return ("partie", str(o["de"]), o["rôle"])
    if sorte == "remplacer":
        return ("place", str(o["ancien"]))
    if sorte in ("renommer", "texte"):
        return ("place", str(o["nœud"]))
    if sorte == "attribut":
        return ("attribut", str(o["de"]), o["clé"])
    if sorte in ("déplacer", "renommer_calque"):
        return ("calque", str(o["calque"]))
    return None


def definitions_et_lectures(ops: list[dict], noms_avant: set[str], contexte_de=None) -> dict:
    """Les noms que les opérations lient (définitions) et lisent (lectures), par indice d'opération ; les noms NEUFS sont ceux qu'une
    opération lie et que le fichier d'avant n'écrivait nulle part.

    Exemple : ops = [créer nom{readme, lecture} ($1), …, créer nom{readme, écriture} ($5), …] et `readme` absent du fichier d'avant →
    neufs = {readme}, définitions = {readme: [4]}, lectures = {readme: [0]}. `contexte_de(nœud)` dit le contexte d'un nœud existant
    (pour `renommer`, qui crée une occurrence de même forme qu'un nœud du fichier d'avant)."""
    defs: dict[str, list[int]] = {}
    lectures: dict[str, list[int]] = {}
    for i, o in enumerate(ops):
        sorte, attrs = o["op"], o.get("attributs") or {}
        if sorte == "créer" and o["type"] == "nom":
            if attrs.get("contexte") in CONTEXTES_DE_DEFINITION:
                defs.setdefault(attrs.get("nom"), []).append(i)
            elif attrs.get("contexte") == "lecture":
                lectures.setdefault(attrs.get("nom"), []).append(i)
        elif sorte == "créer" and o["type"] == "nom_importé":
            defs.setdefault(attrs.get("alias") or str(attrs.get("nom", "")).split(".")[0], []).append(i)
        elif sorte == "créer_calque" and not str(o.get("nom", "<")).startswith("<"):
            defs.setdefault(o["nom"], []).append(i)
        elif sorte == "renommer_calque":
            defs.setdefault(o["nom"], []).append(i)
        elif sorte == "renommer":
            ctx = contexte_de(o["nœud"]) if contexte_de is not None else None
            if ctx in CONTEXTES_DE_DEFINITION:
                defs.setdefault(o["nom"], []).append(i)
            elif ctx == "lecture":
                lectures.setdefault(o["nom"], []).append(i)
    neufs = {x for x in defs if x and x not in noms_avant}
    return {"définitions": defs, "lectures": lectures, "neufs": neufs}


def violations_de_creation(ordre: list[int], info: dict) -> list[tuple[str, int, int]]:
    """Les lectures d'un nom neuf créées AVANT la première création de sa définition, dans l'ordre donné : [(nom, lecture, définition)]."""
    rang = {i: k for k, i in enumerate(ordre)}
    sortie = []
    for x in info["neufs"]:
        d = min(info["définitions"][x], key=lambda i: rang[i])
        for u in info["lectures"].get(x, []):
            if rang[u] < rang[d]:
                sortie.append((x, u, d))
    return sortie


def chaines_de_visibilite(ops: list[dict]) -> dict[int, list[int]]:
    """Pour chaque opération qui crée un nœud : les opérations qui le rendent visible dans le texte (le `lier` ou le `remplacer` qui
    l'attache, puis ceux qui attachent son parent neuf, jusqu'à un nœud du fichier d'avant). Un nœud créé comme partie d'un autre (un
    enfant d'un `appel`) devient visible avec lui."""
    createur = {o["id"]: i for i, o in enumerate(ops) if o["op"] in OPS_DE_CREATION}
    contenant: dict[str, str] = {}
    for o in ops:
        if o["op"] == "créer":
            for _, x in o.get("parties") or []:
                if isinstance(x, str) and x in createur:
                    contenant.setdefault(x, o["id"])
    attaches: dict[str, list[tuple[int, str | None]]] = {}
    for i, o in enumerate(ops):
        if o["op"] == "lier" and isinstance(o["vers"], str):
            attaches.setdefault(o["vers"], []).append((i, o["de"] if isinstance(o["de"], str) else None))
        elif o["op"] == "remplacer" and isinstance(o["nouveau"], str):
            attaches.setdefault(o["nouveau"], []).append((i, None))
    sortie = {}
    for ident, i in createur.items():
        chaine, x, vus = [], ident, set()
        while x is not None and x not in vus:
            vus.add(x)
            if ops[createur[x]]["op"] == "renommer":
                chaine.append(createur[x])         # visible tout de suite (il remplace un nœud du fichier) ; et avec son contenant
                if x not in contenant and x not in attaches:
                    break
            if x in contenant:
                x = contenant[x]
                continue
            suivant = None
            for j, de in attaches.get(x, []):
                chaine.append(j)
                suivant = suivant or de
            x = suivant
        sortie[i] = chaine
    return sortie


def contraintes_d_ordre(ops: list[dict], info: dict | None) -> list[set[int]]:
    """Les arêtes « a avant b » (avant[b] = ensemble des a) : (1) une opération après la création des nœuds neufs qu'elle lit ;
    (2) deux opérations sur la même place gardent leur ordre ; (3) si `info` : pour chaque nom neuf, la première définition avant chaque
    lecture, à la création ET à la visibilité (les `lier` / `remplacer` qui montrent la définition avant ceux qui montrent la lecture)."""
    avant = [set() for _ in ops]
    createur = {o["id"]: i for i, o in enumerate(ops) if o["op"] in OPS_DE_CREATION}
    derniere_place: dict = {}
    for i, o in enumerate(ops):
        for r in references(o):
            if r in createur and createur[r] != i:
                avant[i].add(createur[r])
        cle_ = cle_de_structure(o, ordre_complet=info is None)
        if cle_ is not None:
            if cle_ in derniere_place:
                avant[i].add(derniere_place[cle_])
            derniere_place[cle_] = i
    if info is not None:
        # (5) un corps n'est jamais vidé : dans un même calque, les `lier` d'un rôle de bloc avant les `délier` d'un rôle de bloc
        liers: dict[str, list[int]] = {}
        for i, o in enumerate(ops):
            if o["op"] == "lier" and est_role_de_bloc(o["rôle"]):
                liers.setdefault(str(o["de"]), []).append(i)
        for i, o in enumerate(ops):
            if o["op"] == "délier" and est_role_de_bloc(o["rôle"]):
                for a in liers.get(str(o["de"]), []):
                    avant[i].add(a)
        # (4) un nœud neuf est montré complet : chaque `lier` qui attache une partie à un nœud neuf Y passe avant les opérations qui
        # montrent Y (sa chaîne de visibilité) — sinon un `def f():` sans corps, ou `{: }` sans clé ni valeur, est rendu, et le texte
        # ne s'analyse plus
        chaines = chaines_de_visibilite(ops)
        for i, o in enumerate(ops):
            if o["op"] == "lier" and isinstance(o["de"], str) and o["de"] in createur:
                for b in chaines.get(createur[o["de"]], []):
                    if b != i and b not in avant[i]:
                        avant[b].add(i)
        for x in info["neufs"]:
            for u in info["lectures"].get(x, []):
                cu = set(chaines.get(u, []))
                # la définition qui lie cette lecture : celle qui est montrée avec elle (même instruction : la variable d'une boucle lue
                # dans son corps), sinon la première écrite ; deux définitions du même nom dans deux portées ne s'ordonnent pas entre elles
                d = min(info["définitions"][x], key=lambda j: (len(set(chaines.get(j, [])) - cu), j))
                if u != d:
                    avant[u].add(d)
                cd = set(chaines.get(d, []))
                for a in cd - cu:                   # les opérations communes (le `lier` du calque qui contient les deux) n'ordonnent rien
                    for b in cu - cd:
                        avant[b].add(a)
    return avant


def ordonner(ops: list[dict], info: dict | None) -> list[int] | None:
    """L'ordre proposé : un tri topologique des contraintes (`contraintes_d_ordre`), qui garde l'ordre d'origine partout où rien ne
    l'oblige à changer (à égalité, le plus petit indice d'origine d'abord) ; rien s'il y a un cycle."""
    import heapq
    avant = contraintes_d_ordre(ops, info)
    apres: list[list[int]] = [[] for _ in ops]
    degre = [len(a) for a in avant]
    for b, a_s in enumerate(avant):
        for a in a_s:
            apres[a].append(b)
    tas = [i for i, d in enumerate(degre) if d == 0]
    heapq.heapify(tas)
    sortie = []
    while tas:
        i = heapq.heappop(tas)
        sortie.append(i)
        for b in apres[i]:
            degre[b] -= 1
            if degre[b] == 0:
                heapq.heappush(tas, b)
    return sortie if len(sortie) == len(ops) else None


def tuteur_ordre_commit(contexte: dict) -> list[Option]:
    """Cas 18 (opérations d'un commit) : à un pas, les opérations permises — leurs nœuds neufs déjà créés, la place libre de toute
    opération antérieure en attente, et aucune lecture d'un nom neuf dont la définition attend encore. Rang : une définition d'un nom
    neuf qu'une opération restante lit d'abord, puis l'ordre d'origine.

    Contexte : {"ops", "faites" (indices déjà appliqués), "info" (`definitions_et_lectures`), "avant" (`contraintes_d_ordre(ops, info)` :
    les règles (1) à (5)), "avant témoin" (`contraintes_d_ordre(ops, None)`)}."""
    ops, faites, info, avant = contexte["ops"], contexte["faites"], contexte["info"], contexte["avant"]
    attendues = {x for x in info["neufs"] if not any(d in faites for d in info["définitions"][x])}
    lectures_en_attente = {u for x in attendues for u in info["lectures"].get(x, [])}
    definitions_utiles = {d for x in attendues if any(u not in faites for u in info["lectures"].get(x, []))
                          for d in info["définitions"][x]}
    sortie = []
    for i in range(len(ops)):
        if i in faites or not avant[i] <= faites or i in lectures_en_attente:
            continue
        sortie.append(Option(i, (1.0 if i in definitions_utiles else 0.0) - i / (10 * len(ops) + 1), "schéma"))
    return sortie


def temoin_ordre_commit(contexte: dict) -> list[Option]:
    """Le témoin : toute opération dont les nœuds neufs sont déjà créés et la place libre, dans l'ordre d'origine."""
    ops, faites = contexte["ops"], contexte["faites"]
    avant = contexte.get("avant témoin", contexte["avant"])
    return [Option(i, -i, "schéma") for i in range(len(ops)) if i not in faites and avant[i] <= faites]


def noms_non_definis(texte: str, neufs: set[str]) -> set[str] | None:
    """Les noms neufs qu'un texte lit sans les lier nulle part (ni variable, ni paramètre, ni fonction, ni classe, ni import) ; rien si
    le texte ne s'analyse pas. Ce que l'on appelle ici « l'état ne compile pas » : une lecture qui lèverait `NameError`."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    lies, lus = set(), set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name):
            (lus if isinstance(n.ctx, ast.Load) else lies).add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            lies.add(n.name)
        elif isinstance(n, ast.arg):
            lies.add(n.arg)
        elif isinstance(n, ast.alias):
            lies.add(n.asname or n.name.split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            lies.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            lies.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            lies.add(n.name)
    return {x for x in neufs if x in lus and x not in lies}


# ═══════════════════════════════ C0 : ranger les noms par le compte de succession au contexte (cas 27, 34) ═══════════════════════════════
# De quoi on parle : C0 a compté, au train, « ce qui suit quoi » ; la sorte (b) est l'usage d'une variable après l'instruction qui l'a
# produite : après `m = re.match(…)`, le premier usage de `m` est `⟨si.condition⟩` (`if m:`) ou `.group` (`m.group(1)`) ; la sorte (b.)
# ne garde que le premier usage par attribut. Contextes : ordre 2 = le producteur écrit en entier (`re.match`), ordre 1 = son dernier
# nom (`match`), ordre 0 = tout le corpus.

LECTEUR_C0 = None                       # un `connaissance.successions.Successions` (le calque `successions.rkyv`, en mmap)
_DISTRIBUTIONS: dict = {}
POIDS = {"27 frais": 1.0, "27 C0": 2.0, "34 C0": 1.0, "34 ordre 0": 0.0}     # réglés sur CommitPackFT dev par le banc


def utiliser_successions(lecteur) -> None:
    global LECTEUR_C0
    LECTEUR_C0 = lecteur
    _DISTRIBUTIONS.clear()


def distribution_c0(sorte: str, contextes: tuple) -> dict:
    """Le mélange (`g.melange`, le repli d'un modèle n-gramme) des éléments attestés par C0 aux contextes d'ordre 2, 1, 0 (un contexte
    `None` est sauté). Exemple : `distribution_c0("b", ("re.match", "match", "*"))` → {« ⟨si.condition⟩ »: 0,41, « .group »: 0,22, …}."""
    cle_ = (sorte, contextes)
    if cle_ not in _DISTRIBUTIONS:
        niveaux = []
        for ordre, texte in zip((2, 1, 0), contextes):
            niveaux.append(Counter(dict(LECTEUR_C0.attestes(sorte, ordre, texte))) if texte is not None and LECTEUR_C0 is not None
                           else None)
        if len(_DISTRIBUTIONS) > 200_000:
            _DISTRIBUTIONS.clear()
        _DISTRIBUTIONS[cle_] = g.melange(niveaux)
    return _DISTRIBUTIONS[cle_]


def p_place_apres(producteur: str, dernier: str, place: str) -> float:
    """P(le premier usage d'une variable produite par `producteur` est à cette place), lu dans C0 (sorte b) ; la place
    `⟨attribut.objet⟩` (la variable est l'objet d'un attribut : `m.⟨?⟩`) somme tous les usages `.X`."""
    d = distribution_c0("b", (producteur, dernier, "*"))
    if place == "⟨attribut.objet⟩":
        return sum(v for k, v in d.items() if k.startswith("."))
    return d.get(place, 0.0)


def tuteur_portee_successions(contexte: dict) -> list[Option]:
    """Cas 27 avec C0 : la liste de G1 (`gt.tuteur_portee` : les noms visibles, rangés par les comptes du fichier), puis, pour chaque
    variable visible PRODUITE dans la même portée par un appel et jamais lue depuis (`frais` : nom → (producteur, dernier nom)), un bonus
    `27 frais` plus `27 C0` × P(premier usage à cette place | producteur) lu dans C0. Exemple : à `if ⟨?⟩:` juste après
    `m = re.match(…)`, `m` reçoit 1 + 2 × P(⟨si.condition⟩ | re.match)."""
    from tuteurs import g1_code_regles_takalaya as gt
    scores = {o.valeur: o.score for o in gt.tuteur_portee(contexte)}
    for nom, (prod, dern) in contexte.get("frais", {}).items():
        if nom in scores:
            scores[nom] += POIDS["27 frais"] + POIDS["27 C0"] * p_place_apres(prod, dern, contexte["place"])
    return g.options_de(scores, "comptes")


def tuteur_attributs_self_successions(contexte: dict) -> list[Option]:
    """Cas 34 avec C1 et C0 : la liste de `tuteur_attributs_self_types`, chaque nom relevé de `34 C0` × P(`.nom` | producteur) lu dans
    C0 (sorte b.), le producteur étant une classe de base écrite (`forms.Form`, `threading.Thread`) ou la classe elle-même : ce qu'on lit
    d'abord sur une valeur construite par cette classe (`t = threading.Thread(…)` → `.start`, `.daemon`, `.join`)."""
    options = tuteur_attributs_self_types(contexte)
    poids = Counter()
    for p in contexte["classe"].get("producteurs", ()):
        d = distribution_c0("b.", (p, p.rsplit(".", 1)[-1], "*" if POIDS["34 ordre 0"] else None))
        for k, v in d.items():
            poids[k[1:]] = max(poids[k[1:]], v)
    return [Option(o.valeur, o.score + POIDS["34 C0"] * poids.get(o.valeur, 0.0), o.source) for o in options]


# ═══════════════════════════════ cas 8 (suite) : renommer, changer un type de retour ═══════════════════════════════
# De quoi on parle : une écriture en impose d'autres. (c) RENOMMER une définition (`def charger` → `def charger_base`, un paramètre
# `p` → `chemin`, une variable locale) impose de réécrire chaque usage du MÊME nom lié à CETTE définition — pas un homonyme d'une autre
# portée. (d) CHANGER CE QUE REND une fonction (`return x` → `return x, n`) impose de revoir chaque appelant qui EMPLOIE le résultat
# (`a = f()` → `a, n = f()`), pas ceux qui l'ignorent (`f()` seul). Le tuteur rend la liste des lignes à revisiter, exacte d'abord.

def lignes_du_nom(texte: str, nom: str) -> dict[int, int]:
    """Les lignes où `nom` est écrit comme identifiant (hors chaînes et commentaires), avec le nombre d'occurrences : lu par `tokenize`."""
    import io
    import tokenize
    sortie: Counter = Counter()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(texte).readline):
            if tok.type == tokenize.NAME and tok.string == nom:
                sortie[tok.start[0]] += 1
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return dict(sortie)


def remplacer_le_nom(ligne: str, ancien: str, nouveau: str) -> str:
    """La ligne où chaque identifiant `ancien` devient `nouveau` (les sous-mots ne sont pas touchés : `charger_tout` reste)."""
    import re
    return re.sub(rf"(?<![\w.]){re.escape(ancien)}(?!\w)|(?<=\.){re.escape(ancien)}(?!\w)", nouveau, ligne)


def definitions_qualifiees(arbre) -> dict[str, ast.AST]:
    """Chaque `def` et `class` par son nom qualifié (`Classe.methode`, `f.g`)."""
    sortie = {}

    def visiter(n, chemin):
        for c in ast.iter_child_nodes(n):
            if isinstance(c, g.DEFS + (ast.ClassDef,)):
                q = ".".join(chemin + [c.name])
                sortie.setdefault(q, c)
                visiter(c, chemin + [c.name])
            elif not isinstance(c, ast.Lambda):
                visiter(c, chemin)
    visiter(arbre, [])
    return sortie


def noms_lies_dans(f) -> set[str]:
    """Les noms qu'une fonction lie dans sa propre portée : paramètres, affectations, boucles, `with … as`, `except … as`, imports."""
    a = f.args
    noms = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs} | {x.arg for x in (a.vararg, a.kwarg) if x}
    for n in g.Fichier.noeuds_de_portee(f):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            noms.add(n.id)
        elif isinstance(n, g.DEFS + (ast.ClassDef,)) and n is not f:
            noms.add(n.name)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            noms.add(n.name)
        elif isinstance(n, ast.alias):
            noms.add(n.asname or n.name.split(".")[0])
    return noms


def _ressemble(a, b) -> bool:
    import difflib
    ta, tb = ast.unparse(a), ast.unparse(b)
    return difflib.SequenceMatcher(None, ta, tb, autojunk=False).quick_ratio() >= 0.6


def renommages(avant: str, apres: str) -> list[dict]:
    """Les renommages d'un fichier entre deux versions, trouvés par `ast` : (1) une définition (fonction, classe, méthode) qui disparaît
    de son parent pendant qu'une autre, de corps ressemblant, y apparaît ; (2) dans une fonction présente des deux côtés, un nom lié
    (paramètre, variable locale) qui disparaît pendant qu'un seul autre apparaît ; (3) au premier niveau du module, une variable de même.
    Rend [{sorte, ancien, nouveau, portée (nom qualifié, « <module> » au premier niveau)}]."""
    try:
        A, B = ast.parse(avant), ast.parse(apres)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    da, db = definitions_qualifiees(A), definitions_qualifiees(B)
    sortie, renommees = [], {}
    parents = {q.rpartition(".")[0] for q in list(da) + list(db)}
    for p in parents:
        na = {q.rpartition(".")[2]: n for q, n in da.items() if q.rpartition(".")[0] == p}
        nb = {q.rpartition(".")[2]: n for q, n in db.items() if q.rpartition(".")[0] == p}
        partis, venus = set(na) - set(nb), set(nb) - set(na)
        if len(partis) == 1 and len(venus) == 1:
            x, y = partis.pop(), venus.pop()
            if type(na[x]) is type(nb[y]) and _ressemble(na[x], nb[y]):
                parent = da.get(p)
                sorte = "méthode" if isinstance(parent, ast.ClassDef) and isinstance(na[x], g.DEFS) else \
                    "locale" if isinstance(parent, g.DEFS) else "définition"          # une fonction imbriquée : un nom local du parent
                sortie.append({"sorte": sorte, "ancien": x, "nouveau": y, "portée": p or "<module>"})
                renommees[(p + "." if p else "") + x] = (p + "." if p else "") + y
    for q, f in da.items():
        if not isinstance(f, g.DEFS):
            continue
        f2 = db.get(renommees.get(q, q))
        if not isinstance(f2, g.DEFS):
            continue
        la, lb = noms_lies_dans(f), noms_lies_dans(f2)
        partis, venus = la - lb, lb - la
        if len(partis) == 1 and len(venus) == 1:
            x, y = partis.pop(), venus.pop()
            params = {a.arg for a in f.args.posonlyargs + f.args.args + f.args.kwonlyargs}
            sortie.append({"sorte": "paramètre" if x in params else "locale", "ancien": x, "nouveau": y, "portée": q})
    ma = {n.id for s_ in A.body for n in ast.walk(s_) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
          and not isinstance(s_, g.DEFS + (ast.ClassDef,))}
    mb = {n.id for s_ in B.body for n in ast.walk(s_) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
          and not isinstance(s_, g.DEFS + (ast.ClassDef,))}
    partis, venus = ma - mb, mb - ma
    if len(partis) == 1 and len(venus) == 1:
        sortie.append({"sorte": "variable du module", "ancien": partis.pop(), "nouveau": venus.pop(), "portée": "<module>"})
    return sortie


def lignes_renommees(avant: str, apres: str, ancien: str, nouveau: str) -> list[int]:
    """L'attendu d'un renommage : les lignes du fichier d'avant qui portent `ancien` et que le commit a réécrites en `nouveau` (la ligne,
    le nom remplacé, se retrouve telle quelle dans le fichier d'après, et la ligne d'avant n'y est plus)."""
    apres_lignes = Counter(x.strip() for x in apres.splitlines())
    lignes = avant.splitlines()
    sortie = []
    for k in sorted(lignes_du_nom(avant, ancien)):
        ligne = lignes[k - 1]
        neuve = remplacer_le_nom(ligne, ancien, nouveau)
        if neuve != ligne and apres_lignes.get(neuve.strip()) and not apres_lignes.get(ligne.strip()):
            sortie.append(k)
    return sortie


def etendue_du_renommage(F: g.Fichier, r: dict) -> set[int] | None:
    """Les lignes où un renommage peut porter : pour un paramètre ou une locale de f, les lignes de f (décorateurs compris) et, pour un
    paramètre, celles des appels de f qui le nomment (`f(…, ancien=…)`) ; rien (tout le fichier) pour une définition du premier niveau,
    une méthode, une variable du module. Sert à l'attendu : une ligne réécrite hors de f appartient à un autre nom."""
    if r["sorte"] not in ("paramètre", "locale"):
        return None
    f = definitions_qualifiees(F.arbre).get(r["portée"])
    if f is None:
        return set()
    debut = min([f.lineno] + [d.lineno for d in f.decorator_list])
    lignes = set(range(debut, f.end_lineno + 1))
    if r["sorte"] == "paramètre":
        for n in ast.walk(F.arbre):
            if isinstance(n, ast.Call) and g.dernier_nom(n.func) == f.name and any(k.arg == r["ancien"] for k in n.keywords):
                lignes |= set(range(n.lineno, n.end_lineno + 1))
    return lignes


def usages_lies(F: g.Fichier, r: dict) -> tuple[list[int], list[int]]:
    """(exacts, même nom) : les lignes des usages de `r["ancien"]` liés à la définition renommée, par la portée ; puis les autres
    lignes où le même nom est écrit comme attribut d'un objet de type inconnu (`obj.ancien`), en second.
    - paramètre ou locale de la fonction f : chaque `Name` du nom dans la portée de f et des fonctions imbriquées qui ne le relient pas ;
      pour un paramètre, en plus les `f(…, ancien=…)` du fichier ;
    - définition ou variable du premier niveau : chaque `Name` du nom hors des fonctions qui le lient localement, la ligne du `def` ;
    - méthode d'une classe C : `self.ancien`, `cls.ancien`, `C.ancien` dans le fichier, la ligne du `def` ; les `x.ancien` sur un autre
      objet viennent en second."""
    x = r["ancien"]
    exacts, second = set(), set()
    defs = definitions_qualifiees(F.arbre)
    if r["sorte"] in ("paramètre", "locale"):
        f = defs.get(r["portée"])
        if f is None:
            return [], []
        pile = [f]
        while pile:
            h = pile.pop()
            for n in g.Fichier.noeuds_de_portee(h):
                if isinstance(n, ast.Name) and n.id == x:
                    exacts.add(n.lineno)
                elif isinstance(n, ast.arg) and n.arg == x:
                    exacts.add(n.lineno)
                if isinstance(n, g.DEFS + (ast.ClassDef,)) and n is not h and n.name == x:
                    exacts.add(n.lineno)                         # une fonction imbriquée renommée : la ligne de son `def`
                if isinstance(n, g.DEFS + (ast.Lambda,)) and n is not h and x not in noms_lies_dans(n):
                    pile.append(n)
            if h is f:
                for a in f.args.posonlyargs + f.args.args + f.args.kwonlyargs + [y for y in (f.args.vararg, f.args.kwarg) if y]:
                    if a.arg == x:
                        exacts.add(a.lineno)
        if r["sorte"] == "paramètre":
            nom_f = r["portée"].rpartition(".")[2]
            for n in ast.walk(F.arbre):
                if isinstance(n, ast.Call) and g.dernier_nom(n.func) == nom_f:
                    for k in n.keywords:
                        if k.arg == x:
                            exacts.add(k.lineno)
    elif r["sorte"] in ("définition", "variable du module"):
        locales = {id(f) for f, _ in F.fonctions() if x in noms_lies_dans(f)}
        for n in ast.walk(F.arbre):
            if isinstance(n, ast.Name) and n.id == x:
                h = F.def_englobante(n)
                while h is not None and not isinstance(h, ast.Module) and id(h) not in locales:
                    h = F.def_englobante(h)
                if h is None or isinstance(h, ast.Module):
                    exacts.add(n.lineno)
            elif isinstance(n, g.DEFS + (ast.ClassDef,)) and n.name == x and isinstance(n._parent, ast.Module):
                exacts.add(n.lineno)
            elif isinstance(n, ast.alias) and (n.asname or n.name) == x:
                exacts.add(n.lineno if hasattr(n, "lineno") else F.def_englobante(n).lineno)
            elif isinstance(n, ast.Attribute) and n.attr == x:
                second.add(n.lineno)
    else:                                                       # méthode
        classe = r["portée"].rpartition(".")[2]
        for n in ast.walk(F.arbre):
            if isinstance(n, ast.Attribute) and n.attr == x:
                v = n.value
                if isinstance(v, ast.Name) and v.id in ("self", "cls", classe) or \
                        isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "super":
                    exacts.add(n.lineno)
                else:
                    second.add(n.lineno)
            elif isinstance(n, g.DEFS) and n.name == x and isinstance(n._parent, ast.ClassDef) and n._parent.name == classe:
                exacts.add(n.lineno)
    return sorted(exacts), sorted(second - exacts)


def tuteur_renommer(contexte: dict) -> list[Option]:
    """Cas 8 (c) : une définition est renommée → les lignes à réécrire : les usages liés à cette définition par la portée (exact,
    `usages_lies`), puis les attributs du même nom sur un objet de type inconnu ; une option est une ligne du fichier d'avant (ou
    (fichier, ligne) pour un commit de plusieurs fichiers)."""
    exacts = contexte["exacts"]
    sortie = [Option(l, 2.0 - i * 1e-4, "schéma") for i, l in enumerate(exacts)]
    deja = set(exacts)
    sortie += [Option(l, 1.0 - i * 1e-4, "état") for i, l in enumerate(contexte["même nom"]) if l not in deja]
    return sortie


def temoin_renommer(contexte: dict) -> list[Option]:
    """Le témoin du cas 8 (c) : chaque ligne où le nom est écrit (une recherche du mot), dans l'ordre du texte."""
    return [Option(l, -i, "état") for i, l in enumerate(contexte["toutes les lignes du nom"])]


def forme_du_retour(f) -> tuple:
    """Ce qu'une fonction rend, en forme : l'annotation, et la forme de chaque `return` (`return x, n` → « n_uplet:2 », `return {…}` →
    « Dict », `return` → « rien », `return 3` → « Constant:int »)."""
    formes = set()
    for n in g.Fichier.noeuds_de_portee(f):
        if isinstance(n, ast.Return):
            v = n.value
            if v is None or isinstance(v, ast.Constant) and v.value is None:
                formes.add("rien")
            elif isinstance(v, ast.Tuple):
                formes.add(f"n_uplet:{len(v.elts)}")
            elif isinstance(v, ast.Constant):
                formes.add(f"Constant:{type(v.value).__name__}")
            else:
                formes.add(type(v).__name__)
        elif isinstance(n, (ast.Yield, ast.YieldFrom)):
            formes.add("générateur")
    return (ast.unparse(f.returns) if f.returns is not None else None, frozenset(formes))


def retour_change(fa, fb) -> bool:
    """Le type de retour a-t-il changé ? L'annotation a changé, ou une forme de `return` a changé de famille : le nombre d'éléments d'un
    n-uplet, une collection pour une autre, une valeur pour `rien` (les variations d'expression ordinaires — un nom pour un appel — ne
    comptent pas)."""
    a, b = forme_du_retour(fa), forme_du_retour(fb)
    if a[0] != b[0] and (a[0] is not None or b[0] is not None):
        return True
    fortes = lambda s_: {x for x in s_ if x.startswith(("n_uplet", "rien", "générateur", "Dict", "List", "Set", "Constant"))}
    return bool(fortes(a[1]) ^ fortes(b[1])) and bool(a[1]) and bool(b[1])


def appelants(F: g.Fichier, nom: str) -> tuple[list[int], list[int]]:
    """(résultat employé, résultat ignoré) : les lignes des appels de `nom` (`nom(…)`, `x.nom(…)`) dont la valeur est employée (affectée,
    passée, rendue, comparée) ; puis celles dont l'appel est une instruction seule (`nom(…)`)."""
    from tuteurs.g1_code_regles_takalaya import appels_par_nom
    emploi, ignore = [], []
    for n in appels_par_nom(F.arbre, nom):
        (ignore if isinstance(n._parent, ast.Expr) else emploi).append(n.lineno)
    return emploi, ignore


def tuteur_type_de_retour(contexte: dict) -> list[Option]:
    """Cas 8 (d) : ce que rend une fonction change → les appelants à revisiter : ceux qui emploient le résultat d'abord (exact : un appel
    dont la valeur est ignorée n'a pas à changer), puis les autres."""
    sortie = [Option(l, 2.0 - i * 1e-4, "schéma") for i, l in enumerate(contexte["emploi"])]
    sortie += [Option(l, 1.0 - i * 1e-4, "état") for i, l in enumerate(contexte["ignoré"]) if l not in set(contexte["emploi"])]
    return sortie


def temoin_type_de_retour(contexte: dict) -> list[Option]:
    """Le témoin du cas 8 (d) : chaque appel de la fonction, dans l'ordre du texte (sans regarder si le résultat est employé)."""
    return [Option(l, -i, "état") for i, l in enumerate(sorted(set(contexte["emploi"]) | set(contexte["ignoré"])))]
