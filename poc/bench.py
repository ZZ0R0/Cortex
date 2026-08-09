#!/usr/bin/env python3
"""Mesure la vitesse de la chaîne de construction sur un corpus exporté.

Ne dépend ni de `datasets` ni de `pyarrow` : tourne donc sous n'importe quel
interpréteur capable de faire tourner numpy.

    ./bench.py data/corpus/simple-100k.txt --processus 1
    ./bench.py data/corpus/simple-100k.txt --processus 16
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from cortex import edges, nodes, parallele, tokenize
from cortex.tokenize import Reglages


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus")
    p.add_argument("--processus", type=int, default=1)
    p.add_argument("--seuil", type=int, default=20)
    p.add_argument("--fenetre", type=int, default=5)
    args = p.parse_args()

    travail = Path("data/travail/bench")
    shutil.rmtree(travail, ignore_errors=True)

    reglages_n = Reglages()
    reglages_a = edges.ReglagesAretes(fenetre=args.fenetre)
    impl = getattr(sys, "implementation", None)
    nom_impl = impl.name if impl else "?"
    print(f"\ninterpréteur : {nom_impl} {sys.version.split()[0]} "
          f"· {args.processus} processus")

    t = time.time()
    freqs, majuscules, total = parallele.compter_formes(
        args.corpus, None, False, reglages_n, args.processus, barre=False)
    t1 = time.time() - t

    t = time.time()
    table = tokenize.construire_lemmatiseur(freqs, majuscules)
    vocab = nodes.construire_vocabulaire(freqs, total, args.seuil, reglages_n, table)
    t_lem = time.time() - t

    t = time.time()
    total_paires = parallele.compter_paires(
        args.corpus, None, False, vocab, reglages_a, travail, args.processus,
        barre=False)
    t2 = time.time() - t

    t = time.time()
    agregats = parallele.agreger(travail, reglages_a, args.processus, barre=False)
    debuts, _, _ = edges.calculer_pmi(agregats, vocab, reglages_a)
    t3 = time.time() - t

    somme = t1 + t_lem + t2 + t3
    print(f"  passe 1 (formes)   {t1:7.1f}s   {total / t1 / 1e6:5.2f} M mots/s")
    print(f"  lemmatisation      {t_lem:7.1f}s")
    print(f"  passe 2 (paires)   {t2:7.1f}s   {total / t2 / 1e6:5.2f} M mots/s")
    print(f"  PMI + élagage      {t3:7.1f}s")
    print(f"  TOTAL              {somme:7.1f}s   {total / somme / 1e6:5.2f} M mots/s")
    print(f"  {total:,} mots · {len(vocab):,} notions · {total_paires:,} paires")

    debit = total / somme
    for nom, mots_corpus in (("Wikipédia anglais", 4.5e9),
                             ("FineWeb-Edu 10 G tokens", 7.5e9)):
        print(f"  → {nom:<26} {mots_corpus / debit / 3600:6.2f} h")


if __name__ == "__main__":
    main()
