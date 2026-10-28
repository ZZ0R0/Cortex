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

## 2. Le détail

(au fil du travail)

## 3. Ce qui reste

(au fil du travail)

## 4. Commits

- Cortex : pas 1 (ce commit).
