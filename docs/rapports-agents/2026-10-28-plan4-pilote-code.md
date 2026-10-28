# Plan 4, le pilote sur le code (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Plan : `docs/PLAN-REFLEXION.md` §7 (plan 4), §9.6 (ce que le prototype apprend pour le plan 3), §10 (l'environnement) ; conception et
mesures reprises en §11 de ce document. Code : `poc/pilote/code_*.py` ; tests : `poc/tests/test_pilote_code.py` ; données :
`poc/data/jeux/pilote/code/` ; modèles `poc/data/modeles/pilote-code-*.pt` ; mesures `poc/data/mesures/pilote.code-*`. `poc/reflexion/`,
`poc/code_python/`, `takalaya/` non modifiés.

## 1. Les chiffres bruts

**Boucle fermée sur le code** (le pilote agit seul dans l'environnement gelé du jeu v1 ; le juge relance contrôle, compilation et pytest
à la racine sur le code que la version rend ; 224 tâches = dev 107 + test 117, tâches de base sans variante ; le solveur les réussit
toutes, 224 / 224) — pilote 2,2 M avec provenance (`data/modeles/pilote-code-2m.pt`) :

| | dev | test | ensemble |
|---|---|---|---|
| réussies | 103 / 107 | 112 / 117 | **215 / 224 (96,0 %)** |
| paramètre (N de 1 à 30) | 58 / 58 | 51 / 52 | 109 / 110 |
| renommage | 37 / 37 | 44 / 44 | 81 / 81 |
| remplacement (profondeur 2) | 8 / 12 | 17 / 21 | 25 / 33 |
| actions hors du masque de l'environnement | 0 | 0 | **0** |
| actions refusées par takalaya | 0 | 0 | 0 (avant la correction des attributs ordonnés : 7, toutes `opérateurs` écrit sans rang) |
| rendues « fait » mais fausses au juge | 2 | 0 | 2 |
| ses propres erreurs (une tâche où un de ses `lancer_tests` échoue) / réussies quand même | 7 / 3 | 8 / 3 | **15 / 6** |
| profondeur atteinte | 0 : 14, 1 : 81, 2 : 12 | 0 : 21, 1 : 75, 2 : 21 | |
| éléments de l'état (au plus) / jetons de la fenêtre (médiane, max) | 32 / 1 149, 1 817 | 31 / 1 085, 1 802 | ne grandit pas avec N |
| décisions par action (médiane, p95, max) | 3, 12, 48 | 3, 12, 36 | |

- **Par N** (paramètre, dev + test) : toutes réussies de N = 1 à N = 30 sauf une à N = 11 (2 / 3) ; **sur les tâches du train** (vues à
  l'imitation, 656 tâches de base) : 631 / 656, paramètre 316 / 320 avec N de 1 à 29 (1 : 44/45, 4 : 52/53, 6 : 25/27, toutes les autres
  justes : 2, 3, 5, 7 à 19, 22, 24, 25, 29), renommage 219 / 219, remplacement 96 / 117 ; ses propres erreurs : 44 tâches, 19 réussies
  quand même.
- **Reprise après une erreur injectée** (le solveur joue la variante à erreur jusqu'à l'échec de `lancer_tests` qui la révèle — la faute
  de frappe dans une sous-tâche, ou l'appelant oublié à la racine — puis le pilote reprend seul) : **103 / 104 corrigées** (dev 50 / 51,
  test 53 / 53) : appelant oublié 37 / 37, faute de frappe paramètre 33 / 33, renommage 18 / 18, remplacement 15 / 16 ; 0 hors masque.
- **Pas par tâche** (médiane, max) : paramètre 50, 278 (dev) ; renommage 16, 32 ; remplacement 61, 1 502 (le solveur : 44, 16, 43) — les
  remplacements ratés errent jusqu'à la borne de 1 500 pas (sous-tâches rouvertes, essais rembobinés) : 0 impasse au sens strict (le
  pilote finit toujours par rendre), mais 4 tâches touchent la borne.
- **Coût d'un pas** (dev, hors `lancer_tests`, processeur, un fil par ouvrier, machine chargée) : médiane 32,4 ms (p95 71 ms) ; **réseau
  70 %** (médiane 19,0 ms), état du pilote 18 % (5,4 ms), fenêtre et masque de l'environnement 10 % (2,4 ms), exécution takalaya 2 %
  (0,56 ms). Profil du réseau seul : encodeur 4,5 ms par pas, décodeur 2,9 ms par décision (4,9 décisions par pas) ; sur la carte, plus
  lent (10,4 et 3,7 ms : de petits appels, le lancement domine). La cible de 5 ms par pas n'est pas tenue : le levier est le nombre
  d'appels (un décodeur à cache, des pas de plusieurs tâches en lot), pas la taille.

**La courbe de taille** (même recette : 10 époques, lots de 128, mêmes démonstrations ; la boucle fermée sur les 224 tâches) :

| configuration | paramètres | imitation, dev forcé (actions justes) | boucle fermée réussies | paramètre / renommage / remplacement | ses erreurs / réussies quand même | réseau par pas (médiane) |
|---|---|---|---|---|---|---|
| 02m (d 48, 2+1 couches) | 406 416 | 99,88 % | 213 | 107 / 81 / 25 | 12 / 1 | 8,8 ms |
| 05m (d 64, 3+2) | 706 752 | 99,96 % | **215** | 110 / 81 / 24 | 9 / 0 | 15,2 ms |
| 2m (d 128, 4+2) | 2 226 176 | 99,95 % | **215** | 109 / 81 / 25 | 15 / 6 | 19,0 ms |
| 7m (d 256, 5+3) | 9 146 368 | 99,97 % | 214 | 109 / 81 / 24 | 10 / 0 | 46,4 ms |
| 17m (d 384, 8+4) | 27 062 016 | 99,97 % | 212 | 108 / 81 / 23 | 12 / 0 | 116,9 ms |

**La courbe est plate dès 0,4 M** (213 → 215 → 215 → 214 → 212) : la taille n'achète rien sur ces tâches ; la limite est ailleurs (la
recopie longue d'un `import_depuis`, la décision d'importer, les erreurs jamais vues en démonstration). Comme sur 2Wiki (§9.5), plus de
la moitié des paramètres des petits modèles sont les plongements des 4 000 jetons.

**Le jeu v2** (tâches de recherche ; 367 tâches de dev et de test ; pilote 2,2 M réentraîné sur v2) : **308 / 367** (solveur 330) —
paramètre 110/110, renommage 87/87, remplacement 29/33 (v1 : 25/33, grâce à `copier`), nom mort 40/40, faute 38/82 (solveur 45), ordre
4/15 (solveur 15) ; 0 action hors du masque (§2.17).

**2Wiki** (dev entier, 12 576 questions, avant la bascule V3 : ancien module, `2wiki-contextes.rkyv` d'avant, oracles d'avant) :
- **possessif** (règle de rendu) : à requêtes égales, phrases différentes de la référence **422 → 103** ; exact inchangé (8 365) ;
- **monde B des égalités**, pilote 1,9 M : **8 499 exacts (67,6 %)** contre 8 414 (66,9 %) pour le modèle d'interaction du monde B à 33,4 M
  et 8 521 pour la politique imitée ; refus injustifiés 82 (contre 176) ; égalités du monde A : 198 répondues, 122 justes.
- Après la bascule V3 (06 h 36) : les 12 508 démonstrations du dev du monde B reconverties sur la base V3 sont identiques une à une à
  celles d'avant (aucun id dedans) ; mesure sur V3 : §2.11.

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

### 2.10 — Deux trajectoires réelles du PILOTE (2,2 M avec provenance, boucle fermée, le pilote seul)

Chaque ligne : le numéro du pas, la profondeur entre crochets, l'action que le pilote a écrite par ses choix, et le retour de
l'environnement. Aucune action ne vient du solveur.

**1. À sous-tâches** — `paramètre:poc/code_python/convention.py:ecrire_op` (test, N = 2) : ajouter `strict` à `ecrire_op`, une sous-tâche
par appelant ; le juge : contrôle ok (2 appels justes), compilation ok (3 fichiers), pytest ok.

       1 [0] lire #20028
               → ok : fonction ecrire_op
       2 [0] <op> créer $1 nom dans=#20028 nom=strict contexte=paramètre </op>
               → ok : $1 = #490131
       3 [0] <op> créer $2 paramètre dans=#20028 nom:$1 nom=strict sorte=mot_clé_seul </op>
               → ok : $2 = #490137
       4 [0] <op> lier #20028 paramètre#2 $2 </op>
               → ok
       5 [0] essayer
               → ok : essai gardé (3 écritures) : étape 1
       6 [0] appelants #20028
               → ok : 2 appelants écrits comme faits à_faire
       7 [0] ouvrir_sous_tâche mettre_à_jour_appel #36249 nom=strict valeur=False
               → ok : sous-tâche:1 ouverte (profondeur 1)
       8 [1] lire #36249
               → ok : appel
       9 [1] <op> créer $3 littéral dans=#36239 texte=False sorte=bool </op>
               → ok : $3 = #490161
      10 [1] <op> créer $4 argument_nommé dans=#36239 valeur:$3 nom=strict </op>
               → ok : $4 = #490167
      11 [1] <op> créer $5 appel dans=#36239 fonction:#36246 argument#1:#36248 mot_clé#1:$4 résolution=interne </op>
               → ok : $5 = #490173
      12 [1] <op> remplacer #36249 $5 </op>
               → ok
      13 [1] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 2 fichiers
      14 [1] essayer
               → ok : essai gardé (4 écritures) : étape 2
      15 [1] rendre fait
               → ok : sous-tâche:1 rendue : fait
      16 [0] ouvrir_sous_tâche mettre_à_jour_appel #431500 nom=strict valeur=False
               → ok : sous-tâche:2 ouverte (profondeur 1)
      17 [1] lire #431500
               → ok : appel
      18 [1] <op> créer $6 littéral dans=#431421 texte=False sorte=bool </op>
               → ok : $6 = #490206
      19 [1] <op> créer $7 argument_nommé dans=#431421 valeur:$6 nom=strict </op>
               → ok : $7 = #490212
      20 [1] <op> créer $8 appel dans=#431421 fonction:#431481 argument#1:#431499 mot_clé#1:$7 résolution=interne </op>
               → ok : $8 = #490218
      21 [1] <op> remplacer #431500 $8 </op>
               → ok
      22 [1] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 3 fichiers
      23 [1] essayer
               → ok : essai gardé (4 écritures) : étape 3
      24 [1] rendre fait
               → ok : sous-tâche:2 rendue : fait
      25 [0] lancer_tests
               → ok : contrôle : ok — 2 appels justes ; compilation : ok — 3 fichiers ; pytest : ok — sauté 11
      26 [0] rendre fait
               → ok : tâche rendue : fait

**2. Où il corrige sa propre erreur** — `remplacement:poc/code_python/rendu.py:plages_permises` (test, N = 5, profondeur 2) : remplacer
les 5 appels de `plages_permises` (dans 3 fichiers) par son enveloppe. Dans la sous-tâche du fichier `modification.py`, le pilote ne fait
pas `chercher plages_permises in #40090` (l'import de l'enveloppe) et passe directement aux appels (pas 27) ; le contrôle de la sous-tâche
le lui dit (pas 40 : « n'est pas importé dans poc/code_python/modification.py »), il rend « échec » ; après les autres fichiers, le
contrôle de la racine le redit (pas 84 : « import manquant dans poc/code_python/modification.py ») ; il relit la fonction, ROUVRE la
sous-tâche de ce fichier (pas 86), fait cette fois `chercher`, écrit l'import (pas 90 à 93), refait les deux appels, et la racine passe
(pas 110 : contrôle 5 appels justes, compilation, pytest). Le juge : réussie.

      26 [0] ouvrir_sous_tâche remplacer_dans_fichier #40090 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:2 ouverte (profondeur 1)
      27 [1] appelants #49749 in #40090
               → ok : 2 appelants écrits comme faits à_faire (dans #40090)
      28 [1] ouvrir_sous_tâche remplacer_appel #40378 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:3 ouverte (profondeur 2)
      29 [2] lire #40378
               → ok : appel
      30 [2] <op> renommer $14 #40374 plages_permises_enveloppe </op>
               → ok : $14 = #490271
      31 [2] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 2 fichiers
      32 [2] essayer
               → ok : essai gardé (1 écritures) : étape 2
      33 [2] rendre fait
               → ok : sous-tâche:3 rendue : fait
      34 [1] ouvrir_sous_tâche remplacer_appel #42256 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:4 ouverte (profondeur 2)
      35 [2] lire #42256
               → ok : appel
      36 [2] <op> renommer $15 #42252 plages_permises_enveloppe </op>
               → ok : $15 = #490302
      37 [2] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 2 fichiers
      38 [2] essayer
               → ok : essai gardé (1 écritures) : étape 3
      39 [2] rendre fait
               → ok : sous-tâche:4 rendue : fait
      40 [1] lancer_tests
               → échec : contrôle : échec — 2 appels justes ; « plages_permises_enveloppe » n'est pas importé dans poc/code_python/modification.py ; compilation : ok —
      41 [1] rendre échec
               → ok : sous-tâche:2 rendue : échec
      42 [0] ouvrir_sous_tâche remplacer_dans_fichier #62945 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:5 ouverte (profondeur 1)
       …    (pas 43 à 83 : la sous-tâche du 2ᵉ fichier appelant, vers_v3.py, avec chercher et l'import — réussie)
      84 [0] lancer_tests
               → échec : contrôle : échec — import manquant dans poc/code_python/modification.py ; compilation : ok — 4 fichiers ; pytest : ok — réussi 4, sauté 19
      85 [0] lire #49749
               → ok : fonction plages_permises
      86 [0] ouvrir_sous_tâche remplacer_dans_fichier #40090 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:10 ouverte (profondeur 1)
      87 [1] chercher plages_permises in #40090
               → ok : #40188 nom_importé [poc › code_python › modification.py]
      88 [1] lire #40188
               → ok : nom_importé plages_permises
      89 [1] lire #40192
               → ok : import_depuis
      90 [1] <op> créer $25 nom dans=#40090 nom=plages_permises_enveloppe contexte=importation </op>
               → ok : $25 = #490619
      91 [1] <op> créer $26 nom_importé dans=#40090 nom:$25 nom=plages_permises_enveloppe lie=plages_permises_enveloppe module_résolu=code_python.rendu </op>
               → ok : $26 = #490625
      92 [1] <op> créer $27 import_depuis dans=#40090 importé#1:#40181 importé#2:#40184 importé#3:#40188 importé#4:#40191 importé#5:$26 module=code_python.rendu ni
               → ok : $27 = #490631
      93 [1] <op> remplacer #40192 $27 </op>
               → ok
      94 [1] essayer
               → ok : essai gardé (4 écritures) : étape 9
      95 [1] appelants #49749 in #40090
               → ok : 2 appelants écrits comme faits à_faire (dans #40090)
      96 [1] ouvrir_sous_tâche remplacer_appel #40378 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:11 ouverte (profondeur 2)
      97 [2] lire #40378
               → ok : appel
      98 [2] <op> renommer $28 #40377 plages_permises_enveloppe </op>
               → ok : $28 = #490653
      99 [2] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 4 fichiers
     100 [2] essayer
               → ok : essai gardé (1 écritures) : étape 10
     101 [2] rendre fait
               → ok : sous-tâche:11 rendue : fait
     102 [1] ouvrir_sous_tâche remplacer_appel #42256 ancien=plages_permises nouveau=plages_permises_enveloppe
               → ok : sous-tâche:12 ouverte (profondeur 2)
     103 [2] lire #42256
               → ok : appel
     104 [2] <op> renommer $29 #42255 plages_permises_enveloppe </op>
               → ok : $29 = #490679
     105 [2] lancer_tests
               → ok : contrôle : ok — 1 appels justes ; compilation : ok — 4 fichiers
     106 [2] essayer
               → ok : essai gardé (1 écritures) : étape 11
     107 [2] rendre fait
               → ok : sous-tâche:12 rendue : fait
     108 [1] lancer_tests
               → ok : contrôle : ok — 2 appels justes ; « plages_permises_enveloppe » importé ; compilation : ok — 4 fichiers
     109 [1] rendre fait
               → ok : sous-tâche:10 rendue : fait
     110 [0] lancer_tests
               → ok : contrôle : ok — 5 appels justes ; compilation : ok — 4 fichiers ; pytest : ok — réussi 4, sauté 19
     111 [0] rendre fait
               → ok : tâche rendue : fait

Une autre correction, du pilote 0,4 M (`remplacement:poc/jeux/supervision_paragraphe.py:est_une_forme_du_titre`, test) : même erreur (pas
d'import dans `entrainer_lecteur_paragraphe.py`), même correction après le retour de la racine « import manquant dans … » (pas 506 :
rouvrir la sous-tâche du fichier, `chercher`, l'import) — mais après 500 pas d'errance (sous-tâches rouvertes et rembobinées en boucle) ;
réussie au juge en 528 pas.

### 2.11 — La bascule V3 (06 h 36, par l'agent du plan 1)

Le `.venv` charge le V3 ; `2wiki-contextes.rkyv` et `2wiki-tout.rkyv` sont les bases V3 (ids décalés de +49 à +51), les anciennes
`*.avant-v3.rkyv`. Mes mesures 2Wiki du §2.7–2.8 ont tourné de bout en bout avant l'échange (ancien module, ancienne base, ancien oracle :
cohérentes entre elles). Démonstrations du monde B reconverties sur V3 (`data/jeux/pilote/mondeB/` ; les anciennes en
`mondeB.avant-v3/`) : dev **12 508 / 12 508 enregistrements identiques**, mêmes comptes de couverture. Le module V3 du `.venv` n'a pas
`exits` (compilé avant D116). Le modèle d'interaction réentraîné sur V3 : 67,0 % (la référence à jour).

Train reconverti : **167 073 / 167 073 enregistrements identiques**, mêmes comptes. Le modèle 1,9 M du monde B est donc exactement celui
qu'on aurait entraîné sur V3 ; remesuré sur la base V3 avec l'oracle V3 : **8 499 exacts (67,6 %)**, exact sur chemin 97,7 %, refus
2 941 / 82, précision 89,0 %, 0 action mal formée, mêmes requêtes 12 341 — les mêmes chiffres qu'avant la bascule ; 11,6 ms par question.

### 2.12 — L'environnement refondu et le jeu v2 (07 h 00 – 07 h 20)

L'environnement vivant est commité (`6e83eb7`, arbre propre) : il ne garde plus de table `Neuf` (les nœuds neufs sont lus dans la version,
`env.neufs` : nom → id ; ids propres d'une version, D112 : `$1 = #2164260865`). Mon adaptateur touchait cette table à 4 endroits :
`code_etat.neufs_par_nom` et `nom_du_neuf` rendent la même chose dans les deux environnements. Mode de test `PILOTE_GEL=vivant` (à la
main) : sur l'environnement refondu, les solveurs se lisent en choix et se réécrivent à l'identique (avec `copier`), toute suite de choix
est dans le masque, les scores en boucle sont ceux du lot ; les états du pilote sont identiques d'un monde neuf à l'autre (44 pas sur
44) ; la partie en boucle fermée d'un petit réseau réussit quand je la lance directement (juge : contrôle 4 appels justes, compilation),
mais échoue sous pytest dans ce mode — non élucidé ; les tests officiels restent ceux du gel.

Le chemin v2 (`--jeu v2` de `code_demonstrations` et `code_boucle`) : gel au commit que le résumé du jeu v2 donne, module takalaya de la
réflexion (`reflexion/module.py`), pour une faute ou un ordre la base modifiée et la tâche préparée par `recherche.py` (comme
`reflexion.jeu.jouer_sans_garde`) ; une tâche de recherche est réussie quand les vérifications passent ET que `issue_de` est vrai partout
(la fonction corrigée est la fautive, le texte redevient l'original, le nom mort retiré si et seulement s'il est mort).

### 2.13 — Les commits mesurés, et deux trous de la grammaire bouchés (07 h 30 – 08 h 00)

**Les commits en boucle fermée** (31 tâches du dev et du test, jamais vues à l'imitation) : **0 / 31 réussies**, 3 rendues « fait » à
tort ; médiane 110 pas. Ce que fait le pilote, lu (`commit:39998aa:poc/intellect/ancres.py`) : il ouvre une sous-tâche `modifier_portée`
en recopiant le message du commit, puis crée des `nom` dont la valeur est un morceau du message (« "Entités ») et relie des parties au
hasard ; le contrôle « le rendu diffère du texte d'après à l'octet 2769 » ne lui apprend rien. C'est attendu : le but d'un commit ne dit
pas le texte d'après.

Deux défauts en chemin :
- **`paquets_de_commits` ne retrouvait plus aucun commit** : il filtre par la taille lue dans `data/jeux/code/operations_git.jsonl`, que
  l'agent du rendu a réécrit à 06 h 45 dans un autre format ; les commits sont maintenant retrouvés par les ids des trajectoires du jeu
  (`commit:<sha>:<chemin>`) dans `modifications_git.jsonl`, et `paquets_git` lance `git show` depuis la racine du gel : un lien `.git`
  vers le vrai dépôt (lectures seules) est ajouté au gel.
- **6 actions mal formées** (hors du masque de l'environnement), toutes sur les commits : `chercher "Entités : fusion des noms propres…"
  in #2` → « action illisible » — une valeur à blancs dans une action dont les mots sont séparés par des blancs. Ma grammaire proposait
  toute valeur ; maintenant, pour `chercher`, les arguments d'une sous-tâche et les filtres de `membres`, seulement les valeurs sans blanc
  (et une clé n'est proposée que si elle a au moins une valeur). Sur les trois familles apprises, il n'y en avait aucune (valeurs du but :
  un mot). Commits remesurés après la correction : ci-dessous.

**Le trou des attributs ordonnés** (les 7 refus de takalaya du test, §1) : `opérateurs` d'une comparaison ne reçoit plus qu'une valeur en
liste (`["=="]`), et n'est proposé que s'il en existe une. Les mesures des §1 et §2.10 ont été faites avant ces deux corrections.

### 2.14 — Le module et l'analyseur des mesures ; un pas de l'environnement sans fin (08 h 30 – 09 h 20)

**Ce que mesurent toutes les boucles fermées du code** (consigne du coordinateur, 09 h 15) : l'environnement gelé au commit `9f51f22`
(`poc/reflexion/` et `poc/code_python/`, donc l'analyseur de ce commit), la base de l'instantané `ae2d2a5` (490 042 ids), et la copie du
module takalaya V3 faite dans le gel (`gel-9f51f22/takalaya.so`, sha256 `00470be109ae2b78…`, celui du jeu v1). Le module
`data/code_python/v3/takalaya.so` (passé à takalaya 5a54164 à 09 h) et l'environnement vivant ne sont pas lus : les mesures ne changent
pas sous elles. pytest tourne avec le Python du `.venv` (V3 depuis 06 h 36) ; ses verdicts viennent presque tous du cache de pytest
(textes identiques à ceux du solveur, verdicts d'avant la bascule) — l'agent des tâches de recherche a trouvé que la bascule faussait 30
verdicts de son premier jeu v2 ; pour mes mesures, seuls les textes nouveaux du pilote passent par un pytest neuf, base et version sous le
même module.

**Un pas sans fin** : sur un commit, un worker est resté 52 min dans un seul pas — `controles.compiler` → `compile()` du texte qu'un
commit raté du pilote a rendu (vu par py-spy) ; un appel C qui ne rend pas la main n'est interruptible ni par la borne de pas ni par un
signal. La boucle fermée tourne maintenant chaque tâche dans son propre processus, tué au délai (`--delai`, 900 s), comptée « temps ».
Incident de mon côté en arrêtant ce worker : mon `kill` a visé mon propre shell (sa ligne contenait le motif) ; rien d'autre n'a été
touché ; les arrêts se font désormais par pids listés à part.

### 2.15 — pytest isolé du `.venv`, toutes les boucles fermées refaites (09 h 30 – 10 h 10)

L'agent des tâches de recherche a trouvé (son rapport §2.8) que le `takalaya.so` du `.venv`, remplacé le 28 octobre à 05 h 10, fait
échouer 4 tests de l'instantané sur le code d'origine, alors que les lignes de base du cache de pytest (clé : les seuls textes) datent
d'avant. Vérifié chez moi : `tests/test_ingestion.py::test_evenements_negation_et_liens` sur l'instantané échoue avec le module actuel,
passe avec `takalaya.so.avant-v3`. Les verdicts de mes boucles fermées pour les textes neufs du pilote venaient d'un pytest lancé avec le
module actuel : un test cassé par l'environnement pouvait compter comme cassé par le pilote (sur le train, `ingerer_parallele` échouait
par ce seul test).

**Corrigé (adaptateur, `code_gel.isoler_pytest`)** : pytest lancé avec l'ancien module (copié dans
`data/jeux/pilote/code/module-des-tests/`, en tête du `PYTHONPATH` des sous-processus) et un cache à soi (`data/jeux/pilote/code/
cache_pytest/`), amorcé avec les 1 688 entrées écrites avant 05 h 10 (celles du jeu v1). **Toutes les boucles fermées refaites** : les
nombres sont **identiques** — courbe 213 / 215 / 215 / 214 / 212, 2,2 M 215 / 224 (paramètre 109/110, renommage 81/81, remplacement
25/33), reprise 103 / 104, train 631 / 656 ; seuls changent les refus de takalaya (2,2 M : 7 → 0, par la correction des attributs
ordonnés). Les échecs qui ne tenaient qu'à pytest sont de vraies erreurs du pilote (ex. `tableaux_du_lot` : un argument perdu à la
recopie d'un appel de 11 arguments, que le contrôle du mot-clé ne voit pas). Les mesures d'avant : `data/mesures/
pilote.code-*.boucle-pytest-du-venv.*`.

### 2.16 — Le jeu v2 (10 h 35 – 12 h 30)

Le jeu v2 (`data/jeux/reflexion-v2/`, écrit de 09 h 21 à 10 h 35 par le code du commit `43544ba`, module takalaya de la réflexion
`8792818`) : 1 927 tâches, dont les familles de recherche — faute injectée à trouver (300, le solveur en réussit 232), nom mort (118 / 118),
arguments échangés (42 / 42). Le jeu v2.1 (même contenu + le 130ᵉ commit, verbe `renommer_calque`) n'est pas employé : la seule
différence est un commit, et les commits sont hors de l'imitation ; v2.1 rejoue v2 sans différence (coordinateur).

Le rejeu des solveurs dans le gel `43544ba` (`--jeu v2`), et ce qu'il a fallu corriger chez moi :
1. `copier` dans la lecture des valeurs du jeu (la préparation s'arrêtait après les 26 min de la fabrique des fautes) ; la liste des
   tâches de recherche est maintenant gardée sur disque (`code-v2/taches_de_recherche.pkl` : 33 s au lieu de 1 588 s) ;
2. **les cibles pytest de chaque tâche reprises du jeu** : elles dépendent des durées des fichiers de test mesurées à la préparation
   (seuil de 15 s), qui varient avec la charge ; avec d'autres cibles, d'autres tests, d'autres retours, et le cache de pytest manqué
   (100 tâches en 12 min au lieu de 20 s) ;
3. les solveurs de recherche passent par `solveurs.solveur(famille)` (`KeyError: 'faute'` : 460 exceptions au premier rejeu) ;
4. **`copier` d'un attribut ordonné par son rang** (`<op> copier $1 #2242 opérateurs#1="<=" </op>` : la comparaison `x < LIMITE` écrite
   `x <= LIMITE`) : 4 318 pas des fautes hors de ma grammaire au deuxième rejeu.

Au deuxième rejeu : 107 583 pas, **4 trajectoires sur 1 797 différentes du jeu** (des fautes dont pytest rend d'autres comptes d'échecs,
« 6 sur 6 » au lieu de « 10 sur 10 » : des tests de l'instantané dont le résultat varie) ; exclus : 919 erreurs injectées, 4 318 copies
(corrigé, troisième rejeu en cours).

### 2.17 — Le pilote sur le jeu v2 (12 h 30 – 12 h 50)

Imitation : 72 231 pas d'entraînement, 18 200 de dev (familles paramètre, renommage, remplacement, faute, nom mort, ordre ; commits
exclus), 2,2 M, 10 époques de 23 à 40 s sur la carte ; dev forcé : **99,68 % d'actions justes** (v1 : 99,95 %). Boucle fermée sur les 367
tâches de dev et de test (gel `43544ba`, module de la réflexion `8792818`, pytest de l'environnement refondu avec son module figé), le
juge : contrôle, compilation, pytest à la racine ET, pour une tâche de recherche, ce qu'elle devait faire au code (`issue_de`) :

| famille | pilote 2,2 M | solveur (même tâche, même critère) |
|---|---|---|
| paramètre | **110 / 110** | 110 |
| renommage | **87 / 87** | 87 |
| remplacement | 29 / 33 | 33 |
| faute injectée à trouver | 38 / 82 | 45 |
| nom mort (garder ou retirer) | **40 / 40** | 40 |
| arguments échangés | 4 / 15 | 15 |
| **ensemble** | **308 / 367 (83,9 %)** | 330 (89,9 %) |

0 action hors du masque, 1 refusée par takalaya ; ses propres erreurs (un `lancer_tests` en échec) : 100 tâches, 41 réussies quand même
(la recherche essaie une correction, la voit échouer, rembobine et en essaie une autre : c'est le chemin normal d'une faute) ; état au
plus 31 éléments ; profondeur 2 atteinte dans 128 tâches. Pas (médiane) : faute 141 (dev) et 277 (test), ordre 33, nom mort 8 à 10.

**Le remplacement passe de 25 / 33 (v1) à 29 / 33** : `copier` fait d'un `import_depuis` de 7 noms un seul choix (« la copie avec une
partie de plus ») au lieu de 7 recopies ordonnées. **Les échecs de recherche** (lus contre le solveur) : sur la faute, 30 des 44 échecs du
pilote sont des tâches que le solveur rate aussi ; les 14 autres : une copie corrigée autrement (6), une recherche arrêtée trop tôt
(`rendre` au lieu d'un `membres` de plus). Sur l'ordre (42 tâches au jeu, ~30 à l'imitation) : le pilote rétablit les mauvais rangs
(`argument#2` au lieu de `argument#3`) ou rend avant d'avoir corrigé tous les appels.

**Critère corrigé après coup** : le premier résumé demandait toutes les valeurs de `issue_de` vraies ; pour un nom VIVANT, la bonne issue
est de le garder (« retiré » faux, « décision juste » vrai). `code_boucle.critere` ne regarde plus que « décision juste » pour le nom mort ;
le résumé est refait depuis les bilans gardés (`code_boucle.rejuger`) : nom mort 9 / 40 → 40 / 40.

**Une trajectoire de recherche du pilote** — `faute:poc/mesures/audit_banc.py:lire_jugements:132` (dev) : un test échoue ; le pilote lit
les fonctions appelées, examine la première par ses comparaisons et ses opérations, essaie de changer une comparaison (`in`), voit
l'échec, rembobine, rend « échec », essaie de changer un `-` en `+`, et le test passe ; le juge : la fonction corrigée est la fautive et
le texte redevient l'original.

       1 [0] lancer_tests
               → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_audit_banc::test_jugements_et_parts) ; compilation : ok — 0 fichier
       2 [0] appelés #425474
               → ok : 2 fonctions appelées écrites comme faits à_faire ; 1 appels sans cible connue
       3 [0] ouvrir_sous_tâche examiner_fonction #348727
               → ok : sous-tâche:1 ouverte (profondeur 1)
       4 [1] membres #348727 comparaison
               → ok : 1 comparaison écrits comme faits à_faire
       5 [1] membres #348727 opération_binaire opérateur=+
               → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=+)
       6 [1] membres #348727 opération_binaire opérateur=-
               → ok : 1 opération_binaire écrits comme faits à_faire (opérateur=-)
       7 [1] membres #348727 opération_booléenne
               → ok : 1 opération_booléenne écrits comme faits à_faire
       8 [1] membres #348727 littéral sorte=bool
               → ok : 0 littéral écrits comme faits à_faire (sorte=bool)
       9 [1] ouvrir_sous_tâche essayer_correction #348803
               → ok : sous-tâche:2 ouverte (profondeur 2)
      10 [2] <op> copier $1 #348803 opérateurs#1=in </op>
               → ok : $1 = #2164260865
      11 [2] <op> remplacer #348803 $1 </op>
               → ok
      12 [2] lancer_tests
               → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_audit_banc::test_jugements_et_parts) ; compilation : ok — 1 fichier
      13 [2] rembobiner
               → ok : essai jeté (2 écritures)
      14 [2] rendre échec
               → ok : sous-tâche:2 rendue : échec
      15 [1] ouvrir_sous_tâche essayer_correction #348794
               → ok : sous-tâche:3 ouverte (profondeur 2)
      16 [2] <op> copier $1 #348794 opérateur=+ </op>
               → ok : $1 = #2164260869
      17 [2] <op> remplacer #348794 $1 </op>
               → ok
      18 [2] lancer_tests
               → ok : contrôle : ok — les 1 tests qui échouaient passent ; aucun autre cassé ; compilation : ok — 1 fichiers
      19 [2] essayer
               → ok : essai gardé (2 écritures) : étape 1
      20 [2] rendre fait
               → ok : sous-tâche:3 rendue : fait
      21 [1] rendre fait
               → ok : sous-tâche:1 rendue : fait
      22 [0] lancer_tests
               → ok : contrôle : ok — les 1 tests qui échouaient passent ; aucun autre cassé ; compilation : ok — 1 fichiers ; pytest : ok — réussi
      23 [0] rendre fait
               → ok : tâche rendue : fait

## 3. Ce qui reste

1. **Le jeu v2** : fait (§2.17, 308 / 367). Reste : la famille « ordre » (4 / 15, trop peu d'exemples), la faute (38 contre 45 pour le
   solveur), le jeu v2.1 (un commit de plus, hors de l'imitation) ; la courbe de taille n'a été faite que sur v1.
2. **Corriger ses propres erreurs** : 6 / 15 (2,2 M) ; les erreurs non corrigées sont d'une sorte qu'aucune démonstration ne corrige (une
   recopie qui casse la syntaxe). Proposé : une imitation corrective (rejouer le solveur depuis les états où le pilote s'est trompé, après
   `rembobiner`), puis le renforcement avec le juge pour récompense.
3. **La recopie longue** (`import_depuis` de 7 noms et plus) : `copier` de l'environnement vivant en fait un choix ; à mesurer sur v2.
4. **La grammaire** : les attributs ordonnés (`opérateurs#1` : 7 refus de takalaya) ; le texte libre d'un nom neuf (aucune tâche fabriquée
   n'en demande ; les commits et la recherche en demanderont).
5. **Le coût d'un pas** : 32 ms (réseau 70 %) au lieu de < 5 ms ; un décodeur à cache, ou des pas de plusieurs tâches en lot.
6. **Les commits** : hors de l'imitation et de la mesure (la fenêtre ne dit pas le texte d'après).
7. **2Wiki** : `exits` (D116) pour `Disponibles` quand le module du `.venv` l'aura ; les démonstrations du monde A (`data/jeux/pilote/v2/`)
   sont d'avant la bascule (non refaites : le monde B les remplace ; à refaire si le monde A sert encore).
8. **Défaut de l'environnement vivant** (§2.6) : consigné pour l'agent des tâches de recherche.

## 4. Commits (dépôt Cortex)

c4b74d6 (pas 1 : gel, état, grammaire, démonstrations, réseau, imitation, boucle, 6 tests) · 2e14368 (copier / appelés / membres, borne
de parties, lien .venv, provenance ; possessif ; trait genre) · c96f235 (tests sur le gel, reprise, décisions forcées ; égalités) ·
e0530cb, a043214, 8ecd737, cd0e57a, c93fb82 (rapport, PLAN-REFLEXION §12) · 077b370 (neufs dans les deux environnements) · eaf11cd,
dab920f (chemin v2) · ccac955 (attributs ordonnés) · 531ac99, f9d3b59, 3ebf1ce, c0fe62b, 76d7636 (commits en boucle fermée, valeurs à
blanc, borne de temps, processus par tâche) · 17be926, fe7b7af (pytest isolé du .venv) · 3021f56, d17e506, ebdd2ab (rapport, §12.6) ·
0b78c45, 07142bb, 159ff5a, f686072, f792d51 (jeu v2 : copies, cibles du jeu, solveurs de recherche, rangs d'attribut) · 19ef38b (v2 en
boucle fermée, critère du nom mort, §12.6) · et le commit de ce rapport final.

**Note pour le coordinateur** : `docs/PLAN-REFLEXION.md` a deux sections « # 12 » — la mienne (« Plan 4, le pilote sur le code »,
commitée à 06 h 58, c93fb82) et, après elle, « Plan 2, réalisation » de l'agent du plan 2 ; je n'ai pas touché à la sienne. L'une des deux
est à renuméroter (13).
