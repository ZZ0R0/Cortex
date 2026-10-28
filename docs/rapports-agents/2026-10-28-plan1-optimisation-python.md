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

## 4. L'ingestion parallèle (`ingestion/vers_takalaya.py`) — EN COURS (codé, vérifié sur 2Wiki, mesure Wikipédia en cours)

**Ce qui a été codé.**
- Tâches de la passe 2 : des tranches de documents consécutifs d'une part, au plus 1 000 documents et 200 000 mots
  (`tranches_d_une_part`, `taches_d_ingestion`), rendues dans l'ordre (`_resultats_en_ordre`). Le nombre de mots de chaque document vient
  de la passe 1 (`_travail_groupes` rend un `array("I")` par part). L'ouvrier saute les lignes d'avant sa tranche sans les décoder et
  s'arrête à la fin de sa tranche. Exemple : la part 0 de Wikipédia (1 763 articles longs) faisait une tâche d'environ 20 minutes ; elle se
  coupe maintenant tous les ~44 articles.
- Les opérations reviennent picklées (des octets) et ne sont décodées par le principal qu'au moment de les écrire.
- `evenements_distincts` : un compteur (un événement compte quand `event` alloue un id) au lieu de l'ensemble des ids (862 Mo pour
  10,4 M ids sur wikipedia-00). Même valeur : 461 141 sur 2wiki-contextes.
- Le fichier des titres est lu une fois au lieu de trois.
- L'écrivain (`Ingestion.appliquer`) : chemin rapide en ligne pour « lien » et « evenement », mêmes appels à la base dans le même ordre :
  2,76 → 1,95–2,06 µs par opération sur 1 506 105 opérations de Wikipédia, base identique.
- `processus_pour_ingestion` : fils − 2, plafonnés par (mémoire disponible − 10 Go − pic estimé du principal) / coût d'un ouvrier. Pic du
  principal estimé à 15 × la taille gzip des parts lues (mesuré : 2wiki-contextes ×15, 2wiki-tout ×11, wikipedia-00 ×15). Coût d'un
  ouvrier : PSS mesurée 0,25 Go sur Wikipédia avec les tranches (16 ouvriers, 4 parts) — la valeur de la constante est à caler sur la
  mesure à 40 ouvriers.

**Vérifications.** 2wiki-contextes : `.rkyv` identique à la canonique avec les tâches par défaut (512 tâches) et avec des tâches de 7
documents (8 075 tâches) ; rapport identique hors durées et mémoire. Test `test_ingestion_par_tranches_donne_la_meme_base` (tranches de
2 documents ou 12 mots, avec le texte brut du corpus) ; `test_ingestion.py` 14 passés.

**Incident.** Un premier essai à 40 ouvriers sur 8 parts de Wikipédia a été arrêté par moi (par pid) quand la mémoire disponible est tombée à
3 Go : les 24 processus de trajectoires de l'autre agent (≈ 45 Go) tournaient en même temps. Depuis, chaque essai est gardé par un script
qui l'arrête sous 10 Go disponibles.

**Mesures Wikipédia (parts 1 à 4, 31 152 articles, seuil des groupes 20).** Nouveau code, 16 ouvriers : passe 1 73 s, passe 2 243 s, total
401 s (charge de 9 à 80 pendant la mesure : l'autre agent). Ancien code (commit 491a8eb, une tâche par part) : en cours.

## 5. Le lecteur V2 (passe B) — À FAIRE (attend la carte)

Profil sur le processeur, 5 parts de 2wiki-contextes (624 documents) : le réseau domine (`_transformer_encoder_layer_fwd` 10,7 s, `cumsum`
3,9 s, `linear` 3,1 s sur 24,5 s) ; la préparation Python (`paires_de_mentions` 0,43 s, `tableaux_du_lot` 0,56 s) est petite sur le
processeur. Le profil sur la carte est nécessaire pour savoir ce que la préparation pèse quand le réseau va 10 à 50 fois plus vite ; la
carte était pleine (15,6 Go occupés par l'entraînement de l'autre agent, règle : ≥ 6 Go libres avant de lancer).
Contrainte d'identité : les lots doivent rester les mêmes (même tri, mêmes paquets de 64), sinon le calcul en bf16 change les dernières
décimales et des confiances arrondies à 4 décimales changent.

## Point 15 de l'audit (ajouté par le coordinateur) — À FAIRE après les points 1 à 5

Mesures préparatoires sur la part 1 de Wikipédia (4 546 articles, 6 068 727 mots) : décompression gzip et décodage UTF-8 1,5 s ; découpage
des champs 3,1 s ; `_decoder` complet 19,9 s (3,3 µs par mot, surtout la construction des `Mot`, une dataclass gelée : 1,35 µs par `Mot()`,
0,74 µs par les descripteurs de champs) ; `groupes` 7,6 s.

## Ce qui reste

- Point 4 : la mesure avant / après sur Wikipédia (en cours), caler `COUT_OUVRIER_GO`, `cmp` sur 2wiki-tout, commit.
- Point 5 : profil et pipeline sur la carte dès qu'elle a ≥ 6 Go libres.
- Point 15 : préparation de l'ingestion (regex, index), empreinte par candidat, format binaire des parts (à côté des parts d'origine,
  jamais à leur place).
- Hors périmètre, relevé : `forme_du_titre` dans le banc (14 s sur 38 s sous profileur) ; consolidation, homonymes et précisions tournent sur
  un seul fil après la passe 2 (≈ 85 s pour 4 parts de Wikipédia).
- Estimation du temps de Wikipédia anglais (512 parts) après corrections.

## Commits

- 2c097aa — couverture : spaCy par lots et cache des lemmes sur le disque (point 1).
- 491a8eb — carriere : le verbe d'études testé avant la recherche du sujet (point 2).
- 7ff921d — passe_lecteur : le tour 2 ne relit que les documents où le lecteur peut changer les mots (point 3).
