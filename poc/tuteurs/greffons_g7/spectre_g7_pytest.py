"""Greffon pytest du groupe G7 : ce que chaque test exécute, en données (le spectre), et ce que vit la fonction visée.

À quoi ça sert : les tuteurs d'exécution du groupe G7 (cas 2 spectre, 14, 17 b, 19 valeur observée) lisent, pour chaque test d'un fichier :
son issue, les lignes de `poc/` hors `tests/` qu'il exécute, les fonctions qu'il traverse, et pour la fonction visée chaque appel (valeurs
des arguments, lignes exécutées, valeur rendue, appelant) et la suite des valeurs locales qui changent.

Exemple : `G7_SORTIE=/…/x.jsonl G7_CIBLE_FICHIER=ingestion/regles/voisinage.py G7_CIBLE_LIGNES=205-221 pytest -p spectre_g7_pytest
tests/test_voisinage.py` → une ligne JSON par test : {"test": "tests/test_voisinage.py::test_…", "issue": "failed", "exception":
"AssertionError", "message": "assert None == 'brother'", "lignes": {"ingestion/regles/voisinage.py": [12, 13, …]}, "fonctions": […],
"appels": [{"arguments": {"k": "10"}, "lignes": [206, 207, 217], "retour": "None", "appelant": "tests/test_voisinage.py:51"}],
"evenements": [[206, {"k": "10"}], [207, {"pere": "'Robin'"}], …]}.

Ce qu'il fait : `sys.monitoring` (Python ≥ 3.12, outil 4) — événements LINE, PY_START, PY_RETURN ; un emplacement hors du projet est coupé
(DISABLE) dès son premier passage ; un emplacement du projet est noté une fois par test puis coupé, et tout est rallumé
(`restart_events`) au début de chaque test ; la fonction visée n'est jamais coupée (bornes : 3 000 événements, 60 appels par test).
"""

from __future__ import annotations

import json
import os
import re
import sys

import pytest

RACINE = os.path.abspath(os.getcwd())
TESTS = os.path.join(RACINE, "tests") + os.sep
OUTIL = 4
M = sys.monitoring
ADRESSE = re.compile(r" at 0x[0-9a-fA-F]+")
CIBLE = os.path.join(RACINE, os.environ.get("G7_CIBLE_FICHIER", "\0"))
_l = os.environ.get("G7_CIBLE_LIGNES", "0-0").split("-")
CIBLE_DEBUT, CIBLE_FIN = int(_l[0]), int(_l[1])
EVENEMENTS_MAX = 3000
APPELS_MAX = 60
LARGEUR = 60

_etat: dict = {}
_projet: dict = {}          # code → None (hors projet), « chemin » (projet), ou « cible »


def court(x) -> str:
    try:
        t = repr(x)
    except Exception as e:  # noqa: BLE001
        t = f"<repr impossible : {type(e).__name__}>"
    t = ADRESSE.sub(" at 0x…", t)
    return t if len(t) <= LARGEUR else t[:LARGEUR - 1] + "…"


def sorte(code):
    s = _projet.get(code, 0)
    if s != 0:
        return s
    f = code.co_filename
    if not f.startswith(RACINE + os.sep) or os.sep + "site-packages" + os.sep in f:
        s = None
    elif f == CIBLE and CIBLE_DEBUT <= code.co_firstlineno <= CIBLE_FIN:
        s = "cible"
    elif f.startswith(TESTS):
        s = None
    else:
        s = os.path.relpath(f, RACINE)
    _projet[code] = s
    return s


def sur_ligne(code, ligne):
    s = sorte(code)
    if s is None:
        return M.DISABLE
    e = _etat
    if not e:
        return M.DISABLE
    if s == "cible":
        e["lignes"].setdefault(os.path.relpath(code.co_filename, RACINE), set()).add(ligne)
        if e["pile"]:
            e["pile"][-1]["lignes"].add(ligne)
        if len(e["evenements"]) < EVENEMENTS_MAX:
            cadre = sys._getframe(1)
            avant = e["locales"].setdefault(id(cadre), {})
            changees = {}
            for k, v in list(cadre.f_locals.items()):
                r = court(v)
                if avant.get(k) != r:
                    changees[k] = r
                    avant[k] = r
            e["evenements"].append([ligne, changees])
        return None
    e["lignes"].setdefault(s, set()).add(ligne)
    return M.DISABLE


def sur_debut(code, offset):
    s = sorte(code)
    if s is None:
        return M.DISABLE
    e = _etat
    if not e:
        return M.DISABLE
    e["fonctions"].add(f"{s}::{code.co_qualname}" if s != "cible" else f"{os.path.relpath(code.co_filename, RACINE)}::{code.co_qualname}")
    if s == "cible":
        cadre = sys._getframe(1)
        appelant = cadre.f_back
        n = code.co_argcount + code.co_kwonlyargcount
        args = {k: court(cadre.f_locals.get(k)) for k in code.co_varnames[:n]}
        lieu = (f"{os.path.relpath(appelant.f_code.co_filename, RACINE)}:{appelant.f_lineno}:{appelant.f_code.co_qualname}"
                if appelant is not None else "")
        e["pile"].append({"arguments": args, "lignes": set(), "retour": None, "appelant": lieu})
        return None
    return M.DISABLE


def sur_retour(code, offset, valeur):
    s = sorte(code)
    if s != "cible":
        return M.DISABLE
    e = _etat
    if not e or not e["pile"]:
        return None
    appel = e["pile"].pop()
    appel["retour"] = court(valeur)
    if len(e["appels"]) < APPELS_MAX:
        e["appels"].append({**appel, "lignes": sorted(appel["lignes"])})
    e["locales"].pop(id(sys._getframe(1)), None)
    return None


def pytest_configure(config):
    try:
        M.use_tool_id(OUTIL, "g7")
    except ValueError:
        pass
    M.register_callback(OUTIL, M.events.LINE, sur_ligne)
    M.register_callback(OUTIL, M.events.PY_START, sur_debut)
    M.register_callback(OUTIL, M.events.PY_RETURN, sur_retour)
    M.set_events(OUTIL, M.events.LINE | M.events.PY_START | M.events.PY_RETURN)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    _etat.clear()
    _etat.update(lignes={}, fonctions=set(), pile=[], appels=[], evenements=[], locales={}, issue="passed", exception=None,
                 message=None)
    M.restart_events()
    yield
    e = dict(_etat)
    _etat.clear()
    sortie = os.environ.get("G7_SORTIE")
    if not sortie:
        return
    ligne = {"test": item.nodeid, "issue": e["issue"], "exception": e["exception"], "message": e["message"],
             "lignes": {k: sorted(v) for k, v in e["lignes"].items()}, "fonctions": sorted(e["fonctions"]),
             "appels": e["appels"], "evenements": e["evenements"]}
    with open(sortie, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    resultat = yield
    rapport = resultat.get_result()
    if _etat and rapport.failed and _etat.get("issue") == "passed":
        _etat["issue"] = "failed"
        if call.excinfo is not None:
            _etat["exception"] = call.excinfo.typename
            m = str(call.excinfo.value).strip().splitlines()
            _etat["message"] = ADRESSE.sub(" at 0x…", m[0] if m else "")[:200]
    elif _etat and rapport.skipped and _etat.get("issue") == "passed":
        _etat["issue"] = "skipped"
