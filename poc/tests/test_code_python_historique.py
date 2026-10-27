"""Vérifie l'extraction des modifications de fonctions depuis git (code_python/historique.py), sur un petit dépôt temporaire."""
from __future__ import annotations

import subprocess

from code_python.historique import analyser_commit, commits


def test_fonction_modifiee_interne_et_tests_du_commit(tmp_path):
    def git(*arguments):
        subprocess.run(["git", "-c", "user.name=essai", "-c", "user.email=essai@exemple", *arguments], cwd=tmp_path, check=True,
                       capture_output=True)

    git("init", "-q")
    (tmp_path / "poc" / "tests").mkdir(parents=True)
    module = tmp_path / "poc" / "m.py"
    module.write_text("def f(x):\n    def g(y):\n        return y\n    return g(x)\n\n\ndef h():\n    return 1\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "premier")
    module.write_text("def f(x):\n    def g(y):\n        return y + 1\n    return g(x)\n\n\ndef h():\n    return 1\n\n\n"
                      "def k():\n    return 2\n", encoding="utf-8")
    (tmp_path / "poc" / "tests" / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    assert f(1) == 2\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "g ajoute 1")
    liste = commits(tmp_path)
    assert [c["message"] for c in liste] == ["premier", "g ajoute 1"]
    resultat = analyser_commit(liste[1], tmp_path)
    sortes = {f["nom_qualifie"]: f["sorte"] for f in resultat["fonctions"]}
    assert sortes == {"f.g": "modifiée", "k": "ajoutée"}          # f lui-même n'a pas changé hors de g ; h n'a pas bougé
    g = next(f for f in resultat["fonctions"] if f["nom_qualifie"] == "f.g")
    assert g["avant"].endswith("return y") and g["apres"].endswith("return y + 1") and g["lignes_apres"] == [2, 3]
    assert resultat["fonction_principale"] == {"fichier": "poc/m.py", "nom_qualifie": "f.g"}
    assert resultat["tests"][0]["commande"] == "cd poc && ../.venv/bin/python -m pytest -q tests/test_m.py::test_f"
