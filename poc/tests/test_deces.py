"""Vérifie la cause de la mort (ingestion/regles/deces.py) sur des phrases réelles des contextes de 2Wiki, et ce qui ne doit rien donner."""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms
from ingestion.regles.deces import regle
from ingestion.vers_takalaya import REGLES_RELATIONS


def _causes(phrase: str, titre: str) -> set[tuple[str, str]]:
    mots = next(analyser([phrase]))
    mots = propager_sujet_relatives(ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre))
    return {(dict(p)["agent"], dict(p)["cause"]) for v, p, _ in regle(mots, titre)[0] if v == "die"}


def test_regle_inscrite():
    assert regle in REGLES_RELATIONS


def test_causes_sur_phrases_reelles():
    # `die` sans sujet à lui, subordonné à « deported » : le sujet par remontée (la première phrase nomme l'article : `lieux._Contexte`)
    assert ("toussaint louverture", "pneumonia") in _causes("Toussaint Louverture was a Haitian general. He was deported to France and jailed, dying of pneumonia in 1803.",
                                                            "Toussaint Louverture")
    # « after a short illness » : la durée retirée de la graphie
    assert ("nora brockstedt", "illness") in _causes("Nora Brockstedt was a Norwegian singer. She died after a short illness at Ullevaal Hospital in Oslo on 5 November 2015.",
                                                      "Nora Brockstedt")
    # « due to complications from a stroke » : la maladie sous « complications »
    assert any(c == "stroke" for _, c in _causes("Duarte died on November 7, 2009, due to complications from a stroke.", "Anselmo Duarte"))


def test_rien_sans_cause():
    assert _causes("He died at the age of 90 in his home.", "Abdullah of Saudi Arabia") == set()
    assert _causes("He died of the consequences of the war.", "John Smith") == set()   # « consequences » sans maladie dessous
