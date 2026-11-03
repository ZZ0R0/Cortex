"""P3 de PLAN-INTELLIGENCE (§2.7, §4) : le générateur du jeu de remplissage de trous au niveau des nœuds.

À quoi ça sert : le pilote (P1) apprend à créer des nœuds typés dont les trous se remplissent par pointage, copie ou édition. Il lui faut
un très grand nombre de tâches à cible exacte. Une **tâche de trou** se fabrique depuis n'importe quelle fonction du corpus : on retire
un sous-arbre (un appel, une condition, une boucle, une affectation, un argument, un retour, une expression) et la tâche est de le
recréer. Exemple réel (stdlib, `argparse.py`, fonction `_copy_items`) : on retire l'appel `copy.copy(items)` de `return copy.copy(items)` ;
la fonction avec le trou est donnée, la cible est l'arbre `appel{fonction: attribut copy{objet: nom copy}, argument#1: nom items}`.

Pour chaque **feuille de texte** de la cible (un nom, le texte d'un littéral, un commentaire ; la définition de M1 :
`mesures.couverture_code.feuilles`), le générateur dit par quelle voie le pilote pourrait l'obtenir sans écrire de lettres — son
**origine**, dans cet ordre (la première qui s'applique) :

- (a) `portée` : un nom visible au site dans la fonction AVEC le trou (liaisons de la fonction hors du trou, fonctions englobantes,
  fichier, natifs ; pour `self.x`, un membre de la classe ; pour `f(k=…)`, un paramètre de `f` définie dans le fichier), ou un nom lu
  ailleurs dans la fonction (le symbole existe), ou un nom lié plus haut DANS le trou (`for x in xs: f(x)` : le `x` lu pointe le `x`
  créé par le trou). Exemple : `items` dans `copy.copy(items)` est un paramètre de `_copy_items`.
- (b) `import` : un module, un nom importé, l'attribut d'un module importé par le fichier (`copy.copy` : le fichier fait `import copy`),
  ou le mot-clé d'une fonction ainsi résolue, trouvé dans les bases de P2 par `connaissance.recherche.Corpus.resoudre_import` ; ou une
  méthode d'un type natif sur un littéral (`", ".join`).
- (c) `copie` : un sous-arbre de même forme déjà écrit (dans le fichier hors du trou, ou dans le corpus d'entraînement), qui diffère d'au
  plus 2 feuilles et porte cette valeur à cette place — la recherche de `Corpus.formes_proches`, sur l'index des formes de P2 ; la variante
  « ancrée » exige une autre feuille égale.
- (d) `littéral` : un littéral égal ou voisin (`difflib` ≥ 0,6, la règle de M1) d'un littéral du fichier hors du trou (`'0.2.0.dev1'`
  depuis `'0.2.0.dev0'`).
- (e) `nom_nouveau` : une définition (cible d'affectation, de `for`, `as`) que rien d'autre ne couvre.
- (f) `irréductible` : le reste, avec un sous-libellé (chaîne, commentaire, attribut d'un objet de type inconnu…).

Sources : les bases de P2 côté entraînement seulement — `code-stdlib`, `code-tiers-1..4`, et de `code-commitpackft` les seuls fichiers que
`fichiers.json` met en `train` (et pas une autre version d'un fichier de dev ou de test) ; ni la base Cortex, ni les talons. Le même
masque s'applique aux sources de copie. Chaque fichier reçoit un côté du partage (train / dev / test, 98 / 1 / 1) par le hachage de son
texte : deux fichiers identiques tombent du même côté.

Sorties (`poc/data/jeux/trous/`) : `train-<base>.jsonl.gz`, `dev.jsonl.gz`, `test.jsonl.gz` (une tâche par ligne, en membres gzip de
512 lignes pour l'accès direct), `fichiers-<base>.jsonl.gz` (par fichier : imports, noms du fichier, littéraux — ce que le lecteur donne
comme candidats), `index.npy` (une ligne par trou : côté, base, paquet, décalage du membre, rang, sorte, taille…), `manifeste.json` (graine,
comptes, durée, débit, taille). Le lecteur : `trous/jeu.py`.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m trous.generer --ouvriers 8` ; `--limite N` (N fichiers par base, essai) ;
`--verifier 10000` refait le contrôle octet pour octet contre les bases.
"""

from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import json
import multiprocessing as mp
import re
import resource
import sys
import time
import warnings
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_python.analyseur import analyser_sources  # noqa: E402
from code_python.differences import DERIVES, Arbre, Noeud  # noqa: E402
from code_python.schema import TABLE_AST, TYPES_HORS_AST  # noqa: E402
from connaissance.ingerer import cle  # noqa: E402
from connaissance.recherche import Corpus, compose  # noqa: E402
from connaissance.sources import BASES  # noqa: E402
from mesures.couverture_code import (CLES_TEXTE, CONTEXTES_DE_DEFINITION, CHANGEMENTS_MAX, FEUILLES_MAX, IDENTIFIANT, NATIFS,  # noqa: E402
                                     attributs_natifs, chaine_de_calques, feuilles, feuilles_du_noeud, forme_a_un_niveau, formes,
                                     parametres_natifs, sorte_de_valeur)

GRAINE = 20261101
SORTES = ("appel", "condition", "boucle", "affectation", "argument", "retour", "expression")
TAILLE_MAX = 12                      # nœuds de l'analyseur dans le sous-arbre retiré
INSTRUCTIONS_MIN = 3                 # une fonction d'au moins 3 instructions (hors docstring)
TROUS_PRINCIPAUX = 3                 # le jeu principal : jusqu'à 3 trous par fonction
TROUS_MAX = 7                        # le supplément : les trous de rang 4 à 7 (mêmes 3 premiers, voir `tirer`)
SUPPLEMENT_P3D = RACINE_POC / "data" / "trous" / "rangs-8-plus"   # P3-d : les trous de rang ≥ 8, côté train seul (`--rang-min 7`)
BASES_SOURCES = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")
SORTIE = RACINE_POC / "data" / "jeux" / "trous"
PREPARATION = RACINE_POC / "data" / "jeux" / "trous" / "preparation.npz"     # le cache de `preparer`, partagé par les essais
MARQUE = "⟨TROU⟩"
COTES = ("train", "dev", "test")
DEV_TEST_MAX = 5000
PLAFOND_COPIE = 50_000               # candidats lus au plus par plage de l'index (une valeur très fréquente : `self`, `None`)
LIGNES_PAR_MEMBRE = 512
ORIGINES = ("portée", "import", "copie", "littéral", "nom_nouveau", "irréductible")
PROSE = {"commentaire", "chaîne isolée", "mise en forme"}
CONDITIONNELS = {"si", "boucle_tant_que", "expression_conditionnelle", "assertion"}
AFFECTATIONS = {"affectation", "affectation_augmentée", "affectation_annotée"}
BOUCLES = {"boucle_pour", "boucle_tant_que"}
MISE_EN_FORME = {"commentaire", "commentaire_de_fin", "ligne_vide"}
TYPES_NATIFS_DES_LITTERAUX = {"str": "str", "bytes": "bytes", "int": "int", "float": "float"}
CONTENEURS = {"liste": "list", "dictionnaire": "dict", "ensemble": "set", "n_uplet": "tuple"}

FAMILLE: dict[str, str] = {t: fam for (t, fam, _) in TABLE_AST.values()}
FAMILLE.update({t: fam for t, (fam, _) in TYPES_HORS_AST.items()})


def h64(texte: str) -> int:
    """Un hachage de 64 bits, stable d'un processus à l'autre (blake2b) : le tirage, le partage, les empreintes."""
    return int.from_bytes(hashlib.blake2b(texte.encode("utf-8"), digest_size=8).digest(), "little")


# ═══════════════════════════════ la préparation : les fichiers, leurs côtés, les masques ═══════════════════════════════

def projet_racine(projet: str) -> str:
    """`dépôt@2` → `dépôt` (une variante de dépôt de CommitPackFT : le même dépôt à un autre commit)."""
    return projet.split("@")[0]


def famille_de_fichier(base: str, f: dict) -> int:
    """La clé qui réunit les versions d'un même fichier : pour CommitPackFT, (dépôt sans `@k`, chemin dans le dépôt) ; ailleurs, le chemin.
    Exemple : `zzzsochi__trans@2/setup.py` et `zzzsochi__trans/setup.py` ont la même famille."""
    if base == "commitpackft":
        dans = f["chemin"].split("/", 1)[1] if "/" in f["chemin"] else f["chemin"]
        return h64(f"{projet_racine(f['projet'])}|{dans}")
    return h64(f"{base}|{f['chemin']}")


def cote_du_fichier(empreinte: int) -> int:
    """Le côté du partage d'un fichier par le hachage de son texte : 0 train (98 %), 1 dev (1 %), 2 test (1 %)."""
    r = h64(f"{GRAINE}:partage:{empreinte}") % 100
    return 2 if r == 0 else 1 if r == 1 else 0


def preparer(corpus: Corpus, journal=print) -> dict:
    """Pour chaque base source : l'empreinte du texte de chaque fichier, sa famille, s'il peut être une source de trous et de copie
    (pas un talon ; pour CommitPackFT, côté `train` et pas une autre version d'un fichier de dev ou de test), et son côté du partage.
    Mis en cache dans `SORTIE/preparation.npz` (20 s la première fois)."""
    cache = PREPARATION
    if cache.exists():
        d = np.load(cache)
        return {b: {k.split("|", 1)[1]: d[k] for k in d.files if k.startswith(b + "|")} for b in BASES_SOURCES}
    debut = time.perf_counter()
    sortie, aplati = {}, {}
    for nom in BASES_SOURCES:
        b = corpus.par_nom[nom]
        n = len(b.fichiers)
        empreinte = np.zeros(n, np.uint64)
        famille = np.zeros(n, np.uint64)
        autorise = np.zeros(n, bool)
        for i, f in enumerate(b.fichiers):
            texte = b.a.source(f["calque"]) or ""
            empreinte[i] = h64(texte)
            famille[i] = famille_de_fichier(nom, f)
            autorise[i] = not f.get("talon") and (nom != "commitpackft" or f.get("côté") == "train")
        if nom == "commitpackft":
            eval_ = {int(famille[i]) for i, f in enumerate(b.fichiers) if f.get("côté") != "train"}
            for i in range(n):
                if autorise[i] and int(famille[i]) in eval_:
                    autorise[i] = False
        cote = np.array([cote_du_fichier(int(e)) for e in empreinte], np.uint8)
        sortie[nom] = {"empreinte": empreinte, "famille": famille, "autorise": autorise, "cote": cote}
        for k, v in sortie[nom].items():
            aplati[f"{nom}|{k}"] = v
        journal(f"préparation {nom} : {n} fichiers, {int(autorise.sum())} sources, côtés {np.bincount(cote[autorise], minlength=3).tolist()}")
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, **aplati)
    journal(f"préparation : {time.perf_counter() - debut:.1f} s")
    return sortie


# ═══════════════════════════════ l'arbre d'un fichier ═══════════════════════════════

def arbre_du_texte(chemin: str, texte: str) -> Arbre:
    """L'arbre d'un fichier analysé seul, construit comme `code_python.differences.arbre_du_fichier` (attributs dérivés retirés, ordre
    préfixe, parents, empreintes, tailles) mais sans écrire les opérations de l'analyseur (inutiles ici). La racine des modules est le
    premier dossier du chemin (`stdlib`, `tiers`, le dépôt) : c'est ce qu'a fait l'ingestion de P2, donc les étendues sont les mêmes."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        projet = analyser_sources({chemin: texte}, modules=chemin.split("/")[0])
    if chemin not in projet.fichiers:
        raise SyntaxError(projet.echecs.get(chemin, "fichier non analysé"))
    analyse = projet.fichiers[chemin]
    noeuds: dict[int, Noeud] = {}
    a_voir = [analyse.id]
    while a_voir:
        identifiant = a_voir.pop()
        n = projet.noeuds[identifiant]
        attributs = {k: v for k, v in n.attributs.items() if k not in DERIVES and not (n.est_calque and k == "nom" and n.type == "fichier")}
        noeuds[identifiant] = Noeud(identifiant, n.type, attributs, list(n.parties), n.calque, n.debut, n.fin, n.est_calque)
        for _, enfant in n.parties:
            if enfant not in noeuds:
                a_voir.append(enfant)
    for noeud in noeuds.values():
        for _, enfant in noeud.parties:
            noeuds[enfant].parent = noeud.id
    arbre = Arbre(analyse.id, noeuds, texte)
    pile = [analyse.id]
    while pile:
        identifiant = pile.pop()
        arbre.prefixe.append(identifiant)
        pile.extend(enfant for _, enfant in reversed(noeuds[identifiant].parties))
    for identifiant in reversed(arbre.prefixe):
        noeud = noeuds[identifiant]
        h = hashlib.blake2b(repr(arbre.etiquette(identifiant)).encode(), digest_size=12)
        for role, enfant in noeud.parties:
            h.update(role.encode())
            h.update(noeuds[enfant].hachage.encode())
            noeud.taille += noeuds[enfant].taille
        noeud.hachage = h.hexdigest()
    return arbre


def module_du_fichier(chemin: str) -> list[str]:
    """Le nom pointé du module d'un fichier, en morceaux, sans le premier dossier (`stdlib`, `tiers`, le dépôt).
    Exemple : `tiers/django/db/models/base.py` → [django, db, models, base] ; `stdlib/json/__init__.py` → [json]."""
    morceaux = chemin.split("/")[1:]
    if morceaux and morceaux[-1].endswith(".py"):
        morceaux[-1] = morceaux[-1][:-3]
    if morceaux and morceaux[-1] == "__init__":
        morceaux = morceaux[:-1]
    return morceaux


# ═══════════════════════════════ un fichier : liaisons, lectures, imports ═══════════════════════════════

class Fichier:
    """Ce qu'un fichier lie et lit, avec les nœuds qui le font (pour retirer ce que fait le trou) ; ses imports ; ses littéraux.

    Exemple : dans `def f(p): x = g(p); return x`, `lies[f]["x"]` = [le nœud `x` écrit] ; si le trou est `x = g(p)`, `x` n'est plus lié
    hors du trou, mais il est encore lu (`lus[f]["x"]`) : le symbole existe, le pilote peut le pointer."""

    def __init__(self, arbre: Arbre, chemin: str, est_init: bool):
        self.arbre = arbre
        N = arbre.noeuds
        self.lies: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        self.lus: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        self.ecrits_self: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))   # classe → membre → nœuds
        self.parametres: dict[str, set[str]] = defaultdict(set)
        self.imports: dict[str, str] = {}
        self.litteraux: list[tuple[int, str]] = []
        self.role_de: dict[int, str] = {}
        self.position = {n: i for i, n in enumerate(arbre.prefixe)}
        self.textes = Counter()                    # toutes les feuilles de texte du fichier (pour « présent ailleurs »)
        module = module_du_fichier(chemin)
        paquet = module if est_init else module[:-1]
        for n in arbre.prefixe:
            x = N[n]
            for role, e in x.parties:
                self.role_de[e] = role
            for _, v in feuilles_du_noeud(arbre, n):
                self.textes[v] += 1
            if x.type == "nom" and x.calque is not None:
                ctx = x.attributs.get("contexte")
                nom = x.attributs.get("nom", "")
                if ctx in CONTEXTES_DE_DEFINITION or ctx == "importation":
                    self.lies[x.calque][nom].append(n)
                elif ctx == "déclaration":
                    self.lies[arbre.racine][nom].append(n)
                elif ctx == "lecture":
                    self.lus[x.calque][nom].append(n)
            elif x.est_calque and x.type == "fonction":
                for _, e in x.parties:
                    if N[e].type == "paramètre":
                        self.parametres[x.attributs.get("nom", "")].add(N[e].attributs.get("nom", ""))
            elif x.type == "attribut" and x.attributs.get("contexte") == "écriture":
                objet = dict(x.parties).get("objet")
                if objet is not None and N[objet].type == "nom" and N[objet].attributs.get("nom") in ("self", "cls"):
                    k = self.classe_englobante(x.calque)
                    if k is not None:
                        self.ecrits_self[k][x.attributs.get("nom", "")].append(n)
            elif x.type == "import":
                for _, e in x.parties:
                    ni = N[e].attributs
                    nom = ni.get("nom", "")
                    if ni.get("alias"):
                        self.imports[ni["alias"]] = nom
                    else:
                        self.imports[nom.split(".")[0]] = nom.split(".")[0]
            elif x.type == "import_depuis":
                niveau = x.attributs.get("niveau") or 0
                module_ = x.attributs.get("module") or ""
                if niveau:
                    base = paquet[: len(paquet) - (niveau - 1)] if niveau - 1 <= len(paquet) else []
                    module_ = ".".join(base + ([module_] if module_ else []))
                if module_:
                    for _, e in x.parties:
                        ni = N[e].attributs
                        if ni.get("nom") and ni["nom"] != "*":
                            self.imports[ni.get("alias") or ni["nom"]] = f"{module_}.{ni['nom']}"
            elif x.type == "littéral":
                self.litteraux.append((n, x.attributs.get("texte", "")))
        self.lies_partout = {nom for par in self.lies.values() for nom in par}
        # les sous-arbres qui contiennent un calque (lambda, compréhension) : pas de trou qui les contienne
        self.a_calque: dict[int, bool] = {}
        for n in reversed(arbre.prefixe):
            x = N[n]
            self.a_calque[n] = any(N[e].est_calque or self.a_calque[e] for _, e in x.parties)
        # les docstrings : `instruction_expression` d'un littéral chaîne au rang 1 d'un corps de calque
        self.docstrings: set[int] = set()
        for n in arbre.prefixe:
            x = N[n]
            if x.est_calque:
                corps = dict(x.parties).get("corps#1")
                if corps is not None and N[corps].type == "instruction_expression":
                    v = dict(N[corps].parties).get("valeur")
                    if v is not None and N[v].type == "littéral" and N[v].attributs.get("sorte") in ("str", "bytes"):
                        self.docstrings.update((corps, v))

    def classe_englobante(self, calque: int | None) -> int | None:
        N = self.arbre.noeuds
        while calque is not None and calque in N:
            if N[calque].type == "classe":
                return calque
            calque = N[calque].calque
        return None

    def membres(self, classe: int | None, trou: set[int]) -> set[str]:
        """Les membres d'une classe hors du trou : les noms liés dans son corps, les `self.x = …` écrits hors du trou."""
        if classe is None:
            return set()
        sortie = set(self.lies.get(classe, {}))
        sortie |= {nom for nom, ids in self.ecrits_self.get(classe, {}).items() if any(i not in trou for i in ids)}
        return sortie

    def chemin_de(self, n: int | None, profondeur: int = 0) -> str | None:
        """Le chemin pointé d'une expression résolue par les imports du fichier ou les natifs (`os.path` → « os.path », un littéral
        chaîne → « builtins.str ») ; rien sinon. La règle de `couverture_code.Contexte.chemin_de`, avec les imports relatifs résolus."""
        if n is None or profondeur > 8:
            return None
        x = self.arbre.noeuds[n]
        if x.type == "nom":
            nom = x.attributs.get("nom", "")
            if nom in self.imports:
                return self.imports[nom]
            if nom in NATIFS and nom not in self.lies_partout:
                return f"builtins.{nom}"
            return None
        if x.type == "attribut":
            base = self.chemin_de(dict(x.parties).get("objet"), profondeur + 1)
            return f"{base}.{x.attributs.get('nom')}" if base else None
        if x.type == "littéral":
            t = TYPES_NATIFS_DES_LITTERAUX.get(x.attributs.get("sorte"))
            return f"builtins.{t}" if t else None
        if x.type == "chaîne_formatée":
            return "builtins.str"
        if x.type in CONTENEURS:
            return "builtins." + CONTENEURS[x.type]
        return None


# ═══════════════════════════════ les trous d'une fonction ═══════════════════════════════

def corps_de(fichier: Fichier, fonction: int) -> list[int]:
    """Les nœuds du corps d'une fonction (rôles `corps#k`), en ordre préfixe, sans entrer dans les calques internes."""
    N = fichier.arbre.noeuds
    sortie = []
    pile = [e for r, e in reversed(N[fonction].parties) if r.startswith("corps#")]
    while pile:
        x = pile.pop()
        if N[x].est_calque:
            continue
        sortie.append(x)
        pile.extend(e for _, e in reversed(N[x].parties))
    return sortie


def instructions(fichier: Fichier, corps: list[int], fonction: int) -> int:
    """Le nombre d'instructions d'une fonction (famille `instruction` de l'analyseur, rangées dans la fonction, hors docstring), plus les
    fonctions et classes internes (une instruction chacune)."""
    N = fichier.arbre.noeuds
    k = sum(1 for n in corps if FAMILLE.get(N[n].type) == "instruction" and n not in fichier.docstrings)
    k += sum(1 for r, e in N[fonction].parties if r.startswith("corps#") and N[e].est_calque)
    pile = [n for n in corps]
    for n in pile:
        k += sum(1 for _, e in N[n].parties if N[e].est_calque and N[e].type in ("fonction", "classe"))
    return k


def sorte_du_trou(fichier: Fichier, n: int, dans_fchaine: set[int]) -> str | None:
    """La sorte d'un nœud candidat, ou rien s'il ne peut pas être un trou. Ordre : condition (la partie `condition` d'un `si`, `while`,
    `x if c else y`, `assert`), boucle, affectation, retour, appel, argument (positionnel ou nommé d'un appel), expression (toute autre
    expression). Exemple : dans `if f(x):`, `f(x)` est une condition ; dans `g(f(x))`, `f(x)` est un appel, `x` un argument."""
    N = fichier.arbre.noeuds
    x = N[n]
    if x.type in MISE_EN_FORME or n in fichier.docstrings or n in dans_fchaine or fichier.a_calque[n] or x.taille > TAILLE_MAX:
        return None
    parent = N[x.parent]
    role = fichier.role_de.get(n, "")
    rb = role.split("#")[0]
    if rb == "condition" and parent.type in CONDITIONNELS:
        return "condition"
    if x.type in BOUCLES:
        return "boucle"
    if x.type in AFFECTATIONS:
        return "affectation"
    if x.type == "renvoi":
        return "retour"
    if x.type == "appel":
        return "appel"
    if parent.type == "appel" and rb in ("argument", "mot_clé"):
        return "argument"
    if FAMILLE.get(x.type) == "expression":
        return "expression"
    return None


def tirer(candidats: dict[str, list[int]], cle_fonction: str, k: int, noeuds) -> list[tuple[str, int]]:
    """Jusqu'à `k` trous, par hachage (graine 20261101) : les sortes présentes rangées par le hachage de (fonction, sorte), puis tours
    successifs — au tour r, chaque sorte donne son r-ième candidat (rangés par le hachage du nœud). Les 3 premiers trous sont donc de 3
    sortes différentes quand la fonction en a 3, et ne dépendent pas de `k` : le jeu principal (rang ≤ 3) est le même quel que soit k."""
    ordre = sorted((s for s in SORTES if candidats.get(s)), key=lambda s: h64(f"{GRAINE}:{cle_fonction}:{s}"))
    ranges = {s: sorted(candidats[s], key=lambda n: h64(f"{GRAINE}:{cle_fonction}:{noeuds[n].debut}:{noeuds[n].fin}:{noeuds[n].type}"))
              for s in ordre}
    sortie = []
    tour = 0
    while len(sortie) < k and any(len(ranges[s]) > tour for s in ordre):
        for s in ordre:
            if len(ranges[s]) > tour and len(sortie) < k:
                sortie.append((s, ranges[s][tour]))
        tour += 1
    return sortie


# ═══════════════════════════════ l'origine d'une feuille ═══════════════════════════════

class Classeur:
    """Classe les feuilles d'un trou (a)–(f). Un par fichier ; `classer_trou` par trou."""

    def __init__(self, ctx: "ContexteOuvrier", base: str, fichier_index: int, f: dict, fichier: Fichier, formes_: dict):
        self.ctx, self.base, self.fi, self.f, self.F, self.formes = ctx, base, fichier_index, f, fichier, formes_
        self.depot = projet_racine(f["projet"]) if base == "commitpackft" else None
        self.b = ctx.corpus.par_nom[base]
        self._gid_import: dict = {}

    # --- (b) : le corpus de P2 ---
    def resoudre(self, module: str, nom: str) -> int | None:
        k = (module, nom)
        if k not in self._gid_import:
            try:
                self._gid_import[k] = self.ctx.corpus.resoudre_import(module, nom, self.depot)
            except Exception:  # noqa: BLE001 — une lecture qui échoue dans une base : pas de pointage
                self._gid_import[k] = None
        return self._gid_import[k]

    def module(self, pointe: str) -> int | None:
        k = (pointe, None)
        if k not in self._gid_import:
            try:
                self._gid_import[k] = self.ctx.corpus.module(pointe, self.depot)
            except Exception:  # noqa: BLE001
                self._gid_import[k] = None
        return self._gid_import[k]

    def parametre_de(self, gid: int, mot: str) -> int | None:
        """Le paramètre `mot` d'une fonction de la base (ou du `__init__` d'une classe)."""
        c = self.ctx.corpus
        try:
            b = c.bases[gid >> 40]
            n = gid & ((1 << 40) - 1)
            if not b.est_calque(n):
                return None
            if b.type_de(n) == "classe":
                init = c.membre(gid, "__init__")
                if init is None:
                    return None
                gid = init
                b, n = c.bases[gid >> 40], gid & ((1 << 40) - 1)
            if b.type_de(n) != "fonction":
                return None
            x = b.a.resolve_name(mot, n)
            if x is not None and b.a.calque_parent(x) == n:
                return compose(b.numero, x)
        except Exception:  # noqa: BLE001
            return None
        return None

    # --- (c) : la copie ---
    def requetes_de_copie(self, a: int, cle_: str, trou: set[int], racine: int) -> list[tuple[str, str, tuple, int]]:
        """Les formes qui écriraient la feuille (a, clé) : le nœud a à un niveau, puis les sous-arbres qui la contiennent jusqu'à la
        racine du trou (pas au-delà : ce qui est hors du trou est déjà écrit). Chacune : (sorte, forme, vecteur, rang)."""
        arbre = self.F.arbre
        N = arbre.noeuds
        sortie = []
        if N[a].parties:
            forme, vecteur = forme_a_un_niveau(arbre, a)
            rang = next((i for i, (k, _) in enumerate(feuilles_du_noeud(arbre, a)) if k == cle_), None)
            if rang is not None:
                sortie.append(("1", forme, vecteur, rang))
        x = a
        while x is not None and x in trou:
            forme, k = self.formes[x]
            if k > FEUILLES_MAX:
                break
            if N[x].parties:
                fs = feuilles(arbre, x)
                rang = next((i for i, (n, c, _) in enumerate(fs) if n == a and c == cle_), None)
                if rang is not None:
                    sortie.append(("s", forme, tuple(v for _, _, v in fs), rang))
            if x == racine:
                break
            x = N[x].parent
        return sortie

    def copier(self, requetes: list, ids_du_trou: np.ndarray) -> dict | None:
        """La meilleure source de copie : un nœud des bases sources, de même forme, avec la valeur à sa place et au plus 2 places
        différentes, hors du trou lui-même, hors des fichiers interdits (CommitPackFT hors train, autre version du fichier, fichier de même
        texte). Rend {base, nœud (id global), changements, ancrée, provenance (fichier, projet, corpus)} ; la recherche s'arrête à la
        première source ancrée."""
        meilleure = None
        bases = self.ctx.bases_de_copie(self.base)
        if not bases:
            return None
        prep = self.ctx.prep
        mon_empreinte = prep[self.base]["empreinte"][self.fi]
        ma_famille = prep[self.base]["famille"][self.fi]
        for sorte, forme, vecteur, rang in requetes:
            L = len(vecteur)
            for b in bases:
                places, noeuds, fichiers = b.index["places"], b.index["noeuds_places"], b.index["fichiers_places"]
                lo, hi = Corpus._plage(places, cle((sorte, forme, L, rang, vecteur[rang])))
                if hi <= lo:
                    continue
                hi = min(hi, lo + PLAFOND_COPIE)
                cand = np.asarray(noeuds[lo:hi])
                fich = np.asarray(fichiers[lo:hi]).astype(np.int64)
                p = prep[b.nom]
                soi = self.fi if b.nom == self.base else -1
                garde = p["autorise"][fich] & ((p["cote"][fich] == 0) | (fich == soi))     # le train seul, et le fichier du trou
                if b.nom == self.base:
                    garde &= ~np.isin(cand, ids_du_trou)
                garde &= (p["empreinte"][fich] != mon_empreinte) | (fich == soi)
                garde &= (p["famille"][fich] != ma_famille) | (fich == soi)
                cand, fich = cand[garde], fich[garde]
                if not len(cand):
                    continue
                compte = np.ones(len(cand), np.int64)
                for r, v in enumerate(vecteur):
                    if r == rang:
                        continue
                    lo2, hi2 = Corpus._plage(places, cle((sorte, forme, L, r, v)))
                    if hi2 > lo2:
                        plage = np.asarray(noeuds[lo2:hi2])
                        pos = np.minimum(np.searchsorted(plage, cand), hi2 - lo2 - 1)
                        compte += plage[pos] == cand
                ok = compte >= L - CHANGEMENTS_MAX
                if not ok.any():
                    continue
                i = int(np.argmax(np.where(ok, compte, -1)))
                changements = L - int(compte[i])
                ancree = int(compte[i]) >= 2
                f_src = int(fich[i])
                if b.nom == self.base and f_src == self.fi:
                    provenance = "fichier"
                elif b.fichiers[f_src]["projet"] == self.f["projet"] and b.nom == self.base:
                    provenance = "projet"
                else:
                    provenance = "corpus"
                source = {"base": b.nom, "noeud": compose(b.numero, int(cand[i])), "changements": changements, "ancrée": ancree,
                          "provenance": provenance, "forme": sorte}
                if meilleure is None or (ancree, -changements) > (meilleure["ancrée"], -meilleure["changements"]):
                    meilleure = source
                if ancree:
                    return meilleure
        return meilleure

    # --- le trou entier ---
    def classer_trou(self, fonction: int, racine: int, trou_ordre: list[int], ids_base_du_trou: np.ndarray,
                     fn_base: int | None) -> tuple[list[dict], dict]:
        """Les feuilles du trou, chacune avec son origine ; et la portée visible au site (hors du trou), pour l'état de la tâche."""
        F, arbre = self.F, self.F.arbre
        N = arbre.noeuds
        trou = set(trou_ordre)
        chaine = chaine_de_calques(arbre, fonction)
        lies_fn = F.lies.get(fonction, {})
        lus_fn = F.lus.get(fonction, {})
        hors = {nom for nom, ids in lies_fn.items() if any(i not in trou for i in ids)}
        lus_hors = {nom for nom, ids in lus_fn.items() if any(i not in trou for i in ids)}
        englobants = set()
        for i, c in enumerate(chaine[1:], 1):
            if N[c].type == "classe" or c == arbre.racine:
                continue
            englobants |= set(F.lies.get(c, {}))
        du_fichier = set(F.lies.get(arbre.racine, {}))
        visibles = hors | englobants | du_fichier | NATIFS
        classe = F.classe_englobante(N[fonction].calque) if N[fonction].type == "fonction" else None
        membres = F.membres(classe, trou)
        textes_du_trou = Counter(v for x in trou_ordre for _, v in feuilles_du_noeud(arbre, x))
        litteraux_hors = None
        sortie = []
        for x in trou_ordre:
            for cle_, valeur in feuilles_du_noeud(arbre, x):
                v = {"nœud": x, "clé": cle_, "type": N[x].type, "valeur": valeur}
                sorte = sorte_de_valeur(arbre, v)
                origine, sous, detail = None, "", {}
                noeud = N[x]
                objet = dict(noeud.parties).get("objet") if noeud.type == "attribut" else None
                sur_self = (objet is not None and N[objet].type == "nom" and N[objet].attributs.get("nom") in ("self", "cls"))
                appelee = None
                if sorte == "mot-clé" and noeud.parent is not None and N[noeud.parent].type == "appel":
                    appelee = dict(N[noeud.parent].parties).get("fonction")
                lie_avant = [i for i in lies_fn.get(valeur, ()) if i in trou and F.position[i] < F.position[x]]
                # (a) la portée
                if sorte == "constante":
                    origine, sous = "portée", "natif"
                elif sorte in ("référence", "définition", "module", "nom importé") and IDENTIFIANT.match(valeur) and noeud.type != "attribut":
                    if valeur in visibles:
                        origine = "portée"
                        sous = ("fonction" if valeur in hors else "englobante" if valeur in englobants else
                                "fichier" if valeur in du_fichier else "natif")
                    elif valeur in lus_hors:
                        origine, sous = "portée", "lu ailleurs dans la fonction"
                    elif sorte == "référence" and lie_avant:
                        origine, sous = "portée", "lié plus haut dans le trou"
                        detail["lié_par"] = trou_ordre.index(lie_avant[0])
                elif (sorte == "attribut" or (sorte == "définition" and noeud.type == "attribut")) and sur_self:
                    if valeur in membres:
                        origine, sous = "portée", "membre de la classe"
                    elif sorte == "attribut" and any(i in trou and F.position[i] < F.position[x]
                                                     for i in F.ecrits_self.get(classe, {}).get(valeur, ())):
                        origine, sous = "portée", "lié plus haut dans le trou"
                elif sorte == "mot-clé" and appelee is not None:
                    nom_appele = N[appelee].attributs.get("nom")
                    if nom_appele and valeur in F.parametres.get(nom_appele, set()):
                        origine, sous = "portée", "paramètre d'une fonction du fichier"
                if origine == "portée" and fn_base is not None and sous in ("fonction", "englobante", "fichier", "lu ailleurs dans la fonction"):
                    try:
                        pointe = self.b.a.resolve_name(valeur, fn_base)
                    except Exception:  # noqa: BLE001
                        pointe = None
                    if pointe is not None:
                        detail["pointé"] = compose(self.b.numero, pointe)
                # (b) les bases de P2 (resoudre_import) et les types natifs
                if origine is None:
                    gid = None
                    if sorte == "module":
                        gid = self.module(valeur)
                    elif sorte == "nom importé":
                        imp = noeud
                        while imp is not None and imp.type not in ("import", "import_depuis"):
                            imp = N.get(imp.parent) if imp.parent is not None else None
                        if imp is not None and imp.type == "import_depuis" and imp.attributs.get("module") and not imp.attributs.get("niveau"):
                            gid = self.resoudre(imp.attributs["module"], valeur)
                    elif noeud.type == "attribut" and objet is not None and sorte in ("attribut", "définition"):
                        base = F.chemin_de(objet)
                        if base and base.startswith("builtins."):
                            if valeur in (attributs_natifs(base) or frozenset()):
                                origine, sous = "import", "méthode d'un type natif"
                        elif base:
                            gid = self.resoudre(base, valeur)
                    elif sorte == "mot-clé" and appelee is not None:
                        base = F.chemin_de(appelee)
                        if base and base.startswith("builtins."):
                            if valeur in (parametres_natifs(base) or frozenset()):
                                origine, sous = "import", "paramètre d'une fonction native"
                        elif base:
                            g = self.resoudre(*base.rsplit(".", 1)) if "." in base else self.module(base)
                            if g is not None:
                                gid = self.parametre_de(g, valeur)
                    if gid is not None:
                        origine, sous = "import", "base " + self.ctx.corpus.bases[gid >> 40].nom
                        detail["pointé"] = gid
                # (c) la copie
                copie = None
                if origine is None:
                    requetes = self.requetes_de_copie(x, cle_, trou, racine)
                    if requetes:
                        copie = self.copier(requetes, ids_base_du_trou)
                    if copie is not None:
                        origine, sous = "copie", copie["provenance"]
                        detail["source"] = copie
                # (d) le littéral égal ou voisin
                if origine is None and sorte in ("chaîne", "nombre", "chaîne isolée"):
                    if litteraux_hors is None:
                        litteraux_hors = sorted({t for i, t in F.litteraux if i not in trou})
                    if valeur in litteraux_hors:
                        origine, sous = "littéral", "égal"
                    elif len(valeur) <= 500:
                        # ratio ≥ 0,6 impose un rapport des longueurs ≥ 0,43 : les autres ne sont pas comparés
                        lv = len(valeur)
                        voisins = [t for t in litteraux_hors if 0.43 * lv <= len(t) <= lv / 0.43]
                        proches = difflib.get_close_matches(valeur, voisins, n=1, cutoff=0.6)
                        if proches:
                            origine, sous = "littéral", "édité"
                            detail["voisin"] = proches[0]
                # (e) le nom nouveau
                if origine is None and sorte == "définition":
                    origine, sous = "nom_nouveau", ""
                # (f) l'irréductible
                if origine is None:
                    origine = "irréductible"
                    sous = self.sous_libelle(valeur, sorte, objet, textes_du_trou)
                sortie.append({"nœud": x, "clé": cle_, "valeur": valeur, "sorte": sorte, "origine": origine, "sous": sous, **detail})
        portee = {"fonction": sorted(hors), "lus": sorted(lus_hors - hors), "englobantes": sorted(englobants), "membres": sorted(membres)}
        return sortie, portee

    def sous_libelle(self, valeur: str, sorte: str, objet, textes_du_trou: Counter) -> str:
        if sorte == "commentaire":
            return "commentaire"
        if sorte == "chaîne isolée":
            return "docstring ou chaîne isolée"
        if sorte == "mise en forme":
            return "mise en forme"
        if self.F.textes[valeur] > textes_du_trou[valeur]:
            return "présent ailleurs dans le fichier"
        if sorte in ("module", "nom importé"):
            return "module ou nom importé non résolu"
        if sorte == "attribut":
            return "attribut d'un objet de type inconnu" if objet is not None and self.F.chemin_de(objet) is None else "attribut d'un module non résolu"
        if sorte == "mot-clé":
            return "mot-clé d'une fonction inconnue"
        if sorte in ("chaîne", "nombre"):
            return sorte
        if sorte == "référence":
            return "nom non lié"
        return "autre"


# ═══════════════════════════════ dans un ouvrier ═══════════════════════════════

class ContexteOuvrier:
    """Ce qu'un ouvrier ouvre une fois : les bases sources (mmap) et les masques de la préparation."""

    def __init__(self, prep: dict):
        self.corpus = Corpus(["stdlib", "tiers", "commitpackft"])
        self.prep = prep
        self._ordre: dict[str, list] = {}

    def bases_de_copie(self, base: str) -> list:
        """La base du trou d'abord (la copie depuis le fichier ou le projet y est), puis les autres."""
        if base not in self._ordre:
            premiere = self.corpus.par_nom[base]
            self._ordre[base] = [premiere] + [b for b in self.corpus.bases if b is not premiere and "places" in b.index]
        return self._ordre[base]


CTX: ContexteOuvrier | None = None
PREP: dict | None = None
K_TROUS = TROUS_MAX
RANG_MIN = 0                         # P3-d : seuls les trous de rang > RANG_MIN sont décrits (les autres sont déjà dans le jeu de P3)


def initialiser() -> None:
    global CTX
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    CTX = ContexteOuvrier(PREP)


def calques_de_la_base(b, fichier_calque: int) -> dict[tuple, int]:
    """Les calques d'un fichier dans la base, par (type, début, fin) de leur étendue : pour retrouver l'id de base d'une fonction."""
    sortie = {}
    pile = [fichier_calque]
    while pile:
        c = pile.pop()
        for x in b.a.calque_members(c):
            if b.est_calque(x):
                e = b.a.span(x)
                if e is not None:
                    sortie[(b.type_de(x), e[1], e[2])] = x
                pile.append(x)
    return sortie


def noeuds_de_la_base(b, calque: int) -> dict[tuple, int]:
    """Les nœuds rangés dans un calque de la base, par (type, début, fin) : l'id de base d'un nœud de l'analyseur."""
    sortie = {}
    for x in b.a.calque_members(calque):
        e = b.a.span(x)
        if e is not None:
            sortie.setdefault((b.type_de(x), e[1], e[2]), x)
    return sortie


def cible_typee(arbre: Arbre, trou_ordre: list[int], role_racine: str, feuilles_classees: list[dict]) -> list[dict]:
    """L'arbre retiré, nœud par nœud en ordre préfixe : type, rôle (celui de la racine est son rôle dans le parent hors du trou),
    attributs non textuels, enfants (indices dans la liste), feuilles de texte avec leur origine."""
    N = arbre.noeuds
    indice = {x: i for i, x in enumerate(trou_ordre)}
    par_noeud = defaultdict(list)
    for f in feuilles_classees:
        f = dict(f)
        par_noeud[f.pop("nœud")].append(f)
    sortie = []
    for x in trou_ordre:
        n = N[x]
        role = role_racine if x == trou_ordre[0] else next(r for r, e in N[n.parent].parties if e == x)
        sortie.append({"type": n.type, "rôle": role,
                       "attributs": {k: v for k, v in n.attributs.items() if k not in CLES_TEXTE},
                       "enfants": [indice[e] for _, e in n.parties], "feuilles": par_noeud[x]})
    return sortie


def memoire_anonyme_mo() -> int:
    """La mémoire anonyme du processus (RssAnon) : sans les pages des bases lues en mmap, que `ru_maxrss` compte et que le noyau peut
    reprendre."""
    try:
        for ligne in Path("/proc/self/status").read_text().splitlines():
            if ligne.startswith("RssAnon:"):
                return int(ligne.split()[1]) // 1024
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


class FichierOuvert:
    """Un fichier d'une base source, prêt à donner des trous : son texte (lu dans la base), son arbre, ses liaisons, ses formes, son
    classeur, et les ids de base de ses calques (calculés à la demande)."""

    def __init__(self, base: str, fi: int):
        self.base, self.fi = base, fi
        self.b = CTX.corpus.par_nom[base]
        self.f = self.b.fichiers[fi]
        texte = self.b.a.source(self.f["calque"])
        if not texte:
            raise ValueError("fichier vide")
        self.arbre = arbre_du_texte(self.f["chemin"], texte)
        self.F = Fichier(self.arbre, self.f["chemin"], self.f["chemin"].endswith("__init__.py"))
        self.classeur = Classeur(CTX, base, fi, self.f, self.F, formes(self.arbre))
        self._calques_base = None
        self._membres_base: dict[int, dict] = {}

    def fn_base(self, fonction: int) -> int | None:
        if self._calques_base is None:
            self._calques_base = calques_de_la_base(self.b, self.f["calque"])
        x = self.arbre.noeuds[fonction]
        return self._calques_base.get(("fonction", x.debut, x.fin))

    def membres_base(self, fonction: int) -> dict:
        if fonction not in self._membres_base:
            fb = self.fn_base(fonction)
            self._membres_base[fonction] = noeuds_de_la_base(self.b, fb) if fb is not None else {}
        return self._membres_base[fonction]

    def candidats(self, fonction: int) -> dict[str, list[int]] | None:
        """Les nœuds qui peuvent être un trou, par sorte ; rien si la fonction a moins de 3 instructions."""
        N = self.arbre.noeuds
        corps = corps_de(self.F, fonction)
        if instructions(self.F, corps, fonction) < INSTRUCTIONS_MIN:
            return None
        # les nœuds dans une chaîne formatée : pas de trou à l'intérieur (le morceau retiré ne serait pas une expression du texte)
        dans_fchaine = set()
        for n in corps:
            if N[n].type == "chaîne_formatée":
                pile = [e for _, e in N[n].parties]
                while pile:
                    y = pile.pop()
                    dans_fchaine.add(y)
                    pile.extend(e for _, e in N[y].parties)
        candidats: dict[str, list[int]] = defaultdict(list)
        for n in corps:
            s = sorte_du_trou(self.F, n, dans_fchaine)
            if s is not None:
                candidats[s].append(n)
        return candidats

    def decrire_trou(self, fonction: int, rang: int, sorte: str, racine: int, stats: Counter | None = None) -> dict:
        """L'enregistrement d'un trou : où il est (base, fichier, fonction, ids de base du nœud retiré et de son parent, rôle), les deux
        textes, la cible typée avec l'origine de chaque feuille, la portée hors du trou, et si toutes les feuilles sont en (a)–(e)."""
        stats = stats if stats is not None else Counter()
        arbre, N, F, f, base, fi = self.arbre, self.arbre.noeuds, self.F, self.f, self.base, self.fi
        octets = arbre.octets
        x = N[fonction]
        fn_base = self.fn_base(fonction)
        membres_base = self.membres_base(fonction)
        fn_octets = octets[x.debut:x.fin]
        r = N[racine]
        trou_ordre = []
        pile = [racine]
        while pile:
            y = pile.pop()
            trou_ordre.append(y)
            pile.extend(e for _, e in reversed(N[y].parties))
        ids_base = [membres_base.get((N[y].type, N[y].debut, N[y].fin)) for y in trou_ordre]
        if any(i is None for i in ids_base):
            stats["trous sans id de base complet"] += 1
        ids_np = np.array(sorted(i for i in ids_base if i is not None), np.uint32)
        feuilles_classees, portee = self.classeur.classer_trou(fonction, racine, trou_ordre, ids_np, fn_base)
        parent = r.parent
        role = F.role_de.get(racine, "")
        parent_base = fn_base if parent == fonction else membres_base.get((N[parent].type, N[parent].debut, N[parent].fin))
        hd, he = r.debut - x.debut, r.fin - x.debut
        avant, retire, apres = fn_octets[:hd].decode("utf-8"), fn_octets[hd:he].decode("utf-8"), fn_octets[he:].decode("utf-8")
        origines = Counter(fe["origine"] for fe in feuilles_classees)
        hors_prose = [fe for fe in feuilles_classees if fe["sorte"] not in PROSE]
        reconstructible = all(fe["origine"] != "irréductible" for fe in feuilles_classees)
        ancree = reconstructible and all(not (fe["origine"] == "copie" and not fe["source"]["ancrée"]) for fe in feuilles_classees)
        stats[f"trous {sorte}"] += 1
        return {
            "id": f"{base}:{fi}:{r.debut}:{r.type}", "rang": rang, "base": base, "fichier": fi, "chemin": f["chemin"],
            "projet": f["projet"],
            "fonction": {"nom": ".".join(nom for _, nom in arbre.nom_qualifie(fonction)), "calque": fn_base, "début": x.debut,
                         "fin": x.fin, "ligne": octets.count(b"\n", 0, x.debut) + 1, "fichier_calque": f["calque"],
                         "empreinte": h64(fn_octets.decode("utf-8"))},
            "trou": {"sorte": sorte, "type": r.type, "taille": len(trou_ordre), "noeud": ids_base[0], "parent": parent_base,
                     "rôle": role, "type_parent": N[parent].type, "début": r.debut, "fin": r.fin,
                     "ligne": octets.count(b"\n", 0, r.debut) + 1},
            "texte_supprimé": retire, "texte_avec_trou": avant + MARQUE + apres, "position": len(avant), "marque": MARQUE,
            "cible": cible_typee(arbre, trou_ordre, role, feuilles_classees),
            "ids_base": ids_base,
            "portée": portee,
            "origines": dict(origines), "feuilles": len(feuilles_classees),
            "reconstructible": reconstructible, "reconstructible_ancrée": ancree,
            "reconstructible_hors_prose": all(fe["origine"] != "irréductible" for fe in hors_prose),
        }

    def table(self) -> dict:
        """La ligne du fichier dans `fichiers-<base>.jsonl.gz` : ce que le lecteur donne comme candidats au niveau du fichier."""
        N, F = self.arbre.noeuds, self.F
        return {"fichier": self.fi, "chemin": self.f["chemin"], "projet": self.f["projet"], "calque": self.f["calque"],
                "module": ".".join(module_du_fichier(self.f["chemin"])), "imports": F.imports,
                "noms": sorted(F.lies.get(self.arbre.racine, {})),
                "littéraux": [[t, N[i].debut] for i, t in F.litteraux]}


def traiter_fichier(tache: tuple[str, int]) -> dict:
    """Un fichier : son arbre, ses fonctions d'au moins 3 instructions, jusqu'à K trous par fonction, chacun décrit et classé."""
    base, fi = tache
    debut = time.perf_counter()
    sortie = {"base": base, "fichier": fi, "trous": [], "fonctions": [], "stats": Counter(), "échec": None}
    try:
        fo = FichierOuvert(base, fi)
    except (SyntaxError, ValueError, RecursionError) as e:
        sortie["échec"] = str(e) if str(e) == "fichier vide" else f"{type(e).__name__}: {str(e)[:120]}"
        return sortie
    N = fo.arbre.noeuds
    stats = sortie["stats"]
    for fonction in fo.arbre.prefixe:
        x = N[fonction]
        if not (x.est_calque and x.type == "fonction"):
            continue
        stats["fonctions"] += 1
        candidats = fo.candidats(fonction)
        if candidats is None:
            continue
        stats["fonctions d'au moins 3 instructions"] += 1
        tires = tirer(candidats, f"{base}:{fo.f['chemin']}:{x.debut}", K_TROUS, N)
        if not tires:
            continue
        stats["fonctions avec au moins un trou"] += 1
        sortie["fonctions"].append(h64(fo.arbre.octets[x.debut:x.fin].decode("utf-8")))
        if fo.fn_base(fonction) is None:
            stats["fonctions sans id de base"] += 1
        for rang, (sorte, racine) in enumerate(tires, 1):
            if rang <= RANG_MIN:             # P3-d : déjà écrit dans le jeu de P3 (le tirage ne dépend pas de k : mêmes trous)
                continue
            sortie["trous"].append(fo.decrire_trou(fonction, rang, sorte, racine, stats))
    if sortie["trous"]:
        sortie["table"] = fo.table()
    sortie["secondes"] = time.perf_counter() - debut
    sortie["mémoire_mo"] = memoire_anonyme_mo()
    return sortie


def trou_du_noeud(base: str, fi: int, debut_octet: int, type_: str) -> dict | None:
    """Le trou d'un nœud choisi (pour les tests et pour fabriquer une tâche à la main) : le nœud de type `type_` qui commence à l'octet
    `debut_octet` du fichier `fi` de la base, s'il peut être un trou (sorte, taille, dans le corps d'une fonction d'au moins 3
    instructions). `initialiser()` doit avoir été appelé (ou `CTX` posé). Exemple : `trou_du_noeud("stdlib", 6, 4970, "appel")`."""
    fo = FichierOuvert(base, fi)
    N = fo.arbre.noeuds
    for fonction in fo.arbre.prefixe:
        x = N[fonction]
        if not (x.est_calque and x.type == "fonction"):
            continue
        candidats = fo.candidats(fonction) or {}
        for sorte, noeuds in candidats.items():
            for n in noeuds:
                if N[n].debut == debut_octet and N[n].type == type_:
                    return fo.decrire_trou(fonction, 0, sorte, n)
    return None


# ═══════════════════════════════ l'écriture ═══════════════════════════════

class Paquet:
    """Un fichier `.jsonl.gz` écrit en membres gzip de `LIGNES_PAR_MEMBRE` lignes : chaque membre se décompresse seul (le lecteur va
    droit au membre d'un trou par son décalage)."""

    def __init__(self, numero: int, chemin: Path):
        self.numero, self.chemin = numero, chemin
        self.f = chemin.open("wb")
        self.tampon: list[bytes] = []
        self.attente: list[list] = []          # les lignes d'index du membre en cours (décalage et longueur posés au vidage)
        self.decalage = 0

    def ajouter(self, enregistrement: dict, ligne_index: list) -> None:
        self.tampon.append(json.dumps(enregistrement, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        ligne_index[2] = self.numero
        ligne_index[5] = len(self.tampon) - 1
        self.attente.append(ligne_index)
        if len(self.tampon) >= LIGNES_PAR_MEMBRE:
            self.vider()

    def vider(self) -> None:
        if not self.tampon:
            return
        z = zlib.compressobj(6, zlib.DEFLATED, 31)
        donnees = z.compress(b"".join(self.tampon)) + z.flush()
        self.f.write(donnees)
        for li in self.attente:
            li[3], li[4] = self.decalage, len(donnees)
        self.decalage += len(donnees)
        self.tampon, self.attente = [], []

    def fermer(self) -> None:
        self.vider()
        self.f.close()


INDEX_DTYPE = np.dtype([("cote", "u1"), ("base", "u1"), ("paquet", "u1"), ("decalage", "u8"), ("longueur", "u4"), ("ligne", "u2"),
                        ("fichier", "u4"), ("sorte", "u1"), ("taille", "u1"), ("rang", "u1"), ("feuilles", "u2"),
                        ("reconstructible", "u1"), ("ancree", "u1"), ("hors_prose", "u1"), ("fonction", "u8")])


def ligne_d_index(t: dict, cote: int) -> list:
    return [cote, BASES_SOURCES.index(t["base"]), 0, 0, 0, 0, t["fichier"], SORTES.index(t["trou"]["sorte"]), t["trou"]["taille"],
            t["rang"], t["feuilles"], int(t["reconstructible"]), int(t["reconstructible_ancrée"]), int(t["reconstructible_hors_prose"]),
            t["fonction"]["empreinte"]]


def generer(bases: list[str], ouvriers: int, limite: int | None, k: int, journal=print, rang_min: int = 0,
            train_seulement: bool = False) -> dict:
    """Le jeu entier (P3), ou (P3-d, `rang_min` > 0 et `train_seulement`) un supplément : les trous de rang > `rang_min` des seuls
    fichiers du côté train, écrits dans un autre dossier (`SORTIE` doit alors être différent du jeu de P3, qui reste intact)."""
    global PREP, K_TROUS, RANG_MIN
    debut = time.perf_counter()
    if rang_min and SORTIE.resolve() == (RACINE_POC / "data" / "jeux" / "trous").resolve():
        raise ValueError("un supplément (--rang-min) s'écrit hors du jeu de P3 : --sortie data/trous/…")
    SORTIE.mkdir(parents=True, exist_ok=True)
    corpus = Corpus(["stdlib", "tiers", "commitpackft"])
    PREP = preparer(corpus, journal)
    K_TROUS = k
    RANG_MIN = rang_min
    taches = []
    exclus_eval = Counter()
    for nom in bases:
        p = PREP[nom]
        idx = [i for i in range(len(p["autorise"])) if p["autorise"][i] and (not train_seulement or p["cote"][i] == 0)]
        b = corpus.par_nom[nom]
        if nom == "commitpackft":
            exclus_eval["train, autre version d'un fichier de dev ou test"] = sum(
                1 for i, f in enumerate(b.fichiers) if f.get("côté") == "train" and not p["autorise"][i])
            exclus_eval["dev ou test de CommitPackFT"] = sum(1 for f in b.fichiers if f.get("côté") != "train")
        if limite:
            idx = idx[:limite]
        taches += [(nom, i) for i in idx]
    del corpus
    journal(f"{len(taches)} fichiers à traiter, {ouvriers} ouvriers, k = {k}")
    paquets: dict[str, Paquet] = {}
    noms_paquets: list[str] = []

    def paquet(nom_fichier: str) -> Paquet:
        if nom_fichier not in paquets:
            paquets[nom_fichier] = Paquet(len(noms_paquets), SORTIE / nom_fichier)
            noms_paquets.append(nom_fichier)
        return paquets[nom_fichier]

    index_lignes: list[list] = []
    reserve = {1: [], 2: []}                 # dev, test : gardés jusqu'à la fin (déduplication contre le train)
    hachages_train: set[int] = set()
    tables: dict[str, gzip.GzipFile] = {}
    stats = Counter()
    echecs = Counter()
    exemples_echecs = []
    lents = []
    pic_ouvrier = 0
    with mp.get_context("fork").Pool(ouvriers, initializer=initialiser, maxtasksperchild=500) as pool:
        for k_, r in enumerate(pool.imap(traiter_fichier, taches, chunksize=4)):
            stats.update(r["stats"])
            stats["fichiers"] += 1
            pic_ouvrier = max(pic_ouvrier, r.get("mémoire_mo", 0))
            if r["échec"]:
                echecs[r["échec"].split(":")[0]] += 1
                if len(exemples_echecs) < 20:
                    exemples_echecs.append((r["base"], r["fichier"], r["échec"]))
                continue
            lents.append((round(r["secondes"], 2), r["base"], r["fichier"]))
            if len(lents) > 200:
                lents = sorted(lents, reverse=True)[:20]
            if r["trous"]:
                if r["base"] not in tables:
                    tables[r["base"]] = gzip.open(SORTIE / f"fichiers-{r['base']}.jsonl.gz", "wt", encoding="utf-8", compresslevel=6)
                tables[r["base"]].write(json.dumps(dict(r["table"], côté=COTES[int(PREP[r["base"]]["cote"][r["fichier"]])]),
                                                   ensure_ascii=False, separators=(",", ":")) + "\n")
            cote = int(PREP[r["base"]]["cote"][r["fichier"]])
            if cote == 0:
                hachages_train.update(r["fonctions"])
                for t in r["trous"]:
                    t["côté"] = "train"
                    li = ligne_d_index(t, 0)
                    paquet(f"train-{r['base']}.jsonl.gz").ajouter(t, li)
                    index_lignes.append(li)
            else:
                reserve[cote].append(r)
            if k_ % 2000 == 0:
                ecoule = time.perf_counter() - debut
                journal(f"{k_ + 1}/{len(taches)} fichiers ({r['base']}), {len(index_lignes)} trous train, {ecoule:.0f} s, "
                        f"{len(index_lignes) / max(ecoule, 1e-9):.0f} trous/s, ouvrier au pic {pic_ouvrier} Mo")
    # dev et test : la déduplication (une fonction dont le texte est aussi dans un fichier de train est retirée), puis au plus
    # DEV_TEST_MAX trous de rang ≤ 3, fichier par fichier dans l'ordre du hachage de leur empreinte
    partage = {}
    for cote in (1, 2):
        nom = COTES[cote]
        res = sorted(reserve[cote], key=lambda r: h64(f"{GRAINE}:ordre:{PREP[r['base']]['empreinte'][r['fichier']]}:{r['base']}:{r['fichier']}"))
        garde, vus, retires_dup, hors_rang, hors_plafond, fichiers_pris = [], 0, 0, 0, 0, 0
        for r in res:
            dup = {hf for hf in r["fonctions"] if hf in hachages_train}
            trous = []
            for t in r["trous"]:
                vus += 1
                if t["fonction"]["empreinte"] in dup:
                    retires_dup += 1
                    continue
                if t["rang"] > TROUS_PRINCIPAUX:
                    hors_rang += 1
                    continue
                trous.append(t)
            if not trous:
                continue
            if len(garde) + len(trous) > DEV_TEST_MAX:
                hors_plafond += len(trous)
                continue
            fichiers_pris += 1
            garde += trous
        p = paquet(f"{nom}.jsonl.gz")
        for t in garde:
            t["côté"] = nom
            li = ligne_d_index(t, cote)
            p.ajouter(t, li)
            index_lignes.append(li)
        partage[nom] = {"fichiers du côté avec des trous": sum(1 for r in reserve[cote] if r["trous"]), "trous tirés": vus,
                        "retirés : fonction aussi dans le train": retires_dup, "retirés : rang > 3": hors_rang,
                        "retirés : au-delà du plafond": hors_plafond, "fichiers gardés": fichiers_pris, "trous gardés": len(garde)}
    for p in paquets.values():
        p.fermer()
    for g in tables.values():
        g.close()
    index = np.array([tuple(li) for li in index_lignes], dtype=INDEX_DTYPE)
    np.save(SORTIE / "index.npy", index)
    duree = time.perf_counter() - debut
    taille = sum(p.stat().st_size for p in SORTIE.iterdir() if p.is_file())
    manifeste = {
        "graine": GRAINE, "date": time.strftime("%Y-%m-%d %H:%M"), "bases": bases, "bases_sources": list(BASES_SOURCES), "sortes": list(SORTES), "taille_max": TAILLE_MAX,
        "instructions_min": INSTRUCTIONS_MIN, "trous_par_fonction": k, "trous_principaux": TROUS_PRINCIPAUX, "marque": MARQUE,
        "rang_min (P3-d : rangs écrits > rang_min)": rang_min, "côté train seulement": train_seulement,
        "origines": list(ORIGINES), "cotes": list(COTES), "paquets": noms_paquets, "index_dtype": [list(x) for x in INDEX_DTYPE.descr],
        "trous": int(len(index)), "trous du jeu principal (rang ≤ 3)": int((index["rang"] <= TROUS_PRINCIPAUX).sum()),
        "par côté": {COTES[c]: int((index["cote"] == c).sum()) for c in range(3)},
        "partage dev / test": partage, "exclus (évaluations)": dict(exclus_eval),
        "secondes": round(duree, 1), "trous par seconde": round(len(index) / duree, 1),
        "octets sur le disque": taille, "ouvriers": ouvriers, "ouvrier au pic, mémoire anonyme (Mo)": pic_ouvrier,
        "principal au pic, mémoire anonyme (Mo)": memoire_anonyme_mo(),
        "stats": dict(stats), "échecs de l'analyse": dict(echecs), "exemples d'échecs": exemples_echecs,
        "fichiers les plus lents": sorted(lents, reverse=True)[:10],
    }
    (SORTIE / "manifeste.json").write_text(json.dumps(manifeste, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifeste


# ═══════════════════════════════ le contrôle octet pour octet ═══════════════════════════════

def verifier(nombre: int = 10_000, journal=print) -> dict:
    """Tire `nombre` trous par hachage ; pour chacun, relit dans la BASE takalaya le texte du fichier (`Archive.source`), l'étendue de la
    fonction et celle du nœud retiré (`Archive.span`, par les ids de base enregistrés) ; vérifie que texte avec trou + texte supprimé =
    le texte de la fonction dans la base, octet pour octet, que le texte supprimé est celui du nœud retiré, et que chaque feuille de la
    cible se retrouve dans le texte supprimé."""
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous(SORTIE)
    n = len(jeu.index)
    ordre = sorted(range(n), key=lambda i: h64(f"{GRAINE}:vérifier:{i}"))[:nombre]
    corpus = Corpus(["stdlib", "tiers", "commitpackft"])
    bilan = Counter()
    exemples = []
    sources: dict = {}
    for t in jeu.lire(sorted(ordre)):
        b = corpus.par_nom[t["base"]]
        cle_ = (t["base"], t["fonction"]["fichier_calque"])
        if cle_ not in sources:
            if len(sources) > 2000:
                sources.clear()
            sources[cle_] = (b.a.source(t["fonction"]["fichier_calque"]) or "").encode("utf-8")
        src = sources[cle_]
        recompose = (t["texte_avec_trou"][:t["position"]] + t["texte_supprimé"] +
                     t["texte_avec_trou"][t["position"] + len(t["marque"]):]).encode("utf-8")
        fn = t["fonction"]
        etendue_fn = b.a.span(fn["calque"]) if fn["calque"] is not None else None
        ok_fn = etendue_fn is not None and src[etendue_fn[1]:etendue_fn[2]] == recompose
        etendue_trou = b.a.span(t["trou"]["noeud"]) if t["trou"]["noeud"] is not None else None
        ok_trou = (etendue_trou is not None and etendue_trou[0] == fn["fichier_calque"]
                   and src[etendue_trou[1]:etendue_trou[2]] == t["texte_supprimé"].encode("utf-8")
                   and etendue_trou[1] - etendue_fn[1] == len(t["texte_avec_trou"][:t["position"]].encode("utf-8")))
        ok_feuilles = all(fe["valeur"] in t["texte_supprimé"] for noeud in t["cible"] for fe in noeud["feuilles"]
                          if noeud["type"] != "ligne_vide")
        bilan["trous"] += 1
        bilan["fonction recomposée = base"] += ok_fn
        bilan["texte supprimé = étendue du nœud dans la base"] += ok_trou
        bilan["chaque feuille dans le texte supprimé"] += ok_feuilles
        if not (ok_fn and ok_trou and ok_feuilles) and len(exemples) < 10:
            exemples.append({"id": t["id"], "fonction": ok_fn, "trou": ok_trou, "feuilles": ok_feuilles})
    sortie = {"bilan": dict(bilan), "exemples d'écarts": exemples}
    (SORTIE / "verification.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(sortie, ensure_ascii=False))
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="le jeu de remplissage de trous au niveau des nœuds (P3)")
    parser.add_argument("--bases", nargs="*", default=list(BASES_SOURCES))
    parser.add_argument("--ouvriers", type=int, default=8)
    parser.add_argument("--limite", type=int, default=None, help="les N premiers fichiers de chaque base (essai)")
    parser.add_argument("--k", type=int, default=TROUS_MAX, help="trous par fonction au plus (le jeu principal : rang ≤ 3)")
    parser.add_argument("--verifier", type=int, default=0, help="seulement le contrôle octet pour octet sur N trous")
    parser.add_argument("--sortie", type=Path, default=None)
    parser.add_argument("--rang-min", type=int, default=0,
                        help="P3-d : n'écrire que les trous de rang > N (7 : les rangs 8+, absents du jeu de P3) ; exige --sortie")
    parser.add_argument("--train-seulement", action="store_true", help="P3-d : seuls les fichiers du côté train")
    arguments = parser.parse_args()
    global SORTIE
    if arguments.sortie:
        SORTIE = arguments.sortie
    if arguments.ouvriers > 8:
        sys.exit("au plus 8 ouvriers (d'autres agents calculent)")
    if arguments.verifier:
        verifier(arguments.verifier)
        return
    m = generer(arguments.bases, arguments.ouvriers, arguments.limite, arguments.k, journal=lambda s: print(s, flush=True),
                rang_min=arguments.rang_min, train_seulement=arguments.train_seulement)
    print(json.dumps({k: v for k, v in m.items() if k not in ("exemples d'échecs",)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
