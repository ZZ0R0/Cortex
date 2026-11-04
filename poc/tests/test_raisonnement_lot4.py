"""Tests du lot 4 de PLAN-RAISONNEMENT : le diagnostic des tâches sans vert (`code_sachable/diagnostic_lot4.py`), les corps entiers comme
nœuds composés (`code_sachable/corps.py`), les boucles à trous remplies contre des valeurs intermédiaires (`code_sachable/boucles.py`),
le départage du lot 4 (`code_sachable/departage_lot4.py`) et les options de `systeme.py` (`--corps`, `--boucles`, `--corps-sources`,
`--departage appris4`)."""

from __future__ import annotations

import pytest

MUL = {"id": "essai/mul", "entree": "mul_list", "parametres": ["nums1", "nums2"],
       "enonce": "Write a function to multiply two lists using map and lambda function.",
       "tests": ["assert mul_list([1, 2, 3], [4, 5, 6]) == [4, 10, 18]", "assert mul_list([1, 2], [3, 4]) == [3, 8]",
                 "assert mul_list([90, 120], [50, 70]) == [4500, 8400]"], "tests_caches": [], "setup": ""}


def test_raisonnement_lot4_diagnostic():
    """La forme et le patron d'une référence ; les détails d'une boucle à accumulateur."""
    from code_sachable.diagnostic_lot4 import details_de_boucle, forme, patron
    code = "def f(L):\n    s = 0\n    for x in L:\n        if x % 2:\n            s += x * x\n    return s\n"
    fm = forme(code, "f")
    assert fm["instructions"] == 5 and fm["for"] == 1 and fm["if"] == 1 and not fm["recursion"]
    assert patron(fm) == "boucle à accumulateur"
    b = details_de_boucle(code, "f")
    assert b["init"] == ["0"] and b["iterable"] == "paramètre" and b["condition"] and b["retour"] == "acc"
    assert patron(forme("def f(s):\n    for i, c in enumerate(s):\n        if c == 'a':\n            return i\n    return -1\n", "f")) \
        == "boucle de recherche"
    assert patron(forme("def f(a, b):\n    r = a + b\n    return r\n", "f")) == "suite sans boucle"
    assert patron(forme("def g(n):\n    return 1\ndef f(n):\n    return g(n)\n", "f")) == "aide ou classe"
    assert patron(forme("def f(n):\n    return 1 if n < 2 else n * f(n - 1)\n", "f")) == "récursion"


def test_raisonnement_lot4_corps():
    """Un corps extrait (paramètres → A, B ; aide et import recopiés), adapté (locale renommée, natif masqué refusé), muté, criblé."""
    from code_sachable import corps as C
    x = C.corps_d_une_fonction("def div_list(nums1, nums2):\n    result = map(lambda x, y: x / y, nums1, nums2)\n"
                               "    return list(result)\n", "div_list")
    assert x == ("result = map(lambda x, y: x / y, A, B)\nreturn list(result)", 2, [])
    # le contexte du fichier recopié en tête ; un nom inconnu du contexte : pas gardé
    y = C.corps_d_une_fonction("import math\ndef aide(v):\n    return v * 2\ndef f(a):\n    return math.sqrt(aide(a))\n", "f")
    assert y is not None and y[0].startswith("import math") and "def aide(v):" in y[0]
    assert C.corps_d_une_fonction("def f(a):\n    return a + INCONNU\n", "f") is None
    c = C.Corps(texte=x[0], arite=2)
    t = C.adapter(c, ["result", "b"], (0, 1))           # un paramètre qui porte le nom d'une locale : la locale est renommée
    assert "result_ = map(lambda x, y: x / y, result, b)" in t
    assert C.adapter(C.Corps(texte="return list(A)", arite=1), ["list"], (0,)) is None     # `list` masqué par le paramètre
    muts = C.mutations(C.adapter(c, ["nums1", "nums2"], (0, 1)), {"multiply"}, [])
    assert any("x * y" in m[1] for m in muts)
    from code_sachable.bac import Bac
    with Bac() as bac:
        ok = C.cribler(MUL, ["result = map(lambda x, y: x * y, nums1, nums2)\nreturn list(result)",
                             "result = map(lambda x, y: x / y, nums1, nums2)\nreturn list(result)", "while True:\n    pass"], bac)
    assert ok == [True, False, False]


def test_raisonnement_lot4_corps_dans_le_calque():
    """Avec le calque `corps.rkyv` construit : la tâche « multiply two lists » reçoit un corps vert d'une fonction d'entraînement."""
    from code_sachable import corps as C
    if not C.CHEMIN_BASE.exists():
        pytest.skip("calque des corps non construit (`python -m code_sachable.corps construire`)")
    from code_sachable.bac import Bac
    with Bac() as bac:
        r = C.candidats(MUL, bac, k=200)
    assert r["verts"] and r["essayes"] >= len(r["verts"])
    assert any("*" in v["texte"] for v in r["verts"])


def test_raisonnement_lot4_boucles_deduction():
    """La déduction des valeurs intermédiaires : filtre (sous-suite), ajout (élément par tour), somme des tours (différences), recherche."""
    from code_sachable import boucles as B
    couples = [(([1, 2, 3, 4],), [2, 4]), (([6, 7],), [6])]
    d = B.deduire("filtre", couples, [[1, 2, 3, 4], [6, 7]])
    assert [g for _, g in d] == [False, True, False, True, True, False]
    assert B.deduire("ajout", [(([1, 2],), [1, 4])], [[1, 2]]) == [((1, [1, 2]), 1), ((2, [1, 2]), 4)]
    # somme des tours : even_Power_Sum(2) == 272, (3) == 1568, (4) == 5664 → le tour 3 vaut 1296, le tour 4 vaut 4096
    s = B.deduire("somme des tours", [((2,), 272), ((3,), 1568), ((4,), 5664)], [[1, 2], [1, 2, 3], [1, 2, 3, 4]])
    assert ((3, 3), 1296) in s and ((4, 4), 4096) in s
    r = B.deduire("recherche", [(([5, 3, 8],), 3)], [[5, 3, 8]])
    assert r == [((5, [5, 3, 8]), False), ((3, [5, 3, 8]), True)]
    assert B.gabarit_de_boucle("def f(L):\n    a = []\n    for x in L:\n        if x > 0:\n            a.append(x)\n    return a\n", "f") \
        == {"sorte": "filtre", "iterable": "P0", "condition": True}
    assert B.MOTS_NOMBRES_DE("sum of fourth power of first n even natural numbers") == ["4"]


def test_raisonnement_lot4_boucles_candidats():
    """Une boucle verte trouvée par déduction : « count elements within a specific range » (pli par la grammaire) et un filtre."""
    from code_sachable import boucles as B
    from code_sachable.bac import Bac
    t = {"id": "essai/compte", "entree": "count_range_in_list", "parametres": ["li", "min", "max"],
         "enonce": "Write a function to count the number of elements in a list which are within a specific range.",
         "tests": ["assert count_range_in_list([10, 20, 30, 40, 40, 40, 70, 80, 99], 40, 100) == 6",
                   "assert count_range_in_list(['a', 'b', 'c', 'd', 'e', 'f'], 'a', 'e') == 5",
                   "assert count_range_in_list([7, 8, 9, 15, 17, 19, 45], 15, 20) == 3"], "tests_caches": [], "setup": ""}
    with Bac() as bac:
        r = B.candidats(t, bac)
    assert any("<=" in v["texte"] for v in r["verts"]), r


def test_raisonnement_lot4_departage():
    """L'indice littéral, le signe moins qui ne coûte plus, la contrainte de signe ; le repli sans modèle."""
    from code_sachable import departage_lot4 as D
    assert D.indice_litteral("", "def f(L):\n    return [x[2] for x in L]\n") == 1
    assert D.indice_litteral("", "def f(L):\n    return [x[-1] for x in L]\n") == 0
    assert D.indice_litteral("the 2nd element", "def f(L):\n    return [x[2] for x in L]\n") == 1
    assert D.indice_litteral("remove the first 3 items", "def f(L):\n    return L[3:]\n") == 0
    assert D.signes_de_constantes("def f(L):\n    return [x[-1] for x in L]\n") == 1
    assert D.nombre_d_instructions("def f(a):\n    import math\n    v = a + 1\n    return v\n") == 2
    # la contrainte de signe : sur des données où le trait « littéral d'exemple » sépare POSITIVEMENT, son poids reste ≤ 0
    i = D.NOMS4.index("litt_ex")
    taches = []
    for k in range(20):
        a = [0.0] * len(D.NOMS4)
        b = [0.0] * len(D.NOMS4)
        a[i] = 1.0
        taches.append({"X": [a, b], "y": [1, 0]})
    m = D.ajuster(taches, iterations=50)
    assert m["poids_choix"][i] <= 0.0
    m2 = D.ajuster(taches, iterations=50, negatifs=())
    assert m2["poids_choix"][i] > 0.0


def test_raisonnement_lot4_systeme_options():
    """Les options du lot 4 dans `systeme.py` : noms de composition, pièces, sources des corps."""
    from code_sachable import systeme as S
    o = {"concours": True, "compositions": 20, "corps": 300, "boucles": 12, "departage": "appris4", "corps_sources": "corpus,fabrique"}
    nom = S.nom_de_composition(o)
    assert "corps300" in nom and "boucles12" in nom and "departage-appris4" in nom and "corps-sources-corpus-fabrique" in nom
    assert S.PIECES["corps"] == "code_sachable.corps" and S.PIECES["boucles"] == "code_sachable.boucles"
    from code_sachable import concours as co
    assert co.SOURCES.index("corps") < co.SOURCES.index("recherche")


def test_raisonnement_lot4_priorite():
    """« appris4 » : un vert des sources du lot 3 passe devant un vert des sources neuves ; sans lui, le vert des corps est rendu."""
    from code_sachable import departage_lot4 as D
    if D.charger() is None:
        pytest.skip("modèle du lot 4 non écrit (`python -m code_sachable.departage_lot4 entrainer`)")
    base = {"violations": 0, "type_ok": True, "magique": False, "exceptions": 0.0, "frequence": (0, 0, 0), "ordre": 1, "noeuds": 5,
            "relecteur": 0, "vriches": 0, "exc_coh": 0.0, "coherentes": 10, "invariance": 0, "accord": 0.5, "n_tests": 3,
            "type_ecart": 0.0, "instructions": 1, "signes": 0, "indice_litt": 0, "constantes": 0, "litt_exemple": 0, "cout_corps": 3}
    a = dict(base, classe="a", sources=["compositions"], cout=2, rang_global=0)
    b = dict(base, classe="b", sources=["corps"], cout=99, cout_corps=4, instructions=3, rang_global=1)
    assert D.choisir([a, b])[0] == 0
    assert D.choisir([b])[0] == 0
    # le cas MBPP 272 de la passe du lot 3, écrit à la main : `x[-1]` passe devant `x[2]` avec le modèle du lot 4
    c = D.cas_272()
    assert c["lot 4"]["x[-1]"] > c["lot 4"]["x[2]"]
