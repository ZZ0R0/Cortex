# Plan 3, deux points ouverts : le parent de structure (D135) et `renommer_calque` dans les commits (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Suite du rapport `2026-10-28-plan3-taches-de-recherche.md` (§2.5, §4 points 6 et 8). Code : takalaya (arbre `/home/zyx/Documents/takalaya-parent`,
branche `parent`, poussée sur `main`) ; Cortex `poc/reflexion/`, `poc/tests/test_reflexion_commits.py`. Générations et tests dans deux arbres
propres (`git worktree add --detach`, `poc/data` et `.venv` en liens) : `cortex-parent-propre` (la preuve du point 1 seul) et
`cortex-parent-v21` (les points 1 et 2). `poc/code_python/`, `poc/pilote/` et le module du `.venv` ne sont pas touchés.

## 1. Les chiffres bruts

- **takalaya D135** (`b25387d` sur `main`) : `structure_parent` rend aussi le parent du nom, de l'annotation de retour, des décorateurs d'une
  fonction et des bases d'une classe. `cargo test` 198 verts, 0 échec, 19 ignorés ; clippy 0 avec et sans `--features python` ;
  `test_takalaya.py` 16/16 (au premier passage, `test_gil_relache` a échoué à 0,3498 contre un seuil de 0,35, la charge de la machine
  étant à 330 ; vert aux deux passages suivants).
- **Sur la base de `poc/`** (instantané `ae2d2a5`, analyseur `28cf6cd`, 490 099 ids) : `structure_parent` rend un parent pour 369 448 ids
  avant, 374 467 après ; les **5 019** neufs sont tous des nœuds des fichiers (2 898 noms de définition, 1 988 annotations de retour, 115
  décorateurs, 18 bases) ; **0 parent changé**. Sur les 393 725 nœuds des fichiers (hors fichier, dossier, projet) : `structure_parent` seul
  (module `b25387d`) = `Monde.parent` d'avant (module `8792818` + le complément de Cortex), rôle compris, **0 différence**. Coût des
  393 725 appels par le pont : 0,22 s (0,25 s avant).
- **Le complément de Cortex retiré** (`poc/reflexion/monde.py` : `roles_de_calque` et la boucle sur les liens entrants `nom`, `retour`,
  `décorateur`, `base`) ; `reflexion/module.py` pointe sur `poc/data/reflexion/takalaya-b25387d/takalaya.so`.
- **`renommer_calque` dans la découpe des commits** : test `test_un_commit_qui_renomme_une_fonction` vert ; tests `-k reflexion` 22 verts
  (20 avant, plus les deux de `test_reflexion_commits.py`).
- **La preuve du retrait** : le jeu v2 entier rejoué dans un arbre propre (commit `0b78c45`, `poc/code_python` et `poc/reflexion` identiques
  à ceux du jeu v2 sauf `monde.py` et `module.py`), module `b25387d`, sans le complément : **1 926 trajectoires, 124 838 pas, 0 différence**
  avec le jeu v2 (chaque champ de chaque trajectoire et de chaque pas — action, retour, fenêtre, éléments, masque, gabarit et pointeurs,
  profondeur, verdict, issue — hors les durées `coût_µs`, `coût_tests_µs`, `secondes`, `mémoire`) ; mêmes mesures (124 836 pas dans le
  masque, faute 232 / 300, paramètre 733 / 735, le même commit écarté) ; 1 560 s sur 8 processus (les verdicts de pytest étaient en cache).
- **Le jeu v2.1** (`poc/data/jeux/reflexion-v2.1/`, le v2 n'est pas touché) : **1 927 trajectoires** (train 1 417, dev 240, test 270),
  124 930 pas, **124 928 dans le masque** (les 2 pas de la borne de la fenêtre du v2) ; commits **130 / 130** réussis, 0 écarté (v2 : 129,
  1 écarté) ; le commit neuf `commit:c744608:poc/tests/test_ecriture.py` (train) : 50 opérations, 3 sous-tâches, **92 pas, 92 dans le
  masque**, contrôle « rendu = texte d'après du commit, octet pour octet », pytest vert ; les 129 autres commits : identiques au v2 pas pour
  pas (15 410 pas) sauf `permis`, qui a la clé `renommer_calque` en plus (seule différence, vérifiée en la retirant ; vide sur 4 712 pas) ;
  les 1 797 trajectoires des autres familles sont celles du v2, octet pour octet. Partage : 0 fichier et 0 fonction en commun. Lecture pour
  le pilote : 21 sortes (`op:renommer_calque` en dernier), 1 pas de cette sorte, 0 pas dans le masque dont la sorte serait hors du masque des
  sortes.
- **Les autres familles ne changent pas avec le code du point 2** : un échantillon de 240 tâches (`--sans-commits --limite 240` : 105
  paramètre, 58 renommage, 43 faute, 28 remplacement, 6 nom mort), 17 024 pas, **0 différence** avec le v2.
- Tests : `-k reflexion` **22 verts** ; `-k "reflexion or pilote_code"` 23 verts, 6 sautés (ceux que `test_sur_le_gel` lance en
  sous-processus, comme avant).

## 2. Le journal du travail

### 2.1 — 11 h 00, l'état de départ

- takalaya `origin/main` à `51bc74f` (D133, D134) ; le module de la réflexion est `8792818` ; le jeu v2 a été fait avec lui et l'analyseur
  `28cf6cd` (aucun commit de `poc/code_python/` ni de `poc/reflexion/` depuis `43544ba`, l'arbre du jeu v2).
- Le défaut, sur le cas : dans `def f(x) -> int:`, le nom `f` et l'annotation `int` sont rangés dans le FICHIER (c'est la portée où Python
  les évalue), et la fonction `f` les vise par un lien compté `f →nom→ f`, `f →retour→ int` (écrit par `lier` dans `poc/code_python/`).
  D110 ne prenait pour parent qu'un composé qui a le nœud en partie, ou le calque où le nœud est rangé. Donc `structure_parent(int)` rendait
  rien, et `poc/reflexion/monde.py` complétait par une liste de noms de rôles écrite à la main.

### 2.2 — La décision : la correction est dans takalaya (D135)

Les deux voies, décrites par ce qu'elles changent :
- **(b) côté analyseur** : ranger le nom, l'annotation, les décorateurs et les bases dans le calque de la fonction. Conséquences : le
  rangement d'un nœud est la portée où `resolve_name` cherche son nom (takalaya D61, D65) ; Python évalue l'annotation `-> int`, les
  décorateurs et les bases dans la portée englobante — un paramètre `int` de `f` capterait l'annotation, `resolve_name("deco")` depuis
  `f` trouverait un nom local de `f`. La base change (tous les ids, le jeu v1, le jeu v2, les modèles du pilote entraînés dessus) pour
  corriger une lecture.
- **(a) dans takalaya** : `structure_parent` retient aussi un calque qui vise le nœud par un rôle de STRUCTURE. Le critère existe dans les
  données depuis D114 : un rôle de structure est la cible d'au moins une règle `accepte` ou `ordonné` (« `fonction` accepte `retour` ») ;
  un renvoi (`référence`, `appelle`, `hérite`) ne l'est d'aucune. takalaya ne connaît aucun de ces noms. La base ne change pas.

**Retenu : (a)**, consigné en `takalaya/SPECS-A-CADRER.md` D135, roadmap 11 pas 20. Le code : un point (c) dans `structure_parent_with`
(`code/src/version.rs`) — un lien compté vivant de la famille des liens, depuis un calque, dont le rôle général est un rôle de structure
(`schema::is_part_role(general_role(rôle))`). Le reste de D110 ne change pas (un candidat : le parent ; plusieurs : le plus intérieur par
l'étendue). Un type du schéma visé par la projection `calque →valeur→ tête` (D120) n'est ni composé ni calque : le point 0 de D110
l'écarte déjà (vérifié en retirant une garde que j'avais d'abord écrite : le test passe sans elle ; retirée).

**Le test T11.67** (`code/tests/reflexion.rs`) : `class A: …` / `@deco def f(x) -> int: return x` / `class C(A): …`, écrit comme
l'analyseur (noms, décorateur, annotation, base rangés dans le fichier) : `(nom f) → (f, nom)`, `(int) → (f, retour)`, `(deco) → (f,
décorateur#1)`, `(lecture A) → (C, base#1)`, `(nom C) → (C, nom)` ; `A` reste `(m.py, corps#1)` malgré `C →hérite→ A`, sans étendue pour
départager — vérifié : sans le critère « rôle de structure », ce cas rend rien et le test échoue ; à travers une version, un décorateur neuf
lié en `décorateur#2` a pour parent `f`, l'annotation déliée n'en a plus.

**La mesure sur la base réelle** (scripts `parents.py` et `tous.py` du dossier temporaire de la session, lancés dans l'arbre propre) : voir
§1. Les 5 019 (et non 4 992 comme au rapport précédent : la base a 490 099 ids au lieu de 490 042, l'analyseur a changé entre-temps).

### 2.3 — Le complément retiré, le module neuf (11 h 25)

- Module : `b25387d` construit (`cargo build --release --features python`) et copié dans `poc/data/reflexion/takalaya-b25387d/takalaya.so`
  (nouveau dossier ; `takalaya-8792818/` n'est pas touché).
- `Monde.parent` : `structure_parent` seul, avec le nom du rôle ; un fichier, un dossier, un projet n'ont toujours pas de parent ici (la vue
  ne monte pas au-dessus d'un fichier).
- Tests `-k reflexion` dans l'arbre propre : 20 verts.

### 2.4 — `renommer_calque` dans la découpe des commits (11 h 30)

Le commit écarté du jeu v2 : `commit:c744608:poc/tests/test_ecriture.py` (« KeyError: 'renommer_calque' ») — 50 opérations, dont un
`renommer_calque` : la fonction `test_noms_contenus_chaines_et_titres` devient `test_alias_de_sortie` (takalaya D123,
`code_python/differences.py` l. 345), et son corps est réécrit.

Ce qui est ajouté (`poc/reflexion/`) :
1. `taches.CLES_DE_PORTEE["renommer_calque"] = "calque"` : la portée d'un renommage est le calque renommé ; une fonction de premier niveau
   renommée est dans la sous-tâche de sa propre portée, avec ce que le commit réécrit dedans ;
2. `environnement.VERBES` reçoit `renommer_calque` (en dernier) ; le masque : `permis["renommer_calque"]` = les calques de la base de type
   fonction ou classe visibles, **seulement dans une tâche de commit** (comme `texte` : `textes_permis`) — dans les autres familles la clé
   n'existe pas, leurs masques ne changent pas ; `solveurs.dans_le_masque` le vérifie ;
3. `Environnement._noter` : le calque renommé est noté dans l'étape (`Etape.renommes`) ; son fichier est touché ; son étendue invalide les
   textes courts qui la contiennent ; `nom_de` et `chemin` montrent le nom neuf (`version_name`) — la vue « calque : #4609 fonction
   test_alias_de_sortie », le chemin `[poc › tests › test_ecriture.py › test_alias_de_sortie]` des nœuds qu'il contient.

Test `test_un_commit_qui_renomme_une_fonction` (`poc/tests/test_reflexion_commits.py`) : `ancien` → `nouveau` et `x + 1` → `x + 2` ; la
découpe range le `renommer_calque` dans la portée de `ancien` ; le solveur rend « fait », chaque pas dans le masque, le texte rendu est celui
d'après, une fenêtre après le renommage montre « fonction nouveau », la base garde « ancien ».

### 2.5 — Un incident (11 h 30)

La passe de preuve du point 1 était lancée dans `cortex-parent-propre` quand j'y ai recopié les fichiers du point 2 (`environnement.py`,
`solveurs.py`, `taches.py`) pour les tester. Le principal avait déjà importé `environnement` et `taches`, mais les ouvriers importent
`solveurs` après la bifurcation : la passe aurait mélangé les deux. Arrêtée (par son numéro de processus) 4 min après son lancement, avant
la première tâche ; l'arbre remis au point 1 seul (`git checkout` des trois fichiers), la sortie effacée, la passe relancée à 11 h 32. Le
point 2 se teste et se génère depuis dans un second arbre propre, `cortex-parent-v21`.

### 2.6 — La preuve du point 1 (11 h 32 → 12 h 05)

La passe : `cd poc && ./lancer.sh ../.venv/bin/python -m reflexion.jeu --sha ae2d2a5 --processus 8 --sortie
data/jeux/reflexion-v2-preuve-d135` dans `cortex-parent-propre` ; les fichiers lents mesurés sont les 5 attendus (la liste du v2) ; la
comparaison par un script du dossier temporaire de la session (`comparer.py` : les deux jeux lus par id de trajectoire, chaque champ
comparé). Résultat en §1. La sortie de la passe est effacée ensuite (elle est identique au v2).

### 2.7 — Le jeu v2.1 (11 h 33 → 12 h 05)

1. La famille commit régénérée dans `cortex-parent-v21` (points 1 et 2) : `reflexion.jeu --sha ae2d2a5 --processus 4 --familles commit
   --sortie data/reflexion/tmp/v21/commits` (165 s) : 130 tâches, 130 réussies.
2. Le commit neuf, lu : pas 0–2, lecture du fichier, de la fonction (`corps#42`), ouverture de la sous-tâche `modifier_portée #4609` ;
   pas 3, `<op> renommer_calque #4609 nom=test_alias_de_sortie </op>` → ok : la vue montre aussitôt « #4609 fonction test_alias_de_sortie »
   et les chemins `[… › test_alias_de_sortie]` (65 fenêtres ; 0 avec l'ancien nom après le renommage), mais le texte court de la fonction
   reste « def test_noms_contenus_chaines_et_titres(): » : c'est juste — `renommer_calque` change le nom de la portée, le texte change au pas
   56, quand le commit renomme l'occurrence (`<op> renommer $31 #4616 test_alias_de_sortie </op>`) ; la fenêtre montre `def
   test_alias_de_sortie` à partir du pas 60.
3. L'assemblage (script `assembler.py` du dossier temporaire de la session) : pour chaque côté, les lignes du v2 dans leur ordre, la famille
   commit remplacée à sa place par la régénérée ; `grammaire.json` de la régénération (10 verbes) ; `resume.json` recalculé sur toutes les
   lignes (`jeu.Mesures`) avec la provenance (familles reprises du v2, commit de la régénération).
4. L'échantillon des autres familles (§1) : pour que les lignes reprises du v2 soient bien celles que ce code écrirait.

## 3. Ce qui reste

- `déplacer` (takalaya D108, `code_python/differences.py`) n'est pas non plus dans `CLES_DE_PORTEE` ni dans le masque : aucun commit du jeu
  ne l'emploie aujourd'hui (0 écarté pour cette raison) ; un commit qui déplace une fonction serait écarté comme l'était `renommer_calque`.
- `version_links_typed` à la place de `Etape.liens` (rapport précédent §2.7) : toujours une décision de conception ouverte.
- Le pilote : `reflexion/lecture.py` lit le v2.1 par `exemples(split, RACINE_POC / "data/jeux/reflexion-v2.1")` (pas de constante neuve,
  pour ne rien changer aux importations du pilote).

## 4. Commits

- takalaya `b25387d` — D135, T11.67, roadmap 11 pas 20 (rebasé sur `main` `51bc74f`, poussé `parent:main`).
- Cortex `b74c463` — ce rapport, au début.
- Cortex `74c51bb` — le complément de `Monde.parent` retiré, `reflexion/module.py` sur `takalaya-b25387d`, PLAN-REFLEXION §11.6 et §11.9.
- Cortex `a730881` — `renommer_calque` dans la découpe et l'environnement, `test_reflexion_commits.py`, le jeu v2.1, PLAN-REFLEXION §11.8–11.9.
- Nettoyage : les sorties de la preuve et de la régénération effacées (`data/jeux/reflexion-v2-preuve-d135`, `data/reflexion/tmp/v21`) ;
  les arbres `cortex-parent-propre`, `cortex-parent-v21`, `takalaya-parent` retirés, la branche `parent` effacée, les dossiers de
  compilation effacés. Gardés : `poc/data/reflexion/takalaya-b25387d/takalaya.so` (le module de la réflexion), `takalaya-8792818/` (celui du
  jeu v2), `poc/data/jeux/reflexion-v2.1/`.
