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

### 2.3 — L'état, la grammaire des actions, le réseau (06 h 00, `code_etat.py`, `code_modele.py`)

**Une action = une suite de choix, chacun parmi des candidats que l'environnement calcule.** Exemple réel (dev, paramètre) :
`<op> créer $5 appel dans=#6347 fonction:#6690 argument#1:#6693 … mot_clé#1:$4 résolution=interne </op>` est lu en : sorte `op:créer`
(parmi les sortes du masque) → calque `#6347` (parmi les éléments où `créer` est permis) → type `appel` (parmi les 70 types que la règle
`contient` du type `fonction` accepte) → partie « rôle fonction » (parmi les rôles que la règle `accepte` du type `appel` donne, les
attributs, FIN) → nœud `#6690` (parmi les éléments visibles dont le type est dans la règle `vers` du rôle) → … → partie « attribut
résolution » → valeur `interne` (parmi les valeurs du but, les noms et les attributs des nœuds visibles, les valeurs connues de cette
clé) → FIN. Le rang `argument#1` n'est pas choisi (le suivant). Le `$5` non plus (un de plus que le plus grand nom en cours). Aucun
texte libre : les noms neufs des tâches (`strict`, `n_r`, `f_enveloppe`) sont des valeurs du but, pointées.

**Vérifié** : (1) les 56 919 pas des solveurs se lisent en choix ; les 1 111 exclus sont 754 erreurs injectées reconnues, ≈ 330 autres
erreurs injectées vues comme « hors grammaire » (la valeur `stirct`, `vebreux`, `…_rx`, `…_enveloppe_` n'est pas une valeur permise : le
pilote ne peut pas écrire une faute de frappe), et ≈ 30 vrais trous (un nœud d'appel de plus de 9 arguments que la vue ne montre pas,
3 `lancer_tests` du solveur hors du masque) ; (2) test : à chaque pas, pour chaque sorte permise, « toujours le premier candidat » et
« toujours le dernier » finissent sur une action que `solveurs.dans_le_masque` accepte (0 hors masque sur plus de 200 essais) — une
borne de 24 parties par action a été ajoutée après que « toujours le dernier » a bouclé sur un rôle ordonné sans borne ; (3) test : les
scores du réseau décision par décision (boucle) sont ceux du lot (entraînement), à 10⁻⁴.

**Le réseau** (`PiloteCode`) : un encodeur (transformeur) sur les éléments de l'état ; un décodeur causal sur les décisions de l'action,
qui lit l'encodeur ; une seule tête : score d'un candidat = produit scalaire entre la requête de la décision et le vecteur du candidat
(l'élément encodé, le symbole, le rang, ou la ligne d'un nœud hors de l'état). Aucune sortie n'a la taille d'un vocabulaire.

### 2.4 — L'imitation, première version (06 h 10)

41 827 pas d'entraînement (paramètre, renommage, remplacement ; les commits sont tenus à part : leur fenêtre ne dit pas le texte
d'après, aucun pilote ne peut les déduire), 7 768 de dev. 2,2 M de paramètres, 10 époques de 15 à 50 s (carte partagée). Dev forcé par
l'enseignant : **décisions justes 99,99 %, actions entièrement justes 7 766 / 7 768 (99,97 %)**. 0,41 M : 99,95 % ; 0,71 M : 100 %.

### 2.5 — La boucle fermée, première version (06 h 40) et deux défauts trouvés

224 tâches (dev 107, test 117 ; les tâches de base, sans les variantes à erreur injectée : le but et la base sont les mêmes, le pilote
ferait exactement la même chose). Le solveur les réussit toutes (224 / 224).

- **Défaut de l'adaptateur, le mien** : 14 exceptions `FileNotFoundError … gel-9f51f22/.venv/bin/python` — `controles.lancer_pytest`
  lance le Python de `RACINE_POC.parent/.venv` ; le cache de pytest répondait pour tous les textes identiques à ceux du solveur, donc
  seules les tâches où le pilote écrit un autre texte lançaient vraiment pytest. Corrigé (un lien `.venv` dans le gel).
- Après correction : **214 / 224 réussies** (dev 103 / 107, test 111 / 117) ; paramètre 109 / 110, renommage 81 / 81, remplacement 24 / 33 ;
  **0 action hors du masque, 0 action refusée** par l'environnement ; 0 impasse.
- **Défaut de l'état, trouvé en lisant les 10 échecs pas à pas contre le solveur** : 4 remplacements où le pilote, dans la sous-tâche
  d'un fichier appelant, fait `appelants #f in #fichier` au lieu de `chercher f in #fichier` (puis l'import de l'enveloppe) — le solveur
  importe seulement si le fichier appelant n'est pas celui de f ; le vecteur d'un nœud ne disait pas dans quel fichier il est. Ajouté :
  deux drapeaux de provenance (le nœud est-il dans le fichier de la cible du cadre, dans celui de la cible racine). C'est la leçon du
  prototype (§9.6 point 4 : « le vecteur d'un nœud n'a pas son calque »).
- Les 5 autres remplacements : la recopie d'un `import_depuis` de 7 noms ou plus (une partie sautée ou doublée, un `commentaire#1` entre
  deux `importé` oublié) → le fichier ne s'analyse plus. Le pilote se trompe sur une longue recopie ordonnée ; `copier` (environnement
  vivant, jeu v2) en ferait un seul choix.
- La 1 paramètre : N = 11, l'appel de 11 arguments ; une partie oubliée à la recopie.
- **Les erreurs du pilote lui-même** : 10 tâches où l'un de ses `lancer_tests` échoue ; **0 corrigée**. Les corrections du jeu sont
  celles d'erreurs injectées (une faute de frappe : rembobiner et refaire ; un appelant oublié : ouvrir sa sous-tâche) ; les erreurs du
  pilote sont d'une autre sorte (un import manquant, une syntaxe cassée), qu'aucune démonstration ne corrige : après l'échec, il rend
  « échec », ou rembobine puis rend « fait ».

### 2.6 — Défaut de l'environnement vivant (consigné, pas corrigé : pas mon dossier)

Sur l'arbre de travail du 28 octobre vers 06 h (modifications non commitées de `poc/code_python/` et `poc/reflexion/`), une tâche jouée
une seconde fois dans le même monde après `monde.recharger` ne rend plus `def double(x, *, strict):` mais `def double(x, strict):` (le
`*` du mot-clé seul disparaît) : le solveur échoue à la 2ᵉ fois sur la même tâche. Le gel n'a pas ce défaut (1 332 rejeux identiques au
jeu). Les tests du pilote prennent un monde neuf par partie.

### 2.7 — 2Wiki : le possessif (07 h 00, `pilote/pilote.py`)

La règle de rendu `possessifs` : la marque qui suit un nom recopié par pointeur (« 's » ou « ' ») est réécrite d'après la dernière lettre
du nom, comme le gabarit de la référence (`interface_questions.possessif`). Dev entier, pilote 5 M (le même modèle) : exact 8 365
(inchangé : le juge n'est pas touché) ; **à requêtes égales, phrases différentes de la référence : 422 → 103** (12 238 identiques sur
12 341).

### 2.8 — 2Wiki : le monde B des égalités (06 h 30)

**De quoi on parle** : une égalité = `follow` rend plusieurs valeurs au même compte le plus haut (« Julian Richards (1) ; Fangoria (1) »
pour un réalisateur). Monde B (décision du 28 octobre) : départager seulement par la nature des valeurs, refuser sinon.

**Ce qui est fait** : la nature de chaque valeur de `follow` (`requetes.Executeur.nature` : person, country, place, organization, award,
work, ou rien) devient un trait du nœud du pilote (`etat.GENRES_DE_VALEUR`, trait `genre`, dernier de `modele.TRAITS` ; un modèle
d'avant se charge avec sa table à zéro et rend les mêmes sorties). Démonstrations : les trajectoires du monde B déjà écrites
(`data/jeux/interaction/train.mondeB.jsonl.gz`, `dev.oracle.mondeB.jsonl.gz`) converties avec `--natures` (`data/jeux/pilote/mondeB/`) :
couverture du masque hors pas vides 99,999 % (train) et 100 % (dev), aucun résultat différent de la référence. Pilote 1,9 M, même
recette que le prototype (8 époques, lots de 128), 7 min sur la carte ; mesuré sur le dev entier avec l'oracle du monde B (ancien
module du `.venv`, base `2wiki-contextes.rkyv`, avant la bascule).

| dev entier (12 576), monde B | modèle d'interaction monde B (PLAN-AGENT §9.10) | pilote 1,9 M monde B | politique imitée |
|---|---|---|---|
| paramètres | 33,4 M | **1,9 M** | |
| exact | 8 414 (66,9 %) | **8 499 (67,6 %)** | 8 521 |
| exact sur chemin | | 8 435 (97,7 %) | |
| refus justifiés / injustifiés | 2 938 / 176 | 2 941 / **82** | |
| précision quand il répond | 88,9 % | 89,0 % | |
| mot hors des faits | | 0,15 % | |
| requêtes par question / mal formées | | 4,13 / **0** | |
| mêmes requêtes que la politique (12 508) | | 12 341 | |

**Sur les 1 008 égalités du monde A** (questions dont la référence du monde A finit sur une égalité) : le pilote en répond 198 (**122
justes**, 76 fausses) et refuse 810 ; le modèle d'interaction monde B : 182 répondues (117 justes, 65 fausses). La politique du monde B en
départage 216 (125 justes, 66 fausses) ; sur ces 216, le pilote : 114 justes, 61 fausses, 41 refus.

Temps par question : 73,7 ms (processeur saturé par trois entraînements et une boucle fermée en même temps ; non comparable aux 11,4 ms
du prototype).

### 2.9 — Les tests sur le gel (06 h 45)

À 06 h 30, l'environnement vivant n'a plus `Monde.figer` ni `Environnement.neuf_par_id` (refonte par l'agent des tâches de recherche
avec les APIs D109–D116 : ids d'une version jetée rendus, lectures à travers une version). Mes tests tournent désormais sur le gel :
`test_sur_le_gel` relance le fichier dans un sous-processus avec `PILOTE_GEL=1` (le gel en tête de `sys.path`), pour ne pas changer ce
que voient les tests de `poc/reflexion/` dans la même session.

Note du coordinateur (06 h 20) : takalaya `main` 4a0d05f a `exits(n)` (D116), 4,3 µs par nœud au lieu de 15,1 µs en Python, pour
`Disponibles`. Sur le code, l'état du pilote ne passe pas par `Disponibles` (les candidats viennent du masque et des parties que
l'environnement donne) ; sur 2Wiki, `Disponibles` tourne sur l'ancien module (la bascule n'est pas faite) : `exits` est à brancher
après la bascule.

(suite au fil du travail)
