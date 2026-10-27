"""Vérifie le contrôle de la portée contre le code compilé par Python (code_python/verifier.py) : accord sur un fichier difficile,
désaccord détecté quand une règle du schéma est retirée."""
from __future__ import annotations

from pathlib import Path

from code_python.analyseur import Projet, analyser_sources
from code_python.operations import Index
from code_python.schema import Schema, operations_du_schema
from code_python.verifier import VerificationDePortee

SOURCE = '''import re
FORME = re.compile("d")
a = 0
class C:
    a = 1
    b = [a for _ in range(2)]
    c = [k for k in range(a)]
    def m(self):
        return a, super().m(), [self for _ in range(1)]
def f(z, *args, **kw):
    global a
    a = z
    n = 0
    def g():
        nonlocal n
        n += 1
        return (lambda: n + z)()
    y = [w for w in range(3) if (t := w)]
    return g, t, {k: v for k, v in kw.items()}, any(x for x in args if FORME.match(x))
try:
    pass
except ValueError as erreur:
    print(erreur)
'''


def verifier(index: Index) -> VerificationDePortee:
    return VerificationDePortee(index, index.fichier_par_chemin("p/m.py"))


def test_accord_avec_le_bytecode():
    v = verifier(Index(analyser_sources({"p/m.py": SOURCE}).operations()))
    assert v.desaccords == [] and v.verifiees > 50


def test_desaccord_quand_la_regle_de_classe_est_retiree():
    operations = [o for o in operations_du_schema() if o.get("regle") != "invisible_depuis_l_interieur"]
    config = {"racine": Path("/nonexistent"), "dossier": "p", "modules": "p", "exclus": []}
    projet = Projet("essai", config, Schema.depuis(operations)).analyser(sources={"p/m.py": SOURCE.encode()})
    v = verifier(Index(projet.operations()))
    assert len(v.desaccords) == 2          # le `a` de la compréhension et le `a` de la méthode m, résolus vers la classe
    assert all("'a'" in d for d in v.desaccords)
