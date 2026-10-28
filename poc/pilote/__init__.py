"""Le pilote : le prototype du plan 4 de `docs/PLAN-REFLEXION.md` (§7, §9) — un modèle fait pour takalaya.

Un nœud est un pointeur (un vecteur calculé depuis takalaya, jamais des chiffres recopiés) ; takalaya dit à chaque pas quelles actions sont
permises (le masque) ; un seul réseau, trois sorties (la sorte d'action, le pointeur, le texte de la phrase finale).

- `etat.py` : l'état présenté au réseau et les actions permises, calculées sur la base ;
- `demonstrations.py` : les trajectoires de référence converties en suites d'actions pointées, et la couverture du masque ;
- `modele.py` : le réseau ;
- `entrainer.py` : l'imitation ;
- `pilote.py` : la boucle d'inférence (même interface que `intellect.interaction_modele.Interacteur`, pour le juge commun) ;
- `mesurer.py` : les mesures, avec le juge de `mesures/interaction_mesurer.py`.
"""
