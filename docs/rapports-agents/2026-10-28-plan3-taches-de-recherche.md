# Plan 3, les tâches de recherche (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Plan : `docs/PLAN-REFLEXION.md` §11 (à écrire) ; suite de §10 (l'environnement) et du rapport
`2026-10-28-plan3-environnement-recursif.md`. Code : `poc/reflexion/` ; tests : `poc/tests/test_reflexion_*.py` ; données :
`poc/data/jeux/reflexion-v2/` (le jeu v1 `poc/data/jeux/reflexion/` n'est pas touché). Processeur seul. `takalaya/`, `poc/code_python/`,
`poc/pilote/` non modifiés.

## 1. Les chiffres bruts (jeu v2 final : `poc/data/jeux/reflexion-v2/`, instantané `poc/` à `ae2d2a5`)

Arbre propre au commit `43544ba` (analyseur `code_python/` à `28cf6cd`), base V3 de 490 099 ids ; module takalaya `main` `8792818`
(`poc/data/reflexion/takalaya-8792818/`) ; module des tests figé `4fafc2f49b3a` ; 78 min sur 8 processus, 1,79 Go au plus par ouvrier.

- **1 926 trajectoires, 124 838 pas** (train 1 416, dev 240, test 270) ; **0 fichier et 0 fonction en commun** entre train, dev et test.
- **Les trois familles de recherche** (le solveur ne connaît ni le site ni la correction) :
  - **faute** (un opérateur inversé dans une fonction de `poc/` qu'un test rapide voit ; le but nomme seulement le test cassé) :
    **232 / 300 réussies (77,3 %)** ; la fonction corrigée est la fautive dans 228, le texte redevient l'original dans 212 (16
    corrections « équivalentes » : une autre inversion fait aussi passer les tests). Par cran d'appel de la faute depuis le test :
    1 → 152 / 157, 2 → 69 / 111, 3 → 11 / 32 (les échecs : la faute est au-delà des bornes, 8 fonctions examinées et 25 inversions par
    fonction). Par tâche (médiane, p95, max) : pas 73 / 657 / 925 ; **impasses** (sous-tâches rendues en échec + rembobinages) 18 / 208 /
    294 ; rembobinages 9 / 100 / 143 ; fonctions examinées 3 / 8 / 8 ; inversions essayées 10 / 100 / 143 ; `lancer_tests` 12 / 101 /
    144 ; profondeur 2 ; fenêtre au plus 1 871 jetons. Le tri : 540 candidates, 300 gardées, 234 qu'aucun test rapide ne voit, 6 vues par
    un test qui n'atteint pas la fonction par le graphe d'appels.
  - **nom mort** : **118 / 118 décisions justes** (25 morts retirés, 60 lus, 30 appelés et 3 écrits ailleurs gardés) ; pas 8 / 37 / 63 ;
    lecteurs vérifiés 2 / 16 / 29 ; profondeur 1 ou 2 (un import vérifié par ses propres lecteurs).
  - **ordre des arguments** : **42 / 42** (les deux appels échangés trouvés par la lecture, le texte redevient l'original) ; pas 17 / 25 /
    49 ; appels vérifiés 3 / 7 / 19.
  - **« ajouter un paramètre quand des appelants passent par `**kwargs` »** : non faite — aucun appel de `poc/` résolu vers une fonction
    interne ne passe `**x` (PLAN-REFLEXION §11.2.4).
- **Les familles du §10, rejouées** : paramètre 733 / 735, renommage 403 / 403, remplacement 199 / 199, commits 129 / 129 (un écarté :
  l'opération `renommer_calque`, neuve dans `code_python/`, que la découpe des commits ne connaît pas) ; erreurs injectées corrigées
  456 / 457.
- **Le masque : 124 836 / 124 838 pas dans le masque (99,998 %)** — jeu v1 : 99,19 %, commits 96,77 % ; v2 : commits 15 408 / 15 410,
  toutes les autres familles 100 %. Les 2 pas restants sont la borne de la fenêtre (plus de nœuds neufs dans une opération que les VUS
  n'en montrent, §2.3).
- **La fenêtre** : médiane 1 038 jetons, p95 1 565, **max 1 886** (3 125 caractères).
- **Le coût d'un pas** (fenêtre + masque + action + faits, hors `lancer_tests`) : **médiane 1,50 ms, p95 2,92 ms, 99,3 % sous 5 ms**
  (109 438 / 110 252) ; fenêtre 52 %, masque 35 %, takalaya 3 %. `lancer_tests` : contrôle médiane 64 ms (il lance pytest pour une
  faute), compilation 15 ms.
- **Les APIs de takalaya adoptées** (§2.7) : versions à ids propres sans rechargement, nœuds neufs lus dans la version, `structure_parent`
  (0 différence sur 374 408 nœuds, 30,5 s → 0,7 s), `rewind_to`, `import_schema` ; **preuve : 234 + 176 trajectoires identiques**
  pas pour pas, avant et après les retraits.
- **Déterminisme** : une seconde passe des familles de recherche (200 trajectoires, 9 084 pas, autre répartition entre processus) :
  **0 différence** (§2.10).
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k reflexion` → **20 verts** (dont `test_reflexion_recherche.py` 6,
  `test_reflexion_masque.py` 4).

## 2. Le journal du travail

### 2.1 — 04 h 35, l'état de départ

- Tests `-k reflexion` : 9 verts en 5 s.
- Le jeu v1 (`reflexion/`, instantané `ae2d2a5`, 490 042 ids) : 73 659 pas, 73 062 dans le masque (99,19 %), 597 hors du masque.
- Le rapport des APIs takalaya (`2026-10-28-takalaya-apis-reflexion.md`) n'existe pas encore ; `origin/main` de takalaya est à `9006677`
  (D108, noms d'une version) : aucune des APIs consignées en §10.10 n'y est encore.

### 2.2 — Les 597 pas hors du masque du jeu v1, classés

Lu sur les trajectoires du jeu v1 (chaque pas porte `dans_le_masque` et la raison du non) :

| famille | sorte | nombre | ce qui se passe | cause |
|---|---|---|---|---|
| commit | `lire #n` | 511 | le commit délie un nœud (`délier #2439 corps#26 #2617`) puis le relie à un autre rang (`lier #2439 corps#27 #2617`) ; entre les deux, aucune vue ne montre #2617 : la vue de #2439 ne liste plus que ses parties liées | la fenêtre : un nœud délié par la version disparaît de toute vue |
| remplacement, paramètre, commit | `<op> créer` | 80 | l'opération recopie toutes les parties d'un nœud qui en a plus que la vue n'en montre (un `import_depuis` de 7 noms, un appel de 12 arguments, un dictionnaire de 20 clés) : « … 6 parties de plus » | la fenêtre : la vue coupe à 12 lignes |
| paramètre | `lancer_tests` | 3 | le solveur relance `lancer_tests` sans avoir rien modifié depuis le précédent (les deux tâches impossibles) | le solveur |
| commit | `<op> créer dans=#c` | 3 | la navigation vers la dernière partie de l'opération a fait sortir le calque `#c` des VUS | le solveur (l'ordre de la navigation) |

### 2.3 — Les corrections du masque (05 h 30)

1. **La ligne « déliés »** (`Environnement.delies`, `fenetre.vue`) : la vue d'un calque montre les parties de la base que la version a
   déliées et qui ne sont liées sous aucun rôle (« déliés : #2617 (corps#26) », 3 lignes au plus) ; la navigation (`aller_a`) lit le parent
   et le nœud délié devient pointable. Cause des 511 `lire` hors du masque.
2. **L'opération `copier`** (`Environnement.copier`, écrite par l'environnement, pas par `code_python/`) : `<op> copier $k #n [rôle:nœud]
   [+rôle#r:nœud] [-rôle#r] [clé=valeur] </op>` — un nœud neuf du type de n, dans le même calque, fait des parties et des attributs de n
   avec ces changements ; l'environnement l'écrit en `créer` complet pour l'exécuteur. Exemple réel : `<op> copier $5 #446043 mot_clé#1:$4
   </op>` au lieu de `<op> créer $5 appel dans=#445984 fonction:#446039 argument#1:#446040 argument#2:#446042 mot_clé#1:$4
   résolution=interne </op>` : un pointeur pour l'appel au lieu d'un par partie. Les solveurs paramètre et remplacement l'emploient pour
   l'appel neuf et l'import neuf ; le solveur des commits écrit en `copier` chaque `créer` suivi d'un `remplacer` du même nœud (la
   différence par rôle de rang avec `difflib`, vérifiée : l'extension redonne exactement les parties et attributs du `créer`, sinon le
   `créer` reste). Cause des 80 `créer`.
3. **Le solveur paramètre** ne relance plus `lancer_tests` quand rien n'a changé depuis l'échec ; **la navigation** rend visibles d'abord
   les nœuds de la base, puis les neufs, puis le calque, et recommence (3 tours) si une navigation en a fait sortir un.
4. **Les pointeurs** : un nœud neuf désigné par son nom (`lire $22`) reste `$22` dans le gabarit (c'est un nom de la liste `lire_neuf`,
   pas un élément) au lieu de ⟨?⟩ ; le nom de partie d'un calque neuf ne s'écrit plus `"$1 neuve"` (lu comme un pointeur) mais
   `"calque neuf 1"`.

**Mesuré** (instantané `ae2d2a5`, les 129 commits seuls) : **15 492 pas sur 15 494 dans le masque (99,99 %, avant 96,77 %)**, 129
réussis sur 129, 15 494 pas au lieu de 16 740 (la copie et la navigation plus courte). Essai de 150 tâches des autres familles : 7 196 / 7 196.
**Les 2 pas restants sont légitimes** (la borne de la fenêtre) : un appel neuf de 5 mots-clés neufs dont la navigation fait sortir l'un
des VUS, et la copie d'une liste à laquelle un commit ajoute 30 éléments neufs (`poc/tests/test_parente.py`, `CAS = [...]`) — plus de nœuds
neufs à désigner en une opération que les 12 VUS n'en montrent. Le remède serait une opération par élément (insérer un élément à la fois),
pas une fenêtre plus grande.

Les lectures ajoutées pour les tâches de recherche (même pas) :
- **`appelés #f`** : les fonctions que les appels de f désignent (liens `appelle`), en faits `à_faire`, dans l'ordre du premier appel ;
  une classe appelée compte par son `__init__` ; le retour dit combien d'appels de f n'ont pas de cible (méthode sur une valeur de type
  inconnu) ;
- **`membres #c type [clé=valeur]`** : les nœuds de ce type rangés dans le calque c (`version_calque_members`), filtrés par un attribut,
  en faits `à_faire` (« membres #2229 opération_binaire opérateur=- ») ;
- **`lecteurs #s`** voit aussi les imports (`nom_importé` relié à s par `importe`) : `lecteurs #mort` → la définition et `from pkg.a
  import mort` ;
- **`rendre`** prend quatre verdicts : `fait`, `échec`, `lu`, `non_lu` (une vérification de lecteur).

Tests : `tests/test_reflexion_masque.py` (4 verts : copier un appel, un opérateur, une partie retirée et insérée ; un nœud délié pointable ;
lecteurs, appelés, membres).

### 2.4 — Un incident : l'analyseur modifié en cours de travail (05 h 45)

Après le commit `e1d7a0f`, 3 tests de `test_reflexion_environnement.py` échouaient dans l'arbre de travail (« noeud inexistant » à la
deuxième opération d'une tâche). Cause : un autre agent a des modifications NON commitées dans `poc/code_python/` (`analyseur.py`,
`convention.py`, `differences.py`, `vers_v3.py`), que mes tests importent vivantes. Vérifié sur un arbre propre au commit
(`git worktree add --detach` dans le scratchpad, `poc/data` et `.venv` en liens) : 13 / 13 verts. Depuis, les tests et le jeu tournent
dans cet arbre propre, où `code_python` est celui d'un commit ; mes fichiers y sont recopiés avant chaque lancement. Le résumé du jeu note
le commit de l'arbre (`code de l'analyseur`) : son `git status` de `poc/code_python` y est vide.

Une faute de ma part : le commit `e1d7a0f` est parti alors que la commande des tests rendait ces 3 échecs (le `tail` a masqué le code de
sortie). Le code de ce commit est vert sur l'arbre propre ; depuis, je lis le résultat des tests avant de committer.

### 2.5 — Les APIs takalaya arrivées (`origin/main` `6d9d00b`), essayées sur mon module (06 h 00)

Mon module : takalaya cloné dans le scratchpad (aucune écriture dans `takalaya/`), `cargo build --release --features python` (23 s),
copié dans `poc/data/reflexion/takalaya-6d9d00b/takalaya.so`. Avec lui, les 18 tests de réflexion passent.

1. **`structure_parent(n)` (D110) à la place de `Monde.parent`** (l'index fichier par fichier, 24 s pour `poc/`) : comparés sur les
   374 408 nœuds des fichiers de `poc/` (base de 490 042 ids) : **5 225 différents**. 4 992 sont des parties d'un calque rangées dans le
   calque au-dessus, pour lesquelles `structure_parent` ne rend rien : le `nom` d'une fonction (3 790 : `def f` — le nom est rangé dans le
   fichier, la fonction le vise par `nom`), son annotation de retour (`retour` : 667 accès indicés, 323 littéraux, 172 opérations…), ses
   décorateurs (`décorateur#1`), les bases d'une classe (`base#1`). Les 206 autres : un fichier sous un dossier (`membre#1`), que l'index
   n'a pas (sans effet : l'environnement ne demande pas le parent d'un calque). **Non adopté** : la vue (« dans : ») et la navigation
   perdraient ces parents. Le cas à donner à l'agent takalaya : `def f(x) -> int:` — le parent de `int` est `(f, retour)`, celui du nom
   `f` est `(f, nom)` ; la règle de D110 (« le calque où n est rangé s'il le vise ») ne les voit pas, parce que ces nœuds sont rangés dans
   le fichier, pas dans `f`. L'API coûte 0,32 s pour les 374 408 nœuds (l'index : 24 s).
2. **`version_links_typed(v, n)` (D109) à la place de `Etape.liens`** (les parties d'un calque vues à travers la version) : comparées à
   chaque appel de `Environnement.parties` pendant les 18 tests (2 639 lectures d'un calque) : 1 279 ont les mêmes parties dans un autre
   ordre (l'ordre se recalcule), **359 ont d'autres parties** : après un `remplacer` dans une instruction (un appel neuf dans
   `total = double(x) + …`), takalaya montre au rang `corps#1` l'instruction reconstruite (D78 : l'arbre suit le texte, un id neuf) là
   où l'environnement montre l'instruction de la base (#2302) et, dans sa vue, « remplacé dans la version par ». **Non adopté** : les
   vues changeraient d'ids, les trajectoires ne seraient plus identiques. Adopter D78 dans la fenêtre est une décision de conception
   (la vue montrerait le nœud reconstruit), pas un remplacement de contournement.
3. `rewind_to` (D111), `import_schema` (D115) : pas employés. Le schéma de réflexion redéclaré à la place d'`import_schema` change le
   nombre d'ids alloués, donc tous les ids des nœuds neufs (`$1 = #490131`) : les trajectoires ne pourraient pas être identiques ;
   `rewind_to` ne sert pas tant que chaque sous-tâche garde son essai avant d'être rendue (la discipline du §10.2).

### 2.6 — L'essai des trois familles de recherche (06 h 15, instantané `ae2d2a5`, 16 fautes, module de `data/code_python/v3/`)

176 tâches, 4 752 pas, **4 752 dans le masque** ; 10 min 39 s sur 8 processus. Fautes : 13 / 16 trouvées (la fonction corrigée est la
fautive dans les 13 ; le texte redevient l'original dans 12 — une inversion ailleurs fait aussi passer les tests) ; médiane 73 pas,
17 impasses, 3 fonctions examinées, 9 inversions essayées ; les 3 échecs : la faute est au-delà des bornes (8 fonctions, 25 essais).
Noms morts : 117 / 118 décisions justes (mort 24 / 25, lu 60 / 60, appelé 30 / 30, écrit ailleurs 3 / 3). Ordre : 42 / 42. Fenêtre :
au plus 1 788 jetons. Partage : 0 fichier et 0 fonction en commun entre train, dev et test.

Un défaut trouvé : un essai d'inversion peut faire une boucle infinie (`while i < n` → `while i <= n`) ; pytest attendait 600 s. Les
essais et le tri des fautes ont maintenant un délai de 60 s (`controles.DELAI_DE_RECHERCHE`) : au-delà, rien n'a tourné, l'essai échoue.

### 2.7 — Les APIs de takalaya `main` `4a0d05f`, adoptées (06 h 30, demande du coordinateur)

Mon module : `poc/data/reflexion/takalaya-4a0d05f/takalaya.so` (clone de GitHub dans le scratchpad, `cargo build --release --features
python`, 33 s), chargé par `reflexion/module.py` (`charger()`). Le jeu v2 et les tests de réflexion l'emploient. **Conséquence pour les
autres** : l'environnement de `poc/reflexion/` demande désormais ce module ; un appelant qui lui passe celui de `data/code_python/v3/`
(03 h 56 : sans `own_ids`, `rewind_to`, `structure_parent`, `import_schema`) échoue — c'est le cas de `tests/test_pilote_code.py`, qui
joue l'environnement vivant avec ce module-là (le pilote sur le code emploie sinon son gel `9f51f22`).

Les contournements retirés de `poc/reflexion/`, chacun avec sa preuve :
1. **le rechargement de la base avant chaque tâche** (`Monde.figer`, `Monde.recharger`, `base.rkyv`) → les deux versions s'ouvrent avec
   `own_ids=True` (D112) ; les ouvriers jouent leurs tâches à la suite dans la base héritée du principal. Les ids des nœuds neufs sont
   ceux de la version (`$1 = #2147483649` au lieu de `#490131`) ;
2. **la table `Neuf`** (type, calque, parties, attributs, nom de chaque nœud créé) → les lectures de version : `version_head`,
   `version_calque_type`, `version_is_calque`, `version_calque_parent`, `version_parts`, `version_name`, `version_exists` ; un nœud neuf
   est un id de la plage de la version encore vivant ; les noms `$k` sont la table de l'exécuteur de `code_python`. Un écart d'ordre :
   `version_parts` rend les parties dans l'ordre des ids de rôle, la table les gardait dans l'ordre de l'opération ; la vue d'un nœud
   neuf les montre maintenant dans l'ordre canonique de `parties_de` (rôle, puis rang ; les attributs par nom) — la référence de la
   preuve a reçu le même ordre avant la passe ;
3. **`Monde.parent` et son index** (construit fichier par fichier, 30,5 s sur `poc/`) → `structure_parent` (D110), complété pour les
   parties qu'un calque vise depuis le calque au-dessus (le `nom` d'une fonction, `retour`, `décorateur#k`, `base#k` : un lien entrant
   de l'un de ces rôles). Prouvé sur les 374 408 nœuds de `poc/` : **0 différence avec l'ancien index, 0,7 s** ;
4. **la discipline « essai vide pour ouvrir ou rendre »** → `ouvrir_sous_tâche` garde l'essai en cours s'il n'est pas vide et note
   `version_step_count` ; `rendre échec` revient à cette étape (`rewind_to`, D111, D113), même si la sous-tâche a gardé des essais
   entre-temps ; `rendre fait` garde l'essai en cours. Le masque permet donc `rendre` et `ouvrir_sous_tâche` à tout pas (test
   `test_une_sous_tache_en_echec_revient_a_son_ouverture`) ;
5. **les rôles de `résultat_de_test` redéclarés** dans `schéma:réflexion` → `schéma:exécution` déclaré comme `code_python.executeurs`
   le fait et importé (`import_schema`, D115) ; le fait emploie ses rôles et son gabarit.

Ce qui reste, et pourquoi : **`Etape.liens`** (les liens qu'une étape a ajoutés ou retirés, pour la vue d'un calque). `version_links_typed`
(D109) rend, après un `remplacer` dans une instruction, l'instruction reconstruite par takalaya (D78, un id neuf) là où la vue montre
celle de la base avec « remplacé dans la version par » : 369 lectures sur 2 852 diffèrent pendant les tests. L'adopter changerait les
vues ; c'est une décision de conception, pas un contournement.

**La preuve des retraits** (06 h 45). Deux passes du jeu avec le même module `4a0d05f`, les mêmes arguments, dans deux arbres propres :
**X**, le code d'avant les retraits (`Neuf`, l'index des parents, la discipline de l'essai vide, la base rechargée avant chaque tâche,
les rôles redéclarés) avec les versions à ids propres et l'ordre canonique des parties d'un nœud neuf ; **F**, le code sans ces
contournements. Comparaison pas pour pas (`comparer.py` du scratchpad) de l'action, du retour, de la fenêtre, des éléments et de « dans le
masque » :
- échantillon des familles du §10 (`--limite 240` : 123 paramètre, 66 renommage, 33 remplacement, 12 commits) : **234 trajectoires,
  9 796 pas : actions, retours, éléments, verdicts identiques** ; la fenêtre diffère sur 2 pas d'une trajectoire (un commit) : un nœud neuf
  à attribut en liste s'affichait `opérateurs=['==']` (la valeur Python de la table) et s'affiche `opérateurs#1===`, la forme des nœuds de
  la base ;
- les trois familles de recherche (16 fautes, 118 noms, 42 ordres) : **176 trajectoires, 4 752 pas, 0 différence** ;
- le masque diffère sur 4 897 et 1 280 pas, par construction : `rendre` et `ouvrir_sous_tâche` sont permis à tout pas ;
- le coût médian d'un pas (fenêtre + masque + action + faits) : 3,2 ms (X) → 2,1 ms (F), p95 7,6 → 3,9 ms ; la passe : 649 → 554 s.

Deux défauts que le nouveau module a montrés (il vérifie les règles sur un lien écrit dans une version, D114) :
1. **l'enveloppe des remplacements** était créée avec `asynchrone=False`, un attribut sans règle dans `schéma:python` (aucune fonction de
   `poc/` n'est asynchrone) : l'ancien module l'acceptait sans rien dire, le nouveau refuse (les 33 remplacements de l'échantillon
   échouaient dans X comme dans F). Corrigé : l'attribut n'est écrit que si la grammaire l'accepte, et le masque vérifie les attributs de
   `créer_calque` ;
2. **le rejeu des commits par `code_python/differences.py`** (ligne 437, `créer_calque` écrit chaque attribut du calque neuf) est refusé
   de même pour 6 des 18 commits de l'échantillon (« le type #62 n'accepte pas le rôle #2334 ») : ces commits sont écartés de la tâche
   (`exclues` du résumé). Pas corrigé ici : `poc/code_python/` est à un autre agent.

### 2.8 — Le premier jeu v2 complet, et pourquoi il est refait (08 h 40)

Lancé à 06 h 52 (arbre propre au commit `6e83eb7` : analyseur de `975c194`, base de 490 048 ids ; module `b27fd17`), fini en 107 min :
1 915 trajectoires, 129 662 pas, **129 660 dans le masque** (les 2 pas légitimes du §2.3), fautes 203 / 300. Mais 14 paramètres, 14
renommages et 2 remplacements échouaient, tous sur le même petit groupe de tests (`test_ingestion::test_evenements_negation_et_liens`,
`test_ecriture::test_refus_comptes_par_motif`, `test_execution::test_lanceur_garde_les_choix_de_l_appelant`,
`test_sans_modele::test_generer_puis_repondre`), même quand la tâche ne renomme qu'une variable locale d'un test. **Cause** : le
`takalaya.so` du `.venv` a été remplacé à 05 h 10 par un autre chantier ; sur le code d'origine de l'instantané, ces 4 tests échouent
désormais (`TypeError` dans `ingestion/vers_takalaya.py`), alors que les lignes de base gardées en cache (empreinte des seuls textes)
dataient d'avant. Un test cassé par l'environnement comptait comme cassé par la tâche — et le tri des fautes pouvait garder une « faute »
que seul l'environnement faisait voir. Vérifié : avec l'ancien module (`takalaya.so.avant-v3`), les 4 tests passent sur l'instantané.

**Corrigé** (`controles.MODULE_DES_TESTS`) : pytest importe un module takalaya figé, copié une fois dans
`poc/data/reflexion/env/4fafc2f49b3a/takalaya.so` (le module 64 bits du 26 octobre, celui de l'instantané), mis en tête de `PYTHONPATH` ;
son empreinte entre dans la clé du cache. Le jeu v2 est refait avec ce correctif (tous les verdicts de pytest recalculés).

Une seconde correction, vue au relancement : avec le module figé, la mesure de durée trouvait `test_marcheur.py`, `test_lecteur.py`,
`test_pilote_modele.py` et `test_politique.py` sous 15 s (machine plus libre), alors que `test_marcheur.py` + `test_politique.py`
prennent 98 s sous la charge du jeu ; lancés par une tâche de recherche (délai de 60 s), ils auraient donné de faux échecs. Ces 5 fichiers
(ceux qui entraînent un réseau) ne sont jamais lancés, quelle que soit la durée mesurée (`taches.FICHIERS_LENTS`). Jeu v2 relancé à
08 h 55 (commit `d9471c8`, voir §4).

### 2.9 — Le module et l'analyseur du jeu v2, fixés (09 h 20)

`code_python/` a reçu trois commits d'un autre chantier pendant mes passes (`deeab83`, `d6b3fb9`, `28cf6cd` : rendus au plus près, analyse
déterministe, coupure des nœuds neufs trop larges) qui demandent takalaya D125, D126 et D131. Le module de la réflexion suit : construit
depuis takalaya `main` `8792818` (D131 la coupure, D132 l'ordre d'écriture d'une table) dans `poc/data/reflexion/takalaya-8792818/`.
Les deux passes du jeu lancées avec `b27fd17` puis `02e3c8d` ont été arrêtées. Le jeu v2 final : arbre propre au commit `43544ba`
(analyseur `28cf6cd`), module `8792818`, module des tests `4fafc2f49b3a`, lancé à 09 h 20. La preuve des retraits (§2.7) a été faite
avec `4a0d05f` et l'analyseur de `d8d6ced` : elle compare deux versions de MON code sur le même module et la même base ; elle ne dépend
pas du module ni de l'analyseur choisis ensuite.

### 2.10 — Le déterminisme (10 h 55)

Une seconde passe, dans le même arbre propre (commit `43544ba`, même module), des familles de recherche (`--familles faute,nom_mort,ordre
--fautes 40`, 6 processus au lieu de 8 : une autre répartition des tâches) : 200 trajectoires (les 40 premières fautes du tri, les 118
noms, les 42 ordres), 9 084 pas, comparées au jeu v2 pas pour pas : **0 trajectoire différente** (action, retour, fenêtre, éléments,
masque, verdict). Les familles du §10 ont été prouvées déterministes au plan 3 (§10.8) et rejouées identiques par la preuve des retraits.

## 3. Deux trajectoires de recherche réelles, en entier (jeu v2 final)

### 3.1 — Une faute trouvée au deuxième cran, après sept impasses (cinq sous-tâches rendues en échec, deux essais rembobinés)

`faute:poc/mesures/faits_dits.py:jugement_du_fait:94` (train). La faute : dans `jugement_du_fait`, `par_sans_titre is not None` est
devenu `par_sans_titre is None`. Le but nomme seulement le test cassé, `tests/test_faits_dits.py::test_repli_sans_titre`. Le solveur
lance les tests (pas 1), demande les fonctions que le test appelle (pas 2), examine `_fait` — une aide de `tests/`, rendue en échec sans
essai (pas 3–4) —, puis `score_ingestion` (l'inversion de `verdict == "non écrit"` échoue : rembobinée, pas 12–17), puis
`index_sans_titre` (rien à inverser), puis `jugement_du_fait` : la première comparaison inversée (`j is None`) échoue, la seconde fait
passer le test (pas 40–45). Profondeur entre crochets.

         1 [0] lancer_tests
                → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_faits_dits::test_repli_sans_titre) ; compilation : ok — 0 fichiers ; pytest : échec — 1 tests cassés (tests.test_faits_dits::test_repli_sans_titre #447955) ; réussi 13, échoué 1
         2 [0] appelés #447955
                → ok : 2 fonctions appelées écrites comme faits à_faire ; 0 appels sans cible connue
         3 [0] ouvrir_sous_tâche examiner_fonction #447672
                → ok : sous-tâche:1 ouverte (profondeur 1)
         4 [1] rendre échec
                → ok : sous-tâche:1 rendue : échec
         5 [0] appelés #447672
                → ok : 0 fonctions appelées écrites comme faits à_faire ; 0 appels sans cible connue
         6 [0] ouvrir_sous_tâche examiner_fonction #384831
                → ok : sous-tâche:2 ouverte (profondeur 1)
         7 [1] membres #384831 comparaison
                → ok : 1 comparaison écrits comme faits à_faire
         8 [1] membres #384831 opération_binaire opérateur=+
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=+)
         9 [1] membres #384831 opération_binaire opérateur=-
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=-)
        10 [1] membres #384831 opération_booléenne
                → ok : 0 opération_booléenne écrits comme faits à_faire
        11 [1] membres #384831 littéral sorte=bool
                → ok : 0 littéral écrits comme faits à_faire (sorte=bool)
        12 [1] ouvrir_sous_tâche essayer_correction #384907
                → ok : sous-tâche:3 ouverte (profondeur 2)
        13 [2] <op> copier $1 #384907 opérateurs#1="!=" </op>
                → ok : $1 = #2164260865
        14 [2] <op> remplacer #384907 $1 </op>
                → ok
        15 [2] lancer_tests
                → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_faits_dits::test_repli_sans_titre) ; compilation : ok — 1 fichiers
        16 [2] rembobiner
                → ok : essai jeté (2 écritures)
        17 [2] rendre échec
                → ok : sous-tâche:3 rendue : échec
        18 [1] rendre échec
                → ok : sous-tâche:2 rendue : échec
        19 [0] appelés #384831
                → ok : 4 fonctions appelées écrites comme faits à_faire ; 2 appels sans cible connue
        20 [0] ouvrir_sous_tâche examiner_fonction #384759
                → ok : sous-tâche:4 ouverte (profondeur 1)
        21 [1] membres #384759 comparaison
                → ok : 0 comparaison écrits comme faits à_faire
        22 [1] membres #384759 opération_binaire opérateur=+
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=+)
        23 [1] membres #384759 opération_binaire opérateur=-
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=-)
        24 [1] membres #384759 opération_booléenne
                → ok : 0 opération_booléenne écrits comme faits à_faire
        25 [1] membres #384759 littéral sorte=bool
                → ok : 0 littéral écrits comme faits à_faire (sorte=bool)
        26 [1] rendre échec
                → ok : sous-tâche:4 rendue : échec
        27 [0] appelés #384759
                → ok : 1 fonctions appelées écrites comme faits à_faire ; 3 appels sans cible connue
        28 [0] ouvrir_sous_tâche examiner_fonction #384701
                → ok : sous-tâche:5 ouverte (profondeur 1)
        29 [1] membres #384701 comparaison
                → ok : 2 comparaison écrits comme faits à_faire
        30 [1] membres #384701 opération_binaire opérateur=+
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=+)
        31 [1] membres #384701 opération_binaire opérateur=-
                → ok : 0 opération_binaire écrits comme faits à_faire (opérateur=-)
        32 [1] membres #384701 opération_booléenne
                → ok : 1 opération_booléenne écrits comme faits à_faire
        33 [1] membres #384701 littéral sorte=bool
                → ok : 0 littéral écrits comme faits à_faire (sorte=bool)
        34 [1] ouvrir_sous_tâche essayer_correction #384742
                → ok : sous-tâche:6 ouverte (profondeur 2)
        35 [2] <op> copier $2 #384742 opérateurs#1="is not" </op>
                → ok : $2 = #2164260869
        36 [2] <op> remplacer #384742 $2 </op>
                → ok
        37 [2] lancer_tests
                → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_faits_dits::test_repli_sans_titre) ; compilation : ok — 1 fichiers
        38 [2] rembobiner
                → ok : essai jeté (2 écritures)
        39 [2] rendre échec
                → ok : sous-tâche:6 rendue : échec
        40 [1] ouvrir_sous_tâche essayer_correction #384745
                → ok : sous-tâche:7 ouverte (profondeur 2)
        41 [2] <op> copier $3 #384745 opérateurs#1="is not" </op>
                → ok : $3 = #2164260873
        42 [2] <op> remplacer #384745 $3 </op>
                → ok
        43 [2] lancer_tests
                → ok : contrôle : ok — les 1 tests qui échouaient passent ; aucun autre cassé ; compilation : ok — 1 fichiers
        44 [2] essayer
                → ok : essai gardé (2 écritures) : étape 1
        45 [2] rendre fait
                → ok : sous-tâche:7 rendue : fait
        46 [1] rendre fait
                → ok : sous-tâche:5 rendue : fait
        47 [0] lancer_tests
                → ok : contrôle : ok — les 1 tests qui échouaient passent ; aucun autre cassé ; compilation : ok — 1 fichiers ; pytest : ok — réussi 14
        48 [0] rendre fait
                → ok : tâche rendue : fait
    FENÊTRE au pas 30 (1007 jetons)
    TÂCHE
      0 le test « tests/test_faits_dits.py::test_repli_sans_titre » échoue : trouver la fonction fautive (hors de tests/) et la corriger ; le test : #447955 foncti…
      1 chercher la faute dans #384701 fonction jugement_du_fait « def jugement_du_fait(fait: dict, jugements: dict[str, dict]… » [poc › mesures › faits_dits.py › …
    ÉTAT profondeur 1/3 · pas 1 dans la tâche, 29 en tout (bornes 80, 1500) · version du code 1, étape 0 · essai : vide, non testé
    À FAIRE 2 restants sur 2
      #384742 comparaison « j is None » [poc › mesures › faits_dits.py › jugement_du_fait] fichier #384373
      #384745 comparaison « par_sans_titre is None » [poc › mesures › faits_dits.py › jugement_du_fait] fichier #…
    NŒUD
    #384701 fonction jugement_du_fait « def jugement_du_fait(fait: dict, jugements: dict[str, dict]… » [poc › mes…
      attributs : asynchrone=False
      calque : #384373 fichier faits_dits.py
      rangs : paramètre#1–#3, corps#1–#4
      nom: #384704 nom jugement_du_fait « jugement_du_fait »
      paramètre#1: #384707 paramètre fait « fait: dict »
      paramètre#2: #384714 paramètre jugements « jugements: dict[str, dict] »
      paramètre#3: #384725 paramètre par_sans_titre « par_sans_titre: dict[str, dict] | None = None »
      retour: #384728 opération_binaire « dict | None »
      corps#1: #384731 instruction_expression « """Le jugement d'un fait : par sa clé complète, à défaut pa… »
      … 3 parties de plus
      appelé par : 3 sites
    RETOURS
      membres #384701 comparaison → ok : 2 comparaison écrits comme faits à_faire (pas 29)
    VUS #384759 fonction index_sans_titre « def index_sans_titre(jugements: d… ; #384907 comparaison « verdict == "non écrit" » ; #384831 fonction score_ingestion « def score_ingestion(faits: list[di… ; #447672 fonction _fait « def _fait(sujet, relation, objet, verdict, t…

### 3.2 — Un nom « écrit ailleurs » : retiré, contredit, rembobiné

`nom_mort:poc/cortex/execution.py:JEMALLOC` (train, vérité : écrit ailleurs). `JEMALLOC` n'a aucun lecteur que takalaya résolve (la seule
occurrence est son écriture) ; le solveur le retire (l'affectation déliée du fichier), et le contrôle trouve le nom encore écrit dans
`tests/test_execution.py` (`execution.JEMALLOC`, un accès d'attribut que l'analyseur ne relie pas au symbole) : il rembobine et rend la
tâche sans rien changer.

         1 [0] lecteurs #80871
                → ok : 1 occurrences écrites comme faits à_faire
         2 [0] ouvrir_sous_tâche vérifier_lecteur #80913 nom=JEMALLOC
                → ok : sous-tâche:1 ouverte (profondeur 1)
         3 [1] rendre non_lu
                → ok : sous-tâche:1 rendue : non_lu
         4 [0] lire #80871
                → ok : variable JEMALLOC
         5 [0] lire #80913
                → ok : nom JEMALLOC
         6 [0] lire #80917
                → ok : affectation
         7 [0] <op> délier #80868 corps#10 #80917 </op>
                → ok
         8 [0] lancer_tests
                → échec : contrôle : échec — « JEMALLOC » retiré mais encore écrit : poc/tests/test_execution.py l. 42 ; compilation : ok — 1 fichiers ; pytest : échec — 1 tests cassés (tests.test_execution::test_lanceur_pose_jemalloc_et_un_fil #446476) ; réussi 5, échoué 3
         9 [0] rembobiner
                → ok : essai jeté (1 écritures)
        10 [0] rendre fait
                → ok : tâche rendue : fait
    FENÊTRE au pas 9 (758 jetons)
    TÂCHE
      0 « JEMALLOC » ne serait lu nulle part : vérifier ses lecteurs ; s'il est mort, le retirer avec ses imports ; #80871 variable JEMALLOC « JEMALLOC » [poc › co…
    ÉTAT profondeur 0/3 · pas 7 dans la tâche, 8 en tout (bornes 80, 1500) · version du code 1, étape 0 · essai : 1 écritures
    À FAIRE 0 restants sur 1
    RENDU 1 sous-tâches : 0 faites, 0 échecs, 1 non_lu
      sous-tâche:1 : non_lu — ce site fait-il vivre « JEMALLOC » ? #80913 nom JEMALLOC « JEMALLOC » [poc › cortex…
    NŒUD
    #80917 affectation « JEMALLOC = "/usr/lib/x86_64-linux-gnu/libjemalloc.so.2" » [poc › cortex › execution.py]
      calque : #80868 fichier execution.py
      dans : #80868 fichier (corps#10)
      cible#1: #80913 nom JEMALLOC « JEMALLOC »
      valeur: #80916 littéral « "/usr/lib/x86_64-linux-gnu/libjemalloc.so.2" »
    RETOURS
      lire #80913 → ok : nom JEMALLOC (pas 5)
      lire #80917 → ok : affectation (pas 6)
      <op> délier #80868 corps#10 #80917 </op> → ok (pas 7)
      lancer_tests → échec : contrôle : échec — « JEMALLOC » retiré mais encore écrit : poc/tests/test_execution.py l. 42 ; compilation : ok — 1 fichiers ; pytest : échec — 1 tests cassés (tests.test_execution::test_lanceur…

Le cas voisin, `initialiser_ouvrier` (vérité : mort), va jusqu'au bout : vérifié, délié, contrôle et pytest verts, gardé (8 pas). Dans le
premier jeu v2 (environnement faussé, §2.8), le même retrait était rembobiné parce qu'un test cassé par le `.venv` était compté contre la
tâche.

## 4. Ce qui reste

1. **Le pilote** : l'entraîner sur ce jeu (imitation), puis renforcement (récompense : le dernier `lancer_tests` de la racine ; pour le
   nom mort, la décision juste). `reflexion/lecture.py` lit le v2 (`exemples(split, JEU_V2)`) ; les sortes neuves (`appelés`, `membres`,
   `op:copier`) sont en fin de `SORTES_DU_PILOTE`.
2. **Les fautes au-delà des bornes** (68 / 300, surtout aux crans 2 et 3) : une recherche moins aveugle (lire la trace d'une exception
   d'abord — déjà fait —, ordonner les essais par ce que la fonction calcule pour le test) ; et un délai de pytest qui ne dépende pas de la
   charge de la machine.
3. **Les corrections équivalentes** (16) : une inversion ailleurs que la faute fait passer les tests ; le contrôle d'un essai ne le voit
   pas (il ne lit que les tests). Une mesure de plus est possible (le texte d'origine), à ne pas montrer au solveur.
4. **`**kwargs`** : la famille demande des appelants fabriqués dans une base modifiée.
5. **La vérité du nom mort** compte les identifiants : un nom lu par son texte seul (un crochet de pytest, `pytest_configure`) est
   « mort » pour la fabrique ; les tests rapides ne lancent pas toujours ce qui le lirait.
6. **`renommer_calque`** dans la découpe des commits (`taches.CLES_DE_PORTEE`) : un commit écarté.
7. **Pour `code_python/` (autre agent)** : `differences.py` (`créer_calque`, ligne 437) refusé par D114 sur 6 commits avec le module
   `4a0d05f` (résolu depuis par « les attributs des calques acceptés par leur type », `0b93b0a` : 0 commit refusé dans le jeu final).
8. **Pour takalaya** : `structure_parent` ne voit pas les parties qu'un calque vise depuis le calque au-dessus (§2.5) ;
   `version_links_typed` montre les parents reconstruits par D78 (§2.7).
9. **Pour les autres appelants de `poc/reflexion/`** : l'environnement demande désormais un module avec `own_ids`, `rewind_to`,
   `structure_parent`, `import_schema` ; `tests/test_pilote_code.py` lui passe le module de `data/code_python/v3/` (à jour depuis 08 h 22).

## 5. Commits

- `e1d7a0f` — le masque : la ligne « déliés », `copier`, la navigation ; `appelés`, `membres`, verdicts `lu` / `non_lu` ; 4 tests.
- `d8d6ced` — les trois familles de recherche (`recherche.py`), la base modifiée, les contrôles par les tests cassés, la trace en faits ;
  PLAN-REFLEXION §11 (conception) ; 19 tests.
- `975c194` — les APIs de takalaya adoptées, les contournements retirés, la preuve ; 20 tests.
- `6e83eb7`, `6e6d41f`, `43544ba` — le module de la réflexion suit takalaya `main` (`b27fd17`, `02e3c8d`, `8792818`).
- `7694739` — pytest avec un module takalaya figé ; `d9471c8` — les 5 fichiers de test lents jamais lancés.
- le commit de ce rapport final et de PLAN-REFLEXION §11.7.
