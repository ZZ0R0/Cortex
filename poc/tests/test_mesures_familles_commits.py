"""Les tests de M2 (`mesures/familles_commits.py`) : la famille de trois commits réels de CommitPackFT dev, lue à la main, et les trois
familles fabriquées du plan 3 reconnues sur des commits écrits pour le test.

Les trois commits réels (voir `test_mesures_couverture_code.py`) :
- 16420 « Print out errors to log. » : un import, un commentaire, une affectation (`log = logging.getLogger(__name__)`) et un appel
  (`log.error(e)`) ajoutés → famille « affectation ajoutée + appel ajouté + commentaire + import », verbe « print » ;
- 1180 « Add history to long description » : deux affectations ajoutées et la valeur du mot-clé `long_description` changée →
  « affectation ajoutée + expression changée », verbe « add », objet « history » ;
- 605 « Add billing_address and migrate data » : un nom importé, `bill.user.billing_address` → `bill.user.userprofile.billing_address`
  (le nom lu change), un élément ajouté à la liste `operations` → « expression changée + import + référence changée + élément de
  collection ».
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mesures import couverture_code as cc  # noqa: E402
from mesures import familles_commits as fc  # noqa: E402
from tests.test_mesures_couverture_code import paquet  # noqa: E402


@pytest.mark.skipif(not cc.DONNEES_COMMITPACKFT.exists(), reason="CommitPackFT absent")
def test_familles_de_trois_commits_reels():
    c = fc.classer_commit(paquet(16420))
    assert c["famille"] == "affectation ajoutée + appel ajouté + commentaire + import"
    assert (c["verbe"], c["objet"]) == ("print", "out")
    c = fc.classer_commit(paquet(1180))
    assert c["famille"] == "affectation ajoutée + expression changée"
    assert c["dominante"] == "affectation ajoutée"
    assert (c["verbe"], c["objet"]) == ("add", "history")
    c = fc.classer_commit(paquet(605))
    assert c["famille"] == "expression changée + import + référence changée + élément de collection"
    assert fc.famille_du_plan3(set(c["sortes"])) is None


def commit(avant: str, apres: str, message: str = "m") -> dict:
    return fc.classer_commit({"chemin": "poc/m.py", "avant": avant, "apres": apres, "message": message})


AVANT = "def f(x, y):\n    total = x + y\n    return total\n\n\ndef g():\n    return f(1, 2)\n"


def test_familles_du_plan3():
    renomme = commit(AVANT, AVANT.replace("total", "somme"))
    assert renomme["famille"] == "définition renommée + référence changée"
    assert fc.famille_du_plan3(set(renomme["sortes"])) == "renommage"
    parametre = commit(AVANT, AVANT.replace("def f(x, y):", "def f(x, y, *, strict):").replace("f(1, 2)", "f(1, 2, strict=False)"))
    assert fc.famille_du_plan3(set(parametre["sortes"])) == "paramètre"
    remplace = commit(AVANT, AVANT.replace("return f(1, 2)", "return f_enveloppe(1, 2)")
                      + "\n\ndef f_enveloppe(*a):\n    return f(*a)\n")
    assert fc.famille_du_plan3(set(remplace["sortes"])) == "remplacement"
    litteral = commit(AVANT, AVANT.replace("f(1, 2)", "f(1, 3)"))
    assert litteral["famille"] == "littéral changé"
    assert fc.famille_du_plan3(set(litteral["sortes"])) is None


def test_verbe_et_objet():
    assert fc.verbe_et_objet("Added logging to the parser") == ("add", "logging")
    assert fc.verbe_et_objet("Fixes typo in docs") == ("fix", "typo")
    assert fc.verbe_et_objet("") == ("", "")
