# PLAN-FUSION F2, les corrections — la boucle de contrôle du pilote à graphe (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre à 08 h 55 par le coordinateur. Périmètre : `poc/pilote/*.py`, `poc/tests/test_pilote_*.py`, ce rapport,
`docs/PLAN-FUSION.md` §4, `docs/PLAN-REFLEXION.md`. Rien dans `takalaya/`, `poc/reflexion/`, `poc/trous/`, `poc/connaissance/`, le `.venv`,
`poc/data/takalaya/`. Ressources : `poc/lancer.sh`, 8 ouvriers au plus ; machine libre au départ (charge 0,1, 49 Go disponibles, carte 249 Mio).

**De quoi on parle.** Le pilote à graphe (PLAN-FUSION F2, `poc/pilote/code_graphe.py`) est le pilote sur le code dont l'état, à chaque pas,
est un CALQUE DE TRAVAIL : les nœuds de takalaya que la fenêtre montre plus leurs voisins (parent, parties, fichier, appelants), reliés
par les arêtes réelles de takalaya (`corps#3`, `dans`, `appelle`…) et par les arêtes de la tâche (but → cible, retour → nœud nommé) ;
un réseau de propagation (3 tours, attention par rôle d'arête) encode ce calque, puis le décodeur de P1 choisit l'action. Sur les vrais
commits, il ne fait pas mieux que le pilote à traits (0 pytest / 84, 0 arbre identique / 100 sur Cortex) et il se conduit MOINS bien
(rapport `2026-11-02-plan-fusion-f2-commits.md` § « Où ça casse ») : des boucles d'actions, la valeur recopiée est celle déjà en place,
des actions hors de la sous-tâche que le masque offre, le mauvais frère lu. Ce chantier corrige la BOUCLE DE CONTRÔLE (l'état, le masque, les
candidats), pas le réseau, et mesure après chaque correction.

## 0. Chiffres bruts

**Chaîne finie à 14 h 27 ; lue à 14 h 45.** Les colonnes : P1 = le pilote à traits (typé, 0,45 M ; 2,2 M entre parenthèses) ; F2 = le graphe
sans correction ; round 0 = F2 + masque seul (sans réentraînement) ; c1 = trait `controle` ; c2 = + `valeur_actuelle` ; c3 = + `noms`, en `g04m`
(0,50 M) et `g2m` (2,19 M). Détail en §2.

| | P1 typé 0,45 M (2,2 M) | F2 `g04m` (`g2m`) | round 0 | c1 `g04m` | c2 `g04m` | **c3 `g04m`** | **c3 `g2m`** |
|---|---|---|---|---|---|---|---|
| 367 tâches fabriquées | 320 | 312 (321) | 312 | 318 | 317 | **316** (faute 41, ordre **9 / 15**, remplacement 29) | **326** (faute 46, ordre **10 / 15**, remplacement 33 ; cible 325 atteinte) |
| imitation dev : 367 · commits | — | 99,82 · 57,3 % (99,51 · 62,4) | — | 99,50 · 60,1 | 99,62 · 60,0 | 99,74 · 59,9 | 99,62 · **65,2** |
| Cortex pytest / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 | **0 · 0** | **0 · 0** |
| Cortex faible (dev · test) | 85,5 · 81,6 (89,0 · 90,6) | 64,3 · 66,5 (74,9 · 79,0) | 65,9 · 65,0 | 83,1 · 79,2 | 78,9 · 87,4 | 80,1 · 77,7 | **84,3 · 86,2** |
| Cortex bon endroit | 88,4 · 90,5 (93,6 · 94,3) | 66,7 · 69,6 (64,3 · 58,6) | 66,5 · 69,4 | 80,2 · 83,6 | 78,9 · 81,8 | 78,9 · 82,8 | **38,4 · 44,7** (régression : la mauvaise fonction ouverte) |
| Cortex bonne fonction | 52,3 · 50,6 (67,4 · 62,3) | 38,7 · 43,0 (49,1 · 45,9) | 38,3 · 44,6 | 56,4 · 61,0 | 56,7 · 61,0 | 56,1 · 55,4 | 22,7 · 28,9 |
| Cortex refusées | 1 (0) | 259 (1 449) | 3 | 0 | 0 | 0 | 0 |
| Cortex `délier` · `lier` · `créer` | 1 339 · 1 678 · 7 976 | 40 990 · 23 450 · 11 012 (23 140 · 30 284 · 10 819) | 38 229 · 21 315 · 10 900 | 2 783 · 37 621 · 2 035 | 2 424 · 25 598 · 2 139 | 3 778 · 36 328 · 1 061 | **674 · 1 481 · 806** |
| Cortex fichiers : série ≥ 10 · à 1 500 pas · rendus = avant | 148 · 45 · 29 | 257 · 93 · 96 (205 · 86 · 54) | 255 · 90 · 96 | 93 · 54 · 15 | 84 · 35 · 10 | 112 · 44 · 8 | **28 · 6 · 41** |
| Cortex ne compile pas · pas par fichier | 25 · 69 / 82 | 17 · 87 (22 · 171) | 16 · 87 | 47 · 22 / 25 | 47 · 40 / 17 | 61 · 34 / 17 | **8 · 16 / 15** |
| Cortex ms par pas | 4,9 (10,3) | 12,9 (20,3) | 10,8 | 19,8 | 19,3 | 21,5 | 23,5 · 32,7 (réseau 72 %) |
| CommitPackFT ≤ 40 op. : non triviaux (dev · test) | 0 · 1 (3 · 4) | 0 · 0 (2 · 2) | — | — | — | **0 · 1** | **4 · 1** |
| CommitPackFT faible · bon endroit · bonne fonction (dev) | 81,2 · 87,1 · 69,3 (79,3 · 90,9 · 76,5) | 45,4 · 85,6 · 41,3 (73,4 · 88,0 · 65,1) | — | — | — | 72,5 · 87,9 · **76,1** | 75,5 · 88,2 · 62,1 |
| CommitPackFT rendus = avant · ne compile pas · à 1 500 pas (dev + test) | 179 · 196 · 95 (131 · 266 · 62) | 834 · 147 · 37 (323 · 183 · 371) | — | — | — | 59 · 462 · 104 | 367 · 123 · 200 |
| CommitPackFT refusées · ms par pas | 160 · 4,3 (1 488 · 6,9) | 57 · 9,5 (2 651 · 13,5) | — | — | — | 0 · 9,1 | 0 · 15,7 |

(Toutes les boucles de ce chantier : un entraînement sur la carte et 8 ouvriers en parallèle, charge 10 à 14 ; les ms par pas ne se comparent qu'entre
elles : F2 avait 13 à 19 de charge, P1 une machine libre.)

| | pilote à traits P1 (0,45 M) | graphe F2 `g04m` | **round 0 : F2 + masque (sans réentraînement)** | **round 1 : trait `controle`, `g04m` réentraîné** | **round 2 : + `valeur_actuelle`, `g04m`** |
|---|---|---|---|---|---|
| 367 tâches fabriquées | 320 | 312 (`g04m` e20 ; `g2m` 321) | **312** (identique tâche pour tâche) | **318** (faute 46 / 82, remplacement 33 / 33, ordre **2 / 15**, paramètre 110, renommage 87, nom mort 40) | **317** (faute 45, remplacement 33, ordre 3 / 15, renommage 86 / 87) |
| imitation dev (actions justes) | — | 99,82 % · commits 57,3 % | — | 99,50 % · commits **60,1 %** | 99,62 % · commits 60,0 % |
| Cortex : pytest verts / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 | **0 · 0** | **0 · 0** |
| Cortex faible (dev · test) | 85,5 · 81,6 % | 64,3 · 66,5 % | 65,9 · 65,0 % | **83,1 · 79,2 %** | **78,9 · 87,4 %** |
| Cortex bon endroit | 88,4 · 90,5 % | 66,7 · 69,6 % | 66,5 · 69,4 % | **80,2 · 83,6 %** | **78,9 · 81,8 %** |
| Cortex bonne fonction | 52,3 · 50,6 % | 38,7 · 43,0 % | 38,3 · 44,6 % | **56,4 · 61,0 %** | **56,7 · 61,0 %** |
| Cortex actions refusées | 1 | 259 | **3** | **0** | **0** |
| Cortex `délier` · `lier` · `créer` (331 fichiers) | 1 339 · 1 678 · 7 976 | 40 990 · 23 450 · 11 012 | 38 229 · 21 315 · 10 900 | **2 783 · 37 621 · 2 035** | **2 424 · 25 598 · 2 139** |
| Cortex fichiers `délier` ≥ 20 · `créer` ≥ 20 · série ≥ 10 | 21 · 179 · 148 | 115 · 208 · 257 | 113 · 206 · 255 | **60 · 57 · 93** | **47 · 56 · 84** |
| Cortex fichiers à 1 500 pas · rendus = avant | 45 · 29 | 93 · 96 | 90 · 96 | **54 · 15** (écrit puis jeté : 0) | **35 · 10** (dont valeur en place recopiée : 9, c1 15) |
| Cortex ne compile pas | 25 | 17 | 16 | **47** | **47** |
| Cortex pas par fichier (médiane) | 69 · 82 | 87 · 87 | 87 · 87 | **22 · 25** | **40 · 17** |
| Cortex ms par pas (médiane) | 4,9 · 4,7 | 12,9 · 13,4 | 10,8 · 11,5 | 19,8 · 19,5 (un entraînement sur la carte et 8 ouvriers en parallèle ; réseau 41 % contre 25 %) | 19,3 · 18,4 (même charge) |

Lecture courte (la lecture finale est en §2.5) : le masque seul (round 0) ne change ni l'issue ni la conduite — il supprime les refus (259 → 3) ; les boucles restaient. Le trait
`controle` (round 1) divise `délier` par 15 et `créer` par 5, ramène les rendus identiques de 96 à 15 et les pas par fichier de 87 à 22, et
remonte la conduite au niveau du pilote à traits (faible −2 points, bon endroit −7, bonne fonction +4 à +10) ; une boucle nouvelle apparaît :
`lier #fichier corps#k #n` répété (3 fichiers à 1 500 pas avec ~1 300 `lier`), et 47 fichiers ne compilent plus (17). L'issue (pytest, arbre
identique) ne bouge pas. Round 2 (trait `valeur_actuelle` réparé) : 317 (−1, bruit), Cortex à ±5 points de c1, fichiers à 1 500 pas 54 → 35,
la boucle `lier` de c1 disparue (37 621 → 25 598), les fichiers rendus identiques par une valeur recopiée 15 → 9 ; l'issue ne bouge pas.

**État à 09 h 50 (premier rendu de la main).** Codé, testé (87 verts, 11 sautés ; 5 tests neufs),
poussé : les cinq corrections (§1). Les MESURES tournent dans une chaîne lancée en fond (scripts et journaux dans
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/f2c/` : `round1_demos.sh` → `round1_suite.sh` →
`round.sh c2` → `round.sh c3` ; marqueurs `round1.marque`, `c2.marque`, `c3.marque` ; sorties dans `poc/data/mesures/`) :
- round 0 (masques seuls, correction 3, modèles de F2 sans réentraînement) : `pilote.v2graphe84-g04m-k3-e20.masque.boucle.dev-test` (367 ;
  référence 312) et `pilote.commits-cortex.commits-graphe-g04m.masque.dev-test` (Cortex ; référence : refusées 259, `délier` 40 990, 101 rendus
  identiques à l'avant) ;
- round 1 (c1 : trait `controle`) : démonstrations `code-v2-graphe-c1` (relancées à 09 h 41 après le lancement perdu, §4) et `commits-graphe-c1`,
  modèles `pilote-code-v2graphe-c1-g04m.pt`, `pilote-commits-graphe-c1-g04m.pt`, boucles `pilote.v2graphe-c1-g04m.boucle.dev-test`,
  `pilote.commits-cortex.commits-graphe-c1-g04m.dev-test` ;
- round 2 (c2 : + `valeur_actuelle`) : mêmes sorties avec `c2` ;
- round 3 (c3 : + `noms`, g04m et g2m, Cortex et CommitPackFT ≤ 40 opérations) : `*-c3-g04m`, `*-c3-g2m`, `pilote.commits-commitpackft.commits-graphe-c3-*`.
Dépouillement : `scratchpad/f2c/courbe_k.py <nom>` (367 par famille), `tableau.py` / `tableau_pkl.py 40 <nom>` (colonnes de P1 §1.4),
`repetitions.py <nom>` (`délier` / `créer` / `lire` répétés, séries, refusées, rendus identiques, ms par pas).
Références à battre : 367 → pilote à traits 320, `g2m` F2 321, `g04m` F2 312 ; Cortex `g04m` F2 : faible 62,8 / 66,0 %, bon endroit 65,1 / 69,2 %,
refusées 259, 12,9 ms par pas ; CommitPackFT `g2m` F2 : 2 · 2 non triviaux (typé 3 · 4).

**Point de départ (F2, Cortex `g04m`, 331 fichiers, compté par `repetitions.py`)** : `délier` 40 990 (115 fichiers à ≥ 20), `créer` 11 012
(208 fichiers à ≥ 20), `lire` ≥ 100 dans 94 fichiers, 257 fichiers avec une série ≥ 10 de la même sorte (série la plus longue : médiane 38 à
39), refusées 259, 93 fichiers à 1 500 pas, 101 rendus identiques à l'avant (90 « écrit puis jeté »), 12,9 / 13,4 ms par pas. Le pilote à traits
(P1, 0,45 M) : `délier` 1 339 (21 fichiers), séries ≥ 10 : 148 (médiane 8 à 10), refusée 1, 45 à 1 500 pas, 30 rendus identiques, 4,9 / 4,7 ms.

## 1. Les cinq corrections, une par une (cas concret avant / après)

Chaque correction est derrière un TRAIT de l'état (`code_etat.TRAITS`, gardé avec le modèle) quand elle change ce que le réseau voit, pour
que les modèles de F2, F3 et F4 continuent de voir exactement ce qu'ils ont appris : `controle` (correction 1), `valeur_actuelle` (correction 2,
le trait de P1 réparé), `noms` (correction 4). La correction 3 (le masque) n'est derrière aucun trait : elle ne retire que des candidats que
l'environnement refusait après coup. Les démonstrations sont refaites avec les traits (`code_demonstrations --traits typee,graphe,controle…`,
`code_commits_demonstrations --graphe --traits controle --vocabulaire-de-base …`) : l'état que le solveur enregistre est le même que celui de la
boucle fermée, par construction (même `etat_de`), donc le réseau peut apprendre l'information ajoutée.

### 1.1 — Correction 1 : l'état porte ce que la version a écrit et les dernières actions (trait `controle`)

**Avant (F2, `commit:6907193:poc/ingestion/regles/carriere.py`, Cortex test, `g04m`).** Au pas 21 le pilote ouvre `modifier_portée
carriere.py`, puis du pas 22 au pas 1 502 il joue `<op> délier #2472 corps#7 #2542 </op>`, `corps#6`, `corps#5`… 1 342 fois. Ce que l'état
montrait après le 5ᵉ `délier` : la ligne du fichier #2472 (type fichier, 70 parties au lieu de 75 : le seau de `nombre de parties` ne change
pas, 64 < n ≤ 96), les quatre derniers retours (`sorte:op:délier verdict:ok`, âges 1 à 4) — **les mêmes qu'après le 4ᵉ `délier`**, et les
mêmes après le 1 000ᵉ : l'état est un point fixe, le réseau rechoisit la même sorte. Sur les 331 fichiers de Cortex (`g04m`) : 40 990 `délier`
(115 fichiers à ≥ 20), 11 012 `créer` (208 fichiers à ≥ 20 : le même nœud recréé jusqu'à la borne de 80 pas de la sous-tâche, puis
`rembobiner`), 257 fichiers avec une série de ≥ 10 actions de même sorte d'affilée (série la plus longue : 38 à 39 en médiane), 93 fichiers à
la borne de 1 500 pas, 101 rendus identiques à l'avant (90 « écrit puis jeté »). Le pilote à traits de P1 sur les mêmes fichiers : 1 339
`délier` (21 fichiers à ≥ 20), 148 séries ≥ 10 (médiane 8 à 10), 45 à 1 500 pas, 30 rendus identiques.

**Ce qui est ajouté (`code_graphe.py`).**
- `ecrits_de_la_version(env)` lit les étapes de la version (`env.etapes()` : l'essai ouvert et les essais gardés) : les deux bouts d'un lien lié
  ou délié, l'ancien et le nouveau d'un remplacement, les nœuds créés encore vivants, les calques renommés ou déplacés → {nœud : 1 (étape
  ouverte) | 2 (étape gardée)}. Après le `délier` ci-dessus : {2472: 1, 2542: 1}. La ligne de chacun porte le bit `D_ECRIT` (un bit libre des
  lignes du calque : le bit « dans la tâche » des lignes à traits, toujours à zéro ici).
- La ligne d'état (genre `G_ETAT`) porte l'HISTORIQUE du cadre (`historique_du_cadre`, incrémental sur les faits `retour` du calque du cadre) :
  symbole 1 = la sorte de la dernière action (`sorte:op:délier`), catégorie 8 = combien de fois cette sorte vient d'être jouée d'affilée (en
  seau : 1 → 2, 5 → 6, 1 000 → 18), catégorie 9 = son total dans le cadre. Après le 5ᵉ `délier` : (sorte:op:délier, seau 5, seau 5) ; après le
  6ᵉ : (…, seau 6, seau 6) — l'état n'est plus un point fixe avant 1 024 répétitions.
- Des arêtes de la ligne d'état : `écrit` (rang 1 ou 2) vers chaque nœud écrit, `vu` (rang = âge, 1 à 12) vers les derniers nœuds visités
  (`env.vus`) — « ce nœud, je viens de le lire il y a 3 pas » était un trait des lignes à traits (`rang parmi les vus`) que F2 avait retiré.
Cas réel du test (`poc/tests/test_pilote_code_graphe_corrections.py`, petit fichier `compte.py`) : après `lire #2244`, `ouvrir_sous_tâche
modifier_portée #2244`, `lire`, `lire`, `<op> délier #2244 corps#3 #2262 </op>` : lignes de #2244 et #2262 à `D_ECRIT`, état = (`sorte:op:délier`,
seau(1), seau(1)), arêtes `écrit` → #2244 (1), #2262 (1), `vu` → #2244 (1) ; un second `délier` → (…, seau(2), seau(2)). Sans le trait : rien.

### 1.2 — Correction 2 : la valeur déjà en place est marquée (trait `valeur_actuelle`, réparé)

**Avant (F2, `commit:bf1f62c:poc/rcamp/rcamp/settings/auth.py`, CommitPackFT dev, `g04m`).** Message « Change PAM stack back to login » ;
`lire #2253 valeur` (le littéral `'/login'`, le bon nœud) → `copier $1 #2252 texte='/login'` → `remplacer #2252 $1` : le littéral est remplacé
par sa copie, « fait », fichier inchangé — 89 fichiers de CommitPackFT de cette forme ; F3 (réparation, constante) : 0 / 67, « il écrit la valeur
actuelle ». Le pilote à traits de P1 avait le trait `valeur_actuelle` (PLAN-REFLEXION §15.8) : à la décision `valeur` d'un `copier … attr=`, le
candidat dont le texte est la valeur que la source porte déjà reçoit le rang 1 (`Constructeur._valeurs_de_copie`). Deux défauts : (a) les
démonstrations du graphe (F2, traits `typee,graphe`) ne portaient pas ce trait ; (b) **le trait ne marquait jamais un littéral entier** :
la valeur en place se lit par `valeur_en_texte("3")`, qui rend `"3"` (du JSON : la chaîne se relit comme un nombre), alors que le candidat
typé de littéral porte `3` — sur `LIMITE = 3`, le candidat `3` restait au rang 0 avec le trait (vérifié avant la correction : rangs {0}).

**Ce qui est fait.** `_valeurs_de_copie` compare aux deux écritures (`valeur_en_texte(x)` et `str(x)`) ; les démonstrations corrigées portent le
trait. Cas du test : `copier` du littéral `3`, décision `valeur` pour `texte` : le candidat `3` est au rang 1 (0 sans le trait), les autres
(`1`, `2`, `4`… du fichier) au rang 0.

### 1.3 — Correction 3 : le masque ne propose plus ce que takalaya refuse

**Avant (F2).** 1 511 `délier` refusés (« #2574 est hors du sous-arbre du calque #2610, où la version est posée » : la version d'un commit est
posée sur le fichier ; le masque de l'environnement offre `délier` depuis tout calque de la fenêtre qui a des parties visibles, le DOSSIER qui
contient le fichier compris) ; 21 + 23 `lier … nom` refusés (« le type fonction accepte le rôle nom 1 fois au plus »). Un refus est un pas
perdu et un retour « erreur » que le réseau n'a jamais vu en démonstration.

**Ce qui est fait (`code_etat.Constructeur`).** `dans_la_version(n)` : vrai pour un nœud neuf, pour le calque d'attache, pour un nœud rangé dans
son sous-arbre (`env.m.is_in_calque(n, attache)`) ou dont le fichier y est ; gardé pour toute la tâche. Les SOURCES de `lier`, `délier`,
`remplacer`, `renommer` et le calque de `créer` / `créer_calque` sont filtrés ; les liens de `délier` aussi (`_liens_a_delier`). `_roles_pleins(de)` :
les rôles dont `au_plus` est atteint par les parties actuelles sont retirés des rôles proposés à `lier` (`_roles_a_lier`). Cas du test : les
sources de `délier` = {le fichier #2244} (le dossier `essai` #2239 n'est plus proposé) ; `_roles_a_lier(compter)` ne contient plus `nom` mais
`corps`. Cette correction ne demande aucun réentraînement : elle se mesure d'abord avec les modèles de F2 (round 0, §2).

### 1.4 — Correction 4 : le bon frère à lire, par l'arête « même nom » (trait `noms`)

**Avant (F2, `commit:3073a03:poc/setup.py`, CommitPackFT dev, `g04m`).** Message « Change version number to '1.0.3' » ; `lire #2399 mot_clé#14`
→ `install_requires`, pas `version` : le mot `version` du message est un élément (`clé:message`) relié par une arête `message` aux nœuds de la
FENÊTRE qui portent ce nom — or les 14 `mot_clé#k` de l'appel `setup(…)` sont des parties à ouvrir (des voisins du calque), pas des éléments ;
aucune arête ne relie le mot au mot-clé `version=`. Le `g2m` l'apparie par les jetons des noms, le `g04m` non.

**Ce qui est fait (`code_graphe.py`).** (a) `EtatDemandeGraphe._lier_la_demande`, après l'extension du calque : l'arête `message` (rang 1) va vers
TOUS les nœuds du calque — fenêtre et voisins — dont la clé de nom est le mot (un littéral `'1.0.3'` s'apparie au mot sans ses guillemets) ;
(b) `_lier_les_memes_noms` : des arêtes `même_nom` entre les nœuds du calque de même clé (le nom d'un nœud nommé, le texte d'un littéral), au
plus `MEME_NOM_MAX` = 8 par clé (`self` relierait tout) ; la jointure est celle de takalaya D151 — `VoisinageTakalaya.memes_noms` lit
`name_keys` sur l'archive de la base pour les nœuds de la base (l'empreinte du texte de `attribut:nom`, puis `attribut:texte`) — ou son
équivalent Python (`cle_de_nom` : le nom lu, ou le texte court d'un littéral). Le test vérifie que les deux voies rendent les mêmes paires sur
le petit fichier (`x` du paramètre de `f1` et sa lecture `x + 1`), et que le mot `compter` du message est relié à la fonction `compter` quand
elle n'est qu'un voisin (pas dans la fenêtre).

### 1.5 — Correction 5 : `code_entrainer.py` sans `--familles`

`familles_demandees(None)` rend « toutes » ; l'aide est corrigée ; le journal d'entraînement écrit `"familles": "toutes"`. Aucune mesure
antérieure n'en dépendait (journal §4, 08 h 55).

## 2. Les mesures

### 2.1 — Round 0 : le masque seul (correction 3), modèles de F2 sans réentraînement

`pilote.v2graphe84-g04m-k3-e20.masque.boucle.dev-test` : **312 / 367, tâche pour tâche le total de F2** (faute 40, ordre 6, remplacement 29 ;
0 refusée avant comme après — les 23 refus `lier … nom` de F0-F2 venaient d'un autre modèle). `pilote.commits-cortex.commits-graphe-g04m.masque`
: refusées **259 → 3** (dev) et 108 → 0 (test) ; tout le reste à ±2 (faible 110 / 102 contre 108 / 105, bon endroit 111 / 109 contre 112 / 110,
`délier` 38 229 contre 40 990, 90 fichiers à 1 500 pas contre 93, 96 rendus identiques). Le refus n'était pas la cause des boucles : le pilote
déliait les parties du fichier qui SONT dans le sous-arbre, une à une ; retirer celles qui n'y sont pas change 3 % des `délier`.

### 2.2 — Round 1 : le trait `controle` (correction 1), `g04m` réentraîné (20 époques ; 0,495 M)

**367 tâches fabriquées** (`pilote.v2graphe-c1-g04m.boucle.dev-test`) : **318 / 367** (dev 148, test 170 ; F2 `g04m` 312, `g2m` 321, traits 320) :
remplacement 29 → **33 / 33**, faute 40 → **46 / 82** (le meilleur `g04m` ; `g2m` F2 45), ordre 6 → **2 / 15** (régression : 4 tâches), 2 actions
refusées (F2 : 0). Imitation dev 99,50 % (F2 99,82 : la ligne d'état change à chaque pas, le réseau a plus à lire). Coût du pas 11,5 ms (F2
11,8 ; état 3,6 ms).

**Cortex, 100 commits (331 fichiers)**, `pilote.commits-cortex.commits-graphe-c1-g04m.dev-test` : pytest **0 / 42 · 0 / 42**, arbre identique
**0 / 50 · 0 / 50** (comme tout le monde) ; faible **143 (83,1 %) · 126 (79,2 %)** (F2 108 / 105 ; typé 147 / 129) ; bon endroit **138 (80,2 %) ·
133 (83,6 %)** (F2 112 / 110 ; typé 152 / 143) ; bonne fonction **97 (56,4 %) · 97 (61,0 %)** (F2 65 / 68 ; typé 90 / 80 : le graphe corrigé est
au-dessus du pilote à traits sur ce critère) ; refusées **0** ; rendus identiques à l'avant **7 · 8** (F2 51 / 45 ; typé 11 / 18), dont « écrit puis
jeté » 0 (F2 90) ; pas par fichier **22 · 25** (87 ; typé 69 / 82) ; fichiers à 1 500 pas 29 · 25 = **54** (93 ; typé 45) ; **ne compile pas 22 · 25 =
47** (F2 17 ; typé 25 — le prix des écritures qui aboutissent : un fichier où rien n'a été écrit compile toujours).

**Les répétitions (`repetitions.py`)** : `délier` **2 783** (F2 40 990 ; typé 1 339), fichiers à ≥ 20 `délier` **60** (115 ; 21) ; `créer` **2 035**
(11 012 ; 7 976), fichiers à ≥ 20 `créer` **57** (208 ; 179) ; fichiers avec une série ≥ 10 de la même sorte **93** (257 ; 148), série la plus longue
médiane **6** (38–39 ; 8–10) ; `lire` médian par fichier 8 (40 ; 11–17). Mais `lier` **37 621** (F2 23 450 ; typé 1 678) : trois fichiers à 1 500
pas font ~1 300 `lier` chacun (`commit:4dfe88f:poc/ingestion/vers_takalaya.py`, `commit:1172b1e:poc/jeux/telecharger.py`,
`commit:8cf0d7e:poc/ingestion/vers_takalaya.py`).

**Le cas concret — `commit:6907193:poc/ingestion/regles/carriere.py` (Cortex test), avant / après.**
- F2 `g04m` (1 503 pas, 17 refus, rendu « fait », pas faible) : pas 0 `lire #2472 corps#73` ; 1 `ouvrir_sous_tâche modifier_portée #7162` ; 2 à 8
  trois `créer $k nom … nom=PLAN_15` et trois affectations ; 9 `essayer` (7 écritures gardées) ; 10 `rendre fait` ; 11 à 20 une deuxième sous-tâche
  (imports `PLAN.PLAN` créés deux fois) ; 21 `ouvrir_sous_tâche modifier_portée #2472` ; **22 à 1 502 : `délier #2472 corps#7 #2542`, `corps#6
  #2540`, `corps#5 #2535`, `corps#8`, `corps#9`, `corps#11`, … 1 342 fois**, 17 refusés.
- round 1 `g04m` (104 pas, 0 refus, rendu « fait », faible, bon endroit) : 0 `lire #2472` ; 1 `ouvrir_sous_tâche modifier_portée #2472` ; 2 à 6
  `lire #2472 corps#52` (fonction `nom_de_l_organisation`) → `corps#6` (boucle) → `corps#2` → `valeur` (appel) → `argument#1` (littéral) ; 7 `copier
  $1 #4310 texte="96"` ; 8 à 22 : `lire #2472 corps#37` → … → les éléments d'un ensemble de littéraux, chacun `copier $k #… texte='96'` ou
  `texte="\"mr.'''…96'…\""` ; 23 `essayer` (7 écritures gardées) ; 24 `rendre fait` ; puis trois sous-tâches de la même forme (`lire`, `copier`,
  `remplacer` : 66 `lire`, 15 `remplacer`, 9 `copier`) et `rendre fait`. **La boucle a disparu** (aucune sorte jouée plus de 6 fois d'affilée) ; ce
  qui reste faux est la VALEUR écrite (le mot `96` du message recopié dans des littéraux de la bonne fonction) — le cas des 60 % de valeurs neuves
  hors message et fichier, et la correction 2 (round 2) pour la valeur en place.
- **La boucle nouvelle — `commit:4dfe88f:poc/ingestion/vers_takalaya.py`** (1 503 pas, faible, bon endroit) : sous-tâche 1 : `renommer`, `créer
  nom_importé`, `copier`, puis cinq `lire #2633 corps#k` → `délier #2633 corps#k #n` (un commentaire, un import, une ligne vide, une affectation),
  `essayer` (8 écritures), `rendre fait` ; sous-tâches 2 à 24 : la même forme (`lire` une partie du fichier, la `délier`) ; sous-tâche 25 : **`lier
  #2633 corps#580 #4011`, `corps#581 #3090`, `corps#582 #2809`… 1 334 `lier`** jusqu'à 78 écritures puis `rembobiner`, `rendre fait`. L'historique
  dit « `lier` × 1 000 d'affilée » (seau 18) ; le réseau ne l'a pas lu comme un signal d'arrêt — dans les démonstrations, un `lier` est suivi d'un
  autre `lier` quand le solveur recolle un corps entier (`remplacer_dans_fichier`), jamais au-delà de quelques dizaines. Les 4 tâches d'ordre
  perdues (2 / 15) sont peut-être de la même famille (ordre = `délier` / `lier` des arguments) : à lire au round 2.

### 2.3 — Round 2 : trait `controle` + `valeur_actuelle` (correction 2), `g04m` réentraîné (lu à 12 h 15)

Vérification demandée : la boucle des 367 a bien tourné en entier — lancée à 11 h 49 (en parallèle de l'entraînement des commits, selon
`round.sh`), finie à 11 h 57 : 453 s, 367 tâches, journal complet ; le marqueur « fini » n'est écrit qu'après. Imitation : 367 dev 99,62 %
(c1 99,50, F2 99,82), commits dev 60,0 % (c1 60,1, F2 57,3) ; `valeur / attr:texte` 600 / 600 justes au dev (le candidat au rang 1 est appris).

**367 tâches** (`pilote.v2graphe-c2-g04m.boucle.dev-test`) : **317 / 367** (dev 152, test 165 ; c1 318, F2 312) : faute 45 / 82 (c1 46), ordre **3 / 15**
(c1 2, F2 6), remplacement 33 / 33, renommage 86 / 87 (−1 : une tâche arrêtée par le temps), paramètre 110, nom mort 40 ; 0 refusée.

**Cortex 100 commits** (`pilote.commits-cortex.commits-graphe-c2-g04m.dev-test`) : pytest **0 / 42 · 0 / 42**, arbre identique **0 · 0** ; faible **135
(78,9 %) · 139 (87,4 %)** (c1 143 / 126 ; typé 147 / 129) ; bon endroit **135 (78,9 %) · 130 (81,8 %)** (c1 138 / 133) ; bonne fonction **97 · 97**
(c1 97 / 97) ; refusées 0 ; rendus identiques à l'avant **7 · 3 = 10** (c1 15, F2 96) ; ne compile pas 30 · 17 = **47** (c1 47) ; pas par fichier 40
· 17 (c1 22 / 25) ; fichiers à 1 500 pas **21 · 14 = 35** (c1 54, F2 93, typé 45) ; `délier` **2 424** (c1 2 783), `lier` **25 598** (c1 37 621 ; les trois
fichiers à 1 300 `lier` de c1 n'y sont plus, 35 fichiers restent à la borne), `créer` 2 139 ; fichiers avec une série ≥ 10 : **84** (c1 93, F2 257),
série maximale médiane 5–6 ; ms par pas 19,3 · 18,4 (même charge qu'au round 1).

**La valeur en place, mesurée par un indice** (le fichier rendu identique à l'avant AVEC au moins un `remplacer` et sans `rembobiner` : la seule
façon d'écrire sans rien changer est de remplacer un nœud par une copie qui porte la même valeur) : F2 2 (ses 96 identiques étaient surtout
« écrit puis jeté »), **c1 15, c2 9**. Les six fichiers passés de « identique » (c1) à « changé » (c2) sont tous `poc/intellect/entrainer_marcheur.py`
(cinq commits) — le cas concret : **`commit:6d1a6c3:…/entrainer_marcheur.py`**, c1 : `lire #2741 corps#37` (une affectation annotée) → `lire #3078
valeur` (un dictionnaire) → **`copier $1 #3077`** (une copie SANS changement) → `remplacer #3077 $1` → `essayer` (2 écritures gardées) → « fait » :
rendu = avant, pas faible ; c2 : `lire #2741 corps#29` → `lire #3041 valeur` (un littéral) → **`copier $1 #3040 texte="0"`** → `remplacer` → « fait » :
faible (le littéral a changé). Le candidat au rang 1 (la valeur en place) n'est plus pris pour un littéral ; la copie sans changement d'un
dictionnaire (c1) est une autre forme du même défaut — `copier` avec FIN tout de suite — que ni le trait ni l'historique ne marquent (le
candidat FIN d'un `copier` sans changement devrait porter « ne change rien »). Il reste 9 fichiers de cette forme.

**Les tâches d'ordre (2 → 3 / 15 ; F2 6 / 15).** Relues tâche par tâche : F2 réussit `ramener_nom_de_famille`, `ramener_parents`,
`ramener_sujet_au_titre`, `ramener_type`, `_morceau_du_titre`, `_nom_x` ; c1 `ramener_sujet_au_titre` et `_porteur` ; c2 ces deux plus `ramener_type`.
Ce ne sont pas des boucles (17 à 39 pas, « fait » rendu ; une seule à 413 pas en c1). Cas `ordre:poc/ingestion/entites.py:ramener_parents` : les
trois pilotes jouent la même ouverture (`appelants #117248` → 3 sites ; `vérifier_appel #119621` ; `copier $1 #119621 argument#1:#119618
argument#2:#119616` ; `remplacer` ; contrôle ok) ; au troisième site, F2 copie le bon appel `#445650` avec les deux arguments échangés (contrôle ok,
réussi) ; **c1 copie `#445649` (le nœud voisin, pas l'appel) → contrôle « 1 sur 1 dans le mauvais ordre », `rembobiner`, rend « fait » quand
même** ; c2 réussit ce site mais rate le premier (`argument#1:#119620 argument#3:#119616` : un rang 3 sur un appel à deux arguments). La perte sur
l'ordre est un choix de NŒUD ou de RANG au `copier`, pas un effet de la boucle de contrôle — la famille a 1 866 pas de démonstration (le
déséquilibre signalé par F3 §8.3) et varie d'un entraînement à l'autre (F2 : 1 / 15 à k = 1, 6 à k = 3).

### 2.4 — Round 3 : + trait `noms` (correction 4), `g04m` et `g2m` ; Cortex et CommitPackFT (lu à 14 h 45)

Démonstrations c3 identiques en comptes à c1 / c2 (108 825 pas ; commits 212 368 pas, 5 557 exclus) : les traits ne changent que les lignes et les
arêtes. Imitation : 367 `g04m` 99,74 %, `g2m` 99,62 % ; commits `g04m` 59,9 %, **`g2m` 65,2 %** (F2 62,4 ; typé 2,2 M 59,9).

**367 tâches** : `g04m` **316** (faute 41, **ordre 9 / 15** — c2 3, F2 6 —, remplacement 29, renommage 87) ; **`g2m` 326 / 367** (dev 152, test 174 ;
faute 46 / 82, **ordre 10 / 15**, remplacement 33 / 33, renommage 87, paramètre 110, nom mort 40 ; 0 refusée ; 21,7 ms par pas dont réseau 14,8) :
**au-dessus de la cible 325, du `g2m` F2 (321) et du pilote à traits (320)** ; l'ordre, 6 → 2–3 aux rounds 1 et 2, remonte à 9–10 avec les arêtes
`même_nom` (le trait `nom_du_but` de P1 donnait 9 / 15 : la jointure par le nom est bien ce qui manquait à l'ordre des arguments).

**Cortex, 100 commits.** `g04m` c3 : faible 80,1 · 77,7 %, bon endroit 78,9 · 82,8 %, bonne fonction 56,1 · 55,4 %, rendus identiques 8, à 1 500 pas
44, `lier` 36 328 (la boucle `lier` revient : 3 778 `délier`, 112 séries ≥ 10), ne compile pas 61. **`g2m` c3** : faible **84,3 · 86,2 %** (F2 `g2m`
74,9 · 79,0 ; typé 2,2 M 89,0 · 90,6), **bon endroit 38,4 · 44,7 %** (F2 `g2m` 64,3 · 58,6 ; typé 93,6 · 94,3), bonne fonction 22,7 · 28,9 %, refusées
0 (F2 1 449), `délier` **674** (F2 23 140), `lier` **1 481** (30 284), `créer` 806 (10 819), séries ≥ 10 : **28** (205), à 1 500 pas **6** (86), pas par
fichier **16** (171), ne compile pas **8** (22), rendus identiques 41 (54, dont écrit puis jeté 1). pytest **0 / 84**, arbre identique **0 / 100** pour
les deux. Pourquoi le bon endroit tombe au `g2m` : sur 194 fichiers hors du bon endroit (167 faibles), le pilote lit le fichier, descend dans UNE
fonction (`lire #2447 corps#40` → `ouvrir_sous_tâche modifier_portée #2760 exporter_corpus`) et y change un littéral ou un nom (`copier $1 #2968
texte=" événements"`, `renommer $2 #2490 forme_jeux`), alors que la référence touche `main` — le message (« Phase 5 : jeux/generer.py … ») ne nomme
aucune fonction du fichier ; le `g04m` c3 sur le même commit ouvre le fichier (bon endroit). Le `g2m` c3 a appris une conduite courte et sûre (16 pas,
8 fichiers ne compilent pas, 6 à la borne) mais choisit la portée sans appui : la décision « quelle fonction » est sous-déterminée quand le
message ne nomme rien.

**CommitPackFT ≤ 40 opérations (dev 544, test 1 384).** `g04m` c3 : non triviaux **0 · 1** (F2 0 · 0 ; typé 0,45 M 0 · 1), faible 72,5 · 73,1 % (F2
45,4 · 50,4 ; typé 81,2 · 80,3), bon endroit 87,9 · 88,3 (égal), **bonne fonction 76,1 · 79,2 %** (F2 41,3 · 46,3 ; typé 69,3 · 69,9 : au-dessus du typé),
rendus identiques 24 · 35 (F2 259 · 575 ; typé 48 · 131), **ne compile pas 125 · 337** (F2 37 · 110 ; typé 54 · 142), à 1 500 pas 38 · 66 (F2 9 · 28),
refusées 0, 9,1 · 8,3 ms. **`g2m` c3 : non triviaux 4 · 1 = 5** (F2 `g2m` 2 · 2 = 4 ; typé 2,2 M 3 · 4 = 7) — `ad54fa1 settings.py` (« Reduce
MAX_FLIGHTS on screen to 10 »), `3073a03 setup.py` (« Change version number to '1.0.3' »), `16d77ff setup.py` (« Advance PyPI version to 2.5 »),
`2036e97 activeusers/__init__.py` (« Increment version to 0.1.2 »), `9abce17 pastas/version.py` : tous des littéraux dictés par le message, 8 à
10 pas ; faible 75,5 · 74,3 % (F2 73,4 · 73,5), bon endroit 88,2 · 88,5, bonne fonction 62,1 · 61,9 (F2 65,1 · 63,3), rendus identiques 105 · 262
(F2 86 · 237), ne compile pas 30 · 93 (F2 56 · 127), à 1 500 pas 45 · 155 (F2 100 · 271), refusées 0 (F2 929 · 1 722), 15,7 · 15,0 ms.

**Le cas `commit:3073a03:poc/setup.py` (« Change version number to '1.0.3' »), le bon frère à lire.** F2 `g04m` : `lire #2399 mot_clé#14` →
`install_requires`, copie en place `'argparse >= 1.13'`. **c3 `g04m` : `lire #2399 mot_clé#2` → `argument_nommé version`** (l'arête `message` du mot
`version` vers le mot-clé, un voisin du calque, a suffi au 0,5 M) → `lire #2284 valeur` → **`copier $1 #2281 texte='1.0.0'`** : la valeur EN PLACE
recopiée malgré son rang 1 (faible, pas d'arbre identique). **c3 `g2m` : les mêmes quatre premiers pas, puis `copier $1 #2281 texte='1.0.3'`** →
arbre identique en 10 pas. Le frère est trouvé par les deux tailles ; la valeur n'est prise que par la grande.

### 2.5 — La lecture finale

1. **Chaque correction a fait ce qu'elle visait, mesurable sur la conduite, et rien sur l'issue.** Masque (round 0) : refusées 259 → 3, le reste
   inchangé. `controle` (c1) : `délier` ÷ 15, `créer` ÷ 5, « écrit puis jeté » 90 → 0, pas par fichier 87 → 22, faible et bon endroit +15 points ;
   une boucle `lier` apparaît. `valeur_actuelle` réparé (c2) : fichiers identiques par une valeur recopiée 15 → 9, à 1 500 pas 54 → 35, la boucle
   `lier` de c1 disparaît. `noms` (c3) : ordre 2–3 → 9–10 / 15, 367 `g2m` 326 (cible 325), le mot-clé `version=` lu par le `g04m`, CommitPackFT
   `g2m` 5 non triviaux (F2 4, typé 7), bonne fonction du `g04m` au-dessus du typé sur CommitPackFT (76 / 79 % contre 69 / 70). pytest 0 / 84 et arbre
   identique 0 / 100 sur Cortex pour tous : **la boucle de contrôle n'était pas ce qui sépare 0 de 1 sur les vrais commits.**
2. **Ce qui reste faux, et pourquoi.** (a) Les valeurs neuves hors du message et du fichier (60 % des valeurs d'un commit, M1) : le pilote
   corrigé va au bon endroit et écrit un mot du message (`96`, `_160`, `5.questions.questions`) — c'est faux par construction, pas par conduite.
   (b) La copie SANS changement (`copier $1 #n` puis FIN, `remplacer`) : 9 fichiers de Cortex au c2, la forme restante de « la valeur en place » que
   ni le rang 1 ni l'historique ne marquent ; et la valeur en place encore prise par le `g04m` malgré le rang 1 (`setup.py`). (c) Le choix du
   nœud ou du rang au `copier` (ordre : `#445649` le voisin au lieu de l'appel ; `argument#3` sur un appel à deux arguments) et le choix de la
   PORTÉE quand le message ne nomme rien (`g2m` c3 : bon endroit 38 % sur Cortex) : des décisions sous-déterminées par ce que l'état montre.
3. **Le prix d'écrire** : les fichiers qui ne compilent plus montent (17 → 47 → 61 au `g04m` sur Cortex ; 147 → 462 sur CommitPackFT) à mesure que les
   boucles disparaissent — avant, un fichier bouclait ou était rembobiné, il restait compilable ; maintenant il est modifié et faux. Le `g2m` c3
   écrit peu et juste du point de vue de la syntaxe (8 et 123).
4. **Le coût du pas** n'a pas baissé (19 à 23 ms sous charge ; 11,5 ms sur les 367 comme F2) : le cache des lignes gagne 10 % de la construction ; le
   reste est du Python par nœud ; D150 non branché (§3).
5. **Ce que ça dit pour la suite** : la conduite du graphe est au niveau du pilote à traits (ou au-dessus : bonne fonction) ; ce qui manque est en
   amont de la boucle — produire la valeur (P3 / F4 : copie de forme, trous), et une décision de portée appuyée sur autre chose que le message
   (les tests qui couvrent, les appelants). La prochaine mesure qui sépare : les commits SIMPLES (valeurs toutes dans le message ou le fichier),
   où le `g2m` c3 fait 5 / 1 923 ; là, la copie sans changement et la valeur en place sont les deux défauts à zéro.

## 3. Le coût du pas (D150 `node_lines`)

**Profil de la construction du calque (`EtatDemandeGraphe`, traits `typee,graphe,controle,noms,valeur_actuelle`) sur 346 états de 6 commits
réels de Cortex (dev), le long des trajectoires du `g04m` de F2, sous cProfile** (`scratchpad/f2c/profil_etat.py`) : construction médiane
5,74 ms (61 éléments, 38 voisins, 259 arêtes en médiane). Où : `_etendre` 1,09 s sur 2,22 (les voisins : `ligne_de_noeud` 0,70 s pour 26 141
lignes, soit 27 µs la ligne, dont `Etat.ligne` 0,46 s — les ids de symboles, les jetons, la liste ; `_ajouter_voisin` 0,56 s ; `lu` 0,38 s pour
180 191 lectures dont 26 458 `_lire` : `env.parties` 0,27 s et `env.court` 0,10 s) ; `Etat._construire` 0,60 s (les éléments) ; `_ajouter_pieces`
0,25 s (les mots du message). Ce qui coûte est du Python par nœud, refait à chaque pas pour des nœuds qui n'ont pas changé.

**Ce qui est fait : `Etat.ligne` gardée par tâche** (`caches_du_pilote(env)["lignes"]`, clé = ses arguments ; une fonction pure du vocabulaire) :
lignes et arêtes identiques sur 146 états (`scratchpad/f2c/egalite_cache.py`, le cache vidé avant chaque second état) ; construction 5,74 →
5,14 ms sous profil (−10 %). Le reste est réparti (`_ajouter_voisin`, `lu`, `_arete`, `role_structurel`, `profondeur`).

**Ce qui n'est pas branché : D150 `node_lines`.** Il remplacerait, pour les nœuds de la BASE vus pour la première fois dans la tâche, les six
lectures de `Etat._lire` (type, calque, fichier, nom, parties) et `parent` / `profondeur` — mais `lu` est déjà gardé par tâche pour ces nœuds
(`caches["base"]`) : la part qui reste par pas est `env.remplacant`, `env.court` (le texte court, que `node_lines` ne donne pas : il faut
relire la tranche du fichier par l'étendue) et le recompte des parties des nœuds touchés par la version. Et deux colonnes manquent pour
reproduire la ligne à l'identique : le nombre d'APPELANTS d'une fonction (`env.nombre_d_appelants`, la tranche `appelle` des entrantes ; la
colonne « degré entrant » compte toutes les familles) et « remplacé » (la version). Le gain attendu est de l'ordre de 0,5 ms sur 5 ; le risque,
une ligne différente de celle des démonstrations. Non fait ici (§5) ; ce qu'il faudrait à takalaya est en §6.

## 4. Le journal du travail

- 08 h 55 — lecture des rapports F2 / F3 / takalaya D150–D154 et du code (`code_graphe.py`, `code_etat.py` : `Constructeur`, `code_boucle.py`,
  `code_demonstrations.py`, `code_commits_*.py`, `code_entrainer.py`). Tests de départ `-k "pilote or reflexion"` : 82 verts, 11 sautés (38 s).
  Constat sur les mesures d'entraînement (`data/mesures/pilote.*.entrainement.json`) : tout entraînement sur le jeu v2 ou v3 a passé
  `--familles` explicitement (six ou sept familles) ; les seuls sans `--familles` sont ceux du jeu v1 (`code-02m`… : 41 827 pas), dont les trois
  familles SONT tout le jeu v1 — le défaut n'a faussé aucune mesure, il a seulement fait perdre un lancement à F2 (§3.5 de son rapport).
- 09 h 10 — les cinq corrections codées (`code_graphe.py`, `code_etat.py`, `code_entrainer.py`), 5 tests neufs, 87 verts ; commit 2becade. Profil
  de la construction du calque (§3) ; `Etat.ligne` gardée par tâche (lignes identiques sur 146 états) ; commit 1477b4e.
- 09 h 15 — démonstrations du round 1 lancées (`code-v2-graphe-c1`, traits `typee,graphe,controle`, 8 ouvriers, variantes d'ordre 4) ; les rounds
  c2 (`+ valeur_actuelle`) et c3 (`+ noms`, avec g2m et CommitPackFT) mis en file derrière.
- 09 h 39 — **les 1 853 tâches du round 1 en exception** : `'Etape' object has no attribute 'renommes'` — le jeu v2 tourne sur l'environnement
  GELÉ de la réflexion (`code_gel.installer(43544ba)`), dont `Etape` n'a ni `renommes` ni `deplaces` (ajoutés par P4 le 1ᵉʳ novembre) ; 24 min
  perdues. Corrigé (`getattr`, commit aaaa7fc), les autres lectures vérifiées dans le gel (`vus`, `etapes`, `membres`, `monde.attache`) ;
  relancé à 09 h 41 ; une fumée de 4 tâches avec tous les traits (`controle,valeur_actuelle,noms`) lancée à côté pour ne pas reperdre un round.

## 5. Ce qui n'a pas été fait

- Le candidat FIN d'un `copier` sans changement n'est pas marqué « ne change rien » (9 fichiers de Cortex, §2.3) ; le rang 1 de la valeur en place
  n'est pas appris par le `g04m` sur CommitPackFT (`setup.py` : `'1.0.0'` recopié).
- La boucle `lier` du `g04m` (c1 : 3 fichiers à 1 300 `lier` ; c3 : 36 328 `lier`) n'est pas traitée à part : l'historique la montre (seau 18), le réseau
  ne s'arrête pas ; un masque « au plus k `lier` d'affilée sans `essayer` » serait une règle à la main — non fait.
- Le `g2m` c3 sur Cortex ouvre la mauvaise fonction (bon endroit 38 %) : non analysé au-delà de deux trajectoires (§2.4).
- Une seule graine par round : les écarts de 1 à 5 tâches sur les 367 (316 / 317 / 318) sont du bruit d'entraînement (P1 §15.9 : ± 5,3).
- D150 `node_lines` non branché (§3 : gain attendu ~0,5 ms sur 5, deux colonnes manquent pour une ligne identique).
- Les 100 commits de Cortex et CommitPackFT au `g2m` ne sont joués qu'au round 3 (coût : 2 h 15 pour Cortex `g2m` à 1 ouvrier en F2).
- La chaîne corrections + renforcement sur le graphe ; les démonstrations à notes de F3 avec les traits (jeu v3).

## 6. Ce qu'il faut à takalaya

- Pour brancher D150 `node_lines` sans changer une ligne : une colonne « entrantes par rôle donné » (le nombre d'appelants = la tranche
  `appelle`), et le texte court d'un nœud (la première ligne de son étendue, 60 caractères) en un appel pour un lot — ou `names` étendu au
  texte d'un littéral.
- D151 `name_keys` rend une empreinte : un nœud de la BASE et un nœud NEUF de la version de même nom ne se comparent pas par cette voie
  (`VoisinageTakalaya.memes_noms` les sépare ; le voisinage Python les relie) ; `name_keys(…, version=v)` sur les ids de la version, ou la clé
  d'un texte donné (`name_key_of_text`), les relierait.
- `is_in_calque(n, calque)` existe dans le module gelé de la réflexion (b25387d) ; `in_calque_many` (D141) non : le masque teste nœud par nœud
  (gardé par tâche).

## 7. Commits (dépôt Cortex)

- `2becade` — les cinq corrections, 5 tests, rapport ouvert.
- `1477b4e` — `--traits` / `--vocabulaire-de-base` des démonstrations de commits ; `Etat.ligne` gardée par tâche ; rapport §1.
- `aaaa7fc` — `getattr` sur `renommes` / `deplaces` (environnement gelé du jeu v2).
- le commit qui suit — rapport §0, §3, §4, §5, §6 à 09 h 50.
