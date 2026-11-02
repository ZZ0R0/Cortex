"""Les tuteurs du groupe G1 (code, règles et flux de données), chacun sur un petit cas fabriqué : la règle exacte d'abord, puis les
comptes."""

from __future__ import annotations

from collections import Counter

import pytest

from tuteurs import g1_code_regles as g
from tuteurs import g1_code_regles_takalaya as gt


@pytest.fixture(autouse=True)
def comptes_vides():
    g.utiliser(g.Comptes(), None, {"paires": {}, "fréquents": {}})
    g.BIBLIOTHEQUE = None
    yield
    g.BIBLIOTHEQUE = None


def tri(options):
    return [o.valeur for o in sorted(options, key=lambda o: -o.score)]


def test_cas_1_grammaire_exclut_ce_que_la_regle_refuse():
    class G:
        types = {"appel": 1, "nom": 2, "littéral": 3, "si": 4}

        def permis(self, t, r):
            return ["nom", "littéral", gt.FIN] if (t, r) == ("appel", "argument") else None
    comptes = {("plein", "appel", "argument", "nom"): Counter({gt.FIN: 7, "nom": 3}),
               ("rôle", "appel", "argument"): Counter({"nom": 10, gt.FIN: 8, "littéral": 2}),
               ("tout",): Counter({"nom": 50, "si": 40, gt.FIN: 30, "littéral": 10})}
    gt.utiliser_1(comptes, G())
    options = gt.tuteur_grammaire({"type": "appel", "rôle": "argument", "précédent": "nom"})
    assert tri(options)[0] == gt.FIN
    assert "si" not in tri(options)                       # une instruction n'est jamais un argument
    assert gt.tuteur_grammaire({"type": "appel", "rôle": "corps", "précédent": gt.DEBUT}) == []
    assert "si" in tri(gt.temoin_vocabulaire({"type": "appel", "rôle": "argument", "précédent": "nom"}))


def test_cas_8a_import_par_le_nom():
    F = g.Fichier("import numpy as np\nx = np.zeros(3)\n")
    (ctx, att), = g.evenements_8a(F)
    assert ctx == {"nom": "np", "usage": "attribut:zeros", "relatif": False} and att == "import numpy as np"
    C = g.Comptes()
    for _ in range(9):
        C.ajouter("8a", g.cles_8a(ctx), "import numpy as np")
    C.ajouter("8a", g.cles_8a(ctx), "import numpy")
    g.utiliser(C)
    assert tri(g.tuteur_import(ctx))[0] == "import numpy as np"


def test_cas_8b_appels_a_revisiter():
    avant = "def f(a):\n    return a\n\nx = f(1)\ny = f(2)\nz = g(3)\n"
    apres = "def f(a, b):\n    return a + b\n\nx = f(1, 0)\ny = f(2)\nz = g(3)\n"
    (s,) = gt.sites_changes(avant, apres)
    assert s["fonction"] == "f" and s["ajoutés"] == ["b"] and s["lignes changées"] == [4] and not s["avec défaut"]
    ctx = {"lignes takalaya": [4, 5], "lignes du même nom": [4, 5], "lignes avec un appel": [4, 5, 6]}
    assert tri(gt.tuteur_appels_a_revisiter(ctx)) == [4, 5]
    assert 6 in tri(gt.temoin_appels_a_revisiter(ctx))


def test_cas_9_paires():
    sequences = [("fonction", ("acquire", "compute", "release"))] * 30 + [("fonction", ("compute", "print"))] * 60
    cat = g.catalogue_des_paires(sequences, min_a=10, min_ab=5)
    g.utiliser(catalogue_paires=cat)
    assert tri(g.tuteur_paires({"sorte": "fonction", "élément": "acquire"}))[0] == "release"
    F = g.Fichier("def f(l):\n    l.acquire()\n    x = 1\n    l.release()\n")
    (ctx, att), = g.evenements_9(F)
    assert ctx["élément"] == "acquire" and att == frozenset({"release"})


def test_cas_18_ordre_respecte_les_dependances():
    texte = '"""doc"""\nimport os\nclass B(A):\n    pass\nclass A:\n    pass\n'
    F = g.Fichier(texte)
    m = g.module_18(F)
    assert g.violations_18(m) == 1                       # B lit A, lié plus bas
    permis = g.permis_18(m, (0, 1))
    assert 2 not in permis and 3 in permis                # B n'est permise qu'après A
    C = g.Comptes()
    C.ajouter("18", [("après", "docstring"), ("tout",)], "import")
    g.utiliser(C)
    assert tri(g.tuteur_ordre({"module": m, "écrites": (0,)}))[0] == 1


def test_cas_20_fin_exacte_apres_return():
    F = g.Fichier("def f(a, b) -> int:\n    x = a\n    return x\n")
    evs = g.evenements_20(F)
    assert [a for _, a in evs] == ["continuer", "finir"]
    assert evs[0][0]["non_lus"] == 1 and evs[0][0]["retour_dû"]
    assert tri(g.tuteur_fin(evs[1][0])) == ["finir"]


def test_cas_23_garde_et_flux_none():
    F = g.Fichier("def p(x):\n    if x:\n        return 1\n\ndef q():\n    m = p(3)\n    if m is None:\n        return\n    return m\n")
    (ctx, att), = [e for e in g.evenements_23(F)]
    assert ctx["rend_none"] is True and att == "garde:is None"
    C = g.Comptes()
    for _ in range(5):
        C.ajouter("23", g.cles_23(ctx), "garde:is None")
    C.ajouter("23", [("tout",)], "usage direct", 100)
    g.utiliser(C)
    assert tri(g.tuteur_garde(ctx))[0] == "garde:is None"
    assert tri(g.temoin_garde(ctx))[0] == "usage direct"


def test_cas_25_accumulateur():
    F = g.Fichier("def f(xs):\n    out = []\n    for x in xs:\n        ligne = set()\n        for y in x:\n"
                  "            ligne.add(y)\n        out.append(ligne)\n    return out\n")
    evs = {c["manière"]: a for c, a in g.evenements_25(F)}
    assert evs["add"] == ("set()", "argument") and evs["append"] == ("[]", "renvoi")
    C = g.Comptes()
    C.ajouter("25a", [("tout",)], "[]", 100)
    C.ajouter("25a", [("manière", "add")], "set()", 3)
    g.utiliser(C)
    options = tri(g.tuteur_accumulateur_init({"manière": "add", "fonction": True}))
    assert options[0] == "set()" and "[]" not in options     # `add` exclut une liste


def test_cas_27_portee():
    ctx = {"visibles": {"x": 0, "chemin": 0, "os": 1}, "avant": Counter({"os": 3, "x": 1}), "fichier": Counter({"y": 2}),
           "natifs": Counter({"len": 10})}
    options = tri(gt.tuteur_portee(ctx))
    assert options[:3] == ["os", "x", "chemin"] and "y" not in options
    assert "len" in options and "y" in tri(gt.temoin_portee(ctx))


def test_cas_31_muter_ou_rendre():
    C = g.Comptes()
    C.ajouter("31", [("méthode", "sort")], "instruction", 500)
    C.ajouter("31", [("méthode", "strip")], "valeur", 500)
    g.utiliser(C)
    assert tri(g.tuteur_muter_ou_rendre({"méthode": "sort", "place": "valeur", "cible_est_x": False}))[0] == "sorted(x)"
    assert tri(g.tuteur_muter_ou_rendre({"méthode": "strip", "place": "instruction", "cible_est_x": False}))[0] == "x = x.m()"
    assert tri(g.tuteur_muter_ou_rendre({"méthode": "sort", "place": "instruction", "cible_est_x": False}))[0] == "tel quel"
    F = g.Fichier("s = s.strip()\nl.append(1)\n")
    muts = {c["mutation"]: a for c, a in g.mutations_31(F)}
    assert muts == {"x = x.m()→x.m()": "x = x.m()", "x.m()→x = x.m()": "x.m() seul"}


def test_cas_33_signature_heritee():
    F = g.Fichier("class A:\n    def run(self, n, *args):\n        pass\nclass B(A):\n    def run(self, n, *args):\n        pass\n")
    evs = [(c, a) for c, a in g.evenements_33(F) if c["parents"]]
    (ctx, att), = evs
    assert ctx["parents"] == ["self, n, *args"] and att == "self, n, *args"
    assert tri(g.tuteur_signature(ctx))[0] == att


def test_cas_34_attributs_de_self():
    F = g.Fichier("class A:\n    def __init__(self):\n        self.taille = 1\n        self.nom = 'a'\n"
                  "    def f(self):\n        return self.taille + self.taille + self.taille + self.g()\n    def g(self):\n        return self.nom\n")
    evs = g.evenements_34(F)
    ctx, att = next((c, a) for c, a in evs if a == "taille")
    options = tri(g.tuteur_attributs_self(ctx))
    assert options[0] == "taille" and set(options) >= {"nom", "g", "f", "__init__"}


def test_cas_38_await():
    F = g.Fichier("async def lire():\n    return 1\n\nasync def f():\n    x = await lire()\n    y = len([x])\n"
                  "    t = gather(lire())\n")
    evs = {(c["dernier"], c["place"]): (c, a) for c, a in g.evenements_38(F)}
    ctx, att = evs[("lire", "autre")]
    assert ctx["coroutine"] is True and att == "await"
    assert tri(g.tuteur_await(ctx)) == ["await", "sans await"]
    ctx2, att2 = evs[("lire", "argument")]
    assert att2 == "sans await"
