"""Le banc de vitesse du réseau du pilote sur le code (PLAN-REFLEXION §4 : un pas < 5 ms ; §14) : le coût du réseau seul, pas par pas, sur
des pas réels des démonstrations (l'état, les nœuds hors de l'état, chaque décision et ses candidats), choix forcés sur ceux du solveur.

À quoi ça sert : en boucle fermée, le coût d'un pas mêle l'environnement (fenêtre, masque, exécution), l'état du pilote et le réseau, et
dépend de la charge de la machine (12 ouvriers, d'autres chantiers). Ici seul le réseau tourne, sur un fil, dans un processus : la même
suite d'appels que `Pilote.agir_rapide` (un `Pas` par pas, `ajouter` puis `scorer` ou `vecteurs` par décision), ou `PiloteCode.scorer`
(l'ancienne voie, `--lent`). Rend la médiane, le p95 et la moyenne par pas, et le nombre de décisions.

Lancement : `cd poc && OMP_NUM_THREADS=1 ../.venv/bin/python -m pilote.code_vitesse --modeles data/modeles/pilote-code-v2-05m.pt
--demonstrations data/jeux/pilote/code-v2 --pas 2000`.
"""

from __future__ import annotations

import argparse
import json
import pickle
import random
import time
from pathlib import Path

import numpy as np


def mesurer(reseau, pas: list[dict], lent: bool = False, repetitions: int = 1, mode: str = "torch") -> dict:
    import torch
    from pilote.code_rapide import Rapide, RapideNumpy
    rapide = RapideNumpy(reseau) if mode == "numpy" else Rapide(reseau)
    temps, decisions = [], 0
    with torch.inference_mode():
        for _ in range(repetitions):
            rapide.cache_lignes.clear()
            for p in pas:
                t0 = time.perf_counter()
                if lent:
                    lignes = torch.as_tensor(np.asarray(p["lignes"], dtype=np.int64))
                    H, _ = reseau.preparer(lignes, torch.zeros((0, lignes.shape[1]), dtype=torch.long))
                    Hh = reseau.hors(reseau.lignes(torch.as_tensor(np.asarray(p["hors"], dtype=np.int64)))) if len(p["hors"]) else H.new_zeros((0, reseau.d))
                    sortes, contextes, precedents = [], [], []
                    for j, (sorte, contexte, cands, cibles) in enumerate(p["decisions"]):
                        sortes.append(sorte)
                        contextes.append(contexte)
                        c = torch.as_tensor(np.asarray(cands, dtype=np.int64))
                        if len(cands) == 1 and j > 0:
                            V = reseau.vecteurs_des_candidats(H, Hh, torch.zeros(1, dtype=torch.long), c)
                        else:
                            _, V = reseau.scorer(H, Hh, sortes, contextes, precedents, c)
                        precedents.append(V[cibles[0]])
                else:
                    etape = rapide.pas(np.asarray(p["lignes"], dtype=np.int64))
                    etape.hors(np.asarray(p["hors"], dtype=np.int64) if len(p["hors"]) else None)
                    precedent = None
                    for j, (sorte, contexte, cands, cibles) in enumerate(p["decisions"]):
                        etape.ajouter(sorte, contexte, precedent)
                        c = np.asarray(cands, dtype=np.int64)
                        V = etape.vecteurs(c) if len(cands) == 1 and j > 0 else etape.scorer(c)[1]
                        precedent = V[cibles[0]]
                temps.append((time.perf_counter() - t0) * 1e6)
                decisions += len(p["decisions"])
    v = sorted(temps)
    return {"pas": len(v), "médiane µs": round(v[len(v) // 2]), "p95 µs": round(v[int(0.95 * len(v))]),
            "moyenne µs": round(sum(v) / len(v)), "décisions par pas": round(decisions / len(v), 2)}


def main() -> None:
    import torch
    from pilote.code_boucle import charger_reseau
    from pilote.code_entrainer import charger
    parser = argparse.ArgumentParser(description="le banc de vitesse du réseau du pilote sur le code")
    parser.add_argument("--modeles", type=Path, nargs="+", required=True)
    parser.add_argument("--demonstrations", type=Path, required=True)
    parser.add_argument("--pas", type=int, default=2000)
    parser.add_argument("--lent", action="store_true")
    parser.add_argument("--sortie", type=Path, default=None)
    arguments = parser.parse_args()
    torch.set_num_threads(1)
    pas = charger("dev", arguments.demonstrations)
    random.Random(0).shuffle(pas)
    pas = pas[:arguments.pas]
    sortie = {}
    for chemin in arguments.modeles:
        r = charger_reseau(chemin)
        mesurer(r, pas[:100])                           # chauffe
        ligne = {"paramètres": sum(p.numel() for p in r.parameters()), "rapide": mesurer(r, pas),
                 "numpy": mesurer(r, pas, mode="numpy")}
        if arguments.lent:
            ligne["lent"] = mesurer(r, pas, lent=True)
        sortie[chemin.stem] = ligne
        print(chemin.stem, json.dumps(ligne, ensure_ascii=False), flush=True)
    if arguments.sortie:
        arguments.sortie.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
