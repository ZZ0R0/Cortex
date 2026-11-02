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
| actions entièrement justes | 55,0 % | **57,3 %** (8 259 / 14 415) | 59,9 % | **62,4 %** (8 993 / 14 415) |
| décisions justes | 78,8 % | **79,7 %** | 81,6 % | **82,4 %** |
| sorte d'action | 81,9 % | **82,4 %** | 83,9 % | **84,5 %** |
| type d'un `créer` | 53,0 % | **55,7 %** (1 630 / 2 927) | 60,2 % | 60,8 % |
| valeur `nom` d'un nœud créé (`attr:nom`) | 41,0 % (1 423) | **43,0 %** | 45,4 % | 45,7 % |
| valeur `texte` d'un littéral (`attr:texte`) | 63,0 % (728) | 63,2 % | 64,7 % | 64,7 % |
| morceau d'un texte libre (`mot:texte`) | 26,4 % (6 254) | 25,9 % | 34,7 % | 34,9 % |
| morceau de prose (`mot:prose`) | 13,4 % (679) | 12,2 % | 19,9 % | 20,8 % |
| source d'une édition (`mot:éditer`) | 36,8 % (133) | 36,1 % | 48,1 % | 51,1 % |
| coupe d'une édition (`mot:coupe`) | 27,1 % (133) | 28,6 % | 29,3 % | 28,6 % |
| temps d'entraînement (carte partagée) | 632 s | 534 s (62 à 107 s par époque) | 671 s | 604 s (77 à 119 s) |

Lecture du `g04m` : les décisions de STRUCTURE (quelle sorte, quel type, quel nom pointer) gagnent 1 à 3 points sans aucun trait écrit à la
main — c'est ce que les arêtes apportent ; les décisions de TEXTE LIBRE (assembler lettre à lettre un nom ou une chaîne qui n'existe nulle
part : `mot:texte`, `mot:prose`) ne bougent pas (25,9 contre 26,4 %) : le calque de travail ne contient pas ce qui n'est pas encore écrit.
Les paramètres : 534 480 (0,45 M de P1 : 453 792 ; le vocabulaire des commits a 2 320 symboles contre 1 457, et 129 rôles d'arête) ; `g2m`
2 294 016 (2,2 M de P1 : 2 352 512). Le `g2m` gagne 2,5 points d'actions justes sur le 2,2 M typé, et là aussi surtout sur la structure
(sorte +0,6, type +0,6, édition +3) ; le texte libre est au même niveau (34,9 contre 34,7 %). La courbe du `g2m` montait encore à l'époque 6
(61,3 → 62,2 → 62,4) : 6 époques est la recette de P1, gardée pour comparer.

## 3. Les boucles fermées sur les vrais commits

**Ce que c'est.** En boucle fermée, le pilote agit seul : il lit le message du commit et le fichier d'avant (chargé dans takalaya), choisit ses
actions pas à pas dans l'environnement de la réflexion (contrôle neutre : seule la compilation du fichier est vérifiée), et s'arrête quand il
rend « fait » ou après 300 s. Le juge (`code_commits.py`, celui du témoin et de P1) compare alors le fichier rendu au texte d'après :
- **pytest vert** : les tests du commit (Cortex seulement, 42 commits en ont par côté) passent sur le dépôt où le pilote a écrit ses fichiers ;
- **arbre identique** : l'arbre `ast` du fichier rendu est celui du texte d'après ; **non trivial** = et l'arbre d'avant n'était pas déjà celui
  d'après (un commit de commentaires, que « ne rien changer » réussit, ne compte pas : 18 / 665 fichiers de CommitPackFT dev et 55 / 1 755 de
  test sont triviaux au total ; 4 et 9 parmi les 544 / 1 384 de ≤ 40 opérations jugés ici) ;
- **faible** : le fichier rendu diffère de l'avant ET compile ;
- **bon endroit** : une portée (fonction, classe, fichier) où le pilote a écrit est une portée que la référence touche ; **bonne fonction** : les
  lignes changées par le pilote tombent dans une unité (fonction / classe) que la référence change aussi ;
- **pas par fichier** (médiane), **ms par pas** (médiane, hors `lancer_tests`), **hors du masque** (une action que takalaya n'offrait pas : doit
  être 0), **refusées** (une action du masque que l'environnement a rejetée).

### 3.1 — Cortex, 100 commits (dev 50 / 172 fichiers, test 50 / 159), `g04m` graphe 0,53 M contre P1

Conditions : 5 ouvriers, machine à charge 13 à 19 (F3 et F4 en parallèle), 300 s au plus par fichier, délai de l'ouvrier 900 s ; 1 889 s en tout
(P1 : 137 s à 8 ouvriers sur machine libre). `data/mesures/pilote.commits-cortex.commits-graphe-g04m.dev-test.json`.

| Cortex | 0,45 M typé (P1) dev | **g04m graphe** dev | 2,2 M typé (P1) dev | 0,45 M typé test | **g04m graphe** test | 2,2 M typé test |
|---|---|---|---|---|---|---|
| pytest verts / lancés | 0 / 42 | **0 / 42** | 0 / 42 | 0 / 42 | **0 / 42** | 0 / 42 |
| commits à arbre identique | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 |
| fichiers à arbre identique · non triviaux | 0 · 0 | 0 · 0 | 0 · 0 | 1 · 0 | 2 · 0 | 0 · 0 |
| faible (diffère et compile) | 147 (85,5 %) | **108 (62,8 %)** | 153 (89,0 %) | 129 (81,1 %) | **105 (66,0 %)** | 144 (90,6 %) |
| bon endroit | 152 (88,4 %) | **112 (65,1 %)** | 161 (93,6 %) | 143 (89,9 %) | **110 (69,2 %)** | 150 (94,3 %) |
| bonne fonction | 90 (52,3 %) | 65 (37,8 %) | 116 (67,4 %) | 80 (50,3 %) | 68 (42,8 %) | 99 (62,3 %) |
| bon fichier / bonne fonction sur tous | 40 / 11 | 19 / 7 | 45 / 13 | 38 / 8 | 24 / 6 | 48 / 12 |
| hors du masque / refusées | 0 / 1 | **0 / 151** | 0 / 0 | 0 / 0 | **0 / 108** | 0 / 0 |
| arrêtées par le temps (300 s) · tuées au délai (900 s) | 0 | 7 · 5 | 0 | 1 | 1 | 0 |
| pas par fichier (médiane) | 69 | 87 | 23 | 78 | 87 | 31 |
| coût d'un pas (ms, médiane ; p95) | 4,9 (20,5) | **12,9 (23,4)** | 10,3 (28,1) | 4,7 (19,4) | 13,4 (23,3) | 9,6 (24,1) |
| réseau / état / fenêtre (% du coût) | 45 / 36 / 16 | 25 / 47 / 27 | 60 / 25 / 13 | 46 / 36 / 16 | 47 / 39 / 12 | 62 / 23 / 14 |

**L'issue est la même qu'à P1 : 0 pytest vert sur 84, 0 commit à arbre identique sur 100, 0 fichier non trivial** ; et la conduite est MOINS
bonne que celle du pilote à traits de même taille : 20 points de « faible » et 20 à 23 points de « bon endroit » en moins, 259 actions
refusées. Pourquoi, lu dans les 331 trajectoires :

1. **101 fichiers rendus identiques à l'avant** (le typé : 30). Deux mécanismes. (a) Le pilote écrit puis jette : 57 trajectoires font
   « `rembobiner` → essai jeté (80 écritures) » — il remplit une sous-tâche de 80 opérations, l'`essayer` ne garde rien (le fichier ne
   compile plus ou le contrôle échoue), il rembobine et rend « fait » quand même. (b) Il remplace une valeur par elle-même : sur
   `commit:ca7063d:poc/ingestion/passe_lecteur.py` (10 pas), `lire #2489 corps#32` → `lire #2702 valeur` (un littéral) → **`copier $1 #2701
   texte="2"` → `remplacer #2701 $1`** — le littéral `2` est remplacé par une copie portant le même texte `2` ; l'essai est gardé, la tâche
   rendue « fait », le fichier n'a pas bougé. Le pilote à traits avait le trait `valeur_actuelle` (« ce candidat est la valeur en place ») ; le
   graphe doit le déduire de la comparaison des jetons du candidat et du nœud — il ne l'a pas appris (à l'imitation, `valeur / attr:texte`
   63,2 %, comme P1).
2. **La boucle `délier`** : 115 fichiers sur 331 jouent `op:délier` au moins 20 fois (40 990 `délier` et 23 450 `lier` en tout, contre 1 339 et
   1 678 pour le typé) ; `commit:6907193:poc/ingestion/regles/carriere.py` : après deux sous-tâches justes (un nom `PLAN_15` créé, 7 écritures
   gardées), il ouvre `modifier_portée carriere.py` et **délie une à une les instructions du fichier** (`délier #2472 corps#7 #2542`, `corps#6`,
   `corps#5`, … 1 342 fois jusqu'à la borne de 1 500 pas). Chaque `délier` retire une arête `corps#k` du calque de travail : l'état qui suit
   ressemble à celui d'avant avec un corps plus court, et le réseau rechoisit `délier` — une boucle que la liste de lignes à traits ne produit
   pas (le trait « est dans le fichier de la racine » ne change pas quand on délie). Ces fichiers restent « faibles » pour 98 (ils compilent et
   diffèrent) mais n'ont plus rien à voir avec le commit ; 93 fichiers atteignent 1 500 pas (le typé : 45).
3. **Les 259 refus** : 235 `délier` d'un nœud **hors du sous-arbre du calque où la version est posée** (« erreur : #2574 est hors du sous-arbre
   du calque #2610 ») — le masque de `délier` offre tous les enfants de la fenêtre, y compris ceux d'une autre portée que la sous-tâche en
   cours ; et 21 `lier … nom` sur une fonction qui a déjà un `nom` (« le type fonction accepte le rôle nom 1 fois au plus ») : le trou
   `au_plus` du masque de `lier`, déjà vu sur les tâches fabriquées (23 refus). Le pilote à traits ne choisissait ni l'un ni l'autre ; le
   graphe les choisit parce que les candidats sont dans le calque et que rien dans sa ligne ne dit « hors de la sous-tâche » (la profondeur
   du cadre est portée par l'arête `cible`, à deux arêtes du candidat).
4. **Le coût d'un pas : 12,9 ms** contre 4,9 (P1) : état du pilote 47 % (la construction du calque sur des fichiers de 100 à 400 nœuds),
   réseau 25 %, fenêtre 27 % ; charge 13 à 19 pendant la mesure (P1 : 8).

## 4. La courbe k en boucle fermée

**Ce que c'est.** k = le nombre de tours de propagation : à chaque tour, chaque nœud du calque de travail reçoit les messages de ses voisins
directs ; après k tours, un nœud « voit » à k arêtes de distance (k = 1 : seulement son parent, ses parties, son fichier ; k = 3 : la valeur du
but → le but → la cible → ses arguments). Les quatre modèles `g04m` (d 48, 10 époques, même recette) ont été entraînés le 1ᵉʳ novembre
(imitation : 99,19 / 98,86 / 99,35 / 99,25 % pour k = 1, 2, 3, 5) ; ici la boucle fermée sur les 367 tâches fabriquées (dev 173 + test 194),
5 ouvriers, machine chargée (F3 et F4 en parallèle).

| `g04m` 10 époques | paramètres | imitation | boucle 367 | paramètre | renommage | remplacement | nom mort | faute | ordre | pas (ms, médiane) | réseau |
|---|---|---|---|---|---|---|---|---|---|---|---|
| k = 1 | 405 600 | 99,19 % | **303** (dev 143, test 160) | 110 / 110 | 86 / 87 | 26 / 33 | 40 / 40 | 40 / 82 | **1 / 15** | 9,0 | 3,7 |
| k = 2 | 449 328 | 98,86 % | (en cours) | | | | | | | | |
| k = 3 (1ᵉʳ nov., torch) | 493 056 | 99,35 % | **305** (152, 153) | 109 / 110 | 86 / 87 | 28 / 33 | 37 / 40 | 40 / 82 | 5 / 15 | 20,1 | 13,4 |
| k = 5 | 580 512 | 99,25 % | (en cours) | | | | | | | | |
| k = 3, 20 époques (référence) | 493 056 | 99,71 % | 312 | 110 / 110 | 87 / 87 | 32 / 33 | 40 / 40 | 36 / 82 | 7 / 15 | 10,5 | 5,4 |

k = 1 : 0 action hors du masque, 0 refusée, 1 arrêtée par le temps ; 1 582 s. Lecture de k = 1 contre k = 3 : la faute est égale (40 / 82 : la
recherche du solveur, pas le réseau), les familles qui demandent de relier la valeur du but à un nœud à deux ou trois arêtes tombent — **l'ordre
des arguments 5 → 1 / 15** (la valeur `second = depart` est à trois arêtes de l'argument), le remplacement 28 → 26. Le réseau coûte 3,7 ms au
lieu de 5,4 (k = 3 en numpy) : un tour de moins = 1 ms de moins environ.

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
