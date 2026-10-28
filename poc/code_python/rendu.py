"""Le rendu : opérations + texte source → fichier ; et l'application d'une modification (remplacer un nœud, renommer un symbole).

À quoi ça sert : c'est le chemin inverse de l'analyse (V3 F7). L'agent qui code écrit des opérations sur le calque d'un fichier ; le
rendu en refait le texte ; les nœuds non touchés gardent leurs octets, commentaires et blancs compris.

Ce qu'il fait : le rendu d'un nœud = les octets du texte source entre ses parties (les « interstices » : mots-clés, ponctuation, blancs,
parenthèses) intercalés avec le rendu de chaque partie, dans l'ordre de leurs étendues. Les feuilles sont rendues depuis leurs attributs,
pas depuis le texte source : un `nom` par son étiquette (ou par l'étiquette nouvelle de son symbole s'il est renommé), un `littéral` et
un `commentaire` par leur texte. L'aller-retour exact (`rendre(analyse(f)) = f`) vérifie donc trois choses à la fois : les étendues
s'emboîtent (chaque partie dans son nœud, les parties sœurs disjointes), chaque feuille porte le bon texte, et rien n'est oublié.

Exemple : le littéral `r"d:\\d{4}-\\d{2}-\\d{2}"` de `FORME_DATE = re.compile(...)` remplacé par `r"d:\\d{4}(-\\d{2}-\\d{2})?"` → seuls les
octets du littéral changent dans dates.py.
"""

from __future__ import annotations

import difflib
import keyword
from dataclasses import dataclass, field

from code_python.operations import Index

FEUILLES = {"nom", "littéral", "commentaire", "commentaire_de_fin"}


@dataclass
class Rendu:
    """Le rendu d'un fichier, avec les défauts d'emboîtement trouvés en chemin.

    Exemple : `Rendu(index).rendre(fichier)` → les octets du fichier ; `.defauts` → [] quand les étendues s'emboîtent.
    """

    index: Index
    defauts: list[str] = field(default_factory=list)
    rendus: set[int] = field(default_factory=set)

    def enfants(self, noeud: int) -> list[int]:
        """Les parties de structure d'un nœud qui ont une étendue, triées par leur début."""
        etendues = self.index.etendues
        liste = [c for role, c in self.index.parties.get(noeud, []) if c in etendues]
        return sorted(liste, key=lambda c: (etendues[c][1], etendues[c][2]))

    def rendre(self, fichier: int, remplacements: dict[int, bytes] | None = None,
               renommages: dict[int, str] | None = None) -> bytes:
        """Le texte du fichier, avec les nœuds remplacés (`remplacements` : id → octets) et les symboles renommés (`renommages` :
        symbole → nouvelle étiquette ; chaque occurrence qui le référence suit)."""
        self.remplacements = remplacements or {}
        self.renommages = renommages or {}
        self.source = self.index.textes[fichier]
        self.rendus = set()
        morceaux: list[bytes] = []
        self.rendre_noeud(fichier, 0, len(self.source), morceaux)
        return b"".join(morceaux)

    def texte_de_feuille(self, noeud: int) -> bytes:
        attributs = self.index.attributs[noeud]
        type_ = self.index.types[noeud]
        if type_ == "nom":
            for symbole in self.index.sortants.get(noeud, {}).get("référence", []):
                if symbole in self.renommages:
                    return self.renommages[symbole].encode("utf-8")
            return attributs.get("texte", attributs["nom"]).encode("utf-8")
        return attributs["texte"].encode("utf-8")

    def rendre_noeud(self, noeud: int, debut: int, fin: int, morceaux: list[bytes]) -> None:
        self.rendus.add(noeud)
        if noeud in self.remplacements:
            morceaux.append(self.remplacements[noeud])
            return
        if self.index.types.get(noeud) in FEUILLES:
            texte = self.texte_de_feuille(noeud)
            if texte != self.source[debut:fin] and not self.renommages:
                self.defauts.append(f"feuille {noeud} ({self.index.types[noeud]}) : {texte[:40]!r} ≠ {self.source[debut:fin][:40]!r}")
            morceaux.append(texte)
            return
        position = debut
        for enfant in self.enfants(noeud):
            _, d, f, _, _ = self.index.etendues[enfant]
            if d < position or f > fin:
                self.defauts.append(f"partie {enfant} ({self.index.types[enfant]}, octets {d}-{f}) hors de {noeud} "
                                    f"({self.index.types[noeud]}, {debut}-{fin}) ou chevauchant la précédente (position {position})")
                continue
            morceaux.append(self.source[position:d])
            self.rendre_noeud(enfant, d, f, morceaux)
            position = f
        morceaux.append(self.source[position:fin])


def noeuds_du_fichier(index: Index, fichier: int) -> set[int]:
    """Les nœuds qui ont une étendue dans ce fichier."""
    return {n for n, e in index.etendues.items() if e[0] == fichier}


def aller_retour(index: Index, fichier: int) -> tuple[bool, list[str], int]:
    """Rend le fichier sans modification et le compare à son texte source. Rend (identique, défauts, nœuds non atteints).

    Exemple : sur dates.py → (vrai, [], 0).
    """
    rendu = Rendu(index)
    texte = rendu.rendre(fichier)
    non_atteints = len(noeuds_du_fichier(index, fichier) - rendu.rendus)
    return texte == index.textes[fichier], rendu.defauts, non_atteints


def appliquer(index: Index, fichier: int, modifications: list[dict]) -> bytes:
    """Applique des opérations de modification (`remplacer {noeud, texte}`, `renommer {noeud, etiquette}`) et rend le fichier.

    Exemple : `appliquer(index, dates, [{"op": "renommer", "noeud": <n de est_annee>, "etiquette": "nombre"}])`.
    """
    remplacements, renommages = {}, {}
    for m in modifications:
        if m["op"] == "remplacer":
            remplacements[m["noeud"]] = m["texte"].encode("utf-8")
        elif m["op"] == "renommer":
            verifier_le_nouveau_nom(index, m["noeud"], m["etiquette"])
            renommages[m["noeud"]] = m["etiquette"]
        else:
            raise ValueError(f"opération de modification inconnue : {m['op']}")
    return Rendu(index).rendre(fichier, remplacements, renommages)


def verifier_le_nouveau_nom(index: Index, symbole: int, nom: str) -> None:
    """Refuse une étiquette qui n'est pas un identifiant Python, un mot-clé, ou un nom en `__x` sous une classe (Python le transformerait
    en `_Classe__x` : le renommage changerait le programme — cas trouvé par les renommages au hasard, 27 octobre 2026)."""
    if not nom.isidentifier() or keyword.iskeyword(nom):
        raise ValueError(f"{nom!r} n'est pas un identifiant Python")
    if nom.startswith("__") and not nom.endswith("__") and \
            any(index.types.get(c) == "classe" for c in index.chemin_de_calques(symbole)[1:]):
        raise ValueError(f"{nom!r} sous une classe serait transformé par Python en _Classe{nom}")


def octets_changes(avant: bytes, apres: bytes) -> list[tuple[int, int]]:
    """Les plages d'octets `[début, fin)` de `avant` qui ont changé (remplacées ou supprimées ; une insertion donne une plage vide).

    Exemple : (b"x = 1", b"x = 22") → [(4, 5)]. D'abord par lignes (rapide), puis octet par octet dans chaque bloc de lignes changé.
    """
    lignes_avant, lignes_apres = avant.splitlines(keepends=True), apres.splitlines(keepends=True)
    debuts = [0]
    for ligne in lignes_avant:
        debuts.append(debuts[-1] + len(ligne))
    plages = []
    for operation, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lignes_avant, lignes_apres, autojunk=False).get_opcodes():
        if operation == "equal":
            continue
        bloc_avant, bloc_apres = b"".join(lignes_avant[i1:i2]), b"".join(lignes_apres[j1:j2])
        for sous, a1, a2, _, _ in difflib.SequenceMatcher(None, bloc_avant, bloc_apres, autojunk=False).get_opcodes():
            if sous != "equal":
                plages.append((debuts[i1] + a1, debuts[i1] + a2))
    return plages


def plages_permises(index: Index, modifications: list[dict]) -> list[tuple[int, int]]:
    """Les octets qu'une modification a le droit de toucher : l'étendue des nœuds remplacés, et celle de chaque occurrence d'un symbole
    renommé."""
    plages = []
    for m in modifications:
        if m["op"] == "remplacer":
            plages.append(index.etendues[m["noeud"]][1:3])
        else:
            for occurrence in index.entrants.get(m["noeud"], {}).get("référence", []):
                if index.types[occurrence] == "nom" and occurrence in index.etendues:
                    plages.append(index.etendues[occurrence][1:3])
    return plages


def seuls_les_octets_concernes(avant: bytes, apres: bytes, permises: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Les plages changées qui sortent des plages permises (vide = la modification n'a touché que ce qu'elle devait)."""
    return [(a, b) for a, b in octets_changes(avant, apres) if not any(d <= a and b <= f for d, f in permises)]


def occurrences(index: Index, symbole: int) -> list[int]:
    """Les occurrences `nom` d'un symbole (ses arêtes entrantes `référence`)."""
    return [o for o in index.entrants.get(symbole, {}).get("référence", []) if index.types[o] == "nom"]
