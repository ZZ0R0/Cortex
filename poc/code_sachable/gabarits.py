"""Les gabarits d'expression et les comptes des feuilles, comptés dans le corpus d'entraînement (côté train de P3), lu par `ast`.

À quoi ça sert : C2 (la couverture) et C3 (le solveur) écrivent un corps de fonction instruction par instruction. La forme courte de
l'instruction vient de C0 (`affectation{cible:nom,valeur:appel}` : une affectation dont la valeur est un appel) ; ce module donne la suite :
quelle expression entière va à chaque place, et quelles feuilles (noms, attributs, littéraux, mots-clés) la remplissent.

Définitions, sur un cas réel (MBPP test 11, `s = s[0 : i] + s[i + 1:]`) :
- une **place** (site) est le type du parent et le champ où l'expression est rangée : la valeur de l'affectation est à la place
  `Assign.value`, le `s[0:i]` à la place `BinOp.left` ;
- un **gabarit** est une expression dont on a vidé les feuilles : `s[0:i] + s[i + 1:]` a le gabarit
  `BinOp[+](left=Subscript(value=Name,slice=Slice(lower=Constant:int,upper=Name)),right=Subscript(value=Name,slice=Slice(lower=BinOp[+](left=Name,right=Constant:int))))`,
  écrit en code `⟨nom⟩[⟨int⟩:⟨nom⟩] + ⟨nom⟩[⟨nom⟩ + ⟨int⟩:]` ; les classes et les champs sont ceux d'`ast` (la traduction dans le
  vocabulaire du schéma de takalaya est `code_python.schema.TABLE_AST` : `BinOp` = `opération_binaire`, `Subscript` = `accès_indicé`) ;
  les opérateurs font partie du gabarit (`[+]`) ; un gabarit de plus de `NOEUDS_MAX` nœuds n'est pas compté ;
- un **étage** est le gabarit d'un seul nœud dont les enfants restent des trous (`?`) : `BinOp[+](left=?,right=?)` ; il sert quand le
  gabarit entier n'a jamais été vu : on choisit l'étage, puis un gabarit pour chaque trou, à sa place ;
- une **feuille** est ce que le gabarit laisse vide : un nom lu (`Name`), un nom écrit (`Name*`, une variable neuve ou réaffectée), un
  nom d'attribut (`Attribute` : le `.split` de `s.split()`), un littéral d'une sorte donnée (`Constant:int`), un nom de mot-clé
  (`keyword` : le `key=` de `sorted(x, key=…)`).

Les comptes (fichier `data/connaissance/c2c3/gabarits.pkl`) : pour chaque place, les gabarits entiers et les étages vus ; pour chaque place,
la part des noms lus qui sont locaux (paramètre ou variable de la fonction), natifs (`len`, `range`) ou globaux (un module importé) et
les natifs par compte ; les attributs par compte (et par module : `math.sqrt`) ; les littéraux par sorte ; les mots-clés par appelé ; les
opérateurs d'affectation augmentée ; les modules importés. Seul le code DANS les fonctions est compté (un corps de MBPP est un corps de
fonction). Côtés : les fichiers de train de P3 (`data/jeux/trous/preparation.npz` : `autorise` et côté 0) des bases stdlib, tiers-1 à 4
et commitpackft (côté train du partage du témoin) — le même corpus que C0.
"""

from __future__ import annotations

import ast
import builtins
import json
import pickle
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

warnings.filterwarnings("ignore", category=SyntaxWarning)

SORTIE = RACINE_POC / "data" / "connaissance" / "c2c3"
BASES_TRAIN = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")
NOEUDS_MAX = 16
NATIFS = frozenset(n for n in dir(builtins) if not n.startswith("_"))
OPERATEURS = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**", ast.LShift: "<<",
    ast.RShift: ">>", ast.BitOr: "|", ast.BitXor: "^", ast.BitAnd: "&", ast.MatMult: "@", ast.Not: "not", ast.USub: "-u",
    ast.UAdd: "+u", ast.Invert: "~", ast.And: "and", ast.Or: "or", ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=",
    ast.Gt: ">", ast.GtE: ">=", ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in",
}
CHAMPS_BLOCS = ("body", "orelse", "finalbody", "handlers", "cases")
CHAMPS_SAUTES = {"FunctionDef": ("args", "returns", "decorator_list", "type_params"),
                 "AsyncFunctionDef": ("args", "returns", "decorator_list", "type_params"),
                 "ClassDef": ("bases", "keywords", "decorator_list", "type_params")}


# ═══════════════════════════════ la forme courte de C0, depuis ast ═══════════════════════════════

def _table():
    from code_python.schema import TABLE_AST
    return TABLE_AST


ROLES_HORS_FORME = ("corps", "sinon", "finalement", "gestionnaire", "cas", "nom", "paramètre", "commentaire", "retour", "défaut",
                    "dans")


def type_schema(noeud: ast.AST) -> str:
    """Le type du schéma de takalaya d'un nœud ast : `ast.Assign` → `affectation`, `ast.Call` → `appel`."""
    return _table()[type(noeud).__name__][0]


def forme_courte(st: ast.stmt) -> str:
    """La forme courte d'une instruction, telle que C0 l'écrit (`connaissance.successions.Extracteur.forme`) : le type, puis
    `rôle:type` de chaque enfant direct hors blocs, hors noms et paramètres, dans l'ordre du texte ; deux enfants de suite de même
    `rôle:type` s'écrivent une fois suivis de `+`. Exemples : `x = f(y)` → `affectation{cible:nom,valeur:appel}` ; `return` → `renvoi` ;
    `import os, sys` → `import{importé:nom_importé+}`."""
    table = _table()
    nom_type, _, champs = table[type(st).__name__]
    enfants = []
    for champ, role in champs.items():
        if role in ROLES_HORS_FORME:
            continue
        v = getattr(st, champ, None)
        for e in (v if isinstance(v, list) else [v]):
            if isinstance(e, ast.AST) and type(e).__name__ in table:
                pos = (getattr(e, "lineno", 0), getattr(e, "col_offset", 0))
                if isinstance(e, ast.withitem):
                    pos = (e.context_expr.lineno, e.context_expr.col_offset)
                elif isinstance(e, ast.arguments):
                    continue
                enfants.append((pos, role, table[type(e).__name__][0]))
    enfants.sort(key=lambda x: x[0])
    morceaux: list[str] = []
    for _, role, t in enfants:
        m = f"{role}:{t}"
        if morceaux and morceaux[-1].rstrip("+") == m:
            morceaux[-1] = m + "+"
        else:
            morceaux.append(m)
    return nom_type + ("{" + ",".join(morceaux) + "}" if morceaux else "")


def place_du_bloc(parent: ast.AST, champ: str) -> str:
    """La place C0 d'un bloc : `fonction.corps`, `si.sinon`, `boucle_pour.corps` (type du parent dans le schéma, rôle du champ)."""
    nom, _, champs = _table()[type(parent).__name__]
    return f"{nom}.{champs.get(champ, champ)}"


# ═══════════════════════════════ les gabarits ═══════════════════════════════

def _op(n: ast.AST) -> str:
    if isinstance(n, (ast.BinOp, ast.UnaryOp, ast.BoolOp)):
        return f"[{OPERATEURS[type(n.op)]}]"
    if isinstance(n, ast.Compare):
        return "[" + ",".join(OPERATEURS[type(o)] for o in n.ops) + "]"
    if isinstance(n, ast.FormattedValue) and n.conversion not in (-1, None):
        return f"[{chr(n.conversion)}]"
    if isinstance(n, ast.Lambda):
        a = n.args
        simple = not (a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg or a.defaults)
        return f"[{len(a.args)}]" if simple else "[*]"
    return ""


def _ctx(n: ast.AST) -> str:
    c = getattr(n, "ctx", None)
    return "*" if isinstance(c, ast.Store) else "-" if isinstance(c, ast.Del) else ""


def _champs_expr(n: ast.AST):
    """Les champs-enfants d'une expression, dans l'ordre d'`ast` ; un Lambda : seulement son corps (ses paramètres sont des noms neufs,
    comptés par l'opérateur `[n]`)."""
    if isinstance(n, ast.Lambda):
        return [("body", n.body)]
    sortie = []
    for champ in n._fields:
        v = getattr(n, champ, None)
        if isinstance(v, list):
            for e in v:
                if e is None or isinstance(e, ast.AST) and not isinstance(e, (ast.expr_context, ast.operator, ast.cmpop)):
                    sortie.append((champ, e))              # None : la clé d'un `**d` dans un dictionnaire
        elif isinstance(v, ast.AST) and not isinstance(v, (ast.expr_context, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)):
            sortie.append((champ, v))
    return sortie


def feuille(n: ast.AST) -> str | None:
    """Le gabarit d'un nœud sans enfant d'expression : `Name`, `Name*`, `Constant:int`, `Constant:str`, `Constant:NoneType`…"""
    if isinstance(n, ast.Name):
        return "Name" + _ctx(n)
    if isinstance(n, ast.Constant):
        return "Constant:" + ("NoneType" if n.value is None else "Ellipsis" if n.value is Ellipsis else type(n.value).__name__)
    return None


def gabarits_du_sous_arbre(racine: ast.AST, site: str, sortie_entiers: list, sortie_etages: list, maximum: int = NOEUDS_MAX):
    """Parcourt une expression : pour chaque nœud, (place, gabarit entier ou None si trop grand) et (place, étage). Rend
    (gabarit entier, nombre de nœuds) de la racine. Le calcul est de bas en haut : un nœud de plus de `maximum` nœuds n'a pas de
    gabarit entier, ni ses ancêtres."""

    def visiter(n: ast.AST, site_n: str):
        f = feuille(n)
        if f is not None:
            sortie_entiers.append((site_n, f))
            sortie_etages.append((site_n, f))
            return f, 1
        cls = type(n).__name__ + _ctx(n) + _op(n)
        if isinstance(n, ast.keyword) and n.arg is None:
            cls = "keyword**"
        enfants = []
        taille = 1
        etage = []
        for champ, e in _champs_expr(n):
            if e is None:
                enfants.append(f"{champ}=~")
                etage.append(f"{champ}=~")
                continue
            g, t = visiter(e, f"{type(n).__name__}.{champ}")
            etage.append(f"{champ}=?")
            if g is None or taille is None:
                taille = None
            else:
                taille += t
                enfants.append(f"{champ}={g}")
        texte_etage = cls + ("(" + ",".join(etage) + ")" if etage else "")
        sortie_etages.append((site_n, texte_etage))
        if taille is None or taille > maximum:
            sortie_entiers.append((site_n, None))
            return None, None
        g = cls + ("(" + ",".join(enfants) + ")" if enfants else "")
        sortie_entiers.append((site_n, g))
        return g, taille

    return visiter(racine, site)


def etage(n: ast.AST) -> str:
    """L'étage d'un nœud : son gabarit à un seul nœud, enfants en trous. `a + b` → `BinOp[+](left=?,right=?)` ; `x` → `Name`."""
    f = feuille(n)
    if f is not None:
        return f
    cls = type(n).__name__ + _ctx(n) + _op(n)
    if isinstance(n, ast.keyword) and n.arg is None:
        cls = "keyword**"
    morceaux = [f"{champ}={'~' if e is None else '?'}" for champ, e in _champs_expr(n)]
    return cls + ("(" + ",".join(morceaux) + ")" if morceaux else "")


def gabarit(e: ast.AST, maximum: int = NOEUDS_MAX) -> str | None:
    """Le gabarit entier d'une expression (None au-delà de `maximum` nœuds). `len(set(xs))` → `Call(func=Name,args=Call(func=Name,args=Name))`."""
    return gabarits_du_sous_arbre(e, "?", [], [], maximum)[0]


def enfants_expression_d_instruction(st: ast.stmt):
    """Les expressions directes d'une instruction (hors blocs, hors définitions) : [(champ, expression)]."""
    sautes = CHAMPS_SAUTES.get(type(st).__name__, ())
    sortie = []
    for champ in st._fields:
        if champ in CHAMPS_BLOCS or champ in sautes or champ in ("type_comment", "simple", "op", "names", "level", "module",
                                                                 "name", "type_params"):
            continue
        v = getattr(st, champ, None)
        for e in (v if isinstance(v, list) else [v]):
            if isinstance(e, ast.withitem):
                sortie.append(("items.context_expr", e.context_expr))
                if e.optional_vars is not None:
                    sortie.append(("items.optional_vars", e.optional_vars))
            elif isinstance(e, ast.expr):
                sortie.append((champ, e))
    return sortie


def instructions_de_fonction(f: ast.AST):
    """Les instructions d'un corps de fonction, à toute profondeur de bloc, sans entrer dans les fonctions et classes imbriquées :
    [(instruction, parent, champ du bloc, rang)]."""
    pile = [(f, champ) for champ in ("body",)]
    sortie = []
    while pile:
        parent, champ = pile.pop()
        for i, st in enumerate(getattr(parent, champ, []) or []):
            if isinstance(st, ast.ExceptHandler) or (hasattr(ast, "match_case") and isinstance(st, ast.match_case)):
                pile.append((st, "body"))
                continue
            sortie.append((st, parent, champ, i))
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            for c in CHAMPS_BLOCS:
                if getattr(st, c, None):
                    pile.append((st, c))
    return sortie


# ═══════════════════════════════ le compte sur le corpus ═══════════════════════════════

class Comptes:
    """Les comptes d'un ensemble de fichiers (voir le docstring du module)."""

    def __init__(self):
        self.entiers: dict[str, Counter] = defaultdict(Counter)
        self.etages: dict[str, Counter] = defaultdict(Counter)
        self.classe_des_noms: dict[str, Counter] = defaultdict(Counter)
        self.natifs: dict[str, Counter] = defaultdict(Counter)
        self.globaux: Counter = Counter()
        self.attributs: Counter = Counter()
        self.attributs_de_module: dict[str, Counter] = defaultdict(Counter)
        self.litteraux: dict[str, Counter] = defaultdict(Counter)
        self.mots_cles: dict[str, Counter] = defaultdict(Counter)
        self.augmentees: Counter = Counter()
        self.modules: Counter = Counter()
        self.si_avec_sinon: Counter = Counter()
        self.fichiers = 0
        self.fonctions = 0
        self.instructions = 0
        self.refus = 0

    def compter_fichier(self, texte: str) -> None:
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            self.refus += 1
            return
        self.fichiers += 1
        for n in ast.walk(arbre):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.modules[a.name] += 1
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                self.modules["from:" + n.module] += 1
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                try:
                    self.compter_fonction(n)
                except RecursionError:
                    pass

    def compter_fonction(self, f: ast.AST) -> None:
        self.fonctions += 1
        a = f.args
        locaux = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
        locaux |= {x.arg for x in (a.vararg, a.kwarg) if x is not None}
        instructions = instructions_de_fonction(f)
        for st, _, _, _ in instructions:
            for n in ast.walk(st):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    locaux.add(n.id)
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    locaux.add(n.name)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    locaux |= {(x.asname or x.name).split(".")[0] for x in n.names}
                elif isinstance(n, ast.arg):
                    locaux.add(n.arg)
        for st, _, _, _ in instructions:
            self.instructions += 1
            if isinstance(st, ast.AugAssign):
                self.augmentees[OPERATEURS[type(st.op)]] += 1
            if isinstance(st, ast.If):
                self.si_avec_sinon[bool(st.orelse)] += 1
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            entiers: list = []
            etages: list = []
            for champ, e in enfants_expression_d_instruction(st):
                gabarits_du_sous_arbre(e, f"{type(st).__name__}.{champ}", entiers, etages)
            for site, g in entiers:
                if g is not None:
                    self.entiers[site][g] += 1
            for site, g in etages:
                self.etages[site][g] += 1
            for champ, e in enfants_expression_d_instruction(st):
                self._feuilles(e, f"{type(st).__name__}.{champ}", locaux)

    def _feuilles(self, racine: ast.AST, site: str, locaux: set) -> None:
        pile = [(racine, site)]
        while pile:
            n, s = pile.pop()
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                if n.id in locaux:
                    self.classe_des_noms[s]["local"] += 1
                elif n.id in NATIFS:
                    self.classe_des_noms[s]["natif"] += 1
                    self.natifs[s][n.id] += 1
                else:
                    self.classe_des_noms[s]["global"] += 1
                    self.globaux[n.id] += 1
            elif isinstance(n, ast.Attribute):
                self.attributs[n.attr] += 1
                if isinstance(n.value, ast.Name) and n.value.id not in locaux:
                    self.attributs_de_module[n.value.id][n.attr] += 1
            elif isinstance(n, ast.Constant):
                v = n.value
                if not (isinstance(v, (str, bytes)) and len(v) > 40):
                    self.litteraux[feuille(n)][repr(v)] += 1
            elif isinstance(n, ast.Call) and n.keywords:
                appele = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id if isinstance(n.func, ast.Name) else "?"
                for k in n.keywords:
                    if k.arg:
                        self.mots_cles[appele][k.arg] += 1
                        self.mots_cles["*"][k.arg] += 1
            for champ, e in _champs_expr(n) if not isinstance(n, ast.Lambda) else [("body", n.body)]:
                if e is not None:
                    pile.append((e, f"{type(n).__name__}.{champ}"))

    def fusionner(self, autre: "Comptes") -> None:
        for nom in ("entiers", "etages", "classe_des_noms", "natifs", "attributs_de_module", "litteraux", "mots_cles"):
            mien, sien = getattr(self, nom), getattr(autre, nom)
            for k, c in sien.items():
                mien[k].update(c)
        for nom in ("globaux", "attributs", "augmentees", "modules", "si_avec_sinon"):
            getattr(self, nom).update(getattr(autre, nom))
        for nom in ("fichiers", "fonctions", "instructions", "refus"):
            setattr(self, nom, getattr(self, nom) + getattr(autre, nom))

    def elaguer(self, minimum: int = 2) -> None:
        """Retire les gabarits entiers vus moins de `minimum` fois (un gabarit vu une fois dans 46 000 fichiers n'est pas une liste
        qu'un tuteur offrirait) et les littéraux rares."""
        for site in list(self.entiers):
            c = self.entiers[site]
            self.entiers[site] = Counter({g: n for g, n in c.items() if n >= minimum})
        for s in list(self.litteraux):
            self.litteraux[s] = Counter(dict(self.litteraux[s].most_common(500)))
        self.globaux = Counter(dict(self.globaux.most_common(5000)))
        self.attributs = Counter({a: n for a, n in self.attributs.items() if n >= minimum})

    def etat(self) -> dict:
        return {k: (dict(v) if isinstance(v, defaultdict) else v) for k, v in self.__dict__.items()}

    @classmethod
    def depuis(cls, etat: dict) -> "Comptes":
        c = cls()
        for k, v in etat.items():
            cur = getattr(c, k)
            if isinstance(cur, defaultdict):
                cur.update(v)
            else:
                setattr(c, k, v)
        return c


def fichiers_de_train(base: str) -> list[dict]:
    """Les fichiers du côté train d'une base (le même côté que C0 : `connaissance.successions.cotes_des_fichiers`)."""
    from connaissance.sources import BASES
    from connaissance.successions import charger_preparation, cotes_des_fichiers
    fichiers = json.loads((BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))
    cotes = cotes_des_fichiers(base, SimpleNamespace(fichiers=fichiers), charger_preparation())
    return [f for f in fichiers if cotes.get(f["calque"]) == "train"]


def compter_base(base: str, journal=print, limite: int | None = None) -> Comptes:
    import takalaya as tk
    from connaissance.sources import BASES
    t0 = time.perf_counter()
    a = tk.Archive.open(str(BASES / f"code-{base}.rkyv"))
    c = Comptes()
    fichiers = fichiers_de_train(base)[:limite]
    for i, f in enumerate(fichiers):
        c.compter_fichier(a.source(f["calque"]) or "")
        if i % 5000 == 4999:
            journal(f"  {base} : {i + 1} / {len(fichiers)} fichiers, {time.perf_counter() - t0:.0f} s")
    journal(f"{base} : {c.fichiers} fichiers lus ({c.refus} refusés par ast), {c.fonctions} fonctions, {c.instructions} instructions, "
            f"{time.perf_counter() - t0:.0f} s")
    return c


def _compter_et_ecrire(base: str) -> str:
    c = compter_base(base)
    chemin = SORTIE / f"gabarits-{base}.pkl"
    with chemin.open("wb") as f:
        pickle.dump(c.etat(), f, protocol=5)
    return str(chemin)


def charger(chemin: Path = SORTIE / "gabarits.pkl") -> Comptes:
    with chemin.open("rb") as f:
        return Comptes.depuis(pickle.load(f))


def main() -> None:
    import argparse
    from concurrent.futures import ProcessPoolExecutor
    p = argparse.ArgumentParser()
    p.add_argument("--ouvriers", type=int, default=2)
    args = p.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    with ProcessPoolExecutor(args.ouvriers) as ex:
        chemins = list(ex.map(_compter_et_ecrire, BASES_TRAIN))
    total = Comptes()
    for ch in chemins:
        with open(ch, "rb") as f:
            total.fusionner(Comptes.depuis(pickle.load(f)))
    avant = sum(len(c) for c in total.entiers.values())
    total.elaguer()
    apres = sum(len(c) for c in total.entiers.values())
    with (SORTIE / "gabarits.pkl").open("wb") as f:
        pickle.dump(total.etat(), f, protocol=5)
    bilan = {"fichiers": total.fichiers, "refusés": total.refus, "fonctions": total.fonctions, "instructions": total.instructions,
             "places": len(total.entiers), "gabarits_entiers_distincts_avant_élagage": avant, "après_élagage (vus ≥ 2)": apres,
             "étages_distincts": sum(len(c) for c in total.etages.values()), "secondes": round(time.perf_counter() - t0)}
    (SORTIE / "gabarits.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
