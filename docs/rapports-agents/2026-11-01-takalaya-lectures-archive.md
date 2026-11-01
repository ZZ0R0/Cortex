# takalaya — les lectures demandées par la base de connaissance de code (D137 à D141), 1er novembre 2026

Agent : Fable (takalaya). Commande : le rapport P2 (`2026-11-01-plan-intelligence-p2-connaissance.md` §6, « ce qu'il faut à takalaya ») : cinq
manques que `poc/connaissance/recherche.py` et `ingerer.py` contournaient avec un index externe (`code-*.index/`, 12 fichiers numpy) et des
ids 64 bits composés à la main. Décisions D137 à D141 dans `takalaya/SPECS-A-CADRER.md` partie 23 et `takalaya/roadmap/11-calques-imbriques.md`
pas 21 (chaque décision avec son cas concret). Rien dans `poc/` ni `CLAUDE.md` n'a été modifié ; le module n'est PAS installé dans le `.venv`.

## 0. Chiffres bruts

- `cargo test` : **206 verts, 21 ignorés** (200 → 206 : T11.68 à T11.72 ; T11.73 ignoré, de performance) ; `cargo clippy` **0** avec et
  sans `--features python` ; `python3 tests/python/test_takalaya.py` **17/17** (16 → 17 : `test_lectures_archive_code`).
- T11.73 (release, `code-stdlib.rkyv`, 330 Mo, 1 004 502 ids, machine à charge 20–25, lecture seule) : ouverture **31 µs** ; index des formes
  **797 859 composés en 656 ms** (653 ns par id), sauvé **19 148 675 octets** (24 par composé) en 26 ms, relu en 28 ms ; `nodes_of_form`
  1,5 µs par requête ; `form_key` à la demande 4,1 µs par composé ; première `search_words` **331 ms** (construit l'index des mots :
  263 553 étiquettes), les suivantes 1,8 ms par mot (limite 50) ; `in_calque_many` 15,7 ms pour 10 000 nœuds (19,6 ms un à un) ;
  `parts_ordered` 3,4 µs par composé.
- Les archives existantes se lisent sans reconstruction (le format `.rkyv` ne change pas ; le seul champ ajouté à la struct est `Skip`) :
  `code-stdlib.rkyv`, `code-cortex.rkyv`, `2wiki-contextes.rkyv` ouverts par le nouveau module ; `2wiki-contextes.rkyv` rechargée (0,69 s)
  puis resauvée (0,73 s) **identique** (sha256 `77cdb015e7a6bc63`, celui de D136).
- Sur la stdlib : la forme de `logger = logging.getLogger(__package__)` (`log.py`, id 197750) a **2 207** composés de même forme dans la base
  (`attribut:contexte` fixé) ; `search_words("logger", 8)` rend `LOGGER` (`_base.py`), `Logger` (`logging/__init__.py`), `logger`
  (`base_events.py`, `base_subprocess.py`, `log.py`, `proactor_events.py`).

## 1. Les cinq décisions et leur API Python

Le code générique est dans `takalaya/code/src/form.rs` (neuf) : chaque fonction lit la base chargée ou l'archive par le trait `Read`, et les
noms et étendues par le trait `Names` ; la façade (`Takalaya`), l'archive (`Archive`) et les archives réunies (`Archives`) appellent les
mêmes fonctions, donc répondent pareil (vérifié id par id dans T11.69).

### D137 — `Archives` porte les lectures de calque

Toutes dans la base de l'id, résultats en ids globaux `base << 40 | id` : `calque_parent`, `calque_path`, `calque_type`,
`calque_members(calque, type_node=None)`, `is_in_calque`, `in_calque_many`, `resolve_name`, `resolve_name_in`, `resolve_name_as`,
`denotations`, `denotations_in` (l'union des bases, triée), `span` (le fichier globalisé), `span_line`, `source`, `render_node`,
`links_in_family`, `sources_in_family`, `weight_in_family`, `callers`, plus `parts_ordered`, `form_key`, `form_leaves`, `form_index`,
`search_words`.

**Découvert en codant** : les rôles et types d'un schéma (`fonction`, `appel`, `argument#1`, `attribut:contexte`) ne sont PAS accordés par le
nom par D60 (ils sont des dénotations de portée dans `schéma:python`, pas des entrées de la table 0) : `fonction` a l'id 140 dans
`code-stdlib` et un autre dans `code-cortex`. Décidé : une entrée de schéma passée en argument est traduite par son nom dans la base lue
(`localize_entry` : nom, nature rôle/type, schéma racine de son chemin → `schema_entry` dans la base visée). `recherche.py` peut donc
résoudre `fonction` une fois (dans la base 0) et le passer à toutes les lectures. Un type RENDU garde l'id de sa base (comparer par `name`).

### D138 — La forme : `form_key`, `form_leaves`, `FormIndex`

- `form_key(compound, fixed_roles) -> int | None` : la clé de 64 bits de la forme (type, rôles rangs compris, forme des parties, à toute
  profondeur ; une feuille = □ sauf les rôles fixés dont la VALEUR entre dans la clé ; un calque en partie = « calque » + son type ; `dans`
  et `octet` ne comptent pas). Empreinte des NOMS (FNV-1a + fmix64, écrite dans takalaya) : la même clé dans deux bases dont les ids
  diffèrent. `fixed_roles` : la liste des attributs fermés que Cortex choisit (`attribut:contexte`, `attribut:sorte`, `attribut:résolution`,
  `attribut:opérateur`…) — takalaya ne distingue pas un attribut fermé d'un nom (tous deux des notions ; pas de règle `parmi` dans le schéma
  Python).
- `form_leaves(compound, fixed_roles) -> list[int]` : les feuilles libres dans l'ordre du texte (le vecteur comparé « à au plus 2 feuilles
  près »). Exemple stdlib : l'appel `logging.getLogger(__package__)` avec `contexte` fixé → `[logging, getLogger, __package__, interne]`
  (`interne` : `attribut:résolution`, à fixer aussi si on ne veut pas le compter).
- `form_index(fixed_roles) -> FormIndex` sur `Takalaya` et `Archive` (le GIL relâché) ; `FormIndex.key_of(n)`, `.nodes_of_form(key, limit=None)`
  (par id croissant), `.count_of_form(key)`, `len()`, `.fixed_role_names()`, `.save(path)`, `FormIndex.open(path)` (fichier `TKFORM01`,
  déterministe, 24 octets par composé — à ranger en `code-stdlib.rkyv.formes` à côté de la base). Sur `Archives` : `form_index` →
  `FormIndexes` (`.nodes_of_form` en ids globaux de toutes les bases, `.key_of`, `.base_count()`, `.save([paths])`, `FormIndexes.open([paths])`).
- Deux formes de P2 : la forme du SOUS-ARBRE entier est `form_key` ; la forme « à un niveau » (le nœud, chaque enfant par son empreinte) se
  recompose avec `parts_ordered` + `form_key` des enfants.

### D139 — `search_words(word, limit=None)`

Sur les trois classes : `[(calque | None, nœud, nom)]` dont un nom contient le mot au sens de `words_of` (casse de chameau, `_`, `.`, chiffres,
lettres accentuées ; plus le nom entier : « getlogger » trouve `getLogger`) ; tri (longueur du nom, nom, portée avant base, calque, nœud) ;
mot vide → `[]` ; un morceau n'est pas un préfixe. L'index des mots se construit au premier appel (archive : `OnceLock`, l'ouverture reste à
~0 ms ; base chargée : refait quand des étiquettes s'ajoutent). Le découpage est celui de `ingerer.mots_de` (même regex en esprit, plus les
lettres non ASCII).

### D140 — `parts_ordered(compound)`

`parts()` ne change pas (la table est triée par clé, D127/D128 ; l'ordre d'écriture n'est gardé nulle part et le squelette est l'identité du
composé, D42). `parts_ordered` : les parties dont l'étendue est dans celle du composé, triées par (début, fin, rôle, nœud), puis les autres
(`dans`, `octet`, notions sans étendue) dans l'ordre des clés ; un composé sans étendue → `parts()`. C'est exactement ce que `recherche.py`
refait à la main (tri par `span`).

### D141 — `is_in_calque` et `in_calque_many(nodes, calque)`

`is_in_calque(node, calque)` exposé sur `Archive` et `Archives` (transitif par `dans`) ; `in_calque_many` : un verdict par nœud, un mémo par
chaîne de parents ; sur `Archives`, un nœud d'une autre base que le calque est dehors. Remplace le filtre par contiguïté des ids.

## 2. Tests

- Rust, `takalaya/code/tests/archive_lectures.rs` : une base de code comme l'analyseur l'écrit (schéma, projet, `log.py` avec son texte, deux
  appels de même forme, une fonction, une lambda, `other.py`), et sa jumelle dont le schéma est déclaré dans l'ordre inverse (tous les ids
  diffèrent) ; T11.68 `parts_ordered` (ordre du texte, archive, prose sans étendue, lambda en partie, deux archives), T11.69 formes (clés,
  feuilles, cible/objet, lambda, archive id par id, index, limite, sauvé/relu identique octet pour octet, fichier absent → `Io`, faux ou
  tronqué → `Corrupt`, deux bases → même clé, `FormIndexes`), T11.70 `words_of` (12 cas) et `search_words` (mot vide, casse, nom entier, préfixe
  refusé, base vivante qui reçoit un nom, deux archives), T11.71 `in_calque_many` (racine, soi-même, id inconnu, liste vide, autre base),
  T11.72 `Archives` (parent, chemin, type, membres avec le type de l'autre base, `resolve_name*`, dénotations, étendues, texte, `render_node`,
  liens avec le rôle de l'autre base, `callers`, base 0 identique à la vue seule), T11.73 perf (ignoré).
- Python, `test_takalaya.py::test_lectures_archive_code` : les mêmes lectures à travers le pont sur `Takalaya`, `Archive`, `Archives`,
  `FormIndex` sauvé et relu, `FormIndexes`.

## 3. Installation du module (à faire au point convenu, pas maintenant)

Le `.so` construit : `/home/zyx/Documents/Cortex/takalaya/code/target/dist/libtakalaya.so` (profil `dist`, LTO, allocateur système ; aussi copié
en `takalaya/code/tests/python/takalaya.so` pour le test). Quand plus rien ne lit `poc/data/takalaya/` :

```
cp /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so.5c0eeda
cp /home/zyx/Documents/Cortex/takalaya/code/target/dist/libtakalaya.so /home/zyx/Documents/Cortex/.venv/lib/python3.13/site-packages/takalaya.so
```

Vérifications après : `cd poc && ../.venv/bin/python -m pytest tests -q` (591 verts attendus), le banc (`poc/mesures/banc_extracteur.py`,
28 559 écrits justes attendus), `2wiki-contextes.rkyv` rechargée puis resauvée identique (déjà vérifié ici avec le `.so` de `target/dist` :
sha256 `77cdb015e7a6bc63`). Aucune base à reconstruire.

## 4. Ce qui reste

- D137 : un seul id global pour une entrée de schéma dans `Archives::open` (aujourd'hui traduite par le nom à chaque lecture ; un type rendu
  garde l'id de sa base). Demande une clé (nom, nature) à cause des homonymes de D76.
- D138 : la distinction attribut fermé / nom est à la charge de l'appelant (`fixed_roles`) ; une règle `parmi` dans le schéma Python la
  rendrait lisible par takalaya. L'index n'est pas encore écrit par `ingerer.py` à côté des bases (`code-*.rkyv.formes`) : 0,66 s par million
  d'ids à la demande en attendant.
- D139 : 1,8 ms par mot pour des mots très fréquents (« self », « x » : des milliers de résultats triés avant la troncature) ; un tri partiel
  (les `limit` premiers) ferait mieux.
- `recherche.py` et `ingerer.py` (Cortex, P2) à brancher sur ces lectures après l'installation du module : retirer `places.npy`, `mots.npy`, le
  tri par `span`, `plage_du_projet`.
