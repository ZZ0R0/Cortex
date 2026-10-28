#!/usr/bin/env python3
"""Les plongements de notions, calculés depuis takalaya (PLAN-INTELLECT §2.4, pièce 1).

    .venv/bin/python poc/intellect/plongements.py --base poc/data/takalaya/simple.rkyv --dimension 128
    .venv/bin/python poc/intellect/plongements.py --base … --voisins water

À quoi ça sert : donner à la politique (pièce 3) un vecteur par notion, sans rien apprendre sur du texte. Un plongement est un vecteur de
nombres tel que deux notions au profil proche (les mêmes voisins, les mêmes rôles) aient des vecteurs proches. Il est **une fonction de
la base** : on change un fait, on recalcule, le vecteur suit — rien n'est figé dans des poids.

Ce qu'il fait : construit la matrice creuse, symétrique, des log(1 + LMI) (`links_lmi` : compte × PMI, la mesure du POC), en ne
gardant que les notions de la langue des textes qui ont au moins 3 liens (pas les composés, pas les titres de documents) ; en
calcule une décomposition en valeurs singulières tronquée (`torch.svd_lowrank`, sur la carte si elle est là) ; le plongement d'une
notion est `U · sqrt(S)`, normalisé. Écrit `<base>.plongements.npz` (ids, vecteurs en float16) et `<base>.plongements.json` (les
paramètres). `Plongements.voisins(id, k)` rend les k notions les plus proches par produit scalaire.

Fini quand (§2.4) : les voisins vectoriels sont des notions de même nature — `--voisins water cat paris` affiche les deux listes et le
recoupement avec `closests`. Constaté le 25 octobre 2026 sur Wikipédia simplifié : cat → dog, rabbit, monkey, tiger ; paris → moscow,
berlin, london ; guitar → percussion, bass, drum ; einstein → kant, freud, darwin — là où `closests` rend surtout les mots les plus
connectés (people, part, group) : les plongements voient mieux que la mesure brute, le critère de recoupement était trop faible.

Exemple : sur Wikipédia simplifié, 1,38 M de notions, 9 M de liens, 128 dimensions : quelques minutes ; « water » a pour voisins
vectoriels des liquides et des substances, pas des mots fréquents comme « have ».
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.transition_v3 import premiers_proches  # noqa: E402


def matrice_lmi(base, ids_notions: list[int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Les triplets (ligne, colonne, poids) de la matrice creuse, indices dans `ids_notions`, SYMÉTRIQUE.

    Le poids est log(1 + LMI), où LMI = compte × PMI (`links_lmi`, la mesure du POC) : le PMI seul donne des valeurs énormes aux
    paires rares vues une fois (une première version rendait pour « water » des rivières obscures à 0,80 de cosinus) ; le LMI exige
    d'être à la fois distinctif et attesté, et le logarithme écrase les hubs. La matrice est rendue symétrique (A + Aᵀ) : un lien
    `cat →agent→ eat` rapproche aussi `eat` de `cat`.
    """
    index = {node_id: i for i, node_id in enumerate(ids_notions)}
    lignes, colonnes, valeurs = [], [], []
    for i, node_id in enumerate(ids_notions):
        for cible, lmi in base.links_lmi(node_id):
            j = index.get(cible)
            if j is not None and lmi > 0:
                poids = float(np.log1p(lmi))
                lignes.extend((i, j))
                colonnes.extend((j, i))
                valeurs.extend((poids, poids))
    return np.array(lignes, dtype=np.int64), np.array(colonnes, dtype=np.int64), np.array(valeurs, dtype=np.float32)


def notions_de_la_base(base, liens_min: int = 3) -> list[int]:
    """Les ids des notions de la langue des textes qui ont au moins `liens_min` liens de profil : ni composés, ni titres (langue
    « doc »), ni réservés, ni les notions vues une fois (leur vecteur n'aurait pas de sens)."""
    langue = base.text_lang()
    return [i for i in range(1, base.allocated())
            if base.name_in(i, langue) is not None and not base.is_compound(i) and len(base.links_all(i)) >= liens_min]


# Le nombre de fils du calcul sur le processeur. Le résultat dépend de ce nombre (le découpage des produits de matrices entre fils change
# l'ordre des additions : mesuré le 28 octobre 2026 sur 2wiki-contextes, 1, 4 et 8 fils donnent trois fichiers différents) mais pas du
# processus : à nombre de fils égal, deux calculs dans deux processus rendent les mêmes octets. Il est donc fixé ici, pas pris de la machine.
FILS_DU_CALCUL = 8


def calculer(base, dimension: int = 128, iterations: int = 6, graine: int = 0, appareil: str = "cpu") -> tuple[np.ndarray, np.ndarray, dict]:
    """Les plongements : (ids, matrice float32 N × dimension, infos).

    Déterministe par défaut (`appareil="cpu"`, depuis le 28 octobre 2026) : la matrice en CSR, `torch.svd_lowrank` sur le processeur avec
    `FILS_DU_CALCUL` fils ; deux calculs rendent les mêmes octets. Sur la carte (`appareil="cuda"`, l'ancien défaut), le produit d'une
    matrice creuse par une matrice pleine fait ses additions par des opérations atomiques dans un ordre qui change d'un lancement à
    l'autre, même graine posée, même sous `torch.use_deterministic_algorithms(True)` (qui ne le refuse pas) : recoupement des 10 plus
    proches voisins entre deux calculs 0,95 (rapport de la bascule V3 §3). Le coût, sur 2wiki-contextes (132 912 notions, 2,3 M de
    valeurs) : la matrice 2,5 s dans les deux cas ; la décomposition 0,4 à 1,2 s sur la carte, 7,7 à 8,8 s sur le processeur à 8 fils
    (18 à 22 s à 1 fil)."""
    import torch

    t0 = time.time()
    ids = notions_de_la_base(base)
    lignes, colonnes, valeurs = matrice_lmi(base, ids)
    n = len(ids)
    infos = {"notions": n, "liens_pmi": int(len(valeurs)), "dimension": dimension}
    if appareil == "cuda" and not torch.cuda.is_available():
        appareil = "cpu"
    fils_avant = torch.get_num_threads()
    if appareil == "cpu":
        torch.set_num_threads(FILS_DU_CALCUL)
    try:
        torch.manual_seed(graine)
        indices = torch.tensor(np.stack([lignes, colonnes]), dtype=torch.int64)
        a = torch.sparse_coo_tensor(indices, torch.tensor(valeurs), (n, n), check_invariants=False).coalesce()
        a = a.to_sparse_csr() if appareil == "cpu" else a.to(appareil)
        u, s, _ = torch.svd_lowrank(a, q=dimension, niter=iterations)
    finally:
        torch.set_num_threads(fils_avant)
    plongements = (u * s.sqrt()).cpu().numpy().astype(np.float32)
    normes = np.linalg.norm(plongements, axis=1, keepdims=True)
    plongements = plongements / np.maximum(normes, 1e-9)
    infos.update({"appareil": appareil, "fils": FILS_DU_CALCUL if appareil == "cpu" else None, "duree_s": round(time.time() - t0, 1),
                  "valeurs_singulieres": [round(float(x), 3) for x in s[:8]]})
    return np.array(ids, dtype=np.int64), plongements, infos


class Plongements:
    """Les plongements chargés : `vecteur(id)`, `voisins(id, k)`."""

    def __init__(self, ids: np.ndarray, vecteurs: np.ndarray) -> None:
        self.ids = ids
        self.vecteurs = vecteurs.astype(np.float32)
        self.index = {int(node_id): i for i, node_id in enumerate(ids)}

    @classmethod
    def charger(cls, chemin: Path) -> "Plongements":
        d = np.load(chemin)
        return cls(d["ids"], d["vecteurs"])

    def sauver(self, chemin: Path) -> None:
        np.savez(chemin, ids=self.ids, vecteurs=self.vecteurs.astype(np.float16))

    def vecteur(self, node_id: int) -> np.ndarray | None:
        i = self.index.get(int(node_id))
        return None if i is None else self.vecteurs[i]

    def voisins(self, node_id: int, k: int = 10) -> list[tuple[int, float]]:
        """Les k notions dont le vecteur est le plus proche (produit scalaire de vecteurs normalisés = cosinus)."""
        v = self.vecteur(node_id)
        if v is None:
            return []
        scores = self.vecteurs @ v
        i = self.index[int(node_id)]
        scores[i] = -np.inf
        meilleurs = np.argpartition(-scores, min(k, len(scores) - 1))[:k]
        meilleurs = meilleurs[np.argsort(-scores[meilleurs])]
        return [(int(self.ids[j]), float(scores[j])) for j in meilleurs]


def recoupement(base, plongements: Plongements, mot: str, k: int = 10) -> dict:
    """Le « fini quand » : les k voisins vectoriels d'un mot, ses k plus proches par `closests`, et leur intersection."""
    node_id = base.id(mot)
    if node_id is None:
        return {"mot": mot, "erreur": "notion absente"}
    vectoriels = [(base.name(i), round(s, 3)) for i, s in plongements.voisins(node_id, k)]
    proches = [(base.name(i), round(s, 2)) for i, s in premiers_proches(base, node_id, k)]
    communs = {n for n, _ in vectoriels} & {n for n, _ in proches}
    return {"mot": mot, "voisins_vectoriels": vectoriels, "closests": proches, "communs": sorted(communs), "recoupement": len(communs)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--dimension", type=int, default=128)
    p.add_argument("--iterations", type=int, default=6)
    p.add_argument("--voisins", nargs="*", default=None, help="des mots dont afficher les voisins vectoriels et le recoupement avec closests")
    p.add_argument("--recalculer", action="store_true", help="recalculer même si le fichier .plongements.npz existe")
    p.add_argument("--appareil", choices=["cpu", "cuda"], default="cpu",
                   help="cpu (défaut) : déterministe, 8 fils ; cuda : plus rapide, pas déterministe (voir `calculer`)")
    p.add_argument("--sortie", type=Path, default=None, help="le fichier .plongements.npz (défaut : à côté de la base)")
    args = p.parse_args(argv)
    import takalaya

    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    chemin = args.sortie or args.base.with_suffix(".plongements.npz")
    if chemin.exists() and not args.recalculer:
        pl = Plongements.charger(chemin)
        print(f"plongements chargés : {len(pl.ids):,} notions × {pl.vecteurs.shape[1]} ← {chemin}")
    else:
        ids, vecteurs, infos = calculer(base, args.dimension, args.iterations, appareil=args.appareil)
        pl = Plongements(ids, vecteurs)
        pl.sauver(chemin)
        chemin.with_suffix(".json").write_text(json.dumps(infos, indent=2), encoding="utf-8")
        print(f"{infos['notions']:,} notions, {infos['liens_pmi']:,} liens PMI, {infos['dimension']} dimensions, "
              f"{infos['duree_s']} s sur {infos['appareil']} → {chemin}")
    for mot in args.voisins or ["water", "cat", "paris", "guitar", "einstein"]:
        r = recoupement(base, pl, mot)
        if "erreur" in r:
            print(f"\n{mot} : {r['erreur']}")
            continue
        print(f"\n{mot} — recoupement {r['recoupement']}/10 : {r['communs']}")
        print("  vectoriels :", ", ".join(f"{n} {s}" for n, s in r["voisins_vectoriels"]))
        print("  closests   :", ", ".join(f"{n} {s}" for n, s in r["closests"]))


if __name__ == "__main__":
    main()
