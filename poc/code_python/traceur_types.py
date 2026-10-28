"""Le greffon pytest de l'exécuteur de trace (PLAN-AGENT §11.5) : pendant les tests, chaque site d'appel exécuté dans le dossier suivi est
noté une fois (sa position en octets, l'appelé, le type de son receveur), par `sys.monitoring` (PEP 669, Python 3.12+).

À quoi ça sert : `x.split()` n'est pas résolu par l'analyse statique quand le type de `x` n'est pas connu ; la trace le relève (`x` était
un `str` quand les tests l'ont exécuté). Le relevé devient un fait dans la version de la tâche (`executeurs.py`).
Exemple : `FORME_DATE.fullmatch(base)` (dates.py, ligne 165) → appelé `re.Pattern.fullmatch`, receveur `re.Pattern`.
Ce qu'il fait : `pytest -p code_python.traceur_types` avec `TRACEUR_RACINE` (le dossier suivi) et `TRACEUR_SORTIE` (le fichier json) ;
chaque site est désactivé après son premier passage (le premier type vu seulement : le coût reste celui des tests).
"""

from __future__ import annotations

import json
import os
import sys
import types

OUTIL = 4
_appels: dict[str, dict] = {}


def _decrire(appele, premier=None) -> tuple[str, str | None]:
    """(appelé, type du receveur) : `re.Pattern.fullmatch`, `re.Pattern` ; une fonction libre n'a pas de receveur. Python 3.13 appelle
    `x.split()` sans lier la méthode : l'appelé est `str.split`, le receveur est le premier argument (`premier`)."""
    try:
        if premier is not None and premier is not sys.monitoring.MISSING and getattr(appele, "__self__", None) is None:
            qualifie = getattr(appele, "__qualname__", "")
            if isinstance(appele, (types.MethodDescriptorType, types.WrapperDescriptorType, types.ClassMethodDescriptorType)) or (
                    isinstance(appele, types.FunctionType) and "." in qualifie and qualifie.split(".")[-2] != "<locals>"):
                classe = type(premier)
                receveur = f"{classe.__module__}.{classe.__qualname__}"
                return f"{receveur}.{getattr(appele, '__name__', '?')}", receveur
        soi = getattr(appele, "__self__", None)
        nom = getattr(appele, "__name__", None) or type(appele).__qualname__
        if soi is not None and not isinstance(soi, type(sys)):
            classe = soi if isinstance(soi, type) else type(soi)
            receveur = f"{classe.__module__}.{classe.__qualname__}"
            return f"{receveur}.{nom}", receveur
        if isinstance(appele, type):
            return f"classe {appele.__module__}.{appele.__qualname__}", None
        module = getattr(appele, "__module__", None) or type(appele).__module__
        return f"{module}.{getattr(appele, '__qualname__', nom)}", None
    except Exception:  # noqa: BLE001 — un objet qui refuse d'être décrit
        return "?", None


def _appel(code, offset, appele, premier):
    if not code.co_filename.startswith(os.environ["TRACEUR_RACINE"]):
        return sys.monitoring.DISABLE
    try:
        position = list(code.co_positions())[offset // 2]
    except Exception:  # noqa: BLE001
        position = None
    appele_texte, receveur = _decrire(appele, premier)
    _appels[f"{code.co_filename}|{offset}|{code.co_qualname}"] = {"position": position, "appelé": appele_texte, "receveur": receveur}
    return sys.monitoring.DISABLE


def pytest_configure(config):
    sys.monitoring.use_tool_id(OUTIL, "traceur_types")
    sys.monitoring.register_callback(OUTIL, sys.monitoring.events.CALL, _appel)
    sys.monitoring.set_events(OUTIL, sys.monitoring.events.CALL)


def pytest_unconfigure(config):
    sys.monitoring.set_events(OUTIL, 0)
    with open(os.environ["TRACEUR_SORTIE"], "w", encoding="utf-8") as sortie:
        json.dump(list(_appels.items()), sortie)
