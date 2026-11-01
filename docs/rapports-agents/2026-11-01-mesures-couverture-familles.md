# M1 et M2 de PLAN-INTELLIGENCE : ce que couvrent le pointage et la copie, et les familles d'opérations des commits (1ᵉʳ novembre 2026)

Agent : mesures M1 et M2 de `docs/PLAN-INTELLIGENCE.md` §4. Aucun entraînement. Code : `poc/mesures/couverture_code.py` (M1),
`poc/mesures/familles_commits.py` (M2), tests `poc/tests/test_mesures_couverture_code.py` et `poc/tests/test_mesures_familles_commits.py`
(9 tests verts). Sorties : `poc/data/mesures/couverture_code.resume.json`, `couverture_code.valeurs.jsonl` (chaque valeur classée),
`familles_commits.resume.json`, `familles_commits.commits.jsonl` (chaque commit classé).

## 0. Ce qu'on mesure, sur un cas

**Une valeur neuve** est un texte qu'un commit écrit dans un nœud qu'il crée : le nom d'une variable, d'un attribut, d'une fonction, le
texte d'un littéral, le nom d'un module importé, un commentaire. C'est la définition de `pilote/code_texte.py` (`valeurs_neuves`) : les
deux fichiers (avant, après) sont lus par l'analyseur Python de Cortex, leurs nœuds sont appariés (`code_python.differences.apparier`),
et chaque nœud d'après non apparié ou changé est « créé » ; ses attributs `nom`, `texte`, `module`, `alias` sont ses valeurs neuves. La
même définition donne le même compte que la mesure du pilote : **7 108 valeurs sur CommitPackFT dev, 62 290 sur Cortex**, identiques
valeur par valeur (vérifié par `test_memes_valeurs_que_code_texte`).

Cas réel, CommitPackFT ligne 16420, message « Print out errors to log. ». Le commit ajoute dans une fonction :

```python
import logging

# Get the log and write the error to the log file
log = logging.getLogger(__name__)
log.error(e)
```

Ses 10 valeurs neuves : `logging` (deux fois : le nom importé et le nœud de nom sous l'import), le commentaire, `log` (cible de
l'affectation), `logging` (lu), `getLogger`, `__name__`, `log` (lu), `error`, `e`. La question de M1 : par quel moyen autre que l'écriture
lettre à lettre chacune pourrait-elle être obtenue ?

## 1. Chiffres bruts

**M1.** Part des valeurs neuves obtenues par pointage, copie, message ou nom nouveau — catégories (a) à (e) définies au §2.1, copie
cherchée jusqu'à tout CommitPackFT :

- CommitPackFT dev (665 fichiers, 7 108 valeurs) : **80,4 %** en (a)–(e), 19,6 % irréductibles (1 393 valeurs) ;
- CommitPackFT test (1 755 fichiers, 19 765 valeurs) : **81,6 %**, 18,4 % irréductibles ;
- Cortex, 100 commits, fichiers `M` (331 fichiers, 62 290 valeurs) : **78,8 %**, 21,2 % irréductibles.
- Fichiers dont toutes les valeurs neuves sont en (a)–(e) : dev 261 / 665 (39,2 %), test 699 / 1 755 (39,8 %), Cortex 8 / 331 (2,4 %).
  Sans les fichiers qui n'ont aucune valeur neuve (retraits seuls, mise en forme) : dev 202 / 606, test 547 / 1 603, Cortex 7 / 330.
- Le seuil du plan (85 %) **n'est pas atteint**, sur aucun jeu.

**M2.** Sur 2 000 commits de CommitPackFT (665 du dev + 1 335 du train tirés par hachage, graine 20261101) :

- par **sorte dominante** (le genre de changement le plus fréquent du commit, §3.1) : 45 sortes, **12 couvrent 80 %** des commits ;
- par **famille exacte** (l'ensemble des sortes du commit) : 662 familles, **262 pour couvrir 80 %**, 519 vues une seule fois ; les 30
  premières couvrent 56,4 % ;
- les trois familles fabriquées du plan 3 couvrent **40 commits sur 2 000 (2,0 %)** : `renommage` 17, `remplacement` 15, `paramètre` 8 ;
  la quatrième, `commit`, est la famille générique (tout commit, 100 % par construction) ;
- commits dont toutes les valeurs neuves sont en (a)–(e) : 767 / 2 000 (38,4 %).

Temps : M1 83 s (6 ouvriers, `poc/lancer.sh`), M2 21 s.

## 2. M1 — la couverture par pointage et copie

### 2.1 Les catégories, chacune sur un cas réel

Chaque valeur va dans la **première** catégorie qui la couvre, dans cet ordre.

**(a1) un nom visible au site d'écriture dans le fichier d'avant.** Le site d'écriture est le calque (fonction, classe, fichier) où le
nœud neuf est rangé. Sont visibles, selon la règle de Python : les noms liés dans ce calque (affectations, paramètres, imports, `def`,
`class`, `for`, `as`), ceux des fonctions englobantes (pas des classes englobantes), ceux du fichier, et les noms natifs (`dir(builtins)`,
ce qui couvre `True`, `None`, `__name__`, `open`, `isinstance`). Extensions comptées en (a1) : pour `self.x` / `cls.x`, un membre de la
classe englobante (méthode, attribut de classe, `self.x = …` dans une méthode) ; pour un mot-clé d'appel `f(…, k=…)`, un paramètre `k` de
la fonction `f` définie dans le fichier d'avant. Exemple (16420) : `e`, la variable du `except` qui entoure le site, et `__name__`.

**(a2) un nom que le commit rend visible au site, employé (pas défini) à cet endroit.** Exemple (16420) : `logging` dans
`logging.getLogger(…)`, visible parce que le même commit écrit `import logging` deux lignes plus haut ; `log` dans `log.error(e)`. Ces
valeurs se pointent vers le nœud que le commit vient de créer.

**(b) la bibliothèque standard et les modules connus.** Un nom de module de la bibliothèque standard (résolu par import dans
l'interpréteur du `.venv`) ou d'un paquet installé (`code_python/modules_connus.json`) ; un nom importé `from M import n` avec `n` dans
`dir(M)` ; l'attribut d'un objet que les imports du fichier d'après résolvent dans la bibliothèque standard ou les natifs, avec l'attribut
dans `dir()` (dont les méthodes d'un littéral : `", ".join`) ; le mot-clé d'un appel d'une fonction standard, lu par `inspect.signature`
(`open(f, encoding=…)`). Exemple (16420) : `getLogger` (dans `dir(logging)`), et les deux `logging` de l'import. Les paquets tiers
(Django, Flask…) ne sont pas introspectés : leurs attributs restent hors de (b).

**(c) la copie d'un nœud de même forme.** Deux nœuds ont **la même forme** quand ils ont le même type, les mêmes attributs non textuels
(contexte, sorte du littéral, opérateur) et les mêmes rôles de parties, rang compris. Une valeur est couverte par copie quand un nœud
d'après qui la contient a une source de même forme, déjà écrite, qui en diffère d'au plus **2 places** et porte cette valeur à la même
place. Deux formes sont cherchées : le sous-arbre entier (jusqu'à 12 feuilles de texte ; ses places sont ses feuilles de texte), et le
nœud de la valeur à un niveau (ses places sont ses propres textes et chaque enfant, comparé en entier ; c'est la mesure
`formes_copiables` du pilote). Trois niveaux de source :
- **(c1)** le fichier d'avant. Exemple (CommitPackFT 1180, « Add history to long description ») : `history = open('HISTORY.rst').read()`
  copie `open('README.rst').read()` du fichier d'avant à 1 feuille près ; `read` est couvert. `long_description = readme + …` copie le
  mot-clé `long_description = open(…).read()` d'avant en changeant un enfant (sa valeur) ;
- **(c2)** un autre fichier du même dépôt : pour CommitPackFT, les fichiers d'avant des autres lignes du même dépôt ; pour Cortex, les
  `.py` de `poc/` au commit parent (506 fichiers distincts sur les 100 parents) ;
- **(c3)** tout CommitPackFT : les fichiers d'avant des 38 148 lignes du partage du témoin.
Sources interdites (fuite de la réponse) : la ligne elle-même, le même commit, un texte égal au texte d'après, et toute **autre version
du même fichier** — même nom de fichier dans un dépôt de la même famille (le champ `repos` de CommitPackFT liste les copies d'un dépôt :
`bufferapp/buffer-python` et `vtemian/buffpy`), ou un fichier qui contient au moins la moitié des lignes ajoutées par le commit. Ce garde
a été ajouté après lecture : sans lui, la docstring neuve de la ligne 19455 (« Test link's shares retrieving method ») était « copiée »
de la ligne 32506, le même fichier un commit plus tard dans la copie `vtemian/buffpy` (il a retiré 1 point de (c3) sur le dev).

**Variante « copie ancrée ».** Une source de 2 places dont une seule est égale à la valeur (`f(x)` copié de `g(x)` pour avoir `x`) ne
dit rien de plus que « cette valeur existe à ce rôle quelque part ». La copie ancrée exige au moins une autre place égale. Elle est
donnée à côté, comme borne basse de (c).

**(d) un mot ou un morceau du message**, à des frontières de mot : (d1) casse exacte (`0.1.1` dans « bump to 0.1.1 », le corps de la
chaîne `'billing_address'` dans « Add billing_address and migrate data »), (d2) casse différente. Exemple (16420) : la définition `log`
(« log » est dans « Print out errors to log. »).

**(e) un nom nouveau** : la valeur est à un site de définition (cible d'affectation, `def` ou `class`, paramètre, `as`, `self.x = …`) et
n'est couverte par rien de ce qui précède. Exemple (1180) : `readme` dans `readme = open('README.rst').read()`.

**(f) irréductible** : rien de ce qui précède. Exemple (16420) : `error` dans `log.error(e)` (le type de `log` n'est pas connu, et aucun
nœud de même forme dans le fichier d'avant), et le commentaire.

### 2.2 La répartition par jeu

Lecture d'une ligne : sur CommitPackFT dev, 1 216 valeurs neuves sur 7 108 (17,1 %) sont des noms déjà visibles au site.

| catégorie | CommitPackFT dev | CommitPackFT test | Cortex (100 commits, fichiers `M`) |
|---|---|---|---|
| (a1) nom visible dans le fichier d'avant | 1 216 (17,1 %) | 3 261 (16,5 %) | 13 475 (21,6 %) |
| (a2) nom rendu visible par le commit | 1 082 (15,2 %) | 3 506 (17,7 %) | 14 971 (24,0 %) |
| (b) bibliothèque standard, module connu | 293 (4,1 %) | 1 107 (5,6 %) | 729 (1,2 %) |
| (c1) copie depuis le fichier d'avant | 696 (9,8 %) | 1 931 (9,8 %) | 10 543 (16,9 %) |
| (c2) copie depuis le même dépôt | 226 (3,2 %) | 490 (2,5 %) | 3 489 (5,6 %) |
| (c3) copie depuis tout CommitPackFT | 1 291 (18,2 %) | 3 380 (17,1 %) | 586 (0,9 %) |
| (d1) message, casse exacte | 149 (2,1 %) | 445 (2,3 %) | 823 (1,3 %) |
| (d2) message, autre casse | 22 (0,3 %) | 61 (0,3 %) | 54 (0,1 %) |
| (e) nom nouveau | 740 (10,4 %) | 1 950 (9,9 %) | 4 402 (7,1 %) |
| (f) irréductible | 1 393 (19,6 %) | 3 634 (18,4 %) | 13 218 (21,2 %) |
| **(a)–(e)** | **80,4 %** | **81,6 %** | **78,8 %** |
| (a)+(b)+(c)+(d), sans le nom nouveau | 70,0 % | 71,7 % | 71,7 % |

Le même total sous d'autres hypothèses. Chaque ligne dit ce qu'on change par rapport à la ligne « (a)–(e) » ci-dessus :

| hypothèse | dev | test | Cortex |
|---|---|---|---|
| sans aucune copie (a, b, d, e seulement) | 61,7 % | 63,0 % | 62,7 % |
| copie depuis le fichier d'avant seul (c1) | 67,5 % | 68,9 % | 74,8 % |
| copie depuis le fichier et le dépôt (c1, c2) | 69,2 % | 70,5 % | 78,2 % |
| copie ancrée, tous niveaux | 75,5 % | 76,9 % | 75,6 % |
| hors prose : commentaires, docstrings, lignes vides retirés du compte | 83,3 % | 85,1 % | 81,2 % |
| en comptant comme couverte l'édition d'un littéral voisin (§2.4) | 84,7 % | 84,7 % | 86,0 % |
| en comptant tout identifiant ou littéral présent ailleurs dans le fichier d'avant | 81,7 % | 83,0 % | 83,8 % |
| borne : hors prose, édition et tout le fichier comptés | 89,1 % | 89,8 % | 93,8 % |

Comparaison avec la mesure du pilote (`code_texte.py`, même 7 108 valeurs du dev) : elle disait 6,0 % message, 31,3 % identifiant ou
littéral du fichier d'avant, 2,8 % composition, 59,8 % jetons libres. Ici, sans copie, 61,7 % sont obtenues autrement que par des jetons :
la différence vient surtout de (a2) (15,2 % : les noms que le commit lie lui-même) et des noms nouveaux (e, 10,4 %) que la mesure du
pilote comptait en jetons libres.

### 2.3 Les fichiers entièrement couverts

Un fichier est entièrement couvert quand **toutes** ses valeurs neuves sont en (a)–(e) : une génération typée pourrait l'écrire sans une
lettre libre. Exemple couvert : CommitPackFT 1180 n'en est pas un (`'HISTORY.rst'` et `'\n\n'` sont en (f)) ; un commit qui retire une
fonction (aucune valeur neuve) l'est d'office.

| | dev | test | Cortex |
|---|---|---|---|
| fichiers | 665 | 1 755 | 331 |
| dont sans valeur neuve (couverts d'office) | 59 | 152 | 1 |
| couverts, sans copie | 166 (25,0 %) | 422 (24,0 %) | 8 (2,4 %) |
| couverts, copie c1 | 177 (26,6 %) | 482 (27,5 %) | 8 |
| couverts, copie c1–c2 | 183 (27,5 %) | 505 (28,8 %) | 8 |
| couverts, copie c1–c3 | **261 (39,2 %)** | **699 (39,8 %)** | **8 (2,4 %)** |
| couverts, copie ancrée c1–c3 | 216 (32,5 %) | 609 (34,7 %) | 8 |

Sur Cortex, un fichier modifié porte 188 valeurs neuves en moyenne (62 290 sur 331 fichiers) : il suffit d'une chaîne neuve pour que le
fichier ne soit pas couvert.

### 2.4 Par sorte de valeur, et ce que contient (f)

La sorte dit ce que la valeur est dans le code : une référence (un nom lu), une définition, un attribut (`x.nom`), un mot-clé d'appel,
un module, un nom importé, un littéral (chaîne, chaîne isolée = docstring, nombre, constante `True` / `None`), un commentaire. Sur le
dev :

| sorte (dev) | valeurs | a1 | a2 | b | c1–c3 | d | e | f |
|---|---|---|---|---|---|---|---|---|
| référence | 1 962 | 934 | 996 | 0 | 15 | 0 | — | 17 |
| définition | 1 629 | 91 | — | 0 | 736 | 62 | 740 | — |
| chaîne | 1 068 | — | — | — | 258 | 65 | — | **745** |
| attribut | 990 | 53 | 82 | 146 | 594 | 8 | — | 107 |
| nom importé | 303 | 9 | — | 28 | 127 | 18 | — | 121 |
| nombre | 278 | — | — | — | 209 | 6 | — | 63 |
| module | 262 | 11 | — | 102 | 75 | 3 | — | 71 |
| mot-clé | 236 | — | 4 | 17 | 197 | 1 | — | 17 |
| commentaire | 154 | — | — | — | 0 | 5 | — | **149** |
| constante (`True`, `None`…) | 118 | 118 | — | — | — | — | — | — |
| chaîne isolée (docstring) | 103 | — | — | — | 2 | 3 | — | **98** |

Lecture : les noms lus sont presque tous pointables (1 930 sur 1 962) ; les définitions sont copiées ou nouvelles ; **les chaînes sont la
masse de l'irréductible** (745 sur 1 068 chaînes neuves).

Les 1 393 valeurs de (f) du dev, par ce qu'elles sont (chaque valeur a le premier libellé qui s'applique) :

| ce qui reste (dev) | valeurs | exemple réel |
|---|---|---|
| chaîne neuve | 389 | `"championId"` (« Check W/L Ratio and K/D Ratio ») |
| littéral voisin d'un littéral du fichier d'avant (difflib ≥ 0,6) : une édition | 303 | `'0.2.0.dev1'` à côté de l'ancien numéro |
| module ou nom importé tiers ou local | 192 | `pyof.foundation.basic_types` |
| commentaire | 149 | `# TODO: Process order...` |
| docstring ou chaîne isolée | 98 | `"""Stop all experiments before deleting the group."""` |
| identifiant ou littéral du fichier d'avant, hors de la portée du site | 92 | `'t=0 0'` |
| attribut d'un objet de type inconnu | 50 | `userprofile` dans `bill.user.userprofile` |
| attribut d'un module tiers (non introspecté) | 52 | `CharField` dans `models.CharField` (Django) |
| nombre | 37 | `1024` |
| mot-clé d'une fonction inconnue | 15 | `max_length=` |
| autre identifiant, mise en forme | 16 | |

Sur Cortex (13 218 en (f)), l'ordre change : littéraux voisins 4 491 (les gros fichiers de Cortex ont beaucoup de chaînes, et le seuil
0,6 de difflib y trouve facilement un voisin : ce libellé est une borne haute), identifiant ou littéral du fichier hors portée 3 115,
chaînes neuves 2 761, commentaires 1 251, docstrings 629, modules et noms importés 480.

### 2.5 Dix exemples réels de (f)

Tirés par hachage (graine 20261101), un par fichier, CommitPackFT dev :

1. `ticktronaut/svglue`, `setup.py`, « Prepare for upcoming release by fixing the version number syntax. » : `'0.2.0.dev1'` (chaîne, édition
   du numéro d'avant) ;
2. `Timothylock/league-carnage-notifier-Raspberry-Pi`, `modules/test.py`, « Check W/L Ratio and K/D Ratio » : `"championId"` (clé d'un
   format de données extérieur) ;
3. `nickpowersys/CaaR`, `configure_console_session.py`, « Put imports as they are in init » : `time_series_cycling_and_temps` (nom
   importé d'un module local) ;
4. `umbc-hackafe/htcpcp`, `coffeeraspi/coffeeraspi.py`, « Add drink order passing in Raspberry Pi code » : `# TODO: Process order...` ;
5. `jdan/Melopy`, `tests/melopy_tests.py`, « Add tests for the library methods… » : `'G4'` (valeur attendue d'un test) ;
6. `KeplerGO/kpub`, `kpub/tests/test_counts.py`, « Add a test for the new multi-year feature » : `2012` (nombre voisin d'un nombre d'avant) ;
7. `ppinard/matplotlib-scalebar`, `setup.py`, « Use pathlib instead of os.path » : `"README.rst"` (même texte qu'un `'README.rst'`
   d'avant, autres guillemets : une édition) ;
8. `cemsbr/python-openflow`, `pyof/v0x04/symmetric/hello.py`, « Add Hello class and related classes for v0x04 » :
   `pyof.foundation.basic_types` (module du dépôt) ;
9. `zetasyanthis/myarchive`, `src/myarchive/db/tables/ljtables.py`, « Add a bunch of LJ tables » : `'lj_hosts'` (nom de table neuf) ;
10. `vodik/aiortp`, `aiortp/sdp.py`, « Remove python 3.6 only format strings » : `'t=0 0'` (présent dans le fichier d'avant, dans une
    f-chaîne, mais pas à un endroit de même forme).

Ce qui reste est donc fait de **textes de données** (valeurs de test, noms de tables, clés de formats, numéros de version), de **prose**
(commentaires, docstrings), de **noms de modules du dépôt ou de paquets tiers**, et d'attributs dont le type de l'objet n'est pas connu.

## 3. M2 — les familles d'opérations

### 3.1 Les définitions, sur un cas

**Un changement de tête** est le plus haut nœud qui change : un nœud d'après non apparié dont le parent est apparié (ajout), un nœud
d'avant non apparié dont le parent est apparié (retrait), un ajout et un retrait au même rôle du même parent (remplacement), un nœud
apparié dont les attributs changent (changement). Exemple : `x = f(a)` → `x = f(a, b)` donne un seul changement de tête, « ajout d'un nom
au rôle argument d'un appel » ; les nœuds sous un nœud ajouté ne comptent pas à part.

**La sorte** d'un changement de tête le nomme en clair. La table de `sorte_du_changement` a été écrite après lecture des changements de
tête les plus fréquents du dev (les premiers, sur les 2 000 commits : ajout de ligne vide 304 commits, ajout d'`import_depuis` 182, ajout
d'un mot-clé d'appel 150, ajout d'`import` 147, ajout d'une méthode 138, changement d'un littéral en argument 138, ajout d'une affectation
dans une fonction 136…). Les sortes : import ; commentaire ; docstring ; mise en forme ; littéral changé ; définition renommée (une
variable, un paramètre, une fonction changent de nom) ; référence changée (un nom lu devient un autre : `setModel(model)` →
`setModel(proxyModel)`) ; appelé changé (`f(…)` → `g(…)`) ; argument ajouté / retiré / changé ; paramètre ajouté / retiré ; fonction,
classe ajoutée / retirée ; instruction ajoutée / retirée / changée, par genre (affectation, appel, condition, renvoi, exception, boucle,
assertion) ; élément de collection (un élément d'une liste, d'un dictionnaire) ; décorateur ; expression changée (le reste).

**La sorte dominante** d'un commit est sa sorte la plus fréquente (hors mise en forme). **La famille exacte** est l'ensemble de ses
sortes. Exemple : 1180 (« Add history to long description ») a deux affectations ajoutées et une valeur de mot-clé changée : sorte
dominante « affectation ajoutée », famille exacte « affectation ajoutée + expression changée ».

### 3.2 Combien de familles pour 80 %

| regroupement | familles distinctes | familles pour 80 % | part des 10 premières | part des 30 premières | vues une fois |
|---|---|---|---|---|---|
| sorte dominante | 45 | **12** | 77,0 % | 98,8 % | 8 |
| famille exacte (ensemble des sortes) | 662 | **262** | 41,5 % | 56,4 % | 519 |

Les 12 sortes dominantes qui couvrent 80 %, avec la part des commits dont toutes les valeurs neuves sont en (a)–(e) de M1 (copie c1–c3) :

| sorte dominante | commits | % | cumul | valeurs toutes en (a)–(e) |
|---|---|---|---|---|
| littéral changé | 344 | 17,2 | 17,2 | 108 / 344 (31,4 %) |
| import | 186 | 9,3 | 26,5 | 61 / 186 (32,8 %) |
| affectation ajoutée | 182 | 9,1 | 35,6 | 64 / 182 (35,2 %) |
| expression changée | 162 | 8,1 | 43,7 | 103 / 162 (63,6 %) |
| élément de collection | 142 | 7,1 | 50,8 | 61 / 142 (43,0 %) |
| commentaire | 141 | 7,0 | 57,8 | 16 / 141 (11,3 %) |
| argument ajouté | 140 | 7,0 | 64,8 | 56 / 140 (40,0 %) |
| fonction ajoutée | 105 | 5,2 | 70,0 | 19 / 105 (18,1 %) |
| appel ajouté | 76 | 3,8 | 73,8 | 22 / 76 (28,9 %) |
| définition renommée | 61 | 3,0 | 76,8 | 26 / 61 (42,6 %) |
| docstring | 46 | 2,3 | 79,1 | 1 / 46 (2,2 %) |
| appelé changé | 42 | 2,1 | 81,2 | 23 / 42 (54,8 %) |

Suivent : affectation retirée 41 (53,7 % couverts), référence changée 39 (69,2 %), condition ajoutée 39 (41,0 %), argument changé 28,
mise en forme seule 28 (100 %), classe ajoutée 26 (7,7 %), argument retiré 25, appel retiré 20, fonction retirée 20 (90 %), exception
ajoutée 16, condition retirée 12, décorateur 12, paramètre ajouté 7 (71,4 %).

Les 10 premières familles exactes : littéral changé 296 (14,8 %, 35,1 % couverts) ; élément de collection 116 (5,8 %, 50,9 %) ; import 71
(3,5 %, 60,6 %) ; expression changée 70 (3,5 %, 81,4 %) ; argument ajouté 70 (3,5 %, 45,7 %) ; fonction ajoutée 62 (3,1 %, 25,8 %) ;
commentaire 47 (2,4 %, 23,4 %) ; fonction ajoutée + import 39 (1,9 %, 5,1 %) ; affectation ajoutée 32 (1,6 %, 68,8 %) ; docstring 28
(1,4 %, 3,6 %).

### 3.3 Les familles du plan 3

Le plan 3 (`poc/reflexion/taches.py`) fabrique quatre familles de tâches. Leur forme sur un commit réel d'un fichier :
`paramètre` = un paramètre ajouté, et au plus des arguments ajoutés aux appels ; `renommage` = une définition renommée, et au plus des
références et des appelés changés ; `remplacement` = des appelés changés (`f(…)` → `f_enveloppe(…)`), et au plus une fonction ajoutée et
des imports ; `commit` = n'importe quel commit (la famille générique).

| famille du plan 3 | commits sur 2 000 | % | valeurs toutes en (a)–(e) |
|---|---|---|---|
| renommage | 17 | 0,8 | 17 / 17 |
| remplacement | 15 | 0,8 | 10 / 15 |
| paramètre | 8 | 0,4 | 8 / 8 |
| **les trois** | **40** | **2,0** | 35 / 40 |
| hors des trois | 1 960 | 98,0 | 732 / 1 960 |
| `commit` (générique) | 2 000 | 100 (par construction) | 767 / 2 000 |

### 3.4 Les mots du message

Le verbe est le premier mot, ramené à sa base (`Added` → `add`) ; l'objet est le mot suivant qui n'est pas vide. Verbes : add 491 (24,6 %),
fix 282 (14,1 %), remove 148 (7,4 %), use 136 (6,8 %), update 107 (5,3 %), make 96 (4,8 %), change 91 (4,5 %), set 39, allow 37,
test 37, move 31, revert 29 ; 7 verbes couvrent 67,5 % des messages. Objets : test 60, version 28, tests 26, bug 25, up 20, python 20,
url 14, data 14, import 14, typo 14, method 13.

Le verbe ne fixe pas la sorte : « add » → fonction ajoutée 74, élément de collection 68, import 54 ; « fix » → littéral changé 58,
expression changée 45, import 24 ; « update » → littéral changé 37 sur 107 ; « change » → littéral changé 38 sur 91.

### 3.5 Trois exemples réels par famille (les 10 premières familles exactes)

Tirés par hachage (graine 20261101) ; `-` ligne d'avant, `+` ligne d'après.

- **littéral changé** — 31695 `az-labs/wilkins-python` « Test broken - just demo » : `'{"synonyms": ["stay", …` → `'{"synonyms": ["bla", …` ;
  2234 `kou/zulip` « Fix typo in 0099 reverse_sql. » : `…_wilcard_mentioned…` → `…_wildcard_mentioned…` ; 15493 `fartashf/cleverhans`
  « Revert cherry-picked jsma tutorial constant change » : `'test_end': 166` → `'test_end': 1666`.
- **élément de collection** — 55454 `michaelrice/graphite-api` « Make sure HH:MM values are allowed » : `+ '10:00',` ; 26736
  `wind-python/windpowerlib` « Add new oedb data directory to package » : `+ os.path.join('oedb', '*.csv')` ; 49635 `thaim/ansible`
  « Add a requires on python-six 1.4.0 » : `install_requires=[…, 'six >= 1.4.0']`.
- **import** — 21419 `PUNCH-Cyber/stoq` « Add StoqPluginException to default imports » : `from .exceptions import StoqException,
  StoqPluginException` ; 26737 `CybOXProject/python-cybox` « Remove underscore from class name. » : `Date_Range` → `DateRange` ; 25407
  `jjanssen/django-p3p` « Fix compatibility problems with django. » : `django.conf.urls.defaults` → `django.conf.urls`.
- **expression changée** — 47464 `vermpy/thespotlight` « Order `most_read` queryset by slug. » : `.filter(slug__in=slugs)` →
  `.filter(slug__in=slugs).order_by('slug')` ; 30649 `tino/django-facebook2` « Fix possible problem with middleware » : `r.facebook.uid`
  → `r.facebook` ; 24528 `GETLIMS/LIMS-Backend` « Fix issue with backend not being recognised » : `backend='redis'` →
  `backend=os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379')`.
- **argument ajouté** — 25108 `fatboystring/Wagtail-MVC` « Exclude app dir from package » : `find_packages()` →
  `find_packages(exclude=['app'])` ; 23841 `codingjoe/django-s3file` « Add package name for github usage report » :
  `setup(name='django-s3file', use_scm_version=True)` ; 30722 `agiliq/Dinette` « Stop installing the 'forum' demo project… » :
  `find_packages(exclude=["forum", "forum.*"])`.
- **fonction ajoutée** — 51866 `jeanralphaviles/comment_parser` « Add __repr__ to Comment class. » : `def __repr__(self): return
  'Comment(%s, %d, %s)' % (…)` ; 17265 `markpasc/paperplain` « Add a task for tailing the app's log on the emulator » : `@task def
  tail(): """Follow the device's log."""…` ; 15782 `jaraco/keyring` « Add equality operator to EnvironCredential » : `def __eq__(self,
  other: object) -> bool: …`.
- **commentaire** — 27079 `cleverhans-lab/cleverhans` « Format the code to black » : un commentaire de deux lignes réécrit ; 49783
  `praekelt/vumi-go` « Remove ancient TODO… » : `- # TODO: make jsbox apps define these explicitly…` ; 24516 `deepmind/acme` « Remove
  unused comments related to Python 2 compatibility. » : `- # python3`.
- **fonction ajoutée + import** — 19571 `pimutils/todoman` « Test VTODO serialization for all data types » : `from dateutil.tz import
  tzlocal` et `def test_vtodo_serialization(todo_factory): …` ; 15898 `jarosser06/pychef` « Add a method to generate random names for
  testing. » : `import random` et `def random(self, length=8, alphabet='0123456789abcdef'): …` ; 35659 `jwg4/calexicon` « Add a test for
  __sub__… » : `from datetime import date, timedelta` et `def test_subtraction(self): …`.
- **affectation ajoutée** — 22057 `roberthoog/SublimeLinter-jscs` « Use the config_file attribute to find .jscs.json » :
  `config_file = ('-c', '.jscs.json')` ; 53603 `alfredo/microdash` « Read settings from the environment. » : `TWITTER_KEY =
  env('TWITTER_KEY')` ; 29014 `der-michik/c3bottles` « Add ability to test requests » : `c3bottles.config['WTF_CSRF_ENABLED'] = False`.
- **docstring** — 5204 `ma8ma/yanico` « Fix a typo of class docstring » : `"""Firefox profile exists, buf …"""` → `"""Profile exists, but
  …"""` ; 54788 `tisnik/fabric8-analytics-common` « … add docstrings to module, class, and all public methods » : quatre docstrings
  ajoutées ; 4942 `elritsch/python-sharedmock` « Remove extraneous quote in asserter dockstring » : `""""` → `"""`.

## 4. Ce que ça décide

**M1 : le seuil de 85 % n'est pas atteint** (80,4 % dev, 81,6 % test, 78,8 % Cortex). §2.1 et §2.3 du plan ne sont pas validés tels
quels. Ce que la mesure dit précisément :

- **Le pointage des noms marche.** Les noms lus (références) sont pointables à 98 % (1 930 / 1 962 sur le dev) : visibles avant (a1)
  ou rendus visibles par le commit (a2). Les noms nouveaux (e) font 10 % des valeurs et sont les seuls noms à écrire. Sur ce point
  §2.3 tient.
- **La copie est le premier levier, et elle a besoin du corpus.** Sans copie, 61,7 % ; avec le fichier d'avant seul, 67,5 % ; avec tout
  CommitPackFT, 80,4 %. La copie depuis le corpus (c3) apporte 18 points sur CommitPackFT, mais c'est une borne haute : 448 des 2 213
  valeurs couvertes par copie (20 %) n'ont qu'une source qui ne partage avec elles que la valeur elle-même (copie ancrée : 75,5 % au
  total). Pour Cortex, c'est le dépôt (c2, 5,6 %) qui
  compte, pas CommitPackFT (0,9 %). La base de connaissance de code (P2) est donc nécessaire, et sa recherche doit trouver la bonne source
  parmi des milliers : la mesure ne dit pas si un modèle la trouvera.
- **Ce qui manque n'est pas un nom : ce sont des textes.** Sur le dev, (f) = chaînes neuves 389 + éditions de littéraux 303 +
  commentaires 149 + docstrings 98 = 939 valeurs sur 1 393 (67 %). L'affirmation de §2.3 « le seul texte vraiment libre qui reste est un
  nom nouveau » est fausse : il reste les littéraux (valeurs de test, numéros de version, clés, chemins) et la prose. Deux opérations
  manquent au plan : **l'édition d'un littéral existant** (`'0.2.0'` → `'0.2.1'`, `"…wilcard…"` → `"…wildcard…"` : +4,3 points sur le
  dev si elle était comptée) et **l'écriture de prose** (commentaires, docstrings, lignes vides : 3,7 % des valeurs dev, 3,0 % Cortex ;
  hors prose, 83,3 % dev et 85,1 % test).
- **Les paquets tiers et le code du dépôt manquent à (b).** 192 valeurs du dev (2,7 %) sont des noms de modules ou des noms importés de
  paquets tiers ou du dépôt, 52 des attributs de modules tiers (`models.CharField`) : l'ingestion de P2 devrait inclure les paquets
  importés par le corpus (Django, Flask…) et les modules du dépôt lui-même.
- **Par fichier, la génération typée sans lettre libre n'écrirait qu'un fichier sur trois** (dev 202 / 606 fichiers à valeurs neuves) et
  presque aucun fichier de Cortex (7 / 330).

**M2 : une petite tête de famille est réaliste au niveau de la sorte, pas de la famille exacte.** 12 sortes dominantes couvrent 80 % des
2 000 commits ; mais un commit mélange souvent plusieurs sortes, et l'ensemble exact des sortes a une longue traîne (262 familles pour
80 %, 519 vues une seule fois). Le verbe du message ne fixe pas la sorte (« fix » se répartit entre littéral, expression, import).

**Les familles fabriquées du plan 3 ne ressemblent pas aux commits réels** : 2,0 % des commits ont la forme `paramètre`, `renommage` ou
`remplacement`. La sorte la plus fréquente des commits réels est le **littéral changé** (17,2 % en dominante, 25,5 % des commits en
contiennent un) et c'est aussi la moins couverte (31,4 % des commits « littéral changé » ont toutes leurs valeurs en (a)–(e)) : les
tâches fabriquées à ajouter en premier seraient l'édition de littéral, l'ajout d'import, l'ajout d'affectation, l'ajout d'élément dans une
collection et l'ajout d'argument, qui couvrent ensemble 49,7 % des commits en dominante.

## 5. Limites de la mesure

- (c) mesure l'**existence** d'une source, pas la capacité à la trouver. À 2 places, un nœud de 2 feuilles se « copie » de toute source
  qui partage la valeur à la même place ; la variante ancrée le borne par en dessous.
- Les fuites de CommitPackFT : les copies d'un dépôt (champ `repos`) et les versions d'un même fichier sont exclues ; d'autres versions
  peuvent rester (un fichier copié dans un dépôt sans lien déclaré, un commit plus récent d'un autre fichier du même dépôt qui contient
  déjà le code ajouté — CommitPackFT ne donne pas de dates).
- (b) n'introspecte que la bibliothèque standard ; les paquets installés comptent par leur nom de module seulement (consigne de la
  tâche).
- Le type d'un objet n'est connu que par les imports (`logging.getLogger`) ou un littéral (`"x".join`) : `x.append(…)` sur une variable
  n'est pas résolu (50 attributs du dev en (f) à cause de ça).
- Le libellé « littéral voisin » (difflib ≥ 0,6) est large, surtout sur Cortex.
- Les jeux : dev 665 fichiers (le partage en compte 665 analysables ; le rapport du pilote en a joué 660), Cortex 331 fichiers `M`
  (le pilote en a joué 324 : 7 exclus par son environnement).

## 6. Fichiers, commandes, commits

- `cd poc && ./lancer.sh ../.venv/bin/python -W ignore -m mesures.couverture_code --ouvriers 6` (83 s) ; `--resumer-seulement` refait le
  résumé depuis `couverture_code.valeurs.jsonl`.
- `cd poc && ../.venv/bin/python -W ignore -m mesures.familles_commits` (21 s ; lit les valeurs classées de M1).
- Tests : `cd poc && ../.venv/bin/python -m pytest tests/test_mesures_couverture_code.py tests/test_mesures_familles_commits.py -q` →
  9 verts (trois commits réels de CommitPackFT dev classés à la main : 16420, 1180, 605 ; les trois familles du plan 3 sur des commits
  écrits pour le test).
- Commits : `ebd7a8d` (code et tests), `10eb643` (ce rapport et PLAN-INTELLIGENCE §4).
