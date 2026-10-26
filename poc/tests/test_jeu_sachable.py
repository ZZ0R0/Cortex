"""Vérifie le filtre du jeu sachable (mesures/jeu_sachable.py) sur trois questions synthétiques."""
from __future__ import annotations

from mesures.jeu_sachable import classer, filtrer


def test_classer_et_filtrer():
    juste_lu = {"verdict": "écrit juste", "strict": "juste et lu"}
    juste_ambigu = {"verdict": "écrit juste", "strict": "juste ambigu"}
    non_ecrit = {"verdict": "non écrit"}
    assert classer([juste_lu, juste_lu]) == "strict"
    assert classer([juste_lu, juste_ambigu]) == "souple"
    assert classer([juste_lu, non_ecrit]) == "non" and classer([]) == "non"
    questions = [{"question": "a", "type": "comparison"}, {"question": "b", "type": "comparison"}, {"question": "c", "type": "inference"}]
    strictes, souples, comptes = filtrer(questions, {0: [juste_lu], 1: [juste_ambigu], 2: [non_ecrit]})
    assert [q["question"] for q in strictes] == ["a"] and [q["question"] for q in souples] == ["a", "b"]
    assert comptes["comparison"] == {"total": 2, "souple": 2, "strict": 1} and comptes["inference"] == {"total": 1}
