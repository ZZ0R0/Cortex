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
