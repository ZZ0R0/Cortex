# PLAN-FUSION F0 et F2 — l'ablation des traits, puis l'encodeur par propagation sur le graphe (1ᵉʳ–2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 1ᵉʳ novembre à 22 h 50 par le coordinateur. Périmètre : `poc/pilote/*.py`, `poc/tests/test_pilote_*.py` ; rien dans
`poc/reflexion/`, `poc/connaissance/`, `poc/trous/`, `poc/code_python/`, `poc/temoin/`, `poc/intellect/`, `takalaya/`.

**De quoi on parle.** Le pilote sur le code (PLAN-REFLEXION §12, §15, §19 ; `poc/pilote/code_*.py`) est un petit réseau (0,41 M de
paramètres) qui, à chaque pas, voit l'état d'une tâche de code dans takalaya et choisit une action parmi celles que takalaya permet. Jusqu'ici
(`code_etat.Etat`), l'état est une LISTE de lignes d'entiers : une ligne par nœud de la fenêtre, faite de traits écrits à la main (le type, le
rôle, mais aussi « est la cible du cadre courant », « est dans le fichier de la racine », « son nom est une valeur du but », « nommé par un
retour en échec », la profondeur…), et rien ne relie une ligne à une autre. **F0** mesure ce que ces traits valent : le même pilote,
réentraîné sans eux. **F2** remplace la liste par un CALQUE DE TRAVAIL — des nœuds de takalaya reliés par leurs arêtes réelles — encodé par
PROPAGATION (k tours où chaque nœud reçoit les messages de ses voisins, pondérés par le rôle de l'arête), sans aucun trait écrit à la main.

Code : `poc/pilote/code_graphe.py` (neuf : `EtatGraphe`, `Voisinage` / `VoisinageEnvironnement`, `Vecteurs`, `Propagation`, `PiloteGraphe`,
`RapideGraphe`) ; `code_etat.py` (les ablations de F0 : `ABLATIONS`, `ablater_lignes`, le trait `graphe`) ; `code_entrainer.py` (`--ablation`,
`--graphe`, `--tours`, les arêtes dans `compacter` / `assembler`) ; `code_demonstrations.py` (`etat_de`, les arêtes dans `en_tableaux`, le
vocabulaire des arêtes) ; `code_boucle.py` (chargement d'un `PiloteGraphe`, `EtatGraphe`, `RapideGraphe`, rembobinage des vecteurs).
Tests : `poc/tests/test_pilote_code_graphe.py` (4).

## 0. Chiffres bruts

(Les sections 1 à 4 expliquent chaque chiffre.)

**F0 — l'ablation (367 tâches fabriquées v2 : dev 173 + test 194, pilote 0,41 M typé, imitation seule, même recette : 10 époques sur
`code-v2-typee`, 73 473 pas)**

| pilote | imitation dev forcé (actions justes) | boucle fermée 367 | paramètre | renommage | remplacement | nom mort | faute | ordre |
|---|---|---|---|---|---|---|---|---|
| (a) tel quel (P1, `pilote-code-v2typee-02m.pt`) | 99,659 % | **320** | 110 / 110 | 87 / 87 | 31 / 33 | 40 / 40 | 43 / 82 | 9 / 15 |
| (b) sans les traits à la main (`-sans-traits`) | 98,36 % (17 902 / 18 200) | **300** | 110 / 110 | 84 / 87 | 28 / 33 | 40 / 40 | 33 / 82 | 5 / 15 |
| (c) sans les noms (`-sans-noms`) | 96,59 % (17 579 / 18 200) | **299** | 110 / 110 | 87 / 87 | 29 / 33 | 40 / 40 | 30 / 82 | 3 / 15 |

Boucles : 8 ouvriers, machine chargée (un autre agent à 8 ouvriers) ; (b) 897 s, (c) 986 s ; 0 action hors du masque ; une tâche de faute du
dev arrêtée par le temps en (b). Le pas : (a) 6,2 ms médiane (P1, charge 8), (b) 7,7 ms, (c) 6,1 ms — la charge, pas le modèle (même réseau).

**F2 — l'encodeur par propagation (démonstrations `code-v2-graphe`, traits `typee,graphe` : aucun trait écrit à la main ; imitation = dev
forcé, actions justes ; boucle fermée = 367 tâches, 8 ouvriers, machine chargée)**

| réseau | paramètres | imitation (référence 99,659 %) | boucle 367 | paramètre | renommage | remplacement | nom mort | faute | ordre |
|---|---|---|---|---|---|---|---|---|---|
| `g04m` d 48, 3 tours, 10 époques | 493 056 | 99,346 % | **305** | 109 / 110 | 86 / 87 | 28 / 33 | 37 / 40 | 40 / 82 | 5 / 15 |
| `g04m` d 48, 3 tours, **20 époques** | 493 056 | **99,709 %** | **312** | 110 / 110 | 87 / 87 | 32 / 33 | 40 / 40 | 36 / 82 | 7 / 15 |
| `g2m` d 128, 3 tours, 10 époques | 2 183 552 | 99,511 % | **321** | 110 / 110 | 87 / 87 | 33 / 33 | 40 / 40 | **45 / 82** | 6 / 15 |
| courbe k (`g04m`, 10 époques) : k = 1 | 405 600 | 99,187 % | | | | | | | |
| k = 2 | 449 328 | 98,863 % | | | | | | | |
| k = 3 | 493 056 | 99,346 % | 305 | | | | | | |
| k = 5 | 580 512 | 99,247 % | | | | | | | |

Coût d'un pas : `g04m` 10 époques en boucle (torch, propagation incrémentale, charge 12 à 15) **20,0 ms médiane** (p95 35) — réseau 13,4
(65 %), état du pilote 4,1 (25 %), fenêtre et masque 1,6, exécution 0,4 ; `g04m` 20 époques en boucle (**numpy**, propagation complète, charge
3 à 5) **10,5 ms médiane** (p95 22) — état du pilote 3,3 (67 à 76 %), réseau 5,4, fenêtre 1,2, exécution 0,25 ; référence P1 (numpy, charge
8) 4,9 ms. Profil d'un pas sur une tâche (§2.5) : propagation torch complète 7,1 ms contre incrémentale 10,4 (elle recalcule 97 % des nœuds et
paie la comptabilité) ; état 3,5 ms (voisinage Python) contre 4,7 (takalaya, `neighbors_packed`). **Cible ≤ 6 ms non tenue** (10,5 au mieux) :
ce qui reste est la construction Python du calque (§4).

**Non joué (redémarrage de la machine demandé par l'utilisateur, 2 novembre à 1 h 15)** : la courbe k en boucle fermée (k = 1, 2, 5 : modèles
entraînés, boucles non jouées), les 100 commits de Cortex et CommitPackFT dev / test (démonstrations `commits-graphe` arrêtées à leur début :
seuls `vocabulaire.json`, `alphabet.json`, `traits.json` sont écrits) ; la commande de reprise est en §4.

(la suite au fil du travail)

## 1. F0 — l'ablation

### 1.1 — Ce qu'on retire, exactement

Une ligne de nœud (`code_etat.Etat.ligne_de_noeud`) a 40 colonnes : le genre (1), quatre symboles, douze catégories, un mot de seize
drapeaux, six jetons du nom, seize jetons du texte court. Sur un cas réel — la fonction `valeur_en_texte` de `poc/code_python/convention.py`,
cible d'une tâche « ajouter le paramètre strict » — la ligne dit : genre nœud ; symboles `type:fonction`, (rôle : rien), `but:ajouter_paramètre`
(elle est la cible d'un cadre de ce but), (verdict : rien) ; catégories position 1, rang 0, profondeur dans la vue 3 (c'est le nœud en cours),
âge du retour 0, …, profondeur du cadre 1, 6 parties, 7 appelants ; drapeaux : calque, courant, cible ici, fichier du cadre, fichier de la
racine ; puis les jetons de « valeur_en_texte » et de « def valeur_en_texte(v) -> str: ».

**(b) `sans_traits`** garde, sur les lignes de nœud : le genre, le type, le rôle, la position dans la fenêtre, le rang dans le rôle, les
drapeaux structurels (neuf, calque, remplacé, courant, caché), le nom et le texte. Disparaissent : la sorte du but dont le nœud est la cible,
le verdict du dernier retour qui le nomme, la profondeur dans la vue et le trait `sous_tests` qu'elle porte, l'âge du retour, les rangs parmi
les sites à faire / les résultats / les vus, la profondeur du cadre, le nombre de parties, le nombre d'appelants, `nom_du_but`, et les onze
drapeaux de contexte (cible ici / plus haut, calque / parent / remplaçant du courant, symbole du but, dans un échec, site du cadre, fichier du
cadre, fichier de la racine) ; et, sur les candidats d'une décision `valeur`, le rang `valeur_actuelle` (« ce candidat est la valeur que la
source porte déjà »). Les lignes qui ne sont pas des nœuds (but, valeurs du but, état de la tâche, retours, résultats) sont gardées : ce sont
les faits de la tâche, pas des traits d'un nœud. **(c) `sans_noms`** remplace tous les jetons de nom et de texte, sur toutes les lignes, par le
jeton 1 (`</say>`, jamais dans un nom) ; les symboles restent (dont les 182 constantes `val:nom=…` du vocabulaire).

L'ablation s'applique en colonnes sur les démonstrations déjà faites (`code_entrainer.compacter`) et, en boucle fermée, dans `Etat.ligne`
(trait `ablation:<nom>` gardé avec le modèle) : le réseau voit la même chose des deux côtés.

### 1.2 — Ce que ça donne

Voir le tableau du §0. Lecture de (b) : sans les traits, le pilote perd 20 tâches sur 367 (320 → 300) : 10 fautes (43 → 33 sur 82), 4 ordres
(9 → 5 sur 15), 3 renommages (87 → 84), 3 remplacements (31 → 28) ; paramètre et nom mort ne bougent pas. Les traits ne sont pas le plafond
(300 sans eux), mais ils portent 20 tâches, surtout la faute (le trait `valeur_actuelle` et « son fichier est sous tests/ », §15.8) et l'ordre
(`nom_du_but`, §15.3). C'est ce que l'encodeur par propagation doit retrouver par les arêtes.

Lecture de (c) : sans les noms, 299 / 367 (−21) : la faute perd 13 (43 → 30), l'ordre 6 (9 → 3), le remplacement 2 ; **le renommage ne perd
rien (87 / 87) ni le paramètre (110 / 110)** : le nom neuf est une valeur du but pointée par sa clé (`clé:nom`), le nœud à renommer est la
cible du cadre (un drapeau), les occurrences viennent de `lecteurs` — rien de tout cela ne demande de lire un nom. La faute et l'ordre, eux,
comparent des noms (« l'argument au rang 1 porte-t-il le nom du second paramètre ? », « cette fonction est-elle celle que le test nomme ? »).
Les deux ablations se recoupent : traits et noms portent chacun ≈ 20 tâches, sur les mêmes familles (faute, ordre).

(la suite au fil du travail)

## 2. F2 — l'encodeur par propagation

### 2.1 — Le calque de travail d'un pas, sur un cas réel (`EtatGraphe`)

Tâche du dev v2 : « ajouter le paramètre `strict` (mot-clé seul, sans défaut) à `valeur_en_texte` (poc/code_python/convention.py) et passer
`strict=False` à ses 7 appelants ». Au premier pas (`lire #19818`), la fenêtre montre 10 nœuds (la fonction, son fichier, ses parties : le
nom, le paramètre `v`, l'annotation de retour, les trois instructions du corps…) et 5 faits (le but, ses deux valeurs `nom = strict` et
`valeur = False`, l'état, un retour) : **15 éléments pointables**, les mêmes qu'avant, dans le même ordre (le `Constructeur` n'est pas
touché). Le calque de travail y ajoute **39 voisins** lus dans takalaya : les autres instructions du fichier (31 `corps#k`), le dossier qui
range le fichier, les 7 sites d'appel de la fonction (des nœuds `appel` dans `ecrire_op`, `lire_op`…), le `nom` du paramètre ; et **204
arêtes** : `corps#k` (fichier → instruction, avec le rang k), `paramètre#1`, `nom`, `retour`, `valeur`, `condition` (parent → partie),
`dans` (instruction → fonction, fonction → fichier, fichier → dossier), `fichier` (partie → son fichier), `appelle` (site d'appel →
fonction), `cible` (but → fonction, rang = profondeur du cadre), `valeur_de` (valeur → but), `courant` (but du cadre → nœud en cours),
`nomme` (retour → nœud qu'il nomme, rang = âge) ; chaque arête avec son inverse `⁻¹`. Au 4ᵉ pas (`lier #19818 paramètre#2 $2`) : 20
éléments, 59 nœuds, 220 arêtes ; la tâche de faute (`_racines`, poc/ingestion/entites.py) va jusqu'à 486 nœuds et 1 716 arêtes quand la
fenêtre montre une fonction de 60 lignes et ses 16 appelants.

Ce qu'un nœud porte (sa ligne, `ligne_de_noeud`) : son type, son rôle de structure sous son parent et son rang (`argument`, 2), sa
profondeur de calque (fichier 0, fonction 1, instruction d'une fonction 2…), le nombre de ses parties et de ses appelants (en tranches), neuf /
calque / remplacé / caché, les jetons de son nom et de son texte court. Rien du contexte du pas : « est la cible », « nommé par un échec »,
« dans le fichier de la racine » se lisent par les arêtes `cible`, `échec`, `dans` / `fichier`. Les faits (but, valeur, état, retour,
résultat) gardent leur ligne d'avant, sauf les deux colonnes qui pointaient un élément ou un rang (le site d'un résultat, l'âge d'un retour) :
elles passent dans l'arête.

Ce qui change aussi pour le `Constructeur` : une partie qu'un `lire` peut ouvrir est un voisin du calque, donc un candidat qui pointe sur sa
ligne propagée (`element` ≥ nombre d'éléments) au lieu d'une ligne calculée à part (`noeud_hors`) ; vérifié : 0 partie « à part » sur le petit
fichier des tests (75 pointées).

### 2.2 — Le réseau (`Propagation`, `PiloteGraphe`)

Le plongement d'une ligne (`Lignes`, inchangé) donne le vecteur de base de chaque nœud ; un nœud « résumé » (position 0, le CLS d'avant)
reçoit tous les nœuds et n'émet rien. Puis k tours : à chaque tour, pour chaque arête s → t de rôle r et de rang g, la clé est Wk·x_s + e_r +
e_g, la valeur Wv·x_s + e'_r, la requête Wq·x_t ; les poids sont un softmax sur les arêtes entrantes de t (4 têtes) ; x_t += Wo·Σ a·valeur ;
puis un bloc dense. Chaque nœud a une arête `soi`. Le décodeur et les têtes sont ceux de `PiloteCode` (la sorte, puis chaque décision par
produit scalaire requête · vecteur du candidat ; le vecteur d'un élément est sa ligne propagée). Paramètres (vocabulaire de 1 457 symboles,
4 000 jetons, 129 rôles d'arête) : d = 48, 3 tours, 1 couche de décodeur → `g04m` ≈ 0,45 M ; d = 64 → 0,72 M ; d = 128, 2 couches → 2,18 M.
Les plongements des 4 000 jetons (d × 4 000) et des symboles sont la plus grande part ; les tours valent 3 × (12 d² + 2 × 129 d + 64 d).

### 2.3 — Entre deux pas : le cache des vecteurs (`Vecteurs`, `RapideGraphe`)

Les vecteurs de chaque tour sont gardés par nœud (clé : l'id takalaya ; pour un fait, l'id du fait). Au pas suivant, un nœud est « sale » si sa
ligne ou ses arêtes entrantes ont changé, s'il est nouveau, ou s'il n'était pas dans le calque au pas d'avant (il n'a pas vu ses sources
changer) ; au tour l, s'ajoutent les cibles des nœuds sales au tour l − 1. Seuls les sales sont recalculés (projections sur les lignes utiles
seulement) ; le résumé l'est toujours. Vérifié : mêmes vecteurs que la propagation complète (écart 0 sur le petit fichier ; < 1e-4 exigé par
le test). `rembobiner` oublie les vecteurs écrits aux étapes jetées. Mesure du gain : §2.5.

### 2.4 — Les deux voisinages (`VoisinageEnvironnement`, `VoisinageTakalaya`)

Le même calque de travail s'obtient par deux lectures : (a) l'environnement de la réflexion (`env.parent`, `env.parties`, `env.calque_de`,
`sources_in_family`), un appel Python par nœud, mis en cache pour la tâche ; (b) `neighbors_packed` de takalaya (D148, module du `.venv`
depuis le 1ᵉʳ novembre à 23 h 10) sur une archive mmap de la base du monde (sauvée une fois par monde, 0,4 s, 158 Mo), UNE lecture par pas pour
tous les nœuds (16 octets par arête ; 34 nœuds → 329 arêtes en 29 µs, contre 2 320 µs pour les mêmes lectures par l'environnement), les rôles
traduits par `env.noms_de_role`, les parties = les arêtes sortantes dont le rôle est un rôle de structure du schéma (ni attribut ni renvoi), le
parent = l'arête de structure entrante, le calque = l'arête `dans`, les appelants = les `appel` dont le nœud est la `fonction`. Les nœuds
neufs et ceux qu'une étape a liés / déliés passent par (a). Vérifié : graphes identiques (mêmes voisins, mêmes arêtes) sur 5 états du petit
fichier des tests. Choix par `CORTEX_VOISINAGE=takalaya`. Coût par pas des deux : §2.5.

### 2.5 — Les mesures sur les 367 tâches fabriquées

**Les démonstrations** (`code-v2-graphe`, 1 789 s à 8 ouvriers dont 608 de préparation) : 1 853 tâches, 104 359 pas, 1 042 exclus (754
erreurs injectées, les `stirct` absents des candidats : le même compte qu'avant), 84 tâches du train perdues sur l'exception corrigée à 0 h 05
(train 69 767 pas gardés au lieu de 73 473 ; dev 18 200, test identiques). 99 nœuds et 390 arêtes par pas en médiane sur le dev (195 et 768
au plus) ; `hors` (lignes à part) 0 en médiane : les parties à ouvrir pointent sur leur ligne du calque.

**L'imitation** (dev forcé) : `g04m` 99,346 % à 10 époques — la courbe monte encore (99,14 → 99,35 entre les époques 9 et 10) — et
**99,709 % à 20 époques, au-dessus de la référence (99,659 %)** ; `g2m` 99,511 % à 10 époques. Par décision (`g04m` 10 époques), ce qui
reste faux : la sorte 24 / 18 200, `valeur / attr:opérateur` 17 / 707 (l'inversion d'un opérateur dans la faute : là où le trait
`valeur_actuelle` disait « ce candidat est la valeur actuelle »), `valeur / <inconnu>` 69 / 1 053, `noeud / rôle:argument` 7 / 56 et
`rang / rôle:argument` 7 / 36 (l'ordre des arguments, comme avant). À 20 époques : opérateur 6 / 707, inconnu 19 / 1 053.

**La boucle fermée, `g04m` 10 époques : 305 / 367** (dev 152 / 173, test 153 / 194) ; 0 action hors du masque ; 23 actions refusées par
l'environnement, toutes sur une tâche de remplacement (`lier #40271 nom …` : la fonction a déjà un `nom` — le masque de `lier` ne compte pas
`au_plus`, le pilote d'avant ne le choisissait pas) ; 4 fautes et 1 nom mort arrêtés par le temps (600 s : 1 200 à 1 500 pas à 20 ms plus les
`lancer_tests` sous charge), 1 nom mort tué au délai de 900 s. Contre le pilote tel quel (320) : 22 tâches perdues (faute 8, ordre 6,
remplacement 3, nom mort 3, paramètre 1, renommage 1), 7 gagnées (faute 5, ordre 2). Contre le pilote sans traits (300) : +5. Lecture : à
imitation égale ou inférieure (99,35 contre 99,66), le calque de travail retrouve une partie de ce que les traits donnaient (faute 40 contre 33
sans traits et 43 avec).

**La boucle fermée, `g04m` 20 époques (imitation 99,71 %, numpy) : 312 / 367** (dev 149 / 173, test 163 / 194) : paramètre 110 / 110, renommage
87 / 87, remplacement 32 / 33, nom mort 40 / 40, faute 36 / 82, ordre 7 / 15 ; 1 action refusée, 2 ordres arrêtés par le temps. Une meilleure
imitation que la référence (99,71 contre 99,66) ne donne pas une meilleure boucle : la faute dépend de la recherche (34 des 39 échecs du pilote
d'avant étaient aussi ceux du solveur), et la taille compte plus que les époques ici (`g2m` ci-dessous).

**La boucle fermée, `g2m` (2,18 M, d 128, 3 tours, 10 époques) : 321 / 367** (dev 148 / 173, test 173 / 194) — **au-dessus du pilote à traits
(320) et de la cible (≥ 320), sans aucun trait écrit à la main** : paramètre 110 / 110, renommage 87 / 87, remplacement 33 / 33, nom mort 40 / 40,
**faute 45 / 82** (43 avec les traits, 33 sans ; le solveur écrit à la main : 45), ordre 6 / 15 (9 avec `nom_du_but`) ; 0 action hors du
masque, 0 refusée, 0 arrêtée par le temps. Le pas : 23 ms médiane (torch, propagation incrémentale, charge 12 à 15), réseau 16,9 ms.

**Le coût d'un pas** (voir §0) : 20 ms en boucle (charge 12 à 15), 15 ms sur une tâche seule — la cible ≤ 6 ms n'est pas tenue. Décomposition
sur une tâche paramètre (60 pas, `g04m`) : état du pilote 3,5 ms (médiane ; 13,4 au p95 : la construction du calque, 100 à 500 nœuds, et
leurs lectures), réseau 7,1 ms en propagation complète — tout en torch, décision par décision (`code_rapide.Pas`) : le pilote d'avant faisait
le même décodeur en numpy pour 2 ms —, 10,4 ms en propagation incrémentale : **le cache des vecteurs ne rapporte rien ici** : 5 667 des 5 848
nœuds sont recalculés (97 %) parce que la fenêtre change de nœud à presque chaque pas (`lire`), que chaque retour nouveau relie ses nœuds et
que la comptabilité (signatures des arêtes entrantes en Python, M = 400 à 1 700 arêtes par pas) coûte plus que la propagation qu'elle évite.
La propagation complète est le défaut depuis 0 h 45 (`--inference incremental` pour le cache). Voisinage takalaya (`neighbors_packed`) contre
Python : état 4,7 contre 3,5 ms en médiane sur cette tâche, p95 14,0 contre 13,4 — les lectures brutes sont 80 fois plus rapides (29 µs
contre 2 320 µs pour 34 nœuds) mais, les caches Python de la tâche une fois chauds, le coût est dans la construction Python du calque (filtrer
les arêtes par rôle, bâtir les lignes, `lu()` par voisin), pas dans takalaya. Ce qu'il faudrait : la propagation et le décodeur en numpy
(comme `RapideNumpy`), ou la construction du calque côté takalaya (D148 rend déjà les arêtes ; manque la ligne de base du nœud : type, rôle,
rang, profondeur, comptes, nom — un `node_lines(ids)`).

### 2.6 — Trois trajectoires réelles, lues (`g04m` 10 époques, boucle fermée)

**(a) Une faute gagnée par le graphe, perdue par le pilote à traits** — `faute:poc/ingestion/regles/parente.py:_formes_de:616` (920 pas,
profondeur 2, réussie). Le pilote lance les tests (4 sur 4 échouent), demande les fonctions appelées (`appelés #478415`), ouvre
`examiner_fonction` sur la première, la rend « échec », ouvre la deuxième (`#75033`), liste ses sites par `membres` (4 comparaisons, 1 `+`,
0 `-`, 1 opération booléenne, 1 littéral booléen), puis essaie chaque inversion dans une sous-tâche `essayer_correction` : `is` → `==` sur
`#75119`, `==` sur `#75124`, `<=` sur `#75154`, `is` sur `#75199`, `-` sur `#75180`, `or` sur `#75125` — chaque fois `copier`, `remplacer`,
`lancer_tests` (échec), `rembobiner`, `rendre échec` — jusqu'à la bonne. C'est la recherche du solveur, refaite sans aucun trait : la valeur
à écrire (l'opérateur inverse) est choisie parmi les candidats `valeur / attr:opérateur` (17 erreurs sur 707 à l'imitation, 6 à 20 époques),
sans le rang `valeur_actuelle`.

**(b) Une faute perdue** — `faute:poc/mesures/echantillon_dits.py:wilson:135` (59 pas, rendue « échec »). Même recherche : `membres` (1
comparaison, 4 `+`, 3 `-`), puis `!=` sur la comparaison `#376658` (échec), `-` sur `#376678`, `#376685`, `#376708` ; au quatrième essai « les
tests qui échouaient passent, mais 1 test… » (la correction en casse un autre) ; le pilote rembobine et abandonne au lieu de continuer sur les
sites restants — le même abandon que le pilote d'avant sur 34 des 39 fautes ratées (le solveur rate aussi cette tâche : 28 fautes hors des
bornes de 8 fonctions, §15.8 de PLAN-REFLEXION).

**(c) Un ordre perdu** — `ordre:poc/cortex/marche.py:marcher_association` (64 pas, rendue « fait », contrôle faux). Le but de la sous-tâche :
« vérifier l'appel `#407552`, premier = g, second = depart ». Le pilote recopie l'appel en échangeant les arguments 1 et 3 (`argument#1:#407551
argument#3:#407550`) au lieu des deux que le but nomme ; le contrôle dit « 1 sur 1 dans le mauvais ordre » ; il rembobine, crée un littéral
`True` et REMPLACE l'appel entier par lui (« 3 appels nommés marcher_association… » : l'appel a disparu), rembobine, rend « fait » quand même ;
et refait la même chose sur les deux appelants suivants. Ce que le trait `nom_du_but` donnait (« l'argument au rang k porte le nom de la
valeur `second` du but ») n'est pas retrouvé par la propagation : la valeur du but et l'argument sont à trois arêtes (valeur → but → cible →
argument), dans la portée de k = 3, mais la comparaison de deux NOMS (les jetons de « depart » sur la valeur et sur le nœud `nom`) n'est pas
une somme de messages : il faudrait une arête « même nom » (une jointure, que takalaya peut rendre : `search_words` / `resolve_name` sur le
texte de la valeur) ou l'attention croisée du décodeur, qui lit bien les deux mais n'a pas appris à les apparier (ordre 5 / 15, contre 9 avec
le trait et 3 sans les noms).

## 3. Le journal du travail

- 22 h 50 — lecture des documents et du pilote ; F0 : `ablater_lignes` dans `code_etat.py`, `--ablation` dans `code_entrainer.py` ; les deux
  réentraînements (b) et (c) lancés sur la carte (4 min chacun), puis les trois boucles fermées en chaîne (8 ouvriers).
- 23 h 00 — `code_graphe.py` écrit ; essai de fumée sur deux tâches réelles du dev v2 (paramètre, faute) : 0 pas exclu, 54 à 486 nœuds par
  pas, 200 à 1 700 arêtes ; la propagation incrémentale rendait des vecteurs faux (écart 0,15) : un nœud absent du calque pendant un pas
  gardait un vecteur calculé avant que ses sources changent — corrigé (une entrée ne vaut que si elle a été vue au pas précédent).
- 23 h 25 — F0 (b) : 300 / 367. Tests `test_pilote_code_graphe.py` 4 / 4.
- 23 h 30 — F0 (c) : 299 / 367. `VoisinageTakalaya` (D148, module installé à 23 h 10 par le coordinateur) : graphes identiques au voisinage
  Python sur 5 états ; `EtatDemandeGraphe` pour les commits. Démonstrations du graphe lancées (`code-v2-graphe`, traits `typee,graphe`,
  8 ouvriers) : 1 853 tâches, 104 359 pas, 1 042 exclus (754 erreurs injectées, les `stirct` absents des candidats — comme avant), 1 789 s dont
  608 de préparation ; **84 tâches du train perdues sur une exception** (`Monde.parent` rend l'id d'un rôle sans nom, `role_et_rang` attendait
  une chaîne) — corrigé à 0 h 05 (rôle inconnu), les démonstrations ne sont pas refaites pour l'instant (dev et test intacts : 18 337 et
  15 465 pas ; train 70 557 au lieu de 73 473).
- 0 h 05 — entraînements `g04m` (0,49 M, d 48, 3 tours) et `g2m` (2,18 M) sur la carte : 55 et 75 s par époque (10 époques) ; coût d'un pas
  d'entraînement 5,7 ms (assembler 0,15, avant 3,7, arrière 1,8 ; lot de 128 : 195 nœuds au plus, 77 374 arêtes) ; le dev : 99 nœuds et 390
  arêtes par pas en médiane (195 et 768 au plus).
- 1 h 14 — boucle `g04m` 20 époques (numpy) : 312 / 367, 10,5 ms par pas (état 3,3, réseau 5,4). 1 h 15 : le coordinateur demande d'arrêter
  (redémarrage de la machine) : la chaîne des commits est arrêtée au début de ses démonstrations ; rien d'autre n'est lancé.
- 0 h 55 — boucle `g2m` : **321 / 367** (faute 45 / 82, remplacement 33 / 33) ; `RapideGrapheNumpy` (propagation et décodeur en numpy, test à
  1e-4) ; boucle `g04m` 20 époques lancée (numpy), puis les commits.
- 0 h 35 — boucle `g04m` 10 époques : 305 / 367, 20 ms par pas. Courbe k en imitation (99,19 / 98,86 / 99,35 / 99,25 pour k = 1, 2, 3, 5) ;
  20 époques : 99,709 %. Profil d'un pas : la propagation incrémentale est plus lente que la complète (10,4 contre 7,1 ms) → la complète
  devient le défaut. Lancés en chaîne (8 ouvriers) : boucle `g2m`, boucle `g04m` 20 époques, puis les commits (démonstrations `commits-graphe`,
  entraînement, Cortex, CommitPackFT).

## 4. Ce qui reste

0. **La chaîne des commits, reportée après le redémarrage** (arrêtée à 1 h 15 au début des démonstrations, sur demande du coordinateur) ; à
   reprendre dans l'ordre, depuis `poc/`, 8 ouvriers au plus :

       ../poc/lancer.sh ../.venv/bin/python -m pilote.code_commits_demonstrations --graphe --processus 8
       ../poc/lancer.sh ../.venv/bin/python -m pilote.code_entrainer --graphe --taille g04m --tours 3 --epoques 6 \
           --demonstrations data/jeux/pilote/commits-graphe --familles commit --nom pilote-commits-graphe-g04m --part-carte 0.3 --par-decision
       ../poc/lancer.sh ../.venv/bin/python -m pilote.code_commits_boucle --modele data/modeles/pilote-commits-graphe-g04m.pt --source cortex \
           --splits dev,test --processus 8 --demonstrations data/jeux/pilote/commits-graphe --temps-max 300
       ../poc/lancer.sh ../.venv/bin/python -m pilote.code_commits_boucle --modele data/modeles/pilote-commits-graphe-g04m.pt --source commitpackft \
           --splits dev,test --processus 8 --demonstrations data/jeux/pilote/commits-graphe --temps-max 300

   (le même protocole que P1 : pytest, arbre identique non trivial, faible, bon endroit, 0 hors masque ; comparer à `2026-11-01-plan-intelligence-
   p1-generation-typee.md` §1.4). Et la courbe k en boucle : `code_boucle --modele data/modeles/pilote-code-v2graphe-g04m-k{1,2,5}.pt --splits
   dev,test --jeu v2 --processus 8 --sortie data/mesures/pilote.v2graphe-g04m-k{1,2,5}.boucle.dev-test`.
1. **Le coût d'un pas** : 11 à 23 ms selon la voie et la charge, contre 4,9 ms (P1, numpy) et une cible ≤ 6 ms. Où il est : la construction du
   calque en Python (3,3 à 4,1 ms : `lu()` par voisin, filtrage des arêtes par rôle, lignes) et le réseau (7 ms en numpy comme en torch : la
   propagation sur 100 à 500 nœuds et 400 à 1 700 arêtes, trois tours, puis le décodeur). Leviers : (a) le calque construit par takalaya
   (`node_lines(ids)` : type, rôle, rang, profondeur, comptes, nom en un appel, à côté de `neighbors_packed`) ; (b) la propagation incrémentale
   ne vaut que si le voisinage modifié est petit — ce n'est pas le cas quand la fenêtre change de nœud (97 % des nœuds recalculés) : il
   faudrait un calque de travail stable sur la tâche (la fonction, son fichier, ses appelants) plutôt que recentré sur la fenêtre à chaque
   pas ; (c) moins de tours là où la fenêtre est petite.
2. **L'ordre des arguments** (5 à 6 / 15, contre 9 avec `nom_du_but`) : une arête « même nom » entre une valeur du but et les nœuds qui portent
   ce nom (takalaya : `resolve_name` / `search_words` sur le texte de la valeur) — une jointure, pas un trait ; ou un apprentissage plus long
   du décodeur, qui voit les deux.
3. **Les 84 tâches du train perdues** dans les démonstrations (`Monde.parent` et un rôle sans nom ; corrigé) : refaire `code-v2-graphe`
   (30 min) et réentraîner — les chiffres ci-dessus sont sans elles (69 767 pas de train au lieu de 73 473).
4. **La courbe k en boucle fermée** : seule k = 3 est jouée ; k = 1, 2, 5 ne sont mesurés qu'à l'imitation (99,19 / 98,86 / 99,25 contre 99,35) —
   à 10 époques les écarts sont de l'ordre du bruit d'entraînement (k = 2 < k = 1).
5. **Le masque de `lier`** ne compte pas `au_plus` : 23 actions refusées sur une tâche (le pilote d'avant ne les choisissait pas).
6. **Les faits d'erreur et les notes de P4** (`erreur_de_test`, `cadre_d_erreur`, `valeur_locale`, `note` : `env.visibles`) sont des nœuds du
   calque dès qu'ils sont dans la fenêtre (leurs parties `cible`, `site`, `cadre#k`, `locale#k` deviennent des arêtes) — F3 : les jouer sur
   le jeu v3 de P4 avec les démonstrations de réparation.
7. La chaîne corrections + renforcement (§15.4–15.5) n'est pas refaite sur le graphe.

## 5. Ce qu'il faut à takalaya

- **`neighbors_packed`** (D148) fait ce qu'il faut : 34 nœuds → 329 arêtes en 29 µs, graphe identique à celui que l'environnement construit
  en 2 320 µs ; mais la famille d'une arête ne dit pas « partie de structure » : il faut traduire le rôle par son nom et exclure les attributs
  et les renvois (`référence`, `appelle`, `importe`…) côté Python (`VoisinageTakalaya.structure`). Une famille ou un filtre « structure »
  (comme `parties_de`) éviterait ce tri.
- **Les lignes de base des nœuds en un appel** : type, rôle sous le parent et rang, profondeur de calque, nombre de parties et d'appelants,
  nom, texte court (`node_lines(ids)` → uint32 × k) — aujourd'hui `Etat.lu()` fait 6 appels par nœud et c'est le premier coût du pas.
- **Les nœuds d'une version dans `neighbors`** : les nœuds neufs (ids ≥ 2³¹) et les liens / déliés d'une étape passent encore par
  l'environnement ; `version_neighbors` (D148 sur `Archive`) le permet quand la version est sur l'archive (D149), pas quand elle est sur la
  `Takalaya` chargée du monde.
- **`vectors_set` / `version_vectors_*`** (D147) : non branchés — le cache des vecteurs n'a pas rapporté (§2.5) ; ils serviront quand le
  calque de travail sera stable sur la tâche (F5 : vecteurs de base appris puis écrits dans la base).

## 6. Commits (dépôt Cortex)

- `58d1d9a` — F0 : `ABLATIONS`, `ablater_lignes`, `--ablation` ; F2 : `code_graphe.py` (calque de travail, `Propagation`, `PiloteGraphe`,
  `RapideGraphe`, `Vecteurs`), 4 tests ; rapport.
- `c0f7391` — F0 (c) ; `VoisinageTakalaya` (D148) ; `EtatDemandeGraphe` (commits) ; `--graphe` des démonstrations de commits.
- `c62cd72` — première boucle `g04m` 305 / 367 ; propagation complète par défaut ; rôle de parent sans nom.
- `8129db2`, `c62c73a` — `RapideGrapheNumpy` (propagation par segments, test à 1e-4), défaut de la boucle.
- `e4b271a` — boucle `g2m` 321 / 367 ; trois trajectoires lues.
- le dernier commit — boucle `g04m` 20 époques 312 / 367 ; rapport §0, §4 ; PLAN-FUSION §4 F2 ; PLAN-REFLEXION §21.
