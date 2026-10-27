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


def test_defauts_et_nom_abime():
    assert V.defauts_d_ecriture("Thomas was born in Swardeston, Norfolk, Norfolk.") == ["répétition"]
    assert V.defauts_d_ecriture("Agalliu is a.") == ["phrase tronquée"]
    assert V.defauts_d_ecriture("Agalliu is a surname.") == []
    e = V.Entree([("Thérèse Sanchez-Schmid", "member of political party", "Radical Party")])
    assert V.relire_mots("érèse Sanchez-Schmid is a member of the Radical Party.", e) == ["érèse"]
    ancien = V._GENTILES
    V._GENTILES = {"vers_gentiles": {"united states": {"american"}}, "vers_pays": {"american": {"united states"}}}
    assert V.relire_mots("Bob is American.", V.Entree([("Bob", "country of citizenship", "U.S.")])) == []
    V._GENTILES = ancien


def test_propositions_et_inverses():
    assert V.propositions("The director of A is M, who was born in 1905, and the director of B is N, who was born in 1926.") == \
        ["The director of A is M, who was born in 1905.", "The director of B is N, who was born in 1926."]
    assert V.propositions("Ruth is an impact crater on Venus.") == ["Ruth is an impact crater on Venus."]
    assert V.inverses("child", "father") and not V.inverses("child", "spouse")
    assert V.defauts_d_ecriture("I don't know which country René of Anjou is a citizen of.") == []


def test_repetition_et_relation_repetee():
    e = V.Entree([("Operation Secret", "director", "Lewis Seiler"), ("Lewis Seiler", "place of birth", "New York, New York")])
    assert V.defauts_d_ecriture("The director of Operation Secret is Lewis Seiler, who was born in New York, New York.", e) == []
    m = V.Entree([("Frederick of Arborea", "mother", "Eleanor")], question="Who is Frederick Of Arborea's mother?")
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor, whose mother is Eleanor.", m) == ["relation répétée : mother"]
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor.", m) == []


def test_mot_manquant_et_sujet():
    assert "mot manquant" in V.defauts_d_ecriture("USS Protector was a of the United States Navy.")
    e = V.Entree([("John M. Olin", "father", "Franklin W. Olin")])
    assert "sujet non nommé" in V.defauts_d_ecriture("He was the son of Franklin W. Olin.", e)
    assert V.defauts_d_ecriture("Olin was the son of Franklin W. Olin.", e) == []
    q = V.Entree([("Frederick of Arborea", "mother", "Eleanor")], question="Who is Frederick Of Arborea's mother?")
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor, whose father is Eleanor.", q) == ["relation répétée : father"]
