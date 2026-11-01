# Le témoin texte sur les tâches fabriquées du plan 3 (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

**De quoi on parle.** Deux systèmes modifient du code :
- le **pilote** (`poc/pilote/code_*.py`, PLAN-REFLEXION §12 et §15) est un réseau de 0,41 M de paramètres qui agit DANS takalaya : à
  chaque pas, l'environnement de la réflexion (§10) lui montre une fenêtre et la liste des actions permises, et il choisit (lire un nœud,
  ouvrir une sous-tâche, créer un appel, lancer les tests…) ; il n'écrit jamais de texte ;
- le **témoin** (`poc/temoin/`) est un petit modèle de langue ordinaire, qui ne voit que du texte et ne touche jamais takalaya : il lit
  une demande et le fichier d'avant, et écrit la modification en texte.

Sur les 100 vrais commits de Cortex, les deux font 0 (rapports `2026-11-01-pilote-commits.md` et `2026-11-01-temoin-sans-takalaya.md`) :
la mesure ne sépare rien. Le pilote réussit en revanche **325 des 367 tâches fabriquées** du plan 3 (exemple de tâche fabriquée : « ajouter
à la fonction `valeur_en_texte` un paramètre `strict` et passer `strict=False` à ses 7 appelants »). Ce rapport fait jouer ces mêmes
367 tâches au témoin, avec le même juge, pour répondre à la question de l'utilisateur : **takalaya apporte-t-il quelque chose sur le
code, à taille de modèle égale ?**

Code : `poc/temoin/taches.py` (la demande, l'extraction des textes, le jeu, l'entraînement), `poc/temoin/mesurer_taches.py` (la
génération, le juge, les commits simples) ; tests `poc/tests/test_temoin_taches.py` ; données `poc/data/jeux/temoin-taches/` ; modèles
`poc/data/modeles/temoin-taches-*.pt` ; mesures `poc/data/mesures/temoin-taches.*`. `poc/pilote/`, `poc/reflexion/`, `poc/code_python/`,
`poc/intellect/`, `takalaya/` ne sont pas modifiés (importés seulement).

## 0. Protocole

### 0.1 — Les 367 tâches, et pourquoi pas le jeu v1

Une **tâche fabriquée** est une modification de code tirée d'une règle écrite à la main sur le code réel de `poc/` (l'instantané du commit
`ae2d2a5`), avec un contrôle qui dit si elle est faite. Le chiffre 325 / 367 (PLAN-REFLEXION §15.5, mesure
`poc/data/mesures/pilote.code-v2ocr-02m.boucle.dev-test.*`) porte sur le **jeu v2** (`poc/data/jeux/reflexion-v2/`, tâches tirées par
`pilote/code_demonstrations.preparer("v2")` dans le gel `43544ba` de `poc/reflexion/`), pas sur le jeu v1 (`data/jeux/reflexion/`,
1 102 / 171 / 188 trajectoires) que nomme la demande : le v1 n'a pas les familles de recherche. **Les 367 tâches** sont les tâches de
dev (173) et de test (194) du v2, sans les commits (que le pilote ne joue pas en boucle fermée) ni les variantes à erreur injectée (même
but que leur tâche de base). Le témoin joue exactement ces 367 ids (vérifié : 367 / 367 retrouvés dans le pkl du pilote). Les six familles,
avec un cas réel chacune :

| famille | cas réel (id) | ce qu'il faut écrire | dev / test |
|---|---|---|---|
| paramètre | `paramètre:poc/code_python/convention.py:valeur_en_texte` | `def valeur_en_texte(…, *, strict)` et `strict=False` à chacun des 7 appels, dans 2 fichiers | 58 / 52 |
| renommage | `renommage:poc/cortex/marche.py:entree:actifs` | `actifs` → `actifs_r` à ses 4 occurrences dans `entree` | 41 / 46 |
| remplacement | `remplacement:poc/code_python/modification.py:assertion_de_d1899` | une enveloppe `def assertion_de_d1899_enveloppe(*args, **kwargs)` à la fin du fichier, chaque appel remplacé, l'import ajouté | 12 / 21 |
| faute | `faute:poc/ingestion/entites.py:_racines:1152` | le fichier contient une faute injectée (`or` au lieu de `and`, l. 1152) que le test `test_his_father_connu_d_avant` voit ; la défaire | 41 / 41 |
| nom mort | `nom_mort:poc/cortex/marche.py:PROFILS` | retirer `PROFILS` s'il n'est lu nulle part dans `poc/`, sinon ne rien changer (ici : il est lu, ne rien changer) | 12 / 28 |
| ordre | `ordre:poc/code_python/modification.py:essayer` | deux appels de `essayer` passent `index` et `tests` dans le mauvais ordre ; les remettre | 9 / 6 |

Sur les 40 noms morts de dev + test, **9 seulement sont morts** (à retirer) ; les 31 autres sont vivants : pour eux, « ne rien changer »
est la bonne réponse.

### 0.2 — Ce que lit le témoin

- **La demande**, en anglais, écrite par gabarit depuis le but de la tâche (`taches.demande`) ; exemple réel, but
  `{'sorte': 'ajouter_paramètre', 'cible': 19818, 'nom': 'strict', 'valeur': 'False'}` sur `valeur_en_texte` : « Add a keyword-only
  parameter `strict` without default to the function `valeur_en_texte` in poc/code_python/convention.py, and pass `strict=False` at every
  call site. » Pour une faute : « The test tests/test_entites_coreference.py::test_his_father_connu_d_avant fails. Fix the bug in the code
  it tests, not the test. » La demande dit « mot-clé seul, sans défaut » parce que le contrôle de la tâche l'exige (`def f(…, *, strict)`).
- **Le texte d'avant de chaque fichier touché** (le champ `touchés` de la tâche). **Cela favorise le témoin** : le pilote, lui, doit
  trouver les fichiers et les sites (`appelants`, `lecteurs`, `chercher`) ; le témoin reçoit tous les fichiers où la modification a lieu.
  Pour une faute, le témoin reçoit le seul fichier fautif ; le pilote, lui, part du test et cherche la fonction par la trace de l'échec.

### 0.3 — Ce qu'il écrit (la forme du rapport du témoin §0.5, inchangée)

Chaque fichier d'avant est coupé en **morceaux** de lignes entières de 512 jetons au plus ; pour chaque morceau, le témoin lit
`<chemin> chemin <msg> demande <code> morceau <edit>` et écrit des **éditions** `<old> lignes d'avant <new> lignes d'après </e>`, puis
`<fin>` (un morceau à ne pas toucher : `<fin>` seul). Fenêtre : 2 048 jetons par morceau, lus et écrits (chemin ≤ 24, demande ≤ 64,
morceau ≤ 512). Une édition est posée sur le texte d'avant là où son ancien commence une ligne, après la précédente du même morceau.
Exemple réel (la tâche `paramètre:poc/code_python/analyseur.py:nouvelle_portee`), une des 6 éditions de référence :
`<old>    def nouvelle_portee(self, calque: int, sorte: str, nom: str, parent: Portee | None) -> Portee:\n<new>    def
nouvelle_portee(self, calque: int, sorte: str, nom: str, parent: Portee | None, *, strict) -> Portee:\n</e>`.

### 0.4 — Le texte d'après (la cible du témoin)

- **paramètre, renommage, remplacement, nom mort** : le solveur écrit à la main (`reflexion/solveurs.py`, `recherche.py`, gel `43544ba`)
  est rejoué dans l'environnement gelé, et chaque fichier touché est rendu par takalaya à travers la version (`render_source`) — le texte
  même que le juge du pilote relit. **Vérifié** : les actions du solveur rejoué sont celles enregistrées dans le jeu v2, tâche par tâche
  (chiffre au §2) ; le rendu ne touche que les lignes modifiées (exemple ci-dessus : 6 lignes changent sur 470).
- **faute, ordre** : le texte d'origine de l'instantané (la faute, ou l'échange d'arguments, retiré).
- **Les éditions de référence** (`editions.editions_de_reference`, sans changement) redonnent le texte d'après octet pour octet (chiffre
  au §2).

### 0.5 — Le juge (celui du pilote) et les mesures du témoin

Le pilote est jugé par `pilote/code_boucle.episode` : une tâche est **réussie** quand les trois vérifications de la racine passent ET que
son issue est juste (`code_boucle.critere`). Le témoin est jugé par les MÊMES fonctions (`reflexion/controles.py` du gel `43544ba`),
appelées sur un environnement réduit (`mesurer_taches.EnvTexte`) qui leur rend le texte écrit par le témoin au lieu du texte que takalaya
rend à travers la version :
1. **le contrôle du but** — exemple, paramètre : `ast` relit chaque fichier ; la k-ième définition de `valeur_en_texte` doit avoir
   `strict` en mot-clé seul sans défaut, et chacun des 7 appels nommés `valeur_en_texte` doit passer `strict=False` exactement une fois ;
   renommage : `tokenize` relit le fichier, autant d'identifiants qu'avant, ceux des occurrences écrits `actifs_r`, les autres inchangés ;
   faute : les tests cassés par la faute repassent, aucun autre ne casse ; ordre : à chaque appel, les deux arguments aux places de la
   définition ;
2. **la compilation** de chaque fichier changé ;
3. **pytest** sur les fichiers de test de la tâche (`cibles_pytest`, 3 au plus), dans une copie de l'instantané où les fichiers produits
   sont posés : « ok » quand aucun test qui réussit sur le code juste n'échoue (même module takalaya des tests, même cache de verdicts) ;
4. **l'issue** : faute — la fonction changée est la fautive ET le fichier redevient le texte d'origine octet pour octet ; ordre — le
   texte d'origine ; nom mort — retiré si et seulement si le nom est mort. Pour le pilote, « la fonction changée » est celle qu'il rend
   « fait » ; pour le témoin, toutes les lignes qu'il change sont dans la fonction fautive. (Pour le contrôle d'ordre, les sites sont
   rangés par leur rang dans le fichier au lieu de leur id dans le monde modifié : les mêmes appels, vérifiés de la même façon.)

En plus, les mesures du protocole du témoin, par tâche : **arbre identique** (chaque fichier touché a l'arbre `ast` du texte d'après),
**texte identique** (à l'octet), **faible** (au moins un fichier changé, et tous compilent).

**Les références** : « **rien** » (le texte d'avant rendu tel quel) ; le **solveur** (verdicts du jeu v2 : 330 / 367, le chiffre du PLAN
§12.6) ; la **référence** (le texte d'après posé : le maximum que ce juge accorde) ; le **plafond de la forme** (les éditions de référence de
chaque morceau, sauf celles qui dépassent la fenêtre : le meilleur témoin possible dans cette forme) ; le **pilote** (`pilote-code-v2ocr-02m`,
0,41 M : verdicts repris de sa mesure, pas rejoués).

### 0.6 — L'entraînement, de zéro, et le train augmenté

Le train du jeu v2 compte **973 tâches** (paramètre 320, renommage 213, remplacement 117, faute 218, nom mort 78, ordre 27) : les fichiers
du train seulement (le partage du jeu se fait par fichier, sha256 du chemin : aucun fichier du dev ni du test n'est vu). Pour un modèle de
texte qui doit apprendre à recopier une ligne en y ajoutant `, strict=False`, c'est peu ; **le train est augmenté de 3 759 tâches** des
mêmes fabriques (`reflexion/taches.py`, `recherche.py`, sur les fichiers du train seulement), résolues par le même solveur (sans pytest,
contrôle et compilation seulement ; une tâche ratée n'entre pas — aucune ne l'a été) :
- **paramètre +952** : les 636 fonctions éligibles du train au lieu des 320 tirées par le jeu, et pour chacune un second nom de paramètre
  pris parmi ceux de la fabrique (`verbeux`, `mode_strict`, `drapeau_reflexion`) — pour que le nom soit lu dans la demande et non appris
  par cœur (`strict` est le nom de 384 des 430 tâches paramètre du jeu, `verbeux` des 46 autres) ;
- **renommage +2 500** : d'autres variables locales du train (10 731 éligibles, tirées par hachage) ;
- **remplacement +237** : toutes les fonctions éligibles du train ;
- **ordre +70** : `code_demonstrations.variantes_d_ordre` (la même fonction, deux autres appels échangés), 6 tirages ;
- faute et nom mort : rien (une faute n'entre dans le jeu que si un test la voit — 26 min de pytest par fabrique ; un nom mort demande le
  graphe des lecteurs).
Total : **4 732 tâches de train**. Deux tailles, le réseau du témoin (`temoin/reseau.py`, inchangé) : **0,41 M** (d 64, 3 couches,
412 224 paramètres avec le vocabulaire de 4 096 ; le pilote final : 411 840) et **2,1 M** (d 128, 8 couches, 2 110 720). Boucle
d'entraînement de `temoin/entrainer.py` (perte sur les seules éditions, AdamW, échauffement puis cosinus, bf16) ; arrêt sur la perte du
dev (les éditions de référence des 173 tâches de dev), patience 4.

## 1. Les chiffres bruts

**Le résultat.** Sur les 367 tâches (dev 173 + test 194), avec le juge du pilote :
- le **pilote** (0,41 M, takalaya) réussit **325** (dev 154, test 171) ;
- le **solveur** écrit à la main, **330** (dev 159, test 171 ; une faute du dev du pilote n'est pas dans le jeu enregistré : comptée ratée) ;
- « **ne rien changer** », **31** (dev 11, test 20) : ce sont les 31 noms vivants de la famille nom mort, où garder est la bonne décision ;
- le **témoin texte 0,41 M**, **31** (dev 11, test 20) : exactement les mêmes 31 noms vivants, et rien d'autre ;
- le **témoin texte 2,1 M**, **32** (dev 12, test 20) : les 31 noms vivants et **un** paramètre (`annees_anciennes_apres_le_sujet`, 1 appel) ;
- avec des calendriers plus longs (§1.2) : 0,41 M à 60 époques **31** ; 2,1 M à 40 époques **51** (dev 16, test 35 : paramètre 13,
  renommage 3, remplacement 4, plus les 31 noms vivants) ; 2,1 M à 100 époques **41** (dev 16, test 25 : paramètre 6, renommage 1,
  remplacement 2, faute 1) ;
- le **texte d'après posé** et le **plafond de la forme** : 367 (le juge accepte la cible, et la forme de sortie du témoin peut l'écrire).

Hors des noms vivants, **le pilote réussit 294 tâches sur 336, le témoin 0 (0,41 M, 30 ou 60 époques), 1 (2,1 M, 20 époques), 20
(2,1 M, 40 époques) et 10 (2,1 M, 100 époques)**. Les témoins « 0,41 M » et « 2,1 M » sans précision sont ceux du calendrier court (30 et 20 époques). Le témoin n'est pas limité par sa
forme de sortie (plafond 367) ni par la place (aucune édition de référence ne dépasse la fenêtre) : il écrit des éditions, mais pas les
bonnes, ou pas toutes. Deux générations complètes donnent des sorties identiques tâche par tâche (367 / 367 pour chaque taille).

**Par famille** (réussies au juge du pilote / tâches) :

**dev**

| système | paramètre | renommage | remplacement | faute | nom mort | ordre | toutes |
|---|---|---|---|---|---|---|---|
| pilote 0,41 M | 58 / 58 | 41 / 41 | 12 / 12 | 24 / 41 | 12 / 12 | 7 / 9 | **154 / 173** |
| solveur (plafond) | 58 / 58 | 41 / 41 | 12 / 12 | 27 / 41 | 12 / 12 | 9 / 9 | 159 / 173 |
| rien | 0 / 58 | 0 / 41 | 0 / 12 | 0 / 41 | 11 / 12 | 0 / 9 | 11 / 173 |
| témoin 0,41 M | 0 / 58 | 0 / 41 | 0 / 12 | 0 / 41 | 11 / 12 | 0 / 9 | **11 / 173** |
| témoin 2,1 M | 1 / 58 | 0 / 41 | 0 / 12 | 0 / 41 | 11 / 12 | 0 / 9 | **12 / 173** |
| témoin 0,41 M, 60 époques | 0 / 58 | 0 / 41 | 0 / 12 | 0 / 41 | 11 / 12 | 0 / 9 | 11 / 173 |
| témoin 2,1 M, 40 époques | 3 / 58 | 1 / 41 | 1 / 12 | 0 / 41 | 11 / 12 | 0 / 9 | **16 / 173** |
| témoin 2,1 M, 100 époques | 3 / 58 | 0 / 41 | 1 / 12 | 1 / 41 | 11 / 12 | 0 / 9 | 16 / 173 |
| texte d'après posé | 58 / 58 | 41 / 41 | 12 / 12 | 41 / 41 | 12 / 12 | 9 / 9 | 173 / 173 |

**test**

| système | paramètre | renommage | remplacement | faute | nom mort | ordre | toutes |
|---|---|---|---|---|---|---|---|
| pilote 0,41 M | 52 / 52 | 46 / 46 | 21 / 21 | 19 / 41 | 28 / 28 | 5 / 6 | **171 / 194** |
| solveur (plafond) | 52 / 52 | 46 / 46 | 21 / 21 | 18 / 41 | 28 / 28 | 6 / 6 | 171 / 194 |
| rien | 0 / 52 | 0 / 46 | 0 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | 20 / 194 |
| témoin 0,41 M | 0 / 52 | 0 / 46 | 0 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | **20 / 194** |
| témoin 2,1 M | 0 / 52 | 0 / 46 | 0 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | **20 / 194** |
| témoin 0,41 M, 60 époques | 0 / 52 | 0 / 46 | 0 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | 20 / 194 |
| témoin 2,1 M, 40 époques | 10 / 52 | 2 / 46 | 3 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | **35 / 194** |
| témoin 2,1 M, 100 époques | 3 / 52 | 1 / 46 | 1 / 21 | 0 / 41 | 20 / 28 | 0 / 6 | 25 / 194 |
| texte d'après posé | 52 / 52 | 46 / 46 | 21 / 21 | 41 / 41 | 28 / 28 | 6 / 6 | 194 / 194 |

(Le plafond de la forme donne les mêmes chiffres que le texte d'après posé : 173 / 173 et 194 / 194.)

**Les autres critères, toutes familles** (tâches ; « contrôle » = le contrôle du but de la tâche passe ; « pytest » = aucun test qui
passait ne casse ; « arbre » = chaque fichier a l'arbre `ast` du texte d'après ; « faible » = au moins un fichier changé et tous
compilent ; « compile » = tous compilent ; « changé » = au moins un fichier changé) :

| système | côté | contrôle | pytest | arbre | texte identique | faible | compile | changé |
|---|---|---|---|---|---|---|---|---|
| pilote 0,41 M | dev | 157 | 158 | — | — | — | — | — |
| rien | dev | 12 | 126 | 11 | 11 | 0 | 173 | 0 |
| témoin 0,41 M | dev | 12 | 86 | 11 | 11 | 37 | 151 | 59 |
| témoin 2,1 M | dev | 13 | 98 | 12 | 12 | 41 | 168 | 46 |
| témoin 0,41 M, 60 ép. | dev | 12 | 93 | 11 | 11 | 17 | 146 | 44 |
| témoin 2,1 M, 40 ép. | dev | 20 | 56 | 14 | 14 | 67 | 148 | 92 |
| témoin 2,1 M, 100 ép. | dev | 18 | 62 | 15 | 15 | 65 | 143 | 95 |
| pilote 0,41 M | test | 175 | 175 | — | — | — | — | — |
| rien | test | 28 | 151 | 20 | 20 | 0 | 194 | 0 |
| témoin 0,41 M | test | 28 | 116 | 20 | 20 | 41 | 183 | 52 |
| témoin 2,1 M | test | 28 | 133 | 20 | 20 | 51 | 187 | 58 |
| témoin 0,41 M, 60 ép. | test | 28 | 124 | 19 | 19 | 33 | 175 | 52 |
| témoin 2,1 M, 40 ép. | test | 45 | 91 | 34 | 34 | 77 | 172 | 99 |
| témoin 2,1 M, 100 ép. | test | 34 | 92 | 25 | 25 | 60 | 163 | 91 |

« pytest » est vert pour « rien » sur 126 + 151 tâches parce que les tests visés ne voient pas qu'un paramètre manque : un test qui
passait avant passe encore quand rien ne change ; seuls les tests des fautes et des ordres échouent sur le texte d'avant. Le témoin fait
MOINS bien que « rien » sur ce critère (86 contre 126 au dev) : ses éditions cassent des tests.

### 1.1 — Ce qu'on lit

- **Le témoin écrit peu et au mauvais endroit.** 2,1 M, les 58 paramètres du dev : 39 échouent parce que la définition n'a pas le
  paramètre (« def valeur_en_texte l. 49 n'a pas le paramètre mot-clé seul « strict » » ; 22 sans rien changer, 17 en ne changeant que
  des appels), 16 ont la définition juste mais oublient des appels (« 1 sur 4 », « 16 sur 20 »), 2 ne s'analysent plus, 1 réussit.
  Sur 7 379 morceaux des paramètres, il écrit 135 éditions qui se posent et 55 dont l'ancien est introuvable (une ligne mal recopiée).
- **Le renommage, que le pilote réussit 87 / 87, le témoin ne le tente presque pas** : 3 tâches changées sur 87 (2,1 M), 0 (0,41 M). Un
  renommage demande de réécrire chaque ligne où le nom apparaît dans UNE fonction, et pas ailleurs ; le témoin, morceau par morceau,
  apprend surtout à ne rien écrire (les morceaux où le nom apparaît sans édition sont gardés au jeu pour cela).
- **Faute et ordre : 0.** La faute demande de trouver UNE ligne fautive parmi ~35 morceaux sans autre indice que le nom d'un test ; le
  témoin 2,1 M change 17 des 82 fichiers fautifs, jamais la bonne ligne. Le pilote, lui, lance les tests, lit la trace et essaie des
  corrections (43 / 82, le solveur 45).
- **Site par site** (chaque site vérifié seul par la fonction de contrôle du juge, `controles.controle_sites`, sur le texte produit) :
  le témoin 2,1 M écrit juste **13 des 594 appels** des 110 paramètres et **32 des 110 définitions** ; 1 des 321 occurrences des 87
  renommages ; 1 des 88 appels et 5 des 33 enveloppes des remplacements. Le 0,41 M : 1 appel, 12 définitions, 0 occurrence, 0 appel, 3
  enveloppes. Le pilote, lui, réussit les 110 + 87 + 33 tâches entières.
- **Ce n'est pas un défaut de généralisation : le témoin ne refait même pas ses tâches d'entraînement.** Sur 120 tâches du train du jeu
  (paramètre 64, renommage 43, remplacement 13, tirées une sur huit ; contrôle du but seulement), le 0,41 M en réussit 0 et le 2,1 M 3.
  Le pilote, sur les 973 tâches du train, en réussit 915 (§15.5). Ce qui manque au témoin est d'écrire juste, morceau par morceau, ce
  qu'il a pourtant vu : au jeton près, son dev « forcé par l'enseignant » est à 92,6 % (0,41 M) et 94,8 % (2,1 M) — une ligne de 50 jetons
  recopiée à 94,8 % par jeton, si les erreurs étaient indépendantes, serait juste une fois sur 14 (0,948⁵⁰ = 0,069).
- **La taille aide à peine** : 0,41 M → 2,1 M, 31 → 32 ; « compile » 151 → 168, « pytest » 86 → 98 au dev : le plus gros casse moins, il
  ne réussit pas plus.

### 1.2 — Les calendriers longs : le 2,1 M progresse, le 0,41 M non

Les deux premiers témoins se sont arrêtés quand la perte du dev baissait encore. Deux calendriers longs, sans arrêt anticipé (même jeu,
même recette, cosinus sur toute la durée) :
- **0,41 M, 60 époques** (`temoin-taches-04m-long60`, 28 min) : perte du dev 0,412 → **0,357**, jetons justes 92,6 → 93,0 % ; **31 / 367**
  (dev 11, test 20), toujours les seuls noms vivants ; site par site : 5 appels justes sur 594, 2 définitions sur 110, 8 enveloppes sur 33.
  (Un essai à 80 époques avec patience 8 s'est arrêté à l'époque 33, perte 0,64 : non mesuré.)
- **2,1 M, 40 époques** (`temoin-taches-2m-long`, 35 min, le meilleur témoin) : perte du dev 0,281 → **0,189**, jetons justes 94,8 → **96,8 %** ; **51 / 367**
  (dev 16, test 35) : paramètre **13 / 110** (dev 3, test 10), renommage **3 / 87**, remplacement **4 / 33**, faute 0 / 82, ordre 0 / 15,
  nom mort 31 / 40 (toujours les vivants). Site par site : **189 appels justes sur 594**, **80 définitions sur 110**, 59 occurrences
  renommées sur 321, 33 appels remplacés sur 88, 7 enveloppes sur 33. En contrepartie, il casse plus : pytest vert 56 / 173 au dev
  (« rien » : 126).
- **2,1 M, 100 époques** (`temoin-taches-2m-long100`, 60 min, sans arrêt anticipé, meilleur dev à l'époque 91) : perte du dev **0,202**
  (moins bien qu'à 40 époques : la perte du train descend à 0,087, celle du dev remonte) ; **41 / 367** (dev 16, test 25) : paramètre 6,
  renommage 1, remplacement 2, **faute 1** (`faute:poc/ingestion/entites.py:nettoyer_alias:718` : le témoin remet `morceaux[0] in
  abreviations` à la place de `not in`, le texte d'origine exact ; les 4 tests cassés repassent), nom mort 31. Site par site : 111 appels
  sur 594, 72 définitions sur 110, 38 occurrences sur 321, 13 appels remplacés sur 88, 11 enveloppes sur 33. Plus long n'est pas mieux :
  le témoin texte plafonne vers 50 réussites sur 367.

**La réussite du témoin chute avec le nombre de sites ; celle du pilote non.** Témoin 2,1 M (40 époques), paramètre, par nombre d'appels
N : N = 1, **4 / 15** ; N = 2 ou 3, **8 / 34** ; N = 4 à 7, **1 / 38** ; N ≥ 8, **0 / 23**. Remplacement : N = 1, 4 / 15 ; N ≥ 2, 0 / 18.
Renommage : les 3 réussites sont des variables de module (`PONCTUATION`, `VERBES_MARIAGE`, `ORIGINES_JUSTE`, sur 46) ; **0 des 41 variables
locales** — renommer une variable locale demande de ne pas toucher les variables du même nom des autres fonctions, ce que le témoin, qui
lit un morceau à la fois, ne voit pas. Le pilote réussit 110 / 110 paramètres de N = 1 à 30 (§12.6 : la fenêtre ne grandit pas avec N,
une sous-tâche par site) : chaque site raté par le témoin multiplie la probabilité d'échec ; une sous-tâche contrôlée par site ne le fait
pas.

**Sur les tâches vues à l'entraînement** (les 120 tâches du train du §1.1, contrôle du but seulement) : 2,1 M à 40 époques, **40 / 120**
(paramètre 29 / 64, renommage 5 / 43, remplacement 6 / 13) ; 0,41 M à 60 époques, 0 / 120. Le 2,1 M commence à refaire ce qu'il a vu, et
fait bien moins sur ce qu'il n'a pas vu (paramètre : 29 / 64 au train, 13 / 110 au dev + test).

## 2. Trois sorties réelles du témoin 2,1 M (calendrier court, 20 époques), lues

1. **La seule réussite hors des noms vivants** — dev, `paramètre:poc/ingestion/dates.py:annees_anciennes_apres_le_sujet`. Demande :
   « Add keyword-only parameter `strict` (no default) to `annees_anciennes_apres_le_sujet` and pass `strict=False` at every call. Defined
   in poc/ingestion/dates.py. » Un fichier, 34 morceaux, une définition et UN appel. Le témoin écrit 152 jetons, deux éditions, toutes deux
   posées, identiques à la référence :

       morceau 3  <old>def annees_anciennes_apres_le_sujet(mots: list[Mot], pris: set[int]) -> list[int]:\n
                  <new>def annees_anciennes_apres_le_sujet(mots: list[Mot], pris: set[int], *, strict) -> list[int]:\n
       morceau 15 <old>        for i in annees_anciennes_apres_le_sujet(mots, pris):\n
                  <new>        for i in annees_anciennes_apres_le_sujet(mots, pris, strict=False):\n

   et `<fin>` seul sur les 32 autres morceaux. Juge : contrôle « 1 appels justes », compilation, pytest (« réussi 11, échoué 1, sauté 8 » :
   le test qui échoue échouait déjà sur le code d'origine). C'est la forme que le témoin a apprise : la recopie d'une ligne avec un ajout à
   la fin des arguments.
2. **La définition juste, un appel oublié** — dev, `paramètre:poc/ingestion/entites.py:cas_de_coreference`, 4 appels dans 2 fichiers
   (134 morceaux). Le témoin écrit 3 éditions justes : la définition (`def cas_de_coreference(*, strict) -> set[str]:`), l'appel de
   `entites.py` l. 1503, et la ligne de `vers_takalaya.py` l. 373 qui contient DEUX appels (`cas_de_coreference(strict=False) if …
   else cas_de_coreference(strict=False) - {"prenom"}`, juste). Il écrit `<fin>` sur le morceau de `vers_takalaya.py` qui contient
   l'appel de la l. 403, au milieu d'une ligne de 130 caractères (`prenoms = prenoms_du_titre(bruts, titre) if titre and
   correction_active("prenom_du_titre") and "prenom" in cas_de_coreference() else set()`). Juge : contrôle « 1 sur 4 : #214854 l. 403 ».
   Le pilote, lui, obtient la liste des 4 sites par `appelants #f` (takalaya suit les liens `appelle`) et ouvre une sous-tâche par site :
   il ne peut pas en oublier un sans que le contrôle de la racine le nomme.
3. **Une faute : une comparaison inversée, ailleurs** — test, `faute:poc/ingestion/regles/parente.py:_nom_propre:157`. La faute injectée
   est à la l. 157 : la fabrique a inversé `!=` en `==` (`if m.categorie == "PROPN" or est_date(m.base) …` ; la référence remet
   `m.categorie != "PROPN"`).
   Le témoin, sur 51 morceaux, écrit une seule édition, au morceau 38 :

       <old>        if mots[prep].base != "of":\n
       <new>        if mots[prep].base == "of":\n

   Il a appris la forme des fautes de la fabrique (un opérateur inversé) mais pas le site : il inverse une autre comparaison, qui casse
   4 tests de plus (« 4 sur 4 échouent encore » ; pytest : « réussi 24, échoué 4 »). Rien, dans le texte d'un seul fichier et le nom d'un
   test, ne désigne la l. 157 ; le pilote, comme le solveur qu'il imite (PLAN §11.2.1), lance le test, met en file les fonctions que la
   trace de l'échec et le graphe d'appels nomment, et dans chacune essaie les inversions une par une (au plus 25), en rembobinant celles
   qui ne font pas passer le test.

## 3. Les commits les plus simples (mesures déjà faites, rien n'est rejoué)

**De quoi on parle.** Une **valeur neuve** d'un commit est un texte que le fichier d'après contient et qu'il faut écrire : un nom
(`perte_recompense`), un littéral (`'1.0.0.dev4'`), un nom de module. La mesure de couverture du pilote (`pilote/code_texte.py`,
`classer_valeur`) range chaque valeur neuve des opérations de référence d'un fichier dans une de quatre catégories : « a1 message » (un
mot du message tel quel), « a1 fichier » (un identifiant ou un littéral du fichier d'avant tel quel), « a2 composition » (2 ou 3 de ces
morceaux joints par `_` ou `.`, ou une chaîne dont le corps est un morceau), « b jetons » (rien de cela : il faut l'écrire lettre à
lettre). Un fichier est **simple strict** quand toutes ses valeurs neuves sont « a1 » (la demande de l'utilisateur : « toutes les valeurs
neuves apparaissent dans le message ou dans le fichier d'avant ») ; **simple** quand elles sont « a1 » ou « a2 ». Deux exemples réels (CommitPackFT test) : `EnTeQuAk/django-orm`, `__init__.py`, « Increment
version to candidate 9 » — la seule valeur neuve est le littéral `9`, un mot du message : simple strict ; `albert12132/templar`,
`setup.py`, « Change version to 1.0.0.dev4; not ready for official release yet » — la valeur neuve `'1.0.0.dev4'` n'est pas un mot du
message pour cette mesure (le découpage en mots coupe aux points) : « b jetons », le fichier n'est pas simple. Un fichier sans valeur neuve (des lignes retirées, déplacées,
ou seulement des commentaires) est simple : c'est pourquoi on compte aussi, à part, les fichiers dont **l'arbre `ast` change** (sinon
« ne rien changer » réussit au critère « arbre identique »).

Mesure : `cd poc && ./lancer.sh ../.venv/bin/python -m temoin.mesurer_taches --commits-simples` →
`poc/data/mesures/temoin-taches.commits-simples.json`. Les systèmes sont lus dans les mesures existantes : témoins
`temoin.sorties-*.jsonl` (rapport du témoin) ; pilote `pilote.commits-*.trajectoires.pkl` (0,45 M = « 02m », 2,2 M = « 2m », rapport
du pilote sur les commits). Seuls les fichiers mesurés par TOUS les systèmes comptent (le témoin a écarté 143 fichiers de Python 2 et 31
doublons du train du test de CommitPackFT : 1 718 fichiers communs).

**Combien de fichiers sont simples** : Cortex — 4 fichiers simples stricts sur 331 (dev 2 / 172, test 2 / 159), 7 simples ; **aucun commit
de Cortex n'a tous ses fichiers simples** (0 / 100) : il n'y a pas de commit simple de Cortex sur lequel lancer pytest. CommitPackFT test —
344 simples stricts sur 1 755 (335 mesurés par tous), 400 simples (389), dont 152 sans valeur neuve.

**Les chiffres** (fichiers ; « arbre » = arbre `ast` identique au texte d'après ; « texte » = texte identique à l'octet ; « faible » =
changé et compile) :

| système | Cortex simples stricts (4) : arbre / texte / faible | Cortex simples (7) | CommitPackFT test simples stricts (335) | … dont l'arbre change (310) | CommitPackFT test simples, l'arbre change (363) | CommitPackFT test, tous (1 718) |
|---|---|---|---|---|---|---|
| rien | 0 / 0 / 0 | 0 / 0 / 0 | 25 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 53 / 0 / 0 |
| voisin (diff copié) | 0 / 0 / 1 | 0 / 0 / 1 | 24 / 0 / 24 | 0 / 0 / 20 | 0 / 0 / 23 | 56 / 4 / 132 |
| témoin 0,41 M | 0 / 0 / 1 | 0 / 0 / 2 | 18 / 0 / 98 | 0 / 0 / 91 | 0 / 0 / 111 | 36 / 6 / 622 |
| témoin 2,1 M | 0 / 0 / 2 | 0 / 0 / 4 | 9 / 3 / 205 | **3 / 3** / 186 | **3 / 3** / 212 | 34 / 14 / 1 063 |
| témoin 33,6 M | 0 / 0 / 1 | 0 / 0 / 3 | 12 / 2 / 174 | **2 / 2** / 160 | **5 / 3** / 188 | 41 / 13 / 953 |
| pilote 0,45 M | 0 / 0 / 2 | 0 / 0 / 4 | 4 / 0 / 223 | 0 / 0 / 203 | 0 / 0 / 233 | 10 / 0 / 1 108 |
| pilote 2,2 M | 0 / 0 / 4 | 0 / 0 / 7 | 1 / 0 / 281 | 0 / 0 / 258 | 0 / 0 / 291 | 4 / 0 / 1 378 |
| plafond (texte d'après) | 4 / 4 / 4 | 7 / 7 / 7 | 335 / 335 / 335 | 310 | 363 | 1 718 |

**Ce qu'on lit.** Sur les commits simples, ni le pilote ni le témoin ne font mieux qu'ailleurs : sur Cortex, 0 partout (4 et 7 fichiers) ;
sur CommitPackFT test, quand l'arbre change, le témoin 2,1 M écrit 3 fichiers justes sur 310 (`VERSION = (0, 2, 0)` → `(0, 2, 1)` pour
« Set new developer version 0.2.1 » ; `'candidate', 8` → `'candidate', 9` pour « Increment version to candidate 9 » ; une ligne de
classifieur retirée pour « Remove trove classifier for python 3.5 ») et le 33,6 M 2 (`logging.DEBUG` → `logging.INFO` pour « Set default
logging level to INFO », une ligne `package_data` retirée), le pilote 0 (ses 3 réussites
non triviales du rapport du pilote sont au **dev** de CommitPackFT, que le témoin n'a pas mesuré : `b5a049b`, `3073a03`, `eea8431`, des
numéros de version et un nom de paquet de `setup.py`). Les « arbre identique » de « rien » (25, 53) sont des commits qui ne changent que des
commentaires ; les témoins et le pilote en perdent une partie en changeant ces fichiers. **Cette mesure ne sépare toujours pas
takalaya du texte** : 3 contre 0 sur 310 fichiers, c'est l'ordre de grandeur du bruit, et le pilote n'a jamais vu de commit au train
alors que le témoin a vu 35 513 fichiers de CommitPackFT.

## 4. Le journal du travail

### 4.1 — 15 h 53, l'état de départ ; le jeu retrouvé

Machine : 36 Go disponibles, carte libre (246 Mo), charge 12 (trois autres agents : renforcement et entraînement du pilote, sur le
processeur). Le chiffre 325 / 367 est celui de `pilote.code-v2ocr-02m.boucle.dev-test.json` (dev 154 / 173, test 171 / 194) ; ses 367 ids
sont les tâches de base, hors commits, que rend `code_demonstrations.preparer("v2")` ; 366 sont dans le jeu v2 enregistré, la 367ᵉ
(`faute:poc/ingestion/lecteur.py:entree_du_jeu:248`) est dans la fabrique des fautes gardée (`data/jeux/pilote/code-v2/taches_de_recherche.pkl`)
— le jeu enregistré et la fabrique gardée diffèrent de quelques fautes (dev 43 / 41, test 40 / 41) ; le témoin prend la liste du pilote.

### 4.2 — L'extraction (16 h 20 → 16 h 41)

`./lancer.sh ../.venv/bin/python -m temoin.taches extraire --processus 8` : préparation du monde gelé 148 s, fabrique des tâches
augmentées 14 min (gardée dans `data/jeux/temoin-taches/taches_augmentees.pkl`), 5 099 tâches extraites en 6 min (un processus par tâche,
8 à la fois). Bilan (`data/jeux/temoin-taches/taches.resume.json`) :
- les 1 340 tâches du jeu (train 973, dev 173, test 194) ; **les actions du solveur rejoué sont celles du jeu v2 pour 998 tâches sur 998
  comparées** (les fautes et les ordres ne sont pas rejoués : leur texte d'après est le texte d'origine) ; le solveur réussit 997 / 998 ;
- **3 759 tâches de train ajoutées** (§0.6) : paramètre 952, renommage 2 500, remplacement 237, ordre 70 ; le solveur réussit les 3 689 qu'il
  joue (0 écartée) ;
- le juge sur les références (`--systemes rien reference plafond-forme`, 159 s) : **rien 31 / 367** (les 31 noms vivants : garder est la
  bonne décision), **référence 367 / 367**, **plafond de la forme 367 / 367** (aucune édition de référence ne dépasse la fenêtre : les
  modifications de ces tâches sont courtes). Le juge accepte donc tous les textes d'après et refuse « ne rien changer » partout où il faut
  écrire.

### 4.3 — Le jeu d'entraînement (16 h 42 → 16 h 49)

Tokeniseur : BPE au niveau de l'octet, 4 096 jetons (la recette du témoin), appris sur le train seul (demandes, fichiers d'avant et
d'après des 4 732 tâches de train). Un premier jeu gardait tous les morceaux : 655 574 exemples dont **635 182 sans édition (97 %)**,
182 M de jetons par époque. Gardé : chaque morceau avec édition ; un morceau sans édition s'il contient un nom de la demande (exemple :
une autre fonction qui a aussi une variable `actifs`, à ne pas renommer) ; les autres sans édition, 5 % tirés par hachage. Jeu final :
**train 162 659 exemples (20 392 avec édition, 142 267 sans), 49,2 M jetons, 1,96 M jetons de sortie ; dev 6 413 exemples**. Un premier
gabarit de demande, plus bavard, dépassait 64 jetons pour 702 tâches (tous les remplacements) ; le gabarit final met l'essentiel en tête :
les 591 demandes encore coupées ne perdent que leur fin (« Defined in <chemin> » pour 226 paramètres, « everywhere, imported alongside »
pour les remplacements).

### 4.4 — Les entraînements et les mesures (16 h 50 → 19 h 45)

- 16 h 50 : 0,41 M (30 époques, arrêt à l'époque 29, meilleure 25 : perte du dev 0,412, 13,5 min) et 2,1 M (20 époques, 17 min : perte
  0,281, jetons justes 94,8 %) en parallèle sur la carte (fraction 0,35 chacun). Mesures : génération 291 s et 301 s (17 720 morceaux par
  passe), jugement avec pytest ~ 80 s (8 pytest à la fois) ; deux passes identiques.
- 17 h 16 : deux calendriers plus longs avec arrêt anticipé (patience 8) : le 0,41 M à 80 époques s'arrête à l'époque 33 (perte 0,64 :
  le taux reste haut trop longtemps), non mesuré ; le 2,1 M à 60 époques est arrêté à la main à l'époque 20 (en retard sur le calendrier
  court). Relancés SANS arrêt anticipé : 0,41 M à 60 époques, 2,1 M à 40 époques (35 min) ; puis 2,1 M à 100 époques (60 min, seul sur la
  carte).
- Une boucle d'attente `while pgrep -f "temoin.taches entrainer"` lancée en arrière-plan se reconnaissait elle-même (le motif est dans sa
  propre ligne de commande) et ne finissait pas : arrêtée par son pid ; les attentes suivantes suivent le pid du processus attendu.
- Sur 120 tâches du train (contrôle seulement) : 0,41 M 0 et 0 ; 2,1 M court 3, 40 époques 40.

## 5. Ce qui reste

1. **Un témoin qui a les tests** : ici le témoin écrit en un coup, sans exécuter quoi que ce soit ; le pilote lance les tests pendant la
   tâche, lit la trace et rembobine. Un témoin texte qui pourrait relancer pytest et réécrire (une boucle « écrire, tester, corriger » en
   texte) serait la comparaison suivante, surtout pour la faute (43 / 82 pour le pilote, 0 ici).
2. **Plus gros** : le 33,6 M du rapport du témoin n'est pas entraîné sur ces tâches (la demande ne le demandait pas). Plus longtemps ne
   suffit pas (§1.2 : 2,1 M, 20 → 40 → 100 époques : 32 → 51 → 41) ; un modèle plus gros recopierait mieux les lignes, mais la chute avec
   le nombre de sites (§1.2) et la faute demandent autre chose que de la recopie.
3. **Le témoin ne voit qu'un morceau à la fois** : la définition et les appels d'une fonction sont dans des morceaux différents (souvent
   des fichiers différents) ; un témoin qui lirait le fichier entier, ou une liste de sites donnée par un outil (`grep`), serait plus
   juste pour lui — mais cet outil est précisément ce que takalaya donne au pilote (`appelants`, `lecteurs`).
4. **Les commits** : aucune mesure ne sépare encore les deux systèmes sur les vrais commits (0 partout, y compris sur les commits simples
   de Cortex : 4 fichiers, 0 commit entier).

## 6. Commits (dépôt Cortex)

21d046d (pas 1 : extraction, juge, commits simples) · 0aeb129 (pas 2 : témoins 0,41 M et 2,1 M mesurés) · fa68d33 (PLAN §18, site par
site) · d0ffb7c (`--sites`) · eb9e6f0 (tâches du train) · bba9323, 46f19b3, et le commit de ce rapport final (calendriers longs).
