# Tuteurs G1 — le code, règles et flux de données (2 novembre 2026)

Agent : G1 de `docs/PLAN-TUTEUR.md` §7 (Opus). Cas du code : 1, 8, 9, 18, 20, 23, 25, 27, 31, 33, 34, 38. Code : `poc/tuteurs/g1_code_regles.py`
(dix tuteurs lus dans le texte d'un fichier par `ast`, la bibliothèque lue dans takalaya), `poc/tuteurs/g1_code_regles_takalaya.py` (cas 1, 27,
8 b, lus dans les arbres et les règles de takalaya), `poc/tuteurs/g1_code_regles_banc.py` (comptes, exemples, mesure) ; tests
`poc/tests/test_tuteurs_g1_code_regles.py` (13 verts). Mesures : `poc/data/mesures/tuteurs/code-{1,8,9,18,20,23,25,27,31,33,34,38}.json` ;
cas concrets `poc/data/tuteurs/g1_code_regles/cas-concrets.json`, cas 8 b `…/cas8b.json`. Aucun réseau entraîné.

## 0. Ce que mesurent les chiffres

- Un **tuteur** est une fonction `tuteur_<nom>(contexte)` qui rend une liste fermée d'options, chacune avec un score. Exemple (cas 9) : après
  `lock.acquire()` dans une fonction, la liste est `release` (0,75), `time` (0,08), `close` (0,05)…
- L'esprit demandé est « logique » : chaque tuteur applique d'abord ce qui est **exact** (une règle-nœud du schéma, le flux des données dans le
  fichier, ce qu'une fonction de la bibliothèque est réellement, lu dans takalaya), puis range par **comptes** du corpus d'entraînement.
- **Couverture à k** : part des exemples tenus à part où la bonne option est parmi les k premières. **Présent** : la bonne option est quelque
  part dans la liste. **Taille** : nombre d'options offertes (médiane). **Liste vide** : le tuteur n'a rien à dire.
- **Témoin naïf** : la liste sans le tuteur (tout ce que la grammaire ou le vocabulaire permet, rangé par fréquence globale) ; l'écart au
  témoin est ce que le tuteur apporte.
- **Partage, sans fuite** : comptes sur le côté `train` des bases `code-*.rkyv` — CommitPackFT train (partage du témoin **par dépôt**, graine
  20261101), bibliothèque standard et paquets tiers hors des côtés dev / test de P3 (règle de C0 : un fichier de train qui est une autre version
  d'un fichier de dev / test est exclu) ; 46 024 fichiers comptés. Mesures sur : **CommitPackFT test** (`cpft-test`, 1 779 fichiers, jeu
  principal), CommitPackFT dev (`cpft-dev`, servi au réglage), P3 test des bibliothèques (`p3-test`), Cortex `poc/` (`cortex`, 290 fichiers,
  un autre style : français, longues fonctions). Les textes et les arbres sont lus dans les bases (`Archive.source`, `node_lines`).

## 1. Chiffres bruts (jeu principal : CommitPackFT test)

| cas | exemples | à 1 | à 5 | à 20 | présent | taille médiane | liste vide | témoin : à 1 / 5 / 20, taille |
|---|---|---|---|---|---|---|---|---|
| 1 nœud permis par la grammaire | 20 000 | 65,0 | 93,7 | 97,3 | 97,3 | 17 | 0 | grammaire seule : 32,9 / 87,7 / 97,2, 25 |
| 8 a import qu'impose un nom | 4 545 | 61,1 | 67,7 | 68,9 | 69,1 | 3 | 19,1 | 1 000 imports fréquents : 4,8 / 13,3 / 24,1 |
| 8 b appels à revisiter (CommitPackFT, tous côtés) | 195 | 81,0 | 99,0 | 100 | 100 | 1 | 0 | lignes à appel : 11,8 / 55,4 / 100, 8 |
| 8 b appels à revisiter (Cortex, 100 commits) | 63 | 73,0 | 96,8 | 100 | 100 | 3 | 0 | — |
| 9 paires (déclencheurs) | 3 306 | 19,7 | 33,1 | 39,7 | 39,7 | 20 | 0 | éléments fréquents : 1,5 / 19,0 / 39,8, 199 |
| 9 paires fortes (P ≥ 0,3, lift ≥ 10) | 296 | 49,7 | 65,9 | 69,3 | 69,3 | 7 | 0 | 0,3 / 12,8 / 27,7 |
| 18 ordre du premier niveau | 9 945 | 61,5 | 96,7 | 99,9 | 99,9 | 3 | 0 | restantes : 39,5 / 89,3 / 99,9, 4 |
| 20 fin du travail | 7 237 | 80,9 | 100 | 100 | 100 | 2 | 0 | P(fin \| longueur) : 63,1 / 100 / 100, 2 |
| 23 garde avant usage | 2 074 | 91,8 | 99,4 | 100 | 100 | 6 | 0 | répartition globale : 91,8 / 99,0 / 100, 6 |
| 23 … quand le premier usage est une garde | 170 | 18,8 | 92,4 | 100 | 100 | 6 | 0 | 0,0 / 88,2 / 100 |
| 25 a initialisation de l'accumulateur | 169 | 59,8 | 89,3 | 97,6 | 97,6 | 11 | 0 | formes fréquentes : 32,5 / 74,6 / 97,6, 36 |
| 25 b usage après la boucle | 169 | 30,8 | 90,5 | 100 | 100 | 12 | 0 | 20,1 / 78,7 / 100, 12 |
| 27 portée | 5 000 | 23,1 | 66,5 | 93,9 | 98,5 | 69 | 0 | identifiants + natifs : 18,9 / 52,6 / 91,3, 172 |
| 31 muter ou rendre : réparation (erreurs fabriquées) | 1 886 | 71,2 | 100 | 100 | 100 | 2 | 0 | « tel quel » d'abord : 0 / 98,1 / 100, 6 |
| 31 … code réel (1 − fausses alertes) | 7 446 | 96,7 | 100 | 100 | 100 | 2 | 0 | 100 |
| 33 signature héritée (parent connu) | 195 | 73,3 | 81,5 | 83,1 | 83,1 | 10 | 0 | comptes du nom : 63,1 / 77,9 / 80,5, 10 |
| 33 … hors `__dunder__` | 151 | 80,1 | 87,4 | 89,4 | 89,4 | 8 | 0 | 68,9 / 84,8 / 88,1 |
| 34 attributs de `self` | 1 506 | 35,9 | 72,8 | 81,0 | 84,0 | 7 | 0 | attributs du fichier : 27,4 / 61,0 / 72,7, 9 |
| 38 `await` | 87 | 77,0 | 100 | 100 | 100 | 2 | 0 | part globale : 60,9 / 100 / 100, 2 |

Les autres côtés (cpft-dev, p3-test, cortex) sont dans chaque JSON (`détails` → `tous les côtés`) ; les écarts notables sont dits par tuteur.
Temps : chaque tuteur répond en moins de 0,1 ms, sauf 33 et 34 quand la bibliothèque est lue la première fois (cache ensuite).

**Lecture d'ensemble.** Les tuteurs qui ont une règle exacte forte réduisent beaucoup : la grammaire double la couverture à 1 (32,9 → 65,0) ;
l'import passe de 4,8 à 61,1 à 1 avec 3 options au lieu de 1 000 ; les appels à revisiter sont exacts (100 % présents, 1 à 3 options,
précision 91,5 %). Là où la décision dépend de l'intention (quel nom lire, quel attribut, quelle garde), les comptes ne donnent qu'un ordre
moyen : la couverture à 5 monte nettement, la couverture à 1 peu.

## 2. Chaque tuteur

### Cas 1 — le nœud suivant permis par la grammaire

**De quoi on parle.** Écrire du code dans takalaya, c'est poser des nœuds : un `appel` a une partie `fonction` et des parties `argument#1`,
`argument#2`… À une place donnée — un nœud de type T (`appel`), un rôle R (`argument`), le frère précédent (`nom`) — quel type de nœud vient, ou
`⟨fin⟩` (le rôle est fini, `)` fermé) ? **Exact** : les règles-nœuds de `schéma:python` lues dans la base (`rules_of`, `rule` : `appel` accepte
`argument` ordonné ; `vers[argument]` = 27 types d'expression) ; un type hors règle n'est jamais offert. **Comptes** : P(suivant | T, R,
précédent), repli sur (T, R) puis tout, sur 24,4 millions de pas d'écriture du train (toutes les bases). La liste ne garde que les types
attestés à (T, R). Les pas : chaque enfant de chaque nœud des arbres takalaya (`ArbreDeBase`, `node_lines`), plus `⟨fin⟩` après le dernier
enfant d'un rôle ordonné et pour un rôle accepté resté vide (une fonction sans paramètre) ; 20 000 pas tirés par côté.

**Cas concret** (cpft-test) : place (`appel`, `argument`, ⟨début⟩), le premier argument. Liste (23 options) : `nom` 0,37, `⟨fin⟩` 0,22,
`littéral` 0,17, `attribut` 0,08, `appel` 0,06. Attendu : `appel` (5ᵉ). Une instruction (`si`, `renvoi`) n'est jamais dans la liste.

**Mesure.** 65,0 / 93,7 / 97,3 contre 32,9 / 87,7 / 97,2 pour la grammaire seule rangée par fréquence globale ; taille 17 au lieu de 25.
Quand l'attendu est un nœud (pas `⟨fin⟩`) : 55,2 / 90,9 / 95,9 (témoin 0,0 / 81,7 / 95,8 : la fréquence globale met toujours `⟨fin⟩` en
tête). Cortex : 60,2 / 88,0 / 93,6. Les 2,7 % absents sont des types jamais vus à (T, R) au train (repli trop étroit, à élargir à la règle
entière quand la place est rare).

### Cas 8 — les conséquences obligatoires d'une écriture

**(a) L'import qu'impose un nom.** Écrire `json.loads(t)` dans un fichier où rien ne lie `json` impose un import. Contexte : le nom (`json`) et
son premier usage (`attribut:loads`, `appel`, `base`). **Exact** : si le nom est un module de la bibliothèque (takalaya : `Corpus.module`) et
que l'attribut y est défini (`Corpus.chemin`), « import json » vaut 0,95. **Comptes** : les imports qui ont lié ce nom au train (`np` →
« import numpy as np » 1 698 fois sur 1 700). Exemples : chaque import du premier niveau d'un fichier tenu à part dont le nom est employé.

Cas concret (cpft-test, `StackStorm__st2contrib/…/build_image.py`) : `os` employé comme `os.path` → « import os » 0,81, « import os.path »
0,09, « from eventlet.green import os » 0,00. Attendu : « import os » (1ᵉʳ).

Mesure : 61,1 / 67,7 / 68,9 (témoin 4,8 / 13,3 / 24,1 sur 1 000 options). Liste vide 19,1 % : imports relatifs et modules du dépôt (un dépôt de
test n'est jamais au train). Sans les imports relatifs : 64,8 / 71,5 / 72,5. Cortex : 43,9 % à 1, liste vide 52 % (Cortex importe surtout
ses propres modules : `cortex.…`, `takalaya`).

**(b) Les appels à revisiter quand une fonction gagne un paramètre.** Un commit ajoute `keep_logs` à `def disassemble(…)` : chaque appel de
`disassemble` est un endroit à visiter. **Exact** : les appels que takalaya relie à la fonction par l'arête `appelle` (résolus statiquement),
puis ceux du même nom non résolus (`obj.f(…)` sur un objet de type inconnu). Ce tuteur n'a aucun compte : tout commit peut le mesurer.
CommitPackFT (tous côtés, un fichier par commit) : 195 appels changés ; Cortex (les 100 commits du partage, plusieurs fichiers) : 63 fonctions
appelantes changées, appels cherchés par `ast` dans tout `poc/` au commit parent (la base Cortex est celle du 1ᵉʳ novembre, pas celle du
parent).

Cas concret (CommitPackFT ligne 850, `misc/disassemble_linear.py`) : `disassemble` gagne `keep_logs` ; liste : ligne 25 (arête `appelle`),
ligne 13 (même nom). Attendu : ligne 25.

Mesure : **100 % présents** ; taille médiane 1 (CommitPackFT), 3 (Cortex) ; couverture à 1 81,0 % / 73,0 % (l'ordre n'a pas de sens : tous
sont à visiter) ; précision de la liste (appels changés / options) 91,5 % ; l'arête `appelle` seule en trouve 71,3 %, le même nom complète.
Témoin (toute ligne avec un appel) : 11,8 / 55,4 / 100 avec 8 options.

### Cas 9 — les paires qui vont ensemble

**De quoi on parle.** Écrire l'un appelle l'autre : `acquire` → `release`, `Popen` → `communicate`, `cursor` → `execute`, une classe qui
définit `setUp` → `tearDown`, `__enter__` → `__exit__`. **Comptes seuls** (aucune règle exacte n'existe ici) : pour chaque élément A (un nom
appelé dans une fonction, hors `with` qui ferme lui-même ; une méthode définie dans une classe), P(B écrit après A | A) et le lift (P(B après
A | A) / P(B)) ; gardés : au moins 5 portées et lift ≥ 2 ; 2 763 éléments ont un partenaire. Extraits du catalogue : `acquire` → `release` 0,75
(lift 383) ; `Popen` → `communicate` 0,44 (351) ; `cursor` → `execute` 0,70, `fetchone` 0,20 (312) ; `mkdtemp` → `rmtree` 0,30 (295) ;
`__enter__` → `__exit__` 0,99 ; `setUp` → `tearDown` 0,30 (35). Une option est juste si B est écrit plus loin dans la même portée.

Cas concret (cpft-test, `test_manager.py`, fonction `test_pil`) : après `resize` → `save` 0,09, `int` 0,08, `astype` 0,07 ; écrits ensuite :
`int`, `show` (2ᵉ juste).

Mesure : déclencheurs du catalogue 19,7 / 33,1 / 39,7 (témoin 1,5 / 19,0 / 39,8 sur 199 options) ; **paires fortes** (premier partenaire
P ≥ 0,3 et lift ≥ 10, 296 exemples) **49,7 / 65,9 / 69,3** (témoin 0,3 / 12,8 / 27,7). Cortex : le témoin bat le tuteur à 5 et 20 (les appels
courants — `len`, `append`, `get` — suivent presque tout dans les longues fonctions de Cortex) ; le tuteur vaut pour les paires fortes
(49,3 % à 1 contre 1,9 %).

### Cas 18 — l'ordre des opérations (premier niveau d'un module)

**De quoi on parle.** Quand Cortex écrit un module, dans quel ordre poser ses instructions du premier niveau ? **Exact** : une instruction
n'est permise que si les noms du module qu'elle lit **au chargement** sont déjà liés (une classe `B(A)` attend `A` ; un décorateur, un défaut,
une base de classe se lisent au chargement ; un corps de fonction non). **Comptes** : P(genre | genre précédent) (docstring → import → constantes
→ définitions → `if __name__ == "__main__"`), plus une préférence pour une définition que d'autres restantes emploient. L'ordre du vrai fichier
n'est jamais lu : à égalité, l'empreinte du texte départage. Exemples : chaque pas d'écriture des modules de ≤ 80 instructions.

Cas concret (cpft-test, `astropy/table/__init__.py`) : après quatre `from . import …`, restent trois `from .… import connect…` ; le tuteur les
offre tous les trois à égalité (score −0,40) ; attendu : l'indice 4 (3ᵉ). C'est la limite : trois imports relatifs ne se départagent pas.

Mesure : 61,5 / 96,7 / 99,9, taille 3 (témoin 39,5 / 89,3 / 99,9, taille 4). **La règle est vraie** : l'attendu est permis dans 99,95 % des pas ;
les vrais fichiers la violent 5 fois sur 1 716 modules (cpft-test), 84 sur 44 543 au train (imports conditionnels, noms liés par `globals()`).
Cortex (modules longs, 12 options) : 29,7 / 71,1 / 95,8 (témoin 15,8 / 46,8 / 87,4).

**Non fait** : l'ordre des opérations d'un commit (créer une définition avant ses références, défaut constaté en P1) ; il demande les suites
d'opérations du pilote (`operations_commitpackft.jsonl`), pas lues ici.

### Cas 20 — la fin du travail

**De quoi on parle.** Après chaque instruction du premier niveau d'un corps de fonction : finir ou continuer ? **Exact** : un `return` ou un
`raise` au premier niveau ferme la fonction (« finir » seul ; vrai au train : 42 exceptions sur 252 342 fonctions). **Comptes** par (dernière
instruction, un paramètre encore jamais lu, un `-> T` annoncé et pas encore rendu, un `return` déjà écrit, longueur). Compté comme le plan le
demande : **5,7 % des fonctions ont un paramètre jamais lu** (14 397 sur 252 342 ; 20 427 paramètres sur 355 558), donc un paramètre non lu
pousse fortement à continuer.

Cas concret (cpft-test, `osf.io/…/utils.py`) : après une affectation, un paramètre pas encore lu → « continuer » 0,99, « finir » 0,01. Attendu :
continuer.

Mesure : 80,9 % à 1 (témoin P(fin | longueur) 63,1 %, qui dit toujours « continuer ») ; aux vraies fins 56,0 % (témoin 0 %) ; avant la fin
95,5 %. La fin ratée : une fonction qui finit sur un appel ou une affectation (`self.x = …` dans `__init__`), indiscernable d'une étape.

### Cas 23 — la garde avant usage

**De quoi on parle.** Après `m = re.match(p, s)`, le premier usage de `m` est-il une garde (`if m is None`, `if m:`, `if not m`, `if m is not
None`), une autre condition, ou un usage direct (`m.group(1)`) ? **Exact** : takalaya lit le corps du producteur — une fonction du fichier,
une méthode de la classe, ou une fonction de la bibliothèque (`re.match` → `re/__init__.py` dans `code-stdlib.rkyv`) — et dit s'il **écrit**
`return None`, un `return` nu, un chemin sans `return`, ou une annotation `Optional` ; ce fait est un niveau du contexte. **Comptes** :
producteur écrit en entier (`re.match` : 113 `if m:`, 45 `if not m`, 16 `is None`, 29 directs au train), dernier nom avec le fait, dernier nom,
fait seul, tout.

Cas concret (cpft-test, `accounts/tests.py`) : `r = self.client.get(…)` → usage direct 0,98, `garde:v` 0,007… Attendu : usage direct.

Mesure : 91,8 / 99,4 / 100, **égal au témoin à 1** (91,8) : 92 % des premiers usages sont directs et le tuteur le dit aussi. Il sépare quand le
premier usage est une garde (170 cas) : 18,8 / 92,4 contre 0,0 / 88,2 ; p3-test 45,9 % contre 0 %. **Le fait exact est rare** : le corps du
producteur dit « peut rendre None » pour 14 producteurs sur 2 074 (cpft-test), 224 sur 7 119 (Cortex) ; il dit « jamais `None` écrit » pour
381, et ne sait pas pour 1 679 (méthode d'un objet de type inconnu). Limite : `re.match` est classé « pas de None écrit » (son corps rend
`_compile(…).match(…)`, une méthode en C) ; seuls les comptes savent qu'il faut le garder.

### Cas 25 — le triplet de l'accumulateur

**De quoi on parle.** Une boucle qui accumule — `acc.append(x)`, `acc.add(x)`, `acc[k] = v`, `acc += "…"` — impose (a) une initialisation
avant la boucle et (b) un usage après. La boucle retenue est la plus externe qui ne contient pas l'initialisation (`for x in xs: ligne = [] ;
for y in x: ligne.append(y)` → la boucle sur `x`). **Exact** : la manière d'accumuler fixe le type (`add` → ensemble : `[]` sort de la liste ;
`+= "x"` → chaîne). **Comptes** : P(forme | manière, portée) (`add` → `set()` 879 fois, initialisation hors portée 167, appel 95).

Cas concret (cpft-test, `spacy/tests/util.py`) : `acc[k] = …` → `{}` 0,40, absente 0,20, appel 0,19, copie 0,04, `{…}` 0,03 ; attendu :
appel (3ᵉ).

Mesure (a) : 59,8 / 89,3 / 97,6, taille 11 (témoin 32,5 / 74,6 / 97,6, taille 36). (b) usage après : 30,8 / 90,5 contre 20,1 / 78,7. Le
triplet est vrai à 91 % (initialisation dans la portée) et 80 % (usage après la boucle) sur cpft-test. Peu d'exemples à CommitPackFT test
(169) ; Cortex 2 275 : 52,7 / 72,7 / 82,4 (formes propres à Cortex : `Counter()`, `defaultdict(list)` déjà au train, mais aussi des appels de
constructeurs du projet).

### Cas 27 — la portée

**De quoi on parle.** À un endroit où le code lit un nom, quels noms sont lisibles ? **Exact** : `visible_names(nœud)` de takalaya (D142) : la
portée locale, les portées englobantes sans le corps des classes, le fichier et ses imports, étage par étage (un nom local cache le même nom
d'un étage plus loin) ; plus les natifs de Python (les 60 plus lus au train et ceux déjà écrits dans le fichier : le calque `python:natifs`
d'une base ne contient que les natifs que le dépôt emploie, ce qui fuirait l'attendu). **Comptes** : nombre d'occurrences du nom plus haut
dans le fichier, étage le plus proche d'abord. 5 000 lectures tirées par côté (commitpackft et cortex).

Cas concret (cpft-test, un `manage.py` Flask) : 7 noms visibles (`Manager`, `app`, `db`, `manager`, …) ; liste : `Manager` 2,10, `app` 1,69,
`db` 1,69, … ; attendu : `app` (2ᵉ).

Mesure : 23,1 / 66,5 / 93,9, présent 98,5 %, taille 69 (témoin — tous les identifiants du fichier et tous les natifs, mêmes comptes, sans la
portée — 18,9 / 52,6 / 91,3, taille 172). La portée divise la liste par 2,5 et ajoute 14 points à 5. Cortex : 14,7 / 40,4 / 72,8 (fichiers
longs, beaucoup de noms au même étage). Essayé et retiré sur le dev : la récence (les 30 dernières occurrences) fait perdre un point à 1.

### Cas 31 — muter ou rendre

**De quoi on parle.** `list.sort()` modifie la liste et rend `None` : `y = x.sort()` est faux, il fallait `y = sorted(x)`. `str.strip()` rend une
chaîne neuve : `s.strip()` seul ne fait rien, il fallait `s = s.strip()`. La **sorte** d'une méthode est lue dans les comptes du train : la
part de ses appels employés comme valeur (`append` 98 sur 25 817, `strip` 3 712 sur 3 715, `sort` 157 sur 752 — `sort` de Django et de
pymongo rend une valeur). Options : « tel quel » et la correction qui va avec la sorte. **Exemples** : (1) code réel, attendu « tel quel »
(mesure des fausses alertes) ; (2) erreurs fabriquées depuis du code réel : `y = sorted(x)` → `y = x.sort()` ; `s = s.strip()` →
`s.strip()` ; `x.append(v)` → `x = x.append(v)`, attendu = la forme d'origine.

Cas concret (cpft-test, `xml-load.py`) : `x = x.load(…)` fabriqué depuis `x.load(…)` → « tel quel » 0,82, « x.m() seul » 0,18 : `load` est
employé comme valeur dans 81 % des cas au train (1 119 sur 1 377) ; la réparation est 2ᵉ.

Mesure : réparation 71,2 % à 1, 100 % à 2 (témoin 0 % à 1) ; par erreur : `sorted→sort` 100 % (8), `x = x.m()→x.m()` 100 % (36),
`x.m()→x = x.m()` 70,5 % (1 842 : beaucoup de méthodes mixtes, `get`, `load`, `pop`). Fausses alertes sur le code réel : 3,3 % (`call`,
`run`, `get`, `skip` en tête).

### Cas 33 — la signature héritée

**De quoi on parle.** Redéfinir `dispatch` dans une sous-classe de `View` : la signature du parent est `self, request, *args, **kwargs`.
**Exact** : les classes de base de la classe, du fichier (suivies de proche en proche) ou de la bibliothèque (takalaya : la classe par
`Corpus.chemin`, ses parentes par l'arête `hérite→`, chaque `def` relu dans son étendue) ; la signature de la plus proche d'abord. **Comptes**
: les 20 signatures les plus fréquentes de ce nom de méthode au train.

Cas concret (cpft-test, `simplecoin/tests/__init__.py`) : `tearDown` d'une sous-classe d'un `TestCase` → `self` (2,0, source « types ») ;
attendu `self`.

Mesure (méthodes dont un parent connu définit le nom, 195) : 73,3 / 81,5 / 83,1 contre 63,1 / 77,9 / 80,5 (comptes du nom seul) ; hors
`__dunder__` 80,1 / 87,4 / 89,4 contre 68,9 / 84,8 / 88,1 ; p3-test 72,1 contre 48,3. La signature est celle du parent le plus proche dans
73,3 % des cas : le reste est surtout `__init__`, qui ajoute ses propres paramètres (Cortex 21,7 % : 23 méthodes, presque toutes `__init__`).
Sur toute méthode d'une classe à bases (1 361), le parent n'est connu que pour 14 % : là, tuteur = témoin (39,6 contre 38,1).

### Cas 34 — les attributs de `self`

**De quoi on parle.** Dans une méthode, `self.⟨?⟩` : quels attributs l'objet a-t-il ? **Exact** : posés dans `__init__`, posés ailleurs,
méthodes et noms du corps de la classe, membres hérités (classes du fichier, ou de la bibliothèque lues dans takalaya : `unittest.TestCase`
apporte 82 noms dont `assertEqual`). **Comptes** : les lectures `self.X` de la classe, la lecture cherchée retirée.

Cas concret (cpft-test, un formulaire Django `evexml/forms.py`) : 4 noms propres à la classe et 58 hérités de `forms.Form` ; liste :
`add_error` 3,1 (hérité), `cleaned_data` 2,1 (hérité), `_clean` 1,3… ; attendu : `add_error` (1ᵉʳ).

Mesure : 35,9 / 72,8 / 81,0, présent 84,0 %, taille 7 (témoin — les noms d'attributs du fichier — 27,4 / 61,0 / 72,7). Les 16 % absents :
attributs posés hors de la classe (`obj.x = …`), par `setattr`, ou par une base qu'aucune base takalaya ne contient (un module du dépôt).
p3-test 97,2 % présents, Cortex 99,4 % (bases connues).

### Cas 38 — `await` et les coroutines

**De quoi on parle.** Dans un `async def`, un appel prend-il `await` ? **Exact** : l'appelé est un `async def` du fichier, une méthode `async`
de la classe, ou une coroutine de la bibliothèque lue dans takalaya (`asyncio.sleep` : `AsyncFunctionDef` dans `code-stdlib.rkyv`) →
« await », sauf passé en argument (`gather(f())`). `asyncio.gather` est un `def` qui rend un futur : un `def` n'exclut pas `await`.
**Comptes** : appelé écrit en entier, dernier nom (`sleep` attendu 99 fois sur 101), fait coroutine et place.

Cas concret (cpft-test, `nvchecker/tests/test_ubuntupkg.py`) : `get_version(…)` (importé d'un module du dépôt, inconnu) → « sans await » 0,74 ;
attendu `await` : raté.

Mesure : 77,0 % à 1 contre 60,9 % (part globale) ; sur les appels attendus 41,2 % contre 0 %. **Trop peu de données pour conclure** : 87 appels
dans des `async def` à cpft-test (CommitPackFT est surtout antérieur à `async`), 26 au dev, 18 à p3-test, 0 à Cortex ; le fait coroutine
n'est connu que pour 11 appels sur 87 (les coroutines viennent de modules du dépôt). Donnée qui manque : un jeu tenu à part de code `asyncio`
(dépôts aiohttp / FastAPI récents), avec leurs modules du dépôt dans une base.

## 3. Non fait

- Cas 18 sur les suites d'opérations d'un commit (l'ordre de création dans les opérations de référence de P1) : mesuré seulement sur le
  premier niveau des modules.
- Cas 8 : les autres conséquences obligatoires (renommer → chaque occurrence ; changer un type de retour → chaque appelant qui l'emploie) ; seuls
  l'import et le paramètre ajouté sont faits.
- Cas 9 : la paire « `self.x` lu dans une méthode → posé dans `__init__` » est couverte par le cas 34 (posés dans `__init__`), pas mesurée comme
  paire.
- Cas 38 : pas de mesure probante (87 exemples) ; voir la donnée proposée ci-dessus.
- Le branchement dans le pilote (après le banc, comme prévu).

## 4. À takalaya

- **Le calque `python:natifs` d'une base ne contient que les natifs que le dépôt emploie** : `visible_names` donne donc les natifs que le
  fichier va lire. Pour un tuteur (et pour le pilote qui écrit un nom neuf), il faut tous les natifs de Python, ou un calque `python:natifs`
  commun à toutes les bases.
- **`Archive.source(calque)` rend une chaîne vide pour une fonction ou une classe** (le texte n'existe que pour le fichier) ; il faut
  `span` puis découper le texte du fichier **en octets**. Une lecture `source_of(nœud)` éviterait l'erreur (les étendues sont en octets, pas
  en caractères).
- **`callers(cible, rôle)` rend une liste vide** sur `code-cortex.rkyv` pour une fonction qui a une arête entrante `appelle`
  (`sources_in_family(nœud, stats, appelle)` la trouve) : à vérifier.
- **Un fait « peut rendre None »** sur chaque fonction, calculé une fois à l'ingestion (le flux de ses `return`), et pour les méthodes des
  natifs (`dict.get`, `re.Pattern.match` : écrits en C, aucun corps à lire) ; aujourd'hui recalculé en Python à chaque appel et faux pour
  `re.match`.
- **Les types des objets** : les cas 23, 31, 34 et 38 sont limités par la méthode d'un objet de type inconnu (`self.client.get`, `x.load`) ;
  le type inféré de C1 les rendrait exacts.
- Les comptes de ces tuteurs (8 a, 9, 18, 20, 23, 25, 31, 33, 38) sont dans un pickle (`data/tuteurs/g1_code_regles/comptes-ast.pkl`, 17 Mo) ;
  ils iraient dans un calque de comptes comme celui des successions de C0.

## 5. Reproduire

    cd poc
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc comptes --ouvriers 2   # 46 024 fichiers de train, 6 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc exemples               # fichiers tenus à part, 1 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc takalaya               # cas 1 et 27, une base à la fois, 3 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc cas8b                  # 2 min
    ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc mesurer                # 3 min
