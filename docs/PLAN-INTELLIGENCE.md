# PLAN-INTELLIGENCE — ce qui rend un modèle apte à coder, et comment le mettre dans takalaya (1ᵉʳ novembre 2026)

État : **validé par l'utilisateur le 1ᵉʳ novembre 2026** (P1 à P5 ; proposé le même jour par l'assistant), en réponse à la demande de l'utilisateur : « isoler ce qui, dans les
modèles de langage performants sur la réflexion et le code, les rend plus intelligents et plus aptes à coder, puis intégrer ça dans
notre système, couplé directement au raisonnement takalaya, en gardant le modèle d'une taille raisonnable. »

Légende : `✅` fait · `🔸` proposé · `⬜` ouvert.

# 1. Le point de départ : où nos deux systèmes échouent, sur un cas

Le pilote (modèle à pointeur de 0,45 M qui agit dans takalaya) et le témoin (petit modèle de langue sans takalaya) ont été jugés sur
les 100 mêmes commits de Cortex (rapports `docs/rapports-agents/2026-11-01-pilote-commits.md` et `2026-11-01-temoin-sans-takalaya.md`).
Les deux font 0 pytest vert sur 79 et 0 commit à arbre syntaxique identique sur 100. Le plafond, quand on pose les vrais fichiers
d'après, est 54 / 84.

Un cas réel du jeu CommitPackFT : le message dit « add logging », le fichier d'avant n'a ni `import logging` ni `logger`. Le fichier
d'après contient `import logging` et `logger = logging.getLogger(__name__)`. Les mots `logging`, `getLogger`, `__name__` et `logger`
ne sont ni dans le message (sauf `logging`) ni dans le fichier d'avant. Mesure du pilote sur CommitPackFT dev : sur 7 108 valeurs
neuves, 6,0 % viennent du message, 31,3 % du fichier d'avant, 2,8 % d'une composition des deux, **59,8 % de nulle part de visible**.
Le pilote les écrit lettre à lettre dans un alphabet de 676 jetons et se trompe quatre fois sur cinq (morceau juste 19 % à 0,45 M,
28 % à 2,2 M). Le témoin les invente aussi et casse la moitié des fichiers qu'il touche.

Ce que les deux systèmes réussissent déjà : le pilote va au bon endroit 90 % du temps, ne fait aucune action que takalaya refuse, et
le fichier compile encore dans 80 à 88 % des cas. **Le maillon faible est unique : produire la valeur neuve.**

# 2. Les sept ingrédients des grands modèles, et leur transposition

Chaque ingrédient est décrit par ce qu'il fait dans un grand modèle, par la trace qu'il laisse dans nos mesures, puis par ce qu'on
aurait physiquement dans notre système si on le transposait.

## 2.1 — La connaissance des bibliothèques et des idiomes `🔸`

**Dans un grand modèle** : des milliards de lignes vues à l'entraînement ; `logging.getLogger(__name__)` est écrit de mémoire parce que
cette suite de jetons a été vue des centaines de milliers de fois. C'est de la mémoire dans les poids.

**Chez nous** : le pilote ne connaît que les 2 333 symboles de son vocabulaire et les nœuds visibles de la tâche. Les 59,8 % de valeurs
neuves « de nulle part » sont exactement ce qui manque.

**Transposition** : la connaissance va dans takalaya, pas dans les poids. On ingère comme calques de code la bibliothèque standard de
Python (430 modules connus sont déjà listés dans `poc/code_python/modules_connus.json`), les 200 bibliothèques les plus importées, et
un corpus de dépôts (CommitPackFT en donne déjà des dizaines de milliers de fichiers). Un nœud `appel getLogger` dans le fichier à
écrire devient alors **un pointage** vers le nœud `fonction getLogger` du calque `logging`, plus la **copie** d'une forme déjà vue : la
mesure `formes_copiables` du pilote dit que 52 à 62 % des nœuds composés d'un commit ont la même forme (type, rôles, à 2 changements
près) qu'un nœud déjà dans la base. Avec un corpus, cette part monte ; c'est la première mesure à faire (§4, M1).

Ce qu'on aurait sur le disque : une base `code-corpus.rkyv` avec un calque par module ; dans l'état du pilote, pour une tâche « add
logging », les candidats pointables incluent `logging.getLogger` trouvé par `chercher logging in corpus`.

## 2.2 — Le contexte long et la lecture croisée `🔸`

**Dans un grand modèle** : 100 000 jetons de contexte ; le fichier entier, ses tests, le fichier appelant et la trace d'erreur sont
tous attendus en même temps par l'attention.

**Chez nous** : le modèle d'interaction voit 640 jetons ; le pilote voit les nœuds du calque courant et ses sorties, quelques dizaines
de nœuds.

**Transposition** : takalaya sait déjà calculer le contexte pertinent (appelants, appelés, tests qui couvrent la fonction, nœuds de
même forme). Il manque au modèle la capacité d'attendre sur **des centaines de nœuds** à la fois. Un réseau à pointeur le fait en
coût linéaire : on construit un **calque de travail** par tâche, où takalaya pose les nœuds utiles (la fonction, ses 12 appelants,
ses 3 tests, les 5 nœuds de même forme du corpus), et le modèle pointe parmi eux. Mesure : part des valeurs neuves d'un commit qui
sont pointables depuis le calque de travail (M1 encore).

## 2.3 — La génération par la grammaire, pas par les lettres `🔸` (le plus urgent)

**Dans un grand modèle** : la syntaxe est apprise par cœur sur un volume énorme ; le modèle écrit jeton par jeton et se trompe
rarement parce qu'il a vu chaque construction des millions de fois.

**Chez nous** : la tête texte écrit `getLogger` lettre à lettre et échoue ; c'est la cause première des 0.

**Transposition** : Python a 132 types de nœuds syntaxiques. L'analyseur Python de Cortex écrit déjà chaque fichier dans takalaya sous
forme de nœuds typés avec leurs rôles, et le schéma porte 1 550 règles-nœuds (`contient`, `accepte`, `ordonné`) qui disent ce que
chaque type admet. **La grammaire est déjà dans la base.** Au lieu de « écrire du texte », l'action devient « créer un nœud de type T
dans le rôle R », et takalaya ne propose que les types que la règle du parent accepte. Les trous d'un nœud se remplissent par pointage
: un identifiant pointe un nom visible dans la portée (`resolve_name`), un littéral pointe un mot du message, un sous-arbre entier se
copie d'un nœud de même forme (§2.1). Ce qui reste libre, **mesuré par M1 le 1ᵉʳ novembre** (rapport
`2026-11-01-mesures-couverture-familles.md`) : un **nom nouveau** (une variable `logger`, une fonction `parse_args` ; 10 % des valeurs
neuves), et — ce que la première version de ce paragraphe oubliait — **les littéraux et la prose** : chaînes neuves, édition d'un
littéral voisin (`'0.2.0.dev1'` depuis `'0.2.0.dev0'`), commentaires et docstrings font 67 % de l'irréductible. D'où deux opérations
à ajouter à la génération typée : **éditer un littéral existant** (+4,3 points sur CommitPackFT dev) et **écrire de la prose** par une
tête texte séparée, hors du chemin critique (hors prose, la couverture passe de 80,4 à 83,3 % sur le dev et à 85,1 % sur le test).
Les noms, eux, sont pointables à 98 %.

Cas concret : écrire `logger = logging.getLogger(__name__)` devient 6 décisions typées — `affectation` (accepté par `module`),
cible `nom` texte neuf `logger`, valeur `appel`, fonction `attribut` dont objet pointe `logging` (import visible) et attribut pointe
`getLogger` (nœud du calque `logging`), argument pointe `__name__` (nom natif visible). Zéro lettre libre sauf `logger`.

C'est le résultat classique de la synthèse de programmes neuronale (réseaux à syntaxe abstraite, 2017) : à petite taille, décoder
par la grammaire bat le texte de 10 à 20 points. Et c'est le plan 4 (« les actions permises sont données par les règles-nœuds »)
descendu du niveau du fichier au niveau de l'expression.

Mesure : imitation du « morceau » sur les tâches fabriquées et sur CommitPackFT, de 19–28 % vers > 80 % ; part des valeurs neuves
couvertes par pointage + copie + nom nouveau (M1).

## 2.4 — Le raisonnement en plusieurs temps : hypothèse, vérification, retour `🔸`

**Dans un grand modèle de raisonnement** : avant de répondre, il écrit un plan, essaie, se relit, revient en arrière ; appris par
renforcement sur des tâches à réponse vérifiable (tests qui passent). Le coût est payé en jetons au moment de répondre.

**Chez nous** : le plan 3 a déjà les objets — tâche = calque, essai = version, résultat de test = fait, sous-problème = sous-calque,
`rembobiner`. Mais le pilote joue **une** trajectoire gloutonne, et ses démonstrations viennent d'un solveur à la main qui ne se
trompe jamais : il n'a jamais vu « essai raté → test rouge → correction ».

**Transposition** : (a) **la recherche au moment de répondre** — pour une tâche, le pilote ouvre K versions (K = 8), joue K
trajectoires différentes (échantillonnage), takalaya lance les tests sur chacune (ce sont des faits dans la version), on garde celles
qui passent, on rembobine les autres. C'est ce que font les systèmes qui ont résolu des problèmes de concours (échantillonner puis
filtrer par les tests), et takalaya rend le rembobinage gratuit là où un système texte doit recopier le dépôt. (b) **Des démonstrations
d'erreur et de correction** fabriquées : prendre une tâche réussie, casser le résultat (mutation : un `<` en `<=`, un argument
oublié), lancer les tests, enregistrer la trace d'erreur comme faits, démontrer la réparation. Données illimitées et vérifiées.
(c) Ensuite seulement le renforcement sur la récompense « tests verts », qui aujourd'hui « n'a rien à renforcer tant que l'imitation
ne réussit pas ».

Ce qu'on aurait dans takalaya : un calque de tâche avec 8 versions, chacune portant les faits `pytest : 3 verts, 1 rouge,
AssertionError ligne 42` ; la version retenue est pliée dans le dépôt.

## 2.5 — Le retour d'exécution avec de vraies valeurs `🔸`

**Dans un grand modèle** : il simule l'exécution « dans sa tête », souvent faux ; les agents de code lui donnent la sortie réelle de
pytest en texte.

**Chez nous** : `lancer_tests` existe (plan 3) et rend des faits. Ce qui manque : les **valeurs** au moment de l'échec (quelle variable
valait quoi à la ligne 42), que takalaya peut stocker comme faits de la version, et que le modèle peut pointer. Un grand modèle ne les
a pas ; nous pouvons les avoir gratuitement.

## 2.6 — La compréhension de la demande `🔸`

**Dans un grand modèle** : la langue naturelle est comprise parce que le modèle est d'abord un modèle de langue.

**Chez nous** : les mots du message sont des éléments pointables (clé `message`), rien de plus. La portée touchée est nommée dans le
message pour 6,7 % des portées seulement.

**Transposition, pragmatique** : (a) les mots du message servent de clés de recherche (`chercher logging in corpus`) et de littéraux ;
(b) une petite tête classe le message dans une **famille d'opérations** (ajouter un paramètre, renommer, corriger un import, ajouter
une journalisation, mettre à jour une version…) ; les quatre familles du plan 3 en sont les premières ; une trentaine couvre la
majorité des commits d'un fichier (à mesurer : M2) ; (c) la vraie spécification, pour un agent de code, ce sont **les tests** : la
conversation avec l'utilisateur produit d'abord un test (ou l'utilisateur le donne), puis le pilote cherche une version qui le passe
(§2.4). On ne demande pas au petit modèle de comprendre le français ; on lui demande de reconnaître une famille et de trouver des
clés.

## 2.7 — Le préentraînement auto-supervisé à grande échelle `🔸`

**Dans un grand modèle** : des mois d'entraînement à prédire le jeton suivant ou à remplir un trou (« fill in the middle ») sur tout le
code public.

**Chez nous** : 1 102 tâches fabriquées de train, 6 000 fichiers de CommitPackFT. C'est mille fois trop peu pour apprendre à composer.

**Transposition** : le **remplissage de trou au niveau des nœuds** dans takalaya. Pour n'importe quelle fonction du corpus (§2.1), on
supprime un sous-arbre (un appel, une condition, une boucle) et la tâche est de le recréer par les actions typées de §2.3, cible
exacte connue. C'est auto-supervisé, illimité (des millions de tâches depuis 50 000 fichiers), et c'est exactement l'espace d'actions
du pilote. Là où un test existe, on vérifie aussi par le test. Le modèle reste petit parce que la tâche est uniforme et que la
connaissance (quoi copier) est dans la base, pas dans les poids.

# 3. La taille du modèle `🔸`

L'utilisateur veut une taille raisonnable. Le 0,45 M suffit à pointer (325 / 367 tâches fabriquées) mais pas à composer. Les réseaux
à syntaxe abstraite de la littérature font 1 à 10 M sur des langages réduits ; les petits modèles de code qui remplissent des trous de
façon utile font 60 à 125 M. Avec la connaissance déportée dans takalaya (§2.1, §2.3), l'hypothèse est **5 à 30 M**. Le plan 4 dit
« taille mesurée » : on entraîne 2 M, 8 M, 30 M sur le même jeu de remplissage de trous (§2.7) et on garde le plus petit qui atteint
le plateau. Un modèle de 30 M tient sur la carte avec 1 ms par pas.

# 4. Le plan, dans l'ordre, avec la mesure de chaque pas

Chaque pas donne un chiffre avant tout code lourd. Les deux premiers ne dépendent d'aucune décision et sont lancés le 1ᵉʳ novembre.

- **M1 — la couverture par pointage et copie** `✅` fait (1ᵉʳ novembre) : sur CommitPackFT dev et les 100 commits de Cortex, part des valeurs
  neuves que l'on obtiendrait (a) par pointage d'un nom visible dans la portée, (b) par pointage d'un nœud de la bibliothèque standard
  et des modules importés, (c) par copie d'un nœud de même forme du corpus, (d) par un mot du message, (e) nom nouveau ; le reste est
  irréductible. Si (a)+(b)+(c)+(d) dépasse 85 %, §2.3 et §2.1 valent le coût.
  **Résultat** : (a)–(e) = 80,4 % des 7 108 valeurs neuves du dev (test 81,6 %, Cortex 78,8 % ; (a)–(d) seuls 70,0 / 71,7 / 71,7 %),
  sous les 85 % ; reste surtout des chaînes neuves ou éditées et de la prose ; fichiers entièrement couverts 39,2 % (dev), 2,4 % (Cortex)
  (`docs/rapports-agents/2026-11-01-mesures-couverture-familles.md`).
- **M2 — les familles d'opérations** `✅` fait (1ᵉʳ novembre) : classer 2 000 commits de CommitPackFT par famille (mots du message et forme du
  diff) ; combien de familles couvrent 80 % des commits d'un fichier ; part des commits où la famille seule, avec les valeurs du
  message et du fichier, suffit à écrire le résultat.
  **Résultat** : sur 2 000 commits, 12 sortes dominantes couvrent 80 % (ensembles exacts de sortes : 262 familles pour 80 %) ; les
  familles `paramètre` / `renommage` / `remplacement` du plan 3 couvrent 2,0 % ; 767 / 2 000 commits ont toutes leurs valeurs en (a)–(e).
- **P1 — la génération typée** `✅` fait le 1ᵉʳ novembre (`docs/rapports-agents/2026-11-01-plan-intelligence-p1-generation-typee.md`,
  PLAN-REFLEXION §19, `poc/pilote/code_typee.py`) : la valeur d'un attribut texte est pointée par origine (portée, neuf, fichier,
  bibliothèque `dir(module)`, message ; corpus de P2 derrière un trait), éditée depuis un littéral du fichier (source, coupe, fin), ou
  écrite en dernier recours ; prose à part et en fin de portée. **Chiffres** : sur le dev de CommitPackFT, 36,4 % des anciens pas de texte
  deviennent un pointage ou une édition (cible 80 % non atteinte : le corpus de M1 compte 18 points, le nom nouveau 10, l'ordre des
  opérations crée la référence avant la définition) ; imitation du morceau de texte libre 19 → 26 % (0,45 M), 28 → 35 % (2,2 M) ;
  tâches fabriquées 320 / 367 en imitation seule (311 avant) ; **Cortex 0 pytest vert sur 84 et 0 arbre identique, inchangé**, mais
  faible 54 → 85 %, bon endroit 60 → 88 %, pas à 4,9 ms au lieu de 28 ; CommitPackFT 1 (0,45 M) et 7 (2,2 M) commits réels non
  triviaux sur 1 928 fichiers (0,45 M : 1 et 2,2 M : 2 sur 2 410 avant), tous des littéraux dictés par le message.
  Correctifs « precedent » et « masque » reportés dans le code (équivalence vérifiée : 0 trajectoire différente sur 367).
- **P2 — la base de connaissance de code** `🔸` validé le 1ᵉʳ novembre, lancé : ingérer la bibliothèque standard, **les paquets tiers et les modules du dépôt** (M1 :
  192 valeurs irréductibles du dev sont des noms importés tiers ou du dépôt, 52 des attributs tiers comme `models.CharField`), les
  modules importés par Cortex et CommitPackFT, et les fichiers de CommitPackFT en calques ; `chercher … in corpus` ; mesure : (b)+(c) de
  M1 après ingestion, avec la copie « ancrée » (une autre feuille égale) comme chiffre honnête (75,5 % aujourd'hui, contre 80,4 % en
  borne haute).
  **Fait le 1ᵉʳ novembre** (`2026-11-01-plan-intelligence-p2-connaissance.md`, `poc/connaissance/`) : 7 bases `code-*.rkyv` (stdlib + 96
  talons, 131 paquets tiers en 4 parties, CommitPackFT, Cortex ; 7,9 Go, déterministes), recherche en mmap (import 0,03 ms, mot 0,2 ms,
  formes proches 2,4 ms en médiane) ; M1 après P2 : dev 80,4 → **81,3 %** (ancrée 75,5 → **77,0 %**), test 81,6 → 83,0 % (76,9 → 78,9),
  Cortex 78,8 → 79,2 % ; des 192 noms tiers ou du dépôt, 18 couverts (le reste : modules du dépôt absents de CommitPackFT).
- **P3 — le remplissage de trous à grande échelle** `🔸` validé le 1ᵉʳ novembre, attend P2 (le corpus) : générateur de tâches depuis le corpus (cible 1 M de tâches), entraînement à
  2 / 8 / 30 M, mesure du plateau (§3).
  **Données faites le 1ᵉʳ novembre** (`2026-11-01-plan-intelligence-p3-donnees.md`, `poc/trous/`, 6 tests) : 1 023 500 trous (444 700 à ≤ 3 par fonction, 148 540 fonctions) en 268 s, 236 Mo, contrôle octet pour octet 10 000 / 10 000 ; borne **94,8 %** des trous reconstructibles sans lettre libre (ancrée 89,9 %, sans copie 62,1 %, CommitPackFT 85,8 %) ; dev 4 466 / test 4 988 sans fuite ; lecteur 10 200 trous/s ; l'entraînement (P3-b) attend P1.
  **P3-b, la copie de forme, fait le 2 novembre** (`2026-11-02-plan-intelligence-p3b-trous-formes.md`, `poc/pilote/code_trous_formes.py`,
  `code_trous_commits.py`) : au lieu de deviner le squelette d'un trou décision par décision (F4), le pilote POINTE un sous-arbre déjà écrit de même
  forme (12 du fichier, 16 de la table « site → formes fréquentes » du train) — exemple : `if ⟨TROU⟩:` dont le corrigé est `geohash is not DEFAULT`,
  copié de `_name is not DEFAULT` plus haut dans le fichier, feuilles refaites par pointage. **Plafond : la forme juste est proposée pour 79,7 % des
  trous du dev (79,1 test), existe quelque part pour 97,2 %** ; 25,8 % seulement à 7–12 nœuds. **Courbe (arbre identique dev / test ; F4 `g2m`
  24,2 / 20,4, borne 94,9 / 95,1)** : `g2m` 100 000 trous 26,0 / 21,0 (squelette juste 47,2 / 45,1 contre 43,4 / 40,5), `g2m` 300 000 **27,9 /
  23,5** (squelette 49,1 / 46,7), `g8m` 100 000 (4 époques) 25,2 / 20,2, `g8m` 300 000 27,7 / 23,0 ; le volume aide, la taille pas ; +3,7 / +3,1 au mieux,
  sous le seuil de +5 qui déclencherait le `g30m` (non lancé). Le choix de la forme est le maillon faible : forme juste pointée une fois sur deux quand elle est proposée, l'erreur
  est une autre forme du même site du fichier. **Vrais commits, le bon endroit donné** : valeurs neuves produites à leur place Cortex 127 / 6 941
  (1,8 %), CommitPackFT 52 / 2 651 (2,0 %) — F4 0,9 et 1,7 % ; la valeur manquante est une chaîne, un attribut ou un nom neuf, et 89 % des valeurs
  neuves de Cortex sont hors de portée d'un trou (fonctions neuves entières).
  **P3-c, les trois leviers désignés par P3-b, fait le 3 novembre** (`2026-11-03-plan-intelligence-p3c-volume-forme-valeur.md`,
  `poc/pilote/code_trous_message.py`, `code_trous_traits.py`) : **(3) le message du commit** — des candidats tirés du message (chaînes `'order'`
  pour « Use order in all sponsors view query », noms, versions, renommages « Rename column -> col ») remplissent les feuilles que le pilote laisse
  vides et remplacent l'ancien nom d'un renommage, sans réentraîner : valeurs neuves produites CommitPackFT 52 → 84 / 2 651, trous entièrement
  produits 24 → 55 ; Cortex 127 → 133 / 6 941 (message en français qui décrit le but ; 78 % des valeurs du message tombent dans un squelette faux) ;
  les chaînes composées (préfixe des sœurs × jeton du message, `'bin/fuel-download'`) couvrent 5 + 6 valeurs, aucune produite. **(2) des traits sur
  les candidats de forme** (fréquence au site, compte dans le fichier, même rang, succession C0, type C1) : un classement linéaire sur des trous
  neufs ne gagne rien (54,6 → 54,8 % de forme juste pointée), le réseau réentraîné avec les traits non plus (arbre identique 27,5 / 22,9 contre 27,9 /
  23,5) ; C1 ne couvre que 5 % des trous. **(1) le volume** — 1 000 000 de trous (les 435 246 de rang ≤ 3, puis 564 754 de rang 4 à 7), `g2m`
  scindé, 2 époques : **arbre identique 32,3 / 27,3 % (cible ≥ 30 % au dev atteinte ; P3-b 27,9 / 23,5 ; 535 000 trous 29,2 / 24,7)**, squelette 53,5 /
  50,8, forme juste pointée quand elle est proposée 56,3 → 61,7 % au dev, feuilles de portée à l'oracle 68,0 → 71,9 %, aucun écart train / dev, la
  courbe monte encore ; vrais commits avec le message : Cortex **172** / 6 941 valeurs, 84 trous entièrement produits ; CommitPackFT **86** / 2 651, 56.
  **P3-d, la courbe du volume, faite le 4 novembre** (`2026-11-03-plan-intelligence-p3d-volume.md`, `poc/pilote/code_trous_volume.py`,
  `trous/generer.py --rang-min 7 --train-seulement`). Le travail :
  - plus de trous : un supplément de 2 612 845 trous de rang 8 à 30, tirés des mêmes fonctions du train (aucune fuite, contrôle 10 000 / 10 000) ;
    ses sortes sont déséquilibrées (53 % d'expressions, 1,4 % de retours), le tirage les entrelace au prorata du jeu de P3 ;
  - le premier million supplémentaire est mis en démonstrations (2 M en tout) ;
  - le `g2m` scindé est entraîné à 2 et 4 époques sur 1 M et 2 M.

  **Arbre identique dev / test** : 1 M × 2 32,3 / 27,3 → 1 M × 4 33,6 / 28,7 = 2 M × 2 33,5 / 28,5 (même calcul : le supplément vaut deux passes
  de plus) → **2 M × 4 35,7 / 31,3** (squelette 57,2 / 54,9 ; forme juste pointée 65,9 / 63,5 % ; feuilles de portée à l'oracle 75,6 %, copie
  40,6) ; la courbe ne plafonne pas (+1,7 point par doublement du calcul). Le volume est arrêté à 2 M (décision du coordinateur : le gain vient du
  calcul, et les rangs plus hauts n'ont plus que des sortes courantes) ; 1 M × 8, le témoin strict, n'est pas fait. **Vrais commits** (le bon
  endroit donné, avec M2 / M4) : Cortex **185** / 6 941 valeurs, 88 trous entièrement produits ; CommitPackFT 107 / 2 651, 64 (les époques
  aident, le volume n'ajoute rien de plus).
- **P4 — hypothèse, tests, retour** `🔸` validé le 1ᵉʳ novembre, lancé : K versions par tâche, tests comme faits, rembobinage ; démonstrations de mutation et de
  réparation ; puis renforcement sur « tests verts ». Mesure : pytest vert sur les 84 commits de Cortex avec tests (plafond 54).
  **Volet environnement fait le 2 novembre** (`2026-11-01-plan-intelligence-p4-environnement.md`, `poc/reflexion/`, jeu `reflexion-v3`) :
  `noter` (solveur 330 / 368 avec notes comme sans, 1,94 note par tâche), traces des tests rouges en faits (ligne mutée dans les faits
  41,6 %, 89 % quand une exception est levée), réparation 2 400 tâches (60 % des mutations détectées, solveur 99,3 %), `essais` K versions
  (ouvrir 0,1–0,2 ms, jeter 0,01 ms, le coût est pytest) ; défauts : commits Cortex du solveur guidé arbres identiques 243 → 281 / 331,
  pytest verts 17 → 34 / 84 ; reste : brancher dans le pilote (P1), le renforcement.
- **P5 — la demande et les tests comme spécification** `🔸` validé le 1ᵉʳ novembre, attend P1 et P4 : tête de famille (M2), clés de recherche, conversation qui produit le
  test d'abord. Mesure : sur 100 demandes écrites par l'utilisateur en français avec leur test, part résolue.
  **Volet « la réflexion par essais » fait les 2–3 novembre** (`docs/rapports-agents/2026-11-02-plan-intelligence-p5-reflexion-essais.md`,
  PLAN-REFLEXION §25) : solveur bruité (un essai faux plausible, puis le juste, sur 48 % des réparations), la valeur d'une note pointable,
  poids des familles ; puis quatre corrections du recul mesuré — (a) les pas de l'essai faux hors de la perte, (a') l'essai faux note sa
  valeur, (b) un fait `essai_raté{cible, valeur_écrite}` au `rembobiner` et le masque qui retire la même écriture, (c) `rendre fait` après
  un test vert seulement, (d) la note ou le `à_faire` sur un `$k` refusés proprement par le gel — et les traits d'état limités à la
  réparation (les démonstrations des autres familles n'en ont pas). **Modèle retenu `pilote-essais-v5-g2m-aucun.pt` : réparation 180 / 673
  (F3 154 ; cible 269 non atteinte), faute 41 / 82, ordre 1 / 15, les 367 309, 51 réussites après un essai raté, seconds essais identiques
  2 / 511 ; borne d'essais 1 / 2 / 3 → 129 / 159 / 162.** K versions non mesuré ; plus de mesure avant la passe unique (décision de
  l'utilisateur, 3 novembre 20 h 45). **PRÊT POUR LA PASSE** (rapport §7).

# 5. Ce qui est gardé tel quel

Le pointage avec masques calculés par takalaya (0 action hors masque), les versions et le rembobinage, le juge par pytest et arbre
syntaxique, le protocole partagé avec le témoin (`partage-commits-20261101.json`), le monde B (le modèle voit les noms).

# 6. Ce qu'on retient de la mécanique des grands modèles (conversation de l'utilisateur, 1ᵉʳ novembre 2026) `✅` décidé

L'utilisateur a apporté une description de ce qui, dans un grand modèle, permet de réfléchir puis de coder. Trois points en sont
retenus et changent le plan ; chacun est donné avec ce qu'on aurait physiquement dans takalaya.

## 6.1 — La réflexion est un brouillon externe : chez nous, le calque de tâche

**Le mécanisme dans un grand modèle.** Un passage avant a une profondeur fixe (N couches) : un seul passage ne peut pas enchaîner un
raisonnement arbitrairement long. La réflexion consiste à **écrire des jetons intermédiaires** qui redeviennent des entrées : le texte
sert de brouillon externe, et chaque étape écrite permet un nouveau passage complet appuyé sur les précédentes. La profondeur fixe
devient une longueur de calcul arbitraire.

**La transposition.** Le pilote a la même contrainte : une décision par pas, un réseau de profondeur fixe. Son brouillon externe est
le **calque de tâche**. Aujourd'hui il n'y écrit que des sous-tâches et des versions. Décidé : une action **`noter`** qui écrit un fait
dans le calque de tâche — une hypothèse (« la fonction fautive est `valeur_en_texte` »), une étape de plan (« d'abord l'import, puis
l'appel »), une valeur retenue (« le nom du paramètre : `strict` ») — et ce fait devient un élément pointable des états suivants.
Cas concret : pour « add logging », le pilote note `module à importer : logging`, puis chaque pas suivant pointe cette note au lieu de
la recalculer. Les démonstrations viennent du solveur, qui écrit son plan en notes avant d'agir. Différence avec le texte d'un grand
modèle : la note est un nœud typé, lisible, déterministe, et le juge peut la vérifier (la note « fonction fautive » est juste ou non).
Mesure : part des tâches où les notes du pilote sont justes ; gain sur les familles longues (faute 43 / 82, ordre 12 / 15).

## 6.2 — Le renforcement sur récompense vérifiable, là où il y a de la marge

**Le mécanisme.** Ce qui fait émerger « décomposer, revenir en arrière, vérifier » n'est pas l'imitation mais le renforcement sur des
tâches à réponse vérifiable (tests qui passent) : on génère des trajectoires, on garde celles qui réussissent.

**Ce que nos mesures disent.** Sur les tâches fabriquées, le renforcement ne gagne rien (+2,0 ± 2,6, 1ᵉʳ novembre) parce que
l'imitation y est déjà au plafond du solveur (325 contre 330). Il n'a de sens que là où l'imitation échoue et où la vérification est
réelle : les vrais commits avec tests (plafond 54 / 84, pilote 0), la famille faute. Décidé : le renforcement de P4 se fait sur ces
jeux-là seulement, avec K trajectoires par tâche et les tests comme récompense, jamais sur les tâches fabriquées saturées.
**Mesuré le 2–3 novembre (PLAN-REFLEXION §26, réessai filtré)** : K = 8 trajectoires tirées du pilote `g2m` c3 sur les 100 commits de Cortex,
filtrées par leurs tests : 0 / 84 pytest, 0 / 100 arbre identique, 0 essai non trivial juste sur 7 944 (la borne : 0 commit dont toutes les valeurs
neuves sont pointables) — sur Cortex, il n'y a rien à renforcer ; sur CommitPackFT ≤ 40 opérations, un essai juste parmi 8 pour 18 fichiers
(5 sans tirage) : la marge du renforcement est là, sur les fichiers dont la valeur est visible (522 / 1 852).

## 6.3 — La boucle générer, exécuter, lire l'erreur, corriger : « ce qui fait le plus de différence »

**Le mécanisme.** Le retour du compilateur ou des tests réinjecté dans le contexte est un raisonnement externe ancré dans le réel ;
en pratique c'est le levier principal des agents de code.

**La transposition.** `lancer_tests` existe et rend des faits ; ce qui manque est (a) que le pilote soit **entraîné** sur des
trajectoires qui lisent un test rouge et corrigent (démonstrations de mutation-réparation, §2.4 b), (b) que la trace d'erreur soit
posée en faits pointables (fichier, ligne, exception, valeur attendue / obtenue) et non en texte, (c) les valeurs des variables au
point d'échec (§2.5). Décidé : c'est le cœur du volet environnement de P4, lancé le 1ᵉʳ novembre dans `poc/reflexion/`.

## 6.4 — Ce qu'on ne reprend pas

Les têtes d'induction (suivre un identifiant, copier une signature) sont chez nous le pointage lui-même : exact par construction, rien
à apprendre. La connaissance stockée dans les MLP est remplacée par la base (§2.1). La chaîne de pensée « pas toujours fidèle au calcul
réel » n'a pas d'équivalent : une note est un nœud, elle est ce qu'elle dit.
