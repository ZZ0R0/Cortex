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

## 3. Ce qui reste

(au fil du travail)

## 4. Commits

- Cortex : `097bc42` (pas 1) ; pas 2 (ce commit).
- takalaya (branche `code2`, poussée sur `main`) : `47b7d3b`, `b9cd2a6`, `1bf761f` (D125, D126, T11.61, T11.62). Le module de ce chantier
  `poc/data/code_python/v3/takalaya.so` = `1bf761f` ; l'ancien gardé en `takalaya.b27fd17.so`.
