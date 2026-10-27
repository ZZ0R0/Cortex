"""Vérifie le jeu de trajectoires (intellect/interaction_trajectoires.py) sur cinq questions en forme de 2Wiki posées à la base minuscule :
une composée juste, une comparaison de dates, un fait manquant (refus qui nomme ce qui manque), une comparaison par les réalisateurs, une
comparaison de pays — chaque `<r>` est le texte que l'exécuteur rend, la réponse est celle de la base."""
from __future__ import annotations

from base_interaction import base_et_executeur

from intellect.interaction_trajectoires import chaines, construire, sens_de_la_question


def q(question, type_, evidences, answer):
    return {"question": question, "type": type_, "evidences": evidences, "answer": answer}


QUESTIONS = [
    q("Who is the mother of the director of film Polish-Russian War (Film)?", "compositional",
      [["Polish-Russian War", "director", "Xawery Żuławski"], ["Xawery Żuławski", "mother", "Małgorzata Braunek"]], "Małgorzata Braunek"),
    q("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", "comparison",
      [["Blind Shaft", "publication date", "2003"], ["The Mask of Fu Manchu", "publication date", "1932"]], "The Mask Of Fu Manchu"),
    q("Who is the spouse of the director of film Blind Shaft?", "compositional",
      [["Blind Shaft", "director", "Li Yang"], ["Li Yang", "spouse", "Zhang Wei"]], "Zhang Wei"),
    q("Which film has the director who was born later, Polish-Russian War or Blind Shaft?", "bridge_comparison",
      [["Polish-Russian War", "director", "Xawery Żuławski"], ["Blind Shaft", "director", "Li Yang"],
       ["Xawery Żuławski", "date of birth", "22 December 1971"], ["Li Yang", "date of birth", "1959"]], "Polish-Russian War"),
    q("Are Blind Shaft and The Mask Of Fu Manchu from the same country?", "comparison",
      [["Blind Shaft", "country of origin", "China"], ["The Mask of Fu Manchu", "country of origin", "United States"]], "no"),
]


def test_chaines_et_sens():
    assert chaines(QUESTIONS[0]) == [("Polish-Russian War (Film)", ["director", "mother"])]
    assert chaines(QUESTIONS[1]) == [("Blind Shaft", ["publication date"]), ("The Mask Of Fu Manchu", ["publication date"])]
    assert chaines(QUESTIONS[3]) == [("Polish-Russian War", ["director", "date of birth"]), ("Blind Shaft", ["director", "date of birth"])]
    assert sens_de_la_question(QUESTIONS[1]["question"]) == "min"
    assert sens_de_la_question(QUESTIONS[3]["question"]) == "max"
    assert sens_de_la_question(QUESTIONS[4]["question"]) == "same"
    assert sens_de_la_question("Which film has more directors, A or B?") is None


def test_cinq_trajectoires():
    _, ex = base_et_executeur()
    t = [construire(ex, x) for x in QUESTIONS]
    # 1. la composée : trois requêtes, les résultats réels, la phrase du gabarit
    assert t[0]["issue"] == "juste"
    assert [a for a, _ in t[0]["appels"]][0] == "resolve Polish-Russian War (Film)"
    assert t[0]["appels"][1][0].startswith("follow #") and t[0]["appels"][1][0].endswith(" director")
    assert "Xawery Żuławski" in t[0]["appels"][1][1]
    assert t[0]["say"] == "The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek."
    assert t[0]["texte"].startswith("<user> Who is the mother") and t[0]["texte"].endswith("</say>")
    assert t[0]["texte"].count("<q>") == 3 and t[0]["texte"].count("<r>") == 3
    # 2. la comparaison de dates : deux chaînes puis compare ; 1932 < 2003, « first » prend le côté <
    assert t[1]["issue"] == "juste" and t[1]["appels"][-1][0].startswith("compare #")
    assert t[1]["say"].startswith("The Mask of Fu Manchu came out first:")
    # 3. le fait manquant : refus qui nomme ce qui manque, jamais « il n'en a pas »
    assert t[2]["issue"] == "manque" and t[2]["reponse"] is None
    assert "but I don't know" in t[2]["say"] and "Li Yang" in t[2]["say"]
    # 4. la comparaison par les réalisateurs : 1971 > 1959, « later » prend le côté >
    assert t[3]["issue"] == "juste" and t[3]["reponse"] == "Polish-Russian War"
    # 5. les pays : same → no
    assert t[4]["issue"] == "juste" and t[4]["say"].startswith("No:")
    assert any(a.startswith("same #") for a, _ in t[4]["appels"])
    # les résultats sont ceux de l'exécuteur, rejoués à l'identique
    from intellect.requetes import Session
    s = Session()
    for requete, resultat in t[0]["appels"]:
        assert ex.executer(requete, s).texte == resultat


def test_dialogue_a_deux_tours():
    """« Who directed Polish-Russian War (Film)? » puis « And who is the mother of the director? » : le second tour reprend le nœud du
    premier (un seul follow, sans resolve)."""
    from intellect.interaction_trajectoires import dialogue
    _, ex = base_et_executeur()
    d = dialogue(ex, QUESTIONS[0])
    assert [t["question"] for t in d["tours"]] == ["Who directed Polish-Russian War (Film)?", "And who is the mother of the director?"]
    assert d["issue"] == "juste" and d["tours"][1]["say"] == "Xawery Żuławski's mother is Małgorzata Braunek."
    second = d["texte"].split("<user> And who is the mother of the director? </user>")[1]
    assert "resolve" not in second and second.count("<q>") == 1
    assert dialogue(ex, QUESTIONS[1]) is None
