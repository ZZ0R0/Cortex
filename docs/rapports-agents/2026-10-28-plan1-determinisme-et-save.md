# Plan 1 — trois défauts de déterminisme et de vitesse (28 octobre 2026)

Agent : déterminisme et `save` (plan 1 de `docs/PLAN-REFLEXION.md` : optimisation et déterminisme, exigences de l'utilisateur). Trois
défauts relevés par l'agent de l'écrivain (`2026-10-28-plan1-ecrivain-et-module.md` §2, §1, §3) : (1) l'ingestion séquentielle ne
redonne pas la base canonique ; (2) `save` est 5 à 20 % plus lent depuis D132 ; (3) le modèle d'interaction a rendu 399 / 400 au lieu de
400 / 400 une fois sur quatre. Fichier tenu au fil du travail.

## 0. Chiffres bruts

| défaut | état | résultat |
|---|---|---|
| 1. séquentiel ≠ canonique | **corrigé** (Cortex, ce rapport §1) | `--processus-ingestion 1` : `cmp` = `2wiki-contextes.rkyv` (264 165 208 octets), par lots nommés et un à un ; avant : 217 114 496 octets, 204 154 événements de moins ; 40 ouvriers : `cmp` = canonique ; test neuf ; pytest 588 passés, 6 sautés |
| 2. `save` plus lent depuis D132 | en cours | |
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

## 2. `save` depuis D132

En cours.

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

## Commits

Cortex : (à venir).
