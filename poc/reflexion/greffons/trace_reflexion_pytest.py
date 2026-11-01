"""Greffon pytest de la réflexion (PLAN-INTELLIGENCE §6.3 b, §2.5) : la trace de chaque test rouge, en données plutôt qu'en texte.

À quoi ça sert : `lancer_tests` écrit chaque test cassé comme des faits du calque de la tâche (`Environnement.ecrire_les_traces`) ; ces faits
viennent d'ici. Pour un test rouge : l'exception et la première ligne de son message ; les cadres de la trace qui sont dans le projet
(fichier, ligne, fonction), du test vers le point d'échec ; les variables locales du point d'échec (le cadre le plus profond dans le projet :
`frame.f_locals`, 20 au plus, 200 caractères par valeur) ; et, pour une assertion de comparaison, les deux côtés (`pytest_assertrepr_compare`
: la valeur obtenue à gauche, l'attendue à droite).

Exemple (un test `assert somme_suite(10, 3, 2) == 36` qui rend 24) : {"test": "tests/test_calc.py::test_somme", "exception": "AssertionError",
"message": "assert 24 == 36", "cadres": [{"fichier": "poc/tests/test_calc.py", "ligne": 5, "fonction": "test_somme"}], "point": …,
"locales": [], "comparaison": {"op": "==", "gauche": "24", "droite": "36"}}.

Ce qu'il fait : chargé par `-p trace_reflexion_pytest` (son dossier en tête de PYTHONPATH), il ajoute une ligne JSON par test rouge au fichier
que nomme la variable `REFLEXION_TRACE`. Les valeurs sont rendues sans ce qui change d'un lancement à l'autre (les adresses « at 0x… », l'ordre
d'un ensemble) : le même texte rend la même trace.
"""

from __future__ import annotations

import json
import os
import re
import traceback

import pytest

RACINE = os.path.abspath(os.getcwd())          # pytest est lancé depuis la copie de `poc/`
ADRESSE = re.compile(r" at 0x[0-9a-fA-F]+")
LOCALES_MAX = 20
LARGEUR = 200
_COURANT: list = [None]
_COMPARAISONS: dict = {}


def valeur(x, largeur: int = LARGEUR) -> str:
    """Le texte d'une valeur : `repr`, sans adresse, un ensemble trié, coupé à `largeur` caractères."""
    try:
        if isinstance(x, (set, frozenset)) and x:
            texte = "{" + ", ".join(sorted(valeur(e, largeur) for e in x)) + "}"
            if isinstance(x, frozenset):
                texte = f"frozenset({texte})"
        else:
            texte = repr(x)
    except Exception as erreur:  # noqa: BLE001 — un repr qui lève
        texte = f"<repr impossible : {type(erreur).__name__}>"
    texte = ADRESSE.sub(" at 0x…", texte)
    return texte if len(texte) <= largeur else texte[:largeur - 1] + "…"


def dans_le_projet(chemin: str) -> str | None:
    """« poc/pkg/calc.py » pour un fichier de la copie du projet ; rien pour pytest, la bibliothèque standard ou un paquet installé."""
    chemin = os.path.abspath(chemin)
    if not chemin.startswith(RACINE + os.sep) or os.sep + "site-packages" + os.sep in chemin:
        return None
    return "poc/" + os.path.relpath(chemin, RACINE).replace(os.sep, "/")


def pytest_runtest_setup(item):
    _COURANT[0] = item.nodeid


def pytest_assertrepr_compare(config, op, left, right):
    _COMPARAISONS[_COURANT[0]] = {"op": op, "gauche": valeur(left, 120), "droite": valeur(right, 120)}
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    resultat = yield
    rapport = resultat.get_result()
    sortie = os.environ.get("REFLEXION_TRACE")
    if not sortie or call.excinfo is None or not rapport.failed:
        return
    cadres = []
    for frame, ligne in traceback.walk_tb(call.excinfo.tb):
        fichier = dans_le_projet(frame.f_code.co_filename)
        if fichier is not None:
            cadres.append((frame, {"fichier": fichier, "ligne": ligne, "fonction": frame.f_code.co_qualname}))
    locales = []
    if cadres:
        for nom, x in list(cadres[-1][0].f_locals.items()):
            if nom.startswith(("@", "__")):           # les temporaires de la réécriture des assertions, les noms spéciaux
                continue
            locales.append([nom, valeur(x)])
            if len(locales) >= LOCALES_MAX:
                break
    message = str(call.excinfo.value).strip().splitlines()
    ligne = {"test": item.nodeid, "quand": call.when, "exception": call.excinfo.typename,
             "message": (message[0] if message else "")[:LARGEUR], "cadres": [c for _, c in cadres],
             "point": cadres[-1][1] if cadres else None, "locales": locales, "comparaison": _COMPARAISONS.get(item.nodeid)}
    with open(sortie, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
