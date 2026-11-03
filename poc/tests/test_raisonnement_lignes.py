"""Tests d'I5 (PLAN-RAISONNEMENT) : les compositions d'effets (`code_sachable/compositions.py`) et les gabarits de ligne
(`code_sachable/lignes.py`, s'il existe)."""

import ast

import pytest

from code_sachable.bac import Bac
from code_sachable.compositions import (composer, expression_de_reference, forme_canonique, nombre_d_operations,
                                        programme_de_composition, propositions_de_retour)


@pytest.fixture(scope="module")
def bac():
    with Bac(delai=0.5) as b:
        yield b


def test_compositions_trouvees(bac):
    # MBPP 112 : périmètre d'un cylindre = 2 * (diamètre + hauteur)
    r = composer([((2, 4), 12), ((1, 2), 6), ((3, 1), 8)], k=5, bac=bac)
    assert forme_canonique(r[0].texte) == forme_canonique("(A + B) * 2")
    r = composer([(([3, 1, 3, 2],), [1, 2, 3]), (([5, 5, 4],), [4, 5]), (([9, 1, 1, 0, 9],), [0, 1, 9])], k=5, bac=bac)
    assert r[0].texte == "sorted(set(A))" and r[0].cout == 2
    r = composer([(([1, 2, 3],), 14), (([2, 2],), 8), (([0, 5, 1],), 26)], k=5, bac=bac)
    assert "sum([x * x for x in A])" in [c.texte for c in r]
    r = composer([(([1, 2, 3, 4, 5, 6],), [2, 4, 6]), (([7, 8, 10, 13],), [8, 10]), (([2, 1],), [2])], k=5, bac=bac)
    assert r[0].texte == "[x for x in A if x % 2 == 0]"
    # aucune proposition n'est un paramètre rendu tel quel ni une constante
    assert all(c.texte not in ("A", "B") and c.inemployees < 2 for c in r)


def test_forme_et_programme():
    assert forme_canonique("2 * (B + A)") == forme_canonique("(A + B) * 2")
    assert forme_canonique("A + [1]") != forme_canonique("[1] + A")       # concaténation : pas commutative
    corps = programme_de_composition(type("C", (), {"texte": "[x for x in A if x > B]"})(), ["x", "n"])
    assert "x > n" not in corps and "for el in x if el > n" in corps
    assert nombre_d_operations(ast.parse("sorted(set(A))", mode="eval")) == 2
    assert nombre_d_operations(ast.parse("sum(x * x for x in A)", mode="eval")) == 3


def test_propositions_d_une_tache(bac):
    t = {"id": "mbpp/112", "entree": "perimeter", "parametres": "['diameter', 'height']", "enonce": "find the perimeter of a cylinder",
         "tests": "['assert perimeter(2,4) == 12', 'assert perimeter(1,2) == 6', 'assert perimeter(3,1) == 8']",
         "code": "def perimeter(diameter,height) : \n  return 2*(diameter+height)  "}
    t["tests"] = ast.literal_eval(t["tests"])
    assert ast.unparse(expression_de_reference(t)) == "2 * (diameter + height)"
    corps = propositions_de_retour(t, bac, k=3)
    assert corps and "diameter + height" in corps[0].replace("height + diameter", "diameter + height")


def test_lignes_derivation_et_gabarit():
    from code_sachable.lignes import TROU, entree_de_gabarit, instructions_d_une_derivation
    # `v1 = []` / `for v2 in range(1, n + 1): v1.append(v2)` / `return v1` (dérivation de C4, MBPP train `get_ludic`, abrégée)
    pas = [("instr", "fonction.corps", "affectation{cible:nom,valeur:liste}"), ("expr", "Assign.value", "List"),
           ("expr", "Assign.targets", "Name*"), ("cible", "Assign.targets", "v1"),
           ("instr", "fonction.corps", "boucle_pour{cible:nom,source:appel}"),
           ("expr", "For.iter", "Call(func=Name,args=Constant:int,args=BinOp[+](left=Name,right=Constant:int))"),
           ("nom", "Call.func", "range"), ("lit", "int", "1"), ("nom", "BinOp.left", "n"), ("lit", "int", "1"),
           ("expr", "For.target", "Name*"), ("cible", "For.target", "v2"),
           ("instr", "boucle_pour.corps", "instruction_expression{valeur:appel}"),
           ("expr", "Expr.value", "Call(func=Attribute(value=Name),args=Name)"), ("nom", "Attribute.value", "v1"), ("attr", "", "append"),
           ("nom", "Call.args", "v2"), ("instr", "boucle_pour.corps", "⟨fin⟩"),
           ("instr", "fonction.corps", "renvoi{valeur:nom}"), ("expr", "Return.value", "Name"), ("nom", "Return.value", "v1"),
           ("instr", "fonction.corps", "⟨fin⟩")]
    ins = instructions_d_une_derivation(pas)
    assert [(i, j, d) for i, j, d, _ in ins] == [(0, 4, 0), (4, 18, 1), (12, 17, 0), (18, 21, 0)]
    gab = [entree_de_gabarit(s, v) for s, _, v in pas[4:18]]
    assert sum(1 for _, v in gab if v == TROU) == 4 and ("nom", "range") in gab and ("attr", "append") in gab


def test_lignes_dans_le_solveur(bac):
    """Au trou d'instruction, les gabarits de ligne sont offerts à côté des formes ; en choisir un fixe les choix de structure suivants."""
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.lignes import TROU, gabarits_de_ligne, solveur_i5
    from code_sachable.recherche import _taches
    G = gabarits_de_ligne()
    g = next(x for x in G.pour("fonction.corps") if x["forme"] == "affectation{cible:nom,valeur:liste}"
             and [v for _, v in x["entrees"]] == ["affectation{cible:nom,valeur:liste}", "List", "Name*", TROU])
    T = tuteurs_enonce()
    t = next(x for x in _taches("mbpp-full", "test", None) if x["id"] == "mbpp/17")
    r = solveur_i5(T, 200, 30, lignes=True, compositions=3).resoudre(t, bac, t["tests"])
    assert r["resolu"] and r["essayes"] == 1 and r["stats"]["vert par les effets"] == 1       # `return 4 * a`, une composition
    S = solveur_i5(T, 200, 30, lignes=True, compositions=0)
    r = S.resoudre(t, bac, t["tests"])
    assert r["resolu"] and r["stats"].get("lignes posées", 0) > 0
    e = S.avancer(S.depart(t))
    opts = S.options_valeurs(e)
    assert any(o[0].startswith("ligne:") for o in opts) and any(not o[0].startswith("ligne:") for o in opts)
    # coopération : la forme posée nœud par nœud garde les gabarits qui commencent par elle ; au trou suivant, ils sont offerts
    # (`ligne:<id>@1`) et relèvent l'option de nœud qu'ils fixent (`List`)
    e1 = S.appliquer(e, "affectation{cible:nom,valeur:liste}", 0.0, 1, 1)
    assert any(nv[3] == 1 and g["id"] in nv[2] for nv in e1.niveaux)
    o1 = S.options_valeurs(S.avancer(e1))
    assert any(o[0] == f"ligne:{g['id']}@1" for o in o1) and o1[0][0] in ("List", f"ligne:{g['id']}@1")
    e = S.appliquer(e, f"ligne:{g['id']}@0", 0.0, 1, 1)
    for attendu in ("List", "Name*"):
        e = S.avancer(e)
        assert S.options_valeurs(e) == [(attendu, 0.0, 1)]
        e = S.appliquer(e, attendu, 0.0, 1, 1)
    e = S.avancer(e)
    assert e.pile[0].sorte == "cible" and e.force == (("cible", TROU),)
    e = S.appliquer(e, S.options_valeurs(e)[0][0], 0.0, 1, 1)
    assert not e.force and ast.unparse(ast.parse(S.rendre(S.avancer(e)))).endswith("v1 = []")
