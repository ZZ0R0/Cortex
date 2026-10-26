"""Vérifie `jeux/supervision_distante.py` (PLAN-INTELLECT §8.3.1) sur trois questions synthétiques écrites comme celles de 2Wiki.

Chaque cas correspond à une tolérance ou à un filtre du module : le sujet écrit, par pronom ou sous-entendu (le titre) ; l'objet
exact, par date sous une autre écriture, par l'adjectif du pays, par le nom court unique ; les négatifs qui ne reprennent jamais
un fait connu ni un candidat annoncé par « son of » ; la lecture en flux ; les fichiers et les statistiques de `construire`.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from jeux import supervision_distante as sd

# Trois questions dans le format de 2Wiki : question, context = [(titre, [phrases])], evidences, supporting_facts.
QUESTIONS = [
    {"_id": "q1", "type": "compositional", "question": "Who is the mother of the director of film Polish-Russian War (Film)?",
     "context": [["Polish-Russian War (film)", ["Polish-Russian War is a 2009 Polish film directed by Xawery Żuławski.",
                                                "The film stars Borys Szyc and Roma Gąsiorowska."]],
                 ["Xawery Żuławski", ["Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.",
                                      "In 1995 he graduated National Film School in Łódź.",
                                      "He is the son of Andrzej Żuławski and Małgorzata Braunek."]]],
     "evidences": [["Polish-Russian War", "director", "Xawery Żuławski"], ["Xawery Żuławski", "mother", "Małgorzata Braunek"]],
     "supporting_facts": [["Polish-Russian War (film)", 0], ["Xawery Żuławski", 2]], "answer": "Małgorzata Braunek"},
    {"_id": "q2", "type": "bridge_comparison", "question": "Which film has the director who was born first, El Tonto or The Heart Of Doreon?",
     "context": [["Robert North Bradbury", ["Robert N. Bradbury( March 23, 1886 – November 24, 1949) was an American film director who directed 125 movies between 1918 and 1941.",
                                            "He is most famous for directing early Western films starring John Wayne in the 1930s."]],
                 ["Charlie Day", ["Charles Peckham Day( born February 9, 1976) is an American actor, screenwriter and director."]]],
     "evidences": [["Robert North Bradbury", "date of birth", "March 23, 1886"], ["Charlie Day", "date of birth", "February 9, 1976"],
                   ["Robert North Bradbury", "country of citizenship", "United States"]],
     "supporting_facts": [["Robert North Bradbury", 0], ["Charlie Day", 0]], "answer": "The Heart Of Doreon"},
    {"_id": "q3", "type": "compositional", "question": "When did Lothair Ii's mother die?",
     "context": [["Lothair II", ["Lothair II (835 –) was the king of Lotharingia from 855 until his death.",
                                 "He was the second son of Emperor Lothair I and Ermengarde of Tours."]],
                 ["Ermengarde of Tours", ["Ermengarde of Tours (d. 20 March 851) was the daughter of Hugh of Tours, a member of the Etichonen family.",
                                          "In October 821 in Thionville, she married the Carolingian Emperor Lothair I of the Franks (795–855)."]]],
     "evidences": [["Lothair II", "mother", "Ermengarde of Tours"], ["Ermengarde of Tours", "date of death", "20 March 851"],
                   ["Ermengarde of Tours", "father", "Hugh of Tours"]],
     "supporting_facts": [["Lothair II", 1], ["Ermengarde of Tours", 0]], "answer": "20 March 851"},
]
RELATIONS = {"director", "mother", "father", "date of birth", "date of death", "country of citizenship"}


def _exemples(question):
    _compte, paires = sd.premiere_passe_depuis(QUESTIONS)
    return sd.exemples_de_la_question(question, "test", RELATIONS, paires, random.Random(0))


def test_sujet_explicite_et_pronom():
    positifs, negatifs, trouves = _exemples(QUESTIONS[0])
    par_relation = {p["relation"]: p for p in positifs}
    d = par_relation["director"]
    assert d["phrase"].startswith("Polish-Russian War is a 2009") and d["sujet_mode"] == "explicite" and d["appariement"] == "exact"
    assert d["phrase"][d["debut_sujet"]:d["fin_sujet"]] == "Polish-Russian War"
    assert d["phrase"][d["debut_objet"]:d["fin_objet"]] == "Xawery Żuławski" and d["phrase_de_preuve"]
    m = par_relation["mother"]
    assert m["sujet_mode"] == "pronom" and m["phrase"][m["debut_sujet"]:m["fin_sujet"]] == "He"
    assert m["phrase"][m["debut_objet"]:m["fin_objet"]] == "Małgorzata Braunek"
    assert trouves == [("director", True), ("mother", True)]
    # « Andrzej Żuławski » suit « son of » : c'est le père, pas un « aucune » ; il ne reste aucun candidat dans cette phrase
    assert all(n["objet"] != "Andrzej Żuławski" for n in negatifs)
    assert all(n["relation"] == sd.RELATION_AUCUNE and n["source"] == "test" for n in negatifs)


def test_sujet_implicite_date_pays_et_negatifs():
    positifs, negatifs, trouves = _exemples(QUESTIONS[1])
    naissances = [p for p in positifs if p["relation"] == "date of birth"]
    assert {p["sujet"] for p in naissances} == {"Robert North Bradbury", "Charlie Day"}
    for p in naissances:
        # « Robert N. Bradbury » et « Charles Peckham Day » ne sont pas les noms des preuves : le sujet est le titre de l'article
        assert p["sujet_mode"] == "titre" and p["debut_sujet"] is None and p["indice_phrase"] == 0
        assert p["appariement"] == "date" and p["phrase"][p["debut_objet"]:p["fin_objet"]] == p["objet"]
    pays = [p for p in positifs if p["relation"] == "country of citizenship"]
    assert len(pays) == 1 and pays[0]["appariement"] == "pays" and pays[0]["phrase"][pays[0]["debut_objet"]:pays[0]["fin_objet"]] == "American"
    assert all(t for _, t in trouves) and len(trouves) == 3
    # les négatifs de la première phrase : « November 24, 1949 » suit « – » (la date de mort) et « 1886 » est dans une parenthèse ;
    # il reste « 1918 » ou « 1941 » ; jamais le sujet, jamais un objet connu
    for n in negatifs:
        assert n["relation"] == sd.RELATION_AUCUNE and n["objet"] not in {"March 23, 1886", "November 24, 1949", "Robert N. Bradbury", "American"}
    assert any(n["objet"] in {"1918", "1941", "John Wayne"} for n in negatifs)
    assert len(negatifs) <= len(positifs)


def test_nom_court_date_ancienne_et_filtre_annee():
    positifs, negatifs, trouves = _exemples(QUESTIONS[2])
    par = {(p["relation"], p["indice_phrase"], p["titre_article"]): p for p in positifs}
    m = par[("mother", 1, "Lothair II")]
    assert m["sujet_mode"] == "pronom" and m["phrase"][m["debut_objet"]:m["fin_objet"]] == "Ermengarde of Tours"
    d = par[("date of death", 0, "Ermengarde of Tours")]
    assert d["appariement"] == "date" and d["phrase"][d["debut_objet"]:d["fin_objet"]] == "20 March 851"   # une année de 3 chiffres
    f = par[("father", 0, "Ermengarde of Tours")]
    assert f["phrase"][f["debut_objet"]:f["fin_objet"]] == "Hugh of Tours"
    # « Lothair I » n'est pas « Lothair II », et « Ermengarde » seule n'est pas acceptée dans l'article de Lothair II (le mot « Ermengarde »
    # n'y désigne qu'elle, mais c'est le nom complet qui est écrit) ; la phrase 2 (« she married… Lothair I ») n'a pas l'objet
    assert ("mother", 0, "Lothair II") not in par
    assert all(t for _, t in trouves)
    # « Hugh of Tours » suit « daughter of » : jamais un négatif ; « Etichonen » peut l'être
    assert all(n["objet"] != "Hugh of Tours" for n in negatifs)


def test_briques():
    assert sd.sans_titre_de_noblesse("Siemowit III, Duke of Masovia") == "Siemowit III" and sd.nom_court("Siemowit III, Duke of Masovia") == "Siemowit"
    assert sd.nom_court("Lothair II") == "Lothair" and sd.nom_court("Noah Beery Sr.") == "Beery" and sd.nom_court("Madonna") is None
    assert sd.nom_court_unique("Robert North Bradbury", "Bradbury directed films.") == "Bradbury"
    assert sd.nom_court_unique("Noah Beery Sr.", "Noah Beery, Sr. and Noah Beery, Jr. starred.") is None
    assert sd.base_de_date("20 March 851") == "d:0851-03-20" and sd.base_de_date("851") is None and sd.base_de_date("May 13, 1877") == "d:1877-05-13"
    assert "american" in sd.ecritures_du_pays("United States") and sd.ecritures_du_pays("Paris") == []
    assert sd.chercher_objet("He was born in Georgia.", "Georgia", "") == (15, 22, "exact")
    assert [c[2] for c in sd.candidats("He directed 125 movies between 1918 and 1941.")] == ["1918", "1941"]
    assert sd.est_son_article("Polish-Russian War (film)", "Polish-Russian War") and not sd.est_son_article("Snow White and the Seven Dwarfs (1955 film)", "Snow White")


def test_construire_et_lecture_en_flux(tmp_path: Path):
    jeu = tmp_path / "jeu"
    jeu.mkdir()
    (jeu / "train.json").write_text(json.dumps(QUESTIONS[:2], ensure_ascii=False, indent=2), encoding="utf-8")
    (jeu / "dev.json").write_text(json.dumps(QUESTIONS[2:], ensure_ascii=False), encoding="utf-8")
    assert [q["_id"] for q in sd.lire_questions(jeu / "train.json", taille_bloc=64)] == ["q1", "q2"]   # des blocs plus petits qu'une question
    stats = sd.construire(jeu, tmp_path / "sortie", processus=1, minimum=1)
    train = [json.loads(l) for l in (tmp_path / "sortie/train.jsonl").read_text(encoding="utf-8").splitlines()]
    dev = [json.loads(l) for l in (tmp_path / "sortie/dev.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {e["source"] for e in train} == {"train"} and {e["source"] for e in dev} == {"dev"}
    assert stats["sources"]["train"]["positifs"] == len([e for e in train if e["relation"] != sd.RELATION_AUCUNE]) == 5
    assert stats["sources"]["dev"]["exemples_par_relation"] == {"mother": 1, "date of death": 1, "father": 1}
    assert stats["sources"]["dev"]["part_sans_phrase_totale"] == 0.0
    assert stats["sources"]["train"]["negatifs"] <= stats["sources"]["train"]["positifs"]
    assert set(stats["relations"]) == RELATIONS
    assert (tmp_path / "sortie/stats.json").exists()
