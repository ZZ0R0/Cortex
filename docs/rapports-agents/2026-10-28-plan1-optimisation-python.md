# Plan 1 — optimisation de la partie Python de l'ingestion et des mesures (28 octobre 2026)

Agent : optimisation Python (Opus). Source des goulots : `docs/recherche/audit-optimisation.md` (numéros n° 1 à n° 10 de sa partie 1).
Règle d'or (décision de l'utilisateur) : « ULTRA optimisé », sans rien changer aux résultats. Chaque point est vérifié par une preuve
d'identité : `cmp` octet pour octet de la base reconstruite, comparaison des prédictions décompressées, ou verdicts du banc identiques.
Toutes les sorties d'essai sont dans des fichiers à moi (`poc/data/takalaya/opti-*.rkyv`, le dossier temporaire de la session) ; aucune base
canonique, aucun cache de prédictions canonique n'a été écrit.

**Charge de la machine pendant les mesures.** Deux autres agents tournaient en même temps : l'entraînement du modèle d'interaction sur la
carte (15,6 Go de 16 Go occupés à partir de 01 h 18) et la génération de trajectoires (`interaction_trajectoires.py`, 24 processus de
4,3 Go chacun, environ 45 Go, par vagues). La charge (`uptime`, sur 80 fils) est notée avec chaque mesure ; elle est allée de 0,2 à 80.

## Chiffres bruts

| point | mesure | avant | après | preuve d'identité |
|---|---|---|---|---|
| 1 spaCy | banc complet (31 120 faits du dev) | 77,8 s | 25,4 s (cache vide), 18,7 s (cache plein) | fichier des 31 120 verdicts identique (`cmp`), écrit juste 28 559 |
| 1 spaCy | `compose.py` sur le dev (12 576 questions) | 38 s | 4 s (cache plein) | sortie `.jsonl` identique (`cmp`), exact 63,9 % |
| 2 carriere | opérations des 300 premiers articles de Wikipédia (1 350 629 mots) | 578,7 s | 205,8 s | pickle des 502 035 opérations identique (`cmp`) ; 2wiki-contextes `.rkyv` = canonique (`cmp`) |
| 3 passe A | tour 2, 2wiki-contextes | 32,1 s | 2 s | 512 fichiers de prédictions identiques (contenu décompressé) |
| 3 passe A | tour 2, 2wiki-tout | 157,9 s (rapport canonique) | 12 s | 0 candidat nouveau dans les deux cas |
| 3 passe A | passe entière, 2wiki-contextes / 2wiki-tout | 77,7 s / 380 s | 54,8 s / 260 s | idem |
| 3 passe A | tour 2 avec la coréférence « parent » active (150 parts, processeur) | 10,3 s, 1 083 candidats nouveaux | 2,1 s, les mêmes 1 083 | 150 fichiers identiques, 349 012 candidats demandés des deux côtés |
| 4 écrivain | `Ingestion.appliquer`, 1 506 105 opérations de Wikipédia | 2,76 µs par opération | 1,95 à 2,06 µs | base sauvée identique (`cmp`) |
| 4 tâches | 2wiki-contextes en tâches de ≤ 7 documents (8 075 tâches) | — | — | `.rkyv` = canonique (`cmp`), rapport identique hors durées et mémoire |
| 4 passe 2 | parts 1 à 4 de Wikipédia, 16 ouvriers | 733 s | 243 s (89 à 107 s à 40 ouvriers) | 4 `.rkyv` identiques (`cmp`) |
| 4 passe C | 2wiki-tout entier | 174 s (rapport canonique) | 159 s | `.rkyv` = canonique (`cmp`) |
| 5 passe B | 40 parts de 2wiki-contextes, en alternance | 157 à 188 documents/s | 293 à 317 (1 lecteur) | 40 fichiers identiques |
| 5 passe B | 200 parts de 2wiki-contextes | — | 324 à 340 (1 lecteur), 493 à 510 (2 lecteurs) | 200 fichiers identiques à la canonique |
| 15 préparation | opérations de 150 articles de la part 1 de Wikipédia | 97,6 s | 60,6 s | opérations égales (par valeur) |
| audit 2 §1.6 | `precisions.py --chaines` sur 2wiki-contextes | 12,5 s | 9,1 s | sortie identique (`cmp`) |
| 1 bis | banc complet, cache des lemmes plein, spaCy chargé seulement s'il manque un nom | 18,7 s, 1 898 Mo | 9,1 s, 1 082 Mo | verdicts identiques (`cmp`) |
| 3 + 15 | passe A, parts 1 à 4 de Wikipédia | 1 642 s | 542 s | 4 fichiers de prédictions identiques |
| 5 | passe B, part 1 de Wikipédia (4 546 articles) | 225 s (20,7 articles/s) | 124 s (37,9) | fichier identique |
| 15 binaire | relecture de la part 1 de Wikipédia (processeur) | 6,8 s (texte) | 4,0 s (binaire) | 6 407 814 documents de Wikipédia : 0 différent |
| total | Wikipédia anglais entier, estimé (passes A, B, C) | ≈ 74 h en série | ≈ 19,5 h en série, ≈ 14,5 h de bout en bout | — |

**Contrôles finaux (le code de tous les commits ci-dessous).** 2wiki-contextes reconstruit depuis les parts canoniques (qui ont maintenant
leur forme binaire à côté) : `.rkyv` identique à la canonique (`cmp`) ; banc sur la base canonique et sur la base reconstruite : fichier des
31 120 verdicts identique à celui d'avant tout changement, écrit juste 28 559 ; `pytest` : 515 passés.

## 1. spaCy appelé nom par nom (`poc/mesures/couverture.py`) — FAIT, commit 2c097aa

**Le mécanisme d'avant.** `Resolveur.lemmes` passait chaque nom (par exemple « The Uninvited Guest ») seul dans `en_core_web_lg`, analyseur
syntaxique compris, à 2,27 ms le nom. Sur le banc : 26 507 appels, 26 272 noms distincts, 60,1 s sur 75,4 s du programme (80 %), mesuré en
enveloppant la méthode.

**Ce qui a été fait.**
- `CacheLemmes` : pour chaque texte exact passé à spaCy, les jetons (lemme en minuscules, `pos_`, ponctuation) sont gardés sur le disque dans
  `poc/data/cache/lemmes/core_web_lg-3.8.0-<empreinte>.jsonl`. L'empreinte est faite du nom et de la version du modèle, de la version de
  spaCy (3.8.16) et des composants actifs (`tok2vec, tagger, parser, attribute_ruler, lemmatizer`) : un autre modèle écrit un autre fichier.
  On garde les jetons et non la liste filtrée : un changement de `CATEGORIES_NOTION` ne rend pas le cache faux. Une ligne :
  `["The Uninvited Guest", [["the", "DET", 0], …]]`. Écriture en fin de fichier (`O_APPEND`, une écriture par lot) : plusieurs processus
  écrivent sans mêler leurs lignes ; une ligne coupée est ignorée à la relecture (testé).
- `Resolveur.prechauffer(textes)` passe les noms par lots de 256 (`nlp.pipe`). Le banc prépare d'un coup sujets, objets et titres
  apparentés de ses faits (`noms_a_resoudre`) ; `couverture.mesurer` prépare sujets et objets. Un nom oublié est résolu un à la fois :
  le temps change, pas le verdict.
- La signature de `lemmes()` ne change pas : `poc/intellect/requetes.py` (pas modifié, il appartient à l'agent du modèle) en profite par le
  cache disque.

**Vérifications.**
- Par lots de 256 contre un à un, sur les 26 272 noms du banc : (forme, `lemma_`, `pos_`, `is_punct`) de chaque jeton, 0 différence. 58,4 s
  un à un, 5,6 s par lots.
- Sans l'analyseur syntaxique (gain annoncé de 18 % par l'audit) : 130 noms sur 26 272 changent, par exemple « Crimen a las tres » où « a »
  passe de PRON à DET (`attribute_ruler` lit la dépendance). **L'analyseur reste actif.**
- Banc complet : fichier des 31 120 verdicts identique octet pour octet, cache vide et cache plein ; écrit juste 28 559.
- `compose.py` sur le dev : sortie identique (`cmp`), 8 031 exacts.
- Test : `poc/tests/test_cache_lemmes.py` (lots = appel isolé, relecture du disque, ligne coupée). Suite : 439 passés, 1 erreur de collecte
  dans `test_interaction_modele.py` (fichier de l'autre agent en cours d'écriture, `SyntaxError` à sa ligne 196).

**Ce qui coûte encore dans le banc (cache plein, sous profileur)** : `entites.forme_du_titre`, 1 938 804 appels, 14 s sur 38 s ; il est appelé
par `titres_apparentes` et `cles_du_contexte`. Non traité (voir « Ce qui reste »).

## 2. `regles/carriere.py:334` — FAIT, commit 491a8eb

**Le mécanisme d'avant.** `sans_sujet = not any(x.gouverneur == k … for x in mots)` parcourait tout le document pour chaque mot `k`, avant
le test « ce mot est-il un verbe d'études ? » : n² comparaisons par document.

**Ce qui a été fait.** Le test du verbe d'abord ; la recherche du sujet seulement pour un verbe d'études. `any` n'a pas d'effet de bord : les
opérations sont les mêmes.

**Vérifications.** 300 premiers articles de Wikipédia (part 0, 4 500 mots par article en moyenne) : 578,7 s → 205,8 s (×2,8), pickle des
502 035 opérations identique. 2wiki-contextes reconstruit (16 ouvriers, sortie `opti-2wiki-contextes.rkyv`) : identique à la canonique.
Avant ce point, j'ai vérifié que le code du dépôt reconstruit bien la canonique à l'identique (33,5 s, `cmp` égal).

## 3. Le tour 2 de la passe A (`ingestion/passe_lecteur.py`) — FAIT, commit 7ff921d

**Pourquoi le tour 2 ne trouvait rien.** Un fait du lecteur par phrase ne peut changer les mots d'une phrase suivante que par `faits_avant`
(`vers_takalaya._preparer` → `entites.ramener_parents` : « his father » devient le père écrit juste avant). Or le cas « parent » de la
coréférence est coupé par défaut (`CAS_COREFERENCE_DEFAUT = "type,famille"`, `entites.py:1471`) : `faits_avant` n'est jamais appelé
(0 appel sur 40 parts, compté). Le tour 2 relisait donc chaque document exactement comme au tour 1.

**Ce qui a été fait (forme exacte, pas un tour supprimé).** Au tour 1, la collecte note, par document, les empreintes des entrées que le
lecteur lit pendant un appel à `faits_avant` (`CollecteParDocument` ; crochet `_CONTEXTE_INGESTION["observer_faits_avant"]` posé par la
passe seulement, absent de l'ingestion). Le tour 2 ne refait que les documents dont une de ces empreintes a une prédiction acceptée
(au-dessus de son seuil, même décision que `PredictionsDuLecteur.lire` sur la confiance arrondie comme elle est écrite) ; les autres
lignes de la part sont sautées sans être décodées, et leurs candidats demandés au tour 1 sont recomptés (le rapport ne change pas). Si la
passe reprend après un arrêt entre les deux tours, tout est relu (pas d'état gardé sur le disque).

**Vérifications.**
- 2wiki-contextes (coréférence par défaut) : 0 document relu au tour 2, tour 2 32,1 s → 2 s ; les 512 fichiers de prédictions identiques à
  ceux de l'ancien code relancé sur la même copie (contenu décompressé). Les fichiers canoniques, eux, diffèrent déjà de l'ancien code
  relancé (215 parts sur 512 : des clés nouvelles comme les dates « d:0309 », 4 relations sur 1 083 595, confiances jusqu'à 0,02) — ils ont
  été écrits avec un code d'ingestion plus ancien ; ce n'est pas un effet de ce point.
- 2wiki-tout : 0 document relu, tour 2 12 s (canonique : 157,9 s), passe entière 260 s (canonique : 380 s).
- Avec `CORTEX_COREF=type,famille,parent` (le cas où le tour 2 sert), 150 parts, sur le processeur pour ne pas prendre la carte : l'ancien
  tour 2 trouve 1 083 candidats nouveaux (82 phrases) ; le nouveau relit 256 documents sur 16 144 et trouve les mêmes 1 083 ; 150 fichiers
  identiques ; candidats demandés 349 012 des deux côtés ; 10,3 s → 2,1 s.
- Tests : `test_lecteur.py` (15 passés, dont `test_tour_2_ne_relit_que_les_documents_touches`).
- **Wikipédia, parts 1 à 4 (31 152 articles, une source à moi où elles sont renumérotées 0 à 3)** : ancien code (491a8eb, 7 ouvriers, les
  deux tours entiers) 1 642 s (tour 1 944 s, tour 2 659 s, 0 candidat nouveau) ; nouveau code (36 ouvriers, préparation du point 15, parts
  binaires) 542 s (tour 1 506 s, tour 2 17 s), ×3,0 ; les 4 fichiers de prédictions identiques (contenu décompressé), 4 948 998 candidats
  des deux côtés. Avec une tâche par part, 4 parts n'occupent que 4 ouvriers dans les deux cas : le gain vient du tour 2 et de la
  préparation, pas du nombre d'ouvriers. Sur la carte : 96,5 s puis 76,9 s pour les mêmes 4,95 M candidats (51 000 puis 64 000 par
  seconde ; la carte était partagée pendant l'ancien).

## 4. L'ingestion parallèle (`ingestion/vers_takalaya.py`) — FAIT, commit b11a7e5

**Ce qui a été fait.**
- Tâches de la passe 2 : des tranches de documents consécutifs d'une part, au plus 1 000 documents et 200 000 mots
  (`tranches_d_une_part`, `taches_d_ingestion`), rendues dans l'ordre (`_resultats_en_ordre`). Le nombre de mots de chaque document vient
  de la passe 1 (`_travail_groupes` rend un `array("I")` par part). L'ouvrier saute les lignes d'avant sa tranche sans les décoder et
  s'arrête à la fin de sa tranche. Exemple : la part 0 de Wikipédia (1 763 articles de 4 500 mots en moyenne) était une seule tâche
  d'environ 20 minutes ; elle se coupe maintenant tous les ~44 articles. Avant, avec une tâche par part, 4 parts n'occupaient que 4
  ouvriers sur 16.
- Les opérations reviennent picklées (des octets) et ne sont décodées par le principal qu'au moment de les écrire.
- `evenements_distincts` : un compteur (un événement compte quand `event` alloue un id) au lieu de l'ensemble des ids (862 Mo pour
  10,4 M ids sur wikipedia-00). Même valeur : 461 141 sur 2wiki-contextes, 1 809 277 sur les parts 1 à 4 de Wikipédia.
- Le fichier des titres est lu une fois au lieu de trois.
- L'écrivain (`Ingestion.appliquer`) : chemin rapide en ligne pour « lien » et « evenement », mêmes appels à la base dans le même ordre :
  2,76 → 1,95–2,06 µs par opération sur 1 506 105 opérations de Wikipédia, base identique.
- `processus_pour_ingestion` : au plus 40 (les cœurs physiques ; 64 ouvriers ne font pas mieux que 40, voir plus bas), et au plus
  (mémoire disponible − 10 Go − pic estimé du principal) / 0,4 Go. Pic du principal estimé à 15 × la taille gzip des parts lues (mesuré :
  2wiki-contextes ×15, 2wiki-tout ×11, wikipedia-00 ×15). 0,4 Go par ouvrier : PSS mesurée 0,21 à 0,26 Go (deux fois de marge).
  L'ancien coût, 0,6 Go mesuré sur 2Wiki avec une tâche par part, aurait lancé 56 ouvriers à 2,8 Go sur Wikipédia (157 Go).
  `wikipedia_par_etapes.py` passe à ce calcul (12 ouvriers fixés avant).

**Mesures, parts 1 à 4 de Wikipédia (31 152 articles, seuil des groupes 20, sorties `opti-wp-*.rkyv`).** La charge allait de 9 à 90
pendant ces mesures (les deux autres agents).

| code | ouvriers | passe 2 | total | ouvrier au plus (VmHWM) | principal au pic |
|---|---|---|---|---|---|
| avant (491a8eb, une tâche par part) | 16 | 733 s | 895 s | 2 232 Mo | 4 978 Mo |
| après | 16 | 243 s | 401 s | 1 636 Mo | 4 535 Mo |
| après | 40 | 89 à 107 s | 235 s | 1 598 Mo | — |
| après | 64 | 106 s | — | 1 579 Mo | — |

Les quatre `.rkyv` sont identiques octet pour octet (`cmp`) ; les rapports ne diffèrent que par les durées. À 40 ouvriers, l'écrivain
passe 39 à 42 s à écrire 8 852 185 opérations, 7,5 s à décoder les paquets, et attend les ouvriers le reste du temps (mesuré en enveloppant
`appliquer`, `pickle.loads` et `AsyncResult.get`).

**Vérifications.** 2wiki-contextes : `.rkyv` identique à la canonique avec les tâches par défaut (512 tâches) et avec des tâches de 7
documents (8 075 tâches). 2wiki-tout : identique à la canonique, 159 s au total (rapport canonique : 174 s à 20 ouvriers ; passe 2
94 → 83 s). Test `test_ingestion_par_tranches_donne_la_meme_base` (tranches de 2 documents ou 12 mots, avec le texte brut du corpus) ;
`test_ingestion.py` 14 passés. Suite complète : 481 passés, 3 échecs dans `test_code_python_*` (fichiers de `poc/code_python/` en cours de
modification par l'agent du code, non commités ; aucun lien avec ces changements).

**Incident.** Un premier essai à 40 ouvriers sur 8 parts a été arrêté par moi (par pid) quand la mémoire disponible est tombée à 3 Go : les
24 processus de trajectoires de l'autre agent (≈ 45 Go) tournaient en même temps. Depuis, chaque essai est gardé par un script qui
l'arrête sous 10 Go disponibles ; il a arrêté deux autres essais pour la même raison.

**NUMA (second audit §1.3) — codé, pas encore commité ni mesuré.** Pendant la passe 2, l'écrivain est fixé sur le nœud 0 (ses 40 fils) avec
la mémoire préférée sur ce nœud (`set_mempolicy` par `ctypes`, sans droits) ; les ouvriers reprennent les fils d'avant (`liberer_numa`
dans `_init_operations`) ; tout est rendu à la fin de la passe. `CORTEX_SANS_NUMA=1` coupe. Un `taskset` de l'utilisateur reste respecté
(les fils d'avant sont gardés, pas « toute la machine »).

## 5. Le lecteur V2, passe B (`ingestion/lecteur_paragraphe.py`, `passe_lecteur_paragraphe.py`) — FAIT, commit 012c076

**Ce qui coûtait (profil sur la carte, 40 parts de 2wiki-contextes, 4 415 paragraphes, 25,6 s).** `LecteurParagraphe.etats` : 10,5 s en
Python. Pour CHAQUE paragraphe, la fusion des fenêtres faisait une dizaine de petits calculs sur la carte (`arange`, `full_like`,
`minimum`, comparaisons) et une indexation par masque, qui oblige le processeur à attendre la carte. Or presque tous les paragraphes
tiennent dans une seule fenêtre : leur fusion est une simple copie.

**Ce qui a été fait.**
1. Les paragraphes d'une seule fenêtre sont copiés d'un coup pour tout le paquet (`torch.where` sur un masque de longueur) ; le chemin
   général reste pour les paragraphes à plusieurs fenêtres. Mêmes valeurs : une copie, sans calcul.
2. Le découpage en jetons du lot suivant (`encoder`) se fait dans un fil pendant que le lot courant attend la carte. Les lots, leur
   contenu et leur ordre ne changent pas.
3. `--processus N` : N lecteurs, chacun dans son processus avec sa copie du modèle (`--fraction-carte` de la mémoire de la carte au
   plus), lisent chacun des parts entières, au plus 2 × N parts en avance ; le principal écrit les fichiers dans l'ordre. Une part est lue
   par un seul lecteur avec les mêmes lots : mêmes faits.
4. Le corpus est lu part par part (un itérateur) et seulement jusqu'à `--parts-max` : avant, `documents_par_part` mettait tout le corpus
   en mémoire (19 Go pour Wikipédia anglais), même avec `--parts-max`. Une erreur de ma première version (l'itérateur lu deux fois : une part
   sur deux sautée, 2 203 documents au lieu de 4 415) a été vue au contrôle et corrigée (`itertools.tee`).

**Mesures (2wiki-contextes, la carte partagée avec l'entraînement de l'autre agent).** Une seule contrainte d'identité : les lots
doivent rester les mêmes (même tri, mêmes paquets), sinon le calcul en bf16 change les dernières décimales et des confiances arrondies
changent ; les lots n'ont pas été touchés.

| mesure | avant | après, 1 lecteur | après, 2 lecteurs |
|---|---|---|---|
| 40 parts, en alternance avant / après | 156,6 et 187,6 documents/s | 293,1 et 317,3 | 273 et 314 (le chargement de 2 modèles pèse sur 40 parts) |
| 200 parts, en alternance | — | 324,4 et 340,0 | 492,6 et 510,0 |
| 512 parts (le dev entier) | rapport canonique : 336,9 documents/s, 163 s | 276,1 documents/s, 199 s, pendant une ingestion à 40 ouvriers | — |

Le rapport canonique (336,9 documents/s) a été mesuré sur une machine libre ; mes mesures « avant » (156 à 188) partageaient la carte avec
l'entraînement de l'autre agent : seules les mesures en alternance se comparent.

**Vérifications.** Les 512 fichiers de prédictions du dev entier sont identiques (contenu décompressé) aux fichiers canoniques ; sur 200
parts, 1 et 2 lecteurs identiques entre eux et à la canonique ; sur 12 parts, sur le processeur, 1 et 3 lecteurs identiques. Tests
`test_lecteur_paragraphe.py` et `test_audit_lecteur_v2.py` : 22 passés.

**Wikipédia (part 1, 4 546 articles longs, une source à moi faite de cette seule part).** Ancien code : 20,7 articles/s, 225 s ; nouveau,
1 lecteur : 37,9 articles/s, 124 s ; pic de la carte 4,47 Go dans les deux cas ; fichiers identiques. Un premier essai avec 3,1 Go de carte
par lecteur avait manqué de mémoire (les articles longs se lisent par plusieurs fenêtres) : relancé avec 5,4 Go. Deux lecteurs sur
Wikipédia demanderaient ~9 Go de carte : non essayé, la carte étant partagée.

## Second audit (`2026-10-28-plan1-audit-optimisation-2.md`), points confiés à cet agent

- **§1.6 `precisions.py` `mesurer_chaines`** — FAIT, commit 50fdc88 : chaque ouvrier « spawn » chargeait la base (`Takalaya.load`,
  8 copies) ; il l'ouvre maintenant en archive (`Archive.open`, projetée en mémoire et partagée). `precisions.py --chaines` sur
  2wiki-contextes : 12,5 s → 9,1 s, fichier de sortie identique (`cmp`) : 8 947 questions, direct 8 272, alias 8 392, precise 8 541.
- **§1.5 `entrainer_lecteur_paragraphe.py`** — FAIT, commit 50fdc88 : les trois pertes s'additionnent sur la carte en float64 et ne sont lues que tous les 100 pas
  (avant : trois attentes de la carte par pas). La somme est la même que celle des `float(...)` d'avant (mêmes valeurs, même ordre, même
  précision double : vérifié égal sur 1 000 valeurs). Pas d'entraînement relancé (la carte est prise). **La taille des lots
  (`PARAGRAPHES_PAR_LOT = 96`) n'est pas touchée : proposé, décision de l'utilisateur** — lots de ~200 paragraphes (~16 000 jetons) au lieu
  de 96 (~7 000 jetons), ×1,3 à ×1,8 estimé par l'audit, F1 du lecteur à revalider (0,839 aujourd'hui).
- **§1.8 fils d'OpenBLAS** — FAIT, commit a88af78 : les ouvriers de l'ingestion sont créés par `fork` et n'avaient déjà qu'un fil
  (compté : 1 fil par ouvrier pendant la passe 2) ; ils passent par `cortex.execution.pool_fork` (le module commun écrit par l'agent des
  correctifs du second audit : ramasse-miettes gelé avant le `fork`, un fil de calcul par ouvrier). Base identique.
- **§1.3 NUMA** — FAIT (commit a88af78), gain mesuré −7 % sur l'écrivain seul, rien sur la passe 2 à 4 parts : pendant la passe 2, l'écrivain est fixé sur le nœud 0
  (`cortex.execution.fixer_noeud`, mémoire préférée sur ce nœud), rendu à la fin ; les ouvriers reprennent les fils d'avant (un `taskset` de
  l'utilisateur reste respecté) ; `CORTEX_SANS_NUMA=1` coupe. Base identique (`cmp`, parts 1 à 4 de Wikipédia et 2wiki-contextes). La
  mesure en alternance (avec / sans, deux fois) n'a pas pu se faire : la charge est montée à 160 (trois `pytest` de 2 000 % chacun d'un
  autre agent) et le garde-mémoire a arrêté deux des quatre essais. Seconde série, en alternance, parts 1 à 4 de Wikipédia en texte,
  40 ouvriers, 4 `.rkyv` identiques à l'ancien code — mais la charge allait de 20 à 73 (la conversion binaire et un autre agent) :

  | essai | charge avant → après | passe 2 | écriture (`appliquer`) |
  |---|---|---|---|
  | sans NUMA | 20 → 32 | 117 s | 64,6 s |
  | avec | 32 → 30 | 115 s | 58,3 s |
  | sans | 30 → 73 | 153 s | 79,9 s |
  | avec | 73 → 33 | 104 s | 52,0 s |

  Moyennes : écriture 72,3 → 55,2 s (−24 %), passe 2 135 → 110 s, mais la machine n'était pas libre. **Troisième série, machine plus calme
  (charge 10 à 19)** : écriture sans NUMA 41,2 et 37,1 s, avec 38,4 et 34,2 s (moyennes 39,2 → 36,3 s, −7 %) ; passe 2 sans 73 et 68 s, avec
  79 et 69 s : aucun gain sur la passe, car l'écrivain attend les ouvriers 44 à 56 s sur ~70 (ce sont eux la limite à 40 ouvriers sur 4
  parts). Les 4 bases identiques. Conclusion : le NUMA fait gagner ~7 % à l'écrivain seul ; il ne compte que quand l'écrivain devient la
  limite (une base de Wikipédia de 24 parts, où les tâches sont nombreuses et les ouvriers moins en attente) — non mesuré à cette taille.

## Point 15 de l'audit (ajouté par le coordinateur)

**La préparation de l'ingestion — FAIT, commit 0f95773.** Profil des opérations sur 600 articles de la part 1 de Wikipédia (2 350 788 mots,
1,24 s par article, 910 s sous profileur) : `lieux._dependants` 160 s (il parcourt tout le document à chaque appel, 331 610 appels) ;
`forme_du_titre` 8 872 086 appels, 75 s ; `oeuvres._enfants` 39 s ; `entites._refaire_indices` 66 s ; `parente._enfants` 14 s ; `re.sub` avec
un motif écrit en chaîne, 27,9 M appels (le cache des regex coûte 22,8 s).
- Un index des dépendants par phrase (`ingestion/index_mots.py`, calculé une fois par liste de mots, gardé tant que c'est la même liste)
  pour `lieux._dependants`, `oeuvres._enfants`, `parente._enfants` ; `forme_du_titre` en cache (100 000 entrées au plus ; un titre qui n'est
  qu'une parenthèse n'est pas gardé : il dépend de `CORTEX_SANS_CORRECTION`) et ses regex compilées.
- 150 articles de la part 1 : 97,6 s → 60,6 s (×1,6), opérations égales (comparées par valeur ; les octets du pickle diffèrent seulement
  parce que des chaînes égales sont maintenant le même objet). 2wiki-contextes : `.rkyv` identique à la canonique ; parts 1 à 4 de
  Wikipédia : identique à l'ancien code.
- `_refaire_indices` reconstruit chaque `Mot` : la dataclass `Mot` est le chantier d'un autre agent (second audit §1.2, commit e74954a :
  `Mot` non gelé, construit en positionnel ; relecture d'une part 13,9 → 7,2 s) ; pas touché ici.

**Le format binaire des parts — FAIT, commit a88af78.** `cortex/parts_binaires.py` écrit `binaire/partNNNN.mots` À CÔTÉ de chaque
`partNNNN.gz` : blocs de 64 documents, chacun zlib(pickle des sept champs de chaque mot), les chaînes égales d'un bloc écrites une fois ;
l'en-tête porte la taille et la date de la part texte, et la binaire n'est lue que si elles correspondent (sinon le texte, comme avant ;
`CORTEX_SANS_BINAIRE=1` force le texte). `python -m cortex.parts_binaires DOSSIER` convertit puis relit chaque part dans les deux formes et
compare les `Mot` document par document ; une binaire fausse est supprimée (la texte fait foi). Les parts texte ne sont jamais modifiées.
- Mesuré sur la part 1 de Wikipédia : 52,8 Mo au lieu de 57,7 Mo ; relecture 6,8 → 4,0 s de processeur (après le `Mot` non gelé de l'autre
  agent ; 19,9 s avant lui) ; une tranche de 100 documents 0,05 s (le texte devait décompresser tout ce qui précède).
- Identité : parts 1 à 4 de Wikipédia, 0 document différent sur 31 152 ; l'ingestion de ces 4 parts depuis la binaire donne un `.rkyv`
  identique à l'ancien code ; 2wiki-contextes depuis la binaire : identique à la canonique. Test `test_parts_binaires.py`.
- Conversion des parts canoniques (à côté, rien supprimé ; `df -h` avant : 1,3 To libres) : 2wiki-contextes 512 parts, 54 957 documents,
  0 différent, 37,7 Mo (texte 35,7) ; 2wiki-tout 512 parts, 384 857 documents, 0 différent, 244 Mo (texte 230) ; **Wikipédia anglais 512
  parts, 6 407 814 documents, 0 différent, 27,8 Go (texte 28,9 Go), 35 min à 12 processus** (`poc/data/analyse/wikipedia/binaire/`, 26 Go
  de plus sur le disque ; 1,3 To libres après).
  **Supprimer les parts texte reste la décision de l'utilisateur** (je ne l'ai pas fait et ne le propose pas : la binaire n'est relue que
  par ce code, la texte par tout le reste).

**L'empreinte par candidat — analysé, NON FAIT.** Aujourd'hui toute modification d'un fichier de `poc/ingestion/` ou `poc/cortex/` fait
refaire toute la passe A (`passe_lecteur.empreinte_du_code`). Garder les prédictions des candidats dont l'empreinte (`cle_entree` : titre,
phrase, étendues) n'a pas changé n'économise que le passage sur la carte : la partie chère de la passe A est le chemin des règles sur le
processeur, qu'il faut refaire pour savoir quels candidats existent. Et une prédiction gardée vient d'un autre lot que celle d'une passe
neuve : en bf16 la confiance peut différer à la 4ᵉ décimale (mesuré : les fichiers canoniques et une passe refaite par le code actuel
diffèrent de 0,02 au plus sur la confiance arrondie des lignes « aucune », 4 relations sur 1 083 595), donc le fichier ne serait plus
identique à une passe neuve. Contraire à la règle d'or : laissé à la décision de l'utilisateur.

## Estimation : Wikipédia anglais entier (512 parts, 6 407 814 articles, 28,9 Go de parts)

**La méthode.** Chaque passe est mesurée sur un morceau de Wikipédia, ancien code et nouveau code sur le même morceau, puis multipliée par
le rapport des tailles : les parts 1 à 4 font 228 Mo sur 28,9 Go (×126,8), la part 1 seule 57,7 Mo (×501). Les premières parts portent les
articles les plus longs (4 500 mots en moyenne pour la part 0) : le rapport des tailles suppose un coût par octet constant, ce qui surestime
plutôt les parts suivantes, plus courtes, pour les règles en n².

**Passe A (le lecteur par phrase).** Mesuré sur les parts 1 à 4. Le travail des ouvriers : ancien 4 × 1 603 s = 6 412 s de processeur (deux
tours), nouveau 4 × 506 s = 2 024 s ; la carte : 96,5 s et 76,9 s. Sur Wikipédia : ancien 813 000 s de processeur, soit 32 h à 7 ouvriers
(le réglage par défaut de `passe_lecteur.py`), plus 3,4 h de carte ; nouveau 257 000 s, soit 3,0 h à 24 ouvriers, la carte 2,7 h en même temps
(elle prédit pendant que les ouvriers préparent) : **≈ 3 h** si l'on passe `--processus 24` (le défaut reste 7, voir « Ce qui reste »).

**Passe B (le lecteur V2).** Mesuré sur la part 1 : ancien 225 s, nouveau 124 s (1 lecteur). Sur Wikipédia : ancien 31 h ; nouveau 17,3 h
à 1 lecteur, **≈ 11,5 h à 2 lecteurs** (×1,5 mesuré sur 200 parts de 2Wiki ; 2 × 5,4 Go de carte, ce qui suppose la carte libre).

**Passe C (l'ingestion), 22 bases de 24 parts.** Parts 1 à 4 à 40 ouvriers : passe 1 (groupes) 58 à 65 s, passe 2 71 à 107 s, la suite
(consolidation, homonymes, précisions, sommeil, sauvegarde) 26 s, la mise en place (titres, décalages) ~37 s. Par base de 24 parts : passe
2 7 à 11 min, passe 1 1 à 1,5 min (les 24 parts lues en même temps), la suite ~2,6 min, la mise en place ~0,6 min, soit 11 à 16 min ; pour
21,3 bases : **4 à 5,7 h**. Ancien code à 12 ouvriers (`wikipedia_par_etapes.py`) : passe 2 ≈ 24 parts / 12 × 733 s par part = 24 min par
base, ~30 min avec le reste, soit ≈ 10,7 h (l'audit disait ~9 h).

**Total.** Ancien : 32 + 31 + 10,7 ≈ **74 h** en série (l'audit disait ~50 h : il comptait 17 h 30 pour la passe A). Nouveau : 3 + 11,5 + 5 ≈
**19,5 h** en série ; la passe B (carte) peut tourner pendant la passe C (processeur) : **≈ 14,5 h de bout en bout** (passe A, puis B et C
ensemble). L'audit visait 8 à 10 h : la passe B sur la carte reste la limite (3 lecteurs, s'ils tiennent sur la carte, la ramèneraient vers
8 à 9 h, non mesuré). Ces chiffres sont mesurés sur une machine chargée par d'autres agents (charge 9 à 160) : sur une machine libre, les
passes A et C seraient plus courtes.

## Ce qui reste

- **Le NUMA à la taille d'une base de Wikipédia** (24 parts) : sur 4 parts, −7 % sur l'écriture et rien sur la passe 2 (charge 10 à 19).
- **`passe_lecteur.py --processus`** : le défaut est 7 ; sur Wikipédia, 24 ouvriers suffiraient à nourrir la carte (2 450 candidats/s par
  ouvrier mesurés, la carte en prédit 64 000/s) ; la mémoire des ouvriers à 24 n'est pas mesurée (à 36 : 47 Go en somme des RSS, mémoire
  partagée comptée plusieurs fois) — le défaut n'a pas été changé.
- **La passe A découpe par parts entières** (comme la passe C avant le point 4) : sur 4 parts, 4 ouvriers travaillent. Des tâches par
  tranches y demanderaient de garder l'ordre des candidats de la part (leur ordre fixe les lots et donc les confiances) : non fait.
- **Plusieurs lecteurs V2 sur Wikipédia** : non mesuré (≈ 5,4 Go de carte par lecteur).
- **L'empreinte par candidat** : laissée à la décision de l'utilisateur (voir point 15).
- **Les parts texte** : les parts binaires sont à côté ; supprimer les parts texte (28,9 Go pour Wikipédia) est la décision de
  l'utilisateur.
- Relevé, hors des points confiés : la suite de l'ingestion après la passe 2 (consolidation, homonymes, précisions) tourne sur un seul fil :
  ~26 s pour 4 parts, ~2,6 min par base de Wikipédia estimées.

## Commits

- 2c097aa — couverture : spaCy par lots et cache des lemmes sur le disque (point 1).
- 491a8eb — carriere : le verbe d'études testé avant la recherche du sujet (point 2).
- 7ff921d — passe_lecteur : le tour 2 ne relit que les documents où le lecteur peut changer les mots (point 3).
- 5561af8, 9439341, 366d1f2 — ce rapport.
- b11a7e5 — ingestion parallèle : tâches par tranches, écrivain en ligne, ouvriers selon la mémoire mesurée (point 4).
- 012c076 — lecteur V2 : fenêtres uniques copiées d'un coup, découpage en avance, lecteurs en parallèle, corpus part par part (point 5).
- 50fdc88 — precisions --chaines en archive ; pertes du lecteur V2 additionnées sur la carte (second audit §1.6, §1.5).
- 3745fbc — couverture : spaCy chargé seulement au premier nom absent du cache.
- 0f95773 — préparation de l'ingestion : index des dépendants, `forme_du_titre` en cache (point 15).
- a88af78 — parts d'analyse en binaire, écrivain sur un nœud NUMA, ouvriers par `pool_fork` (point 15, second audit §1.3, §1.8).
