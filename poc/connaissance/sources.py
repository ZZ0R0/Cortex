"""Les sources de la base de connaissance de code : quels fichiers `.py` entrent dans quelle base, sous quel chemin.

À quoi ça sert : l'inventaire (`inventaire.py`) et l'ingestion (`ingerer.py`) lisent la même liste ; un fichier compté par l'un est
écrit par l'autre. Quatre sources :
- **stdlib** : la bibliothèque standard de Python 3.13, lue dans le dossier de l'interpréteur du `.venv` (`/usr/lib/python3.13`), hors
  des tests, d'`idlelib`, de `turtledemo` et des dossiers de paquets ; plus un **talon** par module écrit en C (`math`, `_socket`,
  `itertools`…), un fichier `.py` écrit par introspection (`talons.py`) pour que `math.sqrt` soit un nœud comme `os.path.join` ;
- **tiers** : un paquet par projet, lu dans `site-packages` du `.venv` ou dans `data/corpus/paquets/<nom>/` (téléchargé) ;
- **commitpackft** : les fichiers d'avant du partage du témoin (train, dev, test), un projet par dépôt ;
- **cortex** : `poc/` (la base déjà écrite par `code_python.vers_v3`, refaite ici sous le même chemin).

Exemple : `fichiers_stdlib()` → {« logging/__init__.py »: Path(« /usr/lib/python3.13/logging/__init__.py »), …}.
"""

from __future__ import annotations

import json
import sys
import sysconfig
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "connaissance"
PAQUETS_TELECHARGES = RACINE_POC / "data" / "corpus" / "paquets"
BASES = RACINE_POC / "data" / "takalaya"
DONNEES_COMMITPACKFT = RACINE_POC / "data" / "jeux" / "code" / "commitpackft" / "data.jsonl"
PARTAGE_COMMITPACKFT = RACINE_POC / "data" / "jeux" / "temoin" / "partage-commitpackft-20261101.json"

STDLIB = Path(sysconfig.get_paths()["stdlib"])
SITE_PACKAGES = Path(sysconfig.get_paths()["purelib"])
EXCLUS_STDLIB = ("test/", "idlelib/", "turtledemo/", "site-packages/", "dist-packages/", "config-3", "lib-dynload/")


def lister_py(dossier: Path, exclus: tuple[str, ...] = ()) -> dict[str, Path]:
    """Les `.py` d'un dossier, triés, par chemin relatif ; hors `__pycache__`, hors dossiers de tests (`tests/`, `test/`) quand `exclus`
    les nomme, hors chemins qui commencent par un préfixe de `exclus`.

    Exemple : `lister_py(STDLIB, EXCLUS_STDLIB)["json/decoder.py"]` → le chemin du fichier.
    """
    sortie = {}
    for p in sorted(dossier.rglob("*.py")):
        relatif = p.relative_to(dossier).as_posix()
        if "__pycache__" in p.parts or any(relatif.startswith(e) or f"/{e}" in "/" + relatif for e in exclus):
            continue
        if p.is_file():
            sortie[relatif] = p
    return sortie


def fichiers_stdlib() -> dict[str, Path]:
    """Les fichiers de la bibliothèque standard, par chemin relatif à `STDLIB` (`logging/__init__.py`)."""
    return lister_py(STDLIB, EXCLUS_STDLIB)


def partage_commitpackft() -> dict[int, str]:
    """numéro de ligne de `commitpackft/data.jsonl` → côté du partage du témoin (train, dev, test)."""
    partage = json.loads(PARTAGE_COMMITPACKFT.read_text(encoding="utf-8"))
    return {n: cote for cote in ("train", "dev", "test") for n in partage[cote]}


def lignes_commitpackft(numeros: set[int]) -> dict[int, dict]:
    """numéro → la ligne de CommitPackFT (seulement les numéros demandés)."""
    sortie = {}
    with DONNEES_COMMITPACKFT.open(encoding="utf-8") as f:
        for k, ligne in enumerate(f):
            if k in numeros:
                sortie[k] = json.loads(ligne)
    return sortie


def nom_de_depot(repos: str) -> str:
    """Le nom de dépôt d'une ligne de CommitPackFT : le premier du champ `repos`, `/` remplacé par `__` (un nom de calque, pas un
    chemin). Exemple : « imankulov/sentry,BuildingLink/sentry » → « imankulov__sentry »."""
    return repos.split(",")[0].strip().replace("/", "__")
