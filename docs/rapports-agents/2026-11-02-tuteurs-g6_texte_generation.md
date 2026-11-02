# Tuteurs G6 — texte, génération et dialogue (2 novembre 2026)

Agent G6 du banc des tuteurs (`docs/PLAN-TUTEUR.md` §3, cas 6, 7, 8, 9, 10, 11, 12, 13, 20, 21, 22, 25, 26). Code :
`poc/tuteurs/g6_texte_generation.py` (les 13 tuteurs et le comptage des tables), `poc/tuteurs/g6_texte_generation_banc.py` (la mesure),
`poc/tests/test_tuteurs_g6_texte_generation.py` (14 tests, un par tuteur plus la lecture des entrées). Mesures :
`poc/data/mesures/tuteurs/texte-<n>.json` (et `texte-107.json` pour le cas 7 b) ; cas concrets et détails :
`poc/data/tuteurs/g6_texte_generation/banc.json`.

**De quoi on parle.** Un tuteur, à un pas de l'écriture d'une phrase ou d'un tour de dialogue, rend une liste fermée d'options avec un
score ; le réseau choisirait dans cette liste au lieu de produire librement. On le juge sans réseau : sur des exemples tenus à part, la
**couverture à k** est la part des pas où la bonne option est dans les k premières ; la **taille de la liste** est le nombre d'options. Le
**témoin** est la liste sans le tuteur (tout le vocabulaire, toutes les tournures, l'ordre d'entrée…), pour voir ce que le tuteur retire.

**Le partage, sans fuite.** Les comptes (`poc/data/tuteurs/g6_texte_generation/tables.pkl`, 5,8 Mo) viennent seulement du train : les
527 600 paires faits → phrase du jeu de l'interface générative (partage train du jeu V2, décodées des jetons :
`interface-train.jsonl.gz`), les 133 937 questions non tronquées du train de 2Wiki (jeu de questions de l'interface, avec leurs preuves)
et les trajectoires de l'oracle du modèle d'interaction sur le train (`train.mondeB` + `train.dialogues.mondeB`). Les exemples viennent du
test du jeu de l'interface (5 481 paires ; articles disjoints du train par le partage 98 / 1 / 1 du jeu V2), du dev de 2Wiki (12 576) et de
l'oracle / des dialogues du dev. takalaya est lu par `Archive.open` (mmap) sur `2wiki-contextes.rkyv` pour le cas 10 ; les cas 11, 13, 22,
25 lisent les résultats de takalaya enregistrés dans les trajectoires de l'oracle du dev (mêmes requêtes `resolve` / `follow`).

## Les chiffres bruts

Ce tableau résume les sections qui suivent (chaque ligne y est expliquée avec son cas concret).

| cas | tuteur | exemples | à 1 / 5 / 20 | taille médiane | témoin à 1 / 5 / 20 | taille du témoin |
|---|---|---|---|---|---|---|
| 6 | faits à dire, dans l'ordre | 7 015 pas | 95,0 / 100 / 100 % | 3 | 39,4 / 99,4 / 100 % (ordre d'entrée) | 3 |
| 7 | gabarit d'une phrase d'un fait | 1 290 | 69,7 / 91,6 / 98,4 % | 50 | 36,0 / 58,5 / 76,9 % (toutes relations) | 1 780 |
| 7 b | fragment devant l'objet | 15 764 | 54,2 / 85,7 / 95,7 % | 50 | 15,7 / 50,2 / 80,9 % | 10 480 |
| 8 | mot suivant (cohérence en pénalité, facteur 0,01) | 74 802 jetons | 74,8 / 97,0 / 99,2 % | 207 | 7,6 / 28,6 / 48,8 % (vocabulaire) | 270 214 |
| 9 | accord au sexe | 705 | 98,3 / 100 / 100 % | 3 | 76,5 / 100 / 100 % (toujours masculin) | 2 |
| 10 | clarification (homonymes) | 696 | 99,9 / 100 / 100 % | 2 | 99,9 / 100 / 100 % (ordre de resolve) | 2 |
| 11 | refus justifié | 6 753 | 82,4 / 99,9 / 100 % | 2 | 78,6 / 99,3 / 100 % (répondre toujours) | 2 |
| 12 | langue | **non mesuré** | — | — | — | — |
| 13 | acte de dialogue | 9 480 | 87,5 / 100 / 100 % | 3 | 86,2 / 100 / 100 % | 3 |
| 20 | connecteur | 7 015 | 85,4 / 99,8 / 100 % | 25 | 73,8 / 98,2 / 100 % (fréquence) | 25 |
| 21 | forme de la réponse | 12 576 | 99,8 / 100 / 100 % | 5 | 10,3 / 80,3 / 100 % (a priori) | 10 |
| 22 | comparaison fermée | 4 460 | 95,5 / 100 / 100 % | 2 | 42,0 / 100 / 100 % (premier nommé) | 2 |
| 25 | ellipse (dialogues réels) | 4 739 | 99,6 / 99,6 / 99,6 % | 2 | 99,6 % (récence) | 2 |
| 25 | ellipse (jeu fabriqué) | 2 606 | 100 / 100 / 100 % | 2 | 0 / 100 / 100 % (récence) | 2 |
| 26 | noms copiés tels quels | 18 440 valeurs | 84,9 / 99,6 / 99,7 % | 2 | 84,9 % (la copie seule) | 1 |

**Le résultat qui compte pour le cas 8** (le mot suivant, l'invention empêchée avant l'écriture) : sur les 375 premières phrases du
faisceau où la relecture trouve une invention (6,8 % des 5 481 phrases du test ; le 7,0 % de PLAN-INTELLECT §8.6.7.3 compte aussi les
défauts), **la liste restreinte aux mots des faits en exclut 30 (8 %)** ; **la cohérence (une valeur doit être rattachée par un fait à
ce qui est déjà écrit) en touche 46 de plus** : en filtre dur elle les exclurait (76 en tout, au prix de 19 phrases propres sur 4 890
refusées à tort) ; en pénalité de score (décision de l'utilisateur, section « Cas 8, la cohérence en pénalité ») au facteur 0,01, les 46
restent dans la liste mais aucune n'est dans les 5 premières et 39 sont au-delà du rang 20, pour une perte de couverture de 0,08 point à 5
et à 20. Le reste est de l'ordre du fait, pas du mot : 58 « genre non donné » (cas 9 : 52 seraient justes si le sexe était dans les faits),
26 métiers prêtés, 4 agents prêtés, et des faits relus par le lecteur V2 qui relient deux valeurs de l'entrée par une relation qu'aucun fait
ne porte.

## Cas 6 — les faits à dire, dans l'ordre

**De quoi on parle.** L'interface générative reçoit des faits dans un ordre tiré au sort ; une phrase les dit dans un ordre précis. Le
tuteur propose, à chaque pas, le fait suivant parmi ceux qui restent. Score d'un fait = somme, sur les autres faits restants, du log de la
part des phrases du train où sa relation vient avant l'autre ; plus, au premier pas, sa part d'être dit en premier ; plus log 2 quand son
sujet est l'objet du dernier fait dit (la chaîne).

**Cas concret** (test, Lothar Späth, rien de dit) : restants date of birth, date of death, country of citizenship, occupation, member
of political party. Liste : date of birth −0,02 ; date of death −13,2 ; country of citizenship −15,0 ; occupation −20,5 ; member of
political party −25,6. Attendu : date of birth (la référence : « Lothar Späth (16 November 1937 – 18 March 2016) was a German politician of
the CDU. »). Les cinq rangs suivent exactement l'ordre de la référence.

**Mesure.** 7 015 pas sur 3 445 phrases (celles qui écrivent au moins deux objets à des places distinctes) : 95,0 % au rang 1, contre
39,4 % pour l'ordre d'entrée. L'ordre entier d'une phrase est rendu au rang 1 à chaque pas pour 3 165 phrases sur 3 445 (91,9 %).

**Lecture.** La liste est courte par nature (2 à 5 faits) ; le gain est dans le rang 1. Le choix de QUELS faits dire n'est pas mesuré :
l'interface dit tous les faits qu'elle reçoit, et pour une question ce sont ceux du chemin parcouru.

## Cas 7 — le gabarit de phrase d'une relation

**De quoi on parle.** Un gabarit est la phrase d'un fait où le sujet devient {S} et l'objet {O} : « Späth was born in Sigmaringen. »
pour (Lothar Späth, place of birth, Sigmaringen) donne « {S} was born in {O} . ». Le pronom en tête (« He was born in … ») compte comme
{S}. Le tuteur rend les gabarits vus pour la relation dans les phrases d'un seul fait du train, par compte (au plus 50), et le gabarit
écrit à la main (`interface_questions.gabarit`) en dernier.

**Cas concret** (test, Vendetta for a Dead Man, relation director) : « {S} was directed by {O} . » 0,879 ; « {S} is directed by {O} . »
0,106 ; « " {S} " was directed by {O} . » 0,013 ; « the director of {S} was {O} . » 0,003 ; « the director of {S} is {O} . » 0 (écrit à la
main). Attendu : le premier.

**Mesure.** 1 290 phrases d'un fait : 69,7 / 91,6 / 98,4 %, liste de 50 au plus (76 en médiane sans borne, même couverture). Témoin
(tous les gabarits du train, toutes relations, 1 780) : 36,0 / 58,5 / 76,9 %. Le gabarit écrit à la main n'est au rang 1 que dans 18,1 %
des phrases.

**Cas 7 b — le fragment devant l'objet**, dans toutes les phrases (15 764 objets écrits) : les mots entre la valeur précédente et
l'objet. Place of birth → « was born in » 0,30, « in » 0,24, « {S} was born in » 0,18, « , in » 0,06, « ) is a » 0,05. Mesure 54,2 / 85,7 /
95,7 %, témoin (10 480 fragments) 15,7 / 50,2 / 80,9 %.

## Cas 8 — le mot suivant de la phrase générée

**De quoi on parle.** Aujourd'hui l'interface générative écrit librement (16 000 jetons), puis la relecture rejette la phrase si elle
invente. Le tuteur restreint AVANT : le mot suivant ne peut être qu'un jeton d'une valeur des faits (sujet, objets, dates écrites en anglais
« 16 November 1937 », gentilés « German » pour Germany), un mot-outil, un mot d'une relation présente (« born » seulement avec un fait de
naissance), un mot des gabarits ou de la question, ou la fin de phrase. Les scores viennent d'un modèle de trigrammes de classes compté sur
le train, où chaque valeur est remplacée par sa classe (« <S> was born in <O:place of birth> . ») : P(classe | deux classes précédentes),
interpolée 0,6 / 0,3 / 0,1. Au milieu d'un nom (« … in Edirne »), le jeton suivant du nom (« Province ») prend la probabilité de continuer
comptée sur le train (cas 26 dans le cas 8).

**Cas concret** (test, Lothar Späth, faits (Lothar Späth, place of birth, Sigmaringen), préfixe « Späth was born ») : « in » 0,581 ;
« on » 0,035 ; « at » 0,025 ; « and » 0,016 ; fin 0,010 ; « . » 0,010 ; « lothar » 0,008 ; « is » 0,007 — 199 options. Attendu : « in ».
« Paris », « 1950 » ou « politician » ne sont pas dans la liste.

**Mesure.** Chaque jeton des 5 481 références du test (74 802 pas) : 74,8 / 97,0 / 99,2 % avec la cohérence en pénalité (facteur
0,01, le défaut), 74,8 / 97,1 / 99,3 % sans pénalité ; liste de 207 en médiane. Témoin (tout le
vocabulaire du train par fréquence, 270 214 mots) : 7,6 / 28,6 / 48,8 %. La liste est 1 300 fois plus courte et contient le bon mot à 99,98 %
des pas (9 références sur 5 481 ont un jeton hors liste).

**Les inventions** (première phrase du faisceau de l'interface v2, `poc/data/mesures/interface.test.jsonl`) :

| sorte d'invention | phrases | hors de la liste | hors de la liste cohérente |
|---|---|---|---|
| fait relu par le lecteur V2 | 249 | 16 | 44 |
| lieu non donné | 76 | 0 | 42 |
| genre non donné | 58 | 1 | 1 |
| nom ou nombre hors de l'entrée | 29 | 29 | 29 |
| métier prêté | 26 | 0 | 0 |
| nom composé | 5 | 0 | 0 |
| agent prêté | 4 | 0 | 0 |
| **phrases (une phrase peut avoir plusieurs sortes)** | **375** | **30** | **76** |

Ce que dit ce tableau : la liste restreinte empêche toutes les inventions de mot (les 29 noms abîmés : « Cogie Domingoado », « Sheffield
Wednes », « Inaqu ») et rien d'autre ; elle refuse à tort 1 phrase propre sur 4 890. La **variante cohérente en filtre dur**
(`valeurs_atteignables`) ne laisse commencer une valeur que si un fait la rattache au sujet ou à une valeur déjà écrite : « The Tebrau River
is a river in Johor, Malaysia » est bloquée à « Johor » (aucun fait ne met le fleuve dans Johor). Elle bloque 42 des 76 lieux non donnés,
mais refuse 19 phrases propres et 76 références sur 5 481 (1,4 %) : des phrases qui nomment une valeur avant ce qui la rattache (ces 76 ne
sont pas lues une à une). **L'utilisateur a choisi la pénalité de score plutôt que le filtre dur** : voir la section suivante.

**Correction de ce rapport (après le premier rendu).** La première version disait 100 inventions bloquées, 62 lieux, 31 phrases propres
et 109 références. Ces chiffres venaient d'une erreur sur le sujet principal : à égalité de faits, le premier sujet écrit était pris, si
bien que pour le Tebrau River le sujet était « Johor » (deux faits de lieu ajoutés pour situer Johor), et Johor passait pour « relié ».
Correction (`sujet_principal`) : un sujet qui n'est l'objet d'aucun fait passe devant. Les tables ont été recomptées et tout le banc
rejoué ; les autres cas n'ont pas bougé au dixième de point près (cas 8 sans pénalité : 74,6 → 74,8 % au rang 1).

## Cas 8, la cohérence en pénalité (texte-108)

**De quoi on parle.** Décision de l'utilisateur (2 novembre 2026, PLAN-TUTEUR §3 cas 8) : une valeur qu'aucun fait ne rattache à ce qui
est déjà écrit **reste dans la liste**, son score multiplié par un facteur (`contexte["pénalité_cohérence"]`, défaut
`PENALITE_COHERENCE`). Le score de chaque valeur dans sa classe est calculé avant la pénalité : une classe dont aucune valeur n'est reliée
perd sa masse, elle n'est pas renormalisée.

**Cas concret** (test, Tebrau River ; faits (Johor, located in, Malaysia), (Tebrau River, instance of, river), (Tebrau River, country,
Malaysia), (Malaysia, contains, Johor), (Johor, country, Malaysia) ; préfixe « The Tebrau River is a river in »). Rien ne met le fleuve dans
Johor ; Johor n'est relié qu'à Malaysia, pas encore écrit.
- Sans pénalité : « malaysia » 0,215 ; « malaysian » 0,215 ; « the » 0,102 ; « tebrau » 0,039 ; **« johor » 0,023, rang 5** — le modèle
  v2 l'a écrit (« … a river in Johor, Malaysia », invention « lieu non donné »).
- Facteur 0,01 : « malaysia » 0,215 ; « malaysian » 0,215 ; « the » 0,102 ; « tebrau » 0,039 ; « . » 0,010 ; fin 0,010… **« johor »
  0,00023, rang 28** sur 206. Il reste dans la liste : si un fait le reliait plus tard, il remonterait.

**Mesure.** Pour six facteurs : la couverture du mot suivant sur les 74 802 pas des références du test, et le rang du premier mot non
relié des 76 inventions que le filtre dur excluait (30 sont hors de la liste simple quel que soit le facteur : les noms abîmés ; restent
46 à classer).

| facteur | à 1 / 5 / 20 (références) | rang 1 | rang 2 à 5 | rang 6 à 20 | au-delà de 20 |
|---|---|---|---|---|---|
| 1 (sans pénalité) | 74,79 / 97,09 / 99,29 % | 7 | 26 | 8 | 5 |
| 0,3 | 74,78 / 97,06 / 99,29 % | 1 | 15 | 24 | 6 |
| 0,1 | 74,78 / 97,05 / 99,27 % | 1 | 7 | 25 | 13 |
| 0,03 | 74,77 / 97,03 / 99,24 % | 0 | 2 | 17 | 27 |
| **0,01 (défaut)** | **74,77 / 97,01 / 99,21 %** | **0** | **0** | **7** | **39** |
| 0 (filtre dur, la valeur gardée au score 0) | 74,77 / 97,01 / 99,20 % | 0 | 0 | 0 | 46 |

**Lecture et choix du défaut.** La couverture des références ne bouge presque pas d'un facteur à l'autre (−0,08 point à 5 et à 20 entre
1 et 0,01) : les valeurs non reliées sont rarement le bon mot. Les inventions, elles, descendent : sans pénalité, 33 des 46 sont dans les 5
premières options ; à 0,1, encore 8 ; à 0,01, aucune, et 39 au-delà du rang 20. **Défaut retenu : 0,01** — le gain sur les inventions est
entier dès 0,01 (aucune dans les 5 premières), le coût sur les références est le même qu'au filtre dur (0), et la valeur reste dans la
liste. Mesure : `poc/data/mesures/tuteurs/texte-108.json` ; test : `test_coherence_en_penalite_garde_la_valeur_plus_bas`.

## Cas 9 — l'accord

**De quoi on parle.** L'anglais accorde au sexe du référent les pronoms (« He / She ») et quelques noms (actor / actress, king / queen,
son / daughter). Le tuteur rend la paire masculin / féminin / neutre du mot ; le fait « sexe » du référent choisit ; sans fait, la forme
neutre passe devant (« sibling », « they »), ce qui est exactement ce que la relecture exige (« genre non donné »).

**Cas concret** (test, Caitlin O'Heaney, sexe féminin dans Wikidata) : mot « actor » → « actress » 1,0 ; « actor » 0,0. Attendu
« actress ».

**Mesure.** 705 mots accordés au sujet (pronom en tête, noms de métier ou de titre) dans les références du test, sexe lu dans Wikidata
(P21, 2 666 des 2 768 phrases de personnes l'ont) : 98,3 % au rang 1 contre 76,5 % pour « toujours masculin ». Sans le fait de sexe, le
tuteur met le neutre devant : 19,0 % au rang 1 (le neutre n'est juste que pour « count », « duke »…).

**Lecture.** Des 58 inventions « genre non donné » de la première phrase du faisceau, **52 seraient justes si le sexe des personnes des
faits était dans l'entrée** (borne haute : une personne des faits a ce sexe ; « Moyra Fraser is the sister of actress Shelagh Fraser » :
les deux sont des femmes), 4 n'ont aucune personne de sexe connu. Ce n'est pas le modèle qui invente, c'est l'entrée qui manque d'un fait.
**La base takalaya de 2Wiki n'a pas de fait de sexe** (aucune relation de sexe dans `banc_extracteur.RELATIONS_TAKALAYA`) : à ajouter à
l'ingestion (Wikidata P21 pour les titres d'articles, ou le lecteur).

## Cas 10 — la question de clarification

**De quoi on parle.** Quand le nom d'une question désigne plusieurs nœuds de takalaya (`resolve` en rend jusqu'à 4), le tuteur rend ces
nœuds et décide s'il faut demander. Il demande quand au moins deux candidats sont des articles (graphie avec une majuscule ; « dial m
murder », un nœud de lemmes, n'est pas un homonyme de « Dial M for Murder ») et que `follow` sur la relation demandée leur donne des
réponses différentes. Score = 1 / (rang de resolve + 1) + 0,01 × compte de la première valeur.

**Cas concret** (dev de 2Wiki, « My Cousin From Warsaw », relation director, lu dans `2wiki-contextes.rkyv`) : #8698 « My Cousin from
Warsaw » → Carl Boese (3), Carmine Gallone (1) ; #8677 « My Cousin from Warsaw (film) » → Carmine Gallone (3). Options #8698 1,03 ;
#8677 0,53 ; demander = oui. Question écrite : « Which one: My Cousin from Warsaw (director: Carl Boese) or My Cousin from Warsaw (film)
(director: Carmine Gallone)? ». Attendu (la preuve de 2Wiki) : #8698.

**Mesure.** 836 `resolve` à plusieurs nœuds dans l'oracle du dev : 545 dont les candidats donnent la même réponse (rien à demander), 234
aux réponses différentes où le premier de resolve est juste, 14 où aucun n'est juste, **1 seul où un autre que le premier est juste**, 42
sans preuve pour ce nom. Couverture 99,9 % au rang 1, comme le témoin (l'ordre de resolve). Le tuteur poserait 224 questions, dont 1 utile.

**Lecture.** 2Wiki ne mesure pas l'utilité d'une clarification : ses questions désignent l'article sans parenthèse (la clé d'article de
resolve le met en tête), donc l'homonyme est presque toujours le premier. Les questions posées sont légitimes (deux films réels, « Adam's
Rib » de Cukor et de DeMille) mais ne changent pas la réponse attendue. **Donnée qui manque** : des dialogues où l'utilisateur veut
l'autre homonyme (tirés des paires d'articles « X » / « X (film de 19xx) » de la base, avec la question posée sur le second).

## Cas 11 — le refus justifié

**De quoi on parle.** Après un `follow`, répondre une des valeurs que takalaya rend ou refuser en nommant le fait manquant (« I don't
know who Armando Bó's child is »). Le tuteur calibre sur l'oracle du train, par traits du résultat (compte de la première valeur, écart avec
la seconde, nombre de valeurs, nature de la première vue ou non pour cette relation), la probabilité que la bonne réponse soit la première,
une autre, ou absente.

**Cas concret** (dev, follow child sur Armando Bó → « #173901 Insaciable (1) work ») : refuser 0,559 ; répondre Insaciable 0,441.
Attendu : refuser (la bonne réponse, Víctor Bó, n'est pas rendue ; un enfant est une personne, pas une œuvre).

**Mesure.** 6 753 derniers `follow` des questions compositional et inference du dev : 82,4 % au rang 1 contre 78,6 % pour « répondre dès
qu'une valeur existe ». En décisions (la première option) :

| politique | réponses justes | réponses fausses | refus justifiés | refus injustifiés |
|---|---|---|---|---|
| tuteur | 3 180 | 914 | 2 387 | 272 |
| répondre dès qu'une valeur existe | 3 314 | 1 447 | 1 992 | 0 |
| politique stricte de l'oracle (refus sur égalité) | 3 222 | 894 | 2 395 | 242 |

**Lecture.** Le tuteur retire 533 réponses fausses pour 134 réponses justes perdues ; il fait à peu près ce que fait la règle stricte de
l'oracle (refus sur égalité en tête), sans la connaître. Les 272 refus injustifiés sont du même ordre que les 295 du pilote générique
(rapport du 1er novembre ; autre périmètre : les 12 576 questions, comparaisons comprises) : le résultat de takalaya seul (comptes,
natures) ne sépare pas mieux la valeur juste de la fausse.

## Cas 12 — la langue (non mesuré)

**De quoi on parle.** La forme d'un symbole dans la langue demandée (takalaya a des symboles par langue : `form_of(langue, lemme,
traits)`). Le tuteur rend la forme de la langue demandée pour un mot commun (« actor » → « acteur » en français) et la seule copie pour un
nom propre (« Christopher Nolan » ne se traduit pas : cas 26).

**Pourquoi non mesuré.** Aucune donnée : les bases takalaya de Cortex n'ont qu'une langue (anglais), la base Wikidata extraite
(`wikidata_enwiki.sqlite`) n'a que les libellés anglais, 2Wiki et le jeu V2 sont anglais. **Donnée qui manque** : les libellés français
(`rdfs:label@fr`) des valeurs de relation et de métier, à tirer du dump `latest-truthy.nt.bz2` (43,6 Go, déjà sur le disque), et des
questions écrites en français. Le tuteur est construit et testé sur un cas fabriqué.

## Cas 13 — l'acte de dialogue suivant

**De quoi on parle.** Après un résultat de takalaya, trois actes : répondre, demander (la bonne valeur est rendue mais pas seule en tête),
refuser ; et la correction : quand l'utilisateur dit « non, l'autre », les options sont les valeurs écartées. Acte attendu, depuis la
vérité : bonne réponse seule en tête → répondre ; rendue mais pas seule en tête → demander ; absente → refuser.

**Cas concret** (dialogue du dev, « Where was the husband of Caterina Visconti born? », follow spouse → « Alboino I della Scala (5) ;
Gian Galeazzo Visconti (4) ») : répondre 0,510 ; demander 0,480 ; refuser 0,010. Attendu : demander (le mari est Gian Galeazzo Visconti).
Correction après « Alboino I della Scala » : options [#10005 Gian Galeazzo Visconti] — juste.

**Mesure.** 9 480 tours des dialogues du dev (répondre 6 752, refuser 2 354, demander 374) : 87,5 % au rang 1 contre 86,2 % pour le
témoin. Correction : 264 cas, 73,5 % au rang 1, 100 % au rang 5, liste de 1 en médiane.

**Lecture.** « Demander » n'est presque jamais au rang 1 : les comptes de takalaya ne disent pas quand la deuxième valeur est la bonne.
La correction, elle, marche : la bonne valeur est toujours parmi les écartées.

## Cas 20 — le connecteur entre deux phrases

**De quoi on parle.** Le mot de liaison écrit entre deux faits dits l'un après l'autre (« , whose » pour une chaîne, « and » entre deux
prédicats, « – » entre deux dates, « ∅ » quand les deux faits sont dans la même proposition). Score = P(connecteur | lien entre les faits
— même sujet, chaîne, autre — et relation du second) mêlé à P(connecteur | lien).

**Cas concret** (test, Li Bingbing : (Li Bingbing, place of birth, Wuchang, Heilongjiang) puis (Wuchang, Heilongjiang, country, China),
lien chaîne) : « , » 0,890 ; « ∅ » 0,102 ; « ( » 0,004 ; « and » 0,004. Attendu « , » (« … born in Wuchang, Heilongjiang, China »).

**Mesure.** 7 015 paires : 85,4 / 99,8 % contre 73,8 / 98,2 % pour la fréquence seule. Attendus : ∅ 5 175, « – » 657, « and » 532, « , »
448, « , and » 75, « who » 60. **Les « puis / mais / donc » du plan n'existent pas dans ce jeu** : les phrases du jeu V2 ne disent qu'un
sujet (6 908 paires du même sujet, 55 chaînes, 52 autres) ; le contraste (« but ») n'apparaît que dans les gabarits de refus.

## Cas 21 — la forme de la réponse selon la question

**De quoi on parle.** La sorte de réponse que demande une question (oui / non, un des noms de la question, personne, lieu, pays, date,
récompense…), qui fixe le début de la phrase (« No: … », « X came out first: … », « X's mother is … »). P(sorte | deux premiers mots,
présence de « or », mots-clés) compté sur le train de 2Wiki, avec repli.

**Cas concret** (« Who is the mother of the director of film Polish-Russian War (Film)? ») : personne 0,999 ; un des nommés 0,001.

**Mesure.** 12 576 questions du dev : 99,8 % au rang 1 ; témoin (a priori) 10,3 %. Le chiffre est haut parce que 2Wiki écrit ses
questions par gabarits : ce tuteur est juste sur 2Wiki, il n'est pas éprouvé sur des questions libres.

## Cas 22 — la comparaison fermée

**De quoi on parle.** « Lequel est sorti en premier ? » : la réponse est l'un des noms de la question. Options = les noms ; la conclusion
des faits rendus par takalaya (la date la plus ancienne pour first / earlier / older) prend 1.

**Cas concret** (« Which film came out first, Blind Shaft or The Mask Of Fu Manchu? », faits 2003 et 1932) : The Mask Of Fu Manchu 1,0 ;
Blind Shaft 0,0. Attendu : The Mask Of Fu Manchu.

**Mesure.** 4 460 questions comparison / bridge_comparison du dev à réponse nommée : 95,5 % contre 42,0 % pour le premier nommé ; les faits
décident dans 4 121 cas ; deux dates sont dans les faits pour 4 256 questions (la phrase peut dire les deux).

## Cas 25 — l'ellipse d'un tour au suivant

**De quoi on parle.** « And who is the mother of the director? » ne nomme pas son sujet : le tuteur rend les entités de la conversation,
score 2 si le nom de tête de la reprise (« director ») est la relation par laquelle l'entité a été atteinte ou son mot de sorte (« film »),
1 si la tête a sa nature, plus la récence.

**Cas concret** (dialogue du dev, Polish-Russian War) : #108 Xawery Żuławski 3,0 ; #367 Polish-Russian War 0,5. Attendu #108.

**Mesure.** 4 739 seconds tours réels : 99,6 %, comme la récence — tous les dialogues du jeu renvoient à la réponse précédente, la mesure
ne sépare rien. Jeu fabriqué depuis les mêmes dialogues (« And when was the film released? », qui renvoie au sujet du premier tour) : tuteur
100 %, récence 0 %. **Donnée qui manque** : des dialogues réels dont la reprise vise une entité plus ancienne.

## Cas 26 — les titres et noms propres copiés tels quels

**De quoi on parle.** Une valeur s'écrit par copie ou par une réduction sûre (sans la parenthèse finale, la partie avant la virgule, une
date écrite en anglais, un gentilé, une suite de mots du nom pour le sujet : « Späth »), jamais paraphrasée ni traduite. Score = part de
chaque sorte de forme dans le train, par classe de valeur.

**Cas concret** (test, sujet « Pageton, West Virginia ») : « Pageton, West Virginia » 0,835 ; « Pageton » 0,083 ; « Virginia » 0,010 ;
« Pageton, West » 0,006… Attendu « Pageton » (rang 2).

**Mesure.** 18 440 valeurs écrites : 84,9 / 99,6 / 99,7 %, liste de 2 en médiane ; la copie seule 84,9 %. Par classe à 1 / 5 : sujet
85,0 / 99,5, objet 86,6 / 99,5, date 79,7 / 100, sujet tiers 77,8 / 99,4.

**Lecture.** Les valeurs non retrouvées dans la référence : sujet 876 / 5 481 (la référence dit « He »), objet 987 / 11 385, date 6 /
3 267. Lu sur 40 objets non retrouvés : ce sont des sortes et des métiers écrits par leur tête (« commune » pour « commune of Romania »,
« director » pour « theatre director », « silent drama film » pour « silent film ») — une réduction que la liste n'offre pas, et que le
cas 26 interdit à dessein. Dans la première phrase du faisceau, 31 noms ou nombres abîmés et 5 noms composés (inventions) : la copie forcée
les rend impossibles.

## Non fait

- Cas 12 non mesuré (aucune donnée multilingue, voir plus haut).
- Cas 10 et 25 : mesures sans pouvoir de séparation sur les jeux existants (2Wiki ne demande jamais l'autre homonyme ; les dialogues ne
  renvoient qu'à la réponse précédente) ; jeu fabriqué pour 25 seulement.
- Cas 6 : le choix des faits à dire (sous-ensemble) n'est pas mesuré, seulement leur ordre.
- Cas 8 : la cohérence est une pénalité (facteur 0,01, décidé par l'utilisateur, réglé ici) ; aucun branchement dans l'interface générative (pas de
  réseau dans ce chantier).
- Cas 9 : la borne « 52 / 58 » prend le sexe de n'importe quelle personne des faits ; le référent exact du mot n'est pas résolu.

## À takalaya

- **Le fait de sexe** : absent de la base de 2Wiki ; c'est lui qui rendrait justes 52 des 58 « genres non donnés » (cas 9).
- **Une lecture « valeurs rattachées »** (cas 8 cohérent, `valeurs_atteignables`) : depuis un ensemble de nœuds déjà dits, les nœuds
  reliés par un fait, en un appel ; fait en Python ici.
- **Les formes par langue** (cas 12) : `form_of` existe, aucune base ne la remplit.
- **La nature dans le résultat de `resolve`** (cas 10, 25) : `follow` la rend, `resolve` non ; le tuteur de l'ellipse la reprend de la
  question (« film »).
- **Les homonymes vrais contre les graphies** (cas 10) : `resolve` mêle des articles homonymes (« Adam's Rib (1923 film) ») et des nœuds de
  lemmes (« dial m murder ») ; un drapeau « est un article » éviterait l'heuristique de la majuscule.
