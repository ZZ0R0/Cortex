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


def _essai(i, lp, empreinte, ajoutes=(), filtre=True, changees=1):
    return {"i": i, "lp": lp, "décisions": 5, "empreinte": empreinte, "ajoutés": list(ajoutes), "retirés": [], "filtre": filtre,
            "lignes changées": changees}


def test_choix_entre_k_essais():
    ctx = {"message": "Increment version to 0.2.1", "essais": [
        _essai(0, -15.5, "a", ["'0.1.0'"]), _essai(2, -3.0, "b", ["'0.1'"]), _essai(3, -2.0, "c", filtre=False),
        _essai(6, -4.9, "d", ["'0.2.1'"]), _essai(7, -4.4, "e", ["'0.2.2'"])]}
    assert g8.tuteur_choix_essai(ctx, "ordre de tirage (filtre seul)")[0].valeur == 0
    assert g8.tuteur_choix_essai(ctx, "log-probabilité")[0].valeur == 2           # l'essai 3 est écarté par le filtre
    assert g8.tuteur_choix_essai(ctx, "mots du message ajoutés, puis log-probabilité")[0].valeur == 6
    assert 3 not in [o.valeur for o in g8.tuteur_choix_essai(ctx)]


def test_question_a_l_humain():
    t_vague = g8.traits_de_demande("Fix memory leak in cache", "def f():\n    return 1\n")
    t_precis = g8.traits_de_demande("Change version number to '1.0.3'", "setup(version='1.0.2')\n")
    assert t_precis["nombre"] and t_precis["verbe"] == "change" and not t_vague["nombre"]
    modele = g8.BayesNaif([(t_vague, "demander")] * 10 + [(t_precis, "agir")] * 10)
    assert g8.tuteur_question({"traits": t_vague}, modele)[0].valeur == "demander"
    assert g8.tuteur_question({"traits": t_precis}, modele)[0].valeur == "agir"
    comptes = {"*": {("texte", "littéral"): 5, ("nom", "nom"): 2}}
    assert g8.tuteur_valeur_a_demander({"traits": t_vague}, comptes)[0].valeur == ("texte", "littéral")


def test_test_d_abord_et_sous_taches():
    ctx = {"atteignants": {"tests/test_a.py::test_loin": 3, "tests/test_a.py::test_parente_proche": 1},
           "fonction": "autre_parente.parente", "tests des fichiers ciblés": ["tests/test_a.py::test_loin"]}
    assert g8.tuteur_test_d_abord(ctx, {}, "cran")[0].valeur == "tests/test_a.py::test_parente_proche"
    assert g8.tuteur_test_d_abord(ctx, {"tests/test_a.py::test_loin": 0.9, "tests/test_a.py::test_parente_proche": 0.0},
                                  "graphe + historique")[0].valeur == "tests/test_a.py::test_loin"
    monde = {"famille": "paramètre", "cible": 1, "appelants": [10, 11, 12], "fichiers des appelants": [5], "même nom": [1, 10, 11, 12, 99],
             "fichiers du projet": 3}
    assert [o.valeur for o in g8.tuteur_sous_taches({"monde": monde})] == [10, 11, 12]
    assert [o.valeur for o in g8.tuteur_sous_taches({"monde": monde, "déjà ouvertes": {10}})] == [11, 12]
    faute = {"famille": "faute", "examinables (cran)": {"7": 2, "8": 1}}
    assert [o.valeur for o in g8.tuteur_sous_taches({"monde": faute})] == [8, 7]


TEXTE_MUTE = '''def f(xs, n):
    total = 0
    for x in xs:
        if x <= n:
            total = total + 2
    return total
'''


def test_carnet_d_hypotheses():
    hyps = g8.hypotheses(TEXTE_MUTE, "f")
    assert ("comparaison", 4, "<") in hyps and ("constante", 5, "1") in hyps and ("constante", 2, "1") in hyps
    assert ("renvoi", 6, "x") in hyps
    sig = {"exception": "AssertionError", "forme": "assert N == N", "lignes": {"poc/x.py": [5]}}
    ctx = {"hypothèses": hyps, "signature": sig, "fichier": "poc/x.py"}
    options = g8.tuteur_carnet(ctx, None, "trace")
    assert options[0].valeur[1] == 5                       # la ligne citée par la trace d'abord
    reste = g8.tuteur_carnet(ctx, None, "trace", refutees=[options[0].valeur])
    assert options[0].valeur not in [o.valeur for o in reste] and len(reste) == len(options) - 1
    assert g8.hypothese_juste({"sorte": "constante", "ligne": 5, "ancien": "1", "nouveau": "2"}) == ("constante", 5, "1")
    assert g8.hypothese_juste({"sorte": "condition_niée", "ligne": 4, "ancien": "", "nouveau": "not"}) == ("condition_niée", 4,
                                                                                                          "retirer not")


def test_signature_d_erreur():
    trace = [{"test": "tests/test_a.py::test_b", "exception": "IndexError", "message": "list index out of range 3",
              "cadres": [{"fichier": "poc/a.py", "ligne": 216}], "point": {"fichier": "poc/a.py", "ligne": 216}}]
    sig = g8.signature_d_erreur(trace)
    assert sig["exception"] == "IndexError" and sig["forme"] == "list index out of range N" and sig["lignes"]["poc/a.py"] == [216]


def test_explorer_ou_agir():
    from tuteurs import Option
    pointue = {"options": [Option("a", 0.7, "x"), Option("b", 0.1, "x"), Option("c", 0.1, "x")]}
    plate = {"options": [Option(i, 0.02, "x") for i in range(50)]}
    assert g8.tuteur_explorer_ou_agir(pointue, (0.5, 0.3))[0].valeur == "agir"
    assert g8.tuteur_explorer_ou_agir(plate, (0.5, 0.3))[0].valeur == "demander"
    assert g8.decision_attendue(pointue["options"], "b") == "essayer 5"
    assert g8.decision_attendue(pointue["options"], "z") == "demander"


def test_lecon_tiree_d_une_reussite():
    cat = g8.Catalogue()
    ctx = {"signature": {"exception": "IndexError", "forme": "list index out of range"}, "fichier": "poc/a.py", "fonction": "f"}
    cat.apprendre(ctx, "constante")
    autre = {**ctx, "fonction": "g"}
    assert g8.tuteur_lecon(autre, cat)[0].valeur == "constante"            # la forme d'erreur sert d'une fonction à l'autre
    assert g8.tuteur_lecon(autre, cat, ("fonction",))[0].valeur == "constante"   # repli sur la fréquence


def test_a_noter():
    fenetre = ("TÂCHE\n  0 ajouter le paramètre « strict » (mot-clé seul, sans défaut) à #19818 fonction f\n"
               "NŒUD\n#19818 fonction f « def f(valeur) -> str: »\n  attributs : asynchrone=False\n")
    cands = g8.candidats_de_fenetre(fenetre)
    assert ("strict", "TÂCHE", "citation") in cands and ("False", "NŒUD", "attribut") in cands
    parts = {("*", "TÂCHE", "citation"): 0.9}
    assert g8.tuteur_a_noter({"candidats": cands}, parts)[0].valeur == "strict"
    pas = [{"action": "noter valeur_retenue #3 nom=strict valeur=False"}, {"action": "<op> créer $1 nom dans=#3 nom=strict </op>"}]
    assert g8.valeurs_a_noter(pas, 0) == {"strict"}


def test_invariants():
    import ast
    sorte = lambda s: g8.sorte_d_assertion(ast.parse(s).body[0].test)  # noqa: E731
    assert sorte("assert charger(sauver(x)) == x") == "aller-retour"
    assert sorte("assert sorted(r) == r") == "tri"
    assert sorte("assert len(r) == 3") == "longueur"
    assert sorte("assert est_date('1990')") == "booléen"
    assert sorte("assert f(2) == 1") == "valeur attendue"
    assert sorte("assert f(f(x)) == f(x)") == "idempotence"
    comptes = g8.ComptesDInvariants([({"retour": "bool", "premier mot": "est", "paramètres": 1}, {"booléen"})] * 6
                                    + [({"retour": "list", "premier mot": "lire", "paramètres": 1}, {"longueur"})] * 6)
    ctx = {"traits": {"retour": "bool", "premier mot": "est", "paramètres": 1}}
    assert g8.tuteur_invariants(ctx, comptes)[0].valeur == "booléen"


def test_relecteur():
    avant = g8.remarques("import os\nimport sys\n\ndef f(x=[]):\n    y = 1\n    print(sys.argv)\n    return x\n")
    sortes = {s for s, _ in avant}
    assert {"import inutilisé", "défaut mutable", "variable inutilisée", "print", "docstring absente"} <= sortes
    apres = g8.remarques("import sys\n\ndef f(x=[]):\n    y = 1\n    print(sys.argv)\n    return x\n")
    assert g8.sortes_soldees(avant, apres) == {"import inutilisé"}
    options = g8.tuteur_relecteur({"remarques": avant, "message": "Remove unused import"}, {"print": 0.3, "import inutilisé": 0.25},
                                  "comptes + message")
    assert options[0].valeur == "import inutilisé"
