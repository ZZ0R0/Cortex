#!/usr/bin/env python3
"""Étapes 3.4 à 3.7 — poser une question au graphe, et l'éditer.

    ./penser.py "what is water made of"
    ./penser.py "water" --profil association
    ./penser.py --lire guitar
    ./penser.py --modifier water salt 0
    ./penser.py --demo "water"

Les quatre démonstrations de 1.3 de SPEC-POC.md :

1. le graphe est lisible                → --lire
2. on modifie, la sortie change         → --demo
3. le chemin parcouru est le raisonnement → sortie normale
4. les curseurs changent la pensée      → --profil
"""

from __future__ import annotations

import argparse
from pathlib import Path

from cortex import marche
from cortex.graph import Graphe

DEFAUT = "data/takalaya/simple.rkyv"   # la base takalaya ; un dossier graphe.npz du POC d'origine marche aussi


def afficher_lecture(g: Graphe, forme: str, limite: int) -> None:
    """Démonstration 1 — un humain lit une notion sans outil d'interprétation."""
    liens = g.lire(forme, limite=limite)
    if not liens:
        print(f"\n  « {forme} » n'est pas une notion du graphe.\n")
        return
    identifiant = g.vocab.id(forme)
    print(f"\n  {forme}   ({g.vocab.frequence(identifiant):,} occurrences, "
          f"rang {identifiant:,})\n")
    for cible, poids in liens:
        print(f"    {cible:<24} {poids:>12,.0f}")
    print()


def marcher(g: Graphe, question: str, profil: str) -> None:
    """Démonstrations 3 et 4 — le chemin est le raisonnement, les curseurs le changent."""
    curseurs = marche.PROFILS[profil]
    depart = marche.entree(g, question)
    if not depart:
        print(f"\n  Aucun mot de « {question} » n'existe dans le graphe.\n")
        return

    noms = " ".join(g.vocab.forme(i) for i in depart)
    print(f"\n  question   {question}")
    print(f"  notions    {noms}")
    print(f"  profil     {profil} — {curseurs.nom()}\n")

    if len(depart) >= 2:
        chemin = marche.marcher_dirige(g, depart, depart[1:], curseurs)
        print(f"  dirigé       {marche.rendre(g, chemin)}")
    chemin = marche.marcher_association(g, depart, curseurs)
    print(f"  association  {marche.rendre(g, chemin)}\n")


def comparer_profils(g: Graphe, question: str) -> None:
    """Démonstration 4 — même graphe, même question, quatre formes de pensée.

    Les deux régimes de 3.5.4.1 sont montrés côte à côte, parce qu'ils ne
    produisent pas le même genre d'objet : la diffusion rend **ce qui s'allume**,
    la chaîne rend **un chemin**.
    """
    depart = marche.entree(g, question)
    if not depart:
        print(f"\n  Aucun mot de « {question} » n'existe dans le graphe.\n")
        return
    print(f"\n  « {question} » — même graphe, quatre réglages\n")
    print("  RÉGIME DE DIFFUSION — ce qui s'allume, sans viser\n")
    for nom, curseurs in marche.PROFILS.items():
        allumes = marche.diffuser(g, depart, curseurs)[:8]
        rendu = "  ".join(g.vocab.forme(n) for n, _ in allumes)
        print(f"  {nom:<12} {curseurs.nom():<34} {rendu}")
    print("\n  RÉGIME DE CHAÎNE — le chemin parcouru\n")
    for nom, curseurs in marche.PROFILS.items():
        chemin = marche.marcher_association(g, depart, curseurs)
        print(f"  {nom:<12} {marche.rendre(g, chemin)}")
    print()


def demonstration(g: Graphe, question: str, dossier: Path) -> None:
    """Démonstration 2 — la seule qu'aucun LLM ne peut faire.

    On pose une question, on note le chemin. On ouvre le graphe, on change **un
    nombre**. On repose la même question. Le chemin est différent.

    Chez un LLM, la connaissance est répartie dans des milliards de poids : aucune
    modification ciblée n'est possible sans réentraînement.
    """
    depart = marche.entree(g, question)
    if not depart:
        print(f"\n  Aucun mot de « {question} » n'existe dans le graphe.\n")
        return
    curseurs = marche.PROFILS["association"]

    avant = marche.marcher_association(g, depart, curseurs)
    print(f"\n  [1] question « {question} »")
    print(f"      {marche.rendre(g, avant)}")

    if len(avant.pas) < 2:
        print("\n      chemin trop court pour la démonstration\n")
        return
    source = g.vocab.forme(avant.pas[0].notion)
    cible = g.vocab.forme(avant.pas[1].notion)
    ancien = dict(g.lire(source, limite=200)).get(cible, 0.0)

    print(f"\n  [2] on ouvre la notion « {source} » et on met "
          f"son lien vers « {cible} » à zéro")
    print(f"      (il valait {ancien:,.0f})")
    g.modifier(source, cible, 0.0)

    apres = marche.marcher_association(g, depart, curseurs)
    print(f"\n  [3] même question, sans rien réentraîner")
    print(f"      {marche.rendre(g, apres)}")

    change = avant.notions() != apres.notions()
    print(f"\n  [4] le chemin a changé : {'OUI' if change else 'non'}")
    print("      Aucun LLM ne peut faire ça : sa connaissance est répartie dans")
    print("      des milliards de poids, aucune modification ciblée n'est possible.\n")

    g.modifier(source, cible, ancien)      # on laisse le graphe intact


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("question", nargs="?", default=None)
    p.add_argument("--graphe", default=DEFAUT)
    p.add_argument("--profil", choices=list(marche.PROFILS), default="association")
    p.add_argument("--lire", metavar="NOTION", help="afficher les liens d'une notion")
    p.add_argument("--limite", type=int, default=20)
    p.add_argument("--modifier", nargs=3, metavar=("NOTION", "CIBLE", "POIDS"),
                   help="changer le poids d'un lien, définitivement")
    p.add_argument("--profils", action="store_true",
                   help="comparer les quatre formes d'intelligence")
    p.add_argument("--demo", action="store_true",
                   help="démonstration : on modifie, la sortie change")
    args = p.parse_args()

    dossier = Path(args.graphe)
    if dossier.suffix == ".rkyv" or (dossier / "base.rkyv").exists():
        # la bascule (takalaya, étape 10 pas 4) : la même démonstration, servie par la base takalaya
        from cortex.graph_takalaya import GrapheTakalaya
        g = GrapheTakalaya.lire_dossier(dossier)
    else:
        g = Graphe.lire_dossier(dossier)

    if args.lire:
        afficher_lecture(g, args.lire, args.limite)
    elif args.modifier:
        source, cible, poids = args.modifier
        if g.modifier(source, cible, float(poids)):
            g.ecrire(dossier)
            print(f"\n  {source} ─▶ {cible} vaut maintenant {float(poids):,.0f}\n")
        else:
            print(f"\n  aucun lien de « {source} » vers « {cible} »\n")
    elif args.question and args.demo:
        demonstration(g, args.question, dossier)
    elif args.question and args.profils:
        comparer_profils(g, args.question)
    elif args.question:
        marcher(g, args.question, args.profil)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
