"""Tests du lot 2 de PLAN-RAISONNEMENT : les composés de takalaya (`code_sachable/composes.py`), le concours des propositions
(`code_sachable/concours.py`), et les deux corrections (le juge strict sur un entier trop grand, le compteur des fonctions apprises)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data"
PRETS = (DONNEES / "connaissance" / "c2c3" / "gabarits.pkl").exists()
BASE = (DONNEES / "raisonnement" / "lot2" / "composes.rkyv").exists()


@pytest.fixture(scope="module")
def bac():
    from code_sachable.bac import Bac
    with Bac(delai=0.5) as b:
        yield b


def test_raisonnement_concours_gabarits():
    """Un gabarit composé = une expression close sur les paramètres, paramètres → A, B dans l'ordre de lecture, variables liées → x, y."""
    from code_sachable.composes import expression_pour_la_tache, gabarit_d_expression, mots_de_la_tache
    e = ast.parse("sum(n for n in nums if n % 2 == 0)", mode="eval").body
    assert gabarit_d_expression(e, ["nums"]) == ("sum((x for x in A if x % 2 == 0))", 1, ())
    e = ast.parse("[v for v in b if v in a]", mode="eval").body
    assert gabarit_d_expression(e, ["a", "b"]) == ("[x for x in A if x in B]", 2, ())
    # une expression qui lit un nom local (pas un paramètre ni un natif) n'est pas un gabarit ; une méthode qui modifie non plus
    assert gabarit_d_expression(ast.parse("total + a", mode="eval").body, ["a"]) is None
    assert gabarit_d_expression(ast.parse("a.sort()", mode="eval").body, ["a"]) is None
    assert gabarit_d_expression(ast.parse("math.sqrt(a)", mode="eval").body, ["a"]) == ("math.sqrt(A)", 1, ("math",))
    # l'instance pour une tâche : A → 2ᵉ paramètre, B → 1ᵉʳ ; une variable liée qui porte le nom d'un paramètre est renommée
    assert expression_pour_la_tache("[x for x in A if x in B]", (1, 0), ["a1", "a2"]) == "[x for x in a2 if x in a1]"
    assert "for x in" not in expression_pour_la_tache("[x for x in A if x > 0]", (0,), ["x"])
    assert {"intersection", "lambda"} <= mots_de_la_tache({"entree": "intersection_array", "enonce":
                                                           "Write a function to find the intersection of two arrays using lambda function."})


def test_raisonnement_concours_departage():
    """La règle de départage sur des traits écrits à la main (cas MBPP 249 et MBPP 404)."""
    from code_sachable.concours import departager_traits

    def v(classe, sources, cout=1, violations=0, magique=False, exceptions=0.0, frequence=(0, 0), ordre=1, type_ok=True, noeuds=10):
        return {"classe": classe, "sources": sources, "cout": cout, "violations": violations, "magique": magique,
                "exceptions": exceptions, "frequence": frequence, "ordre": ordre, "type_ok": type_ok, "noeuds": noeuds}
    # MBPP 249 : deux classes ; la seconde est rendue aussi par la recherche (deux sources distinctes) : elle l'emporte
    tr = [v("A", ["compositions"], cout=2), v("B", ["compositions"], cout=2), v("B", ["recherche"], cout=2, noeuds=14)]
    assert departager_traits(tr, "concours") == 1
    assert departager_traits(tr, "premier") == 0
    # la batterie d'abord : MBPP 404, `return a` (premier, une violation) contre `return min(a, b)`
    tr = [v("a", ["compositions"], cout=0, violations=12), v("m", ["compositions"], cout=1)]
    assert departager_traits(tr, "concours") == 1
    # le littéral recopié des tests est écarté ; à égalité de sources, la plus petite composition
    tr = [v("x", ["effets"], magique=True), v("y", ["compositions"], cout=3), v("z", ["composes"], cout=2)]
    assert departager_traits(tr, "concours") == 2
    # les exceptions : écartées seulement au-delà de 5 % d'écart
    tr = [v("x", ["compositions"], exceptions=0.30), v("y", ["effets"], cout=4, exceptions=0.01)]
    assert departager_traits(tr, "concours") == 1
    tr = [v("x", ["compositions"], exceptions=0.02), v("y", ["effets"], cout=4, exceptions=0.0)]
    assert departager_traits(tr, "concours") == 0
    # la fréquence du corpus pour l'énoncé départage deux classes de même coût et de mêmes sources
    tr = [v("x", ["compositions"], frequence=(0, 0)), v("y", ["compositions"], frequence=(1, 3))]
    assert departager_traits(tr, "concours") == 1
    # la règle retenue (« relecteur_cout_masse ») : le relecteur d'abord (MBPP train 736, `bisect_left` pour « left insertion point »),
    # puis la plus petite composition, puis la masse de la classe (deux écritures courtes d'un même comportement)
    from code_sachable.concours import REGLE, relecteur
    assert REGLE == "relecteur_cout_constantes_masse"
    t = {"entree": "left_insertion", "parametres": ["a", "x"], "enonce": "Write a function to locate the left insertion point for a "
         "specified value in sorted order."}
    assert relecteur(t, "def left_insertion(a, x):\n    return bisect.bisect_left(a, x)\n") == 1
    assert relecteur(t, "def left_insertion(a, x):\n    return bisect.bisect_right(a, x)\n") == 0
    tr = [dict(v("d", ["effets"]), relecteur=0), dict(v("g", ["effets"]), relecteur=1)]
    assert departager_traits(tr) == 1
    tr = [v("a", ["compositions"], cout=3), v("b", ["compositions"], cout=2), v("c", ["compositions"], cout=2), v("c", ["composes"], cout=3)]
    assert departager_traits(tr) == 2


def test_raisonnement_concours_juge_entier_trop_grand():
    """MBPP 55 : un entier de milliers de chiffres comparé au flottant de la référence ne lève plus `OverflowError` dans le juge strict."""
    from code_sachable.juge_strict import egal
    assert egal(10 ** 400, 1e300) is False
    assert egal(2 ** 1100, complex(1, 0)) is False
    assert egal(16, 16.0) is True


@pytest.mark.skipif(not BASE, reason="base des composés non construite (python -m code_sachable.composes construire)")
def test_raisonnement_concours_composes_et_concours(bac):
    """Les composés proposés à une tâche, puis le concours : « minimum de deux nombres » (cas MBPP 404, tâche écrite ici) — le gagnant
    rend le minimum (`min(a, b)` ou une écriture équivalente) ; « somme des éléments d'un n-uplet » (MBPP 514) — `sum(test_tup)`."""
    from code_sachable.composes import candidats_composes
    from code_sachable.concours import concourir
    t = {"id": "essai/somme", "entree": "sum_elements", "parametres": ["test_tup"], "enonce":
         "Write a function to find the summation of tuple elements in the given tuple list.",
         "tests": ["assert sum_elements((7, 8, 9, 1, 10, 7)) == 42", "assert sum_elements((1, 2, 3, 4, 5, 6)) == 21",
                   "assert sum_elements((11, 12, 13, 45, 14)) == 95"], "tests_caches": [], "setup": "", "litteraux": []}
    cs = candidats_composes(t, bac, k=5)
    assert cs and cs[0]["expression"] == "sum(test_tup)"
    c = concourir(t, bac, k_compositions=5, k_effets=0, k_composes=5, entrees=60)
    assert c["programme"] is not None and "return sum(test_tup)" in c["programme"]
    assert c["essayes"] == len(c["proposes"]) >= 1
    t2 = {"id": "essai/minimum", "entree": "minimum", "parametres": ["a", "b"], "enonce": "Write a python function to find the minimum "
          "of two numbers.", "tests": ["assert minimum(1, 2) == 1", "assert minimum(-5, -4) == -5", "assert minimum(0, 0) == 0"],
          "tests_caches": [], "setup": "", "litteraux": []}
    c = concourir(t2, bac, k_compositions=5, k_effets=0, k_composes=5, entrees=60)
    assert c["programme"] is not None
    from code_sachable.juge_strict import _executer
    res = _executer(bac, c["programme"], ["minimum(8, 2)", "minimum(-1, 7)"], 0.5)
    assert [x for _, x in res] == ["2", "-1"]


@pytest.mark.skipif(not (PRETS and BASE), reason="comptes et tâches non préparés")
def test_raisonnement_concours_dans_le_systeme(bac):
    """Le solveur du concours posé par `systeme.construire({"concours": True, …})` : MBPP 514, le gagnant du concours est le premier
    programme rendu, `essayes` = nombre de proposés ; le compteur `emploie appris` ne casse pas sans fonction apprise."""
    from code_sachable.systeme import construire, nom_de_composition, taches
    assert nom_de_composition({"concours": True, "compositions": 5, "effets": 5, "composes": 5}) == \
        "effets5+concours+compositions5+composes5"
    assert nom_de_composition({"compositions": 5, "effets": 5, "ordre_effets": "compositions"}) == \
        "effets5+compositions5+ordre-compositions"
    t = next(x for x in taches("mbpp-full", "validation") if x["id"] == "mbpp/514")
    m = construire({"concours": True, "compositions": 5, "effets": 2, "composes": 5}, 200, 60.0)
    r = m.resoudre(t, bac, t["tests"])
    assert r["resolu"] and r.get("par") == "concours" and "sum(test_tup)" in r["programme"]
    assert r["essayes"] == r["concours"]["proposes"]


@pytest.mark.skipif(not (PRETS and BASE), reason="comptes et tâches non préparés")
def test_raisonnement_concours_report(bac, monkeypatch):
    """Le report : un gagnant du concours qui contredit la batterie passe après la recherche (budget restant) ; la recherche trouve
    `sum(test_tup)` (MBPP 514) et le rend ; avec un budget épuisé par les proposés, le gagnant en réserve est rendu."""
    import code_sachable.concours as co
    from code_sachable.systeme import construire, taches
    t = next(x for x in taches("mbpp-full", "validation") if x["id"] == "mbpp/514")
    prog = f"def {t['entree']}(test_tup):\n    return max(test_tup) * 2\n"
    faux = {"proposes": [{"corps": "    return max(test_tup) * 2\n", "programme": prog, "source": "compositions",
                          "sources": ["compositions"], "rang": 1, "cout": 2}],
            "verts": [0], "classes": 1, "gagnant": 0, "programme": prog, "essayes": 1, "secondes": 0.0,
            "details": [{"rang_global": 0, "violations": 3}], "stats": {}}
    monkeypatch.setattr(co, "concourir", lambda *a, **k: faux)
    m = construire({"concours": True, "compositions": 5}, 200, 60.0)
    r = m.resoudre(t, bac, t["tests"])
    assert r["resolu"] and "sum(test_tup)" in r["programme"] and r["par"].startswith("recherche")
    m = construire({"concours": True, "compositions": 5}, 1, 60.0)
    r = m.resoudre(t, bac, t["tests"])
    assert r["resolu"] and r["par"] == "concours (réserve)" and "max(test_tup) * 2" in r["programme"]
