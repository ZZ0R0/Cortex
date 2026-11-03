"""Test de I2 suite (`code_sachable/recherche_blocs.py`) : les valeurs dans les blocs et la valeur d'un `return` incomplet."""

from __future__ import annotations

from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
PRETS = (DONNEES / "c2c3" / "gabarits.pkl").exists() and (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists()


def test_raisonnement_recherche_blocs_aides():
    """Un bloc vide reçoit `pass` ; un `return` dont il ne manque que des mots-clés perd ces mots-clés, sinon None."""
    from code_sachable.recherche_blocs import fermer_les_blocs, sans_mots_cles_a_trou
    assert fermer_les_blocs("    v1 = []\n    for v2 in xs:\n") == "    v1 = []\n    for v2 in xs:\n        pass\n"
    assert fermer_les_blocs("    v1 = 2\n") == "    v1 = 2\n"
    assert sans_mots_cles_a_trou("    return sorted(M, key=__h9__)") == "return sorted(M)"
    assert sans_mots_cles_a_trou("    return sorted(M, __h8__=__h9__)") == "return sorted(M)"
    assert sans_mots_cles_a_trou("    return __h4__(M)") is None
    assert sans_mots_cles_a_trou("    return sorted(M)") is None


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_raisonnement_recherche_blocs_mesure_dans_une_boucle():
    """MBPP 112 avec le solveur des blocs : même vert que la recherche par les valeurs, et des débuts exécutés dans des blocs."""
    from code_sachable.bac import Bac
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.recherche import _taches
    from code_sachable.recherche_blocs import solveur_blocs
    T = tuteurs_enonce()
    t = next(x for x in _taches("mbpp-full", "test", None) if x["id"] == "mbpp/112")
    with Bac(delai=0.5) as bac:
        r = solveur_blocs(T, 600, 60).resoudre(t, bac, t["tests"])
    assert r["resolu"] and "v2 = v1 + v1" in r["programme"]
    assert r["stats"]["exécutions dans les blocs"] > 0
