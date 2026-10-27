"""Vérifie le point d'entrée de l'interface générative (`intellect/interface_generative.py`) sans les modèles : les valeurs à la façon
de takalaya, la graphie retrouvée, les traces de compose en faits, le refus, le choix de la première phrase vérifiée du faisceau, et le
repli au gabarit quand aucune ne passe."""
from __future__ import annotations

from intellect import interface_generative as G
from intellect import interface_questions as Q
from intellect import interface_verifier as V


def setup_module(_):
    Q._GENTILES_CONNUS = set()
    V._GENTILES = {"vers_gentiles": {}, "vers_pays": {}}


def test_valeurs_et_graphie():
    assert G.valeur_normalisee(20030000.0) == "2003" and G.valeur_normalisee(15160612.0) == "1516-06-12"
    assert G.valeur_normalisee("1932-00-00") == "1932" and G.valeur_normalisee(None) == "?"
    assert G.graphie("ernest i prince of anhalt dessau", ["He was the son of Ernest I, Prince of Anhalt-Dessau."]) == \
        "Ernest I, Prince of Anhalt-Dessau"
    assert G.question_indirecte_du_texte("When did John V, Prince Of Anhalt-Zerbst's father die?") == \
        "when John V, Prince Of Anhalt-Zerbst's father died"


def test_trace_en_faits():
    trace = {"question": "Who is the mother of the director of film Polish-Russian War (Film)?", "reponse": "małgorzata braunek",
             "sauts": [{"saut": "entite", "texte": "polish-russian war (film)"}, {"saut": "director", "resultat": "xawery żuławski"},
                       {"saut": "mother", "resultat": "małgorzata braunek"}]}
    textes = ["Polish-Russian War (film)", "He is the son of actress Małgorzata Braunek.", "Xawery Żuławski (born 1971)"]
    faits, reponse = G.faits_de_trace(trace, textes)
    assert faits == [("Polish-Russian War", "director", "Xawery Żuławski"), ("Xawery Żuławski", "mother", "Małgorzata Braunek")]
    assert reponse == "Małgorzata Braunek"
    vide = {"question": "When did X's father die?", "reponse": None,
            "sauts": [{"saut": "entite", "texte": "x"}, {"saut": "father", "resultat": None}, {"saut": "mort", "resultat": None}]}
    assert G.faits_de_trace(vide, [])[0] == [("X", "father", "?"), ("?", "date of death", "?")]


class FauxModele:
    def __init__(self, phrases):
        self.phrases = phrases

    def ecrire(self, entrees, largeur=5):
        return [list(self.phrases) for _ in entrees]


def test_premiere_verifiee_puis_gabarit(monkeypatch):
    faits = [("Ruth", "instance of", "impact crater"), ("Ruth", "located on astronomical body", "Venus")]
    monkeypatch.setattr(G, "_VERIFICATEUR", V.Verificateur(lecteur=None))
    monkeypatch.setattr(G, "_MODELE", FauxModele(["Ruth is an impact crater on Mars.", "Ruth is an impact crater on Venus."]))
    r = G.mettre_en_phrases([{"faits": faits}])[0]
    assert (r["phrase"], r["verifiee"], r["source"], r["rang"]) == ("Ruth is an impact crater on Venus.", True, "modele", 1)
    monkeypatch.setattr(G, "_MODELE", FauxModele(["Ruth is a crater on Mars."]))
    r = G.mettre_en_phrases([{"faits": faits}])[0]
    assert r["source"] == "gabarit" and "Mars" not in r["phrase"]
    phrase, verifiee = G.mettre_en_phrase("Who is X's father?", [])
    assert phrase == "I don't know who X's father is."


def test_marche_en_faits():
    ligne = {"marche": "el extraño viaje —patient→agent(direct)→ fernando fernán gómez —→naissance→→ 1921-08-28 ▪ ‖ love in pawn "
                       "—patient→agent(direct)→ charles saunders —→naissance→→ 1904-04-08 ▪ ⇒ entite_1 ⇒ « El extraño viaje »",
             "reponse": "El extraño viaje"}
    faits, reponse = G.faits_du_marcheur(ligne, ["El extraño viaje", "Fernando Fernán Gómez"])
    assert faits[:2] == [("El extraño viaje", "director", "Fernando Fernán Gómez"), ("Fernando Fernán Gómez", "date of birth", "1921-08-28")]
    assert faits[2][1] == "director" and reponse == "El extraño viaje"


def test_refus_sans_fait_grammatical():
    # (v2) les formes des questions de 2Wiki, dont la tournure fautive « Where was X died? »
    attendu = {
        "Where was the director of film Zorbek died?": "where the director of film Zorbek died",
        "Where was the place of burial of John Stafford, 1St Earl Of Wiltshire's father?":
            "where John Stafford, 1St Earl Of Wiltshire's father is buried",
        "Which album was released first, Pandora'S Piñata or Rat Farm?": "which album was released first, Pandora'S Piñata or Rat Farm",
        "Who is older, Eliseo Salugta or Serjius?": "who is older, Eliseo Salugta or Serjius",
        "Are the directors of both films When Lovers Part and Ladies In Distress from the same country?":
            "whether the directors of both films When Lovers Part and Ladies In Distress are from the same country",
        "Did the movies A and B, originate from the same country?": "whether the movies A and B originated from the same country",
        "Where did the performer of song War Pain go to prison?": "where the performer of song War Pain went to prison",
        "What nationality is the director of film X?": "what nationality the director of film X is",
        "Which film whose director is younger, A or B?": "which film has the director who is younger, A or B",
        "Who was born first out of Bora Öztürk and Stanislaw Więciorek?": "who was born first out of Bora Öztürk and Stanislaw Więciorek",
    }
    for q, i in attendu.items():
        assert G.question_indirecte_du_texte(q) == i, q


def test_desaccord_de_conclusion(monkeypatch):
    # (v2) compose répond « yes » mais ses faits donnent deux pays : la phrase dit « No », le désaccord est rendu
    monkeypatch.setattr(G, "_VERIFICATEUR", V.Verificateur(lecteur=None))
    monkeypatch.setattr(G, "_MODELE", FauxModele(["Yes: A is from France and B is from Italy."]))
    r = G.mettre_en_phrases([{"question": "Are A and B from the same country?", "faits": [("A", "country", "France"),
                                                                                          ("B", "country", "Italy")], "reponse": "yes"}])[0]
    assert r["desaccord"] == {"reponse_du_repondeur": "yes", "reponse_des_faits": "no"}
    assert r["phrase"].startswith("No:") and r["source"] == "gabarit"


def test_role_brut_au_gabarit(monkeypatch):
    # (v2) un rôle de takalaya n'est pas une relation : le modèle le traduirait (« citizen of »), seul le gabarit le dit tel quel
    monkeypatch.setattr(G, "_VERIFICATEUR", V.Verificateur(lecteur=None))
    monkeypatch.setattr(G, "_MODELE", FauxModele(["Richard L. Bare is a citizen of Turlock, California."]))
    r = G.mettre_en_phrases([{"faits": [("Richard L. Bare", "agent→lieu(bear)", "Turlock, California")]}])[0]
    assert r["source"] == "gabarit" and "citizen" not in r["phrase"]
    assert G.relation_brute("~closest~") and not G.relation_brute("place of birth")
