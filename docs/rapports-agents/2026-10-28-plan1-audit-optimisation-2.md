# Second audit d'optimisation (plan 1) — ce que le premier audit a manqué

État : **fini** (28 octobre 2026, 02 h 30). Lecture seule : aucun fichier des dépôts n'a été modifié, sauf ce rapport. La carte graphique
n'a servi à aucun calcul (lectures `nvidia-smi` seulement). Les essais sont dans
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti2/` (copie de ce rapport :
`.../opti2/RAPPORT.md`).

Le premier audit est `docs/recherche/audit-optimisation.md`. Ses points (spaCy nom par nom, `carriere.py`, tour 2 de la passe A, tables
Large non gelées, `load` au lieu d'`Archive.open` dans cinq programmes, décodage D1–D5, `save` en mémoire, nuit sans k meilleurs,
12 ouvriers d'ingestion, lecteur V2 en série, `closests`, pli V3, `profile.release`, D7–D9, point 15) ne sont pas refaits ici.

**Notation.** **[mesuré]** = chronométré pendant cet audit, ou lu dans un rapport ou un journal existant (le fichier est nommé).
**[estimé]** = calculé ; le calcul est donné.

**Charge de la machine pendant les mesures** (`uptime`, sur 80 fils) : de 5 à 83. D'autres agents entraînaient (modèle d'interaction
monde B, pilote), ingéraient (Wikipédia parts 1 à 4, sous cProfile), testaient (`moyeux_nuit` sur 31 cœurs) et produisaient le jeu
d'opérations du code (20 processus). Chaque mesure courte a été répétée ; les comparaisons sont faites par paires alternées sur un même
cœur fixé par `taskset`.

## 0. Les mots employés

- **Nœud NUMA.** La machine a deux processeurs. Chacun a ses propres barrettes de mémoire (32 Go chacun). Un « nœud » = un processeur
  et sa mémoire. Les fils 0–19 et 40–59 sont sur le nœud 0 ; les fils 20–39 et 60–79 sur le nœud 1 [mesuré, `lscpu`].
- **Mémoire locale / distante.** Un programme qui tourne sur le nœud 1 et lit une page rangée dans la mémoire du nœud 1 lit en local.
  S'il lit une page rangée sur le nœud 0, la lecture traverse le lien entre les deux processeurs : c'est une lecture distante, plus
  lente. Exemple mesuré plus bas : un saut de pointeur coûte 191–198 ns en local, 257–272 ns en distant.
- **Allocateur.** La bibliothèque qui donne la mémoire au programme quand il crée un objet (`malloc`). Par défaut celle de la glibc.
  jemalloc est un autre allocateur, déjà installé sur la machine (`/usr/lib/x86_64-linux-gnu/libjemalloc.so.2`) ; on peut le substituer
  sans recompiler par la variable `LD_PRELOAD`.
- **Ouvrier de chargement, collation.** Pendant un entraînement, des processus « ouvriers » préparent les lots pendant que la carte
  calcule. Préparer un lot à partir des exemples s'appelle la collation. Si la collation est plus lente que le calcul, la carte attend :
  l'entraînement est « borné par le chargement ».
- **Synchronisation avec la carte.** Lire une valeur calculée sur la carte depuis Python (`float(t)`, `.item()`) oblige le processeur à
  attendre que la carte ait fini tout ce qui précède. Tant qu'il attend, il ne prépare pas le pas suivant.

## 1. Les nouveaux goulots, classés par gain rapporté à l'effort

Chaque point est expliqué, puis résumé dans le tableau du §1.15.

### 1.1 Le pilote est borné par la collation : la carte attend

- **Où** : `poc/pilote/entrainer.py:51` (`collationner`), appelé par `_Collation` (`:136`) dans 6 ouvriers (`--ouvriers 6`).
- **Mécanisme** : la collation crée un petit tenseur torch par élément : 251 286 appels à `torch.tensor` pour 40 lots, soit **6 280 par
  lot de 128** [mesuré, cProfile]. Chaque appel coûte ~10 µs.
- **Chiffre** [mesuré, 1 cœur fixé, machine à charge ~10] : **183 ms par lot** (240 ms sous le profileur). 6 ouvriers donnent au mieux
  33 lots/s sur des cœurs libres. À l'entraînement, le pilote 5 M fait ~16 pas/s : 1 305 lots par époque en 69 à 109 s
  (`data/modeles/pilote-5m.journal`, 8 époques ≈ 11 min). Pendant la mesure, les 6 ouvriers tournaient à 73–82 % d'un cœur chacun.
  Un réseau de 6,7 M paramètres sur un lot de 128 se calcule en quelques millisecondes sur la carte [estimé] : l'écart est la collation.
- **Gain attendu** : remplir des tableaux numpy et faire un seul `torch.from_numpy` par champ (gain ×10 attendu sur la collation,
  [estimé] d'après le coût de `torch.tensor`), ou collationner une fois pour toutes et ranger les lots sur le disque. Une époque passerait
  de ~80 s à ~10–15 s [estimé]. Cela compte pour la courbe de tailles 5 / 15 / 33 / 50 M du plan 4 (PLAN-REFLEXION §7.4) : quatre
  entraînements ou plus.
- **Aussi dans ce fichier** : `float(perte.detach())` à chaque pas (`:215`, une synchronisation par pas) ; `persistent_workers=False` (les
  ouvriers sont recréés à chaque époque, et pour la validation) ; AdamW sans `fused=True` (`:184`).
- **Risque** : nul si les tenseurs d'un lot sont égaux, élément par élément, avant et après (à vérifier sur quelques lots).
- **Effort** : faible (une fonction). Le pilote est en cours de travail par un autre agent : à lui transmettre.

### 1.2 Relire une part d'analyse, c'est surtout construire des `Mot` gelés

- **Où** : `poc/cortex/extraction.py:25` (`@dataclass(frozen=True, slots=True) class Mot`), construit par `cortex/analyse.py:262`
  (`_decoder`) pour chaque mot de chaque part relue.
- **Mécanisme** : une dataclass gelée (`frozen=True`) passe par `object.__setattr__` pour chaque champ à la construction. C'est lent en
  Python.
- **Chiffres** [mesuré, `opti2/formats/bench_part.py` et `bench_mot.py`, 1 cœur fixé] :
  - la part `wikipedia/part0000.gz` (57,9 Mo compressés, 237 Mo de texte, 1 763 articles, 6 032 951 mots) se relit en 12,75 s : gzip
    1,05 s, **`_decoder` 11,70 s (92 %)** ; les seuls `split` du décodage prennent 2,56 s ;
  - construire un `Mot` : **1 230 ns** comme aujourd'hui (gelé, par mots-clés) ; 866 ns gelé positionnel ; 259 ns en `NamedTuple` ;
    187 ns en dataclass `slots` non gelée.
- **Gain attendu** : 6 M mots × ~1 µs = **~6 s de moins par part, soit environ la moitié de la relecture** [estimé]. Le premier audit
  comptait 4 relectures par part et par campagne sur Wikipédia (22,7 s chacune sous charge, 13 h de processeur) : ~6 h de processeur de
  moins par campagne [estimé : 512 × 4 × ~11 s sous la même charge]. Sur 2Wiki le gain est le même en proportion, mais petit en
  absolu. Le premier audit proposait un format binaire (effort moyen) : l'essentiel du coût n'est pas le format, c'est cette
  construction.
- **Risque** : `NamedTuple` garde l'immuabilité et l'égalité par valeur ; il est aussi égal à un tuple ordinaire et itérable. Une dataclass
  non gelée perd le hachage (`__hash__` = None). À vérifier par les 472 tests de `poc/` et par des opérations identiques sur une part
  (`operations_sures`, empreinte des opérations). La base ne dépend pas de la classe : identique octet pour octet attendu.
- **Effort** : une ligne (plus les `dataclasses.replace` éventuels, aucun trouvé dans `ingestion/` et `cortex/`).

### 1.3 NUMA : l'écrivain et les lecteurs paient +27 à +34 % sur la mémoire distante

- **Où** : tous les processus longs ; aucun n'est fixé à un nœud. Le noyau répartit les pages et les déplace (`numa_balancing=1`).
- **Chiffres** [mesuré, `opti2/numa/bench_numa.py`, cœur 39 (nœud 1) fixé, mémoire forcée sur un nœud par l'appel système
  `set_mempolicy` (`opti2/numa/lier.py`), 3 paires alternées ; pages vérifiées dans `/proc/self/numa_maps` : 486 000 pages sur le nœud
  voulu, ~1 500 sur l'autre] :

  | lecture | mémoire locale | mémoire distante | écart |
  |---|---|---|---|
  | `Takalaya.load(2wiki-contextes)` | 0,93–0,95 s | 1,18–1,23 s | +27 % |
  | `links_typed` (300 000 ids tirés) | 0,583–0,605 µs | 0,786–0,807 µs | +34 % |
  | `sources_all` | 0,504–0,529 µs | 0,649–0,675 µs | +28 % |
  | collecte numpy aléatoire, 20 M dans 1 Go | 0,276–0,321 s | 0,457–0,465 s | +65 % |
  | saut de pointeur dépendant (Python compris) | 191–198 ns | 257–272 ns | +70 ns |

- **Ce qui se passe aujourd'hui** [mesuré] : le processus d'entraînement du modèle d'interaction avait 1 489 Mo sur le nœud 0 et 709 Mo
  sur le nœud 1 (32 % de pages de l'autre côté), et tournait ce jour-là sur le fil 2 puis 55. Depuis le démarrage (4 jours), le noyau a
  déplacé 340 M pages (1,3 To) et pris 3,06 × 10⁹ fautes de repérage NUMA (`/proc/vmstat`) ; 4,8 % des allocations n'ont pas eu leur
  nœud (`numa_miss`).
- **Gain attendu** : pour l'écrivain unique de la passe C (le plancher d'environ 40 min sur Wikipédia, premier audit §3.2) et pour les
  lectures de takalaya, **~10 à 15 %** si 30 à 50 % des pages sont distantes [estimé : 0,3 à 0,5 × 30 %]. Pour la carte : elle est sur
  le nœud 1 (`/sys/bus/pci/devices/0000:af:00.0/numa_node` = 1) ; le processus qui la nourrit devrait tourner sur les fils 20–39 / 60–79.
- **Remède** : dans le code, sans droits d'administrateur : `os.sched_setaffinity` (fixer les fils) et `set_mempolicy` par `ctypes`
  (comme `lier.py`), l'écrivain sur un nœud, ses ouvriers sur l'autre. `numactl` n'est pas installé (l'installer = accord de
  l'utilisateur).
- **Risque** : nul pour les octets de la base. Effort : faible.

### 1.4 jemalloc : `load` −14 %, `save` −20 %, sans recompiler

- **Où** : tous les processus Python qui chargent ou écrivent une base (l'allocateur sert aussi au Rust de takalaya, qui emploie
  l'allocateur du système).
- **Chiffres** [mesuré, `opti2/alloc/bench_alloc.py`, 7 paires alternées, cœurs 37–38 fixés, machine à charge 10–26, bruit ±20 %] :
  moyenne `load(2wiki-contextes)` 1,18 s (glibc) → **1,01 s** (jemalloc) ; `save` d'une base de 300 000 événements 0,369 → **0,296 s** ;
  `event` neuf 4,31 → 4,31 µs (égal) ; pic de mémoire 957 → 922 Mo (−4 %).
- **Gain attendu** : −14 % sur `load`, −20 % sur `save`, rien sur les écritures une à une. Sur wikipedia-00 (save du tampon de 9,3 Go,
  premier audit n° 7) : à remesurer après le n° 7.
- **Remède** : `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libjemalloc.so.2` au lancement ; ou, dans takalaya, `tikv-jemallocator` comme
  allocateur global (une dépendance de plus, changement du `Cargo.toml`).
- **Risque** : aucun effet sur les octets attendu (les clés sont des entiers, pas des adresses) ; à vérifier par `cmp` d'une base
  reconstruite. Effort : trivial.

### 1.5 Le lecteur V2 s'entraîne par lots de 7 000 jetons, pas 16 384, et synchronise 3 fois par pas

- **Où** : `poc/ingestion/entrainer_lecteur_paragraphe.py:531-532` (`JETONS_PAR_LOT = 16384`, `PARAGRAPHES_PAR_LOT = 96`) et `:827`
  (`cumul[nom] += float(v.detach())` pour les 3 pertes, à chaque pas).
- **Ce que la mesure exclut** : le chargement n'est pas le goulot. Un ouvrier fait **1 249 paragraphes/s** (json 0,041 ms, `encoder_ligne`
  0,352 ms, lots et tableaux 0,408 ms par paragraphe) ; 16 ouvriers ≈ 20 000 p/s, pour 1 470 p/s consommés à l'entraînement [mesuré,
  `opti2/formats/bench_chargeur_v2.py` ; journal `journaux/lecteur_v2/entrainement.journal`]. 16 ouvriers sont 13 de trop : 2 à 4
  suffisent, et libèrent des cœurs pour les autres agents.
- **Ce que la mesure montre** [mesuré, `opti2/formats/jetons_v2.py`, 3 000 paragraphes d'une part du train] : un paragraphe fait 78 jetons
  en moyenne (médiane 66, p90 141) ; c'est la borne de **96 paragraphes** qui coupe les lots, pas celle des jetons : 91 paragraphes et
  ~7 000 jetons par lot, soit 43 % de la borne de 16 384. Remplissage utile 94 %. D'où ~16 pas/s, ~62 ms par pas [estimé : 1 470 / 91].
- **Mécanisme supposé** : sur des lots de 7 000 jetons (d = 512, 8 couches), chaque pas lance des centaines de petits calculs sur la carte ;
  les 3 synchronisations par pas empêchent le processeur de préparer le pas suivant pendant que la carte calcule.
- **Gain attendu** : retirer les synchronisations (cumuler les pertes sur la carte, lire tous les 100 pas) : 5 à 10 % [estimé]. Monter la
  borne de paragraphes vers ~200 (lots de ~16 000 jetons) : jusqu'à ×1,3 à ×1,8 si le pas est borné par les lancements [estimé, à
  confirmer par `torch.profiler` quand la carte est libre]. Une course fait 5 époques ≈ 8 550 s (2 h 23) : c'est l'entraînement le plus
  long de la chaîne.
- **Risque** : retirer les synchronisations ne change rien au calcul. Doubler le lot change l'optimisation (deux fois moins de pas) : à
  revalider par le F1 du test Wikipédia (0,839 aujourd'hui) — c'est une décision de l'utilisateur.
- **Effort** : faible.

### 1.6 Les programmes qui chargent encore la base en entier : 25 appels, pas 5

- **Où** : le premier audit en citait cinq (`requetes`, `compose`, `marcheur`, `banc_extracteur`, `interaction_trajectoires`). Les
  trajectoires et le pilote sont déjà passés à `Archive.open`. Restent [mesuré, `grep Takalaya.load`] : `mesures/couverture.py:612`,
  `editabilite.py:595,602`, `audit_lecteur_v2.py:165-166`, `banc_musique.py:462`, `tracer_fait.py:745`, `banc_wikidata.py:227`,
  `audit_musique.py:129`, `interaction_mesurer.py:595`, `banc_extracteur.py:1042`, `audit_banc.py:390`, `jeux/generer.py:146`,
  `ingestion/consolidation.py:474`, **`ingestion/precisions.py:910`** (dans chaque ouvrier « spawn » de `mesurer_chaines` : 8 copies),
  `precisions.py:973`, `ingestion/entrainer_lecteur.py:89`, `cortex/graph_takalaya.py:59`, `intellect/depart.py:348`, `requetes.py:642`,
  `sans_modele.py:238`, `traces.py:115`, `compose.py:890`, `plongements.py:144`, `ancres.py:185`, **`entrainer_marcheur.py:64`** (dans
  chaque ouvrier « spawn »), `marcheur.py:1786`, `code_python/vers_v3.py:939`.
- **Gain** : 0,9 s et 433 Mo par processus sur 2wiki-contextes, 4,8 s et 1,7 Go sur 2wiki-tout (chiffres du premier audit), multipliés par
  le nombre d'ouvriers. Ceux qui écrivent (`editabilite`, `consolidation`, `precisions` en passe) doivent garder `load`.
- **Effort** : faible par appel, après le gel des tables (premier audit n° 4).

### 1.7 Le banc, la couverture et `compose` tournent sur un seul cœur

- **Où** : `mesures/banc_extracteur.py`, `mesures/couverture.py`, `intellect/compose.py` : aucun `Pool` [mesuré, `grep`].
- **Chiffres** [mesuré, rapports] : banc du train **660 s** (`banc_extracteur.train.json`), banc wikidata-test 204 s, banc du dev 73 s
  (`canonique8`), couverture 102 s (`2wiki-contextes.couverture.json`), `compose` 40–47 s. Le banc du train est refait pour chaque
  `train.sachable.json`.
- **Gain attendu** : après le n° 1 du premier audit (spaCy par lots, ÷4), découper les questions en 16 tranches sur une archive partagée
  (`Archive.open`, 0 octet copié) : banc du train ~660 → ~15 s [estimé : 660 / 4 / 12 utiles], couverture ~102 → ~10 s.
- **Risque** : sorties rangées dans l'ordre des questions (`imap`, pas `imap_unordered`) : identiques. Effort : faible à moyen.

### 1.8 OpenBLAS lance 64 fils dans chaque processus, et ils tournent à vide

- **Où** : tout processus qui importe numpy (`scipy-openblas 0.3.34`, `MAX_THREADS=64`) ; torch ajoute 40 fils de calcul.
- **Chiffres** [mesuré] : `import numpy` = 0,215 s réelles mais **4,8 s de processeur** ; `import spacy, torch` = 2,46 s réelles, 10,5 s de
  processeur ; avec `OMP_NUM_THREADS=1` : 2,27 s réelles, 1,98 s de processeur. Un processus fraîchement lancé compte 64 fils.
- **Mécanisme** : les fils d'OpenBLAS attendent en tournant (attente active) au démarrage et après chaque appel. Avec 16 à 24 ouvriers par
  programme et plusieurs programmes à la fois, ils prennent du processeur aux autres.
- **Gain** : ~4,5 s de processeur par processus lancé, plus le temps volé pendant les calculs numpy des ouvriers [non mesuré]. Seul
  `passe_lecteur.py:131` limite torch à 1 fil.
- **Remède** : `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1` dans l'environnement des ouvriers (avant l'import de numpy), sauf les
  processus qui font du calcul numpy lourd. Risque : nul sur les résultats (le calcul est le même). Effort : trivial.

### 1.9 La compilation de takalaya avec LTO coûte ×3 à chaque recompilation

- **Chiffres** [mesuré, copie de `takalaya` HEAD `aff246e` dans `opti2/rust/`, `-j 8`] : `cargo test --no-run` à froid 16 s, les 170 tests
  en 2 s, recompilation des tests après `touch src/lib.rs` 1,9 s ; `cargo build --release --features python` à froid 21 s,
  **recompilation 14,3 s** ; avec `lto = "fat"` et `codegen-units = 1` (proposé par le premier audit, n° 13) : à froid 54 s,
  **recompilation 45 s**.
- **Proposition** : garder `[profile.release]` rapide et ajouter un profil à part (par exemple `[profile.dist]`, `inherits = "release"`,
  `lto = "fat"`, `codegen-units = 1`) pour le module installé avant une longue course. Le gain de 3 à 8 % du premier audit reste, sans
  payer 30 s à chaque essai.
- **Déjà bien** : rustc 1.99 lie avec LLD (`.comment` du `.so` : « Linker: LLD 23.1.1 ») : `mold` n'apporterait presque rien. `sccache` :
  sans intérêt pour 16 à 21 s à froid.

### 1.10 La suite pytest sur un seul processus

- **Chiffres** [mesuré, `taskset -c 70-75`, sans carte] : 472 tests en 31,8 s (34,2 s avec le lancement). Les plus lents :
  `test_boucle_d_inference` 5,3 s, `test_la_nouvelle_boucle_rend_les_memes_conversations` 2,9 s, `test_apprentissage_et_marche` 2,8 s,
  `test_relations_et_sauts` 1,7 s.
- **Gain** : `pytest-xdist -n 8` : ~10 s [estimé : 5,3 s le plus long + ~3 s d'import par ouvrier]. Demande d'ajouter une dépendance
  (accord de l'utilisateur). Effort : trivial.

### 1.11 Le modèle d'interaction attend l'exécuteur pendant l'évaluation

- **Où** : `intellect/interaction_modele.py:446` et `:586` : `executeur.executer(requete, …)` est appelé dans la boucle de décodage, pendant
  que la carte n'a rien à faire.
- **Chiffre** : 12 576 questions × 4,29 requêtes × 0,79 ms ≈ 43 s d'exécuteur en série [estimé, chiffres de PLAN-AGENT §9.5 et du premier
  audit], sur une évaluation de 272–287 s.
- **Remède** : deux demi-lots en alternance (la carte décode l'un pendant que le processeur exécute les requêtes de l'autre). Gain : jusqu'à
  ces 43 s, moins une fois spaCy corrigé (n° 1 du premier audit). Effort moyen ; la boucle est en cours de réécriture (graphe CUDA).

### 1.12 orjson, isal, zstd : petits gains mesurés

[mesuré, bibliothèques installées dans `opti2/pylib`, pas dans le `.venv`]
- `json.loads` d'une ligne du jeu V2 : 41 µs → 15 µs (orjson) ; les graphies de 2wiki-tout (57 Mo) : 1,13 s → 0,56 s, objets égaux ;
  `dev.json` de 2Wiki : 0,42 → 0,32 s. Aucun programme mesuré n'est borné par le json : gain de l'ordre de la seconde par processus.
- Décompresser `wikipedia/part0000.gz` : gzip 1,05 s, isal 0,53 s (octets identiques), zstd niveau 3 0,29 s (46,6 Mo au lieu de 57,9),
  lz4 0,22 s (73,9 Mo). La décompression ne fait que 8 % de la relecture (voir 1.2) : à ne faire qu'avec un changement de format.

### 1.13 PyPy pour les ouvriers de la passe C : préparé, non mesuré

- Les ouvriers de la passe C ne font que du Python pur (règles, `operations_sures`) ; seul numpy est importé dans ce chemin. PyPy 3.11
  v7.3.20 et numpy 2.4.6 ont été installés dans `opti2/pypy-dl/` et le banc `opti2/pypy/ops_bench.py` est écrit (il compare le temps et
  l'empreinte des opérations entre les deux interpréteurs).
- Mesure CPython [mesuré, cœur 36 fixé] : 246 articles de wikidata-test (195 091 mots, 77 794 opérations) en 9,2–10,3 s, soit ~27
  articles/s par cœur.
- **Le lancement de PyPy a été refusé par le système de permissions** (binaire téléchargé). À lancer par l'utilisateur s'il le veut :
  `taskset -c 36 .../opti2/pypy-dl/pypy3.11-v7.3.20-linux64/bin/pypy3 .../opti2/pypy/ops_bench.py wikidata-test 0,10 300` et comparer
  `operations_s_tours_1_2_3` et `empreinte` à la ligne CPython. Le commentaire de `cortex/parallele.py:7` (PyPy 1,8× plus lent) porte sur
  l'analyse spaCy, pas sur les règles.

### 1.14 Ce qui a été regardé et n'est pas un goulot

- La carte n'est pas bridée par sa puissance (voir §3.1). Le PCIe gen 3 n'est pas un goulot (§3.2).
- Le chargeur du lecteur V2 (1.5). Les jeux d'entraînement de l'interaction et du pilote sont petits (129 Mo, 76 Mo) et lus une fois.
- Les graphies (215 s) sont déjà en cache (`<base>.graphies.json`). Les lemmes ont désormais un cache (`poc/data/cache/lemmes`, 19 Mo).
- `Lots.epoque` du pilote : 1,5 s par époque sur 166 978 démonstrations [mesuré] : négligeable.
- La passe B ne refait pas le lecteur V1 : `passe_lecteur_paragraphe.py:152` écrit dans `lecteur_paragraphe_v2` pour un modèle V2.

### 1.15 Résumé (la synthèse des points 1.1 à 1.13)

| n° | où | chiffre | gain attendu | risque | effort |
|---|---|---|---|---|---|
| 1.1 | `pilote/entrainer.py:51` | 183 ms par lot, 6 280 `torch.tensor` par lot ; ~16 pas/s | époque ~80 s → ~10–15 s | nul (tenseurs égaux) | faible |
| 1.2 | `extraction.py:25` `Mot` gelé | 1 230 ns par mot ; 92 % de la relecture | −50 % de relecture, ~6 h CPU par campagne Wikipédia | à tester (hachage) | 1 ligne |
| 1.3 | NUMA, aucun processus fixé | distant +27 à +34 % (takalaya) | ~10–15 % sur l'écrivain | nul | faible |
| 1.4 | allocateur glibc | `load` −14 %, `save` −20 % avec jemalloc | idem | à vérifier par `cmp` | trivial |
| 1.5 | lecteur V2, lots de 96 paragraphes, 3 synchronisations par pas | 7 000 jetons par pas ; chargeur 20 000 p/s pour 1 470 | 5–10 % sûrs ; ×1,3–1,8 si lots plus grands | revalider le F1 | faible |
| 1.6 | 25 `Takalaya.load` | 0,9–4,8 s, 0,4–1,7 Go par processus | mémoire partagée | écritures : garder `load` | faible |
| 1.7 | banc, couverture, compose sur 1 cœur | banc train 660 s | ~15 s | nul (ordre gardé) | faible à moyen |
| 1.8 | OpenBLAS 64 fils | 4,8 s CPU par `import numpy` | ~4,5 s CPU par processus | nul | trivial |
| 1.9 | LTO dans `release` | recompilation 14 s → 45 s | garder 14 s | nul | trivial |
| 1.10 | pytest | 34 s | ~10 s | nul | trivial (accord : dépendance) |
| 1.11 | exécuteur dans la boucle de décodage | ~43 s sur 280 s | jusqu'à −15 % de l'évaluation | nul | moyen |
| 1.12 | json, gzip | ~1 s par processus | faible | nul | faible |
| 1.13 | PyPy pour la passe C | non mesuré | inconnu | à mesurer | — |

## 2. L'inventaire des programmes de plus de ~10 s

Pour chaque programme : la durée réelle relevée (fichier source), ce que le premier audit a traité, et ce qui reste (renvoi au §1).
« P1-n » = le point n du premier audit.

| programme | durée réelle | source | traité par le premier audit | reste |
|---|---|---|---|---|
| Analyse spaCy, Wikipédia (512 parts) | 5 h 49 réelles, 82 h CPU à 20 processus | P1 §4 | `attribute_ruler` 23 % « à creuser », 1,8 Go par processus | rien : ne sera pas refaite |
| Analyse spaCy, 2wiki-contextes | 23 s à 15 processus | PLAN-INTELLECT l. 693 | — | rien |
| Relecture d'une part d'analyse | 12,75 s (cœur calme), 22,7 s (sous charge) | mesuré / P1 §4 | format binaire (effort moyen) | **1.2** (92 % = `Mot` gelé) |
| Passe A (lecteur par phrase) | 2wiki-tout 380 s ; contextes 62 s ; wikidata-test 363 s ; MuSiQue 5 s | `analyse/*/lecteur/seuils.json` | P1-3 (tour 2), 7 processus | 1.2, 1.8 |
| Passe B (lecteur V2) | 2wiki-tout 785 s ; contextes 150–163 s ; wikidata-test 282–374 s ; MuSiQue 52–60 s | `lecteur_paragraphe_v2/seuils.json`, `passes.journal` | P1-10 | — |
| Passe C (ingestion) | 2wiki-tout 174 s (dont écriture 94, précisions 24,6, consolidation 18,8, homonymes 10,7, groupes 9) ; contextes 33 s ; wikipedia-00 1 175 s (24 parts) ; wikipedia-p4 729 s (4 parts, 8 processus) | `takalaya/*.rapport.json` | P1-2, 7, 9, point 15 | 1.2, 1.3, 1.4, 1.8 |
| Entraînement du lecteur V2 | 5 époques de 1 649 à 1 755 s ≈ 8 550 s (2 h 23), 1 470 p/s | `journaux/lecteur_v2/entrainement*.journal` | « déjà bien » | **1.5** |
| Entraînement du lecteur par phrase | 391 à 790 s | `modeles/lecteur.*.rapport.json` | — | rien (rare) |
| Entraînement de l'interface générative | v1 64 min (15 époques), v2 38 min | journaux TensorBoard | D9 | — |
| Mesures de l'interface | eval-externes 603 s, test 173 s, questions 10–13 s | `interface.mesures.json` | D10 (priorité basse) | — |
| Trajectoires d'interaction | train 262 s (monde B 179 s), dialogues 47–59 s, dev 7–9 s | `jeux/interaction/*.resume.json` | P1-5 (fait : `Archive.open`) | 1.12 (graphies 1,1 s par ouvrier) |
| Entraînement du modèle d'interaction | v1 1 566 s, v3 1 984 s, v3-rapide 23 min, monde B 21 min (en cours) | PLAN-AGENT §9.5, journaux | D7, D8, D9 (en cours) | — |
| Évaluation du modèle d'interaction | 272–287 s | PLAN-AGENT §9.5 | D1–D5 | **1.11** |
| Démonstrations du pilote | train 357 s, dev 9 s | `jeux/pilote/*.resume.json` | (nouveau) | — |
| Entraînement du pilote 5 M | 8 × 69–109 s ≈ 11 min | `modeles/pilote-5m.journal` | (nouveau) | **1.1** |
| Marcheur : entraînement / évaluation | 2 à 39 min / 2 248 s | journaux TensorBoard / P1 §5 | — | 1.6 (`spawn` + `load`) ; remplacé par l'interaction : priorité basse |
| Banc de l'extracteur | dev 73 s, train 660 s, wikidata-test 204 s | `mesures/banc_extracteur.*.json` | P1-1 (spaCy), P1-5 | **1.7**, 1.6 |
| `couverture.py` | 102 s | `2wiki-contextes.couverture.json` | P1-1 | 1.7, 1.6 |
| `compose.py` | 40–47 s | P1 §5 | P1-1, P1-5 | 1.7 |
| Jeux sachables | < 10 s (lit le banc) | `jeu_sachable.py` | — | le coût est le banc (1.7) |
| Wikidata : dump / base / alignement | 1 647 s (1,06 To lus) / 497 s / 497 s | `wikidata/extrait/*.stats.json`, `alignement.journal` | — | rien : faits une fois |
| La nuit | 107 s, 48 Go | P1-8 | P1-8 | — |
| Analyseur Python + `vers_v3` | ~16 s ; 873 682 opérations en 4,8 s | P1 §6, PLAN-AGENT | C1–C5 | — |
| pytest (472 tests) | 34 s | mesuré | — | **1.10** |
| `cargo test` | build à froid 16 s, tests 2 s | mesuré | — | rien |
| Compilation du module Python | 21 s à froid, 14 s en recompilation (45 s avec LTO) | mesuré | P1-13 | **1.9** |

## 3. La machine et le système

### 3.1 La carte : la limite de 300 W n'est pas atteinte

- Pendant l'entraînement du modèle d'interaction monde B (`--compiler`, SM à 100 %) [mesuré, `nvidia-smi dmon`, 12 s] : **234 à 249 W**
  sur 300 W permis, 2 842 MHz (maximum 3 090), 67–70 °C, ventilateur 44 %. Aucune raison de bridage active ; le compteur « SW Power
  Capping » vaut **0,29 s depuis le démarrage** (4 jours).
- Conclusion : passer à 350 W ne ferait rien gagner aux entraînements actuels [mesuré]. À revoir seulement si un modèle plus gros
  colle à 300 W. Risque thermique : la carte monte de 53 °C à 68–70 °C sous charge à 240 W ; 50 W de plus la rapprocheraient de sa
  zone de bridage thermique [estimé].

### 3.2 PCIe gen 3 x16 : pas un goulot

- Pendant le même entraînement : **13 à 97 Mo/s** reçus par la carte [mesuré, `dmon`], pour ~12 000 Mo/s utiles en gen 3 x16 [fiche
  technique PCIe]. Un lot du lecteur V2 (~7 000 jetons, quelques tableaux int64) pèse moins de 1 Mo [estimé].
- `pin_memory` : seul l'entraînement d'interaction épingle ses lots (`interaction_entrainer.py:157`). Le lecteur V2, l'interface et le
  pilote passent `non_blocking=True` sur de la mémoire non épinglée (la copie reste synchrone) ; vu la taille des lots, le coût est
  faible [estimé].
- TF32 : activé dans deux entraînements ; tous calculent sous `autocast` bf16, donc les produits matriciels sont déjà en bf16 : rien à
  gagner.

### 3.3 Le processeur

- Serveur HPE ProLiant ML350 Gen10, 2 × Xeon Gold 6138. **Aucun pilote cpufreq** : la fréquence est gérée par le microprogramme HPE
  (réglage « Power Regulator » du BIOS). Le turbo fonctionne [mesuré, `/proc/cpuinfo`] : 2,4 à 3,07 GHz sous charge, 2,94 GHz sur un
  cœur seul pendant que d'autres travaillent (base 2,0 GHz). La fréquence du « uncore » (cache L3 et contrôleur mémoire) est déjà à son
  maximum, 2,4 GHz (`intel_uncore_frequency`). La limite de puissance des processeurs (RAPL) vaut 125 W, leur TDP.
- Gain possible par le BIOS (« Static High Performance », biais énergie/performance au maximum) : 0 à 5 % [estimé], redémarrage
  nécessaire. Peu de gain : le turbo est déjà actif.

### 3.4 La mémoire, le swap, les grandes pages

- **Swap** : 18 Go occupés au moment de la mesure, sur `sdc3`, le même disque que les données ; `vm.swappiness = 60`. Les arrêts dus à la
  mémoire totalisent 280 s en 4 jours (`/proc/pressure/memory`) : faible. Un pic comme celui de la nuit (48 Go) pousse en swap.
- **Grandes pages transparentes (THP)** `always`, défragmentation `madvise` ; 8,7 Go de pages de 2 Mo en service. À garder : elles réduisent
  les défauts de cache d'adresses pour les tables de hachage de takalaya, et le noyau 6.12 ne recopie plus 2 Mo à une écriture après
  `fork`.
- **NUMA** : voir 1.3. `kernel.numa_balancing = 1` déplace les pages vers le nœud qui les lit ; une fois les processus fixés (1.3), il
  n'aurait plus rien à faire.

### 3.5 Les disques

- `sdc` (Samsung 870 EVO SATA, 2 To) porte le système, les données et le swap ; 553 Mo/s en lecture séquentielle (premier audit). Aucune
  mesure de cet audit n'est bornée par le disque : relire une part est borné par le processeur (12,75 s de calcul pour 58 Mo).
- `sda` et `sdb` : deux SSD HPE MK000480GWCEV de 447 Go, ordonnanceur `mq-deadline`, lecture anticipée 256 Ko. `sda` porte les partitions
  d'un autre système : ne pas y toucher. `sdb` est vide.
- Le disque deviendra la limite quand les 22 bases de Wikipédia (~107 Go, plus que les 62 Go de mémoire) seront lues en archive : des
  lectures de pages au hasard. `sdb` les recevrait sans gêner `sdc` (décision de l'utilisateur).

### 3.6 Python et Rust

- Python 3.13.5 avec GIL. La version sans GIL et le JIT de 3.13 demandent de reconstruire PyO3, spaCy et thinc ; le JIT de 3.13 est
  expérimental et ne promet que quelques pour cent : pas recommandé. PyPy : voir 1.13.
- Il n'y a pas de `.venv-pypy` à la racine de Cortex (vérifié : `ls -a`). PyPy a été installé dans le dossier de l'audit seulement.
- Rust : rustc 1.99.1, éditeur de liens LLD par défaut (1.9).

## 4. Les réglages système à proposer à l'utilisateur (aucun n'a été fait)

1. **Fixer les processus longs à un nœud NUMA** — ce n'est pas un réglage système, c'est du code (1.3) ; aucun droit nécessaire. Gain
   ~10–15 % sur l'écrivain et les lectures de takalaya [estimé sur la mesure +27–34 %]. Si l'utilisateur préfère un outil : installer
   `numactl` (`apt install numactl`, droits administrateur) et lancer l'écrivain par `numactl --cpunodebind=1 --membind=1`.
2. **jemalloc par `LD_PRELOAD`** pour les programmes qui chargent ou sauvent une base (1.4) : aucune installation, la bibliothèque est
   là. Gain −14 % `load`, −20 % `save`.
3. **`OMP_NUM_THREADS=1` / `OPENBLAS_NUM_THREADS=1` pour les ouvriers** (1.8) : variable d'environnement.
4. **Swap** : `vm.swappiness = 10` (droits administrateur, `sysctl`) et, si `sdb` devient le disque de travail, y mettre le swap pour qu'il
   ne partage plus le lien SATA des données. Gain : pas de chiffre mesurable aujourd'hui (280 s d'arrêts en 4 jours) ; c'est une
   protection pour les pics (nuit, `save`).
5. **`sdb` comme disque des bases de Wikipédia** lues en archive (décision de l'utilisateur, déjà notée par le premier audit) : 447 Go,
   assez pour les ~107 Go de bases [estimé].
6. **Limite de puissance de la carte à 350 W** : **ne pas faire** pour l'instant, mesuré inutile (3.1).
7. **BIOS HPE « Static High Performance »** : 0–5 % [estimé], redémarrage ; faible priorité.
8. **`pytest-xdist`** dans `requirements.txt` (1.10) : ajout d'une dépendance.
9. **`numa_balancing = 0`** : seulement après l'étape 1 (processus fixés) ; sinon il garde son utilité.

## 5. Fichiers de l'audit

Tous dans `/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti2/` :
- `numa/lier.py` (politique mémoire puis `exec`), `numa/bench_numa.py`, `numa/numa.out` ;
- `alloc/bench_alloc.py`, `alloc/alloc.out` ;
- `formats/bench_part.py` (`part.out`), `formats/bench_mot.py` (`mot.out`), `formats/bench_chargeur_v2.py` (`chargeur_v2.out`),
  `formats/jetons_v2.py`, `formats/bench_pilote.py` ;
- `pypy/ops_bench.py`, `pypy-dl/` (PyPy 3.11 et numpy, non lancés) ;
- `rust/` (copie de takalaya HEAD, `target/`, `target-lto/`, rapport `--timings` dans `target/cargo-timings/`) ;
- `pylib/` (orjson, msgspec, isal, zstandard, lz4, hors du `.venv`).

## 6. Ce qui reste

- Mesurer le pas du lecteur V2 avec `torch.profiler` quand la carte est libre (1.5) : borné par les lancements ou par le calcul.
- Lancer le banc PyPy (1.13), si l'utilisateur l'autorise.
- Répéter la mesure jemalloc (1.4) sur une machine calme et sur `save` de wikipedia-00.

## Commits

- `afde0c0` — premiers relevés.
- ce commit — le rapport complet.
