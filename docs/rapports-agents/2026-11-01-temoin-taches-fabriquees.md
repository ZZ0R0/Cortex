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

(en cours)
