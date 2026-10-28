"""L'environnement de la réflexion gelé au commit qui a produit le jeu (adaptateur du pilote sur le code, PLAN-REFLEXION §11).

À quoi ça sert : le pilote s'entraîne sur les trajectoires du jeu `data/jeux/reflexion/` (écrit le 28 octobre à 04 h 25 par
`reflexion/jeu.py` au commit `9f51f22`), puis agit en boucle fermée dans l'environnement. Les deux doivent voir le MÊME environnement :
mêmes ids dans la base (490 042), mêmes vues, même masque. Or `poc/reflexion/` et `poc/code_python/` changent pendant ce travail (deux
autres agents y écrivent : les tâches de recherche, le rendu) ; l'analyseur modifié donne d'autres ids. Ce module ne touche à rien de
ces dossiers : il en dépaquette une copie au commit voulu (`git archive`) dans `data/jeux/pilote/code/gel-<sha>/poc/`, avec un lien
`data` vers le vrai `poc/data` (les instantanés, le cache de pytest, le tokeniseur), et une copie du module takalaya V3 (`takalaya.so`) :
l'agent de la bascule V3 peut remplacer celui de `data/code_python/v3/` pendant les mesures.

Exemple : `installer()` avant tout `import reflexion` ; `tk = takalaya_gele()` ; `import reflexion.environnement` vient alors du gel.
Ce qu'elle fait : dépaquette une fois (seulement `reflexion` et `code_python` : `pilote` reste celui de ce dépôt), lie `.venv`, met
le dossier du gel en tête de `sys.path`.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
DEPOT = RACINE_POC.parent
DOSSIER = RACINE_POC / "data" / "jeux" / "pilote" / "code"
SHA_DU_JEU_V1 = "9f51f22188ac4a7a163d5bd73807bc2b174c2274"     # `resume.json` du jeu v1 : « code de l'analyseur », arbre propre
PAQUETS = ("poc/reflexion", "poc/code_python")
MODULE_V3 = RACINE_POC / "data" / "code_python" / "v3" / "takalaya.so"


def dossier_du_gel(sha: str = SHA_DU_JEU_V1) -> Path:
    return DOSSIER / f"gel-{sha[:7]}"


def geler(sha: str = SHA_DU_JEU_V1) -> Path:
    """Dépaquette `poc/reflexion` et `poc/code_python` au commit `sha` (une seule fois) ; rend le dossier qui contient `poc/`."""
    cible = dossier_du_gel(sha)
    if (cible / "poc" / "reflexion").exists():
        return cible
    provisoire = cible.with_name(cible.name + ".provisoire")
    shutil.rmtree(provisoire, ignore_errors=True)
    provisoire.mkdir(parents=True)
    archive = subprocess.run(["git", "archive", sha, *PAQUETS], cwd=DEPOT, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(provisoire, filter="data")
    (provisoire / "poc" / "data").symlink_to(RACINE_POC / "data")
    if MODULE_V3.exists():
        shutil.copy2(MODULE_V3, provisoire / "takalaya.so")
    provisoire.rename(cible)
    return cible


def lier_le_venv(cible: Path) -> None:
    """`controles.lancer_pytest` lance `RACINE_POC.parent/.venv/bin/python` : dans le gel, `gel-<sha>/.venv` doit mener au vrai `.venv`
    (sans ce lien, tout pytest qui ne vient pas du cache lève FileNotFoundError — trouvé à la première boucle fermée) ; et `.git` au vrai
    dépôt (les commits relus par `git show`)."""
    lien = cible / ".venv"
    if not lien.exists():
        lien.symlink_to(DEPOT / ".venv")
    # `code_python.jeu_operations.paquets_git` lit les commits par `git diff` / `git show` depuis `RACINE_POC.parent` : le dossier du gel
    # doit mener aux objets du vrai dépôt (lectures seules)
    lien = cible / ".git"
    if not lien.exists():
        lien.symlink_to(DEPOT / ".git")


def installer(sha: str = SHA_DU_JEU_V1) -> Path:
    """Met le gel en tête de `sys.path` ; à appeler avant le premier `import reflexion` ou `import code_python`. Si l'un d'eux est déjà
    importé depuis l'arbre de travail (un pytest qui a collecté `test_reflexion_*`), il est gardé tel quel : rend le dossier du gel, et
    `vivant()` dit lequel est chargé."""
    cible = geler(sha)
    lier_le_venv(cible)
    chemin = str(cible / "poc")
    if chemin not in sys.path:
        sys.path.insert(0, chemin)
    return cible


def vivant() -> bool:
    """Vrai si `reflexion` est chargé depuis l'arbre de travail et non depuis un gel."""
    module = sys.modules.get("reflexion")
    return module is not None and "gel-" not in str(getattr(module, "__file__", ""))


def takalaya_gele(sha: str = SHA_DU_JEU_V1):
    """Le module takalaya V3 copié dans le gel (celui qui a produit le jeu), chargé par son chemin comme le fait `poc/reflexion/`."""
    from code_python.vers_v3 import charger_takalaya_v3
    chemin = dossier_du_gel(sha) / "takalaya.so"
    return charger_takalaya_v3(chemin if chemin.exists() else MODULE_V3)
