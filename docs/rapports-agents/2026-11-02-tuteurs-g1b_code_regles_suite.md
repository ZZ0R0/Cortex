# Tuteurs G1 b — la suite de G1 (code, règles et flux de données), 2 novembre 2026, nuit

Agent : G1 b (Opus), suite du groupe G1 de `docs/PLAN-TUTEUR.md` §7. Code : `poc/tuteurs/g1b_code_regles_suite.py` (les tuteurs et les
règles), `poc/tuteurs/g1b_code_regles_suite_banc.py` (comptes, exemples, mesures) ; les tuteurs de G1 sont importés, pas réécrits.
Tests : `poc/tests/test_tuteurs_g1b_code_regles_suite.py` (10 verts). Mesures : `poc/data/mesures/tuteurs/code-{123,131,134,138,227,234,318,308,408}.json`.
Données : `poc/data/tuteurs/g1b_code_regles_suite/` (comptes refaits, exemples enrichis, ordre des commits). Aucun réseau entraîné.

## 0. De quoi on parle

**Un tuteur** est une fonction qui, à un pas de l'écriture du code, rend une liste fermée d'options avec un score ; le réseau choisira
dans la liste (G1 en a construit douze). **La couverture à k** est la part des exemples tenus à part dont la bonne option est parmi les k
premières ; **présent** : elle est quelque part dans la liste ; **taille** : le nombre d'options (médiane). **Le témoin** est la liste
naïve (tout ce que la grammaire ou le vocabulaire permet).

Ce chantier branche sur les tuteurs de G1 deux sources construites depuis par C0 et C1 :

- **un type** (C1, `connaissance/typage.py`) est la classe d'une valeur lue dans les fichiers de signatures de Python (typeshed), dans les
  paquets tiers relus, ou dans les autres fichiers du même dépôt. Exemple réel : `re.match` est écrit dans `re/__init__.py` comme
  `return _compile(pattern, flags).match(string)` — une méthode écrite en C, sans corps à lire ; G1 lisait ce corps et concluait « ne rend
  jamais `None` », ce qui est faux. typeshed dit `def match(pattern, string, flags=0) -> Match[str] | None` : « peut rendre `None` ».
- **une succession** (C0, `connaissance/successions.py`) est un couple « ce qui précède → ce qui suit » compté au train. La sorte (b) est
  le premier usage d'une variable après l'appel qui l'a produite : après `m = re.match(…)`, le premier usage de `m` est `if m:` (la place
  `⟨si.condition⟩`) ou `m.group(…)` (`.group`).

**Les « numéros de variante »** : la mesure d'un tuteur de G1 branché porte son numéro + 100 (types) ou + 200 (successions) : `code-123`
est le cas 23 avec les types, `code-227` le cas 27 avec les successions. Le cas 18 sur les commits est `code-318`, le cas 8 prolongé
`code-308` (renommer) et `code-408` (type de retour).

**Le partage est celui de G1** (aucune fuite) : les comptes sont faits sur le côté `train` des bases `code-*.rkyv` (CommitPackFT train,
partagé par dépôt ; bibliothèque standard et paquets tiers hors dev / test de P3) ; les mesures sur CommitPackFT test (`cpft-test`, jeu
principal), CommitPackFT dev (`cpft-dev`, servi au réglage des poids), P3 test (`p3-test`), Cortex (`cortex`). **Les exemples sont les
mêmes que ceux de G1** : refaits depuis les mêmes fichiers par des boucles identiques, puis alignés un à un sur les exemples de G1 (même
contexte de G1, même attendu, même fichier) : 20 ensembles sur 20 alignés, 0 manquant (Cortex cas 31 : G1 avait tiré 20 000 exemples sur
24 375, appariés par fichier et contexte). Les tableaux « avant » sont les tuteurs de G1 tels quels sur ces exemples.

## 1. Chiffres bruts (jeu principal : CommitPackFT test ; à 1 / 5 / 20 en %)

| cas | exemples | avant (G1) | après | présent avant → après | taille avant → après | témoin |
|---|---|---|---|---|---|---|
| 123 garde avant usage, types de C1 | 2 074 | 91,8 / 99,4 / 100 | 91,9 / 99,4 / 100 | 100 → 100 | 6 → 6 | 91,8 / 99,0 / 100 |
| 123 … premier usage = garde | 170 | 18,8 / 92,4 / 100 | 18,8 / 92,4 / 100 | 100 | 6 | 0,0 / 88,2 / 100 |
| 131 muter ou rendre (réparation), types | 1 886 | 71,2 / 100 / 100 | 72,7 / 100 / 100 | 100 | 2 → 2 | 0,0 / 98,1 / 100 |
| 131 … méthode connue de C1 | 499 | 92,2 / 100 / 100 | 97,8 / 100 / 100 | 100 | 2 | 0,0 / 98,8 / 100 |
| 131 code réel (1 − fausses alertes) | 7 446 | 96,7 | 96,7 | 100 | 2 | 100 |
| 134 attributs de `self`, membres de C1 | 1 506 | 35,9 / 72,8 / 81,0 | 36,1 / 72,8 / 81,1 | 84,0 → 85,6 | 7 → 8 | 27,4 / 61,0 / 72,7 |
| 138 `await`, types | 87 | 77,0 / 100 / 100 | 78,2 / 100 / 100 | 100 | 2 | 60,9 / 100 / 100 |
| 227 portée + variable fraîche + C0 | 5 000 | 23,1 / 66,5 / 93,9 | 26,8 / 68,5 / 93,9 | 98,5 → 98,5 | 69 → 69 | 18,9 / 52,6 / 91,3 |
| 227 … l'attendu est une variable fraîche | 413 | 10,9 / 66,1 / 100 | 93,5 / 99,8 / 100 | 100 | — | 6,3 / 35,6 / 98,3 |
| 234 attributs de `self`, types + C0 | 1 506 | 35,9 / 72,8 / 81,0 | 36,1 / 72,8 / 81,1 (poids C0 réglé à 0) | 84,0 → 85,6 | 7 → 8 | 27,4 / 61,0 / 72,7 |
| 318 ordre d'un commit : séquences où chaque état compile | 1 755 séquences | 1 331 (75,8 %) | 1 725 (98,3 %) | — | — | — |
| 318 … Cortex | 233 séquences | 147 (63,1 %) | 224 (96,1 %) | — | — | — |
| 308 renommer : lignes à réécrire (CommitPackFT tous côtés) | 1 430 lignes | — | 53,8 / 95,7 / 97,5 | 97,5 | 2 | 47,2 / 93,5 / 100 (taille 3) |
| 408 type de retour : appelants (CommitPackFT tous côtés) | 27 | — | 92,6 / 100 / 100 | 100 | 1 | 92,6 / 100 / 100 |

Les autres côtés sont dans chaque JSON (`détails`). Lecture d'ensemble : **les types de C1 rendent les faits justes** (le fait « peut
rendre `None` » est connu pour 54 % des producteurs au lieu de 19 %, une méthode connue de C1 se répare à 97,8 % au lieu de 92,2 %), **mais
la couverture d'ensemble bouge peu** parce que ces tuteurs étaient dominés par d'autres signaux (les comptes du producteur écrit en entier,
l'usage direct à 92 %). **Le gain net vient de deux règles exactes nouvelles** : la variable fraîche (cas 27 : +3,7 points à 1, et 93,5 % à
1 quand c'est elle qu'on lit) et l'ordre des opérations d'un commit (cas 18 : 398 séquences sur 424 remises dans un ordre où chaque état
compile, 2 185 lectures créées avant leur définition ramenées à 0).

## 2. Étape 1 — les types de C1 dans les cas 23, 31, 34, 38

**Comment C1 est branché.** L'index de C1 (typeshed bibliothèque standard + paquets tiers, paquets tiers relus dans les bases ; 18 268
modules, 2 Go, 68 s) est construit une fois par commande. Chaque fichier tenu à part de CommitPackFT ou de Cortex est typé dans **l'index
de son projet** : les autres fichiers du même dépôt présents dans la base y sont ajoutés comme modules, le fichier lui-même en premier (si
le projet contient deux versions d'un même fichier, l'index est refait par fichier, pour qu'une autre version ne prête pas ses membres).
L'inférence de C1 (`typage.Analyse`) est appelée **appel par appel** (`AnalyseParesseuse`) sur l'arbre `ast` du fichier de G1 : le producteur
d'une variable, l'appelé d'un `await`, la méthode d'un objet. Une fonction surchargée (`@overload`) est jugée sur ses **surcharges
compatibles avec l'appel** (nombre d'arguments, mots-clés, un littéral passé à un paramètre annoté `None`) : `d.get(k)` → `-> _VT | None`
(« peut rendre `None` ») ; `d.get(k, 0)` → `-> _VT` (« jamais »).

**Les comptes du train sont refaits avec le fait de C1** (tables `23t` et `38t`, 46 024 fichiers en 2 min 30 s, 2 ouvriers) : le fait
« peut rendre `None` » y vaut « jamais » 125 167 fois, « possible » 9 935, « maybe » 302, « toujours » 64, inconnu 81 607 ; le fait
coroutine : vrai 2 020, « attendable » 371, faux 7 388, inconnu 4 616.

### Cas 23 — la garde avant usage (`code-123`)

De quoi on parle : après `v = producteur(…)`, le premier usage de `v` est-il une garde (`if v:`, `if v is None`, `if not v`) ou un usage
direct (`v.group(1)`) ? Le tuteur de G1 mélange des comptes par contexte, dont un niveau « le producteur peut-il rendre `None` ». **Avec C1,
ce fait vient d'abord de la signature** (« possible » / « toujours » → vrai, « jamais » → faux, « maybe » — le `MaybeNone` de typeshed —
une valeur à part), le corps lu par G1 sinon.

Cas concret (cpft-test, `bamos__python-scripts/python2.7/music-organizer.py`) : `x = re.search(…)` puis `if x:`. Fait de G1 : faux (le
corps de `re.search` dans `re/__init__.py` rend une méthode écrite en C) ; fait de C1 : « possible » (typeshed-stdlib). Liste avant :
`garde:v` 0,602, `garde:is not None` 0,129, `usage direct` 0,094… ; après : `garde:v` 0,602, `garde:is not None` 0,129, `usage direct`
0,094… Attendu `garde:v` : premier dans les deux. Le producteur `re.search` a assez de comptes en entier (premier niveau du mélange) pour
que le fait corrigé ne change presque rien.

Mesure : fait connu (cpft-test) 395 → 1 119 producteurs sur 2 074 (C1 le tient de typeshed-stdlib 748 fois, des paquets tiers relus 160 +
37 par leur corps, du dépôt 31 + 80 par le corps, de typeshed-tiers 59 ; il ne sait pas pour 620 objets de type inconnu et 230 noms
importés inconnus). Couverture 91,8 → 91,9 à 1 ; quand C1 dit « peut rendre `None` » (59 exemples) : 59,3 → 59,3 ; cpft-dev 91,6 → 91,8,
p3-test 82,0 → 82,0, Cortex 78,5 → 78,5. **Lecture** : le fait est maintenant juste, mais la décision ne dépend presque pas de lui — 92 %
des premiers usages sont directs, et les comptes au producteur écrit en entier passent devant le fait. Ce tuteur est limité par la
question elle-même (on ne sait pas d'avance si l'auteur garde), pas par le fait.

### Cas 31 — muter ou rendre (`code-131`)

De quoi on parle : `y = x.sort()` est une erreur (`list.sort` modifie la liste et rend `None`) ; `s.strip()` seul ne fait rien (`str.strip`
rend une chaîne neuve). Les exemples sont les erreurs fabriquées de G1 depuis du code réel (`y = sorted(x)` → `y = x.sort()` ; `x = x.strip()`
→ `x.strip()` ; `x.append(v)` → `x = x.append(v)`), l'attendu est la correction. **Avec C1, quand la méthode est connue sur le type de
l'objet, la réponse est exacte** : toutes ses surcharges annotées `-> None` → « rend `None` » (employée comme valeur : erreur) ; une
méthode d'un type immuable (`str`, `bytes`, `tuple`, nombres, `frozenset`, `datetime`) qui rend une valeur → « valeur neuve » (laissée
seule : erreur) ; sinon (une méthode qui modifie ET rend, `dict.pop`) les comptes de G1.

Cas concret (cpft-test, `ageitgey__face_recognition/examples/find_facial_features_in_picture.py`) : `d.line(…)` fabriqué en
`d = d.line(…)` ; C1 : `d` est un `PIL.ImageDraw.ImageDraw` (paquet tiers relu), `ImageDraw.line` annotée `-> None` → « rend `None` ».
Avant : « x.m() seul » 0,79, « tel quel » 0,21 ; après : « x.m() seul » 1,0, « tel quel » 0,0. Attendu « x.m() seul ».

Mesure : C1 connaît la méthode pour 499 des 1 886 erreurs fabriquées (26,5 %) ; réparation 71,2 → 72,7 % à 1 (Cortex 77,0 → 83,2, p3-test
64,2 → 69,5, cpft-dev 71,7 → 74,7) ; sur les méthodes connues de C1 : 92,2 → 97,8 % (Cortex 84,7 → 94,4). Fausses alertes sur le code réel
inchangées (96,7 % « tel quel » à 1) : les fausses alertes restantes sont des méthodes que C1 ne connaît pas (`call`, `get`, `run`,
`skip` sur des objets de type inconnu).

### Cas 34 — les attributs de `self` (`code-134`)

De quoi on parle : dans une méthode, `self.⟨?⟩` → les noms que l'objet a. **C1 ajoute aux noms de G1 les membres de la classe dans son
index** : ceux de ses bases (ordre de résolution des méthodes lu dans l'index : typeshed, paquets tiers, autres fichiers du dépôt), `self.x`
posés dans leurs méthodes compris ; sans les membres de `object` ni les `__dunder__` des bases (un premier essai les gardait : la liste
passait de 7 à 30 noms en médiane pour rien).

Cas concret (cpft-test, `gdementen__numba/numba/tests/test_vectorization_type_inference.py`) : une classe de test dont G1 ne résolvait
pas la base (0 nom hérité) ; C1 la résout jusqu'à `unittest.TestCase` et lui donne 86 membres (`assertAlmostEqual`, `addCleanup`,
`_testMethodName`…).
Avant : `assertEqual` 2,0 (lu ailleurs dans la classe), `test_type_inference` 0,3 ; après : `assertEqual` 2,1, `test_type_inference` 0,4,
puis les membres de `TestCase` à 0,1. Attendu `assertEqual` : premier dans les deux.

Mesure : présent 84,0 → 85,6 % (p3-test 97,2 → 98,1, Cortex 99,4 → 99,8) ; couverture 35,9 / 72,8 / 81,0 → 36,1 / 72,8 / 81,1 ; taille 7 → 8.
Quand l'attendu n'était pas dans les noms de G1 (475 exemples) : à 20, 49,3 → 49,5 (p3-test 72,9 → 75,0, Cortex 63,1 → 65,5). Les absents
qui restent : attributs posés hors de la classe (`obj.x = …`), par `setattr`, ou par une base d'un module du dépôt absent de la base
CommitPackFT (le dépôt n'y a que les fichiers touchés par ses commits).

### Cas 38 — `await` et les coroutines (`code-138`)

De quoi on parle : dans un `async def`, un appel prend-il `await` ? **Avec C1, l'appelé est jugé sur sa signature** : un `async def`
(typeshed, paquets tiers, dépôt, ou une méthode `async` d'un objet typé) → « await » exact (sauf passé en argument) ; un `def` annoté
`-> Future` / `Awaitable` / `Task` → « attendable » (`asyncio.gather`), compté à part ; un autre `def` ou une classe → faux.

Cas concret (cpft-test, `tilda__lolbot/index.py`) : `bot.change_presence(…)`, G1 ne connaissait pas l'appelé ; C1 : `bot` est un objet de
`discord.py` (paquet tiers relu), `change_presence` est un `async def`. Avant : « await » 0,68 ; après : « await » 1,0. Attendu « await ».

Mesure : 77,0 → 78,2 % à 1 (87 exemples) ; appels attendus 41,2 → 44,1 % (34) ; C1 connaît l'appelé pour 33 appels sur 87 (G1 : 11).
**Trop peu de données pour conclure** (comme G1) : CommitPackFT est surtout antérieur à `async` ; Cortex n'a aucun `async def`.

## 3. Étape 2 — les successions de C0 dans les cas 27 et 34

### Cas 27 — la portée (`code-227`)

De quoi on parle : à un endroit où le code lit un nom, quels noms sont lisibles (G1 : `visible_names` de takalaya, rangés par les comptes du
fichier) ? **La règle ajoutée** : une **variable fraîche** est une variable visible, liée dans la même portée par `v = appel(…)` avant la
lecture, et jamais lue depuis. Elle reçoit un bonus fixe (« 27 frais ») plus « 27 C0 » × P(premier usage à cette place | producteur), lu
dans C0 (sorte b, mélange des contextes d'ordre 2, 1, 0). La **place** est le parent et le rôle de la lecture dans l'arbre takalaya
(`⟨si.condition⟩`, `⟨appel.argument⟩`, `⟨attribut.objet⟩` qui somme tous les `.X`). Lu dans les arbres de takalaya (`ArbreDeBase`) avec les
tableaux de C0 (`successions.Extracteur` : portée, cible et valeur d'une affectation, appelé écrit comme C0 l'écrit). Mêmes 5 000 lectures
par côté que G1. Poids réglés sur cpft-dev (grille de 30) : frais 1,5, C0 2,0.

Cas concret (cpft-test, `commitpackft fichier #1641759 octet 1121`) : `url = urljoin(…)` puis, plus loin, un appel dont l'argument est à
écrire ; 12 noms visibles, une variable fraîche (`url`, producteur `urljoin`). Avant : `params` 3,56, `url` 2,95, `_api_call` 1,89… ;
après : `url` 5,76, `params` 3,56… Attendu `url` : 2ᵉ → 1ᵉʳ.

Mesure : 23,1 / 66,5 / 93,9 → **26,8 / 68,5 / 93,9** (taille 69 inchangée : la règle range, elle n'ajoute rien). **La fraîcheur seule (sans
C0) fait presque tout** : 26,7 / 68,5 / 93,9 (poids réglé 3,0) ; C0 ajoute +0,1 point à 1 sur cpft-test, +0,6 sur Cortex (14,9 → 15,5),
+0,5 sur p3-test (25,8 → 26,3). Quand une variable fraîche est visible (1 137 lectures) : 18,4 / 58,0 → 34,7 / 67,0 ; quand c'est elle
qu'on lit (413) : 10,9 / 66,1 → 93,5 / 99,8. Cortex : 14,7 / 40,4 / 72,8 → 15,5 / 41,6 / 74,3 (ses fonctions longues ont beaucoup de
variables fraîches : 1 424 lectures en ont une, 227 seulement lisent l'une d'elles).

### Cas 34 avec C0 (`code-234`)

De quoi on parle : ranger les noms de `self` par ce que C0 a vu lire **en premier sur une valeur construite par la classe de base** (sorte
b., producteur = la base écrite — `threading.Thread`, `forms.Form` — ou la classe elle-même) : après `t = threading.Thread(…)`, `.start`.
Une base (ou la classe) a un contexte C0 pour 753 lectures sur 1 506. **Le poids réglé sur cpft-dev vaut 0** (0,25 donnait 24,5 / 74,2 /
85,1 contre 24,6 / 74,0 / 84,8 : rien de net) ; `code-234` = `code-134`. Cas concret (cpft-test, `kefir500__ghstats/test.py`) : base
`unittest.TestCase`, attendu `assertRaises` ; C0 n'a pas de contexte pour `TestCase` (on n'écrit pas `t = TestCase()`), la liste ne change
pas. **Lecture** : ce qu'on lit sur `self` dans une sous-classe n'est pas ce qu'on lit en premier sur une instance construite ailleurs ;
C0 n'a pas de contexte qui décrive `self`.

## 4. Étape 3 — le cas 18 sur l'ordre des opérations d'un commit (`code-318`)

De quoi on parle : un commit est écrit en **opérations sur les nœuds** (`code_python/differences.py`) : `créer` un nœud (ses enfants
d'abord), `créer_calque` (une fonction, une classe), `lier` une partie d'un calque (`corps#3`), `délier`, `remplacer` un nœud existant,
`renommer` une occurrence. Le défaut constaté en P1 : dans les opérations de référence, **une lecture d'un nom neuf est créée avant sa
définition** — le pilote, qui les imite, ne peut pas pointer un nom qui n'existe pas encore dans la version. Un **nom neuf** est un nom
qu'une opération lie (variable écrite, paramètre, `def`, `class`, import) et que le fichier d'avant n'écrivait nulle part.

**Le tuteur** propose un ordre (un tri topologique qui garde l'ordre d'origine partout où rien n'oblige à changer) sous cinq règles :
(1) une opération après la création des nœuds neufs qu'elle lit ; (2) deux opérations sur la même place gardent leur ordre ; (3) la
définition d'un nom neuf avant chaque lecture, à la création **et** à la visibilité — le `lier` / `remplacer` qui montre la définition
avant celui qui montre la lecture ; la définition retenue pour une lecture est celle montrée avec elle (la variable d'une boucle lue dans
son corps), sinon la première ; (4) un nœud neuf est montré complet : chaque `lier` qui lui attache une partie passe avant ce qui le montre
(sinon `def f():` sans corps, ou `{: }`, est rendu) ; (5) un corps n'est jamais vidé : dans un même calque, les `lier` d'un rôle de bloc
avant les `délier`. À un pas, `tuteur_ordre_commit` rend les opérations permises par ces règles (définitions attendues d'abord).

**La mesure** : chaque séquence est rejouée dans une version du fichier d'avant (`Executeur` de `differences.py`), dans l'ordre d'origine
et dans l'ordre proposé ; après chaque opération qui change le texte (tout sauf `créer` / `créer_calque`), le fichier est rendu et jugé. Un
**état compile** quand le texte s'analyse (`ast.parse`) et qu'aucun nom neuf n'y est lu sans être lié nulle part (une lecture qui lèverait
`NameError`). Une séquence **est dans un ordre qui compile** quand tous ses états compilent et que le texte final est celui du commit.

Cas concret (cpft-test, CommitPackFT ligne 109, `qipipe/qiprofile/sync.py`, 16 opérations) : l'opération 0 `renommer` réécrit une
lecture en `key`, l'opération 1 `renommer` réécrit la définition en `key` ; dans l'ordre d'origine, l'état après l'opération 0 lit `key`
sans le lier. L'ordre proposé met l'opération 1 d'abord (9 opérations déplacées, dont les `lier corps#3..6` avant les `délier`) : 11 textes
rendus, 0 état fautif, même texte final.

Mesure (séquences de ≤ 400 opérations ; rejouées : toutes) :

| | CommitPackFT test | Cortex (100 commits) |
|---|---|---|
| séquences (fichiers modifiés) | 1 755 | 233 |
| avec un nom neuf | 744 | 182 |
| avec une lecture créée avant sa définition (origine) | 566 | 164 |
| lectures créées avant leur définition, origine → proposé | 2 185 → 0 | 1 066 → 0 |
| états où un nom neuf est lu sans être lié, origine → proposé | 711 → 31 | 687 → 5 |
| états qui ne s'analysent pas, origine → proposé | 1 795 → 67 | 608 → 90 |
| séquences dont chaque état compile, origine → proposé | 1 331 → 1 725 (98,3 %) | 147 → 224 (96,1 %) |
| remises en ordre (origine ne compile pas → proposé compile) | 398 sur 424 | 79 sur 86 |
| cassées (origine compile → proposé non) | 4 | 2 |
| cycles (aucun ordre ne tient les règles) | 5 | 1 |
| texte final identique (proposé) | 1 749 (5 cycles, 1 autre) | 232 (1 cycle) |

Au pas (`code-318`, attendu = l'opération suivante de l'ordre proposé) : présent 100 %, taille médiane 11 (témoin — toute opération dont
les nœuds neufs existent — 15, présent 90,7 % parce qu'il garde l'ordre `délier` → `lier`) ; à 1 / 5 / 20 : 69,9 / 93,8 / 99,8 (témoin
55,2 / 81,4 / 90,5). Sur l'ordre d'origine, le tuteur refuse 16,9 % des pas de référence (présent 83,1 %) : c'est la part des opérations de
référence faites trop tôt. Cortex : taille 40 (témoin 51), à 1 / 5 / 20 : 51,1 / 87,2 / 100.

Ce qui reste fautif : 5 + 1 cycles (deux définitions du même nom dont les lectures se croisent entre deux instructions sœurs) ; des états
illisibles dans de longues séquences (`indra/…/trips/__init__.py`, 151 opérations, 14 états) quand un `délier` vide un bloc sans `lier`
correspondant ; un cas (`indra/sources/phosphoELM/api.py`) où un calque existant est `déplacer` dans la fonction neuve et un `renommer`
rend la lecture visible par une place que la règle (3) ne voit pas (11 états fautifs au lieu de 3).

## 5. Étape 4 — le cas 8 au-delà de l'import et du paramètre (`code-308`, `code-408`)

### (c) Renommer : chaque usage lié à la définition renommée (`code-308`)

De quoi on parle : un commit renomme une définition — une fonction ou une classe (`def charger` → `def charger_base`), une méthode, un
paramètre (`p` → `chemin`), une variable locale ou du module. Chaque usage du **même nom lié à cette définition** est à réécrire ; un
homonyme d'une autre portée ne l'est pas. Les renommages sont trouvés par `ast` (une définition disparaît d'un parent pendant qu'une autre,
de corps ressemblant, y apparaît ; dans une fonction présente des deux côtés, un nom lié disparaît pendant qu'un seul autre apparaît).
**L'attendu** : chaque ligne du fichier d'avant qui porte l'ancien nom et que le commit a réécrite, le nom remplacé (la ligne réécrite se
retrouve telle quelle dans le fichier d'après) ; pour un paramètre ou une locale, dans l'étendue de la fonction et des appels qui nomment le
paramètre. **Le tuteur** (exact, sans compte) : les usages liés par la portée — pour une locale ou un paramètre de f, chaque nom dans la
portée de f et des fonctions imbriquées qui ne le relient pas, plus `f(…, p=…)` ; pour une définition du premier niveau, chaque nom hors des
fonctions qui le lient ; pour une méthode de C, `self.m`, `cls.m`, `C.m`, `super().m` — puis, en second, les `x.nom` sur un autre objet.
**Témoin** : chaque ligne où le nom est écrit (une recherche du mot).

Cas concret (CommitPackFT ligne 27101, `src/sentry/auth/manager.py`) : le paramètre `name` devient `key` ; le témoin offre 12 lignes où
`name` est écrit (17, 19, 21, 22, 24, 25, 27, 28, 30…) ; le tuteur offre 2 lignes (27, 28), celles de la fonction ; attendu : la ligne 27.

Mesure : CommitPackFT test, 61 renommages détectés, 43 avec au moins une ligne réécrite, 63 lignes : 65,1 / 93,7 / 98,4 (témoin 58,7 / 90,5 / 100) ; **CommitPackFT tous côtés** (le
tuteur n'a aucun compte : rien ne peut fuir ; 35 081 fichiers à licence permissive, 1 202 renommages détectés, 879 avec au moins une ligne réécrite, 1 430 lignes) : 53,8 / 95,7 / 97,5,
taille 2 (témoin 47,2 / 93,5 / 100, taille 3). **Précision** : 1 394 des 1 743 options exactes sont réécrites (80,0 %) contre 1 430 des
2 407 lignes du témoin (59,4 %) ; rappel 97,5 % contre 100 %. Le tuteur retire 664 lignes (28 %) et en perd 36. Cortex : 4 renommages
détectés, aucun avec une ligne réécrite (les commits de Cortex ajoutent, ils ne renomment pas) : pas de mesure.

### (d) Changer ce que rend une fonction (`code-408`)

De quoi on parle : `return x` → `return x, n` impose de revoir les appelants qui **emploient** le résultat (`a = f()` → `a, n = f()`), pas
ceux qui l'ignorent (`f()` seul). Le changement est détecté par l'annotation, ou par la forme des `return` (nombre d'éléments d'un n-uplet,
une collection pour une autre, une valeur pour `rien`). L'attendu : les appels dont l'instruction a changé dans le commit (appariés dans
l'ordre du texte). Tuteur : les appels qui emploient le résultat, puis les autres ; témoin : tous les appels.

Mesure : **trop peu de données** — CommitPackFT tous côtés : 535 fonctions dont le retour change, 394 sans aucun appel dans le fichier (les
appelants sont dans d'autres fichiers, absents de CommitPackFT), 115 sans appelant réécrit, 27 exemples ; 92,6 % à 1 pour le tuteur comme
pour le témoin (les appels ignorés sont rares : 2, tous les deux réécrits quand même). Cortex : 10 exemples, 80 % à 1 des deux côtés.
Cas concret (Cortex `d00d663`, `poc/mesures/tableau.py`) : `ligne_du_jour` rendait un dictionnaire, rend une variable ; l'appel de la ligne
155 emploie le résultat : seule option, attendue. **La règle « un appel ignoré n'a pas à changer » n'est pas vérifiée par ces données** ;
il faudrait des commits de plusieurs fichiers où l'appelant est ailleurs.

## 6. Non fait

- Cas 23 : le fait « peut rendre `None` » est juste mais ne change pas la décision ; un essai où le fait passerait avant le producteur
  écrit en entier dans le mélange n'est pas fait.
- Cas 34 avec C0 : aucun contexte de C0 ne décrit `self` ; le compte qu'il faudrait (« attributs de `self` lus dans les sous-classes de B »)
  est un compte G1, pas une succession C0 — non fait.
- Cas 38 : pas de mesure probante (87 exemples), même donnée manquante que G1 (dépôts `asyncio` récents).
- Cas 18 : les 6 cycles et les états illisibles des longues séquences ; le tuteur au pas n'est pas branché dans le pilote ; les
  démonstrations des commits (`commits-graphe*`) ne sont pas refaites dans l'ordre proposé (c'est la suite naturelle : la règle remet 98 %
  des séquences dans un ordre qui compile, sans changer le texte final).
- Cas 8 (c) sur Cortex : pas de renommage réécrit dans les 100 commits ; (d) : 27 exemples, pas de conclusion.

## 7. À takalaya

- **Un fait « peut rendre `None` » par fonction, et le type de retour** : C1 le lit dans typeshed en Python à chaque appel ; une fois
  rangé dans le calque des types (`types.rkyv` n'a que `rend → classe`, le `None` des unions y est perdu), il serait lisible par le masque.
  Il faut garder `None` / `MaybeNone` dans le lien `rend`, et une arête par surcharge (`dict.get` à un argument ≠ à deux).
- **L'ordre des opérations comme règle de la version** : les règles (3) à (5) du cas 18 sont des contraintes que takalaya peut vérifier à
  l'écriture (« une lecture d'un nom que rien ne lie dans la version » ; « un calque montré sans corps » ; « un corps vidé ») et refuser ou
  signaler, au lieu de rendre un texte qui ne s'analyse pas.
- **Rendre un état intermédiaire** coûte cher sur les gros fichiers (Cortex : 233 séquences en 470 s, un rendu complet par opération) ;
  un rendu limité au calque touché suffirait pour juger un état.
- **Les renommages** : une lecture « les occurrences liées à ce symbole » (par la portée, ce que fait `usages_lies` en Python) — `callers`
  et `resolve_name` existent, l'inverse « toutes les lectures qui résolvent vers ce nœud » non.

## 8. Reproduire

    cd poc
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc comptes --ouvriers 2   # 23t, 38t sur 46 024 fichiers, 2 min 30 s
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc exemples               # exemples de G1 enrichis et alignés, 35 s
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc mesurer                # 123, 131, 134, 138
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc portee                 # cas 27 : variables fraîches, places, 15 s
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc mesurer-c0             # 227, 234 (réglage sur cpft-dev), 3 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc ordre --cotes cpft-test cortex   # 318, 9 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc cas8 --cotes cpft-test cortex cpft-tous   # 308, 408, 2 min 30 s

Commits (dépôt Cortex) : `4a43389` (étapes 1 et 2), `db47ec9` (étapes 3 et 4), puis celui de ce rapport.
