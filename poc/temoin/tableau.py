"""Le tableau des chiffres du témoin (rapport §1), lu dans `data/mesures/temoin.resultats.json`.

Exemple : `cd poc && ../.venv/bin/python -m temoin.tableau` → un tableau Markdown par jeu, une ligne par système.
"""

from __future__ import annotations

import json

from temoin.mesurer import CHEMIN_RESULTATS

ORDRE = ["rien", "voisin", "temoin-04m", "temoin-2m", "temoin-33m", "plafond-forme", "plafond"]


def tableau(resultats: dict, jeu: str) -> str:
    cortex = jeu.startswith("cortex-")
    tetes = ["système", "paramètres"]
    if cortex:
        tetes += ["pytest vert", "commit arbre identique"]
    tetes += ["fichier arbre identique", "texte identique", "faible", "compile", "bon fichier (changé)", "bonne fonction",
              "unités justes / touchées", "jetons écrits (méd., total)", "deux passes"]
    lignes = ["| " + " | ".join(tetes) + " |", "|" + "---|" * len(tetes)]
    for systeme in [s for s in ORDRE if s in resultats] + sorted(s for s in resultats if s.startswith("temoin-") and s not in ORDRE):
        r = resultats[systeme].get(jeu)
        if not r:
            continue
        n = r["fichiers"]
        p = resultats[systeme].get("paramètres")
        cellules = [systeme, f"{p / 1e6:.2f} M" if p else "—"]
        if cortex:
            pv = r.get("pytest vert")
            cellules += [f"{pv[0]} / {pv[1]}" if pv else "—", f"{r['commit à arbre identique']} / {r['commits']}"]
        u = r["unités touchées justes / touchées"]
        j = r["jetons écrits (médiane, total)"]
        dp = r.get("deux passes identiques")
        cellules += [f"{r['fichier à arbre identique']} / {n}", str(r["texte identique"]), str(r["faible (changé et compile)"]),
                     str(r["compile"]), str(r["changé (bon fichier)"]), str(r["bonne fonction"]), f"{u[0]} / {u[1]}",
                     f"{j[0]:g}, {j[1]}", f"{dp[0]} / {dp[1]}" if dp else "—"]
        lignes.append("| " + " | ".join(cellules) + " |")
    return "\n".join(lignes)


def main() -> None:
    resultats = json.loads(CHEMIN_RESULTATS.read_text())
    for jeu in ("cortex-dev", "cortex-test", "commitpackft-test"):
        print(f"\n**{jeu}**\n")
        print(tableau(resultats, jeu))


if __name__ == "__main__":
    main()
