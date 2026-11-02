"""Tests des tuteurs G4b (suite de G4 : cas 15 sur des sauts réalistes, trou d'une branche sœur, arguments et valeur attendue d'un
test) : un petit cas fabriqué par tuteur."""

import ast

from tuteurs import Exemple, couverture
from tuteurs import g4b_code_execution_suite as s


def _valeurs(options):
    return [o.valeur for o in sorted(options, key=lambda o: -o.score)]


def test_sauts_et_mutation_prouvee():
    # un entier 3 dans un fichier qui écrit aussi 100 et 7 : × 10, + 10, un autre littéral (pas un voisin ± 2) ; 0 ↔ 1 seulement pour 0 et 1
    sauts = s.sauts_d_un_entier(3, {3: 4, 100: 2, 7: 1, 4: 1}, "k")
    assert sauts["fois_dix"] == 30 and sauts["plus_dix"] == 13 and sauts["autre_litteral"] in (7, 100)
    assert "zero_un" not in sauts and "divise_dix" not in sauts
    assert s.sauts_d_un_entier(0, {}, "k") == {"plus_dix": 10, "zero_un": 1}
    assert s.sauts_d_un_entier(25, {}, "k", version=True)["divise_dix"] == 2
    texte = "def f(x):\n    return round(x, 4)\n"
    constante = next(n for n in ast.walk(ast.parse(texte)) if isinstance(n, ast.Constant))
    assert s._remplacer_et_prouver(texte, constante, 40) == "def f(x):\n    return round(x, 40)\n"
    definition = ast.parse("def f():\n    VERSION = 3\n    return VERSION\n").body[0]
    trois = next(n for n in ast.walk(definition) if isinstance(n, ast.Constant))
    assert s._contexte_de_version(definition, trois)


def test_valeur_execution_fermee_sur_le_fichier():
    # `round(x, 40)` au lieu de `round(x, 4)` : la trace dit les décimales de l'attendu (4) ; sans trace, 4 n'est atteint que par le fichier
    ctx = {"valeur_actuelle": "40", "trace": [{"message": "assert 0.6667 == 0.667", "comparaison": {"op": "==", "gauche": "0.66666",
                                                                                                      "droite": "0.6667"}}],
           "entiers_du_fichier": {"4": 3, "2": 1, "40": 1}}
    v = _valeurs(s.tuteur_valeur_execution_fichier(ctx))
    assert v[0] == 4 and 40 not in v
    sans_trace = _valeurs(s.tuteur_valeur_execution_fichier(dict(ctx, trace=[])))
    assert sans_trace[:4] == [41, 39, 42, 38] and 4 in sans_trace
    m = couverture(s.tuteur_valeur_execution_fichier, [Exemple(ctx, 4)])
    assert m["couverture"]["1"] == 1.0


def test_trou_par_la_constante():
    soeurs = [("'DefaultValue'", "default_value"), ("'NoEcho'", "no_echo")]
    ctx = {"constante": "'ParameterKey'", "soeurs": soeurs, "noms_du_fichier": {"self": 5, "value": 4}}
    assert _valeurs(s.tuteur_trou_par_constante(ctx))[0] == "parameter_key"
    # le nom produit (« LatlonOptions ») existe dans le fichier à la casse près : la graphie du fichier est proposée aussi
    ctx = {"constante": "'latlon'", "soeurs": [("'date'", "DateOptions"), ("'double'", "DoubleOptions")],
           "noms_du_fichier": {"LatLonOptions": 1, "DateOptions": 2}}
    assert _valeurs(s.tuteur_trou_par_constante(ctx))[0] == "LatLonOptions"
    # sœurs à entiers en suite (4, 3, 2) : le terme suivant
    ctx = {"constante": "'ERROR'", "soeurs": [("'DEBUG'", "4"), ("'INFO'", "3"), ("'WARN'", "2")], "noms_du_fichier": {}}
    assert _valeurs(s.tuteur_trou_par_constante(ctx))[0] == "1"
    assert s.variantes_de_constante("'samp.client.receiveCall'")["dernier:serpent"] == "receive_call"


def test_arguments_et_valeur_attendue():
    tests = ['assert remove_Occ("hello","l") == "heo"', 'assert remove_Occ("abcda","a") == "bcd"', 'assert remove_Occ("PHP","P") == "H"']
    asserts = [a for t in tests for a in s.assertions_d_egalite(t, "remove_Occ")]
    assert asserts[0]["arguments"] == [(True, "'hello'"), (True, "'l'")] and asserts[0]["attendu"] == "'heo'"
    ctx = {"position": 1, "soeurs": [a["arguments"] for a in asserts[1:]], "defauts": {}, "litteraux_enonce": ["'x'"], "repli": {}}
    v = _valeurs(s.tuteur_arguments_de_test(ctx))
    assert set(v[:2]) == {"'a'", "'P'"} and "'x'" in v
    # un argument nommé et sa valeur par défaut lue dans la signature (sans `self` pour un appel de méthode)
    definition = ast.parse("def lire(self, chemin, strict=False):\n    pass\n").body[0]
    assert s.defauts_d_une_definition(definition, methode=True) == {"1": "False", "kw:strict": "False"}
    appel = ast.parse("x.lire(p, strict=True)").body[0].value
    assert s.arguments_d_un_appel(appel) == {"0": (False, "p"), "kw:strict": (True, "True")}
    ctx = {"position": "kw:strict", "soeurs": [], "defauts": {"kw:strict": "False"}, "repli": {}}
    assert _valeurs(s.tuteur_arguments_de_test(ctx)) == ["False"]
    # la valeur attendue : l'exécution de la fonction dans le bac ; sans exécution, les attendus des sœurs seulement
    code = "def remove_Occ(s, ch):\n    return s.replace(ch, '', 1)[::-1].replace(ch, '', 1)[::-1]\n"
    ctx = {"programme": code, "appel": 'remove_Occ("hello", "l")', "attendus_soeurs": ["'bcd'", "'H'"], "litteraux_enonce": []}
    assert _valeurs(s.tuteur_valeur_attendue(ctx))[0] == "'heo'"
    assert "'heo'" not in _valeurs(s.tuteur_valeur_attendue(dict(ctx, executer=False)))
    assert s.egal_par_valeur("240.0", "240") and not s.egal_par_valeur("'a'", "'b'")
