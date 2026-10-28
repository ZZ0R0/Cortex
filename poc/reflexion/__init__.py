"""La réflexion récursive dans takalaya, appliquée au code : l'ENVIRONNEMENT du plan 3 (`docs/PLAN-REFLEXION.md` §6, §10) et ses données.

Une tâche est un calque de takalaya V3 (`tâche:N`, schéma `schéma:réflexion`) ; son but est un fait de ce calque ; chaque sous-problème est
un sous-calque (`sous-tâche:k`) ; les essais sont les étapes d'une version posée sur le calque du code visé ; chaque retour (règle violée,
rendu, compilation, contrôle de la tâche, tests) est un fait écrit dans la version de la tâche, avec sa provenance (pas, étape, version du
code, empreinte des textes rendus). Le pilote (plan 4) voit une fenêtre bornée et choisit une action dans une liste fermée, parmi celles
que le masque permet.

- `monde.py` : l'instantané de `poc/` (une copie à nous, à un commit fixé), sa base V3, l'index des parents ;
- `environnement.py` : le journal (le calque de la tâche et sa version), les actions, le masque, la fenêtre, le coût de chaque pas ;
- `fenetre.py` : la vue d'un nœud avec son chemin de calque, la fenêtre et sa taille en jetons ;
- `controles.py` : les contrôles de chaque sorte de but (lus sur le texte que takalaya rend), la compilation, pytest ;
- `taches.py` : les tâches fabriquées sur le code réel et les tâches tirées des commits ;
- `solveurs.py` : les solveurs écrits à la main (la référence, qui produit les trajectoires de démonstration) ;
- `jeu.py` : tout lancer, mesurer, écrire `data/jeux/reflexion/`.
"""
