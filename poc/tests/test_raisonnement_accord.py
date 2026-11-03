"""I6 : l'accord entre verts (`code_sachable/accord.py`).

Vérifie, sur des cas réels de MBPP : les entrées tirées ne lisent pas les assertions cachées ; la réduction des variantes d'écriture ;
le relecteur ; le choix sur MBPP 404 (le groupe de `min(a, b)` l'emporte sur « rendre a ») et MBPP 12 (le relecteur choisit
`key=sum`) ; et que `BacQuiContinue` fait continuer la recherche d'I2 après son premier vert."""

from code_sachable.accord import (BacQuiContinue, choisir_vert, entrees_sans_reference, forme_reduite, noms_de_l_enonce)
from code_sachable.bac import Bac
from code_sachable.recherche import _taches


def _tache(i: str) -> dict:
    return next(t for t in _taches("mbpp-full", "test", None) if t["id"] == i)


def test_raisonnement_accord_entrees_sans_assertions_cachees():
    t = _tache("mbpp/12")
    e = entrees_sans_reference(t)
    assert len(e) >= 50
    assert {n for _, n in e} <= {"test", "voisin", "proche", "large"}
    # sans assertion cachée dans la tâche, le tirage est le même : rien n'en vient
    e2 = entrees_sans_reference(dict(t, tests_caches=["assert sort_matrix([[9, 9, 9, 9, 9, 9, 9]]) == [[9, 9, 9, 9, 9, 9, 9]]"]))
    assert e == e2


def test_raisonnement_accord_formes_et_relecteur():
    assert forme_reduite("def f(M):\n    v1 = sorted(M, key=sum)\n    return v1\n") == "return sorted(M, key=sum)"
    assert forme_reduite("def f(M):\n    return sorted(M, key=sum)\n    return sorted(M, key=M)\n") == "return sorted(M, key=sum)"
    assert forme_reduite("def f(a, b):\n    v1 = b - b\n    return a\n") == "return a"
    assert forme_reduite("def f(x):\n    v1 = x.sort()\n    return x\n") == "x.sort()\nreturn x"
    t = _tache("mbpp/12")
    assert noms_de_l_enonce(t, "def sort_matrix(M):\n    return sorted(M, key=sum)\n") == 2
    assert noms_de_l_enonce(t, "def sort_matrix(M):\n    return sorted(M, key=sorted)\n") == 1


def test_raisonnement_accord_choix_mbpp_404_et_12():
    t = _tache("mbpp/404")
    verts = ["def minimum(a, b):\n    return a + 0\n", "def minimum(a, b):\n    return a // 1\n",
             "def minimum(a, b):\n    v1 = b - b\n    return a\n", "def minimum(a, b):\n    return min(a, b)\n",
             "def minimum(a, b):\n    return min(b, a)\n", "def minimum(a, b):\n    return min(b, a, b)\n",
             "def minimum(a, b):\n    return min(a, b, b)\n"]
    with Bac(delai=0.5) as bac:
        c = choisir_vert(t, verts, bac, regle="premier")
        assert c["indice"] == 0
        c = choisir_vert(t, verts, bac)                        # règle par défaut : formes distinctes du groupe
        assert c["programme"] == "def minimum(a, b):\n    return min(a, b)\n"
        assert c["groupes"] == 2 and c["formes"] == 4
        t12 = _tache("mbpp/12")
        v12 = ["def sort_matrix(M):\n    return sorted(M, key=sorted)\n", "def sort_matrix(M):\n    return sorted(M, key=sum)\n",
               "def sort_matrix(M):\n    v1 = sorted(M, key=sorted)\n    return v1\n"]
        assert choisir_vert(t12, v12, bac, regle="accord")["indice"] == 0           # le groupe le plus nombreux est le faux
        assert choisir_vert(t12, v12, bac, regle="relecteur_accord_formes")["indice"] == 1
        assert choisir_vert(t12, [], bac) is None


def test_raisonnement_accord_bac_qui_continue():
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.recherche_valeurs import solveur_valeurs
    t = _tache("mbpp/12")
    moteur = solveur_valeurs(tuteurs_enonce(), 40, 30.0)
    with Bac(delai=0.5) as bac:
        premier = moteur.resoudre(t, bac, t["tests"])
        b = BacQuiContinue(bac)
        moteur.resoudre(t, b, t["tests"])
    assert premier["resolu"]
    assert b.verts and b.verts[0]["programme"] == premier["programme"] and b.verts[0]["essayes"] == premier["essayes"]
    assert len(b.verts) >= 2 and all(v["logp"] < 0 for v in b.verts)
