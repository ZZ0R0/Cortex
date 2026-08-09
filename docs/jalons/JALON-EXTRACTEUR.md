# Le modèle d'ingestion — extraction vectorielle du texte

> **Le composant central du projet** (5.6.5 de SPEC-POC).
> On lui donne du texte brut, il remplit toute la mémoire longue durée.
>
> Remplace les jalons V1.a et V1.b, qui séparaient artificiellement ce qui est
> un seul composant.

**État de chaque point :**
`✅` décidé · `🔸` conception proposée, à valider · `⬜` ouvert

---

# 1. Ce qu'il est

| | |
|---|---|
| **Entrée** | du texte brut. Il est le premier maillon, rien ne le précède |
| **Sortie** | le graphe complet — notions, notions composées, liens d'association, liens de chemin avec leurs rôles |
| **Forme** | `✅` **un seul modèle**, pas une chaîne de composants séparés |
| **Ce qu'il remplace** | la décision « qu'est-ce qu'une notion, et qu'est-ce qui est lié à quoi » |
| **Ce qu'il ne remplace pas** | la machinerie de comptage, de tranches, de mesure et d'élagage — elle reste telle quelle |

**Un point qui découle de la spec et qu'il faut avoir en tête pour tout le reste :**
le vecteur d'une notion **est** sa liste de liens (2.2.4). L'extracteur ne produit donc
pas des liens *puis* des vecteurs — **remplir le graphe et vectoriser sont la même
opération.**

---

# 2. Les décisions qui le gouvernent

| # | Décision | Où |
|---|---|---|
| 1 | Les rôles viennent de **la grammaire**, pas de l'exemple ni de la statistique | Q1 |
| 2 | Un groupe est une notion s'il est **grammaticalement bien formé ET récurrent** | Q2 |
| 3 | Le poids vient **du comptage**, pas du jugement du modèle | Q3 |
| 4 | **Noms, verbes, adjectifs et adverbes** sont des notions | Q4 |
| 5 | Un seul modèle, pas une chaîne | Q3 précédent |

## 2.1 — Pourquoi la statistique seule ne pouvait pas donner les rôles

Établi et mesuré, pour mémoire : le comptage de co-occurrence est **symétrique par
construction**. `n(chat, manger)` et `n(manger, chat)` comptent les mêmes occurrences.
La direction n'a jamais été écrite, donc rien ne peut la relire.

Mesure : sur la prédiction de la direction d'une relation, la similarité cosinus obtient
**0,00** ; les motifs orientés obtiennent 0,96 (Roller, Kiela & Nickel 2018).

---

# 3. L'algorithme, déroulé sur une phrase

```
« The black cat quickly ate the small mouse in the kitchen. »
```

## Étape 1 — analyse grammaticale

L'analyseur rend, pour chaque mot : sa **forme de base**, sa **catégorie**, et **de quel
mot il dépend, à quel titre**.

```
cat      NOM        dépend de « ate »   comme sujet
mouse    NOM        dépend de « ate »   comme objet direct
black    ADJ        dépend de « cat »   comme épithète
small    ADJ        dépend de « mouse » comme épithète
quickly  ADV        dépend de « ate »   comme modificateur
kitchen  NOM        dépend de « ate »   comme complément en « in »
ate      VERBE      racine              forme de base : eat
The, the, the   DÉTERMINANT
```

## Étape 2 — les notions

`✅` On garde **noms, verbes, adjectifs, adverbes**. On jette le reste.

```
cat   eat   mouse   black   small   quickly   kitchen
```

**Les déterminants et prépositions ne sont pas jetés par une liste**, mais parce que leur
catégorie grammaticale les exclut. Et ils ne sont pas perdus : **ils sont consommés par
l'extraction des rôles** — c'est `in` qui dit que `kitchen` est un lieu.

## Étape 3 — les notions composées

`🔸` **La grammaire propose, la récurrence dispose.**

Groupes grammaticalement bien formés dans cette phrase :

```
black cat        small mouse        the kitchen
```

Chacun devient une notion **s'il revient assez souvent dans le corpus**. `black cat`
apparu 12 fois : non. `machine learning` apparu 400 000 fois : oui.

**C'est le monde C de Q2**, et voici comment il se règle concrètement :

| Curseur | Effet |
|---|---|
| seuil de récurrence **bas** | la grammaire domine — beaucoup de notions composées, y compris rares |
| seuil de récurrence **haut** | la récurrence domine — peu de notions, seulement les expressions installées |

`⬜` C'est ce seuil qui est à calibrer à l'usage. La grammaire reste un **filtre dur** :
un groupe mal formé n'est jamais une notion, quelle que soit sa fréquence.

### Pas de limite de longueur

`🔸` Le découpage grammatical simple **s'arrête aux prépositions** — mesuré :
`United States Army Corps` d'un côté, `Engineers` de l'autre.

Mécanisme proposé : on part du groupe grammatical, puis **on l'étend tant que la version
plus longue revient assez souvent**. `United States Army Corps of Engineers` apparaît
comme un bloc → on prend le bloc entier.

**C'est le même principe appliqué à la longueur : la grammaire propose, la récurrence
décide jusqu'où.** Aucun paramètre de longueur maximale.

## Étape 4 — les rôles

`🔸` Table de correspondance proposée. **La relation grammaticale ne suffit pas** : le
même « sujet » donne deux rôles différents selon la voix du verbe.

```
« le chat mange la souris »            chat sujet d'un actif   →  agent
« la souris est mangée par le chat »   souris sujet d'un passif →  patient
```

| Relation grammaticale | Condition | Rôle |
|---|---|---|
| sujet | verbe actif | **agent** |
| sujet | verbe passif | **patient** |
| complément d'agent (« par ») | verbe passif | **agent** |
| objet direct | — | **patient** |
| objet indirect | — | **bénéficiaire** |
| complément en « dans », « sur », « à » | lieu | **lieu** |
| complément en « avec », « au moyen de » | — | **instrument** |
| complément temporel | — | **temps** |
| épithète | adjectif | **attribut** |
| modificateur | adverbe | **manière** |
| complément du nom | — | **possession** |

Onze rôles pour la V1, sur les ~26 visés (2.4.5). Les autres s'ajoutent à l'usage.

`⬜` **Limite connue** : pour les compléments, c'est la préposition qui décide, et elle
est parfois ambiguë. « with a knife » est un instrument, « with a friend » un
accompagnement. Même préposition, deux rôles.

## Étape 5 — les triplets émis

```
(cat,      agent,     eat)
(mouse,    patient,   eat)
(black,    attribut,  cat)
(small,    attribut,  mouse)
(quickly,  manière,   eat)
(kitchen,  lieu,      eat)
```

`✅` **La relation est un nœud** : `eat` est une notion à part entière, présente dans le
graphe, que le chemin traverse (2.4.1).

`✅` **Les détours de 2.4.4 sont ici** : `black ──▶ cat` et `small ──▶ mouse` ne
prolongent pas l'action, ils qualifient. C'est pour eux que les adjectifs devaient être
des notions.

## Étape 6 — le comptage

`✅` Chaque triplet incrémente un compteur. **La clé passe de `(a, b)` à `(a, rôle, b)`.**
Tout le reste — répartition en tranches, tri, agrégation, information mutuelle locale,
élagage — **est déjà écrit et ne bouge pas.**

## Étape 7 — les deux lectures

`✅` C'est ce qui satisfait la contrainte d'origine unique (2.4.3), **littéralement** :

| Lecture | Résultat |
|---|---|
| **on somme sur tous les rôles** | `cat ─ eat` pondéré, **non typé** — le lien d'association |
| **on tranche par rôle** | `cat --agent--▶ eat` — le lien de chemin |

**Une source, deux sorties. Il n'y a pas d'alignement à faire parce qu'il n'y a jamais eu
deux graphes.**

---

# 3 bis. Zéro perte d'information

`✅` **Tout ce que la phrase contient doit se retrouver dans le chemin vectoriel.**
Aucune information ne doit être irrémédiablement perdue à l'ingestion.

## 3bis.1 — Ce que ça oblige

La forme de base seule ne suffit pas. `ate` réduit à `eat` a perdu le passé ; `the mice`
réduit à `mouse` a perdu le pluriel et le défini.

Il faut donc, **à chaque traversée**, conserver les traits que la forme de base a effacés :

| Sur un verbe | temps, mode, aspect, personne, nombre, **négation** |
| Sur un nom | nombre, défini ou indéfini |
| Sur un adjectif | degré — `grand`, `plus grand`, `le plus grand` |
| Sur l'ensemble | modalité — `peut`, `doit`, `pourrait` |

## 3bis.2 — Où ces traits vivent

`✅` **Sur la traversée, pas sur le nœud.**

C'est le même endroit que le rôle (2.4.2), et pour la même raison : le nœud `eat` est la
**même notion** que la phrase dise « eats » ou « ate ». Le temps appartient à cet
emploi-là, pas à l'idée. Mettre le temps sur le nœud dupliquerait la notion, ce que 2.5
interdit explicitement.

## 3bis.3 — La distinction qui évite l'explosion combinatoire

`✅` **Les traits entrent dans le chemin. Ils n'entrent pas dans le graphe.**

| | Contenu | Traits |
|---|---|---|
| **Le graphe** — mémoire longue durée | `(cat, agent, eat)` compté sur tout le corpus | **non** |
| **Le chemin** — une lecture, transitoire | `(cat, agent, eat)` + temps passé, singulier, affirmatif | **oui** |

**Pourquoi :** le graphe est du savoir général — *les chats mangent les souris*. Qu'une
phrase particulière ait dit « ate » plutôt que « eats » est un détail d'occurrence, pas
une connaissance. Et compter les traits ferait exploser la clé du compteur.

C'est exactement la distinction des deux sortes de liens de 2.4.3 : l'association est
permanente, le chemin est transitoire.

`✅` **L'exigence de zéro perte porte donc sur le chemin, pas sur le graphe.** Le graphe
est un résumé par accumulation — c'est ce que compter veut dire.

## 3bis.4 — L'exception : la négation

`⬜` **Un trait doit entrer dans le graphe : la négation.**

```
« cats do not eat vegetables »
```

Compté naïvement, ça produit `(cat, agent, eat)` et `(vegetable, patient, eat)` —
**le graphe enregistre exactement le contraire de ce que la phrase dit.**

Ce n'est pas un détail d'occurrence, c'est une inversion du savoir. Il faut donc soit
écarter les phrases négatives au comptage, soit leur donner leur propre place. Non
tranché.

## 3bis.5 — Point ouvert

`⬜` **La liste exacte des traits à conserver.** L'exigence est « tout », mais il faut
l'écrire : chaque trait non listé est un trait perdu, et le perdre est irréversible.

---

# 4. Où vivent les rôles

`🔸` Proposition. Le point était laissé ouvert par la spec (2.4.6) : le rôle **n'est pas
un nœud**, c'est de la structure portée par la traversée — mais notre stockage actuel est
une liste de liens plate, sans place pour une annotation.

**Un seul comptage, deux structures écrites sur le disque :**

| Structure | Contenu | Sert à |
|---|---|---|
| **Associations** | pour chaque notion, ses liens pondérés — le format actuel, inchangé | la lecture humaine, la diffusion, l'adressage |
| **Chemins** | pour chaque notion, ses liens pondérés **plus un rôle** par lien | le parcours raisonné, le cinquième curseur |

La redondance sur le disque est assumée : les deux viennent du même tenseur, donc
l'origine reste unique. Le rôle tient sur un octet — vingt-six valeurs possibles.

---

# 5. Ce que ce modèle supprime — mesuré, pas supposé

Quatre bricolages qu'on a passé la session à rustiner disparaissent **par construction**,
parce qu'ils étaient tous des substituts d'analyse grammaticale.

| Ce qu'on avait bricolé | Ce qui le remplace | Vérifié |
|---|---|---|
| Lemmatiseur par règles de suffixe | la forme de base rendue par l'analyse | `released→release`, `including→include`, `ended→end`, `backed→back` ✅ |
| Détection des noms propres par la casse | la catégorie grammaticale | `Kansas → Kansas [nom propre]` ✅ |
| Règle de fréquence pour `united` | la catégorie, qui distingue les deux emplois | `united→unite [verbe]` et `United→United [nom propre]` ✅ |
| Liste fermée de mots de liaison | la catégorie grammaticale | déterminants et prépositions écartés par leur nature ✅ |

**Sept cas sur huit corrigés.** Le huitième résiste : `« He turned left at the corner »`
donne encore `left → leave [verbe]`. C'est le bug `leave → right` qu'on avait trouvé, et
il survit.

`⬜` Limite acceptée pour la V1.

---

# 6. Le coût — mesuré

| | |
|---|---|
| Débit d'analyse | **9 382 mots/s** sur un processus |
| Corpus | 3,13 G de mots bruts |
| **Sur 32 processus** | **2,9 h** |
| Matériel | processeur seul. **Le GPU ne sert pas** |

À comparer aux 14 min 29 s de la construction actuelle : facteur 12. On passe d'un quart
d'heure à une demi-journée, pour tout le pilier « intelligence configurable ».

---

# 7. La structure de données

La clé du compteur passe de deux champs à trois.

```
aujourd'hui   code = a × N + b
demain        code = a × N × R  +  b × R  +  rôle
```

Avec 300 000 notions et 26 rôles, la valeur maximale reste très en dessous de la capacité
d'un entier 64 bits. **Le tri, la répartition en tranches et l'agrégation fonctionnent
sans modification.**

`⬜` Taille attendue : le cadre de référence produit ~130 M de triplets non nuls sur un
corpus de taille comparable, pour un tenseur de 1,1 Go. À vérifier chez nous.

---

# 7 bis. Construction — ce que l'exécution a établi

## 7bis.1 — La stack retenue

| Choix | Décision | Raison |
|---|---|---|
| Analyseur | **spaCy `en_core_web_lg`** | Stanza ~10× plus lent : 30 h contre 2,2 h. Disqualifiant |
| Composants | **reconnaissance d'entités désactivée** | mesuré : 11 571 → 15 863 mots/s, +37 % sur un composant inutilisé |
| Parallélisme | **le nôtre**, celui de spaCy coupé | le nôtre est mesuré et réglé ; deux niveaux se marcheraient dessus |
| Analyse | **mise en cache sur disque** | voir 7bis.2 |
| Contenu du cache | **sans les traits morphologiques** | ils vont dans le chemin, pas dans le graphe (3bis.3) |

**Deux modules, séparés exprès :** `analyse.py` est le seul qui connaît spaCy ;
`extraction.py` porte la logique et se teste sans analyseur. Changer d'analyseur
n'obligera pas à réécrire la logique.

## 7bis.2 — Le cache change la nature du travail

| | Mesuré |
|---|---|
| Analyse, une seule fois, 32 processus | **2,2 h** |
| Taille du cache | **22 Go** |
| **Une relecture complète** | **6 min** — 21× plus rapide |
| Triplets attendus | ~1,3 G |

`✅` **Recalibrer le seuil de récurrence ou la table des rôles coûte 6 minutes au lieu de
2 h 12.** Sans le cache, on ne calibrerait pas, on devinerait.

**Un chiffre qui dit la nature du graphe :** 1,3 G triplets contre 8,5 G paires
aujourd'hui — six fois moins. Une fenêtre de 5 mots relie tout ce qui passe ; une
relation syntaxique ne relie que ce qui est réellement construit ensemble. **Moins de
liens, mais chacun veut dire quelque chose.**

## 7bis.3 — Quatre défauts trouvés en exécutant

Aucun n'était visible à la lecture du code. Les deux derniers auraient corrompu le graphe
**en silence**.

**1. Le complément d'agent des passifs était perdu.** L'analyseur marque le « par » d'un
passif avec la relation `agent`, pas `prep`. Sans ce cas, le vrai agent d'une phrase
passive disparaît — et le critère 3.3 tombe.

**2. Toutes les définitions `X is Y` étaient perdues.** La copule est la racine de la
phrase et n'est pas une notion : en remontant on tombait sur la racine et les deux
triplets disparaissaient. **C'est la structure la plus importante d'un graphe de
connaissances.** Corrigé en faisant porter la structure par l'attribut — traitement des
grammaires de dépendances universelles. Nouveau rôle : `identite`.

**3. Les indices de gouverneur étaient décalés par la ponctuation.** L'analyseur numérote
dans le document complet ; le cache retire la ponctuation. Chaque virgule décalait tous
les gouverneurs suivants. **Aucune erreur levée : des triplets faux.** Les phrases de test
se terminant par un point restaient justes par hasard.

**4. La coordination — le plus gros trou, 9,4 % des relations**, plus que toutes les
autres pertes réunies.

```
« Cats and dogs eat fish »
    cats  nsubj -> eat      cats reçoit « agent »
    dogs  conj  -> cats     dogs ne recevait rien
```

**Dans toute énumération, seul le premier élément était relié.** Un article
encyclopédique en est plein. La coordination n'est pas un rôle mais un **héritage** : un
membre reprend la relation et le gouverneur de celui auquel il se coordonne, en remontant
la chaîne pour les énumérations à plus de deux termes.

## 7bis.4 — Couverture de la table des rôles

Mesurée sur du texte réel : part des relations grammaticales qui produisent un triplet.

| Version | Couverture |
|---|---|
| Table initiale | 77 % |
| + apposition, subordonnées, complétives | 88 % |
| + coordination | **97 %** |

Les 3 % restants forment une queue sans rien de significatif — aucune relation au-dessus
de 1,2 %, l'essentiel étant des gouverneurs non porteurs de sens (1,2 %) et des
prépositions orphelines (0,5 %).

`✅` **C'est la mesure de ce qui est rejeté qui a révélé le défaut n°4.** Compter les
triplets émis ne l'aurait jamais montré : il manquait ce qu'on ne savait pas manquer.

## 7bis.5 — Tests de régression

`tests/test_extraction.py` — neuf cas, chacun correspondant à un défaut constaté ou à un
critère du jalon : rôles de base, passif contre actif, copule, négation, indices après
ponctuation, groupes sans limite de longueur, contiguïté, coordination, apposition.

# 7 ter. Le critère de reconstitution, et ses limites

## 7ter.1 — Le critère

`✅` **On doit pouvoir retrouver la phrase de départ à partir des arêtes qui l'ont
désassemblée.**

Ce n'est pas une propriété décorative : c'est ce qui distingue un ensemble d'assertions
d'un chemin. Une phrase est **un parcours**, pas une collection de faits indépendants.

## 7ter.2 — Une erreur de conception corrigée : le mot « triplet »

Le terme vient de l'assistant, pas du projet — zéro occurrence dans les échanges
d'origine. Il a été introduit en assimilant `chat → manger → souris` à un **triplet RDF**,
présenté comme « forme équivalente ».

**Ce n'était pas équivalent :**

| Ce que le projet décrit | Ce qui avait été importé |
|---|---|
| un **parcours** — on part, on traverse, on arrive | une assertion isolée |
| un **mouvement**, donc un ordre | pas d'ordre |
| le sens vient de la trajectoire | le sens est dans l'énoncé |

La réduction s'était propagée jusqu'au code, où la sortie de l'extracteur était une
liste d'arêtes plates.

`✅` **La résolution n'est pas de stocker des chemins.** Un chemin est un parcours *dans*
le graphe ; ce qui doit être stocké, ce sont **toutes les arêtes qui le rendent
parcourable**. Le problème n'était donc pas la représentation mais **l'exhaustivité de
l'extraction** — chaque arête absente est un chemin impossible.

## 7ter.3 — Ce que l'exhaustivité a exigé

Quatre défauts trouvés en testant des phrases à structure fine :

**1. Les marqueurs de subordination étaient perdus.** `while`, `if`, `then`, `because`
donnaient tous la même arête `circonstance`. Or c'est le marqueur qui dit **comment** deux
actions sont liées.

```
Robert runs WHILE he sings   ->  simultané
The cat eats THEN sleeps     ->  séquence
IF it rains, ...             ->  condition
```

`✅` Le marqueur est capturé et détermine le rôle (table `MARQUEURS`, 30 entrées).

**2. Le sujet ne se propageait pas aux verbes liés.** « Robert runs and sings » ne
produisait aucune arête pour `sings`.

**3. Un sujet pronominal bloquait la propagation.** « Robert can swim but **he** cannot
fly » : `fly` avait bien un sujet, mais un pronom — qui ne désigne personne dans le
graphe. `✅` Un pronom sujet dans une coordination reprend désormais le sujet nominal du
coordonnant.

**4. L'arête de coordination était détruite par la propagation.** En faisant hériter le
coordonné de son coordonnant, on effaçait le lien `mais` / `puis` — c'est-à-dire tout le
mouvement. `✅` Elle est relevée avant propagation.

**Résultat sur les deux exemples de référence :**

```
« Robert runs while he sings »        « The cat eats the blue mouse, then goes to sleep »
   (robert, agent, run)                  (cat, agent, eat)
   (robert, agent, sing)                 (mouse, patient, eat)
   (sing, simultane, run)                (blue, attribut, mouse)
                                         (cat, agent, go)
                                         (go, sequence, eat)
                                         (sleep, destination, go)
```

Quatre tests de reconstitution ajoutés — ils ne vérifient pas qu'une arête existe, mais
que **l'ensemble suffit à remonter la phrase**.

## 7ter.4 — Les limites, franchement

Ce qui ne se reconstitue **pas** aujourd'hui :

| Limite | Exemple | Gravité |
|---|---|---|
| **Anaphore générale** | « Robert entre. **Il** s'assoit. » — le pronom d'une phrase à l'autre n'est pas résolu. Seule la coordination interne est couverte | **élevée** — demande un modèle de coréférence |
| **Modalité** | « Robert **peut** nager » — `can`, `must`, `may` sont perdus. Le graphe dit qu'il nage | **élevée** — inverse le sens |
| **Quantification** | « **Tous** les chats », « **aucun** chat », « **certains** chats » — le déterminant est écarté avec les mots outils | **élevée** — un fait universel et un fait particulier deviennent identiques |
| **Erreurs de l'analyseur** | « All cats hunt mice » est lu comme un nom composé `cats hunt`. Rien à corriger de notre côté | moyenne — dépend du modèle |
| **Portée** | « le vieux chat et chien » — l'adjectif porte-t-il sur les deux ? | moyenne |
| **Prépositions ambiguës** | « with a knife » instrument, « with a friend » accompagnement | faible |
| **Ordre du parcours** | les arêtes disent qui est relié à quoi, pas dans quel ordre lire | `⬜` non tranché |

`⬜` **Les trois premières sont les vraies.** Modalité et quantification ne sont pas des
raffinements : elles changent la valeur de vérité de ce qui est stocké. Elles sont
capturables — les traits morphologiques sont conservés — mais demandent une décision sur
où les mettre, et cette décision n'est pas prise.

`⬜` **La question ouverte de l'ordre :** les arêtes établissent qu'on peut aller de
`manger` à `dormir` par une arête `séquence`. Elles n'établissent pas qu'on lit `manger`
d'abord. Est-ce une propriété de l'arête, ou quelque chose que le raisonneur reconstruit
au parcours ?

# 7 quater. Premier graphe typé — audit complet

Construit sur Wikipédia anglais intégral. **682 300 notions, 196 256 reliées,
2 317 034 liens, 71 rôles, degré moyen 11,8.** Analyse 4 h + comptage 30 min.

Ce qui marche : les rôles distinguent réellement — `guitar --patient--> play`,
`guitar --composant--> riff`, `guitar --conjonction--> vocal`. Les notions composées
émergent d'elles-mêmes par récurrence. La négation est encodée (22 rôles niés sur 71).

**Six défauts trouvés par audit systématique, avant toute reconstruction.**

## 7quater.1 — Les notions composées sont totalement mortes `⛔ grave`

```
355 050 notions composées · 0 avec liens · 0 comme cible d'un lien
```

**Cause racine :** `triplets()` et `groupes()` sont deux fonctions indépendantes qui ne
communiquent pas. Les groupes sont comptés comme notions, mais l'extraction des arêtes ne
travaille que sur les mots simples — une notion composée **n'existe pas dans le monde de
`triplets()`**.

```
« The United States Army built the dam »
   notions()  : united, states, army, build, dam
   groupes()  : united states, states army, united states army
   triplets() : (united, composant, states) (states, composant, army) (army, agent, build)
                                                        ^ aucune arête ne cite un groupe
```

**Correctif :** fusionner les deux. Les mots d'un groupe retenu doivent être remplacés par
le nœud composé **avant** l'extraction des arêtes, pas comptés à côté.

**C'est ce qui annule la moitié du travail** : 52 % des notions du graphe sont inertes.

## 7quater.2 — Les sections de navigation de Wikipédia dominent `⛔ grave`

`also` est la notion la plus fréquente du graphe. `references` 7ᵉ, `link` 28ᵉ, `see` 31ᵉ,
`external` 36ᵉ.

**Cause :** le corpus contient les titres de section — mesuré : 55 319 « References »,
37 702 « External links », 21 535 « See also », 3 861 « Further reading ». Le nettoyage de
6.4 retirait le balisage de tableau, pas ces sections.

**Correctif :** les retirer à l'export, comme le balisage. Elles ne portent aucun savoir —
ce sont des étiquettes de navigation.

## 7quater.3 — Le seuil de comptage tue 40 % des notions simples `⛔ grave`

```
130 994 notions simples orphelines sur 327 250
fréquence médiane des orphelines : 159   ·  des reliées : 530
degré médian des notions reliées : 2
```

**Cause :** un triplet est gardé s'il apparaît **20 fois**. Or une notion vue 159 fois
produit ~65 triplets, répartis sur des dizaines de couples `(source, rôle, cible)` — chacun
tombe sous le seuil. **Le seuil de 20 venait du comptage de paires**, où une fenêtre de
5 mots produit 4,5 paires par mot ; l'extraction typée n'en produit que 0,41.

**Correctif :** descendre `compte_min` à 3 ou 5. Un facteur 11 sépare les deux régimes.

## 7quater.4 — Liens réflexifs `⚠ moyen`

39 683 liens (1,7 %) relient une notion à elle-même : `cat --identite--> cat`,
`guitar --conjonction--> guitar`. Sans intérêt, et ils occupent le haut des listes.

**Cause :** deux occurrences du même mot dans une phrase produisent une arête entre elles.

**Correctif :** écarter `source == cible` à l'émission.

## 7quater.5 — Les formes vides et parasites `⚠ moyen`

450 notions vides, 2 950 de deux caractères ou moins, 17 588 contenant des chiffres.
La notion la plus fréquente du graphe est **la chaîne vide**.

**Correctif :** filtrer à la construction du vocabulaire.

## 7quater.6 — Le rôle `composant` sature `⚠ moyen`

35,3 % de tous les liens, trois fois plus que le deuxième. Il vient de `compound` —
la relation interne d'un groupe nominal.

**Ce n'est pas un défaut en soi : c'est le symptôme de 7quater.1.** Ces liens sont
précisément ceux qui *devraient* être absorbés dans des notions composées. Corriger le
premier défaut devrait faire fondre celui-ci.

## 7quater.7 — Ordre de correction

| # | Défaut | Effet attendu |
|---|---|---|
| 1 | Fusionner groupes et triplets | rend vivantes 355 050 notions, fait fondre `composant` |
| 2 | Retirer les sections de navigation | libère le haut du classement |
| 3 | `compte_min` 20 → 3 | rend potentiellement 130 994 notions au graphe |
| 4 | Écarter les liens réflexifs | −1,7 % de bruit |
| 5 | Filtrer les formes vides et parasites | −20 000 notions inutiles |

**Les corrections 1, 3, 4 et 5 ne touchent que le comptage — 30 minutes de recalcul.**
Seule la correction 2 exige de refaire l'analyse, soit 4 h. C'est exactement ce pour quoi
le corpus analysé existe.

# 8. Ce qui reste ouvert

| # | Question | Nature |
|---|---|---|
| 1 | Le seuil de récurrence des notions composées | calibration à l'usage |
| 2 | Jusqu'où étendre un groupe au-delà du découpage grammatical | conception |
| 3 | Les compléments ambigus — « with » instrument ou accompagnement | limite connue |
| 4 | Le jeu de rôles complet — 11 posés sur ~26 visés | s'étend à l'usage |
| 5 | La taille réelle du tenseur chez nous | à mesurer |
| 6 | Le point d'entrée d'un chemin — commence-t-il toujours au même type de nœud | conception |

---

# 9. Ce que le cadrage de takalaya change pour l'ingestion

La base de données du système est spécifiée à part, dans le dépôt **takalaya**
(`takalaya/SPECS-GLOBALES.md`, `SPECS-A-CADRER.md`). Son cadrage a des
conséquences directes sur cette phase d'ingestion.

## 9.1 — La sortie de l'extraction change de forme

`✅` **L'extraction ne produit plus des triplets plats agrégés, mais des chemins-
événements** (décision D1+D3 de takalaya, « monde B ») :

- chaque verbe devient un **nœud-événement** ; les rôles pointent vers lui ;
- un chemin peut pointer vers un chemin (**réification** : « croire que… ») ;
- les chemins identiques sont **dédupliqués et pondérés** par fréquence ;
- l'association (le graphe non typé) devient une **vue dérivée**, plus un stockage.

**Conséquence concrète :** le comptage de triplets actuel (`cortex/comptage.py`,
le graphe typé `(source, rôle, cible)`) est une **étape intermédiaire**. La cible
est l'émission de chemins-événements vers takalaya. `extraction.py` reste
largement valide — il produit déjà rôles, détours, réification partielle — mais sa
sortie doit être structurée en événements, pas en triplets binaires.

## 9.2 — Les traits sont partitionnés

`✅` Décidé côté takalaya (D1bis, D2, D4) :

- **traits de vérité** (négation, modalité, temps-qui-change-le-sens) → font partie
  de l'identité du chemin, l'extraction doit les **attacher au nœud-événement** ;
- **traits de surface** (nombre, défini, temps neutre, flexion) → **distributions
  accumulées**, l'extraction les fournit, takalaya les agrège ;
- **quantification** (`all`, `no`) → attachée à l'**arête de rôle**.

L'extraction doit donc **remonter ces traits** (elle les a, ce sont les traits
morphologiques déjà conservés dans le corpus analysé), et les **étiqueter** selon
cette partition.

## 9.3 — Deux composants d'ingestion, hors V1

`✅` Décidés hors périmètre V1 (D6, D7 de takalaya) :

| Composant | Décision | Raison |
|---|---|---|
| **Coréférence inter-phrases** | hors V1 | composant NLP lourd ; Wikipédia est surtout descriptif, impact modéré |
| **Synonymie externe** (WordNet…) | hors V1 | casserait l'origine unique — un lien qui ne vient pas du corpus |

Quand ils arriveront, ils produiront des chemins que takalaya stocke déjà : rien à
changer dans la base, tout dans l'ingestion.

## 9.4 — Ce qui reste dans Cortex, ce qui passe à takalaya

| | Où |
|---|---|
| Analyse grammaticale, extraction des chemins, rôles, traits | **Cortex** (ingestion) |
| Coréférence, synonymie (plus tard) | **Cortex** (ingestion) |
| Stockage des chemins, déduplication, pondération, colonnes | **takalaya** (base) |
| Association dérivée, proximité, parcours | **takalaya** (base) |
| Décodeur verbal (restitution) | **Cortex**, consomme takalaya |
