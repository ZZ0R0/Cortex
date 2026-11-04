# Lot 3 de PLAN-RAISONNEMENT : départage appris, exemples à part, refus (4 novembre 2026)

Agent : lot 3 (Opus). Code neuf : `poc/code_sachable/departage.py` (le score appris, la collecte, l'entraînement, la validation
recomposée), `poc/code_sachable/batterie_riche.py` (la batterie riche, les entrées cohérentes, le refus), `poc/code_sachable/exemples.py`
(les exemples de l'énoncé lus à part). Modifiés, l'ancien comportement gardé quand les options neuves sont absentes (§7) : `concours.py`,
`composes.py`, `systeme.py`. Test : `poc/tests/test_raisonnement_lot3.py` (6 tests ; la suite `-k "sachable or solveur or marcheur_code
or raisonnement"` : 80 verts, 3 sautés). Données : `poc/data/raisonnement/lot3/`. Rien dans `takalaya/`, `poc/pilote/`,
`poc/reflexion/` ; rien supprimé dans `poc/data/` (les morceaux des collectes sont renommés `.fait`).

Méthode (règle de l'utilisateur du 3 novembre, 20 h 45) : AUCUNE mesure sur MBPP test ni sur HumanEval, et aucune de leurs tâches n'a été
lue ni exécutée. Le réglage est fait sur les classes de verts de MBPP train et de la fabrique d'I4, en validation croisée par tâche (5 plis
par identifiant de tâche) ; il est vérifié sur MBPP validation (90 tâches), recomposé sans relancer la recherche ; une fumée du système
complet tourne sur les 20 premières tâches de validation. Calcul : 2 processus à la fois (une collecte à la fois, 2 ouvriers).

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10 --departage appris --exemples-a-part`** (`systeme.py
lancer` ; fichiers `departage.py`, `exemples.py`, `batterie_riche.py` ; poids `poc/data/raisonnement/lot3/departage.json`). Variante à
mesurer dans la même passe (moins de verts faux, quelques justes en moins) : la même avec `--refus --seuil-refus 0.2`. Contrôle de recopie :
la configuration proposée avec `--base-composes data/raisonnement/lot2/composes-sans-mbpp.rkyv --base-compositions aucune`. Commandes au §9.

## 0. Chiffres bruts

Les termes sont définis au §1 ; « juste » = juste au juge strict de C4c ; « vert faux » = vert rendu qui n'est pas juste.

1. **Le départage appris contre la règle du lot 2, en validation croisée sur les données d'entraînement** (tâches à au moins un vert ;
   plafond = tâches où au moins une classe verte est juste ; le modèle d'un pli n'a vu aucune tâche de ce pli) :
   - MBPP train, trois assertions (162 tâches à vert) : plafond 82, règle du lot 2 **71**, appris **71** (3 gagnées : MBPP 750, 827, 948 ;
     3 perdues : 611, 805, 893) ;
   - MBPP train à un exemple (217) : plafond 70, règle 52, appris **55** (+3) ;
   - fabrique d'I4, trois assertions (294) : plafond 204, règle 180, appris **188** (+8) ;
   - fabrique à un exemple (371) : plafond 185, règle 130, appris **137** (+7).
   Contrôle tenu à part : le modèle écrit AVANT la collecte de la fabrique à un exemple, appliqué à elle sans l'avoir vue : 136 contre 130.
2. **MBPP validation, recomposée** (le concours collecté devant la recherche d'I2 du 3 novembre, `assemblage-minuit/val-base.jsonl`, son
   premier vert) : trois assertions : règle 19, appris **19** (le concours est au plafond : 18 tâches à vert juste, 18 rendues justes par
   les deux) ; **à un exemple** (forme de HumanEval, §3) : règle du lot 2 lisant l'énoncé avec ses exemples (lot 2) **9**, règle avec les
   exemples à part **11**, appris avec les exemples à part **12** (plafond 15).
3. **Le refus** (§4), validation recomposée : trois assertions, appris + refus (seuil 0,2) : 18 justes (−1), verts faux 19 → **13** ; à un
   exemple : 12 justes (±0), verts faux 42 → **24**. Sur MBPP train (validation croisée), le même refus coûte 9 justes sur 71 et retire 28
   verts faux sur 91 : il échange des justes contre des faux, d'où une option et pas le défaut.
4. **Fumée du système complet** (20 premières tâches de validation, 1 000 programmes, 90 s, 2 ouvriers) : voir §8 (tableau).
5. **Point 4** : `--base-composes <chemin>` et `--base-compositions <chemin | aucune>` dans `systeme.py` ; la fumée du contrôle de recopie
   tourne avec la base de composés sans MBPP train et la table des compositions d'I5 vide (§6).

## 1. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles.
Un programme est **vert** quand il passe les assertions visibles ; **juste** quand le juge strict de C4c le déclare juste (même valeur que la
référence sur ~260 entrées tirées).

**Le concours** (lot 2, `concours.py`) : avant la recherche, des **proposés** de trois sources sont essayés — 20 compositions d'I5
(expressions de 1 à 3 opérations calculées sur les entrées des assertions), 5 appels de bibliothèque d'I1, 10 composés de takalaya
(expressions vues dans les fonctions d'entraînement). Leurs verts sont exécutés sur 200 entrées tirées sans la référence ; deux verts qui
rendent les mêmes valeurs forment une **classe**. MBPP 518 (validation) : 22 verts, 10 classes.

**La règle du lot 2** (« relecteur_cout_constantes_masse ») : des filtres (le moins de violations de la batterie d'I6, la sorte attendue, pas
de littéral recopié des tests, les exceptions), puis un ORDRE FIXE entre les classes : le plus haut **relecteur** (mots de l'énoncé dans
les noms appelés), puis le plus petit **coût** (nombre d'opérations), puis le moins de **constantes hors énoncé**, puis la plus grande
**masse** (Σ 2^−coût des membres de la classe). Un critère placé avant l'emporte toujours. MBPP 502 (test, cité par la mission) :
`math.remainder(n, m)` a le relecteur 1 (« remainder »), `n % m` 0 ; le relecteur passe avant tout, le faux est rendu.

**Les données d'entraînement** du lot 3 : chaque classe verte d'une tâche dont la référence est connue, avec ses traits et le verdict du
juge strict. Quatre collectes (`departage.py collecter`) :
- MBPP train (372 tâches ; bases sans les références de MBPP train : composés `lot2/composes-sans-mbpp.rkyv`, table des compositions
  d'I5 vide) ;
- la fabrique d'I4 : 700 tâches du corpus dont la référence s'écrit en une expression (`exprimable`), tirées par une empreinte de leur
  identifiant ; base de composés **sans les fonctions de la fabrique** (`lot3/composes-sans-fabrique.rkyv`, construite pour ce lot :
  sources MBPP et corpus de C4, moins les 884 fonctions du corpus de C4 qui ont le même code qu'une fonction de la fabrique ; 1 081
  gabarits) ;
- chacune des deux sous deux formes : telle quelle (trois assertions) et **à un exemple** (§3).
En tout 2 143 tâches, 7 797 classes vertes, 431 tâches où le choix compte (au moins une classe juste et une fausse).

## 2. Le départage appris (point 1)

### 2.1 Les traits d'une classe, sur des cas

Ceux du lot 2, et ceux du lot 3 (`departage.traits_lot3`) :
- **violations de la batterie riche sur les entrées cohérentes** et **exceptions sur les entrées cohérentes** (§4) ;
- **accord sur les entrées tirées** : pour chaque entrée, la part des AUTRES classes qui rendent la même valeur que la classe, moyennée.
  MBPP 514 (validation, `sum(test_tup)`) : 0,91 — elle ne diffère des autres classes que sur une entrée sur dix ;
- **invariance** : la sortie change quand la liste en argument est retournée alors que l'énoncé annonce un agrégat (sum, max, count…) ;
- **littéral d'exemple** : le programme écrit un littéral des exemples absent de l'énoncé sans exemples (§3) ;
- **écart de type** : la part des sorties dont le type Python n'est pas celui des sorties attendues (MBPP 502 : `math.remainder` rend
  1.0 là où les tests attendent des entiers) ;
- **fréquence du corpus** : l'expression est un composé du calque (vue dans des fonctions d'entraînement).
Chaque trait est donné RELATIVEMENT à la tâche : coût − plus petit coût de la tâche, relecteur − plus haut relecteur de la tâche,
constantes − le moins de constantes de la tâche, masse / plus grande masse… Exemple, MBPP train 827 : `sum([x[C] for x in list1])` a
le coût 3 et le relecteur 1, `(2 + (2 ^ C)) * len(list1)` le coût 4, le relecteur 0 et 2 constantes hors énoncé ; traits relatifs du
premier : coût +0, relecteur +0, constantes +0 ; du second : coût +1, relecteur −1, constantes +2.

### 2.2 Le score

s(c) = Σ wᵢ · xᵢ(c), xᵢ les traits standardisés. La classe de plus haut score est rendue ; dans la classe, le programme qui a le moins de
nœuds. Les poids w sont appris par un **logit conditionnel** : sur chaque tâche où le choix compte, la probabilité softmax des classes
justes est maximisée (pénalité L2). Une seconde régression logistique, sur les mêmes traits, donne **P(juste)** d'une classe (pour le
refus, §4). Numpy seul (pas de scikit-learn dans le `.venv`).

Réglage (validation croisée, `departage.py entrainer`) : 41 traits ou 14 traits ; L2 de 0,3 à 30 ; les filtres du lot 2 d'abord puis le
score (option `--filtres`). Retenu : **14 traits, L2 = 1, sans les filtres** — le seul réglage qui ne perd rien sur MBPP train à trois
assertions (71 = 71) et gagne sur les trois autres collectes. Les autres : 41 traits L2 = 1, MBPP train 70 (−1), fabrique 187 ;
filtres d'abord, fabrique 181 à 184, MBPP train 69 à 70. Les écarts entre réglages (±2 tâches) sont du même ordre que le bruit d'un pli à
l'autre.

Les poids retenus (unités standardisées) : coût relatif −1,40 ; constantes relatives −1,27 ; batterie riche contredite −1,07 ;
relecteur relatif +0,80 ; littéral recopié (lot 2) −0,62 ; masse relative +0,52 ; littéral d'exemple +0,48, et −0,32 de plus quand la
tâche n'a qu'un exemple ; constantes, à un exemple : −0,49 de plus ; violations d'I6 relatives −0,22 ; composé connu du corpus +0,16 ;
exceptions relatives +0,02 ; écart de type −0,02 ; accord 0,00. Lecture : le relecteur n'est plus au-dessus de tout ; un point de
relecteur vaut à peu près un demi-point de coût. Le score appris ne fait presque aucun cas des exceptions (le lot 2 en faisait un filtre).

### 2.3 Ce que le score gagne, et ce qu'il perd

- **Gagné, MBPP train 827** (« sum a specific column of a list in a given list of lists », `def sum_column(list1, C):`) : l'échec du lot 2.
  `sum([x[C] for x in list1])` (juste) lève `IndexError` sur 34 % des entrées tirées (la colonne C n'existe pas dans les lignes tirées ;
  la référence lève aussi et le juge ne compte pas ces entrées) ; `(2 + (2 ^ C)) * len(list1)` ne lève jamais. Le filtre des exceptions du
  lot 2 gardait le faux ; le score (modèle final) : +4,23 pour le juste (coût, relecteur, pas de constante), −2,07 pour le faux. Rendu : le juste.
- **Perdu, MBPP train 893** (« get the last element of each sublist ») : `[max(x) for x in lst]` (coût 2, faux) contre `[x[-1] for x in
  lst]` (coût 3, juste). Le faux lève sur 55 % des entrées tirées (listes vides), le juste sur 16 % ; le filtre des exceptions du lot 2
  écartait le faux, le score (exceptions relatives +0,02) le rend. C'est le cas 827 retourné : la même information (« il lève plus que
  les autres ») dit juste sur 893 et faux sur 827 ; sur l'ensemble des données, le score la pèse à zéro.
- MBPP 502 (le cas cité par la mission, dans test) : non vérifiable sans lire test. Ce que disent les poids : à coût égal (1 et 1), le
  relecteur (+0,80 par point) l'emporte encore sur l'écart de type (−0,02) et la fréquence du corpus (+0,16) ; seule une masse plus
  grande de la classe de `n % m` (plusieurs écritures courtes) la ferait passer. Le score ne corrige donc pas ce cas à coup sûr.

## 3. Les exemples de l'énoncé lus à part (point 2)

### 3.1 Le défaut

HumanEval écrit son exemple dans la docstring, qui est l'énoncé : HumanEval 45, « Given length of a side and high return area for a
triangle. » puis `>>> triangle_area(5, 3)` et `7.5`. Pour le lot 2, 7.5 est une constante de l'énoncé : les compositions d'I5 l'ajoutent
à leurs constantes (`compositions.constantes_de_l_enonce`) et proposent `max(7.5, a - h)` ; les filtres « littéral des tests absent de
l'énoncé » et « constantes hors énoncé » ne l'écartent pas puisqu'il est dans l'énoncé. Sur MBPP, les assertions sont hors de l'énoncé et
le défaut n'apparaît pas.

### 3.2 La correction

`exemples.vue_du_concours` (option `--exemples-a-part`) : le concours lit l'énoncé SANS ses lignes d'exemple (`>>> appel` et la sortie ;
une ligne `f(3) ➞ 9`, `f(3) == 9`, `f(3) => 9` ; les titres « Example: ») et lit les exemples comme assertions visibles (ajoutées si elles
n'y sont pas ; les 70 tâches de HumanEval du protocole A les ont déjà, `taches.charger_humaneval`). Un littéral d'exemple n'est donc plus
une constante de l'énoncé : ni pour les compositions, ni pour les filtres du lot 2, ni pour le relecteur. Un trait neuf le compte à part
(« littéral d'exemple », §2.1). Les tâches de MBPP ne changent pas (énoncé et tests identiques, vérifié par le test).

### 3.3 La mesure, sans HumanEval

Les 70 tâches de HumanEval n'ont servi à rien. Pour imiter leur forme, chaque tâche d'entraînement et de validation est mise **à un
exemple** (`exemples.tache_a_un_exemple`) : la première assertion seule reste visible et est écrite à la fin de l'énoncé comme dans une
docstring ; MBPP 586 (validation) devient « Write a python function to split the array and add the first part to the end.\n>>>
split_Arr([12, 10, 5, 6, 52, 36], 6, 2)\n[5, 6, 52, 36, 12, 10] », assertion `split_Arr([12, 10, 5, 6, 52, 36], 6, 2) == [5, 6, 52, 36,
12, 10]`. Le juge reste le juge strict de la tâche d'origine.

MBPP validation à un exemple (90 tâches ; une collecte avec l'énoncé complet, comme au lot 2, une avec les exemples à part) : tâches à vert
57 → 54, plafond 14 → 15, **règle du lot 2 : 9 → 11 justes** (gagnées : MBPP 560, 586), verts faux 48 → 43 ; avec le score appris : 10 → 12.

MBPP 586, le mécanisme : avec l'énoncé complet, 5 (un élément de la liste de l'exemple) est une constante de l'énoncé ; la composition
`(a * 5)[k:][:n]` (4 membres dans sa classe, aucune constante « hors énoncé ») passe devant `a[k:] + a[0:k]` (juste). Avec les exemples à
part, 5 n'est plus offert aux compositions et `a[k:] + a[:k]` est rendu, juste.

## 4. Le refus et la batterie riche (point 3)

### 4.1 Les pièces

- **La batterie riche** (`batterie_riche.batterie_riche`) : les propriétés d'I6 (permutation, ordre, sans doublon, sous-ensemble,
  minimum / maximum, compte, casse) et, annoncées par un mot de l'énoncé : même longueur (each / every), pairs / impairs (even / odd),
  positifs / négatifs, inverse (reverse), entre min et max (average / mean / median), indice (index / position), sous-chaîne, pas plus
  long (remove / filter / extract), sans espace. Une propriété est gardée quand les assertions visibles la confirment ; avec un seul
  exemple, une confirmation suffit (I6 en demandait deux : sa batterie restait vide sur la forme de HumanEval). Exemple : « Write a
  function to find the average of a list » → « entre min et max » ; « remove even numbers » → « pas plus long » (et « pairs » est écartée :
  les tests la contredisent).
- **Les entrées cohérentes** (`masque_coherent`) : une entrée tirée dont chaque argument a la sorte, le signe, la non-vacuité et l'ordre de
  grandeur des arguments des assertions visibles. MBPP train 827 : `sum_column([[1, 2], [3, 4]], -9)` n'est pas cohérente (les tests
  écrivent C ≥ 0).
- **Le refus** (`est_refuse` pour les verts du concours, `verdict_de_refus` pour un vert de la recherche, enveloppe
  `departage.BacQuiRefuse` pour la recherche d'I2 qui continue alors) : un vert est retiré quand il contredit la batterie riche sur une
  entrée cohérente, ou, sur une tâche à un seul exemple, quand il écrit un littéral de cet exemple absent de l'énoncé ; avec
  `--seuil-refus P`, le gagnant du score appris est retiré aussi quand P(juste) de sa classe est sous P. Sans vert restant : pas de réponse
  (« refusées » au bilan de `systeme.py`).

### 4.2 Le réglage des critères (gagnants de la règle du lot 2 sur les quatre collectes d'entraînement)

Lecture de la première ligne : parmi les gagnants qui contredisent la batterie riche sur une entrée cohérente, 2 sont justes et 10 faux sur
MBPP train, 1 et 24 sur MBPP train à un exemple, 1 et 1 sur la fabrique.

| critère de refus | MBPP train j / f | MBPP train 1 ex. j / f | fabrique j / f | retenu |
|---|---|---|---|---|
| batterie riche contredite (entrée cohérente) | 2 / 10 | 1 / 24 | 1 / 1 | oui |
| lève sur > 50 % des entrées cohérentes | 2 / 1 | 2 / 0 | 6 / 3 | non (coupé) |
| littéral d'exemple, tâche à un exemple | — | 1 / 16 | — | oui |
| invariance violée | 2 / 7 | 1 / 5 | 0 / 1 | non (trait seulement) |
| écart de type > 0,5 | 2 / 2 | 1 / 7 | 7 / 6 | non |

Le refus par les exceptions retire plus de justes que de faux : il est codé et coupé (`SEUIL_EXCEPTIONS = 1,01`).

Le refus par P(juste) du gagnant appris (validation croisée, après les deux refus retenus) : au seuil 0,1, MBPP train perd 2 justes et
retire 6 faux, à un exemple 3 et 18 ; au seuil 0,2, MBPP train 7 et 20, à un exemple 5 et 51, fabrique 2 et 11, fabrique à un exemple 11
et 31. Sur MBPP validation recomposée au seuil 0,2 : trois assertions 19 → 18 justes, 19 → 13 faux ; à un exemple 12 → 12 justes,
42 → 24 faux.

### 4.3 Lecture

Le refus fait ce qu'on lui demande — beaucoup moins de verts faux — mais pas gratuitement sur MBPP à trois assertions : 1 juste perdu pour
3 faux retirés environ. Sur la forme de HumanEval (un exemple), il retire la moitié des verts faux et presque aucun juste (validation :
0 juste perdu, 18 faux retirés). Comme la passe compte les justes, il est proposé en variante et pas dans la configuration principale.

## 5. Deux cas concrets réels

- **Un succès : MBPP 586 (validation, forme à un exemple)**, §3.3 : la règle du lot 2 lisant l'énoncé complet rend `(a * 5)[k:][:n]`
  (faux) ; avec les exemples à part, `a[k:] + a[:k]` (juste) ; score appris : 4,52 (P = 0,44) contre 3,37 pour le suivant.
- **Un échec : MBPP train 893** (§2.3) : le score appris rend `[max(x) for x in lst]`, faux, que le filtre des exceptions du lot 2
  écartait.

## 6. Les petits manques (point 4)

- `systeme.py lancer --base-composes <chemin>` : la base des composés lue par `--composes` (relatif à `poc/`) ; posée dans chaque ouvrier
  par `poser_les_bases` (le lanceur hors dépôt de la passe du lot 2 n'est plus nécessaire). Chemin absent → `PieceAbsente`.
- `--base-compositions <chemin | aucune>` : la table des compositions justes de MBPP train d'I5 (`compositions.rkyv`, lue par
  `compositions.compositions_connues`). Cette table est construite UNIQUEMENT à partir de MBPP train (`ranger_compositions`) : « une base
  construite sans MBPP train » est donc la table vide, « aucune ». Avec les deux options, le système n'a plus aucune connaissance tirée des
  références de MBPP train, sauf `compositions/frequences.json` (log des comptes des clés d'opération des références de MBPP train, qui
  ordonne les compositions ; non retiré : il ne contient aucune expression entière).
- `composes.py construire --sans-fabrique` (pour les collectes sur la fabrique, §1) et `composes.cle_de_code`.

## 7. Les modifications des modules existants (l'ancien comportement derrière les options)

- `concours.py` : `departager_traits(tr, regle, refus=False)` (refus et règle « appris » ; sans eux, le code d'avant) ; `departager`
  (arguments optionnels) ; `concourir(…, exemples_a_part=False, traits_lot3=False, refus=False)` (les verts refusés : `refuses`) ;
  `solveur_concours(…, exemples_a_part=False, refus=False)` (enveloppe `BacQuiRefuse` sous `refus` sans l'accord ; options gardées dans
  `_options_concours`) ; `choisir_avec_accord` lit ces options (avant : la règle par défaut, même si le solveur en avait une autre —
  sans effet au lot 2, une seule règle y était employée).
- `composes.py` : `extraire(…, exclure=None)`, `construire(…, exclure=None)`, `cle_de_code`, `cles_de_la_fabrique`,
  `CHEMIN_SANS_FABRIQUE`, option `construire --sans-fabrique`.
- `systeme.py` : options `--departage`, `--exemples-a-part`, `--refus`, `--seuil-refus`, `--base-composes`, `--base-compositions`
  (`OPTIONS_DEFAUT`, `poser_les_bases`, `moteur_concours`, `nom_de_composition`) ; le bilan compte « refusées (sans réponse, lot 3) » ;
  sous l'accord, une tâche dont tous les verts sont refusés porte `refus`.
- Vérifié : la fumée de la règle du lot 2 sans les options neuves rend les mêmes 4 justes que la fumée du lot 2 (MBPP 514, 517, 518, 529).

## 8. La fumée du système complet (20 premières tâches de MBPP validation)

`systeme.py lancer --cote validation --limite 20 --budget 1000 --ouvriers 2 --dossier lot3 --concours --compositions 20 --effets 5
--composes 10` plus les options de chaque ligne ; 0 erreur dans les cinq. Lecture de la première ligne : 8 tâches ont un vert rendu, 4
sont justes (MBPP 514, 517, 518, 529), 226 s de calcul en tout, 6,5 s par tâche en médiane, aucune tâche refusée.

| options en plus | verts | justes stricts | refusées | calcul (s) | s par tâche (médiane) |
|---|---|---|---|---|---|
| (aucune : le lot 2) | 8 | 4 | 0 | 226 | 6,5 |
| `--departage appris --exemples-a-part` (proposé) | 8 | 4 | 0 | 226 | 6,4 |
| + `--refus --seuil-refus 0.2` | 8 | 4 | 0 | 225 | 6,3 |
| + `--refus --seuil-refus 0.2 --accord` | 7 | 4 | 1 (MBPP 515 ; son premier vert est faux) | 343 | 8,5 |
| proposé + `--base-composes …/composes-sans-mbpp.rkyv --base-compositions aucune` | 8 | 4 | 0 | 224 | 6,2 |

Les 20 premières tâches ne séparent pas les configurations : le score appris y fait le même choix que la règle, et aucun gagnant n'y est
sous le seuil de refus (les 7 tâches de validation où le refus agit, recomposé, sont MBPP 531, 547, 550, 556, 562, 564, 594 ; leur gagnant appris est faux sauf sur MBPP 562, P(juste) = 0,03, le juste perdu). Le chemin du
refus a donc été exercé à part sur trois d'entre elles (`--ids mbpp/531,mbpp/547,mbpp/550`, mêmes options + `--refus --seuil-refus 0.2`,
fichier `lot3/fumee-refus-531-547-550.jsonl`) : les trois finissent sans réponse ; sur MBPP 550, le concours refuse ses 20 verts, puis la
recherche d'I2 trouve des verts que l'enveloppe `BacQuiRefuse` refuse un à un (« contredit la batterie riche sur 9 (propriété, entrée
cohérente) ») en la laissant continuer. Recomposé, ces trois tâches rendaient un vert faux sans le refus. (Le message « concours : N verts
refusés » couvre aussi le cas où seul le gagnant est retiré par le seuil de P(juste).)

## 9. Pour la passe

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10 --departage appris --exemples-a-part`**, fichiers
`poc/code_sachable/departage.py` (poids `poc/data/raisonnement/lot3/departage.json`), `exemples.py`, `batterie_riche.py`.

Commandes (depuis `poc/`) :

    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.systeme lancer --cote test --budget 1000 --ouvriers 4 --dossier <dossier> \
        --concours --compositions 20 --effets 5 --composes 10 --departage appris --exemples-a-part --sortie test-lot3
    … la même avec --refus --seuil-refus 0.2 --sortie test-lot3-refus
    … la même avec --base-composes data/raisonnement/lot2/composes-sans-mbpp.rkyv --base-compositions aucune --sortie test-lot3-sans-mbpp
    … les trois sur HumanEval : --jeu humaneval --cote test

Ce qui est attendu, d'après le réglage (pas une prédiction de chiffre) : sur MBPP test, un écart au lot 2 de l'ordre du bruit (le score ne
gagne rien sur MBPP train à trois assertions, 71 = 71) ; sur HumanEval, l'effet des exemples à part et du score sur la forme à un exemple
(validation : 9 → 12). Avec `--refus --seuil-refus 0.2` : moins de verts faux, quelques justes en moins sur MBPP.

## 10. Non fait

- Aucune mesure sur MBPP test ni HumanEval.
- La batterie riche est écrite à la main (mots → propriétés) ; ses propriétés ne viennent pas d'un apprentissage.
- MBPP 502 n'est pas vérifiable sans test ; d'après les poids, il n'est pas corrigé à coup sûr (§2.3).
- La validation de MBPP à trois assertions ne sépare pas la règle du score (les deux au plafond du concours, 18 / 18).
- Le coût d'exécution : un vert qui fabrique une très grande liste (`list(range(x + 1))[x:]` sur un x tiré de l'ordre du milliard)
  fait atteindre le délai de chaque entrée ; sur la fabrique, une tâche (`Scale.fit_deriv`) a pris 82 s de concours et ~25 min de juge
  strict à la collecte. Sans effet sur la passe (le juge n'y juge que le vert rendu), noté.

## 11. À takalaya

- Rien de bloquant. Les traits et verdicts des classes sont rangés en fichiers (`lot3/concours-*.jsonl.gz`) ; un calque des « classes
  vertes jugées » (une classe = un nœud, ses traits en attributs, son verdict en fait) permettrait de réentraîner le score sans relire les
  fichiers, et de ranger sur chaque composé les tâches où il a été vert et juste (le lien `vert_juste` déclaré au lot 2).

## 12. Fichiers et commits

- Code : `poc/code_sachable/departage.py`, `batterie_riche.py`, `exemples.py` ; modifiés `concours.py`, `composes.py`, `systeme.py` ;
  test `poc/tests/test_raisonnement_lot3.py`.
- Données (`poc/data/raisonnement/lot3/`) : `composes-sans-fabrique.rkyv` ; collectes `concours-mbpp-train.jsonl.gz`,
  `concours-mbpp-train-un-exemple.jsonl.gz`, `concours-fabrique.jsonl.gz`, `concours-fabrique-un-exemple.jsonl.gz`,
  `concours-mbpp-validation.jsonl.gz`, `concours-mbpp-validation-un-exemple.jsonl.gz`,
  `concours-mbpp-validation-un-exemple-sans-exemples-a-part.jsonl.gz` (chaque vert : traits du lot 2 et du lot 3, verdict du juge strict de
  sa classe ; chaque classe : ses valeurs sur les entrées tirées, coupées à 160 caractères) ; modèle `departage.json` (poids, et la
  validation croisée) ; fumées `fumee-*.jsonl`, `fumee-*.bilan.json` ; `essai-val6.jsonl.gz` (essai de la collecte).
- Scripts d'analyse (hors dépôt) : `/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/lot3/`
  (`balayage.py`, `seuil_proba.py`, `analyse_refus.py`, `cas.py`, `file.sh`, `fumees.sh`).
- Commits : 7006fa2, bbe20a5, et ceux de ce rapport.
