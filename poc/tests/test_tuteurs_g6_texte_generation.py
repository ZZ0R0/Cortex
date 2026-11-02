"""Les tuteurs du groupe G6 (texte, génération et dialogue) sur de petits cas fabriqués : un test par tuteur."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tuteurs import g6_texte_generation as g  # noqa: E402

PAIRES = [
    {"entree": "<m> nom <f> Lothar Späth <r> place of birth <o> Sigmaringen", "sortie": "Lothar Späth was born in Sigmaringen."},
    {"entree": "<m> nom <f> Anna Berg <r> place of birth <o> Oslo", "sortie": "Anna Berg was born in Oslo."},
    {"entree": "<m> nom <f> Max Roth <r> place of birth <o> Bonn", "sortie": "Max Roth was born in Bonn."},
    {"entree": "<m> nom <f> The Plague <r> director <o> Ann Lee", "sortie": "The Plague is a film directed by Ann Lee."},
    {"entree": "<m> nom <f> Max Roth <r> occupation <o> painter <f> Max Roth <r> date of birth <o> 1901-05-02",
     "sortie": "Max Roth (2 May 1901) was a painter."},
    {"entree": "<m> nom <f> Ida Kurz <r> occupation <o> poet <f> Ida Kurz <r> date of birth <o> 1950",
     "sortie": "Ida Kurz (1950) was a poet."},
    {"entree": "<m> nom <f> Polish War <r> director <o> Xawery Zul <f> Xawery Zul <r> mother <o> Maria Braun",
     "sortie": "The director of Polish War is Xawery Zul, whose mother is Maria Braun."},
    {"entree": "<m> nom <f> Carl Ost <r> date of birth <o> 1935 <f> Carl Ost <r> date of death <o> 1991",
     "sortie": "Carl Ost was born in 1935 and died in 1991."},
    {"entree": "<m> nom <f> Eva Lind <r> date of birth <o> 1900 <f> Eva Lind <r> date of death <o> 1980",
     "sortie": "Eva Lind was born in 1900 and died in 1980."},
    {"entree": "<m> nom <f> Jon Dahl <r> date of birth <o> 1910 <f> Jon Dahl <r> date of death <o> 1970",
     "sortie": "Jon Dahl was born in 1910 and died in 1970."},
]
QUESTIONS = [
    {"question": "Are A and B both from the same country?", "answer": "no", "evidences": [["A", "country", "X"]]},
    {"question": "Are C and D both from the same country?", "answer": "yes", "evidences": [["C", "country", "X"]]},
    {"question": "Who is the mother of the director of film Z?", "answer": "Maria Braun",
     "evidences": [["Z", "director", "Xawery Zul"], ["Xawery Zul", "mother", "Maria Braun"]]},
    {"question": "Which film came out first, Blind Shaft or The Mask?", "answer": "The Mask", "evidences": []},
]
TRAJECTOIRES = [
    {"type": "compositional", "attendu": "Maria Braun", "appels": [["follow #1 mother", "#5 Maria Braun (3) person"]]},
    {"type": "compositional", "attendu": "Víctor Bó", "appels": [["follow #2 child", "#9 Insaciable (1) work"]]},
    {"type": "compositional", "attendu": "Paul", "appels": [["follow #3 child", "#7 Paul (2) person"]]},
    {"type": "compositional", "attendu": "Brooklyn", "appels": [["follow #4 place of birth", "none"]]},
]


def _tables():
    T = g.compter_phrases(PAIRES, elaguer=False)
    T["n_uni"] = sum(T["uni"].values())
    T["n_phrases"] = T["uni"].get(g.FIN, 1)
    T["formes_de_question"] = g.compter_formes_de_question(QUESTIONS)
    T.update(g.compter_issues(TRAJECTOIRES))
    return T


T = _tables()


def _premier(options):
    return max(options, key=lambda o: o.score).valeur


def test_faits_a_dire_date_avant_metier():
    restants = [("Una Fern", "occupation", "singer"), ("Una Fern", "date of birth", "1960")]
    assert _premier(g.tuteur_faits_a_dire({"restants": restants, "tables": T})) == ("Una Fern", "date of birth", "1960")


def test_gabarit_et_fragment_de_place_of_birth():
    gab = g.tuteur_gabarit_relation({"relation": "place of birth", "tables": T})
    assert gab[0].valeur == "{S} was born in {O} ."
    frag = g.tuteur_fragment_relation({"relation": "place of birth", "tables": T})
    assert frag[0].valeur == "was born in"


def test_mot_suivant_restreint_aux_faits():
    ctx = {"faits": [("Una Fern", "place of birth", "Riga")], "prefixe": ["Una", "Fern", "was", "born"], "tables": T}
    opts = g.tuteur_mot_suivant(ctx)
    valeurs = {o.valeur for o in opts}
    assert _premier(opts) == "in"
    assert "riga" in valeurs and "paris" not in valeurs and "1950" not in valeurs
    # au milieu d'un nom, le jeton suivant du nom passe devant (cas 26 dans le cas 8)
    ctx2 = {"faits": [("Una Fern", "place of birth", "New Riga")], "prefixe": ["Una", "Fern", "was", "born", "in", "New"], "tables": T}
    assert _premier(g.tuteur_mot_suivant(ctx2)) == "riga"


def test_accord_selon_le_fait_de_sexe():
    assert _premier(g.tuteur_accord({"mot": "actor", "sexe": "féminin"})) == "actress"
    assert _premier(g.tuteur_accord({"mot": "sister", "sexe": None})) == "sibling"


def test_clarification_quand_les_reponses_different():
    ctx = {"candidats": [(8698, "My Cousin from Warsaw", [(8818, "Carl Boese", 3)]),
                         (8677, "My Cousin from Warsaw (film)", [(8679, "Carmine Gallone", 3)])]}
    opts = g.tuteur_clarification(ctx)
    assert {o.valeur for o in opts} == {8698, 8677} and ctx["demander"]
    ctx_meme = {"candidats": [(1, "A", [(5, "X", 2)]), (2, "A", [(5, "X", 1)])]}
    g.tuteur_clarification(ctx_meme)
    assert not ctx_meme["demander"]
    assert "Carl Boese" in g.question_de_clarification(ctx["candidats"], "director")


def test_refus_sur_une_valeur_de_mauvaise_nature():
    vals = [(9, "Insaciable", 1, "work")]
    assert _premier(g.tuteur_refus({"valeurs": vals, "relation": "child", "tables": T})) == ("refuser", "child")
    assert _premier(g.tuteur_refus({"valeurs": [], "relation": "child", "tables": T}))[0] == "refuser"
    assert _premier(g.tuteur_refus({"valeurs": [(5, "Maria Braun", 3, "person")], "relation": "mother", "tables": T})) == ("répondre", 5)


def test_acte_de_dialogue_et_correction():
    vals = [(238, "Pakistan", 2, "country"), (1207, "Australia", 2, "country")]
    assert _premier(g.tuteur_acte_dialogue({"valeurs": vals, "relation": "country of citizenship", "tables": T})) == "demander"
    assert _premier(g.tuteur_acte_dialogue({"valeurs": [], "relation": "child", "tables": T})) == "refuser"
    corr = g.tuteur_acte_dialogue({"valeurs": vals, "relation": "country", "correction": True, "dite": 238})
    assert [o.valeur for o in corr] == [1207]


def test_langue_nom_propre_et_mot_commun():
    assert [o.valeur for o in g.tuteur_langue({"texte": "Christopher Nolan", "nom_propre": True, "langue": "fr"})] == ["Christopher Nolan"]
    assert _premier(g.tuteur_langue({"texte": "actor", "langue": "fr", "formes": {"en": "actor", "fr": "acteur"}})) == "acteur"


def test_connecteur_d_une_chaine():
    ctx = {"avant": ("Polish War", "director", "Xawery Zul"), "apres": ("Xawery Zul", "mother", "Maria Braun"), "tables": T}
    assert _premier(g.tuteur_connecteur(ctx)) == ", whose"
    ctx2 = {"avant": ("Carl Ost", "date of birth", "1935"), "apres": ("Carl Ost", "date of death", "1991"), "tables": T}
    assert _premier(g.tuteur_connecteur(ctx2)) == "and"


def test_forme_de_reponse():
    assert _premier(g.tuteur_forme_reponse({"question": "Are E and F both from the same country?", "tables": T})) == "oui/non"
    assert _premier(g.tuteur_forme_reponse({"question": "Who is the mother of the director of film Q?", "tables": T})) == "personne"


def test_comparaison_fermee_par_les_faits():
    ctx = {"question": "Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", "noms": ["Blind Shaft", "The Mask Of Fu Manchu"],
           "faits": [("Blind Shaft", "publication date", "2003"), ("The Mask of Fu Manchu", "publication date", "1932")]}
    assert _premier(g.tuteur_comparaison_fermee(ctx)) == "The Mask Of Fu Manchu"


def test_ellipse_par_le_nom_de_tete():
    entites = [{"id": 367, "relation": None, "nature": "work", "sorte": "film"},
               {"id": 108, "relation": "director", "nature": "person", "sorte": None}]
    assert _premier(g.tuteur_ellipse({"question": "And who is the mother of the director?", "entites": entites})) == 108
    assert _premier(g.tuteur_ellipse({"question": "And when was the film released?", "entites": entites})) == 367


def test_nom_propre_copie_ou_reduction_sure():
    opts = g.tuteur_nom_propre({"valeur": "1937-11-16", "classe": "date", "tables": T})
    assert _premier(opts) == "16 November 1937"
    opts = g.tuteur_nom_propre({"valeur": "The Underground Man (novel)", "classe": "objet", "tables": T})
    valeurs = [o.valeur for o in opts]
    assert valeurs[0] == "The Underground Man (novel)" and "The Underground Man" in valeurs
    assert all("Man" in v for v in valeurs)


def test_coherence_en_penalite_garde_la_valeur_plus_bas():
    # (Tebrau River, country, Malaysia), (Malaysia, contains…, Johor) : après « … a river in », Johor n'est relié à rien d'écrit
    faits = [("Tebrau River", "country", "Malaysia"), ("Malaysia", "contains the administrative territorial entity", "Johor"),
             ("Tebrau River", "instance of", "river")]
    base = {"faits": faits, "prefixe": ["Tebrau", "River", "is", "a", "river", "in"], "tables": T}
    sans = {o.valeur: o.score for o in g.tuteur_mot_suivant({**base, "pénalité_cohérence": 1.0})}
    avec = {o.valeur: o.score for o in g.tuteur_mot_suivant({**base, "pénalité_cohérence": 0.1})}
    dur = {o.valeur for o in g.tuteur_mot_suivant({**base, "cohérent": True})}
    assert "johor" in avec and "johor" not in dur                     # la pénalité garde Johor dans la liste, le filtre dur l'ôte
    assert abs(avec["johor"] - 0.1 * sans["johor"]) < 1e-12           # son score est multiplié par le facteur
    assert avec["malaysia"] == sans["malaysia"]                        # une valeur reliée n'est pas touchée


def test_lire_entree_et_resultat():
    e = g.lire_entree("<q> Who? <a> X <m> nom <f> A <r> director <o> X")
    assert e["question"] == "Who?" and e["reponse"] == "X" and e["faits"] == [("A", "director", "X")]
    assert g.lire_resultat("#238 Pakistan (2) country ; #1207 Australia (2) country") == [(238, "Pakistan", 2, "country"),
                                                                                            (1207, "Australia", 2, "country")]
    assert g.lire_resultat("none") == []
