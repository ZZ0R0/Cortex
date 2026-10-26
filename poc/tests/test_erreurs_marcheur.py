"""Vérifie l'analyse des erreurs du marcheur par cas de figure (mesures/erreurs_marcheur.py) sur trois questions synthétiques."""
from __future__ import annotations

from mesures.erreurs_marcheur import analyser, cas_de_figure, pas_de_la_marche


def test_cas_et_pas():
    q = {"question": "Who is the mother of the director of film X?", "type": "compositional", "answer": "M",
         "evidences": [["X", "director", "D"], ["D", "mother", "M"]]}
    d = {"question": q["question"], "entites": [["X", 1]], "demos": [{"longueur": 2}], "roles": ["patient→agent(direct) · enfant→mere(parent)"]}
    assert cas_de_figure(q, d) == "compositional director → mother"
    assert pas_de_la_marche("x —patient→agent(direct)→ d —enfant→pere(parent)→ p ▪ ⇒ « p »") == [["patient→agent(direct)", "enfant→pere(parent)"]]
    test = [{"question": q["question"], "type": "compositional", "attendu": "M", "reponse": "p", "juste": False,
             "marche": "x —patient→agent(direct)→ d —enfant→pere(parent)→ p ▪ ⇒ « p »"},
            {"question": "Which film came out first, A or B?", "type": "comparison", "attendu": "A", "reponse": "A", "juste": True,
             "marche": "a —→publication→→ 1 ▪ ‖ b —→publication→→ 2 ▪ ⇒ entite_1 ⇒ « A »"}]
    q2 = {"question": "Which film came out first, A or B?", "type": "comparison", "answer": "A",
          "evidences": [["A", "publication date", "1"], ["B", "publication date", "2"]]}
    d2 = {"question": q2["question"], "entites": [["A", 2], ["B", 3]], "demos": [{"longueur": 1}, {"longueur": 1}], "finale": "entite_1",
          "roles": ["→publication→", "→publication→"]}
    lignes, paires, exemples = analyser(test, {q["question"]: d, q2["question"]: d2}, {q["question"]: q, q2["question"]: q2})
    cas = dict(lignes)
    assert cas["compositional director → mother"]["justes"] == 0 and cas["compositional director → mother"]["borne"] == 1
    assert cas["comparison [lequel] publication date"]["justes"] == 1
    assert paires[("enfant→mere(parent)", "enfant→pere(parent)")] == 1
