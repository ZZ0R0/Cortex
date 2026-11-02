"""Le bac d'exécution : faire tourner du code non fiable dans un processus fils borné en temps, sans réseau.

À quoi ça sert : C2 et C3 de PLAN-CODE-CONTRAINTES exécutent trois sortes de code qui ne sont pas celui de Cortex — les solutions et les
assertions de MBPP / HumanEval (téléchargées), les fonctions du corpus (paquets tiers, CommitPackFT) et les programmes énumérés par le
solveur. Aucun ne s'exécute dans le processus qui les lit.

Exemple :
    with Bac() as bac:
        bac.tester(["def f(a, b):\\n    return a + b", "def f(a, b):\\n    return a - b"], ["assert f(1, 2) == 3"])
    → [("vert", ""), ("rouge", "AssertionError")]

Ce qu'il fait : un fils `python -s -P fils_bac.py` lancé sous `unshare -rn` (nouvel espace de noms réseau : seule l'interface `lo`,
éteinte ; vérifié par le test), dans un dossier temporaire vide, `PYTHONHASHSEED=0` (l'ordre d'un `set` de chaînes est le même d'une
exécution à l'autre). Le fils lit une requête JSON par ligne, répond sur un tube à part. Une borne de temps par programme (minuteur
dans le fils) ; si le fils ne répond pas (une boucle en C que le minuteur n'interrompt pas, `10 ** 10 ** 10`), le parent le tue après
la borne du lot, le relance, et rejoue le lot programme par programme pour trouver celui qui bloque (marqué « délai »).
Un fils sert un seul processus de calcul : la règle des ressources (un fils d'exécution à la fois par processus) est tenue.
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FILS = Path(__file__).resolve().parent / "fils_bac.py"
DELAI = 0.5          # secondes par programme et par test (borne du minuteur dans le fils)
LOT = 64             # programmes par requête


class Bac:
    """Un processus fils d'exécution, relancé s'il meurt ou bloque."""

    def __init__(self, delai: float = DELAI, reseau_coupe: bool = True):
        self.delai = delai
        self.reseau_coupe = reseau_coupe
        self.proc: subprocess.Popen | None = None
        self.dossier: str | None = None
        self.relances = 0
        self.programmes = 0

    # --- le fils ---

    def _demarrer(self) -> None:
        self.dossier = tempfile.mkdtemp(prefix="bac-")
        lecture, ecriture = os.pipe()
        cmd = [sys.executable, "-s", "-P", str(FILS), str(ecriture)]
        if self.reseau_coupe:
            cmd = ["unshare", "-rn", *cmd]
        env = {"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "LANG": "C.UTF-8", "OMP_NUM_THREADS": "1",
               "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "HOME": self.dossier}
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     cwd=self.dossier, env=env, pass_fds=(ecriture,), text=True)
        os.close(ecriture)
        self.tube = os.fdopen(lecture, "r", encoding="utf-8")

    def _arreter(self) -> None:
        if self.proc is not None:
            try:
                self.proc.kill()
                self.proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                pass
            try:
                self.tube.close()
            except Exception:  # noqa: BLE001
                pass
            self.proc = None
        if self.dossier:
            shutil.rmtree(self.dossier, ignore_errors=True)
            self.dossier = None

    def __enter__(self) -> "Bac":
        return self

    def __exit__(self, *exc) -> None:
        self._arreter()

    def _requete(self, req: dict, borne: float) -> dict | None:
        """Envoie une requête ; None si le fils n'a pas répondu dans `borne` secondes (il est alors tué)."""
        if self.proc is None or self.proc.poll() is not None:
            self._arreter()
            self._demarrer()
        try:
            self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            self._arreter()
            self.relances += 1
            return None
        fin = time.monotonic() + borne
        while True:
            reste = fin - time.monotonic()
            if reste <= 0:
                break
            pret, _, _ = select.select([self.tube], [], [], reste)
            if pret:
                ligne = self.tube.readline()
                if not ligne:
                    break
                try:
                    rep = json.loads(ligne)
                except ValueError:
                    break
                return rep if isinstance(rep, dict) else None
        self._arreter()
        self.relances += 1
        return None

    # --- les opérations ---

    def tester(self, programmes: list[str], tests: list[str], setup: str = "", arret_au_premier_vert: bool = False) -> list[tuple[str, str]]:
        """Chaque programme suivi de chaque test : [(« vert » | « rouge » | « délai » | « invalide », type d'exception)].

        `arret_au_premier_vert` : la liste s'arrête au premier vert (le solveur n'a besoin que de lui)."""
        sortie: list[tuple[str, str]] = []
        for i in range(0, len(programmes), LOT):
            lot = programmes[i:i + LOT]
            req = {"op": "tests", "programmes": lot, "tests": tests, "setup": setup, "delai": self.delai,
                   "arret_au_premier_vert": arret_au_premier_vert}
            borne = 5.0 + self.delai * (len(tests) + 2) * len(lot)
            rep = self._requete(req, borne)
            if rep is None or "resultats" not in rep:
                # un programme du lot bloque : rejouer un par un
                res = []
                for p in lot:
                    r1 = self._requete({**req, "programmes": [p]}, 5.0 + self.delai * (len(tests) + 2))
                    res.append(tuple(r1["resultats"][0]) if r1 and r1.get("resultats") else ("délai", "fils"))
                    if arret_au_premier_vert and res[-1][0] == "vert":
                        break
            else:
                res = [tuple(r) for r in rep["resultats"]]
            self.programmes += len(res)
            sortie.extend(res)
            if arret_au_premier_vert and any(r[0] == "vert" for r in res):
                break
        return sortie

    def appels(self, programme: str, appels: list[str], chemins: list[str] | None = None,
               delai_programme: float | None = None) -> list[tuple[str, str]] | str:
        """Les valeurs rendues par des expressions d'appel après `exec(programme)` : [(« valeur », repr) | (« exception », type) |
        (« non_littéral », type) | (« délai », «»)] ; une chaîne d'erreur si le programme lui-même échoue. `chemins` : dossiers
        ajoutés à `sys.path` du fils (un paquet du corpus extrait d'une roue) ; `delai_programme` : la borne de l'`exec` du programme
        (ses imports)."""
        dp = delai_programme or self.delai
        rep = self._requete({"op": "appels", "programme": programme, "appels": appels, "delai": self.delai,
                             "chemins": chemins or [], "delai_programme": dp},
                            5.0 + dp + self.delai * (len(appels) + 2))
        if rep is None:
            return "délai"
        if "erreur" in rep:
            return rep["erreur"]
        return [tuple(r) for r in rep["resultats"]]
