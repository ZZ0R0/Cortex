"""Vérifie la relecture de l'interface générative (`intellect/interface_verifier.py`) sans le lecteur V2 : les noms, dates et nombres
qui ne viennent pas des faits sont des inventions ; les omissions ; la correspondance des noms et des familles de relations."""
from __future__ import annotations

from intellect import interface_verifier as V


def setup_module(_):
    V._GENTILES = {"vers_gentiles": {"brazil": {"brazilian"}, "norway": {"norwegian"}},
                   "vers_pays": {"brazilian": {"brazil"}, "norwegian": {"norway"}}}


FAITS = [("Kátia Lund", "date of birth", "1966-03-13"), ("Kátia Lund", "occupation", "film director")]


def test_inventions_de_mots():
    e = V.Entree(FAITS)
    assert V.relire_mots("Kátia Lund (born March 13, 1966) is a film director.", e) == []
    assert V.relire_mots("Kátia Lund (born March 13, 1966 in Rio de Janeiro) is a Brazilian film director.", e) == \
        ["Rio", "Janeiro", "Brazilian"]
    assert V.relire_mots("Kátia Lund (born 12 May 1966) is a film director.", e) == ["12 May 1966"]
    assert V.relire_mots("He was born in 1966.", e) == []


def test_gentile_et_omission():
    e = V.Entree([("Adolph Frederik Munthe", "country of citizenship", "Norway"), ("Adolph Frederik Munthe", "occupation", "officer")])
    assert V.relire_mots("Adolph Frederik Munthe was a Norwegian officer.", e) == []
    assert V.omissions("Adolph Frederik Munthe was Norwegian.", e) == [("Adolph Frederik Munthe", "occupation", "officer")]


def test_correspondances():
    assert V.meme_famille("country", "country of citizenship") and not V.meme_famille("place of birth", "place of death")
    assert V._meme("Lund", "Kátia Lund") and V._meme("13 March 1966", "1966-03-13") and V._meme("Norwegian", "Norway")
    assert not V._meme("12 May 1966", "1966-03-13")
    e = V.Entree(FAITS)
    assert e.valeur_couverte("film director") and not e.valeur_couverte("Rio de Janeiro")


def test_relecture_sans_lecteur():
    r = V.Verificateur(lecteur=None).relire(["Kátia Lund is a film director born in Rio."], [V.Entree(FAITS)])[0]
    assert not r.verifiee and r.inventions_mots == ["Rio"]
