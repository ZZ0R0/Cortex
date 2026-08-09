"""Le graphe — stockage, lecture humaine, édition.

C'est l'objet central du projet. Il existe sous deux formes qui portent la même
information :

- une forme **compacte** (tableaux numpy) pour le parcours ;
- une forme **texte** qu'un humain ouvre dans un éditeur, lit et corrige.

La seconde n'est pas un export de confort : l'auditabilité et l'éditabilité sont
la thèse du projet (2.2.2). Un graphe qu'on ne peut pas ouvrir ne démontre rien.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .nodes import Vocabulaire


@dataclass(slots=True)
class Graphe:
    """Les notions et leurs liens, au format creux compressé par ligne.

    Pour la notion `i`, ses liens occupent `debuts[i]:debuts[i+1]` dans `cibles`
    et `poids`. C'est la forme compacte de l'objet 1 de 2.2.4.
    """

    vocab: Vocabulaire
    debuts: np.ndarray      # int64[n+1]
    cibles: np.ndarray      # int32[nnz]
    poids: np.ndarray       # float32[nnz]

    # -- lecture ----------------------------------------------------------

    def liens(self, identifiant: int) -> tuple[np.ndarray, np.ndarray]:
        """Les cibles et les poids d'une notion, bruts."""
        a, b = int(self.debuts[identifiant]), int(self.debuts[identifiant + 1])
        return self.cibles[a:b], self.poids[a:b]

    def lire(self, forme: str, limite: int = 20) -> list[tuple[str, float]]:
        """Les liens d'une notion, en clair.

        C'est la fonction qui démontre le point 1 de 1.3 : un humain lit une
        notion sans outil d'interprétation.
        """
        identifiant = self.vocab.id(forme)
        if identifiant is None:
            return []
        cibles, poids = self.liens(identifiant)
        ordre = np.argsort(-poids)[:limite]
        return [(self.vocab.forme(int(cibles[j])), float(poids[j])) for j in ordre]

    def degre(self, identifiant: int) -> int:
        return int(self.debuts[identifiant + 1] - self.debuts[identifiant])

    def __len__(self) -> int:
        return len(self.vocab)

    # -- édition (étape 3.7) ----------------------------------------------

    def modifier(self, forme: str, cible: str, poids: float) -> bool:
        """Change le poids d'un lien existant. Rend False si le lien n'existe pas.

        C'est l'opération de l'étape 3.7 : on modifie, on relance la même
        question, le chemin change. Aucun réentraînement, aucun recalcul du
        graphe — on écrit un nombre.
        """
        i, j = self.vocab.id(forme), self.vocab.id(cible)
        if i is None or j is None:
            return False
        a, b = int(self.debuts[i]), int(self.debuts[i + 1])
        emplacement = np.nonzero(self.cibles[a:b] == j)[0]
        if emplacement.size == 0:
            return False
        self.poids[a + int(emplacement[0])] = poids
        return True

    # -- persistance ------------------------------------------------------

    def ecrire(self, dossier: Path) -> None:
        dossier.mkdir(parents=True, exist_ok=True)
        self.vocab.ecrire(dossier)
        np.savez_compressed(
            dossier / "graphe.npz",
            debuts=self.debuts,
            cibles=self.cibles,
            poids=self.poids,
        )

    @classmethod
    def lire_dossier(cls, dossier: Path) -> "Graphe":
        donnees = np.load(dossier / "graphe.npz")
        return cls(
            vocab=Vocabulaire.lire(dossier),
            debuts=donnees["debuts"],
            cibles=donnees["cibles"],
            poids=donnees["poids"],
        )

    # -- forme lisible ----------------------------------------------------

    def exporter_texte(self, chemin: Path, limite: int = 30, notions: int | None = None) -> None:
        """Écrit le graphe dans un fichier qu'un humain ouvre et lit.

        Une notion par bloc, ses liens triés du plus fort au plus faible :

            guitare
              musique    0,81
              corde      0,64
        """
        fin = len(self.vocab) if notions is None else min(notions, len(self.vocab))
        with open(chemin, "w", encoding="utf-8") as f:
            for i in range(fin):
                cibles, poids = self.liens(i)
                if cibles.size == 0:
                    continue
                ordre = np.argsort(-poids)[:limite]
                f.write(f"{self.vocab.forme(i)}\n")
                for j in ordre:
                    cible = self.vocab.forme(int(cibles[j]))
                    f.write(f"  {cible:<24} {float(poids[j]):.3f}\n")
                f.write("\n")


def construire(
    vocab: Vocabulaire,
    debuts: np.ndarray,
    cibles: np.ndarray,
    poids: np.ndarray,
) -> Graphe:
    """Assemble le graphe à partir des tableaux rendus par `calculer_pmi`."""
    return Graphe(vocab=vocab, debuts=debuts, cibles=cibles, poids=poids)
