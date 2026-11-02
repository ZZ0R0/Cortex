# Tuteurs G5 — texte, lecture et cohérence des faits (2 novembre 2026)

Agent G5 de `docs/PLAN-TUTEUR.md` §7 : cas du texte 1, 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 23, 24. Code : `poc/tuteurs/g5_texte_lecture.py`
(les tuteurs), `g5_texte_lecture_donnees.py` (les valeurs que la base a pour chaque fait), `g5_texte_lecture_banc.py` (mesure des tuteurs
de valeur), `g5_texte_lecture_lecture.py` (comptes du train et mesure des tuteurs de lecture) ; tests `poc/tests/test_tuteurs_g5_texte_lecture.py`
(16 tests). Mesures : `poc/data/mesures/tuteurs/texte-<n>.json`, plus `texte-g5-coherence-combinee.json` et `texte-23-valeurs-en-base.json`.
Base lue : `poc/data/takalaya/2wiki-contextes.rkyv`, en mmap (`takalaya.Archive.open`), jamais réécrite.

## 0. De quoi on parle, puis les chiffres bruts

Un **tuteur** rend, à un pas de la lecture, une liste fermée d'options avec un score. Exemple réel (cas 2) : dans la phrase « Ernest I,
Prince of Anhalt-Dessau (died Dessau, 12 June 1516), was a German prince », pour la paire (Ernest I, « 12 June 1516 »), le tuteur rend
`[date of death 0,999]` — une option au lieu des 28 relations du schéma.

- **Couverture à k** : part des exemples où la bonne option est dans les k premières. « 97,2 / 99,9 / 99,9 » = à 1 / à 5 / à 20.
- **Taille** : nombre médian d'options offertes.
- **Témoin** : la liste sans le tuteur. Pour les tuteurs de valeur (14 à 18, 23, 24), le témoin est « toutes les valeurs que la base a écrites
  pour ce sujet et cette relation, rangées par compte » — c'est exactement la lecture stricte du banc d'ingestion (`banc_extracteur.py`,
  « juste et lu »). Pour les tuteurs de lecture, chaque témoin est défini à sa ligne.
- **Gagnés / perdus** (tuteurs de valeur) : faits où le tuteur met la bonne valeur en tête et pas le témoin, et l'inverse.

Les tuteurs de valeur sont mesurés sur la moitié « mesure » (questions de rang impair du dev de 2Wiki) ; leurs constantes ont été réglées sur
l'autre moitié (rang pair). Les tuteurs à comptes (cas 2, 3, 5) comptent sur le train de 2Wiki privé des paragraphes dont le titre est aussi
un titre du dev (122 302 phrases sautées), et se mesurent sur le dev entier.

| cas | tuteur | exemples | tuteur à 1 / 5 / 20 | taille | témoin à 1 / 5 / 20 | taille témoin |
|---|---|---|---|---|---|---|
| 1 | nœud désigné par une mention | 9 751 | 97,6 / 98,2 / 98,2 | 1 | 97,5 / 98,2 / 98,2 | 1 |
| 1 | … dont plusieurs candidats | 773 | 85,4 / 92,9 / 93,0 | 2 | 84,6 / 92,8 / 93,0 | 2 |
| 2 | relation entre deux entités lues | 25 351 | 88,1 / 93,0 / 93,0 | 1 | 26,7 / 54,6 / 98,0 | 28 |
| 3 | relation demandée par une question | 12 576 | 97,2 / 99,9 / 99,9 | 2 | 38,2 / 59,1 / 99,3 | 34 |
| 4 | référent d'un pronom (faits) | 1 489 | 94,2 / 97,0 / 97,8 | 4 | 1,8 / 52,2 / 94,7 | 6 |
| 4 | … échantillon tiré au hasard, lu | 40 | 95,0 / 95,0 / 95,0 | 7 | 0,0 / 35,0 / 85,0 | 9 |
| 5 | format d'une date | 8 056 | 71,2 / 98,0 / 98,0 | 4 | 43,9 / 100 / 100 | 5 |
| 5 | … avec un style de document | 843 | 88,5 / 96,7 / 96,7 | 3 | 41,2 / 100 / 100 | 5 |
| 14 | cohérence des dates | 6 980 | 96,1 / 98,7 / 98,8 | 1 | 96,0 / 98,7 / 98,8 | 1 |
| 15 | cohérence des lieux | 1 923 | 85,8 / 94,3 / 94,3 | 1 | 85,2 / 94,3 / 94,3 | 1 |
| 16 | cohérence des types | 14 652 | 94,1 / 97,9 / 97,9 | 1 | 93,8 / 98,0 / 98,0 | 1 |
| 17 | unicité | 6 687 | 95,3 / 98,0 / 98,0 | 1 | 94,9 / 98,0 / 98,0 | 1 |
| 18 | relations inverses | 2 717 | 89,7 / 96,3 / 96,4 | 2 | 88,5 / 96,3 / 96,4 | 1 |
| 19 | même nom dans un document | 5 858 | 99,9 / 99,9 / 99,9 | 2 | 0,1 / 0,1 / 0,1 | 1 (35,6 % vides) |
| 23 | négation (60 phrases lues) | 60 | 90,0 / 100 / 100 | 2 | 83,3 / 83,3 / 83,3 | 1 |
| 24 | sources en désaccord | 14 652 | 94,0 / 98,0 / 98,0 | 1 | 93,8 / 98,0 / 98,0 | 1 |
| — | cohérence combinée (14–18, 23, 24) | 14 652 | 94,5 / 97,9 / 97,9 | 1 | 93,8 / 98,0 / 98,0 | 1 |

Ce que le tableau dit, en une phrase par famille :
- **Lecture** (2, 3, 4, 19) : le tuteur réduit la liste de 28 à 34 options à 1 ou 2, et met la bonne en tête 88 à 99,9 fois sur 100.
- **Cohérence des valeurs** (14 à 18, 24) : la base n'a souvent qu'une valeur (taille médiane 1), donc la couverture bouge peu sur l'ensemble ;
  le gain se lit sur les faits à plusieurs valeurs (4 012 dans la moitié mesure) : 82,1 % → 84,6 % pour le combiné, et sur les 904 faits où
  le témoin lit une valeur fausse en tête : le combiné en corrige 135 et en casse 43 (+92 net ; +81 sur la moitié de réglage).

## 1. Les données communes

**Les valeurs de chaque fait** (`g5_texte_lecture_donnees.py`, `poc/data/tuteurs/g5_texte_lecture/valeurs_dev.jsonl`, 31 120 lignes, 3 s à
2 processus). Pour chaque fait de preuve du dev, la première moitié du verdict du banc est rejouée : résolution du sujet, extension aux
alias, faits du rôle ; chaque valeur trouvée garde son compte, si elle est la bonne (règles du banc), l'événement qui la porte et les
articles d'où vient l'événement (`provenance`). Contrôle : le verdict strict recalculé sur ces listes est celui du banc canonique8 pour
28 474 des 28 543 « écrit juste » (69 écarts : les branches « forme courte » et « générique » du banc, non rejouées).

**Le lecteur** (`LecteurTakalaya`) lit dans la base, pour chaque nœud : sa nature (date, pays, lieu, organisation, distinction, œuvre,
personne), son genre, l'année d'une date, les pays d'un lieu (liens `dans` sur deux étages), les valeurs d'une relation. Deux décisions
prises en mesurant :
- **la nature ne prend que les signaux forts** (date, table des pays, tête du nom, premier mot titre de personne « king », « princess »).
  Les deux autres signaux de `Executeur.nature` sont faux sur les lieux : l'ingestion écrit des naissances sur des villes (« moscow »,
  « denver ») et des liens `identite` de ville à personne (« nice →identite→ edmond t. gréville ») ; avec eux, 225 lieux de naissance ou de
  mort justes sortaient comme « personnes », 74 encore avec `identite` seul ;
- **le genre exige deux voix contre zéro, ou trois contre une** : l'ingestion met parfois `pere` pour `mere` (« hiroo johar », mère de Karan
  Johar, a des voix des deux côtés).

## 2. Les tuteurs de valeur

Le pas : un lecteur cherche la valeur d'une relation pour un sujet. La liste brute = les valeurs que la base a écrites, avec leur compte.

### 2.1 Cas 16 — la cohérence des types

**De quoi on parle.** L'objet de `director` est une personne, celui de `place of birth` un lieu, celui de `date of death` une date ; un
père est un homme, une mère une femme. Une valeur d'une autre nature sort de la liste ; une nature inconnue reste ; à compte égal, la nature
attendue passe devant l'inconnue (+0,5, réglé : +63/−30 avec, +29/−15 sans, sur la moitié de réglage). Tolérances lues sur le dev : un lieu de
mort ou d'inhumation peut être une organisation (« westminster abbey »), une nationalité une région (« western france »).

**Cas concret.** William II of Dampierre, mother : la base a `guy ii` (1) et `mathilde of bourbon` (1). `guy ii` a le genre « m » (il est
`pere` dans des événements `parent`) → il sort. Témoin : [guy ii 1, mathilde of bourbon 1] (égalité, la mauvaise d'abord) ; tuteur :
[mathilde of bourbon 1,0]. Attendu : Mathilde of Bourbon.

**Mesure.** 94,1 % à 1 contre 93,8 % ; gagnés 65, perdus 23. Sur les 14 652 faits, 16 valeurs justes sont retirées, toutes par une nature
ou un genre lus faux : « albert band » lu organisation (tête « band »), « orson welles magic show » et « rachael yamagata ep » lus œuvre,
« sicily » (pour « Princess Luisa Carlotta of Naples and Sicily ») lu pays, « hiroo johar » (mère) lue homme. Avant la règle du premier mot,
« king william iv united kingdom » était lu pays (tête « kingdom ») et sortait des pères.

### 2.2 Cas 14 — la cohérence des dates

**De quoi on parle.** Une date ou une parenté qui contredit un autre fait daté du sujet est marquée (gardée, rangée en dernier) :
naissance ≤ mort ≤ naissance + 120 ans ; un parent naît au moins 12 ans avant l'enfant ; une œuvre sort au moins 10 ans après la
naissance de son réalisateur. Le tuteur ne marque que s'il reste une valeur non contredite ET datée : quand toutes les valeurs contredisent
l'autre fait, c'est l'autre fait qu'il faut soupçonner.

**Cas concret.** John, King of England (né le 24 décembre 1166 selon la base), mother : la base a `henry` (1) et `eleanor of aquitaine` (1).
`henry` (une forme courte qui collecte des Henry) a pour naissance lue 1496, postérieure à 1166 − 12 → marqué ; Eleanor née en 1122 est
cohérente. Témoin : [henry 1, eleanor of aquitaine 1] ; tuteur : [eleanor of aquitaine 1,0, henry 0,0001]. Attendu : Eleanor of Aquitaine.

**Mesure.** Sur 6 980 faits (dates, père, mère, enfant) : 96,1 % contre 96,0 %, gagnés 13, perdus 5. La première version marquait aussi une
valeur seule : elle perdait 63 naissances justes (Fritz Lang, né en 1890, a pour « enfant » Gustaf Gründgens, né en 1899, dans la base).
**Le signal utile est ailleurs** : 65 faits de date ont une contradiction sans alternative, et dans les 65 la date en tête est la bonne —
c'est l'autre fait (31 « enfants », 30 « parents » trop jeunes ou trop vieux) qui est faux. Le tuteur des dates est donc un détecteur de
parentés fausses (`contradictions_sans_alternative`), à brancher sur la consolidation de l'ingestion.

### 2.3 Cas 15 — la cohérence des lieux

**De quoi on parle.** Un lieu qui partage un pays avec les autres faits du sujet (nationalité, autres lieux) passe devant : compte × 1,5.
Pays d'un lieu = lui-même s'il est un pays, sinon ses englobants par les liens `dans` (`vienna →dans→ austria`). Restreint aux personnes :
pour un film, `country of origin` se lit par les mêmes liens que la nationalité, le « contexte » serait la valeur elle-même.

**Cas concret.** François Girard, country of citizenship : la base a `france` (2), `canada` (2), `french-` (1), `kafka` (1) ; ses lieux
(Québec) donnent le pays du contexte {canada 3, quebec 3} → canada × 1,5. Témoin : [france 2, canada 2, …] ; tuteur : [canada 3, france 2,
…]. Attendu : Canadian.

**Mesure.** 85,8 % contre 85,2 % (1 923 faits), gagnés 11, perdus 1. Punir le désaccord (× 0,5) perdait plus qu'il ne gagnait au réglage
(+10/−13) : les émigrés (Frank Capra, né en Italie, américain).

### 2.4 Cas 17 — l'unicité

**De quoi on parle.** Une relation à une seule valeur (père, mère, dates et lieux de naissance et de mort, inhumation) : les graphies d'une
même valeur sont regroupées et leurs comptes additionnés (`meme_nom_a_peu_pres` du banc ; deux dates de même année dont l'une moins
précise). Le **conflit** est levé quand le deuxième groupe pèse au moins la moitié du premier.

**Cas concret.** Myra, place of birth : `los angeles` (1), `los angeles california` (1) → un groupe de compte 2. Attendu : California
(juste par `los angeles california`). Témoin : `los angeles` en tête (faux pour le banc) ; tuteur : le groupe en tête.

**Mesure.** 95,3 % contre 94,9 %, gagnés 28, perdus 2. **Le conflit sépare bien** : levé sur 516 faits, dont 199 ont une valeur fausse en
tête (38,6 %) ; non levé sur 6 171, dont 115 (1,9 %). 63 % des erreurs sont dans les 7,7 % de faits signalés.

### 2.5 Cas 18 — les relations inverses

**De quoi on parle.** Deux faits donnent une relation : le mari de la mère est le père, l'enfant du père est un frère, l'autre parent d'un
enfant est un conjoint. Score = compte direct + 0,5 par chemin ; une valeur que seul l'inverse donne entre à 0,5 par chemin.

**Cas concret.** William II of Dampierre, mother : l'inverse (le conjoint du père Guy II, la mère des frères) donne {adèle of dreux 1,
isabella of villehardouin 1, mathilde of bourbon 1, guy ii of dampierre 1}. Tuteur : [mathilde of bourbon 1,5, guy ii 1,0, adèle of dreux
0,5, …] ; témoin : [guy ii 1, mathilde of bourbon 1].

**Mesure.** 89,7 % contre 88,5 % (2 717 faits de parenté), gagnés 35, perdus 1. **Vérification par l'inverse** : quand la valeur lue en tête
est confirmée par un chemin inverse, elle est juste 952 fois sur 1 001 (95,1 %) ; contredite par un inverse qui donne autre chose, 373 sur
481 (77,5 %) ; sans inverse, 1 079 sur 1 235 (87,4 %). Sur les 101 faits de parenté « non écrit » de la moitié mesure, l'inverse rattrape
18 des 88 dont l'objet est résolu.

### 2.6 Cas 23 — la négation, côté base

Sur les 21 229 valeurs lues pour les faits de la moitié mesure, **2 seulement** viennent d'un événement nié (`polarité: non`), et aucune
n'en vient seulement : le tuteur qui retire les faits niés ne change rien sur 2Wiki (`texte-23-valeurs-en-base.json`). La mesure du cas 23 est
donc faite à la lecture (§3.6).

### 2.7 Cas 24 — les sources en désaccord

**De quoi on parle.** Chaque valeur porte les articles d'où viennent ses événements (`provenance`) ; celle que dit l'article du sujet
passe devant (+1, réglé : +0,5 / +1 / +2 / +100 donnent +16 / +20 / +20 / +16 net au réglage).

**Cas concret.** The Iron Man (le serial de 1923), director : `shane black` (3, articles « Iron Man 3 », « Shane Black »), `jay marchant`
(3, article « The Iron Man (serial) »), `jon favreau` (1). Témoin : [shane black 3, jay marchant 3, …] ; tuteur : [jay marchant 4, shane
black 3, …]. Attendu : Jay Marchant.

**Mesure.** 94,0 % contre 93,8 %, gagnés 39, perdus 16. Les chiffres qui portent le cas : des 21 229 valeurs, 9 056 n'ont pas de provenance
(liens de profil : les dates, les nationalités), 11 044 viennent de l'article du sujet (justes : 8 361, 76 %), 1 129 d'autres articles
(justes : 216, 19 %). 514 faits ont deux valeurs venues d'articles disjoints (« selon A … selon B »).

### 2.8 La cohérence combinée

Types (filtre), négation, dates et lieux (facteurs), source (+1), inverses (+0,5 par chemin), unicité (regroupement). 94,5 % contre 93,8 %
(moitié mesure), 84,6 % contre 82,1 % sur les faits à plusieurs valeurs ; gagnés 135, perdus 43 (réglage : 133 / 52). Des 294 « écrit
faux » de la moitié mesure, 3 seulement sont écartés (liste vide) : **un « écrit faux » a presque toujours une seule valeur, de la bonne
nature, sans autre fait pour la contredire** — la cohérence ne le voit pas.

## 3. Les tuteurs de lecture

### 3.1 Cas 3 — la relation demandée par une question

**De quoi on parle.** Les mots de la question, noms propres retirés (un mot à majuscule qui n'est pas le premier), → relations, par un
classeur de Bayes appris sur les 167 454 questions du train. La liste garde les relations au-dessus de 1 %.

**Cas concret.** « What is the award that the director of film Wearing Velvet Slippers Under A Golden Umbrella won? » → [award received 1,0]
(attendu : director et award received). Échec typique : « Who is the mother of the director of film Polish-Russian War (Film)? » →
[date of death 0,47, date of birth 0,34, spouse 0,08, director 0,06, mother 0,05] : chaque question à plusieurs relations ajoute tous ses mots
à chacune, et « date of death » a vu « mother » et « director » dans « When did the mother of the director … die? ».

**Mesure.** 97,2 % à 1 (une relation demandée en tête), taille 2, contre 38,2 % et 34 relations. Toutes les relations de la question dans
les 2 premières : 79,4 % (comparaison 99,9 %, compositionnelle 77,2 %, pont-comparaison 62,2 %).

### 3.2 Cas 2 — la relation entre deux entités lues

**De quoi on parle.** Une phrase et deux entités → la relation. Les natures lues dans la base donnent un a priori (une relation hors du schéma
des deux natures × 0,01) ; un classeur de Bayes sur les mots de la phrase et la **place de l'objet** (le mot juste avant lui, et pour une date
son rang parmi les années de la phrase) départage. Comptes : 182 869 phrases porteuses du train.

**Cas concret.** « Ernest I, Prince of Anhalt-Dessau (died Dessau, 12 June 1516), was a German prince », (Ernest I, 12 June 1516) →
[date of death 0,999]. Échec : « Maung Wunna was a two-time Myanmar Motion Picture Academy Awards-winning Burmese director » → [country of
citizenship 0,97, spouse 0,02] pour (Wunna, Myanmar Motion Picture Academy Awards) : « Burmese » et la nature inconnue de l'objet tirent vers
la nationalité.

**Mesure.** 88,1 % à 1, présent 93,0 %, taille 1, contre 26,7 % et 28 relations. Ablations : natures seules 53,9 % (taille 8), mots seuls
86,9 % ; filtre dur par les natures 85,4 % (réglage), a priori 88,0 %. Sans les traits de place, 71,3 % (date of death 43 % juste à 1 :
naissance et mort sont dans la même parenthèse) ; avec, date of death 98,1 %. Faibles : child 0 / 78, producer 0 / 40, sibling 2 / 82,
employer 8 / 102, place of burial 11 / 102.

### 3.3 Cas 5 — le format d'une date

**De quoi on parle.** Le format dans lequel une phrase écrit la date d'un fait (« J Mois AAAA », « Mois J, AAAA », « Mois AAAA », « AAAA »…),
compté par (relation, style du document) au train ; le **style** = le format à jour le plus fréquent des autres dates du même paragraphe.
Seuls les formats de précision ≤ celle de la valeur sont offerts.

**Cas concret.** Ernest I, date of death, valeur au jour, pas de style → [J Mois AAAA 0,62, Mois J, AAAA 0,36, AAAA 0,01, …]. Attendu :
J Mois AAAA.

**Mesure.** 71,2 % à 1 contre 43,9 % ; avec un style (843 phrases) 88,5 % contre 41,2 %. Les nombres hors dates ne sont pas mesurés : 2Wiki n'a
aucune relation numérique.

### 3.4 Cas 1 — le nœud désigné par une mention

**De quoi on parle.** Une entité-pont O (objet d'un fait, sujet du suivant) est lue dans l'article du sujet S ; l'attendu est le nœud de
l'article de O (sa clé, avec la parenthèse) et ses alias. Candidats = la résolution du banc et les clés homonymes. Score : 10 par voisin du
candidat que le paragraphe de S nomme (entités de S et noms propres résolus), +5 si le candidat est un article, −50 pour la forme courte
partagée (le nœud où l'ingestion range les mentions des homonymes) quand un article homonyme est candidat.

**Cas concret.** « Julia » lu dans l'article de « Cornelia » → [julia (daughter of caesar) 75, julia (mother of mark antony) 25, julia (wife of
sulla) 15, julia −10]. Le témoin (ordre de la résolution) met `julia`, la forme courte, en tête.

**Mesure.** 97,6 % contre 97,5 % sur 9 751 mentions : 92 % n'ont qu'un candidat. Sur les 773 à plusieurs candidats : 85,4 % contre 84,6 % ;
6,9 % des attendus ne sont dans aucune liste (« napoléon alexandre berthier » quand l'article est « napoléon alexandre berthier 2nd prince of
wagram »). La première version (« lié au sujet du paragraphe d'abord ») faisait 80,9 % : le fait lu dans le paragraphe de S est écrit sur la
forme courte, pas sur l'article.

### 3.5 Cas 4 — le référent d'un pronom

**De quoi on parle.** « He » / « She » / « His » / « Her » en tête de phrase → les personnes nommées avant dans le paragraphe et le titre ;
un genre lu contraire sort. Le plan demandait « la plus récente d'abord » ; la mesure dit « le sujet de l'article d'abord ».

**Cas concret.** Article « Princess Elene of Georgia », « She was the mother of Solomon II of Imereti … » → [princess elene of georgia
11 000, kakheti 6, king of kartli 5, …] ; les rois nommés avant sont retirés par le genre. Attendu : Elene.

**Mesure.** Deux jeux. (a) 1 489 phrases porteuses de faits au sujet implicite : par construction, le référent y est toujours le sujet ; tuteur
94,2 % à 1, variante du plan (la plus récente) 24,2 %, témoin (récence sans genre) 1,8 %. (b) **40 phrases tirées au hasard, lues à la
main** (`poc/tuteurs/g5_pronoms.jugements.tsv`) : les 40 pronoms désignent le sujet de l'article ; tuteur 95,0 % (les 2 échecs : la clé de
l'article n'est pas un nœud), variante du plan 27,5 %, témoin 0 %. Le genre du sujet est connu dans la base pour 926 des 1 489 (62 %),
contraire au pronom 31 fois.

### 3.6 Cas 23 — la négation à la lecture

**De quoi on parle.** Deux options de polarité pour un fait lu, « positif » ou « négatif » : négatif si une négation (not, never, n't, no
longer, neither, nor, without) précède le mot de relation de 5 mots au plus dans la même proposition.

**Cas concret.** « He never married and was succeeded by his brother William. » (married) → [négatif 0,9, positif 0,1] ; « Never Too Late is
a 1935 American crime film directed by Bernard B. Ray. » (directed) → [positif 0,95, négatif 0,05].

**Mesure.** Le dev a 202 265 phrases distinctes, dont 1 130 portent une négation et un mot de relation ; 60 tirées au hasard et lues
(`poc/tuteurs/g5_negation.jugements.tsv`) : 10 nient la relation. Tuteur 90,0 % (9 négations sur 10 trouvées, 5 fausses alertes : « not
released until 1944 » ×3, « Not only was he the father », « If you're not falling won ») ; témoin « toujours positif » (ce que fait l'ingestion
sur les relations de 2Wiki) 83,3 %. Règle d'après la lecture, non appliquée (elle serait réglée sur le corrigé) : « not … until » n'est pas
une négation.

### 3.7 Cas 19 — le même nom dans un document

**De quoi on parle.** Dans l'article d'une personne (« Etan Boritzer »), une phrase écrit le nom de famille seul (« Boritzer gained national
critical acclaim … ») ; l'attendu est la personne de l'article. Le tuteur prend les noms longs du document qui contiennent le nom court, le
titre d'abord, puis les autres par récence, puis ce que le nom court désigne dans toute la base.

**Cas concret.** « Boritzer » → [etan boritzer 2 000]. Témoin (résolution globale) : `boritzer` n'est pas un nœud → liste vide.

**Mesure.** 99,9 % contre 0,1 % (5 858 articles ; le témoin est vide 35,6 % du temps et pointe ailleurs le reste). Récence seule : 74,4 % à 1
(« Grand Duke Vladimir Alexandrovich of Russia », le père, nommé à la phrase 2, passait devant le sujet « Kirill »). L'attendu est le sujet
par construction ; **30 exemples lus** (`meme_nom.echantillon.tsv`) : 26 justes, 4 où le nom court désigne quelqu'un d'autre (« her husband
Dhanush », « Fung King Hey » le père, « the Honor of Clare », « Pedro Nuño Colón de Portugal ») — le 99,9 % est donc à lire comme ≈ 87 %
sur des mentions vraies. Les noms « X of Y » (« Isabella I of Jerusalem ») et les « the X » (« the Leslie lands ») sont exclus du jeu.

## 4. Non fait

- **Les tuteurs de valeur ne voient pas les « écrit faux »** : 3 des 294 écartés. Il faudrait la phrase (le cas 2 appliqué à la phrase qui a
  produit la valeur) : brancher le tuteur de relation (cas 2) sur la provenance des événements, à la lecture.
- **Le cas 3 classe mal les questions à plusieurs relations** (« toutes à 2 » 79,4 %) : un classeur par saut (le mot le plus proche de
  l'entité de départ d'abord) est à faire.
- **Le cas 15 (Paris, Texas)** n'est pas mesuré sous sa forme du plan (choisir entre deux villes homonymes) : la base n'a pas de nœuds de
  villes homonymes séparés (`paris texas` existe mais sans lien `dans`) ; seul le classement des valeurs déjà lues est mesuré.
- **Le cas 5 pour les nombres** : pas de données dans 2Wiki.
- **Le cas 23 côté génération** (« le générateur ne laisse jamais tomber le ne … pas ») : relève de G6.
- **Le signal du cas 14** (65 parentés contredites par les dates) n'est pas branché sur l'ingestion.

## 5. À takalaya

- **Provenance des liens de profil** : 9 056 des 21 229 valeurs (dates, nationalités) n'ont pas d'article d'origine, seuls les événements en
  ont (`provenance`). Le cas 24 ne peut rien dire des dates en désaccord.
- **Nature d'un nœud** : aucune lecture de « type » fiable ; G5 l'a faite en Python (tête du nom, table des pays). Un fait `nature` posé à
  l'ingestion (spaCy a l'étiquette PERSON / GPE / ORG / WORK_OF_ART de chaque mention) servirait les cas 2, 4, 16.
- **Genre** : idem, un fait `genre` posé à la lecture des pronoms de l'article (« He was born … » dans l'article de X).
- **Lecture « valeurs d'une relation avec comptes et provenance » en un appel** : G5 la rejoue en Python depuis le banc (`faits_du_role`).
- **Arête « dans » pour les homonymes de lieux** (`paris texas` sans `dans → texas`).

## 6. Commits

4cfcd76 (tuteurs, banc, tests, corrigés lus, ce rapport), poussé sur `main` le 2 novembre 2026.
