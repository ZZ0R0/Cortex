"""Tests du groupe G2 b (la suite de G2) : la combinaison réseau × tuteur, les types de C1 (cas 21, 37), les noms neufs d'un commit (cas 10)."""

import math

import numpy as np

from tuteurs import g2b_code_feuilles_suite as s


def test_sorte_de_feuille_lue_sur_le_squelette():
    sq = [{"type": "appel", "attributs": {}, "feuilles": []},
          {"type": "nom", "attributs": {"contexte": "lecture"}, "feuilles": [{"clé": "nom"}]},
          {"type": "nom", "attributs": {"contexte": "écriture"}, "feuilles": [{"clé": "nom"}]},
          {"type": "littéral", "attributs": {"sorte": "NoneType"}, "feuilles": [{"clé": "texte"}]},
          {"type": "attribut", "attributs": {"contexte": "lecture"}, "feuilles": [{"clé": "nom"}]},
          {"type": "littéral", "attributs": {"sorte": "str"}, "feuilles": [{"clé": "texte"}]}]
    assert [s.sorte_de_feuille(sq, i, "nom" if i != 3 and i != 5 else "texte") for i in range(1, 6)] == \
        ["référence", "définition", "constante", "attribut", "chaîne"]


def test_choisir_combine_le_reseau_et_le_tuteur():
    valeurs = ["task", "uuid", None]                 # le dernier candidat est ⟨ailleurs⟩
    reseau = np.array([2.0, 1.7, 0.1])
    tuteur = {"uuid": 2.0, "task": 0.0, "args": 1.0}
    assert s.choisir(s.Politique("réseau seul"), reseau, valeurs, tuteur) == 0
    assert s.choisir(s.Politique("λ=1", lam=1.0), reseau, valeurs, tuteur) == 1
    assert s.choisir(s.Politique("tuteur seul", seul=True), reseau, valeurs, tuteur) == 1
    # la coupe à 1 : seul `uuid` (premier du tuteur) et ⟨ailleurs⟩ restent permis
    assert s.choisir(s.Politique("coupe 1", coupe=1), reseau, valeurs, tuteur) == 1
    # le tuteur n'intervient pas hors de ses sortes
    assert s.choisir(s.Politique("λ=1", lam=1.0), reseau, valeurs, tuteur, sorte="chaîne") == 0
    # sans option du tuteur qui corresponde, « tuteur seul » répond ⟨ailleurs⟩
    assert s.choisir(s.Politique("tuteur seul", seul=True), reseau, ["a", "b", None], tuteur) == 2
    lp = s.log_probas_du_tuteur({"a": 2.0, "b": 0.0}, 1.0)
    assert math.isclose(math.exp(lp["a"]) + math.exp(lp["b"]), 1.0)
    assert s.rangs_du_tuteur({"a": 1.0, "b": 3.0}) == {"b": 0, "a": 1}


def test_noms_neufs_et_message():
    avant = "def charger_base(chemin):\n    return open(chemin).read()\n"
    apres = avant + "\ndef charger_modele(chemin):\n    modele = torch.load(chemin)\n    return modele\n"
    ev = s.noms_neufs_d_un_commit(avant, apres, "x.py", "Charger le modèle depuis le disque")
    assert [a for _, a in ev["10b"]] == ["charger_modele"]
    assert [a for _, a in ev["10a"]] == ["modele"]
    ctx, att = ev["10b"][0]
    assert ctx["sœurs"] == ["charger_base"]
    mots, ids = s.mots_du_message("Add `load_config` helper and getConfig, retry on timeout")
    assert "load_config" in ids and "getConfig" in ids and "retry" in mots and "the" not in mots
    opts = [o.valeur for o in s.tuteur_nom_de_fonction_message(ctx, s.g2.Comptes())]
    assert "charger_modele" in opts[:5]
    assert s.joindre(["load", "config"], "chameau", "get") == "getLoadConfig"
    assert s.style_des_noms(["getUser", "setUser", "x"]) == "chameau"


def test_forme_permise_c1_et_index_leger():
    ix = s.IndexLeger({"pathlib.Path": ["pathlib.Path", "pathlib.PurePath", "builtins.object"],
                       "builtins.str": ["builtins.str", "typing.Sequence", "builtins.object"],
                       "builtins.bool": ["builtins.bool", "builtins.int", "builtins.object"],
                       "builtins.int": ["builtins.int", "builtins.object"]})
    assert not s.forme_permise_c1(ix, "Path", {"pathlib.Path"}, False, "littéral:str")
    assert s.forme_permise_c1(ix, "Path", {"pathlib.Path"}, False, "appel")
    assert not s.forme_permise_c1(ix, "Path", {"pathlib.Path"}, False, "constante:None")
    assert s.forme_permise_c1(ix, "Optional", {"pathlib.Path"}, True, "constante:None")
    assert s.forme_permise_c1(ix, "float", {"builtins.float"}, False, "littéral:int")      # tour numérique
    assert s.compatible(ix, {"builtins.bool"}, {"builtins.int"})


def test_evenements_c1_sur_un_petit_index():
    from connaissance import typage
    index = typage.Index()
    index.ajouter_module("pathlib", "class PurePath:\n    def with_suffix(self, s: str) -> 'PurePath': ...\n"
                                    "class Path(PurePath):\n    def exists(self) -> bool: ...\n", "typeshed-stdlib", False)
    texte = ("from pathlib import Path\n"
             "class Base:\n"
             "    def __init__(self, racine: Path):\n"
             "        self.racine = racine\n"
             "    def ok(self) -> bool:\n"
             "        return self.racine.exists()\n"
             "    def chemin(self, racine: Path) -> Path:\n"
             "        p = racine\n"
             "        return p\n")
    an = s.analyser_un_fichier(index, "commitpackft", "depot/mod.py", texte)
    ev = s.evenements_c1(an, texte)
    p37 = [(c["producteur"], c["voie"], a) for c, a in ev["37"]]
    assert ("self.x (paramètre annoté)", "C1 seul", "exists") in p37
    r21 = {c["ligne"]: (c["annotation"], c["types"], c["nom compatible"], a) for c, a in ev["21"]}
    assert r21[9] == ("Path", ["pathlib.Path"], "oui", "nom")
