"""Les tuteurs du groupe G5 (texte, lecture et cohérence des faits) sur de petits cas fabriqués, sans base takalaya.

Le lecteur fabriqué (`LecteurFabrique`) remplace la base : des dictionnaires pour la nature, le genre, les dates, les pays et les valeurs
de chaque relation.
"""

from __future__ import annotations

from tuteurs import Exemple, couverture
from tuteurs import g5_texte_lecture as g5

# ids : 1 le sujet S ; 10, 11 des personnes ; 20, 21 des lieux ; 30, 31, 32 des dates ; 40 un article
NOMS = {1: "s", 10: "henry smith", 11: "anne smith", 12: "henry smith 2nd earl", 13: "paul smith", 20: "vienna", 21: "paris",
        30: "date{valeur: 14500000}", 31: "date{valeur: 15200000}", 32: "date{valeur: 14000000}", 40: "Article de S", 41: "Autre article"}


class LecteurFabrique(g5.Lecteur):
    def __init__(self, natures=None, genres=None, annees=None, pays=None, valeurs=None, nies=()):
        self.natures, self.genres, self.annees = natures or {}, genres or {}, annees or {}
        self._pays, self._valeurs, self.nies = pays or {}, valeurs or {}, set(nies)

    def nature(self, n):
        return "date" if n in self.annees else self.natures.get(n)

    def genre(self, n):
        return self.genres.get(n)

    def est_date(self, n):
        return n in self.annees

    def annee(self, n):
        return self.annees.get(n)

    def precision_date(self, n):
        return 1 if n in self.annees else 0

    def pays(self, n):
        return set(self._pays.get(n, ()))

    def valeurs(self, sujets, relation):
        sortie = []
        for s in sujets:
            sortie += self._valeurs.get((s, relation), [])
        return sortie

    def nom(self, n):
        return NOMS.get(n, str(n))

    def nom_de_document(self, n):
        return NOMS.get(n, "")

    def nie(self, ev):
        return ev in self.nies

    def meme_chose(self, a, b):
        from mesures.banc_extracteur import meme_nom_a_peu_pres
        return a == b or (a not in self.annees and b not in self.annees and meme_nom_a_peu_pres(self.nom(a), self.nom(b)))


def ctx(lecteur, relation, valeurs, **autres):
    return {"lecteur": lecteur, "relation": relation, "sujets": [1],
            "valeurs": [{"id": i, "compte": n, "evenements": e} for i, n, e in valeurs], **autres}


def premiere(options):
    return sorted(options, key=lambda o: -o.score)[0].valeur


def test_types_retire_une_mere_pour_un_pere_et_une_personne_pour_un_lieu():
    lec = LecteurFabrique(natures={10: "person", 11: "person", 20: "place"}, genres={10: "m", 11: "f"})
    options = g5.tuteur_types(ctx(lec, "father", [(11, 3, []), (10, 1, [])]))
    assert [o.valeur for o in options] == [10]
    options = g5.tuteur_types(ctx(lec, "place of birth", [(10, 2, []), (20, 1, [])]))
    assert [o.valeur for o in options] == [20]


def test_dates_marque_une_mort_avant_la_naissance_s_il_reste_une_autre_valeur():
    lec = LecteurFabrique(annees={30: 1450, 31: 1520, 32: 1400}, valeurs={(1, "date of birth"): [(30, 2)]})
    # la mort en 1400 (comptée 3) contredit la naissance en 1450 ; 1520 reste : 1520 d'abord
    assert premiere(g5.tuteur_dates(ctx(lec, "date of death", [(32, 3, []), (31, 1, [])]))) == 31
    # seule valeur : on ne marque pas (c'est peut-être la naissance qui est fausse), on signale
    seule = ctx(lec, "date of death", [(32, 3, [])])
    assert min(o.score for o in g5.tuteur_dates(seule)) >= 1
    assert g5.contradictions_sans_alternative(seule) == ["mort 1400 avant la naissance 1450"]


def test_dates_de_parente_marque_un_pere_ne_apres_l_enfant():
    lec = LecteurFabrique(annees={30: 1450, 31: 1520, 32: 1400},
                          valeurs={(1, "date of birth"): [(30, 1)], (10, "date of birth"): [(31, 1)], (13, "date of birth"): [(32, 1)]})
    assert premiere(g5.tuteur_dates(ctx(lec, "father", [(10, 2, []), (13, 1, [])]))) == 13


def test_lieux_prefere_le_lieu_du_pays_des_autres_faits():
    lec = LecteurFabrique(pays={20: {"austria"}, 21: {"france"}}, valeurs={(1, "place of birth"): [(20, 1)]})
    assert premiere(g5.tuteur_lieux(ctx(lec, "place of death", [(21, 1, []), (20, 1, [])]))) == 20


def test_unicite_additionne_les_graphies_et_signale_le_conflit():
    lec = LecteurFabrique()
    c = ctx(lec, "father", [(13, 2, []), (10, 1, []), (12, 1, [])])
    options = sorted(g5.tuteur_unicite(c), key=lambda o: -o.score)
    assert options[0].valeur == (10, 12) and options[0].score > 1.9
    assert g5.conflit(c)


def test_inverses_donne_le_frere_par_les_enfants_du_pere():
    lec = LecteurFabrique(valeurs={(1, "father"): [(10, 1)], (10, "child"): [(1, 1), (13, 1)]})
    options = g5.tuteur_inverses(ctx(lec, "sibling", []))
    assert [o.valeur for o in options] == [13]


def test_negation_retire_une_valeur_lue_seulement_dans_une_phrase_niee():
    lec = LecteurFabrique(nies={100})
    c = ctx(lec, "spouse", [(10, 1, [{"id": 100, "compte": 1, "provenance": []}]), (11, 1, [{"id": 101, "compte": 1, "provenance": []}])])
    assert [o.valeur for o in g5.tuteur_negation(c)] == [11]


def test_sources_prefere_la_valeur_de_l_article_du_sujet():
    lec = LecteurFabrique()
    c = ctx(lec, "father", [(10, 1, [{"id": 100, "compte": 1, "provenance": [41]}]), (13, 1, [{"id": 101, "compte": 1, "provenance": [40]}])],
            titres_propres=["Article de S"])
    assert premiere(g5.tuteur_sources(c)) == 13
    assert g5.desaccord(c)


def test_coherence_combinee_cumule_types_et_source():
    lec = LecteurFabrique(natures={10: "person", 13: "person", 20: "place"}, genres={11: "f"})
    c = ctx(lec, "father", [(20, 5, []), (11, 4, []), (10, 1, [{"id": 100, "compte": 1, "provenance": [41]}]),
                            (13, 1, [{"id": 101, "compte": 1, "provenance": [40]}])], titres_propres=["Article de S"])
    options = g5.tuteur_coherence(c)
    assert premiere(options) == (13,)
    assert all(20 not in o.valeur and 11 not in o.valeur for o in options)


def test_relation_question_par_les_mots():
    b = g5.Bayes()
    for _ in range(5):
        b.ajouter("director", g5.mots_de_question("Who is the director of film Blind Shaft?"))
        b.ajouter("mother", g5.mots_de_question("Who is the mother of Henry Smith?"))
    options = g5.tuteur_relation_question({"question": "Who directed the film Fame? Who is the director of Fame?", "bayes": b})
    assert premiere(options) == "director"
    ex = [Exemple({"question": "Who is the mother of Anne?", "bayes": b}, "mother")]
    assert couverture(g5.tuteur_relation_question, ex)["couverture"]["1"] == 1.0


def test_relation_paire_restreinte_par_les_natures_et_la_place_de_la_date():
    assert g5.relations_permises("person", "date", ["director", "date of birth", "date of death", "father"]) == ["date of birth", "date of death"]
    assert "date:2/2" in g5.traits_de_paire("Ernest I ( 20 October 1496 – 12 June 1516 ) was a prince", "Ernest I", "12 June 1516")
    b = g5.Bayes()
    for _ in range(5):
        b.ajouter("date of birth", g5.traits_de_paire("X ( 1 May 1900 – 2 June 1950 ) was a writer", "X", "1 May 1900"))
        b.ajouter("date of death", g5.traits_de_paire("X ( 1 May 1900 – 2 June 1950 ) was a writer", "X", "2 June 1950"))
        b.ajouter("director", g5.traits_de_paire("F is a film directed by Y", "F", "Y"))
    c = {"bayes": b, "phrase": "Z ( 3 March 1800 – 4 April 1870 ) was a poet", "sujet": "Z", "objet": "4 April 1870",
         "nature_sujet": "person", "nature_objet": "date"}
    options = g5.tuteur_relation_paire(c)
    assert premiere(options) == "date of death" and {o.valeur for o in options} <= {"date of birth", "date of death"}


def test_format_de_date_et_style_du_document():
    assert g5.format_de_date("born 12 June 1516 in Dessau", 1516) == "J Mois AAAA"
    assert g5.format_de_date("released on June 12, 1980", 1980) == "Mois J, AAAA"
    assert g5.format_de_date("a 2003 film", 2003) == "AAAA"
    assert g5.style_du_document(["He ( May 3, 1931 – June 12, 1980 ) was", "He was born in 1931."]) == "Mois J, AAAA"
    comptes = {"date of birth|Mois J, AAAA": {"Mois J, AAAA": 30, "J Mois AAAA": 2}, "date of birth|": {"J Mois AAAA": 50, "Mois J, AAAA": 40, "AAAA": 5}}
    assert premiere(g5.tuteur_format_date({"comptes": comptes, "relation": "date of birth", "style": "Mois J, AAAA", "precision": 3})) == "Mois J, AAAA"
    assert [o.valeur for o in g5.tuteur_format_date({"comptes": comptes, "relation": "date of birth", "style": None, "precision": 1})] == ["AAAA"]


def test_pronom_genre_et_sujet_d_abord():
    lec = LecteurFabrique(natures={10: "person", 11: "person"}, genres={1: "f", 10: "m", 11: "f"})
    c = {"lecteur": lec, "pronom": "She", "titre_id": 1, "mentions": [(0, 5, "Henry Smith", 10), (1, 0, "Anne Smith", 11)]}
    assert premiere(g5.tuteur_pronom(c)) == 1
    assert 10 not in {o.valeur for o in g5.tuteur_pronom(c)}
    assert premiere(g5.tuteur_pronom({**c, "sujet_d_abord": False})) == 11


def test_meme_nom_prend_l_antecedent_du_document():
    c = {"mention": "Boritzer", "titre": "Etan Boritzer", "titre_id": 1, "mentions": [], "globaux": [99]}
    assert premiere(g5.tuteur_meme_nom(c)) == 1
    assert premiere(g5.tuteur_meme_nom({**c, "titre_id": None})) == 99


def test_mention_prefere_l_article_qui_partage_des_voisins_avec_le_paragraphe():
    c = {"candidats": [5, 6, 7], "voisins": {5: {100}, 6: {200, 300}, 7: {400}}, "entites_paragraphe": {300},
         "articles": {6, 7}, "formes_partagees": {5}, "poids": {5: 50, 6: 3, 7: 9}}
    assert premiere(g5.tuteur_mention(c)) == 6
    assert premiere(g5.tuteur_mention_temoin(c)) == 5


def test_polarite():
    assert premiere(g5.tuteur_polarite({"phrase": "He never married and was succeeded by his brother.", "declencheur": "married"})) == "négatif"
    assert premiere(g5.tuteur_polarite({"phrase": "He died single without issue.", "declencheur": "died"})) == "positif"
    assert premiere(g5.tuteur_polarite({"phrase": "Never Too Late is a 1935 American crime film directed by Bernard B. Ray.",
                                        "declencheur": "directed"})) == "positif"
