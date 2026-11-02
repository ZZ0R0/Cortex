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

(à remplir : équivalences n / n, coût du pas avant / après, 367.)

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

(à remplir)

## 3. Les 367 tâches du jeu v2

(à remplir)

## 4. Ce qui n'a pas été fait

(à remplir)

## 5. Ce qu'il faut à takalaya

(à remplir)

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

## 7. Commits

(à remplir)
