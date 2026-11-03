# C4 de PLAN-CODE-CONTRAINTES : le marcheur sur le code (3 novembre 2026)

Agent : C4 de `docs/PLAN-CODE-CONTRAINTES.md` (Opus). Code : `poc/code_sachable/demonstrations.py` (l'environnement du marcheur et les
démonstrations), `marcheur.py` (le réseau, le faisceau), `entrainer.py` (imitation, mesures, renforcement), `temoin_texte.py` (le témoin
qui écrit le code en texte) ; tests `poc/tests/test_marcheur_code.py`. Données : `poc/data/connaissance/c4/` ; modèles
`poc/data/modeles/marcheur-code-*.pt` ; mesures `poc/data/mesures/marcheur-code-*.json` et `poc/data/mesures/marcheur-code/`.
Rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`, `poc/tuteurs/__init__.py` n'a été modifié.

Rapport écrit au fil de l'eau (état en tête de chaque section).

## 0. De quoi il s'agit, sur un cas

**La tâche** est celle de C2 / C3 : une fonction à écrire dont on donne l'énoncé, la signature et trois assertions (protocole A de MBPP).
Cas réel, MBPP 12 : « Write a function to sort a given matrix in ascending order according to the sum of its rows. »,
`def sort_matrix(M):`, `assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])==[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` et deux autres.

**Le marcheur** écrit le corps comme le solveur de C3 : le programme partiel a des **trous**, et chaque trou a une liste fermée
d'**options** que donnent les tuteurs (C0 pour l'instruction suivante, les gabarits comptés pour l'expression, les noms visibles, les
attributs de C0 + C1, les littéraux de la spécification puis du corpus). La différence avec le solveur : à chaque trou, c'est un réseau
qui désigne l'option, et non l'ordre des comptes. Sur MBPP 12, le premier trou est « la première instruction du corps » ; la liste
offerte commence par `affectation{cible:nom,valeur:appel}` (« x = f(…) »), `si{condition:opération_unaire}`… (160 options) ; le réseau
désigne une option ; le trou suivant est « l'expression à droite du `=` » (133 gabarits : `⟨nom⟩(⟨nom⟩)`, `⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)`…),
puis chaque feuille (`sorted`, `M`, `key`, `sum`), puis le nom de la variable écrite (`v1` : une variable neuve s'appelle v1, v2…),
et ainsi de suite jusqu'à ce qu'il n'y ait plus de trou. Le réseau ne génère aucun texte : il pointe un élément de la liste.

**Une démonstration** est la solution de référence de la tâche rejouée choix par choix dans ces listes : à chaque trou, la liste offerte
et l'indice de l'option que la référence demande. C'est l'équivalent des plus courts chemins de 2Wiki : on connaît la réponse, on
cherche le chemin qui y mène dans ce que takalaya offre.

## 1. Les démonstrations (pas 1) — fait

### 1.1 Comment une référence devient une suite de choix

L'environnement du marcheur (`demonstrations.Environnement`) reprend les trous et les états du solveur de C3 (`solveur.Solveur`) avec
trois changements : les listes sont coupées plus large (instruction 160 options, gabarit 128 + les étages de repli, nom 64, attribut
96 + les membres lus par `dir`, littéral 48), les bornes sont plus hautes (16 instructions, 4 blocs imbriqués, 8 étages imbriqués), et
quatre manques du solveur sont comblés (§1.3).

Pour décomposer une référence, l'état partiel est rendu en texte, les trous restants écrits `__hK__` (expression, nom, littéral,
attribut, mot-clé) ou `__bK__` (la suite d'un bloc), et ce texte est **apparié** à l'arbre `ast` de la référence, nœud à nœud. Cas
réel (MBPP 12, `result = sorted(M, key=sum)` puis `return result`) : après le premier choix, le partiel est `__h2__ = __h1__` suivi de
`__b3__` ; l'appariement lie `__h1__` à `sorted(M, key=sum)`, `__h2__` à `result`, `__b3__` à `[return result]`. Le trou courant
(`__h1__`, une expression) doit donc produire `sorted(M, key=sum)` : son gabarit entier `Call(func=Name,args=Name,keywords=keyword(
value=Name))` s'il est dans la liste, sinon son étage `Call(func=?,args=?,keywords=keyword(value=?))` (un nœud, enfants en trous). Une
variable neuve de l'environnement (`v1`) est appariée une fois pour toutes au nom de la référence (`result`) ; un paramètre ne peut pas
l'être (l'environnement offre le paramètre lui-même). Le programme rejoué est contrôlé deux fois : même arbre que la référence aux noms
neufs près, puis exécuté dans le bac avec les 3 assertions (vert exigé).

### 1.2 Chiffres

**MBPP full** (971 tâches à référence verte) : **748 décomposées** — train 278 / 372, validation 72 / 90, prompt 6 / 10, **test 392 / 499
(78,6 %)**. C2 donnait 437 / 499 (87,6 %) exprimables à N = ∞ ; l'écart (45 tâches) vient de ce que la couverture de C2 compte des
choses que l'environnement n'écrit pas (fonctions d'aide et constantes au niveau du module, `import x as y`, `try`, `a = b = 0`, imports
de plusieurs noms) et des bornes (16 instructions, 4 blocs).

Longueur : **26 choix en médiane par tâche** (test 25, de 5 à 167). Rang du choix de la référence dans sa liste : **médiane 2 ; rang 1
47,4 % des choix ; dans les 5 premiers 77 %**. Aucune tâche de train n'a tous ses choix au rang 1 (une seule de validation) : le tuteur
seul, pris au premier rang partout, n'écrit aucune référence.

Par sorte (les 24 981 choix des 748 décompositions ; « taille » = taille médiane de la liste offerte) :

| sorte | choix | rang 1 | 5 premiers | taille |
|---|---|---|---|---|
| expression (gabarit ou étage) | 8 505 | 50,9 % | 70,4 % | 133 |
| nom lu | 6 448 | 32,3 % | 79,7 % | 64 |
| instruction | 5 251 | 52,9 % | 71,6 % | 160 |
| littéral | 2 247 | 37,6 % | 87,6 % | 41 |
| nom écrit (cible) | 1 775 | 84,3 % | 99,2 % | 3 |
| attribut | 277 | 35,0 % | 64,6 % | 96 |
| opérateur augmenté | 174 | 77,6 % | 90,2 % | 13 |
| nom lu après `+=` | 157 | 15,9 % | 92,4 % | 4 |
| module, nom importé, mot-clé | 147 | 17 à 82 % | 70 à 100 % | 26 à 96 |

Ce qui empêche les 223 autres : un littéral absent de la liste 105 (des expressions régulières, `13.12`, `'Invalid Input'` : comme C2),
un nom ou une constante au niveau du module 54, la borne de 16 instructions 16, une instruction absente 15 (`try`, une fonction
imbriquée, `del`, `a = b = 0`), `import … as …` 9, 4 blocs imbriqués 5, le reste 19.

**Jeu du corpus avec entrées / sorties** (255 fonctions de C2) : 69 décomposées (vertes à leurs assertions enregistrées) ; 17 autres sont
rejouées mais rouges (leur mini-module de contexte manque à l'exécution).

**Fonctions courtes du corpus** (jeu `corpus-court`, neuf) : 30 222 fonctions de premier niveau du côté train (bibliothèque standard,
paquets tiers, CommitPackFT train) ont au plus 6 instructions ; 12 000 tirées (empreinte de l'identifiant), énoncé = première phrase de
la docstring, aucun test, contexte = les imports du module et un talon par nom défini au niveau du module. **1 886 décomposées (15,7 %),
36 376 choix** ; les autres manquent un attribut (3 064 : objets de type inconnu), une instruction (2 273 : `raise`, `try`, `with`…),
un littéral (2 163) ou un nom (1 875). Ces démonstrations ne sont pas vérifiées par des tests (rejeu exact seulement).

### 1.3 Ce que l'environnement ajoute au solveur de C3

- **Les étages qui ne se construisaient pas** : `ListComp(elt=?,generators=?)` (le générateur n'est pas une expression) est offert avec
  la forme du générateur fixée (les 3 plus comptées à la place, `comprehension(target=?,iter=?)`…) ; `Call(…,keywords=?)` devient
  `keywords=keyword(value=?)`. Avant : 34 références bloquées (`[list(ele) for ele in …]`, `sorted(M, key=sum)`).
- **Le repli de la grammaire** : les 200 étages les plus comptés toutes places confondues sont offerts à toute place où ils manquent, avec
  un score 1 000 fois plus bas (`BinOp[^](left=?,right=?)`, vu 150 fois, manquait à `Assign.value`).
- **Les membres d'un module ou d'un type natif par `dir`** (modules sûrs de la bibliothèque standard) : `cmath.phase`, `dict.fromkeys`.
- **`d[k] += 1`** (affectation augmentée sur un accès indicé : 13 références de MBPP) : la cible devient un trou d'expression.
- Deux défauts du solveur trouvés en chemin : un opérateur augmenté `-` était rendu `(-)=` (programme illisible ; le solveur de C3 ne
  pouvait donc jamais écrire `x -= …`) ; le trou `nom_importe` lisait le module comme une chaîne alors que c'est un couple (exception
  dès qu'un `from … import …` est choisi). Corrigés dans l'environnement du marcheur, pas dans `solveur.py` (le solveur reste celui des
  mesures de C3).

## 2. Le réseau et l'imitation (pas 2) — fait

### 2.1 Ce que le réseau lit et comment il désigne

À chaque trou, le réseau (`marcheur.Marcheur`, **2,9 M de paramètres**, d = 160, 4 couches de transformeur, vocabulaire haché de 8 192
jetons) reçoit :
- **le contexte**, une suite de jetons : la sorte du trou (`nom`), sa place (`BinOp.left`), l'énoncé, la signature et les 3 assertions,
  puis le programme partiel où le trou courant est marqué `⟨?⟩` et les autres `⟨_⟩` (fenêtre de 224 jetons centrée sur le trou). Cas
  réel (MBPP 17, troisième trou) : `return ⟨?⟩ * ⟨_⟩` ;
- **chaque option** : son texte découpé en jetons (`BinOp [ * ] ( left = Name , right = Constant : int )`, `len`, `'abc'`) et 9 traits :
  le log-score du tuteur, l'écart au premier de la liste, le rang, « premier de la liste », « déjà écrit dans le programme », « écrit
  dans l'énoncé ou les tests », « paramètre », « variable neuve », « fin de bloc ».

Le score d'une option = un MLP sur (le vecteur de l'option, ce que l'option lit dans le contexte par attention, le produit avec la
requête) **plus le log-score du tuteur multiplié par un poids appris par sorte de trou** : le réseau n'apprend que la correction du
tuteur (PLAN-TUTEUR §5.3). La requête est le vecteur du jeton `<cls>` et celui du jeton `⟨?⟩` (le trou lui-même). Sans le vecteur du
trou, le réseau n'apprenait presque rien : sur 600 pas, 57 % de choix justes sur ces mêmes pas après 40 passages (le tuteur seul : 46 %) ;
avec, 84 %.

Le score du tuteur est une information que le réseau ne voit pas autrement (les comptes du corpus et de MBPP train) : c'est la condition
mise par G2b pour qu'un tuteur aide.

### 2.2 Données et entraînement

Imitation (entropie croisée sur l'option de la référence) : **train = MBPP train + prompt + jeu du corpus côté train (353 tâches,
11 406 pas)**, arrêt sur MBPP validation (72 tâches, 2 665 pas), mesure sur MBPP test (392 tâches décomposées, 12 953 pas). 30 passages,
AdamW, taux 10⁻³ (cycle unique), 30 s par passage sur la carte. Le modèle gardé est celui de la meilleure précision sur la validation
(passage 11) : `poc/data/modeles/marcheur-code-3m.pt`.

Variante avec les 1 886 fonctions courtes du corpus en plus (2 239 tâches, 47 782 pas, 15 passages) : `marcheur-code-3m-corpus.pt`.

### 2.3 La précision du choix par sorte (guidé)

« Guidé » veut dire : à chaque pas, le réseau reçoit l'état exact de la référence (les choix d'avant sont ceux de la référence, pas les
siens), et on regarde si son option de rang 1 est celle de la référence. Le tuteur seul « choisit » son option de rang 1. Lecture de la
ligne « nom lu » : sur les 3 322 noms lus des 392 références de test décomposées, le réseau met le bon en tête 42,6 % du temps, le
tuteur 33,2 %.

**MBPP test, 392 tâches, 12 953 pas** (modèle `marcheur-code-3m`) :

| sorte | pas | réseau | tuteur seul | réseau sans tuteur (ablation) |
|---|---|---|---|---|
| expression | 4 463 | 51,6 % | 50,6 % | 50,8 % |
| nom lu | 3 322 | 42,6 % | 33,2 % | 47,1 % |
| instruction | 2 697 | 52,7 % | 52,0 % | 45,5 % |
| littéral | 1 157 | 46,2 % | 39,1 % | 49,2 % |
| nom écrit | 936 | 83,8 % | 83,8 % | 83,8 % |
| attribut | 121 | 38,0 % | 40,5 % | 24,8 % |
| opérateur augmenté | 99 | 72,7 % | 72,7 % | 70,7 % |
| les autres (module, import, `+=`, mot-clé) | 158 | 50 à 80 % | 19 à 80 % | 38 à 80 % |
| **tous** | 12 953 | **51,4 %** | **47,6 %** | **50,9 %** |

Validation : 52,8 % (tuteur 47,7 %). Le réseau ne retient pas non plus ses propres données d'entraînement : 50,3 % sur les pas de train
(tuteur 45,7 %).

L'**ablation sans tuteur** (`marcheur-code-3m-sans-tuteur` : ni le log-score ni le rang de l'option ne sont donnés ; le réseau voit
encore la liste, qui est déjà le travail du tuteur) fait presque autant (50,9 %) : le score du tuteur aide sur l'instruction (+7 points)
et l'attribut (+13), il gêne sur les noms et les littéraux (−4 et −3), où le réseau sans lui suit mieux le contexte.

**Avec les 1 886 fonctions courtes du corpus en plus** (`marcheur-code-3m-corpus`, 4 fois plus de pas) : 50,5 % sur le test, 51,4 % sur
la validation — rien de gagné ; l'instruction baisse (48,5 %) : le corpus n'écrit pas comme MBPP (la même observation que C2 sur les
comptes : le style du domaine compte plus que la taille).

**Lecture.** Le réseau gagne 4 points sur le tuteur en moyenne, et ces 4 points sont sur les feuilles (nom, littéral) ; sur la structure
(instruction, gabarit), qui décide de ce que fait le programme, il ne fait pas mieux que l'ordre des comptes. Avec 353 tâches
d'entraînement, la relation « énoncé → forme du programme » ne s'apprend pas ; elle ne s'apprend pas non plus avec 1 886 fonctions d'un
autre domaine.

## 3. La boucle fermée sur MBPP test (pas 2, suite) — fait

### 3.1 Le protocole

Les 499 tâches de MBPP test à référence verte, protocole A (l'énoncé, la signature et les 3 assertions visibles). Pour chaque tâche :
1. **recherche en faisceau de largeur B** : à chaque pas, chaque état du faisceau est prolongé par ses B meilleures options (somme des
   log-probabilités du réseau), et les B meilleurs prolongements sont gardés ; un état sans trou est un programme complet et sort du
   faisceau ; la recherche s'arrête quand le faisceau est vide ou que 4 B programmes sont sortis. B = 1 est le choix glouton ;
2. **filtre** : les programmes complets, dans l'ordre de leur log-probabilité, sont exécutés dans le bac avec les 3 assertions ; le
   premier vert est la réponse ; le nombre de programmes exécutés jusque-là est le **budget consommé** ;
3. **juge final** (comme C3) : la réponse est **juste** quand elle passe les assertions « challenge » de la tâche (s'il y en a) ET
   qu'elle rend la même valeur que la référence sur les entrées voisines (juge par différence, `juge.py`). Cas réel d'un vert qui n'est
   pas juste (MBPP 404, « find minimum of two numbers ») : `b += 1` / `v1 = 1` / `v2 = v1 + 1` / `return a` passe les 3 assertions
   (le plus petit est toujours le premier argument) et rend `a` quand la référence rend `b` sur `minimum(5, 3)`.

**Un défaut de la première mesure, corrigé** : deux chemins mènent souvent au même programme partiel (le gabarit entier
`Call(func=Name,args=Name)`, ou l'étage `Call(func=?,args=?)` puis `Name` et `Name`) ; le faisceau se remplissait de copies du même
programme — à B = 8, le marcheur ne sortait qu'**1 programme distinct en médiane**. Le faisceau garde maintenant un seul état par
programme partiel (le plus probable) : 34 programmes distincts en médiane à B = 8. Les chiffres ci-dessous sont ceux du faisceau
dédoublonné ; ceux d'avant sont dans `…boucle-test.bilan.json` (marcheur B = 32 : 10 justes ; tuteur seul : 9).

Quatre systèmes, mêmes listes, même faisceau, même filtre, même juge :
- **tuteur seul** : le faisceau suit les log-scores du tuteur (aucun réseau) ;
- **marcheur** : le réseau de §2 (`marcheur-code-3m`, 2,9 M) ;
- **marcheur sans tuteur** : l'ablation de §2.3 ;
- **témoin texte** (§5) : un modèle de langue de 3,5 M qui écrit le corps jeton par jeton, même faisceau sur les jetons.

### 3.2 Chiffres

Lecture de la case « marcheur, B = 32 » : 15 tâches sur 499 ont un programme vert aux 3 assertions parmi ceux du faisceau ; 11 de ces
programmes sont justes (challenge et différence) ; 60 programmes ont été exécutés en médiane par tâche.

| système | B = 1 | B = 8 | B = 32 | B = 128 |
|---|---|---|---|---|
| tuteur seul | 0 vert · 0 juste (1) | 9 · 9 (33) | 12 · 11 (139) | 18 · 14 (509) |
| **marcheur** (2,9 M) | 0 · 0 (1) | **10 · 10** (34) | **15 · 11** (60) | **18 · 15** (163) |
| marcheur sans tuteur | — | 2 · 1 (35) | 11 · 10 (142) | — |
| témoin texte (3,5 M) | 0 · 0 (1) | 0 · 0 (32) | 1 · 1 (129) | — |

(Entre parenthèses : programmes exécutés en médiane par tâche ; un programme qui ne s'analyse pas compte comme exécuté.)

**Le solveur sans réseau de C3** (meilleur d'abord dans les listes coupées à 10, mêmes tuteurs) sur les mêmes 499 tâches : justes à
10 / 100 / 1 000 / 10 000 programmes : **10 / 16 / 27 / 38**. À budget égal en programmes : le marcheur à B = 128 a 14 justes parmi
les tâches résolues en au plus 100 programmes (le solveur : 16) et 15 au total pour 163 programmes en médiane (le solveur : 27 à 1 000).
Le marcheur ne dépasse pas 4 B programmes par tâche (512 à B = 128) ; il n'atteint pas les budgets de 1 000 et 10 000 où le solveur
trouve ses 11 et 22 justes suivants.

**Ce qui est résolu** : les 15 justes du marcheur à B = 128 sont des corps d'une ou deux instructions — `sorted(x)` (7 tâches de tri :
shell, comb, pancake, merge, counting, heap), `min(…)` / `max(…)` (5), `len(str1)`, `tup.count(x)`, `string.split()`. 12 sont aussi
parmi les 38 du solveur ; 3 ne le sont pas (MBPP 443, 45, 62, toutes `min(…)`), dont une est un faux juste du juge par différence :
MBPP 45, « find gcd of the given array elements », rendu `min(l)` — les entrées voisines des tests (`[2, 4, 6, 8, 16]` retourné,
tronqué, doublé) ont toutes leur plus grand diviseur commun égal à leur minimum. Les 14 justes du tuteur seul sont les mêmes, sauf
MBPP 443 et 62 (marcheur seul) et MBPP 477 (tuteur seul).

### 3.3 Lecture

1. **Le réseau ne fait pas mieux que l'ordre du tuteur en boucle fermée** : 10 contre 9 à B = 8, 11 contre 11 à B = 32, 15 contre 14 à
   B = 128, et ce sont les mêmes tâches. Les 4 points de précision guidée (§2.3) sont sur les feuilles ; ce qui décide de la réussite est
   la structure (instruction et gabarit), où le réseau égale le tuteur.
2. **Il est plus économe** : à B = 128, 163 programmes en médiane contre 509 pour le tuteur seul, pour autant de justes — ses
   probabilités sont plus concentrées, le faisceau sort moins de programmes avant de se vider.
3. **Le score du tuteur compte quand le faisceau est étroit** : sans lui, le marcheur tombe à 1 juste à B = 8 (10 avec) ; à B = 32 il
   rattrape (10).
4. **Le témoin texte n'écrit presque jamais un programme qui s'analyse** (12 % au choix glouton) ; 1 juste à B = 32. À taille et
   données égales, « takalaya propose, le réseau choisit » donne 11 justes, « le réseau écrit » 1 ; mais l'essentiel des 11 vient des
   listes et de leur ordre (le tuteur seul en fait autant), pas du réseau.
5. **Ni le marcheur ni le tuteur seul en faisceau n'égalent le solveur** à budget égal ou supérieur (27 à 1 000) : la recherche
   meilleur d'abord sur les listes coupées à 10 explore mieux qu'un faisceau dans des listes de 160 options.

## 4. Le renforcement par les tests (pas 3) — fait, sans effet

**Ce qui a été fait** (`entrainer.py renforcer`, modèle `marcheur-code-3m-rl.pt`) : sur les 372 tâches de MBPP train (comptes du domaine
refaits sans la tâche, comme les démonstrations), 2 passages. Par tâche : (a) 2 trajectoires tirées selon la politique, récompense 1 si
le programme passe les 3 assertions visibles, 0 sinon, REINFORCE avec la moyenne comme ligne de base ; (b) **l'auto-imitation** : le
faisceau B = 32 est lancé, et le plus probable de ses programmes verts aux assertions visibles est imité comme une démonstration (c'est
la récompense par les tests rendue utilisable quand les tirages ne trouvent rien) ; (c) un lot de 32 pas des démonstrations de MBPP
garde l'imitation (poids 0,5). Les assertions « challenge » et le juge par différence ne sont jamais lus pendant l'entraînement.

**Chiffres** : tirages verts 1 sur 744 au premier passage, 0 sur 744 au second ; tâches de train avec un vert dans le faisceau :
**16 sur 372 aux deux passages** (4,3 %). MBPP test, guidé : 51,3 % (avant : 51,4 %) ; boucle fermée B = 8 : **10 justes** (avant 10),
B = 32 : **11 justes** (avant 11), 133 programmes en médiane (avant 60).

**Lecture** : la récompense est trop rare pour apprendre. Un tirage selon la politique a une chance sur 744 de passer les tests ; le
faisceau en trouve dans 16 tâches de train sur 372, et ce sont les mêmes corps d'une ou deux instructions (`sorted`, `min`, `len`) que le
réseau écrit déjà. Le renforcement ne donne rien tant que la politique de départ ne réussit pas une part notable des tâches — sur 2Wiki
elle partait de 47 %.

## 5. Le témoin texte (pas 4) — fait

**Ce qu'il est** (`temoin_texte.py`) : le transformeur décodeur du témoin des commits (`temoin/reseau.py`), à la taille du marcheur
(d 192, 6 couches, 4 têtes : **3,46 M de paramètres** ; le marcheur : 2,9 M), avec le découpage en jetons du témoin des commits (BPE de
4 096 jetons appris sur CommitPackFT). Il lit `<msg> énoncé <chemin> les 3 assertions <code> def f(…):⏎` et écrit le corps jeton par
jeton jusqu'à `<fin>`. **Mêmes données que le marcheur** : les 353 références d'entraînement que l'environnement décompose (MBPP train +
prompt + jeu du corpus), relues par `ast` comme l'environnement les voit (imports du module en tête du corps) ; arrêt sur MBPP validation
(perte minimale au passage 13 : 2,68 nats par jeton, entraînement 1,58 ; au passage 60 l'entraînement est à 0,005 : il apprend le train
par cœur). **Même faisceau** (sur les jetons, B = 1, 8, 32, 4 B programmes au plus), **même filtre, même juge**.

**Ce qu'il écrit** : au choix glouton, 58 programmes sur 492 s'analysent (12 %) ; les autres sont du texte de Python mal formé
(MBPP 12 : `result = [ele for x in list(x, list(x, list(x)`). Le marcheur écrit toujours un programme qui s'analyse (les listes ne
contiennent que des formes permises).

**Résultat** : B = 1 : 0 ; B = 8 : 0 ; **B = 32 : 1 juste** (MBPP 242, `return len(str1)`, au 6ᵉ programme essayé ; 129 programmes
essayés en médiane).

## 6. Deux cas concrets

### 6.1 Une tâche résolue par le marcheur et pas par le tuteur seul — MBPP 118

Énoncé (tel quel dans MBPP, avec ses débris de lien) : « [link text](https:// …)write a function to convert a string to a list. »,
`def string_to_list(string):`, `assert string_to_list("python programming")==['python','programming']` et deux autres. Programme rendu
au faisceau B = 32, vert au 10ᵉ programme essayé, juste par différence :

```
def string_to_list(string):
    v1 = string.split()
    return v1
```

Chaque pas : la taille de la liste offerte, les 3 options que le réseau met en tête, le choix, son rang dans la liste du tuteur et dans
l'ordre du réseau, la probabilité que le réseau lui donne.

| trou | taille | 3 premières du réseau | choix | rang tuteur | rang réseau | p réseau |
|---|---|---|---|---|---|---|
| instruction | 160 | `affectation{cible:nom,valeur:appel}`, `…valeur:littéral}`, `…valeur:opération_binaire}` | `affectation{cible:nom,valeur:appel}` | 1 | 1 | 0,19 |
| expression | 133 | `Call(func=Name,args=Name)`, `Call(func=?,args=?)`, `Call(func=?,args=?,args=?)` | `Call(func=Attribute(value=Name))` | 2 | 5 | 0,05 |
| nom | 64 | `string`, `string_to_list`, `list` | `string` | 1 | 1 | 0,98 |
| attribut | 96 | `split`, `join`, `text` | `split` | 3 | 1 | 0,27 |
| expression | 3 | `Name*`, `Name`, `Name-` | `Name*` | 1 | 1 | 0,99 |
| nom écrit | 2 | `v1`, `string` | `v1` | 1 | 1 | 0,97 |
| instruction | 160 | `renvoi{valeur:nom}`, `affectation{…:appel}`, `boucle_pour{…}` | `renvoi{valeur:nom}` | 1 | 1 | 0,37 |
| expression | 3 | `Name`, `Name*`, `Name-` | `Name` | 1 | 1 | 1,00 |
| nom | 64 | `v1`, `string`, `NotImplemented` | `v1` | 1 | 1 | 0,74 |
| instruction | 160 | `⟨fin⟩`, `affectation{…}`, `renvoi{…}` | `⟨fin⟩` | 1 | 1 | 0,99 |

Le pas qui décide est l'attribut : le tuteur range `split` 3ᵉ (après deux attributs plus fréquents sur un `str` dans le corpus) ; le
réseau le met 1ᵉʳ (le mot « list » de l'énoncé et la sortie `['python','programming']` des tests). Le gabarit de l'appel reste un pas
faible (rang 5 du réseau, probabilité 0,05) : c'est le faisceau qui le garde.

### 6.2 Une tâche ratée — MBPP 12 (« sort a given matrix in ascending order according to the sum of its rows »)

Référence `result = sorted(M, key=sum)` / `return result` (décomposable). Le premier programme du faisceau est
`v1 = sorted(sorted)` / `return v1` ; aucun programme vert parmi ceux du faisceau. Les pas où le réseau, guidé sur la référence, ne met
pas l'option de la référence en tête :

| trou | ligne du programme partiel | option de la référence (rang tuteur, rang réseau) | tête du réseau |
|---|---|---|---|
| expression | `⟨_⟩ = ⟨?⟩` | `Call(func=?,args=?,keywords=keyword(value=?))` (35, 17) | `Call(func=Name,args=Name)` |
| nom | `⟨_⟩ = (⟨?⟩(⟨_⟩, ⟨_⟩=⟨_⟩))` | `sorted` (2, 2) | `range` |
| nom | `⟨_⟩ = (sorted(⟨?⟩, ⟨_⟩=⟨_⟩))` | `M` (1, **37**) | `sorted` |
| expression | `⟨_⟩ = (sorted(M, key=⟨?⟩))` | `Name` (1, 2) | `Lambda[1](body=?)` |
| nom | `⟨_⟩ = (sorted(M, key=⟨?⟩))` | `sum` (3, 3) | `sorted` |

Où ça casse : (1) la forme « appel avec un mot-clé » n'est que 35ᵉ chez le tuteur et 17ᵉ chez le réseau (le gabarit entier
`Call(func=Name,args=Name,keywords=keyword(value=Name))` n'est pas dans la liste à cette place ; il faut passer par l'étage) ; (2) le
réseau a appris à **reprendre un nom déjà écrit** (le trait « déjà écrit dans le programme ») : à l'argument de `sorted`, il propose
`sorted` lui-même et relègue le paramètre `M` au 37ᵉ rang, alors que le tuteur le met 1ᵉʳ. C'est l'erreur qui donne `sorted(sorted)`.

Même chose sur MBPP 17 (`perimeter = 4 * a`) : l'instruction `affectation{…:opération_binaire}` est 3ᵉ pour le réseau, le gabarit
`BinOp[*](left=Constant:int,right=Name)` 27ᵉ (20ᵉ chez le tuteur), le littéral `4` 6ᵉ ; le faisceau rend `return range(a)`.

## 7. Synthèse

1. **Démonstrations** : 748 références de MBPP décomposées en choix des listes (test 392 / 499, 78,6 % ; C2 donnait 87,6 % exprimables,
   l'écart vient de ce que l'environnement n'écrit pas : fonctions d'aide, `import … as`, `try`) ; 26 choix par tâche en médiane ; le
   choix de la référence est au rang 1 de sa liste 47 % du temps, rang médian 2. Plus 69 fonctions du jeu du corpus et 1 886 fonctions
   courtes du corpus (sans tests).
2. **Précision du choix (guidé, MBPP test)** : réseau 51,4 %, tuteur seul 47,6 % ; le gain est sur les noms (+9 points) et les littéraux
   (+7), nul sur l'instruction et le gabarit. Sans le score du tuteur : 50,9 %. Avec 4 fois plus de pas (corpus) : 50,5 %.
3. **Boucle fermée, MBPP test, justes (challenge et différence)** : marcheur 0 / 10 / 11 / 15 à B = 1 / 8 / 32 / 128 ; tuteur seul
   0 / 9 / 11 / 14 ; témoin texte 0 / 0 / 1 ; solveur de C3 10 / 16 / 27 / 38 à 10 / 100 / 1 000 / 10 000 programmes.
4. **Renforcement par les tests** : sans effet (10 / 11 justes avant et après) ; 16 tâches de train sur 372 donnent un vert.
5. **Réponse à la question du plan** (« takalaya propose, le réseau choisit » contre « le réseau écrit », à taille et données égales) :
   **11 contre 1 à B = 32**. Mais le réseau n'ajoute rien à l'ordre des comptes en boucle fermée : c'est la liste fermée et ordonnée qui
   fait la différence avec le texte, pas le choix appris. Avec 353 tâches d'entraînement, le réseau n'apprend pas la relation entre
   l'énoncé et la forme du programme ; tout ce qui est résolu est un corps d'une ou deux instructions dont la forme est la plus comptée.

**Ce qui n'est pas fait** : le marcheur en recherche meilleur d'abord jusqu'à 1 000 et 10 000 programmes (le faisceau s'arrête à 4 B ;
une recherche guidée par le réseau coûterait un passage du réseau par état développé, environ 600 000 par tâche dans le solveur) ;
HumanEval ; le protocole B.

**Les suites que les chiffres désignent** : (1) la structure se décide sur l'énoncé, et 353 exemples ne suffisent pas — il faut soit
beaucoup plus de tâches spécifiées du même domaine, soit un tuteur de structure qui lit l'énoncé (« sort » → `sorted`, « count » →
`.count`) ; (2) le trait « déjà écrit dans le programme » fait reprendre un nom au lieu d'un paramètre (`sorted(sorted)`, §6.2) : à
retirer ou à restreindre aux variables locales ; (3) la recherche meilleur d'abord du solveur avec le score du réseau ajouté à celui du
tuteur, plutôt qu'un faisceau.

## 8. Fichiers, commandes, commits

- Code : `poc/code_sachable/demonstrations.py` (environnement, appariement, décomposition, jeu `corpus-court`), `marcheur.py` (réseau,
  traits, faisceau, tirage), `entrainer.py` (`imiter`, `guide`, `boucle`, `renforcer`), `temoin_texte.py` (`entrainer`, `boucle`),
  `cas.py` (les tableaux du §6) ; tests `poc/tests/test_marcheur_code.py` (4).
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m code_sachable.demonstrations --jeu mbpp-full --cotes train validation
  prompt test` (150 s) ; `… --preparer-corpus-court 12000` puis `… --jeu corpus-court --cotes train --sans-verifier --part k/3` (3 × 40 s) ;
  `./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.entrainer imiter --nom marcheur-code-3m --lr 1e-3` (15 min) ;
  `… entrainer boucle --nom marcheur-code-3m --largeurs 1 8 32 --ouvriers 2` (≈ 25 min ; sans `--nom` : le tuteur seul) ;
  `… entrainer renforcer --nom marcheur-code-3m --sortie marcheur-code-3m-rl --epoques 2 --tirages 2 --faisceau 32 --lr 1e-4` (100 min) ;
  `… temoin_texte entrainer` puis `… temoin_texte boucle --ouvriers 2` ; `… cas --resolue mbpp/118 --ratee mbpp/12 --resultats …`.
- Données : `poc/data/connaissance/c4/` — `demonstrations-mbpp-full-train+validation+prompt+test.jsonl` (+ `.bilan.json`),
  `demonstrations-corpus-io-…`, `taches-corpus-court.jsonl`, `demonstrations-corpus-court-train.part{0,1,2}.jsonl`
  (`demonstrations-mbpp-full-train.jsonl` est un premier essai sur 80 tâches, périmé). Modèles : `poc/data/modeles/marcheur-code-3m.pt`,
  `-3m-corpus.pt`, `-3m-sans-tuteur.pt`, `-3m-rl.pt`, `-temoin-3m.pt` (`essai-rl.pt` : essai de 6 tâches). Mesures :
  `poc/data/mesures/marcheur-code-*.json` (imitation, guidé, renforcement) et `poc/data/mesures/marcheur-code/*.jsonl` +
  `.bilan.json` (boucles fermées ; `…-dedoublonne` = faisceau dédoublonné, les chiffres du §3).
- Commits : 00b6460 (pas 1–2 : démonstrations, réseau, faisceau, témoin, corpus-court), bb7d577 (requête au trou, faisceau dédoublonné,
  auto-imitation, cas ; rapport §0–1), 126fb7d (résultats, ablation, renforcement, rapport, état du plan).
