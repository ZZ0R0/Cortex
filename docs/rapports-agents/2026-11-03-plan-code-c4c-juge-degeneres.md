# C4c de PLAN-CODE-CONTRAINTES : un juge strict, un critique contre les verts dégénérés, le gabarit (3 novembre 2026)

Agent : C4c (Opus). Code neuf : `poc/code_sachable/juge_strict.py` (le juge par propriétés, pas 1), `poc/code_sachable/critique.py` (le
critique, pas 2), `poc/code_sachable/gabarit_diagnostic.py` (pas 3) ; retouche : `solveur.py` (mode « tous les verts », `verts_max`).
Tests : `poc/tests/test_marcheur_code_c4c.py`. Données : `poc/data/connaissance/c4c/` ; mesures `poc/data/mesures/marcheur-code-c4c/`.
Rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`, `poc/tuteurs/__init__.py`, `counter.py`, `CLAUDE.md` n'a été modifié.

État : en cours (rédigé au fil de l'eau).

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
« proches » ci-dessous : +1 sur deux systèmes) — ces défauts ne viennent pas des entrées larges. D'où trois colonnes : l'ancien juge, le
juge strict, et le juge strict **corrigé par la lecture** (les 13 programmes justes ci-dessus remis justes ; c'est le chiffre honnête).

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
