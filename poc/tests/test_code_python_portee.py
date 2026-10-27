"""Vérifie la résolution des noms de l'analyseur Python (code_python/portee.py) sur les exemples de takalaya/V3.md F2 et la portée LEGB."""
from __future__ import annotations

from code_python.analyseur import analyser_sources
from code_python.operations import Index
from code_python.schema import Schema, operations_du_schema


def indexer(sources: dict[str, str]) -> Index:
    return Index(analyser_sources(sources).operations())


def occurrences(index: Index, nom: str, calque: int, contexte: str | None = None) -> list[int]:
    """Les occurrences `nom` écrites dans ce calque."""
    return [n for n, t in index.types.items() if t == "nom" and index.attributs[n]["nom"] == nom and index.calque_de[n] == calque
            and (contexte is None or index.attributs[n]["contexte"] == contexte)]


def cible(index: Index, occurrence: int) -> int:
    return index.sortants[occurrence]["référence"][0]


def test_les_deux_b_de_calcul_et_de_double():
    """V3 F2 : `b` de calcul ≠ `b` de double ; la même ligne a la même forme par étiquettes (matching les retrouve toutes les deux)."""
    index = indexer({"p/m.py": "def calcul(a):\n    b = a * 2\n    return b\n\n\ndef double(a):\n    b = a * 2\n    return b\n"})
    calcul, double = index.calque("p/m.py", "calcul"), index.calque("p/m.py", "double")
    b_calcul, b_double = index.denotations[calcul]["b"], index.denotations[double]["b"]
    assert b_calcul != b_double
    assert {cible(index, o) for o in occurrences(index, "b", calcul)} == {b_calcul}
    assert {cible(index, o) for o in occurrences(index, "b", double)} == {b_double}
    affectations = [n for n, t in index.types.items() if t == "affectation"]
    assert len(affectations) == 2 and index.forme(affectations[0]) == index.forme(affectations[1])
    assert index.calque_de[affectations[0]] != index.calque_de[affectations[1]]


def test_forme_date_resolu_depuis_est_date():
    """Le FORME_DATE lu dans est_date (le vrai poc/ingestion/dates.py) renvoie au symbole FORME_DATE du fichier dates.py."""
    from pathlib import Path
    source = (Path(__file__).resolve().parent.parent / "ingestion" / "dates.py").read_text(encoding="utf-8")
    index = indexer({"p/ingestion/dates.py": source})
    fichier = index.fichier_par_chemin("p/ingestion/dates.py")
    est_date = index.calque("p/ingestion/dates.py", "est_date")
    lus = occurrences(index, "FORME_DATE", est_date, "lecture")
    assert len(lus) == 1 and cible(index, lus[0]) == index.denotations[fichier]["FORME_DATE"]
    assert index.types[index.denotations[fichier]["FORME_DATE"]] == "variable"
    assert "FORME_DATE" not in index.denotations[est_date]          # pas de dénotation locale : trouvé en remontant
    base = occurrences(index, "base", est_date, "lecture")
    assert index.types[cible(index, base[0])] == "paramètre"


def test_portee_de_classe_invisible_depuis_les_methodes():
    """Un nom du corps d'une classe n'est pas vu depuis ses méthodes ni depuis ses compréhensions (sauf la première source)."""
    source = ("a = 'fichier'\n"
              "class C:\n"
              "    a = 'classe'\n"
              "    b = [a for _ in range(2)]\n"
              "    c = [k for k in range(len(a))]\n"
              "    def m(self):\n"
              "        return a\n")
    index = indexer({"p/m.py": source})
    fichier, classe = index.fichier_par_chemin("p/m.py"), index.calque("p/m.py", "C")
    a_fichier, a_classe = index.denotations[fichier]["a"], index.denotations[classe]["a"]
    methode = index.calque("p/m.py", "C.m")
    assert [cible(index, o) for o in occurrences(index, "a", methode)] == [a_fichier]
    comprehensions = sorted((c for c in index.est_calque if index.types[c] == "compréhension"), key=lambda c: index.etendues[c][1])
    assert [cible(index, o) for o in occurrences(index, "a", comprehensions[0])] == [a_fichier]
    # la source de la première clause est lue dans la classe : `len(a)` est écrit dans le calque de la classe
    assert a_classe in [cible(index, o) for o in occurrences(index, "a", classe, "lecture")]


def test_une_comprehension_a_sa_propre_portee():
    source = "x = 10\ny = [x for x in range(x)]\nz = x\n"
    index = indexer({"p/m.py": source})
    fichier = index.fichier_par_chemin("p/m.py")
    comprehension = next(c for c in index.est_calque if index.types[c] == "compréhension")
    x_comprehension, x_fichier = index.denotations[comprehension]["x"], index.denotations[fichier]["x"]
    assert x_comprehension != x_fichier
    assert {cible(index, o) for o in occurrences(index, "x", comprehension)} == {x_comprehension}
    # `range(x)` (la première source) et `z = x` lisent le x du fichier
    assert [cible(index, o) for o in occurrences(index, "x", fichier, "lecture")] == [x_fichier, x_fichier]


def test_global_nonlocal_et_morse():
    source = ("COMPTE = 0\n"
              "def compter():\n"
              "    global COMPTE\n"
              "    COMPTE += 1\n"
              "def exterieur():\n"
              "    n = 0\n"
              "    def interieur():\n"
              "        nonlocal n\n"
              "        n += 1\n"
              "    total = [y := v for v in range(3)]\n"
              "    return n, y\n")
    index = indexer({"p/m.py": source})
    fichier = index.fichier_par_chemin("p/m.py")
    compter, exterieur = index.calque("p/m.py", "compter"), index.calque("p/m.py", "exterieur")
    interieur = index.calque("p/m.py", "exterieur.interieur")
    assert {cible(index, o) for o in occurrences(index, "COMPTE", compter)} == {index.denotations[fichier]["COMPTE"]}
    assert index.denotations[compter]["COMPTE"] == index.denotations[fichier]["COMPTE"]     # `global` = une dénotation
    assert {cible(index, o) for o in occurrences(index, "n", interieur)} == {index.denotations[exterieur]["n"]}
    comprehension = next(c for c in index.est_calque if index.types[c] == "compréhension")
    assert "y" not in index.denotations[comprehension] and "y" in index.denotations[exterieur]     # PEP 572


def test_les_regles_sont_des_donnees():
    """Retirer la règle `invisible_depuis_l_interieur` du schéma change la résolution : `a` lu dans la méthode va à la classe."""
    from code_python.analyseur import Projet
    from pathlib import Path
    operations = [o for o in operations_du_schema() if o.get("regle") != "invisible_depuis_l_interieur"]
    config = {"racine": Path("/nonexistent"), "dossier": "p", "modules": "p", "exclus": []}
    source = b"a = 1\nclass C:\n    a = 2\n    def m(self):\n        return a\n"
    index = Index(Projet("essai", config, Schema.depuis(operations)).analyser(sources={"p/m.py": source}).operations())
    methode, classe = index.calque("p/m.py", "C.m"), index.calque("p/m.py", "C")
    assert [cible(index, o) for o in occurrences(index, "a", methode)] == [index.denotations[classe]["a"]]


def test_natif_implicite_et_non_resolu():
    index = indexer({"p/m.py": "print(__name__, inconnu)\nclass D:\n    def m(self):\n        return __class__\n"})
    fichier = index.fichier_par_chemin("p/m.py")
    imprimer = occurrences(index, "print", fichier)[0]
    assert index.types[cible(index, imprimer)] == "natif"
    assert index.attributs[cible(index, occurrences(index, "__name__", fichier)[0])].get("implicite")
    assert index.attributs[occurrences(index, "inconnu", fichier)[0]]["résolution"] == "non_résolu"
    methode = index.calque("p/m.py", "D.m")
    assert cible(index, occurrences(index, "__class__", methode)[0]) == index.calque("p/m.py", "D")
