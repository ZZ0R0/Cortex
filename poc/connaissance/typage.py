"""C1 de PLAN-CODE-CONTRAINTES : le calque des types — ce que le type d'une valeur permet d'écrire après elle.

À quoi ça sert : C0 (`successions.py`) dit ce qui est ATTESTÉ après un producteur (`m = re.match(...)` → `m.group` le plus souvent) ; le
type dit ce qui est PERMIS (une `re.Match` a 17 attributs publics : `group`, `groups`, `start`, `end`, `span`…) même quand le corpus ne
l'a jamais vu. Exemple réel : `re.match` rend `Match[str] | None` (typeshed, `stdlib/re.pyi`, ligne 283) ; `Match.group` rend `AnyStr`
(`str` ou `bytes`) ; donc après `m = re.match(p, s)`, `m.group(1).strip()` est permis et `m.append` ne l'est pas.

Les sources, de la plus sûre à la moins sûre :
- **typeshed, bibliothèque standard** (`data/connaissance/typeshed/stdlib`, 752 `.pyi`) : copie du typeshed que l'extension Pylance
  2026.4.1 embarque (commit `289e5d35…`, licence Apache-2.0 du projet typeshed), déjà sur la machine, rien n'est téléchargé ; le
  typeshed de jedi (`/usr/lib/python3/dist-packages/jedi/third_party/typeshed`, 2020) est plus ancien et n'est pas lu ;
- **typeshed, paquets tiers** (`stubs/`, 201 distributions : requests, six, PyYAML, setuptools, python-dateutil, pytz, mock…) ;
- **les annotations des paquets tiers** : le texte de chaque fichier des bases `code-tiers-*.rkyv` (`Archive.source`), lu comme un
  talon (corps ignorés, seules les signatures annotées comptent ; numpy, torch, pandas en partie) ; un module que typeshed décrit n'est pas relu.

Ce qui est rangé (`ecrire_calque` → `data/connaissance/types/types.rkyv`) : une notion par nom qualifié (`re.match`, `re.Match`,
`re.Match.group`, `builtins.str`), et des liens : `re.match →rend→ re.Match`, `re.match →accepte→ builtins.str`,
`re.Match.group →méthode_de→ re.Match`, `builtins.str →hérite→ typing.Sequence`, `builtins.str →opérateur:+→ builtins.str.__add__`.

Les appels du code tenu à part (`mesurer_appels`) sont relus par `ast` dans le texte de leur fichier (lu dans la base) : la portée, les
imports et les annotations s'y résolvent directement ; chaque appel est rattaché à sa cible typée par son nom, ou par le type de l'objet
sur lequel la méthode est appelée (inféré d'une ligne d'avant : `v = f(...)`, un littéral, un paramètre annoté, `self`).
"""

from __future__ import annotations

import ast
import json
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

from connaissance.sources import BASES, DONNEES

TYPESHED = DONNEES / "typeshed"
SORTIE = DONNEES / "types"
SOURCES = ("typeshed-stdlib", "typeshed-tiers", "tiers-annoté")
ALIAS_DE_TYPING = {"List": "builtins.list", "Dict": "builtins.dict", "Set": "builtins.set", "FrozenSet": "builtins.frozenset",
                   "Tuple": "builtins.tuple", "Type": "builtins.type", "Text": "builtins.str", "LiteralString": "builtins.str",
                   "DefaultDict": "collections.defaultdict", "OrderedDict": "collections.OrderedDict", "Counter": "collections.Counter",
                   "Deque": "collections.deque", "ChainMap": "collections.ChainMap", "AnyStr": None}
SANS_TYPE = {"Any", "MaybeNone", "Incomplete", "None", "NoReturn", "Never", "TypeAlias", "Unknown"}
OPERATEURS = {ast.Add: "__add__", ast.Sub: "__sub__", ast.Mult: "__mul__", ast.Div: "__truediv__", ast.FloorDiv: "__floordiv__",
              ast.Mod: "__mod__", ast.Pow: "__pow__", ast.MatMult: "__matmul__", ast.BitOr: "__or__", ast.BitAnd: "__and__",
              ast.BitXor: "__xor__", ast.LShift: "__lshift__", ast.RShift: "__rshift__"}
SIGNES = {"__add__": "+", "__sub__": "-", "__mul__": "*", "__truediv__": "/", "__floordiv__": "//", "__mod__": "%", "__pow__": "**",
          "__matmul__": "@", "__or__": "|", "__and__": "&", "__xor__": "^", "__lshift__": "<<", "__rshift__": ">>",
          "__getitem__": "[]", "__eq__": "==", "__lt__": "<", "__contains__": "in", "__iter__": "for"}


class Symbole:
    """Un nom d'un module : `classe` (membres, bases), `fonction` (une ou plusieurs signatures : surcharges et branches de version),
    `variable` (annotation), `alias` (`X = Y` ou `X: TypeAlias = Y`), `typevar` (bornes, contraintes), `import` (module visé, nom visé)."""

    __slots__ = ("sorte", "qual", "module", "noeuds", "membres", "source", "cible", "classe")

    def __init__(self, sorte: str, qual: str, module: str, source: str, noeud=None, classe: str | None = None):
        self.sorte, self.qual, self.module, self.source, self.classe = sorte, qual, module, source, classe
        self.noeuds = [noeud] if noeud is not None else []
        self.membres: dict[str, Symbole] = {}
        self.cible: tuple | None = None


def module_du_chemin(chemin: str) -> str:
    """`stdlib/os/__init__.pyi` → `os` ; `tiers/torch/nn/modules/linear.py` → `torch.nn.modules.linear`."""
    parties = chemin.split("/")
    dernier = parties[-1].rsplit(".", 1)[0]
    parties = parties[:-1] + ([] if dernier == "__init__" else [dernier])
    return ".".join(parties)


class Index:
    """Tous les modules typés lus, et la résolution des noms et des types."""

    def __init__(self, parent: "Index | None" = None):
        from collections import ChainMap
        if parent is None:
            self.modules: dict[str, dict[str, Symbole]] = {}
            self.etoiles: dict[str, list[str]] = {}
            self.source_du_module: dict[str, str] = {}
            self.classes: dict[str, Symbole] = {}
            self.fonctions: dict[str, Symbole] = {}
        else:                                  # un index de projet : ses modules par-dessus ceux de l'index commun (ChainMap)
            self.modules = ChainMap({}, parent.modules)
            self.etoiles = ChainMap({}, parent.etoiles)
            self.source_du_module = ChainMap({}, parent.source_du_module)
            self.classes = ChainMap({}, parent.classes)
            self.fonctions = ChainMap({}, parent.fonctions)
        self._membres_cache: dict[str, dict[str, Symbole]] = {}
        self._retour_cache: dict[int, frozenset] = {}

    def projet(self) -> "Index":
        """Un index pour un projet tenu à part : ses modules (le dépôt du fichier) s'ajoutent sans toucher l'index commun ; un module
        du dépôt qui porte le nom d'un module déjà lu (un `utils` tiers) ne le remplace pas."""
        return Index(self)

    # --- la lecture ---

    def ajouter_module(self, module: str, texte: str, source: str, est_paquet: bool) -> bool:
        if module in self.modules:
            return False
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError):
            return False
        table: dict[str, Symbole] = {}
        self.modules[module] = table
        self.source_du_module[module] = source
        paquet = module if est_paquet else module.rpartition(".")[0]
        self._lire_corps(arbre.body, module, paquet, table, source, None)
        return True

    def _absolu(self, paquet: str, niveau: int, nom: str | None) -> str:
        if not niveau:
            return nom or ""
        base = paquet.split(".") if paquet else []
        base = base[:len(base) - (niveau - 1)] if niveau > 1 else base
        return ".".join(base + ([nom] if nom else []))

    def _lire_corps(self, corps, module, paquet, table, source, classe: Symbole | None):
        prefixe = classe.qual if classe else module
        for st in corps:
            if isinstance(st, (ast.If, ast.Try)):
                blocs = [st.body, getattr(st, "orelse", []), getattr(st, "finalbody", []), *[h.body for h in getattr(st, "handlers", [])]]
                if isinstance(st, ast.If) and "win32" in ast.unparse(st.test) and "==" in ast.unparse(st.test):
                    blocs[0], blocs[1] = blocs[1], blocs[0]          # Linux d'abord : `os.path` est `posixpath`
                for bloc in blocs:
                    self._lire_corps(bloc, module, paquet, table, source, classe)
            elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                s = table.get(st.name)
                if s is None or s.sorte != "fonction":
                    s = table[st.name] = Symbole("fonction", f"{prefixe}.{st.name}", module, source, None, classe.qual if classe else None)
                    self.fonctions[s.qual] = s
                self._lire_le_corps_de_la_fonction(st, s, module, source, classe)
                st.body = []                     # le reste du corps ne sert pas (mémoire)
                s.noeuds.append(st)
            elif isinstance(st, ast.ClassDef):
                s = table[st.name] = Symbole("classe", f"{prefixe}.{st.name}", module, source, st, classe.qual if classe else None)
                self.classes[s.qual] = s
                self._lire_corps(st.body, module, paquet, s.membres, source, s)
            elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                ann = st.annotation
                nom_ann = ann.id if isinstance(ann, ast.Name) else ann.attr if isinstance(ann, ast.Attribute) else ""
                if nom_ann == "TypeAlias" and st.value is not None:
                    table[st.target.id] = Symbole("alias", f"{prefixe}.{st.target.id}", module, source, st.value)
                elif st.target.id not in table:
                    table[st.target.id] = Symbole("variable", f"{prefixe}.{st.target.id}", module, source, ann)
            elif isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                nom, v = st.targets[0].id, st.value
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in ("TypeVar", "ParamSpec", "TypeVarTuple"):
                    table[nom] = Symbole("typevar", f"{prefixe}.{nom}", module, source, v)
                elif isinstance(v, (ast.Name, ast.Attribute, ast.Subscript, ast.BinOp)) and nom not in table:
                    table[nom] = Symbole("alias", f"{prefixe}.{nom}", module, source, v)
            elif isinstance(st, ast.Import) and classe is None:
                for a in st.names:
                    if a.asname:
                        s = table[a.asname] = Symbole("import", a.name, module, source)
                        s.cible = (a.name, None)
                    else:
                        tete = a.name.split(".")[0]
                        s = table[tete] = Symbole("import", tete, module, source)
                        s.cible = (tete, None)
            elif isinstance(st, ast.ImportFrom) and classe is None:
                cible = self._absolu(paquet, st.level or 0, st.module)
                for a in st.names:
                    if a.name == "*":
                        self.etoiles.setdefault(module, []).append(cible)
                        continue
                    s = table[a.asname or a.name] = Symbole("import", f"{cible}.{a.name}", module, source)
                    s.cible = (cible, a.name)

    def _lire_le_corps_de_la_fonction(self, st, s: Symbole, module: str, source: str, classe: "Symbole | None") -> None:
        """Deux choses gardées du corps avant de le jeter : (1) dans une méthode, les attributs d'instance `self.x = valeur` (membre
        `x` de la classe, sorte `valeur`, ou `variable` si `self.x: T = …`) — le premier écrit gagne, un membre déclaré dans la classe
        aussi ; (2) pour une fonction SANS annotation de retour, les trois premières valeurs de `return` (le retour inféré)."""
        retours = []
        pile = deque(st.body)
        while pile:
            e = pile.popleft()
            if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if classe is not None and isinstance(e, (ast.Assign, ast.AnnAssign)):
                cibles = e.targets if isinstance(e, ast.Assign) else [e.target]
                for t in cibles:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" \
                            and t.attr not in classe.membres:
                        sorte = "variable" if isinstance(e, ast.AnnAssign) else "valeur"
                        noeud = e.annotation if isinstance(e, ast.AnnAssign) else e.value
                        classe.membres[t.attr] = Symbole(sorte, f"{classe.qual}.{t.attr}", module, source, noeud, classe.qual)
            if st.returns is None and isinstance(e, ast.Return) and e.value is not None and len(retours) < 3:
                retours.append(e.value)
            pile.extend(ast.iter_child_nodes(e))
        if retours:
            s.membres.setdefault("<retours>", Symbole("retours", s.qual, module, source, None, s.classe)).noeuds.extend(retours)

    def lire_typeshed(self, racine: Path = TYPESHED, journal=print) -> Counter:
        n = Counter()
        for p in sorted((racine / "stdlib").rglob("*.pyi")):
            rel = p.relative_to(racine / "stdlib").as_posix()
            n["typeshed-stdlib"] += self.ajouter_module(module_du_chemin(rel), p.read_text(encoding="utf-8"), "typeshed-stdlib",
                                                       p.name == "__init__.pyi")
        for dist in sorted((racine / "stubs").iterdir()):
            for p in sorted(dist.rglob("*.pyi")):
                rel = p.relative_to(dist).as_posix()
                if rel.startswith("@"):
                    continue
                n["typeshed-tiers"] += self.ajouter_module(module_du_chemin(rel), p.read_text(encoding="utf-8"), "typeshed-tiers",
                                                          p.name == "__init__.pyi")
        journal(f"typeshed : {dict(n)} modules")
        return n

    def lire_tiers(self, bases=("tiers-1", "tiers-2", "tiers-3", "tiers-4"), journal=print) -> Counter:
        """Les fichiers des paquets tiers, relus dans les bases (`Archive.source`) ; un module déjà décrit par typeshed est sauté."""
        import takalaya as tk
        n = Counter()
        for b in bases:
            chemin = BASES / f"code-{b}.rkyv"
            a = tk.Archive.open(str(chemin))
            for f in json.loads(chemin.with_suffix(".index").joinpath("fichiers.json").read_text(encoding="utf-8")):
                rel = f["chemin"].split("/", 1)[1]
                module = module_du_chemin(rel)
                if module in self.modules:
                    n["déjà dans typeshed"] += 1
                    continue
                n["tiers-annoté"] += self.ajouter_module(module, a.source(f["calque"]) or "", "tiers-annoté", rel.endswith("__init__.py"))
        journal(f"tiers : {dict(n)}")
        return n

    # --- la résolution des noms ---

    def nom_dans(self, module: str, nom: str, profondeur: int = 0) -> Symbole | None:
        """Le symbole que `nom` désigne dans `module`, imports suivis (`os.path` : `import posixpath as path` dans `os`)."""
        if profondeur > 12:
            return None
        table = self.modules.get(module)
        if table is None:
            sous = f"{module}.{nom}"
            return self._module(sous) if sous in self.modules else None
        s = table.get(nom)
        if s is None:
            for e in self.etoiles.get(module, ()):
                s = self.nom_dans(e, nom, profondeur + 1)
                if s is not None:
                    return s
            sous = f"{module}.{nom}"
            return self._module(sous) if sous in self.modules else None
        if s.sorte == "import":
            mod, cible = s.cible
            if cible is None:
                return self._module(mod)
            if f"{mod}.{cible}" in self.modules and self.modules.get(mod, {}).get(cible, s).sorte not in ("classe", "fonction"):
                return self._module(f"{mod}.{cible}")          # `from . import path` dans `os` : le sous-module
            return self.nom_dans(mod, cible, profondeur + 1)
        if s.sorte == "alias" and isinstance(s.noeuds[0], ast.Name) and s.noeuds[0].id != nom:
            r = self.nom_dans(s.module, s.noeuds[0].id, profondeur + 1)   # `path = _path` : ce que `_path` désigne
            if r is not None and r.sorte in ("module", "classe", "fonction"):
                return r
        return s

    def _module(self, module: str) -> Symbole | None:
        if module not in self.modules:
            return None
        s = Symbole("module", module, module, self.source_du_module[module])
        return s

    def pointe(self, chemin: str) -> Symbole | None:
        """`os.path.join` → la fonction `posixpath.join` ; `re.Match.group` → la méthode ; `os.environ.get` → `get` du type de
        `os.environ` (`os._Environ`, puis ses bases)."""
        parties = chemin.split(".")
        for i in range(len(parties), 0, -1):
            m = ".".join(parties[:i])
            if m in self.modules:
                s = self._module(m)
                for nom in parties[i:]:
                    s = self.attribut(s, nom)
                    if s is None:
                        return None
                return s
        b = self.nom_dans("builtins", parties[0])
        for nom in parties[1:]:
            if b is None:
                return None
            b = self.attribut(b, nom)
        return b

    def attribut(self, s: Symbole | None, nom: str) -> Symbole | None:
        if s is None:
            return None
        if s.sorte == "module":
            return self.nom_dans(s.qual, nom)
        if s.sorte == "classe":
            return self.membre(s.qual, nom)
        for t in self.type_de_symbole(s):
            m = self.membre(t, nom)
            if m is not None:
                return m
        return None

    # --- les types ---

    def mro(self, qual: str) -> list[str]:
        vus, ordre, file = set(), [], [qual]
        while file:
            q = file.pop(0)
            if q in vus or q not in self.classes:
                continue
            vus.add(q)
            ordre.append(q)
            c = self.classes[q]
            for b in c.noeuds[0].bases:
                file.extend(self.types_de(b, c.module, c.qual))
        if "builtins.object" not in vus and "builtins.object" in self.classes:
            ordre.append("builtins.object")
        return ordre

    def membres(self, qual: str) -> dict[str, Symbole]:
        """Les membres d'une classe, hérités compris (le plus proche gagne)."""
        if qual not in self._membres_cache:
            d: dict[str, Symbole] = {}
            for q in reversed(self.mro(qual)):
                d.update(self.classes[q].membres)
            self._membres_cache[qual] = d
        return self._membres_cache[qual]

    def membre(self, qual: str, nom: str) -> Symbole | None:
        return self.membres(qual).get(nom) if qual in self.classes else None

    def types_de(self, expr, module: str, classe: str | None = None, profondeur: int = 0) -> set[str]:
        """Les classes (noms qualifiés) qu'une annotation désigne : `Match[str] | None` → {`re.Match`} ; `list[str]` →
        {`builtins.list`} ; `Self` → la classe ; `AnyStr` → {`builtins.str`, `builtins.bytes`} ; `Any` → {}."""
        if expr is None or profondeur > 12:
            return set()
        if isinstance(expr, ast.Constant):
            if isinstance(expr.value, str):
                try:
                    return self.types_de(ast.parse(expr.value, mode="eval").body, module, classe, profondeur + 1)
                except SyntaxError:
                    return set()
            return set()
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
            return self.types_de(expr.left, module, classe, profondeur + 1) | self.types_de(expr.right, module, classe, profondeur + 1)
        if isinstance(expr, ast.Subscript):
            tete = expr.value
            nom = tete.id if isinstance(tete, ast.Name) else tete.attr if isinstance(tete, ast.Attribute) else ""
            args = expr.slice.elts if isinstance(expr.slice, ast.Tuple) else [expr.slice]
            if nom in ("Optional", "Union"):
                return set().union(*(self.types_de(a, module, classe, profondeur + 1) for a in args))
            if nom in ("Annotated", "Final", "ClassVar", "Required", "NotRequired", "ReadOnly", "TypeGuard", "TypeIs"):
                return self.types_de(args[0], module, classe, profondeur + 1) if nom not in ("TypeGuard", "TypeIs") else {"builtins.bool"}
            if nom == "Literal":
                return {f"builtins.{type(a.value).__name__}" for a in args if isinstance(a, ast.Constant) and a.value is not None}
            if nom == "type":
                return {"builtins.type"}
            return self.types_de(tete, module, classe, profondeur + 1)
        if isinstance(expr, ast.Name):
            if expr.id == "Self":
                return {classe} if classe else set()
            if expr.id in SANS_TYPE:
                return set()
            s = self.nom_dans(module, expr.id) or self.nom_dans("builtins", expr.id)
            return self.types_de_symbole_comme_type(s, expr.id, profondeur)
        if isinstance(expr, ast.Attribute):
            chemin = ast.unparse(expr)
            tete = chemin.split(".")[0]
            s = self.nom_dans(module, tete)
            if s is not None and s.sorte == "module":
                s = self.pointe(s.qual + chemin[len(tete):])
            else:
                s = self.pointe(chemin)
            return self.types_de_symbole_comme_type(s, expr.attr, profondeur)
        return set()

    def types_de_symbole_comme_type(self, s: Symbole | None, nom: str, profondeur: int) -> set[str]:
        if s is None:
            return set()
        if s.sorte == "classe":
            q = s.qual
            if q.startswith("typing.") or q.startswith("typing_extensions."):
                alias = ALIAS_DE_TYPING.get(q.split(".", 1)[1], q)
                return {alias} if alias else set()
            return {q}
        if s.sorte == "alias":
            court = s.qual.rsplit(".", 1)[-1]
            if s.module in ("typing", "typing_extensions") and court in ALIAS_DE_TYPING:
                a = ALIAS_DE_TYPING[court]
                return {a} if a else set()
            if court in SANS_TYPE:
                return set()
            return self.types_de(s.noeuds[0], s.module, None, profondeur + 1)
        if s.sorte == "typevar":
            v = s.noeuds[0]
            if s.qual.endswith(".AnyStr"):
                return {"builtins.str", "builtins.bytes"}
            for kw in v.keywords:
                if kw.arg == "bound":
                    return self.types_de(kw.value, s.module, None, profondeur + 1)
            return set().union(*(self.types_de(a, s.module, None, profondeur + 1) for a in v.args[1:])) if len(v.args) > 1 else set()
        if s.sorte == "variable" and s.module in ("typing", "typing_extensions"):
            a = ALIAS_DE_TYPING.get(s.qual.rsplit(".", 1)[-1])
            return {a} if a else set()
        return set()

    def retour(self, f: Symbole) -> set[str]:
        """Les classes que rend une fonction (union des surcharges) ; une classe appelée rend une instance d'elle-même."""
        if f.sorte == "classe":
            return {f.qual}
        if f.sorte != "fonction":
            return set()
        cle_ = id(f)
        if cle_ not in self._retour_cache:
            t: set[str] = set()
            for n in f.noeuds:
                if n.returns is not None:
                    t |= self.types_de(n.returns, f.module, f.classe)
            if f.qual.rsplit(".", 1)[-1] == "__new__" and f.classe:
                t.add(f.classe)
            self._retour_cache[cle_] = frozenset(t)
        return set(self._retour_cache[cle_])

    def retour_infere(self, f: Symbole) -> set[str]:
        """Pour une fonction sans annotation de retour : le type de ses premières valeurs de `return` (`return Foo(x)` → {`m.Foo`},
        `return self.x` → le type de l'attribut). Rien si la fonction est annotée (son annotation fait foi) ou si rien n'est inféré."""
        if f.sorte != "fonction" or "<retours>" not in f.membres:
            return set()
        cle_ = ("inféré", id(f))
        if cle_ not in self._retour_cache:
            self._retour_cache[cle_] = frozenset()            # garde contre la récursion (une fonction qui se rend elle-même)
            r = f.membres["<retours>"]
            t = set().union(*(self.type_de_valeur(v, f.module, f.classe) for v in r.noeuds))
            self._retour_cache[cle_] = frozenset(t)
        return set(self._retour_cache[cle_])

    def type_de_valeur(self, e, module: str, classe: str | None, profondeur: int = 0) -> set[str]:
        """Le type d'une EXPRESSION écrite dans un module de l'index (une valeur de `return`, un `self.x = …`) : littéraux, appel d'une
        classe ou d'une fonction (son retour), `self.x`, un nom de classe."""
        if profondeur > 4 or e is None:
            return set()
        if isinstance(e, ast.Constant):
            return {f"builtins.{type(e.value).__name__}"} if e.value is not None and e.value is not ... else set()
        simples = {ast.JoinedStr: "str", ast.List: "list", ast.ListComp: "list", ast.Dict: "dict", ast.DictComp: "dict",
                   ast.Set: "set", ast.SetComp: "set", ast.Tuple: "tuple"}
        if type(e) in simples:
            return {"builtins." + simples[type(e)]}
        if isinstance(e, ast.Call):
            s = self.symbole_de_l_expression(e.func, module, classe, profondeur)
            if s is None:
                return set()
            return self.retour(s) or self.retour_infere(s)
        if isinstance(e, (ast.Name, ast.Attribute)):
            s = self.symbole_de_l_expression(e, module, classe, profondeur)
            if s is None:
                return set()
            return {s.qual} if s.sorte == "classe" else self.type_de_symbole(s, profondeur + 1)
        return set()

    def symbole_de_l_expression(self, e, module: str, classe: str | None, profondeur: int) -> Symbole | None:
        if isinstance(e, ast.Name):
            if e.id == "self" and classe:
                return self.classes.get(classe)
            return self.nom_dans(module, e.id) or self.nom_dans("builtins", e.id)
        if isinstance(e, ast.Attribute):
            if isinstance(e.value, ast.Name) and e.value.id == "self" and classe:
                return self.membre(classe, e.attr)
            base = self.symbole_de_l_expression(e.value, module, classe, profondeur + 1)
            if base is None:
                return None
            if base.sorte in ("module", "classe"):
                return self.attribut(base, e.attr)
            for t in self.type_de_symbole(base, profondeur + 1):
                m = self.membre(t, e.attr)
                if m is not None:
                    return m
        return None

    def type_de_symbole(self, s: Symbole, profondeur: int = 0) -> set[str]:
        """Le type de la VALEUR d'un symbole (une variable annotée : `os.environ: _Environ[str]` → {`os._Environ`} ; un attribut
        d'instance `self.stdout = OutputWrapper(…)` → {`….OutputWrapper`})."""
        if s.sorte == "variable":
            return self.types_de(s.noeuds[0], s.module, s.classe)
        if s.sorte == "valeur":
            if profondeur > 4:
                return set()
            cle_ = ("valeur", id(s))
            if cle_ not in self._retour_cache:
                self._retour_cache[cle_] = frozenset()
                self._retour_cache[cle_] = frozenset(self.type_de_valeur(s.noeuds[0], s.module, s.classe, profondeur + 1))
            return set(self._retour_cache[cle_])
        if s.sorte == "fonction":
            # une propriété : son retour
            if any(isinstance(d, ast.Name) and d.id in ("property", "cached_property") or
                   isinstance(d, ast.Attribute) and d.attr in ("setter", "getter")
                   for n in s.noeuds for d in n.decorator_list):
                return self.retour(s)
        return set()

    @staticmethod
    def est_type(s: Symbole) -> bool:
        """Un nœud typé : une classe (l'appel rend son instance), ou une fonction dont une signature au moins est annotée."""
        if s.sorte == "classe":
            return True
        if s.sorte != "fonction":
            return False
        for n in s.noeuds:
            if n.returns is not None or any(a.annotation is not None for a in n.args.args + n.args.kwonlyargs + n.args.posonlyargs
                                            if a.arg not in ("self", "cls")):
                return True
        return False

    # --- l'écriture dans takalaya ---

    def faits(self) -> list[tuple[str, str, str]]:
        """Les liens du calque : (de, rôle, vers) entre noms qualifiés."""
        sortie = []
        for q, c in sorted(self.classes.items()):
            for b in c.noeuds[0].bases:
                for t in sorted(self.types_de(b, c.module, c.qual)):
                    if t != q:
                        sortie.append((q, "hérite", t))
            for nom, m in sorted(c.membres.items()):
                if m.sorte in ("fonction", "variable", "classe", "valeur"):
                    sortie.append((f"{q}.{nom}", "méthode_de" if m.sorte == "fonction" else "membre_de", q))
                    if nom in SIGNES:
                        sortie.append((q, "opérateur:" + SIGNES[nom], f"{q}.{nom}"))
        for q, f in sorted(self.fonctions.items()):
            for t in sorted(self.retour(f)):
                sortie.append((q, "rend", t))
            for n in f.noeuds[:1]:
                for a in n.args.posonlyargs + n.args.args + n.args.kwonlyargs:
                    if a.annotation is not None and a.arg not in ("self", "cls"):
                        for t in sorted(self.types_de(a.annotation, f.module, f.classe)):
                            sortie.append((q, "accepte", t))
        return sortie


def ecrire_calque(index: Index, sortie: Path, journal=print) -> dict:
    """La base `types.rkyv` : le schéma `schéma:types` (types `type`, `fonction` ; rôles `rend`, `accepte`, `méthode_de`, `membre_de`,
    `hérite`, `opérateur:+`…), le calque `types`, une notion par nom qualifié, un lien compté (compte 1) par fait."""
    import takalaya as tk
    t0 = time.perf_counter()
    faits = index.faits()
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:types")
    m.create_calque(None, m.declare_type(schema, "types"), "types")
    roles = {r: m.declare_role(schema, r) for r in sorted({r for _, r, _ in faits})}
    notions: dict[str, int] = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    lot = [(notion(a), roles[r], notion(b), 1) for a, r, b in faits]
    refus = Counter(x for x in m.accumulate_batch(lot) if x is not None)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(sortie))
    bilan = {"faits": len(faits), "refusés": dict(refus), "notions": len(notions), "octets": sortie.stat().st_size,
             "par rôle": dict(Counter(r for _, r, _ in faits).most_common(12)), "écriture_s": round(time.perf_counter() - t0, 1)}
    journal(f"calque des types : {json.dumps(bilan, ensure_ascii=False)}")
    return bilan


# ═══════════════════════════════ l'inférence sur un fichier tenu à part ═══════════════════════════════

class Appel:
    """Ce que C1 sait d'un appel : la cible (nom qualifié), d'où vient sa description (`SOURCES` ou `dépôt`), si elle est typée, les
    classes que l'appel rend, et sinon pourquoi rien (`nom inconnu`, `objet de type inconnu`, `membre absent du type`, `expression`)."""

    __slots__ = ("cible", "source", "type", "valeur", "raison")

    def __init__(self, cible=None, source=None, type_=False, valeur=frozenset(), raison=None):
        self.cible, self.source, self.type, self.valeur, self.raison = cible, source, type_, valeur, raison


class Analyse:
    """L'inférence de types d'un fichier : chaque `ast.Call` reçoit un `Appel`, rangé par son étendue en octets (celle de la base).

    Exemple réel (CommitPackFT dev, `vpython/gs_version.py`) : `result = re.search(…)` → l'appel `re.search` est la fonction de
    `stdlib/re.pyi` (typeshed-stdlib, typée), il rend {`re.Match`} ; plus loin `result.group(1)` : `result` est lié par l'affectation
    d'avant, son type est `re.Match`, la méthode `group` est celle de `re.Match` (typeshed-stdlib, typée)."""

    def __init__(self, index: Index, module: str, texte: str):
        self.ix, self.module = index, module
        self.arbre = ast.parse(texte)
        octets = texte.encode("utf-8")
        self.debuts_de_ligne = [0]
        for i, b in enumerate(octets):
            if b == 10:
                self.debuts_de_ligne.append(i + 1)
        self.appels: dict[tuple[int, int], Appel] = {}
        self._locaux: dict[int, dict[str, list]] = {}
        self._pile_types: set = set()
        self._parcourir(self.arbre, [self.arbre], None)

    def etendue(self, n) -> tuple[int, int]:
        return (self.debuts_de_ligne[n.lineno - 1] + n.col_offset, self.debuts_de_ligne[n.end_lineno - 1] + n.end_col_offset)

    # --- les portées ---

    def _parcourir(self, n, pile: list, classe: str | None) -> None:
        for e in ast.iter_child_nodes(n):
            if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for d in getattr(e, "decorator_list", []) + e.args.defaults + [x for x in e.args.kw_defaults if x]:
                    self._parcourir_expr(d, pile, classe)
                self._parcourir(e, pile + [e], classe)
            elif isinstance(e, ast.ClassDef):
                for d in e.decorator_list + e.bases:
                    self._parcourir_expr(d, pile, classe)
                q = f"{classe}.{e.name}" if classe else f"{self.module}.{e.name}"
                self._parcourir(e, pile, q if len(pile) == 1 or classe else None)
            else:
                if isinstance(e, ast.Call):
                    self.appel(e, pile, classe)
                self._parcourir(e, pile, classe)

    def _parcourir_expr(self, e, pile, classe):
        for x in ast.walk(e):
            if isinstance(x, ast.Call):
                self.appel(x, pile, classe)

    def locaux(self, portee) -> dict[str, list]:
        """Les liaisons d'une portée (module ou fonction), hors portées internes : nom → [(fin, sorte, nœud)], par position."""
        k = id(portee)
        if k not in self._locaux:
            d: dict[str, list] = defaultdict(list)
            if isinstance(portee, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = portee.args
                for x in a.posonlyargs + a.args + a.kwonlyargs + [y for y in (a.vararg, a.kwarg) if y]:
                    d[x.arg].append(((0, 0), "param", x))
            pile = list(ast.iter_child_nodes(portee)) if not isinstance(portee, ast.Lambda) else []
            while pile:
                e = pile.pop()
                if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    d[e.name].append(((e.lineno, e.col_offset), "def", e))
                    if isinstance(e, ast.ClassDef):
                        pile.extend(e.decorator_list + e.bases)
                    continue
                if isinstance(e, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    continue
                fin = (e.end_lineno, e.end_col_offset) if hasattr(e, "end_lineno") else (0, 0)
                if isinstance(e, ast.Assign):
                    for t in e.targets:
                        if isinstance(t, ast.Name):
                            d[t.id].append((fin, "valeur", e.value))
                        else:
                            for x in ast.walk(t):
                                if isinstance(x, ast.Name):
                                    d[x.id].append((fin, "inconnu", None))
                elif isinstance(e, (ast.AnnAssign, ast.NamedExpr)) and isinstance(e.target, ast.Name):
                    d[e.target.id].append((fin, "annotation" if isinstance(e, ast.AnnAssign) else "valeur",
                                           e.annotation if isinstance(e, ast.AnnAssign) else e.value))
                elif isinstance(e, (ast.Import, ast.ImportFrom)):
                    for a_ in e.names:
                        nom = a_.asname or a_.name.split(".")[0]
                        d[nom].append((fin, "import", (e, a_)))
                elif isinstance(e, (ast.With, ast.AsyncWith)):
                    for i in e.items:                  # `with open(p) as f` : f est ce que rend `__enter__` de la valeur
                        t = i.optional_vars
                        if isinstance(t, ast.Name):
                            d[t.id].append(((t.end_lineno, t.end_col_offset), "avec", i.context_expr))
                        elif t is not None:
                            for x in ast.walk(t):
                                if isinstance(x, ast.Name):
                                    d[x.id].append(((x.end_lineno, x.end_col_offset), "inconnu", None))
                elif isinstance(e, (ast.For, ast.AsyncFor, ast.AugAssign, ast.ExceptHandler)):
                    cibles = [e.target] if not isinstance(e, ast.ExceptHandler) else []
                    for t in cibles:
                        for x in ast.walk(t):
                            if isinstance(x, ast.Name):
                                pos = (x.end_lineno, x.end_col_offset) if not isinstance(e, ast.AugAssign) else fin
                                d[x.id].append((pos, "inconnu", None))
                    if isinstance(e, ast.ExceptHandler) and e.name:
                        d[e.name].append(((e.lineno, e.col_offset + 1), "annotation", e.type))
                pile.extend(ast.iter_child_nodes(e))
            for v in d.values():
                v.sort(key=lambda x: x[0])
            self._locaux[k] = d
        return self._locaux[k]

    def lier(self, nom: str, pos: tuple, pile: list):
        """La liaison d'un nom lu à la position `pos` : la plus proche portée qui le lie (fonction, puis fonctions englobantes, puis
        module), la dernière liaison écrite avant `pos` (sinon la première) ; puis l'index (le module, puis `builtins`)."""
        for portee in reversed(pile):
            liaisons = self.locaux(portee).get(nom)
            if liaisons:
                avant = [x for x in liaisons if x[0] <= pos]
                return (avant[-1] if avant else liaisons[0]), portee
        s = self.ix.nom_dans(self.module, nom) or self.ix.nom_dans("builtins", nom)
        return (("symbole", s), None) if s is not None else (None, None)

    # --- les types ---

    def type_de(self, e, pile: list, classe: str | None, profondeur: int = 0) -> set[str]:
        if profondeur > 8:
            return set()
        if isinstance(e, ast.Constant):
            return {f"builtins.{type(e.value).__name__}"} if e.value is not None and e.value is not ... else set()
        if isinstance(e, ast.JoinedStr):
            return {"builtins.str"}
        if isinstance(e, (ast.List, ast.ListComp)):
            return {"builtins.list"}
        if isinstance(e, (ast.Dict, ast.DictComp)):
            return {"builtins.dict"}
        if isinstance(e, (ast.Set, ast.SetComp)):
            return {"builtins.set"}
        if isinstance(e, ast.Tuple):
            return {"builtins.tuple"}
        if isinstance(e, ast.Call):
            return set(self.appel(e, pile, classe).valeur)
        if isinstance(e, ast.IfExp):
            return self.type_de(e.body, pile, classe, profondeur + 1) | self.type_de(e.orelse, pile, classe, profondeur + 1)
        if isinstance(e, ast.BoolOp):
            return set().union(*(self.type_de(v, pile, classe, profondeur + 1) for v in e.values))
        if isinstance(e, ast.BinOp):
            nom = OPERATEURS.get(type(e.op))
            for t in self.type_de(e.left, pile, classe, profondeur + 1):
                m = self.ix.membre(t, nom) if nom else None
                if m is not None and m.sorte == "fonction":
                    r = self.ix.retour(m)
                    if r:
                        return r
            return set()
        if isinstance(e, ast.Subscript):
            for t in self.type_de(e.value, pile, classe, profondeur + 1):
                m = self.ix.membre(t, "__getitem__")
                if m is not None and m.sorte == "fonction":
                    r = self.ix.retour(m)
                    if r:
                        return r
            return set()
        if isinstance(e, ast.Name):
            return self.type_du_nom(e, pile, classe, profondeur)
        if isinstance(e, ast.Attribute):
            for t in self.type_de(e.value, pile, classe, profondeur + 1):
                m = self.membre(t, e.attr)
                if m is not None:
                    r = self.type_de_valeur_du_symbole(m)
                    if t in self.ix.classes and r & set(self.ix.mro(t)) and m.classe != t:
                        return {t}                   # `Path.parent -> Self` écrit dans `PurePath` : le type lu, pas la base
                    return r
            return set()
        if isinstance(e, ast.Await):
            return set()
        return set()

    def type_de_valeur_du_symbole(self, s: Symbole) -> set[str]:
        if s.sorte == "module":
            return {"module:" + s.qual}
        if s.sorte == "classe":
            return {s.qual}                        # l'objet classe : ses membres sont ceux de la classe
        return self.ix.type_de_symbole(s)

    def type_du_nom(self, e: ast.Name, pile, classe, profondeur) -> set[str]:
        cle_ = (id(e),)
        if cle_ in self._pile_types:
            return set()
        self._pile_types.add(cle_)
        try:
            liaison, portee = self.lier(e.id, (e.lineno, e.col_offset), pile)
            if liaison is None:
                return set()
            if liaison[0] == "symbole":
                return self.type_de_valeur_du_symbole(liaison[1])
            _, sorte, noeud = liaison
            if sorte == "param":
                if noeud.annotation is not None:
                    return self.ix.types_de(noeud.annotation, self.module, classe)
                f = portee
                a = f.args.posonlyargs + f.args.args if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) else []
                statique = any(isinstance(d, ast.Name) and d.id in ("staticmethod",) for d in getattr(f, "decorator_list", []))
                if classe and a and a[0] is noeud and not statique:
                    return {classe}                # self, et cls (la classe : mêmes membres)
                return set()
            if sorte == "valeur":
                sous_pile = pile[:pile.index(portee) + 1] if portee in pile else pile
                return self.type_de(noeud, sous_pile, classe, profondeur + 1)
            if sorte == "avec":
                sous_pile = pile[:pile.index(portee) + 1] if portee in pile else pile
                sortie = set()
                for t in self.type_de(noeud, sous_pile, classe, profondeur + 1):
                    m = self.membre(t, "__enter__")
                    r = (self.ix.retour(m) or self.ix.retour_infere(m)) if m is not None else set()
                    mro = set(self.ix.mro(t)) if t in self.ix.classes else {t}
                    sortie |= {t} if (r & mro or not r) and m is not None else r     # `Self` d'une base : le type lui-même
                return sortie
            if sorte == "annotation":
                return self.ix.types_de(noeud, self.module, classe) if noeud is not None else set()
            if sorte == "def":
                if isinstance(noeud, ast.ClassDef):
                    q = f"{self.module}.{noeud.name}"
                    return {q} if q in self.ix.classes else set()
                return set()
            if sorte == "import":
                imp, a_ = noeud
                if isinstance(imp, ast.Import):
                    s = self.ix._module(a_.name if a_.asname else a_.name.split(".")[0])
                else:
                    paquet = self.module.rpartition(".")[0]
                    s = self.ix.nom_dans(self.ix._absolu(paquet, imp.level or 0, imp.module), a_.name)
                return self.type_de_valeur_du_symbole(s) if s is not None else set()
            return set()
        finally:
            self._pile_types.discard(cle_)

    def membre(self, t: str, nom: str) -> Symbole | None:
        if t.startswith("module:"):
            return self.ix.nom_dans(t[7:], nom)
        return self.ix.membre(t, nom)

    # --- les appels ---

    def appel(self, c: ast.Call, pile: list, classe: str | None) -> Appel:
        cle_ = self.etendue(c)
        if cle_ in self.appels:
            return self.appels[cle_]
        self.appels[cle_] = Appel(raison="cycle")
        f, cible, recepteur = c.func, None, None
        if isinstance(f, ast.Name):
            liaison, portee = self.lier(f.id, (f.lineno, f.col_offset), pile)
            if liaison is None:
                r = Appel(raison="nom inconnu")
            elif liaison[0] == "symbole":
                cible = liaison[1]
                r = None
            elif liaison[1] == "def":
                n = liaison[2]
                q = f"{self.module}.{n.name}"
                cible = self.ix.classes.get(q) or self.ix.fonctions.get(q)
                r = None if cible is not None else Appel(cible=q, source="dépôt", type_=isinstance(n, ast.ClassDef) or (
                    n.returns is not None), valeur=frozenset(), raison=None)
                if r is not None and getattr(n, "returns", None) is not None:
                    r.valeur = frozenset(self.ix.types_de(n.returns, self.module, classe))
            elif liaison[1] == "import":
                t = self.type_du_nom(f, pile, classe, 0)
                imp, a_ = liaison[2]
                paquet = self.module.rpartition(".")[0]
                if isinstance(imp, ast.ImportFrom):
                    cible = self.ix.nom_dans(self.ix._absolu(paquet, imp.level or 0, imp.module), a_.name)
                r = None if cible is not None else Appel(raison="nom importé inconnu")
            else:
                r = Appel(raison="variable appelée")
        elif isinstance(f, ast.Attribute):
            types = self.type_de(f.value, pile, classe)
            for t in sorted(types, key=lambda x: (x != "builtins.str", x)):   # `AnyStr` : str avant bytes
                cible = self.membre(t, f.attr)
                if cible is not None:
                    recepteur = t
                    break
            r = None if cible is not None else Appel(raison="membre absent du type" if types else "objet de type inconnu")
        else:
            r = Appel(raison="expression")
        if r is None:
            source = self.ix.source_du_module.get(cible.module, "dépôt")
            valeur, annote = self.ix.retour(cible), Index.est_type(cible)
            if not annote and not valeur:
                valeur = self.ix.retour_infere(cible)
                if valeur:
                    source += ", retour inféré"           # pas d'annotation : le type vient des `return` de la fonction
            if recepteur in self.ix.classes and set(valeur) & set(self.ix.mro(recepteur)) and cible.classe != recepteur:
                valeur = {recepteur}                   # `-> Self` écrit dans une base : le type du récepteur
            r = Appel(cible=cible.qual, source=source, type_=annote or bool(valeur), valeur=frozenset(valeur))
        self.appels[cle_] = r
        return r


def module_du_fichier(base: str, chemin: str) -> str:
    """Le nom de module d'un fichier tenu à part : CommitPackFT `dépôt/pkg/mod.py` → `pkg.mod` ; Cortex `poc/connaissance/x.py` →
    `connaissance.x`."""
    return module_du_chemin(chemin.split("/", 1)[1] if "/" in chemin else chemin)


def analyser_projet(index: Index, archive, fichiers_du_projet: list[dict], base: str, voulus: set[int]) -> dict[int, Analyse]:
    """Les fichiers `voulus` (calques) d'un projet, analysés dans un index de projet où tous les fichiers du projet sont des modules
    (source `dépôt`)."""
    ix = index.projet()
    textes = {}
    for f in fichiers_du_projet:
        t = archive.source(f["calque"]) or ""
        textes[f["calque"]] = t
        m = module_du_fichier(base, f["chemin"])
        ix.ajouter_module(m, t, "dépôt", f["chemin"].endswith("__init__.py"))
    sortie = {}
    for f in fichiers_du_projet:
        if f["calque"] in voulus:
            try:
                sortie[f["calque"]] = Analyse(ix, module_du_fichier(base, f["chemin"]), textes[f["calque"]])
            except (SyntaxError, ValueError, RecursionError) as x:      # Python 2 (refusé par ast), fichier trop profond
                ECHECS[type(x).__name__] += 1

    return sortie


# ═══════════════════════════════ les mesures ═══════════════════════════════

ECHECS: Counter = Counter()
ENSEMBLES_C1 = {"cpft-dev": ("commitpackft", "dev"), "cpft-test": ("commitpackft", "test"), "cortex": ("cortex", None)}


def fichiers_tenus_a_part(nom: str) -> tuple[str, list[dict], dict[str, list[dict]]]:
    """(base, fichiers de l'ensemble, fichiers de chaque projet concerné). CommitPackFT : les fichiers de dev ou de test dont le texte
    n'est pas celui d'un fichier compté (comme C0) ; Cortex : les 290 fichiers de `poc/`."""
    from connaissance.successions import empreintes_de_train, h64
    import takalaya as tk
    base, cote = ENSEMBLES_C1[nom]
    chemin = BASES / f"code-{base}.rkyv"
    tous = json.loads(chemin.with_suffix(".index").joinpath("fichiers.json").read_text(encoding="utf-8"))
    if cote is None:
        voulus = tous
    else:
        a = tk.Archive.open(str(chemin))
        train = empreintes_de_train()
        voulus = [f for f in tous if f.get("côté") == cote and h64(a.source(f["calque"]) or "") not in train]
    projets = defaultdict(list)
    noms = {f["projet"] for f in voulus}
    for f in tous:
        if f["projet"] in noms:
            projets[f["projet"]].append(f)
    return base, voulus, projets


def analyser_ensemble(index: Index, nom: str, journal=print) -> tuple[str, dict[int, Analyse]]:
    import takalaya as tk
    base, voulus, projets = fichiers_tenus_a_part(nom)
    a = tk.Archive.open(str(BASES / f"code-{base}.rkyv"))
    par_projet = defaultdict(set)
    for f in voulus:
        par_projet[f["projet"]].add(f["calque"])
    analyses: dict[int, Analyse] = {}
    t0 = time.perf_counter()
    for p, calques in sorted(par_projet.items()):
        analyses.update(analyser_projet(index, a, projets[p], base, calques))
    journal(f"{nom} : {len(analyses)} / {len(voulus)} fichiers analysés en {time.perf_counter() - t0:.0f} s")
    return base, analyses


def compter_appels(analyses: dict[int, Analyse]) -> dict:
    """La part des appels rattachés à une cible typée, par source ; le détail des autres."""
    n = 0
    types, non_types, raisons = Counter(), Counter(), Counter()
    for an in analyses.values():
        for ap in an.appels.values():
            n += 1
            if ap.cible is None:
                raisons[ap.raison] += 1
            elif ap.type:
                types[ap.source] += 1
            else:
                non_types[ap.source] += 1
    pc = lambda x: round(100 * x / n, 1) if n else 0.0
    return {"appels": n, "typés (%)": pc(sum(types.values())),
            "typés, par source (%)": {k: pc(v) for k, v in types.most_common()},
            "résolus non typés, par source (%)": {k: pc(v) for k, v in non_types.most_common()},
            "non résolus, par raison (%)": {k: pc(v) for k, v in raisons.most_common()},
            "comptes": {"typés": dict(types), "résolus non typés": dict(non_types), "non résolus": dict(raisons)}}


def membres_permis(index: Index, types_: set[str]) -> set[str]:
    """Les noms qu'on peut écrire après `.` sur une valeur de ces types : les membres des classes (hérités compris) ; un module :
    ses noms."""
    noms: set[str] = set()
    for t in types_:
        if t.startswith("module:"):
            noms |= set(index.modules.get(t[7:], {}))
        elif t in index.classes:
            noms |= {m for m in index.membres(t) if not (m.startswith("__") and m.endswith("__"))}
    return noms


def combiner(index: Index, ensembles: dict[str, tuple[str, dict[int, Analyse]]], journal=print) -> dict:
    """C0 + C1 sur les sortes (a) et (b.) : pour chaque événement tenu à part dont le producteur est un appel, le type de sa valeur
    (C1) et la liste offerte : (1) les attestés seuls (C0, repli jusqu'à l'ordre 0) ; (2) les permis par le type seuls, sans ordre
    (k / N) ; (2') les permis par le type rangés par leur fréquence dans le corpus (compte d'ordre 0) ; (3) les attestés au contexte
    (ordre 2 ou 1), puis les permis absents (par fréquence), puis les attestés d'ordre 0 ; (4) les attestés au contexte que le type
    permet, puis les permis (par fréquence), puis le reste."""
    import pickle
    from connaissance.arbres import ArbreDeBase
    from connaissance.successions import KS, SORTIE as S_SORTIE, Successions
    lecteur = Successions()
    sortie = {}
    frequence = {s: Counter({e: n for e, n in lecteur.attestes(s, 0, "*")}) for s in ("a", "b.")}
    arbres = {}
    for nom, (base, analyses) in ensembles.items():
        if base not in arbres:
            arbres[base] = ArbreDeBase(base)
        A = arbres[base]
        with open(S_SORTIE / f"evenements-{base}.pkl", "rb") as f:
            evs = pickle.load(f)["cortex" if base == "cortex" else "cpft-" + ENSEMBLES_C1[nom][1]]
        par_sorte = {}
        for sorte in ("a", "b."):
            prefixe = "." if sorte == "b." else ""
            compte = Counter()
            n = connu = 0
            tailles = []
            for e in evs:
                if e[0] != sorte or e[5] not in analyses:
                    continue
                n += 1
                an = analyses[e[5]]
                p = e[7]
                ap = an.appels.get((int(A.debut[p]), int(A.fin[p]))) if p else None
                permis = membres_permis(index, set(ap.valeur)) if ap is not None else set()
                reel = e[4][len(prefixe):]
                tout = lecteur.successeurs(sorte, e[1:4], None)
                attestes = [x for x, _, _ in tout]
                rang_c0 = next((i for i, x in enumerate(attestes) if x == e[4]), None)
                listes = {"C0 attestés": rang_c0}
                if permis:
                    connu += 1
                    tailles.append(len(permis))
                    # les attestés AU contexte (ordre 2 ou 1) d'abord ; l'ordre 0 (tout le corpus, des milliers de noms) passe après le type
                    precis = [x[len(prefixe):] for x, _, o in tout if o >= 1]
                    general = [x[len(prefixe):] for x, _, o in tout if o == 0]
                    par_frequence = sorted(permis, key=lambda m: (-frequence[sorte].get(prefixe + m, 0), m))
                    l3 = _sans_doublon(precis + par_frequence + general)
                    l4 = _sans_doublon([x for x in precis if x in permis] + par_frequence + precis + general)
                    listes["C0 puis C1"] = next((i for i, x in enumerate(l3) if x == reel), None)
                    listes["C0 ∩ C1, puis C1, puis C0"] = next((i for i, x in enumerate(l4) if x == reel), None)
                    listes["C1 par fréquence"] = next((i for i, x in enumerate(par_frequence) if x == reel), None)
                    for k in KS:
                        compte[("C1 seul (k / N)", k)] += min(k, len(permis)) / len(permis) if reel in permis else 0.0
                    compte["réel permis par le type"] += reel in permis
                    for etiquette, r in listes.items():
                        for k in KS:
                            compte[(etiquette, "connu", k)] += r is not None and r < k
                else:
                    listes["C0 puis C1"] = rang_c0
                    listes["C0 ∩ C1, puis C1, puis C0"] = rang_c0
                for etiquette, r in listes.items():
                    for k in KS:
                        compte[(etiquette, k)] += r is not None and r < k
            if not n:
                continue
            d = {"n": n, "type du producteur connu (%)": round(100 * connu / n, 1),
                 "réel permis par le type (% des types connus)": round(100 * compte["réel permis par le type"] / connu, 1) if connu else None,
                 "taille moyenne de la liste du type": round(sum(tailles) / len(tailles), 1) if tailles else None,
                 "taille médiane de la liste du type": sorted(tailles)[len(tailles) // 2] if tailles else None}
            for etiquette in ("C0 attestés", "C0 puis C1", "C0 ∩ C1, puis C1, puis C0"):
                d[etiquette + " (tous)"] = {f"top{k}": round(100 * compte[(etiquette, k)] / n, 1) for k in KS}
            if connu:
                for etiquette in ("C0 attestés", "C1 par fréquence", "C0 puis C1", "C0 ∩ C1, puis C1, puis C0"):
                    d[etiquette + " (type connu)"] = {f"top{k}": round(100 * compte[(etiquette, "connu", k)] / connu, 1) for k in KS}
                d["C1 seul, sans ordre (k / N) (type connu)"] = {f"top{k}": round(100 * compte[("C1 seul (k / N)", k)] / connu, 1)
                                                                 for k in KS}
            par_sorte[sorte] = d
        sortie[nom] = par_sorte
        journal(f"C0 + C1, {nom} : {json.dumps(par_sorte, ensure_ascii=False)}")
    return sortie


def _sans_doublon(liste: list) -> list:
    vus, sortie = set(), []
    for x in liste:
        if x not in vus:
            vus.add(x)
            sortie.append(x)
    return sortie


def construire_index(journal=print) -> Index:
    t0 = time.perf_counter()
    index = Index()
    index.lire_typeshed(journal=journal)
    index.lire_tiers(journal=journal)
    journal(f"index : {len(index.modules)} modules, {len(index.classes)} classes, {len(index.fonctions)} fonctions, "
            f"{time.perf_counter() - t0:.0f} s")
    return index


def main() -> None:
    import argparse
    import warnings
    warnings.filterwarnings("ignore", category=SyntaxWarning)      # les `\d` des vieux fichiers lus par ast
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ensembles", nargs="*", default=list(ENSEMBLES_C1))
    p.add_argument("--sans-calque", action="store_true")
    args = p.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    journal_f = open(SORTIE / "journal.txt", "a", encoding="utf-8")

    def journal(s: str) -> None:
        ligne = f"{time.strftime('%H:%M:%S')} {s}"
        print(ligne, flush=True)
        journal_f.write(ligne + "\n")
        journal_f.flush()

    bilan = {}
    index = construire_index(journal)
    bilan["index"] = {"modules": len(index.modules), "classes": len(index.classes), "fonctions": len(index.fonctions),
                      "modules par source": dict(Counter(index.source_du_module.values()))}
    if not args.sans_calque:
        bilan["calque"] = ecrire_calque(index, SORTIE / "types.rkyv", journal)
    ensembles = {}
    bilan["appels"] = {}
    for nom in args.ensembles:
        ensembles[nom] = analyser_ensemble(index, nom, journal)
        bilan["appels"][nom] = compter_appels(ensembles[nom][1])
        bilan["appels"][nom]["fichiers refusés par ast"] = dict(ECHECS)
        ECHECS.clear()
        journal(f"appels {nom} : {json.dumps(bilan['appels'][nom], ensure_ascii=False)}")
    bilan["c0_c1"] = combiner(index, ensembles, journal)
    import resource
    bilan["mémoire_pic_mo"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    journal(f"mémoire au pic : {bilan['mémoire_pic_mo']} Mo")
    (SORTIE / "bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
