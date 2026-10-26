"""Vérifie l'outil de lecture des écritures du lecteur V2 (`mesures/audit_lecteur_v2.py`) : les phrases qui nomment un participant, le
fichier à juger et la conclusion par groupe."""
from __future__ import annotations

import pytest

from mesures import audit_lecteur_v2 as a


def test_phrases_qui_nomment():
    texte = "Little Green is a song written by Joni Mitchell. It appears on Blue. Mitchell recorded it in 1971."
    assert a.phrases_qui_nomment([texte], ["joni mitchell"]) == ["Little Green is a song written by Joni Mitchell.",
                                                                  "Mitchell recorded it in 1971."]


def test_ecrire_et_conclure(tmp_path):
    chemin = tmp_path / "j.tsv"
    a.ecrire_a_juger([{"id": "direct-000", "fait": "direct{…}", "source": "X", "phrases": "p"}], chemin)
    lignes = chemin.read_text(encoding="utf-8").split("\n")
    assert lignes[1].split("\t")[2] == ""
    chemin.write_text("# entête\ndirect-000\tf\tjuste\tX\tp\ndirect-001\tf\tfaux\tX\tp\nfaits-000\tf\tincertain\tX\tp\n", encoding="utf-8")
    r = a.conclure(chemin)
    assert r["direct"] == {"juste": 1, "faux": 1, "precision": 0.5} and r["faits"]["incertain"] == 1
    chemin.write_text("direct-000\tf\tpeut-être\tX\tp\n", encoding="utf-8")
    with pytest.raises(ValueError):
        a.conclure(chemin)
