# Les tuteurs du code dans le pilote des commits (3 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé le 2 novembre au soir (minuit passé) par le coordinateur. Périmètre : `poc/pilote/code_tuteurs.py` (neuf),
`poc/pilote/code_boucle.py`, `code_commits_boucle.py`, `code_commits_demonstrations.py` (crochets), `poc/tests/test_pilote_code_tuteurs.py`,
ce rapport, une section de `docs/PLAN-REFLEXION.md`. Rien dans `takalaya/`, `poc/reflexion/`, `poc/tuteurs/` (importés seulement),
`poc/pilote/code_essais*.py`. Ressources : machine chargée (7 Go libres hors cache, 25 Go disponibles ; la carte prise à 82 % par un autre
entraînement au départ, libre à 00 h 10) ; 4 ouvriers au plus, `poc/lancer.sh`.

## De quoi on parle

**Le pilote des commits.** Un petit réseau (0,5 M de paramètres pour le `g04m`, 2,2 M pour le `g2m`) lit le message d'un vrai commit
(« Change version number to '1.0.3' ») et le fichier d'avant, rangé dans takalaya ; il agit pas à pas dans une version du fichier : `lire`
une partie (`lire #2399 mot_clé#2`), ouvrir une sous-tâche sur une fonction (`ouvrir_sous_tâche modifier_portée #2760`), `copier` un nœud
avec un changement (`copier $1 #2281 texte='1.0.3'`), `remplacer` un nœud par un autre, `lier` / `délier` une partie d'un calque. Chaque
action est une suite de **décisions** ; à chaque décision le **constructeur** (`code_etat.Constructeur`) offre une liste fermée de candidats
(les nœuds visibles qu'un rôle accepte, les valeurs d'un attribut…) et le réseau en note chacun ; le plus haut score est choisi. La version
de référence est le `c3` du chantier « F2 corrections » (traits `controle`, `valeur_actuelle`, `noms` : rapport
`2026-11-02-plan-fusion-f2-corrections.md`).

**Ce qui est mesuré** (le protocole de F2, le même juge que le témoin sans takalaya) :
- sur les **100 commits de Cortex** (331 fichiers modifiés, 50 commits dev / 50 test, jamais vus à l'entraînement) : **pytest vert** (84
  commits ont des tests), **arbre identique** (le fichier rendu a le même arbre `ast` que le texte d'après), **faible** (le fichier rendu
  diffère de l'avant et s'analyse), **bon endroit** (une fonction ou classe de premier niveau que la référence touche a été visée),
  **bonne fonction** (les lignes changées tombent dans une unité que la référence change), **ne compile pas** (le rendu ne s'analyse plus
  par `ast.parse`), **refusées** (actions que l'environnement refuse), **ms par pas** ;
- sur **CommitPackFT ≤ 40 opérations** (dev 544 fichiers, test 1 384) : les mêmes, plus **non triviaux** (arbre identique alors que l'arbre
  d'avant différait de celui d'après).
- une mesure ajoutée ici : **lit un nom non lié** — le rendu lit un nom que rien ne lie (ni le fichier, ni les natifs) et que l'avant ne
  lisait pas : à l'exécution, `NameError`. Sur le `g04m` c3, 111 fichiers de Cortex sur 331 (exemple : `poc/tests/test_sans_modele.py` lit
  `FAMILLES`, `Repondeur`, `generer`, `phrase`, jamais importés).

**Un tuteur** (PLAN-TUTEUR §1) : une fonction qui, à un pas, rend une liste d'options avec un score tiré de ce que la base sait ; il a été
mesuré sans réseau par son groupe (G1, G1 b, G3). Ici, pour la première fois, trois tuteurs entrent dans la boucle du pilote, chacun derrière
une option, mesurés séparément.

## 0. Le tableau avant / après (Cortex, 100 commits, 331 fichiers ; dev · test)

Ce qu'il résume est expliqué en §1 à §3 : « ordre » = démonstrations refaites dans l'ordre du tuteur du cas 18 (sans sa règle 5) et réseau
réentraîné ; « a priori » = score du réseau + λ · log(U · p) du tuteur « où modifier » (λ = 3 pour le `g2m`, réglé sur CommitPackFT dev ;
λ = 1 pour le `g04m`), sans réentraînement ; « masque » = les règles exactes de G1 (v3) retirent des candidats, sans réentraînement.
Mêmes réglages de boucle que le c3 (300 s par fichier, contrôle neutre, pytest du commit après la boucle).

| `g04m` (0,50 M) | c3 | + ordre | + a priori λ = 1 | + masque v3 |
|---|---|---|---|---|
| pytest verts / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 |
| faible | 79,7 · 76,7 % | 83,7 · 86,2 % | 82,0 · 73,6 % | 81,4 · 79,2 % |
| bon endroit | 78,5 · 81,8 % | 79,1 · 78,6 % | 75,6 · 78,6 % | 77,9 · 81,1 % |
| bonne fonction | 55,8 · 54,7 % | 44,2 · 47,2 % | 45,9 · 52,8 % | 55,2 · 56,6 % |
| ne compile pas (somme) | 61 | **38** | 54 | **53** |
| lit un nom non lié (somme) | 111 | 123 | 91 | **76** |
| refusées | 0 | 0 | 0 | 0 |
| ms par pas (médiane dev · test) | 21,5 · 22,5 | 20,9 · 22,4 | 21,4 · 20,8 | 22,1 · 23,8 |

| `g2m` (2,19 M) | c3 | + ordre | + a priori λ = 3 | + masque v3 |
|---|---|---|---|---|
| pytest verts / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 |
| faible | 84,3 · 86,2 % | 64,5 · 62,3 % | 87,8 · 85,5 % | 84,3 · 85,5 % |
| bon endroit | 38,4 · 44,7 % | 39,0 · 48,4 % | **43,6 · 49,7 %** | 37,8 · 42,8 % |
| bonne fonction | 22,7 · 28,9 % | 18,6 · 23,9 % | **28,5 · 27,0 %** (λ = 1 : 27,3 · 30,8) | 23,8 · 29,6 % |
| ne compile pas (somme) | 8 | 52 | 10 | 9 |
| lit un nom non lié (somme) | 79 | 43 | 88 | **25** |
| refusées | 0 | 0 | 0 | 0 |
| ms par pas (médiane dev · test) | 23,5 · 32,7 | 22,1 · 31,5 | 19,7 · 19,6 | 30,2 · 29,1 |

CommitPackFT dev (≤ 40 opérations, 544 fichiers) : a priori `g2m` λ = 1 : bon endroit 88,1 → 88,8 %, bonne fonction 61,9 → 62,9 %, non
triviaux 4 → 4 (sur 200 fichiers, λ = 3 : bon endroit 179 → 184, bonne fonction 118 → 126, non triviaux 1 → 1) ; masque v3 `g04m` : ne compile
pas 125 → 109, nom non lié 81 → 50, non triviaux 0 → 0. L'ordre n'est pas mesuré sur CommitPackFT (§4).

**En une phrase par branchement.** L'ordre du tuteur divise par 1,6 les fichiers non compilables du `g04m` mais lui fait perdre 10 points de
bonne fonction, et dégrade le `g2m` ; l'a priori « où modifier » redonne 4 à 5 points de bon endroit au `g2m` sans rien casser, mais en fait perdre 3 au `g04m` (qui allait déjà au
bon endroit 8 fois sur 10 : l'a priori y change un choix sur trois) ; le masque exact
retire un tiers (g04m) à trois quarts (g2m) des lectures de noms non liés et 8 fichiers non compilables sur 61. **Aucun ne fait passer un pytest
ni un arbre identique** : 0 / 84 et 0 / 100 partout, comme tous les pilotes avant.

## 1. Branchement 1 — l'ordre d'un commit (G1 b, cas 18)

**De quoi on parle.** Les démonstrations du pilote rejouent les opérations de référence d'un commit (`créer`, `lier`, `remplacer`…) par le
solveur guidé par le message ; le réseau apprend à les imiter. Dans l'ordre d'origine, une LECTURE d'un nom neuf est souvent créée avant
sa DÉFINITION. Cas réel (CommitPackFT dev, `commit:bee5ed1:poc/project.py`, l'appel `json.dumps(…, indent=2)` ajouté avec `import json`) :
l'ordre d'origine crée l'appel, renomme une lecture en `json` (`renommer $3 #2420 json`, le mot écrit par la tête texte : il n'existe
encore nulle part), puis crée l'import ; l'ordre du tuteur crée d'abord `nom{json, importation}`, `nom_importé`, `import`, puis l'appel
qui lit `json` — 9 décisions de texte deviennent 7. Le tuteur (`tuteurs/g1b_code_regles_suite.ordonner`, mesuré sans réseau par G1 b : 2 185
lectures avant définition → 0 sur CommitPackFT test, 1 725 / 1 755 séquences dont chaque état compile) impose cinq règles : (1) une opération
après la création des nœuds neufs qu'elle lit ; (2) deux opérations sur la même place gardent leur ordre ; (3) la définition d'un nom neuf
avant chaque lecture ; (4) un nœud neuf montré complet ; (5) dans un calque, les `lier` d'un corps avant les `délier`.

**Ce qui est fait.** `code_tuteurs.ordre_du_tuteur(monde, tâche, texte d'avant)` relit les opérations de la tâche, trie, recoupe les
morceaux par portée (`reflexion.taches.decouper`), renumérote les `$k` ; `code_commits_demonstrations --ordre-tuteur` l'applique avant que
le solveur joue. Démonstrations `data/jeux/pilote/commits-graphe-tuteurs-ordre/` (mêmes 7 928 tâches que c3, traits
`controle,valeur_actuelle,noms`, 4 ouvriers, 7 min 40 s) :

- 3 354 tâches remises en ordre, 43 939 opérations déplacées, 0 cycle ; **lectures créées avant leur définition 2 430 → 0** ; le solveur
  rend toujours l'arbre d'après pour 7 918 / 7 928 (c3 : 7 918) ;
- pas 212 368 → 218 835 (les morceaux recoupés demandent plus de navigation), pas exclus 5 557 → 5 394 ;
- voies des valeurs (pointée / pointée typée / éditée / texte / prose) : 67 179 / 4 833 / 1 588 / 10 583 / 1 222 → 67 998 / 4 735 / 1 589 /
  10 586 / 1 223 : **le nombre de valeurs écrites par la tête texte ne baisse pas** (une définition neuve s'écrit toujours par texte ; ce qui
  change est que la lecture, venue après, se pointe) ; sur le dev (544 tâches), 226 tâches ont une autre suite d'actions.

**L'imitation** (`g04m`, 6 époques, carte ; `pilote-commits-tuteurs-ordre-g04m.pt`) : actions justes au dev **55,8 %** (c3 59,9 %). Par
décision : la valeur d'un nom (`valeur / attr:nom`) 43,6 → **48,8 %**, le nœud d'un corps (`noeud / rôle:corps`) 71,3 → **83,2 %**, mais **le
rang d'un `lier corps` 90,1 → 36,0 %** et le lien à délier 81,6 → 66,2 %. Pourquoi : la règle (5) place les `lier corps#k` avant les
`délier` ; le rang `k` des opérations de référence est celui de l'ordre d'origine (après les retraits) ; dans le nouvel ordre il ne
correspond plus à « après la dernière partie » ni à la place libérée, le réseau ne peut pas le lire dans l'état. D'où une variante
`--ordre-tuteur sans_regle_5` (`ordonner_sans_regle_5` : règles 1 à 4, les `lier` / `délier` d'un corps gardent leur ordre).

**La variante sans la règle 5** (`commits-graphe-tuteurs-ordre5`) : 1 712 tâches remises en ordre (3 354 avec la règle 5), 18 967 opérations
déplacées, lectures avant définition 2 430 → 0, 0 cycle, arbre d'après rendu 7 918 / 7 928 ; imitation `g04m` **59,3 %** (c3 59,9), rang d'un
`lier corps` **89,1 %**, lien à délier 80,9 %, valeur d'un nom **49,0 %** (c3 43,6) : le gain sur les noms reste, le rang revient.

**En boucle fermée, Cortex (331 fichiers, mêmes réglages que c3 : 4 ouvriers, 300 s par fichier au plus).**

| `g04m` | c3 | ordre complet | ordre sans règle 5 |
|---|---|---|---|
| pytest verts / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 |
| ne compile pas (dev + test) | 61 | **32** | **38** |
| faible (dev · test) | 79,7 · 76,7 % | **86,6 · 85,5 %** | **83,7 · 86,2 %** |
| bon endroit | 78,5 · 81,8 % | 57,6 · 64,2 % | 79,1 · 78,6 % |
| bonne fonction | 55,8 · 54,7 % | 37,2 · 45,3 % | 44,2 · 47,2 % |
| lit un nom non lié | 111 | 128 | 123 |
| pas par fichier (médiane dev · test) · ms par pas | 34 · 16 · 21,5 | 42 · 39 · 17,2 | 29 · 25 · 20,9 |

Fichier par fichier (sans règle 5 contre c3) : 57 fichiers passent à « compile », 34 l'inverse ; bonne fonction 29 gagnés, 61 perdus.
Avec la règle 5, le pilote ouvre moins de sous-tâches (3 262 contre 6 757 au c3) et la première sur le fichier entier moins souvent (142
fichiers contre 221) : « bon endroit » compte une portée visée parmi toutes, moins de visites, moins de chances.

**Cas concret — `commit:39998aa:poc/mesures/couverture.py`** (« Entités : fusion des noms propres liée par la dépendance… » ; la référence
touche `main`, `mesurer`, `Resolveur`). c3 : 74 pas, une sous-tâche sur le fichier, des `délier` dans la fonction `main` qui retirent
le gestionnaire d'un `try:` → « expected 'except' or 'finally' block », le fichier ne s'analyse plus. Ordre du tuteur : 272 pas, trois
portées visées (le fichier, deux fonctions), d'abord `créer $1 nom{phrases, lecture}`, `créer $2 nom{self}`, `créer $3 attribut{fusion}`
dans la fonction lue ; le fichier compile, mais les lignes changées ne tombent plus dans une unité de la référence.

**Le `g2m` sur l'ordre sans règle 5** (`pilote-commits-tuteurs-ordre5-g2m.pt`, 6 époques, imitation 64,7 % contre 65,2 % au c3 ; valeur d'un
nom 50,1 → 53,8 %) : sur Cortex, **moins bien que le `g2m` c3 sur tout** — ne compile pas 8 → **52**, faible 84,3 · 86,2 → 64,5 · 62,3 %, bonne
fonction 22,7 · 28,9 → 18,6 · 23,9 %, bon endroit 38,4 · 44,7 → 39,0 · 48,4 %, pas par fichier 16 · 15 → 45 · 47 ; nom non lié 79 → 43.
Une seule graine : l'écart d'un entraînement à l'autre est de plusieurs points (PLAN-REFLEXION §15.9 : ±5 tâches sur 367), mais 8 → 52 fichiers
non compilables n'est pas du bruit — le `g2m` c3 écrivait peu et sûr, celui-ci écrit plus et casse plus.

**Lecture.** L'ordre du tuteur fait ce qu'il promet sur la syntaxe : moitié moins de fichiers non compilables à taille égale, sans
masque ni règle à l'exécution — le réseau a appris des démonstrations dont chaque état compile. Il ne fait pas mieux sur l'endroit (−10
points de bonne fonction) ni sur l'issue (0 / 84 pytest, 0 arbre identique, comme tous les pilotes avant). La règle 5 du tuteur est bonne
pour juger une séquence, mauvaise pour l'imitation : elle rend le rang illisible.

## 2. Branchement 2 — où modifier (G3, cas 11) comme a priori

**De quoi on parle.** Au début d'un commit, le pilote choisit où aller : la cible d'`ouvrir_sous_tâche modifier_portée #n` et la partie
du fichier qu'il lit (`lire #fichier corps#40`). Le `g2m` c3 se trompe d'endroit sur Cortex (bon endroit 38,4 · 44,7 %, contre 78,5 · 81,8
au `g04m`) : sur `commit:9de0e41:poc/intellect/sans_modele.py` (« Phase 5 : questions sans ambiguïté et avec sujet… », la référence touche
la classe `Repondeur`), il ouvre `evaluer`. Le tuteur du cas 11 (`TuteurOuModifier`, grain « portée », tables comptées sur CommitPackFT
train) range les portées de ce fichier : `Repondeur` 7,48, `main` 4,56, `evaluer` 4,25, `<module>` 1,17 — le mot « sujet » du message est un
nom de la classe, et la classe est longue. Sur les 331 fichiers de Cortex, il met une portée de la référence en tête 120 fois (36,3 %).

**Ce qui est fait.** `code_tuteurs.PrioriOuModifier(λ)` : une fois par tâche, les scores du tuteur deviennent une distribution p sur les U
portées (softmax) ; à la cible d'`ouvrir_sous_tâche` et à la partie lue du fichier, chaque candidat reçoit λ · log(U · p(sa portée)) (0 pour
une portée moyenne, rien pour FIN ni pour un nœud neuf) ajouté au score du réseau (crochet `Pilote.ajuster` dans `code_boucle.agir_rapide`),
sans réentraînement. `code_commits_boucle --priori-lambda λ`.

**Réglage sur CommitPackFT dev (544 fichiers, `g2m` c3).** λ = 1 : bon endroit 479 → 483 (88,1 → 88,8 %), bonne fonction 337 → 342 (61,9 →
62,9 %), faible 410 → 413, non triviaux 4 → 4, ne compile pas 30 → 29 ; 9 120 décisions jugées, **189 choix changés**. Les fichiers de
CommitPackFT ont 2 portées en médiane : le tuteur y a peu à départager.

λ = 3 sur un échantillon régulier de 200 fichiers du dev (le même pour les trois, `--limite 200`) : bon endroit 179 (λ = 0, c3) → 182
(λ = 1) → **184** (λ = 3), bonne fonction 118 → 121 → **126**, faible 151 → 154 → 157, ne compile pas 6 → 4 → 4, non triviaux 1 · 1 · 1 ; 407
choix changés sur 3 960 décisions jugées. **λ retenu : 3.**

**Cortex (331 fichiers), sans réentraînement.**

| `g2m` | c3 (λ = 0) | λ = 1 | λ = 3 |
|---|---|---|---|
| bon endroit (dev · test) | 38,4 · 44,7 % | 42,4 · 45,9 % | **43,6 · 49,7 %** |
| bonne fonction | 22,7 · 28,9 % | **27,3 · 30,8 %** | 28,5 · 27,0 % |
| faible | 84,3 · 86,2 % | 89,5 · 84,9 % | 87,8 · 85,5 % |
| ne compile pas · nom non lié | 8 · 79 | 8 · 77 | 10 · 88 |
| choix changés / décisions jugées | — | 370 / 1 876 | 334 / 1 363 |
| pytest / 84 · arbre identique / 100 | 0 · 0 | 0 · 0 | 0 · 0 |

Fichier par fichier (λ = 1 contre c3) : bon endroit 34 gagnés, 25 perdus ; bonne fonction 30 gagnés, 19 perdus.

**Cas concret — `commit:9de0e41:poc/intellect/sans_modele.py`.** Liste du tuteur : `Repondeur` 7,48, `main` 4,56, `evaluer` 4,25, `<module>`
1,17, `normaliser` −0,85 (U = 5 portées ; ajouts log(U · p) : `Repondeur` +1,52, `main` −1,40, `evaluer` −1,71, `<module>` −4,79, chacun
multiplié par λ). c3 : `lire #2378 corps#30` → `ouvrir_sous_tâche
modifier_portée #3713 partie=evaluer` (la mauvaise fonction). λ = 1 : `lire #2378 corps#26` → `ouvrir_sous_tâche modifier_portée #2549
partie=Repondeur` — le bon endroit ; ce qui y est écrit ensuite ne touche toujours pas les lignes que la référence change (bonne fonction
fausse).

**Le `g04m`, λ = 1** (λ = 3 non mesuré au `g04m`, faute de temps) : bon endroit 78,5 · 81,8 → 75,6 · 78,6 %, bonne fonction 55,8 · 54,7 → 45,9 ·
52,8 %, faible 79,7 · 76,7 → 82,0 · 73,6 %, ne compile pas 61 → 54, nom non lié 111 → 91 ; **3 831 choix changés sur 11 702 décisions jugées
(33 %, contre 20 % au `g2m`)** : les scores du `g04m` sont moins tranchés, l'a priori l'emporte plus souvent, et là où le réseau allait déjà au
bon endroit, le tuteur (36 % en tête sur Cortex) l'en détourne.

**Lecture.** L'a priori fait ce qu'on lui demande là où le réseau hésite : +4 à +5 points de bon endroit au `g2m` sur Cortex, sans rien
casser, et +2 à +4 points sur CommitPackFT dev. Il ne rattrape pas le `g04m` c3 (78,5 · 81,8 %) : le tuteur seul met une portée de la
référence en tête dans 36 % des fichiers de Cortex, et le réseau garde la main (370 choix changés sur 1 876). Le pas suivant décidé par la
consigne — le score du tuteur comme trait de la ligne d'état et un réentraînement — n'est pas fait (§5).

## 3. Branchement 3 — les tuteurs exacts de G1 comme masque

**De quoi on parle.** Une règle EXACTE dit qu'une option est fausse à coup sûr ; elle peut retirer l'option du masque avant que le réseau
note quoi que ce soit (PLAN-TUTEUR §5, technique 4). La cible : les fichiers de Cortex que le `g04m` c3 rend **non compilables (61 / 331)**.
Lus un à un avant de coder (script `pourquoi_compile.py`) : 31 « invalid syntax », dont `def '5'(_5: _5, …)` (le `nom` de la fonction remplacé
par un littéral `'5'` : `remplacer #2704 $30`), `RACINE_POC =  documents,.parents[1]` (un littéral copié avec le texte ` documents,`),
`from .lectures import lectures.lectures` ; 3 `try:` sans `except` ; 2 `"…" = positions` (une cible d'affectation remplacée par un
littéral) ; 2 `rf"^({_MOIS_LONGS}"baptize96''"")` (un segment de chaîne formatée remplacé par un littéral entre guillemets). Aucun ne
vient d'un import manquant : `ast.parse` ne voit pas un nom non lié. D'où la mesure ajoutée « lit un nom non lié » (111 / 331 au `g04m`
c3, 79 / 331 au `g2m` c3).

**Ce qui est fait** (`code_tuteurs.MasqueG1`, `ConstructeurTuteurs` : chaque décision fraîchement calculée passe par le masque ; une liste
n'est jamais vidée ; `code_commits_boucle --masque grammaire,bloc,lié,appels`) :
- `grammaire` (G1 cas 1, au-delà des règles-nœuds de takalaya : la règle `vers` du rôle `nom` admet 24 types d'expression, Python n'en
  admet qu'un) : le nom d'une définition (fonction, classe, paramètre, gestionnaire, nom importé) n'est remplacé, lié ou recréé que par un
  `nom` ; une cible d'affectation par un nom, un attribut, un indice, un n-uplet, une liste ou un étoilé ; le `texte` d'un littéral garde
  la catégorie de sa place (une constante qui se relit seule, ou un segment de chaîne formatée : ni guillemet, ni accolade) ; dans la tête
  texte, rien après le guillemet fermant ;
- `bloc` (G1 b cas 18, règle 5) : un `délier` ne retire pas la dernière instruction d'un corps ni le dernier gestionnaire d'un `try` ;
- `lié` (G1 cas 8 a) : un nom LU (créé avec `contexte=lecture`, copié d'une lecture, une lecture renommée) doit être lié par le fichier
  d'avant, une définition créée par la version, ou un natif ; la tête texte ne garde que les morceaux qui prolongent un nom lié ;
- `appels` (G1 cas 8 b) : quand une fonction a plus de paramètres qu'avant, `rendre fait` à la racine n'est pas proposé tant qu'un de ses
  appels (arêtes `appelle`) n'est pas réécrit.

**Version 1, sur les modèles c3 sans réentraînement (Cortex, 331 fichiers).**

| | `g04m` c3 | + masque v1 | `g2m` c3 | + masque v1 |
|---|---|---|---|---|
| ne compile pas (dev + test) | 61 | 64 | 8 | 9 |
| lit un nom non lié | 111 | **76** | 79 | **21** |
| faible (dev · test) | 79,7 · 76,7 % | 77,9 · 76,7 % | 84,3 · 86,2 % | 83,1 · 84,9 % |
| bon endroit | 78,5 · 81,8 % | 77,9 · 83,0 % | 38,4 · 44,7 % | 37,2 · 42,1 % |
| bonne fonction | 55,8 · 54,7 % | 54,1 · 58,5 % | 22,7 · 28,9 % | 23,3 · 28,3 % |
| refusées · pytest · arbre identique | 0 · 0 / 84 · 0 | 0 · 0 / 84 · 0 | 0 · 0 / 84 · 0 | 0 · 0 / 84 · 0 |
| ms par pas (médiane, dev) | 21,5 | 24,2 | 23,5 | 29,2 |

Ce que le masque a retiré (`g04m`, dev + test) : `grammaire` 25 044 candidats dans 280 décisions, `lié` 1,8 M de candidats (surtout des
morceaux de la tête texte) dans 4 116 décisions, `bloc` 6, `appels` 12 (et 437 au `g2m` : des faux déclenchements, un paramètre délié puis
relié comptait comme un paramètre de plus — corrigé : seule une augmentation du nombre de paramètres compte) ; 114 listes auraient été
vidées (gardées). Fichier par fichier (`g04m`) : 13 fichiers passent de « ne compile pas » à « compile », 16 font l'inverse ; 50 perdent
leur nom non lié, 15 en gagnent un.

**Cas concret, ce qui marche : `commit:9de0e41:poc/jeux/generer.py`** (« Phase 5 : questions sans ambiguïté… »). c3 : `copier $30 #2763
texte='5'` (un littéral), puis `remplacer #2699 $30`, `remplacer #2725 $30`… — le `nom` de la définition devient `'5'` : `def '5'(_5: _5,
parties: _5, masque: _5) -> '5':`, le fichier ne s'analyse plus. Avec le masque, à la décision « nouveau » de `remplacer` sur le nom de la
définition, les littéraux sortent de la liste (seuls les `nom` restent) : le fichier compile.

**Cas concret, ce qui ne marche pas : le même fichier, la règle `lié`.** Le `g04m` écrivait des lectures de noms inventés (`créer $27 nom
contexte=lecture nom=_5`, écrit par la tête texte) ; le masque ne laisse que des noms liés ; le réseau choisit alors **`__spec__`** — 25
lectures `nom=__spec__` créées d'affilée. Le masque retire l'erreur visible (NameError), pas l'intention fausse : le réseau ne savait pas
quel nom écrire, il choisit le premier nom permis qui lui ressemble. Les fichiers restés non compilables après la v1 viennent de trois
trous du masque, lus un à un : (a) un littéral sous une chaîne formatée (`)$` de `rf"^(…)$"`) était jugé « constante » par son texte —
c'est sa PLACE qui décide ; (b) une édition (⟨éditer⟩) d'un littéral entre guillemets vers un segment ; (c) la tête texte permettait de
continuer après le guillemet fermant (`"baptize96''"…`), puis FIN restait seul (liste gardée). **Version 2** (commits 9ebde34, 500fa97,
2addd3f) : catégorie par la place, pas d'édition vers un segment, rien après le guillemet fermant, la place d'un nœud dans `lier` / `créer`
/ `copier` (pas seulement `remplacer`), « appels » sur une augmentation seulement, `lié` sans les noms spéciaux (`__spec__`, `__debug__`)
que le fichier n'emploie pas — cette dernière est une restriction de plus que la règle exacte, dite comme telle.

**Version 3** (commit 0e9b7e2) : la v2 laissait encore `def '21'(forme: str)` dans `commit:e1751f7:poc/ingestion/regles/parente.py` —
à `remplacer #3288` (le `nom` de la définition `_normaliser`), tous les nouveaux proposés étaient des littéraux, la règle les retirait tous,
et une liste n'étant jamais vidée, elle était gardée entière. La v3 traite l'impasse EN AMONT : une source de `remplacer` dont aucun nouveau
n'est permis n'est plus proposée (rejoué sur ce fichier au pas 108 : sources `#3288, #3216, #3086` → `#3216, #3086`) ; de même un rôle de
`lier` ou de `créer` sans cible permise ; et le premier morceau d'un littéral constant écrit par la tête texte est un guillemet, un chiffre
ou un signe (`.jsonl.gz.` n'en finit jamais un).

**Les trois versions, `g04m` c3 sans réentraînement, Cortex 331 fichiers.**

| | c3 | masque v1 | masque v2 | masque v3 |
|---|---|---|---|---|
| ne compile pas (dev + test) | 61 | 64 | 58 | **53** |
| lit un nom non lié | 111 | 76 | 73 | **76** |
| faible (dev · test) | 79,7 · 76,7 % | 77,9 · 76,7 % | 80,2 · 77,4 % | 81,4 · 79,2 % |
| bon endroit | 78,5 · 81,8 % | 77,9 · 83,0 % | 77,9 · 81,1 % | 77,9 · 81,1 % |
| bonne fonction | 55,8 · 54,7 % | 54,1 · 58,5 % | 55,2 · 56,0 % | 55,2 · 56,6 % |
| refusées · pytest / 84 · arbre identique | 0 · 0 · 0 | 0 · 0 · 0 | 0 · 0 · 0 | 0 · 0 · 0 |
| ms par pas (médiane dev) | 21,5 | 24,2 | 25,6 | 22,1 |
| listes qui auraient été vidées (gardées) | — | 114 | 154 | 393 |

Fichier par fichier, v3 contre c3 : 20 fichiers passent à « compile », 12 l'inverse (leur trajectoire a changé ailleurs) ; 47 perdent leur
nom non lié, 12 en gagnent. Au `g2m` c3 (8 non compilables, 79 noms non liés) : v1 9 · 21, v2 **9 · 25** (le `g2m` écrit peu : il y a peu à
retirer). **Ce qui reste non compilable en v3 (53), lu un à un** : 9 imports `from ingestion.dates import …, base.base as …` (un nom importé
pointé dans un `from … import` : la règle de la clé `nom` d'un `nom_importé` admet un chemin pointé, valable seulement après `import`),
`from pathlib import '_crite'` (un littéral à la place d'un nom importé, par une copie du `import_depuis`), 4 `try:` dont le gestionnaire
a disparu par un `remplacer` de l'instruction entière (la règle `bloc` ne garde que `délier`), `DOSSIER_PREDICTIONS = lecteur appris :` (le
texte d'un commentaire placé comme expression), `'1' = '1'`. Chacune demande sa règle ; la liste est longue parce que la grammaire de Python
n'est pas dans le schéma de takalaya : la règle `vers` du rôle `nom` admet 24 types, celle de `cible` aussi.

**CommitPackFT dev (544 fichiers, `g04m` c3, masque v3).** Ne compile pas **125 → 109**, lit un nom non lié **81 → 50**, faible 71,9 → 74,8 %,
bon endroit 87,1 → 88,2 %, bonne fonction 75,4 → 76,8 %, non triviaux 0 → 0, refusées 0 → 1 ; 23 880 décisions touchées par `grammaire`,
14 483 par `lié`, 83 par `bloc`, 109 par `appels`, 1 677 listes qui auraient été vidées (gardées).

**Lecture.** Les règles exactes de G1 font ce qu'elles disent sur ce qu'elles visent : « lit un nom non lié » baisse d'un tiers au `g04m`
(111 → 73–76) et des trois quarts au `g2m` (79 → 21–25), sans perte sur la conduite (faible, bon endroit, bonne fonction à ±2 points). Mais
elles ne retirent pas l'intention fausse : à la place d'un nom inventé, le réseau prend le premier nom permis (`__spec__` au `g04m` en v1),
et « ne compile pas » ne baisse que de 61 à 53, parce que chaque forme d'erreur demande une règle de plus. Le masque « appels » ne s'est
déclenché que sur des fichiers où le pilote avait ajouté un paramètre sans savoir réécrire les appels : il a bloqué `rendre fait` jusqu'à la
borne de 1 500 pas (`commit:8264029:poc/intellect/interface_verifier.py`, 377 blocages, `g2m` v2) — une obligation exacte que le pilote ne
sait pas tenir devient une boucle.

## 4. Ce qui n'a pas été fait

- **Le score du tuteur « où modifier » comme trait de la ligne d'état, puis un réentraînement** (la seconde moitié du branchement 2) : l'a priori
  seul gagne 4 à 5 points de bon endroit au `g2m` ; le réentraînement n'est pas fait (temps de la machine chargée : une boucle CommitPackFT dev
  de 544 fichiers a pris 23 min à 4 ouvriers).
- **La grille de λ entière sur CommitPackFT dev** : λ = 1 sur les 544 fichiers, λ = 3 sur 200 (comparé sur les mêmes 200) ; pas de λ = 0,5 ni
  de λ > 3. λ n'a pas été réglé séparément pour le `g04m`.
- **CommitPackFT test** pour les trois branchements, et CommitPackFT dev pour l'ordre (seul Cortex l'est) : une boucle CommitPackFT dev + test
  au `g04m` demande ~1 h 30 sous la charge de cette nuit.
- **L'ordre combiné à l'a priori ou au masque** ; plusieurs graines (une seule par configuration : les écarts de 1 à 3 points sont dans le
  bruit d'un entraînement à l'autre, §15.9 de PLAN-REFLEXION).
- Le masque « appels » sans blocage : quand le pilote ne sait pas réécrire les appels, la règle exacte le fait boucler (§3) ; une version qui
  OUVRE la sous-tâche sur la portée de l'appel au lieu d'interdire `rendre fait` n'est pas écrite.
- Les 53 fichiers encore non compilables au `g04m` (masque v3) : chaque forme (nom importé pointé dans un `from … import`, `try` dont le
  gestionnaire est remplacé, commentaire placé comme expression) demanderait sa règle.

## 5. Ce qu'il faut à takalaya

- **Refuser à l'écriture un état qui ne s'analyse plus** : la grammaire de Python n'est pas dans le schéma (la règle `vers` du rôle `nom`
  admet 24 types d'expression, celle de `cible` aussi ; un `nom_importé` admet un chemin pointé dans un `from … import`). Une règle-nœud par
  place (« le `nom` d'une `fonction` est un `nom` », « une `cible` d'affectation est un nom, un attribut, un indice, un n-uplet, une liste,
  un étoilé », « un `littéral` sous une `chaîne_formatée` est un segment ») rendrait ces exclusions exactes dans le masque de l'environnement,
  au lieu des règles Python de `MasqueG1`.
- **`au_moins` dans les règles-nœuds** (un corps a au moins une instruction, un `essai` au moins un gestionnaire ou un `finalement`) : la règle
  `bloc` le fait en Python sur `délier` seulement ; `remplacer` d'une instruction entière y échappe.
- **Les arêtes `appelle` vers une fonction du fichier depuis la version** (pour le masque « appels ») : `sources_in_family(f, …, appelle)` ne
  voit que la base ; un appel que la version a déjà réécrit se reconnaît par les étapes, pas par takalaya.
- Pour l'ordre du cas 18 dans le pilote : une règle de version « une lecture d'un nom que rien ne lie dans la version » (G1 b §7) dirait à
  l'écriture ce que la mesure « lit un nom non lié » dit après coup.

## 6. Commits (dépôt Cortex)

- `4fd4fc8` — `code_tuteurs.py` (les trois branchements), crochets `--ordre-tuteur`, `--masque`, `--priori-lambda`, mesures « ne compile pas »
  et « lit un nom non lié », 3 tests, rapport ouvert.
- `02e2419` — l'ordre sans la règle 5 (`ordonner_sans_regle_5`), test.
- `9ebde34`, `500fa97`, `2addd3f`, `0e9b7e2` — le masque v2 puis v3 ; « appels » sur une augmentation seulement ; `lié` sans les noms spéciaux.
- `4885f97`, `020cc88`, `7111020`, `b44bf25` — rapport et PLAN-REFLEXION §28.
