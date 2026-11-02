# Tuteurs G8 — la réflexion, le pilotage et le regard sur soi (2 novembre 2026) — rapport de l'agent

Agent : Opus, groupe G8 de `docs/PLAN-TUTEUR.md` §7 (cas de la réflexion 1, 6, 7, 8, 9, 10, 11, 12, 13, 21, 22, 23, 24, 25, 26).
Code : `poc/tuteurs/g8_reflexion_pilotage.py` ; tests : `poc/tests/test_tuteurs_g8_reflexion_pilotage.py` (17) ; mesures :
`poc/data/mesures/tuteurs/réflexion-<n>.json` (une par cas, toutes les variantes dans `détails.variantes`) ; données intermédiaires :
`poc/data/tuteurs/g8_reflexion_pilotage/` (`trajectoires.jsonl.gz`, `kessais.jsonl.gz`, `monde-v3.json`). Relancer :
`cd poc && ../.venv/bin/python -m tuteurs.g8_reflexion_pilotage extraire` puis `… extraire-monde` puis `… mesurer tout` (≈ 8 min, un processus).

## De quoi on parle

Un **tuteur** est une fonction qui, à un pas du travail de Cortex, rend une **liste fermée d'options**, chacune avec un score ; le réseau
choisira dans cette liste au lieu de générer. Exemple réel (r22 ci-dessous) : avant de lancer les tests d'un essai déjà testé, le tuteur rend
[« échec, tous encore » 0,99 ; « ok » 0,005 ; …] — le réseau n'a plus qu'à désigner la première.

Un tuteur se juge **sans réseau** par deux nombres mesurés sur des exemples tenus à part :
- la **couverture à k** : la part des exemples où la bonne option est parmi les k premières de la liste (couverture à 1 = le tuteur seul
  aurait choisi juste) ;
- la **taille de la liste** (médiane).

Le **témoin naïf** est la liste sans le tuteur : tout ce que la grammaire, le vocabulaire ou la fréquence globale permettent, dans un ordre
qui ne lit pas le contexte. Exemple : pour r1, les 26 sortes d'action de l'environnement rangées par leur fréquence toutes familles
confondues.

Le **partage** (ce qui sert à compter n'est jamais ce qui sert à mesurer) : les tâches de réflexion du jeu `reflexion-v3` sont partagées par
fichier (`reflexion.taches.partage`, sha256 du chemin : train 8/10, dev 1/10, test 1/10) ; CommitPackFT par dépôt
(`partage-commitpackft-20261101.json`) ; Cortex par commit. Chaque cas dit ce qu'il compte et ce qu'il mesure.

Les mots des trajectoires :
- une **trajectoire** est la suite des actions d'une tâche (`lire #n`, `noter …`, `<op> copier … </op>`, `lancer_tests`, `rembobiner`,
  `rendre fait`) ; le **solveur** est le programme écrit à la main qui produit les démonstrations ; une **boucle** est le pilote (le réseau)
  joué en boucle fermée — huit boucles lues : F3 `g04m` / `g2m` / `g2m` sans faits, P5 `g04m` / `g2m` / `g04m` aucun, F2 c3 `g04m` / `g2m` ;
- un **essai** est l'ensemble des écritures (`<op> … </op>`) entre deux `lancer_tests` (ou depuis un `rembobiner`) ; un **essai répété** a
  exactement les mêmes écritures qu'un essai déjà testé dans la même tâche ;
- la **borne** est la limite de 1 500 pas d'une tâche.

## 0. Chiffres bruts

Une ligne par tuteur : la variante principale, sa couverture, la taille médiane de sa liste, puis le témoin naïf mesuré sur les mêmes
exemples. Les k diffèrent quand la liste a moins de 20 options (une décision à deux options n'a qu'une couverture à 1 utile).

| cas | tuteur (variante principale) | exemples | couv. 1 / 5 / 20 | taille | témoin naïf : couv. 1 / 5 / 20, taille |
|---|---|---|---|---|---|
| r1 | plan pas à pas, comptes famille + 3 sortes précédentes (solveur test) | 15 961 pas | 90,1 / 99,9 / 100 | 11 | 15,1 / 57,2 / 98,3, 26 |
| r1 | plan entier compressé de la famille | 609 tâches | 36,5 / 80,8 / 89,3 | 7 | — |
| r6 | test à lancer d'abord : graphe d'appels + sensibilité au train + nom | 757 tâches | 53,5 / 91,8 / 95,9 | 5 | 35,1 / 68,8 / 90,0, 17 (tests des fichiers ciblés) ; 0,0 / 1,5 / 7,0, 476 (tous) |
| r6 | (variante) le plus proche par le graphe d'abord | 757 | **62,0** / 87,3 / 93,5 | 5 | |
| r7 | budget : continuer / arrêter, comptes dev → test | 3 508 points | 87,8 (à 1) | 2 | 25,3 (toujours continuer) |
| r7 | exemple clé : les 157 réparations P5 `g04m` à la borne, comptes des autres boucles, P(réussite) < 0,02 | 157 | 157 prévues, au pas 200 (médiane) ; 2 réussites arrêtées à tort sur 11 | 2 | 0 prévue |
| r8 | explorer ou agir sur le carnet r21 (seuils du dev) | 358 tâches | 52,5 (à 1) | 3 | 41,3 (toujours essayer 5) |
| r9 | question à l'humain, CommitPackFT (traits retenus sur le dev) | 1 384 fichiers | 73,6 (à 1) | 2 | 70,5 (toujours demander) |
| r9 | question à l'humain, Cortex | 159 fichiers | 98,7 | 2 | 98,7 (toujours demander) |
| r9 | sorte de la valeur à demander (CommitPackFT / Cortex) | 976 / 157 | 56,4 / 86,6 ; 53,5 / 92,4 | 12 / 10 | identique (fréquence du dev de la source) |
| r10 | ce qu'il faut noter, parts (famille, section, sorte) | 919 notes | 22,2 / 44,0 / 59,4 | 97 | 0,0 / 34,2 / 54,2, 129 |
| r10 | (hors réparation : paramètre, renommage, remplacement, ordre) | 356 | 50,6 / 99,7 / 99,7 | 46–87 | |
| r11 | choix entre 8 essais : filtre puis log-probabilité (CommitPackFT) | 18 fichiers | 61,1 / 83,3 (à 2) / 100 (à 8) | 7 | 33,3 / 44,4 / 100 (premier vert) |
| r11 | (variante) filtre, puis mots du message ajoutés, puis log-probabilité | 18 | **66,7** / 94,4 / 100 | 7 | |
| r12 | sous-tâches d'un ajout de paramètre : appelants (liens `appelle`) | 920 sous-tâches | 93,5 / 100 / 100 | 4 | 2,8 / 63,7 / 91,3, 9 (par le nom) |
| r12 | sous-tâches d'un remplacement : la fonction puis les fichiers appelants | 118 | 100 / 100 / 100 | 2 | taille 207 (tous les fichiers) |
| r12 | faute : fonctions examinables depuis le test, la plus proche d'abord | 51 tâches | 37,3 / 70,6 / 92,2 | 15 | 0,05 (une fonction au hasard parmi 2 151) |
| r13 | vérification avant de rendre : vert après la dernière écriture | 3 144 rendus | 94,1 (à 1) | 2 | 85,8 (toujours rendre) |
| r21 | carnet d'hypothèses : a priori par exception + lignes de la trace | 674 réparations | 21,5 / 63,1 / 86,1 | 143 | 11,0 / 25,5 / 35,8 (ordre du texte) |
| r22 | prédiction du verdict d'un `lancer_tests` (comptes + essai répété) | 80 890 | 98,6 / 99,97 (à 5) | 3 | 86,7 / 99,5, 6 |
| r22 | (essais neufs seulement) | 25 123 | 96,2 / 99,9 (à 5) | 4 | 84,5 / 99,98 |
| r23 | invariants à vérifier, P(sorte | traits de la fonction) | 89 fonctions | 80,9 / 95,5 (à 5) | 14 | 74,2 / 95,5 |
| r23 | (propriétés seules, sans « valeur attendue ») | 55 | 47,3 / 87,3 (à 5) | 10 | 40,0 / 92,7 |
| r24 | leçon : catalogue en flux, niveaux forme → type | 674 | 54,7 / 71,8 (à 2) / 84,9 (à 3) | 6 | 39,9 / 55,5 / 69,4 |
| r25 | confiance par sorte de décision (agir / vérifier) | 157 013 décisions | 96,2 (à 1) | 2 | 91,8 |
| r25 | (essais neufs seulement) | 54 478 | 95,6 | 2 | 76,4 |
| r26 | relecteur : parts soldées au train + mots du message | 456 fichiers | 83,8 / 99,8 (à 3) / 100 | 2 | 64,7 / 98,5 / 100 |

## 1. Les tuteurs, un par un

### r1 — le plan d'une tâche selon sa famille

**De quoi on parle.** Une **famille** est une sorte de tâche du jeu de réflexion : ajouter un paramètre (`paramètre`), renommer, remplacer
une fonction par une enveloppe, retirer un nom mort, corriger une faute, corriger l'ordre de deux arguments, appliquer un commit, réparer une
mutation. Le **plan** d'une tâche est la suite des sortes de ses actions ; le **plan compressé** compte une seule fois une suite de sortes
identiques (`lire lire lire` → `lire`). Deux tuteurs : *pas à pas* (la sorte suivante, sachant la famille et les sortes déjà faites ;
comptes sur les trajectoires réussies du solveur côté train, avec repli de trois sortes précédentes à deux, une, aucune) et *entier* (la
liste des plans compressés de la famille, rangés par le nombre de trajectoires du train qui les ont suivis).

**Cas concret.** Tâche du dev `réparation:poc/ingestion/regles/voisinage.py:autre_parente.parente:216:constante:15571` (le `1` de `[-1]`
muté en `2`). Après `lancer_tests, lire, noter:hypothèse, lire, lire, lire, lire`, la liste pas à pas est [`lire` 0,511 ;
`noter:valeur_retenue` 0,389 ; `noter:hypothèse` 0,023 ; `lancer_tests` 0,013 ; `essayer` 0,006] ; l'attendu (le solveur) est
`noter:valeur_retenue`, 2ᵉ. Plan entier de la réparation, en tête à 0,52 : (lancer_tests, lire, noter:hypothèse, lire, noter:valeur_retenue,
op:copier, op:remplacer, lancer_tests, essayer, rendre fait) — exactement le plan compressé de cette tâche.

**Mesure.** Pas à pas, sur les 15 961 pas des 609 trajectoires réussies du solveur côté test : couverture à 1 90,1 % (ordre 1 seulement :
75,4 % ; famille seule : 26,7 % ; témoin 15,1 %), à 5 99,9 %, liste de 11 sortes contre 26. Sur les 34 226 pas des trajectoires RÉUSSIES
du pilote côté test (F3, P5) : 90,0 % à 1, 97,7 % à 5. Plan entier : 36,5 % à 1, 80,8 % à 5 ; par famille, la réparation a 7 plans au
train (48,2 % à 1, 99,4 % à 5) ; le commit 91 plans (11,1 % à 5 : chaque commit a son plan).

**Lecture, et une trouvaille qui sert ailleurs.** L'écart au plan sépare les trajectoires réussies des ratées : la part des pas du pilote
hors des 3 premières options du plan est **1,6 % dans les réussies de P5 `g04m` contre 19,9 % dans ses ratées** (F3 `g2m` : 0,9 % contre
13,7 %). Ce signal entre dans le budget (r7).

### r6 — le test à lancer d'abord

**De quoi on parle.** Après une modification d'une fonction, le tuteur dit quel test lancer d'abord. Les options sont les tests qui
**atteignent** la fonction : une fonction de test atteint une fonction quand le graphe d'appels de takalaya (liens `appelle` de la base de
`poc/` à l'instantané du jeu, gel `c62cd72`) mène de l'une à l'autre en au plus trois crans (`reflexion.recherche.atteintes`). La
**sensibilité** d'un test est la part des mutations du train, sur des fonctions qu'il atteint, qui l'ont rendu rouge. L'attendu : un test
que la mutation casse (le test du but et ceux de la trace).

**Cas concret.** `réparation:…voisinage.py:autre_parente.parente:217:comparaison:15613` : 4 tests atteignent `autre_parente.parente` ;
rangés par cran, `tests/test_voisinage.py::test_une_autre_parente_accolee` (cran 2) passe devant `test_le_lieu_de_mort_doit_etre_dit`,
`test_le_pere_d_une_epouse_…`, `test_le_pere_de_la_mere_…` (cran 3) ; le rouge est `test_une_autre_parente_accolee` : trouvé au 1ᵉʳ
lancement.

**Mesure** (757 tâches réparation et faute du dev et du test ; sensibilité comptée sur 1 943 tâches du train). Côte à côte :

| variante | couv. 1 | 5 | 20 | taille |
|---|---|---|---|---|
| cran (le plus proche d'abord) | **62,0** | 87,3 | 93,5 | 5 |
| cran + nom (mots communs au test et à la fonction) | 62,0 | 88,6 | 93,5 | 5 |
| cran + sensibilité | 49,1 | **91,8** | 95,9 | 5 |
| cran + sensibilité + nom | 53,5 | **91,8** | 95,9 | 5 |
| témoin : tests des fichiers que la tâche cible, dans l'ordre | 35,1 | 68,8 | 90,0 | 17 |
| témoin : les 476 tests du projet | 0,0 | 1,5 | 7,0 | 476 |

**Lecture.** Le graphe réduit 476 tests à 5 et met un rouge en tête 62 fois sur 100. La sensibilité apprise fait perdre du rang 1 (un test
sensible n'est pas celui que CETTE mutation casse) mais gagne au rang 5. 4,1 % des tâches n'ont aucun rouge parmi les atteignants : le test
qui casse passe par un appel que le graphe ne résout pas (méthode sur une valeur de type inconnu). Pas de durée par test : le jeu ne garde
que la durée des fichiers (« le plus rapide d'abord » du plan n'est pas mesuré).

### r7 — le budget

**De quoi on parle.** À un **point de contrôle** (après 25, 50, 100, 200, 400 ou 800 pas sans avoir rendu), le tuteur offre « continuer » et
« arrêter » (abandonner, ou demander). Le score de « continuer » est la probabilité que la tâche réussisse encore, comptée sur d'autres
trajectoires selon quatre signaux : la famille, la tranche de pas, le nombre d'essais répétés (0, 1, 2 ou plus), la part des 50 derniers
pas hors du plan (r1 ; moins de 10 %, 10 à 30 %, plus de 30 %).

**Cas concret.** P5 `g04m`, `réparation:poc/intellect/interface_generative.py:valeur_normalisee:71:condition_niée:3721` (le pilote rejoue
`copier texte=1` sur un littéral qui n'est pas le site). Au pas 25 : {répétés 2, échecs 4, hors plan 8 %} → [arrêter 0,988 ; continuer
0,012]. Tâche ratée : l'arrêt est juste.

**Mesure.** (a) Comptes sur les 3 025 tâches du dev des huit boucles, mesure sur les 3 508 points de contrôle des 3 394 tâches du test :
**87,8 % de décisions justes contre 25,3 %** pour « toujours continuer ». (b) **L'exemple clé : prévoir les 157 réparations de P5 `g04m`
qui vont à la borne**, avec des comptes tirés des sept AUTRES boucles seulement (aucune trajectoire de P5 `g04m` n'est comptée). Règles
d'arrêt côte à côte, réparation de P5 `g04m` (673 tâches, 103 réussies dont 11 seulement dépassent 25 pas) :

| règle d'arrêt | borne prévues / 157 | pas de détection (médiane) | ratées arrêtées / 350 | pas épargnés | réussies arrêtées à tort / 11 |
|---|---|---|---|---|---|
| jamais (la borne de 1 500 pas) | 0 | — | 0 | 0 | 0 |
| au-delà du p95 des réussites de la famille (20 pas) | 157 | 25 | 350 | 258 322 | 11 |
| un essai répété à l'identique | 141 | 25 | 285 | 229 678 | 7 |
| deux essais répétés | 139 | 50 | 256 | 221 890 | 3 |
| hors du plan ≥ 30 % des 50 derniers pas | 77 | 800 | 128 | 73 841 | 0 |
| comptes : P(réussite) < 0,05 | 157 | 25 | 337 | 256 617 | 8 |
| **comptes : P(réussite) < 0,02** | **157** | **200** | 257 | 230 414 | **2** |

**Lecture.** Les 157 tâches à la borne sont toutes prévues, au pas 200 en médiane au lieu de 1 500, pour 2 réussites coupées sur 11. Les
réparations du pilote ne réussissent presque jamais après 25 pas (92 de ses 103 réussites tiennent en 25 pas) : le budget utile est court.
L'essai répété seul en prévoit 141 dès le pas 25 ; il recoupe la correction (b) de P5 (masque des écritures ratées).

### r8 — explorer ou agir

**De quoi on parle.** Le tuteur lit la liste d'options d'un autre tuteur et décide entre trois options : « agir » (essayer la première : un
`lancer_tests`), « essayer 5 » (les 5 premières), « demander » (la liste est trop plate). Mesuré sur le carnet de la réparation (r21),
dont les scores sont des probabilités. L'attendu : « agir » si la première hypothèse est la bonne, « essayer 5 » si la bonne est parmi les
5 premières, sinon « demander ». Deux seuils : la probabilité de tête au-dessus de laquelle on agit, la masse des 5 premières au-dessus de
laquelle on essaie ; choisis sur le dev (grille de 72 couples), mesurés sur le test.

**Cas concret.** La tâche de r21 (`…voisinage.py:…parente:216:constante:15571`) : carnet [(constante, 216, « 3 ») 0,42 ; (constante,
216, « 1 ») 0,42 ; …] : tête 0,42 < 0,5, masse des 5 ≥ 0,1 → [essayer 5, agir, demander] ; la bonne est 2ᵉ : « essayer 5 » est juste.

**Mesure** (358 réparations du test) : seuils du dev (tête ≥ 0,5, masse ≥ 0,1) : **52,5 % de décisions justes** ; toujours essayer 5 :
41,3 % ; toujours demander : 36,9 % ; toujours agir : 21,8 %. Bilan : le tuteur trouve 192 réparations avec au plus 1 100 `lancer_tests` et
pose 78 questions ; « toujours essayer 5 » en trouve 226 avec au plus 1 478 `lancer_tests` (majorant : on s'arrête au premier vert).

**Lecture.** Sur une liste à probabilités, l'entropie décide mieux qu'une règle fixe (+11 points), mais la liste du carnet est encore trop
plate pour qu'« agir » soit souvent juste. Non mesuré : la même décision sur les K essais des commits (la confiance y serait l'accord
entre essais, r11) — 6 justes sur 1 852 fichiers non triviaux : l'attendu y est presque toujours « demander ».

### r9 — la question à l'humain

**De quoi on parle.** Avant d'agir sur un fichier de commit, « agir » ou « demander ». « Demander » est juste quand une valeur neuve du
commit n'est dans aucune liste que le pilote sait pointer (mots du message, identifiants et littéraux du fichier d'avant, natifs,
bibliothèque) : la **borne du réessai** (`pilote.kessais-borne.json`). Exemple de valeur hors liste : `'bin/fuel-download'` pour « Add
fuel-download to installed scripts » (le message dit `fuel-download`, sans `bin/` ni guillemets). Le tuteur lit avant d'agir le message et le
fichier d'avant (traits : un chiffre dans le message, un numéro de version, des guillemets, le verbe, la part des mots du message présents
dans le fichier, les longueurs) ; un bayésien naïf compté sur le dev. Seconde liste : la sorte de valeur à nommer dans la question
(« Quelle valeur pour le littéral … ? »).

**Cas concret.** `commit:3073a03:setup.py`, « Change version number to '1.0.3' » : traits {nombre, version, guillemets, verbe « change »,
quelques mots du message dans le fichier} → « agir » (la valeur est dans le message ; le fichier est couvert). `commit:78497a5:setup.py`,
« Add fuel-download to installed scripts » : {pas de chiffre, verbe « add »} → « demander » ; juste.

**Mesure.** CommitPackFT (≤ 40 opérations), dev 544 → test 1 384 : traits retenus sur le dev (nombre, verbe, mots dans le fichier) **73,6 %**
contre 70,5 % pour « toujours demander » ; tous les traits 70,7 % ; après les 8 essais (s'ils s'accordent, si l'un écrit un mot du message)
pas mieux (73,6 %). Matrice au test : demander juste 913, agir juste 106, agir à tort 63, demander à tort 302 — quand le tuteur dit
« agir », il a raison 63 fois sur 100 (base 29,5 %). Cortex (159 fichiers du test) : 98,7 % = « toujours demander » (2 fichiers couverts).
Sorte de la valeur à demander : CommitPackFT 56,4 % à 1 (un littéral), Cortex 53,5 % (un nom de fonction neuve), 86,6 et 92,4 % à 5.

**Lecture.** Sur Cortex la question est presque toujours la bonne option (324 fichiers non couverts sur 331). Sur CommitPackFT le message
seul sépare mal (+3 points) : ce que la borne voit — les valeurs neuves — n'est pas lisible avant d'agir.

### r10 — ce qu'il faut noter

**De quoi on parle.** Quand une trajectoire réussie prend une note `valeur_retenue`, quelles valeurs de sa **fenêtre** (le texte que le
pilote lit : sections TÂCHE, NŒUD, ERREURS, NOTES…) noter ? L'attendu : les valeurs de la note qui sont écrites plus tard dans une
opération. Le tuteur range les valeurs lisibles de la fenêtre (citations « … », valeurs `clé=valeur`, nombres, identifiants, opérateurs)
par la part de leur (famille, section, sorte) qui a été notée puis écrite au train.

**Cas concret.** `paramètre:poc/code_python/convention.py:valeur_en_texte` au pas 0 : 114 valeurs lisibles ; attendu {`strict`, `False`}
(la note `nom=strict valeur=False`, écrite ensuite par `<op> créer … nom=strict`). Le tuteur met `strict` (TÂCHE, citation, part 0,67) en
tête ; le témoin le met 3ᵉ.

**Mesure** (919 notes du dev et du test ; comptes sur le train) : 22,2 / 44,0 / 59,4 % (témoin 0,0 / 34,2 / 54,2 %). Par famille : paramètre
100 % à 1 ; renommage, remplacement, ordre 93 à 100 % à 5 ; **réparation 4,3 / 8,7 / 33,9 %** (563 notes).

**Lecture.** Hors réparation, la valeur à retenir est lue dans la tâche et le tuteur la trouve. En réparation, la valeur notée est la
CORRECTION (le `1` à remettre à la place du `2`) : elle n'est pas lue mais calculée (51,7 % seulement sont présentes par hasard dans la
fenêtre) ; c'est le carnet r21 qui la propose.

### r11 — le choix entre K essais

**De quoi on parle.** Le pilote à graphe corrigé (`c3-g2m`, 2,3 M paramètres) a tiré **K = 8 trajectoires** par fichier de commit
(température 0,7), chacune dans sa version de takalaya (agent du réessai filtré, `pilote.kessais-*`). Le **filtre** écarte les essais qui ne
compilent pas ou ne changent rien (CommitPackFT n'a pas de tests). Le tuteur range les essais verts par une **critique** ; l'attendu : un
essai dont l'arbre est celui du vrai fichier d'après (« juste non trivial »). Les critiques comparées, aucune n'apprend : l'ordre de tirage
(le premier vert), la log-probabilité de la trajectoire (somme des log-probabilités des décisions tirées), la même par décision, l'accord
(nombre d'essais au même texte rendu), la probabilité du texte rendu (somme sur les essais de même texte), les mots du message que l'essai
ajoute, le plus petit changement, et deux combinaisons.

**Cas concret.** `commit:cea8c10:setup.py`, « Increment version to 0.2.1 (unreleased) for all further changes. » Essais (i, log-proba,
filtre, ajoute) : (0, −15,5, vert, `'0.1.0'`), (1, −29,7, vert, `'0.2)'`), (2, −3,0, vert, `'0.1'`), (3, −2,7, rouge), (4, −23,2, vert),
(5, −2,7, rouge), **(6, −4,9, vert, `'0.2.1'`, juste)**, (7, −4,4, vert, `'0.2.2'`). Premier vert → 0 (faux) ; log-probabilité → [2, 7, 6,
0, 4] (faux) ; mots du message → [**6**, 2, 7, 0, 4] (juste : `0.2.1` est un mot du message).

**Mesure** (couverture à 1 = le fichier gardé est juste) :

| critique | CommitPackFT ≤ 40 op. (18 fichiers avec un juste) | CommitPackFT simples (6) | ensemble (24) |
|---|---|---|---|
| ordre de tirage (filtre seul) | 6 | 3 | 9 |
| log-probabilité | 11 | 4 | **15** |
| log-probabilité par décision | 11 | 4 | 15 |
| accord entre essais | 10 | 4 | 14 |
| probabilité du texte rendu | 11 | 4 | 15 |
| mots du message ajoutés, puis log-probabilité | **12** | 2 | 14 |
| plus petit changement, puis log-probabilité | 11 | 4 | 15 |
| mots du message, accord, plus petit changement | 12 | 2 | 14 |
| sans filtre, log-probabilité | 8 | 3 | 11 |

Cortex : 0 fichier sur 331 a un essai juste non trivial — rien à choisir.

**Lecture.** La règle « filtre puis plus forte log-probabilité » (11 contre 6) reste la plus sûre ; aucune critique ne la bat nettement sur
24 fichiers. Les critiques qui lisent le message gagnent des numéros de version (`cea8c10`, `9abce17`) et perdent quand un essai faux
recopie un mot du message ailleurs (fichiers simples : 2 justes contre 4 pour la log-probabilité). Le plafond (un juste parmi les 8) est 18 + 6 : le choix laisse 9 fichiers sur la table.

### r12 — la décomposition en sous-tâches

**De quoi on parle.** Une tâche à N endroits s'ouvre en N **sous-tâches** (une par endroit). Le tuteur rend la liste que takalaya connaît :
pour ajouter un paramètre, les **appelants** de la fonction (les nœuds `appel` reliés à elle par un lien `appelle` entrant, dans l'ordre des
fichiers puis du texte) ; pour remplacer une fonction par une enveloppe, la fonction puis les fichiers de ses appelants ; pour une faute,
les fonctions que le test appelle en au plus trois crans, la plus proche d'abord. Le témoin « par le nom » : tous les nœuds qui portent le
nom de la fonction (définition, import, appels), remontés à leur appel. L'attendu : chaque sous-tâche ouverte par le solveur, en tenant
compte de celles déjà ouvertes (pour la faute : la fonction fautive).

**Cas concret.** `paramètre:poc/code_python/convention.py:valeur_en_texte` : appelants [#20173, #20257, #20297, #20362, #20493, #20509,
#431459] — les 7 sous-tâches `mettre_à_jour_appel` du solveur, dans cet ordre ; le témoin par le nom a 11 nœuds, dont les 7 appels.

**Mesure.** Paramètre : la liste est égale à l'ensemble des sous-tâches du solveur pour **180 / 180 tâches** ; couverture de la sous-tâche
suivante 93,5 % à 1, 100 % à 5, liste de 4 restantes (témoin par le nom : 2,8 % à 1, 63,7 % à 5, 9). Remplacement : 49 / 49 égales, 100 %
à 1, 2 options (témoin : 207). Ordre : les ids du monde modifié (deux arguments échangés) ne sont pas comparables ; le nombre de sous-tâches
est celui des appelants pour 14 / 15 tâches. Faute : la fonction fautive est dans la liste pour 51 / 51, 37,3 % à 1, 70,6 % à 5, liste de 15
(témoin : 1 sur 2 151).

**Lecture.** La décomposition est exacte là où les endroits sont des appels résolus : c'est la même table que le solveur lit (le résultat
est vrai par construction ; ce que la mesure montre est la réduction de 9 à 4 options et l'ordre). Ce qu'elle ne voit pas : les appels sur
une valeur de type inconnu (37,8 % des appels de `poc/` non résolus, rapport du chantier du code).

### r13 — la vérification avant de rendre

**De quoi on parle.** Au moment où le pilote rend « fait » la tâche entière (dernier pas, profondeur 0), le tuteur offre « rendre fait » et
« lancer_tests » (vérifier d'abord). L'attendu : « rendre fait » si le juge dit la tâche réussie, sinon « lancer_tests » (un **rendu à
tort**). Quatre règles, aucune n'apprend : toujours rendre (témoin), le dernier test est vert, le dernier test est vert ET suit la dernière
écriture, la même plus « les tests qui échouaient passent » pour la réparation et la faute.

**Cas concret.** P5 `g04m`, `réparation:…voisinage.py:autre_parente.parente:217:comparaison:15613` : derniers pas `copier #210995
opérateurs#1=">"`, `remplacer`, `lancer_tests` → « échec — 1 sur 1 échouent encore », `rembobiner`, `rendre fait`. État {testé après la
dernière écriture : oui ; dernier test vert : non ; 24 écritures, 13 tests, 12 rembobinés} → [lancer_tests 1 ; rendre fait 0] ; juste
(rendu à tort).

**Mesure** (3 144 « rendre fait » finaux des huit boucles, dev + test ; 445 rendus à tort) :

| règle | justes à 1 | rendus à tort attrapés / 445 | rendus justes retardés / 2 699 |
|---|---|---|---|
| toujours rendre (témoin) | 85,8 % | 0 | 0 |
| dernier test vert | 88,8 % | 274 | 182 |
| **vert après la dernière écriture** | **94,1 %** | **271** | **11** |
| + les rouges passent (réparation, faute) | 94,1 % | 271 | 11 |

Par famille, la règle attrape réparation 196 / 310, ordre 53 / 55, remplacement 14 / 14, faute 7 / 63.

**Lecture.** Un retard coûte un `lancer_tests` (1,3 à 15 s) ; un rendu à tort coûte la tâche. Les 174 rendus à tort restants ont un
dernier test vert après la dernière écriture ; ceux de P5 `g2m`, lus un à un (31 : 21 réparations, 10 fautes), passent tous contrôle,
compilation et pytest avec un texte qui n'est pas l'original : ce sont des coïncidences que les tests ne voient pas ; les invariants (r23) ou la relecture (r26) seraient la vérification
suivante. Pour 2Wiki, la vérification par le chemin inverse n'est pas mesurée ici (voir « non fait »).

### r21 — le carnet d'hypothèses

**De quoi on parle.** Une **hypothèse** est une correction possible de la fonction rouge, écrite (sorte, ligne, détail) : « la comparaison
de la ligne 217 doit être `!=` », « la constante de la ligne 216 doit valoir 1 », « l'appel de la ligne 88 a perdu l'argument `mots` au
rang 2 ». Le **carnet** les énumère toutes sur le texte muté (celui que voit le pilote : six sortes, celles de la fabrique des mutations),
les range par information ÷ coût, et retire chaque hypothèse testée et réfutée. Toutes coûtent un `lancer_tests` dans une même tâche : l'ordre
est donc celui de la probabilité, P(sorte | exception), comptée sur les 1 726 réparations du train, divisée par le nombre d'hypothèses de
cette sorte, × 8 si la ligne est citée par la trace. Le rang de la bonne hypothèse = le nombre de `lancer_tests` pour réparer.

**Cas concret.** `…voisinage.py:autre_parente.parente:216:constante:15571`, IndexError « list index out of range », lignes de la trace
{216, 221, 229, 362} : 37 hypothèses ; tête [(constante, 216, « 3 ») 0,42 ; (constante, 216, « 1 ») 0,42 ; (booléen, 217, « or ») 0,037 ;
(comparaison, 217, « != ») 0,035 ; (condition_niée, 217, « ajouter not ») 0,024] ; la bonne (constante, 216, « 1 ») est 2ᵉ : deux tests.
L'a priori d'une IndexError au train : constante 46, booléen 16, comparaison 15 (sur 97).

**Mesure** (674 réparations du dev et du test ; la bonne hypothèse est dans le carnet pour 668) :

| variante | 1 | 5 | 20 | taille |
|---|---|---|---|---|
| **a priori + lignes de la trace** | **21,5** | **63,1** | **86,1** | 143 |
| a priori seul | 17,4 | 47,8 | 66,3 | 143 |
| lignes de la trace seules | 17,5 | 53,1 | 82,9 | 143 |
| a priori + trace + noms cités par le message d'erreur | 18,7 | 53,4 | 83,7 | 143 |
| témoin naïf : ordre du texte | 11,0 | 25,5 | 35,8 | 143 |

Par sorte (a priori + trace) : condition niée 33 / 85 / 97 %, booléen 39 / 78 / 97, comparaison 32 / 80 / 93, argument supprimé 17 / 56 / 81
(118 hypothèses en médiane), constante 4 / 58 / 96 (deux directions, + 1 et − 1, à poids égal), renvoi 0 / 19 / 54.

**Lecture.** Le carnet trouve la réparation en au plus 5 `lancer_tests` 63 fois sur 100 (témoin 26). Les noms cités par une TypeError
(« missing 1 required positional argument: 'x' ») trompent : c'est le nom du paramètre de l'appelée, pas celui de la locale à repasser.
Le carnet supprime aussi les essais rejoués (r22 : 55 767 `lancer_tests` d'un essai déjà testé au test des boucles).

### r22 — la prédiction avant l'action

**De quoi on parle.** Avant chaque `lancer_tests`, le tuteur écrit le verdict attendu, en six classes : « ok », « échec, tous encore » (N
sur N échouent encore), « échec, certains », « échec, autre cassé », « échec, compilation », « échec, autre ». Il sait : la famille, si c'est
le premier test de la tâche, le nombre d'écritures de l'essai, si l'essai écrit une valeur qu'une note a retenue, et si ce même essai a déjà
été testé (alors le même verdict à 0,99 : même texte rendu, même verdict). Une **surprise** est une prédiction à 90 % ou plus démentie.

**Cas concret.** P5 `g04m` au test, `remplacement:poc/code_python/rendu.py:plages_permises`, premier test, 3 écritures dont une valeur
notée → [ok 0,979 ; échec, compilation 0,021] ; verdict « ok ».

**Mesure** (comptes sur 78 353 `lancer_tests` du dev, mesure sur 80 890 du test) : comptes + essai répété **98,6 %** à 1 ; sans la
répétition 94,7 % ; famille seule 94,5 % ; témoin (fréquence globale) 86,7 %. Essais neufs seulement (25 123) : 96,2 % contre 84,5 %.
55 767 des 80 890 `lancer_tests` du test rejouent un essai déjà testé, et **55 576 (99,7 %) rendent le même verdict**. Surprises : 1 060
sur 80 410 prédictions sûres, dont 607 « échec prévu, ok obtenu » sur un essai neuf (un essai qui réussit contre l'habitude de sa famille).

**Lecture.** Le verdict est presque toujours prévisible, donc un `lancer_tests` qui ne surprend pas n'apprend rien : le pilote qui rejoue un
essai paie 1,3 à 15 s pour une information déjà dans ses faits. Une surprise est le seul moment où une hypothèse change d'état (r21).

### r23 — les invariants

**De quoi on parle.** Un **invariant** est une propriété qu'un résultat doit tenir sans qu'on connaisse sa valeur exacte : aller-retour
(`charger(sauver(x)) == x`), idempotence (`f(f(x)) == f(x)`), tri, longueur, appartenance, type, booléen, absence (`is None`), borne
(`<`), déterminisme. Le tuteur propose, pour une fonction, les sortes de vérification à écrire, par P(sorte | traits), les traits étant
l'annotation de retour, le premier mot du nom et le nombre de paramètres. L'attendu : les sortes que les tests de `poc/tests/` écrivent
vraiment pour cette fonction (chaque `assert` qui l'appelle, directement ou par une variable qui porte son résultat, classé par
`sorte_d_assertion`).

**Cas concret.** `est_date(texte) -> bool` (traits : retour `bool`, premier mot `est`) → booléen en tête ; une fonction `charger_…` à retour
`list` → valeur attendue, longueur, appartenance.

**Mesure** (371 fonctions de `poc/` testées et de nom unique ; 282 au train, 89 au dev et au test) : 80,9 % à 1 (témoin 74,2 %), 91,0 % à 3,
95,5 % à 5. Propriétés seules (sans « valeur attendue » ni « égalité entre expressions », 55 fonctions) : 47,3 % à 1 (témoin 40,0 %), 76,4 %
à 3. Au train : valeur attendue 198, booléen 56, égalité entre expressions 38, appartenance 31, absence 29, borne 27, longueur 23, tous / un
19, aller-retour 3, déterminisme 1.

**Lecture.** Les tests de Cortex vérifient surtout des valeurs exactes ; les vraies propriétés (aller-retour 3 fois, idempotence 0) sont
rares, donc peu apprises. Le tuteur sait dire « cette fonction rend un booléen : vérifier les deux cas » ; il ne sait pas encore proposer
l'aller-retour, faute d'exemples. Non mesuré : un invariant proposé attrape-t-il une mutation ? (il faudrait exécuter la fonction mutée sur
des entrées : voir « non fait »).

### r24 — la leçon tirée d'une réussite

**De quoi on parle.** Après une réparation réussie, la règle « signature d'erreur → sorte de correction » entre au **catalogue**, à un
**niveau** : cette fonction (fichier et nom qualifié), cette forme d'erreur (exception et message dont nombres et chaînes sont effacés :
« list index out of range N »), ce type d'erreur (l'exception seule). Mesure **en flux** : les 674 réparations du dev et du test passent une à
une dans l'ordre de leurs ids (les mutations d'une même fonction se suivent) ; avant chacune le catalogue propose, après chacune réussie il
apprend. Le catalogue part des 1 726 réussites du train. Deux sources de leçons : toutes les réparations (le solveur les réussit toutes) ou
seulement celles que le pilote a réussies lui-même (F3 `g2m`, P5 `g2m`, P5 `g04m` aucun : 238 tâches du flux).

**Cas concret.** `…voisinage.py:autre_parente.parente:216:constante:15571`, IndexError « list index out of range » : niveaux forme → type
[constante 0,45 ; booléen 0,19 ; comparaison 0,18 ; condition niée 0,12 ; argument supprimé 0,04] ; juste à 1.

**Mesure** (couverture à 1 / 2 / 3, six sortes) :

| niveaux | leçons du solveur | leçons du pilote seul |
|---|---|---|
| **forme → type** | **54,7** / 71,8 / 84,9 | 54,6 / 71,5 / 82,3 |
| type seul | 53,9 / 72,1 / 81,5 | 54,0 / 71,8 / 80,9 |
| forme seule | 52,5 / 66,9 / 81,0 | 51,0 / 66,2 / 79,4 |
| fonction → forme → type | 35,3 / 55,2 / 72,7 | 40,4 / 65,0 / 80,6 |
| fonction seule | 32,2 / 48,1 / 64,2 | 32,8 / 52,1 / 67,2 |
| témoin : fréquence au train | 39,9 / 55,5 / 69,4 | |

**Lecture.** Le bon niveau est la forme d'erreur, avec repli sur le type. Le niveau « cette fonction » est NUISIBLE ici, et c'est un artefact
du jeu : la fabrique tire au plus une mutation de chaque sorte par fonction (`MUTATIONS_PAR_FONCTION`, une sorte après l'autre), donc la
sorte de la mutation précédente d'une fonction est justement celle qui ne reviendra pas. Les leçons du seul pilote valent celles du
solveur : Cortex peut apprendre de ses propres réussites.

### r25 — la confiance par sorte de décision

**De quoi on parle.** Une **sorte de décision** est le verbe d'une écriture et sa clé (« copier texte », « copier opérateurs », « créer
paramètre », « renommer », « remplacer ») ou « rendre fait ». Une décision d'écriture est **juste** quand le `lancer_tests` qui clôt son
essai est vert ; « rendre fait » est juste quand la tâche réussit. Le tuteur tient le taux de réussite par (famille, sorte), compté sur le
dev ; il offre « agir » (score = taux) et « vérifier » (1 − taux) : dans une sorte faible, la vérification passe devant.

**Cas concret** (taux du dev, puis du test) : réparation · copier texte 23 / 2 715 = 0,8 % (test 1,4 %) → [vérifier 0,99 ; agir 0,01] ;
paramètre · créer paramètre 348 / 348 (test 311 / 312) → [agir 1,0] ; réparation · rendre fait 387 / 536 = 72 % (test 71 %) ; réparation ·
copier opérateurs 19 % (20 %) ; remplacement · lier corps 85 % (51 %) ; renommage · renommer 100 % (61 %).

**Mesure** : 157 013 décisions du test : 96,2 % de décisions justes contre 91,8 % pour un taux global ; Brier 0,030 contre 0,076. Essais neufs
seulement (54 478, chaque essai rejoué compté une fois) : 95,6 % contre 76,4 %.

**Lecture.** Les écritures de la réparation sont fausses 98 à 99 fois sur 100 dans les boucles (les essais rejoués y pèsent) ; celles du
paramètre et du renommage sont sûres. La table dit où mettre la vérification ; deux sortes changent entre dev et test (renommage, lier
corps du remplacement) : les taux d'une famille petite bougent d'un côté à l'autre.

### r26 — le relecteur

**De quoi on parle.** Une **remarque de relecture** est un défaut qu'un relecteur signale : import inutilisé, variable jamais lue, fonction
publique sans docstring, `except:` nu, `== None`, `print`, f-chaîne sans champ, défaut mutable, ligne de plus de 79 caractères, espaces en
fin de ligne, `type(x) ==`, natif masqué (`list = …`), alias de unittest périmé (`assertEquals`). Une remarque est **soldée** par un commit
quand elle est dans le fichier d'avant et plus dans celui d'après. Le tuteur range les sortes de remarque présentes dans le fichier par la
part des fichiers du train où cette sorte, présente, a été soldée (8 000 fichiers de CommitPackFT train), × 10 quand un mot du message nomme
la sorte (« unused », « docstring », « pep8 »…). L'attendu : les sortes qu'un vrai commit du dev ou du test solde.

**Cas concret.** Un fichier « import os / import sys / def f(x=[]): y = 1 ; print(sys.argv) » et le message « Remove unused import » →
[import inutilisé, print, variable inutilisée, défaut mutable, docstring absente] ; le commit retire `import os` : juste à 1.

**Mesure** (456 fichiers du dev et du test dont le commit solde au moins une remarque, sur 1 887 avec remarques) : parts + message 83,8 % à
1, 99,8 % à 3 ; parts seules 82,7 % ; témoin (sortes par nombre de remarques) 64,7 %. Parts au train : variable inutilisée 0,37, print
0,30, import inutilisé 0,25, ligne longue 0,25, espaces en fin 0,24, `== None` 0,18, except nu 0,15, docstring absente 0,10.

**Lecture.** Les commits soldent d'abord ce qui se voit à la lecture (variables, `print`, imports), rarement les docstrings (10 %) : le
relecteur propose ces dernières actions dans cet ordre. Non mesuré : le relecteur sur les fichiers rendus par le pilote (il servirait de
filtre aux K essais r11 : un essai qui laisse une variable neuve jamais lue est suspect).

## 2. Ce qui n'a pas été fait

- **r8 sur les K essais des commits** : l'attendu y est « demander » pour 1 846 fichiers sur 1 852 ; la décision a été mesurée sur le carnet
  r21, où les trois issues existent.
- **r13 pour 2Wiki** (vérifier une réponse par le chemin inverse) : le marcheur n'a pas été rejoué ; la donnée qui manque est, pour chaque
  réponse du marcheur sur `dev.sachable.json`, le chemin parcouru et la relation inverse de takalaya.
- **r6 « les plus rapides d'abord »** : le jeu ne garde que la durée des fichiers de test (`durees_des_tests.json`), pas celle de chaque
  test ; la donnée qui manque est la durée par test (`pytest --durations=0` sur l'instantané).
- **r23 : un invariant attrape-t-il une mutation ?** Il faudrait exécuter chaque fonction mutée sur des entrées (celles des doctests ou des
  tests, comme le jeu C2) ; non fait.
- **r12 pour l'ordre et le renommage** : les ids du monde modifié (ordre) diffèrent de ceux de l'instantané ; seul le nombre de sous-tâches
  est comparé (14 / 15). Le renommage (portées des occurrences) n'est pas mesuré.
- **r9, la question nommée par son endroit** (« Quelle valeur pour `version` ? ») : seule la SORTE de la valeur est mesurée ; l'endroit est
  le tuteur du code 11 (G3).
- Aucun tuteur n'est branché au pilote (hors du périmètre : le banc d'abord).

## 3. À takalaya

- **Les faits d'essai dans la version de la tâche** : r21 (carnet), r22 (prédiction), r7 (essais répétés) lisent tous « cet essai a déjà
  été testé, avec ce verdict ». Aujourd'hui c'est Python qui compare les écritures normalisées ; la lecture voulue : `version_operations`
  d'un essai jeté rendue comme un fait `essai{écritures, verdict}` interrogeable par sa forme (`form_key` des opérations).
- **La couverture d'un test en faits** : r6 calcule « quels tests atteignent cette fonction » en Python (largeur d'abord sur `appelle`, trois
  crans). Une lecture `reachers(f, role="appelle", depth=3, within=calque_des_tests)` rendrait la liste avec les crans ; il manque aussi les
  appels sur une valeur de type inconnu (4,1 % des tâches sans aucun rouge atteignant).
- **Le parent structurel en lot** : le témoin de r12 remonte chaque nœud nommé à son `appel` un par un (`Monde.parent`) ; `node_lines` le
  donne, mais pas dans le module gelé de la réflexion (`b25387d`).
- **Les comptes par (famille, sorte) comme calque** : les tables de r1 (plans), r7 (budget), r25 (taux) et r24 (catalogue) sont des comptes
  que la nuit pourrait tenir dans un calque `réflexion:comptes` (une ligne par clé, versionnée), au lieu de fichiers JSON.

## 4. Commits

- `62768ba` : r1, r7, r13, r22, r25 ; trajectoires résumées ; 7 tests.
- `b58496c` : r6, r9, r11, r12 ; monde v3 lu dans le gel `c62cd72` ; 10 tests.
- `d6d4d42` : r8, r10, r21, r23, r24, r26 ; ligne de commande ; 17 tests.
- ce rapport (et la mesure r10 refaite après la correction des identifiants accentués, r24 avec « forme → type » en tête).

## 5. Le journal du travail

- 22 h 10 — lecture (consignes, CLAUDE.md, PLAN-TUTEUR, `poc/tuteurs/__init__.py`, rapports P5 et réessai filtré) ; liens `poc/data` et
  `takalaya` dans le worktree.
- 22 h 22 — trajectoires résumées (solveur 4 327 + 8 boucles, 37 s) ; r1, r7, r13, r22, r25 mesurés.
- 22 h 35 — K essais résumés (2 679 fichiers, 32 s) ; r11, r9 ; monde v3 extrait du gel (90 s, 476 tests, 2 741 fonctions) ; r6, r12.
- 22 h 50 — r21 (texte muté refait par `reflexion.taches.mutations_de`, 674 / 674 retrouvés), r24, r8, r10, r23, r26 ; `mesurer tout`
  (8 min) ; 23 h 10 ce rapport.
- Ressources : au plus deux processus, mémoire disponible 20 à 29 Go pendant tout le travail ; aucune base chargée en mémoire hors du monde
  du gel (≈ 2 Go, un processus, 90 s).
