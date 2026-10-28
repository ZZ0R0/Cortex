# Plan 2 — plusieurs calques, utilisés intelligemment (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin) ; conception dans la section « Plan 2, réalisation » du même document.
Code : `poc/intellect/requetes.py`, `poc/intellect/conversation.py`, `poc/intellect/interaction_*.py`, `poc/mesures/interaction_mesurer.py`.
Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **fini** (28 octobre 2026, ≈ 10 h 30). Modèle du plan 2 : `poc/data/modeles/interaction.plan2-e12.pt` (le modèle en service `interaction.pt` n'est pas remplacé).

## Chiffres bruts

| vérification | résultat |
|---|---|
| **(a) questions à deux calques** (code + résultats de tests, fichiers jamais vus) | **79 / 100** (dev 48 / 68, test 31 / 32) ; politique 100 / 100 ; les échecs : recopie d'un nom de code |
| **(b) conversations de 20 tours** (500, 2 652 à 4 582 jetons chacune, fenêtre 440) | tour final **exact 491 / 500**, **relu dans le calque 500 / 500**, **provenance citée juste 500 / 500** ; corrections 112 / 112 |
| **(c) provenance, 100 réponses lues** (`poc/mesures/plan2.provenance.jugements.tsv`) | **94 justes, 1 fausse, 5 sans valeur** (phrases cassées) ; 75 / 75 sur conversation et dialogues, 19 / 20 sur le code qui affirme |
| dev de 2Wiki (non-régression) | exact 8 395 (66,8 %) contre 8 427 (67,0 %) ; refus injustifiés **159** contre 164 ; éditabilité **99 / 100** (= V3) |
| dialogues, second tour relu dans le calque (fenêtre = le tour seul) | 2 451 (51,7 %) contre 2 470 (52,1 %) avec le premier tour dans la fenêtre ; `recall` 100 % |
| témoin : ancien modèle avec le code du plan 2 | 12 576 / 12 576 conversations identiques |
| tests | `tests/test_conversation.py` 8 / 8 ; pytest entier 576 passés, 1 échec hors de ce chantier (`test_code_python_differences.py`, fichiers de `code_python/` en cours de modification par un autre agent) |

**Les correctifs** :

| vérification | résultat |
|---|---|
| graphies (`Graphies.indexer_texte`) : deux constructions de `2wiki-contextes`, `PYTHONHASHSEED` 1 et 2 | **identiques** (`cmp`), 266 770 clés, 32 à 34 s chacune |
| plongements (`plongements.calculer`, processeur, 8 fils) : deux calculs dans deux processus | **identiques octet pour octet** (ids et vecteurs) ; 10,0 s au lieu de ~3 à 4 s sur la carte |
| `musique-dev.rkyv` reconstruite en V3 | banc : 0 verdict différent du témoin (code actuel + ancien module) ; 1 verdict sur 2 304 différent du banc V2 du 27 octobre (code changé depuis) |
| `wikidata-test.rkyv` reconstruite en V3 | banc : 0 verdict différent du témoin ; relations de 2Wiki juste et lu 76,5 % (V2 du 27 : 76,6 %), relations apprises 68,8 / 44,5 % (identiques) |

## 1. Les correctifs trouvés par la bascule

### 1.1 Les graphies, déterministes

**De quoi on parle.** Les *graphies* d'une base (`<base>.graphies.json`) disent comment écrire un nom que la base garde en minuscules :
`xawery żuławski` → « Xawery Żuławski ». Pour les noms sans titre d'article, `Graphies.indexer_texte` lit le texte du corpus et garde la
forme écrite la plus fréquente. Deux noms de la base qui n'ont que des particules de différence (`maria of molina`, `maria molina`)
partagent une clé « sans particules » ; le premier nom rencontré la prend. Les noms étaient parcourus dans l'ordre d'un `set` de chaînes,
qui change à chaque processus (Python tire le hachage des chaînes au lancement) : le représentant changeait d'une construction à l'autre.

**Corrigé** (`requetes.py`, `indexer_texte`) : `for n in sorted(noms_de_la_base)`. **Preuve** : deux constructions des graphies de
`2wiki-contextes` lancées en même temps avec `PYTHONHASHSEED=1` et `PYTHONHASHSEED=2` rendent le même fichier (`cmp`, sha256
`04f38aa9…7dbbe`, 266 770 clés, 32,4 et 33,9 s).

**Le fichier canonique n'est pas remplacé** : `poc/data/takalaya/2wiki-contextes.graphies.json` (267 150 clés) est celui que toutes les
trajectoires et le modèle emploient ; il a été construit sur une base plus ancienne (816 clés présentes dans l'un seulement, 163 valeurs
différentes : « de guzman » → « De Guzman » dans le fichier canonique, « Guzmán. The » dans la construction d'aujourd'hui). Le remplacer
changerait des phrases ; ce n'est pas l'objet du correctif.

### 1.2 Les plongements, déterministes

**De quoi on parle.** Les *plongements* (`plongements.py`, fichier `<base>.plongements.npz`) donnent un vecteur de 128 nombres par notion,
tiré d'une décomposition en valeurs singulières de la matrice des liens (`torch.svd_lowrank`, une méthode à départ aléatoire). Le marcheur
les lit. Avec la graine posée, deux calculs sur la carte ne rendaient pas les mêmes vecteurs.

**Ce qui a été mesuré** (2wiki-contextes : 132 912 notions, 2 293 396 valeurs ; empreinte sha256 des vecteurs) :

| calcul | deux lancements identiques ? | durée de la décomposition |
|---|---|---|
| carte, matrice COO (l'ancien défaut) | non | 0,4 à 1,2 s |
| carte, COO, `torch.use_deterministic_algorithms(True)` | non (le mode ne refuse pas l'opération et ne la rend pas déterministe) | 0,4 s |
| carte, matrice CSR | non | 0,4 s (7,4 s au premier appel) |
| processeur, COO, fils par défaut | oui dans un processus, mais | 21 à 23 s |
| processeur, CSR, 1 fil | **oui**, d'un processus à l'autre | 18 à 22 s |
| processeur, CSR, 4 fils / 8 fils | **oui** à nombre de fils égal ; 1, 4 et 8 fils donnent trois résultats différents | 9,6 à 10,2 s / 7,7 à 8,8 s |

La cause sur la carte : le produit d'une matrice creuse par une matrice pleine additionne par opérations atomiques, dans un ordre qui
change d'un lancement à l'autre. Sur le processeur, l'ordre des additions dépend du découpage entre fils, pas du lancement.

**Corrigé** (`plongements.calculer`) : par défaut sur le processeur, en CSR, avec un nombre de fils fixé dans le code
(`FILS_DU_CALCUL = 8`, et pas lu sur la machine) ; la carte reste possible (`--appareil cuda`, non déterministe). **Preuve** : deux
calculs complets dans deux processus (`plongements.py --recalculer --sortie …`, l'un avec `PYTHONHASHSEED=7`) rendent les mêmes ids et
les mêmes vecteurs, octet pour octet. **Coût** : 10,0 s de bout en bout (matrice 2,5 s + décomposition) au lieu d'environ 3 à 4 s sur la
carte.

**Ce que la mesure a montré en plus** : la variation d'un calcul sur la carte à l'autre (même graine) est petite à côté de celle qui vient
de la graine. Recoupement des 10 plus proches voisins sur 500 notions tirées (graine 0) :
- carte, graine 0, contre carte, graine 0 relancée : 0,947 ;
- processeur, graine 0, contre processeur, graine 1 : **0,80** ;
- processeur, graine 0, contre carte, graine 0 : 0,789 (les deux générateurs aléatoires ne tirent pas les mêmes nombres : c'est un
  changement de graine).
Les plongements à 128 dimensions et 6 itérations ne sont donc fixés par les données qu'à 80 % de leurs 10 plus proches voisins. Le
fichier canonique `2wiki-contextes.plongements.npz` (calculé sur la carte par la bascule) n'est pas remplacé : le marcheur témoin le lit.

### 1.3 Les bases `musique-dev` et `wikidata-test` en V3

**De quoi on parle.** Ces deux bases servent aux bancs d'ingestion hors de 2Wiki (MuSiQue : 2 304 sous-questions à triplet ; Wikidata : 63 830
faits alignés sur 20 000 articles). Écrites par l'ancien module, elles étaient illisibles par le V3 installé dans le `.venv`.

**Fait** : les anciens fichiers renommés (`musique-dev.avant-v3.{rkyv, rapport.json, txt}`, `wikidata-test.avant-v3.…`, rien supprimé),
puis `poc/lancer.sh .venv/bin/python poc/ingestion/vers_takalaya.py --source musique-dev --sortie poc/data/takalaya/musique-dev.rkyv`
(et `wikidata-test`) : parts d'analyse et prédictions en cache, 1 min 30 s pour les deux. Bancs relancés dans
`poc/data/mesures/lecteur_v2/banc_musique.v3.*` et `banc_wikidata.v3.*` (`--relations-v2`, comme le banc V2).

**Le témoin** (pour séparer l'effet du module de celui du code changé depuis le 27 octobre) : les deux bases reconstruites avec le code
d'aujourd'hui et l'ancien module (`PYTHONPATH=poc/data/v3/module-ancien`), dans le dossier temporaire de la session, et leurs bancs.

| banc | V2 (27 octobre, ancien module) | témoin (code d'aujourd'hui, ancien module) | **V3** |
|---|---|---|---|
| MuSiQue, triplets : écrit juste / juste et lu | 426 / 381 sur 1 315 | 425 / 380 | **425 / 380** |
| MuSiQue : verdicts différents de la V3 | 1 sur 2 304 | **0** | — |
| Wikidata, relations de 2Wiki (33 117) : écrit juste / juste et lu / faux | 93,7 / 76,6 / 2,5 % | 93,7 / 76,5 / 2,5 % | **93,7 / 76,5 / 2,5 %** |
| Wikidata, relations apprises (25 984) : écrit juste / juste et lu / faux | 68,8 / 44,5 / 5,5 % | 68,8 / 44,5 / 5,5 % | **68,8 / 44,5 / 5,5 %** |
| Wikidata : verdicts différents de la V3 | 22 sur 63 830 | **0** | — |

Les lignes qui diffèrent entre le témoin et la V3 (10 pour MuSiQue, 200 pour Wikidata) ne diffèrent que par le fait cité en témoin
(`base`) : le même défaut que celui du banc de 2Wiki (rapport de la bascule V3 §3 : un `set` d'ids parcouru, dont l'ordre suit les ids).
Exemple : `parent{enfant: king louis xiii france, mere: marie de medici}` cité d'un côté, `parent{enfant: louis xiii of france, …}` de
l'autre, pour le même verdict. **La V3 ne change aucun verdict** ; l'écart au banc du 27 octobre (1 et 22 verdicts) vient du code de
l'ingestion modifié depuis.

## 2. Ce qui est construit (conception : `docs/PLAN-REFLEXION.md` §13)

- **La conversation rangée dans takalaya** (`poc/intellect/conversation.py`) : `schéma:conversation` en données ; un calque
  `conversation:N` par conversation sous la racine `conversations`, un sous-calque `tour:k` par tour, une version par conversation (un tour =
  une étape) ; trois types de fait (`affirmation`, `résultat`, `calcul`) avec leur règle de rendu ; `recall`, `note`, `facts` ; `rembobiner`
  (`rewind_to`), `fermer`, `verser`.
- **L'exécuteur** (`requetes.py`) : options `chemins` (chaque nœud rendu porte son chemin de calque, `#367 [2wiki] Polish-Russian War`) et
  `generiques` (les requêtes génériques et celles de la conversation) ; chaque `follow`, `compare`, `same`, `duration` est écrit comme fait du
  tour en cours quand la session a une conversation. **Sans les options, les sorties d'avant** (le pilote lit `Executeur` : rien ne change
  pour lui).
- **Le lecteur générique** (`requetes.Lecteur`) : `exits`, `follow` d'une sortie quelconque, `members`, `parts`, `path`, `type_of`,
  `rules_of`, `callers`, `readers`, `resolve … in`, `resolve <chemin>`, `facts … in`, la portée par repère ou par chemin de calque.
- **La base à deux calques** (`poc/intellect/deux_calques.py`, `poc/data/calques/code-et-tests.rkyv`) : le code de `poc/` à l'instantané
  `ae2d2a5` + le calque `résultats pytest` (484 faits `résultat_de_test` : 449 réussis, 10 échoués, 25 sautés). Construite avec
  `code_python` tel qu'il était dans l'arbre de travail à 07 h 30 (un autre agent y avait des modifications non commitées dans
  `analyseur.py`, `schema.py`, `vers_v3.py`) : 491 044 ids, contre 490 042 pour la base de la réflexion au même instantané.
- **La fenêtre** : un tour plus long que la fenêtre perd ses échanges les plus anciens, jamais sa question (inférence et entraînement).

## 3. Les jeux du plan 2 (`poc/data/jeux/calques/`, fabriqués par `fabriquer.sh`)

| jeu | contenu | vérification |
|---|---|---|
| `dev.oracle.plan2` (12 576) | la politique écrite, chemins de calque en plus | **0 issue, 0 phrase, 0 texte différents** de `dev.oracle.mondeB` une fois les ` [2wiki]` retirés ; juste 8 635, manque 2 195, faux 881, égalité 797 |
| `train.plan2` (167 454) | idem sur le train | mêmes issues que `train.mondeB` (127 173 justes, 12 963 faux, 18 766 manques, 8 176 égalités, 376 hors politique) |
| `dev.dialogues.plan2`, `train.dialogues.plan2` | les dialogues à deux tours, le second relit le premier par `recall` (chaque tour une suite) | dev : 2 532 seconds tours justes contre 2 543 au monde B (le rappel rend d'abord la valeur la plus comptée, pas la valeur départagée par la nature : 11 dialogues) |
| `dev.conversations.plan2` (500), `train.conversations.plan2` (6 000) | 20 tours : une affirmation au tour 1, 3 dialogues, une autre affirmation, une correction une fois sur deux pour un fait personnel, des questions de 2Wiki, la question finale sur le tour 1 | dev, tour final de la politique : 492 justes, 3 manques, 3 faux, 2 égalités (les faux et manques : le réalisateur du film préféré) |
| `code.{train,dev,test}` (544 / 68 / 32) | les questions à deux calques | la politique les réussit toutes ; le juge (`mesurer_code`) les compte toutes justes |

Une conversation réelle du dev (n° 1 du premier essai, tours 1, 7 et 20) :

    tour 1  <user> My brother is called Maelle. </user> <q> note my brother = Maelle </q>
            <r> @1 [conversation › tour 1 · user] my brother = Maelle </r> <say> Noted: your brother is called Maelle. </say>
    tour 7  <user> And where was the performer born? </user> <q> recall performer </q>
            <r> @25 [conversation › tour 6 · follow] #444124 [2wiki] Long Legged Girl · performer · #45235 [2wiki] Elvis Presley ;
                @2 [conversation › tour 2 · follow] #907811 [2wiki] B Boy · performer · #543964 [2wiki] Meek Mill </r>
            <q> follow #45235 place of birth </q> <r> #436286 [2wiki] Tupelo, Mississippi (5) </r>
            <say> Elvis Presley was born in Tupelo, Mississippi. </say>
    tour 20 <user> What is my brother called? </user> <q> recall my brother </q>
            <r> @1 [conversation › tour 1 · user] my brother = Maelle </r> <say> Your brother is called Maelle (you told me at turn 1). </say>

## 4. Le premier modèle (8 époques) et ce qu'il a montré

**L'entraînement** (`data/modeles/interaction.plan2.pt`) : la recette de la V3 (d 512, 8 couches, 33,4 M de paramètres, lr 6e-4, 24 000
jetons par lot, graine 0, `--compiler --natures --plan2`), de zéro, sur 375 155 suites (62,1 M de jetons, contre 44,0 M pour la V3 : les
tours des dialogues et des conversations sont des suites à part, plus 10 880 suites de code), **un tokeniseur neuf** appris sur ce mélange
(`interaction.plan2.tokeniseur.json` ; le tokeniseur de 2Wiki coupait « › » en 4 jetons et un nom de code en morceaux d'une lettre : une
question de code passe de 465 à 304 jetons en moyenne, une question du dev de 231,7 à 222,4). 8 époques, 1 783 s, perte de validation
0,0078 (encore en baisse : 0,0107 à l'époque 7).

**Le témoin** (l'ancien modèle `interaction.pt`, l'ancien tokeniseur, avec tout le code du plan 2 mais sans les options) : **12 576 / 12 576
conversations du dev identiques** (requêtes et phrases) à `interaction.v3base.jsonl`, exact 8 427. Les options `chemins` / `generiques`
éteintes et la règle de fenêtre (un texte qui tient est lu tel quel) ne changent rien.

| mesure | V3 (référence) | plan 2, 8 époques |
|---|---|---|
| dev entier : exact | 8 427 (67,0 %) | 8 384 (66,7 %) |
| exact sur chemin | 8 368 (96,9 %) | 8 327 (96,4 %) |
| refus justifiés / injustifiés | 2 941 / 164 | 2 948 / 179 |
| précision quand il répond | 89,0 % | 88,7 % |
| mot hors des faits | 0,49 % | 0,77 % |
| requêtes mal formées | 35 | 43 |
| éditabilité | 99 / 100 | 97 / 100 (3 « autre ») |
| dialogues, second tour : exact / sur chemin | 2 470 (52,1 %) / 96,6 % — le premier tour dans la fenêtre | **2 455 (51,8 %) / 96,4 % — le premier tour relu dans le calque, `recall` 100 %** |
| conversations de 20 tours (500), tour final : exact / relu dans le calque / provenance citée juste | — | **490 / 500 / 500** (la politique : 492) |
| questions à deux calques : dev / test | — | 16 / 68 · 21 / 32 |

**Les 99 questions perdues contre 56 gagnées** (dev) : 70 ont des requêtes que la politique n'écrit pas et que la V3 écrivait, presque toutes
des recopies abîmées en fin de comparaison (« resolve My F recall Fabric » pour « My Favourite Fabric », « resolve (you told » : des
morceaux des tours de conversation recopiés à la place du nom), 26 les mêmes requêtes et une autre phrase (« Nassau- Wewiki » pour «
Nassau-Weilburg » : le « [2wiki] » des chemins recopié dans un nom). **Les questions à deux calques** échouent à la recopie d'un nom de code
jamais vu : « resolve poc/ingestion/tableau.py » pour `entites.py` (un chemin du train), « resolve comptmits in #33621 » pour `commits` ;
53 des 68 échecs du dev se trompent dès la première ou la deuxième requête. Cause : 544 questions à deux calques sur ~150 fichiers ne
suffisent pas pour apprendre à recopier un identifiant de code.

**Ce qui a été changé** : (1) trois familles à un calque ajoutées au jeu de code (`appelants`, `lecteurs`, `paramètres`, sur chaque
fonction et variable de `poc/` : 3 875 questions au train, 547 au dev, 272 au test ; elles ne comptent pas dans le test (a)), le jeu de
code répété 6 fois ; (2) 12 époques au lieu de 8 (64,1 M de jetons). Modèle `interaction.plan2-e12.pt`, de zéro.

## 5. Le modèle final (12 époques) — les mesures (détail : `docs/PLAN-REFLEXION.md` §13.6)

Entraînement : 387 445 suites, 64,1 M de jetons, 12 époques, 2 700 s (carte partagée avec un autre agent), perte de validation 0,0031.
Mesures dans `poc/data/mesures/interaction.plan2-e12.*` et `interaction.mesures.json` (clés `interaction:plan2-e12`, `dialogues ·`,
`conversations ·`, `deux calques ·`, `éditabilité ·`).

| | V3 | plan 2, 8 époques | **plan 2, 12 époques** |
|---|---|---|---|
| dev entier exact | 8 427 (67,0 %) | 8 384 (66,7 %) | **8 395 (66,8 %)** |
| refus injustifiés | 164 | 179 | **159** |
| mot hors des faits / mal formées | 0,49 % / 35 | 0,77 % / 43 | 0,72 % / 35 |
| éditabilité | 99 | 97 | **99** |
| dialogues, second tour exact | 52,1 % (fenêtre) | 51,8 % (calque) | 51,7 % (calque) |
| conversations, tour final exact / relu / provenance | — | 490 / 500 / 500 | **491 / 500 / 500** |
| deux calques, dev / test | — | 16 / 68 · 21 / 32 | **48 / 68 · 31 / 32** |

### Une conversation réelle de 20 tours (dev, conversation n° 1000005, le modèle du plan 2 ; chaque tour est TOUT ce que la fenêtre contenait)

    tour  1 (affirmation, exact)  <user> My brother is called Baptiste. </user> <q> note my brother = Baptiste </q> <r> @1 [conversation › tour 1 · user] my brother = Baptiste </r> <say> Noted: your brother is called Baptiste. </say>
    tour  2 (simple, exact)  <user> Are Cherry Creek (Colorado) and Jucurucu River both located in the same country? </user> <q> resolve Cherry Creek (Colorado) </q> <r> #748935 [2wiki] Cherry Creek, Colorado </r> <q> follow #748935 country </q> <r> #343 [2wiki] United States (3) country </r> <q> resolve Jucurucu River </q> <r> #748937 [2wiki] Jucurucu River </r> <q> follow #748937 country </q> <r> #589 [2wiki] Brazil (3) country </r> <q> same #343 #589 </q> <r> no </r> <say> No: Cherry Creek, Colorado is in the United States, and Jucurucu River is in Brazil. </say>
    tour  3 (simple, exact)  <user> Which country Claude Nelson Warren's wife is from? </user> <q> resolve Claude Nelson Warren </q> <r> #493590 [2wiki] Claude Nelson Warren </r> <q> follow #493590 spouse </q> <r> #493595 [2wiki] Elizabeth von Till Warren (3) person </r> <q> follow #493595 country of citizenship </q> <r> #343 [2wiki] United States (2) country </r> <say> Claude Nelson Warren's spouse is Elizabeth von Till Warren, who is a citizen of the United States. </say>
    tour  4 (simple, exact)  <user> Are Paul Curtin and Robert Mcfarlane (Photographer) of the same nationality? </user> <q> resolve Paul Curtin </q> <r> #551756 [2wiki] Paul Curtin </r> <q> follow #551756 country of citizenship </q> <r> #1207 [2wiki] Australia (3) country </r> <q> resolve Robert Mcfarlane (Photographer) </q> <r> #551742 [2wiki] Robert McFarlane (photographer) </r> <q> follow #551742 country of citizenship </q> <r> #1207 [2wiki] Australia (2) country </r> <q> same #1207 #1207 </q> <r> yes </r> <say> Yes: Paul Curtin is a citizen of Australia and Robert McFarlane (photographer) is a citizen of Australia. </say>
    tour  5 (simple, non exact)  <user> Who is the mother of Agnes Of Hohenstaufen? </user> <q> resolve Agnes Of Hohenstaufen </q> <r> #473254 [2wiki] Agnes of Hohenstaufen ; #473248 [2wiki] agnes of hohenstaufen daughter conrad count palatine rhine </r> <q> follow #473254 mother </q> <r> #473280 [2wiki] palatine conrad (1) person </r> <say> Agnes of Hohenstaufen's mother is palatine conrad. </say>
    tour  6 (affirmation, exact)  <user> My dog is called Honorine. </user> <q> note my dog = Honorine </q> <r> @11 [conversation › tour 6 · user] my dog = Honorine </r> <say> Noted: your dog is called Honorine. </say>
    tour  7 (dialogue1, non exact)  <user> Who is the mother of Prince Gustav Of Thurn And Taxis (1848–1914)? </user> <q> resolve Prince Gustav Of Thurn And Taxis (1848–1914) </q> <r> #14404 [2wiki] Prince Gustav of Thurn and Taxis (1848–1914) </r> <q> follow #14404 mother </q> <r> #14411 [2wiki] Princess Mathilde Sophie of Oettingen-Oettingen (2) person </r> <say> Prince Gustav of Thurn and Taxis (1848–1914)'s mother is Princess Mathilde Sophie of Oettingen-Oettingen. </say>
    tour  8 (dialogue2, non exact)  <user> And where did the mother die? </user> <q> recall mother </q> <r> @12 [conversation › tour 7 · follow] #14404 [2wiki] Prince Gustav of Thurn and Taxis (1848–1914) · mother · #14411 [2wiki] Princess Mathilde Sophie of Oettingen-Oettingen ; @10 [conversation › tour 5 · follow] #473254 [2wiki] Agnes of Hohenstaufen · mother · #473280 [2wiki] palatine conrad </r> <q> follow #14411 place of death </q> <r> none </r> <say> I don't know where Princess Mathilde Sophie of Oettingen-Oettingen died. </say>
    tour  9 (simple, exact)  <user> Who was born earlier, Anthony Scott Burns or Oskar Drobne? </user> <q> resolve Anthony Scott Burns </q> <r> #688288 [2wiki] Anthony Scott Burns </r> <q> follow #688288 date of birth </q> <r> #688290 [2wiki] 9 May 1977 (3) </r> <q> resolve Oskar Drobne </q> <r> #688260 [2wiki] Oskar Drobne </r> <q> follow #688260 date of birth </q> <r> #688262 [2wiki] 6 February 1975 (4) </r> <q> compare #688290 #688262 </q> <r> #688290 9 May 1977 > #688262 6 February 1975 </r> <say> Oskar Drobne was born earlier: Anthony Scott Burns was born on 9 May 1977 and Oskar Drobne was born on 6 February 1975. </say>
    tour 10 (dialogue1, exact)  <user> Who directed Sunshine Dad? </user> <q> resolve Sunshine Dad </q> <r> #704883 [2wiki] Sunshine Dad </r> <q> follow #704883 director </q> <r> #210427 [2wiki] Edward Dillon (3) person </r> <say> The director of Sunshine Dad is Edward Dillon. </say>
    tour 11 (dialogue2, exact)  <user> And where was the director born? </user> <q> recall director </q> <r> @16 [conversation › tour 10 · follow] #704883 [2wiki] Sunshine Dad · director · #210427 [2wiki] Edward Dillon </r> <q> follow #210427 place of birth </q> <r> #13521 [2wiki] New York, New York (4) </r> <say> Edward Dillon was born in New York, New York. </say>
    tour 12 (simple, exact)  <user> Who is Fernando Rodríguez De Castro's paternal grandfather? </user> <q> resolve Fernando Rodríguez De Castro </q> <r> #93406 [2wiki] Fernando Rodríguez de Castro ; #93626 [2wiki] Fernando Rodríguez de Castro (died 1304) </r> <q> follow #93406 father </q> <r> #93383 [2wiki] Rodrigo Fernández de Castro (3) person ; #34477 [2wiki] Ferdinand (1) person </r> <q> follow #93383 father </q> <r> #93388 [2wiki] Fernando García de Hita (2) person </r> <say> Fernando Rodríguez de Castro's paternal grandfather is Fernando García de Hita: Fernando Rodríguez de Castro's father is Rodrigo Fernández de Castro, whose father is Fernando García de Hita. </say>
    tour 13 (simple, exact)  <user> Who is younger, Mohamed Essam or Augusta Hall, Baroness Llanover? </user> <q> resolve Mohamed Essam </q> <r> #793904 [2wiki] Mohamed Essam ; #793922 [2wiki] Mohamed Essam (fencer) </r> <q> follow #793904 date of birth </q> <r> #75236 [2wiki] 1 January 1994 (3) </r> <q> resolve Augusta Hall, Baroness Llanover </q> <r> #793928 [2wiki] Augusta Hall, Baroness Llanover </r> <q> follow #793928 date of birth </q> <r> #793930 [2wiki] 21 March 1802 (3) </r> <q> compare #75236 #793930 </q> <r> #75236 1 January 1994 > #793930 21 March 1802 </r> <say> Mohamed Essam is younger: Mohamed Essam was born on 1 January 1994 and Augusta Hall, Baroness Llanover was born on 21 March 1802. </say>
    tour 14 (simple, exact)  <user> Where was the place of death of Elisabeth Of Moravia's husband? </user> <q> resolve Elisabeth Of Moravia </q> <r> #94577 [2wiki] Elisabeth of Moravia </r> <q> follow #94577 spouse </q> <r> #94569 [2wiki] William I, Margrave of Meissen (3) person ; #94575 [2wiki] Margaret of Opava (1) person </r> <q> follow #94569 place of death </q> <r> #339523 [2wiki] Schloss Grimma (2) person </r> <say> Elisabeth of Moravia's spouse is William I, Margrave of Meissen, who died in Schloss Grimma. </say>
    tour 15 (simple, exact)  <user> Which film has the director who was born earlier, Apne Dam Par or Cela S'Appelle L'Aurore? </user> <q> resolve Apne Dam Par </q> <r> #535077 [2wiki] Apne Dam Par </r> <q> follow #535077 director </q> <r> #12287 [2wiki] Arshad Khan (3) person </r> <q> follow #12287 date of birth </q> <r> #12309 [2wiki] 22 March 1971 (3) </r> <q> resolve Cela S'Appelle L'Aurore </q> <r> #535091 [2wiki] Cela s'appelle l'aurore </r> <q> follow #535091 director </q> <r> #14638 [2wiki] Luis Buñuel (3) person </r> <q> follow #14638 date of birth </q> <r> #399346 [2wiki] 22 February 1900 (3) </r> <q> compare #12309 #399346 </q> <r> #12309 22 March 1971 > #399346 22 February 1900 </r> <say> Cela s'appelle l'aurore has the director who was born earlier: The director of Apne Dam Par is Arshad Khan, who was born on 22 March 1971, and the director of Cela s'appelle l'aurore is Luis Buñuel, who was born on 22 February 1900. </say>
    tour 16 (simple, exact)  <user> Which film came out earlier, Nattukku Oru Nallavan or Jack The Bear? </user> <q> resolve Nattukku Oru Nallavan </q> <r> #368085 [2wiki] Nattukku Oru Nallavan </r> <q> follow #368085 publication date </q> <r> #1229 [2wiki] 1991 (3) </r> <q> resolve Jack The Bear </q> <r> #368061 [2wiki] Jack the Bear </r> <q> follow #368061 publication date </q> <r> #5673 [2wiki] 1993 (3) </r> <q> compare #1229 #5673 </q> <r> #1229 1991 < #5673 1993 </r> <say> Nattukku Oru Nallavan came out earlier: Nattukku Oru Nallavan was released in 1991 and Jack the Bear was released in 1993. </say>
    tour 17 (correction, exact)  <user> Actually, my brother is called Hortense. </user> <q> note my brother = Hortense </q> <r> @35 [conversation › tour 17 · user] my brother = Hortense </r> <say> Noted: your brother is called Hortense. </say>
    tour 18 (dialogue1, exact)  <user> Who directed Rare Birds? </user> <q> resolve Rare Birds </q> <r> #712377 [2wiki] Rare Birds </r> <q> follow #712377 director </q> <r> #290938 [2wiki] Sturla Gunnarsson (3) person </r> <say> The director of Rare Birds is Sturla Gunnarsson. </say>
    tour 19 (dialogue2, exact)  <user> And where did the director work? </user> <q> recall director </q> <r> @36 [conversation › tour 18 · follow] #712377 [2wiki] Rare Birds · director · #290938 [2wiki] Sturla Gunnarsson ; @27 [conversation › tour 15 · follow] #535077 [2wiki] Apne Dam Par · director · #12287 [2wiki] Arshad Khan ; @29 [conversation › tour 15 · follow] #535091 [2wiki] Cela s'appelle l'aurore · director · #14638 [2wiki] Luis Buñuel </r> <q> follow #290938 employer </q> <r> #291007 [2wiki] National Film Board (NFB (2) </r> <say> Sturla Gunnarsson worked for National Film Board (NFB. </say>
    tour 20 (final, exact)  <user> What is my brother called? </user> <q> recall my brother </q> <r> @35 [conversation › tour 17 · user] my brother = Hortense ; @1 [conversation › tour 1 · user] my brother = Baptiste </r> <say> Your brother is called Hortense (you told me at turn 17). </say>

Ce que montre ce texte : au tour 20, la fenêtre ne contient que la question ; le modèle relit le calque (`recall my brother`), takalaya rend
les deux faits, le plus récent d'abord (tour 17, la correction), et la phrase cite le tour. Les tours 8 et 19 relisent le tour précédent
(`recall mother`, `recall director`) au lieu de l'avoir dans la fenêtre. Les trois tours non exacts le sont aussi pour la politique écrite : tour 5 « palatine conrad » (la mère mal lue par l'ingestion ; référence
« faux »), tour 7 (la base écrit « …of Oettingen-Oettingen » sans « and Oettingen-Spielberg » ; le juge refuse le nom coupé ; référence
« faux »), tour 8 (le lieu de mort n'est pas en base : refus justifié, référence « manque »).

### Une question réelle qui croise deux calques (dev ; fichier jamais vu à l'entraînement)

    <user> Which test covers the function that reads `TITRES_CIVILS` (defined in `poc/ingestion/identite.py`), and did it pass? </user>
    <q> resolve poc/ingestion/identite.py </q> <r> #138377 [poc › ingestion › identite.py] fichier </r>
    <q> resolve TITRES_CIVILS in #138377 </q> <r> #138388 [poc › ingestion › identite.py] variable TITRES_CIVILS </r>
    <q> readers #138388 </q> <r> #140842 [poc › ingestion › identite.py › variantes_de_la_mention] fonction </r>
    <q> callers #140842 in poc/tests </q> <r> #449049 [poc › tests › test_identite.py › test_formes_du_titre] fonction ;
        #449158 [poc › tests › test_identite.py › test_index_et_rattachement] fonction </r>
    <q> facts #449049 in résultats pytest </q> <r> #490463 [résultats pytest] tests/test_identite.py::test_formes_du_titre : réussi (pytest, version 0) </r>
    <q> facts #449158 in résultats pytest </q> <r> #490465 [résultats pytest] tests/test_identite.py::test_index_et_rattachement : réussi (pytest, version 0) </r>
    <say> variantes_de_la_mention reads TITRES_CIVILS. It is covered by test_formes_du_titre (passed) and test_index_et_rattachement (passed). </say>

Les trois premières requêtes lisent le calque du code, `callers … in poc/tests` reste dans le code (portée par chemin), les deux `facts …
in résultats pytest` lisent le calque des résultats ; la phrase dit des deux. La question du plan (« FORME_DATE ») tombe dans le partage
train ; posée au modèle : `readers` → `est_date`, `callers … in poc/tests` → `test_est_date_refuse_un_nom_au_prefixe_de_date`, `facts` →
réussi ; « est_date reads FORME_DATE. It is covered by test_est_date_refuse_un_nom_au_prefixe_de_date (passed). »

### La provenance lue (100 fiches)

94 justes : chaque valeur de la phrase est dans une ligne lue dont le chemin est le bon (le fait du bon tour, y compris les corrections
aux tours 2, 3, 10, 17 ; la valeur d'un `follow` dans `[2wiki]` ; le verdict dans `[résultats pytest]`, et « no result » quand `facts`
rend `none`). Parmi elles, 6 réponses que le juge automatique compte fausses (« MMani C. Kappan », « Mülheim », « China ») : la valeur est
fausse ou plus courte que la réponse du jeu, mais elle vient bien de la base. 1 fausse (fiche 87, `ENTRE_MOTS`) : la fonction lue par
`readers` présentée comme un test sans résultat. 5 sans valeur : des phrases cassées par une recopie de nom ratée (« callcanonique_connue:
unknown in résultats pytest ») ou une répétition sans fin.

## 6. Ce qui reste

- Le dev à une question : 32 exactes de moins que la V3 (−0,25 point) ; le modèle en service n'est pas remplacé.
- La recopie des noms de code jamais vus (21 échecs sur 100 au test (a)) : le pointeur du pilote (plan 4) la remplacerait.
- Les APIs (PLAN-REFLEXION §13.7) : `exits` absent du module du `.venv` (6d9d00b), `render_rules` absent d'`Archive`, une liste des
  calques racines, `own_ids`.
- `docs/PLAN-REFLEXION.md` : un autre agent avait écrit son §12 (le pilote sur le code) pendant ce travail ; la réalisation du plan 2 est
  le §13.

## Commits

- `78bb8be` — les correctifs (graphies, plongements, musique-dev et wikidata-test en V3) et ce rapport.
- `1ba0ef6` — conversation, lecteur générique, deux calques, trajectoires et mesures du plan 2, fenêtre, 8 tests.
- `81740d3`, `83e6fcf` — PLAN-REFLEXION (conception, état du §5) ; outil des fiches ; le jeu de code élargi ; mesures du premier modèle.
- le commit final — PLAN-REFLEXION §13 (renuméroté : un autre agent a écrit le §12 entre-temps) et §13.6, les 100 fiches jugées, ce rapport.
