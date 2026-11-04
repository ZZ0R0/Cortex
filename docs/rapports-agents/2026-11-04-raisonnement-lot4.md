# Lot 4 de PLAN-RAISONNEMENT : les tâches sans vert — diagnostic, corps entiers, boucles vérifiées tour par tour, départage corrigé (4 novembre 2026)

Agent : lot 4 (Opus). Code neuf : `poc/code_sachable/diagnostic_lot4.py` (point 1), `corps.py` (point 2), `boucles.py` (point 3),
`departage_lot4.py` (point 4). Modifiés, l'ancien comportement gardé quand les options neuves sont absentes : `concours.py`,
`departage.py`, `systeme.py`. Test : `poc/tests/test_raisonnement_lot4.py` (8 tests). Données : `poc/data/raisonnement/lot4/`. Rien
dans `takalaya/`, `poc/pilote/`, `poc/reflexion/` ; rien supprimé dans `poc/data/`.

Méthode (règle de l'utilisateur du 3 novembre, 20 h 45) : AUCUNE mesure sur MBPP test ni sur HumanEval, et aucune de leurs tâches n'a
été lue ni exécutée (le fichier des démonstrations de C4, qui contient aussi des tâches de test, est lu ligne par ligne et une ligne de
test n'est jamais décodée ; le cas MBPP 272 de la passe du lot 3 est réécrit à la main d'après son rapport). Le développement se mesure
sur MBPP TRAIN, la tâche elle-même retirée de ses propres sources ; la fumée du système complet tourne sur 20 tâches de MBPP validation
choisies parmi celles qui n'avaient aucun vert (§7). Calcul : 2 processus à la fois.

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10 --departage appris4 --exemples-a-part --corps 300
--boucles 12`** (`systeme.py lancer` ; fichiers `corps.py`, `boucles.py`, `departage_lot4.py` ; calques `data/raisonnement/lot4/corps.rkyv`
et `boucles.rkyv`, table `lot4/mots-valeurs.json`, poids `lot4/departage.json`). Contrôle de recopie : la même avec `--corps-sources
corpus,fabrique --base-composes data/raisonnement/lot2/composes-sans-mbpp.rkyv --base-compositions aucune`. Commandes au §10.

## 0. Chiffres bruts

Les termes sont définis aux §1 à §5 ; « juste » = juste au juge strict de C4c.

1. **Diagnostic** (§2) : sans aucun vert au lot 3, **185 tâches sur 372 de MBPP train, 52 sur 90 de validation** (MBPP test à la passe du
   lot 3 : 265 sur 499). Leurs références, sur les 237 : expression de quelques lignes sans boucle (« suite sans boucle » +
   « une expression ») **96**, boucles 81 (dont à accumulateur 41, `while` 16, de recherche 13, imbriquées 11), conditions sans boucle 35,
   aide ou classe 14, récursion 7. Ce qui manque aux listes : pour 152 des 237, un choix de la référence offert au-delà du rang 20
   (des étages génériques : `Call(func=?,args=?,args=?)`, `GeneratorExp`, comparaisons) ; 31 un littéral absent de toute liste.
2. **Corps entiers** (§3), MBPP train, la tâche retirée de ses sources, 300 candidats criblés : premier corps vert juste sur **26 des 185
   tâches sans vert** (16 tels quels, 8 avec une feuille changée, 2 avec une autre affectation des paramètres), 70 sur les 372 ; 0,14 s
   par tâche.
   **Sans les corps de MBPP train** (sources « corpus, fabrique » seules) : 2 sur 185 (MBPP train 653, 766), 30 sur 372 — les 24 autres
   justes des tâches sans vert sont des corps recopiés d'une AUTRE tâche de MBPP train.
3. **Boucles déduites** (§4), MBPP train : première boucle verte juste sur **9 des 185 tâches sans vert**, 34 sur les 372 ; corps et
   boucles ensemble : 33 des 185.
4. **Concours de MBPP train avec les deux sources neuves** (§6, concours seul, sans la recherche d'I2) : tâches à vert 160 → 244, plafond
   82 → 139, **justes rendus 72 → 111** (validation croisée de la règle « appris4 » ; un score unique sur toutes les classes : 108 ; la
   règle du lot 2 : 111). Sur les 60 tâches sans vert qui en reçoivent un : 32 justes, 28 faux. Temps du concours : médiane 1,4 → 3,4 s.
5. **Départage** (§5) : poids du « littéral d'exemple » sur les tâches à trois assertions +0,48 → 0 (contraint) ; le signe moins de
   `x[-1]` ne coûte plus une opération ; sur MBPP 272 réécrit à la main, `x[-1]` (juste) passe devant `x[2]` : 3,47 contre 2,54 (lot 3 :
   1,22 contre 3,22). Validation croisée sur les sources anciennes : 188 / 136 / 72 / 55 (lot 3 : 188 / 137 / 71 / 55).
6. **Fumée** (§7), 20 tâches de MBPP validation sans vert, 1 000 programmes, 90 s : témoin (lot 3) 0 vert ; **lot 4 : 6 verts, 3 justes**
   (MBPP 549, 573, 591), 3 faux, 0 erreur ; 277 s de calcul contre 313.

## 1. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles.
MBPP train 682 : « Write a function to multiply two lists using map and lambda function. », `def mul_list(nums1, nums2):`,
assertions `mul_list([1, 2, 3], [4, 5, 6]) == [4, 10, 18]`, `mul_list([1, 2], [3, 4]) == [3, 8]`, `mul_list([90, 120], [50, 70]) ==
[4500, 8400]`. Un programme est **vert** quand il passe les assertions visibles ; il est **juste** quand le juge strict de C4c le
déclare juste (même valeur que la référence sur ~260 entrées tirées).

**Le système du lot 3** (le meilleur à la passe du lot 3) : le **concours** essaie d'abord des **proposés** de trois sources —
20 compositions d'I5 (expressions de 1 à 3 opérations calculées sur les entrées des assertions), 5 appels de bibliothèque d'I1, 10
composés de takalaya (expressions vues dans des fonctions d'entraînement) —, regroupe leurs verts en **classes** (mêmes valeurs sur 200
entrées tirées sans la référence) et rend la classe de plus haut **score appris** (somme pondérée de traits) ; sans vert, la recherche
d'I2 écrit le corps choix par choix (1 000 programmes au plus). À la passe du lot 3 sur MBPP test, 234 tâches ont reçu un vert, **265
aucun**. Ce lot attaque les 265.

## 2. Le diagnostic (point 1, `diagnostic_lot4.py`)

### 2.1 Les tâches sans vert de train et de validation

Une **tâche sans vert** : aucun proposé du concours du lot 3 n'est vert (collecte `lot3/concours-mbpp-<côté>.jsonl.gz` ; côté train,
les bases sont SANS les références de MBPP train, donc dans les conditions de test) ET la recherche d'I2 à 1 000 programmes n'a trouvé
aucun vert (`c6-boucle/tour2/collecte-i2-mbpp.resultats.jsonl` pour train, `i2-recherche-valeurs/valeurs-mbpp-full-validation-b1000-
lam4-lamo4.jsonl` pour validation). **MBPP train : 185 sur 372 (50 %) ; MBPP validation : 52 sur 90 (58 %)** ; MBPP test à la passe du
lot 3 : 265 sur 499 (53 %). La proportion est la même : les deux côtés d'entraînement disent ce qui manque sur le test.

### 2.2 La forme des références

Chaque référence reçoit UN **patron** (le premier qui s'applique) : « aide ou classe » (le code définit une autre fonction ou une
classe), « récursion », « une expression » (`return E`), « suite sans boucle » (des affectations puis `return`, ni boucle ni `if` :
MBPP train 616, `res = tuple(ele1 % ele2 for ele1, ele2 in zip(test_tup1, test_tup2))` / `return res`), « conditions sans boucle »
(`if … return … else return …`), « boucle de recherche » (une boucle qui contient un `return` : MBPP train 602, premier caractère
répété), « boucle à accumulateur » (une seule boucle `for`, des initialisations avant, un `return` après : MBPP train 655,
`sm = 0` / `for i in range(1, n + 1): sm = sm + i * i * i * i * i` / `return sm`), « boucles imbriquées », « while ».

Lecture de la première ligne : parmi les 185 tâches de MBPP train sans vert, 60 ont une référence « suite sans boucle » (médiane
2 instructions) ; parmi les 187 avec un vert, 69.

| patron | train sans vert | train avec vert | validation sans vert | validation avec vert | instructions (médiane, train sans vert) |
|---|---|---|---|---|---|
| suite sans boucle | 60 | 69 | 15 | 15 | 2 |
| conditions sans boucle | 32 | 16 | 3 | 3 | 4 |
| boucle à accumulateur | 27 | 32 | 14 | 3 | 6 |
| une expression | 16 | 18 | 5 | 4 | 1 |
| while | 14 | 15 | 2 | 6 | 11 |
| boucle de recherche | 10 | 11 | 3 | 0 | 5 |
| boucles imbriquées | 9 | 10 | 2 | 5 | 7 |
| aide ou classe | 8 | 7 | 6 | 0 | 2 |
| récursion | 5 | 5 | 2 | 2 | 3 |
| autre | 4 | 4 | 0 | 0 | 8 |

Rangées par nombre de tâches sans vert (train + validation, 237) : **expressions de quelques lignes sans boucle (« suite sans boucle » +
« une expression ») 96 (41 %)**, boucles de toutes sortes 81 (34 %), conditions sans boucle 35 (15 %), aides ou classes 14, récursion 7.
**La boucle à accumulateur n'est PAS le cas le plus fréquent** (41 tâches, 17 %), contrairement à ce que la mission supposait. Le cas le
plus fréquent est une expression courte de 2 à 5 opérations que les compositions (au plus 3 opérations, petit ensemble fixé de fonctions
de compréhension) n'atteignent pas : `tuple(ele1 % ele2 for ele1, ele2 in zip(t1, t2))` (MBPP train 616), `list(map(lambda x, y: x / y,
nums1, nums2))` (618), `int("".join([str(i) for i in list]))` (673), `re.sub("[ ,.]", ":", text)` (732), `[list(group) for key, group
in groupby(list1)]` (778).

### 2.3 Ce qui manque aux listes (même méthode que C2 / I5)

Les démonstrations de C4 rejouent chaque référence choix par choix dans les listes du tuteur et notent le rang de l'option de la
référence. Lecture : pour 120 des 185 tâches de train sans vert, au moins un choix de la référence est offert au-delà du rang 20.

| cause côté listes | train sans vert | validation sans vert |
|---|---|---|
| un choix au-delà du rang 20 | 120 | 32 |
| un littéral absent de toute liste | 28 | 3 |
| pire choix au rang 6–20 | 8 | 6 |
| niveau du module (fonction d'aide, classe, constante) | 14 | 6 |
| autre (instruction, attribut, borne de 16 instructions…) | 15 | 5 |

Sur les 128 tâches de train sans vert que C4 décompose : 24 ont exactement UN choix au-delà du rang 20, 54 en ont 2 ou 3, 42 en ont 4
ou plus ; 33 demandent plus de 40 choix. Les choix au-delà du rang 20 sont des ÉTAGES d'expression (un opérateur ou un appel à trous :
`Call(func=?,args=?,args=?)` 18 fois, `GeneratorExp(…)` 14, `Compare[>]` 12, `BinOp[/]` 10…) et des instructions (`import` 13,
`from … import` 10) : ce qui manque n'est pas du vocabulaire mais l'ORDRE parmi des formes génériques, sur 25 à 60 choix. Deux à
quatre choix mal rangés sur 40 suffisent à sortir une tâche du budget de 1 000 programmes.

**Lecture du diagnostic** : (1) la moitié des tâches sans vert sont des expressions de 2 à 5 opérations, souvent écrites presque à
l'identique dans une autre tâche d'entraînement (616 / 726 / 690 : la même compréhension sur `zip` avec un autre opérateur) ; (2) un
tiers sont des boucles ; (3) dans les deux cas, la recherche nœud par nœud échoue par le nombre de choix et l'ordre des étages
génériques, pas par un manque d'options. D'où les deux pièces : proposer en UN pas un corps entier déjà écrit (point 2) et une boucle
entière à trous (point 3).

## 3. Les corps entiers comme nœuds composés (point 2, `corps.py`)

### 3.1 Ce qu'est un corps, sur un cas

Un **corps** est l'ensemble des instructions de la fonction d'entrée d'une fonction d'entraînement, docstring retirée, paramètres
renommés A, B, C dans l'ordre de la signature. MBPP train 729 (« add two lists using map and lambda function ») donne le corps
`result = map(lambda x, y: x + y, A, B)` / `return list(result)`, arité 2. Ce qu'un corps lit hors de ses paramètres doit être un natif,
un module importé par le fichier, une fonction d'aide ou une constante du même fichier ; ces trois derniers sont recopiés en tête du
corps (`import re`, la `def` de l'aide, `PI = 3.14`) ; sinon la fonction n'est pas gardée (elle dépend de son contexte).

Les sources, côté entraînement seulement : MBPP train et prompt (382 lues, 366 gardées), le corpus de la fabrique d'I4 (3 056 lues, 1 926
gardées), les fonctions courtes du corpus de C4 (12 000 lues, 1 929 gardées) ; **3 398 corps distincts**, dont 604 écrits par plusieurs
fonctions. Chaque corps est UN nœud composé du calque `corps` de takalaya (`lot4/corps.rkyv`, 5,5 Mo) : `corps{forme: forme:<texte>}`,
compte = nombre de fonctions qui l'écrivent, liens comptés `mot` (mots du nom et de la première phrase de l'énoncé), `arité`,
`sortie` et `entrée` (sortes lues dans les tests), `source`, `fonction` (identifiants, pour retirer une tâche de ses propres sources).
Choisir un corps = UN pas (décision 3), quel que soit son nombre d'instructions.

### 3.2 Retrouver, adapter, remplir les feuilles

1. **Les voisins** : les corps rangés par la somme des idf des mots partagés avec la tâche (`mul_list` + « multiply two lists using map
   and lambda » → mots {mul, multiply, lists, map, lambda…}), plus 1,5 si l'arité est égale, 1 si la sorte de la sortie est la même,
   0,5 si les sortes des entrées le sont ; 40 voisins. MBPP train 682 : 729 (« add two lists using map and lambda ») et 618 (« divide
   two lists… ») en tête, score 22,3.
2. **L'adaptation** : A, B… reçoivent les paramètres de la tâche, dans l'ordre d'abord puis dans les autres affectations (6 au plus) ;
   une locale du corps qui porte le nom d'un paramètre de la tâche est renommée ; un paramètre de la tâche qui masque un natif lu par le
   corps (`def convert(list)` et `list(…)` dans le corps) fait écarter l'affectation.
3. **Les mutations, nœud par nœud** (décision 1 : le corps propose l'ossature par le haut, une feuille se re-choisit par le bas) : UNE
   feuille changée — un opérateur, une comparaison, un entier (± 1, 0, 1, 2, −1, un nombre de l'énoncé), un nom de méthode d'une même
   famille (`upper` / `lower`…), un natif d'une même famille (`max` / `min`…). Les variantes d'une feuille sont rangées par les mots de
   la tâche : la table `mots-valeurs.json` (3 191 fonctions de MBPP train et de la fabrique, 7 246 paires) donne le lift de (mot de
   l'énoncé, feuille de la référence) — « multiply » → `*` 5,6 ; « modulo » → `%` 10,9 ; « divide » → `/` 7,1 ; « power » → `**` 9,5.
   Les 15 premières adaptations reçoivent chacune leurs 40 meilleures mutations.
4. **Le criblage** : au plus K = 300 candidats d'une tâche (adaptations, puis autres affectations, puis mutations par score) sont
   exécutés dans le bac en un seul programme (0,1 s au plus chacun) sur les assertions visibles. Seuls les verts (10 au plus) deviennent
   des proposés du concours, source « corps ». Les 300 criblés comptent dans le budget de 1 000 programmes. Médiane : 0,14 s par tâche.

### 3.3 La mesure de développement (MBPP train, la tâche retirée de ses propres sources)

Chaque tâche de MBPP train reçoit les corps de toutes les AUTRES fonctions (la sienne retirée par son identifiant ; une autre tâche de
MBPP train de même référence reste : c'est ce que le test aura en face de lui, des tâches de train presque identiques aux siennes).
Lecture de la première ligne : sur les 372 tâches, 127 reçoivent au moins un corps vert ; pour 70 d'entre elles le premier corps vert
est juste au juge strict.

| tâches de MBPP train | tâches | un corps vert | premier corps vert juste | un juste parmi les 3 premiers verts |
|---|---|---|---|---|
| toutes | 372 | 127 | 70 | 79 |
| sans vert au lot 3 (§2.1) | 185 | 41 | **26** | — |
| avec un vert au lot 3 | 187 | 86 | 44 | — |

Les 26 justes des tâches sans vert : 16 corps tels quels (adaptés aux paramètres), 2 avec une autre affectation des paramètres, **8 avec
une feuille changée** ; 24 viennent d'un corps de MBPP train, 2 de la fabrique. Sur les 70 justes de toutes les tâches, 47 viennent de
MBPP train seul, 23 du corpus et de la fabrique. 300 candidats criblés par tâche (médiane), 0,14 s.

## 4. Les boucles en coopération, vérifiées tour par tour (point 3, `boucles.py`)

### 4.1 Une ossature, un itérable, une boucle exécutée tour par tour

Une **ossature** est une boucle à trous, avec sa règle de déduction (§4.2). MBPP train 754 (« find common index elements from three
lists », `extract_index_list(l1, l2, l3)`), ossature « filtre » : `acc = []` / `for v in ⟨IT⟩:` / `if ⟨C⟩:` / `acc.append(v)` /
`return acc`. Les autres : « ajout » (`acc.append(⟨E⟩)` à chaque tour), « concat » (chaîne, `acc += v` sous condition), « somme des
tours » (`acc = acc + ⟨E⟩` sur `range(…)`), « recherche » (`if ⟨C⟩: return v`, puis une valeur par défaut), et trois ossatures dont le
trou n'est pas déductible : « pli » (somme, compte, produit, max, min d'une expression sous condition), « tous » (`if ⟨C⟩: return False`
puis `return True`), « comptes » (`acc[⟨K⟩] = acc.get(⟨K⟩, 0) + 1`).

Un **itérable** est construit sur les paramètres d'après leurs sortes : liste ou chaîne `P`, `range(len(P))`, `enumerate(P)`,
`range(len(P) - 1)`, `zip(P, Q)`, `zip(P, Q, R)`, `P.split()` ; entier `range(1, P + 1)`, `range(P)`, `range(P + 1)`,
`range(P - 1, 0, -1)` ; deux entiers `range(P, Q + 1)`. **La boucle tour par tour** : chaque itérable est exécuté dans le bac sur chaque
entrée visible, ce qui donne la suite des valeurs de la variable de boucle (MBPP 754, `zip(l1, l2, l3)` sur le premier test :
`(1, 0, 0)`, `(1, 1, 1)`, `(3, 2, 2)`, …, `(7, 7, 7)`).

### 4.2 La valeur intermédiaire attendue (décision 2) et le remplissage du trou

La sortie attendue impose, tour par tour, la valeur que la ligne à trou doit produire :
- « filtre » : `[1, 7]` est une sous-suite des valeurs de la boucle ; l'alignement dit à chaque tour si `acc.append(v)` a eu lieu, donc
  la valeur attendue de ⟨C⟩ : `(1, 0, 0)` → faux, `(1, 1, 1)` → vrai (acc devient `[1]`), …, `(7, 7, 7)` → vrai ;
- « ajout » : le j-ième élément de la sortie est la valeur attendue de ⟨E⟩ au tour j ;
- « somme des tours » : avec deux tests à n et n + 1, ⟨E⟩(n + 1) = y(n + 1) − y(n). MBPP train 634 (« sum of fourth power of first n
  even natural numbers »), `even_Power_Sum(2) == 272`, `(3) == 1568`, `(4) == 5664` : ⟨E⟩(3) = 1296, ⟨E⟩(4) = 4096 ;
- « recherche » : la sortie est la première valeur de la boucle où ⟨C⟩ est vraie ; avant elle, ⟨C⟩ est fausse.
Ces couples (valeur de la boucle et paramètres → valeur attendue du trou) sont donnés aux compositions d'I5 (`compositions.composer`,
1 à 3 opérations, 1 s, booléens permis : 20 à 60 couples séparent les prédicats, là où trois assertions ne le faisaient pas), avec
les nombres de l'énoncé et les nombres écrits en mots (« fourth » → 4, « cube » → 3). MBPP 634 : ⟨E⟩ = `(v + v) ** 4`. La comparaison
porte sur des VALEURS : toute écriture du trou qui donne ces valeurs passe. Une composition qui lit `P.index(v)` (la position de la
première occurrence de v : une coïncidence sur des tests sans doublon) est écartée.

Pour « pli », « tous » et « comptes », la valeur intermédiaire n'est pas déductible de la sortie (une somme ne dit pas ses termes) : le
trou est pris dans une petite grammaire (28 expressions, 41 prédicats, 7 clés) et la boucle entière est vérifiée contre la sortie.
MBPP train 700 (« count the number of elements in a list which are within a specific range ») : `if min <= v <= max: acc += 1`.

### 4.3 La coopération ossature / itérable (décision 1)

Les références d'entraînement sont décomposées DIRECTEMENT en (ossature, itérable, sorte de la sortie) (décision 4 ; 15 438 références
lues, 1 405 boucles reconnues dont 865 « autre ») et chaque forme est un nœud composé du calque `boucles` (`lot4/boucles.rkyv`,
`boucle{sorte, itérable, sortie}`, compte = références). Au moment de répondre, les couples (ossature, itérable) sont essayés dans
l'ordre de ce compte (la sortie de même sorte compte double) ; un itérable choisi ne garde que les ossatures dont la règle de déduction
s'applique à SES valeurs (« filtre » exige que la sortie soit une sous-suite des tours, « ajout » autant d'éléments que de tours) ; au
plus 8 appels aux compositions par tâche. Les programmes complets sont criblés sur les assertions visibles ; les verts (12 au plus)
vont au concours, source « boucles ».

### 4.4 Le juge de ligne d'I7 n'est pas branché

La mission proposait, au moment de répondre, le juge de ligne d'I7 (AUC 0,85) comme source des valeurs attendues. Ici la valeur attendue
de la ligne à trou est DÉDUITE de la sortie (exacte) pour cinq ossatures ; un trou rempli contre elle produit, par construction, la
bonne valeur à chaque tour, et un juge qui note une ligne n'aurait rien à départager entre les candidats retenus. Pour les trois
ossatures sans déduction, la boucle entière est vérifiée contre la sortie. Le juge d'I7 reste utile là où une ligne s'écrit sans que sa
valeur soit connue (la recherche d'I2) ; il n'a pas été branché ici (« non fait »).

### 4.5 La mesure de développement (MBPP train)

Lecture de la première ligne : sur les 372 tâches, 128 reçoivent au moins une boucle verte ; pour 34 la première est juste ; 183 ont
au moins une déduction applicable (un couple ossature / itérable dont la règle s'applique aux valeurs). Mesure faite avant le filtre
`P.index(v)` (§4.2).

| tâches de MBPP train | tâches | une boucle verte | première boucle verte juste |
|---|---|---|---|
| toutes | 372 | 128 | 34 |
| sans vert au lot 3 | 185 | 32 | **9** |
| avec un vert au lot 3 | 187 | 96 | 25 |

Par ossature de la première boucle verte (toutes les tâches) : « pli » 16 justes sur 36, « ajout » 8 sur 24, « somme des tours » 3 sur 3,
« filtre » 2 sur 12, « concat » 2 sur 4, « tous » 2 sur 21, « recherche » 1 sur 28. Les ossatures « recherche » et « tous » rendent
surtout des verts faux (trois tests ne disent presque rien d'une condition qui n'est vraie qu'une fois) ; les retirer du concours
retirerait 8 verts rendus, dont 7 faux et 1 juste, sur la collecte de MBPP train : elles sont gardées. **Corps et boucles ensemble, sur
les 185 tâches sans vert : 33 tâches ont un premier vert juste** (26 par les corps, 9 par les boucles, 2 par les deux). 2 à 5 s par
tâche (jusqu'à 8 appels aux compositions de 1 s).

## 5. Le départage du lot 4 (point 4, `departage_lot4.py`)

### 5.1 Le défaut de MBPP 272, refait à la main

À la passe du lot 3, MBPP 272 (« rear element extraction from list of tuples records », trois tests sur des triplets
`(1, 'Rash', 21)`…) a rendu `[x[2] for x in test_list]` (faux sur un tuple de 2 ou 4 éléments) au lieu de `[x[-1] for x in test_list]`
(juste). Aucune tâche de test n'est relue ici : les traits des deux classes sont réécrits à la main d'après le §6.2 du rapport de la
passe (`departage_lot4.cas_272`). Deux causes :
1. **le trait « littéral d'exemple »** (le programme écrit un littéral des assertions absent de l'énoncé : le 2 de `x[2]` est aussi celui
   de `(2, 'Varsha', 20)`) avait un poids POSITIF (+0,48) sur les tâches à trois assertions : recopier un nombre des tests rapportait des
   points ;
2. **le coût** : `compositions.nombre_d_operations` compte le signe moins de `-1` comme une opération ; `x[-1]` coûtait une opération de
   plus que `x[2]` (poids du coût relatif −1,40, le plus fort).

### 5.2 Les corrections

- **Contrainte de signe** : les poids des traits « littéral d'exemple », « littéral d'exemple × tâche à un exemple » et du trait neuf
  « indice littéral » sont tenus ≤ 0 pendant l'apprentissage (gradient projeté : après chaque pas, un poids positif est ramené à 0), pour
  le choix et pour P(juste). Test : sur des données où le trait sépare positivement, le poids appris reste 0 (avec la contrainte) et
  devient positif (sans).
- **Indice littéral** (`indice_litteral`) : le nombre d'indices entiers en dur de valeur absolue ≥ 2 qui ne sont pas des nombres de
  l'énoncé (`x[2]` → 1 ; `x[-1]`, `x[0]`, `x[1]` → 0 ; `L[3:]` avec « the first 3 items » → 0). Sur les données d'entraînement, son poids
  appris est 0 : aucune classe d'entraînement ne le départage ; il reste disponible.
- **Le signe moins ne coûte plus** : le coût d'une classe est diminué du nombre de constantes écrites avec un signe moins
  (`signes_de_constantes`).
- **Un coût comparable pour un corps de plusieurs instructions** (`cout_d_un_corps`) : les opérations de toutes les instructions plus
  une par instruction au-delà de la première ; le lot 2 donnait 99 à tout ce qui n'est pas `return E`.
- **Les traits des sources neuves** : « src_corps », « src_boucles », « instr », « instr_rel », « seule_source_neuve ».

Sur le cas 272 refait à la main : score du lot 3 `x[2]` 3,22 contre `x[-1]` 1,22 ; **score du lot 4 `x[2]` 2,54 contre `x[-1]` 3,47** —
le juste passe devant. Le poids du « littéral d'exemple » sur les tâches à trois assertions est 0 (lot 3 : +0,48) ; sur les tâches à un
exemple il reste négatif (−0,19).

### 5.3 La priorité, et pourquoi

Un seul score sur toutes les classes (« appris4-ensemble ») départage mal les sources neuves contre les anciennes : en validation croisée
sur la collecte de MBPP train avec les deux sources neuves (§6), il rend 108 justes, la règle du lot 2 111. La règle retenue,
**« appris4 » = la priorité** : s'il existe un vert des sources du lot 3 (compositions, effets, composés, recherche), le modèle
« anciennes » (les 14 traits retenus au lot 3 et l'indice littéral, contrainte de signe, signe moins gratuit, appris sur les classes de
ces sources seules) choisit parmi eux ; sinon le modèle « complet » (tous les traits) choisit parmi les verts des sources neuves. Dans le
système, un gagnant venu des seules sources neuves attend en plus la recherche d'I2 (réserve, comme le report du lot 2) : sur MBPP train,
25 tâches n'avaient de vert que par la recherche d'I2, dont 9 justes ; les sources neuves en rendaient 7 justes sur les mêmes tâches. Les
tâches où le lot 3 trouvait un vert gardent donc leur vert (au budget près : la recherche n'a plus que 1 000 − criblés programmes).

### 5.4 La validation croisée (5 plis par identifiant de tâche, ceux du lot 3)

Lecture de la première ligne : sur la collecte du lot 3 sur la fabrique (294 tâches à vert, 204 où un vert est juste), la règle du lot 2
rend 180 justes, le score du lot 3 tel qu'écrit 186 (appris sur ces données : optimiste), la priorité du lot 4 188, un score unique 188.

| collecte | tâches à vert | plafond | règle du lot 2 | score du lot 3 (écrit) | **lot 4, priorité** | lot 4, ensemble |
|---|---|---|---|---|---|---|
| fabrique (lot 3) | 294 | 204 | 180 | 186 | **188** | 188 |
| fabrique à un exemple (lot 3) | 371 | 185 | 130 | 140 | **136** | 133 |
| MBPP train avec corps et boucles (lot 4) | 244 | 139 | 111 | 72 ¹ | **111** | 109 |
| MBPP train à un exemple (lot 3) | 217 | 70 | 52 | 55 | **55** | 52 |
| MBPP train à un exemple avec corps et boucles (lot 4, 199 tâches ²) | 165 | 67 | 36 | 27 ¹ | **38** | 36 |

¹ Sur les seuls verts des sources du lot 3 (le lot 3 n'avait pas les sources neuves).
² La collecte à un exemple a été arrêtée à 199 tâches sur 372 (le juge strict de chaque classe verte, jusqu'à 40 classes par tâche,
la ralentissait à ~4 tâches par minute) ; ses tâches remplacent leur copie du lot 3 pour le modèle « complet » seulement.

Au lot 3, la validation croisée du score du lot 3 donnait, dans le même ordre, fabrique 188, fabrique à un exemple 137, MBPP train 71,
MBPP train à un exemple 55 ; sur les mêmes verts des sources anciennes, le modèle « anciennes » du lot 4 rend 188, 136, 72, 55 : autant,
à une tâche près, avec les deux corrections du §5.2 en plus. Poids du modèle « anciennes »
(unités standardisées) : coût relatif −1,45 ; batterie riche contredite −1,11 ; constantes relatives −0,96 ; relecteur relatif +0,85 ;
littéral recopié −0,60 ; masse relative +0,53 ; « littéral d'exemple » 0 (contraint ; lot 3 : +0,48) ; « littéral d'exemple × un
exemple » −0,19 ; indice littéral 0.

## 6. Le concours avec les deux sources neuves, sur MBPP train (collecte de développement)

La collecte (`departage.py collecter --jeu mbpp-train --k-corps 300 --k-boucles 12 --dossier lot4`, `lot4/concours-mbpp-train.jsonl.gz`)
rejoue le concours du lot 3 (20 compositions, 5 appels d'I1, 10 composés ; bases SANS les références de MBPP train) avec les deux sources
neuves (la tâche retirée de ses propres sources), et juge au juge strict un représentant de chaque classe verte. Elle ne lance pas la
recherche d'I2. Lecture de la première ligne : avec les sources du lot 3 seules, 160 tâches ont un vert au concours, 82 un vert juste ;
avec les sources neuves, 244 et 139.

| MBPP train, 372 tâches, concours seul | sources du lot 3 | avec corps et boucles |
|---|---|---|
| tâches à vert | 160 | 244 |
| tâches où un vert est juste (plafond) | 82 | 139 |
| justes rendus, score du lot 3 | 72 | — |
| justes rendus, règle du lot 2 | 71 | 111 |
| justes rendus, « appris4-ensemble » (validation croisée) | — | 108 |
| **justes rendus, « appris4 » priorité (validation croisée)** | — | **111** |

Ce que la priorité rend, par groupe (modèle final) : sur les 160 tâches à vert ancien, le choix des sources anciennes (72 justes, comme le
lot 3) ; sur les 84 tâches à vert seulement par les sources neuves, 39 justes (46 en ont un). Parmi ces 84, 60 sont des tâches « sans
vert » du §2.1 : **32 justes (23 par les corps, 9 par les boucles), 28 faux** ; 24 avaient un vert de la recherche d'I2 seulement (la
réserve les lui laisse dans le système). Temps du concours par tâche : médiane 1,4 s → 3,4 s, 90ᵉ centile 16 s, maximum 244 s (MBPP train
855, « check for even parity of a given number » : 300 corps criblés, 10 corps verts exécutés sur les 200 entrées tirées ; chaque appel
qui atteint le délai de 0,5 s coûte 0,5 s, la cause n'a pas été relevée tâche par tâche) ; total 1 178 → 3 706 s
pour 372 tâches.

La même collecte sous la forme à un exemple (`exemples.tache_a_un_exemple` : la première assertion seule, écrite dans l'énoncé comme dans
une docstring de HumanEval), arrêtée à 199 tâches sur 372 : 165 tâches à vert (141 avec un vert des sources neuves), plafond 67 ;
justes rendus : règle du lot 2 36, priorité du lot 4 38 (validation croisée), score du lot 3 sur les sources anciennes seules 27. Avec un
seul exemple, une source neuve rend beaucoup de verts faux : 127 verts rendus faux pour 38 justes.

## 7. La fumée du système complet (20 tâches de MBPP validation sans vert)

**Les 20 tâches choisies** parmi les 52 tâches de MBPP validation sans vert (§2.1), à la main, pour couvrir les patrons du §2.2 dans
leurs proportions : « suite sans boucle » MBPP 513, 519, 534, 544, 553, 567, 578, 591 ; « une expression » 536, 596 ; « boucle à
accumulateur » 526, 530, 533, 546, 549, 573, 599 ; « boucle de recherche » 537 ; « conditions sans boucle » 521 ; « while » 589. Même
lancement que la passe (`systeme.py lancer --cote validation --ids … --budget 1000 --temps 90 --ouvriers 2 --dossier lot4`), les deux
l'une après l'autre. Lecture de la première ligne : le témoin (le lot 3) ne rend aucun vert sur ces 20 tâches.

| système | verts | justes stricts | ancien juge | verts faux | s par tâche (médiane) | calcul total (s) |
|---|---|---|---|---|---|---|
| témoin, le lot 3 (`--departage appris --exemples-a-part`) | 0 | 0 | 0 | 0 | 8,5 | 313 |
| **lot 4 (`… --departage appris4 --corps 300 --boucles 12`)** | **6** | **3** | 3 | 3 | 11,1 | 277 |

Les 6 verts sont tous des gagnants des sources neuves en réserve, rendus parce que la recherche d'I2 n'a trouvé aucun vert (fin
« réserve ») ; 0 erreur. Justes : **MBPP 549** (« sum of fifth power of first n odd natural numbers », tests n = 1, 2, 3 → 1, 244, 3369)
par la boucle « somme des tours » `acc = acc + (v + (v - 1)) ** 5` (déduction : tour 2 = 243, tour 3 = 3125, et le tour 1 = 1 lu
directement) ; **MBPP 573** (« product of the unique numbers of a given list ») par le corps de MBPP train 925 (« product of all the
numbers of a given tuple ») muté `list` → `set` ; **MBPP 591** (« interchange the first and last elements in a list ») par le corps de
MBPP train 625 (même énoncé, même nom de fonction : une recopie). Faux : MBPP 521, 546, 589, trois boucles (« recherche » ou « filtre »)
qui passent les trois tests par hasard. Le calcul total baisse (313 → 277 s) malgré le concours plus long : les candidats criblés des corps
et des boucles (300 et plus par tâche) sont pris sur le budget de la recherche d'I2, qui s'arrête plus tôt.

Les deux variantes de la passe ont été exercées à part, pour vérifier qu'elles tournent (pas une mesure) : avec `--refus --seuil-refus 0.2`
sur MBPP 549, 573, 521 : 3 verts, 2 justes, 0 erreur (le faux de 521 n'est pas refusé) ; le contrôle de recopie (`--corps-sources
corpus,fabrique --base-composes …/composes-sans-mbpp.rkyv --base-compositions aucune`) sur MBPP 591 et 549 : 591 n'a plus de vert (son
corps venait de MBPP train 625), 549 garde sa boucle déduite (juste).

## 8. Deux cas concrets réels (MBPP train, la tâche retirée de ses sources)

- **Un succès : MBPP train 682** (« Write a function to multiply two lists using map and lambda function », `mul_list(nums1, nums2)`).
  Aucun vert au lot 3 (les compositions n'écrivent pas `map(lambda …)` à deux listes). Voisins : MBPP train 729 (« add two lists using
  map and lambda function », corps `result = map(lambda x, y: x + y, A, B)` / `return list(result)`) et 618 (« divide two lists… »), score
  22,3 (mots partagés « lists », « map », « lambda », arité 2, sorties de même sorte). Le corps de 729 adapté tel quel rend
  `[5, 7, 9]`, rouge ; la mutation de rang 1 de sa feuille `+` est `*` (lift de « multiply » → `*` : 5,6) : `result = map(lambda x, y: x *
  y, nums1, nums2)` / `return list(result)`, vert, juste au juge strict. Le même mécanisme sur MBPP train 618 part de 682 et change `*`
  en `/` (« divide »).
- **Un échec : MBPP train 636** (« check if roots of a quadratic equation are reciprocal of each other or not », `Check_Solution(a, b,
  c)`, tests `(2, 0, 2) == "Yes"`, `(2, -5, 2) == "Yes"`, `(1, 2, 3) == "No"`, référence `if a == c: return "Yes"`). Voisin : MBPP train
  840 (« roots … numerically equal but opposite in sign », corps `if b == 0: return "Yes" else: return "No"`). La mutation `==` → `<=`
  donne `if b <= 0` : vert sur les trois tests (0 ≤ 0, −5 ≤ 0, 2 > 0), faux au juge strict. La feuille à changer était un NOM
  (`b` → `a`, `0` → `c`) : les mutations de ce lot ne changent ni un nom lu ni un entier en paramètre (« non fait »).
- **Une boucle juste par déduction : MBPP train 634** (« sum of fourth power of first n even natural numbers », tests n = 2, 3, 4 →
  272, 1568, 5664). Ossature « somme des tours » sur `range(1, n + 1)` : la valeur du tour 3 est 1568 − 272 = 1296, celle du tour 4 est
  5664 − 1568 = 4096 ; les compositions trouvent `(v + v) ** 4` sur ces deux couples (4 vient de « fourth ») ; le programme
  `acc = 0` / `for v in range(1, n + 1): acc = acc + (v + v) ** 4` / `return acc` est vert et juste. Le corps de 770 (« … odd natural
  numbers ») muté le trouvait aussi.
- **Une boucle fausse : MBPP train 650** (« check whether the given two arrays are equal or not », `are_Equal(arr1, arr2, n, m)`).
  Ossature « tous » par la grammaire : `for v in arr1: if not (v in arr2): return False` / `return True`, vert sur les tests, faux
  (il ignore les répétitions : `[1, 1, 2]` et `[1, 2, 2]`). Les ossatures « tous » et « recherche » rendent 2 et 1 justes sur 21 et 28
  premières boucles vertes (§4.5).

## 9. La lecture

1. **Le diagnostic contredit l'hypothèse de la mission** : sur les 237 tâches sans vert de train et de validation, le cas le plus
   fréquent n'est pas la boucle à accumulateur (41) mais l'expression de 2 à 5 opérations écrite en une ou quelques lignes (96) ; puis
   les boucles de toutes sortes (81), les conditions (35). Ce qui manque aux listes n'est pas une option absente (28 littéraux absents
   sur 185) mais l'ordre de 2 à 4 étages génériques sur 25 à 60 choix.
2. **Le corps entier d'une fonction qui ressemble est la pièce qui ajoute le plus** : sur les 185 tâches de MBPP train sans vert, 26
   premiers corps verts justes, dont 24 recopiés (et parfois mutés d'une feuille) d'une AUTRE tâche de MBPP train. Ce gain dépend de la
   proximité entre les tâches de MBPP : le contrôle de recopie de la passe dira combien en reste sur le test sans les corps de MBPP
   train. Sur MBPP train, sans les corps de MBPP train, il reste 2 justes sur les 185 tâches sans vert (MBPP train 653 par une fonction
   de nltk, 766 par la fabrique) au lieu de 26.
3. **Les boucles déduites ajoutent peu mais juste là où rien d'autre n'écrit de boucle** : 9 justes sur les 185 (somme des tours,
   ajout sur `range(len(P) - 1)`, compte sous condition) ; leurs verts faux viennent surtout des ossatures sans déduction (« tous »,
   « recherche ») où trois tests ne départagent pas.
4. **Le départage par priorité garde le lot 3 là où il avait un vert et ne rend les sources neuves qu'ailleurs** : sur MBPP train
   (concours seul) 72 → 111 justes en validation croisée ; un score unique sur toutes les classes fait moins bien (108). Le prix : environ
   un vert faux de plus pour un juste de plus sur les tâches sans vert (32 justes, 28 faux).
5. **Le cas 272** est corrigé sur sa réécriture à la main par deux causes retirées (le poids positif du littéral d'exemple, le signe
   moins compté comme une opération) ; le trait « indice littéral » ne reçoit aucun poids des données d'entraînement.

## 10. Pour la passe

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10 --departage appris4 --exemples-a-part --corps 300
--boucles 12`** (`systeme.py lancer` ; fichiers `poc/code_sachable/corps.py` (calque `data/raisonnement/lot4/corps.rkyv`, table
`lot4/mots-valeurs.json`), `boucles.py` (calque `lot4/boucles.rkyv`), `departage_lot4.py` (poids `lot4/departage.json`)).

Mesures proposées, dans les mêmes conditions que la passe du lot 3 (`--budget 1000 --temps 90 --ouvriers 4`, depuis `poc/`) :

    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.systeme lancer --cote test --budget 1000 --ouvriers 4 --dossier <d> \
        --concours --compositions 20 --effets 5 --composes 10 --departage appris4 --exemples-a-part --corps 300 --boucles 12 \
        --sortie test-lot4
    … témoin = le lot 3 : --departage appris --exemples-a-part, sans --corps ni --boucles          --sortie test-temoin-lot3
    … contrôle de recopie : la configuration du lot 4 avec --corps-sources corpus,fabrique \
        --base-composes data/raisonnement/lot2/composes-sans-mbpp.rkyv --base-compositions aucune --sortie test-lot4-sans-mbpp
    … variante : la configuration du lot 4 avec --refus --seuil-refus 0.2                          --sortie test-lot4-refus
    … HumanEval : les deux premières avec --jeu humaneval --cote test

Le contrôle de recopie retire les corps de MBPP train (source « mbpp » du calque `corps`), les composés tirés de ses références et la
table des compositions d'I5 ; il garde trois connaissances tirées de MBPP train sans aucune expression entière : les comptes de forme
des boucles (`boucles.rkyv`), les lifts mot → feuille (`mots-valeurs.json`) et `compositions/frequences.json`.

Coût attendu : le criblage des corps prend 0,1 à 0,3 s par tâche ; les boucles 2 à 5 s (jusqu'à 8 appels aux compositions de 1 s) ;
la collecte sur MBPP train a pris 3,4 s par tâche en médiane pour le concours seul (1,4 s au lot 3) ; la fumée 11,1 s par tâche en médiane pour le système
complet (témoin 8,5 s) et moins de calcul total (277 contre 313 s), la recherche d'I2 ayant moins de budget.

## 11. Non fait

- Aucune mesure sur MBPP test ni HumanEval.
- Les mutations d'un NOM lu (`b` → `a`, MBPP train 636) et d'un entier en paramètre ; les mutations de deux feuilles.
- Le juge de ligne d'I7 n'est pas branché (§4.4) ; la déduction n'a pas été vérifiée contre les traces d'I7 des références (ce que la
  mission appelait « traces d'I7 à l'entraînement ») : elle est vérifiée par la sortie, programme par programme.
- Les ossatures des boucles imbriquées, des `while`, des boucles à deux accumulateurs (MBPP train 619 : chiffres d'un côté, lettres de
  l'autre) ; les conditions sans boucle (35 tâches) n'ont que les corps.
- La collecte de la fabrique avec les sources neuves (le modèle « complet » a vu les sources neuves sur MBPP train seulement).
- Les corps sont lus dans les fonctions du corpus (jeu court de C4, lui-même tiré des bases `code-*.rkyv`, et fabrique d'I4), pas
  directement dans les bases `code-*.rkyv` (même pont manquant qu'au lot 2 et à I5 : une forme D138 ne s'instancie pas en texte).
- Le coût des verts lents (boucles sur `range(n)` avec un n tiré de l'ordre du milliard) n'est pas borné : jusqu'à 244 s de concours
  pour une tâche de la collecte.
- La réduction du budget de la recherche d'I2 par les candidats criblés (300 + boucles) n'est pas mesurée : un vert de la recherche
  au-delà du rang ~700 est perdu.

## 12. À takalaya

- **Une lecture inverse des liens comptés, bornée à un calque** : « les nœuds du calque `corps` liés par `mot` à l'une de ces notions,
  avec la somme pondérée des comptes » ; aujourd'hui l'index inverse mot → corps est reconstruit en Python à chaque processus (3 398
  corps, 0,06 s par processus : peu, mais le classement des voisins se calcule en Python au lieu d.être lu dans takalaya).
- **Un composé à trous** (déjà demandé par I5) : un corps dont une feuille est une vraie place libre permettrait de ranger « le corps de
  729 avec son opérateur en trou » une fois, et de lire les valeurs prises à cette place (`form_place_values`) au lieu de les muter en
  Python.
- **Les effets rangés sur le composé** (décision 3) : le lien `vert_juste` d'un corps vers les tâches où il a été vert et juste n'est pas
  encore écrit ; il donnerait au départage la fréquence de succès d'un corps.
- **Un index par partie** sur le calque `boucles` : « les composés dont la partie `itérable` vaut X » (la coopération ossature /
  itérable du §4.3), aujourd'hui une boucle Python sur 676 formes.

## 13. Fichiers et commits

- Code : `poc/code_sachable/diagnostic_lot4.py`, `corps.py`, `boucles.py`, `departage_lot4.py` ; modifiés `concours.py` (sources
  « corps » et « boucles », criblés au budget, réserve), `departage.py` (collecte avec les sources neuves, `--dossier`, règle « appris4 »
  déléguée), `systeme.py` (options `--corps`, `--boucles`, `--corps-sources`, règle « appris4 ») ; test
  `poc/tests/test_raisonnement_lot4.py` (8 tests ; la suite `-k "sachable or solveur or marcheur_code or raisonnement"` : 88 verts,
  3 sautés).
- Données (`poc/data/raisonnement/lot4/`) : `diagnostic.json` ; `corps.rkyv`, `mots-valeurs.json` ; `boucles.rkyv` ; mesures
  `corps-train-k300.{jsonl,bilan.json}`, `boucles-train.{jsonl,bilan.json}`, `corps-train-k300-sans-mbpp.{jsonl,bilan.json}` ; collectes
  `concours-mbpp-train.jsonl.gz`, `concours-mbpp-train-un-exemple.partiel.jsonl.gz` (199 tâches ; les morceaux de la
  collecte arrêtée gardés en `.part*.jsonl.gz.arrete`) ; modèle `departage.json` (« anciennes », « complet », validation croisée) ; fumées
  `fumee-*.jsonl`, `fumee-*.bilan.json`.
- Scripts d'analyse (hors dépôt) : `/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/lot4/`
  (`rangs.py`, `collecte.py`, `variantes.py`, `recherche_contre_neuves.py`).
- Commits : 81ef90b, a313ede, 91dfa68, et ceux de ce rapport.
