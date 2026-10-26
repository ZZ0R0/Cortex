"""Vérifie la table du banc pour les relations du lecteur V2 (`mesures/relations_v2.py`) : chaque relation de `ROLES_V2` y a une entrée,
au rôle que la règle écrit ; l'inscription n'écrase pas une relation déjà dans la table."""
from __future__ import annotations

from ingestion.regles.lecteur_paragraphe import ROLES_V2
from mesures import relations_v2


def test_table_v2():
    t = relations_v2.table_v2()
    assert set(t) == set(ROLES_V2)
    assert t["contains the administrative territorial entity"] == {"liens": ["contient"], "evenements": []}
    assert t["cast member"]["evenements"] == [("star", {"patient"}, {"agent"})]
    assert t["point in time"]["date"] is True


def test_inscrire_garde_l_existant():
    table = {"occupation": {"liens": ["identite"], "evenements": [], "marque": 1}}
    ajoutees = relations_v2.inscrire(table)
    assert "occupation" not in ajoutees and table["occupation"]["marque"] == 1
    assert len(ajoutees) == len(ROLES_V2) - 1 and "population" in table
