# takalaya — le plan de fusion F1 : le nœud et son vecteur comme unité d'échange (D147 à D149), 1er novembre 2026, nuit

Agent : Fable (takalaya). Commande : `docs/PLAN-FUSION.md` §2.1, §2.2, §5 — trois décisions : **D147** le vecteur d'un nœud (de base,
dans un fichier à côté de la base ; d'activation, dans une version), **D148** le voisinage par lots, **D149** les versions posées sur une
`Archive` (le D145 estimé la veille). Décisions dans `takalaya/SPECS-A-CADRER.md` partie 25 et `takalaya/roadmap/11-calques-imbriques.md`
pas 23, chacune avec son cas concret. Rien dans `poc/` ni `CLAUDE.md` n'a été modifié ; **le module n'est PAS installé dans le `.venv`**
(§5). Le format `.rkyv` ne change pas.

## 0. Chiffres bruts

- `cargo test` : **214 verts, 23 ignorés** (208 → 214 : T11.76a–d, T11.77, T11.79 ; T11.78 et T11.80 ignorés, de performance) ; `cargo clippy`
  **0** avec et sans `--features python`, et `--tests` ; `python3 tests/python/test_takalaya.py` **19/19** (17 → 19 : `test_vecteurs_voisinage`,
  `test_versions_sur_archive`).
- **D147, vecteurs** (T11.78, release, machine à charge 10) : 1 M de vecteurs de d = 128 : f32 → f16 **466 ms**, table en mémoire
  **100 ms**, sauvegarde du fichier **256 ms**, fichier **256 125 040 octets** (256,1 Mo : 32 d'en-tête + 125 008 de carte de présence +
  256 000 000 de table) ; l'écriture en place dans le fichier d'une archive (`VectorsFile::write`, créé puis rempli) **205 ms**, et le fichier
  est **identique octet pour octet** à celui de la sauvegarde ; **ouverture du fichier 29 µs** (cible < 100 µs) ; **lecture de 2 000 vecteurs par
  lots 71 µs** en f16, **~0,1 ms** avec la conversion en f32 par table (le calcul bit à bit coûtait 1,06 ms : une table de 65 536 f32 l'a
  remplacé) — cible < 1 ms tenue.
- **D148, voisinage** (T11.78, release, `code-stdlib.rkyv` en lecture seule, 1 004 502 ids) : 2 000 composés, arêtes sortantes : **12 580
  arêtes en 348 µs** (28 ns par arête) ; sortantes + entrantes : **15 234 arêtes en 546 µs** ; 2 000 **fonctions** (des calques : leurs
  membres, leurs appelants ; 40 arêtes chacune en moyenne), sortantes + entrantes : **80 323 arêtes en 7,5 ms** (93 ns par arête : le coût
  est le compte de chaque composé entrant, lu pour écarter les composés retirés) ; la forme compacte (`pack`, 16 octets par arête) ajoute
  ~0,2 ms pour 15 000 arêtes. La cible « < 1 ms par tour » tient pour 2 000 nœuds ordinaires, pas pour 2 000 fonctions riches ; à mesurer
  sur les vrais lots de F2. L'ouverture de l'archive : 4,5 ms la première fois (la page de la racine, disque froid après les 512 Mo du test
  des vecteurs), puis le coût propre (chiffre T11.80 ci-dessous).
- **D149, version sur archive** (T11.80, release, `code-stdlib.rkyv`, 1 004 502 ids) : ouverture de l'archive **21 µs** (au mieux de 5 ; la
  première paie la page de la racine sur disque froid), **`open_version` 208 ns** (cible 30 µs : une pile vide sous un verrou), 0 octet de la
  base résident ; première `version_occurrence_in` **5,7 ms** (les règles du schéma résolues à travers le pli, `schema::uncached`, la table des
  offices lue), puis **192 µs par occurrence** (contre 62 µs sans cache et 4,3 µs avec sur la façade, D117 : chaque occurrence rerésout les
  règles de sa tête et de ses rôles à travers le pli sur le fichier — à mettre en cache par version si P3 en écrit des milliers) ;
  `version_visible_names` depuis une fonction (201 noms) **81 ms** la première fois (l'index de portée de l'archive, D142), puis **162 µs** ;
  `version_render_node` de la fonction après 101 occurrences écrites dedans **56 ms** (le `Renderer` relit les gabarits et teste chaque nœud
  touché) ; `version_neighbors` de 200 fonctions (4 509 arêtes) **0,9 ms** ; `rewind_version` 31 µs.
- Les archives existantes se lisent sans reconstruction : `code-stdlib.rkyv`, `code-cortex.rkyv`, `2wiki-contextes.rkyv` ouvertes par le
  nouveau module ; `2wiki-contextes.rkyv` rechargée puis resauvée **identique** (sha256 `77cdb015e7a6bc63`, celui de D136).

## 1. Les trois décisions et leur API Python

### D147 — le vecteur d'un nœud, attribut de takalaya

**Ce qu'on a sur le disque.** À côté de `code-stdlib.rkyv`, un fichier `code-stdlib.rkyv.vecteurs` : 8 octets `TKVEC01` + un octet nul,
puis d (u32), n lignes (u32), lignes présentes (u32), zéros jusqu'à 32 octets ; une carte de présence (un bit par ligne, arrondie à 16
octets) ; la table dense n × d en f16 petit-boutiens, une ligne par id alloué de la base (n = `allocated()`), une ligne absente à zéro. Dense
donc déterministe : les mêmes vecteurs écrits dans n'importe quel ordre donnent le même fichier ; le `.rkyv` n'est jamais touché.

**Les deux niveaux.** (a) Le vecteur de BASE : `Takalaya` le charge avec `load` si le fichier existe, l'écrit avec `save` ; `Archive` le mappe à
la première lecture (rien à l'ouverture de l'archive) et l'écrit en place (`MmapMut` ; créé à la première écriture) ; `Archives` lit chaque
id dans le fichier de sa base. La première écriture fixe d (1 à 4 096 acceptés ; le plan : 64 à 256). (b) Le vecteur d'ACTIVATION d'une
version : posé dans l'étape ouverte, il masque le vecteur de base pour qui lit à travers la version ; il est gelé par `commit_version`
(une activation seule suffit à geler une étape), jeté par `rewind_version`, tronqué par `rewind_to`, **jeté par `fold_into`** — ou écrit
dans la base par `fold_into(v, keep_vectors=True)`, les ids d'une version à ids propres (D112) traduits. Sur une base sans vecteurs, la
version fixe d ; gardée au `fold_into`, la base reçoit cette dimension.

**Cas réel** (T11.76d). `army` a le vecteur [1, 1,125, 1,25, 1,375]. Une tâche ouvre `v`, pose 10… sur `army` et 20… sur `dam` :
`version_vectors_get(v, [army, dam])` rend 10… et 20…, `vectors_get([army, dam])` rend 1… et (zéros, `False`). `commit_version(v)`, 30…
dans l'ouvert, `rewind_version(v)` : on relit 10… ; `rewind_to(v, 0)` : on relit la base. Un `appel` né dans une version à ids propres
(id 2³¹ + k) reçoit un vecteur ; `fold_into(v, keep_vectors=True)` → `vectors_get([id de base])` le rend.

**Python** (`Takalaya`, `Archive`, `Archives`) :
- `vectors_set(nodes: list[int], matrix, version: int | None = None)` — `matrix` : tout tampon `float32` (`numpy.ndarray` de dtype
  float32, `array.array("f")`), aplati ligne par ligne, `len(nodes) × d` valeurs ; `version=v` pose des vecteurs d'ACTIVATION (sur
  `Takalaya` ; sur `Archive` : `version_vectors_set(version, nodes, matrix)`). Refus `TakalayaError` : forme (« la matrice a 11 valeurs pour 3
  ids »), dimension (« d = 128, pas 64 »), nœud inconnu.
- `vectors_get(nodes, version=None) -> (bytes, list[bool])` — `numpy.frombuffer(octets, dtype=numpy.float32).reshape(len(nodes), d)` ; une
  ligne absente est à zéro et `False` ; sans vecteurs : `(b"", [False, …])`. Sur `Archive` : `version_vectors_get(version, nodes)`.
- `vector_dimension() -> int | None`, `vectors_count() -> int`, `vector_has(node) -> bool`, `vectors_remove(node)` (base chargée),
  `version_vector_dimension(version)`, `fold_into(version, keep_vectors=False)` ; sur `Archive` : `vectors_path() -> str`,
  `vectors_check()` (lève si le fichier est absent ou illisible) ; sur `Archives` : `vectors_get` / `vectors_set` par ids globaux (une base
  sans fichier rend `False` pour ses nœuds ; deux dimensions différentes lèvent).

### D148 — le voisinage par lots

**Le cas du plan.** Une fonction `f` avec des appelants dans plusieurs fichiers (la fixture : trois dans `a.py`, un dans `b.py`).
`neighbors([f], families=[S], incoming=True)` rend `[(lecture_de_x, dans, f, S), (appel_1, fonction, f, S), (appel_2, fonction, f, S),
(appel_3, …), (appel_4, …)]` : l'occurrence ancrée dans `f` (sa partie `dans`), puis les quatre `appel{fonction: f}` par id croissant — en une
lecture, là où `code_etat.py` posait `parts`, `callers`, `calque_members` et aplatissait en traits. `neighbors([f], families=[T])` rend `[(f,
fonction, appel, T), (f, corps#1, lecture_de_x, T)]` : la projection D44 (f est la `fonction` d'appels) puis le corps.

**La règle.** Deux lectures de plus dans le trait `Read` (`edges_out`, `edges_in` : toute la table d'un nœud, toutes familles, dans l'ordre des
clés), donc sur la base, le pli d'une version, l'archive. `neighbors(ids, families, limit, incoming)` : pour chaque nœud dans l'ordre donné,
ses arêtes sortantes (le nœud est la source) de compte positif, des familles demandées, au plus `limit` ; puis si `incoming` ses arêtes
entrantes (le nœud est la cible), mêmes filtres, même borne — la borne vaut par nœud et par sens. Les arêtes de structure d'un composé
retiré (compte 0) ne sont pas rendues, comme dans `exits`. Sur `Archives` : ids globaux ; les rôles du vocabulaire (`agent`, `assoc`) et les
réservés (`dans`) sont accordés par le nom (D60) ; un rôle de SCHÉMA (`fonction`, `argument#1`) garde l'id de sa base, comme toute lecture
rendue par `Archives` (D137 : comparer par `name`).

**Python** : `neighbors(nodes, families=None, limit=None, incoming=False, version=None) -> list[(source, role, target, family)]` (`version`
sur `Takalaya` ; sur `Archive` : `version_neighbors(version, nodes, …)`) ; `neighbors_packed(…) -> bytes` : 16 octets par arête, quatre
`uint32` (source, rôle, cible, famille) — `numpy.frombuffer(b, dtype=numpy.uint32).reshape(-1, 4)` ; sur `Archives`, quatre `uint64`.

### D149 — les versions posées sur une `Archive`

**Ce qui change dans le moteur.** Le pli `Fold` prenait `&Memory` ; il prend maintenant tout `FoldBase` (`Fold<'a, B: FoldBase = Memory>`) :
cinq accès bruts (`base_exists`, `base_find`, `base_out_get`, `base_out_range`, `base_in_range` — une plage parcourue par rappel, sans
copie), implémentés par `Memory` et par `ArchivedView`. `stack_compound` et le `Renderer` suivent. Tout le code existant garde `Fold<'a>` =
`Fold<'a, Memory>` ; un seul appel de test a changé (`&*base` pour un `Arc<Memory>`).

**Ce qu'on a en mémoire.** `Archive.open_version(calque)` crée dans l'archive (sous un verrou : l'archive reste partageable entre fils) une
pile vide : un `Layer` ouvert (deux mémoires creuses), des étapes gelées, des remplacements, des textes, des noms, des calques créés, un
journal, des vecteurs d'activation. Les ids neufs viennent d'un compteur commun à toutes les versions de l'archive qui repart de
`allocated()` (la base ne grandit pas : aucun id n'est repris). Une occurrence neuve (D91) prend deux ids : le sien et celui de son octet de
naissance, un nœud de la version de valeur `−id`, nommé « −2000017 » par `version_name`. Les règles sont lues par `schema::uncached` sur le
pli ; la portée de l'archive (`label_of`, `scoped_candidates`, l'index par calque) est corrigée par les noms de la version (la règle de D108).

**Le remplaçant de `fold_into`.** L'archive est en lecture seule : `version_operations(v)` rend le journal des écritures dans l'ordre
(`occurrence_in`, `denote_in_calque`, `set_text`, `replace`, `compound_in`, `accumulate`, `set`, `fact`, `retire`, `create_calque`), à rejouer
sur la base chargée en traduisant les ids nés dans la version au fil des créations. T11.79 le fait : `Takalaya::load` + les `version_*` de la
façade donnent le même `render_source` que la version sur l'archive.

**Cas réel** (T11.79). La fixture sauvée, ouverte en archive ; `v = open_version(a.py)`. `version_occurrence_in(v, f, nom, {attribut:nom: «y»,
contexte: lecture})` → un id ≥ `allocated()`, inconnu de l'archive et d'une seconde version ; `version_denote_in_calque(v, f, "y", occ)` →
`version_resolve_name(v, "y", f)` = occ, `version_visible_names(v, f)[0]` = ("y", occ, f), le trou `[f]` le cache, l'archive répond toujours la
notion « y ». `version_create_calque(v, a.py, fonction, "g")` → `version_calque_members(v, a.py, fonction)` = [f, g]. `version_retire(v,
appel_1)` → compte 0, trois appelants dans `version_neighbors`, quatre dans l'archive. `version_set_text(v, occ, "y")` + `version_replace(v,
x_du_2ᵉ_appel, occ)` → `version_render_node(v, appel_2)` = `f(y)`, `version_render_source(v, a.py)` = le texte avec `f(y)` au second appel ;
`commit_version`, « z », `rewind_version` → `f(y)` ; `rewind_to(v, 0)` → le texte de l'archive octet pour octet. Une version sur `a.py` refuse
`b.py` (`OutsideVersion`). Le `.rkyv` n'a pas changé d'un octet.

**Python** (`Archive`, les mêmes noms que `Takalaya`) : `open_version(calque=None) -> int`, `open_versions()`, `version_calque(v)`,
`drop_version(v)`, `commit_version(v)`, `rewind_version(v)`, `rewind_to(v, step)`, `version_step_count(v)`, `version_operations(v) ->
list[dict]` ; écritures `version_compound_in(v, calque, head, parts, count) -> (int, bool)`, `version_occurrence_in(v, calque, head, parts) ->
int`, `version_accumulate(v, s, r, t, count)`, `version_set(v, s, r, t, count)`, `version_fact(v, s, r, t)`, `version_retire(v, compound)`,
`version_replace(v, old, new)`, `version_set_text(v, node, text)`, `version_create_calque(v, parent, type_node, name) -> int`,
`version_denote_in_calque(v, calque, text, node)` ; lectures `version_exists`, `version_is_compound`, `version_head`, `version_parts`,
`version_compound_count`, `version_numeric`, `version_weight`, `version_links_typed`, `version_links_in_family`, `version_sources_in_family`,
`version_matching(v, head, parts)`, `version_is_calque`, `version_calque_parent`, `version_calque_path`, `version_calque_type`,
`version_calque_members(v, calque, type_node=None)`, `version_name`, `version_span`, `version_resolve_name(v, text, from_node)`,
`version_visible_names(v, from_node, excluded=None)`, `version_exits(v, node, limit=None)`, `version_neighbors(v, nodes, families=None,
limit=None, incoming=False)`, `render_node(node, version=None)`, `render_source(file_calque, version=None)`, `version_vector_dimension(v)`,
`version_vectors_set(v, nodes, matrix)`, `version_vectors_get(v, nodes)`.

## 2. Tests

- Rust, `takalaya/code/tests/vecteurs_voisinage.rs` : T11.76a (la conversion f32 ↔ f16 : 8 valeurs exactes, débordement, dénormalisés,
  NaN, l'arrondi pair, 5 valeurs à 10⁻³), T11.76b (la base chargée : d fixé, lecture avec masque, les refus `VectorShape` / `NENode` /
  `BadVectorDimension`, une ligne remplacée, `save` → `.vecteurs` deux fois identique, `load`, l'archive qui lit puis écrit en place sans toucher
  le `.rkyv`, une archive sans fichier, la création dense déterministe, un fichier corrompu : `Corrupt` à `load`, absent pour l'archive),
  T11.76c (deux archives : ids globaux, une base sans fichier, deux dimensions → `VectorDimension`), T11.76d (l'activation : masque la base,
  gelée, rembobinée, `rewind_to`, jetée au `fold_into`, gardée par `fold_into_with(v, true)`, une base sans vecteurs, une version à ids propres),
  T11.77 (le voisinage : prose et code, les trois lecteurs, limite, familles, nœud inconnu, répété, version : arête écrite / composé retiré,
  `Archives` : rôle de schéma gardé, rôle du vocabulaire accordé par le nom, `pack`), T11.78 (ignoré, les mesures).
  `tests/archive_versions.rs` : T11.79 (D149, le cas réel ci-dessus en entier, plus les refus et l'export rejoué), T11.80 (ignoré, les mesures).
  La fixture de code est partagée : `tests/common/code_fixture.rs`.
- Python, `test_takalaya.py` : `test_vecteurs_voisinage` (D147, D148 sur `Takalaya`, `Archive`, `Archives`, version ; `array.array("f")` en
  entrée, `struct.unpack` en sortie, le fichier `.vecteurs`), `test_versions_sur_archive` (D149 : le même scénario, et le rejeu de
  `version_operations` sur `Takalaya.load`).

## 3. Interface pour Cortex — les signatures Python exactes

```
# D147 — Takalaya, Archive, Archives
vectors_set(nodes: list[int], matrix: Buffer[float32], version: int | None = None) -> None      # Takalaya ; Archive(s) : sans `version`
vectors_get(nodes: list[int], version: int | None = None) -> tuple[bytes, list[bool]]           # bytes = float32 N × d, petit-boutien
vector_dimension() -> int | None ; vectors_count() -> int ; vector_has(node: int) -> bool
vectors_remove(node: int) -> None                                                               # Takalaya
version_vector_dimension(version: int) -> int | None
fold_into(version: int, keep_vectors: bool = False) -> int                                      # Takalaya
Archive.vectors_path() -> str ; Archive.vectors_check() -> None
Archive.version_vectors_set(version, nodes, matrix) ; Archive.version_vectors_get(version, nodes)
# D148 — Takalaya, Archive, Archives (Archives : ids 64 bits, quatre uint64 dans la forme compacte)
neighbors(nodes: list[int], families: list[int] | None = None, limit: int | None = None, incoming: bool = False, version: int | None = None)
    -> list[tuple[int, int, int, int]]                                                          # (source, rôle, cible, famille)
neighbors_packed(nodes, families=None, limit=None, incoming=False, version=None) -> bytes        # uint32 × 4 par arête
Archive.version_neighbors(version, nodes, families=None, limit=None, incoming=False)
# D149 — Archive
open_version(calque: int | None = None) -> int ; open_versions() -> list[int] ; version_calque(version) -> int | None
drop_version(version) ; commit_version(version) ; rewind_version(version) ; rewind_to(version, step: int) ; version_step_count(version) -> int
version_operations(version) -> list[dict]                                                       # {"op": "occurrence_in", "node", "calque", "head", "parts"} …
version_compound_in(version, calque, head, parts: list[tuple[int, int]], count) -> tuple[int, bool]
version_occurrence_in(version, calque, head, parts) -> int
version_accumulate(version, source, role, target, count) ; version_set(…) ; version_fact(version, source, role, target)
version_retire(version, compound) ; version_replace(version, old, new) ; version_set_text(version, node, text: str)
version_create_calque(version, parent, type_node, name: str) -> int ; version_denote_in_calque(version, calque, text: str, node)
version_exists / version_is_compound / version_head / version_parts / version_compound_count / version_numeric / version_weight
version_links_typed / version_links_in_family / version_sources_in_family / version_matching(version, head, parts)
version_is_calque / version_calque_parent / version_calque_path / version_calque_type / version_calque_members(version, calque, type_node=None)
version_name(version, node) -> str | None ; version_span(version, node) -> tuple[int, int, int] | None
version_resolve_name(version, text, from_node) -> int | None ; version_visible_names(version, from_node, excluded=None) -> list[tuple[str, int, int]]
version_exits(version, node, limit=None) ; render_node(node, version=None) -> str ; render_source(file_calque, version=None) -> str
```

Les ids d'une version sur archive sont ≥ `allocated()` de l'archive et n'ont de sens que dans ce processus : un rejeu les traduit (voir
`test_versions_sur_archive`, la boucle `ids = {}`).

## 4. Installation du module (à faire au point convenu, pas maintenant)

Le `.so` construit : `/home/zyx/Documents/Cortex/takalaya/code/target/dist/libtakalaya.so` (profil `dist`, LTO ; aussi copié en
`takalaya/code/tests/python/takalaya.so` pour le test). Deux agents lisent les bases : rien n'est installé. Quand plus rien ne lit
`poc/data/takalaya/` :

```
cp /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so.5c0eeda
cp /home/zyx/Documents/Cortex/takalaya/code/target/dist/libtakalaya.so /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so
```

Vérifications après : `cd poc && ../.venv/bin/python -m pytest tests -q` (591 verts attendus), le banc (`poc/mesures/banc_extracteur.py`,
28 559 écrits justes attendus), `2wiki-contextes.rkyv` rechargée puis resauvée identique (vérifié ici avec le `.so` de `target/dist` : sha256
`77cdb015e7a6bc63`). Aucune base à reconstruire ; aucun fichier `.vecteurs` n'existe encore à côté des bases (une base sans fichier répond `(b"", [False…])`).

## 5. Ce qui reste

- D149, non repris : la reconstruction des parents après un remplacement (D78 : `version_replace` note le remplacement et le rendu l'applique,
  mais les composés qui contiennent l'ancien nœud ne sont pas recréés dans la version — le rendu PAR GABARIT d'un parent touché peut différer de
  celui de la façade ; le rendu par le texte source, le cas de P3, est le même) ; le renommage et le déplacement de calque (D108, D123) ; les
  règles écrites dans une version (D85) ; les versions sur `Archives` (plusieurs bases) ; `version_structure_parent`. Chacune est une
  transposition de `version.rs` sur `ArchiveVersion` (le pli et les vérifications sont déjà génériques) ; D78 est la plus longue (~150 lignes,
  `enclosing_parents` et `rebuild_after_replacement`).
- D149 : les versions d'une archive vivent dans un processus ; deux processus sur la même archive se donnent les mêmes ids (chacun repart de
  `allocated()`) — sans conséquence tant que rien n'est écrit dans un fichier commun ; un rejeu traduit les ids.
- D148 : 93 ns par arête entrante pour les nœuds riches (le compte du composé entrant, lu par recherche binaire dans l'archive) ; si F2 lit
  2 000 fonctions par tour, une table des composés retirés par version éviterait cette lecture (~3× plus vite).
- D147 : `vectors_set` sur une archive réécrit tout le fichier quand son nombre de lignes n'est pas `allocated()` (un fichier écrit pour une
  base qui a grandi depuis) ; les vecteurs d'une base chargée sont tenus en mémoire entière (1 M × 128 = 256 Mo) : pour Wikipédia (plusieurs
  bases de 2 à 7 Go), lire par `Archive` et écrire par `vectors_set` sur l'archive (en place), pas par `load`.
- Le module reste à installer (§4) ; `recherche.py`, `code_etat.py` à brancher (F2).
