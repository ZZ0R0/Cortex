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

**État à 09 h 50 (rendu de la main demandé par le coordinateur avant la fin des mesures).** Codé, testé (87 verts, 11 sautés ; 5 tests neufs),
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

- **Les mesures des rounds 0 à 3** ne sont pas lues ni écrites ici : la chaîne tourne (§0) ; le coordinateur ou un agent suivant les lit dans
  `poc/data/mesures/` avec les scripts du scratchpad, puis complète §0, §2, PLAN-FUSION §4 et PLAN-REFLEXION §24.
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
