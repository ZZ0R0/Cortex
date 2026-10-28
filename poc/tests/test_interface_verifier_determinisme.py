"""Vérifie que la règle « lieu non donné » (`intellect.interface_verifier.lieux_non_atteints`) ne dépend pas de `PYTHONHASHSEED` : deux
mentions qui finissent au même caractère (« School » de deux lycées) ne se départagent plus par l'ordre d'un ensemble."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROGRAMME = """
from types import SimpleNamespace
from intellect.interface_verifier import lieux_non_atteints
entree = SimpleNamespace(faits=[("Seoul High School", "country", "South Korea"),
                                ("North Marion High School (Oregon)", "country", "United States")])
print(lieux_non_atteints("North Marion High School (Oregon) is in the United States and Seoul High School is in South Korea.", entree))
"""


def test_meme_sortie_pour_toutes_les_graines():
    sorties = {subprocess.run([sys.executable, "-c", PROGRAMME], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parent.parent, env={"PYTHONHASHSEED": str(graine)}).stdout
               for graine in range(8)}
    assert sorties == {"[]\n"}
