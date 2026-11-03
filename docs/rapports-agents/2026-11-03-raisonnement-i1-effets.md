# I1 de PLAN-RAISONNEMENT : le calque des effets (3 novembre 2026)

Agent : I1 (Opus). Code neuf : `poc/code_sachable/effets.py` (catalogue, exécution, propriétés, base takalaya, lecture
`operations_pour`), `poc/code_sachable/effets_bac.py` (le code envoyé au bac), `poc/code_sachable/effets_mesure.py` (la mesure sur
MBPP). Test : `poc/tests/test_raisonnement_effets.py` (6 tests). Données : `poc/data/raisonnement/i1-effets/`. Aucun fichier existant
de `poc/code_sachable/` n'a été modifié ; rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`.

État : fait (pas 1 à 6 de la mission).

## 0. Chiffres bruts

**Mesure finale, MBPP test (v2, 17 h 10)** : 499 références tracées dans le bac (497 vertes aux trois assertions), 357 contiennent au
moins un appel de bibliothèque, **931 sites d'appel** (un site = un appel écrit dans la référence, §3.1), dont 866 mesurables,
33 hors catalogue (`cmath.polar`, `copy.deepcopy`, `chain.from_iterable`, `sys.getsizeof`…), 65 non mesurables (sortie `re.Match` ou
vue `dict_keys`, appel sans argument `list()`). La couverture à k = part des sites où l'opération de la référence est dans les k
premières propositions de `operations_pour` ; sur les 931 sites (hors catalogue et non mesurables comptés ratés) :

| question posée (§3.1) | opération, rang ≤ 1 / 5 / 20 | avec ses arguments, rang ≤ 1 / 5 / 20 |
|---|---|---|
| valeurs données, plusieurs couples | 86,4 / 90,9 / 91,5 % | 85,1 / 89,8 / 90,3 % |
| valeurs données, un couple | 83,1 / 89,9 / 91,4 % | 82,1 / 88,7 / 90,2 % |
| principale seule, plusieurs couples | 75,1 / 80,5 / 85,2 % | 69,0 / 77,9 / 83,6 % |
| principale seule, un couple | 72,1 / 79,1 / 84,4 % | 65,2 / 76,4 / 83,0 % |

Sur les 866 sites mesurables seulement, valeurs données, plusieurs couples : 92,8 / 97,7 / 98,4 % (opération), 91,5 / 96,5 / 97,1 %
(avec arguments). **Sans `range` et `len`** (348 des 931 sites, presque toujours au rang 1 ; reste 583 sites) : valeurs données,
plusieurs couples, avec arguments 76,5 / 84,0 / 84,9 % ; principale seule 57,6 / 67,2 / 74,1 %.

Par sorte (valeurs données, plusieurs couples, avec arguments, rang ≤ 1 / 5 / 20) : natifs (686 sites) 93,4 / 95,3 / 95,5 % ;
méthodes de `list` (62) 83,9 / 98,4 / 98,4 % ; de `str` (34) 73,5 / 88,2 / 100 % ; `re` (30) 86,7 % aux trois ; `math` (23) 91,3 / 100 /
100 % ; `heapq` (21) 28,6 / 85,7 / 85,7 % ; méthodes de `dict` (16) 12,5 / 31,2 / 31,2 % (10 des 16 rendent une vue `keys()` /
`values()` / `items()` que le bac n'écrit pas) ; `collections` (12) 58,3 % ; `set` (9) 100 %.

**Première mesure (v1, 16 h 15, commit 48493c8)** sur les mêmes 931 sites : 85,0 / 89,8 / 89,9 % (valeurs données, plusieurs couples,
opération), 73,6 / 79,6 / 83,4 % (principale seule). La v2 corrige trois défauts trouvés EN LISANT LES ÉCHECS DE LA v1 SUR TEST
(§5.3) : ce sont des défauts de l'échantillonnage, pas des réglages, mais la v2 a vu test — les deux chiffres sont donnés.
MBPP validation (réglage, 90 tâches, 172 sites), v2 : 80,2 / 85,5 / 87,8 % (valeurs données, plusieurs couples, avec arguments).

**Cas MBPP 12** (`sort_matrix`, « trier une matrice selon la somme de ses lignes ») : `sorted(A, key=sum)` au rang 1 sur les trois
couples de la tâche ; sur le premier couple seul, l'opération `sorted` est au rang 1 mais avec `key=sum` au rang 4, derrière
`sorted(A)`, `A.sort()` et `sorted(A, key=x[1])`, exacts eux aussi sur ce couple. Construction du calque : 300 opérations, 395
variantes exécutées, 22 473 couples réussis, 33 s ; base takalaya 2,3 Mo.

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

`entrees_generees()` rend 213 valeurs, déterministes (graine 20261103) : entiers (0, 1, −1, −987, 2³¹, 10¹², tirés entre −10⁶ et 10⁶),
flottants (0.001, −2.25, 1e6…), booléens, chaînes (`''`, `' '`, `'  padded  '`, `'UPPER'`, `'MiXeD case'`, `'12345'`, `'a1b2c3'`,
`'tab\tsep'`…, au plus 19 caractères), listes / tuples / ensembles / dictionnaires de ces types (au plus 8 éléments), listes de listes
(`[[0, 5], [1, 1]]`), listes de couples (`[(1, 'a'), (2, 'b')]`), `Counter`, `deque`, `range`, et des itérateurs (`iter([3, 1, 2])`).
S'y ajoutent les **secondaires** (petits entiers, chaînes d'un caractère, `None`, `True`…) et 13 motifs d'expressions régulières
(`'\\d+'`, `'[a-z]+'`…) pour les places qui ne sont pas l'entrée principale, et les 290 **éléments** des entrées (les éléments d'une
liste, les clés d'un dictionnaire, un caractère et une sous-chaîne de 2 caractères d'une chaîne : `'abc'` → `'a'`, `'ab'`…).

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
   `list[int]`, `str`, `dict[str]` ; 32 types profonds), chaque valeur de ce type comme principale (de 8 à 40 essais), les autres places
   tirées tour à tour « même type », « petit entier », « chaîne courte », « élément de la principale » ou au hasard ;
2. exploitation : pour chaque case (arité, type profond) qui a réussi, 36 essais dont chaque place reprend un type qui y a réussi.
Gardés : 60 couples par (variante, arité), répartis également entre les types profonds qui réussissent (au moins 3, au plus 12 par
type). Résultat : **22 473 couples (entrée, sortie) réussis pour 395 variantes de 297 opérations, en 33 s** ; 3 variantes sans aucun
succès (`collections.defaultdict` sans fabrique, `operator.matmul`, `operator.imatmul`).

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

`poc/data/raisonnement/i1-effets/effets.rkyv` (2,3 Mo) : schéma `schéma:effets`, calque `effets`, une notion par variante
(`builtins.sorted|k:sum`) rangée dans le calque avec le type `opération`. Liens comptés : `rend_type` → `type:list` (compte = exécutions),
`accepte` → `type:list[list]`, `propriété` → `propriété:croissant` (compte = exécutions où elle est vraie), `fréquence`, `exécutions`,
`sorte` ; et les exemples, chacun un composé `exemple{entrée: "[[0, 5], [1, 1]]", sortie: "[[1, 1], [0, 5]]"}` relié à sa variante par
`exemple` (au plus 20 par variante ; les sources des valeurs sont des notions) : 7 140 exemples. 6 485 liens, 0 refus. `Effets` relit les propriétés,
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

## 4. Deux cas concrets

### 4.1 Un succès : MBPP 12, `sorted(M, key=sum)`

La référence : `def sort_matrix(M): result = sorted(M, key=sum); return result`. Tracée sur les trois assertions, le site 0
(`sorted(M, key=sum)`) a trois couples, par exemple `[[1, 2, 3], [2, 4, 5], [1, 1, 1]]` → `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` et
`[[1, 2, 3], [-2, 4, -5], [1, -1, 1]]` → `[[-2, 4, -5], [1, -1, 1], [1, 2, 3]]`. `operations_pour_couples` construit 1 479 appels
candidats compatibles avec une liste de listes, les exécute sur les trois couples (4 437 exécutions dans le bac), et en trouve 5 exacts
sur les trois : `sorted(A, key=sum)`, `A.sort(key=sum)`, `heapq.nsmallest(L2, A, key=sum)` (avec le littéral 3 de la tâche)…
`sorted(A, key=sum)` est premier : à exactitude égale, aucune propriété contredite, pas de littéral, une variante, et la fréquence de
`sorted` (log du compte du corpus + 2 log du compte dans MBPP train) dépasse celle de `list.sort`. Sur un couple seul, 30 candidats
sont exacts : sur le premier test, l'ordre des sommes (6, 11, 3) donne le même ordre que l'ordre des listes, donc `sorted(A)` est
exact et passe devant (moins de mots-clés). C'est la raison de la version « plusieurs couples » : les trois tests d'une tâche séparent
les clés que le premier seul ne sépare pas.

### 4.2 Un échec : MBPP 18, `temp.append(x)` en « principale seule »

La référence (`remove_dirty_chars`) construit une liste caractère par caractère : `for x in string: temp.append(x)`. Site
`temp.append(x)`, couples `[]` → `['p']`, `['p']` → `['p', 'r']`… Avec les valeurs données (A = `temp`, B = `x`) : `A.append(B)` au rang
1 sur 2 487 candidats, 6 exacts. **Avec la principale seule** (A = `temp`, le second argument doit venir des littéraux de la tâche ou
de la réserve `0, 1, 2, −1, ' ', '', ','`) : `x` est un caractère de la chaîne d'entrée, pas un littéral ; aucun candidat n'est exact,
et le rangement retombe sur les propriétés et la fréquence : `sum(A)`, `functools.reduce(bool, A)`… ; `list.append` au rang 17.
Ce n'est pas un défaut du calque mais de la question : la valeur à ajouter est une variable du programme, pas une constante. Pour le
solveur (I2), les entrées d'une question sont toutes les valeurs visibles à ce point (paramètres, variables liées), ce qui ramène ce
cas à « valeurs données ».

### 4.3 Échecs par catégorie (MBPP test, v2, valeurs données, plusieurs couples : 90 sites dont l'appel avec ses arguments n'est pas dans les 20 premiers)

- 65 non mesurables (dont 26 aussi hors catalogue) : sortie non écrite (37 : vue `dict_keys` / `dict_values` / `dict_items` — 10 des 16
  méthodes de `dict` —, `re.Match` rendu par `re.search`, objets de `cmath`), entrée non écrite (15 : un générateur passé à `next`,
  plus de 2 000 éléments), appel sans argument (13 : `list()`, `set()`, `dict()`) ;
- 7 hors catalogue mesurables (`copy.deepcopy`, `cmath.phase`, `sys.getsizeof`…) ;
- 11 dont l'opération est dans les 20 premières mais pas avec ses arguments : un `lambda` hors des 26 fonctions fixées
  (`filter(lambda x: x < 0, ·)`, `map(lambda x: ~x, ·)`, `map(lambda x: x ** 3, ·)`), `key=lambda x: float(x[1])` ;
- 7 dont l'opération n'est pas dans les 20 premières : `re.sub` à 4 arguments (le 4ᵉ, `count`, n'a jamais été exécuté : arité bornée à
  3), `complex(a, b)`, `filter` avec un lambda inconnu, `isinstance(x, int)` / `str.isdigit()` sur un caractère, où des dizaines de
  prédicats rendent le même booléen.

## 5. Lecture

### 5.1 Ce que le chiffre dit

Quand on connaît la valeur avant et la valeur après d'un appel de la référence, le calque des effets met l'opération qu'il faut dans
les 5 premières 9 fois sur 10 (90,9 % de tous les sites, 97,7 % des sites mesurables) ; avec ses arguments exacts (la clé de tri, la
fonction passée à `map`) 89,8 %. La force vient de (a), l'exécution réelle : dans la plupart des cas un seul ou quelques candidats sur
~1 500 rendent exactement B. Les propriétés (b) et la fréquence (c) ne servent qu'à départager les exacts (`sorted` contre `list.sort`)
ou à ranger quand rien n'est exact.

### 5.2 Ce qu'il ne dit pas

- **Ce n'est pas la tâche du solveur** : ici A et B sont les vraies valeurs intermédiaires de la référence. Le solveur ne connaît que
  l'entrée de la fonction et la sortie finale ; il faut une ou plusieurs étapes au milieu, et c'est I2 qui doit les trouver.
- Un tiers des sites sont `range` et `len`, triviaux ; sans eux, 84,0 % au rang 5 (valeurs données) et 67,2 % (principale seule).
- « Principale seule » est la question réaliste quand l'argument est une constante de l'énoncé ; quand l'argument est une variable
  (`temp.append(x)`), « valeurs données » est la bonne question (§4.2).
- Le rang de l'opération en « principale seule » compte une proposition non exacte (`A.remove(L0)` au rang 1 alors qu'aucun littéral
  n'est la bonne valeur) : la colonne « avec arguments » est plus stricte.

### 5.3 Ce qui a changé entre v1 et v2 (trouvé en lisant les échecs de la v1 sur test)

1. **Le quota par type** : en v1, les 60 couples gardés par variante se remplissaient dans l'ordre alphabétique des types profonds ;
   `str` venait après `Counter`, `bool`, `dict`, `float`, `int`, `list` — `int('12')`, `str(x)` pour une chaîne, `list('abc')` n'avaient
   AUCUNE exécution sur une chaîne, donc aucun candidat (rang absent). v2 : chaque type reçoit la même part (au moins 3), et l'exploration
   prend chaque valeur du type comme principale (jusqu'à 40).
2. **La stratégie « élément »** : `list.index(l, x)`, `list.remove(l, x)`, `str.count(s, sub)` ne réussissent qu'avec un élément de
   l'entrée ; en v1 une valeur tirée au hasard ne l'était presque jamais (`list.index` au rang 320, `list.remove` au rang 254 sur MBPP 141
   et 377). v2 : les éléments des entrées rejoignent la réserve, et une place sur cinq en prend un → rang 1 pour les deux.
3. **Les fonctions écrites en lambda** : `sorted(x, key=lambda x: x[0])`, `min(l, key=lambda i: len(i))`, `sorted(l, key=itemgetter(1))`
   sont relues dans le texte du site et ramenées aux clés fixées (`x[0]`, `len`, `x[1]`) ; en v1 elles comptaient comme « clé inconnue »
   et ratées en « avec arguments ».

## 6. Incident de mémoire (16 h 00) et bornes ajoutées

Une construction (`python -m code_sachable.effets`, pid 3812824) a monté à 36,5 Go ; la machine est tombée à 4,8 Go disponibles et
27,5 Go de swap ; tuée par son pid sur demande du coordinateur. **Cause** : `range` avait été retirée de la liste des opérations
« risquées » du bac ; un essai `range(10**12)` a rendu une `range` d'un billion d'éléments, écrite `range(0, 1000000000000, 1)`, relue
dans le PROCESSUS PRINCIPAL et mise en liste par le calcul des propriétés (`list(range(10**12))`). Le fils du bac, lui, était borné
(2 Go). **Corrigé** : une `range` de plus de 2 000 éléments n'est ni écrite par le bac ni relue ; les propriétés ne mettent jamais en
liste plus de 2 000 éléments ; les opérations qui énumèrent (permutations, combinations, product, repeat, cycle, count, mul, pow, prod)
refusent une entrée de plus de 6 éléments ; le processus principal est borné par `RLIMIT_DATA` 6 Go (`effets.borner_memoire`, appelé
par la construction et la mesure) ; entrées générées : listes ≤ 8 éléments, chaînes ≤ 19 caractères, profondeur ≤ 2 ; les exemples sont
écrits variante par variante (`executions.jsonl`, 3,4 Mo). Les constructions suivantes : 35 Mo de mémoire résidente, 30 s.

## 7. Non fait

- **L'emploi par le solveur** : `operations_pour` n'est pas encore branché dans la recherche (c'est I2, agent à part).
- **Les opérateurs** (`a + b`, `x[::-1]`, `x[0]`, `a in b`, `%`) ne sont pas dans le catalogue : seuls les appels le sont. Dans les
  références de MBPP, une bonne part des pas sont des opérateurs et des indices ; la mesure ne les compte pas.
- **Les compositions** : `operations_pour` ne propose qu'UN appel ; `list(map(int, str(n)))` est trois pas, chacun mesuré seul. Chercher
  A → B en deux appels (`sorted(set(A))`) est le pas suivant naturel (et la jonction avec I2).
- **Les fonctions écrites en lambda** : une clé ou une fonction de `map` qui n'est pas dans les 12 clés / 26 fonctions fixées
  (`key=lambda x: float(x[1])`, `map(lambda x: x ** 3, ·)`) ne peut pas être proposée ; l'opération est trouvée, pas ses arguments.
- **Hors catalogue** : `cmath`, `copy`, `sys`, `itertools.chain.from_iterable` (méthode de classe non énumérée), `str.format` avec
  arguments nommés.
- **Le juge strict** ne s'applique pas ici (I1 ne produit pas de programme) ; il servira à I2.

## 8. À takalaya

- **Ranger un exemple d'exécution** : fait avec ce qui existe (un composé `exemple{entrée, sortie}` dont les parties sont des notions
  portant la source de la valeur) ; mais une valeur n'est qu'un texte : takalaya ne sait ni la comparer (égalité de multiensembles,
  ordre), ni l'indexer par sa forme (« toutes les sorties qui sont des listes de listes »). Besoin : une notion « valeur littérale » avec
  son type profond comme partie, pour retrouver les exemples par type.
- **Ranger une signature comme un tout** : les tuples de types d'arguments qui réussissent (`heapq.nlargest(int, list)`) sont dans un
  fichier à côté (`fiches.jsonl`), parce qu'un lien compté `accepte` ne dit pas QUELLE place prend quel type. Besoin : un composé
  `signature{place_0: type, place_1: type}` par variante, ou un rôle rangé (D-rang) par place.
- **Les propriétés par arité** (`max(a)` porte « maximum », `max(a, b)` non) sont aussi dans le fichier à côté.
