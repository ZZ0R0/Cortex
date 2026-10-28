#!/usr/bin/env python3
"""Entraîner le modèle d'interaction sur le jeu de trajectoires (PLAN-AGENT §6.4 temps 2, sans le temps 1 : pas de préentraînement,
décision de l'utilisateur du 27 octobre 2026).

    cd poc && ../.venv/bin/python intellect/interaction_entrainer.py --preparer
    cd poc && ../.venv/bin/python intellect/interaction_entrainer.py --epoques 8 --nom v1

À quoi ça sert : apprendre au réseau de `interaction_modele.py` à écrire les requêtes et la phrase d'une trajectoire, la question et les
résultats de takalaya étant donnés. Exemple d'un pas : après `<user> Where was the director of film Ronnie Rocket born? </user>`, la cible
est `<q> resolve Ronnie Rocket </q>` ; après `<r> #81 Ronnie Rocket </r>`, la cible est `<q> follow #81 director </q>` ; après le
dernier `<r>`, la cible est la phrase. La perte (entropie croisée) ne compte que ces jetons-là (`masque_de_perte`) : jamais la question,
jamais un résultat — le réseau n'est pas récompensé pour prédire un fait.

Ce qu'il fait :
1. `--preparer` : lit `data/jeux/interaction/train.jsonl.gz` (les trajectoires de `interaction_trajectoires.py` sur le train de 2Wiki,
   les questions du dev tenues à l'écart), garde celles dont l'issue est juste, faux, manque ou égalité (la politique s'applique),
   apprend le tokeniseur sur 200 000 d'entre elles, encode tout (jetons en uint16, masque en uint8, `data/jeux/interaction/jetons/`) ;
   1 % des questions (par crc32 du texte) tenues pour la validation.
2. l'entraînement : AdamW, montée linéaire puis cosinus, bf16, lots d'environ `--jetons-par-lot` jetons rangés par longueur, abandon 0,1 ;
   la perte de validation à chaque époque, le meilleur état gardé (`data/modeles/interaction.pt`) ; TensorBoard dans
   `data/journaux/interaction/<nom>`.
"""

from __future__ import annotations

import os

# OpenBLAS lance 64 fils par processus, qui attendent en tournant (second audit d'optimisation §1.8) : un seul fil de calcul numérique,
# fixé avant le premier import de numpy (ce programme ne fait pas de gros calcul numpy sur le processeur)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import gzip
import json
import math
import random
import re
import sys
import time
import zlib
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.interaction_modele import (CHEMIN_MODELE, CHEMIN_TOKENISEUR, LONGUEUR_MAX, PAD, apprendre_tokeniseur,  # noqa: E402
                                          charger_tokeniseur, construire_reseau, fixer_pres_de_la_carte, masque_de_perte,
                                          nombre_de_parametres)

DOSSIER = RACINE_POC / "data" / "jeux" / "interaction"
ISSUES_GARDEES = ("juste", "faux", "manque", "egalite")


def en_validation(question: str) -> bool:
    """1 % des questions, toujours les mêmes : crc32 % 100 == 7."""
    return zlib.crc32(question.encode()) % 100 == 7


def lire_textes(chemins: list[Path]) -> list[tuple[str, str]]:
    """(question, texte de la trajectoire) des trajectoires gardées. Une ligne du plan 2 qui porte `textes` (les tours d'un dialogue ou
    d'une conversation, chacun une suite à lui seul : la fenêtre ne garde que le tour en cours) en donne un par tour ; ses tours partagent
    la question de la ligne (le partage train / validation reste celui de la conversation). Un chemin suivi de `×k` (`code.train.jsonl.gz×10`)
    est lu k fois (un petit jeu répété dans le mélange)."""
    sortie = []
    for chemin in chemins:
        nom, _, fois = str(chemin).partition("×")
        for _ in range(int(fois or 1)):
            with gzip.open(nom, "rt", encoding="utf-8") as f:
                for ligne in f:
                    t = json.loads(ligne)
                    if t.get("issue") not in ISSUES_GARDEES and not t.get("textes"):
                        continue
                    if t.get("textes"):
                        sortie += [(t["question"], x) for x in t["textes"] if x]
                    elif t.get("texte"):
                        sortie.append((t["question"], t["texte"]))
    return sortie


def exemples_d_un_texte(tok, texte: str, ids: list[int], fenetre_max: int = LONGUEUR_MAX - 200) -> list[tuple[list[int], list[int]]]:
    """Les exemples d'entraînement d'un tour : [(jetons, masque de perte)]. Un tour dont le texte tient dans la fenêtre en donne un, le
    texte entier (comme avant le plan 2). Un plus long : pour chaque cible (la requête d'un échange, ou la phrase), le contexte est celui
    que `interaction_modele.fenetre_du_texte` donnerait au modèle à ce pas (les échanges les plus anciens sortis) ; les cibles qui ont la
    même fenêtre partagent un exemple, la perte ne compte que celles-là."""
    if len(ids) <= fenetre_max:
        return [(ids, masque_de_perte(ids, tok))]
    from intellect.interaction_modele import ECHANGE
    m = re.match(r"(.*?</user>\s*)", texte, re.S)
    if not m:
        return []
    tete, reste = m.group(1), texte[m.end():]
    echanges = list(ECHANGE.finditer(reste))
    debuts = [e.start() for e in echanges] + [echanges[-1].end() if echanges else 0]     # où commence la cible j (la phrase : la dernière)
    fins = [e.end() for e in echanges] + [len(reste)]
    departs = []                                    # pour chaque cible j : le premier échange gardé dans sa fenêtre
    for j in range(len(debuts)):
        s_j = None
        for s in range(0, j + 1):
            if len(tok.encode(tete + reste[debuts[s] if s < j else debuts[j]:debuts[j]]).ids) <= fenetre_max:
                s_j = s
                break
        departs.append(s_j)
    sortie = []
    j = 0
    q_id, say_id = tok.token_to_id("<q>"), tok.token_to_id("<say>")
    while j < len(debuts):
        s = departs[j]
        if s is None:
            j += 1
            continue
        j2 = j
        while j2 + 1 < len(debuts) and departs[j2 + 1] == s:
            j2 += 1
        ids_ex = tok.encode(tete + reste[debuts[s]:fins[j2]]).ids
        masque = masque_de_perte(ids_ex, tok)
        # les cibles s … j-1 de cet exemple ont été apprises avec une autre fenêtre : seules j … j2 comptent
        a_sauter, dedans = j - s, False
        for k, x in enumerate(ids_ex):
            if x in (q_id, say_id):
                dedans = a_sauter > 0
                if dedans:
                    a_sauter -= 1
            if dedans:
                masque[k] = 0
            if x == tok.token_to_id("</q>"):
                dedans = False
        sortie.append((ids_ex, masque))
        j = j2 + 1
    return sortie


def preparer(chemins: list[Path], dossier: Path, chemin_tok: Path = CHEMIN_TOKENISEUR, taille_tok: int = 16000,
             garder_tokeniseur: bool = False) -> dict:
    """Tokeniseur + encodage (voir le docstring du module) ; rend le résumé (nombre de suites, de jetons, de jetons comptés). Avec
    `garder_tokeniseur`, le tokeniseur existant est repris (pour continuer l'entraînement d'un modèle sur un jeu élargi)."""
    textes = lire_textes(chemins)
    hasard = random.Random(0)
    if garder_tokeniseur and Path(chemin_tok).exists():
        tok = charger_tokeniseur(chemin_tok)
    else:
        echantillon = [t for _, t in hasard.sample(textes, min(200_000, len(textes)))]
        tok = apprendre_tokeniseur(echantillon, chemin_tok, taille_tok)
    dossier.mkdir(parents=True, exist_ok=True)
    resume = {}
    for part in ("train", "validation"):
        choisis = [(q, t) for q, t in textes if en_validation(q) == (part == "validation")]
        ids_tous, masques, longueurs = [], [], []
        trop_longues = fenetrees = 0
        for k in range(0, len(choisis), 20000):
            morceau = choisis[k:k + 20000]
            for (_, texte), enc in zip(morceau, tok.encode_batch([t for _, t in morceau])):
                exemples = exemples_d_un_texte(tok, texte, enc.ids)
                fenetrees += len(exemples) > 1 or (len(exemples) == 1 and len(exemples[0][0]) != len(enc.ids))
                for ids, masque in exemples:
                    if len(ids) > LONGUEUR_MAX:
                        trop_longues += 1
                        continue
                    ids_tous.append(np.array(ids, dtype=np.uint16))
                    masques.append(np.array(masque, dtype=np.uint8))
                    longueurs.append(len(ids))
        np.save(dossier / f"{part}.ids.npy", np.concatenate(ids_tous))
        np.save(dossier / f"{part}.masque.npy", np.concatenate(masques))
        np.save(dossier / f"{part}.longueurs.npy", np.array(longueurs, dtype=np.int32))
        resume[part] = {"suites": len(longueurs), "jetons": int(sum(longueurs)), "jetons_comptes": int(sum(int(m.sum()) for m in masques)),
                        "trop_longues": trop_longues, "textes_fenetres": int(fenetrees),
                        "longueur_moyenne": round(float(np.mean(longueurs)), 1),
                        "longueur_max": int(max(longueurs))}
    (dossier / "resume.json").write_text(json.dumps(resume, indent=1), encoding="utf-8")
    return resume


class Donnees:
    """Les suites encodées, découpées en lots de longueur voisine (rangées par longueur, lots mélangés)."""

    def __init__(self, dossier: Path, part: str) -> None:
        self.ids = np.load(dossier / f"{part}.ids.npy")
        self.masque = np.load(dossier / f"{part}.masque.npy")
        self.longueurs = np.load(dossier / f"{part}.longueurs.npy")
        self.debuts = np.concatenate([[0], np.cumsum(self.longueurs)[:-1]])

    def lots(self, jetons_par_lot: int, melanger: bool, graine: int = 0):
        ordre = np.argsort(self.longueurs + (np.random.default_rng(graine).random(len(self.longueurs)) * 8 if melanger else 0))
        lots, courant, maxi = [], [], 0
        for i in ordre:
            n = int(self.longueurs[i])
            if courant and max(maxi, n) * (len(courant) + 1) > jetons_par_lot:
                lots.append(courant)
                courant, maxi = [], 0
            courant.append(i)
            maxi = max(maxi, n)
        if courant:
            lots.append(courant)
        if melanger:
            random.Random(graine).shuffle(lots)
        return lots

    def tenseurs(self, lot: list[int], appareil: str, avec_comptes: bool = False):
        import torch
        L = int(max(self.longueurs[i] for i in lot))
        ids = np.full((len(lot), L), PAD, dtype=np.int64)
        masque = np.zeros((len(lot), L), dtype=np.float32)
        for b, i in enumerate(lot):
            d, n = self.debuts[i], self.longueurs[i]
            ids[b, :n] = self.ids[d:d + n]
            masque[b, :n] = self.masque[d:d + n]
        # les positions (à plat, dans [B, L − 1]) des jetons comptés par la perte, calculées ici sur le processeur : le réseau ne calcule
        # la couche de sortie que pour elles (D7) sans que la carte ait à les chercher (un `nonzero` sur la carte attend la carte)
        comptes = torch.from_numpy(np.flatnonzero(masque[:, 1:] > 0)).to(appareil, non_blocking=True)
        ids = torch.from_numpy(ids).to(appareil, non_blocking=True)
        masque = torch.from_numpy(masque).to(appareil, non_blocking=True)
        if avec_comptes:
            return ids[:, :-1], ids[:, 1:], masque[:, 1:], comptes
        return ids[:, :-1], ids[:, 1:], masque[:, 1:]

    def preparer_sur_le_processeur(self, lot: list[int]):
        """Les tableaux d'un lot, en mémoire épinglée (la copie vers la carte peut alors se faire sans attendre) : (ids [B, L],
        masque [B, L], positions à plat des jetons comptés)."""
        import torch
        L = int(max(self.longueurs[i] for i in lot))
        ids = np.full((len(lot), L), PAD, dtype=np.int64)
        masque = np.zeros((len(lot), L), dtype=np.float32)
        for b, i in enumerate(lot):
            d, n = self.debuts[i], self.longueurs[i]
            ids[b, :n] = self.ids[d:d + n]
            masque[b, :n] = self.masque[d:d + n]
        comptes = np.flatnonzero(masque[:, 1:] > 0)
        return tuple(torch.from_numpy(a).pin_memory() for a in (ids, masque, comptes))

    def iterer(self, lots: list[list[int]], appareil: str, avance: int = 3):
        """Les lots comme `tenseurs(…, avec_comptes=True)`, préparés par un fil en avance de `avance` lots : la carte n'attend plus le
        processeur entre deux pas (mesuré le 28 octobre sur la recette v3 : 198 900 → 225 300 jetons/s sans compilation)."""
        import queue
        import threading
        file: queue.Queue = queue.Queue(maxsize=avance)

        def produire() -> None:
            for lot in lots:
                file.put(self.preparer_sur_le_processeur(lot))
            file.put(None)
        threading.Thread(target=produire, daemon=True).start()
        while (pret := file.get()) is not None:
            ids, masque, comptes = (a.to(appareil, non_blocking=True) for a in pret)
            yield ids[:, :-1], ids[:, 1:], masque[:, 1:], comptes


def perte_masquee(logits, cibles, masque):
    """L'entropie croisée moyenne sur les jetons comptés (masque = 1) ; rend (perte, nombre de jetons comptés)."""
    import torch.nn.functional as F
    pertes = F.cross_entropy(logits.float().reshape(-1, logits.shape[-1]), cibles.reshape(-1), reduction="none")
    m = masque.reshape(-1)
    n = m.sum()
    return (pertes * m).sum() / n.clamp(min=1), n


def evaluer(reseau, donnees: Donnees, appareil: str, jetons_par_lot: int) -> dict:
    import torch
    import torch.nn.functional as F
    reseau.eval()
    total, n_total, justes = 0.0, 0.0, 0.0
    with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil == "cuda"):
        for x, y, m, comptes in donnees.iterer(donnees.lots(jetons_par_lot, False), appareil):
            logits = reseau.tete(reseau.corps(x).flatten(0, 1)[comptes])   # les logits des seuls jetons comptés (D7) : la même perte
            cibles = y.flatten()[comptes]
            total += float(F.cross_entropy(logits.float(), cibles, reduction="sum"))
            n_total += float(cibles.numel())
            justes += float((logits.argmax(-1) == cibles).sum())
    reseau.train()
    return {"perte": total / max(1, n_total), "jetons_justes": justes / max(1, n_total)}


def entrainer(args) -> dict:
    import torch
    import torch.nn.functional as F
    from torch.utils.tensorboard import SummaryWriter
    torch.manual_seed(args.graine)
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    tok = charger_tokeniseur(args.tokeniseur)
    train, validation = Donnees(args.dossier, "train"), Donnees(args.dossier, "validation")
    reseau = construire_reseau(tok.get_vocab_size(), d=args.d, couches=args.couches, tetes=args.tetes, cachee=4 * args.d,
                               abandon=args.abandon).to(appareil)
    if args.depuis is not None:
        reseau.load_state_dict(torch.load(args.depuis, map_location=appareil, weights_only=False)["etat"])
    n_params = nombre_de_parametres(reseau)
    # `--compiler` : le corps du réseau compilé (`torch.compile`, formes dynamiques : les lots n'ont pas tous la même longueur)
    corps = torch.compile(reseau.corps, dynamic=True) if args.compiler else reseau.corps
    lots_par_epoque = len(train.lots(args.jetons_par_lot, True))
    pas_total = lots_par_epoque * args.epoques
    decroissance = [p for n, p in reseau.named_parameters() if p.dim() >= 2]
    sans = [p for n, p in reseau.named_parameters() if p.dim() < 2]
    opt = torch.optim.AdamW([{"params": decroissance, "weight_decay": 0.1}, {"params": sans, "weight_decay": 0.0}], lr=args.lr,
                            betas=(0.9, 0.95), fused=appareil == "cuda")

    def taux(pas: int) -> float:
        if pas < args.montee:
            return args.lr * (pas + 1) / args.montee
        x = (pas - args.montee) / max(1, pas_total - args.montee)
        return args.lr * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1.0, x))))

    tb = SummaryWriter(str(RACINE_POC / "data" / "journaux" / "interaction" / args.nom))
    print(f"{n_params:,} paramètres · {len(train.longueurs):,} suites d'entraînement · {lots_par_epoque:,} lots par époque · "
          f"{len(validation.longueurs):,} de validation", flush=True)
    journal = []
    meilleur = math.inf
    meilleure_epoque = 0
    pas = 0
    t0 = time.time()
    for epoque in range(1, args.epoques + 1):
        t_e = time.time()
        jetons = 0
        for k, (x, y, m, comptes) in enumerate(train.iterer(train.lots(args.jetons_par_lot, True, graine=epoque), appareil)):
            for g in opt.param_groups:
                g["lr"] = taux(pas)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil == "cuda"):
                # la couche de sortie sur les seuls jetons comptés (D7 de l'audit) : la même entropie croisée moyenne que
                # `perte_masquee` sur les logits de tous les jetons, sans calculer les 55 % de logits que le masque annule
                logits = reseau.tete(corps(x).flatten(0, 1)[comptes])
            perte = F.cross_entropy(logits.float(), y.flatten()[comptes])
            opt.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            opt.step()
            jetons += x.numel()
            pas += 1
            if pas % 50 == 0:
                tb.add_scalar("train/perte", float(perte), pas)
                tb.add_scalar("train/lr", taux(pas), pas)
            if pas % 500 == 0:
                print(f"  époque {epoque} · pas {pas:,} / {pas_total:,} · perte {float(perte):.4f} · {jetons / (time.time() - t_e):,.0f} jetons/s",
                      flush=True)
        ev = evaluer(reseau, validation, appareil, args.jetons_par_lot)
        duree = time.time() - t_e
        tb.add_scalar("validation/perte", ev["perte"], epoque)
        tb.add_scalar("validation/jetons_justes", ev["jetons_justes"], epoque)
        journal.append({"epoque": epoque, "validation_perte": round(ev["perte"], 5), "validation_jetons_justes": round(ev["jetons_justes"], 5),
                        "duree_s": round(duree), "jetons_par_s": round(jetons / duree)})
        print(f"époque {epoque} : validation perte {ev['perte']:.4f} · jetons justes {ev['jetons_justes']:.2%} · {duree:.0f} s", flush=True)
        if ev["perte"] < meilleur:
            meilleur = ev["perte"]
            meilleure_epoque = epoque
            args.sortie.parent.mkdir(parents=True, exist_ok=True)
            torch.save({"etat": reseau.state_dict(), "config": reseau.config, "epoque": epoque, "validation": ev,
                        "natures": args.natures, "plan2": args.plan2}, args.sortie)
        elif args.patience and epoque - meilleure_epoque >= args.patience:
            # l'arrêt anticipé (D9 de l'audit) : la perte de validation n'a pas baissé depuis `patience` époques
            print(f"arrêt : pas de progrès depuis l'époque {meilleure_epoque}", flush=True)
            break
    tb.close()
    rapport = {"parametres": n_params, "epoques": args.epoques, "meilleure_epoque": meilleure_epoque, "meilleure_validation_perte": round(meilleur, 5), "journal": journal,
               "duree_s": round(time.time() - t0), "reglages": {k: str(v) for k, v in vars(args).items()},
               "carte": torch.cuda.get_device_name(0) if appareil == "cuda" else "cpu",
               "memoire_carte_go": round(torch.cuda.max_memory_allocated() / 1e9, 2) if appareil == "cuda" else 0}
    args.sortie.with_suffix(".json").write_text(json.dumps(rapport, indent=1, ensure_ascii=False), encoding="utf-8")
    return rapport


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--preparer", action="store_true")
    p.add_argument("--trajectoires", type=Path, nargs="*", default=[DOSSIER / "train.jsonl.gz"])
    p.add_argument("--dossier", type=Path, default=DOSSIER / "jetons")
    p.add_argument("--tokeniseur", type=Path, default=CHEMIN_TOKENISEUR)
    p.add_argument("--sortie", type=Path, default=CHEMIN_MODELE)
    p.add_argument("--epoques", type=int, default=8)
    p.add_argument("--d", type=int, default=512)
    p.add_argument("--couches", type=int, default=8)
    p.add_argument("--tetes", type=int, default=8)
    p.add_argument("--abandon", type=float, default=0.1)
    p.add_argument("--lr", type=float, default=6e-4)
    p.add_argument("--montee", type=int, default=1000)
    p.add_argument("--jetons-par-lot", type=int, default=32000)
    p.add_argument("--nom", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--garder-tokeniseur", action="store_true", help="--preparer : reprend le tokeniseur existant")
    p.add_argument("--depuis", type=Path, default=None, help="un modèle sauvé dont l'entraînement repart (mêmes dimensions)")
    p.add_argument("--compiler", action="store_true", help="torch.compile du corps du réseau")
    p.add_argument("--plan2", action="store_true", help="les trajectoires du plan 2 (PLAN-REFLEXION §13) : chemins de calque, requêtes "
                   "génériques, conversation rangée dans takalaya ; l'exécuteur du modèle sauvé doit les rendre")
    p.add_argument("--natures", action="store_true", help="les trajectoires affichent la nature des valeurs (monde B, PLAN-AGENT §9.10) : "
                   "noté dans le modèle sauvé, l'exécuteur des mesures fait de même")
    p.add_argument("--patience", type=int, default=0, help="arrêt quand la perte de validation n'a pas baissé depuis N époques (0 : jamais)")
    args = p.parse_args(argv)
    if args.preparer:
        print(json.dumps(preparer(args.trajectoires, args.dossier, args.tokeniseur, garder_tokeniseur=args.garder_tokeniseur), indent=1))
        return
    fixer_pres_de_la_carte()            # les cœurs du nœud NUMA de la carte (second audit §1.3)
    print(json.dumps(entrainer(args), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
