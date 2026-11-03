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
