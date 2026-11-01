"""Les partages du témoin et du pilote (rapport du témoin §0.4), graine 20261101.

À quoi ça sert : le pilote et le témoin sont mesurés sur les mêmes commits de Cortex ; ce script fixe lesquels sont dev et lesquels test,
et partage CommitPackFT par dépôt (train / dev / test), pour qu'aucun dépôt du test ne soit vu à l'entraînement.

Exemple : `cd poc && ../.venv/bin/python -m temoin.partage` → `data/jeux/code/partage-commits-20261101.json` (50 dev, 50 test) et
`data/jeux/temoin/partage-commitpackft-20261101.json`.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
JEUX_CODE = RACINE_POC / "data" / "jeux" / "code"
JEUX_TEMOIN = RACINE_POC / "data" / "jeux" / "temoin"
GRAINE = 20261101
CHEMIN_PARTAGE_COMMITS = JEUX_CODE / f"partage-commits-{GRAINE}.json"
CHEMIN_PARTAGE_COMMITPACKFT = JEUX_TEMOIN / f"partage-commitpackft-{GRAINE}.json"


def partager_commits(commits: list[dict], graine: int = GRAINE) -> dict:
    """Les commits de Cortex en dev et test, moitié-moitié dans chaque strate (avec tests / sans tests).

    À quoi ça sert : 84 commits ont des tests, 16 n'en ont pas ; tirer dans chaque strate donne 42 + 8 au dev et 42 + 8 au test, donc le
    critère pytest se mesure sur autant de commits des deux côtés.
    Exemple : 100 commits dont 84 avec tests → dev = 42 avec + 8 sans, test = le reste.
    Ce qu'elle fait : trie par sha complet (l'ordre du fichier ne compte pas), puis `random.Random(graine)` mélange la strate avec tests
    puis la strate sans tests ; la première moitié (arrondie au-dessous) va au dev.
    """
    hasard = random.Random(graine)
    dev, test = [], []
    for avec_tests in (True, False):
        strate = sorted((c for c in commits if bool(c.get("tests")) == avec_tests), key=lambda c: c["sha"])
        hasard.shuffle(strate)
        moitie = len(strate) // 2
        dev += strate[:moitie]
        test += strate[moitie:]

    def fiche(c: dict) -> dict:
        return {"sha": c["sha"], "sha7": c["sha"][:7], "parent": c["parent"], "message": c["message"].splitlines()[0][:200],
                "avec_tests": bool(c.get("tests")),
                "fichiers_M": sorted(f["chemin"] for f in c.get("fichiers_py", []) if f["statut"] == "M")}
    return {"graine": graine, "source": "data/jeux/code/modifications_git.jsonl",
            "règle": "strates avec tests / sans tests, triées par sha, mélangées par random.Random(graine) l'une après l'autre ; "
                     "première moitié au dev",
            "dev": [fiche(c) for c in dev], "test": [fiche(c) for c in test]}


def partager_depots(depots: list[str], graine: int = GRAINE, part_test: float = 0.05, part_dev: float = 0.02) -> dict[str, str]:
    """Chaque dépôt de CommitPackFT → « train », « dev » ou « test ».

    Exemple : 20 000 dépôts → les 1 000 premiers après mélange en test, les 400 suivants en dev, le reste en train.
    Ce qu'elle fait : trie les noms, les mélange par `random.Random(graine)`, coupe aux parts demandées (arrondies au-dessous).
    """
    noms = sorted(set(depots))
    random.Random(graine).shuffle(noms)
    n_test, n_dev = int(len(noms) * part_test), int(len(noms) * part_dev)
    return {nom: ("test" if i < n_test else "dev" if i < n_test + n_dev else "train") for i, nom in enumerate(noms)}


def main() -> None:
    parser = argparse.ArgumentParser(description="les partages du témoin (graine 20261101)")
    parser.add_argument("--graine", type=int, default=GRAINE)
    arguments = parser.parse_args()
    commits = [json.loads(l) for l in (JEUX_CODE / "modifications_git.jsonl").open(encoding="utf-8")]
    partage = partager_commits(commits, arguments.graine)
    CHEMIN_PARTAGE_COMMITS.write_text(json.dumps(partage, ensure_ascii=False, indent=1), encoding="utf-8")
    lignes = [json.loads(l) for l in (JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8")]
    parts = partager_depots([l["depot"] for l in lignes], arguments.graine)
    sortie = {"graine": arguments.graine, "source": "data/jeux/code/operations_commitpackft.jsonl (numero = ligne de commitpackft/data.jsonl)",
              "règle": "dépôts triés, mélangés par random.Random(graine) ; 5 % test, 2 % dev, le reste train",
              "dépôts": {p: sum(1 for v in parts.values() if v == p) for p in ("train", "dev", "test")}}
    for p in ("train", "dev", "test"):
        sortie[p] = [l["numero"] for l in lignes if parts[l["depot"]] == p]
        sortie[f"{p} analysables"] = sum(1 for l in lignes if parts[l["depot"]] == p and l["niveau"] != "non analysable")
    JEUX_TEMOIN.mkdir(parents=True, exist_ok=True)
    CHEMIN_PARTAGE_COMMITPACKFT.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"commits dev": len(partage["dev"]), "commits test": len(partage["test"]),
                      "dev avec tests": sum(c["avec_tests"] for c in partage["dev"]),
                      "test avec tests": sum(c["avec_tests"] for c in partage["test"]),
                      "fichiers M dev / test": [sum(len(c["fichiers_M"]) for c in partage[p]) for p in ("dev", "test")],
                      **{k: (len(v) if isinstance(v, list) else v) for k, v in sortie.items() if k not in ("source", "règle")}},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
