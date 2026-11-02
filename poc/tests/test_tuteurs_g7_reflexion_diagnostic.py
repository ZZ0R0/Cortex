"""Tests des tuteurs G7 (réflexion, diagnostic) sur de petits cas fabriqués : un test par tuteur."""

from __future__ import annotations

import ast

from tuteurs import Option
from tuteurs import g7_reflexion_diagnostic as G

TEXTE = '''def borne(n, plafond):
    total = 0
    k = n
    ok = n > 0 and plafond > 0
    if n < plafond:
        total = n + 1
    return total
'''


def _tache(sorte, exception, message, fonction="borne", comparaison=None, cadres=None, ancien="<", nouveau="<=", actions=None):
    """Une tâche de réparation fabriquée (ce que `Comptes` lit)."""
    return {"id": f"réparation:poc/pkg/calc.py:{fonction}:{sorte}:{exception}:{message}", "famille": "réparation",
            "fichier": "poc/pkg/calc.py", "fonction": fonction, "split": "train",
            "mutation": {"sorte": sorte, "ligne": 4, "début": 0, "ancien": ancien, "nouveau": nouveau, "rang": 1, "nom": "x"},
            "trace": [{"exception": exception, "message": message, "comparaison": comparaison,
                       "cadres": cadres or [{"fichier": "poc/tests/test_calc.py", "ligne": 5, "fonction": "test_borne"}]}],
            "retours": ["échec : … pytest : échec — 1 tests cassés (…)"],
            "actions": actions or ["lancer_tests", "lire #1", "noter hypothèse #2 fonction_fautive=borne", "<op> copier $1 #3 </op>",
                                   "<op> remplacer #3 $1 </op>", "lancer_tests", "essayer", "rendre fait"]}


def _comptes():
    taches = ([_tache("argument_supprimé", "TypeError", "f() missing 1 required positional argument: 'x'")] * 8
              + [_tache("comparaison", "AssertionError", "assert 3 == 4", comparaison={"op": "==", "gauche": "3", "droite": "4"},
                        ancien="<=", nouveau="<")] * 5
              + [_tache("booléen", "AssertionError", "assert 3 == 4", comparaison={"op": "==", "gauche": "3", "droite": "4"},
                        ancien="and", nouveau="or")] * 2
              + [_tache("constante", "AssertionError", "assert 3 == 4", ancien="1", nouveau="2",
                        comparaison={"op": "==", "gauche": "3", "droite": "4"})] * 2)
    return G.Comptes(taches)


def _contexte(texte=TEXTE, trace=None, test="tests/test_calc.py::test_borne"):
    d = G.definition_de_la_fonction(texte, "borne")
    t = _tache("comparaison", "AssertionError", "assert 3 == 4", comparaison={"op": "==", "gauche": "3", "droite": "4"})
    if trace is not None:
        t["trace"] = trace
    hyps = G.hypotheses_de(texte, d)
    return {"id": "x", "fichier": "poc/pkg/calc.py", "fonction": "borne", "texte": texte, "definition": d, "hypotheses": hyps,
            "signature": G.signature_d_erreur(t), "trace": t["trace"], "test": test, "comptes": _comptes(),
            "lignes": sorted({c.ligne for c in hyps})}


def test_hypotheses_et_appliquer():
    d = G.definition_de_la_fonction(TEXTE, "borne")
    hyps = G.hypotheses_de(TEXTE, d)
    sortes = {c.sorte for c in hyps}
    assert {"comparaison", "booléen", "constante", "renvoi", "condition_niée"} <= sortes
    comp = next(c for c in hyps if c.sorte == "comparaison" and c.appel == "<")
    assert comp.valeur == "<=" and comp.ligne == 5
    assert "n <= plafond" in G.appliquer(TEXTE, d, comp)
    neg = next(c for c in hyps if c.sorte == "condition_niée")
    assert "if not n < plafond" in G.appliquer(TEXTE, d, neg)
    ren = next(c for c in hyps if c.sorte == "renvoi" and c.valeur == "k")
    assert "return k" in G.appliquer(TEXTE, d, ren)
    assert G.noms_morts(d) == {"k", "ok"}


def test_tuteur_sorte_par_signature():
    ctx = _contexte()
    liste = G.tuteur_sorte_par_signature(ctx)
    assert liste[0].valeur == "comparaison"
    assert all(o.valeur != "argument_supprimé" for o in liste)        # la fonction n'a aucun appel : sorte retirée
    prior = G.tuteur_sorte_par_signature({**ctx, "variante": "prior", "hypotheses": ctx["hypotheses"]})
    assert {o.valeur for o in prior} <= set(G.SORTES)


def test_tuteur_lieu_et_trace():
    ctx = _contexte(trace=[{"exception": "AssertionError", "message": "assert 3 == 4",
                            "comparaison": {"op": "==", "gauche": "3", "droite": "4"},
                            "cadres": [{"fichier": "poc/pkg/calc.py", "ligne": 6, "fonction": "borne"}]}])
    assert G.tuteur_lieu_ordre_de_la_trace(ctx)[0].valeur == 6
    assert G.tuteur_lieu_ordre_du_texte(ctx)[0].valeur == 2
    lignes = [o.valeur for o in G.tuteur_lieu(ctx)]
    assert set(lignes) == set(ctx["lignes"])
    assert lignes[0] in (4, 5, 6)


def test_tuteur_sans_les_essais_rates():
    ctx = _contexte()
    options = G.tuteur_corrections(ctx)
    premiere = options[0].valeur
    sans = G.tuteur_sans_les_essais_rates({**ctx, "options_de_depart": options, "essais_rates": [premiere]})
    assert premiere not in [o.valeur for o in sans] and len(sans) == len(options) - 1
    aucun = G.tuteur_sans_les_essais_rates({**ctx, "options_de_depart": options, "essais_rates": [premiere], "variante": "aucun"})
    assert aucun[0].valeur == premiere
    site = G.tuteur_sans_les_essais_rates({**ctx, "options_de_depart": options, "essais_rates": [premiere], "variante": "site"})
    assert all((o.valeur.sorte, o.valeur.debut) != (premiere.sorte, premiere.debut) for o in site)


def test_tuteur_cas_resolu_et_analogie():
    ctx = _contexte()
    classes = G.tuteur_cas_resolu_classe(ctx)
    assert classes[0].valeur == "comparaison:<→<="
    assert G.tuteur_cas_resolu(ctx)[0].valeur.sorte == "comparaison"
    demarches = G.tuteur_demarche_analogue(ctx)
    assert demarches[0].valeur.startswith("lancer_tests · lire")


def test_tuteur_test_qui_separe():
    ctx = {"tests": ["t1", "t2", "t3"], "rouges": ["t3"], "couverture": {"t1": [4], "t2": [], "t3": [4, 5]}, "lignes_ab": [4, 5]}
    liste = [o.valeur for o in G.tuteur_test_qui_separe(ctx)]
    assert liste == ["t3", "t1"]                     # t2 n'exécute aucun des deux sites : sorti
    assert [o.valeur for o in G.tuteur_test_qui_separe({**ctx, "variante": "temoin"})] == ["t1", "t2", "t3"]


def test_tuteur_avocat_du_contraire():
    ctx = _contexte()
    paire = G.tuteur_avocat_du_contraire(ctx)
    assert len(paire) == 2 and (paire[0].valeur.sorte, paire[0].valeur.debut) != (paire[1].valeur.sorte, paire[1].valeur.debut)
    suivante = G.tuteur_avocat_du_contraire({**ctx, "variante": "suivante"})
    assert suivante[1].valeur == G.tuteur_corrections(ctx)[1].valeur


def test_tuteur_intention_du_test():
    texte = "def borne(n, plafond):\n    total = 0\n    if n < plafond:\n        total = 1\n    return total\n"
    ctx = _contexte(texte, test="tests/test_calc.py::test_plafond_atteint")
    assert G.mots_de("test_une_autre_parente_accolee") == ["autre", "parente", "accolee"]
    assert G.tuteur_intention_du_test(ctx)[0].valeur == 3          # la seule ligne qui contient « plafond »


def test_tuteur_appelants():
    ctx = _contexte()
    ctx = {**ctx, "appels_rouges": [{5, 6, 7}], "appels_verts": [{2, 4, 5, 7}]}
    assert G.tuteur_appelants({**ctx, "variante": "seul"})[0].valeur == 6


def test_tuteur_a_rebours():
    ctx = _contexte()
    d = ctx["definition"]
    dist = G.tranche_arriere(d, [7])
    assert dist[7] == 0 and dist[6] == 1 and dist[2] == 1 and dist[5] == 2   # `total` écrit aux lignes 2 et 6, gardé par le `if`
    liste = G.tuteur_a_rebours({**ctx, "variante": "seul"})
    assert liste[0].valeur == 7


def test_tuteur_reduction():
    source = ("def test_x():\n    a = 1\n    b = [2]\n    c = 3\n    b.append(a)\n    assert c == 3\n    assert b == [9]\n")
    test = ast.parse(source).body[0]
    ctx = {"test_ast": test, "ligne_assert": 7}
    liste = G.tuteur_reduction(ctx)
    assert liste[0].valeur == frozenset({0, 1, 3, 5})       # a, b, b.append(a), l'assertion qui échoue
    reduit = G.test_reduit(source, "test_x", liste[0].valeur)
    assert "c = 3" not in reduit and "assert b == [9]" in reduit
    assert G.tuteur_reduction({**ctx, "variante": "moities"})


def test_tuteur_bissection():
    versions = [{"fichier": f"poc/a{i}.py", "fonction": "f", "sorte": "constante"} for i in range(16)]
    versions[9] = {"fichier": "poc/pkg/calc.py", "fonction": "borne", "sorte": "comparaison"}
    ctx = {"versions": versions, "test": "tests/test_calc.py::test_borne", "atteintes": {"poc/pkg/calc.py"},
           "p_sorte": {"comparaison": 0.5, "constante": 0.1}}
    liste = G.tuteur_bissection(ctx)
    assert liste[0].valeur == 10
    probas = [0.0] * 16
    for o in liste:
        probas[o.valeur - 1] = o.score
    assert G.sondes_de_bissection(probas, 10, ponderee=True) <= 2
    assert G.sondes_de_bissection(probas, 10, ponderee=False) == 4
    assert [o.valeur for o in G.tuteur_bissection({**ctx, "variante": "milieu"})][:3] == [8, 4, 12]


def test_tuteur_fonction_ou_chercher():
    ctx = {"spectre_fonctions": {"a::f": (1, 0), "a::g": (1, 5), "a::h": (0, 3)}, "rouges_total": 1}
    assert [o.valeur for o in G.tuteur_fonction_ou_chercher(ctx)] == ["a::f", "a::g"]
    assert [o.valeur for o in G.tuteur_fonction_ordre_du_solveur({"ordre_du_solveur": ["x", "y"]})] == ["x", "y"]


def test_gabarit_et_types():
    assert G.gabarit_du_message("Index.fichier_de() missing 1 required positional argument: 'noeud'") == \
        "F() missing N required positional argument: S"
    assert G.type_de_valeur("'brother'") == "str" and G.type_de_valeur("None") == "None" and G.type_de_valeur("3") == "int"
    assert G.demarche_de(["lancer_tests", "lire #1", "lire #2", "<op> copier $1 #3 </op>"]) == "lancer_tests · lire+ · op:copier"
