"""Vérifie les cas de CommitPackFT qui faisaient échouer le jeu des modifications (PLAN-AGENT §11.9, 363 erreurs au 28 octobre 2026) :
chaque cas, réduit à quelques lignes, se rejoue maintenant octet pour octet (ou est rangé « non analysable » quand `tokenize` refuse le
texte). Un test par classe d'erreur. Le test se saute si le `.so` V3 manque.
"""
from __future__ import annotations

import pytest

from code_python import vers_v3
from code_python.analyseur import analyser_sources
from code_python.differences import Modification, rejouer

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")


def rejoue(chemin: str, avant: str, apres: str) -> str:
    m = rejouer(TK, Modification(chemin, avant, apres))
    assert m.niveau in ("règles", "textes des nœuds neufs", "mise en forme"), m.niveau
    return m.niveau


def test_une_propriete_et_son_setter_meme_nom_deux_fois():
    """308 erreurs « le nom « number » désigne déjà #… » : deux `def number` dans une classe (`@property` puis `@number.setter`) ; le
    symbole est une variable qui porte le nom, chaque calque prend son nom suivi de son octet."""
    avant = ("class R:\n    @property\n    def number(self):\n        return self._n\n\n    @number.setter\n"
             "    def number(self, v):\n        self._n = v\n")
    rejoue("poc/r.py", avant, avant.replace("self._n = v", "self._n = int(v)"))


def test_un_import_de_secours_puis_une_definition_du_meme_nom():
    avant = "try:\n    from m import notifier\nexcept ImportError:\n    def notifier(x):\n        print(x)\n"
    rejoue("poc/n.py", avant, avant.replace("print(x)", "print('!', x)"))


def test_un_import_relatif_au_dela_de_la_racine():
    """24 erreurs « nom de notion vide » : `from .. import api` dans un fichier seul — le module relatif garde ses points (`..`)."""
    avant = "try:\n    from .. import api\nexcept ValueError:\n    from floo import api\n"
    rejoue("poc/p.py", avant, avant + "x = api\n")
    projet = analyser_sources({"poc/p.py": avant}, modules="poc")
    assert all(n.attributs.get("nom") != "" for n in projet.noeuds.values())


def test_un_import_etoile_de_soi_meme():
    """19 erreurs « lien réflexif » : `from subprocess import *` dans `…/subprocess.py`, que le dossier du script fait désigner lui-même."""
    avant = "try:\n    from sp32 import *  # noqa\nexcept ImportError:\n    from subprocess import *  # noqa\n"
    rejoue("poc/canaryd/subprocess.py", avant, avant + "X = 1\n")


def test_une_marque_d_ordre_des_octets():
    """7 erreurs `IndexError` : un fichier qui commence par U+FEFF — `ast` et `tokenize` comptent la ligne 1 sans la marque."""
    avant = "\ufeffimport xbmc,json\nx = 1\n"
    rejoue("poc/addon.py", avant, avant.replace("x = 1", "x = 2"))


def test_un_fichier_json_py_qui_s_importe_lui_meme():
    """4 erreurs `RecursionError` : `import json` dans `…/json.py` désigne le fichier lui-même ; `json.dumps` dans `dumps` bouclait."""
    avant = "import json\n\n\nclass E(json.JSONEncoder):\n    pass\n\n\ndef dumps(o):\n    return json.dumps(o, cls=E)\n"
    rejoue("poc/flask_x/json.py", avant, avant.replace("cls=E", "cls=E, indent=2"))


def test_un_retour_chariot_seul_est_non_analysable():
    """1 erreur `TokenError` : des fins de ligne `\\r` seules (l'ancien Mac), que `ast` lit et que `tokenize` refuse : « non
    analysable » (le jeu le range avec le Python 2)."""
    avant = "import re\rimport os\r\rurl = 'x'\r"
    with pytest.raises(SyntaxError):
        rejouer(TK, Modification("poc/c.py", avant, avant + "y = 1\r"))
