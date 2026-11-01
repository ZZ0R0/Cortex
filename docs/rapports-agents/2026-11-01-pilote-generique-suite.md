# Le pilote de 2Wiki sans la table, suite (1er novembre 2026) — rapport de l'agent

Suite de `docs/rapports-agents/2026-10-28-plan4-pilote-sorties-generiques.md` (plans 2 et 4 de `docs/PLAN-REFLEXION.md` ; conception et
mesures en §16.7 et suivants). Code : `poc/pilote/sorties.py`, `etat.py`, `demonstrations.py`, `mesurer.py` ; tests
`poc/tests/test_pilote_sorties.py`. Fichier tenu au fil du travail.

Rappel de ce dont on parle. Le **pilote** est le petit réseau (≈ 2 M de paramètres) qui répond aux questions de 2Wiki en DÉSIGNANT des
actions sur takalaya (résoudre un morceau de la question, suivre une sortie d'un nœud, comparer deux nœuds, répondre, refuser), puis écrit
la phrase en recopiant des noms de nœuds. **La table** est la liste figée de 28 relations de 2Wiki (`director`, `mother`…) que le pilote
v2 (`pilote-calques-1m.pt`) suivait ; chacune cache des règles écrites à la main (par exemple : le nœud étendu à toutes ses graphies). **Les
sorties génériques** sont ce que la base a vraiment pour un nœud : ses rôles de lien (`naissance`, `alias`…) et chaque couple (verbe, rôle)
d'un composé où il tient un rôle (`direct/patient/agent` : le film est le patient d'un `direct`, la valeur est l'agent, le réalisateur).
Le pilote sans table (`pilote-generique-1m.pt`) n'a que ces sorties. Il apprend en imitant **la politique écrite** (le programme
`intellect/interaction_trajectoires.py`) dont chaque `follow` de la table est **converti** en sorties génériques.

## Chiffres bruts

État : **fini** (1er novembre 2026). Modèle retenu : `poc/data/modeles/pilote-generique-politique-1m.pt` (le pilote sans table entraîné
sur la politique qui décide sur les comptes génériques, v2) ; gardés : `pilote-generique-1m.pt` (28 octobre), `pilote-generique-politique-
1m.v1.pt` (v1, moins bon, §2).

Mêmes jeux, même juge, monde B ; refus « justifiés » au sens de l'oracle de la table (les chiffres se comparent d'une colonne à l'autre) :

| mesure | v2, avec la table | sans table (28 oct.) | sans table, politique générique v1 | **sans table, politique générique v2** |
|---|---|---|---|---|
| dev de 2Wiki (12 576) : exact | 8 493 (67,5 %) | 8 367 (66,5 %) | 8 302 (66,0 %) | **8 402 (66,8 %)** |
| plafond de l'imitation (sa politique rejouée en actions pointées) | 8 521 (67,8 %) | 8 411 (66,9 %) | 8 502 (67,6 %) | 8 502 (67,6 %) |
| exact sur chemin (8 635) / précision quand il répond | 97,6 % / 89,1 % | 95,5 % / 88,2 % | 94,8 % / 89,8 % | 95,8 % / 88,0 % |
| refus justifiés / injustifiés | 2 941 / 108 | 2 768 / 324 | 2 865 / 465 | 2 735 / **295** |
| `dev.sachable` (8 947) exact | 8 033 (89,8 %) | 7 910 (88,4 %) | 7 861 | 7 941 (88,8 %) |
| mots hors des faits / défauts d'écriture (relus avec les noms de la table) | 0,11 % / 15,71 % | 0,16 % / 16,12 % | 0,12 % / 18,25 % | 0,13 % / 16,09 % |
| éditabilité (100 faits changés) | 99 / 100 | 100 / 100 | 100 / 100 | 99 / 100 (le 100e suit aussi la base, §2.5) |
| dialogues (4 740), second tour : exact / sur chemin / refus injustifiés | 2 481 (52,3 %) / 97,6 % / 8 | 2 389 (50,4 %) / 93,0 % / 149 | 2 330 / 90,9 % / 255 | 2 389 (50,4 %) / 93,0 % / 165 |
| dialogues relus avec les noms de la table : fait relu absent / défauts | 1,81 % / 31,50 % | **3,08 % / 31,84 %** (avant : 54,09 / 37,59) | 2,05 % / 35,89 % | 2,91 % / 32,93 % |
| 500 conversations : tour final / relu / provenance citée juste | 491 / 500 / 500 | 492 / 500 / 500 | 490 / 500 / 500 | 491 / 500 / 500 |
| code : deux calques / à un calque | 100 / 100 · 716 / 719 | 100 / 100 · 716 / 719 | 100 / 100 · 717 / 719 | 100 / 100 · 717 / 719 |
| 100 fiches de provenance lues (graine 5) | 100 justes | **100 justes** | — | **100 justes** |
| actions mal formées | 0 | 0 | 0 | 0 |

Les étapes, sur le dev :

| mesure | sans table (28 oct.) | + alias entrants (pas 1) | + politique générique (pas 2) |
|---|---|---|---|
| pas `follow` non vides de la politique exprimés en sorties génériques | 99,27 % (204 non exprimables) | 99,66 % (94) | 100 % |
| démonstrations du dev converties (la table : 12 508) | 12 304 | 12 414 | 12 508 (v1) ; 12 445 (v2) |
| plafond de l'imitation, exact | 8 411 (66,9 %) | 8 478 (67,4 %) | 8 502 (67,6 %) |

**Lecture.** La cible (revenir à 67,5 % sans la table) n'est pas atteinte : 66,8 %, 91 questions sous la table, 100 sous son propre plafond
(67,6 %). Le plafond, lui, est revenu à 0,2 point de celui de la table : ce qui manque est l'imitation par le réseau (refus injustifiés 295
contre 108), pas les sorties ni la politique.

## 1. Pas 1 — les alias entrants comme sorties (fait)

**Le cas.** « Who is Judith Of Poland's paternal grandfather? » : la politique suit le père de Judith, « bolesław iii wrymouth duke of
poland » (#98935), puis son père. La base n'écrit ce père que sous une autre graphie, « bolesław iii wrymouth » : `bolesław iii wrymouth
→parent/enfant/pere→ boleslaw`. La table y arrivait parce qu'elle étend en cachette chaque nœud à toutes ses graphies (`Banc.etendre` : les
nœuds reliés par `alias` dans les deux sens, et l'englobant `dans`). Sans la table, le pilote ne voit que les sorties du nœud.

Deux défauts empêchaient d'y arriver par les sorties :
1. **L'alias entrant n'était pas une sortie.** Un lien `A →alias→ B` est un lien de A ; B ne le voit pas. Exemple de la base des tests :
   « poland →alias→ polish » ; « polish » n'avait aucune sortie vers « poland ».
2. **Les valeurs d'une sortie de graphie étaient regroupées.** Suivre une sortie regroupe les graphies d'une même valeur (« Xi'an, Shaanxi
   (1) ; Xi'an (1) » → une valeur), ce qui est voulu pour un lieu ou une personne. Mais les valeurs de `alias` sont TOUTES des graphies du
   nœud : #98935 a trois alias, « bolesław iii wrymouth duke poland » (2), « bolesław iii wrymouth » (2), « bolesław iii wrymouth duke »
   (2) ; regroupés, `follow alias` ne rendait que le premier (au compte 6), et le père, écrit sous le deuxième, restait hors d'atteinte.

**Ce qui a changé** (`pilote/sorties.py`) :
- une sortie **`alias←`** : les nœuds qui pointent vers le nœud par `alias`, lus dans les 200 premières sources du nœud (`SOURCES_MAX`, la
  borne de `couverture.gratuits`), chacun avec le compte du lien ; présentée au réseau en deux noms, « alias » et « entrant » (le réseau
  lit un nom comme la moyenne de ses jetons : « alias entrant » en un seul nom serait proche de « alias ») ; le nœud atteint porte en
  second nom « alias entrant » ;
- `alias←` est une graphie (`GRAPHIES`), placée en dernier : la conversion l'essaie après `alias`, `generalise`, `precise`, `dans`, donc
  les conversions qui passaient déjà par une autre graphie ne changent pas ;
- les sorties de graphie (`alias`, `alias←`, `generalise`, `precise`, `dans`) ne sont plus regroupées : chaque graphie est une valeur.
- Le nombre de sorties présentées reste borné à 48 (`alias←` en est une, rangée par son compte comme les autres).

**Mesure** (conversion du dev, `data/jeux/pilote/generique-entrants/dev.resume.json`) : des 27 903 pas `follow` non vides de la politique,
27 330 sont exprimés en une sortie, 485 en deux (alias 151, generalise 160, precise 132, alias← 39, dans 3), 94 ne le sont pas : **99,66 %**
(avant 99,27 %). Les 94 restants, par raison : la table additionne plusieurs sorties ou graphies 39 (avant 85), sortie au-delà des 48
présentées 33 (34), valeur dans une sortie mais pas en tête 14 (14), graphie que le nœud n'a pas en sortie (deux pas de graphie) 8 (71).
Démonstrations du dev : **12 414** (avant 12 304 ; la table 12 508) : +110, dont 39 par `alias←` et le reste par les graphies non regroupées.
Plafond de l'imitation (la politique rejouée en actions pointées, phrase rendue depuis les pointeurs, même juge, monde B) : **8 478 exactes
(67,4 %)** contre 8 411 (66,9 %) avant et 8 521 (67,8 %) avec la table ; refus 2 972, tous justifiés.

Test : `test_l_alias_entrant_est_une_sortie` (« polish » a la sortie `alias←` vers « poland » ; « united states » a trois alias non
regroupés ; deux noms « alias » / « entrant »).

## 2. Pas 2 — la politique écrite sur les comptes génériques (fait)

**De quoi on parle.** La politique écrite (`intellect/interaction_trajectoires.py`) refuse quand deux valeurs sont au même compte en tête du
résultat d'un `follow` (« I don't know », PLAN-INTELLECT §8.5.7 ; monde B : à égalité, seule une valeur de la nature attendue départage).
Elle décidait sur les comptes de la TABLE, qui additionne plusieurs sorties et plusieurs graphies. Le pilote voit les comptes de la seule
sortie qu'il suit. Deux cas réels du dev :
- « What is the place of birth of the performer of song Down Ass Bitch? » : `follow #35838 place of birth` (Ja Rule). La table rend
  « Hollis, Queens (3) ; Queens, New York (2) » : la politique répondait Hollis. La sortie `lieu_naissance` rend « Hollis, Queens (2) ;
  Queens, New York (2) » : le pilote voit une égalité, et devait pourtant imiter une réponse.
- « Which school was established first, Whitehorse Manor Junior School or Sabawoon Rehabilitation Centre? » : la table rend « April 2011
  (1) ; September 2014 (1) » (égalité : la politique refusait) ; la sortie suivie rend « April 2011 (1) » seule : le pilote voit une
  valeur, et devait imiter un refus.

**Ce qui a changé.**
- `sorties.chemin_de_la_valeur` : la recherche du chemin de sorties qui met en tête la valeur de la table (une sortie de la carte, les
  strictes d'abord ; sinon une graphie puis une sortie). C'est la recherche que faisait la conversion (`demonstrations.follows_generiques`,
  qui l'appelle maintenant : démonstrations du dev identiques octet pour octet avant / après) ; la politique l'appelle aussi, donc elles
  prennent le même chemin.
- `sorties.ExecuteurPolitique` : l'exécuteur de la politique où `follow #n <relation de la table>` rend les valeurs de cette sortie avec
  SES comptes. La politique est la même fonction, importée, pas modifiée ; elle prend donc ses décisions (égalité stricte → refus, départage
  par la nature seulement) sur ce que le pilote verra. Si aucune sortie ne met la valeur de la table en tête : le premier chemin de la carte
  qui rend une valeur (« repli », 31 `follow` du dev), sinon « none » (63) : la relation manque à ce candidat.
- `pilote/politique_generique.py` : lance `interaction_trajectoires` (mêmes options) avec cet exécuteur ; `data/jeux/pilote/
  generique-politique/fabriquer.sh` : les six jeux de trajectoires puis les cinq conversions.

**La politique sur le dev** (`data/jeux/pilote/generique-politique/dev.oracle.resume.json`, monde B) — issue de chaque trajectoire, à côté
de la politique de la table (`data/jeux/interaction/dev.oracle.mondeB`) :

| issue | table | comptes génériques |
|---|---|---|
| juste | 8 635 | 8 616 |
| manque (refus : un fait absent) | 2 195 | 2 266 |
| égalité (refus : deux valeurs au même compte) | 797 | 764 |
| faux | 881 | 862 |
| hors politique | 68 | 68 |

Des 27 919 `follow` non vides : 27 336 en une sortie, 489 en deux, 31 en repli, 63 « none » ; égalité en tête de la table seule 89,
des sorties seules 54. Questions dont l'issue change : 190 (égalité → juste 29, égalité → faux 30, égalité → manque 17, juste → manque 43,
faux → manque 40, faux → égalité 17, juste → égalité 11…).

**Le plafond de l'imitation** (la politique rejouée en actions pointées, même juge, monde B) : démonstrations du dev **12 508** (toutes ;
chaque `follow` exprimé, 100 %), exact **8 502 (67,6 %)** (table 8 521, 67,8 %), exact sur chemin 97,7 %, précision 89,0 %, refus 3 021
dont 102 « injustifiés » au sens de l'oracle de la table (la table avait une réponse, la sortie seule a une égalité ou rien).

**Les démonstrations régénérées** (`data/jeux/pilote/generique-politique/`, `fabriquer.sh` ; trajectoires 10 min, conversions 14 min sur la
machine partagée), à côté de celles du 28 octobre (politique de la table convertie) :

| jeu | trajectoires de la politique : juste / manque / égalité / faux | démonstrations converties, avant → après | `follow` exprimés |
|---|---|---|---|
| dev (12 576) | table 8 635 / 2 195 / 797 / 881 → 8 616 / 2 266 / 764 / 862 | 12 304 → **12 508** | 99,27 → 100 % |
| conversations du dev (500 × 20 tours) | tour final 492 / 3 / 2 / 3 (inchangé) | 9 851 → **9 972** tours | 99,18 → 100 % |
| train (167 454) | 127 173 / 18 766 / 8 176 / 12 963 → 126 846 / 20 308 / 7 161 / 12 763 | 162 246 → **167 073** | 98,71 → 99,999 % |
| conversations du train (6 000) | inchangé | 117 381 → **119 848** tours | 98,65 → 99,999 % |
| dialogues du train (80 000 premiers) | — | 67 856 → **69 110** tours | 98,10 → 100 % |

Les `follow` du train (`train.politique.json`) : 367 375 en une sortie, 6 598 en deux, 608 en repli, 1 692 « none » (la table trouvait une
valeur par des graphies que deux sorties n'atteignent pas) ; égalité en tête de la table seule 1 426, des sorties seules 544. Plus aucune
démonstration n'a une décision prise sur d'autres comptes que ceux de la sortie suivie (« égalité en tête différente de la table » : 809
au train avant, 0 après).

**Un défaut de l'encodeur trouvé en route** (corrigé, commit `d5e5264`) : l'élément d'historique d'un `recall` porte en trait `parent`
l'indice du fait relu + 1, dans une table de 66 entrées (`SLOTS_MAX + 2`) faite pour des slots. Deux tours de conversation du train
relisent le fait n° 65 (une conversation a jusqu'à 73 faits) : l'entraînement s'arrêtait au premier lot sur « index out of bounds » (carte).
Le trait est maintenant borné à la table (`modele.Encodeur.sequence`) ; aucune démonstration d'avant n'est changée (l'indice le plus haut y
était 64).

### 2.4 Le premier réentraînement (v1) et sa cause

**Le premier réentraînement (v1, `pilote-generique-politique-1m.v1.pt`)** : la même recette (taille 1m, 8 époques, `--sans-table`, code × 6,
part de carte 0,25), 375 940 démonstrations, meilleure validation 0,00618 (époque 6). Il fait MOINS bien que le pilote sans table d'avant :

| dev (12 576, monde B) | table | sans table (28 oct.) | **v1 sur la politique générique** |
|---|---|---|---|
| exact | 8 493 (67,5 %) | 8 367 (66,5 %) | 8 302 (66,0 %) |
| exact sur chemin / précision | 97,6 % / 89,1 % | 95,5 % / 88,2 % | 94,8 % / 89,8 % |
| refus justifiés / injustifiés (oracle de la table) | 2 941 / 108 | 2 768 / 324 | 2 865 / 465 |

Il est à 200 questions de son plafond (8 502), le pilote d'avant à 44 du sien. Lu sur les réponses : des 225 questions où sa politique
répond juste et où il refuse, 102 refusent juste après `parent/enfant/pere` (l'ancien : 36), 45 après `conjoint/epoux/epoux`, 25 après
`parent/enfant/mere` ; la politique y suivait une graphie du nœud atteint. Exemple réel : « Where was the mother of Francis Ii Of France
born? » — la politique : `parent/enfant/mere` → Catherine de' Medici, `precise`, `lieu_naissance` ; le pilote v1 : `parent/enfant/mere`,
puis « I don't know where Catherine de' Medici was born ». La cause retenue : la politique générique enseigne environ 1 700 refus (train :
1 692 `follow` « none » où la table avait une valeur) précisément sur des nœuds riches en graphies — la table y trouvait la valeur en étendant
le nœud à toutes ses graphies, les sorties en deux pas non. Ces refus se prennent dans des états que le pilote ne distingue pas de ceux où
suivre une graphie réussit : il a appris à moins suivre les graphies. Avant, ces trajectoires n'étaient pas converties (non exprimables).

**La v2** : ces trajectoires sont écartées de la conversion (`demonstrations.la_table_a_une_valeur` : un « none » de la politique générique
qui est une valeur pour la table) ; trajectoires inchangées. Écartées : dev 63 (12 445 démonstrations), conversations du dev 43 tours
(9 929), train 1 650 (165 423), conversations du train 842 tours (119 006), dialogues 489 (68 621). Plafond du dev inchangé (8 502, 67,6 %,
les 63 écartées ne comptaient pas d'exactes). Réentraînée avec la même recette ; un premier essai a manqué de mémoire de carte à l'époque
4 (part de 0,25 = 3,89 Go, un lot plus gros que les autres) : relancé avec `--accumulation 2` (même lot effectif de 128, gradients
additionnés sur deux moitiés ; pic 1,8 Go) ; meilleure validation 0,00659 à l'époque 7.

### 2.5 Les mesures de la v2 (fait)

Le tableau est en tête. Ce qu'il dit, mesure par mesure :
- **dev** : 8 402 exactes (66,8 %), +35 sur le pilote sans table du 28 octobre, −91 sur la table. Refus injustifiés 295 (324 avant, 108
  avec la table). Les refus du pilote comparés aux deux politiques : 221 refus là où la table ET la politique générique répondent (le pilote
  d'avant : 250), 74 là où la table répond et la politique générique refuse (74), 12 là où la table refuse et la politique générique répond
  (20). Les 221 premiers sont des erreurs du réseau ; les 74 sont des refus que la politique générique enseigne (égalité dans la sortie
  suivie, ou aucune sortie), comptés injustifiés par l'oracle de la table.
- **éditabilité** : 99 / 100 « suit », 1 « autre ». Le cas « autre » vient de la mesure, pas du pilote : les 100 modifications sont faites
  dans la même copie de la base ; la n° 28 change la mère de Philipp Albrecht, Duke of Württemberg (Margarete Sophie → Taddea Visconti of
  Milan) ; la question n° 22 (« When is Philipp Albrecht, Duke Of Württemberg's mother's birthday? », la date de naissance de Margarete
  Sophie changée) est reposée APRÈS : le pilote suit `parent/enfant/mere` → Taddea Visconti, `generalise`, `naissance` → 1351. Il suit la
  base telle qu'elle est.
- **dialogues** : second tour 2 389 (50,4 %, identique au pilote d'avant ; la table 2 481), refus injustifiés 165 (149) ; relus avec les noms
  de la table : fait relu absent 2,91 %, défauts 32,93 %.
- **conversations** : tour final 491 / 500, relu dans le calque 500 / 500, provenance citée juste 500 / 500 ; affirmations 1 000 / 1 000,
  corrections 112 / 112.
- **code** : deux calques 100 / 100 ; un calque 717 / 719 (dev 546 / 547, test 271 / 272).

## 3. Pas 3 — la relecture des dialogues avec les noms de la table (fait)

`mesurer.py relire-dialogues --nom <nom>` : les faits lus des deux tours renommés par la relation de la table que leur sortie porte
(`relation_de_la_table` : `parent/enfant/mere` → mother), la relecture refaite, le second tour résumé à nouveau ; l'exactitude ne change
pas. Exemple : la phrase « Xawery Żuławski's mother is Małgorzata Braunek. » sur le fait lu « Xawery Żuławski | parent/enfant/mere |
Małgorzata Braunek » était comptée « fait relu absent des faits » et « relation répétée : mother ».

| dialogues du dev (4 740), second tour | v2, avec la table | sans table, relu avec les noms des sorties (artefact) | **sans table, relu avec les noms de la table** |
|---|---|---|---|
| exact | 2 481 (52,3 %) | 2 389 (50,4 %) | 2 389 (50,4 %) |
| fait relu absent des faits | 1,81 % | 54,09 % | **3,08 %** |
| invention | 2,22 % | 54,37 % | **3,54 %** |
| défauts d'écriture | 31,50 % | 37,59 % | **31,84 %** |
| mots hors des faits | 0,11 % | 0,17 % | 0,17 % |

Les défauts d'écriture des dialogues sont surtout « sujet non nommé » (1 427 phrases dans les deux modèles : la phrase du second tour
commence par le nom recopié du tour 1, que le juge ne retrouve pas dans la question du second tour), puis « nom coupé » (85 ; table 89).

## 4. Pas 4 — les 100 fiches de provenance (fait pour `pilote-generique-1m.pt` et pour la v2)

Le test de fin (c) du plan 2 : 100 réponses tirées (graine 5, même découpe que `pilote-calques-1m` : 30 tours finals de conversation,
20 autres tours de conversation, 25 seconds tours de dialogue, 25 questions de code à deux calques), chaque fiche jugée « la valeur de la
phrase vient-elle d'une ligne lue, de la bonne source, au bon tour ? ». Fichier : `poc/mesures/pilote-generique-1m.provenance.jugements.tsv`.

**Provenance juste : 100 / 100** (la table : 100 / 100). Comment : `poc/mesures/juger_provenance_pilote.py` vérifie mécaniquement le tour
cité (finals), le fait relu du tour précédent (dialogues) et le verdict lu par `facts` pour chaque test (code) ; les 75 fiches de prose ont
en plus été relues une à une. 16 fiches sont « à lire » pour le juge d'exactitude, aucune pour la provenance : la valeur est celle que la base
écrit, lue dans la ligne citée — « MMani C. Kappan » (réalisateur de Borolar Ghor, graphie de la base), « academy of performing arts in »
(un nom coupé par l'ingestion), « Private School » ; six réponses de code citent « (no result) » pour un test sans verdict (`facts` → none
lu pour ce test). Une trace est étrange sans être fausse (fiche 33, « Robert Vere Buxton ») : le pilote suit `generalise` depuis un nœud
(#707100) que les lignes portant une valeur ne montrent pas ; chaque valeur écrite vient pourtant d'une ligne lue.

**La v2** (`poc/mesures/pilote-generique-politique-1m.provenance.jugements.tsv`, même tirage) : **100 / 100 justes**, même vérification et
même relecture des 75 fiches de prose. 13 sont « à lire » pour le juge d'exactitude, toutes avec une valeur écrite par la base et lue dans la
ligne citée : « MBS » (lieu de mort de M. B. Sreenivasan), « Brazil » (nationalité de Maria I of Portugal), « Satyajit Ray Film » (nom coupé
par l'ingestion), quatre « (no result) » de code.

## Ce qui reste

- **L'imitation** : la v2 est à 100 questions de son plafond (le pilote avec la table : à 28 du sien). Les 221 refus où les deux politiques
  répondent sont le levier ; leur dernier `follow` est `parent/enfant/pere` 67 fois, `conjoint/epoux/epoux` 37, `direct/patient/agent` 28,
  `parent/enfant/mere` 20 (aucun `follow` : 16) — le pilote refuse sur le nœud atteint là où la politique continue, souvent par une graphie
  (`precise`, `alias`, `generalise`, `alias←`) de ce nœud (lu sur la v1, §2.4). Pistes non faites : le renforcement (récompense
  du juge) ; une démonstration qui ESSAIE la graphie avant de refuser (les états de refus et de graphie réussie seraient alors distincts) ;
  un réseau plus grand (la courbe de taille du §15.2 n'a pas été refaite sans table).
- **Les 63 « none » du dev** (1 650 au train) : la table trouve une valeur par des graphies que deux sorties n'atteignent pas (alias
  d'alias, `dans` puis alias…) ; un chemin à trois sorties, ou une politique qui essaie toutes les graphies, les rendrait exprimables.
- **La mesure d'éditabilité** cumule les modifications dans une même copie : deux faits du même sujet changés se masquent (un cas sur 100
  ici) ; une copie neuve par question, ou un tirage sans sujet commun, l'éviterait (`mesures/interaction_mesurer.py`, hors de mon périmètre).
- La présentation en deux noms reste appliquée à la prose seule (inchangé depuis le 28 octobre).

## Commits

- `e5a87aa` — pas 1 : `alias←`, sorties de graphie non regroupées, test, PLAN-REFLEXION §16.7.
- `5ce2c59` — pas 2 (code : `chemin_de_la_valeur`, `ExecuteurPolitique`, `politique_generique.py`) et pas 3 (`mesurer.py
  relire-dialogues`), test, PLAN-REFLEXION §16.8–16.9.
- `d5e5264` — le trait `parent` d'un `recall` borné à sa table (`modele.Encodeur.sequence`).
- `c1ea837` — v1 mesurée ; les « none » de la politique générique écartés de la conversion (`demonstrations.la_table_a_une_valeur`).
- `2afb7cf` — pas 4 : 100 fiches de `pilote-generique-1m`, `poc/mesures/juger_provenance_pilote.py`.
- (dernier) — mesures de la v2, fiches de la v2, rapport final, PLAN-REFLEXION §16.8 et §16.10.
