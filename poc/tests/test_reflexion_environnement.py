"""Les tests de l'environnement de la réflexion récursive (PLAN-REFLEXION §10), sur un petit projet écrit ici.

Le projet : `pkg/a.py` (`double`, `triple`, `somme` qui appelle `double` deux fois et `triple` par un mot-clé — sans aucun mot-clé dans le
projet, `schéma:python` n'aurait pas la règle « argument_nommé accepte attribut:nom » : les règles d'attributs viennent du code analysé),
`pkg/b.py` (`quadruple(x) = double(double(x))` : deux
appels emboîtés), `tests/test_a.py`. Ce qu'on vérifie : chaque famille de tâche résolue par son solveur, chaque pas dans le masque, la
fenêtre bornée, l'erreur injectée lue puis corrigée, `rembobiner` qui rend le texte d'avant, le même résultat deux fois (déterminisme), les
faits relus à travers la version de la tâche, et pytest lancé sur les textes rendus.
"""

from __future__ import annotations

import ast
import textwrap

import pytest

from reflexion.module import CHEMIN, charger

tk = charger()
pytestmark = pytest.mark.skipif(tk is None, reason=f"takalaya de la réflexion absent ({CHEMIN})")

A = '''\
FACTEUR = 3


def double(x):
    return 2 * x


def triple(y):
    return FACTEUR * y


def somme(x, y):
    total = double(x) + triple(y=y)
    total = total + double(y)
    return total
'''
B = '''\
from pkg.a import double


def quadruple(x):
    return double(double(x))
'''
T = '''\
from pkg.a import somme
from pkg.b import quadruple


def test_somme():
    assert somme(1, 1) == 7


def test_quadruple():
    assert quadruple(1) == 4
'''


@pytest.fixture(scope="module")
def monde(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/a.py": A, "poc/pkg/b.py": B, "poc/tests/test_a.py": T}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    m = monde_du_poc(tk, racine, "essai")
    m.racine_disque = racine
    return m


@pytest.fixture(scope="module")
def index(monde):
    from reflexion.taches import Index
    return Index(monde)


def jouer(monde, tache, avec_tests=False):
    from reflexion.controles import lanceur
    from reflexion.environnement import Environnement
    from reflexion.solveurs import resoudre
    tests = lanceur(monde.racine_disque, tache["cibles_pytest"], {}) if avec_tests else None
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    r = resoudre(env, tache)
    return env, r


def une(taches, **criteres):
    return next(t for t in taches if all(t.get(k) == v for k, v in criteres.items()))


def test_parametre_trois_appelants_dont_deux_emboites(monde, index):
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    assert tache["N"] == 4                                   # somme ×2, quadruple ×2 (emboîtés)
    env, r = jouer(monde, tache)
    try:
        assert r["exception"] is None and r["verdict"] == "fait"
        assert all(p["dans_le_masque"] for p in r["pas"]), [(p["action"], p["raison"]) for p in r["pas"] if not p["dans_le_masque"]]
        assert max(p["profondeur"] for p in r["pas"]) == 1
        b = env.m.render_source(monde.fichiers["poc/pkg/b.py"], env.v_code)
        assert "return double(double(x, strict=False), strict=False)" in b
        a = env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code)
        assert "def double(x, *, strict):" in a
        ast.parse(a)
        # le fait-résumé de chaque sous-tâche est dans le calque de la tâche, relu à travers sa version
        resultats = env.journal.membres(env.journal.racine, "résultat")
        assert len(resultats) == 5 and env.journal.valeur(resultats[0], "verdict") == "fait"
    finally:
        env.fermer()


def test_erreur_injectee_lue_puis_corrigee(monde, index):
    from reflexion.taches import taches_parametre
    taches = taches_parametre(index)
    for tache in [t for t in taches if t["fonction"] == "double" and t["erreur"]] or []:
        env, r = jouer(monde, tache)
        env.fermer()
        assert r["verdict"] == "fait", tache["erreur"]
        echecs = [p for p in r["pas"] if p["sorte"] == "lancer_tests" and not p["retour"].startswith("ok")]
        assert echecs, "l'erreur doit être vue par un lancer_tests"
    # la variante faute de frappe, forcée sur un site
    base = une(taches, fonction="double", erreur=None)
    site = int(next(iter(base["contrôle"]["sites"])))
    for erreur in ("faute_de_frappe", "appelant_oublié"):
        tache = {**base, "id": base["id"] + ":" + erreur, "erreur": erreur, "erreur_site": site}
        env, r = jouer(monde, tache)
        env.fermer()
        assert r["verdict"] == "fait"
        sortes = [p["sorte"] for p in r["pas"]]
        assert ("rembobiner" in sortes) == (erreur == "faute_de_frappe")
        assert any(f"#{site}" in p["retour"] for p in r["pas"] if p["sorte"] == "lancer_tests" and not p["retour"].startswith("ok"))


def test_renommage_et_remplacement(monde, index):
    from reflexion.taches import taches_remplacement, taches_renommage
    renommages = taches_renommage(index)
    module = une(renommages, portée="module", erreur=None)          # FACTEUR : lu dans triple et écrit au niveau du module
    env, r = jouer(monde, module)
    try:
        assert r["verdict"] == "fait" and all(p["dans_le_masque"] for p in r["pas"])
        texte = env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code)
        assert "FACTEUR_r = 3" in texte and "return FACTEUR_r * y" in texte
    finally:
        env.fermer()
    remplacement = une(taches_remplacement(index), fonction="double", erreur=None)
    env, r = jouer(monde, remplacement)
    try:
        assert r["verdict"] == "fait", [p["retour"] for p in r["pas"] if p["sorte"] == "lancer_tests"]
        assert max(p["profondeur"] for p in r["pas"]) == 2
        b = env.m.render_source(monde.fichiers["poc/pkg/b.py"], env.v_code)
        assert "from pkg.a import double, double_enveloppe" in b and "double_enveloppe(double_enveloppe(x))" in b
    finally:
        env.fermer()


def test_rembobiner_rend_le_texte_d_avant_et_garde_le_fait(monde):
    from reflexion.environnement import Environnement
    f = monde.repondeur.calque("poc/pkg/a.py", "triple")
    tache = {"id": "essai-rembobiner", "but": {"sorte": "ajouter_paramètre", "cible": f, "nom": "strict", "valeur": "False"},
             "contrôle": {}, "cibles_pytest": []}
    env = Environnement(monde, tache)
    try:
        avant = env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code)
        assert env.agir(f"<op> créer $1 nom dans=#{f} nom=strict contexte=paramètre </op>").startswith("ok")
        assert env.agir(f"<op> créer $2 paramètre dans=#{f} nom:$1 nom=strict sorte=mot_clé_seul </op>").startswith("ok")
        assert env.agir(f"<op> lier #{f} paramètre#2 $2 </op>").startswith("ok")
        assert "def triple(y, *, strict):" in env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code)
        assert env.agir("rendre peut-être").startswith("erreur")          # un verdict hors de la liste
        assert env.agir("rembobiner").startswith("ok")
        assert env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code) == avant
        retours = [env.journal.rendre(x) for x in env.journal.membres(env.journal.racine, "retour")]
        assert len(retours) == 5 and retours[3].startswith("rendre peut-être → erreur")   # le retour reste après le retour arrière
        assert env.agir("<op> lier #1 rôle_inconnu #2 </op>").startswith("erreur")
        # un refus du schéma revient en noms lisibles
        refus = env.agir(f"<op> créer $3 argument_nommé dans=#{f} corps#1:#{f} nom=x </op>")
        assert refus.startswith("erreur") and "argument_nommé" in refus and "corps" in refus
    finally:
        env.fermer()


def test_fenetre_bornee_et_masque(monde, index):
    from reflexion import fenetre as F
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    env, r = jouer(monde, tache)
    env.fermer()
    borne = (2 + 4 * 2) * F.LARGEUR_BUT + F.LIGNES_DE_VUE * F.LARGEUR + 4 * 2 * F.LARGEUR + (F.A_FAIRE_MONTRES + F.RESUMES_MONTRES + 4) * F.LARGEUR \
        + F.VUS_MONTRES * (F.LARGEUR_VU + 3)
    assert max(p["caractères"] for p in r["pas"]) <= borne
    pas = r["pas"][5]
    assert pas["permis"]["sortes"] and pas["éléments"] and "⟨" in "".join(p["pointée"]["gabarit"] for p in r["pas"])
    # une action hors du masque est reconnue comme telle
    from reflexion.environnement import Environnement
    from reflexion.solveurs import dans_le_masque
    env = Environnement(monde, tache)
    try:
        obs = env.observer()
        assert not dans_le_masque(env, "rendre échec", {**obs["permis"], "sortes": []}, obs["éléments"])[0]
        assert not dans_le_masque(env, "lire #999999", obs["permis"], obs["éléments"])[0]
        assert dans_le_masque(env, f"lire #{tache['but']['cible']}", obs["permis"], obs["éléments"])[0]
    finally:
        env.fermer()


def test_determinisme(monde, index):
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    traces = []
    for _ in range(2):
        env, r = jouer(monde, tache)
        env.fermer()
        traces.append([(p["action"], p["retour"], p["fenêtre"]) for p in r["pas"]])
    assert traces[0] == traces[1]


def test_pytest_sur_les_textes_rendus(monde, index):
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    assert tache["cibles_pytest"] == ["tests/test_a.py"]
    env, r = jouer(monde, tache, avec_tests=True)
    env.fermer()
    dernier = [p for p in r["pas"] if p["sorte"] == "lancer_tests"][-1]
    assert "pytest : ok" in dernier["retour"] and "réussi 2" in dernier["retour"]
    assert r["verdict"] == "fait"


def test_decoupage_des_commits():
    from reflexion.taches import decouper
    ops = [{"op": "lier"}, {"op": "lier"}, {"op": "créer"}, {"op": "lier"}]
    assert [len(o) for _, o in decouper(ops, [1, 1, 2, 1])] == [2, 1, 1]
    from reflexion.solveurs import morceaux_bornes
    assert [len(o) for _, o in morceaux_bornes([(1, list(range(32)))], 15)] == [15, 15, 2]
    assert textwrap.dedent("  x") == "x"


def test_lecture_pour_le_pilote(monde, index, tmp_path):
    import gzip
    import json
    from reflexion.lecture import SORTES_DU_PILOTE_V3 as SORTES_DU_PILOTE, exemples
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    env, r = jouer(monde, tache)
    env.fermer()
    with gzip.open(tmp_path / "dev.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps({"id": tache["id"], "famille": "paramètre", "pas": r["pas"]}, ensure_ascii=False) + "\n")
    liste = list(exemples("dev", tmp_path))
    assert len(liste) == len(r["pas"])
    for e in liste:
        assert e["masque_sortes"][SORTES_DU_PILOTE.index(e["sorte"])], e["sorte"]      # la sorte choisie est permise
        assert all(0 <= k < len(e["éléments"]) for k in e["pointeurs"])


def test_une_sous_tache_en_echec_revient_a_son_ouverture(monde, index):
    """takalaya D111, D113 : `ouvrir_sous_tâche` garde l'essai en cours (s'il n'est pas vide) et note le nombre d'étapes gardées ; `rendre
    échec` y revient (`rewind_to`), même si la sous-tâche a gardé des essais entre-temps ; ce que la racine a écrit avant reste."""
    from reflexion.environnement import Environnement
    from reflexion.taches import taches_parametre
    tache = une(taches_parametre(index), fonction="double", erreur=None)
    f = tache["but"]["cible"]
    env = Environnement(monde, tache)
    try:
        chemin = "poc/pkg/b.py"
        avant_b = env.m.render_source(monde.fichiers[chemin], env.v_code)
        assert env.agir(f"<op> créer $1 nom dans=#{f} nom=strict contexte=paramètre </op>").startswith("ok")
        assert env.agir(f"<op> créer $2 paramètre dans=#{f} nom:$1 nom=strict sorte=mot_clé_seul </op>").startswith("ok")
        assert env.agir(f"<op> lier #{f} paramètre#2 $2 </op>").startswith("ok")
        appel = next(int(s) for s, (c, _) in tache["contrôle"]["sites"].items() if c == chemin)
        assert env.agir(f"ouvrir_sous_tâche mettre_à_jour_appel #{appel} nom=strict valeur=False").startswith("ok")   # essai non vide : gardé
        assert env.etape == 1 and env.cadre.repere == 1
        calque = env.calque_de(appel)
        assert env.agir(f"<op> créer $3 littéral dans=#{calque} texte=False sorte=bool </op>").startswith("ok")
        assert env.agir(f"<op> créer $4 argument_nommé dans=#{calque} valeur:$3 nom=strict </op>").startswith("ok")
        assert env.agir(f"<op> copier $5 #{appel} mot_clé#1:$4 </op>").startswith("ok")
        assert env.agir(f"<op> remplacer #{appel} $5 </op>").startswith("ok")
        assert env.agir("essayer").startswith("ok") and env.etape == 2
        assert "strict=False" in env.m.render_source(monde.fichiers[chemin], env.v_code)
        assert env.agir("rendre échec").startswith("ok")
        assert env.etape == 1 and "$5" not in env.neufs and "$1" in env.neufs
        assert env.m.render_source(monde.fichiers[chemin], env.v_code) == avant_b
        assert "def double(x, *, strict):" in env.m.render_source(monde.fichiers["poc/pkg/a.py"], env.v_code)
    finally:
        env.fermer()
