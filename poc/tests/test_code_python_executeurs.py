"""Vérifie les exécuteurs qui écrivent des faits (code_python/executeurs.py, PLAN-AGENT §11.5) : un fait écrit dans la version de la
tâche se relit (et se rend par sa règle), est invalidé quand la fonction de son site change, revient par `rewind_version` ; les règles
statiques typent un littéral, une liste, une variable liée une fois, un paramètre annoté ; le greffon de trace relève le receveur d'un
appel de méthode. Le test se saute si le `.so` V3 manque.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from code_python import vers_v3
from code_python.analyseur import RACINE_POC, analyser_sources
from code_python.executeurs import Faits, type_statique

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")

SOURCE = (
    "def f(texte: str, n):\n"
    "    noms = sorted(n)\n"
    "    a = '-'.join(noms)\n"
    "    b = [].copy()\n"
    "    return texte.strip().lower(), noms.index(a), n.inconnu(), b\n"
)


@pytest.fixture(scope="module")
def base():
    projet = analyser_sources({"poc/m.py": SOURCE}, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    return t


def appels(t):
    return {t.m.render_rules(n): n for f in t.fichiers["essai"] for n in t.noeuds_du_fichier[f] if t.type_de(n) == "appel"}


def test_les_regles_statiques(base):
    t = base
    trouves = {}
    for texte, site in appels(t).items():
        fonction = t.m.part(site, t.role("fonction"))
        if t.type_de(fonction) == "attribut":
            trouves[texte] = type_statique(t, t.m.part(fonction, t.role("objet")))
    assert trouves["'-'.join(noms)"] == ("builtins.str", "littéral")
    assert trouves["[].copy()"] == ("builtins.list", "liste")
    assert trouves["noms.index(a)"] == ("builtins.list", "variable ← natif sorted")
    assert trouves["texte.strip()"] == ("builtins.str", "annotation du paramètre")
    assert trouves["texte.strip().lower()"] == ("builtins.str", "méthode builtins.str.strip")
    assert trouves["n.inconnu()"] is None


def test_un_fait_se_relit_s_invalide_et_revient(base):
    t = base
    m = t.m
    faits = Faits(t, "tâche d'essai")
    v = m.open_version(None)
    site = appels(t)["'-'.join(noms)"]
    fait = faits.ecrire(v, "type_observé", site=site, receveur="builtins.str", appelé="builtins.str.join", exécuteur="trace", version=v,
                        empreinte="0123")
    assert faits.lire(v, "type_observé") == [fait] and faits.lire(m.open_version(None), "type_observé") == []
    assert m.render_rules(fait, v) == f"builtins.str à l'appel '-'.join(noms) (trace, version {v})"
    m.commit_version(v)
    fonction = m.calque_parent(site)
    assert faits.invalider(v, fonction) == 1 and faits.lire(v, "type_observé") == []
    m.rewind_version(v)
    assert faits.lire(v, "type_observé") == [fait]


def test_le_greffon_releve_le_receveur(tmp_path):
    (tmp_path / "test_x.py").write_text("def test_x():\n    assert 'a b'.split() == ['a', 'b']\n")
    sortie = tmp_path / "trace.json"
    env = {**os.environ, "TRACEUR_RACINE": str(tmp_path), "TRACEUR_SORTIE": str(sortie), "PYTHONPATH": str(RACINE_POC)}
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "code_python.traceur_types", "test_x.py"],
                   cwd=tmp_path, env=env, capture_output=True, timeout=120, check=True)
    releves = [r for _, r in json.loads(sortie.read_text())]
    assert {"position": [2, 2, 11, 24], "appelé": "builtins.str.split", "receveur": "builtins.str"} in releves


DEPENDANCE = (
    "def nettoyer(t):\n"
    "    return t.strip()\n"
    "\n"
    "\n"
    "def lire(t):\n"
    "    x = nettoyer(t)\n"
    "    return x.split()\n"
    "\n"
    "\n"
    "def main():\n"
    "    return lire(' a b ').count('a')\n"
    "\n"
    "\n"
    "def autre(t):\n"
    "    return t.upper()\n"
)


def test_l_invalidation_suit_les_appelants():
    """Le type relevé à `x.split()` dans `lire` dépend de `nettoyer` (que `lire` appelle) : une version qui change `nettoyer` le retire, et
    celui de `main` (qui appelle `lire`) ; celui d'`autre`, qui n'appelle rien, reste."""
    projet = analyser_sources({"poc/d.py": DEPENDANCE}, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    m = t.m
    sites = appels(t)
    faits = Faits(t, "tâche de dépendance")
    v = m.open_version(None)
    for texte in ("t.strip()", "x.split()", "lire(' a b ').count('a')", "t.upper()"):
        faits.ecrire(v, "type_observé", site=sites[texte], receveur="builtins.str", exécuteur="trace", version=v, empreinte="0")
    m.commit_version(v)                                            # les faits sont une étape ; l'invalidation, la suivante
    nettoyer = next(c for c in m.calque_path(sites["t.strip()"]) if t.type_de(c) == "fonction")
    assert faits.invalider(v, nettoyer) == 1                        # le site seul
    m.rewind_version(v)
    bilan = faits.invalider_par_dependance(v, {nettoyer})
    assert bilan["retirés"] == 3 and bilan["par distance"] == {0: 1, 1: 1, 2: 1}, bilan
    restants = [m.render_rules(faits.partie(f, "site", v)) for f in faits.lire(v, "type_observé")]
    assert restants == ["t.upper()"]
