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
