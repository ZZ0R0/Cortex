"""Le renforcement du pilote sur le code (PLAN-REFLEXION §7 point 5, §15) : le pilote joue seul, en tirant ses choix, dans l'environnement
gelé ; le juge (contrôle, compilation, pytest à la racine, et ce que la tâche de recherche devait faire au code) donne la récompense.

À quoi ça sert : l'imitation (et l'imitation corrective, `code_correcteur.py`) apprend au pilote à refaire ce que le solveur fait dans les
états que le solveur — ou le correcteur — visite. Le renforcement juge ce que le PILOTE fait de bout en bout : une suite de choix qui finit
sur une tâche réussie est rendue plus probable, une suite qui finit sur un échec moins, sans qu'il faille écrire la correction.

**La récompense d'un épisode** : 1 si le juge déclare la tâche réussie (`code_boucle.critere` compris), 0 sinon ; moins `PENALITE` par
pas (0,001 : une tâche réussie en 100 pas vaut 0,9, ratée en 10 pas −0,01 — réussir prime toujours, à réussite égale le plus court gagne).

**L'avantage** (« leave-one-out », RLOO) : chaque tâche est jouée K fois, chaque épisode avec sa graine (sha256 de « tâche:itération:k »
— rejouable) ; l'avantage d'un épisode est sa récompense moins la moyenne des K − 1 autres. Une tâche dont les K épisodes ont la même
récompense n'apprend rien (avantage nul) ; ses pas ne sont pas gardés.

**La mise à jour** : pour chaque pas gardé, la perte est −avantage × Σ log π(choix) sur ses décisions (le choix tiré, pas celui du
solveur), plus la perte d'imitation sur des lots des démonstrations (`--poids-imitation`) : l'ancre qui tient la non-régression. Sur le
processeur, un nombre de fils fixé : la mise à jour est rejouable (sur la carte, `index_add` n'est pas déterministe).

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_renforcer --modele data/modeles/pilote-code-v2-05m.pt --jeu v2
--bilans data/mesures/pilote.code-v2-05m.boucle.train.trajectoires.pkl --nom pilote-code-v2-05m-renforce --iterations 3 --k 6`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pickle
import random
import time
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from pilote import code_gel

RACINE_POC = code_gel.RACINE_POC
MODELES = RACINE_POC / "data" / "modeles"
MESURES = RACINE_POC / "data" / "mesures"
PENALITE = 0.001
_ETAT: dict = {}
# avec le correctif « precedent » : pour chaque appel de `choisir` (la sorte, puis chaque décision à plusieurs candidats), les indices
# des candidats de la clé tirée — la cible du pas à l'imitation, comme pour une démonstration (`code_entrainer.assembler`)
_CIBLES_TIREES: list[list[int]] = []


def graine(*morceaux) -> int:
    return int(hashlib.sha256(":".join(map(str, morceaux)).encode("utf-8")).hexdigest()[:8], 16)


def tireur(g: int, temperature: float = 1.0):
    """Le choix tiré d'une décision : un indice selon softmax(scores / température), par un générateur à graine (rejouable)."""
    import torch
    gen = torch.Generator().manual_seed(g)

    def choisir(scores) -> int:
        from pilote.code_correcteur import memes_cles
        p = torch.softmax(torch.as_tensor(np.asarray(scores, dtype=np.float32)) / temperature, -1)
        # avec le correctif « precedent » (`code_correcteur.appliquer_correctifs`) : le premier candidat de même clé — la même action,
        # et la trace garde le candidat dont le vecteur entre dans la décision suivante, comme à l'imitation ; les autres candidats de
        # la clé sont gardés à part (`_CIBLES_TIREES`) : la perte compte la probabilité de la clé, pas celle d'un seul de ses candidats
        cibles = memes_cles(int(torch.multinomial(p, 1, generator=gen)))
        _CIBLES_TIREES.append(cibles)
        return cibles[0]
    return choisir


def cibles_des_pas(pas: list, tirees: list[list[int]]) -> list | None:
    """Les cibles de chaque décision de chaque pas tiré : celles de `_CIBLES_TIREES` dans l'ordre des appels de `choisir` (la sorte, puis
    chaque décision à plusieurs candidats ; une décision forcée n'appelle pas `choisir` : sa cible est son seul candidat). Rien si les
    comptes ne s'accordent pas (alors la cible est le choix seul)."""
    sortie, k = [], 0
    for lignes, choix, hors in pas:
        cibles = []
        for j, (_, _, cands, i) in enumerate(choix):
            if j > 0 and len(cands) == 1:
                cibles.append([0])
                continue
            if k >= len(tirees) or tirees[k][0] != i:
                return None
            cibles.append(tirees[k])
            k += 1
        sortie.append(cibles)
    return sortie if k == len(tirees) else None


def jouer_tire(travail: dict) -> bytes:
    """Un épisode tiré dans un ouvrier : la tâche, le pilote (réseau sur le processeur, un fil), les choix tirés par la graine du
    travail ; rend (pickle compressé) la récompense, la réussite, le nombre de pas, et chaque pas du pilote en tableaux (lignes, nœuds
    hors de l'état, décisions : sorte, contexte, candidats, choix)."""
    import torch
    from reflexion.environnement import Environnement
    from pilote.code_boucle import critere, episode
    from pilote.code_demonstrations import issue, monde_de_la_tache
    torch.set_num_threads(1)
    tache = _ETAT["taches"][travail["tâche"]]
    sortie = {"travail": travail, "récompense": 0.0, "réussie": False, "pas": [], "nombre de pas": 0, "exception": None}
    try:
        monde, tache, tests = monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001 — compté
        sortie["exception"] = f"préparation : {type(e).__name__}"
        return zlib.compress(pickle.dumps(sortie))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    try:
        _CIBLES_TIREES.clear()
        b = episode(env, _ETAT["pilote"], choisir=tireur(travail["graine"], _ETAT.get("température", 1.0)), mesurer_jetons=False,
                    pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", 600.0))
        reussie = b["réussie"] and critere(tache["famille"], issue(env, tache))
        sortie.update({"réussie": reussie, "nombre de pas": b["pas"], "exception": b["exception"],
                       "récompense": float(reussie) - PENALITE * b["pas"],
                       "pas": [p["choix"] for p in b["trajectoire"] if p.get("choix") and p["choix"][1]],
                       "actions": [p["action"] for p in b["trajectoire"]]})
        tous = [p["choix"] for p in b["trajectoire"] if p.get("choix") and p["choix"][1]]
        cibles = cibles_des_pas(tous, _CIBLES_TIREES)
        sortie["cibles accordées"] = cibles is not None
        if cibles is not None:
            sortie["pas"] = [(*x, c) for x, c in zip(tous, cibles)]
    except Exception as e:  # noqa: BLE001 — compté
        sortie["exception"] = f"{type(e).__name__}: {str(e)[:150]}"
    finally:
        env.fermer()
    return zlib.compress(pickle.dumps(sortie))


def en_exemple(pas, avantage: float) -> dict:
    """Un pas tiré en exemple au format de `code_entrainer.assembler` : chaque décision avec ses candidats et, pour cible, le choix tiré ;
    plus le poids (l'avantage de l'épisode)."""
    lignes, choix, hors, *cibles = pas
    cibles = cibles[0] if cibles else [[i] for *_, i in choix]
    decisions = [(sorte, contexte, cands, c) for (sorte, contexte, cands, _), c in zip(choix, cibles)]
    h = np.concatenate(hors) if hors else np.zeros((0, lignes.shape[1]), dtype=np.int32)
    return {"lignes": lignes, "hors": h, "decisions": decisions, "poids": avantage}


def perte_ponderee(reseau, lot: dict, poids):
    """−Σ poids × log π(cible) sur les décisions du lot, divisée par le nombre de pas (`PiloteCode.scores_du_lot`)."""
    import torch
    scores, H = reseau.scores_du_lot(lot)
    g = lot["groupe"]
    B, D = lot["sortes"].shape
    G = B * D
    haut = torch.full((G,), -1e9, dtype=scores.dtype).scatter_reduce(0, g, scores, "amax")
    e = torch.exp(scores - haut[g])
    tous = torch.zeros(G, dtype=scores.dtype).index_add(0, g, e)
    bons = torch.zeros(G, dtype=scores.dtype).index_add(0, g, e * lot["cible"])
    actives = lot["masque_d"].reshape(-1)
    # une décision de remplissage (au-delà de la dernière d'un pas) n'a aucun candidat : tous = 0, log = −∞ ; écartée par `where`
    logp = torch.where(actives, torch.log(bons.clamp(min=1e-30)) - torch.log(tous.clamp(min=1e-30)), torch.zeros_like(tous))
    par_pas = logp.reshape(B, D).sum(1)
    return -(poids * par_pas).sum() / B


def main() -> None:
    import torch
    parser = argparse.ArgumentParser(description="le renforcement du pilote sur le code")
    parser.add_argument("--modele", type=Path, required=True)
    parser.add_argument("--jeu", choices=("v1", "v2"), default="v2")
    parser.add_argument("--bilans", type=Path, nargs="*", default=[],
                        help="une boucle fermée gloutonne du modèle sur le train : seules ses tâches ratées ou à erreur (hors faute) sont jouées, plus "
                             "`--reussies` tâches réussies tirées")
    parser.add_argument("--reussies", type=int, default=100)
    parser.add_argument("--familles", default="paramètre,renommage,remplacement,faute,nom_mort,ordre")
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--k", type=int, default=6, help="épisodes tirés par tâche")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--processus", type=int, default=24)
    parser.add_argument("--delai", type=float, default=600.0)
    parser.add_argument("--pas-max", type=int, default=400, help="pas au plus par épisode tiré (une errance est un échec)")
    parser.add_argument("--temps-max", type=float, default=300.0)
    parser.add_argument("--taux", type=float, default=1e-4)
    parser.add_argument("--epoques", type=int, default=2, help="passes sur les pas gardés d'une itération")
    parser.add_argument("--lot", type=int, default=64)
    parser.add_argument("--poids-imitation", type=float, default=1.0)
    parser.add_argument("--demonstrations", type=Path, default=None, help="les démonstrations de l'ancre (celles du modèle par défaut)")
    parser.add_argument("--corrections", type=Path, nargs="*", default=[])
    parser.add_argument("--fils", type=int, default=8)
    parser.add_argument("--graine", type=int, default=0)
    parser.add_argument("--nom", required=True)
    parser.add_argument("--limite", type=int, default=None, help="au plus N tâches jouées (essai)")
    parser.add_argument("--seulement-positifs", action="store_true",
                        help="ne garder que les épisodes d'avantage positif (s'imiter là où un tirage a fait mieux que les autres)")
    parser.add_argument("--correctifs", default="", help="les trous de l'inférence bouchés (precedent,masque ; `code_correcteur`)")
    arguments = parser.parse_args()
    from pilote.code_correcteur import appliquer_correctifs
    correctifs = sorted(appliquer_correctifs(arguments.correctifs))
    debut = time.perf_counter()
    random.seed(arguments.graine)
    torch.manual_seed(arguments.graine)
    torch.set_num_threads(arguments.fils)
    from pilote import code_demonstrations
    from pilote.code_boucle import Pilote, charger_reseau, dossier_du_vocabulaire, executer_avec_delai
    from pilote.code_demonstrations import preparer
    from pilote.code_entrainer import assembler, charger
    from pilote.code_etat import Vocabulaire
    taches = preparer(arguments.jeu)
    if arguments.jeu == "v1":
        print(code_gel.isoler_pytest(), flush=True)
    _ETAT.update(code_demonstrations._ETAT)
    _ETAT["taches"] = {t["id"]: t for t in taches}
    _ETAT["température"] = arguments.temperature
    _ETAT["pas_max"], _ETAT["temps_max"] = arguments.pas_max, arguments.temps_max
    familles = set(arguments.familles.split(","))
    reseau = charger_reseau(arguments.modele)
    d = torch.load(arguments.modele, map_location="cpu", weights_only=False)
    vocabulaire = Vocabulaire.lire(dossier_du_vocabulaire(reseau, arguments.jeu) / "vocabulaire.json")
    # les tâches jouées : celles du train ratées ou à erreur par la boucle gloutonne, et des réussies tirées (graine fixée)
    candidates = sorted(t["id"] for t in taches if t["split"] == "train" and t["famille"] in familles and t.get("erreur") is None)
    if arguments.bilans:
        bilans = {b["id"]: b for chemin in arguments.bilans for b in pickle.load(open(chemin, "rb"))}
        # « dures » : ratées par le glouton, ou à erreur hors de la faute (dans la faute, un test en échec est le chemin normal)
        dures = [i for i in candidates if i in bilans and (not bilans[i]["réussie"] or (bilans[i]["lancer_tests en échec"] > 0
                                                                                        and bilans[i]["famille"] != "faute"))]
        faciles = [i for i in candidates if i in bilans and i not in set(dures)]
        random.Random(arguments.graine).shuffle(faciles)
        jouees = sorted(dures + faciles[:arguments.reussies])
    else:
        dures, jouees = [], candidates
    if arguments.limite:
        jouees = jouees[:arguments.limite]
    ancre_dossier = arguments.demonstrations or (RACINE_POC / d["démonstrations"])
    ancre = charger("train", ancre_dossier, familles)
    dev = charger("dev", ancre_dossier, familles)
    from pilote.code_entrainer import evaluer
    for c in arguments.corrections:
        ancre += charger("train", c, None)
    print(f"{len(jouees)} tâches jouées ({len(dures)} ratées ou à erreur) × {arguments.k} ; ancre {len(ancre)} pas ; "
          f"{time.perf_counter() - debut:.0f} s", flush=True)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=arguments.taux, weight_decay=0.0)
    journal = {"modèle de départ": str(arguments.modele), "tâches jouées": len(jouees), "ratées ou à erreur": len(dures), "k": arguments.k,
               "température": arguments.temperature, "taux": arguments.taux, "poids imitation": arguments.poids_imitation,
               "pénalité par pas": PENALITE, "seulement positifs": arguments.seulement_positifs, "correctifs": correctifs,
               "graine": arguments.graine, "itérations": []}
    gen = random.Random(arguments.graine)
    for it in range(arguments.iterations):
        t0 = time.perf_counter()
        reseau.eval()
        _ETAT["pilote"] = Pilote(reseau, vocabulaire, _ETAT["jetons"])
        liste = [{"tâche": i, "k": k, "graine": graine(i, it, k, arguments.graine)} for i in jouees for k in range(arguments.k)]
        exemples, bilan = [], Counter()
        exceptions, recompense_totale = 0, 0.0
        en_cours: list = []

        def clore(rs: list) -> None:
            """Les K épisodes d'une tâche sont là : leurs avantages (RLOO) ; seuls les pas des épisodes d'avantage non nul sont gardés
            (une tâche traitée dès qu'elle est complète : la mémoire ne garde pas les pas de toutes les tâches)."""
            nonlocal recompense_totale
            recompenses = [r["récompense"] for r in rs]
            recompense_totale += sum(recompenses)
            bilan["épisodes"] += len(rs)
            bilan["réussis"] += sum(r["réussie"] for r in rs)
            bilan["tâches avec au moins un réussi"] += any(r["réussie"] for r in rs)
            bilan["tâches toutes réussies"] += all(r["réussie"] for r in rs)
            if len(set(round(x, 9) for x in recompenses)) <= 1:
                return
            bilan["tâches qui apprennent"] += 1
            somme = sum(recompenses)
            for r in rs:
                avantage = r["récompense"] - (somme - r["récompense"]) / max(1, len(rs) - 1)
                if avantage >= 1e-9 or (avantage <= -1e-9 and not arguments.seulement_positifs):
                    exemples.extend(en_exemple(p, avantage) for p in r["pas"])
        for travail, brut in executer_avec_delai(liste, arguments.processus, arguments.delai, fonction=jouer_tire):
            r = pickle.loads(zlib.decompress(brut)) if brut is not None else {"travail": travail, "récompense": 0.0, "réussie": False,
                                                                                "pas": [], "nombre de pas": 0, "exception": "délai"}
            exceptions += bool(r["exception"])
            bilan["pas aux cibles non accordées"] += 0 if r.get("cibles accordées", True) else len(r["pas"])
            if en_cours and en_cours[0]["travail"]["tâche"] != travail["tâche"]:
                clore(en_cours)
                en_cours = []
            en_cours.append(r)
        if en_cours:
            clore(en_cours)
        bilan["pas gardés"] = len(exemples)
        # la mise à jour : lots des pas tirés (pondérés) + lots de l'ancre (imitation)
        reseau.train()
        pertes_r, pertes_i = [], []
        for _ in range(arguments.epoques if exemples else 0):
            gen.shuffle(exemples)
            for k in range(0, len(exemples), arguments.lot):
                morceau = exemples[k:k + arguments.lot]
                lot = assembler(morceau, "cpu")
                poids = torch.tensor([e["poids"] for e in morceau], dtype=torch.float32)
                perte = perte_ponderee(reseau, lot, poids)
                pertes_r.append(float(perte.detach()))
                if arguments.poids_imitation > 0:
                    pi, _ = reseau.perte(assembler([ancre[gen.randrange(len(ancre))] for _ in range(arguments.lot)], "cpu"))
                    pertes_i.append(float(pi.detach()))
                    perte = perte + arguments.poids_imitation * pi
                optimiseur.zero_grad(set_to_none=True)
                perte.backward()
                torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
                optimiseur.step()
        ligne = {"itération": it + 1, **dict(bilan), "exceptions": exceptions,
                 "récompense moyenne": round(recompense_totale / max(1, bilan["épisodes"]), 4),
                 "perte renforcement": round(sum(pertes_r) / max(1, len(pertes_r)), 5),
                 "perte imitation": round(sum(pertes_i) / max(1, len(pertes_i)), 5), "secondes": round(time.perf_counter() - t0)}
        journal["itérations"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        reseau.eval()
        mesure = evaluer(reseau, dev, "cpu")             # la non-régression de l'imitation : le dev forcé des démonstrations
        ligne["dev forcé actions justes %"] = mesure["actions justes %"]
        print(json.dumps({"itération": it + 1, "dev forcé actions justes %": mesure["actions justes %"]}, ensure_ascii=False), flush=True)
        torch.save({**{k: v for k, v in d.items() if k != "état"}, "état": reseau.state_dict(), "renforcement": journal},
                   MODELES / f"{arguments.nom}.pt")
    journal["secondes"] = round(time.perf_counter() - debut)
    (MESURES / f"pilote.{arguments.nom.removeprefix('pilote-')}.renforcement.json").write_text(
        json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
