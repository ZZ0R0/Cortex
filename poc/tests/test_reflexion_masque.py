"""Les tests des corrections du masque et des lectures ajoutées pour les tâches de recherche (PLAN-REFLEXION §11), sur un petit projet écrit ici.

Le projet : `pkg/a.py` (`petit` : une comparaison, une addition, une soustraction, un booléen ; `appel` : un appel de `petit` à quatre
arguments et un mot-clé ; `mort` ; `TABLE` qui lit `petit` comme valeur), `pkg/b.py` (importe `petit` et `mort`, appelle `petit`).
Ce qu'on vérifie :
- `copier` : un nœud neuf fait d'un nœud visible avec des changements (un mot-clé de plus, un opérateur changé, une partie retirée,
  insérée), rendu par takalaya comme attendu, sans que la fenêtre ait à montrer chaque partie recopiée ;
- la ligne « déliés » : un nœud délié par la version reste pointable ;
- `lecteurs` voit les imports, `appelés` les fonctions appelées, `membres` les nœuds d'un type rangés dans un calque.
"""

from __future__ import annotations

import pytest

from code_python.vers_v3 import charger_takalaya_v3

tk = charger_takalaya_v3()
pytestmark = pytest.mark.skipif(tk is None, reason="takalaya V3 absent (poc/data/code_python/v3/takalaya.so)")

A = '''\
def petit(x, y, z=0, w=0, *, fin=False):
    if x < y:
        return x + 1 - y
    return True


def appel(a, b):
    return petit(a, b, 1, 2, fin=True) and [petit(i, a) for i in b]


def mort():
    return 1


TABLE = {"p": petit}
'''
B = '''\
from pkg.a import petit, mort


def g(z):
    return petit(z, 1)
'''


@pytest.fixture(scope="module")
def monde(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/a.py": A, "poc/pkg/b.py": B}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    m = monde_du_poc(tk, racine, "essai")
    m.figer(racine / "base.rkyv")
    return m


@pytest.fixture
def env(monde):
    from reflexion.environnement import Environnement
    monde.recharger(tk)
    f = monde.repondeur.calque("poc/pkg/a.py", "petit")
    e = Environnement(monde, {"id": "essai", "but": {"sorte": "ajouter_paramètre", "cible": f, "nom": "strict", "valeur": "False"},
                              "contrôle": {}, "cibles_pytest": []})
    yield e
    e.fermer()


def noeuds(monde, chemin, type_):
    t, m = monde.t, monde.m
    return [n for n in sorted(t.noeuds_du_fichier[monde.fichiers[chemin]], key=lambda n: (m.span(n) or (0, 0, 0))[1])
            if t.type_de(n) == type_]


def rendu(env, chemin="poc/pkg/a.py"):
    return env.m.render_source(env.monde.fichiers[chemin], env.v_code)


def test_copier_un_appel_avec_un_mot_cle_de_plus(env, monde):
    from reflexion.solveurs import dans_le_masque
    appel = noeuds(monde, "poc/pkg/a.py", "appel")[0]                       # petit(a, b, 1, 2, fin=True)
    calque = env.calque_de(appel)
    assert env.agir(f"lire #{appel}").startswith("ok")
    assert env.agir(f"<op> créer $1 littéral dans=#{calque} texte=False sorte=bool </op>").startswith("ok")
    assert env.agir(f"<op> créer $2 argument_nommé dans=#{calque} valeur:$1 nom=strict </op>").startswith("ok")
    action = f"<op> copier $3 #{appel} mot_clé#2:$2 </op>"
    obs = env.observer()
    assert dans_le_masque(env, action, obs["permis"], obs["éléments"]) == (True, "")
    assert env.agir(action).startswith("ok : $3 = #")
    assert env.agir(f"<op> remplacer #{appel} $3 </op>").startswith("ok")
    assert "return petit(a, b, 1, 2, fin=True, strict=False) and" in rendu(env)
    # une partie retirée, une partie insérée (les rangs suivants décalés)
    assert env.agir(f"<op> copier $4 $3 -argument#3 </op>").startswith("ok")
    assert env.agir("rembobiner").startswith("ok")
    un = noeuds(monde, "poc/pkg/a.py", "littéral")
    assert env.agir(f"<op> copier $4 #{appel} +argument#1:#{un[0]} </op>").startswith("ok")
    assert env.agir(f"<op> remplacer #{appel} $4 </op>").startswith("ok")
    assert "return petit(0, a, b, 1, 2, fin=True) and" in rendu(env)


def test_copier_un_operateur(env, monde):
    comparaison = noeuds(monde, "poc/pkg/a.py", "comparaison")[0]           # x < y
    assert env.agir(f"lire #{comparaison}").startswith("ok")
    assert env.agir(f'<op> copier $1 #{comparaison} opérateurs#1="<=" </op>').startswith("ok")
    assert env.agir(f"<op> remplacer #{comparaison} $1 </op>").startswith("ok")
    assert "    if x <= y:" in rendu(env)
    moins = [n for n in noeuds(monde, "poc/pkg/a.py", "opération_binaire") if env.t.attribut(n, "opérateur") == "-"][0]
    assert env.agir(f"lire #{moins}").startswith("ok")
    assert env.agir(f"<op> copier $2 #{moins} opérateur=+ </op>").startswith("ok")
    assert env.agir(f"<op> remplacer #{moins} $2 </op>").startswith("ok")
    vrai = [n for n in noeuds(monde, "poc/pkg/a.py", "littéral") if env.t.attribut(n, "texte") == "True"][0]
    assert env.agir(f"lire #{vrai}").startswith("ok")
    assert env.agir(f"<op> copier $3 #{vrai} texte=False </op>").startswith("ok")
    assert env.agir(f"<op> remplacer #{vrai} $3 </op>").startswith("ok")
    texte = rendu(env)
    assert "        return x + 1 + y" in texte and "    return False" in texte
    # une copie hors de la grammaire est refusée par le masque
    from reflexion.solveurs import dans_le_masque
    obs = env.observer()
    assert not dans_le_masque(env, f"<op> copier $4 #{vrai} corps#1:#{vrai} </op>", obs["permis"], obs["éléments"])[0]


def test_un_noeud_delie_reste_pointable(env, monde):
    from reflexion import fenetre as F
    fichier = monde.fichiers["poc/pkg/a.py"]
    mort = monde.repondeur.calque("poc/pkg/a.py", "mort")
    rang = next(r for r, x in env.parties(fichier) if x == mort)
    assert env.agir(f"lire #{fichier}").startswith("ok")
    assert env.agir(f"<op> délier #{fichier} {rang} #{mort} </op>").startswith("ok")
    assert env.delies(fichier) == [(rang, mort)]
    assert "déliés : #%d (%s)" % (mort, rang) in "\n".join(F.vue(env, fichier))
    assert f"#{mort}" in {e["repère"] for e in env.observer()["éléments"]}
    assert "def mort" not in rendu(env)


def test_lecteurs_appeles_membres(env, monde):
    petit = monde.repondeur.calque("poc/pkg/a.py", "petit")
    appel = monde.repondeur.calque("poc/pkg/a.py", "appel")
    mort = monde.repondeur.calque("poc/pkg/a.py", "mort")
    assert env.agir(f"lecteurs #{mort}").startswith("ok : 2 occurrences")          # la définition, l'import de b.py
    sites = [env.journal.partie(f, "site") for f in env.journal.membres(env.journal.racine, "à_faire")]
    assert [env.type_de(s) for s in sites] == ["nom", "nom_importé"]
    assert env.agir(f"appelés #{appel}") == "ok : 1 fonctions appelées écrites comme faits à_faire ; 0 appels sans cible connue"
    assert env.journal.partie(env.journal.membres(env.journal.racine, "à_faire")[-1], "site") == petit
    assert env.agir(f"membres #{petit} opération_binaire opérateur=-").startswith("ok : 1 opération_binaire")
    assert env.agir(f"membres #{petit} littéral sorte=bool").startswith("ok : 1 littéral")
    from reflexion.solveurs import dans_le_masque
    env.agir(f"lire #{petit}")
    obs = env.observer()
    assert dans_le_masque(env, f"membres #{petit} comparaison", obs["permis"], obs["éléments"])[0]
    assert not dans_le_masque(env, f"membres #{petit} fichier", obs["permis"], obs["éléments"])[0]
