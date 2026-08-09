#!/usr/bin/env python3
"""Construit le graphe typé depuis le corpus analysé.

    ./construire_typé.py

Deux passes sur les parts produites par `ingerer.py` : une pour le vocabulaire,
une pour les triplets. Aucune ré-analyse — c'est tout l'intérêt du corpus
analysé, et c'est ce qui rend le recalibrage praticable.
"""

from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from cortex import analyse, comptage, parallele

RACINE = Path(__file__).parent
DONNEES = RACINE / "data"


def horodate(debut: float) -> str:
    d = time.time() - debut
    if d >= 3600:
        return f"{int(d // 3600)} h {int((d % 3600) // 60):02d} min"
    return f"{int(d // 60)} min {int(d % 60):02d} s" if d >= 60 else f"{d:.1f} s"


def documents(parts: list[Path]):
    for part in parts:
        yield from analyse.lire_analyse(part)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--analyse", default=str(DONNEES / "analyse" / "wikipedia"))
    p.add_argument("--seuil-notion", type=int, default=100)
    p.add_argument("--seuil-groupe", type=int, default=200)
    p.add_argument("--compte-min", type=int, default=20)
    args = p.parse_args()

    dossier = Path(args.analyse)
    parts = parallele.parts_analysees(dossier)
    if not parts:
        raise SystemExit(f"aucune part analysée dans {dossier}")

    reglages = comptage.Reglages3(
        seuil_notion=args.seuil_notion, seuil_groupe=args.seuil_groupe,
        compte_min=args.compte_min,
    )
    sortie = DONNEES / "graph" / f"typé_{reglages.nom()}"
    travail = DONNEES / "travail" / "typé"
    shutil.rmtree(travail, ignore_errors=True)

    depart = time.time()
    print(f"\n╭─ Graphe typé — {reglages.nom()}")
    print(f"╰─ {len(parts)} parts analysées\n")

    print("[1] Notions et groupes candidats")
    t = time.time()
    simples, composes, total = comptage.compter_notions(documents(parts))
    print(f"    {total:,} notions · {len(simples):,} formes distinctes")
    print(f"    {len(composes):,} groupes candidats · {horodate(t)}")

    for nom, compteur, seuil in (("notions", simples, args.seuil_notion),
                                 ("groupes", composes, args.seuil_groupe)):
        courbe = sorted(compteur.values(), reverse=True)
        for s in (50, 100, 200, 500, 1000):
            n = sum(1 for v in courbe if v >= s)
            marque = "  <--" if s == seuil else ""
            print(f"      {nom:<8} seuil {s:>5} : {n:>10,}{marque}")

    vocab = comptage.construire_vocabulaire(simples, composes, total, reglages)
    print(f"\n    {len(vocab):,} notions retenues")

    print("\n[2] Triplets")
    t = time.time()
    roles = comptage.Roles()
    tranches = comptage.compter_triplets(documents(parts), vocab, roles, travail)
    print(f"    {tranches.total:,} triplets · {len(roles)} rôles · {horodate(t)}")

    t = time.time()
    agregats = list(comptage.agreger([travail], reglages))
    distincts = sum(int(c.size) for c, _ in agregats)
    print(f"    {distincts:,} triplets distincts retenus · {horodate(t)}")

    print("\n[3] Poids et élagage")
    t = time.time()
    debuts, cibles, roles_a, poids = comptage.calculer_poids(agregats, vocab, reglages)
    del agregats
    print(f"    {horodate(t)}")

    print("\n[écriture]")
    rapport = comptage.ecrire(sortie, vocab, roles, reglages,
                              debuts, cibles, roles_a, poids)
    shutil.rmtree(travail, ignore_errors=True)

    print(f"\n╭─ terminé en {horodate(depart)}")
    print(f"│  {rapport['notions_reliees']:,} notions reliées / {rapport['notions']:,}")
    print(f"│  {rapport['liens']:,} liens · {rapport['roles']} rôles "
          f"· degré moyen {rapport['degre_moyen']:.1f}")
    print(f"╰─ {sortie}\n")

    print("Rôles trouvés :", " ".join(roles.noms[:30]), "\n")
    with open(sortie / "graphe.txt", encoding="utf-8") as f:
        for ligne in [next(f, "") for _ in range(40)]:
            print("  " + ligne.rstrip())


if __name__ == "__main__":
    main()
