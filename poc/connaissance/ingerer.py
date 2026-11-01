"""Le pas 2 de P2 : l'ingestion de la base de connaissance de code dans takalaya, une base par source.

À quoi ça sert : le pilote doit pouvoir POINTER `logging.getLogger` (le nœud `fonction getLogger` du calque `logging/__init__.py`) au lieu
de l'écrire lettre à lettre, et COPIER un sous-arbre de même forme vu ailleurs. Ces nœuds doivent donc exister dans une base. Ce module
écrit, avec l'analyseur Python de Cortex (`code_python.analyseur`, lu sans modification) et son traducteur vers takalaya V3
(`code_python.vers_v3.Traducteur`), quatre bases :

- `data/takalaya/code-stdlib.rkyv` : la bibliothèque standard de Python 3.13 (un projet `stdlib`, plus un talon par module écrit en C,
  `talons.py`) ;
- `data/takalaya/code-tiers.rkyv` : un projet par paquet tiers (`django`, `numpy`…, liste et licences dans `paquets.py`) ;
- `data/takalaya/code-commitpackft.rkyv` : les fichiers d'avant de CommitPackFT (partage du témoin), un projet par dépôt ;
- `data/takalaya/code-cortex.rkyv` : `poc/` (le projet `cortex-poc` de `vers_v3`).

Ce qu'on a physiquement, sur un cas : dans `code-stdlib.rkyv`, le projet `stdlib` contient le dossier `stdlib`, qui contient le dossier
`logging`, qui contient le fichier `__init__.py`, qui contient le calque `fonction getLogger` (ligne 2129) ; le projet dénote aussi chaque
module par son nom pointé (« logging » → le fichier `logging/__init__.py`, « logging.handlers » → `logging/handlers.py`), ce qui permet à
`recherche.resoudre_import` de trouver un module par une seule lecture `resolve_name`.

À côté de chaque base, un dossier `code-<base>.index/` (tableaux numpy, lus en mmap par `recherche.py`) :
- l'index des formes : pour chaque nœud composé (pas un calque), sa **forme** au sens de M1 (`mesures.couverture_code` : le type, les
  attributs non textuels, les rôles rang compris, à toute profondeur — deux sous-arbres de même forme ne diffèrent que par leurs feuilles de
  texte), et, pour chaque place de son vecteur de feuilles, une clé `(forme, longueur, rang, valeur)` hachée sur 64 bits. Exemple : l'appel
  `logging.getLogger(__name__)` a 3 feuilles (`logging`, `getLogger`, `__name__`) : 3 clés, et une entrée de forme. Deux formes par nœud,
  comme M1 : le sous-arbre entier (jusqu'à 12 feuilles) et le nœud à un niveau (ses propres textes et l'empreinte de chaque enfant) ;
- l'index des mots : chaque nom lié (fonction, classe, variable, paramètre, module), coupé en mots (`getLogger` → get, logger,
  getlogger), pour `recherche.chercher` ;
- `fichiers.json` : chaque fichier (projet, chemin, calque, numéro de CommitPackFT et côté du partage, talon ou non).

Parallélisme : l'analyse (le plus long) tourne dans des ouvriers (≤ 8, `poc/lancer.sh`) ; un seul processus écrit la base, dans l'ordre des
unités (un projet), donc deux ingestions donnent les mêmes octets.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m connaissance.ingerer --base stdlib --ouvriers 8` (puis tiers, commitpackft,
cortex) ; `--sortie` pour écrire ailleurs (le contrôle du déterminisme).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import re
import resource
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from connaissance.sources import (BASES, PAQUETS_TELECHARGES, RACINE_POC, SITE_PACKAGES, STDLIB, fichiers_stdlib, lignes_commitpackft,  # noqa: F401
                                  nom_de_depot, partage_commitpackft)
from code_python.analyseur import PROJETS, Projet
from code_python.differences import DERIVES, Arbre
from code_python.differences import Noeud as NoeudArbre
from code_python.vers_v3 import FAMILLES, Traducteur, memoire_residente_mo
from mesures.couverture_code import FEUILLES_MAX, feuilles, forme_a_un_niveau, formes

BASES_CONNUES = ("stdlib", "tiers-<k>", "commitpackft", "cortex")
MOT = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
PRIORITE = {"module": 0, "définition": 1, "fichier": 2, "local": 3}


# ═══════════════════════════════ les clés ═══════════════════════════════

def cle(objet) -> int:
    """Une clé de 64 bits : blake2b du `repr` (le même calcul dans l'ingestion et dans la recherche).

    Exemple : `cle(("s", "a3f…", 3, 1, "getLogger"))` → un entier < 2⁶⁴, toujours le même."""
    return int.from_bytes(hashlib.blake2b(repr(objet).encode("utf-8"), digest_size=8).digest(), "little")


def mots_de(etiquette: str) -> list[str]:
    """Les mots d'un nom, en minuscules : ses morceaux en casse de chameau et autour des `_` et des `.`, plus le nom entier.

    Exemple : « getLogger » → [« get », « logger », « getlogger »] ; « logging.handlers » → [« logging », « handlers »,
    « logging.handlers »] ; « HTTPServer » → [« http », « server », « httpserver »]."""
    vus = []
    for morceau in MOT.findall(etiquette):
        m = morceau.lower()
        if m not in vus:
            vus.append(m)
    entier = etiquette.lower()
    if entier not in vus:
        vus.append(entier)
    return vus


# ═══════════════════════════════ les unités (un projet chacune) ═══════════════════════════════

def unites_stdlib() -> list[dict]:
    """Une unité : toute la bibliothèque standard (la résolution entre fichiers demande un seul projet), avec les talons des modules en C."""
    from connaissance.inventaire import modules_en_c
    sources = {"stdlib/" + r: str(p) for r, p in fichiers_stdlib().items()}
    talons = [m for m in modules_en_c() if not re.match(r"^_?(test|xx)|_ctypes_test", m)]     # les modules de test de CPython : non
    return [{"nom": "stdlib", "modules": "stdlib", "sources": sources, "talons": talons, "meta": {}, "depuis_disque": True}]


def paquets_gardes() -> list[str]:
    """Les paquets tiers gardés par `paquets.py` (licence permise, source présente, dans le budget), dans l'ordre de l'inventaire."""
    from connaissance.paquets import HORS_BUDGET
    fiches = json.loads((RACINE_POC / "data" / "connaissance" / "paquets.json").read_text(encoding="utf-8"))
    return [nom for nom, f in fiches.items() if "écarté" not in f and nom not in HORS_BUDGET]


def unites_tiers(noms: list[str] | None = None) -> list[dict]:
    """Une unité par paquet : `tiers/<chemin relatif au dossier parent du paquet>` ; un `.pyi` seul (module écrit en C décrit par son
    talon officiel) est lu comme un `.py`."""
    from connaissance.paquets import fichiers_du_paquet
    sortie = []
    for nom in noms or paquets_gardes():
        fichiers, origine = fichiers_du_paquet(nom)
        sources, meta = {}, {}
        for relatif, p in sorted(fichiers.items()):
            cle_ = "tiers/" + (relatif[:-1] if relatif.endswith(".pyi") else relatif)
            sources[cle_] = str(p)
            meta[cle_] = {"origine": origine, **({"pyi": True} if relatif.endswith(".pyi") else {})}
        if sources:
            sortie.append({"nom": nom, "modules": "tiers", "sources": sources, "talons": [], "meta": meta, "depuis_disque": True})
    return sortie


def unites_commitpackft() -> list[dict]:
    """Une unité par dépôt de CommitPackFT (les fichiers d'avant du partage du témoin) ; un même chemin vu à deux commits va dans une
    variante du dépôt (`dépôt@2`), pour qu'un projet n'ait qu'une version de chaque fichier. Ordre : les dépôts triés par nom."""
    cotes = partage_commitpackft()
    lignes = lignes_commitpackft(set(cotes))
    par_depot: dict[str, list[int]] = defaultdict(list)
    for n, l in lignes.items():
        par_depot[nom_de_depot(l["repos"])].append(n)
    sortie = []
    for depot in sorted(par_depot):
        variantes: list[dict] = []
        for n in sorted(par_depot[depot]):
            chemin = lignes[n]["old_file"]
            for v in variantes:
                if chemin not in v["chemins"]:
                    break
            else:
                v = {"chemins": {}}
                variantes.append(v)
            v["chemins"][chemin] = n
        for k, v in enumerate(variantes, 1):
            nom = depot if k == 1 else f"{depot}@{k}"
            sources, meta = {}, {}
            for chemin, n in sorted(v["chemins"].items()):
                cle_ = f"{nom}/{chemin}"
                sources[cle_] = lignes[n]["old_contents"]
                meta[cle_] = {"numero": n, "côté": cotes[n], "commit": lignes[n]["commit"]}
            sortie.append({"nom": nom, "modules": nom, "sources": sources, "talons": [], "meta": meta})
    return sortie


def unites_cortex() -> list[dict]:
    """Le projet `cortex-poc` de l'analyseur (le dossier `poc/` d'aujourd'hui, hors `poc/data`)."""
    config = PROJETS["cortex-poc"]
    projet = Projet("cortex-poc")
    sources = {str(p.relative_to(config["racine"])): str(p) for p in projet.lister()}
    return [{"nom": "cortex-poc", "modules": config["modules"], "sources": sources, "talons": [], "meta": {}, "racine": str(config["racine"]),
             "depuis_disque": True}]


CAPACITE_TIERS = 1_700_000      # lignes par base de paquets tiers : la base ≈ 2 Go, le principal ≈ 8 Go au pic (mesuré sur la stdlib)


def parties_tiers(capacite: int = CAPACITE_TIERS) -> list[list[str]]:
    """Les paquets tiers gardés, coupés en parties de moins de `capacite` lignes, dans l'ordre de l'inventaire (une partie est pleine
    quand le paquet suivant la ferait déborder ; un paquet plus gros que la capacité est seul dans sa partie). Chaque partie est une base
    `code-tiers-<k>.rkyv` : une seule base des 4,9 millions de lignes demanderait ≈ 20 Go au processus qui écrit.

    Exemple : [[« django », « setuptools », …], [« torch », …], …]."""
    from connaissance.paquets import fichiers_du_paquet
    fiches = json.loads((RACINE_POC / "data" / "connaissance" / "paquets.json").read_text(encoding="utf-8"))
    parties: list[list[str]] = [[]]
    pleines = [0]
    for nom in paquets_gardes():
        lignes = fiches[nom].get("lignes") or sum(Path(p).read_bytes().count(b"\n") for p in fichiers_du_paquet(nom)[0].values())
        if parties[-1] and pleines[-1] + lignes > capacite:
            parties.append([])
            pleines.append(0)
        parties[-1].append(nom)
        pleines[-1] += lignes
    return parties


def unites(base: str, limite: int | None = None) -> list[dict]:
    if base.startswith("tiers-"):
        liste = unites_tiers(parties_tiers()[int(base.split("-")[1]) - 1])
    else:
        liste = {"stdlib": unites_stdlib, "tiers": unites_tiers, "commitpackft": unites_commitpackft, "cortex": unites_cortex}[base]()
    return liste[:limite] if limite else liste


# ═══════════════════════════════ dans un ouvrier : l'analyse ═══════════════════════════════

def arbre_depuis_le_projet(projet: Projet, analyse) -> Arbre:
    """L'arbre d'un fichier d'un projet analysé, construit comme `differences.arbre_du_fichier` le construit pour un fichier seul
    (attributs dérivés retirés, nom du calque fichier retiré, parents, ordre préfixe, empreintes) : les formes de M1 s'y calculent à
    l'identique (vérifié par `tests/test_connaissance.py`)."""
    noeuds: dict[int, NoeudArbre] = {}
    a_voir = [analyse.id]
    while a_voir:
        identifiant = a_voir.pop()
        n = projet.noeuds[identifiant]
        attributs = {k: v for k, v in n.attributs.items() if k not in DERIVES and not (n.est_calque and k == "nom" and n.type == "fichier")}
        noeuds[identifiant] = NoeudArbre(identifiant, n.type, attributs, list(n.parties), n.calque, n.debut, n.fin, n.est_calque)
        for _, enfant in n.parties:
            if enfant not in noeuds:
                a_voir.append(enfant)
    for noeud in noeuds.values():
        for _, enfant in noeud.parties:
            noeuds[enfant].parent = noeud.id
    arbre = Arbre(analyse.id, noeuds, analyse.source.decode("utf-8"))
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


def cles_de_forme(arbre: Arbre) -> tuple[list[int], list[int], list[int], list[int]]:
    """Les entrées d'index d'un fichier : (clés de place, nœuds), (clés de forme, nœuds). Une clé de place est
    `cle((sorte, forme, longueur, rang, valeur))`, une clé de forme `cle((sorte, forme, longueur))` ; sorte « s » pour le sous-arbre
    entier (0 < feuilles ≤ 12), « 1 » pour le nœud à un niveau — les deux formes de `mesures.couverture_code`."""
    f = formes(arbre)
    places, noeuds_places, cles_formes, noeuds_formes = [], [], [], []
    for n, (forme, k) in f.items():
        noeud = arbre.noeuds[n]
        if not noeud.parties or noeud.est_calque:
            continue
        if 0 < k <= FEUILLES_MAX:
            valeurs = tuple(v for _, _, v in feuilles(arbre, n))
            for rang, v in enumerate(valeurs):
                places.append(cle(("s", forme, len(valeurs), rang, v)))
                noeuds_places.append(n)
            cles_formes.append(cle(("s", forme, len(valeurs))))
            noeuds_formes.append(n)
        forme1, vecteur = forme_a_un_niveau(arbre, n)
        for rang, v in enumerate(vecteur):
            places.append(cle(("1", forme1, len(vecteur), rang, v)))
            noeuds_places.append(n)
        cles_formes.append(cle(("1", forme1, len(vecteur))))
        noeuds_formes.append(n)
    return places, noeuds_places, cles_formes, noeuds_formes


def lire_sources(unite: dict) -> dict[str, bytes]:
    """Les octets de chaque fichier d'une unité : lus sur le disque (`depuis_disque` : la valeur est un chemin) ou donnés en texte."""
    if unite.get("depuis_disque"):
        return {chemin: Path(source).read_bytes() for chemin, source in unite["sources"].items()}
    return {chemin: source.encode("utf-8") for chemin, source in unite["sources"].items()}


def analyser_unite(unite: dict) -> dict:
    """Dans un ouvrier : l'analyse d'un projet, ses opérations, ses modules, l'index de ses formes, ses mots, les types de ses
    attributs. Les talons : chaque module en C nommé par l'unité, et chaque fichier que l'analyseur refuse et dont le module s'importe."""
    from connaissance.talons import talon
    debut = time.perf_counter()
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    sources = lire_sources(unite)
    meta = {k: dict(v) for k, v in unite["meta"].items()}
    prefixe = unite["modules"]
    for module in unite["talons"]:
        chemin = f"{prefixe}/{module.replace('.', '/')}.py"
        if chemin in sources:
            continue
        texte = talon(module)
        if texte is not None:
            sources[chemin] = texte.encode("utf-8")
            meta[chemin] = {"talon": True}
    racine = Path(unite.get("racine") or "/nonexistent")
    config = {"racine": racine, "dossier": prefixe, "modules": prefixe, "exclus": []}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        projet = Projet(unite["nom"], config).analyser(sources=sources)
        if unite["talons"] and projet.echecs:            # un fichier refusé (typing.py, PEP 695) : son talon à sa place
            remplaces = 0
            for chemin in sorted(projet.echecs):
                module = chemin[len(prefixe) + 1:-3].replace("/", ".").removesuffix(".__init__")
                texte = talon(module)
                if texte is not None:
                    sources[chemin] = texte.encode("utf-8")
                    meta[chemin] = {"talon": True, "remplace": projet.echecs[chemin]}
                    remplaces += 1
            if remplaces:
                projet = Projet(unite["nom"], config).analyser(sources=sources)
    duree_analyse = time.perf_counter() - debut
    operations = projet.operations()
    # les fichiers, leurs formes
    fichiers, places, n_places, f_places, cles_f, n_f, f_f = [], [], [], [], [], [], []
    for i, (chemin, analyse) in enumerate(sorted(projet.fichiers.items())):
        fichiers.append({"chemin": chemin, "calque": analyse.id, **meta.get(chemin, {}),
                         "lignes": analyse.source.count(b"\n")})
        try:
            p, np_, c, nc = cles_de_forme(arbre_depuis_le_projet(projet, analyse))
        except RecursionError:
            continue
        places += p
        n_places += np_
        f_places += [i] * len(p)
        cles_f += c
        n_f += nc
        f_f += [i] * len(c)
    # les mots : modules, définitions, noms liés
    mots, n_mots, rang_mots, etiquettes = [], [], [], []
    index_etiquette: dict[str, int] = {}

    def ajouter_mot(etiquette: str, noeud: int, rang: int) -> None:
        if etiquette not in index_etiquette:
            index_etiquette[etiquette] = len(etiquettes)
            etiquettes.append(etiquette)
        for m in mots_de(etiquette):
            mots.append(cle(m))
            n_mots.append(noeud)
            rang_mots.append(rang * (1 << 24) + index_etiquette[etiquette])
    modules = {}
    for pointe, identifiant in sorted(projet.modules.items()):
        modules[pointe] = identifiant
        ajouter_mot(pointe, identifiant, PRIORITE["module"])
    exclus = {projet.calque_natifs, projet.calque_externes}
    for etiquette, symbole, calque in projet.denotations:
        if calque in exclus:
            continue
        noeud = projet.noeuds[symbole]
        if noeud.est_calque and noeud.type in ("fonction", "classe"):
            rang = PRIORITE["définition"]
        elif calque in projet.noeuds and projet.noeuds[calque].type == "fichier":
            rang = PRIORITE["fichier"]
        else:
            rang = PRIORITE["local"]
        ajouter_mot(etiquette, symbole, rang)
    # les types des attributs (pour relire une forme depuis la base : un nombre, un booléen, un texte)
    types_attributs: dict[str, set] = defaultdict(set)
    for n in projet.noeuds.values():
        for k, v in n.attributs.items():
            types_attributs[k].add(type(v[0]).__name__ + "[]" if isinstance(v, list) and v else type(v).__name__)
    return {"nom": unite["nom"], "operations": operations, "echecs": projet.echecs, "modules": modules, "fichiers": fichiers,
            "places": np.array(places, dtype=np.uint64), "noeuds_places": np.array(n_places, dtype=np.int64),
            "fichiers_places": np.array(f_places, dtype=np.int32), "formes": np.array(cles_f, dtype=np.uint64),
            "noeuds_formes": np.array(n_f, dtype=np.int64), "fichiers_formes": np.array(f_f, dtype=np.int32),
            "mots": np.array(mots, dtype=np.uint64), "noeuds_mots": np.array(n_mots, dtype=np.int64),
            "rangs_mots": np.array(rang_mots, dtype=np.int64), "etiquettes": etiquettes,
            "types_attributs": {k: sorted(v) for k, v in types_attributs.items()},
            "noeuds": len(projet.noeuds), "lignes": sum(f["lignes"] for f in fichiers), "secondes_analyse": round(duree_analyse, 2),
            "secondes_ouvrier": round(time.perf_counter() - debut, 2),
            "memoire_ouvrier_mo": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}


# ═══════════════════════════════ dans le processus principal : l'écriture ═══════════════════════════════

class TraducteurDeCorpus(Traducteur):
    """Le traducteur de `vers_v3`, pour des milliers de projets dans une base : le schéma déclaré une fois (les projets suivants n'ajoutent
    que leurs rôles de rang neufs, `argument#41`), les règles d'attributs écrites une fois par (type, clé)."""

    def __init__(self, tk):
        super().__init__(tk)
        self.regles_attributs_vues: set = set()

    def declarer(self, operations: list[dict]) -> None:
        if self.schema is None:
            super().declarer(operations)
            return
        for o in operations:
            if o["op"] == "declarer_role":
                self.role(o["role"])

    def regles_d_attributs(self, operations: list[dict]) -> None:
        accepte, ordonne = self.m.vocabulary_id("accepte"), self.m.vocabulary_id("ordonné")
        vus = set()
        for o in operations:
            if o["op"] == "creer_noeud":
                for k, v in (o.get("attributs") or {}).items():
                    vus.add((o["type"], k, isinstance(v, list)))
        for type_, k, liste in sorted(vus - self.regles_attributs_vues):
            self.regle(self.types[type_], ordonne if liste else accepte, self.role("attribut:" + k))
        self.regles_attributs_vues |= vus


def ecrire_base(base: str, liste: list[dict], sortie: Path, ouvriers: int, journal=print) -> dict:
    """Analyse les unités dans `ouvriers` processus, écrit la base dans l'ordre des unités, sauve la base et son index ; rend le rapport."""
    import takalaya as tk
    debut = time.perf_counter()
    t = TraducteurDeCorpus(tk)
    index_dossier = sortie.with_suffix(".index")
    index_dossier.mkdir(parents=True, exist_ok=True)
    accus = defaultdict(list)
    fichiers_table: list[dict] = []
    etiquettes: list[str] = []
    types_attributs: dict[str, set] = defaultdict(set)
    calques_attributs: set = set()
    bilan = Counter()
    echecs: dict[str, str] = {}
    secondes_traduction = 0.0
    pic_principal = 0.0
    lourds = []
    with mp.get_context("fork").Pool(ouvriers, maxtasksperchild=200) as pool:
        for k, r in enumerate(pool.imap(analyser_unite, liste, chunksize=1 if len(liste) < 200 else 16)):
            t0 = time.perf_counter()
            nom = r["nom"]
            t.traduire_operations(nom, r["operations"])
            ids = t.ids[nom]
            projet_v3 = ids[1]
            for pointe, aid in r["modules"].items():
                t.m.denote_in_calque(projet_v3, pointe, ids[aid])
            for o in r["operations"]:
                if o["op"] == "creer_calque" and o.get("attributs"):
                    for cle_, v in o["attributs"].items():
                        calques_attributs.add((o["type"], cle_, isinstance(v, list)))
            decalage = len(fichiers_table)
            for f in r["fichiers"]:
                fichiers_table.append({"projet": nom, **f, "calque": ids[f["calque"]]})
            convertir = np.vectorize(lambda a: ids[a], otypes=[np.uint32]) if len(ids) else None
            for cle_ in ("places", "formes"):
                noeuds = r["noeuds_" + cle_]
                if len(noeuds):
                    accus[cle_].append(r[cle_])
                    accus["noeuds_" + cle_].append(convertir(noeuds))
                    accus["fichiers_" + cle_].append((r["fichiers_" + cle_] + decalage).astype(np.uint32))
            if len(r["noeuds_mots"]):
                accus["mots"].append(r["mots"])
                accus["noeuds_mots"].append(convertir(r["noeuds_mots"]))
                rangs = r["rangs_mots"]
                accus["rangs_mots"].append(((rangs >> 24) << 32) + (rangs & ((1 << 24) - 1)) + len(etiquettes))
                etiquettes.extend(r["etiquettes"])
            for cle_, v in r["types_attributs"].items():
                types_attributs[cle_].update(v)
            echecs.update({f"{nom}:{c}": e for c, e in r["echecs"].items()})
            bilan["unités"] += 1
            bilan["nœuds de l'analyseur"] += r["noeuds"]
            bilan["opérations"] += len(r["operations"])
            bilan["lignes analysées"] += r["lignes"]
            bilan["fichiers analysés"] += len(r["fichiers"])
            bilan["secondes d'analyse (somme des ouvriers)"] += r["secondes_ouvrier"]
            lourds.append((r["secondes_ouvrier"], nom, r["memoire_ouvrier_mo"], r["lignes"]))
            del t.ids[nom]
            t.noeuds_du_fichier.clear()
            t.fichiers[nom] = {}
            secondes_traduction += time.perf_counter() - t0
            pic_principal = max(pic_principal, memoire_residente_mo())
            if k % 500 == 0 or len(liste) < 50:
                journal(f"{k + 1}/{len(liste)} {nom} : {r['lignes']} lignes, analyse {r['secondes_ouvrier']} s, ouvrier "
                        f"{r['memoire_ouvrier_mo']} Mo ; principal {memoire_residente_mo():.0f} Mo, ids {t.m.allocated()}")
    t.regles_d_attributs_des_calques([{"op": "creer_calque", "type": ty, "attributs": {c: ([0] if li else 0)}}
                                      for ty, c, li in sorted(calques_attributs)])
    t1 = time.perf_counter()
    t.m.save(str(sortie))
    secondes_sauvegarde = time.perf_counter() - t1
    # l'index : trié par clé puis par nœud
    rapport_index = {}
    for cle_ in ("places", "formes"):
        if accus[cle_]:
            cles = np.concatenate(accus[cle_])
            noeuds = np.concatenate(accus["noeuds_" + cle_])
            fich = np.concatenate(accus["fichiers_" + cle_])
            ordre = np.lexsort((noeuds, cles))
            np.save(index_dossier / f"{cle_}.npy", cles[ordre])
            np.save(index_dossier / f"noeuds_{cle_}.npy", noeuds[ordre])
            np.save(index_dossier / f"fichiers_{cle_}.npy", fich[ordre])
            rapport_index[cle_] = int(len(cles))
    if accus["mots"]:
        cles = np.concatenate(accus["mots"])
        noeuds = np.concatenate(accus["noeuds_mots"])
        rangs = np.concatenate(accus["rangs_mots"]).astype(np.int64)
        ordre = np.lexsort((noeuds, rangs, cles))
        np.save(index_dossier / "mots.npy", cles[ordre])
        np.save(index_dossier / "noeuds_mots.npy", noeuds[ordre])
        np.save(index_dossier / "rangs_mots.npy", rangs[ordre])
        rapport_index["mots"] = int(len(cles))
    (index_dossier / "etiquettes.json").write_text(json.dumps(etiquettes, ensure_ascii=False), encoding="utf-8")
    (index_dossier / "fichiers.json").write_text(json.dumps(fichiers_table, ensure_ascii=False), encoding="utf-8")
    (index_dossier / "types_attributs.json").write_text(json.dumps({k: sorted(v) for k, v in sorted(types_attributs.items())},
                                                                   ensure_ascii=False, indent=0), encoding="utf-8")
    enfants = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
    lourds.sort(reverse=True)
    rapport = {"base": base, "fichier": str(sortie), "taille_mo": round(sortie.stat().st_size / 1e6, 1),
               "index_mo": round(sum(f.stat().st_size for f in index_dossier.iterdir()) / 1e6, 1),
               "ids alloués": t.m.allocated(), "secondes": round(time.perf_counter() - debut, 1),
               "secondes de traduction (principal)": round(secondes_traduction, 1), "secondes de sauvegarde": round(secondes_sauvegarde, 1),
               "ouvriers": ouvriers, "mémoire du principal au pic (Mo)": round(max(pic_principal, memoire_residente_mo())),
               "mémoire du principal, ru_maxrss (Mo)": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
               "mémoire d'un ouvrier au pic (Mo)": enfants, "bilan": dict(bilan), "bilan de la traduction": dict(t.bilan),
               "échecs de l'analyseur": len(echecs), "échecs (20 premiers)": dict(list(sorted(echecs.items()))[:20]),
               "talons": sum(1 for f in fichiers_table if f.get("talon")), "index": rapport_index,
               "unités les plus lentes": [{"secondes": s, "unité": n, "mémoire Mo": m, "lignes": l} for s, n, m, l in lourds[:10]]}
    (index_dossier / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    return rapport


def main() -> None:
    parser = argparse.ArgumentParser(description="la base de connaissance de code : une base takalaya par source")
    parser.add_argument("--base", required=True, help="stdlib, tiers-1, tiers-2…, commitpackft, cortex")
    parser.add_argument("--ouvriers", type=int, default=8)
    parser.add_argument("--sortie", type=Path, default=None)
    parser.add_argument("--limite", type=int, default=None, help="les n premières unités (essai)")
    parser.add_argument("--paquets", nargs="*", default=None, help="tiers : ces paquets seulement")
    arguments = parser.parse_args()
    if arguments.ouvriers > 8:
        sys.exit("au plus 8 ouvriers (deux autres agents calculent)")
    sortie = arguments.sortie or BASES / f"code-{arguments.base}.rkyv"
    if arguments.base == "tiers" and arguments.paquets:
        liste = unites_tiers(arguments.paquets)
    else:
        liste = unites(arguments.base, arguments.limite)
    print(f"{arguments.base} : {len(liste)} unités, {sum(len(u['sources']) for u in liste)} fichiers → {sortie}", flush=True)
    rapport = ecrire_base(arguments.base, liste, sortie, arguments.ouvriers, journal=lambda s: print(s, flush=True))
    print(json.dumps({k: v for k, v in rapport.items() if k not in ("échecs (20 premiers)",)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
