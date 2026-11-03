# I2 de PLAN-RAISONNEMENT : la recherche dirigée par les valeurs (3 novembre 2026)

Agent : I2 (Opus). Code neuf : `poc/code_sachable/recherche_valeurs.py` ; test : `poc/tests/test_raisonnement_recherche_valeurs.py`.
Données : `poc/data/raisonnement/i2-recherche-valeurs/` (un `.jsonl` par tâche et un `.bilan.json` par mesure). Rien de modifié dans
les fichiers existants de `poc/code_sachable/`, ni dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`.

## 0. De quoi il s'agit

**La tâche** est celle de C2 à C4c : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles
(protocole A de MBPP). Cas réel, MBPP 12 : « Write a function to sort a given matrix in ascending order according to the sum of its
rows. », `def sort_matrix(M):`, assertion visible `sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]]) == [[1, 1, 1], [1, 2, 3], [2, 4, 5]]`
et deux autres. Référence : `result = sorted(M, key=sum)` puis `return result`.

**La recherche actuelle** (le témoin) est le solveur de l'énoncé (C4 suite, `enonce.solveur_enonce`) : une recherche meilleur d'abord
dans les listes des tuteurs (forme de l'instruction, gabarit de l'expression, noms, littéraux…), la priorité d'un programme partiel
étant la somme des log-scores de ses choix. Chaque programme complet est exécuté avec les trois assertions ; le premier qui les passe
(le premier **vert**) est rendu. Le **budget** = nombre de programmes complets distincts exécutés avant ce vert (100, 1 000, 10 000).
Un vert est **juste** au juge strict de C4c quand il rend la même valeur que la référence sur ~260 entrées tirées ; l'**ancien juge**
compare sur des entrées voisines des tests et sur les assertions cachées. Chiffres de C4c sur MBPP test (499 tâches) à 100 / 1 000 /
10 000 programmes : 20 / 35 / **45** justes au juge strict, 25 / 42 / 54 à l'ancien.

Ce que le témoin ne fait jamais : regarder ce que calcule un programme avant qu'il soit complet. MBPP 17 (« périmètre d'un carré »,
`def square_perimeter(a):`) : le témoin essaie `return a * a`, `return range(a)`, `return a * square_perimeter` (TypeError), `return
square_perimeter(a)` (RecursionError)… et ne trouve `v1 = 4 * a` puis `return v1` qu'au 45ᵉ programme.

## 1. Ce qui a été construit

### 1.1 Le but en valeurs

Le **but** d'une tâche = les couples (entrée, sortie attendue) lus dans les assertions visibles (`lire_but`). MBPP 12 : entrées
`([[1, 2, 3], [2, 4, 5], [1, 1, 1]],)`, `([[1, 2, 3], [-2, 4, -5], [1, -1, 1]],)`, `([[5, 8, 9], [6, 4, 3], [2, 1, 4]],)` ; attendus
`[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`, `[[-2, 4, -5], [1, -1, 1], [1, 2, 3]]`, `[[2, 1, 4], [6, 4, 3], [5, 8, 9]]` ; **sorte** commune des
attendus : « list ». Une assertion `assert f(x) == y` (ou `y == f(x)`, `f(x) is y`, `math.isclose(f(x), y)`) donne une entrée et son
attendu ; un appel écrit autrement (`assert set(f(x)) == …`) donne une entrée sans attendu. Sur MBPP test, 495 tâches sur 499 ont trois
attendus de même sorte (296 nombres ou booléens, 86 listes, 58 chaînes, 40 n-uplets, 10 dictionnaires) ; HumanEval : 68 sur 70.

La **sorte** d'une valeur est sa famille pour l'égalité de Python : « num » (booléen, entier, flottant : `1 == True`), « str », « list »,
« tuple », « set », « dict », « none », et « jamais » pour ce qui n'est jamais égal à une valeur écrite (itérateur, `map`, `range`,
générateur).

### 1.2 Exécuter le début du programme à chaque instruction complète

Un **début de programme** = les instructions déjà complètes du corps, quand aucun bloc n'est ouvert (le trou suivant est une instruction
au niveau du corps). Après le choix `v1 = sorted(M, key=sum)`, le début est
`def sort_matrix(M):` / `v1 = sorted(M, key=sum)`. Il est exécuté dans le bac (`Bac.appels` : processus fils sans réseau, borné à 0,2 s
par appel) sur les entrées visibles et sur 4 **entrées tirées** (le générateur du juge strict appliqué aux seules assertions visibles,
avec une autre graine ; on n'en lit que l'entrée, jamais une sortie). Le fils relève chaque variable : sa sorte, sa **proximité** à
l'attendu, une empreinte (hachage de sa valeur). Un lot de 32 débuts = une requête au bac.

La **proximité** d'une valeur v à l'attendu y (entre 0 et 1) : 1 si v == y ; 0 si les sortes diffèrent ; sinon 0,2 (même sorte) plus :
pour un nombre, 0,6 / (1 + |v − y| / (|y| + 1)) ; pour une séquence, 0,15 si même longueur, 0,5 si même contenu dans un autre ordre (sinon
0,35 × part des éléments communs). Exemples réels (MBPP 12, première entrée) : le paramètre `M` = `[[1, 2, 3], [2, 4, 5], [1, 1, 1]]`
a la proximité 0,85 (même sorte, même longueur, même contenu dans un autre ordre) ; `v1 = sorted(M, key=sum)` vaut l'attendu, 1,0.
MBPP 17 : `a` = 10 pour l'attendu 40 donne 0,2 + 0,6 / (1 + 30/41) = 0,55.

La **valeur de branche** V d'un début = la meilleure proximité moyenne (sur les entrées visibles qui ont un attendu) d'une de ses
variables.

### 1.3 Ce que la recherche fait des valeurs

1. **Ranger** : la priorité d'un programme partiel devient log-score des tuteurs + λ · V. Au trou « valeur rendue » d'un `return` du
   corps quand ce trou est un nom (`return ⟨nom⟩`), chaque nom est noté log-score + λ_o · proximité de sa valeur (déjà connue, sans
   exécution de plus). Exemple : après `v1 = sorted(M, key=sum)`, `return ⟨nom⟩` offre d'abord `v1` (proximité 1,0 ; `M` 0,85).
2. **Couper sur exception** : un début qui lève une exception, ou dépasse 0,2 s, sur une entrée visible est retiré de la recherche ; tout
   programme qui le prolonge exécute d'abord ces instructions et échoue au même endroit. De même un `return` déjà exécuté (dans un `if`
   fermé) qui rend une valeur différente de l'attendu.
3. **Couper par la sorte** : au `return` du corps, une forme qui rend une sorte incompatible avec l'attendu est retirée — une
   comparaison (booléen) quand l'attendu est une liste ; `len(…)`, `sum(…)` (nombre) quand c'est une chaîne ; `map(…)`, `range(…)`, un
   générateur (jamais égal à une valeur écrite) ; une méthode `.split` (liste) quand c'est un nombre ; un nom dont la valeur est d'une
   autre sorte.
4. **Dédoublonner par les valeurs** : deux débuts dont toutes les variables ont les mêmes empreintes, sur les entrées visibles et les
   4 tirées, font la même chose pour toute suite : seul le premier est gardé ; une instruction qui ne change aucune valeur est coupée.
   Les entrées tirées servent à ne pas confondre deux débuts égaux par hasard sur les trois entrées visibles : sur MBPP 12,
   `v1 = sorted(M, key=sum)` et `v1 = sorted(M, key=sorted)` rendent les trois mêmes listes sur les entrées visibles, mais sur l'entrée
   tirée `[[1, 2, 3], [2, 4, 5], [4, 5], [1, 1, 1]]` le premier rend `[[1, 1, 1], [1, 2, 3], [4, 5], [2, 4, 5]]` et le second
   `[[1, 1, 1], [1, 2, 3], [2, 4, 5], [4, 5]]`.
5. **Code mort** : après un `return`, `break` ou `continue`, seule la fin du bloc est offerte (le témoin proposait des instructions
   inaccessibles : des programmes distincts au texte, identiques à l'exécution, chacun compté dans le budget).

Le témoin est refait programme pour programme quand tout est éteint (vérifié par le test sur MBPP 17 : même vert, même rang).

### 1.4 Le branchement du calque des effets d'I1

I1 (`code_sachable/effets.py`, poussé à 15 h 40) range, pour des couples (entrées, sortie), les opérations de la bibliothèque qui
transforment les unes en l'autre (`Effets.operations_pour_couples`) : chaque proposition est un texte (`sorted(A, key=sum)`, A = première
entrée) exécuté par I1 sur les couples, rangé d'abord par l'exactitude sur tous les couples, puis par les propriétés contredites, la
simplicité et la fréquence. Branché dans la recherche (`--effets k --lam-e μ`, éteint par défaut) :
1. au départ de chaque tâche, les couples des assertions visibles sont donnés à I1 ; ses k premières propositions exactes sur tous les
   couples deviennent des programmes `return <proposition>` (entrées → paramètres, L0… → littéraux de la tâche, modules importés),
   essayés AVANT la recherche et comptés dans le budget ;
2. les noms d'opération de ses 20 premières propositions (`sorted` et `sum` pour `sorted(A, key=sum)`, `upper` pour `A.upper()`) reçoivent
   + μ au trou du nom appelé et de la méthode quand l'appel est la valeur rendue.

Cas réel, MBPP 12 : I1 range `sorted(A, key=sum)` premier sur les trois couples (puis `A.sort(key=sum)`, `heapq.nsmallest(L2, A,
key=sum)`) ; le premier programme essayé est `return sorted(M, key=sum)`, vert, juste au juge strict — là où la recherche seule (avec ou
sans les valeurs) rend `return sorted(M, key=sorted)` au 4ᵉ ou 5ᵉ programme, vert aux trois assertions et faux au juge strict
(115 différences sur 262 entrées). Pourquoi les valeurs seules ne pouvaient pas trancher : sur les trois entrées visibles, `key=sum` et
`key=sorted` rendent exactement les trois sorties attendues ; sur l'entrée tirée `[[1, 2, 3], [2, 4, 5], [4, 5], [1, 1, 1]]`, le
premier rend `[[1, 1, 1], [1, 2, 3], [4, 5], [2, 4, 5]]` et le second `[[1, 1, 1], [1, 2, 3], [2, 4, 5], [4, 5]]`, mais sans sortie
attendue pour cette entrée rien ne dit lequel est voulu. I1 met `key=sum` devant par son propre ordre (à exactitude égale : propriétés
contredites, simplicité, fréquence des opérations), pas par les valeurs.

### 1.5 La suite : les valeurs dans les blocs et les `return` incomplets (`recherche_blocs.py`, éteinte par défaut)

Deux exécutions de plus, dans un moteur à part (`recherche_blocs.solveur_blocs`, sous-classe du solveur par les valeurs ; le
comportement par défaut de `recherche_valeurs.py` ne change pas) :
1. **dans un bloc ouvert** : `v1 = []` / `for v2 in nums:` / `v1.append(v2 * v2)` / ⟨suite du corps⟩ est exécuté tel quel (la boucle
   tourne avec son corps partiel ; un bloc encore vide reçoit `pass`) ; les valeurs des variables APRÈS la boucle (`v1` = `[1, 4, 9]`
   pour `nums = [1, 2, 3]`) donnent V. Couper sur exception n'est fait que dans un `if` du corps (dans une boucle, une instruction
   écrite plus tard peut sortir avant le tour qui lève) ; pas de dédoublonnage dans un bloc ; pas d'exécution d'un `while` partiel ;
2. **un `return` du corps à qui ne manquent que des mots-clés** est exécuté sans eux : `return sorted(M, key=⟨?⟩)` → `sorted(M)` ; sa
   proximité à l'attendu devient V avant le choix de la clé (aucune coupe : un mot-clé change la valeur).

### 1.6 L'interface (pour l'assemblage)

- `recherche_valeurs.solveur_valeurs(T, budget, temps_max, **réglages)` → un solveur ; `.resoudre(tache, bac, tests_visibles)` → dict
  `{"id", "resolu", "essayes" (programmes complets essayés jusqu'au vert), "secondes", "pops", "fin" (vert | budget | temps | pops |
  file vide), "stats" (exécutions et coupes), "programme", "logp", "choix"}`. `T` = `enonce.tuteurs_enonce()`, `bac` = `bac.Bac(delai=0.5)`,
  `tache` = une tâche de `recherche._taches(jeu, côté, None)` (protocole A).
- Réglages (défauts) : `lam` 4 (poids de V), `lam_o` 4 (proximité d'un nom au `return ⟨nom⟩`), `coupe_exec`, `coupe_sorte`,
  `equivalence`, `code_mort` (True), `evaluer` (True ; False + les autres à 0 / False refait le solveur de l'énoncé), `entrees_sup` 4,
  `effets` 0 (k > 0 : les k premières propositions exactes d'I1 essayées d'abord), `lam_e` 0 (relève des noms d'I1), `effets_filtre`
  True (pas de littéral recopié des tests, rien sur sortie booléenne).
- `recherche_blocs.solveur_blocs(T, budget, temps_max, dans_blocs=True, sous_expr=True, **réglages)` : mêmes entrées et sorties,
  plus `stats["exécutions dans les blocs"]`, `stats["exécutions de retours incomplets"]`, `stats["coupés exception (blocs)"]`.
- Lancement parallèle et juges (ancien et strict) : `python -m code_sachable.recherche_valeurs lancer …` ou
  `python -m code_sachable.recherche_blocs lancer …` (mêmes options, sorties dans `poc/data/raisonnement/i2-recherche-valeurs/`).

## 2. Les chiffres

### 2.1 Le réglage (MBPP validation, 90 tâches, 1 000 programmes, juge strict)

Lecture de la ligne « coupes seules » : avec les coupes (exception, sorte, doublons par les valeurs, code mort) et sans rangement
(λ = λ_o = 0), 7 tâches ont un premier vert juste au juge strict parmi les 100 premiers programmes essayés, 7 parmi les 1 000 ; la
recherche prend 7,05 s par tâche en médiane.

| système | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 | justes ancien juge | secondes par tâche (médiane) |
|---|---|---|---|---|
| témoin (solveur de l'énoncé, refait ici) | 5 / 8 / 11 | 4 / 6 / 7 | 5 / 7 / 8 | 2,5 |
| coupes seules (λ = 0, λ_o = 0) | 5 / 9 / 12 | 4 / 7 / 7 | 5 / 8 / 8 | 7,1 |
| coupes + rangement (λ = 4, λ_o = 4) | 8 / 10 / 13 | 6 / 7 / 7 | 7 / 8 / 8 | 8,1 |
| + I1, 5 propositions essayées d'abord, μ = 2 | 18 / 18 / 18 | 6 / 6 / 6 | 7 / 7 / 7 | 6,7 |
| + I1 filtré (sans littéral des tests, sans sortie booléenne), μ = 2 | 10 / 13 / 15 | 6 / 7 / 7 | 7 / 8 / 8 | 8,5 |

Le branchement d'I1 sans filtre fait passer les verts à 10 programmes de 8 à 18, mais 12 des 16 verts venus d'I1 sont faux au juge
strict : sur trois sorties booléennes, `operator.eq(number, 153)` (MBPP 598), `operator.ne(n, 15)` (MBPP 541), `operator.lt(x, y)`
(MBPP 521) passent les trois assertions ; `math.isqrt(num)` (MBPP 518, « racine carrée ») aussi. Et le premier vert arrête la
recherche : un vert faux d'I1 prend la place du juste que la recherche aurait trouvé (justes à 1 000 : 7 → 6). D'où le filtre (réglé
ici, sur la validation) : pas de proposition qui recopie un littéral des tests, aucune proposition quand les sorties visibles sont
toutes booléennes (les noms d'I1 restent relevés).

Lecture :
1. À 1 000 programmes, rien ne change sur les justes (7 partout) : la validation n'a que 90 tâches et ses justes sont des corps d'une
   ou deux instructions que le témoin trouve déjà.
2. **Le rangement fait trouver les mêmes justes beaucoup plus tôt** : justes à 10 programmes 4 → 6. Deux cas réels :
   MBPP 551 (« extract a specified column from a given nested list », attendu `[1, 2, 1]` pour `extract_column([[1, 2, 3], [2, 4, 5],
   [1, 1, 1]], 0)`) : témoin 57ᵉ programme, coupes seules 62ᵉ, avec λ = 4 6ᵉ (`v2 = [v1[n] for v1 in list1]` vaut l'attendu sur les trois
   entrées, sa branche passe devant, et au `return ⟨nom⟩` `v2` est offert premier) ; MBPP 565 (« split a string into characters ») :
   125ᵉ → 83ᵉ → 7ᵉ.
3. **Les coupes retirent des programmes que le témoin essayait** : MBPP 514 (« sum of tuple elements », attendu 42) : le témoin essaie
   `return tuple(test_tup)`, `return test_tup[0]`, `return tuple(tuple)` (TypeError)… et trouve `return sum(test_tup)` au 8ᵉ ; avec les
   coupes, `tuple(…)` (sorte « tuple », l'attendu est un nombre) n'est plus offert au `return`, et `sum(test_tup)` est le 1ᵉʳ programme.
4. **Le coût** : 3 fois le temps du témoin par tâche à budget égal (2,5 → 8,1 s). Les exécutions elles-mêmes en prennent environ 15 à
   25 % (499 403 débuts exécutés sur les 90 tâches) ; le reste vient de ce que la recherche, débarrassée des variantes coupées, visite
   plus de formes différentes, dont les listes de tuteurs ne sont pas encore en mémoire (calcul du tuteur de l'énoncé : 3,4 s sur 5,3 s
   pour MBPP 513, profil).
5. Les coupes sur la validation à 1 000 programmes (somme des 90 tâches, λ = 4) : 295 472 débuts coupés sur exception, 2 707 sur un
   `return` déjà faux, 251 sur délai, 77 445 doublons par les valeurs, 47 444 options retirées par la sorte, 1 139 904 options d'après
   `return` / `break` / `continue` (code mort).
6. Grille réduite faute de temps : λ ∈ {0 ; 4} avec λ_o ∈ {0 ; 4} ; λ = 1 et λ = 16 lancés puis arrêtés pour libérer les deux processus
   à la mesure de test. **Retenu : λ = 4, λ_o = 4** (le seul réglage qui avance les justes à petit budget).

### 2.2 Premier chiffre partiel (MBPP test, les 101 premières tâches par identifiant, 16 h 15)

Même borne que le témoin : 10 000 programmes, 90 s, 600 000 sorties de file par tâche. Témoin = les résultats de C4c sur les mêmes
tâches (fichier `marcheur-code-c4c/solveur-enonce-mbpp-full-test-b10000.strict.jsonl`). Lecture de la colonne 1 000 : 11 tâches ont un
premier vert juste au juge strict parmi les 1 000 premiers programmes de la recherche par les valeurs, 9 pour le témoin.

| | 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| valeurs (λ = 4) : verts | 7 | 14 | 24 | 30 |
| valeurs : justes stricts (ancien juge) | 2 (6) | 6 (10) | 11 (18) | 12 (19) |
| témoin : verts | 6 | 10 | 19 | 26 |
| témoin : justes stricts (ancien juge) | 1 (5) | 3 (7) | 9 (15) | 10 (17) |

Gagnés : MBPP 106 et 112 ; perdu : aucun. Programmes avant le premier juste (tâches justes des deux côtés) : médiane 54 contre 206.
Temps par tâche : médiane 50,7 s contre 16,5 s. Fins : vert 30, borne de file 29, temps 23, budget 19 (la recherche par les valeurs
n'atteint pas 10 000 programmes sur 52 des 101 tâches).

### 2.3 MBPP test entier (499 tâches, protocole A, 10 000 programmes / 90 s / 600 000 sorties de file, comme le témoin)

Lecture de la colonne 1 000 : 46 tâches ont un premier vert juste au juge strict parmi les 1 000 premiers programmes essayés par la
recherche par les valeurs, 35 pour le témoin (le solveur de l'énoncé, juge strict de C4c).

| | 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| valeurs (λ = 4, λ_o = 4) : verts | 19 | 51 | 93 | 117 |
| valeurs : **justes stricts** | **14** | **27** | **46** | **52** |
| valeurs : justes, ancien juge | 18 | 32 | 54 | 61 |
| témoin : verts | 13 | 35 | 69 | 108 |
| témoin : **justes stricts** | 8 | 20 | 35 | 45 |
| témoin : justes, ancien juge | 12 | 25 | 42 | 54 |

- **Gagnés** (justes stricts pour les valeurs, pas pour le témoin) : MBPP 106 (`v1 = test_tup + tuple(test_list)`, 571ᵉ programme),
  112 (§3.1, 421ᵉ), 171 (`v1 = 4 * a + a`, 627ᵉ), 234 (`v1 = l - l + l ** 3`, 1 444ᵉ), 353 (`v2 = [v1.pop(n) for v1 in list1]` puis
  `return list1`, 3 843ᵉ), 368 (`v1 = N * (test_tup,)`, 2 466ᵉ), 412 (une boucle `for` qui retire les impairs, 4 499ᵉ), 484 (une
  compréhension filtrée, 2 042ᵉ) ; le témoin n'a aucun vert pour les huit (10 000 programmes, ou la borne de file pour MBPP 112). Tous
  ont au moins une instruction dont la valeur a été mesurée avant le `return`.
- **Perdu** : MBPP 341 (« convert the given set into ordered tuples ») — la recherche par les valeurs trouve d'abord `v1 = tuple(s)` /
  `return tuple(set(v1))` (134ᵉ, vert aux trois assertions, faux au juge strict : l'ordre d'un ensemble n'est pas trié), le témoin
  `return tuple(sorted(s))` au 9 145ᵉ.
- **Programmes avant le premier juste** (les 44 tâches justes des deux côtés) : médiane 53,5 contre 151.
- **Temps** : médiane 53,9 s par tâche contre 19,5 s (×2,8) ; 25 323 s de calcul en tout (3 h 37 au mur avec 2 ouvriers). La recherche
  par les valeurs s'arrête avant 10 000 programmes sur 265 tâches (142 sur la borne de file, 123 sur les 90 s) ; le témoin sur 101 (100
  sur la borne de file, 1 sur le temps). À 10 000, elle a donc essayé MOINS de programmes que le témoin sur plus de la moitié des
  tâches, et trouve quand même 7 justes stricts de plus.
- **Ce qui a été coupé** (somme sur les 499 tâches) : 12 270 463 débuts exécutés ; 7 600 232 coupés sur exception, 85 600 sur un
  `return` déjà faux, 4 764 sur délai, 1 866 114 doublons par les valeurs, 229 940 invalides (un `break` hors boucle) ; 923 103 options
  retirées par la sorte, 38 718 776 par le code mort.
- Les dégénérés (verts faux au juge strict) : 117 − 52 = 65 sur 117 (56 %), témoin 108 − 45 = 63 sur 108 (58 %) : la recherche par
  les valeurs trouve plus de verts, la part fausse ne bouge presque pas — l'écart au but se mesure sur les trois assertions visibles,
  il ne sait pas distinguer un programme juste d'un programme qui ne fait que les passer.

### 2.3 bis À temps égal (MBPP test, sans nouvelle mesure)

La recherche s'arrête au premier vert : le temps écrit pour une tâche résolue est le temps jusqu'à ce vert. Une tâche compte « juste en
t secondes » quand son premier vert est juste au juge strict et trouvé en t secondes au plus. Lecture de la ligne 20 s : 48 tâches
justes en 20 s au plus pour la recherche par les valeurs, 44 pour le témoin.

| temps par tâche | 1 s | 5 s | 10 s | 20 s | 45 s | 90 s |
|---|---|---|---|---|---|---|
| valeurs (λ = 4) | 25 | 42 | 43 | **48** | 51 | 52 |
| témoin | 27 | 40 | 44 | **44** | 45 | 45 |
| HumanEval : valeurs / témoin | 6 / 5 | 6 / 6 | 7 / 6 | 7 / 7 | 7 / 7 | 8 / 7 |

Réserve : les temps du témoin viennent de la mesure de C4 suite (même machine, plus tôt le 3 novembre, autre charge). **À temps égal le
gain est petit et n'apparaît qu'au-delà de 10 s** (−2 à 1 s, −1 à 10 s, +4 à 20 s, +7 à 90 s) : sur les tâches faciles, le témoin, qui
n'exécute rien en plus, arrive plus vite au même vert ; les gagnées (§2.3) demandent 10 à 60 s.

### 2.4 HumanEval en contrôle (70 tâches à exemples, mêmes bornes)

| | 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| valeurs : verts / justes stricts / ancien juge | 4 / 4 / 4 | 8 / 6 / 6 | 14 / 6 / 6 | 19 / **8** / 10 |
| témoin (C4c) : verts / justes stricts / ancien juge | 3 / 3 / 3 | 7 / 5 / 5 | 9 / 5 / 5 | 18 / **7** / 8 |

Gagné : HumanEval 7 (`filter_by_substring`, `v2 = [v1 for v1 in strings if substring in v1]` puis `return v2`, 4 886ᵉ programme ; le
témoin n'a pas de vert) ; perdu : aucun. Médiane des programmes avant le juste (tâches communes) 7 contre 18 ; temps 47,6 s contre
17,8 s par tâche. Même sens que MBPP, sur un jeu que ni le tuteur ni λ n'ont vu.

## 3. Les cas lus

### 3.1 Un succès : MBPP 112, un corps de trois instructions trouvé par les valeurs

« Write a python function to find the perimeter of a cylinder. », `def perimeter(diameter, height):`, assertions `perimeter(2, 4) ==
12`, `perimeter(1, 2) == 6`, `perimeter(3, 1) == 8` ; référence `return 2*(diameter+height)`. **Le témoin** essaie `return
perimeter(height)` (TypeError), `return int(height)`, `return range(height)`, `return perimeter(perimeter)`… et s'arrête sans vert à
3 745 programmes (borne de 600 000 sorties de file). **La recherche par les valeurs** :
- `return range(height)` n'est pas essayé (sorte « jamais », l'attendu est un nombre) ;
- le début `v1 = diameter + height` est exécuté : `v1` vaut 6, 3, 4 pour les attendus 12, 6, 8 ; proximités 0,2 + 0,6 / (1 + 6/13) =
  0,61, puis 0,2 + 0,6 / (1 + 3/7) = 0,62, puis 0,2 + 0,6 / (1 + 4/9) = 0,62 ; V = 0,62 (ce n'est pas le meilleur début : `v1 =
  height + 4` vaut 8, 6, 5, égal sur la deuxième entrée, V = 0,77 — il est essayé, `return v1` est rouge, et ses suites ne
  rejoignent pas l'attendu) ;
- dans la branche `v1 = diameter + height`, `v2 = v1 + v1` vaut 12, 6, 8 : égal aux trois attendus, V = 1 ; sa priorité gagne
  4 × (1 − 0,62) = 1,5 sur sa mère et passe devant toutes les branches dont V reste sous 1 ;
- au trou `return ⟨nom⟩`, `v2` (proximité 1) est offert premier : `v1 = diameter + height` / `v2 = v1 + v1` / `return v2`, vert au
  421ᵉ programme (11,6 s), juste au juge strict (et à l'ancien).

### 3.2 Un cas où l'exécution coupe une branche fausse tôt : MBPP 17 et MBPP 514

MBPP 17 (« perimeter of a square », `def square_perimeter(a):`, attendus 40, 20, 16) : le témoin essaie 44 programmes faux avant `v1 = 4
* a` / `return v1` (45ᵉ), dont `return range(a)`, `return a * square_perimeter` (TypeError), `return square_perimeter(a)` (récursion
sans fin). Avec les valeurs, 191 débuts de programme qui lèvent une exception sur une entrée visible (par exemple `v1 =
square_perimeter(a)`, RecursionError, ou `v1 = a * square_perimeter`, TypeError) sont coupés avec toutes leurs suites, sans qu'aucune
ne soit essayée ; `range(a)` est retiré par la sorte ; le début `v1 = 4 * a` vaut 40, 20, 16 (V = 1) et passe devant : les programmes
essayés sont `return a * a`, `return square_perimeter(a)`, `v1 = a * a` / `return v1`, puis `v1 = 4 * a` / `return v1`, vert et juste
au 4ᵉ. Sur toute la validation à 1 000 programmes, 295 472 débuts
coupés sur exception.

MBPP 514 (validation, « sum of tuple elements ») : 8ᵉ programme pour le témoin, 1ᵉʳ avec les coupes (voir §2.1, point 3).

### 3.3 Un échec : MBPP 12, que les valeurs ne peuvent pas trancher

Avec ou sans les valeurs, la recherche rend `return sorted(M, key=sorted)` (5ᵉ programme ; témoin 4ᵉ), vert aux trois assertions et faux
au juge strict. Les valeurs ont bien été vues : `v1 = sorted(M)` (proximité 0,85 en moyenne, mauvais ordre sur la troisième entrée)
puis la forme `sorted(M, key=⟨nom⟩)` ; mais `key=sorted` et `key=sum` rendent les MÊMES trois sorties attendues ; seule une entrée sans
sortie connue les sépare (§1.4). L'écart au but ne peut pas départager deux programmes qui l'atteignent tous deux. Ce qui le tranche :
le calque des effets d'I1, qui met `sorted(A, key=sum)` premier par son propre ordre (§1.4) — avec I1 branché, MBPP 12 est juste au
premier programme.

## 4. La lecture

1. **Voir les valeurs fait trouver plus de justes, à tous les budgets** : sur MBPP test, au juge strict, 8 → 14 (10 programmes),
   20 → 27 (100), 35 → 46 (1 000), 45 → 52 (10 000) ; à l'ancien juge 54 → 61 à 10 000. Le gain à 1 000 programmes (+11) dépasse le gain
   à 10 000 (+7) : les valeurs servent surtout à trouver PLUS TÔT (médiane 151 → 53,5 programmes sur les tâches communes).
2. **Ce que les valeurs apportent et que le témoin n'avait pas : les corps de deux ou trois instructions.** Les huit tâches gagnées ont
   une instruction intermédiaire (`v1 = diameter + height`, `v1 = 4 * a + a`, une boucle `for`, une compréhension filtrée) dont la
   valeur, mesurée avant le `return`, a fait passer la branche devant. Le témoin ne les atteignait pas : leurs instructions ne sont pas
   les plus fréquentes, et sans valeur rien ne les distinguait de milliers d'autres débuts.
3. **Le prix est le temps** : ×2,8 par tâche. Les exécutions en sont une part (12,3 M de débuts exécutés) ; le reste vient de ce que la
   recherche visite plus de formes différentes. À temps égal le gain serait plus petit ; il n'est pas mesuré ici (même budget en
   programmes, même borne de 90 s, que le témoin atteint rarement et la recherche par les valeurs souvent).
4. **Ce que les valeurs ne savent pas faire** : départager deux programmes qui atteignent tous deux la sortie attendue (MBPP 12,
   `key=sum` contre `key=sorted` ; MBPP 341, `tuple(set(s))` contre `tuple(sorted(s))`). La part des verts dégénérés reste à 56 %.
   Pour ces cas il faut une autre source : l'ordre du calque des effets (I1) pour MBPP 12, l'accord entre candidats sur des entrées
   tirées, ou le critique de C4c en filtre.

## 5. Non fait

- Grille de λ : seuls λ ∈ {0 ; 4} essayés sur la validation (λ = 1 et 16 arrêtés pour libérer les processus) ; λ_o pas séparé de λ.
- Mesure à temps égal par une nouvelle exécution bornée à 20 s (le §2.3 bis la tire des temps déjà écrits).
- Les débuts de programme ne sont exécutés qu'au niveau du corps (aucun bloc ouvert) : rien n'est mesuré à l'intérieur d'une boucle
  avant qu'elle soit fermée ; les sous-expressions d'un `return` ne sont pas évaluées (`sorted(M, key=⟨?⟩)` n'est jugé qu'une fois
  complet, c'est-à-dire testé).
- Ablation par mécanisme sur MBPP test (sur la validation seulement : coupes seules contre coupes + rangement).
- L'estimation de valeur apprise (probabilité qu'un programme partiel finisse juste, plan §1.2 point 4) : V est ici une formule, pas un
  réseau ; C6 peut l'entraîner sur les issues de cette recherche (les `.jsonl` gardent les compteurs de coupes par tâche, pas les
  états).

## 6. À takalaya

- Les valeurs mesurées d'un début de programme sont des faits (variable, entrée, empreinte, proximité) qui gagneraient à vivre dans la
  version de la tâche (calque de travail) : deux débuts de même empreinte deviendraient un seul nœud, et le rembobinage d'une branche
  coupée serait un abandon de version plutôt qu'une sortie de file.
- Une lecture « sorte rendue » par opération (`len` → nombre, `.split` → liste) existe en table dans ce module
  (`CLASSE_DES_FONCTIONS`, `CLASSE_DES_METHODES`) ; elle est déjà dans le calque des effets d'I1 (`rend_type`) et devrait y être lue.

## 7. Après le changement de méthode (20 h 45 : une seule passe de tests)

Mesures arrêtées par pid, ce qui était écrit gardé :
- **I2 + I1 filtré sur MBPP test, budget 1 000** : arrêtée à 104 tâches sur 499 (moins de 80 %), résultats fusionnés dans
  `valeurs-mbpp-full-test-b1000-lam4-lamo4-effets5-lame2-filtre.jsonl`. Sur ces 104 tâches, justes stricts à 10 / 100 / 1 000
  programmes : **avec I1 7 / 10 / 14, I2 seul 2 / 7 / 12, témoin 1 / 3 / 10** ; gagnés par I1 : MBPP 12 (`return sorted(M, key=sum)`,
  1ᵉʳ programme) et MBPP 88 ; perdu : aucun. Chiffre partiel, sur un sous-ensemble (les 104 premières tâches dans l'ordre des ouvriers).
- **Moteur des blocs sur MBPP validation** : arrêté à 43 tâches sur 90 ; sert de fumée (pas de nouvelle exécution). Sur ces 43 tâches,
  verts à 10 / 100 / 1 000 : blocs 4 / 4 / 5, valeurs 4 / 4 / 5, témoin 3 / 4 / 4 ; justes stricts 3 / 3 / 3 pour blocs et valeurs,
  2 / 3 / 3 pour le témoin ; mêmes verts, aux mêmes rangs, pour blocs et valeurs (MBPP 514, 515, 516, 517, 551). Le moteur fonctionne :
  120 588 débuts exécutés dans des blocs, 1 774 `return` incomplets exécutés, 11 469 débuts coupés dans un `if` ; temps médian 8,7 s
  contre 6,0 s. Sur ces 43 tâches il n'apporte rien de mesurable ; son effet est à lire dans la passe unique.
- Supprimé de `poc/data/raisonnement/i2-recherche-valeurs/` à 19 h 58 : les fichiers `.part*` d'une mesure I2 + I1 sans filtre arrêtée
  au début (sortie de cette même mesure, remplacée par la version filtrée) — signalé parce que la consigne demandait de ne rien
  supprimer dans `poc/data/`.
- Non lancés (consigne) : ablation par mécanisme sur MBPP test, mesure à 20 s, HumanEval avec I1, MBPP test entier avec I1 ou avec les
  blocs.

PRÊT POUR LA PASSE : `--effets 5 --lam-e 2` (I1 branché, filtré par défaut) et `--lam 4 --lam-o 4` (défauts), `poc/code_sachable/recherche_valeurs.py`
PRÊT POUR LA PASSE : moteur des blocs (`dans_blocs`, `sous_expr`, actifs dans ce moteur ; `python -m code_sachable.recherche_blocs lancer`, ou `solveur_blocs(...)`), `poc/code_sachable/recherche_blocs.py`
