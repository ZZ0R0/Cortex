# Le système comme machine générale : ce qu'il est, ce qu'il permet, où il s'applique

Ce document décrit le système achevé **en oubliant le langage**. Le texte n'est qu'une
source d'événements parmi d'autres ; ce qui est construit est une machine qui range des
événements structurés, les compte, les indexe dans tous les sens, en dérive des
régularités, et répond à des questions sur ce qu'elle n'a jamais vu, en montrant son
calcul. La question du document : quand on remplace « phrase » par autre chose, qu'est-ce
que la machine fait, à quel coût, et qu'est-ce qu'elle rate.

---

## 1. L'objet : cinq briques, décrites sans référence au langage

### 1.1 — Le nœud : un entier, deux tables

Tout ce qui existe est un entier, attribué par un compteur unique à partir de 1. Un nœud
n'a ni type, ni nom, ni champ : il a **deux tables**, ce qui en sort et ce qui y entre.
Chaque écriture remplit les deux tables (l'arête et son miroir), de sorte qu'on lit un
lien depuis l'une ou l'autre extrémité sans parcourir quoi que ce soit.

Concrètement, le nœud 58 est un tableau trié de lignes `(famille, rôle, cible) → compte`
et un second tableau `(famille, rôle, source) → compte`. C'est tout. Un nœud qui
représente une pièce mécanique, un compte bancaire, une protéine ou un coup d'échecs a la
même forme.

### 1.2 — L'arête : une clé à trois champs et un compte

Une arête dit « depuis ce nœud, dans cette famille, par ce rôle, vers ce nœud, tant de
fois ». Le **rôle est lui-même un nœud** : il n'y a pas de liste fermée de types de
relations. Créer un rôle, c'est créer un entier. Le vocabulaire des relations est ouvert,
et un rôle a lui-même un profil (on peut demander « quels nœuds ont été agent de quoi »).

Le compte est un entier ; à côté vit un flottant, l'écart au hasard (PMI) : « ces deux
nœuds sont reliés 12 fois plus souvent que leurs fréquences ne le prédiraient ». Le PMI se
recalcule en une passe sur toute la base, ou se maintient en direct à chaque écriture par
différence.

### 1.3 — Les familles : quatre tranches d'un même tableau

Les arêtes d'un nœud sont triées par (famille, rôle, cible). Une famille est donc une
**plage contiguë** du tableau ; un (famille, rôle) une sous-plage ; lire « tout ce qui
sort de 58 par le rôle 7 dans la famille 1 » coûte deux recherches binaires et rend une
tranche. Il y a quatre familles, et c'est la seule typologie du système :

- **structure** : de quoi ce nœud est fait (voir 1.4). Immuable une fois écrite.
- **profil** : ce que ce nœud a fait, compté. Le nœud 58 a été « agent » de 91 trois
  cent quarante fois, « patient » de 12 vingt fois. C'est la famille qu'on lit pour la
  similarité et la prédiction.
- **nature** : ce que ce nœud est déclaré être (« 58 est une pompe », « 7 est un rôle »).
  Une déclaration, monotone : rien ne la retire.
- **dérivé** : ce que la passe de nuit a calculé (similaire, instance, exception).
  Jetable, recalculable, séparé du lu.

Le miroir entrant donne les index inverses **gratuitement** : la table entrante du nœud
« pompe » dans la famille structure, c'est la liste de tous les événements dont une
pompe est partie, classés par rôle ; la table entrante de la nature « pompe », c'est la
liste de toutes les pompes.

### 1.4 — Le composé : un événement est un nœud, unique par sa structure

Un événement structuré (« la pompe 12 a surchauffé après le remplacement du joint 4 ») est
un nœud dont la famille structure contient une arête de tête (`kind → surchauffer`) et
une arête par participant (`agent → pompe12`, `après → événement 71`). L'ensemble de ces
arêtes, trié, est le **squelette** ; une empreinte du squelette, vérifiée, retrouve le
nœud. Conséquence : deux événements de même squelette sont **le même nœud**, et son
compte de tête est le nombre de fois où l'événement a été vu. Un participant peut être
un composé (l'événement 71 est lui-même « remplacer{patient: joint 4} ») ; la profondeur
d'imbrication n'a pas de borne et se lit.

À chaque écriture d'un composé, une **projection** écrit dans le profil de chaque
participant, et de chaque tête de sa chaîne : pompe12 →agent→ surchauffer +1. Un
participant apprend donc ce qui lui arrive, sans qu'on ait à parcourir les événements.

Une **requête par sous-structure** (subsomption) prend un squelette partiel (« tête
surchauffer, agent pompe12, sans partie polarité: non ») et rend tous les composés qui le
contiennent, par intersection des tranches entrantes des participants : un tri fusion sur
des listes déjà triées, pas un parcours.

### 1.5 — Les étiquettes, à part : n'importe quel système de nommage

Le graphe ne contient aucune chaîne. À côté, des tables par « langue » : une chaîne d'une
langue désigne une liste de nœuds avec un compte chacun ; un nœud a des étiquettes dans
plusieurs langues. « Langue » est un mot du projet d'origine ; techniquement c'est
**n'importe quel espace de noms** : le français, l'anglais, une nomenclature de pièces,
des codes d'erreur, des identifiants de capteurs, des hachés de commits, une notation
d'échecs, un alphabet phonétique. Un même nœud peut porter un nom dans chacun ; une
requête par chaîne inconnue peut chercher les chaînes proches par distance d'édition
dans un espace de noms donné.

---

## 2. Les opérations, et ce qu'elles coûtent

Mesuré en mode optimisé, un cœur sauf mention :

- **Écrire un événement** (interner ses participants, trouver ou créer le composé,
  projeter) : 100 000 événements à 2 ou 3 participants en 0,21 s.
- **Lire un compte** (« combien de fois 58 →rôle 7→ 91 ») : deux recherches binaires,
  quelques dizaines de nanosecondes.
- **Lire une tranche** (« toutes les cibles de 58 par le rôle 7 ») : deux recherches
  binaires puis une lecture séquentielle.
- **Requête par sous-structure** sur 100 000 événements : 350 µs.
- **Similarité** d'un nœud (voisins communs dans les mêmes rôles, harmonique) : le
  produit des degrés des voisins ; instantané sur des degrés de quelques dizaines, lent
  sur un hub à un million d'arêtes (il faut alors passer par le PMI ou par la couche
  dérivée qui matérialise les 50 plus proches).
- **Un pas de parcours** (allonger une frontière de chemins d'un lien, agréger, tronquer)
  : 20 µs.
- **La passe de nuit complète** (fusions, PMI, similaires, schémas, exceptions, mesure
  des motifs) : 2,2 s pour 100 000 événements sur 16 cœurs. Non mesurée à 10⁸.
- **Ouvrir une base** mappée en mémoire, sans la charger : moins d'une milliseconde ;
  lire dedans ne demande aucune reconstruction. Une base de 10⁸ événements à cinq
  participants : environ 12 Go.
- **Sauvegarder** : une forme déterministe, identique octet à octet d'une machine à
  l'autre, donc comparable par un simple diff ; et une forme plate réimportable.

---

## 3. Les propriétés qui découlent de la forme, et ce qu'elles permettent

**L'identité par la structure rend les événements comptables.** Une base d'événements
classique stocke chaque occurrence ; ici une occurrence de plus est un `+1` sur un nœud
qui existe déjà. Ce que ça permet : les statistiques d'événements complexes (« combien
de fois exactement cette configuration à quatre participants ») sont des lectures, et
la mémoire croît avec le nombre d'événements *distincts*, pas avec le nombre
d'occurrences.

**Le rôle comme nœud rend le schéma ouvert.** Pas de migration quand un nouveau type de
relation apparaît : c'est un entier de plus. Et les rôles se comptent, se comparent, ont
des voisins.

**Les tranches sont des index inverses sans index.** Chaque nœud porte ses propres index
(par famille, par rôle, dans les deux sens). Ajouter un événement met à jour trois ou
quatre tableaux triés ; rien n'est reconstruit.

**Les étiquettes à part rendent le graphe agnostique.** Le même graphe peut être nommé
dans dix systèmes de nommage, et un nœud peut ne pas avoir de nom du tout (un composé
n'en a pas : on le rend par sa structure).

**Les couches rendent l'écriture isolée et l'oubli exact.** Une couche est un jeu de
différences (ajouts, remplacements) sur une base gelée ; une vue est une pile de couches
lue par pliage. Deux écrivains n'ont pas besoin de verrou ; un contexte se jette en un
geste ; une hypothèse s'ouvre et se referme ; la base ne bouge jamais pendant qu'on la
lit, et une nouvelle base se construit à côté avant d'être échangée.

**La couche dérivée rend l'abstraction lisible et jetable.** Les fusions de nœuds
indistinguables, les similarités, les schémas (généralisation d'événements le long de
« est un », avec support, couverture et instances), les exceptions (événements niés qui
contredisent un schéma), et la fiabilité mesurée de chaque façon de prédire (masquer un
participant d'un événement connu, le re-deviner, compter) sont des arêtes ordinaires dans
une couche à part. On les lit, on les conteste, on les efface, on les recalcule.

**Le comblement rend la question ouverte répondable avec sa trace.** Pour un squelette
jamais vu, trois voies : la lecture exacte, le latéral (remplacer un participant par un
similaire), la montée (remplacer un participant par sa classe et chercher un schéma) ;
les négations et les exceptions coupent ; les chemins s'additionnent ; le résultat est
oui / non / inconnu **avec la liste des chemins et leurs scores**. Et le parcours est
paramétré par des curseurs (largeur, profondeur, seuil, rôles suivis), pas par des
poids : changer la façon de raisonner est instantané.

---

## 4. Le même objet, dans d'autres champs

Le test pour savoir si un champ convient : peut-on découper la donnée en **événements à
participants typés** (un prédicat, deux à cinq rôles, des participants qui reviennent) ?
Si oui, tout ce qui précède s'applique tel quel. Ce qui change, c'est ce qu'on met dans
les rôles et les têtes.

**Corrélation d'incidents et d'événements machine.** Une ligne de log est un événement
(`échec{service: paiement, cause: délai, après: déploiement 4711}`). Le compte de tête
dit combien de fois cette configuration exacte est survenue ; le profil de « déploiement
4711 » dit tout ce qui l'a suivi ; la nuit dérive « échec{service: paiement, après:
déploiement de la classe X} » avec ses instances ; la requête par sous-structure trouve
tous les échecs après un déploiement sans polarité négative ; le PMI isole les paires
(cause, service) anormalement fréquentes. Chaque alerte sort avec son chemin.

**Télémétrie et maintenance.** Un relevé est un événement à quantités
(`mesure{capteur: T12, valeur: bar{42}, après: intervention 9}`) ; les nombres sont des
nœuds à valeur, les quantités des composés comparables ; la moyenne pondérée par le
nombre de relevés est une lecture ; la comparaison sur un axe hérite le long des classes
(« les pompes centrifuges sont plus bruyantes que les pompes à membrane » s'applique à
toute pompe de ces classes). La datation par premier et dernier jour, sans horloge,
permet de faire peser 200 relevés récents plus que 50 000 anciens.

**Transactions, fraude, conformité.** Une transaction est `virer{source: compte A, cible:
compte B, montant: euro{1 200}, canal: mobile}`. Le composé unique compte les motifs
répétés ; la similarité par profil trouve les comptes qui se comportent comme un compte
déjà signalé, en listant pourquoi ; les couches isolent les hypothèses d'un enquêteur ;
la trace de chaque verdict est lisible par un auditeur, ce qu'un modèle entraîné ne
donne pas.

**Biologie des interactions.** Une interaction est `lier{ligand: protéine P, récepteur:
R, condition: pH 5}` ; les rôles sont les sites ; « est un » vient d'une ontologie
fournie ; les schémas dérivés sont des régularités par famille de protéines, avec leurs
instances ; les exceptions sont les cas négatifs publiés. Le multi-nommage relie un même
nœud à ses identifiants dans trois bases externes.

**Code et architecture logicielle.** Un appel, une dépendance, une exception levée sont
des événements (`appeler{appelant: f, appelé: g, après: verrouiller{ressource: L}}`) ; les
« langues » sont les langages et les dépôts ; « quelles fonctions appellent g après avoir
pris le verrou L » est une requête par sous-structure ; la nuit fusionne les fonctions
de profil identique (les doublons), et le plan en arbre le long du rôle « dépend de »
donne l'ordre de construction.

**Jeux et stratégie.** Un coup est `jouer{pièce: cavalier, de: g1, vers: f3, après: coup
précédent}` ; une ouverture est un schéma dérivé avec son support ; « ce coup a-t-il déjà
gagné dans cette configuration » est une requête par sous-structure ; la prédiction
masquée mesure la fiabilité de chaque façon de deviner le coup suivant.

**Recommandation et comportement.** Un usage est `consulter{utilisateur: u, objet: o,
contexte: soir}` ; le profil de u est ce qu'il a fait par rôle ; la similarité par
voisins communs dans les mêmes rôles est une recommandation collaborative qui **liste
ses raisons** ; les couches donnent un profil par session, jetable.

**Textes réglementaires, contrats, jurisprudence.** Un article est un schéma lu
(`interdire{action: X, sauf: condition Y}`) ; un cas est une instance ; « ce cas est-il
couvert, par quel article, avec quelle exception » est le comblement, avec les chemins
comme motivation.

Dans tous ces champs, deux choses sont fournies par le champ, pas par la machine : le
**découpeur** qui transforme la donnée brute en événements à rôles (l'analyseur de logs,
le parseur de code, l'ontologie), et la **politique** (quelles primitives enchaîner,
avec quels curseurs, quand s'arrêter, quoi promouvoir la nuit).

---

## 5. Ce qui ne transpose pas, et ce qui n'est pas prouvé

- **Il faut un découpeur.** La machine ne lit rien : elle reçoit des événements déjà
  structurés. La qualité de tout le reste est celle du découpeur, et la machine ne doute
  jamais d'un événement reçu. Sur du texte libre, c'est le point faible ; sur des logs,
  du code ou des transactions, le découpeur existe déjà et est exact.
- **Des comptes, pas des probabilités.** Le verdict du comblement est un rapport de
  scores avec un seuil calibré sur des jeux de tests ; il n'y a ni intervalle de
  confiance ni modèle statistique. Pour de la décision réglementée, la trace est
  l'argument, pas le score.
- **La généralisation suit « est un ».** Sans taxonomie lue ou fournie, la nuit ne
  dérive pas de schéma. Et elle ne monte que de trois niveaux.
- **Le raisonnement est court.** Un pas de similarité, trois niveaux de montée, un
  produit de chaînes borné à 256. Ce n'est pas un prouveur de théorèmes ; c'est un
  moteur de rappel structuré avec généralisation.
- **La fusion par profil est une heuristique.** Deux nœuds aux usages identiques finiront
  fusionnés même s'ils sont distincts ; seule une correction humaine (un `+1` sur une
  différence) les sépare.
- **Les hubs coûtent.** La similarité sur un nœud à un million de voisins n'est pas
  instantanée ; la couche dérivée et le PMI la rendent praticable, au prix d'une nuit.
- **L'échelle au-delà de 10⁵ événements est calculée, pas mesurée.** Les 12 Go à 10⁸ et
  la nuit à 10⁸ sont des extrapolations.
- **Ce n'est pas une base vectorielle.** Il n'y a pas de plongement appris ; la
  proximité est celle des voisins partagés. Deux nœuds qui n'ont jamais partagé un
  voisin sont infiniment loin, quoi que leur nom suggère à un humain.

Ce que la machine apporte de propre, et qui justifie de la sortir de son champ
d'origine : des événements complexes **comptés** et non stockés, des index inverses
**gratuits** dans les deux sens, une abstraction **dérivée avec preuves et jetable**, un
oubli **exact** par couche, et une réponse aux questions jamais vues **avec son calcul
lisible**. Là où ces cinq propriétés valent plus qu'une compréhension du texte libre,
elle a sa place.
