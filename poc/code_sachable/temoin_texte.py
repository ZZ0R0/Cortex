"""C4 pas 4 : le témoin texte — un petit modèle de langue de la taille du marcheur, entraîné sur les mêmes tâches, qui ÉCRIT le corps de
la fonction jeton par jeton au lieu de désigner des options.

À quoi ça sert : c'est la mesure qui dit si « takalaya propose, le réseau choisit » (le marcheur) bat « le réseau écrit » sur une tâche
spécifiée. Mêmes tâches d'entraînement (les références de MBPP train + prompt et du jeu du corpus que `demonstrations.py` a pu décomposer),
même arrêt (perte sur MBPP validation), même faisceau (B = 1, 8, 32), même filtre (les 3 assertions visibles dans l'ordre du score), même
juge (assertions « challenge » et juge par différence).

Un exemple, en texte avant découpage en jetons (BPE de 4 096 jetons du témoin des commits, `temoin/jeu.py`) :
    <msg> Write a function to find the perimeter of a square. <chemin> assert square_perimeter(10)==40 … <code>
    def square_perimeter(a):⏎    return 4 * a⏎<fin>
La ligne `def` est donnée ; le modèle écrit la suite jusqu'à `<fin>` ; la perte ne porte que sur ce qu'il écrit. La cible est la
référence relue par `ast` (imports du module mis en tête du corps, docstring retirée), comme l'environnement du marcheur la voit.

Taille : d 192, 6 couches, 4 têtes, cachée 768, vocabulaire 4 096 → 3,4 M de paramètres (le marcheur : 3,2 M).
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from code_sachable.entrainer import (FICHIER_MBPP, MESURES, MODELES, appareil, bilan_boucle, ecrire_mesure, juger_reponse,  # noqa: E402
                                     lire_demonstrations, partager)
from temoin.jeu import charger_tokeniseur, ids_speciaux  # noqa: E402
from temoin.reseau import Temoin, nombre_de_parametres  # noqa: E402

TAILLE = {"d": 192, "couches": 6, "tetes": 4, "cachee": 768}
SPEC_MAX, CODE_MAX = 320, 384


def texte_cible(tache: dict) -> str | None:
    """La référence comme l'environnement du marcheur la voit : imports du module en tête du corps, docstring retirée."""
    from code_sachable.demonstrations import corps_de_reference
    corps, _ = corps_de_reference(tache)
    if corps is None:
        return None
    f = ast.FunctionDef(name=tache["entree"], args=ast.parse(f"def f({', '.join(tache['parametres'])}): pass").body[0].args,
                        body=corps, decorator_list=[], returns=None, type_params=[])
    return ast.unparse(ast.fix_missing_locations(f)) + "\n"


def ligne_def(tache: dict) -> str:
    return f"def {tache['entree']}({', '.join(tache['parametres'])}):\n"


class Codeur:
    def __init__(self):
        self.tok = charger_tokeniseur()
        self.s = ids_speciaux(self.tok)

    def entree(self, tache: dict) -> list[int]:
        """`<msg> énoncé <chemin> tests <code> def f(…):⏎` (les balises du témoin des commits servent de séparateurs)."""
        spec = self.tok.encode(tache.get("enonce", "") + "\n").ids + [self.s["<chemin>"]] + \
            self.tok.encode("\n".join(tache["tests"])).ids
        return [self.s["<msg>"]] + spec[:SPEC_MAX] + [self.s["<code>"]] + self.tok.encode(ligne_def(tache)).ids

    def exemple(self, tache: dict) -> tuple[list[int], int] | None:
        cible = texte_cible(tache)
        if cible is None:
            return None
        entree = self.entree(tache)
        corps = cible[len(ligne_def(tache)):] if cible.startswith(ligne_def(tache)) else cible.split("\n", 1)[1]
        sortie = self.tok.encode(corps).ids[:CODE_MAX] + [self.s["<fin>"]]
        return entree + sortie, len(entree)


def lots(exemples: list, taille: int, dev):
    for k in range(0, len(exemples), taille):
        morceau = exemples[k:k + taille]
        L = max(len(x) for x, _ in morceau)
        ids = torch.zeros((len(morceau), L), dtype=torch.long)
        poids = torch.zeros((len(morceau), L), dtype=torch.bool)
        for b, (x, n) in enumerate(morceau):
            ids[b, : len(x)] = torch.tensor(x)
            poids[b, n:len(x)] = True                    # les jetons écrits (prédits depuis la position précédente)
        yield ids.to(dev), poids.to(dev)


def perte(reseau, ids, poids):
    logits = reseau(ids[:, :-1])
    cible = ids[:, 1:]
    m = poids[:, 1:]
    return F.cross_entropy(logits[m], cible[m])


def entrainer(args) -> None:
    dev = appareil()
    torch.manual_seed(args.graine)
    random.seed(args.graine)
    C = Codeur()
    parts = partager(lire_demonstrations(args.demos, sans_pas=True))
    ex = {}
    for p in ("train", "dev"):
        ex[p] = [e for d in parts[p] if (d.get("ok") or args.toutes) for e in [C.exemple(d)] if e is not None]
    print(f"exemples : train {len(ex['train'])}, dev {len(ex['dev'])}", flush=True)
    reseau = Temoin(C.tok.get_vocab_size(), **TAILLE).to(dev)
    print(f"paramètres : {nombre_de_parametres(reseau):,}", flush=True)
    opt = torch.optim.AdamW(reseau.parameters(), lr=args.lr, weight_decay=0.01)
    etapes = args.epoques * ((len(ex["train"]) + args.lot - 1) // args.lot)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=etapes, pct_start=0.1)
    meilleur, journal = None, []
    t0 = time.perf_counter()
    for ep in range(args.epoques):
        reseau.train()
        random.shuffle(ex["train"])
        somme, n = 0.0, 0
        for ids, poids in lots(ex["train"], args.lot, dev):
            l = perte(reseau, ids, poids)
            opt.zero_grad()
            l.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            opt.step()
            sched.step()
            somme += float(l)
            n += 1
        reseau.eval()
        with torch.no_grad():
            pd = [float(perte(reseau, i, p)) for i, p in lots(ex["dev"], args.lot, dev)]
        ligne = {"époque": ep + 1, "perte train": round(somme / max(1, n), 4), "perte dev": round(sum(pd) / max(1, len(pd)), 4),
                 "secondes": round(time.perf_counter() - t0)}
        journal.append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if meilleur is None or ligne["perte dev"] < meilleur[0]:
            meilleur = (ligne["perte dev"], ep + 1, {k: v.detach().cpu().clone() for k, v in reseau.state_dict().items()})
    torch.save({"config": reseau.config, "etat": meilleur[2], "epoque": meilleur[1], "journal": journal}, MODELES / f"{args.nom}.pt")
    ecrire_mesure(f"{args.nom}.imitation", {"paramètres": nombre_de_parametres(reseau), "meilleure époque": meilleur[1],
                                            "exemples": {p: len(v) for p, v in ex.items()}, "journal": journal})


class Ecrivain:
    """Le témoin chargé : `faisceau(tache, B)` → [(log-probabilité, programme)] par score décroissant, programmes distincts."""

    def __init__(self, nom: str, dev):
        d = torch.load(MODELES / f"{nom}.pt", map_location="cpu", weights_only=False)
        self.reseau = Temoin(**d["config"]).to(dev).eval()
        self.reseau.load_state_dict(d["etat"])
        self.C = Codeur()
        self.fin = self.C.s["<fin>"]
        self.dev = dev

    @torch.no_grad()
    def faisceau(self, tache: dict, largeur: int, pas_max: int = CODE_MAX) -> list[tuple[float, str]]:
        entree = self.C.entree(tache)
        faisceau_ = [(0.0, [])]
        finis = []
        for _ in range(pas_max):
            if not faisceau_ or len(finis) >= 4 * largeur:
                break
            ids = torch.tensor([entree + s for _, s in faisceau_], device=self.dev)
            lp = torch.log_softmax(self.reseau(ids)[:, -1].float(), -1)
            top = torch.topk(lp, min(largeur, lp.shape[-1]), dim=-1)
            candidats = []
            for b, (sc, s) in enumerate(faisceau_):
                for v, i in zip(top.values[b].tolist(), top.indices[b].tolist()):
                    candidats.append((sc + v, s + [i]))
            candidats.sort(key=lambda x: -x[0])
            nouveau = []
            for sc, s in candidats[:largeur]:
                if s[-1] == self.fin:
                    finis.append((sc, s[:-1]))
                else:
                    nouveau.append((sc, s))
            faisceau_ = nouveau
        sortie, vus = [], set()
        for sc, s in sorted(finis, key=lambda x: -x[0]):
            texte = ligne_def(tache) + self.C.tok.decode(s)
            try:
                prog = ast.unparse(ast.parse(texte)) + "\n"
            except (SyntaxError, ValueError, RecursionError):
                prog = texte
            if prog not in vus:
                vus.add(prog)
                sortie.append((sc, prog))
        return sortie


def _ouvrier(rang: int, ouvriers: int, nom: str, largeurs: list[int], ids: list[str], chemin: str) -> None:
    from code_sachable.bac import Bac
    from code_sachable.taches import lire
    dev = appareil()
    E = Ecrivain(nom, dev)
    taches = {t["id"]: t for t in lire("mbpp-full")}
    with Bac(delai=1.0) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, i in enumerate(ids):
            if k % ouvriers != rang:
                continue
            t = taches[i]
            for B in largeurs:
                t0 = time.perf_counter()
                cands = E.faisceau(t, B)
                r = {"id": i, "largeur": B, "candidats": len(cands), "vert": False, "essayes": 0,
                     "secondes recherche": round(time.perf_counter() - t0, 2)}
                progs = [p for _, p in cands]
                for k2 in range(0, len(progs), 32):
                    res = bac.tester(progs[k2:k2 + 32], t["tests"], t.get("setup", ""), arret_au_premier_vert=True)
                    for j, (etat, _) in enumerate(res):
                        r["essayes"] = k2 + j + 1
                        if etat == "vert":
                            r.update(vert=True, programme=progs[k2 + j], rang_du_vert=k2 + j + 1)
                            r.update(juger_reponse(t, progs[k2 + j], bac))
                            break
                    if r["vert"]:
                        break
                if not r["vert"] and progs:
                    r["premier"] = progs[0]
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()


def boucle(args) -> None:
    import multiprocessing as mp
    from code_sachable.taches import lire
    taches = [t for t in lire("mbpp-full") if t["cote"] == args.cote and t.get("analysable") and t.get("reference_verte", True)]
    ids = [t["id"] for t in taches][: args.limite]
    nom_sortie = args.sortie or f"{args.nom}.boucle-{args.cote}"
    dossier = MESURES / "marcheur-code"
    dossier.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(args.ouvriers):
        chemin = str(dossier / f"{nom_sortie}.part{r}.jsonl")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(r, args.ouvriers, args.nom, args.largeurs, ids, chemin))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    resultats = [json.loads(l) for c in chemins for l in open(c, encoding="utf-8")]
    with (dossier / f"{nom_sortie}.jsonl").open("w", encoding="utf-8") as f:
        for r in sorted(resultats, key=lambda x: (x["largeur"], x["id"])):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    bilan = bilan_boucle(resultats, len(ids))
    bilan["secondes"] = round(time.perf_counter() - t0)
    ecrire_mesure(f"marcheur-code/{nom_sortie}.bilan", bilan)
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    a = sous.add_parser("entrainer")
    a.add_argument("--nom", default="marcheur-code-temoin-3m")
    a.add_argument("--demos", nargs="+", default=[FICHIER_MBPP, "demonstrations-corpus-io-train+p3-dev+p3-test.jsonl"])
    a.add_argument("--toutes", action="store_true", help="toutes les références, pas seulement celles que le marcheur décompose")
    a.add_argument("--epoques", type=int, default=60)
    a.add_argument("--lot", type=int, default=16)
    a.add_argument("--lr", type=float, default=1e-3)
    a.add_argument("--graine", type=int, default=0)
    a = sous.add_parser("boucle")
    a.add_argument("--nom", default="marcheur-code-temoin-3m")
    a.add_argument("--largeurs", type=int, nargs="+", default=[1, 8, 32])
    a.add_argument("--cote", default="test")
    a.add_argument("--limite", type=int, default=None)
    a.add_argument("--ouvriers", type=int, default=2)
    a.add_argument("--sortie", default=None)
    args = p.parse_args()
    {"entrainer": entrainer, "boucle": boucle}[args.commande](args)


if __name__ == "__main__":
    main()
