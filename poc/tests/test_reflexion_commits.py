"""Les tests de deux points du plan 3 (rapport `docs/rapports-agents/2026-10-28-plan3-structure-parent.md`), sur de petits fichiers écrits ici.

1. Le parent de structure (takalaya D135) : dans `@deco def f(x) -> int:` et `class C(A):`, le nom `f`, l'annotation `int`, le décorateur
   `deco`, la base `A` et le nom `C` sont rangés dans le fichier (la portée où Python les évalue) ; la fonction ou la classe les vise par un
   lien de structure. `Monde.parent` les lit dans `structure_parent` seul : (f, nom), (f, retour), (f, décorateur#1), (C, base#1), (C, nom).
2. Un commit qui renomme une fonction (`renommer_calque`, takalaya D123) : la découpe le range dans la portée de la fonction, le solveur
   le rejoue dans le masque, le texte rendu est celui d'après, et la fenêtre montre le nom neuf.
"""

from __future__ import annotations

import pytest

from reflexion.module import CHEMIN, charger

tk = charger()
pytestmark = pytest.mark.skipif(tk is None, reason=f"takalaya de la réflexion absent ({CHEMIN})")

D = '''\
def deco(f):
    return f


class A:
    pass


@deco
def f(x) -> int:
    return x


class C(A):
    pass
'''

AVANT = '''\
def ancien(x):
    total = x + 1
    return total


def autre(y):
    return y
'''
APRES = '''\
def nouveau(x):
    total = x + 2
    return total


def autre(y):
    return y
'''


@pytest.fixture(scope="module")
def monde(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/d.py": D}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    return monde_du_poc(tk, racine, "essai")


def test_parent_des_parties_rangees_au_dessus(monde):
    """takalaya D135 : le parent est la fonction ou la classe, avec le rôle ; sans complément côté Cortex."""
    t, m = monde.t, monde.m
    fichier = monde.fichiers["poc/pkg/d.py"]
    f, a, c = (monde.repondeur.calque("poc/pkg/d.py", nom) for nom in ("f", "A", "C"))
    noms = {}
    for n in m.calque_members(fichier, t.types["nom"]):
        noms.setdefault((t.attribut(n, "nom"), t.attribut(n, "contexte")), []).append(n)
    attendus = {("f", f, "nom"), ("int", f, "retour"), ("deco", f, "décorateur#1"), ("A", c, "base#1"), ("C", c, "nom"), ("A", a, "nom")}
    trouves = set()
    for (nom, _), occurrences in noms.items():
        for n in occurrences:
            p = monde.parent(n)
            if p is not None and p[0] in (f, a, c) and p[1].partition("#")[0] in ("nom", "retour", "décorateur", "base"):
                trouves.add((nom, p[0], p[1]))
    assert attendus <= trouves, attendus - trouves
    assert monde.parent(f)[0] == fichier and monde.parent(f)[1].startswith("corps#")
    assert monde.parent(a)[0] == fichier                     # `C →hérite→ A` est un renvoi : pas un parent
    assert not hasattr(monde, "roles_de_calque")             # le complément de Cortex est retiré


def test_un_commit_qui_renomme_une_fonction():
    """`renommer_calque` (takalaya D123) : rangé dans la portée de la fonction renommée ; rejoué dans le masque ; le texte d'après ;
    la fenêtre montre le nom neuf (la vue du calque, le chemin des nœuds qu'il contient)."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import resoudre
    from reflexion.taches import tache_de_commit
    paquet = {"sha": "0" * 40, "chemin": "poc/pkg/c.py", "avant": AVANT, "apres": APRES, "message": "renommer ancien",
              "cibles_pytest": []}
    r = tache_de_commit(tk, paquet)
    assert r is not None
    monde, tache = r
    ops = [o for _, morceau in tache["morceaux"] for o in morceau]
    renommages = [o for o in ops if o["op"] == "renommer_calque"]
    assert [o["nom"] for o in renommages] == ["nouveau"]
    ancien = renommages[0]["calque"]
    portee = next(p for p, morceau in tache["morceaux"] if renommages[0] in morceau)
    assert portee == ancien and monde.m.name(ancien) == "ancien"
    env = Environnement(monde, tache)
    try:
        res = resoudre(env, tache)
        assert res["exception"] is None and res["verdict"] == "fait", res
        pas = res["pas"]
        assert all(p["dans_le_masque"] for p in pas), [(p["action"], p["raison"]) for p in pas if not p["dans_le_masque"]]
        k = next(i for i, p in enumerate(pas) if p["action"].startswith("<op> renommer_calque"))
        assert pas[k]["retour"].startswith("ok")
        apres = [p["fenêtre"] for p in pas[k + 1:] if "fenêtre" in p]
        assert any("fonction nouveau" in fenetre for fenetre in apres)
        from reflexion.controles import rendu
        assert rendu(env, "poc/pkg/c.py") == APRES
        assert env.nom_de(ancien) == "nouveau" and monde.m.name(ancien) == "ancien"       # la base ne change pas
    finally:
        env.fermer()
