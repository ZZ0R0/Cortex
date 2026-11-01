"""M1 refaite après P2 : les valeurs neuves d'un commit que la base de connaissance de code rend pointables ou copiables.

À quoi ça sert : M1 (`couverture_code.py`, rapport `2026-11-01-mesures-couverture-familles.md`) a classé chaque valeur neuve des commits de
CommitPackFT dev / test et de Cortex en (a) nom visible, (b) bibliothèque standard par introspection, (c) copie d'une forme du fichier,
du dépôt ou de CommitPackFT, (d) message, (e) nom nouveau, (f) irréductible. P2 a écrit la bibliothèque standard, 131 paquets tiers,
CommitPackFT et Cortex dans des bases takalaya (`connaissance/ingerer.py`). Cette mesure refait (b) et (c) EN LISANT CES BASES
(`connaissance/recherche.Corpus`), sans modifier `couverture_code.py` (elle en importe les fonctions) :

- **(b+) pointable par la base** : une valeur qu'aucune voie de M1 ne couvre, mais qui est le nom d'un nœud trouvé par la base :
  un module (`pyof.foundation.basic_types` → le fichier du dépôt dans `code-commitpackft.rkyv`), un nom importé
  (`from django.db import models`), l'attribut d'un module résolu par les imports du fichier (`models.CharField` → la classe de Django
  dans `code-tiers-1.rkyv`), le mot-clé d'un appel dont l'appelé est une fonction ou une classe de la base (`CharField(max_length=…)` →
  le paramètre `max_length` de `CharField.__init__`). Trois origines comptées à part : bibliothèques (stdlib et tiers), le même dépôt
  (CommitPackFT, autre fichier que celui du commit), Cortex (pour le jeu Cortex : borne haute, la base est le `poc/` d'aujourd'hui, qui
  contient la suite des commits mesurés).
- **(c4) copiable depuis les bibliothèques** : la même requête de copie que M1 (`couverture_code.sources_de_copie` : le sous-arbre
  jusqu'à 12 feuilles et le nœud à un niveau ; au plus 2 places différentes ; la valeur à la même place ; ancrée = au moins une autre place
  égale), cherchée dans l'index des formes des bases stdlib et tiers (`code-*.index/places.npy`).
- **contrôle** : la copie depuis la base CommitPackFT, avec les gardes de M1 contre la fuite (`couverture_code.niveau_de_copie`), doit
  retrouver (c2) et (c3) de M1, calculés en relisant les fichiers : le taux d'accord est rapporté.

L'ordre des catégories reste celui de M1, (b+) juste après (b), (c4) juste après (c3) : a1, a2, b, b+, c1, c2, c3, c4, d1, d2, e, f.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m mesures.couverture_corpus --ouvriers 6` → `data/mesures/couverture_corpus.*`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from mesures import couverture_code as m1  # noqa: E402
from mesures.couverture_code import (GRAINE, MESURES, Contexte, formes, lignes_ajoutees, sources_de_copie,  # noqa: E402
                                     valeurs_situees)

CATEGORIES = ("a1", "a2", "b", "b+", "c1", "c2", "c3", "c4", "d1", "d2", "e", "f")
PLAFOND_CANDIDATS = 300_000
JEUX = ("commitpackft-dev", "commitpackft-test", "cortex")

_ETAT: dict = {}


def corpus(avec_cortex: bool = False):
    """Les bases de code, ouvertes une fois par processus (après le fork : chaque ouvrier a ses propres archives). Sans Cortex par
    défaut : la base `code-cortex.rkyv` est le `poc/` d'aujourd'hui, qui contient la suite des commits de Cortex mesurés ; elle ne sert
    qu'à la variante « + cortex » (borne haute) du jeu Cortex."""
    cle_ = "corpus avec cortex" if avec_cortex else "corpus"
    if cle_ not in _ETAT:
        from connaissance.recherche import Corpus
        _ETAT[cle_] = Corpus() if avec_cortex else Corpus(["stdlib", "tiers", "commitpackft"])
    return _ETAT[cle_]


def depot_de(paquet: dict) -> str | None:
    """Le nom du projet de CommitPackFT d'un fichier (`connaissance.sources.nom_de_depot` de sa ligne), rien pour Cortex."""
    if paquet.get("source") == "git":
        return None
    from connaissance.sources import nom_de_depot
    return nom_de_depot(_ETAT["repos"][paquet["numero"]])


# ═══════════════════════════════ (b+) le pointage par la base ═══════════════════════════════

def fichier_du_noeud(c, gid: int) -> dict | None:
    """L'entrée de `fichiers.json` du fichier qui contient un nœud."""
    b, n = c.bases[gid >> 40], gid & ((1 << 40) - 1)
    calques = b.a.calque_path(n if b.est_calque(n) else (b.a.calque_parent(n) or n))
    for k in calques:
        if k in b.fichier_par_calque:
            return b.fichiers[b.fichier_par_calque[k]]
    return None


def origine(c, gid: int, paquet: dict) -> str | None:
    """« bibliothèque », « dépôt », « cortex », ou rien si le nœud est dans le fichier même du commit (sa version d'avant : aucun apport)
    ou dans une autre version du même fichier."""
    b = c.bases[gid >> 40]
    if b.nom == "stdlib" or b.nom.startswith("tiers"):
        return "bibliothèque"
    if b.nom == "cortex":
        return "cortex"
    f = fichier_du_noeud(c, gid)
    if f is not None and f.get("numero") is not None:
        ligne = _ETAT["corpus_m1"].get(f["numero"])
        if f["numero"] == paquet.get("numero") or (ligne and ligne["base"] == paquet["chemin"].rsplit("/", 1)[-1]):
            return None
    return "dépôt"


def parametres(c, gid: int) -> set[str]:
    """Les noms des paramètres d'une fonction (`paramètre#k`), ou de la méthode `__init__` d'une classe (et de ses classes de base
    trouvées dans la base, un niveau)."""
    b, n = c.bases[gid >> 40], gid & ((1 << 40) - 1)
    t = b.type_de(n)
    if t == "classe":
        init = b.a.resolve_name("__init__", n)
        if init is not None and b.a.calque_parent(init) == n:
            return parametres(c, (b.numero << 40) | init)
        return set()
    if t != "fonction":
        return set()
    sortie, rang = set(), 1
    while True:
        cibles = b.sortants(n, f"paramètre#{rang}")
        if not cibles:
            break
        for p in cibles:
            nom = b.attribut(p, "nom")
            if nom:
                sortie.add(nom)
        rang += 1
    return sortie


def pointage(ctx: Contexte, v: dict, paquet: dict) -> tuple[str | None, dict | None]:
    """(origine, description du nœud) si la valeur est le nom d'un nœud de la base (b+), sinon (rien, rien) : d'abord sans Cortex ;
    pour le jeu Cortex, ensuite avec la base Cortex (origine « cortex »)."""
    o, d = pointage_dans(corpus(), ctx, v, paquet)
    if o is None and paquet.get("source") == "git":
        o, d = pointage_dans(corpus(avec_cortex=True), ctx, v, paquet)
        if o is not None and o != "cortex":
            o, d = None, None                  # trouvé hors de Cortex avec la base Cortex : seulement à travers elle, compté « cortex »
    return o, d


def pointage_dans(c, ctx: Contexte, v: dict, paquet: dict) -> tuple[str | None, dict | None]:
    depot = depot_de(paquet)
    n = ctx.apres.noeuds.get(v["nœud"])
    if n is None:
        return None, None
    sorte = m1.sorte_de_valeur(ctx.apres, v)
    valeur = v["valeur"]
    candidats: list[int] = []
    if sorte == "module" and m1.MODULE.match(valeur):
        g = c.module(valeur, depot)
        if g is None and "." in valeur:          # `os.path` : pas un fichier, un nom de `os` (la variable liée à posixpath)
            g = c.chemin(valeur.split("."), depot)
        if g is not None:
            candidats.append(g)
    elif sorte == "nom importé":
        module = ctx._module_de_l_import(n)
        if module:
            g = c.resoudre_import(module, valeur, depot)
            if g is not None:
                candidats.append(g)
    elif sorte in ("attribut", "définition") and n.type == "attribut":
        objet = dict(n.parties).get("objet")
        base = ctx.chemin_de(objet) if objet is not None else None
        if base:                               # `builtins.str` : le talon `builtins.py` de la stdlib (classe str, méthode join)
            g = c.resoudre_import(base, valeur, depot)
            if g is not None:
                candidats.append(g)
    elif sorte == "mot-clé" and n.parent is not None and ctx.apres.noeuds[n.parent].type == "appel":
        appelee = dict(ctx.apres.noeuds[n.parent].parties).get("fonction")
        chemin = ctx.chemin_de(appelee) if appelee is not None else None
        if chemin:
            g = c.chemin(chemin.split("."), depot)
            if g is not None and valeur in parametres(c, g):
                candidats.append(g)
    for g in candidats:
        o = origine(c, g, paquet)
        if o is not None:
            return o, c.decrire(g)
    return None, None


# ═══════════════════════════════ (c4) la copie depuis les bases ═══════════════════════════════

def sources_dans_la_base(b, sorte: str, forme: str, vals: tuple, rang: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Dans une base : les nœuds de même forme dont la place `rang` porte la valeur cherchée et qui ont au plus 2 places différentes ;
    rend (nœuds, fichiers, ancrée) — ancrée : au moins 2 places égales (la valeur et une autre), la règle de M1 (`IndexDeCopie`)."""
    from connaissance.ingerer import cle
    places, noeuds, fichiers = b.index["places"], b.index["noeuds_places"], b.index["fichiers_places"]
    L = len(vals)

    def plage(r: int) -> tuple[int, int]:
        k = np.uint64(cle((sorte, forme, L, r, vals[r])))
        return int(np.searchsorted(places, k, "left")), int(np.searchsorted(places, k, "right"))
    lo, hi = plage(rang)
    if hi == lo:
        return np.empty(0, np.uint32), np.empty(0, np.uint32), np.empty(0, bool)
    hi = min(hi, lo + PLAFOND_CANDIDATS)
    cand, cand_f = np.asarray(noeuds[lo:hi]), np.asarray(fichiers[lo:hi])
    compte = np.ones(len(cand), np.int64)
    for r in range(L):
        if r == rang:
            continue
        a, z = plage(r)
        if z > a:
            p = np.asarray(noeuds[a:z])
            pos = np.minimum(np.searchsorted(p, cand), len(p) - 1)
            compte += p[pos] == cand
    garde = compte >= L - m1.CHANGEMENTS_MAX
    return cand[garde], cand_f[garde], (compte >= 2)[garde]


def copie(requetes: list[tuple], paquet: dict, info: dict) -> dict:
    """Pour les requêtes de copie d'une valeur : le meilleur résultat par famille de bases — bibliothèques (copiable, ancrée), CommitPackFT
    (niveau 2 ou 3 selon `couverture_code.niveau_de_copie`, ancré ou non), Cortex (copiable, ancrée ; jeu Cortex seulement)."""
    c = corpus(avec_cortex=paquet.get("source") == "git")
    sortie = {"lib": False, "lib_ancrée": False, "cpft": None, "cpft_ancrée": None, "cortex": False, "cortex_ancrée": False}
    for forme, vals, rang in requetes:
        sorte = "1" if forme.startswith("1:") else "s"
        for b in c.bases:
            if "places" not in b.index:
                continue
            noeuds, fichiers, ancree = sources_dans_la_base(b, sorte, forme, vals, rang)
            if not len(noeuds):
                continue
            if b.nom == "stdlib" or b.nom.startswith("tiers"):
                sortie["lib"] = True
                sortie["lib_ancrée"] |= bool(ancree.any())
            elif b.nom == "cortex":
                sortie["cortex"] = True
                sortie["cortex_ancrée"] |= bool(ancree.any())
            elif b.nom == "commitpackft":
                for f, anc in zip(fichiers.tolist(), ancree.tolist()):
                    numero = b.fichiers[f].get("numero")
                    if numero is None:
                        continue
                    cle_ = (numero, info["id"])
                    if cle_ not in _ETAT["verdicts"]:
                        _ETAT["verdicts"][cle_] = m1.niveau_de_copie(numero, info, lambda n=numero: _ETAT["lignes_source"](n))
                    niveau = _ETAT["verdicts"][cle_]
                    if niveau is None:
                        continue
                    if sortie["cpft"] is None or niveau < sortie["cpft"]:
                        sortie["cpft"] = niveau
                    if anc and (sortie["cpft_ancrée"] is None or niveau < sortie["cpft_ancrée"]):
                        sortie["cpft_ancrée"] = niveau
                    if sortie["cpft"] == 2 and sortie["cpft_ancrée"] == 2:
                        break
    return sortie


# ═══════════════════════════════ un fichier ═══════════════════════════════

def mesurer_fichier(tache: tuple[str, dict, list[dict]]) -> dict:
    """Les valeurs d'un fichier, reclassées : pour chaque valeur que M1 ne met ni en (a) ni en (b), le pointage par la base (b+) et la
    copie depuis les bases. Les classes de M1 (`cat`, `repli`, `c`, `c_ancrée`, `sous`) sont reprises du fichier de M1 ; une valeur dont
    le texte ne correspond pas (l'analyse a changé) est comptée à part."""
    jeu, paquet, valeurs_m1 = tache
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ctx = Contexte(paquet)
    except (SyntaxError, ValueError, RecursionError):
        return {"jeu": jeu, "valeurs": [], "désaccords M1": 0, "analysé": False}
    f_apres = formes(ctx.apres)
    info = {"id": f"{jeu}:{paquet.get('numero') or paquet.get('sha')}:{paquet['chemin']}", "source": paquet.get("source"),
            "sha": paquet.get("sha"), "numero": paquet.get("numero"), "chemin": paquet["chemin"],
            "base": paquet["chemin"].rsplit("/", 1)[-1], "ajoutées": lignes_ajoutees(paquet["avant"], paquet["apres"]),
            "h_après": hashlib.sha1(paquet["apres"].encode()).hexdigest(),
            "famille": _ETAT["corpus_m1"].get(paquet.get("numero"), {}).get("famille", frozenset())}
    sortie, desaccords = [], 0
    for k, v in enumerate(valeurs_situees(ctx.avant, ctx.apres, ctx.paires)):
        if k >= len(valeurs_m1) or valeurs_m1[k]["valeur"] != v["valeur"]:
            desaccords += 1
            continue
        x = dict(valeurs_m1[k])
        x.update({"b+": None, "b+ nœud": None, "lib": False, "lib_ancrée": False, "cpft": None, "cpft_ancrée": None, "cortex": False,
                  "cortex_ancrée": False})
        if x["cat"] == "b":                    # le contrôle de (b) : l'introspection de M1 contre la base
            x["b par la base"] = pointage(ctx, v, paquet)[0]
        if not x["cat"]:
            o, g = pointage(ctx, v, paquet)
            if o is not None:
                x["b+"], x["b+ nœud"] = o, g
            if v["nœud"] in ctx.apres.noeuds:
                x.update(copie(sources_de_copie(ctx.apres, f_apres, v["nœud"], v["clé"]), paquet, info))
        sortie.append(x)
    return {"jeu": jeu, "numero": paquet.get("numero"), "sha": paquet.get("sha"), "chemin": paquet["chemin"],
            "dépôt": paquet.get("depot"), "message": paquet.get("message"), "valeurs": sortie, "désaccords M1": desaccords,
            "analysé": True}


# ═══════════════════════════════ le classement et le résumé ═══════════════════════════════

def categorie(v: dict, variante: str = "bibliothèques", ancree: bool = False) -> str:
    """La catégorie après P2. `variante` : « M1 » (sans la base), « bibliothèques » (stdlib + tiers, et le dépôt CommitPackFT pour le
    pointage d'un module du dépôt), « + cortex » (la base Cortex d'aujourd'hui en plus : borne haute pour le jeu Cortex)."""
    if v["cat"]:
        return v["cat"]
    if variante != "M1":
        o = v.get("b+")
        if o in ("bibliothèque", "dépôt") or (o == "cortex" and variante == "+ cortex"):
            return "b+"
    c = v["c_ancrée"] if ancree else v["c"]
    if c is not None:
        return f"c{c}"
    if variante != "M1":
        if v["lib_ancrée"] if ancree else v["lib"]:
            return "c4"
        if variante == "+ cortex" and (v["cortex_ancrée"] if ancree else v["cortex"]):
            return "c4"
    return v["repli"]


def resumer(fichiers: list[dict]) -> dict:
    analyses = [f for f in fichiers if f["analysé"]]
    valeurs = [v for f in analyses for v in f["valeurs"]]
    total = max(1, len(valeurs))
    sortie = {"fichiers": len(fichiers), "valeurs": len(valeurs), "valeurs non relues (texte différent de M1)":
              sum(f["désaccords M1"] for f in analyses)}
    for variante in ("M1", "bibliothèques", "+ cortex"):
        for ancree in (False, True):
            rep = Counter(categorie(v, variante, ancree) for v in valeurs)
            nom = f"{variante}{', copie ancrée' if ancree else ''}"
            sortie[nom] = {"(a)-(e) %": round(100 * (total - rep["f"]) / total, 1),
                           "(a)-(d) %": round(100 * (total - rep["f"] - rep["e"]) / total, 1),
                           "répartition": {c: rep[c] for c in CATEGORIES if rep[c]},
                           "fichiers entièrement couverts": sum(1 for f in analyses if all(categorie(v, variante, ancree) != "f"
                                                                                           for v in f["valeurs"]))}
    f_m1 = [v for v in valeurs if categorie(v, "M1") == "f"]
    sortie["(f) de M1 devenues couvertes"] = {
        "b+ bibliothèque": sum(1 for v in f_m1 if v.get("b+") == "bibliothèque"),
        "b+ dépôt": sum(1 for v in f_m1 if v.get("b+") == "dépôt"),
        "b+ cortex": sum(1 for v in f_m1 if v.get("b+") == "cortex"),
        "c4 bibliothèques": sum(1 for v in f_m1 if not v.get("b+") and v["lib"]),
        "c4 bibliothèques, ancrée": sum(1 for v in f_m1 if not v.get("b+") and v["lib_ancrée"])}
    par_sous = defaultdict(Counter)
    for v in f_m1:
        par_sous[v["sous"]]["total"] += 1
        if v.get("b+") in ("bibliothèque", "dépôt"):
            par_sous[v["sous"]]["b+"] += 1
        elif v["lib"]:
            par_sous[v["sous"]]["c4"] += 1
        if v["lib_ancrée"] and not v.get("b+"):
            par_sous[v["sous"]]["c4 ancrée"] += 1
    sortie["(f) de M1 par sous-libellé : devenues b+ ou c4"] = {k: dict(c) for k, c in sorted(par_sous.items(), key=lambda x: -x[1]["total"])}
    # le contrôle de (b) : les valeurs que M1 couvre par introspection (`dir`, `inspect.signature`), retrouvées comme nœuds de la base
    en_b = [v for v in valeurs if v["cat"] == "b"]
    sortie["contrôle (b) : introspection de M1 contre la base"] = {
        "valeurs (b)": len(en_b), "pointables par la base": sum(1 for v in en_b if v.get("b par la base")),
        "par sorte": {s_: f"{sum(1 for v in en_b if v['sorte'] == s_ and v.get('b par la base'))} / {sum(1 for v in en_b if v['sorte'] == s_)}"
                      for s_ in sorted({v["sorte"] for v in en_b})}}
    # le contrôle : la copie depuis la base CommitPackFT contre (c2)/(c3) de M1
    a_controler = [v for v in valeurs if not v["cat"] and (v["c"] in (2, 3) or v["cpft"] is not None) and (v["c"] is None or v["c"] >= 2)]
    sortie["contrôle (c2, c3) : M1 contre la base CommitPackFT"] = {
        "valeurs": len(a_controler),
        "même niveau": sum(1 for v in a_controler if v["c"] == v["cpft"]),
        "M1 seule": sum(1 for v in a_controler if v["cpft"] is None),
        "base seule": sum(1 for v in a_controler if v["c"] is None),
        "niveaux différents": sum(1 for v in a_controler if v["c"] is not None and v["cpft"] is not None and v["c"] != v["cpft"])}
    return sortie


def exemples(fichiers: list[dict], nombre: int = 10) -> dict:
    """10 valeurs de (f) de M1 devenues couvertes, et 10 restées en (f), tirées par hachage (graine de M1), une par fichier."""
    resolus, restes = [], []
    for f in fichiers:
        for i, v in enumerate(f["valeurs"]):
            if categorie(v, "M1") != "f":
                continue
            h = hashlib.sha256(f"{GRAINE}:{f.get('numero') or f.get('sha')}:{f['chemin']}:{i}".encode()).hexdigest()
            (resolus if categorie(v, "bibliothèques") != "f" else restes).append((h, f, v))
    sortie = {}
    for nom, liste in (("devenues couvertes", resolus), ("restées irréductibles", restes)):
        liste.sort(key=lambda x: x[0])
        vus, ex = set(), []
        for _, f, v in liste:
            cle_ = (f.get("numero") or f.get("sha"), f["chemin"])
            if cle_ in vus:
                continue
            vus.add(cle_)
            e = {"jeu": f["jeu"], "fichier": f"{f.get('dépôt') or 'Cortex'}:{f['chemin']}", "message": (f.get("message") or "")[:90],
                 "valeur": v["valeur"][:100], "sorte": v["sorte"], "sous-libellé M1": v["sous"],
                 "catégorie après P2": categorie(v, "bibliothèques")}
            if v.get("b+ nœud") is not None:
                e["nœud pointé"] = v["b+ nœud"]
            ex.append(e)
            if len(ex) >= nombre:
                break
        sortie[nom] = ex
    return sortie


def preparer() -> None:
    """Dans le principal, avant le fork : les métadonnées de CommitPackFT pour les gardes de M1 (`niveau_de_copie`) et le dépôt de
    chaque ligne."""
    partage = json.loads(m1.PARTAGE_COMMITPACKFT.read_text(encoding="utf-8"))
    numeros = {n for s in ("train", "dev", "test") for n in partage[s]}
    lignes = m1.lignes_commitpackft(numeros)
    corpus_m1 = {n: {"famille": frozenset(l["repos"].split(",")), "base": l["old_file"].rsplit("/", 1)[-1], "commit": l["commit"],
                     "h": hashlib.sha1(l["old_contents"].encode()).hexdigest()} for n, l in lignes.items()}
    textes = {n: l["old_contents"] for n, l in lignes.items()}
    _ETAT["repos"] = {n: l["repos"] for n, l in lignes.items()}
    _ETAT["corpus_m1"] = corpus_m1
    _ETAT["verdicts"] = {}
    cache: dict[int, set] = {}

    def lignes_source(n: int) -> set:
        if n not in cache:
            cache[n] = {x.strip() for x in textes[n].splitlines()}
        return cache[n]
    _ETAT["lignes_source"] = lignes_source
    m1._CORPUS.update({"corpus": corpus_m1, "blobs": {}})


def main() -> None:
    import multiprocessing as mp
    parser = argparse.ArgumentParser(description="M1 après P2 : la couverture des valeurs neuves par la base de connaissance de code")
    parser.add_argument("--ouvriers", type=int, default=6)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--jeux", nargs="*", default=list(JEUX))
    arguments = parser.parse_args()
    debut = time.perf_counter()
    preparer()
    valeurs_m1: dict[tuple, list] = {}
    for ligne in (MESURES / "couverture_code.valeurs.jsonl").open(encoding="utf-8"):
        x = json.loads(ligne)
        valeurs_m1[(x["jeu"], x.get("numero") or x.get("sha"), x["chemin"])] = x["valeurs"]
    taches = []
    for jeu in arguments.jeux:
        paquets = m1.paquets_cortex() if jeu == "cortex" else m1.paquets_commitpackft(jeu.split("-")[1])
        for p in paquets[: arguments.limite] if arguments.limite else paquets:
            taches.append((jeu, p, valeurs_m1.get((jeu, p.get("numero") or p.get("sha"), p["chemin"]), [])))
    print(f"{len(taches)} fichiers ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    with mp.get_context("fork").Pool(arguments.ouvriers) as pool:
        resultats = pool.map(mesurer_fichier, taches, chunksize=4)
    print(f"mesuré en {time.perf_counter() - debut:.0f} s", flush=True)
    par_jeu = defaultdict(list)
    for r in resultats:
        par_jeu[r["jeu"]].append(r)
    suffixe = f".limite{arguments.limite}" if arguments.limite else ""
    with (MESURES / f"couverture_corpus.valeurs{suffixe}.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    resume = {jeu: resumer(liste) for jeu, liste in par_jeu.items()}
    resume["exemples"] = exemples([r for r in resultats if r["analysé"]])
    resume["secondes"] = round(time.perf_counter() - debut, 1)
    resume["bases"] = [b.nom for b in corpus(avec_cortex=True).bases]
    (MESURES / f"couverture_corpus.resume{suffixe}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({j: {k: v for k, v in r.items() if k in ("valeurs", "M1", "bibliothèques", "bibliothèques, copie ancrée", "+ cortex")}
                      for j, r in resume.items() if j in JEUX}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
