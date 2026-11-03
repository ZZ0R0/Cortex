"""Les listes des tuteurs du code, pour C2 (la couverture) et C3 (le solveur) : à chaque choix, une liste fermée d'options ordonnée.

À quoi ça sert : écrire un corps de fonction = une suite de choix. Ce module rend, pour chaque sorte de choix, la liste que takalaya et les
comptes offrent, avec un score (plus haut = plus probable) ; C2 cherche le rang du choix de la solution de référence dans la liste, C3
énumère les corps dans l'ordre des scores.

Les sortes de choix, sur un cas réel (MBPP test 11, `def remove_Occ(s, ch):`, première instruction `for i in range(len(s)):`) :
- **instruction** (C0, `connaissance.successions`) : la forme courte de l'instruction suivante d'un bloc, sachant les deux d'avant et la
  place ; au début du corps de la fonction (contexte `⟨début⟩|⟨début⟩|fonction.corps`) la liste commence par
  `affectation{cible:nom,valeur:appel}`, `si{condition:opération_unaire}`…, et `boucle_pour{cible:nom,source:appel}` y est ; `⟨fin⟩` ferme
  le bloc ;
- **gabarit** (comptes de `gabarits.py`) : l'expression entière à une place, feuilles vides ; à la place `For.iter` dont la forme courte dit
  « appel », `Call(func=Name,args=Call(func=Name,args=Name))` (`⟨nom⟩(⟨nom⟩(⟨nom⟩))`) ; quand le gabarit entier n'est pas dans la liste,
  l'**étage** `Call(func=?,args=?)` puis un gabarit par trou ;
- **nom lu** : les noms visibles à cet endroit — paramètres et variables déjà liées (les plus récentes d'abord), natifs (`range`, `len`,
  rangés par leur compte à cette place dans le corpus), noms globaux (imports, fonctions de la solution) ; la part de chaque groupe à
  une place est comptée dans le corpus (à `Call.func`, les natifs dominent ; à `Call.args`, les locaux) ;
- **nom écrit** : une variable neuve ou une variable déjà liée (toujours dans la liste : un nom neuf est libre) ;
- **attribut** (C0 (a), (b.) et C1, `connaissance.typage` via la base `types.rkyv`) : après `m = re.match(…)`, `m.⟨?⟩` → la liste de C0
  pour le producteur `re.match` (`.group` d'abord) ; sur une valeur de type connu (un paramètre `s` dont les tests donnent des `str`), les
  membres de `builtins.str` rangés par leur fréquence dans le corpus ; sur un module importé (`math.⟨?⟩`), ses attributs comptés ;
- **littéral** : ceux de la spécification de la sorte demandée (les tests, l'énoncé), puis les plus fréquents du corpus (`0`, `1`, `''`) ;
- **mot-clé** : les noms d'arguments nommés comptés pour cet appelé (`sorted` → `key`, `reverse`) ;
- **opérateur augmenté** (`+=`, `-=`…), **module importé** (`re`, `from:collections`).
"""

from __future__ import annotations

import ast
import builtins
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.gabarits import NATIFS, OPERATEURS, feuille, type_schema  # noqa: E402
from tuteurs import Option  # noqa: E402

TYPES_RKYV = RACINE_POC / "data" / "connaissance" / "types" / "types.rkyv"
SUCCESSIONS_RKYV = RACINE_POC / "data" / "connaissance" / "successions" / "successions.rkyv"
DEBUT, FIN = "⟨début⟩", "⟨fin⟩"
NATIFS_INTERDITS = frozenset({"open", "exec", "eval", "compile", "__import__", "input", "exit", "quit", "breakpoint", "help", "globals",
                              "locals", "vars", "delattr", "setattr", "memoryview", "copyright", "credits", "license", "print"})
REPLI = 0.05            # part laissée à l'ordre suivant du repli de C0 (2 → 1 → 0)


# ═══════════════════════════════ C1 : la base des types ═══════════════════════════════

class LecteurTypes:
    """La lecture de `types.rkyv` (C1) : membres d'une classe (hérités compris, par `hérite`), types rendus par une fonction.

    Exemple : `membres("builtins.str")` → {"split", "strip", "lower", …} ; `rend("builtins.len")` → {"builtins.int"} ;
    `rend("builtins.str.split")` → {"builtins.list"} ; `rend("re.match")` → {"re.Match"}."""

    def __init__(self, chemin: Path = TYPES_RKYV):
        import takalaya as tk
        self.a = a = tk.Archive.open(str(chemin))
        racines = {a.name(x): x for x in a.root_calques()}
        schema = racines["schéma:types"]
        nature = a.vocabulary_id("rôle")
        self.r = {n: a.resolve_name_as("vocabulaire", n, schema, nature) for n in ("rend", "méthode_de", "membre_de", "hérite")}
        self.st = a.families()["stats"]
        self._membres: dict[str, dict[str, str]] = {}
        self._rend: dict[str, frozenset] = {}

    def _id(self, q: str):
        return self.a.id(q)

    def bases(self, cls: str) -> list[str]:
        x = self._id(cls)
        return [self.a.name(y) for y, _ in self.a.links_in_family(x, self.st, self.r["hérite"])] if x is not None else []

    def membres(self, cls: str) -> dict[str, str]:
        """{nom court: nom qualifié} des membres publics (sans `__x__`), la classe la plus proche d'abord (ordre de résolution simple)."""
        if cls in self._membres:
            return self._membres[cls]
        sortie: dict[str, str] = {}
        vus, file = set(), [cls]
        while file and len(vus) < 30:
            c = file.pop(0)
            if c in vus:
                continue
            vus.add(c)
            x = self._id(c)
            if x is None:
                continue
            for role in ("méthode_de", "membre_de"):
                for y in self.a.sources_in_family(x, self.st, self.r[role]):
                    q = self.a.name(y)
                    court = q.rsplit(".", 1)[-1]
                    if not (court.startswith("__") and court.endswith("__")) and court not in sortie:
                        sortie[court] = q
            file += self.bases(c)
        self._membres[cls] = sortie
        return sortie

    def rend(self, qual: str) -> frozenset:
        if qual not in self._rend:
            x = self._id(qual)
            self._rend[qual] = frozenset(self.a.name(y) for y, _ in self.a.links_in_family(x, self.st, self.r["rend"])) \
                if x is not None else frozenset()
        return self._rend[qual]

    def est_classe(self, qual: str) -> bool:
        return bool(self.membres(qual))


# ═══════════════════════════════ la portée : ce qui est visible ═══════════════════════════════

@dataclass(frozen=True)
class Variable:
    """Un nom visible : sa sorte (`paramètre`, `local`, `global`), les types connus de sa valeur (`builtins.str`, `module:re`), le type
    de ses éléments (une liste d'entiers : `builtins.int`), et le producteur écrit (`re.match` pour `m = re.match(…)`) pour C0 (b.)."""
    nom: str
    sorte: str
    types: frozenset = frozenset()
    elements: frozenset = frozenset()
    producteur: str | None = None


@dataclass(frozen=True)
class Portee:
    """Les noms visibles, dans l'ordre où ils ont été liés (une re-liaison déplace le nom à la fin)."""
    variables: tuple = ()

    def lier(self, v: Variable) -> "Portee":
        return Portee(tuple(x for x in self.variables if x.nom != v.nom) + (v,))

    def chercher(self, nom: str) -> Variable | None:
        for v in reversed(self.variables):
            if v.nom == nom:
                return v
        return None

    def locaux(self) -> list[Variable]:
        return [v for v in reversed(self.variables) if v.sorte != "global"]

    def globaux(self) -> list[Variable]:
        return [v for v in reversed(self.variables) if v.sorte == "global"]


def type_python(nom: str) -> str:
    """`str` → `builtins.str` ; `NoneType` → `builtins.NoneType`."""
    return f"builtins.{nom}"


# ═══════════════════════════════ les tuteurs ═══════════════════════════════

class Tuteurs:
    """Les listes offertes à chaque choix (voir le docstring du module). Toutes rendent `list[Option]`, triée par score décroissant."""

    def __init__(self, comptes=None, successions=None, types: LecteurTypes | None = None):
        from code_sachable import gabarits
        from connaissance.successions import Successions
        self.G = comptes or gabarits.charger()
        self.S = successions or Successions(SUCCESSIONS_RKYV)
        self.T = types or LecteurTypes()
        self._cache: dict = {}
        from code_python.schema import TABLE_AST
        self.classes_du_type: dict[str, set[str]] = {}
        for cls, (nom, _, _) in TABLE_AST.items():
            self.classes_du_type.setdefault(nom, set()).add(cls)
        self.total_attributs = sum(self.G.attributs.values()) or 1
        self.natifs_globaux = {}
        for site, c in self.G.natifs.items():
            for n, k in c.items():
                self.natifs_globaux[n] = self.natifs_globaux.get(n, 0) + k
        self.mots: frozenset = frozenset()          # les mots de la demande (énoncé + nom de la fonction), voir `pour_tache`
        self.avec_mots = False
        self.domaine = None                          # les comptes d'un jeu d'entraînement du domaine (MBPP train), voir `ComptesDomaine`
        self.part_domaine = 0.5

    def pour_tache(self, tache: dict) -> "Tuteurs":
        """Fixe les mots de la demande : l'énoncé et le nom de la fonction d'entrée, coupés aux lettres (`max_of_nth` → max, nth)."""
        self.mots = mots_de_la_demande(tache.get("enonce", "") + " " + (tache.get("entree") or "").replace("_", " "))
        return self

    def _par_les_mots(self, options: list[Option]) -> list[Option]:
        """Un nom qui ressemble à un mot de la demande (même début d'au moins 3 lettres : « maximum » → `max`, « reverse » →
        `reversed`, « heap » → `heapq`) passe devant (score + 0,3, source `demande`)."""
        if not self.avec_mots or not self.mots:
            return options
        sortie = [Option(o.valeur, o.score + 0.3, "demande") if isinstance(o.valeur, str) and ressemble(o.valeur, self.mots) else o
                  for o in options]
        sortie.sort(key=lambda o: -o.score)
        return sortie

    # --- C0 : l'instruction suivante ---

    def instructions(self, f2: str, f1: str, place: str) -> list[Option]:
        """La forme courte suivante d'un bloc (ou `⟨fin⟩`) : liste de C0 avec repli 2 → 1 → 0 ; score = part du compte au contexte le
        plus précis vu, puis `REPLI` fois la part à l'ordre suivant pour ce qui n'y était pas."""
        cle = ("i", f2, f1, place, self.domaine is not None)
        if cle in self._cache:
            return self._cache[cle]
        sortie, vus, masse = [], set(), 1.0
        for ordre, texte in ((2, f"{f2}|{f1}|{place}"), (1, f"{f1}|{place}"), (0, place)):
            liste = self.S.attestes("c", ordre, texte)
            if not liste:
                continue
            total = sum(n for _, n in liste)
            for e, n in liste:
                if e not in vus:
                    vus.add(e)
                    sortie.append(Option(e, masse * n / total, f"comptes:c{ordre}"))
            masse *= REPLI
        sortie.sort(key=lambda o: -o.score)
        if self.domaine is not None:
            sortie = self._melanger(sortie, self.domaine.instructions(f2, f1, place))
        self._cache[cle] = sortie
        return sortie

    # --- les listes publiques : comptes du corpus, mêlés aux comptes du domaine s'il y en a, puis les mots de la demande ---

    def _melanger(self, a: list[Option], b: list[Option] | None) -> list[Option]:
        """score = (1 − λ) · score du corpus + λ · score du domaine (λ = `part_domaine`) ; une option absente d'une liste y vaut 0."""
        if b is None:
            return a
        lam = self.part_domaine
        score: dict = {}
        source: dict = {}
        for o in a:
            score[o.valeur] = (1 - lam) * o.score
            source[o.valeur] = o.source
        for o in b:
            score[o.valeur] = score.get(o.valeur, 0.0) + lam * o.score
            source.setdefault(o.valeur, "domaine:" + o.source)
        sortie = [Option(v, s, source[v]) for v, s in score.items()]
        sortie.sort(key=lambda o: (-o.score, str(o.valeur)))
        return sortie

    def _deux(self, nom: str, *args, mots: bool = False) -> list[Option]:
        f = getattr(self, "_" + nom)
        a = f(self.G, *args)
        b = f(self.domaine.G, *args) if self.domaine is not None else None
        sortie = self._melanger(a, b)
        return self._par_les_mots(sortie) if mots else sortie

    def formes(self, site: str, racines: frozenset | None = None) -> list[Option]:
        cle = ("F", site, racines, self.domaine is not None)
        if cle not in self._cache:
            self._cache[cle] = self._deux("formes", site, racines)
        return self._cache[cle]

    def noms(self, site: str, portee: Portee) -> list[Option]:
        return self._deux("noms", site, portee, mots=True)

    def attributs(self, recepteur, portee: Portee, types_recepteur: frozenset) -> list[Option]:
        return self._deux("attributs", recepteur, portee, types_recepteur, mots=True)

    def litteraux(self, sorte: str, specification: list) -> list[Option]:
        return self._deux("litteraux", sorte, specification)

    def mots_cles(self, appele: str) -> list[Option]:
        return self._deux("mots_cles", appele)

    def augmentees(self) -> list[Option]:
        return self._deux("augmentees")

    def modules(self) -> list[Option]:
        cle = ("M", self.domaine is not None, self.mots if self.avec_mots else None)
        if cle not in self._cache:
            self._cache[cle] = self._deux("modules", mots=True)
        return self._cache[cle]

    def noms_importables(self, module: str) -> list[Option]:
        return self._deux("noms_importables", module, mots=True)

    def _natifs_globaux(self, G) -> dict:
        if G is self.G:
            return self.natifs_globaux
        sortie: dict = {}
        for c in G.natifs.values():
            for n, k in c.items():
                sortie[n] = sortie.get(n, 0) + k
        return sortie

    # --- les gabarits ---

    # C4c, pas 3 : le repli des gabarits sur toutes les places. Un gabarit fréquent ailleurs est rare à une place imbriquée :
    # `''.join(map(str, nums))` (MBPP 116) est au rang 1 115 à `Call.args` (dans `int(…)`) ; `a + b <= c` (MBPP 334) au rang 1 482 à
    # `BoolOp.values`. Avec `repli_places` = λ > 0, le score d'un gabarit (entier ou étage) devient
    # (1 − λ) · part à la place + λ · part sur toutes les places (mêmes racines permises). λ = 0 : les listes de C2, inchangées.
    repli_places: float = 0.0
    # C4c, pas 3 : la part des gabarits entiers dans la liste (le reste va aux étages). 0,9 en C2 : l'étage d'un gabarit jamais vu entier
    # (MBPP 58, `(x ^ y) < 0` : étage `Compare[<](left=?,comparators=?)`) arrive juste après les 20 premiers (rang 24).
    part_entiers: float = 0.9

    def _partout(self, G, nom: str) -> dict:
        cle = ("partout", id(G), nom)
        if cle not in self._cache:
            from collections import Counter
            c: Counter = Counter()
            for table in (G.entiers if nom == "gabarit" else G.etages).values():
                c.update(table)
            self._cache[cle] = dict(c)
        return self._cache[cle]

    def _formes(self, G, site: str, racines: frozenset | None = None, part_entiers: float | None = None) -> list[Option]:
        """Les gabarits entiers (source `comptes:gabarit`) et les étages (`comptes:étage`) vus à une place ; `racines` : les classes
        ast permises pour la racine (la forme courte de C0 la fixe pour les enfants directs d'une instruction)."""
        if part_entiers is None:
            part_entiers = self.part_entiers
        cle = ("f", id(G), site, racines, self.repli_places, part_entiers)
        if cle in self._cache:
            return self._cache[cle]
        if self.repli_places > 0:
            return self._formes_avec_repli(G, site, racines, part_entiers, cle)

        def racine(g: str) -> str:
            for i, ch in enumerate(g):
                if ch in "*-[(:":
                    return g[:i]
            return g

        sortie = []
        for nom, table, part in (("gabarit", G.entiers.get(site, {}), part_entiers),
                                 ("étage", G.etages.get(site, {}), 1 - part_entiers)):
            items = [(g, n) for g, n in table.items() if racines is None or racine(g) in racines]
            total = sum(n for _, n in items) or 1
            sortie += [Option(g, part * n / total, f"comptes:{nom}") for g, n in items]
        sortie.sort(key=lambda o: (-o.score, o.valeur))
        self._cache[cle] = sortie
        return sortie

    def _formes_avec_repli(self, G, site: str, racines, part_entiers: float, cle) -> list[Option]:
        def racine(g: str) -> str:
            for i, ch in enumerate(g):
                if ch in "*-[(:":
                    return g[:i]
            return g

        lam = self.repli_places
        sortie = []
        for nom, table, part in (("gabarit", G.entiers.get(site, {}), part_entiers),
                                 ("étage", G.etages.get(site, {}), 1 - part_entiers)):
            ici = {g: n for g, n in table.items() if racines is None or racine(g) in racines}
            # seulement les racines déjà vues à cette place (un `keyword(…)` vu à `Call.keywords` n'est pas offert à `Call.args`)
            vues = {racine(g) for g in G.etages.get(site, {})}
            partout = {g: n for g, n in self._partout(G, nom).items()
                       if racine(g) in vues and (racines is None or racine(g) in racines) and n >= 2}
            ti, tp = sum(ici.values()) or 1, sum(partout.values()) or 1
            for g in set(ici) | set(partout):
                sortie.append(Option(g, part * ((1 - lam) * ici.get(g, 0) / ti + lam * partout.get(g, 0) / tp), f"comptes:{nom}"))
        sortie.sort(key=lambda o: (-o.score, o.valeur))
        self._cache[cle] = sortie
        return sortie

    def racines_du_type(self, type_schema_: str) -> frozenset:
        return frozenset(self.classes_du_type.get(type_schema_, ()))

    # --- les feuilles ---

    def _noms(self, G, site: str, portee: Portee) -> list[Option]:
        """Les noms lisibles : locaux (le plus récent d'abord), natifs (comptés à cette place), globaux (imports, fonctions)."""
        classes = G.classe_des_noms.get(site, {})
        tot = sum(classes.values()) + 3
        p = {k: (classes.get(k, 0) + 1) / tot for k in ("local", "natif", "global")}
        sortie = []
        locaux = portee.locaux()
        if locaux:
            poids = [2.0 if i == 0 else 1.0 for i in range(len(locaux))]
            s = sum(poids)
            sortie += [Option(v.nom, p["local"] * w / s, "état") for v, w in zip(locaux, poids)]
        glob = portee.globaux()
        sortie += [Option(v.nom, p["global"] / len(glob), "état") for v in glob]
        caches = {v.nom for v in portee.variables}
        nat = G.natifs.get(site, {})
        total = sum(nat.values()) + 1
        vus = set()
        for n, k in sorted(nat.items(), key=lambda x: (-x[1], x[0])):
            if n in caches or n in NATIFS_INTERDITS:
                continue
            vus.add(n)
            sortie.append(Option(n, p["natif"] * k / total, "comptes:natif"))
        tg = sum(self._natifs_globaux(G).values()) or 1
        for n, k in sorted(self._natifs_globaux(G).items(), key=lambda x: (-x[1], x[0])):
            if n not in vus and n not in caches and n not in NATIFS_INTERDITS:
                sortie.append(Option(n, p["natif"] * 0.05 * k / tg, "comptes:natif"))
        sortie.sort(key=lambda o: -o.score)
        return sortie

    def _attributs(self, G, recepteur: ast.AST | None, portee: Portee, types_recepteur: frozenset) -> list[Option]:
        """Les noms après `.` : d'abord C0 (b.) si le récepteur est une variable produite par un appel (`m = re.match(…)`), C0 (a) si
        c'est un appel de méthode (`s.strip().⟨?⟩`), les attributs comptés d'un module (`math.⟨?⟩`) ; puis C1 (membres du type,
        rangés par fréquence du corpus) ; puis tous les attributs du corpus par fréquence."""
        sortie, vus = [], set()

        def ajouter(nom: str, score: float, source: str):
            if nom not in vus and nom.isidentifier():
                vus.add(nom)
                sortie.append(Option(nom, score, source))

        masse = 1.0
        c0 = []
        if isinstance(recepteur, ast.Name):
            v = portee.chercher(recepteur.id)
            if v is not None and v.producteur:
                c0 = self.S.successeurs("b.", (v.producteur, v.producteur.rsplit(".", 1)[-1], "*"), k=60, ordre_max=1)
        elif isinstance(recepteur, ast.Call) and isinstance(recepteur.func, ast.Attribute):
            m1 = recepteur.func.attr
            c0 = self.S.successeurs("a", (f"{avant_methode(recepteur.func.value)}|{m1}", m1, "*"), k=60, ordre_max=2)
        c0 = [(e, n, o) for e, n, o in c0 if o > 0]
        if c0:
            total = sum(n for _, n, _ in c0)
            for e, n, _ in c0:
                ajouter(e.lstrip("."), 0.7 * n / total, "comptes:C0")
            masse = 0.3
        modules = [t[7:] for t in types_recepteur if t.startswith("module:")]
        for m in modules:
            c = G.attributs_de_module.get(m, {})
            total = sum(c.values()) or 1
            for nom, n in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:200]:
                ajouter(nom, masse * 0.9 * n / total, "comptes:module")
        membres = {}
        for t in types_recepteur:
            if not t.startswith("module:"):
                membres.update(self.T.membres(t))
        if membres:
            poids = {m: G.attributs.get(m, 0) + 1 for m in membres}
            total = sum(poids.values())
            for m, w in sorted(poids.items(), key=lambda x: (-x[1], x[0])):
                ajouter(m, masse * 0.9 * w / total, "types")
            masse *= 0.1
        cle = ("attributs_communs", id(G))
        if cle not in self._cache:
            total = sum(G.attributs.values()) or 1
            self._cache[cle] = [(nom, n / total) for nom, n in G.attributs.most_common(300)]
        for nom, part in self._cache[cle]:
            ajouter(nom, masse * part, "comptes:attribut")
        sortie.sort(key=lambda o: -o.score)
        return sortie

    def _litteraux(self, G, sorte: str, specification: list) -> list[Option]:
        """Les littéraux d'une sorte (`Constant:int`) : ceux de la spécification d'abord (score 0,5 partagé), puis les 30 plus
        fréquents du corpus (0,5 au prorata)."""
        sortie, vus = [], set()
        spec = [v for v in specification if feuille(ast.Constant(value=v)) == sorte]
        for v in spec:
            r = repr(v)
            if r not in vus:
                vus.add(r)
                sortie.append(Option(r, 0.5 / len(spec), "spécification"))
        c = G.litteraux.get(sorte, {})
        total = sum(c.values()) or 1
        for r, n in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:30]:
            if r not in vus:
                vus.add(r)
                sortie.append(Option(r, 0.5 * n / total, "comptes:littéral"))
        sortie.sort(key=lambda o: -o.score)
        return sortie

    def _mots_cles(self, G, appele: str) -> list[Option]:
        c = G.mots_cles.get(appele) or {}
        g = G.mots_cles.get("*", {})
        sortie, vus = [], set()
        total = sum(c.values()) or 1
        for k, n in sorted(c.items(), key=lambda x: (-x[1], x[0])):
            vus.add(k)
            sortie.append(Option(k, 0.9 * n / total, "comptes:mot-clé"))
        tg = sum(g.values()) or 1
        for k, n in sorted(g.items(), key=lambda x: (-x[1], x[0]))[:100]:
            if k not in vus:
                sortie.append(Option(k, 0.1 * n / tg, "comptes:mot-clé"))
        sortie.sort(key=lambda o: -o.score)
        return sortie

    def _augmentees(self, G) -> list[Option]:
        total = sum(G.augmentees.values()) or 1
        return [Option(o, n / total, "comptes") for o, n in G.augmentees.most_common()]

    def _modules(self, G) -> list[Option]:
        """Les modules importés dans le corpus, par compte, restreints à la bibliothèque standard (`sys.stdlib_module_names`) : une
        tâche spécifiée s'exécute sans paquet tiers (ce qui est permis dans son environnement)."""
        items = [(m, n) for m, n in G.modules.items() if m.removeprefix("from:").split(".")[0] in sys.stdlib_module_names]
        total = sum(n for _, n in items) or 1
        return [Option(m, n / total, "comptes") for m, n in sorted(items, key=lambda x: (-x[1], x[0]))[:500]]

    def _noms_importables(self, G, module: str) -> list[Option]:
        c = G.attributs_de_module.get(module.rsplit(".", 1)[-1], {}) or G.attributs_de_module.get(module, {})
        total = sum(c.values()) or 1
        return [Option(n, k / total, "comptes") for n, k in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:300]]

    # --- C1 : le type d'une expression ---

    def types_de(self, e: ast.AST, portee: Portee) -> tuple[frozenset, frozenset]:
        """(types de la valeur, types de ses éléments) d'une expression, avec ce que la portée sait. Vide quand on ne sait pas."""
        T = self.T
        vide = frozenset()
        if isinstance(e, ast.Constant):
            t = type_python("NoneType" if e.value is None else type(e.value).__name__)
            return frozenset({t}), (frozenset({t}) if isinstance(e.value, str) else vide)
        if isinstance(e, ast.JoinedStr):
            return frozenset({"builtins.str"}), frozenset({"builtins.str"})
        if isinstance(e, (ast.List, ast.ListComp)):
            el = vide
            if isinstance(e, ast.List) and e.elts:
                el = self.types_de(e.elts[0], portee)[0]
            return frozenset({"builtins.list"}), el
        if isinstance(e, (ast.Dict, ast.DictComp)):
            return frozenset({"builtins.dict"}), vide
        if isinstance(e, (ast.Set, ast.SetComp)):
            return frozenset({"builtins.set"}), vide
        if isinstance(e, ast.Tuple):
            return frozenset({"builtins.tuple"}), vide
        if isinstance(e, ast.Name):
            v = portee.chercher(e.id)
            if v is not None:
                return v.types, v.elements
            if e.id in NATIFS:
                return frozenset({"natif:" + e.id}), vide
            return vide, vide
        if isinstance(e, (ast.Compare, ast.BoolOp)) or (isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not)):
            return (frozenset({"builtins.bool"}) if not isinstance(e, ast.BoolOp) else vide), vide
        if isinstance(e, ast.UnaryOp):
            return self.types_de(e.operand, portee)
        if isinstance(e, ast.BinOp):
            g, el = self.types_de(e.left, portee)
            d, _ = self.types_de(e.right, portee)
            if isinstance(e.op, ast.Div) and g & {"builtins.int", "builtins.float"}:
                return frozenset({"builtins.float"}), vide
            if isinstance(e.op, ast.Mod) and "builtins.str" in g:
                return frozenset({"builtins.str"}), frozenset({"builtins.str"})
            if g & {"builtins.str", "builtins.list", "builtins.tuple", "builtins.int", "builtins.float"}:
                if "builtins.float" in d and "builtins.int" in g:
                    return frozenset({"builtins.float"}), vide
                return g, el
            return d, vide
        if isinstance(e, ast.Subscript):
            v, el = self.types_de(e.value, portee)
            if isinstance(e.slice, ast.Slice):
                return v, el
            if "builtins.str" in v:
                return frozenset({"builtins.str"}), frozenset({"builtins.str"})
            if v & {"builtins.list", "builtins.tuple"} and el:
                return el, vide
            return vide, vide
        if isinstance(e, ast.IfExp):
            a, ea = self.types_de(e.body, portee)
            b, eb = self.types_de(e.orelse, portee)
            return a | b, ea | eb
        if isinstance(e, ast.Call):
            f = e.func
            if isinstance(f, ast.Name):
                if portee.chercher(f.id) is None and f.id in NATIFS:
                    q = f"builtins.{f.id}"
                    if T.est_classe(q):
                        el = vide
                        if f.id in ("list", "set", "tuple", "sorted", "reversed") and e.args:
                            el = self.types_de(e.args[0], portee)[1]
                        return frozenset({q}), el
                    r = T.rend(q)
                    el = vide
                    if f.id in ("sorted", "reversed", "filter") and e.args:
                        el = self.types_de(e.args[0], portee)[1]
                    if f.id in ("range",):
                        el = frozenset({"builtins.int"})
                    if f.id in ("max", "min", "sum", "abs", "round") and e.args:
                        if len(e.args) == 1:
                            return self.types_de(e.args[0], portee)[1] or r, vide
                        return self.types_de(e.args[0], portee)[0] or r, vide
                    return r, el
                return vide, vide
            if isinstance(f, ast.Attribute):
                tv, _ = self.types_de(f.value, portee)
                sortie = set()
                for t in tv:
                    if t.startswith("module:"):
                        q = f"{t[7:]}.{f.attr}"
                        sortie |= {q} if T.est_classe(q) else T.rend(q)
                    else:
                        q = T.membres(t).get(f.attr)
                        if q:
                            sortie |= T.rend(q)
                el = frozenset({"builtins.str"}) if "builtins.str" in sortie or (
                    "builtins.list" in sortie and "builtins.str" in tv and f.attr in ("split", "splitlines", "rsplit")) else vide
                return frozenset(sortie), el
        return vide, vide

    def type_du_parametre(self, noms_types: list[str], noms_elements: list[str]) -> tuple[frozenset, frozenset]:
        el = frozenset(type_python(t) for t in noms_elements)
        t = frozenset(type_python(x) for x in noms_types)
        if "builtins.str" in t:
            el = el | {"builtins.str"}
        return t, el


def portee_du_contexte(setup: str, portee: Portee, T: "Tuteurs") -> Portee:
    """Les noms que le contexte donné de la tâche définit (le préambule des tests de MBPP ; pour une fonction du corpus, ses imports, ses
    constantes et ses fonctions d'aide), liés comme globaux : `import numpy as np` → `np` (module), `K = 2` → `K` (int)."""
    try:
        arbre = ast.parse(setup or "")
    except SyntaxError:
        return portee
    for st in arbre.body:
        if isinstance(st, ast.Import):
            for a in st.names:
                nom = a.asname or a.name.split(".")[0]
                portee = portee.lier(Variable(nom, "global", frozenset({"module:" + (a.name if a.asname else nom)})))
        elif isinstance(st, ast.ImportFrom) and st.module:
            for a in st.names:
                q = f"{st.module}.{a.name}"
                types = frozenset({q}) if T.T.est_classe(q) else frozenset({"module:" + q})
                portee = portee.lier(Variable(a.asname or a.name, "global", types))
        elif isinstance(st, ast.Assign):
            for c in st.targets:
                if isinstance(c, ast.Name):
                    portee = portee.lier(Variable(c.id, "global", T.types_de(st.value, portee)[0]))
        elif isinstance(st, (ast.FunctionDef, ast.ClassDef)):
            portee = portee.lier(Variable(st.name, "global"))
    return portee


def avant_methode(r: ast.AST) -> str:
    """Ce qui précède `m1` dans `r.m1()`, comme C0 l'écrit (`connaissance.successions.Extracteur.avant_methode`)."""
    if isinstance(r, ast.Call):
        if isinstance(r.func, ast.Attribute):
            return "." + r.func.attr
        if isinstance(r.func, ast.Name):
            return r.func.id + "()"
        return "appel"
    if isinstance(r, ast.Name):
        return r.id
    if isinstance(r, ast.Constant):
        return "littéral:" + type(r.value).__name__
    return type_schema(r) if type(r).__name__ in ("List", "Dict", "Tuple", "Set", "Subscript", "BinOp") else "?"


def ecrit(e: ast.AST, profondeur: int = 0) -> str:
    """L'appelé écrit comme C0 l'écrit (`re.match`, `self.x.get`, `?` pour une expression qui n'est pas une chaîne de noms)."""
    if isinstance(e, ast.Name):
        return e.id
    if isinstance(e, ast.Attribute) and profondeur < 4:
        return ecrit(e.value, profondeur + 1) + "." + e.attr
    if isinstance(e, ast.Call) and profondeur < 4:
        return ecrit(e.func, profondeur + 1) + "()"
    return "?"


def rang(options: list[Option], valeur) -> int | None:
    """Le rang (1 = premier) de `valeur` dans la liste, None si absente."""
    for i, o in enumerate(options):
        if o.valeur == valeur:
            return i + 1
    return None


def entropie(options: list[Option]) -> float:
    s = sum(o.score for o in options) or 1.0
    return -sum((o.score / s) * math.log(o.score / s) for o in options if o.score > 0)


# ═══════════════════════════════ les mots de la demande ═══════════════════════════════

MOTS_VIDES = frozenset({"write", "function", "python", "given", "find", "the", "and", "from", "with", "that", "this", "which", "using",
                        "into", "are", "for", "check", "whether", "number", "numbers", "program", "return", "returns", "elements",
                        "element", "string", "strings", "list", "lists", "array", "value", "values", "get", "all", "two", "its",
                        "each", "not", "only", "between", "then", "than", "other"})


def mots_de_la_demande(texte: str) -> frozenset:
    """Les mots de 3 lettres ou plus de l'énoncé et du nom de la fonction, en minuscules, hors mots vides de MBPP (« write »,
    « function », « list »… : ils sont dans presque toutes les tâches). « Write a function to find the maximum of nth column »
    + « max_of_nth » → {maximum, nth, column, max}."""
    import re
    return frozenset(m for m in re.findall(r"[a-z]{3,}", texte.lower()) if m not in MOTS_VIDES)


def ressemble(nom: str, mots: frozenset) -> bool:
    """Vrai si un mot de la demande et le nom ont le même début, sur au moins 3 lettres et au moins min(4, longueurs) : « maximum »
    et `max`, « reverse » et `reversed`, « heap » et `heapq`, « upper » et `upper` ; « sum » et `sum`. Faux positifs connus : un mot
    de 3 lettres ressemble à tout nom qui commence comme lui (« set » et `setdefault`)."""
    n = nom.lower().removeprefix("from:")
    for w in mots:
        k = 0
        for a, b in zip(n, w):
            if a != b:
                break
            k += 1
        if k >= 3 and k >= min(4, len(n), len(w)):
            return True
    return False


# ═══════════════════════════════ les comptes du domaine (MBPP train) ═══════════════════════════════

class ComptesDomaine:
    """Les comptes d'un petit jeu d'entraînement du même domaine que l'évaluation (les solutions de MBPP train) : les mêmes tables
    que le corpus (`gabarits.Comptes`) et les successions d'instructions (sorte (c) de C0, mêmes contextes 2 → 1 → 0).

    À quoi ça sert : MBPP n'écrit pas comme le corpus (`res = [… for … in …]` puis `return (res)` est rare dans Django) ; ces comptes,
    mêlés à ceux du corpus (`Tuteurs.part_domaine`), mesurent ce qu'apporte un compte fait sur le domaine. Les tâches de test n'y
    entrent jamais."""

    def __init__(self, codes: list[str]):
        from collections import Counter, defaultdict
        from code_sachable.gabarits import Comptes, place_du_bloc, forme_courte
        self.G = Comptes()
        self.c: dict = defaultdict(Counter)
        for code in codes:
            self.G.compter_fichier(code)
            try:
                arbre = ast.parse(code)
            except SyntaxError:
                continue
            for n in ast.walk(arbre):
                for champ in ("body", "orelse", "finalbody"):
                    bloc = getattr(n, champ, None)
                    if not (isinstance(bloc, list) and bloc and isinstance(bloc[0], ast.stmt)):
                        continue
                    if isinstance(n, ast.Module):
                        continue
                    place = place_du_bloc(n, champ) if not isinstance(n, ast.ExceptHandler) else "gestionnaire.corps"
                    f2 = f1 = DEBUT
                    for st in bloc + [None]:
                        f = FIN if st is None else forme_courte(st)
                        for ordre, texte in ((2, f"{f2}|{f1}|{place}"), (1, f"{f1}|{place}"), (0, place)):
                            self.c[(ordre, texte)][f] += 1
                        f2, f1 = f1, f

    def instructions(self, f2: str, f1: str, place: str) -> list[Option]:
        sortie, vus, masse = [], set(), 1.0
        for ordre, texte in ((2, f"{f2}|{f1}|{place}"), (1, f"{f1}|{place}"), (0, place)):
            c = self.c.get((ordre, texte))
            if not c:
                continue
            total = sum(c.values())
            for e, n in sorted(c.items(), key=lambda x: (-x[1], x[0])):
                if e not in vus:
                    vus.add(e)
                    sortie.append(Option(e, masse * n / total, f"domaine:c{ordre}"))
            masse *= REPLI
        sortie.sort(key=lambda o: -o.score)
        return sortie
