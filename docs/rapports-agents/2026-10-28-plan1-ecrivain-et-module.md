# Plan 1 — MOY.2, l'écrivain de Cortex sur `write_batch`, le module du `.venv` (28 octobre 2026)

Agent : optimisation (plan 1 de `docs/PLAN-REFLEXION.md`, priorité de l'utilisateur). Trois tâches : (1) le défaut MOY.2 de takalaya
(déterminisme du fichier) ; (2) l'écrivain de l'ingestion de Cortex sur `write_batch` (D129) ; (3) le module takalaya du `.venv` mis à
jour au `main` final. Fichier tenu au fil du travail.

## 0. Chiffres bruts

| tâche | état | résultat |
|---|---|---|
| 1. MOY.2 | **fait** (takalaya `8792818`, D132) | MOY.2 vert ; T12.4 (neuf, échoue avant : 3 674 octets différents) ; T12.5 sur fichiers réels ; 195 tests verts, clippy 0 ×2, Python 15/15 |
| 2. écrivain `write_batch` | **fait, le défaut** (`CORTEX_ECRITURE=un_a_un` pour le témoin) ; l'écriture par lots d'ids D101 (`CORTEX_ECRITURE_PAR_LOTS=1`) retirée | 2wiki-contextes et 2wiki-tout à 40 ouvriers : **`cmp` = canoniques** ; séquentiel nommé = séquentiel un à un (`cmp`) ; rapports identiques hors durées, mémoire, `notions_internees`, `roles` ; 2wiki-tout : écriture 69,4 → 49,7 s (−28 %), passe 2 101 → 77 s ; 2wiki-contextes : écriture 10,2–13,0 → 8,1–11,5 s (−11 à −22 %, 3 tours alternés) |
| 3. module du `.venv` | **fait, 28 octobre 09 h 57, puis 10 h 21 (takalaya `51bc74f`, les lectures du plan 2)** | d'abord takalaya `8792818` (`--profile dist --features python`, allocateur système), l'ancien en `takalaya.so.6d9d00b` ; format inchangé : lectures identiques (snapshot, `to_text`, 130 144 et 667 405 nœuds lus par l'archive) ; les deux canoniques resauvées par D132 (anciennes en `*.avant-d132.rkyv`) = reconstruction neuve (`cmp`) ; pytest 587 passés ; banc 28 559, verdicts identiques fait par fait ; modèle d'interaction 400 / 400 réponses identiques |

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

## 2. L'écrivain de Cortex sur `write_batch` (takalaya D129)

**Ce que fait l'écrivain aujourd'hui** (`poc/ingestion/vers_takalaya.py`, `Ingestion.appliquer`, mode « un à un ») : les 40 ouvriers de la
passe 2 calculent les opérations de Cortex de chaque document (`("lien", "charles saunders", "alias", "charles joel saunders")`,
`("evenement", "direct", [("agent", "charles brabin"), …], False)`…) ; le processus principal, seul, les décode (`pickle.loads`) et les écrit :
pour chaque mot, il cherche son id dans son cache (`notions`, 319 253 mots sur 2wiki-contextes) ou appelle `intern` ; pour chaque
événement, quatre appels au pont (`allocated`, `event`, `allocated`, `add_provenance`). Les ids sont alloués dans l'ordre des appels : le
même ordre donne la même base.

**Ce qui est codé (derrière `CORTEX_ECRITURE=write_batch`, le défaut reste « un à un » tant que ce n'est pas prouvé).**
- `operations_nommees` (nouveau, dans l'OUVRIER) : traduit les opérations d'un document en opérations de `write_batch` où chaque nœud est
  donné par son NOM : `("accumulate", source, rôle, cible, 1)` ; `("event", verbe, [(rôle, valeur), …], ("in", "doc", titre))` ; une date
  `("cache", "d:1877-05-13", ("quantity", date, ("number", "18770513")))` (le cache de session de takalaya sous le texte de la date, comme
  `dates_cache`) ; la négation `(polarité, non)` en ids ; le titre `("resolve", ("in", "doc", titre))`. Toutes les opérations d'une tâche
  (~1 000 documents) vont dans un seul lot, coupé seulement par un événement de plus de `PARTIES_MAX` parties (un morceau « référence »,
  écrit par le chemin d'avant : découpe ou troncature). Les compteurs qui ne dépendent pas de la base (liens, événements, niés, écartés,
  réflexifs, documents en erreur) sont comptés par l'ouvrier. Les ids fixes d'une base neuve (`date`, `polarité`, `non`) sont donnés aux
  ouvriers à leur lancement (`_init_operations`, `Ingestion.ids_fixes`).
- `Ingestion.ecrire_nommees` (dans l'écrivain PRINCIPAL) : un `write_batch` par lot ; `evenements_distincts` += les événements neufs que
  rend `write_batch` ; un refus retire ce que l'ouvrier avait compté et note le même motif et le même exemple qu'un à un
  (`compter_refus_nomme`, l'exemple d'un événement relu sur les ids déjà résolus, sans allocation).
- le chemin de référence (événement de plus de 8 parties) : ses dates passent par `quantite_date`, qui, en mode nommé, résout
  `("cache", texte, …)` par `write_batch` : le même cache que les lots (sinon une date vue ici puis dans un lot serait comptée deux fois).
- en parallèle, l'écriture se fait dans un fil à part, une tâche à la fois, dans l'ordre : le fil principal décode la tâche suivante
  pendant que `write_batch` écrit, GIL relâché (rapport d'écriture §8.4).
- le rapport : `notions_internees` et `roles` (la taille des caches de l'écrivain un à un, qui n'existent plus) valent `None` ; la ligne
  affichée prend `base.notion_count()`. Ajoutés au rapport du parallèle : `ecriture` (le mode), `duree_decodage_s`, `duree_ecriture_s`.
- `poc/cortex/transition_v3.py` : `ecrit_par_lots_nommes(base)` (le module a `write_batch` et `CORTEX_ECRITURE=write_batch`).

**Tests** (`poc/tests/test_ingestion.py`, 16 passés sous le module D129, 15 + 1 sauté sous le module du `.venv` qui n'a pas `write_batch`) :
`test_ingestion_par_lots_donne_la_meme_base` couvre désormais les trois modes (un à un, par lots D101, par lots nommés) : même fichier, même
rapport (refus par motif et exemples compris : un lien refusé, un événement refusé, un nié, une date, plus de `PARTIES_MAX` parties, un
réflexif) ; nouveau `test_ingestion_parallele_par_lots_nommes_donne_la_meme_base` : séquentiel un à un, séquentiel nommé, parallèle nommé
à 2 ouvriers : trois fichiers identiques, trois rapports égaux.

**Le module des essais.** Le `.venv` n'a pas `write_batch` (6d9d00b). Les bases d'essai sont écrites avec un module construit depuis
takalaya `5a54164` (D129, sans D132 : les octets sont ceux des canoniques), `--profile dist --features python`, chargé par `PYTHONPATH`
(dossier de la session, `moy2/modules/avant-d132/`). Sorties : `poc/data/takalaya/ecrivain-*.rkyv` (à moi, supprimées à la fin).

**2wiki-contextes, 40 ouvriers** (sans le fil écrivain, ce passage-là) : `ecrivain-ctx-wb40.rkyv` (lots nommés) et `ecrivain-ctx-un40.rkyv`
(un à un, même module) : **les deux `cmp`-identiques à `2wiki-contextes.rkyv`** ; rapports égaux au canonique sauf les durées, la mémoire
et `notions_internees` / `roles` (`None` en nommé). Temps de l'écrivain : un à un décodage 2,32 s + écriture 10,84 s ; nommé 2,97 s +
8,31 s ; ingestion 15 → 14 s (ce sont les ouvriers qui limitent la passe) ; pic du principal 880 → 876 Mo (charge 21).

**2wiki-tout, 40 ouvriers** (avec le fil écrivain) : `ecrivain-tout-wb40.rkyv` et `ecrivain-tout-un40.rkyv` : **les deux `cmp`-identiques à
`2wiki-tout.rkyv`** (1 385 774 624 octets) ; rapports égaux au canonique hors durées, mémoire, `notions_internees` / `roles`. Un passage
chacun, l'un après l'autre (charge 15 et 21) :

| 2wiki-tout, 40 ouvriers | un à un | lots nommés + fil écrivain |
|---|---|---|
| décodage des paquets (principal) | 22,5 s | 18,7 s (recouvert par l'écriture) |
| écriture | 69,4 s | **49,7 s (−28 %)** |
| passe 2 entière (`duree_ingestion_s`) | 101 s | **77 s (−24 %)** |
| pic du principal | 3 661 Mo | 3 724 Mo (+63 Mo : deux tâches décodées à la fois) |
| ingestion entière (mur, `construire.sh`) | 192 s | 162 s |

**Le séquentiel ne se compare pas au canonique.** En séquentiel (`--processus-ingestion 1`), la règle du lecteur appris au niveau du
paragraphe ne lit rien (« pas de part d'analyse en cours : la règle n'écrit rien » : `part_en_cours` n'est posé que par l'ouvrier) : une
base séquentielle n'est pas la canonique, avec n'importe quel écrivain (un défaut d'avant ce travail). La preuve séquentielle est donc :
séquentiel nommé = séquentiel un à un. **Fait** : 2wiki-contextes, `ecrivain-ctx-wb1.rkyv` = `ecrivain-ctx-un1.rkyv` (`cmp`), 161 s et
200 s ; 2wiki-tout, `ecrivain-tout-wb1.rkyv` = `ecrivain-tout-un1.rkyv` (`cmp`), 1 320 s et 1 342 s.

**2wiki-contextes, trois tours alternés** (module installé après l'échange, fil écrivain, 40 ouvriers, charge 26 à 37 ; chaque base
`cmp` = la canonique, puis supprimée) :

| tour | un à un : décodage / écriture / passe 2 / pic | lots nommés : décodage / écriture / passe 2 / pic |
|---|---|---|
| 1 | 4,19 / 12,96 / 20 s / 1 101 Mo | 6,35 / 11,51 / 21 s / 858 Mo |
| 2 | 2,18 / 10,37 / 14 s / 1 100 Mo | 2,64 / 9,00 / 14 s / 1 084 Mo |
| 3 | 2,61 / 10,18 / 15 s / 1 086 Mo | 2,36 / 8,05 / 13 s / 1 095 Mo |

Sur 2wiki-contextes, l'écriture gagne 11 à 22 % (moins que les −36 % du banc isolé du rapport d'écriture : la machine est chargée, et
`write_batch` lit ses arguments GIL tenu, ~1 s sur 4, ce qui limite le recouvrement) ; la passe 2 ne bouge presque pas : à 40 ouvriers, ce
sont les ouvriers qui la limitent (le principal attend). Sur 2wiki-tout (5 fois plus de documents) : écriture −28 %, passe 2 −24 %.
La conversion ajoutée aux ouvriers ne se voit pas dans la passe (même durée ou moins).

**Décidé ici (réversible)** : `write_batch` est le défaut depuis le commit de ce pas (`ecrit_par_lots_nommes` : `CORTEX_ECRITURE` absent →
lots nommés si le module a `write_batch` ; `CORTEX_ECRITURE=un_a_un` → l'écriture d'avant, gardée comme témoin). **L'écriture par lots
d'ids de D101 (`appliquer_par_lots`, `CORTEX_ECRITURE_PAR_LOTS=1`, `transition_v3.ecrit_par_lots`) est retirée** : elle était plus lente
que l'écriture un à un (bascule §5) et les lots nommés la remplacent (même base, plus rapide). Le pont garde `event_batch` /
`accumulate_batch` (takalaya, pas touché). pytest : 587 passés, 6 sautés, sous le module installé, avec le défaut et avec
`CORTEX_ECRITURE=un_a_un` (`test_ingestion.py` 16 / 16 dans les deux cas).

## 3. Le module du `.venv` mis à jour (takalaya `8792818`)

**Le format sur disque change-t-il ?** Entre 6d9d00b (le module installé à la bascule) et `8792818` : D112 à D132. D128 change la forme des
grandes tables EN MÉMOIRE (tableaux en morceaux) ; sur le disque, une table reste le tableau trié de D92 (`Frozen`, inchangé). D132 change
l'ORDRE d'écriture des tables de hachage, pas leur type archivé. Aucun champ archivé n'est ajouté ni retiré (diff des structures : seuls
les attributs `#[rkyv(with = Sorted)]` et le cache `name_cache`, non sauvé). **Mesuré** (`empreintes.py`, dossier de la session :
sha256 de `export_snapshot`, de `to_text`, et des lectures de l'archive — `name`, `links_typed`, `links_all`, `sources_all(n, 50)`,
`closests(n, 5)`, `head`, `parts` — sur un nœud sur 7) avec l'ancien et le neuf module :

| base | snapshot | `to_text` | lectures de l'archive | `load` ancien / neuf |
|---|---|---|---|---|
| 2wiki-contextes | `ce287cad…` = | `bfe6674b…` = | 130 144 nœuds, `da26f18e…` = | 0,55 / 0,54 s |
| 2wiki-tout | `15444bb9…` = | `e52625d0…` = | 667 405 nœuds, `3ac127f7…` = | 5,81 / 3,92 s |

Les bases V3 se relisent à l'identique : **pas de reconstruction**.

**Les canoniques resauvées (D132).** Avec le module neuf, une base reconstruite n'aurait plus les octets des canoniques (écrites avant
D132 : même contenu, autre ordre des tables de hachage), et chaque preuve « `cmp` = canonique » des agents suivants échouerait. Donc :
chaque canonique est chargée et resauvée par le module neuf (`resauver.py`), et **la reconstruction neuve par le module neuf (lots nommés,
40 ouvriers) donne exactement ce fichier** : `ecrivain-ctx-main-wb40.rkyv` = `2wiki-contextes` resauvée, `ecrivain-tout-main-wb40.rkyv` =
`2wiki-tout` resauvée (`cmp`). Les resauvées ont pris le nom canonique ; les anciennes restent en `2wiki-contextes.avant-d132.rkyv` et
`2wiki-tout.avant-d132.rkyv` (même taille, 264 165 208 et 1 385 774 624 octets ; liens durs, rien n'est supprimé). Les fichiers qui
gardent des ids (plongements, trajectoires, modèle) ne changent pas : les ids et le contenu sont les mêmes.

**Le module** : construit `--profile dist --features python` (allocateur du système ; D103 jemalloc reste une décision de l'utilisateur)
depuis l'arbre `takalaya-moy2` à `8792818` (`origin/main` à l'heure de l'échange ; le commit de l'agent des lectures du plan 2 —
`render_rules` sur l'`Archive`, calques racines — n'y était pas encore : **une seconde mise à jour sera à faire** quand il sera poussé).
sha256 `7f063664ad16…` ; il a `exits` (D116), `open_version(…, own_ids=…)` (D112), `write_batch` (D129).

**L'échange** (`echanger.sh`, dossier de la session ; journal `module/echange.journal`) : la condition (aucun `/proc/*/maps` avec le module
du `.venv`, aucune base `poc/data/takalaya/2wiki-*.rkyv` projetée, ouverte ou en argument d'un python) était vraie dès 09 h 45 ; échange
**le 28 octobre à 09 h 57 min 14 s** : lien dur `takalaya.so.6d9d00b` sur l'ancien (sha256 `fcd49367…`), copie du neuf à côté, `mv -T`
(atomique) ; puis les deux bases (lien dur `*.avant-d132.rkyv`, `mv -T` de la resauvée).

**Après l'échange :**
- `import takalaya` du `.venv` → le neuf (`write_batch` présent) ;
- pytest : **587 passés, 6 sautés, 0 échec** (avant l'échange, ancien module : 576 passés + 10 de `test_reflexion_environnement.py`) ;
- banc du dev sur la canonique : **écrit juste 28 559** (91,8 %), symétrique 97,3 % / 95,8 % ; le fichier des 31 120 verdicts **identique**
  (`cmp`) à celui d'après la bascule (`poc/data/v3/mesures/banc.apres-echange.faits.jsonl`) ; 9 s ;
- le modèle d'interaction (`interaction_mesurer.py modele --limite 400`, `interaction.pt`, base canonique) : **400 / 400 conversations
  identiques** au témoin passé juste avant l'échange avec l'ancien module (tous les champs), et identiques au fichier de référence V3
  (`interaction.v3base.jsonl`) sur la phrase, les requêtes, les faits et le jugement ; exact 263 / 400 des deux côtés. Les seuls écarts avec
  le fichier de référence (3 champs de relecture sur 2 lignes : « lieu non donné : South Korea… », un `fait_relu`) existent aussi dans le
  témoin de l'ancien module : le relecteur a changé depuis (la bascule l'avait déjà noté).

**Seconde mise à jour, 10 h 21 min 27 s : takalaya `51bc74f`** (D133, D134 : les lectures du plan 2 — le rendu par les règles lu dans
l'archive, les calques racines —, poussées entre-temps). Aucune structure archivée ne change (diff 8792818..51bc74f). Vérifié avant
l'échange : empreintes de 2wiki-contextes identiques à celles du module `8792818` (snapshot, `to_text`, lectures de l'archive) ;
2wiki-contextes chargée et resauvée par le neuf = le fichier canonique (`cmp` : même ordre D132, pas de resauvegarde). Construit
`--profile dist --features python`, sha256 `9671afc7c192…`. Échange par `mv -T` ; le module `8792818` gardé en `takalaya.so.8792818`
(lien dur ; le journal de `echanger.sh` dit « 6d9d00b, gardé en takalaya.so.6d9d00b » par erreur de texte : celui-là y était déjà).
Le `.venv` a donc : `takalaya.so` (51bc74f), `takalaya.so.8792818`, `takalaya.so.6d9d00b`, `takalaya.so.avant-v3`. Après : pytest **587
passés, 6 sautés** ; banc **28 559**, les 31 120 verdicts identiques (`cmp`) ; modèle d'interaction, 400 questions, quatre passages :
**400 / 400 identiques** au témoin d'avant l'échange pour trois passages, **399 / 400 pour le premier** (la ligne qui diffère n'a pas été
lue : le fichier a été effacé avant la comparaison détaillée ; les trois passages suivants, même module, même base, sont identiques — un
écart de la génération sur la carte, pas de la base, est le plus probable, mais ce n'est pas démontré).

## 4. Ce qui reste

- La ligne qui différait au premier passage du modèle après la seconde mise à jour (399 / 400) : à reproduire si l'identité exacte du
  décodage compte (trois passages suivants : 400 / 400).
- Le coût de D132 sur `save` (+5 à +20 %, ~+50 ms sur 205 Mo) n'est pas compensé.
- La passe 2 reste limitée par les ouvriers à 40 processus : le gain de l'écrivain devient du temps de passe quand les ouvriers vont
  plus vite (rapport d'écriture §9).
- L'ingestion séquentielle ne lit pas le lecteur appris au niveau du paragraphe (`part_en_cours` n'est posé que par l'ouvrier) : une base
  séquentielle n'est pas la canonique (défaut d'avant ce travail, pas corrigé ici).
- Un dossier `poc/data/scratch-session-27-28oct/` contient une copie de fichiers de dossiers de session (dont un arbre `moy2/avant`) :
  pas écrit par moi, pas touché.
- Mes sorties d'essai sont supprimées (`poc/data/takalaya/ecrivain-*`, `interaction.ecrivain-*.jsonl` et leurs deux entrées du résumé
  `interaction.mesures.{json,txt}`) ; les rapports d'ingestion des essais sont gardés dans le dossier de la session (`ecrivain/rapports/`).
  Arbres `takalaya-moy2` et `moy2/avant` retirés.

## Commits

takalaya : `8792818` (D132, MOY.2).

Cortex : `4f62a9c` (rapport, MOY.2), `cdbfb33` (l'écrivain par lots nommés, en option), `f0252f4` (rapport, 2wiki-tout), `5675d7e` (lots
nommés par défaut, D101 retiré, module mis à jour), `9276f7c` (rapport), et le commit de cette mise à jour (seconde mise à jour du module).
