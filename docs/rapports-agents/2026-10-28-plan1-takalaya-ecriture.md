# Plan 1 — l'écriture dans takalaya (Rust), 28 octobre 2026

Agent : optimisation de l'écriture (PLAN-REFLEXION §4, priorité de l'utilisateur). Arbre git à part (`/home/zyx/Documents/takalaya-ecriture`,
branche `ecriture`, rebasée sur `main` avant chaque push ; retiré à la fin). Rien n'est installé dans le `.venv` de Cortex ; `poc/` n'est pas
touché ; `poc/data/` est lu seulement. Décisions takalaya : **D124, D127, D128, D129** (codées), **D130** (essayée, retirée) — D125 et D126
sont deux décisions de l'agent du rendu, poussées entre-temps (partie 20 de `takalaya/SPECS-A-CADRER.md`).

## 0. Chiffres bruts

**Le flux réel.** Pendant une ingestion entière de `2wiki-contextes` (les 512 parts canoniques, 24 ouvriers, module V3 du `.venv`), chaque
appel de l'écrivain de Cortex à la base est noté avec son résultat (une enveloppe autour de `takalaya.Takalaya`, posée par un script à moi ;
`poc/` n'est pas modifié). L'ingestion s'arrête après l'écriture (avant la consolidation) et la base est sauvée : c'est la référence.
- 4 136 058 appels : `accumulate` 1 597 687 (1 309 523 liens + 288 164 liens vers une date), `allocated` 1 044 304 (deux par événement),
  `event` 522 152, `add_provenance` 522 152, `intern` 319 254, `intern_in` 54 957 (les titres), `number` 37 720, `quantity` 37 720,
  `role` 109, `prose` 1, `vocabulary_id` 2 ;
- les opérations de Cortex passées à `appliquer` (2 193 452 tuples, 54 957 documents) sont gardées aussi ;
- deux enregistrements donnent le même flux et la même base (`cmp`). Le rejeu Rust du flux et l'écrivain de Cortex sur le module neuf
  donnent la base de référence, octet pour octet, à chaque pas.

**Résultat, takalaya seul** (le flux rejoué en Rust, sans Python ; temps processeur ; 10 passages en alternance avec le binaire d'avant,
`b27fd17` ; charge 8) :

| mesure | avant | après (D124, D127, D128) |
|---|---|---|
| le rejeu entier (4 136 058 appels) | min 2,97 s, médiane 3,02 s | **min 2,45 s, médiane 2,53 s (−16 %)** |
| un `event` (chronomètre par appel, deux passages, charge 7 à 17) | 3,10 / 3,33 µs | **2,49 / 2,74 µs (−18 %)** |
| un `accumulate` | 0,58 / 0,63 µs | **0,48 / 0,54 µs (−15 %)** |
| un `intern` | 1,23 / 1,26 µs | 1,08 / 1,16 µs |
| un `add_provenance` (code inchangé) | 0,22 / 0,23 µs | 0,31 / 0,36 µs (effet de cache autour de l'appel) |
| allocations pendant le rejeu | 11 136 748 (+ 320 138 réallocations), 627 Mo alloués | **4 543 457** (+ 478 298 réallocations), 380 Mo |
| mémoire de pointe du rejeu | 672 Mo | **612 Mo** |
| `load` de la canonique de 2wiki-contextes dans un processus neuf | +402 Mo résidents | **+387 Mo** |
| le même flux par lots nommés (`write_batch`, 1 000 opérations par appel, ids connus) | — | min 2,58 s, médiane 2,63 s |

**Résultat, l'écrivain de Cortex par le pont** (2 193 452 opérations, temps processeur, 4 tours en alternance, charge 7 à 15) :

| écrivain | tour 1 | tour 2 | tour 3 | tour 4 |
|---|---|---|---|---|
| (a) aujourd'hui : `appliquer` un à un, module du `.venv` | 7,80 s | 7,87 s | 9,27 s | 6,86 s |
| (b) `appliquer` un à un, module neuf | 6,78 s | 6,68 s | 7,42 s | 10,50 s |
| (c) `write_batch`, lots construits par les ouvriers, 1 000 documents par appel : l'écrivain principal seul | **4,44 s** | 7,33 s | **4,37 s** | 9,48 s |

Au minimum : (a) 6,86 s → (b) 6,68 s (−3 %) → (c) 4,37 s (**−36 %**) ; au milieu des quatre tours : 7,84 → 7,10 → 5,89 s. Les bases écrites
par (b) et (c) sont la canonique (`cmp`) ; le rapport de l'écrivain aussi (sauf `roles`, la taille du cache de rôles de Cortex).

**Ce qui n'a rien donné** (mesuré, consigné) : le seuil de promotion d'un tableau en arbre (8 à 256, même temps) ; les morceaux seuls,
sans le chemin court (comme l'arbre B) ; D130, les miroirs comptés mis en attente pendant un lot puis versés triés (dans le bruit) ; la
conversion des opérations par l'écrivain principal lui-même (aussi lente que la boucle un à un).

## 1. Où partaient les 6,5 µs d'un événement

**La mesure de la bascule** (6,5 µs pour un événement par le pont : ses quatre appels ; 1,2 µs pour un lien) se décompose ainsi sur le flux
réel : dans takalaya, `event` 3,1 à 4,2 µs et `add_provenance` 0,2 à 0,3 µs selon la charge ; le reste (~1,5 µs) est le pont et Python.
Sur l'écrivain entier (7,1 à 7,3 s mesurés seuls), takalaya pèse ~3 à 3,4 s et Python ~3,5 à 4 s.

Remarque : la bascule (`2026-10-28-plan1-bascule-v3.md` §5) donnait 19,2 à 21,8 s pour « l'écrivain seul » sur les mêmes 2 193 452
opérations ; isolé sur le même flux, je mesure 7,1 à 7,3 s. L'écart n'est pas expliqué ici (mesure faite sous une charge de 49 à 66, peut-être
avec l'attente des ouvriers).

**Le profil du rejeu, avant** (échantillonneur à moi, §2 ; 8 546 échantillons) :
- la recherche dans les arbres B des grandes tables (`BTreeMap::entry` → `search_tree`, comparaisons de `Key`) : ~40 % du rejeu ;
  l'insertion elle-même ~5 % ;
- `malloc` / `free` de la glibc : ~25 % ; 11,1 millions d'allocations pour 4,1 millions d'appels, dont plus de la moitié pour les boîtes
  d'itérateurs des tranches (D124) ;
- `notion_in` (symboles, `bind`) ~9 % ; `check_values` (les valeurs fermées) ~4 % ; la table des provenances ~3 % ; la croissance de la
  table des empreintes ~2,6 %. Ni le hash-consing du squelette ni le tri des parties ne pèsent (moins de 2 % chacun).

**Ce que les grandes tables reçoivent** (sonde provisoire, retirée) : les tables de plus de 64 entrées reçoivent ~4 millions d'écritures.
Tables entrantes : famille des structures 1 025 238 clés neuves, toutes en fin de leur tranche (un composé neuf a l'id le plus grand) ;
famille comptée 2 913 935 écritures dont 1 426 995 clés neuves (814 933 en fin de tranche) ; famille des natures 453 864 clés neuves,
toutes en fin de table (la table entrante de `notion`). Tables sortantes : la famille comptée des mots fréquents (755 000 écritures dans des
tables de plus de 64 entrées). Après D128, le profil : les tables entrantes ~25 % du rejeu, les grandes tables sortantes ~12 % ; le coût
restant est le défaut de cache de chaque accès à une grande table.

## 2. Les outils de mesure (dossier de la session, `/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/ecriture/`)

- `enregistrer_flux.py` : remplace `takalaya.Takalaya` par une enveloppe qui note chaque appel (méthode, arguments, résultat) dans un
  fichier binaire (`flux.bin`, 68 Mo), et `Ingestion.appliquer` par une version qui garde aussi les opérations de Cortex
  (`flux2.operations.pickle`) ; s'arrête après l'écriture et sauve la base (`ref.rkyv`). Aucun fichier de `poc/data/` n'est écrit (vérifié
  par `find -newer`).
- `banc/` (une crate Rust qui dépend de l'arbre takalaya par chemin) : rejoue le flux sur `Takalaya`, vérifie chaque id rendu, sauve la
  base. Options : `--fois N`, `--par-sorte` (chronomètre par sorte d'appel), `--profil` (échantillonneur), `--allocs` (compte des
  allocations par pile), `--lots N` (le flux par `write_batch`), `--charger fichier` (mémoire d'un `load`).
- L'échantillonneur : `perf` n'est pas installé et `perf_event_paranoid` vaut 3. Un signal `SIGPROF` note l'adresse courante et remonte la
  pile par les pointeurs de cadre (`-C force-frame-pointers=yes`) ; `addr2line` nomme les adresses, inlines compris (`symboliser.py`).
- `banc_ecrivain.py` : l'écrivain de Cortex (`Ingestion.appliquer`) chronométré seul sur les opérations enregistrées, avec le module du
  `.venv` ou un module chargé par son chemin ; `--nomme N` : la copie de l'écrivain sur `write_batch` (`ecrivain_nomme.py`).
- `alterner2.py`, `alterner_python.sh`, `perf.sh` : les alternances (passage par passage, ordre inversé un tour sur deux, temps processeur).
- La référence « avant » : un second arbre détaché sur `b27fd17` (`takalaya-avant`, retiré à la fin) et une copie du banc qui en dépend.

**Le bruit.** Les 80 fils de la machine étaient occupés à ~97 % par les autres agents pendant presque toute la journée ; le même binaire
va de 3,1 à 11 s selon le moment. Seules les alternances fines (passage par passage) et les minimums de nombreux passages sont lisibles ;
les chiffres retenus ci-dessus ont été pris quand la charge est descendue à 7 à 15.

## 3. Pas 1 — une tranche se parcourt sans allocation (D124, takalaya `7ce5a37`)

`Adj::slice`, `family`, `famrole_range` et `iter` (`memory/adj.rs`) rendaient un `Box<dyn Iterator>` : une allocation à chaque lecture d'une
tranche. Par pile : `general_role` (lu pour chaque partie vérifiée par `check_values`, et pour chaque `accumulate`) 25 % des allocations,
`head` (chaque pas de la projection d'un composé, `is_compound`) 20 %, `parts` 5 %. Les quatre lectures rendent désormais `AdjIter`, un
itérateur concret qui rend les mêmes paires dans le même ordre. Mesuré seul : min 3,31 → 3,16 s, médiane 3,74 → 3,66 s (charge ~25).

## 4. Pas 2 — l'ordre d'une clé en une comparaison (D127, takalaya `3cf5572`)

`Key` (famille `u8`, rôle `u32`, cible `u32`) dérivait `Ord` : trois comparaisons enchaînées à chaque pas de chaque recherche. `Ord` compare
désormais `famille << 64 | rôle << 32 | cible` (`Key::packed`) : le même ordre lexicographique, une comparaison. Mesuré (avec D124) :
médiane 3,42 → 3,01 s.

## 5. Pas 3 — les grandes tables en morceaux (D128, takalaya `3cf5572`)

**Ce qui a été fait.** Au-delà de 512 entrées, une table est un tableau trié coupé en morceaux d'au plus 512 entrées, plus l'index des
premières clés (`Chunked`, en boîte) : deux recherches binaires dans de la mémoire contiguë au lieu de six à sept étages d'arbre B ; une clé
plus grande que la dernière de son morceau se range à la fin sans recherche (les ids neufs) ; un morceau plein se coupe en deux, sauf pour
une clé en tête ou en fin de morceau, qui ouvre un morceau neuf. Jusqu'à 512 entrées, un seul tableau trié (`PROMOTE_AT` passe de 8 à 512).
Rien ne change sur le disque (D92). Test T12.1 : 60 000 écritures pseudo-aléatoires comparées à un `BTreeMap` sur toutes les lectures.

**Deux erreurs trouvées par la mesure, corrigées avant le commit.** (1) Un `Chunked` d'un seul morceau coûtait trois accès dépendants
(l'index, la liste des morceaux, le morceau) contre deux pour l'arbre B : T8.7 (des tables de 20) 2,5 → 3,2 à 6,4 ms. D'où le seuil à 512.
(2) La variante `Large(Chunked)` faisait passer chaque table de 32 à 64 octets (deux tables par nœud, 911 000 nœuds) : `load` de la
canonique +402 → +445 Mo. D'où la boîte : +387 Mo, moins qu'avant.

**Les tests de performance** (deux ou trois tours en alternance avec `b27fd17`, charge 11 à 57) : T1.18 (2 M liens) 1,82–1,91 →
1,53–1,57 s ; MOY.1 construction (600 000 événements) 2,96–2,99 → 2,34–2,91 s, `save` 491–540 → 363–463 ms ; T1.21 écriture 199–204 →
140–153 ms ; T8.7 2,2–3,6 → 1,6–2,4 ms ; T2.19 matching 100–143 → 14–15 µs ; T11.34 3,9–4,9 → 3,2–3,8 µs ; MOY.3 la nuit à 600 000
événements 47–57 → 36 s, pic 2,37–2,40 → 2,00–2,01 Go ; T10.9 (1 000 lectures de PMI, sous la milliseconde), T1.19, T1.20, T5.7, T5.21,
T8.19, T8.23 : dans le bruit. Empreintes égales avant / après : MOY.4 `dd87e6b598e2e5c1` (les lectures de 3 003 nœuds), MOY.3
`2d7cd2ee1789a6f3` (la base après la nuit), T11.34 `a7bb5274cd9b039d`. **MOY.2 échoue avant comme après** (« chargé puis resauvé : un
autre fichier ») : un défaut présent sur `b27fd17`, pas cherché ici ; noté dans la roadmap 12.

## 6. Pas 4 — l'écriture par lots nommés (D129, takalaya `9b25f62`)

**Le problème.** Les ids sont alloués dans l'ordre des appels : deux écritures font la même base si elles font les mêmes appels dans le même
ordre. L'écrivain par lots de Cortex (D101) ne passe que des ids : avant chaque mot pas encore vu, il doit écrire son lot pour interner le
mot à sa place (lots de 2,4 événements et 4,2 liens).

**L'API** (`takalaya/code/src/batch.rs`, pont Python `Takalaya.write_batch`). Chaque opération donne ses nœuds par leur NOM, résolus par
takalaya au moment où elle est écrite, par l'appel un à un correspondant :
- un nom : un entier (un id) ; une chaîne (un mot, `intern` ; en position de rôle, `role`) ; `("role", s)`, `("word", s)`,
  `("number", s)`, `("in", langue, s)`, `("quantity", unité, nombre[, comparateur])`, `("ref", k)` (l'id rendu par l'opération k du lot),
  `("cache", clé, nom)` (le nom gardé dans le cache de la session sous cette clé : résolu à la première rencontre de la clé seulement) ;
- une opération : `("resolve", nom)`, `("accumulate", source, rôle, cible, compte)`, `("event", verbe, [(rôle, valeur), …], document
  ou None)` (chaque partie : son rôle puis sa valeur ; puis le verbe ; puis le document ; une paire répétée écrite une fois ; puis
  `allocated` / `event` / `allocated` / `add_provenance`) ;
- rendu : `(ids, refus [(index, message)], événements neufs)` ; un refus n'arrête pas le lot ; une forme fausse lève `ValueError` avant
  toute écriture ; l'écriture se fait GIL relâché.

Exemple, un document de 2Wiki :
```python
ids, refus, neufs = base.write_batch([
    ("resolve", ("in", "doc", "The Mask of Fu Manchu")),
    ("accumulate", "charles saunders", "alias", "charles joel saunders", 1),
    ("accumulate", "charles brabin", "naissance", ("cache", "d:1882-04-17", ("quantity", date, ("number", "18820417"))), 1),
    ("event", "direct", [("agent", "charles brabin"), ("patient", "the mask of fu manchu")], ("in", "doc", "The Mask of Fu Manchu")),
])
```

**Une erreur trouvée en route : pourquoi le cache de session.** Premier essai : une quantité « retrouvée sans être recomptée ». La base de
2wiki-contextes différait. La cause : `quantity` sur une quantité existante compte une lecture de plus (le hash-consing), et l'écrivain de
Cortex garde ses dates par leur TEXTE (`dates_cache`) : deux textes de même valeur appellent `quantity` deux fois. Pour reproduire
exactement ce comportement sans que l'écrivain tienne un état, le cache vit dans la base, sous la clé que l'appelant choisit (le texte de
la date). Il n'est pas sauvé (une base rechargée l'a vide) ; la nuit le vide quand elle fusionne des alias.

**Preuve d'identité.** T12.2 (un lot qui passe par tous les chemins : titre, mots neufs, deux textes de date de même valeur, partie répétée,
événement nié et relu, lien réflexif refusé, valeur fermée refusée, référence sans id refusée — base égale octet pour octet aux appels un
à un) ; T12.3 (le cache d'un lot à l'autre ; vide après `load`) ; `test_ecriture_par_lots_nommes` (Python). Sur le flux réel : la copie de
l'écrivain de Cortex sur `write_batch`, à 1 et à 1 000 documents par appel : base = canonique (`cmp`), rapport identique.

**Mesuré.** Voir §0 : l'écrivain principal 6,86 → 4,37 s au minimum (−36 %) quand les ouvriers construisent les lots. Dans `write_batch`,
l'extraction des objets Python coûte ~1,0 s et l'écriture ~4,0 s (sous charge) ; l'écriture coûte un peu plus que les appels un à un, car
chaque mot y est résolu par son texte (Cortex ne fait l'appel qu'une fois par mot, grâce à son cache) : le prix de ne plus garder d'état
dans l'écrivain. Si l'écrivain principal fait lui-même la conversion, aucun gain (6,7 à 6,9 s).

## 7. D130 — les miroirs comptés en attente pendant un lot : essayé, retiré

Pendant un `write_batch`, ranger les miroirs de la famille comptée dans un tampon, puis les verser triés par (cible, clé) à la fin du lot.
Restreint à la famille comptée : la garde de debug posée sur toute lecture d'un miroir pendant un lot a attrapé, au premier test, le cache
des offices (D86) qui se calcule au premier besoin depuis les tables entrantes des structures. Mesuré (8 passages en alternance, lots de
1 000 opérations) : avec l'attente min 3,30 / médiane 3,95 s, sans 3,43 / 4,34 s, un à un 3,43 / 3,84 s. Dans le bruit : retiré.

## 8. Ce que l'écrivain de Cortex devrait faire (pas fait ici : `poc/` n'est pas touché)

La copie de référence est `ecrivain_nomme.py` (dossier de la session). Dans `poc/ingestion/vers_takalaya.py` :
1. **Dans l'ouvrier** (après `operations_sures`) : convertir les opérations du document en opérations de lot (`convertir`) — `lien` →
   `("accumulate", source, rôle, cible, 1)` (le lien réflexif reste compté à part, sans appel) ; `lien_date` → `("accumulate", porteur, rôle,
   ("cache", date, ("quantity", unité_date, ("number", valeur_de_date(date)))), 1)` ; `document` → `("resolve", ("in", "doc", titre))` ;
   `evenement` → `("event", verbe, parties, ("in", "doc", titre))`, les dates des parties sous la même forme `("cache", …)`, la négation
   `(polarité, non)` en ids ; les compteurs qui ne dépendent pas de la base (liens, événements, niés, écartés, documents en erreur) comptés
   par l'ouvrier. Les ids fixes d'une base neuve (`intern("date")`, `polarité`, `non`) sont donnés aux ouvriers à leur lancement.
2. **Dans l'écrivain principal** : un `write_batch` par tâche rendue (~1 000 documents) ; `evenements_distincts += neufs` ; pour chaque refus,
   le compteur de l'ouvrier corrigé et le motif noté (`noter_refus`, mêmes messages qu'un à un).
3. **Les événements de plus de `PARTIES_MAX` parties** (le chemin de référence, 509 sur 2wiki-contextes) : le lot en cours écrit d'abord,
   puis `evenement` comme aujourd'hui, mais `quantite_date` passe par `write_batch([("resolve", ("cache", date, …))])` pour partager le
   cache de session (sinon une date vue ici puis dans un lot serait comptée deux fois).
4. **Le recouvrement** : `write_batch` relâche le GIL ; un fil peut écrire la tâche k pendant que le fil principal décode la tâche k + 1
   (`pickle.loads`, `AsyncResult.get` : 7,5 s sur 4 parts de Wikipédia).
5. Le rapport : `notions_internees` (la taille du cache de mots de Cortex) n'a plus de sens ; `base.notion_count()` le remplace.
6. À la mise à jour du module (au point convenu) : reconstruire une base avec l'écrivain modifié et vérifier `cmp` avec la canonique,
   comme ici.

## 9. L'effet estimé sur la passe C de Wikipédia

Les chiffres de départ (`2026-10-28-plan1-optimisation-python.md`, parts 1 à 4, 40 ouvriers) : l'écrivain passe 39 à 42 s à écrire
8 852 185 opérations et 7,5 s à décoder les paquets, sur une passe 2 de 89 à 107 s ; il attend les ouvriers le reste du temps. Sur
Wikipédia entier (512 parts, ×128) : ~87 min d'écriture et ~16 min de décodage, soit un plancher d'écrivain de ~1,7 h dans une passe C
estimée à 4 à 5,7 h.

- **Avec le module neuf seul** (Cortex inchangé) : takalaya −16 % sur un écrivain où il pèse ~45 % : l'écrivain −3 à −9 % (mesuré : 6,86 →
  6,68 s au minimum, 7,84 → 7,10 s au milieu) ; le plancher ~1,7 → ~1,6 h.
- **Avec l'écrivain de Cortex sur `write_batch`** (lots construits par les ouvriers) : l'écrivain −36 % au minimum (6,86 → 4,37 s) ; et
  le décodage peut se recouvrir avec l'écriture (GIL relâché) : le plancher ~1,7 → **~1 h** (87 × 0,64 ≈ 56 min d'écriture, décodage caché).
  Le travail ajouté aux ouvriers (la conversion, ~4 à 6 µs par opération dans ma copie non optimisée, ~1,1 × 10⁹ opérations) : ~1,5 h de
  processeur réparties sur 40 ouvriers, ~2 min de passe.
- **Sur la durée de la passe C elle-même** : à 40 ouvriers, ce sont les ouvriers qui limitent la passe 2 (l'écrivain est occupé à ~50 %) :
  la passe C reste à 4 à 5,7 h tant que les ouvriers ne vont pas plus vite (PyPy, `reglages-systeme-a-faire.md` §2). Le gain sur
  l'écrivain devient du temps gagné quand les ouvriers rattrapent l'écrivain : le plancher passe de ~1,7 h à ~1 h.

## 10. Ce qui reste

- Brancher l'écrivain de Cortex sur `write_batch` (§8) ; le mesurer sur une ingestion parallèle réelle (2wiki-contextes puis 4 parts de
  Wikipédia) avec `cmp` contre la canonique.
- Dans takalaya, les coûts restants de l'écriture : le défaut de cache de chaque accès à une grande table (~35 % du rejeu), `notion_in`
  (~10 %), la table des provenances (~3 %), les allocations du squelette et de `parts` (un `Vec` par événement).
- L'allocateur du module installé (D103, à décider par l'utilisateur) : `malloc` / `free` pesaient ~25 % du rejeu avant D124 ; jemalloc
  n'a pas été mesuré sur ce flux.
- MOY.2 échoue sur `main` (avant ce travail aussi) : une base chargée puis resauvée n'est pas identique à l'originale.

## 11. Commits

takalaya (poussés sur `main`) :
- `7ce5a37` — pas 1 (D124) : les tranches sans allocation.
- `3cf5572` — pas 2 et 3 (D127, D128) : l'ordre en 128 bits ; les grandes tables en morceaux, les autres en un tableau ; T12.1.
- `9b25f62` — pas 4 (D129) : `write_batch`, le cache de session, le pont Python ; T12.2, T12.3, test Python ; roadmap 12 pas 10.
- `02e3c8d` — la spec, partie 19 : D124, D127 à D130.

Cortex : ce fichier seul (`ba44382`, et le commit de cette mise à jour).
