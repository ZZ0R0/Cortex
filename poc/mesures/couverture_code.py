"""M1 de PLAN-INTELLIGENCE §4 : la couverture des valeurs neuves d'un commit par pointage et par copie.

À quoi ça sert : le pilote écrit lettre à lettre les noms et les littéraux qu'un commit ajoute, et se trompe quatre fois sur cinq. Le
plan propose d'écrire à la place des nœuds typés dont les trous se remplissent par pointage (un nom visible, un attribut d'un module
connu, un mot du message) ou par copie d'un nœud de même forme. Cette mesure dit quelle part des valeurs neuves ces voies couvriraient.

Une **valeur neuve** est la définition de `pilote/code_texte.py` (`valeurs_neuves`) : le `nom`, le `texte`, le `module` ou l'`alias`
d'un nœud que les opérations de référence créent (`code_python.differences.operations` sur l'appariement des deux arbres de
l'analyseur), le nom d'un calque neuf (fonction, classe), le nom neuf d'un renommage. Exemple : le commit « Declare queues when broker is
instantiated » (CommitPackFT n° 0) crée `for queue in task_queues: maybe_declare(queue, producer.channel)` ; ses valeurs neuves sont
`producer`, `channel`, `queue`, `maybe_declare`, `task_queues`, `queue`, …

Chaque valeur est rangée dans la PREMIÈRE catégorie qui la couvre, dans cet ordre :
- (a1) un nom visible au site d'écriture dans le fichier d'avant : liaisons du calque (variables, paramètres, imports, fonctions
  définies), des fonctions englobantes, du fichier, et les noms natifs (`dir(builtins)`, dont `True`, `None`) ; pour un attribut de
  `self` / `cls`, un membre de la classe englobante dans le fichier d'avant (méthode, attribut de classe, `self.x = …`) ; pour un
  mot-clé d'appel (`f(x, strict=True)`), un paramètre de la fonction appelée définie dans le fichier d'avant ;
- (a2) un nom que le commit lui-même rend visible au site (une variable affectée plus haut, un import neuf), employé (pas défini) ici ;
- (b) un nom de module de la bibliothèque standard ou installé (`modules_connus.json`), un nom importé d'un module de la bibliothèque
  standard (`from os.path import join`), l'attribut d'un objet que les imports du fichier d'après résolvent dans la bibliothèque standard
  ou les natifs (`logging.getLogger`, `"x".join`), le mot-clé d'un appel d'une fonction de la bibliothèque standard
  (`open(…, encoding=…)`) — par introspection (`dir`, `inspect.signature`) dans l'interpréteur du `.venv` ;
- (c) la copie d'un nœud de même forme : un sous-arbre composé du fichier d'après qui contient la valeur, de même forme (mêmes types,
  mêmes attributs non textuels, mêmes rôles, rang compris, à toute profondeur) qu'un sous-arbre déjà écrit, avec au plus 2 feuilles de
  texte différentes, la valeur n'étant pas l'une d'elles ; trois niveaux : (c1) le fichier d'avant, (c2) un autre fichier du même dépôt
  (CommitPackFT : les fichiers d'avant des autres lignes du même dépôt ; Cortex : les `.py` de `poc/` au commit parent), (c3) tout
  CommitPackFT (les fichiers d'avant du partage, 38 148 lignes, sans la ligne elle-même, ni le même fichier du même dépôt, ni le même
  commit, ni un fichier dont le texte est le texte d'après) ;
- (d) un mot ou un morceau du message, à des frontières de mot (« 0.1.1 » dans « bump to 0.1.1 »), casse exacte (d1) ou non (d2) ;
- (e) un nom nouveau : la valeur est à un site de définition (cible d'affectation, `def`/`class`, paramètre, `as`, `self.x = …`) ;
- (f) le reste, irréductible, avec un sous-libellé qui dit ce que c'est.

Exemple (CommitPackFT n° 0) : `queue` (lecture, liée par le `for` neuf) → (a2) ; `maybe_declare` (lecture, non liée) → (c) si un
appel `maybe_declare(x, y.z)` existe ailleurs, sinon (f) ; `queue` (cible du `for`) → (e).

Lancement : `cd poc && ../poc/lancer.sh ../.venv/bin/python -m mesures.couverture_code --ouvriers 6` ; sorties dans
`data/mesures/couverture_code.*`.
"""

from __future__ import annotations

import argparse
import builtins
import contextlib
import difflib
import hashlib
import importlib
import inspect
import io
import json
import re
import subprocess
import sys
import time
import tokenize
import warnings
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_python.differences import Arbre, apparier, arbre_du_fichier, operations  # noqa: E402

MESURES = RACINE_POC / "data" / "mesures"
JEUX_CODE = RACINE_POC / "data" / "jeux" / "code"
DONNEES_COMMITPACKFT = JEUX_CODE / "commitpackft" / "data.jsonl"
PARTAGE_COMMITPACKFT = RACINE_POC / "data" / "jeux" / "temoin" / "partage-commitpackft-20261101.json"
GRAINE = 20261101

CLES_TEXTE = ("alias", "lie", "module", "nom", "nom_cherché", "nom_neuf", "texte")      # les feuilles de texte (code_texte.CLES_TEXTE_LIBRE)
FEUILLES_MAX = 12                     # un sous-arbre de plus de 12 feuilles n'est pas cherché comme source de copie
CHANGEMENTS_MAX = 2
IDENTIFIANT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MODULE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
CONTEXTES_DE_DEFINITION = {"écriture", "définition", "paramètre", "capture"}
TYPES_FONCTION = {"fonction", "lambda", "compréhension"}
NATIFS = frozenset(dir(builtins))
TYPES_NATIFS = {"str": str, "bytes": bytes, "int": int, "float": float, "list": list, "dict": dict, "set": set, "tuple": tuple}
METHODES_NATIVES = frozenset(n for t in (str, bytes, int, float, list, dict, set, tuple, object) for n in dir(t))
SANS_IMPORT = {"antigravity", "this", "__hello__", "__phello__", "idlelib", "turtledemo", "turtle", "tkinter", "ensurepip", "venv",
               "sitecustomize", "usercustomize", "pydoc_data", "lib2to3", "test", "xxsubtype"}
CATEGORIES = ("a1", "a2", "b", "c1", "c2", "c3", "d1", "d2", "e", "f")


# ═══════════════════════════════ les modules connus et l'introspection ═══════════════════════════════

_MODULES: dict | None = None
_OBJETS: dict[str, object] = {}
_DIR: dict[str, frozenset | None] = {}
_PARAMS: dict[str, frozenset | None] = {}


def modules_connus() -> dict[str, frozenset]:
    """« bibliothèque standard » et « installés » de `code_python/modules_connus.json` (noms de premier niveau)."""
    global _MODULES
    if _MODULES is None:
        d = json.loads((RACINE_POC / "code_python" / "modules_connus.json").read_text(encoding="utf-8"))
        _MODULES = {k: frozenset(d[k] if isinstance(d[k], list) else eval(d[k])) for k in ("bibliothèque standard", "installés")}  # noqa: S307
    return _MODULES


def objet_natif(chemin: str):
    """L'objet Python désigné par un chemin pointé de la bibliothèque standard ou des natifs (`os.path.join`, `builtins.str`), importé
    dans ce processus ; rien si le premier nom n'est pas de la bibliothèque standard ou si le chemin ne se résout pas.

    Exemple : `objet_natif("logging.getLogger")` → la fonction ; `objet_natif("django.db")` → None (tiers).
    """
    if chemin in _OBJETS:
        return _OBJETS[chemin]
    parts = chemin.split(".")
    objet = None
    if parts[0] == "builtins" or (parts[0] in modules_connus()["bibliothèque standard"] and parts[0] not in SANS_IMPORT):
        for k in range(len(parts), 0, -1):
            try:
                with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    warnings.simplefilter("ignore")
                    o = importlib.import_module(".".join(parts[:k]))
            except BaseException:  # noqa: BLE001 — un module qui ne s'importe pas ici (plateforme, dépendance)
                continue
            try:
                for p in parts[k:]:
                    o = getattr(o, p)
                objet = o
            except AttributeError:
                objet = None
            break
    _OBJETS[chemin] = objet
    return objet


def attributs_natifs(chemin: str) -> frozenset | None:
    """`dir()` de l'objet natif (plus les sous-modules d'un paquet) ; rien s'il ne se résout pas."""
    if chemin not in _DIR:
        o = objet_natif(chemin)
        if o is None:
            _DIR[chemin] = None
        else:
            noms = set(dir(o))
            if hasattr(o, "__path__"):
                import pkgutil
                with contextlib.suppress(Exception):
                    noms |= {m.name for m in pkgutil.iter_modules(o.__path__)}
            _DIR[chemin] = frozenset(noms)
    return _DIR[chemin]


def parametres_natifs(chemin: str) -> frozenset | None:
    """Les noms des paramètres d'une fonction ou d'une classe native (`inspect.signature`) ; rien si inconnue."""
    if chemin not in _PARAMS:
        o = objet_natif(chemin)
        try:
            _PARAMS[chemin] = frozenset(inspect.signature(o).parameters) if o is not None and callable(o) else None
        except (TypeError, ValueError):
            _PARAMS[chemin] = None
    return _PARAMS[chemin]


def module_connu(chemin: str) -> bool:
    """Un nom de module (pointé) de la bibliothèque standard qui se résout, ou d'un paquet installé (premier nom)."""
    if not MODULE.match(chemin):
        return False
    premier = chemin.split(".")[0]
    if premier in modules_connus()["installés"]:
        return True
    return premier in modules_connus()["bibliothèque standard"] and (premier in SANS_IMPORT or objet_natif(chemin) is not None)


# ═══════════════════════════════ les formes (pour la copie) ═══════════════════════════════

def feuilles_du_noeud(arbre: Arbre, n: int) -> list[tuple[str, str]]:
    a = arbre.noeuds[n].attributs
    return [(k, str(a[k])) for k in CLES_TEXTE if k in a]


def formes(arbre: Arbre) -> dict[int, tuple[str, int]]:
    """Pour chaque nœud qui n'est pas un calque : (empreinte de sa forme, nombre de feuilles de texte). La forme : le type, les attributs
    non textuels, et pour chaque partie son rôle (rang compris) et la forme de l'enfant ; un calque enfant (lambda, compréhension) compte
    pour son seul type. Deux sous-arbres de même empreinte ne diffèrent que par leurs feuilles de texte."""
    sortie: dict[int, tuple[str, int]] = {}
    for n in reversed(arbre.prefixe):
        noeud = arbre.noeuds[n]
        if noeud.est_calque:
            sortie[n] = ("calque:" + noeud.type, 0)
            continue
        attrs = tuple(sorted((k, repr(v)) for k, v in noeud.attributs.items() if k not in CLES_TEXTE))
        enfants = []
        total = len(feuilles_du_noeud(arbre, n))
        for role, e in noeud.parties:
            f, k = sortie[e]
            enfants.append((role, f))
            total += k
        h = hashlib.blake2b(repr((noeud.type, attrs, tuple(enfants))).encode(), digest_size=8).hexdigest()
        sortie[n] = (h, total)
    return sortie


def feuilles(arbre: Arbre, n: int) -> list[tuple[int, str, str]]:
    """Les feuilles de texte d'un sous-arbre, en ordre préfixe, sans entrer dans les calques : (nœud, clé, valeur)."""
    sortie = []
    pile = [n]
    while pile:
        x = pile.pop()
        noeud = arbre.noeuds[x]
        if noeud.est_calque and x != n:
            continue
        sortie.extend((x, k, v) for k, v in feuilles_du_noeud(arbre, x))
        pile.extend(e for _, e in reversed(noeud.parties))
    return sortie


def forme_a_un_niveau(arbre: Arbre, n: int) -> tuple[str, tuple]:
    """La forme d'un nœud à un niveau (celle de `pilote.code_texte.formes_copiables`) : type, attributs non textuels, rôles des parties
    (rang compris) ; et son vecteur : ses propres feuilles de texte puis l'empreinte complète de chaque enfant (`Noeud.hachage`, qui
    inclut les textes). Copier ce nœud en changeant un enfant compte un changement. Exemple : `long_description=readme + x` se copie de
    `long_description=open(f).read()` à 1 changement (l'enfant `valeur`)."""
    noeud = arbre.noeuds[n]
    attrs = tuple(sorted((k, repr(v)) for k, v in noeud.attributs.items() if k not in CLES_TEXTE))
    forme = "1:" + hashlib.blake2b(repr((noeud.type, attrs, tuple(r for r, _ in noeud.parties))).encode(), digest_size=8).hexdigest()
    vecteur = tuple(v for _, v in feuilles_du_noeud(arbre, n)) + tuple("#" + arbre.noeuds[e].hachage for _, e in noeud.parties)
    return forme, vecteur


def sources_de_copie(arbre: Arbre, f: dict, a: int, cle: str) -> list[tuple[str, tuple, int]]:
    """Les sources possibles d'une copie qui écrirait la feuille (a, clé) : (1) le nœud a lui-même à un niveau (s'il a des parties) ;
    (2) les sous-arbres composés qui contiennent la feuille, du nœud jusqu'au calque, à toute profondeur, au plus FEUILLES_MAX feuilles.
    Chacune : (forme, vecteur des valeurs, rang de la feuille)."""
    sortie = []
    if arbre.noeuds[a].parties and not arbre.noeuds[a].est_calque:
        forme, vecteur = forme_a_un_niveau(arbre, a)
        rang = next((i for i, (k, _) in enumerate(feuilles_du_noeud(arbre, a)) if k == cle), None)
        if rang is not None:
            sortie.append((forme, vecteur, rang))
    x = a
    while x is not None and not arbre.noeuds[x].est_calque:
        forme, k = f[x]
        if k > FEUILLES_MAX:
            break
        if arbre.noeuds[x].parties:
            fs = feuilles(arbre, x)
            rang = next((i for i, (n, c, _) in enumerate(fs) if n == a and c == cle), None)
            if rang is not None:
                sortie.append((forme, tuple(v for _, _, v in fs), rang))
        x = arbre.noeuds[x].parent
    return sortie


class IndexDeCopie:
    """Les requêtes de copie, rangées par (forme, rang, valeur) ; `chercher(arbre)` rend les requêtes couvertes par un nœud de cet
    arbre de même forme dont le vecteur diffère d'au plus CHANGEMENTS_MAX places, la valeur cherchée étant à sa place : {requête:
    ancrée} (ancrée : au moins une autre place égale que la valeur — un sous-arbre de 2 feuilles dont une seule est égale ne l'est pas)."""

    def __init__(self):
        self.par_cle: dict[tuple, list[tuple[int, tuple]]] = defaultdict(list)
        self.formes: set[str] = set()

    def ajouter(self, requete: int, forme: str, valeurs: tuple, rang: int) -> None:
        self.par_cle[(forme, rang, valeurs[rang])].append((requete, valeurs))
        self.formes.add(forme)

    def _comparer(self, forme: str, vals: tuple, trouve: dict[int, bool]) -> None:
        for rang, v in enumerate(vals):
            for requete, voulues in self.par_cle.get((forme, rang, v), ()):
                if len(voulues) != len(vals):
                    continue
                egales = sum(1 for x, y in zip(vals, voulues) if x == y)
                if len(vals) - egales <= CHANGEMENTS_MAX:
                    ancree = egales >= 2
                    if ancree or requete not in trouve:
                        trouve[requete] = trouve.get(requete, False) or ancree

    def chercher(self, arbre: Arbre, f: dict | None = None) -> dict[int, bool]:
        f = f or formes(arbre)
        trouve: dict[int, bool] = {}
        for n, (forme, k) in f.items():
            if not arbre.noeuds[n].parties or arbre.noeuds[n].est_calque:
                continue
            if forme in self.formes and 0 < k <= FEUILLES_MAX:
                self._comparer(forme, tuple(v for _, _, v in feuilles(arbre, n)), trouve)
            forme1, vecteur = forme_a_un_niveau(arbre, n)
            if forme1 in self.formes:
                self._comparer(forme1, vecteur, trouve)
        return trouve


# ═══════════════════════════════ la portée et les liaisons ═══════════════════════════════

class Liaisons:
    """Ce qu'un arbre lie : les noms liés par calque, les membres de chaque classe, les paramètres des fonctions par nom, les imports
    (nom local → chemin pointé), les identifiants et littéraux du texte."""

    def __init__(self, arbre: Arbre):
        self.arbre = arbre
        self.par_calque: dict[int, set[str]] = defaultdict(set)
        self.globales: set[str] = set()
        self.membres: dict[int, set[str]] = defaultdict(set)
        self.parametres: dict[str, set[str]] = defaultdict(set)
        self.imports: dict[str, str] = {}
        noeuds = arbre.noeuds
        for n in arbre.prefixe:
            x = noeuds[n]
            if x.type == "nom" and x.calque is not None:
                ctx = x.attributs.get("contexte")
                if ctx in CONTEXTES_DE_DEFINITION or ctx == "importation":
                    self.par_calque[x.calque].add(x.attributs.get("nom", ""))
                elif ctx == "déclaration":
                    self.globales.add(x.attributs.get("nom", ""))
            elif x.est_calque and x.type in ("fonction", "classe") and x.calque is not None:
                self.par_calque[x.calque].add(x.attributs.get("nom", ""))
                if x.type == "fonction":
                    for role, e in x.parties:
                        if noeuds[e].type == "paramètre":
                            self.parametres[x.attributs.get("nom", "")].add(noeuds[e].attributs.get("nom", ""))
            elif x.type == "attribut" and x.attributs.get("contexte") == "écriture":
                objet = dict(x.parties).get("objet")
                if objet is not None and noeuds[objet].type == "nom" and noeuds[objet].attributs.get("nom") in ("self", "cls"):
                    k = self.classe_englobante(x.calque)
                    if k is not None:
                        self.membres[k].add(x.attributs.get("nom", ""))
            elif x.type == "import":
                for _, e in x.parties:
                    ni = noeuds[e].attributs
                    nom = ni.get("nom", "")
                    if ni.get("alias"):
                        self.imports[ni["alias"]] = nom
                    else:
                        self.imports[nom.split(".")[0]] = nom.split(".")[0]
            elif x.type == "import_depuis" and not x.attributs.get("niveau") and x.attributs.get("module"):
                for _, e in x.parties:
                    ni = noeuds[e].attributs
                    if ni.get("nom") and ni["nom"] != "*":
                        self.imports[ni.get("alias") or ni["nom"]] = f"{x.attributs['module']}.{ni['nom']}"
        self.par_calque[arbre.racine] |= self.globales
        for k, noms in list(self.par_calque.items()):
            if k in noeuds and noeuds[k].type == "classe":
                self.membres[k] |= noms
        self.identifiants, self.litteraux = set(), set()
        try:
            for t in tokenize.generate_tokens(io.StringIO(arbre.texte).readline):
                if t.type == tokenize.NAME:
                    self.identifiants.add(t.string)
                elif t.type in (tokenize.NUMBER, tokenize.STRING):
                    self.litteraux.add(t.string)
        except (tokenize.TokenError, SyntaxError, IndentationError):
            pass
        self.lies = set().union(*self.par_calque.values()) if self.par_calque else set()

    def classe_englobante(self, calque: int | None) -> int | None:
        noeuds = self.arbre.noeuds
        while calque is not None and calque in noeuds:
            if noeuds[calque].type == "classe":
                return calque
            calque = noeuds[calque].calque
        return None


def chaine_de_calques(arbre: Arbre, calque: int | None) -> list[int]:
    """Le calque du site et ses englobants, du plus proche au fichier."""
    sortie = []
    while calque is not None and calque in arbre.noeuds:
        sortie.append(calque)
        if calque == arbre.racine:
            break
        calque = arbre.noeuds[calque].calque
    return sortie


def visibles(apres: Arbre, calque_site: int | None, liaisons: Liaisons, correspondance: dict[int, int] | None) -> set[str]:
    """Les noms visibles au site (le calque d'après `calque_site`), lus dans les liaisons d'un arbre : celles de l'arbre d'après
    (`correspondance` None) ou de l'arbre d'avant (les calques d'après ramenés à leurs partenaires ; un calque neuf ne lie rien). Règle
    de Python : le calque du site, puis les fonctions englobantes (pas les classes), puis le fichier, puis les natifs."""
    sortie = set(NATIFS)
    for i, c in enumerate(chaine_de_calques(apres, calque_site)):
        type_ = apres.noeuds[c].type
        if i > 0 and type_ == "classe":
            continue
        cible = c if correspondance is None else correspondance.get(c)
        if cible is not None:
            sortie |= liaisons.par_calque.get(cible, set())
    return sortie


# ═══════════════════════════════ les valeurs neuves, situées ═══════════════════════════════

def valeurs_situees(avant: Arbre, apres: Arbre, paires: dict[int, int]) -> list[dict]:
    """Les valeurs neuves (la définition et l'ordre de `pilote.code_texte.valeurs_neuves`), chacune avec son nœud d'après."""
    ops = operations(avant, apres, paires, {k: k for k in avant.noeuds})
    inverse = {b: a for a, b in paires.items()}
    sortie = []
    for o in ops:
        if o["op"] == "créer":
            for k, v in (o.get("attributs") or {}).items():
                if k in CLES_TEXTE and isinstance(v, str):
                    sortie.append({"clé": k, "type": o["type"], "valeur": v, "nœud": o["_après"]})
        elif o["op"] == "créer_calque":
            if not o["nom"].startswith("<"):
                sortie.append({"clé": "nom", "type": o["type"], "valeur": o["nom"], "nœud": o["_après"]})
        elif o["op"] == "renommer":
            sortie.append({"clé": "nom_neuf", "type": "nom", "valeur": o["nom"], "nœud": o["_après"]})
        elif o["op"] == "renommer_calque":
            sortie.append({"clé": "nom", "type": "calque", "valeur": o["nom"], "nœud": inverse.get(o["calque"])})
    return sortie


def sorte_de_valeur(apres: Arbre, v: dict) -> str:
    """Ce que la valeur est dans le code : référence, définition, attribut, mot-clé, module, nom importé, littéral (nombre, chaîne,
    constante), commentaire, mise en forme."""
    n = apres.noeuds.get(v["nœud"])
    if n is None:
        return "définition"
    t, cle, a = n.type, v["clé"], n.attributs
    parent = apres.noeuds.get(n.parent) if n.parent is not None else None
    if n.est_calque or v["type"] == "calque":
        return "définition"
    if t in ("commentaire", "commentaire_de_fin"):
        return "commentaire"
    if t == "ligne_vide":
        return "mise en forme"
    if t == "littéral":
        sorte = a.get("sorte")
        if sorte in ("bool", "NoneType", "Ellipsis"):
            return "constante"
        if sorte in ("int", "float", "complex"):
            return "nombre"
        if parent is not None and parent.type == "instruction_expression":
            return "chaîne isolée"
        return "chaîne"
    if cle == "module":
        return "module"
    if t == "nom_importé":
        if cle == "alias":
            return "définition"
        return "module" if parent is not None and parent.type == "import" else "nom importé"
    if t == "nom":
        ctx = a.get("contexte")
        if ctx == "importation":
            pi = parent.attributs if parent is not None else {}
            if pi.get("alias"):
                return "définition"
            gp = apres.noeuds.get(parent.parent) if parent is not None and parent.parent is not None else None
            return "module" if gp is not None and gp.type == "import" else "nom importé"
        return "définition" if ctx in CONTEXTES_DE_DEFINITION else "référence"
    if t == "paramètre":
        return "définition"
    if t == "attribut":
        return "définition" if a.get("contexte") == "écriture" else "attribut"
    if t == "argument_nommé":
        return "mot-clé"
    return "autre"


class Contexte:
    """Tout ce qu'il faut pour classer les valeurs d'un fichier : les deux arbres, l'appariement, les liaisons, le message."""

    def __init__(self, paquet: dict):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.avant, _ = arbre_du_fichier(paquet["chemin"], paquet["avant"])
            self.apres, _ = arbre_du_fichier(paquet["chemin"], paquet["apres"])
        self.paires = apparier(self.avant, self.apres)
        self.lav = Liaisons(self.avant)
        self.lap = Liaisons(self.apres)
        self.message = paquet.get("message") or ""
        self._vis: dict = {}

    def vis(self, calque: int | None, cote: str) -> set[str]:
        cle = (calque, cote)
        if cle not in self._vis:
            if cote == "avant":
                self._vis[cle] = visibles(self.apres, calque, self.lav, self.paires)
            else:
                self._vis[cle] = visibles(self.apres, calque, self.lap, None)
        return self._vis[cle]

    def membres(self, calque: int | None, cote: str) -> set[str]:
        k = self.lap.classe_englobante(calque)
        if k is None:
            return set()
        if cote == "après":
            return self.lap.membres.get(k, set())
        b = self.paires.get(k)
        return self.lav.membres.get(b, set()) if b is not None else set()

    def chemin_de(self, n: int | None, profondeur: int = 0) -> str | None:
        """Le chemin pointé d'une expression d'après résolue par les imports du fichier d'après ou les natifs (`logging.getLogger`,
        `builtins.str` pour un littéral chaîne) ; rien sinon."""
        if n is None or profondeur > 8:
            return None
        x = self.apres.noeuds[n]
        if x.type == "nom":
            nom = x.attributs.get("nom", "")
            if nom in self.lap.imports:
                return self.lap.imports[nom]
            if nom in NATIFS and nom not in self.lap.lies:
                return f"builtins.{nom}"
            return None
        if x.type == "attribut":
            base = self.chemin_de(dict(x.parties).get("objet"), profondeur + 1)
            return f"{base}.{x.attributs.get('nom')}" if base else None
        if x.type == "littéral":
            t = {"str": "str", "bytes": "bytes", "int": "int", "float": "float"}.get(x.attributs.get("sorte"))
            return f"builtins.{t}" if t else None
        if x.type == "chaîne_formatée":
            return "builtins.str"
        if x.type in ("liste", "dictionnaire", "ensemble", "n_uplet"):
            return "builtins." + {"liste": "list", "dictionnaire": "dict", "ensemble": "set", "n_uplet": "tuple"}[x.type]
        return None

    def classer_sans_copie(self, v: dict) -> tuple[str | None, str, str, str]:
        """(catégorie parmi a1 / a2 / b, ou rien ; catégorie de repli parmi d1 / d2 / e / f ; sorte ; sous-libellé de f)."""
        sorte = sorte_de_valeur(self.apres, v)
        n = self.apres.noeuds.get(v["nœud"])
        valeur = v["valeur"]
        calque = None if n is None else n.calque          # un calque neuf (`def g`) : son nom est lié dans le calque englobant
        cat = None
        objet = dict(n.parties).get("objet") if n is not None and n.type == "attribut" else None
        sur_self = (objet is not None and self.apres.noeuds[objet].type == "nom"
                    and self.apres.noeuds[objet].attributs.get("nom") in ("self", "cls"))
        appelee = None
        if sorte == "mot-clé" and n.parent is not None and self.apres.noeuds[n.parent].type == "appel":
            appelee = dict(self.apres.noeuds[n.parent].parties).get("fonction")
        if sorte in ("référence", "définition", "module", "nom importé") and IDENTIFIANT.match(valeur) and not (n is not None and n.type == "attribut"):
            if valeur in self.vis(calque, "avant"):
                cat = "a1"
        elif sorte == "constante":
            cat = "a1"
        elif (sorte == "attribut" or (sorte == "définition" and n is not None and n.type == "attribut")) and sur_self:
            if valeur in self.membres(calque, "avant"):
                cat = "a1"
        elif sorte == "mot-clé" and appelee is not None:
            nom_appele = self.apres.noeuds[appelee].attributs.get("nom")
            if nom_appele and valeur in self.lav.parametres.get(nom_appele, set()):
                cat = "a1"
        if cat is None and sorte in ("référence", "attribut", "mot-clé"):
            if sorte == "référence" and valeur in self.vis(calque, "après"):
                cat = "a2"
            elif sorte == "attribut" and sur_self and valeur in self.membres(calque, "après"):
                cat = "a2"
            elif sorte == "mot-clé" and appelee is not None:
                nom_appele = self.apres.noeuds[appelee].attributs.get("nom")
                if nom_appele and valeur in self.lap.parametres.get(nom_appele, set()):
                    cat = "a2"
        if cat is None:
            if sorte == "module" and module_connu(valeur):
                cat = "b"
            elif sorte == "nom importé":
                module = self._module_de_l_import(n)
                if module and valeur in (attributs_natifs(module) or frozenset()):
                    cat = "b"
            elif sorte in ("attribut", "définition") and n is not None and n.type == "attribut" and objet is not None:
                base = self.chemin_de(objet)
                if base and (attributs_natifs(base) or frozenset()) and valeur in attributs_natifs(base):
                    cat = "b"
            elif sorte == "mot-clé" and appelee is not None:
                base = self.chemin_de(appelee)
                if base and valeur in (parametres_natifs(base) or frozenset()):
                    cat = "b"
        # le repli, quand la copie ne couvre pas : message, nom nouveau, irréductible
        coeur = noyau(valeur, sorte)
        if coeur and re.search(r"(?<![A-Za-z0-9_])" + re.escape(coeur) + r"(?![A-Za-z0-9_])", self.message):
            repli = "d1"
        elif coeur and re.search(r"(?<![A-Za-z0-9_])" + re.escape(coeur) + r"(?![A-Za-z0-9_])", self.message, re.IGNORECASE):
            repli = "d2"
        elif sorte == "définition":
            repli = "e"
        else:
            repli = "f"
        sous = self.sous_libelle(v, sorte, objet)
        return cat, repli, sorte, sous

    def _module_de_l_import(self, n) -> str | None:
        x = n
        while x is not None and x.type not in ("import_depuis", "import"):
            x = self.apres.noeuds.get(x.parent) if x.parent is not None else None
        if x is None or x.type != "import_depuis" or x.attributs.get("niveau"):
            return None
        return x.attributs.get("module")

    def sous_libelle(self, v: dict, sorte: str, objet) -> str:
        """Ce qu'est une valeur restée en (f) : le libellé le plus précis qui s'applique."""
        valeur = v["valeur"]
        if sorte == "commentaire":
            return "commentaire"
        if sorte == "chaîne isolée":
            return "docstring ou chaîne isolée"
        if sorte == "mise en forme":
            return "mise en forme"
        if sorte == "attribut" and objet is not None:
            base = self.chemin_de(objet)
            if base and not base.startswith("builtins") and objet_natif(base) is None:
                premier = base.split(".")[0]
                return "attribut d'un module tiers installé" if premier in modules_connus()["installés"] else "attribut d'un module tiers ou local"
            if valeur in METHODES_NATIVES:
                return "méthode d'un type natif (type de l'objet non résolu)"
        if sorte in ("module", "nom importé"):
            return "module ou nom importé tiers / local"
        if valeur in self.lav.identifiants or valeur in self.lav.litteraux:
            return "identifiant ou littéral du fichier d'avant, hors portée"
        if sorte in ("chaîne", "nombre") and difflib.get_close_matches(valeur, self.lav.litteraux, n=1, cutoff=0.6):
            return "littéral voisin d'un littéral du fichier d'avant (édition)"
        if sorte == "nombre":
            return "nombre"
        if sorte == "chaîne":
            return "chaîne"
        if sorte == "attribut":
            return "attribut d'un objet de type inconnu"
        if sorte == "mot-clé":
            return "mot-clé d'une fonction inconnue"
        return "autre identifiant"


def noyau(valeur: str, sorte: str) -> str:
    """Ce qu'on cherche dans le message : le corps d'une chaîne (sans préfixe ni guillemets), le texte d'un commentaire sans `#`, la
    valeur telle quelle sinon. Exemple : `'0.1.1'` → `0.1.1` ; `# fix the bug` → `fix the bug`."""
    v = valeur
    if sorte in ("chaîne", "chaîne isolée"):
        m = re.match(r"^[rRbBuUfF]{0,2}('''|\"\"\"|'|\")(.*)\1$", v, re.S)
        if m:
            v = m.group(2)
    elif sorte == "commentaire":
        v = v.lstrip("#").strip()
    return v.strip()


# ═══════════════════════════════ un fichier ═══════════════════════════════

def analyser_fichier(paquet: dict) -> dict | None:
    """Les valeurs neuves d'un fichier classées sans copie (a1 / a2 / b, repli d / e / f), la copie depuis le fichier d'avant (c1), et
    les requêtes de copie pour le corpus (les valeurs qui ne sont ni en a ni en b). Rien si un des deux textes ne s'analyse pas."""
    try:
        ctx = Contexte(paquet)
    except (SyntaxError, ValueError, RecursionError):
        return None
    f_apres = formes(ctx.apres)
    index = IndexDeCopie()
    valeurs = []
    requetes: list[tuple] = []
    for k, v in enumerate(valeurs_situees(ctx.avant, ctx.apres, ctx.paires)):
        cat, repli, sorte, sous = ctx.classer_sans_copie(v)
        enreg = {"valeur": v["valeur"], "clé": v["clé"], "type": v["type"], "sorte": sorte, "cat": cat, "repli": repli, "sous": sous,
                 "c": None, "c_ancrée": None}
        if cat is None and v["nœud"] in ctx.apres.noeuds:
            for forme, vals, rang in sources_de_copie(ctx.apres, f_apres, v["nœud"], v["clé"]):
                index.ajouter(k, forme, vals, rang)
                requetes.append((k, forme, vals, rang))
        valeurs.append(enreg)
    for k, ancree in index.chercher(ctx.avant).items():
        valeurs[k]["c"] = 1
        if ancree:
            valeurs[k]["c_ancrée"] = 1
    requetes = [r for r in requetes if valeurs[r[0]]["c"] is None or valeurs[r[0]]["c_ancrée"] is None]
    return {"valeurs": valeurs, "requêtes": requetes}


# ═══════════════════════════════ les jeux ═══════════════════════════════

def tirage(numero: int) -> str:
    return hashlib.sha256(f"{GRAINE}:{numero}".encode()).hexdigest()


def lignes_commitpackft(numeros: set[int] | None = None) -> dict[int, dict]:
    """numéro → la ligne de `commitpackft/data.jsonl` (texte d'avant, d'après, dépôt, chemin, commit), pour les numéros demandés."""
    sortie = {}
    with DONNEES_COMMITPACKFT.open(encoding="utf-8") as f:
        for k, ligne in enumerate(f):
            if numeros is None or k in numeros:
                sortie[k] = json.loads(ligne)
    return sortie


def paquets_commitpackft(split: str, nombre: int | None = None) -> list[dict]:
    """Les fichiers d'un côté du partage du témoin (ceux de `pilote.code_commits.paquets_de_commitpackft` : analysables, au moins une
    opération) ; `nombre` : les premiers dans l'ordre du hachage (graine 20261101)."""
    from pilote.code_commits import paquets_de_commitpackft
    paquets = paquets_de_commitpackft({split})
    if nombre is not None:
        paquets = sorted(paquets, key=lambda p: tirage(p["numero"]))[:nombre]
    return paquets


def paquets_cortex() -> list[dict]:
    """Les fichiers `M` des 100 commits de Cortex (partage du témoin, dev + test)."""
    from pilote.code_commits import paquets_de_cortex
    return paquets_de_cortex({"dev", "test"})


# ═══════════════════════════════ le corpus (c2, c3) ═══════════════════════════════

_CORPUS: dict = {}          # posé avant de lancer les ouvriers (fork) : l'index, les requêtes, les fichiers, le corpus, les blobs


def lignes_ajoutees(avant: str, apres: str) -> frozenset[str]:
    """Les lignes d'après absentes de l'avant, sans les blancs autour, d'au moins 8 caractères (pour reconnaître une autre version du
    même fichier dans le corpus)."""
    deja = {l.strip() for l in avant.splitlines()}
    return frozenset(x for x in (l.strip() for l in apres.splitlines()) if len(x) >= 8 and x not in deja)


def niveau_de_copie(source, fichier: dict, lignes_source=None) -> int | None:
    """Le niveau (2 : même dépôt ; 3 : tout CommitPackFT) qu'une source du corpus donne à une requête du fichier, ou rien si la source
    est interdite : la ligne elle-même, le même commit, un texte égal au texte d'après, ou **une autre version du même fichier** — même
    nom de fichier dans un dépôt de la même famille (le champ `repos` de CommitPackFT liste les copies d'un dépôt : `bufferapp/buffer-python`
    et `vtemian/buffpy`), ou un fichier qui contient au moins la moitié des lignes ajoutées par le commit (au moins 2). `lignes_source` :
    une fonction qui rend l'ensemble des lignes de la source (calculé à la demande)."""
    if isinstance(source, str):                     # un blob de Cortex : c2 s'il est au parent du commit, hors du fichier lui-même
        if fichier.get("source") != "git":
            return None
        return 2 if any(sha == fichier["sha"] and chemin != fichier["chemin"] for sha, chemin in _CORPUS["blobs"][source[5:]]) else None
    m = _CORPUS["corpus"][source]
    if fichier.get("source") == "git":
        return 3
    if source == fichier.get("numero") or m["h"] == fichier["h_après"] or m["commit"] == fichier["sha"]:
        return None
    meme_depot = bool(m["famille"] & fichier["famille"])
    if meme_depot and m["base"] == fichier["base"]:
        return None
    ajoutees = fichier["ajoutées"]
    if len(ajoutees) >= 2 and lignes_source is not None and 2 * len(ajoutees & lignes_source()) >= len(ajoutees):
        return None
    return 2 if meme_depot else 3


def _scanner(taches: list[tuple]) -> dict[int, tuple]:
    """Dans un ouvrier : chaque source (identifiant, chemin, texte) analysée et cherchée dans l'index ; rend, par requête couverte, le
    meilleur niveau (non ancré, ancré)."""
    index, requetes, fichiers = _CORPUS["index"], _CORPUS["requêtes"], _CORPUS["fichiers"]
    meilleur: dict[int, list] = {}
    for ident, chemin, texte in taches:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                arbre, _ = arbre_du_fichier(chemin, texte)
        except Exception:  # noqa: BLE001 — un fichier du corpus qui ne s'analyse pas est sauté
            continue
        cache: list = []

        def lignes_source(texte=texte, cache=cache):
            if not cache:
                cache.append({l.strip() for l in texte.splitlines()})
            return cache[0]
        verdicts: dict[int, int | None] = {}
        for q, ancree in index.chercher(arbre).items():
            i = requetes[q][0]
            if i not in verdicts:
                verdicts[i] = niveau_de_copie(ident, fichiers[i], lignes_source)
            niveau = verdicts[i]
            if niveau is None:
                continue
            b = meilleur.setdefault(q, [None, None])
            if b[0] is None or niveau < b[0]:
                b[0] = niveau
            if ancree and (b[1] is None or niveau < b[1]):
                b[1] = niveau
    return {q: tuple(b) for q, b in meilleur.items()}


def blobs_de_cortex(paquets: list[dict]) -> tuple[dict[str, str], dict[str, set[tuple[str, str]]]]:
    """Les `.py` de `poc/` (hors `poc/data`) au commit parent de chaque commit de Cortex : blob → texte, et blob → {(sha, chemin)}."""
    depot = RACINE_POC.parent
    shas = {p["sha"] for p in paquets}
    parents = {}
    for ligne in (JEUX_CODE / "modifications_git.jsonl").open(encoding="utf-8"):
        c = json.loads(ligne)
        if c["sha"] in shas:
            parents[c["sha"]] = c["parent"]
    textes, ou = {}, defaultdict(set)
    for sha, parent in parents.items():
        sortie = subprocess.run(["git", "ls-tree", "-r", parent, "--", "poc"], cwd=depot, capture_output=True, text=True, check=True).stdout
        for ligne in sortie.splitlines():
            meta, chemin = ligne.split("\t", 1)
            if not chemin.endswith(".py") or chemin.startswith("poc/data/"):
                continue
            blob = meta.split()[2]
            ou[blob].add((sha, chemin))
            if blob not in textes:
                textes[blob] = subprocess.run(["git", "cat-file", "-p", blob], cwd=depot, capture_output=True, text=True,
                                              errors="replace").stdout
    return textes, ou


def mesurer(jeux: dict[str, list[dict]], ouvriers: int = 6, journal=print) -> dict[str, list[dict]]:
    """Le cœur de M1 : chaque fichier de chaque jeu analysé, puis le corpus parcouru une fois pour (c2) et (c3). Rend, par jeu, un
    enregistrement par fichier : méta, valeurs classées (avec `c` = 1, 2, 3 ou rien, et `c_ancrée`)."""
    import multiprocessing as mp
    debut = time.perf_counter()
    fichiers: list[dict] = []
    for nom, paquets in jeux.items():
        for p in paquets:
            fichiers.append({"jeu": nom, "paquet": p})
    with mp.get_context("fork").Pool(ouvriers) as pool:
        resultats = pool.map(analyser_fichier, [f["paquet"] for f in fichiers], chunksize=8)
    journal(f"fichiers analysés : {len(fichiers)} en {time.perf_counter() - debut:.0f} s")
    # les requêtes de copie, numérotées globalement
    index = IndexDeCopie()
    meta_requetes: list[tuple[int, int]] = []
    for i, (f, r) in enumerate(zip(fichiers, resultats)):
        f["résultat"] = r
        if r is None:
            continue
        for k, forme, vals, rang in r["requêtes"]:
            index.ajouter(len(meta_requetes), forme, vals, rang)
            meta_requetes.append((i, k))
        r["requêtes"] = []
    journal(f"requêtes de copie : {len(meta_requetes)}, formes : {len(index.formes)}")
    # le corpus CommitPackFT (les fichiers d'avant du partage) et, pour Cortex, les .py de poc/ au commit parent
    partage = json.loads(PARTAGE_COMMITPACKFT.read_text(encoding="utf-8"))
    numeros = {n for s in ("train", "dev", "test") for n in partage[s]}
    lignes = lignes_commitpackft(numeros)
    corpus = {n: {"famille": frozenset(l["repos"].split(",")), "base": l["old_file"].rsplit("/", 1)[-1], "commit": l["commit"],
                  "h": hashlib.sha1(l["old_contents"].encode()).hexdigest()} for n, l in lignes.items()}
    taches = [(n, "poc/" + l["old_file"], l["old_contents"]) for n, l in sorted(lignes.items())]
    del lignes
    paquets_cortex_ = [f["paquet"] for f in fichiers if f["paquet"].get("source") == "git"]
    blobs, ou = blobs_de_cortex(paquets_cortex_) if paquets_cortex_ else ({}, {})
    taches += [(f"blob:{b}", "poc/x.py", t) for b, t in sorted(blobs.items())]
    infos = []
    for f in fichiers:
        p = f["paquet"]
        ligne = corpus.get(p.get("numero"), {})
        infos.append({"source": p.get("source"), "sha": p.get("sha"), "numero": p.get("numero"), "famille": ligne.get("famille", frozenset()),
                      "chemin": p["chemin"], "base": p["chemin"].rsplit("/", 1)[-1], "ajoutées": lignes_ajoutees(p["avant"], p["apres"]),
                      "h_après": hashlib.sha1(p["apres"].encode()).hexdigest()})
    _CORPUS.update({"index": index, "requêtes": meta_requetes, "fichiers": infos, "corpus": corpus, "blobs": ou})
    morceaux = [taches[i::ouvriers * 8] for i in range(ouvriers * 8)]
    with mp.get_context("fork").Pool(ouvriers) as pool:
        for part in pool.imap_unordered(_scanner, morceaux):
            for q, (niveau, niveau_ancre) in part.items():
                i, k = meta_requetes[q]
                v = fichiers[i]["résultat"]["valeurs"][k]
                if niveau is not None and (v["c"] is None or v["c"] > niveau):
                    v["c"] = niveau
                if niveau_ancre is not None and (v["c_ancrée"] is None or v["c_ancrée"] > niveau_ancre):
                    v["c_ancrée"] = niveau_ancre
    journal(f"corpus parcouru : {len(taches)} sources en {time.perf_counter() - debut:.0f} s")
    sortie: dict[str, list[dict]] = defaultdict(list)
    for f in fichiers:
        p = f["paquet"]
        sortie[f["jeu"]].append({"numero": p.get("numero"), "sha": p.get("sha"), "chemin": p["chemin"], "dépôt": p.get("depot"),
                                 "message": p.get("message"), "analysé": f["résultat"] is not None,
                                 "valeurs": f["résultat"]["valeurs"] if f["résultat"] else []})
    journal(f"fin : {time.perf_counter() - debut:.0f} s")
    return dict(sortie)


# ═══════════════════════════════ le classement final et le résumé ═══════════════════════════════

def categorie(v: dict, niveau_max: int = 3, ancree: bool = False) -> str:
    """La catégorie finale d'une valeur, la copie limitée aux niveaux ≤ `niveau_max` (1 : le fichier ; 2 : + le dépôt ; 3 : + tout
    CommitPackFT ; 0 : sans copie), ancrée ou non."""
    if v["cat"]:
        return v["cat"]
    c = v["c_ancrée"] if ancree else v["c"]
    if c is not None and c <= niveau_max:
        return f"c{c}"
    return v["repli"]


PROSE = {"commentaire", "chaîne isolée", "mise en forme"}
VOISIN = "littéral voisin d'un littéral du fichier d'avant (édition)"
HORS_PORTEE = "identifiant ou littéral du fichier d'avant, hors portée"


def couvert(cat: str) -> bool:
    return cat != "f"


def resumer(fichiers: list[dict], exemples_f: int = 10) -> dict:
    """La répartition (a1 … f) en nombre et en %, par sorte de valeur ; la part des fichiers entièrement couverts selon le niveau de copie ;
    les sous-libellés de (f) ; des exemples de (f) tirés par hachage."""
    analyses = [f for f in fichiers if f["analysé"]]
    valeurs = [v for f in analyses for v in f["valeurs"]]
    total = max(1, len(valeurs))
    rep = Counter(categorie(v) for v in valeurs)
    rep_ancree = Counter(categorie(v, ancree=True) for v in valeurs)
    par_sorte: dict[str, Counter] = defaultdict(Counter)
    for v in valeurs:
        par_sorte[v["sorte"]][categorie(v)] += 1
    fichiers_couverts = {}
    for nom, niveau, anc in (("sans copie", 0, False), ("copie c1", 1, False), ("copie c1-c2", 2, False), ("copie c1-c3", 3, False),
                             ("copie ancrée c1-c3", 3, True)):
        fichiers_couverts[nom] = sum(1 for f in analyses if all(couvert(categorie(v, niveau, anc)) for v in f["valeurs"]))
    sous = Counter(v["sous"] for v in valeurs if categorie(v) == "f")
    restes = sorted(((hashlib.sha256(f"{GRAINE}:{f.get('numero') or f.get('sha')}:{f['chemin']}:{i}".encode()).hexdigest(), f, v)
                     for f in analyses for i, v in enumerate(f["valeurs"]) if categorie(v) == "f"), key=lambda x: x[0])
    vus, ex = set(), []
    for _, f, v in restes:
        cle = (f.get("numero") or f.get("sha"), f["chemin"])
        if cle in vus:
            continue
        vus.add(cle)
        ex.append({"fichier": f"{f.get('dépôt') or 'Cortex'}:{f['chemin']}", "message": (f.get("message") or "")[:100],
                   "valeur": v["valeur"][:120], "sorte": v["sorte"], "sous-libellé": v["sous"]})
        if len(ex) >= exemples_f:
            break
    return {"fichiers": len(fichiers), "fichiers analysés": len(analyses), "valeurs neuves": len(valeurs),
            "répartition": {c: rep[c] for c in CATEGORIES},
            "répartition %": {c: round(100 * rep[c] / total, 1) for c in CATEGORIES},
            "(a)-(e) %": round(100 * (total - rep["f"]) / total, 1) if valeurs else 0.0,
            "(a)+(b)+(c)+(d) %": round(100 * (total - rep["f"] - rep["e"]) / total, 1) if valeurs else 0.0,
            "répartition, copie ancrée": {c: rep_ancree[c] for c in CATEGORIES},
            "(a)-(e) %, copie ancrée": round(100 * (total - rep_ancree["f"]) / total, 1) if valeurs else 0.0,
            "(a)-(e) % sans copie": round(100 * sum(1 for v in valeurs if couvert(categorie(v, 0))) / total, 1) if valeurs else 0.0,
            "(a)-(e) % copie c1 seule": round(100 * sum(1 for v in valeurs if couvert(categorie(v, 1))) / total, 1) if valeurs else 0.0,
            "(a)-(e) % copie c1-c2": round(100 * sum(1 for v in valeurs if couvert(categorie(v, 2))) / total, 1) if valeurs else 0.0,
            "(a)-(e) % hors prose (commentaires, docstrings, mise en forme)":
                round(100 * sum(1 for v in valeurs if v["sorte"] not in PROSE and couvert(categorie(v)))
                      / max(1, sum(1 for v in valeurs if v["sorte"] not in PROSE)), 1),
            "(a)-(e) % si l'édition d'un littéral voisin comptait":
                round(100 * sum(1 for v in valeurs if couvert(categorie(v)) or v["sous"] == VOISIN) / total, 1),
            "(a)-(e) % si un identifiant ou littéral de tout le fichier d'avant comptait":
                round(100 * sum(1 for v in valeurs if couvert(categorie(v)) or v["sous"] == HORS_PORTEE) / total, 1),
            "(a)-(e) % borne : hors prose, édition et tout le fichier comptés":
                round(100 * sum(1 for v in valeurs if v["sorte"] not in PROSE and (couvert(categorie(v)) or v["sous"] in (VOISIN, HORS_PORTEE)))
                      / max(1, sum(1 for v in valeurs if v["sorte"] not in PROSE)), 1),
            "fichiers sans valeur neuve (retraits, mise en forme : couverts d'office)": sum(1 for f in analyses if not f["valeurs"]),
            "fichiers avec valeurs neuves, entièrement couverts (copie c1-c3)":
                f"{sum(1 for f in analyses if f['valeurs'] and all(couvert(categorie(v)) for v in f['valeurs']))} / "
                f"{sum(1 for f in analyses if f['valeurs'])}",
            "fichiers entièrement couverts": fichiers_couverts,
            "fichiers entièrement couverts %": {k: round(100 * n / max(1, len(analyses)), 1) for k, n in fichiers_couverts.items()},
            "par sorte": {s: dict(sorted(c.items())) for s, c in sorted(par_sorte.items(), key=lambda x: -sum(x[1].values()))},
            "(f) par sous-libellé": dict(sous.most_common()),
            "exemples de (f)": ex}


def main() -> None:
    parser = argparse.ArgumentParser(description="M1 : la couverture des valeurs neuves par pointage, copie, message, nom nouveau")
    parser.add_argument("--ouvriers", type=int, default=6)
    parser.add_argument("--train", type=int, default=1335, help="fichiers du train tirés par hachage (pour M2)")
    parser.add_argument("--limite", type=int, default=None, help="les n premiers fichiers de chaque jeu (essai)")
    parser.add_argument("--resumer-seulement", action="store_true", help="relit couverture_code.valeurs.jsonl et refait le résumé")
    arguments = parser.parse_args()
    if arguments.resumer_seulement:
        resultats: dict[str, list[dict]] = defaultdict(list)
        for ligne in (MESURES / "couverture_code.valeurs.jsonl").open(encoding="utf-8"):
            x = json.loads(ligne)
            resultats[x.pop("jeu")].append(x)
        resume = {jeu: resumer(liste) for jeu, liste in resultats.items()}
        (MESURES / "couverture_code.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    jeux = {"commitpackft-dev": paquets_commitpackft("dev"), "commitpackft-test": paquets_commitpackft("test"),
            "cortex": paquets_cortex(), "commitpackft-train-m2": paquets_commitpackft("train", arguments.train)}
    if arguments.limite:
        jeux = {k: v[:arguments.limite] for k, v in jeux.items()}
    resultats = mesurer(jeux, arguments.ouvriers)
    MESURES.mkdir(parents=True, exist_ok=True)
    suffixe = f".limite{arguments.limite}" if arguments.limite else ""
    with (MESURES / f"couverture_code.valeurs{suffixe}.jsonl").open("w", encoding="utf-8") as f:
        for jeu, liste in resultats.items():
            for x in liste:
                f.write(json.dumps({"jeu": jeu, **x}, ensure_ascii=False) + "\n")
    resume = {jeu: resumer(liste) for jeu, liste in resultats.items()}
    (MESURES / f"couverture_code.resume{suffixe}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({j: {k: r[k] for k in ("valeurs neuves", "répartition %", "(a)-(e) %", "fichiers entièrement couverts %")}
                      for j, r in resume.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
