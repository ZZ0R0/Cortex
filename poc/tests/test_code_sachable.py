"""Tests de C2 (PLAN-CODE-CONTRAINTES) : le bac d'exécution, les tâches spécifiées, les fonctions du corpus, la couverture."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from code_sachable.bac import Bac
from code_sachable.taches import SORTIE, appel_d_entree, litteraux_et_types


def test_bac_vert_rouge_delai_et_reseau_coupe():
    """Le bac rend vert / rouge / délai / invalide, survit à une boucle infinie, et n'a pas de réseau."""
    with Bac(delai=0.3) as bac:
        r = bac.tester(["def f(a, b):\n    return a + b", "def f(a, b):\n    return a - b", "def f(a, b):\n    while True: pass",
                        "def f("], ["assert f(1, 2) == 3"])
        assert [x[0] for x in r] == ["vert", "rouge", "délai", "invalide"]
        assert r[1][1] == "AssertionError"
        sortie = bac.appels("import socket\ndef g(x):\n    return sorted(set(x))",
                            ["g('hello')", "socket.create_connection(('1.1.1.1', 80), timeout=1)", "g"])
        assert sortie[0] == ("valeur", "['e', 'h', 'l', 'o']")
        assert sortie[1] == ("exception", "OSError")          # « Network is unreachable » : aucune interface dans le fils
        assert sortie[2][0] == "non_littéral"


def test_litteraux_et_types_de_la_specification():
    """MBPP test 11 : les littéraux viennent des tests et de l'énoncé, les types des paramètres des entrées des tests."""
    tests = ['assert remove_Occ("hello","l") == "heo"', 'assert remove_Occ("abcda","a") == "bcd"']
    assert appel_d_entree(tests[0]) == "remove_Occ"
    lit, types, elements = litteraux_et_types(tests, "remove_Occ", "Write a function to drop the 2 first 'x'.")
    assert set(lit[:3]) == {"hello", "l", "heo"}
    assert 2 in lit and "x" in lit
    assert types == [["str"], ["str"]]
    lit, types, elements = litteraux_et_types(["assert f([1, -2, 3], 2) == [3]"], "f", "")
    assert -2 in lit and types == [["list"], ["int"]] and elements[0] == ["int"]


@pytest.mark.skipif(not (SORTIE / "taches-mbpp-full.jsonl").exists(), reason="tâches non préparées")
def test_taches_mbpp_preparees():
    """Le fichier de tâches MBPP full : 974 tâches, la référence verte dans le bac pour au moins 970."""
    taches = [json.loads(l) for l in (SORTIE / "taches-mbpp-full.jsonl").open(encoding="utf-8")]
    assert len(taches) == 974
    assert sum(t["cote"] == "test" for t in taches) == 500
    assert sum(t["reference_verte"] for t in taches) >= 970
