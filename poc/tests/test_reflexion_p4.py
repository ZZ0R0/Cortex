"""Les tests du volet environnement de P4 (PLAN-INTELLIGENCE §2.4, §2.5, §6.1, §6.3 ; PLAN-REFLEXION §20), sur un petit projet écrit ici.

Le projet : `pkg/calc.py` — `borne(n, plafond)` (une comparaison `n < plafond and n >= 0`), `somme(valeurs, depart)` (une condition
`if not v`), `compte(valeurs)` (une constante `2`, un `return resultat`), `tout(valeurs)` qui appelle les trois ; `tests/test_calc.py`, un
test par fonction. Ce qu'on vérifie :
- `noter` : une note écrite dans le calque de la tâche, relue à travers la version de la tâche, montrée par la fenêtre (section NOTES),
  pointable (`lire #note` en fait le nœud en cours, sa vue montre sa cible) ;
- la trace d'un test rouge en faits : l'exception, le message, l'obtenu et l'attendu de l'assertion, le point d'échec, les variables
  locales du point d'échec (une division par zéro fabriquée dans `borne`) ;
- la famille réparation : une mutation détectée par les tests, réparée par le solveur, le texte d'origine retrouvé, chaque pas dans le
  masque, des notes dans la trajectoire ;
- `essais` (K = 3) : la trajectoire juste en 2ᵉ position est gardée, la 1ʳᵉ jetée, la 3ᵉ pas jouée ; deux passes identiques ;
- les défauts corrigés : le contrôle de `appliquer_commit` ne dit plus l'octet du premier écart ; `CLES_DE_PORTEE` a `déplacer` ; un
  `lancer_tests` refusé par la borne ne fait plus lever `IndexError` à l'enregistreur ; la racine n'a que la borne totale.
"""

from __future__ import annotations

import pytest

from reflexion.module import CHEMIN, charger

tk = charger()
pytestmark = pytest.mark.skipif(tk is None, reason=f"takalaya de la réflexion absent ({CHEMIN})")

CALC = '''\
LIMITE = 10


def borne(n, plafond):
    if n < plafond and n >= 0:
        return n
    return plafond


def somme(valeurs, depart):
    total = depart
    for v in valeurs:
        if not v:
            continue
        total = total + v
    return total


def compte(valeurs):
    k = 0
    for v in valeurs:
        if v > 2:
            k = k + 1
    resultat = k
    return resultat


def tout(valeurs):
    return somme(valeurs, 0) + borne(compte(valeurs), LIMITE)
'''
TEST = '''\
from pkg.calc import borne, somme, compte, tout


def test_borne():
    assert borne(3, 5) == 3
    assert borne(5, 5) == 5
    assert borne(-1, 5) == 5


def test_somme():
    assert somme([1, 0, 3], 2) == 6


def test_compte():
    assert compte([1, 3, 4, 2]) == 2


def test_tout():
    assert tout([1, 3, 4]) == 10
'''


@pytest.fixture(scope="module")
def projet(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    from reflexion.taches import Index
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/calc.py": CALC, "poc/tests/test_calc.py": TEST}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    monde = monde_du_poc(tk, racine, "essai")
    index = Index(monde)
    index.durees = {"tests/test_calc.py": 0.5}
    return racine, monde, index


def reparation(projet, sorte: str):
    """La première tâche réparation de cette sorte de mutation que les tests voient, préparée dans son monde muté, avec son lanceur."""
    from reflexion import recherche as R
    from reflexion.controles import lanceur
    from reflexion.monde import monde_modifie
    from reflexion.taches import candidats_reparation, preparer_reparation, tache_de_reparation
    racine, monde, index = projet
    for candidat in candidats_reparation(index, R.Graphe(index), par_fonction=20):
        if candidat["mutation"]["sorte"] != sorte:
            continue
        tuee = R.tuer(candidat, racine, index.textes)
        if not tuee["cassés"]:
            continue
        tache = tache_de_reparation(candidat, tuee, monde.fichiers)
        mute = monde_modifie(tk, racine, "essai", tache["textes_modifiés"])
        tache = preparer_reparation(mute, tache)
        tests = lanceur(racine, tache["cibles_pytest"], tache["textes_modifiés"], {"poc/pkg/calc.py": CALC})
        return mute, tache, tests
    raise AssertionError(f"aucune mutation {sorte} détectée")


def test_note_ecrite_puis_lue(projet):
    from reflexion.environnement import Environnement
    _, monde, _ = projet
    m = monde.m
    borne = monde.repondeur.calque("poc/pkg/calc.py", "borne")
    tache = {"id": "note", "but": {"sorte": "réparer", "cible": borne, "nom": "tests/test_calc.py::test_borne"}, "contrôle": {}}
    env = Environnement(monde, tache)
    try:
        retour = env.agir(f"noter hypothèse #{borne} fonction_fautive=borne")
        assert retour.startswith("ok : note #"), retour
        note = env.notes[0]
        # relue dans la version de la tâche, par takalaya : sa sorte, sa valeur, sa cible ; son texte rendu par le gabarit du type `note`
        assert env.journal.valeur(note, "sorte") == "hypothèse" and env.journal.valeur(note, "valeur") == "fonction_fautive=borne"
        assert env.journal.partie(note, "cible") == borne
        assert m.render_rules(note, env.journal.v).startswith("hypothèse : fonction_fautive=borne — #")
        obs = env.observer()
        assert "NOTES" in obs["fenêtre"] and f"#{note} note hypothèse" in obs["fenêtre"]
        elements = {e["repère"]: e for e in obs["éléments"]}
        assert elements[f"#{note}"]["type"] == "note"                         # pointable
        k = list(elements).index(f"#{note}")
        assert k in obs["permis"]["lire"] and k in obs["permis"]["noter"]["cibles"]
        assert env.agir(f"lire #{note}").startswith("ok : note hypothèse")    # lisible par `lire` : sa vue montre sa cible
        assert f"cible: #{borne}" in env.observer()["fenêtre"]
        assert env.agir("noter conjecture - x").startswith("erreur : sorte de note inconnue")
        assert env.agir("noter étape - d'abord l'import, puis l'appel").startswith("ok")
        assert len(env.notes_visibles()) == 2
    finally:
        env.fermer()


def test_faits_d_erreur_sur_un_test_rouge(projet):
    """Une division par zéro fabriquée dans `borne` : la trace en faits nomme le point d'échec (calc.py, la ligne, `borne`), ses variables
    locales, et la fonction comme nœud de la base."""
    from reflexion.controles import lanceur
    from reflexion.environnement import Environnement
    from reflexion.monde import monde_modifie
    racine, _, _ = projet
    fautif = CALC.replace("        return n\n", "        return n // (plafond - 5)\n", 1)
    mute = monde_modifie(tk, racine, "essai", {"poc/pkg/calc.py": fautif})
    borne = mute.repondeur.calque("poc/pkg/calc.py", "borne")
    tache = {"id": "trace", "but": {"sorte": "réparer", "cible": borne, "nom": "tests/test_calc.py::test_borne"},
             "contrôle": {"cassés": ["tests.test_calc::test_borne"], "identifiants": ["tests/test_calc.py::test_borne"]},
             "cibles_pytest": ["tests/test_calc.py"]}
    tests = lanceur(racine, tache["cibles_pytest"], {"poc/pkg/calc.py": fautif}, {"poc/pkg/calc.py": CALC})
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        assert env.agir("lancer_tests").startswith("échec")
        erreurs = env.erreurs_du_cadre[env.cadre.calque]
        assert erreurs, "aucun fait d'erreur"
        e = erreurs[0]
        valeur = lambda r: env.journal.valeur(e, r)          # noqa: E731
        assert valeur("test") == "tests/test_calc.py::test_borne" and valeur("exception") == "ZeroDivisionError"
        assert valeur("fichier") == "poc/pkg/calc.py" and valeur("ligne") == "6" and valeur("fonction") == "borne"
        assert env.journal.partie(e, "cible") == borne                      # la fonction, nœud de la base
        locales = {env.journal.valeur(f, "nom"): env.journal.valeur(f, "valeur") for f in env.sous_faits(e, "valeur_locale")}
        assert locales == {"n": "3", "plafond": "5"}
        cadres = [(env.journal.valeur(f, "fichier"), env.journal.valeur(f, "fonction")) for f in env.sous_faits(e, "cadre_d_erreur")]
        assert cadres == [("poc/tests/test_calc.py", "test_borne"), ("poc/pkg/calc.py", "borne")]
        fenetre = env.observer()["fenêtre"]
        assert "ERREURS 2 tests rouges" in fenetre and "locales : n=3, plafond=5" in fenetre
        assert env.agir(f"lire #{e}").startswith("ok : erreur_de_test")
        assert f"cible: #{borne}" in env.observer()["fenêtre"]
    finally:
        env.fermer()
    # l'assertion fausse : l'obtenu et l'attendu viennent de la comparaison
    fautif = CALC.replace("total = total + v", "total = total - v", 1)
    mute = monde_modifie(tk, racine, "essai", {"poc/pkg/calc.py": fautif})
    somme = mute.repondeur.calque("poc/pkg/calc.py", "somme")
    tache = {"id": "trace2", "but": {"sorte": "réparer", "cible": somme, "nom": "tests/test_calc.py::test_somme"},
             "contrôle": {"cassés": ["tests.test_calc::test_somme"], "identifiants": ["tests/test_calc.py::test_somme"]},
             "cibles_pytest": ["tests/test_calc.py"]}
    tests = lanceur(racine, tache["cibles_pytest"], {"poc/pkg/calc.py": fautif}, {"poc/pkg/calc.py": CALC})
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        env.agir("lancer_tests")
        e = env.erreurs_du_cadre[env.cadre.calque][0]
        assert (env.journal.valeur(e, "comparateur"), env.journal.valeur(e, "obtenu"), env.journal.valeur(e, "attendu")) == ("==", "-2", "6")
    finally:
        env.fermer()


def test_une_mutation_detectee_puis_reparee(projet):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import resoudre
    mute, tache, tests = reparation(projet, "comparaison")
    assert tache["but"]["sorte"] == "réparer" and tache["contrôle"]["cassés"]
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        r = resoudre(env, tache)
        assert r["exception"] is None and r["verdict"] == "fait", [(p["action"], p["retour"]) for p in r["pas"]]
        assert all(p["dans_le_masque"] for p in r["pas"]), [(p["action"], p["raison"]) for p in r["pas"] if not p["dans_le_masque"]]
        actions = [p["action"] for p in r["pas"]]
        assert actions[0] == "lancer_tests" and actions[1].startswith("lire #")     # lire l'erreur avant d'agir
        assert sum(a.startswith("noter ") for a in actions) == 2                    # l'hypothèse, la valeur retenue
        assert env.m.render_source(mute.fichiers["poc/pkg/calc.py"], env.v_code) == CALC
    finally:
        env.fermer()


def test_essais_k3_la_juste_en_deuxieme(projet):
    from reflexion.environnement import Environnement, essais
    from reflexion.solveurs import joueur_de_correction
    mute, tache, tests = reparation(projet, "comparaison")
    passes = []
    for _ in range(2):
        env = Environnement(mute, tache, lanceur_de_tests=tests)
        try:
            r = essais(env, [joueur_de_correction(tache, False), joueur_de_correction(tache, True), joueur_de_correction(tache, False)])
            assert r["retenu"] == 1 and [e["verdict"] for e in r["essais"]] == ["échec", "fait"]        # le 3ᵉ n'est pas joué
            assert env.m.render_source(mute.fichiers["poc/pkg/calc.py"], env.v_code) == CALC          # la version gardée est la juste
            resultats = [env.journal.valeur(f, "sous_tâche") + ":" + env.journal.valeur(f, "verdict")
                         for f in env.journal.membres(env.journal.racine, "résultat")]
            assert resultats == ["essai:0:échec", "essai:1:fait"]
            assert env.agir("lancer_tests").startswith("ok") and env.agir("rendre fait") == "ok : tâche rendue : fait"
            passes.append((env.v_code, [e["verdict"] for e in r["essais"]], [p["action"] for p in []]))
        finally:
            env.fermer()
    assert passes[0] == passes[1]


def test_defauts_corriges(projet):
    from reflexion import controles
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur
    from reflexion.taches import CLES_DE_PORTEE
    assert CLES_DE_PORTEE["déplacer"] == "calque"
    _, monde, _ = projet

    class Faux:                                       # le contrôle de `appliquer_commit` ne lit que le texte rendu
        tache = {"contrôle": {"chemin": "poc/pkg/calc.py", "après": CALC + "\n# fin\n"}}

    ancien = controles.rendu
    controles.rendu = lambda env, chemin: CALC
    try:
        ok, detail = controles.controle_commit(Faux())
        juste = Faux()
        juste.tache = {"contrôle": {"chemin": "poc/pkg/calc.py", "après": CALC}}
        assert controles.controle_commit(juste) == (True, "réussi : le rendu est le texte d'après du commit")
    finally:
        controles.rendu = ancien
    assert not ok and "octet" not in detail and detail.startswith("échoué")
    # un `lancer_tests` refusé par la borne n'a pas de coût de tests : l'enregistreur ne lève plus IndexError
    borne = monde.repondeur.calque("poc/pkg/calc.py", "borne")
    env = Environnement(monde, {"id": "bornes", "but": {"sorte": "réparer", "cible": borne, "nom": "x"}, "contrôle": {}})
    try:
        env.pas_total = env.pas_max + 1
        rec = Enregistreur(env, avec_fenetres=False)
        assert rec.faire("lancer_tests").startswith("erreur : borne de pas atteinte")
        assert "coût_tests_µs" not in rec.pas[-1]
        env.pas_total = 0
        env.cadre.pas = 200                                 # la racine n'a que la borne totale (80 reste celle d'une sous-tâche)
        assert env.agir(f"lire #{borne}").startswith("ok")
    finally:
        env.fermer()
