# takalaya — les lectures demandées par les agents P2, P1 et P3 (D137 à D146), 1er novembre 2026

Agent : Fable (takalaya). Commande : le rapport P2 (`2026-11-01-plan-intelligence-p2-connaissance.md` §6, « ce qu'il faut à takalaya ») : cinq
manques que `poc/connaissance/recherche.py` et `ingerer.py` contournaient avec un index externe (`code-*.index/`, 12 fichiers numpy) et des
ids 64 bits composés à la main. Décisions D137 à D141 dans `takalaya/SPECS-A-CADRER.md` partie 23 et `takalaya/roadmap/11-calques-imbriques.md`
pas 21 (chaque décision avec son cas concret). Rien dans `poc/` ni `CLAUDE.md` n'a été modifié ; le module n'est PAS installé dans le `.venv`.

Deuxième vague, le même soir (commande reçue en cours de route) : D142 et D143 pour l'agent P1 (`visible_names`, un nom créé dans une
version), D144 à D146 pour l'agent P3 (`nodes_at`, versions sur une `Archive`, `visible_names` avec un trou) — partie 24 de
`SPECS-A-CADRER.md`, pas 22 de la roadmap. D145 est estimé, non codé ; D143 est partiel (le mécanisme existe, l'inférence par le type est
proposée).

## 0. Chiffres bruts

- `cargo test` : **208 verts, 21 ignorés** (200 → 208 : T11.68 à T11.72, T11.74, T11.75 ; T11.73 ignoré, de performance) ; `cargo clippy`
  **0** avec et sans `--features python` (et `--tests`) ; `python3 tests/python/test_takalaya.py` **17/17** (16 → 17 :
  `test_lectures_archive_code`, qui couvre D137 à D144 et D146).
- T11.73, deuxième passe (release, `code-stdlib.rkyv`) : `visible_names` depuis la fonction `getLogger` de `logging/__init__.py` :
  **267 noms** visibles, première fois **40 ms** (construit l'index portée par calque), ensuite **136 µs par nœud** ; `nodes_at`
  première fois **50 ms** (construit l'index par fichier), ensuite **1,3 µs** par requête ; les chiffres de la première passe ci-dessous
  retrouvés à ±10 % (index des formes 699 ms, `search_words` 340 ms puis 1,7 ms).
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

### D142 — `visible_names(from_node, excluded=None)` et `version_visible_names(version, from_node, excluded=None)`

Tous les noms que `resolve_name` trouverait depuis un nœud, en une lecture et dans son ordre : étage par étage (le même parcours que
`resolve_scoped` : calque puis importés, étages cachés par `invisible_depuis` sautés, arrêt après `puis`), dans un étage par (nom, nœud) ;
un nom déjà vu cache les suivants (le `logger` de la fonction cache celui du fichier). Résultat `[(nom, nœud, calque)]`. P1 remplace
ses 10 à 20 `version_calque_members` par un appel. Un index inverse neuf (`Symbols::scoped_by_calque`, non sauvé, refait à `load` ; sur
l'archive un `OnceLock`). À travers une version : les noms dénotés par la version, les retraits, les calques déplacés, ses règles. Les
mots de la base entière (prose, natifs non rangés) n'y sont pas. Sur `Takalaya`, `Archive`, `Archives` ; la version sur `Takalaya`.

### D143 — un nom créé dans une version (partiel)

Testé (T11.74) : `version_occurrence_in` d'un `nom{attribut:nom: «logging»}` dans la fonction, puis `version_denote_in_calque(v, fonction,
"logging", nœud)` → `version_resolve_name(v, "logging", fonction)` rend le nœud neuf, `version_visible_names` l'a à l'étage de la fonction,
il cache le nom de la base, et `fold_into` le passe dans la base. **Ce que P1 doit faire : appeler `version_denote_in_calque` après la
création du `nom_importé`** (c'est ce que `poc/code_python/portee_neuve.py` fait pour chaque variable neuve, lignes 100 et 162). Sans
dénotation, `version_resolve_name` rend la notion de la base (recherche ouverte) ou rien (fermée par `puis`) : takalaya ne sait pas quel
rôle nomme un type (`attribut:nom` est aussi porté par un `nom` en lecture, qui ne lie rien). L'inférence par le type demande un office
réservé neuf (« le rôle qui nomme ») : un id réservé de plus décale les ids de toutes les bases (une bascule comme D61) → proposé pour le
prochain changement de format, pas codé.

### D144 — `nodes_at(file_calque, start, end)`

Les nœuds dont l'étendue est exactement (début, fin) dans le fichier, par id croissant (une instruction-expression et son expression :
les deux). Base chargée : `spans_in(fichier)` filtré ; archive : index fichier → étendues triées au premier appel (50 ms sur la stdlib),
puis 1,3 µs. Sur les trois classes.

### D145 — des versions posées sur une `Archive` (estimé, non codé)

Une version est déjà une copie sur écriture (`Layer` = deux `Memory` creuses, lues par `Fold` par-dessus la base) ; `Fold` prend
`&Memory`, il faudrait `&dyn Read` (l'archive implémente `Read`), puis rendre génériques les tables hors `Memory` que les écritures
touchent (ids neufs depuis `allocated()` ou ids propres D112, la portée archivée par un trait, textes et étendues, règles par
`schema::uncached`) ; `fold_into` n'a pas de sens (lecture seule). Environ la moitié des ~60 fonctions `version_*` à rendre génériques :
une journée. Gain : ouvrir en 30 µs au lieu de ~5 s et 0 octet résident au lieu de ~2 Go par base de 1,8 Go, un processus par cœur sur la
même base. À décider avec l'utilisateur.

### D146 — `visible_names` avec exclusion d'un sous-arbre

Le paramètre `excluded` (liste de calques ou nœuds) : les étages dans un sous-arbre exclu ne sont pas lus, les nœuds liés qui y sont ne
sont pas visibles, le nom est pris à l'étage suivant (le trou : `visible_names(getLogger, [getLogger])` perd `name` et le `logger` local,
retrouve le `logger` du fichier).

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
  `FormIndex` sauvé et relu, `FormIndexes` ; D142 à D146 : `visible_names` (base, archive, archives, trou), `version_visible_names` (un
  `nom` créé et dénoté dans la version, le trou), `nodes_at` sur les trois classes.
- T11.74 (D142, D143, D146) : la fonction lie `name` et un `logger` local ; la liste attendue nom par nom, chaque (nom, nœud) vérifié par
  `resolve_name` ; le fichier, une notion, un id inconnu ; les trous (la fonction, la lambda, le projet) ; l'archive, une base rechargée
  (l'index refait), deux archives ; la version : avant la dénotation (la notion de la base), après (le nœud neuf, l'ombre, le trou, une
  version inconnue → erreur), après `fold_into`. T11.75 (D144) : étendues exactes, contenante refusée, autre fichier, id inconnu, la lambda,
  l'archive id par id, deux archives.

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

- D143 : l'inférence du nom par le type (office réservé `office_nom`) au prochain changement de format ; en attendant P1 appelle
  `version_denote_in_calque`.
- D145 : les versions sur une `Archive` — estimé une journée, à décider.
- D142 : 136 µs par appel sur la stdlib (267 noms copiés et triés) ; un tri partiel ou un rendu par étage si P1 en a besoin plus vite.

- D137 : un seul id global pour une entrée de schéma dans `Archives::open` (aujourd'hui traduite par le nom à chaque lecture ; un type rendu
  garde l'id de sa base). Demande une clé (nom, nature) à cause des homonymes de D76.
- D138 : la distinction attribut fermé / nom est à la charge de l'appelant (`fixed_roles`) ; une règle `parmi` dans le schéma Python la
  rendrait lisible par takalaya. L'index n'est pas encore écrit par `ingerer.py` à côté des bases (`code-*.rkyv.formes`) : 0,66 s par million
  d'ids à la demande en attendant.
- D139 : 1,8 ms par mot pour des mots très fréquents (« self », « x » : des milliers de résultats triés avant la troncature) ; un tri partiel
  (les `limit` premiers) ferait mieux.
- `recherche.py` et `ingerer.py` (Cortex, P2) à brancher sur ces lectures après l'installation du module : retirer `places.npy`, `mots.npy`, le
  tri par `span`, `plage_du_projet`.
