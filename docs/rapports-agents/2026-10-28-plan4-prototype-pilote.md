# Plan 4, prototype : le pilote (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §7 (plan 4) ; conception et mesures reprises en §9 de ce document. Code : `poc/pilote/` ; tests :
`poc/tests/test_pilote_*.py`. Ce fichier est tenu à jour au fil du travail (règle de `docs/rapports-agents/README.md`).

## Chiffres bruts (état courant)

**Côte à côte, dev entier de 2Wiki (12 576 questions, base `2wiki-contextes.rkyv`, même juge `interaction_mesurer`, même oracle
`dev.oracle.jsonl.gz`)** — pilote 5 M version 2 (`data/modeles/pilote-5m.pt`) contre le modèle actuel v3 (`interaction.pt`) :

| | modèle actuel v3 | pilote 5 M (v2) |
|---|---|---|
| paramètres | 33,4 M | **6,74 M** |
| exact | 8 330 (66,2 %) | **8 365 (66,5 %)** |
| exact sur chemin (8 510) | 8 274 (97,2 %) | **8 318 (97,7 %)** |
| refus justifiés / injustifiés | 3 152 / 129 | 3 147 / **107** |
| précision quand il répond | 89,6 % | 89,7 % |
| mot hors des faits | 0,44 % | **0,10 %** |
| requêtes par question | 4,29 | 4,12 |
| requêtes / actions mal formées | 48 | **0 (par construction)** |
| dev.sachable (8 947) exact | 7 975 (89,1 %) | **8 017 (89,6 %)** |
| test du marcheur (2 474) exact | 1 637 (66,2 %) | **1 646 (66,5 %)** |
| éditabilité (100 faits changés) | 98 / 100 | **99 / 100** (le 100e suit aussi : artefact du juge, « Louis IV » lu comme « Louis III ») |
| lus par question | 201,1 jetons | **108,0 éléments** |
| pas du réseau par question | 90,9 jetons écrits | **29,6** (5,1 décisions + 24,5 sorties de phrase) |
| temps par question | 22,8 ms (287 s, v3 avant l'optimisation du décodage) ; 3,1 ms (39,2 s, après) | 11,4 ms (146 s, carte partagée à 100 % avec l'autre entraînement) |
| mêmes requêtes que la politique écrite (12 508) | 12 251 | **12 341** |

Le pilote 5 M remplit le critère du plan (≥ 66,2 % avec moins de paramètres et moins de jetons, 0 action mal formée).

- **Couverture du masque** (les pas des trajectoires de référence que les actions permises par takalaya contiennent) :
  - train (2wiki-tout, 167 454 questions, 722 251 pas de référence) : 97,41 % des pas dans le masque ; les 2,59 % restants sont des pas
    dont le résultat est vide ou une erreur (18 598 : `follow` vers une relation que le nœud n'a pas dans la base, 17 172 ; relation que
    l'exécuteur ne porte pas, « presenter », 106 ; follow sans aucun nœud qui ait une relation, 1 316) ; hors de ces pas : **99,986 %**.
    Trou de la première conversion : 99 `resolve` dont le texte n'était pas un intervalle de ≤ 24 jetons de la question (des titres de 25 à
    30 jetons : « Una Prostituta Al Servizio Del Pubblico E In Regola Con Le Leggi Dello Stato ») — limite portée à 48 jetons ; **après
    (`data/jeux/pilote/v2/`) : 99,999 % hors pas vides / en erreur** ; 5 trajectoires du train sur 167 078 perdues (4 intervalles, 1
    compare entre deux nœuds non compatibles).
  - dev (2wiki-contextes, 12 576 questions, 53 754 pas) : 95,91 % ; hors pas vides / en erreur (2 201) : **100,0 %** (12 508 trajectoires
    sur 12 508 ; avant la limite à 48 jetons : 99,975 %, 13 intervalles trop longs).
- **Le plafond de l'imitation dans le monde du pilote** (la politique écrite rejouée en actions pointées, sa phrase rendue depuis les
  pointeurs, même juge) : dev entier exact 8 386 (66,7 %) ; exact sur chemin 8 358 / 8 510 (98,2 %) ; refus justifiés / injustifiés
  3 173 / 0 ; précision 89,2 %. (La politique écrite en texte : 8 398, 66,8 % — les 12 d'écart sont les 13 intervalles trop longs.)
- **Témoin v3 (coût, relu dans ses sorties)** : 201,1 jetons lus par question, 90,9 jetons écrits (= pas du réseau), 4,29 requêtes,
  48 requêtes mal formées.
- **Pilote 5 M, version 1** (`pilote-5m.v1.pt`, 6 739 719 paramètres, d 256, 5 couches ; les relations disponibles d'un nœud données
  seulement en « sac » moyenné dans le vecteur du nœud) : entraîné en 680 s (8 époques, carte partagée avec l'autre entraînement, pic
  1,79 Go) ; perte de validation 0,0071. **Dev entier : exact 8 360 (66,5 %)** ; exact sur chemin 8 268 / 8 510 (97,2 %) ; refus
  justifiés / injustifiés 2 773 / 131 ; précision quand il répond 86,4 % ; mot hors des faits 0,16 % ; 4,16 requêtes par question ;
  **0 action mal formée** ; 5,16 décisions + 24,4 sorties de phrase = 29,5 pas du réseau par question (v3 : 90,9 jetons écrits) ; 84,9
  éléments lus (v3 : 201,1 jetons) ; 35 ms par question (444 s pour le dev, carte partagée à 100 %). Mêmes requêtes que la politique
  écrite : 11 770 / 12 508 (v3 : 12 251).
  - Le défaut de la version 1, lu sur les 738 conversations aux autres requêtes : 342 sont des « manque » de la référence (la relation
    demandée n'existe pas pour ce nœud dans la base, la référence refuse) où le pilote suit une AUTRE relation et répond faux (« Where does
    the director of film Man At Bath work at? » → `follow #11238 country of citizenship`). Cause : le masque l'empêche de demander
    `employer`, et le seul signe que `employer` manque est la moyenne des descriptifs dans le vecteur du nœud — trop flou pour qu'un
    réseau de 5 M y lise l'absence d'UNE relation. Correction (version 2) : chaque relation disponible d'un nœud devient un élément à part
    (`SORTIE`), et la relation d'un `follow` se choisit en pointant une sortie du nœud — l'absence se lit comme l'absence d'un élément.

- **L'entraînement, avant / après l'optimisation demandée par l'audit n° 2 §1.1** (même 5 M, mêmes démonstrations v2, carte partagée) :
  préparation d'un lot de 128 : 446 ms (première version, un petit tenseur par champ et par élément) → 200 ms (tableaux numpy) → **12,7 ms**
  (démonstrations compactées une fois en int16 au début, 8,5 Ko chacune, 19 s pour 165 399 ; tenseurs identiques, test) ; plus chargeur
  persistant, perte lue tous les 200 pas, AdamW `fused`. Époque : 120 à 164 s avant → 81 s après. Les ouvriers de préparation tombent à
  ~7 % d'un cœur : le goulot n'est plus le chargeur mais le pas lui-même (le processus principal à 110 % d'un cœur, la carte à 60 % pour
  ce processus, partagée avec l'entraînement du modèle actuel) ; la cible de 10 à 15 s par époque n'est pas atteinte sous partage.
  **Perte, avant / après (validation à l'époque 8) : 0,00463 / 0,00476** (le même ordre des lots ; l'écart vient des calculs d'AdamW
  `fused` et de l'ordre des réductions : dans le bruit — d'une époque à l'autre la validation bouge de 5 à 30 %) ; durée totale 1 145 s →
  739 s ; époques 120–164 s → 79–102 s. Le modèle gardé pour les mesures reste `pilote-5m.pt` (avant) ; `pilote-5m-b.pt` (après) sert de
  témoin de la perte.

- **Le lanceur `poc/lancer.sh` (correctifs de l'audit n° 2, c1f71d5), avant / après, sur la mesure du dev du 5 M** : sous `lancer.sh
  --noeud carte` (jemalloc, un fil de calcul, nœud NUMA 1), les 12 576 phrases et requêtes sont identiques ; l'inférence passe de 146 s à
  228 s (11,4 → 17,9 ms par question), la carte étant à 0 % pour l'autre agent pendant la seconde mesure : le lanceur RALENTIT la boucle du
  pilote (sa préparation des états et des tenseurs se fait sur le processeur, en torch, et un seul fil la limite). Non retenu pour les
  mesures. Entraînement : les 15 M, 33 M, 0,5 M, 0,2 M passent par `lancer.sh --noeud carte --fils-libres` ; témoin, le 1 M refait sous
  le lanceur : 517 s → 421 s (époques 56–70 s → 47–54 s), validation 0,00391 → 0,00380 (dans le bruit). Réserve : la première fois, la
  carte était partagée avec l'autre entraînement, la seconde elle était libre (15,7 Go libres au lancement) ; le gain ne s'attribue pas au
  seul lanceur.

**La courbe de taille** (même recette : 8 époques, lots de 128, mêmes démonstrations v2 ; dev entier ; carte partagée) :

| taille | paramètres | exact | exact sur chemin | refus j. / inj. | précision | mot hors des faits | validation | entraînement | ms / question | mêmes requêtes |
|---|---|---|---|---|---|---|---|---|---|---|
| 02m | 245 671 | 6 768 (53,8 %) | 6 632 (77,9 %) | 2 494 / 494 | 70,6 % | 0,41 % | 0,02507 | 379 s | 9,3 | 10 015 |
| 05m | 627 079 | 8 333 (66,3 %) | 8 279 (97,3 %) | 3 138 / 119 | 89,4 % | 0,09 % | 0,00552 | 358 s | 12,2 | 12 271 |
| 1m | 1 894 279 | 8 368 (66,5 %) | 8 318 (97,7 %) | 3 156 / 93 | 89,7 % | 0,11 % | 0,00391 | 517 s | 8,3 | 12 365 |
| 5m | 6 739 975 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 147 / 107 | 89,7 % | 0,10 % | 0,00463 | 1 145 s | 11,4 | 12 341 |
| 15m | 17 489 671 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 146 / 104 | 89,7 % | 0,15 % | 0,00497 | 1 242 s (lots coupés en 2) | 25,0 (lots de 128, carte partagée avec l'entraînement du 33 M) | 12 355 |
| 33m | 39 455 239 | 8 380 (66,6 %) | 8 335 (97,9 %) | 3 158 / 98 | 89,9 % | 0,06 % | 0,00499 | 2 486 s (lots coupés en 4) | 10,6 | 12 362 |

Éditabilité du 1,9 M : 99 / 100 (le 100e suit aussi la nouvelle valeur ; même artefact du juge : l'ancienne valeur « Louis, Count of
Évreux » partage ses mots avec le sujet « Louis I, Count of Étampes »).

**La courbe casse entre 0,25 M (53,8 %) et 0,63 M (66,3 %) et est plate de 0,63 M à 39,5 M (66,3 → 66,6 %)** : le pilote atteint le
plafond de l'imitation (66,7 %) dès moins d'un million de paramètres. Les 15 M et « 33m » (39,5 M) en lots
coupés en 2 et en 4. Premier essai des 15 M
et 33 M : manque de mémoire sous la part de 0,3 de la carte (4,67 Go) en lots de 128 — d'où `--accumulation`.

## Détail

### Conception
(voir `docs/PLAN-REFLEXION.md` §9 ; résumé ici quand la section sera écrite)

### Découvertes et erreurs trouvées
1. Le calcul des relations disponibles par 28 appels de `Executeur.suivre` coûte ~80 ms par nœud sur 2wiki-tout (18 h pour le train) ;
   le même résultat en un seul passage sur les liens et les occurrences du nœud (`Disponibles.calculer`) : ~4 ms, identique sur 405 nœuds
   du train et sur tous les nœuds de la base minuscule des tests.
2. Deux chaînes qui finissent sur le même nœud (`same #175 #175`) : le premier masque exigeait deux repères différents, 16 pas sur 300
   sortaient du masque ; corrigé (deux slots différents suffisent).
3. La phrase de référence : 51,3 % de ses caractères (train) sont des noms de nœuds présents — recopiés par pointeur, jamais épelés.

### Trois trajectoires réelles (pilote 5 M v2, dev, base canonique)

Chaque action est écrite (sorte, slot a, slot b, indice de relation, intervalle de jetons) puis la requête que takalaya en tire.

1. Composée, juste. « Who is the mother of the director of film Polish-Russian War (Film)? » — actions : resolve [9, 18] → `resolve
   Polish-Russian War (Film)` → `#317 Polish-Russian War` ; follow (slot 0, director) → `#57 Xawery Żuławski (3)` ; follow (slot 1,
   mother) → `#80 Małgorzata Braunek (2)` ; answer ; phrase : « The director of Polish-Russian War is [slot 1 ← pointeur], whose mother is
   [slot 2] » rendue « The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek. »
2. Comparaison à deux chaînes, juste. « Which film has the director who was born later, El Extraño Viaje or Love In Pawn? » — resolve
   [10, 17] → `#2971 El extraño viaje` ; follow (0, director) → `#2787 Fernando Fernán Gómez (5) ; #2968 Carlos Saura (2)` ; follow (1,
   date of birth) → `#2790 28 August 1921` ; resolve [19, 22] → `#3011 Love in Pawn` ; follow (4, director) → `#3015 Charles Saunders` ;
   follow (5, date of birth) → `#3028 8 April 1904` ; compare (slot 3, slot 6) → `>` ; answer : « El extraño viaje has the director who
   was born later: … »
3. Refus sans le follow vide. « What is the award that the director of film Wearing Velvet Slippers Under A Golden Umbrella won? » — la
   référence écrit `follow #1089 award received` → `none` puis refuse ; le pilote : resolve → follow (0, director) → `#1089 Maung Wunna
   (3)` ; le slot 1 n'a pas de sortie « award received » ; refuse : « The director of Wearing Velvet Slippers under a Golden Umbrella is
   Maung Wunna, but I don't know which award Maung Wunna received. » (3 actions au lieu de 4.)

### Ce que la recopie par pointeur ne sait pas faire (trouvé en lisant les 422 phrases différentes à requêtes égales)
La plupart sont le possessif : la référence écrit « Antiochus X Eusebes' maternal grandfather », le pilote « Antiochus X Eusebes's » — la
forme dépend de la dernière lettre du nom pointé, que le vecteur du nœud (moyenne de ses jetons) ne porte pas. Le juge n'en est pas touché.
Le remède est une règle de rendu (le possessif d'un nœud rendu par takalaya, comme le monde B du code rend le texte par type), pas un réseau
plus gros. Une vraie faute aussi : « …Ziad Touma, who is Lebanon » (trois mots oubliés).

## Ce qui reste
1. Les dialogues à deux tours : `sessions` / `prefixes` non pris en charge (un second tour = un état qui continue celui du premier).
2. Le monde B des égalités (la nature des valeurs, commit 23f3a9d) : le pilote imite le monde A ; la nature serait un trait de plus du nœud.
3. Le renforcement : l'imitation atteint la politique (à 6–21 questions du plafond 66,7 %) ; la dépasser demande une autre politique ou la
   récompense de takalaya.
4. Le temps par question (11,4 ms contre 3,1 ms pour v3 optimisé) : la préparation des états en Python et `resolve` dominent (profil au
   processeur sur 512 questions : réseau 16 s, `resolve` 9,3 s, tenseurs d'entrée 4 s, séquences 2,9 s, relations disponibles 1,1 s sur
   39,5 s).
5. Le possessif rendu par règle (« Eusebes' ») ; la liste des relations encore la table de 2Wiki ; les sorties à calculer dans takalaya
   (Rust) et à tirer des règles-nœuds après la bascule V3 ; MuSiQue non mesuré.
6. Les modèles 0,2 M à 39,5 M sont dans `poc/data/modeles/pilote-*.pt` ; `pilote-5m.v1.pt` (version 1, sans sorties) ne se charge plus
   avec le code actuel (une sorte d'élément de plus).

## Commits (dépôt Cortex)
9287d9e (code et 9 tests) · e255d4b (rapport, intervalle 48) · 1c2458c (version 2 : sorties) · 19552a8 (entraînement optimisé, audit n° 2)
· 62d7a0b · 54f53a6 · c619867 · f9481b0 (accumulation) · cd8e29b · d2d726f · d12d257 · 83d7a5f · 0f17e50 (rapport et courbe) · d969602 ·
ae2d2a5 · 5b9cf1f · 22b653a (PLAN-REFLEXION §9) · et le commit de ce rapport final.
