# PLAN-CODE-CONTRAINTES — écrire du code comme on répond à 2Wiki

Proposé le 2 novembre 2026 au soir, **validé par l'utilisateur le 2 novembre 2026** (« oui mais ce n'est pas seulement ça » : il valide le
parcours typé et y ajoute les contraintes de succession). Chaque point porte son état : décidé, proposé, ouvert.

# 1. Le constat qui motive ce plan

## 1.1 Pourquoi 2Wiki marche — décidé (constat mesuré)

« Qui est le père du réalisateur d'Inception ? » : départ `Inception` (lu dans la question), relation `director` → `Christopher Nolan`,
relation `father` → `Brendan Nolan`, arrêt. Trois conditions, chacune mesurée :
- la réponse est déjà un nœud de la base (91,8 % des faits nécessaires sont écrits) : le réseau désigne, il n'écrit pas ;
- le choix est petit à chaque pas (~13 relations, puis ~3,5 cibles) ;
- on connaît la réponse pour s'entraîner : démonstrations = plus courts chemins vers la réponse, puis récompense.
Résultat : 67 % exact sur le dev, 97 % exact quand le chemin existe.

## 1.2 Pourquoi le code n'en profite pas — décidé (constat mesuré)

La tâche « reproduire un commit depuis son message » ne remplit pas la première condition : 60 % des valeurs neuves ne sont ni dans le
message ni dans le fichier ; sur Cortex 7 fichiers sur 331 ont toutes leurs valeurs visibles ; aucun système ne réussit (pilote 0 / 84
pytest, témoin texte 0 / 84). Là où la tâche détermine la réponse (les 367 tâches fabriquées), takalaya gagne : 326 contre 31.
**Conséquence décidée : la mesure principale du code devient une tâche spécifiée (signature + tests), l'équivalent de `dev.sachable.json`.**

# 2. Les trois couches de contraintes, de la plus dure à la plus souple

Écrire du code = à chaque pas, choisir l'élément suivant dans une liste fermée que takalaya donne, ordonnée ; le réseau choisit dans cette
liste, les tests tranchent.

## 2.1 Ce qui est permis par la grammaire — décidé (existe)

Les règles-nœuds de takalaya (D79–D86 : 1 550 règles pour Python) : après `def` vient un nom, des paramètres, un corps ; `return` seulement
dans une fonction. Le masque du pilote les applique déjà (0 action hors du masque depuis P1).

## 2.2 Ce qui est permis par les types — décidé (construit en partie, pas C1 : 52 % des appels de CommitPackFT et 74 % de Cortex typés)

Une fonction est un nœud relié par `accepte` aux types de ses paramètres et par `rend` à son type de retour ; une méthode par `méthode_de`
à son type. Source : typeshed (662 fichiers de la bibliothèque standard présents sur la machine, fournis avec jedi), annotations des
paquets tiers, valeurs observées à l'exécution des tests (faits `valeur_locale` de P4). Exemple : `str` a 45 méthodes publiques, dont 19
rendent un `str` ; `def slug(titre: str) -> str` avec le test `slug(" Hello World ") == "hello-world"` se parcourt
`titre → strip → lower → replace(" ", "-")`, les deux littéraux pris dans le test (comparaison entrée / sortie).

## 2.3 Ce qui est attesté dans le corpus : les successions comptées — décidé (idée de l'utilisateur, construit, pas C0)

Ce qui suit quoi dans du vrai code, compté, rangé dans takalaya comme des liens comptés entre nœuds (comme les comptes de la prose).
Mesure faite le 2 novembre au soir sur 15 805 fichiers (bibliothèque standard + 104 paquets tiers, script `successeurs.py`) :
- variable affectée par `re.match(...)` : usage suivant `.group` 88 % (56 cas, 4 successeurs distincts) ;
- variable affectée par `subprocess.Popen(...)` : `.communicate` 68 %, `.wait` 14 % (59 cas, 8 distincts) ;
- variable affectée par `re.compile(...)` : `.match` 41 %, `.search` 24 %, `.sub` 16 % (250 cas, 10 distincts) ;
- `x.encode(...)` suivi de `.decode` 74 % (100 cas, 11 distincts) ; `x.strip()` suivi de `.split` 32 %, `.lower` 22 % (371 cas, 19 distincts) ;
- après une définition de fonction dans un corps de classe : une autre définition 88 %, une affectation 4 % (244 122 cas).
Trois sortes de successions : (a) méthode enchaînée après méthode ; (b) usage d'une variable après l'instruction qui l'a produite (le
producteur fait office de type, même sans type déclaré) ; (c) instruction ou forme après instruction ou forme dans un corps. Le contexte
d'une succession = la forme du nœud précédent et le rôle de la place (D138 index des formes, D154 `form_place_values` en sont déjà une
partie : la valeur la plus fréquente à chaque place d'une forme).
Ce que ça change : la liste offerte au réseau est ordonnée par compte ; l'inattesté reste possible mais derrière. C'est explicitement ce
qu'un grand modèle de langue apprend implicitement (la suite probable), ici au niveau des nœuds, lisible, comptable, modifiable.
Ouvert : l'ordre du contexte (1 ou 2 éléments précédents) et le repli quand le contexte est rare (comme un modèle n-gramme à repli).

## 2.4 Les gabarits pour le contrôle — décidé (existe en partie, P3-b)

Une forme déjà écrite aux feuilles vides (`for x in xs: if ⟨cond⟩: acc.append(⟨expr⟩)`) : choisir un gabarit, puis remplir ses trous par
pointage. P3-b : la forme du corrigé est parmi 28 candidats pour 79,7 % des trous du dev, quelque part pour 97,2 %.

# 3. Les pas, dans l'ordre, avec la mesure qui décide

- **C0 — calque des successions** (FAIT le 2 novembre au soir, rapport `docs/rapports-agents/2026-11-02-plan-code-c0-c1-successions-types.md`) :
  calculer depuis les bases `code-*.rkyv` (22 M d'ids, arbres déjà ingérés) les trois sortes de successions comptées, les ranger dans
  takalaya. Mesure : sur du code tenu à part (CommitPackFT dev, fichiers de Cortex), part des éléments suivants qui sont dans les k premiers
  attestés (k = 1, 5, 20), par sorte ; c'est l'équivalent de la couverture de 2Wiki.
  **Résultat** : 3,6 M de successions comptées sur 46 582 fichiers de train (lecture `node_lines` 28 s, identique à `ast`), base
  `data/connaissance/successions/successions.rkyv` (200 511 contextes, 509 925 liens comptés, 88 Mo). CommitPackFT test, top-1 / 5 / 20 :
  (c) instruction après instruction 41,8 / 78,4 / 92,7 % (au niveau du type d'instruction 48,6 / 93,8 / 100, contre 4 / 20 / 80 pour la
  grammaire sans ordre), (b) usage après producteur 39,6 / 66,9 / 81,7, (b.) premier attribut 29,5 / 49,0 / 55,7, (a) méthode après méthode
  37,1 / 61,8 / 79,6 ; Cortex (c) 40,9 / 64,7 / 81,5, (b.) 20,9 / 35,1 / 46,0 (la moitié de ses producteurs jamais vus). L'ordre 2 apporte
  0 à 5 points au top-1 (décidé : repli 2 → 1 → 0 par défaut ; ouvert : seuil à la Katz).
- **C1 — calque des types** (FAIT en partie le 2 novembre au soir, même rapport) : typeshed, annotations des tiers, `valeur_locale` ;
  relations `accepte`, `rend`, `méthode_de`, opérateurs. Mesure : part des appels du corpus résolus vers un nœud typé (cible 80 %).
  **Résultat** : typeshed récent trouvé sur la machine (Pylance 2026.4.1, copié dans `data/connaissance/typeshed/`, rien installé) + 13 091
  modules tiers relus ; base `data/connaissance/types/types.rkyv` (665 026 faits). **Appels typés : CommitPackFT dev 51,4 %, test 52,7 %,
  Cortex 73,6 % — cible 80 % non tenue** (objet de type inconnu 21–25 % : paramètres non annotés, variables de boucle, `Any`, objets de
  takalaya sans talon ; modules du dépôt absents 8–9 %). `valeur_locale` non branché. **C0 + C1** (type du producteur connu 35–47 % du temps) :
  quand il l'est, (b.) top-20 81,8 → 87,8 % (CommitPackFT test), 75,4 → 82,9 % (Cortex), (a) Cortex 78,2 → 91,7 % ; le type seul sans ordre
  58 %, rangé par fréquence du corpus 86 %.
- **C2 — jeu sachable du code** (FAIT le 2 novembre dans la nuit, rapport `docs/rapports-agents/2026-11-02-plan-code-c2-c3-sachable-solveur.md`) :
  MBPP (licence vérifiée : CC BY 4.0) et fonctions du corpus avec entrées / sorties enregistrées.
  Mesure : part des corps exprimables en ≤ k pas (successions, types, gabarits) avec des littéraux pris dans la spécification.
  **Résultat** : MBPP full 974 + sanitized 427 + HumanEval 164 (MIT) téléchargés (`poc/data/jeux/mbpp/`, `humaneval/`), références vertes
  dans le bac (processus fils sous `unshare -rn`, sans réseau) 972 / 974 ; jeu du corpus 255 fonctions ≤ 15 lignes, entrées tirées de leurs
  doctests et fichiers de test, sorties enregistrées (466 attendus en accord, 4 en désaccord ; 248 côté train). Un pas = une instruction ;
  un pas = des choix (forme C0, gabarit d'expression compté sur 1,66 M instructions du corpus — 95 356 gabarits vus ≥ 2 fois —, noms
  visibles, attributs C0 + C1, littéraux de la spécification puis du corpus). **MBPP test (499), tous choix dans la liste : 87,6 % à N = ∞,
  69,7 % à N = 100, 19,8 % à N = 20** (comptes du corpus + mots de la demande + comptes de MBPP train) ; corpus seul 84,6 / 57,3 / 4,4 % ;
  au plus 2 pas 28,3 % (∞), au plus 8 pas 71,5 %. HumanEval 84,1 / 67,1 / 11,6 %. Ce qui manque à N = ∞ : un littéral 54 fois sur 62
  (expressions régulières, `3.1415`) ; à N = 20 : le gabarit (153) et l'instruction (146). Jeux sachables :
  `poc/data/connaissance/c2c3/sachable-<variante>-<jeu>.json` (MBPP test : 99 à N = 20, 348 à N = 100, 437 à N = ∞).
  **Protocoles** (après le constat de G4b) : A = les 3 assertions de MBPP visibles (protocole de MBPP ; aucun littéral des tests juges
  dans la spécification, vérifié 0 / 974), B = la première seule visible ; sous B, MBPP test 85,6 / 67,9 / 19,0 % (A 87,6 / 69,7 / 19,8).
- **C3 — solveur sans réseau** (FAIT le 3 novembre, même rapport) : énumération ordonnée par les successions, filtrée par les tests.
  Borne + démonstrations. **Résultat** : meilleur d'abord paresseux dans les listes des tuteurs coupées (instruction 10, gabarit 10,
  nom 8…), 524 programmes / s dans le bac. **MBPP test (499), protocole A, vert aux 3 assertions à 10 / 100 / 1 000 / 10 000 essais :
  10 / 19 / 38 / 73 ; justes par différence (programme et référence comparés sur des entrées voisines) 10 / 16 / 27 / 38 (7,6 %)** —
  34 des 73 verts sont dégénérés (`return x // 383` passe `is_woodall`). Sans ordre (mêmes sortes de choix, listes de la grammaire,
  scores égaux) : 0 programme complet en 600 000 expansions sur les 50 premières tâches, et au hasard dans les mêmes listes 0 vert (96
  programmes par tâche en 30 s) ; tuteurs : 10 verts, 7 justes (2 dès 100 essais). Protocole B
  (150 tâches) : 122 verts à l'assertion visible, 13 justes aux assertions qui jugent (A : 19 justes par différence). Démonstrations
  (MBPP train, comptes du domaine refaits sans la tâche) : 62 vertes, 23 justes
  (`poc/data/connaissance/c2c3/demonstrations-mbpp-full-train[-justes].jsonl`), corps d'1 ou 2 instructions.
- **C4 — marcheur sur le code** (FAIT le 3 novembre, rapport `docs/rapports-agents/2026-11-03-plan-code-c4-marcheur.md`) : le réseau de
  2Wiki / du pilote sur ces listes ; imitation puis récompense par les tests ; mesure MBPP test contre le témoin texte de même taille.
  **Résultat** : démonstrations = références rejouées choix par choix dans les listes (appariement du programme partiel à l'arbre de
  la référence) : MBPP 748 / 971 décomposées, **test 392 / 499**, 26 choix par tâche, choix de la référence au rang 1 de sa liste 47 %
  du temps ; plus 69 fonctions du jeu du corpus et 1 886 fonctions courtes du corpus. Réseau à pointeur 2,9 M (contexte = énoncé,
  tests, programme partiel avec le trou marqué ; options = texte + 9 traits dont le log-score du tuteur, ajouté en a priori).
  **Précision du choix guidée (MBPP test) : réseau 51,4 %, tuteur seul 47,6 %** (noms +9, littéraux +7, instruction et gabarit +1) ;
  sans le score du tuteur 50,9 % ; avec 4 fois plus de pas du corpus 50,5 %. **Boucle fermée, justes (challenge et différence) à
  B = 1 / 8 / 32 / 128 : marcheur 0 / 10 / 11 / 15, tuteur seul (même faisceau) 0 / 9 / 11 / 14, témoin texte 3,5 M 0 / 0 / 1** ;
  solveur de C3 10 / 16 / 27 / 38 à 10 / 100 / 1 000 / 10 000 programmes. Renforcement (REINFORCE + auto-imitation des verts du
  faisceau, assertions visibles seulement) : sans effet (10 / 11), 16 tâches de train sur 372 donnent un vert. Lecture : la liste
  fermée et ordonnée bat le texte (11 contre 1) ; le réseau appris n'ajoute rien à l'ordre des comptes en boucle fermée — tout ce qui
  est résolu est un corps d'1–2 instructions (`sorted`, `min`, `len`) ; 353 tâches ne suffisent pas à apprendre « énoncé → forme ».
  Ouvert : recherche meilleur d'abord avec le score du réseau ajouté au tuteur ; un tuteur de structure qui lit l'énoncé.
- **C4 suite — que le choix appris serve** (FAIT le 3 novembre, rapport `docs/rapports-agents/2026-11-03-plan-code-c4b-enonce-recherche.md`) :
  trois leviers, mesurés sur MBPP test (protocole A, juge challenge + différence).
  **(1) Le tuteur de l'énoncé** (`code_sachable/enonce.py`) : sur des paires (énoncé, corps) — 383 tâches de MBPP train, 82 425 fonctions
  du corpus avec docstring —, compte quels mots de l'énoncé viennent avec quels événements du corps (instruction, gabarit, nom, attribut,
  mot-clé, module, littéral) ; chaque option est relevée par exp(Σ_mots log du rapport P(e | mot) / P(e)), réglé sur MBPP validation.
  Couverture à N = 20 / 100 : 19,8 / 69,7 → **34,5 / 76,5 %** (HumanEval 11,6 → 21,3 % à N = 20) ; gabarit de la référence dans les 20
  premiers 79,7 → 81,4 % (le gabarit reste le maillon faible : 135 références hors des 20 premiers). **Solveur de C3 avec ce tuteur :
  justes à 10 / 100 / 1 000 / 10 000 programmes 12 / 25 / 42 / 54 (C3 : 10 / 16 / 27 / 38).** Faisceau B = 32 : marcheur réentraîné sur
  ces listes 14–17 justes contre 10–11 en C4 (selon le dédoublonnage) — sur ces listes le choix appris sert (tuteur seul 8–10).
  **(2) Le score du réseau dans la recherche meilleur d'abord** (`code_sachable/recherche.py`, c = log p_tuteur + λ log p_réseau, λ = 1
  réglé sur la validation) : sur les listes de C2 27 → **28** justes à 1 000 programmes, sur celles du tuteur de l'énoncé 41 → **45**
  (C3 : 27), chaque fois +7 verts dégénérés ; le réseau imite les choix, il ne distingue pas un programme juste d'un programme qui passe
  les tests visibles. HumanEval (70 tâches à exemples) : solveur 5 → **8** justes avec le tuteur de l'énoncé.
  **(3) Le trait « déjà écrit » restreint aux locaux** : sans effet (choix guidé 51,7 → 51,9 %) ; la cause du `sorted(sorted)` de MBPP 12
  est le jeton du paramètre « M » (renommé `m`, `lst` ou `arr`, il passe 28ᵉ → 1ᵉʳ) ; paramètres anonymisés (p1, p2…) : réparé sur MBPP
  12, rien en moyenne (le réseau reste sous le tuteur sur les paramètres : 30 % contre 37 %).
  Défauts de C4 trouvés et corrigés : le dédoublonnage des programmes partiels sur le texte seul jetait tous les `return a ⊕ b` (recherche
  et faisceau ; clé = texte + trous restants) ; le trou « nom importé » arrêtait le solveur de C3 sur `from … import …`.
  Ouvert : gabarit lexicalisé ou relevé par les tâches voisines ; entrées voisines plus variées pour le juge (4 faux « justes » lus) ;
  entraîner le réseau à rejeter les verts dégénérés.
- **C4c — des chiffres honnêtes, les dégénérés, le gabarit** (FAIT le 3 novembre, rapport
  `docs/rapports-agents/2026-11-03-plan-code-c4c-juge-degeneres.md`).
  **(1) Le juge strict** (`code_sachable/juge_strict.py`) : le type de chaque argument lu dans les appels des tests, 250 entrées tirées
  par tâche (moitié dans le domaine des tests, moitié large), plus les tests et les voisins de l'ancien juge ; la référence exécutée
  deux fois (non déterministe → écartée) ; égalité de Python avec tolérance 10⁻⁶ sur les flottants. MBPP : 972 / 972 références se
  jugent justes, 0 non déterministe, 262 entrées gardées en médiane ; les 4 faux lus (MBPP 12, 45, 95, 252) sont rejetés. **Rejugés
  (MBPP test, juge ancien → strict → strict corrigé par la lecture)** : solveur de C3 à 10 000 programmes 38 → **32** → 36 ; solveur
  de l'énoncé 54 → **45** → 49 ; recherche énoncé + réseau (λ = 1, 1 000 programmes) 45 → **35** → 40, sans réseau (λ = 0) 41 → 34 →
  38 ; marcheur C4 suite B = 32 17 → **14** → 17 ; marcheur C4 B = 8 / 32 / 128 10 / 11 / 15 → 7 / 8 / 11 ; témoin texte 1 → 1 ;
  HumanEval (solveur de l'énoncé) 8 → 7 → 8. 26 programmes lus parmi les rejetés : 13 faux à raison, 13 justes rejetés à tort (deux
  références de MBPP trient mal — 54, 71 — et cinq font autre chose hors du domaine visé).
  **(2) Le critique** (`code_sachable/critique.py`, régression logistique sur 16 traits lus sans la référence : exceptions et sorte des
  valeurs sur les entrées tirées, accord entre verts, littéraux magiques, log-score…, entraînée sur les verts de MBPP train étiquetés par
  le juge strict) : **à budget égal, rien** (1 000 programmes : premier vert juste 35, choix du critique 35, plafond 37 ; 10 000 : 45 /
  45 / 49) — 59 des 108 tâches à vert n'ont aucun vert juste parmi leurs 40 premiers, et MBPP train n'a que 6 tâches où justes et
  dégénérés coexistent. **Comme filtre** (rendre « pas de réponse » sous une probabilité de 0,5) : 10 000 programmes, 108 réponses dont
  45 justes (42 %) → 61 dont 39 justes (64 %).
  **(3) Le gabarit** (`code_sachable/gabarit_diagnostic.py`) : des 135 références au gabarit hors des 20 premiers, 81 ont un gabarit vu
  à sa place mais mal rangé (rang médian 126), 36 un gabarit jamais vu entier, 14 vu seulement ailleurs ; l'étage est au rang 21 à 50
  pour 94. Le repli des comptes sur toutes les places ne change rien ; donner 50 % du poids aux étages (au lieu de 10 %) porte la
  couverture à N = 20 de 34,5 à 44,9 % sur MBPP test, mais le solveur n'y gagne presque rien : **−2 justes stricts à 1 000
  programmes (35 → 33), +2 à 10 000 (45 → 47, dont MBPP 191, faux à la lecture)** — les étages font trouver les formes jamais vues
  entières et font perdre des gabarits entiers dans les 10 gardés à chaque trou. Réglage de C4 suite (0,9) gardé par défaut. Troisième
  limite du juge strict trouvée là : il ne connaît pas le domaine d'une chaîne (MBPP 191, noms de mois : `'September'` jamais tiré).
  Ouvert : un juge qui ne prend pas la référence pour vraie partout ; des tâches mêlées pour apprendre le tri (C6 en produira) ; une
  coupe du solveur qui garde gabarits entiers ET étages (10 + k) au lieu de les mettre en concurrence.
- **C5 — branchement dans le pilote** (proposé) : les 367, les commits simples, les trous de P3-b (squelette deviné 43–47 % aujourd'hui).
- **C6 — la boucle d'auto-amélioration** (DÉCIDÉ par l'utilisateur le 3 novembre 2026, à lancer quand C4c a rendu la main : le juge
  strict existe depuis le commit 52d3ca4, C4c travaille encore dans `poc/code_sachable/`). Pourquoi : les mesures disent que la taille
  du réseau n'aide pas (g8m = g2m sur les trous), que le volume aide sans plafond (300 k → 1 M de trous : 27,9 → 32,3 %), et que le
  renforcement n'a rien donné faute de réussites (16 tâches vertes sur 372 en train). Le tour : (1) réseau + tuteurs + recherche
  produisent des candidats pour des milliers de tâches ; (2) le juge strict ne garde que les justes ; (3) ces solutions vérifiées
  deviennent de nouvelles démonstrations ; (4) réentraînement ; (5) tour suivant. Tâches : MBPP train (374) + fonctions du corpus
  exécutées sur des entrées générées (sorties enregistrées : une tâche avec son juge par fonction ; C2 l'a fait sur 255, viser des
  dizaines de milliers) + mutations du jeu de réflexion. Avec, l'estimation de valeur (probabilité que le programme partiel finisse
  juste), entraînée sur les issues de la recherche, juste contre dégénéré, pour couper tôt les branches mortes (paire choix + valeur).
  Mesure qui décide : MBPP test justes au juge strict, tour après tour, au-dessus des 45 du solveur de l'énoncé et en montée sur 3 à 5
  tours ; HumanEval en contrôle.
