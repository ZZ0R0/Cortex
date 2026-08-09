#!/usr/bin/env python3
"""Construit un graphe de notions — étapes 3.1 et 3.2 de SPEC-POC.md.

    ./construire.py simple --limite 20000
    ./construire.py wikipedia --seuil 100 --fenetre 5
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from cortex import corpus, edges, graph, nodes, parallele, tokenize
from cortex.tokenize import Reglages

RACINE = Path(__file__).parent
DONNEES = RACINE / "data"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",
                   help="nom de source connue (%s) ou chemin d'un corpus exporté"
                        % ", ".join(corpus.SOURCES))
    p.add_argument("--limite", type=int, default=None,
                   help="nombre de documents (défaut : tout le corpus)")
    p.add_argument("--seuil", type=int, default=20,
                   help="fréquence minimale d'une notion (point ouvert n°2)")
    p.add_argument("--fenetre", type=int, default=5,
                   help="portée du comptage en mots (point ouvert n°4)")
    p.add_argument("--compte-min", type=int, default=5,
                   help="comptage minimal d'une paire (point ouvert n°6)")
    p.add_argument("--alpha", type=float, default=0.75,
                   help="lissage du PMI, 1 = formule brute (point ouvert n°6)")
    p.add_argument("--mesure", choices=["ppmi", "lmi"], default="lmi",
                   help="ppmi = distinctif · lmi = distinctif et bien attesté")
    p.add_argument("--liens", type=int, default=100,
                   help="liens gardés par notion (point ouvert n°5)")
    p.add_argument("--sans-lemme", action="store_true",
                   help="désactive la lemmatisation (point ouvert n°3)")
    p.add_argument("--flux", action="store_true",
                   help="ne pas mettre le corpus en cache sur le disque")
    p.add_argument("--processus", type=int, default=None,
                   help="nombre de cœurs (défaut : tous sauf deux)")
    args = p.parse_args()

    reglages_n = Reglages(lemmatiser=not args.sans_lemme)
    reglages_a = edges.ReglagesAretes(
        fenetre=args.fenetre,
        compte_min=args.compte_min,
        liens_par_notion=args.liens,
        alpha=args.alpha,
        mesure=args.mesure,
    )
    etiquette = Path(args.source).stem if args.source not in corpus.SOURCES else args.source
    nom = f"{etiquette}_s{args.seuil}_{reglages_n.nom()}_{reglages_a.nom()}"
    sortie = DONNEES / "graph" / nom
    travail = DONNEES / "travail" / nom

    coeurs = parallele.coeurs_disponibles(args.processus, args.limite)
    print(f"\n=== {nom} ===")
    if args.source in corpus.SOURCES:
        print(f"    {corpus.SOURCES[args.source]['description']}")
    else:
        taille = Path(args.source).stat().st_size / 1e9
        print(f"    corpus exporté · {taille:.1f} Go")
    print(f"    {coeurs} processus\n")

    # --- Étape 3.1 : les nœuds -------------------------------------------
    print("[3.1] Comptage des formes")
    debut = time.time()
    freqs, majuscules, total = parallele.compter_formes(
        args.source, args.limite, args.flux, reglages_n, coeurs)
    print(f"      {total:,} occurrences · {len(freqs):,} formes distinctes "
          f"· {time.time() - debut:.0f}s")

    if args.sans_lemme:
        table = {}
    else:
        table = tokenize.construire_lemmatiseur(freqs, majuscules)
        fusions = sum(1 for a, b in table.items() if a != b)
        print(f"      Lemmatisation : {fusions:,} formes ramenées à une autre "
              f"({fusions / max(len(freqs), 1):.1%})")

    print("\n      Effet du seuil de fréquence :")
    print(f"      {'seuil':>8} {'notions':>12} {'part du corpus':>16}")
    for ligne in nodes.courbe_de_seuil(freqs, [5, 10, 20, 50, 100, 500, 1000]):
        marque = "  <--" if ligne["seuil"] == args.seuil else ""
        print(f"      {ligne['seuil']:>8} {ligne['notions']:>12,} "
              f"{ligne['part_du_corpus']:>15.2%}{marque}")

    vocab = nodes.construire_vocabulaire(freqs, total, args.seuil, reglages_n, table)
    print(f"\n      Vocabulaire retenu : {len(vocab):,} notions")

    # --- Étape 3.2 : les arêtes ------------------------------------------
    print(f"\n[3.2] Comptage des paires (fenêtre {args.fenetre})")
    debut = time.time()
    total_paires = parallele.compter_paires(
        args.source, args.limite, args.flux, vocab, reglages_a, travail, coeurs)

    print(f"      {total_paires:,} paires observées "
          f"· {time.time() - debut:.0f}s")

    print("      Agrégation et calcul du PMI")
    debut = time.time()
    agregats = parallele.agreger(travail, reglages_a, coeurs)
    debuts, cibles, poids = edges.calculer_pmi(agregats, vocab, reglages_a)
    print(f"      {time.time() - debut:.0f}s")

    g = graph.construire(vocab, debuts, cibles, poids)
    g.ecrire(sortie)
    rapport = edges.ecrire_rapport(
        sortie / "rapport.json", vocab, reglages_a, debuts, total_paires
    )
    g.exporter_texte(sortie / "graphe.txt", notions=5000)

    print(f"\n[bilan] notions avec liens : {rapport['notions_avec_liens']:,} "
          f"/ {rapport['notions']:,}")
    print(f"        degré moyen        : {rapport['degre_moyen']:.1f}")
    print(f"        écrit dans         : {sortie}")

    # --- Coup d'œil ------------------------------------------------------
    print("\n[coup d'œil] les liens de quelques notions courantes\n")
    for mot in ("water", "music", "war", "science", "city"):
        liens = g.lire(mot, limite=8)
        if liens:
            rendu = "  ".join(f"{c} {p:.2f}" for c, p in liens)
            print(f"  {mot:<10} {rendu}")


if __name__ == "__main__":
    main()
