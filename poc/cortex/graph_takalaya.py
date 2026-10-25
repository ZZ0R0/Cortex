"""Le graphe du POC, servi par takalaya (étape 10 pas 4 de takalaya : la bascule).

À quoi ça sert : `penser.py` et `marche.py` lisent un `Graphe` (lire, liens, modifier, vocab). Cette classe offre la même interface
au-dessus d'une base takalaya (`.rkyv`), pour que les quatre démonstrations du POC tournent sur takalaya sans changer leur code.

Ce qui change de fond : le `graphe.npz` portait des poids PMI flottants calculés une fois ; takalaya porte des COMPTES entiers et
calcule le PMI au sommeil (`sleep`). `liens` rend `links_lmi` : compte × PMI, tous rôles sommés — la même mesure que le POC (« lmi »),
mais recalculable à tout moment. `modifier` écrit un compte exact par `replace`, sous chaque rôle qui porte le lien, pour que la somme
devienne le compte voulu (0 coupe le lien) ; le PMI de l'arête suit si le PMI vivant est allumé, sinon au prochain `sleep`.

Exemple : `g = GrapheTakalaya.lire_dossier(Path("poc/data/takalaya/simple.rkyv"))` ; `g.lire("paris", 5)` → `[("city", 1240), …]` ;
`g.modifier("paris", "city", 0)` coupe le lien ; `g.ecrire(chemin)` sauve la base.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .tokenize import Reglages


class _Vocab:
    """Le vocabulaire vu par `marche.py` : id ↔ forme, fréquence, et les réglages du découpage de la question."""

    def __init__(self, base) -> None:
        self.base = base
        self.reglages = Reglages()
        self.table: dict = {}

    def id(self, forme: str) -> int | None:
        return self.base.id(forme)

    def forme(self, identifiant: int) -> str:
        return self.base.render(identifiant)

    def frequence(self, identifiant: int) -> int:
        return sum(n for _, n in self.base.links_all(identifiant))

    def __len__(self) -> int:
        return self.base.notion_count()


class GrapheTakalaya:
    def __init__(self, base, chemin: Path | None = None) -> None:
        self.base = base
        self.chemin = chemin
        self.vocab = _Vocab(base)
        self._roles: list[int] | None = None

    @classmethod
    def lire_dossier(cls, chemin: Path) -> "GrapheTakalaya":
        import takalaya

        chemin = Path(chemin)
        if chemin.is_dir():
            chemin = chemin / "base.rkyv"
        return cls(takalaya.Takalaya.load(str(chemin)), chemin)

    def liens(self, identifiant: int) -> tuple[np.ndarray, np.ndarray]:
        """Les cibles d'une notion et leur poids : l'information mutuelle locale (compte × PMI), la mesure du POC, tous rôles
        sommés, les plus forts d'abord. C'est ce que la marche suit ; avec les comptes bruts, « have » et « make » gagneraient toujours.
        Si la base n'a jamais dormi (aucun PMI), on retombe sur les comptes."""
        liens = self.base.links_lmi(identifiant) or self.base.links_all(identifiant)
        if not liens:
            return np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.float32)
        return np.array([c for c, _ in liens], dtype=np.int32), np.array([float(n) for _, n in liens], dtype=np.float32)

    def lire(self, forme: str, limite: int = 20) -> list[tuple[str, float]]:
        """Les liens d'une notion, en clair : le poids LMI, et entre parenthèses le compte brut, pour que l'humain voie les deux."""
        identifiant = self.base.id(forme)
        if identifiant is None:
            return []
        comptes = dict(self.base.links_all(identifiant))
        return [(f"{self.base.render(c)} (×{comptes.get(c, 0)})", float(n)) for c, n in (self.base.links_lmi(identifiant) or self.base.links_all(identifiant))[:limite]]

    def degre(self, identifiant: int) -> int:
        return len(self.base.links_all(identifiant))

    def __len__(self) -> int:
        return self.base.notion_count()

    def modifier(self, forme: str, cible: str, poids: float) -> bool:
        """Pose un compte exact sur le lien `forme → cible` : la somme sur tous les rôles devient `poids` (arrondi), 0 coupe le lien.

        Ce qu'elle fait : les rôles qui portent le lien sont relus dans les composés et le profil (`links(forme, rôle)` pour chaque rôle
        du vocabulaire connu) ; le premier reçoit le compte voulu par `replace`, les autres passent à 0.
        """
        i, j = self.base.id(forme), self.base.id(cible)
        if i is None or j is None or self.base.weight_all(i, j) is None:
            return False
        roles = [r for r in self._roles_connus() if self.base.weight(i, r, j) is not None]
        if not roles:
            return False
        self.base.replace(i, roles[0], j, int(round(poids)))
        for r in roles[1:]:
            self.base.replace(i, r, j, 0)
        return True

    def _roles_connus(self) -> list[int]:
        """Les ids des rôles de la base : ceux qui portent la nature « rôle »."""
        if self._roles is None:
            self._roles = self.base.members(self.base.vocabulary_id("rôle"))
        return self._roles

    def ecrire(self, dossier: Path) -> None:
        chemin = Path(dossier)
        if chemin.is_dir() or not chemin.suffix:
            chemin.mkdir(parents=True, exist_ok=True)
            chemin = chemin / "base.rkyv"
        self.base.save(str(chemin))
