"""Les tuteurs du groupe G5b (suite de G5) sur de petits cas fabriqués, sans base takalaya ni Wikidata.

Le lecteur fabriqué est celui des tests de G5 (`LecteurFabrique` : des dictionnaires pour la nature, le genre, les dates, les valeurs).
"""

from __future__ import annotations

from test_tuteurs_g5_texte_lecture import LecteurFabrique, ctx

from tuteurs import Exemple, couverture
from tuteurs import g5b_texte_lecture_suite as g5b


def premiere(options):
    return sorted(options, key=lambda o: -o.score)[0].valeur


# ── 1. le classeur par saut ──

def test_suite_de_relations_suit_les_sauts_par_le_type_ou_par_les_noms():
    composition = [["Polish-Russian War", "director", "Xawery Żuławski"], ["Xawery Żuławski", "mother", "Małgorzata Braunek"]]
    assert g5b.suite_de_relations(composition, "compositional") == ("director", "mother")
    assert g5b.suite_de_relations(composition) == ("director", "mother")
    vecu = [["A", "date of birth", "1568"], ["A", "date of death", "1640"], ["B", "date of birth", "1936"], ["B", "date of death", "1979"]]
    assert g5b.suite_de_relations(vecu, "comparison") == ("date of birth", "date of death")
    # « Julia Crawford » (objet) et « Julia Crawford Ivers » (sujet) : le type de la question donne les sauts, pas les noms
    pont = [["F1", "director", "T. V. Chandran"], ["F2", "director", "Julia Crawford"], ["T. V. Chandran", "date of birth", "1950"],
            ["Julia Crawford Ivers", "date of birth", "1869"]]
    assert g5b.suite_de_relations(pont, "bridge_comparison") == ("director", "date of birth")


def _modele():
    m = g5b.ModeleSauts()
    for _ in range(5):
        m.ajouter("Who is the mother of the director of film Alpha?", ("director", "mother"))
        m.ajouter("When did the director of film Beta die?", ("director", "date of death"))
        m.ajouter("Who is the paternal grandfather of Gamma?", ("father", "father"))
        m.ajouter("Who is the father of Delta?", ("father",))
        m.ajouter("Who was born first, Epsilon or Zeta?", ("date of birth",))
    return m


def test_le_saut_depend_de_la_relation_precedente_et_de_son_numero():
    m = _modele()
    q = "Who is the mother of the director of film Omega?"
    assert premiere(g5b.tuteur_relation_saut({"question": q, "precedente": g5b.DEBUT, "modele": m, "rang": 0})) == "director"
    assert premiere(g5b.tuteur_relation_saut({"question": q, "precedente": "director", "modele": m, "rang": 1})) == "mother"
    assert premiere(g5b.tuteur_relation_saut({"question": q, "precedente": "mother", "modele": m, "rang": 2})) == g5b.FIN
    # « paternal grandfather » : father au saut 1, encore father au saut 2, puis fin
    q2 = "Who is the paternal grandfather of Omega?"
    assert premiere(g5b.tuteur_relation_saut({"question": q2, "precedente": "father", "modele": m, "rang": 1})) == "father"
    assert premiere(g5b.tuteur_relation_saut({"question": q2, "precedente": "father", "modele": m, "rang": 2})) == g5b.FIN


def test_la_suite_complete_par_le_faisceau_bat_le_temoin_naif():
    m = _modele()
    exemples = [Exemple({"question": "Who is the mother of the director of film Omega?", "modele": m}, ("director", "mother")),
                Exemple({"question": "Who is the paternal grandfather of Omega?", "modele": m}, ("father", "father")),
                Exemple({"question": "Who was born first, Omega or Psi?", "modele": m}, ("date of birth",))]
    assert couverture(g5b.tuteur_suite_relations, exemples)["couverture"]["1"] == 1.0
    assert couverture(g5b.temoin_suite_frequence, exemples)["couverture"]["1"] < 1.0


# ── 2. faut-il vérifier ce fait ? ──

def test_signaux_conflit_inverse_et_date_contredite():
    # S (id 1) né en 1450 ; père lu : henry smith (10, né en 1460, compte 1) et paul smith (13, né en 1420, compte 1) ;
    # la mère de S (11) a pour conjoint paul smith : l'inverse ne confirme pas la tête la plus petite (10)…
    lec = LecteurFabrique(annees={30: 1450, 31: 1460, 32: 1420},
                          valeurs={(1, "date of birth"): [(30, 1)], (10, "date of birth"): [(31, 1)], (13, "date of birth"): [(32, 1)],
                                   (1, "mother"): [(11, 1)], (11, "spouse"): [(13, 1)]})
    c = ctx(lec, "father", [(10, 1, []), (13, 1, [])])
    s = g5b.signaux_de_verification(c)
    assert s["conflit"] is True and s["égalité"] is True
    assert s["inverse"] == "confirmée"            # paul smith, l'une des deux têtes, est le conjoint de la mère
    assert s["date"] == "contredite"              # henry smith, né en 1460, ne peut pas être le père d'un enfant né en 1450
    # la politique, en alerte, prend la valeur confirmée par l'inverse
    assert g5b.lecture_avec_politique(c, alerte=True) == [13]
    assert sorted(g5b.lecture_avec_politique(c, alerte=False)) == [10, 13]


def test_tuteur_de_verification_lit_la_table_reglee():
    table = g5b.regler_table([("conflit=1|inverse=autre|date=-", True)] * 6 + [("conflit=1|inverse=autre|date=-", False)] * 4
                             + [("conflit=-|inverse=-|date=-", False)] * 90, m=0.0)
    lec = LecteurFabrique()
    seul = ctx(lec, "director", [(10, 3, [])], table=table)
    assert premiere(g5b.tuteur_verification(seul)) == "accepter"
    douteux = {"table": table, "signaux": {"conflit": True, "inverse": "autre", "date": None, "égalité": False}}
    options = {o.valeur: o.score for o in g5b.tuteur_verification(douteux)}
    assert abs(options["vérifier"] - 0.6) < 1e-9


# ── 3. les lieux homonymes ──

def _candidats():
    return [{"q": 5715, "titre": "Memphis, Egypt", "faits": 80, "pays": ["egypt"], "regions": ["giza governorate"]},
            {"q": 16563, "titre": "Memphis, Tennessee", "faits": 300, "pays": ["united states"], "regions": ["tennessee", "shelby county"]}]


def test_lieu_homonyme_le_pays_du_contexte_depasse_l_anciennete():
    ctx_us = {"candidats": _candidats(), "contexte": {"united states": 6}}
    assert premiere(g5b.tuteur_lieu_homonyme(ctx_us)) == 16563
    assert premiere(g5b.temoin_lieu_anciennete(ctx_us)) == 5715
    assert premiere(g5b.tuteur_lieu_homonyme({"candidats": _candidats(), "contexte": {}})) == 5715
    assert g5b.forme_normalisee("Paris, Texas") == "paris texas"
    assert g5b.noms_d_un_englobant("Lamar County, Texas") == {"lamar county texas", "lamar county"}
