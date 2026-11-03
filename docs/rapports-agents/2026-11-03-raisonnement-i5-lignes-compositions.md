# I5 de PLAN-RAISONNEMENT : écrire par lignes et composer les effets (3 novembre 2026)

Agent : I5 (Opus). Code neuf : `poc/code_sachable/compositions.py` (les compositions d'effets), `poc/code_sachable/lignes.py` (les
gabarits de ligne et le solveur d'I5 qui réunit les deux pièces sur la recherche d'I2) ; test `poc/tests/test_raisonnement_lignes.py` (5).
Données : `poc/data/raisonnement/i5-lignes-compositions/`. Aucun fichier existant de `poc/code_sachable/` n'est modifié (`recherche_valeurs.py`
d'I2 et `effets.py` d'I1 sont importés) ; rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`.

**PRÊT POUR LA PASSE : `--lignes` et `--compositions 5` de `systeme.py` (fonction `lignes.solveur_i5(T, budget, temps, lignes=True,
compositions=5, effets=k, **réglages d'I2)`), fichiers `poc/code_sachable/lignes.py` et `poc/code_sachable/compositions.py`.**

Méthode : la mesure sur MBPP test entier a été arrêtée à 20 h 45 (nouvelle règle de l'utilisateur : concevoir, puis une seule passe de
tests) ; elle avait écrit 11 tâches, gardées dans `compositions-mbpp-full-test-k20.part*.jsonl` et non lues. Tous les chiffres ci-dessous
sont sur MBPP validation (90 tâches, ou les 20 premières pour les fumées) et sur MBPP train (données de développement).

## 0. Chiffres bruts

À lire avec les définitions du §1 (composition, gabarit de ligne, coopération, juste au juge strict).

1. **Compositions seules, MBPP validation, 90 tâches** (version de 20 h 25 : sans le parcours à deux sauts, avec le défaut d'import du §5.3 ;
   les k = 20 premières compositions de chaque tâche essayées comme programmes `return <composition>`) : 33 références ont un corps
   `return E` ; 25 de ces E ont au plus 3 opérations ; une composition juste au juge strict est parmi les 1 / 5 / 20 premières pour
   **8 / 8 / 10 de ces 25** (une verte aux trois assertions : 11 / 11 / 12). Sur les 80 tâches à sortie non booléenne, le premier programme
   vert est parmi les 5 premières compositions pour 30 tâches, dont **12 justes au juge strict** (14 à l'ancien juge). Avec le filtre
   d'ambiguïté (§2.4) : 27 verts, 12 justes. 0,64 s par tâche en médiane.
2. **Branché devant la recherche d'I2** (les 5 premières compositions essayées d'abord, comptées dans le budget ; recomposé sur le fichier
   d'I2 `valeurs-mbpp-full-validation-b1000-lam4-lamo4.jsonl` sans relancer la recherche, borne prudente §2.5) : MBPP validation, justes au
   juge strict à 10 / 100 / 1 000 programmes **12 / 13 / 13** contre **6 / 7 / 7** pour I2 seul ; 6 tâches gagnées (MBPP 518, 538, 554, 560,
   581, 588), **0 perdue** ; ancien juge 14 / 15 / 15 contre 7 / 8 / 8.
3. **Gabarits de ligne** : 471 gabarits gardés (au moins 2 tâches, au moins 2 choix fixés en plus de la forme), comptés sur 2 461
   dérivations côté entraînement (350 de MBPP train et prompt, 225 du jeu du corpus, 1 886 fonctions courtes du corpus) ; rangés comme
   471 nœuds composés dans le calque `lignes` de takalaya (`lignes.rkyv`, 0,5 Mo, 370 choix distincts partagés). Sur les dérivations des
   références de MBPP validation (jamais comptées) : **128 instructions sur 405 (31,6 %) ont leur gabarit dans la table**, dans 43 tâches sur
   90 ; pris à chaque fois, ils économiseraient 351 choix sur 2 809 (12,5 %).
4. **Fumées, 20 premières tâches de MBPP validation, 1 000 programmes, 30 s par tâche** (vérifier que la pièce marche, pas une mesure) :

   Lecture de la première ligne : la recherche d'I2 seule trouve un programme vert pour 4 des 20 tâches, dont 2 justes au juge strict.

   | système | verts | justes stricts | secondes (20 tâches) |
   |---|---|---|---|
   | I2 seul (λ = 4, λ_o = 4) | 4 | 2 | 204 |
   | I5 gabarits de ligne au début seulement (v1, 20 h 30) | 4 | 2 | 286 |
   | I5 compositions seules (5) | 5 | 3 (+ MBPP 518) | 269 |
   | I5 gabarits v1 + compositions | 5 | 3 | 323 |
   | I5 gabarits en coopération, μ = 0,5, λ_l = 1 (21 h 10) | 4 | 2 | 466 |
   | I5 coopération μ = 0,5 + compositions | 5 | 3 | 399 |
   | I5 coopération μ = 0,1, λ_l = 0,1 (réglage retenu) | 4 | 2 | 229 |
   | **I5 coopération retenue + 5 compositions + base de train (configuration de la passe)** | **5** | **3** (+ MBPP 518) | **231** |

5. **Compositions sur MBPP train** (372 tâches, version finale : deux sauts, correctif d'import, filtre ; données de développement pour la base
   du §2.6) : 115 références `return E`, 71 d'au plus 3 opérations, retrouvées justes au juge strict à 1 / 5 / 20 : **25 / 29 / 30** (une verte :
   46 / 46 / 46) ; premier vert parmi les 5 premières pour 130 des 322 tâches non booléennes, dont 43 justes au juge strict (55 à l'ancien
   juge) ; 1,19 s par tâche. **Base `compositions.rkyv`** : 49 compositions justes sur 53 tâches, 159 exemples rangés (les plus fréquentes :
   `sorted(A)`, `''.join([x for x in A if x.isalnum()])`, `''.join(A.split())`, `len(A)`, 2 tâches chacune).
6. **Fumée au réglage retenu** (coopération μ = 0,1, λ_l = 0,1, 4 gabarits par trou) : gabarits seuls 4 verts, 2 justes, 229 s (I2 seul : les
   mêmes 4 verts, 204 s ; MBPP 515 vert au 658ᵉ programme contre 606ᵉ) ; gabarits + compositions + base : voir la dernière ligne du tableau.

## 1. De quoi il s'agit

**La tâche** est celle d'I2 : écrire le corps d'une fonction de MBPP dont on donne l'énoncé, la signature et trois assertions visibles.
La recherche (le solveur de l'énoncé, puis I2) écrit ce corps **choix par choix** dans des listes fermées : la forme d'une instruction
(`affectation{cible:nom,valeur:appel}`), le gabarit de chaque expression (`Call(func=Name,args=Name)`), chaque nom (`sorted`, `M`),
chaque littéral. Une solution de deux lignes demande ~26 choix ; la recherche explose avec ce nombre (31,8 % des tâches résolues à
≤ 5 choix, 3,3 % au-delà de 40).

Un programme vert est **juste au juge strict** (C4c) quand il rend la même valeur que la référence sur ~260 entrées tirées.

I5 attaque ce nombre de deux façons :
- **composer les effets** : trouver, en exécutant, une expression de 1 à 3 opérations qui transforme les entrées en la sortie attendue
  (`sorted(set(A))`), et l'essayer d'emblée comme `return <expression>` ;
- **écrire par lignes** : offrir, au trou d'instruction et aux trous suivants, des **gabarits de ligne** (une instruction entière, son
  bloc compris, dont les choix de structure sont fixés), qui coopèrent avec la construction nœud par nœud.

## 2. Composer les effets (`compositions.py`)

### 2.1 Ce qu'est une composition, sur un cas

MBPP 581 (« surface area of the square pyramid », `def surface_Area(b, s):`, assertions `surface_Area(3, 4) == 33`, `(4, 5) == 56`,
`(1, 2) == 5`, référence `2 * b * s + pow(b, 2)`). Une **composition** est une expression écrite avec les entrées A, B… (A = `b`, B = `s`),
des constantes (0, 1, 2, 10, '', ' ', les nombres écrits dans l'énoncé — jamais les littéraux des tests) et des **opérations** : des
appels (`len`, `sum`, `sorted`, `set`, `max`…), des opérateurs (`+`, `-`, `*`, `/`, `//`, `%`, `**`, `[::-1]`, `[i]`, `[a:]`, `in`, `==`,
`<`, `not`…), des méthodes de chaîne, et des compréhensions `[f(x) for x in A]`, `[x for x in A if p(x)]` dont la fonction f ou p est tirée
d'un ensemble fixé (`x * x`, `x ** c`, `x % c`, `x % c == 0`, `x > c`, `str(x)`, `len(x)`…, c une constante ou un paramètre). Son
**coût** = son nombre d'opérations : `(A + (B + B)) * A` coûte 3. Pour MBPP 581 la première composition proposée est
`(b + (s + s)) * b` = b² + 2bs, juste au juge strict ; I2 seul n'a aucun juste en 1 000 programmes.

### 2.2 Comment elle est cherchée

Tout s'exécute dans le bac (processus fils sans réseau, une requête par tâche, ≤ 6 s) :
1. **la montée** : au coût 1, chaque opération est appliquée aux valeurs de départ ; au coût 2, aux valeurs de coût 1 (et paires de coût
   0 + 1). Chaque valeur obtenue est calculée sur les entrées des trois assertions ET sur 4 entrées tirées sans sortie (le générateur du
   juge strict) ; deux expressions de mêmes valeurs partout n'en font qu'une (la moins chère, puis la plus fréquente dans MBPP train) ;
   au plus 4 000 valeurs de coût 1 et 40 000 de coût 2 sont gardées ;
2. **le dernier pas, dirigé par la sortie** : au coût 3, seules les opérations qui rendent la sorte attendue sont essayées (un nombre pour
   33 : `len`, `sum`, `+`…), et seulement contre la sortie (rien n'est gardé) ; pour `+`, `-`, `*`, on part de la sortie : pour chaque
   valeur X connue, la valeur Y qu'il faudrait (33 − X, 33 / X…) est cherchée dans la table des valeurs connues (**rencontre au milieu**,
   jusqu'au coût 4) ;
3. **le parcours à deux sauts dans le calque des effets d'I1** (A → C → B) : les 4 valeurs C de coût 1 ou 2 les plus proches de la sortie
   (même mesure de proximité qu'I2) sont données au calque des effets d'I1 avec les entrées, comme les couples (C, entrées) → sortie ; I1
   cherche parmi ses 300 opérations celle qui va de C à B. Comme un chemin à deux sauts de 2Wiki dont le nœud du milieu se calcule. Cas
   réel : couples `'b a c'` → `['a', 'b', 'c']`, `'z y'` → `['y', 'z']`, `'m n m'` → `['m', 'm', 'n']` : C = `A.split()` (calculé :
   `['b', 'a', 'c']`…), I1 range `sorted(C)` exact sur les trois → `sorted(A.split())`. Borné à 2 s par tâche ;
4. **le rangement** des expressions égales à la sortie sur les trois couples : paramètres laissés de côté, coût, mots-clés, fréquence des
   opérations dans les références de MBPP train, longueur ; deux écritures d'une même expression (`2 * (B + A)`, `(A + B) * 2`) n'en font
   qu'une (forme canonique).

### 2.3 Les rebuts écartés

Le programme rendu ne contient jamais une méthode qui modifie son receveur (`A.split().sort()` rend None), ni un itérateur (`filter(…)`,
qu'I1 compte exact « à un itérateur près »), ni `X + 0`, `X * 1`. Les fonctions qu'I1 écrit par un nom lisible (`key=x[0]`) sont réécrites
en source (`key=lambda x: x[0]`).

### 2.4 Le filtre d'ambiguïté (l'accord entre propositions)

Trois couples ne choisissent pas toujours une expression parmi des milliers. MBPP 531 (« minimum number of coins », la référence est une
récursion) : 20 compositions passent les trois assertions (`V // coins[10 % m]`, `V // coins[m // 2]`, `(V // m) + coins.count(2)`…),
toutes fausses au juge strict. Signe mesurable : calculées sur les 4 entrées tirées, les propositions exactes de MBPP 531 se partagent en
**177 classes** de valeurs différentes, chacune presque seule (poids 0,125). MBPP 588 (`max(nums) - min(nums)`) : 8 classes. Règle
(réglée sur MBPP validation) : une proposition d'au moins 2 opérations est retirée quand la tâche a plus de 20 classes et que la classe de
la proposition pèse moins de 0,5 (poids = Σ 2^-coût de ses membres). Sur la validation, elle retire 8 premiers verts faux (MBPP 527, 531,
540, 543, 550, 564, 575, 597) et aucun juste. Les sorties toutes booléennes ne reçoivent aucune composition (`A[1] == 2` passe
`[1, 2, 3] → True`, `[1, 1, 2] → False`).

### 2.5 Le branchement devant la recherche d'I2

Les k premières compositions sont essayées d'abord, comptées dans le budget, exactement comme les propositions d'I1 dans
`recherche_valeurs` (le solveur d'I5 redéfinit `propositions_des_effets`). Le chiffre de validation du §0.2 est recomposé sans relancer
la recherche : si l'une des 5 compositions est verte, le premier vert est la première d'entre elles ; sinon c'est le premier vert d'I2, au
rang r + 5. Borne prudente : relancée, la recherche sauterait les programmes déjà essayés, son vert viendrait au plus à ce rang.

### 2.6 Les compositions dans takalaya

`ranger_compositions` range les compositions vertes et justes trouvées sur MBPP TRAIN comme nœuds composés `composition{forme: …}` du
calque `compositions` (`compositions.rkyv`), de compte = nombre de tâches, avec leurs effets rangés sur le composé : un lien `exemple` vers
le composé `exemple{entrée, sortie}` de chaque couple, un lien `coût`. Au moment de répondre, une composition déjà rangée est **un seul
pas** : son coût de rang est 1, quel que soit son nombre d'opérations (décision de l'utilisateur : un composé choisi = un pas).

## 3. Écrire par lignes (`lignes.py`)

### 3.1 Ce qu'est un gabarit de ligne, sur un cas

La **dérivation** d'une instruction = la suite des choix du solveur qui l'écrivent. MBPP train `get_ludic`, `for i in range(1, n + 1):
ludics.append(i)` : `instr boucle_pour{cible:nom,source:appel}`, `expr Call(func=Name,args=Constant:int,args=BinOp[+](…))`, `nom range`,
`lit 1`, `nom n`, `lit 1`, `expr Name*`, `cible v2`, `instr instruction_expression{valeur:appel}`, `expr Call(func=Attribute(value=Name),
args=Name)`, `nom v1`, `attr append`, `nom v2`, `instr ⟨fin⟩` — 14 choix. Le **gabarit de ligne** garde fixés les choix de structure (forme,
gabarit, attribut, mot-clé, nom de la bibliothèque comme `range`, littéral 0 / 1 / '' / True / False / None, fin de bloc) et fait un **trou**
de chaque choix de valeur (nom local ou paramètre, variable écrite, autre littéral) : `for ⟨cible⟩ in range(1, ⟨nom⟩ + 1):
⟨nom⟩.append(⟨nom⟩)`, 14 entrées dont 4 trous. Profondeur de bloc au plus 2.

Les dérivations viennent des démonstrations de C4 (côté entraînement : MBPP train et prompt, jeu du corpus, fonctions courtes du corpus) ;
une dérivation arrêtée par un choix absent des listes donne ses instructions complètes. Les gabarits sont rangés comme nœuds composés de
takalaya (§4).

### 3.2 La coopération avec le nœud par nœud (décision de l'utilisateur, 20 h 45)

Gabarits et choix de nœud travaillent sur le même programme partiel :
- chaque instruction en construction a son **niveau** : les gabarits encore compatibles avec les choix déjà posés dans cette instruction ;
  un choix posé nœud par nœud retire les gabarits dont l'entrée à cette position est fixée à autre chose (un trou accepte tout) ;
- **score croisé d'une option de nœud** : p = (1 − μ) · p_tuteur + μ · W(gabarits compatibles avec ce choix) / W(gabarits compatibles),
  W = somme des occurrences ; le niveau pris est le plus extérieur dont il reste des gabarits ;
- **score d'un gabarit** : log(λ_l · μ · occurrences / W) — il dépend des nœuds déjà posés ; il est offert à côté des options de nœud
  (`ligne:<id>@<position>`), à n'importe quel trou de structure de l'instruction ;
- **gabarit retenu** : il pose son entrée, puis fixe ses entrées de structure suivantes (une seule option chacune) ; ses trous se
  remplissent nœud par nœud, dans les listes ordinaires ;
- l'exécution d'I2 s'applique à tout : dès qu'une instruction du corps est complète (posée par un gabarit ou nœud par nœud), le début du
  programme est exécuté et la branche rangée par l'écart de ses valeurs au but.

Cas réel, MBPP 554 (« find odd numbers from a mixed list », `def Split(list):`), lu dans le solveur (`cas_coop.py` du scratchpad) :
au début du corps, la liste ordinaire offre `affectation{cible:nom,valeur:liste}` (−1,60), `affectation{cible:nom,valeur:appel}` (−1,85),
`boucle_pour{cible:nom,source:nom}` (−2,28)… et, mêlé, le gabarit `⟨v⟩ = 0` (−3,33). Après `v1 = []` et la forme
`boucle_pour{cible:nom,source:nom}` posés nœud par nœud, le niveau de la boucle garde 6 gabarits ; au trou du corps, les options sont
`si{condition:comparaison}` (−1,73), le gabarit `for ⟨x⟩ in ⟨L⟩: ⟨acc⟩ += ⟨x⟩` (−1,73), `boucle_pour{…}` (−1,74)… : les gabarits de corps
compatibles avec la boucle déjà posée remontent dans la même liste.

### 3.3 Le coût

La coopération élargit la recherche : MBPP 515 (validation), I2 seul trouve un vert au 606ᵉ programme (8 045 débuts exécutés, 14,8 s) ;
avec μ = 0,5, λ_l = 1 la recherche s'arrête à 30 s après 273 programmes (25 953 débuts exécutés : les gabarits produisent plus
d'instructions complètes différentes, chacune exécutée) ; avec μ = 0,1, λ_l = 0,1 (retenu), vert au 658ᵉ en 23,9 s. Les réglages μ et λ_l
sont exposés (`mu_l`, `lam_l`, `lignes_par_trou`, `cooperation=False` pour la version « au début seulement »).

## 4. Takalaya

- **Les gabarits de ligne sont des nœuds composés** : `gabarit_ligne{e00: choix, e01: choix…, place: place:<p>}` rangé dans le calque
  `lignes`, compte = occurrences ; chaque entrée est un composé `choix{sorte, valeur}` partagé (370 choix pour 471 gabarits) ; liens
  `tâches` et `forme_à_la_place`. Le solveur relit la table dans takalaya (membres du calque, parties, compte), l'id d'un gabarit est l'id de
  son nœud ; un gabarit choisi = un seul pas.
- **Les compositions** : calque `compositions`, effets rangés sur le composé (§2.6).
- Ce qui n'est PAS fait (point 3 de la décision) : lire les gabarits dans les bases `code-*.rkyv` (formes D138, `nodes_of_form`,
  `form_place_values`, D168). Le pont manque : une forme D138 est un arbre ast à feuilles de texte abstraites, alors que le solveur écrit
  dans son propre vocabulaire (formes courtes, gabarits `Call(func=Name,…)`) ; passer de l'un à l'autre demande de rendre un nœud de la base
  en source (`source_of`, D161) puis de le décomposer en choix (le décomposeur de C4, par instruction). Les comptes de nos gabarits viennent
  donc de 2 461 dérivations, pas des millions d'instructions des bases.

## 5. Les cas

### 5.1 Un succès : MBPP 581 par une composition

Voir §2.1 : `(b + (s + s)) * b`, 1ᵉʳ programme, juste au juge strict. Comment : la montée garde `s + s` (coût 1) et `b + (s + s)` (coût 2,
valeurs 11, 14, 5 sur les trois entrées) ; au dernier pas, `*` avec `b` (coût 0) rend 33, 56, 5. Les propositions exactes de la tâche se
partagent en 19 classes sur les entrées tirées (≤ 20 : pas de retrait).

### 5.2 Un échec écarté : MBPP 531

Voir §2.4 : 20 verts aux trois assertions, tous faux ; le filtre d'ambiguïté les retire (177 classes, poids 0,125 chacune).

### 5.3 Un défaut trouvé : un paramètre nommé comme un module (MBPP 557)

`def toggle_string(string):`, composition `A.swapcase()` → `return string.swapcase()`. Écrit par `recherche_valeurs.programme_d_effet`
(I2), le corps commençait par `import string` (le module est lu dans le texte APRÈS y avoir mis les paramètres) : le paramètre est masqué,
AttributeError, et la composition juste (rang 1) était rouge. Corrigé dans `compositions.programme_de_composition` (les modules sont lus
dans le texte en A, B…). **Le même défaut reste dans `programme_d_effet` d'I2**, qui écrit aussi les propositions d'I1 (`--effets`) : à
signaler à I2.

## 6. Lecture

1. Les compositions sont la pièce qui ajoute des justes : +6 justes stricts sur la validation à 1 000 programmes (7 → 13), sans perte ;
   ce sont des corps `return E` d'une à quatre opérations qu'aucune liste ne rangeait haut (`math.sqrt(max(num, 0))` pour MBPP 518,
   `tuple(set(A + B))` pour MBPP 560).
2. Les gabarits de ligne ne changent rien de mesurable sur 20 tâches à 30 s : la table est petite (471 gabarits, 2 461 dérivations) et la
   coopération élargit la recherche, donc la ralentit. Leur effet, s'il existe, se verra sur la passe unique (MBPP test entier, budget
   10 000).
3. Le prix des compositions : ~1 s par tâche (montée + deux sauts), fixe.

## 7. Non fait

- Lecture des gabarits dans `code-*.rkyv` (§4) ; comptes sur le corpus entier.
- Vérification ligne par ligne contre des valeurs intermédiaires attendues (point 2 de la décision) : la coopération range par l'écart à la
  sortie finale (I2), pas encore par des valeurs intermédiaires prédites.
- La profondeur (choix médians) des références de MBPP test avec les gabarits : non mesurée (règle de la passe unique).
- Gabarits d'expressions à trous (au-dessous de la ligne) : non séparés de ceux d'I3.

## 8. À takalaya

- Une lecture « forme D138 → suite de choix du solveur » (ou l'inverse) pour que les gabarits viennent des millions d'instructions des
  bases : aujourd'hui le vocabulaire de l'ingestion (`code-*.rkyv`) et celui du solveur (gabarits de C2) diffèrent.
- Ranger un composé « à trous » (une entrée `⟨?⟩`) : ici un trou est une notion `valeur:⟨?⟩` ; une vraie place libre permettrait
  `nodes_of_form` sur un gabarit partiel (les gabarits compatibles avec un préfixe = la coopération du §3.2, aujourd'hui en Python).
- Un index préfixe sur les composés ordonnés (`e00`, `e01`…) : « les gabarits dont les k premières entrées sont… » en une lecture.
