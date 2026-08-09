"""Étape 3.1 — construire la liste des nœuds.

Entre : le corpus brut, en flux.
Sort : le vocabulaire — les notions retenues, avec leur fréquence.

Le corpus n'est jamais gardé en mémoire ni sur disque (3.0.3) : on lit un
document, on incrémente des compteurs, on jette le texte.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np

from .tokenize import DEFAUT, MOT_CASSE_RE, MOTS_DE_LIAISON, Reglages, mots


@dataclass(slots=True)
class Vocabulaire:
    """Les nœuds du graphe.

    `formes[i]` est l'étiquette texte de la notion d'identifiant `i`. C'est le
    seul endroit où le texte subsiste (1.2 de SPEC-POC.md) : le graphe lui-même
    ne manipule que des identifiants.
    """

    formes: list[str]
    frequences: np.ndarray          # int64, indexé par identifiant
    total_occurrences: int          # après filtrage, avant seuil
    reglages: Reglages
    table: dict[str, str]           # forme observée -> notion (3.1.1)
    _index: dict[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._index = {forme: i for i, forme in enumerate(self.formes)}

    def __len__(self) -> int:
        return len(self.formes)

    def id(self, forme: str) -> int | None:
        """Identifiant d'une notion, ou None si elle n'est pas dans le graphe."""
        return self._index.get(forme)

    def index_direct(self) -> dict[str, int]:
        """Forme telle qu'elle apparaît dans le texte -> identifiant de notion.

        Compose la table de lemmatisation et l'index en une seule table. La passe
        de comptage des paires traverse des milliards de mots : une recherche au
        lieu de deux, sans appel de méthode, est une économie qui compte.
        """
        direct = dict(self._index)
        for brute, notion in self.table.items():
            identifiant = self._index.get(notion)
            if identifiant is not None:
                direct[brute] = identifiant
        return direct

    def forme(self, identifiant: int) -> str:
        return self.formes[identifiant]

    def frequence(self, identifiant: int) -> int:
        return int(self.frequences[identifiant])

    # -- persistance ------------------------------------------------------

    def ecrire(self, dossier: Path) -> None:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "formes.txt").write_text("\n".join(self.formes), encoding="utf-8")
        np.save(dossier / "frequences.npy", self.frequences)
        # La table doit survivre : sans elle, une question posée au système ne
        # retombe pas sur les mêmes notions que le corpus (étape 3.4).
        (dossier / "table_lemmes.tsv").write_text(
            "\n".join(f"{a}\t{b}" for a, b in self.table.items() if a != b),
            encoding="utf-8",
        )
        (dossier / "vocabulaire.json").write_text(
            json.dumps(
                {
                    "taille": len(self.formes),
                    "total_occurrences": self.total_occurrences,
                    "formes_lemmatisees": sum(1 for a, b in self.table.items() if a != b),
                    "reglages": {
                        "minuscules": self.reglages.minuscules,
                        "lemmatiser": self.reglages.lemmatiser,
                        "filtrer_liaison": self.reglages.filtrer_liaison,
                        "longueur_min": self.reglages.longueur_min,
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def lire(cls, dossier: Path) -> "Vocabulaire":
        meta = json.loads((dossier / "vocabulaire.json").read_text(encoding="utf-8"))
        brut = (dossier / "table_lemmes.tsv").read_text(encoding="utf-8")
        table = dict(
            ligne.split("\t", 1) for ligne in brut.split("\n") if "\t" in ligne
        )
        return cls(
            formes=(dossier / "formes.txt").read_text(encoding="utf-8").split("\n"),
            frequences=np.load(dossier / "frequences.npy"),
            total_occurrences=meta["total_occurrences"],
            reglages=Reglages(**meta["reglages"]),
            table=table,
        )


def compter_formes(
    documents: Iterable[str],
    reglages: Reglages = DEFAUT,
    journal: int = 0,
) -> tuple[Counter[str], Counter[str], int]:
    """Première passe : compter chaque forme **brute** dans tout le corpus.

    Rend `(fréquences, occurrences en majuscule, total)`.

    Volontairement sans lemmatisation : ce sont ces comptages qui servent à
    construire la table (`construire_lemmatiseur`).

    Le comptage des majuscules se fait ici parce que c'est le seul endroit qui
    voit encore le texte d'origine. Une fois tout passé en minuscules,
    l'information est perdue — et c'est elle qui distingue un nom propre d'un
    pluriel.
    """
    freqs: Counter[str] = Counter()
    majuscules: Counter[str] = Counter()
    total = 0
    liaison = MOTS_DE_LIAISON if reglages.filtrer_liaison else frozenset()
    mini = reglages.longueur_min

    for n, document in enumerate(documents, 1):
        for brut in MOT_CASSE_RE.findall(document):
            forme = brut.lower() if reglages.minuscules else brut
            if forme in liaison or len(forme) < mini:
                continue
            freqs[forme] += 1
            if brut[0].isupper():
                majuscules[forme] += 1
            total += 1
        if journal and n % journal == 0:
            print(f"  {n:>9,} documents · {total:>13,} occurrences · "
                  f"{len(freqs):>9,} formes distinctes")
    return freqs, majuscules, total


def construire_vocabulaire(
    freqs_brutes: Counter[str],
    total: int,
    seuil_frequence: int,
    reglages: Reglages = DEFAUT,
    table: dict[str, str] | None = None,
) -> Vocabulaire:
    """Regroupe les formes par notion, applique le seuil, fige les identifiants.

    Le seuil est le point ouvert n°2 de SPEC-POC.md : il décide seul de la taille
    du graphe. Il se mesure sur le corpus retenu, il ne se devine pas — d'où
    `courbe_de_seuil` ci-dessous, qui donne de quoi le choisir.

    Les notions sont triées par fréquence décroissante : les identifiants bas
    désignent donc les notions les plus courantes, ce qui rend les fichiers
    produits lisibles à l'œil.
    """
    table = table if table is not None else {}
    freqs: Counter[str] = Counter()
    for forme, n in freqs_brutes.items():
        freqs[table.get(forme, forme)] += n

    gardees = [(forme, n) for forme, n in freqs.items() if n >= seuil_frequence]
    gardees.sort(key=lambda paire: (-paire[1], paire[0]))
    return Vocabulaire(
        formes=[forme for forme, _ in gardees],
        frequences=np.array([n for _, n in gardees], dtype=np.int64),
        total_occurrences=total,
        reglages=reglages,
        table=table,
    )


def courbe_de_seuil(freqs: Counter[str], seuils: Iterable[int]) -> list[dict]:
    """Combien de notions restent pour chaque seuil, et quelle part du corpus.

    Sert à trancher le point ouvert n°2 sur des chiffres : un seuil qui garde
    500 000 notions couvrant 99 % des occurrences n'a pas le même sens qu'un
    seuil qui en garde 5 millions pour 99,4 %.
    """
    valeurs = np.array(sorted(freqs.values(), reverse=True), dtype=np.int64)
    total = int(valeurs.sum())
    lignes = []
    for seuil in seuils:
        gardees = valeurs[valeurs >= seuil]
        lignes.append({
            "seuil": seuil,
            "notions": int(gardees.size),
            "occurrences_couvertes": int(gardees.sum()),
            "part_du_corpus": float(gardees.sum() / total) if total else 0.0,
        })
    return lignes
