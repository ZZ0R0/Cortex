#!/usr/bin/env python3
"""Entraîner et mesurer la politique à pointeur sur les traces (PLAN-INTELLECT §2.4, pièces 3 et 4 : l'imitation).

    .venv/bin/python poc/intellect/entrainer_politique.py --base poc/data/takalaya/simple.rkyv --traces poc/data/jeux/genere/simple_tout.jsonl.traces.jsonl

À quoi ça sert : vérifier le « fini quand » (3) du §2.4 : la politique dépasse-t-elle le répondeur par règles sur des questions
générées **tenues à l'écart** ? Les traces sont coupées en apprentissage (80 %) et test (20 %) par un hachage de la question (la même
coupe à chaque lancement). Sur le test on compare : la règle (vote par les comptes, ce que `sans_modele.py` fait), la politique, et
une borne haute (la bonne réponse est-elle parmi les candidats ?).

Ce qu'il fait : charge la base et ses plongements (`<base>.plongements.npz`, calculés avant par `plongements.py`), encode les traces
(`politique.Encodeur`), entraîne `Politique` par entropie croisée (AdamW, quelques époques, sur la carte), évalue, écrit le modèle dans
`<traces>.politique.pt` et le compte rendu dans `<traces>.politique.json`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import zlib
from pathlib import Path

import torch
from torch import nn

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.plongements import Plongements  # noqa: E402
from intellect.politique import CANDIDATS_MAX, Encodeur, Politique, charger_traces, lots  # noqa: E402


def evaluer(modele: Politique, exemples, appareil: str) -> dict:
    modele.eval()
    justes_politique = justes_regle = bornes = total = 0
    with torch.no_grad():
        for q, r, ml, c, ld, m, cible, regle in lots(exemples, 256, appareil):
            choix = modele(q, r, ml, c, ld, m).argmax(dim=1)
            justes_politique += int((choix == cible).sum())
            justes_regle += int((regle == cible).sum())
            bornes += int((cible < CANDIDATS_MAX).sum())
            total += len(cible)
    return {"questions": total, "regle": round(justes_regle / total, 4), "politique": round(justes_politique / total, 4),
            "borne_haute": round(bornes / total, 4)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--traces", type=Path, required=True)
    p.add_argument("--epoques", type=int, default=8)
    p.add_argument("--lot", type=int, default=128)
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)

    t0 = time.time()
    pl = Plongements.charger(args.base.with_suffix(".plongements.npz"))
    enc = Encodeur(pl)
    exemples = charger_traces(args.traces, enc, args.limite)
    def au_test(e) -> bool:
        return zlib.crc32((" ".join(e.noms) + str(e.cible)).encode()) % 5 == 0
    test = [e for e in exemples if au_test(e)]
    train = [e for e in exemples if not au_test(e)]
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"{len(exemples):,} exemples ({len(train):,} apprentissage, {len(test):,} test), {len(enc.roles)} rôles, {appareil}, encodage {time.time() - t0:.0f} s")
    modele = Politique(n_roles=max(64, len(enc.roles) + 8)).to(appareil)
    print(f"politique : {sum(p.numel() for p in modele.parameters()):,} paramètres")
    optimiseur = torch.optim.AdamW(modele.parameters(), lr=3e-4, weight_decay=0.01)
    perte = nn.CrossEntropyLoss()
    for epoque in range(args.epoques):
        modele.train()
        total = 0.0
        import random
        random.Random(epoque).shuffle(train)
        for q, r, ml, c, ld, m, cible, _ in lots(train, args.lot, appareil):
            optimiseur.zero_grad()
            l = perte(modele(q, r, ml, c, ld, m), cible)
            l.backward()
            optimiseur.step()
            total += float(l) * len(cible)
        ev = evaluer(modele, test, appareil)
        print(f"époque {epoque + 1}: perte {total / len(train):.3f} · test : règle {ev['regle']:.1%} · politique {ev['politique']:.1%} · borne {ev['borne_haute']:.1%}")
    ev = evaluer(modele, test, appareil)
    ev.update({"exemples": len(exemples), "apprentissage": len(train), "epoques": args.epoques, "duree_s": round(time.time() - t0)})
    torch.save({"etat": modele.state_dict(), "roles": enc.roles}, Path(str(args.traces) + ".politique.pt"))
    Path(str(args.traces) + ".politique.json").write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(json.dumps(ev))


if __name__ == "__main__":
    main()
