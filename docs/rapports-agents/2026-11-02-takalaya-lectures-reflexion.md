# takalaya — les lectures demandées par F3, F2-corrections et P4 (D155 à D159), 2 novembre 2026, midi

Agent : Fable (takalaya). Commande : les cinq points des rapports F3 (`2026-11-02-plan-fusion-f3-erreurs-notes.md` §9), F2-corrections
(`2026-11-02-plan-fusion-f2-corrections.md` §6) et P4 (`2026-11-01-plan-intelligence-p4-environnement.md` §8) : **D155** le voisinage et les
lignes d'une version de la base CHARGÉE, faits de P4 compris ; **D156** les noms vus par une version (`name_keys`, `nodes_with_name`, la clé d'un
texte) ; **D157** `node_lines` complété (entrantes par rôle, textes courts, drapeaux de version) ; le point 4 (`in_calque_many` et le module dist :
vérifié, rien à rétablir) ; **D158** une version posée sur la tête d'une autre (`fork_version`) ; **D159** une partie de fait qui suit la vie de sa
cible. Décisions dans `takalaya/SPECS-A-CADRER.md` partie 27, roadmap `takalaya/roadmap/11-calques-imbriques.md` pas 25. Rien dans `poc/` ni
`CLAUDE.md` n'est modifié ; **le module n'est PAS installé dans le `.venv`** (§5). **Le format `.rkyv` ne change pas** : `code-cortex.rkyv`,
`code-stdlib.rkyv` et `2wiki-contextes.rkyv` se lisent telles quelles (les mesures de ce rapport les lisent).

## 0. Chiffres bruts

- `cargo test` : **224 verts, 25 ignorés** (219 → 224 : T11.87 à T11.91 ; T11.92 ignoré, de performance) ; `cargo clippy --all-targets` **0** avec
  et sans `--features python` ; `python3 tests/python/test_takalaya.py` **21 / 21** (20 → 21 : `test_lectures_reflexion`).
- Le calque de réparation de la mesure (T11.92, release, `code-cortex.rkyv` **chargée** par `Takalaya::load` en 0,51 à 1,13 s, 704 143 ids ; la
  fonction `cle` de `interface_jeu.py`, 226 appelants ; 64 nœuds = la fonction, son fichier, ses membres, ses appelants, les cibles de ses membres,
  et **10 faits P4** — un `cadre_d_erreur`, une `erreur_de_test`, six `valeur_locale`, deux `note` — écrits dans une version à ids propres comme
  `Journal.ecrire` ; machine à charge 10 à 15, deux agents calculent à côté ; chaque chiffre est le meilleur de 5 à 7 tours) :
  - **D155, un pas du pilote en quatre appels** : `version_neighbors` (sortantes + entrantes, 16 entrantes au plus par nœud) **2 420 arêtes en
    113 à 232 µs** ; `version_node_lines` 64 lignes **233 µs** (64 lignes, 14 attributs) — **soit 346 µs pour les quatre lectures d'un pas** ; `version_node_names` 40 noms 2,4 µs ; `version_short_texts` 54 textes 6,7 µs.
    **Avant les deux corrections du pli : 7,0 ms + 16,9 ms** — le pli (`Fold`) lisait toute la table entrante d'un nœud pour `in_degree`,
    `in_slices`, `edges_in_visit` (les défauts du trait `Read` ; le type `appel` a 100 000 entrantes), et `Memory::in_slices` (la base chargée) les
    parcourait aussi une à une (4,4 ms des 5,2 ms restants : `Adj::slices` par dichotomie corrige, comme l'archive le faisait déjà). Le témoin
    « nœud par nœud » en Rust (`version_parts`, `version_calque_type`, `name`, `span` par nœud, `name` et `version_calque_type` par partie :
    494 appels) : 48 à 50 µs — depuis Python ce sont 494 traversées du pont (3 à 30 appels par fait, F3 §9) contre 4.
  - **D156** : `name_key_of_text` 44 ns ; `version_nodes_with_name("self", within = cle)` 0 nœud en 340 à 357 µs (le filtre remonte 8 585 nœuds) ;
    sans filtre 8 585 nœuds en 212 à 224 µs.
  - **D157** : `short_texts` de 2 000 fonctions **2,0 à 2,4 ms** (1 µs par texte : la tranche du fichier source, la première ligne, la coupe à
    60) ; `node_lines` de 2 000 fonctions avec deux colonnes d'entrantes 8,3 à 9,5 ms contre 6,5 à 7,3 ms sans (les fonctions sont des calques :
    `in_slices` n'était pas lu pour elles ; la colonne ajoute une `in_slices` par calque : 1 µs par fonction). **A/B sur `code-stdlib.rkyv` (T11.86, archive, 2 000 composés / 2 000 fonctions,
    trois alternances ancien 63e1c3e / nouveau)** : ancien 3,43 / 3,51, 5,21 / 5,95, 5,19 / 5,85 ms ; nouveau 2,14 / 1,64, 2,05 / 1,55,
    4,41 / 4,67 ms — la quatrième colonne (`incoming`, vide sans rôle demandé) ne coûte rien ; les 1,15 à 1,67 ms du rapport D150 étaient
    mesurés à charge 4 à 9, ici la charge est 10 à 15 et les tours varient du simple au triple.
  - **D158** : `fork_version` d'une version dont l'ouvert porte 20 écritures **16 à 20 µs** ; après `commit_version` (l'étape gelée est partagée,
    rien n'est copié) **3,2 à 3,6 µs** ; T11.90 (fixture) 11,5 µs.
  - **D159** : `version_dead_parts` de 10 faits (≈ 40 parties) **4,2 à 4,5 µs**.
- Module dist construit : `takalaya/code/target/dist/libtakalaya.so` (sha256 e44438c9662994771bba9ea3207db702fb77dd46f89a882296c3fff0aec24d4b), **NON installé** (§5).

## 1. Les décisions, le cas concret, l'API Python

### D155 — le voisinage d'une version de la base chargée, faits compris

**Le cas.** `Journal.ecrire(calque, "note", sorte="hypothèse", cible=appel_1, valeur="x")` (`poc/reflexion/environnement.py`) écrit
`version_compound_in(v, calque_de_la_tâche, note, [(sorte, «hypothèse»), (cible, appel_1), (valeur, «x»)], 1)` dans la version `v` à ids propres
posée sur `tâches`. Le fait est un composé ≥ 2³¹ ; ses parties sont des nœuds de la base (les notions « hypothèse », « x », l'appel). Ce que le
pilote lisait : `env.parties(fait)` → `version_parts` puis `name` par partie, par fait et par pas. Ce qu'il lit maintenant, pour tout le calque de
travail en un appel : `m.version_neighbors(v, calque, incoming=True, incoming_limit=16)` rend, parmi les arêtes, `(note, cible, appel_1, structure)`
(la note vue comme ENTRANTE de l'appel) et `(note, sorte, hypothèse, structure)`, `(note, valeur, x, structure)`, `(note, dans, tâche:1, structure)`
(ses parties, SORTANTES) ; la base (`m.neighbors([note])`) et la version du code rendent `[]` pour la note (deux piles, D69). Puis
`m.version_node_lines(v, calque, …)` : la ligne de la note a le type `note`, les drapeaux `existe | composé | neuf (64)`, le calque `tâche:1`, 3
parties ; `m.version_names(v, [tâche:1, x])` = `["tâche:1", "x"]` (le calque créé dans la version porte son nom : D156).

**Ce qui a changé dans le moteur.** Le pli (`Fold`, ce que lit toute version) spécialise `edges_out`, `edges_in`, `in_degree`, `edges_in_visit`,
`in_slices`, `first_source_of_family` : quand aucun calque de la pile ne touche le nœud dans la direction lue (`out_touched` / `in_touched` : ses
tables `adds` / `sets` absentes ou vides — 16 nœuds sur 64 en sortie, 1 en entrée dans le calque mesuré), la lecture est celle de la base, sans
copie ni pli ; et `Memory::in_slices` va de tranche en tranche par dichotomie (`Adj::slices`) au lieu de parcourir la table.

**Python** (`Takalaya`) : `version_neighbors(version, nodes, families=None, limit=None, incoming=False, within=None, incoming_limit=None)`,
`version_neighbors_packed(…)` (16 octets par arête), `version_node_lines(version, nodes, structure_roles=, attribute_roles=, name_roles=,
depth_type=, incoming_roles=)`, `version_names(version, nodes)`, `version_incoming_counts(version, nodes, families=None)` ; et le mot-clé
`version=` sur `names`, `name_keys`, `nodes_with_name`, `incoming_counts`, `short_texts` (sur `Takalaya` et `Archive`).

### D156 — les noms vus par une version, la clé d'un texte

**Le cas.** La version crée `nom{attribut:nom: x, contexte: lecture}` (le nœud `neuf`) ; `m.name_keys([neuf, argument_1, x], name_roles=[attribut:nom],
version=v)` rend trois clés égales, et égales à `tk.Takalaya.name_key_of_text("x")` ; sans `version=`, `neuf` rend 0 (la base ne le connaît pas).
`g = version_create_calque(v, a.py, fonction, "g")` : `name_keys([g], version=v)` = `[name_key_of_text("g")]`. Un littéral neuf sans nom : clé 0,
puis `version_set_text(v, littéral, "1")` : `name_key_of_text("1")`. `nodes_with_name("x", name_roles=[attribut:nom], within=a.py, version=v)` =
les quatre occurrences de la base + `neuf` ; `nodes_with_name("g", version=v)` = `[g]`. **Ce que F3 §8.2 ratait** : la note `texte = 1` se relie au
littéral à remettre par `name_key_of_text("1") == name_keys([littéral])[0]`, et `valeur_locale nom = 'a'` au paramètre `a` par
`nodes_with_name("a", within=fonction, version=v_code)` — sans passer par un id, sans chaîne Python à côté de l'empreinte.

**Le moteur.** `version::VersionNames` (et `archive_version::ArchiveVersionNames` pour une version d'archive) implémente le trait `Names` :
`name_of` = le dernier renommage (D123), puis le calque créé (D91), puis la base, puis le texte posé par `version_set_text` ; `scoped_nodes_of` =
la portée de la base corrigée par les changements de noms de la version. Toutes les lectures de `lines.rs` à travers une version l'emploient.

**Python** : `name_keys(nodes, name_roles=None, version=None)`, `version_name_keys(version, nodes, name_roles=None)`, `nodes_with_name(text,
name_roles=None, within=None, version=None)`, `version_nodes_with_name(…)`, `Takalaya.name_key_of_text(text)` / `Archive.…` / `Archives.…`
(méthodes statiques).

### D157 — `node_lines` complété ; la correspondance avec `ligne_de_noeud`

**Le cas.** `m.node_lines([f, argument_1, x, 999999], …, incoming_roles=[fonction, cible])` rend un QUATRIÈME `bytes` : `frombuffer(…,
uint32).reshape(-1, 2)` = `[[4, 1], [0, 0], [0, 0], [0, 0]]` (f est la `fonction` de 4 appels et la `cible` d'un fait). `m.short_texts([f, appel_1, x,
a.py, 999999])` = `["def f(x):", "f(x)", "x", "a.py", None]` (la première ligne de l'étendue dans le source ; le nom sans étendue ; rien sans
l'un ni l'autre) ; `width=5` → `"def …"`. Dans une version : `y` neuf avec `version_set_text(v, y, "y")` → `"y"`. Les drapeaux de
`node_lines(…, version=v)` : après `version_replace(v, argument_2, y)` et `version_accumulate(v, f, corps#1, y)` : `y` → 64 (neuf), `argument_2` →
128 (remplacé, et 256 : `version_replace` réécrit ses arêtes), `f` → 256 (écrit par la version), `appel_1` → aucun.

**La correspondance colonne pour colonne** (`EtatGraphe.ligne_de_noeud`, `poc/pilote/code_graphe.py` ligne 434 : `self.ligne(genre,
[type:, rôle:], [rang, profondeur, seau(parties), seau(appelants)], drapeaux, nom, court)`) — la requête de Cortex : `structure_roles` = les rôles
du schéma sans `attribut:` ni les renvois (`RENVOIS`), `attribute_roles` = les `attribut:*`, `name_roles = [attribut:nom, attribut:texte]`,
`depth_type = fichier`, `incoming_roles = [appelle]` ; une lecture `node_lines` + une `names` + une `short_texts` pour toutes les lignes :

| `ligne_de_noeud` (Python, par nœud) | source aujourd'hui | `node_lines` (D150 + D157) | écart |
|---|---|---|---|
| `type:{type_}` | `env.type_de(n)` | `F_TYPE` → `names([type])` | aucun |
| `rôle:{base}` | `role_structurel` → `voisinage.parent(n)[1]`, sinon le rôle vu | `F_ROLE` (le général : `argument` pour `argument#2`) | un calque : `F_ROLE = dans`, Cortex met le rôle vu |
| `rang` | `role_et_rang(…)[1]` | `F_RANK` | aucun |
| `profondeur` | `profondeur(n)` : 0 fichier, 1 dessous… (min 15) | `F_DEPTH` avec `depth_type = fichier` (+ `FLAG_DEPTH_ANCHORED`) | Cortex borne à 15 : `min(F_DEPTH, 15)` |
| `seau(nombre_de_parties)` | `len(env.parties(n))` | `seau(F_PARTS)` | `env.parties` lit la version : `node_lines(version=)` aussi |
| `seau(appelants)` | `env.nombre_d_appelants(n)` = `len(sources_in_family(n, stats, appelle))` | `seau(incoming[appelle])` (D157) | aucun (familles structure + comptée) |
| `D_NEUF` | `env.est_neuf(n)` | `FLAG_NEW` 64 (version seulement) | aucun |
| `D_CALQUE` | `env.est_calque(n)` | `FLAG_CALQUE` 2 | aucun |
| `D_REMPLACE` | `env.remplacant(n) is not None` | `FLAG_REPLACED` 128 | aucun |
| `D_ECRIT` | `ecrits_de_la_version(env)` | `FLAG_TOUCHED` 256 (D89 `touched`) | Cortex range aussi les nœuds créés par une étape (couverts par 64) |
| `D_CACHE` | la fenêtre | — | un état de la fenêtre, pas de takalaya |
| `nom` | `env.nom_de(n)` | `F_NAME_NODE` → `names(…, version=)` | aucun |
| `court` | `env.court(n)` (60, « … ») | `short_texts(…, width=60, version=)` | `env.court` d'un fait = `render_rules` (le gabarit) ; `short_texts` rend le texte posé ou le nom |

### D158 — `fork_version` : une version sur la tête d'une autre

**L'estimation demandée** (SPECS partie 27) : une version LIÉE à sa mère (le pli de la fille lit sa pile puis celle de la mère en direct) demande
la lignée dans `version_reader` (~20 lignes) et dans les ~10 lectures hors `Layer` (noms, portée, étendues, rendu, fichiers, vecteurs), la même
chose dans `archive_version.rs`, et la consolidation fille → mère avec l'adoption de sa plage d'ids : environ deux jours — au-dessus de la journée
permise. Le besoin de P4 (K essais qui partent de ce que la tâche a écrit) n'exige pas le lien vivant : **codé par copie**. `w = m.fork_version(v)`
ouvre une version sur le même calque, avec SA plage d'ids propres si `v` en a, et copie tout ce que `v` porte : les étapes gelées sont partagées
(`Arc`), l'ouvert est copié (`Layer` et `Memory` deviennent `Clone`), avec remplacements, textes, noms, calques créés, nœuds touchés, vecteurs.
Après : `render_source(a.py, w) == render_source(a.py, v)` ; `w` retire un appel et crée `z` (dans sa plage) : `v` ne le voit pas ; `v` crée `h` :
`w` ne le voit pas ; `drop_version(w)` laisse `v` intacte ; `fold_into(w)` verse les deux plages dans la base. **Pour `essais`** : `branche(env, i)`
remplace `b.v_code = m.open_version(attache, own_ids=True)` par `b.v_code = m.fork_version(env.v_code)` (après `commit_version(env.v_code)` pour
que la copie soit presque gratuite : 3 µs), et la contrainte « la tâche doit être à sa racine, sans rien d'écrit » tombe. Pas sur `Archive`.

### D159 — une partie de fait suit la vie de sa cible

**Le cas.** La version du code (ids propres) crée `appel_neuf`, gèle, crée `appel_ouvert` ; la tâche écrit `note_2{cible: appel_ouvert}` et
`note_3{cible: appel_neuf}`. **Avant** : `version_compound_in` refusait (`NENode`) une partie que le pli de la tâche n'avait pas — un fait ne pouvait
pas viser un nœud d'une autre version (P4 §8 décrivait un souhait). **Maintenant** : accepté si le nœud vit dans une autre version ouverte ; puis
`m.version_parts_alive(tâche, note_2)` rend `[(cible, appel_ouvert, True), …]` ; après `m.rewind_version(code)` : `(cible, appel_ouvert, False)`
et `m.version_dead_parts(tâche, [note_1, note_2, note_3])` = `[(note_2, cible, appel_ouvert)]` ; `note_3` vit encore (l'étape gelée) jusqu'à
`rewind_to(code, 0)` ou `drop_version(code)`. La règle : la plage d'ids (D112) dit à quelle version un id appartient ; c'est le pli de CETTE version
qui fait foi — pas celui de la tâche, où écrire `note{cible: X}` a créé le miroir de `X` (la première version de `node_alive` s'y trompait).
`version_parts` ne change pas.

### Le point 4 — `in_calque_many` et le module dist

Vérifié en chargeant les `.so` par leur chemin : `takalaya/code/target/dist/libtakalaya.so` (07 h 28) expose `in_calque_many` sur `Takalaya`,
`Archive` et `Archives`. Ce qui ne l'a pas : le module GELÉ de la réflexion, `poc/data/reflexion/takalaya-b25387d/takalaya.so` (commit du 28 octobre,
chargé par `poc/reflexion/module.py` par son chemin), qui n'a ni `in_calque_many`, ni `neighbors`, ni `node_lines`. Rien à rétablir côté takalaya :
le branchement de F3 / P4 passe par le changement du commit gelé (décision Cortex : le jeu `reflexion-v3` est gelé sur ce module, D135).

## 2. Ce qui n'a pas été fait

- **La version liée** (D158) : estimée deux jours, non codée ; la fourche par copie ne voit pas ce que la mère écrit APRÈS la fourche. `fork_version`
  n'existe pas sur `Archive` (une version d'archive se fourcherait de même : `ArchiveVersion` est une pile + des `StepData`).
- **`version_node_lines` sur la base chargée** : 233 µs pour 64 nœuds, 3,6 µs par nœud : quatre fois le coût par nœud de l'archive (0,7 à 1 µs) — le pli paie `out_touched` / `in_touched` (deux recherches par calque de la pile) et `calque::parent` / `type_of` à travers le pli (10 µs pour 64) ; pas optimisé plus : 346 µs pour le pas entier contre 3,3 ms de construction Python aujourd'hui (F2 §4).
- La mesure est faite sur un calque de réparation **reconstitué** (la fonction la plus appelée de `code-cortex.rkyv`, 10 faits P4 écrits par le
  test avec la forme de `Journal.ecrire`), pas sur une tâche du jeu `reflexion-v3` (il faudrait l'environnement de la réflexion et son module gelé).
- `version_nodes_with_name` avec `within` coûte plus que sans (340 µs contre 220 µs pour « self » : la remontée de 8 585 nœuds) : une descente du
  sous-arbre ferait mieux pour un texte fréquent (déjà noté au rapport D152).
- `VersionNames::span_of` lit l'étendue de la base (pas la règle de `version_span`, qui suit les remplacements D78) : un nœud reconstruit par un
  remplacement n'a pas de texte court à travers la version.
- Le branchement côté Cortex (hors commande) : `VoisinageTakalaya` sur `m.version_neighbors` de la base chargée (plus l'archive mmap : les faits de
  la version y sont), `ligne_de_noeud` par le tableau §1 D157, `memes_noms` par `name_keys(…, version=)` + `name_key_of_text`, `branche()` par
  `fork_version`, les faits morts retirés du calque par `version_dead_parts` à chaque `rembobiner`.

## 3. Journal

- 11 h 50 : lecture des rapports F3 §9, F2-corrections §6, P4 §8, du code Cortex (`code_graphe.py`, `code_graphe_erreurs.py`, `environnement.py`)
  et de `lines.rs`, `neighbors.rs`, `version.rs`, `layer.rs`. Vérification du point 4 (le dist a `in_calque_many` ; le gelé non).
- 12 h 00 à 12 h 25 : D155 à D159 codées (lines.rs, version.rs, archive_version.rs, layer.rs, memory, python.rs), T11.87 à T11.92, Python 21 / 21,
  224 tests, clippy 0 ; commit `f8d7501` (takalaya).
- 12 h 25 : première mesure T11.92 : `version_neighbors` 7,0 ms, `version_node_lines` 16,9 ms pour 64 nœuds — le pli relit toute la table
  entrante des types de schéma. Raccourcis du pli pour les nœuds non touchés : 7,0 ms → 113 à 232 µs. Reste 5,2 ms dans `in_slices` de la base
  chargée (le défaut du trait) : `Adj::slices` par dichotomie.
- A/B T11.86 (archive, stdlib) ancien / nouveau en alternance : pas de régression de `node_lines` (§0).
- 12 h 50 : après les deux corrections, un pas = 346 µs (T11.92) ; 224 tests, clippy 0, Python 21 / 21 ; module dist reconstruit ; SPECS partie 27, roadmap pas 25, ce rapport, PLAN-FUSION §5.

## 4. Les commits

- takalaya : `f8d7501` (D155 à D159, le code et les tests) ; `53c28e0` (les raccourcis du pli, `Adj::slices`, T11.92 détaillé), `0b04f67` (SPECS partie 27, roadmap pas 25).
- Cortex : ce rapport et une ligne par décision dans `docs/PLAN-FUSION.md` §5.

## 5. Installation du module (NON faite)

Le module dist est construit : `takalaya/code/target/dist/libtakalaya.so` (sha256 e44438c9662994771bba9ea3207db702fb77dd46f89a882296c3fff0aec24d4b). Deux agents Cortex lisent `poc/data/takalaya/` : rien
n'est installé. Quand plus rien ne lit les bases, depuis `/home/zyx/Documents/Cortex` :

```
cp .venv/lib/python3.13/site-packages/takalaya.so .venv/lib/python3.13/site-packages/takalaya.so.f4f0983-ou-commit-courant   # garder l'ancien
cp takalaya/code/target/dist/libtakalaya.so /tmp/takalaya.so.neuf && mv /tmp/takalaya.so.neuf .venv/lib/python3.13/site-packages/takalaya.so   # atomique
cd poc && ../.venv/bin/python -m pytest tests -q          # attendu : 582 verts
../.venv/bin/python mesures/banc_extracteur.py …          # attendu : écrit juste 28 559
```

`node_lines` rend désormais QUATRE `bytes` (le quatrième, `incoming`, est vide sans `incoming_roles`) : le seul lecteur Python de `node_lines`
aujourd'hui est `tests/python/test_takalaya.py` ; `poc/` ne l'appelle pas encore (le branchement de D150 n'est pas fait). `names`, `name_keys`,
`nodes_with_name`, `incoming_counts` gardent leur forme sans `version=`.
