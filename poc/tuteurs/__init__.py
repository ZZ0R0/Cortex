"""Les tuteurs de Cortex (docs/PLAN-TUTEUR.md).

Un tuteur, à un pas du travail (écrire du code, lire ou écrire du texte, réfléchir), rend une liste FERMÉE d'options, chacune avec un
score ; le réseau choisit dans la liste ; une vérification confirme. Exemple : après `m = re.match(...)`, le tuteur des successions rend
[Option("group", 0.88, "comptes"), Option("groups", 0.07, "comptes"), …].

Un tuteur se juge sans réseau par deux nombres, mesurés sur des exemples tenus à part :
- la couverture à k : part des exemples où l'option attendue est dans les k premières de la liste ;
- la taille de la liste offerte.

Ce module ne porte que l'interface commune ; chaque groupe de tuteurs vit dans son propre fichier (`poc/tuteurs/<groupe>.py`).
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Sequence

RACINE_POC = Path(__file__).resolve().parent.parent
DOSSIER_MESURES = RACINE_POC / "data" / "mesures" / "tuteurs"
SOURCES = ("schéma", "types", "comptes", "historique", "exécution", "état")


@dataclass(frozen=True)
class Option:
    """Une option offerte au réseau.

    À quoi ça sert : l'unité de la liste qu'un tuteur rend.
    Exemple : Option(valeur="group", score=0.88, source="comptes").
    Ce qu'elle fait : porte ce que le réseau désignerait (un id de nœud, un texte, une action), un score (plus haut = plus probable) et la
    source du score (une des SOURCES).
    """

    valeur: object
    score: float
    source: str


@dataclass
class Exemple:
    """Un pas tenu à part pour mesurer un tuteur.

    À quoi ça sert : ce que le banc rejoue.
    Exemple : Exemple(contexte={"producteur": "re.match"}, attendu="group", provenance="CommitPackFT dev, fichier x.py, ligne 12").
    Ce qu'elle fait : le contexte est ce que le tuteur reçoit ; `attendu` est la bonne option (comparée par `egal`, l'égalité par défaut).
    """

    contexte: object
    attendu: object
    provenance: str = ""


def couverture(
    tuteur: Callable[[object], Sequence[Option]],
    exemples: Iterable[Exemple],
    ks: Sequence[int] = (1, 5, 20),
    egal: Callable[[object, object], bool] | None = None,
) -> dict:
    """Mesure un tuteur sans réseau.

    À quoi ça sert : le banc des tuteurs (PLAN-TUTEUR §6).
    Exemple : couverture(tuteur_successions, exemples) → {"exemples": 1000, "couverture": {"1": 0.61, "5": 0.88, "20": 0.95},
    "taille_liste": {"médiane": 6, "moyenne": 9.3, "p95": 31}, "liste_vide": 0.02}.
    Ce qu'elle fait : appelle le tuteur sur chaque contexte, trie les options par score décroissant, cherche le rang de l'attendu.
    """
    egal = egal or (lambda a, b: a == b)
    n = 0
    trouves = {k: 0 for k in ks}
    tailles: list[int] = []
    vides = 0
    rangs: list[int] = []
    for ex in exemples:
        n += 1
        options = sorted(tuteur(ex.contexte), key=lambda o: -o.score)
        tailles.append(len(options))
        if not options:
            vides += 1
        rang = next((i for i, o in enumerate(options) if egal(o.valeur, ex.attendu)), None)
        if rang is not None:
            rangs.append(rang + 1)
            for k in ks:
                if rang < k:
                    trouves[k] += 1
    def q(v, p):
        return sorted(v)[min(len(v) - 1, int(p * len(v)))] if v else 0
    return {
        "exemples": n,
        "couverture": {str(k): (trouves[k] / n if n else 0.0) for k in ks},
        "présent dans la liste": (len(rangs) / n if n else 0.0),
        "taille_liste": {
            "médiane": statistics.median(tailles) if tailles else 0,
            "moyenne": statistics.fmean(tailles) if tailles else 0,
            "p95": q(tailles, 0.95),
        },
        "liste_vide": (vides / n if n else 0.0),
    }


def ecrire_mesure(partie: str, numero: int, nom: str, mesure: dict, details: dict | None = None) -> Path:
    """Écrit la mesure d'un tuteur au format commun.

    À quoi ça sert : l'assistant agrège toutes les mesures du banc depuis un seul dossier.
    Exemple : ecrire_mesure("code", 23, "garde avant usage", couverture(...), {"jeu": "CommitPackFT dev"})
    → poc/data/mesures/tuteurs/code-23.json.
    Ce qu'elle fait : écrit {partie, numéro, nom, mesure, détails} en JSON, un fichier par tuteur.
    """
    assert partie in ("code", "texte", "réflexion"), partie
    DOSSIER_MESURES.mkdir(parents=True, exist_ok=True)
    chemin = DOSSIER_MESURES / f"{partie}-{numero}.json"
    chemin.write_text(json.dumps({"partie": partie, "numéro": numero, "nom": nom, "mesure": mesure, "détails": details or {}},
                                 ensure_ascii=False, indent=1))
    return chemin
