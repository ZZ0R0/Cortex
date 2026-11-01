"""P3 de PLAN-INTELLIGENCE, pas 2 : la borne de la génération typée sur le jeu de trous.

À quoi ça sert : un trou est **reconstructible sans lettre libre** quand chacune de ses feuilles de texte a une origine (a)–(e) — portée,
import, copie, littéral égal ou édité, nom nouveau (définitions : `generer.py`). La part de ces trous est le plafond de ce qu'une génération
typée (créer des nœuds, remplir par pointage, copie, édition, nom nouveau) peut réussir sur ce jeu ; on la compare aux 80,4 % de M1 (part
des VALEURS neuves des commits de CommitPackFT dev couvertes par les mêmes voies).

Exemple de lecture : « appel, taille 4 : 92,3 % » veut dire que sur les trous dont le sous-arbre retiré est un appel de 4 nœuds
(`io.UnsupportedOperation("fileno")`), 92,3 % ont toutes leurs feuilles en (a)–(e).

Sorties : `data/jeux/trous/borne.json` (tableaux, et 10 exemples de chaque sorte de verdict). Lancement : `cd poc && ../.venv/bin/python -m
trous.borne`.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from trous.generer import GRAINE, PROSE, SORTIE, h64  # noqa: E402
from trous.jeu import JeuDeTrous  # noqa: E402


def pourcent(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def tableau_de_l_index(x: np.ndarray, sortes: list[str]) -> dict:
    """Les parts de trous reconstructibles (toutes feuilles en a–e), en copie ancrée, et hors prose : en tout, par sorte, par taille."""
    def ligne(m):
        n = int(m.sum())
        avec = m & (x["feuilles"] > 0)
        return {"trous": n, "reconstructibles": pourcent(int(x["reconstructible"][m].sum()), n),
                "copie ancrée": pourcent(int(x["ancree"][m].sum()), n), "hors prose": pourcent(int(x["hors_prose"][m].sum()), n),
                "trous avec au moins une feuille": int(avec.sum()),
                "reconstructibles parmi eux": pourcent(int(x["reconstructible"][avec].sum()), int(avec.sum()))}
    tout = np.ones(len(x), bool)
    return {"tout": ligne(tout),
            "par sorte": {s: ligne(x["sorte"] == k) for k, s in enumerate(sortes)},
            "par taille": {int(t): ligne(x["taille"] == t) for t in sorted(set(x["taille"].tolist()))},
            "par sorte et taille": {s: {int(t): pourcent(int(x["reconstructible"][(x["sorte"] == k) & (x["taille"] == t)].sum()),
                                                        int(((x["sorte"] == k) & (x["taille"] == t)).sum()))
                                        for t in sorted(set(x["taille"][x["sorte"] == k].tolist()))}
                                    for k, s in enumerate(sortes)}}


def resumer_feuilles(jeu: JeuDeTrous, numeros: np.ndarray, exemples: int = 10) -> dict:
    """Les feuilles des trous lus : par origine et sous-origine, par sorte de feuille ; et des exemples réels de trous reconstructibles et
    non reconstructibles, tirés par hachage (graine 20261101), un par fichier."""
    origines, sous, par_sorte, irreductibles = Counter(), Counter(), defaultdict(Counter), Counter()
    feuilles, hors_prose, hors_prose_couvertes = 0, 0, 0
    candidats_ex = {True: [], False: []}
    variantes = Counter()            # trous reconstructibles sous d'autres hypothèses sur la copie
    par_sorte_var = defaultdict(Counter)
    trous = 0
    for debut in range(0, len(numeros), 4096):
        for t in jeu.lire(numeros[debut:debut + 4096]):
            for n in t["cible"]:
                for fe in n["feuilles"]:
                    feuilles += 1
                    origines[fe["origine"]] += 1
                    sous[f"{fe['origine']} / {fe['sous']}"] += 1
                    par_sorte[fe["sorte"]][fe["origine"]] += 1
                    if fe["origine"] == "irréductible":
                        irreductibles[fe["sous"]] += 1
                    if fe["sorte"] not in PROSE:
                        hors_prose += 1
                        hors_prose_couvertes += fe["origine"] != "irréductible"
            candidats_ex[t["reconstructible"]].append((h64(f"{GRAINE}:exemple:{t['id']}"), t))
            trous += 1
            fs = [fe for n in t["cible"] for fe in n["feuilles"]]
            for nom, permis in (("sans copie", ()), ("copie depuis le fichier seul", ("fichier",)),
                                ("copie depuis le fichier et le projet", ("fichier", "projet")),
                                ("copie partout (le chiffre principal)", ("fichier", "projet", "corpus"))):
                ok = all(fe["origine"] != "irréductible" and (fe["origine"] != "copie" or fe["sous"] in permis) for fe in fs)
                variantes[nom] += ok
                par_sorte_var[t["trou"]["sorte"]][nom] += ok
                par_sorte_var[t["trou"]["sorte"]]["trous"] += 1 if nom == "sans copie" else 0
            for k in (True, False):
                if len(candidats_ex[k]) > 4000:
                    candidats_ex[k] = sorted(candidats_ex[k], key=lambda p: p[0])[:200]
    ex = {}
    for k in (True, False):
        vus, liste = set(), []
        for _, t in sorted(candidats_ex[k], key=lambda p: p[0]):
            if (t["base"], t["fichier"]) in vus:
                continue
            vus.add((t["base"], t["fichier"]))
            liste.append({"id": t["id"], "base": t["base"], "chemin": t["chemin"], "fonction": t["fonction"]["nom"],
                          "ligne": t["trou"]["ligne"], "sorte": t["trou"]["sorte"], "taille": t["trou"]["taille"],
                          "texte_supprimé": t["texte_supprimé"],
                          "feuilles": [(fe["valeur"], fe["origine"], fe["sous"]) for n in t["cible"] for fe in n["feuilles"]]})
            if len(liste) >= exemples:
                break
        ex["reconstructibles" if k else "non reconstructibles"] = liste
    return {"trous": trous, "variantes de la copie": {k: pourcent(v, trous) for k, v in variantes.items()},
            "variantes par sorte": {s: {k: pourcent(v, c["trous"]) for k, v in c.items() if k != "trous"} for s, c in par_sorte_var.items()},
            "feuilles": feuilles, "par origine": {o: [c, pourcent(c, feuilles)] for o, c in origines.most_common()},
            "feuilles en (a)–(e)": pourcent(feuilles - origines["irréductible"], feuilles),
            "feuilles hors prose en (a)–(e)": pourcent(hors_prose_couvertes, hors_prose),
            "par sous-origine": dict(sous.most_common()), "irréductibles par sous-libellé": dict(irreductibles.most_common()),
            "par sorte de feuille": {s: dict(c.most_common()) for s, c in sorted(par_sorte.items(), key=lambda p: -sum(p[1].values()))},
            "exemples": ex}


def main() -> None:
    jeu = JeuDeTrous(SORTIE)
    x = jeu.index
    principal = x["rang"] <= 3
    sortie = {"jeu principal (rang ≤ 3)": tableau_de_l_index(x[principal], jeu.sortes),
              "jeu entier (rang ≤ 7)": tableau_de_l_index(x, jeu.sortes),
              "jeu principal, par côté": {c: tableau_de_l_index(x[principal & (x["cote"] == k)], jeu.sortes)["tout"]
                                          for k, c in enumerate(("train", "dev", "test"))},
              "jeu principal, par base": {b: tableau_de_l_index(x[principal & (x["base"] == k)], jeu.sortes)["tout"]
                                          for k, b in enumerate(jeu.bases)}}
    sortie["feuilles du jeu principal"] = resumer_feuilles(jeu, np.flatnonzero(principal))
    (SORTIE / "borne.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in sortie.items() if k != "feuilles du jeu principal"}, ensure_ascii=False, indent=1)[:6000])
    f = sortie["feuilles du jeu principal"]
    print(json.dumps({k: v for k, v in f.items() if k != "exemples"}, ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
