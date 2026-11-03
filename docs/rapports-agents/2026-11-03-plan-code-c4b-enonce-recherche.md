# C4 suite de PLAN-CODE-CONTRAINTES : le tuteur de l'énoncé, le réseau dans la recherche, le trait « déjà écrit » (3 novembre 2026)

Agent : C4 suite (Opus). Code neuf : `poc/code_sachable/enonce.py` (le tuteur de l'énoncé, levier 1), `poc/code_sachable/recherche.py`
(la recherche meilleur d'abord, avec ou sans le score du réseau, leviers 1 et 2) ; retouches : `marcheur.py` (trait « déjà écrit »,
paramètres anonymisés, dédoublonnage du faisceau ; levier 3), `entrainer.py` (choix du tuteur, du jeu, du trait), `demonstrations.py`
(démonstrations faites avec le tuteur de l'énoncé). Tests : `poc/tests/test_marcheur_code_c4b.py` (un par levier). Données :
`poc/data/connaissance/c4b/` ; modèles `poc/data/modeles/marcheur-code-c4b-*.pt` ; mesures `poc/data/mesures/marcheur-code-c4b/`.
Rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`, `poc/tuteurs/__init__.py`, `counter.py`, `CLAUDE.md` n'a été modifié.

## 0. De quoi il s'agit

**La tâche** est celle de C2 / C3 / C4 : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions
(protocole A de MBPP). Cas réel, MBPP 12 : « Write a function to sort a given matrix in ascending order according to the sum of its
rows. », `def sort_matrix(M):`, `assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])==[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` et deux
autres. La référence de MBPP : `result = sorted(M, key=sum)` puis `return result`.

**Écrire un corps = une suite de choix** dans des listes fermées que donnent les **tuteurs** (C2) : la forme de l'instruction
(`affectation{cible:nom,valeur:appel}`, « x = f(…) »), le **gabarit** de chaque expression (l'expression aux feuilles vidées :
`sorted(M, key=sum)` a le gabarit `Call(func=Name,args=Name,keywords=keyword(value=Name))`, « ⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩) »), puis
chaque feuille (le nom `sorted`, le paramètre `M`, le mot-clé `key`, le nom `sum`). Chaque liste est rangée par un score (les comptes du
corpus et de MBPP train). Le **rang** d'un choix est sa place dans sa liste (1 = premier).

**Le juge** (comme C3 / C4) : un programme est **vert** quand il passe les 3 assertions visibles ; il est **juste** quand il passe aussi
les assertions « challenge » de MBPP (s'il y en a) ET qu'il rend la même valeur que la référence sur des entrées voisines de celles des
tests (le juge par différence de `juge.py` : un entier k remplacé par k − 1, k + 1, 2k…). Un vert qui n'est pas juste est **dégénéré**.
Le **budget** est le nombre de programmes complets exécutés avant le premier vert.

**Le point de départ (C4)** : sur les 499 tâches de MBPP test, le solveur de C3 (recherche meilleur d'abord, sans réseau) a 10 / 16 /
27 / 38 justes à 10 / 100 / 1 000 / 10 000 programmes ; le marcheur (réseau de 2,9 M qui choisit dans les listes) en faisceau a 10 / 11 /
15 justes à B = 8 / 32 / 128, autant que le tuteur seul (9 / 11 / 14). Trois leviers étaient désignés :
1. un tuteur de structure qui lit l'énoncé (le gabarit de la référence n'est dans les 20 premiers de sa liste que 79,7 % du temps) ;
2. le score du réseau dans la recherche meilleur d'abord, au lieu du faisceau ;
3. le trait « déjà écrit » restreint aux variables locales (MBPP 12 : le réseau propose `sorted(sorted)`).

**Ce qui en sort, en une ligne par levier** (le détail suit) : (1) le tuteur de l'énoncé fait passer le solveur de C3 de 38 à **54
justes** sur MBPP test (de 27 à 42 à 1 000 programmes) ; (2) le score du réseau dans la recherche meilleur d'abord ajoute peu (27 → 28
justes à 1 000 programmes sur les listes de C2, 41 → 45 sur celles du tuteur de l'énoncé) ; (3) le trait restreint ne change rien, la cause du `sorted(sorted)` était le jeton « M » du
paramètre. Ensemble (tuteur de l'énoncé + réseau, λ = 1) : 45 justes à 1 000 programmes contre 27 pour C3 ; sur HumanEval le
solveur passe de 5 à 8 justes. En chemin, deux défauts du code de C4 trouvés et corrigés : le dédoublonnage des programmes partiels jetait tous les
`return a ⊕ b` (§2.2) ; le trou « nom importé » arrêtait le solveur de C3 dès qu'un `from … import …` entrait dans ses listes (§1.4).

## 1. Levier 1 — le tuteur de structure qui lit l'énoncé — fait

### 1.1 Ce qu'il compte

Le tuteur de C2 range chaque liste par des comptes qui ne dépendent pas de la tâche (sauf une règle : un nom qui commence comme un mot
de l'énoncé passe devant, « maximum » → `max`). Le tuteur de l'énoncé (`enonce.py`) apprend, sur des paires (énoncé, corps), quelles
choses du corps viennent avec quels mots de l'énoncé.

- **Les mots** d'une tâche : ceux de l'énoncé et du nom de la fonction, en minuscules, de 3 lettres au moins, hors mots grammaticaux
  (« the », « write », « function »…), réduits par une coupe de suffixes (« sorted », « sorting », « sorts » → `sort` ; « reverse »,
  « reversed » → `revers`). MBPP 12 : {sort, matrix, ascend, order, accord, sum, row}.
- **Les événements** d'un corps : une chaîne par chose qu'une liste de tuteur offre — `i:` + la forme d'une instruction
  (`i:affectation{cible:nom,valeur:appel}`), `g:` + le gabarit entier ou l'étage d'une expression (l'**étage** est le gabarit d'un seul
  nœud, enfants en trous : `g:Call(func=?,args=?,keywords=keyword(value=?))`), `n:` + un nom lu qui n'est ni un paramètre ni une variable
  locale (`n:sorted`), `a:` + un attribut (`a:split`), `k:` + un mot-clé (`k:key`), `m:` + un module importé, `l:` + un littéral court
  (`l:4`). La référence de MBPP 12 a 10 événements, dont `n:sorted`, `n:sum`, `k:key`, `g:Call(func=Name,args=Name,keywords=keyword(value=Name))`.
- **Deux sources de paires** : (a) les 383 tâches de MBPP train + prompt (énoncé, référence) ; (b) les **docstrings du corpus** :
  82 425 fonctions du côté train (bibliothèque standard 5 384, paquets tiers 70 629, CommitPackFT train 6 432) qui ont une docstring et
  au plus 30 instructions ; mots = première phrase de la docstring + nom de la fonction ; événements = le corps. Après élagage (mots et
  événements vus dans au moins 3 documents, paires au moins 2 fois) : 6 221 mots, 40 309 événements, 1,13 M de paires comptées (75 s,
  4 processus). Aucune tâche de MBPP validation ou test, aucun fichier de CommitPackFT dev / test n'y entre.
- **Le relèvement** d'un événement e pour les mots W d'une tâche : Σ_{w ∈ W} max(plancher, log[(n(w, e) + α·p(e)) / ((n(w) + α)·p(e))]),
  où n(w) est le nombre de documents dont l'énoncé a le mot w, n(w, e) ceux qui ont aussi l'événement e, p(e) la part des documents qui
  ont e. C'est le log du rapport entre « la probabilité de e quand l'énoncé dit w » (lissée vers p(e) avec la force α) et « la
  probabilité de e en général ». Un mot présent partout ne change rien (rapport 1) ; un événement vu dans moins de 2 documents n'est pas
  relevé (un paramètre, une variable neuve). Exemple réel (MBPP 12, α = 2, plancher 0) : `n:sorted` vu dans 16 tâches de MBPP train,
  relèvement 6,15 sur MBPP train et 5,03 sur le corpus ; `k:key` 3,45 et 5,11 ; le gabarit `⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)` (vu dans 2
  tâches de MBPP train, 770 fonctions du corpus) 5,66 et 3,49 ; `n:len` 0,44 et 3,34.
- **Le score** d'une option devient : score de C2 × exp(β_d · relèvement MBPP + β_c · relèvement corpus), puis la liste est rangée de
  nouveau. Pour un nom, le relèvement est en plus multiplié par la part des noms non locaux lus à sa **place** (la place est le type du
  parent et le champ : `Call.func` = ce qui est appelé, `Call.args` = un argument) : dans le corpus 93 % des noms lus à `Call.func` sont
  des natifs ou des globaux, 10 % à `Call.args`, 5 % à `Return.value`. Sans cette pondération, « sort » relevait `sorted` à toutes les
  places, et à l'argument de `sorted(⟨?⟩, key=…)` (MBPP 12) le tuteur mettait `sorted` devant le paramètre `M` (log-score −0,46 contre
  −1,0) ; nom lu top-1 sur MBPP test : 20,8 % sans, 29,6 % avec (C2 : 28,8 %), couverture inchangée.
- Une tâche de MBPP train n'est jamais comptée pour elle-même (son document est retiré des comptes quand ses listes sont faites).

### 1.2 Le réglage (MBPP validation, 90 tâches)

Grille de 91 réglages (β_d ∈ {0 ; 0,25 ; 0,5 ; 1}, β_c ∈ {0 ; 0,25 ; 0,5 ; 1}, α ∈ {2 ; 5 ; 20}, plancher ∈ {−1 ; 0}), puis β_c ∈ {1,5 ; 2 ;
3} ; critère : part des références exprimables à N = 20 plus à N = 100 (une référence est **exprimable à N** quand chacun de ses choix
est dans les N premiers de sa liste ; c'est la mesure de C2). Retenu : **β_d = 0,5, β_c = 1, α = 2, plancher 0, noms pondérés par la
place** — validation N = 20 : 18,9 → 41,1 %, N = 100 : 72,2 → 80,0 %. Au-delà de β_c = 1 tout redescend (β_c = 3 : N = 20 15,6 %). Le
plancher −1 (laisser les mots abaisser un événement) est toujours moins bon que 0. Fichier : `data/connaissance/c4b/enonce-reglage.json`.

### 1.3 Avant / après : rangs et couverture (MBPP test, 499 tâches ; HumanEval, 164)

Lecture de la ligne « gabarit top-20 » : sur les 3 996 expressions des 499 références, le gabarit entier de la référence est parmi les
20 premiers de sa liste 79,7 % du temps avec le tuteur de C2, 81,4 % avec le tuteur de l'énoncé.

| MBPP test | C2 | énoncé (MBPP train seul) | énoncé (MBPP train + corpus), retenu |
|---|---|---|---|
| exprimable à N = 20 / 100 / ∞ | 19,8 / 69,7 / 87,6 % | 29,5 / 74,6 / 87,6 % | **34,5 / 76,5 / 87,6 %** |
| gabarit top-1 / 5 / 20 | 62,7 / 74,1 / 79,7 | 64,8 / 76,1 / 81,6 | 63,8 / 75,6 / 81,4 |
| instruction top-1 / 5 / 20 | 22,6 / 59,9 / 89,6 | 30,2 / 65,2 / 91,4 | 25,9 / 64,5 / 92,9 |
| nom lu top-1 / 5 / 20 | 28,8 / 79,9 / 98,1 | 30,1 / 80,4 / 98,6 | 29,6 / 79,7 / 98,6 |
| attribut top-1 / 5 / 20 | 30,6 / 64,4 / 91,0 | 41,0 / 71,6 / 90,5 | 23,9 / 68,5 / 90,1 |
| littéral top-1 / 5 / 20 | 35,2 / 78,5 / 92,3 | 33,1 / 84,3 / 92,5 | 31,5 / 85,0 / 92,9 |
| module top-1 / 5 | 24,4 / 68,9 | 54,4 / 78,9 | 53,3 / 76,7 |
| premier manque à N = 20 : gabarit / instruction | 153 / 146 | 142 / 125 | **135 / 104** |

| HumanEval (164) | C2 | énoncé (MBPP train seul) | énoncé (MBPP train + corpus) |
|---|---|---|---|
| exprimable à N = 20 / 100 / ∞ | 11,6 / 67,1 / 84,2 % | 15,2 / 69,5 / 84,2 % | **21,3 / 72,0 / 84,2 %** |
| gabarit top-20 | 76,3 | 78,0 | 78,0 |
| instruction top-5 / 20 | 59,7 / 84,3 | 55,9 / 86,7 | 51,4 / 86,4 |

Lecture :
1. **La couverture à N = 20 passe de 19,8 à 34,5 % sur MBPP test** (99 → 172 tâches), et de 11,6 à 21,3 % sur HumanEval, que ni le
   réglage ni les comptes de MBPP train n'ont vu ; sur HumanEval, les docstrings du corpus font plus de la moitié du gain (15,2 % avec
   MBPP train seul).
2. **Le gabarit ne bouge presque pas** (top-20 +1,7 point) : le gain vient de l'instruction (top-20 89,6 → 92,9 %, premier manque 146 →
   104), des littéraux, des modules et des attributs. Un gabarit est une forme sans mots (`⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)`) : un mot de
   l'énoncé l'annonce rarement, et une liste en compte 133 en médiane — 135 références ont encore un gabarit hors des 20 premiers.
3. **Le premier rang recule pour l'instruction et l'attribut au profit des 5 premiers** : le relèvement fait monter plusieurs options
   que les mots annoncent à la fois (pour MBPP 12, `n:range` reçoit 5,8 sur le corpus, presque autant que `n:sorted`).

### 1.4 Le solveur de C3 avec le tuteur de l'énoncé (MBPP test, 499 tâches)

Le solveur de C3 tel quel (mêmes coupes : 10 instructions, 10 gabarits, 8 noms… ; mêmes bornes : 6 instructions, 2 blocs, 2 étages ;
10 000 programmes, 90 s par tâche), seules les listes changent (`recherche.py --mode solveur --tuteur enonce`). Le solveur de C3 est
rejugé ici avec le même juge (challenge ET différence) : ses 10 / 16 / 27 / 38 restent 10 / 16 / 27 / 38.

Lecture de la colonne 1 000 : 69 tâches ont un programme vert parmi les 1 000 premiers essayés ; 42 de ces programmes sont justes.

| | budget 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| C3 (tuteur de C2) : verts | 10 | 19 | 38 | 73 |
| C3 (tuteur de C2) : **justes** | 10 | 16 | 27 | **38** |
| tuteur de l'énoncé : verts | 13 | 35 | 69 | 108 |
| tuteur de l'énoncé : **justes** | 12 | 25 | 42 | **54** |

**+16 justes à 10 000 programmes (38 → 54), +15 à 1 000 (27 → 42).** 34 tâches justes sont communes ; 20 ne sont trouvées qu'avec le tuteur
de l'énoncé, 4 qu'avec celui de C2 (MBPP 171, 272, 474, 502). Les 20 gagnées sont des corps courts dont l'énoncé nomme l'opération :
« ascii value » → `return ord(k)` (2ᵉ programme), « last digit » → `return n % 10` (655ᵉ), « smallest number in a list » → `min(xs)`,
« remove the duplicates from the given tuple » → `tuple(set(test_tup))`, « replace blank spaces » → `str1.replace(' ', char)`, « kth
element » → `arr[k - 1]`, « median of a trapezium » → `(base2 + base1) / 2`. Le juge en laisse passer de douteux : MBPP 252 (« convert
complex numbers to polar coordinates » → `(numbers, numbers * numbers.imag)`, juste sur les entrées voisines des tests, qui sont des
entiers positifs, faux pour un complexe), MBPP 79 (`len(s) % 2` rend 1 / 0 là où la référence rend True / False). Les verts dégénérés
passent de 34 à 53 : le tuteur de l'énoncé trouve aussi plus vite les programmes qui ne font que passer les tests visibles.

**Un défaut de C3** : le trou « nom importé » de `from … import …` lisait le module comme une chaîne alors que c'est un couple ; le
solveur de C3 n'y arrivait jamais (`import_depuis` hors de ses 10 premières instructions), celui de l'énoncé y arrive, et la première
mesure a perdu deux ouvriers sur trois sur cette exception (163 tâches mesurées sur 499). Corrigé dans le solveur de l'énoncé
(`enonce.solveur_enonce`, pas dans `solveur.py`), les 336 tâches manquantes refaites (`--reprendre`).

### 1.5 Le marcheur avec le tuteur de l'énoncé (choix guidé)

Les références de MBPP sont décomposées de nouveau, choix par choix, dans les listes du tuteur de l'énoncé (`demonstrations.py --tuteur
enonce`, la tâche jamais comptée pour elle-même) : 747 décompositions (C4 : 748), test 391. Le choix de la référence est au rang 1 de sa
liste 42,9 % du temps (C4 : 47,4 %). Le réseau de C4 (2,9 M, mêmes réglages, même graine) est réentraîné sur ces démonstrations :
`marcheur-code-c4b-enonce`.

« Guidé » veut dire : à chaque pas le réseau reçoit l'état exact de la référence, et on regarde si son option de rang 1 est celle de
la référence. MBPP test, 391 tâches, 12 863 pas :

| sorte | pas | C4 : réseau / tuteur de C2 | C4 suite : réseau / tuteur de l'énoncé |
|---|---|---|---|
| expression (gabarit) | 4 392 | 51,6 / 50,6 % | 51,8 / 47,5 % |
| nom lu | 3 313 | 42,6 / 33,2 | 43,2 / 32,5 |
| instruction | 2 689 | 52,7 / 52,0 | 52,7 / 41,5 |
| littéral | 1 162 | 46,2 / 39,1 | 47,7 / 32,5 |
| **tous** | 12 863 | **51,4 / 47,6** | **51,7 / 43,5** |

Le réseau rattrape ce que le tuteur de l'énoncé perd au premier rang (+8 points sur son tuteur, contre +4 en C4), mais n'en fait pas plus
que le réseau de C4 (51,7 contre 51,4 %).

### 1.6 Le marcheur en boucle fermée (faisceau)

**Le faisceau** (C4) : à chaque pas, chaque programme partiel gardé est prolongé par ses B meilleures options, et les B meilleurs
prolongements sont gardés ; au plus 4 B programmes complets sortent, exécutés dans l'ordre de leur probabilité. Mêmes 499 tâches.

Les chiffres sont donnés pour les deux dédoublonnages (§2.2) : « texte » = celui de C4 (deux programmes partiels de même texte n'en font
qu'un, ce qui jette à tort des états), « texte + trous » = corrigé. Lecture de la case « marcheur sur le tuteur de l'énoncé, trait
restreint, texte, B = 32 » : 22 tâches ont un programme vert, 17 sont justes, 129 programmes exécutés en médiane.

| système | texte : B = 8 / B = 32, justes (programmes) | texte + trous : B = 8 / B = 32 |
|---|---|---|
| tuteur de C2 seul | 9 (33) / 11 (139) | 5 (4) / 8 (14) |
| marcheur C4 sur le tuteur de C2 | 10 (34) / 11 (60) | 2 (1) / 10 (18) |
| tuteur de l'énoncé seul | 1 (3) / 8 (14) | 0 (1) / 10 (7) |
| marcheur sur le tuteur de l'énoncé | 9 (33) / 15 (129) | — |
| — trait restreint (`…-locaux`) | 9 (33) / **17** (129) | 6 (5) / **14** (26) |
| — trait restreint + paramètres anonymisés | 9 (33) / 15 (130) | — |

Lecture :
1. **Avec les mêmes conventions, le marcheur sur le tuteur de l'énoncé fait 4 à 6 justes de plus que C4 à B = 32** (texte : 17 contre
   11 ; texte + trous : 14 contre 10), et 4 à 9 de plus que le tuteur de l'énoncé seul : sur ces listes, **le choix appris sert**.
   En C4, sur les listes de C2, il n'ajoutait rien (11 → 11).
2. Le faisceau reste très en dessous de la recherche meilleur d'abord (54 justes, §1.4) : il ne sort que 4 B programmes au plus, et le
   dédoublonnage corrigé, en gardant des états que l'ancien confondait, en fait sortir encore moins (26 programmes en médiane à B = 32
   au lieu de 129).
3. Les tâches gagnées sur C4 sont celles dont l'énoncé nomme la fonction : MBPP 269 (« ascii value » → `ord(k)`), 405 (« check whether
   an element exists within a tuple » → `tuple1 in tuplex`), 436 (« print negative numbers in a list » → une boucle et un test `< 0`).

## 2. Levier 2 — le score du réseau dans la recherche meilleur d'abord — fait

### 2.1 Ce qu'est la recherche

**La recherche meilleur d'abord** (C3) garde une file de programmes partiels ; elle sort toujours le plus probable (somme des
log-scores de ses choix), le prolonge par une option de son trou courant, et exécute chaque programme complet avec les tests visibles
jusqu'au premier vert.

**Avec le réseau** (`recherche.py`, mode `reseau`) : la même recherche, dans l'environnement du marcheur (les listes larges que le réseau
a apprises) ; pour chaque trou le score d'une option i devient c_i = log p_tuteur(i) + λ · log p_réseau(i) — p_tuteur : les scores du
tuteur renormalisés sur la liste, p_réseau : la sortie du marcheur sur les 64 premières options du tuteur ; les K meilleures selon c sont
gardées (K = la coupe du solveur de C3 : 10 instructions, 10 gabarits, 8 noms…) et renormalisées. λ = 0 est le tuteur seul ; λ grand,
le réseau seul. Bornes du solveur de C3 (6 instructions, 2 blocs, 2 étages). Les programmes partiels nouveaux sont passés au réseau par
lots de 64. Cas réel (MBPP 118, « convert a string to a list ») : au trou de l'attribut de `string.⟨?⟩()`, le tuteur range `split` 3ᵉ,
le réseau 1ᵉʳ (probabilité 0,27) ; le score combiné fait monter `split` et les programmes qui l'appellent sortent plus tôt de la file.

### 2.2 Un défaut trouvé en chemin : le dédoublonnage jetait tous les `return a ⊕ b`

Deux chemins mènent souvent au même programme partiel (le gabarit entier, ou l'étage puis ses feuilles) ; C4 n'en gardait qu'un, celui
dont le **texte** partiel venait le premier. Mais le texte ne dit pas tout : après `renvoi{valeur:appel}` et après
`renvoi{valeur:opération_binaire}`, le programme partiel s'écrit pareil (`return ⟨?⟩`), et le trou n'attend pas la même chose (une racine
`Call` ou une racine `BinOp`). Le second était jeté, et avec lui tous les programmes `return a ⊕ b`. Cas réel (MBPP 52, `return b * h`) :
C3 le trouve au 57ᵉ programme ; la recherche avec ce dédoublonnage, au tuteur seul, ne le trouve pas en 10 000 (ses 60 premiers
programmes ne contiennent aucun `return … * …`). La clé porte maintenant le texte ET chaque trou restant (sorte, place, racines
permises) : au tuteur seul, la recherche refait C3 programme pour programme (MBPP 52 : 57, MBPP 12 : 784, MBPP 20 : 447 contre 443).
Le même défaut est dans le faisceau de C4 (`marcheur.faisceau`), corrigé de la même façon (`marcheur.cle_partielle`) ; §1.6 donne les deux
versions. Les premières mesures de ce levier, faites avec l'ancien dédoublonnage (14 justes au lieu de 27 à λ = 0), sont gardées à part
(`mesures/marcheur-code-c4b/dedoublonnage-texte/`) et ne sont pas utilisées.

### 2.3 Le réglage de λ (MBPP validation, 90 tâches, 1 000 programmes)

Lecture de la ligne λ = 1 : 6 tâches de validation ont un programme juste parmi les 100 premiers essayés ; une tâche demande 14 s en
médiane.

| λ | justes à 10 / 100 / 1 000 programmes | secondes par tâche (médiane) | programmes partiels développés (total) |
|---|---|---|---|
| 0 (tuteur seul) | 3 / 5 / 6 | 3,6 | 1,59 M |
| 0,25 | 3 / 5 / 6 | 10,4 | 1,51 M |
| 1 | 3 / **6** / 6 | 14,2 | 1,84 M |

Ce sont les 6 mêmes tâches pour les trois valeurs ; λ = 1 trouve MBPP 569 au 47ᵉ programme (0,25 : 164ᵉ ; 0 : 455ᵉ). **λ = 1 retenu.**

### 2.4 Le résultat (MBPP test, 499 tâches, 1 000 programmes)

Le budget est 1 000 programmes et non 10 000 : avec le réseau, une tâche coûte 14 s en médiane pour 1 000 programmes (le réseau lit chaque
programme partiel : 22 000 en médiane par tâche), soit environ 2 h 20 de calcul par tranche de 1 000 programmes sur les 499 tâches.

| système | verts à 10 / 100 / 1 000 | justes à 10 / 100 / 1 000 | dégénérés | s / tâche |
|---|---|---|---|---|
| solveur de C3 (tuteur de C2) | 10 / 19 / 38 | 10 / 16 / 27 | 11 | — |
| recherche, tuteur de C2, λ = 0 | 10 / 19 / 38 | 10 / 16 / 27 | 11 | 3,8 |
| **recherche, tuteur de C2 + réseau de C4, λ = 1** | 10 / 20 / **46** | 9 / 17 / **28** | 18 | 13,9 |
| recherche, tuteur de l'énoncé, λ = 0 | 14 / 35 / 68 | 13 / 25 / 41 | 27 | 5,3 |
| **recherche, tuteur de l'énoncé + réseau anonymisé, λ = 1** | 15 / 38 / **80** | 12 / 26 / **45** | 34 | 12,0 |

Lecture :
1. **Sur les listes de C2, le réseau dans la recherche meilleur d'abord n'ajoute presque rien** : 27 → 28 justes à 1 000 programmes (+1 ;
   il gagne MBPP 23, 272, 292, 357 et perd 12, 168, 502). Il fait sortir plus de verts (38 → 46), mais 7 des 8 verts en plus sont
   dégénérés : ce que le réseau préfère, ce sont des programmes qui passent les tests visibles, pas des programmes justes.
2. **Sur les listes du tuteur de l'énoncé, il ajoute 4 justes** (41 → 45 ; il en gagne 10 — MBPP 64, 95, 112, 193, 249, 272, 357, 424,
   436, 451 — et en perd 6 — 35, 62, 105, 413, 432, 435), avec la même dérive : 12 verts de plus dont 7 dégénérés.
3. **Le tuteur de l'énoncé fait 14 justes de plus à budget égal** (27 → 41 à λ = 0) ; le réseau, 1 à 4. Le système entier (tuteur de
   l'énoncé + réseau) fait **45 justes à 1 000 programmes, contre 27 pour C3** et 42 pour le solveur de l'énoncé seul (§1.4).

## 3. Levier 3 — le trait « déjà écrit » restreint aux variables locales, puis les paramètres anonymisés — fait

### 3.1 Ce qui a été changé

Un **trait** est un nombre que le réseau reçoit avec chaque option, en plus de son texte. En C4, le trait « déjà écrit » valait 1 pour
toute option dont le texte apparaît déjà dans le programme partiel — `sorted` à l'argument de `sorted(⟨?⟩, key=⟨_⟩)`, mais aussi chaque
paramètre, puisque la ligne `def sort_matrix(M):` fait partie du programme. Restreint (`--deja-ecrit locaux`), il ne vaut 1 que pour une
variable locale déjà liée (v1, v2…, les noms neufs de l'environnement). Le réseau est réentraîné sur les démonstrations du tuteur de
l'énoncé : `marcheur-code-c4b-enonce-locaux` (même graine, mêmes données que `marcheur-code-c4b-enonce`, seul le trait change).

### 3.2 Le trait n'était pas la cause, le jeton du paramètre l'était

Choix guidé, MBPP test : 51,7 % (trait sur tout) contre 51,9 % (trait restreint) ; par sorte, aucun écart de plus de 0,7 point. Sur MBPP 12,
au trou de l'argument de `sorted(⟨?⟩, key=⟨_⟩)`, le paramètre `M` (1ᵉʳ chez le tuteur de l'énoncé) est **28ᵉ pour les deux réseaux**
(37ᵉ pour celui de C4) ; le réseau met devant `sorted`, `sum`, `ord`, `sort_matrix`.

Pour trouver ce qui le relègue, le même pas est présenté au réseau en changeant une chose à la fois :

| ce qui change dans le pas | rang de `M` pour le réseau |
|---|---|
| rien | 28 |
| l'appelé `sorted(` réécrit `fn(` dans le programme | 28 |
| « sort » retiré de l'énoncé | 28 |
| le paramètre renommé `m` | **1** |
| renommé `lst`, `test_list` ou `arr` | **1** |
| renommé `matrix` | 9 |

C'est le jeton du nom qui décide : « M » (une majuscule seule, rare comme paramètre dans MBPP train) fait reculer l'option, quel que soit
le contexte. D'où un second changement, **les paramètres anonymisés** (`--anonyme`) : pour le réseau, le k-ième paramètre s'écrit `pk`
(p1, p2…) dans la signature, le programme et le texte des options — comme les variables neuves s'écrivent déjà v1, v2… ; ses traits
sont calculés sur son vrai nom. Modèle : `marcheur-code-c4b-enonce-anonyme` (trait restreint + paramètres anonymisés).

Sur MBPP 12, `M` (lu `p1`) passe **28ᵉ → 1ᵉʳ**. Sur l'ensemble des noms lus de MBPP test, rangés selon ce qu'ils désignent (choix
guidé ; « tuteur » = l'option de rang 1 du tuteur de l'énoncé) :

| nom de la référence | pas | tuteur | réseau, trait sur tout | trait restreint | restreint + anonymisés |
|---|---|---|---|---|---|
| un paramètre | 1 276 | 37,1 % | 31,0 % | 31,2 % | 29,9 % |
| une variable locale (v1…) | 1 429 | 30,1 | 59,1 | 58,8 | 58,6 |
| un natif, un module, une fonction | 608 | 28,5 | 31,4 | 30,6 | 31,2 |
| tous les pas (toutes sortes) | 12 863 | 43,5 | 51,7 | 51,9 | 51,8 |

Lecture : les trois réseaux choisissent **moins bien que le tuteur quand la référence lit un paramètre** (30–31 % contre 37 %) et bien
mieux quand elle lit une variable locale (59 % contre 30 %). L'anonymisation répare le cas de MBPP 12 sans rien changer en moyenne : le
défaut sur les paramètres n'est pas (seulement) leur nom. En boucle fermée (§1.6), le trait restreint donne 17 justes à B = 32 au lieu de
15, les paramètres anonymisés 15 : des écarts de 2 tâches, de l'ordre de ce qui change d'une variante à l'autre (les paramètres anonymisés
gagnent MBPP 284, 336, 372 et perdent 269, 309, 95). MBPP 12 n'est résolu par aucun faisceau : son gabarit est 9ᵉ pour le réseau.

## 4. HumanEval — les gains tiennent-ils hors de MBPP ?

**Le protocole** (même que MBPP, protocole A) : les exemples de la docstring (`>>> f(3.5)` puis `0.5`, réécrits en assertions) filtrent ;
la fonction `check` du jeu juge, comme les assertions « challenge » de MBPP, plus le juge par différence. Seules les 70 tâches qui ont
des exemples dans leur docstring sont gardées : pour les 94 autres, C2 faisait filtrer par `check` lui-même, qui ne pourrait plus juger.
Aucune tâche de HumanEval n'a servi au réglage ni aux comptes. Solveur de C3, 10 000 programmes, 1 ouvrier.

| HumanEval (70 tâches) | budget 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| solveur de C3 (tuteur de C2) : verts / justes | 3 / 2 | 4 / 3 | 10 / 4 | 16 / **5** |
| solveur de C3, tuteur de l'énoncé : verts / justes | 3 / 3 | 7 / 5 | 9 / 5 | 18 / **8** |

**5 → 8 justes** : le gain tient hors de MBPP, plus petit (les énoncés de HumanEval sont des docstrings longues, et MBPP train n'en a
pas de pareilles ; les comptes du corpus y font la moitié du relèvement, §1.3). Les 3 tâches gagnées : HumanEval 34 (« Return sorted
unique elements in a list » → `return sorted(set(l))`, 4 670ᵉ programme), 60 (« sums numbers from 1 to n » → `return n * (n + 1) // 2`,
5 797ᵉ), 30 (« Return only positive numbers in the list » → `[v1 for v1 in l if range(v1)]`, 33ᵉ : juste pour des entiers, `range`
d'un entier positif n'étant pas vide, mais il lève une exception sur un réel — `check` n'en donne pas).

## 5. Deux cas concrets, avant / après

### 5.1 MBPP 17 — « Write a function to find the perimeter of a square. », `def square_perimeter(a):`

Référence : `perimeter = 4 * a` puis `return perimeter`. Rang de chaque choix de la référence dans sa liste, tuteur de C2 → tuteur de
l'énoncé (mesure de couverture, listes entières) :

| choix | C2 | énoncé | ce qui le relève |
|---|---|---|---|
| instruction `affectation{cible:nom,valeur:opération_binaire}` (« x = a ⊕ b ») | 7 | **1** | relèvement 2,10 (MBPP train) et 2,83 (corpus) |
| gabarit `BinOp[*](left=Constant:int,right=Name)` (« ⟨int⟩ * ⟨nom⟩ ») | 20 | **3** | relèvement 4,40 (MBPP train) et 2,75 (corpus) |
| littéral `4` | 6 | **1** | relèvement 2,01 et 3,57 (`l:4` : 8 tâches de MBPP train, 905 fonctions du corpus) |
| nom `a`, nom écrit, `return`, fin | 1 | 1–2 | — |

Exprimable à N = 5 : non → **oui**. **Solveur** : C3 trouve `v1 = a * 4` / `return v1` au **3 259ᵉ** programme (en passant par l'étage
`BinOp[*](left=?,right=?)`, rang 7, puis le littéral au rang 6) ; le solveur de l'énoncé trouve `v1 = 4 * a` / `return v1` au **45ᵉ**
(instruction rang 1 / 10, gabarit entier rang 3 / 10, littéral rang 1 / 8). **Faisceau** (B = 32) : aucun ne le trouve (premier
programme `a += a` / `return a`) : le réseau met le gabarit 9ᵉ (le tuteur de l'énoncé 3ᵉ), et un faisceau de 32 ne garde pas le 9ᵉ
gabarit de la première instruction.

### 5.2 MBPP 12 — « sort a given matrix in ascending order according to the sum of its rows », `def sort_matrix(M):`

Référence : `result = sorted(M, key=sum)` / `return result`.

| choix | C2 | énoncé | réseau C4 | réseau énoncé | réseau énoncé, paramètres anonymisés |
|---|---|---|---|---|---|
| gabarit `⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)` à droite du `=` | **103** | **2** | 17 (par l'étage) | 9 | 9 |
| nom appelé `sorted` | 2 | 1 | 2 | 2 | 3 |
| argument `M` (le paramètre) | 1 | 1 | **37** | **28** | **1** |
| valeur du mot-clé `sum` | 3 | 4 | 3 | 3 | 4 |

(Colonnes « C2 » et « énoncé » : rang dans la liste du tuteur ; colonnes « réseau » : rang dans l'ordre du réseau, choix guidé.)

**Solveur** : C3 trouve `return sorted(M, key=sum)` au **784ᵉ** programme (gabarit rang 7 / 10) ; le solveur de l'énoncé rend au **4ᵉ**
programme `return sorted(M, key=sorted)` (gabarit rang 1 / 10, `sorted` rang 1, `M` rang 1, puis `sorted` 2ᵉ à la place de `sum`
3ᵉ). Ce programme passe les 3 assertions et le juge le déclare juste : sur les matrices des tests et leurs voisines (lignes retournées,
tronquées, doublées), trier les lignes par leur version triée donne le même ordre que par leur somme. **Il est faux en général**
(`[[0, 5], [1, 1]]` : sommes 5 et 2, ordre attendu `[[1, 1], [0, 5]]` ; `key=sorted` compare `[0, 5]` < `[1, 1]` et garde l'ordre) —
deuxième faux « juste » du juge par différence après MBPP 45 (C4). **Faisceau** : non résolu (le gabarit est 9ᵉ pour le réseau).

Ce que les deux cas montrent : le tuteur de l'énoncé place la structure (instruction, gabarit, littéral) dans les premiers rangs, ce
qui raccourcit la recherche meilleur d'abord de un à deux ordres de grandeur sur ces tâches ; le réseau, entraîné sur 353 tâches, range
les gabarits moins bien que ce tuteur (9ᵉ contre 2ᵉ et 3ᵉ).

## 6. Synthèse

| levier | mesure | avant | après |
|---|---|---|---|
| 1. tuteur de l'énoncé | rang du gabarit de la référence, top-20 (MBPP test) | 79,7 % | 81,4 % |
| | couverture à N = 20 / 100 (MBPP test) | 19,8 / 69,7 % | 34,5 / 76,5 % |
| | couverture à N = 20 (HumanEval) | 11,6 % | 21,3 % |
| | solveur de C3, justes à 10 / 100 / 1 000 / 10 000 programmes | 10 / 16 / 27 / 38 | **12 / 25 / 42 / 54** |
| | faisceau B = 32, justes (dédoublonnage texte / texte + trous) | marcheur C4 11 / 10 | marcheur énoncé 17 / 14 |
| 2. réseau dans la recherche | justes à 10 / 100 / 1 000 programmes, tuteur de C2 | 10 / 16 / 27 (λ = 0) | 9 / 17 / 28 (λ = 1) |
| | justes à 10 / 100 / 1 000 programmes, tuteur de l'énoncé | 13 / 25 / 41 (λ = 0) | 12 / 26 / **45** (λ = 1) |
| HumanEval (70 tâches) | solveur de C3, justes à 10 000 programmes | 5 | **8** |
| 3. trait restreint | choix guidé, MBPP test | 51,7 % | 51,9 % |
| | rang de `M` (MBPP 12) | 28 | 28 ; **1** avec paramètres anonymisés |

1. **Le tuteur de l'énoncé est le levier qui compte** : +16 justes au solveur (38 → 54), et c'est sur ses listes que le choix appris se
   met enfin à servir en faisceau (tuteur seul 8–10 → marcheur 14–17 à B = 32, quand C4 restait à 11).
2. **Le score du réseau dans la recherche meilleur d'abord apporte peu** : +1 juste à 1 000 programmes sur les listes de C2, +4 sur celles
   du tuteur de l'énoncé (41 → 45), et chaque fois plus de verts dégénérés (+7). Le réseau a appris, sur 353 tâches, à imiter les choix
   des références un par un (52 % au premier rang) ; il n'a pas appris à distinguer un programme juste d'un programme qui passe les tests
   visibles. Le gain se tient sur HumanEval pour le levier 1 (5 → 8 justes) ; le levier 2 n'y a pas été mesuré.
3. **Le défaut du trait n'existait pas ; celui du jeton existait** : un nom rare (« M ») fait reculer une option ; anonymiser les
   paramètres le répare au cas par cas, pas en moyenne (le réseau reste moins bon que le tuteur sur les paramètres : 30 % contre 37 %).

## 7. Ce qui n'est pas fait, et ce que les chiffres désignent

- Le réseau dans la recherche à 10 000 programmes (2 h 20 de calcul par tranche de 1 000 programmes sur les 499 tâches, avec 3 ouvriers) :
  non lancé, le gain à 1 000 étant d'une tâche.
- Le protocole B, MBPP sanitized : non mesurés.
- **Suites désignées** : (1) le gabarit reste le maillon faible (135 références avec un gabarit hors des 20 premiers) : un relèvement des
  gabarits par les gabarits des tâches voisines (énoncés proches dans MBPP train), ou un gabarit lexicalisé (`sorted(⟨nom⟩, key=⟨nom⟩)`)
  que les mots annoncent directement ; (2) le juge par différence laisse passer des programmes faux (MBPP 12 `key=sorted`, 45, 95, 252) :
  des entrées voisines plus variées (signes, complexes, listes non triées) ; (3) le réseau préfère les verts dégénérés : l'entraîner à
  distinguer, avec les tests « challenge » de MBPP train comme contre-exemples, plutôt qu'à imiter.

## 8. Fichiers, commandes, commits

- Code : `poc/code_sachable/enonce.py` (mots, événements, `Association`, `TuteursEnonce`, `regler`, `couverture`, `solveur_enonce`,
  `environnement_enonce`), `recherche.py` (`RechercheReseau`, `lancer`, `rejuger`, `--reprendre`, `--bornes c3`) ; `marcheur.py`
  (`deja_ecrit`, `anonyme`, `cle_partielle`) ; `entrainer.py` (`--deja-ecrit`, `--anonyme`, `boucle --tuteur --jeu --dossier`) ;
  `demonstrations.py` (`--tuteur enonce`). Tests : `poc/tests/test_marcheur_code_c4b.py` (3).
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m code_sachable.enonce compter-corpus --ouvriers 4` (75 s) ; `… enonce
  regler` (8 min) ; `… enonce couverture --jeux mbpp-full humaneval` (3 min) ; `… recherche lancer --mode solveur --tuteur enonce
  --ouvriers 3` (2 h) ; `… recherche lancer --mode reseau --tuteur principal --nom marcheur-code-3m --lam 1 --budget 1000 --bornes c3
  --ouvriers 3` (40 min) ; `… demonstrations --cotes train validation prompt test --tuteur enonce` puis `… entrainer imiter --nom
  marcheur-code-c4b-enonce-locaux --deja-ecrit locaux --demos <c4b>/…` (12 min) ; `… entrainer boucle --tuteur enonce --nom … --largeurs
  8 32 --ouvriers 1 --dossier marcheur-code-c4b` (50 min).
- Données : `poc/data/connaissance/c4b/` (`enonce-corpus.pkl`, `enonce-reglage.json`, `couverture-enonce*`, démonstrations ; `v1-*` :
  avant la pondération des noms par la place). Modèles : `marcheur-code-c4b-enonce`, `-enonce-locaux`, `-enonce-anonyme` (`-v1-*` : avant
  la pondération). Mesures : `poc/data/mesures/marcheur-code-c4b/` (`solveur-*`, `reseau-*`, `*.boucle-test*` ; `*-cle` = dédoublonnage
  corrigé ; `dedoublonnage-texte/` = mesures faites avant la correction, non utilisées).
- Commits : 41c6206 (les trois leviers, un test par levier), f95853d (noms pondérés par la place, rejugement de C3), 5fbcad1 (paramètres
  anonymisés), 259c1f0 (trou « nom importé », reprise), 390a2fd (bornes de C3), 350079e (dédoublonnage texte + trous), 897ad6c,
  4d3f81d, 9207e47, 9d6764c, 0600f33 (rapport), 6ece49f (PLAN-CODE-CONTRAINTES), 6e3195a (rapport final, état du plan).
