"""Le comptage des triplets — la clé passe de `(a, b)` à `(a, rôle, b)`.

C'est le seul changement de fond par rapport au comptage de paires : le reste —
répartition en tranches, tri, agrégation, information mutuelle locale, élagage —
est repris tel quel de `edges.py`.

Et c'est ce qui satisfait la contrainte d'origine unique (2.4.3), littéralement :

    on somme sur tous les rôles  ->  le graphe d'associations, non typé
    on tranche par rôle          ->  les liens de chemin, typés

Une source, deux sorties. Il n'y a pas d'alignement à faire parce qu'il n'y a
jamais eu deux graphes.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

from .extraction import Mot, fusionner_groupes, groupes, notions, triplets
from .nodes import Vocabulaire
from .tokenize import Reglages

N_TRANCHES = 256
TAMPON = 4_000_000


@dataclass(frozen=True, slots=True)
class Reglages3:
    """Les décisions du comptage typé."""

    seuil_notion: int = 100          # fréquence minimale d'une notion
    seuil_groupe: int = 200          # un groupe devient notion s'il revient tant
    # 3 et non 20. Le seuil de 20 venait du comptage de PAIRES, où une fenêtre
    # de 5 mots produit 4,5 paires par mot ; l'extraction typée n'en produit que
    # 0,41 — onze fois moins. Conséquence mesurée : 130 994 notions simples sur
    # 327 250 se retrouvaient sans aucun lien.
    compte_min: int = 3              # comptage minimal d'un triplet
    liens_par_notion: int = 100
    alpha: float = 0.75              # lissage, Levy & Goldberg 2015
    mesure: str = "lmi"              # distinctif *et* bien attesté

    def nom(self) -> str:
        return (f"n{self.seuil_notion}_g{self.seuil_groupe}"
                f"_c{self.compte_min}_k{self.liens_par_notion}"
                f"_a{self.alpha:g}_{self.mesure}")


# Les noms qui contiennent un chiffre et sont pourtant des entités (26 octobre 2026). Sur l'ingestion des contextes de 2Wiki, la règle
# « pas de chiffre » jetait sans bruit 3 126 dates de naissance ou de mort (« alexandre louis philippe marie berthier 4th prince of wagram
# →naissance→ 1883-07-20 »), 416 dates de publication (« 45 fathers →publication→ 1937 »), 2 289 liens de lieu ou de pays, 2 945 alias de
# parenté et 2 738 triplets dont la source est le titre de l'article. Deux cas sont repris, les autres chiffres restent écartés (« 9th »,
# « 2nd duke », « 20th » : un ordinal ou un nombre sans nom autour n'est pas une entité).
NOMS_A_CHIFFRES: set[str] = set()      # les formes (`entites.forme_du_titre`) des titres d'articles du corpus qui contiennent un chiffre
TITRES_A_ORDINAL = ("earl", "duke", "duchess", "baron", "baroness", "baronet", "prince", "princess", "marquess", "marquis", "marchioness",
                    "count", "countess", "viscount", "viscountess", "lord", "lady", "king", "queen", "emperor", "empress", "margrave",
                    "landgrave", "elector", "archduke", "archduchess", "grand", "duc", "comte", "laird", "chief", "dalai", "khan", "shah")
ORDINAL_DE_TITRE = re.compile(r"^[^\W\d_][^\d]* \d{1,2}(?:st|nd|rd|th) (?:" + "|".join(TITRES_A_ORDINAL) + r")\b")


def declarer_noms_a_chiffres(formes: Iterable[str]) -> int:
    """Ajoute à `NOMS_A_CHIFFRES` les formes qui contiennent un chiffre et au moins deux lettres qui se suivent ; rend le nombre ajouté.

    À quoi ça sert : un titre d'article est une entité, même avec un chiffre (« 45 Fathers », « How to Lose a Guy in 10 Days », « Level
    16 ») ; l'ingestion (`vers_takalaya.main`) déclare les titres du corpus une fois, avant de lancer ses ouvriers.
    Exemple : `declarer_noms_a_chiffres(["45 fathers", "99", "cat"])` rend 1 : « 99 » n'a pas de lettre (un nombre seul reste un
    nombre), « cat » n'a pas de chiffre (déjà utile).
    Ce qu'elle fait : garde les formes avec un chiffre ET une suite de deux lettres, et les met dans l'ensemble.
    """
    avant = len(NOMS_A_CHIFFRES)
    NOMS_A_CHIFFRES.update(f for f in formes if any(c.isdigit() for c in f) and re.search(r"[^\W\d_]{2}", f))
    return len(NOMS_A_CHIFFRES) - avant


def est_nom_a_chiffres(f: str) -> bool:
    """Un nom propre qui contient un chiffre : un titre d'article déclaré (`NOMS_A_CHIFFRES`), ou un nom suivi d'un titre de noblesse
    numéroté (`ORDINAL_DE_TITRE`).

    Exemple : « james cecil 4th earl of salisbury » → vrai (le père, qui n'a pas d'article) ; « sir thomas lowther 2nd baronet » → vrai ;
    « 2nd duke » → faux (pas de nom avant l'ordinal) ; « 45 fathers » → vrai si le titre « 45 Fathers » a été déclaré ; « 9th » → faux.
    Avec `CORTEX_SANS_CORRECTION=chiffres` (la mesure témoin), toujours faux : la règle d'avant le 26 octobre 2026.
    """
    if _FORMES_SANS_CHIFFRE:
        return False
    return f in NOMS_A_CHIFFRES or ORDINAL_DE_TITRE.match(f) is not None


def correction_active(nom: str) -> bool:
    """Vrai sauf si `nom` est dans `CORTEX_SANS_CORRECTION` (des noms séparés par des virgules) : la mesure témoin d'une correction de
    l'ingestion, dans le même état de l'arbre (26 octobre 2026). Exemple : `CORTEX_SANS_CORRECTION=chiffres,decoupe` → 
    `correction_active("chiffres")` est faux, `correction_active("dates")` est vrai. Les noms : voir `vers_takalaya.CORRECTIONS`."""
    return nom not in os.environ.get("CORTEX_SANS_CORRECTION", "").split(",")


_FORMES_SANS_CHIFFRE = not correction_active("chiffres")


def forme_utile(f: str) -> bool:
    """Écarte les formes qui ne portent aucun savoir.

    Mesuré sur le premier graphe : 450 notions vides — dont **la chaîne vide,
    notion la plus fréquente du graphe** —, 2 950 de deux caractères ou moins et
    17 588 contenant des chiffres. Une forme à chiffre reste utile si c'est un nom
    (`est_nom_a_chiffres` : « 45 fathers », « james cecil 4th earl of salisbury »).
    """
    f = f.strip()
    if len(f) < 3:
        return False
    return not any(c.isdigit() for c in f) or est_nom_a_chiffres(f)


# --- Passe 1 : les notions ---------------------------------------------

def compter_notions(
    documents: Iterable[list[Mot]],
) -> tuple[Counter[str], Counter[str], int]:
    """Compte les notions simples et les groupes candidats.

    Les deux comptages sont séparés parce que leurs seuils le sont : un groupe
    est mécaniquement plus rare qu'un mot seul, et leur appliquer le même seuil
    ne garderait que les groupes les plus banals.
    """
    simples: Counter[str] = Counter()
    composes: Counter[str] = Counter()
    total = 0
    for mots in documents:
        n = [x for x in notions(mots) if forme_utile(x)]
        simples.update(n)
        total += len(n)
        composes.update(
            f for f in (g.forme() for g in groupes(mots)) if forme_utile(f)
        )
    return simples, composes, total


def construire_vocabulaire(
    simples: Counter[str], composes: Counter[str], total: int, reglages: Reglages3,
) -> Vocabulaire:
    """Fige les identifiants. Les notions composées entrent au même titre.

    **La grammaire propose, la récurrence dispose** (décision Q2, monde C) : les
    candidats viennent du découpage grammatical, et seuls ceux qui reviennent
    assez souvent obtiennent un nœud.
    """
    gardees = [(f, n) for f, n in simples.items() if n >= reglages.seuil_notion]
    gardees += [(f, n) for f, n in composes.items() if n >= reglages.seuil_groupe]
    gardees.sort(key=lambda paire: (-paire[1], paire[0]))
    return Vocabulaire(
        formes=[f for f, _ in gardees],
        frequences=np.array([n for _, n in gardees], dtype=np.int64),
        total_occurrences=total,
        reglages=Reglages(),
        table={},
    )


# --- Passe 2 : les triplets --------------------------------------------

class Roles:
    """Les rôles rencontrés, numérotés. Un octet suffit.

    Le rôle n'est pas un nœud (2.4.6) : c'est de la structure, pas du contenu.
    Il vit donc ici, dans une table courte, lisible et versionnable — hors de
    l'espace des notions.
    """

    def __init__(self) -> None:
        self.noms: list[str] = []
        self._index: dict[str, int] = {}

    def id(self, nom: str) -> int:
        i = self._index.get(nom)
        if i is None:
            i = len(self.noms)
            self._index[nom] = i
            self.noms.append(nom)
        return i

    def __len__(self) -> int:
        return len(self.noms)


# Nombre de rôles réservés dans l'encodage.
#
# **256 et non 64.** Mesuré sur un échantillon : la table atteint 72 rôles —
# les rôles de base, plus ceux des prépositions, plus ceux des marqueurs, plus
# une variante niée par rôle. Avec 64 réservés, les rôles 64 à 71 **écrasaient
# les rôles 0 à 7** : un `agent` devenait un `lieu`, sans qu'aucune erreur ne se
# déclenche.
#
# La clé reste très en dessous de la capacité d'un entier 64 bits :
# 300 000 × 300 000 × 256 vaut 2,3e16 contre 9,2e18 disponibles.
N_ROLES = 256


def _coder(source: np.ndarray, role: np.ndarray, cible: np.ndarray,
           taille: int, n_roles: int = N_ROLES) -> np.ndarray:
    """Un triplet en un seul entier : `(source × taille + cible) × n_roles + rôle`."""
    return (source * taille + cible) * n_roles + role


class Tranches:
    """Accumule les triplets encodés et les déverse par tranche."""

    def __init__(self, dossier: Path) -> None:
        self.dossier = dossier
        dossier.mkdir(parents=True, exist_ok=True)
        for ancien in dossier.glob("tranche_*.bin"):
            ancien.unlink()
        self._tampon: list[np.ndarray] = []
        self._en_attente = 0
        self.total = 0

    def ajouter(self, codes: np.ndarray) -> None:
        if codes.size == 0:
            return
        self._tampon.append(codes)
        self._en_attente += codes.size
        self.total += codes.size
        if self._en_attente >= TAMPON:
            self.vider()

    def vider(self) -> None:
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


def compter_triplets(
    documents: Iterable[list[Mot]], vocab: Vocabulaire, roles: Roles,
    dossier: Path,
) -> Tranches:
    """Compte les triplets dont les deux extrémités sont des notions retenues."""
    tranches = Tranches(dossier)
    taille = len(vocab)
    tampon_s, tampon_r, tampon_c = [], [], []

    composees = {f for f in vocab.formes if " " in f}
    for mots in documents:
        # Les groupes retenus deviennent un seul nœud **avant** l'extraction :
        # sinon une notion composée n'apparaît dans aucune arête (7quater.1).
        for t in triplets(fusionner_groupes(mots, composees)):
            a = vocab.id(t.source)
            b = vocab.id(t.cible)
            if a is None or b is None or a == b:
                # a == b : « cat --identite--> cat » n'apprend rien. 39 683 liens
                # réflexifs dans le premier graphe, 1,7 % du total.
                continue
            # La négation ne peut pas rester hors du graphe (3bis.4) : sans elle,
            # « les chats ne mangent pas de légumes » enregistrerait l'inverse.
            nom = f"non_{t.role}" if t.negation else t.role
            if len(roles) >= N_ROLES:
                # Garde-fou : au-delà, l'encodage collisionnerait en silence.
                raise ValueError(f"plus de {N_ROLES} rôles distincts")
            tampon_s.append(a)
            tampon_r.append(roles.id(nom))
            tampon_c.append(b)
        if len(tampon_s) >= 200_000:
            tranches.ajouter(_coder(
                np.array(tampon_s, dtype=np.int64),
                np.array(tampon_r, dtype=np.int64),
                np.array(tampon_c, dtype=np.int64), taille))
            tampon_s, tampon_r, tampon_c = [], [], []

    if tampon_s:
        tranches.ajouter(_coder(
            np.array(tampon_s, dtype=np.int64),
            np.array(tampon_r, dtype=np.int64),
            np.array(tampon_c, dtype=np.int64), taille))
    tranches.vider()
    return tranches


# --- Agrégation et poids -----------------------------------------------

def agreger(dossiers: list[Path], reglages: Reglages3) -> Iterator[tuple]:
    """Regroupe les triplets identiques et applique le seuil de comptage."""
    for t in range(N_TRANCHES):
        morceaux = [
            np.fromfile(d / f"tranche_{t:03d}.bin", dtype=np.int64)
            for d in dossiers if (d / f"tranche_{t:03d}.bin").exists()
        ]
        if not morceaux:
            continue
        brut = np.concatenate(morceaux)
        brut.sort()
        codes, comptes = np.unique(brut, return_counts=True)
        garde = comptes >= reglages.compte_min
        if garde.any():
            yield codes[garde], comptes[garde].astype(np.int64)


def calculer_poids(
    agregats: list, vocab: Vocabulaire, reglages: Reglages3, n_roles: int = N_ROLES,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Passe des comptages aux poids. Rend `debuts, cibles, roles, poids`.

    Même mesure que le graphe de paires — l'information mutuelle locale, qui
    exige d'être **à la fois distinctif et bien attesté**. C'est aussi la
    fonction de pondération de la Distributional Memory.
    """
    taille = len(vocab)
    marges = np.zeros(taille, dtype=np.int64)
    for codes, comptes in agregats:
        paire = codes // n_roles
        np.add.at(marges, (paire // taille).astype(np.int64), comptes)
        np.add.at(marges, (paire % taille).astype(np.int64), comptes)
    total = int(marges.sum())
    if total == 0:
        return (np.zeros(taille + 1, np.int64), np.zeros(0, np.int32),
                np.zeros(0, np.uint8), np.zeros(0, np.float32))

    marges_f = np.maximum(marges.astype(np.float64), 1.0)
    lissees = np.power(marges_f, reglages.alpha)
    log_z = math.log(float(lissees.sum()))
    log_m, log_l = np.log(marges_f), np.log(np.maximum(lissees, 1.0))

    s_l, c_l, r_l, p_l = [], [], [], []
    for codes, comptes in agregats:
        paire = codes // n_roles
        role = (codes % n_roles).astype(np.uint8)
        a = (paire // taille).astype(np.int32)
        b = (paire % taille).astype(np.int32)
        poids = np.log(comptes.astype(np.float64)) + log_z - log_m[a] - log_l[b]
        garde = poids > 0.0
        if not garde.any():
            continue
        retenu = poids[garde]
        if reglages.mesure == "lmi":
            retenu = retenu * comptes[garde].astype(np.float64)
        s_l.append(a[garde]); c_l.append(b[garde])
        r_l.append(role[garde]); p_l.append(retenu.astype(np.float32))

    if not s_l:
        return (np.zeros(taille + 1, np.int64), np.zeros(0, np.int32),
                np.zeros(0, np.uint8), np.zeros(0, np.float32))

    sources = np.concatenate(s_l)
    cibles = np.concatenate(c_l)
    roles = np.concatenate(r_l)
    poids = np.concatenate(p_l)
    del s_l, c_l, r_l, p_l

    ordre = np.lexsort((-poids, sources))
    sources, cibles = sources[ordre], cibles[ordre]
    roles, poids = roles[ordre], poids[ordre]

    debut_groupe = np.searchsorted(sources, sources, side="left")
    rang = np.arange(sources.size, dtype=np.int64) - debut_groupe
    garde = rang < reglages.liens_par_notion
    sources, cibles = sources[garde], cibles[garde]
    roles, poids = roles[garde], poids[garde]

    degres = np.bincount(sources, minlength=taille)
    debuts = np.zeros(taille + 1, dtype=np.int64)
    np.cumsum(degres, out=debuts[1:])
    return debuts, cibles, roles, poids


def ecrire(
    dossier: Path, vocab: Vocabulaire, roles: Roles, reglages: Reglages3,
    debuts: np.ndarray, cibles: np.ndarray, roles_a: np.ndarray, poids: np.ndarray,
) -> dict:
    """Écrit le graphe typé, sous forme compacte et sous forme lisible."""
    dossier.mkdir(parents=True, exist_ok=True)
    vocab.ecrire(dossier)
    np.savez_compressed(dossier / "graphe.npz", debuts=debuts, cibles=cibles,
                        roles=roles_a, poids=poids)
    (dossier / "roles.txt").write_text("\n".join(roles.noms), encoding="utf-8")

    degres = np.diff(debuts)
    avec = int((degres > 0).sum())
    rapport = {
        "reglages": reglages.nom(),
        "notions": len(vocab),
        "notions_reliees": avec,
        "roles": len(roles),
        "liens": int(degres.sum()),
        "degre_moyen": float(degres[degres > 0].mean()) if avec else 0.0,
    }
    (dossier / "rapport.json").write_text(
        json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")

    # Forme lisible : une notion par bloc, ses liens avec leur rôle.
    with open(dossier / "graphe.txt", "w", encoding="utf-8") as f:
        for i in range(min(len(vocab), 200_000)):
            a, b = int(debuts[i]), int(debuts[i + 1])
            if b <= a:
                continue
            f.write(f"{vocab.forme(i)}\n")
            for j in range(a, min(b, a + 30)):
                f.write(f"  --{roles.noms[int(roles_a[j])]:<14}--> "
                        f"{vocab.forme(int(cibles[j])):<24} {float(poids[j]):.1f}\n")
            f.write("\n")
    return rapport
