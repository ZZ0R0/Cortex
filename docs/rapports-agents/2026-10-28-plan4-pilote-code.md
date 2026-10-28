# Plan 4, le pilote sur le code (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Plan : `docs/PLAN-REFLEXION.md` §7 (plan 4), §9.6 (ce que le prototype apprend pour le plan 3), §10 (l'environnement) ; conception et
mesures reprises en §11 de ce document. Code : `poc/pilote/code_*.py` ; tests : `poc/tests/test_pilote_code.py` ; données :
`poc/data/jeux/pilote/code/` ; modèles `poc/data/modeles/pilote-code-*.pt` ; mesures `poc/data/mesures/pilote.code-*`. `poc/reflexion/`,
`poc/code_python/`, `takalaya/` non modifiés.

## 1. Les chiffres bruts

(en cours)

## 2. Le journal du travail

### 2.1 — 05 h 10, l'état de départ

- Le jeu v1 (`data/jeux/reflexion/`, écrit à 04 h 25) : 1 461 trajectoires, 73 659 pas ; instantané `poc/` à `ae2d2a5`, base V3 de
  490 042 ids ; « code de l'analyseur » : HEAD `9f51f22`, arbre propre.
- Depuis, `poc/reflexion/` a changé (commit `e1d7a0f` à 04 h 59 : `copier`, la ligne « déliés », `appelés`, `membres`, verdicts `lu` /
  `non_lu`) et `poc/code_python/` + `poc/reflexion/` ont des modifications non commitées (deux autres agents). Le jeu v2 des tâches de
  recherche (`data/jeux/reflexion-v2/`) n'existe pas encore.

### 2.2 — Le gel de l'environnement (`pilote/code_gel.py`, adaptateur)

**Le problème** : le pilote s'entraîne sur le jeu v1 puis agit en boucle fermée ; il faut que l'environnement de la boucle soit celui du
jeu (mêmes ids, mêmes vues, même masque). L'arbre de travail ne l'est plus, et il bouge pendant ce travail.

**L'adaptateur** : `git archive 9f51f22 poc/reflexion poc/code_python` dépaqueté dans `data/jeux/pilote/code/gel-9f51f22/poc/` (un lien
`data` vers le vrai `poc/data` : instantanés, cache de pytest, tokeniseur), et une copie du module takalaya V3 de `data/code_python/v3/`
(daté 03 h 56, celui du jeu : l'agent de la bascule peut le remplacer). `installer()` met ce dossier en tête de `sys.path` avant le premier
`import reflexion`. Rien n'est modifié dans `poc/reflexion/` ni `poc/code_python/`.

**Vérifié** : le monde de l'instantané `ae2d2a5` analysé par le gel a **490 042 ids** (comme le jeu) ; `reflexion.jeu.selection` rend les
**1 332 tâches fabriquées** du jeu, but et cibles pytest identiques pour toutes (**0 différence**) ; rejouées par leurs solveurs, les
1 332 trajectoires redonnent le jeu **action et retour identiques, pas pour pas (0 trajectoire différente sur 56 919 pas)**.

Les tests (`tests/test_pilote_code.py`) n'emploient pas le gel : dans une session pytest, `test_reflexion_*` doit voir l'arbre de travail.
Ils tournent donc sur l'environnement vivant (avec `copier`, `appelés`, `membres`) : le constructeur sait écrire ces sortes aussi.

(suite au fil du travail)
