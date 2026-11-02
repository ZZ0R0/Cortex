"""L'imitation du pilote à graphe sur les démonstrations à essais (P5) avec un POIDS PAR FAMILLE (PLAN-REFLEXION §22.4 point 3).

Lancement : `cd poc && ../poc/lancer.sh --noeud carte --fils-libres ../.venv/bin/python -m pilote.code_essais_entrainer --taille g04m
--epoques 10 --poids plafond:8000 --nom pilote-essais-g04m`

À quoi ça sert : le train de F3 (`code-v3-graphe`) a 21 211 pas de réparation et 1 866 d'ordre ; au `g2m`, la forme de la réparation a
recouvert celle de l'ordre (0 / 15, rapport F3 §3.2). Ici le train est assemblé de deux dossiers — les familles autres que la réparation
depuis `--base` (les démonstrations F3), la réparation depuis `--essais` (les démonstrations du solveur bruité, `code_essais_demonstrations`),
avec le vocabulaire ÉTENDU de ce dernier (les ids F3 inchangés : `code_essais.vocabulaire_etendu`) — et, à chaque époque, l'ordre des pas est
tiré PAR FAMILLE (`ordre_par_famille`) :
- `aucun` : tous les pas, mélangés (ce que faisait `code_entrainer`) ;
- `plafond:N` : au plus N pas par famille, tirés sans remise à chaque époque (une grande famille change de pas d'une époque à l'autre, une
  petite est vue entière) ;
- `egal` : chaque famille fournit le même nombre de pas (le total divisé par le nombre de familles), avec remise pour les petites.
Aucune tâche n'est retirée : ce qui change est combien de fois chaque pas est vu.

Exemple : train = {paramètre 31 434, faute 30 149, réparation 24 000, remplacement 7 807, renommage 4 680, ordre 1 866, nom mort 929} ;
`plafond:8000` → une époque de 8 000 + 8 000 + 8 000 + 7 807 + 4 680 + 1 866 + 929 = 39 282 pas (au lieu de 100 865) ; l'ordre pèse 4,7 % au lieu
de 1,8 %.

Le modèle : `data/modeles/<nom>.pt` (le meilleur sur le dev), avec ses traits (ceux de `--essais` : `typee, graphe, erreurs, notes_pointables`)
et le dossier de ses démonstrations (`--essais`, dont le vocabulaire) ; le journal : `data/mesures/pilote.<nom>.entrainement.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import pickle
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from pilote.code_entrainer import MESURES, MODELES, assembler, charger, compacter, evaluer, evaluer_par_decision, traits_des

RACINE_POC = Path(__file__).resolve().parent.parent
BASE = RACINE_POC / "data" / "jeux" / "pilote" / "code-v3-graphe"
ESSAIS = RACINE_POC / "data" / "jeux" / "pilote" / "essais-v3"


def ordre_par_famille(familles: list[str], poids: str, rng: random.Random) -> list[int]:
    """L'ordre des pas d'une époque (des indices dans la liste des pas), selon `poids` (voir l'en-tête). Déterministe pour un `rng` donné.

    Exemple : familles = [a, a, a, a, b], `plafond:2` → 2 indices de a et le b, mélangés ; `egal` → 2 de a (5 // 2) et b, b (avec remise)."""
    par_famille: dict[str, list[int]] = {}
    for k, f in enumerate(familles):
        par_famille.setdefault(f, []).append(k)
    if poids == "aucun":
        ordre = list(range(len(familles)))
        rng.shuffle(ordre)
        return ordre
    if poids.startswith("plafond:"):
        n = int(poids.partition(":")[2])
        cibles = {f: min(n, len(ks)) for f, ks in par_famille.items()}
    elif poids == "egal":
        cible = len(familles) // max(1, len(par_famille))
        cibles = {f: cible for f in par_famille}
    else:
        raise ValueError(f"poids inconnu : {poids} (aucun, plafond:N, egal)")
    ordre: list[int] = []
    for f in sorted(par_famille):
        ks, cible = par_famille[f], cibles[f]
        if cible <= len(ks):
            ordre += rng.sample(ks, cible)
        else:
            ordre += [ks[rng.randrange(len(ks))] for _ in range(cible)]
    rng.shuffle(ordre)
    return ordre


def charger_les_deux(split: str, base: Path, essais: Path, ablations: frozenset = frozenset(), sans_essai_faux: bool = False) -> list[dict]:
    """Les pas d'un côté : toutes les familles sauf la réparation depuis `base`, la réparation depuis `essais` (s'il a ce côté).

    `sans_essai_faux` (correction (a) du rapport P5 §5) : les pas marqués `essai faux` par le solveur bruité (la descente vers un mauvais
    site, les écritures fausses) sortent de la perte — l'imitation ne voit plus « au premier essai, parfois une correction fausse » ; restent
    les pas d'après l'échec (`lancer_tests` rouge, relecture de l'erreur, `rembobiner`, second essai) et les pas justes."""
    pas = [p for p in charger(split, base, None, ablations) if p["famille"] != "réparation"]
    if (essais / f"{split}.pkl").exists():
        if sans_essai_faux:
            with open(essais / f"{split}.pkl", "rb") as f:
                bruts = pickle.load(f)
            pas += [compacter(p, ablations) for p in bruts if not p["exclu"] and p["lignes"] is not None and p["famille"] == "réparation"
                    and not p.get("essai faux")]
        else:
            pas += charger(split, essais, {"réparation"}, ablations)
    return pas


def main() -> None:
    from pilote.code_graphe import construire_graphe, roles_d_arete_du_vocabulaire
    from pilote.code_modele import parametres
    parser = argparse.ArgumentParser(description="l'imitation du pilote à graphe avec un poids par famille (P5)")
    parser.add_argument("--taille", default="g04m")
    parser.add_argument("--epoques", type=int, default=10)
    parser.add_argument("--lot", type=int, default=128)
    parser.add_argument("--taux", type=float, default=1e-3)
    parser.add_argument("--graine", type=int, default=0)
    parser.add_argument("--part-carte", type=float, default=0.3)
    parser.add_argument("--base", type=Path, default=BASE, help="les démonstrations des autres familles (F3)")
    parser.add_argument("--essais", type=Path, default=ESSAIS, help="les démonstrations de réparation à essais (P5), et le vocabulaire")
    parser.add_argument("--poids", default="plafond:8000", help="aucun | plafond:N | egal")
    parser.add_argument("--nom", default=None)
    parser.add_argument("--appareil", default=None)
    parser.add_argument("--tours", type=int, default=None)
    parser.add_argument("--par-decision", action="store_true")
    parser.add_argument("--sans-essai-faux", action="store_true", help="les pas de l'essai faux des démonstrations sortent de la perte (a)")
    arguments = parser.parse_args()
    random.seed(arguments.graine)
    np.random.seed(arguments.graine)
    torch.manual_seed(arguments.graine)
    appareil = torch.device(arguments.appareil or ("cuda" if torch.cuda.is_available() else "cpu"))
    if appareil.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(arguments.part_carte)
    debut = time.perf_counter()
    train = charger_les_deux("train", arguments.base, arguments.essais, sans_essai_faux=arguments.sans_essai_faux)
    dev = charger_les_deux("dev", arguments.base, arguments.essais, sans_essai_faux=arguments.sans_essai_faux)
    vocabulaire = json.loads((arguments.essais / "vocabulaire.json").read_text(encoding="utf-8"))
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.jetons import charger as charger_tok
    jetons = charger_tok(TOKENISEUR).get_vocab_size()
    roles = roles_d_arete_du_vocabulaire(vocabulaire["symboles"])
    reseau = construire_graphe(len(vocabulaire["symboles"]), jetons, roles, arguments.taille, arguments.tours)
    index = {vocabulaire["symboles"].index(r): k for k, r in enumerate(roles) if k}
    for pas_ in (*train, *dev):
        if pas_["aretes"] is not None and len(pas_["aretes"]):
            pas_["aretes"] = pas_["aretes"].copy()
            pas_["aretes"][:, 2] = np.vectorize(lambda r: index.get(int(r), 0))(pas_["aretes"][:, 2])
    reseau = reseau.to(appareil)
    nom = arguments.nom or f"pilote-essais-{arguments.taille}"
    familles = [p["famille"] for p in train]
    comptes = Counter(familles)
    rng = random.Random(arguments.graine)
    exemple = Counter(familles[k] for k in ordre_par_famille(familles, arguments.poids, random.Random(arguments.graine)))
    print(f"{len(train)} pas d'entraînement ({dict(comptes)}), {len(dev)} de dev ; par époque ({arguments.poids}) : {dict(exemple)} = "
          f"{sum(exemple.values())} ; {parametres(reseau):,} paramètres ; {time.perf_counter() - debut:.0f} s", flush=True)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=arguments.taux, weight_decay=0.01)
    pas_par_epoque = math.ceil(sum(exemple.values()) / arguments.lot)
    pas_total = arguments.epoques * pas_par_epoque
    echauffement = min(500, pas_total // 10)
    planif = torch.optim.lr_scheduler.LambdaLR(optimiseur, lambda s: min(1, (s + 1) / echauffement) * 0.5 * (1 + math.cos(math.pi * min(1, s / pas_total))))
    traits_du_modele = traits_des(arguments.essais)
    if "graphe" not in traits_du_modele:
        traits_du_modele.append("graphe")
    journal = {"taille": arguments.taille, "paramètres": parametres(reseau), "pas d'entraînement": len(train), "par famille": dict(comptes),
               "poids": arguments.poids, "par époque": dict(exemple), "pas de dev": len(dev), "base": str(arguments.base), "essais": str(arguments.essais),
               "graine": arguments.graine, "sans essai faux": arguments.sans_essai_faux, "époques": []}
    meilleur = -1.0
    for epoque in range(arguments.epoques):
        ordre = ordre_par_famille(familles, arguments.poids, rng)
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
        par_famille = {}
        for f in sorted(set(p["famille"] for p in dev)):
            m = evaluer(reseau, [p for p in dev if p["famille"] == f], appareil)
            par_famille[f] = m["actions justes %"]
        ligne = {"époque": epoque + 1, "perte": round(sum(pertes) / len(pertes), 5), "secondes": round(time.perf_counter() - t0),
                 **{f"dev {k}": v for k, v in mesure.items()}, "dev actions justes % par famille": par_famille}
        journal["époques"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if mesure["actions justes %"] > meilleur:
            meilleur = mesure["actions justes %"]
            MODELES.mkdir(parents=True, exist_ok=True)
            torch.save({"config": reseau.config, "état": reseau.state_dict(), "époque": epoque + 1, "taille": arguments.taille,
                        "démonstrations": str(arguments.essais), "traits": traits_du_modele}, MODELES / f"{nom}.pt")
    journal["secondes"] = round(time.perf_counter() - debut)
    journal["meilleur dev actions justes %"] = meilleur
    if arguments.par_decision:
        d = torch.load(MODELES / f"{nom}.pt", map_location=appareil, weights_only=False)
        reseau.load_state_dict(d["état"])
        journal["dev par décision (justes, total)"] = evaluer_par_decision(reseau, dev, appareil, vocabulaire)
        print(json.dumps(journal["dev par décision (justes, total)"], ensure_ascii=False)[:3000], flush=True)
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"pilote.{nom.removeprefix('pilote-')}.entrainement.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
