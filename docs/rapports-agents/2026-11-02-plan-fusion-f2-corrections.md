# PLAN-FUSION F2, les corrections — la boucle de contrôle du pilote à graphe (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre à 08 h 55 par le coordinateur. Périmètre : `poc/pilote/*.py`, `poc/tests/test_pilote_*.py`, ce rapport,
`docs/PLAN-FUSION.md` §4, `docs/PLAN-REFLEXION.md`. Rien dans `takalaya/`, `poc/reflexion/`, `poc/trous/`, `poc/connaissance/`, le `.venv`,
`poc/data/takalaya/`. Ressources : `poc/lancer.sh`, 8 ouvriers au plus ; machine libre au départ (charge 0,1, 49 Go disponibles, carte 249 Mio).

**De quoi on parle.** Le pilote à graphe (PLAN-FUSION F2, `poc/pilote/code_graphe.py`) est le pilote sur le code dont l'état, à chaque pas,
est un CALQUE DE TRAVAIL : les nœuds de takalaya que la fenêtre montre plus leurs voisins (parent, parties, fichier, appelants), reliés
par les arêtes réelles de takalaya (`corps#3`, `dans`, `appelle`…) et par les arêtes de la tâche (but → cible, retour → nœud nommé) ;
un réseau de propagation (3 tours, attention par rôle d'arête) encode ce calque, puis le décodeur de P1 choisit l'action. Sur les vrais
commits, il ne fait pas mieux que le pilote à traits (0 pytest / 84, 0 arbre identique / 100 sur Cortex) et il se conduit MOINS bien
(rapport `2026-11-02-plan-fusion-f2-commits.md` § « Où ça casse ») : des boucles d'actions, la valeur recopiée est celle déjà en place,
des actions hors de la sous-tâche que le masque offre, le mauvais frère lu. Ce chantier corrige la BOUCLE DE CONTRÔLE (l'état, le masque, les
candidats), pas le réseau, et mesure après chaque correction.

## 0. Chiffres bruts

(remplis au fil de l'eau ; les sections 1 à 6 expliquent chaque chiffre)

## 1. Les cinq corrections, une par une (cas concret avant / après)

## 2. Les mesures

## 3. Le coût du pas (D150 `node_lines`)

## 4. Le journal du travail

- 08 h 55 — lecture des rapports F2 / F3 / takalaya D150–D154 et du code (`code_graphe.py`, `code_etat.py` : `Constructeur`, `code_boucle.py`,
  `code_demonstrations.py`, `code_commits_*.py`, `code_entrainer.py`). Tests de départ `-k "pilote or reflexion"` : 82 verts, 11 sautés (38 s).
  Constat sur les mesures d'entraînement (`data/mesures/pilote.*.entrainement.json`) : tout entraînement sur le jeu v2 ou v3 a passé
  `--familles` explicitement (six ou sept familles) ; les seuls sans `--familles` sont ceux du jeu v1 (`code-02m`… : 41 827 pas), dont les trois
  familles SONT tout le jeu v1 — le défaut n'a faussé aucune mesure, il a seulement fait perdre un lancement à F2 (§3.5 de son rapport).

## 5. Ce qui n'a pas été fait

## 6. Ce qu'il faut à takalaya

## 7. Commits (dépôt Cortex)
