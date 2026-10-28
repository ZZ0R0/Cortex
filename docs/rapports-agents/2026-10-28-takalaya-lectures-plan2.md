# takalaya : les lectures qui manquent au plan 2 (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §13.7 (ce qui manque à takalaya, consigné par le chantier du plan 2) ; le rapport du plan 2 :
`docs/rapports-agents/2026-10-28-plan2-calques.md`. Code : takalaya, arbre de travail `/home/zyx/Documents/takalaya-plan2` (branche
`plan2`, partie de `origin/main` 8792818, rebasée avant chaque push vers `main` ; retiré à la fin). Décisions : `takalaya/SPECS-A-CADRER.md`
partie 21 (D133, D134). Tests Rust : `code/tests/rendu.rs` (T11.64, T11.66), `code/tests/calques.rs` (T11.65). Pont Python :
`code/src/python.rs`, test `test_lectures_plan2` de `code/tests/python/test_takalaya.py`. **Le module du `.venv` de Cortex n'est PAS
remplacé par cet agent ; `poc/data/code_python/v3/takalaya.so` non plus. Le commit qui contient les lectures : takalaya `3b4b529`
(code et tests) ; `51bc74f` (mesures dans la spec, roadmap) — tout module construit depuis `51bc74f` ou après les a.**

Ce que le plan 2 relève (§13.7), rappelé :

- **la ligne d'un fait** : la base à deux calques de Cortex (`poc/data/calques/code-et-tests.rkyv`, 158 Mo, 491 044 ids : le code de
  `poc/` et le calque `résultats pytest`) écrit chaque fait par le gabarit de son type (la règle `rendu`, D87). Exemple réel, un des 484
  faits du calque `résultats pytest` : `tests/test_apercu.py::test_echantillon_a_graine_fixe : réussi (pytest, version 0)`. Ce rendu,
  `render_rules`, n'existait que sur la base chargée (`Takalaya.load`, 0,3 s par le pont) ; sur une archive (le fichier ouvert par mmap,
  `Archive.open`, 38 µs, rien de chargé), Cortex écrivait les parties à la main (`Lecteur.ligne_de_fait`, `poc/intellect/requetes.py`).
- **les calques racines** : `resolve poc/ingestion/dates.py` part d'un calque sans parent (une **racine** : sur cette base `cortex-poc`,
  `résultats pytest`, `schéma:python`, `schéma:exécution`). Pour les trouver, `Lecteur.racines` appelait `calque_type`, `calque_parent`,
  `is_compound`, `name` sur chacun des 491 044 ids.
- **`exits` et `open_version(…, own_ids=True)`** : absents du module du `.venv` (6d9d00b), présents dans takalaya depuis ede3324.

## 1. Les chiffres bruts

- **D133, `render_rules` sur l'archive.** Sur la base à deux calques réelle, pour **chacun des 491 043 ids**, le texte (ou l'erreur)
  rendu par l'archive est **identique** à celui de la base chargée (T11.66) : 489 403 textes, 1 640 refus (nœuds sans gabarit ni nom).
  Une ligne de fait, par le pont Python (les 484 faits de `résultats pytest`) : **base chargée 4,7 µs, archive 6,1 µs** ; en Rust (20 666
  composés sans étendue rendus sur une ligne) : 2,9 µs / 4,7 µs. Tous les ids en Rust : 27,7 s base, 31,5 s archive (les fichiers entiers
  dominent).
- **D134, `root_calques`.** 4 racines, la même liste que le parcours de tous les ids, sur la base et sur l'archive. Par le pont Python :
  **base 4,8 ms, archive 3,8 ms** (médiane de 5 appels) contre **128 ms / 151 ms** pour le parcours de `Lecteur.racines` en Python. En Rust,
  premier appel : 4,4 ms / 11,2 ms ; le parcours des ids en Rust : 42 ms.
- **Le chemin existant ne ralentit pas** (le moteur de rendu devenu générique) : `render_rules` de tous les ids et `render_node` d'un id sur
  cinq sur la base chargée, l'ancien module (8792818) et le neuf lancés en même temps sur deux cœurs, trois passes : neuf / ancien 1,011,
  1,015, 1,011 (render_rules) et 1,006, 1,015, 1,014 (render_node) ; l'ancien contre lui-même dans les mêmes conditions : 1,013 et 1,023.
  Tests de performance (T11.34, T11.44, T2.19, T8.7, T5.7), trois passes en alternance avec 8792818 : dans le bruit (T11.34 médianes
  3,98 / 3,90 µs ; T11.44 24,3 / 23,4 µs ; T2.19 ingestion 376 / 362 ms ; T8.7 pli 5,6 / 4,4 ms ; T5.7 22,2 / 21,7 µs ; charge 17 à 20).
- **Vérifications** : `cargo test` 197 verts, 0 échec, 19 ignorés (195 avant) ; clippy 0 avec et sans `--features python` ;
  `test_takalaya.py` 16/16 (dont `test_lectures_plan2`, neuf, et `test_reflexion`, qui couvre déjà `exits` et `own_ids`).
- **`exits` et `open_version(own_ids=True)`** : présents au pont depuis ede3324, rien à ajouter (§2.4). Par le pont, sur la base réelle :
  `exits` 1,0 µs par nœud sur la base chargée, 2,1 µs sur l'archive, mêmes sorties sur 201 nœuds.

## 2. Le détail

### 2.1 D133 — le rendu lu dans l'archive

Ce qui change : le moteur de rendu (`Renderer`, `code/src/render.rs`) lisait la base par deux références fixes, `&Takalaya` (les noms,
le cache des règles résolues, la lecture des gabarits) et `&Memory` (les liens, les étendues, le texte source). Il lit maintenant une base
par un trait, `RenderBase` (le nom affiché, l'étendue et le texte source, les sources d'un nœud dans une famille, la règle `rendu` résolue
d'un type, l'entrée d'un schéma par nom et nature), avec deux implémentations : `Takalaya` (inchangée : le cache des règles résolues) et
`ArchivedView` (l'archive : les mêmes lectures dans le fichier ; la règle `rendu` d'un type par `schema::resolve`, gardée par le moteur une
fois par type et par appel). Le moteur est générique (monomorphisé) : aucun appel virtuel ajouté sur la base chargée.

Ce que l'archive ne fait pas : une version. Une archive est en lecture seule ; `Archive.render_rules(node, version=None)` a la même
signature que `Takalaya.render_rules`, donc `Lecteur.ligne_de_fait` (qui appelle `self.b.render_rules(f, None)` quand `hasattr(self.b,
"render_rules")`) prend désormais le chemin de takalaya sur une archive sans changer une ligne ; un numéro de version lève `TakalayaError`
(« aucune version ouverte sous le numéro N »).

Ajouté avec : `ArchivedView::schema_entry` (l'entrée d'un schéma par nom et nature, lue dans le fichier : ce que la lecture d'un gabarit
demande) ; `ArchivedView::render_node` (le texte d'un nœud tel que l'archive le garde : son texte source s'il a une étendue, sinon son
gabarit) ; `Archives::render_rules` (plusieurs archives : le fait est écrit par les gabarits de sa base).

### 2.2 D134 — les calques racines

`root_calques()` : les calques sans parent, triés par id. Le mécanisme : chaque calque porte l'arête `est→ calque` (D63) ; la table
entrante de `calque` donne tous les calques (sur la base réelle : les fichiers, les fonctions, les classes, les types des schémas…) sans
regarder les autres ids ; on garde ceux dont `calque_parent` ne rend rien. L'ordre ne dépend que des ids (déterministe). Le coût suit le
nombre de calques, pas le nombre d'ids.

Ce que Cortex garde à sa charge : `Lecteur.racines` filtre en plus « a un type, n'est pas un composé, a un nom, a des membres »
(`est_conteneur`) ; sur cette base les 4 racines de takalaya passent les trois premiers filtres (vérifié : même liste que le parcours).

L'index nom → calque (pour `resolve <chemin>`) n'est pas ajouté : avec la liste des racines, `Lecteur.par_chemin` fait un `resolve_name`
par morceau du chemin depuis chacune des 4 racines, ce qui ne parcourt plus aucun id.

### 2.3 Les mesures

Les chiffres du §1. Méthode : T11.66 (`TAKALAYA_BASE_REELLE=…/code-et-tests.rkyv cargo test --release --test rendu -- --ignored
--nocapture t11_66`) pour l'égalité et les temps en Rust ; un banc hors des dépôts (`/home/zyx/Documents/takalaya-plan2-cible/banc`,
supprimé) construit contre l'ancien et le neuf, lancés en même temps sur les cœurs 20 et 21 (`taskset`), cœurs échangés à la deuxième passe ;
un script Python sur le module construit (`.so` copié dans un dossier à part, pas dans le `.venv`) pour les temps par le pont.

### 2.4 `exits` et `open_version(own_ids=True)` : vérifiés, rien à ajouter

- `Takalaya.exits(node, version=None, limit=None)` et `Archive.exits(node, limit=None)` : au pont depuis ede3324 (D116) ; couverts par
  `test_reflexion` (base, version, archive). `Archives` n'a pas `exits` : le plan 2 ne lit pas plusieurs archives, rien ajouté.
- `Takalaya.open_version(calque=None, own_ids=False)`, `version_has_own_ids`, `fold_into_ids` : au pont depuis ede3324 (D112) ; essayé sur
  la base réelle (`open_version(résultats, own_ids=True)` → version 0, `version_has_own_ids` vrai). Une archive n'a pas de version : sans
  objet.
- Ce qui manque au plan 2 est donc seulement le module du `.venv` (6d9d00b). Remarque pour Cortex : `exits` rend un rôle de rang par
  son id (`corps#1`, `corps#2` séparés) ; `Lecteur.sorties` les regroupe (`corps`) : à faire par `general_role` côté Cortex.

## 3. Ce qui reste

- **Installer un module ≥ `51bc74f` dans le `.venv`** (l'autre agent, au point convenu) ; alors `deux_calques.charger` peut ouvrir
  `Archive.open` au lieu de `Takalaya.load`, `Lecteur.racines` appeler `self.b.root_calques()` puis ses filtres, et `Lecteur.sorties`
  appeler `exits`. Côté Cortex, rien n'est modifié par cet agent.
- `render_rules` d'une archive coûte 1,4 µs de plus par ligne que sur la base chargée (la règle `rendu` résolue à chaque appel, pas de
  cache dans l'archive) : sans effet mesurable pour le plan 2 ; un cache serait à ajouter si un usage rend des millions de lignes.
- `root_calques` se calcule à chaque appel (pas de liste rangée dans le fichier : le format ne change pas) ; Cortex le garde une fois
  (`self._racines`).

## 4. Les commits

- takalaya `3b4b529` — Étape 11, pas 19 (D133, D134) : `render.rs` (`RenderBase`, `compile_template` générique, `ArchivedView::render_rules`,
  `render_node`), `archive.rs` (`schema_entry`, `root_calques`, `Archives::root_calques`, `Archives::render_rules`), `calque.rs` (`roots`,
  `Takalaya::root_calques`), `schema.rs` (`has_entry_nature`), `python.rs`, tests T11.64, T11.65, T11.66, `test_lectures_plan2`.
- takalaya `51bc74f` — les mesures de D133 dans la spec, roadmap 11 pas 19.

**Les noms Python exacts** :

| lecture | `Takalaya` | `Archive` | `Archives` |
|---|---|---|---|
| ligne d'un fait / nœud par ses règles | `render_rules(node, version=None)` (existait) | `render_rules(node, version=None)` (neuf ; un numéro lève `TakalayaError`) | `render_rules(node, version=None)` (neuf, id global) |
| texte d'un nœud | `render_node(node, version=None)` (existait) | `render_node(node, version=None)` (neuf) | — |
| calques racines | `root_calques()` (neuf) | `root_calques()` (neuf) | `root_calques()` (neuf, ids globaux) |
| sorties d'un nœud | `exits(node, version=None, limit=None)` (D116) | `exits(node, limit=None)` (D116) | — |
| version à ids propres | `open_version(calque=None, own_ids=False)`, `version_has_own_ids`, `fold_into_ids` (D112) | — | — |
