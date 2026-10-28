"""Le jeu des modifications en opérations (PLAN-AGENT §11.3) : chaque fichier modifié d'un commit, écrit en opérations sur les nœuds
(`differences.py`) et rejoué dans takalaya jusqu'au texte d'après, octet pour octet.

À quoi ça sert : c'est le jeu d'entraînement et de test du modèle de monde B (le modèle lit le fichier d'avant et le message du commit,
écrit les opérations ; takalaya rend le texte). Deux sources :
- `git` : les 100 commits de Cortex de `data/jeux/code/modifications_git.jsonl` (`historique.py`) ; pour chacun, chaque `.py` modifié
  (présent avant et après) ; les commits qui ont des tests (84) sont relancés dans une copie de `poc/` à l'état du commit (`git archive`)
  pour savoir s'ils sont exécutables ;
- `commitpackft` : CommitPackFT Python (Muennighoff 2023, `bigcode/commitpackft`, `data/python/data.jsonl`, 56 025 commits d'un fichier),
  gardés si la licence du dépôt est permissive (mit, bsd-2-clause, bsd-3-clause, apache-2.0, isc, unlicense, cc0-1.0 : 50 152) — agpl,
  lgpl, mpl, artistic, epl et inconnue sont écartées et comptées.

Ce qu'on mesure : opérations par fichier et par commit (par sorte), la part rejouée exactement par les seules règles, avec les textes des
nœuds neufs, avec la mise en forme de nœuds existants, et l'octet de texte qu'il a fallu donner ; les fichiers que Python 3.13 n'analyse
pas (du Python 2) sont comptés à part.

Sorties : `data/jeux/code/operations_<source>.jsonl` (une ligne par fichier modifié : méta, opérations, niveau) et
`data/jeux/code/operations_<source>.resume.json`.
Lancement : `cd poc && ../.venv/bin/python -m code_python.jeu_operations --source git` (puis `--source commitpackft --processus 24`).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import shutil
import statistics
import subprocess
import tarfile
import tempfile
import time
from collections import Counter
from pathlib import Path

from code_python.analyseur import RACINE_POC
from code_python.differences import Modification, rejouer

DEPOT = RACINE_POC.parent
JEUX = RACINE_POC / "data" / "jeux" / "code"
LICENCES_PERMISSIVES = {"mit", "bsd-2-clause", "bsd-3-clause", "apache-2.0", "isc", "unlicense", "cc0-1.0"}

_TK = None


def _module():
    global _TK
    if _TK is None:
        from code_python.vers_v3 import charger_takalaya_v3
        _TK = charger_takalaya_v3()
    return _TK


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=DEPOT, capture_output=True, text=True, check=True).stdout


def traiter(paquet: dict) -> dict:
    """Un fichier modifié → ses opérations rejouées. `paquet` : chemin, avant, après, et la méta (sha, message…).

    Ce qu'elle fait : `rejouer` ; le résultat sans les clés internes (`_après`) ; une erreur (fichier non analysable, refus de takalaya)
    est rendue comme niveau « non analysable » ou « erreur : … ».
    """
    meta = {k: v for k, v in paquet.items() if k not in ("avant", "apres", "style")}
    debut = time.perf_counter()
    try:
        m = rejouer(_module(), Modification(paquet["chemin"], paquet["avant"], paquet["apres"], style=paquet.get("style")))
    except SyntaxError as erreur:
        return {**meta, "niveau": "non analysable", "erreur": str(erreur)[:200]}
    except Exception as erreur:  # noqa: BLE001 — un refus de takalaya ou un défaut du rejeu est un résultat, compté
        return {**meta, "niveau": "erreur", "erreur": f"{type(erreur).__name__}: {str(erreur)[:300]}"}
    ops = [{k: v for k, v in o.items() if not k.startswith("_")} for o in m.ops]
    convention = rejouer_en_texte(m, ops, paquet["apres"]) if m.niveau in ("règles", "textes des nœuds neufs", "mise en forme") else {}
    return {**meta, "niveau": m.niveau, "operations": ops, **convention, "sortes": dict(Counter(o["op"] for o in ops)), "textes": m.textes,
            "octets_de_texte": m.octets_de_texte, "octets_apres": len(paquet["apres"].encode("utf-8")),
            "secondes": round(time.perf_counter() - debut, 3)}


def rejouer_en_texte(m: Modification, ops: list[dict], apres: str) -> dict:
    """La preuve de la convention (PLAN-AGENT §11.4) : chaque opération écrite en texte (`<op> … </op>`), relue (le même dict), puis
    exécutée par l'exécuteur en texte dans une version neuve de la même base ; le fichier rendu doit être le texte d'après.

    Rend : l'aller-retour du texte (vrai si chaque opération se relit à l'identique), le rejeu (vrai si chaque résultat est `ok` et le
    rendu égal au texte d'après), le nombre de caractères des opérations en texte.
    """
    from code_python.convention import ExecuteurTexte, ecrire_op, lire_op
    textes = [ecrire_op(o) for o in ops]
    aller_retour = [lire_op(x) for x in textes] == ops
    t, fichier = m.base
    version = t.m.open_version(fichier)
    try:
        executeur = ExecuteurTexte(t, version)
        resultats = [executeur.executer(x) for x in textes]
        rendu = t.m.render_source(fichier, version)
    finally:
        t.m.drop_version(version)
    erreurs = [r for r in resultats if not r.startswith("ok")]
    return {"texte : aller-retour": aller_retour, "texte : rejeu exact": not erreurs and rendu == apres,
            "texte : caractères": sum(len(x) for x in textes), "texte : erreurs": erreurs[:3]}


# ═══════════════════════════════ les sources ═══════════════════════════════

def paquets_git(chemin_jeu: Path = JEUX / "modifications_git.jsonl") -> list[dict]:
    """Chaque `.py` modifié (statut M : présent avant et après) des commits du jeu git, avec ses deux textes."""
    paquets = []
    for ligne in chemin_jeu.open(encoding="utf-8"):
        commit = json.loads(ligne)
        sortie = git("diff", "--name-status", "-z", commit["parent"], commit["sha"], "--", "*.py").split("\x00")
        i = 0
        while i < len(sortie) and sortie[i]:
            statut, chemin = sortie[i], sortie[i + 1]
            i += 2
            if statut != "M":
                if statut.startswith(("R", "C")):
                    i += 1
                continue
            try:
                avant = git("show", f"{commit['parent']}:{chemin}")
                apres = git("show", f"{commit['sha']}:{chemin}")
            except subprocess.CalledProcessError:
                continue
            paquets.append({"source": "git", "sha": commit["sha"], "message": commit["message"].splitlines()[0][:200], "chemin": chemin,
                            "avant": avant, "apres": apres})
    return paquets


def paquets_commitpackft(chemin: Path = JEUX / "commitpackft" / "data.jsonl") -> tuple[list[dict], Counter]:
    """Les commits de CommitPackFT Python à licence permissive (les autres comptés par licence)."""
    paquets, ecartes = [], Counter()
    for numero, ligne in enumerate(chemin.open(encoding="utf-8")):
        d = json.loads(ligne)
        if d["license"] not in LICENCES_PERMISSIVES:
            ecartes[d["license"]] += 1
            continue
        if d["old_file"] != d["new_file"] or not d["old_contents"] or not d["new_contents"]:
            ecartes["fichier renommé, créé ou vidé"] += 1
            continue
        paquets.append({"source": "commitpackft", "numero": numero, "commit": d["commit"], "depot": d["repos"].split(",")[0],
                        "licence": d["license"], "message": d["subject"][:200], "chemin": "poc/" + d["new_file"].replace("\\", "/"),
                        "avant": d["old_contents"], "apres": d["new_contents"]})
    return paquets, ecartes


# ═══════════════════════════════ les tests des commits git ═══════════════════════════════

def tests_executables(chemin_jeu: Path = JEUX / "modifications_git.jsonl", temporaire: Path | None = None, delai: int = 600) -> dict:
    """Les commits du jeu git qui ont des tests : ces tests, lancés dans une copie de `poc/` à l'état du commit (sans `data/`), passent-ils ?

    Ce qu'elle fait : `git archive <sha> poc` dépaqueté dans un dossier temporaire ; la commande pytest du commit (celle de
    `historique.py`) lancée avec l'interpréteur du `.venv` ; la dernière ligne de pytest gardée ; « passent » = code de retour 0.
    """
    bilan = Counter()
    lignes = []
    for ligne in chemin_jeu.open(encoding="utf-8"):
        commit = json.loads(ligne)
        if not commit.get("tests"):
            continue
        bilan["commits avec tests"] += 1
        dossier = Path(tempfile.mkdtemp(prefix="tests-commit-", dir=temporaire))
        try:
            archive = subprocess.run(["git", "archive", commit["sha"], "poc"], cwd=DEPOT, capture_output=True, check=True).stdout
            chemin_archive = dossier / "poc.tar"
            chemin_archive.write_bytes(archive)
            with tarfile.open(chemin_archive) as tar:
                tar.extractall(dossier, filter="data")
            cibles = []
            for test in commit["tests"]:
                commande = test["commande"].split("pytest -q ", 1)[1].split()
                cibles += commande
            processus = subprocess.run([str(DEPOT / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", *cibles],
                                       cwd=dossier / "poc", capture_output=True, text=True, timeout=delai)
            fin = (processus.stdout.strip().splitlines() or [processus.stderr[-200:]])[-1]
            passe = processus.returncode == 0
        except subprocess.TimeoutExpired:
            fin, passe = f"plus de {delai} s", False
        finally:
            shutil.rmtree(dossier, ignore_errors=True)
        bilan["tests qui passent"] += passe
        lignes.append({"sha": commit["sha"][:7], "passent": passe, "pytest": fin})
    return {**bilan, "commits": lignes}


# ═══════════════════════════════ le tout ═══════════════════════════════

def resumer(resultats: list[dict]) -> dict:
    """Les chiffres du jeu : niveaux, opérations par fichier et par commit, octets de texte donnés."""
    niveaux = Counter(r["niveau"] for r in resultats)
    rejoues = [r for r in resultats if "operations" in r]
    par_commit: dict = {}
    for r in rejoues:
        cle = r.get("sha") or r.get("commit")
        par_commit.setdefault(cle, []).append(r)
    ops_par_commit = [sum(len(r["operations"]) for r in rs) for rs in par_commit.values()]
    sortes = Counter()
    for r in rejoues:
        sortes.update(r["sortes"])
    entiers = [r for r in rejoues if any(o["op"] == "texte" and len(o["texte"].encode("utf-8")) == r["octets_apres"] for o in r["operations"])]
    mise_en_forme = Counter(o["type"] for r in rejoues for o in r["operations"]
                            if o["op"] == "créer" and o["type"] in ("ligne_vide", "commentaire", "commentaire_de_fin"))
    exacts_commit = sum(1 for rs in par_commit.values() if all(r["niveau"] in ("règles", "textes des nœuds neufs", "mise en forme") for r in rs))
    regles_commit = sum(1 for rs in par_commit.values() if all(r["niveau"] == "règles" for r in rs))
    return {
        "fichiers": len(resultats), "niveaux": dict(niveaux.most_common()),
        "fichiers rejoués exactement": sum(niveaux[n] for n in ("règles", "textes des nœuds neufs", "mise en forme")),
        "commits": len(par_commit), "commits rejoués exactement (tous leurs fichiers)": exacts_commit,
        "commits rejoués par les seules règles": regles_commit,
        "opérations par commit : médiane, moyenne, max": [statistics.median(ops_par_commit) if ops_par_commit else 0,
                                                          round(statistics.mean(ops_par_commit), 1) if ops_par_commit else 0,
                                                          max(ops_par_commit, default=0)],
        "opérations par sorte": dict(sortes.most_common()),
        "nœuds de mise en forme créés (PLAN-AGENT §11.7)": dict(mise_en_forme.most_common()),
        "fichiers à texte entier donné, octets": [len(entiers), sum(r["octets_apres"] for r in entiers)],
        "octets de texte donnés / octets des fichiers d'après": [sum(r["octets_de_texte"] for r in rejoues),
                                                                 sum(r["octets_apres"] for r in rejoues)],
        "secondes de rejeu (somme)": round(sum(r.get("secondes", 0) for r in rejoues), 1),
        "convention en texte : aller-retour exact": sum(1 for r in rejoues if r.get("texte : aller-retour")),
        "convention en texte : rejeu exact": sum(1 for r in rejoues if r.get("texte : rejeu exact")),
        "convention en texte : caractères des opérations (somme)": sum(r.get("texte : caractères", 0) for r in rejoues),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="les modifications en opérations, rejouées dans takalaya")
    parser.add_argument("--source", choices=["git", "commitpackft"], default="git")
    parser.add_argument("--processus", type=int, default=8)
    parser.add_argument("--limite", type=int, default=0, help="les N premiers fichiers seulement (0 : tous)")
    parser.add_argument("--sans-tests", action="store_true")
    parser.add_argument("--temporaire", type=Path, default=None)
    parser.add_argument("--style", default=None, help="le style d'écriture (schema.STYLES) ; les sorties d'un autre style que le défaut "
                                                     "prennent son nom en suffixe")
    arguments = parser.parse_args()
    debut = time.time()
    ecartes = Counter()
    if arguments.source == "git":
        paquets = paquets_git()
    else:
        paquets, ecartes = paquets_commitpackft()
    if arguments.limite:
        paquets = paquets[:arguments.limite]
    suffixe = f".{arguments.style}" if arguments.style and arguments.style != "unparse" else ""
    for paquet in paquets:
        paquet["style"] = arguments.style
    with multiprocessing.get_context("fork").Pool(arguments.processus, maxtasksperchild=200) as pool:
        resultats = list(pool.imap(traiter, paquets, chunksize=4))
    sortie = JEUX / f"operations_{arguments.source}{suffixe}.jsonl"
    with sortie.open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    resume = {"source": arguments.source, **resumer(resultats), "écartés (licence ou fichier)": dict(ecartes.most_common()),
              "erreurs (exemples)": [{"chemin": r["chemin"], "erreur": r["erreur"]} for r in resultats if r["niveau"] == "erreur"][:15]}
    precedent = JEUX / f"operations_{arguments.source}.resume.json"
    resume["style"] = arguments.style or "unparse"
    if arguments.source == "git" and not arguments.sans_tests:
        resume["tests exécutables"] = tests_executables(temporaire=arguments.temporaire)
    elif arguments.source == "git" and precedent.exists() and "tests exécutables" in json.loads(precedent.read_text()):
        resume["tests exécutables"] = json.loads(precedent.read_text())["tests exécutables"]   # les tests ne dépendent pas du rejeu
    resume["secondes"] = round(time.time() - debut, 1)
    (JEUX / f"operations_{arguments.source}{suffixe}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in resume.items() if k != "tests exécutables"}, ensure_ascii=False, indent=1))
    if "tests exécutables" in resume:
        print(json.dumps({k: v for k, v in resume["tests exécutables"].items() if k != "commits"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
