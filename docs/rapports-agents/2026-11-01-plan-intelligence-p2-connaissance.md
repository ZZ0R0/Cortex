# P2 de PLAN-INTELLIGENCE : la base de connaissance de code (1ᵉʳ novembre 2026)

Agent : P2 de `docs/PLAN-INTELLIGENCE.md` §4 (Opus). Code : `poc/connaissance/` (`sources.py`, `inventaire.py`, `paquets.py`,
`talons.py`, `ingerer.py`, `recherche.py`) et `poc/mesures/couverture_corpus.py` ; tests `poc/tests/test_connaissance.py` (7 verts).
Aucun fichier de `poc/code_python/`, `poc/pilote/`, `poc/reflexion/`, `poc/temoin/`, `poc/intellect/`, `takalaya/` n'a été modifié ;
les bases existantes de `poc/data/takalaya/` non plus (seulement des `code-*.rkyv` nouveaux).

## 0. De quoi il s'agit, sur un cas

**Une valeur neuve** (définition de M1, rapport `2026-11-01-mesures-couverture-familles.md` §0) est un texte qu'un commit écrit dans un
nœud qu'il crée : un nom de variable, d'attribut, de module, un littéral. Exemple réel (CommitPackFT ligne 16420, « Print out errors to
log ») : le commit écrit `log = logging.getLogger(__name__)` ; `getLogger` est une valeur neuve.

**Pointable** veut dire : la valeur est le nom d'un nœud qui existe déjà dans une base takalaya, que le pilote peut désigner au lieu
d'écrire les lettres. Avant P2, `getLogger` n'était le nom d'aucun nœud : M1 le comptait en (b) par introspection de l'interpréteur
(`dir(logging)`), pas par une base. Après P2, `resoudre_import("logging", "getLogger")` rend le nœud `fonction getLogger` de la base
`code-stdlib.rkyv` (fichier `logging/__init__.py`, ligne 2129), en 0,007 ms.

**Copiable** veut dire : un sous-arbre déjà écrit dans une base a la même **forme** et ne diffère que par au plus 2 feuilles de texte.
Deux nœuds ont la même forme quand ils ont le même type, les mêmes attributs non textuels (`contexte=lecture`, la sorte d'un littéral) et
les mêmes rôles rang compris, à toute profondeur ; seules leurs **feuilles de texte** (noms, textes de littéraux) peuvent différer. Exemple :
`logging.getLogger(name)` a 3 feuilles (`logging`, `getLogger`, `name`) ; `logging.getLogger(__name__)` s'en copie en changeant une feuille.
La copie est **ancrée** quand la source partage, en plus de la valeur cherchée, au moins une autre feuille : `f(x)` copié de `g(x)` pour
avoir `x` n'est pas ancré (seule la valeur est commune), `logging.getLogger(name)` pour avoir `getLogger` l'est (`logging` est commun).

## 1. Chiffres bruts

- **Inventaire** : bibliothèque standard 549 fichiers, 283 914 lignes, plus 110 modules écrits en C ; paquets tiers : 131 gardés sur 140
  demandés (licence et source), 7 885 217 lignes, dont 5 274 802 ingérées (5 paquets hors budget) ; CommitPackFT : 38 148 fichiers
  d'avant, 1 100 000 lignes, 19 195 dépôts ; Cortex `poc/` : 280 fichiers, 85 125 lignes.
- **Bases** (`poc/data/takalaya/code-*.rkyv`, 7,9 Go avec les index) : stdlib 330 Mo, 1 004 502 ids ; tiers en 4 parties 1 388 + 1 721
  + 1 814 + 609 Mo, 16 421 196 ids ; CommitPackFT 1 278 Mo, 3 929 280 ids ; Cortex 230 Mo, 704 143 ids. Durées 35 s à 181 s par base ;
  processus qui écrit au pic ≤ 6,9 Go ; un ouvrier au pic ≤ 5,8 Go (torch). **Déterminisme : deux ingestions de la stdlib = mêmes octets**
  (base et 12 fichiers d'index).
- **Recherche** (7 bases ouvertes en mmap, temps moyens) : `resoudre_import` **0,026 ms** (22 / 22 imports connus trouvés) ; `chercher`
  **0,19 ms** (max 0,42) ; `formes_proches` **2,4 ms en médiane, 4,8 ms au 90ᵉ centile** (max 12,6), ancrée 1,4 ms ; 384 / 406 nœuds tirés
  au hasard ont au moins une forme proche (360 en ancrée).
- **M1 après P2** (part des valeurs neuves couvertes par (a)–(e), « borne haute » / « copie ancrée ») :

| jeu | valeurs | M1 | M1 ancrée | après P2 | après P2, ancrée |
|---|---|---|---|---|---|
| CommitPackFT dev (665 fichiers) | 7 108 | 80,4 % | 75,5 % | **81,3 %** | **77,0 %** |
| CommitPackFT test (1 755 fichiers) | 19 765 | 81,6 % | 76,9 % | **83,0 %** | **78,9 %** |
| Cortex, 100 commits (331 fichiers) | 62 290 | 78,8 % | 75,6 % | **79,2 %** | **76,2 %** |
| Cortex, base Cortex d'aujourd'hui comprise (fuite, §4.4) | 62 290 | | | 90,9 % | 89,9 % |

- **Les noms tiers de M1** (dev) : des 192 valeurs « module ou nom importé tiers ou du dépôt », **18** sont couvertes (14 pointables,
  4 copiables) ; des 52 attributs de modules tiers, **7** (4 pointables, 3 copiables). Le reste vient presque entièrement de modules du
  dépôt lui-même, absents de CommitPackFT (§4.3).
- **Contrôles** : la copie lue dans la base CommitPackFT retrouve (c2) et (c3) de M1 **valeur pour valeur** (dev 1 517 / 1 517, test
  3 870 / 3 870, Cortex (c3) 586 / 586) ; les valeurs que M1 couvrait par introspection (b) sont des nœuds de la base à **94 %** (dev
  277 / 293, test 1 051 / 1 107, Cortex 674 / 729) ; la forme d'un nœud relue dans la base est celle de l'index dans 2 981 cas sur 3 000.

**Ce que ça dit** : la base de connaissance existe, est rapide (sous 5 ms par appel) et pointe ce qu'elle doit pointer
(`django.db.models.CharField`, `torch.nn.Linear`, `os.path.join`) ; mais elle ne fait gagner que 1 à 2 points à M1, parce que l'irréductible
de M1 n'est pas fait de noms de bibliothèques : ce sont des chaînes, des éditions de littéraux, de la prose, et des modules du dépôt du
commit que CommitPackFT ne contient pas.

## 2. L'inventaire et ce qui entre dans chaque base

### 2.1 Les sources

Chaque source est lue par `connaissance/sources.py` ; l'inventaire (`connaissance/inventaire.py`, 7 s, sortie
`data/connaissance/inventaire.json`) et l'ingestion lisent la même liste. Exemple : le fichier `logging/__init__.py` de
`/usr/lib/python3.13` est compté par l'inventaire et écrit par l'ingestion sous le chemin `stdlib/logging/__init__.py`.

| source | fichiers | lignes | ce qui est pris |
|---|---|---|---|
| bibliothèque standard | 549 `.py` + 110 modules en C | 283 914 | tout `/usr/lib/python3.13`, hors `test/`, `idlelib/`, `turtledemo/` ; un talon par module en C (§2.2) |
| paquets tiers | 131 paquets gardés | 7 885 217 ; 5 274 802 ingérées | les 200 noms tiers les plus importés par CommitPackFT, et ceux de Cortex (§2.3) |
| CommitPackFT | 38 148 (35 581 analysés) | 1 100 000 | les fichiers d'avant du partage du témoin, train 33 115 + dev 673 + test 1 779 analysables |
| Cortex | 280 (290 avec les fichiers écrits depuis) | 85 125 | `poc/`, hors `poc/data` |

Les noms tiers importés par les 38 148 fichiers d'avant de CommitPackFT, en nombre de fichiers : django 5 773, setuptools 3 887,
flask 1 099, pytest 1 006, numpy 902, requests 647, rest_framework 529, sqlalchemy 323, nose 288, mock 242. 6 048 noms distincts ;
10 752 imports nomment un module du même dépôt. Cortex importe takalaya 57, numpy 43, torch 42, pytest 28.

### 2.2 Les talons des modules écrits en C

**Ce que c'est.** `math`, `itertools`, `_socket`, `time`, `posix` n'ont pas de fichier `.py` : ils sont compilés. Sans fichier, `math.sqrt`
ne serait le nœud de rien. Un **talon** est un fichier `.py` écrit par introspection (`connaissance/talons.py`) : chaque nom du module
avec sa signature quand Python la donne, corps vides. Le début du talon de `math` :

    '''Talon écrit par introspection de math (Python 3.13.5) : signatures seules, corps vides.'''
    def acos(x, /): ...
    def atan2(y, x, /): ...
    e = 2.718281828459045

96 talons dans la base stdlib : 95 modules en C (hors modules de test de CPython) et `typing.py`, que l'analyseur refuse (il ne modélise
pas les paramètres de type de PEP 695) et qui est remplacé par son talon. `os.getcwd` est donc trouvé : `os.py` fait
`from posix import *`, et `posix` est un talon. Un talon écrivait d'abord des adresses mémoire (`_ctypes._memmove_addr =
140219408533440`) qui changent à chaque processus : la base n'était pas déterministe ; ces valeurs sont maintenant écrites `...`.

### 2.3 Les paquets tiers, leurs licences, et le budget

**La source.** 27 paquets sont dans `site-packages` du `.venv` ; 104 sont téléchargés depuis PyPI par `connaissance/paquets.py` sans rien
exécuter : la page JSON de PyPI donne la licence et les fichiers ; on prend une roue pure Python, sinon une roue CPython 3.13 Linux, sinon
l'archive source, et on n'en extrait que les `.py` et `.pyi` du paquet (453 Mo dans `poc/data/corpus/paquets/`). Ni `pip install` ni
`setup.py`.

**Les licences** (règle de CommitPackFT, PLAN-AGENT §11.3) : gardées MIT, BSD, Apache, PSF, ISC, ZPL, Unlicense, CC0, domaine public ;
écartées GPL, LGPL, AGPL, MPL, EPL. Lues dans l'expression SPDX, sinon les classifieurs PyPI (le champ `license` est souvent le texte
entier : celui de scipy commence par « Copyright (c) 2001-2002 Enthought »), sinon à la main dans le dépôt pour trois pages muettes
(pyglet BSD-3, peewee MIT, cookiecutter BSD-3) et python-dateutil (« Dual License » : Apache-2.0 ou BSD-3). Écartés : nose, PySide,
pygame, psycopg2 (LGPL), PyQt4, PyQt5 (GPL), hypothesis (MPL-2.0), tqdm (MPL-2.0 ET MIT : les deux s'appliquent), docutils (BSD, GPL et
domaine public selon les fichiers) ; tensorflow écarté à la main (plus d'un million de lignes).

**Ce qui est pris dans un paquet** : tout, sauf les dossiers de tests, d'exemples, de documentation, de code embarqué (`_vendor`), et les
sous-paquets privés de premier niveau de plus de 20 000 lignes, qui sont la machinerie interne d'un gros paquet et non son API
(`torch/_inductor` 215 514 lignes, `torch/_dynamo` 99 727, `torch/_functorch` 32 376) ; `numpy/_core` (41 147 lignes) et `torch/_C` (les
talons `.pyi` officiels du module en C) restent. Un premier essai écartait tout sous-paquet privé : `numpy.zeros` ne se résolvait plus
(il vient de `numpy/_core`).

**Le budget.** Mesuré sur la bibliothèque standard, une base fait 1 150 octets par ligne de source, et le processus qui écrit monte à
5,8 fois la taille de la base (il garde la base et les opérations de l'analyseur). Une base des 5,3 millions de lignes tierces aurait fait
≈ 6 Go et demandé ≈ 20 Go à ce processus, plus que le plafond de 20 Go de cet agent. D'où (`ingerer.parties_tiers`) quatre bases de moins
de 1,7 million de lignes chacune, dans l'ordre de l'inventaire : tiers-1 (django … tornado, 22 paquets), tiers-2 (scipy … scrapy, 22,
dont torch), tiers-3 (selenium … kombu, 54), tiers-4 (reversion … huggingface_hub, 28). Hors budget, sources gardées pour une base de plus :
transformers (1 166 534 lignes pour 1 fichier de Cortex), twilio (512 952 pour 32), sympy (481 745 pour 23), keras (302 675 pour 26),
theano (135 721 pour 20).

## 3. L'ingestion

### 3.1 Ce qu'on a sur le disque

`connaissance/ingerer.py` appelle l'analyseur Python de Cortex (`code_python.analyseur.Projet`, lu sans modification) puis son traducteur
vers takalaya V3 (`code_python.vers_v3.Traducteur`, sous-classé : le schéma est déclaré une fois par base, pas une fois par projet).
Une **unité** est un projet : toute la stdlib ; un paquet ; un dépôt de CommitPackFT (un même chemin vu à deux commits va dans une
variante `dépôt@2`, pour qu'un projet n'ait qu'une version de chaque fichier : 23 700 projets pour 19 195 dépôts) ; Cortex. Les ouvriers
(≤ 8, `poc/lancer.sh`) analysent ; un seul processus écrit, dans l'ordre des unités.

Dans `code-stdlib.rkyv`, le projet `stdlib` contient le dossier `stdlib`, qui contient le dossier `logging`, qui contient le fichier
`__init__.py`, qui contient le calque `fonction getLogger`. **En plus de ce qu'écrit l'analyseur**, le calque de chaque projet dénote chaque
module par son nom pointé (« logging » → le fichier `logging/__init__.py`, « logging.handlers » → `logging/handlers.py`) : trouver un module
est une lecture `resolve_name`.

À côté de chaque base, un dossier `code-<base>.index/`, lu en mmap :
- **l'index des formes** : pour chaque nœud composé (pas un calque), ses deux formes au sens de M1 (`mesures.couverture_code` : le
  sous-arbre entier jusqu'à 12 feuilles, et le nœud à un niveau, dont le vecteur est ses propres textes puis l'empreinte de chaque enfant),
  et pour chaque place du vecteur une clé de 64 bits `(sorte, forme, longueur, rang, valeur)`. L'appel `logging.getLogger(__name__)` y a 3
  clés de sous-arbre (une par feuille) et 2 de nœud à un niveau (l'enfant `fonction`, l'enfant `argument#1`). Trié par clé puis par nœud.
- **l'index des mots** : chaque nom lié (module, fonction, classe, variable, paramètre) coupé en mots minuscules (`getLogger` → get,
  logger, getlogger ; `setup_logging` → setup, logging, setup_logging), avec une priorité : 0 module, 1 définition, 2 nom de niveau
  fichier, 3 nom local.
- `fichiers.json` : chaque fichier, son projet, son calque, et pour CommitPackFT son numéro de ligne et son côté du partage (train, dev,
  test), pour que P3 ne prenne que le train.

### 3.2 Les bases, en chiffres

Lecture d'une ligne : la base tiers-2 (22 paquets dont torch) a 4 019 fichiers analysés, 1 637 294 lignes, fait 1 721 Mo et 5 080 601 ids ;
écrite en 181 s ; le processus qui écrit a culminé à 6,9 Go, l'ouvrier le plus gros (celui de torch, 651 102 lignes) à 5,8 Go.

| base | fichiers | lignes | taille | ids | occurrences | durée | principal au pic | ouvrier au pic | index | refusés par l'analyseur |
|---|---|---|---|---|---|---|---|---|---|---|
| stdlib | 644 (96 talons) | 286 366 | 330 Mo | 1 004 502 | 767 079 | 81 s (8 ouvriers) | 1,9 Go | 3,1 Go | 41 Mo | 0 (typing remplacé par son talon) |
| tiers-1 | 2 922 | 1 378 921 | 1 388 Mo | 4 100 195 | 3 366 682 | 86 s (6) | 4,9 Go | 2,0 Go | 192 Mo | 4 |
| tiers-2 | 4 019 | 1 637 294 | 1 721 Mo | 5 080 601 | 4 209 003 | 181 s (6) | 6,9 Go | 5,8 Go | 239 Mo | 0 |
| tiers-3 | 4 862 | 1 693 401 | 1 814 Mo | 5 397 605 | 4 481 752 | 104 s (6) | 5,8 Go | 1,5 Go | 257 Mo | 12 |
| tiers-4 | 2 051 | 556 186 | 609 Mo | 1 842 795 | 1 381 120 | 35 s (6) | 2,4 Go | 1,0 Go | 73 Mo | 1 |
| commitpackft | 35 581 | 1 017 148 | 1 278 Mo | 3 929 280 | 2 923 887 | 80 s (8) | 6,5 Go | 0,2 Go | 189 Mo | 2 567 (Python 2) |
| cortex | 290 | 89 417 | 230 Mo | 704 143 | 551 789 | 35 s (6) | 1,4 Go | 1,9 Go | 31 Mo | 0 |

Les 17 fichiers tiers refusés emploient la syntaxe de PEP 695 (`numpy/polynomial/_polytypes.py`, `numpy/random/_generator.py`…) ; un
paquet tiers n'a pas de talon (il faudrait l'importer, donc exécuter son code pour ceux qu'on a téléchargés).

**Le déterminisme** (`data/connaissance/determinisme/verifier.sh`, `verdict.txt`) : deux ingestions de la stdlib, 8 ouvriers chacune,
donnent la même base octet pour octet et les mêmes 12 fichiers d'index.

**La forme relue dans la base est celle de l'index.** L'index est écrit depuis l'analyseur ; la recherche relit un nœud dans la base. Sur
3 000 nœuds composés tirés au hasard dans la stdlib, la forme relue (`Corpus.requetes_du_noeud`) donne les mêmes clés que l'index pour
2 981 (99,4 %). Un premier essai n'en donnait que 2 200 : la base rend les parties d'un nœud dans un autre ordre que l'analyseur
(`affectation` : `valeur` avant `cible#1`) ; elles sont maintenant rangées par l'octet de début de chaque enfant, l'ordre du texte.

## 4. La recherche

### 4.1 Les trois fonctions, sur des cas réels

`connaissance/recherche.py`, classe `Corpus` : les 7 bases ouvertes ensemble, chacune par `takalaya.Archive.open` (mmap, rien n'est
chargé) ; un **id global** est `base << 40 | id`, la convention de `Archives.compose` (takalaya D60).

- **`resoudre_import(module, nom)`** : le plus long préfixe du chemin pointé qui est un module (une lecture `resolve_name` dans le projet
  de la stdlib, du paquet tiers de même premier nom, de Cortex, ou du dépôt demandé), puis chaque nom suivant cherché DANS le calque
  courant, en suivant les imports. Exemples : `("os.path", "join")` → `os.py` lie `path` par `import posixpath as path` (une variable,
  deux liaisons selon la plateforme ; la première, posixpath) → `fonction join` de `posixpath.py`, ligne 72 ; `("django.db.models",
  "CharField")` → `django/db/models/__init__.py` fait `from django.db.models.fields import *` → la classe de `fields/__init__.py`,
  ligne 1246 ; `("torch.nn", "Linear")` → `torch/nn/modules/linear.py`, ligne 53. Un nom que `resolve_name` trouve en remontant (un
  natif, un nom du dossier) n'est pas compté : `("logging", "open")` → rien.
- **`chercher(mot, portee)`** : la plage du mot dans l'index des mots, triée par priorité, base (stdlib, tiers, Cortex, CommitPackFT) et
  longueur. `chercher("logging")` → `logging`, `logging.config`, `logging.handlers` (stdlib), puis `flask.logging`, `_pytest.logging`… ;
  `chercher("serializer", "tiers")` → `yaml.serializer`, `sqlalchemy.ext.serializer`, `django.db.migrations.serializer`… La portée est
  une base, un projet (`"django"` : filtré par la plage d'ids du projet, contiguë parce que les projets sont écrits l'un après l'autre),
  ou l'id d'un calque.
- **`formes_proches(noeud, changements_max=2, limite=20, ancree=False)`** : relit le sous-arbre du nœud, calcule ses deux formes et ses
  vecteurs de feuilles, puis dans chaque base les nœuds de même forme qui ont au moins `L − 2` places égales (au moins 1 si ancrée). Par
  le principe des tiroirs, un tel nœud est égal sur au moins une des `L − besoin + 1` places les plus rares : seules ces plages-là
  fournissent les candidats, dont les égalités sont ensuite comptées par recherche dichotomique dans les autres plages (triées par nœud).

### 4.2 Les temps

Mesurés par `python -m connaissance.recherche` (`data/connaissance/temps_recherche.json`), les 7 bases ouvertes, machine sans autre
calcul de cet agent ; un appel chauffe les caches avant la mesure. Lecture : `formes_proches` sur 406 nœuds tirés au hasard (58 par base)
prend 2,4 ms en médiane.

| recherche | essais | trouvés | moyen | médiane | 90ᵉ centile | max |
|---|---|---|---|---|---|---|
| `resoudre_import` | 24 imports (dont 2 inconnus) | 22 | 0,026 ms | | | 0,21 ms (`os.path.join` : la variable `path` suivie) |
| `chercher` | 7 mots × portées | 7 | 0,19 ms | | | 0,42 ms (`parse`, tout le corpus) |
| `formes_proches` | 406 nœuds | 384 | 2,8 ms | 2,4 ms | 4,8 ms | 12,6 ms |
| `formes_proches`, ancrée | 406 nœuds | 360 | 2,0 ms | 1,4 ms | 4,2 ms | 9,1 ms |

Cible du plan (< 5 ms) tenue en moyenne et au 90ᵉ centile ; le maximum la dépasse pour les nœuds dont une forme courte est très
fréquente (une forme à 2 feuilles sans ancrage : tous les nœuds de cette forme sont candidats). Une première version mettait 31 ms en
médiane : la sélection des meilleurs candidats se faisait en Python sur 45 000 candidats par appel ; elle se fait maintenant par numpy.

### 4.3 M1 après ingestion

**La mesure** (`poc/mesures/couverture_corpus.py`, qui importe `couverture_code.py` sans le modifier ; 46 s sur 6 ouvriers ; sorties
`data/mesures/couverture_corpus.*`). Pour chaque valeur neuve de M1 qui n'est ni en (a) ni en (b), deux voies nouvelles, lues dans les
bases :
- **(b+) pointable par la base** : un module, un nom importé, l'attribut d'un module résolu par les imports du fichier, ou le mot-clé
  d'un appel dont l'appelé est une fonction ou une classe de la base (le paramètre de la fonction, ou de son `__init__`). Exemple réel
  (CommitPackFT 35280, plotnine, « Add more granular date locators ») : `from matplotlib.dates import MinuteLocator` → `MinuteLocator` est
  la classe de `matplotlib/dates.py`, ligne 1608. L'origine est « bibliothèque » (stdlib, tiers) ou « dépôt » (le projet du même dépôt dans
  la base CommitPackFT, hors du fichier du commit et de ses autres versions) ;
- **(c4) copiable depuis les bibliothèques** : la requête de copie de M1 (`couverture_code.sources_de_copie`), cherchée dans l'index des
  formes des bases stdlib et tiers. Exemple réel (CommitPackFT 4770, snapsat, « Add random functionality to map move ») : la référence
  `lng` est copiée d'un sous-arbre de même forme de la stdlib ou d'un paquet tiers, à au plus 2 feuilles près.

L'ordre de M1 est gardé, (b+) juste après (b), (c4) juste après (c3) : a1, a2, b, b+, c1, c2, c3, c4, d, e, f. Une valeur qui était
copiable (c1–c3) et devient pointable passe en (b+) : le total ne change que par les valeurs qui quittent (d), (e) ou (f).

**Les contrôles d'abord**, parce qu'ils disent si la base remplace la mesure sur les fichiers :
- la copie lue dans la base CommitPackFT, avec les gardes de M1 contre la fuite (`couverture_code.niveau_de_copie` : ni la ligne elle-même,
  ni le même commit, ni une autre version du même fichier), retrouve (c2) et (c3) de M1 **valeur pour valeur et au même niveau** : dev
  1 517 / 1 517, test 3 870 / 3 870, Cortex (c3) 586 / 586 ;
- les valeurs que M1 couvrait par introspection (b) sont des nœuds de la base : dev 277 / 293, test 1 051 / 1 107, Cortex 674 / 729
  (94 %). Les 72 autres de dev et test, lues : des méthodes d'une valeur de module (`os.environ.get` 13, `sys.stdout.write` 10,
  `.insert`, `.flush` : la base sait que `environ` est une variable de `os`, pas que c'est un `_Environ`), des noms créés à l'exécution
  (`re.IGNORECASE` par `globals().update(…)`, `hashlib.md5`, `six.moves`), et des modules retirés en Python 3.12 (`distutils.dir_util`,
  `distutils.ccompiler`) ou anciens (`pip.req`, `pip.download`) que les sources de 2026 n'ont plus.

**La répartition.** Lecture d'une ligne : sur CommitPackFT dev, 215 valeurs (3,0 %) sont pointables par la base sans être en (a) ni (b) ;
82 sont copiables depuis les bibliothèques seulement ; il reste 1 328 irréductibles au lieu de 1 393.

| catégorie | dev, M1 | dev, après P2 | test, M1 | test, après P2 | Cortex, M1 | Cortex, après P2 |
|---|---|---|---|---|---|---|
| (a1) + (a2) + (b) | 2 591 | 2 591 | 7 874 | 7 874 | 29 175 | 29 175 |
| (b+) pointable par la base | — | 215 | — | 646 | — | 380 |
| (c1) + (c2) + (c3) | 2 213 | 2 020 | 5 801 | 5 253 | 14 618 | 14 255 |
| (c4) copie depuis les bibliothèques | — | 82 | — | 328 | — | 464 |
| (d) message | 171 | 165 | 506 | 457 | 877 | 819 |
| (e) nom nouveau | 740 | 707 | 1 950 | 1 855 | 4 402 | 4 225 |
| (f) irréductible | 1 393 | 1 328 | 3 634 | 3 352 | 13 218 | 12 972 |
| **(a)–(e)** | **80,4 %** | **81,3 %** | **81,6 %** | **83,0 %** | **78,8 %** | **79,2 %** |
| (a)–(e), copie ancrée | 75,5 % | 77,0 % | 76,9 % | 78,9 % | 75,6 % | 76,2 % |
| (a)–(d), sans le nom nouveau | 70,0 % | 71,4 % | 71,7 % | 73,7 % | 71,7 % | 72,4 % |
| fichiers entièrement couverts | 261 / 665 | 269 / 665 | 699 / 1 755 | 749 / 1 755 | 8 / 331 | 8 / 331 |

**Ce que deviennent les (f) de M1**, par ce qu'elles étaient (dev ; test entre parenthèses) : sur 192 (387) « modules ou noms importés
tiers ou du dépôt », 14 (75) pointables et 4 (17) copiables ; sur 52 (71) attributs de modules tiers, 4 (12) pointables et 3 (8) copiables ;
sur 389 (1 146) chaînes neuves, 11 (51) copiables ; sur 303 (615) éditions de littéraux voisins, 8 (17) ; commentaires et docstrings : 0.

**Pourquoi les noms tiers et du dépôt restent** (dev, 178 des 192 non couverts, lus un par un sur 40) : ce sont presque tous des
**modules du dépôt du commit** dont le fichier n'est pas dans CommitPackFT, qui ne garde que les fichiers touchés par un commit : 14 des 40
viennent du seul dépôt `nickpowersys/CaaR` (`caar.cleanthermostat`, `create_cycles_df`, `plot_temps_xy`…), d'autres de
`OpenTreeOfLife/opentree`, `cemsbr/python-openflow` (`pyof.foundation.basic_types`, `GenericStruct`), `deliveryhero/lymph`. Les paquets
tiers manquants sont rares dans ces 40 (`oslo_i18n`, non ingéré ; `djangoautoconf`, paquet du même auteur que le dépôt). Pointer ces noms demande le dépôt entier à la date du commit.

**Dix valeurs (f) de M1 devenues couvertes** (CommitPackFT dev et test, tirées par hachage, graine 20261101, une par fichier) :
1. 40155 `elijah513/scrapy` « Test verifying that CrawlerRunner populates spider class set » : le module `scrapy.crawler` → (b+), fichier
   `scrapy/crawler.py` (tiers-2) ;
2. 52997 `gmflanagan/waterboy` « Make the config object lazy for old Djangos » : `SimpleLazyObject` → (b+), classe de
   `django/utils/functional.py`, ligne 383 ;
3. 4929 `foauth/foauth.org` « Fix token retrieval for Netflix » : `SIGNATURE_TYPE_QUERY` → (b+), variable de
   `oauthlib/oauth1/rfc5849/__init__.py` ;
4. 35280 `has2k1/plotnine` « Add more granular date locators » : `MinuteLocator` → (b+), classe de `matplotlib/dates.py`, ligne 1608 ;
5. 50071 `andreif/djedi-cms` « Add tests for rendering cms admin » : `AdminLogNode` → (b+), classe de
   `django/contrib/admin/templatetags/log.py`, ligne 6 ;
6. 23340 `CTPUG/wafer` « Add validator to initial user migration » : `django.core.validators` → (b+), fichier de Django ;
7. 29795 `jstutters/Plumbium` « Update to work with recorders submodule » : `plumbium.recorders` → (b+) « dépôt », le dossier
   `plumbium/recorders` du même dépôt dans la base CommitPackFT ;
8. 52749 `DZwell/learning_journal` « Add bridge between Entry and User » : `sqlalchemy.orm` → (b+), `sqlalchemy/orm/__init__.py` ;
9. 27523 `grundleborg/mesosphere` « Make sure slugs are unique and not integer only » : la chaîne `"_"` → (c4), copiée d'un sous-arbre
   de même forme de la stdlib ou d'un paquet tiers ;
10. 31830 `verdel/plex2myshows` « Fix getting unwatched episodes from Plex » : l'attribut `watched` → (c4).

**Dix valeurs restées irréductibles** (CommitPackFT dev, même tirage) : `'Limit'` (4246, « Add first model for Enrollment application »,
chaîne neuve) ; `UniqueFieldsMixin` (55142, `drf-writable-nested`, nom importé d'un module du dépôt absent de CommitPackFT) ;
`synchronize_motion_states` (17927, attribut d'un objet de type inconnu) ; `btVector3Array` (37975, attribut d'un module compilé du dépôt) ;
`u"%s"` (21634, `pgcli`, édition d'un littéral voisin) ; `'core id'` (16044, `plyer`, « Add CPU count for GNU/Linux », clé d'un format
extérieur) ; `GenericStruct` (50619, `python-openflow`, module du dépôt) ; `'access only your public photos'` (34620, prose dans une
chaîne) ; `'position__organization__parent__stats__slug'` (22420, édition d'un littéral) ; `"PYTHONUNBUFFERED"` (52135, nom de variable
d'environnement).

### 4.4 Cortex et la fuite

La base `code-cortex.rkyv` est le `poc/` d'aujourd'hui : elle contient la suite des 100 commits mesurés (le code qu'ils ajoutent).
Comptée comme source, elle porterait Cortex à 90,9 % (89,9 % en ancrée) : 621 valeurs (f) deviendraient pointables (des modules et des
fonctions créés par le commit lui-même ou un commit suivant), et 10 341 valeurs seraient copiées depuis ce `poc/` (c4), dont le code
même que le commit écrit. Ce chiffre est une **borne haute avec fuite**, pas un résultat ; le chiffre
honnête pour Cortex est 79,2 % (76,2 % ancré), sans la base Cortex. Une base de Cortex au commit parent de chaque commit (comme (c2) de M1,
qui relit les blobs git) est ce qu'il faudrait.

## 5. Ce qui reste

1. **Les modules du dépôt** : la cause principale des noms non couverts (§4.3). CommitPackFT n'a qu'un fichier par commit ; il faudrait
   cloner les dépôts (19 195, licence permise) à la date de chaque commit, ou au moins ceux du dev et du test (1 342).
2. **Les attributs d'objets de type inconnu** (dev 50, test 112, Cortex 201 en (f)) : `x.append` sur une variable. La base sait pointer
   la méthode d'une classe ; il manque le type de `x` (inférence, ou les types observés par trace de P4, `code_python/traceur_types.py`).
3. **L'héritage** dans `resoudre_import` : un attribut hérité d'une classe de base (`models.Model.objects`) n'est pas suivi.
4. **Les paquets hors budget** (transformers, twilio, sympy, keras, theano, 2,6 millions de lignes) et tensorflow : une cinquième base
   (≈ 3 Go) les prendrait ; leurs sources sont téléchargées.
5. **Les fichiers que l'analyseur refuse** (PEP 695 : 17 fichiers tiers ; Python 2 : 2 567 fichiers de CommitPackFT) : relève de
   `code_python/analyseur.py`, hors de ce chantier.
6. **Pour P3** : `fichiers.json` de la base CommitPackFT donne le côté du partage de chaque fichier (train 33 115) ; un générateur de trous
   doit s'y restreindre. L'index des formes donne déjà, pour chaque nœud, ses sources de copie.
7. La copie (c4) et le pointage (b+) disent qu'une source **existe** ; ils ne disent pas qu'un modèle la trouvera parmi les centaines de
   candidats (`formes_proches` en rend 20, triés par nombre de changements).

## 6. Ce qu'il faut à takalaya

1. **`Archives` (plusieurs bases) n'a pas les lectures de calque** : ni `resolve_name`, `resolve_name_as`, `calque_parent`,
   `calque_path`, `calque_type`, `span`, `sources_in_family`, `links_in_family`, `denotations`. `recherche.py` ouvre une `Archive` par base
   et compose les ids lui-même (`base << 40 | id`), avec la même convention.
2. **Pas d'index des formes.** `matching` cherche des parties exactes ; une occurrence est unique par son octet (D74), donc deux appels
   `logging.getLogger(x)` de deux fichiers ne partagent aucune partie au-dessus des feuilles. « Les composés de même tête, mêmes rôles,
   mêmes attributs non textuels, à au plus k feuilles près » est calculé hors de takalaya (`code-*.index/places.npy`, 1,6 à 10,6 millions
   de clés par base). Une projection de forme (la tête et les rôles, sans les feuilles de texte), indexée, le ferait dans takalaya.
3. **Pas de recherche par mot dans les étiquettes** : `denotations(texte)` est exact. `chercher` a son propre index (mots coupés en casse
   de chameau et autour des `_`).
4. **L'ordre de `parts()`** n'est pas celui de la création (une `affectation` rend `valeur` avant `cible#1`) ; il faut relire l'étendue
   de chaque enfant pour retrouver l'ordre du texte. Un rang de création, ou l'ordre de création gardé, l'éviterait.
5. **Pas de test vectorisé d'appartenance à un calque** (`is_in_calque` n'est pas dans `Archive`) : le filtre par projet de `chercher`
   repose sur le fait que les ids d'un projet sont contigus dans une base écrite projet par projet.

## 7. Fichiers, commandes, commits

- Inventaire : `cd poc && ./lancer.sh ../.venv/bin/python -m connaissance.inventaire` (7 s).
- Paquets : `./lancer.sh ../.venv/bin/python -m connaissance.paquets --telecharger` (→ `data/connaissance/paquets.json`).
- Ingestion : `./lancer.sh ../.venv/bin/python -m connaissance.ingerer --base stdlib|tiers-1|tiers-2|tiers-3|tiers-4|commitpackft|cortex
  --ouvriers 6` ; rapports dans `data/takalaya/code-<base>.index/rapport.json`.
- Temps : `../.venv/bin/python -m connaissance.recherche` ; M1 après P2 : `./lancer.sh ../.venv/bin/python -W ignore -m
  mesures.couverture_corpus --ouvriers 6` (46 s).
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k connaissance` → 7 verts (une mini-base écrite par le test avec les vrais
  `logging/__init__.py`, `os.py`, `posixpath.py`, `genericpath.py` : `logging.getLogger`, `os.path.join`, `chercher`, une forme proche à
  1 changement, l'accord forme relue / index, l'ordre des catégories).
- Commits : `02110de` (inventaire, paquets, talons, ingestion, recherche, 6 tests), `2618f2e` (CommitPackFT et Cortex, `import *`,
  sous-paquets privés, `couverture_corpus.py`, temps), puis celui de ce rapport.
