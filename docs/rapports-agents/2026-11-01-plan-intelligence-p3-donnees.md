# P3 de PLAN-INTELLIGENCE, partie données : le jeu de remplissage de trous au niveau des nœuds (1ᵉʳ novembre 2026)

Agent : P3 de `docs/PLAN-INTELLIGENCE.md` §2.7 et §4, partie données (Opus). Aucun entraînement. Code : `poc/trous/` (`generer.py`,
`jeu.py`, `borne.py`) ; tests `poc/tests/test_trous.py` (6 verts). Sorties : `poc/data/jeux/trous/` (non versionné). Aucun fichier de
`poc/pilote/`, `poc/reflexion/`, `poc/connaissance/`, `poc/code_python/`, `poc/temoin/`, `poc/intellect/`, `takalaya/` n'a été modifié ;
les bases `poc/data/takalaya/code-*.rkyv` sont lues seulement.

## 0. De quoi il s'agit, sur un cas

**Une tâche de trou.** On prend une fonction déjà écrite, on retire un sous-arbre, et la tâche est de le recréer. Cas réel (bibliothèque
standard, `_android_support.py`, ligne 134, méthode `BinaryLogStream.fileno`) ; ce que le pilote reçoit :

```python
def fileno(self):
        if self._fileno is None:
            raise ⟨TROU⟩
        return self._fileno
```

Le texte retiré est `io.UnsupportedOperation("fileno")`. La marque `⟨TROU⟩` est à la place de ces 33 octets.

**La sorte du trou** dit quel genre de sous-arbre a été retiré : `appel` (un appel de fonction, ici), `condition` (le test d'un `if`,
d'un `while`, d'un `x if c else y`, d'un `assert`), `boucle` (un `for` ou un `while` entier), `affectation`, `argument` (un argument d'un
appel, positionnel ou nommé), `retour` (un `return`), `expression` (toute autre expression : un attribut, une opération, un nom…).

**La taille** est le nombre de nœuds de l'analyseur Python de Cortex (`code_python`) dans le sous-arbre retiré : 1 à 12. Ici 4 : l'appel,
l'attribut `UnsupportedOperation`, le nom `io`, le littéral `"fileno"`.

**La cible typée** est ce sous-arbre décrit nœud par nœud : type, rôle dans le parent, attributs non textuels, enfants. Ici :
`appel` au rôle `exception` d'un `lever` → `fonction` : `attribut{contexte: lecture}` → `objet` : `nom` ; `argument#1` : `littéral{sorte:
str}`. Chaque nœud porte son id dans la base takalaya (`code-stdlib.rkyv` : l'appel est le nœud 10977, son parent le `lever` 10979).

**Une feuille** est un texte de la cible : un nom, le texte d'un littéral, un commentaire (la définition de M1, `couverture_code.feuilles`).
Ici trois : `UnsupportedOperation`, `io`, `"fileno"`.

**L'origine d'une feuille** dit par quelle voie le pilote peut l'obtenir sans écrire de lettres, dans cet ordre (la première qui
s'applique) :

- (a) **portée** : un nom visible au site dans la fonction AVEC le trou — liés dans la fonction hors du trou, fonctions englobantes,
  fichier, natifs ; un membre de la classe pour `self.x` ; un paramètre d'une fonction du fichier pour `f(k=…)` ; un nom lu ailleurs
  dans la fonction ; un nom lié plus haut dans le trou lui-même. Ici `io` : importé par le fichier ; `Archive.resolve_name("io",
  fonction)` le pointe (nœud 10204).
- (b) **import** : le nœud trouvé dans les bases de P2 par `Corpus.resoudre_import` (module, nom importé, attribut d'un module importé,
  mot-clé d'une fonction ainsi trouvée) ; ou une méthode d'un type natif sur un littéral (`", ".join`). Ici `UnsupportedOperation` :
  `resoudre_import("io", "UnsupportedOperation")` → la classe de `_io.py` ligne 171 (nœud 36136).
- (c) **copie** : un sous-arbre de même forme déjà écrit — dans le fichier hors du trou, dans le même projet, ou dans le corpus
  d'entraînement — avec au plus 2 feuilles différentes et la valeur à sa place (la recherche de `Corpus.formes_proches`, sur l'index des
  formes de P2). Ici `"fileno"` : `self._unsupported("fileno")` dans `_pyio.py` ligne 503 a la même forme (appel d'attribut à un argument
  chaîne) et la même chaîne, 2 autres feuilles différentes. La copie est **ancrée** quand une autre feuille que la valeur est aussi égale ;
  celle-ci ne l'est pas.
- (d) **littéral** : un littéral égal, ou voisin (`difflib` ≥ 0,6, la règle de M1 : `'0.2.0.dev1'` depuis `'0.2.0.dev0'`), d'un littéral du
  fichier hors du trou.
- (e) **nom nouveau** : une définition (cible d'affectation, de `for`) que rien d'autre ne couvre.
- (f) **irréductible** : le reste (une chaîne neuve, l'attribut d'un objet de type inconnu…).

**Reconstructible** : toutes les feuilles du trou sont en (a)–(e). Ce trou-ci l'est ; en copie ancrée seulement, il ne l'est pas. **La
borne** est la part des trous reconstructibles : le plafond de ce qu'une génération typée (créer un nœud du type accepté, remplir les
trous par pointage, copie, édition, nom nouveau) peut réussir sur ce jeu.

## 1. Chiffres bruts

- **Trous** : **1 023 500** (cible 1 M), dont **444 700 au rang ≤ 3** (le jeu principal : au plus 3 trous par fonction, comme demandé) ;
  148 540 fonctions d'au moins 3 instructions, sur 278 912 fonctions dans 47 527 fichiers sources. Au plus 3 trous par fonction, le corpus
  ne donne que 444 700 trous : le million s'obtient en tirant jusqu'à 7 trous par fonction (§2.3) ; les 3 premiers sont les mêmes.
- **Durée** : 268 s, 8 ouvriers (`poc/lancer.sh`) ; **3 825 trous/s** ; mémoire anonyme ≤ 881 Mo par ouvrier, 888 Mo pour le principal
  (les bases sont lues en mmap). Deux exécutions donnent les mêmes comptes.
- **Taille sur le disque** : **236 Mo** (247 Mo avec l'index), soit 241 octets par trou compressé ; index 37,9 Mo.
- **Contrôle octet pour octet** sur 10 000 trous tirés par hachage, relus dans les bases takalaya : texte avec trou + texte supprimé =
  texte de la fonction dans la base **10 000 / 10 000** ; texte supprimé = étendue du nœud retiré dans la base **10 000 / 10 000** ; chaque
  feuille de la cible présente dans le texte supprimé **10 000 / 10 000**. En 11,5 s.
- **Borne** (jeu principal) : **94,8 %** des trous reconstructibles ; 89,9 % en copie ancrée ; **62,1 % sans aucune copie** ; 97,7 % des
  feuilles en (a)–(e). Par sorte de 91,6 % (appel) à 97,6 % (expression) ; de 95,9 % à la taille 1 à 86,1 % à la taille 12.
- **Partage** par fichier, 98 / 1 / 1 par le hachage du texte : train 1 014 046 trous (26 259 fichiers), **dev 4 466** (269 fichiers),
  **test 4 988** (270 fichiers) ; 1 141 trous de dev et 777 de test retirés parce que le texte de leur fonction est aussi dans un fichier
  de train ; 0 fonction commune entre les côtés.
- **Lecteur** : 11 900 trous/s lus, **10 200 trous/s lus et mis en état** (lots de 64, mélangés) ; chargement des tables de fichiers 3,4 s
  une fois.

## 2. Le générateur (`poc/trous/generer.py`)

### 2.1 Les sources

Les bases de P2 côté entraînement seulement : `code-stdlib` (hors les 96 talons, fichiers écrits par introspection aux corps vides),
`code-tiers-1` à `-4`, et de `code-commitpackft` les fichiers que `fichiers.json` met en `train`. Exclus : la base Cortex (elle contient le
code des 100 commits d'évaluation), les 2 456 fichiers de dev et de test de CommitPackFT, et tout fichier de train qui serait une autre
version d'un fichier de dev ou de test (même dépôt sans `@k`, même chemin : 0 trouvé). Le même masque s'applique aux sources de copie (c).

Le texte d'un fichier est lu dans la base (`Archive.source`) puis réanalysé par l'analyseur de Cortex, fichier par fichier
(`analyser_sources`), sans en écrire les opérations ; les étendues sont celles de la base (vérifié par le contrôle octet pour octet).
546 fichiers sont vides (des `__init__.py`).

| base | fichiers sources | dont train / dev / test | trous (rang ≤ 7) | trous (rang ≤ 3) |
|---|---|---|---|---|
| stdlib | 548 | 534 / 4 / 10 | 52 379 | 22 901 |
| tiers-1 | 2 922 | 2 859 / 26 / 37 | 215 664 | 93 849 |
| tiers-2 | 4 019 | 3 949 / 34 / 36 | 230 819 | 100 167 |
| tiers-3 | 4 862 | 4 773 / 57 / 32 | 284 750 | 123 631 |
| tiers-4 | 2 051 | 1 998 / 32 / 21 | 65 527 | 28 488 |
| commitpackft | 33 125 | 32 469 / 308 / 348 | 174 361 | 75 664 |

### 2.2 Ce qui peut être un trou

Un nœud du corps d'une fonction d'au moins 3 instructions (hors docstring), rangé dans cette fonction, de taille 1 à 12, d'une des sept
sortes. Sont exclus : un sous-arbre qui contient un calque (`lambda`, compréhension : il faudrait créer une portée), un nœud à
l'intérieur d'une chaîne formatée, une docstring, les commentaires et lignes vides seuls, la signature (nom, paramètres, défauts,
décorateurs, annotation de retour). Exemple : dans `if f(x):`, `f(x)` est une `condition` ; dans `g(f(x))`, `f(x)` est un `appel` et `x`
un `argument`.

### 2.3 Le tirage

Graine 20261101, par hachage blake2b. Pour chaque fonction, les sortes présentes sont rangées par le hachage de (fonction, sorte) ; puis,
tour par tour, chaque sorte donne son candidat suivant (rangés par le hachage du nœud). Les 3 premiers trous d'une fonction sont donc de 3
sortes différentes quand elle en a 3, et ne dépendent pas du nombre tiré (test `test_le_tirage_ne_depend_pas_de_k`). Le rang (1 à 7)
est écrit dans chaque trou et dans l'index.

Pourquoi 7 : le corpus a 148 551 fonctions d'au moins 3 instructions ; celles qui ont des trous dans le jeu écrit : stdlib 7 622, tiers
114 994, CommitPackFT 25 218 ; à 3 trous par fonction, 444 700 trous ; à 7, 1 023 500 (6,9 par fonction). Les trous de rang 4 à 7 viennent des mêmes fonctions : ils
apprennent la même fonction sous d'autres trous, ils n'ajoutent pas de code nouveau.

Trous par sorte (rang ≤ 3 ; rang ≤ 7) : appel 84 104 ; 197 818 — condition 60 386 ; 125 168 — boucle 3 185 ; 6 196 — affectation 73 120 ;
166 130 — argument 79 021 ; 188 944 — retour 50 582 ; 102 248 — expression 94 302 ; 251 567. Taille moyenne 3,6 nœuds, 2,6 feuilles.
Les boucles sont rares : un `for` avec son corps dépasse vite 12 nœuds.

### 2.4 Le format

Une ligne JSON par trou. Champs, sur le cas du §0 :

- `id` `"stdlib:6:4970:appel"` (base, numéro du fichier dans `fichiers.json`, octet de début, type) ; `rang` ; `côté` ; `base`,
  `fichier`, `chemin`, `projet` ;
- `fonction` : `nom` (`BinaryLogStream.fileno`), `calque` (id de base de la fonction), `début`, `fin` (octets dans le fichier), `ligne`,
  `fichier_calque`, `empreinte` (hachage du texte de la fonction) ;
- `trou` : `sorte`, `type`, `taille`, `noeud` (10977, id de base du nœud retiré), `parent` (10979), `rôle` (`exception`), `type_parent`
  (`lever`), `début`, `fin`, `ligne` ;
- `texte_supprimé`, `texte_avec_trou` (la fonction, marque `⟨TROU⟩`), `position` (indice de la marque, en caractères), `marque` ;
- `cible` : liste en ordre préfixe ; chaque nœud `{type, rôle, attributs, enfants: [indices], feuilles: [{clé, valeur, sorte, origine,
  sous, …}]}` ; une feuille en (a) ou (b) porte `pointé` (l'id du nœud à pointer), une feuille en (c) porte `source` (`base`, `noeud`,
  `changements`, `ancrée`, `provenance`, `forme`), une feuille en (d) éditée porte `voisin` ;
- `ids_base` : l'id de base de chaque nœud de la cible ; `portée` (§5) ; `origines` (comptes), `feuilles`, `reconstructible`,
  `reconstructible_ancrée`, `reconstructible_hors_prose`.

Les ids : `fonction.calque`, `trou.noeud`, `trou.parent`, `ids_base` sont des ids **de la base du trou** ; `pointé` et `source.noeud` sont
des ids **globaux** `base << 40 | id`, dans l'ordre d'ouverture de `Corpus(["stdlib", "tiers", "commitpackft"])` : stdlib 0, tiers-1 à 4 =
1 à 4, commitpackft 5 (la convention de P2). Le test `test_trois_trous_reconstruits_octet_pour_octet` vérifie que chaque nœud de la cible a
le type et les parties (rôle → enfant) de son nœud de base.

Fichiers (`poc/data/jeux/trous/`) : `train-<base>.jsonl.gz` (6 fichiers), `dev.jsonl.gz`, `test.jsonl.gz`, chacun fait de membres gzip de
512 lignes (un membre se décompresse seul) ; `fichiers-<base>.jsonl.gz` (par fichier : imports, noms liés au niveau du fichier,
littéraux avec leur octet) ; `index.npy` (une ligne par trou : côté, base, paquet, décalage et longueur du membre, ligne, fichier, sorte,
taille, rang, feuilles, reconstructible, ancrée, hors prose, empreinte de la fonction) ; `manifeste.json` (graine, comptes, durée, débit,
taille, partage) ; `verification.json` ; `borne.json` ; `preparation.npz` (par fichier source : empreinte du texte, famille, source
permise, côté).

## 3. La borne (`poc/trous/borne.py`)

### 3.1 En tout, et sous d'autres hypothèses sur la copie

Lecture d'une ligne : « sans copie, 62,1 % » veut dire que si la voie (c) n'existait pas, 62,1 % des 444 700 trous du jeu principal
auraient encore toutes leurs feuilles en (a), (b), (d) ou (e). Le cas du §0 tombe dans cette différence : sa chaîne `"fileno"` n'est
couverte que par une copie depuis le projet.

| hypothèse | trous reconstructibles |
|---|---|
| sans copie | 62,1 % |
| copie depuis le fichier seul (hors du trou) | 70,6 % |
| copie depuis le fichier et le projet | 80,3 % |
| copie depuis tout le corpus d'entraînement (**le chiffre principal**) | **94,8 %** |
| copie ancrée seulement, tout le corpus | 89,9 % |
| hors prose (commentaires, docstrings, lignes vides retirés du compte) | 94,9 % |

Même chiffre principal sur le jeu entier (rang ≤ 7) : 94,9 % ; par côté : train 94,8 %, dev 94,9 %, test 95,1 % ; par base : stdlib 97,4 %,
tiers 95,8 à 97,0 %, CommitPackFT **85,8 %** (78,5 % en ancrée).

**Comparaison avec M1 (80,4 %).** Les deux chiffres ne mesurent pas la même chose. M1 compte les **valeurs** qu'un commit **ajoute** :
des noms neufs, des chaînes neuves, des modules du dépôt. Un trou retire du code **existant** : ses noms restent liés ou lus autour du
trou (70,5 % des feuilles sont en portée). Au niveau des feuilles, comparable à M1 : 97,7 % ici contre 80,4 %. Au niveau d'une unité
entière : 94,8 % des trous contre 39,2 % des fichiers de commit entièrement couverts. Sans copie, les deux se rapprochent : 62,1 % des
trous, 61,7 % des valeurs de M1. Sur CommitPackFT (le code le plus proche des commits), la borne tombe à 85,8 %.

### 3.2 Par sorte et par taille

Lecture : « appel, taille 12 : 80,9 % » — sur les trous qui retirent un appel de 12 nœuds, 80,9 % ont toutes leurs feuilles en (a)–(e).

| sorte | trous | reconstructibles | ancrée | sans copie | copie fichier + projet |
|---|---|---|---|---|---|
| appel | 84 104 | 91,6 % | 85,0 % | 41,6 % | 68,7 % |
| condition | 60 386 | 97,1 % | 92,1 % | 61,3 % | 82,3 % |
| boucle | 3 185 | 92,3 % | 77,5 % | 21,8 % | 58,3 % |
| affectation | 73 120 | 93,9 % | 86,8 % | 41,8 % | 70,7 % |
| argument | 79 021 | 92,5 % | 89,7 % | 75,2 % | 85,5 % |
| retour | 50 582 | 97,5 % | 92,2 % | 74,1 % | 86,5 % |
| expression | 94 302 | 97,6 % | 94,8 % | 80,4 % | 89,8 % |

| taille | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| trous | 125 923 | 70 043 | 55 954 | 56 443 | 39 497 | 28 360 | 21 753 | 15 715 | 11 384 | 8 365 | 6 464 | 4 799 |
| reconstructibles | 95,9 % | 98,5 % | 95,3 % | 96,4 % | 94,0 % | 92,4 % | 90,4 % | 89,6 % | 89,0 % | 87,5 % | 86,3 % | 86,1 % |
| copie ancrée | 95,9 % | 93,1 % | 87,5 % | 91,8 % | 88,1 % | 85,9 % | 82,6 % | 80,2 % | 78,1 % | 75,1 % | 73,8 % | 71,6 % |

Par sorte et taille (`borne.json`, « par sorte et taille ») : les arguments composés baissent le plus (taille 1 : 92,7 %, taille 5 :
76,8 %, taille 12 : 63,1 % — ce sont des chaînes de format et des appels imbriqués), les retours et conditions restent au-dessus de 89 %.

### 3.3 Les feuilles

1 152 210 feuilles dans le jeu principal. Lecture : 70,5 % des feuilles sont des noms visibles au site.

| origine | feuilles | part | sous-origines principales |
|---|---|---|---|
| (a) portée | 811 885 | 70,5 % | fonction 491 302, fichier 99 973, natif 91 988, membre de la classe 70 869, lu ailleurs dans la fonction 42 138, englobante 6 788, paramètre d'une fonction du fichier 6 200, lié plus haut dans le trou 2 627 |
| (c) copie | 223 805 | 19,4 % | corpus 89 896, fichier 67 885, projet 66 024 |
| (b) import | 46 144 | 4,0 % | base stdlib 17 438, tiers 25 102, méthode d'un type natif 3 003, CommitPackFT 258 |
| (d) littéral | 38 761 | 3,4 % | égal 20 238, édité 18 523 |
| (f) irréductible | 26 408 | 2,3 % | chaîne 18 547, attribut d'un objet de type inconnu 2 237, présent ailleurs dans le fichier 1 661, attribut d'un module non résolu 1 430, nombre 1 337, mot-clé d'une fonction inconnue 618, nom non lié 319, commentaire 230 |
| (e) nom nouveau | 5 207 | 0,5 % | |

Par sorte de feuille : les références sont en portée à 99,8 % (635 744 sur 636 945) ; les attributs viennent de la copie (125 125), de la
portée (63 334) et des bases (39 951) ; les chaînes de la copie (40 122), du littéral égal ou édité (32 725), et restent irréductibles pour
18 549 (20 %).

### 3.4 Dix trous reconstructibles, dix non (réels, tirés par hachage, un par fichier)

Reconstructibles :
1. django `contrib/gis/db/models/functions.py`, `Perimeter.as_sqlite` l. 558, expression `extra_context` : portée (fonction).
2. pyglet `window/win32/__init__.py`, `Win32Window._client_to_window_size_dpi` l. 826, retour de 12 nœuds
   `return rect.right - rect.left, rect.bottom - rect.top` : `rect` ×4 portée ; `right`, `bottom` copie (fichier) ; `left`, `top` copie (corpus).
3. django `contrib/auth/forms.py`, `SetPasswordMixin.validate_passwords` l. 120, argument `error` : portée.
4. nltk `lm/api.py`, `_random_generator` l. 56, argument `seed_or_generator` : portée.
5. elasticsearch `dsl/types.py`, `InferenceConfigContainer.__init__` l. 1761, argument `kwargs` : portée.
6. werkzeug `datastructures/cache_control.py`, `_CacheControl._set_cache_value` l. 124, condition `value` : portée.
7. Cython `Compiler/Code.py`, `UtilityCodeBase.load_cached` l. 478, retour `return __cache[key]` : portée ×2.
8. torch `distributed/elastic/utils/data/cycling_iterator.py`, `CyclingIterator.__next__` l. 54, expression `self._generator_fn` :
   membre de la classe, `self`.
9. CommitPackFT `yanqd0/csft`, `tests/test_main.py`, `test_show_version` l. 48, appel `capsys.readouterr()` : `capsys` portée,
   `readouterr` copie (corpus).
10. Cython `Compiler/ExprNodes.py`, `FrozenSetNode._create_shared_frozenset_object` l. 10090, appel
    `code.get_py_const('frozenset', dedup_key=dedup_key)` : `code`, `dedup_key` portée ; `get_py_const`, `'frozenset'`, le mot-clé
    `dedup_key` copie (fichier).

Non reconstructibles :
1. scipy `sparse/_base.py`, `_spbase.setdiag` l. 1649, argument `"k exceeds array dimensions"` : chaîne neuve.
2. django `core/management/commands/runserver.py`, `Command.execute` l. 68, `"DJANGO_COLORS"` : chaîne (nom de variable d'environnement).
3. torch `onnx/_internal/exporter/_onnx_program.py`, `_from_ort_value` l. 195, `return torch.from_dlpack(value._get_c_value())` :
   `from_dlpack` import (tiers-2), `_get_c_value` attribut d'un objet de type inconnu.
4. CommitPackFT `clones/django-template-utils`, `apply_markup` l. 19, `formatter(value, filter_name=arg)` : le mot-clé `filter_name`
   d'une fonction inconnue (`formatter` est une variable).
5. CommitPackFT `csira/cherryontop`, `_get_checks` l. 50, `allowed = kwargs.pop('allow', [])` : `'allow'` chaîne.
6. sqlalchemy `orm/relationships.py`, `RelationshipProperty._check_sync_backref` l. 1648, `sa_exc.InvalidRequestError("Relationship %s
   cannot specify …" % (rel_b, rel_a))` : la phrase du message.
7. CommitPackFT `havokoc/MyManJeeves`, `RunBot.on_message` l. 24, argument `knugenLinks` : nom lié nulle part dans le fichier (une
   variable globale d'un autre module, ou une erreur du code d'origine).
8. paste `debug/wdg_validate.py`, `WDGValidateMiddleware.__call__` l. 68, `ops.append('--xml')` : `'--xml'` chaîne.
9. wagtail `blocks/migrations/migrate_operation.py`, `migrate_stream_data_forward` l. 177,
   `revision_query_maker.get_is_live_or_latest_revision(revision)` : la méthode, présente ailleurs dans le fichier, mais pas sous une
   forme copiable et sur un objet de type inconnu.
10. CommitPackFT `polysquare/polysquare-ci-scripts`, `run._during_test` l. 34, `util.running_output` : attribut d'un objet de type inconnu.

Ce qui reste irréductible : des chaînes neuves (70 % des feuilles irréductibles), des attributs d'objets dont le type n'est pas connu
statiquement, des mots-clés de fonctions inconnues — les mêmes familles que M1, sans la prose (les trous contiennent rarement un
commentaire).

## 4. Le partage

**La règle.** Chaque fichier source reçoit un côté par le hachage de son texte (`cote_du_fichier`, graine 20261101) : 0 → test, 1 → dev,
2 à 99 → train. Deux fichiers au texte identique (un module copié dans deux paquets, deux variantes `dépôt@k`) tombent du même côté.
Exemple : `tiers-1` a 2 922 fichiers sources, 2 859 en train, 26 en dev, 37 en test.

**Dev et test.** On n'y garde que les trous de rang ≤ 3 (un trou par sorte au plus, par fonction) ; on retire tout trou dont la fonction a
exactement le texte d'une fonction de train (dev 1 141, test 777 : du code dupliqué entre paquets et dépôts) ; puis on prend les fichiers
dans l'ordre du hachage de leur texte tant que le total reste ≤ 5 000. Dev : 279 fichiers avec des trous, 269 gardés, **4 466 trous**
(tous les fichiers de dev tiennent sous le plafond). Test : 287 fichiers, 270 gardés, **4 988 trous** (45 trous au-delà du plafond
retirés). Les trous de dev et de test qui ne sont pas gardés ne vont nulle part (jamais dans le train).

**Ce qui est vérifié** (test `test_partage_sans_fuite`, sur le jeu écrit) : un fichier n'a qu'un côté et c'est celui de son hachage ;
aucun fichier de dev ou de test n'a le texte d'un fichier de train ; aucune fonction de dev ou de test n'a le texte d'une fonction de
train (empreinte de la fonction dans l'index) ; aucune source n'est un talon ni un fichier de CommitPackFT hors train ; dev et test ≤ 5 000,
rang ≤ 3. Les sources de copie d'un trou de train ne sont jamais dans un fichier de dev ou de test (masque `cote == 0`, le fichier du trou
excepté).

Le train contient lui-même du code dupliqué : 144 709 fonctions (fichier, texte) pour 139 582 textes distincts (3,5 %).

## 5. Le lecteur et l'interface pour le pilote (`poc/trous/jeu.py`)

**Ce que P1 branche, sans relire le format :**

```python
from trous.jeu import JeuDeTrous
jeu = JeuDeTrous()                                      # dossier par défaut poc/data/jeux/trous
numeros = jeu.selection("train", rang_max=3, sortes=["appel"], reconstructible=True, taille_max=8)   # filtres sur l'index
for lot in jeu.lots("train", taille=64, rang_max=3):   # lots mélangés (graine 20261101) ; mêmes filtres que selection
    for trou in lot:
        etat = jeu.etat(trou)                           # ce que le pilote voit avant d'agir (rien de la cible)
        cible = trou["cible"]                           # ce qu'il doit créer, nœud par nœud, chaque feuille avec son origine
jeu.lire([12, 40_000, 7])                               # accès direct par numéro de l'index
jeu.table("tiers-1", 335)                               # la ligne d'un fichier : imports, noms, littéraux
```

**`etat(trou)`**, sur le cas du §0 :

- `texte` : la fonction avec `⟨TROU⟩` ; `position` : 69 (indice de la marque, en caractères) ;
- `site` : `{sorte: appel, rôle: exception, type_parent: lever, parent: 10979, fonction: <id du calque fileno>, fichier: <id du calque
  du fichier>, base: stdlib, ligne: 134}` — le rôle à remplir et les ids pour lire takalaya (`Archive.resolve_name(nom, fonction)`,
  `Archive.render_node`, `Archive.span`) ;
- `portée` : `fonction` (liés dans la fonction hors du trou : `self`), `lus` (lus dans la fonction sans y être liés), `englobantes`,
  `fichier` (noms liés au niveau du fichier : `io`, `sys`, `BinaryLogStream`…), `membres` (de la classe : `_fileno`, `write`…) ; les natifs
  sont implicites (`dir(builtins)`) ;
- `candidats` : `portée` (tous les noms ci-dessus), `membres`, `import` (nom local → chemin pointé : `{"io": "io", "RLock":
  "threading.RLock", …}`, à passer à `Corpus.resoudre_import` pour un attribut), `littéraux` (les littéraux du fichier, sans ceux qui ne
  sont écrits que dans le trou — sinon la réponse fuirait).

La copie n'est pas une liste de candidats donnée d'avance : elle dépend du nœud qu'on est en train d'écrire. Le pilote l'obtient par
`connaissance.recherche.Corpus.formes_proches` sur le nœud en construction ; la cible dit, pour l'imitation, quelle source le générateur
a trouvée (`source.noeud`, `changements`, `ancrée`).

**Ce que la cible donne pour l'imitation** : l'ordre préfixe est un ordre de création possible (un nœud avant ses enfants) ; pour chaque
nœud le type à choisir parmi ceux que la règle du parent accepte et le rôle à remplir ; pour chaque feuille la voie (portée → `pointé`,
import → `pointé`, copie → `source`, littéral → `voisin` ou la valeur égale, nom nouveau → la valeur à écrire, irréductible → la valeur à
écrire lettre à lettre). La traduction en actions du pilote (le format de P1) reste à écrire quand P1 l'aura fixé.

**Vitesse** (`python -m trous.jeu`, lots de 64 mélangés, 200 lots) : 11 882 trous/s lus, **10 212 trous/s lus et mis en état** ;
les tables de fichiers se chargent une fois (3,4 s). Un premier essai ne faisait que 2 530 trous/s en état : la liste des littéraux était
recalculée à chaque trou ; elle est maintenant calculée une fois par fichier, le trou n'en retire que ce qu'il contient (vérifié identique
sur 5 120 trous).

## 6. Ce qui reste

1. **Le million à 3 trous par fonction** demande plus de code : 148 540 fonctions donnent 444 700 trous au rang ≤ 3. Les sources déjà
   téléchargées et hors budget de P2 (transformers, twilio, sympy, keras, theano : 2,6 millions de lignes) en donneraient environ 57 000
   fonctions de plus (22 fonctions par 1 000 lignes dans les bases tierces) si elles entraient dans une cinquième base tierce ; cloner les dépôts de CommitPackFT aussi.
2. **La borne est haute** : (c) dit qu'une source de copie existe, pas que le pilote la trouvera parmi les candidats de `formes_proches` ;
   une copie de 2 changements non ancrée ne dit presque rien (le cas `"fileno"`) ; le seuil `difflib` 0,6 de (d) est généreux ; une
   définition qui porte le nom d'un natif (`id = …`) compte en portée ; les forks de dépôts dans CommitPackFT ne sont pas tous reconnus
   comme versions du même fichier (seule l'empreinte exacte et le nom de dépôt sans `@k` le sont).
3. **Les trous exclus** : sous-arbres contenant une `lambda` ou une compréhension, intérieur des chaînes formatées, signatures,
   décorateurs, instructions `si` / `essai` / `avec` entières, trous de plus de 12 nœuds.
4. **La traduction de la cible en actions du pilote**, et l'ordre d'écriture (préfixe, ou par rôle selon la règle-nœud), dès que P1
   livre son format d'actions.
5. **La vérification par les tests** (le plan : « là où un test existe, on vérifie aussi par le test ») n'est pas faite : aucun fichier du
   jeu n'est relié à ses tests.

## 7. Ce qu'il faut à takalaya

1. **Retrouver un nœud par son étendue.** Pour donner l'id de base d'un nœud de l'analyseur, le générateur lit `calque_members` de la
   fonction puis `span` et la tête de chaque membre, et apparie par (type, début, fin). Une lecture `node_at(fichier, début, fin)` (ou
   l'index des étendues exposé) l'éviterait.
2. **Poser le trou dans takalaya sans charger la base** : une `Archive` (mmap) n'a pas de version. Pour que le pilote travaille dans
   takalaya sur la fonction avec le trou (version du fichier où le nœud est retiré), il faut charger la base entière (`Takalaya.load`,
   jusqu'à 1,8 Go) ou des versions posées sur une archive (une couche d'écriture au-dessus du mmap).
3. **Les noms visibles depuis un calque, sauf un sous-arbre** : `resolve_name` répond pour un nom ; la liste de la portée (§5) est calculée
   en Python. Une lecture « noms visibles depuis ce calque, sans les liaisons faites par ces nœuds » donnerait les candidats de portée
   dans takalaya.
4. Ceux de P2, toujours ouverts : lectures de calque sur `Archives`, index des formes dans takalaya, recherche par mot (l'agent takalaya
   D137–D141 est lancé).

## 8. Fichiers, commandes, commits

- Générer : `cd poc && ./lancer.sh ../.venv/bin/python -m trous.generer --ouvriers 8` (268 s ; `--limite N` pour un essai, `--k 3` pour
  le seul jeu principal, `--sortie` ailleurs) ; contrôle : `… -m trous.generer --verifier 10000` (11,5 s) ; borne : `… -m trous.borne`
  (46 s) ; vitesse du lecteur : `../.venv/bin/python -m trous.jeu`.
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k trous` → 6 verts : trois trous de `json/decoder.py` reconstruits octet pour
  octet et conformes à la base (types et parties) ; le tirage ne dépend pas de k ; l'origine des feuilles sur une boucle écrite à la main
  (nom nouveau, portée, lié plus haut dans le trou, littéral édité, nom non lié) et sur le cas réel du §0 ; les proportions du partage ;
  le partage sans fuite sur le jeu écrit.
- Commits : `9f051bc` (générateur, lecteur, borne, tests), puis celui de ce rapport.
