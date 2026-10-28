# Plan 2 — plusieurs calques, utilisés intelligemment (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin) ; conception dans la section « Plan 2, réalisation » du même document.
Code : `poc/intellect/requetes.py`, `poc/intellect/conversation.py`, `poc/intellect/interaction_*.py`, `poc/mesures/interaction_mesurer.py`.
Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : en cours (jeux fabriqués ; entraînement et mesures à venir).

## Chiffres bruts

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

## 2. Ce qui est construit (conception : `docs/PLAN-REFLEXION.md` §12)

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

## Commits

- `78bb8be` — les correctifs (graphies, plongements, musique-dev et wikidata-test en V3) et ce rapport.
- `1ba0ef6` — conversation, lecteur générique, deux calques, trajectoires et mesures du plan 2, fenêtre, 8 tests.
