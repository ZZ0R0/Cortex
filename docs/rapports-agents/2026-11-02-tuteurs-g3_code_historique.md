# Tuteurs G3 — le code, tiré de l'historique des commits (2 novembre 2026, soir)

Groupe G3 de `docs/PLAN-TUTEUR.md` §7 : cas du code 11 (où modifier, depuis la demande), 12 (ce qui change avec quoi), 13 (les
transformations attestées d'une forme), 14 (la correction selon la signature d'erreur), 17 (l'API qui remplace une API), 40 (la
factorisation de doublons). Esprit demandé : logique. Code : `poc/tuteurs/g3_code_historique.py` (les tuteurs),
`poc/tuteurs/g3_code_historique_banc.py` et `poc/tuteurs/g3_code_historique_cortex.py` (comptes, exemples, mesures) ; tests
`poc/tests/test_tuteurs_g3_code_historique.py` (7 tests, verts). Mesures : `poc/data/mesures/tuteurs/code-{11,12,13,14,17,40}.json` ;
détails, tables et exemples : `poc/data/tuteurs/g3_code_historique/`.

## 0. Ce qui est mesuré, et le tableau

Rappel de ce qu'est un tuteur : à un pas du travail, une fonction rend une **liste fermée d'options**, chacune avec un score ; le réseau
choisira dans cette liste. On le juge sans réseau, sur des exemples tenus à part, par :
- la **couverture à k** : part des exemples où la bonne option est parmi les k premières (k = 1, 5, 20) ;
- la **taille de la liste** (médiane) ;
- un **témoin naïf** : la même liste rangée sans ce que sait le tuteur (l'ordre du fichier, l'ordre alphabétique, la fréquence globale) —
  l'écart tuteur − témoin est ce que le tuteur apporte.

Exemple de lecture, cas 11 : sur 2 397 fichiers de commits jamais vus, le tuteur met l'endroit changé en tête 66,0 fois sur 100 parmi
5 endroits possibles (médiane) ; ranger les mêmes endroits dans l'ordre du fichier le met en tête 33,7 fois sur 100.

| Cas | Jeu tenu à part | Exemples | Couv. 1 | Couv. 5 | Couv. 20 | Taille médiane | Témoin naïf (1 / 5 / 20) |
|---|---|---|---|---|---|---|---|
| 11 où modifier (unité dans le fichier, grain fin) | CommitPackFT dev + test | 2 397 | **66,0 %** | **96,2 %** | 100 % | 5 | ordre du fichier 33,7 / 89,6 / 99,9 ; a priori sans le message 58,8 / 94,1 / 100 |
| 11 — fichiers d'au moins 10 unités | idem | 229 | 44,1 % | 80,8 % | 100 % | 11 | ordre 21,4 / 54,6 / 99,6 ; a priori 34,1 / 69,0 / 100 |
| 11 — grain « portée » (mesure du pilote) | idem | 2 397 | 84,0 % | 99,8 % | 100 % | 2 | ordre 75,8 / 99,3 / 100 |
| 11 — unité dans le fichier, Cortex (grain fin) | 100 commits de Cortex | 331 | 29,0 % | 65,9 % | 96,7 % | 27 | ordre du fichier 7,9 / 31,4 / 85,5 |
| 11 — unité dans le fichier, Cortex (portée) | idem | 331 | 39,3 % | 80,4 % | 99,7 % | 14 | ordre 10,3 / 37,2 / 91,8 |
| 11 — fichier parmi les `.py` du dépôt | 100 commits de Cortex | 100 | 40,0 % | 59,0 % | 69,0 % | 80,5 | a priori 0 / 3 / 39 ; alphabétique 0 / 3 / 34 |
| 12 co-changements | 100 commits de Cortex | 362 | **43,4 %** | **66,3 %** | 76,5 % | 105 | a priori 7,5 / 40,3 / 42,0 ; alphabétique 0 / 6,6 / 41,2 |
| 12 — `.py` seulement | idem | 313 | 47,6 % | 63,6 % | 72,2 % | 85 | a priori 0 / 2,2 / 31,6 |
| 13 transformations d'une forme | CommitPackFT dev + test, paires | 3 731 | 25,2 % | 30,0 % | 34,1 % | 50 (plafond) | type seul 20,7 / 26,5 / 31,3 |
| 13 — changements de structure seulement | idem | 1 716 | 18,3 % | 25,9 % | 32,5 % | 50 | 12,8 / 19,0 / 26,7 |
| 14 correction selon l'erreur (réparations P4) | reflexion-v3 dev + test | 674 | **39,3 %** | **66,8 %** | **88,1 %** | 133 | ordre de la fonction 9,9 / 23,1 / 38,6 ; sorte seule 16,3 / 37,7 / 55,8 |
| 14 — côté commits (message qui nomme une exception) | CommitPackFT dev + test | 44 | 18,2 % | 29,5 % | 34,1 % | 50 | cas 13 sans l'exception 15,9 / 27,3 / 31,8 |
| 17 API qui remplace une API | CommitPackFT dev + test | 151 | 19,9 % | 23,8 % | 23,8 % | 1 (vide 41,7 %) | API les plus remplaçantes 1,3 / 9,9 / 20,5 |
| 17 — API d'avant vue au train | idem | 76 | 38,2 % | 43,4 % | 43,4 % | 4 | — |
| 40 factorisation (doublons fabriqués) | CommitPackFT, 123 fonctions inlinées | 123 | **93,5 %** | 95,1 % | 95,1 % | 1 | toute paire de fonctions 35,0 / 55,3 / 69,9 |
| 40 — factorisations réelles | CommitPackFT (11 train + 1 test) | 12 | 50 % | 50 % | 50 % | 1 | 75 / 92 / 100 (témoin favorisé, voir §6) |

Comparaison au pilote (rapport `2026-11-01-pilote-commits.md`, F2) : le pilote vise le **bon endroit** (une fonction ou une classe de
premier niveau que la référence touche, au grain « portée ») dans 80 à 90 % des fichiers, en visitant plusieurs endroits par fichier
(sous-tâches) ; sa **bonne fonction** est à 56 %. Le tuteur seul, sans réseau, met une portée touchée en tête dans 84,0 % des fichiers
de CommitPackFT et dans les 5 premières dans 99,8 % ; sur Cortex (331 fichiers, 14 portées par fichier en médiane) 39,3 % en tête et
80,4 % dans les 5 premières.

## 1. Cas 11 — où modifier, depuis la demande

**De quoi on parle.** Au premier pas d'un commit, le système a le message (« Change version number to '1.0.3' ») et le fichier d'avant.
Il doit choisir l'endroit à changer. Un **endroit** (une « unité ») est, au grain fin : une fonction ou méthode (la plus intérieure), le
corps propre d'une classe (hors méthodes), le bloc des imports, une instruction de module (par exemple l'appel `setup(...)`), plus
l'option `<nouveau>` pour une définition ajoutée hors de toute unité. Au grain « portée » (celui de la mesure du pilote) : les fonctions
et classes de premier niveau, le reste du fichier formant `<module>`. L'attendu est l'ensemble des unités que le commit a vraiment
changées (lignes d'avant supprimées ou remplacées, ou insertion à l'intérieur d'une unité) ; une option est juste si elle en fait partie.

**Le tuteur** (`TuteurOuModifier`). Pour chaque unité, un score additif de log-rapports de chances, chaque terme compté sur le train de
CommitPackFT (32 665 fichiers analysables, dépôts disjoints du dev et du test) :
- a priori par (sorte d'unité, taille) — une méthode longue change plus souvent qu'un import ;
- **nom** : un mot du message est le nom d'un nœud de l'unité (la lecture D151 `nodes_with_name` de takalaya ; ici faite sur `ast`),
  plus fort quand le mot est rare dans le fichier ;
- **morceau** : un mot du message n'est qu'un morceau d'un nom (`user` dans `get_user_name`) ;
- **littéral** : une valeur du message a la forme d'un littéral de l'unité (« 1.0.3 » et `'1.0.2'` ont la forme `9.9.9`) ;
- **historique** : le meilleur mot du message pour la sorte de l'unité (« test » fait toucher des fonctions `test_*`, « import » le
  bloc des imports), compté sur le train.

**Cas concret** (CommitPackFT dev, ligne 26758, commit `3073a03`, `setup.py`, le cas du rapport F2) : message « Change version number to
'1.0.3' » ; 3 unités. Liste rendue : `module:setup:5` 7,0 ; `<nouveau>` −0,84 ; `imports` −1,77. Attendu : `{module:setup:5}` → rang 1.
Le littéral `'1.0.2'` de `setup(..., version='1.0.2', ...)` a la forme de « 1.0.3 » et le mot `version` est le nom d'un argument nommé.

**Lecture.** Les fichiers de CommitPackFT sont petits (5 unités en médiane, 2 portées) : le témoin naïf a déjà 89,6 % à 5. Le message
apporte +7,2 points en tête sur l'a priori seul (66,0 contre 58,8) ; sur les fichiers d'au moins 10 unités, +10 points (44,1 contre
34,1) et +11,8 à 5. Les 5 premières contiennent TOUTES les unités touchées dans 88 % des fichiers (CommitPackFT). Sur Cortex, les tables
de CommitPackFT (messages anglais) servent quand même : 65,9 % à 5 contre 31,4 % pour l'ordre du fichier — l'essentiel vient du nom de
nœud et de l'a priori, pas des mots (le message est en français).

**Le fichier, sur Cortex** (`TuteurFichiersDeLaDemande`) : 100 commits tenus à part, options = les fichiers `.py` du dépôt au commit
parent (80 en médiane), comptes = commits antérieurs hors des 100. Score : chemin ou nom de fichier écrit dans le message (+8), morceaux du
nom de fichier dans le message, association mot → fichier de l'historique. 40 % en tête, 59 % à 5, 69 % à 20 ; les témoins sont à 0 en
tête. Cas concret (commit `9de0e41`, « Phase 5 : questions sans ambiguïté et avec sujet… ») : liste `poc/penser.py` 6,63 (nommé dans le
message), `poc/tests/test_jeux.py` 1,31, `poc/jeux/__init__.py`… ; attendu `poc/intellect/sans_modele.py`, `poc/jeux/generer.py`,
`poc/tests/test_sans_modele.py` → absent des 5 premiers. Aucun commit tenu à part n'écrit le chemin d'un fichier qu'il MODIFIE (les
chemins écrits sont ceux des fichiers ajoutés).

## 2. Cas 12 — ce qui change avec quoi

**De quoi on parle.** Pendant un commit, le système vient d'écrire dans le fichier A ; quels autres fichiers B doit-il aussi changer ?
Source : l'historique git de Cortex (581 commits). Exemples : les 100 commits tenus à part ; pour chaque fichier modifié A d'un commit, un
exemple dont l'attendu est l'ensemble des autres fichiers modifiés du commit. Comptes : seulement les commits **antérieurs** et hors des
100 (aucune fuite de l'avenir). CommitPackFT ne sert pas ici : un commit y touche un seul fichier.

**Le tuteur** (`TuteurCoChangements`) : P(B change | A change) comptée sur les paires de l'historique ; repli par dossiers
(P(dossier de B | dossier de A) × P(B | son dossier)) ; règle de nom source ↔ test (`x.py` ↔ `test_x.py`, +0,5) ; a priori.

**Cas concret** (commit `9de0e41`, A = `poc/intellect/sans_modele.py`, 53 candidats) : `poc/tests/test_sans_modele.py` 0,5 (règle de
nom), `CLAUDE.md` 0,0, `docs/SPEC-ARCHITECTURE.md`, `docs/PLAN-INTELLECT.md`, `docs/FONCTIONNEL.md`. Attendu : `poc/jeux/generer.py`,
`poc/tests/test_sans_modele.py` → juste au rang 1.

**Lecture.** 43,4 % en tête, 66,3 % à 5 parmi 105 fichiers ; la part moyenne des fichiers attendus présents dans les 5 premiers est
34,9 % (témoin a priori 11,3 %). Le témoin « fichiers les plus changés » profite de `CLAUDE.md` et des plans (40 % à 5) ; restreint aux
`.py`, il tombe à 2,2 % à 5 et le tuteur garde 63,6 %.

## 3. Cas 13 — les transformations attestées d'une forme

**De quoi on parle.** Le nœud à modifier est choisi (c'est le cas 11) ; quelle est sa forme d'après ? Exemple réel du train :
`self.assertEquals(…)` → `self.assertEqual(…)`. On extrait de chaque commit les **paires minimales** : on descend dans les deux arbres
(avant, après) tant qu'un seul enfant diffère ; la paire est le plus petit nœud qui change. La forme d'après s'écrit **relativement** à
celle d'avant : un sous-arbre recopié devient son chemin (`@.value`), un nom neuf devient `⟨nom⟩`, un littéral neuf `⟨lit:str⟩` (ces
feuilles sont le travail d'autres tuteurs). Exemple : `d[k]` → `d.get(k)` s'écrit `Call(func=Attribute(value=@.value,attr='get'),
args=[@.slice])`, applicable à tout accès indicé.

**Le tuteur** (`TuteurTransformations`) : les gabarits vus au train pour la forme d'avant exacte (noms en `_0`, `_1`), puis pour la
forme à un étage, puis pour le seul type du nœud ; un gabarit n'est offert que si les chemins qu'il cite existent dans le nœud.

**Cas concret** (CommitPackFT test, ligne 136, `accounts/urls.py`, « Fix webapp password reset link ») : avant
`from django.urls import path, re_path`, après `from django.urls import path`. Liste : `ImportFrom(module='django.urls',
names=[@.names#0],level=0)` 4,0 (vu sur cette forme exacte) ; `ImportFrom(module='setuptools',…)` 1,01 ; `ImportFrom(module=
'django.conf.urls',names=[@.names#1],…)` 1,01 ; … → rang 1. Autre (ligne 833) : avant `res.json`, après `res.json()` → `Call(func=@)`
au rang 2.

**Lecture.** 25,2 / 30,0 / 34,1 % (témoin type seul 20,7 / 26,5 / 31,3). 11 % des paires sont un littéral changé (toujours trouvé, sans
intérêt) ; 43 % sont des insertions ou suppressions d'instructions (13,3 % en tête : rarement répétées d'un dépôt à l'autre) ; sur les
changements de structure, 18,3 % en tête contre 12,8. Quand la forme d'avant exacte a été vue au train (73 % des paires), 32,7 % en tête.
La forme seule ne suffit pas : le gabarit juste est absent de la liste dans 63,5 % des paires.

## 4. Cas 14 — la correction selon la signature d'erreur

**De quoi on parle.** Un test est rouge après une modification de la fonction F. Les exemples viennent des réparations de P4
(`reflexion-v3`) : une mutation (six sortes : opérateur de comparaison, `and`/`or`, entier ± 1, argument nommé retiré, nom renvoyé
changé, condition niée) a cassé un test, dont on a la trace. Le **tuteur** rend les corrections concrètes de F (l'inverse de chaque
mutation sur chaque nœud de F : 133 en médiane, jusqu'à 2 786 quand il y a beaucoup d'appels × rangs × noms pour l'argument retiré). La
**signature d'erreur** lue dans la trace : type d'exception, forme du message (`missing … argument 'nom'`, `len() takes exactly one
argument`, `assert a == b`, `local variable 'x'`…), opérateur de l'assertion, lignes de la trace qui tombent dans F. Score = log P(sorte |
signature) + log P(cette candidate est la juste | ses traits), les traits étant : sur une ligne de la trace, nom = paramètre manquant
du message, appel = fonction nommée par le message, et un détail par sorte (dont **le nom mort** : un nom posé mais jamais lu dans F, la
trace logique d'un argument retiré ou d'un renvoi changé). Comptes : 1 662 réparations du train (le jeu partage par fichier : aucun
fichier commun entre train, dev et test). L'attendu est vérifié : la candidate juste est celle dont l'application rend l'arbre d'origine
(`ast.dump` identique) ; 14 des 674 exemples n'ont pas de candidate qui le rende (argument retiré qui n'est pas un nom lu de F).

**Cas concret** (dev, `poc/ingestion/regles/voisinage.py`, `autre_parente.parente`, mutation `==` → `!=` ligne 217) : AssertionError
« assert None == 'brother' », aucune ligne de F dans la trace. Liste (26 candidates) : basculer `!=` → `==` col. 15 −1,97 ; `or` →
`and` −2,77 ; basculer `==` col. 37 −3,49 ; nier le `if` −3,50 ; constante 1 → 0 −4,23. Attendu : le premier.

**Lecture.** 39,3 / 66,8 / 88,1 % contre 9,9 / 23,1 / 38,6 pour l'ordre de la fonction ; par sorte en tête : négation 62,9 %,
comparaison 54,3 %, booléen 50,0 %, constante 35,8 %, argument 26,0 %, renvoi 25,4 %. L'argument retiré reste le plus dur : la position
du paramètre manquant est dans la signature de la fonction appelée (non lue ici). **Côté commits** : 322 commits du train de
CommitPackFT nomment une exception dans le message (« Fix TypeError… ») ; ajouter l'exception à la forme (cas 13) donne 18,2 / 29,5 /
34,1 % sur les 44 paires du dev et du test contre 15,9 / 27,3 / 31,8 sans — trop peu d'exemples pour conclure.

## 5. Cas 17 — l'API qui remplace une API

**De quoi on parle.** Un appel doit changer d'API : `django.conf.urls.url(...)` → `django.urls.path(...)`. On compare les noms d'API des
paires minimales (tête de l'appel résolue par les imports du fichier : `np.array` → `numpy.array` ; méthode sur une valeur inconnue →
`·.append`). Le **tuteur** rend les API qui ont remplacé la même API au train (nom entier, puis dernier morceau).

**Cas concret** (CommitPackFT test, ligne 502, `zproject/legacy_urls.py`, « Migrate legacy urls to use modern django pattern ») : API
d'avant `django.conf.urls.url` ; liste : `django.urls.path` 2,78 ; `django.urls.re_path` 2,22 ; `django.conf.urls.path` 1,70 ;
`django.conf.urls.re_path` 1,20 ; `django.conf.urls.static` 1,10 → juste au rang 1.

**Lecture.** 151 changements d'API seulement dans le dev et le test (1 819 au train) ; la moitié des API d'avant n'a jamais été
remplacée au train (liste vide 41,7 %) ; quand elle l'a été, 38,2 % en tête. Les échecs sont surtout des fonctions du projet renommées
(non attestables) et des changements de méthode sur une valeur (`·.replace` → `·.rindex`).

## 6. Cas 40 — la factorisation de doublons

**De quoi on parle.** Deux blocs ont la même forme (mêmes instructions, seules les feuilles diffèrent) ; une fonction nouvelle les
remplacerait, les feuilles qui diffèrent devenant ses paramètres. Le **tuteur** (logique pure, aucune table) prend chaque fenêtre de 1 à 8
instructions consécutives, la réduit à sa forme où les références (`out`, `sys.stderr`, `self.x`) et les littéraux sont des trous
(les fonctions appelées restent écrites), groupe les fenêtres de même forme d'au moins 12 nœuds, et range les groupes par (membres − 1)
× nœuds − 6 × paramètres. Un paramètre = une suite de valeurs qui diffère entre les membres.

**Les données réelles manquent** : une vraie factorisation (fonction neuve appelée ≥ 2 fois à la place de ≥ 2 blocs retirés qui
ressemblent à son corps, rapport de difflib ≥ 0,5 sur les jetons — un critère indépendant de celui du tuteur) n'apparaît que 11 fois dans
le train de CommitPackFT et 1 fois dans le dev + test : 6 / 12 en tête. Le témoin « toute paire de fonctions » y fait 9 / 12, parce que
l'attendu est un morceau de diff (souvent toute une méthode) et qu'il suffit qu'une option en recouvre deux.

**Mesure de remplacement : des doublons fabriqués** (`fabriquer_doublons`) : dans les fichiers d'avant de CommitPackFT, une fonction de 2
à 8 instructions appelée au moins deux fois comme instruction est remplacée à chaque appel par son corps (paramètres substitués), et sa
définition est retirée ; l'attendu est la liste des copies. 123 exemples : 93,5 % en tête, liste de 1 groupe en médiane ; nombre de
paramètres juste 79 / 117 (quand les deux appels passaient la même valeur, le tuteur propose un paramètre de moins, ce qui est mieux).
**Réserve** : ces copies sont des clones exacts au sens du tuteur ; la mesure dit que le tuteur trouve ce qu'il cherche, pas qu'il
trouve ce que les programmeurs factorisent.

**Cas concret** (fabriqué, test du dépôt) : dans `main`, `print(a); out.write(a + "\n"); out.flush()` puis `print(b);
err.write(b + "\n"); err.flush()` → une option, les lignes 3–5 et 7–9, 2 paramètres (le texte, le flux).

## 7. Non fait

- Cas 11 et 12 sur d'autres dépôts que Cortex : CommitPackFT n'a qu'un fichier par commit ; il faudrait l'historique des 1 342 dépôts du
  dev et du test (clone) pour mesurer le choix du fichier et les co-changements hors de Cortex.
- Cas 14 : la position du paramètre manquant n'est pas lue dans la signature de la fonction appelée (gain attendu sur l'argument retiré,
  26 % en tête aujourd'hui) ; les 2 400 réparations sont toutes du dépôt Cortex.
- Cas 40 : aucune mesure honnête sur des factorisations réelles en nombre ; la donnée qui manque : un jeu de commits de refactorisation
  « extraire une fonction » (dépôts entiers, plusieurs fichiers), ou une famille `factoriser` dans `reflexion-v3` faite par inlining
  (comme ici) mais jouée en tâche, avec les tests du dépôt comme vérification.
- Aucun tuteur n'est branché au pilote (prévu après le banc).

## 8. À takalaya

- Cas 11 : `nodes_with_name(mot, within=fichier)` (D151) et `form_place_values` (D154) feraient en Rust ce qui est fait ici sur `ast` :
  les noms d'une unité et les littéraux d'une place ; il manque une lecture « unités d'un fichier » (fonctions, classes, instructions de
  module avec leur étendue) en un appel, et le **diff de deux versions en unités touchées** (`version_operations` → étendues touchées).
- Cas 12 : les commits comme faits (commit → fichier changé) dans un calque d'historique ; la lecture voulue est « fichiers co-changés
  avec A, comptés, avant la date D ».
- Cas 13 et 17 : la paire minimale avant → après d'un commit est exactement le premier `remplacer` d'une version ; une table « forme
  d'avant (`form_key`) → gabarits d'après comptés » serait un calque de transformations, consolidé la nuit.
- Cas 14 : la signature de la fonction appelée (rang du paramètre manquant) par `resolve_name` ; « nom mort » = un nom posé sans lecture
  dans la portée (degré entrant en lecture nul : `incoming_counts`, D153, par rôle).
- Cas 40 : `form_key` sur une **suite d'instructions sœurs** (aujourd'hui sur un composé) et l'index des formes par fenêtre.
