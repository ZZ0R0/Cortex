# Plan 1 — l'écriture dans takalaya (Rust), 28 octobre 2026

Agent : optimisation de l'écriture (PLAN-REFLEXION §4, priorité de l'utilisateur). Arbre git à part (`/home/zyx/Documents/takalaya-ecriture`,
branche `ecriture`, rebasée sur `main` avant chaque push). Rien n'est installé dans le `.venv` de Cortex ; `poc/` n'est pas touché ; `poc/data/`
est lu seulement. Fichier tenu au fil du travail.

## 0. Chiffres bruts (état courant)

**Le flux réel.** Pendant une ingestion entière de `2wiki-contextes` (les 512 parts canoniques, 24 ouvriers, module V3 du `.venv`), chaque
appel de l'écrivain de Cortex à la base est noté avec son résultat (une enveloppe autour de `takalaya.Takalaya`, posée par un script à moi ;
`poc/` n'est pas modifié). L'ingestion s'arrête après l'écriture (avant la consolidation) et la base est sauvée : c'est la référence.
- 4 136 058 appels : `accumulate` 1 597 687 (1 309 523 liens + 288 164 liens vers une date), `allocated` 1 044 304 (deux par événement),
  `event` 522 152, `add_provenance` 522 152, `intern` 319 254, `intern_in` 54 957 (les titres), `number` 37 720, `quantity` 37 720,
  `role` 109, `prose` 1, `vocabulary_id` 2 ;
- les opérations de Cortex passées à `appliquer` (2 193 452 tuples, 54 957 documents) sont gardées aussi, pour chronométrer l'écrivain
  Python seul ;
- deux enregistrements donnent le même flux et la même base (`cmp`).

**Où va le temps de l'écrivain** (2 193 452 opérations ; la machine est pleine : les 80 fils occupés à ~97 % par les autres agents) :

| mesure | temps |
|---|---|
| l'écrivain de Cortex (`Ingestion.appliquer`, un à un) avec le module V3 du `.venv`, deux passages | 7,29 / 7,13 s (3,3 µs par opération) |
| le même flux rejoué en Rust sur `Takalaya`, sans Python (temps processeur, 10 passages) | min 3,31 s, médiane 3,74 s |
| donc Python (la préparation, les caches de mots, les appels au pont) | ≈ 3,5 à 4 s |

Remarque : la bascule (`2026-10-28-plan1-bascule-v3.md` §5) donnait 19,2 à 21,8 s pour « l'écrivain seul » sur les mêmes 2 193 452
opérations ; sur le même flux isolé, je mesure 7,1 à 7,3 s. L'écart n'est pas expliqué ici (mesure faite sous une charge de 49 à 66, et
peut-être avec l'attente des ouvriers).

**Le coût par appel dans takalaya** (rejeu Rust, chronomètre par appel, un passage) : `event` 4,24 µs, `accumulate` 0,80 µs, `intern`
1,58 µs, `intern_in` 1,56 µs, `number` 2,08 µs, `quantity` 2,02 µs, `add_provenance` 0,30 µs, `allocated` 0,04 µs. Par le pont, la bascule
mesurait 6,5 µs pour un événement (ses quatre appels) et 1,2 µs pour un lien : le pont et Python ajoutent ~1,5 µs à un événement et
~0,4 µs à un lien.

**Le profil du rejeu** (échantillonneur à moi, voir §1 ; 8 546 échantillons) :
- la recherche dans les arbres B des grandes tables (`BTreeMap::entry` → `search_tree`, comparaisons de `Key`) : ~40 % du rejeu ;
  l'insertion elle-même ~5 % ;
- `malloc` / `free` de la glibc : ~25 % ; 11,1 millions d'allocations pour 4,1 millions d'appels ;
- `notion_in` (symboles, `bind`) ~9 % ; `check_values` (valeurs fermées) ~4 % ; la table des provenances ~3 % ; la croissance de la
  table des empreintes ~2,6 %.

| pas | changement | rejeu, temps processeur (avant → après, 10 passages en alternance) | base |
|---|---|---|---|
| 1 (D124) | tranches sans `Box<dyn Iterator>` | min 3,31 → 3,16 s ; médiane 3,74 → 3,66 s | `cmp` égale |

## 1. Les outils de mesure

- `enregistrer_flux.py` (dossier de la session) : remplace `takalaya.Takalaya` par une enveloppe qui note chaque appel (méthode, arguments,
  résultat) dans un fichier binaire, et `ingerer_parallele` par une version qui sauve la base juste après l'écriture puis s'arrête.
  Aucun fichier de `poc/data/` n'est écrit (vérifié par `find -newer`).
- `banc-ecriture` (une crate Rust à part qui dépend de l'arbre `takalaya-ecriture` par chemin) : lit le flux, le rejoue sur `Takalaya`,
  vérifie chaque id rendu, sauve la base. Options : `--fois N`, `--par-sorte` (chronomètre par sorte d'appel), `--profil` (échantillonneur),
  `--allocs` (compte des allocations).
- L'échantillonneur : `perf` n'est pas installé et `perf_event_paranoid` vaut 3. Un signal `SIGPROF` (minuterie de temps processeur) note
  l'adresse courante et remonte la pile par les pointeurs de cadre (binaire compilé avec `-C force-frame-pointers=yes`) ; `addr2line`
  nomme les adresses, inlines compris. La libc n'a pas de symboles : ses échantillons sont rangés par voisinage (`free`, `malloc`).
- Le compte des allocations : un allocateur global à moi (au-dessus de celui du système) compte chaque allocation et note la pile d'une
  sur 61.
- La référence « avant » : un second arbre détaché sur `b27fd17` (origin/main au départ) et une copie du banc qui en dépend ; les deux
  binaires sont lancés passage par passage, en alternance (A, B, B, A…), en temps processeur du fil.

## 2. Pas 1 — une tranche se parcourt sans allocation (D124)

**Le défaut.** `Adj::slice`, `family`, `famrole_range` et `iter` (`memory/adj.rs`) rendaient un `Box<dyn Iterator>` : une allocation à
chaque lecture d'une tranche. Le compte des allocations par pile, sur le flux réel : `general_role` (lu pour chaque partie vérifiée par
`check_values`, et pour chaque `accumulate`) 25 % des allocations, `head` (chaque pas de la projection d'un composé, `is_compound`) 20 %,
`parts` 5 %.

**Ce qui a été fait.** Les quatre lectures rendent `AdjIter`, un itérateur concret (le tableau trié ou une plage de l'arbre B) qui rend
les mêmes paires dans le même ordre.

**Mesuré.** Rejeu, 10 passages en alternance : min 3,31 → 3,16 s, médiane 3,74 → 3,66 s. Base identique (`cmp`) ; par le pont (l'écrivain
de Cortex sur le nouveau module, chargé par son chemin) : base identique, 6,91 s. Tests : 188 verts, clippy 0 avec et sans `python`,
Python 14/14.

## 3. Ce qui reste

- Le chantier principal : la recherche dans les arbres B (~40 % du rejeu).
- Les allocations restantes : le squelette d'un composé (un `Vec` par appel), `parts` dans la projection, la croissance des petits
  tableaux, la provenance.
- Une API d'écriture qui garde les ids sans forcer de petits lots (point 3 de la tâche).

## 4. Commits

takalaya : `7ce5a37` (pas 1, D124).
