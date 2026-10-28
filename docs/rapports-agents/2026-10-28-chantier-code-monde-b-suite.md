# Chantier du code, monde B — suite : commentaires et lignes vides, style, cas non traités (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement. Suite de `2026-10-28-chantier-code-monde-b.md` (étapes 1 à 4). Le détail
est dans `docs/PLAN-AGENT.md` §11.7 à §11.9 ; les décisions de takalaya, D106 et D107, dans `takalaya/SPECS-A-CADRER.md` partie 16.
Rapport tenu au fil du travail (consigne de l'utilisateur) : ce fichier est commité à chaque pas.

**De quoi on parle.** En monde B, le modèle n'écrit pas de texte : il écrit des opérations sur des nœuds (« crée un `paramètre`, range-le
en `paramètre#2` d'`est_date` ») et takalaya écrit le texte par une **règle de rendu** (un gabarit par type, en données dans
`poc/code_python/schema.py`). Le jeu de modifications (les 100 commits de Cortex et CommitPackFT) mesure trois niveaux : **par les seules
règles** (les opérations suffisent), **avec les textes des nœuds neufs**, **avec la mise en forme** (des nœuds existants reçoivent leur
texte d'après, jusqu'au fichier entier). Avant ce travail, aucun gabarit n'écrivait les commentaires ni les lignes vides : un fichier dont
une ligne vide ou un commentaire changeait finissait au troisième niveau.

## 1. Les chiffres bruts (avant → après)

### Pas 1 — les commentaires et les lignes vides sont des nœuds du bloc

| mesure | avant | après |
|---|---|---|
| CommitPackFT : fichiers rejoués par les seules règles | 14 609 / 35 094 (41,6 %) | **22 213 / 35 094 (63,3 %)** |
| CommitPackFT : avec textes des nœuds neufs / mise en forme | 6 052 / 14 070 | 5 053 / 7 828 |
| CommitPackFT : erreurs | 363 | **0** |
| CommitPackFT : fichiers à texte entier donné | 8 502 (7,9 Mo) | **1 853 (1,8 Mo)** |
| CommitPackFT : octets de texte donnés / octets d'après | 17,4 / 32,1 Mo | **9,5 / 32,5 Mo** |
| git (Cortex) : fichiers rejoués par les seules règles | 23 / 331 | **67 / 331** |
| git : avec textes des nœuds neufs / mise en forme | 114 / 194 | 57 / 207 |
| git : fichiers à texte entier donné | 111 (4,3 Mo) | **9 (0,34 Mo)** |
| git : octets de texte donnés | 6,0 / 10,9 Mo | **2,4 / 10,9 Mo** |
| poc/ écrit par les seules règles : lignes perdues | 14 361 / 55 950 (25,7 %) | **8 889 / 63 200 (14,1 %)** |
| … dont lignes vides | 3 475 | **0** |
| … dont commentaires seuls | 1 866 | **99** (commentaires dans une expression sur plusieurs lignes) |
| … dont instruction coupée sur plusieurs lignes (réécrite sur une) | (dans « autre » : 9 020) | 5 870 |
| … dont autre (espaces, parenthèses) | | 2 920 |
| poc/ : fichiers écrits par les seules règles identiques à l'original | 0 (127 / 186 identiques à `ast.unparse`) | 17 / 213 |
| poc/ : même arbre `ast` que l'original | 186 / 186 | **213 / 213** |
| aller-retour exact, portée, questions (`vers_v3.py`) | 195 / 195, 0 désaccord, 300 / 300 | **213 / 213, 0 désaccord sur 138 422, 300 / 300** |

Les nombres de poc/ ne portent pas sur les mêmes fichiers (le dépôt a grandi de 186 à 213 fichiers pendant la journée, d'autres agents y
travaillent) ; les jeux git et CommitPackFT, si (mêmes commits, mêmes fichiers).

**Le cas réel qui montre le changement** (`differences.py`, test « commentaires ») : une fonction neuve qui a un commentaire d'en-tête, un
commentaire seul, un commentaire de fin de ligne, une ligne vide et un commentaire après sa dernière instruction :

    def g(a):  # neuve
        # le calcul
        b = a + 1  # un de plus

        return b
        # fin

s'écrit maintenant **par les seules opérations**, octet pour octet. Ses éléments de bloc : `corps#1` commentaire_de_fin « # neuve »,
`corps#2` commentaire « # le calcul », `corps#3` affectation, `corps#4` commentaire_de_fin « # un de plus », `corps#5`
ligne_vide{lignes: 1}, `corps#6` renvoi, `corps#7` commentaire « # fin » (la fonction s'étend jusqu'à lui).

## 2. Ce qui a été fait, avec son cas

### 2.1 — Trois types de mise en forme, rangés dans le bloc (analyseur, `RangementDesBlocs`)

- **`commentaire`** : une ligne qui ne porte qu'un commentaire, élément du bloc à son rang. Gabarit `\n{attribut:texte}` (le saut de ligne
  et l'indentation du bloc) ; s'il n'est pas à l'indentation du bloc, `colonne` (nombre d'espaces) ou `retrait` (une tabulation).
  Exemple réel : `# colonne zéro` écrit au début de ligne dans une fonction → `commentaire{texte: «# colonne zéro», colonne: 0}`.
- **`commentaire_de_fin`** : le commentaire d'une fin de ligne logique. Après une instruction simple, l'élément qui la suit (`x = 1  #
  un`) ; sur la ligne d'un en-tête (`def f(a):  # la fonction`, `else:  # …`), le premier élément du bloc ouvert. Gabarit
  `  {attribut:texte}` (deux espaces : PEP 8) ; `espaces: 3` ou `retrait` sinon.
- **`ligne_vide`** : une suite de lignes vides, `ligne_vide{lignes: 2}` ; `texte` si elles portent des blancs ; son étendue est son texte
  (le saut qui termine la ligne d'avant et ceux des lignes vides, sauf le dernier, qui est celui de l'élément suivant). Gabarit : `lignes`
  fois un saut de ligne.

**À quel bloc va une ligne.** Au plus profond bloc dont la région la contient sans qu'elle soit dans une de ses instructions ; si elle
suit la dernière instruction du bloc (un commentaire après la dernière ligne d'une fonction), elle peut aussi aller aux blocs qui
l'englobent, jusqu'au premier où une instruction la suit ; un commentaire va au plus profond dont l'indentation ne dépasse pas sa colonne,
une ligne vide va avec le commentaire qui la suit (sinon au bloc le plus extérieur) ; on ne revient jamais vers l'intérieur. Exemple :
`def f():` / `    x = 1` / `    # fin` / *(ligne vide)* / *(ligne vide)* / `def g():` → « # fin » va au corps de f (colonne 4), les deux
lignes vides au fichier. Un `elif` n'ouvre pas de bloc pour ces lignes (elles vont au bloc d'avant : `else:` + `if` n'est pas `elif`).
Les commentaires d'une expression écrite sur plusieurs lignes et ceux d'entre deux décorateurs restent des parties `commentaire#k` du
plus petit nœud qui les contient (99 lignes sur poc/, qu'aucun gabarit n'écrit).

### 2.2 — Les lignes vides d'avant une définition sont une donnée du style (D106 côté takalaya)

Une définition (`def`, `class`) écrite par sa règle met devant elle les lignes vides du style (`STYLES` de `schema.py` : 1 en
`unparse`), sauf si l'élément qui la précède est déjà une `ligne_vide` ou un `commentaire`, ou si elle est la première du bloc. Pour le
dire, takalaya lit maintenant le voisin lui-même dans une condition de gabarit (**D106** : `{?←~ligne_vide}`, `{?←}`, `{?←!}`). L'analyseur
ne range une `ligne_vide` devant une définition que si elle diffère du style, et `ligne_vide{lignes: 0}` (« aucune ici ») là où le style
en mettrait une et le texte n'en a pas (`x = 4` / `def h(): pass`). Ce que ça change pour le modèle : une fonction neuve n'a pas à écrire
ses lignes vides quand elles suivent le style.

### 2.3 — Les défauts trouvés en chemin (corrigés, chacun avec son test)

1. **Les lignes vides doublées** (le commit `dcff5a6` de Cortex : `_triplet_champs` insérée entre deux fonctions ; quatre lignes vides au
   lieu de deux). Trois causes, toutes corrigées :
   - l'appariement (`differences.py`, à la GumTree) prenait, entre deux `ligne_vide{lignes: 2}` identiques, la première libre :
     l'insertion d'une fonction décalait toutes les lignes vides d'un cran (chacune « déplacée »). Maintenant : celle dont les deux voisins
     sont appariés aux voisins, puis un, puis aucun (test « une ligne vide déplacée garde ses blancs ») ;
   - une ligne vide d'étendue vide laissait ses sauts de ligne entre ses voisins : déplacée, elle en écrivait d'autres. Maintenant son
     étendue est son texte, et takalaya ne met pas devant un nœud fait de blancs les blancs que sa règle écrirait, ni ne les répète devant
     une ancre de la réécriture au plus près (**D107**) ;
   - le niveau « textes des nœuds neufs » mettait devant une instruction neuve les lignes vides qui la précèdent, déjà rangées en nœud.
2. **Un `for` écrit deux fois** (le même commit, fonction `triplets`) : un `for` dont un appel intérieur change et dont le rang passe de
   `corps#14` à `corps#15` (une instruction neuve avant lui). Le `remplacer` de l'appel venait avant les liens du calque ; takalaya
   reconstruit alors le `for` (D78) et déplace sur lui le lien `corps#14` ; puis `lier corps#15 → for` liait l'ANCIEN `for`, rendu lui
   aussi. Maintenant les `remplacer` viennent après les liens, et un `délier` vise le nœud lié dans la base (test « for remplacé et
   décalé »). Ce défaut existait avant ce travail ; les nœuds de mise en forme, plus nombreux, décalaient plus souvent les rangs.
3. **`render_rules` retirait tous les sauts de ligne de tête** : 799 fichiers d'après de CommitPackFT commencent par une ligne vide. Un
   seul est retiré maintenant (D107).
4. **Lier puis délier dans la même étape d'une version laissait le lien** (`version_set` ne masquait pas l'ajout de la même étape) :
   c'est ce qu'un modèle peut écrire ; `version_set` est maintenant un compte exact (D107, T11.35).
5. Un morceau de f-string collée sur plusieurs lignes écrivait des parenthèses dans la f-string (`{str(POC)!r}(); from …` dans
   `tests/test_execution.py`, le seul fichier de poc/ dont l'arbre changeait) : `texte_fstring` passe avant `multiligne`.

### 2.4 — Les 363 erreurs de CommitPackFT, classées (toutes corrigées : 0 erreur)

| classe | nombre | cause | correction | test |
|---|---|---|---|---|
| « le nom X désigne déjà #N » | 308 | deux `def number` dans une classe (`@property` puis `@number.setter`), ou `try: from m import f` / `except: def f(…)` : le symbole est une `variable` qui porte le nom, et `create_calque` le dénotait aussi | le calque prend son nom suivi de son octet quand le nom dénote un autre symbole | `test_une_propriete_et_son_setter_meme_nom_deux_fois`, `test_un_import_de_secours_…` |
| « nom de notion vide » | 24 | `from .. import api` au-delà de la racine des modules : module relatif résolu en « » | le nom relatif garde ses points (`..`), introuvable | `test_un_import_relatif_au_dela_de_la_racine` |
| « lien réflexif » | 19 | `from subprocess import *` dans `canaryd/subprocess.py` : le dossier du script fait désigner le fichier lui-même | l'import étoile de soi-même est sauté (compté) | `test_un_import_etoile_de_soi_meme` |
| `IndexError` | 7 | marque d'ordre des octets (U+FEFF) : `ast` et `tokenize` comptent la ligne 1 sans elle, l'analyseur avec | décalage de 3 octets sur la ligne 1 | `test_une_marque_d_ordre_des_octets` |
| `RecursionError` | 4 | `import json` dans `flask_apscheduler/json.py` désigne le fichier lui-même ; `json.dumps` dans `dumps` bouclait (la profondeur repartait de 0 dans `membre_de_valeur`) | la profondeur suit la chaîne | `test_un_fichier_json_py_qui_s_importe_lui_meme` |
| `TokenError` | 1 | fins de ligne `\r` seules (ancien Mac) : `ast` lit, `tokenize` refuse | rangé « non analysable » | `test_un_retour_chariot_seul_est_non_analysable` |

## 3. Les décisions

- **D106** (takalaya) — une condition de gabarit lit le voisin lui-même : `{?←~T}`, `{?←}`, `{?←!}` (T11.34).
- **D107** (takalaya) — un nœud fait de blancs garde son texte et son étendue ; `render_alone` retire un seul saut de tête ;
  `version_set` est un compte exact (T11.35).
- Cortex (PLAN-AGENT §11.7) — trois types de `schéma:python`, famille `mise_en_forme`, contenus dans tout calque de code ; un bloc
  (`corps`, `sinon`, `finalement`) vise les instructions et la mise en forme ; les gabarits de `fonction` et `classe` lisent le style.

## 4. Ce qui reste (à la fin de ce pas)

- Le style (pas 2, en cours) et les cas non traités (pas 3).
- Formats que les règles ne redonnent pas encore : une instruction coupée sur plusieurs lignes (5 870 lignes de poc/) ; un argument ajouté
  à un appel écrit sur plusieurs lignes reçoit le séparateur du gabarit (`, `) au lieu de celui de la source (`,\n            `) — piste :
  reprendre, pour un élément ajouté à une liste, le séparateur que la source a entre les deux éléments d'avant.

## 5. Commits

- takalaya `b58c436` (D106), `b0bb802` (D107) — branche `code`, poussés sur `main` à la fin du pas.
- Cortex — ce rapport, `poc/code_python/` et ses tests (commit du pas 1).
