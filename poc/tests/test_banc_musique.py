"""Vérifie le banc de MuSiQue (mesures/banc_musique.py) et la conclusion de son audit (mesures/audit_musique.py) sur une base minuscule."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.audit_musique import conclure, conclure_pollution, tirer
from mesures.banc_musique import (FAMILLE_2WIKI, FAMILLE_AUTRES, au_format_2wiki, au_format_du_banc_2wiki, comparer_a_2wiki,
                                  decouper_phrases, entites_nommees, lisible, mesurer, sous_questions, substituer)

PHRASES = ["Frank R. Strayer (1891 – 1964) was an American film director.",
           "Tangled Destinies is a 1932 American film directed by Frank R. Strayer. The film stars Glenn Tryon.",
           "Mesquite is a city in Clark County.",
           "Mary Smith was an American actress."]
TITRES = ["Frank R. Strayer", "Tangled Destinies", "Mesquite, Nevada", "Mary Smith"]


def base_minuscule():
    """Les quatre paragraphes ingérés ; la phrase du mariage (« He married Mary Smith ») est dans le corrigé mais PAS dans la base."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for titre, mots in zip(TITRES, analyser(PHRASES)):
        ing.document(mots, titre)
    return t


def question_type() -> dict:
    """Une question de MuSiQue inventée, au format du jeu : vingt paragraphes réduits à quatre, une décomposition avec « #1 »."""
    paragraphes = [{"idx": 0, "title": TITRES[0], "paragraph_text": PHRASES[0] + " He married Mary Smith in 1900.", "is_supporting": True},
                   {"idx": 1, "title": TITRES[1], "paragraph_text": PHRASES[1], "is_supporting": True},
                   {"idx": 2, "title": TITRES[2], "paragraph_text": PHRASES[2], "is_supporting": False},
                   {"idx": 3, "title": TITRES[3], "paragraph_text": PHRASES[3], "is_supporting": False}]
    decomposition = [("Tangled Destinies >> director", "Frank R. Strayer", 1),
                     ("#1 >> spouse", "Mary Smith", 0),
                     ("Tangled Destinies >> cast member", "Glenn Tryon", 1),
                     ("Mesquite >> located in the administrative territorial entity", "Clark County", 2),
                     ("Tangled Destinies >> composer", "John Williams", 1),
                     ("Tangled Destinies >> director", "Glenn Tryon", 1),
                     ("When was Tangled Destinies released?", "1932", 1),
                     ("#1 >> spouse", "Mary Smith", 0)]
    return {"id": "2hop__1_2", "question": "Who is the spouse of the director of Tangled Destinies?", "answer": "Mary Smith",
            "paragraphs": paragraphes,
            "question_decomposition": [{"question": q, "answer": a, "paragraph_support_idx": i} for q, a, i in decomposition]}


def test_corrige():
    assert substituer("#1 >> spouse", ["Steve Hillage"]) == "Steve Hillage >> spouse"
    assert substituer("#3 >> spouse", ["a"]) == "#3 >> spouse"        # un renvoi sans réponse reste tel quel
    sq = sous_questions(question_type())
    assert sq[1]["triplet"] == ("Frank R. Strayer", "spouse", "Mary Smith")
    assert sq[1]["titre_support"] == "Frank R. Strayer"
    assert sq[6]["triplet"] is None and sq[6]["reponse"] == "1932"
    q2 = au_format_2wiki(question_type())
    assert q2["context"][1] == ["Tangled Destinies", ["Tangled Destinies is a 1932 American film directed by Frank R. Strayer.",
                                                      "The film stars Glenn Tryon."]]
    assert ["Frank R. Strayer", "spouse", "Mary Smith"] in q2["evidences"]
    assert decouper_phrases("Mesquite is a U.S. city in Clark County. It is located in Nevada.") == [
        "Mesquite is a U.S. city in Clark County.", "It is located in Nevada."]
    assert entites_nommees("When was the University of Cambridge founded?") == ["University of Cambridge"]
    assert entites_nommees("Who founded Australia's liberal party?") == ["Australia"]


def test_verdicts():
    base = base_minuscule()
    faits, libres = [], []
    r = mesurer(base, [question_type()], faits=faits, libres=libres)
    par = {(f["relation"], f["objet"]): f for f in faits if not f.get("doublon")}
    # relation de la table, écrite : le verdict de Banc, avec le strict
    assert par[("director", "Frank R. Strayer")]["verdict"] == "écrit juste"
    assert par[("director", "Frank R. Strayer")]["strict"] == "juste et lu"
    assert par[("director", "Frank R. Strayer")]["famille"] == FAMILLE_2WIKI
    # « #1 » substitué ; la phrase du mariage n'est pas dans la base
    assert par[("spouse", "Mary Smith")]["verdict"] == "non écrit"
    # une autre valeur du rôle pour le même sujet
    assert par[("director", "Glenn Tryon")]["verdict"] == "écrit faux"
    # relation hors de la table : le critère générique
    assert par[("cast member", "Glenn Tryon")]["verdict"] == "relié non typé"
    assert par[("cast member", "Glenn Tryon")]["famille"] == FAMILLE_AUTRES
    assert par[("located in the administrative territorial entity", "Clark County")]["verdict"] in ("non relié", "relié non typé")
    # l'objet n'est pas écrit dans le paragraphe de support
    assert par[("composer", "John Williams")]["verdict"] == "absent du paragraphe"
    # les doublons ne comptent qu'une fois
    assert r["faits"] == 6 and r["occurrences"]["faits"] == 7
    assert sum(1 for f in faits if f.get("doublon")) == 1
    # la sous-question libre : la réponse reliée à l'entité nommée
    assert libres[0]["verdict"] == "reliée" and "publication" in libres[0]["base"]
    assert r["par_famille"][FAMILLE_2WIKI]["total"] == 4      # director ×2, spouse, composer
    texte = lisible(r)
    assert "SOUS-QUESTIONS LIBRES" in texte and "director" in texte
    compat = au_format_du_banc_2wiki(r)
    assert compat["faits"] == 4 and compat["verdicts"]["écrit juste"] == 1


def test_comparaison(tmp_path):
    base = base_minuscule()
    r = mesurer(base, [question_type()])
    faits_2wiki = tmp_path / "faits.jsonl"
    import json
    lignes = [{"sujet": "A", "relation": "director", "objet": "B", "verdict": "écrit juste", "strict": "juste et lu"},
              {"sujet": "A", "relation": "director", "objet": "B", "verdict": "écrit juste", "strict": "juste et lu"},   # doublon
              {"sujet": "C", "relation": "director", "objet": "D", "verdict": "non écrit"},
              {"sujet": "E", "relation": "director", "objet": "F", "verdict": "absent des paragraphes"}]
    faits_2wiki.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in lignes), encoding="utf-8")
    c = comparer_a_2wiki(r, faits_2wiki)
    d = c["par_relation"]["director"]
    assert d["2wiki_faits"] == 3 and d["2wiki_exigibles"] == 2 and d["2wiki_juste"] == 0.5
    assert d["musique_exigibles"] == 2 and d["musique_juste"] == 0.5 and d["musique_faux"] == 0.5


def test_audit():
    faits = [{"verdict": "non écrit", "sujet": f"S{i}", "relation": "performer", "objet": "O"} for i in range(30)] + \
            [{"verdict": "non écrit", "doublon": True, "sujet": "S0", "relation": "performer", "objet": "O"}]
    fiches = tirer(faits, {"non écrit": 3})
    assert len(fiches) == 3 and fiches[0]["id"] == "nonecrit-000" and not any(f.get("doublon") for f in fiches)
    jugements = {"nonecrit-000": {"jugement": "oui", "etape": "règle absente", "justification": "x", "source_du_faux": ""},
                 "nonecrit-001": {"jugement": "non", "etape": "—", "justification": "y", "source_du_faux": ""},
                 "nonecrit-002": {"jugement": "partiel", "etape": "fusion", "justification": "z", "source_du_faux": ""}}
    r = conclure(fiches, jugements)
    assert r["par_verdict"]["non écrit"]["vrais_manques"] == round(2 / 3, 4)
    assert r["par_etape"] == {"règle absente": 1, "fusion": 1}
    p = conclure_pollution([{"id": "direct-000", "jugement": "faux", "sources": ["lecteur_appris.regle"]},
                            {"id": "direct-001", "jugement": "juste", "sources": ["extracteur", "lecteur_appris.regle"]}])
    assert p["par_tete"]["direct"]["precision"] == 0.5
    assert p["par_source"]["direct · lecteur_appris.regle seul"]["faux"] == 1
