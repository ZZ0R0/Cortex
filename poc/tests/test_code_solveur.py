"""Tests de C3 (PLAN-CODE-CONTRAINTES) : les gabarits relus en arbres à trous, le rendu, le solveur sur une tâche simple."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from code_sachable.solveur import Constructeur, analyser_forme, analyser_gabarit

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"


def test_gabarit_relu_en_arbre_a_trous_dans_l_ordre_d_evaluation():
    """`[⟨nom⟩.⟨attr⟩() for ⟨cible⟩ in ⟨nom⟩ if ⟨nom⟩]` : la source avant la cible, la cible liée avant le filtre et l'élément, la
    portée restaurée après ; l'objet avant son attribut."""
    g = "ListComp(elt=Call(func=Attribute(value=Name)),generators=comprehension(target=Name*,iter=Name,ifs=Name))"
    c = Constructeur(0, 0, 0)
    noeud = c.construire(analyser_gabarit(g), "Return.value")
    texte = ast.unparse(noeud)
    assert texte == "[__h5__.__h6__() for __h3__ in __h2__ if __h4__]"
    assert [t.sorte for t in c.trous] == ["sauver", "nom", "cible", "lier", "nom", "nom", "attr", "restaurer"]
    cible = next(t for t in c.trous if t.sorte == "cible")
    assert cible.seulement_neuf
    g = "BinOp[*](left=Name,right=Constant:int)"
    c = Constructeur(10, 0, 0)
    assert ast.unparse(c.construire(analyser_gabarit(g), "Return.value")) == "__h11__ * __h12__"
    assert [(t.sorte, t.site) for t in c.trous] == [("nom", "BinOp.left"), ("lit", "int")]
    assert analyser_forme("affectation{cible:nom,valeur:appel}") == ("affectation", [("cible", "nom", False), ("valeur", "appel", False)])
    assert analyser_gabarit("Compare[is not](left=Name,comparators=Constant:NoneType)")[2] == "is not"


@pytest.mark.skipif(not (DONNEES / "c2c3" / "gabarits.pkl").exists() or not (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists(),
                    reason="comptes et calques non préparés")
def test_solveur_trouve_le_perimetre_du_carre_avec_l_ordre_des_tuteurs():
    """MBPP 17 réécrit : `def square_perimeter(a)` avec trois tests ; le solveur (ordre des tuteurs) trouve `return 4 * a` ou
    `return a * 4` (ou `v1 = a * 4` puis `return v1`) en moins de 10 000 programmes ; chaque choix du chemin est dans sa liste."""
    from code_sachable.bac import Bac
    from code_sachable.listes import Tuteurs
    from code_sachable.solveur import Solveur
    tache = {"id": "essai/17", "jeu": "essai", "cote": "test", "entree": "square_perimeter", "parametres": ["a"],
             "enonce": "Write a function to find the perimeter of a square.", "litteraux": ["10", "40", "5", "20", "4", "16"],
             "types_parametres": [["int"]], "types_elements": [[]], "setup": "",
             "tests": ["assert square_perimeter(10)==40", "assert square_perimeter(5)==20", "assert square_perimeter(4)==16"]}
    from code_sachable.listes import ComptesDomaine
    from code_sachable.taches import lire
    T = Tuteurs()
    T.avec_mots = True
    T.domaine = ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train"])   # la variante principale
    S = Solveur(T, "tuteurs", budget=10000, temps_max=60)
    with Bac() as bac:
        r = S.resoudre(tache, bac, tache["tests"])
    assert r["resolu"], r
    assert "a * 4" in r["programme"] or "4 * a" in r["programme"]
    assert r["choix"][0][0] == "instr" and r["choix"][0][2] <= 10        # (sorte, valeur, rang, taille de la liste)


def test_juge_par_difference_attrape_un_programme_degenere():
    """MBPP 20 : `return x // 383` passe les trois tests visibles de `is_woodall` (1 == True, 0 == False) mais diffère de la référence
    sur une entrée voisine (`is_woodall(384)`) ; `x * 2` contre la référence `2 * x` est juste par différence."""
    from code_sachable.bac import Bac
    from code_sachable.juge import entrees_voisines, juger
    tests = ["assert is_woodall(383) == True", "assert is_woodall(254) == False", "assert is_woodall(200) == False"]
    assert entrees_voisines(tests[:1], "is_woodall")[:3] == ["is_woodall(382)", "is_woodall(384)", "is_woodall(766)"]
    ref = ("def is_woodall(x):\n    if x % 2 == 0:\n        return False\n    if x == 1:\n        return True\n    x = x + 1\n    p = 0\n"
           "    while x % 2 == 0:\n        x = x / 2\n        p = p + 1\n        if p == x:\n            return True\n    return False\n")
    tache = {"entree": "is_woodall", "tests": tests, "tests_caches": [], "setup": "", "code": ref}
    with Bac() as bac:
        assert juger(tache, "def is_woodall(x):\n    return x // 383\n", bac)["verdict"] == "dégénéré"
        double = {"entree": "f", "tests": ["assert f(3) == 6", "assert f(5) == 10"], "tests_caches": [], "setup": "",
                  "code": "def f(x):\n    return 2 * x\n"}
        assert juger(double, "def f(x):\n    return x * 2\n", bac)["verdict"] == "juste par différence"
