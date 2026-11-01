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

(la suite au fil du travail)

## 3. Le journal du travail

- 22 h 50 — lecture des documents et du pilote ; F0 : `ablater_lignes` dans `code_etat.py`, `--ablation` dans `code_entrainer.py` ; les deux
  réentraînements (b) et (c) lancés sur la carte (4 min chacun), puis les trois boucles fermées en chaîne (8 ouvriers).
- 23 h 00 — `code_graphe.py` écrit ; essai de fumée sur deux tâches réelles du dev v2 (paramètre, faute) : 0 pas exclu, 54 à 486 nœuds par
  pas, 200 à 1 700 arêtes ; la propagation incrémentale rendait des vecteurs faux (écart 0,15) : un nœud absent du calque pendant un pas
  gardait un vecteur calculé avant que ses sources changent — corrigé (une entrée ne vaut que si elle a été vue au pas précédent).
- 23 h 25 — F0 (b) : 300 / 367. Tests `test_pilote_code_graphe.py` 4 / 4.

## 4. Ce qui reste

(au fil du travail)

## 5. Ce qu'il faut à takalaya

(au fil du travail)

## 6. Commits

(au fil du travail)
