# PLAN-FUSION — fusionner le réseau et takalaya : le nœud et son vecteur comme unité d'échange (1ᵉʳ novembre 2026)

État : **proposé** par l'assistant le 1ᵉʳ novembre 2026 au soir, en réponse au constat de l'utilisateur : « takalaya et le modèle sont
très mal couplés ; ils passent par une interface délétère pour les capacités d'échange et de réflexion ». Rien n'est lancé tant que
P1 (génération typée, `poc/pilote/`) n'a pas livré.

Légende : `✅` fait · `🔸` proposé · `⬜` ouvert.

# 1. Le couplage d'aujourd'hui, sur un pas réel

Tâche : « ajouter le paramètre `strict` à `valeur_en_texte` et le passer à chaque appel ». À chaque pas :

1. `code_etat.py` pose une dizaine de questions à takalaya (nœuds du calque courant, sorties, appelants, règles-nœuds, portée) ;
   takalaya répond par des listes d'ids.
2. Python **aplatit** en 50 à 600 « éléments pointables », chacun réduit à quelques traits écrits à la main (type, rôle, nature, « le nom
   est dans le message », profondeur). Les liens entre éléments ne sont pas donnés : « l'appel n° 7 est dans la fonction n° 3 qui est dans
   le fichier n° 1 » devient trois traits séparés.
3. Le réseau (0,45 M) encode chaque élément depuis ses traits et son nom haché, attend sur la liste, note les actions candidates
   (masquées par les règles-nœuds), argmax.
4. L'action est exécutée dans takalaya ; le résultat revient en texte (« ok : fonction valeur_en_texte ») et redevient un élément.
5. Entre deux pas, le réseau garde **un seul vecteur** (celui du candidat choisi) — la cause de la dégradation v1 du 1ᵉʳ novembre.

Takalaya est un outil appelé par de la colle Python ; le réseau voit un instantané aplati reconstruit à chaque pas. Seule fusion
réelle : le masque (les règles-nœuds sont les seules sorties légales). Ce qui est bon et conservé : le pointage, le masque, les
versions, le juge, le monde B.

# 2. La nouvelle communication : cinq pièces

Chaque pièce est donnée avec ce qu'on aurait physiquement.

## 2.1 — Le vecteur d'un nœud vit dans takalaya `🔸`

Chaque nœud porte un **vecteur de base** (128 nombres en demi-précision), calculé depuis ce que takalaya sait du nœud (type, rôle,
profondeur, rang, comptes de co-occurrence, forme) plus un petit résidu appris ; et, pendant une tâche, un **vecteur d'activation**
stocké dans la version de la tâche. Sur le disque : un fichier de vecteurs à côté de chaque base de code (22 M de nœuds × 128 × 2 octets
= 5,6 Go), lu en mmap ; dans la version de la tâche, les vecteurs des quelques milliers de nœuds touchés. Rembobiner la version
rembobine la pensée.

## 2.2 — Le voisinage se lit par lots `🔸`

Une requête `neighbors(ids, familles, limite)` rend, pour 2 000 nœuds, leurs arêtes (rôle, cible) : `dans`, `contient`, appelants,
lecteurs, tests qui couvrent, `alias`, `note`, `erreur`. Le graphe vu par le réseau est le graphe de takalaya. D101 (lots) en est la
moitié ; le reste est à décider côté takalaya (§5).

## 2.3 — Le réseau propage sur le graphe `🔸`

Trois tours de propagation : à chaque tour, le vecteur d'un nœud est mis à jour depuis ceux de ses voisins, pondérés par le rôle de
l'arête (attention par rôle). Cas concret : une fonction avec 12 appelants dans 4 fichiers. Aujourd'hui : 12 éléments portant le trait
« appelant », rien ne les relie. Après trois tours : le vecteur de chaque appel dit « appel qui passe 3 arguments dans le fichier X » ;
celui de la fonction agrège « 12 appels, dont 3 passent des mots-clés ». La décision se lit par produit scalaire entre un vecteur de
requête et les vecteurs des nœuds : pointeur et masque inchangés, calculés depuis la structure.

Coût : trois lectures par lots (~1 ms) et trois passages du réseau (~1 ms) : ~6 ms par pas (aujourd'hui 1,4 à 5 ms).

## 2.4 — La sortie est une écriture, le résultat une lecture, sans texte entre `🔸`

L'action crée un nœud dans la version ; takalaya l'exécute ; le nœud créé reçoit un vecteur au tour suivant. Les faits des exécuteurs
(tests, erreurs, valeurs des variables — P4) et les notes (`noter` — P4) sont des nœuds, donc des vecteurs, donc visibles par
propagation.

## 2.5 — Rien n'est recalculé de zéro entre deux pas `🔸`

Le calque d'activation persiste ; seul le voisinage modifié est repropagé. L'état est dans les nœuds, pas dans un vecteur de liaison :
la classe de défauts « vecteur transmis du mauvais candidat » disparaît.

# 3. Ce que ça apporte aux capacités sur le code

| Capacité | Chiffre d'aujourd'hui | Mécanisme fusionné | Mesure |
|---|---|---|---|
| Trouver tous les endroits | pilote 110 / 110 (témoin 0 / 23 à N ≥ 8) | conservé, sans trait à la main | ≥ 325 / 367 sans trait |
| Localiser une faute | faute 43 / 82 (solveur 45) | faits d'erreur = nœuds reliés aux lignes ; le nœud fautif est coloré par propagation | faute → 60 / 82 avec les démonstrations de réparation de P4 |
| Produire la valeur neuve | 60 % des valeurs hors message et fichier ; borne trous 94,8 % | candidats de copie (`formes_proches`) = nœuds avec vecteurs ; le choix est appris | écart borne / réel sur les trous — **F4 (2 novembre) : plafond des candidats 79 %, réel au squelette du corrigé 38 % (g2m), règle 39 %, sans copie 36 % ; le choix appris ne bat pas la règle** |
| Tenir une tâche longue | ordre 12 / 15 ; commits > 20 ops : 0 | plan dans le graphe (notes, sous-calques, versions) relu par propagation | réussite en fonction du nombre d'opérations |
| Accumuler la connaissance | tout dans 0,45 M de poids | vecteur de base appris une fois (P3, 1 M de trous) puis écrit dans la base ; réseau 1 à 5 M | transfert trous → commits ; éditabilité ≥ 99 / 100 |
| Réfléchir plus longtemps | une trajectoire gloutonne | plus de tours, calque de travail plus large | réussite en fonction du nombre de tours |

Risque principal : des vecteurs de base par nœud qui mémorisent (le 33,6 M du témoin apprenait son train par cœur dès la 5ᵉ époque).
Parade : vecteur de base surtout structurel (comptes, forme), petit résidu appris, écart train / dev sur les trous mesuré à chaque
entraînement.

# 4. Le plan, dans l'ordre, avec la mesure de chaque pas

- **F0 — l'ablation** `✅` fait le 1ᵉʳ novembre à 23 h 30 (Fable ; `docs/rapports-agents/2026-11-01-plan-fusion-f0-f2-propagation.md` §1) : le pilote 0,41 M
  typé réentraîné sans ses traits à la main (type, rôle, position, rang, nom et masque seulement) : **300 / 367** (tel quel 320 ; faute 43 → 33,
  ordre 9 → 5, renommage 87 → 84, remplacement 31 → 28 ; paramètre 110 et nom mort 40 inchangés) ; sans les noms (jetons remplacés par un jeton
  unique) : **299 / 367** (faute 30, ordre 3 ; renommage et paramètre inchangés). Les traits ne sont pas le plafond (300 sans eux) mais portent
  20 tâches, toutes dans la faute et l'ordre : c'est là que F2 doit les retrouver par les arêtes.
- **F1 — takalaya** `✅` fait le 1ᵉʳ novembre (Fable, 22 h 10 → nuit ; `docs/rapports-agents/2026-11-01-plan-fusion-f1-takalaya.md`) : D147
  vecteurs (fichier `TKVEC01` à côté de la base, f16, 1 M × 128 sauvés en 256 ms, 2 000 lus en 71 µs ; activation par version), D148
  `neighbors` par lots sur les trois classes (2 000 composés de la stdlib en 0,35 ms, 2 000 fonctions riches en 7,5 ms), D149 versions
  posées sur une `Archive` (`Fold` générique ; `open_version` 208 ns ; sous-ensemble : occurrence, dénotation, calque, liens, retrait,
  remplacement, rendu, étapes, vecteurs ; `version_operations` à la place de `fold_into` ; non repris : D78, renommage, règles, `Archives`).
  Module NON installé dans le `.venv` ; 214 tests Rust, Python 19/19.
- **F2 — l'encodeur par propagation** `✅` fait en partie, 2 novembre à 1 h 15 (Fable ; `poc/pilote/code_graphe.py` ; rapport
  `docs/rapports-agents/2026-11-01-plan-fusion-f0-f2-propagation.md`) : le calque de travail (éléments d'avant + voisins de takalaya : parent,
  parties, calque, fichier, appelants ; arêtes réelles avec leurs inverses ; lignes structurelles sans aucun trait), 3 tours de propagation à
  attention par rôle d'arête, décodeur et masque de P1 inchangés ; `Voisinage` Python et `VoisinageTakalaya` (`neighbors_packed`, D148 :
  graphes identiques, lectures 80 fois plus rapides, pas plus vite au total) ; `Vecteurs` (cache rembobinable : ne rapporte rien, 97 % des
  nœuds recalculés). **Boucle fermée sans aucun trait : 321 / 367 à 2,18 M** (faute 45 / 82, remplacement 33 / 33, ordre 6 / 15 ; référence à
  traits 320, cible 325 non atteinte de 4) ; 305 et 312 à 0,49 M (10 et 20 époques) ; imitation 99,35 → 99,71 % (référence 99,66).
  **Pas 10,5 ms en numpy (état 3,3, réseau 5,4), 20 ms en torch : cible 6 non tenue.** **Fin de F2, 2 novembre, 01 h 30 → 06 h (Fable ; rapport
  `2026-11-02-plan-fusion-f2-commits.md`)** : démonstrations des commits en graphe (7 928 tâches, 212 368 pas = les typées) ; imitation sur le dev
  de CommitPackFT `g04m` 0,53 M 57,3 % (0,45 M typé 55,0), `g2m` 2,29 M 62,4 % (2,2 M typé 59,9) — le gain est sur la structure, le texte libre
  ne bouge pas. **Vrais commits : 0 pytest / 84, 0 arbre identique / 100 (Cortex) pour les deux tailles ; CommitPackFT ≤ 40 op. : 0 fichier non
  trivial au `g04m`, 4 au `g2m`** (P1 : 1 au 0,45 M typé, 7 au 2,2 M typé ; tous des numéros de version dictés par le message, 8 à 12 pas) ; et
  la conduite est MOINS bonne que le pilote à traits : Cortex faible 62,8 / 66,0 % (`g04m`) et 74,4 / 78,0 %
  (`g2m`) contre 85,5 / 81,1 et 89,0 / 90,6 ; bon endroit 65 / 69 et 64 / 58 % contre 88 / 90 et 94 / 94 ; CommitPackFT ≤ 40 op. `g04m` faible 45,4 /
  50,4 % (81,2 / 80,3) et `g2m` 73,4 / 73,5 % (79,3 / 79,4), bon endroit égal (85,6 / 87,5 et 88,0 / 87,6 contre 87,1 / 88,9 et 90,9 / 89,4),
  fichiers rendus identiques à l'avant 259 / 575 (48 / 131) ; `g2m` : 371 fichiers à la borne de 1 500 pas (typé 62 : une boucle de `lire`) ; refus 259
  et 1 449 sur Cortex (P1 : 1 et 0) ; pas 12,9 à 21 ms (4,9 à 10). **Où ça casse** : des boucles d'actions (`délier` une à une les instructions
  du fichier : 115 fichiers sur 331 ; `créer` le même nœud jusqu'à la borne de 80 pas puis `rembobiner` : 743 des 834 fichiers inchangés de
  CommitPackFT), la valeur recopiée est celle en place (89 fichiers : le trait `valeur_actuelle` manque, le graphe ne compare pas les jetons),
  des actions hors de la sous-tâche offertes par le masque (`délier` hors du sous-arbre de la version : 1 511 refus ; `lier … nom` à `au_plus`).
  Courbe k en boucle fermée (`g04m` 10 époques) : **303 / 305 / 305 / 314 pour k = 1 / 2 / 3 / 5** (ordre 1 → 4-6 / 15, remplacement 26 → 31 / 33 ;
  réseau 3,7 → 8,4 ms) : monte avec k de 11 tâches au plus, sous le `g2m` k = 3 (321 : la largeur compte plus). Pas 5 fait : les 84 tâches du
  train perdues de `code-v2-graphe` refaites (74 275 pas, 0 exception, vocabulaire identique), `g04m` 20 époques réentraîné : imitation 99,82 %
  (99,71 sans elles), **boucle 312 / 367 : 312 ne bouge pas** (faute 40, remplacement 29, ordre 6 — le bruit d'un entraînement). Conclusion : **le calque de travail propagé ne fait pas mieux que les traits sur les vrais
  commits — il fait moins bien en conduite, à issue égale (0) ; ce qui manque est le même qu'à P1 (valeurs neuves hors du message et du
  fichier) plus deux choses que les traits donnaient et que la propagation ne retrouve pas : « cette valeur est déjà là » et « ce nœud est hors
  de ma sous-tâche » — deux jointures que takalaya peut rendre comme arêtes (`search_words` / `form_key` ; sous-arbre de la version).**
- **F3 — erreurs et notes propagées** `✅` fait le 2 novembre (01 h 30 – 08 h 50 ; `docs/rapports-agents/2026-11-02-plan-fusion-f3-erreurs-notes.md`) :
  `poc/pilote/code_graphe_erreurs.py` — chaque fait de P4 (`note`, `erreur_de_test`, `cadre_d_erreur`, `valeur_locale`) est un nœud du calque
  de travail avec une ligne typée (type, sorte de note, rang du cadre, nom, texte = exception / message / obtenu-attendu / valeur en jetons) et
  des arêtes nommées (`cible`, `site`, `cadre#k`, `locale#k` ; but → `note#k`, `erreur#k`), même hors de la fenêtre ; action `noter` écrite par
  le pilote (sorte, cible pointée, paires clé = valeur pointée ou constante) ; jeu v3 côté pilote (2 042 réparations refaites depuis le jsonl).
  Démonstrations 120 801 pas (2 297 exclus) ; imitation g04m 96,9 %, g2m 97,5 %. **Boucle fermée : faute 44 / 82 au g2m (F2 : 45 ; cible 60
  non atteinte — la trace d'une faute fabriquée s'arrête au `assert` du test), les 367 → 314 (ordre 0 / 15 : la forme de la réparation
  recouvre celle de l'ordre, 1 726 tâches contre 27), réparation dev + test 154 / 673 (22,9 % ; solveur 99,3 % ; argument supprimé 18,7 %,
  constante 0) ; 93 % des échecs = un seul essai.** Ablation (mêmes lignes, aucune arête vers un fait) : 42 / 82 et 143 / 673, mais 43 « rendues
  fait » à tort contre 16 : les arêtes portent « ce cadre a encore une erreur », pas la valeur à écrire. Coût du pas 8,9 ms médiane sur une
  réparation (F2 10,5). Reste : la politique d'essai (K essais de P4), la valeur (arête « même nom / même valeur » par takalaya), le poids des
  familles, les démonstrations à notes refaites avec le constructeur corrigé.
- **F4 — le choix de la copie appris** `✅` fait le 2 novembre 2026 (Fable, 01 h 25 → 03 h 30 ; `docs/rapports-agents/2026-11-02-plan-fusion-f4-copie-trous.md` ;
  `poc/pilote/code_trous.py`, `code_trous_reseau.py`, `code_trous_mesurer.py`, 4 tests). Un trou de P3 = trois pas du pilote à graphe : le squelette
  (types, attributs, enfants sous le masque du schéma), les feuilles visibles (pointer une définition, un littéral, ou ⟨ailleurs⟩), la copie (les
  sous-arbres de même forme ancrés sur les feuilles connues — `Corpus.egalites`, fichier / dépôt / corpus, ≤ 24 par trou — et les membres de
  module, reliés au squelette par `copie:<provenance>` et `même_place` ; pointer une feuille ou ⟨texte⟩). 100 000 trous de train → 239 736 pas
  (8 ms par trou) ; g04m 0,41 M et g2m 1,95 M, 8 époques (38 et 45 min). **Chiffres (dev 4 466 / test 4 988) : plafond des candidats 79,0 / 77,4 %
  (borne P3 94,9 / 95,1 ; la règle « premier candidat » 74,6 / 70,8 : la marge laissée au choix appris est de 4 à 7 points, l'écart à la borne est
  dans l'ensemble des candidats) ; g2m en boucle fermée, squelette juste 43,4 / 40,5 %, arbre identique 24,2 / 20,4 %, sans lettre libre 25,5 /
  21,4 (sans copie 24,8 / 20,0 ; règle 25,7 / 21,2) ; au squelette du corrigé : sans lettre libre 38,3 / 32,4 (sans copie 35,7 / 28,8 ; règle
  39,2 / 33,8) ; feuilles de copie justes (squelette du corrigé) : modèle 24,0 %, règle 32,3 %, sans copie 14,4 %, plafond 69,5.** Lecture : la copie
  dans le calque apporte +2,6 à +3,6 points de trous et +10 points de feuilles de copie, mais **le choix appris ne bat pas la règle du premier
  candidat** ; le maillon faible est le pointage des feuilles visibles (portée : 62,6 % justes pour un plafond de 97 %) et le squelette (43 %) —
  deviner un code retiré est sous-déterminé. Écart train / dev : g2m +2,8 points de décisions (+5,5 de pas), g04m +0,8 : pas de mémorisation.
  Coût : 134 ms par trou en boucle fermée (g2m, processeur ; squelette 43, feuilles 22) ; calque 320 nœuds / 355 arêtes en médiane.
  **Non fait** : 500 000 trous (le choix appris ne dépasse pas les témoins : condition du plan non remplie), l'édition de littéral, le classement
  des candidats non ancrés par fréquence, les méthodes des types natifs.
- **F2 corrections — la boucle de contrôle du pilote à graphe** `✅` fait le 2 novembre 2026 (Fable, 08 h 55 → 14 h 45 ;
  `docs/rapports-agents/2026-11-02-plan-fusion-f2-corrections.md`). Cinq corrections, chacune derrière un trait de l'état (F2 / F3 / F4 inchangés) :
  (1) trait `controle` — `D_ECRIT` sur la ligne de tout nœud écrit par la version, l'historique du cadre sur la ligne d'état (dernière sorte, série
  d'affilée, total : après quatre `délier` l'état F2 était un point fixe), arêtes `écrit` et `vu` ; (2) trait `valeur_actuelle` réparé (il ne marquait
  jamais un littéral entier : `valeur_en_texte("3")` = `"3"`) ; (3) masque : sources dans le sous-arbre où la version est posée, rôles à `au_plus`
  retirés de `lier` ; (4) trait `noms` — arêtes `même_nom` (takalaya D151 `name_keys` ou le nom / texte court) et `message` vers tout le calque ;
  (5) `code_entrainer` sans `--familles` = toutes (aucune mesure antérieure faussée). Mesuré round par round (§0 du rapport) : masque seul →
  refusées 259 → 3, rien d'autre ; `controle` (`g04m`) → Cortex `délier` 40 990 → 2 783, `créer` 11 012 → 2 035, rendus identiques 96 → 15, pas par
  fichier 87 → 22, faible 64 / 66 → 83 / 79 %, bon endroit 67 / 70 → 80 / 84 % ; + `valeur_actuelle` → fichiers identiques par une valeur recopiée
  15 → 9, à 1 500 pas 54 → 35 ; + `noms` → **367 : `g2m` 326 / 367 (cible 325 atteinte ; F2 321, traits 320), ordre 2 → 10 / 15** ; le mot-clé
  `version=` lu par le `g04m` ; CommitPackFT ≤ 40 op. `g2m` **5 non triviaux** (F2 4, typé 2,2 M 7), bonne fonction `g04m` 76 / 79 % (typé 69 / 70) ;
  **Cortex : pytest 0 / 84 et arbre identique 0 / 100 pour tous** ; `g2m` c3 sur Cortex : refusées 1 449 → 0, `délier` 23 140 → 674, pas 171 → 16,
  faible 75 / 79 → 84 / 86 %, mais bon endroit 64 / 59 → 38 / 45 % (il ouvre une fonction que le message ne nomme pas). Prix : les fichiers qui ne
  compilent plus montent (17 → 61 sur Cortex `g04m`). Ce qui reste : les valeurs neuves hors message / fichier, la copie sans changement, le choix
  du nœud au `copier` et de la portée. Coût du pas inchangé (D150 non branché).
- **F5 — vecteurs de base appris puis gelés** `🔸` : entraînement sur le million de trous, écriture dans les bases, mesure sur les
  100 commits de Cortex et CommitPackFT ; écart train / dev.
- **F6 — le nombre de tours** `🔸` : courbe réussite / tours sur les familles longues.

# 5. Ce qu'il faut à takalaya (décidé : D147 à D149, faits le 1ᵉʳ novembre)

Un attribut binaire par nœud (vecteur), lu et écrit par lots, versionnable → D147 `✅` ; `neighbors(ids, familles, limite)` par lots sur
`Takalaya`, `Archive`, `Archives` → D148 `✅` ; versions sur une archive mmap (copie sur écriture des tables touchées) → D149 `✅`
(sous-ensemble ; la consolidation passe par l'export des opérations) ; `visible_names` avec exclusion d'un sous-arbre (P3) → D146 `✅`.
D137–D141 (lectures de calque sur `Archives`, index des formes, `search_words`, `parts_ordered`, `in_calque`) sont faits le 1ᵉʳ novembre.
État et chiffres : `docs/rapports-agents/2026-11-01-plan-fusion-f1-takalaya.md`.

**Les lectures demandées par F2 et F4 (D150 à D154, faites le 2 novembre 2026 au matin ; `2026-11-02-takalaya-lectures-calque.md`) :**
- D150 `node_lines(ids, structure_roles, attribute_roles, name_roles, depth_type)` → trois `bytes` pour numpy (N × 14 : type, drapeaux, parent de
  structure, rôle général, rang, profondeur depuis un type, calque, parties, degré entrant, nœud du nom, étendue ; les attributs ; les offsets) +
  `names(ids)` : ce que `code_graphe.py` relisait par 6 à 12 appels par nœud ; 2 000 nœuds en 1,15 ms (dist) à 1,67 ms (release, machine
  chargée) — cible < 1 ms non tenue `🔸`.
- D151 `name_keys`, `same_name_edges(A, B)` (500 × 500 en 0,27 ms), `nodes_with_name(texte, within)` : l'arête « même nom / même texte » (la
  clé = l'empreinte du texte, la même d'une base à l'autre) `✅`.
- D152 `neighbors(…, within=calque)` : seules les arêtes dont l'autre bout est dans le sous-arbre (étendues en raccourci) `✅`.
- D153 `neighbors(…, incoming_limit=k)` + `incoming_counts(ids)` : les k premières entrantes d'un natif à 10 540 entrantes en 1,3 µs, le compte
  total à côté `✅`.
- D154 `form_place_values(index, clé, place, rôles_fixés, k, échantillon)` : la feuille la plus fréquente à une place d'une forme (2 000 composés
  lus en 0,83 ms) `✅`.
Le module dist n'est pas installé dans le `.venv` (rapport §4) ; le format `.rkyv` ne change pas ; le branchement de `code_graphe.py` et
`code_trous.py` reste à faire (rapport §3).

**Les lectures demandées par F3, F2-corrections et P4 (D155 à D159, faites le 2 novembre 2026 à midi ; `2026-11-02-takalaya-lectures-reflexion.md`) :**
- D155 `version_neighbors` / `version_node_lines` / `version_names` / `version_incoming_counts` sur la base CHARGÉE (et `version=` sur `names`,
  `name_keys`, `nodes_with_name`, `incoming_counts`, `short_texts`) : les faits de P4 (ids ≥ 2³¹) vus comme arêtes ; le pli lit la base sans copie pour
  un nœud non touché ; un pas de réparation (64 nœuds, 2 420 arêtes, 10 faits, `code-cortex` chargée) en **346 µs pour quatre appels** `✅`.
- D156 les noms vus par une version dans toutes les lectures (`version_name_keys`, `version_nodes_with_name`) et `name_key_of_text(texte)` : un
  nœud neuf, le texte d'une note et un nœud de la base de même nom ont la même clé `✅`.
- D157 `node_lines(…, incoming_roles=[appelle])` → quatrième `bytes` N × K (le nombre d'appelants), `short_texts(ids, width=60)` (la règle de
  `env.court`, 1 µs par texte), drapeaux 64 neuf / 128 remplacé / 256 écrit par la version ; la correspondance avec `ligne_de_noeud` colonne par
  colonne au rapport §1 `✅`.
- D158 `fork_version(v)` : une version sur la tête d'une autre, par copie (étapes gelées partagées : 3 µs après `commit_version`) ; la version liée
  estimée à deux jours, non codée `🔸`.
- D159 `version_parts_alive` / `version_dead_parts` : une partie de fait suit la vie de sa cible (la plage d'ids dit sa version) ; un fait peut viser
  un nœud né dans une autre version ouverte `✅`.
Le point 4 (`in_calque_many` absent du dist) : faux — le dist l'a ; c'est le module gelé `takalaya-b25387d` de la réflexion qui ne l'a pas. Module dist
reconstruit, NON installé (rapport §5).

**Le branchement côté Cortex (2 novembre 2026, après-midi ; `2026-11-02-plan-fusion-branchement-d155.md`) :**
- Pas 1, D150 + D157 : `LecteurTakalaya` (`poc/pilote/code_graphe.py`) lit par lots `neighbors_packed` + `node_lines` + `names` + `short_texts`
  sur la `Takalaya` chargée quand son module les a, sinon sur l'archive mmap ; `VoisinageTakalaya` et `EtatGraphe._lire` / `profondeur` dessus ;
  voisinage takalaya par défaut quand la base chargée a les lectures. Lignes et arêtes identiques au voisinage Python : **270 / 270 états** du jeu v2
  (deux voies), **162 / 162** états de réparation du jeu v3 une fois corrigé le Journal (un fait identique rangé deux fois). Coût de l'état : médiane
  1,90 → 2,04 ms (pas chaud +7 %), moyenne 4,26 → 3,66 ms, p90 12,0 → 9,2 ms ; le réseau (6 ms) reste le premier coût du pas `✅`.
- Pas 2, D155 : les faits de P4 par `version_neighbors_packed` (deux lectures par pas pour tous les faits nouveaux), parties et valeurs égales à
  `parties_visibles` / `Journal.valeur` ; le module courant à la place du gelé par `CORTEX_TAKALAYA_REFLEXION` (`reflexion/module.py`,
  `code_gel.module_de_la_reflexion`, `code_demonstrations.preparer`) `✅`.
- Pas 3, D151 + D156 : `memes_noms` par `name_keys(…, version=)` + `name_key_of_text` — une partition pour la base, les neufs et les faits, celle de
  `cle_de_nom` ; sans la base chargée, la partition Python `✅`.
- Pas 4, D158 + D159 : `branche()` par `fork_version` (étapes et table des `$k` copiées ; `essais` accepte une tâche qui a déjà écrit) ; `faits_morts`
  par `version_dead_parts` à chaque retour arrière, `parties_visibles` et le voisinage du pilote les retirent `✅`.
- Pas 5 (`code_trous._lire` sur `incoming_limit`, `form_place_values`) : non fait `🔸`. **Les 367 du jeu v2** (modèle du round 2) : témoin 317,
  branchement **317, même issue sur 367 / 367 tâches et mêmes actions sur les 29 539 pas** ; état médian 4,20 → 3,81 ms (rapport §3).
