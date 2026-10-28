# Plan 1 — trois défauts de déterminisme et de vitesse (28 octobre 2026)

Agent : déterminisme et `save` (plan 1 de `docs/PLAN-REFLEXION.md` : optimisation et déterminisme, exigences de l'utilisateur). Trois
défauts relevés par l'agent de l'écrivain (`2026-10-28-plan1-ecrivain-et-module.md` §2, §1, §3) : (1) l'ingestion séquentielle ne
redonne pas la base canonique ; (2) `save` est 5 à 20 % plus lent depuis D132 ; (3) le modèle d'interaction a rendu 399 / 400 au lieu de
400 / 400 une fois sur quatre. Fichier tenu au fil du travail.

## 0. Chiffres bruts

| défaut | état | résultat |
|---|---|---|
| 1. séquentiel ≠ canonique | **corrigé** (Cortex, ce rapport §1) | `--processus-ingestion 1` : `cmp` = `2wiki-contextes.rkyv` (264 165 208 octets), par lots nommés et un à un ; avant : 217 114 496 octets, 204 154 événements de moins ; 40 ouvriers : `cmp` = canonique ; test neuf ; pytest 588 passés, 6 sautés |
| 2. `save` plus lent depuis D132 | **fait** (takalaya `5c0eeda`, D136 ; module du `.venv` NON remplacé : commit à installer `5c0eeda`) | mêmes octets que D132 (2wiki-contextes et 2wiki-tout resauvées = les canoniques) ; machine calme : 2wiki-contextes 360–365 ms (avant D132 355–365, D132 445–459) ; 2wiki-tout 2,12–2,33 s (avant 2,05–2,71, D132 2,51–2,69) ; à charge 20 une base rechargée reste 10–20 % au-dessus d'avant D132 ; pic de `save` +211 Mo sur 2wiki-tout (D132 +66) ; 201 tests, clippy 0 ×2, Python 16/16, T12.4, MOY.2, T12.5 verts |
| 3. 399 / 400 du modèle | **cause trouvée, correction proposée** (fichier hors de mon périmètre) | la génération sur la carte est déterministe : 7 passages du dev entier (5 processus) identiques caractère pour caractère, 12 mesures de 400 questions identiques sur la génération ; l'écart est dans la relecture : `interface_verifier.lieux_non_atteints` itère un ensemble de chaînes (ordre fixé par `PYTHONHASHSEED`, tiré au hasard à chaque processus) ; dev entier, graines 0 et 1 : 13 lignes sur 12 576 diffèrent (`regles_v2`, `invention`), 0 sur la phrase, les requêtes, le flux |

## 1. L'ingestion séquentielle redonne la canonique

**Le défaut.** Deux chemins existaient dans `poc/ingestion/vers_takalaya.py` : à plusieurs processus, `ingerer_parallele` coupe les parts
en tâches (`_travail_operations`) qui posent dans le contexte de l'ouvrier (`_CONTEXTE_INGESTION`) la part en cours (`part_en_cours`) et le
texte brut du document (`texte_en_cours`) ; à un processus (`--processus-ingestion 1`), `main` appelait `ingerer`, qui lit les documents un
à un sans rien poser. Or deux règles lisent leurs prédictions dans le fichier de la part en cours : le lecteur appris par phrase
(`regles/lecteur_appris.py`) et le lecteur appris au niveau du paragraphe (`regles/lecteur_paragraphe.py`) ; sans part, elles n'écrivent
rien (« pas de part d'analyse en cours (ingestion séquentielle ?) : la règle n'écrit rien »). La correction de la parenthèse brute
(`lieux_par_la_parenthese_brute`, qui lit `texte_en_cours`) ne s'appliquait pas non plus. La passe 1 (les groupes nominaux) avait aussi
deux chemins (`compter_groupes` et `compter_groupes_parallele`), de même résultat.

**Mesuré avant la correction** (`--processus-ingestion 1 --sortie poc/data/takalaya/det-seq-avant.rkyv`, 3 min 06 s) :

| | séquentiel avant | canonique (40 ouvriers) |
|---|---|---|
| événements | 317 998 | 522 152 |
| événements distincts | 304 940 | 461 141 |
| liens | 1 058 262 | 1 309 523 |
| liens vers une date | 133 560 | 288 164 |
| notions (`notion_count`) | 388 842 | 412 077 |
| ids alloués | 731 003 | 911 004 |
| fichier | 217 114 496 octets | 264 165 208 octets |

**La correction : un seul chemin, quel que soit le nombre de processus.**
- `ingerer_parallele(…, processus=1)` ne délègue plus à `ingerer` : il calcule les MÊMES tâches (`taches_d_ingestion`, mêmes tranches,
  mêmes titres, même texte brut) dans le processus principal, l'une après l'autre (`_resultats_ici`, nouveau) ; le contexte d'un ouvrier
  est posé comme `_init_operations` le pose (groupes indexés, `lg_max`, ids fixes de l'écriture par lots nommés), puis
  `_travail_operations` pose la part et le texte brut ; à la fin, le contexte d'avant est remis. L'écriture est celle du parallèle (le fil
  écrivain de `write_batch` écrit une tâche pendant que le principal calcule la suivante). Rien n'est fixé sur un nœud NUMA à un processus.
- `compter_groupes_parallele(…, processus=1)` lit les parts dans le processus (`map` au lieu d'un bassin) ;
- `main` n'a plus de branche « séquentielle » : les deux passes passent toujours par `compter_groupes_parallele` et `ingerer_parallele`.
- `ingerer` reste (pour des documents qui ne viennent pas d'une part : les tests de phrases) ; son docstring dit ce qu'il ne pose pas.
- `regles/lecteur_paragraphe.py` : les seuils lus une fois par processus étaient gardés d'une source à l'autre (et après des prédictions
  forcées par un test) ; ils sont relus quand la part en cours change de dossier (`_ETAT["dossier_seuils"]`). Dans une ingestion, toutes
  les parts ont le même dossier : rien ne change ; dans un même processus qui ingère deux sources (un test), chacune a ses seuils.

**Vérifié** (sorties `poc/data/takalaya/det-*.rkyv`, supprimées à la fin) :
- séquentiel, lots nommés (le défaut) : `det-seq-apres.rkyv` **`cmp` = `2wiki-contextes.rkyv`** ; rapport égal au canonique hors durées,
  mémoire, `notions_internees` / `roles` (`None` en lots nommés), `ecriture` ; 4 min 14 s (passe 2 : 232 s, contre 13 s à 40 ouvriers) ;
- 40 ouvriers : `det-par40.rkyv` **`cmp` = canonique** (passe 2 : 13 s, 27 s en tout) ;
- séquentiel un à un (`CORTEX_ECRITURE=un_a_un`) : `det-seq-un.rkyv` **`cmp` = canonique** ;
- test neuf `test_ingestion_sequentielle_lit_le_lecteur_du_paragraphe` (`poc/tests/test_ingestion.py`) : deux parts, un fichier de
  prédictions du lecteur au paragraphe par part (`lecteur_paragraphe/partNNNN.jsonl.gz`, `seuils.json`) ; à 1 et à 2 processus, les faits
  du lecteur (« direct{agent: giuseppe vari, patient: il ladro di bagdad} ») sont écrits, rapports égaux, fichiers identiques ; le témoin
  `ingerer` sur les mêmes documents n'écrit pas « giuseppe vari » (ce que faisait le séquentiel d'avant) ;
- `test_ingestion.py` 17 / 17, tests des lecteurs 37 / 37 ; pytest entier (`cd poc && ../.venv/bin/python -m pytest tests -q`) :
  **588 passés, 6 sautés** (587 avant + le test neuf ; 23 min 44 s, machine chargée à 200–300 par les tests de l'agent du pilote).

## 2. `save` depuis D132 (takalaya D136)

**Ce que coûtait D132, mesuré.** D132 écrit chaque table de hachage dans l'ordre (empreinte, clé) : avant d'écrire une table, `save`
recueille ses entrées, calcule l'empreinte de chaque clé et trie (rayon, au-delà de 100 000 entrées), dans le fil de la sérialisation.
Une sonde (temporaire, retirée) sur 2wiki-contextes chargée, table par table : `by_string` (356 973 chaînes) 23 à 85 ms pour recueillir
et hacher + 23 à 105 ms de tri ; `of_notion` (412 116), `skeletons` (498 887), `provenance` (461 141) : 4 à 33 ms + 26 à 74 ms chacune ;
sur 2wiki-tout, une table de 1,6 à 2,7 millions d'entrées : 145 à 210 ms. Deux constats de plus : (a) l'écriture dans le fichier (un
`BufWriter` de 1 Mio dans le fil de la sérialisation) coûtait ~90 ms sur 205 Mo (`save` 435 ms contre 345 ms pour la sérialisation seule
en mémoire) ; (b) sous forte charge (300 à 550, les tests de l'agent du pilote), le tri parallèle attend ses fils : D132 2 à 3 fois plus
lent que le `save` d'avant (base à moyeux construite : 1 010–1 549 ms contre 479–648 ms).

**Ce qui a été essayé** (base à moyeux, binaires de banc en alternance ; détail dans les journaux de la session) :

| variante | ce qu'elle change | verdict |
|---|---|---|
| écrivain à fil | `FileWriter` : tampons de 4 Mio écrits par un fil à part | gardé : base construite 435 → 326–350 ms, rechargée 353 → 235–259 ms (machine calme) |
| empreintes parallèles (rayon) | le calcul des empreintes sur plusieurs fils | rejeté : +15 à +20 ms (le réveil des fils coûte plus que le calcul) |
| tri par base LSD (11 bits, 6 passages) | sans rayon | rejeté : plus lent que le tri parallèle |
| copie des entrées rangée par case | des références plus proches pour rkyv | rejeté : 10 % sur l'écriture d'une table, 280 ms de préparation |
| 16 tampons en vol au lieu de 2 | | sans effet mesurable |
| **tri par seaux, un fil** | 2^b seaux par les bits du haut de l'empreinte, puis chaque seau trié | gardé : 15–47 ms par table contre 26–105 ms (machine chargée) |
| **plan de préparation** | un second fil trie les grandes tables d'avance, dans l'ordre d'écriture | gardé : sur 2wiki-contextes la dernière attente disparaît ; sur 2wiki-tout il reste 86–127 ms d'attente sur `by_string` |
| empreintes sur 4 fils pour les tables de plus de 524 288 entrées | | rejeté : dans le bruit (2wiki-tout) |

**Ce qui est codé (takalaya `5c0eeda`, D136 ; `D135` était pris entre-temps par un autre chantier).** `src/file_writer.rs` (neuf) ;
`src/sorted.rs` : `bucket_sort`, le plan (`Plan`, `Job`, `entries_of`), rayon retiré de la sauvegarde ; `Symbols::sorted_jobs`,
`Memory::sorted_jobs` ; `Takalaya::save` lance les deux fils (`std::thread::scope`). Le format et les octets ne changent pas : la base à
moyeux a la même empreinte (`9e5ecc4f801a710b`) avec D132 et D136 ; 2wiki-contextes et 2wiki-tout chargées puis resauvées par D136 donnent
les fichiers canoniques (sha256 `77cdb015…`, `388178bf…`, ceux des canoniques installées).

**Mesures finales** (minimums ; trois modules en alternance, chaque passage dans un processus neuf : avant D132 = takalaya `5a54164`,
D132 = `51bc74f`, D136 ; base à moyeux par le banc MOY.5, bases réelles par le pont Python vers `/dev/shm` ; charge de la machine en
colonne) :

| base | charge | avant D132 | D132 | D136 |
|---|---|---|---|---|
| à moyeux, construite (204,9 Mo) | 19–22 | 442–483 ms | 483–526 ms | 426–453 ms |
| à moyeux, rechargée | 19–22 | 296–312 ms | 404–449 ms | 355–403 ms |
| 2wiki-contextes chargée (264 Mo) | 2–3 | 355–365 ms | 445–459 ms | 360–365 ms |
| 2wiki-contextes chargée | 19–20 | 482–512 ms | 600–679 ms | 551–606 ms |
| 2wiki-tout chargée (1,39 Go) | 4–18 | 2,05–2,71 s | 2,51–2,69 s | 2,12–2,33 s |

**Ce que ça veut dire.** Machine calme, D136 a la vitesse d'avant D132 sur 2wiki-contextes et l'approche sur 2wiki-tout (la première
table, `by_string`, est encore attendue) ; une base construite (le cas de l'ingestion) est plus rapide qu'avant D132. À charge 20, une base
rechargée reste 10 à 20 % plus lente qu'avant D132 (les deux fils de D136 partagent la machine avec les autres processus), mais 5 à 15 %
plus rapide que D132. **Le prix : la mémoire.** Pic de `save` au-delà de la base (`VmHWM` remis à zéro avant le second `save`) :
2wiki-tout +1 Mo avant D132, +66 Mo D132, **+211 Mo D136** ; 2wiki-contextes +2 → +47 Mo (jusqu'à quatre ordres de 24 octets par entrée
en vie : deux préparés d'avance, celui qu'on écrit, celui qu'on trie avec son tableau de seaux). Réglable par `AHEAD_MAX` (2) dans
`sorted.rs`, non mesuré à 1.

**Tests** (dans l'arbre `takalaya-save`, `CARGO_TARGET_DIR` et `TMPDIR` à moi, rebasé sur `origin/main` avant la poussée) : `cargo test`
201 passés, 0 échec, 20 ignorés ; `cargo clippy --all-targets` 0 avec et sans `--features python` ; `tests/python/test_takalaya.py` 16/16 ;
T12.4 vert ; MOY.2 (200 000 événements : trois fichiers identiques, 70 489 536 octets) ; T12.5 sur 2wiki-contextes (resauvée identique à
l'original) et `cortex-poc.rkyv` (rechargée et resauvée identique) ; neufs : FW.1 (les octets du `FileWriter` en tampons de 1, 7, 4 096
octets et de 4 Mio = ceux de `rkyv::to_bytes`), FW.2 (`/dev/full` → `Err(Io)`), SO.1 (tri par seaux = tri par comparaison, 100 000
entrées, empreintes uniformes puis 64 valeurs), MOY.5 (ignoré : le temps de `save` sur la base à moyeux).

**Le module du `.venv` n'est pas remplacé** (consigne) : **commit à installer : takalaya `5c0eeda`** (`--profile dist --features
python`). Le format ne change pas : aucune base à reconstruire ; une base resauvée garde ses octets.

## 3. Le modèle d'interaction : 399 / 400

**Ce qu'on cherchait.** Après l'échange du module de 10 h 21, un passage de `interaction_mesurer.py modele --limite 400` sur quatre a
rendu 399 lignes identiques au témoin au lieu de 400 (comparaison de tous les champs), le fichier effacé avant lecture. Trois causes
possibles côté carte : l'ordre des places, des noyaux non déterministes (bf16, graphes CUDA, `scaled_dot_product_attention`), la
composition des lots.

**Mesures** (script de la session `repetitions.py` : charge `interaction.pt`, l'exécuteur sur `2wiki-contextes.rkyv` par l'archive, et
appelle `Interacteur.repondre` — la génération seule — ou `mesurer_modele` — génération, jugement, relecture — ; sorties dans le dossier
de la session, rien dans `poc/data/mesures/`) :

| série | ce qui est comparé | résultat |
|---|---|---|
| 1 processus, 3 passages du dev entier (12 576 questions) | phrase, requêtes et résultats, texte entier du flux | 3 fichiers identiques (même md5) |
| 4 processus de plus, 1 passage chacun | idem | identiques aux 3 premiers : **7 / 7** |
| 6 processus × 2 passages de la mesure entière, 400 questions | toutes les colonnes de `mesurer_modele` | 10 fichiers identiques ; **le processus 2 diffère** (ses deux passages entre eux : identiques), ligne 7, colonnes `regles_v2` et `invention` seulement |
| dev entier, mesure entière, `PYTHONHASHSEED=0` puis `1` | toutes les colonnes | 0 ligne de génération différente ; **13 lignes sur 12 576** diffèrent, toutes par `regles_v2` / `invention` (« lieu non donné : … ») |

Donc la génération sur la carte est déterministe d'une exécution à l'autre (places, lots, graphes CUDA, bf16 compris) ; rien à changer dans
`poc/intellect/interaction_modele.py`, pas de mode déterministe à payer. (Durées sur la machine chargée par les tests de l'agent du
pilote : 97 à 140 s par passage du dev entier, au lieu des 39 s mesurés machine libre ; non comparables.)

**La cause.** La ligne 7 : question sur North Marion High School (Oregon) et Seoul High School ; faits lus (North Marion High School
(Oregon), country, United States), (Seoul High School, country, South Korea) ; phrase « No: North Marion High School (Oregon) is in the
United States and Seoul High School is in South Korea. ». La règle « lieu non donné » (`poc/intellect/interface_verifier.py`,
`lieux_non_atteints`) cherche, pour chaque lieu écrit après « in / of / on / at », le dernier sujet nommé avant la préposition. Les
sujets sont un ENSEMBLE de chaînes (`sujets = {s for s, r, o in connus …}`), et chaque sujet a plusieurs formes cherchées dans la phrase :
son nom entier et ses mots (« seoul high school », « seoul », « high », « school » ; « north marion high school oregon », « north »,
« marion », « high », « school », « oregon »). Avant « in South Korea », trois mentions finissent au même caractère (après « School ») :
« seoul high school » et deux fois « school », l'une pour chaque sujet. `s = next(x[2] for x in avant if x[1] == fin)` prend la PREMIÈRE
de la liste `mentions`, dont l'ordre suit l'itération de l'ensemble `sujets` ; l'ordre d'itération d'un ensemble de chaînes dépend de
l'empreinte des chaînes, que Python tire au hasard à chaque processus (`PYTHONHASHSEED`). Reproduit sur cette seule ligne, graines 0 à
9 : graines 0, 2, 3, 4, 5 → rien ; graines 1, 6, 7, 8, 9 → « South Korea (North Marion High School (Oregon)) ».

**La correction proposée** (non faite : `interface_verifier.py` n'est pas dans mon périmètre — à décider par le propriétaire de la
relecture) : deux lignes de `lieux_non_atteints` :

```python
    for s in sorted(sujets):                                                     # au lieu de : for s in sujets:
    …
            s = min((x for x in avant if x[1] == fin), key=lambda x: (x[0], x[2]))[2]   # au lieu de : next(x[2] for x in avant if x[1] == fin)
```

c'est-à-dire : à égalité de fin, la mention la plus longue (celle qui commence le plus tôt : « seoul high school » plutôt que « school »),
puis le nom. **Mesuré** (sans toucher au fichier : la fonction recompilée dans un script de la session, `lieux_corrige.py`, sur les
12 576 phrases et faits du dev) : graines 0 à 4, la version actuelle rend 5 empreintes différentes et signale 23 à 28 phrases ; la
version corrigée rend la même empreinte aux 5 graines et signale 6 phrases. Les phrases qui ne sont plus signalées sont des phrases
justes où le mauvais sujet avait été pris (« No: Russell High School is in Canada and Westside Christian High School is in the United
States. » → « Canada (Westside Christian High School) ») ; des 6 qui restent, 4 viennent de « The United States » écrit avec une
majuscule (un autre défaut, déterministe). Les autres boucles sur des ensembles de `interface_verifier.py` (lignes 882, 891, 1009) n'ont
fait diverger aucune ligne du dev entre les graines 0 et 1.

**Autre voie, sans toucher au code** : `PYTHONHASHSEED=0` dans l'environnement des mesures (par exemple `poc/lancer.sh`) fixe l'ordre ;
mais elle change les sorties de la relecture actuelle pour les processus qui tiraient une autre graine (c'est un choix de graine, pas une
correction), et elle ne vaut que pour les mesures lancées par ce chemin. Non faite.

## 4. Ce qui reste

- **La relecture non déterministe** (§3) : la correction de `interface_verifier.lieux_non_atteints` (deux lignes, mesurée) est à décider
  par le propriétaire de la relecture ; elle change le compte des « lieu non donné » du dev (23–28 → 6 phrases signalées).
- **`save` à charge 20** : une base rechargée reste 10 à 20 % au-dessus d'avant D132 ; sur 2wiki-tout la première table (`by_string`)
  est attendue 86–127 ms ; le pic de mémoire de `save` passe à +211 Mo sur 2wiki-tout. Pistes non faites : réutiliser l'ordre d'une table
  rechargée et pas modifiée depuis (un drapeau par table) ; préparer `by_string` sur deux fils.
- **Installer le module `5c0eeda` dans le `.venv`** (un autre agent, au point convenu).
- Les sorties de mes essais sont supprimées (`poc/data/takalaya/det-*.rkyv`, les fichiers de `/dev/shm`, les arbres `takalaya-save*`, la
  branche `save`) ; les journaux et les scripts des mesures sont dans le dossier de la session (`scratchpad/det/`).

## Commits

takalaya : `5c0eeda` (D136, poussé sur `main`).

Cortex : `86fd196` (le séquentiel = la canonique), `d12d85f` (rapport, défaut 3), et le commit de ce rapport final.
