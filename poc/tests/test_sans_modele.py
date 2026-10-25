"""Vérifie la chaîne de la phase 5 : générer une question depuis la base, y répondre sans modèle."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from intellect.sans_modele import Repondeur, evaluer
from jeux.generer import generer, phrase


def base_test():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    textes = ["The army built the dam."] * 5 + ["The beaver built the dam."] + ["The cat ate the mouse in the kitchen."] * 3 \
        + ["Cats do not eat vegetables."] * 2
    for n, mots in enumerate(analyser(textes)):
        ing.document(mots, f"doc{n}")
    return t


def test_phrase_par_role():
    assert phrase("build", {"agent": "army", "patient": "dam"}, "agent") == "Who can build the dam?"
    assert phrase("build", {"agent": "army", "patient": "dam"}, "patient") == "What does the army build?"
    assert phrase("eat", {"agent": "cat", "patient": "mouse", "lieu": "kitchen"}, "lieu") == "Where does the cat eat the mouse?"
    assert phrase("come", {"agent": "name", "origine": "latin"}, "origine") == "Where does the name come from?"


def test_generer_puis_repondre():
    t = base_test()
    questions = generer(t, minimum=3)
    textes = {q["question"]: q["reponse"] for q in questions}
    assert textes["Who can build the dam?"] == "army"                     # ×5 ; beaver (×1) est sous le minimum
    assert textes["Where does the cat eat the mouse?"] == "kitchen"
    assert not any("vegetable" in q["question"] for q in questions)         # les niés ne font pas de question
    rep = Repondeur(t)
    r = rep.repondre("Who can build the dam?")
    assert r["reponse"] == "army" and r["votes"] == {"army": 5, "beaver": 1} and r["chemin"][0].startswith("build{")
    assert rep.repondre("What does the cat eat?")["reponse"] == "mouse"      # le nié eat{cat, vegetable} est exclu
    assert rep.repondre("Where does the cat eat the mouse?")["reponse"] == "kitchen"
    assert rep.repondre("Who can fly?")["reponse"] is None
    score = evaluer(rep, questions, "question", "reponse")
    assert score["exact_match"] == 1.0, score
