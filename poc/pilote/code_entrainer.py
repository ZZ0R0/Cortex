"""L'imitation du pilote sur le code (PLAN-REFLEXION §11) : les démonstrations de `code_demonstrations.py`, une perte par décision.

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_entrainer --taille 2m --epoques 12` (carte graphique ; `nvidia-smi` avant :
≥ 6 Go libres ; la part de la carte est bornée par `--part-carte`).

À quoi ça sert : chaque pas de démonstration (hors pas exclus : l'erreur injectée elle-même, les pas hors de la grammaire du pilote)
devient un exemple : l'état en lignes, puis la suite des décisions de l'action du solveur, chacune avec sa liste de candidats et ses
cibles. La perte est la somme, sur les décisions, de −log de la probabilité des candidats cibles (plusieurs candidats peuvent porter la
même clé : « False » du but et « False » connu). La décision d'avant entre dans la suivante par le vecteur du candidat du solveur (forçage
par l'enseignant). Mesures à chaque époque sur le dev : décisions justes, actions entièrement justes.

Le modèle est écrit dans `data/modeles/pilote-code-<taille>.pt` (le meilleur sur le dev, en actions justes) avec sa configuration, et le
journal dans `data/mesures/pilote.code-<taille>.entrainement.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import pickle
import random
import time
from pathlib import Path

import numpy as np
import torch

from pilote.code_etat import K, LARGEUR_LIGNE

RACINE_POC = Path(__file__).resolve().parent.parent
DEMONSTRATIONS = RACINE_POC / "data" / "jeux" / "pilote" / "code"
MODELES = RACINE_POC / "data" / "modeles"
MESURES = RACINE_POC / "data" / "mesures"


def charger(split: str, dossier: Path = DEMONSTRATIONS, familles: set[str] | None = None, ablations: frozenset = frozenset()) -> list[dict]:
    """Les pas gardés d'un côté (sans les exclus), au format compact de `assembler` ; `ablations` (PLAN-FUSION F0, `code_etat.ABLATIONS`) :
    ce que l'on retire des lignes avant d'apprendre."""
    with open(dossier / f"{split}.pkl", "rb") as f:
        pas = pickle.load(f)
    return [compacter(p, ablations) for p in pas if not p["exclu"] and p["lignes"] is not None and (familles is None or p["famille"] in familles)]


def compacter(p: dict, ablations: frozenset = frozenset()) -> dict:
    """Un pas en tableaux prêts à assembler : la décision de la sorte en tête (ses candidats sont les sortes permises)."""
    sortes = [(K["sorte"], 0, np.array([[-1, s, 0, -1] for s in p["sortes"]], dtype=np.int32), [p["sorte"]])]
    decisions = sortes + p["decisions"]
    lignes, hors = p["lignes"], p["hors"]
    aretes = p.get("aretes")
    if "sans_aretes_de_faits" in ablations:          # PLAN-FUSION F3 : les faits de P4 gardent leur ligne, perdent leurs arêtes
        from pilote.code_graphe_erreurs import retirer_les_aretes_de_faits
        aretes = retirer_les_aretes_de_faits(aretes, p.get("faits"))
    if ablations:
        from pilote.code_etat import ablater_lignes
        lignes, hors = ablater_lignes(lignes, ablations), ablater_lignes(hors, ablations)
        if "sans_traits" in ablations:      # le rang `valeur_actuelle` des candidats d'une décision `valeur` (voir `code_etat.ABLATIONS`)
            decisions = [(s, c, (np.concatenate([cands[:, :2], np.zeros_like(cands[:, 2:3]), cands[:, 3:]], 1) if s == K["valeur"] else cands), t)
                         for s, c, cands, t in decisions]
    return {"lignes": lignes, "hors": hors, "decisions": decisions, "famille": p["famille"], "tâche": p["tâche"], "aretes": aretes}


def assembler(pas: list[dict], appareil) -> dict:
    """Un lot (voir `PiloteCode.perte`) : les lignes complétées, les nœuds hors de l'état mis bout à bout, tous les candidats de toutes
    les décisions mis bout à bout (avec leur groupe = pas × décision), la cible, et le candidat choisi de chaque décision."""
    B = len(pas)
    E = max(p["lignes"].shape[0] for p in pas)
    D = max(len(p["decisions"]) for p in pas)
    lignes = np.zeros((B, E, LARGEUR_LIGNE), dtype=np.int64)
    masque = np.zeros((B, E), dtype=bool)
    sortes = np.zeros((B, D), dtype=np.int64)
    contextes = np.zeros((B, D), dtype=np.int64)
    masque_d = np.zeros((B, D), dtype=bool)
    choisi = np.full((B, D), -1, dtype=np.int64)
    hors, cands, lot_du_candidat, groupe, cible = [], [], [], [], []
    n_hors, n = 0, 0
    for b, p in enumerate(pas):
        e = p["lignes"].shape[0]
        lignes[b, :e] = p["lignes"]
        masque[b, :e] = True
        if p["hors"].shape[0]:
            hors.append(p["hors"])
        for j, (sorte, contexte, c, cibles) in enumerate(p["decisions"]):
            sortes[b, j], contextes[b, j], masque_d[b, j] = sorte, contexte, True
            c = c.copy()
            c[:, 3] = np.where(c[:, 3] >= 0, c[:, 3] + n_hors, -1)
            cands.append(c)
            k = c.shape[0]
            lot_du_candidat.append(np.full(k, b))
            groupe.append(np.full(k, b * D + j))
            t = np.zeros(k, dtype=np.float32)
            t[cibles] = 1
            cible.append(t)
            choisi[b, j] = n + cibles[0]
            n += k
        n_hors += p["hors"].shape[0]
    t = lambda x, dtype=torch.long: torch.as_tensor(x, dtype=dtype).to(appareil, non_blocking=True)  # noqa: E731
    aretes = None
    if any(p.get("aretes") is not None for p in pas):      # le calque de travail (PLAN-FUSION F2) : les arêtes en indices globaux
        from pilote.code_graphe import aretes_du_lot
        aretes = aretes_du_lot(pas, E, appareil)
    return {"lignes": t(lignes), "masque": t(masque, torch.bool), "aretes": aretes,
            "hors": t(np.concatenate(hors) if hors else np.zeros((0, LARGEUR_LIGNE))),
            "candidats": t(np.concatenate(cands)), "lot_du_candidat": t(np.concatenate(lot_du_candidat)),
            "groupe": t(np.concatenate(groupe)), "cible": t(np.concatenate(cible), torch.float32),
            "choisi": t(choisi), "sortes": t(sortes), "contextes": t(contextes), "masque_d": t(masque_d, torch.bool)}


def traits_des(dossier: Path) -> list[str]:
    """Les traits de l'état avec lesquels les démonstrations ont été faites (`traits.json`, vide avant le 28 octobre)."""
    f = Path(dossier) / "traits.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def evaluer(reseau, pas: list[dict], appareil, lot: int = 256) -> dict:
    reseau.eval()
    total = {"décisions": 0, "décisions justes": 0, "actions": 0, "actions justes": 0}
    pertes = []
    with torch.no_grad():
        for k in range(0, len(pas), lot):
            perte, bilan = reseau.perte(assembler(pas[k:k + lot], appareil))
            pertes.append(float(perte) * bilan["décisions"])
            for c in total:
                total[c] += bilan[c]
    reseau.train()
    return {**total, "perte": round(sum(pertes) / max(1, total["décisions"]), 5),
            "décisions justes %": round(100 * total["décisions justes"] / max(1, total["décisions"]), 3),
            "actions justes %": round(100 * total["actions justes"] / max(1, total["actions"]), 3)}


def evaluer_par_decision(reseau, pas: list[dict], appareil, vocabulaire: dict, lot: int = 256) -> dict:
    """La justesse de l'imitation par sorte de décision (dev forcé par l'enseignant) : pour chaque décision, le candidat de plus haut
    score est-il une cible ? Groupé par (sorte de décision, symbole de contexte) : « valeur / attr:nom », « valeur / mot:texte » (un
    morceau d'un texte libre), « source / mot:éditer », « rang / mot:coupe »… Rend {clé: [justes, total]}."""
    from pilote.code_etat import DECISIONS
    symboles = vocabulaire["symboles"]
    reseau.eval()
    comptes: dict[str, list[int]] = {}
    with torch.no_grad():
        for k in range(0, len(pas), lot):
            morceau = pas[k:k + lot]
            l = assembler(morceau, appareil)
            scores, _ = reseau.scores_du_lot(l)
            g = l["groupe"]
            B, D = l["sortes"].shape
            G = B * D
            plus_haut = torch.full((G,), -1e9, device=scores.device, dtype=scores.dtype).scatter_reduce(0, g, scores, "amax")
            pris = (scores >= plus_haut[g]) & (l["cible"] > 0)
            juste = (torch.zeros(G, device=scores.device).index_add(0, g, pris.float()) > 0).reshape(B, D).cpu().numpy()
            sortes, contextes, masque = l["sortes"].cpu().numpy(), l["contextes"].cpu().numpy(), l["masque_d"].cpu().numpy()
            for b in range(B):
                for j in range(D):
                    if not masque[b, j]:
                        continue
                    cle = f"{DECISIONS[sortes[b, j]]} / {symboles[contextes[b, j]] if contextes[b, j] else '-'}"
                    c = comptes.setdefault(cle, [0, 0])
                    c[0] += int(juste[b, j])
                    c[1] += 1
    reseau.train()
    return dict(sorted(comptes.items(), key=lambda x: -x[1][1]))


def familles_demandees(argument: str | None) -> set[str] | None:
    """Les familles gardées à l'entraînement : celles de `--familles`, ou toutes (rien) sans l'option. Jusqu'au 2 novembre 2026, le défaut était
    {paramètre, renommage, remplacement} — les trois familles du jeu v1 — alors que l'aide disait « toutes » (rapport F2 §7.7) ; aucune mesure
    n'en a dépendu (tout entraînement sur les jeux v2 / v3 passait l'option), mais un lancement de F2 a été perdu."""
    return set(x for x in argument.split(",") if x) if argument else None


def main() -> None:
    from pilote.code_modele import construire, parametres
    parser = argparse.ArgumentParser(description="l'imitation du pilote sur le code")
    parser.add_argument("--taille", default="2m")
    parser.add_argument("--epoques", type=int, default=12)
    parser.add_argument("--lot", type=int, default=128)
    parser.add_argument("--taux", type=float, default=1e-3)
    parser.add_argument("--graine", type=int, default=0)
    parser.add_argument("--part-carte", type=float, default=0.3)
    parser.add_argument("--demonstrations", type=Path, default=DEMONSTRATIONS)
    parser.add_argument("--nom", default=None, help="le nom du modèle (pilote-code-<taille> par défaut)")
    parser.add_argument("--appareil", default=None, help="cuda (par défaut s'il y en a une) ou cpu")
    parser.add_argument("--fils", type=int, default=None, help="fils de calcul sur le processeur")
    parser.add_argument("--familles", default=None, help="familles gardées, séparées par des virgules (toutes par défaut — y compris commit : "
                        "un jeu de démonstrations ne mêle jamais les tâches fabriquées et les commits)")
    parser.add_argument("--corrections", type=Path, nargs="*", default=[],
                        help="des dossiers de corrections (`code_correcteur.py`) : leurs pas s'ajoutent à ceux du train")
    parser.add_argument("--repeter-corrections", type=int, default=1, help="chaque pas de correction compté autant de fois")
    parser.add_argument("--depart", type=Path, default=None, help="un modèle dont partir (même configuration) au lieu de poids tirés")
    parser.add_argument("--par-decision", action="store_true", help="à la fin, la justesse du meilleur modèle par sorte de décision sur le dev")
    parser.add_argument("--ablation", default="", help="ablations de l'état (`code_etat.ABLATIONS` : sans_traits, sans_noms), séparées par des virgules")
    parser.add_argument("--graphe", action="store_true", help="l'encodeur par propagation (`code_graphe.PiloteGraphe`, démonstrations à arêtes) ; "
                        "--taille parmi `CONFIGURATIONS_GRAPHE` (g05m, g1m, g2m)")
    parser.add_argument("--tours", type=int, default=None, help="tours de propagation (graphe ; 3 par défaut)")
    arguments = parser.parse_args()
    from pilote.code_etat import ABLATIONS
    ablations = frozenset(x for x in arguments.ablation.split(",") if x)
    if ablations - set(ABLATIONS):
        raise SystemExit(f"ablation inconnue : {sorted(ablations - set(ABLATIONS))}")
    random.seed(arguments.graine)
    np.random.seed(arguments.graine)
    torch.manual_seed(arguments.graine)
    appareil = torch.device(arguments.appareil or ("cuda" if torch.cuda.is_available() else "cpu"))
    if arguments.fils:
        torch.set_num_threads(arguments.fils)
    if appareil.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(arguments.part_carte)
    familles = familles_demandees(arguments.familles)
    debut = time.perf_counter()
    train = charger("train", arguments.demonstrations, familles, ablations)
    dev = charger("dev", arguments.demonstrations, familles, ablations)
    corrections = [p for c in arguments.corrections for p in charger("train", c, None, ablations)]
    if corrections:
        if traits_des(arguments.demonstrations) != json.loads((arguments.corrections[0] / "resume.json").read_text(encoding="utf-8")).get("traits", []):
            raise SystemExit("les corrections n'ont pas les traits des démonstrations")
        train += corrections * arguments.repeter_corrections
    vocabulaire = json.loads((arguments.demonstrations / "vocabulaire.json").read_text(encoding="utf-8"))
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.jetons import charger as charger_tok
    jetons = charger_tok(TOKENISEUR).get_vocab_size()
    if arguments.graphe:
        from pilote.code_graphe import construire_graphe, roles_d_arete_du_vocabulaire
        roles = roles_d_arete_du_vocabulaire(vocabulaire["symboles"])
        reseau = construire_graphe(len(vocabulaire["symboles"]), jetons, roles, arguments.taille, arguments.tours)
        index = {vocabulaire["symboles"].index(r): k for k, r in enumerate(roles) if k}
        for pas_ in (*train, *dev):                     # les rôles d'arête : du symbole du vocabulaire à l'indice compact du réseau
            if pas_["aretes"] is not None and len(pas_["aretes"]):
                pas_["aretes"] = pas_["aretes"].copy()
                pas_["aretes"][:, 2] = np.vectorize(lambda r: index.get(int(r), 0))(pas_["aretes"][:, 2])
    else:
        reseau = construire(len(vocabulaire["symboles"]), jetons, arguments.taille)
    if arguments.depart:
        reseau.load_state_dict(torch.load(arguments.depart, map_location="cpu", weights_only=False)["état"])
    reseau = reseau.to(appareil)
    nom = arguments.nom or f"pilote-code-{arguments.taille}"
    print(f"{len(train)} pas d'entraînement, {len(dev)} de dev ; {parametres(reseau):,} paramètres ; {time.perf_counter() - debut:.0f} s",
          flush=True)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=arguments.taux, weight_decay=0.01)
    pas_total = arguments.epoques * math.ceil(len(train) / arguments.lot)
    echauffement = min(500, pas_total // 10)
    planif = torch.optim.lr_scheduler.LambdaLR(optimiseur, lambda s: min(1, (s + 1) / echauffement) * 0.5 * (1 + math.cos(math.pi * min(1, s / pas_total))))
    traits_du_modele = traits_des(arguments.demonstrations) + [f"ablation:{a}" for a in sorted(ablations)]
    if arguments.graphe and "graphe" not in traits_du_modele:
        traits_du_modele.append("graphe")
    journal = {"taille": arguments.taille, "paramètres": parametres(reseau), "pas d'entraînement": len(train), "pas de dev": len(dev),
               "ablations": sorted(ablations),
               "familles": sorted(familles) if familles else "toutes", "corrections": [str(c) for c in arguments.corrections], "pas de correction": len(corrections),
               "répétées": arguments.repeter_corrections, "départ": str(arguments.depart) if arguments.depart else None, "époques": []}
    meilleur = -1.0
    ordre = list(range(len(train)))
    for epoque in range(arguments.epoques):
        random.shuffle(ordre)
        t0 = time.perf_counter()
        pertes = []
        for k in range(0, len(ordre), arguments.lot):
            lot = assembler([train[i] for i in ordre[k:k + arguments.lot]], appareil)
            perte, _ = reseau.perte(lot)
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            optimiseur.step()
            planif.step()
            pertes.append(float(perte.detach()))
        mesure = evaluer(reseau, dev, appareil)
        ligne = {"époque": epoque + 1, "perte": round(sum(pertes) / len(pertes), 5), "secondes": round(time.perf_counter() - t0), **{
            f"dev {k}": v for k, v in mesure.items()}}
        journal["époques"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if mesure["actions justes %"] > meilleur:
            meilleur = mesure["actions justes %"]
            MODELES.mkdir(parents=True, exist_ok=True)
            torch.save({"config": reseau.config, "état": reseau.state_dict(), "époque": epoque + 1, "taille": arguments.taille,
                        "démonstrations": str(arguments.demonstrations), "traits": traits_du_modele},
                       MODELES / f"{nom}.pt")
    journal["secondes"] = round(time.perf_counter() - debut)
    journal["meilleur dev actions justes %"] = meilleur
    if arguments.par_decision:
        d = torch.load(MODELES / f"{nom}.pt", map_location=appareil, weights_only=False)
        reseau.load_state_dict(d["état"])
        journal["dev par décision (justes, total)"] = evaluer_par_decision(reseau, dev, appareil, vocabulaire)
        print(json.dumps(journal["dev par décision (justes, total)"], ensure_ascii=False)[:3000], flush=True)
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"pilote.{nom.removeprefix('pilote-')}.entrainement.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1),
                                                                                    encoding="utf-8")


if __name__ == "__main__":
    main()
