"""Tests de I4, la fabrique de tâches (`code_sachable/fabrique.py`) : pureté par l'arbre, fonctions triviales, sortes devinées,
combinaisons d'essai, construction d'une tâche depuis une table d'oracle, et une fonction traitée de bout en bout dans le bac."""

import ast
import random

from code_sachable import fabrique as F


def _module(texte: str):
    arbre = ast.parse(texte)
    return arbre, F.Module(arbre)


def test_purete_accepte_les_modules_purs_et_les_constantes():
    arbre, M = _module(
        "import re\nimport math\n_ESPACES = re.compile(r'\\s+')\nCHIFFRES = '0123456789'\n"
        "def _aide(x):\n    return x * 2\n"
        "def f(s, n):\n    t = _ESPACES.sub(' ', s)\n    return [c for c in t if c in CHIFFRES][:_aide(n)] + [math.floor(n)]\n")
    f = arbre.body[-1]
    raison, fonctions, constantes, imports = F.purete(f, M)
    assert raison is None
    assert fonctions == {"_aide"} and constantes == {"_ESPACES", "CHIFFRES"} and imports == {"re", "math"}
    setup, code = F.mini_programme(arbre, f, M, fonctions, constantes, imports)
    glob = {}
    exec(setup + code, glob)                    # le mini-programme se suffit à lui-même
    assert glob["f"]("a1  b2", 3) == ["1", "2", 3]


def test_purete_refuse_l_etat_et_les_entrees_sorties():
    cas = {
        "import socket\ndef f(x):\n    return socket.gethostbyname(x)\n": "module impur",
        "import os\ndef f(p):\n    return os.listdir(p)\n": "listdir",
        "CACHE = {}\ndef f(x):\n    CACHE[x] = 1\n    return len(CACHE)\n": "constante du module modifiée",
        "L = []\ndef f(x):\n    L.append(x)\n    return L\n": "constante du module modifiée",
        "def f(x):\n    print(x)\n    return x + 1\n": "natif interdit",
        "def f(x):\n    return helper(x) + 1\n": "nom libre",
        "from .autre import g\ndef f(x):\n    return g(x)\n": "nom libre",   # un import relatif : nom non résolu
        "from os import system\ndef f(x):\n    return system(x)\n": "module impur",
    }
    for texte, attendu in cas.items():
        arbre, M = _module(texte)
        raison = F.purete(arbre.body[-1], M)[0]
        assert raison is not None and attendu in raison, (texte, raison)


def test_triviale():
    assert F.triviale(ast.parse("def f(x):\n    return 3\n").body[0]) == "rend une constante"
    assert F.triviale(ast.parse("def f(o):\n    return o.name\n").body[0]) == "rend un attribut"
    assert F.triviale(ast.parse("def f(o):\n    o.x = 1\n").body[0]) == "ne rend rien"
    assert F.triviale(ast.parse("def f(x):\n    return x + 1\n").body[0]) is None


def test_methodes_qui_ne_lisent_pas_leur_objet():
    texte = ("class Lexer:\n    def est_chiffre(self, c):\n        return c in '0123456789'\n"
             "    def lit(self, c):\n        return self.x + c\n    @staticmethod\n    def double(x):\n        return x * 2\n")
    sortie = list(F.fonctions_du_fichier(ast.parse(texte), texte.splitlines(), __import__("collections").Counter()))
    noms = {(g.name, classe, tuple(a.arg for a in g.args.args)) for g, classe in sortie}
    assert noms == {("est_chiffre", "Lexer", ("c",)), ("double", "Lexer", ("x",))}


def test_sortes_et_combinaisons():
    assert F.sortes_du_parametre("n", None, None)[0] == "int"
    assert F.sortes_du_parametre("text", None, None)[0] == "str"
    assert F.sortes_du_parametre("x", "list[str]", None)[0] == "list_str"
    assert F.sortes_du_parametre("sep", None, "','")[0] == "str"
    assert F.combinaisons([["int", "str"], ["str", "int"]], 4) == [("int", "str"), ("int", "int"), ("str", "str"), ("str", "int")]
    rng = random.Random(0)
    assert isinstance(F.valeur_d_essai("list_int", rng), list)


def test_construire_depuis_une_table():
    appels = [f"f({i})" for i in range(30)]
    table = {"appels": appels, "niveaux": ["proche"] * 30, "valeurs": [repr(i * i) for i in range(30)], "tirees": 30,
             "hors_domaine": 0, "non_deterministe": False}
    base = {"id": "x", "entree": "f", "enonce": "square", "code": "def f(x):\n    return x * x\n", "setup": ""}
    t, raison = F.construire(base, table, random.Random(1))
    assert raison == "gardée" and len(t["tests"]) == 3 and 20 <= len(t["tests_caches"]) <= 40
    assert not set(t["tests"]) & set(t["tests_caches"])
    constante = dict(table, valeurs=["1"] * 30)
    assert F.construire(base, constante, random.Random(1))[1] == "sorties presque constantes"
    assert F.construire(base, dict(table, non_deterministe=True), random.Random(1))[1] == "non déterministe"
    # un prédicat (deux sorties) a ses 3 visibles, l'une répète une sortie
    pair = dict(table, valeurs=[repr(i % 2 == 0) for i in range(30)])
    t, raison = F.construire(dict(base, code="def f(x):\n    return x % 2 == 0\n"), pair, random.Random(1))
    assert raison == "gardée" and {a.rsplit("== ", 1)[1] for a in t["tests"]} == {"True", "False"}
    assert F.triviale(ast.parse("def d(a, width):\n    return (a,)\n").body[0]) == "rend ses arguments emballés"


def test_une_fonction_de_bout_en_bout_dans_le_bac():
    from code_sachable.bac import Bac
    c = {"id": "test/f", "entree": "_days_before_year", "parametres": ["year"], "obligatoires": 1, "annotations": [None],
         "defauts": [None], "docstring": "year -> number of days before January 1st of year.", "doctest": [],
         "setup": "", "code": "def _days_before_year(year):\n    y = year - 1\n    return y * 365 + y // 4 - y // 100 + y // 400\n",
         "base": "stdlib", "chemin": "x.py", "projet": "stdlib"}
    with Bac(delai=0.5) as bac:
        t, table, raison = F.traiter_candidate(c, bac)
    assert raison == "gardée"
    assert t["enonce"].startswith("year -> number of days") and t["enonce_source"] == "docstring"
    assert len(t["tests"]) == 3 and len(t["tests_caches"]) >= 20 and len(table["appels"]) >= 200
    glob = {}
    exec(c["code"], glob)
    for a in t["tests"] + t["tests_caches"]:
        exec(a, glob)                            # les assertions sont vraies pour la référence
    # une fonction non déterministe est écartée
    c2 = dict(c, id="test/g", entree="g", code="import random\ndef g(x):\n    return x + random.random()\n")
    with Bac(delai=0.5) as bac:
        assert F.traiter_candidate(c2, bac)[2] == "non déterministe"
