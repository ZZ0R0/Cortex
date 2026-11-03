"""I7 : les traces de référence (`code_sachable/traces.py`).

Vérifie : les noms écrits par une instruction ; l'instrumentation (pas « après », « tour », « fin de bloc », « retour ») ; la trace de
MBPP 12 dans le bac (valeur, empreinte, propriétés) ; une fonction récursive n'écrit que les pas de son exécution la plus extérieure ;
les propriétés calculées ici et dans le fils sont les mêmes."""

import ast

from code_sachable.bac import Bac
from code_sachable.traces import INDICE, instrumenter, lire_proprietes, noms_ecrits, proprietes, tracer


def test_raisonnement_traces_noms_ecrits():
    def n(src):
        return noms_ecrits(ast.parse(src).body[0])
    assert n("v1 = sorted(M)") == ["v1"]
    assert n("a, (b, *c) = x") == ["a", "b", "c"]
    assert n("acc.append(x)") == ["acc"]
    assert n("x[i] += 1") == ["x"]
    assert n("for i, c in enumerate(s):\n    n += 1\n    if c: r.append(c)") == ["i", "c", "n", "r"]
    assert n("return a + b") == ["__ret"]
    assert n("print(x)") == []


def test_raisonnement_traces_instrumentation_et_mbpp_12():
    code = "def sort_matrix(M):\n    result = sorted(M, key=sum)\n    return result\n"
    source, inst = instrumenter(code, "sort_matrix")
    assert [d["sorte"] for d in inst] == ["Assign", "Return"]
    assert "__i7t(0, 'a', locals())" in source and "return __i7r(1, result)" in source
    t = {"id": "essai/12", "entree": "sort_matrix", "parametres": ["M"], "code": code,
         "tests": ["assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]]) == [[1, 1, 1], [1, 2, 3], [2, 4, 5]]",
                   "assert sort_matrix([[5, 8, 9], [6, 4, 3], [2, 1, 4]]) == [[2, 1, 4], [6, 4, 3], [5, 8, 9]]"]}
    with Bac(delai=0.5) as bac:
        tr = tracer(t, bac)
    assert len(tr["executions"]) == 2
    e = tr["executions"][1]
    assert e["fin"] == "ok" and e["visible"]
    pas = {(p["s"], p["k"]): p for p in e["pas"]}
    v = pas[(0, "a")]["ecrit"]["result"]
    assert v["v"] == "[[2, 1, 4], [6, 4, 3], [5, 8, 9]]" and v["c"] == "l" and v["t"] == 3
    P = lire_proprietes(v["p"])
    assert P["égale_sortie"] and P["même_contenu_entrée"] and P["même_longueur_entrée"] and not P["égale_entrée"]
    assert P["croissant"] is False                     # [2, 1, 4] > [6, 4, 3] est faux : pas croissant au sens de Python
    assert pas[(1, "r")]["ecrit"]["__ret"]["e"] == v["e"]   # même valeur, même empreinte


def test_raisonnement_traces_boucle_et_recursion():
    code = ("def carres(nums):\n    acc = []\n    for x in nums:\n        acc.append(x * x)\n    return acc\n"
            "def fact(n):\n    if n <= 1:\n        return 1\n    r = n * fact(n - 1)\n    return r\n")
    t = {"id": "essai/carres", "entree": "carres", "parametres": ["nums"], "code": code,
         "tests": ["assert carres([1, 2, 3, 4, 5, 6, 7, 8]) == [1, 4, 9, 16, 25, 36, 49, 64]"]}
    with Bac(delai=0.5) as bac:
        tr = tracer(t, bac)
        e = tr["executions"][0]
        assert e["comptes"] == {"0a": 1, "1t": 8, "2a": 8, "1f": 1, "3r": 1}
        assert sum(1 for p in e["pas"] if p["s"] == 2) == 6              # 6 exécutions écrites, les autres comptées
        fin = next(p for p in e["pas"] if p["k"] == "f")
        assert fin["ecrit"]["acc"]["v"] == "[1, 4, 9, 16, 25, 36, 49, 64]"
        tf = {"id": "essai/fact", "entree": "fact", "parametres": ["n"], "code": code, "tests": ["assert fact(5) == 120"]}
        e = tracer(tf, bac)["executions"][0]
        assert e["comptes"] == {"0f": 1, "2a": 1, "3r": 1}               # les appels internes ne sont pas tracés
        assert e["pas"][1]["ecrit"]["r"]["v"] == "120"


def test_raisonnement_traces_proprietes_et_remontee():
    code, ops = proprietes([3, 1, 2], ([3, 1, 2],), 6, True)
    assert code[INDICE["un_pas_sortie"]] == "1" and "sum" in ops
    code, _ = proprietes([1, 2, 3], ([3, 1, 2],), [1, 2, 3], True)
    P = lire_proprietes(code)
    assert P["égale_sortie"] and P["croissant"] and P["même_contenu_entrée"] and P["un_pas_sortie"] is None
    code, _ = proprietes("ab", ("abc",), "abc", True)
    P = lire_proprietes(code)
    assert P["dans_sortie"] and P["sous_ensemble_entrée"] and not P["égale_sortie"] and P["élément_entrée"] is None
