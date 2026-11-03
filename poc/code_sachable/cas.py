"""C4 : les cas concrets du rapport — une tâche résolue pas à pas (liste offerte, choix du réseau, rang du tuteur, rang du réseau) et une
tâche ratée (le premier pas où le réseau, guidé sur la référence, ne met pas l'option de la référence en tête).

Commande : `python -m code_sachable.cas --nom marcheur-code-3m --resolue mbpp/… --ratee mbpp/…` (résultats de `entrainer boucle`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

import torch  # noqa: E402

from code_sachable.entrainer import DEMOS, FICHIER_MBPP, MESURES, appareil, charger  # noqa: E402
from code_sachable.marcheur import Politique, Specification  # noqa: E402


def _rangs(pol, env, spec, e):
    lp = pol.log_probs(env, spec, [e])[0]
    ordre = sorted(range(len(lp)), key=lambda i: -lp[i])
    return lp, {i: r + 1 for r, i in enumerate(ordre)}, ordre


def resolue(env, pol, tache: dict, choix: list) -> list[str]:
    spec = Specification(tache)
    e = env.commencer(tache)
    lignes = []
    for c in choix:
        i = c[2] - 1
        lp, rang_reseau, ordre = _rangs(pol, env, spec, e)
        tete = ", ".join(f"`{e.options[j][0]}`" for j in ordre[:3])
        lignes.append(f"| {c[0]} | {len(e.options)} | {tete} | `{e.options[i][0]}` | {i + 1} | {rang_reseau[i]} | "
                      f"{torch.tensor(lp[i]).exp():.2f} |")
        e = env.suivant(e, i)
    return lignes


def _ligne_du_trou(texte: str) -> str:
    return next((l.strip() for l in texte.splitlines() if "⟨?⟩" in l), "")[:70]


def ratee(env, pol, tache: dict, demo: dict, maximum: int = 6) -> list[str]:
    """Les pas guidés de la référence où le réseau ne met pas l'option de la référence en tête."""
    spec = Specification(tache)
    e = env.commencer(tache)
    lignes = []
    for p in demo["pas"]:
        i = p["cible"]
        lp, rang_reseau, ordre = _rangs(pol, env, spec, e)
        if ordre[0] != i and len(lignes) < maximum:
            lignes.append(f"| {p['sorte']} | `{_ligne_du_trou(env.rendre_partiel(e, marques=True))}` | "
                          f"`{e.options[i][0]}` (tuteur {i + 1}, réseau {rang_reseau[i]}) | `{e.options[ordre[0]][0]}` |")
        e = env.suivant(e, i)
    return lignes


def main() -> None:
    from code_sachable.demonstrations import Environnement, tuteurs_principaux
    from code_sachable.taches import lire
    p = argparse.ArgumentParser()
    p.add_argument("--nom", default="marcheur-code-3m")
    p.add_argument("--resultats", default=None)
    p.add_argument("--resolue", required=True)
    p.add_argument("--ratee", required=True)
    p.add_argument("--largeur", type=int, default=32)
    a = p.parse_args()
    dev = appareil()
    pol = Politique(charger(a.nom, dev), dev)
    env = Environnement(tuteurs_principaux())
    taches = {t["id"]: t for t in lire("mbpp-full")}
    chemin = MESURES / "marcheur-code" / (a.resultats or f"{a.nom}.boucle-test.jsonl")
    res = {(r["id"], r["largeur"]): r for r in map(json.loads, chemin.open(encoding="utf-8"))}
    r = res[(a.resolue, a.largeur)]
    print(f"## {a.resolue} : {taches[a.resolue]['enonce']}\n\nprogramme : `{r['programme'].strip()}` (verdict {r.get('verdict')}, "
          f"rang du vert {r.get('rang_du_vert')})\n")
    print("| trou | taille | 3 premières du réseau | choix | rang tuteur | rang réseau | p réseau |\n|---|---|---|---|---|---|---|")
    print("\n".join(resolue(env, pol, taches[a.resolue], r["choix"])))
    demo = next(d for d in map(json.loads, (DEMOS / FICHIER_MBPP).open(encoding="utf-8")) if d["id"] == a.ratee)
    r2 = res.get((a.ratee, a.largeur), {})
    print(f"\n## {a.ratee} : {taches[a.ratee]['enonce']}\n\nréférence :\n```\n{taches[a.ratee]['code'].strip()}\n```\npremier programme du "
          f"faisceau :\n```\n{(r2.get('premier') or r2.get('programme') or '').strip()}\n```\n")
    if demo.get("ok"):
        print("| trou | ligne du partiel | option de la référence | tête du réseau |\n|---|---|---|---|")
        print("\n".join(ratee(env, pol, taches[a.ratee], demo)))
    else:
        print(f"(référence non décomposable : {demo['raison']})")


if __name__ == "__main__":
    main()
