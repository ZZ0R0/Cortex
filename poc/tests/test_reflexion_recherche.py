"""Les tests des tâches de recherche (PLAN-REFLEXION §11), sur un petit projet écrit ici.

Le projet :
- `pkg/calc.py` : `decale(x, pas) = x + pas` ; `suite(depart, n, pas)` (une liste de `decale`, sans opérateur inversable) ;
  `somme_suite` (une boucle `s = s + v`) ; `inutile` (morte, importée sans être lue par `pkg/autre.py`) ; `utile` (lue comme valeur
  dans `TABLE`) ; `CACHE` (aucun lecteur résolu, mais lu par `calc.CACHE` dans `pkg/autre.py`) ; `relier(source, cible)` et trois
  appelants qui nomment leurs arguments comme les paramètres ;
- `tests/test_calc.py` : `somme_suite(10, 3, 2) == 36`.
Ce qu'on vérifie :
- la faute `x + pas` → `x - pas` dans `decale` (à trois crans du test) : le solveur ne la connaît pas ; il examine `somme_suite`
  (l'inversion de `s + v` échoue : rembobinée), `suite` (rien à inverser), puis `decale`, où l'inversion fait passer le test ; le texte
  rendu redevient l'original ;
- le nom mort : `inutile` est retiré avec son import, `utile` est gardé sans rien écrire, `CACHE` est retiré puis remis (le contrôle voit
  `calc.CACHE`) ;
- l'ordre : les deux appels échangés sont trouvés et corrigés, le troisième n'est pas touché ;
- chaque pas dans le masque, et deux passes identiques.
"""

from __future__ import annotations

import pytest

from code_python.vers_v3 import charger_takalaya_v3

tk = charger_takalaya_v3()
pytestmark = pytest.mark.skipif(tk is None, reason="takalaya V3 absent (poc/data/code_python/v3/takalaya.so)")

CALC = '''\
def decale(x, pas):
    return x + pas


def suite(depart, n, pas):
    return [decale(depart, k * pas) for k in range(n)]


def somme_suite(depart, n, pas):
    s = 0
    for v in suite(depart, n, pas):
        s = s + v
    return s


def inutile(x):
    return x


def utile(x):
    return x


TABLE = {"u": utile}
CACHE = {}


def relier(source, cible):
    return (source, cible)


def un(source, cible):
    return relier(source, cible)


def deux(ma_source, la_cible):
    return relier(ma_source, la_cible)


def trois(source, cible_finale):
    return relier(source, cible_finale)
'''
AUTRE = '''\
from pkg import calc
from pkg.calc import inutile


def taille():
    return len(calc.CACHE)
'''
TEST = '''\
from pkg.calc import somme_suite


def test_somme():
    assert somme_suite(10, 3, 2) == 36
'''


@pytest.fixture(scope="module")
def projet(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    from reflexion.taches import Index
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/calc.py": CALC, "poc/pkg/autre.py": AUTRE,
                          "poc/tests/test_calc.py": TEST}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    monde = monde_du_poc(tk, racine, "essai")
    monde.figer(racine / "base.rkyv")
    index = Index(monde)
    index.durees = {"tests/test_calc.py": 0.5}
    return racine, monde, index


def jouer(monde, tache, tests):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import resoudre
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    r = resoudre(env, tache)
    return env, r


def tache_de_faute(projet):
    from reflexion import recherche as R
    from reflexion.controles import lanceur
    from reflexion.monde import monde_modifie
    racine, monde, index = projet
    candidats = R.candidats_faute(index, R.Graphe(index))
    candidat = next(c for c in candidats if c["fonction"] == "decale")
    assert candidat["site"]["ancien"] == "+" and "return x - pas" in candidat["textes_modifiés"]["poc/pkg/calc.py"]
    tuee = R.tuer(candidat, racine, index.textes)
    assert tuee["cassés"] == ["tests.test_calc::test_somme"]
    tache = R.tache_de_faute(candidat, tuee, monde.fichiers)
    assert tache["N"] == 3 and tache["but"]["nom"] == "tests/test_calc.py::test_somme"
    fautif = monde_modifie(tk, racine, "essai", tache["textes_modifiés"])
    tache = R.preparer_faute(fautif, tache)
    tests = lanceur(racine, tache["cibles_pytest"], tache["textes_modifiés"], {"poc/pkg/calc.py": CALC})
    return fautif, tache, tests


def test_muter_prouve_la_faute(projet):
    from reflexion.recherche import muter
    _, monde, _ = projet
    m = monde.m
    plus = next(n for n in monde.t.noeuds_du_fichier[monde.fichiers["poc/pkg/calc.py"]]
                if monde.t.type_de(n) == "opération_binaire" and monde.t.attribut(n, "opérateur") == "+")
    e = m.span(plus)
    texte, ancien, nouveau = muter(CALC, "opération_binaire", e[1], e[2])
    assert (ancien, nouveau) == ("+", "-") and texte == CALC.replace("x + pas", "x - pas", 1)
    assert muter(CALC, "comparaison", e[1], e[2]) is None              # pas de comparaison à cette étendue


def test_la_faute_trouvee_apres_deux_impasses(projet):
    fautif, tache, tests = tache_de_faute(projet)
    env, r = jouer(fautif, tache, tests)
    try:
        assert r["exception"] is None and r["verdict"] == "fait", [(p["action"], p["retour"]) for p in r["pas"]]
        assert all(p["dans_le_masque"] for p in r["pas"]), [(p["action"], p["raison"]) for p in r["pas"] if not p["dans_le_masque"]]
        actions = [p["action"] for p in r["pas"]]
        examens = [a.split()[2] for a in actions if a.startswith("ouvrir_sous_tâche examiner_fonction")]
        nommes = [env.nom_de(int(x[1:])) for x in examens]
        assert nommes == ["somme_suite", "suite", "decale"], nommes
        assert actions.count("rembobiner") == 1                         # l'inversion de `s + v` : essayée, jetée
        assert max(p["profondeur"] for p in r["pas"]) == 2
        assert env.m.render_source(fautif.fichiers["poc/pkg/calc.py"], env.v_code) == CALC
        resultats = [env.journal.valeur(f, "verdict") for f in env.journal.membres(env.journal.racine, "résultat")]
        assert resultats == ["échec", "échec", "fait", "fait"]
    finally:
        env.fermer()


def test_la_recherche_se_lit_pour_le_pilote(projet, tmp_path):
    import gzip
    import json
    from reflexion.lecture import SORTES_DU_PILOTE, exemples
    fautif, tache, tests = tache_de_faute(projet)
    env, r = jouer(fautif, tache, tests)
    env.fermer()
    with gzip.open(tmp_path / "dev.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps({"id": tache["id"], "famille": "faute", "pas": r["pas"], "issue": {"texte d'origine": True}}, ensure_ascii=False) + "\n")
    liste = list(exemples("dev", tmp_path))
    assert len(liste) == len(r["pas"]) and {"appelés", "membres", "op:copier", "rembobiner"} <= {e["sorte"] for e in liste}
    for e in liste:
        assert e["masque_sortes"][SORTES_DU_PILOTE.index(e["sorte"])], e["sorte"]
        assert all(0 <= k < len(e["éléments"]) for k in e["pointeurs"])


def test_la_recherche_est_deterministe(projet):
    traces = []
    for _ in range(2):
        fautif, tache, tests = tache_de_faute(projet)
        env, r = jouer(fautif, tache, tests)
        env.fermer()
        traces.append([(p["action"], p["retour"], p["fenêtre"]) for p in r["pas"]])
    assert traces[0] == traces[1]


def test_nom_mort(projet):
    from reflexion import recherche as R
    from reflexion.controles import lanceur
    racine, monde, index = projet
    taches = {t["fonction"]: t for t in R.candidats_nom_mort(index, lus=10, appeles_max=10)}
    assert taches["inutile"]["vérité"] == "mort" and taches["utile"]["vérité"] == "lu" and taches["CACHE"]["vérité"] == "écrit ailleurs"
    for nom in ("inutile", "utile", "CACHE"):
        tache = taches[nom]
        monde.recharger(tk)
        tests = lanceur(racine, tache["cibles_pytest"], {c: index.textes[c] for c in tache["touchés"]})
        env, r = jouer(monde, tache, tests)
        try:
            assert r["exception"] is None and r["verdict"] == "fait", [(p["action"], p["retour"]) for p in r["pas"]]
            assert all(p["dans_le_masque"] for p in r["pas"]), [(p["action"], p["raison"]) for p in r["pas"] if not p["dans_le_masque"]]
            calc = env.m.render_source(monde.fichiers["poc/pkg/calc.py"], env.v_code)
            autre = env.m.render_source(monde.fichiers["poc/pkg/autre.py"], env.v_code)
            actions = [p["action"] for p in r["pas"]]
            if nom == "inutile":                                    # mort : retiré, et son import inutilisé aussi
                assert "def inutile" not in calc and "import inutile" not in autre and "from pkg import calc" in autre
            elif nom == "utile":                                    # lu : gardé, rien d'écrit
                assert calc == CALC and not any(a.startswith("<op>") for a in actions)
            else:                                                   # écrit ailleurs : retiré, contredit, rembobiné
                assert calc == CALC and "rembobiner" in actions
        finally:
            env.fermer()


def test_ordre_des_arguments(projet):
    from reflexion import recherche as R
    from reflexion.controles import lanceur
    from reflexion.monde import monde_modifie
    racine, monde, index = projet
    tache = next(t for t in R.candidats_ordre(index) if t["fonction"] == "relier")
    assert (tache["but"]["premier"], tache["but"]["second"]) == ("source", "cible") and len(tache["inversés"]) == 2
    fautif = monde_modifie(tk, racine, "essai", tache["textes_modifiés"])
    tache = R.preparer_ordre(fautif, tache)
    tests = lanceur(racine, tache["cibles_pytest"], tache["textes_modifiés"], {"poc/pkg/calc.py": CALC})
    env, r = jouer(fautif, tache, tests)
    try:
        assert r["exception"] is None and r["verdict"] == "fait", [(p["action"], p["retour"]) for p in r["pas"]]
        assert all(p["dans_le_masque"] for p in r["pas"]), [(p["action"], p["raison"]) for p in r["pas"] if not p["dans_le_masque"]]
        assert env.m.render_source(fautif.fichiers["poc/pkg/calc.py"], env.v_code) == CALC
        copies = [p["action"] for p in r["pas"] if p["action"].startswith("<op> copier")]
        assert len(copies) == 2
    finally:
        env.fermer()
