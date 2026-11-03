"""I1 — le calque des effets (`code_sachable/effets.py`, `effets_bac.py`, `effets_mesure.py`).

Ce que les tests vérifient, sur des valeurs réelles :
- une valeur s'écrit en source et se relit à l'identique sans `eval` (Counter, ensemble, nan, itérateur) ;
- les propriétés d'un couple : `[3, 1, 2]` → `[1, 2, 3]` est « croissant », « même contenu », pas « identité » ;
- le catalogue contient `sorted` et ses variantes `key=sum`, `str.split`, `math.sqrt` ;
- l'exécution dans le bac donne à `sorted` les propriétés « croissant » et « même contenu », à `str.upper` « casse changée » ;
- une petite base des effets écrite dans takalaya puis relue répond `sorted(A, key=sum)` en tête pour MBPP 12 sur trois couples, et
  dans les 5 premières sur un seul couple ;
- la référence instrumentée enregistre l'appel `sorted(M, key=sum)` avec sa clé.
"""

from __future__ import annotations

import collections
import json
import math
import sys
from pathlib import Path

import pytest

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable import effets as ef  # noqa: E402
from code_sachable import effets_mesure as em  # noqa: E402


def test_source_et_relecture():
    for v in [0, -5, 2.5, "a b", [1, [2, 3]], (1,), {"a": 1}, {3, 1}, frozenset({2}), set(), collections.Counter("aab"),
              collections.deque([1, 2]), range(2, 9, 3), None, True]:
        s = ef.source_valeur(v)
        assert s is not None, v
        r = ef.relire(s)
        assert r == v and type(r) is type(v), (v, s, r)
    assert math.isnan(ef.relire(ef.source_valeur(float("nan"))))
    it = ef.relire("iter([1, 2])")
    assert isinstance(it, ef.Iterateur) and list(it) == [1, 2] and ef.source_valeur(it) == "iter([1, 2])"
    with pytest.raises(ValueError):
        ef.relire("__import__('os')")


def test_proprietes_du_couple():
    p = ef.proprietes_du_couple([3, 1, 2], [1, 2, 3], "list")
    assert p["croissant"] and p["même_contenu"] and p["même_longueur"] and p["identité"] is False
    p = ef.proprietes_du_couple([1, 2, 2, 3], [1, 2, 3], "list")
    assert p["dédoublonné"] and p["filtré"] and p["sous_multiensemble"]
    p = ef.proprietes_du_couple("Hello", "HELLO", "str")
    assert p["casse_changée"] and p["même_longueur"]
    p = ef.proprietes_du_couple([4, 5], 9, "int")
    assert p["somme"] and not p["produit"]


def test_catalogue():
    ops = {o.nom: o for o in ef.catalogue()}
    assert "k:sum" in ops["builtins.sorted"].variantes and "r" in ops["builtins.sorted"].variantes
    assert "str.split" in ops and "math.sqrt" in ops and "collections.Counter" in ops and "heapq.nlargest" in ops
    assert ops["str.replace"].arites == (3,)          # receveur, ancien, nouveau ; le 4ᵉ (count) dépasse la borne de 3
    assert ops["builtins.map"].emplacements == ("f", "v")
    assert "builtins.eval" not in ops and "builtins.open" not in ops


@pytest.fixture(scope="module")
def petite_base(tmp_path_factory):
    """Une base des effets limitée à quelques opérations, écrite dans takalaya dans un dossier temporaire."""
    from code_sachable.bac import Bac
    noms = {"builtins.sorted", "list.sort", "builtins.reversed", "builtins.len", "str.upper", "str.lower", "builtins.max",
            "builtins.sum", "builtins.set", "builtins.list"}
    ops = [o for o in ef.catalogue() if o.nom in noms]
    with Bac() as bac:
        variantes = ef.executer_catalogue(ops, bac, journal=lambda *_: None)
    fiches = [ef.tirer_proprietes(v) for v in variantes]
    dossier = tmp_path_factory.mktemp("effets")
    with (dossier / "fiches.jsonl").open("w", encoding="utf-8") as fh:
        for f in fiches:
            fh.write(json.dumps(f, ensure_ascii=False) + "\n")
    freq = {"builtins.sorted": 10.0, "list.sort": 8.0, "clé:sum": 1.0}
    (dossier / "frequences.json").write_text(json.dumps(freq), encoding="utf-8")
    bilan = ef.ecrire_takalaya([f for f in fiches if f["executions"]], variantes, freq, dossier / "effets.rkyv", journal=lambda *_: None)
    return dossier, fiches, bilan


def test_execution_et_proprietes(petite_base):
    _, fiches, bilan = petite_base
    par = {(f["op"], f["variante"]): f for f in fiches}
    assert {"croissant", "même_contenu"} <= set(par[("builtins.sorted", "")]["proprietes"])
    assert "décroissant" in par[("builtins.sorted", "r")]["proprietes"]
    assert "casse_changée" in par[("str.upper", "")]["proprietes"]
    assert "compte" in par[("builtins.len", "")]["proprietes"]
    assert par[("builtins.sorted", "")]["executions"] <= 3 * ef.PAR_VARIANTE      # 60 par arité, au moins 3 par type profond
    assert bilan["refusés"] == {} and bilan["exemples"] > 0


def test_lecture_depuis_takalaya_et_operations_pour(petite_base):
    dossier, _, _ = petite_base
    E = ef.Effets(dossier)
    props, rend, _ = E._lire_takalaya(dossier / "effets.rkyv")
    assert "croissant" in props["builtins.sorted"] and rend["builtins.len"].get("int")
    M = [[[1, 2, 3], [2, 4, 5], [1, 1, 1]], [[1, 2, 3], [-2, 4, -5], [1, -1, 1]], [[5, 8, 9], [6, 4, 3], [2, 1, 4]]]
    r = E.operations_pour_couples([([m], sorted(m, key=sum)) for m in M], k=5)
    assert r[0].texte == "sorted(A, key=sum)" and r[0].toutes_exactes
    r1 = E.operations_pour([[0, 5], [1, 1]], [[1, 1], [0, 5]], k=5)
    assert "sorted(A, key=sum)" in [p.texte for p in r1]
    r2 = E.operations_pour("Hello", "HELLO", k=3)
    assert r2[0].texte == "A.upper()"


def test_trace_d_une_reference():
    from code_sachable.bac import Bac
    code, textes = em.instrumenter("def f(M):\n    return sorted(M, key=sum)")
    assert "_i1_appel(0, sorted, M, key=sum)" in code and textes[0] == "sorted(M, key=sum)"
    tache = {"code": "def f(M):\n    r = sorted(M, key=sum)\n    r.append([9])\n    return r", "setup": "",
             "tests": ["assert f([[1, 2], [0, 0]]) == [[0, 0], [1, 2], [9]]"]}
    with Bac() as bac:
        trace = em.tracer(tache, bac)
    assert trace["tests"] == ["vert"]
    sites = {s["op"]: s for s in em.sites_de_la_trace(trace)}
    s = sites["builtins.sorted"]
    assert s["variante"] == "k:sum" and s["couples"][0]["sortie"] == "[[0, 0], [1, 2]]"
    a = sites["list.append"]
    assert a["couples"][0]["sortie"] == "[[0, 0], [1, 2], [9]]"     # l'effet d'une méthode qui modifie : le receveur après
