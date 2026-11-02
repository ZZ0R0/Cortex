# Tuteurs G5b — suite de G5 : relation par saut, alertes de cohérence, lieux homonymes (2 novembre 2026)

Agent G5b, suite du groupe G5 (`docs/rapports-agents/2026-11-02-tuteurs-g5_texte_lecture.md`). Trois chantiers demandés : (1) le cas 3 par
saut, (2) les signaux de cohérence de G5 (cas 14, 17, 18) comme alertes « faut-il vérifier ce fait ? », (3) le cas 15 sous sa forme du plan
(Paris contre Paris, Texas). Code : `poc/tuteurs/g5b_texte_lecture_suite.py` (les tuteurs ; importe G5 sans le modifier),
`poc/tuteurs/g5b_texte_lecture_suite_banc.py` (comptes, exemples, mesure) ; tests `poc/tests/test_tuteurs_g5b_texte_lecture_suite.py` (7 tests).
Mesures : `poc/data/mesures/tuteurs/texte-103.json`, `texte-114.json`, `texte-115.json`. Données : `poc/data/tuteurs/g5b_texte_lecture_suite/`
(`comptes_sauts.json`, `signaux_dev.jsonl`, `lieux_wikidata.json`). Base lue : `2wiki-contextes.rkyv` en mmap, jamais réécrite ; Wikidata lu en
lecture seule.

    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc sauts     # 45 s de comptes + 1 min de mesure
    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc alertes   # 5 s (signaux), le reste instantané
    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc lieux     # 90 s d'extraction Wikidata, 1 min de mesure

## 0. De quoi on parle, puis les chiffres bruts

Un **tuteur** rend une liste fermée d'options avec un score ; il est jugé sans réseau par la **couverture à k** (part des exemples où la bonne
option est dans les k premières ; « 97,8 / 98,8 / 98,8 » = à 1 / à 5 / à 20) et la **taille** médiane de la liste, contre un **témoin** (la liste
sans le tuteur). Les trois tuteurs de ce rapport :

- **103, la suite des relations d'une question** : « Who is the mother of the director of film Polish-Russian War (Film)? » demande d'abord
  `director` (le film → son réalisateur), puis `mother` (le réalisateur → sa mère). L'option est la suite entière, (director, mother) ;
  l'attendu vient des faits de preuve de 2Wiki, dans l'ordre des sauts.
- **114, « faut-il vérifier ce fait ? »** : pour un fait que la base a écrit (William II of Dampierre, mother → [guy ii 1, mathilde of bourbon
  1]), deux options [vérifier, accepter]. L'attendu est « vérifier » quand le banc d'ingestion dit que la valeur qu'un lecteur prendrait n'est
  pas la bonne (« écrit faux », « juste ambigu », « juste non lu »), « accepter » quand il dit « juste et lu ».
- **115, le lieu homonyme** : « Naples », lieu de mort de Donna Summer, désigne Naples (Italie), Naples (Floride), Naples (Utah)… L'option est
  un lieu Wikidata ; l'attendu est le numéro Wikidata que 2Wiki donne pour l'objet du fait (`evidences_id`).

| n° | tuteur | exemples | tuteur à 1 / 5 / 20 | taille | témoin naïf à 1 / 5 / 20 | taille témoin |
|---|---|---|---|---|---|---|
| 103 | suite des relations, saut sachant le précédent | 12 576 | 97,8 / 98,8 / 98,8 | 1 | 5,6 / 28,7 / 64,9 | 160 |
| 103 | … témoin : saut sachant son numéro seulement | 12 576 | 92,5 / 98,4 / 98,4 | 1 | | |
| 103 | … témoin : classeur sans ordre de G5 | 12 576 | 22,7 / 78,8 / 82,8 | 6 | | |
| 103 | … comparaison (3 040) | | 98,3 / 99,97 / 99,97 | | 0 / 17,1 / 87,8 | |
| 103 | … pont-comparaison (2 751) | | 100 / 100 / 100 | | 15,6 / 99,4 / 99,4 | |
| 103 | … composition (5 236) | | 99,2 / 99,5 / 99,5 | | 5,3 / 6,8 / 42,1 | |
| 103 | … inférence (1 549) | | 88,4 / 91,7 / 91,9 | | 0 / 0 / 35,9 | |
| 114 | faut-il vérifier (trois signaux), moitié mesure | 14 652 | 92,8 juste à 1 | 2 | 92,6 (« toujours accepter ») | 1 |
| 114 | … + égalité en tête | 14 652 | 94,7 juste à 1 | 2 | 92,6 | 1 |
| 115 | lieu homonyme (pays du contexte + ancienneté) | 684 | 87,7 / 93,3 / 95,9 | 9 | 58,0 / 84,6 / 94,4 | 9 |
| 115 | … témoin : ancienneté Wikidata seule (numéro Q) | 684 | 84,5 / 93,6 / 95,9 | 9 | | |
| 115 | … dont le bon lieu n'est pas le plus ancien | 106 | 20,8 / 56,6 / 73,6 | 9 | ancienneté 0 / 58,5 / 73,6 | |

Les deux chiffres qui comptent pour les alertes ne sont pas une couverture (deux options seulement) :

| alerte | faits en alerte | « mal lus » P / R | écrit faux P / R | ambigus P / R | non lus P / R | « juste et lu » du banc |
|---|---|---|---|---|---|---|
| trois signaux | 8,1 % | 30,2 / 33,2 | 4,9 / 19,7 | 19,4 / 43,2 | 5,9 / 27,8 | 26 966 → 27 018 (+95 −43) |
| trois signaux + égalité en tête | 6,1 % | 66,9 / 55,5 | 7,6 / 23,1 | 57,2 / 96,1 | 2,1 / 7,5 | 26 966 → 27 041 (+81 −6) |
| sans alerte (toujours la valeur confirmée) | — | — | — | — | — | 26 966 → 27 009 (+96 −53) |

P = précision (part des faits en alerte qui sont de cette catégorie), R = rappel (part des faits de cette catégorie mis en alerte), moitié
mesure ; la colonne de droite est la politique « si alerte, prendre la valeur confirmée par l'inverse, sinon le compte », sur les 29 129 faits
écrits du dev (chaque moitié jugée par la table réglée sur l'autre).

Ce que les tableaux disent :
- **Le saut** : sachant la relation précédente et le numéro du saut, la suite complète est juste en tête 97,8 fois sur 100 (G5 : toutes les
  relations dans les 2 premières options, sans ordre, 79,4 %). Le reste est surtout l'inférence, où la question ne fixe pas le chemin.
- **Les alertes** : les trois signaux seuls trouvent un tiers des faits mal lus et un cinquième des « écrit faux » ; ajouter l'égalité en tête
  (observable) les rend précises (67 %). La politique gagne +52 à +75 « juste et lu » sur 26 966 (+0,2 à +0,3 point).
- **Les lieux** : 1 125 des 1 882 lieux homonymes de la base n'ont aucun lien `dans` ; Wikidata (P131, P17) départage, +22 faits −0 contre
  l'ancienneté seule ; le cas « Paris, Texas » (le bon lieu n'est pas le sens principal) passe de 0 % à 20,8 % en tête.

## 1. Le classeur par saut (cas 3, mesure 103)

**De quoi on parle.** Le tuteur de G5 (cas 3) lisait les mots de la question et rendait des relations sans ordre : pour « Who is the mother of
the director of film Polish-Russian War (Film)? » il rendait [date of death 0,47, date of birth 0,34, spouse 0,08, director 0,06, mother 0,05].
Le marcheur, lui, avance saut par saut : depuis le film il doit suivre `director`, puis depuis le réalisateur `mother`, puis s'arrêter.
Le tuteur du **saut k** reçoit la question, la relation du saut k − 1 (« début » au premier saut) et le numéro du saut, et rend les relations
possibles plus « fin ». La **suite complète** se lit par un faisceau de largeur 40 : chaque suite a pour score le produit des probabilités de
ses sauts, jusqu'à « fin ».

**Comment c'est compté.** Un classeur de Bayes (celui de G5) par couple (numéro du saut, relation précédente), sur les mots de la question sans
les noms propres et leurs paires de mots consécutifs (« the_mother », « of_film »). Chaque question du train de 2Wiki (167 454) ajoute un
exemple par saut : (début → director), (director → mother), (mother → fin). La suite attendue vient des faits de preuve dans l'ordre des
sauts, par le type de la question : composition et inférence = un fait par saut ; comparaison = tous les faits au saut 1 (« Who lived longer »
demande naissance et mort au même saut, rangées par ordre alphabétique) ; pont-comparaison = la première moitié au saut 1, le reste au saut 2.
Les noms ne suffisaient pas : « Julia Crawford » (objet du saut 1) est « Julia Crawford Ivers » au saut 2. Mesure : les 12 576 questions du
dev (le partage de G5 ; les gabarits sont communs au train et au dev, les questions non).

**Le numéro du saut compte.** Premier essai avec la relation précédente seule : 92,2 % à 1, inférence 42,6 %. Après `father` au saut 1
(« paternal grandfather »), il faut encore `father` ; après `father` au saut 2, il faut s'arrêter ; un seul classeur pour « après father » ne
peut pas dire les deux, le faisceau repartait pour un troisième `father`. Avec le couple (numéro, précédente) : 97,8 %, inférence 88,4 %.

**Cas concret.** « Who is the mother of the director of film Polish-Russian War (Film)? » :
- saut 1 (précédente « début ») → [director 1,00] ;
- saut 2 (précédente director) → [mother 1,00] ;
- saut 3 (précédente mother) → [fin 1,00] ;
- suite → [(director, mother) 1,00]. Attendu : (director, mother). Le témoin « numéro du saut seulement » rend [(director, spouse) 0,991,
  (director, mother) 0,009] : sans la relation précédente, le classeur du saut 2 mêle tous les deuxièmes sauts.

« Who is Charles Bretagne Marie De La Trémoille's paternal grandfather? » → [(father, father) 1,00], attendu (father, father).

**Mesure, un saut à la fois** (la relation précédente du corrigé donnée) : saut 1 97,9 / 98,9 / 98,9 ; saut 2 99,7 / 99,8 / 99,8 (témoin
numéro seul 98,1 / 98,7) ; fin 100 / 100 (témoin 95,1 / 99,96).

**Les échecs (277 questions sur 12 576 à 1).**
- **L'inférence où la question ne fixe pas le chemin** (la plupart des 180 échecs d'inférence). « Who is the mother of Edward I Of England? »
  a pour preuve (father, spouse) : la mère est trouvée comme la femme du père. Au train, « Who is X's father? » a pour preuve (mother, spouse)
  48 fois et (sibling, father) 36 fois ; « Who is the mother of X? » (father, spouse) 33 fois, (performer, mother) 31 fois (X est une chanson),
  (sibling, mother) 4 fois. Le tuteur rend [(mother, sibling) 0,59, (mother, place of birth) 0,31, (mother, spouse) 0,09, …] : la bonne suite
  est un chemin parmi plusieurs également valables, que les mots ne départagent pas. Couples les plus fréquents (attendu → rendu) :
  mother → spouse rendu father → sibling (41), father → place of birth (27) ; father → spouse rendu mother → spouse (25) ; spouse → sibling
  rendu sibling → spouse (20).
- **« both from the same country »** (51) : `country of citizenship` pour deux personnes, `country of origin` pour deux films ; la question
  n'a pas d'autre mot. « Are Walter E. Massey and Matt Horwich both from the same country? » → [country of origin 0,97, country of
  citizenship 0,03]. Il faut la nature des entités (personne / œuvre), lue dans la base : non fait.
- Quelques gabarits rares au train : « Where did the presenter of Tim Russert (Talk Show) die? » → (presenter, educated at).

## 2. « Faut-il vérifier ce fait ? » (cas 14, 17, 18 comme alertes, mesure 114)

**De quoi on parle.** G5 a montré que trois signaux de cohérence disent mieux « ce fait est douteux » qu'ils ne choisissent la bonne valeur.
Les trois signaux, sur la valeur qu'un lecteur prendrait (la plus comptée, « la tête ») :
- **conflit d'unicité** (cas 17) : la relation n'a droit qu'à une valeur (père, mère, dates et lieux de naissance et de mort, inhumation) et
  la base en a deux groupes de graphies, le deuxième pesant au moins la moitié du premier. Ex. : père de James Douglas, 3rd Earl of Angus :
  [(william douglas, william douglas 2nd earl of angus) 2, (george douglas) 1] → conflit ;
- **confirmation par l'inverse** (cas 18) : pour une parenté, la tête est-elle aussi donnée par deux faits (le mari de la mère est le père,
  l'enfant du père est un frère) : « confirmée », « autre » (l'inverse donne autre chose), « vide » ;
- **date contredite** (cas 14) : pour une parenté, la tête contredit-elle les naissances (un père né moins de 12 ans avant l'enfant, une mère
  morte avant sa naissance) ; pour une date, contredit-elle un autre fait daté, et existe-t-il une valeur qui y échappe.
La variante ajoute un quatrième signal observable : **l'égalité en tête** (deux valeurs ou plus au compte maximal ; Arshad Khan, country of
citizenship : [pakistan 2, australia 2]).

**Le tuteur.** Les signaux d'un fait forment une case (« conflit=1|inverse=autre|date=- ») ; la table donne, par case, la part de faits mal lus,
lissée vers la part globale ; [vérifier = cette part, accepter = 1 − cette part]. Le fait est **en alerte** si « vérifier » dépasse un seuil.
Table et seuil (meilleur F1 des mal lus, 0,140 ; 0,229 avec l'égalité) réglés sur les questions de rang pair, mesure sur celles de rang impair
(14 652 faits écrits) ; pour la politique sur tout le dev, chaque moitié est jugée par la table de l'autre.

**Cas concret.** William II of Dampierre, mother : la base a [guy ii 1, mathilde of bourbon 1] (« guy ii » est en fait son père). Signaux :
conflit (deux groupes de compte 1), inverse « confirmée » (mathilde of bourbon, l'une des deux têtes, est la femme du père), date
« cohérente », égalité. Case « conflit=1|inverse=confirmée|date=cohérente » : 77 faits au réglage, 15 mal lus → [vérifier 0,19, accepter
0,81] → au-dessus du seuil 0,14 : alerte. La politique prend la valeur confirmée par l'inverse : mathilde of bourbon. Attendu : Mathilde of
Bourbon. (Le banc comptait déjà ce fait « juste et lu » : `guy ii` y est lu par un rôle non strict.)
Caterina Visconti, spouse : [alboino i della scala 5, gian galeazzo visconti 4] ; inverse « autre » (l'autre parent de ses enfants est gian
galeazzo, pas la tête) → case « conflit=-|inverse=autre|date=- », 76 faits, 20 mal lus → [vérifier 0,25, accepter 0,75] → alerte ; la
politique prend gian galeazzo visconti, juste (le banc : « juste non lu »).
Polish-Russian War, director : [xawery żuławski 3], aucun signal ne s'applique (case « conflit=-|inverse=-|date=- », 5 968 faits au réglage,
592 mal lus) → [accepter 0,90, vérifier 0,10] → pas d'alerte.

**Chaque signal seul** (29 129 faits écrits ; « juste et lu » = la valeur la plus comptée est la bonne) :

| signal levé | faits | juste et lu | ambigu | écrit faux | non lu |
|---|---|---|---|---|---|
| conflit | 1 010 | 556 (55 %) | 342 | 51 | 61 |
| inverse confirmée | 2 146 | 1 952 (91,0 %) | 133 | 37 | 24 |
| inverse autre | 841 | 700 (83,2 %) | 69 | 44 | 28 |
| inverse vide | 2 446 | 2 102 (85,9 %) | 189 | 106 | 49 |
| date contredite (parenté) | 258 | 141 (54,7 %) | 84 | 28 | 5 |
| date contredite sans alternative (date) | 141 | 140 (99,3 %) | 1 | 0 | 0 |
| égalité en tête | 2 085 | 867 (41,6 %) | 1 080 | 121 | 17 |

Lecture : le conflit et la parenté contredite par les dates sont les deux alertes fortes (45 % de mal lus, pour 7,4 % sur l'ensemble) ; une date
« contredite sans alternative » est juste 140 fois sur 141 — c'est l'autre fait (la parenté) qu'il faut vérifier, ce que confirme la ligne
« date contredite (parenté) ». La confirmation par l'inverse sépare moins qu'au cas 18 de G5 (91,0 % contre 83,2 %, G5 : 95,1 contre 77,5) :
G5 jugeait « la tête est juste », ici le verdict strict du banc (toutes les têtes justes).

**Pourquoi les « écrit faux » échappent (rappel 19,7 %).** 261 des 586 « écrit faux » sont dans des relations où aucun des trois signaux ne
s'applique (director, country of citizenship, educated at… : ni à valeur unique, ni de parenté, ni datée) ; les autres ont en général une seule
valeur, de la bonne nature, sans autre fait pour la contredire (le constat de G5). L'égalité ne les voit pas davantage (P 7,6 %).

**La politique (mesure seulement, la base n'est pas réécrite).** « Si alerte, prendre la valeur confirmée par l'inverse, sinon le compte » :
- trois signaux : 246 faits changés, +95 −43 → 27 018 « juste et lu » (26 966 au banc, +52) ;
- avec l'égalité : 187 faits changés, +81 −6 → 27 041 (+75) ;
- sans alerte (toujours la valeur confirmée quand il y en a une) : 267 changés, +96 −53 → 27 009 (+43).
L'alerte sert de garde : elle laisse les mêmes gains et retire 47 des 53 pertes. Gains réels : Caterina Visconti, spouse [alboino i della scala
5, gian galeazzo visconti 4] → la confirmée, gian galeazzo (juste) ; Lambert I of Louvain, father [reginar iii count of hainaut 1, east
francia c. 1] → reginar iii. Perte : William II, Count of Flanders, father [william 1, william ii of dampierre 1, margaret ii of flanders 1] → la
politique prend margaret ii of flanders, seule valeur confirmée par l'inverse : c'est sa mère, que la base lit aussi comme « père » d'un
frère ; l'inverse recopie l'erreur de rôle de l'ingestion.

## 3. Les lieux homonymes, cas 15 sous sa forme du plan (mesure 115)

**De quoi on parle.** Le plan : « Paris » chez une personne dont les autres lieux sont au Texas → `Paris, Texas` d'abord. G5 n'avait pas pu le
mesurer : la base n'a pas de lien `dans` pour la plupart des lieux homonymes.

**(a) Le compte dans la base.** Lieux de la base = cibles des liens `lieu_naissance` / `lieu_mort` et parties `lieu` des événements bear, die,
bury, inter : **9 532 nœuds, dont 5 876 (61,6 %) sans aucun lien `dans`**. Homonyme = au moins deux lieux Wikidata portent ce nom (libellé,
alias ou titre, mis en minuscules sans ponctuation) : **1 882 homonymes, dont 1 125 (59,8 %) sans englobant**. Exemples : `somerset` (26 lieux
Wikidata : Somerset en Angleterre, Somerset en Pennsylvanie, au Kentucky…), `normandy` (8), `east village` (7 : Londres, Calgary, Manhattan…),
`los angeles` (3). `paris texas` existe comme nœud, sans lien `dans`.

**(b) La donnée : Wikidata P131 et P17.** Pas besoin de relire le dump de 43,6 Go : `poc/data/jeux/wikidata/wikidata_enwiki.sqlite` (extrait le
26 octobre) a déjà les 1 599 084 faits P131 (« located in the administrative territorial entity ») et 2 337 190 faits P17 (« country ») des
éléments qui ont un article anglais. Extraction (un processus, lecture seule) : **89 s**, `lieux_wikidata.json` — 16 528 lieux pour 5 260
écritures, chacun avec sa chaîne P131 sur 6 étages, ses pays, son titre. Un **lieu Wikidata** = un élément qui a P131 ou P17 et une classe (P31)
vue au moins 3 fois parmi les lieux de naissance, de mort ou d'inhumation du **train** de 2Wiki (277 classes sur 2 446 lieux). Sans ce filtre,
« Edinburgh » offrait l'aéroport, « Leicester » le club de football, « Chinese » la langue (tous ont P17) : 2 762 homonymes au lieu de 1 882,
et le tuteur (poids non encore réglés) faisait 84,7 % à 1 sur 867 faits, l'ancienneté seule 82,9 %.

**Le tuteur.** Candidats = les lieux Wikidata de ce nom. Score = −log(numéro Q) (l'ancienneté dans Wikidata : Paris est Q90, Paris, Texas
Q830149 ; les grandes villes ont les petits numéros) + 5 si un pays du candidat est un pays du contexte (+ 0 pour une région : réglé). Le
**contexte** = ce que la base dit des AUTRES faits de la personne : sa nationalité (et son pays canonique), ses autres lieux de naissance, de
mort, d'inhumation, leurs liens `dans`, et les englobants de leur lecture la plus ancienne dans Wikidata. L'attendu (le numéro Q de 2Wiki)
n'entre jamais dans le contexte.

**Cas concret.** Donna Summer, place of death « Naples » ; la base dit d'elle {united states 4, northern ireland 1, united kingdom 1, crow 1}.
Tuteur : [Naples, Florida −7,46, Naples (Italie) −7,88, Naples, Utah −8,09, Naples, Illinois −8,27, …]. Attendu : Naples, Florida. Le témoin par
ancienneté met Naples (Italie) en tête. Autre : Steve Cohen, place of birth « Memphis », contexte {united states 6} → [Memphis, Tennessee −4,71
(Q16563 : −9,71 + 5), Memphis, Alabama −6,12, Memphis, Egypt −8,65 (Q5715), …] ; attendu Memphis, Tennessee.

**Mesure.** 2 817 faits de lieu du dev ont un numéro Wikidata (les comparaisons n'en ont pas) ; 1 357 ont une mention homonyme ; moitié de rang
impair : 684. Tuteur 87,7 / 93,3 / 95,9 à 1 / 5 / 20, taille médiane 9 ; ancienneté seule 84,5 / 93,6 / 95,9 ; nombre de faits Wikidata seul
79,8 / 93,0 / 95,9 ; pays sans l'ancienneté 85,7 / 93,4 / 95,9 ; témoin naïf (ordre alphabétique des titres) 58,0 / 84,6 / 94,4. Contre
l'ancienneté : **22 gagnés, 0 perdu**. Les 106 faits où le bon lieu n'est pas le plus ancien (la vraie forme du cas « Paris, Texas ») : 20,8 %
en tête contre 0 %. Réglage (moitié de rang pair, grille pays 0–8 × région 0–8) : pays 5, région 0 → 85,5 % ; région 1 à 3 → 85,2 à 85,4 % :
le contexte lu dans la base nomme rarement l'État ou le comté, et l'écart d'ancienneté est grand (Paris contre Paris, Texas : 9,1 ; le pays
seul, +5, ne le comble pas).

**Les échecs.** 4,1 % des attendus ne sont dans aucune liste : la mention n'est pas un nom de lieu (« Dutch » pour Netherlands, « Roman » pour
Rome, « Saxon » pour Duchy of Saxony) ou l'élément attendu n'a pas de classe de lieu retenue (Sardinia Q1462, Flanders Q234). Les autres :
le contexte est vide ou seulement national quand tous les candidats sont du même pays (« Washington » → Washington (state) au lieu de
Washington, D.C. ; « Plainfield » → Vermont au lieu du New Jersey ; « Forest Lawn Memorial Park » : trois cimetières californiens).

## 4. Non fait

- **Cas 3 : la nature des entités de la question** (51 « both from the same country » : personne → nationalité, film → pays d'origine) ;
  lire la nature des entités nommées dans la base (G5 `LecteurTakalaya.nature`) et l'ajouter aux traits du saut 1.
- **Cas 3 : les chemins équivalents d'inférence** : le tuteur rend un chemin ; pour « Who is X's mother? », il faudrait rendre l'ensemble des
  chemins valables ((mother), (father, spouse), (sibling, mother)) et laisser la base dire lequel existe. La mesure « suite juste » est alors
  mal posée : à juger par « la réponse est atteinte ».
- **Alertes : rien pour les relations non fonctionnelles hors parenté** (director, nationalité, educated at : 261 « écrit faux » sans aucun
  signal). Il faudrait la phrase d'origine relue par le tuteur de relation de G5 (cas 2) sur la provenance de l'événement.
- **Cas 15 : la région ne sert pas** sur 2Wiki ; elle servirait si la base gardait l'englobant écrit dans la phrase (« born in Paris, Texas » →
  `paris →dans→ texas`). Le tuteur n'est pas branché sur l'ingestion (écrire le Q choisi et ses liens `dans`).
- La perte typique de la politique (l'inverse recopie une mère lue comme « père » d'un frère) n'est pas corrigée : il faudrait filtrer les
  valeurs inverses par le genre (G5 `LecteurTakalaya.genre`).

## 5. À takalaya

- **Un lien `dans` pour chaque lieu** : 5 876 des 9 532 lieux de la base n'en ont aucun ; la donnée existe (`lieux_wikidata.json`, P131 sur
  6 étages) et peut être écrite à l'ingestion quand la lecture du lieu est décidée.
- **Une lecture « signaux d'un fait » en un appel** (compte des valeurs, groupes de graphies, chemin inverse, dates des deux bouts) : G5b la
  rejoue en Python depuis les lectures du banc.
- **Un identifiant externe sur les nœuds** (le numéro Q) : il rendrait le cas 15 et le banc d'ingestion exacts au lieu de comparer des noms.

## 6. Commits

0140b8b (tuteurs, banc, tests, rapport), poussé sur `main` le 2 novembre 2026 ; tests `-k tuteurs` : 93 verts.
