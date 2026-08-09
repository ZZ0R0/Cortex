#!/usr/bin/env python3
"""Le modèle d'ingestion — JALON-EXTRACTEUR.md.

    ./ingerer.py

Analyse grammaticalement tout le corpus et écrit le résultat par parts. C'est
l'étape longue et la seule qu'on ne veut jamais refaire : tout ce qui suit —
notions, groupes, triplets, poids — se recalcule depuis ces parts en quelques
minutes.

**Reprise.** Une part déjà écrite n'est pas ré-analysée. Une interruption, un
redémarrage ou un plantage ne coûtent que la part en cours.

**Mémoire.** Le nombre de processus est calculé depuis la mémoire réellement
disponible, pas depuis le nombre de cœurs. Un processus d'analyse charge le
modèle grammatical et alloue en plus par document ; seize d'entre eux ont déjà
fait redémarrer cette machine.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from cortex import corpus, parallele

RACINE = Path(__file__).parent
DONNEES = RACINE / "data"


def horodate(debut: float) -> str:
    d = time.time() - debut
    if d >= 3600:
        return f"{int(d // 3600)} h {int((d % 3600) // 60):02d} min"
    if d >= 60:
        return f"{int(d // 60)} min {int(d % 60):02d} s"
    return f"{d:.1f} s"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus", default=str(DONNEES / "corpus" / "wikipedia.txt"))
    p.add_argument("--sortie", default=str(DONNEES / "analyse" / "wikipedia"))
    p.add_argument("--processus", type=int, default=None,
                   help="défaut : calculé depuis la mémoire disponible")
    args = p.parse_args()

    corpus_texte = Path(args.corpus)
    dossier = Path(args.sortie)
    if not corpus_texte.exists():
        raise SystemExit(f"corpus absent : {corpus_texte}\n"
                         f"lancer d'abord ./lancer.py pour l'exporter")

    processus = parallele.processus_pour_analyse(args.processus)
    libre = parallele.memoire_libre_go()
    deja = len(parallele.parts_analysees(dossier))

    print(f"\n╭─ Ingestion — analyse grammaticale")
    print(f"│  corpus     {corpus_texte.stat().st_size / 1e9:.1f} Go")
    print(f"│  mémoire    {libre:.0f} Go disponibles")
    print(f"│  processus  {processus}")
    if deja:
        print(f"╰─ reprise    {deja} parts déjà analysées, elles seront sautées\n")
    else:
        print(f"╰─ sortie     {dossier}\n")

    debut = time.time()
    n = parallele.analyser_corpus(corpus_texte, dossier, processus)
    duree = time.time() - debut

    parts = parallele.parts_analysees(dossier)
    taille = sum(f.stat().st_size for f in parts)
    print(f"\n╭─ terminé en {horodate(debut)}")
    print(f"│  {n:,} documents analysés cette fois")
    print(f"│  {len(parts)} parts · {taille / 1e9:.1f} Go")
    print(f"╰─ {dossier}\n")


if __name__ == "__main__":
    main()
