"""C4 pas 2 et 3 : entraîner le marcheur du code (imitation des démonstrations, puis renforcement par les tests visibles) et le mesurer.

À quoi ça sert : `demonstrations.py` a décomposé chaque solution de référence en suite de choix (à chaque trou, la liste offerte et
l'indice de l'option de la référence). Ce module entraîne `marcheur.Marcheur` à désigner cette option, puis mesure :
1. **la précision du choix par sorte** sur MBPP test (le réseau reçoit l'état exact de la référence à chaque pas, « guidé ») : part des
   pas où l'option de rang 1 du réseau est celle de la référence, à côté de la même part pour le tuteur seul (son option de rang 1) ;
2. **la boucle fermée** sur les 499 tâches de MBPP test (protocole A) : recherche en faisceau (largeur B = 1, 8, 32), les programmes
   complets triés par log-probabilité, exécutés dans le bac avec les 3 assertions visibles dans cet ordre ; le premier vert est la
   réponse. Juge final (comme C3) : les assertions « challenge » quand la tâche en a ET le juge par différence (`juge.py`).
3. **le renforcement** : sur MBPP train, des trajectoires tirées selon la politique, récompense 1 si le programme passe les assertions
   visibles (jamais les assertions qui jugent), REINFORCE avec la moyenne des tirages de la tâche comme ligne de base, l'imitation
   gardée comme régularisation.

Commandes (depuis `poc/`, via `./lancer.sh --fils-libres`) :
    python -m code_sachable.entrainer imiter --nom marcheur-code-3m
    python -m code_sachable.entrainer guide --nom marcheur-code-3m
    python -m code_sachable.entrainer boucle --nom marcheur-code-3m --largeurs 1 8 32 --ouvriers 4
    python -m code_sachable.entrainer renforcer --nom marcheur-code-3m --sortie marcheur-code-3m-rl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from code_sachable.marcheur import (SORTES, Marcheur, Politique, Specification, assembler, echantillonner, encoder_pas,  # noqa: E402
                                    faisceau, nombre_de_parametres)

DEMOS = RACINE_POC / "data" / "connaissance" / "c4"
MODELES = RACINE_POC / "data" / "modeles"
MESURES = RACINE_POC / "data" / "mesures"
FRACTION_CARTE = 6.0 / 16.0          # au plus 6 Go de la carte (un autre entraînement l'utilise)


def appareil():
    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(FRACTION_CARTE)
        return torch.device("cuda")
    return torch.device("cpu")


# ═══════════════════════════════ les données ═══════════════════════════════

def lire_demonstrations(fichiers: list[str], sans_pas: bool = False) -> list[dict]:
    """Les démonstrations des fichiers ; `sans_pas` : la spécification et le verdict seulement (le témoin texte n'a pas besoin des listes)."""
    sortie = []
    for f in fichiers:
        chemin = DEMOS / f
        if not chemin.exists():
            continue
        with chemin.open(encoding="utf-8") as g:
            for l in g:
                d = json.loads(l)
                if sans_pas:
                    d["pas"] = []
                sortie.append(d)
    return sortie


def pas_encodes(demos: list[dict], deja_ecrit: str = "tout", anonyme: bool = False) -> list[dict]:
    """Chaque pas des démonstrations réussies, encodé, avec sa cible et sa sorte (`deja_ecrit` : voir `marcheur.traits_des_options`)."""
    sortie = []
    for d in demos:
        if not d.get("ok"):
            continue
        spec = Specification(d)
        for p in d["pas"]:
            x = encoder_pas(spec, p["sorte"], p["site"], p["texte"], p["options"], deja_ecrit, anonyme)
            x["cible"] = p["cible"]
            x["nom_sorte"] = p["sorte"]
            x["id"] = d["id"]
            sortie.append(x)
    return sortie


FICHIER_MBPP = "demonstrations-mbpp-full-train+validation+prompt+test.jsonl"


def partager(demos: list[dict]) -> dict[str, list[dict]]:
    """train = MBPP train + prompt + jeu du corpus côté train (+ fonctions du corpus) ; dev = MBPP validation ; test = MBPP test."""
    parts = defaultdict(list)
    for d in demos:
        if d["jeu"].startswith("mbpp"):
            parts["dev" if d["cote"] == "validation" else "test" if d["cote"] == "test" else "train"].append(d)
        elif d["cote"] == "train":
            parts["train"].append(d)
    return parts


# ═══════════════════════════════ l'imitation ═══════════════════════════════

def perte_et_justes(reseau, pas: list[dict], dev) -> tuple[torch.Tensor, torch.Tensor]:
    lot = assembler(pas, dev)
    logits = reseau(lot)
    cible = torch.tensor([p["cible"] for p in pas], device=dev)
    perte = F.cross_entropy(logits, cible)
    justes = (logits.argmax(-1) == cible)
    return perte, justes


def evaluer(reseau, pas: list[dict], dev, lot: int = 64) -> dict:
    """Précision du choix par sorte (réseau, tuteur seul) et perte moyenne, sur des pas guidés."""
    reseau.eval()
    par = defaultdict(lambda: [0, 0, 0])            # sorte → [pas, justes réseau, justes tuteur]
    perte_totale = 0.0
    with torch.no_grad():
        for k in range(0, len(pas), lot):
            morceau = pas[k:k + lot]
            perte, justes = perte_et_justes(reseau, morceau, dev)
            perte_totale += float(perte) * len(morceau)
            for p, j in zip(morceau, justes.tolist()):
                c = par[p["nom_sorte"]]
                c[0] += 1
                c[1] += int(j)
                c[2] += int(p["cible"] == 0)
    n = max(1, len(pas))
    tous = [sum(v[i] for v in par.values()) for i in range(3)]
    return {"pas": tous[0], "perte": round(perte_totale / n, 4), "réseau": round(tous[1] / n, 4), "tuteur": round(tous[2] / n, 4),
            "par sorte": {s: {"pas": v[0], "réseau": round(v[1] / v[0], 4), "tuteur": round(v[2] / v[0], 4)}
                          for s, v in sorted(par.items(), key=lambda x: -x[1][0])}}


def imiter(args) -> None:
    dev = appareil()
    torch.manual_seed(args.graine)
    random.seed(args.graine)
    demos = lire_demonstrations(args.demos)
    parts = partager(demos)
    de = args.deja_ecrit
    an = args.anonyme
    train, dval, test = pas_encodes(parts["train"], de, an), pas_encodes(parts["dev"], de, an), pas_encodes(parts["test"], de, an)
    print(f"tâches décomposées : train {sum(d['ok'] for d in parts['train'])}, dev {sum(d['ok'] for d in parts['dev'])}, "
          f"test {sum(d['ok'] for d in parts['test'])} ; pas : {len(train)} / {len(dval)} / {len(test)}", flush=True)
    reseau = Marcheur(d=args.d, couches=args.couches, avec_tuteur=not args.sans_tuteur, deja_ecrit=args.deja_ecrit,
                      anonyme=args.anonyme).to(dev)
    print(f"paramètres : {nombre_de_parametres(reseau):,}", flush=True)
    opt = torch.optim.AdamW(reseau.parameters(), lr=args.lr, weight_decay=0.01)
    etapes = args.epoques * ((len(train) + args.lot - 1) // args.lot)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=etapes, pct_start=0.1)
    meilleur, journal = None, []
    t0 = time.perf_counter()
    for ep in range(args.epoques):
        reseau.train()
        random.shuffle(train)
        somme = 0.0
        for k in range(0, len(train), args.lot):
            perte, _ = perte_et_justes(reseau, train[k:k + args.lot], dev)
            opt.zero_grad()
            perte.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            opt.step()
            sched.step()
            somme += float(perte) * len(train[k:k + args.lot])
        ev = evaluer(reseau, dval, dev)
        ligne = {"époque": ep + 1, "perte train": round(somme / len(train), 4), "perte dev": ev["perte"], "dev réseau": ev["réseau"],
                 "dev tuteur": ev["tuteur"], "secondes": round(time.perf_counter() - t0)}
        journal.append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if meilleur is None or -ev["réseau"] < meilleur[0]:          # la meilleure précision du choix sur le dev
            meilleur = (-ev["réseau"], ep + 1, {k: v.detach().cpu().clone() for k, v in reseau.state_dict().items()})
    reseau.load_state_dict(meilleur[2])
    MODELES.mkdir(parents=True, exist_ok=True)
    torch.save({"config": reseau.config, "etat": reseau.state_dict(), "epoque": meilleur[1], "journal": journal,
                "demos": args.demos}, MODELES / f"{args.nom}.pt")
    bilan = {"modèle": args.nom, "paramètres": nombre_de_parametres(reseau), "meilleure époque": meilleur[1],
             "train": evaluer(reseau, train, dev), "dev": evaluer(reseau, dval, dev), "test (guidé)": evaluer(reseau, test, dev),
             "journal": journal}
    ecrire_mesure(f"{args.nom}.imitation", bilan)
    print(json.dumps({k: bilan[k] for k in ("meilleure époque", "dev", "test (guidé)")}, ensure_ascii=False, indent=1))


def ecrire_mesure(nom: str, contenu: dict) -> Path:
    MESURES.mkdir(parents=True, exist_ok=True)
    chemin = MESURES / f"{nom}.json"
    chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=1), encoding="utf-8")
    return chemin


def charger(nom: str, dev) -> Marcheur:
    d = torch.load(MODELES / f"{nom}.pt", map_location="cpu", weights_only=False)
    r = Marcheur(**d["config"]).to(dev)
    r.load_state_dict(d["etat"])
    r.eval()
    return r


def guide(args) -> None:
    dev = appareil()
    reseau = charger(args.nom, dev)
    parts = partager(lire_demonstrations(args.demos))
    cfg = reseau.config
    bilan = {p: evaluer(reseau, pas_encodes(parts[p], cfg.get("deja_ecrit", "tout"), cfg.get("anonyme", False)), dev)
             for p in ("dev", "test")}
    ecrire_mesure(f"{args.nom}.guide", bilan)
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


# ═══════════════════════════════ la boucle fermée ═══════════════════════════════

def _environnement(tuteur: str = "principal"):
    """L'environnement du marcheur avec les tuteurs de C2 (`principal`) ou le tuteur de l'énoncé (`enonce`, C4 suite, levier 1)."""
    if tuteur == "enonce":
        from code_sachable.enonce import environnement_enonce, tuteurs_enonce
        return environnement_enonce(tuteurs_enonce())
    from code_sachable.demonstrations import Environnement, tuteurs_principaux
    return Environnement(tuteurs_principaux())


def juger_reponse(tache: dict, programme: str, bac) -> dict:
    """Le juge final : assertions « challenge » (s'il y en a) et juge par différence."""
    from code_sachable.juge import juger
    caches = tache.get("tests_caches") or []
    vert_caches = None
    if caches:
        (etat, _), = bac.tester([programme], caches, tache.get("setup", ""))
        vert_caches = etat == "vert"
    j = juger(tache, programme, bac)
    juste = j["verdict"] == "juste par différence" and vert_caches is not False
    return {"verdict": j["verdict"], "vert_aux_caches": vert_caches, "juste": juste}


def resoudre(env, tache: dict, politique: Politique, largeur: int, bac, budget: int | None = None) -> dict:
    t0 = time.perf_counter()
    candidats = faisceau(env, tache, politique, largeur)
    t1 = time.perf_counter()
    programmes = [p for _, p, _ in candidats][:budget]
    sortie = {"id": tache["id"], "largeur": largeur, "candidats": len(candidats), "vert": False, "essayes": 0,
              "secondes recherche": round(t1 - t0, 2)}
    for k in range(0, len(programmes), 32):
        lot = programmes[k:k + 32]
        res = bac.tester(lot, tache["tests"], tache.get("setup", ""), arret_au_premier_vert=True)
        for j, (etat, _) in enumerate(res):
            sortie["essayes"] = k + j + 1
            if etat == "vert":
                i = k + j
                sortie.update(vert=True, programme=programmes[i], logp=round(candidats[i][0], 3),
                              choix=[list(c) for c in candidats[i][2]], rang_du_vert=i + 1)
                sortie.update(juger_reponse(tache, programmes[i], bac))
                break
        if sortie["vert"]:
            break
    if not sortie["vert"] and candidats:
        sortie["premier"] = candidats[0][1]
        sortie["premiers_choix"] = [list(c) for c in candidats[0][2]]
    return sortie


def _ouvrier(rang: int, ouvriers: int, nom: str | None, largeurs: list[int], ids: list[str], chemin: str, temperature: float,
             tuteur: str = "principal", jeu: str = "mbpp-full") -> None:
    from code_sachable.bac import Bac
    from code_sachable.recherche import tache_du_protocole
    from code_sachable.taches import lire
    dev = appareil()
    reseau = charger(nom, dev) if nom else None
    pol = Politique(reseau, dev, temperature)
    env = _environnement(tuteur)
    taches = {t["id"]: tache_du_protocole(t) for t in lire(jeu)}
    with Bac(delai=1.0) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, i in enumerate(ids):
            if k % ouvriers != rang:
                continue
            for B in largeurs:
                try:
                    r = resoudre(env, taches[i], pol, B, bac)
                except (RecursionError, ValueError, KeyError, IndexError) as x:
                    r = {"id": i, "largeur": B, "erreur": f"{type(x).__name__}: {x}"[:200], "vert": False, "essayes": 0}
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()


def boucle(args) -> None:
    import multiprocessing as mp
    from code_sachable.taches import lire
    taches = [t for t in lire(args.jeu) if t["cote"] == args.cote and t.get("analysable") and t.get("reference_verte", True)]
    ids = [t["id"] for t in taches][: args.limite]
    nom_sortie = args.sortie or f"{args.nom or 'tuteur-seul'}.boucle-{args.cote}"
    dossier = MESURES / args.dossier
    dossier.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(args.ouvriers):
        chemin = str(dossier / f"{nom_sortie}.part{r}.jsonl")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(r, args.ouvriers, args.nom, args.largeurs, ids, chemin, args.temperature,
                                               args.tuteur, args.jeu))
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
    ecrire_mesure(f"{args.dossier}/{nom_sortie}.bilan", bilan)
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


def bilan_boucle(resultats: list[dict], n: int) -> dict:
    sortie = {"tâches": n}
    for B in sorted({r["largeur"] for r in resultats}):
        rs = [r for r in resultats if r["largeur"] == B]
        verts = [r for r in rs if r["vert"]]
        essais = sorted(r["essayes"] for r in rs)
        sortie[f"B = {B}"] = {
            "verts aux assertions visibles": len(verts), "justes (challenge et différence)": sum(1 for r in verts if r.get("juste")),
            "dégénérés": sum(1 for r in verts if r.get("verdict") == "dégénéré"),
            "indécidables": sum(1 for r in verts if r.get("verdict") == "indécidable"),
            "rouges aux challenge": sum(1 for r in verts if r.get("vert_aux_caches") is False),
            "programmes essayés (total)": sum(essais), "programmes essayés (médiane)": essais[len(essais) // 2] if essais else 0,
            "verts au premier programme": sum(1 for r in verts if r.get("rang_du_vert") == 1),
            "justes au premier programme": sum(1 for r in verts if r.get("rang_du_vert") == 1 and r.get("juste")),
            "erreurs": sum(1 for r in rs if "erreur" in r),
            "secondes de recherche (médiane)": sorted(r.get("secondes recherche", 0) for r in rs)[len(rs) // 2] if rs else 0,
        }
        for budget in (1, 10, 100):
            sortie[f"B = {B}"][f"justes à {budget} programmes"] = sum(1 for r in verts if r.get("juste") and r["essayes"] <= budget)
    return sortie


# ═══════════════════════════════ le renforcement ═══════════════════════════════

def rejouer(env, tache: dict, pol: Politique, choix) -> list:
    """Les pas encodés d'une suite de choix (sorte, valeur, rang, taille) rejouée depuis le début : [(pas, indice choisi)]."""
    spec = Specification(tache)
    e = env.commencer(tache)
    sortie = []
    for c in choix:
        i = c[2] - 1
        sortie.append((pol.pas_de(env, spec, e), i))
        e = env.suivant(e, i)
        if e is None:
            break
    return sortie


def renforcer(args) -> None:
    """Le renforcement par les tests sur MBPP train (comptes du domaine refaits sans la tâche). Par tâche : K trajectoires tirées selon
    la politique, récompense = vert aux assertions visibles, ligne de base = la moyenne des K (REINFORCE) ; plus l'auto-imitation : le
    plus probable des programmes du faisceau (B = 8) qui passe les assertions visibles est imité comme une démonstration. Perte =
    −Σ (R − moyenne) · Σ log p − moyenne log p(vert du faisceau) + λ · perte d'imitation (un lot de pas des démonstrations de MBPP)."""
    from code_sachable.bac import Bac
    from code_sachable.demonstrations import ComptesDomaine, Environnement, tuteurs_principaux
    from code_sachable.taches import lire
    dev = appareil()
    torch.manual_seed(args.graine)
    rng = random.Random(args.graine)
    reseau = charger(args.nom, dev)
    reseau.train()
    pol = Politique(reseau, dev, 1.0)
    T = tuteurs_principaux()
    env = Environnement(T)
    toutes = lire("mbpp-full")
    codes_train = [(t["id"], t["code"]) for t in toutes if t["cote"] == "train"]
    taches = [t for t in toutes if t["cote"] == "train" and t.get("analysable") and t.get("reference_verte", True)][: args.limite]
    demos = pas_encodes([d for d in partager(lire_demonstrations(args.demos))["train"] if d["jeu"].startswith("mbpp")])
    opt = torch.optim.AdamW(reseau.parameters(), lr=args.lr, weight_decay=0.01)
    g = torch.Generator().manual_seed(args.graine)
    journal = []
    t0 = time.perf_counter()
    with Bac(delai=1.0) as bac:
        for ep in range(args.epoques):
            rng.shuffle(taches)
            recompenses, resolues, sil = [], 0, 0
            for k, t in enumerate(taches):
                T.domaine = ComptesDomaine([c for i, c in codes_train if i != t["id"]])
                T._cache.clear()
                env._listes.clear()
                tirages = []
                pol.reseau.eval()
                for _ in range(args.tirages):
                    prog, trajet = echantillonner(env, t, pol, g)
                    tirages.append((prog, trajet))
                # l'auto-imitation : les programmes du faisceau qui passent les assertions visibles deviennent des démonstrations
                faisceau_ = faisceau(env, t, pol, args.faisceau) if args.faisceau else []
                verts_faisceau = []
                if faisceau_:
                    progs_f = [p for _, p, _ in faisceau_]
                    for (sc, p, ch), (etat, _) in zip(faisceau_, bac.tester(progs_f, t["tests"], t.get("setup", ""))):
                        if etat == "vert":
                            verts_faisceau.append(rejouer(env, t, pol, ch))
                            break                                    # le plus probable des verts
                sil += len(verts_faisceau)
                progs = [p for p, _ in tirages if p is not None]
                verts = {}
                if progs:
                    uniques = list(dict.fromkeys(progs))
                    for p, (etat, _) in zip(uniques, bac.tester(uniques, t["tests"], t.get("setup", ""))):
                        verts[p] = etat == "vert"
                R = [1.0 if (p is not None and verts.get(p)) else 0.0 for p, _ in tirages]
                recompenses += R
                resolues += int(max(R) > 0)
                moyenne = sum(R) / len(R)
                pol.reseau.train()
                termes = []
                for (p, trajet), r in zip(tirages, R):
                    a = r - moyenne
                    if a == 0 or not trajet:
                        continue
                    lot = assembler([x for x, _ in trajet], dev)
                    lp = torch.log_softmax(reseau(lot), -1)
                    idx = torch.tensor([i for _, i in trajet], device=dev)
                    termes.append(-a * lp.gather(1, idx[:, None]).sum())
                for trajet in verts_faisceau:
                    lot = assembler([x for x, _ in trajet], dev)
                    lp = torch.log_softmax(reseau(lot), -1)
                    idx = torch.tensor([i for _, i in trajet], device=dev)
                    termes.append(-args.poids_auto * lp.gather(1, idx[:, None]).mean())
                imit = rng.sample(demos, min(args.lot_imitation, len(demos)))
                perte_imit, _ = perte_et_justes(reseau, imit, dev)
                perte = args.imitation * perte_imit
                if termes:
                    perte = perte + torch.stack(termes).sum() / len(tirages)
                opt.zero_grad()
                perte.backward()
                torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
                opt.step()
                if k % 50 == 49:
                    print(f"  époque {ep + 1}, {k + 1} / {len(taches)} : récompense moyenne {sum(recompenses) / len(recompenses):.3f}, "
                          f"tâches avec un tirage vert {resolues}, avec un vert du faisceau {sil}, {time.perf_counter() - t0:.0f} s", flush=True)
            ligne = {"époque": ep + 1, "récompense moyenne": round(sum(recompenses) / max(1, len(recompenses)), 4),
                     "tâches avec un tirage vert": resolues, "tâches avec un vert du faisceau (auto-imitation)": sil, "secondes": round(time.perf_counter() - t0)}
            journal.append(ligne)
            print(json.dumps(ligne, ensure_ascii=False), flush=True)
            torch.save({"config": reseau.config, "etat": reseau.state_dict(), "journal": journal, "depuis": args.nom},
                       MODELES / f"{args.sortie}.pt")
    ecrire_mesure(f"{args.sortie}.renforcement", {"depuis": args.nom, "journal": journal, "tirages": args.tirages,
                                                  "imitation": args.imitation, "lr": args.lr})


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    a = sous.add_parser("imiter")
    a.add_argument("--nom", default="marcheur-code-3m")
    a.add_argument("--demos", nargs="+", default=[FICHIER_MBPP, "demonstrations-corpus-io-train+p3-dev+p3-test.jsonl"])
    a.add_argument("--d", type=int, default=160)
    a.add_argument("--couches", type=int, default=4)
    a.add_argument("--epoques", type=int, default=30)
    a.add_argument("--lot", type=int, default=32)
    a.add_argument("--lr", type=float, default=5e-4)
    a.add_argument("--graine", type=int, default=0)
    a.add_argument("--sans-tuteur", action="store_true", help="ablation : ni log-score ni rang du tuteur")
    a.add_argument("--deja-ecrit", default="tout", choices=("tout", "locaux"),
                   help="le trait « déjà écrit » : tout mot du programme (C4) ou les seules variables locales (C4 suite, levier 3)")
    a.add_argument("--anonyme", action="store_true", help="les paramètres écrits p1, p2… pour le réseau (C4 suite, levier 3 bis)")
    a = sous.add_parser("guide")
    a.add_argument("--nom", required=True)
    a.add_argument("--demos", nargs="+", default=[FICHIER_MBPP])
    a = sous.add_parser("boucle")
    a.add_argument("--nom", default=None, help="sans nom : le tuteur seul (ses log-scores) choisit")
    a.add_argument("--largeurs", type=int, nargs="+", default=[1, 8, 32])
    a.add_argument("--cote", default="test")
    a.add_argument("--limite", type=int, default=None)
    a.add_argument("--ouvriers", type=int, default=4)
    a.add_argument("--temperature", type=float, default=1.0)
    a.add_argument("--sortie", default=None)
    a.add_argument("--tuteur", default="principal", choices=("principal", "enonce"))
    a.add_argument("--jeu", default="mbpp-full")
    a.add_argument("--dossier", default="marcheur-code", help="sous-dossier de data/mesures")
    a = sous.add_parser("renforcer")
    a.add_argument("--nom", required=True)
    a.add_argument("--sortie", required=True)
    a.add_argument("--demos", nargs="+", default=[FICHIER_MBPP, "demonstrations-corpus-io-train+p3-dev+p3-test.jsonl"])
    a.add_argument("--epoques", type=int, default=3)
    a.add_argument("--tirages", type=int, default=8)
    a.add_argument("--lr", type=float, default=5e-5)
    a.add_argument("--imitation", type=float, default=0.5)
    a.add_argument("--lot_imitation", type=int, default=32)
    a.add_argument("--limite", type=int, default=None)
    a.add_argument("--faisceau", type=int, default=8, help="largeur du faisceau dont les verts sont imités (0 : REINFORCE seul)")
    a.add_argument("--poids_auto", type=float, default=1.0)
    a.add_argument("--graine", type=int, default=0)
    args = p.parse_args()
    {"imiter": imiter, "guide": guide, "boucle": boucle, "renforcer": renforcer}[args.commande](args)


if __name__ == "__main__":
    main()
