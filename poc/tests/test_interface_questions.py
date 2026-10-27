"""Vérifie les gabarits de réponse de l'interface générative (`intellect/interface_questions.py`) : la chaîne en une phrase, la
décision d'une comparaison, le refus qui nomme ce qui manque."""
from __future__ import annotations

from intellect import interface_questions as Q

CHAINE = [("Polish-Russian War", "director", "Xawery Żuławski"), ("Xawery Żuławski", "mother", "Małgorzata Braunek")]


def setup_module(_):
    Q._GENTILES_CONNUS = {"american", "norwegian", "new zealand"}
    Q._PAYS_CONNUS.update({"new zealand", "norway"})


def test_chaine_composee():
    phrase = Q.phrase_de_reponse("Who is the mother of the director of film Polish-Russian War (Film)?", "Małgorzata Braunek", CHAINE,
                                 "compositional")
    assert phrase == "The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek."


def test_refus():
    partiel = [CHAINE[0], ("Xawery Żuławski", "mother", Q.INCONNU)]
    assert Q.refus(partiel) == "The director of Polish-Russian War is Xawery Żuławski, but I don't know who Xawery Żuławski's mother is."
    rien = [("Polish-Russian War", "director", Q.INCONNU), (Q.INCONNU, "mother", Q.INCONNU)]
    assert Q.refus(rien) == "I don't know who the mother of the director of Polish-Russian War is."


def test_comparaison_et_dates():
    faits = [("Blind Shaft", "publication date", "2003"), ("The Mask of Fu Manchu", "publication date", "1932")]
    phrase = Q.phrase_de_reponse("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", "The Mask Of Fu Manchu", faits,
                                 "comparison")
    assert phrase == ("The Mask of Fu Manchu came out first: Blind Shaft was released in 2003 and The Mask of Fu Manchu was released "
                      "in 1932.")
    assert Q.date_en_anglais("1516-06-12") == "12 June 1516" and Q.date_avec_preposition("1980-06") == "in June 1980"
    assert Q.date_iso_de_texte("November 7, 1959") == "1959-11-07"


def test_gentile_et_derivee():
    assert Q.gabarit("country of citizenship", "prop", "John Mellencamp", "American") == "John Mellencamp is American"
    assert Q.gabarit("country of citizenship", "prop", "Alan Vest", "New Zealand") == "Alan Vest is a citizen of New Zealand"
    assert Q.relation_derivee("Who is Charles Bretagne Marie De La Trémoille's paternal grandfather?") == "paternal grandfather"
    assert Q.relation_derivee("Who is the mother of the director of film X?") is None


def test_preuves_remises_en_chaine():
    q = {"evidences": [["Free Willy", "director", "Simon Wincer"], ["Midnight (1939 film)", "director", "Mitchell Leisen"],
                       ["Simon Wincer", "date of birth", "June 1943"], ["Mitchell Leisen", "date of birth", "October 6, 1898"]]}
    assert Q.faits_de_preuves(q) == [("Free Willy", "director", "Simon Wincer"), ("Simon Wincer", "date of birth", "1943-06"),
                                     ("Midnight", "director", "Mitchell Leisen"), ("Mitchell Leisen", "date of birth", "1898-10-06")]
