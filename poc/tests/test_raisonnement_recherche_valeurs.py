"""Tests de I2 (PLAN-RAISONNEMENT §2.2) : la recherche dirigée par les valeurs (`code_sachable/recherche_valeurs.py`)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
PRETS = (DONNEES / "c2c3" / "gabarits.pkl").exists() and (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists()

TESTS_12 = ["assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])==[[1, 1, 1], [1, 2, 3], [2, 4, 5]]",
            "assert sort_matrix([[1, 2, 3], [-2, 4, -5], [1, -1, 1]])==[[-2, 4, -5], [1, -1, 1], [1, 2, 3]]",
            "assert sort_matrix([[5,8,9],[6,4,3],[2,1,4]])==[[2, 1, 4], [6, 4, 3], [5, 8, 9]]"]


def test_raisonnement_recherche_valeurs_but_proximite_sortes():
    """Le but lu dans les assertions (MBPP 12 : trois entrées, trois attendus, sorte « list ») ; une assertion qui n'écrit pas
    `f(x) == y` donne une entrée sans attendu ; la proximité vaut 1 pour l'égalité, plus pour une permutation que pour une autre liste,
    0 pour une autre sorte ; une comparaison rend un booléen (sorte « num »), incompatible avec une liste attendue."""
    from code_sachable.recherche_valeurs import classe_du_gabarit, compatibles, lire_but, proximite
    from code_sachable.solveur import analyser_gabarit
    but = lire_but({"entree": "sort_matrix", "tests": TESTS_12})
    assert but["entrees"][0] == "([[1, 2, 3], [2, 4, 5], [1, 1, 1]],)"
    assert ast.literal_eval(but["attendus"][2]) == [[2, 1, 4], [6, 4, 3], [5, 8, 9]]
    assert but["classe"] == "list"
    b2 = lire_but({"entree": "f", "tests": ["assert set(f([1, 2])) == {1, 2}", "assert f(3) == 9"]})
    assert b2["entrees"] == ["([1, 2],)", "(3,)"] and b2["attendus"] == [None, "9"] and b2["classe"] is None
    y = [[1, 1, 1], [1, 2, 3], [2, 4, 5]]
    assert proximite(y, y) == 1.0
    perm = proximite([[1, 2, 3], [2, 4, 5], [1, 1, 1]], y)
    autre = proximite([[7], [8], [9]], y)
    assert 1.0 > perm > autre > 0.0
    assert proximite(3, y) == 0.0
    assert proximite(38, 40) > proximite(5, 40) > 0.2
    assert classe_du_gabarit(analyser_gabarit("Compare[<](left=Name,comparators=Name)")) == "num"
    assert not compatibles("num", "list") and compatibles(None, "list") and not compatibles("jamais", "list")


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_raisonnement_recherche_valeurs_temoin_coupes_et_rangement():
    """(1) Sans exécution, sans coupe, λ = 0 : le solveur de l'énoncé est refait programme pour programme (MBPP 17, même vert au même
    rang). (2) Avec les valeurs : MBPP 17 (« périmètre d'un carré ») est trouvé, avec des débuts de programme exécutés et des branches
    coupées sur exception. (3) Au trou de la valeur rendue, le nom dont la valeur égale l'attendu passe premier : après
    `v1 = sorted(M, key=sum)`, `return ⟨nom⟩` offre d'abord `v1`."""
    from code_sachable.bac import Bac
    from code_sachable.enonce import solveur_enonce, tuteurs_enonce
    from code_sachable.recherche import _taches
    from code_sachable.recherche_valeurs import EtatV, MARQUE_RETOUR, solveur_valeurs
    T = tuteurs_enonce()
    t = next(x for x in _taches("mbpp-full", "test", None) if x["id"] == "mbpp/17")
    with Bac(delai=0.5) as bac:
        r0 = solveur_enonce(T, "tuteurs", 300, 60).resoudre(t, bac, t["tests"])
        nul = dict(lam=0.0, lam_o=0.0, coupe_exec=False, coupe_sorte=False, equivalence=False, code_mort=False, evaluer=False)
        r1 = solveur_valeurs(T, 300, 60, **nul).resoudre(t, bac, t["tests"])
        assert (r1["resolu"], r1["essayes"], r1.get("programme")) == (r0["resolu"], r0["essayes"], r0.get("programme"))
        S = solveur_valeurs(T, 300, 60)
        r2 = S.resoudre(t, bac, t["tests"])
        assert r2["resolu"] and r2["stats"]["exécutions partielles"] > 0 and r2["stats"]["coupés exception"] > 0
        # (3) le rangement des noms au trou de la valeur rendue
        t12 = next(x for x in _taches("mbpp-full", "test", None) if x["id"] == "mbpp/12")
        S.resoudre(dict(t12), bac, t12["tests"])               # fixe le but et l'état de la tâche
        e = S.avancer(S.depart(t12))
        e = S.appliquer(e, "affectation{cible:nom,valeur:appel}", 0.0, 1, 1)
        for v in ("Call(func=Name,args=Name,keywords=keyword(value=Name))", "sorted", "M", "key", "sum"):
            e = S.avancer(e)
            e = S.appliquer(e, v, 0.0, 1, 1)
        e = S.avancer(e)
        e = S.appliquer(e, "Name*", 0.0, 1, 1) if e.pile[0].sorte == "expr" else e
        e = S.avancer(e)
        e = S.appliquer(e, "v1", 0.0, 1, 1)
        e = S.avancer(e)
        assert isinstance(e, EtatV) and e.pile[0].sorte == "instr" and S.a_evaluer(e)
        assert S.rendre(e).endswith("v1 = (sorted(M, key=sum))\n")
        S.vus_valeurs = set()                                   # la recherche d'avant a déjà vu ce début (dédoublonnage)
        (e,) = S.evaluer([e], bac)
        assert e.env["v1"][1] == 1.0 and e.bonus == 1.0
        e = S.appliquer(e, "renvoi{valeur:nom}", 0.0, 1, 1)
        e = S.avancer(e)
        e = S.appliquer(e, "Name", 0.0, 1, 1)
        e = S.avancer(e)
        assert e.pile[0].sorte == "nom" and e.pile[0].ref2 == MARQUE_RETOUR
        assert S.options_valeurs(e)[0][0] == "v1"


def test_raisonnement_recherche_valeurs_programme_d_effet():
    """Une proposition du calque des effets (I1) devient un corps pour la tâche : entrées → paramètres, littéraux → valeurs, modules
    importés ; une entrée ou un littéral qui manque rend None."""
    from code_sachable.recherche_valeurs import programme_d_effet
    assert programme_d_effet("sorted(A, key=sum)", ["M"], []) == "    return sorted(M, key=sum)\n"
    assert programme_d_effet("math.fsum(A)", ["t"], []) == "    import math\n    return math.fsum(t)\n"
    assert programme_d_effet("A.replace(L0, B)", ["s", "c"], [" "]) == "    return s.replace(' ', c)\n"
    assert programme_d_effet("A.count(\"A\")", ["x"], []) == "    return x.count(\"A\")\n"
    assert programme_d_effet("max(A, B)", ["x"], []) is None
    # MBPP 557 : un paramètre nommé comme un module n'est pas masqué par un `import`
    assert programme_d_effet("A.swapcase()", ["string"], []) == "    return string.swapcase()\n"
    assert programme_d_effet("math.sqrt(A)", ["math"], []) is None
