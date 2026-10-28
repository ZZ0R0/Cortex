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
| 3. 399 / 400 du modèle | en cours | |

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

En cours.

## Commits

Cortex : (à venir).
