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

## 3. Ce qui reste

(en cours)

## 4. Commits

(en cours)
