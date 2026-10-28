#!/usr/bin/env python3
"""Entraîner et mesurer le lecteur appris (PLAN-INTELLECT §8.3.2) sur le jeu de supervision distante (§8.3.1).

    .venv/bin/python poc/ingestion/entrainer_lecteur.py --modele petit --sous-ensemble sur
    .venv/bin/python poc/ingestion/entrainer_lecteur.py --modele petit --sous-ensemble tout --epoques 8
    .venv/bin/python poc/ingestion/entrainer_lecteur.py --modele ouvert --sous-ensemble tout --epoques 2 --lot 64
    .venv/bin/python poc/ingestion/entrainer_lecteur.py --evaluer poc/data/modeles/lecteur.petit.tout.pt

À quoi ça sert : produire le fichier du lecteur que la règle `regles/lecteur_appris.py` charge, et les chiffres qui le comparent à l'autre
modèle. Train (`train.jsonl`, 242 506 positifs et 177 143 négatifs) est coupé en apprentissage et validation (10 %, par article : toutes
les phrases d'un même article du même côté) ; l'arrêt se fait sur la validation (le meilleur F1 micro des relations) ; les seuils de
confiance par relation sont calés sur la validation (le plus petit seuil qui donne une précision ≥ `--precision-seuil`, 0,90) ; dev
(`dev.jsonl`, 28 316 / 18 279) n'est lu qu'à la fin, pour la mesure. `--sous-ensemble sur` n'apprend que sur les lignes dont le sujet est
écrit en clair dans une phrase de preuve (`lecteur.est_sur`, ≈ 173 000 positifs), `tout` sur tout.

Ce qu'il écrit : `poc/data/modeles/lecteur.<modele>.<sous-ensemble>.pt` (le réseau, la table des plongements, les seuils, les infos) et
`….rapport.json` / `….rapport.txt` : sur dev, précision / rappel / F1 par relation (sans seuil, à l'argmax), micro et macro, les mêmes
avec les seuils, les six confusions les plus fréquentes, la vitesse (phrases par seconde sur la carte, lot 512) et la taille (paramètres
appris, octets du fichier). Avec `--copier-vers` (défaut : `poc/data/modeles/lecteur.pt`), le modèle est copié sous le nom que la règle lit.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import sys
import time
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.lecteur import (AUCUNE, CLASSES, DIM_PLONGEMENT, INDICE_CLASSE, MODELE_OUVERT, RELATIONS, Entree, Lecteur,  # noqa: E402
                               LecteurOuvert, PetitLecteur, TablePlongements, entree_du_jeu, est_sur, lire_jeu)

DOSSIER_JEU = RACINE_POC / "data" / "jeux" / "2wiki" / "supervision"
DOSSIER_MODELES = RACINE_POC / "data" / "modeles"
BASE_DEFAUT = RACINE_POC / "data" / "takalaya" / "2wiki-tout.rkyv"


# ── les données ──

def couper_validation(lignes: list[dict], part: int = 10) -> tuple[list[dict], list[dict]]:
    """Apprentissage / validation, par article : un article sur `part` (par le hachage de son titre) va en validation.
    Exemple : 419 649 lignes → ≈ 377 000 / 42 000 ; toutes les phrases de « Jason Mewes » du même côté."""
    apprentissage, validation = [], []
    for ligne in lignes:
        (validation if zlib.crc32(ligne["titre_article"].encode()) % part == 0 else apprentissage).append(ligne)
    return apprentissage, validation


def entrees(lignes: list[dict], remplacement: float = 0.0, graine: int = 0) -> list[Entree]:
    """Les `Entree` d'une liste de lignes ; chaque sujet explicite est remplacé par la forme du titre avec la probabilité `remplacement`."""
    alea = random.Random(graine)
    sortie = []
    for ligne in lignes:
        e = entree_du_jeu(ligne, remplacement > 0 and alea.random() < remplacement)
        if e is not None:
            sortie.append(e)
    return sortie


def vocabulaire(lignes: list[dict], minimum: int = 2) -> list[str]:
    """Les jetons vus au moins `minimum` fois dans les phrases et les titres, pour la table des plongements."""
    from ingestion.lecteur import jetons
    compteur: Counter = Counter()
    for ligne in lignes:
        compteur.update(j for j, _, _ in jetons(ligne["phrase"]))
        compteur.update(j for j, _, _ in jetons(ligne["titre_article"]))
    return sorted(m for m, n in compteur.items() if n >= minimum)


def table_plongements(chemin_base: Path, chemin_plongements: Path | None, vocab: list[str]) -> TablePlongements:
    """La table des plongements takalaya des mots du vocabulaire (`TablePlongements.depuis_la_base`) ; vide si la base manque."""
    chemin_plongements = chemin_plongements or chemin_base.with_suffix(".plongements.npz")
    if not chemin_base.exists() or not chemin_plongements.exists():
        print(f"  pas de base ou de plongements ({chemin_base}, {chemin_plongements}) : table vide", file=sys.stderr)
        return TablePlongements.vide()
    import takalaya
    from intellect.plongements import Plongements
    t0 = time.time()
    base = takalaya.Archive.open(str(chemin_base))   # lecture seule, sans copie (plan 1 §4.3)
    pl = Plongements.charger(chemin_plongements)
    table = TablePlongements.depuis_la_base(base, pl, vocab)
    print(f"  table des plongements : {len(table.mots):,} mots sur {len(vocab):,} du vocabulaire ont un plongement ({time.time() - t0:.0f} s)",
          file=sys.stderr)
    return table


# ── la mesure ──

def mesurer(predictions: list[int], attendus: list[int]) -> dict:
    """Précision, rappel, F1 par relation (la classe « aucune » n'est pas une relation : prédire « aucune » pour un positif est un manque,
    prédire une relation pour un négatif une erreur), micro (sur l'ensemble des relations) et macro (moyenne des relations présentes).
    Exemple : 10 positifs « director », 8 trouvés, 1 négatif pris pour « director » → précision 8/9, rappel 8/10."""
    vp: Counter = Counter()
    fp: Counter = Counter()
    fn: Counter = Counter()
    confusions: Counter = Counter()
    for p, a in zip(predictions, attendus):
        if p == a:
            if a != 0:
                vp[a] += 1
            continue
        if p != 0:
            fp[p] += 1
        if a != 0:
            fn[a] += 1
        confusions[(CLASSES[a], CLASSES[p])] += 1
    par_relation = {}
    for k, r in enumerate(CLASSES):
        if k == 0:
            continue
        n = vp[k] + fn[k]
        if n == 0 and fp[k] == 0:
            continue
        precision = vp[k] / (vp[k] + fp[k]) if vp[k] + fp[k] else 0.0
        rappel = vp[k] / n if n else 0.0
        f1 = 2 * precision * rappel / (precision + rappel) if precision + rappel else 0.0
        par_relation[r] = {"precision": precision, "rappel": rappel, "f1": f1, "attendus": n, "predits": vp[k] + fp[k]}
    tvp, tfp, tfn = sum(vp.values()), sum(fp.values()), sum(fn.values())
    micro_p = tvp / (tvp + tfp) if tvp + tfp else 0.0
    micro_r = tvp / (tvp + tfn) if tvp + tfn else 0.0
    micro_f1 = 2 * micro_p * micro_r / (micro_p + micro_r) if micro_p + micro_r else 0.0
    presentes = [v for v in par_relation.values() if v["attendus"] > 0]
    macro_f1 = sum(v["f1"] for v in presentes) / len(presentes) if presentes else 0.0
    exactitude = sum(p == a for p, a in zip(predictions, attendus)) / max(1, len(attendus))
    return {"micro": {"precision": micro_p, "rappel": micro_r, "f1": micro_f1}, "macro_f1": macro_f1, "exactitude": exactitude,
            "par_relation": par_relation, "confusions": [{"attendu": a, "predit": p, "n": n} for (a, p), n in confusions.most_common(6)],
            "n": len(attendus)}


def caler_seuils(probabilites: np.ndarray, attendus: list[int], precision_voulue: float = 0.90) -> dict[str, float]:
    """Le seuil de confiance par relation : parmi les exemples prédits `r` (argmax), triés par confiance décroissante, le plus petit seuil tel
    que la précision des prédictions au-dessus soit ≥ `precision_voulue` ; 2,0 (jamais) si aucun seuil n'y arrive.
    Exemple : 100 prédictions « spouse » dont 85 justes ; en ne gardant que les 70 plus confiantes on a 65 justes (93 %) : le seuil est la
    confiance de la 70ᵉ."""
    predits = probabilites.argmax(1)
    seuils: dict[str, float] = {}
    for k, r in enumerate(CLASSES):
        if k == 0:
            continue
        indices = np.where(predits == k)[0]
        if len(indices) == 0:
            seuils[r] = 2.0
            continue
        conf = probabilites[indices, k]
        justes = np.array([attendus[i] == k for i in indices])
        ordre = np.argsort(-conf)
        cumul = np.cumsum(justes[ordre]) / np.arange(1, len(ordre) + 1)
        bons = np.where(cumul >= precision_voulue)[0]
        seuils[r] = float(conf[ordre[bons[-1]]]) if len(bons) else 2.0
    return seuils


def appliquer_seuils(probabilites: np.ndarray, seuils: dict[str, float]) -> list[int]:
    predits = probabilites.argmax(1)
    sortie = []
    for i, k in enumerate(predits):
        if k != 0 and probabilites[i, k] < seuils.get(CLASSES[k], 2.0):
            k = 0
        sortie.append(int(k))
    return sortie


# ── l'entraînement ──

def entrainer(genre: str, apprentissage: list[dict], validation: list[dict], table: TablePlongements, epoques: int, lot: int, lr: float,
              remplacement: float, appareil: str, graine: int, journal: Path | None = None, pas_max: int | None = None,
              ouvriers: int = 2) -> tuple:
    """La boucle : AdamW, montée linéaire puis descente linéaire, bf16 sur la carte, une évaluation sur la validation par époque, le meilleur
    état gardé (F1 micro) ; les tableaux d'un lot sont calculés par `ouvriers` processus du DataLoader. Rend (réseau, tokenizer ou None,
    historique)."""
    import torch
    torch.manual_seed(graine)
    random.seed(graine)
    if genre == "petit":
        reseau = PetitLecteur.construire(table)
        tokenizer = None
    else:
        reseau, tokenizer = LecteurOuvert.construire()
    reseau.to(appareil)
    appris = [p for p in reseau.parameters() if p.requires_grad]
    print(f"  paramètres appris : {sum(p.numel() for p in appris):,}", file=sys.stderr)
    optimiseur = torch.optim.AdamW(appris, lr=lr, weight_decay=0.01)
    pas_par_epoque = math.ceil(len(apprentissage) / lot)
    total = pas_par_epoque * epoques if pas_max is None else min(pas_max, pas_par_epoque * epoques)
    chauffe = max(1, min(1000, total // 20))

    def taux(pas: int) -> float:
        return pas / chauffe if pas < chauffe else max(0.02, (total - pas) / max(1, total - chauffe))

    planning = torch.optim.lr_scheduler.LambdaLR(optimiseur, taux)
    perte_fn = torch.nn.CrossEntropyLoss()
    valid = entrees(validation)
    attendus_valid = [e.classe for e in valid]
    meilleur, meilleur_etat, historique = -1.0, None, []
    pas = 0
    ecrivain = None
    if journal is not None:
        try:
            from torch.utils.tensorboard import SummaryWriter
            ecrivain = SummaryWriter(str(journal))
        except Exception:
            ecrivain = None
    class Donnees(torch.utils.data.Dataset):
        def __init__(self, ex: list[Entree]) -> None:
            self.ex = ex

        def __len__(self) -> int:
            return len(self.ex)

        def __getitem__(self, i: int) -> Entree:
            return self.ex[i]

    def assembler(morceau: list[Entree]):
        """Un lot : les tableaux du modèle (calculés dans les ouvriers du DataLoader) et les classes."""
        cibles = torch.tensor([e.classe for e in morceau])
        if genre == "petit":
            return [torch.as_tensor(t) for t in PetitLecteur.tableaux(morceau, table)], cibles
        return list(LecteurOuvert.tableaux(morceau, tokenizer)), cibles

    for epoque in range(epoques):
        t0 = time.time()
        reseau.train()
        ex = entrees(apprentissage, remplacement, graine + epoque)
        chargeur = torch.utils.data.DataLoader(Donnees(ex), batch_size=lot, shuffle=True, collate_fn=assembler, num_workers=ouvriers,
                                               generator=torch.Generator().manual_seed(graine + epoque), persistent_workers=False)
        somme, nb = 0.0, 0
        for tableaux, cibles in chargeur:
            if pas >= total:
                break
            tableaux = [t.to(appareil, non_blocking=True) for t in tableaux]
            cibles = cibles.to(appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil.startswith("cuda")):
                logits = reseau(*tableaux)
            perte = perte_fn(logits.float(), cibles)
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(appris, 1.0)
            optimiseur.step()
            planning.step()
            pas += 1
            somme += perte.item()
            nb += 1
            if pas % 200 == 0:
                print(f"    époque {epoque + 1} pas {pas}/{total} perte {somme / nb:.3f} ({time.time() - t0:.0f} s)", file=sys.stderr)
                if ecrivain:
                    ecrivain.add_scalar("perte", somme / nb, pas)
        # la validation
        lecteur = Lecteur(reseau, genre, table, tokenizer, {}, appareil, {})
        reseau.eval()
        p = lecteur.probabilites(valid)
        mesure = mesurer([int(k) for k in p.argmax(1)], attendus_valid)
        f1 = mesure["micro"]["f1"]
        historique.append({"epoque": epoque + 1, "perte": somme / max(1, nb), "validation_f1_micro": f1, "validation_macro_f1": mesure["macro_f1"],
                           "duree_s": round(time.time() - t0)})
        print(f"  époque {epoque + 1} : perte {somme / max(1, nb):.3f} · validation F1 micro {f1:.4f} macro {mesure['macro_f1']:.4f} "
              f"({time.time() - t0:.0f} s)", file=sys.stderr)
        if ecrivain:
            ecrivain.add_scalar("validation/f1_micro", f1, pas)
        if f1 > meilleur:
            meilleur = f1
            meilleur_etat = {k: v.detach().cpu().clone() for k, v in reseau.state_dict().items()}
        if pas >= total:
            break
    if meilleur_etat is not None:
        reseau.load_state_dict(meilleur_etat)
    reseau.eval()
    return reseau, tokenizer, historique


def evaluer(lecteur: Lecteur, dev: list[dict], seuils: dict[str, float]) -> dict:
    """La mesure complète sur dev : argmax, avec seuils, par sous-ensemble (sûr / autre), vitesse."""
    import torch
    ex = entrees(dev)
    attendus = [e.classe for e in ex]
    if lecteur.appareil.startswith("cuda"):
        torch.cuda.synchronize()
    t0 = time.time()
    p = lecteur.probabilites(ex)
    if lecteur.appareil.startswith("cuda"):
        torch.cuda.synchronize()
    duree = time.time() - t0
    argmax = [int(k) for k in p.argmax(1)]
    avec_seuils = appliquer_seuils(p, seuils)
    surs = [i for i, ligne in enumerate(dev) if est_sur(ligne)]
    indices_ex = {}   # dev → ex (certaines lignes peuvent manquer)
    k = 0
    for i, ligne in enumerate(dev):
        if entree_du_jeu(ligne) is not None:
            indices_ex[i] = k
            k += 1
    def sous(indices):
        ids = [indices_ex[i] for i in indices if i in indices_ex]
        return mesurer([argmax[i] for i in ids], [attendus[i] for i in ids])
    return {"argmax": mesurer(argmax, attendus), "avec_seuils": mesurer(avec_seuils, attendus),
            "sous_ensemble_sur": sous(surs), "sous_ensemble_autre": sous([i for i in range(len(dev)) if i not in set(surs)]),
            "vitesse_phrases_par_s": len(ex) / duree, "duree_s": duree, "n": len(ex), "appareil": lecteur.appareil}


def rapport_lisible(rapport: dict) -> str:
    lignes = [f"modèle {rapport['genre']} · sous-ensemble {rapport['sous_ensemble']} · appris sur {rapport['n_apprentissage']:,} · validation "
              f"{rapport['n_validation']:,} · dev {rapport['dev']['n']:,}",
              f"paramètres appris {rapport['parametres_appris']:,} · fichier {rapport['taille_octets'] / 1e6:.1f} Mo · "
              f"{rapport['dev']['vitesse_phrases_par_s']:,.0f} phrases/s ({rapport['dev']['appareil']}) · licence {rapport['licence']}",
              f"dev (argmax) : F1 micro {rapport['dev']['argmax']['micro']['f1']:.4f} (P {rapport['dev']['argmax']['micro']['precision']:.4f} "
              f"R {rapport['dev']['argmax']['micro']['rappel']:.4f}) · macro {rapport['dev']['argmax']['macro_f1']:.4f} · exactitude "
              f"{rapport['dev']['argmax']['exactitude']:.4f}",
              f"dev (seuils ≥ {rapport['precision_seuil']:.0%} sur la validation) : P {rapport['dev']['avec_seuils']['micro']['precision']:.4f} "
              f"R {rapport['dev']['avec_seuils']['micro']['rappel']:.4f} F1 {rapport['dev']['avec_seuils']['micro']['f1']:.4f}",
              f"dev sûr : F1 micro {rapport['dev']['sous_ensemble_sur']['micro']['f1']:.4f} · dev autre (pronom, titre, hors preuve) : "
              f"{rapport['dev']['sous_ensemble_autre']['micro']['f1']:.4f}", "",
              f"{'relation':<24} {'attendus':>8} {'P':>7} {'R':>7} {'F1':>7}   {'seuil':>6} {'P seuil':>8} {'R seuil':>8}"]
    par = rapport["dev"]["argmax"]["par_relation"]
    avec = rapport["dev"]["avec_seuils"]["par_relation"]
    for r in sorted(par, key=lambda r: -par[r]["attendus"]):
        v, w = par[r], avec.get(r, {"precision": 0, "rappel": 0})
        lignes.append(f"{r:<24} {v['attendus']:>8,} {v['precision']:>7.3f} {v['rappel']:>7.3f} {v['f1']:>7.3f}   {rapport['seuils'].get(r, 2):>6.3f} "
                      f"{w['precision']:>8.3f} {w['rappel']:>8.3f}")
    lignes.append("")
    lignes.append("confusions (attendu → prédit) :")
    for c in rapport["dev"]["argmax"]["confusions"]:
        lignes.append(f"  {c['n']:>6}  {c['attendu']} → {c['predit']}")
    lignes.append("")
    for h in rapport["historique"]:
        lignes.append(f"  époque {h['epoque']} perte {h['perte']:.3f} validation F1 {h['validation_f1_micro']:.4f} ({h['duree_s']} s)")
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--modele", choices=["petit", "ouvert"], default="petit")
    p.add_argument("--sous-ensemble", choices=["sur", "tout"], default="tout")
    p.add_argument("--epoques", type=int, default=None, help="défaut : 8 pour le petit, 2 pour l'ouvert")
    p.add_argument("--lot", type=int, default=None, help="défaut : 256 pour le petit, 64 pour l'ouvert")
    p.add_argument("--lr", type=float, default=None, help="défaut : 5e-4 pour le petit, 5e-5 pour l'ouvert")
    p.add_argument("--remplacement", type=float, default=0.33, help="part des sujets explicites remplacés par la forme du titre à l'entraînement")
    p.add_argument("--precision-seuil", type=float, default=0.90)
    p.add_argument("--limite", type=int, default=None, help="n'utiliser que les N premières lignes de train (essai)")
    p.add_argument("--pas-max", type=int, default=None)
    p.add_argument("--base", type=Path, default=BASE_DEFAUT, help="la base takalaya dont les plongements donnent la table des mots (petit)")
    p.add_argument("--plongements", type=Path, default=None, help="défaut : <base>.plongements.npz")
    p.add_argument("--train", type=Path, default=DOSSIER_JEU / "train.jsonl")
    p.add_argument("--dev", type=Path, default=DOSSIER_JEU / "dev.jsonl")
    p.add_argument("--supplement", type=Path, nargs="*", default=[],
                   help="des exemples en plus, pour l'apprentissage seulement (train.declencheurs.jsonl) : les articles de la validation en sont "
                        "retirés, la validation et dev restent ceux du jeu")
    p.add_argument("--sortie", type=Path, default=None, help="défaut : poc/data/modeles/lecteur.<modele>.<sous-ensemble>.pt")
    p.add_argument("--copier-vers", type=Path, default=None, help="copier le modèle sous ce nom (celui que la règle lit : poc/data/modeles/lecteur.pt)")
    p.add_argument("--evaluer", type=Path, default=None, help="un .pt sauvé : ne fait que la mesure sur dev")
    p.add_argument("--appareil", default=None)
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--ouvriers", type=int, default=2, help="processus du DataLoader qui préparent les lots")
    p.add_argument("--journal", type=Path, default=RACINE_POC / "data" / "journaux" / "lecteur", help="dossier TensorBoard")
    args = p.parse_args(argv)
    import torch
    appareil = args.appareil or ("cuda" if torch.cuda.is_available() else "cpu")
    t_debut = time.time()

    if args.evaluer:
        lecteur = Lecteur.charger(args.evaluer, appareil)
        dev = lire_jeu(args.dev)
        mesure = evaluer(lecteur, dev, lecteur.seuils)
        rapport = {**lecteur.infos, "dev": mesure, "seuils": lecteur.seuils}
        print(rapport_lisible(rapport))
        return

    epoques = args.epoques or (8 if args.modele == "petit" else 2)
    lot = args.lot or (256 if args.modele == "petit" else 64)
    lr = args.lr or (5e-4 if args.modele == "petit" else 5e-5)
    print(f"lecture de {args.train}", file=sys.stderr)
    lignes = lire_jeu(args.train, args.limite)
    apprentissage, validation = couper_validation(lignes)
    for chemin in args.supplement:
        en_plus, retires = couper_validation(lire_jeu(chemin))
        apprentissage += en_plus
        lignes += en_plus
        print(f"  supplément {chemin.name} : {len(en_plus):,} exemples ({len(retires):,} retirés : articles de la validation)", file=sys.stderr)
    if args.sous_ensemble == "sur":
        apprentissage = [l for l in apprentissage if est_sur(l)]
    n_pos = sum(1 for l in apprentissage if l["relation"] != AUCUNE)
    print(f"  apprentissage {len(apprentissage):,} ({n_pos:,} positifs) · validation {len(validation):,}", file=sys.stderr)
    table = TablePlongements.vide()
    if args.modele == "petit":
        table = table_plongements(args.base, args.plongements, vocabulaire(lignes))
    reseau, tokenizer, historique = entrainer(args.modele, apprentissage, validation, table, epoques, lot, lr, args.remplacement, appareil,
                                              args.graine, args.journal / f"{args.modele}.{args.sous_ensemble}", args.pas_max, args.ouvriers)
    lecteur = Lecteur(reseau, args.modele, table, tokenizer, {}, appareil, {})
    valid = entrees(validation)
    p_valid = lecteur.probabilites(valid)
    seuils = caler_seuils(p_valid, [e.classe for e in valid], args.precision_seuil)
    lecteur.seuils = seuils
    print("mesure sur dev", file=sys.stderr)
    dev = lire_jeu(args.dev)
    mesure = evaluer(lecteur, dev, seuils)
    parametres = sum(p.numel() for p in reseau.parameters() if p.requires_grad)
    sortie = args.sortie or DOSSIER_MODELES / f"lecteur.{args.modele}.{args.sous_ensemble}.pt"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    infos = {"genre": args.modele, "sous_ensemble": args.sous_ensemble, "n_apprentissage": len(apprentissage), "n_validation": len(validation),
             "supplements": [str(c) for c in args.supplement],
             "parametres_appris": parametres, "licence": "MIT (microsoft/MiniLM-L12-H384-uncased)" if args.modele == "ouvert" else "à nous (entraîné de zéro)",
             "epoques": epoques, "lot": lot, "lr": lr, "remplacement": args.remplacement, "precision_seuil": args.precision_seuil,
             "historique": historique, "validation_f1_micro": max((h["validation_f1_micro"] for h in historique), default=None),
             "table_plongements_mots": len(table.mots), "date": time.strftime("%Y-%m-%d %H:%M")}
    sauve = {"genre": args.modele, "etat": {k: v.cpu() for k, v in reseau.state_dict().items()}, "seuils": seuils, "infos": infos,
             "classes": list(CLASSES), "config": {}}
    if args.modele == "petit":
        sauve["table_mots"] = table.mots
        sauve["table_vecteurs"] = table.vecteurs
    else:
        sauve["nom_modele"] = MODELE_OUVERT
    torch.save(sauve, sortie)
    infos["taille_octets"] = sortie.stat().st_size
    sauve["infos"] = infos
    torch.save(sauve, sortie)
    rapport = {**infos, "dev": mesure, "seuils": seuils, "duree_totale_s": round(time.time() - t_debut)}
    with open(sortie.with_suffix(".rapport.json"), "w", encoding="utf-8") as f:
        json.dump(rapport, f, ensure_ascii=False, indent=1)
    texte = rapport_lisible(rapport)
    sortie.with_suffix(".rapport.txt").write_text(texte + "\n", encoding="utf-8")
    print(texte)
    print(f"→ {sortie} ({time.time() - t_debut:.0f} s)")
    if args.copier_vers:
        shutil.copyfile(sortie, args.copier_vers)
        print(f"→ copié vers {args.copier_vers}")


if __name__ == "__main__":
    main()
