"""Vérifie la mesure d'éditabilité (mesures/editabilite.py) sur une base minuscule : on change une date de naissance, un réalisateur,
une date de sortie, un lieu de naissance ; la réponse du répondeur composé suit, et l'annulation rend la réponse d'origine."""
from __future__ import annotations

import json

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.editabilite import Editeur, Mesure, RepondeurTrace, choisir, editions_possibles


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


def test_lien_date_modifie_puis_defait():
    """Le lien `charles brabin →naissance→ date{valeur: 18820417}` est remplacé par 1892 : la réponse suit ; défait : elle revient."""
    t = base_test()
    rep = RepondeurTrace(t)
    ed = Editeur(t, rep)
    q = "When was the director of film The Mask of Fu Manchu born?"
    r = rep.repondre(q)
    assert r["reponse"] == "1882-04-17" and r["sauts"][1]["id"] == t.id("charles brabin") and r["sauts"][2]["id"] == 18820417.0
    fait = ed.localiser(t.id("charles brabin"), "naissance", 18820417.0)
    assert fait is not None and fait.genre == "lien" and t.render(fait.ancien) == "date{valeur: 18820417}" and fait.compte == 1
    m = ed.remplacer(fait, ed.date(18920417.0))
    assert t.weight(fait.source, fait.role, fait.ancien) == 0          # l'ancien lien est à zéro, pas retiré
    assert rep.repondre(q)["reponse"] == "1892-04-17"
    ed.defaire(m)
    assert t.weight(fait.source, fait.role, fait.ancien) == 1
    assert rep.repondre(q)["reponse"] == "1882-04-17"


def test_evenement_realisateur_modifie_puis_defait():
    """L'événement `direct{agent: charles brabin, patient: the mask of fu manchu}` est mis à zéro (`set_compound_count`), le nouveau
    réalisateur (li yang) écrit ; la réponse suit ; défait : l'ancien compte revient, le nouveau tombe à zéro."""
    t = base_test()
    rep = RepondeurTrace(t)
    ed = Editeur(t, rep)
    q = "Who is the director of film The Mask of Fu Manchu?"
    assert rep.repondre(q)["reponse"] == "charles brabin"
    film, brabin, li_yang = t.id("the mask of fu manchu"), t.id("charles brabin"), t.id("li yang")
    fait = ed.localiser(film, "director", brabin)
    assert fait is not None and fait.genre == "evenement" and t.render(fait.evenement).startswith("direct{agent: charles brabin")
    m = ed.remplacer(fait, li_yang)
    assert rep.repondre(q)["reponse"] == "li yang"
    assert t.compound_count(fait.evenement) == 0                       # l'ancien ne pèse plus rien
    nouveau = t.find(t.id("direct"), [(r, li_yang if p == brabin else p) for r, p in t.parts(fait.evenement)])
    assert nouveau is not None and t.compound_count(nouveau) == 1
    assert rep.repondre("When was the director of film The Mask of Fu Manchu born?")["reponse"] == "1959-00-00"
    ed.defaire(m)
    assert t.compound_count(fait.evenement) == fait.compte and t.compound_count(nouveau) == 0
    assert rep.repondre(q)["reponse"] == "charles brabin"


def test_mesure_sur_petite_base(tmp_path):
    """La boucle complète : les questions justes relues depuis un .jsonl, les éditions choisies en tournant sur les catégories, toutes
    les réponses suivent, la base est restaurée après chaque question."""
    t = base_test()
    questions = [("When was the director of film The Mask of Fu Manchu born?", "April 17, 1882"),
                 ("Who is the director of film Blind Shaft?", "Li Yang"),
                 ("Which film came out first, Blind Shaft or The Mask of Fu Manchu?", "The Mask Of Fu Manchu"),
                 ("Where was the director of film Blind Shaft born?", "Xi'an"),
                 ("Where was the director of film The Mask of Fu Manchu born?", "Liverpool"),
                 ("Which film has the director who was born later, Blind Shaft or The Mask of Fu Manchu?", "Blind Shaft"),
                 ("Who is the director of film Nowhere Land?", "Nobody")]        # fausse : écartée par `justes`
    details = tmp_path / "details.jsonl"
    with open(details, "w", encoding="utf-8") as f:
        for q, a in questions:
            f.write(json.dumps({"question": q, "attendu": a, "juste": True, "type": "test"}) + "\n")
    mesure = Mesure(t)
    justes = mesure.justes(details)
    assert len(justes) == 6
    cats = {e.categorie for q in justes for e in editions_possibles(q)}
    assert cats >= {"date-composition", "realisateur", "date-comparaison", "lieu"}
    assert len({e.question["question"] for e in choisir(justes, 10)}) == len(choisir(justes, 10))   # une question au plus une fois
    tableau = mesure.mesurer(justes, 10)
    assert tableau["total"] >= 5, tableau
    assert tableau["suivent"] == tableau["total"], tableau["echecs"]
    assert tableau["non_restaures"] == 0
    assert tableau["par_categorie"]["date-comparaison"] >= 1 and tableau["par_categorie"]["realisateur"] >= 1
    # la comparaison a basculé : « Blind Shaft » est sorti avant une fois The Mask of Fu Manchu repoussé de dix ans après 2003
    bascule = [e for e in tableau["exemples_suivent"] if e["question"].startswith("Which film came out first")]
    assert bascule and bascule[0]["obtenu"] == "blind shaft"
