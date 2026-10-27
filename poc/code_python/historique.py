"""Les modifications de fonctions tirées de l'historique git : le jeu de l'agent qui code (PLAN-AGENT §7.1).

À quoi ça sert : chaque commit qui modifie une fonction est un exemple de « demande → modification » : le message dit ce qui est
voulu, l'avant et l'après de la fonction disent ce qui a été fait, et les tests du commit disent comment c'est vérifié. L'agent de
Cortex apprendra à produire l'après (comme opérations sur le calque du fichier) depuis l'avant et le message.

Ce qu'il fait, pour chaque commit (le premier parent quand il y en a un) :
1. les fichiers .py modifiés (`git diff --name-status`), leur texte avant et après (`git show`) ;
2. chaque version analysée par l'analyseur (un fichier à la fois) ; une fonction est « modifiée » quand elle existe des deux côtés
   (même nom qualifié) et que son texte PROPRE a changé (son texte, les fonctions et classes qu'elle contient retirées : un changement
   dans une fonction interne est compté pour la fonction interne seulement) ; « ajoutée » ou « supprimée » sinon ;
3. un commit entre au jeu quand il modifie au moins une fonction ; ses tests = les fichiers de test qu'il touche, avec les fonctions
   de test ajoutées ou modifiées et la commande pytest qui les lance.

Sortie : `data/jeux/code/modifications_git.jsonl` (100 commits, tirés avec la graine 20261027 parmi les commits éligibles s'il y en a plus)
et `data/jeux/code/modifications_git.resume.json`.
Lancement : `cd poc && ../.venv/bin/python -m code_python.historique`.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
from collections import Counter
from pathlib import Path

from code_python.analyseur import RACINE_POC, analyser_sources
from code_python.operations import Index

DEPOT = RACINE_POC.parent
SORTIE = RACINE_POC / "data" / "jeux" / "code"
ARBRE_VIDE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
GRAINE = 20261027


def git(*arguments: str, depot: Path = DEPOT) -> str:
    return subprocess.run(["git", *arguments], cwd=depot, capture_output=True, text=True, check=True).stdout


def commits(depot: Path = DEPOT) -> list[dict]:
    """Les commits qui touchent des .py, du plus ancien au plus récent : sha, parent, date, message."""
    sortie = git("log", "--reverse", "--format=%H%x00%P%x00%aI%x00%B%x1e", "--", "*.py", depot=depot)
    liste = []
    for enregistrement in sortie.split("\x1e"):
        if not enregistrement.strip():
            continue
        sha, parents, date, message = enregistrement.strip("\n").split("\x00", 3)
        liste.append({"sha": sha, "parent": parents.split()[0] if parents.split() else None, "date": date, "message": message.strip()})
    return liste


def fichiers_modifies(sha: str, parent: str | None, depot: Path = DEPOT) -> list[tuple[str, str, str | None]]:
    """(statut, chemin après, chemin avant) des .py du commit ; un renommage (R) garde son ancien chemin."""
    sortie = git("diff", "--name-status", "-z", "-M", parent or ARBRE_VIDE, sha, "--", "*.py", depot=depot).split("\x00")
    liste, i = [], 0
    while i < len(sortie) and sortie[i]:
        statut = sortie[i]
        if statut.startswith(("R", "C")):
            liste.append((statut[0], sortie[i + 2], sortie[i + 1]))
            i += 3
        else:
            liste.append((statut[0], sortie[i + 1], sortie[i + 1] if statut[0] != "A" else None))
            i += 2
    return liste


def contenu(sha: str, chemin: str, depot: Path = DEPOT) -> bytes:
    return subprocess.run(["git", "show", f"{sha}:{chemin}"], cwd=depot, capture_output=True, check=True).stdout


def fonctions(source: bytes, chemin: str) -> dict[str, dict] | None:
    """Les fonctions d'une version d'un fichier : nom qualifié → texte, texte propre, lignes. None si le fichier ne s'analyse pas."""
    try:
        index = Index(analyser_sources({chemin: source}, modules=chemin.split("/")[0]).operations())
    except Exception:          # noqa: BLE001 — une version ancienne qui ne s'analyse plus est comptée et sautée
        return None
    sortie = {}
    calques = [c for c in index.est_calque if index.types[c] in ("fonction", "classe")]
    for calque in calques:
        if index.types[calque] != "fonction":
            continue
        noms, c = [], calque
        while index.types[c] in ("fonction", "classe"):
            noms.append(index.noms_de_calque[c])
            c = index.calque_de[c]
        qualifie = ".".join(reversed(noms))
        _, debut, fin, ligne, ligne_fin = index.etendues[calque]
        interieurs = sorted(index.etendues[i][1:3] for i in calques if i != calque and index.calque_de[i] == calque)
        propre, position = [], debut
        for d, f in interieurs:
            propre.append(source[position:d])
            position = f
        propre.append(source[position:fin])
        if qualifie in sortie:            # deux `def` du même nom au même endroit (property et son setter) : le second gagne un suffixe
            qualifie += f"#{ligne}"
        sortie[qualifie] = {"texte": source[debut:fin].decode("utf-8"), "propre": b"".join(propre), "lignes": [ligne, ligne_fin]}
    return sortie


def est_un_test(chemin: str) -> bool:
    nom = chemin.rsplit("/", 1)[-1]
    return "/tests/" in "/" + chemin or nom.startswith("test_")


def commande_pytest(chemin: str, fonctions_de_test: list[str]) -> str:
    """La commande qui lance ces tests, depuis poc/ (`cd poc && ../.venv/bin/python -m pytest tests/test_x.py::test_y`)."""
    relatif = chemin.removeprefix("poc/")
    cibles = [f"{relatif}::{f.replace('.', '::')}" for f in fonctions_de_test if f.split(".")[-1].startswith("test")] or [relatif]
    return "cd poc && ../.venv/bin/python -m pytest -q " + " ".join(cibles)


def analyser_commit(commit: dict, depot: Path = DEPOT) -> dict:
    """Les fonctions modifiées, ajoutées, supprimées d'un commit, et ses tests."""
    resultat = {**commit, "fonctions": [], "tests": [], "fichiers_py": [], "non_analysables": []}
    for statut, chemin, ancien in fichiers_modifies(commit["sha"], commit["parent"], depot):
        resultat["fichiers_py"].append({"statut": statut, "chemin": chemin, **({"ancien": ancien} if ancien != chemin else {})})
        if statut == "D":
            continue
        apres = contenu(commit["sha"], chemin, depot)
        avant = contenu(commit["parent"], ancien, depot) if (ancien and commit["parent"]) else b""
        f_apres, f_avant = fonctions(apres, chemin), fonctions(avant, ancien or chemin) if avant else {}
        if f_apres is None or f_avant is None:
            resultat["non_analysables"].append(chemin)
            continue
        touchees = []
        for nom in sorted(set(f_avant) | set(f_apres)):
            a, b = f_avant.get(nom), f_apres.get(nom)
            if a and b and a["propre"] != b["propre"]:
                sorte = "modifiée"
            elif b and not a:
                sorte = "ajoutée"
            elif a and not b:
                sorte = "supprimée"
            else:
                continue
            touchees.append({"fichier": chemin, "nom_qualifie": nom, "sorte": sorte, "avant": a["texte"] if a else None,
                             "apres": b["texte"] if b else None, "lignes_avant": a["lignes"] if a else None,
                             "lignes_apres": b["lignes"] if b else None})
        if est_un_test(chemin):
            noms = [t["nom_qualifie"] for t in touchees if t["sorte"] != "supprimée"]
            resultat["tests"].append({"fichier": chemin, "fonctions": noms, "commande": commande_pytest(chemin, noms),
                                      "textes": {t["nom_qualifie"]: t["apres"] for t in touchees if t["sorte"] != "supprimée"}})
        else:
            resultat["fonctions"] += touchees
    modifiees = [f for f in resultat["fonctions"] if f["sorte"] == "modifiée"]
    if modifiees:
        principale = max(modifiees, key=lambda f: abs(len(f["apres"]) - len(f["avant"])) + sum(
            1 for x, y in zip(f["avant"].splitlines(), f["apres"].splitlines()) if x != y))
        resultat["fonction_principale"] = {"fichier": principale["fichier"], "nom_qualifie": principale["nom_qualifie"]}
    return resultat


def main() -> None:
    parser = argparse.ArgumentParser(description="les modifications de fonctions tirées de l'historique git du dépôt Cortex")
    parser.add_argument("--nombre", type=int, default=100)
    parser.add_argument("--graine", type=int, default=GRAINE)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    arguments = parser.parse_args()
    tous = [analyser_commit(c) for c in commits()]
    eligibles = [c for c in tous if any(f["sorte"] == "modifiée" for f in c["fonctions"])]
    choisis = eligibles if len(eligibles) <= arguments.nombre else sorted(
        random.Random(arguments.graine).sample(eligibles, arguments.nombre), key=lambda c: c["date"])
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    with (arguments.sortie / "modifications_git.jsonl").open("w", encoding="utf-8") as sortie:
        for c in choisis:
            sortie.write(json.dumps(c, ensure_ascii=False) + "\n")
    sortes = Counter(f["sorte"] for c in choisis for f in c["fonctions"])
    resume = {"commits_py": len(tous), "eligibles": len(eligibles), "choisis": len(choisis), "graine": arguments.graine,
              "fonctions": dict(sortes), "commits_avec_tests": sum(1 for c in choisis if c["tests"]),
              "fonctions_de_test": sum(len(t["fonctions"]) for c in choisis for t in c["tests"]),
              "non_analysables": sorted({f for c in tous for f in c["non_analysables"]}),
              "non_eligibles": [{"sha": c["sha"][:7], "message": c["message"].splitlines()[0][:100],
                                 "fonctions": dict(Counter(f["sorte"] for f in c["fonctions"]))} for c in tous if c not in eligibles]}
    (arguments.sortie / "modifications_git.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in resume.items() if k != "non_eligibles"}, ensure_ascii=False))
    for c in resume["non_eligibles"]:
        print("  non éligible :", json.dumps(c, ensure_ascii=False))


if __name__ == "__main__":
    main()
