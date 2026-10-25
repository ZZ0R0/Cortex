"""Vérifie les dates (ingestion/dates.py) : détection, attribution, quantités takalaya, résolution dans la mesure."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.dates import analyser_date_texte, detecter_dates, regles_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, ramener_pronoms
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.couverture import Resolveur


def test_analyse_texte():
    assert analyser_date_texte("December 6, 1899") == "d:1899-12-06"
    assert analyser_date_texte("28 August 1921") == "d:1921-08-28"
    assert analyser_date_texte("June 1980") == "d:1980-06-00"
    assert analyser_date_texte("2003") == "d:2003-00-00"
    assert analyser_date_texte("1882-04-17") == "d:1882-04-17"
    assert analyser_date_texte("Christopher Nolan") is None
    from ingestion.dates import est_annee
    assert not est_annee("፩፱፱፱") and not est_annee("1899x") and est_annee("1899")   # chiffres ASCII seulement


def test_regles_sur_phrases():
    phrases = ["James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer.",
               "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.",
               "Blind Shaft is a 2003 film about a pair of brutal con artists.",
               "The film was released on 12 June 1980 and he died in 1994.",
               "In 1995 he graduated from the National Film School."]
    attendus = [{("d:1877-05-13", "naissance", "james searle dawley"), ("d:1949-03-30", "mort", "james searle dawley")},
                {("d:1971-12-22", "naissance", "xawery żuławski")},
                {("d:2003-00-00", "publication", "blind shaft")},
                {("d:1980-06-12", "publication", "film"), ("d:1994-00-00", "mort", "xawery żuławski")},
                {("d:1995-00-00", "temps", "graduate")}]
    for phrase, attendu, mots in zip(phrases, attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_noms_propres(detecter_dates(mots)), "Xawery Żuławski")
        assert set(regles_dates(mots)) >= attendu, (phrase, regles_dates(mots))


def test_ingestion_et_resolution():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for n, mots in enumerate(analyser(["James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer.",
                                       "Blind Shaft is a 2003 film."])):
        ing.document(mots, ["James Searle Dawley", "Blind Shaft"][n])
    assert ing.rapport()["liens_dates"] >= 3
    r = Resolveur(t)
    naissance, _ = r.resoudre("May 13, 1877")
    assert naissance and t.render(naissance[0]) == "date{valeur: 18770513}"
    dawley, _ = r.resoudre("James Searle Dawley")
    assert t.weight(dawley[0], t.vocabulary_id("naissance"), naissance[0]) == 1
    assert r.resoudre("1 January 1700") == ([], "valeur numérique")        # une date que la base n'a pas
    annee, _ = r.resoudre("2003")
    assert t.weight(t.id("blind shaft"), t.vocabulary_id("publication"), annee[0]) == 1


def test_sujet_au_titre():
    """Le sujet de la première phrase prend la forme du titre ; les dates et l'alias suivent (entites.ramener_sujet_au_titre)."""
    from ingestion.entites import ramener_sujet_au_titre
    phrases = ["Charles Joel Saunders (8 April 1904 – April 1997) was an English film director and brother of Red Saunders.",
               "Alice Marie Angèle Pasquier (November 16, 1833 – May 25, 1914), better known by her stage name Madame Pasca, was a French stage actress.",
               "The film was released on 12 June 1980."]
    titres = ["Charles Saunders (director)", "Madame Pasca", "Blind Shaft"]
    attendus = [("charles saunders", "charles joel saunders"), ("madame pasca", "alice marie angèle pasquier"), (None, None)]
    for phrase, titre, (forme, alias), mots in zip(phrases, titres, attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        mots, obtenu = ramener_sujet_au_titre(mots, titre)
        assert obtenu == alias, (phrase, obtenu)
        if forme:
            assert mots[0].base == forme and mots[0].relation == "nsubj"
            assert (next(d for d, r, _ in regles_dates(mots) if r == "naissance"), "naissance", forme) in regles_dates(mots)
    # dans la base : la naissance au titre, et l'alias
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for n, mots in enumerate(analyser(phrases[:2])):
        ing.document(mots, titres[n])
    r = Resolveur(t)
    naissance, _ = r.resoudre("8 April 1904")
    assert t.weight(t.id("charles saunders"), t.vocabulary_id("naissance"), naissance[0]) == 1
    assert t.id("charles joel saunders") in [c for c, _ in t.links(t.id("charles saunders"), t.role("alias"))]
    mort, _ = r.resoudre("May 25, 1914")
    assert t.weight(t.id("madame pasca"), t.vocabulary_id("mort"), mort[0]) == 1
