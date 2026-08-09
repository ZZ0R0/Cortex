#!/usr/bin/env python3
"""Étape 3.3 — mesurer le graphe. C'est le point de décision du POC.

    ./mesurer.py data/graph/wikipedia_s100_f5_c20_k100_a0.75_lmi

Applique les quatre critères de 5.6.6 de SPEC-ARCHITECTURE.md. Trois se
calculent ; le quatrième — « un lien fort est-il un vrai lien » — demande une
lecture humaine, et l'échantillon est écrit dans un fichier à relire.

Si le graphe échoue, les étapes 3.4 à 3.7 ne servent à rien : il faut passer aux
sources C ou D de 5.6.3 avant d'aller plus loin.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np

from cortex.graph import Graphe
from cortex.tokenize import MOTS_DE_LIAISON

GRAINE = 20260719          # figée : deux mesures doivent être comparables


def critere_couverture(g: Graphe) -> dict:
    """1 — les notions cherchées existent-elles dans le graphe ?

    Deux chiffres, qui ne disent pas la même chose :

    - **par occurrence** : sur 100 mots d'un texte courant, combien tombent sur
      un nœud. C'est ce que le système rencontrera vraiment.
    - **par forme distincte** : quelle part du vocabulaire du corpus survit au
      seuil de fréquence. Toujours bien plus bas — la longue traîne est énorme
      et ne pèse presque rien en occurrences.
    """
    retenues = int(g.vocab.frequences.sum())
    return {
        "notions": len(g.vocab),
        "occurrences_couvertes": retenues,
        "part_occurrences": retenues / g.vocab.total_occurrences,
        "seuil": 0.90,
        "verdict": retenues / g.vocab.total_occurrences >= 0.90,
    }


def critere_liens_reels(g: Graphe, n: int, chemin: Path) -> dict:
    """2 — un lien fort désigne-t-il une vraie relation ?

    Non calculable : il faut lire. On écrit un échantillon de liens tirés parmi
    les plus forts, à relire un par un. Le tirage est pondéré par la fréquence
    de la notion source, pour que l'échantillon ressemble à ce que le système
    rencontre et non à la longue traîne.
    """
    alea = random.Random(GRAINE)
    poids = g.vocab.frequences.astype(np.float64)
    poids /= poids.sum()
    sources = alea.choices(range(len(g.vocab)), weights=poids, k=n * 3)

    lignes, vus = [], set()
    for source in sources:
        if source in vus or g.degre(source) == 0:
            continue
        vus.add(source)
        cibles, valeurs = g.liens(source)
        meilleur = int(np.argmax(valeurs))
        lignes.append((g.vocab.forme(source), g.vocab.forme(int(cibles[meilleur]))))
        if len(lignes) >= n:
            break

    with open(chemin, "w", encoding="utf-8") as f:
        f.write("# Critère 2 — un lien fort est-il un vrai lien ?\n")
        f.write("# Écris o ou n dans la marge, puis compte les o.\n")
        f.write(f"# Seuil de réussite : {int(0.80 * len(lignes))} sur {len(lignes)}.\n\n")
        for i, (a, b) in enumerate(lignes, 1):
            f.write(f"[ ]  {i:>3}.  {a:<22} -> {b}\n")

    return {"echantillon": len(lignes), "fichier": str(chemin),
            "seuil": 0.80, "verdict": None}


def critere_discrimination(g: Graphe, n: int, k: int) -> dict:
    """3 — les liens d'une notion la distinguent-ils des autres ?

    On compare les k liens les plus forts de deux notions tirées au hasard. Deux
    notions sans rapport ne doivent presque rien partager. Si elles partagent
    beaucoup, le graphe a convergé vers un fond commun et ne distingue plus rien.
    """
    alea = random.Random(GRAINE)
    relies = [i for i in range(len(g.vocab)) if g.degre(i) >= k]
    if len(relies) < 2:
        return {"verdict": False, "raison": "trop peu de notions reliées"}

    def sommet(i: int) -> set[int]:
        cibles, valeurs = g.liens(i)
        return {int(cibles[j]) for j in np.argsort(-valeurs)[:k]}

    partages = []
    for _ in range(n):
        a, b = alea.sample(relies, 2)
        partages.append(len(sommet(a) & sommet(b)))

    moyenne = float(np.mean(partages))
    return {
        "paires_comparees": n,
        "liens_compares": k,
        "communs_moyen": moyenne,
        "communs_max": int(max(partages)),
        "seuil": 5.0,
        "verdict": moyenne <= 5.0,
    }


def critere_dechet(g: Graphe, n: int) -> dict:
    """4 — les notions qui pèsent le plus sont-elles de vrais mots ?

    **Par fréquence, pas par degré.** Première version : « les 1 000 nœuds les
    plus liés ». Elle ne mesurait rien — chaque notion est plafonnée à
    `liens_par_notion`, donc le degré sature et le classement rend un tirage
    arbitraire parmi des milliers d'ex æquo. Vérifié en vrai : elle sortait
    `waylon waffle bistro brachiopod`, des mots rares.

    Les notions fréquentes sont celles qui pèsent : elles apparaissent dans le
    voisinage de tout le monde. Une seule notion corrompue en tête pollue le
    graphe entier — c'est exactement ce qui s'était produit avec `unit`,
    `includ` et `releas` (6.3 de SPEC-POC.md).

    Deux contrôles automatiques, plus la liste à lire :

    - **fuite du filtre** : un mot de liaison ne doit jamais arriver jusqu'ici ;
    - **notion orpheline** : une notion fréquente sans aucun lien signale un
      problème de comptage.
    """
    tete = list(range(min(n, len(g.vocab))))          # déjà triées par fréquence
    formes = [g.vocab.forme(i) for i in tete]
    fuites = [f for f in formes if f in MOTS_DE_LIAISON]
    orphelines = [g.vocab.forme(i) for i in tete if g.degre(i) == 0]
    return {
        "notions_examinees": len(tete),
        "mots_de_liaison_trouves": len(fuites),
        "exemples_de_fuite": fuites[:10],
        "orphelines": len(orphelines),
        "exemples_orphelines": orphelines[:10],
        "cinquante_plus_frequentes": formes[:50],
        "seuil": 0,
        "verdict": not fuites and not orphelines,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("graphe")
    p.add_argument("--echantillon", type=int, default=100)
    args = p.parse_args()

    dossier = Path(args.graphe)
    g = Graphe.lire_dossier(dossier)
    print(f"\n╭─ Mesure — {dossier.name}")
    print(f"╰─ {len(g.vocab):,} notions · {g.vocab.total_occurrences:,} occurrences\n")

    c1 = critere_couverture(g)
    print("[1] Les notions cherchées existent")
    print(f"    {c1['part_occurrences']:.2%} des occurrences du corpus tombent sur un nœud")
    print(f"    seuil {c1['seuil']:.0%} — {'REUSSI' if c1['verdict'] else 'ECHEC'}\n")

    c3 = critere_discrimination(g, n=200, k=20)
    print("[3] Les liens distinguent")
    print(f"    deux notions au hasard partagent {c3['communs_moyen']:.2f} "
          f"de leurs {c3['liens_compares']} liens les plus forts "
          f"(max observé : {c3['communs_max']})")
    print(f"    seuil {c3['seuil']:.0f} — {'REUSSI' if c3['verdict'] else 'ECHEC'}\n")

    c4 = critere_dechet(g, n=1000)
    print("[4] Pas de déchet parmi les notions qui pèsent")
    print(f"    {c4['mots_de_liaison_trouves']} mot(s) de liaison et "
          f"{c4['orphelines']} orpheline(s) parmi les {c4['notions_examinees']:,} "
          f"notions les plus fréquentes")
    print("    les 50 plus fréquentes, à lire :")
    mots = c4["cinquante_plus_frequentes"]
    for i in range(0, 50, 10):
        print("      " + "  ".join(f"{w:<13}" for w in mots[i:i + 10]).rstrip())
    print(f"    seuil {c4['seuil']} — {'REUSSI' if c4['verdict'] else 'ECHEC'}\n")

    c2 = critere_liens_reels(g, args.echantillon, dossier / "mesure-liens.txt")
    print("[2] Un lien fort est un vrai lien — demande une lecture humaine")
    print(f"    {c2['echantillon']} liens écrits dans {c2['fichier']}")
    print(f"    à relire un par un ; seuil {c2['seuil']:.0%}\n")

    rapport = {"couverture": c1, "liens_reels": c2,
               "discrimination": c3, "dechet": c4}
    (dossier / "mesure.json").write_text(
        json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")

    calcules = [c1["verdict"], c3["verdict"], c4["verdict"]]
    print(f"╭─ 3 critères calculés : {sum(calcules)}/3 réussis")
    print(f"╰─ le 4ᵉ est entre tes mains — {c2['fichier']}\n")


if __name__ == "__main__":
    main()
