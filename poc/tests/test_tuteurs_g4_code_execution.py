"""Tests des tuteurs G4 (code, exécution et tests) : un petit cas fabriqué par tuteur (docs/PLAN-TUTEUR.md §2, cas 15, 16, 19, 22, 35,
39)."""

import ast

from tuteurs import Exemple, couverture
from tuteurs import g4_code_execution as g


def _valeurs(options):
    return [o.valeur for o in sorted(options, key=lambda o: -o.score)]


def test_valeur_execution_decimales_et_ecart():
    # `round(x, 3)` au lieu de `round(x, 4)` : le test dit `assert 0.667 == 0.6667`.
    ctx = {"valeur_actuelle": "3", "trace": [{"exception": "AssertionError", "message": "assert 0.667 == 0.6667",
                                               "comparaison": {"op": "==", "gauche": "0.667", "droite": "0.6667"}, "locales": []}]}
    v = _valeurs(g.tuteur_valeur_execution(ctx))
    assert v[0] == 4 and 3 not in v
    # `somme(10, 3, 2)` rend 24 au lieu de 36 avec un littéral 2 fautif : l'écart 12 reporté sur le littéral propose 14.
    ctx = {"valeur_actuelle": "2", "trace": [{"message": "assert 24 == 36", "comparaison": {"op": "==", "gauche": "24", "droite": "36"}}],
           "voisins": False}
    v = _valeurs(g.tuteur_valeur_execution(ctx))
    assert v[:2] == [36, 14] and 2 not in v
    # Sans trace : les voisins, le plus fréquent du fichier d'abord.
    ctx = {"valeur_actuelle": "1", "trace": [], "entiers_du_fichier": {"0": 9, "2": 1}}
    assert _valeurs(g.tuteur_valeur_execution(ctx))[:2] == [0, 2]
    m = couverture(g.tuteur_valeur_execution, [Exemple(ctx, 0)])
    assert m["couverture"]["1"] == 1.0


def test_forme_de_test_et_tuteur_test_a_ecrire():
    src = "def test_somme(tmp_path):\n    '''doc'''\n    r = somme(2, 3)\n    assert r == 5\n    assert r > 0\n"
    fn = ast.parse(src).body[0]
    assert g.fonction_testee(fn, {"somme"}) == "somme"
    assert g.forme_de_test(fn, "somme") == ("aff[f] ; assert== ; assert>", "aff[f] ; assert== ; assert>", "(tmp_path)",
                                            "aff[f] → assert==")
    ctx = {"soeurs": ["aff[f] ; assert==", "with_raises[f]", "aff[f] ; assert=="], "repli": {"appel[f]": 10}}
    assert _valeurs(g.tuteur_test_a_ecrire(ctx)) == ["aff[f] ; assert==", "with_raises[f]", "appel[f]"]
    texte = g.instancier_test("aff[f] ; assert==", "relire", ["chemin", "strict"])
    assert "r = relire(⟨chemin⟩, ⟨strict⟩)" in texte and "assert r == ⟨attendu⟩" in texte


def test_branche_soeur_forme_et_feuilles():
    src = ("def f(fmt, x):\n    if fmt == 'json':\n        return to_json(x)\n    elif fmt == 'yaml':\n        return to_yaml(x)\n"
           "    elif fmt == 'csv':\n        return to_csv(x)\n")
    chaines = g.chaines_soeurs(ast.parse(src))
    assert len(chaines) == 1 and chaines[0]["sujet"] == "fmt" and len(chaines[0]["branches"]) == 3
    brs = chaines[0]["branches"]
    assert brs[0]["forme"] == brs[2]["forme"] and brs[2]["feuilles"] == ["to_csv", "x"]
    ctx = {"soeurs": [b["forme"] for b in brs[:2]], "repli": {}}
    assert _valeurs(g.tuteur_branche_soeur(ctx)) == [brs[2]["forme"]]
    assert g.feuilles_par_analogie([b["feuilles"] for b in brs[:2]]) == [g.TROU, "x"]


def test_cas_manquant():
    src = "def f(mode):\n    if mode == 'r':\n        pass\n    elif mode in ('w', 'a'):\n        pass\n    if self.n != 3:\n        pass\n"
    groupes = g.groupes_de_cas(ast.parse(src))
    assert {"fonction": "f", "clé": "mode", "constantes": ["r", "w", "a"]} in groupes
    assert {"fonction": "f", "clé": "n", "constantes": [3]} in groupes
    ctx = {"présentes": ["r", "w"], "ailleurs": [["r", "w", "a"], ["r", "w", "a"], ["r", "rb"], ["x", "y"], [1, 2]]}
    assert _valeurs(g.tuteur_cas_manquant(ctx)) == ["a", "rb", "x", "y"]


def test_docstring_style_et_parametres():
    google = "Somme.\n\nArgs:\n    a (int): le premier.\n    b: le second.\n        suite.\n\nReturns:\n    int"
    numpy = "Somme.\n\nParameters\n----------\na, b : int\n    les termes.\n*args\n    reste.\n\nReturns\n-------\nint"
    sphinx = "Somme.\n\n:param int a: le premier.\n:param b: le second.\n:returns: la somme."
    assert [g.style_de_docstring(d) for d in (google, numpy, sphinx, "À quoi ça sert : x.", "Juste une phrase.")] == \
        ["google", "numpy", "sphinx", "cortex", "libre"]
    assert g.parametres_documentes(google, "google") == ["a", "b"]
    assert g.parametres_documentes(numpy, "numpy") == ["a", "b", "args"]
    assert g.parametres_documentes(sphinx, "sphinx") == ["a", "b"]
    fn = ast.parse("def f(self, x, n=1, *args, k, **kw): pass").body[0]
    dec = g.parametres_declares(fn)
    assert dec == [["x", "pos"], ["n", "défaut"], ["args", "*"], ["k", "kwonly"], ["kw", "**"]]
    opts = _valeurs(g.tuteur_parametres_documentes({"déclarés": dec, "projet": {"sans_étoiles": 5}}))
    assert opts[0] == ("x", "n", "k") and ("x", "n", "args", "k", "kw") in opts
    style = _valeurs(g.tuteur_style_docstring({"fichier": {"cortex": 3}, "projet": {"google": 10}, "repli": {"libre": 100}}))
    assert style[:3] == ["cortex", "google", "libre"]
    assert "Args:\n    a: ⟨…⟩" in g.squelette_docstring("google", ["a"])


def test_cles_symetriques():
    assert g.paires_symetriques(["charger_base", "sauver_base", "autre", "from_dict", "to_dict", "__setstate__", "__getstate__"]) == \
        [("charger_base", "sauver_base"), ("from_dict", "to_dict"), ("__setstate__", "__getstate__")]
    src = ("def charger(d):\n    return d['version'], d.get('pas'), d['notes']\n"
           "def sauver(e):\n    r = {'version': 1, 'pas': e.p}\n    r['notes'] = []\n    return r\n")
    m = ast.parse(src)
    assert g.cles_lues(m.body[0]) == ["version", "pas", "notes"]
    assert g.cles_ecrites(m.body[1]) == ["version", "pas", "notes"]
    r = g.extraire_fichier("p", "a.py", src)
    assert r["paires"] == [{"lectrice": "charger", "écrivaine": "sauver", "lues": ["version", "pas", "notes"],
                            "écrites": ["version", "pas", "notes"]}]
    v = _valeurs(g.tuteur_cles_symetriques({"source": ["version", "pas", "notes"], "déjà": ["version"]}))
    assert v == ["pas", "notes"]


def test_cles_lues_sans_separateur_et_noyau():
    m = ast.parse("def lire(l, d):\n    if \"\\\\t\" in l:\n        return d[\"nom\"]\n")
    assert g.cles_lues(m.body[0]) == ["nom"]
    assert g.noyau_de_test(["aff", "assertEqual[f]", "aff"]) == "assertEqual[f]"
    assert g.noyau_de_test(["appel[f]", "aff"]) == "appel[f] → ∅"
    assert g.lu_dans_la_constante("default_value", "'DefaultValue'") and g.lu_dans_la_constante("SHA1", "'SHA-1'")
    assert g.lu_dans_la_constante("version_10", "'1.0'") and not g.lu_dans_la_constante("x", "'json'")
