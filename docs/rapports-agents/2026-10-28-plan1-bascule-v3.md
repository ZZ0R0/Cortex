# Plan 1 §4.3 — la bascule de Cortex sur takalaya V3 (28 octobre 2026)

Agent : bascule V3 (Opus). Consigne : `docs/PLAN-REFLEXION.md` §4.3, en deux temps. **Temps 1** : tout préparer sans toucher au `.venv`
ni aux bases canoniques (module V3 dans un dossier à part, code de `poc/` qui marche avec les deux modules, bases V3 dans des fichiers
nouveaux, fichiers d'ids recalculés, modèle réentraîné). **Temps 2** : l'échange des fichiers, seulement quand plus aucun processus ne
charge l'ancien module ni ne lit les bases `2wiki-*.rkyv`. Ce fichier est tenu au fil du travail.

État : **temps 1 en cours**.

## Chiffres bruts

| vérification | résultat |
|---|---|
| module V3 compilé (`--profile dist --features python`, allocateur système) | `takalaya` origin/main **6d9d00b**, 1 min 00 s ; sha256 `fcd49367…d38458` |
| code modifié + ancien module : `2wiki-contextes` reconstruite | **identique** à la canonique (`cmp`), 51 s |
| pytest, ancien module | 525 passés, 1 sauté (le test des lots, propre au V3), 3 échecs hors de ce chantier (voir §2) |
| pytest, `PYTHONPATH=poc/data/v3/module` | 525 passés, 4 échecs hors de ce chantier (les mêmes 3 + 1 attendu, voir §2) |
| écriture par lots = écriture un à un (V3, test) | même fichier sauvé, même rapport (refus par motif compris) |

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

(en cours)

## 4. Ce qui garde des ids de takalaya

(en cours)

## 5. Les temps avant / après

(en cours)

## 6. Ce qui reste

- Temps 1 : bases V3, fichiers d'ids, modèle, mesures.
- Temps 2 : l'échange.

## 7. Commits

(au fil du travail)
