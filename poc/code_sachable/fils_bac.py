"""Le processus fils du bac d'exécution (`bac.py`) : il exécute du code non fiable, un programme à la fois, sous une borne de temps.

À quoi ça sert : les solutions et les tests de MBPP, les fonctions du corpus et les programmes que le solveur énumère sont des données,
pas du code de Cortex ; ils ne s'exécutent jamais dans le processus qui les lit. Ce fils est lancé par `bac.Bac` sous `unshare -rn`
(aucune interface réseau), dans un dossier temporaire vide, avec des limites de mémoire (2 Go) et de taille de fichier (10 Mo).

Exemple de requête (une ligne JSON sur l'entrée standard) :
    {"op": "tests", "programmes": ["def f(a, b):\\n    return a + b"], "tests": ["assert f(1, 2) == 3"], "setup": "", "delai": 0.5}
réponse (une ligne JSON sur le descripteur de protocole) : {"resultats": [["vert", ""]]}.

Ce qu'il fait : pour chaque programme, un dictionnaire de globales neuf, `exec` du préambule puis du programme, puis de chaque test sous
`signal.setitimer` ; rend « vert », « rouge » (avec le type de l'exception), « délai » ou « invalide » (le programme ne se compile pas).
L'opération `appels` rend, pour chaque expression d'appel, la valeur écrite par `repr` quand `ast.literal_eval` la relit à l'identique.
Seule la bibliothèque standard est importée (le fils tourne avec `-s -P` : ni site de l'utilisateur, ni dossier du script dans le chemin).
"""

import ast
import io
import json
import os
import resource
import signal
import sys

PROTOCOLE = os.fdopen(int(sys.argv[1]), "w", buffering=1, encoding="utf-8")   # un tube à part, passé par le parent
ENTREE = sys.stdin
_nul = os.open(os.devnull, os.O_WRONLY)
os.dup2(_nul, 1)   # ce que le code écrit sur les descripteurs 1 et 2 ne peut pas se mêler au protocole
os.dup2(_nul, 2)


class Delai(BaseException):
    """Levée par le minuteur ; hérite de BaseException pour qu'un `except Exception` du programme ne l'avale pas."""


def _minuteur(signum, frame):
    raise Delai()


signal.signal(signal.SIGALRM, _minuteur)
try:
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (10 << 20, 10 << 20))
except (ValueError, OSError):
    pass
sys.setrecursionlimit(3000)


def _executer(code, glob, delai):
    signal.setitimer(signal.ITIMER_REAL, delai)
    try:
        exec(code, glob)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def _litteral(valeur):
    """La valeur écrite comme un littéral Python relisible (`repr` relu par `ast.literal_eval` égal à la valeur), sinon None."""
    try:
        texte = repr(valeur)
        if len(texte) > 2000:
            return None
        relu = ast.literal_eval(texte)
        if relu == valeur and type(relu) is type(valeur):
            return texte
    except BaseException:
        return None
    return None


def _tests(req):
    sortie = []
    for prog in req["programmes"]:
        glob = {"__name__": "__bac__"}
        try:
            code_prog = compile(prog, "<programme>", "exec")
        except BaseException as e:  # noqa: BLE001 — tout ce que la compilation lève
            sortie.append(["invalide", type(e).__name__])
            continue
        etat = ["vert", ""]
        try:
            if req.get("setup"):
                _executer(compile(req["setup"], "<setup>", "exec"), glob, req["delai"])
            _executer(code_prog, glob, req["delai"])
            for t in req["tests"]:
                _executer(compile(t, "<test>", "exec"), glob, req["delai"])
        except Delai:
            etat = ["délai", ""]
        except BaseException as e:  # noqa: BLE001 — y compris SystemExit, KeyboardInterrupt levés par le programme
            etat = ["rouge", type(e).__name__]
        sortie.append(etat)
        if req.get("arret_au_premier_vert") and etat[0] == "vert":
            break
    return {"resultats": sortie}


def _appels(req):
    glob = {"__name__": "__bac__"}
    for chemin in req.get("chemins") or []:          # le paquet extrait d'une roue téléchargée (corpus), importable
        if chemin not in sys.path:
            sys.path.append(chemin)
    try:
        _executer(compile(req["programme"], "<programme>", "exec"), glob, req.get("delai_programme", req["delai"]))
    except Delai:
        return {"erreur": "délai"}
    except BaseException as e:  # noqa: BLE001
        return {"erreur": type(e).__name__}
    sortie = []
    for appel in req["appels"]:
        try:
            valeur = None
            code = compile(appel, "<appel>", "eval")
            signal.setitimer(signal.ITIMER_REAL, req["delai"])
            try:
                valeur = eval(code, glob)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            texte = _litteral(valeur)
            sortie.append(["valeur", texte] if texte is not None else ["non_littéral", type(valeur).__name__])
        except Delai:
            sortie.append(["délai", ""])
        except BaseException as e:  # noqa: BLE001
            sortie.append(["exception", type(e).__name__])
    return {"resultats": sortie}


def main():
    for ligne in ENTREE:
        req = json.loads(ligne)
        tampon = io.StringIO()
        sys.stdout, sys.stderr = tampon, tampon
        try:
            rep = _tests(req) if req["op"] == "tests" else _appels(req) if req["op"] == "appels" else {"erreur": "op"}
        except BaseException as e:  # noqa: BLE001
            rep = {"erreur": type(e).__name__}
        finally:
            sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
        PROTOCOLE.write(json.dumps(rep, ensure_ascii=False) + "\n")
        PROTOCOLE.flush()


if __name__ == "__main__":
    main()
