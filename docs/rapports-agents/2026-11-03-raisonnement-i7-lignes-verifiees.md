# I7 de PLAN-RAISONNEMENT : vérifier chaque ligne contre une valeur intermédiaire (3 novembre 2026, soir)

Agent : I7 (Opus). Code neuf : `poc/code_sachable/traces.py` (les traces de référence), `poc/code_sachable/verif_lignes.py` (le
prédicteur, le juge de ligne, le vérificateur dans la recherche, la fumée). Tests : `poc/tests/test_raisonnement_traces.py` (4),
`poc/tests/test_raisonnement_verif_lignes.py` (4). Données : `poc/data/raisonnement/i7-lignes-verifiees/`. Aucun module existant modifié
(`recherche_valeurs.py`, `recherche_blocs.py`, `effets.py`, `accord.py`, `lignes.py`, `compositions.py`, `boucle.py`, `systeme.py`) ;
rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`. Aucune mesure sur MBPP test ni HumanEval (règle de 20 h 45).

## 0. Chiffres bruts

(rempli plus bas, §2 à §4)

## 1. De quoi il s'agit

**Le défaut visé** (décision 2 de l'utilisateur, 20 h 45) : la recherche d'I2 (`recherche_valeurs.py`) exécute chaque début de programme
sur les entrées visibles et range la branche par la proximité de ses variables à la SORTIE FINALE. Une ligne intermédiaire juste peut
être loin de la sortie. Cas réel, MBPP 18 (`remove_dirty_chars("probasscurve", "pros")` doit rendre `'bacuve'`) : la référence commence
par `count = get_char_count_array(second_string)` (une liste de 256 compteurs), puis `str_list = str_to_list(string)` (la liste des 12
caractères) ; ni l'une ni l'autre ne ressemble à `'bacuve'` (proximité d'I2 : 0, sorte différente). L'utilisateur veut que chaque ligne
soit vérifiée contre la valeur intermédiaire qu'elle doit produire, et que la comparaison porte sur des VALEURS, pas des textes
(`v1 = E` puis `return v1` doit passer comme `return E`).

**Trois pièces** :
1. **les traces de référence** (`traces.py`) : chaque référence connue côté entraînement est exécutée dans le bac, instruction par
   instruction, sur les entrées de ses tests ; après chaque instruction, la valeur de chaque nom écrit et ses propriétés sont
   enregistrées ;
2. **le prédicteur de valeur intermédiaire** (`verif_lignes.Predicteur`) : à partir de l'énoncé, des exemples visibles et du programme
   partiel, la probabilité de chaque propriété de la valeur que la prochaine ligne produit ; plus la **remontée** (une opération connue
   mène-t-elle de cette valeur à la sortie ?) ;
3. **le vérificateur de ligne** (`verif_lignes.AvecVerifLignes`, `brancher`) : dans la recherche, chaque ligne exécutée est notée par
   l'accord entre sa valeur réelle et la valeur attendue ; s'y ajoutent un **juge de ligne** appris (`JugeDeLigne`, §4.2) et la batterie
   d'I6 sur les verts.

## 2. Les traces de référence

### 2.1 Ce qu'une trace contient

Cas réel, MBPP 12 (`sort_matrix`, référence `result = sorted(M, key=sum)` puis `return result`), entrée
`[[1, 2, 3], [2, 4, 5], [1, 1, 1]]`, sortie attendue `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` :
- pas 1, instruction 0, sorte « après » : `result` = `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`, sorte « l » (liste), longueur 3, empreinte
  `f704fae849a0`, code des propriétés `111100-01110100--` ;
- pas 2, instruction 1, sorte « retour » : `__ret`, même valeur, même empreinte.

**Le code des propriétés** : un caractère par propriété (« 1 » vraie, « 0 » fausse, « - » ne s'applique pas), dans l'ordre de
`traces.PROPRIETES`. Ce sont les relations de la valeur v à la sortie attendue y de la même entrée (égale ; même sorte ; même longueur ;
même contenu dans un autre ordre ; élément de y ; contient y ; **à un pas** de y) et à l'entrée principale a (égale à un argument ; même
longueur ; même contenu ; sous-ensemble ; élément de a) et des propriétés propres (croissante, décroissante, vide, ≥ 0, entier). Elles
reprennent celles d'I1 (`effets.PROPRIETES` : même contenu, croissant, élément de l'entrée…) et d'I6 (permutation, appartenance,
compte ≥ 0). Le code ci-dessus se lit : égale à la sortie, même sorte, même longueur, même contenu que la sortie ; pas un élément de y ;
pas égale à un argument ; même longueur et même contenu que M (une permutation de M) ; croissante au sens de Python (les lignes
`[1, 1, 1] ≤ [1, 2, 3] ≤ [2, 4, 5]`), pas décroissante, pas vide.

**« À un pas »** (la remontée par le calque des effets) : une des 38 opérations à un argument de `OPS_UN_PAS` (prises dans le catalogue
d'I1 : `len`, `sum`, `max`, `sorted`, `''.join`, `[::-1]`, `set`, `str`…) rend exactement y à partir de v. Exemple :
`v = [3, 1, 2]`, `y = 6` → vraie, par `sum`.

**Une boucle** : pour `acc = []` / `for x in nums: acc.append(x * x)` / `return acc` sur `nums = [1, 2, …, 8]`, la trace compte
`{"0a": 1, "1t": 8, "2a": 8, "1f": 1, "3r": 1}` (8 tours, 8 exécutions de `append`) ; les 6 premières exécutions de chaque instruction
sont écrites, les suivantes comptées ; le pas « fin de bloc » (`1f`) porte l'accumulateur entier `[1, 4, 9, 16, 25, 36, 49, 64]`.
Une fonction récursive (`fact(5)`) n'écrit que les pas de son exécution la plus extérieure (test `test_raisonnement_traces_boucle_et_recursion`).

Les propriétés sont calculées DANS le fils du bac par un seul texte Python (`traces.AIDE_PROPRIETES`), le même pour les traces et pour la
recherche : une ligne de la recherche et une ligne de la référence sont comparées par les mêmes codes et les mêmes empreintes (celle
d'I2, `recherche_valeurs.AIDE.__emp`), donc sur des valeurs.

### 2.2 Ce qui a été tracé

Format (pour C6) décrit en tête de `traces.py` : `traces-<source>.jsonl.gz`, une ligne par programme (`instructions`, puis
`executions` avec leurs `pas`). Lecture : `traces.lire_traces(source)`, `traces.lire_proprietes(code)`.

| source | programmes | entrées tracées | pas écrits | références sans exception |
|---|---|---|---|---|
| MBPP train + prompt | 382 | 1 144 | 10 334 | 380 |
| MBPP validation | 90 | 270 | 3 221 | 90 |
| fabrique d’I4 (fonctions du corpus) | 3 056 | 39 728 | 144 700 | 3 050 |
| corpus-io de C2 (fonctions courtes à entrées) | 248 (16 en erreur) | 710 | 2 578 | 231 |

Lecture de la ligne « fabrique d'I4 » : les 3 056 programmes distincts de la fabrique, chacun sur ses 3 entrées visibles et au plus 10
cachées (39 728 exécutions), ont donné 144 700 pas écrits ; 52 exécutions finissent sur une exception. Temps : 91 s pour tout, un
processus. Premier passage : 49 programmes de la fabrique et 22 de corpus-io en `MemoryError` au chargement — le fils du bac gardait la
mémoire d'une référence précédente (borne 2 Go) ; corrigé par un second essai sur un fils neuf (1 seul second essai au deuxième passage).
Restent en erreur dans corpus-io : 8 sans entrée lisible, 8 dont le module de contexte manque (`ModuleNotFoundError`).

**Les fonctions courtes du corpus de C4** (`corpus-court`, 12 000 fonctions) n'ont aucune entrée (aucun test) : elles ne se tracent pas
sans en générer ; celles qui ont pu en recevoir sont exactement les 3 056 de la fabrique d'I4 (même critère, entrées générées et
pureté vérifiée par I4). Non tracées : les 8 420 variantes de MBPP train de la fabrique (mêmes programmes que MBPP train, autres
entrées).

## 3. Le prédicteur de valeur intermédiaire

### 3.1 Ce qu'il lit et ce qu'il prédit

**Le contexte d'une tâche** = ce que le solveur sait sans la référence : la sorte de la sortie attendue, la sorte de l'entrée principale,
la **relation entrée → sortie** des trois exemples visibles (9 propriétés : « 1 » vraie sur les trois exemples, « 0 » fausse sur les
trois, « - » sinon) et la classe de mots de l'énoncé (14 classes : « tri », « compte », « somme », « max »…). MBPP 12 (« sort a given
matrix in ascending order according to the sum of its rows ») : sortie liste, entrée liste, relation « même longueur, même contenu
que l'entrée » vraie, « égale à l'entrée » fausse, mot « tri ».

**Le pas** = une instruction du corps au niveau 0 : sa sorte (« affecte » `x = …`, « augmente » `x += …`, « mute » `x.append(…)`, « bloc »
for / while / if, valeur lue à la fin du bloc) et son rang (0, 1, 2 et plus). Le programme partiel entre par là : la ligne à vérifier
est la dernière instruction du début de programme, et son rang est le nombre de pas avant elle.

**La prédiction** : pour chaque propriété de `traces.PROPRIETES` et chaque sorte de valeur, la probabilité qu'elle soit vraie sur la
valeur écrite par ce pas. C'est une **table de comptes** (143 722 comptes, appris en 4 s), avec repli : on lit le niveau le plus précis
(contexte entier + pas + rang) ; s'il a moins de 15 pas d'entraînement pour cette propriété, le niveau suivant (sans la classe de mots),
etc., jusqu'au niveau « sorte du pas seule ». Appris sur les traces côté entraînement : MBPP train et prompt (628 pas), corpus-io (261),
fabrique d'I4 (2 739 pas de niveau 0 : la plupart de ces fonctions ont une seule instruction avant leur `return`). Chaque pas compte 1
en tout, réparti sur ses entrées. Une table suffit : un réseau de 2 M n'a pas été essayé (voir « non fait »).

### 3.2 La mesure sur MBPP validation (contre la trace de la référence)

Une **observation** = un (pas de niveau 0, nom écrit, entrée visible) d'une référence de MBPP validation : 725 observations (169 pas,
90 tâches), 13 163 propriétés observées (une propriété ne s'observe pas quand elle ne s'applique pas : « croissant » sur un nombre). Le
**témoin** = la même table réduite au niveau le plus général (la sorte du pas seule, sans rien de la tâche).

Lecture de la première ligne : quand le prédicteur annonce une propriété (hors sorte de la valeur) vraie avec P ≥ 0,9, elle l'est 605
fois sur 609 dans la trace de la référence ; le témoin n'en annonce que 275 (270 justes).

| | prédicteur (contexte + pas) | témoin (sorte du pas seule) |
|---|---|---|
| propriétés annoncées vraies à P ≥ 0,9 : vraies | **605 / 609** (99,3 %) | 270 / 275 (98,2 %) |
| propriétés annoncées fausses à P ≤ 0,1 : fausses | **1 023 / 1 108** (92,3 %) | 154 / 175 (88,0 %) |
| sorte de la valeur, la plus probable : juste | 517 / 725 (71,3 %) | 491 / 725 (67,7 %) |
| log-perte moyenne par propriété observée | **0,268** | 0,339 |
| part des propriétés observées annoncées à P ≥ 0,9 ou ≤ 0,1 | 56,1 % (précision 98,5 %) | 42,1 % (98,8 %) |
| à P ≥ 0,98 ou ≤ 0,02 | 21,1 % (99,9 %) | 25,0 % (99,8 %) |

Par propriété, au seuil 0,9 (prédites, précision) : « égale à la sortie » 80, 85 % ; « même sorte que la sortie » 110, 94,5 % ;
« contient la sortie » 102, 98 % ; « à un pas de la sortie » 226, 97,3 % (presque toutes annoncées fausses) ; « égale à un argument »
400, 94,8 % ; « élément de l'entrée » 93, 86 % ; « entier » 300, 100 % ; « ≥ 0 » 212, 98,1 % ; « croissant » 22, 81,8 %. Les propriétés
qui disent le plus du but (« même contenu que la sortie », « même longueur que l'entrée ») ne sont presque jamais annoncées (3 à 9 fois) :
la table n'a pas assez d'exemples d'un même contexte pour les affirmer.

**La règle de coupe** (une propriété annoncée à P ≥ 0,985, support ≥ 40, démentie par la valeur réelle) : 0 pas de référence sur 169
coupé. Au premier passage, 2 pas l'étaient, tous deux par la SORTE (MBPP 537, `temp = set()` dans une tâche chaîne → chaîne : P(ensemble)
= 0,003) ; une sorte rare n'est plus une contradiction.

**La remontée** sur les mêmes traces : 67 références ont un pas de niveau 0 juste avant leur `return` final ; sa valeur est déjà la
sortie pour 50, et à un pas de la sortie (une opération de `OPS_UN_PAS`) pour 7 de plus.

Lecture : le prédicteur dit juste ce qu'il affirme (99,3 % des « vraie » à P ≥ 0,9) et affirme plus que le témoin, mais ce qu'il
affirme est surtout la forme de la valeur (un entier, pas vide, pas égale à un argument), rarement sa relation au but. C'est ce que
mesure la section suivante : dans la recherche, ces affirmations séparent mal une bonne ligne d'une mauvaise.

## 4. Le vérificateur de ligne dans la recherche

### 4.1 Comment il se pose sur la recherche d'I2 sans la modifier

La recherche d'I2 envoie au bac, par lots de 32, des débuts de programme : un programme qui définit `__p0`, `__p1`… (un début chacun) et
des appels `__eval(lambda: __p3([[1, 2, 3], …]), __A0, True)`. `brancher(moteur)` pose devant la classe du moteur un mélange
(`AvecVerifLignes`) qui passe à la recherche un bac enveloppé (`BacVerifiant`). Celui-ci :
1. lit dans le programme du lot le corps de chaque début, et dans ce corps la **dernière instruction** et les noms qu'elle écrit
   (`v1 = []` / `for v2 in nums: v1.append(v2 * v2)` → la ligne est le `for`, elle écrit `v2` et `v1`, sorte « bloc », rang 1) ;
2. réécrit chaque appel en `__i7e(…)`, qui exécute le début, relève pour ces noms le code des propriétés, l'empreinte et la sorte
   (`traces.AIDE_PROPRIETES`), puis rend EXACTEMENT ce que `__eval` aurait rendu — la recherche d'I2 lit la même réponse ;
3. ajoute des appels `__i7m(i)` qui rendent les relevés par morceaux de 950 caractères.
Vérifié par le test `test_raisonnement_verif_lignes_eteint_refait_i2` : réglages à zéro, la recherche avec I7 rend le même vert au même
rang que sans (MBPP 551 de validation, 6ᵉ programme), et note des lignes.

Puis, pour chaque début gardé par I2 (le mélange redéfinit `evaluer`, qui appelle celui du moteur puis note), la **valeur de branche V**
d'I2 (qui pèse λ = 4 dans la priorité) reçoit :
- + μ · (accord − 0,93) / 0,07, où l'accord est celui du prédicteur (§3) pour le meilleur nom écrit, 0,93 l'accord médian des pas de
  référence (μ = 0,25 : ± 1 unité de log-score pour une ligne à 0,86 ou 1,0) ;
- + μ_j · borne(log(P / P̄) / log 4, ± 1), où P est la probabilité du juge de ligne (§4.2) pour le meilleur nom non constant et P̄ sa
  moyenne d'entraînement (μ_j = 0,25) ;
- − β si un nom égal à la sortie sur les trois entrées visibles viole la batterie d'I6 sur les 4 entrées tirées d'I2 (β = 0,75) ;
- la ligne est coupée si TOUS ses noms contredisent une propriété annoncée à P ≥ 0,985 (§3.2).
Et chaque programme complet **vert** est exécuté sur 40 entrées tirées d'I6 (`accord.entrees_sans_reference`) : s'il viole la batterie
d'I6, ou rend autre chose qu'un booléen quand les tests attendent des booléens, il est rendu « rouge » à la recherche, qui continue ; il
n'est rendu qu'en dernier recours (aucun autre vert dans le budget).

### 4.2 Le juge de ligne, appris sur ce que la recherche exécute

Ce qu'on veut savoir d'une ligne : est-elle sur un chemin qui mène à un programme juste ? À l'entraînement la réponse est connue : la
ligne est **sur le chemin** quand une valeur qu'elle écrit a, sur chacune des trois entrées visibles, l'empreinte d'une valeur écrite par
une même instruction de la trace de la référence (hors valeurs égales à un argument). Cas réel, MBPP 112 de test cité par I2 :
`v1 = diameter + height` vaut 6, 3, 4 — la référence `return 2*(diameter+height)` ne l'écrit pas dans une variable, donc la ligne n'est
pas sur le chemin au sens de la trace (la trace ne voit que les valeurs des instructions, pas les sous-expressions : voir « non fait »).

Le juge est une régression logistique sur les traits d'un nom écrit (`traits_du_nom` : sorte de la sortie attendue, sorte de la valeur,
sorte et rang du pas, chaque propriété agrégée sur les entrées visibles seule et croisée avec la sorte de la sortie, la remontée,
l'accord du prédicteur par dixième) : 467 poids. Données : la recherche d'I2 (réglages d'I7 à zéro, 300 programmes, 30 s) sur 144 tâches
de MBPP TRAIN, chaque nom écrit étiqueté par la trace de sa référence ; chaque tâche pèse le même poids. Mesure : la même collecte sur
les 20 premières tâches de MBPP VALIDATION (1 000 programmes, 60 s).

### 4.3 Ce que les notes disent des lignes de la recherche (MBPP validation, 20 tâches, mesure seulement)

La recherche d'I2 (I7 à zéro, 1 000 programmes, 60 s) sur les 20 premières tâches de MBPP validation (511 à 530) exécute 17 124 débuts
notables ; leurs dernières lignes écrivent 17 461 noms. **Un nom est sur le chemin de la référence pour 3 447 d'entre eux, dont 3 278 sont
des constantes** (même empreinte sur les trois entrées visibles : `v1 = 0`, `v1 = []`, `v1 = ''` — la référence initialise un compteur
ou une liste, la recherche aussi). Restent 5 392 noms non constants, dont **169 sur le chemin (3,1 %)**.

L'**AUC** d'une note = la probabilité qu'un nom pris au hasard sur le chemin ait une note plus haute qu'un nom pris au hasard hors du
chemin (0,5 : la note ne sépare rien ; 1 : elle sépare tout).

| note (noms non constants, 169 sur le chemin / 5 392) | AUC | note moyenne sur / hors chemin |
|---|---|---|
| accord du prédicteur de propriétés (§3) | **0,507** | — |
| juge de ligne (467 poids, appris sur 144 tâches de MBPP train, constantes comprises) | **0,827** | P = 0,36 / 0,11 |
| remontée « à un pas du but » (tous noms) | — | 90 sur le chemin parmi 3 361 (2,7 %), contre 3 357 / 14 100 (23,8 %) pour les autres |

Lecture :
1. **Le prédicteur de propriétés ne sépare pas une bonne ligne d'une mauvaise** (AUC 0,51 sur les noms non constants ; 0,64 tous noms
   compris, par les constantes) : il dit juste la forme qu'une valeur à cette place a d'habitude (un entier ≥ 0, pas vide), et presque
   toutes les lignes de la recherche ont cette forme. Son terme (μ) ne range donc presque rien ; il reste branché, à petit poids.
2. **Le juge de ligne sépare** : AUC 0,83 sur les noms non constants, appris sur d'autres tâches (MBPP train) que celles mesurées. Ses
   poids les plus forts (tous noms) : rang 0 (−0,92), « pas égale à un argument » pour une sortie nombre (+0,66), « ≥ 0 » (+0,59), rang
   ≥ 2 (+0,58).
3. **La remontée relève surtout des lignes fausses** : une valeur « à un pas » de la sortie par `max`, `not`, `float`, `min`… sur trois
   entrées est le plus souvent une coïncidence (les sorties de ces 20 tâches sont souvent des booléens ou des petits nombres). Elle est
   éteinte par défaut (`rho = 0`, `lam_r = 0`).
4. **La règle de coupe ne coupe aucune ligne** de la recherche (0 sur 17 124) : elle est sûre (0 pas de référence coupé, §3.2) mais
   n'agit pas.

### 4.4 La fumée (MBPP validation, 20 tâches, 1 000 programmes, 60 s, un processus)

Lecture de la ligne « I2 seul » : 4 tâches ont un vert dans les 1 000 premiers programmes, 2 sont justes au juge strict (3 à l'ancien),
5,55 s par tâche en médiane.

| système | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 | justes ancien juge | s / tâche (médiane) | s en tout |
|---|---|---|---|---|---|
| I2 seul (la base de `systeme.py`) | 3 / 3 / 4 | 2 / 2 / 2 | 3 | 5,55 | 214 |
| I2 + I7 (premier essai : μ = 0,25, ρ = 0,5, λ_r = 2, sans juge) | 3 / 3 / 3 | 2 / 2 / 2 | 3 | 6,22 | 295 |
| I2 + I7 (défauts : μ = 0,25, μ_j = 0,25 juge v1, β = 0,75, coupe, verts) | 3 / 3 / 4 | 2 / 2 / 2 | 3 | 6,82 | 300 |

Mêmes justes (MBPP 514 et 517, au 1ᵉʳ programme partout) ; sur ces 20 tâches les justes sont des corps d'une instruction, trouvés au
premier programme, et les 16 autres n'ont aucun vert juste à 1 000 programmes : la fumée vérifie que la pièce fonctionne, elle ne peut
pas montrer un gain. Le coût : +40 % de temps (214 → 300 s), dont les relevés dans le fils et la vérification des verts.
Le premier essai perdait un vert faux (MBPP 515) par la remontée (ρ = 0,5) ; la remontée est éteinte depuis.
