"""Vérifie les entités de départ sans le contexte (intellect/depart.py) : le découpage par la casse sur les phrases de 2Wiki (possessif,
parenthèse, apostrophes, comparaisons, questions oui/non), le découpage par la base et la combinaison sur une base minuscule, et l'accord
avec la méthode par titres du marcheur."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from intellect.depart import (MOTS_OUTILS, decouper_par_la_base, decouper_par_la_casse, decouper_par_spacy, entites_de_la_question,
                              ids_de, mesurer)
from intellect.marcheur import Depart
from mesures.couverture import Resolveur

DOCS = [("Polish-Russian War (film)", "Polish-Russian War is a 2009 Polish film directed by Xawery Żuławski."),
        ("Xawery Żuławski", "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. "
                            "He is the son of Andrzej Żuławski and Małgorzata Braunek."),
        ("Blind Shaft", "Blind Shaft is a 2003 Chinese film directed by Li Yang."),
        ("The Mask of Fu Manchu", "The Mask of Fu Manchu is a 1932 American film directed by Charles Brabin.")]


def base_minuscule():
    """Quatre articles ingérés comme le corpus : deux films et un réalisateur, plus un titre à mots-outils (« The Mask of Fu Manchu »)."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for (titre, _), mots in zip(DOCS, analyser([texte for _, texte in DOCS])):
        ing.document(mots, titre)
    return t


def test_decoupage_par_la_casse():
    """Les suites en casse de titre : une entité, deux dans une comparaison, le possessif « 's » qui ferme, la parenthèse qui reste, les
    apostrophes dans un titre, la virgule d'un titre de noble, la virgule du gabarit qui tombe."""
    assert decouper_par_la_casse("Who is the mother of the director of film Polish-Russian War (Film)?") == ["Polish-Russian War (Film)"]
    assert decouper_par_la_casse("Which film came out first, Aanaval Mothiram or Heroes Of The Street?") == ["Aanaval Mothiram", "Heroes Of The Street"]
    assert decouper_par_la_casse("Who is Blanche Of Portugal (1259–1321)'s paternal grandmother?") == ["Blanche Of Portugal (1259–1321)"]
    assert decouper_par_la_casse("Where did Coulson Wallop's father study?") == ["Coulson Wallop"]
    assert decouper_par_la_casse("When did Lothair Ii's mother die?") == ["Lothair Ii"]
    assert decouper_par_la_casse("Are Marufabad and Nasamkhrali both located in the same country?") == ["Marufabad", "Nasamkhrali"]
    assert decouper_par_la_casse("Do both films Interview With A Hitman and The Last Coupon have the directors from the same country?") == \
        ["Interview With A Hitman", "The Last Coupon"]
    assert decouper_par_la_casse("Which film was released first, Adam'S Rib or The Daltons' Women?") == ["Adam'S Rib", "The Daltons' Women"]
    assert decouper_par_la_casse("Did the movies The Bounty (1984 Film) and Rock 'N' Roll Revue, originate from the same country?") == \
        ["The Bounty (1984 Film)", "Rock 'N' Roll Revue"]
    assert decouper_par_la_casse("Who is the paternal grandfather of Siemowit Iii, Duke Of Masovia?") == ["Siemowit Iii, Duke Of Masovia"]
    assert decouper_par_la_casse("Which film came out first, 3 Dots or Dying God?") == ["3 Dots", "Dying God"]
    assert decouper_par_la_casse("Who is the child of Mutnofret?") == ["Mutnofret"]
    # un signe seul dans un titre, un mot qui commence par un signe, une lettre sans casse en tête, un mot entre apostrophes
    assert decouper_par_la_casse("Which film whose director is younger, Ingrid – Die Geschichte Eines Fotomodells or South Of Rio?") == \
        ["Ingrid – Die Geschichte Eines Fotomodells", "South Of Rio"]
    assert decouper_par_la_casse("Who is the father of the director of film Plunkett & Macleane?") == ["Plunkett & Macleane"]
    assert decouper_par_la_casse("Which film whose director is younger, Vadakakku Oru Hridayam or The $1,000,000 Reward?") == \
        ["Vadakakku Oru Hridayam", "The $1,000,000 Reward"]
    assert decouper_par_la_casse("Which film came out first, Poznań '56 or Dying God?") == ["Poznań '56", "Dying God"]
    assert decouper_par_la_casse("Who is Halaevalu MataʻAho ʻAhomeʻE's mother-in-law?") == ["Halaevalu MataʻAho ʻAhomeʻE"]
    assert decouper_par_la_casse("Which film has the director died earlier, Hôtel Du Nord or Down In 'Arkansaw'?") == ["Hôtel Du Nord", "Down In 'Arkansaw'"]
    assert decouper_par_la_casse("Which film has the director who died later, Elle Boit Pas, Mais... Elle Cause ! or The Very Eye Of Night?") == \
        ["Elle Boit Pas, Mais... Elle Cause !", "The Very Eye Of Night"]
    assert decouper_par_la_casse("who directed polish-russian war?") == []     # sans casse de titre : rien, la combinaison passe à spaCy


def test_decoupage_par_la_base_et_combinaison():
    """Sur la base minuscule : la plus longue fenêtre qui est une notion (« the mask of fu manchu », pas « mask » ni « film ») ; la
    combinaison rend les mêmes ids que la méthode par titres du marcheur ; une question en minuscules passe par spaCy ou la base."""
    t = base_minuscule()
    assert "film" in MOTS_OUTILS and t.id("film") is not None
    assert decouper_par_la_base("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", t) == ["Blind Shaft", "The Mask Of Fu Manchu"]
    assert decouper_par_la_base("Who is the mother of the director of film Polish-Russian War (Film)?", t) == ["Polish-Russian War (Film)"]
    assert decouper_par_spacy("Who is the mother of the director of film Blind Shaft?") == ["blind shaft"]

    r = Resolveur(t, souple=False)
    q1 = "Who is the mother of the director of film Polish-Russian War (Film)?"
    q2 = "Which film came out first, Blind Shaft or The Mask Of Fu Manchu?"
    assert entites_de_la_question(q1, t, r) == [("Polish-Russian War (Film)", t.id("polish russian war"))]
    assert entites_de_la_question(q2, t, r) == [("Blind Shaft", t.id("blind shaft")), ("The Mask Of Fu Manchu", t.id("the mask of fu manchu"))]
    d = Depart(t)
    assert ids_de(entites_de_la_question(q2, t, r)) == ids_de(d.entites(q2, [("Blind Shaft", []), ("The Mask of Fu Manchu", []), ("Charles Brabin", [])]))
    # une question écrite à la main, sans casse de titre : la base (les fenêtres) ou spaCy la retrouvent
    assert ids_de(entites_de_la_question("who directed blind shaft?", t, r)) == (t.id("blind shaft"),)
    # une entité absente de la base reste, avec None, comme dans Depart
    assert entites_de_la_question("Who directed Heroes Of The Street?", t, r) == [("Heroes Of The Street", None)]


def test_mesure_sur_un_jeu_minuscule():
    """La mesure contre la méthode par titres : deux questions d'accord, une en désaccord (un titre de contexte qui n'est pas dans la
    question mais dont le nom est un mot de la question : « The Child »)."""
    t = base_minuscule()
    jeu = [{"type": "compositional", "question": "Who is the mother of the director of film Polish-Russian War (Film)?",
            "context": [["Polish-Russian War (film)", []], ["Xawery Żuławski", []]]},
           {"type": "comparison", "question": "Which film came out first, Blind Shaft or The Mask Of Fu Manchu?",
            "context": [["Blind Shaft", []], ["The Mask of Fu Manchu", []]]},
           {"type": "compositional", "question": "Who is the child of the director of film Blind Shaft?",
            "context": [["Blind Shaft", []], ["Film", []]]}]
    rapport = mesurer(jeu, t, "combinee")
    assert rapport["total"] == 3 and rapport["exact"] == round(2 / 3, 4)
    assert rapport["par_type"]["comparison"]["exact"] == 1.0
    assert rapport["desaccords"][0]["titres_seuls"] == ["Film"] and rapport["manquant"] == round(1 / 3, 4)
