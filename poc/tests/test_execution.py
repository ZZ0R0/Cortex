"""Le réglage d'exécution : nœud NUMA, fils de calcul, allocateur (`cortex/execution.py`, `lancer.sh`)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cortex import execution

POC = Path(__file__).resolve().parents[1]
LANCEUR = POC / "lancer.sh"

# Le programme lancé par les tests : il écrit son état en JSON.
ECRIRE_ETAT = (f"import sys, json; sys.path.insert(0, {str(POC)!r}); from cortex import execution; "
               "print(json.dumps(execution.etat()))")


def test_liste_de_fils():
    assert execution.lire_liste_de_fils("20-39,60-79") == list(range(20, 40)) + list(range(60, 80))
    assert execution.lire_liste_de_fils("3") == [3]
    assert execution.lire_liste_de_fils("0-1,5\n") == [0, 1, 5]


def test_noeuds_couvrent_les_fils_de_la_machine():
    tous = execution.noeuds()
    fils = [f for liste in tous.values() for f in liste]
    assert len(fils) == len(set(fils))
    assert set(os.sched_getaffinity(0)) <= set(fils)


def _etat_apres(arguments: list[str], environnement: dict | None = None) -> dict:
    sortie = subprocess.run([str(LANCEUR), *arguments, sys.executable, "-c", ECRIRE_ETAT], check=True, capture_output=True,
                            text=True, env={**os.environ, **(environnement or {})})
    return json.loads(sortie.stdout)


def test_lanceur_pose_jemalloc_et_un_fil():
    etat = _etat_apres([])
    attendu = "jemalloc" if Path(execution.JEMALLOC).exists() else "glibc"
    assert etat["allocateur"] == attendu
    assert etat["OMP_NUM_THREADS"] == etat["OPENBLAS_NUM_THREADS"] == etat["MKL_NUM_THREADS"] == "1"


def test_lanceur_garde_les_choix_de_l_appelant():
    environnement = {k: v for k, v in os.environ.items() if k not in execution.VARIABLES_FILS}
    environnement["OMP_NUM_THREADS"] = "8"
    sortie = subprocess.run([str(LANCEUR), "--sans-jemalloc", sys.executable, "-c", ECRIRE_ETAT], check=True, capture_output=True,
                            text=True, env=environnement)
    etat = json.loads(sortie.stdout)
    assert etat["allocateur"] == "glibc"
    assert etat["OMP_NUM_THREADS"] == "8" and etat["OPENBLAS_NUM_THREADS"] == "1"
    sortie = subprocess.run([str(LANCEUR), "--fils-libres", "--sans-jemalloc", sys.executable, "-c", ECRIRE_ETAT], check=True,
                            capture_output=True, text=True, env={k: v for k, v in environnement.items() if k != "OMP_NUM_THREADS"})
    assert json.loads(sortie.stdout)["OPENBLAS_NUM_THREADS"] == ""


def test_lanceur_fixe_un_noeud():
    tous = execution.noeuds()
    noeud = max(tous)
    etat = _etat_apres(["--noeud", str(noeud)])
    fils = execution.lire_liste_de_fils(etat["fils"])
    assert set(fils) <= set(tous[noeud])
    assert etat["politique_memoire"] == f"preferer:{noeud}"


def test_fixer_noeud_dans_un_processus_enfant():
    """Dans un enfant, pour ne pas fixer le processus de pytest lui-même."""
    code = (f"import sys, json; sys.path.insert(0, {str(POC)!r}); from cortex import execution; "
            "fils = execution.fixer_noeud(0, 'preferer'); "
            "print(json.dumps([fils, execution.politique_memoire(), sorted(__import__('os').sched_getaffinity(0))]))")
    fils, (mode, masque), affinite = json.loads(subprocess.run([sys.executable, "-c", code], check=True, capture_output=True,
                                                               text=True).stdout)
    assert fils == affinite and set(fils) <= set(execution.noeuds()[0])
    assert (mode, masque) == (execution.MPOL_PREFERRED, 1)
    code_defaut = (f"import sys, json; sys.path.insert(0, {str(POC)!r}); from cortex import execution; "
                   "execution.poser_politique_memoire(0); execution.poser_politique_memoire(None, 'defaut'); "
                   "print(json.dumps(execution.politique_memoire()))")
    assert json.loads(subprocess.run([sys.executable, "-c", code_defaut], check=True, capture_output=True, text=True).stdout) == [0, 0]


def test_noeud_inconnu():
    with pytest.raises(ValueError):
        execution.fixer_noeud(99)


def test_un_fil_de_calcul_garde_une_variable_posee():
    """Dans un enfant : dans le processus de pytest, l'appel limiterait torch à un fil pour tous les tests suivants."""
    code = (f"import sys, os, json; sys.path.insert(0, {str(POC)!r}); from cortex import execution; "
            "posees = execution.un_fil_de_calcul(); "
            "print(json.dumps([posees, os.environ['OMP_NUM_THREADS'], os.environ['MKL_NUM_THREADS']]))")
    environnement = {k: v for k, v in os.environ.items() if k not in execution.VARIABLES_FILS}
    environnement["OMP_NUM_THREADS"] = "4"
    posees, omp, mkl = json.loads(subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True,
                                                 env=environnement).stdout)
    assert omp == "4" and mkl == "1"
    assert "OMP_NUM_THREADS" not in posees and posees["MKL_NUM_THREADS"] == "1"
