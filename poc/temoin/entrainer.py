"""L'entraînement du témoin, de zéro, sur CommitPackFT train (`jeu.py`) ; arrêt sur la perte de CommitPackFT dev.

À quoi ça sert : produire `data/modeles/temoin-<taille>.pt` (tailles de `reseau.TAILLES`), le modèle texte que le pilote doit battre.

Ce qu'il fait : lots formés par longueur (au plus `--jetons-par-lot` jetons, remplissage compris), ordre des lots mélangé à chaque époque
(graine fixe) ; perte = entropie croisée sur les seuls jetons d'éditions (après `<edit>`) ; AdamW, échauffement linéaire puis cosinus ;
bf16 sur la carte ; à chaque époque, perte et exactitude au jeton sur le dev ; le meilleur dev est gardé. Borne de temps : `--minutes`.

Lancement : `cd poc && ../.venv/bin/python -m temoin.entrainer --taille 04m` (puis `2m`, `33m`).
Journal : `data/mesures/temoin.entrainement-<taille>.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from temoin.jeu import CHEMIN_TOKENISEUR, TAILLE_VOCABULAIRE
from temoin.partage import JEUX_TEMOIN, RACINE_POC
from temoin.reseau import construire, nombre_de_parametres

MODELES = RACINE_POC / "data" / "modeles"
MESURES = RACINE_POC / "data" / "mesures"


def charger_jeu(chemin: Path) -> list[tuple[np.ndarray, int]]:
    """Les exemples d'un `.npz` de `jeu.py` : (jetons, indice du premier jeton de sortie)."""
    z = np.load(chemin)
    plat = z["jetons"]
    return [(plat[d:d + n].astype(np.int64), int(s)) for d, n, s in zip(z["debuts"], z["longueurs"], z["sorties"])]


def lots_par_longueur(exemples, jetons_par_lot: int) -> list[list[int]]:
    """Les indices groupés en lots de longueurs voisines, chacun d'au plus `jetons_par_lot` jetons une fois remplis (une suite plus
    longue que le budget fait un lot à elle seule). Exemple : longueurs [10, 300, 12, 290], budget 600 → [[0, 2], [3, 1]]."""
    ordre = sorted(range(len(exemples)), key=lambda i: (len(exemples[i][0]), i))
    lots, courant, longueur = [], [], 0
    for i in ordre:
        n = len(exemples[i][0])
        if courant and max(longueur, n) * (len(courant) + 1) > jetons_par_lot:
            lots.append(courant)
            courant, longueur = [], 0
        courant.append(i)
        longueur = max(longueur, n)
    if courant:
        lots.append(courant)
    return lots


def tenseurs(exemples, lot: list[int], appareil):
    """Un lot → entrées [B, T−1], cibles [B, T−1], marque [B, T−1] (vrai = la cible est un jeton d'édition)."""
    T = max(len(exemples[i][0]) for i in lot)
    ids = np.zeros((len(lot), T), dtype=np.int64)
    marque = np.zeros((len(lot), T), dtype=bool)
    for r, i in enumerate(lot):
        x, s = exemples[i]
        ids[r, :len(x)] = x
        marque[r, s:len(x)] = True
    ids = torch.from_numpy(ids).to(appareil)
    marque = torch.from_numpy(marque).to(appareil)
    return ids[:, :-1], ids[:, 1:], marque[:, 1:]


def perte_du_lot(reseau, entrees, cibles, marque):
    logits = reseau(entrees, sorties=marque)
    y = cibles[marque]
    return F.cross_entropy(logits.float(), y, reduction="sum"), (logits.argmax(-1) == y).sum(), y.numel()


@torch.no_grad()
def evaluer(reseau, exemples, lots, appareil) -> dict:
    reseau.eval()
    total, justes, n = 0.0, 0, 0
    for lot in lots:
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=appareil.type == "cuda"):
            p, j, k = perte_du_lot(reseau, *tenseurs(exemples, lot, appareil))
        total += float(p)
        justes += int(j)
        n += k
    reseau.train()
    return {"perte": total / n, "jetons justes": justes / n}


def main() -> None:
    parser = argparse.ArgumentParser(description="l'entraînement du témoin")
    parser.add_argument("--taille", required=True)
    parser.add_argument("--epoques", type=int, default=30)
    parser.add_argument("--minutes", type=float, default=60.0)
    parser.add_argument("--lr", type=float, default=None)
    parser.add_argument("--jetons-par-lot", type=int, default=32768)
    parser.add_argument("--fraction-carte", type=float, default=0.3)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--graine", type=int, default=0)
    arguments = parser.parse_args()
    torch.manual_seed(arguments.graine)
    random.seed(arguments.graine)
    appareil = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if appareil.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(arguments.fraction_carte)
        torch.backends.cuda.matmul.allow_tf32 = True
    train = charger_jeu(JEUX_TEMOIN / "train.npz")
    dev = charger_jeu(JEUX_TEMOIN / "dev.npz")
    lots_train = lots_par_longueur(train, arguments.jetons_par_lot)
    lots_dev = lots_par_longueur(dev, arguments.jetons_par_lot)
    reseau = construire(arguments.taille, TAILLE_VOCABULAIRE).to(appareil)
    parametres = nombre_de_parametres(reseau)
    lr = arguments.lr or {"04m": 3e-3, "2m": 2e-3}.get(arguments.taille, 6e-4)
    decroissants = [p for n, p in reseau.named_parameters() if p.dim() >= 2]
    autres = [p for n, p in reseau.named_parameters() if p.dim() < 2]
    optimiseur = torch.optim.AdamW([{"params": decroissants, "weight_decay": 0.1}, {"params": autres, "weight_decay": 0.0}],
                                   lr=lr, betas=(0.9, 0.95), fused=appareil.type == "cuda")
    pas_total = arguments.epoques * len(lots_train)
    echauffement = min(500, pas_total // 20)

    def taux(pas):
        if pas < echauffement:
            return (pas + 1) / echauffement
        avance = (pas - echauffement) / max(1, pas_total - echauffement)
        return 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1.0, avance)))
    planificateur = torch.optim.lr_scheduler.LambdaLR(optimiseur, taux)
    sortie = MODELES / f"temoin-{arguments.taille}.pt"
    journal_chemin = MESURES / f"temoin.entrainement-{arguments.taille}.json"
    journal = {"taille": arguments.taille, "paramètres": parametres, "config": reseau.config, "lr": lr,
               "jetons par lot": arguments.jetons_par_lot, "lots par époque": len(lots_train), "exemples train": len(train),
               "exemples dev": len(dev), "époques": []}
    print(json.dumps({k: v for k, v in journal.items() if k != "époques"}, ensure_ascii=False), flush=True)
    debut, meilleur, sans_progres, pas = time.time(), math.inf, 0, 0
    hasard = random.Random(arguments.graine)
    for epoque in range(arguments.epoques):
        ordre = list(range(len(lots_train)))
        hasard.shuffle(ordre)
        somme, n = 0.0, 0
        for k in ordre:
            entrees, cibles, marque = tenseurs(train, lots_train[k], appareil)
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=appareil.type == "cuda"):
                p, _, m = perte_du_lot(reseau, entrees, cibles, marque)
            (p / m).backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            optimiseur.step()
            planificateur.step()
            optimiseur.zero_grad(set_to_none=True)
            somme += float(p.detach())
            n += m
            pas += 1
            if time.time() - debut > arguments.minutes * 60:
                break
        mesure = evaluer(reseau, dev, lots_dev, appareil)
        ligne = {"époque": epoque + 1, "pas": pas, "perte train": somme / max(1, n), **{f"dev {k}": v for k, v in mesure.items()},
                 "minutes": round((time.time() - debut) / 60, 2)}
        journal["époques"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if mesure["perte"] < meilleur:
            meilleur, sans_progres = mesure["perte"], 0
            torch.save({"etat": reseau.state_dict(), "config": reseau.config, "taille": arguments.taille, "époque": epoque + 1,
                        "dev": mesure, "tokeniseur": str(CHEMIN_TOKENISEUR)}, sortie)
            journal["meilleure époque"] = epoque + 1
        else:
            sans_progres += 1
        journal_chemin.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
        if sans_progres >= arguments.patience or time.time() - debut > arguments.minutes * 60:
            break
    journal["minutes"] = round((time.time() - debut) / 60, 2)
    journal_chemin.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
