# Plan 4 × plan 2 : le pilote de 2Wiki sans la table figée (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §2.2 (« `follow` passe par une table figée de relations de 2Wiki »), §5 point 5 (des requêtes génériques à
la place de la table), §9, §14 ; conception et mesures en §16 du même document. Code : `poc/pilote/sorties.py` (neuf), `etat.py`,
`demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`, `mesurer.py` ; tests `poc/tests/test_pilote_sorties.py` (5). Ce fichier est
tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **fini** (29–30 octobre 2026 ; travail commencé le 28, interrompu par la coupure de session vers 16 h, repris le 29 au soir).
Modèle : `poc/data/modeles/pilote-generique-1m.pt` (le pilote sans table, 1 990 799 paramètres) ; `pilote-generique-1m.v1.pt` (le premier,
au défaut de présentation, §2.6).

## Chiffres bruts

**Le pilote sans table** (`pilote-generique-1m.pt`) contre le pilote v2 qui suit la table (`pilote-calques-1m.pt`), mêmes jeux, même juge :

| mesure | v2, avec la table | **sans la table** | v1 sans table (défaut, §2.6) |
|---|---|---|---|
| dev de 2Wiki entier (12 576, monde B) : exact | 8 493 (67,5 %) | **8 367 (66,5 %)** | 7 878 (62,6 %) |
| plafond de l'imitation (la politique rejouée en actions pointées) | 8 521 (67,8 %) | 8 411 (66,9 %) | — |
| exact sur chemin (8 635) / précision quand il répond | 97,6 % / 89,1 % | 95,5 % / 88,2 % | 89,9 % / 84,9 % |
| refus justifiés / injustifiés | 2 941 / 108 | 2 768 / 324 | 2 688 / 605 |
| `dev.sachable` (8 947) exact | 8 033 (89,8 %) | 7 910 (88,4 %) | 7 461 |
| mots hors des faits / défauts d'écriture (relecture avec les noms de la table, §2.7) | 0,11 % / 15,71 % | 0,16 % / 16,12 % | — |
| éditabilité (100 faits changés, sans réentraînement) | 99 / 100 | **100 / 100** | — |
| dialogues (4 740) : second tour exact / sur chemin / refus injustifiés | 2 481 (52,3 %) / 97,6 % / 8 | 2 389 (50,4 %) / 93,0 % / 149 | — |
| 500 conversations de 20 tours : tour final / relu dans le calque / provenance citée juste | 491 / 500 / 500 (masque de la valeur notée) | **492 / 500 / 500** | — |
| questions de code : deux calques / familles à un calque | 100 / 100 · 716 / 719 | 100 / 100 · 716 / 719 | 99 / 100 · 715 / 719 |
| éléments lus par question / temps par question (carte partagée) | 108,0 / 30,4 ms | 122,7 / 16,8 ms | 123,1 / 36,9 ms |
| actions mal formées | 0 | 0 | 0 |

Les autres chiffres :

| mesure | résultat |
|---|---|
| pas `follow` non vides de la politique (dev, 27 903) exprimés en sorties génériques | **99,27 %** : 27 324 en une sortie (97,9 %), 375 en deux (une graphie puis une sortie, 1,3 %), 204 non exprimables (0,7 %) |
| même liste de valeurs que la table / même valeur en tête, autre liste | 26 888 / 436 des 27 324 |
| démonstrations du dev converties | 12 304 (la table : 12 508 ; 204 perdues, une par `follow` non exprimable) |
| démonstrations du train converties | 2Wiki 162 242 (table 167 073, 98,71 % des `follow` exprimés), tours de conversations 117 381 (119 849), tours de dialogues 67 856 (69 162) ; phrase de la référence rendue depuis les pointeurs pour chacune |
| plafond de l'imitation (la politique rejouée en actions pointées, dev entier, monde B) | **sans table 8 411 (66,9 %)**, table 8 521 (67,8 %) : les phrases converties sont identiques ; l'écart (110) vient des 204 trajectoires non exprimables |
| sorties hors table là où la politique bute (dev : 1 696 questions dont le dernier `follow` de la table rend « none ») | 66 ont une valeur par une sortie hors table ; juste 17 fois sur 75 propositions : parent sans sexe 8 / 45, alias puis carte 4 / 12, generalise 3 / 14, precise 2 / 3, dans 0 / 1 |
| éléments lus par question (moyenne, 2 000 questions du dev) | 122,6 sans table (48 sorties au plus par nœud) ; 108,5 avec la table |
| valeur notée finie à une limite de phrase (modèle v2, sans réentraînement) : 500 conversations de 20 tours | affirmations **1 000 / 1 000** (avant 999), tour final **491 / 500** (avant 490), provenance citée juste **500 / 500** (avant 499) ; 2 phrases changées sur 10 000 tours, toutes deux de la conversation 1000351 |
| bornes de longueur relevées (intervalle 48 → 64 jetons, question 96 → 128) | coût : 0 intervalle résoluble de plus sur 819 questions de code (21 044), temps de `permis` inchangé (6,1 ms contre 6,5 ms) ; questions de code refaites avec le v2 : **identiques** (0 requête ni phrase changée), 716 / 719 à un calque, 100 / 100 à deux |

## 1. De quoi on parle

**La table figée.** Sur la prose de 2Wiki, le pilote v2 (`pilote-calques-1m.pt`) suit une relation en choisissant parmi 28 noms (`director`,
`mother`, `date of birth`…) que le banc d'ingestion traduit en rôles de takalaya (`mesures.banc_extracteur.RELATIONS_TAKALAYA`). Chaque nom
cache des règles écrites à la main. Exemple réel : `follow #108 mother` (Xawery Żuławski) rend « Małgorzata Braunek (2) » parce que la table
dit « mother = un composé `parent` où le sujet est `enfant`, la valeur `mere` (strict) ou `parent` (seulement s'il n'y a aucun `mere`) », et
parce que l'exécuteur étend d'abord le nœud à ses graphies (les nœuds reliés par `alias` dans les deux sens et par `dans`, filtrés par la
ressemblance des noms), puis, s'il n'a rien, à ses noms plus longs ou plus courts (`precise`, `generalise`).

**Les sorties génériques.** Sans la table, les sorties d'un nœud sont ce que la base a pour lui (`pilote/sorties.py`) :
- chaque **rôle de lien** du nœud : `naissance` (sa date de naissance), `lieu_naissance`, `nationalite`, `alias`, `generalise`, `dans`… ;
- chaque **couple (verbe, rôle)** d'un composé où le nœud tient un rôle, écrit `tête/rôle du nœud/autre rôle`. Exemple réel : le film
  « Polish-Russian War » (#367) est le `patient` d'un composé `direct` dont l'`agent` est Xawery Żuławski : sa sortie est
  `direct/patient/agent`, et la suivre rend Xawery Żuławski (3).

Xawery Żuławski a 27 sorties ; les premières par compte : `agent` (15), `direct/agent/patient` (9), `enfant` (6), `naissance` (5),
`lieu_naissance` (4), `nationalite` (3), `epoux` (3), `parent/enfant/pere` (3)…, puis `parent/enfant/mere` (2). Suivre une sortie rend ses
valeurs de la plus comptée à la moins comptée, les graphies d'une même valeur regroupées (« Xi'an, Shaanxi (1) ; Xi'an (1) » → une valeur) ;
rien d'autre : pas d'extension aux graphies (suivre `alias` est une action du pilote), aucune préférence entre rôles.

## 2. Le détail

### 2.1 Pas 1 — les sorties, la conversion, la couverture (fait)

**Combien de sorties présenter.** Un nœud de 2Wiki en a de quelques-unes à plusieurs centaines (« United States » : 32 rôles de lien, 610
couples). Les sorties sont présentées de la plus comptée à la moins comptée, au plus K. Mesure sur le dev : la sortie que la politique veut
(celle dont la valeur en tête est la valeur de la table) est au rang < 16 dans 95,9 % des pas, < 32 dans 99,4 %, < 40 dans 99,8 %. Choix :
K = 48 (sur 2 000 questions du dev, 7 pas sur 4 400 veulent une sortie au-delà) ; coût : 122,6 éléments lus par question au lieu de 114,7
à K = 32 et de 108,5 avec la table.

**La conversion des démonstrations.** La politique écrite (`interaction_trajectoires.py`) suit la table. Chaque `follow #n R` de ses
trajectoires est rejoué en sorties génériques :
1. une sortie présentée de n qui porte R (la « carte » de R, lue dans la table : ses rôles de lien et chaque (tête, rôle du sujet, rôle de
   l'objet) de ses événements ; `director` → {`direct/patient/agent`} ; `mother` → {`parent/enfant/mere`, `parent/enfant/parent`}) et dont
   la valeur en tête est celle de la table ; les sorties strictes de la table d'abord (`parent/enfant/pere` avant `parent/enfant/parent`
   pour father — la première version les prenait dans l'ordre des comptes et choisissait le parent sans sexe 190 fois sur 2 788 ; corrigé) ;
2. sinon une **graphie** (`alias`, `generalise`, `precise`, `dans`) de n, puis une sortie de la carte depuis la graphie : deux actions ;
3. sinon la trajectoire n'est pas convertie (comptée avec sa raison).

La carte ne sert qu'à convertir et à mesurer : le pilote ne la voit jamais. Ce qui remplace chaque relation (dev, 27 699 pas convertis) :
`director` → `direct/patient/agent` (7 474) ; `date of birth` → `naissance` (4 762), `bear/patient/moment` (13) ; `father` →
`parent/enfant/pere` (2 786), `parent/enfant/parent` (2) ; `date of death` → `mort` (2 351) ; `publication date` → `publication`
(2 168) ; `country of citizenship` → `nationalite` (1 737) ; `spouse` → `conjoint/epoux/epoux` (1 066), `marry/agent/patient` (23) ;
`place of birth` → `lieu_naissance` (910), `bear/patient/lieu` (34) ; `mother` → `parent/enfant/mere` (861) ; `educated at` →
`study/agent/lieu` (123) et 4 autres couples.

**La couverture** (dev, `data/jeux/pilote/generique/dev.resume.json`) : des 30 118 pas `follow` de la politique, 2 216 rendent « none »
(sautés, comme avec la table : le masque les interdit d'avance) ; des 27 903 autres, 27 324 sont exprimés en une sortie (97,9 %), 375 en
deux (alias 118, generalise 153, precise 101, dans 3), 204 ne le sont pas (0,7 %). Les 204, par raison :
- 85 « la table mêle plusieurs sorties ou plusieurs graphies » : la valeur en tête de la table additionne les comptes de plusieurs sorties
  (`study/agent/lieu` + `graduate/agent/origine` pour educated at) ou de plusieurs graphies, et aucune sortie seule ne la met en tête ;
- 71 « la valeur vient d'une graphie que le nœud n'a pas en sortie » : la table étend le nœud par les `alias` dans les deux sens ; un
  alias ENTRANT (« john the fearless duke of burgundy » est l'alias d'un autre nœud) n'est pas une sortie du nœud ;
- 34 « la sortie de la carte est au-delà des 48 sorties présentées » ;
- 14 « la valeur est dans une sortie de la carte, pas en tête ».
Par relation : place of birth 42, father 38, country of citizenship 20, mother 20, date of death 17, place of death 17, date of birth 14,
educated at 14. Exemples réels : « Who is the mother-in-law of Lollia Paulina? » (Caligula → Claudia Antonia : la table la trouve par une
graphie de « caligula ») ; « What nationality is Anne Of Burgundy's father? » (la table additionne England (1) et France (1) sur plusieurs
graphies).

Les comptes ne sont pas ceux de la table : la table additionne les sorties et les graphies. Effets mesurés sur le dev : même liste de
valeurs 26 888 / 27 324, même tête et autre liste 436 ; l'égalité en tête (deux valeurs au même compte, qui fait refuser la politique)
diffère dans 232 pas. La décision de la politique (répondre, refuser) est gardée telle quelle.

Les conversations et les dialogues : `recall director` de la politique relit, sans la table, le fait le plus récent dont la relation est
une sortie de la carte de director (les faits du tour portent le nom de la sortie suivie, `direct/patient/agent`) ; la clé d'un fait
présenté au réseau commence par le nom de sa sortie (« direct patient agent : Polish-Russian War »). Conversations du dev : 9 851 tours
convertis (la table : 9 972), phrase de la référence rendue depuis les pointeurs pour chacun.

**Ce que le réseau voit, sans la table** : aucun élément de relation de la table (la table présentait ses 28 relations comme éléments à
chaque état, et le sac de relations de chaque nœud) ; un nœud porte ses sorties (chacune un élément, son nom en jetons : « direct patient
agent », « lieu naissance ») et, comme second nom, la sortie par laquelle il a été atteint. Le réseau, les sortes d'action, le masque, la
phrase, les natures du monde B (un trait) sont ceux du v2.

### 2.2 Pas 2 — la valeur notée finit à une limite de phrase (fait)

**Le défaut** : `note` désigne deux intervalles de la question, la clé et la valeur ; rien ne contraignait la fin de la valeur. Conversation
1000351 du dev, tour 1 : « My favourite film is You'Ve Got To Walk It Like You Talk It Or You'Ll Lose That Beat. » ; le pilote v2 notait
« You'Ve Got To Walk It Like You Talk It Or You » (coupé devant « 'Ll ») ; au tour 20 il relisait ce fait et écrivait « (y:ou told me at turn
1) » — le seul défaut de provenance des 500 conversations.

**La règle** (`Etat.fins_de_valeur`, déterministe) : la valeur ne peut finir que sur un jeton suivi d'une limite de phrase ou de syntagme
(« . », « , », « ; », « : », « ! », « ? ») ou sur le dernier jeton. Dans cette question, la seule fin permise est « Beat » ; « You » (suivi de
« ' ») ne l'est pas. Le pilote (`_decider`) ne propose que les débuts qui ont une fin permise à moins de 64 jetons, puis ces fins ;
l'entraînement applique le même masque aux démonstrations qui portent la liste (`fins2`). Les 1 112 valeurs notées des conversations du
dev finissent toutes devant le « . » final : la règle n'en exclut aucune.

**La mesure** (modèle v2 inchangé, seule la règle ajoutée ; `pilote.calques-1m.note.conversations.jsonl`) : 2 phrases changent sur les
10 000 tours, les deux de la conversation 1000351 : au tour 1, « Noted: your favourite film is You'Ve Got To Walk It Like You Talk It Or
You'Ll Lose That Beat. » ; au tour 20, « Your favourite film is You'Ve Got To Walk It Like You Talk It Or You'Ll Lose That Beat (you told me at
turn 1). The director of You've Got to Walk It Like You Talk It or You'll Lose That Beat is Peter Locke. » Affirmations 1 000 / 1 000, tour
final exact 491 / 500 (la politique : 492), relu 500 / 500, provenance citée juste 500 / 500.

### 2.3 Pas 3 — les bornes de longueur (fait)

`QUESTION_MAX` (les jetons de la question lus par le réseau) était 96, `ETENDUE_MAX` (les jetons d'un intervalle désigné) 48. Mesures sur la
base de code (`code-et-tests.rkyv`, 8 095 noms distincts de calques) : le nom le plus long fait 44 jetons
(`test_chaque_fichier_ecrit_par_les_seules_regles_a_le_sens_et_le_texte_d_unparse`), 6 noms dépassent 32 jetons, aucun 48 ; la question de
code la plus longue fait 95 jetons (train : 82). Les bornes ne bloquaient donc encore aucun nom de cette base, à 1 et 4 jetons près.

Relevées à 64 et 128 (la table des positions en a 160). Coût : sur les 819 questions de code du dev et du test, `Etat.permis` (que domine
le calcul des intervalles résolubles) au premier pas et après le premier `resolve` : 21 044 intervalles résolubles dans les deux cas, 6,1 ms
par question à 64 contre 6,5 ms à 48 (même processus, mesures alternées : bruit). La séquence ne change pour aucune question existante.
Questions de code refaites avec le v2 : identiques (0 requête ni phrase changée sur 819) ; familles à un calque 716 / 719, deux calques
100 / 100.

Le seul échec du v2 qui n'est pas un échec de la politique (« What are the parameters of `test_chaque_fichier_…_d_unparse` (defined in
`poc/tests/test_code_python_rendu_regles.py`)? », 95 jetons) ne vient pas des bornes : le nom (44 jetons) et la question tiennent dedans ;
le pilote résout « texte » (un mot du nom entre deux « _ ») ; la question est plus longue que toutes celles de l'entraînement (82 au plus).

### 2.4 Le plafond de l'imitation sans table (fait)

La politique rejouée en actions pointées (les démonstrations du dev, `mesurer.py politique --generique`), sa phrase rendue depuis les
pointeurs, même juge, oracle du monde B : sans table 8 411 exactes (66,9 %), exact sur chemin 97,1 %, refus 2 947 (tous justifiés),
précision 87,4 % ; la table dans les mêmes conditions : 8 521 (67,8 %), 98,3 %, 2 983, 88,8 %. Les 12 304 phrases converties sont celles
de la politique, caractère pour caractère ; les 110 exactes perdues sont parmi les 204 trajectoires dont un `follow` n'est pas exprimable
(§2.1). C'est le plafond d'un pilote qui imite cette politique sans la table.

### 2.5 Les sorties hors table apportent-elles des réponses justes ? (mesure sur la base, sans modèle)

Sur le dev, 1 696 questions à une chaîne (compositional, inference) que la politique ne réussit pas butent au dernier pas : le dernier
`follow` de la table rend « none ». Pour chacune, ce que rendent les sorties que la table ne lit pas : (a) les sorties non strictes de sa
carte — `parent/enfant/parent`, un parent sans sexe, pour father et mother ; (b) une graphie (`alias`, `generalise`, `precise`, `dans`)
puis une sortie de la carte, au-delà de ce que la table atteint ; la valeur en tête est jugée par `interaction_mesurer.juger`.

1 630 n'ont rien ; 66 ont au moins une valeur ; 75 propositions, 17 justes :
- parent sans sexe 8 justes sur 45 : il rend souvent l'autre parent. Exemple réel : « Who is the father of the director of film Lila &
  Eve? » → « Louise Davis Stone » (attendu Chuck Stone) ; juste : « Who is the paternal grandmother of Alix, Countess Of Eu? » → « alice
  d'aubigny » ;
- alias puis carte 4 / 12 (« Where was the performer of song Suicide Social born? » → « Alençon, Orne » ; faux : « Who is the paternal
  grandfather of Chlothar Iii? » → « Chlothar ») ; generalise 3 / 14 (« Who is Ferdinand I Of The Two Sicilies's paternal grandfather? » →
  « Philip V of Spain » ; faux : « … Prince Carlos Of Bourbon-Two Sicilies … » → « Juan Manuel, Prince ») ; precise 2 / 3 ; dans 0 / 1.

Conclusion de la mesure : sur cette base, les sorties hors table répondent à au plus 17 questions de plus (si chaque fois la bonne
proposition était choisie), et 58 des 75 propositions sont fausses : les prendre sans autre signal ferait plus de fausses réponses que de
justes. Elles faisaient gagner le marcheur quand il les choisissait lui-même par apprentissage ; ici la
politique imitée ne les emploie pas au-delà de la table (les graphies servent seulement là où la table les suivait déjà : 375 pas du dev).

### 2.6 Le premier pilote sans table (v1) et son défaut : deux sorties, un seul vecteur (fait, remplacé)

**L'entraînement** (`pilote-generique-1m.v1.pt`, 1 990 799 paramètres, d 128, 4 couches — la taille et la recette du v2) : 367 445
démonstrations (2Wiki sans table 162 242, tours de conversations 117 381, tours de dialogues 67 856, code 3 885 × 6), 3 154 de
validation, 8 époques de ≈ 195 s, meilleure validation à l'époque 7 (0,00925). Un premier lancement a saturé la mémoire (les 367 445
démonstrations chargées d'un coup : 13,7 Go dans le processus principal, recopiés page par page dans chacun des 8 ouvriers du
compactage ; échange plein, 62 / 63 Go) ; il a été arrêté, et `entrainer.py` compacte maintenant fichier par fichier (mêmes lots).

**La mesure du dev** (12 576 questions, monde B) : exact 7 878 (62,6 %) contre 8 493 (67,5 %) pour le v2 ; exact sur chemin 89,9 %
(97,6 %) ; refus injustifiés 605 (108) ; défauts d'écriture 72,8 % (15,7 %). Code : deux calques 99 / 100, dev 545 / 547, test 270 / 272.

**La cause, lue sur les réponses perdues** (707 questions justes pour le v2 et fausses pour le v1) : « When did John V, Prince Of
Anhalt-Zerbst's father die? » → `follow #845 parent/pere/enfant` (les ENFANTS de John V) au lieu de `parent/enfant/pere` (son père),
puis « I don't know » ; « Who is Edward De Vere, 17Th Earl Of Oxford's paternal grandfather? » → même erreur. Le réseau lit le nom d'un
élément comme la MOYENNE des vecteurs de ses jetons : « parent enfant pere » et « parent pere enfant » ont les mêmes jetons, donc le même
vecteur ; de même `direct/patient/agent` (le réalisateur d'un film) et `direct/agent/patient` (les films d'un réalisateur). Le réseau ne
pouvait pas les distinguer ; le défaut était dans ma présentation, pas dans les démonstrations.

**La correction** (`etat.jetons_de_sortie`) : une sortie `tête/rôle/autre` est présentée en deux noms, chacun sa projection — le nom
« tête rôle du nœud » et le second nom « autre rôle » : `parent/enfant/pere` → (« parent enfant », « pere »), `parent/pere/enfant` →
(« parent pere », « enfant ») ; de même dans l'élément d'historique d'un `follow`. Le second nom d'un nœud atteint est « tête rôle qu'il y
tient » (« parent pere » : atteint comme père) ; la clé d'un fait de conversation commence par « tête rôle du sujet » (« direct patient :
Polish-Russian War »). Démonstrations refaites, pilote réentraîné (v2 sans table, §2.7).

### 2.7 Le pilote sans table corrigé : les mesures (fait)

**L'entraînement** (`pilote-generique-1m.pt`) : la recette du v2 sur les démonstrations refaites (2Wiki 162 246, tours de conversations
117 381, tours de dialogues 67 856, code 3 885 × 6 ; 3 154 de validation), 8 époques de ≈ 173 s, meilleure validation à l'époque 7
(0,00752 ; le v1 : 0,00925).

**Le dev de 2Wiki** : 8 367 exactes (66,5 %), à 44 du plafond de sa propre politique (8 411) ; le v2 est à 28 du sien (8 493 contre
8 521). Les questions perdues sur le v2 : 221, dont 102 dont la trajectoire n'est pas exprimable sans la table (§2.1 : la table trouvait la
valeur par un alias entrant ou en additionnant plusieurs sorties ; exemple réel « Where was the husband of Christiane Kubrick born? » — le
pilote suit `conjoint/epoux/epoux` jusqu'à Stanley Kubrick, qui n'a pas de lieu de naissance à lui, et refuse) et 119 erreurs du réseau
(87 refus, 32 réponses fausses ; exemple : « Who is the child of the director of film Deadlines (Film)? » → `parent/pere/enfant` de Ludi
Boeken → « Boeken »). Gagnées : 95 (73 que le v2 refusait, 22 où il se trompait). Les refus injustifiés montent de 108 à 324 : le réseau
refuse quand la sortie voulue est absente du nœud alors que la politique, avec la table, la trouvait sur une graphie.

**L'artefact des défauts d'écriture** : la relecture de fidélité (`interface_verifier`) compte les mots de relation de la phrase
(« director ») contre les relations des faits lus ; sans la table, ces relations s'appellent `direct/patient/agent`, et chaque « director »
d'une phrase juste était compté « relation répétée » (4 469 fois) : 72,96 % de défauts. Relue avec, pour chaque fait, le nom de la relation
de la table que sa sortie porte (`mesurer.py relire`, la carte ne sert qu'à mesurer) : 16,12 % (v2 : 15,71 %), mots hors des faits 0,16 %
(0,11 %). L'exactitude n'est pas touchée. Le même artefact gonfle « fait relu » dans la mesure des dialogues (54 %) ; non relue.

**Les sorties hors table dans les réponses du pilote** (dev, par question ; une question peut tomber dans deux classes) :
- passe par une graphie (`alias`, `generalise`, `precise`, `dans`) : 511 questions, 183 exactes, 152 refus ; 15 exactes que le v2 ratait,
  45 que le v2 réussissait et lui non. Exemple juste : « Who is Henriette Of France (1727–1752)'s maternal grandfather? » → `parent/enfant/
  mere`, `alias`, `parent/enfant/pere` → « King Stanisław Leszczyński » ;
- passe par `parent/enfant/parent` (un parent sans sexe) : 23 questions, 5 exactes (3 que le v2 ratait). Exemple faux : « Who is Elizabeth Of
  Pomerania's father-in-law? » → « Elizabeth of Bohemia » (la mère) ;
- passe par une sortie hors de toute carte (`possession`, `swim/patient/lieu`, `pere` comme lien…) : 97 questions, 4 exactes, 52 refus.
  Exemple juste par hasard : « Where does Chris Warren (Rugby League)'s father work at? » → `swim/patient/lieu` → « Nine Network ».
Au total, les sorties hors table apportent une vingtaine de réponses justes que le v2 n'avait pas, et le pilote en perd davantage sur les
mêmes chemins (62). La mesure sur la base seule (§2.5 : 17 justes sur 75 propositions) disait déjà que ces rôles, sans autre signal,
mènent plus souvent à une valeur fausse qu'à la bonne.

**Les autres mesures** : éditabilité 100 / 100 (chaque fait changé est suivi ; la valeur changée par `changer_valeur_generique` : le lien
ou le composé de la sortie lue, sur le sujet seul) ; dialogues : second tour 2 389 (50,4 %), sur chemin 93,0 %, refus injustifiés 149
(v2 : 2 481, 97,6 %, 8) ; 500 conversations : tour final 492 / 500 (la politique : 492), relu 500 / 500, provenance citée juste 500 / 500,
affirmations 1 000 / 1 000 ; code : 100 / 100 à deux calques, 716 / 719 à un calque (les mêmes 3 échecs). Le temps par question (16,8 ms
contre 30,4 ms) ne se compare pas : la carte et le processeur étaient partagés différemment.

## 3. Ce qui reste

- **Les trajectoires que la table résout et les sorties non** (204 au dev, 0,7 % des `follow`) : un alias ENTRANT (« X est l'alias de
  Y ») n'est pas une sortie de X ; takalaya pourrait présenter les liens entrants d'un rôle comme sorties (`alias←`) — non fait, il faudrait
  aussi une politique qui les emploie.
- **Les refus injustifiés** (324 contre 108) : le pilote imite une politique dont les comptes viennent de la table (sommes de sorties et
  de graphies) ; les démonstrations gardent sa décision même quand les comptes génériques diffèrent (égalité en tête différente dans 232
  pas du dev). Une politique réécrite sur les sorties génériques (ses égalités et ses refus calculés sur ce que le pilote voit) est la
  suite logique ; le renforcement en est une autre.
- La mesure des dialogues relue avec les noms de la table (l'artefact « fait relu ») ; les 100 fiches de provenance du test (c) non refaites
  pour ce modèle (la provenance citée des conversations est 500 / 500).
- La présentation en deux noms n'est appliquée qu'à la prose ; les sorties de la base de code (`résultat_de_test/test/verdict`) gardent un
  seul nom (aucune paire de sorties de même mots n'y a été vue en défaut).

## 4. Les commits

- `3e90be0` — `sorties.py`, conversion générique, masque de la valeur notée, bornes 64 / 128, tests (5), PLAN-REFLEXION §16.1–16.3.
- `d76b344` — plafond sans table, démonstrations du train, sorties hors table mesurées sur la base.
- `c9c54e3` — entraînement compacté fichier par fichier.
- (commit suivant) — rapport §2.6 (le v1 et son défaut).
- le commit de la présentation en deux noms (`etat.jetons_de_sortie`, `modele.deux_noms`, test 6).
- le commit final — `mesurer.py relire`, rapport §2.7, PLAN-REFLEXION §16.4–16.6.
