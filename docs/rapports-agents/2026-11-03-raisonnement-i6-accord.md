# I6 de PLAN-RAISONNEMENT : choisir entre les verts par l'accord et par une batterie d'assertions propres (3 novembre 2026)

Agent : I6 (Opus). Code neuf : `poc/code_sachable/accord.py` ; test : `poc/tests/test_raisonnement_accord.py` (5 tests, verts).
Données : `poc/data/raisonnement/i6-accord/`. Aucun fichier existant de `poc/code_sachable/` modifié ; rien dans `takalaya/`,
`poc/pilote/`, `poc/reflexion/`.

**PRÊT POUR LA PASSE : `choisir_vert(tache, verts, bac, regle="batterie")` (défaut ; `regle="premier"` = l'ancien comportement),
`poc/code_sachable/accord.py`** — verts de la recherche d'I2 obtenus par `BacQuiContinue`, ceux du solveur de l'énoncé par
`verts_max = 10**9` (interface en tête du fichier).

État : fait pour la conception et les tests unitaires. Changement de méthode en cours de route (décision de l'utilisateur, 20 h 45 : une
seule passe de tests à la fin) : les deux collectes lancées sur MBPP test ont été arrêtées (voir §4), la règle « batterie » n'a été
mesurée que sur MBPP validation.

## 0. De quoi il s'agit

**Un vert** est un programme qui passe les 3 assertions visibles d'une tâche de MBPP (protocole A). **Un juste** est un vert que le
juge strict de C4c déclare égal à la référence sur ~260 entrées tirées. **Un dégénéré** est un vert qui n'est pas juste. Exemple réel,
MBPP 20 (« dire si un nombre est un nombre de Woodall », tests `is_woodall(383) == True`, `(254) == False`, `(200) == False`) :
`return x // 383` rend 1, 0, 0, que Python juge égaux à True, False, False. Le solveur s'arrête au premier vert ; C4c et I2 ont mesuré
que plus de la moitié des verts sont dégénérés (I2 : 65 sur 117 à 10 000 programmes).

Le juge strict ne peut pas servir à choisir : il compare à la référence, qu'on n'a pas au moment de répondre. I6 choisit donc parmi les
verts avec deux sources qui n'utilisent que l'énoncé et les 3 tests visibles :

1. **L'accord** (l'équivalent du vote des grands modèles, « self-consistency ») : chaque vert est exécuté sur ~110 entrées tirées des
   seuls tests visibles ; deux verts qui rendent la même chose sur toutes ces entrées forment **un groupe de comportement** ; on rend un
   programme du groupe le mieux soutenu.
2. **La batterie** (l'équivalent des tests que les grands modèles écrivent eux-mêmes, méthode type CodeT) : le système écrit ses propres
   assertions à partir de l'énoncé et des 3 tests visibles, et garde les verts qui les contredisent le moins.

## 1. Ce qui a été construit

### 1.1 Les entrées tirées sans la référence

Le générateur du juge strict (`juge_strict.entrees_generees`) est appliqué à une copie de la tâche dont on a retiré les assertions
« challenge » et les exemples cachés, avec une autre graine (identifiant + « #i6 »). Seuls les appels sont gardés, jamais une sortie.
MBPP 12 (`sort_matrix(M)`) : 112 appels, dont les 3 des tests, des voisins (`sort_matrix([[1, 1, 1], [2, 4, 5], [1, 2, 3]])`, liste
retournée) et des tirés (`sort_matrix([[1, 2, 3], [2, 4, 5], [4, 5], [1, 1, 1]])`, une ligne de 2 éléments). Le test
`test_raisonnement_accord_entrees_sans_assertions_cachees` vérifie qu'ajouter une assertion cachée à la tâche ne change pas le tirage.

### 1.2 Le comportement, le groupe, et pourquoi compter les verts ne marche pas

Le comportement d'un vert = la liste de ses sorties sur ces entrées, chaque sortie ramenée à une clé qui suit l'égalité de Python (`True`
et `1` ont la même clé ; une exception, quelle qu'elle soit, a la clé « ! »).

Le premier essai, « le groupe le plus nombreux », ne change rien (§2.1). La cause se lit sur MBPP 404 (« le minimum de deux nombres »,
solveur de l'énoncé, 1 000 programmes) : 24 verts, 14 dans le groupe « rendre a » (faux : les trois tests ont a ≤ b) et 10 dans celui de
`min(a, b)` (juste). Le groupe faux est plus nombreux parce que la recherche produit des **variantes d'écriture** d'un même programme :
`v1 = b - b` / `return a`, `v1 = b + 2` / `return a`, `v1 = b * b` / `return a`… Le vote des grands modèles suppose des réponses tirées
indépendamment ; une recherche meilleur d'abord, elle, énumère les voisins du programme qu'elle vient d'essayer, et la taille d'un groupe
mesure combien de variantes la grammaire permet, pas combien de fois la réponse a été trouvée.

D'où **la forme réduite** (`forme_reduite`) : au niveau du corps, couper ce qui suit le premier `return` ; retirer une affectation dont
le nom n'est plus lu (`v1 = b - b` disparaît ; `v1 = x.sort()` devient `x.sort()`, l'appel pouvant avoir un effet) ; remplacer `nom = E`
puis `return nom` par `return E`. MBPP 404 : les 14 verts « rendre a » ont 5 formes réduites (`return a`, `return a + 0`, `return a // 1`,
`return min(a, a)`, `min(b, b)` / `return a`) ; les 10 de `min` en ont 8 (`return min(a, b)`, `return min(b, a)`, `return min(b, a, b)`…).
La règle « accord_formes » prend le groupe qui a le plus de formes distinctes.

**Le relecteur** (`noms_de_l_enonce`) compte les noms du programme que l'énoncé nomme (un mot d'au moins 3 lettres préfixe du nom ou
l'inverse). MBPP 12 (« sort a given matrix in ascending order according to the sum of its rows ») : `sorted(M, key=sum)` → 2 (`sorted`
~ « sort », `sum`) ; `sorted(M, key=sorted)` → 1.

### 1.3 La batterie : des assertions écrites par le système

Une **propriété** est une promesse de l'énoncé vérifiable sans connaître la sortie juste. Le catalogue (`_proprietes_possibles`) : la
sortie est une permutation de l'entrée ; elle est croissante (ou décroissante) ; croissante selon une clé nommée par l'énoncé (`sum`,
`len`, `max`, `min`, `abs`, premier / deuxième / dernier élément) ; sans doublon ; ses éléments viennent de l'entrée ; elle est un des
arguments ; elle est ≤ (ou ≥) toutes les valeurs d'entrée ; c'est un entier ≥ 0 ; elle est en minuscules (majuscules). Chaque propriété
est **annoncée** par des mots de l'énoncé (« sort », « ascending », « ordered » → croissante ; « minimum », « smallest » → minimum et
appartenance ; « unique », « distinct » → sans doublon ; « count », « number of » → entier ≥ 0…).

**La batterie d'une tâche** (`batterie`) = les propriétés annoncées que les 3 couples visibles (entrée, sortie attendue) vérifient
tous (au moins 2 où elle s'applique). Cette seconde condition retire une propriété mal annoncée. MBPP 12 : « croissante » (lignes en
ordre lexicographique) est annoncée par « ascending », mais le 3ᵉ test attend `[[2, 1, 4], [6, 4, 3], [5, 8, 9]]`, pas en ordre
lexicographique : retirée ; « croissante selon sum » (sommes 7, 13, 22) est vérifiée par les trois : gardée. Batteries obtenues :
- MBPP 12 → permutation, croissante selon sum ;
- MBPP 341 (« convert the given set into ordered tuples ») → permutation, croissante ;
- MBPP 404 → minimum, appartenance ;
- MBPP 152 (« sort the given array by using merge sort ») → permutation, croissante ;
- MBPP 20, 118 → rien (« check if the given number is woodball », « convert a string to a list » n'annoncent aucune propriété du
  catalogue ; pour MBPP 20 reste le type : les tests attendent des booléens, `x // 383` rend des entiers).

La batterie s'écrit en assertions Python lisibles (`assertions_de_la_batterie`), par exemple, pour MBPP 404 :
`r = minimum(8, 2); a = (8, 2); assert r <= min(a)` et `assert r in a`. Une **violation** = une entrée tirée où un vert rend une valeur
qui contredit une propriété de la batterie : `return a` sur `minimum(8, 2)` rend 8 > 2.

### 1.4 La règle par défaut, « batterie »

1. Garder les verts qui ont le moins de violations ;
2. parmi eux, ceux dont les sorties ont la sorte que les tests visibles attendent sur au moins 90 % des entrées (booléen si les tests
   comparent à `True` / `False`) ;
3. parmi eux, le groupe qui a le plus de formes réduites distinctes ; à égalité, celui dont un programme a le plus haut score du
   relecteur ; puis celui trouvé le plus tôt ;
4. dans le groupe, le programme le plus simple (le moins de nœuds d'arbre), puis le premier trouvé.

Chaque filtre est ignoré s'il retirerait tous les verts. Les autres règles restent disponibles par `regle=` (liste `REGLES`) :
« premier », « accord » (le plus nombreux), « accord_logpτ » (poids exp(logp / τ)), « accord_critique » (poids = probabilité du
critique de C4c, ses traits calculés sur nos entrées), « accord_moyen » (accord par entrée sans groupement exact), « accord_proches »,
« accord_formes », « relecteur », « relecteur_accord_formes », « batterie_<règle> ».

### 1.5 Faire continuer la recherche d'I2 sans toucher à son code

La recherche d'I2 (`recherche_valeurs.solveur_valeurs`) s'arrête au premier vert dans une fonction interne. `BacQuiContinue` enveloppe le
bac : il exécute les tests sans arrêt au premier vert, numérote chaque programme dans l'ordre d'envoi (le même ordre que le compteur
`essayes` de la recherche), relève chaque vert avec son log-score (lu dans le lot de la boucle appelante), et le rend « rouge » à la
recherche, qui continue jusqu'au budget. Vérifié par `test_raisonnement_accord_bac_qui_continue` : sur MBPP 12, le premier vert relevé
est celui que la recherche rend seule, au même rang (5ᵉ programme). Sur MBPP 12 à 1 000 programmes, la recherche d'I2 donne ainsi 28 verts
au lieu d'un.

## 2. Les chiffres

### 2.1 Solveur de l'énoncé, verts de C4c (budget 1 000, mesuré avant le changement de méthode)

Les verts viennent du fichier de C4c `verts-solveur-enonce-<côté>-b1000.etiquete.jsonl` (mode « tous les verts », aucun plafond atteint
à 1 000 programmes ; verdict du juge strict déjà donné par vert). Le **plafond** = nombre de tâches où au moins un vert juste a été
trouvé dans le budget : aucun choix ne peut faire mieux.

Lecture de la ligne « MBPP test » : 69 tâches ont un vert dans les 1 000 premiers programmes ; le premier vert est juste pour 35 ; le
plafond est 37 ; « accord » (le groupe le plus nombreux) donne 35 ; « accord_formes » 36 (gagne MBPP 404) ; « relecteur_accord_formes »
37 (gagne MBPP 12 et 404, perd rien).

| jeu (budget 1 000) | tâches à vert | premier vert | accord | accord_formes | accord_formes_relecteur | relecteur_accord_formes | plafond |
|---|---|---|---|---|---|---|---|
| MBPP train | 46 | 27 | 27 | 27 | 27 | 27 | 27 |
| MBPP validation | 11 | 7 | 7 | 7 | 7 | 7 | 7 |
| MBPP test | 69 | 35 | 35 | **36** | 36 | **37** | 37 |

Ancien juge, MBPP test : premier 42, accord_formes 43. Les autres variantes sur MBPP test à 1 000 : pondération par le log-score
(τ = 2 ou 8), filtre de type, filtre des littéraux recopiés, vote pondéré par le critique de C4c, groupes sur les entrées proches : 35
partout (aucune ne change le choix) ; « accord_moyen » 34 (perd MBPP 118 : `string.split(' ')` juste, `string.split()` faux, deux verts,
un groupe chacun ; le vert juste n'est pas le plus « accordé »). À 10 et 100 programmes, seul le vote pondéré par le critique gagne une tâche (MBPP 12 : 8 → 9 et 20 → 21).

Lecture :
1. **Il n'y a presque rien à gagner en choisissant** sur ces verts : plafond 37 contre 35 sur test, plafond = premier sur train et
   validation. Seules 4 tâches de test mêlent justes et dégénérés (MBPP 12, 118, 152, 404) ; dans 152 et 118 le premier vert est déjà
   juste. Le défaut principal n'est pas le choix mais l'absence de vert juste (32 tâches de test sur 69 n'ont que des dégénérés).
2. **Le vote nu ne marche pas sur une recherche** : sur MBPP 12 (5 verts faux contre 4 justes) et MBPP 404 (14 contre 10), le groupe le
   plus nombreux est le faux, à cause des variantes d'écriture (§1.2). Compter les formes réduites corrige MBPP 404, pas MBPP 12 (le
   groupe faux a 2 formes, `sorted(M, key=sorted)` et `sorted(M)` / `return sorted(M, key=sorted)`, le juste 1).
3. Les règles « accord_formes » et « relecteur » ont été conçues après avoir lu MBPP 12 et 404 dans le rapport de C4c : le 36 et le 37 de
   test sont donc des chiffres réglés sur les cas qu'ils gagnent, pas une mesure indépendante.

### 2.2 La batterie, fumée sur MBPP validation (11 tâches à vert, solveur de l'énoncé, 1 000 programmes)

Toutes les règles, batterie comprise, donnent 7 justes au juge strict pour un plafond de 7 (le premier vert est déjà le bon partout où
un juste existe). La batterie est active (au moins une propriété gardée) sur 5 tâches sur 11 : MBPP 516 (permutation, croissante,
sous-ensemble), 517 (maximum, appartenance), 550 (maximum, appartenance), 551 (sous-ensemble). MBPP 550 (« find the maximum element in a
sorted and rotated array ») : son seul vert, faux au juge strict, viole la batterie sur 11 entrées tirées — la batterie voit le défaut
sans la référence (c'est un signal de refus, non branché : §5).

Même fumée avec la recherche d'I2 (λ = 4, λ_o = 4) derrière `BacQuiContinue`, les 13 tâches de validation où elle a un vert à 1 000
programmes : 195 verts collectés en 384 s ; premier vert 7 justes au juge strict (le chiffre d'I2 sur la validation), toutes les règles
7, plafond 7 : la chaîne collecte → comportements → batterie → choix → juge fonctionne sur les verts d'I2, rien à gagner sur ce jeu.

Tests unitaires (verts écrits à la main avec les programmes réels relevés par C4c et I2) : la batterie choisit le juste sur les quatre
cas où un dégénéré vient en premier — MBPP 12 (`sorted(M, key=sum)` contre `key=sorted`), MBPP 341 (`tuple(sorted(s))` contre
`tuple(set(s))` : dans le test, le groupe faux a 2 verts et le juste 1, l'accord nu prendrait le faux), MBPP 404 (`min(a, b)` contre `a + 0`,
`a // 1`, `a`), MBPP 152 (`sorted(x)` contre `sorted(set(x))`) ; le juste a 0 violation, les dégénérés au moins une.

### 2.3 Ce qui n'a pas été mesuré

La règle « batterie » n'a pas été mesurée sur MBPP test ni sur HumanEval (décision de l'utilisateur : une seule passe de tests, lancée par
l'agent d'assemblage). Les collectes « tous les verts » sur MBPP test ont été arrêtées à 20 h 45 par pid, sans mesure de ce qu'elles
avaient écrit : recherche d'I2 à 1 000 programmes, 36 tâches sur 93 (`verts-valeurs-mbpp-full-test-b1000.part0.jsonl`) ; solveur de
l'énoncé à 10 000 programmes, 22 tâches sur 108 (`verts-enonce-mbpp-full-test-b10000.part0.jsonl`). Le chiffre « accord contre premier
vert » sur la recherche d'I2 (46 au premier vert à 1 000 programmes) reste à faire dans la passe.

## 3. Deux cas concrets

### 3.1 Un succès : MBPP 404, « find the minimum of two numbers », `def minimum(a, b):`

Tests visibles `minimum(1, 2) == 1`, `minimum(-5, -4) == -5`, `minimum(0, 0) == 0` : a ≤ b dans les trois. Solveur de l'énoncé,
1 000 programmes : 24 verts. Le premier (54ᵉ programme) est `return a + 0`, faux au juge strict ; `return min(a, b)` arrive au 324ᵉ.
- Premier vert, accord nu : `return a + 0` (groupe « rendre a », 14 verts contre 10).
- accord_formes : `return min(a, b)` (8 formes réduites contre 5), juste.
- batterie : la batterie garde « minimum » (`r <= min(a)`) et « appartenance » (`r in a`) ; sur l'entrée tirée `minimum(8, 2)`, les 14
  « rendre a » rendent 8 et violent « minimum » ; les 10 `min` n'ont aucune violation ; le plus simple, `return min(a, b)`, est rendu.

### 3.2 Un échec de l'accord, rattrapé par la batterie : MBPP 12, « sort a given matrix in ascending order according to the sum of its rows »

Solveur de l'énoncé, 1 000 programmes : 10 verts, 3 groupes. Groupe faux : `return sorted(M, key=sorted)` (4ᵉ programme), `v1 =
sorted(M, key=sorted)` / `return v1`, `M = sorted(M, key=sorted)` / `return M`, la même chose suivie de code mort, et `v1 = sorted(M)` /
`return sorted(M, key=sorted)` (5 verts, 2 formes réduites). Groupe juste : `return sorted(M, key=sum)` (6ᵉ programme) et ses 3
variantes (4 verts, 1 forme). Troisième groupe : `v1 = sorted(M)` / `return sorted(v1, key=sorted)` (1 vert, faux). Sur les 3 entrées visibles les deux groupes rendent les sorties attendues ; sur l'entrée tirée
`[[1, 2, 3], [2, 4, 5], [4, 5], [1, 1, 1]]`, `key=sum` rend `[[1, 1, 1], [1, 2, 3], [4, 5], [2, 4, 5]]` (sommes 3, 6, 9, 11) et
`key=sorted` rend `[[1, 1, 1], [1, 2, 3], [2, 4, 5], [4, 5]]` (sommes 3, 6, 11, 9).
- Accord nu et accord_formes : le groupe faux (plus de verts, plus de formes). Échec.
- relecteur_accord_formes : `sorted(M, key=sum)` (2 noms de l'énoncé contre 1), juste.
- batterie : « croissante selon sum » est violée par `key=sorted` sur cette entrée (11 > 9) et pas par `key=sum` : juste (test unitaire).

## 4. La lecture

1. **L'accord par comportement seul ne sépare pas les verts d'une recherche** : la taille des groupes reflète la grammaire, pas
   l'indépendance des réponses. Compter les formes réduites rend le vote utile dans un cas (MBPP 404), pas dans l'autre (MBPP 12).
2. **La batterie apporte ce que l'accord n'a pas : une information sur la sortie voulue hors des 3 tests**, prise dans l'énoncé
   (« ascending … sum of its rows », « ordered », « minimum ») et contrôlée par les tests visibles. Elle tranche les quatre cas mêlés
   connus. Sa limite : un énoncé qui n'annonce aucune propriété du catalogue (MBPP 20 « woodball », MBPP 118 « split a string ») ;
   elle n'aide alors que par le type.
3. **Le gain possible du choix reste petit sur ces recherches** (plafond 37 contre 35 à 1 000 programmes pour le solveur de l'énoncé) :
   le levier principal reste de trouver un juste. La batterie peut servir aussi en amont (couper une branche qui la viole, comme I2 coupe
   sur exception) et en aval (refuser quand tous les verts la violent : MBPP 550).

## 5. Non fait

- Mesure de la batterie et de l'accord sur MBPP test entier et HumanEval, pour le solveur de l'énoncé et la recherche d'I2, à 1 000 et
  10 000 programmes (laissé à la passe de tests unique).
- Le refus (« pas de réponse ») quand le vert choisi viole la batterie : l'information est rendue (`violations`, `violations_min_max`),
  la décision n'est pas branchée.
- La batterie dans la recherche (coupe d'un programme partiel ou complet qui la viole avant le juge).
- Propriétés à deux arguments (sortie = concaténation, `len(r) == n`), et propriétés apprises (lire dans MBPP train quelles propriétés
  les références vérifient pour quels mots de l'énoncé, au lieu d'un catalogue écrit à la main).

## 6. À takalaya

- Les propriétés d'une tâche (« croissante selon sum », « minimum ») sont des faits sur la sortie attendue ; rangées dans la version de la
  tâche, elles seraient lisibles par la recherche (coupe) et par le refus, et versionnées avec les essais.
- Le calque des effets d'I1 range déjà des propriétés par opération (même contenu, ordre croissant, rend un booléen) : la batterie en
  est la contrepartie côté tâche ; une lecture « opérations dont l'effet satisfait ces propriétés » relierait les deux.

## 7. Fichiers, commandes, commits

- Code : `poc/code_sachable/accord.py` (entrées sans référence, comportements, formes réduites, relecteur, batterie, `Choix`,
  `choisir_vert`, `BacQuiContinue`, collecte, mesure). Tests : `poc/tests/test_raisonnement_accord.py`.
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m code_sachable.accord collecter --source valeurs|enonce --cote test
  --budget 1000 --seulement-verts-de <fichier de la recherche>` ; `… accord mesurer --verts <fichier de verts> --nom <nom> --budgets
  10,100,1000`.
- Données : `poc/data/raisonnement/i6-accord/` (`enonce-{train,validation,test}-b1000.*`, `fumee-validation-enonce-b1000.*`,
  `fumee-verts-valeurs-validation-b1000.jsonl` et sa mesure, les deux collectes de test interrompues `*.part0.jsonl`).
