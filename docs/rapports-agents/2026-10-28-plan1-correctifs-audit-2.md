# Plan 1 — correctifs du second audit d'optimisation (28 octobre 2026)

Agent : correctifs du second audit (Opus). Source : `docs/rapports-agents/2026-10-28-plan1-audit-optimisation-2.md` (les numéros §1.n
ci-dessous sont les siens). Décision de l'utilisateur : tout ce qu'un agent peut corriger est corrigé ; ce qui demande un redémarrage, un
réglage du système ou une nouvelle dépendance est consigné dans `docs/rapports-agents/2026-10-28-reglages-systeme-a-faire.md`.

Règle de preuve : rien ne change dans les résultats (bases identiques octet pour octet par `cmp`, verdicts du banc et réponses de
`compose` identiques, pytest vert). Les sorties d'essai sont à moi (`poc/data/takalaya/opti2-*.rkyv`, le dossier temporaire de la session
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/c2/`).

État : **fini** (28 octobre 2026, ~03 h 30).

**Comment l'identité est prouvée sans être gêné par le travail des autres agents.** Le dossier de travail de Cortex contient des
modifications non commitées d'autres agents (`ingestion/entites.py`, `vers_takalaya.py`, `regles/*.py`…). Pour qu'une différence de base
ne puisse venir que de mon changement, je reconstruis dans deux arbres git propres (`git worktree`, au commit `HEAD`) : `arbre-avant`
(le code commité, sans mon changement) et `arbre-apres` (le même plus mon changement), avec `poc/data` en lien symbolique vers les vraies
données. Les deux bases sont comparées par `cmp` à la base canonique `poc/data/takalaya/2wiki-contextes.rkyv`.

## Chiffres bruts

| point | mesure | avant | après | preuve d'identité |
|---|---|---|---|---|
| §1.2 `Mot` | relire `wikipedia/part0000.gz` (6 032 951 mots), cœur 78 fixé, 3 paires alternées, charge 21–38 | 13,79 / 13,94 / 14,02 s | 6,86 / 7,30 / 7,35 s (÷ 1,9) | empreinte des 6 032 951 `Mot` (sept champs, `est_notion`, hachage = hachage du tuple des champs) : `7cfc73bb9be27bc0` avant et après |
| §1.2 `Mot` | relire les 512 parts de `2wiki-contextes` (3 971 897 mots) | 21,4 s (avec empreinte) | 13,5 s (avec empreinte) | empreinte `cbb93f0743398916` avant et après |
| §1.2 `Mot` | ingestion de `2wiki-contextes` (16 ouvriers) | 51,0 s réelles, 552 s de processeur, charge 42 | 62,7 s réelles, 601 s de processeur, charge 14 | les deux bases = canonique (`cmp`) ; sur cette petite base la relecture pèse peu, l'écart est le bruit des autres agents |
| §1.2 `Mot` | pytest (arbre propre + changement) | — | 474 passés, 30,0 s | — |
| §1.4 jemalloc | `Takalaya.load(2wiki-contextes)`, cœur 37, 4 paires alternées, charge 20–28 | 0,92 / 0,92 / 0,97 / 0,94 s | 0,78 / 0,77 / 0,80 / 0,80 s (−16 %) | — |
| §1.4 jemalloc | `event` neuf (300 000 événements) | 3,82 / 3,83 / 4,12 / 3,82 µs | 3,13 / 3,26 / 3,31 / 3,11 µs (−18 %) | — |
| §1.4 jemalloc | `save` d'une base de 300 000 événements | 0,37 / 0,32 / 0,34 / 0,33 s | 0,25 / 0,26 / 0,26 / 0,25 s (−25 %) | — |
| §1.4 jemalloc | ingestion de `2wiki-contextes` sous `poc/lancer.sh` (jemalloc + un fil), 2 paires | 34,3 / 64,9 s réelles | 34,6 / 48,0 s réelles ; pic du principal 1 099 → 1 345 Mo (+22 %) | les quatre bases = canonique (`cmp`) |
| §1.8 fils | `import numpy, spacy, torch`, 3 paires | 2,3–2,4 s réelles, 10,4–10,5 s de processeur | 2,0–2,3 s réelles, 1,7–2,0 s de processeur | — |
| §1.7 banc | banc du dev (31 120 faits), 16 ouvriers | 23,9 s réelles (verdicts 20 s) | 13,2–13,8 s (verdicts 10 s, dont la boucle des verdicts 10,0 → 1,3 s) | 31 120 verdicts (`--faits`) identiques (`cmp`), `.txt` identique, `.json` identique hors durées |
| §1.7 banc | banc du train (409 882 faits, base `2wiki-tout`), 16 ouvriers | 371,3 s réelles (verdicts 351 s), pic 6 326 Mo | 89,9 s (verdicts 80 s), pic 4 149 Mo | 409 882 verdicts identiques (`cmp`), `.txt` identique ; écrit juste 394 298 des deux côtés |
| §1.7 `compose` | `compose.py --jeu dev.json` (12 576 questions), 16 ouvriers | 11,7 / 12,1 s réelles (réponses 5 s) | 7,3 / 8,7 / 8,9 s (réponses 3 s) | `.jsonl` identique (`cmp`) ; 8 031 exacts (63,9 %) |
| §1.7 couverture | `couverture.py` sur le dev, 16 ouvriers | 41,6 s réelles | 13,5 / 17,5 s | `.txt` identique, `.json` identique hors durée et chemin du jeu |
| §1.6 `Archive.open` | ouverture de la base dans le banc, `compose`, la couverture | `load` 1,0–1,2 s (2wiki-contextes), 6,3 s (2wiki-tout) | 0,0 s | voir les lignes du dessus |
| §1.6 `Archive.open` | 13 autres programmes en lecture seule (détail au §4), chacun lancé sur une petite tâche dans les deux arbres | ex. `tracer_fait` 4,1 s / 1 119 Mo, `generer` 2,3 s / 960 Mo, `depart` 10,1 s / 1 949 Mo | 2,7 s / 451 Mo, 0,3 s / 221 Mo, 6,4 s / 1 583 Mo | toutes les sorties identiques (`cmp`), ou égales hors durées et chemins |

## 1. §1.2 — le `Mot` gelé (`poc/cortex/extraction.py`) — FAIT

**Le mécanisme.** `Mot` est la classe d'un mot analysé (forme écrite, base, catégorie, relation, gouverneur, traits, préposition). Relire
une part d'analyse (`cortex/analyse.py::_decoder`) construit un `Mot` par mot : 6 millions pour une part de Wikipédia. Une dataclass
`frozen=True` (gelée : on ne peut pas modifier un champ après la construction) remplit chaque champ par `object.__setattr__`, ce qui est
lent en Python.

**Les choix possibles, mesurés** (cœur 77 fixé, construction d'un `Mot` de sept champs, lambda comprise) :
- gelée, par mots-clés (ce qui était fait) : 1 306 ns ; gelée, positionnel : 1 016 ns ;
- non gelée avec `slots=True, unsafe_hash=True`, par mots-clés : 560 ns ; **positionnel : 280 ns** ;
- `NamedTuple` : 259 ns d'après l'audit, mais un `NamedTuple` est AUSSI un tuple : `Mot(...) == ("x", …)` devient vrai, `json.dumps` en
  ferait une liste, `dataclasses.fields` / `replace` ne marcheraient plus. Écarté : le comportement changerait.

**Ce qui a été fait.**
- `Mot` passe à `@dataclass(slots=True, unsafe_hash=True)`. `unsafe_hash=True` garde le hachage par valeur de la version gelée : c'est la
  même fonction (le hachage du tuple des sept champs, vérifié : `hash(Mot(*a)) == hash(a)` dans les deux versions). Les ensembles et les
  clés de dictionnaire se comportent pareil, l'égalité aussi (même classe, champs égaux), la représentation aussi.
- Ce qui est perdu : l'erreur `FrozenInstanceError` si un programme assigne un champ (`m.base = "x"`). Aucun code ne le fait — il lèverait
  aujourd'hui ; vérifié par `grep` dans `poc/` (aucune assignation de champ d'un `Mot`, aucun `FrozenInstanceError`, aucun
  `dataclasses.replace`/`asdict`) et par les 474 tests.
- `_decoder` construit le `Mot` en positionnel, dans l'ordre des champs (forme, base, categorie, relation, gouverneur, traits, prefixe) :
  560 → 280 ns de plus gagnées.

**Preuves.** Empreintes des `Mot` relus identiques (tableau) ; les deux bases reconstruites (`opti2-2wiki-contextes-avant.rkyv`,
`opti2-2wiki-contextes-apres.rkyv`) identiques octet pour octet à la canonique ; pytest 474 passés.

**Gain sur Wikipédia** [estimé] : la relecture d'une part passe de ~14 s à ~7 s sur un cœur ; le premier audit comptait 4 relectures par
part et par campagne : 512 × 4 × 7 s ≈ 4 h de processeur de moins par campagne.

## 2. §1.3, §1.4, §1.8 — le réglage d'exécution commun (`poc/cortex/execution.py`, `poc/lancer.sh`) — FAIT

**Ce que c'est.** Trois réglages qui ne changent aucun résultat, seulement le temps, rassemblés pour que tous les agents les emploient de
la même façon :
- **le nœud NUMA** (un des deux processeurs et sa mémoire de 32 Go ; fils 0–19 et 40–59 = nœud 0, fils 20–39 et 60–79 = nœud 1, la carte
  sur le nœud 1) : une page lue depuis l'autre nœud coûte +27 à +34 % sur les lectures de takalaya (audit §1.3) ;
- **les fils de calcul** : numpy lance 64 fils par processus qui tournent à vide ;
- **l'allocateur** jemalloc à la place du `malloc` de la glibc.

**`poc/cortex/execution.py`** (bibliothèque standard seule) :
- `fixer_noeud(n, memoire="preferer")` : `os.sched_setaffinity` sur les fils du nœud (intersection avec les fils déjà permis), puis
  l'appel système `set_mempolicy` par `ctypes` (sans droits). `"preferer"` (MPOL_PREFERRED) prend les pages sur le nœud tant qu'il en a,
  sinon sur l'autre ; `"lier"` (MPOL_BIND) interdit l'autre nœud — un processus qui dépasse 32 Go est alors tué : réservé aux mesures.
  Les enfants (fork, spawn) héritent des deux.
- `un_fil_de_calcul()` : pose `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS` à 1 (une variable déjà posée est gardée) ;
  à appeler avant `import numpy`.
- `initialiser_ouvrier(noeud)` : l'`initializer` d'un `Pool` (ouvriers sur l'autre nœud que l'écrivain).
- `noeud_de_la_carte()` (lit `/sys/bus/pci/devices/*/numa_node` de la carte NVIDIA : 1), `allocateur()` (« jemalloc » ou « glibc », lu
  dans `/proc/self/maps`), `etat()` (pour les rapports de mesure).
- Lancé comme programme : `execution.py --noeud N|carte [--memoire …] [--un-fil] -- commande` règle puis `execvp` (remplace `numactl`, non
  installé).

**`poc/lancer.sh`** : `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libjemalloc.so.2`, les trois variables de fils à 1, et sur demande le nœud.

    poc/lancer.sh .venv/bin/python poc/mesures/banc_extracteur.py                       # jemalloc + un fil
    poc/lancer.sh --noeud carte --fils-libres .venv/bin/python poc/pilote/entrainer.py …   # entraînement sur le nœud de la carte
    poc/lancer.sh --noeud 1 .venv/bin/python poc/ingestion/vers_takalaya.py …             # écrivain et ouvriers sur le nœud 1
    poc/lancer.sh --sans-jemalloc …                                                       # témoin, allocateur de la glibc

`--fils-libres` : pour un programme qui fait du calcul matriciel lourd sur le processeur (torch sur processeur, `plongements.py`). Un
entraînement sur la carte peut garder un fil : le calcul est sur la carte.

**Comment les autres agents l'emploient.** Lancer leurs longues courses par `poc/lancer.sh` (rien à changer dans leur code). Dans un
programme qui crée des ouvriers : `Pool(n, initializer=execution.initialiser_ouvrier, initargs=(noeud,))`. Pour un processus qui nourrit la
carte : `--noeud carte`.

**Preuves.** jemalloc ne change pas les octets : `2wiki-contextes` reconstruit deux fois sous la glibc et deux fois sous `lancer.sh`
(jemalloc + un fil) par paires alternées, les quatre bases identiques à la canonique (`cmp`). Les clés de takalaya sont des entiers, pas
des adresses : attendu. Tests : `poc/tests/test_execution.py` (8 tests : lecture des listes de fils, nœuds, jemalloc et variables posés
par le lanceur, choix de l'appelant gardés, nœud fixé avec sa politique mémoire relue par `get_mempolicy`, retour à la politique par
défaut ; tout ce qui fixe un processus se fait dans un enfant, pas dans pytest).

**Découverte.** Sous jemalloc, le pic de mémoire du principal de l'ingestion monte de 1 099 à 1 345 Mo (+22 %) sur 2wiki-contextes
(l'audit mesurait −4 % sur un `load` seul). jemalloc garde des zones par fil et rend la mémoire plus tard. Sur Wikipédia (principal à
~1 Go par part), à surveiller : si la marge manque, `MALLOC_CONF=background_thread:true,dirty_decay_ms:1000` la fait rendre plus tôt (non
mesuré).

**Non mesuré ici** : le gain du nœud fixé sur une vraie course (l'audit a mesuré +27 à +34 % en distant sur des lectures isolées) ; les
courses longues des autres agents sont à eux.

## 3. §1.7 et §1.6 — le banc, `compose` et la couverture sur plusieurs cœurs, sur une archive — FAIT

**Le mécanisme d'avant.** Les trois programmes chargeaient la base en mémoire (`Takalaya.load` : une copie) et traitaient les questions
une à une sur un cœur.

**Ce qui a été fait** (même schéma dans les trois fichiers : `mesures/banc_extracteur.py`, `intellect/compose.py`,
`mesures/couverture.py`).
- La base est ouverte par `Archive.open` (lecture par mmap, sans copie ; les trois programmes ne font que lire). Vérifié : aucune des
  méthodes appelées n'est absente de l'archive (`dir(Archive)` comparé aux appels), et les sorties sont identiques. Une seule perte :
  la couverture écrivait le nombre de liens à l'ouverture (`global_links_count`, absent de l'archive) ; la ligne affichée n'a plus ce
  nombre (le rapport n'a jamais eu ce chiffre).
- Le calcul par question est séparé des comptes : `_verdicts` / `verdicts_en_parallele` (banc), `repondre_aux_questions` /
  `reponses_en_parallele` (`compose`), `couverture_des_questions` / `couverture_en_parallele` (couverture). Les questions sont coupées en
  tranches de 200, calculées par un `Pool` « fork » ; les ouvriers héritent de l'objet déjà préparé (base ouverte, spaCy chargé, lemmes
  préchauffés) sans rien sérialiser ; les résultats sont relus par `imap` dans l'ordre des tranches, puis comptés par le principal avec la
  même boucle qu'avant. Les exemples (les N premiers de chaque cas) et `manques.most_common(100)` (égalités départagées par l'ordre
  d'arrivée) sont donc les mêmes.
- Option `--processus` (défaut 16) ; `--processus 1` refait la boucle unique. Les autres programmes qui appellent `mesurer` (banc de
  MuSiQue, de Wikidata, audits) gardent `processus=1` par défaut : rien ne change pour eux.
- `execution.pool_fork(n)` (dans `cortex/execution.py`) : le `Pool` « fork » commun, avec `gc.freeze()` avant le `fork`. Sans le gel, le
  ramasse-miettes de chaque ouvrier parcourt les objets hérités et écrit dans leur en-tête : chaque page touchée est recopiée. Mesuré sur la
  couverture du dev : 9,4 s → 6,7 s pour le calcul à 16 ouvriers.
- `compose` lit le cache des lemmes de spaCy (19 Mo, lu paresseusement au premier nom) AVANT le `fork` (`resolveur.prechauffer(())`) :
  sinon chaque ouvrier le relisait (réponses 6 s au lieu de 3 s).
- Le banc avec les valeurs vraies de Wikidata (`--valeurs-vraies`, une connexion sqlite) : chaque ouvrier ouvre sa propre connexion en
  lecture seule (une connexion ne se partage pas à travers un `fork`). Non mesuré (le fichier sqlite n'a pas été relancé ici) ; le code est
  le même que pour le principal.

**Preuves.** Voir le tableau : verdicts fait par fait du dev et du train identiques (`cmp` des fichiers `--faits`), `.txt` identiques,
`.json` identiques hors durées ; `compose` : `.jsonl` identique ; couverture : `.txt` identique, `.json` identique hors durée. Les
programmes « avant » tournaient dans l'arbre propre `arbre-avant`, les « après » dans `arbre-apres` (même commit, plus mes fichiers). Tests :
`poc/tests/test_paralleles.py` (4 tests : banc, `compose`, couverture — la boucle unique et 4 ouvriers rendent la même liste dans le même
ordre, sur des tranches de 7 questions ; le calcul a bien lieu dans les ouvriers ; `pool_fork` limite les ouvriers à un fil). Suite
complète dans l'arbre propre : 488 passés.

**Ce qui limite le gain.**
- Le banc du dev : il reste ~11 s hors des verdicts : import et chargement de spaCy (~3,6 s, `Resolveur`), préchauffage des noms (~3,8 s,
  dont `noms_a_resoudre` 2,8 s : `titres_apparentes` → `forme_du_titre`, mis en cache par l'agent d'optimisation Python dans son travail
  en cours sur `ingestion/entites.py`).
- La couverture : à froid, un ouvrier recalcule les voisinages que la boucle unique gardait d'une question à l'autre (`Chemins.cache`) :
  800 questions à froid ~5 s contre ~2 s au chaud. D'où ×3 seulement à 16 ouvriers, et rien de plus à 32.

## 4. §1.6 — les autres programmes qui ne font que lire : `Archive.open` — FAIT

**Ce qui a été fait.** `takalaya.Takalaya.load` (copie de la base en mémoire : 0,9 s et 433 Mo sur 2wiki-contextes, 4,8 s et 1,7 Go sur
2wiki-tout) remplacé par `takalaya.Archive.open` (mmap, 0 s, pages partagées entre processus) dans les programmes qui ne font que lire.
Pour chacun, les méthodes appelées sur la base (et dans les modules auxquels elle est passée) ont été comparées à `dir(Archive)` : aucune
n'est absente de l'archive.

**Preuve, programme par programme** (lancé dans `arbre-avant` puis `arbre-apres`, sorties dans le dossier temporaire, comparées par
`cmp` ; « égal » = identique hors durées affichées et chemins des deux arbres) :

| programme | tâche lancée | sorties comparées | résultat | temps / pic avant → après |
|---|---|---|---|---|
| `intellect/depart.py` | 500 questions du dev | `depart.json`, sortie écran | égal (seuls `temps_par_question_ms` et `temps_titres_ms` diffèrent) | 10,1 s / 1 949 Mo → 6,4 s / 1 583 Mo |
| `jeux/generer.py` | 3 000 questions générées | `gen.jsonl` | identique | 2,3 s / 960 Mo → 0,3 s / 221 Mo |
| `intellect/sans_modele.py` | 500 questions du dev | `dev.json.reponses.jsonl` | identique | 31,2 → 26,4 s |
| `intellect/traces.py` | 500 questions générées | `gen.jsonl.traces.jsonl` | identique | 102,9 → 91,2 s |
| `intellect/ancres.py` | 300 questions du dev | `dev.json.ancres.….jsonl` | identique | 10,5 → 7,8 s |
| `intellect/plongements.py` | `--recalculer --dimension 32 --iterations 2 --voisins …` | `.plongements.npz` (identique octet pour octet), `.json`, voisins affichés | identique / égal | 7,8 → 5,9 s |
| `intellect/entrainer_marcheur.py` (`_initialiser`, dans chaque ouvrier « spawn ») | `--preparer --preparer-seulement --limite 300 --processus 4` | fichier des démonstrations | identique | 17,8 s / 1 973 Mo → 16,7 s / 1 766 Mo |
| `mesures/banc_musique.py` | 300 questions de MuSiQue | `.faits.jsonl`, `.libres.jsonl`, `.famille2wiki.json`, `.txt`, `.json` | identiques (le `.json` diffère par `duree_s`) | 7,9 → 5,9 s |
| `mesures/tracer_fait.py` | 20 faits tirés des verdicts du banc | sortie | identique | 4,1 s / 1 119 Mo → 2,7 s / 451 Mo |
| `mesures/banc_wikidata.py` | 300 faits de wikidata-test | `.faits.jsonl`, `.txt`, `.json` | identiques / égal | 14,7 → 10,1 s |
| `mesures/audit_banc.py` | `preparer` | fiches et totaux | identiques | 1,0 → 1,0 s |
| `mesures/audit_musique.py` | `preparer` (avec rejeu) | fiches `.jsonl` et `.txt` | identiques | 8,3 → 7,4 s |
| `mesures/audit_lecteur_v2.py` | `evenements --verbe direct` | `.tsv` | identique | 1,6 s / 962 Mo → 0,4 s / 244 Mo |

Les écarts de temps mêlent le chargement évité et le bruit de la machine (charge 6 à 22 pendant les mesures). Pytest dans l'arbre propre
avec tous ces changements : 488 passés.

**Découverte : `audit_musique.py preparer` plantait** (avant mon changement, dans les deux arbres) : `mesures/tracer_fait.py:241`
dépaquetait 3 valeurs de `vers_takalaya._travail_groupes`, qui en rend 4 depuis le commit b11a7e5 de l'agent d'optimisation Python (les
tailles des documents) ; « too many values to unpack ». Corrigé (`for n, partiel, *_ in …`) ; c'est ce qui a permis la comparaison
ci-dessus (même correction appliquée dans les deux arbres).

**Gardés en `load`, et pourquoi.**
- Ils écrivent dans la base : `mesures/editabilite.py` (modifie puis remesure), `cortex/graph_takalaya.py` (`replace`, `save`),
  `intellect/marcheur.py::charger` (la base qu'il rend est modifiée par `entrainer_marcheur.editabilite` : `replace`, `accumulate`,
  `compound`).
- Hors de mon périmètre (confiés à d'autres agents) : `ingestion/precisions.py`, `ingestion/consolidation.py`,
  `ingestion/entrainer_lecteur.py` (agent d'optimisation Python) ; `intellect/requetes.py`, `mesures/interaction_mesurer.py` (agent du
  modèle d'interaction) ; `code_python/vers_v3.py` (agent du chantier du code ; il mesure `load` contre `Archive.open` exprès).

## 5. Ce qui est consigné pour l'utilisateur (pas fait : dépendance, droits ou redémarrage)

Tout est détaillé, avec la commande exacte, dans `docs/rapports-agents/2026-10-28-reglages-systeme-a-faire.md` :
- §1.12 `orjson` (lecture JSON 41 → 15 µs par ligne, ~1 s par processus) et `isal` (relecture d'une part 7,3 → 6,4 s, −12 %, **mesuré
  ici** après la correction du `Mot`) : nouvelles dépendances, non installées ;
- §1.10 `pytest-xdist` : nouvelle dépendance ; suite de 488 tests en 31 à 44 s aujourd'hui, ~10 s estimés à 8 processus ;
- §1.13 PyPy : le binaire téléchargé par l'audit n'est pas lancé (refusé par les permissions pendant l'audit) ; commande donnée ;
- réglages système : `numactl`, `numa_balancing`, `swappiness`, swap et bases sur `sdb`, BIOS « Static High Performance » (redémarrage),
  carte à 350 W (à ne pas faire) ; jemalloc dans takalaya (`Cargo.toml`, agent de takalaya) ; `MALLOC_CONF` si le pic de jemalloc gêne ;
  le cas de l'archive mmap face au nœud NUMA.

## Ce qui reste

- **Non mesuré** : le gain du nœud NUMA fixé sur une vraie course longue (le module et le lanceur sont prêts ; l'audit a mesuré +27 à
  +34 % en distant sur des lectures isolées). Une mesure honnête demande une machine calme et, pour les archives, un cache de fichiers
  vidé (droits administrateur, voir le fichier des réglages §7).
- **Banc avec `--valeurs-vraies`** en parallèle : codé (une connexion sqlite par ouvrier), non relancé ici.
- **Ce qui borne encore le banc et la couverture** : le chargement de spaCy (~3,6 s) et le préchauffage des noms (~3,8 s) dans le
  principal ; les caches froids des ouvriers de la couverture (§3).
- **Gardés en `load`** : les programmes qui écrivent (`editabilite`, `graph_takalaya`, `marcheur.charger`) et ceux des autres agents (§4).
- Aucun fichier de mon périmètre n'est resté occupé : tous étaient libres quand je les ai modifiés (`git status`, aucun commit d'un autre
  agent de moins de 30 min).
- Les autres agents peuvent lancer leurs courses par `poc/lancer.sh` (mode d'emploi au §2) ; je n'ai pas modifié leurs programmes.

## Commits

- `e74954a` — §1.2 : `Mot` non gelé, décodage positionnel.
- `c1f71d5` — §1.3/§1.4/§1.8 : `cortex/execution.py`, `poc/lancer.sh`, tests.
- `f5f03df` — §1.7/§1.6 : banc, `compose`, couverture sur plusieurs cœurs et sur l'archive ; `execution.pool_fork` ; tests.
- `f9e9f35` — §1.6 : `Archive.open` dans 13 programmes en lecture seule ; correction de `tracer_fait`.
- ce commit — rapport final, réglages mesurés (isal).
