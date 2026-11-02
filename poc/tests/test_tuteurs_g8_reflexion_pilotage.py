"""Tests des tuteurs du groupe G8 (réflexion, pilotage et regard sur soi) : un petit cas fabriqué par tuteur."""

from tuteurs import Exemple, couverture
from tuteurs import g8_reflexion_pilotage as g8


def _traj(famille, sortes_actions, reussie=True, source="solveur", split="train", ident="t"):
    pas = [[g8.sorte_normalisee(None, a), a, r, 0] for a, r in sortes_actions]
    return {"source": source, "id": ident, "famille": famille, "split": split, "réussie": reussie, "pas": len(pas),
            "borne": len(pas) >= g8.BORNE_DE_PAS, "pas_résumés": pas}


REPARATION = [("lancer_tests", "échec : contrôle : échec — 1 sur 1 échouent encore"), ("lire #5", "ok : erreur_de_test"),
              ("noter hypothèse #3 fonction_fautive=f", "ok"), ("lire #3 corps#1", "ok : renvoi"),
              ("noter valeur_retenue #9 texte=1", "ok"), ("<op> copier $1 #9 texte=1 </op>", "ok : $1 = #2164260865"),
              ("<op> remplacer #9 $1 </op>", "ok"),
              ("lancer_tests", "ok : contrôle : ok — les 1 tests qui échouaient passent ; aucun autre cassé"),
              ("essayer", "ok"), ("rendre fait", "ok : tâche rendue : fait")]


def test_sorte_normalisee_et_plan():
    assert g8.sorte_normalisee("op", "<op> copier $1 #9 texte=1 </op>") == "op:copier"
    assert g8.sorte_normalisee("noter", "noter valeur_retenue #9 texte=1") == "noter:valeur_retenue"
    assert g8.compresser(["lire", "lire", "op:copier", "lire"]) == ("lire", "op:copier", "lire")
    comptes = g8.ComptesDePlan([_traj("réparation", REPARATION)] * 3, ordre=3)
    options = g8.tuteur_plan({"famille": "réparation", "précédentes": ["lancer_tests", "lire"]}, comptes)
    assert options[0].valeur == "noter:hypothèse"
    entier = g8.tuteur_plan_entier({"famille": "réparation"}, comptes)
    assert entier[0].valeur[0] == "lancer_tests" and entier[0].valeur[-1] == "rendre fait"


def test_essais_et_classes():
    pas = _traj("réparation", REPARATION)["pas_résumés"]
    essais = g8.essais_de(pas)
    assert len(essais) == 2 and essais[0]["écritures"] == () and len(essais[1]["écritures"]) == 2
    assert g8.classe_de_retour("échec : contrôle : échec — 2 sur 2 échouent encore") == "échec, tous encore"
    assert g8.classe_de_retour("échec : contrôle : échec — 1 sur 2 échouent encore") == "échec, certains"
    assert g8.classe_de_retour("ok : contrôle : ok") == "ok"


def test_budget_arrete_les_essais_repetes():
    essai_rate = [("<op> copier $1 #9 texte=3 </op>", "ok"), ("lancer_tests", "échec : contrôle : échec — 1 sur 1 échouent encore"),
                  ("rembobiner", "ok")]
    ratee = _traj("réparation", essai_rate * 20, reussie=False, source="P5", ident="r")
    reussie = _traj("réparation", REPARATION * 3, reussie=True, source="P5", ident="s")
    signaux = g8.SignauxDeTrajectoire(g8.ComptesDePlan([_traj("réparation", REPARATION)], ordre=3))
    s = signaux.a(ratee, 50)
    assert s["répétés"] >= 2 and s["échecs"] >= 2
    points = g8.points_de_controle([ratee] * 30 + [reussie] * 30, signaux)
    comptes = g8.ComptesDeBudget([(x, ok) for x, ok, _ in points])
    assert g8.tuteur_budget(s, comptes)[0].valeur == "arrêter"
    assert g8.tuteur_budget(signaux.a(reussie, 25), comptes)[0].valeur == "continuer"


def test_verification_avant_de_rendre():
    juste = g8.etat_avant_de_rendre(_traj("réparation", REPARATION)["pas_résumés"][:-1])
    assert g8.tuteur_verification({"famille": "réparation", **juste})[0].valeur == "rendre fait"
    sans_test = REPARATION[:7] + [("essayer", "ok")]
    faux = g8.etat_avant_de_rendre(_traj("réparation", sans_test)["pas_résumés"])
    assert g8.tuteur_verification({"famille": "réparation", **faux})[0].valeur == "lancer_tests"
    assert g8.tuteur_verification({"famille": "réparation", **faux}, "toujours rendre (témoin)")[0].valeur == "rendre fait"


def test_prediction_repetition():
    r = _traj("réparation", REPARATION[:7] + [("lancer_tests", "échec : contrôle : échec — 1 sur 1 échouent encore"),
                                              ("rembobiner", "ok")] + REPARATION[5:7]
              + [("lancer_tests", "échec : contrôle : échec — 1 sur 1 échouent encore")])
    ctx = g8.contextes_de_test(r)
    assert ctx[0][0]["premier"] and ctx[-1][0]["déjà testé"] == "échec, tous encore"
    assert ctx[1][0]["écrit une valeur notée"]
    comptes = g8.ComptesDePrediction(ctx * 10, minimum=1)
    assert g8.tuteur_prediction(ctx[-1][0], comptes)[0].valeur == "échec, tous encore"
    mesure = couverture(lambda c: g8.tuteur_prediction(c, comptes), [Exemple(c, k) for c, k in ctx])
    assert mesure["couverture"]["5"] == 1.0


def test_confiance_par_sorte():
    assert g8.sorte_de_decision('<op> copier $1 #41216 opérateurs#1="==" </op>') == "copier opérateurs"
    assert g8.sorte_de_decision("<op> créer $1 nom dans=#7 nom=m </op>") == "créer nom"
    assert g8.sorte_de_decision("<op> lier #19818 paramètre#2 $2 </op>") == "lier paramètre"
    bonne = _traj("paramètre", [("<op> créer $1 paramètre dans=#3 </op>", "ok"), ("lancer_tests", "ok : contrôle : ok")])
    mauvaise = _traj("réparation", [("<op> copier $1 #9 texte=3 </op>", "ok"), ("lancer_tests", "échec : 1 sur 1 échouent encore")])
    taux = g8.TauxParSorte([bonne] * 40 + [mauvaise] * 40)
    assert g8.tuteur_confiance({"famille": "paramètre", "sorte": "créer paramètre"}, taux)[0].valeur == "agir"
    assert g8.tuteur_confiance({"famille": "réparation", "sorte": "copier texte"}, taux)[0].valeur == "vérifier"
