"""Vérifie le banc de l'extracteur (mesures/banc_extracteur.py) et le journal de la chaîne (mesures/tableau.py) sur une base minuscule."""
from __future__ import annotations

import json

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures import tableau
from mesures.banc_extracteur import (Banc, classer_questions_sans_chemin, lisible, meme_nom_a_peu_pres, mesurer, phrase_contient,
                                     phrase_porteuse, titres_apparentes, variantes_nom)

PHRASES = ["James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer.",
           "Tangled Destinies is a 1932 American film directed by Frank R. Strayer."]
TITRES = ["James Searle Dawley", "Tangled Destinies"]


def base_minuscule():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for titre, mots in zip(TITRES, analyser(PHRASES)):
        ing.document(mots, titre)
    return t


def question_type() -> dict:
    """Une question de 2Wiki inventée : les deux paragraphes ingérés, plus une phrase (le mariage) que la base n'a PAS lue."""
    return {"question": "Who is the spouse of the director of film Tangled Destinies?", "type": "compositional", "answer": "Mary Smith",
            "context": [["James Searle Dawley", [PHRASES[0], "He married Mary Smith in 1900."]], ["Tangled Destinies", [PHRASES[1]]]],
            "evidences": [["Tangled Destinies", "director", "Frank R. Strayer"],
                          ["James Searle Dawley", "date of birth", "May 13, 1877"],
                          ["James Searle Dawley", "date of death", "March 31, 1949"],
                          ["Tangled Destinies", "publication date", "1932"],
                          ["James Searle Dawley", "spouse", "Mary Smith"],
                          ["James Searle Dawley", "place of burial", "Hollywood"]]}


def test_alignement_avec_la_phrase():
    q = question_type()
    assert variantes_nom("Charles Saunders (director)")[0] == "charles saunders" and "saunders" in variantes_nom("Charles Saunders (director)")
    assert "ernest i" in variantes_nom("Ernest I, Prince of Anhalt-Dessau")
    assert phrase_contient("he died on 20 march 1995 in paris.", "March 20, 1995")
    assert phrase_contient("the film came out in 1995-03.", "March 1995")
    assert not phrase_contient("he died on 20 april 1995.", "March 20, 1995")
    titre, phrase, mode = phrase_porteuse(q, "James Searle Dawley", "Mary Smith")
    assert (titre, mode) == ("James Searle Dawley", "article du sujet, sujet implicite") and "Mary Smith" in phrase
    titre, phrase, mode = phrase_porteuse(q, "Tangled Destinies", "Frank R. Strayer")
    assert mode == "article du sujet, sujet nommé"
    assert phrase_porteuse(q, "James Searle Dawley", "Hollywood") == ("", "", "")
    # « Y is the father of S » dans l'article de Y
    q2 = {"context": [["Ernest I", ["He was the father of John V, Prince of Anhalt-Zerbst."]]]}
    assert phrase_porteuse(q2, "John V, Prince of Anhalt-Zerbst", "Ernest I")[2] == "article de l'objet"


def test_graphies_du_meme_nom():
    assert meme_nom_a_peu_pres("John Stuart", "john stuart lord mount stuart")
    assert meme_nom_a_peu_pres("Theoderic the Great", "theoderic the great king of the ostrogoths")
    assert not meme_nom_a_peu_pres("H. Lawrence", "katherine mansfield")
    assert not meme_nom_a_peu_pres("Stuart", "john stuart lord mount stuart")       # un seul mot : trop ambigu
    assert meme_nom_a_peu_pres("Wunna", "maung wunna")
    q = {"context": [["John Stuart, Lord Mount Stuart", []], ["Blind Shaft", []]]}
    assert titres_apparentes("John Stuart", q) == ["John Stuart, Lord Mount Stuart"]


def test_verdicts_sur_une_base_minuscule():
    t = base_minuscule()
    q = question_type()
    banc = Banc(t)
    verdicts = {(s, r): banc.verdict(q, s, r, o) for s, r, o in q["evidences"]}
    assert verdicts[("Tangled Destinies", "director")]["verdict"] == "écrit juste"
    assert verdicts[("Tangled Destinies", "director")]["base"] == ["direct{agent: frank r. strayer, patient: tangled destinies}"]
    assert verdicts[("James Searle Dawley", "date of birth")]["verdict"] == "écrit juste"
    assert verdicts[("James Searle Dawley", "date of birth")]["precision"] == "exact"
    faux = verdicts[("James Searle Dawley", "date of death")]
    assert faux["verdict"] == "écrit faux" and faux["base"] == ["james searle dawley →mort→ date{valeur: 19490330}"]
    assert verdicts[("Tangled Destinies", "publication date")]["verdict"] == "écrit juste"
    non_ecrit = verdicts[("James Searle Dawley", "spouse")]
    assert non_ecrit["verdict"] == "non écrit" and "Mary Smith" in non_ecrit["phrase"] and non_ecrit["lecture"] == "article du sujet, sujet implicite"
    assert verdicts[("James Searle Dawley", "place of burial")]["verdict"] == "absent des paragraphes"
    # la date imprécise : « 1949 » pour le 30 mars 1949 compte juste, à part
    assert banc.verdict(q, "James Searle Dawley", "date of death", "1949")["precision"] == "imprécis"
    rapport = mesurer(t, [q], banc)
    assert rapport["faits"] == 6 and rapport["verdicts"] == {"écrit juste": 3, "écrit faux": 1, "non écrit": 1, "absent des paragraphes": 1}
    assert rapport["par_relation"]["director"]["écrit juste"] == 1 and rapport["exemples"]["spouse"]["non écrit"][0]["sujet"] == "James Searle Dawley"
    texte = lisible({**rapport, "base": "minuscule"})
    assert "spouse" in texte and "Mary Smith" in texte


def test_questions_sans_chemin(tmp_path):
    from intellect.marcheur import au_test
    t = base_minuscule()
    q = question_type()
    # trois questions du test (au_test vrai), chacune avec une démo nulle : tout juste / un fait non écrit / un fait absent des paragraphes
    textes = []
    n = 0
    while len(textes) < 3:
        texte = f"Question numéro {n} ?"
        if au_test(texte):
            textes.append(texte)
        n += 1
    questions = [{**q, "question": textes[0], "evidences": q["evidences"][:2]},
                 {**q, "question": textes[1], "evidences": q["evidences"][:1] + [q["evidences"][4]]},
                 {**q, "question": textes[2], "evidences": [q["evidences"][5]]}]
    demos = tmp_path / "demos.jsonl"
    demos.write_text("".join(json.dumps({"question": x["question"], "type": "compositional", "demos": [None]}) + "\n" for x in questions)
                     + json.dumps({"question": "Pas du test ?" if not au_test("Pas du test ?") else "Pas du test non plus ?", "type": "x", "demos": [None]}) + "\n",
                     encoding="utf-8")
    r = classer_questions_sans_chemin(t, questions, demos, Banc(t))
    assert r["sans_chemin"] == 3 and r["questions_test"] == 3
    assert r["classes"] == {"tous écrits juste, même graphie": 1, "extracteur : un fait non écrit": 1, "plafond du jeu : un fait absent des paragraphes": 1}
    assert r["part_plafond_du_jeu"] == round(1 / 3, 4) and r["part_extracteur"] == round(1 / 3, 4)


def test_journal_de_la_chaine(tmp_path):
    couverture = tmp_path / "c.json"
    couverture.write_text(json.dumps({"couverture_triplets": 0.764, "triplets": 31120,
                                      "par_relation": {"director": {"total": 100, "couverts": 80}, "editor": {"total": 2, "couverts": 1}}}), encoding="utf-8")
    compose = tmp_path / "compose.jsonl"
    compose.write_text(json.dumps({"juste": True}) + "\n" + json.dumps({"juste": False}) + "\n" + json.dumps({"juste": True}) + "\n", encoding="utf-8")
    banc = tmp_path / "banc.json"
    banc.write_text(json.dumps({"faits": 6, "taux": {"écrit juste": 0.5, "écrit faux": 0.1667, "non écrit": 0.1667, "absent des paragraphes": 0.1667},
                                "par_relation": {"director": {"total": 1, "écrit juste": 1}}}), encoding="utf-8")
    marcheur = tmp_path / "m.json"
    marcheur.write_text(json.dumps({"test": {"questions": 2474, "marcheur": 0.4818, "fondees": 0.3763, "borne": 0.6285, "precision_repondu": 0.4967,
                                             "refus": 74, "refus_justifies": 74}, "editabilite": {"total": 100, "suivent": 93}}), encoding="utf-8")
    journal = tmp_path / "journal.jsonl"
    ligne = tableau.ligne_du_jour("minuscule", couverture, compose, banc, marcheur, note="test")
    tableau.ajouter_ligne(ligne, journal)
    tableau.ajouter_ligne(tableau.ligne_du_jour("minuscule", banc=banc), journal)
    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines()]
    assert len(lignes) == 2 and lignes[0]["commit"] and lignes[0]["base"] == "minuscule"
    assert lignes[0]["couverture"] == {"totale": 0.764, "triplets": 31120, "par_relation": {"director": 0.8}}
    assert lignes[0]["compose"] == {"questions": 3, "justes": 2, "fausses": 1, "taux": 0.6667}
    assert lignes[0]["banc"]["ecrit_juste"] == 0.5 and lignes[0]["banc"]["par_relation"] == {"director": 1.0}
    assert lignes[0]["marcheur"]["exact"] == 0.4818 and lignes[0]["marcheur"]["editabilite"] == "93/100"
    assert lignes[1]["couverture"] is None and lignes[1]["marcheur"] is None
    table = tableau.afficher(journal)
    assert "76.4%" in table and "93/100" in table and "66.7%" in table and table.count("minuscule") == 2
    assert tableau.afficher(tmp_path / "absent.jsonl").startswith("(aucun journal")


def test_corrections_de_l_audit():
    """Les cinq corrections du 26 octobre 2026 (audit_banc.py) : numéros, graphies de l'objet, porteur spécifique, phrase par la relation."""
    from mesures.banc_extracteur import numeros_differents, objet_apparente, sujet_specifique
    assert numeros_differents("Frederick II", "frederick iii of sicily") and not numeros_differents("Frederick II", "frederick ii of meissen")
    assert not meme_nom_a_peu_pres("Frederick II", "frederick iii of sicily")
    assert objet_apparente("Lwów", "lwów lviv") and objet_apparente("Abel", "king abel denmark")
    assert objet_apparente("Prince Arthur, Duke of Connaught and Strathearn", "arthur")
    assert not objet_apparente("Catherine de' Medici", "anne of brittany")
    assert not sujet_specifique("William II, Duke of Jülich", "william")
    assert not sujet_specifique("The Original Latin Kings of Comedy", "the original kings of comedy")
    assert sujet_specifique("John Stuart", "john stuart lord mount stuart")
    q = {"context": [["George Compton", ["On 26 November 1761 he married Frances, the widow of George Compton, 4th Earl of Northampton.",
                                         "Compton was the second son of George Compton, 4th Earl of Northampton."]]]}
    _, phrase, _ = phrase_porteuse(q, "George Compton", "George Compton, 4th Earl of Northampton", "father")
    assert phrase.startswith("Compton was the second son")


def test_alias_sans_chaine_de_lieu_a_chaine_de_lieu():
    """« paris france →alias→ paris ←alias← paris texas » : les deux villes ne sont pas la même chose (corrigé le 26 octobre 2026)."""
    from mesures.couverture import Chemins
    t = takalaya.Takalaya("en", **FAMILLES)
    alias = t.role("alias")
    for source in ("paris france", "paris texas"):
        t.accumulate(t.intern(source), alias, t.intern("paris"), 1)
    c = Chemins(t, 50)
    nom = lambda ids: {t.name(i) for i in ids}  # noqa: E731
    assert nom(c.gratuits(t.id("paris france"))) == {"paris france", "paris"}
    assert nom(c.gratuits(t.id("paris"))) == {"paris", "paris france", "paris texas"}


def test_annee_seule_sous_mille():
    from mesures.banc_extracteur import date_de_preuve, variantes_date
    assert date_de_preuve("37") is None and date_de_preuve("37", annee_seule=True) == "d:0037-00-00"
    assert date_de_preuve("888", annee_seule=True) == "d:0888-00-00" and date_de_preuve("Paris", annee_seule=True) is None
    assert variantes_date("888", annee_seule=True) == ("0888", 0)
    assert phrase_contient("he was born in 888 in aachen.", "888", annee_seule=True)


def test_lecture_stricte():
    """La valeur la plus comptée est-elle la bonne ? (le verdict strict du 26 octobre 2026)"""
    from mesures.banc_extracteur import lecture_stricte
    bonne = lambda c: "exact" if c in (1, 4) else ""  # noqa: E731   1 et 4 : deux graphies de la bonne valeur
    assert lecture_stricte([(1, "", 0, True, 3), (2, "", 0, True, 1)], bonne) == {"strict": "juste et lu", "valeurs": 2, "fausses": 1}
    assert lecture_stricte([(1, "", 0, True, 1), (2, "", 0, True, 3)], bonne)["strict"] == "juste non lu"
    assert lecture_stricte([(1, "", 0, True, 2), (2, "", 0, True, 2)], bonne)["strict"] == "juste ambigu"
    assert lecture_stricte([(1, "", 0, True, 2), (4, "", 0, True, 2)], bonne)["strict"] == "juste et lu"      # égalité entre deux bonnes
    assert lecture_stricte([(1, "", 0, False, 1), (3, "", 0, False, 5)], bonne)["strict"] == "juste et lu"    # un rôle non strict ne compte pas
    q = question_type()
    v = Banc(base_minuscule()).verdict(q, "Tangled Destinies", "director", "Frank R. Strayer")
    assert v["verdict"] == "écrit juste" and v["strict"] == "juste et lu" and v["valeurs"] == 1
