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


def test_conclusion_des_faits():
    # (v2, 27 octobre 2026) la conclusion d'une comparaison tirée des seuls faits donnés
    from intellect.interface_questions import bouts_de_chaine, conclusion_des_faits
    faits = [("Ladies' Man", "director", "Lothar Mendes"), ("Lothar Mendes", "country of citizenship", "Germany"),
             ("The Darling of the Rich", "director", "John G. Adolfi"), ("John G. Adolfi", "country of citizenship", "United States")]
    assert bouts_de_chaine(faits) == [("Ladies' Man", "Germany"), ("The Darling of the Rich", "United States")]
    assert conclusion_des_faits("Are director of film Ladies' Man and director of film The Darling Of The Rich both from the same "
                                "country?", faits) == "no"
    assert conclusion_des_faits("Are A and B from the same country?", [("A", "country", "France"), ("B", "country", "French")]) == "yes"
    dates = [("Brooks Orpik", "date of birth", "1980-09-26"), ("Tian Tao", "date of birth", "1994-04-08")]
    assert conclusion_des_faits("Who is older, Brooks Orpik or Tian Tao?", dates) == "Brooks Orpik"
    assert conclusion_des_faits("Who is younger, Brooks Orpik or Tian Tao?", dates) == "Tian Tao"
    assert conclusion_des_faits("Who lived longer, Brooks Orpik or Tian Tao?", dates) is None
    assert conclusion_des_faits("Which film came out first, A or B?", [("A", "publication date", "1948"),
                                                                        ("B", "publication date", "1948-05")]) is None


def test_conclusion_seulement_sur_des_pays():
    # (v2) une chaîne qui ne finit pas sur un pays ne se compare pas (« Stuart Sender » au bout d'un saut director, un rôle de takalaya)
    from intellect.interface_questions import conclusion_des_faits
    assert conclusion_des_faits("Are both movies, Prisoner Of Paradise and Bridge To Terabithia, from the same country?",
                                [("Prisoner of Paradise", "director", "Stuart Sender"), ("Bridge to Terabithia", "country", "Canada")]) is None
    assert conclusion_des_faits("Are Moredun Creek and Tuggeranong Creek both located in the same country?",
                                [["Moredun Creek", "closest", "Claro River"], ["Claro River", "country", "Brazil"],
                                 ["Tuggeranong Creek", "patient→lieu(locate)", "district"]]) is None


def test_gabarit_des_relations_en_of():
    from intellect.interface_questions import rendre_chaine
    assert rendre_chaine([("Magnolia, Arkansas", "capital of", "Columbia County, Arkansas")]) == \
        "Magnolia, Arkansas is the capital of Columbia County, Arkansas"


def test_decision_sans_le_type():
    from intellect.interface_questions import phrase_de_reponse
    assert phrase_de_reponse("Which film was released more recently, Chandipriya or Jade Goddess Of Mercy?", "Jade Goddess of Mercy",
                             [("Chandipriya", "publication date", "1980"), ("Jade Goddess of Mercy", "publication date", "2003")]) == \
        "Jade Goddess of Mercy was released more recently: Chandipriya was released in 1980 and Jade Goddess of Mercy was released in 2003."
