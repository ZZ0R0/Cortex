#!/usr/bin/env python3
"""Commande unique — construit le graphe de notions de bout en bout.

    ./lancer.py

Enchaîne les étapes 3.0 à 3.2 de SPEC-POC.md avec les réglages retenus :
téléchargement et export du corpus, comptage des nœuds, comptage des arêtes,
agrégation, calcul des poids, écriture du graphe sous ses deux formes.

Reprend là où elle s'est arrêtée : un corpus déjà exporté n'est pas re-téléchargé.
"""

from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from cortex import corpus, edges, graph, nodes, parallele, tokenize
from cortex.tokenize import Reglages

RACINE = Path(__file__).parent
DONNEES = RACINE / "data"

# Réglages retenus. Chacun renvoie à la section de SPEC-POC.md qui l'a tranché.
SOURCE = "wikipedia"      # 3.0.1  Wikipédia pour régler, FineWeb-Edu ensuite
SEUIL = 100               # 3.1.2  point ouvert n°2 — la courbe est affichée
FENETRE = 5               # 3.2.2  étroite : de quoi une notion est faite
COMPTE_MIN = 20           # 3.2.3  seuil de comptage — voir la note ci-dessous
LIENS = 100               # 3.2.3  liens gardés par notion
ALPHA = 0.75              # 3.2.4  lissage du PMI (Levy & Goldberg 2015)
MESURE = "lmi"            # 3.2.4  distinctif *et* bien attesté
PROCESSUS = 16            # 6.2    point optimal mesuré


def horodate(debut: float) -> str:
    d = time.time() - debut
    return f"{int(d // 60):d} min {int(d % 60):02d} s" if d >= 60 else f"{d:.1f} s"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", default=SOURCE, choices=list(corpus.SOURCES))
    p.add_argument("--limite", type=int, default=None,
                   help="n'utiliser que les N premiers documents (essai)")
    p.add_argument("--seuil", type=int, default=SEUIL)
    p.add_argument("--fenetre", type=int, default=FENETRE)
    p.add_argument("--compte-min", type=int, default=COMPTE_MIN,
                   help="comptage minimal d'une paire ; monter le réduit "
                        "la mémoire du calcul des poids")
    p.add_argument("--processus", type=int, default=PROCESSUS)
    p.add_argument("--garder-travail", action="store_true",
                   help="ne pas effacer les fichiers temporaires (~160 Go)")
    args = p.parse_args()

    reglages_n = Reglages()
    reglages_a = edges.ReglagesAretes(
        fenetre=args.fenetre, compte_min=args.compte_min,
        liens_par_notion=LIENS, alpha=ALPHA, mesure=MESURE,
    )
    suffixe = f"-{args.limite}" if args.limite else ""
    corpus_texte = DONNEES / "corpus" / f"{args.source}{suffixe}.txt"
    nom = f"{args.source}{suffixe}_s{args.seuil}_{reglages_a.nom()}"
    sortie = DONNEES / "graph" / nom
    travail = DONNEES / "travail" / nom

    depart = time.time()
    print(f"\n╭─ {nom}")
    print(f"│  {corpus.SOURCES[args.source]['description']}")
    print(f"╰─ {args.processus} processus · seuil {args.seuil} · "
          f"fenêtre {args.fenetre} · mesure {MESURE}\n")

    # --- 3.0 : le corpus -------------------------------------------------
    print("[3.0] Corpus")
    if corpus_texte.exists():
        print(f"      déjà exporté · {corpus_texte.stat().st_size / 1e9:.1f} Go "
              f"· rien à retélécharger")
    else:
        t = time.time()
        n = parallele.exporter(
            args.source, corpus_texte, args.limite, args.processus)
        print(f"      {n:,} documents · "
              f"{corpus_texte.stat().st_size / 1e9:.1f} Go · {horodate(t)}")

    # --- 3.1 : les nœuds -------------------------------------------------
    print("\n[3.1] Nœuds — comptage des formes")
    t = time.time()
    freqs, majuscules, total = parallele.compter_formes(
        corpus_texte, None, False, reglages_n, args.processus)
    print(f"      {total:,} mots · {len(freqs):,} formes distinctes · {horodate(t)}")

    table = tokenize.construire_lemmatiseur(freqs, majuscules)
    fusions = sum(1 for a, b in table.items() if a != b)
    print(f"      lemmatisation : {fusions:,} formes regroupées "
          f"({fusions / max(len(freqs), 1):.0%})")

    print("\n      Effet du seuil de fréquence — point ouvert n°2 :")
    print(f"      {'seuil':>8} {'notions':>14} {'part du corpus':>16}")
    for ligne in nodes.courbe_de_seuil(freqs, [10, 20, 50, 100, 200, 500, 1000, 5000]):
        marque = "  <-- retenu" if ligne["seuil"] == args.seuil else ""
        print(f"      {ligne['seuil']:>8} {ligne['notions']:>14,} "
              f"{ligne['part_du_corpus']:>15.2%}{marque}")

    vocab = nodes.construire_vocabulaire(freqs, total, args.seuil, reglages_n, table)
    print(f"\n      {len(vocab):,} notions retenues")

    # --- 3.2 : les arêtes ------------------------------------------------
    print(f"\n[3.2] Arêtes — comptage des paires")
    t = time.time()
    total_paires = parallele.compter_paires(
        corpus_texte, None, False, vocab, reglages_a, travail, args.processus)
    print(f"      {total_paires:,} paires · {horodate(t)}")

    t = time.time()
    agregats = parallele.agreger(travail, reglages_a, args.processus)
    distinctes = sum(int(c.size) for c, _ in agregats)
    print(f"      {distinctes:,} paires distinctes retenues · {horodate(t)}")

    print("\n      Calcul des poids et élagage")
    t = time.time()
    debuts, cibles, poids = edges.calculer_pmi(agregats, vocab, reglages_a)
    del agregats
    print(f"      {horodate(t)}")

    # --- écriture --------------------------------------------------------
    print("\n[écriture]")
    g = graph.construire(vocab, debuts, cibles, poids)
    g.ecrire(sortie)
    rapport = edges.ecrire_rapport(
        sortie / "rapport.json", vocab, reglages_a, debuts, total_paires)
    g.exporter_texte(sortie / "graphe.txt", notions=200_000)

    if not args.garder_travail:
        taille = sum(f.stat().st_size for f in travail.rglob("*.bin"))
        shutil.rmtree(travail, ignore_errors=True)
        print(f"      {taille / 1e9:.0f} Go de fichiers temporaires effacés")

    # --- bilan -----------------------------------------------------------
    print(f"\n╭─ terminé en {horodate(depart)}")
    print(f"│  {rapport['notions_avec_liens']:,} notions reliées "
          f"/ {rapport['notions']:,} · degré moyen {rapport['degre_moyen']:.1f}")
    print(f"│  graphe lisible : {sortie / 'graphe.txt'}")
    print(f"╰─ graphe compact : {sortie / 'graphe.npz'}\n")

    print("Coup d'œil :\n")
    for mot in ("water", "music", "war", "science", "city", "ocean", "brain"):
        liens = g.lire(mot, limite=8)
        if liens:
            print(f"  {mot:<10} " + "  ".join(c for c, _ in liens))


if __name__ == "__main__":
    main()
