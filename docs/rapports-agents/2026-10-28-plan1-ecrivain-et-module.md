# Plan 1 — MOY.2, l'écrivain de Cortex sur `write_batch`, le module du `.venv` (28 octobre 2026)

Agent : optimisation (plan 1 de `docs/PLAN-REFLEXION.md`, priorité de l'utilisateur). Trois tâches : (1) le défaut MOY.2 de takalaya
(déterminisme du fichier) ; (2) l'écrivain de l'ingestion de Cortex sur `write_batch` (D129) ; (3) le module takalaya du `.venv` mis à
jour au `main` final. Fichier tenu au fil du travail.

## 0. Chiffres bruts

| tâche | état | résultat |
|---|---|---|
| 1. MOY.2 | **fait** (takalaya `8792818`, D132) | MOY.2 vert ; T12.4 (neuf, échoue avant : 3 674 octets différents) ; T12.5 sur fichiers réels ; 195 tests verts, clippy 0 ×2, Python 15/15 |
| 2. écrivain `write_batch` | en cours | — |
| 3. module du `.venv` | à faire | — |

## 1. MOY.2 — une base chargée puis resauvée ne donnait pas le même fichier (takalaya D132)

**Ce que dit MOY.2.** Le test `moyeux_deterministe` (`code/tests/moyeux.rs`) construit deux fois la base à moyeux (200 000 événements),
les sauve (a, b), recharge a et le resauve (c) ; il exige a = b = c octet pour octet. a = b passait ; a = c échouait (« chargé puis
resauvé : un autre fichier »), sur `b27fd17` déjà.

**La cause (trouvée par une sonde : aller-retour save → load → save sur des bases de plus en plus remplies).** Base neuve : identique ;
50 mots internés : identique ; **5 000 mots : 995 304 octets des deux côtés, 10 046 octets différents** ; 3 000 événements : 121 octets
différents. Le mécanisme : rkyv écrit un `HashMap` dans l'ordre où il l'itère (`self.iter()`), et range chaque entrée dans la table
archivée (une table de hachage « suisse ») à la première case libre de sa suite de sondage — la case d'une entrée dépend donc des entrées
écrites avant elle, et les chaînes (hors ligne) sont écrites dans cet ordre. L'ordre d'itération d'une table en mémoire dépend de son
histoire : la base construite a inséré ses 5 000 mots dans l'ordre de l'ingestion, en agrandissant la table par doublements ; la base
rechargée crée la table à sa taille finale (`with_capacity(5000)`) et insère dans l'ordre des cases de la table archivée. Deux entrées
qui se disputent une case la prennent dans un ordre différent : même contenu, autre ordre d'itération, autre fichier. Ce n'est ni un
champ non sauvé, ni un cache, ni l'alignement : les tables de hachage, et elles seules (la sonde passe à 0 octet différent une fois
corrigées).

**La correction.** `takalaya/code/src/sorted.rs` : un adaptateur rkyv, `Sorted`, posé (`#[rkyv(with = Sorted)]`) sur les 21 tables de
hachage sauvées (7 dans `Symbols`, 12 dans `Memory` — `traits` a `SortedOfSorted`, ses valeurs sont des tables —, le magasin creux
`NodeStore::Sparse`, les alias du jour). À l'écriture, les entrées sont triées par (empreinte de la clé, clé) puis passées à
`ArchivedHashMap::serialize_from_iter`, la fonction que rkyv appelle lui-même pour un `HashMap` (même facteur de charge 7/8). L'empreinte
est celle que la table archivée calcule (`rkyv::hash::hash_value::<K, FxHasher64>`) : la comparaison porte sur un entier rangé dans le
tableau trié, sans aller lire la clé dans la table. La relecture ne change pas.

**Le format ne change pas** (le type archivé est le même) : un fichier écrit avant D132 se lit par `load` et `ArchivedView::open`.
**Les octets changent** : un même contenu sauvé avant et après D132 donne deux fichiers de même taille, d'octets différents. Conséquence
pour Cortex (tâche 3) : une base reconstruite avec le module D132 ne sera pas `cmp`-identique à une canonique écrite avant ; elle le sera
à la canonique chargée puis resauvée par le module D132.

**Vérifications.**
- MOY.2 (200 000 événements) : trois fichiers identiques, 70 489 536 octets.
- T12.4 `save_load_save_same_bytes` (neuf, `code/tests/determinisme.rs`) : une base qui remplit chaque table (deux langues et leurs formes,
  noms dans des calques, composés, nombres, traits, jours, provenances, surfaces, motifs, étendues et textes sources, alias) : deux
  constructions, un rechargement resauvé, un second : quatre fichiers identiques. Sur `main` d'avant (arbre détaché, le même test copié) :
  **échoue, 3 674 octets différents** sur 2 201 352.
- T12.5 `save_load_save_real_file` (ignoré ; fichier donné par `TAKALAYA_BASE_REELLE`) : `poc/data/code_python/v3/cortex-poc.rkyv`
  (191 501 072 octets) et `poc/data/takalaya/2wiki-contextes.rkyv` (264 165 208 octets) : resauvés (taille égale, octets différents de
  l'original, écrit avant D132), puis rechargés et resauvés : **identiques**. Les fichiers de `poc/data/` sont lus seulement ; les sorties
  sont dans le dossier temporaire de la session.
- `cargo test` : 195 passés, 0 échec, 18 ignorés ; `cargo clippy --all-targets` 0 avec et sans `--features python` ;
  `tests/python/test_takalaya.py` 15/15.

**Le coût** (base à moyeux, 600 000 événements, 820 637 nœuds, fichier 204,9 Mo). Le tri : `skeletons` (612 031 clés) ~19 ms,
`by_string` (208 520 chaînes) ~22 ms, `of_notion` (208 605) ~7,5 ms. `save` vers `/dev/shm`, minimum de 15 sauvegardes, trois tours en
alternance avec `main` d'avant (charge 18 à 26) : avant 466 / 448 / 401 ms, après 508 / 476 / 487 ms (**+5 à +20 %, ~+50 ms**) ; pic de
mémoire de `save` +24 → +48 Mo (le tableau trié de la plus grande table). `load`, `ArchivedView`, l'écriture : inchangés (le code n'est pas
touché). Un premier essai trié par la clé seule coûtait 62 ms sur les 208 520 chaînes (une lecture de la chaîne dans la table à chaque
comparaison) : d'où l'empreinte. Ce coût est le prix du déterminisme (exigence de l'utilisateur) ; il n'est pas compensé ailleurs.

**Numéro.** D131 était pris entre-temps par le chantier du rendu (une liste coupée à une largeur, `5a54164`) : la décision est **D132**
(`takalaya/SPECS-A-CADRER.md`, partie 19 ; roadmap 12, pas 11).

## Commits

takalaya : `8792818` (D132, MOY.2).
