# PLAN-FUSION F4 — le choix de la copie appris sur les trous, avec le pilote à graphe (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre 2026 à 01 h 25 par le coordinateur. Périmètre : `poc/pilote/code_trous*.py` (neufs), `poc/tests/test_pilote_code_trous.py` ;
rien dans `takalaya/`, `poc/reflexion/`, les bases `code-*.rkyv` ; `poc/trous/`, `poc/connaissance/`, `poc/pilote/code_graphe.py` lus seulement.

**De quoi on parle.** Un **trou** (P3, `poc/trous/`) est une fonction du corpus dont on a retiré un sous-arbre (un appel, une condition, un
argument… 1 à 12 nœuds) ; la tâche est de le recréer. Le **pilote à graphe** (F2, `poc/pilote/code_graphe.py`) est un petit réseau qui lit un
calque de travail — des nœuds de takalaya reliés par leurs arêtes réelles — par propagation (3 tours d'attention par rôle d'arête), puis
décide en POINTANT un candidat. **F4** pose chaque trou comme une tâche de ce pilote, en ajoutant au calque les **candidats de copie** : des
sous-arbres déjà écrits, de même forme que le squelette à remplir, trouvés dans le fichier, le dépôt ou le corpus (`formes_proches` de P2),
et mesure si le réseau apprend à choisir le bon — contre la borne de P3 (94,8 % des trous reconstructibles sans lettre libre, 89,9 % en copie
ancrée, 62,1 % sans copie) et deux témoins.

## 0. Chiffres bruts

(à remplir au fil du travail)

## Journal

- 01 h 25 — lecture du contexte (PLAN-FUSION, rapports P3 et F2, `trous/jeu.py`, `code_graphe.py`, `recherche.py`). Machine libre (charge 0,15,
  39 Go libres, carte 246 Mo occupés).
