"""Vérifie le contrôle des modifications (code_python/modification.py) : même programme après un renommage juste, différence détectée
après un renommage faux, partition des occurrences, et refus des noms que Python transformerait."""
from __future__ import annotations

import pytest

from code_python.analyseur import analyser_sources
from code_python.modification import masque_par_une_comprehension, meme_programme, partition
from code_python.operations import Index
from code_python.rendu import appliquer

SOURCE = "def f(a):\n    x = a + 1\n    g = lambda: x * 2\n    return g() + sum(x for x in range(a))\n\n" \
         "def h(x):\n    return x\n\nclass C:\n    def m(self):\n        y = 1\n        return y\n"


def test_renommage_juste_meme_programme_et_renommage_faux_detecte():
    index = Index(analyser_sources({"p/m.py": SOURCE}).operations())
    fichier = index.fichier_par_chemin("p/m.py")
    x_de_f = index.denotations[index.calque("p/m.py", "f")]["x"]
    apres = appliquer(index, fichier, [{"op": "renommer", "noeud": x_de_f, "etiquette": "renomme_x"}])
    assert apres.count(b"renomme_x") == 2          # l'affectation, la lambda (variable libre) ; pas le x de la compréhension ni de h
    avant_code, apres_code = compile(SOURCE, "m", "exec"), compile(apres, "m", "exec")
    assert meme_programme(avant_code, apres_code, "x", "renomme_x", "f") is None
    faux = SOURCE.replace("def h(x):\n    return x", "def h(renomme_x):\n    return renomme_x").replace("x = a + 1", "renomme_x = a + 1")
    faux = faux.replace("lambda: x * 2", "lambda: renomme_x * 2")
    assert meme_programme(avant_code, compile(faux, "m", "exec"), "x", "renomme_x", "f") is not None     # h touché : hors portée
    assert partition(index, "p/m.py") == partition(Index(analyser_sources({"p/m.py": apres}).operations()), "p/m.py")
    assert not masque_par_une_comprehension(index, x_de_f)


def test_compréhension_en_ligne_qui_masque_le_meme_nom():
    """Une compréhension de liste de f lie aussi `x` : Python 3.13 la met dans le code de f (PEP 709), le bytecode change au renommage
    alors que le programme est le même ; le cas est reconnu, et la partition reste le contrôle."""
    source = "def f(a):\n    x = a + 1\n    return x + len([x for x in range(a)])\n"
    index = Index(analyser_sources({"p/m.py": source}).operations())
    x_de_f = index.denotations[index.calque("p/m.py", "f")]["x"]
    apres = appliquer(index, index.fichier_par_chemin("p/m.py"), [{"op": "renommer", "noeud": x_de_f, "etiquette": "renomme_x"}])
    assert apres == source.replace("x = a", "renomme_x = a").replace("return x +", "return renomme_x +").encode()
    assert masque_par_une_comprehension(index, x_de_f)
    assert meme_programme(compile(source, "m", "exec"), compile(apres, "m", "exec"), "x", "renomme_x", "f") is not None
    assert partition(index, "p/m.py") == partition(Index(analyser_sources({"p/m.py": apres}).operations()), "p/m.py")


def test_noms_refuses():
    index = Index(analyser_sources({"p/m.py": SOURCE}).operations())
    fichier = index.fichier_par_chemin("p/m.py")
    y = index.denotations[index.calque("p/m.py", "C.m")]["y"]
    for mauvais in ("__prive", "class", "2x", "a-b"):
        with pytest.raises(ValueError):
            appliquer(index, fichier, [{"op": "renommer", "noeud": y, "etiquette": mauvais}])
    assert b"__dunder__ = 1" in appliquer(index, fichier, [{"op": "renommer", "noeud": y, "etiquette": "__dunder__"}])
