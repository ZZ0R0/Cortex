"""L'exécution pour les tuteurs G7 : lancer les tests d'une tâche sur un texte (fautif, corrigé, réduit) et lire ce que chaque test exécute.

À quoi ça sert : les tuteurs d'exécution (cas 2 par le spectre, 4 « l'erreur a-t-elle changé », 14 le test qui sépare, 15 le fait qui
départage, 16 la réduction, 17 b les appelants, 19 la valeur observée, 20 la bissection) ont besoin du verdict de chaque test et des
lignes exécutées.

Exemple : executer({"poc/ingestion/regles/voisinage.py": texte_fautif}, ["tests/test_voisinage.py"], "ingestion/regles/voisinage.py",
(205, 221)) → {"tests": {"tests/test_voisinage.py::test_une_autre_parente_accolee": {"issue": "failed", "lignes": {...}, "appels": [...],
…}, …}, "secondes": 2.1, "fin": "1 failed, 6 passed in 1.42s"}.

Ce qu'elle fait : une copie neuve de l'instantané `ae2d2a5` (`data/reflexion/instantanes/ae2d2a56aee0/poc`, 4,7 Mo) dans
`data/tuteurs/g7…/tmp/`, les textes écrits par-dessus, pytest lancé avec le greffon `greffons_g7/spectre_g7_pytest.py` et le module
takalaya figé des tests de la réflexion (`reflexion.controles.MODULE_DES_TESTS`) ; le résultat est gardé sur le disque par empreinte
(textes, cibles, fonction visée, version du greffon) : le même état ne se relance jamais.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tuteurs import RACINE_POC
from tuteurs.g7_reflexion_diagnostic import DOSSIER_G7, INSTANTANE

GREFFONS = Path(__file__).resolve().parent / "greffons_g7"
CACHE = DOSSIER_G7 / "execution"
VERSION = "1"


def module_des_tests() -> Path:
    from reflexion.controles import MODULE_DES_TESTS
    return MODULE_DES_TESTS


# Les fichiers de test jamais lancés ici : ceux qui chargent un modèle ou entraînent un réseau (incident du 3 novembre, 0 h 20 :
# `tests/test_lecteur_paragraphe.py` sous le greffon a pris 25 Go). Un lancement est en plus borné à 12 Go d'espace d'adressage
# (`RLIMIT_AS`) et n'est lancé que si la machine a au moins 10 Go disponibles.
EXCLUS = {"tests/test_lecteur_paragraphe.py", "tests/test_interaction_modele.py", "tests/test_lecteur.py", "tests/test_marcheur.py",
          "tests/test_pilote_modele.py", "tests/test_politique.py", "tests/test_interface_modele.py", "tests/test_relations_v2.py"}
MEMOIRE_MAX = 12 * 1024 ** 3
DISPONIBLE_MIN_KO = 10 * 1024 ** 2


def disponible_ko() -> int:
    for ligne in open("/proc/meminfo"):
        if ligne.startswith("MemAvailable:"):
            return int(ligne.split()[1])
    return 0


def _borner():
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMOIRE_MAX, MEMOIRE_MAX))


def empreinte(*parties) -> str:
    return hashlib.sha256(json.dumps(parties, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def executer(textes: dict[str, str], cibles: list[str], cible_fichier: str = "", lignes: tuple[int, int] = (0, 0),
             delai: int = 300) -> dict:
    """pytest sur `cibles` dans une copie de l'instantané où les `textes` (« poc/… » → texte) sont écrits ; rend les tests et leurs données
    (voir l'en-tête du module). Gardé par empreinte dans `data/tuteurs/g7…/execution/`."""
    cle = empreinte(sorted(textes.items()), cibles, cible_fichier, list(lignes), VERSION)
    chemin = CACHE / cle[:2] / f"{cle}.json.gz"
    if chemin.exists():
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            return {**json.load(f), "en_cache": True}
    lancees = [c for c in cibles if c.split("::")[0] not in EXCLUS]
    if not lancees:
        return {"tests": {}, "secondes": 0.0, "fin": "exclu (fichier de test qui charge un modèle)", "en_cache": False}
    while disponible_ko() < DISPONIBLE_MIN_KO:
        time.sleep(30)
    (DOSSIER_G7 / "tmp").mkdir(parents=True, exist_ok=True)
    dossier = Path(tempfile.mkdtemp(prefix="g7-", dir=DOSSIER_G7 / "tmp"))
    try:
        copie = dossier / "poc"
        shutil.copytree(INSTANTANE / "poc", copie, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        for c, x in textes.items():
            (copie / c.removeprefix("poc/")).write_text(x, encoding="utf-8")
        sortie = dossier / "spectre.jsonl"
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0",
               "PYTHONPATH": os.pathsep.join([str(module_des_tests()), str(GREFFONS)]),
               "G7_SORTIE": str(sortie), "G7_CIBLE_FICHIER": cible_fichier.removeprefix("poc/"),
               "G7_CIBLE_LIGNES": f"{lignes[0]}-{lignes[1]}", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
               "MKL_NUM_THREADS": "1"}
        debut = time.perf_counter()
        try:
            p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                "-p", "spectre_g7_pytest", *lancees], cwd=copie, capture_output=True, text=True, timeout=delai, env=env,
                               preexec_fn=_borner)
            l = p.stdout.strip().splitlines()
            fin = l[-1] if l else p.stderr[-300:]
        except subprocess.TimeoutExpired:
            fin = f"plus de {delai} s"
        tests = {}
        if sortie.exists():
            for x in sortie.read_text(encoding="utf-8").splitlines():
                if x.strip():
                    d = json.loads(x)
                    tests[d.pop("test")] = d
        resultat = {"tests": tests, "secondes": round(time.perf_counter() - debut, 2), "fin": fin}
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(chemin, "wt", encoding="utf-8") as f:
            json.dump(resultat, f, ensure_ascii=False)
        return {**resultat, "en_cache": False}
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


def rouges(resultat: dict) -> set[str]:
    return {t for t, d in resultat["tests"].items() if d["issue"] == "failed"}


def signature_des_rouges(resultat: dict) -> frozenset:
    """Les tests rouges avec leur exception et leur message : deux états ont « la même erreur » si cette signature est la même."""
    return frozenset((t, d.get("exception"), d.get("message")) for t, d in resultat["tests"].items() if d["issue"] == "failed")
