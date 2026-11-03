"""Test du lanceur assemblé (`code_sachable/systeme.py`) : noms des compositions, pièce absente, fonctions apprises sur le solveur par
les valeurs."""

from __future__ import annotations

from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
PRETS = (DONNEES / "c2c3" / "gabarits.pkl").exists() and (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists()


def test_raisonnement_systeme_noms_et_pieces():
    """Une composition se nomme par ses options ; une option dont la pièce n'est pas branchée lève `PieceAbsente`."""
    from code_sachable.systeme import PieceAbsente, construire, nom_de_composition
    assert nom_de_composition({}) == "base"
    assert nom_de_composition({"effets": 5, "appris": True}) == "effets5+appris"
    assert nom_de_composition({"blocs": True, "lam": 2.0}) == "blocs+lam2-lamo4"
    with pytest.raises(PieceAbsente):
        construire({"reseau": "marcheur-code-c6-tour0", "effets": 3}, 10, 5.0)


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_raisonnement_systeme_appris_sur_les_valeurs():
    """MBPP 514 (validation, « sum of tuple elements ») : avec les fonctions apprises posées sur le solveur par les valeurs, le
    vert est trouvé ; la portée (lue sur la tâche d'origine) n'offre aucun nom `appris_…` comme variable ; si le programme rendu
    emploie une fonction apprise, sa définition est en tête."""
    from code_sachable.bac import Bac
    from code_sachable.systeme import construire, taches
    t = next(x for x in taches("mbpp-full", "validation") if x["id"] == "mbpp/514")
    m = construire({"appris": True}, 200, 60.0)
    with Bac(delai=0.5) as bac:
        r = m.resoudre(t, bac, t["tests"])
    assert r["resolu"]
    assert len(m._fonctions) > 50 and "def appris_" in m.tache["setup"]
    for nom in r.get("emploie_appris", []):
        assert f"def {nom}(" in r["programme"]
    corps = r["programme"].split(f"def {t['entree']}(")[-1]
    assert "appris_" not in corps or r.get("emploie_appris")
