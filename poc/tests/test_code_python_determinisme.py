"""Vérifie que l'analyse ne dépend ni du dossier courant, ni de `sys.path`, ni de ce que le processus a importé, ni de `PYTHONHASHSEED`
(code_python/analyseur.py : `categorie_de_module`, `modules_connus` ; code_python/portee.py : `deplacer_les_globales`)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from code_python.analyseur import MODULES_CONNUS, analyser_sources, noms_de_premier_niveau
from code_python.operations import Index

POC = Path(__file__).resolve().parent.parent

SOURCE = ("import utils\nimport distutils.log\nimport imp\nimport numpy\nimport re\nfrom tests import aide\n\n"
          "def init():\n    global c, b, a\n    a = 1\n    c = 2\n    b = 3\n")


def categories(projet) -> dict[str, str]:
    index = Index(projet.operations())
    return {index.attributs[n]["nom"]: index.attributs[n]["catégorie"] for n, t in index.types.items() if t == "module_externe"}


def test_la_categorie_ne_depend_ni_du_dossier_courant_ni_de_find_spec(tmp_path, monkeypatch):
    """Un dossier courant qui contient un paquet `utils/` et `tests/`, mis en tête de `sys.path`, et `find_spec` qui casse : les
    catégories sont celles de la liste figée."""
    for nom in ("utils", "tests"):
        (tmp_path / nom).mkdir()
        (tmp_path / nom / "__init__.py").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))

    def interdit(*_):
        raise AssertionError("find_spec appelé")
    monkeypatch.setattr(importlib.util, "find_spec", interdit)
    assert categories(analyser_sources({"p/m.py": SOURCE})) == {
        "utils": "introuvable", "distutils": "bibliothèque standard", "distutils.log": "bibliothèque standard",
        "imp": "bibliothèque standard", "numpy": "installé", "re": "bibliothèque standard", "tests": "introuvable"}


def test_noms_de_premier_niveau(tmp_path):
    """Les noms importables d'un dossier de `site-packages`, lus sur le disque : paquets, modules, extensions ; ni `numpy.libs`, ni
    `__pycache__`, ni un `.so` renommé."""
    for dossier in ("numpy", "numpy.libs", "__pycache__", "google"):
        (tmp_path / dossier).mkdir()
    for fichier in ("six.py", "indexed_bzip2.cpython-313-x86_64-linux-gnu.so", "takalaya.so.avant-v3", "x.pth", "README"):
        (tmp_path / fichier).write_text("")
    assert noms_de_premier_niveau(tmp_path) == {"numpy", "google", "six", "indexed_bzip2"}


def test_la_liste_figee_est_versionnee_et_complete():
    """`modules_connus.json` : la bibliothèque standard de 3.13 et ses modules retirés ; les paquets du `.venv` qu'emploie poc/."""
    donnees = json.loads(MODULES_CONNUS.read_text(encoding="utf-8"))
    assert set(sys.stdlib_module_names) <= set(donnees["bibliothèque standard"])
    assert {"distutils", "imp", "asyncore", "cgi"} <= set(donnees["bibliothèque standard"])
    assert {"numpy", "torch", "spacy", "pytest", "takalaya"} <= set(donnees["installés"])
    assert not set(donnees["installés"]) & set(donnees["bibliothèque standard"])


def test_les_operations_sont_les_memes_dans_deux_processus(tmp_path):
    """Deux processus : dossiers courants différents, `PYTHONHASHSEED` différents, l'un a importé setuptools et distutils avant
    (le `DistutilsMetaFinder` qui changeait la réponse de `find_spec`) : les opérations sont identiques octet pour octet."""
    programme = ("import json, sys\n"
                 "if sys.argv[1] == 'importe':\n    import setuptools, _distutils_hack, distutils.log  # noqa\n"
                 "from code_python.analyseur import analyser_sources\n"
                 f"print(json.dumps(analyser_sources({{'p/m.py': {SOURCE!r}}}).operations(), ensure_ascii=False, sort_keys=True))\n")
    sorties = []
    for graine, dossier, ordre in (("1", POC, "rien"), ("2", tmp_path, "importe")):
        environnement = {**os.environ, "PYTHONHASHSEED": graine, "PYTHONPATH": str(POC)}
        sorties.append(subprocess.run([sys.executable, "-c", programme, ordre], cwd=dossier, env=environnement, capture_output=True,
                                      check=True).stdout)
    assert sorties[0] == sorties[1] and len(sorties[0]) > 1000
    variables = [o["attributs"]["nom"] for o in json.loads(sorties[0])
                 if o["op"] == "creer_noeud" and o["type"] == "variable"]
    assert variables[:3] == ["a", "c", "b"]        # l'ordre des liaisons dans le texte, pas celui de l'ensemble des `global`
