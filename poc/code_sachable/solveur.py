"""C3 de PLAN-CODE-CONTRAINTES : le solveur sans réseau — énumérer les corps de fonction dans l'ordre des tuteurs, les filtrer par les tests.

À quoi ça sert : C2 dit quelle part des solutions est faite de choix offerts par les tuteurs ; C3 cherche effectivement une solution, sans
réseau, en ne prenant à chaque choix qu'une option de la liste du tuteur, et mesure combien de programmes il faut essayer. Les premiers
programmes verts trouvés sur MBPP train sont les démonstrations de C4 (le marcheur sur le code).

Le cas réel qui fixe les idées (MBPP test 17, « Write a function to find the perimeter of a square. », `def square_perimeter(a):`,
tests `assert square_perimeter(10)==40`…). Le solveur part du corps vide et choisit, dans l'ordre :
1. l'instruction (liste de C0 au début d'un corps de fonction) : `renvoi{valeur:opération_binaire}` (« return ⟨a ⊕ b⟩ ») ;
2. le gabarit de la valeur à la place `Return.value`, racine `BinOp` : `BinOp[*](left=Name,right=Constant:int)` (« ⟨nom⟩ * ⟨int⟩ ») ;
3. le nom à `BinOp.left` : `a` (le paramètre, premier de la liste des noms) ;
4. le littéral `Constant:int` : `4` (pris dans… l'énoncé ne le dit pas ; les entiers fréquents du corpus : 0, 1, 2, 4…) ;
5. la fin du corps (`⟨fin⟩`, permise seulement après un `return` avec valeur).
Le programme `def square_perimeter(a):\\n    return a * 4` est rendu, puis exécuté dans le bac avec les trois tests.

La recherche : meilleur d'abord sur la somme des log-scores des choix (le score d'une option est sa part dans la liste coupée aux N
premières, `COUPES`). Chaque état partiel garde la pile des trous à remplir (gauche à droite, dans l'ordre d'évaluation : la source d'une
compréhension avant sa cible, l'objet avant son attribut) ; l'expansion est paresseuse (on pousse l'option i + 1 d'un état seulement quand
l'option i sort de la file), donc les programmes complets sortent exactement dans l'ordre décroissant du score. Le **budget** est le nombre
de programmes complets distincts essayés (10, 100, 1 000, 10 000).

Deux ordres, mêmes sortes de choix : `tuteurs` (listes ordonnées par les tuteurs, coupées à N) et `grammaire` (ce que la grammaire et la
portée permettent — formes attestées à la place, noms visibles, membres du type —, coupé à N_G, sans ordre : score uniforme, ordre fixé
par un hachage). La différence entre les deux, au même budget, est ce que l'ordre des tuteurs apporte.
"""

from __future__ import annotations

import ast
import hashlib
import heapq
import json
import math
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.listes import DEBUT, FIN, ComptesDomaine, Portee, Tuteurs, Variable, ecrit, portee_du_contexte  # noqa: E402
from tuteurs import Option  # noqa: E402

SORTIE = RACINE_POC / "data" / "connaissance" / "c2c3"
COUPES = {"instr": 10, "expr": 10, "nom": 8, "attr": 8, "lit": 8, "kw": 4, "cible": 3, "op": 4, "module": 8, "nom_importe": 8}
COUPES_GRAMMAIRE = {"instr": 60, "expr": 60, "nom": 200, "attr": 200, "lit": 30, "kw": 30, "cible": 3, "op": 13, "module": 60,
                    "nom_importe": 60}
INSTR_MAX = 6          # instructions par programme
PROFONDEUR_MAX = 2     # blocs imbriqués
ETAGES_MAX = 2         # étages imbriqués dans une expression
LOT = 64
POPS_MAX = 600_000     # sorties de file par tâche (borne de mémoire)

PH = re.compile(r"__h(\d+)__")
PB = re.compile(r"^__b(\d+)__$")
PA = re.compile(r"\ba(\d+)\b")            # les paramètres neufs d'un lambda (`lambda a1: …`)
OPS_BIN = {"+": ast.Add, "-": ast.Sub, "*": ast.Mult, "/": ast.Div, "//": ast.FloorDiv, "%": ast.Mod, "**": ast.Pow, "<<": ast.LShift,
           ">>": ast.RShift, "|": ast.BitOr, "^": ast.BitXor, "&": ast.BitAnd, "@": ast.MatMult}
OPS_UN = {"not": ast.Not, "-u": ast.USub, "+u": ast.UAdd, "~": ast.Invert}
OPS_BOOL = {"and": ast.And, "or": ast.Or}
OPS_CMP = {"==": ast.Eq, "!=": ast.NotEq, "<": ast.Lt, "<=": ast.LtE, ">": ast.Gt, ">=": ast.GtE, "is": ast.Is, "is not": ast.IsNot,
           "in": ast.In, "not in": ast.NotIn}
CHAMPS_LISTES = {"args", "keywords", "elts", "values", "keys", "comparators", "generators", "ifs", "targets"}
NON_PRIS = ("JoinedStr", "FormattedValue", "Await", "Yield", "YieldFrom", "NamedExpr", "Lambda[*]")


# ═══════════════════════════════ les gabarits relus : texte → arbre à trous ═══════════════════════════════

def analyser_gabarit(g: str):
    """`BinOp[*](left=Name,right=Constant:int)` → ("BinOp", "", "*", None, [("left", (…)), ("right", (…))]) ; `?` (trou d'étage) et
    `~` (None d'une liste) restent des chaînes."""
    pos = 0

    def noeud():
        nonlocal pos
        if g.startswith("?", pos) or g.startswith("~", pos):
            pos += 1
            return g[pos - 1]
        if g.startswith("keyword**", pos):
            cls, pos = "keyword**", pos + 9
        else:
            m = re.compile(r"[A-Za-z_]+").match(g, pos)
            cls, pos = m.group(0), m.end()
        ctx = ""
        if pos < len(g) and g[pos] in "*-" and cls != "keyword**":
            ctx, pos = g[pos], pos + 1
        op = None
        if pos < len(g) and g[pos] == "[":
            fin = g.index("]", pos)
            op, pos = g[pos + 1:fin], fin + 1
        sorte = None
        if pos < len(g) and g[pos] == ":":
            m = re.compile(r"[A-Za-z_]+").match(g, pos + 1)
            sorte, pos = m.group(0), m.end()
        enfants = []
        if pos < len(g) and g[pos] == "(":
            pos += 1
            while True:
                m = re.compile(r"[a-z_]+").match(g, pos)
                champ = m.group(0)
                pos = m.end() + 1          # '='
                enfants.append((champ, noeud()))
                if g[pos] == ",":
                    pos += 1
                    continue
                pos += 1                   # ')'
                break
        return (cls, ctx, op, sorte, enfants)

    return noeud()


@dataclass
class Trou:
    """Un trou d'un état partiel. `sorte` : instr, expr, nom, nom_local, cible, attr, lit, kw, op, module, nom_importe ; ou une marque
    sans choix : lier (portée après une instruction), sauver / restaurer (portée d'une compréhension ou d'un lambda), rendu."""
    sorte: str
    hid: int = 0
    site: str = ""
    racines: frozenset | None = None
    ref: str = ""              # un gabarit de texte à trous : le récepteur d'un attribut, l'appelé d'un mot-clé, la source…
    ref2: str = ""
    noms: tuple = ()
    place: str = ""
    f2: str = DEBUT
    f1: str = DEBUT
    profondeur: int = 0
    seulement_neuf: bool = False


class Constructeur:
    """Fabrique l'arbre ast d'un gabarit avec des trous `__hK__` et la liste ordonnée de ses trous (ordre d'évaluation)."""

    def __init__(self, prochain: int, frais: int, profondeur_etage: int):
        self.prochain = prochain
        self.frais = frais
        self.profondeur_etage = profondeur_etage
        self.trous: list[Trou] = []

    def id(self) -> int:
        self.prochain += 1
        return self.prochain

    def place_nom(self, sorte: str, **kw) -> ast.Name:
        h = self.id()
        self.trous.append(Trou(sorte, h, **kw))
        return ast.Name(id=f"__h{h}__", ctx=ast.Load())

    def construire(self, spec, site: str):
        if spec == "?":
            if self.profondeur_etage >= ETAGES_MAX:
                raise ValueError("étages")
            h = self.id()
            self.trous.append(Trou("expr", h, site=site, profondeur=self.profondeur_etage + 1))
            return ast.Name(id=f"__h{h}__", ctx=ast.Load())
        if spec == "~":
            return None
        cls, ctx, op, sorte, enfants = spec
        if cls in ("JoinedStr", "FormattedValue", "Await", "Yield", "YieldFrom", "NamedExpr") or (cls == "Lambda" and op == "*"):
            raise ValueError(cls)
        ctx_ast = ast.Store() if ctx == "*" else ast.Del() if ctx == "-" else ast.Load()
        if cls == "Name":
            if ctx == "*":
                n = self.place_nom("cible", site=site)
                n.ctx = ast.Store()
                return n
            return self.place_nom("nom", site=site)
        if cls == "Constant":
            if sorte == "NoneType":
                return ast.Constant(value=None)
            return self.place_nom("lit", site=sorte)
        if cls == "Attribute":
            valeur = self.construire(dict(enfants)["value"], "Attribute.value")
            h = self.id()
            self.trous.append(Trou("attr", h, ref=ast.unparse(valeur)))
            return ast.Attribute(value=valeur, attr=f"__h{h}__", ctx=ctx_ast)
        if cls == "Call":
            func = self.construire(dict(enfants)["func"], "Call.func")
            args, kws = [], []
            for champ, e in enfants:
                if champ == "args":
                    args.append(self.construire(e, "Call.args"))
                elif champ == "keywords":
                    kws.append(self.construire_kw(e, ast.unparse(func)))
            return ast.Call(func=func, args=args, keywords=kws)
        if cls in ("ListComp", "SetComp", "GeneratorExp", "DictComp"):
            m = self.id()
            self.trous.append(Trou("sauver", m))
            gens = []
            for champ, e in enfants:
                if champ == "generators":
                    _, _, _, _, ge = e
                    d = {}
                    for c2, e2 in ge:
                        d.setdefault(c2, []).append(e2)
                    it = self.construire(d["iter"][0], "comprehension.iter")
                    cible = self.construire(d["target"][0], "comprehension.target")
                    for t in self.trous:
                        if t.sorte == "cible" and t.site == "comprehension.target":
                            t.seulement_neuf = True
                    self.trous.append(Trou("lier", ref=ast.unparse(cible), ref2=ast.unparse(it), site="pour"))
                    ifs = [self.construire(x, "comprehension.ifs") for x in d.get("ifs", [])]
                    gens.append(ast.comprehension(target=cible, iter=it, ifs=ifs, is_async=0))
            d = dict(enfants)
            if cls == "DictComp":
                k = self.construire(d["key"], "DictComp.key")
                v = self.construire(d["value"], "DictComp.value")
                noeud = ast.DictComp(key=k, value=v, generators=gens)
            else:
                elt = self.construire(d["elt"], f"{cls}.elt")
                noeud = getattr(ast, cls)(elt=elt, generators=gens)
            self.trous.append(Trou("restaurer", m))
            return noeud
        if cls == "Lambda":
            n = int(op)
            noms = []
            for _ in range(n):
                self.frais += 1
                noms.append(f"a{self.frais}")
            m = self.id()
            self.trous.append(Trou("sauver", m))
            self.trous.append(Trou("lier", noms=tuple(noms), site="noms"))
            corps = self.construire(dict(enfants)["body"], "Lambda.body")
            self.trous.append(Trou("restaurer", m))
            return ast.Lambda(args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=x) for x in noms], kwonlyargs=[], kw_defaults=[],
                                                 defaults=[]), body=corps)
        classe = getattr(ast, cls)
        champs: dict = {}
        for champ, e in enfants:
            sous = self.construire(e, f"{cls}.{champ}")
            if champ in CHAMPS_LISTES:
                champs.setdefault(champ, []).append(sous)
            else:
                champs[champ] = sous
        for champ in classe._fields:
            if champ not in champs:
                champs[champ] = [] if champ in CHAMPS_LISTES else None
        if "ctx" in classe._fields:
            champs["ctx"] = ctx_ast
        if cls == "BinOp":
            champs["op"] = OPS_BIN[op]()
        elif cls == "UnaryOp":
            champs["op"] = OPS_UN[op]()
        elif cls == "BoolOp":
            champs["op"] = OPS_BOOL[op]()
        elif cls == "Compare":
            champs["ops"] = [OPS_CMP[o]() for o in op.split(",")]
        return classe(**{k: v for k, v in champs.items() if k in classe._fields})

    def construire_kw(self, e, appele: str):
        if e == "?" or e == "~":
            raise ValueError("kw")
        cls, _, _, _, enfants = e
        if cls == "keyword**":
            return ast.keyword(arg=None, value=self.construire(dict(enfants)["value"], "keyword.value"))
        h = self.id()
        self.trous.append(Trou("kw", h, ref=appele))
        return ast.keyword(arg=f"__h{h}__", value=self.construire(dict(enfants)["value"], "keyword.value"))


# ═══════════════════════════════ les instructions : forme courte → modèle de lignes ═══════════════════════════════

def analyser_forme(forme: str) -> tuple[str, list[tuple[str, str, bool]]]:
    """`affectation{cible:nom,valeur:appel}` → ("affectation", [("cible", "nom", False), ("valeur", "appel", False)])."""
    if "{" not in forme:
        return forme, []
    t, reste = forme.split("{", 1)
    enfants = []
    for m in reste.rstrip("}").split(","):
        role, typ = m.split(":")
        enfants.append((role, typ.rstrip("+"), typ.endswith("+")))
    return t, enfants


# une instruction sans effet (une docstring, `pass`) : un programme qui la contient équivaut au même sans elle ; le solveur ne la propose pas
SANS_EFFET = {"instruction_expression{valeur:littéral}", "passer"}
INSTRUCTIONS_PRISES = {"renvoi", "affectation", "affectation_augmentée", "si", "boucle_pour", "boucle_tant_que",
                       "instruction_expression", "interrompre", "continuer", "passer", "import", "import_depuis"}


# ═══════════════════════════════ l'état et la recherche ═══════════════════════════════

@dataclass
class Etat:
    logp: float
    remplis: dict
    pile: tuple
    portee: Portee
    sauvegardes: dict
    instructions: int = 0
    a_rendu: bool = False
    prochain: int = 0
    frais: int = 0
    choix: tuple = ()
    options: list | None = None


class Solveur:
    def __init__(self, tuteurs: Tuteurs, ordre: str = "tuteurs", budget: int = 10_000, temps_max: float = 120.0):
        self.T = tuteurs
        self.ordre = ordre
        self.budget = budget
        self.temps_max = temps_max
        # C4c : combien de programmes verts garder avant de s'arrêter (1 = le solveur de C3, arrêt au premier vert ; plus = la
        # recherche continue jusqu'au budget et rend tous les verts, que le critique de `critique.py` départage)
        self.verts_max = 1
        self.coupes = COUPES if ordre == "tuteurs" else COUPES_GRAMMAIRE
        self._parse: dict[str, object] = {}
        self._listes: dict = {}            # listes d'instructions et de gabarits, qui ne dépendent pas de la tâche

    # --- l'état initial ---

    def depart(self, tache: dict) -> Etat:
        self.tache = tache
        self._memo: dict = {}
        self.T.pour_tache(tache)
        self.spec = []
        for r in tache["litteraux"]:
            try:
                self.spec.append(ast.literal_eval(r))
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                pass
        p = portee_du_contexte(tache.get("setup", ""), Portee().lier(Variable(tache["entree"], "global")), self.T)
        types, elements = tache.get("types_parametres") or [], tache.get("types_elements") or []
        for i, nom in enumerate(tache["parametres"]):
            t, el = self.T.type_du_parametre(types[i] if i < len(types) else [], elements[i] if i < len(elements) else [])
            p = p.lier(Variable(nom.lstrip("*"), "paramètre", t, el))
        return Etat(0.0, {}, (Trou("instr", 0, place="fonction.corps"),), p, {}, prochain=0)

    # --- les listes ---

    def _coupe(self, sorte: str, options: list[Option]) -> list[tuple]:
        n = self.coupes[sorte]
        if self.ordre != "tuteurs":
            options = sorted(options, key=lambda o: hashlib.blake2b(repr(o.valeur).encode(), digest_size=4).digest())[:n]
            return [(o.valeur, -math.log(len(options)), i + 1) for i, o in enumerate(options)] if options else []
        options = options[:n]
        total = sum(o.score for o in options) or 1.0
        return [(o.valeur, math.log(max(o.score, 1e-12) / total), i + 1) for i, o in enumerate(options)]

    def _grammaire_instr(self, place: str) -> list[Option]:
        """Les formes que la place accepte (toutes celles attestées à cette place dans le corpus, contexte d'ordre 0), sans ordre."""
        return [Option(e, 1.0, "grammaire") for e, _ in self.T.S.attestes("c", 0, place)] + [Option(FIN, 1.0, "grammaire")]

    def options(self, e: Etat) -> list[tuple]:
        """Les options du trou en haut de la pile : [(valeur, log-score, rang dans la liste)] ; mémorisées pour la tâche par ce dont
        elles dépendent (la place et la portée pour un nom, le récepteur rendu et la portée pour un attribut…)."""
        t = e.pile[0]
        s = t.sorte
        if s == "nom":
            cle = (s, t.site, e.portee)
        elif s == "nom_local":
            cle = (s, e.portee)
        elif s == "cible":
            cle = (s, t.seulement_neuf, t.site, e.portee, e.frais)
        elif s in ("attr", "kw"):
            cle = (s, self.rendre_expr(t.ref, e.remplis), e.portee if s == "attr" else None)
        elif s == "lit":
            cle = (s, t.site)
        elif s in ("op", "module", "module_from"):
            cle = (s,)
        elif s == "nom_importe":
            cle = (s, e.remplis.get(t.ref))
        else:
            return self._options(e)
        if cle not in self._memo:
            self._memo[cle] = self._options(e)
        return self._memo[cle]

    def _options(self, e: Etat) -> list[tuple]:
        t = e.pile[0]
        T = self.T
        if t.sorte == "instr":
            cle = ("instr", t.f2, t.f1, t.place)
            if cle not in self._listes:
                brut = T.instructions(t.f2, t.f1, t.place) if self.ordre == "tuteurs" else self._grammaire_instr(t.place)
                garde = []
                for o in brut:
                    if o.valeur == FIN:
                        garde.append((o, "fin"))
                        continue
                    typ, enfants = analyser_forme(o.valeur)
                    if typ not in INSTRUCTIONS_PRISES or any(plus for _, _, plus in enfants):
                        continue
                    if o.valeur in SANS_EFFET:
                        continue
                    bloc = typ in ("si", "boucle_pour", "boucle_tant_que")
                    if typ == "si":
                        p_sinon = T.G.si_avec_sinon.get(True, 1) / (sum(T.G.si_avec_sinon.values()) or 2)
                        garde.append((Option(o.valeur, o.score * (1 - p_sinon), o.source), "bloc"))
                        garde.append((Option(o.valeur + "+sinon", o.score * p_sinon, o.source), "bloc"))
                    else:
                        garde.append((o, "bloc" if bloc else "simple"))
                if self.ordre == "tuteurs":
                    garde.sort(key=lambda x: -x[0].score)
                self._listes[cle] = garde
            garde = []
            for o, genre in self._listes[cle]:
                if genre == "fin":
                    if t.f1 == DEBUT or (t.profondeur == 0 and not e.a_rendu):
                        continue
                elif e.instructions >= INSTR_MAX or (genre == "bloc" and t.profondeur >= PROFONDEUR_MAX):
                    continue
                garde.append(o)
                if self.ordre == "tuteurs" and len(garde) >= self.coupes["instr"]:
                    break
            return self._coupe("instr", garde)
        if t.sorte == "expr":
            cle = ("expr", t.site, t.racines, t.profondeur >= ETAGES_MAX)
            if cle not in self._listes:
                brut = T.formes(t.site, t.racines) if self.ordre == "tuteurs" else T._formes(T.G, t.site, t.racines, 0.5)
                garde = []
                for o in brut:
                    if self._constructible(o.valeur, t.profondeur):
                        garde.append(o)
                        if self.ordre == "tuteurs" and len(garde) >= self.coupes["expr"]:
                            break
                self._listes[cle] = self._coupe("expr", garde)
            return self._listes[cle]
        if t.sorte == "nom":
            return self._coupe("nom", self._noms(t.site, e.portee))
        if t.sorte == "nom_local":
            return self._coupe("nom", [o for o in self._noms("AugAssign.target", e.portee)
                                       if (v := e.portee.chercher(o.valeur)) is not None and v.sorte != "global"])
        if t.sorte == "cible":
            neuf = f"v{e.frais + 1}"
            opts = [Option(neuf, 0.8, "neuf")]
            if not t.seulement_neuf and t.site != "For.target":          # une variable de boucle est toujours neuve
                locaux = [v for v in e.portee.locaux()]
                opts += [Option(v.nom, 0.2 / len(locaux), "état") for v in locaux]
            return self._coupe("cible", opts)
        if t.sorte == "attr":
            recepteur = self._expr(self.rendre_expr(t.ref, e.remplis))
            types = T.types_de(recepteur, e.portee)[0] if recepteur is not None else frozenset()
            brut = T.attributs(recepteur, e.portee, types)
            if self.ordre != "tuteurs":
                membres = set()
                for ty in types:
                    membres |= set(T.T.membres(ty)) if not ty.startswith("module:") else set(T.G.attributs_de_module.get(ty[7:], {}))
                brut = [Option(m, 1.0, "grammaire") for m in sorted(membres)] or brut
            return self._coupe("attr", brut)
        if t.sorte == "lit":
            return self._coupe("lit", T.litteraux("Constant:" + t.site, self.spec))
        if t.sorte == "kw":
            f = self._expr(self.rendre_expr(t.ref, e.remplis))
            appele = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else "?"
            return self._coupe("kw", T.mots_cles(appele))
        if t.sorte == "op":
            return self._coupe("op", T.augmentees())
        if t.sorte == "module":
            return self._coupe("module", [o for o in T.modules() if not o.valeur.startswith("from:")])
        if t.sorte == "module_from":
            return self._coupe("module", [Option(o.valeur[5:], o.score, o.source) for o in T.modules() if o.valeur.startswith("from:")])
        if t.sorte == "nom_importe":
            return self._coupe("nom_importe", T.noms_importables(e.remplis.get(t.ref, "")))
        raise ValueError(t.sorte)

    def _noms(self, site: str, portee: Portee) -> list[Option]:
        if self.ordre != "tuteurs":
            from code_sachable.gabarits import NATIFS
            from code_sachable.listes import NATIFS_INTERDITS
            noms = [v.nom for v in portee.variables] + sorted(n for n in NATIFS if n not in NATIFS_INTERDITS)
            return [Option(n, 1.0, "grammaire") for n in dict.fromkeys(noms)]
        return self.T.noms(site, portee)

    def _constructible(self, g: str, profondeur: int) -> bool:
        if any(x in g for x in NON_PRIS):
            return False
        if g.count("?") and profondeur >= ETAGES_MAX:
            return False
        return True

    def _expr(self, texte: str):
        if texte not in self._parse:
            try:
                self._parse[texte] = ast.parse(texte, mode="eval").body
            except SyntaxError:
                self._parse[texte] = None
        return self._parse[texte]

    # --- appliquer une option ---

    def appliquer(self, e: Etat, valeur, logp: float, rang_: int, n_options: int) -> Etat | None:
        t = e.pile[0]
        reste = e.pile[1:]
        remplis = dict(e.remplis)
        choix = e.choix + ((t.sorte, valeur, rang_, n_options),)
        n = replace(e, logp=e.logp + logp, remplis=remplis, pile=reste, choix=choix, options=None)
        if t.sorte == "instr":
            if valeur == FIN:
                remplis[t.hid] = None
                return n
            return self._instruction(n, t, valeur)
        if t.sorte == "expr":
            modele = self._modele(valeur, t.site, t.profondeur)
            if modele is None:
                return None
            texte, trous, n_ids, n_frais = modele
            o, f = n.prochain, n.frais

            def renum(s: str) -> str:
                s = PH.sub(lambda m: f"__h{int(m.group(1)) + o}__", s)
                return PA.sub(lambda m: f"a{int(m.group(1)) + f}", s) if n_frais else s

            remplis[t.hid] = ("expr", renum(texte))
            n.prochain, n.frais = o + n_ids, f + n_frais
            n.pile = tuple(replace(x, hid=x.hid + o, ref=renum(x.ref), ref2=renum(x.ref2),
                                   noms=tuple(renum(y) for y in x.noms)) for x in trous) + reste
            return n
        if t.sorte == "cible" and valeur.startswith("v") and valeur[1:].isdigit() and int(valeur[1:]) == e.frais + 1:
            n.frais = e.frais + 1
        remplis[t.hid] = ("feuille", valeur)
        return n

    def _modele(self, valeur: str, site: str, profondeur: int):
        """Le gabarit construit une fois, numéroté à partir de 0 : (texte à trous, trous, nombre d'ids, nombre de noms neufs) ;
        `appliquer` le renumérote (décalage des `__hK__` et des paramètres `aK` de lambda). None si le gabarit n'est pas constructible."""
        cle = ("m", valeur, site, profondeur)
        if cle not in self._parse:
            try:
                c = Constructeur(0, 0, profondeur)
                noeud = c.construire(analyser_gabarit(valeur), site)
                self._parse[cle] = (ast.unparse(ast.fix_missing_locations(noeud)), tuple(c.trous), c.prochain, c.frais)
            except (ValueError, KeyError, AttributeError, TypeError, IndexError):
                self._parse[cle] = None
        return self._parse[cle]

    def _instruction(self, n: Etat, t: Trou, valeur: str) -> Etat | None:
        sinon = valeur.endswith("+sinon")
        forme = valeur.removesuffix("+sinon")
        typ, enfants = analyser_forme(forme)
        roles = {r: ty for r, ty, _ in enfants}
        T = self.T

        def expr(site: str, role: str) -> tuple[str, Trou]:
            n.prochain += 1
            return f"__h{n.prochain}__", Trou("expr", n.prochain, site=site, racines=T.racines_du_type(roles[role]))

        def bloc(place: str) -> tuple[str, Trou]:
            n.prochain += 1
            return f"__b{n.prochain}__", Trou("instr", n.prochain, place=place, profondeur=t.profondeur + 1)

        trous: list[Trou] = []
        if typ == "renvoi":
            if "valeur" in roles:
                v, tv = expr("Return.value", "valeur")
                lignes, trous = [f"return {v}"], [tv]
                n.a_rendu = True
            else:
                lignes = ["return"]
        elif typ == "affectation":
            if "cible" not in roles or "valeur" not in roles:
                return None
            v, tv = expr("Assign.value", "valeur")
            c, tc = expr("Assign.targets", "cible")
            lignes, trous = [f"{c} = {v}"], [tv, tc, Trou("lier", ref=c, ref2=v, site="affectation")]
        elif typ == "affectation_augmentée":
            if roles.get("cible") != "nom" or "valeur" not in roles:
                return None
            n.prochain += 1
            hc = n.prochain
            n.prochain += 1
            ho = n.prochain
            v, tv = expr("AugAssign.value", "valeur")
            lignes, trous = [f"__h{hc}__ __h{ho}__= {v}"], [Trou("nom_local", hc), Trou("op", ho), tv]
        elif typ == "si":
            if "condition" not in roles:
                return None
            c, tc = expr("If.test", "condition")
            b, tb = bloc("si.corps")
            lignes, trous = [f"if {c}:", b], [tc, tb]
            if sinon:
                b2, tb2 = bloc("si.sinon")
                lignes += ["else:", b2]
                trous.append(tb2)
        elif typ == "boucle_pour":
            if "cible" not in roles or "source" not in roles:
                return None
            s, ts = expr("For.iter", "source")
            c, tc = expr("For.target", "cible")
            b, tb = bloc("boucle_pour.corps")
            lignes, trous = [f"for {c} in {s}:", b], [ts, tc, Trou("lier", ref=c, ref2=s, site="pour"), tb]
        elif typ == "boucle_tant_que":
            c, tc = expr("While.test", "condition")
            b, tb = bloc("boucle_tant_que.corps")
            lignes, trous = [f"while {c}:", b], [tc, tb]
        elif typ == "instruction_expression":
            v, tv = expr("Expr.value", "valeur")
            lignes, trous = [v], [tv]
        elif typ in ("interrompre", "continuer", "passer"):
            lignes = [{"interrompre": "break", "continuer": "continue", "passer": "pass"}[typ]]
        elif typ == "import":
            n.prochain += 1
            h = n.prochain
            lignes, trous = [f"import __h{h}__"], [Trou("module", h), Trou("lier", ref=f"__h{h}__", site="import")]
        elif typ == "import_depuis":
            n.prochain += 1
            hm = n.prochain
            n.prochain += 1
            hn = n.prochain
            lignes = [f"from __h{hm}__ import __h{hn}__"]
            trous = [Trou("module_from", hm), Trou("nom_importe", hn, ref=hm), Trou("lier", ref=f"__h{hn}__", ref2=f"__h{hm}__",
                                                                                         site="import_depuis")]
        else:
            return None
        n.prochain += 1
        suivant = Trou("instr", n.prochain, place=t.place, f2=t.f1, f1=forme, profondeur=t.profondeur)
        n.remplis[t.hid] = ("instr", lignes, n.prochain)
        n.instructions += 1
        n.pile = tuple(trous) + (suivant,) + n.pile
        return n

    # --- les marques sans choix ---

    def avancer(self, e: Etat) -> Etat:
        T = self.T
        while e.pile and e.pile[0].sorte in ("lier", "sauver", "restaurer"):
            t = e.pile[0]
            e.pile = e.pile[1:]
            if t.sorte == "sauver":
                e.sauvegardes = {**e.sauvegardes, t.hid: e.portee}
            elif t.sorte == "restaurer":
                e.portee = e.sauvegardes[t.hid]
            elif t.site == "noms":
                for x in t.noms:
                    e.portee = e.portee.lier(Variable(x, "paramètre"))
            elif t.site in ("affectation", "pour"):
                cible = self._expr(self.rendre_expr(t.ref, e.remplis))
                valeur = self._expr(self.rendre_expr(t.ref2, e.remplis))
                e.portee = self._lier(cible, valeur, e.portee, pour=t.site == "pour")
            elif t.site == "import":
                m = e.remplis[int(PH.fullmatch(t.ref).group(1))][1]
                e.portee = e.portee.lier(Variable(m.split(".")[0], "global", frozenset({"module:" + m.split(".")[0]})))
            elif t.site == "import_depuis":
                nom = e.remplis[int(PH.fullmatch(t.ref).group(1))][1]
                mod = e.remplis[int(PH.fullmatch(t.ref2).group(1))][1]
                q = f"{mod}.{nom}"
                e.portee = e.portee.lier(Variable(nom, "global", frozenset({q}) if T.T.est_classe(q) else frozenset({"module:" + q})))
        return e

    def _lier(self, cible, valeur, portee: Portee, pour: bool) -> Portee:
        T = self.T
        if isinstance(cible, ast.Name):
            if valeur is None:
                return portee.lier(Variable(cible.id, "local"))
            t, el = T.types_de(valeur, portee)
            if pour:
                return portee.lier(Variable(cible.id, "local", el, frozenset({"builtins.str"}) if "builtins.str" in el else frozenset()))
            prod = ecrit(valeur.func) if isinstance(valeur, ast.Call) else None
            return portee.lier(Variable(cible.id, "local", t, el, prod))
        if isinstance(cible, (ast.Tuple, ast.List)):
            for x in cible.elts:
                if isinstance(x, ast.Name):
                    portee = portee.lier(Variable(x.id, "local"))
        return portee

    # --- le rendu ---

    def rendre_expr(self, texte: str, remplis: dict) -> str:
        def sub(m):
            h = int(m.group(1))
            r = remplis.get(h)
            if r is None:
                return m.group(0)
            kind, val = r[0], r[1]
            if kind == "feuille":
                return val if not val.startswith("-") else f"({val})"
            inner = self.rendre_expr(val, remplis)
            return inner if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*|__h\d+__", inner) else f"({inner})"
        return PH.sub(sub, texte)

    def rendre(self, e: Etat) -> str:
        t = self.tache
        lignes = [f"def {t['entree']}({', '.join(t['parametres'])}):"]

        def bloc(hid: int, indent: int):
            while hid is not None:
                r = e.remplis.get(hid)
                if r is None:
                    return
                _, modele, suivant = r
                for l in modele:
                    m = PB.match(l)
                    if m:
                        bloc(int(m.group(1)), indent + 1)
                    else:
                        lignes.append("    " * indent + self.rendre_expr(l, e.remplis))
                hid = suivant

        bloc(0, 1)
        return "\n".join(lignes) + "\n"

    # --- la boucle ---

    def resoudre(self, tache: dict, bac, tests_filtre: list[str], tests_caches: list[str] | None = None) -> dict:
        t0 = time.perf_counter()
        e0 = self.avancer(self.depart(tache))
        e0.options = self.options(e0)
        file: list = []
        compteur = 0

        def pousser(e: Etat, i: int):
            nonlocal compteur
            if i < len(e.options):
                compteur += 1
                heapq.heappush(file, (-(e.logp + e.options[i][1]), compteur, e, i))

        pousser(e0, 0)
        vus: set[str] = set()
        lot: list[tuple[str, Etat]] = []
        essayes = 0
        trouve = None
        pops = 0
        invalides = 0

        verts: list = []

        def tester_lot() -> None:
            nonlocal trouve, essayes
            res = bac.tester([p for p, _ in lot], tests_filtre, tache.get("setup", ""), arret_au_premier_vert=self.verts_max == 1)
            for (p, e), (etat, _) in zip(lot, res):
                if essayes >= self.budget:
                    break
                essayes += 1
                if etat == "vert":
                    verts.append((essayes, p, e))
                    if len(verts) >= self.verts_max:
                        trouve = verts[0]
                        return
            lot.clear()

        if self.ordre == "hasard":
            # sans ordre, au hasard : une descente tire chaque choix uniformément dans la liste de la grammaire (graine = la tâche)
            import random
            rng = random.Random(tache["id"])
            descentes = 0
            while trouve is None and essayes + len(lot) < self.budget and descentes < 50 * self.budget \
                    and time.perf_counter() - t0 < self.temps_max:
                descentes += 1
                e = e0
                while e is not None and e.pile:
                    opts = e.options if e.options is not None else self.options(e)
                    if not opts:
                        e = None
                        break
                    valeur, logp, rg = opts[rng.randrange(len(opts))]
                    pops += 1
                    e = self.appliquer(e, valeur, logp, rg, len(opts))
                    if e is not None:
                        e = self.avancer(e)
                if e is None:
                    continue
                try:
                    prog = ast.unparse(ast.parse(self.rendre(e))) + "\n"
                except SyntaxError:
                    invalides += 1
                    continue
                if prog not in vus:
                    vus.add(prog)
                    lot.append((prog, e))
                    if len(lot) >= LOT:
                        tester_lot()
            file = []
        while file and trouve is None and essayes + len(lot) < self.budget and pops < POPS_MAX \
                and time.perf_counter() - t0 < self.temps_max:
            _, _, e, i = heapq.heappop(file)
            pops += 1
            valeur, logp, rg = e.options[i]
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
            n.options = self.options(n)
            pousser(n, 0)
        if trouve is None and lot:
            tester_lot()
        if trouve is None and verts:
            trouve = verts[0]
        sortie = {"id": tache["id"], "ordre": self.ordre, "resolu": trouve is not None, "essayes": trouve[0] if trouve else essayes,
                  "secondes": round(time.perf_counter() - t0, 2), "pops": pops, "file": len(file), "invalides": invalides}
        if self.verts_max > 1:
            sortie["essayes_total"] = essayes
            sortie["verts"] = [{"essayes": k, "programme": p, "logp": round(e.logp, 3), "instructions": e.instructions}
                               for k, p, e in verts]
        if trouve:
            sortie["programme"] = trouve[1]
            sortie["logp"] = round(trouve[2].logp, 3)
            sortie["choix"] = [list(c) for c in trouve[2].choix]
            if tests_caches:
                (etat, _), = bac.tester([trouve[1]], tests_caches, tache.get("setup", ""))
                sortie["vert_aux_tests_caches"] = etat == "vert"
        return sortie


# ═══════════════════════════════ la mesure ═══════════════════════════════

BUDGETS = (10, 100, 1000, 10_000)


def tests_du_filtre(t: dict) -> tuple[list[str], list[str]]:
    """Les tests qui filtrent (la spécification) et les tests cachés (le contrôle) : MBPP — les 3 assertions / les « challenge » ;
    HumanEval — les exemples de la docstring / la fonction `check` ; corpus — les assertions enregistrées / rien."""
    if t["jeu"] == "humaneval":
        return t.get("exemples_docstring") or t["tests"], t["tests"]
    return t["tests"], t.get("tests_caches") or []


def main() -> None:
    import argparse
    from code_sachable.bac import Bac
    from code_sachable.taches import appliquer_protocole, lire
    p = argparse.ArgumentParser()
    p.add_argument("--jeu", default="mbpp-full")
    p.add_argument("--cote", default="test")
    p.add_argument("--ordre", default="tuteurs", choices=("tuteurs", "grammaire", "hasard"))
    p.add_argument("--variante", default="corpus+demande+mbpp-train")
    p.add_argument("--budget", type=int, default=10_000)
    p.add_argument("--temps", type=float, default=90.0)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--sortie", default=None)
    p.add_argument("--protocole", default="A", choices=("A", "B"))
    p.add_argument("--sans-la-tache", action="store_true", help="comptes de MBPP train refaits sans la tâche résolue (train)")
    args = p.parse_args()
    from code_sachable.couverture import regler
    T = Tuteurs()
    domaine = ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train"])
    regler(T, args.variante, domaine)
    taches = [appliquer_protocole(t, args.protocole) for t in lire(args.jeu)
              if t["cote"] == args.cote and t.get("reference_verte", True) and t.get("analysable")]
    taches = taches[: args.limite]
    S = Solveur(T, args.ordre, args.budget, args.temps)
    nom = args.sortie or f"solveur-{args.jeu}-{args.cote}-{args.ordre}-{args.variante}" + ("" if args.protocole == "A" else "-B")
    chemin = SORTIE / f"{nom}.jsonl"
    t0 = time.perf_counter()
    resultats = []
    with Bac(delai=0.5) as bac, chemin.open("w", encoding="utf-8") as f:
        for i, t in enumerate(taches):
            filtre, caches = tests_du_filtre(t)
            if args.sans_la_tache and T.domaine is not None:          # les comptes du domaine sans la solution de cette tâche
                T.domaine = ComptesDomaine([x["code"] for x in lire("mbpp-full") if x["cote"] == "train" and x["id"] != t["id"]])
                T._cache.clear()
                S._listes.clear()
            r = S.resoudre(t, bac, filtre, caches)
            resultats.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if i % 25 == 24:
                print(f"  {i + 1} / {len(taches)} : résolues {sum(x['resolu'] for x in resultats)}, "
                      f"{time.perf_counter() - t0:.0f} s", flush=True)
    bilan = {"tâches": len(resultats), "ordre": args.ordre, "variante": args.variante,
             "résolues par budget": {b: sum(1 for r in resultats if r["resolu"] and r["essayes"] <= b) for b in BUDGETS},
             "vertes aussi aux tests cachés": sum(1 for r in resultats if r.get("vert_aux_tests_caches")),
             "tâches avec des tests cachés": sum(1 for t in taches if tests_du_filtre(t)[1]),
             "protocole": args.protocole,
             "secondes": round(time.perf_counter() - t0), "secondes par tâche (médiane)":
                 sorted(r["secondes"] for r in resultats)[len(resultats) // 2] if resultats else 0}
    (SORTIE / f"{nom}.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))
    if args.cote == "train":
        ecrire_demonstrations(resultats, taches, SORTIE / f"demonstrations-{args.jeu}-train.jsonl")


def ecrire_demonstrations(resultats: list[dict], taches: list[dict], chemin: Path) -> int:
    """Les démonstrations de C4 : pour chaque tâche résolue, le premier programme vert trouvé (le plus probable sous les tuteurs) et
    le chemin des choix — à chaque pas, la sorte du trou, l'option prise, son rang dans la liste offerte et la taille de la liste."""
    par_id = {t["id"]: t for t in taches}
    n = 0
    with chemin.open("w", encoding="utf-8") as f:
        for r in resultats:
            if not r["resolu"]:
                continue
            t = par_id[r["id"]]
            f.write(json.dumps({"id": r["id"], "enonce": t["enonce"], "entree": t["entree"], "parametres": t["parametres"],
                                "tests": t["tests"], "programme": r["programme"], "essayes": r["essayes"], "logp": r["logp"],
                                "vert_aux_tests_caches": r.get("vert_aux_tests_caches"),
                                "choix": [{"sorte": c[0], "option": c[1], "rang": c[2], "taille_liste": c[3]} for c in r["choix"]]},
                               ensure_ascii=False) + "\n")
            n += 1
    return n


if __name__ == "__main__":
    main()
