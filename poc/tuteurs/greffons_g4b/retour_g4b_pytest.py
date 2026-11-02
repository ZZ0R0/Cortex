"""Greffon pytest de G4b : les valeurs locales d'UNE fonction au moment où elle rend (pour la mutation `renvoi` du cas 15).

À quoi ça sert : le greffon de P4 (`reflexion/greffons/trace_reflexion_pytest.py`) écrit les variables locales du point d'échec — le test,
le plus souvent. Pour une mutation `return total` → `return x`, la valeur attendue par le test (`droite`) est portée par une variable de la
fonction fautive au moment de son `return`, pas par une variable du test. Ce greffon, à côté de celui de P4 (rien n'est modifié dans
`poc/reflexion/`), écrit ces valeurs-là.

Exemple : cible `poc/calc.py`, fonction `somme`, ligne 7 (`return x`) ; le test appelle `somme(10, 3, 2)` → une ligne JSON
{"test": "tests/test_calc.py::test_somme", "rendu": "2", "locales": [["total", "36"], ["x", "2"], …]}.

Ce qu'il fait : chargé par `-p retour_g4b_pytest` (son dossier en tête de PYTHONPATH) ; lit la cible dans `G4B_RETOUR_FICHIER`
(« poc/… »), `G4B_RETOUR_NOM` (le nom de la fonction, dernier segment) et `G4B_RETOUR_LIGNE` (une ligne du corps, celle du `return`) ;
pendant chaque test, `sys.setprofile` voit les événements « return » ; pour le code de la cible (même fichier, même nom, la ligne dans
le code), il garde la valeur rendue et 20 locales (200 caractères chacune, sans adresse) ; au plus 5 retours par test ; écrit une ligne
JSON par test dans `G4B_RETOUR_SORTIE`.
"""

from __future__ import annotations

import json
import os
import re
import sys

import pytest

ADRESSE = re.compile(r" at 0x[0-9a-fA-F]+")
FICHIER = os.environ.get("G4B_RETOUR_FICHIER", "").removeprefix("poc/")
NOM = os.environ.get("G4B_RETOUR_NOM", "")
LIGNE = int(os.environ.get("G4B_RETOUR_LIGNE", "0") or 0)
SORTIE = os.environ.get("G4B_RETOUR_SORTIE")
RETOURS_MAX = 5
_CODES: dict = {}


def valeur(x, largeur: int = 200) -> str:
    try:
        texte = repr(x)
    except Exception as erreur:  # noqa: BLE001 — un repr qui lève
        texte = f"<repr impossible : {type(erreur).__name__}>"
    texte = ADRESSE.sub(" at 0x…", texte)
    return texte if len(texte) <= largeur else texte[:largeur - 1] + "…"


def _est_cible(code) -> bool:
    if code not in _CODES:
        _CODES[code] = (code.co_name == NOM and code.co_filename.replace(os.sep, "/").endswith("/" + FICHIER)
                        and any(l == LIGNE for _, _, l in code.co_lines()))
    return _CODES[code]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    retours: list = []

    def profil(frame, evenement, argument):
        if evenement == "return" and len(retours) < RETOURS_MAX and _est_cible(frame.f_code):
            locales = [[n, valeur(v)] for n, v in list(frame.f_locals.items())[:20] if not n.startswith("__")]
            retours.append({"rendu": valeur(argument), "locales": locales})

    ancien = sys.getprofile()
    sys.setprofile(profil)
    try:
        yield
    finally:
        sys.setprofile(ancien)
        if SORTIE:
            with open(SORTIE, "a", encoding="utf-8") as f:
                f.write(json.dumps({"test": item.nodeid, "retours": retours}, ensure_ascii=False) + "\n")
