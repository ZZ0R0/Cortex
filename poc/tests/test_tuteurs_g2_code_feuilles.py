"""Tests du groupe G2 des tuteurs (PLAN-TUTEUR §7 : code, remplir les feuilles) — un test par tuteur, sur un petit cas fabriqué.

Les comptes viennent d'un petit « corpus de train » écrit ici ; les exemples d'un autre texte : la même séparation que le banc.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tuteurs import couverture, Exemple  # noqa: E402
from tuteurs import g2_code_feuilles as g2  # noqa: E402

TRAIN = '''
import json, re, os
from pathlib import Path

TAILLE_LOT = 512

def lire(p):
    with open(p, "r") as f:
        return f.read()

def ecrire(p, x):
    with open(p, "w") as f:
        f.write(json.dumps(x, indent=2))
    m = re.match("a", x)
    for k, v in x.items():
        pass
    for ligne in x:
        pass
    for y in x:
        pass
    for i in range(len(x)):
        pass
    if m is None:
        return None
    if len(x) == 0:
        return 0
    try:
        n = int(x)
        d = json.loads(x)
    except ValueError:
        pass
    racine = Path(p)
    if racine.exists():
        print(racine.name)
    print("%s" % x)
    return x[:-1]

def est_vide(x) -> bool:
    return len(x) == 0

def nom_de(x) -> str:
    return f"{x}"
'''


def comptes_du_train(fois: int = 3) -> g2.Comptes:
    c = g2.Comptes()
    for _ in range(fois):
        c.ajouter(g2.evenements_du_fichier(TRAIN, "train.py", pour_compter=True))
    return c


def premiers(options, k=3):
    return [o.valeur for o in sorted(options, key=lambda o: -o.score)[:k]]


def test_litteral_a_une_place():
    c = comptes_du_train()
    ex = g2.evenements_du_fichier('def f(p):\n    return open(p, "w")\n', "dev.py")["7"]
    contexte, attendu = next(e for e in ex if e[0]["appelé"] == "open")
    assert attendu == "'w'"
    opts = g2.tuteur_litteral(contexte, c)
    assert set(premiers(opts, 2)) == {"'r'", "'w'"}
    # le témoin (littéraux du fichier, ici aucun autre) ne propose rien
    assert g2.temoin_litteral(contexte) == []


def test_nom_de_variable_et_de_fonction():
    c = comptes_du_train()
    assert "m" in premiers(g2.tuteur_nom_de_variable({"appelé": "re.match"}, c), 1)
    assert "config" in premiers(g2.tuteur_nom_de_variable({"appelé": "charger_config"}, c), 3)
    opts = g2.tuteur_nom_de_fonction({"sœurs": ["charger_base", "charger_jeu"], "mots du corps": {"modele": 3, "torch": 1},
                                      "paramètres": ["chemin"], "docstring": "", "fichier de test": False}, c)
    assert premiers(opts, 1) == ["charger_modele"]


def test_forme_de_retour_selon_le_type():
    c = comptes_du_train()
    opts = g2.tuteur_forme_de_retour({"annotation": "bool"}, c)
    valeurs = [o.valeur for o in opts]
    assert "comparaison" in valeurs and "f-chaîne" not in valeurs and "littéral:str" not in valeurs
    assert premiers(opts, 1) == ["comparaison"]
    assert "f-chaîne" in [o.valeur for o in g2.tuteur_forme_de_retour({"annotation": "str"}, c)]


def test_boucle_iterable_et_variable():
    c = comptes_du_train()
    opts = g2.tuteur_iterable({"visibles": {"lignes": 1, "chemin": 3}}, c)
    assert premiers(opts, 1)[0] in ("lignes", "range(len(lignes))", "lignes.items()")
    assert "lignes" in premiers(opts, 5)
    assert premiers(g2.tuteur_variable_de_boucle({"gabarit": "{n}", "base": "fichiers"}, c), 1) == ["fichier"]
    assert premiers(g2.tuteur_variable_de_boucle({"gabarit": "{n}.items()", "base": "x"}, c), 1) == ["(k, v)"]
    assert g2.singulier("entries")[0] == "entry" and g2.singulier("parties")[1] == "partie" and g2.singulier("journaux") == ["journal"]


def test_exceptions_selon_les_appels():
    c = comptes_du_train()
    opts = g2.tuteur_exceptions({"appels": ["int"], "noms du fichier": ["json"]}, c)
    assert premiers(opts, 1) == ["ValueError"]
    assert g2.exception_visible("json.JSONDecodeError", {"json"})
    assert not g2.exception_visible("requests.HTTPError", {"json"})


def test_unites():
    opts = g2.tuteur_unites({"unité": "ms", "visibles": {"attente_s": 2, "n": 1, "taille_mo": 1}})
    valeurs = [o.valeur for o in opts]
    assert valeurs[0] == "attente_s * 1000"
    assert "taille_mo" not in valeurs          # autre dimension : exclu
    assert g2.conversion("ms", "s") == "/ 1000" and g2.unite_du_nom("delai_ms") == "ms" and g2.unite_du_nom("ms") is None
    assert g2.temoin_unites({"unité": "ms", "visibles": {"attente_s": 2, "n": 1}})[0].valeur == "n"


def test_operateur_de_comparaison():
    c = comptes_du_train()
    opts = g2.tuteur_operateur({"gauche": "nom", "droite": "None"}, c)
    assert premiers(opts, 1) == ["is"] and set(o.valeur for o in opts) <= {"is", "is not", "==", "!="}
    opts = g2.tuteur_operateur({"gauche": "len()", "droite": "0"}, c)
    assert "is" not in [o.valeur for o in opts] and premiers(opts, 1) == ["=="]


def test_bornes():
    c = comptes_du_train()
    assert g2.decaler_borne("len(x)", -1) == "len(x) - 1"
    assert g2.decaler_borne("len(x) - 1", 1) == "len(x)"
    assert g2.decaler_borne("-1", -1) == "-2"
    opts = g2.tuteur_borne({"site": "tranche:fin", "borne mutée": "-2"}, c)
    assert premiers(opts, 1) == ["-1"]
    assert {o.valeur for o in opts} == {"-2", "-3", "-1"}


def test_constante_nommee():
    c = comptes_du_train()
    ctx = {"valeur": "512", "constantes": {"TAILLE_LOT": "512", "AUTRE": "3"}, "usages dans le fichier": {"TAILLE_LOT": 2}}
    opts = g2.tuteur_constante(ctx, c)
    assert premiers(opts, 1) == ["TAILLE_LOT"] and "AUTRE" not in [o.valeur for o in opts]
    ex = g2.evenements_du_fichier("TAILLE = 512\n\ndef f():\n    a = TAILLE\n    return 512\n", "x.py")["32"]
    assert sorted(a for _, a in ex) == ["TAILLE", "⟨littéral⟩"]


def test_style_et_champ_de_format():
    c = comptes_du_train()
    opts = g2.tuteur_style_de_format({"styles du fichier": {"%": 5, "f": 1}}, c)
    assert premiers(opts, 1) == ["%"]
    assert premiers(g2.tuteur_champ_de_format({"visibles": {"n": 0, "lignes": 1}}), 1) == ["n"]


def test_chemin():
    c = comptes_du_train()
    opts = g2.tuteur_chemin({"producteur": "Path()"}, c)
    assert set(premiers(opts, 2)) == {"exists", "name"}
    assert all(o.valeur in g2.MEMBRES_PATH for o in opts)
    types = g2.types_path_de_la_fonction(*_fonction("def f(x):\n    r = Path(x)\n    g = r / 'a'\n    s = Path(x)\n    s = str(s)\n"))
    assert types == {"r": "Path()", "g": "/"}


def _fonction(texte):
    import ast
    f = ast.parse(texte).body[0]
    return f, g2.noeuds_du_corps(f)


def test_variable_dans_un_argument():
    trou = {"texte_avec_trou": "def trace(task, uuid, args):\n    r = task.name\n    return task.run(⟨TROU⟩)",
            "marque": "⟨TROU⟩", "trou": {"type_parent": "appel", "rôle": "argument#1"},
            "portée": {"fonction": ["task", "uuid", "args", "r"], "lus": [], "englobantes": [], "membres": []},
            "cible": [{"type": "nom", "rôle": "argument#1", "attributs": {}, "enfants": [],
                       "feuilles": [{"clé": "nom", "valeur": "uuid", "sorte": "référence", "origine": "portée"}]}]}
    trou["position"] = trou["texte_avec_trou"].index("⟨TROU⟩")
    ctx = g2.contexte_de_feuille(trou, 0, 0)
    assert ctx["appel"] == "task.run"
    opts = g2.tuteur_variable(ctx)
    # `uuid`, `args` et `r` sont liés et jamais lus : ils viennent avant `task`, déjà lu
    assert set(premiers(opts, 3)) == {"uuid", "args", "r"}
    m = couverture(g2.tuteur_variable, [Exemple(ctx, "uuid")])
    assert m["couverture"]["5"] == 1.0
