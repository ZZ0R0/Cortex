# I1 de PLAN-RAISONNEMENT : le calque des effets (3 novembre 2026)

Agent : I1 (Opus). Code neuf : `poc/code_sachable/effets.py` (catalogue, exécution, propriétés, base takalaya, lecture
`operations_pour`), `poc/code_sachable/effets_bac.py` (le code envoyé au bac), `poc/code_sachable/effets_mesure.py` (la mesure sur
MBPP). Test : `poc/tests/test_raisonnement_effets.py` (6 tests). Données : `poc/data/raisonnement/i1-effets/`. Aucun fichier existant
de `poc/code_sachable/` n'a été modifié ; rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`.

État : fait (pas 1 à 6 de la mission).

## 0. Chiffres bruts

**Première mesure, MBPP test (v1, 16 h 15)** : 499 références tracées dans le bac (497 vertes aux trois assertions), 357 contiennent au
moins un appel de bibliothèque, **931 sites d'appel**, dont 866 mesurables, 33 hors catalogue (`cmath.polar`, `copy.deepcopy`,
`chain.from_iterable`…), 65 non mesurables (sortie `re.Match`, appel sans argument `list()`). Couverture (rang ≤ 1 / 5 / 20), sur les
931 sites (hors catalogue et non mesurables comptés ratés) :

| question | opération | avec ses arguments |
|---|---|---|
| valeurs données, plusieurs couples | 85,0 / 89,8 / 89,9 % | 83,2 / 87,5 / 87,6 % |
| valeurs données, un couple | 81,7 / 88,8 / 89,7 % | 80,7 / 86,7 / 87,3 % |
| principale seule, plusieurs couples | 73,6 / 79,6 / 83,4 % | 67,3 / 75,9 / 79,6 % |
| principale seule, un couple | 70,6 / 78,1 / 82,4 % | 63,9 / 74,5 / 78,5 % |

Sans `range` et `len` (348 des 931 sites, presque toujours au rang 1) : valeurs données, plusieurs couples, avec arguments 73,6 / 80,4 /
80,6 % ; principale seule 55,1 / 64,2 / 69,6 %. MBPP validation (réglage, 172 sites) : 79,7 / 84,9 / 86,0 % (valeurs données, plusieurs
couples, avec arguments). Cas MBPP 12 : `sorted(A, key=sum)` au rang 1 sur les trois couples de la tâche, au rang 3 sur le premier
seul (derrière `sorted(A)` et `A.sort()`, exacts eux aussi sur ce couple).

## 1. De quoi il s'agit

**Le défaut que I1 attaque** (PLAN-RAISONNEMENT §1.1) : le solveur range ses options par leur fréquence. Pour « trier les lignes d'une
matrice par leur somme » (MBPP 12), il propose `sorted(M, key=sorted)`, parce que `key=sorted` est une clé fréquente, sans savoir ce
que l'appel produit.

**Un effet** = ce qu'une opération fait d'une valeur, constaté en l'exécutant. Exemple : `sorted` appliqué à `[3, 1, 2]` rend
`[1, 2, 3]` ; sur toutes ses exécutions, la sortie a les mêmes éléments que l'entrée (« même contenu ») et elle est rangée dans l'ordre
croissant (« croissant »). Le **calque des effets** range ces constats dans takalaya, opération par opération.

**La question qu'il sert** : « quelles opérations transforment la valeur A en la valeur B ? ». Pour MBPP 12 : A = `[[1, 2, 3], [2, 4, 5],
[1, 1, 1]]`, B = `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`. La réponse attendue en tête : `sorted(A, key=sum)`.

## 2. Ce qui a été construit

### 2.1 Les entrées générées (pas 1)

`entrees_generees()` rend 233 valeurs, déterministes (graine 20261103) : entiers (0, 1, −1, −987, 2³¹, 10¹², tirés entre −10⁶ et 10⁶),
flottants (0.001, −2.25, 1e6…), booléens, chaînes (`''`, `' '`, `'  padded  '`, `'UPPER'`, `'MiXeD case'`, `'12345'`, `'a1b2c3'`,
`'tab\tsep'`…, au plus 19 caractères), listes / tuples / ensembles / dictionnaires de ces types (au plus 8 éléments), listes de listes
(`[[0, 5], [1, 1]]`), listes de couples (`[(1, 'a'), (2, 'b')]`), `Counter`, `deque`, `range`, et des itérateurs (`iter([3, 1, 2])`).
S'y ajoutent les **secondaires** (petits entiers, chaînes d'un caractère, `None`, `True`…) et 13 motifs d'expressions régulières
(`'\\d+'`, `'[a-z]+'`…) pour les places qui ne sont pas l'entrée principale.

### 2.2 Le catalogue (pas 2)

300 opérations : 35 natifs (`len`, `sorted`, `sum`, `min`, `max`, `abs`, `reversed`, `set`, `zip`, `enumerate`, `map`, `filter`,
`isinstance`, `int`, `str`, `range`…), les méthodes publiques de `str` (47), `list` (11), `dict` (11), `set` (17), `tuple` (2) et 5 de
`Counter`, les fonctions et classes publiques de `math`, `re`, `collections`, `itertools`, `heapq`, `bisect`, `string`, et en plus
`functools`, `operator`, `statistics`. Tout le module est pris (pas de coupe par fréquence) ; la fréquence sert au rangement (§2.5).
Exclus : ce qui touche au système ou n'est pas une transformation de valeur (`open`, `eval`, `print`, `id`, `getattr`, `re.compile`,
`functools.partial`…).

Une **variante** = une opération avec ses arguments simples fixés : `sorted` a 19 variantes (`key=` parmi 12 clés — `len`, `sum`, `abs`,
`str`, `int`, `str.lower`, `max`, `min`, `x[0]`, `x[1]`, `x[-1]`, `-x` —, `reverse=True`, et 6 clés avec `reverse=True`) ; `map`,
`filter`, `functools.reduce`, `itertools.*while` prennent une fonction en premier argument, choisie parmi 26 (`int`, `str.upper`,
`operator.add`, `lambda x: x % 2 == 0`…). 398 variantes en tout. L'arité est lue par `inspect.signature` (`str.replace(self, old, new)` →
3 arguments) ; sans signature (`max`, `range`, `int`), elle est essayée de 1 à 3.

### 2.3 L'exécution dans le bac (pas 2)

Tout est exécuté dans le bac de C2 (`bac.py` : processus fils sous `unshare -rn`, sans réseau, 2 Go de mémoire, 0,5 s par appel), par
l'opération `appels` existante : le programme envoyé (`effets_bac.AIDE`) contient les entrées écrites en source, et chaque expression
évaluée est un appel `__app(sorted, (12,), 'k:sum', -1)` qui rend `('ok', 'list', '[[1, 1], [0, 5]]', 0)`.

L'**effet** d'un appel est la valeur rendue, sauf pour une méthode qui modifie son receveur et rend `None` (`list.sort`, `list.append`,
`heapq.heapify`) : l'effet est alors le receveur après l'appel. Un itérateur rendu (`reversed`, `zip`, `map`) est lu jusqu'à 200 éléments.

**Deux phases par variante** :
1. exploration : pour chaque arité et chaque **type profond** de l'entrée principale (le type et celui de ses éléments : `list[list]`,
   `list[int]`, `str`, `dict[str]` ; 73 types profonds), 8 essais dont les autres places sont tirées « même type », « petit entier »,
   « chaîne courte » ou au hasard ;
2. exploitation : pour chaque case (arité, type profond) qui a réussi, 36 essais dont chaque place reprend un type qui y a réussi.
Gardés : au plus 12 couples par case et 60 par (variante, arité). Résultat : **21 879 couples (entrée, sortie) réussis pour 393
variantes de 295 opérations, en 32 s** ; 5 variantes sans aucun succès (`str.index`, `str.rindex` : une sous-chaîne tirée au hasard
n'est presque jamais dans la chaîne ; `collections.defaultdict`, `operator.matmul`).

Bornes de sécurité (après l'incident de mémoire du §6) : une opération qui énumère (`itertools.permutations`, `product`, `repeat`,
`operator.mul`, `pow`…) refuse une entrée de plus de 6 éléments ; `math.factorial`, `str.zfill`, `str.center`… refusent un entier de
plus de 10 000 ; une `range` de plus de 2 000 éléments n'est ni écrite ni relue ; le processus principal est borné par `RLIMIT_DATA`
6 Go.

### 2.4 Les propriétés (pas 3)

Une **propriété** est un test sur un couple (entrée principale e, effet s) qui rend vrai, faux, ou « ne s'applique pas ». La liste est
fermée, 28 propriétés : rend un booléen / None / un entier / un itérateur ; même type ; identité ; même longueur ; plus court ; plus
long ; même contenu (multiensemble) ; sous-multiensemble ; croissant ; décroissant ; inversé ; dédoublonné ; filtré (sous-suite plus
courte, ordre gardé) ; élément de l'entrée ; préfixe ; suffixe ; casse changée ; somme ; produit ; compte (= `len(e)`) ; maximum ;
minimum ; contient l'entrée ; non négatif ; longueur plus un. Exemple : `([3, 1, 2], [1, 2, 3])` → croissant, même contenu, même
longueur vrais, identité faux.

Une variante **porte** une propriété quand elle est vraie sur au moins 5 de ses exécutions et fausse sur aucune (calculé aussi arité par
arité : `max(a)` porte « maximum », `max(a, b)` non). Exemples réels : `sorted` → croissant, même contenu, même longueur ;
`sorted(·, reverse=True)` → décroissant ; `sorted(·, key=sum)` → même contenu, même longueur (pas croissant : l'ordre des listes n'est
pas celui de leur somme) ; `str.upper` → casse changée, même longueur, même type ; `len` → compte, rend un entier ; `list.append` →
longueur plus un ; `reversed` → inversé, rend un itérateur. 1,71 propriété par variante en moyenne.

### 2.5 La base takalaya (pas 4)

`poc/data/raisonnement/i1-effets/effets.rkyv` (2,4 Mo) : schéma `schéma:effets`, calque `effets`, une notion par variante
(`builtins.sorted|k:sum`) rangée dans le calque avec le type `opération`. Liens comptés : `rend_type` → `type:list` (compte = exécutions),
`accepte` → `type:list[list]`, `propriété` → `propriété:croissant` (compte = exécutions où elle est vraie), `fréquence`, `exécutions`,
`sorte` ; et 6 949 exemples, chacun un composé `exemple{entrée: "[[0, 5], [1, 1]]", sortie: "[[1, 1], [0, 5]]"}` relié à sa variante par
`exemple` (au plus 20 par variante ; les sources des valeurs sont des notions). 6 105 liens, 0 refus. `Effets` relit les propriétés,
les types rendus et les fréquences dans la base (membres du calque, puis `links_typed`).

À côté, en fichiers : `fiches.jsonl` (les **signatures** : les tuples de types d'arguments qui ont réussi, `('list', 'int')` pour
`heapq.nlargest`), `executions.jsonl` (tous les couples), `frequences.json`.

### 2.6 La lecture `operations_pour` (pas 5)

`Effets.operations_pour(A, B, k)` et `Effets.operations_pour_couples([(entrées, sortie), …], k, littéraux)` :
1. **candidats** : pour chaque variante et chaque arité exécutée, chaque place accepte les familles de types qu'elle a reçues
   (int ≈ float ≈ bool ; list ≈ tuple ≈ deque ≈ range ; set ≈ frozenset ; dict ≈ Counter ; les itérateurs ensemble) ; la place
   principale prend une entrée, les autres une entrée ou un littéral (ceux de l'énoncé et des tests) ; au plus 16 appels par variante et
   arité (40 pour `map` / `filter`) ;
2. **(a) exactitude** : chaque candidat est exécuté dans le bac sur chaque couple et comparé à la sortie voulue (2 = égal et même type,
   1 = égal à un itérateur près, liste ≈ tuple, flottants à 10⁻⁶) ;
3. **(b) propriétés** : nombre de propriétés de la variante que les couples contredisent (et le type rendu jamais vu pour ce type
   d'entrée) ;
4. **départage** : le plus simple (moins d'entrées laissées de côté, de littéraux, de mots-clés), puis **(c) la fréquence** : log du
   compte du corpus côté train (`gabarits.pkl` de C2) + 2 × log du compte dans les références de MBPP train ; pour une clé de tri, le
   compte de cette clé dans MBPP train (`key=sum` 9 fois…).
Coût : 0,06 à 0,1 s pour un couple (~600 à 1 200 appels exécutés).

## 3. La mesure (pas 6)

### 3.1 Ce qu'on mesure

Un **site** = un appel écrit dans une référence de MBPP (`sorted(M, key=sum)` dans `sort_matrix`). La référence est **instrumentée**
(`effets_mesure.instrumenter` : chaque appel `f(a, k=c)` devient `_i1_appel(site, f, a, k=c)`, par `ast`), puis exécutée dans le bac sur
ses trois assertions ; chaque appel dont la cible est une opération de la bibliothèque (pas une fonction de la référence ni un lambda)
est enregistré au plus 3 fois par site et par assertion : nom de l'opération, valeurs d'entrée (receveur compris), mots-clés, sortie
(ou receveur après une méthode qui modifie). Un argument itérateur (un générateur passé à `max`) est lu en entier et rendu à la fonction
sous forme `iter(liste)`, pour pouvoir l'écrire.

Pour chaque site, quatre questions à `operations_pour_couples` :
- **valeurs données** : toutes les valeurs d'argument de l'appel sont données comme entrées A, B, C (le `' '` de `s.split(' ')` aussi) ;
- **principale seule** : seule l'entrée principale est donnée (le receveur d'une méthode, sinon le premier argument, ou celui que
  `PRIMAIRE` désigne : l'itérable de `heapq.nlargest`, la chaîne de `re.findall`) ; les autres arguments doivent venir des littéraux de
  l'énoncé et des tests de la tâche, ou de la réserve `0, 1, 2, −1, ' ', '', ','` ;
- chacune sur **plusieurs couples** (tous ceux du site, jusqu'à 9) ou sur **un couple** (le premier).

Deux rangs : **opération** = rang de la première proposition dont l'opération est celle de la référence (`builtins.sorted`) ;
**avec arguments** = rang de la première qui a aussi la même variante (`key=sum`), les mêmes fonctions passées (`map(int, ·)`) et, dans
« valeurs données », chaque entrée à sa place. Couverture à 1 / 5 / 20 = part des sites dont le rang est ≤ 1 / 5 / 20. Le dénominateur
« tous » compte les sites hors catalogue (`cmath.polar`, `sys.getsizeof`) et non mesurables (sortie `re.Match`, appel sans argument
`list()`) comme ratés.

Les réglages (départage par simplicité, échantillonnage en deux phases, propriétés à 5 exécutions) ont été faits sur MBPP validation
(90 tâches, 172 sites) ; MBPP test (500 tâches, protocole A) est mesuré une fois, avec ces réglages.
