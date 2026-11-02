"""Les tuteurs de G1 b (la suite de G1) : chaque branchement sur un petit cas fabriqué — un index de types minuscule écrit à la main
(comme un talon de typeshed), des comptes de successions écrits à la main, une suite d'opérations de commit fabriquée."""

from __future__ import annotations

import ast
from collections import Counter

import pytest

from connaissance import typage as ty
from tuteurs import g1_code_regles as g
from tuteurs import g1b_code_regles_suite as s

TALONS = {
    "re": "class Match:\n    def group(self, i: int = 0) -> str: ...\n"
          "def match(pattern: str, string: str) -> Match | None: ...\n",
    "builtins": "class object:\n    def __eq__(self, o: object) -> bool: ...\n"
                "class str:\n    def strip(self) -> str: ...\n"
                "class list:\n    def sort(self) -> None: ...\n    def append(self, x) -> None: ...\n    def pop(self) -> int: ...\n"
                "class dict:\n    @overload\n    def get(self, key, default: None = None, /) -> int | None: ...\n"
                "    @overload\n    def get(self, key, default: int, /) -> int: ...\n",
    "asyncio": "async def sleep(d: float) -> None: ...\ndef gather(*a) -> Future[tuple]: ...\n",
    "unittest": "class TestCase:\n    def assertEqual(self, a, b) -> None: ...\n    def setUp(self) -> None: ...\n",
}


@pytest.fixture()
def index():
    ix = ty.Index()
    for m, t in TALONS.items():
        ix.ajouter_module(m, t, "typeshed-stdlib", False)
    g.utiliser(g.Comptes(), None, {"paires": {}, "fréquents": {}})
    g.BIBLIOTHEQUE = None
    yield ix
    g.BIBLIOTHEQUE = None


def typer(ix, texte: str):
    F = g.Fichier(texte, "x.py")
    ixp, arbres = s.projet_type(ix, [("pkg.x", texte, False)], "pkg.x")
    return F, s.Typage(ixp, F, "pkg.x", arbres)


def tri(options):
    return [o.valeur for o in sorted(options, key=lambda o: -o.score)]


def test_cas_23_re_match_peut_rendre_none_par_le_type(index):
    F, T = typer(index, "import re\ndef f(p, s, d: dict):\n    m = re.match(p, s)\n    if m:\n        pass\n"
                        "    a = d.get(1)\n    b = d.get(1, 0)\n    print(a, b)\n")
    evs = s.evenements_23_types(F, T)
    faits = {c["producteur"] + str(i): c["c1"] for i, (c, _) in enumerate(evs)}
    assert list(faits.values()) == ["possible", "possible", "jamais"]      # `d.get(1, 0)` : la surcharge à défaut entier
    assert evs[0][0]["rend_none"] is True and evs[0][1] == "garde:v"
    # sans C1, le contexte est exactement celui de G1
    assert [s.contexte_g1_23(c) for c, _ in evs] == [c for c, _ in g.evenements_23(F)]
    C = g.Comptes()
    for _ in range(5):
        C.ajouter("23t", g.cles_23({"producteur": "x.y", "dernier": "y", "rend_none": True}), "garde:v")
    C.ajouter("23t", g.cles_23({"producteur": "x.y", "dernier": "y", "rend_none": False}), "usage direct")
    g.utiliser(C)
    assert tri(s.tuteur_garde_types({"producteur": "a.b", "dernier": "b", "rend_none": True, "c1": "possible"}))[0] == "garde:v"


def test_cas_31_muter_ou_rendre_exact_par_le_type(index):
    F, T = typer(index, "def f(l: list, t: str):\n    y = sorted(l)\n    l.append(1)\n    t = t.strip()\n")
    muts = {c["mutation"]: (c["fait_type"], a) for c, a in s.mutations_31_types(F, T)}
    assert muts["sorted→sort"] == ("rend None", "sorted(x)")
    assert muts["x.m()→x = x.m()"] == ("rend None", "x.m() seul")
    assert muts["x = x.m()→x.m()"] == ("valeur neuve", "x = x.m()")
    for c, a in s.mutations_31_types(F, T):
        assert tri(s.tuteur_muter_ou_rendre_types(c))[0] == a
    assert tri(s.tuteur_muter_ou_rendre_types({"méthode": "strip", "place": "valeur", "cible_est_x": False,
                                               "fait_type": "valeur neuve"})) == ["tel quel"]


def test_cas_34_membres_herites_par_c1(index):
    F, T = typer(index, "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n")
    (ctx, att), = s.evenements_34_types(F, T)
    assert att == "assertEqual" and "assertEqual" in ctx["classe"]["hérités_c1"]
    assert "__eq__" not in ctx["classe"]["hérités_c1"]                     # les membres de `object` ne sont pas offerts
    assert "assertEqual" not in ctx["classe"]["hérités"]                   # G1 ne le savait pas sans takalaya
    assert "assertEqual" in tri(s.tuteur_attributs_self_types(ctx))
    assert ctx["classe"]["producteurs"] == ("unittest.TestCase", "T")


def test_cas_38_coroutine_par_le_type(index):
    F, T = typer(index, "import asyncio\nasync def h():\n    await asyncio.sleep(1)\n    await asyncio.gather(h())\n")
    evs = s.evenements_38_types(F, T)
    assert [(c["appelé"], c["coroutine"], a) for c, a in evs] == [("asyncio.sleep", True, "await"),
                                                                 ("asyncio.gather", "attendable", "await"), ("h", True, "sans await")]
    assert tri(s.tuteur_await_types(evs[0][0]))[0] == "await"
    assert [s.contexte_g1_38(c) for c, _ in evs] == [c for c, _ in g.evenements_38(F)]


class _LecteurFaux:
    """Un calque de successions écrit à la main : après `re.match`, `⟨si.condition⟩` 8 fois, `.group` 2 fois."""

    def attestes(self, sorte, ordre, texte):
        table = {("b", 2, "re.match"): [("⟨si.condition⟩", 8), (".group", 2)],
                 ("b.", 1, "Thread"): [(".start", 9), (".join", 1)]}
        return table.get((sorte, ordre, texte), [])


def test_cas_27_variable_fraiche_rangee_par_c0():
    s.utiliser_successions(_LecteurFaux())
    ctx = {"visibles": {"m": 0, "ligne": 0, "os": 1}, "avant": Counter({"ligne": 3, "os": 2, "m": 1}), "natifs": Counter(),
           "frais": {"m": ("re.match", "match")}, "place": "⟨si.condition⟩"}
    assert s.p_place_apres("re.match", "match", "⟨si.condition⟩") == pytest.approx(0.8 * 10 / 13 + 0.8 * 3 / 13, abs=1e-6)
    assert tri(s.tuteur_portee_successions(ctx))[0] == "m"
    s.utiliser_successions(None)


def test_cas_34_c0_releve_les_attributs_lus_apres_la_base():
    s.utiliser_successions(_LecteurFaux())
    classe = {"init": frozenset(), "ailleurs": frozenset(), "méthodes": frozenset({"run"}), "hérités": frozenset({"join", "start"}),
              "lectures": Counter({"start": 1}), "bases_inconnues": False, "producteurs": ("threading.Thread", "W")}
    ctx = {"classe": classe, "courant": "start", "fichier": Counter()}
    assert tri(s.tuteur_attributs_self_successions(ctx))[0] == "start"
    s.utiliser_successions(None)


def test_cas_18_ordre_d_un_commit_definition_avant_lecture():
    ops = [{"op": "créer", "id": "$1", "type": "nom", "calque": 7, "parties": [], "attributs": {"nom": "readme", "contexte": "lecture"}},
           {"op": "créer", "id": "$2", "type": "appel", "calque": 7, "parties": [["fonction", 50], ["argument#1", "$1"]],
            "attributs": {}},
           {"op": "créer", "id": "$3", "type": "instruction_expression", "calque": 7, "parties": [["valeur", "$2"]], "attributs": {}},
           {"op": "lier", "de": 7, "rôle": "corps#4", "vers": "$3"},
           {"op": "créer", "id": "$4", "type": "nom", "calque": 7, "parties": [], "attributs": {"nom": "readme", "contexte": "écriture"}},
           {"op": "créer", "id": "$5", "type": "littéral", "calque": 7, "parties": [], "attributs": {"texte": "'a'"}},
           {"op": "créer", "id": "$6", "type": "affectation", "calque": 7, "parties": [["cible", "$4"], ["valeur", "$5"]],
            "attributs": {}},
           {"op": "lier", "de": 7, "rôle": "corps#3", "vers": "$6"}]
    info = s.definitions_et_lectures(ops, {"print"})
    assert info["neufs"] == {"readme"}
    assert s.violations_de_creation(list(range(len(ops))), info) == [("readme", 0, 4)]
    ordre = s.ordonner(ops, info)
    assert s.violations_de_creation(ordre, info) == []
    assert ordre.index(7) < ordre.index(3)                                   # la définition est montrée avant la lecture
    avant = s.contraintes_d_ordre(ops, None)
    options = s.tuteur_ordre_commit({"ops": ops, "faites": set(), "info": info, "avant": avant})
    assert 0 not in [o.valeur for o in options] and tri(options)[0] == 4    # la lecture attend ; la définition d'abord
    assert 0 in [o.valeur for o in s.temoin_ordre_commit({"ops": ops, "faites": set(), "avant": avant})]
    assert s.noms_non_definis("print(readme)\n", {"readme"}) == {"readme"}
    assert s.noms_non_definis("readme = 'a'\nprint(readme)\n", {"readme"}) == set()


def test_cas_18_un_corps_n_est_jamais_vide():
    """Un `délier corps#1` puis un `lier corps#1` dans une fonction à une seule instruction : l'ordre proposé lie d'abord."""
    ops = [{"op": "créer", "id": "$1", "type": "passer", "calque": 9, "parties": [], "attributs": {}},
           {"op": "délier", "de": 9, "rôle": "corps#1", "vers": 40},
           {"op": "lier", "de": 9, "rôle": "corps#1", "vers": "$1"}]
    info = s.definitions_et_lectures(ops, set())
    assert s.ordonner(ops, None) == [0, 1, 2] and s.ordonner(ops, info) == [0, 2, 1]


def test_cas_8c_renommer_les_usages_lies():
    avant = "def f(p):\n    x = p + 1\n    return x\n\n\ndef g(p):\n    return p\n\n\ny = f(p=2)\nobj.p = 3\n"
    apres = "def f(chemin):\n    x = chemin + 1\n    return x\n\n\ndef g(p):\n    return p\n\n\ny = f(chemin=2)\nobj.p = 3\n"
    (r,) = s.renommages(avant, apres)
    assert (r["sorte"], r["ancien"], r["nouveau"], r["portée"]) == ("paramètre", "p", "chemin", "f")
    F = g.Fichier(avant)
    attendus = [k for k in s.lignes_renommees(avant, apres, "p", "chemin") if k in s.etendue_du_renommage(F, r)]
    assert attendus == [1, 2, 10]
    exacts, second = s.usages_lies(F, r)
    assert exacts == [1, 2, 10]                                       # ni le `p` de g (lignes 6, 7), ni `obj.p`
    ctx = {"exacts": exacts, "même nom": second, "toutes les lignes du nom": sorted(s.lignes_du_nom(avant, "p"))}
    assert [o.valeur for o in s.tuteur_renommer(ctx)][:3] == [1, 2, 10]
    assert len(s.temoin_renommer(ctx)) == 6


def test_cas_8d_type_de_retour_appelants_qui_emploient():
    avant = "def f():\n    return 1\n\n\na = f()\nf()\nprint(f())\n"
    apres = "def f():\n    return 1, 2\n\n\na, b = f()\nf()\nprint(f()[0])\n"
    fa, fb = ast.parse(avant).body[0], ast.parse(apres).body[0]
    assert s.retour_change(fa, fb)
    emploi, ignore = s.appelants(g.Fichier(avant), "f")
    assert emploi == [5, 7] and ignore == [6]
    options = s.tuteur_type_de_retour({"emploi": emploi, "ignoré": ignore})
    assert [o.valeur for o in sorted(options, key=lambda o: -o.score)] == [5, 7, 6]
