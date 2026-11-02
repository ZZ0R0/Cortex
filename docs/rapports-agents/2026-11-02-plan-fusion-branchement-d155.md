# PLAN-FUSION — le branchement des lectures de takalaya (D150, D155 à D159) dans le pilote à graphe et l'environnement, 2 novembre 2026, après-midi

Agent : Fable (Cortex, arbre de travail git `agent-a4bf098faaa7e4ff6`, fusionné dans `main` à la fin). Commande : brancher, dans l'ordre et chacun
avec un test d'équivalence et une mesure de coût, (1) la construction du calque de travail par `node_lines` + `names` + `short_texts` (D150,
D157) à la place de `ligne_de_noeud` nœud par nœud ; (2) le voisinage des faits de la version (D155 `version_neighbors` sur la `Takalaya`
chargée) dans `VoisinageTakalaya` / `EtatGrapheErreurs` ; (3) l'arête « même nom / même valeur » par `name_keys(version=)` + `name_key_of_text`
(D151, D156) ; (4) `branche()` par `fork_version` (D158) et les faits morts retirés par `version_dead_parts` à chaque `rembobiner` (D159) ;
(5) si le temps le permet, `code_trous._lire` sur `incoming_limit` (D153) et `form_place_values` (D154). Le module D155–D159
(`takalaya/code/target/dist/libtakalaya.so`, sha256 `e44438c9…`) n'est PAS installé dans le `.venv` : il est chargé par son chemin (`PYTHONPATH`
pour `import takalaya` ; `CORTEX_TAKALAYA_REFLEXION` pour la `Takalaya` de l'environnement, §1.0). Rien dans `takalaya/`, `CLAUDE.md`,
`poc/data/takalaya/` n'est touché.

## 0. Chiffres bruts

Machine à charge 12 à 28 (deux chaînes de mesures d'autres agents à côté) ; mes calculs à 4 processus au plus.

- **Équivalence du calque de travail** (voisinage Python nœud par nœud contre lectures par lots, lignes ET arêtes dans l'ordre, sur les états
  des trajectoires du round 2 rejouées ; harnais `scratchpad/branchement/equivalence_etats.py`) :
  - jeu v2, 12 tâches × ≤ 30 pas, modèle `pilote-code-v2graphe-c2-g04m` (traits `typee, graphe, controle, valeur_actuelle`) : **270 / 270 états
    identiques** (lignes, arêtes ordre compris, voisins) par la voie archive (module gelé 8792818 pour `env.m`, module D155–D159 importé) ET
    par la base chargée (`CORTEX_TAKALAYA_REFLEXION`) ; 110 lignes et 432 arêtes par état en médiane ;
  - jeu v3, 10 tâches de réparation × ≤ 30 pas, modèle `pilote-code-v3graphe-g04m` (traits `typee, graphe, erreurs`), base chargée, faits par
    `version_neighbors` : **124 / 162 identiques ; les 38 écarts sont tous un défaut de la voie Python** — après un second `lancer_tests` qui
    retrace la même erreur, `Journal.ecrire` rangeait une seconde fois le même fait hash-consé et `sous_faits` rendait `cadre#2 = cadre#1`,
    `locale#4..6 = locale#1..3` (§1.2) ; corrigé dans l'environnement vivant (commit `39a72a7`) ; avec la même correction appliquée au Journal du
    gel (le harnais la greffe) : **162 / 162 identiques** (lignes, arêtes, voisins, faits), 55 lignes, 187 arêtes et 17 faits par état en médiane ;
    7,4 lectures `version_neighbors` par tâche ;
  - sonde colonne par colonne avant le code : 79 états, 7 364 lectures, 0 écart sur type, calque, parties, appelants, parent, nom (§1.1).
- **Coût de la construction de l'état** (`etat_de`, une construction par état comme en boucle fermée, caches de la tâche persistants ; 270 états
  du jeu v2, base chargée) : Python médiane **1,905 ms**, moyenne 4,26, p90 12,0 ; takalaya par lots médiane **2,039 ms**, moyenne **3,66**, p90
  **9,18** — le pas chaud (rien de nouveau à lire) coûte +7 % (la couche de garde), le pas froid (des nœuds nouveaux : `lire` qui ouvre une
  fonction) −14 % en moyenne et −23 % au p90. Appels takalaya par tâche : 28,8 `node_lines` + 28,8 `names` + 28,8 `short_texts` + 13,4
  `neighbors_packed` (contre 6 à 10 appels Python PAR NŒUD avant). Cible « ≤ 6 ms le pas » : non tenue, et non tenable par l'état seul — au
  round 2 le pas se décompose en état 3,6 ms, réseau 6,0 ms, fenêtre + masque 1,3 ms (médianes, 8 ouvriers) : le réseau est le premier coût.
- **Le module D155–D159 à la place du gelé** (`CORTEX_TAKALAYA_REFLEXION`), 220 tâches de réparation du jeu v3 (une sur onze, les trois
  partages) préparées par chaque module : texte rendu du fichier muté, but préparé (cible, site, nom), fenêtre du premier pas, nombre
  d'éléments, nombre d'ids de la base — **220 / 220 identiques** sur les cinq colonnes (`scratchpad/branchement/texte_reparations.py`,
  `comparer_textes.py`) : le module lit les mêmes bases et refait les mêmes mondes modifiés.
- **Tests** : `-k "pilote or reflexion"` **96 verts + 12 sautés** avec le module gelé (91 + 11 au départ : 5 tests neufs, 1 sauté : D159
  impossible sans le module), **97 verts + 11 sautés** avec le module D155–D159 (`CORTEX_TAKALAYA_REFLEXION`).
- **Les 367 du jeu v2** (modèle du round 2, 2 ouvriers) : témoin (module gelé + Python) **317 / 367** ; branchement (module D155–D159 +
  lectures par lots) **317 / 367, même issue sur 367 / 367 tâches, mêmes actions sur les 29 539 pas** ; état médian 4,20 → 3,81 ms, moyen
  5,59 → 4,85 ms (A puis B, charge non égale : §3).

## 1. Ce qui est branché, pas par pas (un cas réel, l'ancien appel, le nouveau)

### 1.0 — Le module : deux voies, une variable

Ce que le pilote lit aujourd'hui vient de deux objets takalaya différents. **La `Takalaya` chargée** (`env.m`) est la base du monde, chargée en
mémoire par le module que l'environnement de la réflexion emploie : pour le jeu v2 c'est le module GELÉ `takalaya-8792818` (gel `43544ba`), pour
le jeu v3 `takalaya-b25387d` (gel `c62cd72`) — ni l'un ni l'autre n'a `node_lines`, `neighbors_packed`, `version_neighbors`. **L'archive**
(`Archive.open`, mmap) est la même base sauvée dans un fichier et ouverte par le module `takalaya` IMPORTÉ (celui du `.venv` : `0df8ab27`, D150–D154
depuis le 2 novembre à 08 h 49 ; ou celui que `PYTHONPATH` met devant) — elle n'a pas les faits de la version de la tâche (ids ≥ 2³¹).

Le branchement choisit la voie par `LecteurTakalaya.disponible(env)` (`poc/pilote/code_graphe.py`) : « chargée » si `env.m` a `node_lines` et
`neighbors_packed`, sinon « archive » si le module importé les a, sinon rien (le voisinage Python d'avant, `VoisinageEnvironnement`). Pour que
`env.m` soit le module D155–D159 sans l'installer, la variable d'environnement **`CORTEX_TAKALAYA_REFLEXION=<chemin du .so>`** remplace le module
gelé : `reflexion/module.py::charger` la lit (l'environnement vivant), et `code_gel.module_de_la_reflexion` la lit pour les gels (le `reflexion/module.py`
d'un gel ignore la variable ; `code_demonstrations.preparer` passe par lui). Le `.so` lit les mêmes bases : le format `.rkyv` n'a pas changé.

### 1.1 — Pas 1 : la ligne d'un nœud par lots (D150 + D157)

**Le cas.** Jeu v2, tâche `paramètre:poc/code_python/convention.py:valeur_en_texte`, premier pas (`lire #19818`, la fonction) : le calque de
travail a 97 lignes et 384 arêtes (médiane sur les états rejoués). Avant, pour chaque nœud de la base, `Etat._lire` appelait `env.est_calque`,
`env.type_de`, `env.nombre_d_appelants`, `env.fichier_de`, `env.nom_de`, `env.parties` (six appels Python, chacun un ou plusieurs appels takalaya),
puis `env.court` (une tranche du source), puis `EtatGraphe.role_structurel` → `monde.parent` (`structure_parent`) et `profondeur` (la chaîne des
`calque_parent` jusqu'au fichier). Maintenant `LecteurTakalaya.precharger(ids)` lit, pour tout le lot : `neighbors_packed(ids, None, None,
False)` (les arêtes sortantes : parties, `dans`), `node_lines(ids ∪ cibles ∪ parents, structure_roles, name_roles=[attribut:nom],
depth_type=fichier, incoming_roles=[appelle])`, `names(nœuds du nom)`, `short_texts(ids, width=60)` ; chaque nœud devient une `LigneLue` :
`("fonction", calque=True, parent=19815, rôle="corps", rang=…, profondeur=1, parties=7, appelants=3, nom="valeur_en_texte", court="def
valeur_en_texte(valeur) -> str:", fichier=19815, étendue=(19815, …))`. `EtatGraphe._lire` pose `(calque, type, appelants, fichier, nom, parties)`
dans `caches_du_pilote(env)["base"]` et le texte court dans `env._courts` — les deux caches que le code d'avant remplissait nœud par nœud —, puis
appelle `Etat._lire` inchangé.

**La correspondance colonne par colonne, vérifiée avant d'écrire le code** (sonde sur 79 états de 3 tâches, 7 364 lectures de nœud) : type,
calque, parties, appelants, parent / rôle / rang, nom : **0 écart** pour les nœuds que la version n'a pas touchés. Les écarts trouvés, chacun
traité : (a) la fonction cible de la tâche après l'écriture d'un paramètre — `parties` 6 → 7 et `court` changé : ce sont les nœuds de
`_sources_des_liens` et des étendues touchées, qui restent lus en Python (la règle du code d'avant) ; (b) `profondeur` d'un dossier (le drapeau
« ancrée sur un fichier » absent) : Python la compte 2, `node_lines` 1 → la chaîne Python quand le drapeau manque ; (c) `fichier` d'un nœud sans
étendue (une `variable` : Python remonte `calque_path`, `node_lines` rend 0) → `env.fichier_de` sans étendue ; (d) `nom` d'un nœud sans type (les
réservés `kind`, `réservé`) : Python rien, `node_lines` leur nom → le nom n'est pris que pour un calque ou un type nommable
(`Environnement.nom_de`). Et l'ordre des parties : `neighbors_packed` les rend par rôle, `parties_de` par position dans le texte → tri par le
début de l'étendue, comme `convention.parties_de` (trouvé par le test sur `LIMITE = 3` : `cible` avant `valeur`).

### 1.2 — Pas 2 : les faits de la version par `version_neighbors` (D155)

**Le cas.** Jeu v3, réparation ; après `lancer_tests`, la fenêtre montre `#2147483657 erreur_de_test tests/test_calc.py::test_tout : TypeError
« borne() missing 1 required positional argument »`. Avant : `EtatGrapheErreurs.ligne_de_fait` lisait `j.valeur(n, r)` pour `exception`, `message`,
`obtenu`, `attendu`, le nom (`test`) — chacun un `version_parts` —, et `env.parties(n)` → `parties_visibles` → `journal.partie` (`cible`, `site`)
puis `sous_faits` (les `cadre_d_erreur` et `valeur_locale` du calque dont la partie `erreur` est ce fait : un `version_parts` par fait du calque) :
3 à 30 appels par fait et par pas. Maintenant `VoisinageTakalaya.precharger_faits` lit `version_neighbors_packed(journal.v, faits, None, None,
True)` : les parties du fait (`cible → 2400`, `site → 2425`, `test → "tests/test_calc.py::test_tout"`…) ET ses entrantes (`2147483658 →erreur→`,
`2147483659 →erreur→`, `2147483660 →erreur→` : ses deux cadres et sa valeur locale), puis une seconde lecture pour les parties de ces cadres. Deux
appels par pas pour tous les faits nouveaux. Ce qu'il a fallu filtrer : la famille `stats` rend aussi les projections D44 (`erreur →erreur→ type
cadre_d_erreur`) — seules les arêtes de structure (famille 0) sont des parties — et une arête vue depuis ses deux bouts compte une fois.
Équivalence : `parties_de_fait(f) == env.parties_visibles(f)` et `valeur_de_fait(f, r) == journal.valeur(f, r)` (test), lignes et arêtes
identiques sur les états de réparation rejoués (§0).

### 1.3 — Pas 3 : « même nom » par la clé de takalaya (D151 + D156)

Avant (`VoisinageTakalaya.memes_noms` de F2-corrections) : deux partitions — `name_keys` sur l'archive pour les nœuds de la base, `cle_de_nom`
(une chaîne) pour les nœuds neufs et les faits —, donc une valeur locale `nom = 'a'` n'était jamais reliée au paramètre `a` par cette voie (le
voisinage Python, lui, les reliait). Maintenant, avec la base chargée : `name_keys(nœuds de la base et neufs, [attribut:nom, attribut:texte],
version=v_code)` (une lecture) et `Takalaya.name_key_of_text(cle_de_nom(fait))` pour les faits : UNE partition, celle du Python. Sans la base
chargée : la partition Python (`cle_de_nom` pour tout) — les deux voies rendent les mêmes paires par construction, le test le vérifie sur le petit
projet de P4 (la locale et le paramètre de même nom reliés).

### 1.4 — Pas 4 : la fourche d'un essai (D158) et les faits morts (D159)

**La fourche.** `branche(env, i)` ouvrait `open_version(attache, own_ids=True)` : une version vide, qui ne voyait rien de ce que la tâche avait
écrit, d'où la contrainte de `essais` (« la tâche doit être à sa racine, sans rien d'écrit »). Maintenant, quand `env.m` a `fork_version`
(`fourche_possible`) : `b.v_code = m.fork_version(env.v_code)` (les étapes gelées partagées, l'ouvert copié, une plage d'ids propre), les
`Etape` de la tâche copiées (`copier_etape`), la table des `$k` de l'exécuteur recopiée, le cadre racine de l'essai posé à `repere =
len(gelees)`. Cas du test : la tâche joue elle-même la correction juste (essai en cours, 2 écritures) et pose une note ; `essais(env,
[joueur_vide, joueur_lit_la_note])` → le premier essai, qui n'écrit rien, rend le texte corrigé, ses tests passent, il est gardé (`retenu 0`), le
second n'est pas joué ; `env.etape` passe de 0 à 1. Sans `fork_version` : le `ValueError` d'avant.

**Les faits morts.** `noter hypothèse $1 texte=False` (la note vise un littéral créé par l'essai en cours), puis `rembobiner` : `_oublier`
appelle `faits_morts()` → `version_dead_parts(journal.v, visibles)` → `{(note, rôle cible)}` dans `env.morts` ; `parties_visibles(note)` rend `[]`
(la note reste, sans sa cible) ; le `VoisinageTakalaya.parties_de_fait` du pilote applique le même filtre. Sans la lecture : `version_exists`
partie par partie. Un module d'avant D159 (le gelé) refuse d'écrire une note qui vise un `$k` (`noeud inexistant`) : `action_noter` rend
désormais « erreur : la cible $1 est un nœud de la version du code » au lieu de laisser l'exception traverser l'environnement.

## 2. Le coût du pas

**Ce qui est mesuré.** `etat_de(env, obs, …)` seul (la construction du calque de travail : lignes + arêtes), une fois par état, sur les 270
états de 12 tâches du jeu v2 rejouées le long des trajectoires du round 2, les caches de la tâche persistant d'un état au suivant comme en
boucle fermée ; même machine, même charge, les deux voies l'une après l'autre (`equivalence_etats.py cout python|takalaya v2 12 30`).

| | Python nœud par nœud | takalaya par lots | écart |
|---|---|---|---|
| médiane | 1,905 ms | 2,039 ms | +7 % |
| moyenne | 4,26 ms | 3,66 ms | −14 % |
| p90 | 12,0 ms | 9,18 ms | −23 % |

**Lecture.** La médiane est un pas CHAUD : rien de nouveau n'entre dans le calque (le pilote relit, écrit, rembobine sur les mêmes nœuds) et
les deux voies lisent leurs caches ; la voie par lots paie une couche de garde par nœud (le lecteur, les faits visibles, les parties à
retrier). La moyenne et le p90 sont les pas FROIDS : `lire #f` ouvre une fonction de 40 parties, chacune avec son parent, son calque, ses
appelants — Python fait alors 6 à 10 appels takalaya par nœud nouveau, la voie par lots 4 appels pour tous (28,8 `node_lines` par tâche de 20 à
30 pas). C'est là que le temps part, et c'est là que le gain est : −2,8 ms au p90. **La cible « ≤ 6 ms le pas » n'est pas tenue** : au round 2
(8 ouvriers, `coûts` des trajectoires), le pas médian est 11,5 ms = état 3,6 + réseau 6,0 + fenêtre et masque 1,3 + exécution 0,2 ; l'état par
lots en enlève au plus ~1 ms en moyenne, le réseau (le `g04m` en numpy sur 110 nœuds et 432 arêtes) reste le premier coût et n'est pas dans
cette commande. Le pas chaud pourrait regagner ses 7 % en gardant la ligne entière d'un nœud entre deux états (la `ligne` d'`Etat` l'est déjà ;
ce qui reste est la décision par nœud de la relire ou non) — non fait.

## 3. Les 367 tâches du jeu v2

Le modèle du round 2 (`pilote-code-v2graphe-c2-g04m.pt`, 0,495 M, traits `typee, graphe, controle, valeur_actuelle`) rejoué en boucle fermée sur
les 367 tâches (dev 173 + test 194) depuis l'arbre de travail, 2 ouvriers (deux empreintes de réparation tournaient à côté : la borne de 4
processus), `scratchpad/branchement/boucles_367.sh` :

| | round 2 (référence, 8 ouvriers, 11 h 49) | A — témoin : module gelé 8792818 + voisinage Python | B — module D155–D159 (`CORTEX_TAKALAYA_REFLEXION`) + voisinage takalaya par lots |
|---|---|---|---|
| réussies | 317 (dev 152, test 165) | **317** (152, 165) | **317** (152, 165) |
| même issue que le round 2, tâche pour tâche | — | 367 / 367 | **367 / 367** |
| mêmes actions, pas pour pas | — | 367 / 367 (29 539 pas) | **367 / 367 (29 539 pas)** |
| durée | 453 s | 1 373 s (13 h 57 → 14 h 20) | 1 234 s (14 h 20 → 14 h 41) |
| ms par pas, médiane : état / réseau / fenêtre+masque / total | 3,61 / 6,00 / 1,28 / 11,55 | 4,20 / 7,14 / 1,45 / 13,54 | **3,81 / 5,91 / 1,28 / 11,49** |
| ms par pas, moyenne : état / total | 4,97 / 13,17 | 5,59 / 15,26 | **4,85 / 13,09** |

**Lecture.** Le branchement ne change rien à ce que le réseau voit ni à ce qu'il décide : les 29 539 pas du round 2 sont rejoués action pour
action, avec le module D155–D159 à la place du gelé (la base est la même, les ids aussi) et les lignes lues par lots à la place des appels nœud
par nœud. Le coût : entre A et B, joués l'un après l'autre avec les mêmes 2 ouvriers, l'état passe de 4,20 à 3,81 ms en médiane (−9 %) et de
5,59 à 4,85 en moyenne (−13 %) ; mais le réseau, que le branchement ne touche pas, baisse aussi (7,14 → 5,91 ms) : la machine était moins
chargée pendant B — la part propre au branchement est celle de §2 (pas chaud +7 %, pas froid −14 % en moyenne, −23 % au p90), mesurée
l'une après l'autre sur les mêmes états. Fichiers : `poc/data/mesures/pilote.branchement-temoin-gele-python.boucle.dev-test.*`,
`pilote.branchement-d155-takalaya.boucle.dev-test.*` ; comparaison `scratchpad/branchement/comparer_367.py`.

## 4. Ce qui n'a pas été fait

- **Pas 5** (`code_trous._lire` sur `incoming_limit` D153, la copie non ancrée par `form_place_values` D154) : non fait, faute de temps.
- **La version liée** (D158) : la fourche est une copie ; un essai ne voit pas ce que la tâche écrit APRÈS la fourche (sans conséquence pour
  `essais`, qui joue les essais l'un après l'autre et jette ou garde).
- **Le pas chaud** : +7 % en médiane (§2), non regagné.
- **Les gels** (jeux v2 et v3) gardent leur environnement d'avant : la correction du Journal (un fait identique rangé deux fois), la fourche et
  les faits morts ne s'appliquent qu'à l'environnement vivant (`poc/reflexion/`) ; les boucles fermées sur les jeux gelés lisent le pilote du
  dépôt (`poc/pilote/`, non gelé) et donc le lecteur par lots.
- **L'installation du module** dans le `.venv` : non faite (interdite tant que les chaînes lisent les bases) ; tout passe par `PYTHONPATH` et
  `CORTEX_TAKALAYA_REFLEXION`. Sans le module : `node_lines` à trois `bytes` et sans `short_texts` (le `.venv` d'aujourd'hui, 0df8ab27), le lecteur
  s'en accommode (le texte court et le nombre d'appelants reviennent à l'environnement) ; sans `node_lines` du tout, le voisinage Python.
- La variable `CORTEX_VOISINAGE=takalaya` sur un environnement dont la base n'a pas les lectures écrit une archive de la base (160 Mo) par monde
  et par processus (effacée à la sortie) : utile pour une mesure, pas pour une boucle sur 367 mondes modifiés — le défaut ne l'emploie que si la
  base chargée a les lectures.

## 5. Ce qu'il faut à takalaya

- Rien n'a bloqué. Consigné : `version_neighbors(…, incoming=True)` rend, pour un fait, les projections comptées D44 (`erreur →erreur→ type
  cadre_d_erreur`, famille stats) mêlées aux parties : le lecteur filtre la famille structure ; un drapeau « parties seulement » éviterait de
  les construire.
- `node_lines` ne dit pas le fichier d'un nœud SANS étendue (une `variable`, un symbole : colonne fichier à 0) ni la profondeur d'un nœud hors
  de tout fichier (un dossier : non ancrée) : deux retours à Python par tâche, peu coûteux ; une colonne « calque fichier par `calque_path` »
  les supprimerait.
- `short_texts` égale `env.court` sur tous les nœuds à étendue des 270 + 162 états (strip, première ligne, 59 + « … ») ; pour un nœud sans
  étendue, `env.court` passe par `court_convention` (le gabarit) et `short_texts` rend le nom : le lecteur n'emploie `short_texts` qu'avec une
  étendue.

## 6. Journal

- 12 h 41 — mise en place de l'arbre de travail (liens `poc/data`, `takalaya`, `.venv` : sans ce dernier, `controles.lancer_pytest` cherche
  `<arbre>/.venv/bin/python` et 12 tests tombent) ; module D155–D159 copié dans le scratchpad, ses lectures vérifiées (`version_neighbors`,
  `name_key_of_text`, `fork_version`, `short_texts`… ; le `.venv` a D150–D154 : `node_lines` à trois `bytes`, `name_keys`, sans `short_texts`) ;
  référence des tests : 91 verts, 11 sautés.
- 12 h 55 — sonde colonne par colonne (`node_lines` sur l'archive de la base du jeu v2 contre `lu` / `role_structurel` / `profondeur`) : 79 états,
  7 364 lectures, les quatre classes d'écart de §1.1.
- 13 h 00 à 13 h 30 — `LecteurTakalaya`, `VoisinageTakalaya` réécrit, `EtatGraphe._lire` / `profondeur`, la variable du module, les faits par
  `version_neighbors`, `memes_noms`, la fourche et les faits morts ; 6 tests ; les deux écarts trouvés par les tests (l'ordre des parties, les
  entrantes comptées deux fois).
- 13 h 30 — essai de fumée de l'équivalence sur 4 tâches du jeu v2 : 84 états, lignes, arêtes (ordre compris) et voisins identiques 84 / 84 ; le
  pas chaud takalaya plus lent (1,95 contre 1,36 ms : `role_et_rang` par arête à chaque pas) → parent, parties, calque gardés par tâche.
- 13 h 32 — commit `3bb535b` ; suite `-k "pilote or reflexion"` avec le module gelé : 96 verts, 12 sautés.
- 13 h 33 à 13 h 45 — équivalence sur 12 tâches × 30 pas du jeu v2 par les deux voies : 270 / 270 ; sur 10 réparations du jeu v3 : 124 / 162,
  les 38 écarts lus (§1.2 : le Journal du gel range deux fois un fait identique) ; correction dans l'environnement vivant (`39a72a7`), le
  harnais la greffe sur le gel : 162 / 162 ; un défaut trouvé par le test des faits de P4 joué après celui des commits : l'archive de la base
  était retrouvée par `id(monde.m)`, un id renaissant pour un autre monde (`e4b4f6f`).
- 13 h 45 — le coût réel du pas (une construction par état) : Python 1,905 / 4,26 / 12,0 ms (médiane / moyenne / p90), takalaya 2,039 / 3,66 /
  9,18 ; suite avec le module D155–D159 : 97 verts, 11 sautés.
- 13 h 57 → 14 h 41 — les 367 : A témoin (317, 367 / 367 mêmes actions), B branchement (317, 367 / 367 mêmes actions, 29 539 pas) ; les deux
  empreintes de réparation (gelé / D155–D159, 220 tâches chacune) tournent depuis 13 h 44.

- 14 h 41 → 15 h 00 — les deux empreintes finies : 220 / 220 identiques ; rebase sur `origin/main` (trois commits de rapports et de PLAN,
  aucun conflit), suite 96 verts + 12 sautés, poussé.

## 7. Commits (dépôt Cortex, branche de l'arbre de travail rebasée sur `main`, poussés sur `main`)

- `bdec614` — pas 1 à 4 : `LecteurTakalaya`, `VoisinageTakalaya` réécrit, `EtatGraphe._lire` / `profondeur`, les faits par `version_neighbors`
  (`code_graphe_erreurs.py`), `memes_noms` par la clé de takalaya, `CORTEX_TAKALAYA_REFLEXION` (`reflexion/module.py`, `code_gel.module_de_la_reflexion`,
  `code_demonstrations.preparer`, `code_commits`), `branche()` par `fork_version`, `faits_morts` / `morts`, `noter` refusé proprement ;
  `tests/test_pilote_branchement.py` (6 tests).
- `30f081e` — le pas chaud allégé ; l'archive de la base accrochée au monde (un `id()` renaissant) ; ce rapport ouvert.
- `c455446` — `Journal.ecrire` ne range pas deux fois un fait identique.
- `74276ee`, `bd2c256` — ce rapport, `PLAN-FUSION.md` §5 ; le dernier commit : les empreintes 220 / 220 et ce §7.
- Données : `poc/data/mesures/pilote.branchement-{temoin-gele-python,d155-takalaya}.boucle.dev-test.{json,trajectoires.pkl}` ; harnais et
  journaux dans `scratchpad/branchement/` (`equivalence_etats.py`, `sonde_lignes.py`, `texte_reparations.py`, `comparer_367.py`, `boucles_367.sh`).
