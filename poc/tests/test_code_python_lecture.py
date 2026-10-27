"""Vérifie l'affichage lisible des opérations (code_python/lecture.py) : il cite la ligne de l'occurrence et la ligne de sa cible."""
from __future__ import annotations

import random

from code_python.analyseur import analyser_sources
from code_python.lecture import Lecture
from code_python.operations import Index


def test_affichage_d_une_fermeture_et_d_un_import():
    source = "import re\nMOTIF = re.compile('x')\n\n\ndef f(a):\n    b = a\n\n    def g():\n        return b, MOTIF\n    return g\n"
    index = Index(analyser_sources({"p/m.py": source}).operations())
    texte = Lecture(index, index.fichier_par_chemin("p/m.py"), random.Random(0)).afficher()
    assert "l. 1 re (module re) → module_externe re" in texte
    assert "l. 9 b (lecture, dans f.g) → variable b de p/m.py::f (l. 6)" in texte
    assert "l. 9 MOTIF (lecture, dans f.g) → variable MOTIF de p/m.py (l. 2)" in texte
    assert "        | return b, MOTIF" in texte
