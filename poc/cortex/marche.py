"""Étapes 3.4 à 3.6 — l'entrée, la marche, la sortie.

C'est ce qui fait passer le graphe de « gros fichier d'associations » à
« démonstration de la thèse » : tant que rien ne le consomme, « une mémoire que
l'humain peut modifier » reste une affirmation invérifiée.

Deux politiques de parcours, celles qui ne demandent aucun entraînement
(familles 1 et 2 de 3.5.4.3 de SPEC-ARCHITECTURE.md) :

- **association** — suivre le lien le plus fort. Produit ce qui vient à l'esprit ;
  ne sait pas viser.
- **dirigée** — aller vers le voisin le plus proche d'une région cible. Produit
  une réponse ; ne sait pas divaguer.

Écrit pour que les liens typés s'ajoutent sans réécriture : un pas de marche est
déjà un objet à part entière portant un rôle, aujourd'hui vide.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .graph import Graphe
from .tokenize import mots


@dataclass(frozen=True, slots=True)
class Curseurs:
    """Les réglages qui définissent une forme d'intelligence (3.5.5).

    Ce ne sont pas des paramètres de performance : ce sont les curseurs dont la
    thèse dit qu'ils changent la **nature** de la pensée. Même graphe, même
    question, réglages différents, réponse d'une autre nature.

    Quatre des cinq de 3.5.5 sont actifs. Le cinquième — « types de liens
    suivis » — n'a rien à sélectionner tant qu'il n'existe qu'une sorte de lien.
    """

    sauts: int = 6                  # longueur du chemin
    largeur: int = 3                # voisins considérés à chaque pas
    seuil: float = 0.0              # poids minimal pour qu'un voisin compte
    arret_si_boucle: bool = True    # s'arrêter quand la marche se répète

    def nom(self) -> str:
        return f"sauts={self.sauts} largeur={self.largeur} seuil={self.seuil:g}"


PROFILS: dict[str, Curseurs] = {
    # En profondeur, peu de voisins : longues chaînes, déduction.
    # largeur 1 ne marche pas : dès que l'unique voisin est déjà visité, la
    # marche n'a plus de candidat et s'arrête au premier pas. Il faut de quoi
    # contourner, sans pour autant s'élargir.
    "deduction": Curseurs(sauts=12, largeur=3),
    # En largeur, beaucoup de voisins : associations, analogie.
    "association": Curseurs(sauts=4, largeur=8),
    # Court et focalisé : la réponse immédiate.
    "immediat": Curseurs(sauts=2, largeur=2),
    # Long et diffus : la divagation.
    "divagation": Curseurs(sauts=14, largeur=6, seuil=0.0),
}


@dataclass(slots=True)
class Pas:
    """Un pas de la marche — un nœud traversé.

    `role` est vide aujourd'hui : les liens ne sont pas typés (2.4.2). Le champ
    existe pour que l'arrivée des rôles n'oblige pas à réécrire la marche ni
    l'affichage.
    """

    notion: int
    poids: float                 # force du lien emprunté pour arriver ici
    role: str = ""               # agent, patient, instrument… — à venir
    depuis: int | None = None    # d'où l'on vient, pour les détours (2.4.4)


@dataclass(slots=True)
class Chemin:
    """Le résultat d'une marche. C'est le raisonnement lui-même, pas son résumé."""

    pas: list[Pas] = field(default_factory=list)
    depart: list[int] = field(default_factory=list)
    curseurs: Curseurs = field(default_factory=Curseurs)

    def notions(self) -> list[int]:
        return [p.notion for p in self.pas]


def entree(g: Graphe, question: str) -> list[int]:
    """Étape 3.4 — transforme une question en nœuds activés.

    La question passe **exactement par le même traitement que le corpus** —
    même découpage, même filtrage, même table de lemmatisation. Sans ça, les
    mots de la question ne retombent pas sur les nœuds du graphe.
    """
    actifs = []
    for mot in mots(question, g.vocab.reglages, g.vocab.table):
        identifiant = g.vocab.id(mot)
        if identifiant is not None and identifiant not in actifs:
            actifs.append(identifiant)
    return actifs


def _voisins(g: Graphe, notion: int, curseurs: Curseurs) -> list[tuple[int, float]]:
    cibles, poids = g.liens(notion)
    if cibles.size == 0:
        return []
    ordre = np.argsort(-poids)[:curseurs.largeur]
    return [
        (int(cibles[j]), float(poids[j]))
        for j in ordre if float(poids[j]) >= curseurs.seuil
    ]


def marcher_association(g: Graphe, depart: list[int], curseurs: Curseurs) -> Chemin:
    """Famille 1 — suivre le lien le plus fort non encore visité.

    Aucun but. Ce qui s'allume est la pensée. Sait produire l'association libre
    et l'analogie ; **ne sait pas répondre à une question précise.**
    """
    chemin = Chemin(depart=list(depart), curseurs=curseurs)
    if not depart:
        return chemin

    courant = depart[0]
    vus = set(depart)
    chemin.pas.append(Pas(notion=courant, poids=1.0))

    for _ in range(curseurs.sauts):
        candidats = [(c, p) for c, p in _voisins(g, courant, curseurs) if c not in vus]
        if not candidats:
            break
        cible, poids = candidats[0]
        chemin.pas.append(Pas(notion=cible, poids=poids, depuis=courant))
        vus.add(cible)
        courant = cible
        if curseurs.arret_si_boucle and len(vus) > curseurs.sauts * 4:
            break
    return chemin


def diffuser(
    g: Graphe, depart: list[int], curseurs: Curseurs
) -> list[tuple[int, float]]:
    """Régime de diffusion (3.5.4.1) — sans cible, ce qui s'allume est la pensée.

    On active les nœuds d'entrée, l'activation se propage par les liens, et on
    rend ce qui reste allumé. Personne ne vise rien.

    **C'est ce que la marche en chaîne ne sait pas faire.** Une chaîne suit
    toujours le lien le plus fort, donc le curseur `largeur` n'y change rien :
    seul le premier voisin est jamais emprunté. La diffusion, elle, emprunte les
    `largeur` premiers à chaque pas — le curseur devient réel, et c'est lui qui
    fait la différence entre une pensée focalisée et une pensée diffuse.

    Référence : propagation d'activation, Collins & Loftus (1975).
    """
    activation: dict[int, float] = {n: 1.0 for n in depart}
    for _ in range(curseurs.sauts):
        apport: dict[int, float] = {}
        for notion, force in activation.items():
            voisins = _voisins(g, notion, curseurs)
            total = sum(p for _, p in voisins) or 1.0
            for cible, poids in voisins:
                # L'activation se divise entre les voisins : une notion très
                # connectée n'irrigue pas plus fort, elle irrigue plus large.
                apport[cible] = apport.get(cible, 0.0) + force * (poids / total)
        if not apport:
            break
        for cible, gagne in apport.items():
            if gagne >= curseurs.seuil:
                activation[cible] = activation.get(cible, 0.0) + gagne

    depart_set = set(depart)
    allumes = [(n, f) for n, f in activation.items() if n not in depart_set]
    allumes.sort(key=lambda nf: -nf[1])
    return allumes


def _proximite(g: Graphe, notion: int, region: set[int]) -> float:
    """Proximité d'une notion à une région cible, calculée sur les listes de liens.

    Deux notions sont proches si elles pointent vers les mêmes voisins. Le calcul
    se fait **directement sur le format de stockage** (2.2.4), sans conversion :
    on somme les poids des liens partagés avec la région.
    """
    cibles, poids = g.liens(notion)
    if cibles.size == 0:
        return 0.0
    partages = np.isin(cibles, list(region))
    return float(poids[partages].sum())


def marcher_dirige(
    g: Graphe, depart: list[int], cible: list[int], curseurs: Curseurs
) -> Chemin:
    """Famille 2 — à chaque pas, aller vers le voisin le plus proche de la cible.

    La cible n'est pas un nœud connu — c'est une **région** de l'espace, définie
    par les notions de la question (3.5.4.2). Aucun entraînement.
    """
    chemin = Chemin(depart=list(depart), curseurs=curseurs)
    if not depart:
        return chemin

    region: set[int] = set()
    for notion in cible:
        voisins, _ = g.liens(notion)
        region.update(int(v) for v in voisins)
        region.add(notion)

    courant = depart[0]
    vus = set(depart)
    chemin.pas.append(Pas(notion=courant, poids=1.0))

    for _ in range(curseurs.sauts):
        candidats = [(c, p) for c, p in _voisins(g, courant, curseurs) if c not in vus]
        if not candidats:
            break
        # Le poids du lien compte, mais la proximité à la cible décide.
        meilleur = max(candidats, key=lambda cp: _proximite(g, cp[0], region) * cp[1])
        chemin.pas.append(Pas(notion=meilleur[0], poids=meilleur[1], depuis=courant))
        vus.add(meilleur[0])
        courant = meilleur[0]
    return chemin


def rendre(g: Graphe, chemin: Chemin) -> str:
    """Étape 3.6 — afficher le chemin parcouru.

    **Cette ligne est le raisonnement**, pas un résumé de celui-ci. Différence
    avec la chaîne de pensée d'un LLM, qui est du texte généré dont rien ne
    garantit qu'il corresponde au calcul réel (3.5.6.2).
    """
    if not chemin.pas:
        return "(aucune notion de la question n'existe dans le graphe)"
    morceaux = [g.vocab.forme(chemin.pas[0].notion)]
    for pas in chemin.pas[1:]:
        fleche = f" ──{pas.role}──▶ " if pas.role else " ──▶ "
        morceaux.append(f"{fleche}{g.vocab.forme(pas.notion)} ({pas.poids:,.0f})")
    return "".join(morceaux)
