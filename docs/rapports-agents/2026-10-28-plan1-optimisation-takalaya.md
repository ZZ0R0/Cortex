# Plan 1 — optimisation de takalaya (Rust), 28 octobre 2026

Agent : optimisation de takalaya (PLAN-REFLEXION §4.2, audit `docs/recherche/audit-optimisation.md`). Travail dans un arbre git à part
(`/home/zyx/Documents/takalaya-opti`, branche `opti`), un autre agent modifiant takalaya dans le dossier principal. Rien n'est installé dans
le `.venv` de Cortex ; `poc/` n'est pas touché. Fichier tenu au fil du travail (consigne de l'utilisateur du 28 octobre).

## 0. Chiffres bruts (état courant)

Conditions : machine S3RV3R (80 fils, 62 Go), partagée avec d'autres agents ; la charge (`uptime`) est notée à chaque mesure. Mesures
« avant » = takalaya `aff246e` (origin/main du 28 octobre, D87–D91), compilé dans un second arbre (`takalaya-opti-avant`) avec le même
fichier de test ; « après » = l'arbre `opti`. Avant et après sont lancés EN ALTERNANCE (A, B, A, B).

| mesure (base à moyeux, 600 000 événements, 820 637 nœuds) | avant | après |
|---|---|---|
| tranche `origine` de `direct` (1 arête derrière 152 727) en archive | 1,0 à 2,4 ms | 0,11 à 0,15 µs |
| tranche `agent` de `direct` (44 903 sources) en archive | 0,81 à 2,0 ms | 0,043 à 0,062 ms |
| `occurrences(direct, kind)` (57 842 événements) en archive | 0,66 à 0,78 ms | 0,031 à 0,049 ms |
| `closests` d'une notion riche (191 645 candidats) en archive | 47 à 79 ms | 20 à 31 ms |
| fichier `.rkyv` | 239,1 Mo | 204,9 Mo (−14 %) |
| `load` | 0,94 à 2,1 s | 0,45 à 0,63 s |
| mémoire après `load` | +320 Mo | +259 Mo (−19 %) |
| empreinte des lectures (MOY.4, 3 003 nœuds, base chargée = archive) | `dd87e6b598e2e5c1` | `dd87e6b598e2e5c1` |

| la nuit (base à moyeux, 200 000 événements) | avant | après |
|---|---|---|
| `compute_aliases` | 2,4 à 2,9 s, pic 1,96 Go | 0,29 s, pic 0,24 Go |
| `similaires(50)` | 7,3 à 9,0 s, pic 7,4 Go | 2,4 s, pic 0,56 Go |
| `night()` entière | 15,0 à 17,4 s, pic 7,6 Go | 7,9 s, pic 0,84 Go |
| empreinte de la base après la nuit (toutes les arêtes, comptes, PMI, motifs) | `d939e9eae5fa40c0` | `d939e9eae5fa40c0` |

| la nuit (base à moyeux, 600 000 événements) | avant | après |
|---|---|---|
| `night()` | tuée par la garde de 20 Go après 131 s ; sous une garde de 36 Go, tuée aussi, pendant `similaires`, après `compute_aliases` (51,9 s, pic 16,5 Go ; charge 87 à 94) | 44,0 s, pic 2,38 Go |

| lectures limitées (D95, base à moyeux, 600 000 événements, charge 13) | liste entière triée | limitée |
|---|---|---|
| `closests` d'une notion riche (191 645 candidats) → 5 premiers | 22 ms | 7,0 à 8,4 ms |
| `sources_all(direct)` (81 876 sources) → 200 premières | 4,7 ms | 0,85 à 0,91 ms |

| le pli à travers une vue (D96 ; un calque d'une seule arête, ailleurs) | avant | après |
|---|---|---|
| tranche `origine` de `direct` (1 arête) | 41 à 43 ms | 0,15 µs |
| `occurrences(direct, kind)` (57 842) | 43 à 44 ms | 0,30 à 0,32 ms |
| table entrante de `direct` entière (152 728) | 41 à 45 ms (base seule : 0,7 ms) | 0,87 à 0,93 ms |
| `merged_out` d'une notion riche | 108 à 113 µs | 5,3 à 5,8 µs |
| `head` d'un événement | 250 ns | 100 à 109 ns |

| tests de performance existants (alternance, charge 5 à 14) | avant | après |
|---|---|---|
| T1.21 relecture (fichier) | 0,50 à 0,52 s (122,4 Mo) | 0,19 à 0,23 s (91,9 Mo) |
| T8.19 nuit, 100 000 événements | 2,1 à 2,6 s | 1,41 à 1,47 s |
| T8.23 `load` | 0,39 à 0,41 s, +51 Mo | 0,22 s, +30 Mo |
| T2.19 matching (D102) | 215 à 290 µs | 81 µs |
| T1.18, T1.19, T1.20, T5.7, T5.21, T8.7, T10.9 | | dans le bruit |

| `save` / `load` (D98, base à moyeux 600 000 événements, fichier 204,9 Mo, charge 22 à 28) | avant | après |
|---|---|---|
| pic de mémoire de `save` | +231 à +232 Mo | +24 à +25 Mo |
| pic de mémoire de `load` | +665 à +666 Mo | +462 à +463 Mo |
| `load` | 0,49 s | 0,42 s |
| octets du fichier (base de 100 000 événements après la nuit, 103 789 152 octets) | | `cmp` égal |

| le reste (D99 à D102) | avant | après |
|---|---|---|
| un fil Python pendant `save` / `load`, rapporté à ce qu'il ferait libre (D99) | 4 à 19 % | 72 à 104 % |
| `occurrence_in`, par appel (D100, T11.34, selon la charge) | 3,8 / 4,4 / 9,3 µs | 3,4 / 4,2 / 8,2 µs |
| un événement écrit par le pont (D101, un à un → `event_batch`) | 5,56 à 7,84 µs | 4,83 à 5,36 µs |
| un lien écrit par le pont (D101, un à un → `accumulate_batch`) | 0,89 µs | 0,61 µs |
| `matching(direct, agent: notion riche)` (D102), base chargée / archive | 2,5 ms / 3,1 ms | 0,27 à 0,29 ms / 0,09 ms |
| la nuit, 200 000 événements (après D102, motifs) | 7,9 s | 6,6 s, empreinte `d939e9eae5fa40c0` |

| allocateur (D103), par le module Python, base de 198 Mo, 3 passages | système | mimalloc | jemalloc |
|---|---|---|---|
| `load` | 0,263 à 0,267 s | 0,197 à 0,205 s | 0,202 à 0,207 s |
| mémoire après `load` | +225 Mo | +456 Mo | +237 à +239 Mo |
| `save`, lectures de moyeu | | inchangés | inchangés |
| pic de la nuit (200 000 événements, test Rust) | 0,84 Go | 1,28 à 1,34 Go | 1,07 à 1,15 Go |
| octets du fichier | | `cmp` égal | `cmp` égal |

| dernière alternance des tests existants (aff246e → cb20779, charge 25 à 33) | avant | après |
|---|---|---|
| T1.21 relecture | 0,55 / 0,84 s (122,4 Mo) | 0,27 / 0,23 s (91,9 Mo) |
| T2.19 matching | 619 / 636 µs | 120 / 97 µs |
| T8.19 nuit | 3,23 / 3,47 s | 1,50 / 1,04 s |
| T8.23 `load` | 0,42 / 0,51 s, +51 Mo | 0,27 / 0,21 s, +25 Mo |
| T1.18, T1.19, T1.20, T5.7, T5.21, T8.7, T10.9 | | égaux ou meilleurs, dans le bruit |

## 1. Les tests de performance sur une base à moyeux (point 1)

**Pourquoi.** Les tests de performance de takalaya (T1.18 à T10.9) ont 20 liens par notion et aucun moyeu. Un moyeu est un nœud dont la
table est très grande : dans la base canonique de Cortex, `direct` porte 70 026 événements et `united states` 13 671 sources. Aucun des
défauts trouvés par l'audit (tranche lue en parcourant tout l'arbre archivé, nuit à 48 Go, pli qui hache toute une table) n'apparaît sur
ces bases.

**La base canonique n'est pas lisible.** `poc/data/takalaya/2wiki-contextes.rkyv` est au format d'avant la V3 (clé de 8 octets, ids
décalés de 11) : le module V3 ne la lit pas. La base à moyeux est donc générée (`code/tests/moyeux.rs`), avec la forme de la canonique :
- 200 000 entités, 1 500 verbes, 5 000 lieux, 2 000 dates ; chaque événement : un verbe tiré selon une loi de Zipf (le premier, `direct`,
  sort 9 % du temps : 56 682 à 57 842 événements sur 600 000), un agent et un patient (loi `n × u²`), un lieu dans 30 % des cas (Zipf : le
  premier, `united states`, a 14 880 arêtes de structure entrantes), une date dans 20 % des cas ;
- un rôle rare, `origine`, porté par un seul événement de `direct` : sa tranche a 1 arête, rangée après les 152 727 autres de la table
  entrante de `direct` (c'est le cas mesuré par l'audit : 394 µs en archive) ;
- 20 « jumeaux » (`entity3 twin`) qui reçoivent les mêmes événements que les 20 entités les plus fréquentes : la nuit doit les trouver
  comme alias (elle en trouve 20).
- La base est déterministe (générateur congruentiel à graine fixe) : MOY.2 vérifie que deux constructions donnent deux fichiers
  identiques, et qu'un fichier chargé puis resauvé est identique.

**Les quatre tests** (`cargo test --release --test moyeux -- --ignored --nocapture --test-threads=1`) :
- MOY.1 `moyeux_lectures` : construction, `save`, `load`, ouverture en archive, puis les lectures de moyeux sur la base chargée et sur
  l'archive (mêmes résultats vérifiés, temps médians imprimés), et la lecture à travers une vue à un calque d'une seule arête.
- MOY.2 `moyeux_deterministe` : trois fichiers identiques.
- MOY.3 `moyeux_nuit` : chaque étape de la nuit avec son temps et son pic de mémoire (le pic est remis à zéro entre étapes par
  `/proc/self/clear_refs`), puis l'empreinte de toutes les arêtes de la base après la nuit. À lancer sous garde :
  `systemd-run --user --scope -p MemoryMax=20G -p MemorySwapMax=0 <binaire> moyeux_nuit --ignored --nocapture`.
- MOY.4 `moyeux_empreinte_des_lectures` : sur 3 003 nœuds (dont les moyeux), `links_typed`, `sources_all`, `occurrences_all`, `head`,
  `parts`, 50 premiers `closests`, lus sur la base chargée et sur l'archive : égaux entre eux, et une empreinte imprimée pour comparer deux
  versions du moteur.

**Ce que la base à moyeux montre, avant toute modification** (aff246e, charge 13 à 18) : la tranche `origine` de `direct` coûte 198 ns sur
la base chargée et 1,11 ms en archive ; la table entrante de `direct` lue à travers une vue coûte 61 ms contre 0,77 ms sur la base (×79) ;
la nuit à 600 000 événements dépasse 20 Go.

**Défaut trouvé en passant : T1.18 échoue sur origin/main** (`tests/takalaya.rs:398`, `assert_eq!(notion_count, 100000)` : 100 001). Ce
n'est pas mon changement : il échoue déjà sur aff246e. Le nœud de plus vient de la V3 (une notion créée au premier besoin). À corriger dans
le test.

**Piège trouvé : T9.4 lit un fichier de référence partagé** (`/tmp/takalaya_t9_04/reference.rkyv`), écrit par le premier processus qui
lance le test. Un autre agent qui teste une autre version de takalaya sur la même machine fait échouer T9.4 chez tous les autres. Mes tests
tournent avec `TMPDIR` dans mon arbre.

## 2. Le gel des tables à la sauvegarde (point 2, D92)

**Le défaut.** Une table d'au plus 8 arêtes est un tableau trié (`Small`) ; au-delà, un arbre B (`Large`, `BTreeMap`). Sur le disque,
l'arbre B archivé de rkyv 0.8 ne sait pas lire une plage de clés : `memory/archived.rs` lisait une tranche en parcourant toute la table
(`skip_while` / `take_while`). La fonction `freeze` (Large → Small) existait mais n'était appelée que par un test.

**Le remède.** Les deux champs `out` et `in` d'un nœud sont marqués `#[rkyv(with = Frozen)]` (`memory/adj.rs`) : une table s'écrit
TOUJOURS comme le tableau trié de ses entrées, quelle que soit sa disposition en mémoire, et se relit en `Small`. La forme archivée d'une
table est désormais `ArchivedVec<(clé, valeur)>` : une tranche s'y lit par deux recherches binaires. Rien n'est modifié dans `lib.rs` :
`save` ne change pas. Les deux dispositions passent par le même chemin d'écriture (`serialize_from_iter`) : les octets du fichier ne
dépendent que du contenu des tables, plus de leur histoire.

**Ce que ça change en mémoire.** Après `load`, une grande table est un `Small` de 152 728 entrées : une lecture y est une recherche binaire ;
la première clé NOUVELLE écrite la repromeut en arbre B (la règle existante de `Adj::entry`), une fois.

**Format.** Le format des tables change : un `.rkyv` V3 écrit avant ce commit n'est plus lisible. Aucune base V3 n'est en service (la
bascule de Cortex n'est pas faite) ; les bases du code Python (`poc/data/code_python/v3/`) se refont en 4,8 s.

**Preuve d'identité.** Empreinte des lectures MOY.4 égale avant / après (`dd87e6b598e2e5c1`) ; MOY.2 (trois fichiers identiques) ; T9.4 et
les tests de copie déterministe verts ; 171 tests verts.

## 3. La nuit avec les k meilleurs candidats (point 3, D93, D94)

**Les trois défauts mesurés** (sondes provisoires, retirées) :
1. `alias` gardait pour chaque notion riche la liste ENTIÈRE de ses candidats (`similar_by_node`) : 1,96 Go à 200 000 événements.
2. `similaires` faisait `similarity(…).into_iter().take(50).collect()` : Rust collecte sur place, donc chaque ligne de 50 gardait la
   capacité de la liste entière (jusqu'à 191 645 candidats × 8 octets). C'est le pic de 7,4 Go à 200 000 événements, et la cause la plus
   probable des 48 Go de l'audit sur la canonique.
3. Chaque visite (source, candidat) relisait le poids `c → v` dans la table sortante du candidat (une recherche dans un arbre B), et le
   score s'accumulait dans une table de hachage. Le nombre de visites est la somme des carrés des tranches : 1,08 × 10⁹ à 200 000
   événements.

**Ce qui a été fait.**
- `InboundWeights` (`night.rs`) : les poids entrants de la famille comptée, à plat, calculés une fois par passe (456 949 entrées, 0,11 à
  0,22 s à 200 000 événements) au lieu d'une recherche par visite.
- `similarity_ranked(…, Keep::Top(k) | Keep::AtLeast(seuil))` : le même calcul flottant, dans le même ordre (chaque score est la même
  somme, dans le même ordre), accumulé dans un tableau indexé par id ; seuls les `k` premiers (sélection, puis tri) ou les scores ≥ seuil
  sont gardés. L'ordre « score décroissant, puis id » est total : les `k` premiers sont uniques.
- `alias` garde les scores ≥ 0,9 seulement : un score sous le seuil ne décide jamais rien (ni à l'aller ni au retour, où un absent valait 0).
- Le tableau de scores est alloué une fois par fil de rayon (`thread_local`) et rendu à la fin de la passe (`rayon::broadcast`).
  **Découverte** : alloué par tâche (`map_init`), le tableau de 1,1 Mo passait par `mmap`, et les défauts de page des 80 fils se
  sérialisaient : 8,0 s pour les mêmes 1,08 × 10⁹ visites qui prennent 0,46 s une fois les tampons réutilisés (mesuré, même base). Même
  effet pour la liste des résultats d'une notion : elle est aussi rangée dans le tampon du fil.
- D94 : la nuit verse ses calques dérivés DANS la base (`layer::consolidate_in_place`) au lieu d'une copie (`clone_all` de toute la base,
  puis la consolidation) ; un calque vide n'est plus versé (une base sans schéma recopiait deux fois toute la base pour rien : 1,29 s et
  0,99 s à 200 000 événements). `consolidate_into_base` reste (copie, puis `consolidate_in_place`).
- `similarity` (l'ancien calcul) est gardée comme forme de référence.

**Preuve d'identité.**
- T8.24 (`tests/night.rs`) : sur une base à moyeux, pour chaque nœud, sur les PMI et sur les comptes : `Top(k)` pour k = 0, 1, 5, 50,
  100 000 rend exactement les k premiers de `similarity` (mêmes bits) ; `AtLeast(s)` pour s = 0 ; 0,5 ; 0,9 rend exactement ses éléments
  ≥ s ; `alias` rend la table de l'ancien calcul recopié dans le test.
- MOY.3 : empreinte de toutes les arêtes (sortantes et entrantes, comptes, bits du PMI) et des motifs après la nuit, égale avant / après
  (`d939e9eae5fa40c0`, 200 000 événements, deux passages de l'avant et deux de l'après).

**Ce qui reste dans la nuit** (200 000 événements, 7,9 s) : la construction du calque des similaires (3,58 M appels à `link` dans une
mémoire creuse, un seul fil, ~2 s), son versement (~1 à 2 s), `motifs` (~3 s : `matching` sur des moyeux, voir §8).

## 4. Les lectures limitées : `closests_top(k)`, `sources_all_top(limite)` (point 4, D95)

**Le défaut.** `closests` rend tous ses candidats (191 645 pour une notion riche de la base à moyeux) et la façade les trie, alors que
Cortex en garde 5 (`traces.py:48`, `sans_modele.py:187`, `plongements.py:129`) ; `sources_all(n)[:200]` (`compose.py:870`,
`couverture.py:161`) trie 81 876 sources pour en garder 200.

**Ce qui a été fait.** `closests_top(n, k)` et `sources_all_top(n, limite)` sur la base, l'archive, `Archives` ; `Read::closests_top`
employé par `Closest(k)` de `walk.rs`. Le même calcul (mêmes sommes, même ordre), cumulé dans un tableau indexé par id réutilisé par fil,
puis les premiers selon l'ordre de présentation, qui est total (score décroissant puis id ; compte décroissant puis id) : c'est exactement
le début de la liste entière triée. Pont Python : `closests(source, k=None)`, `sources_all(cible, limit=None)` (sans argument : comme
avant). `Memory::closests` garde son ordre de sortie (un appelant de `walk.rs`, `fill`, trie par score seul avec un tri stable).

**Preuve.** T8.25 (`tests/archived.rs`) : pour chaque nœud d'une base à moyeu, k = 0, 1, 5, 200, 100 000, sur la base, l'archive et une
vue : égalité avec le début de la liste entière ; le test Python vérifie la même chose sur `Takalaya`, `Archive`, `Archives`.

**Pour Cortex** (après la bascule) : remplacer `closests(n)[:5]` par `closests(n, 5)` et `sources_all(n)[:200]` par `sources_all(n, 200)`.

## 5. Le pli par plage et fusion (point 5, D96)

**Le défaut.** À travers une vue (et une version de la V3, qui lit par le même `Fold`), `merged_out` / `merged_in` réunissaient toutes les
clés de la table dans une table de hachage, les triaient, puis pliaient chaque clé ; `head`, `occurrences`, `matching`… matérialisaient
toute la table pour en filtrer une tranche.

**Ce qui a été fait.** `merged_out_range` / `merged_in_range` lisent une plage (famille, rôle) : la plage de la table de la base, déjà
triée, fusionnée avec les clés que les calques y ont. Une clé touchée par un calque passe par `fold_out` ; une autre prend la valeur de la
base, qui est son pli exact. Côté entrant, c'est le compte du miroir de la base ; l'égalité miroir = arête sortante (un calque écrit
toujours ses deux côtés) est vérifiée en debug sur chaque clé, par toute la suite de tests.

**Preuve.** T8.26 (`tests/layers.rs`) : sur une pile de trois calques (ajouts, masques à 0, remplacements, un composé né dans un calque, une
arête dérivée) au-dessus d'une base à moyeu, pour chaque nœud : `merged_out` et `merged_in` égalent l'ancien pli recopié dans le test ;
`head`, `parts`, `occurrences`, `links_typed`, `derived`, `sources_of_family`, `closests` égalent l'ancien calcul (la table entière pliée,
puis filtrée). **Remarque** : une base consolidée garde les arêtes de profil posées à 0, la vue les écarte ; c'était déjà le cas avant.

## 6. Les profils de compilation (point 6, D97)

**Mesuré.** Trois configurations compilées dans trois dossiers, deux passages en alternance de tous les tests de performance et de MOY.1
(charge 9 à 15) : `release` par défaut ; `lto = "fat"` + `codegen-units = 1` ; les mêmes + `-C target-cpu=native`. Les écarts entre
configurations sont du même ordre que ceux entre deux passages d'une même configuration (T1.18 : 2,08 puis 1,52 s par défaut ; 3,22 puis
1,76 s en LTO ; 2,47 puis 1,79 s en natif). Le gain de 3 à 8 % du premier audit n'est pas visible sur la machine partagée ; le second audit
mesure le prix (recompilation du module 14,3 → 45 s).

**Décidé.** `release` inchangé ; `[profile.dist]` (LTO, une unité de code) pour le module installé avant une longue course :
`cargo build --profile dist --features python` → `target/dist/libtakalaya.so` (1 min 01 s). Ni `panic = "abort"` (une panique tuerait le
processus Python au lieu de lever une exception), ni `target-cpu=native` (aucun gain mesurable, binaire lié au processeur).

## 7. `save`, `load`, le GIL, les écritures par lots (point 7, D98, D99, D101)

- **D98.** `save` sérialise directement dans le fichier (`to_bytes_in` dans un `IoWriter` sur un `BufWriter` de 1 Mio) : rkyv écrit chaque
  objet avant ceux qui le désignent, en un passage, aux mêmes positions : mêmes octets (`cmp` égal). `load` lit le fichier directement dans
  le tampon aligné (`extend_from_reader`) : plus de copie. Chiffres au §0. `export_snapshot` passe encore par `to_bytes` (non traité).
- **D99.** `load`, `save`, `night`, `sleep`, `compute_aliases`, `export_snapshot`, `import_snapshot` relâchent le GIL (`py.detach`, le nom de
  `allow_threads` dans PyO3 0.29). Le test `test_gil_relache` échoue avec le module d'avant (6,7 % et 3,9 %) et passe avec le nouveau.
  **Erreur corrigée en route** : la première version du test (« le fil avance de plus de 1 000 pas ») passait aussi avec l'ancien module
  (70 000 pas dans les tranches de 5 ms autour de l'appel) ; le critère est maintenant rapporté au rythme du fil libre.
- **D101.** Une ingestion réelle ne peut pas tourner sur le module V3 sans modifier Cortex (la bascule n'est pas faite) : le gain des lots
  est mesuré sur un flux de la forme de l'écrivain (`vers_takalaya.py::appliquer` : `allocated`, `event`, `allocated`, `add_provenance`
  par événement). `event_batch([(verbe, parties, document)])` et `accumulate_batch([(source, rôle, cible, compte)])` écrivent la même base
  (octet pour octet) ; gains au §0. Sur la passe C entière le gain sera plus petit (78 % du temps de l'écrivain est dans la préparation
  Python, premier audit §3.2). **Pour Cortex** : à brancher dans `appliquer` lors de la bascule (un appel par document).

## 8. Autres trouvailles (pas 8 : D100, D102)

- **D100 `occurrence_in`** (l'audit §2.7, vérifié après D79–D91) : les règles sont déjà en cache depuis D86 ; restait une double
  vérification (`compound_in` revérifiait le calque et les règles sur les mêmes parties plus `octet`, un rôle du noyau que les règles
  sautent). Une seule vérification : −5 à −12 % ; empreinte des arêtes et étendues égale (`a7bb5274cd9b039d`). Le reste du coût (3,4 µs)
  est le travail lui-même (le nombre de l'octet interné, le hash-consing, la projection).
- **D102 `matching`** : construisait, triait et dédoublonnait la liste complète de chaque contrainte (57 842 événements pour `kind =
  direct`, plus la recherche des groupes de chacun). Désormais seule la contrainte aux tranches les plus courtes construit sa liste ; les
  autres se testent sur chaque candidat (l'arête, ou une arête vers un groupe de tête le nœud). L'ancienne forme reste
  (`matching_by_lists`) et chaque `matching` lui est comparé en debug : toute la suite de tests passe dessus. T8.25 : base = archive.

## 8 bis. L'allocateur et NUMA (le second audit, D103)

- `#[global_allocator]` derrière une feature : `--features mimalloc` ou `--features jemalloc` (`tikv-jemallocator` avec
  `disable_initial_exec_tls`). **Erreur trouvée** : sans cette option, Python refuse le module jemalloc (« cannot allocate memory in static
  TLS block ») ; corrigé et vérifié (Python 13/13 avec chaque allocateur ; 173 tests Rust avec chaque feature).
- Chiffres au §0. **Proposé, à décider par l'utilisateur** : le module installé en `cargo build --profile dist --features python,jemalloc`
  (`load` −23 %, écriture −15 à −30 % dans les tests Rust, +6 % de mémoire après `load`, +30 % au pic de la nuit). mimalloc non
  recommandé : deux fois la mémoire après `load`, et les 16 processus des trajectoires chargent chacun leur base. Rien n'est changé par
  défaut.
- NUMA (second audit §1.3) : rien à faire côté Rust ; lancer le processus lié à un nœud (`numactl --cpunodebind=N --membind=N`). Pour une
  archive partagée, les pages du fichier vont au nœud du premier qui les lit.

## 9. Ce qui reste

- Décider l'allocateur du module installé (D103).
- `export_snapshot` construit encore tout en mémoire (`to_bytes`) ; à faire comme `save` si une copie de Wikipédia est demandée.
- La nuit (6,6 s à 200 000 événements) reste quadratique dans les moyeux (1,08 × 10⁹ visites, en mémoire bornée) ; la construction du
  calque des similaires (3,58 M `link` dans une mémoire creuse, un fil, ~2 s) et son versement sont le reste.
- `Fold::matching` (à travers une vue ou une version) lit encore toutes les listes ; `Fold::closests` hache ses candidats.
- Mesurer sur la canonique réelle après la bascule : la base à moyeux en imite la forme, elle ne la remplace pas.

## 9 bis. Ce que ça change pour la bascule de Cortex

- **Toutes les bases V3 sont à reconstruire** (D92 change le format des tables). Aucune n'est en service : ce sont celles de la bascule
  elle-même (`2wiki-contextes`, `2wiki-tout`) et les bases du code Python (`poc/data/code_python/v3/`, 4,8 s) ; le `takalaya.so` copié dans
  `poc/data/code_python/v3/` est à remplacer en même temps.
- À changer dans `poc/` au moment de la bascule (pas fait ici, consigne) : `closests(n)[:5]` → `closests(n, 5)` (`traces.py:48`,
  `sans_modele.py:187`, `plongements.py:129`) ; `sources_all(n)[:200]` → `sources_all(n, 200)` (`compose.py:870`, `couverture.py:161`) ;
  l'écrivain `vers_takalaya.py::appliquer` en `event_batch` / `accumulate_batch` (un appel par document) ; les cinq programmes en
  `Archive.open` (avec D92, une tranche en archive coûte autant que sur la base chargée) ; le module en `--profile dist`.

## 10. Commits

takalaya (poussés sur `main`) :
- `356abcd` — pas 1 à 3 (D92 à D94) : base à moyeux, gel des tables, la nuit aux k meilleurs et sans copie ; T1.18 corrigé.
- `0fb67b1` — pas 4 (D95) : `closests_top`, `sources_all_top`, pont Python.
- `9caa718` — pas 5 (D96) : le pli par plage et fusion.
- `7988125` — pas 6 et 7 (D97 à D99) : profil `dist`, `save` dans le fichier, `load` sans copie, le GIL relâché.
- `662de0b` — pas 8 (D100 à D102) : `occurrence_in`, écritures par lots, `matching`.
- `71dad67` — pas 9 (D103) : l'allocateur au choix.
- `cb20779` — état final de l'étape 12 dans SPECS-GLOBALES, 00-index, roadmap 12.

Cortex : ce fichier seul (`06e9d1b`, `cfd1b02`, `fc8edea`, et le commit de cette mise à jour).
