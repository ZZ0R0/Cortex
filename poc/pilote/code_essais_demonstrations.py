"""Les démonstrations de réparation à essais ratés (PLAN-INTELLIGENCE P5 ; `reflexion/solveur_bruite.py`, `pilote/code_essais.py`).

Lancement : `cd poc && ../poc/lancer.sh ../.venv/bin/python -m pilote.code_essais_demonstrations --processus 6 --splits train,dev
--part 0.5 --sortie data/jeux/pilote/essais-v3`

À quoi ça sert : rejouer les 2 042 tâches `réparation` du jeu v3 (train + dev) avec le solveur BRUITÉ — pour une part réglée des tâches
(`--part`, 0,5 par défaut : fixée par sha256 de l'id), un essai faux plausible d'abord (mauvais site ou mauvaise correction), le test rouge, la
relecture de l'erreur, `rembobiner`, puis l'essai juste — et lire chaque pas en état et en décisions du pilote avec l'état et le constructeur
de `code_essais` (le trait `notes_pointables` : la valeur notée est un candidat pointable, arête `même_valeur`). Le monde, l'index, les tâches
et le vocabulaire viennent de `code_demonstrations.preparer("v3", graphe=True, erreurs=True)` (le même gel `c62cd72`, les mêmes tâches
refaites, le vocabulaire F3 étendu en fin : `vocabulaire_etendu`) ; les autres familles ne sont pas rejouées (leurs démonstrations de
`code-v3-graphe` restent valables : mêmes ids de symboles).

Ce qui est compté (`resume.json`) : tâches, bruitées, à ≥ 2 essais (`essais_d_une_trajectoire`), pas, pas exclus et leurs raisons, longueur
des trajectoires par bruit, « fait par un essai faux » (la correction fausse passait les tests : la tâche est ÉCARTÉE des démonstrations, elle
apprendrait une mauvaise valeur), les écritures qui pointent une note (`notes pointées`), le coût.

La sortie : `<sortie>/{train,dev}.pkl` (le format de `code_demonstrations`, plus `essai` et `notes pointées` par pas), `vocabulaire.json` (le
vocabulaire étendu), `traits.json`, `resume.json`, `trajectoires.jsonl` (id, bruitée, essais, actions : de quoi relire un cas).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import pickle
import time
import zlib
from collections import Counter
from pathlib import Path

from pilote import code_demonstrations as CD
from pilote.code_essais import TRAITS, TRAITS_CORRIGES, EnregistreurEssais, vocabulaire_etendu

SORTIE = CD.DOSSIER.with_name("essais-v4")


def jouer(tache: dict) -> bytes:
    """Une tâche de réparation jouée par le solveur bruité dans le monde gelé, chaque pas lu par le pilote de `code_essais`."""
    from reflexion.environnement import Environnement
    from pilote.code_essais import solveur_bruite
    essais_d_une_trajectoire, solveur_reparation_bruite = solveur_bruite().essais_d_une_trajectoire, solveur_bruite().solveur_reparation_bruite
    E = CD._ETAT
    try:
        monde, tache, tests = CD.monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001 — la préparation : la tâche est écartée, comptée
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": [], "actions": [], "verdict": None, "bilan": None,
                                           "exception": f"préparation : {type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    rec = EnregistreurEssais(env, tache, E["vocabulaire"], E["jetons"], E.get("traits", TRAITS))
    erreur, bilan = None, None
    debut = time.perf_counter()
    try:
        bilan = solveur_reparation_bruite(rec, tache, part=E.get("part", 0.5), essais_faux_max=E.get("essais_faux", 1),
                                          noter_l_essai_faux=E.get("noter_l_essai_faux", False))
    except Exception as e:  # noqa: BLE001 — compté
        erreur = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        suivi = getattr(env, "_suivi_essais", None)
        suivi = None if suivi is None else {"essais ratés": len(suivi.rates), "faits écrits": suivi.ecrits, "faits refusés": suivi.non_ecrits}
        verdict = env.verdict
        texte_d_origine = CD.issue(env, tache).get("texte d'origine")
        env.fermer()
    actions = [a for a, _ in rec.actions]
    return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": rec.pas, "actions": rec.actions, "verdict": verdict,
                                       "exception": erreur, "bilan": bilan, "essais": essais_d_une_trajectoire(actions),
                                       "texte d'origine": texte_d_origine, "secondes": round(time.perf_counter() - debut, 2), "suivi": suivi}))


def main() -> None:
    parser = argparse.ArgumentParser(description="les démonstrations de réparation à essais ratés (P5)")
    parser.add_argument("--processus", type=int, default=6)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument("--splits", default="train,dev")
    parser.add_argument("--part", type=float, default=0.5, help="part des tâches jouées avec un essai faux d'abord")
    parser.add_argument("--essais-faux", type=int, default=1, help="essais faux avant le juste, sur une tâche bruitée")
    parser.add_argument("--noter-l-essai-faux", action="store_true", help="(a') l'essai faux note sa valeur (fausse) avant d'écrire")
    parser.add_argument("--garder-les-echecs", action="store_true", help="garder les tâches que le solveur rate (défaut : écartées, (a'))")
    parser.add_argument("--traits", default="corrigés", help="« corrigés » (TRAITS_CORRIGES : essais ratés en faits, leur masque, rendre sur vert) "
                        "ou « p5 » (TRAITS, les démonstrations essais-v3)")
    parser.add_argument("--base", type=Path, default=CD.DOSSIER.with_name("code-v3-graphe"), help="les démonstrations F3, dont le vocabulaire")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    splits = tuple(arguments.splits.split(","))
    taches = CD.preparer("v3", graphe=True, erreurs=True, splits=splits)
    taches = [t for t in taches if t["split"] in splits and t["famille"] == "réparation"]
    # le vocabulaire : celui des démonstrations F3 (`code-v3-graphe/vocabulaire.json`), étendu en fin — PAS celui que `preparer` recalcule :
    # `amorcer_graphe` a gagné six rôles d'arête le 2 novembre (`écrit`, `vu`, `même_nom`, F2 corrections), insérés dans l'ordre trié, qui
    # décaleraient les ids des symboles suivants (2 258 symboles au lieu de 2 252 à l'essai de fumée) et rendraient les pas F3 illisibles
    from pilote.code_etat import Vocabulaire
    CD._ETAT["vocabulaire"] = vocabulaire_etendu(Vocabulaire.lire(arguments.base / "vocabulaire.json"))
    traits = TRAITS_CORRIGES if arguments.traits == "corrigés" else TRAITS
    CD._ETAT.update(traits=traits, part=arguments.part, essais_faux=arguments.essais_faux, noter_l_essai_faux=arguments.noter_l_essai_faux)
    if arguments.limite:
        taches = taches[:: max(1, len(taches) // arguments.limite)][:arguments.limite]
    print(f"{len(taches)} tâches de réparation ; préparation {time.perf_counter() - debut:.0f} s ; {len(CD._ETAT['vocabulaire'].symboles)} symboles",
          flush=True)
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    CD._ETAT["vocabulaire"].ecrire(arguments.sortie / "vocabulaire.json")
    par_split = {s: [] for s in ("train", "dev", "test")}
    bilan, raisons, longueurs = Counter(), Counter(), {"bruitée": [], "non bruitée": []}
    pointees = Counter()
    exceptions, secondes = [], []
    with open(arguments.sortie / "trajectoires.jsonl", "w", encoding="utf-8") as traj, \
            multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
        for k, brut in enumerate(pool.imap(jouer, taches, chunksize=1)):
            t = pickle.loads(zlib.decompress(brut))
            bilan["tâches"] += 1
            b = t.get("bilan") or {}
            if t["exception"]:
                bilan["exceptions"] += 1
                exceptions.append((t["id"], t["exception"]))
            secondes.append(t.get("secondes", 0))
            traj.write(json.dumps({"id": t["id"], "split": t["split"], "bruitée": b.get("bruitée"), "essais": t.get("essais"), "verdict": t["verdict"],
                                   "fini": b.get("fini"), "sites": b.get("essais"), "texte d'origine": t.get("texte d'origine"),
                                   "actions": [a for a, _ in t["actions"]], "secondes": t.get("secondes")}, ensure_ascii=False) + "\n")
            if b.get("fini") == "fait par un essai faux" or (t["verdict"] == "fait" and t.get("texte d'origine") is False):
                bilan["écartées : fait par un essai faux"] += 1          # la correction fausse passait les tests : pas apprenable
                continue
            if t["verdict"] != "fait":
                bilan["échecs du solveur"] += 1
                if not arguments.garder_les_echecs:          # (a') : ils montrent « test rouge après une note → rendre échec »
                    bilan["écartées : échec du solveur"] += 1
                    continue
            bilan["bruitées"] += bool(b.get("bruitée"))
            bilan["à ≥ 2 essais"] += (t.get("essais") or 0) >= 2
            longueurs["bruitée" if b.get("bruitée") else "non bruitée"].append(len(t["actions"]))
            for cle, x in (t.get("suivi") or {}).items():
                bilan[f"suivi : {cle}"] += x
            for p in t["pas"]:
                bilan["pas"] += 1
                bilan["pas de l'essai faux (hors de la perte avec --sans-essai-faux)"] += bool(p.get("essai faux"))
                if p["exclu"]:
                    bilan["pas exclus"] += 1
                    raisons[p["exclu"][:90]] += 1
                for _, symboles in p.get("notes pointées") or []:
                    bilan["décisions valeur d'une écriture"] += 1
                    if symboles:
                        bilan["dont la cible est une note ou une locale"] += 1
                        for s in symboles:
                            pointees[s] += 1
                par_split[t["split"]].append(p)
            if (k + 1) % 50 == 0:
                print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s · {dict(bilan)}", flush=True)
    for split, pas in par_split.items():
        if pas:
            with open(arguments.sortie / f"{split}.pkl", "wb") as f:
                pickle.dump(pas, f, protocol=pickle.HIGHEST_PROTOCOL)
    (arguments.sortie / "traits.json").write_text(json.dumps(sorted(traits)), encoding="utf-8")
    mediane = lambda v: sorted(v)[len(v) // 2] if v else None  # noqa: E731
    resume = {"tâches": len(taches), "traits": sorted(traits), "part bruitée demandée": arguments.part, "essais faux": arguments.essais_faux,
              "bilan": dict(bilan), "pas par côté": {s: len(p) for s, p in par_split.items()},
              "longueur médiane (actions)": {k: mediane(v) for k, v in longueurs.items()},
              "exclus, raisons": dict(raisons.most_common(40)), "notes pointées par symbole": dict(pointees.most_common()),
              "exceptions (20 premières)": exceptions[:20], "secondes par tâche (médiane)": mediane(secondes),
              "symboles": len(CD._ETAT["vocabulaire"].symboles), "secondes": round(time.perf_counter() - debut)}
    (arguments.sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main()
