#!/usr/bin/env python3
"""L'imitation du pilote sur les démonstrations pointées (`demonstrations.py`), à une taille donnée (PLAN-REFLEXION §9).

    cd poc && ../.venv/bin/python pilote/entrainer.py --taille 5m --epoques 6 --sortie data/modeles/pilote-5m.pt

À quoi ça sert : apprendre, par imitation de la politique écrite, à choisir l'action suivante dans ce que takalaya permet et à écrire la
phrase. Toute une démonstration passe en un seul passage du réseau (l'attention par pas, `modele.masque_d_attention`) ; la perte est
l'entropie croisée de chaque choix SOUS SON MASQUE (le réseau ne paie jamais pour une action que takalaya interdit).

Validation : 1 % des questions (crc32 de la question, comme le modèle actuel) ; le modèle gardé est celui de la meilleure perte de
validation. La carte est partagée avec un autre entraînement : la mémoire du processus est bornée (`--fraction`, 0,3 par défaut).
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import pickle
import random
import sys
import time
import zlib
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.etat import A_DEUX_NOEUDS, ETENDUE_MAX, S_FOLLOW, S_RESOLVE, descriptif_de_relation  # noqa: E402
from pilote.modele import G_NOEUD, G_QTOK, NOM_MAX, TAILLES, TRAITS, Encodeur, construire_reseau, nombre_de_parametres  # noqa: E402

TOKENISEUR = RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json"


def descriptifs(tok, relations) -> list[list[int]]:
    return [tok.encode(descriptif_de_relation(r)).ids for r in relations]


def en_validation(question: str) -> bool:
    return zlib.crc32(question.encode("utf-8")) % 100 == 0


def entrees_de_say(say: list) -> list:
    """Les entrées de la phrase (ce que le réseau a écrit avant chaque position) : chaque morceau sauf le dernier, un nœud recopié étant
    représenté par son premier slot."""
    return [(g, v if g == 0 else v[0]) for g, v in say[:-1]]


def collationner(recs: list[dict], enc: Encodeur):
    """Un lot de démonstrations → les tenseurs du réseau (entrée, cibles et masques de chaque choix)."""
    import torch
    seqs = [enc.sequence(r["q"], r["blocs"], len(r["decisions"]), fin=r["decisions"][-1][0], say_entrees=entrees_de_say(r["say"]))
            for r in recs]
    B = len(recs)
    S = max(len(s.genre) for s in seqs)
    A = max(len(r["decisions"]) for r in recs)
    P = max(len(s.idx_say) for s in seqs)
    R = len(enc.descriptifs)
    z = lambda *forme, v=0, t=torch.long: torch.full(forme, v, dtype=t)  # noqa: E731
    lot = {"genre": z(B, S), "jeton": z(B, S), "pos": z(B, S), "ne": z(B, S), "say": z(B, S, t=torch.bool), "rel": z(B, S, v=-1),
           "traits": z(B, S, len(TRAITS)), "nom": z(B, S, NOM_MAX), "sac": z(B, S, R, t=torch.bool),
           "idx_act": z(B, A, v=-1), "sorte": z(B, A, v=-1), "m_sorte": z(B, A, 7, t=torch.bool), "a": z(B, A, v=-1), "b": z(B, A, v=-1),
           "rel_cible": z(B, A, v=-1), "debut": z(B, A, v=-1), "fin": z(B, A, v=-1), "m_a": z(B, A, S, t=torch.bool),
           "m_b": z(B, A, S, t=torch.bool), "m_rel": z(B, A, S, t=torch.bool), "m_fin": z(B, A, S, t=torch.bool),
           "m_q": z(B, S, t=torch.bool), "m_noeuds": z(B, S, t=torch.bool),
           "idx_say": z(B, P, v=-1), "say_vocab": z(B, P, v=-1), "say_copie": z(B, P, S, t=torch.bool)}
    d = enc.descriptifs
    desc = torch.zeros(R, NOM_MAX, dtype=torch.long)
    for k, x in enumerate(d):
        desc[k, :len(x)] = torch.tensor(x)
    lot["descriptifs"] = desc
    for i, (r, s) in enumerate(zip(recs, seqs)):
        n = len(s.genre)
        lot["genre"][i, :n] = torch.tensor(s.genre)
        lot["jeton"][i, :n] = torch.tensor(s.jeton)
        lot["pos"][i, :n] = torch.tensor(s.pos)
        lot["ne"][i, :n] = torch.tensor(s.ne)
        lot["say"][i, :n] = torch.tensor(s.say)
        lot["rel"][i, :n] = torch.tensor(s.rel)
        lot["traits"][i, :n] = torch.tensor(s.traits)
        for j, nom in enumerate(s.nom):
            if nom:
                lot["nom"][i, j, :len(nom)] = torch.tensor(nom)
        for j, sac in enumerate(s.sac):
            if sac:
                lot["sac"][i, j, list(sac)] = True
        lot["m_q"][i, s.idx_q] = True
        if s.idx_slot:
            lot["m_noeuds"][i, s.idx_slot] = True
        q_de = {k: s.idx_q[k] for k in range(len(s.idx_q))}
        for k, (sorte, a, b, rel, debut, fin, bits, m_a, m_b, m_rel) in enumerate(r["decisions"]):
            lot["idx_act"][i, k] = s.idx_act[k]
            lot["sorte"][i, k] = sorte
            lot["m_sorte"][i, k] = torch.tensor([(bits >> j) & 1 == 1 for j in range(7)])
            if sorte == S_FOLLOW or sorte in A_DEUX_NOEUDS:
                lot["a"][i, k] = s.idx_slot[a]
                lot["m_a"][i, k, [s.idx_slot[x] for x in m_a]] = True
            if sorte in A_DEUX_NOEUDS:
                lot["b"][i, k] = s.idx_slot[b]
                lot["m_b"][i, k, [s.idx_slot[x] for x in m_b]] = True
            if sorte == S_FOLLOW:
                lot["rel_cible"][i, k] = s.idx_sortie[(a, rel)]
                lot["m_rel"][i, k, [s.idx_sortie[(a, x)] for x in m_rel]] = True
            if sorte == S_RESOLVE and fin in q_de:
                lot["debut"][i, k] = q_de[debut]
                lot["fin"][i, k] = q_de[fin]
                lot["m_fin"][i, k, [q_de[j] for j in range(debut, min(len(s.idx_q), debut + ETENDUE_MAX))]] = True
        for p, (genre, valeur) in enumerate(r["say"][:len(s.idx_say)]):
            lot["idx_say"][i, p] = s.idx_say[p]
            if genre == 0:
                lot["say_vocab"][i, p] = valeur
            else:
                lot["say_copie"][i, p, [s.idx_slot[x] for x in valeur]] = True
    return lot


class Lots:
    """Les démonstrations en lots de longueurs voisines (moins de remplissage), mélangés à chaque époque."""

    def __init__(self, recs: list[dict], par_lot: int, graine: int = 0) -> None:
        self.recs = recs
        self.par_lot = par_lot
        self.graine = graine
        self.longueurs = [len(r["q"]) + 6 * len(r["decisions"]) + len(r["say"]) for r in recs]

    def epoque(self, e: int) -> list[list[int]]:
        rng = random.Random(self.graine + e)
        ordre = sorted(range(len(self.recs)), key=lambda i: (self.longueurs[i], rng.random()))
        lots = [ordre[k:k + self.par_lot] for k in range(0, len(ordre), self.par_lot)]
        rng.shuffle(lots)
        return lots


class _Collation:
    def __init__(self, recs, enc):
        self.recs, self.enc = recs, enc

    def __call__(self, idx):
        return collationner([self.recs[i] for i in idx[0]], self.enc)


def charger_demonstrations(motif: str) -> list[dict]:
    recs = []
    for chemin in sorted(glob.glob(motif)):
        recs += pickle.load(open(chemin, "rb"))
    return recs


def main(argv: list[str] | None = None) -> None:
    import torch
    from intellect.requetes import RELATIONS
    from pilote.jetons import charger
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--demonstrations", default=str(RACINE_POC / "data" / "jeux" / "pilote" / "v2" / "train.*.pkl"))
    p.add_argument("--taille", choices=sorted(TAILLES), default="5m")
    p.add_argument("--epoques", type=int, default=6)
    p.add_argument("--par-lot", type=int, default=128)
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--fraction", type=float, default=0.3, help="la part de la carte que ce processus peut prendre")
    p.add_argument("--appareil", default="cuda")
    p.add_argument("--ouvriers", type=int, default=6)
    args = p.parse_args(argv)
    tok = charger(TOKENISEUR)
    enc = Encodeur(descriptifs(tok, RELATIONS))
    t0 = time.time()
    recs = charger_demonstrations(args.demonstrations)
    if args.limite:
        recs = recs[:args.limite]
    val = [r for r in recs if en_validation(r["question"])]
    train = [r for r in recs if not en_validation(r["question"])]
    print(f"{len(train):,} démonstrations d'entraînement, {len(val):,} de validation ({time.time() - t0:.0f} s)", flush=True)
    if args.appareil == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.fraction)
    torch.manual_seed(0)
    config = TAILLES[args.taille]
    reseau = construire_reseau(vocabulaire=tok.get_vocab_size(), relations=len(RELATIONS), **config).to(args.appareil)
    n_param = nombre_de_parametres(reseau)
    print(f"taille {args.taille} : {n_param:,} paramètres ({config})", flush=True)
    lr = args.lr or (2e-3 if config["d"] <= 256 else 1e-3 if config["d"] <= 384 else 6e-4)
    opt = torch.optim.AdamW(reseau.parameters(), lr=lr, weight_decay=0.01, betas=(0.9, 0.98))
    lots_train = Lots(train, args.par_lot)
    lots_val = Lots(val, args.par_lot).epoque(0)
    pas_total = args.epoques * math.ceil(len(train) / args.par_lot)
    echauffement = min(1000, pas_total // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / echauffement) *
                                              (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1, s / pas_total)))))
    def chargeur(ensemble, lots):
        return torch.utils.data.DataLoader(lots, batch_size=1, num_workers=args.ouvriers,
                                           collate_fn=_Collation(ensemble, enc), prefetch_factor=4 if args.ouvriers else None)
    meilleure, journal = float("inf"), []
    pas = 0
    dtype = torch.bfloat16 if args.appareil == "cuda" else torch.float32

    def vers(lot):
        return {k: v.to(args.appareil, non_blocking=True) for k, v in lot.items()}
    for e in range(args.epoques):
        reseau.train()
        t_e = time.time()
        somme, n = 0.0, 0
        for lot in chargeur(train, lots_train.epoque(e)):
            lot = vers(lot)
            with torch.autocast(args.appareil, dtype=dtype, enabled=args.appareil == "cuda"):
                H = reseau(lot)
                perte, _ = reseau.perte(H, lot)
            opt.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            opt.step()
            sched.step()
            pas += 1
            somme, n = somme + float(perte.detach()), n + 1
            if pas % 200 == 0:
                print(f"  époque {e + 1} pas {pas:,} / {pas_total:,} · perte {somme / n:.4f} · {time.time() - t_e:.0f} s", flush=True)
        reseau.eval()
        vs, vn, det = 0.0, 0, {}
        with torch.no_grad():
            for lot in chargeur(val, lots_val):
                lot = vers(lot)
                with torch.autocast(args.appareil, dtype=dtype, enabled=args.appareil == "cuda"):
                    H = reseau(lot)
                    perte, d = reseau.perte(H, lot)
                vs, vn = vs + float(perte), vn + 1
                for k, v in d.items():
                    det[k] = det.get(k, 0.0) + float(v)
        val_perte = vs / max(1, vn)
        ligne = {"epoque": e + 1, "perte": round(somme / max(1, n), 5), "validation": round(val_perte, 5),
                 "validation_par_sortie": {k: round(v / max(1, vn), 5) for k, v in det.items()}, "duree_s": round(time.time() - t_e)}
        journal.append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if val_perte < meilleure:
            meilleure = val_perte
            args.sortie.parent.mkdir(parents=True, exist_ok=True)
            torch.save({"etat": reseau.state_dict(), "config": reseau.config, "taille": args.taille, "parametres": n_param,
                        "relations": list(RELATIONS), "tokeniseur": str(TOKENISEUR), "journal": journal, "epoque": e + 1}, args.sortie)
    resume = {"taille": args.taille, "parametres": n_param, "config": config, "journal": journal, "duree_s": round(time.time() - t0),
              "demonstrations": len(train), "validation": len(val), "meilleure_validation": meilleure}
    if args.appareil == "cuda":
        resume["pic_carte_go"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    args.sortie.with_suffix(".json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
