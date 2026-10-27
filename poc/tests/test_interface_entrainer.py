"""Vérifie les morceaux de l'entraînement de l'interface générative (`intellect/interface_entrainer.py`) : les lots par longueur
couvrent chaque paire une fois sous le budget de jetons, le taux d'apprentissage, la validation tenue à l'écart stable."""
from __future__ import annotations

import numpy as np

from intellect import interface_entrainer as E


def test_lots_par_longueur():
    longueurs = np.array([5, 50, 7, 49, 6, 100, 8])
    lots = E.lots_par_longueur(longueurs, 120, np.random.default_rng(0))
    vus = sorted(int(i) for lot in lots for i in lot)
    assert vus == list(range(7))
    assert all(longueurs[lot].max() * len(lot) <= 120 or len(lot) == 1 for lot in lots)


def test_taux_et_ecart():
    assert E.taux(0, 10000, 1e-3, montee=100) == 1e-5
    assert abs(E.taux(100, 10000, 1e-3, montee=100) - 1e-3) < 1e-9
    assert abs(E.taux(10000, 10000, 1e-3, montee=100) - 1e-4) < 1e-9
    q = "Who is the mother of the director of film Polish-Russian War?"
    assert E.tenue_a_l_ecart(q) == E.tenue_a_l_ecart(q)
    assert 0 < sum(E.tenue_a_l_ecart(f"question {k}") for k in range(10000)) < 300
