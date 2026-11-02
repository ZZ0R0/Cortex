# PLAN-FUSION F2, la fin — le pilote à graphe sur les vrais commits et la courbe k (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre à 01 h 28 par le coordinateur, après le redémarrage de la machine. Reprend le §4 point 0 du rapport
`2026-11-01-plan-fusion-f0-f2-propagation.md`. Périmètre : `poc/pilote/*.py`, `poc/tests/test_pilote_*.py` ; rien dans `poc/reflexion/`,
`poc/trous/`, `poc/connaissance/`, `takalaya/` (d'autres agents y travaillent : F3, F4). Ressources : 6 ouvriers au plus, `poc/lancer.sh`.

**De quoi on parle.** Le pilote à graphe (F2, `poc/pilote/code_graphe.py`) est le pilote sur le code dont l'état n'est plus une liste de
lignes à traits écrits à la main, mais un CALQUE DE TRAVAIL : les nœuds de takalaya que la fenêtre montre plus leurs voisins réels (parent,
parties, fichier, appelants), reliés par les arêtes de takalaya, encodés par 3 tours de propagation (chaque nœud reçoit les messages de ses
voisins, pondérés par le rôle de l'arête). Sur les 367 tâches fabriquées il fait 321 / 367 à 2,18 M (référence à traits : 320). Ici on le
mesure là où le pilote à traits échoue : les VRAIS COMMITS (100 commits de Cortex, 50 dev + 50 test, 42 avec tests ; CommitPackFT dev 544 /
test 1 384 fichiers de ≤ 40 opérations), même juge que P1 (`2026-11-01-plan-intelligence-p1-generation-typee.md` §1.4) : pytest vert, arbre
`ast` identique non trivial (l'arbre d'avant n'était pas déjà celui d'après), faible (le fichier diffère et compile), bon endroit (une portée
que la référence touche), pas par fichier, ms par pas, actions hors du masque.

## 0. Chiffres bruts

(à remplir au fil du travail)

## 1. Les démonstrations des commits en graphe

**Ce que c'est.** Une démonstration est une trajectoire du solveur (le programme écrit à la main qui connaît les opérations de référence du
commit) rejouée pas à pas, chaque pas relu par le constructeur typé (P1) ; le pilote apprend à imiter ces pas. En graphe, le pas garde les
mêmes actions et les mêmes candidats ; ce qui change est l'ÉTAT écrit à côté : au lieu de la liste de lignes à traits, le calque de travail
(`EtatDemandeGraphe` : les nœuds de la fenêtre, leurs voisins lus dans takalaya, les arêtes avec leur rôle et leur rang, plus les faits de la
demande — le message du commit, ses mots).

**Résultat** (`data/jeux/pilote/commits-graphe/`, 6 ouvriers, 209 s dont 9 de préparation ; `--limite-train 6000`, comme P1) : 7 928 tâches
(6 000 train + 544 dev + 1 384 test fichiers de ≤ 40 opérations), **212 368 pas, 5 557 exclus, solveur à l'arbre d'après 7 918 / 7 928 —
exactement les comptes des démonstrations typées de P1** (`commits-typee`) ; voies des valeurs identiques (pointée 67 179, pointée typée 4 833,
éditée 1 588, texte 10 583, prose 1 222) ; pas par côté train 160 806 / dev 14 772 / test 36 790 ; 0 exception. Vocabulaire 2 320 symboles
(base : `code-v2-graphe`, 1 457, étendu des mots du message et des constantes du train). Le jeu pèse 3,7 Go (`train.pkl` 2,85 Go : les arêtes
de chaque pas) contre 2,3 Go pour le typé.

## 2. L'imitation

**Ce que c'est.** « Imitation » = le pilote est entraîné à reproduire les actions des démonstrations ; la mesure est faite sur le dev de
CommitPackFT en « forcé » (à chaque pas, l'état est celui de la démonstration, quoi que le pilote ait choisi avant) : une action est juste si
toutes ses décisions (la sorte, puis chaque champ : type, nœud, rang, valeur, morceau de texte…) sont celles du solveur. 14 415 actions,
67 967 décisions ; 6 époques, graine 0, `--part-carte 0.3`, lot 128 ; même recette que P1 (`2026-11-01-plan-intelligence-p1-generation-typee.md`
§1.3).

| imitation sur le dev de CommitPackFT | 0,45 M typé (P1) | **g04m graphe 0,53 M** | 2,2 M typé (P1) | **g2m graphe 2,29 M** |
|---|---|---|---|---|
| actions entièrement justes | 55,0 % | **57,3 %** (8 259 / 14 415) | 59,9 % | (en cours) |
| décisions justes | 78,8 % | **79,7 %** | 81,6 % | |
| sorte d'action | 81,9 % | **82,4 %** | 83,9 % | |
| type d'un `créer` | 53,0 % | **55,7 %** (1 630 / 2 927) | 60,2 % | |
| valeur `nom` d'un nœud créé (`attr:nom`) | 41,0 % (1 423) | **43,0 %** | 45,4 % | |
| valeur `texte` d'un littéral (`attr:texte`) | 63,0 % (728) | 63,2 % | 64,7 % | |
| morceau d'un texte libre (`mot:texte`) | 26,4 % (6 254) | 25,9 % | 34,7 % | |
| morceau de prose (`mot:prose`) | 13,4 % (679) | 12,2 % | 19,9 % | |
| source d'une édition (`mot:éditer`) | 36,8 % (133) | 36,1 % | 48,1 % | |
| coupe d'une édition (`mot:coupe`) | 27,1 % (133) | 28,6 % | 29,3 % | |
| temps d'entraînement (carte partagée) | 632 s | 534 s (62 à 107 s par époque) | 671 s | |

Lecture du `g04m` : les décisions de STRUCTURE (quelle sorte, quel type, quel nom pointer) gagnent 1 à 3 points sans aucun trait écrit à la
main — c'est ce que les arêtes apportent ; les décisions de TEXTE LIBRE (assembler lettre à lettre un nom ou une chaîne qui n'existe nulle
part : `mot:texte`, `mot:prose`) ne bougent pas (25,9 contre 26,4 %) : le calque de travail ne contient pas ce qui n'est pas encore écrit.
Les paramètres : 534 480 (0,45 M de P1 : 453 792 ; le vocabulaire des commits a 2 320 symboles contre 1 457, et 129 rôles d'arête).

## 3. Les boucles fermées sur les vrais commits

## 4. La courbe k en boucle fermée

## 5. Trois trajectoires de commits réels, lues

## 6. Le journal du travail

- 01 h 28 — lecture du rapport F0 + F2 (§2, §4), de P1 §1.4, du protocole des commits. Machine au repos (charge 0,2 ; 39 Go libres ; carte
  246 Mio). Premier lancement des démonstrations sans `--limite-train` : 28 078 tâches (tout le train de CommitPackFT) au lieu des 7 928 de
  P1 (6 000 fichiers de train, un sur cinq) — arrêté après 20 s, relancé avec `--limite-train 6000` à 01 h 33 : même jeu que P1.
- 01 h 34 — démonstrations faites (209 s) : 212 368 pas, 5 557 exclus, comptes identiques aux typées. Entraînement `g04m` (carte) et boucle
  k = 1 (5 ouvriers) lancés ensemble ; 01 h 38 : `g2m` lancé aussi (carte à 1,4 Go, 25 Go de mémoire libres).
- 01 h 43 — `g04m` fini : 57,3 % d'actions justes (P1 0,45 M typé : 55,0). Tests `-k pilote` : 50 verts. Le dépôt porte des modifications
  non commises de F3 / F4 (`code_graphe.py` : un trait `erreurs` en ajout ; `code_demonstrations.py`, `code_etat.py`…) : sans effet sur mes
  modèles (trait `graphe,typee`), non commises par moi.

## 7. Ce qui reste

## 8. Ce qu'il faut à takalaya

## 9. Commits (dépôt Cortex)
