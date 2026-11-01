"""Le pas 1 de P2 : l'inventaire des sources de la base de connaissance de code, avec leur volume et l'estimation de la base.

À quoi ça sert : avant d'écrire une base, savoir combien de fichiers et de lignes chaque source apporte, quels paquets tiers sont
importés (et par combien de fichiers), et ce que la base coûtera en disque et en mémoire. L'estimation part de la base déjà écrite de
`poc/` (`data/code_python/v3/cortex-poc.rkyv`) : ses octets par ligne de source, et ≈ 3,8 × la taille du fichier final en mémoire du
processus qui écrit (CLAUDE.md, « Reprise »).

Exemple : le paquet `django` est importé par N fichiers d'avant de CommitPackFT ; il n'est pas dans le `.venv`, il est à télécharger.

Lancement : `cd poc && ../.venv/bin/python -m connaissance.inventaire` → `data/connaissance/inventaire.json`.
"""

from __future__ import annotations

import argparse
import ast
import json
import multiprocessing as mp
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

from connaissance.sources import (DONNEES, PAQUETS_TELECHARGES, RACINE_POC, SITE_PACKAGES, STDLIB, fichiers_stdlib, lignes_commitpackft,
                                  lister_py, nom_de_depot, partage_commitpackft)

MODULES_CONNUS = json.loads((RACINE_POC / "code_python" / "modules_connus.json").read_text(encoding="utf-8"))
BIBLIOTHEQUE = frozenset(MODULES_CONNUS["bibliothèque standard"])


def imports_de(texte: str) -> set[str] | None:
    """Les noms de premier niveau des modules qu'un texte importe en absolu (`import a.b` → a ; `from c.d import e` → c) ; rien si le
    texte ne s'analyse pas (Python 2). Exemple : « import os, numpy as np\\nfrom .x import y » → {os, numpy}."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    noms = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            noms.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
            noms.add(n.module.split(".")[0])
    return noms


def _ligne(args: tuple[int, str, str, str]) -> tuple[int, str, str, int, int, set[str] | None]:
    numero, depot, chemin, texte = args
    return numero, depot, chemin, texte.count("\n") + (1 if texte and not texte.endswith("\n") else 0), len(texte.encode()), imports_de(texte)


def compter(fichiers: dict[str, Path]) -> dict:
    lignes = octets = 0
    for p in fichiers.values():
        b = p.read_bytes()
        lignes += b.count(b"\n")
        octets += len(b)
    return {"fichiers": len(fichiers), "lignes": lignes, "octets": octets}


def modules_en_c() -> list[str]:
    """Les modules de la bibliothèque standard écrits en C sans source `.py` : ceux compilés dans l'interpréteur
    (`sys.builtin_module_names`) et les `.so` de `lib-dynload` (`math`, `_socket`, `array`…), hors ceux qu'un `.py` ombre."""
    import importlib.machinery
    noms = set(sys.builtin_module_names)
    dyn = STDLIB / "lib-dynload"
    if dyn.is_dir():
        for p in dyn.iterdir():
            for suffixe in sorted(importlib.machinery.EXTENSION_SUFFIXES, key=len, reverse=True):
                if p.name.endswith(suffixe):
                    noms.add(p.name[: -len(suffixe)])
                    break
    py = {r[:-3].replace("/", ".").removesuffix(".__init__") for r in fichiers_stdlib()}
    return sorted(n for n in noms if n not in py)


def main() -> None:
    parser = argparse.ArgumentParser(description="inventaire des sources de la base de connaissance de code")
    parser.add_argument("--ouvriers", type=int, default=8)
    arguments = parser.parse_args()
    debut = time.perf_counter()
    sortie: dict = {}
    # (1) la bibliothèque standard
    stdlib = fichiers_stdlib()
    sortie["stdlib"] = {**compter(stdlib), "dossier": str(STDLIB), "modules en C (talons par introspection)": len(modules_en_c()),
                        "exemples de modules en C": modules_en_c()[:15]}
    # (2) CommitPackFT : les fichiers d'avant du partage, et leurs imports
    partage = partage_commitpackft()
    lignes = lignes_commitpackft(set(partage))
    taches = [(n, nom_de_depot(l["repos"]), l["old_file"], l["old_contents"]) for n, l in sorted(lignes.items())]
    del lignes
    with mp.get_context("fork").Pool(arguments.ouvriers) as pool:
        resultats = pool.map(_ligne, taches, chunksize=64)
    depots_par_cote: dict[str, set] = {}
    chemins_par_depot: dict[str, set] = {}
    imports_cpft: Counter = Counter()
    analysables = 0
    par_cote = Counter()
    lignes_tot = octets_tot = 0
    for numero, depot, chemin, n_lignes, n_octets, imports in resultats:
        cote = partage[numero]
        depots_par_cote.setdefault(cote, set()).add(depot)
        chemins_par_depot.setdefault(depot, set()).add(chemin)
        lignes_tot += n_lignes
        octets_tot += n_octets
        if imports is None:
            continue
        analysables += 1
        par_cote[cote] += 1
        imports_cpft.update(imports)
    # un nom importé qui est un module du même dépôt (un fichier ou un dossier de ce nom) est local, pas tiers
    locaux: Counter = Counter()
    noms_locaux_par_depot = {d: {c.split("/")[0].removesuffix(".py") for c in cs} | {p.removesuffix(".py") for c in cs for p in c.split("/")}
                             for d, cs in chemins_par_depot.items()}
    tiers: Counter = Counter()
    for numero, depot, chemin, _, _, imports in resultats:
        for nom in imports or ():
            if nom in BIBLIOTHEQUE:
                continue
            if nom in noms_locaux_par_depot[depot]:
                locaux[nom] += 1
            else:
                tiers[nom] += 1
    sortie["commitpackft"] = {"fichiers d'avant": len(resultats), "analysables (Python 3)": analysables, "par côté analysables": dict(par_cote),
                              "dépôts": {c: len(d) for c, d in depots_par_cote.items()}, "lignes": lignes_tot, "octets": octets_tot,
                              "imports de la bibliothèque standard (fichiers)": sum(v for k, v in imports_cpft.items() if k in BIBLIOTHEQUE),
                              "noms tiers distincts": len(tiers), "noms locaux (module du même dépôt)": sum(locaux.values()),
                              "tiers les plus importés (fichiers)": dict(tiers.most_common(200))}
    # (3) Cortex
    cortex = lister_py(RACINE_POC, ("data/",))
    imports_cortex: Counter = Counter()
    for p in cortex.values():
        imports_cortex.update(imports_de(p.read_text(encoding="utf-8", errors="replace")) or ())
    locaux_cortex = {r.split("/")[0].removesuffix(".py") for r in cortex}
    sortie["cortex"] = {**compter(cortex), "tiers importés (fichiers)": {k: v for k, v in imports_cortex.most_common()
                                                                         if k not in BIBLIOTHEQUE and k not in locaux_cortex}}
    # (4) les paquets tiers : installés dans le .venv ou non
    installes = set(MODULES_CONNUS["installés"])
    demandes = Counter({**sortie["commitpackft"]["tiers les plus importés (fichiers)"]})
    for k, v in sortie["cortex"]["tiers importés (fichiers)"].items():
        demandes[k] += v
    paquets = {}
    for nom, n in demandes.most_common(200):
        dossier = SITE_PACKAGES / nom
        fichier = SITE_PACKAGES / f"{nom}.py"
        telecharge = PAQUETS_TELECHARGES / nom
        if dossier.is_dir():
            paquets[nom] = {"fichiers important": n, "où": "site-packages", **compter(lister_py(dossier, ("tests/", "test/")))}
        elif fichier.is_file():
            paquets[nom] = {"fichiers important": n, "où": "site-packages", **compter({f"{nom}.py": fichier})}
        elif telecharge.is_dir():
            paquets[nom] = {"fichiers important": n, "où": "téléchargé", **compter(lister_py(telecharge, ("tests/", "test/")))}
        else:
            paquets[nom] = {"fichiers important": n, "où": "installé sans source" if nom in installes else "absent"}
    sortie["tiers"] = paquets
    sortie["tiers, résumé"] = {
        "paquets demandés (200 premiers)": len(paquets),
        "présents en source": sum(1 for p in paquets.values() if "lignes" in p),
        "lignes présentes": sum(p.get("lignes", 0) for p in paquets.values()),
        "fichiers important un paquet présent": sum(p["fichiers important"] for p in paquets.values() if "lignes" in p),
        "fichiers important un paquet absent": sum(p["fichiers important"] for p in paquets.values() if "lignes" not in p)}
    # (5) l'estimation : les octets par ligne de la base de poc/ déjà écrite
    base_poc = RACINE_POC / "data" / "code_python" / "v3" / "cortex-poc.rkyv"
    if base_poc.exists():
        octets_par_ligne = base_poc.stat().st_size / max(1, sortie["cortex"]["lignes"])
        est = {}
        for nom, lignes_ in (("stdlib", sortie["stdlib"]["lignes"]), ("tiers présents", sortie["tiers, résumé"]["lignes présentes"]),
                             ("commitpackft", sortie["commitpackft"]["lignes"]), ("cortex", sortie["cortex"]["lignes"])):
            taille = lignes_ * octets_par_ligne
            est[nom] = {"lignes": lignes_, "base estimée (Go)": round(taille / 1e9, 2), "mémoire au pic estimée, 3,8 × (Go)": round(3.8 * taille / 1e9, 1)}
        sortie["estimation"] = {"octets de base par ligne de source (cortex-poc.rkyv)": round(octets_par_ligne), "par base": est}
    sortie["secondes"] = round(time.perf_counter() - debut, 1)
    DONNEES.mkdir(parents=True, exist_ok=True)
    (DONNEES / "inventaire.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    court = {k: v for k, v in sortie.items() if k != "tiers"}
    court["commitpackft"] = {k: v for k, v in sortie["commitpackft"].items() if k != "tiers les plus importés (fichiers)"}
    court["commitpackft"]["30 premiers tiers"] = dict(list(sortie["commitpackft"]["tiers les plus importés (fichiers)"].items())[:30])
    print(json.dumps(court, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
