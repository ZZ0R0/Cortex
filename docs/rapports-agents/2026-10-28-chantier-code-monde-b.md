# Chantier du code, monde B — étapes 1 à 4 (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement. Décisions de l'utilisateur suivies : `docs/PLAN-AGENT.md` §8.4. Plan et
résultats tenus dans `docs/PLAN-AGENT.md` §11 ; décisions de takalaya D87 à D91 dans `takalaya/SPECS-A-CADRER.md` partie 14.

**Monde B, en une phrase sur un cas** : pour ajouter `strict: bool = False` à `est_date`, le modèle n'écrit pas la ligne de texte ; il écrit
des opérations sur des nœuds (« crée un `paramètre` dont le `nom` est `strict`… ; range-le en `paramètre#2` d'`est_date` ») dans une
version de takalaya, et takalaya écrit le texte.

## 1. Les chiffres bruts

### Étape 1 — la règle de rendu par type (takalaya D87 à D91)

- Fichiers écrits par les **seules règles** (aucun texte source) : **186 / 186 ont le même arbre `ast` que l'original** (185 fichiers de
  `poc/` au 28 octobre à 1 h, plus `takalaya/code/tests/python/test_takalaya.py`).
- Même texte qu'`ast.unparse` (littéraux écrits comme dans la source) : **127 / 186**. Les 59 autres ne diffèrent que dans des f-strings :
  les 74 lignes qui diffèrent contiennent toutes une f-string (deux f-strings collées écrites en une ; expressions intérieures écrites
  par les règles, `{sum((p for p in x))}`).
- Écarts par type (le plus petit nœud fautif, nœud écrit seul) : `chaîne_formatée` 861, `littéral` 66 (morceaux de f-strings), `valeur_formatée` 1.
- Lignes de l'original que le rendu par les règles ne redonne pas : **14 361 / 55 950 (25,7 %)** = 3 475 lignes vides + 1 866 lignes de
  commentaire seul + 9 020 lignes de code dont la mise en forme change (coupures, commentaires de fin de ligne, parenthèses).
- `est_date` modifiée par les seules opérations (aucun texte donné) : paramètre `strict: bool=False` + `if strict:` / `assert isinstance(base,
  str)` : compile, **`tests/test_dates.py` 9 passed**, la base ne voit rien pendant la version, `rewind_version` → fichier identique,
  `fold_into` → étendues justes (`strict: bool=False`, `isinstance(base, str)`), retirer les deux ajouts → fichier d'origine.
- Rendu des 186 fichiers par les règles : 0,63 s (1,8 µs par nœud).
- takalaya : `cargo test` **170 verts**, 11 ignorés (perf) ; clippy 0 avec et sans `--features python` ; Python `test_takalaya.py` 11/11 ;
  perf en alternance avec fd18fb8 (3 passes, médianes) : T1.18 −2 %, T2.19 +7 %, T8.19 −4 %, T10.9 +0,3 %, T8.23 ±5 % (charge 15 à 40
  d'un autre agent : dans le bruit).
- Cortex : `pytest -k code_python` 38 puis 49 verts ; `vers_v3.py` refait (195 fichiers au moment de la mesure) : aller-retour
  **195 / 195**, portée **0 désaccord** (119 575 + 1 696 occurrences), **300 / 300** questions (refaites avec l'analyse, voir §3).

### Étape 2 — le jeu de modifications en opérations

Première passe (avant deux corrections, chiffres à remplacer par la passe en cours) :
- **git** (100 commits de Cortex, 331 fichiers modifiés) : **331 / 331 rejoués octet pour octet**, 100 / 100 commits ; par les seules
  règles 23 fichiers, avec textes des nœuds neufs 74, avec mise en forme 234 ; opérations par commit médiane 720, moyenne 1 212, max 9 317
  (les commits de Cortex ajoutent beaucoup de code : 993 fonctions ajoutées, chaque nœud est une opération `créer`) ; textes donnés
  6,7 Mo sur 10,9 Mo de fichiers d'après (dont 4,9 Mo : 131 fichiers où il a fallu donner le fichier entier).
- **Tests exécutables** : 84 commits ont des tests ; relancés à l'état du commit (`git archive`, sans `data/`) : **82 / 84 passent**.
- **CommitPackFT Python** (`bigcode/commitpackft`, 56 025 commits d'un fichier, 132 Mo, licence du jeu MIT) : licences permissives gardées
  (mit, bsd-2/3, apache-2.0, isc, unlicense, cc0) 50 152 ; écartés agpl 4 380, lgpl 821, mpl 528, artistic 85, epl 31, inconnue 28 ;
  12 004 fichiers créés/renommés/vidés écartés ; **38 148 traités : 32 777 rejoués exactement** (13 841 par les seules règles, 4 721 avec
  textes des nœuds neufs, 14 215 avec mise en forme), 3 054 non analysables (Python 2), 2 317 erreurs (deux défauts de `vers_v3.py`,
  corrigés, voir §3) ; opérations par commit médiane 10, moyenne 23, max 428 ; convention en texte : aller-retour et rejeu exacts
  32 777 / 32 777.

### Étape 3 — la convention en texte

- Chaque modification rejouée s'écrit en `<op> … </op>`, se relit à l'identique et se rejoue par l'exécuteur en texte jusqu'au texte
  d'après : **32 777 / 32 777** (CommitPackFT, première passe) ; git : dans la passe en cours.

### Étape 4 — les exécuteurs qui écrivent des faits

- En cours.

## 2. Ce qui a été fait, avec des exemples réels

(À compléter au fil du travail ; le détail des étapes 1 et 2 est dans `docs/PLAN-AGENT.md` §11.2–11.3.)

## 3. Découvertes et erreurs trouvées

- **Les projections polluent les parties d'un calque** : un calque partie d'un composé reçoit `calque →rôle→ tête` (une lambda en valeur
  d'une affectation a `valeur→ affectation`) ; le rendu prenait le type `affectation` pour le corps de la lambda (`lambda partie:
  affectation`) : 94 fichiers sur 185 changeaient de sens. Corrigé : le rendu saute les liens vers un type du schéma (takalaya D88).
- **300 / 300 devenu 280 / 300** : pas un défaut du rendu — le dépôt change pendant le travail (d'autres agents) ; les questions et
  l'analyse dataient d'heures différentes. Refaites ensemble : 300 / 300.
- `vers_v3.py` : deux plantages sur du code inhabituel de CommitPackFT : `from . import *` dans le fichier importé (lien réflexif, D13) et
  `import *` d'un module externe (pas un calque). Corrigés (lien sauté et compté ; import seulement d'un calque).
- Rendu : une partie existante sous un parent neuf perdait le saut de ligne de la règle (`…)assert …`) ; un nœud neuf avec un texte donné
  sans blancs de tête perdait aussi le sien (`est_anneeassert`). Corrigés dans `render.rs`.
- Rejeu : un commentaire de fin de ligne est hors de l'étendue du nœud (dans le texte du parent) ; le texte d'un nœud neuf le prend
  désormais. Reste : un commentaire de fin de ligne après la dernière instruction d'une fonction est dans le texte du fichier, d'où les
  textes de fichier entier (§1).

## 4. Ce qui reste

- Étape 4 à finir et mesurer ; passe finale des deux jeux.

## 5. Commits

- takalaya `aff246e` — Étape 11, pas 13 (D87 à D91) : le rendu par les règles.
- Cortex `065af4d` — étape 1 : les 73 gabarits en données, `rendu_regles.py`.
