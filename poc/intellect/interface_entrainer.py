#!/usr/bin/env python3
"""L'entraînement de l'interface générative (PLAN-INTELLECT §8.6) : tokeniseur, jeu en jetons, boucle d'apprentissage sur la carte.

    .venv/bin/python poc/intellect/interface_entrainer.py preparer
    .venv/bin/python poc/intellect/interface_entrainer.py entrainer --epoques 12 --nom v1          # reprend depuis le dernier point
    .venv/bin/python poc/intellect/interface_entrainer.py entrainer --pas-max 300 --nom essai     # l'essai court pour caler

À quoi ça sert : apprendre au réseau de `interface_modele.py` à écrire la phrase d'une liste de faits. Les données : les paires
faits → phrase du jeu V2 filtré (`interface_jeu.py`, partage train) et les paires question + chaîne → réponse du train de 2Wiki
(`interface_questions.py`) ; la validation : le dev du jeu V2 et 1 % des questions de 2Wiki tenues à l'écart (par hachage de la
question). Le test du jeu V2 et `eval-externes` ne servent qu'aux mesures.

Ce que fait `preparer` : apprend le tokeniseur (BPE, 16 000) sur les entrées et sorties du train, puis écrit chaque partage en jetons
(`poc/data/jeux/interface/jetons/<partage>.{entrees,sorties}.npy` : les jetons bout à bout en int16, et `.bornes.npy` : où commence
chaque paire) — un jeu compact, lu en mémoire partagée par les chargeurs.

Ce que fait `entrainer` : des lots d'au plus `--jetons-par-lot` jetons (paires de longueurs voisines ensemble), mélangés à chaque époque,
assemblés par 4 processus ; perte d'entropie croisée lissée (0,1) ; AdamW, taux en montée sur 2 000 pas puis cosinus ; précision mixte
bf16 ; à chaque époque, la perte de validation, 8 phrases écrites dans TensorBoard (`poc/data/journaux/interface/<nom>`), le dernier point
(`interface_generative.dernier.pt`, avec l'optimiseur : la reprise) et le meilleur (`interface_generative.pt`, la plus basse perte de
validation).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.interface_modele import (CHEMIN_MODELE, CHEMIN_TOKENISEUR, DEBUT, FIN, LONGUEUR_ENTREE, LONGUEUR_SORTIE, PAD,  # noqa: E402
                                        apprendre_tokeniseur, charger_tokeniseur, construire_reseau, nombre_de_parametres)

DOSSIER_JEU = RACINE_POC / "data" / "jeux" / "interface"
DOSSIER_JETONS = DOSSIER_JEU / "jetons"
DOSSIER_JOURNAUX = RACINE_POC / "data" / "journaux" / "interface"
CHEMIN_DERNIER = CHEMIN_MODELE.with_suffix(".dernier.pt")


def lire_paires(chemin: Path):
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        for ligne in f:
            yield json.loads(ligne)


def tenue_a_l_ecart(question: str, pour_cent: int = 1) -> bool:
    """Une question de 2Wiki est dans la validation si le hachage de son texte tombe dans le premier pour-cent (stable d'une course à
    l'autre)."""
    return int(hashlib.blake2b(question.encode("utf-8"), digest_size=4).hexdigest(), 16) % 100 < pour_cent


def partages() -> dict[str, list[tuple[str, str]]]:
    """Les paires (entrée, sortie) de chaque partage : train (V2 + questions), dev (V2 dev + questions tenues à l'écart), et pour les
    mesures test, eval-externes, questions-dev."""
    sortie: dict[str, list[tuple[str, str]]] = {"train": [], "dev": [], "questions-dev": []}
    for p in lire_paires(DOSSIER_JEU / "train.jsonl.gz"):
        sortie["train"].append((p["entree"], p["sortie"]))
    for p in lire_paires(DOSSIER_JEU / "questions-train.jsonl.gz"):
        if tenue_a_l_ecart(p["question"]):
            sortie["questions-dev"].append((p["entree"], p["sortie"]))
        else:
            sortie["train"].append((p["entree"], p["sortie"]))
    for nom in ("dev", "test", "eval-externes"):
        sortie.setdefault(nom, [])
        for p in lire_paires(DOSSIER_JEU / f"{nom}.jsonl.gz"):
            sortie[nom].append((p["entree"], p["sortie"]))
    sortie["dev"] = sortie["dev"] + sortie["questions-dev"]
    return sortie


def preparer(garder_tokeniseur: bool = False) -> dict:
    """Le tokeniseur et les partages en jetons (voir le docstring du module). `garder_tokeniseur` : le tokeniseur existant est repris tel
    quel (le modèle déjà entraîné reste lisible : il est lié à son tokeniseur)."""
    t0 = time.time()
    donnees = partages()
    train = donnees["train"]
    print(f"train {len(train):,} paires ; dev {len(donnees['dev']):,} ; apprentissage du tokeniseur…", flush=True)
    if garder_tokeniseur and CHEMIN_TOKENISEUR.exists():
        tok = charger_tokeniseur()
    else:
        hasard = random.Random(0)
        echantillon = hasard.sample(train, min(len(train), 400_000))
        tok = apprendre_tokeniseur((t for paire in echantillon for t in paire))
    DOSSIER_JETONS.mkdir(parents=True, exist_ok=True)
    stats = {}
    for nom, paires in donnees.items():
        for cote, k, maxi in (("entrees", 0, LONGUEUR_ENTREE), ("sorties", 1, LONGUEUR_SORTIE - 2)):
            ids = [e.ids for e in tok.encode_batch([p[k] for p in paires])]
            coupes = sum(len(i) > maxi for i in ids)
            ids = [i[:maxi] for i in ids]
            bornes = np.zeros(len(ids) + 1, np.int64)
            bornes[1:] = np.cumsum([len(i) for i in ids])
            np.save(DOSSIER_JETONS / f"{nom}.{cote}.npy", np.fromiter((x for i in ids for x in i), np.int16, count=int(bornes[-1])))
            np.save(DOSSIER_JETONS / f"{nom}.{cote}.bornes.npy", bornes)
            stats[f"{nom}.{cote}"] = {"paires": len(ids), "jetons": int(bornes[-1]), "moyenne": float(bornes[-1] / max(1, len(ids))),
                                      "coupees": coupes}
    json.dump(stats, open(DOSSIER_JETONS / "stats.json", "w"), indent=1)
    print(json.dumps(stats, indent=1), f"\n{time.time() - t0:.0f} s")
    return stats


class Partage:
    """Un partage en jetons, en mémoire : `paire(i)` → (entrée, sortie) en tableaux d'entiers."""

    def __init__(self, nom: str) -> None:
        self.e = np.load(DOSSIER_JETONS / f"{nom}.entrees.npy", mmap_mode="r")
        self.eb = np.load(DOSSIER_JETONS / f"{nom}.entrees.bornes.npy")
        self.s = np.load(DOSSIER_JETONS / f"{nom}.sorties.npy", mmap_mode="r")
        self.sb = np.load(DOSSIER_JETONS / f"{nom}.sorties.bornes.npy")
        self.n = len(self.eb) - 1

    def longueurs(self) -> np.ndarray:
        return np.maximum(np.diff(self.eb), np.diff(self.sb) + 2)

    def lot(self, indices) -> dict:
        """Les tableaux complétés d'un lot : src [B, S], tgt_entree [B, T] (<s> + sortie), tgt_sortie [B, T] (sortie + </s>)."""
        S = max(int(self.eb[i + 1] - self.eb[i]) for i in indices)
        T = max(int(self.sb[i + 1] - self.sb[i]) for i in indices) + 1
        src = np.zeros((len(indices), S), np.int64)
        tin = np.zeros((len(indices), T), np.int64)
        tout = np.zeros((len(indices), T), np.int64)
        for k, i in enumerate(indices):
            e = self.e[self.eb[i]:self.eb[i + 1]]
            s = self.s[self.sb[i]:self.sb[i + 1]]
            src[k, :len(e)] = e
            tin[k, 0] = DEBUT
            tin[k, 1:len(s) + 1] = s
            tout[k, :len(s)] = s
            tout[k, len(s)] = FIN
        return {"src": src, "tin": tin, "tout": tout}


def lots_par_longueur(longueurs: np.ndarray, jetons_par_lot: int, hasard: np.random.Generator) -> list[np.ndarray]:
    """Des lots de paires de longueurs voisines, d'au plus `jetons_par_lot` jetons (longueur max × taille), dans un ordre mélangé."""
    ordre = np.argsort(longueurs + hasard.random(len(longueurs)) * 3, kind="stable")
    lots, debut = [], 0
    while debut < len(ordre):
        fin = debut
        maxi = 0
        while fin < len(ordre) and max(maxi, longueurs[ordre[fin]]) * (fin - debut + 1) <= jetons_par_lot:
            maxi = max(maxi, longueurs[ordre[fin]])
            fin += 1
        fin = max(fin, debut + 1)
        lots.append(ordre[debut:fin])
        debut = fin
    hasard.shuffle(lots)
    return lots


class JeuDeLots:
    """Le jeu que lit le `DataLoader` : un élément = un lot entier (les tableaux numpy), assemblé dans un processus chargeur."""

    def __init__(self, nom: str, lots: list[np.ndarray]) -> None:
        self.nom = nom
        self.lots = lots
        self.partage = None

    def __len__(self) -> int:
        return len(self.lots)

    def __getitem__(self, k: int) -> dict:
        if self.partage is None:
            self.partage = Partage(self.nom)
        return self.partage.lot(self.lots[k])


def taux(pas: int, total: int, maxi: float, montee: int = 2000) -> float:
    """Le taux d'apprentissage : montée linéaire sur `montee` pas, puis cosinus jusqu'à 10 % de `maxi`."""
    if pas < montee:
        return maxi * (pas + 1) / montee
    x = min(1.0, (pas - montee) / max(1, total - montee))
    return maxi * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * x)))


def perte_de_validation(reseau, partage: Partage, appareil: str, jetons_par_lot: int, lissage: float = 0.0) -> float:
    """La perte moyenne par jeton (sans lissage) sur un partage."""
    import torch
    import torch.nn.functional as F
    reseau.eval()
    total, n = 0.0, 0
    hasard = np.random.default_rng(0)
    with torch.no_grad():
        for indices in lots_par_longueur(partage.longueurs(), jetons_par_lot, hasard):
            t = {k: torch.from_numpy(v).to(appareil) for k, v in partage.lot(indices).items()}
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
                logits = reseau(t["src"], t["tin"])
            perte = F.cross_entropy(logits.float().reshape(-1, logits.shape[-1]), t["tout"].reshape(-1), ignore_index=PAD,
                                    reduction="sum", label_smoothing=lissage)
            total += float(perte)
            n += int((t["tout"] != PAD).sum())
    reseau.train()
    return total / max(1, n)


def entrainer(nom: str, epoques: int, pas_max: int | None, jetons_par_lot: int, taux_max: float, chargeurs: int,
              config: dict | None = None, chemin_modele: Path = CHEMIN_MODELE) -> dict:
    """La boucle d'apprentissage (voir le docstring du module), avec reprise depuis `interface_generative.dernier.pt` s'il est de la même
    course (`nom`)."""
    import torch
    import torch.nn.functional as F
    from torch.utils.tensorboard import SummaryWriter

    appareil = "cuda"
    chemin_modele = Path(chemin_modele)
    chemin_dernier = chemin_modele.with_suffix(".dernier.pt")       # (le modèle en service n'est pas écrasé pendant l'entraînement)
    torch.backends.cuda.matmul.allow_tf32 = True
    train, dev = Partage("train"), Partage("dev")
    longueurs = train.longueurs()
    tok = charger_tokeniseur()
    config = config or {}
    reseau = construire_reseau(vocabulaire=tok.get_vocab_size(), **config).to(appareil)
    print(f"réseau : {nombre_de_parametres(reseau) / 1e6:.1f} M paramètres ; train {train.n:,} paires, dev {dev.n:,}", flush=True)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=taux_max, betas=(0.9, 0.98), weight_decay=0.01)
    lots_par_epoque = len(lots_par_longueur(longueurs, jetons_par_lot, np.random.default_rng(0)))
    total = pas_max or epoques * lots_par_epoque
    etat = {"epoque": 0, "pas": 0, "meilleure": float("inf"), "historique": []}
    if chemin_dernier.exists():
        sauve = torch.load(chemin_dernier, map_location="cpu", weights_only=False)
        if sauve.get("infos", {}).get("nom") == nom:
            reseau.load_state_dict(sauve["etat"])
            optimiseur.load_state_dict(sauve["optimiseur"])
            etat = sauve["infos"]["etat"]
            print(f"reprise : époque {etat['epoque']}, pas {etat['pas']}", flush=True)
    journal = SummaryWriter(str(DOSSIER_JOURNAUX / nom))
    exemples_dev = [i for i in range(0, dev.n, max(1, dev.n // 8))][:8]
    t_debut = time.time()

    def sauver(chemin: Path, avec_optimiseur: bool) -> None:
        contenu = {"config": reseau.config, "etat": reseau.state_dict(), "tokeniseur": str(CHEMIN_TOKENISEUR),
                   "infos": {"nom": nom, "etat": etat, "jetons_par_lot": jetons_par_lot, "taux_max": taux_max,
                             "parametres": nombre_de_parametres(reseau)}}
        if avec_optimiseur:
            contenu["optimiseur"] = optimiseur.state_dict()
        torch.save(contenu, str(chemin) + ".tmp")
        Path(str(chemin) + ".tmp").rename(chemin)

    reseau.train()
    fini = False
    while etat["epoque"] < epoques and not fini:
        hasard = np.random.default_rng(1000 + etat["epoque"])
        lots = lots_par_longueur(longueurs, jetons_par_lot, hasard)
        chargeur = torch.utils.data.DataLoader(JeuDeLots("train", lots), batch_size=None, shuffle=False, num_workers=chargeurs,
                                               persistent_workers=False, prefetch_factor=8)
        t0, somme, n_jetons, n_pas = time.time(), 0.0, 0, 0
        for t in chargeur:
            t = {k: torch.as_tensor(v).to(appareil, non_blocking=True) for k, v in t.items()}
            lr = taux(etat["pas"], total, taux_max)
            for g in optimiseur.param_groups:
                g["lr"] = lr
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
                logits = reseau(t["src"], t["tin"])
            perte = F.cross_entropy(logits.float().reshape(-1, logits.shape[-1]), t["tout"].reshape(-1), ignore_index=PAD,
                                    label_smoothing=0.1)
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            norme = torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            optimiseur.step()
            etat["pas"] += 1
            n_pas += 1
            somme += float(perte.detach())
            n_jetons += int((t["tout"] != PAD).sum()) + int((t["src"] != PAD).sum())
            if etat["pas"] % 100 == 0:
                debit = n_jetons / (time.time() - t0)
                journal.add_scalar("perte/train", somme / n_pas, etat["pas"])
                journal.add_scalar("taux", lr, etat["pas"])
                journal.add_scalar("jetons_par_s", debit, etat["pas"])
                journal.add_scalar("norme_gradient", float(norme), etat["pas"])
                if etat["pas"] % 1000 == 0:
                    print(f"  pas {etat['pas']:,} / {total:,} · perte {somme / n_pas:.3f} · {debit:,.0f} jetons/s · "
                          f"{time.time() - t_debut:.0f} s", flush=True)
            if pas_max and etat["pas"] >= pas_max:
                fini = True
                break
        etat["epoque"] += 0 if fini else 1
        perte_dev = perte_de_validation(reseau, dev, appareil, jetons_par_lot)
        journal.add_scalar("perte/dev", perte_dev, etat["pas"])
        ligne = {"epoque": etat["epoque"], "pas": etat["pas"], "perte_train": somme / max(1, n_pas), "perte_dev": perte_dev,
                 "duree_s": round(time.time() - t0, 1)}
        etat["historique"].append(ligne)
        print(json.dumps(ligne), flush=True)
        # quelques phrases du dev, écrites en glouton, dans TensorBoard
        from intellect.interface_modele import faisceau
        reseau.eval()
        lot = dev.lot(exemples_dev)
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            sorties = faisceau(reseau, torch.from_numpy(lot["src"]).to(appareil), largeur=1)
        reseau.train()
        texte = "\n\n".join(f"    {tok.decode([int(x) for x in lot['src'][k] if x])}\n    → {tok.decode(s[0][1]) if s else ''}"
                            for k, s in enumerate(sorties))
        journal.add_text("dev", texte, etat["pas"])
        if perte_dev < etat["meilleure"]:
            etat["meilleure"] = perte_dev
            sauver(chemin_modele, False)
        sauver(chemin_dernier, True)
    etat["duree_totale_s"] = round(time.time() - t_debut, 1)
    journal.close()
    print(f"fini : {etat['pas']:,} pas, meilleure perte de validation {etat['meilleure']:.4f}, {etat['duree_totale_s']:.0f} s")
    return etat


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("action", choices=("preparer", "entrainer"))
    p.add_argument("--nom", default="v1")
    p.add_argument("--epoques", type=int, default=12)
    p.add_argument("--pas-max", type=int, default=None)
    p.add_argument("--jetons-par-lot", type=int, default=24000)
    p.add_argument("--taux", type=float, default=7e-4)
    p.add_argument("--chargeurs", type=int, default=4)
    p.add_argument("--d", type=int, default=512)
    p.add_argument("--couches", type=int, default=6)
    p.add_argument("--garder-tokeniseur", action="store_true", help="preparer : reprendre le tokeniseur existant")
    p.add_argument("--modele", type=Path, default=CHEMIN_MODELE, help="entrainer : où écrire le meilleur modèle (et « .dernier.pt »)")
    args = p.parse_args(argv)
    if args.action == "preparer":
        preparer(args.garder_tokeniseur)
    else:
        entrainer(args.nom, args.epoques, args.pas_max, args.jetons_par_lot, args.taux, args.chargeurs,
                  {"d": args.d, "couches_encodeur": args.couches, "couches_decodeur": args.couches}, args.modele)


if __name__ == "__main__":
    main()
