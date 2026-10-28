# Chantier du code, monde B — le déterminisme de l'analyse, les rendus faux, les nœuds neufs sur plusieurs lignes (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement. Suite de `2026-10-28-chantier-code-rendu-et-vitesse.md` (« Ce qui
reste »). Rapport tenu au fil du travail. takalaya : branche `code2` (arbre `/home/zyx/Documents/takalaya-code2`).

**De quoi on parle.** L'analyseur (`poc/code_python/analyseur.py`) lit un fichier Python et écrit des opérations (créer un nœud, le
ranger, le nommer) ; takalaya les rejoue dans une base et écrit le texte par une règle de rendu par type (un gabarit). Le jeu de
modifications (`jeu_operations.py`) analyse chaque fichier modifié d'un commit avant et après, en tire les opérations, et les rejoue dans
une version de takalaya jusqu'au texte d'après.

## 1. Les chiffres bruts

### 1.1 — Pas 1 : le déterminisme de l'analyse

**Ce qui dépendait de l'environnement.** Chaque module importé hors du projet devient un nœud `module_externe` avec un attribut
`catégorie` (« bibliothèque standard », « installé », « introuvable », « compilé dans le dossier »). La catégorie « installé » venait de
`importlib.util.find_spec`, qui cherche dans `sys.path` : le dossier courant (quand on lance `python -m …`), le dossier du code (`poc/`
contient `data/`, `tests/`, `ingestion/`), et les chercheurs ajoutés par des paquets (`setuptools` ajoute `DistutilsMetaFinder`, dont la
réponse pour `distutils` dépend de ce que le processus a importé). Une valeur d'attribut différente, c'est un nœud de valeur différent :
tous les ids qui suivent glissent d'un cran, et le fichier entier diffère.

**La mesure** (harnais du scratchpad `det/determinisme.py` : l'analyse de poc/ — un même instantané `git archive` pour tous les
lancements — et des 38 148 fichiers de CommitPackFT, avant et après, une empreinte des opérations par fichier). Quatre lancements :
(1) depuis `poc/`, code de `poc/`, `PYTHONHASHSEED=1` ; (2) depuis une copie du code sans `data/`, `PYTHONHASHSEED=2`, setuptools,
`_distutils_hack`, `distutils.log`, numpy importés avant, fichiers traités à l'envers ; (3) depuis un dossier `piege/` qui contient des
paquets `utils/`, `tests/`, `models/`, `config/`… , `PYTHONHASHSEED=3` ; (4) comme (3), seed au hasard, imports d'abord et ordre inverse.

| paire de lancements | fichiers de CommitPackFT différents, avant | après |
|---|---|---|
| depuis `poc/` / depuis la copie (imports d'abord, ordre inverse) | 38 | **0** |
| depuis `poc/` / depuis `piege/` | 1 125 | **0** |
| `piege/` ordre normal / `piege/` imports d'abord et ordre inverse | 11 | **0** |
| poc/ (même instantané), toutes les paires | 0 | **0** |

Deux causes, deux corrections :
- **la catégorie d'un module** (`categorie_de_module`) ne lit plus que (a) une **liste figée**, `poc/code_python/modules_connus.json`
  (versionnée) : la bibliothèque standard de Python 3.13 (`sys.stdlib_module_names`, 290 noms) plus les 25 modules que Python 3 a
  retirés (`distutils`, `imp`, `asyncore`, `cgi`…) ; les 107 noms de premier niveau des dossiers `site-packages` du `.venv`, lus sur le
  disque sans rien importer (`noms_de_premier_niveau` : un sous-dossier dont le nom est un identifiant, un fichier dont la fin est un
  suffixe de module) ; (b) la racine des modules déclarée du projet (un `.so` du nom du module : « compilé dans le dossier »). Plus
  aucun appel à `find_spec`. La liste se refait par `python -m code_python.analyseur --figer-modules` : un changement visible dans git ;
- **l'ordre des variables `global`** : `def init(): global c, b, a` puis `a = 1; c = 2; b = 3` — les liaisons allaient au fichier dans
  l'ordre de l'ensemble `globales` (un `set` de chaînes : son ordre suit `PYTHONHASHSEED`) ; elles y vont maintenant dans l'ordre du texte
  (`a`, `c`, `b`). Trouvé par la mesure : 5 à 12 fichiers différaient encore d'un lancement à l'autre après la première correction.

**Ce que la liste figée change dans les sorties** (CommitPackFT, imports comptés par fichier, comparé à `find_spec` lancé depuis
`poc/`) : `distutils` 1 086 « installé » → « bibliothèque standard » ; `tests` 542, `test` 87, `data` 31 (des dossiers de poc/ ou du
dossier courant), et 21 paquets que `setuptools` embarque (`importlib_metadata`, `typeguard`, `jaraco`…) « installé » → « introuvable » ;
`imp` 91, `cgi` 15, `pipes` 9, `lib2to3` 9… « introuvable » → « bibliothèque standard ». 1 621 fichiers de CommitPackFT ont donc une
analyse différente de celle d'hier (des valeurs d'attribut, pas la structure : le rendu ne change pas).

**Les vérifications** : `vers_v3.py` (les 300 questions refaites sur l'état actuel de poc/, leur corrigé recalculé par `ast` seul : 0
écart) : aller-retour 238 / 238, portée 157 541 accords sur 157 541, 300 / 300 questions, 300 / 300 après les deux modifications ;
`pytest -k code_python` : 91 verts (4 neufs, `tests/test_code_python_determinisme.py` : un dossier courant piégé et `find_spec` qui casse ;
la lecture de `site-packages` ; la liste figée ; deux processus de `PYTHONHASHSEED`, dossiers et imports différents qui écrivent les
mêmes octets).

### 1.2 — Pas 2 : les rendus faux par les seules opérations

**De quoi on parle.** Chaque fichier modifié d'un commit est rejoué par ses SEULES opérations (aucun texte donné), puis le texte rendu
est relu par `ast` (`poc/code_python/sens_du_rendu.py`, neuf) : **identique** au texte d'après ; **même sens** (même arbre `ast`, la mise
en forme diffère) ; **erreur de syntaxe** (le texte ne se relit pas) ; **autre sens** (il se relit, mais c'est un autre programme).

| CommitPackFT, 38 148 fichiers (3 054 non analysables : du Python 2) | avant (module `b27fd17`, analyseur du pas 1) | après |
|---|---|---|
| identique au texte d'après | 25 879 | **26 621** |
| même sens | 8 847 | 8 377 |
| erreur de syntaxe | 258 | **58** |
| autre sens | 110 | **38** |

| git, 331 fichiers des 100 commits de Cortex | avant | après |
|---|---|---|
| identique / même sens | 92 / 229 | **94** / 230 |
| erreur de syntaxe / autre sens | 2 / 8 | 2 / **5** |

(Le rapport précédent donnait 384 erreurs et 125 autre sens : mesuré avant ses derniers commits, sans script gardé ; la mesure d'avant de
ce tableau est refaite par `sens_du_rendu.py` sur le code et le module au début de ce travail.)

**Les f-strings écrites par leurs seules règles** (chaque f-string d'un fichier, son texte par `render_rules` comparé à son texte
source) :

| | avant | après |
|---|---|---|
| poc/ (241 fichiers, du code de 2026) | 1 865 / 2 001 (93,2 %) | **1 992 / 2 001 (99,6 %)** |
| CommitPackFT, fichiers d'après | 497 / 550 (90,4 %) | **545 / 550 (99,1 %)** |

Les 9 + 5 qui restent : les blancs d'une expression dans les accolades (`{a*b}` écrit `{a * b}`, `{ my_eyes:}`), des parenthèses en trop
dans la source (`{int((d % 3600) // 60):02d}`) — la mise en forme d'une expression, que les règles normalisent partout dans le code, pas
seulement dans une f-string.

**Les vérifications** : `vers_v3.py` aller-retour 241 / 241, portée 162 050 accords sur 162 050, 300 / 300 questions (avant et après les
deux modifications) ; rendu de poc/ par les seules règles : même arbre `ast` 241 / 241 ; `pytest -k "code_python or reflexion or pilote"`
146 verts, 6 sautés ; takalaya `cargo test` 190 verts, clippy 0 avec et sans `--features python`, `test_takalaya.py` 14 / 14.
**Vitesse** : `render_source` sur 120 fichiers du jeu git, minimum de dix rendus, l'ancien module et le neuf lancés en même temps sur deux
cœurs (la machine est à une charge de 25 à 32 : les secondes du mur ne comparent rien) : rapport neuf / ancien 0,997, 1,025, 1,009 ; une
première version, sans le cache des suites des parents, faisait 1,27 (corrigé avant le commit).

## 2. Le détail

### 2.1 — Pas 2 : les classes de rendus faux, et ce qui les corrige

Les 368 fichiers faux du départ (258 + 110), classés à la main sur leur première ligne fausse (`ast` : la ligne de l'erreur, ou le
premier nœud qui diffère) ; chaque correction a son cas dans `poc/tests/test_code_python_differences.py` (CAS) et, pour takalaya, T11.61
et T11.62.

| classe (cas réel) | fichiers | correction |
|---|---|---|
| une instruction collée à la précédente : `return Nonedef parse_html_value(html):` — les lignes vides retirées devant une définition | ~80 | takalaya **D125** : le bord d'avant une partie faite de blancs retirée n'est pas recopié de la source (vide : les blancs sont dans la partie) |
| deux lignes vides remplacées par une rendaient trois lignes vides | (dans le même groupe) | D125 : une ligne vide n'est pas réécrite au plus près ; chaque côté retire les blancs de son propre nœud |
| une méthode existante rangée dans une classe neuve : `self.costumes = []def addCostume(…)`, puis son corps à l'ancienne indentation | ~30 | D125 : une partie existante réécrite sous un parent écrit par sa règle reçoit ses blancs de tête, et ses lignes suivent sa nouvelle indentation |
| un `elif` sorti du `sinon` de son parent : `elif "SUCCESSFUL" in stroutput:` sans `if` | ~10 | takalaya **D126** : un nœud recopié dont le mode change (elif → corps) est réécrit au plus près dans le nouveau mode |
| `else:` + `if` imbriqué devenu `else:\n    elif …` | ~5 | Cortex : `ast` ne distingue pas `else:` + `if` d'un `elif` ; l'analyseur note `sinon_bloc` sur le `si` (le gabarit écrit alors `else:`) ; D126 réindente le `if` |
| un paramètre dont le texte dépend de ses voisins : `*args` → `self` rendait `*self` ; `def f(a, *, c, *, b=1)` ; `, /` doublé | ~40 | Cortex : l'étendue d'un paramètre couvre `*`, `**`, le `*, ` d'un premier mot-clé seul et le `, /` d'un dernier positionnel seul ; D126 : un nœud recopié dont les voisins changent le texte de son gabarit est réécrit |
| `class Sprite()(Stage)` | ~5 | Cortex : `class C():` reçoit `parenthèses` (le gabarit écrit `()`) |
| `from .judicious import BASE_URL,\n    register,\n)` (les parenthèses d'un import perdues) | ~20 | Cortex : `from m import (…)` reçoit `parenthèses` |
| `fields = ('email',` (la parenthèse d'un n-uplet perdue) | ~15 | Cortex : un n-uplet écrit entre ses propres parenthèses reçoit `parenthèses` (pas `(a), (b)`) |
| un `try` sorti d'un `if` : `try:` à la bonne place, son corps et son `except` à l'ancienne indentation | ~12 | D126 : une partie existante écrite à côté d'une partie neuve suit sa nouvelle indentation |
| tout un corps décalé de 4 espaces quand un `if` neuf remplace un `if` intérieur | ~15 | D126 : l'indentation d'un bloc ne se lit que sur une partie qui y était dans la base (défaut d'avant ce chantier) |
| des chaînes sur plusieurs lignes réindentées à tort (régression trouvée par la mesure, corrigée) | 5 | D126 : le texte d'un nœud sans partie (un littéral) ne suit pas la réindentation |

**Ce qui reste (58 + 38)** — aucune classe au-dessus de 10 fichiers :
- les parenthèses d'une expression écrite sur plusieurs lignes, que la règle perd quand l'expression change (`p = (ggplot(…) +\n
  geom_point(…))` → sans parenthèses, une erreur ; `assert(ss.hostname …)` → `assertss.hostname`, un autre programme) : environ 15 ;
- une liste d'import entre parenthèses qui perd ses parenthèses dans le texte d'après (`from x import (a,\n b)` → `from x import a, b`) :
  le séparateur `,\n    ` de la source est gardé sans les parenthèses : 8 ;
- un bloc écrit sur la ligne de son en-tête (`if self.nparray: transformed = …`) qui reçoit une seconde instruction : 3 ;
- une valeur par défaut collée (`c=SOUNDSPEED=SOUNDSPEED`), un décorateur à l'indentation d'une méthode déplacée, des cas d'appariement
  (un nœud apparié à un autre de même forme : `market = views.do_reindex()`) : le reste.

### 2.2 — Pas 2 : les f-strings exactes (Cortex, `analyseur.py` `visiter_JoinedStr`, `schema.py` ; PLAN-AGENT §11.11)

**Le principe.** Le texte d'une f-string se coupe aux `{…}` de ses valeurs formatées (leurs étendues `ast` sont exactes en 3.13) : entre
deux, un morceau de texte brut. Ce morceau va au littéral qui le couvre (`texte_fstring`) — il contient alors, s'il y en a, les guillemets
et le préfixe d'une chaîne collée et le saut de ligne entre deux chaînes collées ; un morceau qui n'a pas de littéral (`f"{x}" f"{y}"` :
`" f"`) va à la valeur formatée voisine (`avant`, `après`). Une valeur formatée note ce que son texte dit en plus de ses parties : les
blancs après `{` (`ouverture`), des parenthèses autour de la valeur (`entre_parenthèses`), les blancs et le `=` après elle
(`après_valeur`), une conversion `!r` que `=` sous-entend (`conversion_implicite`). La `chaîne_formatée` garde le préfixe et le guillemet
de sa PREMIÈRE chaîne (avant : `f` était ajouté de force), `guillemet_fin` si la dernière se ferme autrement, `multiligne` si deux chaînes
collées sur deux lignes sont entre leurs propres parenthèses (`return (…\n …)`, pas `print(…)`).

**Cas** (chacun écrit exactement par les seules règles, `test_chaque_f_string_s_ecrit_exactement_par_ses_seules_regles`) :
`f"a{x}b" "c"` (le littéral `b" "c`) ; `"a {" f"{b}"` (préfixe vide, l'accolade de la première chaîne non doublée) ; `f"{x!r:>{w}.{p}f}
{y=}"` ; `f"{x = }"` ; `f"{x=:>10}"` ; `f"{ (a if b else c) !r}"` ; `f'{a if b else c}'` ; `f"{f'{a}'}"` ; `f'{ {1: 2} }'` ;
`f'{(lambda: 1)()}'` ; `f'{x:{w}{p}}'` ; `rf'\d{x}'` ; triples guillemets ; `f"{{échappée}} {x}"`.

**Les gabarits** (données, `schema.py`) : `valeur_formatée` écrit `avant`, `{`, `ouverture` (sinon un blanc devant un dictionnaire ou un
ensemble : `{{` serait une accolade échappée), la valeur (entre parenthèses si `entre_parenthèses` ; à la priorité 5 pour un `lambda` et
un `:=`, dont le `:` ouvrirait le format ; à la priorité 2 sinon : `{a if b else c}` n'a plus les parenthèses d'`ast.unparse`),
`après_valeur`, la conversion (sauf implicite), `:format`, `}`, `après` ; `littéral` écrit rien si `texte_fstring_vide`.

### 2.3 — Pas 3 : un nœud neuf trop large, coupé par sa règle (takalaya D131 ; PLAN-AGENT §11.12)

**De quoi on parle.** Un nœud neuf (un appel, une liste, des paramètres, un `from … import` que le modèle crée) était toujours écrit sur
une ligne par son gabarit. Exemple : dans un fichier dont les lignes tiennent en 79 colonnes, un appel neuf de 120 colonnes restait sur
une ligne. Le moteur de takalaya ne connaît pas Python : la coupure est écrite dans les gabarits (données de `schema.py`), avec quatre
morceaux neufs du langage des gabarits :
- `{?≤N}A{:}B{;}` : A est écrit à sa place ; si une de ses lignes dépasse N colonnes, A est retiré et B est écrit. `{?≤}` : N = la plus
  longue ligne du texte source du fichier ; `{?≤79+}` : la plus grande des deux (au moins 79) ;
- `{R¶PAS¶SÉP}` : un élément par ligne, un pas plus loin ;
- `{⇤}` note la colonne courante ; `{R⇥SÉP}` remplit la ligne, et un élément qui ne tient plus va à la ligne suivante, sous la colonne
  notée.

**Les deux formes de coupure** (les gabarits de Python les écrivent toutes les deux, le style en garde une) :
- `alignée` (la forme de 914 des 976 appels coupés de poc/, et de 3 412 des 7 687 appels coupés d'un fichier d'après sur cinq de CommitPackFT) :
  `resultat = calculer_la_chose(premier_argument_long, second_argument_long, troisieme,` / `                             quatrieme_argument,
  cle=valeur_par_defaut)` — écrit exactement par les seules règles (test `test_un_appel_trop_large_est_coupe_par_sa_regle`) ;
- `accrochée` (celle de black : 2 921 « ferme seule » + 1 354 « ferme sur le dernier » dans CommitPackFT) : `f(\n    a, b\n)`, sinon
  `f(\n    a,\n    b,\n)`.

**Ce que la mesure dit** (fichiers identiques au texte d'après par les seules opérations ; poc/ écrit entier par les seules règles) :

| style, largeur, forme | CommitPackFT identiques / 38 148 | git identiques / 331 | poc/ : lignes perdues (dont coupées) / 73 371 |
|---|---|---|---|
| `unparse`, sans coupure | 26 621 | 95 | 8 870 (6 292) |
| `unparse`, `≤` (la largeur du fichier seule), alignée | 25 777 | 96 | 8 390 (5 812) |
| **`unparse`, `≤79+`, alignée (le défaut)** | **26 447** | **96** | **8 390 (5 812)** |
| `unparse`, `≤99+`, alignée | 26 543 | 96 | 8 390 (5 812) |
| `unparse`, `≤79+`, accrochée | 26 122 | 94 | 8 730 (6 151) |
| `pep8`, sans coupure | 26 628 | 103 | — |
| `pep8`, `≤79`, accrochée | 25 790 | 63 | — |
| **`pep8`, `≤79`, alignée (le défaut)** | **26 281** | **78** | — |

Lecture : couper (forme accrochée, comptée fichier par fichier) rend juste la mise en forme de 52 à 96 fichiers de CommitPackFT, et en
rend fausse 200 (`≤99+`) à 1 770 (`≤`) : leurs auteurs gardent
des lignes plus longues que la règle (`print("{}: {}/{}".format(frameset.name, frameset.ladl_string, frameset.lvf_string))`, 90
colonnes, dans un fichier dont la plus longue ligne avant le commit faisait 85). La largeur du fichier seule (`≤`) coupe les petits
fichiers (`import sys` / `print(sys.path)` : 15 colonnes) : écartée. Sur le code de Cortex (git), la largeur 79 du style `pep8` fait
perdre 25 à 40 fichiers : ses lignes vont jusqu'à 140 colonnes. Le sens ne change jamais (même nombre d'« autre sens », 38 ; erreurs de
syntaxe 58 avec `≤79+`). Défauts trouvés en chemin et corrigés : une fonction sans paramètre coupée `def f(,\n):` ; `from m import *`
mis entre parenthèses ; `render_rules` ne lisait pas la largeur du fichier.

**Les défauts posés** : `unparse` coupe à `79+` (la largeur des lignes voisines, au moins 79), `pep8` à 79, tous deux dans la forme
`alignée` (celle qui perd le moins). `largeur: None` garde tout sur une ligne (comme avant). **La question pour l'utilisateur** : couper
ou non — voir §4.

**Compatibilité** : un module de takalaya d'avant D131 refuse `{?≤…}` ; `vers_v3.declarer` écrit alors le gabarit sans coupure
(`schema.sans_coupure`, testé) : l'agent de la réflexion, dont le module est figé, garde ses rendus d'avant.

### 2.4 — La question 4 : un nom lié deux fois, les deux mondes (non tranché)

**Le cas.** Un fichier a `import logging`, puis un commit ajoute `import logging.handlers` ; plus bas, `logging.getLogger()`. Les deux
imports lient le même nom `logging` dans le fichier.

**Ce que l'analyseur écrit** (l'analyse du texte d'après, vérifiée sur ce cas) : une `variable{nom: logging}` du fichier, et TOUTES les
occurrences `logging` — les deux noms des imports et la lecture de `logging.getLogger` — renvoient (`référence→`) à cette variable ; chaque
`nom_importé` garde son `importe→` vers son module (`logging`, `logging.handlers`). Avec un seul import, il n'y a pas de variable : le
symbole est le `nom_importé` lui-même, et la lecture le vise.

**Ce que la version garde** (le rejeu des seules opérations, `portee_neuve.py`) : le fichier d'avant n'avait qu'un import, donc le symbole
`logging` de la base est le `nom_importé` du premier import. Le nom neuf (`import logging.handlers`) le trouve déjà lié et renvoie à lui ;
la lecture existante continue de le viser. Aucune variable n'est créée.

**Les deux mondes.**
- **(a) la version fait comme l'analyseur** : au second import, takalaya (ou `portee_neuve`) crée la `variable logging`, la dénote à la
  place du `nom_importé`, et réécrit les renvois de toutes les occurrences, existantes comprises. Le rendu ne change pas (un renvoi
  n'est pas écrit). La portée de la version égale l'analyse du texte d'après (les 335 occurrences neuves en désaccord du rapport
  précédent disparaissent) ; mais une modification qui ajoute un import change le symbole de lectures que le modèle n'a pas touchées :
  « qui lit le symbole `logging` ? » rend la variable, plus le premier import, et un type relevé sur une lecture (invalidation par
  dépendance) est attaché à un autre symbole.
- **(b) l'analyseur fait comme la version** : un nom lié deux fois garde son premier symbole (le premier `nom_importé`, la première
  `def`) ; les liaisons suivantes le relient (`référence→` vers lui). Rien ne change dans la base quand un import s'ajoute ; mais le
  symbole ne dit plus qu'il a deux liaisons (une question « où `logging` est-il lié ? » doit suivre les renvois des noms d'import), et
  `def listener` puis `listener = …` donnerait une `fonction` comme symbole d'un nom qui est ensuite une valeur.

Aujourd'hui : l'analyseur fait (a) pour lui-même, la version fait (b) ; la question décide lequel des deux change.

## 3. Ce qui reste

- Les rendus faux par les seules opérations : 58 erreurs de syntaxe et 38 autre sens sur CommitPackFT (classes au §2.1 : les
  parenthèses d'une expression sur plusieurs lignes qui change, un import qui perd ses parenthèses, un bloc écrit sur la ligne de son
  en-tête qui reçoit une seconde instruction, des cas d'appariement), 2 et 5 sur git.
- Les f-strings : les blancs d'une expression dans les accolades (9 sur poc/, 5 sur CommitPackFT), comme partout dans le code.
- La coupure : la forme d'une liste existante sur une ligne qui reçoit un élément et devient trop large n'est pas coupée (la suite tracée
  d'un nœud existant garde la forme sur une ligne) ; un dictionnaire, un ensemble, un n-uplet, les bases d'une classe neufs ne sont pas
  coupés (seuls l'appel, la liste, les paramètres, l'import) ; un commentaire de fin de ligne n'entre pas dans la largeur mesurée.
- Les trois questions du §4.

## 4. Les questions pour l'utilisateur

1. **Couper les nœuds neufs trop larges ?** (`🔸`, §2.3) Codé et posé par défaut comme demandé (`unparse` : la largeur des lignes
   voisines, au moins 79 ; `pep8` : 79 ; forme alignée). La mesure dit que garder une ligne redonne plus souvent le texte d'après :
   CommitPackFT 26 621 identiques sans coupure contre 26 447 coupés (`unparse`), 26 628 contre 26 281 (`pep8`) ; git 95 contre 96
   (`unparse`), 103 contre 78 (`pep8`). `largeur: None` dans `schema.STYLES` remet la ligne unique.
2. **Un nom lié deux fois** (§2.4) : (a) la version crée la `variable` comme l'analyseur, ou (b) l'analyseur garde le premier symbole
   comme la version.
3. **Le style** (`unparse` / `pep8`) et **la profondeur de l'invalidation** : inchangés (rapports précédents).

## 5. Les chiffres finaux du jeu de modifications (régénéré avec les défauts, module `5a54164`)

| | avant ce travail (rapport précédent) | après |
|---|---|---|
| CommitPackFT `unparse` : seules opérations / textes des nœuds neufs / mise en forme (sur 35 094) | 25 879 / 3 400 / 5 815 | **26 449** / 3 555 / 5 090 |
| CommitPackFT `unparse` : octets de texte donnés / fichiers à texte entier | 6,74 Mo / 1 000 | **5,65 Mo / 238** |
| CommitPackFT `pep8` : seules opérations | 25 971 | 26 281 |
| git `unparse` : seules opérations / textes / mise en forme (sur 331) | 92 / 56 / 183 | **96** / 55 / 180 |
| git `pep8` : seules opérations | 99 | 78 (la coupure à 79 colonnes) |
| convention en texte : rejeu exact | 35 094 / 35 094 ; 331 / 331 | **35 094 / 35 094 ; 331 / 331** |
| rendu par les seules opérations : erreurs de syntaxe / autre sens (CommitPackFT) | 258 / 110 (mesuré au départ) | **58 / 38** |
| `vers_v3.py` : aller-retour, portée, questions | 238 / 238, 157 541 / 157 541, 300 / 300 | **242 / 242, 162 960 / 162 960, 300 / 300** |
| poc/ par les seules règles : même arbre `ast` ; lignes perdues | 241 / 241 ; 8 870 | **242 / 242 ; 8 594** (dont coupées 5 847) |
| déterminisme de l'analyse (4 lancements, CommitPackFT) | 38 à 1 125 fichiers différents | **0** |
| takalaya `cargo test` / Cortex `pytest -k "code_python or reflexion or pilote"` | 188 / — | **194** / 148 verts, 6 sautés |

## 6. Commits

- Cortex : `097bc42` (pas 1, déterminisme), `d6b3fb9` (pas 2, rendus faux et f-strings), `28cf6cd` (pas 3, coupure ; PLAN-AGENT §11.11,
  §11.12), puis ce rapport final.
- takalaya (branche `code2`, poussée sur `main`, arbre retiré à la fin) : `47b7d3b`, `b9cd2a6`, `1bf761f` (D125, D126, T11.61, T11.62) ;
  `ecf6865`, `d4e5764`, `5a54164` (D131, T11.63 ; le numéro D127 de ses deux premiers messages est devenu D131 : D127 à D130 sont ceux de
  l'écriture). Le module `poc/data/code_python/v3/takalaya.so` = `5a54164` ; gardés : `takalaya.b27fd17.so`, `takalaya.1bf761f.so`.
- Note pour l'agent de la réflexion : son module figé (`02e3c8d`) n'a ni D125, D126 ni D131 ; `code_python` lui écrit les gabarits sans
  coupure (repli), mais les rendus de D125 et D126 ne sont que dans `1bf761f` et après.
