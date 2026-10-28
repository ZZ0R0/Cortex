# Plan 4, le pilote sur le code : vitesse, correction de ses erreurs, renforcement (28 octobre 2026) — rapport de l'agent, tenu au fil du travail

Suite de `2026-10-28-plan4-pilote-code.md` (le pilote sur le code : v1 215 / 224, v2 308 / 367). Plan : `docs/PLAN-REFLEXION.md` §4 (plan 1 :
un pas < 5 ms), §7 point 5 (imitation puis renforcement avec la récompense de takalaya), §12. Code : `poc/pilote/code_*.py` (fichiers du
pilote sur le code seulement) ; tests `poc/tests/test_pilote_code*.py` ; données `poc/data/jeux/pilote/code*/` ; modèles
`poc/data/modeles/pilote-code*` ; mesures `poc/data/mesures/pilote.code-*`. `poc/reflexion/`, `poc/code_python/`, `takalaya/`, et les
fichiers 2Wiki du pilote (`pilote.py`, `etat.py`, `modele.py`, `demonstrations.py`, `mesurer.py`, `jetons.py`) ne sont pas modifiés.

**Le jeu employé : v2** (`data/jeux/reflexion-v2/`, gel `43544ba`). Le v2.1 ne diffère du v2 que par la famille commit (un commit de plus,
le verbe `renommer_calque`), et les commits sont hors de l'imitation et des mesures du pilote (leur fenêtre ne dit pas le texte d'après) :
les trajectoires des six familles apprises sont celles du v2 octet pour octet (rapport `…-plan3-structure-parent.md` §1). La tête des sortes
du pilote accepte une sorte de plus sans changement (une sorte est un candidat, pas une sortie), mais passer au v2.1 demanderait un autre
gel (le commit `a730881`, le module `b25387d`) pour un résultat identique.

## 1. Les chiffres bruts

(en cours)

## 2. Le journal du travail

### 2.1 — 13 h 10, l'état de départ

- Pilote v2 2,2 M (`data/modeles/pilote-code-v2-2m.pt`) : 308 / 367 en boucle fermée (dev 147 / 173, test 161 / 194). Coût d'un pas
  (v2, dev, mesure du rapport précédent, machine chargée) : total médiane 17,6 ms, réseau 10,5 ms (71 %), état du pilote 4,1 ms (20 %),
  fenêtre et masque de l'environnement 1,46 ms (7 %), exécution 0,31 ms (2 %). La fenêtre et le masque sont calculés par l'environnement
  gelé (`reflexion/`, que je ne modifie pas) : ces 1,5 ms sont un plancher pour moi ; il reste 3,5 ms pour le réseau et l'état.
- La machine : charge 0,06 à 13 h 09, carte libre (236 Mo employés).
- Lancé en fond : la courbe de taille sur v2 (0,4 / 0,7 / 9 M, même recette que le 2,2 M : 10 époques, lots de 128).

### 2.2 — Le profil d'un pas (13 h 15, 12 tâches du dev, cProfile, un fil)

Sur 1 231 pas (2,2 M) : le décodeur refait toutes les couches sur toutes les décisions déjà prises à chaque décision (`scorer` : 2,4 ms
par appel, 3 446 appels) ; l'encodeur (4 couches, d = 128, 35 éléments) est un calcul réel (`_transformer_encoder_layer_fwd` : 0,47 ms par
couche, ≈ 13,7 Mflop) ; l'état du pilote relit l'environnement pour chaque nœud à chaque pas (`ligne_de_noeud` 244 µs par nœud :
`parties_de` en Python, `fichier_de` par `calque_path`, `render_node`) ; `Constructeur.decision()` est calculée deux fois par décision
(`decision()` puis `choisir()`), et `sortes_permises` calcule la première décision des 15 sortes, que la boucle recalcule ensuite ;
`valeurs()` relit les attributs de chaque nœud visible pour chaque clé ; le tokeniseur découpe des retours de pytest entiers
(0,7 µs par caractère, 2 ms pour 3 000 caractères) pour n'en garder que 16 jetons.

### 2.3 — Ce qui est fait pour la vitesse (13 h 20 – 13 h 30)

1. **`code_rapide.py`** (nouveau) : l'inférence pas à pas avec les mêmes poids — le décodeur garde ses clés et valeurs par couche (une
   décision ne passe qu'une fois dans chaque couche, opérations écrites à la main : `F.linear`, `F.layer_norm`,
   `F.scaled_dot_product_attention`), les clés et valeurs de l'attention croisée sur l'état calculées une fois par pas, le plongement
   d'une ligne de l'état gardé d'un pas à l'autre (clé : ses octets), une décision forcée (un seul candidat) entrée dans le décodeur avec
   la suivante. `Pilote(…, rapide=True)` par défaut ; `--lent` garde l'ancienne voie.
2. **L'état** (`code_etat.py`) : ce qui ne change jamais pour un nœud de la base (type, calque ou non, fichier, appelants, nom, nombre de
   parties dans la base) est lu une fois par tâche et gardé sur l'environnement ; le nombre de parties n'est relu que si une étape de la
   version a lié ou délié une partie de ce nœud (le seul cas où `env.parties` diffère de la base, d'après son code) ; le reste une fois par
   pas. Le constructeur garde sa décision courante, la première décision de chaque sorte, les cibles de chaque rôle et les valeurs des
   nœuds visibles le temps du pas.
3. **Les jetons d'un texte long** (`Jetons.premiers`) : un préfixe de 160 caractères est découpé, les jetons qui finissent avant son
   avant-dernier pré-jeton sont ceux du texte entier (le BPE ne fusionne pas à travers deux pré-jetons ; seuls les deux derniers d'un
   préfixe peuvent différer) ; s'il y en a assez ce sont les n premiers, sinon le préfixe double. Vérifié sur 19 885 textes du dev v2
   (fenêtres et retours, 18 749 de plus de 160 caractères), n = 6 et 16 : **0 différence**.
4. Les durées des fichiers de test (2 min 30 de pytest à chaque préparation) sont gardées sur le disque (`durees_des_tests.json`) : la
   sélection des tâches ne varie plus avec la charge (les cibles pytest venaient déjà du jeu).

**Vérifié** : boucle fermée v2 entière (367 tâches) avec le 2,2 M, nouvelle voie contre trajectoires gardées du rapport précédent :
**0 trajectoire différente sur 367 (28 000 pas), 308 / 308**. Coût d'un pas (12 ouvriers, charge ≈ 12) : total médiane **17,6 → 10,6 ms**
(p95 32,0 → 18,5) ; réseau 10,5 → 7,2 ms ; état du pilote 4,1 → 1,35 ms ; fenêtre et masque 1,5 ms (l'environnement) ; exécution 0,3 ms.
Le réseau 2,2 M reste le gros morceau : l'encodeur de 4 couches à d = 128 est du calcul (≈ 55 Mflop par pas, 1,8 ms sur un cœur). D'où la
courbe de taille (§2.4).

### 2.4 — La courbe de taille sur v2 (13 h 10 – 13 h 50)

Même recette que le 2,2 M du rapport précédent (10 époques, lots de 128, mêmes démonstrations `data/jeux/pilote/code-v2/`) ; boucle fermée
sur les 367 tâches de dev et de test du jeu v2 (gel `43544ba`) ; inférence `code_rapide` (torch) :

| configuration | paramètres | dev forcé (actions justes) | réussies / 367 | faute / nom mort / ordre / paramètre / remplacement / renommage | ses erreurs / réussies quand même |
|---|---|---|---|---|---|
| 02m (d 48, 2+1 couches) | 411 840 | 99,63 % | **311** | 36 / 40 / 7 / 110 / 31 / 87 | 97 / 41 |
| 05m (d 64, 3+2) | 713 984 | 99,68 % | **316** | 41 / 40 / 8 / 110 / 31 / 86 | 94 / 43 |
| 2m (d 128, 4+2) | 2 240 640 | 99,65 % | 308 | 38 / 40 / 4 / 110 / 29 / 87 | 100 / 41 |
| 7m (d 256, 5+3) | 9 175 296 | 99,63 % | 314 | 41 / 40 / 7 / 110 / 29 / 87 | 96 / 43 |
| solveur | | | 330 | 45 / 40 / 15 / 110 / 33 / 87 | |

**Plate sur v2 aussi** (311, 316, 308, 314 : ± 4 tâches, du bruit d'entraînement — l'ordre passe de 4 à 8 sans rien changer d'autre que la
taille). Le plus petit qui tient le score du 2,2 M est le **0,41 M** : c'est lui que la suite emploie (le 0,71 M fait 5 tâches de plus,
toutes dans la faute et l'ordre ; à reprendre si la vitesse le permet).

### 2.5 — La même inférence en numpy (13 h 45 – 14 h 00)

Mesuré sur un fil (`pilote/code_vitesse.py` : le réseau seul sur 1 000 pas réels du dev, choix forcés sur ceux du solveur) : pour le
0,41 M, un appel d'opération torch coûte 5 à 30 µs, le calcul moins d'une microseconde ; le coût d'un pas est celui des appels.
`RapideNumpy` (dans `code_rapide.py`) fait les mêmes opérations avec les mêmes poids en numpy (1 à 3 µs l'appel) : la norme écrite avec
`np.add.reduce` (`x.mean` de numpy passe par une fonction Python : 60 µs), GELU exacte avec l'erf d'Abramowitz et Stegun (écart à celle de
torch ≤ 1,2e-6 sur [−8, 8]), les candidats identiques calculés une fois (OpenBLAS ne calcule pas deux lignes égales par le même noyau :
leurs scores différaient au dernier chiffre et l'argmax tombait sur le second).

- Écart des scores numpy / torch sur 8 996 décisions du dev : ≤ 3,1e-5 ; argmax différent : 0 (0,41 M), 1 (0,71 M : deux candidats
  identiques à égalité, même action).
- Banc du réseau seul (charge ≈ 21) : 0,41 M **3,9 → 2,2 ms** par pas (médiane ; p95 7,9 → 4,7) ; 0,71 M 5,4 → 3,4 ms.
- **Boucle fermée v2, 0,41 M, numpy contre torch : 0 trajectoire différente sur 367 (32 316 pas), 311 / 311.** Coût d'un pas (12 ouvriers,
  charge 30 à 35) : **total médiane 6,4 ms (p95 12,0)** ; réseau 2,7 ms, état du pilote 1,5 ms, fenêtre et masque 1,46 ms, exécution
  0,32 ms. (Le 2,2 M d'avant ces changements : 17,6 ms.)

Ensuite (14 h 10) : l'affine de chaque norme suivie d'une couche linéaire y est replié (`x·w + b` puis `@ W + c` = `x @ (w·W) + (b @ W
+ c)` : deux opérations de moins par norme, 5 par décision) ; les parties d'un nœud et le test « valeur sans blanc » gardés le temps du
pas ; la taille de la fenêtre en jetons (une mesure du rapport, 1,5 à 3 ms par pas de tokeniseur, hors du coût mesuré mais du temps réel)
n'est plus calculée qu'un pas sur dix. **Vérifié sur v1** (le 2,2 M du jeu v1, gel `9f51f22`, avec ces changements) : **0 trajectoire
différente sur 224 (13 553 pas), 215 / 215**. Banc du réseau seul, machine calme (charge 4 à 5, 14 h 21) : 2,2 M ancienne voie 6,5 ms →
**0,41 M numpy 1,43 ms** par pas (p95 2,96 ; sans le cache des lignes, qui sert en boucle fermée).

### 2.6 — Les arguments échangés : un trait et plus de démonstrations (14 h 00 – 14 h 25)

**De quoi on parle, sur un cas** (train, `ordre:poc/code_python/analyseur.py:AnalyseFichier.texte`) : la définition est
`def texte(self, debut, fin)` ; deux des appels ont été écrits `self.texte(fin, debut)`. Le but de la sous-tâche : « remettre « debut » et
« fin » dans l'ordre de la définition s'ils sont inversés dans #7424 appel « self.texte(fin, debut) » » (`premier=debut second=fin`). La
vue montre `argument#1: #7421 nom fin`, `argument#2: #7423 nom debut`. Le solveur échange si l'argument au rang du premier porte le nom
du second (`recherche.va_avec` : le même nom, ou ce nom en tête ou en fin séparé par « _ »), et écrit
`<op> copier $1 #7424 argument#1:#7423 argument#2:#7421 </op>`. Pour le pilote, « le nœud #7421 s'appelle comme la valeur `second` du
but » ne se lisait qu'en comparant les jetons de deux éléments (le nom du nœud, la valeur du but) : aucun trait ne le disait, et la famille
n'a que 27 tâches au train.

Ce qui est fait :
1. **Le trait « nom du but »** (`code_etat.nom_du_but`, catégorie 10 de la ligne d'un nœud, actif seulement si le modèle a été entraîné
   avec : `traits.json` des démonstrations, gardé dans le fichier du modèle ; un modèle d'avant voit les mêmes lignes qu'avant) : 0 si le
   nom du nœud n'est aucune valeur du but du cadre courant ; 1 + 2k s'il EST la k-ième (« debut » et `premier=debut` → 1) ; 2 + 2k s'il la
   porte comme mot de tête ou de fin (« texte_source » et `premier=texte` → 2). Sur le cas : `argument#1 #7421 fin` a le trait 3 (second),
   `argument#2 #7423 debut` le trait 1 (premier).
2. **Plus de démonstrations** (`code_demonstrations.variantes_d_ordre`) : la fabrique `recherche.candidats_ordre` tire les deux appels
   échangés par `tirage(clé)` (sha256) ; la k-ième variante est la même fabrique avec `tirage` lu sur « clé:variante<k> » (remplacé le
   temps de l'appel dans ce processus, le fichier n'est pas touché) ; seules les fonctions du train, une variante qui échange les mêmes
   appels qu'une tâche déjà là est écartée. Avec 4 variantes par tâche : **56 tâches de plus** (27 → 83 au train), 1 242 pas.

Démonstrations refaites (`data/jeux/pilote/code-v2-ordre/`, 1 853 tâches, 108 825 pas, mêmes 4 trajectoires différentes du jeu qu'avant :
des comptes de pytest qui varient) ; 0,41 M réentraîné, même recette (`data/modeles/pilote-code-v2o-02m.pt`, dev forcé 99,66 %) :

| 0,41 M, dev + test v2 | sans (§2.4) | avec le trait et les variantes |
|---|---|---|
| réussies / 367 | 311 | **316** |
| ordre / 15 | 7 | **9** |
| faute / 82 | 36 | 39 |
| remplacement / 33, paramètre / 110, renommage / 87, nom mort / 40 | 31, 110, 87, 40 | 31, 110, 87, 40 |
| ses erreurs hors faute / réussies quand même | 15 / 5 | 8 / 1 |

L'ordre passe de 7 à 9 sur 15 (le solveur : 15). Ce qui reste, lu sur les 6 échecs : le pilote recopie l'appel avec de mauvais nœuds
(`argument#1:#41075 argument#2:#41066` : un nœud qui n'est pas l'argument du rang) ; et, quand la racine nomme les appels encore dans le
mauvais ordre, il rouvre la sous-tâche SANS ses valeurs (`ouvrir_sous_tâche vérifier_appel #41088`, sans `premier=… second=…`) puis écrit
une copie absurde (`argument#1:#41087 argument#2:#41087`) — exactement l'état que le correcteur (§2.8) sait reprendre.

### 2.7 — La boucle fermée sur le train (14 h 05 – 14 h 20)

Le 0,41 M avec trait sur les 973 tâches du train (sans commits ni variantes à erreur) : **909 / 973** — paramètre 319 / 320, renommage
213 / 213, remplacement 116 / 117, ordre 27 / 27, nom mort 78 / 78, faute 156 / 218. **Hors de la faute, le pilote ne se trompe presque
jamais sur le train** : 4 tâches où un de ses `lancer_tests` échoue (paramètre 1, remplacement 2, nom mort 1), dont une remplacement qui
reboucle 352 fois sur le même appel (`#310997`, compilation en échec). Ses erreurs sont sur le dev et le test (généralisation), pas sur le
train : la boucle gloutonne sur le train ne donne presque aucun état d'erreur à corriger. D'où les tirages (§2.8).

### 2.8 — L'imitation corrective : tirages, correcteur (14 h 20 – 14 h 50)

**Les états d'erreur du train.** La boucle gloutonne n'en donne presque pas (§2.7). Les tirages en donnent : chaque tâche du train des
familles paramètre, renommage, remplacement, ordre, nom mort jouée 2 fois en TIRANT chaque choix (softmax des scores / 1,5 ; une graine par
tâche et par tirage, sha256 : rejouable ; `code_boucle --tirer 2 --temperature 1.5 --pas-max 250`) : 1 394 / 1 510 épisodes réussis,
**124 épisodes avec une erreur du pilote** (remplacement 82, paramètre 22, ordre 11, renommage 8, nom mort 1), 21 réussis quand même. (Un
premier lancement sans borne de pas a été arrêté : des épisodes tirés erraient jusqu'aux 1 500 pas, 8 min chacun.)

**Le correcteur** (`pilote/code_correcteur.py`) : pour chaque point d'erreur (un `lancer_tests` du pilote en échec ; au plus 3 par
épisode), la trajectoire du pilote est rejouée jusqu'à ce pas (retours comparés : 0 rejeu divergé sur 328), puis le correcteur joue la
correction, enregistrée pas à pas par `EnregistreurDuPilote` (l'état et la grammaire de la boucle fermée). Les règles, par sorte de cadre
(les briques des solveurs gelés) : dans une sous-tâche, `rembobiner` l'essai et refaire ce que le solveur y fait ; si la sous-tâche a déjà
GARDÉ des écritures (une étape de la version depuis son ouverture) ou a été ouverte sans ses arguments, `rendre échec` — l'environnement
revient alors à son ouverture (D111) — puis la rouvrir avec les arguments du but et la refaire ; à la racine, ouvrir la sous-tâche que le
contrôle nomme (appels sans le mot-clé, fichier où l'import manque, appel dans le mauvais ordre, occurrences mal renommées). Une correction
est gardée si le cadre est rendu « fait » après un `lancer_tests` juste (ou la tâche, à la racine).

Exemple réel (train, `remplacement:poc/code_python/analyseur.py:categorie_de_module`, tirage 1) : dans la sous-tâche
`remplacer_dans_fichier #5124`, le pilote a créé deux `nom` neufs, copié l'un, puis `<op> remplacer #5150 $13 </op>` (un nœud remplacé par
le renvoi de l'enveloppe) et gardé l'essai (`essayer`) ; le test de la sous-tâche suivante échoue (« 2 appels nommés categorie_de_module/
categorie_de_module_enveloppe au lieu de 1 »). `rembobiner` ne jette pas ce qui est gardé : le correcteur rend la sous-tâche « échec »
(la version revient à son ouverture) et la rouvre.

**Bilan** (`data/jeux/pilote/code-v2o-corrections-1/`, 181 s sur 24 ouvriers) : 328 points d'erreur, **161 corrigés** (remplacement 111,
ordre 28, paramètre 21, renommage 1), **2 241 pas**, 0 hors de la grammaire du pilote. Les 167 autres : l'erreur est hors du cadre où le
test échoue (la racine a écrit le paramètre deux fois : « duplicate argument 'objet' » ; une sous-tâche sœur a gardé un appel cassé : « ne
s'analyse plus ») — 51 « test en échec après la correction » ; le nom d'appel déjà remplacé par un renommage gardé ailleurs (37) ; un
contrôle de racine qui ne nomme ni fichier ni appel (28). Une première version sans la réouverture et sans les arguments du but : 126
corrigés (19 levaient `KeyError: 'nouveau'` : une sous-tâche ouverte sans ses arguments).

### 2.9 — Le coût d'un pas, avant et après, dans les mêmes conditions (14 h 55 – 15 h 05)

Le code d'avant ce travail (commit `19ef38b`, dans un arbre de travail git à part, `data` et `.venv` en liens) et le code d'aujourd'hui,
lancés l'un après l'autre sur les mêmes 60 tâches du dev v2 (`--limite 60`), 4 ouvriers, charge de la machine 8 à 27 (d'autres
chantiers). Coût d'un pas hors `lancer_tests`, en ms (médiane / p95 / moyenne) :

| | réussies | total | réseau | état du pilote | fenêtre et masque | exécution |
|---|---|---|---|---|---|---|
| avant, 2,2 M | 58 / 60 | 18,1 / 36,1 / 30,0 | 11,7 / 30,1 / 24,1 | 3,78 / 6,72 | 1,44 / 2,36 | 0,31 |
| après, 2,2 M (mêmes poids) | 58 / 60 | 8,05 / 13,1 / 8,55 | 4,71 / 8,49 | 1,41 / 3,62 | 1,26 / 1,89 | 0,27 |
| **après, 0,41 M** (trait, variantes) | 58 / 60 | **5,56 / 10,2 / 6,04** | **2,11** / 4,88 | 1,44 / 3,92 | 1,26 / 2,06 | 0,27 |

Le pas passe de 18,1 à 5,6 ms (÷ 3,3) ; la cible de 5 ms n'est pas encore tenue (0,6 ms de trop en médiane). Ce qui reste n'est plus
seulement le réseau : la fenêtre et le masque (1,26 ms) et l'exécution (0,27 ms) sont calculés par l'environnement gelé, que je ne
modifie pas ; le réseau (2,1 ms) et l'état du pilote (1,4 ms) se partagent le reste. Note : la part « réseau » de la boucle compte aussi les
listes de candidats que le constructeur calcule entre deux décisions (`Constructeur.decision`, appelée hors du chronomètre de l'état).

Essayé et retiré : garder les vecteurs des candidats d'une décision à l'autre du pas (dictionnaire par ligne) — plus lent sur le banc
(1,63 contre 1,43 ms par pas) : les lignes reviennent peu, le dictionnaire coûte plus que le produit.

### 2.10 — Le pilote réentraîné avec les corrections (15 h 00 – 15 h 20)

0,41 M, même recette, démonstrations `code-v2-ordre` + les 2 241 pas de correction comptés deux fois (77 955 pas d'entraînement ;
`data/modeles/pilote-code-v2oc-02m.pt`, dev forcé 99,65 %). Boucle fermée sur les 367 tâches de dev et de test :

| 0,41 M, dev + test v2 | avec trait et variantes (§2.6) | **+ corrections** |
|---|---|---|
| réussies / 367 | 316 | **322** |
| ordre / 15 | 9 | **12** |
| faute / 82 | 39 | 42 |
| remplacement, paramètre, renommage, nom mort | 31, 110, 87, 40 | 31, 110, 87, 40 |
| ses erreurs (tâches où un de SES `lancer_tests` échoue) / réussies quand même | 90 / 40 | 95 / **50** |
| — hors de la faute | 8 / **1** | 13 / **8** |
| actions hors du masque | 0 | 0 |

**Corriger ses propres erreurs, hors de la faute : 1 sur 8 → 8 sur 13** (la faute compte à part : un test en échec y est le chemin
normal de la recherche). Le pilote fait un peu plus d'erreurs hors faute (13 tâches au lieu de 8 : il tente plus souvent l'échange
d'arguments, l'ordre passe de 9 à 12 réussies) et en rattrape bien plus.

### 2.11 — Une erreur qu'il ratait avant, corrigée (dev, lue)

`ordre:poc/code_python/modification.py:essayer` (dev, jamais vue à l'entraînement ; la définition `def essayer(…, index, …, tests, …)`,
deux appels sur trois écrits avec `index` et `tests` échangés). Chaque ligne : le pas, la profondeur, l'action écrite par les choix du
pilote, le retour. **Avant** (0,41 M avec trait et variantes, §2.6) — il recopie l'appel avec un mauvais nœud, voit le test échouer,
rembobine, et RENONCE (`rendre échec`), puis s'égare jusqu'à 71 pas ; le juge : contrôle en échec.

        4 [0] ouvrir_sous_tâche vérifier_appel #41077 premier=index second=tests
        5 [1] <op> copier $1 #41077 argument#1:#41075 argument#2:#41066 </op>      → ok
        6 [1] <op> remplacer #41077 $1 </op>                                         → ok
        7 [1] lancer_tests        → échec : contrôle : échec — 1 sur 1 dans le mauvais ordre : #41077 l. 114
        8 [1] rembobiner          → ok : essai jeté (2 écritures)
        9 [1] rendre échec        → ok : sous-tâche:2 rendue : échec
        …
       19 [0] ouvrir_sous_tâche vérifier_appel #41088                     (sans premier= ni second=)
       20 [1] <op> copier $1 #41088 argument#1:#41087 argument#2:#41087 </op>     (le même nœud aux deux rangs)

**Après** (+ les corrections, §2.10) — la même erreur au même pas, mais après `rembobiner` il REFAIT la copie avec l'autre nœud, le test
passe, il garde et rend ; même conduite sur le deuxième appel ; la racine passe en 25 pas ; le juge : contrôle, compilation, pytest justes.

        4 [0] ouvrir_sous_tâche vérifier_appel #41077 premier=index second=tests
                → ok : sous-tâche:2 ouverte (profondeur 1)
        5 [1] <op> copier $1 #41077 argument#1:#41075 argument#3:#41067 </op>
                → ok : $1 = #2164260865
        6 [1] <op> remplacer #41077 $1 </op>
                → ok
        7 [1] lancer_tests
                → échec : contrôle : échec — 1 sur 1 dans le mauvais ordre : #41077 l. 114 ; compilation : ok — 1 fichiers
        8 [1] rembobiner
                → ok : essai jeté (2 écritures)
        9 [1] <op> copier $1 #41077 argument#1:#41075 argument#3:#41066 </op>
                → ok : $1 = #2164260869
       10 [1] <op> remplacer #41077 $1 </op>
                → ok
       11 [1] lancer_tests
                → ok : contrôle : ok — 1 appels dans l'ordre de la définition ; compilation : ok — 1 fichiers
       12 [1] essayer
                → ok : essai gardé (2 écritures) : étape 1
       13 [1] rendre fait
                → ok : sous-tâche:2 rendue : fait
       14 [0] ouvrir_sous_tâche vérifier_appel #41088 premier=index second=tests
       15 [1] <op> copier $2 #41088 argument#1:#41086 argument#3:#41082 </op>
       17 [1] lancer_tests        → échec : contrôle : échec — 1 sur 1 dans le mauvais ordre : #41088 l. 116
       18 [1] rembobiner
       19 [1] <op> copier $2 #41088 argument#1:#41086 argument#3:#41080 </op>
       21 [1] lancer_tests        → ok : contrôle : ok — 1 appels dans l'ordre de la définition
       22 [1] essayer
       23 [1] rendre fait
       24 [0] lancer_tests
                → ok : contrôle : ok — 3 appels dans l'ordre de la définition ; compilation : ok — 1 fichiers ; pytest : ok — réussi 3
       25 [0] rendre fait
                → ok : tâche rendue : fait

Un second cas (test, `remplacement:poc/ingestion/precisions.py:rangs_compatibles`) : avant, l'import oublié dans `homonymes.py` le fait
errer jusqu'à la borne (1 503 pas, juge en échec) ; après, il rend la sous-tâche « échec », finit l'autre fichier, et quand la racine
nomme les deux appels encore à faire il rouvre `remplacer_dans_fichier #137040`, fait `chercher`, l'import (`copier` de l'`import_depuis`
avec le nom neuf), les appels : réussie en 78 pas.

**Vérifié encore** (15 h 35) : le code d'état et d'inférence de cette heure (normes repliées, norme/GELU/softmax de torch, lectures des
nœuds neufs et des attributs gardées) sur le 0,41 M avec trait : 0 trajectoire différente sur 367 (33 892 pas), 316 / 316.

### 2.12 — Le renforcement, premier essai : il dégrade (15 h 22 – 15 h 50)

**Le dispositif** (`pilote/code_renforcer.py`) : les tâches du train que le glouton rate, ou où il se trompe hors de la faute (75), plus
100 réussies tirées (graine 0) ; chacune jouée 6 fois en tirant les choix (softmax / 1,5 ; graine sha256 de « tâche:itération:k ») dans
l'environnement gelé, au plus 400 pas et 300 s par épisode. Récompense : 1 si le juge déclare la tâche réussie (`critere` compris), moins
0,001 par pas. Avantage « leave-one-out » (la récompense moins la moyenne des 5 autres tirages de la même tâche). Mise à jour sur le
processeur (rejouable) : −avantage × Σ log π(choix tiré) par pas, plus la perte d'imitation sur des lots des démonstrations (poids 1),
2 passes, lots de 64, taux 1e-4.

**Itération 1** (1 334 s) : 1 050 épisodes, 636 réussis ; 122 tâches avec au moins un tirage réussi, 82 toutes réussies, **102 tâches qui
apprennent** (récompenses différentes), 91 003 pas gardés. **Après la mise à jour, le dev forcé de l'imitation tombe de 99,71 % à
91,56 %** d'actions justes (perte d'imitation 0,0043 → 0,317) : les épisodes ratés, majoritaires sur les tâches dures, poussent vers le
bas les choix qu'ils partagent avec les épisodes réussis (le même `lire`, le même `appelants`…), et la température 1,5 les remplit de choix
au hasard. Arrêté pendant l'itération 2 ; le modèle de cet essai est gardé à part (`pilote-code-v2ocr-02m.essai1-negatifs.pt`).

**Repris** avec : seulement les épisodes d'avantage positif (`--seulement-positifs` : le pilote s'imite là où un de ses tirages a fait mieux
que les autres — un épisode raté ne pousse plus rien vers le bas), une passe, taux 3e-5, et le dev forcé mesuré après chaque itération
(la non-régression de l'imitation).

## 3. Ce qui reste

(en cours)

## 4. Commits

(en cours)
