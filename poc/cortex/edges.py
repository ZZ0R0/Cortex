"""Étape 3.2 — compter les arêtes.

Entre : le vocabulaire (3.1) + le corpus.
Sort : pour chaque notion, sa liste de liens pondérés — l'objet 1 de 2.2.4.

Le comptage est réparti en tranches sur le disque : le nombre de paires distinctes
dépasse la mémoire sur un gros corpus, mais chaque tranche, elle, y tient.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

from .nodes import Vocabulaire
from .tokenize import MOTS_DE_LIAISON, MOT_RE, mots

# Une tranche par valeur de `code_paire % N_TRANCHES`. 256 tranches ramènent
# n'importe quel volume de paires à des morceaux qui tiennent en RAM.
N_TRANCHES = 256

# Nombre de paires accumulées en mémoire avant écriture. 8 Mo par tranche.
TAMPON = 1_000_000


@dataclass(frozen=True, slots=True)
class ReglagesAretes:
    """Les décisions ouvertes de 3.2.2 et 3.2.3."""

    fenetre: int = 5
    compte_min: int = 5
    liens_par_notion: int = 100
    alpha: float = 0.75
    mesure: str = "lmi"          # "ppmi" ou "lmi" — voir calculer_pmi

    def nom(self) -> str:
        a = f"_a{self.alpha:g}" if self.alpha != 1.0 else ""
        return (f"f{self.fenetre}_c{self.compte_min}"
                f"_k{self.liens_par_notion}{a}_{self.mesure}")


def _paires_du_document(ids: np.ndarray, fenetre: int, taille_vocab: int) -> np.ndarray:
    """Tous les couples de notions d'un document séparés d'au plus `fenetre` mots.

    Une paire est encodée en un seul entier — `petit * taille_vocab + grand` — pour
    que le tri et le regroupement se fassent sur un tableau d'entiers plutôt que
    sur des couples.
    """
    morceaux = []
    for ecart in range(1, fenetre + 1):
        if ids.size <= ecart:
            break
        gauche, droite = ids[:-ecart], ids[ecart:]
        petit = np.minimum(gauche, droite)
        grand = np.maximum(gauche, droite)
        valides = petit != grand          # une notion liée à elle-même n'apprend rien
        morceaux.append(petit[valides] * taille_vocab + grand[valides])
    if not morceaux:
        return np.empty(0, dtype=np.int64)
    return np.concatenate(morceaux)


class _Tranches:
    """Accumule les paires en mémoire et les déverse par tranche sur le disque."""

    def __init__(self, dossier: Path) -> None:
        self.dossier = dossier
        dossier.mkdir(parents=True, exist_ok=True)
        for ancien in dossier.glob("tranche_*.bin"):
            ancien.unlink()
        self._tampon: list[np.ndarray] = []
        self._en_attente = 0
        self.total_paires = 0

    def ajouter(self, codes: np.ndarray) -> None:
        if codes.size == 0:
            return
        self._tampon.append(codes)
        self._en_attente += codes.size
        self.total_paires += codes.size
        if self._en_attente >= TAMPON * N_TRANCHES // 16:
            self.vider()

    def vider(self) -> None:
        """Répartit le tampon entre les tranches, en un seul tri.

        La version naïve — un masque booléen par tranche — balaie le tableau
        complet 256 fois. Elle coûtait à elle seule la moitié du temps de la
        passe. Ici on trie une fois par numéro de tranche, puis on découpe des
        blocs contigus.
        """
        if not self._tampon:
            return
        tout = np.concatenate(self._tampon)
        self._tampon.clear()
        self._en_attente = 0

        appartenance = (tout % N_TRANCHES).astype(np.int32)
        ordre = np.argsort(appartenance, kind="stable")
        tries = tout[ordre]
        bornes = np.searchsorted(appartenance[ordre], np.arange(N_TRANCHES + 1))
        for t in range(N_TRANCHES):
            a, b = int(bornes[t]), int(bornes[t + 1])
            if b > a:
                with open(self.dossier / f"tranche_{t:03d}.bin", "ab") as f:
                    tries[a:b].tofile(f)

    def lire_tranche(self, t: int) -> np.ndarray:
        chemin = self.dossier / f"tranche_{t:03d}.bin"
        if not chemin.exists():
            return np.empty(0, dtype=np.int64)
        return np.fromfile(chemin, dtype=np.int64)


def compter_paires(
    documents: Iterable[str],
    vocab: Vocabulaire,
    reglages: ReglagesAretes,
    dossier_travail: Path,
    journal: int = 0,
) -> _Tranches:
    """Deuxième passe sur le corpus : compter les co-occurrences.

    La taille de fenêtre décide de la nature du graphe, pas seulement de sa
    finesse (3.2.2) : étroite, elle attrape de quoi une notion est faite ; large,
    elle attrape le monde dans lequel elle vit.
    """
    tranches = _Tranches(dossier_travail)
    taille = len(vocab)
    # Une seule table : forme brute -> identifiant. La lemmatisation et l'index
    # sont composés une fois pour toutes, hors de la boucle.
    direct = vocab.index_direct()
    minuscules = vocab.reglages.minuscules
    liaison = MOTS_DE_LIAISON if vocab.reglages.filtrer_liaison else frozenset()

    for n, document in enumerate(documents, 1):
        source = document.lower() if minuscules else document
        ids = np.fromiter(
            (
                identifiant
                for brut in MOT_RE.findall(source)
                if brut not in liaison
                and (identifiant := direct.get(brut)) is not None
            ),
            dtype=np.int64,
        )
        tranches.ajouter(_paires_du_document(ids, reglages.fenetre, taille))
        if journal and n % journal == 0:
            print(f"  {n:>9,} documents · {tranches.total_paires:>14,} paires")
    tranches.vider()
    return tranches


def agreger(
    tranches: _Tranches,
    reglages: ReglagesAretes,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Regroupe les paires identiques et applique le seuil de comptage.

    Le seuil est la correction minimale du défaut connu de PMI (3.2.3) : deux
    notions rares vues ensemble une seule fois produisent une valeur énorme qui
    ne veut rien dire.
    """
    for t in range(N_TRANCHES):
        brut = tranches.lire_tranche(t)
        if brut.size == 0:
            continue
        brut.sort()
        codes, comptes = np.unique(brut, return_counts=True)
        garde = comptes >= reglages.compte_min
        if garde.any():
            yield codes[garde], comptes[garde].astype(np.int64)


def _marginales(
    agregats: list[tuple[np.ndarray, np.ndarray]],
    taille_vocab: int,
) -> tuple[np.ndarray, int]:
    """Pour chaque notion, le nombre de paires où elle apparaît, et le total.

    Les paires sont stockées non orientées, mais PMI se calcule sur des couples
    orientés : chaque paire {a, b} vaut donc pour (a, b) et pour (b, a).
    """
    marges = np.zeros(taille_vocab, dtype=np.int64)
    for codes, comptes in agregats:
        a = codes // taille_vocab
        b = codes % taille_vocab
        np.add.at(marges, a, comptes)
        np.add.at(marges, b, comptes)
    return marges, int(marges.sum())


def calculer_pmi(
    agregats: list[tuple[np.ndarray, np.ndarray]],
    vocab: Vocabulaire,
    reglages: ReglagesAretes,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Passe des comptages aux poids, garde les K liens les plus forts par notion.

    Rend directement la forme compressée par ligne — `debuts`, `cibles`, `poids`.

    PMI — information mutuelle ponctuelle : mesure si deux notions apparaissent
    ensemble plus souvent que le hasard ne le prédirait. Deux notions
    indépendantes donnent 0 ; on ne garde que le positif, ce qui rend le résultat
    naturellement creux (2.2.1).

    **Le lissage `alpha`** corrige le défaut constaté à la première exécution :
    le PMI brut place `water → gargoyle` au-dessus de `water → sea`, parce qu'une
    paire rare vue juste assez de fois obtient mécaniquement un score énorme. On
    écrase donc la marginale de la cible par une puissance < 1, ce qui réduit
    l'avantage des notions rares. `alpha = 1` rend la formule d'origine.

        PMI_α(a,b) = log( n(a,b) · Z_α / ( m(a) · m(b)^α ) )
        avec Z_α = Σ_c m(c)^α

    Correction standard, établie par Levy & Goldberg (2015) — à vérifier.

    **Le choix de mesure** répond au défaut que le lissage ne suffit pas à
    corriger. `aquifer` n'apparaît presque que près de `water`, donc son PMI est
    très élevé — c'est exact au sens de la mesure, et inutile comme lien
    principal de `water`, parce que du point de vue de `water`, `aquifer` reste
    un partenaire rare.

    - `ppmi` : le PMI positif seul. Mesure ce qui est **distinctif**.
    - `lmi`  : `n(a,b) × PMI(a,b)`, l'information mutuelle locale. Exige d'être
      **à la fois distinctif et bien attesté**. C'est le défaut.
    """
    taille = len(vocab)
    marges, total = _marginales(agregats, taille)
    if total == 0:
        vides = np.zeros(taille + 1, dtype=np.int64)
        return vides, np.zeros(0, np.int32), np.zeros(0, np.float32)

    marges_f = marges.astype(np.float64)
    marges_lissees = np.power(marges_f, reglages.alpha)
    log_z = math.log(float(marges_lissees.sum()))
    log_marges = np.log(np.maximum(marges_f, 1.0))
    log_marges_lissees = np.log(np.maximum(marges_lissees, 1.0))

    sources_l, cibles_l, poids_l = [], [], []
    for codes, comptes in agregats:
        # int32 dès le départ : sur un gros corpus ces tableaux atteignent le
        # milliard d'éléments, et int64 doublerait le pic mémoire de cette étape,
        # qui est déjà la plus gourmande de la chaîne.
        a = (codes // taille).astype(np.int32)
        b = (codes % taille).astype(np.int32)
        log_n = np.log(comptes.astype(np.float64))
        marges_a, marges_b = log_marges[a], log_marges[b]
        # Le lissage rend la mesure asymétrique : on calcule les deux sens.
        p_ab = log_n + log_z - marges_a - log_marges_lissees[b]
        p_ba = log_n + log_z - marges_b - log_marges_lissees[a]
        for source, cible, poids in ((a, b, p_ab), (b, a, p_ba)):
            garde = poids > 0.0
            if not garde.any():
                continue
            retenu = poids[garde]
            if reglages.mesure == "lmi":
                retenu = retenu * comptes[garde].astype(np.float64)
            sources_l.append(source[garde])
            cibles_l.append(cible[garde])
            poids_l.append(retenu.astype(np.float32))

    if not sources_l:
        vides = np.zeros(taille + 1, dtype=np.int64)
        return vides, np.zeros(0, np.int32), np.zeros(0, np.float32)

    sources = np.concatenate(sources_l)
    cibles = np.concatenate(cibles_l)
    poids = np.concatenate(poids_l)
    del sources_l, cibles_l, poids_l

    # Tri par notion source, puis par poids décroissant à l'intérieur de chaque
    # notion. Vectorisé : une boucle Python sur des dizaines de millions de liens
    # ne passerait pas à l'échelle de Wikipédia.
    ordre = np.lexsort((-poids, sources))
    sources, cibles, poids = sources[ordre], cibles[ordre], poids[ordre]

    # Rang de chaque lien dans sa notion, pour ne garder que les K premiers.
    debut_de_groupe = np.searchsorted(sources, sources, side="left")
    rang = np.arange(sources.size, dtype=np.int64) - debut_de_groupe
    garde = rang < reglages.liens_par_notion
    sources, cibles, poids = sources[garde], cibles[garde], poids[garde]

    degres = np.bincount(sources, minlength=taille)
    debuts = np.zeros(taille + 1, dtype=np.int64)
    np.cumsum(degres, out=debuts[1:])
    return debuts, cibles, poids


def ecrire_rapport(
    chemin: Path,
    vocab: Vocabulaire,
    reglages: ReglagesAretes,
    debuts: np.ndarray,
    total_paires: int,
) -> dict:
    """Ce que le comptage a produit, en chiffres — pour comparer deux réglages."""
    degres = np.diff(debuts)
    avec_liens = int((degres > 0).sum())
    rapport = {
        "reglages_nœuds": vocab.reglages.nom(),
        "reglages_aretes": reglages.nom(),
        "notions": len(vocab),
        "notions_avec_liens": avec_liens,
        "notions_isolees": len(vocab) - avec_liens,
        "paires_observees": total_paires,
        "liens_total": int(degres.sum()),
        "degre_moyen": float(degres[degres > 0].mean()) if avec_liens else 0.0,
        "degre_median": float(np.median(degres[degres > 0])) if avec_liens else 0.0,
    }
    chemin.write_text(json.dumps(rapport, indent=2), encoding="utf-8")
    return rapport
