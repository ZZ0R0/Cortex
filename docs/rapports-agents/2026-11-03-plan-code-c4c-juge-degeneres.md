# C4c de PLAN-CODE-CONTRAINTES : un juge strict, un critique contre les verts dégénérés, le gabarit (3 novembre 2026)

Agent : C4c (Opus). Code neuf : `poc/code_sachable/juge_strict.py` (le juge par propriétés, pas 1), `poc/code_sachable/critique.py` (le
critique, pas 2), `poc/code_sachable/gabarit_diagnostic.py` (pas 3) ; retouche : `solveur.py` (mode « tous les verts », `verts_max`).
Tests : `poc/tests/test_marcheur_code_c4c.py`. Données : `poc/data/connaissance/c4c/` ; mesures `poc/data/mesures/marcheur-code-c4c/`.
Rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`, `poc/tuteurs/__init__.py`, `counter.py`, `CLAUDE.md` n'a été modifié.

État : fait.

## 0. De quoi il s'agit

**La tâche** (C2 à C4 suite) : écrire le corps d'une fonction de MBPP dont on donne l'énoncé, la signature et trois assertions
(protocole A). Un programme est **vert** quand il passe les trois assertions visibles. Jusqu'ici il était **juste** quand il passait
aussi les assertions « challenge » de MBPP (s'il y en a) et le **juge par différence** (`juge.py`) : la référence et le programme sont
comparés sur une trentaine d'entrées **voisines** de celles des tests (un entier k → k − 1, k + 1, 2k, 0, k + 7 ; une liste retournée,
tronquée, doublée). Un vert qui n'est pas juste est **dégénéré**.

**Le défaut** : ce juge laisse passer des programmes faux. Quatre ont été relevés à la main en C4 et C4 suite :
- MBPP 12 (« trier une matrice selon la somme de ses lignes ») : `return sorted(M, key=sorted)` ;
- MBPP 45 (« le PGCD des éléments d'une liste ») : `v1 = min(l)` / `return v1` (les trois tests ont un PGCD égal au minimum) ;
- MBPP 95 (« la longueur de la plus courte sous-liste ») : `return len(min(lst))` (la plus petite dans l'ordre des listes n'est pas la
  plus courte) ;
- MBPP 252 (« convertir un complexe en coordonnées polaires ») : `return (numbers, numbers * numbers.imag)` (juste pour un entier positif).

## 1. Pas 1 — le juge strict (juge par propriétés)

### 1.1 Ce qu'il fait

Le juge strict (`juge_strict.py`) compare toujours le programme à la référence, mais sur des entrées **nouvelles**, tirées en nombre.

1. **Le schéma de chaque argument** est lu dans les appels de la fonction écrits dans les tests (visibles et « challenge ») : sa sorte
   (entier, flottant, chaîne, liste, n-uplet, ensemble, dictionnaire, ou une union quand les tests mêlent les sortes), l'étendue des
   valeurs, les longueurs, l'alphabet des chaînes, et pour une liste si elle est toujours triée, sans doublon, ou rectangulaire (une
   matrice). MBPP 12 : un argument, liste de 3 listes de 3 entiers (de −5 à 9), rectangulaire. Deux **relations** entre arguments sont
   gardées quand tous les appels des tests les vérifient : un entier égal à la longueur d'une liste (`max_chain_length(arr, n)`, n =
   len(arr)), un entier compris entre 0 et cette longueur (un indice) ; et deux séquences de même longueur.
2. **Les entrées** : 250 appels tirés par tâche avec une graine fixée par la tâche (le tirage est le même d'une exécution à l'autre),
   une moitié **proche** (le domaine des tests : mêmes signes, longueurs et valeurs du même ordre, même genre de caractères, listes
   triées si celles des tests le sont), une moitié **large** (négatifs, zéro, entiers jusqu'à 10⁷, listes vides ou longues, chaînes avec
   espaces, chiffres, majuscules, ponctuation) ; dans chaque moitié, un appel sur deux mute une valeur des tests (élément remplacé,
   ajouté, retiré, liste mélangée, chaîne aux mots permutés), l'autre est tiré du schéma. S'y ajoutent les appels des tests eux-mêmes
   et les entrées voisines du juge par différence : tout ce que l'ancien juge rejette, le strict le rejette aussi. Un argument qui
   n'est pas un littéral (`Pair(5, 24)`, MBPP 601) reste écrit comme dans un test. Exemples tirés pour MBPP 12 :
   `sort_matrix([[10, 6], [5, 8, 11], [-20, -14, -12, 6]])` (proche), `sort_matrix([[-10, -2]])` (proche).
3. **La table de l'oracle** : la référence est exécutée deux fois dans le bac (la seconde dans l'ordre inverse) ; une entrée est
   gardée quand la référence y rend deux fois la même valeur littérale. Une entrée où la référence lève une exception ou dépasse
   0,5 s est **hors du domaine** et retirée (MBPP 601 : un `n` tiré au hasard qui dépasse la longueur de la liste fait lever la
   référence). Une valeur qui diffère entre les deux exécutions rend la référence **non déterministe** : la tâche est **écartée**.
   Une valeur `Counter`, `defaultdict` ou `OrderedDict` est ramenée à un `dict` (MBPP 40, 88, 653, 902 rendent un `Counter` que
   leurs tests comparent à un dictionnaire).
4. **Le verdict** : le programme est exécuté sur les entrées gardées (1 s par appel) ; il est **juste** quand il passe les assertions
   « challenge » (s'il y en a) et rend une valeur égale à celle de la référence sur **toutes** les entrées. L'égalité est celle de
   Python (`==`, comme les assertions de MBPP : `1 == True`, `2 == 2.0`, `{1, 2} == {2, 1}`), avec une tolérance relative de 10⁻⁶ sur
   les flottants et les complexes, récursivement dans les listes, n-uplets et dictionnaires. Une exception ou un délai du programme là où
   la référence rend une valeur est une différence.

### 1.2 La vérification : les quatre cas lus, les 972 références

**Les quatre faux lus sont rejetés** (test `test_marcheur_code_c4c_juge_strict_rejette_les_quatre_faux_et_accepte_les_references`).
Pour chacun, le nombre d'entrées gardées, le nombre où le programme diffère de la référence (dont dans le domaine proche), et une entrée
où il diffère :

| tâche | programme | entrées gardées | différences (proches) | une entrée : référence → programme |
|---|---|---|---|---|
| MBPP 12 | `sorted(M, key=sorted)` | 262 | 115 (53) | `[[6, 17, -5], [14, -17, 20, -8, -14], [-12]]` (sommes 18, −5, −12) : `[[-12], [14, …], [6, 17, -5]]` → `[[14, …], [-12], [6, 17, -5]]` |
| MBPP 45 | `min(l)` | 255 | 165 (76) | `get_gcd([0, 9, 11, 12, 17])` : 1 → 0 |
| MBPP 95 | `len(min(lst))` | 261 | 83 (54) | `Find_Min_Length([[0, 3, 5], [1, 5]])` : 2 → 3 |
| MBPP 252 | `(numbers, numbers * numbers.imag)` | 261 | 129 (1) | `convert(-1)` : `(1.0, 3.14159…)` → `(-1, 0)` |

Trois autres programmes douteux relevés en C4 suite sont aussi rejetés : MBPP 20 `x // 383` (227 différences sur 278 :
`is_woodall(32212254719)` attend True, le programme rend 84105103), MBPP 79 `len(s) % 2` (4 différences, toutes sur des chaînes à espace :
la référence ne regarde que le premier mot).

**Les 972 références de MBPP (toutes les parts) se jugent justes elles-mêmes** (troisième exécution, contre la table des deux
premières) ; **aucune n'est non déterministe** (0 écartée). Entrées gardées par tâche : médiane 262 ; 137 tâches en ont moins de 200
(la référence lève une exception ou dépasse le délai sur les autres : MBPP 653, 114 entrées hors domaine sur 262, un `defaultdict` sur des
paires de longueur ≠ 2), 13 moins de 50, aucune moins de 3. Total : 2 925 appels des tests, 15 167 voisins, 98 675 proches, 121 227
larges. Construction : 16 min à 3 ouvriers (`oracle-mbpp-full.jsonl`, 972 lignes). HumanEval (164) : 162 justes, 2 indécidables
(HumanEval 38 et 50 : `decode_cyclic` et `decode_shift`, dont `check` appelle l'encodeur, pas la fonction jugée ; aucune entrée).

Premier essai, corrigé avant la mesure : la seconde exécution comptait un délai comme une différence (MBPP 655, 320, 955 « non
déterministes » parce qu'un appel à 3 millions d'itérations tombait d'un côté ou de l'autre de la borne de 0,5 s) ; un délai à l'une
des deux exécutions met maintenant l'entrée hors du domaine. Et MBPP 40, 88, 653, 902 n'avaient aucune entrée comparable (la référence
rend un `Counter`, qui n'est pas un littéral) : d'où la normalisation en `dict`.

### 1.3 Ce que le juge strict rejette, lu programme par programme

Sur tous les fichiers rejugés, 26 programmes verts distincts (sur 15 tâches) sont justes pour l'ancien juge et faux pour le strict ;
3 sont l'inverse (MBPP 88 `Counter(list1)` : l'ancien juge ne pouvait pas comparer un `Counter` ; MBPP 263 `d1.update(d2)` /
`return d1` et MBPP 341 `tuple(sorted(s))`, que l'ancien rejetait sur une entrée voisine et que le strict accepte). Les 26 lus un à un :

- **Faux, à raison (13 programmes, 9 tâches)** : MBPP 12, 45, 95 (quatre programmes), 252 (les cas lus) ; MBPP 23 `sum(max(list1))`
  (« la somme maximale d'une sous-liste » : la sous-liste la plus grande dans l'ordre des listes) ; MBPP 221 `first_even` (rend le
  dernier élément quand aucun n'est pair, la référence rend −1) ; MBPP 272 `[v1[2] for …]` (« l'élément arrière » de chaque n-uplet :
  le 3ᵉ au lieu du dernier) ; MBPP 284 `element in list` (« tous les éléments égaux à l'élément ») ; MBPP 357
  `max(v2 for v1, v2 in …)` (le maximum des seconds membres seulement).
- **Justes, la référence est fausse hors des tests (5 programmes, 2 tâches)** : MBPP 54 « counting sort » et MBPP 71 « comb sort » —
  `sorted(nums)` est rejeté parce que la référence trie mal : `comb_sort([41, 32, 15, 19, 22, 113, 177, 45, 57, 5])` rend
  `[5, 15, 19, 22, 41, 32, …]` ; `counting_sort([8, 4, 14, 3, 2, -2])` rend `[2, 3, 4, 8, 13, 14]`.
- **Justes sur le domaine voulu, la référence fait autre chose ailleurs (8 programmes, 5 tâches)** : HumanEval 60 `n * (n + 1) // 2`
  (la référence `sum(range(n + 1))` rend 0 pour n < 0) ; MBPP 79 `len(s) % 2` (chaînes à espace) ; MBPP 118 `string.split()` contre
  `split(' ')` de la référence (espaces doublés) ; MBPP 104 `sorted(v1)` contre un tri sur la première lettre seulement ; MBPP 357
  `max(max(v1) for v1 in …)` (lève une exception sur un n-uplet vide).

Le juge strict a donc deux défauts connus : il prend la référence pour vraie partout (2 références de MBPP trient mal), et il juge des
entrées hors du domaine que l'énoncé vise. Restreint aux entrées proches (le domaine des tests), il ne change presque rien (colonne
« proches » ci-dessous : +1 sur quatre systèmes) — ces défauts ne viennent pas des entrées larges. D'où quatre colonnes : l'ancien juge, le
juge strict, le juge strict sur les entrées proches seulement, et le juge strict **corrigé par la lecture** (les 13 programmes justes ci-dessus remis justes ; c'est le chiffre honnête).

### 1.4 Les chiffres principaux, rejugés (MBPP test, 499 tâches, protocole A)

Lecture de la ligne « solveur de C3, tuteur de l'énoncé » : à 10 000 programmes, 54 tâches ont un premier vert juste pour l'ancien
juge, 45 pour le juge strict, 49 après lecture des rejets.

| système | budget | juge ancien | juge strict | strict, entrées proches | strict corrigé par la lecture |
|---|---|---|---|---|---|
| solveur de C3 (tuteur de C2) | 10 / 100 / 1 000 / 10 000 programmes | 10 / 16 / 27 / 38 | 8 / 13 / 22 / **32** | 8 / 13 / 22 / 32 | 10 / 16 / 26 / **36** |
| solveur de C3, tuteur de l'énoncé | 10 / 100 / 1 000 / 10 000 | 12 / 25 / 42 / 54 | 8 / 20 / 35 / **45** | 8 / 20 / 36 / 46 | 11 / 23 / 39 / **49** |
| recherche, tuteur de C2, λ = 0 | 10 / 100 / 1 000 | 10 / 16 / 27 | 8 / 13 / 22 | 8 / 13 / 22 | 10 / 16 / 26 |
| recherche, tuteur de C2 + réseau de C4, λ = 1 | 10 / 100 / 1 000 | 9 / 17 / 28 | 7 / 12 / 20 | 7 / 12 / 21 | 9 / 16 / 25 |
| recherche, tuteur de l'énoncé, λ = 0 | 10 / 100 / 1 000 | 13 / 25 / 41 | 9 / 20 / 34 | 9 / 20 / 35 | 12 / 23 / 38 |
| recherche, tuteur de l'énoncé + réseau, λ = 1 | 10 / 100 / 1 000 | 12 / 26 / 45 | 9 / 22 / **35** | 9 / 22 / 36 | 12 / 26 / **40** |
| marcheur C4 (tuteur de C2), faisceau | B = 8 / 32 / 128 | 10 / 11 / 15 | 7 / 8 / 11 | 7 / 8 / 11 | 10 / 11 / 14 |
| tuteur de C2 seul, faisceau | B = 8 / 32 | 9 / 11 | 7 / 9 | 7 / 9 | 9 / 11 |
| marcheur C4 suite (énoncé, trait restreint), dédoublonnage texte | B = 8 / 32 | 9 / 17 | 6 / **14** | 6 / 14 | 9 / **17** |
| — dédoublonnage texte + trous | B = 8 / 32 | 6 / 14 | 4 / 11 | 4 / 11 | 6 / 14 |
| tuteur de l'énoncé seul, faisceau (texte / texte + trous) | B = 32 | 8 / 10 | 6 / 7 | 6 / 7 | 8 / 10 |
| témoin texte 3,5 M | B = 1 / 8 / 32 | 0 / 0 / 1 | 0 / 0 / **1** | 0 / 0 / 1 | 0 / 0 / 1 |

HumanEval (70 tâches à exemples), solveur de C3 à 10 / 100 / 1 000 / 10 000 programmes : tuteur de C2 2 / 3 / 4 / 5 aux trois juges ;
tuteur de l'énoncé 3 / 5 / 5 / 8 (ancien), 3 / 5 / 5 / 7 (strict ; HumanEval 60 rejeté), 8 après lecture.

Lecture :
1. **Le juge strict retire 15 à 25 % des « justes »** : 38 → 32 pour C3, 54 → 45 pour le solveur de l'énoncé, 45 → 35 pour la recherche
   avec le réseau. Après lecture des rejets, le vrai recul est de 5 à 11 % (38 → 36, 54 → 49, 45 → 40).
2. **Les écarts entre systèmes tiennent** : le tuteur de l'énoncé reste le levier (32 → 45 au juge strict, 36 → 49 après lecture, à
   10 000 programmes) ; le réseau dans la recherche n'ajoute plus rien au juge strict (λ = 0 : 34, λ = 1 : 35 à 1 000 programmes ;
   après lecture 38 et 40) ; le marcheur en faisceau reste au-dessus du tuteur seul (14 contre 6 au juge strict, texte, B = 32) ; le
   témoin texte reste à 1.
3. **Ce que l'ancien juge laissait passer est surtout ce que le réseau ajoute** : sur les listes de C2, la recherche avec le réseau
   (λ = 1) perd 8 de ses 28 justes au juge strict, sans réseau (λ = 0) 5 de 27 ; le réseau gagnait +1, il perd −2.

## 2. Pas 2 — rejeter les dégénérés : le critique

### 2.1 Le principe

Le solveur s'arrête au premier vert. Un **critique** laisse la recherche continuer jusqu'au budget, garde tous les verts (au plus 40),
puis choisit parmi eux celui qu'il juge le plus probablement juste. « À budget égal » : le critique ne voit que les verts trouvés parmi
les b premiers programmes essayés, comme le premier vert ; il exécute en plus chaque vert sur les entrées tirées (sans la référence).

Ce que le critique lit d'un vert (`critique.py`), **sans jamais exécuter la référence** — il ne voit que ce que voit le solveur :
l'énoncé, la signature, les tests visibles :
- **le comportement** sur les entrées tirées des tests (le même tirage que le juge strict, mais toutes les entrées, pas seulement celles
  où la référence rend une valeur) : part des entrées où le programme lève une exception (en tout, et dans le domaine proche) ; part des
  valeurs rendues de la même sorte que les valeurs attendues des tests visibles (MBPP 20 : les tests attendent des booléens, `x // 383`
  rend 0, 1, 2… sur les entrées tirées) ; part de valeurs distinctes ; programme constant ;
- **l'accord avec les autres verts de la tâche** : part moyenne des entrées où deux verts rendent la même valeur, et taille de sa classe
  de comportement (les verts qui rendent partout la même chose ; l'idée du regroupement d'AlphaCode : plusieurs programmes différents
  qui calculent la même fonction ont plus de chances d'être la bonne) ;
- **le texte** : nombre de nœuds, d'instructions, part des paramètres lus, littéraux **magiques** (un nombre ou une chaîne pris dans les
  tests visibles et absent de l'énoncé : 383 dans `x // 383`) ;
- **la recherche** : log-score du programme, rang d'arrivée parmi les verts, nombre de programmes essayés avant lui.

Le modèle est une régression logistique (16 traits centrés-réduits, pénalité L2 réglée sur MBPP validation) entraînée sur les verts de
MBPP train étiquetés par le juge strict (1 = juste) ; chaque tâche pèse autant, quel que soit son nombre de verts.

**Les verts de MBPP train** : le solveur de C3 avec le tuteur de l'énoncé, budget 1 000, mode « tous les verts » (`solveur.py`,
`verts_max = 40`), les comptes du domaine (les solutions de MBPP train) refaits **sans la tâche** à chaque tâche, l'énoncé de la tâche
retiré des comptes du tuteur de l'énoncé : 46 tâches sur 372 ont au moins un vert, 340 verts en tout (10 min à 3 ouvriers). Exemples :
MBPP 605 (« check if the given integer is a prime number ») : 13 verts, le premier `return num & 1` ; MBPP 899 : 26 verts, le premier
`return True`.

### 2.2 Ce que donnent les verts : le plafond du choix

Avant le critique, une mesure qui le borne. Sur MBPP test, budget 1 000, le solveur de l'énoncé trouve un vert pour 69 tâches (347 verts
en tout) ; le premier vert est juste au juge strict pour 35 d'entre elles. **Le plafond** — au moins un vert juste parmi ceux trouvés
dans le budget — est de **37** : 32 tâches n'ont que des verts dégénérés. Un tri parmi les verts ne peut donc gagner que 2 tâches à
1 000 programmes. Seules 4 tâches de test mêlent verts justes et dégénérés (MBPP 12, 118, 152, 404), et 6 tâches d'entraînement sur 57
(MBPP train et validation, 425 verts, dont 214 justes).

Les deux tâches de test où un vert juste vient après un dégénéré :
- **MBPP 12** : 1er vert (4ᵉ programme) `return sorted(M, key=sorted)`, faux ; 2ᵉ (6ᵉ programme) `return sorted(M, key=sum)`, juste. Le
  regroupement par comportement se trompe : la classe de `key=sorted` a 5 verts (`v1 = sorted(M, key=sorted)`, `M = sorted(M,
  key=sorted)`…), celle de `key=sum` 4.
- **MBPP 404** (« le minimum de deux nombres ») : les premiers verts sont `return a + 0`, `return a // 1`, `v1 = b - b` / `return a`
  (les trois tests ont a < b), puis `return min(a, b)` au 324ᵉ programme ; sur 24 verts, la classe « rendre a » en a 14,
  celle de `min` 10.

### 2.3 Le résultat (MBPP test, protocole A, juge strict)

Lecture de la ligne « 1 000 » : 69 tâches ont un vert dans les 1 000 premiers programmes ; le premier vert est juste pour 35 ; le vert
choisi par le critique pour 35 ; le vert de la plus grande classe de comportement pour 35 ; 37 ont au moins un vert juste.

| budget | tâches avec un vert | premier vert juste (sans tri) | vert du critique juste | plus grande classe (sans apprentissage) | plafond |
|---|---|---|---|---|---|
| 10 | 13 | 8 | 9 | 8 | 9 |
| 100 | 35 | 20 | 21 | 20 | 21 |
| 1 000 | 69 | 35 | 35 | 35 | 37 |
| 10 000 | 108 | 45 | 45 | 45 | 49 |

**À budget égal, le critique ne gagne rien de mesurable** (+1 à 10 et à 100 programmes, 0 à 1 000 et à 10 000) : il n'y a presque rien à gagner
(plafond 37 contre 35) et presque rien pour apprendre (6 tâches d'entraînement mêlées). La validation croisée sur l'entraînement donne
34 justes pour toutes les pénalités, autant que le premier vert. Aucun trait retiré seul ne fait perdre le critique (ablation à 1 000 programmes) ; un seul le fait gagner : sans le trait « classe », il atteint le plafond (37). Ce constat est fait sur le test et n'est pas retenu comme résultat (choisir un trait sur le test, c'est régler sur le test) ; il dit que le regroupement par comportement, appris sur 6 tâches mêlées, pousse vers la mauvaise classe (MBPP 12, 404 ci-dessus).

La colonne 10 000 vient d'une seconde collecte (les 108 tâches où le solveur de l'énoncé a un vert à 10 000 programmes, budget 10 000, 50 min à 3 ouvriers) ; ses lignes 10 à 1 000 sont identiques à la première (la recherche est déterministe), et son « premier vert juste » à 10 000 (45) est celui du rejugement du §1.4.

**Le critique sert à autre chose : refuser.** Le vert choisi n'est rendu que si sa probabilité d'être juste dépasse un seuil ; sinon la
tâche reçoit « pas de réponse ». Sur MBPP test, budget 1 000 :

| seuil | réponses rendues | justes | fausses | justes parmi les réponses |
|---|---|---|---|---|
| 0 (tout rendre) | 69 | 35 | 34 | 51 % |
| 0,2 | 58 | 34 | 24 | 59 % |
| 0,5 | 50 | 32 | 18 | 64 % |
| 0,7 | 38 | 28 | 10 | 74 % |

À 10 000 programmes : sans seuil 108 rendues, 45 justes, 63 fausses (42 %) ; seuil 0,5 : 61 / 39 / 22 (64 %) ; seuil 0,7 : 43 / 31 / 12 (72 %). (Validation croisée sur l'entraînement, seuil 0,5 : 45 rendues, 31 justes, 14 fausses, contre 57 / 34 / 23 sans seuil.) Au seuil 0,5,
le critique retire 16 réponses fausses pour 3 justes perdues à 1 000 programmes, 41 pour 6 à 10 000. Les refus les plus nets : MBPP 20 `return x // 383` (probabilité 0,03 :
le programme rend des entiers 0, 1, 2… sur les entrées tirées, les tests attendent des booléens), MBPP 334 (validité d'un triangle,
0,02), MBPP 56, 359 (0,00). Les dégénérés qu'il garde avec confiance sont ceux qui ressemblent à un programme juste : MBPP 23
`sum(max(list1))` (0,91), MBPP 284 `element in list` (0,89) ; et les deux tris rejetés à tort par le juge strict (MBPP 54, 71, 0,92
et 0,93 : le critique les croit justes, la lecture aussi).

### 2.4 Ce que ça dit

1. **Le défaut n'est pas l'ordre des verts, c'est leur absence** : sur les 108 tâches où le solveur trouve un vert à 10 000 programmes,
   59 n'en ont aucun de juste parmi leurs 40 premiers verts. Trier ne peut rien pour elles ; il faudrait que la recherche trouve le
   programme juste (liste, gabarit : pas 3) ou qu'elle continue au-delà de 40 verts.
2. **Le critique sert de filtre** : il rend la réponse « pas de réponse » plutôt qu'un dégénéré. Au seuil 0,5, la part de justes parmi
   les réponses passe de 42 à 64 % à 10 000 programmes (de 51 à 64 % à 1 000), pour 6 justes perdues sur 45. Le trait qui porte le
   plus : la sorte des valeurs rendues sur les entrées tirées (attendue : booléen, rendue : entier).
3. **Ce qu'il faudrait pour apprendre le tri** : des tâches où justes et dégénérés coexistent ; MBPP train n'en donne que 6 avec ce
   solveur. Les verts du marcheur en faisceau sur MBPP train n'ont pas été collectés : le réseau a été entraîné sur ces références,
   ses verts de train ne ressembleraient pas à ceux d'une tâche nouvelle. La perte contrastive ajoutée au marcheur n'a pas été
   essayée pour la même raison (6 tâches mêlées).

## 3. Pas 3 — le gabarit, maillon faible restant

### 3.1 Ce qui manque, sur les 135 références

Rappel : le **gabarit** d'une expression est l'expression aux feuilles vidées (`len(arraynums) != len(nums_set)` →
`Compare[!=](left=Call(func=Name,args=Name),comparators=Call(func=Name,args=Name))`) ; son **étage** est le gabarit d'un seul nœud,
enfants en trous (`Compare[!=](left=?,comparators=?)`). La liste offerte à une **place** (le type du parent et le champ : `Return.value`
= ce que rend un `return`, `Call.args` = un argument d'appel) mêle les gabarits entiers (90 % du poids) et les étages (10 %), rangés
par leur compte à cette place dans le corpus et dans MBPP train, puis relevés par les mots de l'énoncé (C4 suite). Une expression est
atteignable dans les 20 premiers quand son gabarit entier y est, ou son étage et, récursivement, chacun de ses enfants.

Sur MBPP test, 135 références ont pour premier choix manquant à N = 20 un nœud dont **ni le gabarit entier ni l'étage** ne sont dans
les 20 premiers (`gabarit_diagnostic.py`, `data/connaissance/c4c/gabarit-diagnostic.jsonl`). Pour ce nœud :
- **81 gabarits ont été vus à cette place, mais mal rangés** (rang médian 126 ; la liste d'une place a 3 058 gabarits en médiane) ;
- **36 n'ont jamais été vus entiers, nulle part** (ni dans le corpus de 1,66 M d'instructions, ni dans MBPP train) ;
- **14 ont été vus ailleurs, jamais à cette place** ;
- 4 sont trop grands pour avoir un gabarit entier (plus de 12 nœuds).
- **L'étage est juste derrière** : rang 21 à 50 pour 94 nœuds sur 135 (médiane 35 ; 56 au rang 30 ou mieux), au-delà de 50 pour 41.
- L'énoncé ne relève le gabarit que pour 59 des 135 (relèvement > 0) ; l'événement `g:` + gabarit n'est connu du tuteur de l'énoncé
  (vu dans au moins 3 docstrings du corpus) que pour 73.

### 3.2 Vingt cas lus (un sur sept, dans l'ordre des tâches)

- **Vus à cette place, mal rangés (13)** : MBPP 19 `len(a) != len(s)` à `Return.value`, rang 27 (12 fois à cette place dans le corpus) ;
  MBPP 41 `filter(lambda x: x%2 == 0, nums)` à `Call.args`, rang 188 (1 fois, dans MBPP train) ; MBPP 103 `eulerian_num(n - 1, m - 1)`
  à `BinOp.right`, rang 61 ; MBPP 116 `''.join(map(str, nums))` à `Call.args` (dans `int(…)`), **rang 1 115** (24 fois à cette place,
  148 partout) ; MBPP 156 `int(x[0])` à `Tuple.elts`, rang 32 ; MBPP 177 `2 * L` à `Compare.left`, rang 153 (7 fois ici, **1 662
  partout**) ; MBPP 231 `tri[0][0]` à `BinOp.left`, rang 197 (6 ici, 409 partout) ; MBPP 290 `len(x) for x in list1` à `Call.args`,
  rang 154 (406 fois ici : la liste de `Call.args` a 10 203 gabarits) ; MBPP 312 `1.0 / 3` à `BinOp.left`, rang 586 ; MBPP 334
  `a + b <= c` à `BoolOp.values`, **rang 1 482** (4 fois ici, 15 partout) ; MBPP 358 `x % y` en corps de `lambda`, rang 129 (3 ici, 577
  partout) ; MBPP 391 `zip(l1, l2, l3)` en source de compréhension, rang 37 (45 ici, 5 165 partout) ; MBPP 503 `nums[:-1]` à
  `Call.args`, rang 25.
- **Jamais vus entiers (6)** : MBPP 58 `(x ^ y) < 0` (étage `Compare[<]` au rang 24) ; MBPP 81 `(j, test_tup2[i % len(test_tup2)])` ;
  MBPP 409 `[abs(x * y) for x, y in list1]` ; MBPP 426 `filter(lambda x: x%2 != 0, nums)` ; MBPP 449 `x1*(y2-y3)+x2*(y3-y1)` (rang
  d'étage 23) ; MBPP 471 `(mul * (arr[i] % n)) % n`.
- **Vu ailleurs seulement (1)** : MBPP 259 `tuple(max(a, b) for a, b in zip(t1, t2))` en élément de générateur (12 fois ailleurs).

Ce que les vingt disent :
1. **Ce n'est pas surtout l'absence du corpus** : 9 des 20 gabarits sont vus plus de 100 fois dans le corpus (`2 * L` 1 662 fois,
   `zip(a, b, c)` 5 165, `x % y` 577, `''.join(map(str, x))` 148), mais rarement à leur place. Les comptes sont faits **par place**, et
   une place imbriquée (`Compare.left`, `BoolOp.values`, `Lambda.body`, `BinOp.left`) a peu d'exemples : `2 * L` est 7 fois à
   `Compare.left`. Seuls 6 des 20 n'ont jamais été vus entiers (des formules propres à la tâche).
2. **Ce n'est pas l'énoncé** : les mots ne disent pas « 2 * L » ; le relèvement par l'énoncé atteint le gabarit pour moins de la
   moitié des cas (59 / 135), et pour les gabarits jamais vus il ne peut rien.
3. **Les formes jamais vues entières se construisent par étages**, et l'étage est juste derrière la coupe (rang 21 à 50 pour 94 sur
   135) : les étages ne reçoivent que 10 % du poids de la liste.
D'où deux corrections simples, mesurables sans réseau : (a) **le repli sur toutes les places** — le score d'un gabarit devient
(1 − λ) × sa part à la place + λ × sa part sur toutes les places (seulement pour les racines déjà vues à la place : un `keyword(…)` n'est
pas offert comme argument positionnel) ; (b) **plus de poids aux étages** (part des entiers 0,9 → 0,7 ou 0,5). λ et la part sont
choisis sur MBPP validation (90 tâches), puis mesurés sur test.

### 3.3 Les deux corrections, mesurées

**La couverture** (exprimable à N = 20 / 100 : chaque choix de la référence dans les N premiers de sa liste ; tuteur de l'énoncé de C4
suite, mêmes réglages). Lecture de la ligne « part des entiers 0,5 » : sur MBPP validation, 46 références sur 90 sont exprimables à
N = 20, 77 à N = 100 ; le gabarit entier de la référence est au premier rang 60,9 % du temps.

| réglage (MBPP validation, 90 tâches) | N = 20 | N = 100 | gabarit entier top-1 / 5 / 20 | premier manque à N = 20 : gabarit |
|---|---|---|---|---|
| C4 suite (λ = 0, part des entiers 0,9) | 37 | 72 | 65,6 / 78,2 / 84,8 % | 24 |
| repli λ = 0,1 | 36 | 73 | 65,0 / 78,4 / 85,1 | 25 |
| repli λ = 0,25 | 35 | 71 | 64,7 / 77,9 / 84,9 | 26 |
| repli λ = 0,5 | 35 | 70 | 62,4 / 77,2 / 84,3 | 26 |
| part des entiers 0,7 | 39 | 75 | 64,5 / 76,6 / 83,9 | 22 |
| **part des entiers 0,5** | **46** | 77 | 60,9 / 75,0 / 83,8 | 15 |
| part des entiers 0,3 | 47 | 77 | 58,2 / 74,4 / 83,5 | 14 |
| part des entiers 0,1 | 51 | 76 | 56,1 / 71,4 / 83,1 | 10 |
| λ = 0,25 et part 0,5 | 45 | 78 | 61,1 / 74,5 / 83,7 | 16 |

1. **Le repli sur toutes les places n'aide pas** (37 → 35 à 36) : il fait monter les gabarits fréquents partout (`Name`, `Constant`,
   `len(x)`) autant que ceux qui manquaient, et la liste d'une place imbriquée garde le même ordre de tête.
2. **Donner plus de poids aux étages aide** : N = 20 passe de 37 à 46 (part 0,5), et continue de monter jusqu'à 51 (part 0,1). Mais
   la couverture à N = 20 ne compte pas le prix : passer par l'étage, c'est plus de choix par expression (l'étage puis chaque enfant) ;
   et le gabarit entier recule au premier rang (65,6 → 60,9 %). La mesure qui tranche est le solveur.
3. **Le solveur de l'énoncé sur MBPP validation**, 1 000 programmes, juge ancien : part 0,9 → 11 verts, 8 justes ; 0,5 → 13 verts,
   9 justes ; 0,3 → 13 verts, 9 justes. Retenu : **0,5** (même score que 0,3 et plus près de C2).

Sur MBPP test (499), mesuré une fois avec le réglage retenu : couverture N = 20 / 100 de 172 / 382 à **224 / 407** (34,5 → 44,9 % ; 76,5
→ 81,6 %) ; premier manque à N = 20 dû au gabarit 135 → 83 ; 57 références deviennent exprimables à N = 20, 5 cessent de l'être (MBPP 126,
162, 184, 325, 368).

**Le solveur de l'énoncé sur MBPP test avec la part des entiers à 0,5**, 1 000 programmes (`recherche.py --part-entiers 0.5`, 15 min à 3
ouvriers) : 71 verts (C4 suite : 69), justes 40 au juge ancien (42), **33 au juge strict (35)**, 37 après lecture (39). **La correction
ne paie pas dans la recherche** : 2 tâches gagnées (MBPP 191 au 578ᵉ programme au lieu du 1 639ᵉ ; MBPP 292 `n // m` au 349ᵉ au lieu de
`min(m, 4)`, dégénéré, au 7 863ᵉ), 4 perdues, qui étaient trouvées entre le 379ᵉ et le 868ᵉ programme et passent au-delà de 1 000 (MBPP
176 `b + a + c`, 413 `[v1[n] for v1 in list1]`, 424 `[v1[-1] for v1 in test_tuple]`, 432 `(base2 + base1) / 2`). Les étages qui
montent prennent, dans les 10 gabarits que le solveur garde à chaque trou, la place de gabarits entiers que ces références utilisaient
(`BinOp[+](left=BinOp[+](…),right=Name)`, la compréhension entière) ; un programme construit étage par étage demande aussi plus de
choix, chacun pesant dans le score.

### 3.4 À 10 000 programmes : un échange, pas un gain

Le même solveur, part des entiers 0,5, budget 10 000 (MBPP test, 499 tâches, 60 min à 3 ouvriers) : 107 verts (C4 suite : 108) ; justes
53 au juge ancien (54), **47 au juge strict (45)**, 51 après lecture (49). 5 tâches gagnées, 3 perdues :
- gagnées : MBPP 115 `return not any(list1)` (2 393ᵉ programme ; introuvable avant), 171 `v1 = a * 5` (« périmètre d'un pentagone »,
  1 240ᵉ), 234 `v1 = l * l * l` (« volume d'un cube », 4 723ᵉ), 292 `n // m` (349ᵉ, au lieu du dégénéré `min(m, 4)`), 191 (578ᵉ) ;
- perdues : MBPP 266 (trouvée au 2 274ᵉ programme, plus dans les 90 s), 424 et 432 (trouvées au 379ᵉ et au 716ᵉ, plus dans les 10 000).
**MBPP 191 est un faux « juste » du juge strict** : « vérifier si le mois nommé a 30 jours », `return monthname3 == 'June' or monthname3
== 'April'` oublie septembre et novembre ; les chaînes tirées sont des mutations de `'February'`, `'June'`, `'April'`, jamais
`'September'`. Le juge strict ne connaît pas le domaine d'une chaîne qui n'est pas quelconque (un nom de mois, une date) : c'est sa
troisième limite. Net : **+1 juste à 10 000 programmes, −2 à 1 000** ; les étages font gagner les formes jamais vues entières (`l * l *
l` à `Assign.value` passe par l'étage `BinOp[*]`) et perdre les formes vues entières que la coupe à 10 ne garde plus. Le réglage de C4
suite (0,9) est gardé par défaut ; la piste est une coupe qui garde les deux (10 gabarits entiers + k étages) au lieu de les mettre en
concurrence.

## 4. Deux cas concrets, avant / après

### 4.1 MBPP 12 — « trier une matrice selon la somme de ses lignes », `def sort_matrix(M):`

- **Avant (C4 suite)** : le solveur de l'énoncé rend au 4ᵉ programme `return sorted(M, key=sorted)` ; le juge par différence le
  déclare juste (sur les trois matrices des tests et leurs voisines, trier les lignes par leur version triée donne le même ordre que par
  leur somme).
- **Après, le juge** : 262 entrées gardées, le programme diffère de la référence sur 115 (53 dans le domaine proche) ; sur
  `[[6, 17, -5], [14, -17, 20, -8, -14], [-12]]` (sommes 18, −5, −12) la référence rend `[[-12], [14, …], [6, 17, -5]]`, le programme
  `[[14, …], [-12], [6, 17, -5]]`. Verdict : faux.
- **Après, le critique** : en continuant la recherche, `return sorted(M, key=sum)` (juste) arrive au 6ᵉ programme ; le critique le
  note 0,60 et note le faux 0,63 — il garde le faux, et au seuil 0,5 il le rend. La classe de comportement du faux est la plus grande
  (5 verts contre 4).
- **Après, le gabarit** : rien à changer (gabarit entier au rang 2 chez le tuteur de l'énoncé).

### 4.2 MBPP 20 — « dire si le nombre donné est un nombre de Woodall », tests `is_woodall(383) == True`, `(254) == False`, `(200) == False`

- **Avant** : le solveur de l'énoncé rend au 65ᵉ programme `return x // 383` (1, 0, 0, égaux à True, False, False pour Python) ;
  l'ancien juge le déclarait déjà dégénéré, mais la réponse était rendue.
- **Après, le juge** : 278 entrées gardées, 227 différences (`is_woodall(32212254719)` : la référence rend True, le programme 84105103).
- **Après, le critique** : 4 verts dans le budget (`x // 383`, `v1 = x // 383`, `x % 2`, `x = x // 383`), tous faux ; le critique les
  note de 0,00 à 0,03 (sur les entrées tirées ils rendent des entiers, les tests attendent des booléens ; 383 est un littéral pris dans
  un test et absent de l'énoncé) : au seuil 0,5, **la tâche reçoit « pas de réponse »** au lieu d'un programme faux.

## 5. Synthèse

| pas | mesure (MBPP test, protocole A) | avant | après |
|---|---|---|---|
| 1. juge strict | solveur de l'énoncé, justes à 10 000 programmes | 54 (juge par différence) | **45** (strict) ; 49 (strict corrigé par la lecture) |
| | solveur de C3, justes à 10 000 programmes | 38 | **32** ; 36 |
| | recherche énoncé + réseau, justes à 1 000 programmes | 45 | **35** ; 40 |
| | marcheur C4 suite, faisceau B = 32 | 17 | **14** ; 17 |
| | témoin texte, B = 32 | 1 | 1 |
| 2. critique | justes à 1 000 / 10 000 programmes, à budget égal | 35 / 45 (premier vert) | 35 / 45 (plafond 37 / 49) |
| | part de justes parmi les réponses rendues, 10 000 programmes | 45 / 108 (42 %) | 39 / 61 (64 %, seuil 0,5) |
| 3. gabarit | couverture à N = 20 | 34,5 % | 44,9 % (étages à 50 %) |
| | solveur de l'énoncé, justes stricts à 1 000 / 10 000 programmes | 35 / 45 | 33 / 47 (dont MBPP 191, faux à la lecture) |

1. **Les chiffres honnêtes** : le juge par différence surcomptait de 15 à 25 % ; après lecture des rejets du juge strict, de 5 à 11 %.
   Le classement des systèmes ne change pas : tuteur de l'énoncé > tuteur de C2, marcheur > tuteur seul en faisceau, tout > témoin texte ;
   le réseau dans la recherche meilleur d'abord n'apporte plus rien au juge strict (34 → 35).
2. **Rejeter les dégénérés ne fait pas trouver de justes** : la recherche trouve rarement un juste après un dégénéré (2 tâches sur 69 à
   1 000 programmes, 4 sur 108 à 10 000). Le critique sert à refuser : il fait passer la part de réponses justes de 42 à 64 %.
3. **Le gabarit qui manque est surtout un gabarit vu, mal rangé à une place imbriquée**, et son étage est juste derrière la coupe. Le
   remonter dans la couverture est facile (+10 points à N = 20), le faire servir au solveur ne l'est pas : −2 justes à 1 000 programmes,
   +1 à 10 000 ; la coupe à 10 gabarits met étages et gabarits entiers en concurrence.

## 6. Fichiers, commandes, commits

- Code : `poc/code_sachable/juge_strict.py` (schéma, tirage, table de l'oracle, `juger_strict`, `rejuger`, `tableau`,
  `JUSTES_A_LA_LECTURE`) ; `critique.py` (collecte des verts, traits, `Critique`, `RegleDeLaClasse`, `abstention`, validation croisée) ;
  `gabarit_diagnostic.py` (diagnostic des 135, couverture avec repli / part des étages) ; `solveur.py` (`verts_max`) ; `listes.py`
  (`Tuteurs.repli_places`, `Tuteurs.part_entiers`) ; `recherche.py` (`--repli-places`, `--part-entiers`, `--dossier`). Tests :
  `poc/tests/test_marcheur_code_c4c.py` (un par pas).
- Commandes (depuis `poc/`, toutes par `./lancer.sh ../.venv/bin/python -m …`) : `code_sachable.juge_strict oracle --jeu mbpp-full
  --ouvriers 3` (16 min ; `--jeu humaneval` 6 min) ; `… juge_strict rejuger <fichiers>` puis `… juge_strict tableau` ; `… critique
  collecter --source solveur --cote train|validation|test --budget 1000 --ouvriers 3` (10 / 3 / 11 min ; budget 10 000 sur les 108
  tâches à vert : `--seulement-verts-de …`, 50 min) ; `… critique etiqueter --fichier verts-solveur-enonce-<côté>-b<budget>` ; `…
  critique mesurer --train … --validation … --test … --ablation` ; `… gabarit_diagnostic` puis `… gabarit_diagnostic repli | etages |
  etages-bas` ; `… recherche lancer --mode solveur --tuteur enonce --budget 1000 --part-entiers 0.5 --dossier marcheur-code-c4c`.
- Données : `poc/data/connaissance/c4c/` (`oracle-mbpp-full.jsonl`, `oracle-humaneval.jsonl` et leurs bilans ;
  `verts-solveur-enonce-*.jsonl` et `.etiquete.jsonl` ; `critique.json` ; `gabarit-diagnostic.jsonl` ; `couverture-repli-*`,
  `couverture-etages-*`). Mesures : `poc/data/mesures/marcheur-code-c4c/` (`*.strict.jsonl` et `.strict.bilan.json` par fichier rejugé,
  `rejugement.tableau.json`, `critique.bilan.json`, `solveur-enonce-*-entiers*`).
- Commits : 52d3ca4 (juge strict, rejugement), 0cf9d68 (`verts_max`), e306e6f (critique), 9e3037a (gabarit).
