# Plan 1 §4.3 — la bascule de Cortex sur takalaya V3 (28 octobre 2026)

Agent : bascule V3 (Opus). Consigne : `docs/PLAN-REFLEXION.md` §4.3, en deux temps. **Temps 1** : tout préparer sans toucher au `.venv`
ni aux bases canoniques (module V3 dans un dossier à part, code de `poc/` qui marche avec les deux modules, bases V3 dans des fichiers
nouveaux, fichiers d'ids recalculés, modèle réentraîné). **Temps 2** : l'échange des fichiers, seulement quand plus aucun processus ne
charge l'ancien module ni ne lit les bases `2wiki-*.rkyv`. Ce fichier est tenu au fil du travail.

État : **fini** (28 octobre 2026, 06 h 55). Temps 1 fait ; temps 2 (l'échange) fait à 06 h 36 ; modèle réentraîné et mesuré (§7).

## Chiffres bruts

| vérification | résultat |
|---|---|
| module V3 compilé (`--profile dist --features python`, allocateur système) | `takalaya` origin/main **6d9d00b**, 1 min 00 s ; sha256 `fcd49367…d38458` |
| code modifié + ancien module : `2wiki-contextes` reconstruite | **identique** à la canonique (`cmp`), 51 s |
| pytest, ancien module | 525 passés, 1 sauté (le test des lots, propre au V3), 3 échecs hors de ce chantier (voir §2) |
| pytest, `PYTHONPATH=poc/data/v3/module` | 525 passés, 4 échecs hors de ce chantier (les mêmes 3 + 1 attendu, voir §2) |
| écriture par lots = écriture un à un (V3, test) | même fichier sauvé, même rapport (refus par motif compris) |
| bases V3 : deux constructions | identiques (`cmp`) pour `2wiki-contextes` et `2wiki-tout` ; lots = un à un sur les deux |
| banc sur la V3 | **31 120 verdicts identiques**, écrit juste **28 559** ; train 409 882 verdicts identiques |
| `compose`, trajectoires (dev, train, mondes A et B) | identiques **au renommage d'ids près** (0 ligne différente ; ids +49 à +51, ordre conservé) |
| `dev.sachable.json`, `train.sachable.json` refaits | identiques octet pour octet |
| modèle réentraîné (`interaction.pt` désormais) | dev exact **8 427 (67,0 %)** contre 8 414 (66,9 %) ; éditabilité **99 / 100** contre 98 ; 1 461 s d'entraînement |
| temps | `load` −35 à −50 %, mémoire −33 %, `couverture` −24 % ; banc, `compose`, trajectoires dans le bruit ; l'écrivain par lots perd (laissé sur demande) |
| l'échange (temps 2) | fait le 28 octobre à 06 h 36 ; pytest 542 passés (1 échec attendu, chantier du code) ; banc 28 559 |

## 1. Le module V3

**Où.** `takalaya/` (le dépôt) n'est pas touché : son `main` local avait 2 commits de retard sur `origin/main` (6d9d00b, D109 à D115,
poussés par l'agent des APIs de la réflexion depuis `takalaya-api`). La source de `origin/main` est extraite par `git archive 6d9d00b code`
dans `poc/data/v3/src-6d9d00b/` et compilée dans `CARGO_TARGET_DIR=poc/data/v3/target` :

    cd poc/data/v3/src-6d9d00b/code && CARGO_TARGET_DIR=…/poc/data/v3/target cargo build --profile dist --features python

Le module : **`poc/data/v3/module/takalaya.so`**, chargé par `PYTHONPATH=/home/zyx/Documents/Cortex/poc/data/v3/module` (PYTHONPATH passe
avant site-packages ; vérifié : `takalaya.__file__` est ce fichier). Allocateur : celui du système (le choix jemalloc compilé est D103,
décision de l'utilisateur) ; jemalloc reste disponible par `poc/lancer.sh` (`LD_PRELOAD`), qui garde `PYTHONPATH`.

**Ce qui change dans les noms réservés** (lu sur une base neuve de chaque module) :
- ancien : 55 réservés, le premier mot reçoit l'id 56 ; la prose (`polarité` 11, `valeur` 16, `verbe` 33, `non` 36…) en fait partie ;
  aussi `assoc` 2, `is_a` 3, `dénote` 5, `de` 6, `traduit` 7 ;
- V3 : 39 réservés (D84, D87 : `kind`, `est`, … `dans` 11, … `contient` 24, … `rendu` 39) ; la prose est un schéma de données
  (`schéma:prose`, ids 40 à 106) créé par `prose()` ; `assoc`, `dénote`, `de`, `traduit` ne sont plus réservés.
- Cortex emploie comme rôles de liens comptés trois noms réservés en V3 : `dans` (11), `contient` (24) et, chez l'ancien, aucun autre.
  Essai sur une base neuve V3 : `accumulate(paris, role("dans"), france, 1)` est écrit dans la famille comptée (`weight` = 1),
  `calque_parent(paris)` rend rien : le lien n'est pas lu comme un ancrage de calque (vérification sur la base entière : §3).

## 2. Le code de `poc/` qui marche avec les deux modules

Le module en service se reconnaît à `Takalaya.event_batch` (D101 ; l'ancien n'en a pas). Les appels qui diffèrent passent par
**`poc/cortex/transition_v3.py`** :
- `premiers_proches(base, n, k)` : `closests(n, k)` en V3 (D95 : le début exact de la liste entière, sans la construire), `closests(n)[:k]`
  sinon — dans `traces.py`, `sans_modele.py`, `plongements.py`, `marcheur.py` ;
- `premieres_sources(base, n, limite)` : `sources_all(n, limite)` / `sources_all(n)[:limite]` — dans `compose.py`, `couverture.py` (3
  appels), `precisions.py`, `ancres.py` ;
- `preparer_la_prose(base)` : `base.prose()` s'il existe (D84), appelé dans `Ingestion.__init__` avant `vocabulary_id("non")` et
  `vocabulary_id("polarité")` (sur une base neuve V3, ces noms n'existent qu'après `prose()`) ;
- `ecrit_par_lots(base)` : vrai en V3 sauf si `CORTEX_ECRITURE_UN_A_UN=1` (le témoin).

**L'écrivain par lots** (`Ingestion.appliquer_par_lots`, `ingestion/vers_takalaya.py`). Les liens et les événements d'un document sont
gardés dans un lot tant qu'ils sont de la même sorte et que tous leurs mots, rôles et dates ont déjà un id ; le lot est écrit
(`accumulate_batch` ou `event_batch`) avant tout appel qui peut allouer un id (mot, rôle ou date pas encore vus, titre du document,
chemins de référence `evenement` au-delà de `PARTIES_MAX` et `lien_date`) et avant une opération de l'autre sorte. Les écritures arrivent
donc à la base dans l'ordre exact de l'écriture un à un : mêmes ids, même fichier. `evenements_distincts` lit le drapeau « composé neuf »
qu'`event_batch` rend par événement. L'ancien chemin (`appliquer`) est inchangé et reste celui de l'ancien module.
Preuve : `tests/test_ingestion.py::test_ingestion_par_lots_donne_la_meme_base` (4 documents analysés + 15 opérations qui passent par
chaque chemin : mot neuf au milieu d'un lot, événement nié, date, événement déjà vu, plus de `PARTIES_MAX` parties, lien réflexif, un
refus de lien et un refus d'événement — « la valeur #163 n'est pas permise pour le rôle #42 », la règle `parmi` de `polarité`) : même
fichier sauvé, même rapport. Sur les bases réelles : §3.

**Les lectures en `Archive.open`** (lecture seule, projetée en mémoire, sans copie). Déjà faits par le second audit : `compose.py`,
`banc_extracteur.py`, `interaction_trajectoires.py`, `couverture.py` et 13 autres. Faits ici : `marcheur.charger`,
`entrainer_lecteur.table_plongements`, `interaction_mesurer.py temoin --systeme compose`, et `requetes.charger_executeur(…, archive=True)`
pour `requetes.py` et les commandes `modele`, `dialogues`, `oracle` d'`interaction_mesurer.py`. **Gardés en `load`** (ils modifient la base
chargée) : `charger_executeur` par défaut (`pilote/mesurer.py` y écrit : « une copie en mémoire, modifiée »), `interaction_mesurer.py
editabilite`, `editabilite.py`, `consolidation.py`, `precisions.py --paires`.

**Tests.** `test_plongements.py` lisait `vocabulary_id("assoc")` (plus réservé en V3) : il prend `role("assoc")` (ancien module : le même
id 2). Les échecs hors de ce chantier, identiques sous les deux modules : `test_reflexion_environnement.py` (3 tests ; `poc/reflexion/` a
des modifications non commitées d'un autre agent). Sous `PYTHONPATH` V3 seulement : `test_code_python_v3.py::
test_le_module_v3_ne_remplace_pas_l_ancien`, qui vérifie que l'`import takalaya` d'un sous-processus rend l'ancien module — il rend le V3
puisque `PYTHONPATH` est hérité ; **après l'échange (temps 2), ce test échouera aussi sous le `.venv` normal : il appartient au chantier
du code (`poc/code_python/`, pas touché ici) et sera à mettre à jour par lui.**

**L'empreinte du code de la passe A** (`passe_lecteur.empreinte_du_code`, tous les `.py` de `poc/ingestion/` et `poc/cortex/`) change avec
ces fichiers : le prochain lancement de `passe_lecteur.py` sur une source refera toute la passe (comme après chaque changement de
l'ingestion). L'ingestion elle-même n'en dépend pas (elle lit les prédictions par l'empreinte de leur entrée) : rien n'est réanalysé ici.

## 3. Les bases V3

**Le nom.** La consigne disait `2wiki-contextes.v3.rkyv`. Ce nom est pris : des fichiers `2wiki-contextes.v3.*` du 25 octobre existent
(la « v3 » de l'extracteur : `.v3.rapport.json`, `.v3.txt`, `.v3.couverture.*` et surtout `.v3.plongements.npz`, que `marcheur.charger`
prendrait par `with_suffix` pour une base `2wiki-contextes.v3.rkyv`, avec des ids faux). Les bases V3 s'appellent donc
**`poc/data/takalaya/2wiki-contextes.v3base.rkyv`** et **`2wiki-tout.v3base.rkyv`** (comme le modèle `interaction.v3base.pt` de la consigne) ;
chaque fichier qui en dépend porte `.v3base.` dans son nom. Rien n'a été écrit sous l'ancien nom.

**Commande** (parts d'analyse et prédictions en cache, rien n'est réanalysé) :

    PYTHONPATH=/home/zyx/Documents/Cortex/poc/data/v3/module poc/lancer.sh .venv/bin/python poc/ingestion/vers_takalaya.py \
        --source 2wiki-contextes --sortie poc/data/takalaya/2wiki-contextes.v3base.rkyv

**2wiki-contextes, vérifications d'identité :**

| vérification | résultat |
|---|---|
| deux constructions V3 (par lots) | **identiques** (`cmp`), 264 165 208 octets (ancien : 269 618 392, −2,0 %) |
| V3 par lots contre V3 un à un (`CORTEX_ECRITURE_UN_A_UN=1`) | **identiques** (`cmp`) |
| rapport de l'ingestion, ancien contre V3 | tous les compteurs égaux (1 309 523 liens, 522 152 événements, 461 141 distincts, mêmes refus par motif) sauf `ids_alloues` 910 955 → 911 004 (+49) et `notion_count` 412 038 → 412 077 (+39) |
| liens comptés `dans` / `contient` / `alias` | 11 806 / 5 377 / 41 056 dans les deux bases |
| parties de composés aux rôles réservés (`dans`, `sorte`, `cible`, `pour`…) | ancien : 0 ; V3 : 26 `dans` + 26 `sorte` + 26 `cible` + 1 `pour`, tous dans les 26 règles de `schéma:prose` que takalaya écrit lui-même (`règle{dans: polarité, sorte: parmi, cible: non}`…) |
| nœuds qui ont un `calque_parent` (V3) | 66, tous des noms de la prose (`schéma:prose` 23, `cmp` 12, `quant` 8…) : aucun nœud de l'ingestion n'est lu comme ancré dans un calque |
| banc (`banc_extracteur.py --faits`) | **les 31 120 verdicts identiques fait par fait** ; écrit juste **28 559**, juste et lu 26 966, faux 586, non écrit 1 739, absent 236 ; symétrique 97,3 % / 95,8 % |
| `compose.py --jeu dev.json` (12 576 questions) | **12 576 réponses et jugements identiques** ; les sauts ne diffèrent que par leurs ids (16 429 ids, correspondance sans conflit, croissante : +49 pour 16 419, +50 pour 10) |
| `couverture.py` | `.txt` identique hors l'en-tête (chemin de la base) ; `.json` identique hors `base` et `duree_s` |
| trajectoires du dev, monde B (`dev.oracle.mondeB`, `dev.dialogues.mondeB`) | 12 576 + 12 576 lignes **identiques au renommage près** (0 différente ; 35 896 et 11 591 ids, sans conflit, croissante) |

**2wiki-tout, vérifications d'identité :**

| vérification | résultat |
|---|---|
| code modifié + ancien module : `2wiki-tout` reconstruite | **identique** à la canonique (`cmp`) |
| deux constructions V3 (par lots) | **identiques** (`cmp`), 1 385 774 624 octets (ancien : 1 417 136 496, −2,2 %) |
| V3 par lots contre V3 un à un | **identiques** (`cmp`) |
| rapport de l'ingestion | tous les compteurs égaux sauf `ids_alloues` 4 671 784 → 4 671 833 (+49) et `notion_count` 2 017 180 → 2 017 219 (+39) |
| banc du train (`--jeu train.json`, 409 882 faits) | **409 882 verdicts identiques** (verdict et strict) ; écrit juste 394 298, juste et lu 377 797 ; 920 lignes ne diffèrent que par le témoin cité |
| `train.sachable.json` refait depuis les verdicts V3 | **identique** octet pour octet (138 833 strictes, 152 614 souples) ; `dev.sachable.json` aussi (8 947, 10 195) |

**D'où viennent les +49.** Une base neuve de l'ancien module réserve 55 noms (le premier mot reçoit 56) ; la V3 en réserve 39, puis
`prose()` écrit `schéma:prose` (ids 40 à 106) avant le premier mot (107) : +51. Ensuite l'ancien module crée `dans` et `contient` comme
rôles neufs au premier lien qui les emploie (un id chacun) ; la V3 les a en réservés (11 et 24) : −1 puis −1. D'où +51, +50 puis +49 pour
tout le reste ; l'ordre des ids est conservé.

**Pourquoi 80 témoins du banc changent.** Le fichier des verdicts cite, pour un « écrit juste », le premier fait de la base qui le
prouve (`base`), et dit si ce fait l'écrit sous la même graphie (`graphie`). Pour 80 faits sur 31 120, le fait cité n'est pas le même, et
pour 48 d'entre eux la colonne « graphie » change (la colonne « graphie » du tableau par relation bouge de 1 à 3). Cause : `faits_du_role`
parcourt `for s in sujets:`, un `set` Python d'ids ; l'ordre d'un `set` d'entiers suit `id mod taille de la table`, que le décalage change.
Exemple : `list({1001, 1007})` → `[1001, 1007]`, `list({1050, 1056})` → `[1056, 1050]` (1056 mod 8 = 0 < 1050 mod 8 = 2). Le verdict ne
dépend pas de cet ordre (31 120 sur 31 120 égaux), seul le témoin cité en dépend.

**Les plongements ne sont pas déterministes** (`plongements.py`, `torch.svd_lowrank` sur la carte, graine posée) : le recalcul sous
l'ancien module sur la base canonique ne redonne pas le fichier canonique (écart max 1,3 sur une composante). Mesure de la forme : sur 500
notions tirées (graine 0), recoupement des 10 plus proches voisins : canonique / recalcul ancien **0,952**, canonique / V3 **0,951**,
recalcul ancien / V3 0,953. Les plongements V3 diffèrent du fichier canonique autant qu'un recalcul. Calcul : 8 s (ancien) et 19 s (V3,
carte partagée).

**Les graphies ne sont pas déterministes non plus** (`requetes.construire_graphies`, le fichier `<base>.graphies.json` : nom lu → forme
écrite, sans id). Le recalcul sous l'ancien module diffère du fichier canonique sur 1 026 clés sur 267 150. Cause :
`Graphies.indexer_texte` parcourt `for n in noms_de_la_base:`, un `set` de chaînes dont l'ordre change à chaque processus (le hachage des
chaînes est tiré au hasard au lancement de Python) ; `sans.setdefault(sans_particules(n), n)` garde donc un représentant différent pour
une même clé sans particules (exemple : `maria of molina` → « María de Molina » dans le fichier canonique, « Maria of Molina » au
recalcul). Pas corrigé ici (le code n'est pas à moi et la correction changerait les graphies) ; signalé. **Pour la bascule : les bases V3
reçoivent une copie des graphies canoniques** (`2wiki-contextes.v3base.graphies.json`, `2wiki-tout.v3base.graphies.json`, copies exactes),
puisque ce fichier ne garde aucun id ; avec elles, le recalcul des trajectoires du dev sous l'ancien module redonne exactement les
fichiers canoniques (`zcmp`), et la V3 les mêmes au renommage près. Les graphies recalculées sont gardées dans `poc/data/v3/bases/` (
`*.graphies.recalcul.json`).

## 4. Ce qui garde des ids de takalaya

Cherché dans `poc/data/` et dans le code (`with_suffix`, `.stem`, `#\d+`, champs `id`) :

| fichier | garde des ids ? | ce qui est fait |
|---|---|---|
| `jeux/2wiki/dev.sachable.json`, `train.sachable.json` (+ `-souple`) | **non** (des questions de 2Wiki, ids Wikidata `Q…`) ; ils dépendent des verdicts du banc, identiques | refaits depuis les verdicts V3 pour le prouver (§4.1) |
| `takalaya/<base>.plongements.npz` | oui (`ids`) | recalculés : `2wiki-contextes.v3base.plongements.npz`, `2wiki-tout.v3base.plongements.npz` |
| `takalaya/<base>.graphies.json` | non (noms) | copies des canoniques (§3) |
| `jeux/interaction/*.mondeB.jsonl.gz` (trajectoires, dialogues, oracle) | oui (`#317` dans le texte) | refaits sur les bases V3 (`*.mondeB.v3base.jsonl.gz`) |
| `jeux/interaction/jetons-mondeB/` | oui (les trajectoires tokenisées) | refaits (`jetons-mondeB.v3base/`) |
| `modeles/interaction.pt` (monde B) | appris sur des trajectoires à ids | réentraîné : `interaction.v3base.pt` |
| `jeux/2wiki/dev.json.marcheur.temoin-canonique.pt` (le marcheur) | **non** : ses rôles sont gardés par leur nom (`agent`, `alias`…) | rien ; il lit `<base>.plongements.npz` (recalculé) |
| `jeux/2wiki/dev.json.marcheur.demos.2wiki-contextes.*.jsonl` | oui (chemins d'ids) ; un cache d'`entrainer_marcheur`, nommé d'après la base | à renommer à l'échange (temps 2) pour qu'il ne soit pas relu contre la base V3 ; se refait de lui-même |
| `jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl`, `.ancres.*` | oui (sorties : ids des sauts) | sorties de mesure ; le compose V3 est dans `poc/data/v3/mesures/` |
| `jeux/pilote/` (le prototype du pilote) | oui | **à l'agent du pilote** (`poc/pilote/` n'est pas touché ici) ; listé pour le temps 2 |
| `jeux/reflexion*/`, `data/code_python/` | ids des bases du code Python (V3, construites à part) | rien |
| `2wiki-tout.plongements.npz` canonique | oui, et **déjà périmé** : calculé le 26 octobre à 01 h 39, la base `2wiki-tout.rkyv` est du 27 octobre à 03 h 38 (527 061 notions ; la V3 en a 691 087) | recalculé sur la V3 |

### 4.1 Les fichiers recalculés, et leurs vérifications

Tous dans des fichiers neufs à `.v3base.` ; « au renommage près » = mesuré par `poc/data/v3/comparer_ids.py` (ligne à ligne, un id = un
`#123` dans le texte ou un champ `id` ; la correspondance ancien → nouveau doit être une fonction injective et croissante).

| fichier V3 | contre | résultat |
|---|---|---|
| `jeux/interaction/train.mondeB.v3base.jsonl.gz` (sur `2wiki-tout.v3base`) | `train.mondeB.jsonl.gz` | 167 454 lignes, **0 différente** au renommage près (246 611 ids, sans conflit, croissante) ; mêmes issues (juste 127 173, faux 12 963, manque 18 766, égalité 8 176, hors politique 376) |
| `train.dialogues.mondeB.v3base.jsonl.gz` | `train.dialogues.mondeB.jsonl.gz` | 167 454 lignes, 0 différente |
| `dev.oracle.mondeB.v3base.jsonl.gz`, `dev.dialogues.mondeB.v3base.jsonl.gz` | les canoniques | 12 576 + 12 576 lignes, 0 différente |
| `dev.oracle.v3base`, `dev.dialogues.v3base` (monde A, `--egalites refus`) | les canoniques du monde A | 0 différente en ignorant le champ `departages` (ajouté par le code du monde B, absent des fichiers du monde A écrits le 27 au soir) ; **sauf une ligne des dialogues** (Rajaratha : « Vidya Vikas Institute of Engineering & Technology ») dont le jugement passe de faux à juste — c'est le juge actuel : le même fichier refait sous l'ancien module avec le code actuel donne aussi « juste », et 0 différente avec la V3 |
| `train.v3base`, `train.dialogues.v3base` (monde A) | — | refaits pour les jetons du monde A (§4.2) |
| témoin : `train.mondeB` refait sous l'ancien module (`poc/data/v3/jeux/`) | `train.mondeB.jsonl.gz` | **identique** (`zcmp`) : les trajectoires sont déterministes |
| `jeux/interaction/jetons-mondeB.v3base/` (`--preparer --garder-tokeniseur`) | `jetons-mondeB/` | 237 317 suites (train) et 2 387 (validation), comme avant ; 43 986 308 jetons au lieu de 43 978 708 (+7 600, +0,02 % : des ids qui gagnent un chiffre, 9 960 → 10 009) ; témoin : la préparation refaite sur les trajectoires canoniques redonne `jetons-mondeB/` à l'identique (7 fichiers `cmp`) ; le tokeniseur n'est pas réécrit (sha256 vérifié avant et après) |
| `takalaya/2wiki-contextes.v3base.plongements.npz`, `2wiki-tout.v3base.plongements.npz` | les canoniques | non déterministes (§3) ; recoupement des voisins égal au bruit d'un recalcul |

## 5. Les temps avant / après

Machine partagée pendant toutes les mesures : le pilote (trois entraînements sur la carte, ses boucles sur le processeur), l'agent des
APIs de takalaya ; la charge (`/proc/loadavg`, sur 80 fils) est notée. Les paires sont alternées (ancien, V3, ancien, V3) pour que la
charge pèse des deux côtés. Fichiers : `poc/data/v3/mesures/chargement.jsonl`, `poc/data/v3/mesures/temps/`.

| mesure | ancien module | V3 | charge |
|---|---|---|---|
| `Takalaya.load(2wiki-contextes)` | 2,59 / 2,11 s, 923 Mo résidents | **1,29 / 1,20 s, 620 Mo** (−33 % de mémoire) | 39–47 |
| `Takalaya.load(2wiki-tout)` | 12,41 / 9,65 s, 4 721 Mo | **7,05 / 8,51 s, 3 121 Mo** (−34 %) | 43–52 |
| `Archive.open` (les deux bases) | 0,2 à 0,4 ms | 0,13 à 0,16 ms | — |
| `links_typed` sur 1 nœud sur 97 (archive) | 0,040 / 0,058 s (contextes), 0,202 / 0,214 s (tout) | 0,037 / 0,043 s, 0,250 / 0,156 s | 39–52 |
| taille du fichier | 269,6 Mo / 1 417,1 Mo | 264,2 Mo / 1 385,8 Mo (−2,0 / −2,2 %) | — |
| ingestion entière de `2wiki-contextes` (mur) | 51,5 s | 39,8 / 47,8 / 37,5 s | 22–60 |
| ingestion entière de `2wiki-tout` (mur) | 274 s | 224 / 192 s (lots), 286 s (un à un) | 22–52 |
| l'écrivain seul (`appliquer`, 2 193 452 opérations de 2wiki-contextes) | 17,6 / 17,2 s | un à un 19,9 / 19,2 s ; par lots 21,1 / 21,8 s | 49–66 |
| banc du dev (31 120 faits) | 17,2 / 13,0 s | 12,4 / 14,3 s | 47–54 |
| `compose.py --jeu dev.json` | 5,9 / 5,1 s | 5,0 / 5,2 s | 47–55 |
| `couverture.py` (dev) | 18,2 / 18,7 s | **14,4 / 13,6 s** (−24 %) | 47–54 |
| banc du train (409 882 faits, `2wiki-tout`) | 106 s | 122 s | 64–74 |
| trajectoires du dev, monde B (oracle ; dialogues) | 7,2 s ; 6,3 s | 7,0 s ; 7,1 s | 19–26 |
| trajectoires du train, monde B | 205 s | 233 s | 19 / 42 |
| plongements (`2wiki-contextes`) | 8,1 s | 19,2 s (carte partagée) | — |
| entraînement du modèle (8 époques, recette accélérée) | 1 487 s (monde B, 28 octobre) | 1 461 s | carte partagée les deux fois |

**Ce que disent ces chiffres.** Le gain net de la V3 est la mémoire et le chargement : `load` deux fois plus rapide sur la petite base,
−25 à −40 % sur la grande, un tiers de mémoire résidente en moins (les tables gelées de D92) ; `couverture.py` −24 % (`sources_all(n,
200)` sans trier toutes les sources, D95). Banc, `compose` et trajectoires : dans le bruit de la machine (les écarts entre deux passages
d'un même côté sont aussi grands que l'écart entre les côtés). L'écrivain un à un est un peu plus lent en V3 (+11 %, 19,2–19,9 contre
17,2–17,6 s ; cause non isolée : la V3 fait en plus `check_value` à chaque `accumulate` et la prose est un schéma lu par `event`, ni
l'un ni l'autre n'est mesuré à part), et **l'écrivain par lots (D101) ne gagne rien sur les documents
de 2Wiki** : il perd encore 1 à 2 s.

**Pourquoi les lots perdent** (mesuré). Les lots sont petits : sur 100 parts de 2wiki-contextes, 63 479 appels `accumulate_batch` pour
265 094 liens (4,2 par appel, 20 182 lots d'un seul lien) et 42 532 appels `event_batch` pour 101 077 événements (2,4 par appel, 22 841
lots d'un seul). Un lot doit être écrit avant chaque mot, rôle ou date pas encore vus (un id peut être alloué) et à chaque passage d'un lien
à un événement (l'ordre des écritures fait les octets). Banc d'un cœur (processeur 30 fixé, 200 000 écritures) : un événement coûte
6,5 µs un à un (ses quatre appels), 6,2–6,6 µs par `event_batch` d'un seul, 5,6–5,8 µs par lot de 4 ; un lien 1,2–1,3 µs par
`accumulate`, 1,4 µs par `accumulate_batch` de 4 (la liste de tuples construite en Python coûte plus que l'appel évité). Le pont n'est
pas le coût : c'est le travail de takalaya dans `event` (~6 µs). **Décision prise ici** (réversible) : l'écriture par lots reste dans le
code, prouvée identique, mais n'est employée que sur demande (`CORTEX_ECRITURE_PAR_LOTS=1`) ; le défaut est l'écriture un à un, plus
rapide (commit 9fa3a47).

## 6. Le temps 2 : l'échange — FAIT le 28 octobre 2026 à 06 h 36 min 52 s

**La condition.** `poc/data/v3/condition_echange.sh` parcourt `/proc/*/maps` (le module de site-packages chargé ? une base
`poc/data/takalaya/2wiki-*.rkyv` projetée ?), `/proc/*/fd` (une base ouverte ?) et la ligne de commande des processus Python (une base
`2wiki-*` en argument ?). Elle était vraie dès 05 h 59 (le pilote tourne sur son propre module gelé,
`poc/data/jeux/pilote/code/gel-9f51f22/takalaya.so`, et la réflexion sur `poc/data/reflexion/takalaya-4a0d05f/takalaya.so`) et l'est
restée ; l'échange a été fait dès la fin du réentraînement, sans attendre les mesures du modèle, pour ne pas perdre la fenêtre (les mesures
attendaient la carte, occupée à 12 Go par trois entraînements du pilote).

**Comment.** `poc/data/v3/echanger.py --faire` (à blanc sans `--faire`) : rien n'est supprimé ; journal :
`poc/data/v3/echange.journal`. Le module : lien dur `takalaya.so.avant-v3` sur l'ancien, copie du V3 à côté (même système de fichiers),
`rename` de la copie sur `takalaya.so` (atomique). Une copie de l'ancien module reste aussi dans `poc/data/v3/module-ancien/takalaya.so`
(pour les témoins, chargée par `PYTHONPATH`) ; le V3 dans `poc/data/v3/module/takalaya.so`.

**Ce qui a été renommé** (chemins sous `poc/data/`, chaque ancien devient `….avant-v3.…`, chaque `….v3base.…` prend le nom canonique) :
- `.venv/lib/python3.13/site-packages/takalaya.so` (sha256 `4fafc2f4…bc357e`) → `takalaya.so.avant-v3` ; le V3 (`fcd49367…d38458`) à sa place ;
- `takalaya/2wiki-contextes.{rkyv, rapport.json, txt, plongements.npz, plongements.json, graphies.json}` et les six mêmes de
  `takalaya/2wiki-tout` ;
- `jeux/interaction/` : `train`, `train.dialogues`, `dev.oracle`, `dev.dialogues` (monde A) et `train.mondeB`, `train.dialogues.mondeB`,
  `dev.oracle.mondeB`, `dev.dialogues.mondeB`, chacun `.jsonl.gz` et `.resume.json` ; les dossiers `jetons`, `jetons-v2`, `jetons-mondeB` ;
- `modeles/interaction.pt` et `.json` (le modèle monde B d'avant) → `interaction.avant-v3.*` ; `interaction.v3base.*` → `interaction.*`
  (`interaction.mondeB.pt`, copie identique de l'ancien, reste à son nom) ;
- `jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl` → `….avant-v3.jsonl` ; la sortie V3 de `compose` (copiée depuis
  `v3/mesures/`) à sa place ;
- `jeux/2wiki/dev.json.marcheur.demos.2wiki-contextes.relations.guidees.alias.d2.jsonl` → `….jsonl.avant-v3` (un cache à ids
  d'`entrainer_marcheur` : il se refait de lui-même contre la base V3).

**Vérifications après l'échange :**
- `import takalaya` du `.venv` → le V3 (`event_batch` présent) ; `2wiki-contextes.rkyv` et `2wiki-tout.rkyv` = les constructions V3 (`cmp`) ;
- **pytest sous le `.venv` normal : 542 passés, 6 sautés, 1 échec attendu** (`test_code_python_v3.py::test_le_module_v3_ne_remplace_pas_l_ancien`,
  qui exige l'ancien module dans le `.venv` : **à mettre à jour par le chantier du code**, `poc/code_python/` n'est pas touché ici) ;
- **banc sur la base canonique : écrit juste 28 559, juste et lu 26 966**, les 31 120 verdicts identiques à ceux de la V3 avant l'échange
  (`cmp`), 8,1 s ;
- le modèle : §7.

**Les autres `.rkyv` de `poc/data/takalaya/` restent tels quels, illisibles par le module installé** (76 fichiers, aucun supprimé) :
`2wiki-contextes.avant-v3`, `2wiki-tout.avant-v3`, `2wiki-contextes.{avant-v2, cle, cle-temoin, consol, consol-temoin, coref0e, coref2,
fin3, fint3, g2t, g2v, homonymes, identite, identite2, id-n4P, id-nT, ingestion95, lecteur, lecteur2, lecteur3, lecture, lecture1, lecture2,
lecture3, lecture-diag, lecture-temoin, lp-arbitrage, lp-paragraphe, lp-phrase, lp-priorite, lp-union, metiers, non-ecrit,
non-ecrit-temoin, p4 … p11 et leurs -temoin, precisions, precisions-temoin, temoin, temoin2, temoin3, v2, v2-paragraphe}`,
`2wiki-marcheur2`, `2wiki-marcheur4`, `musique-dev{, .avant-v2, .ingestion95, .metiers, .temoin, .v2, .v2-paragraphe}`, `simple_2000`,
`wikidata-test{, .avant-v2, .ingestion95, .metiers, .temoin, .v2, .v2-paragraphe}`. **`musique-dev.rkyv` et `wikidata-test.rkyv` sont des
bases en service** (bancs de MuSiQue et de Wikidata) : à reconstruire en V3 avant leur prochaine mesure (même commande `vers_takalaya.py
--source …`). Les bases du code Python (`poc/data/code_python/v3/`) et leur module ne sont pas touchés.

**À l'agent du pilote** : ses démonstrations (`poc/data/jeux/pilote/dev.0.pkl`, `train.*.pkl`, `mondeB/`) gardent des ids de l'ancienne
base `2wiki-contextes` / `2wiki-tout` ; elles sont fausses contre les bases canoniques d'aujourd'hui et sont à refaire
(`pilote/demonstrations.py`) — ou à lire contre `2wiki-*.avant-v3.rkyv` avec le module `poc/data/v3/module-ancien/`.

## 7. Le modèle réentraîné sur les bases V3

**L'entraînement** (recette accélérée du monde B, mêmes réglages que `interaction.mondeB.json` : d 512, 8 couches, 8 têtes, abandon 0,1,
lr 6e-4, montée 1 000, 24 000 jetons par lot, graine 0, `--compiler --natures`, 8 époques) sur `jetons-mondeB.v3base` :
**1 461 s** (24,4 min ; monde B d'origine : 1 487 s), 7,4 Go de carte, perte de validation **0,00185** (d'origine : 0,00194). Par époque :
0,0291 / 0,0171 / 0,0139 / 0,0112 / 0,0068 / 0,0049 / 0,0022 / 0,0019 (d'origine : 0,0348 / 0,0173 / 0,0129 / 0,0103 / 0,0073 / 0,0045 /
0,0025 / 0,0019). La carte était partagée avec les entraînements du pilote (102 000 jetons/s pendant les 500 premiers pas, puis 251 000
à 272 000). Le modèle : `poc/data/modeles/interaction.pt` (après l'échange ; l'ancien : `interaction.avant-v3.pt`).

**Les mesures** (`interaction_mesurer.py`, comme au PLAN-AGENT §9.10 ; journal : `poc/data/mesures/interaction.mesures.json`, clés
`interaction:v3base`, `interaction:mondeB-temoin`, `interaction:mondeB-sur-v3base`, `égalités du monde A · interaction:v3base`,
`dialogues · interaction:v3base`, `éditabilité · interaction:v3base`) :

| dev entier (12 576) | modèle monde B d'avant, base d'avant | **modèle V3, base V3** | modèle d'avant, base V3 |
|---|---|---|---|
| exact | 8 414 (66,9 %) | **8 427 (67,0 %)** | 8 412 (66,9 %) |
| exact sur chemin | 8 352 / 8 635 (96,7 %) | 8 368 (96,9 %) | 96,7 % |
| refus justifiés / injustifiés | 2 938 / 176 | 2 941 / 164 | 2 940 / 179 |
| précision quand il répond | 88,9 % | 89,0 % | 88,9 % |
| mot hors des faits | 0,60 % | 0,49 % | — |
| requêtes par question / mal formées | 4,30 / 44 | 4,30 / 35 | — |
| dev.sachable (8 947) exact | 7 972 (89,1 %) | 7 982 (89,2 %) | — |
| test du marcheur (2 474) exact | 1 652 (66,8 %) | 1 655 (66,9 %) | — |
| éditabilité (100 faits changés) | 98 suivent, 2 autres | **99 suivent, 1 autre** | — |
| dialogues, second tour exact | 2 472 / 4 740 (52,2 %), sur chemin 96,5 % | 2 470 (52,1 %), sur chemin 96,6 % | — |
| égalités du monde A (1 008) : répondues / justes / fausses | 182 / 117 / 65 | 188 / 122 / 66 | — |
| durée de l'évaluation (carte partagée) | 82 s (témoin refait) | 102 s | 44 s |

**Écart au modèle d'avant : +13 exactes sur 12 576 (+0,1 point), dans le bruit** d'un réentraînement (l'attendu était ≈ 66,9 %). Deux
témoins pour séparer les causes :
- **le témoin** (ancien modèle, ancien module chargé depuis `poc/data/v3/module-ancien/`, base `2wiki-contextes.avant-v3.rkyv`) redonne
  les 12 576 conversations du fichier canonique `interaction.mondeB.jsonl` **à l'identique** (phrases, requêtes, jugements exacts) ; seuls
  19 jugements de relecture (`regles_v2`, `invention`) diffèrent : le relecteur a changé depuis (exemple : « lieu non donné : South Korea
  (North Marion High School (Oregon)) » ajouté) ;
- **l'ancien modèle sur la base V3** : 12 499 conversations identiques au renommage près, 77 différentes, exact 8 412 (−2). Les ids sont
  des chiffres que le modèle lit et recopie : quand `#317` devient `#367`, l'entrée du réseau change, et dans 77 cas sur 12 576 la
  génération aussi. Le réentraînement sur les ids V3 rend ces 77 cas à un modèle qui a vu les ids qu'il lit.

Les durées d'évaluation ne se comparent pas : la carte portait 9,4 Go des entraînements du pilote au début et 0,2 Go à la fin.

## 8. Ce qui reste

- `test_code_python_v3.py::test_le_module_v3_ne_remplace_pas_l_ancien` (chantier du code) ;
- `musique-dev` et `wikidata-test` à reconstruire en V3 ; les démonstrations du pilote à refaire ;
- les graphies (`requetes.Graphies.indexer_texte`) et les plongements ne sont pas déterministes (§3) : à corriger si l'identité d'une
  reconstruction doit couvrir ces fichiers (un `sorted(noms_de_la_base)` pour les graphies changerait les graphies actuelles).

## 9. Commits

Cortex (poussés sur `main`) : `1c9a80f` (le code pour les deux modules, pas 1), `29a4f0e` (2wiki-contextes V3), `af2a930` (2wiki-tout V3,
sachables), `04ec4b7` (trajectoires et jetons), `9fa3a47` (l'écriture par lots sur demande), `22e6f69` (les temps), `061dca9` (l'échange),
et le commit de cette mise à jour (le modèle, PLAN-REFLEXION §4.3). takalaya : rien (lu et compilé dans `poc/data/v3/`).

Outils de la bascule, non versionnés (`poc/data/` est ignoré) : `poc/data/v3/comparer_ids.py`, `condition_echange.sh`, `echanger.py`,
`mesurer_ecrivain.py`, `mesurer_chargement.py`, `mesurer_modele.sh`, `bases/construire_tout.sh`, `jeux/trajectoires.sh`.
