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

(Les sections 1 à 5 expliquent chaque chiffre ; « typé » = le pilote à traits de P1, génération typée ; « graphe » = le pilote F2, calque de
travail propagé, aucun trait écrit à la main ; toutes les boucles de ce rapport : machine à charge 13 à 19, F3 et F4 en parallèle.)

**Démonstrations des commits en graphe** (`commits-graphe`, 209 s à 6 ouvriers) : 7 928 tâches, 212 368 pas, 5 557 exclus — identiques aux typées.

**Imitation (dev de CommitPackFT, 14 415 actions, 6 époques)** : `g04m` graphe 0,53 M **57,3 %** d'actions justes (0,45 M typé 55,0) ; `g2m`
graphe 2,29 M **62,4 %** (2,2 M typé 59,9) ; le gain est sur la structure (sorte, type, nom pointé), le texte libre ne bouge pas (25,9 / 34,9 %
contre 26,4 / 34,7).

**Les vrais commits — l'issue : 0 pytest vert sur 84 et 0 commit à arbre identique sur 100 (Cortex) pour les deux tailles de graphe ; sur
CommitPackFT, 0 fichier non trivial au `g04m` et 4 au `g2m` (le 2,2 M typé de P1 : 7, le 0,45 M typé : 1) — des numéros de version dictés par le
message, 8 à 12 pas.** Et la conduite est moins bonne :

| | 0,45 M typé (P1) | **g04m graphe 0,53 M** | 2,2 M typé (P1) | **g2m graphe 2,29 M** |
|---|---|---|---|---|
| Cortex dev / test : pytest verts | 0 / 42 · 0 / 42 | 0 / 42 · 0 / 42 | 0 / 42 · 0 / 42 | 0 / 42 · 0 / 42 |
| Cortex : commits à arbre identique | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 |
| Cortex : faible (dev · test) | 85,5 · 81,1 % | **62,8 · 66,0 %** | 89,0 · 90,6 % | **74,4 · 78,0 %** |
| Cortex : bon endroit | 88,4 · 89,9 % | **65,1 · 69,2 %** | 93,6 · 94,3 % | **64,0 · 57,9 %** |
| Cortex : fichiers rendus identiques à l'avant (sur 331) | 30 | **101** | — | **57** |
| Cortex : actions hors du masque / refusées | 0 / 1 | 0 / **259** | 0 / 0 | 0 / **1 449** |
| Cortex : pas par fichier (médiane) | 69 · 78 | 87 · 87 | 23 · 31 | **171 · 171** |
| Cortex : coût d'un pas (ms, médiane) | 4,9 · 4,7 | **12,9 · 13,4** | 10,3 · 9,6 | **20,3 · 21,2** |
| CommitPackFT ≤ 40 op. : non triviaux (dev · test) | 0 · 1 | **0 · 0** | 3 · 4 | **2 · 2** |
| CommitPackFT : faible | 81,2 · 80,3 % | **45,4 · 50,4 %** | 79,3 · 79,4 % | **73,4 · 73,5 %** |
| CommitPackFT : bon endroit | 87,1 · 88,9 % | 85,6 · 87,5 % | 90,9 · 89,4 % | 88,0 · 87,6 % |
| CommitPackFT : rendus identiques à l'avant | 48 · 131 | **259 · 575** | 27 · 104 | 86 · 237 |
| CommitPackFT : hors du masque / refusées | 0 / 0 · 1 / 160 | 0 / 13 · 0 / 44 | 1 / 1 383 · 5 / 105 | 1 / 929 · 2 / 1 722 |
| CommitPackFT : pas par fichier · ms par pas | 48 · 4,3 | 86 · 9,5 | 36 · 6,9 | 35 · 13,5 ; **371 fichiers à 1 500 pas** (typé 62) |

**Où ça casse (331 + 1 924 trajectoires lues par comptage, trois à la main, §5)** : (1) des **boucles d'actions** que la liste à traits ne
produisait pas — `délier` une à une les instructions du fichier (115 fichiers de Cortex sur 331, 40 990 `délier`), `créer` le même nœud jusqu'à
la borne de 80 pas de la sous-tâche puis `rembobiner` (743 des 834 fichiers inchangés de CommitPackFT) ; (2) **la valeur recopiée est celle
déjà en place** (`copier $1 #2252 texte='/login'` → `remplacer #2252 $1` ; 89 fichiers) : le trait `valeur_actuelle` manque et le graphe ne
compare pas les jetons ; (3) **des actions hors de la sous-tâche** (`délier` d'un nœud hors du sous-arbre où la version est posée : 235 + 1 276
refus ; `lier … nom` sur une fonction déjà nommée : 21) que le masque offre et que le pilote à traits ne prenait pas ; (4) le bon nœud à lire
parmi des frères (le mot-clé `version=` parmi 14 : il prend le 14ᵉ) ; (5) le coût du pas, 2 à 3 fois celui du typé.

**La courbe k en boucle fermée** (367 tâches fabriquées, `g04m` 10 époques) : k = 1 **303** (ordre 1 / 15, remplacement 26 / 33 ; 9,0 ms par
pas), k = 2 **305** (ordre 6 / 15, faute 33 / 82 ; 10,7 ms), k = 3 **305** (ordre 5 / 15, faute 40 / 82 ; 20 ms en torch), k = 5 **314** (ordre
4 / 15, faute 42 / 82, remplacement 31 / 33 ; 14,2 ms) — monte avec k de 11 tâches au plus, sous le `g2m` k = 3 (321).

**Pas 5, les 84 tâches du train perdues** : démonstrations refaites (74 275 pas de train, vocabulaire identique), `g04m` 20 époques réentraîné :
imitation 99,82 % (99,71 sans elles) ; **boucle fermée 312 / 367 : 312 ne bouge pas** (faute 40, remplacement 29, ordre 6).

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

### 3.2 — CommitPackFT, `g04m` graphe 0,53 M contre P1 (fichiers de ≤ 40 opérations : dev 544, test 1 384)

La boucle a été lancée sans `--ops-max` (tous les fichiers : 665 dev + 1 755 test, 1 919 s à 5 ouvriers) ; les colonnes ci-dessous sont
recalculées depuis les trajectoires sur les fichiers de ≤ 40 opérations de référence — le jeu de P1 (le filtre reproduit ses chiffres : 544 /
1 384 fichiers, faible 442 / 1 112). `data/mesures/pilote.commits-commitpackft.commits-graphe-g04m.dev-test.json` (tous les fichiers).

| CommitPackFT ≤ 40 op. | 0,45 M typé (P1) dev | **g04m graphe** dev | 2,2 M typé (P1) dev | 0,45 M typé test | **g04m graphe** test | 2,2 M typé test |
|---|---|---|---|---|---|---|
| fichiers | 544 | 542 | 540 | 1 384 | 1 382 | 1 379 |
| arbre identique · **non trivial** | 4 · 0 | 8 · **0** | 4 · 3 | 9 · 1 | 28 · **0** | 8 · 4 |
| fichiers triviaux (avant = après) | 21 | 21 | 21 | 55 | 55 | 55 |
| rendu identique à l'avant | 48 | **259** | 27 | 131 | **575** | 104 |
| ne compile pas | 54 | 37 | 86 | 142 | 110 | 180 |
| faible (diffère et compile) | 442 (81,2 %) | **246 (45,4 %)** | 428 (79,3 %) | 1 112 (80,3 %) | **697 (50,4 %)** | 1 095 (79,4 %) |
| bon endroit | 474 (87,1 %) | 464 (85,6 %) | 491 (90,9 %) | 1 230 (88,9 %) | 1 209 (87,5 %) | 1 233 (89,4 %) |
| bonne fonction | 377 (69,3 %) | 224 (41,3 %) | 413 (76,5 %) | 967 (69,9 %) | 640 (46,3 %) | 971 (70,4 %) |
| hors du masque / refusées | 0 / 0 | 0 / 13 | 1 / 1 383 | 1 / 160 | 0 / 44 | 5 / 105 |
| arrêtées par le temps | 0 | 1 | 0 | 0 | 2 | 2 |
| fichiers à 1 500 pas · `délier` ≥ 20 fois | 22 · 4 | 9 · 12 | 15 · 8 | 73 · 18 | 28 · 35 | 47 · 11 |
| pas par fichier (médiane) | 48 | 86 | 36 | 46 | 86 | 32 |
| coût d'un pas (ms, médiane ; p95) | 4,3 (13,2) | **9,5 (21,7)** | 6,9 (21,7) | 4,3 (12,3) | 9,8 (21,6) | 6,4 (18,3) |
| réseau / état / fenêtre (% du coût) | 50 / 34 / 14 | 32 / 56 / 11 | 55 / 31 / 13 | 50 / 33 / 14 | 35 / 49 / 14 | 40 / 36 / 23 |

(Les 8 et 28 « arbres identiques » du graphe sont tous des fichiers triviaux laissés tels quels : 0 réussite réelle, contre 1 pour le 0,45 M typé
et 7 pour le 2,2 M typé.) Le graphe vise le bon endroit aussi souvent que le typé (85,6 / 87,5 % contre 87,1 / 88,9) — la lecture du message et
le choix de la portée tiennent — mais **il laisse le fichier intact une fois sur deux** (259 / 542 et 575 / 1 382 ; le typé : 48 et 131). La
cause, lue sur les 834 fichiers inchangés (dev + test ≤ 40) : **743 « tout écrit puis jeté »** — le pilote ouvre une sous-tâche, crée des
nœuds en boucle (`créer nom lint_log_lint_log` 20 fois de suite sur `commit:0ccb85a:poc/tests/test_log.py` ; `créer littéral ''` 15 fois puis
`'P'`, `'P_0'` sur `commit:9abce17:poc/pastas/version.py`), atteint la borne de 80 pas de la sous-tâche (« ok : $80 = #… » précède 225 des
`rembobiner`), rembobine (essai jeté, 80 écritures) et rend « fait » ; **89 « essai gardé mais texte identique »** — la valeur écrite est la
valeur déjà en place (`copier $1 #2252 texte='/login'` puis `remplacer #2252 $1` sur `commit:bf1f62c:poc/rcamp/rcamp/settings/auth.py` :
le littéral `'/login'` remplacé par `'/login'`) ; 2 autres. La médiane de 86 pas par fichier (le typé : 48) est cette boucle : 80 écritures +
ouverture + rembobinage.

**Sur les 7 commits dev que le 2,2 M typé réussissait (littéraux dictés par le message)**, le `g04m` graphe : 3 fichiers inchangés (boucle de
`créer` jetée), 2 à 1 500 pas (`server.py`, « Change default port to 8080 » : il crée `port_port`, `__port`, des affectations entre eux, sous-tâche
après sous-tâche), et 2 remplacements du MAUVAIS littéral par lui-même : sur `commit:3073a03:poc/setup.py` (« Change version number to '1.0.3' »),
`lire mot_clé#14` (`install_requires`) → `lire élément#4` → **`copier $1 #2393 texte="'argparse >= 1.13'"` → `remplacer #2393 $1`** : il descend
dans la liste des dépendances au lieu de `version=`, et recopie la valeur en place au lieu du `'1.0.3'` du message. Le mot du message est un
candidat (le trait `message` du constructeur typé) ; le `g04m` graphe ne le prend pas (à l'imitation, `valeur / attr:texte` 63 % comme P1 ;
mais ici le candidat juste exigeait d'abord le bon `lire`).

### 3.3 — Cortex, `g2m` graphe 2,29 M contre le 2,2 M typé de P1

Conditions : 1 ouvrier (les 5 autres places étaient prises par les boucles `g04m`), charge 13 à 19, 8 044 s (P1 : 75 s à 8 ouvriers).
`data/mesures/pilote.commits-cortex.commits-graphe-g2m.dev-test.json`.

| Cortex | 2,2 M typé (P1) dev | **g2m graphe** dev | g04m graphe dev | 2,2 M typé test | **g2m graphe** test | g04m graphe test |
|---|---|---|---|---|---|---|
| pytest verts / lancés | 0 / 42 | **0 / 42** | 0 / 42 | 0 / 42 | **0 / 42** | 0 / 42 |
| commits à arbre identique | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 | 0 / 50 |
| fichiers à arbre identique · non triviaux | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 | 2 · 0 |
| faible | 153 (89,0 %) | **128 (74,4 %)** | 108 (62,8 %) | 144 (90,6 %) | **124 (78,0 %)** | 105 (66,0 %) |
| bon endroit | 161 (93,6 %) | **110 (64,0 %)** | 112 (65,1 %) | 150 (94,3 %) | **92 (57,9 %)** | 110 (69,2 %) |
| bonne fonction | 116 (67,4 %) | 84 (48,8 %) | 65 (37,8 %) | 99 (62,3 %) | 72 (45,3 %) | 68 (42,8 %) |
| bon fichier / bonne fonction sur tous | 45 / 13 | 31 / 9 | 19 / 7 | 48 / 12 | 27 / 5 | 24 / 6 |
| hors du masque / refusées | 0 / 0 | **0 / 1 412** | 0 / 151 | 0 / 0 | 0 / 37 | 0 / 108 |
| arrêtées par le temps · tuées au délai | 0 | 2 · 3 | 7 · 5 | 0 | 4 | 1 |
| fichiers à 1 500 pas · `délier` ≥ 20 fois | — | 86 · 114 (sur 331) | 93 · 115 | | | |
| pas par fichier (médiane) | 23 | **171** | 87 | 31 | 171 | 87 |
| coût d'un pas (ms, médiane ; p95) | 10,3 (28,1) | **20,3 (37,7)** | 12,9 (23,4) | 9,6 (24,1) | 21,2 (41,8) | 13,4 (23,3) |
| réseau / état / fenêtre (% du coût) | 60 / 25 / 13 | 52 / 33 / 14 | 25 / 47 / 27 | 62 / 23 / 14 | 45 / 37 / 17 | 47 / 39 / 12 |

La taille aide (faible 63 → 74 %, fichiers inchangés 101 → 57, fichiers qui ne compilent plus 17 → 22) mais le `g2m` reste sous le 2,2 M typé
de 15 points de « faible » et de 30 à 36 points de « bon endroit », et il tourne plus longtemps : 171 pas en médiane (le typé 2,2 M : 23), 86
fichiers sur 331 à la borne des 1 500 pas. Les actions : `lire` 80 150, **`lier` 30 284, `délier` 23 140** (le typé 2,2 M sur les mêmes fichiers :
quelques milliers), `créer` 10 819, `essayer` 4 087. Les 1 412 refus : **1 237 sont le même `délier #2485` hors du sous-arbre du calque
`#2551`** — un fichier où il rechoisit l'action refusée à chaque pas jusqu'à la borne — plus 325 `lancer_tests` « compilation : échec » (le
fichier ne compile plus et il continue). Sur Cortex, le pilote à graphe de 2,29 M fait donc MOINS bien que le pilote à traits de 2,2 M sur
toutes les colonnes de conduite, à issue égale (0 / 84, 0 / 100).

### 3.4 — CommitPackFT, `g2m` graphe 2,29 M contre le 2,2 M typé (fichiers de ≤ 40 opérations)

5 ouvriers, 8 927 s (tous les fichiers : 2 420 ; 28 tués au délai de 900 s sous la charge, comptés comme inchangés) ; colonnes recalculées sur
les ≤ 40 opérations (533 / 1 372 fichiers : les 7 + 7 de moins que P1 sont des tués au délai ou des bilans sans compte d'opérations).
`data/mesures/pilote.commits-commitpackft.commits-graphe-g2m.dev-test.json`.

| CommitPackFT ≤ 40 op. | 2,2 M typé (P1) dev | **g2m graphe** dev | g04m graphe dev | 2,2 M typé test | **g2m graphe** test | g04m graphe test |
|---|---|---|---|---|---|---|
| fichiers | 540 | 533 | 542 | 1 379 | 1 372 | 1 382 |
| arbre identique · **non trivial** | 4 · **3** | 8 · **2** | 8 · 0 | 8 · **4** | 13 · **2** | 28 · 0 |
| rendu identique à l'avant | 27 | 86 | 259 | 104 | 237 | 575 |
| ne compile pas | 86 | 56 | 37 | 180 | 127 | 110 |
| faible | 428 (79,3 %) | **391 (73,4 %)** | 246 (45,4 %) | 1 095 (79,4 %) | **1 008 (73,5 %)** | 697 (50,4 %) |
| bon endroit | 491 (90,9 %) | 469 (88,0 %) | 464 (85,6 %) | 1 233 (89,4 %) | 1 202 (87,6 %) | 1 209 (87,5 %) |
| bonne fonction | 413 (76,5 %) | 347 (65,1 %) | 224 (41,3 %) | 971 (70,4 %) | 869 (63,3 %) | 640 (46,3 %) |
| hors du masque / refusées | 1 / 1 383 | 1 / 929 | 0 / 13 | 5 / 105 | 2 / 1 722 | 0 / 44 |
| fichiers à 1 500 pas | 15 | **100** | 9 | 47 | **271** | 28 |
| pas par fichier (médiane) | 36 | 35 | 86 | 32 | 50 | 86 |
| coût d'un pas (ms, médiane ; p95) | 6,9 (21,7) | **13,5 (30,7)** | 9,5 (21,7) | 6,4 (18,3) | 13,9 (29,7) | 9,8 (21,6) |

**4 réussites réelles non triviales** (2 dev + 2 test ; le 2,2 M typé : 3 + 4 = 7 ; le `g04m` graphe : 0) : `commit:3073a03:poc/setup.py` (« Change
version number to '1.0.3' », 10 pas), `commit:b5a049b:poc/setup.py` (« Update do version 0.1.1 … », 12 pas), `commit:9abce17:poc/pastas/version.py`
(« Prepare update Master to 0.12.0 », 8 pas), `commit:e275ed3:poc/django_orm/__init__.py` (« Increment version to candidate 9 », 10 pas) — toutes
de la même famille que celles de P1 : un littéral de version dicté par le message, 8 à 12 pas. La taille rend donc au graphe ce que le `g04m` perdait
(le bon frère à lire, la valeur du message), sans le porter au-dessus du typé. En revanche **371 fichiers atteignent la borne de 1 500 pas** (le
typé 2,2 M : 62 ; le `g04m` graphe : 37) : ces trajectoires sont faites de `lire` (531 955 `lire` sur les 491 fichiers longs de tout le jeu, pour
56 927 `lier` et 27 956 `créer`) — le pilote relit le fichier nœud après nœud sans écrire : une troisième boucle, après le `délier` et le `créer`
du `g04m`. Les refus : 3 681 `lancer_tests` « compilation : échec » (il continue après avoir cassé le fichier), 753 `lier élément` sur une
compréhension qui n'accepte qu'un élément (`au_plus`), 1 415 `délier` / `lier` hors du sous-arbre de la version.

### 3.5 — Le pas 5 : le jeu des tâches fabriquées complété (les 84 tâches du train perdues)

Les démonstrations `code-v2-graphe` du 1ᵉʳ novembre avaient perdu 84 tâches du train sur une exception (`Monde.parent` rend l'id d'un rôle sans
nom), corrigée depuis ; les chiffres de F2 (312 / 367 à 20 époques) étaient sans elles (69 767 pas de train au lieu de 73 473). Refait ici
(`code-v2-graphe-train84`, train seul, 1 ouvrier, 6 940 s) : 1 375 tâches, 74 275 pas, 802 exclus, 0 exception ; vocabulaire identique ; jeu
`code-v2-graphe-84` = ce train + les dev / test d'origine. **Imitation du `g04m` (d 48, 3 tours, 20 époques, 780 s) : 99,82 % d'actions justes
sur le dev** (sans les 84 : 99,71 % ; référence à traits 99,66 %) ; boucle fermée : §4 (dernière ligne).

## 4. La courbe k en boucle fermée

**Ce que c'est.** k = le nombre de tours de propagation : à chaque tour, chaque nœud du calque de travail reçoit les messages de ses voisins
directs ; après k tours, un nœud « voit » à k arêtes de distance (k = 1 : seulement son parent, ses parties, son fichier ; k = 3 : la valeur du
but → le but → la cible → ses arguments). Les quatre modèles `g04m` (d 48, 10 époques, même recette) ont été entraînés le 1ᵉʳ novembre
(imitation : 99,19 / 98,86 / 99,35 / 99,25 % pour k = 1, 2, 3, 5) ; ici la boucle fermée sur les 367 tâches fabriquées (dev 173 + test 194),
5 ouvriers, machine chargée (F3 et F4 en parallèle).

| `g04m` 10 époques | paramètres | imitation | boucle 367 | paramètre | renommage | remplacement | nom mort | faute | ordre | pas (ms, médiane) | réseau |
|---|---|---|---|---|---|---|---|---|---|---|---|
| k = 1 | 405 600 | 99,19 % | **303** (dev 143, test 160) | 110 / 110 | 86 / 87 | 26 / 33 | 40 / 40 | 40 / 82 | **1 / 15** | 9,0 | 3,7 |
| k = 2 | 449 328 | 98,86 % | **305** (dev 145, test 160) | 110 / 110 | 87 / 87 | 29 / 33 | 40 / 40 | 33 / 82 | 6 / 15 | 10,7 | 5,1 |
| k = 3 (1ᵉʳ nov., torch) | 493 056 | 99,35 % | **305** (152, 153) | 109 / 110 | 86 / 87 | 28 / 33 | 37 / 40 | 40 / 82 | 5 / 15 | 20,1 | 13,4 |
| k = 5 | 580 512 | 99,25 % | **314** (dev 147, test 167) | 110 / 110 | 87 / 87 | 31 / 33 | 40 / 40 | 42 / 82 | 4 / 15 | 14,2 | 8,4 |
| k = 3, 20 époques (référence) | 493 056 | 99,71 % | 312 | 110 / 110 | 87 / 87 | 32 / 33 | 40 / 40 | 36 / 82 | 7 / 15 | 10,5 | 5,4 |
| k = 3, 20 époques, **jeu complété** (pas 5, §3.5) | 493 056 | 99,82 % | **312** (dev 151, test 161) | 110 / 110 | 87 / 87 | 29 / 33 | 40 / 40 | 40 / 82 | 6 / 15 | 11,8 | 6,2 |

k = 1 : 0 action hors du masque, 0 refusée, 1 arrêtée par le temps ; 1 582 s. k = 2 : 0 hors du masque, 3 refusées, 1 arrêtée par le temps ; 717 s.
k = 5 : 0 hors du masque, 0 refusée, 4 arrêtées par le temps ; 2 220 s. **La courbe à 10 époques : 303, 305, 305, 314 pour k = 1, 2, 3, 5** — elle
monte avec k, mais de 11 tâches au plus, sur une boucle où une faute se gagne ou se perd au hasard de la recherche (faute 40 / 33 / 40 / 42 : pas
monotone) ; le gain sûr de k est sur l'ordre et le remplacement entre k = 1 et k ≥ 2 (ordre 1 → 5-6, remplacement 26 → 28-31), là où la valeur
du but doit atteindre un argument à deux ou trois arêtes. Le coût du réseau suit k : 3,7 / 5,1 / 5,4 / 8,4 ms. k = 5 à 10 époques (314) reste
sous le `g2m` k = 3 (321) : la largeur (d 128) compte plus que la profondeur de propagation.

**Le pas 5 (jeu complété, 20 époques) : 312 / 367 — le même total qu'avant** (558 s à 6 ouvriers, machine libre ; 0 refus, 0 arrêt) : faute 40 / 82
(36 avant), remplacement 29 / 33 (32), ordre 6 / 15 (7), le reste plein. Les 84 tâches du train retrouvées (+3 718 pas, surtout faute et
remplacement) améliorent l'imitation (99,71 → 99,82 %) sans bouger la boucle : à cette taille, 312 ± 4 est le bruit d'un entraînement (les
trois graines de P1 donnaient ± 5 sur le pilote à traits). Lecture de k = 1 contre k = 3 : la faute est égale (40 / 82 : la
recherche du solveur, pas le réseau), les familles qui demandent de relier la valeur du but à un nœud à deux ou trois arêtes tombent — **l'ordre
des arguments 5 → 1 / 15** (la valeur `second = depart` est à trois arêtes de l'argument), le remplacement 28 → 26. Le réseau coûte 3,7 ms au
lieu de 5,4 (k = 3 en numpy) : un tour de moins = 1 ms de moins environ.

## 5. Trois trajectoires de commits réels, lues

**(a') Une réussie, et la même ratée par le petit — `commit:3073a03:poc/setup.py`** (CommitPackFT dev, « Change version number to '1.0.3' »,
référence : 2 opérations). Le `g2m` graphe, 10 pas, arbre identique : `lire #2250` (le fichier) → `ouvrir_sous_tâche modifier_portée #2250
partie=setup.py` → **`lire #2399 mot_clé#2` → « argument_nommé version »** → `lire #2284 valeur` (le littéral) → **`copier $1 #2281 texte='1.0.3'`**
(le mot du message, candidat du constructeur typé) → `remplacer #2281 $1` → `essayer` (gardé, 2 écritures) → `rendre fait` → `lancer_tests` (ok)
→ `rendre fait`. Le `g04m` graphe sur le même commit (b ci-dessous) prend `mot_clé#14` (`install_requires`) puis recopie la valeur en place.
Ce qui sépare les deux : la décision du NŒUD à lire parmi 14 frères `mot_clé#k` dont un seul porte le nom « version » écrit dans le message — à
0,53 M le réseau ne l'apparie pas, à 2,29 M il le fait ; c'est la même comparaison de jetons (nom du nœud ↔ mot du message) que celle qui manque
pour « valeur en place » et pour l'ordre des arguments.

**(a) Une échouée par la boucle `délier` — `commit:6907193:poc/ingestion/regles/carriere.py`** (Cortex test, `g04m`, 1 503 pas, 17 refus,
rendu « fait »). Message : « Ingestion (PLAN §8.15) : le score d'ingestion exact, et 60 faits dits récupérés… ». Pas 0 : `lire #2472
corps#73` (une affectation du fichier) ; pas 1 : `ouvrir_sous_tâche modifier_portée #7162 partie=neuf` ; pas 2 à 8 : il crée trois `nom
PLAN_15` (un mot du message, « PLAN », collé à « 15 ») et trois affectations entre eux et deux nœuds du fichier (`valeur:#7160`, `#7157`) ;
pas 9 `essayer` → essai gardé (7 écritures) ; pas 10 `rendre fait`. Pas 11 à 20 : une deuxième sous-tâche identique (7 écritures gardées).
**Pas 21 : `ouvrir_sous_tâche modifier_portée #2472 partie=carriere.py`, puis du pas 22 au pas 1 502 : `délier #2472 corps#7 #2542`, `corps#6`,
`corps#5`, `corps#8`, … — il délie une à une les instructions du fichier**, 1 342 fois, jusqu'à la borne des 1 500 pas ; 17 de ces `délier`
visent un nœud hors du sous-arbre de la sous-tâche (refusés). Où ça casse : au pas 21, le choix de la SORTE (`délier` au lieu de `rendre` ou
`lire`) ; puis la boucle, parce qu'après chaque `délier` le calque de travail est « le même fichier avec une instruction de moins » et le
réseau rechoisit `délier`. Rien du commit (des règles d'ingestion à ajouter, 60 faits) n'est tenté : les valeurs neuves (noms de règles,
chaînes) ne sont ni dans le message ni dans le fichier — le cas des 60 % de valeurs neuves irréductibles de M1.

**(b) Une échouée au bon endroit, par la mauvaise valeur — `commit:3073a03:poc/setup.py`** (CommitPackFT dev, `g04m`, 11 pas, « faible », bon
endroit). Message : « Change version number to '1.0.3' » ; référence : 2 opérations (le littéral de `version=` remplacé). Pas 0 `lire #2250`
(le fichier) ; pas 1 `ouvrir_sous_tâche modifier_portée #2250 partie=setup.py` (bon endroit : le fichier) ; **pas 2 `lire #2399 mot_clé#14` → c'est
`install_requires`, pas `version`** ; pas 3 `lire #2398 valeur` (la liste) ; pas 4 `lire #2395 élément#4` (un littéral) ; pas 5 `copier $1 #2393
texte="'argparse >= 1.13'"` — la copie du littéral en place, avec son propre texte ; pas 6 `remplacer #2393 $1` ; `essayer` gardé, `rendre fait`,
`lancer_tests` (compilation seule : ok), `rendre fait`. Où ça casse : au pas 2, le choix du NŒUD à lire parmi les 14 mots-clés de l'appel
`setup(…)` : le nom `version` est dans le message (« version number ») et dans le nœud `mot_clé version=` — le typé 2,2 M les apparie ; le `g04m`
graphe prend le 14ᵉ. Puis au pas 5, la VALEUR : `'1.0.3'` est un candidat (mot du message) ; il recopie le texte en place. Le 2,2 M typé de
P1 réussit ce commit en 8 à 14 pas ; voir le `g2m` graphe en §3.3.

**(c) Une « réussie » qui ne change rien — `commit:bf1f62c:poc/rcamp/rcamp/settings/auth.py`** (CommitPackFT dev, `g04m`, 9 pas, rendu « fait »,
fichier identique à l'avant). Message : « Change PAM stack back to login ». `lire #2215` → `ouvrir_sous_tâche … auth.py` → `lire #2253 valeur`
(un littéral : le bon nœud, celui que la référence change) → **`copier $1 #2252 texte='/login'` → `remplacer #2252 $1`** : le littéral `'/login'`
est remplacé par un littéral `'/login'` ; essai gardé (2 écritures), « fait », contrôle ok. Où ça casse : au pas 3, la VALEUR copiée est celle
déjà en place — le candidat juste (`'login'`, un mot du message, ou le texte d'avant du commit) n'est pas pris. Le pilote à traits avait le
trait `valeur_actuelle` qui marquait ce candidat comme « déjà là » ; le graphe ne compare pas les jetons. 89 fichiers inchangés de CommitPackFT
sont de cette forme.

## 6. Le journal du travail

- 01 h 28 — lecture du rapport F0 + F2 (§2, §4), de P1 §1.4, du protocole des commits. Machine au repos (charge 0,2 ; 39 Go libres ; carte
  246 Mio). Premier lancement des démonstrations sans `--limite-train` : 28 078 tâches (tout le train de CommitPackFT) au lieu des 7 928 de
  P1 (6 000 fichiers de train, un sur cinq) — arrêté après 20 s, relancé avec `--limite-train 6000` à 01 h 33 : même jeu que P1.
- 01 h 34 — démonstrations faites (209 s) : 212 368 pas, 5 557 exclus, comptes identiques aux typées. Entraînement `g04m` (carte) et boucle
  k = 1 (5 ouvriers) lancés ensemble ; 01 h 38 : `g2m` lancé aussi (carte à 1,4 Go, 25 Go de mémoire libres).
- 01 h 43 — `g04m` fini : 57,3 % d'actions justes (P1 0,45 M typé : 55,0). Tests `-k pilote` : 50 verts. Le dépôt porte des modifications
  non commises de F3 / F4 (`code_graphe.py` : un trait `erreurs` en ajout ; `code_demonstrations.py`, `code_etat.py`…) : sans effet sur mes
  modèles (trait `graphe,typee`), non commises par moi.
- 01 h 48 — `g2m` fini : 62,4 % (P1 2,2 M typé : 59,9). Boucle Cortex `g2m` lancée à 1 ouvrier (la seule place libre).
- 02 h 01 — boucle k = 1 finie : 303 / 367 (1 582 s). Boucle Cortex `g04m` lancée (5 ouvriers).
- 02 h 33 — Cortex `g04m` : 0 / 84, 0 / 100, faible 62,8 / 66,0 %, 259 refus, boucle `délier` sur 115 fichiers. CommitPackFT `g04m` lancée (5
  ouvriers, tous les fichiers : 2 420).
- 03 h 05 — CommitPackFT `g04m` : 0 non trivial, faible 45,4 / 50,4 % (≤ 40 op.), 834 fichiers inchangés dont 743 « écrit puis jeté ».
  CommitPackFT `g2m` lancée (5 ouvriers) ; k = 2 puis k = 5 chaînés derrière.
- 04 h 04 — Cortex `g2m` (1 ouvrier, 8 044 s) : 0 / 84, 0 / 100, faible 74,4 / 78,0 %, bon endroit 64,0 / 57,9 %, 1 412 refus.
- 04 h 10 — PLAN-FUSION §4 F2 et PLAN-REFLEXION §21.5 écrits ; démonstrations du train des tâches fabriquées relancées à 1 ouvrier
  (`code-v2-graphe-train84`, pas 5) sur la place libre.
- 05 h 37 — CommitPackFT `g2m` (5 ouvriers, 8 927 s) : 4 non triviaux (versions dictées), faible 73,4 / 73,5 %, 371 fichiers à 1 500 pas
  (boucle de `lire`). k = 2 lancée (5 ouvriers), k = 5 à suivre.
- 05 h 49 — k = 2 : 305 / 367 (717 s). k = 5 lancée.
- 06 h 05 — démonstrations du train refaites (`code-v2-graphe-train84`, 1 ouvrier, 6 940 s dont 608 de préparation) : 1 375 tâches (train +
  56 variantes d'ordre), **74 275 pas** (70 557 avant), 802 exclus, 0 exception, 1 trajectoire différente du jeu (un compte pytest) ;
  `vocabulaire.json` et `traits.json` identiques octet pour octet à `code-v2-graphe`. Jeu `code-v2-graphe-84` assemblé (train neuf en lien dur,
  dev / test d'origine). Premier entraînement lancé sans `--familles` : `code_entrainer.py` ne garde alors que paramètre / renommage /
  remplacement (41 418 pas ; le texte d'aide dit « toutes sauf commit ») — arrêté, relancé à 06 h 08 avec les six familles : 73 473 pas de
  train (= le compte des typées complètes), 18 200 de dev, 48 s par époque.
- 06 h 22 — imitation du jeu complété : 99,82 % (780 s). 06 h 26 — k = 5 : 314 / 367 (2 220 s). Boucle du `g04m` complété lancée (6 ouvriers :
  la charge est retombée à 3, F3 et F4 ne calculent plus).
- 06 h 35 — boucle du jeu complété : 312 / 367 (558 s) — identique au total d'avant. Fin du chantier.

## 7. Ce qui reste

1. **Les boucles d'actions** (§3, §5) : la première cause de la conduite plus mauvaise. Deux voies : (a) un signal « déjà fait » dans le calque
   — les nœuds créés par la sous-tâche en cours sont des nœuds `neuf` du calque, mais rien ne relie une action au nœud qu'elle vient de créer
   autrement que par le retour (`nomme`, rang = âge) : une arête « créé à l'étape k » lue par le réseau, ou le `precedent` du correcteur
   (`code_correcteur.py`, « ne pas reproposer un nœud déjà placé ») étendu à « ne pas recréer un nœud de même type et même texte » ;
   (b) le masque : `délier` limité au sous-arbre de la sous-tâche (235 + 1 276 refus), `lier … nom` fermé quand le rôle est à `au_plus` (21).
2. **La valeur en place** (89 + 4 fichiers) : une arête « même texte » entre un candidat et le nœud remplacé (la jointure par takalaya,
   `search_words` / `form_key`), ou le trait `valeur_actuelle` rendu comme arête — le même besoin que « même nom » pour l'ordre des arguments.
3. **Le coût du pas** (9,5 à 21 ms contre 4,3 à 10) : la construction Python du calque sur des fichiers de 100 à 400 nœuds (état 47 à 56 % du
   coût) ; `node_lines(ids)` côté takalaya, calque stable sur la tâche.
4. ~~Les 84 tâches du train perdues~~ — fait (§3.5, §4) : 312 ne bouge pas. Le jeu complet est `code-v2-graphe-84` (train en lien dur vers
   `code-v2-graphe-train84/train.pkl`) ; `code-v2-graphe` garde l'ancien train pour la comparaison.
5. **L'ordre des arguments** : 1 / 15 à k = 1, 5 / 15 à k = 3, 9 / 15 avec le trait `nom_du_but` — l'arête « même nom ».
6. La chaîne corrections + renforcement n'est pas refaite sur le graphe ; les commits ne sont pas tentés avec le `g2m` à 20 époques
   (la courbe montait encore à 6) ; un `g2m` à k = 5 n'est pas entraîné (k = 5 gagne 9 tâches sur le `g04m`).
7. `code_entrainer.py` : sans `--familles`, trois familles seulement (paramètre, renommage, remplacement) alors que l'aide dit « toutes sauf
   commit » — à corriger (une ligne) ou à documenter ; non touché ici (fichier modifié en parallèle par F3).

## 8. Ce qu'il faut à takalaya

- **Une jointure « même texte / même nom »** entre un nœud de la fenêtre (une valeur du but, un mot du message, un candidat) et les nœuds qui
  portent ce texte (`search_words`, `form_key` / `nodes_of_form`, D138–D139) rendue comme arête du calque de travail : c'est ce qui manque pour
  « la valeur en place » (§3.2), le mot-clé `version=` nommé par le message (§5 b) et l'ordre des arguments (§4).
- **Le sous-arbre d'une version** comme filtre de `neighbors` : les enfants hors du sous-arbre où la version est posée sont offerts au `délier`
  et refusés après coup (1 511 refus) ; `in_calque_many` (D141) ou un `neighbors(…, dans=calque)` éviterait de les proposer.
- **`node_lines(ids)`** (type, rôle, rang, profondeur, comptes, nom en un appel) : la construction du calque est 47 à 56 % du coût d'un pas sur
  les vrais fichiers.

## 9. Commits (dépôt Cortex)

- `e98ad1b` — démonstrations des commits en graphe, imitation `g04m`, rapport ouvert.
- `c597017` — imitation `g2m`, courbe k = 1, Cortex `g04m`.
- `71af86f` — CommitPackFT `g04m` (≤ 40 op.).
- `bb5a49c` — Cortex `g2m`, trois trajectoires lues.
- `326d58d` — §0, §7, §8 ; PLAN-FUSION §4 F2 ; PLAN-REFLEXION §21.5.
- `7314cbe`, `7eee33e` — CommitPackFT `g2m` (4 non triviaux), trajectoire réussie ; §3.4 réinséré, §3.5 pas 5.
- `83c6f71`, `7d69784` — plans : 4 non triviaux, courbe k complète, pas 5.
- le dernier commit — boucle du jeu complété 312 ; état final des plans.

Aucun fichier de code modifié par cet agent : les scripts de dépouillement (tableau côte à côte, lecteur de trajectoires, filtre ≤ 40 opérations)
sont dans le scratchpad de la session (`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/f2-commits/`).
