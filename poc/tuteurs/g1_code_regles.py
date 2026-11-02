"""G1 des tuteurs (docs/PLAN-TUTEUR.md §2, §7) : le code, règles et flux de données — cas 1, 8, 9, 18, 20, 23, 25, 27, 31, 33, 34, 38.

À quoi ça sert : à un pas de l'écriture du code, chaque tuteur de ce module rend une liste FERMÉE d'options avec un score ; le réseau
choisira dans la liste. L'esprit demandé pour le code est « logique » : chaque tuteur applique d'abord ce qui est EXACT (une règle du
schéma, un type déclaré, le flux des données dans le fichier, ce que la bibliothèque définit), puis range par COMPTE (ce qui se fait dans
le corpus d'entraînement).

Exemple réel (cas 23, garde avant usage) : après `m = re.match(motif, ligne)`, takalaya trouve la fonction `match` de `re.py` dans la
base `code-stdlib.rkyv` ; son corps rend ce que rend `_compile(...).match(...)`, mais la fonction n'est pas seule à compter : dans le
corpus, le premier usage de `m` après `re.match` est une garde (`if m:`, `if m is None:`, `if not m:`) dans la majorité des cas ; la liste
rendue commence donc par une garde, puis « usage direct ».

Les contextes sont lus dans le texte d'un fichier par `ast` (classe `Fichier`) ; chaque cas a sa fonction `evenements_<cas>(F)` qui rend
des paires (contexte, attendu). Les mêmes paires servent à COMPTER (côté train : `Comptes.ajouter`) et à MESURER (côtés tenus à part :
`Exemple`). Ce que takalaya sait de la bibliothèque (une fonction est-elle `async`, peut-elle rendre `None`, quels membres a une classe,
quelle signature a une méthode du parent) est lu par la classe `Bibliotheque`, qui ouvre les bases `code-stdlib.rkyv` et
`code-tiers-*.rkyv` en mmap. Les tuteurs des cas 1 (grammaire) et 27 (portée) et la partie (b) du cas 8 lisent les arbres de takalaya
eux-mêmes : ils sont dans `g1_code_regles_takalaya.py`.
"""

from __future__ import annotations

import ast
import warnings
import builtins
import hashlib
import math
from collections import Counter, defaultdict

from tuteurs import Option

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
PORTEES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
NATIFS = frozenset(dir(builtins))
warnings.filterwarnings("ignore", category=SyntaxWarning)


# ═══════════════════════════════ les lectures d'un fichier par ast ═══════════════════════════════

def pos(n) -> tuple[int, int]:
    return (getattr(n, "lineno", 0) or 0, getattr(n, "col_offset", 0) or 0)


def fin(n) -> tuple[int, int]:
    return (getattr(n, "end_lineno", 0) or 0, getattr(n, "end_col_offset", 0) or 0)


def texte_pointe(e) -> str | None:
    """`self.session.get` → « self.session.get » ; une chaîne qui passe par un appel ou un indice → rien."""
    morceaux = []
    while isinstance(e, ast.Attribute):
        morceaux.append(e.attr)
        e = e.value
    if isinstance(e, ast.Name):
        morceaux.append(e.id)
        return ".".join(reversed(morceaux))
    return None


def dernier_nom(e) -> str | None:
    if isinstance(e, ast.Attribute):
        return e.attr
    if isinstance(e, ast.Name):
        return e.id
    return None


def empreinte(texte: str) -> int:
    return int.from_bytes(hashlib.blake2b(texte.encode("utf-8"), digest_size=8).digest(), "little")


def noms_lies(cible) -> list[str]:
    """Les noms qu'une cible d'affectation lie : `a, (b, *c) = …` → a, b, c."""
    if isinstance(cible, ast.Name):
        return [cible.id]
    if isinstance(cible, (ast.Tuple, ast.List)):
        return [x for e in cible.elts for x in noms_lies(e)]
    if isinstance(cible, ast.Starred):
        return noms_lies(cible.value)
    return []


class Fichier:
    """Un fichier Python analysé par `ast`, avec le parent de chaque nœud (`_parent`) et sa table d'imports.

    Exemple : `F = Fichier("import re\\nm = re.match('a', s)\\n")` ; `F.imports["re"]` → (« re », None) ; `F.fonctions()` → [].
    """

    def __init__(self, texte: str, provenance: str = ""):
        self.texte = texte
        self.provenance = provenance
        self.arbre = ast.parse(texte)
        self.arbre._parent = None
        for n in ast.walk(self.arbre):
            for c in ast.iter_child_nodes(n):
                c._parent = n
        # nom lié par un import du fichier → (module pointé, membre ou rien) ; les imports relatifs sont gardés à part
        self.imports: dict[str, tuple[str, str | None]] = {}
        self.imports_relatifs: set[str] = set()
        for n in ast.walk(self.arbre):
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.asname:
                        self.imports[a.asname] = (a.name, None)
                    else:
                        self.imports[a.name.split(".")[0]] = (a.name.split(".")[0], None)
            elif isinstance(n, ast.ImportFrom):
                for a in n.names:
                    if a.name == "*":
                        continue
                    if n.level or not n.module:
                        self.imports_relatifs.add(a.asname or a.name)
                    else:
                        self.imports[a.asname or a.name] = (n.module, a.name)
        self._fonctions = None
        self._defs_module = None

    # --- portées ---

    @staticmethod
    def noeuds_de_portee(racine) -> list:
        """Les nœuds d'une portée (module, fonction, classe), sans entrer dans les portées imbriquées (on rend le `def` imbriqué, ses
        décorateurs et ses défauts — lus dans la portée englobante —, pas son corps), triés par position."""
        if isinstance(racine, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            pile = list(racine.body)
        else:
            pile = list(ast.iter_child_nodes(racine))
        sortie = []
        while pile:
            n = pile.pop()
            sortie.append(n)
            if isinstance(n, PORTEES):
                if isinstance(n, DEFS):
                    pile.extend(n.decorator_list)
                    pile.extend(d for d in n.args.defaults + n.args.kw_defaults if d is not None)
                elif isinstance(n, ast.ClassDef):
                    pile.extend(n.decorator_list)
                    pile.extend(n.bases)
                    pile.extend(k.value for k in n.keywords)
                elif isinstance(n, ast.Lambda):
                    pile.extend(d for d in n.args.defaults + n.args.kw_defaults if d is not None)
                continue
            pile.extend(ast.iter_child_nodes(n))
        sortie.sort(key=pos)
        return sortie

    def fonctions(self) -> list[tuple[ast.AST, ast.ClassDef | None]]:
        """Chaque `def` du fichier et la classe dont il est une méthode directe (rien sinon)."""
        if self._fonctions is None:
            self._fonctions = []
            for n in ast.walk(self.arbre):
                if isinstance(n, DEFS):
                    p = n._parent
                    self._fonctions.append((n, p if isinstance(p, ast.ClassDef) else None))
            self._fonctions.sort(key=lambda x: pos(x[0]))
        return self._fonctions

    def defs_du_module(self) -> dict[str, ast.AST]:
        """Les `def` et `class` du premier niveau du fichier, par nom."""
        if self._defs_module is None:
            self._defs_module = {n.name: n for n in self.arbre.body if isinstance(n, DEFS + (ast.ClassDef,))}
        return self._defs_module

    def classe_englobante(self, n) -> ast.ClassDef | None:
        p = getattr(n, "_parent", None)
        while p is not None and not isinstance(p, ast.ClassDef):
            p = getattr(p, "_parent", None)
        return p

    def def_englobante(self, n):
        p = getattr(n, "_parent", None)
        while p is not None and not isinstance(p, PORTEES + (ast.Module,)):
            p = getattr(p, "_parent", None)
        return p

    def externe(self, pointe: str | None) -> tuple[str, str] | None:
        """Un nom pointé du fichier → (module, membre) hors du fichier, par sa table d'imports : `re.match` → (« re », « match ») ;
        `View` (après `from django.views import View`) → (« django.views », « View ») ; rien pour un nom local ou relatif."""
        if not pointe:
            return None
        tete, _, reste = pointe.partition(".")
        if tete not in self.imports:
            return None
        module, membre = self.imports[tete]
        if membre is None:
            if not reste:
                return None
            module_entier, _, nom = (module + "." + reste).rpartition(".")
            return (module_entier, nom)
        return (module, membre + ("." + reste if reste else ""))


# ═══════════════════════════════ ce qu'une fonction rend, sa signature ═══════════════════════════════

def est_bouchon(f) -> bool:
    """Un corps vide (docstring, `pass`, `...`, `raise NotImplementedError`) : rien à dire de ce qu'il rend."""
    corps = [s for s in f.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if not corps:
        return True
    if len(corps) == 1:
        s = corps[0]
        if isinstance(s, ast.Pass):
            return True
        if isinstance(s, ast.Raise):
            return True
    return False


def annotation_optionnelle(a) -> bool | None:
    """`Optional[X]`, `X | None`, `None` → vrai ; une autre annotation → faux ; pas d'annotation → rien."""
    if a is None:
        return None
    texte = ast.unparse(a)
    if "Optional" in texte or "None" in texte:
        return True
    return False


def peut_rendre_none(f) -> bool | None:
    """Une fonction peut-elle rendre `None` ? Lu dans son corps (flux) : un `return` nu, `return None`, ou un corps qui peut finir sans
    `return` → vrai ; tous les chemins finissent par `return <valeur>` ou `raise` → faux ; un générateur → faux ; un bouchon → rien.

    Exemple : `def f(x):\\n if x: return 1` → vrai ; `def g(x): return x + 1` → faux ; l'annotation `-> Optional[int]` → vrai.
    """
    opt = annotation_optionnelle(getattr(f, "returns", None))
    if opt is not None:
        return opt
    if est_bouchon(f):
        return None
    noeuds = Fichier.noeuds_de_portee(f)
    if any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in noeuds):
        return False
    renvois = [n for n in noeuds if isinstance(n, ast.Return)]
    if any(r.value is None or (isinstance(r.value, ast.Constant) and r.value.value is None) for r in renvois):
        return True
    return not finit_toujours(f.body)


def finit_toujours(corps: list) -> bool:
    """Le bloc finit-il toujours par `return` ou `raise` (sans passer la fin) ? Approximation par la dernière instruction."""
    if not corps:
        return False
    s = corps[-1]
    if isinstance(s, (ast.Return, ast.Raise)):
        return True
    if isinstance(s, ast.If):
        return finit_toujours(s.body) and finit_toujours(s.orelse)
    if isinstance(s, (ast.With, ast.AsyncWith)):
        return finit_toujours(s.body)
    if isinstance(s, ast.Try):
        return (finit_toujours(s.body) or finit_toujours(s.orelse)) and all(finit_toujours(h.body) for h in s.handlers)
    if isinstance(s, ast.While) and isinstance(s.test, ast.Constant) and s.test.value is True:
        return not any(isinstance(n, ast.Break) for n in ast.walk(s))
    if hasattr(ast, "Match") and isinstance(s, ast.Match):
        return all(finit_toujours(c.body) for c in s.cases)
    return False


def signature(f) -> str:
    """La signature d'un `def`, sans défauts ni annotations : `def get(self, request, *args, **kwargs)` → « self, request, *args,
    **kwargs » ; un `*` nu et un `/` sont gardés."""
    a = f.args
    morceaux = [x.arg for x in a.posonlyargs]
    if a.posonlyargs:
        morceaux.append("/")
    morceaux += [x.arg for x in a.args]
    if a.vararg:
        morceaux.append("*" + a.vararg.arg)
    elif a.kwonlyargs:
        morceaux.append("*")
    morceaux += [x.arg for x in a.kwonlyargs]
    if a.kwarg:
        morceaux.append("**" + a.kwarg.arg)
    return ", ".join(morceaux)


# ═══════════════════════════════ la bibliothèque, lue dans takalaya ═══════════════════════════════

class Bibliotheque:
    """Ce que takalaya sait de la bibliothèque standard et des paquets tiers (bases `code-stdlib.rkyv`, `code-tiers-*.rkyv`, en mmap).

    Exemple : `B = Bibliotheque()` ; `B.definition("re", "match")` → le `def match(pattern, string, flags=0)` de `re/__init__.py`, lu
    dans la base (`Archive.source` du calque `fonction match`) et analysé par `ast` ; `B.est_async("asyncio", "sleep")` → vrai ;
    `B.membres("unittest", "TestCase")` ∋ « assertEqual ».
    Ce qu'elle fait : `connaissance.recherche.Corpus.chemin` trouve le calque (module, puis membre, imports suivis, à travers les bases) ;
    `Archive.span(calque)` donne son fichier et son étendue en octets, `Archive.source(fichier)` le texte du fichier ; le `def` ou la
    `class` qui y est écrit est analysé par `ast`. Tout est mis en cache par (module, nom).
    """

    def __init__(self, corpus=None):
        if corpus is None:
            from connaissance.recherche import Corpus
            corpus = Corpus(["stdlib", "tiers"])
        self.c = corpus
        self._defs: dict[tuple[str, str], object] = {}
        self._membres: dict[tuple, frozenset] = {}
        self._modules: dict[str, bool] = {}
        self._sources: dict[tuple[int, int], bytes] = {}     # le texte d'un fichier de la base (les étendues sont en octets)

    def _noeud(self, module: str, nom: str):
        try:
            return self.c.chemin(module.split(".") + nom.split("."))
        except Exception:
            return None

    def definition(self, module: str, nom: str):
        """Le nœud `ast` (`FunctionDef`, `AsyncFunctionDef`, `ClassDef`) de `module.nom`, ou rien."""
        cle = (module, nom)
        if cle not in self._defs:
            self._defs[cle] = None
            gid = self._noeud(module, nom)
            if gid is not None:
                self._defs[cle] = self._definition_de(gid)
        return self._defs[cle]

    def _definition_de(self, gid):
        b, n = self.c.bases[gid >> 40], gid & ((1 << 40) - 1)
        if b.type_de(n) not in ("fonction", "classe"):
            return None
        try:
            f, debut, fin_ = b.a.span(n)
            if (b.numero, f) not in self._sources:
                if len(self._sources) > 64:
                    self._sources.clear()
                self._sources[(b.numero, f)] = (b.a.source(f) or "").encode("utf-8")
            texte = self._sources[(b.numero, f)][debut:fin_].decode("utf-8", errors="replace")
        except Exception:
            return None
        if not texte:
            return None
        import textwrap
        texte = textwrap.dedent(texte)
        for essai in (texte, texte.split("\n", 1)[0] + "\n    pass\n"):
            try:
                arbre = ast.parse(essai)
            except SyntaxError:
                continue
            for x in arbre.body:
                if isinstance(x, DEFS + (ast.ClassDef,)):
                    x._gid = gid
                    return x
        return None

    def est_module(self, nom: str) -> bool:
        if nom not in self._modules:
            try:
                self._modules[nom] = self.c.module(nom) is not None
            except Exception:
                self._modules[nom] = False
        return self._modules[nom]

    def est_async(self, module: str, nom: str) -> bool | None:
        d = self.definition(module, nom)
        if d is None or isinstance(d, ast.ClassDef):
            return None
        return isinstance(d, ast.AsyncFunctionDef)

    def rend_none(self, module: str, nom: str) -> bool | None:
        d = self.definition(module, nom)
        if d is None or isinstance(d, ast.ClassDef):
            return None
        return peut_rendre_none(d)

    def classes_parentes(self, gid) -> list:
        """Les classes de base d'une classe de la bibliothèque, par l'arête `hérite→` de takalaya."""
        b, n = self.c.bases[gid >> 40], gid & ((1 << 40) - 1)
        try:
            return [(b.numero << 40) | x for x in sorted(b.sortants(n, "hérite"))]
        except Exception:
            return []

    def chaine_de_classes(self, module: str, nom: str, profondeur: int = 6) -> list:
        """La classe `module.nom` puis ses parentes (en largeur, sans doublon) : des nœuds `ast.ClassDef` (avec `_gid`)."""
        d = self.definition(module, nom)
        if not isinstance(d, ast.ClassDef):
            return []
        sortie, vus, file = [], set(), [d]
        while file and len(sortie) < 12:
            c = file.pop(0)
            if c._gid in vus:
                continue
            vus.add(c._gid)
            sortie.append(c)
            for p in self.classes_parentes(c._gid):
                x = self._definition_de(p)
                if isinstance(x, ast.ClassDef):
                    file.append(x)
        return sortie

    def membres(self, module: str, nom: str) -> frozenset:
        """Les noms qu'une instance de `module.nom` a par sa classe et ses parentes : méthodes, noms de classe, `self.X` posés."""
        cle = (module, nom)
        if cle not in self._membres:
            noms = set()
            for c in self.chaine_de_classes(module, nom):
                noms |= membres_de_classe(c)
            self._membres[cle] = frozenset(noms)
        return self._membres[cle]

    def signatures_de_methode(self, module: str, nom: str, methode: str) -> list[str]:
        """Les signatures de `methode` dans la classe `module.nom` et ses parentes, de la plus proche à la plus lointaine."""
        sortie = []
        for c in self.chaine_de_classes(module, nom):
            for x in c.body:
                if isinstance(x, DEFS) and x.name == methode:
                    s = signature(x)
                    if s not in sortie:
                        sortie.append(s)
        return sortie


def membres_de_classe(c: ast.ClassDef) -> set[str]:
    """Les méthodes, les noms posés dans le corps de la classe et les `self.X` posés dans ses méthodes."""
    noms = set()
    for x in c.body:
        if isinstance(x, DEFS + (ast.ClassDef,)):
            noms.add(x.name)
        elif isinstance(x, ast.Assign):
            for t in x.targets:
                noms.update(noms_lies(t))
        elif isinstance(x, (ast.AnnAssign, ast.AugAssign)):
            noms.update(noms_lies(x.target))
    for x in ast.walk(c):
        if isinstance(x, ast.Attribute) and isinstance(x.ctx, ast.Store) and isinstance(x.value, ast.Name) \
                and x.value.id == "self":
            noms.add(x.attr)
    return noms


# ═══════════════════════════════ les comptes et le mélange des contextes ═══════════════════════════════

def melange(niveaux: list[Counter | None], k: float = 3.0) -> dict:
    """Le mélange de distributions du contexte le plus précis au plus général (le repli d'un modèle n-gramme) : chaque niveau garde
    la part λ = n / (n + k) de la masse qui reste, n étant son nombre d'observations.

    Exemple : niveaux [Counter(a=8, b=2), Counter(a=50, b=50)] → a : 10/13 × 0,8 + 3/13 × 0,5 ≈ 0,73.
    """
    sortie: dict = defaultdict(float)
    reste = 1.0
    for c in niveaux:
        if not c:
            continue
        n = sum(c.values())
        lam = n / (n + k)
        for x, v in c.items():
            sortie[x] += reste * lam * v / n
        reste *= 1 - lam
    if reste > 0 and niveaux:
        dernier = next((c for c in reversed(niveaux) if c), None)
        if dernier:
            n = sum(dernier.values())
            for x, v in dernier.items():
                sortie[x] += reste * v / n
    return dict(sortie)


class Comptes:
    """Les comptes du côté train, par cas : `t[cas][clé de contexte]` est un Counter des attendus.

    Exemple : `C.t["23"][("producteur", "re.match")]` → Counter({"garde:v": 610, "usage direct": 140, …}).
    """

    def __init__(self):
        self.t: dict[str, dict] = defaultdict(lambda: defaultdict(Counter))
        self.listes: dict[str, list] = defaultdict(list)     # données brutes gardées pour un second passage (cas 9)
        self.divers: Counter = Counter()

    def ajouter(self, cas: str, cles: list, attendu, poids: int = 1) -> None:
        for c in cles:
            self.t[cas][c][attendu] += poids

    def fusionner(self, autre: "Comptes") -> None:
        for cas, table in autre.t.items():
            for c, compteur in table.items():
                self.t[cas][c].update(compteur)
        for cas, liste in autre.listes.items():
            self.listes[cas].extend(liste)
        self.divers.update(autre.divers)

    def get(self, cas: str, cle) -> Counter | None:
        table = self.t.get(cas)
        if table is None:
            return None
        return table.get(cle)

    def etat(self) -> dict:
        return {"t": {cas: {c: dict(v) for c, v in table.items()} for cas, table in self.t.items()},
                "listes": dict(self.listes), "divers": dict(self.divers)}

    @classmethod
    def depuis(cls, etat: dict) -> "Comptes":
        c = cls()
        for cas, table in etat["t"].items():
            for k, v in table.items():
                c.t[cas][k] = Counter(v)
        c.listes.update(etat.get("listes", {}))
        c.divers.update(etat.get("divers", {}))
        return c


COMPTES: Comptes | None = None
BIBLIOTHEQUE: Bibliotheque | None = None
CATALOGUE_PAIRES: dict | None = None


def utiliser(comptes: Comptes | None = None, bibliotheque: Bibliotheque | None = None, catalogue_paires: dict | None = None) -> None:
    """Fixe les comptes, la bibliothèque et le catalogue des paires que les tuteurs lisent (le banc les charge une fois)."""
    global COMPTES, BIBLIOTHEQUE, CATALOGUE_PAIRES
    if comptes is not None:
        COMPTES = comptes
    if bibliotheque is not None:
        BIBLIOTHEQUE = bibliotheque
    if catalogue_paires is not None:
        CATALOGUE_PAIRES = catalogue_paires


def _c(cas: str, cle) -> Counter | None:
    return COMPTES.get(cas, cle) if COMPTES is not None else None


def options_de(distribution: dict, source: str, permis=None) -> list[Option]:
    return [Option(x, s, source) for x, s in sorted(distribution.items(), key=lambda kv: (-kv[1], str(kv[0])))
            if permis is None or x in permis]


# ═══════════════════════════════ cas 8 (a) : l'import qu'impose un nom employé ═══════════════════════════════

def texte_import(n, a) -> str:
    """Un nom importé, écrit seul : `import numpy as np` → « import numpy as np » ; `from os import path` → « from os import path »."""
    if isinstance(n, ast.Import):
        return f"import {a.name}" + (f" as {a.asname}" if a.asname else "")
    module = "." * n.level + (n.module or "")
    return f"from {module} import {a.name}" + (f" as {a.asname}" if a.asname else "")


def usage_d_un_nom(F: Fichier, nom: str) -> str:
    """Le premier usage d'un nom dans le fichier : « attribut:loads » pour `json.loads`, « appel », « base » (classe de base),
    « décorateur », « autre »."""
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Name) and n.id == nom and isinstance(n.ctx, ast.Load):
            p = n._parent
            if isinstance(p, ast.Attribute) and p.value is n:
                return "attribut:" + p.attr
            if isinstance(p, ast.Call) and p.func is n:
                return "appel"
            if isinstance(p, ast.ClassDef) and n in p.bases:
                return "base"
            if isinstance(p, DEFS) and n in p.decorator_list:
                return "décorateur"
            return "autre"
    return "aucun"


def evenements_8a(F: Fichier) -> list:
    """Un événement par nom lié par un import du premier niveau et employé dans le fichier : contexte (nom, usage), attendu = l'import
    écrit seul. Exemple : `json.loads(t)` avec `import json` en tête → ({nom: json, usage: attribut:loads}, « import json »)."""
    sortie = []
    for n in F.arbre.body:
        if not isinstance(n, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(n, ast.ImportFrom) and n.module == "__future__":
            continue
        for a in n.names:
            if a.name == "*":
                continue
            nom = a.asname or (a.name.split(".")[0] if isinstance(n, ast.Import) else a.name)
            usage = usage_d_un_nom(F, nom)
            if usage == "aucun":
                continue
            relatif = isinstance(n, ast.ImportFrom) and n.level > 0
            sortie.append(({"nom": nom, "usage": usage, "relatif": relatif}, texte_import(n, a)))
    return sortie


def cles_8a(ctx: dict) -> list:
    return [("nom", ctx["nom"], ctx["usage"]), ("nom", ctx["nom"]), ("tout",)]


def tuteur_import(contexte: dict) -> list[Option]:
    """Cas 8 (a) : le nom `json` est employé (`json.loads`) et n'est lié par rien → les imports qui le lient.

    Exact d'abord : si le nom est un module de la bibliothèque (takalaya : `Corpus.module`) et qu'il est employé comme `nom.attr`,
    « import nom » ; si le nom est défini dans un module que le corpus importe déjà pour ce nom, ce module. Puis les comptes : les imports
    qui ont lié ce nom dans le corpus d'entraînement (`np` → « import numpy as np »).
    """
    nom, usage = contexte["nom"], contexte["usage"]
    d = melange([_c("8a", ("nom", nom, usage)), _c("8a", ("nom", nom))])
    sortie = {x: 0.9 * s for x, s in d.items()}
    if BIBLIOTHEQUE is not None and usage.startswith("attribut:") and BIBLIOTHEQUE.est_module(nom):
        attr = usage.split(":", 1)[1]
        exact = BIBLIOTHEQUE.definition(nom, attr) is not None
        sortie[f"import {nom}"] = max(sortie.get(f"import {nom}", 0.0), 0.95 if exact else 0.5)
    return options_de(sortie, "comptes")


def temoin_import(contexte: dict) -> list[Option]:
    """Le témoin du cas 8 (a) : les 1 000 imports les plus fréquents du corpus, sans regarder le nom."""
    return TEMOINS.get("8a", [])


TEMOINS: dict[str, list[Option]] = {}


# ═══════════════════════════════ cas 9 : les paires ═══════════════════════════════

def est_contexte_with(n) -> bool:
    p = getattr(n, "_parent", None)
    return isinstance(p, ast.withitem) and p.context_expr is n


def sequences_9(F: Fichier) -> list[tuple[str, tuple[str, ...], str]]:
    """Pour chaque fonction : les noms appelés, dans l'ordre de leur première apparition (un appel qui ouvre un `with` n'est pas compté :
    le `with` ferme pour lui) ; pour chaque classe : ses méthodes dans l'ordre. Exemple : `f = open(p); d = f.read(); f.close()` →
    (« fonction », (open, read, close))."""
    sortie = []
    for f, _ in F.fonctions():
        vus, noms = set(), []
        for n in Fichier.noeuds_de_portee(f):
            if isinstance(n, ast.Call) and not est_contexte_with(n):
                m = dernier_nom(n.func)
                if m and m not in vus:
                    vus.add(m)
                    noms.append(m)
        if len(noms) >= 2:
            sortie.append(("fonction", tuple(noms[:40]), f.name))
    for c in ast.walk(F.arbre):
        if isinstance(c, ast.ClassDef):
            noms = [x.name for x in c.body if isinstance(x, DEFS)]
            noms = list(dict.fromkeys(noms))
            if len(noms) >= 2:
                sortie.append(("classe", tuple(noms[:60]), c.name))
    return sortie


def evenements_9(F: Fichier) -> list:
    """Un événement par élément A d'une séquence : contexte (sorte, A), attendu = l'ensemble des éléments écrits après A dans la même
    portée (un `frozenset` : une option est juste si elle en fait partie)."""
    sortie = []
    for sorte, noms, ou in sequences_9(F):
        for i, a in enumerate(noms[:-1]):
            sortie.append(({"sorte": sorte, "élément": a, "où": ou}, frozenset(noms[i + 1:])))
    return sortie


def catalogue_des_paires(sequences: list, min_a: int = 20, min_ab: int = 5, lift_min: float = 2.0, par_element: int = 20) -> dict:
    """Le catalogue des paires, compté sur le train : pour chaque élément A (au moins `min_a` portées), les B écrits après A avec
    P(B après A | A) et le lift P(B après A | A) / P(B) ; gardés : au moins `min_ab` portées, lift ≥ `lift_min`.

    Exemple (comptes réels attendus) : A = « acquire » → [(« release », 0,8, lift 300), …] ; A = « setUp » → [(« tearDown », …)].
    Rend aussi, par sorte, les éléments les plus fréquents (le témoin)."""
    n_scopes: Counter = Counter()
    n_a: dict = defaultdict(Counter)
    n_ab: dict = defaultdict(Counter)
    for sorte, noms in sequences:
        n_scopes[sorte] += 1
        for x in noms:
            n_a[sorte][x] += 1
    vocab = {s: {x for x, v in c.items() if v >= min_a} for s, c in n_a.items()}
    for sorte, noms in sequences:
        v = vocab[sorte]
        gardes = [x for x in noms if x in v]
        for i, a in enumerate(gardes[:-1]):
            for b in gardes[i + 1:]:
                n_ab[(sorte, a)][b] += 1
    catalogue: dict = {"paires": {}, "fréquents": {}}
    for (sorte, a), compteur in n_ab.items():
        na = n_a[sorte][a]
        liste = []
        for b, nab in compteur.items():
            if nab < min_ab:
                continue
            p = nab / na
            pb = n_a[sorte][b] / n_scopes[sorte]
            lift = p / pb if pb else 0.0
            if lift >= lift_min:
                liste.append((b, p, lift, nab))
        liste.sort(key=lambda x: (-x[1], x[0]))
        if liste:
            catalogue["paires"][(sorte, a)] = liste[:par_element]
    for sorte, c in n_a.items():
        catalogue["fréquents"][sorte] = [(x, v / n_scopes[sorte]) for x, v in c.most_common(200)]
    return catalogue


def tuteur_paires(contexte: dict) -> list[Option]:
    """Cas 9 : l'élément A vient d'être écrit (un appel dans une fonction, une méthode dans une classe) → les éléments B qui vont avec,
    rangés par P(B écrit après A | A), seulement ceux qui lui sont liés (lift ≥ 2 : B est plus fréquent après A qu'ailleurs).
    Exemple : `lock.acquire()` → « release » ; `def setUp` → « tearDown » ; `f = open(p)` hors `with` → « close »."""
    liste = (CATALOGUE_PAIRES or {}).get("paires", {}).get((contexte["sorte"], contexte["élément"]), [])
    return [Option(b, p, "comptes") for b, p, _, _ in liste]


def temoin_paires(contexte: dict) -> list[Option]:
    """Le témoin du cas 9 : les éléments les plus fréquents de la sorte, sans regarder A."""
    freq = (CATALOGUE_PAIRES or {}).get("fréquents", {}).get(contexte["sorte"], [])
    return [Option(b, p, "comptes") for b, p in freq if b != contexte["élément"]]


# ═══════════════════════════════ cas 18 : l'ordre des opérations (le premier niveau d'un module) ═══════════════════════════════

def genre_d_instruction(s, i: int) -> str:
    if i == 0 and isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
        return "docstring"
    if isinstance(s, ast.ImportFrom):
        return "future" if s.module == "__future__" else ("from_import_relatif" if s.level else "from_import")
    if isinstance(s, ast.Import):
        return "import"
    if isinstance(s, (ast.Assign, ast.AnnAssign)):
        v = s.value
        if v is None or isinstance(v, ast.Constant) or (isinstance(v, (ast.List, ast.Tuple, ast.Set, ast.Dict)) and all(
                isinstance(e, ast.Constant) for e in getattr(v, "elts", getattr(v, "values", [])))):
            return "constante"
        if isinstance(v, ast.Call):
            return "affectation_appel"
        return "affectation"
    if isinstance(s, DEFS):
        return "def"
    if isinstance(s, ast.ClassDef):
        return "classe"
    if isinstance(s, ast.If):
        t = s.test
        if isinstance(t, ast.Compare) and isinstance(t.left, ast.Name) and t.left.id == "__name__":
            return "si_main"
        return "si"
    if isinstance(s, ast.Try):
        return "essai"
    if isinstance(s, ast.Expr):
        return "appel" if isinstance(s.value, ast.Call) else "expression"
    return type(s).__name__.lower()


def liaisons_de(s) -> set[str]:
    """Les noms qu'une instruction du premier niveau lie dans le module."""
    noms = set()
    if isinstance(s, ast.Import):
        for a in s.names:
            noms.add(a.asname or a.name.split(".")[0])
    elif isinstance(s, ast.ImportFrom):
        for a in s.names:
            if a.name != "*":
                noms.add(a.asname or a.name)
    elif isinstance(s, DEFS + (ast.ClassDef,)):
        noms.add(s.name)
    elif isinstance(s, ast.Assign):
        for t in s.targets:
            noms.update(noms_lies(t))
    elif isinstance(s, (ast.AnnAssign, ast.AugAssign)):
        noms.update(noms_lies(s.target))
    elif isinstance(s, (ast.For, ast.AsyncFor)):
        noms.update(noms_lies(s.target))
        for x in s.body + s.orelse:
            noms |= liaisons_de(x)
    elif isinstance(s, (ast.With, ast.AsyncWith)):
        for it in s.items:
            if it.optional_vars is not None:
                noms.update(noms_lies(it.optional_vars))
        for x in s.body:
            noms |= liaisons_de(x)
    elif isinstance(s, (ast.If, ast.While)):
        for x in s.body + s.orelse:
            noms |= liaisons_de(x)
    elif isinstance(s, ast.Try):
        for x in s.body + s.orelse + s.finalbody + [y for h in s.handlers for y in h.body]:
            noms |= liaisons_de(x)
    return noms


def lectures_au_chargement(s) -> tuple[set[str], set[str]]:
    """(noms lus quand le module s'exécute, noms lus plus tard dans des corps de fonctions) pour une instruction du premier niveau.
    Les annotations ne sont pas comptées (elles peuvent être différées)."""
    tout_de_suite, plus_tard = set(), set()
    pile = [(s, False)]
    while pile:
        n, differe = pile.pop()
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            (plus_tard if differe else tout_de_suite).add(n.id)
        if isinstance(n, DEFS):
            for d in n.decorator_list + [x for x in n.args.defaults + n.args.kw_defaults if x is not None]:
                pile.append((d, differe))
            for x in n.body:
                pile.append((x, True))
            continue
        if isinstance(n, ast.Lambda):
            for d in [x for x in n.args.defaults + n.args.kw_defaults if x is not None]:
                pile.append((d, differe))
            pile.append((n.body, True))
            continue
        if isinstance(n, (ast.arg,)) or (isinstance(n, ast.AnnAssign)):
            if isinstance(n, ast.AnnAssign):
                pile.append((n.target, differe))
                if n.value is not None:
                    pile.append((n.value, differe))
            continue
        for c in ast.iter_child_nodes(n):
            pile.append((c, differe))
    return tout_de_suite, plus_tard


def module_18(F: Fichier) -> dict | None:
    """Le premier niveau d'un module mis à plat : pour chaque instruction, son genre, les noms du module qu'elle lit au chargement
    (dépendances exactes), ceux qu'elle lit plus tard (préférence), ceux qu'elle lie, son empreinte (pour départager sans l'ordre)."""
    corps = F.arbre.body
    if len(corps) < 2:
        return None
    instr = []
    for i, s in enumerate(corps):
        lus, plus_tard = lectures_au_chargement(s)
        instr.append({"genre": genre_d_instruction(s, i), "lie": liaisons_de(s), "lus": lus, "plus_tard": plus_tard,
                      "empreinte": empreinte(ast.dump(s))})
    du_module = set().union(*(x["lie"] for x in instr))
    for x in instr:
        x["dépend"] = (x["lus"] & du_module) - x["lie"]
        x["préfère"] = (x["plus_tard"] & du_module) - x["lie"]
    return {"instructions": instr}


def permis_18(module: dict, places: tuple[int, ...]) -> list[int]:
    """Les instructions restantes que la règle permet d'écrire maintenant : toutes leurs dépendances de chargement sont liées par une
    instruction déjà écrite."""
    instr = module["instructions"]
    lies = set().union(*(instr[j]["lie"] for j in places)) if places else set()
    restants = [j for j in range(len(instr)) if j not in set(places)]
    return [j for j in restants if instr[j]["dépend"] <= lies]


def evenements_18(F: Fichier, max_instructions: int = 80) -> list:
    """Un événement par pas d'écriture du premier niveau : contexte (le module, les instructions déjà écrites), attendu = l'indice de
    l'instruction écrite à ce pas dans le vrai fichier."""
    m = module_18(F)
    if m is None or len(m["instructions"]) > max_instructions:
        return []
    return [({"module": m, "écrites": tuple(range(i))}, i) for i in range(len(m["instructions"]))]


def violations_18(m: dict) -> int:
    """Combien d'instructions du vrai fichier lisent au chargement un nom du module qui n'est lié que plus bas (la règle est violée)."""
    lies, v = set(), 0
    for x in m["instructions"]:
        if not x["dépend"] <= lies | x["lie"]:
            v += 1
        lies |= x["lie"]
    return v


def compter_18(F: Fichier, C: Comptes) -> None:
    m = module_18(F)
    if m is None:
        return
    prec = "⟨début⟩"
    for x in m["instructions"]:
        C.ajouter("18", [("après", prec), ("tout",)], x["genre"])
        prec = x["genre"]
    C.divers["18 modules"] += 1
    C.divers["18 violations"] += violations_18(m)


def tuteur_ordre(contexte: dict) -> list[Option]:
    """Cas 18 : quelle instruction du premier niveau écrire maintenant, parmi celles qui restent.

    Exact d'abord : seules les instructions dont les dépendances de chargement sont déjà liées sont permises (une classe dont la base est
    définie plus bas n'est pas permise). Puis les comptes : P(genre | genre précédent) (après la docstring, un import ; après les imports,
    des constantes ou des définitions), plus une préférence pour une définition que d'autres restantes emploient. L'ordre du vrai fichier
    n'est jamais lu : à égalité, l'empreinte du texte départage.
    """
    m, places = contexte["module"], contexte["écrites"]
    instr = m["instructions"]
    prec = instr[places[-1]]["genre"] if places else "⟨début⟩"
    d = melange([_c("18", ("après", prec)), _c("18", ("tout",))])
    restants = [j for j in range(len(instr)) if j not in set(places)]
    lies_restants = defaultdict(int)
    for j in restants:
        for nom in instr[j]["préfère"] | instr[j]["dépend"]:
            lies_restants[nom] += 1
    sortie = []
    for j in permis_18(m, places):
        x = instr[j]
        demandes = sum(lies_restants[nom] for nom in x["lie"])
        s = math.log(d.get(x["genre"], 1e-6)) + 0.3 * math.log1p(demandes) + (x["empreinte"] % 1000) * 1e-9
        sortie.append(Option(j, s, "comptes"))
    return sortie


def temoin_ordre(contexte: dict) -> list[Option]:
    """Le témoin du cas 18 : toutes les instructions restantes, dans l'ordre de leur empreinte (ni règle, ni compte)."""
    instr = contexte["module"]["instructions"]
    places = set(contexte["écrites"])
    return [Option(j, -(instr[j]["empreinte"] % 1000) * 1e-9, "état") for j in range(len(instr)) if j not in places]


# ═══════════════════════════════ cas 20 : la fin du travail (le corps d'une fonction) ═══════════════════════════════

def genre_court(s) -> str:
    if isinstance(s, ast.Expr):
        if isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
            return "docstring"
        return "appel" if isinstance(s.value, ast.Call) else "expression"
    return type(s).__name__


def parametres_a_lire(f) -> list[str]:
    a = f.args
    noms = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    return [n for n in noms if n not in ("self", "cls") and not n.startswith("_")]


def evenements_20(F: Fichier) -> list:
    """Un événement par préfixe du corps d'une fonction (après chaque instruction du premier niveau du corps) : contexte (la dernière
    instruction, les paramètres pas encore lus, un retour annoncé et pas encore rendu, un `return` déjà écrit, le nombre d'instructions),
    attendu « finir » à la dernière instruction, « continuer » avant."""
    sortie = []
    for f, _ in F.fonctions():
        if est_bouchon(f):
            continue
        params = parametres_a_lire(f)
        annonce = f.returns is not None and not (isinstance(f.returns, ast.Constant) and f.returns.value is None)
        lus: set[str] = set()
        rendu = False
        n = len(f.body)
        for k, s in enumerate(f.body, 1):
            for x in ast.walk(s):
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load):
                    lus.add(x.id)
                elif isinstance(x, ast.Return) and x.value is not None:
                    rendu = True
            ctx = {"dernière": genre_court(s), "non_lus": sum(1 for p in params if p not in lus),
                   "retour_dû": annonce and not rendu, "a_rendu": rendu, "k": min(k, 8)}
            sortie.append((ctx, "finir" if k == n else "continuer"))
    return sortie


def cles_20(ctx: dict) -> list:
    return [("plein", ctx["dernière"], ctx["non_lus"] > 0, ctx["retour_dû"], ctx["a_rendu"], ctx["k"]),
            ("court", ctx["dernière"], ctx["non_lus"] > 0, ctx["retour_dû"]), ("dernière", ctx["dernière"]), ("tout",)]


def compter_20(F: Fichier, C: Comptes) -> None:
    for ctx, att in evenements_20(F):
        C.ajouter("20", cles_20(ctx), att)
        C.ajouter("20-témoin", [("k", ctx["k"])], att)
    # un paramètre jamais lu (le plan demande de le compter)
    for f, _ in F.fonctions():
        if est_bouchon(f):
            continue
        lus = {x.id for x in ast.walk(f) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)}
        params = parametres_a_lire(f)
        C.divers["20 fonctions"] += 1
        C.divers["20 paramètres"] += len(params)
        jamais = [p for p in params if p not in lus]
        C.divers["20 paramètres jamais lus"] += len(jamais)
        C.divers["20 fonctions avec un paramètre jamais lu"] += bool(jamais)
        C.divers["20 return au premier niveau pas en dernier"] += sum(
            1 for s in f.body[:-1] if isinstance(s, (ast.Return, ast.Raise)))


def tuteur_fin(contexte: dict) -> list[Option]:
    """Cas 20 : finir la fonction ou continuer ?

    Exact d'abord : un `return` ou un `raise` au premier niveau du corps ferme la fonction (ce qui suivrait ne s'exécute jamais) →
    « finir » seul. Puis les comptes, par (dernière instruction, un paramètre encore jamais lu, un retour annoncé et pas encore rendu, un
    `return` déjà écrit, longueur) : un paramètre jamais lu ou un `-> int` sans `return` poussent à continuer.
    """
    if contexte["dernière"] in ("Return", "Raise"):
        return [Option("finir", 1.0, "schéma")]
    d = melange([_c("20", k) for k in cles_20(contexte)])
    return options_de({"finir": d.get("finir", 0.0), "continuer": d.get("continuer", 0.0)}, "comptes")


def temoin_fin(contexte: dict) -> list[Option]:
    """Le témoin du cas 20 : P(finir | nombre d'instructions écrites) seul."""
    d = melange([_c("20-témoin", ("k", contexte["k"]))])
    return options_de({"finir": d.get("finir", 0.0), "continuer": d.get("continuer", 0.0)}, "comptes")


# ═══════════════════════════════ cas 23 : la garde avant usage ═══════════════════════════════

GARDES = ("garde:is None", "garde:is not None", "garde:not v", "garde:v", "condition:autre", "usage direct")


def categorie_d_usage(u) -> str:
    """Le premier usage `u` (un `ast.Name` lu) d'une valeur, en catégorie : `if m is None` → « garde:is None » ; `if not m` → « garde:not
    v » ; `if m:` ou `m and m.group()` → « garde:v » ; `m.group(1)` → « usage direct »."""
    p = u._parent
    if isinstance(p, ast.Compare) and p.left is u and len(p.ops) == 1:
        droite = p.comparators[0]
        if isinstance(droite, ast.Constant) and droite.value is None:
            return "garde:is None" if isinstance(p.ops[0], (ast.Is, ast.Eq)) else "garde:is not None"
        return "condition:autre"
    if isinstance(p, ast.Compare):
        return "condition:autre"
    if isinstance(p, ast.UnaryOp) and isinstance(p.op, ast.Not):
        return "garde:not v"
    if isinstance(p, (ast.If, ast.While, ast.IfExp, ast.Assert)) and p.test is u:
        return "garde:v"
    if isinstance(p, ast.BoolOp):
        return "garde:v"
    return "usage direct"


def rend_none_du_producteur(F: Fichier, appel: ast.Call, classe) -> bool | None:
    """Le producteur `appel` peut-il rendre `None` ? Une fonction du fichier ou une méthode de la classe englobante : son corps
    (`peut_rendre_none`) ; un nom importé de la bibliothèque : son corps dans takalaya ; sinon rien."""
    func = appel.func
    if isinstance(func, ast.Name) and func.id in F.defs_du_module() and isinstance(F.defs_du_module()[func.id], DEFS):
        return peut_rendre_none(F.defs_du_module()[func.id])
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "self" and classe is not None:
        for x in classe.body:
            if isinstance(x, DEFS) and x.name == func.attr:
                return peut_rendre_none(x)
        return None
    ext = F.externe(texte_pointe(func))
    if ext is not None and BIBLIOTHEQUE is not None:
        return BIBLIOTHEQUE.rend_none(*ext)
    return None


def evenements_23(F: Fichier) -> list:
    """Un événement par `v = producteur(...)` (une seule cible, un nom) suivi d'un usage de `v` dans la même portée : contexte (le
    producteur écrit en entier, son dernier nom, peut-il rendre None), attendu = la catégorie du premier usage."""
    sortie = []
    portees = [(f, c) for f, c in F.fonctions()] + [(F.arbre, None)]
    for racine, classe in portees:
        noeuds = Fichier.noeuds_de_portee(racine)
        noms = defaultdict(list)
        for n in noeuds:
            if isinstance(n, ast.Name):
                noms[n.id].append(n)
        for n in noeuds:
            if not (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                    and isinstance(n.value, ast.Call)):
                continue
            v = n.targets[0].id
            apres = fin(n)
            usage = next((u for u in noms[v] if isinstance(u.ctx, ast.Load) and pos(u) >= apres), None)
            if usage is None:
                continue
            prod = texte_pointe(n.value.func)
            dern = dernier_nom(n.value.func)
            if dern is None:
                continue
            ctx = {"producteur": prod or ("?." + dern), "dernier": dern,
                   "rend_none": rend_none_du_producteur(F, n.value, classe)}
            sortie.append((ctx, categorie_d_usage(usage)))
    return sortie


def cles_23(ctx: dict) -> list:
    prod = ctx["producteur"]
    tete = prod.split(".")[0]
    # le producteur écrit en entier n'a de sens que si sa tête n'est pas une variable locale quelconque (un module, self)
    return [("producteur", prod), ("dernier", ctx["dernier"], ctx["rend_none"]), ("dernier", ctx["dernier"]),
            ("rend_none", ctx["rend_none"]), ("tout",)] if tete else [("tout",)]


def tuteur_garde(contexte: dict) -> list[Option]:
    """Cas 23 : après `v = producteur(...)`, le premier usage de `v` est-il une garde, et laquelle ?

    Exact d'abord : takalaya lit le corps du producteur (dans le fichier, ou dans la base de la bibliothèque : `re.match` → `re.py`) et
    dit s'il peut rendre `None` (un `return` nu, `return None`, un chemin qui finit sans `return`, une annotation `Optional`) ; ce fait
    est un niveau du contexte. Puis les comptes : le producteur écrit en entier (`re.match`), son dernier nom avec le fait None, son
    dernier nom, le fait None seul, tout.
    """
    d = melange([_c("23", k) for k in cles_23(contexte)])
    return options_de({g: d.get(g, 0.0) for g in GARDES}, "comptes")


def temoin_garde(contexte: dict) -> list[Option]:
    """Le témoin du cas 23 : la répartition des premiers usages sur tout le corpus, sans regarder le producteur."""
    d = melange([_c("23", ("tout",))])
    return options_de({g: d.get(g, 0.0) for g in GARDES}, "comptes")


# ═══════════════════════════════ cas 25 : le triplet de l'accumulateur ═══════════════════════════════

ACCUMULE = {"append", "extend", "insert", "add", "update", "appendleft", "setdefault"}
COLLECTIONS = {"defaultdict", "OrderedDict", "Counter", "deque", "set", "list", "dict", "frozenset", "tuple", "str", "bytearray"}


def forme_d_init(v) -> str:
    """La forme d'une valeur initiale : `[]` → « [] » ; `set()` → « set() » ; `defaultdict(list)` → « defaultdict() » ; `0` → « 0 »."""
    if v is None:
        return "absent"
    if isinstance(v, ast.List):
        return "[]" if not v.elts else "[…]"
    if isinstance(v, ast.Dict):
        return "{}" if not v.keys else "{…}"
    if isinstance(v, ast.Set):
        return "{…}ensemble"
    if isinstance(v, ast.Tuple):
        return "()" if not v.elts else "(…)"
    if isinstance(v, ast.Constant):
        if isinstance(v.value, str):
            return "''" if v.value == "" else "'…'"
        if isinstance(v.value, bytes):
            return "b''"
        if isinstance(v.value, bool) or v.value is None:
            return repr(v.value)
        if isinstance(v.value, (int, float)):
            return "0" if v.value == 0 else "nombre"
    if isinstance(v, ast.Call):
        nom = dernier_nom(v.func)
        if nom in COLLECTIONS:
            return f"{nom}()" if not v.args and not v.keywords else f"{nom}(…)"
        return "appel"
    if isinstance(v, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return "compréhension"
    if isinstance(v, (ast.Name, ast.Attribute, ast.Subscript)):
        return "copie"
    return "autre"


def methode_d_accumulation(n) -> tuple[str, str] | None:
    """(variable, manière) si `n` accumule dans une variable locale : `acc.append(x)` → (acc, append) ; `acc[k] = v` → (acc, [k]=) ;
    `acc += 'x'` → (acc, +=:str)."""
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
            and n.func.attr in ACCUMULE:
        return n.func.value.id, n.func.attr
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
                return t.value.id, "[k]="
    if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and isinstance(n.op, ast.Add):
        v = n.value
        if isinstance(v, (ast.JoinedStr,)) or (isinstance(v, ast.Constant) and isinstance(v.value, str)):
            sorte = "str"
        elif isinstance(v, ast.Constant) and isinstance(v.value, (int, float)):
            sorte = "nombre"
        elif isinstance(v, (ast.List, ast.ListComp)):
            sorte = "liste"
        else:
            sorte = "autre"
        return n.target.id, "+=:" + sorte
    return None


def usage_apres(u) -> str:
    """Le premier usage d'un accumulateur après sa boucle, en catégorie."""
    p = u._parent
    while isinstance(p, (ast.Starred, ast.keyword)):
        p = p._parent
    if isinstance(p, ast.Return):
        return "renvoi"
    if isinstance(p, ast.Call):
        return "argument" if p.func is not u else "appel"
    if isinstance(p, (ast.For, ast.comprehension)) and p.iter is u:
        return "itéré"
    if isinstance(p, ast.Attribute):
        return "attribut"
    if isinstance(p, ast.Subscript):
        return "indice"
    if isinstance(p, (ast.Assign, ast.AnnAssign)):
        return "affectation"
    if isinstance(p, (ast.If, ast.While, ast.IfExp, ast.BoolOp, ast.UnaryOp, ast.Compare, ast.Assert)):
        return "condition"
    if isinstance(p, (ast.Tuple, ast.List, ast.Dict)):
        return "dans une collection"
    if isinstance(p, ast.BinOp):
        return "opération"
    return "autre"


def evenements_25(F: Fichier) -> list:
    """Un événement par (boucle, variable accumulée dedans) : contexte (la manière d'accumuler, la portée est-elle une fonction),
    attendu = (forme de l'initialisation avant la boucle, catégorie du premier usage après la boucle). La boucle retenue est la plus
    externe qui ne contient pas l'initialisation : dans `for x in xs: ligne = [] ; for y in ys: ligne.append(y)`, c'est la boucle sur
    `ys` ; dans `acc = [] ; for x in xs: for y in ys: acc.append(y)`, celle sur `xs`."""
    sortie = []
    portees = [(f, c) for f, c in F.fonctions()] + [(F.arbre, None)]
    boucle_t = (ast.For, ast.AsyncFor, ast.While)
    for racine, _ in portees:
        noeuds = Fichier.noeuds_de_portee(racine)
        if not any(isinstance(n, boucle_t) for n in noeuds):
            continue
        affectations = defaultdict(list)
        lectures = defaultdict(list)
        for n in noeuds:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    for nom in noms_lies(t):
                        affectations[nom].append(n)
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                for nom in noms_lies(n.target):
                    affectations[nom].append(n)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                lectures[n.id].append(n)
        vus = set()
        for n in noeuds:
            r = methode_d_accumulation(n)
            if r is None:
                continue
            var, maniere = r
            boucles, p = [], n._parent
            while p is not None and p is not racine:
                if isinstance(p, boucle_t):
                    boucles.append(p)
                p = getattr(p, "_parent", None)
            if not boucles:
                continue
            if any(isinstance(b, (ast.For, ast.AsyncFor)) and var in noms_lies(b.target) for b in boucles):
                continue
            avant = [a for a in affectations[var] if fin(a) <= pos(boucles[0])]
            init_n = avant[-1] if avant else None
            retenue = boucles[0]
            for b in boucles:
                if init_n is not None and pos(b) <= pos(init_n) and fin(init_n) <= fin(b):
                    break
                retenue = b
            if (id(retenue), var) in vus:
                continue
            vus.add((id(retenue), var))
            init = forme_d_init(init_n.value) if init_n is not None else "absent"
            u = next((x for x in lectures[var] if pos(x) >= fin(retenue)), None)
            apres = usage_apres(u) if u is not None else "aucun"
            ctx = {"manière": maniere, "fonction": not isinstance(racine, ast.Module)}
            sortie.append((ctx, (init, apres)))
    return sortie


def _noeuds_sous(b, racine):
    """Les nœuds sous la boucle `b`, sans entrer dans les portées imbriquées."""
    sortie, pile = [], list(ast.iter_child_nodes(b))
    while pile:
        n = pile.pop()
        sortie.append(n)
        if isinstance(n, PORTEES):
            continue
        pile.extend(ast.iter_child_nodes(n))
    return sortie


COMPATIBLES_25 = {
    "append": {"[]", "list()", "[…]", "list(…)", "deque()", "deque(…)", "copie", "appel", "compréhension", "absent"},
    "extend": {"[]", "list()", "[…]", "list(…)", "deque()", "deque(…)", "bytearray()", "copie", "appel", "compréhension", "absent"},
    "insert": {"[]", "list()", "[…]", "list(…)", "copie", "appel", "compréhension", "absent"},
    "appendleft": {"deque()", "deque(…)", "copie", "appel", "absent"},
    "add": {"set()", "set(…)", "{…}ensemble", "copie", "appel", "compréhension", "absent"},
    "update": {"{}", "dict()", "{…}", "dict(…)", "set()", "set(…)", "Counter()", "Counter(…)", "OrderedDict()", "defaultdict(…)",
               "copie", "appel", "compréhension", "absent"},
    "setdefault": {"{}", "dict()", "{…}", "dict(…)", "OrderedDict()", "copie", "appel", "compréhension", "absent"},
    "[k]=": {"{}", "dict()", "{…}", "dict(…)", "OrderedDict()", "OrderedDict(…)", "defaultdict()", "defaultdict(…)", "Counter()",
             "[]", "[…]", "list(…)", "copie", "appel", "compréhension", "absent"},
    "+=:str": {"''", "'…'", "str()", "str(…)", "copie", "appel", "absent"},
    "+=:nombre": {"0", "nombre", "copie", "appel", "absent", "None"},
    "+=:liste": {"[]", "list()", "[…]", "list(…)", "copie", "appel", "compréhension", "absent"},
}


def tuteur_accumulateur_init(contexte: dict) -> list[Option]:
    """Cas 25 (a) : une boucle accumule dans `acc` → l'initialisation à écrire avant la boucle.

    Exact d'abord : la manière d'accumuler fixe le type (`append`, `extend` → une liste ; `add` → un ensemble ; `acc[k] = …` → un
    dictionnaire ou une liste ; `+= 'x'` → une chaîne ; `+= 1` → un nombre) : les formes d'un autre type sortent de la liste. Puis les
    comptes : P(forme | manière, portée)."""
    m = contexte["manière"]
    d = melange([_c("25a", ("manière", m, contexte["fonction"])), _c("25a", ("manière", m)), _c("25a", ("tout",))])
    permis = COMPATIBLES_25.get(m)
    return options_de(d, "comptes", permis)


def temoin_accumulateur_init(contexte: dict) -> list[Option]:
    """Le témoin du cas 25 (a) : les formes d'initialisation les plus fréquentes, sans regarder la manière d'accumuler."""
    return options_de(melange([_c("25a", ("tout",))]), "comptes")


def tuteur_accumulateur_usage(contexte: dict) -> list[Option]:
    """Cas 25 (b) : après la boucle, le premier usage de l'accumulateur (le rendre, le passer, l'itérer…), par P(usage | manière,
    portée)."""
    m = contexte["manière"]
    return options_de(melange([_c("25b", ("manière", m, contexte["fonction"])), _c("25b", ("manière", m)),
                               _c("25b", ("tout",))]), "comptes")


def temoin_accumulateur_usage(contexte: dict) -> list[Option]:
    return options_de(melange([_c("25b", ("tout",))]), "comptes")


def compter_25(F: Fichier, C: Comptes) -> None:
    for ctx, (init, apres) in evenements_25(F):
        cles = [("manière", ctx["manière"], ctx["fonction"]), ("manière", ctx["manière"]), ("tout",)]
        C.ajouter("25a", cles, init)
        C.ajouter("25b", cles, apres)


# ═══════════════════════════════ cas 31 : muter ou rendre ═══════════════════════════════

CONTREPARTIES_31 = {"sort": "sorted(x)", "reverse": "reversed(x)"}
OPTIONS_31 = ("tel quel", "sorted(x)", "reversed(x)", "x.m() puis y = x", "x.m() seul", "x = x.m()")


def place_d_un_appel(n) -> str:
    return "instruction" if isinstance(n._parent, ast.Expr) else "valeur"


def evenements_31(F: Fichier) -> list:
    """Un événement par appel de méthode `x.m(...)` : contexte (m, place : instruction seule ou valeur employée, la cible de
    l'affectation est-elle `x` lui-même), attendu « tel quel » (le code réel est supposé juste)."""
    sortie = []
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            p = n._parent
            cible_x = isinstance(p, ast.Assign) and len(p.targets) == 1 and \
                ast.dump(p.targets[0]).replace("Store()", "Load()") == ast.dump(n.func.value)
            sortie.append(({"méthode": n.func.attr, "place": place_d_un_appel(n), "cible_est_x": cible_x}, "tel quel"))
    return sortie


def mutations_31(F: Fichier) -> list:
    """Les erreurs fabriquées depuis du code réel, et leur correction attendue :
    (1) `y = sorted(x)` → `y = x.sort()` : attendu « sorted(x) » ;
    (2) `x = x.strip()` (m rend une valeur neuve) → `x.strip()` seul : attendu « x = x.m() » ;
    (3) `x.append(v)` seul (m modifie et rend None) → `x = x.append(v)` : attendu « x.m() seul »."""
    sortie = []
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("sorted",) and len(n.args) == 1 \
                and isinstance(n.args[0], (ast.Name, ast.Attribute)) and not isinstance(n._parent, ast.Expr):
            sortie.append(({"méthode": "sort", "place": "valeur", "cible_est_x": False, "mutation": "sorted→sort"}, "sorted(x)"))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            p = n._parent
            if isinstance(p, ast.Assign) and len(p.targets) == 1 and \
                    ast.dump(p.targets[0]).replace("Store()", "Load()") == ast.dump(n.func.value):
                sortie.append(({"méthode": n.func.attr, "place": "instruction", "cible_est_x": False, "mutation": "x = x.m()→x.m()"},
                               "x = x.m()"))
            elif isinstance(p, ast.Expr) and isinstance(n.func.value, ast.Name):
                sortie.append(({"méthode": n.func.attr, "place": "valeur", "cible_est_x": True, "mutation": "x.m()→x = x.m()"},
                               "x.m() seul"))
    return sortie


def tuteur_muter_ou_rendre(contexte: dict) -> list[Option]:
    """Cas 31 : la méthode `m` est-elle employée comme il faut ? Une méthode qui modifie l'objet et rend None (`list.sort`,
    `list.append`) ne s'affecte pas ; une méthode qui rend une valeur neuve (`str.replace`, `str.strip`) ne se laisse pas tomber.

    La sorte de `m` est lue dans les comptes du corpus : la part de ses appels employés comme valeur (`list.append` : < 1 % ;
    `str.strip` : > 99 %). Options : « tel quel », puis la correction qui va avec la sorte (`y = x.sort()` → `sorted(x)` ou
    « x.m() puis y = x » ; `x = x.append(v)` → « x.m() seul » ; `x.strip()` seul → « x = x.m() »), chacune avec le score tiré de la
    même part."""
    m, place = contexte["méthode"], contexte["place"]
    c = _c("31", ("méthode", m))
    n = sum(c.values()) if c else 0
    p_valeur = (c.get("valeur", 0) + 0.5) / (n + 1) if c else 0.5
    p_instr = 1 - p_valeur
    confiance = n / (n + 20)
    options = {}
    if place == "valeur":
        options["tel quel"] = 1 - confiance * p_instr
        if contexte.get("cible_est_x"):
            options["x.m() seul"] = confiance * p_instr
        else:
            if m in CONTREPARTIES_31:
                options[CONTREPARTIES_31[m]] = confiance * p_instr
                options["x.m() puis y = x"] = confiance * p_instr * 0.5
            else:
                options["x.m() puis y = x"] = confiance * p_instr
    else:
        options["tel quel"] = 1 - confiance * p_valeur
        options["x = x.m()"] = confiance * p_valeur
    return options_de(options, "comptes")


def temoin_muter_ou_rendre(contexte: dict) -> list[Option]:
    """Le témoin du cas 31 : toutes les écritures possibles, « tel quel » d'abord, sans regarder la méthode."""
    return [Option(x, -i, "schéma") for i, x in enumerate(OPTIONS_31)]


def compter_31(F: Fichier, C: Comptes) -> None:
    for ctx, _ in evenements_31(F):
        C.ajouter("31", [("méthode", ctx["méthode"])], ctx["place"])


# ═══════════════════════════════ cas 33 : la signature héritée ═══════════════════════════════

def bases_resolues(F: Fichier, classe: ast.ClassDef) -> list:
    """Les classes de base d'une classe, de la plus proche à la plus lointaine : celles du fichier (des `ast.ClassDef`, suivies de
    proche en proche) et celles de la bibliothèque (des (module, nom), lues dans takalaya)."""
    sortie, vus, file = [], set(), [classe]
    while file and len(sortie) < 12:
        c = file.pop(0)
        for b in c.bases:
            pointe = texte_pointe(b)
            if pointe is None or pointe in vus or pointe == "object":
                continue
            vus.add(pointe)
            locale = F.defs_du_module().get(pointe)
            if isinstance(locale, ast.ClassDef) and locale is not c:
                sortie.append(locale)
                file.append(locale)
                continue
            ext = F.externe(pointe)
            if ext is not None:
                sortie.append(ext)
    return sortie


def signatures_heritees(F: Fichier, classe: ast.ClassDef, methode: str) -> list[str]:
    """Les signatures de `methode` dans les classes de base, de la plus proche à la plus lointaine (fichier, puis bibliothèque)."""
    sortie = []
    for b in bases_resolues(F, classe):
        if isinstance(b, ast.ClassDef):
            for x in b.body:
                if isinstance(x, DEFS) and x.name == methode:
                    s = signature(x)
                    if s not in sortie:
                        sortie.append(s)
        elif BIBLIOTHEQUE is not None:
            for s in BIBLIOTHEQUE.signatures_de_methode(b[0], b[1], methode):
                if s not in sortie:
                    sortie.append(s)
    return sortie


def evenements_33(F: Fichier, avec_parents: bool = True) -> list:
    """Un événement par méthode d'une classe qui a des bases : contexte (le nom de la méthode, les signatures de ce nom chez les parents
    — vide si aucun parent connu ne la définit), attendu = sa signature."""
    sortie = []
    for f, classe in F.fonctions():
        if classe is None or not classe.bases:
            continue
        parents = signatures_heritees(F, classe, f.name) if avec_parents else []
        sortie.append(({"méthode": f.name, "parents": parents}, signature(f)))
    return sortie


def compter_33(F: Fichier, C: Comptes) -> None:
    for f, classe in F.fonctions():
        if classe is not None:
            C.ajouter("33", [("méthode", f.name)], signature(f))


SIGNATURES_MAX = 20     # les signatures comptées gardées (`__init__` en a des milliers)


def tuteur_signature(contexte: dict) -> list[Option]:
    """Cas 33 : redéfinir `run` dans une sous-classe → la signature du parent d'abord (exact, par l'héritage : la classe du fichier ou
    de la bibliothèque, lue dans takalaya par `hérite→`, de la plus proche à la plus lointaine), puis les signatures que ce nom de
    méthode a dans le corpus, par compte."""
    sortie = {}
    for i, s in enumerate(contexte["parents"]):
        sortie[s] = 2.0 - 0.01 * i
    d = melange([_c("33", ("méthode", contexte["méthode"]))])
    for s, p in sorted(d.items(), key=lambda kv: -kv[1])[:SIGNATURES_MAX]:
        sortie.setdefault(s, p)
    src = "types" if contexte["parents"] else "comptes"
    return options_de(sortie, src)


def temoin_signature(contexte: dict) -> list[Option]:
    """Le témoin du cas 33 : les signatures du nom de méthode dans le corpus, par compte, sans regarder les parents."""
    d = melange([_c("33", ("méthode", contexte["méthode"]))])
    return options_de(dict(sorted(d.items(), key=lambda kv: -kv[1])[:SIGNATURES_MAX]), "comptes")


# ═══════════════════════════════ cas 34 : les attributs de self ═══════════════════════════════

def evenements_34(F: Fichier) -> list:
    """Un événement par lecture `self.X` dans une méthode : contexte (ce que la classe sait de ses attributs — posés dans `__init__`,
    posés ailleurs, méthodes et noms de classe, hérités —, les lectures `self.Y` de la classe, la lecture courante retirée), attendu X."""
    sortie = []
    for c in [n for n in ast.walk(F.arbre) if isinstance(n, ast.ClassDef)]:
        init, ailleurs, methodes = set(), set(), set()
        for x in c.body:
            if isinstance(x, DEFS + (ast.ClassDef,)):
                methodes.add(x.name)
            elif isinstance(x, ast.Assign):
                for t in x.targets:
                    methodes.update(noms_lies(t))
            elif isinstance(x, (ast.AnnAssign, ast.AugAssign)):
                methodes.update(noms_lies(x.target))
        lectures = []
        for f in [x for x in c.body if isinstance(x, DEFS)]:
            if not f.args.args or f.args.args[0].arg != "self":
                continue
            for n in ast.walk(f):
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self":
                    if isinstance(n.ctx, ast.Store):
                        (init if f.name == "__init__" else ailleurs).add(n.attr)
                    elif isinstance(n.ctx, ast.Load):
                        lectures.append(n.attr)
        if not lectures:
            continue
        herites = set()
        for b in bases_resolues(F, c):
            if isinstance(b, ast.ClassDef):
                herites |= membres_de_classe(b)
            elif BIBLIOTHEQUE is not None:
                herites |= BIBLIOTHEQUE.membres(b[0], b[1])
        compte = Counter(lectures)
        classe = {"init": frozenset(init), "ailleurs": frozenset(ailleurs), "méthodes": frozenset(methodes),
                  "hérités": frozenset(herites), "lectures": compte, "bases_inconnues": any(
                      texte_pointe(b) is None or (F.externe(texte_pointe(b)) is None and texte_pointe(b) not in F.defs_du_module()
                                                  and texte_pointe(b) != "object") for b in c.bases)}
        attributs_du_fichier = Counter(n.attr for n in ast.walk(F.arbre) if isinstance(n, ast.Attribute))
        for x in lectures:
            sortie.append(({"classe": classe, "courant": x, "fichier": attributs_du_fichier}, x))
    return sortie


def tuteur_attributs_self(contexte: dict) -> list[Option]:
    """Cas 34 : `self.⟨?⟩` dans une méthode → les attributs que la classe a (exact : posés dans `__init__` ou une autre méthode,
    méthodes et noms du corps de la classe, membres hérités des classes de base du fichier ou de la bibliothèque lues dans takalaya),
    rangés par usage dans la classe (la lecture qu'on cherche est retirée du compte)."""
    c = contexte["classe"]
    lectures = Counter(c["lectures"])
    lectures[contexte["courant"]] -= 1
    noms = c["init"] | c["ailleurs"] | c["méthodes"] | c["hérités"] | {x for x, v in lectures.items() if v > 0}
    sortie = []
    for x in sorted(noms):
        s = lectures.get(x, 0) + 0.5 * (x in c["init"]) + 0.3 * (x in c["ailleurs"] or x in c["méthodes"]) + 0.1 * (x in c["hérités"])
        src = "état" if (x in c["init"] or x in c["ailleurs"] or x in c["méthodes"]) else ("types" if x in c["hérités"] else "état")
        sortie.append(Option(x, s, src))
    return sortie


def temoin_attributs_self(contexte: dict) -> list[Option]:
    """Le témoin du cas 34 : tous les noms d'attributs écrits dans le fichier (sur n'importe quel objet), par compte, la lecture
    cherchée retirée."""
    c = Counter(contexte["fichier"])
    c[contexte["courant"]] -= 1
    return [Option(x, v, "état") for x, v in c.items() if v > 0]


# ═══════════════════════════════ cas 38 : await et les coroutines ═══════════════════════════════

def asynchrone_de_l_appele(F: Fichier, appel: ast.Call, classe) -> tuple[bool | None, str]:
    """L'appelé est-il une coroutine (`async def`) ? (vrai / faux / rien, d'où vient la réponse : fichier, bibliothèque, inconnu)."""
    func = appel.func
    defs = F.defs_du_module()
    if isinstance(func, ast.Name) and func.id in defs and isinstance(defs[func.id], DEFS):
        return isinstance(defs[func.id], ast.AsyncFunctionDef), "fichier"
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in ("self", "cls") \
            and classe is not None:
        for x in classe.body:
            if isinstance(x, DEFS) and x.name == func.attr:
                return isinstance(x, ast.AsyncFunctionDef), "fichier"
    ext = F.externe(texte_pointe(func))
    if ext is not None and BIBLIOTHEQUE is not None:
        r = BIBLIOTHEQUE.est_async(*ext)
        if r is not None:
            return r, "bibliothèque"
    return None, "inconnu"


def evenements_38(F: Fichier) -> list:
    """Un événement par appel écrit dans le corps d'un `async def` (pas dans une fonction imbriquée) : contexte (l'appelé écrit en
    entier, son dernier nom, est-il une coroutine et d'où on le sait, l'appel est-il un argument d'un autre appel), attendu « await » si
    l'appel est la valeur d'un `await`, « sans await » sinon."""
    sortie = []
    for f, classe in F.fonctions():
        if not isinstance(f, ast.AsyncFunctionDef):
            continue
        for n in Fichier.noeuds_de_portee(f):
            if not isinstance(n, ast.Call):
                continue
            dern = dernier_nom(n.func)
            if dern is None:
                continue
            p = n._parent
            attendu = "await" if isinstance(p, ast.Await) else "sans await"
            asynchrone, source = asynchrone_de_l_appele(F, n, classe)
            place = "argument" if isinstance(p, (ast.Call, ast.keyword)) else "autre"
            ctx = {"appelé": texte_pointe(n.func) or ("?." + dern), "dernier": dern, "coroutine": asynchrone, "source": source,
                   "place": place}
            sortie.append((ctx, attendu))
    return sortie


def cles_38(ctx: dict) -> list:
    return [("appelé", ctx["appelé"]), ("dernier", ctx["dernier"]), ("coroutine", ctx["coroutine"], ctx["place"]), ("tout",)]


def tuteur_await(contexte: dict) -> list[Option]:
    """Cas 38 : dans un `async def`, cet appel prend-il `await` ?

    Exact d'abord : si l'appelé est une coroutine connue (un `async def` du fichier, une méthode `async` de la classe, ou une fonction de
    la bibliothèque lue dans takalaya, `asyncio.sleep`), « await » — sauf si l'appel est passé en argument (`asyncio.gather(f())`,
    `loop.create_task(f())` : la coroutine est rendue, pas attendue). Une fonction connue comme ordinaire (`def`) n'est pas exclue
    (`asyncio.gather` est un `def` qui rend un futur, et s'attend). Puis les comptes : l'appelé écrit en entier, son dernier nom, le fait
    coroutine et la place."""
    if contexte["coroutine"] is True and contexte["place"] == "autre":
        return [Option("await", 1.0, "types"), Option("sans await", 0.0, "types")]
    d = melange([_c("38", k) for k in cles_38(contexte)])
    return options_de({"await": d.get("await", 0.0), "sans await": d.get("sans await", 0.0)}, "comptes")


def temoin_await(contexte: dict) -> list[Option]:
    """Le témoin du cas 38 : la part des appels attendus dans les `async def` du corpus, sans regarder l'appelé."""
    d = melange([_c("38", ("tout",))])
    return options_de({"await": d.get("await", 0.0), "sans await": d.get("sans await", 0.0)}, "comptes")


# ═══════════════════════════════ le comptage d'un fichier (côté train) ═══════════════════════════════

def compter_fichier(F: Fichier, C: Comptes) -> None:
    """Ajoute aux comptes tout ce qu'un fichier du côté train apprend aux tuteurs de ce module."""
    for ctx, att in evenements_8a(F):
        C.ajouter("8a", cles_8a(ctx), att)
        C.ajouter("8a-témoin", [("tout",)], att)
    C.listes["9"].extend((s, n) for s, n, _ in sequences_9(F))
    compter_18(F, C)
    compter_20(F, C)
    for ctx, att in evenements_23(F):
        C.ajouter("23", cles_23(ctx), att)
    compter_25(F, C)
    compter_31(F, C)
    compter_33(F, C)
    for ctx, att in evenements_38(F):
        C.ajouter("38", cles_38(ctx), att)
    C.divers["fichiers"] += 1


def evenements_du_fichier(F: Fichier) -> dict[str, list]:
    """Tous les événements tenus à part d'un fichier, par cas (pour le banc)."""
    return {"8a": evenements_8a(F), "9": evenements_9(F), "18": evenements_18(F), "20": evenements_20(F), "23": evenements_23(F),
            "25": evenements_25(F), "31": evenements_31(F), "31-mutations": mutations_31(F), "33": evenements_33(F),
            "34": evenements_34(F), "38": evenements_38(F)}
