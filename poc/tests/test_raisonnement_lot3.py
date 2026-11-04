"""Tests du lot 3 de PLAN-RAISONNEMENT : les exemples de l'énoncé lus à part (`code_sachable/exemples.py`), la batterie riche, les entrées
cohérentes et le refus (`code_sachable/batterie_riche.py`), le départage appris (`code_sachable/departage.py`), et les options de
`systeme.py` (`--departage`, `--exemples-a-part`, `--refus`, `--base-composes`, `--base-compositions`)."""

from __future__ import annotations

import pytest

TACHE_HE45 = {"id": "essai/he45", "entree": "triangle_area", "parametres": ["a", "h"],
              "enonce": "Given length of a side and high return area for a triangle.\n>>> triangle_area(5, 3)\n7.5",
              "tests": ["assert triangle_area(5, 3) == 7.5"], "tests_caches": [], "setup": ""}


def test_raisonnement_lot3_exemples():
    """L'énoncé sans ses exemples ; les exemples en assertions ; la vue du concours ; la forme à un exemple (imitation de HumanEval)."""
    from code_sachable.exemples import (assertions_des_exemples, enonce_sans_exemples, litteraux_des_exemples, tache_a_un_exemple,
                                        vue_du_concours)
    assert enonce_sans_exemples(TACHE_HE45["enonce"], "triangle_area") == "Given length of a side and high return area for a triangle."
    assert assertions_des_exemples(TACHE_HE45) == ["assert triangle_area(5, 3) == 7.5"]
    e = "Return the sum.\nExamples:\nadd(2, 3) ➞ 5\nadd(1, 1) == 2"
    assert enonce_sans_exemples(e, "add") == "Return the sum."
    assert assertions_des_exemples({"enonce": e, "entree": "add"}) == ["assert add(2, 3) == 5", "assert add(1, 1) == 2"]
    # un énoncé de MBPP est rendu tel quel ; ses tests aussi
    m = {"id": "mbpp/17", "entree": "square_perimeter", "parametres": ["a"], "enonce": "Write a function to find the perimeter of a square.",
         "tests": ["assert square_perimeter(10)==40", "assert square_perimeter(5)==20", "assert square_perimeter(4)==16"]}
    v = vue_du_concours(m)
    assert v["enonce"] == m["enonce"] and v["tests"] == m["tests"]
    # la vue d'une tâche de HumanEval : l'exemple n'est plus dans l'énoncé, il est dans les assertions (une seule fois)
    v = vue_du_concours(TACHE_HE45)
    assert "7.5" not in v["enonce"] and v["tests"] == TACHE_HE45["tests"] and "7.5" in v["litteraux_exemples"]
    assert litteraux_des_exemples(TACHE_HE45) >= {"5", "3", "7.5"}
    u = tache_a_un_exemple(m)
    assert u["tests"] == ["assert square_perimeter(10) == 40"]
    assert u["enonce"].endswith(">>> square_perimeter(10)\n40") and len(u["tests_caches"]) == 2


def test_raisonnement_lot3_batterie_riche():
    """Les propriétés riches confirmées par les tests ; les entrées cohérentes ; l'invariance par permutation."""
    from code_sachable import batterie_riche as br
    t = {"id": "essai/moyenne", "entree": "average", "parametres": ["nums"], "enonce": "Write a function to find the average of a list.",
         "tests": ["assert average([1, 2, 3]) == 2", "assert average([4, 6]) == 5", "assert average([10]) == 10"]}
    assert "entre min et max" in [n for n, _, _ in br.batterie_riche(t)]
    # une propriété annoncée que les tests contredisent n'est pas gardée (« even » : la moyenne n'est pas une liste)
    t2 = dict(t, enonce="Write a function to remove even numbers from a list.",
              tests=["assert f([1, 2, 3]) == [1, 3]", "assert f([5, 4]) == [5]", "assert f([7]) == [7]"], entree="f")
    noms = [n for n, _, _ in br.batterie_riche(t2)]
    assert "pairs" not in noms and "pas plus long" in noms
    # un seul exemple suffit à confirmer
    t3 = dict(t, tests=["assert average([1, 2, 3]) == 2"])
    assert "entre min et max" in [n for n, _, _ in br.batterie_riche(t3)]
    # entrées cohérentes : les tests écrivent des listes non vides d'entiers positifs
    m = br.masque_coherent(t, ["average([1, 5])", "average([])", "average(['a'])", "average([-3, 2])", "average(7)"])
    assert m == [True, False, False, False, False]
    # violations sur les entrées cohérentes seulement
    comp = {"appels": ["average([1, 5])", "average([])"], "cles": [["9", "!"]], "valeurs": [["9", None]]}
    assert br.violations_riches(t, comp, masque=[True, False]) == [1]
    assert br.exceptions_coherentes(comp, [True, False]) == [0.0]
    # l'invariance : « sum of elements » annonce un agrégat, « first element » non
    s = {"entree": "f", "enonce": "Write a function to find the sum of elements."}
    appels, origine = br.entrees_permutees(s, [("f([1, 2, 3])", "test"), ("f(4)", "test")])
    assert appels == ["f([3, 2, 1])"] and origine == [0]
    assert br.entrees_permutees({"entree": "f", "enonce": "find the first element"}, [("f([1, 2])", "test")]) == ([], [])
    assert br.violations_d_invariance(["6", "4"], ["7"], [0]) == 1


def _v(classe, sources=("compositions",), cout=1, violations=0, magique=False, exceptions=0.0, relecteur=0, constantes=0, juste=None,
       vriches=0, exc_coh=0.0, noeuds=10, **autres):
    x = {"classe": classe, "sources": list(sources), "cout": cout, "violations": violations, "magique": magique, "exceptions": exceptions,
         "frequence": (0, 0, 0), "ordre": 1, "type_ok": True, "noeuds": noeuds, "relecteur": relecteur, "constantes": constantes,
         "rang_global": 0, "vriches": vriches, "exc_coh": exc_coh, "invariance": 0, "accord": 0.5, "litt_exemple": 0, "n_tests": 3}
    if juste is not None:
        x["juste_strict"] = juste
    x.update(autres)
    return x


def test_raisonnement_lot3_refus_dans_le_departage():
    """Le refus retire les verts refusés ; sans autre vert, pas de réponse ; sans `refus`, les règles du lot 2 sont inchangées."""
    from code_sachable.concours import REGLE, departager_traits
    tr = [_v("a", vriches=3), _v("b", cout=2)]
    assert departager_traits(tr, REGLE) == 0                 # la règle du lot 2 ne lit pas les traits du lot 3
    assert departager_traits(tr, REGLE, refus=True) == 1
    assert departager_traits([_v("a", vriches=1)], REGLE, refus=True) is None
    assert departager_traits([_v("a", exc_coh=0.9)], REGLE, refus=True) == 0        # le refus par les exceptions est coupé
    assert departager_traits([_v("a", litt_exemple=1, n_tests=1)], REGLE, refus=True) is None
    assert departager_traits([_v("a", litt_exemple=1, n_tests=3)], REGLE, refus=True) == 0
    assert departager_traits([_v("a", exc_coh=0.2)], REGLE, refus=True) == 0


def test_raisonnement_lot3_score_appris():
    """Le logit conditionnel apprend, sur des tâches synthétiques, que le coût relatif départage (MBPP 502 : `n % m` contre
    `math.remainder(n, m)` de relecteur plus haut) ; `choisir` rend la classe de plus haut score, le plus simple de la classe."""
    from code_sachable import departage
    taches = []
    for i in range(40):
        # deux classes : le juste a le plus petit coût ; le faux a le relecteur (une fois sur deux)
        tr = [_v("j", cout=1, relecteur=0, juste=True), _v("f", cout=2, relecteur=i % 2, juste=False)]
        if i % 3 == 0:
            tr = tr[::-1]
        taches.append(departage.exemple_d_entrainement(tr))
    m = departage.ajuster(taches, iterations=300)
    assert len(m["poids_choix"]) == len(departage.NOMS)
    cl, X = departage.caracteristiques([_v("f", cout=2, relecteur=1), _v("j", cout=1, noeuds=12), _v("j", cout=1, noeuds=9)])
    s, p = departage.scores(m, X)
    assert s[1] > s[0]
    departage._MODELES["essai"] = m
    k, proba = departage.choisir([_v("f", cout=2, relecteur=1), _v("j", cout=1, noeuds=12), _v("j", cout=1, noeuds=9)], "appris:essai")
    assert k == 2 and 0.0 <= proba <= 1.0
    departage._MODELES.pop("essai")


def test_raisonnement_lot3_litteral_d_exemple():
    """Un littéral d'exemple absent de l'énoncé sans exemples est compté (HumanEval 45 : `max(7.5, a - h)`)."""
    from code_sachable.departage import litteral_d_exemple
    from code_sachable.exemples import vue_du_concours
    v = vue_du_concours(TACHE_HE45)
    assert litteral_d_exemple(v, "def triangle_area(a, h):\n    return max(7.5, a - h)\n") == 1
    assert litteral_d_exemple(v, "def triangle_area(a, h):\n    return a / 2 * h\n") == 0
    # lu sur l'énoncé COMPLET (le lot 2), 7.5 est « dans l'énoncé » et ne compte pas
    assert litteral_d_exemple(dict(TACHE_HE45, litteraux_exemples=["7.5"]), "def triangle_area(a, h):\n    return max(7.5, a - h)\n") == 0


def test_raisonnement_lot3_options_du_systeme():
    """Les options du lot 3 dans `systeme.py` : nom de la composition, bases posées (« aucune » = table vide)."""
    import code_sachable.compositions as cm
    from code_sachable import systeme
    o = {"concours": True, "compositions": 20, "effets": 5, "composes": 10, "departage": "appris", "refus": True, "exemples_a_part": True,
         "base_composes": "data/raisonnement/lot2/composes-sans-mbpp.rkyv", "base_compositions": "aucune"}
    nom = systeme.nom_de_composition(o)
    assert "departage-appris" in nom and "refus" in nom and "exemples-a-part" in nom and "compositions-aucune" in nom
    avant = list(cm._CONNUES)
    try:
        systeme.poser_les_bases({"base_compositions": "aucune"})
        assert cm.compositions_connues() == {}
    finally:
        cm._CONNUES[:] = avant
    with pytest.raises(systeme.PieceAbsente):
        systeme.poser_les_bases({"base_composes": "data/raisonnement/lot3/n-existe-pas.rkyv"})
