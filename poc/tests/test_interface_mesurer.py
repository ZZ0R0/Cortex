"""Vérifie les mesures de l'interface générative (`mesures/interface_mesurer.py`) : chrF et BLEU de corpus, et la présence de la
réponse dans une phrase (nom, date, oui / non)."""
from __future__ import annotations

from intellect import interface_verifier as V
from mesures import interface_mesurer as M


def test_chrf_bleu():
    assert round(M.chrf(["Ruth is an impact crater on Venus."], ["Ruth is an impact crater on Venus."])) == 100
    assert round(M.bleu(["Ruth is an impact crater on Venus."], ["Ruth is an impact crater on Venus."])) == 100
    moins = M.chrf(["Ruth is a crater on Venus."], ["Ruth is an impact crater on Venus."])
    assert 40 < moins < 100
    assert M.bleu(["a b"], ["c d"]) == 0.0


def test_contient_reponse():
    V._GENTILES = {"vers_gentiles": {"united states": {"american"}}, "vers_pays": {"american": {"united states"}}}
    assert M.contient_reponse("The director of Ronnie Rocket is David Lynch, who was born in Missoula, Montana.", "Missoula, Montana")
    assert M.contient_reponse("Ernest I died on 12 June 1516.", "1516-06-12")
    assert not M.contient_reponse("Ernest I died in 1517.", "1516-06-12")
    assert M.contient_reponse("No: A is American and B is French.", "no")
    assert M.contient_reponse("He is American.", "United States")


def test_faits_de_l_entree():
    # (v2) les fiches déjà jugées sont relues depuis leur entrée
    assert M.faits_de_l_entree("<m> nom <f> Ruth <r> instance of <o> impact crater <f> Ruth <r> located on astronomical body <o> Venus") \
        == [("Ruth", "instance of", "impact crater"), ("Ruth", "located on astronomical body", "Venus")]
