# Le pilote sur les vrais commits : lire la demande, écrire du code neuf (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

**De quoi on parle.** Le pilote sur le code (`docs/PLAN-REFLEXION.md` §12, §15 ; `poc/pilote/code_*.py`) réussit 325 / 367 tâches
fabriquées (ajouter un paramètre, renommer, remplacer, trouver une faute) et **0 / 31 vrais commits** : son but lui est donné par un
gabarit (« ajouter le paramètre `strict` à #383359 »), il ne choisit et ne recopie que des nœuds existants, et il n'écrit aucun texte
libre. Ce chantier construit les deux capacités qui manquent et les mesure sur les vrais commits, avec le protocole commun au **témoin sans
takalaya** (`docs/rapports-agents/2026-11-01-temoin-sans-takalaya.md` §0 : mêmes jeux, mêmes partages, mêmes critères) :

1. **lire la demande** : le message du commit entre dans l'état comme la question de 2Wiki — chaque mot en est un élément pointable, les
   mots qui existent dans la base sont marqués résolus, chaque nœud visible dit si son nom est dans le message (`code_demande.py`) ; le
   solveur qui fait les démonstrations va à la portée à modifier par `chercher <mot du message> in #fichier` quand il le peut
   (`code_commits.solveur_commit_demande`) ;
2. **écrire du code neuf** : une tête texte minimale et contrainte (`code_texte.py`) — une valeur peut être le candidat « ⟨texte⟩ », qui
   ouvre une suite de décisions de même forme que les autres : chaque candidat est un morceau, (a) pointable (un mot du message, le nom
   d'un nœud visible, le texte d'un littéral visible) ou (b) un jeton du BPE parmi un alphabet borné (676 jetons : les fréquents des
   valeurs neuves du train, plus chaque caractère), masqué par ce que takalaya acceptera (identifiant valide, littéral conforme à sa
   `sorte`, module pointé, nom de calque neuf pas déjà pris dans son parent) ; (c) la recherche de code de même forme (`copier` un nœud
   du même type aux mêmes rôles) est mesurée, pas encore jouée.

Code : `poc/pilote/code_commits.py` (le jeu, le contrôle neutre, le juge, le solveur guidé), `code_demande.py`, `code_texte.py`,
`code_commits_demonstrations.py`, `code_commits_boucle.py` ; tests `poc/tests/test_pilote_commits.py` (7) ; données
`poc/data/jeux/pilote/commits/` ; modèles `poc/data/modeles/pilote-commits-*` ; mesures `poc/data/mesures/pilote.commits-*`.
`poc/reflexion/`, `poc/code_python/`, `takalaya/`, `poc/temoin/` et les autres fichiers du pilote ne sont pas modifiés (importés) ; une
exception consignée : `code_commits.installer_controle_neutre` remplace, dans le processus qui joue, la fonction `reflexion.controles.controle`
pour le seul but `appliquer_commit` (voir §0.3).

## 0. Le protocole (celui du témoin, §0 de son rapport)

### 0.1 — La tâche

- **Entrée** : la première ligne du message du commit (200 caractères au plus) + le fichier d'AVANT, sous la forme de la base takalaya de ce
  seul fichier (`reflexion.taches.tache_de_commit` → `code_python.differences.rejouer` : la base d'avant, et les opérations de référence
  qui ne servent qu'au solveur et à la mesure « bon endroit »). Jamais le texte d'après. Une tâche par fichier `M` ; un commit de Cortex
  = toutes ses tâches.
- **Sortie** : le fichier tel que la version du code le rend (`render_source`) quand le pilote a rendu la tâche (ou atteint une borne).
- **Succès, du plus fort au plus faible** : (1) pytest du commit vert (Cortex, 84 commits avec tests) — copie de `poc/` à l'état d'AVANT
  (`git archive <parent> poc`, sans `data/`), fichiers produits posés, fichiers de test que nomme la commande du commit à l'état d'APRÈS,
  la commande du commit avec `-p no:cacheprovider`, délai 600 s ; (2) tous les fichiers `M` du commit ont l'arbre `ast` du texte d'après
  (`ast.dump`) ; (3) le même critère par fichier ; (4) mesure faible : le fichier diffère de l'avant et compile. Sur CommitPackFT (un
  fichier par commit) : (3) = (2), et (4).
- **Mesures d'accompagnement** : bon endroit (une portée — fonction ou classe de premier niveau — que la référence touche est visée par une
  sous-tâche ou une opération du pilote), bonne fonction (les lignes d'avant que le produit change tombent dans une unité que la référence
  change : la mesure du témoin), pas, coût d'un pas, actions hors du masque (0 attendu), d'où viennent les morceaux des textes libres.

### 0.2 — Les partages (ceux du témoin, graine 20261101, lus, pas recalculés)

- Cortex : `poc/data/jeux/code/partage-commits-20261101.json` — 50 dev (42 avec tests, 169 fichiers `M`), 50 test (42 avec tests, 155
  fichiers `M`) ; **aucun commit de Cortex à l'entraînement**.
- CommitPackFT : `poc/data/jeux/temoin/partage-commitpackft-20261101.json`, par dépôt — train 32 674 fichiers analysables, dev 665,
  test 1 755.

### 0.3 — Ce que le pilote voit pendant la tâche, et ce qu'il ne voit pas

Le contrôle du but `appliquer_commit` de la réflexion compare le rendu au texte d'après et dit « le rendu diffère du texte d'après à
l'octet 2769 » : une fuite de la cible. Ici le contrôle de ce but ne fait que **compiler** (`installer_controle_neutre`) et aucun pytest
ne tourne dans la boucle (le témoin ne peut pas en lancer non plus) : `lancer_tests` rend « compilation seule : ok — 1 fichiers ». Le juge
vient après la tâche, hors de l'environnement.

## 1. Les chiffres bruts

(les chiffres du pilote arrivent après l'entraînement ; ceux-ci sont les références et les plafonds, mesurés en premier)

### 1.1 — Le plafond et les références basses (Cortex, dev 50 / test 50)

| | dev | test |
|---|---|---|
| commits avec tests | 42 | 42 |
| **plafond `M` seuls** : les vrais textes d'après des fichiers `M` posés par le juge → pytest vert | **24 / 42** | **30 / 42** |
| ne rien changer : fichiers à arbre identique / faibles | 0 / 169 · 0 | 0 / 155 · 0 |

Le plafond `M` seuls est bas (24 et 30 sur 42) parce que la plupart des tests d'un commit importent un module que le commit **crée**
(`poc/ingestion/vers_takalaya.py`, statut `A`, que personne n'écrit : « 1 error in 0.06s » à la collecte), ou lisent `poc/data/`. C'est la
borne de tout modèle qui n'écrit que les fichiers `M`, témoin compris. Détails par commit : `data/mesures/pilote.commits-cortex.plafond.dev-test.json`.

### 1.2 — La borne haute de l'environnement : le solveur qui connaît les opérations (`--solveur`)

Le solveur guidé par le message joue les opérations de référence dans le même environnement que le pilote (bornes de 80 pas par sous-tâche
et 1 500 en tout, contrôle neutre), puis le même juge :

| | Cortex dev | Cortex test | CommitPackFT dev | CommitPackFT test |
|---|---|---|---|---|
| fichiers | 169 | 155 | 660 | 1 750 |
| (3) fichiers à arbre identique | 127 (75,1 %) | 116 (74,8 %) | **657 (99,5 %)** | **1 749 (99,9 %)** |
| (4) faible (diffère et compile) | 129 | 119 | 657 | 1 749 |
| bon endroit | 169 | 155 | 660 | 1 750 |
| (2) commits à arbre identique (tous les fichiers `M`) | 25 / 50 | 26 / 50 | — | — |
| (1) pytest vert | 6 / 39 lancés | 11 / 40 lancés | — | — |
| exceptions de l'environnement / actions hors du masque | 41 / 8 205 | 38 / 6 635 | 0 / 7 | 0 / 75 |
| pas par fichier (médiane) | 366 | 306 | 26 | 28 |
| fichiers exclus (rejeu : `KeyError: 'déplacer'`, une clé de portée absente de `reflexion.taches.CLES_DE_PORTEE`) | 7 (dev + test) | | 10 (dev + test) | |

Lecture : sur CommitPackFT (médiane 12 opérations par fichier), l'environnement rejoue presque tout ; sur Cortex (médiane 831 opérations
par commit, des fonctions entières ajoutées), un fichier sur quatre bute sur les bornes de pas (`IndexError` de la navigation
`aller_a`, « borne de pas atteinte » sur des `copier` de 20 parties) : c'est la limite de l'environnement du plan 3, pas du pilote. Le
pytest du solveur (6 et 11) est sous le plafond (24 et 30) pour la même raison plus les 3 commits incomplets (un fichier exclu).

**Où agir, d'après le message seul** (`portées nommées dans le message / portées touchées`) : CommitPackFT dev 55 / 817 (6,7 %), test
123 / 2 258 ; Cortex dev 13 / 486, test 11 / 423 (2,6 %). Le message nomme rarement la fonction : c'est le point dur de la capacité 1
(le solveur a pu faire `chercher` sur 54 fichiers du dev de CommitPackFT sur 660).

### 1.3 — Ce que couvrent la recopie (a), les jetons libres (b) et la recherche de forme (c) — sur les opérations de référence

`poc/pilote/code_texte.py --source commitpackft --splits dev` (`data/mesures/pilote.commits-commitpackft.couverture.dev.json`) ; une
valeur neuve = le `nom`, le `texte`, le `module`, l'`alias` d'un nœud que la référence crée, le nom d'un calque neuf, le nom neuf d'un
renommage. Morceaux : les mots du message, les identifiants du fichier d'avant (`tokenize`), ses littéraux.

| CommitPackFT dev, 660 fichiers, 7 108 valeurs neuves | nombre | part |
|---|---|---|
| (a1) un mot du message, tel quel | 426 | 6,0 % |
| (a1) un identifiant ou un littéral du fichier d'avant, tel quel | 2 228 | 31,3 % |
| (a2) une composition de 2 ou 3 morceaux (`get_name` = `get` + `name` ; `'x'` dont le corps est un morceau) | 200 | 2,8 % |
| (b) rien de cela : des jetons libres (médiane 4 jetons par valeur, moyenne 7,3, max 360) | 4 254 | 59,8 % |

Par clé : `nom` 5 065 valeurs (message 385, fichier 1 875, composition 71, jetons 2 734) ; `texte` des littéraux 1 726 (fichier 301,
message 17, composition 97, jetons 1 311) ; `module` 147 (jetons 100).

(c) Sur 297 fichiers du dev joués dans la base : **2 065 nœuds neufs composés** (un appel, une affectation, un attribut…), dont **1 077
(52,2 %) copiables** depuis un nœud du même type et des mêmes rôles du fichier d'avant avec au plus 2 changements (423 à 1 changement,
654 à 2) ; 334 ont un nœud de même forme mais plus de 2 changements ; 654 n'ont aucun nœud de même forme. Types les plus copiables :
`attribut` 399, `affectation` 154, `instruction_expression` 118, `paramètre` 66, `accès_indicé` 58, `argument_nommé` 56, `appel` 49.

**Cortex (dev + test, 324 fichiers, 62 290 valeurs neuves)** (`data/mesures/pilote.commits-cortex.couverture.dev-test.json`) : (a1) message
4,3 %, (a1) fichier **60,0 %**, (a2) composition 2,2 %, (b) jetons 33,5 % (médiane 4 jetons, moyenne 13,4, max 1 565 : des docstrings et
des gabarits) ; `nom` 42 373 valeurs (fichier 28 827, message 2 195, jetons 10 731), `texte` 19 331 (fichier 8 440, jetons 9 839). (c) sur
116 fichiers : 13 073 composés, **8 077 (61,8 %) copiables** à ≤ 2 changements (1 changement 3 307), 4 523 de même forme à plus de 2
changements, 473 sans nœud de même forme ; types : `attribut` 2 043, `accès_indicé` 1 181, `affectation` 925, `n_uplet` 462.

Lecture : la recopie stricte couvre 37 % des valeurs sur CommitPackFT et 66 % sur Cortex (un gros fichier a déjà presque tous ses noms) ;
le reste demande des jetons libres — mais 4 jetons en médiane : la tête texte a peu à écrire à chaque fois. Et une création composée sur
deux (CommitPackFT) à trois sur cinq (Cortex) pourrait être un `copier` à 1 ou 2 changements au lieu d'une création partie par partie.
Ces parts sont des bornes hautes de (a) : « identifiant du fichier » compte tout le fichier, le pilote ne pointe que ce que la fenêtre
montre (12 lignes de vue, 12 vus, les mots du message).

### 1.4 — Les démonstrations (CommitPackFT train, fichiers de 40 opérations au plus)

`code_commits_demonstrations.py` : 6 000 fichiers du train (un sur cinq, régulier) + dev 660 + test 1 750 ; le solveur guidé par le
message, chaque pas lu par le constructeur à tête texte. Premier jeu (12 h 05) : 7 928 tâches, **212 102 pas, 128 675 décisions de texte,
5 328 pas exclus (2,5 %)** — `op:texte` 1 245 (la mise en forme : le pilote n'écrit pas de texte de nœud), `op:renommer_calque` 159,
`op:attribut` 130, les listes d'opérateurs d'une comparaison rares (`["is not"]`) 60, les noms de calque sans nom (`<lambda>`, corrigé :
des constantes). Le solveur atteint l'arbre d'après sur 7 912 / 7 928. Vocabulaire : 2 333 symboles (celui des tâches fabriquées,
1 320, étendu : `clé:message`, `mot:texte`, 676 `jeton:<id>`, les constantes du train vues ≥ 20 fois).

### 1.5 — L'imitation (pilote 0,45 M, `pilote-commits-02m.pt`, 6 époques de 137 à 335 s sur la carte)

Dev forcé par l'enseignant (14 421 actions, 70 472 décisions) : **actions entièrement justes 54,2 %, décisions justes 78,3 %** (tâches
fabriquées : 99,7 %). Par sorte de décision (4 000 pas du dev) : la sorte d'action 80,9 %, la partie (rôle, attribut ou FIN) 97,1 %, la
cible d'un `lire` 86,8 %, le nœud d'un rôle 79,2 %, le type d'un `créer` 51,3 %, la valeur d'un `nom` 60,6 %, la FIN d'un texte libre
95,4 %, **un morceau d'un texte libre 19,1 % (475 / 2 489)**. La tête texte est le maillon faible : choisir le prochain morceau parmi ≈ 600
candidats (mots du message, noms visibles, jetons) n'est appris qu'à un sur cinq. Variante entraînée aussi sur les 82 000 pas des tâches
fabriquées (`pilote-commits-fab-02m.pt`) : dev forcé 53,2 % à l'époque 4, rien de plus.

### 1.6 — La boucle fermée sur Cortex (pilote 0,45 M, dev 50 / test 50 commits, 169 / 155 fichiers ; 1 235 s)

| | dev | test |
|---|---|---|
| (1) pytest vert | **0 / 39 lancés** | **0 / 40 lancés** |
| (2) commits à arbre identique | 0 / 50 | 0 / 50 |
| (3) fichiers à arbre identique | 0 / 169 | 0 / 155 |
| (4) faible : le fichier diffère et compile | 91 (53,8 %) | 85 (54,8 %) |
| compile / diffère de l'avant | 153 / 107 | 142 / 98 |
| bon endroit (une portée touchée par la référence visée) | **102 (60,4 %)** | **115 (74,2 %)** |
| bonne fonction (les lignes changées tombent dans une unité changée par la référence) | 55 (32,5 %) | 56 (36,1 %) |
| bon fichier (commit : tous les fichiers changés) / bonne fonction sur tous les fichiers | 16 / 4 | 13 / 3 |
| actions hors du masque / refusées par takalaya | **0** / 50 | **0** / 15 |
| pas par fichier (médiane) · arrêtés par le temps (300 s) | 182 · 3 | 188 · 0 |
| coût d'un pas (µs, médiane / p95) ; réseau / état / fenêtre | 28 319 / 186 273 ; 50 / 39 / 10 % | 26 599 / 207 935 ; 57 / 32 / 9 % |
| sortes jouées (dev) | `op:lier` 16 060, `lire` 14 109, `op:créer` 12 306, `op:délier` 3 626, `rendre` 2 027, `ouvrir_sous_tâche` 1 998, … **`chercher` 4** | |

Les textes écrits (dev + test, 19 912 valeurs dans des `créer` acceptés) : 174 constantes du vocabulaire, 118 mots du message pointés,
**19 620 assemblés par la tête texte, dont 2 929 (14,9 %) existent dans le texte d'après** (`bool`, `titres`, `dossier_parquet`,
`tmp_path`, `cible`) ; les autres sont des suites de jetons sans sens (`_3`, `"3"`, `rs.rs.rs`). Les 7 fichiers exclus : `KeyError:
'déplacer'` du rejeu (§1.2). Les pytest échouent presque tous à la collecte (le module créé par le commit manque : la même borne que le
plafond) ou sur le test visé ; le pilote n'en fait passer aucun.

**Une trajectoire réelle, courte, au bon endroit mais fausse** — `commit:33be982:poc/ingestion/regles/lecteur_appris.py` (test), message
« Lecteur v2 : déclencheurs sûrs (supervision_distante.py --declencheurs : 28 398 positifs de train hors preuve…) », 57 opérations de
référence dans `regle` et `ecrire` ; 10 pas :

       1 [0] lire #2450                                                     → ok : fichier lecteur_appris.py
       2 [0] ouvrir_sous_tâche modifier_portée #2450 partie=lecteur_appris.py → ok : sous-tâche:1 ouverte (profondeur 1)
       3 [1] lire #2450 corps#33                                            → ok : affectation
       4 [1] lire #2994 valeur                                              → ok : littéral
       5 [1] <op> copier $1 #2993 texte="\"rs.rs.rs\"" </op>                 → ok : $1 = #2164260865
       6 [1] <op> remplacer #2993 $1 </op>                                  → ok
       7 [1] essayer                                                        → ok : essai gardé (2 écritures) : étape 1
       8 [1] rendre fait                                                    → ok : sous-tâche:1 rendue : fait
       9 [0] lancer_tests                                                   → ok : contrôle : ok — compilation seule : 1 fichier
      10 [0] rendre fait                                                    → ok : tâche rendue : fait

Il ouvre la sous-tâche au niveau du fichier (la référence modifie `regle` et `ecrire`), descend dans une affectation du module, recopie un
littéral avec un texte inventé (`"rs.rs.rs"`), et rend « fait » : le fichier compile, diffère, et n'a rien du commit.

### 1.7 — La boucle fermée sur CommitPackFT (pilote 0,45 M, dev 660 / test 1 750 fichiers ; 2 887 s sur 10 processus)

| | dev | test |
|---|---|---|
| (3) fichiers à arbre identique | **6 / 660**, dont 5 triviales | **10 / 1 750**, dont 10 triviales |
| fichiers dont l'arbre d'avant est déjà celui d'après (commentaires, mise en forme) | 21 | 56 |
| (4) faible : diffère et compile | 433 (65,6 %) | 1 133 (64,7 %) |
| compile / diffère de l'avant | 574 / 519 | 1 519 / 1 364 |
| bon endroit | 600 (90,9 %) | 1 568 (89,6 %) |
| bonne fonction | 416 (63,0 %) | 1 106 (63,2 %) |
| rendues « fait » / arrêtées par le temps | 504 / 1 | 1 320 / 5 |
| actions hors du masque / refusées par takalaya | 1 / 1 670 | 0 / 2 404 |
| pas par fichier (médiane) | 76 | 86 |
| coût d'un pas (µs, médiane / p95) ; réseau / état / fenêtre / exécution | 14 668 / 97 585 ; 47,8 / 40,5 / 10,2 / 1,5 % | 14 773 / 89 887 |
| par taille de la référence : arbres identiques / fichiers | ≤ 5 ops 1 / 232 · ≤ 10 0 / 89 · ≤ 20 2 / 94 · ≤ 40 3 / 129 · plus 0 / 116 | 6 / 581 · 0 / 243 · 1 / 252 · 3 / 304 · 0 / 367 |
| sortes jouées (dev) | `lire` 101 295, `op:créer` 35 116, `op:lier` 27 685, `rendre` 6 625, `ouvrir_sous_tâche` 6 272, `op:délier` 5 730, `essayer` 4 789, `op:remplacer` 3 418, … `chercher` 46 | |

**Une réussite triviale est un commit dont l'arbre d'avant est celui d'après** (un commentaire, une licence ajoutée) : le pilote y crée des
nœuds qu'il ne relie à rien (`créer_calque $1 fonction nom=encoding_8_8`, huit `créer` sans lien), délie puis relie des commentaires, et
le fichier rendu compile avec le même arbre. « Ne rien changer » réussit ces fichiers aussi : **le critère (2)/(3) compte ces commits
comme réussis pour tout modèle qui ne casse pas le fichier** — un point à trancher avec le témoin (§3, point 1).

Les textes écrits (dev + test, 112 841 valeurs dans des `créer` acceptés) : 5 601 constantes du vocabulaire, 171 mots du message pointés,
107 069 assemblés par la tête texte dont **13 870 (13,0 %) existent dans le texte d'après**.

**La seule réussite non triviale** — `commit:b5a049b:poc/setup.py` (dev), « Update do version 0.1.1 which should hopefully trigger
automatic pypi deployment », 2 opérations de référence, 12 pas (la trajectoire en entier) :

       1 [0] lire #2274                                                  → ok : fichier setup.py
       2 [0] ouvrir_sous_tâche modifier_portée #2274 partie=setup.py     → ok : sous-tâche:1 ouverte (profondeur 1)
       3 [1] lire #2274 corps#9                                          → ok : instruction_expression
       4 [1] lire #2471 valeur                                           → ok : appel
       5 [1] lire #2470 mot_clé#2                                        → ok : argument_nommé version
       6 [1] lire #2385 valeur                                           → ok : littéral
       7 [1] <op> copier $1 #2382 texte='0.1.1' </op>                    → ok : $1 = #2164260865
       8 [1] <op> remplacer #2382 $1 </op>                               → ok
       9 [1] essayer                                                     → ok : essai gardé (2 écritures) : étape 1
      10 [1] rendre fait                                                 → ok : sous-tâche:1 rendue : fait
      11 [0] lancer_tests                                                → ok : contrôle : ok — compilation seule : 1 fichier
      12 [0] rendre fait                                                 → ok : tâche rendue : fait

Le diff attendu : `version='0.1'` → `version='0.1.1'`. Le pilote descend jusqu'au littéral de l'argument `version` (le mot « version » du
message est le nom de l'argument : le trait « nom dans le message » le marque), recopie le littéral avec un texte assemblé des morceaux « 0 »,
« 1 », « 1 » du message et des jetons « ' » et « . ». C'est exactement la mécanique voulue ; elle n'a marché qu'une fois.

**Une réussite triviale** — `commit:e548713:poc/plugin/__init__.py` (test), « UPDATE init; add utf-8 encoding », 30 opérations de
référence (un commentaire d'encodage et des lignes), 94 pas : le pilote crée un calque `fonction` nommé `encoding_8_8` (un nom assemblé de
jetons et de morceaux du message), y crée 23 nœuds (`nom` sans attribut, `paramètre` dont l'annotation est son propre nom…) jamais reliés
au fichier, puis délie 7 commentaires du module (`délier #2203 corps#12 #2238`, …) et les relie aux rangs 10 à 16 ; le fichier rendu a
l'arbre d'avant, qui est celui d'après. Compté réussi par (3), à tort au sens du commit.

**Une échouée au bon endroit** (Cortex, §1.6) : `commit:33be982:poc/ingestion/regles/lecteur_appris.py`, le littéral `"rs.rs.rs"` inventé.

### 1.8 — Le pilote de 2,2 M (`pilote-commits-2m.pt`, mêmes démonstrations, 6 époques de 225 à 244 s)

Imitation : dev forcé **60,3 % d'actions justes** (0,45 M : 54,2 %), décisions 81,6 % ; par décision : morceau de texte libre **28,0 %**
(19,1 %), type d'un `créer` 61,7 % (51,3 %), sorte 84,2 % (80,9 %), nœud 85,7 % (79,2 %), partie 98,7 %.

Boucle fermée sur Cortex (dev 169 / test 155 fichiers ; 329 s à 4 ouvriers via `lancer.sh`) :

| | dev | test |
|---|---|---|
| (1) pytest vert | **0 / 39** | **0 / 40** |
| (2) commits à arbre identique / (3) fichiers | 0 / 50 · 0 / 169 | 0 / 50 · 0 / 155 |
| (4) faible : diffère et compile | **149 (88,2 %)** (0,45 M : 91) | **137 (88,4 %)** (85) |
| bon endroit | 153 (90,5 %) (102) | 144 (92,9 %) (115) |
| bonne fonction | 104 (61,5 %) (55) | 106 (68,4 %) (56) |
| bon fichier (commit) / bonne fonction sur tous les fichiers | 44 / 15 (16 / 4) | 45 / 15 (13 / 3) |
| actions hors du masque / refusées | 0 / 1 | 0 / 0 |
| pas par fichier (médiane) · arrêtés par le temps | 53 · 0 (182 · 3) | 49 · 0 |
| coût d'un pas (ms, médiane) ; réseau / état / fenêtre | 15,9 ; 61 / 21 / 15 % | 15,6 |

Textes écrits (dev + test) : 3 706 valeurs (0,45 M : 19 912 — il crée 5 fois moins et ne boucle plus sur `lier`), 3 663 assemblées dont 497
(13,6 %) existent dans le texte d'après. Le 2,2 M agit au bon endroit, change le fichier et le fait compiler neuf fois sur dix, en 50 pas ;
il n'écrit toujours pas le code du commit.

Boucle fermée sur CommitPackFT (dev 660 / test 1 750 ; 910 s à 8 ouvriers via `lancer.sh`) :

| | dev | test |
|---|---|---|
| (3) fichiers à arbre identique | **5**, dont **2 non triviales** (0,45 M : 6 dont 1) | **5**, dont 0 non triviale (10 dont 0) |
| référence « ne rien changer » : arbres identiques (commits de commentaires) | 18 / 665 | 55 / 1 755 |
| (4) faible : diffère et compile | **521 (78,9 %)** (433) | **1 405 (80,3 %)** (1 133) |
| compile / diffère de l'avant | 578 / 602 | 1 551 / 1 604 |
| bon endroit | 599 (90,8 %) | 1 560 (89,1 %) |
| bonne fonction | 482 (73,0 %) (416) | 1 271 (72,6 %) (1 106) |
| actions hors du masque / refusées | 1 / 7 (1 / 1 670) | 2 / 9 (0 / 2 404) |
| pas par fichier (médiane) · arrêtés par le temps | 46 · 1 (76) | 49 · 4 (86) |
| coût d'un pas (ms, médiane) ; réseau / état / fenêtre | 8,9 ; 68 / 22 / 9 % (14,7) | 8,9 ; 58 / 34 / 7 % |

Textes écrits : 33 405 valeurs (0,45 M : 112 841), 30 978 assemblées dont 7 455 (24,1 %) existent dans le texte d'après (13,0 %). Les deux
réussites non triviales du dev sont de la même famille que celle du 0,45 M : `version = '1.0.2'` → `'1.0.3'` (« Change version number to
'1.0.3' », 10 pas : lire le fichier, ouvrir la sous-tâche, `lire #2399 mot_clé#2` → l'argument `version`, `lire #2284 valeur` → le
littéral, `copier $1 #2281 texte='1.0.3'`, `remplacer`, essayer, rendre) et `name='diffenator'` → `'fontdiffenator'` (« Change package name
to fontdiffenator », 11 pas, le texte `'fontdiffenator'` assemblé du mot du message et des guillemets). Dans les deux cas le message
donne le mot à écrire et un nom qui le situe (`version`, `name`) : c'est la zone où les deux capacités suffisent.

**Bilan des deux tailles sur les 2 410 fichiers de CommitPackFT** : 3 commits réels non triviaux réussis (1 + 2, trois mises à jour d'un
littéral de `setup.py`), 0 sur les 100 commits de Cortex ; le passage de 0,45 M à 2,2 M change la conduite (moitié moins de pas, 200 fois
moins de refus, faible 65 → 80 %) et non l'issue.

## 2. Le journal du travail

### 2.1 — 11 h 45, l'état de départ

GPU 246 Mo employés sur 16 Go (puis 11 à 13 Go pris par trois autres entraînements à partir de 12 h), disque 1,2 To libres, charge 0,4
puis 30 à 90 (les boucles des autres agents). Le témoin a déjà publié le protocole et les partages (commits `49fbf2f`, `69916cd`) : repris
tels quels.

### 2.2 — Le jeu et les références (11 h 50 – 12 h 05)

- `tache_de_commit` de la réflexion fonctionne tel quel sur un paquet CommitPackFT (le fichier d'avant seul) : 0,02 s de rejeu, 0,14 s
  de solveur pour 23 opérations ; les textes d'avant et d'après de CommitPackFT ne sont pas dans `operations_commitpackft.jsonl` : lus
  dans `commitpackft/data.jsonl` par numéro de ligne.
- Le contrôle de `appliquer_commit` fuit la cible (l'octet du premier écart) : remplacé par la compilation seule dans le processus qui joue.
- Le plafond pytest du protocole (vrais textes d'après des `M`) : 24 / 42 et 30 / 42 (§1.1).

### 2.3 — La demande dans l'état et la tête texte (12 h 00 – 12 h 15)

- Les mots du message sont des éléments « valeur du but » de clé `message` : ils entrent dans `Constructeur.valeurs` sans rien changer au
  constructeur de base ; `EtatDemande` surcharge `_construire` (les ajoute en fin d'état) et `ligne_de_noeud` (la catégorie 11, « nom dans
  le message » : 0 / 1 exact / 2 morceau / 3 contenu).
- La tête texte réemploie la seule tête du réseau : un morceau est un candidat (un élément pour un morceau pointé, un symbole `jeton:<id>`
  pour un jeton) ; les décisions de texte ont la sorte `valeur` et le contexte `mot:texte`. Les choix de texte sont retirés avant
  `Constructeur.texte()` (qui lit ses choix par position).
- Deux détails trouvés en rejouant : le candidat ⟨texte⟩ était coupé par `CANDIDATS_MAX` quand 64 constantes et 200 noms visibles le
  précédaient (maintenant toujours présent, en dernier) ; `import os.path` : le nom d'un `nom_importé` est pointé (masque `module`).
- Le solveur de la réflexion ouvre la sous-tâche d'un calque neuf avec `partie="calque neuf 3"` (une valeur à blancs, qu'aucune action du
  pilote ne peut porter) : le solveur guidé écrit `partie=neuf` (une constante).

### 2.4 — Les démonstrations (12 h 05)

7 928 tâches en 107 s sur 16 processus (0,2 s par tâche) ; 2,6 Go de pas (les listes de candidats des décisions de texte : ≈ 600 lignes
chacune). Détails §1.4.

### 2.5 — L'imitation et les premières boucles (12 h 15 – 13 h 00)

- Première époque : dev forcé 47,7 % ; boucle d'essai sur 120 fichiers du dev de CommitPackFT avec ce modèle : 0 arbre identique,
  100 faibles, bon endroit 107, 1 129 actions refusées par takalaya (des `lier` répétés sur la même partie), 3 fichiers à la borne de
  1 500 pas (temps 300 s).
- Modèle final (époque 6) : §1.5. Boucle Cortex : §1.6 ; boucle CommitPackFT dev + test (2 420 fichiers) en cours : à 700 fichiers,
  4 arbres identiques, 468 faibles.
- Le coût d'un pas est 5 fois celui des tâches fabriquées (26 à 28 ms contre 5) : l'état du pilote (32 à 39 %) relit les candidats des
  décisions de texte (≈ 600 lignes de candidats par décision, 3 à 5 par action) ; le réseau en prend 50 à 57 % pour la même raison.

### 2.6 — Les boucles complètes et la lecture (13 h 00 – 13 h 40)

- CommitPackFT : §1.7 ; Cortex : §1.6. Les 16 arbres identiques de CommitPackFT lus un à un : 15 sont des commits dont l'arbre d'avant
  est celui d'après ; 1 est la mise à jour d'une version (`'0.1'` → `'0.1.1'`), faite comme il faut.
- La justesse des morceaux de texte sur le dev (4 000 pas) : 2 233 cibles « jeton seul » (rien de pointable n'est un préfixe de ce qui
  reste), 371 trouvées ; 256 cibles pointables, 104 trouvées (les erreurs : un autre morceau pointé 107, un jeton 30, FIN 15).
- Un modèle de 2,2 M sur les mêmes démonstrations (`pilote-commits-2m.pt`) : dev forcé 51,2 → 55,0 → 57,6 % aux époques 1 à 3 (le 0,45 M :
  47,7 → 54,2 % en 6) ; la boucle avec lui suit.

### 2.7 — Incident : les boucles sans borne de fils (13 h 50 – 14 h 15)

Les boucles fermées du 2,2 M (`code_commits_boucle`, 12 + 8 ouvriers) ont été lancées sans `poc/lancer.sh` : `torch.set_num_threads(1)`
dans l'ouvrier ne borne ni OpenBLAS ni les fils des sous-processus ; 23 processus, 1 361 fils, charge 325 pendant 25 minutes, les
renforcements d'un autre agent 3 fois plus lents (signalé par le coordinateur). Les boucles du 0,45 M (§1.6, §1.7) avaient tourné de la
même façon (10 + 10 ouvriers, charge 35 à 90) : leurs chiffres sont justes (chaque pas est déterministe), seul le temps est faux. Arrêt par
pid (parent, puis enfants par `pgrep -P`) : perdu 26 minutes, 200 fichiers de CommitPackFT et 100 de Cortex à refaire (aucun résultat
partiel n'est écrit avant la fin). Relancées à 14 h 16 à travers `poc/lancer.sh` (OMP / OPENBLAS / MKL_NUM_THREADS = 1, jemalloc), 8 + 4
ouvriers.

## 3. Ce qui reste

1. **Un désaccord à écrire avec le témoin** : le critère « arbre identique » compte comme réussi tout commit de commentaires ou de mise en
   forme que le modèle ne casse pas (21 fichiers du dev et 56 du test de CommitPackFT ; 2 de Cortex test) — « ne rien changer » les réussit
   aussi. Proposé : les compter à part (fait ici : « dont triviales »), ou exiger en plus que le TEXTE diffère de l'avant.
2. La tête texte : la capacité (2,2 M en cours), des morceaux plus longs (les 4 000 jetons du BPE comme alphabet, ou les identifiants du
   fichier entier comme morceaux pointables, pas seulement les 12 lignes de la vue), et (c) `copier` depuis un nœud de même forme (une
   création composée sur deux est copiable à ≤ 2 changements) au lieu de créer partie par partie.
3. L'endroit : `chercher` est rarement joué (46 fois sur 192 500 pas du dev de CommitPackFT) parce que rarement démontré (6,7 % des
   portées) ; une démonstration qui résout chaque mot du message avant d'agir rendrait le geste systématique.
4. Le coût d'un pas : 15 à 28 ms contre 5 sur les tâches fabriquées — ≈ 600 lignes de candidats par décision de texte, relues par l'état
   (40 %) et scorées par le réseau (48 %) ; et les `lier` répétés que takalaya refuse (1 670 sur le dev).
5. L'environnement : `reflexion.taches.CLES_DE_PORTEE` n'a pas `déplacer` (17 fichiers exclus du jeu) ; les bornes de pas sur Cortex (le
   solveur lui-même n'atteint que 75 % des fichiers) ; `pytest` des commits qui créent un module : hors de portée de tout modèle qui n'écrit
   que les fichiers `M`.
6. Le renforcement avec le juge pour récompense (la récompense « arbre identique » est presque toujours 0 : rien à renforcer tant que
   l'imitation ne produit pas de réussites).

## 4. Commits (dépôt Cortex)

`7f70e27` (pas 1 : jeu, contrôle neutre, juge, solveur guidé, demande, tête texte, démonstrations, boucle, 7 tests) · `244599e` (rapport,
couverture) · `04c2acd` (imitation, boucle Cortex, analyse des textes) · et le commit des boucles CommitPackFT, de PLAN-REFLEXION §17 et de
PLAN-AGENT §11.13.
