#!/usr/bin/env python3
"""Entraîner et mesurer la politique à pointeur sur les traces (PLAN-INTELLECT §2.4, pièces 3 et 4 : l'imitation, puis la récompense).

    .venv/bin/python poc/intellect/entrainer_politique.py --base poc/data/takalaya/simple.rkyv --traces poc/data/jeux/genere/simple_tout.jsonl.traces.jsonl
    .venv/bin/python poc/intellect/entrainer_politique.py --base … --traces … --objectif recompense --sans-refus

À quoi ça sert : vérifier le « fini quand » (3) du §2.4 : la politique dépasse-t-elle le répondeur par règles sur des questions
générées **tenues à l'écart** ? Les traces sont coupées en apprentissage (80 %) et test (20 %) par un hachage de la question (la même
coupe à chaque lancement). Sur le test on compare : la règle (vote par les comptes, ce que `sans_modele.py` fait), la politique, et
une borne haute (la bonne réponse est-elle parmi les candidats ?).

Les deux objectifs (`--objectif`) :
- `imitation` : l'entropie croisée contre UNE case, la première dont le candidat est la réponse attendue (ou « aucune ») ;
- `recompense` : moins le log de la probabilité totale de TOUTES les cases justes (`politique.perte_recompense`) — la même notion
  revient souvent dans plusieurs lectures, chacune est une case juste ; c'est l'espérance exacte de REINFORCE avec la récompense 1/0
  que la réponse connue donne, sans tirage au sort. Une question sans case juste apprend « aucune » ; avec `--sans-refus`, elle est
  écartée de l'apprentissage (les deux objectifs font pareil).

Ce qu'il fait : charge la base et ses plongements (`<base>.plongements.npz`, calculés avant par `plongements.py`), encode les traces
(`politique.Encodeur`), entraîne `Politique` (AdamW, quelques époques, sur la carte), évalue, écrit le modèle dans
`<traces>.politique<etiquette>.pt` et le compte rendu dans `<traces>.politique<etiquette>.json`.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
import zlib
from pathlib import Path

import torch
from torch import nn

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.plongements import Plongements  # noqa: E402
from intellect.politique import CANDIDATS_MAX, Encodeur, Politique, charger_traces, lots, perte_recompense  # noqa: E402


def evaluer(modele: Politique, exemples, appareil: str, sans_candidat: int = 0) -> dict:
    """Les taux de bonnes réponses sur les exemples : la règle, la politique, la borne haute (la bonne réponse est parmi les
    candidats). Une bonne réponse est une case désignée dont le candidat est la réponse attendue — dans n'importe quelle lecture ; dire
    « aucune » n'est jamais une bonne réponse (c'est un refus, compté à part). `sans_candidat` : les traces sans exemple, comptées
    fausses dans le taux global.

    Contre la règle : `recuperations` = la politique juste là où la règle se trompe (dont `autre_lecture` : la case choisie vient d'une
    autre lecture que celle de la règle) ; `pertes` = la règle juste là où la politique se trompe."""
    modele.eval()
    justes_politique = justes_regle = bornes = total = refus = recup = recup_autre_lecture = pertes = 0
    with torch.no_grad():
        for q, r, ml, c, ld, m, cible, regle, justes in lots(exemples, 256, appareil):
            choix = modele(q, r, ml, c, ld, m).argmax(dim=1)
            reponse_possible = cible < CANDIDATS_MAX
            juste_politique = justes.gather(1, choix.unsqueeze(1)).squeeze(1).bool() & (choix < CANDIDATS_MAX)
            juste_regle = justes.gather(1, regle.unsqueeze(1)).squeeze(1).bool() & (regle < CANDIDATS_MAX)
            justes_politique += int(juste_politique.sum())
            justes_regle += int(juste_regle.sum())
            refus += int((choix == CANDIDATS_MAX).sum())
            bornes += int(reponse_possible.sum())
            total += len(cible)
            recuperee = juste_politique & ~juste_regle
            recup += int(recuperee.sum())
            ld_etendu = torch.cat([ld, torch.full((ld.shape[0], 1), -1, dtype=ld.dtype, device=ld.device)], dim=1)  # « aucune » : lecture -1
            lecture_choix = ld_etendu.gather(1, choix.unsqueeze(1)).squeeze(1)
            lecture_regle = ld_etendu.gather(1, regle.unsqueeze(1)).squeeze(1)
            recup_autre_lecture += int((recuperee & (lecture_choix != lecture_regle)).sum())
            pertes += int((juste_regle & ~juste_politique).sum())
    tout = total + sans_candidat
    return {"questions": total, "regle": round(justes_regle / total, 4), "politique": round(justes_politique / total, 4),
            "borne_haute": round(bornes / total, 4), "refus_politique": refus,
            "recuperations": recup, "recuperations_autre_lecture": recup_autre_lecture, "pertes": pertes,
            "global": {"questions": tout, "regle": round(justes_regle / tout, 4), "politique": round(justes_politique / tout, 4), "borne_haute": round(bornes / tout, 4)}}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--traces", type=Path, required=True)
    p.add_argument("--epoques", type=int, default=8)
    p.add_argument("--lot", type=int, default=128)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--objectif", choices=["imitation", "recompense"], default="imitation",
                   help="imitation : entropie croisée contre la première case juste ; recompense : -log de la probabilité totale des cases justes")
    p.add_argument("--sans-refus", action="store_true", help="n'apprend pas sur les exemples sans bonne réponse parmi les candidats (la politique ne dit alors jamais « aucune »)")
    p.add_argument("--etiquette", default="", help="ajouté au nom des fichiers écrits (<traces>.politique<etiquette>.pt / .json)")
    p.add_argument("--graine", type=int, default=0)
    args = p.parse_args(argv)

    t0 = time.time()
    torch.manual_seed(args.graine)
    pl = Plongements.charger(args.base.with_suffix(".plongements.npz"))
    enc = Encodeur(pl)
    exemples, total_traces = charger_traces(args.traces, enc, args.limite)
    def au_test(e) -> bool:
        return zlib.crc32((" ".join(e.noms) + str(e.cible)).encode()) % 5 == 0
    test = [e for e in exemples if au_test(e)]
    train = [e for e in exemples if not au_test(e) and (not args.sans_refus or e.cible < CANDIDATS_MAX)]
    sans_candidat_test = round((total_traces - len(exemples)) * len(test) / max(1, len(exemples)))   # la même proportion au test
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    carte = torch.cuda.get_device_name(0) if appareil == "cuda" else "cpu"
    plusieurs_justes = sum(1 for e in exemples if e.justes[:CANDIDATS_MAX].sum() > 1)
    print(f"{len(exemples):,} exemples ({len(train):,} apprentissage, {len(test):,} test), {len(enc.roles)} rôles, {carte}, encodage {time.time() - t0:.0f} s"
          f" · {plusieurs_justes:,} exemples ont la bonne réponse dans plusieurs cases")
    modele = Politique(n_roles=max(64, len(enc.roles) + 8)).to(appareil)
    print(f"politique : {sum(p.numel() for p in modele.parameters()):,} paramètres · objectif {args.objectif}" + (" · sans refus" if args.sans_refus else ""))
    optimiseur = torch.optim.AdamW(modele.parameters(), lr=3e-4, weight_decay=0.01)
    entropie_croisee = nn.CrossEntropyLoss()
    t_apprentissage = time.time()
    for epoque in range(args.epoques):
        modele.train()
        total = 0.0
        random.Random(epoque).shuffle(train)
        for q, r, ml, c, ld, m, cible, _, justes in lots(train, args.lot, appareil):
            optimiseur.zero_grad()
            scores = modele(q, r, ml, c, ld, m)
            l = entropie_croisee(scores, cible) if args.objectif == "imitation" else perte_recompense(scores, justes)
            l.backward()
            optimiseur.step()
            total += float(l) * len(cible)
        ev = evaluer(modele, test, appareil, sans_candidat_test)
        print(f"époque {epoque + 1}: perte {total / len(train):.3f} · test : règle {ev['regle']:.1%} · politique {ev['politique']:.1%} · borne {ev['borne_haute']:.1%}"
              f" · récupère {ev['recuperations']} (autre lecture {ev['recuperations_autre_lecture']}) · perd {ev['pertes']} · refus {ev['refus_politique']}"
              f" · global (questions sans candidat comptées fausses) : règle {ev['global']['regle']:.1%} · politique {ev['global']['politique']:.1%}")
    ev = evaluer(modele, test, appareil, sans_candidat_test)
    ev.update({"objectif": args.objectif, "sans_refus": args.sans_refus, "exemples": len(exemples), "apprentissage": len(train),
               "plusieurs_cases_justes": plusieurs_justes, "epoques": args.epoques, "carte": carte,
               "duree_apprentissage_s": round(time.time() - t_apprentissage), "duree_s": round(time.time() - t0)})
    torch.save({"etat": modele.state_dict(), "roles": enc.roles, "objectif": args.objectif}, Path(f"{args.traces}.politique{args.etiquette}.pt"))
    Path(f"{args.traces}.politique{args.etiquette}.json").write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(json.dumps(ev))


if __name__ == "__main__":
    main()
