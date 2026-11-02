# takalaya — les lectures du calque de travail demandées par F2 et F4 (D150 à D154), 2 novembre 2026, matin

Agent : Fable (takalaya). Commande : les quatre lectures que les agents F2 (`2026-11-02-plan-fusion-f2-commits.md` §8,
`2026-11-01-plan-fusion-f0-f2-propagation.md` §5) et F4 (`2026-11-02-plan-fusion-f4-copie-trous.md` §7) ont demandées à takalaya, plus la
cinquième : **D150** `node_lines(ids)` (tout ce que `code_graphe.py` reconstruit nœud par nœud, en un appel), **D151** l'arête « même nom /
même texte », **D152** `neighbors` filtré par un sous-arbre, **D153** la borne par nœud sur les arêtes entrantes, **D154** la valeur la plus
fréquente à chaque place d'une forme. Décisions dans `takalaya/SPECS-A-CADRER.md` partie 26 et `takalaya/roadmap/11-calques-imbriques.md`
pas 24. Le consommateur : `poc/pilote/code_graphe.py` (`EtatGraphe.ligne_de_noeud`, `VoisinageTakalaya`) et `poc/pilote/code_trous.py`
(`_lire`). Rien dans `poc/` ni `CLAUDE.md` n'est modifié ; **le module n'est PAS installé dans le `.venv`** (§4). Le format `.rkyv` ne change pas.

## 0. Chiffres bruts

- `cargo test` : **219 verts, 24 ignorés** (214 → 219 : T11.81 à T11.85 ; T11.86 ignoré, de performance) ; `cargo clippy` **0** avec et sans
  `--features python` (et `--all-targets`) ; `python3 tests/python/test_takalaya.py` **20/20** (19 → 20 : `test_lectures_calque`).
- Mesures (T11.86, release, `code-stdlib.rkyv` en lecture seule, 1 004 502 ids ; machine à charge 4 à 9 : deux agents calculaient à côté, les
  tours varient du simple au double d'une passe à l'autre — chaque chiffre est le meilleur de 5 tours, la fourchette donne les passes) :
  - **D150 `node_lines`** : 2 000 composés **1,67 ms** (836 ns par nœud ; 1,67 à 3,08 ms selon la passe) ; 2 000 fonctions **1,39 ms** (694 ns ;
    1,39 à 4,46 ms) ; depuis Python avec le module **dist** (LTO) : **1,15 ms** pour 2 000 composés. **Cible « < 1 ms » non tenue (× 1,2 à
    × 1,7).** `pack` 26 à 32 µs (143 572 octets pour 2 000 lignes). Le détail des lectures brutes pour 2 000 nœuds : `edges_out` 102 µs,
    `compound_count` 94 µs, `in_slices` 80 µs, `name` 58 µs, `span` 45 µs, `first_source` 38 µs, `in_degree` 8 µs, `exists` 4 µs (somme
    ~430 µs ; le reste est dans les mémos et la logique). Trois passes d'optimisation (mémo par rôle, `calque::parent` et `has_edge` sans
    allocation sur l'archive, tableaux indexés par id) : 2,04 → 1,67 ms, dans le bruit de la machine partagée.
  - **D151** : `same_name_edges` 500 × 500 composés **265 µs** (265 à 357 ; 1 764 arêtes ; cible < 2 ms tenue) ; `name_keys` de 2 000 : 660 à
    720 µs ; `nodes_with_name("version")` 359 nœuds en 6 µs, `("len")` 2 035 en 25 µs, `("self")` 55 004 en 1,5 ms ; filtré à une fonction :
    `version` 25 µs, `len` 71 µs, `self` 6,9 ms (30 ms avant le raccourci par les étendues de D152).
  - **D152** : 12 fonctions de `_asyncio.py`, sortantes + entrantes : 168 arêtes en 3,7 µs sans filtre, 120 arêtes en 6,5 µs dans le fichier ;
    le cas défavorable (2 000 fonctions filtrées par UN fichier : 80 000 bouts d'arêtes presque tous dehors) : 458 arêtes en **9,0 ms** (16,4
    à 19,1 ms avant le raccourci par les étendues ; ce qui reste est la remontée des notions, qui n'ont pas d'étendue).
  - **D153** : le natif `NoneType` (#9365, 10 540 entrantes) : 16 entrantes en **1,3 µs** (21 arêtes rendues avec les 5 sortantes) ;
    `incoming_counts` 210 ns ; sans borne 10 545 arêtes en 5,5 à 5,9 ms.
  - **D154** : `form_place_values`, 2 000 composés lus : **0,83 ms** (forme de 269 538 composés : `self × 196`, `_fields × 124`,
    `_field_types × 111`, `type × 34`, `errors × 34`) ; 1,9 à 2,1 ms (forme de 58 925 composés : `self × 1049`, `context × 171`,
    `other × 159`) ; l'index des formes de la stdlib 625 à 630 ms (D138, inchangé).
- Les bases existantes se lisent sans reconstruction par le module dist : `code-stdlib.rkyv` (les exemples du §1) et `2wiki-contextes.rkyv`
  (911 004 ids ; `neighbors`, `node_lines`, `names` répondent) ouvertes en lecture seule ; aucun fichier `.rkyv` n'a été écrit.

## 1. Les décisions et leur API Python

Les ids des exemples sont ceux de `code-stdlib.rkyv` : le fichier `stdlib/__phello__/__init__.py` est le calque **#9432**, sa fonction `main`
le calque **#9439**, le `nom` de définition `main` l'occurrence **#9441**, le `nom` `initialized` (la cible d'une affectation) **#9436**,
l'affectation **#9438**, la lecture de `main` dans l'appel **#9455**. Le schéma `schéma:python` est le calque #40 ; ses rôles s'obtiennent par
`a.calque_members(40, None)` filtrés par `a.members(a.vocabulary_id("rôle"))` (deux entrées s'appellent `fonction` : #74 le type, #140 le rôle,
D76). La requête de Cortex, construite une fois par processus : `structure = [rôles du schéma sans « attribut: », sans les renvois référence /
appelle / attribut_de / importe / hérite, sans rang]` (49), `attributs = [rôles « attribut:* »]` (47), `noms = [attribut:nom, attribut:texte]`,
`depth_type = le type fichier` (#72).

### D150 — `node_lines` : la ligne d'un nœud en un appel

**Ce que ça remplace.** `EtatGraphe.ligne_de_noeud` (`code_graphe.py`) assemble pour chaque nœud : `Etat.lu(n)` (`env.est_calque`, `env.type_de`,
`env.nombre_d_appelants`, `env.nom_de`, `env.parties`, `env.court` : six appels), puis `role_structurel(n)` (`VoisinageTakalaya.parent` : la
première arête entrante de structure, en Python sur la table de `neighbors_packed`) et `profondeur(n)` (récursive sur `voisinage.calque`).
`code_trous.py::_lire` relit `type_de` et les attributs nœud par nœud. Avec D150, tout cela est **une ligne de 14 entiers par nœud**, pour
2 000 nœuds en un appel.

**L'API.** `node_lines(nodes, structure_roles=None, attribute_roles=None, name_roles=None, depth_type=None, version=None) -> (lignes, attributs,
offsets)` : trois `bytes` `uint32` petit-boutiens. `numpy.frombuffer(lignes, dtype=numpy.uint32).reshape(-1, 14)`, colonnes dans l'ordre :
`id, type, drapeaux, parent, rôle, rang, profondeur, calque, parties, degré_entrant, nœud_du_nom, fichier, début, fin`. Drapeaux : 1 existe,
2 calque, 4 composé, 8 étendue, 16 profondeur ancrée (un ancêtre du type `depth_type` trouvé), 32 retiré (compte 0 dans une version).
`frombuffer(attributs).reshape(-1, 2)` : les paires (rôle, valeur) ; `frombuffer(offsets)` : N + 1, les attributs du nœud k sont les paires
`offsets[k]:offsets[k+1]`. Le **parent** d'un calque est son calque par le rôle `dans` ; celui d'une partie est le composé (ou le calque, par une
arête comptée comme `corps#2`) dont elle est la partie par un rôle de `structure_roles` — le **rôle** rendu est le général (`argument` pour
`argument#2`), le **rang** le numéro. La **profondeur** se compte depuis le plus proche ancêtre du type `depth_type` (0 pour le fichier, 1 pour ce
qu'il range, 2 sous une fonction du fichier : la règle de `EtatGraphe.profondeur`). Le **nombre de parties** suit `convention.parties_de` : les
arêtes sortantes de compte positif dont le rôle est dans `structure_roles` et dont la cible n'est pas un type de schéma (la projection D44
`nom →cible#1→ affectation` n'est pas une partie). Le **degré entrant** est la longueur de la table entrante (toutes familles), sans la
parcourir : pour une fonction, `nombre_d_appelants` se lit dans `incoming_counts(…, families=[stats])` ou dans ce degré. Le **nœud du nom** est la
valeur du premier rôle de `name_roles` présent (par priorité), sinon le nœud lui-même s'il a un nom ; les textes viennent ensuite par
**`names(nodes) -> list[str | None]`**, un appel pour toutes les lignes. Le texte court (`env.court`) se lit dans les octets du fichier par
l'étendue (fichier, début, fin), que la ligne donne. Sur `Takalaya` (`version=v` : à travers une version), `Archive` (`version=v` : une version
posée sur l'archive, D149), `Archives` (`uint64`, les rôles de la requête traduits par le nom dans chaque base).

**Exemple sur `code-stdlib`** (`a = takalaya.Archive.open("poc/data/takalaya/code-stdlib.rkyv")`) :
```
L, A, O = a.node_lines([9439, 9436, 9441, 9432], structure_roles=structure, attribute_roles=attributs, name_roles=noms, depth_type=72)
numpy.frombuffer(L, numpy.uint32).reshape(-1, 14) →
  9439  fonction  27(exists|calque|étendue|ancrée)  parent 9432 par dans rang 0  profondeur 1  calque 9432  2 parties  degré 8  nom→9439  (9432, 20, 57)
  9436  nom       29(exists|composé|étendue|ancrée) parent 9438 par cible rang 1  profondeur 1  calque 9432  0 partie   degré 1  nom→9374  (9432, 0, 11)
  9441  nom       29                                parent 9439 par nom rang 0    profondeur 1  calque 9432  0 partie   degré 1  nom→9406  (9432, 24, 28)
  9432  fichier   27                                parent 8181 par dans rang 0   profondeur 0  calque 8181  4 parties  degré 16 nom→9432  (9432, 0, 97)
attributs (offsets 0, 1, 3, 5, 6) : 9439 → [(asynchrone, False)] ; 9436 → [(nom, initialized), (contexte, écriture)] ; 9441 → [(nom, main), (contexte, définition)] ; 9432 → [(chemin, stdlib/__phello__/__init__.py)]
a.names([9439, 9374, 9406, 9432]) → ["main", "initialized", "main", "__init__.py"]
```
Les deux parties de `main` sont son `nom` et son `corps#1` ; les 4 du fichier ses `corps#1..4` ; `nombre_d_appelants(main)` = la tranche
`appelle` de son degré entrant (ici 1).

### D151 — l'arête « même nom / même texte »

**Ce que ça remplace.** Rien n'existait : F2 §8 voulait relier une valeur du but (« version ») aux nœuds du fichier qui portent ce nom (« la valeur
en place », le mot-clé nommé par le message, l'ordre des arguments) ; F4 §7 voulait ancrer les candidats de copie sur les feuilles connues.

**L'API.** `name_keys(nodes, name_roles=None) -> list[int]` : la clé de chaque nœud — l'empreinte du TEXTE de la valeur de son premier rôle de nom
(`attribut:nom`, puis `attribut:texte`), sinon de son propre nom ; 0 sans nom ni texte ; la même clé pour le calque `main`, la notion « main »
et chaque occurrence `main`, et la même d'une base à l'autre. `same_name_edges(nodes_a, nodes_b, name_roles=None, version=None) -> [(a, b)…]` :
pour chaque a de A dans l'ordre, les b de B de même clé non nulle, b ≠ a ; `same_name_edges_packed(...) -> bytes` (deux `uint32` par paire).
`nodes_with_name(text, name_roles=None, within=None) -> [nœuds]` : par les tables, les occurrences dont une partie d'un rôle de nom vise la
notion du texte, plus les nœuds que le texte nomme dans une portée (`denote_in_calque` : la fonction, la variable), triés, filtrés au sous-arbre
`within`. Sur les trois classes (`Archives` : clés par le texte, `within` dans sa base).

**Exemple sur `code-stdlib`.** `a.same_name_edges([9441], [9455, 9436, 9439], name_roles=noms)` → `[(9441, 9455), (9441, 9439)]` : le nom de
définition `main` s'apparie à sa lecture dans l'appel et à la fonction elle-même, pas à `initialized`. `a.name_keys([9441, 9439, 9406],
name_roles=noms)` → trois fois `579655775756667674`. `a.nodes_with_name("main", name_roles=noms, within=9432)` → `[9439, 9441, 9455]`.

### D152 — `neighbors` filtré par un sous-arbre

**Ce que ça remplace.** `VoisinageTakalaya.precharger` lit toutes les arêtes, puis le masque refuse après coup les `délier` hors du sous-arbre de
la version (1 511 refus en F2). Avec `within`, ce qui serait refusé n'est pas offert.

**L'API.** `neighbors(nodes, families=None, limit=None, incoming=False, version=None, within=None, incoming_limit=None)` et `neighbors_packed(…)`
(sur `Archive` et `Archives` : sans `version` ; `version_neighbors(version, nodes, …, within=, incoming_limit=)` sur `Archive`) : `within=calque`
ne garde que les arêtes dont l'AUTRE bout (la cible d'une sortante, la source d'une entrante) est dans le sous-arbre du calque. Le test
d'appartenance a deux raccourcis par les étendues : un nœud dont l'étendue est dans le FICHIER `within` est dedans ; quand `within` est une
fonction ou une classe (une étendue), un nœud du même fichier est dedans si son étendue est contenue dans la sienne ; sinon la remontée par les
calques, avec mémo.

**Exemple sur `code-stdlib`.** `len(a.neighbors_packed([9439], None, None, True)) // 16` → 14 arêtes ; `… within=9432` → 11 (les trois arêtes
de nature `est calque`, `type fonction` et le `dans` vers le fichier lui-même restent — `9432` est dans son propre sous-arbre — ; disparaissent
l'`attribut:asynchrone → False`, le `type` et le `calque` réservés, hors de tout fichier).

### D153 — la borne par nœud sur les entrantes

**Ce que ça remplace.** `code_trous.py::_lire` a dû renoncer aux arêtes entrantes (14 millions d'arêtes pour 60 trous : un natif reçoit toutes
les `référence` du dépôt).

**L'API.** `incoming_limit=k` dans `neighbors` / `neighbors_packed` / `version_neighbors` : au plus k entrantes par nœud, les k premières dans
l'ordre des clés (famille, rôle, source croissante), lues par un parcours arrêté (les suivantes ne sont jamais construites) ; `limit` et
`incoming_limit` se cumulent ; avec `within`, les k premières DANS le sous-arbre. `incoming_counts(nodes, families=None) -> list[int]` : le
nombre d'entrées de la table entrante de chaque nœud dans les familles demandées, sans la parcourir (une recherche dichotomique par tranche
sur l'archive) : comparé aux arêtes rendues, il dit s'il y a eu coupe (les comptes à 0 et les composés retirés sont comptés).

**Exemple sur `code-stdlib`.** `a.incoming_counts([9365])` → `[10540]` (le natif `NoneType`) ; `len(a.neighbors_packed([9365], None, None, True,
incoming_limit=16)) // 16` → 21 (5 sortantes + 16 entrantes), en 1,3 µs au lieu de 10 545 arêtes en 5,5 ms.

### D154 — la valeur la plus fréquente à chaque place d'une forme

**Ce que ça remplace.** Rien : F4 §7 demandait « forme → place → valeurs par fréquence » pour la copie non ancrée (4,9 points de la borne).

**L'API.** `form_place_values(index, key, place, fixed_roles, k=None, sample=None) -> ([(valeur, compte)…], lus)` sur `Takalaya` et `Archive`,
avec un `FormIndex` de la base (`a.form_index([contexte])` ou `FormIndex.open("code-stdlib.rkyv.formes")`) : les composés de la forme (les
`sample` premiers par id, tous si rien), la feuille à `place` de chacun (`form_leaves` avec les mêmes rôles fixés que l'index), comptée ; triées
par compte décroissant puis id croissant, les k premières ; et le nombre de composés lus. Pas sur `Archives` (un `FormIndexes` par base : à faire
si F4 en a besoin).

**Exemple sur `code-stdlib`** (T11.86) : la forme la plus fréquente parmi 2 000 composés (269 538 composés de cette forme), 2 000 lus, place 0 :
`[(self, 196), (_fields, 124), (_field_types, 111), (type, 34), (errors, 34)]` en 0,83 ms.

## 2. Journal

- 06 h 45 — lecture du contexte : D137–D149, `neighbors.rs`, `form.rs`, `archive.rs`, `calque.rs`, `code_graphe.py` (`ligne_de_noeud`,
  `VoisinageTakalaya.parent / parties / calque / appelants`, `Etat.lu` : 6 appels par nœud), `code_trous.py` (`_lire`), les rapports F2 / F4.
  Machine : charge 8,7, 18,7 Go libres (deux agents calculent à côté).
- 06 h 50 — sonde de `code-stdlib.rkyv` en lecture seule (module du `.venv`) : 1 004 502 ids ; la fonction `main` (#9439) d'un `__init__.py`
  (#9432) : ses sortantes `nom` → #9441 (stats), `corps#1` → #9447 (stats), `attribut:asynchrone` → `False` (stats), `est calque`, `type
  fonction` (#74), `dans` #9432 (nature) ; ses entrantes : `dans` depuis ses membres (structure), `référence` depuis les lectures de son nom,
  `appelle` depuis l'appel #9456, et **`corps#2` depuis le fichier #9432 (stats) : c'est l'arête de parent d'un calque dans son fichier**. Une
  occurrence `nom` (#9436) : parties `dans`, `octet`, `attribut:nom` → notion « initialized » (#9374), `attribut:contexte` → « écriture » ;
  en stats `référence` → la variable, `cible#1` → le TYPE `affectation` (la projection D44) ; une entrante `cible#1` depuis l'affectation #9438
  (structure) : **l'arête de parent d'une partie est la première entrante de structure dont le rôle n'est ni réservé ni un attribut**. Deux
  entrées de schéma s'appellent `fonction` (#74 le type, #140 le rôle, D76).
- 07 h 00 — le trait `Read` gagne `exists`, `in_degree`, `edges_in_visit`, `in_slices`, `first_source_of_family` (surcharges sur `Memory`, `Fold`,
  `ArchivedView` ; `in_slices` par recherche dichotomique sur l'archive) ; `Names` gagne `notion_of`, `scoped_nodes_of` ; `src/lines.rs` écrit
  (D150, D151, D154) ; `neighbors_filtered`, `Subtree`, `incoming_counts` (D152, D153) ; la suite existante reste verte (214).
- 07 h 10 — T11.81 à T11.85 verts après trois corrections : la profondeur d'une racine (le nœud poussé en dernier est à 0), la projection D44 lue
  comme attribut (`x →attribut:nom→ nom` donnait le TYPE `nom` pour nom de la notion `x` : les cibles qui sont des types de schéma sont écartées
  des attributs et des clés), un `t.id("f")` qui n'existe pas (le nom `f` n'est qu'une dénotation de portée).
- 07 h 13 — T11.86 : `node_lines` 2 000 composés 2,04 ms (cible < 1 ms) ; D152 2 000 fonctions dans un fichier 19,6 ms ; les autres cibles tenues.
- 07 h 17 à 07 h 25 — trois passes d'optimisation : mémo par rôle (`RoleInfo` : le rôle général, le rang, les appartenances, au lieu de quatre
  recherches linéaires par arête), `calque::parent` et `has_edge` sans allocation sur l'archive (`first_link`, `has`), tableaux indexés par id
  pour les petits ids ; le raccourci par les étendues dans `Subtree` (D152 : 19,6 → 9,0 ms ; `nodes_with_name("self")` dans une fonction 30 →
  6,9 ms). `node_lines` : 2,04 → 1,67 ms au mieux, mais les passes varient de 1,4 à 4,5 ms sous la charge : la cible n'est pas démontrée tenue.
- 07 h 26 — pont Python (toutes les classes), `test_lectures_calque` 20/20 après deux corrections de test (les attributs de deux nœuds, une
  occurrence écrite hors du sous-arbre de la version) ; clippy 0 ; module dist construit ; `code-stdlib` et `2wiki-contextes` ouvertes en lecture
  seule par le module dist : les exemples du §1.
- 07 h 32 — SPECS partie 26, roadmap pas 24, trois commits poussés dans takalaya ; ce rapport ; `PLAN-FUSION.md` §5.

## 3. Ce qui reste

- **D150 : la cible « 2 000 nœuds en moins de 1 ms » n'est pas tenue** : 1,15 ms (module dist, depuis Python) à 1,67 ms (release) au mieux, sous
  une machine chargée. Les lectures brutes font ~430 µs ; le reste est dans les mémos et la logique par nœud. Pistes non faites : une passe
  `edges_out_visit` sans construire la liste (une allocation par nœud), ne pas chercher le nom d'un composé (un composé n'est jamais nommé dans
  une base de code : ~60 µs), fusionner `in_slices` et `first_source_of_family` en une seule recherche. À remesurer sur une machine libre
  avant d'optimiser plus : trois passes ont donné moins que le bruit.
- **D152, le cas défavorable** (des milliers de bouts d'arêtes hors du sous-arbre, sans étendue : des notions) coûte 9 ms pour 2 000 fonctions ;
  le cas d'usage de F2 (les nœuds d'un fichier filtrés par ce fichier) coûte 6,5 µs pour 120 arêtes. Si F2 filtre des lots de 2 000 nœuds, une
  descente du sous-arbre (un ensemble construit une fois) ferait mieux qu'une remontée par nœud.
- **Les commits par décision** : les cinq décisions partagent `lines.rs` (D150, D151, D154), `neighbors.rs` (D152, D153) et les ajouts au trait
  `Read` ; le dépôt porte trois commits (le cœur Rust et ses tests, le pont Python, les décisions) au lieu de cinq.
- `form_place_values` sur `Archives` (un `FormIndexes` par base) ; `name_keys` à travers une version (`same_name_edges` l'est) ;
  `incoming_counts` à travers une version (la base seule : une version ne change pas la taille des tables de l'archive, mais ses composés neufs
  n'y sont pas comptés).
- Le nombre d'appelants d'une fonction (`env.nombre_d_appelants`) n'est pas une colonne : il se lit par `incoming_counts(fonctions,
  families=[stats])` (la tranche `appelle` et les autres rôles comptés entrants mêlés) ou par une tranche nommée — une colonne « entrantes par
  rôle donné » serait un ajout d'une ligne si F2 la veut.
- Côté Cortex (non fait, hors commande) : brancher `VoisinageTakalaya` et `EtatGraphe.ligne_de_noeud` sur `node_lines` + `names`, `_lire` de
  `code_trous.py` sur `node_lines` et `neighbors_packed(…, incoming_limit=)`, les arêtes « même nom » dans `_etendre`.

## 4. Installation du module

Le module construit est `takalaya/code/target/dist/libtakalaya.so` (profil `dist`, LTO ; sha256 `0df8ab273d7dbecd…`), **non installé** : d'autres
agents lisent les bases avec le module en place. Quand plus rien ne lit `poc/data/takalaya/` :
```
cp .venv/lib/python3.13/site-packages/takalaya.so .venv/lib/python3.13/site-packages/takalaya.so.f4f0983   # l'ancien gardé (commit F1)
cp takalaya/code/target/dist/libtakalaya.so /tmp/takalaya.so.neuf && mv /tmp/takalaya.so.neuf .venv/lib/python3.13/site-packages/takalaya.so   # remplacement atomique
cd poc && ../.venv/bin/python -m pytest tests -q          # attendu : les 582 verts d'avant
```
Puis le banc (`poc/mesures/banc_extracteur.py`, attendu 28 559) si l'on veut la preuve complète ; le format `.rkyv` n'a pas changé (aucune base
à reconstruire ; `2wiki-contextes.rkyv` et `code-stdlib.rkyv` ont été ouvertes par le module dist en lecture seule).

## 5. Commits

- takalaya : `691670d` (D150 à D154, le cœur Rust : `src/lines.rs`, `neighbors.rs`, `layer.rs`, `archive.rs`, `memory/archived.rs`, `form.rs`,
  `calque.rs`, `archive_version.rs`, `lib.rs` ; `tests/lectures_calque.rs` T11.81 à T11.86), `626abd0` (le pont Python, `test_lectures_calque`),
  `63e1c3e` (SPECS partie 26, roadmap pas 24) — poussés sur `origin/main`.
- Cortex : ce rapport et `docs/PLAN-FUSION.md` §5 (le commit qui suit).
