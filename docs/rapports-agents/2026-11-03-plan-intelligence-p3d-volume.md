# P3-d de PLAN-INTELLIGENCE — pousser la courbe du volume : époques, 2 puis 3 millions de trous, transfert aux commits (3 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé le 3 novembre 2026 à 08 h 40. Périmètre : `poc/trous/generer.py` (deux options : `--rang-min`, `--train-seulement` ; sans elles,
le comportement de P3 est inchangé), `poc/pilote/code_trous_volume.py` (neuf : les démonstrations du supplément), `poc/pilote/code_trous_reseau.py`
(deux options : `--sauver-chaque-epoque`, plusieurs préfixes dans `--train`) ; test `poc/tests/test_trous_p3d.py`. Rien dans `takalaya/`,
`poc/reflexion/`, `poc/code_sachable/`, `poc/pilote/code_essais*.py`. Données : `poc/data/trous/rangs-8-plus/` (le supplément de trous, le jeu de P3
intact), `poc/data/jeux/pilote/trous-p3d/` (démonstrations) ; modèles `poc/data/modeles/pilote-trous-p3d-*.pt` ; mesures `poc/data/mesures/pilote.trous-p3d-*`.

## 0. De quoi on parle

**Un trou** (P3, `poc/trous/`) : une fonction du corpus dont on a retiré un sous-arbre de 1 à 12 nœuds ; le pilote doit le recréer. Exemple réel du
dev (scikit-learn, `feature_extraction/image.py`, `extract_patches_2d`) : dans `i_s = rng.randint(⟨TROU⟩, size=n_patches)`, le texte retiré est
`i_h - p_h + 1`. **Le pilote de trous** (`code_trous_formes.py`, P3-b) le fait en trois pas : (1) le **squelette** (l'arbre sans ses textes : ici une
soustraction suivie d'une addition, deux noms et un nombre), en pointant une **forme** déjà écrite de même squelette (`i_w - p_w + 1` deux lignes plus
bas) ou en le construisant décision par décision ; (2) les **feuilles** (les textes `i_h`, `p_h`, `1`), pointées parmi les noms visibles ; (3) les
feuilles restantes copiées d'un sous-arbre de même forme.

**Arbre identique** : le squelette ET chaque feuille sont ceux du corrigé ; c'est la mesure principale, sur les 4 466 trous du dev et les 4 988 du
test de P3 (fichiers jamais vus à l'entraînement).

**Le rang d'un trou** : sa place parmi les trous tirés dans la même fonction. Le tirage de P3 range les sortes de trou d'une fonction (appel,
condition, argument…) par un hachage, puis fait des tours : au tour 1 chaque sorte donne son premier candidat, au tour 2 son deuxième, etc. Le jeu de
P3 s'arrête au rang 7 ; le dev et le test ne prennent que les rangs 1 à 3.

**Où en était P3-c** : le `g2m` scindé (1,97 M de paramètres) entraîné 2 époques sur 1 000 000 de trous (les 435 246 de rang ≤ 3, puis 564 754 de
rang 4 à 7) fait **32,3 % d'arbres identiques au dev, 27,3 % au test** (300 000 trous : 27,9 / 23,5 ; 535 000 : 29,2 / 24,7). Les décisions
justes sont les mêmes au train et au dev (87,4 contre 87,8 %) : le réseau n'apprend pas par cœur ; la deuxième époque montait encore de 3 points.

## 1. Plus de trous : le supplément des rangs 8 à 30

### 1.1 Ce qui est construit, sur un cas

Le tirage de P3 range les candidats d'une fonction sorte par sorte, puis prend au tour 1 le premier candidat de chaque sorte, au tour 2 le
deuxième, etc. ; il ne dépend pas du nombre de trous tirés. Exemple : une fonction qui a 2 `return`, 4 appels et 30 noms donne aux rangs 1 à 3 un
retour, un appel et une expression ; aux rangs 8 et suivants, il ne lui reste presque que des noms. **Le supplément** prend les trous de rang 8 à 30
de ces mêmes fonctions, avec le même code du générateur :
`trous.generer --k 30 --rang-min 7 --train-seulement --sortie data/trous/rangs-8-plus`. Il ne décrit que les rangs > 7 et ne lit que les fichiers
du côté train. Le jeu de P3 (`poc/data/jeux/trous/`) n'est pas touché, et le générateur refuse d'y écrire un supplément.

### 1.2 Les chiffres

- **2 612 845 trous**, tous du côté train, en 634 s à 4 ouvriers (466 Mo) ; contrôle octet pour octet contre les bases : 10 000 / 10 000.
- **Aucune fuite**, vérifié par `test_trous_p3d.py` sur le supplément écrit :
  - tout fichier est autorisé et du côté train : ni talon, ni CommitPackFT de dev ou de test, ni Cortex ;
  - aucun fichier n'a le texte d'un fichier de dev ou de test de P3 ;
  - aucune fonction n'a le texte d'une fonction de dev ou de test ;
  - les fonctions sont toutes des fonctions du train de P3 ;
  - sur `json/decoder.py`, les rangs 8+ écrits sont exactement ceux du tirage complet, et deux exécutions donnent les mêmes octets.
- **La limite : la répartition des sortes.** Supplément contre jeu de P3 :
  - expression 53,5 % contre 24,2 ;
  - retour 1,4 % contre 9,9 ;
  - condition 4,9 % contre 12,0 ;
  - taille moyenne 2,65 nœuds contre 3,55.

  L'ordre du tirage de P3-d (`code_trous_volume.tirage_supplement`) range les trous par rang croissant dans chaque sorte, et entrelace les sortes
  au prorata du jeu de P3. Les 100 000 premiers ont ainsi la répartition du train de P3 (à 0,1 point près). Mais les retours s'épuisent à la
  tranche 3, et le second million supplémentaire n'aurait plus eu ni condition, ni retour, ni boucle.
- Les autres sources possibles ne sont pas faites :
  - les paquets téléchargés et non ingérés (transformers, sympy, keras, theano, twilio : 2,6 M lignes). Une nouvelle base `code-tiers-5` changerait
    le numéro de base de CommitPackFT dans les ids globaux `base << 40 | id` de tous les trous déjà écrits ;
  - les fonctions de moins de 3 instructions : le dev et le test n'en ont pas.

### 1.3 Les démonstrations

Le format compact de P3-b, puis la variante scindée, pour le premier million supplémentaire : tranches 0 à 9, **999 827 trous**, 2 404 381 pas
compacts, 13 Go dans `poc/data/jeux/pilote/trous-p3d/`. Le dossier contient aussi des liens vers le million de P3-c, le dev et le test de P3-b, et
le vocabulaire de P3-c. Durée : 30 à 55 min par tranche à 4 ouvriers, selon la charge de la machine. Les tranches 10 à 19 ne sont pas faites
(décision du coordinateur, §2.3).

## 2. La courbe : époques et volume

### 2.1 Ce qu'on compare

Tous les modèles ont le même réseau (`g2m` scindé, 1,97 M de paramètres), le même juge (boucle fermée de `code_trous_traits mesurer`, sans
traits), et les mêmes 4 466 trous du dev et 4 988 du test. Les mesures suivent toutes le même ordre ; « pas » = une suite de décisions du pilote
sur un calque (3,4 par trou en moyenne) :
- **arbre identique** : le squelette et toutes les feuilles sont ceux du corrigé ;
- **squelette juste** ;
- **forme juste pointée** : la part des trous où le pilote pointe la forme juste quand elle est parmi les ≤ 28 proposées ;
- **oracle** : l'arbre identique quand le squelette du corrigé est posé (les feuilles seules sont jouées) ;
- **feuilles par origine à l'oracle** : la part des feuilles au bon texte selon d'où vient leur valeur. Exemple : une feuille « portée » est un nom
  défini et visible au trou, comme `geohash` dans `geohash is not DEFAULT`.

### 2.2 Les chiffres

| trous d'entraînement × époques | pas vus | imitation : pas justes au dev | **arbre identique dev / test** | squelette dev / test | forme juste pointée dev / test | oracle dev / test |
|---|---|---|---|---|---|---|
| 1 M × 2 (P3-c) | 6,8 M | 59,8 % | 32,3 / 27,3 | 53,5 / 50,8 | 61,7 / 58,8 | 43,6 / 38,5 |
| 1 M × 4, époque 3 | 10,2 M | 60,5 | 33,2 / 27,5 | 54,1 / 51,6 | 61,4 / 59,5 | 45,2 / 39,9 |
| 1 M × 4 | 13,6 M | 61,4 | 33,6 / 28,7 | 54,9 / 52,4 | 62,6 / 60,8 | 46,2 / 40,6 |
| 2 M × 2 | 13,6 M | 61,7 | 33,5 / 28,5 | 55,2 / 52,5 | 62,9 / 61,0 | 46,3 / 40,7 |
| **2 M × 4** | 27,2 M | **64,2** | **35,7 / 31,3** | **57,2 / 54,9** | **65,9 / 63,5** | **48,3 / 43,1** |

Les autres mesures, au dev :
- **Feuilles justes par origine à l'oracle** (1 M × 2 → 1 M × 4 → 2 M × 4) : portée 71,9 → 73,6 → 75,6 % ; copie 35,5 → 38,7 → 40,6 ; import 33,9 →
  36,9 → 38,7 ; littéral égal 20,0 → 21,2 → 24,8 ; nom nouveau 55,9 → 59,3 → 57,6 (59 feuilles).
- **Par taille de trou**, squelette juste (1 M × 2 → 2 M × 4) : 1–3 nœuds 72,4 → 75,3 ; 4–6 nœuds 36,3 → 42,0 ; 7–12 nœuds 11,2 → 14,0. Arbre
  identique : 49,7 → 53,1 ; 11,9 → 16,0 ; 2,5 → 4,0.
- **La règle « premier candidat »** (prendre au pas 3 la feuille du premier candidat de copie) : 36,3 / 30,2. Le choix appris passe devant au test
  (31,3), reste derrière au dev (35,7).
- **Écart train / dev des décisions justes** (dernière époque) :
  - 1 M × 4 : 89,1 contre 88,5 % — le premier écart en faveur du train, signe que le million commence à être appris par cœur ;
  - 2 M × 4 : 89,6 contre 89,4.
- **Reproductibilité** : la passe finale a remesuré le 1 M × 4 en témoin ; elle donne les mêmes chiffres que la mesure de 14 h 25, au dixième près
  partout (la boucle fermée est déterministe).

### 2.3 Ce que ça dit

1. **Les époques paient** : à 1 M, passer de 2 à 4 époques donne +1,3 / +1,4 point d'arbre identique.
2. **À calcul égal (13,6 M de pas), 2 M × 2 = 1 M × 4** (33,5 / 28,5 contre 33,6 / 28,7). Au premier ordre, le premier million supplémentaire
   (rangs 8+ des mêmes fonctions) vaut deux passes de plus sur le premier million. Sur ce constat, le coordinateur a arrêté le volume à 2 M
   (pas de tranches vers 3 M).
3. **À calcul doublé, 2 M × 4 gagne encore +2,1 / +2,6 points** sur 1 M × 4 : 35,7 / 31,3. C'est le meilleur modèle de P3. Deux limites :
   - 1 M × 8 n'a pas été entraîné : la comparaison stricte de la diversité à calcul égal reste ouverte ;
   - mais le million commence à être appris par cœur à 4 époques (écart train / dev de 0,5 point), le 2 M pas encore (0,2). Le supplément sert
     donc au moins à repousser l'apprentissage par cœur.
4. **La courbe ne plafonne pas** : de 6,8 M à 27,2 M de pas vus, l'arbre identique au dev monte de 32,3 à 35,7, soit environ +1,7 point par
   doublement du calcul. Le gain se répartit sur toutes les tailles de trou, et un peu plus sur les trous de 4 à 6 nœuds (squelette +5,7).

## 3. Le transfert aux vrais commits

**Le protocole** est celui de P3-c §1.2. Le bon endroit est donné : le sous-arbre qui porte une valeur neuve du commit devient un trou dans le
fichier d'avant. **Une valeur neuve** est un texte écrit par le commit sur un nœud créé ou renommé. Une valeur est « produite » quand le squelette
du trou est juste et que sa feuille a le bon texte. **M2 et M4** sont les règles du message de P3-c :
- M2 : une feuille laissée vide reçoit un mot du message du commit ;
- M4 : un nom renommé dans le message prend son nouveau nom.

Les jeux de commits :
- Cortex : 331 fichiers Python, 3 331 trous, 6 941 valeurs neuves en trou ;
- CommitPackFT ≤ 40 opérations : 1 509 trous, 2 651 valeurs.

| modèle | Cortex : valeurs produites, seul → + M2 / M4 | Cortex : trous entièrement produits | CommitPackFT : valeurs produites | CommitPackFT : trous entièrement produits |
|---|---|---|---|---|
| 1 M × 2 (P3-c) | 167 → 172 | 79 → 84 | 55 → 86 | 27 → 56 |
| 1 M × 4 (témoin) | 160 → 165 | 73 → 78 | 69 → 107 | 32 → 65 |
| **2 M × 4** | **179 → 185** | **82 → 88** | 73 → **107** | 34 → 64 |

Par sorte de valeur (2 M × 4, pilote seul) :
- Cortex : références 130, constantes 19 (`None`, `True`), nombres 11, définitions 8 ;
- CommitPackFT : références 43, attributs 8, constantes 8.

**Lecture.** Le meilleur modèle de trous gagne +13 valeurs et +4 trous entièrement produits sur Cortex par rapport à P3-c. Sur CommitPackFT,
l'apport des époques (55 → 69 valeurs) est là, mais le volume n'ajoute rien de plus avec les règles du message : 107 = 107. Le transfert reste
petit (185 / 6 941 = 2,7 % des valeurs neuves de Cortex en trou). Le gain sur les trous du corpus (+3,4 points) se retrouve à peine sur les
commits. Raison : les valeurs neuves des commits sont surtout des chaînes et des noms neufs, que le pilote ne sait pas écrire (P3-b §4, P3-c §1.3).

## 4. Non fait, et pourquoi

1. **Les tranches 10 à 19, vers 3 M**, sont arrêtées (décision du coordinateur, 4 novembre 00 h 15) : le gain de 1 M à 2 M vient du calcul, et ces
   tranches n'ont plus que les sortes courantes. La tranche 10 était lancée, rien n'en était écrit.
2. **1 M × 8 époques**, le témoin strict de la diversité à calcul égal avec 2 M × 4 : non entraîné (~9 h de carte).
3. **D'autres fichiers que ceux des bases de P2** : ni nouvelle base (risque sur les ids globaux, §1.2), ni fonctions de moins de 3 instructions.

## 5. Fichiers, commandes

- Le supplément : `cd poc && ./lancer.sh ../.venv/bin/python -m trous.generer --ouvriers 4 --k 30 --rang-min 7 --train-seulement --sortie
  data/trous/rangs-8-plus` (634 s) ; le contrôle : `… --sortie data/trous/rangs-8-plus --verifier 10000`.
- Les démonstrations :
  - `… -m pilote.code_trous_volume demonstrations --tranche N --ouvriers 4`, par tâches de 5 000 trous, ouvriers bornés à 6 Go par
    `RLIMIT_DATA`, reprise possible ;
  - `… scinder --tranches N` (un seul processus) ;
  - `… dossier` (les liens) ; `… tirage` (les rangs et les sortes par tranche).
- L'entraînement : `… -m pilote.code_trous_reseau --taille g2m --train 'train-[a-l]s,train-p0[0-9]s' --epoques 4 --dossier
  data/jeux/pilote/trous-p3d --dev devs --nom pilote-trous-p3d-g2m-2m-4e --sauver-chaque-epoque` (31 811 s).
- Les mesures :
  - `… -m pilote.code_trous_traits mesurer --modele … --cote dev|test --ouvriers 4 --sans-traits --nom pilote.trous-p3d-…` ;
  - `… -m pilote.code_trous_message --source cortex|commitpackft --split dev,test --ouvriers 4 --modele … --nom pilote.trous-p3d-message.…`.
- Les modèles (`poc/data/modeles/`) :
  - `pilote-trous-p3d-g2m-2m-4e.pt` (le meilleur, et `-e1` à `-e4`) ;
  - `pilote-trous-p3d-g2m-2m-e2.pt` (2 M × 2) ;
  - `pilote-trous-p3d-g2m-1m-4e-e3.pt`, `-e4.pt` (1 M × 4).
- Les mesures : `poc/data/mesures/pilote.trous-p3d-*`.

## Journal

- 08 h 40 — lecture ; liens `poc/data`, `takalaya`, `.venv` posés dans l'arbre de travail.
- 08 h 50 — étape 1 lancée : le million, 4 époques, un modèle écrit à la fin de chaque époque (`pilote-trous-p3d-g2m-1m-4e-e<k>.pt`).
- 08 h 55 — le générateur étendu (`--rang-min 7 --train-seulement`) ; essai sur 240 fichiers : 64 252 trous de rang 8 à 255 en 22 s pour
  1 364 fonctions (47 par fonction ; rangs 8–12 : 6 562, 13–20 : 8 977, 21–30 : 8 687) ; génération complète des rangs 8 à 30 lancée.
- 09 h 05 — supplément écrit (`poc/data/trous/rangs-8-plus/`) : **2 612 845 trous de rang 8 à 30**, tous côté train, en 634 s à 4 ouvriers
  (4 124 trous/s, 466 Mo, 1,1 Go par ouvrier au plus) ; contrôle octet pour octet contre les bases 10 000 / 10 000. Mais la répartition des
  sortes n'est plus celle du jeu de P3 : expression 53,5 % (P3 : 24,2), argument 17,6, appel 13,7, affectation 8,9, condition 4,9, retour 1,4
  (P3 : 9,9), boucle 0,03 ; taille moyenne 2,65 nœuds (P3 : 3,55). Raison : une fonction n'a qu'un ou deux `return`, mais des dizaines de noms ;
  aux rangs 8+, les sortes rares sont épuisées. Le tirage de P3-d entrelace donc les sortes au prorata du jeu de P3 (§1) : le premier million
  supplémentaire (tranches 0 à 9) a presque la répartition du dev (retours épuisés à la tranche 3, 7,3 % ; 0 ensuite) ; le second (tranches 10 à
  19) n'a plus ni condition, ni retour, ni boucle, et plus d'affectation après la tranche 12 — à lire comme une limite du supplément.
- 09 h 00 — démonstrations du premier million supplémentaire lancées (tranches 0 à 9, 3 ouvriers, puis scission tranche par tranche).
- 09 h 34 – 11 h 34 — tranches 0 à 4 écrites (≈ 30 min la tranche ; 99 982 trous sur 100 000 pour la tranche 0, 18 exclus : une décision
  sans candidat juste) et scindées (0 à 3).
- 11 h 37 — **incident de mémoire, signalé par le coordinateur** : la scission de la tranche 4 (4 ouvriers) prenait 8 à 11 Go par ouvrier ;
  la machine était à 7 Go disponibles et 30 Go de swap. Arrêtée par les pids. Cause : `code_trous_formes.scinder`, repris tel quel, charge
  un fichier de démonstrations de 25 000 trous (2,1 Go décompressés : lignes 988 Mo, arêtes 790 Mo) et garde toute la sortie (chaque pas 1
  dupliqué) avant de la concaténer. Corrigé dans `code_trous_volume` : (1) la scission écrit la sortie par morceaux de 5 000 trous
  (`scinder_en_flux`, fichiers `train-pNNs-k-j.npz`) — mémoire anonyme au pic 4,9 Go au lieu de 8 à 11, 105 s le fichier, mêmes pas
  (85 263) ; (2) les démonstrations sont faites par tâches de 5 000 trous, un processus neuf par tâche ; (3) chaque ouvrier est borné par
  `RLIMIT_DATA` à 6 Go (pas `RLIMIT_AS`, qui compte aussi les 7,9 Go d'adresses des bases takalaya ouvertes en mmap) ; (4) 2 ouvriers au
  plus ; (5) attente de 16 Go disponibles avant chaque lancement. Les sorties partielles de la tranche 4 sont gardées en `.partiel` (non
  lues : elles ne finissent pas par `.npz`).
- 11 h 50 — tranches 5 à 9 relancées à 2 ouvriers.
- 12 h 20 — mesuré sur la tranche 5 : un ouvrier de démonstrations prend 1,8 Go de mémoire anonyme (son RSS de 7,4 Go est à 5,8 Go fait des
  pages des bases takalaya en mmap, partagées) ; à 2 ouvriers, 100 min par tranche. **Accord du coordinateur** : 4 ouvriers pour les
  démonstrations (2 si moins de 22 Go disponibles au lancement), chaque tâche de 5 000 trous attend 16 Go disponibles, la scission à un seul
  processus ; mesurer le point à 2 M avant toute tranche vers 3 M, et arrêter le volume si 1 M → 2 M gagne moins de 1 point d'arbre identique
  au dev.
- 13 h 05 — époque 3 du million (sur 4, le taux d'apprentissage n'est pas encore descendu à zéro) : imitation, pas justes au dev 60,5 %
  (P3-c, 2 époques : 59,8) ; boucle fermée **33,2 / 27,5 %** d'arbres identiques (P3-c : 32,3 / 27,3), squelette 54,1 / 51,6.
- 14 h 25 — époque 4 du million (fin du calendrier : 18 756 s en tout) : imitation, pas justes au dev 61,4 % ; décisions justes train 89,1 %
  contre dev 88,5 % (un premier écart, 0,5 point, dans l'autre sens que P3-c) ; boucle fermée **33,6 / 28,7 %** d'arbres identiques
  (2 époques : 32,3 / 27,3), squelette 54,9 / 52,4, forme juste pointée quand elle est proposée 62,6 / 60,8 %.
- 15 h 10 — transfert aux commits avec le million à 4 époques (le bon endroit donné, protocole de P3-c, pilote seul puis + M2 + M4) :
  CommitPackFT ≤ 40 opérations **69 → 107 valeurs neuves produites / 2 651** (P3-c, 2 époques : 55 → 86), trous entièrement produits 32 → 65
  (27 → 56) ; Cortex **160 → 165 / 6 941** (P3-c : 167 → 172), trous entièrement produits 73 → 78 (79 → 84). Les époques aident CommitPackFT
  (+21 valeurs, surtout des constantes `None` / `True` : 2 → 10, et des nombres), pas Cortex (−7, des références : 131 → 121).
- 15 h 20 — mémoire disponible tombée à 3 Go (swap 27 Go) par un processus d'un autre chantier (`code_sachable.effets`, 36,5 Go de RSS) ;
  mes 4 ouvriers (0,8 à 0,9 Go anonymes chacun) arrêtés par leurs pids, coordinateur prévenu. Pour ne pas perdre le travail fait, la
  reprise est devenue possible : chaque tâche de 5 000 trous écrit sous un nom provisoire puis renomme ; une tranche relancée saute les tâches
  déjà écrites (8 sur 20 pour la tranche 7) ; la scission renomme ses morceaux ensemble à la fin. 15 h 30 : la mémoire est revenue à 41 Go,
  tranches 7 à 9 relancées.
- 18 h 20 — premier million supplémentaire écrit et scindé (tranches 0 à 9 : 999 827 trous, 2 404 381 pas compacts ; 13 Go sur le disque, plus les
  liens vers P3-c) ; 18 h 21 — `g2m` scindé lancé sur **2 M de trous** (le million de P3-c + les tranches 0 à 9), 2 époques, 6 797 119 pas
  d'entraînement par époque (1 M : 3 392 911), modèle à chaque époque (`pilote-trous-p3d-g2m-2m-e<k>.pt`).
- 00 h 05 (4 novembre) — **le point à 2 M** (`g2m` scindé, 2 époques, 19 965 s ; imitation, pas justes au dev 61,7 %) : boucle fermée
  **33,5 / 28,5 %** d'arbres identiques au dev / test (1 M, 2 époques : 32,3 / 27,3 → **+1,2 / +1,2 point**) ; squelette 55,2 / 52,5 ; forme juste
  pointée quand elle est proposée 62,9 / 61,0 %. Le seuil du coordinateur (+1 point au dev) est passé. **Mais à nombre de pas égal, le million
  à 4 époques fait la même chose** (6,8 M de pas par époque × 2 contre 3,4 M × 4 : 33,6 / 28,7) : le premier million supplémentaire (rangs 8+
  des mêmes fonctions) apprend au réseau ce que deux passes de plus sur le premier million lui apprennent. Le gain vient du calcul, pas de la
  diversité des trous.
- 00 h 15 — **décision du coordinateur : le volume s'arrête à 2 M.** Le gain de 1 M à 2 M vient du calcul (2 M × 2 époques = 1 M × 4 époques), et
  les tranches 10 à 19 n'ont plus que les sortes de trous courantes. La tranche 10, lancée à 00 h 04, est arrêtée par ses pids : aucun de ses
  fichiers n'avait été écrit. Le transfert aux commits avec le 2 M × 2 époques, lancé en même temps, est arrêté aussi. Sont gardés :
  - le supplément entier, `poc/data/trous/rangs-8-plus/` (2 612 845 trous) ;
  - les démonstrations des tranches 0 à 9.
  Sur la carte, l'entraînement **2 M × 4 époques** continue (`pilote-trous-p3d-g2m-2m-4e`, lancé à 00 h 05) : c'est lui qui dit si la
  diversité des trous compte quand le calcul est égal (2 M × 4 contre 1 M × 4). Ensuite, une passe finale unique mesure ensemble les trous
  dev / test et le transfert aux commits, pour le meilleur modèle du 2 M × 4 et pour le témoin 1 M × 4.
- 08 h 55 — 2 M × 4 époques fini (31 811 s ; imitation, pas justes au dev 55,3 → 57,7 → 61,8 → 64,2 %) ; 08 h 56 – 09 h 15 — la passe finale
  (trous dev / test et commits, pour le 2 M × 4 et le témoin 1 M × 4) : §2.2 et §3.
