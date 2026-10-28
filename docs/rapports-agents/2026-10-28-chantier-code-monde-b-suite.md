# Chantier du code, monde B — suite : commentaires et lignes vides, style, cas non traités (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement. Suite de `2026-10-28-chantier-code-monde-b.md` (étapes 1 à 4). Le détail
est dans `docs/PLAN-AGENT.md` §11.6 à §11.9 ; les décisions de takalaya, **D106 à D108**, dans `takalaya/SPECS-A-CADRER.md` partie 16
(D103 à D105 sont ceux du plan d'optimisation, pris pendant ce travail : les miennes ont été renumérotées).

**De quoi on parle.** En monde B, le modèle n'écrit pas de texte : il écrit des opérations sur des nœuds (« crée un `paramètre`, range-le
en `paramètre#2` d'`est_date` ») et takalaya écrit le texte par une **règle de rendu** (un gabarit par type, en données dans
`poc/code_python/schema.py`). Le jeu de modifications (les 100 commits de Cortex, « git », et CommitPackFT) mesure trois niveaux : **par
les seules règles** (les opérations suffisent à redonner le texte d'après, octet pour octet), **avec les textes des nœuds neufs**, **avec
la mise en forme** (des nœuds existants reçoivent leur texte d'après, jusqu'au fichier entier). Avant ce travail, aucun gabarit n'écrivait
les commentaires ni les lignes vides.

## 1. Les chiffres bruts (avant → après, style `unparse`)

| mesure | avant | après |
|---|---|---|
| CommitPackFT : fichiers rejoués par les seules règles | 14 609 / 35 094 (41,6 %) | **22 213 / 35 094 (63,3 %)** |
| CommitPackFT : avec textes des nœuds neufs / avec mise en forme | 6 052 / 14 070 | 5 053 / 7 828 |
| CommitPackFT : erreurs | 363 | **0** |
| CommitPackFT : fichiers à texte entier donné | 8 502 (7,9 Mo) | **1 853 (1,8 Mo)** |
| CommitPackFT : octets de texte donnés / octets d'après | 17,4 / 32,1 Mo | **9,5 / 32,5 Mo** |
| git : fichiers rejoués par les seules règles | 23 / 331 | **67 / 331** |
| git : avec textes des nœuds neufs / avec mise en forme | 114 / 194 | 57 / 207 |
| git : fichiers à texte entier donné | 111 (4,3 Mo) | **9 (0,34 Mo)** |
| git : octets de texte donnés | 6,0 / 10,9 Mo | **2,4 / 10,9 Mo** |
| les deux jeux : chaque modification écrite en `<op>`, relue, rejouée par l'exécuteur en texte | 331 + 34 731 | **331 + 35 094** |
| poc/ écrit par les seules règles : lignes perdues | 14 361 / 55 950 (25,7 %) | **9 232 / 66 284 (13,9 %)** |
| … dont lignes vides | 3 475 | **0** |
| … dont commentaires seuls | 1 866 | **103** (dans une expression sur plusieurs lignes) |
| … dont instruction coupée sur plusieurs lignes (réécrite sur une) | (dans « autre ») | 6 031 |
| … dont autre (espaces, parenthèses) | 9 020 (avec les coupées) | 3 098 |
| poc/ : même arbre `ast` que l'original | 186 / 186 | **224 / 224** |
| poc/ : texte identique à l'original | — (127 / 186 identiques à `ast.unparse`) | 17 / 224 |
| `vers_v3.py` : aller-retour, portée, questions | 195 / 195, 0 désaccord, 300 / 300 | **224 / 224, 0 désaccord sur 145 410, 300 / 300** |
| portée des occurrences neuves (git, par les seules règles) | 0 / 836 (témoin) | **825 / 836** |
| portée des occurrences neuves (CommitPackFT) | — | **53 698 / 56 774 (94,6 %)** |

poc/ a grandi de 186 à 224 fichiers pendant la journée (d'autres agents) ; les jeux git et CommitPackFT portent sur les mêmes commits.
takalaya : `cargo test` 176 verts (16 ignorés), clippy 0 avec et sans `--features python`, `test_takalaya.py` 13 / 13 ; T11.34
(`occurrence_in`, 4,99 → 4,93 µs, médianes de trois passes) et T8.7 (le pli) en alternance avec `cb20779` : dans le bruit (charge 40 à
47). Cortex : `pytest -k code_python` 70 verts (52 avant).

**Un cas réel** (test « commentaires » de `differences.py`) : une fonction neuve

    def g(a):  # neuve
        # le calcul
        b = a + 1  # un de plus

        return b
        # fin

s'écrit par les seules opérations, octet pour octet : `corps#1` commentaire_de_fin « # neuve », `corps#2` commentaire « # le calcul »,
`corps#3` affectation, `corps#4` commentaire_de_fin « # un de plus », `corps#5` ligne_vide{lignes: 1}, `corps#6` renvoi, `corps#7`
commentaire « # fin » (la fonction s'étend jusqu'à lui).

## 2. Ce qui a été fait, avec son cas

### 2.1 — Pas 1 : trois types de mise en forme, rangés dans le bloc (`analyseur.py`, `RangementDesBlocs`)

- **`commentaire`** : une ligne qui ne porte qu'un commentaire, élément du bloc à son rang ; gabarit `\n{attribut:texte}` ; `colonne`
  (ou `retrait`, une tabulation) s'il n'est pas à l'indentation du bloc. Exemple : `# colonne zéro` au début d'une ligne dans une
  fonction → `commentaire{texte: «# colonne zéro», colonne: 0}`.
- **`commentaire_de_fin`** : le commentaire d'une fin de ligne logique : l'élément qui suit l'instruction simple de la ligne (`x = 1  #
  un`), ou le premier élément du bloc ouvert par l'en-tête (`def f(a):  # la fonction`, `else:  # …`) ; gabarit `  {attribut:texte}`
  (deux espaces), `espaces: 3` sinon.
- **`ligne_vide{lignes: n}`** : une suite de lignes vides (`texte` si elles portent des blancs) ; son étendue est son texte (takalaya D107).

**À quel bloc va une ligne** : au plus profond bloc dont la région la contient ; après la dernière instruction d'un bloc (un commentaire
au bout d'une fonction), aussi aux blocs englobants jusqu'au premier où une instruction la suit ; un commentaire va au plus profond dont
l'indentation ne dépasse pas sa colonne, une ligne vide suit le commentaire qui vient après elle ; jamais de retour vers l'intérieur. Les
commentaires d'une expression sur plusieurs lignes et d'entre deux décorateurs restent des parties `commentaire#k` (103 lignes de poc/).

### 2.2 — Les lignes vides d'avant une définition : une donnée du style (takalaya D106)

Une définition (`def`, `class`) écrite par sa règle met devant elle les lignes vides du style, sauf si l'élément qui la précède est déjà
une `ligne_vide` ou un `commentaire`, ou si elle est la première du bloc : takalaya lit maintenant le voisin lui-même dans une condition de
gabarit (**D106** : `{?←~ligne_vide}`, `{?←}`, `{?←!}`). L'analyseur ne range une `ligne_vide` devant une définition que si elle diffère du
style, et `ligne_vide{lignes: 0}` (« aucune ici ») là où le style en mettrait une (`x = 4` / `def h(): pass`).

### 2.3 — Pas 2 : le style, deux jeux de données (question pour l'utilisateur, §4)

`schema.STYLES` : `unparse` (le défaut, inchangé) et `pep8`, sélection par `--style` (`analyseur`, `jeu_operations`) ou
`CORTEX_STYLE_PYTHON` ; `rendu_regles.py --styles unparse pep8 --commitpackft N` les compare sur un même instantané. Les chiffres : §4.

### 2.4 — Les défauts trouvés en chemin (tous corrigés, chacun avec son test)

1. **Lignes vides doublées** (commit `dcff5a6` de Cortex, `_triplet_champs` insérée entre deux fonctions : quatre lignes vides au lieu de
   deux). L'appariement prenait, entre deux `ligne_vide{lignes: 2}` identiques, la première libre : maintenant celle dont les voisins sont
   appariés ; une ligne vide déplacée garde ses blancs (D107) ; le niveau « textes des nœuds neufs » ne recopie plus devant une
   instruction les lignes vides déjà rangées en nœud.
2. **Un `for` écrit deux fois** (même commit, fonction `triplets`) : un `for` dont un appel intérieur change et dont le rang passe de
   `corps#14` à `corps#15` ; le `remplacer` venait avant les liens, takalaya reconstruisait le `for` (D78) en déplaçant le lien `corps#14`,
   puis `lier corps#15` liait l'ancien. Les `remplacer` viennent maintenant après les liens, et `délier` vise le nœud lié dans la base.
   Ce défaut existait avant ce travail.
3. `render_rules` retirait tous les sauts de tête : 799 fichiers d'après de CommitPackFT commencent par une ligne vide (D107 : un seul).
4. Lier puis délier dans la même étape laissait le lien : `version_set` est un compte exact (D107).
5. Un morceau de f-string collée sur plusieurs lignes écrivait des parenthèses dedans (`tests/test_execution.py`, le seul fichier de poc/
   dont l'arbre changeait) : `texte_fstring` passe avant `multiligne`.
6. Deux fonctions internes `compare` sorties au premier niveau : la seconde prenait le nom déjà pris par la première (CommitPackFT
   n° 41472) : un nom libre.

### 2.5 — Pas 3 : les cas non traités

**Les 363 erreurs de CommitPackFT** (toutes corrigées, `tests/test_code_python_erreurs.py`, un test par classe) :

| classe | nombre | cause | correction |
|---|---|---|---|
| « le nom X désigne déjà #N » | 308 | deux `def number` (`@property` puis `@number.setter`), ou `try: from m import f` / `except: def f(…)` : le symbole est une `variable`, `create_calque` dénotait aussi le nom | le calque prend son nom suivi de son octet |
| « nom de notion vide » | 24 | `from .. import api` au-delà de la racine des modules | le nom relatif garde ses points (`..`) |
| « lien réflexif » | 19 | `from subprocess import *` dans `canaryd/subprocess.py` (le dossier du script le fait désigner lui-même) | sauté, compté |
| `IndexError` | 7 | la marque U+FEFF : `ast` et `tokenize` comptent la ligne 1 sans elle | décalage de 3 octets sur la ligne 1 |
| `RecursionError` | 4 | `import json` dans `flask_apscheduler/json.py` ; `json.dumps` dans `dumps` bouclait | la profondeur suit la chaîne |
| `TokenError` | 1 | fins de ligne `\r` seules | rangé « non analysable » |

**Le `dans→` d'une fonction déplacée** : l'opération `déplacer` du jeu (`<op> déplacer #4123 dans=#3001 </op>`), takalaya **D108**
`version_move_calque` (le `dans→` et le nom passent au nouveau parent) ; 24 dans le jeu git, 332 dans CommitPackFT ; test : une méthode
sortie de sa classe a, après `fold_into`, le fichier pour parent et s'y résout.

**La portée des nœuds neufs** (`portee_neuve.py`, D108 `version_denote_in_calque` et `version_resolve_name`) : chaque nom neuf liant
reçoit son symbole (le paramètre, le nom importé, sinon une `variable`) dénoté dans son calque ; chaque nom neuf, son renvoi
`référence→` ; une lecture existante qu'une liaison neuve ombre est résolue de nouveau. Exemple (test) : `total = 0` / `def f():` /
`    return total` ; la version ajoute `total = 1` en tête de `f` : la lecture du `return`, qui visait le `total` du fichier, vise la
variable de `f`. Mesure : chaque modification rejouée par les seules règles, consolidée, chaque occurrence comparée à l'analyse du texte
d'après (même étendue ; symbole décrit par type, nom, chemin des calques) : git **825 / 836** neuves (témoin sans portée 0 / 836),
60 350 / 60 437 existantes ; CommitPackFT **53 698 / 56 774** neuves (94,6 %), 548 836 / 556 102 existantes (98,7 %), 316 lectures
existantes ombrées réécrites. Pour qu'un `isinstance` neuf trouve son natif, `python:natifs` contient tous les noms du module `builtins`.

**L'invalidation par dépendance** (`executeurs.py`, `invalider_par_dependance`) : quand une version change `f`, les types relevés chez
ses appelants, de proche en proche (`appelle→`), sont retirés. Sur poc/ (19 492 types relevés par la trace) : `strict` ajouté à
`est_date` retire 1 type sur son site, puis **1 975 par dépendance** dans 179 fonctions (distance 1 : 516 ; 2 : 995 ; 3 : 325 ; 4 : 121 ;
5 : 10 ; 6 : 8). Test : la chaîne `nettoyer` ← `lire` ← `main` (le type de `x.split()` dans `lire` vient de `nettoyer`).

## 3. Les décisions

- **D106** (takalaya) — une condition de gabarit lit le voisin lui-même (T11.40).
- **D107** (takalaya) — un nœud fait de blancs garde son texte et son étendue ; `render_alone` retire un seul saut de tête ;
  `version_set` est un compte exact (T11.41).
- **D108** (takalaya) — les noms d'une version : `version_denote_in_calque`, `version_move_calque`, `version_resolve_name` (les calques
  créés dans la version compris) ; à `fold_into`, écrits dans la portée (T11.42).
- Cortex (PLAN-AGENT §11.7 à §11.9) : trois types de `schéma:python`, famille `mise_en_forme` ; un bloc vise les instructions et la mise
  en forme ; `STYLES` ; l'opération `déplacer` ; `portee_neuve.py` ; `invalider_par_dependance` ; tous les natifs dans `python:natifs`.

## 4. Les questions pour l'utilisateur

**1. Le style (`🔸`).** Le style dit comment takalaya écrit un nœud NEUF du modèle (un nœud existant garde son texte) : (a) l'espace du
`=` d'un défaut annoté, (b) les lignes vides qu'une définition met devant elle. L'analyseur ne range une `ligne_vide` devant une
définition que si elle diffère du style : le style change aussi ce que le modèle doit écrire.
- **Monde `unparse`** (aujourd'hui) : le modèle écrit `strict` → takalaya rend `def est_date(base: str, strict: bool=False)` ; une
  fonction neuve de premier niveau a une ligne vide devant elle ; entre deux fonctions séparées par deux lignes vides, la base porte un
  nœud `ligne_vide{lignes: 2}`.
- **Monde `pep8`** : `def est_date(base: str, strict: bool = False)` ; deux lignes vides devant une fonction de premier niveau, une dans
  une classe ; entre deux fonctions de premier niveau, aucun nœud.

| mesure (même instantané, mêmes commits) | `unparse` | `pep8` |
|---|---|---|
| poc/ (224 fichiers, 66 284 lignes) : lignes que les règles ne redonnent pas | 9 232 | 8 806 |
| poc/ : nœuds `ligne_vide` | 3 901 | 1 846 |
| CommitPackFT (35 564 fichiers d'après) : identiques par les règles | 11 284 | 11 300 |
| CommitPackFT : lignes perdues / 1 129 615 | 265 906 | 265 872 |
| CommitPackFT : nœuds `ligne_vide` | 147 679 | 129 644 |
| jeu git : par les seules règles / textes / mise en forme | 67 / 57 / 207 | 70 / 137 / 124 |
| jeu git : `ligne_vide` créés par les opérations ; octets de texte donnés | 558 ; 2,38 Mo | 154 ; 1,88 Mo |
| jeu CommitPackFT : par les seules règles / 35 094 | 22 213 | 22 295 |
| jeu CommitPackFT : `ligne_vide` créés ; octets de texte ; fichiers entiers | 17 966 ; 9,53 Mo ; 1 853 | 16 243 ; 9,11 Mo ; 1 691 |

Lecture : sur le code de Cortex (écrit en PEP 8), `pep8` retire 2 055 nœuds de lignes vides et 426 lignes réécrites ; sur CommitPackFT
les deux sont presque égaux (peu d'annotations de type). Quel style takalaya doit-il écrire pour le code neuf ?

**2. La profondeur de l'invalidation par dépendance.** Changer un paramètre d'`est_date` retire aujourd'hui 1 975 types relevés (10 % des
19 492) dans 179 fonctions, jusqu'à la distance 6 du graphe d'appel ; à la distance 1, 516. Tout retirer est sûr mais oblige à retracer
souvent ; s'arrêter à 1 garde des types qui peuvent être faux. Quelle profondeur ?

## 5. Ce qui reste

- Ce que les règles ne redonnent pas encore : une instruction écrite sur plusieurs lignes (6 031 lignes de poc/) ; un élément ajouté à une
  liste écrite sur plusieurs lignes reçoit le séparateur du gabarit (`, `), pas celui de la source (`,\n            `) — piste : reprendre
  le séparateur de la source entre les deux éléments d'avant ; c'est l'essentiel des 207 fichiers git au niveau « mise en forme ».
- La portée : 3 076 occurrences neuves de CommitPackFT mal résolues (dont des natifs et des noms d'un `import *`), 7 266 existantes ; les
  modifications aux niveaux 2 et 3 ne se mesurent pas (un nœud qui reçoit un texte n'a pas de descendants situés après `fold_into`).
- La cible d'entraînement (l'entrée du modèle, la mesure par les tests) — PLAN-AGENT §11.6 point 3.
- Vitesse : `render_rules` des 224 fichiers de poc/ 1,51 s (charge ~45) ; l'étape 1 donnait 0,63 s pour 186 fichiers sous une charge de 15
  à 40, avec moins de nœuds : non mesuré en alternance.

## 6. Commits

- takalaya (branche `code`, poussée sur `main`) : `829e5f3` (D106), `aae831d` (D107), `9006677` (D108), `d280734` et `10e0778`
  (renumérotations), `982f975` (D108, calques de la version), `8176ef2` (roadmap 11, pas 14).
- Cortex : `6e546ed` (pas 1 à 3), puis le commit de cette version du rapport et de PLAN-AGENT §11.6 à §11.9.
