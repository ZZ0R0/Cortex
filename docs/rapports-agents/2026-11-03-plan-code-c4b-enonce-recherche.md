# C4 suite de PLAN-CODE-CONTRAINTES : le tuteur de l'énoncé, le réseau dans la recherche, le trait « déjà écrit » (3 novembre 2026)

Agent : C4 suite (Opus). Code neuf : `poc/code_sachable/enonce.py` (le tuteur de l'énoncé, levier 1), `poc/code_sachable/recherche.py`
(la recherche meilleur d'abord, avec ou sans le score du réseau, leviers 1 et 2) ; retouches : `marcheur.py` (le trait « déjà écrit »,
levier 3), `entrainer.py` (choix du tuteur, du jeu et du trait), `demonstrations.py` (démonstrations faites avec le tuteur de l'énoncé).
Tests : `poc/tests/test_marcheur_code_c4b.py` (un par levier). Données : `poc/data/connaissance/c4b/` ; modèles
`poc/data/modeles/marcheur-code-c4b-*.pt` ; mesures `poc/data/mesures/marcheur-code-c4b/`. Rien dans `takalaya/`, `poc/pilote/`,
`poc/reflexion/`, `poc/tuteurs/__init__.py` n'a été modifié.

Rapport écrit au fil de l'eau (état en tête de chaque section).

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
tests (le juge par différence de `juge.py` : un entier k remplacé par k − 1, k + 1, 2k…). Le **budget** est le nombre de programmes
complets exécutés avant le premier vert.

**Le point de départ (C4)** : sur les 499 tâches de MBPP test, le solveur de C3 (recherche meilleur d'abord, sans réseau) a 10 / 16 /
27 / 38 justes par différence à 10 / 100 / 1 000 / 10 000 programmes ; le marcheur (réseau de 2,9 M qui choisit dans les listes) en
faisceau a 10 / 11 / 15 justes à B = 8 / 32 / 128, autant que le tuteur seul (9 / 11 / 14). Trois leviers étaient désignés :
1. un tuteur de structure qui lit l'énoncé (le gabarit de la référence n'est dans les 20 premiers de sa liste que 79,7 % du temps) ;
2. le score du réseau dans la recherche meilleur d'abord, au lieu du faisceau ;
3. le trait « déjà écrit » restreint aux variables locales (MBPP 12 : le réseau propose `sorted(sorted)`).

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
  4 processus).
- **Le relèvement** d'un événement e pour les mots W d'une tâche : Σ_{w ∈ W} max(plancher, log[(n(w, e) + α·p(e)) / ((n(w) + α)·p(e))]),
  où n(w) est le nombre de documents dont l'énoncé a le mot w, n(w, e) ceux qui ont aussi l'événement e, p(e) la part des documents qui
  ont e. C'est le log du rapport entre « la probabilité de e quand l'énoncé dit w » (lissée vers p(e) avec la force α) et « la
  probabilité de e en général ». Un mot présent partout ne change rien (rapport 1) ; un événement vu dans moins de 2 documents n'est pas
  relevé (un paramètre, une variable neuve). Exemple réel (MBPP 12, α = 2, plancher 0) : `n:sorted` vu dans 16 tâches de MBPP train,
  relèvement 6,15 sur MBPP train et 5,03 sur le corpus ; `k:key` 3,45 et 5,11 ; le gabarit `⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)` (vu dans 2
  tâches de MBPP train, 770 fonctions du corpus) 5,66 et 3,49 ; `n:len` 0,44 et 3,34.
- **Le score** d'une option devient : score de C2 × exp(β_d · relèvement MBPP + β_c · relèvement corpus), puis la liste est rangée de
  nouveau. Une tâche de MBPP train n'est jamais comptée pour elle-même (son document est retiré des comptes quand ses listes sont faites).

### 1.2 Le réglage (MBPP validation, 90 tâches)

Grille de 91 réglages (β_d ∈ {0 ; 0,25 ; 0,5 ; 1}, β_c ∈ {0 ; 0,25 ; 0,5 ; 1}, α ∈ {2 ; 5 ; 20}, plancher ∈ {−1 ; 0}), puis β_c ∈ {1,5 ; 2 ;
3} ; critère : part des références exprimables à N = 20 plus à N = 100 (une référence est **exprimable à N** quand chacun de ses choix
est dans les N premiers de sa liste ; c'est la mesure de C2). Retenu : **β_d = 0,5, β_c = 1, α = 2, plancher 0** — validation N = 20 :
18,9 → 41,1 %, N = 100 : 72,2 → 80,0 %. Au-delà de β_c = 1 tout redescend (β_c = 3 : N = 20 15,6 %). Le plancher −1 (laisser les mots
abaisser un événement) est toujours moins bon que 0.

### 1.3 Avant / après : rangs et couverture (MBPP test, 499 tâches ; HumanEval, 164)

Lecture de la ligne « gabarit top-20 » : sur les 3 996 expressions des 499 références, le gabarit entier de la référence est parmi les
20 premiers de sa liste 79,7 % du temps avec le tuteur de C2, 81,4 % avec le tuteur de l'énoncé.

| MBPP test | C2 | énoncé (MBPP train seul) | énoncé (MBPP train + corpus) |
|---|---|---|---|
| exprimable à N = 20 / 100 / ∞ | 19,8 / 69,7 / 87,6 % | 29,5 / 74,6 / 87,6 % | **34,5 / 76,5 / 87,6 %** |
| gabarit top-1 / 5 / 20 | 62,7 / 74,1 / 79,7 | 64,8 / 76,1 / 81,6 | 63,8 / 75,6 / 81,4 |
| instruction top-1 / 5 / 20 | 22,6 / 59,9 / 89,6 | 30,2 / 65,2 / 91,4 | 25,9 / 64,5 / 92,9 |
| nom lu top-1 / 5 / 20 | 28,8 / 79,9 / 98,1 | 20,1 / 80,3 / 98,5 | 20,8 / 78,5 / 98,5 |
| attribut top-1 / 5 / 20 | 30,6 / 64,4 / 91,0 | 41,0 / 71,6 / 90,5 | 23,9 / 68,5 / 90,1 |
| littéral top-1 / 5 / 20 | 35,2 / 78,5 / 92,3 | 33,1 / 84,3 / 92,5 | 31,5 / 85,0 / 92,9 |
| module top-1 / 5 | 24,4 / 68,9 | 54,4 / 78,9 | 53,3 / 76,7 |
| premier manque à N = 20 : gabarit / instruction | 153 / 146 | 142 / 125 | **135 / 104** |

| HumanEval | C2 | énoncé (MBPP train + corpus) |
|---|---|---|
| exprimable à N = 20 / 100 / ∞ | 11,6 / 67,1 / 84,2 % | **21,3 / 72,0 / 84,2 %** |
| gabarit top-20 | 76,3 | 78,0 |
| instruction top-5 / 20 | 59,7 / 84,3 | 51,4 / 86,4 |

Lecture :
1. **La couverture à N = 20 passe de 19,8 à 34,5 % sur MBPP test** (99 → 172 tâches), et de 11,6 à 21,3 % sur HumanEval, que ni le
   réglage ni les comptes de MBPP train n'ont vu (sur HumanEval, MBPP train seul donne 15,2 % : les docstrings du corpus font plus de
   la moitié du gain hors de MBPP).
2. **Le gabarit ne bouge presque pas** (top-20 +1,7 point) : le gain vient de l'instruction (top-20 89,6 → 92,9 %, premier manque 146 →
   104), des littéraux, des modules et des attributs. Un gabarit est une forme sans mots (`⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)`) : il est
   rare qu'un mot de l'énoncé l'annonce, et les gabarits sont nombreux (133 en médiane dans une liste) — 135 références ont encore un
   gabarit hors des 20 premiers.
3. **Le nom lu au premier rang recule** (28,8 → 20,8 %) : un paramètre n'a pas d'événement (il change de nom d'une tâche à l'autre),
   un natif en a ; avec le plancher 0, tout natif annoncé par un mot passe devant les paramètres. Les noms restent à 98,5 % dans les 20
   premiers, ce qui suffit à la couverture, mais un choix glouton (faisceau B = 1) y perd.
4. **Correction après la première mesure : le relèvement d'un nom est pondéré par sa place.** Une place est le type du parent et
   le champ (`Call.func` : ce qui est appelé ; `Call.args` : un argument). Dans le corpus, les noms lus à `Call.func` sont des natifs
   ou des globaux 93 % du temps, ceux de `Call.args` 10 %, ceux de `Return.value` 5 %. Le relèvement d'un nom est multiplié par cette
   part : à l'argument de `sorted(⟨?⟩, key=…)` (MBPP 12), le tuteur relevait `sorted` jusqu'à le mettre devant le paramètre `M` (log-score
   −0,46 contre −1,0) ; pondéré, il ne le fait plus. MBPP test : nom lu top-1 20,8 → 29,6 % (C2 : 28,8 %), couverture inchangée
   (34,5 / 76,5 %) ; validation : 18,7 → 26,7 %. C'est le réglage retenu pour tout ce qui suit (`noms_par_place`, `enonce-reglage.json`).

### 1.4 Le marcheur avec le tuteur de l'énoncé (choix guidé)

Les références de MBPP sont décomposées de nouveau, choix par choix, dans les listes du tuteur de l'énoncé (`demonstrations.py --tuteur
enonce`, la tâche jamais comptée pour elle-même) : 747 décompositions (C4 : 748), test 391. Le choix de la référence est au rang 1 de sa
liste 42,9 % du temps (C4 : 47,4 %) — le tuteur de l'énoncé met plus de références dans les 5 ou 20 premiers, mais moins au premier rang
(instruction rang 1 : 52,9 → 41,1 % ; top-5 71,6 → 73,4 %). Le réseau de C4 (2,9 M, mêmes réglages) est réentraîné sur ces
démonstrations : `marcheur-code-c4b-enonce`.

« Guidé » veut dire : à chaque pas le réseau reçoit l'état exact de la référence, et on regarde si son option de rang 1 est celle de
la référence. MBPP test, 391 tâches, 12 863 pas :

| sorte | pas | C4 : réseau / tuteur de C2 | C4 suite : réseau / tuteur de l'énoncé |
|---|---|---|---|
| expression (gabarit) | 4 392 | 51,6 / 50,6 % | 51,8 / 47,5 % |
| nom lu | 3 313 | 42,6 / 33,2 | 43,2 / 32,5 |
| instruction | 2 689 | 52,7 / 52,0 | 52,7 / 41,5 |
| littéral | 1 162 | 46,2 / 39,1 | 47,7 / 32,5 |
| **tous** | 12 863 | **51,4 / 47,6** | **51,7 / 43,5** |

Lecture : le réseau rattrape ce que le tuteur de l'énoncé perd au premier rang (+8 points sur son tuteur, contre +4 en C4), mais n'en
fait pas plus que le réseau de C4 (51,7 contre 51,4 %) : ce que le tuteur de l'énoncé apporte (les bonnes options dans les 20 premiers)
ne se voit pas au rang 1.

## 2. Levier 2 — le score du réseau dans la recherche meilleur d'abord

### 2.1 Ce qu'est la recherche

**La recherche meilleur d'abord** (C3) garde une file de programmes partiels ; elle sort toujours le plus probable (somme des
log-scores de ses choix), le prolonge par une option de son trou courant, et exécute chaque programme complet avec les tests visibles
jusqu'au premier vert. Le solveur de C3 coupe chaque liste aux N premières options (10 instructions, 10 gabarits, 8 noms, 8 attributs,
8 littéraux, 4 mots-clés) et le score d'une option est sa part dans la liste coupée.

**Avec le réseau** (`recherche.py`, mode `reseau`) : la recherche se fait dans l'environnement du marcheur (les listes larges que le
réseau a apprises : 160 instructions, 128 gabarits…), et pour chaque trou le score d'une option i devient
c_i = log p_tuteur(i) + λ · log p_réseau(i) — p_tuteur : les scores du tuteur renormalisés sur la liste, p_réseau : la sortie du marcheur
de C4 (2,9 M) sur ses 64 premières options ; les K meilleures selon c sont gardées (K = la coupe du solveur) et renormalisées. λ = 0 est
le tuteur seul dans les listes larges ; λ grand, le réseau seul. Cas réel (MBPP 118, « convert a string to a list ») : au trou de
l'attribut de `string.⟨?⟩()`, le tuteur range `split` 3ᵉ, le réseau 1ᵉʳ (probabilité 0,27, mesure de C4) ; le score combiné fait
monter `split` d'autant que le réseau lui donne plus de probabilité que le tuteur, et les programmes qui l'appellent sortent plus tôt
de la file.

Deux détails de construction : (1) le réseau coûte un passage par programme partiel développé ; les programmes partiels nouveaux sont
passés au réseau par lots de 64 (la file n'est donc meilleur d'abord qu'à un lot près) ; (2) deux chemins mènent souvent au même
programme partiel (le gabarit entier, ou l'étage puis ses feuilles) : un seul est gardé, le premier sorti.

### 2.2 Le réglage de λ (MBPP validation, 90 tâches, 1 000 programmes)

Lecture de la ligne λ = 0,5 : 5 tâches de validation sur 90 ont un programme juste parmi les 1 000 premiers ; une tâche demande 14 s en
médiane ; la recherche a développé 2,2 M de programmes partiels en tout.

| λ | justes à 10 / 100 / 1 000 programmes | secondes par tâche (médiane) | programmes partiels développés (total) |
|---|---|---|---|
| 0 (tuteur seul) | 4 / 5 / 5 | 2,1 | 0,87 M |
| 0,25 | 4 / 5 / 5 | 8,7 | 1,28 M |
| 0,5 | 4 / 5 / 5 | 14,1 | 2,22 M |
| 1 | 4 / 5 / 5 | 47,5 | 6,36 M |

Ce sont les 5 mêmes tâches pour les 4 valeurs (MBPP 514, 516, 517, 565, 587), trouvées au même nombre de programmes à quelques unités près
(MBPP 517 : 15 programmes à λ = 0, 8 à λ = 0,25 et 0,5, 6 à λ = 1). La validation ne départage pas λ ; **λ = 0,25 est retenu parce qu'il
est le moins cher** des réglages qui donnent du poids au réseau. Plus λ est grand, plus la recherche développe de programmes partiels
pour un même nombre de programmes complets (×7 de λ = 0 à λ = 1) : le réseau étale sa probabilité sur des programmes plus longs, qui
restent dans la file sans finir.
