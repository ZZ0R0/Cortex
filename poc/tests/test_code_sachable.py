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


def test_protocoles_a_et_b_ne_montrent_que_les_tests_visibles():
    """A : les 3 assertions sont visibles, les « challenge » jugent ; B : la première seule est visible, ses littéraux seuls entrent
    dans la spécification, les autres assertions jugent."""
    from code_sachable.taches import _tache, appliquer_protocole
    t = _tache("mbpp-full", "test", "mbpp/17", "Write a function to find the perimeter of a square.",
               "def square_perimeter(a):\n  return 4*a", ["assert square_perimeter(10)==40", "assert square_perimeter(5)==20"],
               "", None, ["assert square_perimeter(7)==28"])
    assert set(t["litteraux"]) == {"10", "40", "5", "20"}            # A : jamais 7 ni 28 (tests juges)
    b = appliquer_protocole(t, "B")
    assert b["tests"] == ["assert square_perimeter(10)==40"]
    assert b["tests_caches"] == ["assert square_perimeter(5)==20", "assert square_perimeter(7)==28"]
    assert set(b["litteraux"]) == {"10", "40"}
    assert appliquer_protocole(t, "A") is t


@pytest.mark.skipif(not (SORTIE / "taches-mbpp-full.jsonl").exists(), reason="tâches non préparées")
def test_taches_mbpp_preparees():
    """Le fichier de tâches MBPP full : 974 tâches, la référence verte dans le bac pour au moins 970."""
    taches = [json.loads(l) for l in (SORTIE / "taches-mbpp-full.jsonl").open(encoding="utf-8")]
    assert len(taches) == 974
    assert sum(t["cote"] == "test" for t in taches) == 500
    assert sum(t["reference_verte"] for t in taches) >= 970


def test_corpus_io_entrees_tirees_des_tests_et_mini_module():
    """C2 pas 2 : les entrées viennent des doctests et des fichiers de test (appels à littéraux, attendu quand il est écrit) ; le
    mini-module ne garde que les imports lus par la fonction et ses aides ; le bac enregistre les sorties."""
    import ast as ast_
    from code_sachable.corpus_io import appels_dans_un_test, entrees_de_doctest, est_candidate, mini_module
    doc = "Carré.\n\n>>> carre(3)\n9\n>>> carre(x)\n4\n"
    assert entrees_de_doctest(doc, "carre") == [("3", "9")]
    test = ("from paquet.outils import carre\nimport paquet.outils as po\n"
            "def test_a():\n    assert carre(2) == 4\n    self.assertEqual(po.carre(5), 25)\n    carre(y)\n")
    appels = appels_dans_un_test(test)
    assert appels[("paquet.outils", "carre")] == [("2", "4"), ("5", "25")]
    texte = ("import os\nimport math\nK = 2\ndef aide(x):\n    return math.sqrt(x)\n"
             "def carre(x):\n    '''Doc.'''\n    return aide(x) ** K\n")
    arbre = ast_.parse(texte)
    f = arbre.body[-1]
    assert est_candidate(f, texte.splitlines())
    m = mini_module(arbre, f)
    assert "import math" in m and "import os" not in m and "K = 2" in m and "def aide" in m
    with Bac() as bac:
        assert bac.appels(m, ["carre(9)", "carre(-1)"]) == [("valeur", "9.0"), ("exception", "ValueError")]


@pytest.mark.skipif(not (SORTIE / "taches-corpus-io.jsonl").exists(), reason="jeu du corpus non préparé")
def test_corpus_io_prepare():
    taches = [json.loads(l) for l in (SORTIE / "taches-corpus-io.jsonl").open(encoding="utf-8")]
    assert len(taches) >= 200
    assert all(t["tests"] and t["tests"][0].startswith(f"assert {t['entree']}(") for t in taches)


@pytest.mark.skipif(not (SORTIE / "gabarits.pkl").exists(), reason="gabarits non comptés")
def test_couverture_rejoue_une_solution_choix_par_choix():
    """C2 pas 3 : `def f(s): t = s.strip() ; return t.upper()` — 2 pas ; l'attribut `.strip` vient des membres de `builtins.str`
    (C1 : les tests donnent des `str`), `.upper` aussi (la variable `t` est typée par le retour de `str.strip`) ; la variable `t` est
    lue au rang 1 ; tout est dans la liste à N = ∞, donc la tâche est exprimable en 2 pas."""
    from code_sachable.couverture import Mesureur
    from code_sachable.listes import Tuteurs
    tache = {"id": "essai/1", "jeu": "essai", "cote": "test", "entree": "f", "enonce": "Strip and upper the string.",
             "code": "def f(s):\n    t = s.strip()\n    return t.upper()\n", "litteraux": ["' a '", "'A'"],
             "types_parametres": [["str"]], "types_elements": [["str"]], "setup": ""}
    T = Tuteurs()
    r = Mesureur(T).mesurer(tache)
    assert r["pas"] == 2
    assert r["exprimable"]["∞"]
    sortes = [e[0] for e in r["evenements"]]
    assert sortes.count("attribut") == 2 and sortes.count("instruction") == 2 and sortes.count("fin de bloc") == 1
    attributs = [e for e in r["evenements"] if e[0] == "attribut"]
    assert all(e[1] is not None and e[1] <= 20 for e in attributs)
    noms = [e for e in r["evenements"] if e[0] == "nom lu"]
    assert noms[-1][1] == 1                                        # `t`, la variable la plus récente
