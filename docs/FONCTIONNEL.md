# Ce que le système fait, une fois fini

Ce document décrit le système **achevé** (takalaya + Cortex), fonction par fonction : ce
que chaque capacité fait, ce qu'elle permet techniquement, ce qu'elle ne permet pas. Il
ne parle ni de l'état d'avancement, ni de l'usage pour lequel le projet a été conçu.
Son but : pouvoir juger si ces capacités servent ailleurs.

Le fil rouge des exemples : un corpus de rapports de maintenance industrielle (des
milliers de phrases du type « la pompe P12 a surchauffé après le remplacement du joint »).
Rien du projet d'origine n'y apparaît.

---

## 1. Un graphe de faits construit par comptage, sans entraînement

**Ce que ça fait.** On lui donne du texte. Il en sort des *notions* (pompe, joint,
surchauffe), des *rôles* (agent, patient, cause, lieu, instrument…) et des *faits* : une
phrase devient un nœud composé, « surchauffer{agent: pompe P12, après: remplacement{patient:
joint}} ». Deux phrases de même structure deviennent **le même nœud**, dont le compte
monte. Chaque notion garde en plus son *profil* : combien de fois elle a tenu chaque rôle
vis-à-vis de chaque autre notion (« pompe a été agent de surchauffer 340 fois »).

**Ce que ça permet.**
- Répondre à « combien de fois a-t-on lu exactement ceci ? » et « dans quelles phrases la
  pompe est-elle l'agent ? » par des lectures directes, pas par une recherche.
- Une mesure d'écart au hasard sur chaque lien (le PMI : « joint » et « fuite » apparaissent
  ensemble 12 fois plus que ce que leurs fréquences prédiraient), donc un tri des liens
  qui écarte les mots fréquents sans liste noire.
- Une similarité entre notions **par leurs voisins dans les mêmes rôles**, sans vecteur
  appris : deux pompes qui subissent les mêmes pannes après les mêmes interventions sont
  proches, et on peut lire *pourquoi* (les voisins communs sont listés).
- Une base de 10⁸ faits tient en ~12 Go, s'ouvre en moins d'une milliseconde sans être
  chargée en mémoire, et se sauvegarde sous une forme identique octet à octet d'une
  machine à l'autre (donc comparable par un simple diff).

**Ce que ça ne permet pas, à regarder en face.**
- La qualité du graphe est celle de l'extracteur de rôles en amont. Sur du texte propre
  et répétitif (rapports, logs, notices, code), l'analyse grammaticale suffit ; sur de
  la prose libre, ironique ou elliptique, les rôles seront faux une fois sur cinq et le
  graphe l'apprendra sans broncher. Il n'y a aucun mécanisme qui doute d'une lecture.
- Le comptage ne capture que ce qui est **dit**. Ce qui est implicite pour tout lecteur
  humain (« une pompe qui surchauffe s'arrête ») n'existe pas tant que personne ne l'a
  écrit. Un modèle de langue entraîné le sait ; ce système ne le sait pas.
- Deux notions différentes qui portent la même chaîne dans la même langue sont
  confondues à l'entrée ; la séparation (polysémie) repose sur des comptes par sens qui
  ne se remplissent que si quelque chose en amont a déjà distingué les sens.

---

## 2. Un même savoir sous plusieurs langues, sans traduction pivot

**Ce que ça fait.** Le graphe ne contient aucun mot. Les mots vivent à côté, par langue,
chacun pointant vers les notions qu'il désigne avec un compte. « pump » en anglais et
« pompe » en français peuvent désigner la même notion ; « souris » en français désigne
deux notions (l'animal 940 fois, le périphérique 140 fois). Le son est traité comme une
langue de plus : « /vɛʁ/ » désigne ver, verre, vert.

**Ce que ça permet.**
- Interroger en anglais un savoir lu en français, dès qu'un dictionnaire ou un alignement
  a lié les mots aux mêmes notions. Pas de traduction : la question et le savoir
  touchent les mêmes nœuds.
- Obtenir, pour un mot, la liste de ses sens possibles avec leur fréquence, et laisser
  l'appelant choisir par le contexte.
- Retrouver un mot mal orthographié ou inconnu par distance d'édition parmi les mots de
  longueur voisine (« chattes » → « chatte » à une lettre), et passer d'une forme fléchie à
  sa forme de base et inversement.
- Ajouter un vocabulaire « langue » qui n'en est pas une : des codes d'erreur, des
  références de pièces, des identifiants de tickets, tous reliés aux mêmes notions que
  les mots.

**Limite.** L'alignement entre langues n'est pas automatique : il vient d'un dictionnaire
fourni, ou d'une fusion nocturne de notions qui ont exactement le même profil, ce qui
exige des profils riches (dix voisins au moins). Sur un petit corpus bilingue, les deux
langues restent deux graphes disjoints.

---

## 3. Des phrases dans des phrases : la portée, la négation, l'enchâssement

**Ce que ça fait.** Un fait peut être partie d'un autre fait : « le technicien croit que
[la pompe a surchauffé] ». La négation, la modalité, le temps, la quantification sont
des parties du fait, pas des attributs de la notion : « aucune pompe n'a surchauffé » est
un fait distinct de « la pompe a surchauffé », et le système sait lequel est nié. Les
nombres sont des nœuds avec une valeur ; « 20 bars » est un fait « bar{valeur: 20} ».

**Ce que ça permet.**
- Ne pas apprendre le contraire de ce qu'on lit : « X n'a pas provoqué Y » ne renforce
  pas « X provoque Y ».
- Distinguer un fait affirmé d'un fait rapporté (« le rapport dit que… ») : la profondeur
  d'enchâssement se lit, et une question ne prend par défaut que les faits de premier plan.
- Comparer des quantités (« quelle pompe a la pression la plus haute ? ») et faire des
  moyennes pondérées par le nombre de lectures.
- Dater chaque fait (premier et dernier jour de lecture) sans horloge dans la base, donc
  pondérer par la récence : 50 000 lectures anciennes peuvent peser moins que 200
  récentes.

**Limite.** La portée est lue par l'extracteur en amont ; si celui-ci rate un « ne… pas »,
le système apprend le contraire, avec le même aplomb. La conversion d'unités n'existe
pas : « 20 bars » et « 2 MPa » sont incomparables.

---

## 4. Répondre à ce qui n'a jamais été lu, en montrant le chemin

**Ce que ça fait.** Pour une question dont la forme exacte n'est pas dans la base
(« la pompe P7 va-t-elle surchauffer après un remplacement de joint ? », alors qu'on n'a
lu que P12), le système cherche par trois voies : la lecture exacte, le **latéral**
(P7 ressemble à P12 par ses voisins : ce qui vaut pour P12 vaut peut-être pour P7), la
**montée** (P7 est une pompe centrifuge, et « les pompes centrifuges surchauffent après
un remplacement de joint » a été lu ou déduit). Il additionne les chemins pour, soustrait
les chemins contre (les négations, les exceptions), et rend un verdict oui / non /
inconnu **avec la liste des chemins**, chacun avec son score.

**Ce que ça permet.**
- Une réponse dont l'explication est le calcul lui-même, pas un texte produit après coup.
  Chaque pas est une arête que quelqu'un a écrite ou que la nuit a dérivée, et on peut
  la lire, la contester, la supprimer.
- Régler la façon de raisonner par des curseurs (largeur, profondeur, seuil, rôles
  suivis) plutôt que par des poids : un réglage large et court fait de l'association,
  un réglage étroit et long fait de la déduction, sans rien recharger.
- Un plan en arbre le long de rôles choisis (« pour faire X il faut Y, pour Y il faut Z »),
  une comparaison sur un axe par héritage (« les pompes centrifuges sont plus bruyantes
  que les pompes à membrane » s'applique à toute pompe de ces classes).

**Ce que ça ne permet pas.**
- Le raisonnement n'est pas plus profond que trois niveaux de généralisation et un pas
  de similarité ; il ne fait pas d'inférence en chaîne longue (« si A alors B, si B alors
  C, donc C ») au-delà de ce que les curseurs autorisent, et le coût monte en produit des
  chaînes.
- Le seuil de verdict est une constante calibrée sur un jeu de tests ; il n'y a pas de
  probabilité au sens statistique, seulement un rapport de scores.
- C'est un moteur de réponse fermée. La génération de texte libre repose sur un
  composant séparé (un petit modèle de langue conditionné sur le chemin), qui n'a pas la
  garantie d'auditabilité du reste.

---

## 5. L'abstraction comme des faits dérivés, avec leurs preuves

**Ce que ça fait.** Chaque nuit, le système relit la base et écrit dans une couche à
part : les notions indistinguables (mêmes voisins, mêmes rôles) sont fusionnées ; les
50 plus proches de chaque notion sont matérialisés ; des **schémas** sont déduits par
généralisation des faits (de 12 rapports « surchauffer{pompe Pn, après: remplacement
{joint}} », le fait « surchauffer{pompe centrifuge, après: remplacement{joint}} », avec
son support, sa couverture et ses huit instances en preuve) ; les faits niés qui
contredisent un schéma deviennent des **exceptions** ; et la fiabilité de chaque façon de
raisonner est mesurée en cachant une partie de faits connus et en la re-devinant.

**Ce que ça permet.**
- Une abstraction lisible : un schéma est un nœud comme un autre, avec ses instances ;
  on peut le lire, le refuser, le supprimer, et la base repart sans lui.
- Une séparation nette entre le lu et le déduit : la couche dérivée est jetable et se
  recalcule ; effacer une nuit ne touche à rien de ce qui a été lu.
- Des confiances **mesurées** sur le corpus lui-même (« la lecture directe prédit la
  bonne pièce 71 % du temps pour ce verbe »), qui pondèrent les réponses de la section 4.
- La détection de doublons et de fautes de frappe par le profil, pas par la chaîne :
  deux références de pièce écrites différemment mais toujours dans les mêmes phrases
  finissent fusionnées.

**Limites.**
- La généralisation ne monte que le long de « est un » lu dans le corpus ; sans
  taxonomie (lue ou fournie), pas de schéma.
- La fusion par profil est une heuristique à seuil ; elle fusionnera un jour deux
  choses distinctes aux usages identiques, et rien ne la contredira sauf un humain.
- Le coût : une nuit complète sur 10⁵ faits prend quelques secondes sur 16 cœurs ; à
  10⁸ faits, elle se compte en heures et n'a pas été mesurée.

---

## 6. Des couches d'écriture indépendantes et jetables

**Ce que ça fait.** La base est gelée. Tout ce qu'un contexte écrit (une session, un
document, un utilisateur) va dans une **couche** de différences posée dessus ; lire à
travers une pile de couches donne la vue de ce contexte. Plusieurs couches coexistent
sans se voir. Une couche se gèle, se jette, ou se verse dans la base ; au versement, les
faits identiques nés dans des couches différentes fusionnent.

**Ce que ça permet.**
- Oublier exactement : jeter un document, une session, un utilisateur = jeter sa couche,
  en un geste, sans recalcul.
- Plusieurs écrivains simultanés sans verrou sur la base ; des lecteurs qui ne
  s'arrêtent jamais pendant qu'une nouvelle base se construit à côté.
- Des hypothèses : ouvrir une couche, y écrire « et si… », interroger, jeter.
- Un historique par version (chaque gel est une version) et la détection des conflits
  quand deux couches ont remplacé la même valeur.

**Limite.** Le pli coûte : lire à travers trois couches vaut 2,6 lectures simples. Une
pile profonde (des centaines de couches non consolidées) dégrade toutes les lectures.

---

## 7. Ce qui est réellement neuf, et ce qui ne l'est pas

Pour ne pas se raconter d'histoires :

- **Pas neuf** : le comptage de co-occurrences et le PMI (années 1990), la similarité par
  voisins communs, l'idée du graphe de connaissances, la propagation d'activation, les
  couches de différences (copy-on-write). Chaque brique a une littérature.
- **Neuf dans l'assemblage** : les faits comme nœuds uniques par structure (donc
  comptables), la portée comme partie du fait, les rôles comme nœuds ordinaires, le
  raisonnement comme suite de primitives paramétrées sur ce graphe, et l'abstraction
  comme couche dérivée avec preuves. L'ensemble donne une chaîne **lisible de bout en
  bout** que ni un modèle de langue ni une base de graphe classique ne donnent.
- **Non démontré** : que la qualité des réponses sur du texte réel non répétitif soit
  utilisable. Tout ce qui précède a été vérifié sur des corpus construits ; le point de
  bascule est l'extracteur de rôles, et il n'existe pas encore de mesure sur un corpus
  ouvert.

---

## 8. Où ces capacités servent, ailleurs

Le système est bon quand le texte est **répétitif, structuré, factuel, et qu'on veut
pouvoir contester chaque réponse**. Il est mauvais quand le sens est implicite, ironique
ou culturel.

- **Maintenance industrielle, retours d'expérience, tickets d'incident.** Des milliers de
  phrases de même forme ; les schémas (« telle panne après telle intervention ») sont
  exactement ce qu'on cherche, avec leurs instances comme preuve, et les exceptions
  comptent autant que les règles.
- **Analyse de logs et de traces.** Un log est une phrase à rôles fixes (quoi, où, quand,
  après quoi) ; le composé unique par structure compte les motifs récurrents, la nuit
  déduit les enchaînements, le PMI isole les corrélations anormales.
- **Dossiers médicaux ou pharmacovigilance** : « le patient a présenté X après Y » est la
  forme native ; la négation et la modalité y sont vitales (« pas de fièvre », « suspicion
  de »), et l'exigence d'auditabilité y est réglementaire.
- **Analyse de code et d'architecture** : un appel, une dépendance, une exception levée
  sont des faits à rôles ; « quelles fonctions appellent X après avoir verrouillé Y ? »
  est une lecture de tranche ; les langues deviennent les langages.
- **Veille juridique ou normative** : les textes sont répétitifs et la question « ce cas
  est-il couvert, par quel article, avec quelle exception ? » est la forme exacte de la
  section 4.
- **Base de connaissances d'entreprise éditable** : là où un moteur vectoriel rend des
  passages qu'il faut relire, celui-ci rend un chemin de faits qu'un humain peut corriger
  d'un geste, et la correction est prise en compte immédiatement, sans réentraînement.

Ce qu'il ne remplace pas : un modèle de langue pour comprendre du texte libre, pour
rédiger, ou pour savoir ce que tout le monde sait sans l'avoir lu. Il s'y adosse : le
modèle lit et rédige, le système retient, compte, déduit et prouve.
