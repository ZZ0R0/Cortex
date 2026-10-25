"""Vérifie le répondeur composé (intellect/compose.py) sur une petite base : deux sauts, une comparaison de dates, les raisons d'échec."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from intellect.compose import RepondeurCompose, meme_reponse


def base_test():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    docs = [("Blind Shaft", "Blind Shaft is a 2003 film directed by Li Yang."),
            ("The Mask of Fu Manchu", "The Mask of Fu Manchu is a 1932 pre-Code adventure film directed by Charles Brabin."),
            ("Charles Brabin", "Charles Brabin (April 17, 1882 – November 3, 1957) was an English film director. He was born in Liverpool."),
            ("Li Yang", "Li Yang (born 1959) is a Chinese film director. He was born in Xi'an.")]
    for titre, texte in docs:
        ing.document(next(iter(analyser([texte]))), titre)
    return t


def test_sauts_et_comparaisons():
    rep = RepondeurCompose(base_test())
    r = rep.repondre("Who is the director of film The Mask of Fu Manchu?")
    assert r["reponse"] == "charles brabin", r
    r = rep.repondre("When was the director of film The Mask of Fu Manchu born?")
    assert r["reponse"] == "1882-04-17" and [s["saut"] for s in r["sauts"]] == ["entite", "director", "naissance"]
    assert rep.repondre("Where was the director of film Blind Shaft born?")["reponse"] == "xi'an"
    assert rep.repondre("Which film came out first, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "the mask of fu manchu"
    assert rep.repondre("Which film was released more recently, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "blind shaft"
    assert rep.repondre("Which film has the director who was born later, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "blind shaft"
    assert rep.repondre("Who is the mother of the director of film Blind Shaft?")["raison"].startswith("saut vide")
    assert rep.repondre("Who directed the film Nowhere Land?")["raison"] == "entité absente"
    assert rep.repondre("Is the sky blue?")["raison"] == "gabarit inconnu"
    assert meme_reponse("1882-04-17", "April 17, 1882") and meme_reponse("the mask of fu manchu", "The Mask Of Fu Manchu")
    assert not meme_reponse("1882-04-17", "April 18, 1882")
