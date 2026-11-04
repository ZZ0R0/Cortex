"""Lot 4 de PLAN-RAISONNEMENT, point 2 : les CORPS ENTIERS comme nœuds composés (décision 3 de l'utilisateur, à l'échelle d'une
fonction) — le « cas résolu qui ressemble » du tuteur réflexion 5.

À quoi ça sert. Les compositions d'I5 et les composés du lot 2 proposent une EXPRESSION (1 à 10 opérations). Sur MBPP train, 185 tâches
sur 372 n'ont reçu aucun programme vert (diagnostic du lot 4, `diagnostic_lot4.py`) ; leurs références sont souvent la copie, à une
feuille près, d'une fonction déjà écrite ailleurs côté entraînement. MBPP train 682 (« multiply two lists using map and lambda
function ») : `result = map(lambda x, y: x * y, nums1, nums2)` / `return list(result)` ; MBPP train 618 (« divide two lists using map
and lambda function ») a le même corps avec `/` au lieu de `*`. Ce module range le corps entier de chaque fonction d'entraînement
comme UN nœud composé de takalaya, retrouve pour une tâche les corps dont l'énoncé ressemble, et les propose tels quels ou avec une
feuille changée.

Définitions, sur des cas réels.
- **Un corps** (`Corps`) : les instructions de la fonction d'entrée d'une fonction d'entraînement, docstring retirée, paramètres
  renommés A, B, C dans l'ordre de la signature. Ce qu'il lit hors de ses paramètres doit être un natif, un module importé par le code,
  une fonction d'aide ou une constante du même fichier : ces trois derniers sont recopiés en tête du corps (`import re`, la `def` de
  l'aide, `PI = 3.14`) ; sinon la fonction n'est pas gardée (elle dépend de son contexte). MBPP train 682 donne le corps
  `result = map(lambda x, y: x * y, A, B)` / `return list(result)`, arité 2.
- **Les sources** (côté entraînement uniquement) : les références de MBPP train et prompt (énoncé, tests), les fonctions du corpus de la
  fabrique d'I4 (docstring, tests générés), les 12 000 fonctions courtes du corpus de C4 (docstring, sans test). Jamais MBPP validation
  ni test, ni HumanEval.
- **Le calque** : `data/raisonnement/lot4/corps.rkyv`, calque `corps` ; un corps = un nœud composé `corps{forme: forme:<texte>}` de
  compte = le nombre de fonctions qui l'écrivent, avec les liens comptés `mot` (→ `mot:<w>`, mots du nom et de l'énoncé), `arité`,
  `sortie` (→ `sortie:<sorte>` lue dans les tests), `entrée` (→ `entrée:<sortes>`), `source`, `fonction` (→ `fonction:<identifiant>`,
  pour retirer la tâche elle-même et pour le contrôle de recopie).
- **Les voisins d'une tâche** (`voisins`) : les corps rangés par la ressemblance de leurs mots à ceux de la tâche (somme des idf des mots
  communs), plus l'arité égale et les sortes égales de la sortie et des entrées. MBPP train 682 : son plus proche voisin hors d'elle-même
  est 618 (mots communs « lists », « map », « lambda », « two » — « two » est vide —, mêmes sortes).
- **L'adaptation** : A, B… reçoivent les paramètres de la tâche (dans l'ordre d'abord, puis les autres affectations injectives) ; un
  paramètre de la tâche qui porte le nom d'une variable locale du corps fait renommer la locale ; un natif masqué (paramètre `list` et
  `list(…)` dans le corps) fait écarter l'affectation.
- **Une mutation** (les trous remplis nœud par nœud) : UNE feuille du corps adapté changée — un opérateur (`*` → `/`, `<` → `<=`), un
  entier (2 → 3, ou un nombre de l'énoncé), un nom de méthode d'une même famille (`upper` → `lower`), un natif d'une même famille
  (`max` → `min`). L'ordre des variantes d'une feuille vient des mots de la tâche : `MOTS_VALEURS`, la table des comptes (mot de
  l'énoncé, feuille de la référence) sur MBPP train et la fabrique (« divide » → `/` : lift 9,8). 618 adapté à 682 : `/` → `*` est la
  mutation de rang 1 (« multiply »).
- **Le criblage** : tous les candidats (adaptés et mutés) d'une tâche sont exécutés dans le bac en un lot (0,1 s au plus chacun) sur les
  assertions visibles ; seuls les verts sont rendus au concours, qui les départage avec les autres sources (source « corps »).
  `essayes` compte TOUS les candidats criblés (budget honnête).

INTERFACE :
- `construire(journal=print, chemin=CHEMIN_BASE, sources=("mbpp", "fabrique", "corpus")) -> dict` : extrait et écrit le calque (~1 min).
- `utiliser_base(chemin)`, `index() -> Index` (relu une fois par processus).
- `voisins(tache, n=40, exclure=None) -> [(score, Corps)]`.
- `candidats(tache, bac, k=300, voisins_max=40, exclure=None) -> {"verts": [{"corps", "texte", "voisin", "mutation", "score"}…],
  "essayes": n, "secondes"}` ; `candidats_corps(tache, bac, k)` = les corps des verts (pour `concours.rassembler`, source « corps »).
- Ligne de commande : `python -m code_sachable.corps construire` ; `… mots-valeurs` (la table `MOTS_VALEURS`) ;
  `… mesurer --cote train [--ids …]` (sur MBPP train, la tâche elle-même retirée des voisins : verts et justes au juge strict).
Option : `systeme.py lancer --concours … --corps K` (`--corps-sources corpus,fabrique` pour le contrôle de recopie, sans MBPP train).
"""

from __future__ import annotations

import ast
import builtins
import gzip
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import permutations
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot4"
CHEMIN_BASE = DONNEES / "corps.rkyv"
CHEMIN_MOTS_VALEURS = DONNEES / "mots-valeurs.json"
COURT = RACINE_POC / "data" / "connaissance" / "c4" / "taches-corpus-court.jsonl"
FABRIQUE = RACINE_POC / "data" / "raisonnement" / "i4-fabrique"
BASE_ACTIVE = [CHEMIN_BASE]
SOURCES_ACTIVES: list = [None]           # None : toutes ; sinon un ensemble (« corpus », « fabrique », « mbpp »)
ARITE_MAX = 4
TEXTE_MAX = 1200
INSTRUCTIONS_MAX = 25
DELAI_CANDIDAT = 0.1                     # secondes par candidat (ses assertions visibles comprises) au criblage
NATIFS = frozenset(dir(builtins))
MOTS_VIDES = frozenset(("the", "and", "for", "with", "from", "into", "that", "this", "write", "function", "python", "given", "find",
                        "get", "check", "whether", "using", "of", "to", "in", "a", "an", "is", "or", "by", "on", "its", "are", "be",
                        "which", "return", "returns", "program", "if", "not", "it", "as", "at", "two", "all", "can", "will", "then",
                        "each", "any", "one", "given", "specified", "specific", "list", "string"))
FAMILLES_METHODES = (("upper", "lower", "title", "capitalize", "swapcase", "casefold"),
                     ("isupper", "islower", "isdigit", "isalpha", "isalnum", "isspace", "isnumeric", "isdecimal", "istitle"),
                     ("startswith", "endswith"), ("strip", "lstrip", "rstrip"), ("find", "rfind", "index", "rindex", "count"),
                     ("split", "rsplit"), ("append", "extend"), ("keys", "values", "items"), ("ljust", "rjust", "center"))
FAMILLES_NATIFS = (("max", "min"), ("sum", "len", "max", "min"), ("sorted", "reversed", "list", "set", "tuple"), ("any", "all"),
                   ("str", "int", "float"), ("abs", "round", "int"), ("ord", "chr"))
OPS_ARITH = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
OPS_COMP = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
NOMS_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
            ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.In: "in", ast.NotIn: "not in",
            ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>"}


def utiliser_base(chemin: Path) -> None:
    BASE_ACTIVE[0] = Path(chemin)
    _INDEX.clear()


def utiliser_sources(sources) -> None:
    """Les sources dont les corps sont proposés (contrôle de recopie : {« corpus », « fabrique »})."""
    SOURCES_ACTIVES[0] = set(sources) if sources else None
    _INDEX.clear()


# ═══════════════════════════════ 1. les mots ═══════════════════════════════

def _mots_texte(texte: str) -> list[str]:
    ms = [m for m in re.findall(r"[a-z]+", (texte or "").lower()) if len(m) >= 3 and m not in MOTS_VIDES]
    return ms + [m[:-1] for m in ms if m.endswith("s") and len(m) > 3]


def _mots_nom(nom: str) -> list[str]:
    ms = [m.lower() for m in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", nom or "") if len(m) >= 3]
    ms = [m for m in ms if m not in MOTS_VIDES]
    return ms + [m[:-1] for m in ms if m.endswith("s") and len(m) > 3]


def mots_de(enonce: str, entree: str) -> set[str]:
    """Les mots d'une tâche ou d'une fonction : ceux de son nom (`mul_list` → mul) et de son énoncé ou de la première phrase de sa
    docstring (≥ 3 lettres, hors mots vides), avec le singulier des pluriels en « s »."""
    premiere = re.split(r"(?<=[.!?])\s|\n\s*\n", (enonce or "").strip(), maxsplit=1)[0]
    return set(_mots_nom(entree)) | set(_mots_texte(premiere))


# ═══════════════════════════════ 2. l'extraction d'un corps ═══════════════════════════════

def sorte(v) -> str:
    for t, n in ((bool, "bool"), (int, "int"), (float, "float"), (str, "str"), (list, "list"), (tuple, "tuple"), (dict, "dict"),
                 (set, "set")):
        if type(v) is t:
            return n
    return "None" if v is None else "autre"


def sortes_des_tests(tache: dict) -> tuple[tuple, str] | None:
    """(sortes des entrées, sorte de la sortie) lues dans les assertions visibles ; None si aucune n'est lisible."""
    from code_sachable.recherche_valeurs import lire_but
    try:
        but = lire_but(tache)
    except Exception:  # noqa: BLE001
        return None
    for args, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            a = ast.literal_eval(args)
            y = ast.literal_eval(att)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
        return tuple(sorte(x) for x in (a if isinstance(a, tuple) else (a,))), sorte(y)
    return None


def _noms_lies(noeuds) -> set[str]:
    """Les noms liés dans ces instructions (affectations, boucles, compréhensions, lambda, with, except, import, def internes)."""
    out = set()
    for st in noeuds:
        for n in ast.walk(st):
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                out.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                out.add(n.name)
                for a in n.args.posonlyargs + n.args.args + n.args.kwonlyargs if not isinstance(n, ast.ClassDef) else []:
                    out.add(a.arg)
                if not isinstance(n, ast.ClassDef):
                    for a in (n.args.vararg, n.args.kwarg):
                        if a is not None:
                            out.add(a.arg)
            elif isinstance(n, ast.Lambda):
                for a in n.args.posonlyargs + n.args.args + n.args.kwonlyargs:
                    out.add(a.arg)
                for a in (n.args.vararg, n.args.kwarg):
                    if a is not None:
                        out.add(a.arg)
            elif isinstance(n, ast.arg):
                out.add(n.arg)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    out.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, ast.ExceptHandler) and n.name:
                out.add(n.name)
            elif isinstance(n, (ast.Global, ast.Nonlocal)):
                out.update(n.names)
    return out


def _lus(noeuds) -> set[str]:
    return {n.id for st in noeuds for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


class _Renommer(ast.NodeTransformer):
    def __init__(self, carte: dict):
        self.carte = carte

    def visit_Name(self, n):
        if n.id in self.carte:
            n.id = self.carte[n.id]
        return n

    def visit_arg(self, a):
        if a.arg in self.carte:
            a.arg = self.carte[a.arg]
        return a


def corps_d_une_fonction(code: str, entree: str) -> tuple[str, int, list] | None:
    """(texte du corps en A, B…, arité, valeurs par défaut des paramètres) de la fonction `entree` de `code`, ou None quand elle n'est
    pas gardée (voir l'en-tête : dépendance au contexte, méthode, `*args`, trop longue). Exemple (MBPP train 682) :
    `def mul_list(nums1,nums2): result = map(lambda x, y: x * y, nums1, nums2) ; return list(result)` →
    (`result = map(lambda x, y: x * y, A, B)\\nreturn list(result)`, 2, [])."""
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == entree), None)
    if f is None or f.args.vararg or f.args.kwarg or f.args.kwonlyargs or f.args.posonlyargs or f.decorator_list:
        return None
    params = [a.arg for a in f.args.args]
    if not params or len(params) > ARITE_MAX or params[0] in ("self", "cls"):
        return None
    defauts = []
    for d in f.args.defaults:
        try:
            defauts.append(ast.unparse(d))
            ast.literal_eval(d)
        except Exception:  # noqa: BLE001 — un défaut qui n'est pas un littéral (`object()`) : la fonction n'est pas gardée
            return None
    corps = list(f.body)
    if corps and isinstance(corps[0], ast.Expr) and isinstance(getattr(corps[0], "value", None), ast.Constant) \
            and isinstance(corps[0].value.value, str):
        corps = corps[1:]
    if not corps or not any(isinstance(n, ast.Return) and n.value is not None for st in corps for n in ast.walk(st)):
        return None
    if any(isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await, ast.Global, ast.Nonlocal)) for st in corps for n in ast.walk(st)):
        return None
    if sum(isinstance(n, ast.stmt) for st in corps for n in ast.walk(st)) > INSTRUCTIONS_MAX:
        return None
    # le contexte du fichier : imports, fonctions d'aide, constantes
    imports, aides, constantes = {}, {}, {}
    for n in arbre.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                imports[(a.asname or a.name).split(".")[0]] = n
        elif isinstance(n, ast.FunctionDef) and n is not f:
            aides[n.name] = n
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                ast.literal_eval(n.value)
                constantes[n.targets[0].id] = n
            except Exception:  # noqa: BLE001
                pass
    tete: list = []
    vus = set()
    a_voir = list(_lus(corps) - _noms_lies(corps) - set(params))
    while a_voir:
        nom = a_voir.pop()
        if nom in vus:
            continue
        vus.add(nom)
        if nom in imports:
            if imports[nom] not in tete:
                tete.insert(0, imports[nom])
        elif nom in aides:
            g = aides[nom]
            if any(isinstance(n, (ast.Yield, ast.Global)) for n in ast.walk(g)) or g.decorator_list:
                return None
            tete.append(g)
            a_voir.extend(_lus([g]) - _noms_lies([g]))
        elif nom in constantes:
            tete.insert(0, constantes[nom])
        elif nom in NATIFS:
            continue
        else:
            return None                        # un nom du contexte qu'on ne sait pas recopier
    if any(p in NATIFS and p in _lus(tete) for p in params):
        return None
    carte = {p: "ABCD"[i] for i, p in enumerate(params)}
    # une locale qui s'appelle déjà A, B… serait confondue : renommée d'abord
    lies = _noms_lies(tete + corps)
    for nom in list(lies):
        if nom in ("A", "B", "C", "D") and nom not in carte:
            carte[nom] = nom + "_l"
    try:
        nouveau = ast.Module(body=[ast.parse(ast.unparse(x)).body[0] for x in tete + corps], type_ignores=[])
        nouveau = _Renommer(carte).visit(nouveau)
        texte = ast.unparse(nouveau)
        ast.parse(texte)
    except Exception:  # noqa: BLE001
        return None
    if len(texte) > TEXTE_MAX:
        return None
    return texte, len(params), defauts


def sources_d_entrainement():
    """(source, identifiant, code, entrée, énoncé, tâche) de chaque fonction côté entraînement (voir l'en-tête)."""
    from code_sachable.recherche_valeurs import _taches
    for cote in ("train", "prompt"):
        for t in _taches("mbpp-full", cote, None):
            yield "mbpp", t["id"], t["code"], t["entree"], t["enonce"], t
    vus = set()
    for ch in sorted(FABRIQUE.glob("taches-corpus-*.jsonl.gz")):
        with gzip.open(ch, "rt", encoding="utf-8") as f:
            for l in f:
                t = json.loads(l)
                cle = (t.get("chemin"), t["entree"], t["code"])
                if t.get("cote", "train") != "train" or cle in vus:
                    continue
                vus.add(cle)
                yield "fabrique", t["id"], t["code"], t["entree"], t.get("enonce") or "", t
    if COURT.exists():
        for l in COURT.open(encoding="utf-8"):
            t = json.loads(l)
            if t.get("cote", "train") == "train":
                yield "corpus", t["id"], t["code"], t["entree"], t.get("enonce") or "", None


# ═══════════════════════════════ 3. le calque ═══════════════════════════════

@dataclass
class Corps:
    """Un nœud du calque `corps` : `texte` (en A, B…), `arite`, `defauts` (textes des défauts des derniers paramètres), `compte`,
    `mots` {mot: compte}, `sorties` {sorte: compte}, `entrees` {sortes: compte}, `sources` {source: compte}, `fonctions` (identifiants),
    `noeud` (id takalaya)."""
    texte: str
    arite: int
    compte: int = 1
    defauts: tuple = ()
    mots: dict = field(default_factory=dict)
    sorties: dict = field(default_factory=dict)
    entrees: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    fonctions: tuple = ()
    noeud: int = 0


def extraire(journal=print, sources: tuple = ("mbpp", "fabrique", "corpus")) -> dict:
    table: dict = {}
    n = Counter()
    for source, ident, code, entree, enonce, tache in sources_d_entrainement():
        if source not in sources:
            continue
        n["lues " + source] += 1
        x = corps_d_une_fonction(code, entree)
        if x is None:
            continue
        texte, arite, defauts = x
        n["gardées " + source] += 1
        d = table.setdefault(texte, {"arite": arite, "defauts": tuple(defauts), "fonctions": [], "mots": Counter(),
                                     "sorties": Counter(), "entrees": Counter(), "sources": Counter()})
        d["fonctions"].append(ident)
        d["mots"].update(mots_de(enonce, entree))
        d["sources"][source] += 1
        if tache is not None and tache.get("tests"):
            s = sortes_des_tests(tache)
            if s:
                d["entrees"][",".join(s[0])] += 1
                d["sorties"][s[1]] += 1
    journal(f"corps : {dict(n)} ; corps distincts {len(table)}")
    return table


def construire(journal=print, chemin: Path = CHEMIN_BASE, sources: tuple = ("mbpp", "fabrique", "corpus")) -> dict:
    """Extrait les corps et les range comme nœuds composés du calque `corps` (voir l'en-tête) ; écrit `corps.rkyv`."""
    import takalaya as tk
    table = extraire(journal, sources)
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:corps")
    calque = m.create_calque(None, m.declare_type(schema, "corps"), "corps")
    r = {x: m.declare_role(schema, x) for x in ("forme", "mot", "source", "arité", "sortie", "entrée", "fonction", "défaut")}
    tete = m.intern("corps")
    notions: dict = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    for texte in sorted(table, key=lambda t: (-len(table[t]["fonctions"]), t)):
        d = table[texte]
        nd, _ = m.compound_in(calque, tete, [(r["forme"], notion("forme:" + texte))], len(d["fonctions"]))
        m.accumulate(nd, r["arité"], notion(f"arité:{d['arite']}"), 1)
        for i, df in enumerate(d["defauts"]):
            m.accumulate(nd, r["défaut"], notion(f"défaut:{i}:{df}"), 1)
        for w, c in d["mots"].items():
            m.accumulate(nd, r["mot"], notion("mot:" + w), c)
        for s, c in d["sources"].items():
            m.accumulate(nd, r["source"], notion("source:" + s), c)
        for s, c in d["sorties"].items():
            m.accumulate(nd, r["sortie"], notion("sortie:" + s), c)
        for s, c in d["entrees"].items():
            m.accumulate(nd, r["entrée"], notion("entrée:" + s), c)
        for ident in d["fonctions"]:
            m.accumulate(nd, r["fonction"], notion("fonction:" + ident), 1)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    sortie = {"corps": len(table), "par source": dict(Counter(s for d in table.values() for s in d["sources"])),
              "par arité": dict(Counter(d["arite"] for d in table.values())),
              "écrits par plusieurs fonctions": sum(1 for d in table.values() if len(d["fonctions"]) > 1)}
    journal(json.dumps(sortie, ensure_ascii=False))
    return sortie


@dataclass
class Index:
    corps: list
    idf: dict
    par_mot: dict
    par_fonction: dict


_INDEX: list = []


def index(chemin: Path | None = None) -> Index:
    """Les corps du calque, relus dans takalaya une fois par processus, avec l'index inverse mot → corps et les idf."""
    if _INDEX:
        return _INDEX[0]
    chemin = Path(chemin or BASE_ACTIVE[0])
    out: list[Corps] = []
    if chemin.exists():
        import takalaya as tk
        m = tk.Takalaya.load(str(chemin))
        calque = next((c for c in m.root_calques() if m.name(c) == "corps"), None)
        roles = {m.name(rl): rl for rl in m.roles()}
        if calque is not None:
            for nd in m.calque_members(calque, None):
                if m.name(m.head(nd)) != "corps":
                    continue
                parts = {m.name(rl): x for rl, x in m.parts(nd)}
                if "forme" not in parts:
                    continue
                liens = defaultdict(dict)
                for nom_r in ("arité", "mot", "source", "sortie", "entrée", "fonction", "défaut"):
                    if nom_r not in roles:
                        continue
                    for cible, compte in m.links(nd, roles[nom_r]):
                        tc = m.name(cible) or ""
                        if ":" in tc:
                            liens[nom_r][tc.split(":", 1)[1]] = compte
                defauts = [v for _, v in sorted((int(k.split(":", 1)[0]), k.split(":", 1)[1]) for k in liens["défaut"])]
                c = Corps(texte=m.name(parts["forme"]).split(":", 1)[1], arite=int(next(iter(liens["arité"]), "1")),
                          compte=m.compound_count(nd) or 1, defauts=tuple(defauts), mots=dict(liens["mot"]),
                          sorties=dict(liens["sortie"]), entrees=dict(liens["entrée"]), sources=dict(liens["source"]),
                          fonctions=tuple(sorted(liens["fonction"])), noeud=nd)
                if SOURCES_ACTIVES[0] is not None:
                    garde = {s: k for s, k in c.sources.items() if s in SOURCES_ACTIVES[0]}
                    if not garde:
                        continue
                    c.sources = garde
                out.append(c)
    out.sort(key=lambda c: (-c.compte, c.texte))
    df = Counter(w for c in out for w in c.mots)
    N = max(1, len(out))
    idf = {w: math.log((N + 1) / (k + 0.5)) for w, k in df.items()}
    par_mot = defaultdict(list)
    for i, c in enumerate(out):
        for w in c.mots:
            par_mot[w].append(i)
    par_fonction = {f: i for i, c in enumerate(out) for f in c.fonctions}
    _INDEX.append(Index(out, idf, dict(par_mot), par_fonction))
    return _INDEX[0]


# ═══════════════════════════════ 4. les voisins d'une tâche ═══════════════════════════════

def voisins(tache: dict, n: int = 40, exclure: set | None = None) -> list[tuple[float, Corps]]:
    """Les n corps les plus ressemblants (voir l'en-tête), d'arité ≤ au nombre de paramètres de la tâche (les paramètres de trop du
    corps doivent avoir un défaut). `exclure` : identifiants de fonctions à ne pas compter (la tâche elle-même sur MBPP train)."""
    ix = index()
    mots = mots_de(tache.get("enonce", ""), tache.get("entree", ""))
    npar = len(tache["parametres"])
    st = sortes_des_tests(tache)
    scores: dict = defaultdict(float)
    for w in mots:
        for i in ix.par_mot.get(w, ()):
            scores[i] += ix.idf.get(w, 0.0)
    out = []
    for i, s in scores.items():
        c = ix.corps[i]
        if c.arite - len(c.defauts) > npar or (c.arite > npar and c.arite - npar > len(c.defauts)):
            continue
        if exclure:
            if c.texte in exclure:
                continue
            restants = [f for f in c.fonctions if f not in exclure]
            if not restants:
                continue
        s -= 0.15 * max(0, len(c.mots) - len(mots))     # une docstring longue partage des mots par hasard
        if c.arite == npar:
            s += 1.5
        if st:
            if st[1] in c.sorties:
                s += 1.0
            if ",".join(st[0]) in c.entrees:
                s += 0.5
        s += 0.2 * math.log1p(c.compte)
        out.append((s, c))
    out.sort(key=lambda x: (-x[0], x[1].texte))
    return out[:n]


# ═══════════════════════════════ 5. l'adaptation et les mutations ═══════════════════════════════

def adapter(c: Corps, params: list[str], perm: tuple) -> str | None:
    """Le corps de la tâche : A, B… → `params[perm[0]]`… ; un paramètre de la tâche qui porte le nom d'une locale du corps fait renommer
    la locale (suffixe `_`) ; un paramètre qui masque un natif lu par le corps écarte l'affectation (None). Les paramètres de trop du
    corps (au-delà de `len(perm)`) reçoivent leur défaut en tête."""
    try:
        arbre = ast.parse(c.texte)
    except SyntaxError:
        return None
    lus = _lus(arbre.body)
    lies = _noms_lies(arbre.body)
    carte = {}
    for i, j in enumerate(perm):
        carte["ABCD"[i]] = params[j]
    pris = set(params)
    for p in params:
        if p in NATIFS and p in lus and p not in lies:
            return None
    for nom in lies:
        if nom in pris and nom not in "ABCD":
            nouveau = nom + "_"
            while nouveau in pris or nouveau in lies:
                nouveau += "_"
            carte[nom] = nouveau
    arbre = _Renommer(carte).visit(arbre)
    tete = []
    for i in range(len(perm), c.arite):
        k = i - (c.arite - len(c.defauts))
        if k < 0:
            return None
        tete.append(f"{'ABCD'[i]} = {c.defauts[k]}")
    try:
        texte = "\n".join(tete + [ast.unparse(arbre)])
        ast.parse(texte)
    except Exception:  # noqa: BLE001
        return None
    return texte


def _feuilles(arbre: ast.AST) -> list[tuple[ast.AST, str, object]]:
    """Les feuilles mutables d'un corps : (nœud, sorte, valeur) ; sortes « op », « cmp », « int », « méthode », « natif »."""
    out = []
    for n in ast.walk(arbre):
        if isinstance(n, (ast.BinOp, ast.AugAssign)) and type(n.op) in OPS_ARITH:
            out.append((n, "op", type(n.op)))
        elif isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in OPS_COMP + (ast.In, ast.NotIn):
            out.append((n, "cmp", type(n.ops[0])))
        elif isinstance(n, ast.Constant) and type(n.value) is int and abs(n.value) < 10 ** 6:
            out.append((n, "int", n.value))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            out.append((n.func, "méthode", n.func.attr))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in NATIFS:
            out.append((n.func, "natif", n.func.id))
    return out


def _variantes(sorte_f: str, valeur, constantes_enonce: list[int]) -> list:
    if sorte_f == "op":
        return [o for o in OPS_ARITH if o is not valeur]
    if sorte_f == "cmp":
        if valeur in (ast.In, ast.NotIn):
            return [ast.NotIn if valeur is ast.In else ast.In]
        return [o for o in OPS_COMP if o is not valeur]
    if sorte_f == "int":
        vs = [valeur + 1, valeur - 1, 0, 1, 2, -1] + list(constantes_enonce)
        out = []
        for v in vs:
            if v != valeur and v not in out:
                out.append(v)
        return out
    if sorte_f == "méthode":
        return [m for fam in FAMILLES_METHODES if valeur in fam for m in fam if m != valeur]
    if sorte_f == "natif":
        out = []
        for fam in FAMILLES_NATIFS:
            if valeur in fam:
                out.extend(m for m in fam if m != valeur and m not in out)
        return out
    return []


def _texte_de_valeur(sorte_f: str, v) -> str:
    if sorte_f in ("op", "cmp"):
        return NOMS_OPS.get(v, "?")
    return str(v)


_MV: list = []


def mots_valeurs() -> dict:
    """{mot: {feuille: lift}} relu de `CHEMIN_MOTS_VALEURS` (vide s'il n'existe pas)."""
    if not _MV:
        _MV.append(json.loads(CHEMIN_MOTS_VALEURS.read_text(encoding="utf-8")) if CHEMIN_MOTS_VALEURS.exists() else {})
    return _MV[0]


def construire_mots_valeurs(journal=print) -> dict:
    """La table des lifts (mot de l'énoncé, feuille de la référence) sur MBPP train + prompt et la fabrique (côté entraînement) :
    lift = c(mot, feuille) · N / (c(mot) · c(feuille)), gardé quand c(mot, feuille) ≥ 2 et lift ≥ 1,5. Exemple : (« divide », `/`)."""
    cm, cf, cmf = Counter(), Counter(), Counter()
    N = 0
    for source, ident, code, entree, enonce, tache in sources_d_entrainement():
        if source == "corpus":
            continue
        try:
            arbre = ast.parse(code)
        except Exception:  # noqa: BLE001
            continue
        ws = mots_de(enonce, entree)
        fs = {s + ":" + _texte_de_valeur(s, v) for _, s, v in _feuilles(arbre)}
        if not ws or not fs:
            continue
        N += 1
        cm.update(ws)
        cf.update(fs)
        cmf.update((w, f) for w in ws for f in fs)
    table: dict = defaultdict(dict)
    for (w, f), k in cmf.items():
        if k < 2:
            continue
        lift = k * N / (cm[w] * cf[f])
        if lift >= 1.5:
            table[w][f] = round(lift, 3)
    DONNEES.mkdir(parents=True, exist_ok=True)
    CHEMIN_MOTS_VALEURS.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    _MV.clear()
    journal(f"mots-valeurs : {N} fonctions, {len(table)} mots, {sum(len(v) for v in table.values())} paires")
    return table


def _prior(mots: set, sorte_f: str, v) -> float:
    mv = mots_valeurs()
    cle = sorte_f + ":" + _texte_de_valeur(sorte_f, v)
    return max((math.log(mv[w][cle]) for w in mots if w in mv and cle in mv[w]), default=0.0)


def _nombres_de_l_enonce(enonce: str) -> list[int]:
    from code_sachable.compositions import constantes_de_l_enonce
    out = []
    for c in constantes_de_l_enonce(enonce or ""):
        try:
            v = ast.literal_eval(c)
        except Exception:  # noqa: BLE001
            continue
        if type(v) is int and v not in out:
            out.append(v)
    return out


def mutations(texte: str, mots: set, constantes: list[int], max_par_feuille: int = 6) -> list[tuple[float, str, str]]:
    """Les corps à UNE feuille changée, rangés par le lift des mots de la tâche pour la nouvelle valeur moins celui de l'ancienne :
    [(score, texte, description)]. 618 adapté à `mul_list` : `/` → `*` d'abord (« multiply »)."""
    try:
        arbre = ast.parse(texte)
    except SyntaxError:
        return []
    feuilles = _feuilles(arbre)
    out = []
    for k, (n, s, v) in enumerate(feuilles):
        base = _prior(mots, s, v)
        vs = _variantes(s, v, constantes)
        rangs = sorted(vs, key=lambda x: -_prior(mots, s, x))[:max_par_feuille]
        for r, x in enumerate(rangs):
            a2 = ast.parse(texte)
            n2, s2, _ = _feuilles(a2)[k]
            try:
                if s2 == "op":
                    n2.op = x()
                elif s2 == "cmp":
                    n2.ops = [x()]
                elif s2 == "int":
                    n2.value = x
                elif s2 == "méthode":
                    n2.attr = x
                elif s2 == "natif":
                    n2.id = x
                t2 = ast.unparse(a2)
            except Exception:  # noqa: BLE001
                continue
            score = _prior(mots, s, x) - base - 0.3 * r - 1.0
            out.append((score, t2, f"{s} {_texte_de_valeur(s, v)} → {_texte_de_valeur(s, x)}"))
    out.sort(key=lambda z: -z[0])
    return out


# ═══════════════════════════════ 6. le criblage dans le bac ═══════════════════════════════

AIDE_CRIBLE = r'''
__T = []
__E = [None]
def __prep(tests, entree):
    __T[:] = [compile(t, "<t>", "exec") for t in tests]
    __E[0] = entree
    return len(__T)
def __ok(i):
    g = dict(globals())
    g[__E[0]] = globals()["__c%d" % i]
    for c in __T:
        try:
            exec(c, g)
        except AssertionError:
            return False
        except Exception:
            return False
    return True
'''


def programme_de(tache: dict, corps: str) -> str | None:
    """Le programme complet (signature de la tâche + corps indenté)."""
    lignes = "\n".join("    " + l for l in corps.splitlines())
    prog = f"def {tache['entree']}({', '.join(tache['parametres'])}):\n{lignes}\n"
    try:
        ast.parse(prog)
    except SyntaxError:
        return None
    return prog


def cribler(tache: dict, textes: list[str], bac, delai: float = DELAI_CANDIDAT) -> list[bool]:
    """Pour chaque corps, vrai quand il passe toutes les assertions visibles (un seul programme pour tous les candidats, par lots de
    150 ; un lot dont le programme ne se charge pas est repris candidat par candidat)."""
    params = ", ".join(tache["parametres"])
    ok = [False] * len(textes)
    tests = list(tache.get("tests") or [])
    if not tests:
        return ok
    for d in range(0, len(textes), 150):
        lot = list(range(d, min(len(textes), d + 150)))
        defs = []
        for i in lot:
            lignes = "\n".join("    " + l for l in textes[i].splitlines())
            defs.append(f"def __c{i}({params}):\n{lignes}\n")
        programme = (tache.get("setup") or "") + "\n" + AIDE_CRIBLE + "\n" + "\n".join(defs) + \
            f"\n__prep({tests!r}, {tache['entree']!r})\n"
        ancien = bac.delai
        try:
            bac.delai = delai
            r = bac.appels(programme, [f"__ok({i})" for i in lot], delai_programme=5.0)
        finally:
            bac.delai = ancien
        if isinstance(r, str):
            for i in lot:
                if i < len(textes):
                    r1 = cribler(tache, [textes[i]], bac, delai) if len(lot) > 1 else [False]
                    ok[i] = r1[0]
            continue
        for i, (etat, val) in zip(lot, r):
            ok[i] = etat == "valeur" and val == "True"
    return ok


# ═══════════════════════════════ 7. les candidats d'une tâche ═══════════════════════════════

def candidats(tache: dict, bac, k: int = 300, voisins_max: int = 40, exclure: set | None = None, verts_max: int = 10) -> dict:
    """Les corps verts d'une tâche, rangés (voir l'en-tête). Ordre des candidats criblés : pour chaque voisin (dans l'ordre), son
    adaptation dans l'ordre des paramètres ; puis les autres affectations des paramètres ; puis les mutations d'une feuille des
    adaptations, par score ; au plus k en tout."""
    t0 = time.perf_counter()
    params = list(tache["parametres"])
    if any(p.startswith("*") for p in params):
        return {"verts": [], "essayes": 0, "secondes": 0.0}
    vs = voisins(tache, voisins_max, exclure)
    mots = mots_de(tache.get("enonce", ""), tache.get("entree", ""))
    cst = _nombres_de_l_enonce(tache.get("enonce", ""))
    file: list = []          # (ordre, score, texte, voisin, mutation)
    vus = set()

    def ajouter(cle, score, texte, c, mut):
        if texte is None or texte in vus:
            return
        vus.add(texte)
        file.append((cle, -score, texte, c, mut))

    for rang, (s, c) in enumerate(vs):
        npar = len(params)
        a = min(c.arite, npar)
        perms = [p for p in permutations(range(npar), a)]
        ident = tuple(range(a))
        if ident in perms:
            perms.remove(ident)
            perms.insert(0, ident)
        for j, perm in enumerate(perms[:6]):
            t = adapter(c, params, perm)
            ajouter((0 if j == 0 else 1, rang), s, t, c, "" if j == 0 else f"paramètres {perm}")
    adaptes = [x for x in file if x[0][0] == 0]
    for (_, rang), negs, t, c, _ in adaptes[:15]:
        for sc, t2, desc in mutations(t, mots, cst)[:40]:
            ajouter((2, 0), -negs + sc, t2, c, desc)
    file.sort(key=lambda x: (x[0][0], x[0][1] if x[0][0] < 2 else 0, x[1]))
    file = file[:k]
    textes = [x[2] for x in file]
    ok = cribler(tache, textes, bac) if textes else []
    verts = []
    for x, v in zip(file, ok):
        if v:
            verts.append({"corps": "".join("    " + l + "\n" for l in x[2].splitlines()), "texte": x[2], "voisin": x[3].fonctions[:3],
                          "mutation": x[4], "score": round(-x[1], 3), "sources": x[3].sources})
            if len(verts) >= verts_max:
                break
    return {"verts": verts, "essayes": len(file), "secondes": round(time.perf_counter() - t0, 2)}


def candidats_corps(tache: dict, bac, k: int = 300, exclure: set | None = None) -> tuple[list[str], int]:
    """(corps des verts, nombre de candidats criblés) : l'interface de `concours.rassembler` (source « corps »)."""
    r = candidats(tache, bac, k=k, exclure=exclure)
    return [v["corps"] for v in r["verts"]], r["essayes"]


# ═══════════════════════════════ 8. la mesure de développement (MBPP train, la tâche retirée) ═══════════════════════════════

def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.recherche_valeurs import _borner_memoire, _taches
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.juge_strict import juger_strict, lire_oracle
    if a.get("sources"):
        utiliser_sources(a["sources"].split(","))
    ts = _taches("mbpp-full", a["cote"], None, a.get("ids"))
    oracle = lire_oracle("mbpp-full")
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for i, t in enumerate(ts):
            if i % ouvriers != rang:
                continue
            try:
                r = candidats(t, bac, k=a["k"], exclure={t["id"]})
            except Exception as x:  # noqa: BLE001
                f.write(json.dumps({"id": t["id"], "erreur": f"{type(x).__name__}: {x}"[:200]}, ensure_ascii=False) + "\n")
                continue
            for v in r["verts"][:3]:
                prog = programme_de(t, v["texte"])
                try:
                    v["juste_strict"] = bool(juger_strict(t, prog, bac, oracle[t["id"]])["juste_strict"]) if t["id"] in oracle else None
                except Exception:  # noqa: BLE001
                    v["juste_strict"] = None
            f.write(json.dumps({"id": t["id"], "verts": r["verts"][:3], "n_verts": len(r["verts"]), "essayes": r["essayes"],
                                "secondes": r["secondes"]}, ensure_ascii=False) + "\n")
            f.flush()


def mesurer(a: dict) -> dict:
    import multiprocessing as mp
    if a["cote"] == "test":
        raise ValueError("pas de mesure sur MBPP test (règle de la passe unique)")
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = a.get("sortie") or f"corps-{a['cote']}-k{a['k']}"
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        ch = str(DONNEES / f"{nom}.part{r}.jsonl")
        chemins.append(ch)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, ch))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda r: r["id"])
    with (DONNEES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in lignes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    b = {"tâches": len(lignes), "erreurs": sum("erreur" in r for r in lignes),
         "avec un vert": sum(1 for r in lignes if r.get("verts")),
         "premier vert juste strict": sum(1 for r in lignes if r.get("verts") and r["verts"][0].get("juste_strict")),
         "un juste parmi les 3 premiers verts": sum(1 for r in lignes if any(v.get("juste_strict") for v in r.get("verts") or [])),
         "candidats criblés (médiane)": sorted(r.get("essayes", 0) for r in lignes)[len(lignes) // 2] if lignes else 0,
         "secondes (médiane)": sorted(r.get("secondes", 0) for r in lignes)[len(lignes) // 2] if lignes else 0}
    (DONNEES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps(b, ensure_ascii=False))
    return b


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("construire")
    sous.add_parser("mots-valeurs")
    m = sous.add_parser("mesurer")
    m.add_argument("--cote", default="train")
    m.add_argument("--ids", default=None)
    m.add_argument("--k", type=int, default=300)
    m.add_argument("--ouvriers", type=int, default=2)
    m.add_argument("--sources", default=None, help="sources des corps proposés (défaut : toutes)")
    m.add_argument("--sortie", default=None)
    a = vars(p.parse_args())
    if a["commande"] == "construire":
        construire()
    elif a["commande"] == "mots-valeurs":
        construire_mots_valeurs()
    else:
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        mesurer(a)


if __name__ == "__main__":
    main()
