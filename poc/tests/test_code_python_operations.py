"""Vérifie le format des opérations (code_python/operations.py) : écriture et relecture jsonl, rôles de rang, index de lecture."""
from __future__ import annotations

from code_python.analyseur import analyser_sources
from code_python.operations import Index, base_du_role, ecrire_jsonl, lire_jsonl, role_de_rang


def test_jsonl_rangs_et_index(tmp_path):
    assert role_de_rang("argument", 2) == "argument#2" and base_du_role("argument#2") == ("argument", 2)
    assert base_du_role("valeur") == ("valeur", None) and base_du_role("a#b") == ("a#b", None)
    operations = analyser_sources({"p/m.py": "def f(a, b):\n    return f(b, a)  # é\n"}).operations()
    ecrire_jsonl(tmp_path / "m.jsonl", operations)
    assert lire_jsonl(tmp_path / "m.jsonl") == operations
    assert "é" in (tmp_path / "m.jsonl").read_text(encoding="utf-8")          # pas d'échappement des accents
    index = Index(operations)
    f = index.calque("p/m.py", "f")
    assert [index.types[c] for c in index.chemin_de_calques(f)] == ["fonction", "fichier", "dossier", "projet"]
    assert sorted(index.denotations[f]) == ["a", "b"] and index.fichier_de(f) == index.fichier_par_chemin("p/m.py")
    appel = index.entrants[f]["appelle"][0]
    assert [r for r, _ in index.parties[appel]] == ["fonction", "argument#1", "argument#2"]
    assert index.textes[index.fichier_par_chemin("p/m.py")].decode() == "def f(a, b):\n    return f(b, a)  # é\n"
