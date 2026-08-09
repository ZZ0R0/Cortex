#!/usr/bin/env python3
"""Exporte une source en corpus texte local — étape 3.0 de SPEC-POC.md.

Le pipeline fait deux passes sur le corpus. Passer par un fichier texte local
évite de retraverser la couche HuggingFace à chaque passe, et rend les mesures
de vitesse reproductibles d'une exécution à l'autre.

    ./exporter.py wikipedia data/corpus/enwiki.txt
    ./exporter.py simple    data/corpus/simple.txt --limite 100000
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from cortex import corpus


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", choices=list(corpus.SOURCES))
    p.add_argument("destination")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args()

    chemin = Path(args.destination)
    chemin.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n{corpus.SOURCES[args.source]['description']}")
    print(f"→ {chemin}\n")
    print("Le téléchargement et la mise en cache sont faits par HuggingFace ;")
    print("la barre ci-dessous n'apparaît qu'ensuite, à l'écriture.\n")

    debut = time.time()
    n = corpus.exporter(args.source, chemin, args.limite)
    duree = time.time() - debut
    taille = chemin.stat().st_size

    print(f"\n{n:,} documents · {taille / 1e9:.1f} Go · {duree / 60:.1f} min")


if __name__ == "__main__":
    main()
