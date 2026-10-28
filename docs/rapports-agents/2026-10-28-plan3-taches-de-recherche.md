# Plan 3, les tâches de recherche (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Plan : `docs/PLAN-REFLEXION.md` §11 (à écrire) ; suite de §10 (l'environnement) et du rapport
`2026-10-28-plan3-environnement-recursif.md`. Code : `poc/reflexion/` ; tests : `poc/tests/test_reflexion_*.py` ; données :
`poc/data/jeux/reflexion-v2/` (le jeu v1 `poc/data/jeux/reflexion/` n'est pas touché). Processeur seul. `takalaya/`, `poc/code_python/`,
`poc/pilote/` non modifiés.

## 1. Les chiffres bruts

(en cours)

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
