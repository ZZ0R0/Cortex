"""Tests de C4c (PLAN-CODE-CONTRAINTES) : un test par pas — le juge strict (pas 1), le critique contre les verts dégénérés (pas 2), le
gabarit (pas 3)."""

from __future__ import annotations

from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
TACHES = DONNEES / "c2c3" / "taches-mbpp-full.jsonl"

# les quatre programmes faux que le juge par différence déclarait justes (relevés à la main en C4 et C4 suite)
FAUX_LUS = {
    "mbpp/12": "def sort_matrix(M):\n    return sorted(M, key=sorted)\n",
    "mbpp/45": "def get_gcd(l):\n    v1 = min(l)\n    return v1\n",
    "mbpp/95": "def Find_Min_Length(lst):\n    v1 = min(lst)\n    return len(v1)\n",
    "mbpp/252": "def convert(numbers):\n    v1 = numbers * numbers.imag\n    return (numbers, v1)\n",
}


@pytest.mark.skipif(not TACHES.exists(), reason="tâches de MBPP non préparées")
def test_marcheur_code_c4c_juge_strict_rejette_les_quatre_faux_et_accepte_les_references():
    """Pas 1. Le juge par différence déclare les quatre programmes justes ; le juge strict les déclare faux (au moins une entrée tirée
    où ils diffèrent de la référence) ; chaque référence se juge juste elle-même ; le tirage est le même d'un appel à l'autre (graine
    = la tâche) et donne au moins 200 entrées ; l'égalité tolère les flottants et suit `==` pour le reste."""
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import egal, entrees_generees, juger_strict, table_oracle
    from code_sachable.recherche import tache_du_protocole
    from code_sachable.taches import lire
    assert egal((1.0, 0.1 + 0.2), (1, 0.3)) and egal({1, 2}, {2, 1}) and egal(True, 1)
    assert not egal([1, 2], (1, 2)) and not egal(0.3, 0.31) and not egal([[1, 1], [0, 5]], [[0, 5], [1, 1]])
    taches = {t["id"]: tache_du_protocole(t) for t in lire("mbpp-full") if t["id"] in FAUX_LUS}
    with Bac() as bac:
        for i, prog in FAUX_LUS.items():
            t = taches[i]
            entrees = entrees_generees(t)
            assert entrees == entrees_generees(t) and len(entrees) >= 200
            assert juger_reponse(t, prog, bac)["juste"]                     # l'ancien juge le laisse passer
            table = table_oracle(t, bac)
            assert not table["non_deterministe"] and len(table["appels"]) >= 200
            j = juger_strict(t, prog, bac, table)
            assert j["verdict"] == "faux" and j["différences"] > 0, (i, j)
            assert juger_strict(t, t["code"], bac, table)["verdict"] == "juste"


def test_marcheur_code_c4c_critique_lit_les_traits_des_degeneres():
    """Pas 2. Les traits lus sans la référence : `return x // 383` (MBPP 20) a un littéral magique (383 vient d'un test, pas de
    l'énoncé) et rend des entiers là où les tests attendent des booléens ; le critique (régression logistique) appris sur des verts
    étiquetés range un vert juste devant un vert dégénéré de même tâche."""
    import numpy as np
    from code_sachable.critique import Critique, sortes_attendues, traits_statiques
    t = {"id": "essai/20", "entree": "is_woodall", "parametres": ["x"],
         "enonce": "Write a function to check if the given number is woodball or not.",
         "tests": ["assert is_woodall(383) == True", "assert is_woodall(254) == False", "assert is_woodall(200) == False"]}
    assert sortes_attendues(t) == {"bool": 3}
    deg = traits_statiques(t, "def is_woodall(x):\n    return x // 383\n")
    assert deg["magiques"] == 1 and deg["magiques_grands"] == 1 and deg["params"] == 1.0
    assert traits_statiques(t, "def is_woodall(x):\n    return x % 2 == 1\n")["magiques"] == 0
    rng = np.random.default_rng(0)
    X = np.r_[rng.normal(0, 1, (200, 3)) + [1, 0, 0], rng.normal(0, 1, (200, 3)) - [1, 0, 0]]
    y = np.r_[np.ones(200), np.zeros(200)]
    c = Critique(1e-2).ajuster(X, y)
    assert c.score(np.array([[2.0, 0, 0]]))[0] > c.score(np.array([[-2.0, 0, 0]]))[0]
