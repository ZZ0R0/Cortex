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
| T1.18, T1.19, T1.20, T2.19, T5.7, T5.21, T8.7, T10.9 | | dans le bruit |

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

## 8. Autres trouvailles (à traiter ou non)

- `matching` (`memory/compound.rs`) construit, trie et dédoublonne la liste COMPLÈTE de chaque contrainte avant d'intersecter : sur la
  contrainte `kind = direct`, 57 842 ids à chaque appel ; `motifs` l'appelle ~6 000 fois. Une intersection qui ne construit que la plus
  courte liste et teste les autres arête par arête rendrait la même liste triée.

## 9. Ce qui reste (au moment d'écrire)

`[profile.release]`, `save` direct dans le fichier et `load` sans copie, le GIL relâché, des lectures par lots au pont si une boucle le
justifie, l'API d'écriture par lots (à mesurer d'abord sur une ingestion réelle) et `occurrence_in` (à vérifier après D79–D91).

## 10. Commits

takalaya (poussés sur `main`) :
- `356abcd` — pas 1 à 3 (D92 à D94) : base à moyeux, gel des tables, la nuit aux k meilleurs et sans copie ; T1.18 corrigé.
- `0fb67b1` — pas 4 (D95) : `closests_top`, `sources_all_top`, pont Python.
- `9caa718` — pas 5 (D96) : le pli par plage et fusion.

Cortex : ce fichier seul.
