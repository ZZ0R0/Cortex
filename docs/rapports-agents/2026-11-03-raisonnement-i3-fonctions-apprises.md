# I3 de PLAN-RAISONNEMENT : les fonctions apprises (3 novembre 2026)

Agent : I3 de `docs/PLAN-RAISONNEMENT.md` §2.2 (Opus). Code neuf : `poc/code_sachable/abstractions.py` ; test
`poc/tests/test_raisonnement_abstractions.py` (3). Données : `poc/data/raisonnement/i3-fonctions-apprises/`. Aucun fichier existant de
`poc/code_sachable/` n'est modifié : le module enveloppe `listes.py` (classe `ListesAppris`), sous-classe `couverture.Mesureur` et le
solveur de l'énoncé. Rien dans `takalaya/`.

## 0. De quoi il s'agit, sur un cas

**Le problème.** Écrire le corps d'une fonction de MBPP, c'est une suite de **choix** dans des listes fermées (C2) : la forme de
l'instruction, le **gabarit** de chaque expression (l'expression aux feuilles vidées), puis chaque feuille (un nom, un littéral, un
attribut, un mot-clé). Une référence de MBPP test compte 27 choix en médiane. Une référence est **exprimable à N** quand chacun de ses
choix est dans les N premiers de sa liste.

**L'idée (DreamCoder).** Quand un même morceau revient dans plusieurs solutions déjà vérifiées, on en fait une fonction nommée ; l'écrire
coûte un seul choix, plus un choix par partie variable. Cas réel, deux références de MBPP train :
- MBPP 8 (« squares of individual elements in a list using lambda function ») : `list(map(lambda x: x ** 2, nums))` ;
- MBPP 623 (« n-th power of individual elements in a list using lambda function ») : `list(map(lambda x: x ** n, nums))`.

Elles ont la même forme, sauf l'exposant (`2` / `n`) et la liste (`nums`, un nom local, toujours une partie variable). La fonction
apprise est `def appris_91_list(p0, p1): return list(map(lambda b0: b0 ** p0, p1))`. En test, MBPP 447 (« cubes of individual elements
in a list using lambda function ») a pour référence `list(map(lambda x: x ** 3, nums))` : écrit avec la fonction apprise, c'est 1 choix
(la fonction) + 2 paramètres (`3`, `nums`), au lieu du gabarit et de 6 feuilles.

**Les définitions** (le détail est dans le docstring du module) :
- **forme canonique** d'une expression : son arbre, où les noms liés DANS l'expression (variable d'une compréhension, paramètre d'une
  lambda) sont remplacés par la place de leur liaison ; `x` et `v` dans `sum(x for x in L …)` / `sum(v for v in xs …)` deviennent le même ;
- **anti-unification** de deux formes : la forme la plus précise qui couvre les deux — égale là où elles sont égales, un **trou** (un
  paramètre) là où elles diffèrent ; un nom libre qui n'est ni un natif (`sum`, `len`) ni un module importé (`math`, `re`) devient
  toujours un trou, même écrit pareil (le `n` de deux solutions n'est pas « le même n ») ;
- **usage** : une expression d'une solution qui a la forme du motif ; **économie** d'un usage : les choix de feuille que le motif fixe,
  moins un choix de structure par paramètre (MBPP 447 : 6 feuilles, la fonction en fixe 4 (`list`, `map`, `b0` écrit, `b0` lu), 2
  paramètres → économie 2) ;
- **score de compression** : Σ des économies des usages (au plus 2 par tâche ; poids 1 pour une solution vérifiée, 0,1 pour une
  fonction du corpus sans tests) ; on prend le motif au meilleur score, ses usages ne comptent plus pour les motifs qui recouvrent les
  mêmes nœuds, et on recommence (glouton paresseux) ; un motif doit servir dans au moins 2 tâches vérifiées (ou 1 vérifiée et 3 du
  corpus) ;
- **vérification** : chaque fonction est mise à la place de chacun de ses usages exécutables, un à la fois ; la solution réécrite doit
  redonner les sorties d'origine — juge strict de C4c pour MBPP train (~260 entrées tirées), tests enregistrés pour le jeu du corpus ;
  la fonction est gardée si tous ses usages passent ;
- **dans les listes** (`ListesAppris`) : la liste des gabarits d'une place reçoit une option `appris:<nom>` par fonction dont la racine
  est permise, avec le score d'un gabarit (sa part parmi les expressions de cette place dans MBPP train et dans le corpus, mêlées comme
  les comptes de C2) ; avec le tuteur de l'énoncé, × exp(relèvement de l'événement `g:appris:<nom>` par les mots de l'énoncé, appris
  sur MBPP train et les docstrings du corpus court) ;
- **la mesure** (`mesureur_appris`) : celle de C2, où chaque expression a trois chemins — le gabarit entier (1 + toutes ses feuilles),
  l'étage (1 + ses feuilles propres + le meilleur de chaque enfant), une fonction apprise (1 + le meilleur de chaque paramètre) ; la
  solution prend le chemin le plus court dont tous les choix sont dans les N premiers. Contrôle : sans fonction apprise, la mesure redonne
  exactement les chiffres de C2 (19,8 / 69,7 / 87,6 %) et de C4 suite (34,5 / 76,5 / 87,6 %).

## 1. Chiffres bruts

### 1.1 Le corpus et l'extraction

- Solutions (côté entraînement seulement ; rien de MBPP validation ni test) : 382 références de MBPP train et prompt (vertes), 169
  programmes du solveur de l'énoncé justes au juge strict sur MBPP train (27 tâches, `c4c/verts-solveur-enonce-train-b1000.etiquete`),
  248 fonctions du jeu du corpus de C2 (avec entrées / sorties), 12 000 fonctions courtes du corpus de C4 (sans tests, poids 0,1).
- Expressions de 3 à 30 nœuds mises en forme canonique : 4 623 dans les solutions vérifiées, 65 356 dans le corpus (26 s).
- 193 426 paires anti-unifiées (chaque expression vérifiée avec au plus 40 expressions de même signature, puis 20 de même racine) →
  **616 motifs distincts** qui économisent au moins un choix ; 95 retenus par le glouton (score ≥ 4) ; **88 vérifiés** (7 rejetés,
  tous sur des tâches du jeu du corpus : `os.path.join`, `len(p0) == 1`, `re.compile(p0)`…). Total : 2 min (extraction 55 s,
  vérification 73 s).
- Les 88 fonctions : 65 à un paramètre, 5 à deux, 18 sans (`22 / 7`, `os.path.dirname`) ; 52 ont un appel pour racine ; 43 servent dans
  au moins une tâche de MBPP train, 45 seulement dans le corpus. 3 feuilles fixées en médiane.

### 1.2 La profondeur des références de MBPP test (499 tâches, protocole A)

Le nombre de fonctions offertes est choisi sur MBPP validation (90 tâches ; k ∈ {25, 50, 100, 200, toutes}) : 25 pour les deux tuteurs
(sur la validation, C2 ne bouge pas : 18,9 / 72,2 / 90,0 % pour tout k ; énoncé 41,1 / 80,0 → 40,0 / 80,0 % à k = 25, 40,0 / 78,9 %
au-delà).

Lecture de la première ligne : avec les listes de C2, 99 références sur 499 sont exprimables à N = 20 ; avec les 25 premières fonctions
apprises offertes, 100, dont 13 qui en emploient une dans leur chemin le plus court.

| tuteur | fonctions offertes | exprimables N = 20 | N = 100 | N = ∞ | choix médian (exprimables à ∞) | références dont le chemin emploie une fonction (à ∞) |
|---|---|---|---|---|---|---|
| C2 (variante principale) | 0 | 99 (19,8 %) | 348 (69,7 %) | 437 (87,6 %) | 27 | — |
| C2 | 25 (retenu) | 100 (20,0 %) | 348 | 437 | 27 | 93 |
| C2 | 88 | 100 (20,0 %) | 348 | 437 | 27 | 119 |
| énoncé (C4 suite) | 0 | 172 (34,5 %) | 382 (76,5 %) | 437 (87,6 %) | 27 | — |
| énoncé | 25 (retenu) | 170 (34,1 %) | 381 (76,3 %) | 437 | 27 | 93 |
| énoncé | 88 | 170 (34,1 %) | 381 (76,3 %) | 437 | 27 | 119 |

**Le total des choix** des 437 références exprimables à N = ∞ passe de **16 172 à 15 982** (25 fonctions, −1,2 %) et **15 917** (88
fonctions, −1,6 %) ; 93 / 119 références sont raccourcies (de 1 à 8 choix ; MBPP 355 −8, MBPP 67, 207, 447, 506, 510 −7).
**Devenues exprimables à N = 20** (88 fonctions) : C2 1 (MBPP 380) ; énoncé 2 (MBPP 439, 447). **Perdues** (une option de plus dans
la liste de gabarits repousse le gabarit de la référence hors des 20 premiers) : C2 0 ; énoncé 4 à N = 20 (MBPP 144, 281, 450, 456), 1 à
N = 100 (MBPP 68). Avec 25 fonctions : énoncé 1 devenue (MBPP 439), 3 perdues à N = 20, 1 à N = 100.

Les fonctions les plus employées par les références de test (nombre de tâches, à N = ∞) : `range(1, p0 + 1)` 21, `range(len(p0))` 18,
`range(0, p0)` 18, `range(1, p0)` 15, `p0 % 2 == 0` 13, `[0 for b0 in range(p0)]` 10, `range(p0 + 1)` 9, `''.join(p0)` 8, `len(p0) - 1` 6.

### 1.3 Le plafond : combien de répétition entre l'entraînement et le test ?

`abstractions.potentiel` (lecture seule de MBPP test) : pour chaque expression de 3 à 30 nœuds des références de test (3 585), on
cherche parmi les expressions d'entraînement de même signature ou de même racine (400 au plus par clé) celle avec laquelle elle
s'anti-unifie en un motif qui économise le plus. **14,6 % des expressions de test partagent un motif qui économise ≥ 1 choix avec une
expression d'entraînement, 5,7 % ≥ 2, 2,2 % ≥ 3** (avec MBPP train seul : 11,7 / 4,2 / 1,7 %) ; tâches touchées : 267 / 131 / 56 sur
499. Une fonction apprise demande en plus que le motif serve dans deux tâches d'entraînement : la bibliothèque d'expressions qu'on peut
tirer de ce corpus est petite par construction.

Au niveau des **instructions** (`abstractions.potentiel_instructions`) : on compare le texte de chaque instruction des références de test
(une instruction composée avec tout son bloc), noms locaux renommés `v0, v1…` dans l'ordre d'apparition, à celui des instructions
d'entraînement. Simples : 1 359 sur 1 926 (70,6 %) ont un texte identique dans l'entraînement, surtout des instructions triviales
(`return v0`, `v0 = 0`, `v0 += 1`) ; composées (`for`, `if`, `while` avec leur bloc) : **78 sur 692 (11,3 %)**, 114 (16,5 %) quand les
littéraux sont effacés. Estimation de ce qu'une bibliothèque d'instructions (texte identique dans au moins 2 tâches vérifiées, au moins 2
choix économisés : feuilles + formes + fins de bloc − 1 − un choix par nom local) raccourcirait : **52 tâches de test, ~204 choix** —
du même ordre que les fonctions d'expressions (255 choix mesurés). Les plus fréquentes : `v0 = v0 + 1` (20), le bloc
`if re.search(v0, v1): return 'Found a match!' else: return 'Not matched!'` (7 tâches de test), `v0 = [0] * (v1 + 1)` (3),
`v0 = sorted(v0)` (3).

### 1.4 Le solveur avec les fonctions offertes

Le solveur de l'énoncé (C4 suite : meilleur d'abord dans les listes coupées — 10 gabarits, 10 instructions, 8 noms… —, arrêt au premier
programme vert aux 3 assertions visibles) ; avec le calque, la liste des gabarits contient les options `appris:<nom>`, choisir l'une
écrit `<nom>(⟨?⟩, …)` et chaque paramètre devient un trou d'expression à sa place d'origine ; le programme rendu commence par les
définitions qu'il emploie. Même code, mêmes bornes, même juge pour le témoin (`--sans-appris`). MBPP test, 499 tâches, protocole A,
2 ouvriers. Lecture de la colonne 1 000 : sans le calque, 69 tâches ont un programme vert parmi les 1 000 premiers essayés ; 35 de ces
programmes sont justes au juge strict (42 à l'ancien juge : « challenge » + différence).

| | budget 10 | 100 | 1 000 |
|---|---|---|---|
| sans le calque : verts | 13 | 35 | 69 |
| sans le calque : justes (juge strict) | 8 | 20 | **35** |
| sans le calque : justes (ancien juge) | 12 | 25 | 42 |
| avec les 88 fonctions : verts | 13 | 35 | 70 |
| avec les 88 fonctions : justes (juge strict) | 8 | 20 | **38** |
| avec les 88 fonctions : justes (ancien juge) | 12 | 25 | 45 |

Le témoin redonne les chiffres de C4 suite et C4c (42 à l'ancien juge, 34–35 au juge strict à 1 000 programmes). **Avec le calque :
+3 justes au juge strict à 1 000 programmes (35 → 38), 0 perdue** ; les trois gagnées emploient une fonction apprise, et ce sont les
trois seuls verts qui en emploient une : MBPP 132 (`''.join(p0)`, §2.3), MBPP 447 (`list(map(lambda b0: b0 ** p0, p1))`, §2.2), MBPP
451 (`re.sub(p0, '', p1)` : « remove all whitespaces from the given string using regex » → `appris_56_remov(' ', text1)`). Réserve sur
MBPP 451 : la référence écrit `re.sub(r'\s+', '', text1)` ; le programme trouvé n'enlève que les espaces, pas les tabulations ni les
fins de ligne — il est juste au juge strict parce que l'alphabet des chaînes tirées par le juge (lettres, chiffres, espace, ponctuation)
n'a ni tabulation ni fin de ligne. À budget 10 et 100, rien ne change : les fonctions n'arrivent qu'au rang 2 à 10 de la liste coupée.

**Budget 10 000** (90 s au plus par tâche), avec les 88 fonctions : verts 110, **justes au juge strict 46**, à l'ancien juge 56 (C4c,
même solveur sans calque : 45 strict, 54 ancien). 6 verts emploient une fonction apprise, 3 justes (MBPP 132, 447, 451 — les mêmes qu'à
1 000) et 3 faux : MBPP 11 et 377 (« remove first and last occurrence of a given character », « remove all occurrences of a character »)
→ `appris_56_remov(ch, s)` = `re.sub(ch, '', s)`, qui lit le caractère comme une expression régulière (faux pour `.`, et pour 11 qui
n'enlève que la première et la dernière occurrence) ; MBPP 69 → `if appris_11_number(v1): return True` (`v1 % 2 == 0`, dégénéré).

**Témoin sans calque à 10 000** (même code, même juge) : verts 108, justes au juge strict **45**, ancien juge 54 — les chiffres de C4c.
Avec le calque : **46 (+1, MBPP 447), 0 perdue.** MBPP 132 et 451, gagnées à 1 000, le témoin les trouve aussi plus loin : MBPP 132 au
1 978ᵉ programme (`''.join(tup1)`, au lieu du 270ᵉ), MBPP 451 au 1 496ᵉ (`v1 = text1.replace(' ', '')`, au lieu du 454ᵉ).

| MBPP test, juste au juge strict | 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| solveur de l'énoncé, sans le calque | 8 | 20 | 35 | 45 |
| solveur de l'énoncé, avec les 88 fonctions | 8 | 20 | **38** | **46** |

### 1.5 Contrôle hors de MBPP : HumanEval (164 références)

Mêmes 25 fonctions (le k retenu sur MBPP validation). Tuteur de C2 : exprimables à N = 20 / 100 / ∞ inchangés (19 / 110 / 138) ; total
des choix des 138 références exprimables à N = ∞ : 5 667 → 5 596 (−1,3 %), 34 raccourcies. Tuteur de l'énoncé : 35 / 118 / 138 →
**31** / 117 / 138 (4 perdues à N = 20, comme sur MBPP), mêmes −1,3 % de choix.

## 2. Deux cas concrets

### 2.1 Une fonction apprise et les tâches qu'elle raccourcit : `appris_3_find(p0) = range(1, p0 + 1)`

Apprise sur 11 tâches de MBPP train (MBPP 1 `for i in range(1, m+1)`, 603 `for i in range(1, n + 1)`, 608 « nth bell number », 634
« sum of fourth power of first n even natural numbers »…) et 20 fonctions du corpus ; 31 usages, toujours à la place `For.iter` dans MBPP
(15), `For.iter` et `comprehension.iter` dans le corpus ; vérifiée sur 16 usages exécutables (16 justes). Nommée par le mot dominant des
énoncés (« find »). En test, elle raccourcit 21 références. MBPP 179 (« keith number ») : `for i in range(1, n+1)` ; sans elle, le
gabarit entier `⟨nom⟩(⟨int⟩, ⟨nom⟩ + ⟨int⟩)` est au rang 3 de sa liste et coûte 1 + 4 feuilles (`range`, `1`, `n`, `1`) = 5 choix ; avec
elle, `appris_3_find` est au rang 1 et coûte 1 + le paramètre `n` (gabarit `Name` + le nom) = 3 choix.

### 2.2 Une tâche de test devenue exprimable : MBPP 447 (`cube_nums`)

Énoncé « find cubes of individual elements in a list using lambda function », référence `cube_nums = list(map(lambda x: x ** 3, nums))`
puis `return cube_nums`. Sans fonction apprise (tuteur de l'énoncé), le gabarit entier de `list(map(lambda x: x ** 3, nums))` n'est pas
dans la liste de la place `Assign.value` (jamais vu entier) ; on passe par l'étage `⟨?⟩(⟨?⟩)`, puis l'argument
`map(lambda x: x ** 3, nums)` à la place `Call.args` n'a ni son gabarit entier ni son étage dans les 20 premiers (premier manque à
N = 20) : exprimable à N = 100 (20 choix), pas à N = 20. Avec le calque, `appris_91_list`
(apprise sur MBPP 8 et 623, §0) est au rang 4 de cette liste : 1 choix + `3` (littéral) + `nums` (nom) → **12 choix au lieu de 19 à
N = ∞, exprimable à N = 20**.

### 2.3 Une tâche que le solveur ne résolvait pas et résout avec le calque : MBPP 132 (`tup_string`)

Énoncé « convert tuple to a string », tests `tup_string(('e', 'x', 'e', 'r', 'c', 'i', 's', 'e', 's')) == "exercises"`… Sans le calque,
aucun vert en 1 000 programmes : `''.join(tup1)` demande le gabarit `⟨str⟩.⟨attr⟩(⟨nom⟩)`, le littéral `''` et l'attribut `join`, et
les programmes plus probables passent avant. Avec le calque, au 270ᵉ programme : `renvoi{valeur:appel}` (rang 2 / 10), puis
`appris:appris_8_list` (rang 10 / 10 de la liste des gabarits — la dernière place gardée par la coupe), puis le gabarit `Name` (1 / 10)
et le paramètre `tup1` (1 / 8). Programme rendu : `def appris_8_list(p0): return ''.join(p0)` puis
`def tup_string(tup1): return appris_8_list(tup1)` ; juste au juge strict. `appris_8_list` a été apprise sur 91 usages : 6 dans des références de MBPP train
(MBPP 628, 639, 673, 757, 864, 877), 85 dans les fonctions du corpus (`''.join(string)`, `''.join(sample_names)`…).

### 2.4 Un échec : MBPP 456 (`reverse_string_list`), perdue à N = 20

Référence `result = [x[::-1] for x in stringlist]`. Aucune fonction apprise ne la couvre ; mais les fonctions offertes à la place
`Assign.value` dont la racine est une compréhension (`[0 for b0 in range(p0)]`, `[list(b0) for b0 in p0]`…) passent devant son gabarit,
qui sort des 20 premiers. Ajouter des options a un prix pour les références qui ne les emploient pas.

## 3. Lecture

1. **Le calque raccourcit, il n'élargit presque pas.** −1,2 à −1,6 % de choix sur les mêmes références, 93 à 119 références raccourcies
   sur 437, mais la couverture à N = 20 / 100 ne bouge pas (C2 +1, énoncé −2). Les fonctions qui reviennent le plus (`range(1, p0 + 1)`,
   `p0 % 2 == 0`) sont des expressions que les gabarits rangeaient déjà bien : elles économisent 1 à 2 choix de feuille, rarement le
   choix qui manquait.
2. **Le corpus vérifié est trop petit et trop varié pour une grande bibliothèque d'expressions.** 616 motifs pour 193 000 paires : deux
   expressions de MBPP prises au hasard dans le même seau n'ont presque jamais plus d'une feuille en commun ; 5,7 % seulement des
   expressions de test partagent avec l'entraînement un motif qui économise 2 choix. Au niveau des instructions, ce n'est pas mieux :
   11 % des instructions composées de test se retrouvent telles quelles (noms renommés) dans l'entraînement, et une bibliothèque
   d'instructions raccourcirait 52 tâches d'environ 204 choix (estimation, §1.3), autant que celle des expressions. Les boucles
   d'accumulation (`res = []` / `for … : if … : res.append(…)` / `return res`) reviennent souvent comme squelette, mais leur condition et
   leur valeur lisent la variable de boucle : en faire des paramètres demande des fonctions en paramètre (`lambda x: …`), et dans ce
   décompte une lambda coûte autant de choix (son gabarit, sa variable) qu'elle en économise.
3. **Le prix d'une option.** Chaque fonction offerte prend une place dans la liste des gabarits ; à N = 20, quatre références du tuteur
   de l'énoncé en perdent leur gabarit. La validation retient 25 fonctions sur 88.
4. **Dans le solveur, le calque avance des solutions plus qu'il n'en ajoute.** À 1 000 programmes, +3 justes (35 → 38) ; à 10 000, +1
   (45 → 46) : deux des trois gagnées à 1 000 (MBPP 132, 451) sont trouvées sans le calque entre 1 000 et 10 000 programmes. Le calque
   fait gagner un facteur 3 à 7 de programmes essayés sur ces tâches (270 contre 1 978 ; 454 contre 1 496), sans en perdre aucune.
   Il offre aussi de nouveaux dégénérés (`re.sub(ch, '', s)` pour « enlever un caractère », qui lit le caractère comme une expression
   régulière).
5. **Ce que dit I3 pour C6.** Une bibliothèque apprise sur ~800 solutions vérifiées est petite (88 fonctions, 3 feuilles fixées en
   médiane) ; elle croîtra avec les solutions vérifiées que la boucle d'auto-amélioration produira (C6) et les tâches fabriquées (I4) :
   l'extraction (2 min) se refait à chaque tour sur le corpus agrandi.

## 4. Non fait (à ce stade)

- Les fonctions sur des instructions (un bloc entier offert dans la liste des instructions) : non codées ; le plafond estimé (§1.3 :
  52 tâches, ~204 choix) est du même ordre que celui des expressions, et les boucles d'accumulation demanderaient des paramètres
  fonctions (le corps de la boucle).
- Plusieurs tours (DreamCoder réécrit le corpus avec la bibliothèque, puis réextrait : des fonctions bâties sur des fonctions).
- Le solveur avec 25 fonctions seulement (le k retenu sur la validation pour la profondeur) : le solveur a tourné avec les 88.
- Les paramètres fonctions (trou qui lit une variable liée dans le motif → `lambda`) : refusés à l'extraction.
- Le juge strict ne tire ni tabulation ni fin de ligne dans les chaînes (MBPP 451 accepté avec `' '` au lieu de `\s+`) : signalé, non
  corrigé (fichier de C4c).
- `ListesAppris` lit les motifs dans `appris.json` (structure imbriquée) ; le calque takalaya ne range le motif qu'en texte (voir §5).

## Commits

1ff63fa→52d7a03 (extraction, vérification, calque, profondeur), d932e11 (plafond des instructions, lecture du calque), a239d54
(solveur à 1 000, HumanEval), 654178f (solveur à 10 000 avec le calque), puis celui de ce rapport (témoin à 10 000).

## 5. À takalaya

- **Un motif à trous dans un calque** : le calque `appris` range chaque fonction comme un composé `fonction_apprise{nom, texte, motif,
  paramètres, racine}` (le motif est un texte), avec des liens comptés `employée_à → place` et `employée_par → tâche` ; l'appariement d'une
  expression à un motif (`apparier`) est en Python. Il faudrait que takalaya sache ranger un sous-arbre dont certaines feuilles sont des
  trous (une forme D138 avec des places libres) et rendre « les motifs qui couvrent ce nœud » (une lecture `motifs_de(nœud)`).
- **L'anti-unification** de deux sous-arbres d'une base (`form_key` donne l'égalité de forme ; il manque « la forme commune la plus
  précise, et ses places différentes »).

## 6. Fichiers, commandes, commits

- Code : `poc/code_sachable/abstractions.py` (forme canonique, anti-unification, extraction, vérification, calque, `ListesAppris`,
  `mesureur_appris`, solveur avec fonctions, `potentiel`).
- Données : `poc/data/raisonnement/i3-fonctions-apprises/` — `appris.json` (fonctions, motifs, usages, vérifications, rejetées),
  `appris.py` (les fonctions en Python), `appris.rkyv` (le calque `appris`, 0,7 Mo), `mesure-profondeur.bilan.json`,
  `mesure-<tuteur>-test-<sans|avec|toutes>.jsonl`, `potentiel.json`, `solveur-*.jsonl` / `.bilan.json`.
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m code_sachable.abstractions extraire` (2 min) ; `… mesurer` (12 min) ; `… humaneval` (2 min) ;
  `… potentiel` (3 min) ; `… solveur [--sans-appris] --budget 1000` (2 ouvriers, 17 min) ; `--budget 10000 --temps 90` (2 ouvriers, 1 h 35).
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k "sachable or solveur or marcheur_code or raisonnement"`.
