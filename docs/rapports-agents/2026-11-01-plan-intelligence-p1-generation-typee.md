# PLAN-INTELLIGENCE P1 — la génération typée du pilote sur le code (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

**De quoi on parle.** Le pilote sur le code (PLAN-REFLEXION §12, §15, §17 ; `poc/pilote/code_*.py`) crée ses nœuds par la grammaire de
takalaya : le type parmi ceux que la règle-nœud `contient` du calque accepte, chaque partie parmi les nœuds visibles que la règle `vers` du
rôle admet. Ce qui restait libre était la **valeur d'un attribut texte** — `nom=getLogger`, `texte='0.1.1'`, `module=logging` — que la tête
texte (`code_texte.py`) écrivait jeton par jeton dans un alphabet de 676 jetons, et se trompait quatre fois sur cinq (morceau juste 19 % à
0,45 M, 28 % à 2,2 M ; 0 pytest vert sur 79 commits de Cortex). **P1** (PLAN-INTELLIGENCE §2.3, §4) remplace cette écriture par un
POINTAGE typé : à la décision « valeur », takalaya et l'état offrent ce qui a le bon type et la bonne place, et le réseau choisit parmi.

Code : `poc/pilote/code_typee.py` (neuf : les origines, le constructeur typé, l'édition d'un littéral, la prose en dernier, la lecture des
démonstrations) ; modifiés : `code_etat.py` (champ `ligne_hors` d'un candidat, traits `sous_tests` / `valeur_actuelle` / `typee`, masque des
nœuds déjà placés), `code_texte.py` (la sorte d'un littéral copié), `code_boucle.py` (vecteur du choix précédent, crochets `etat_de` /
`constructeur_de`), `code_demonstrations.py`, `code_commits_demonstrations.py` (`--typee`), `code_commits_boucle.py`. Tests :
`poc/tests/test_pilote_code_typee.py` (6). Données : `poc/data/jeux/pilote/code-v2-typee/` (tâches fabriquées), `commits-typee/`
(CommitPackFT). `poc/reflexion/`, `poc/code_python/`, `poc/temoin/`, `takalaya/` ne sont pas modifiés.

## 0. Ce que fait la génération typée, sur un cas

Le commit CommitPackFT 1180 (« Add history to long description », `setup.py`) ajoute `history = open('HISTORY.rst').read()` et change
`long_description=open('README.rst').read()` en `long_description=readme + '\n\n' + history`. Avant P1, pour écrire `nom=open`, le pilote
voyait les valeurs du but (les mots du message), 242 constantes `val:nom=…` du vocabulaire (des noms des tâches fabriquées), les noms des 32
nœuds de la fenêtre, puis ⟨texte⟩ ; `open` n'y étant pas, il devait l'assembler : « open » ou « op » + « en ». Avec P1, la décision
`nom=` d'un nœud `nom` créé dans le calque du fichier propose en plus, chacun avec son origine :

- `origine:portée` — les symboles que `resolve_name` trouve depuis ce calque : `setup`, `read`, `readme` (variables et imports du fichier),
  puis les natifs employés dans le fichier ou courants (`open`, `len`, `__name__`) ;
- `origine:neuf` — les noms que la tâche a déjà créés (`history`, créé deux pas plus tôt) ;
- `origine:fichier` — les noms que les nœuds du même type du fichier d'avant portent (pour un `attribut` : `read`, `join`, `dirname` ;
  pour un `argument_nommé` : `name`, `version`, `long_description`) ;
- `origine:bibliothèque` — pour l'attribut d'un module importé de la bibliothèque standard, `dir(module)` (pour `os.` : `path`, `getcwd`…,
  les fonctions et sous-modules avant les constantes) ; pour un `module` ou un `nom_importé`, les modules connus que le message ou le
  fichier nomment ;
- `clé:message` — les mots du message, et pour un littéral `str` le mot entre guillemets (`'billing_address'`).

Chaque candidat passe le masque de la clé (un identifiant pour `nom`, un texte conforme à la `sorte` pour un littéral). Viennent ensuite
**⟨éditer⟩** — un littéral de même sorte du fichier, coupé après k jetons, la fin écrite par morceaux : `'0.2.0.dev0'` → garder `'0.2.0.dev`,
écrire `1'` — et **⟨texte⟩**, la tête texte d'avant, en dernier recours. Le `texte` d'un commentaire n'a que ⟨prose⟩ (la même tête texte sous
le contexte `mot:prose`), et les commentaires sont déplacés en fin de portée dans les démonstrations (`reordonner_prose`) : la prose n'est
plus sur le chemin des opérations du code.

Un candidat typé qui n'est pas dans la fenêtre porte sa propre ligne pour le réseau (`Candidat.ligne_hors` : genre « valeur », les symboles
`origine:…` et `type:…`, les jetons du nom), comme une partie à ouvrir. Un candidat typé dont le texte est déjà celui d'un nom visible n'est
pas répété : il compte comme « pointé », pas comme « pointé typé ».

## 1. Les chiffres bruts

### 1.1 — Pas 1 : ce que le masque typé change aux démonstrations (CommitPackFT dev, 544 fichiers de ≤ 40 opérations)

Le solveur guidé par le message est rejoué avec le constructeur typé ; chaque valeur d'attribut texte d'une opération (`nom`, `texte`,
`module`, `alias`, `nom_neuf`) est classée par la voie que la démonstration prend (`code_typee.suivre_typee`). Lecture d'une ligne : 525
valeurs sont pointées parmi les candidats typés (une origine) alors qu'avant elles étaient écrites par jetons.

| voie (dev, 544 fichiers, 6 312 valeurs) | nombre | part |
|---|---|---|
| pointée parmi le but, les constantes, les noms visibles (comme avant) | 4 772 | 75,6 % |
| **pointée typée** (une origine : portée, neuf, fichier, bibliothèque, message) | **525** | 8,3 % |
| **éditée** (un littéral du fichier coupé, la fin par morceaux) | **134** | 2,1 % |
| texte libre (⟨texte⟩, par morceaux) | 803 | 12,7 % |
| prose (⟨prose⟩ : commentaires) | 78 | 1,2 % |

**La part des pas de texte qui deviennent un pointage ou une édition : (525 + 134) / (525 + 134 + 803 + 78) = 42,8 %** (hors prose :
659 / 1 462 = 45,1 %). La cible de la tâche (≥ 80 %) n'est pas atteinte ; M1 disait 80,4 % en comptant la copie depuis tout CommitPackFT
(18 points, le corpus de P2), le nom nouveau (10 points : ici il reste du texte libre) et sans la contrainte de la fenêtre. Décisions de
morceaux (jetons et morceaux pointés) : 9 765 avant → 7 110 (−27 %) ; opérations qui portent au moins une valeur libre : 1 496 → ≈ 1 015.

Par sorte de valeur (une opération compte pour la voie de sa valeur la moins pointée ; les valeurs d'une même opération partagent la voie) :

| sorte de valeur (dev) | total | pointée | pointée typée | éditée | texte libre | exclue |
|---|---|---|---|---|---|---|
| référence (un `nom` lu) | 683 | 324 | **236** | — | 123 | — |
| littéral chaîne | 617 | 48 | 87 | **133** | 285 | 64 |
| définition (nom nouveau : paramètre, fonction, variable…) | 345 | 216 | 60 | — | 52 | 17 |
| attribut (`x.nom`) | 309 | 86 | **125** | — | 98 | — |
| littéral nombre | 139 | 47 | — | — | 80 | 4 |
| module, nom importé, alias | 138 | 91 | 2 | — | 40 | 5 |
| mot-clé d'appel | 96 | 45 | 15 | — | 36 | — |
| commentaire | 74 | 7 | — | — | 33 (prose) | 34 (`op:texte`) |

Ce qui reste en texte libre, lu sur les exemples : des références à un nom que **le commit définit plus tard dans l'ordre des opérations**
(`readme` lu dans `long_description=readme + …` est créé avant `readme = …` : les opérations de référence créent les feuilles d'un appel
avant celles de l'affectation suivante), des attributs d'objets de type inconnu (`log.info`, `models.CharField` : paquets tiers, P2), des
mots-clés de fonctions tierces (`max_length`), des chaînes neuves (`"Sending %s"`), des nombres (`1024`), des modules du dépôt
(`webtest.session_factory`).

Deux défauts trouvés et corrigés en mesurant : (1) les 242 constantes `val:nom=…` du vocabulaire passaient avant les noms visibles et les
coupaient à la borne de 256 candidats (`readme` visible n'était pas proposé) — l'ordre est maintenant but, visibles, typés, constantes ;
(2) dans une copie (`op:copier … texte=…`), la sorte du littéral n'était pas lue sur la source, donc ni ⟨éditer⟩ ni ⟨texte⟩ : les éditions
de version (`'2.4'`, `'0.6.6'`, `25`) étaient exclues des démonstrations (éditée 53 → 134).

**Remesure après la correction de l'ordre des candidats (21 h 20, constantes avant les typés, borne 384)** : pointée 4 795, **pointée typée
358**, éditée 134, texte 780, prose 78 → **(358 + 134) / 1 350 = 36,4 %** des anciens pas de texte convertis (37,9 % hors prose). La baisse
de 525 à 358 est un effet de compte : une valeur qui est à la fois une constante du vocabulaire et un candidat typé compte maintenant comme
« pointée » (la constante vient avant) ; le texte libre, lui, baisse (803 → 780) parce que la borne 384 ne coupe plus les candidats.

**Avec `origine:corpus`** (trait `corpus`, `--corpus` : les membres d'un module de la base de connaissance de P2 par
`connaissance.recherche.Corpus.module` — fonctions, classes, variables, noms importés, les `from … import *` suivis d'un niveau ;
`membres_du_module("django.db.models")` contient (`CharField`, classe), 201 membres, ~1 ms par module, gardé) : pointée typée 364,
texte 774 → **36,9 %** : +6 valeurs sur le dev. Le gain est marginal parce que l'objet d'un attribut tiers est rarement le module lui-même
(`models.CharField` l'est ; `log.info`, `bill.user.userprofile` non : le type de la variable n'est pas connu), et parce que les mots-clés
d'appel et les noms importés sont créés avant le nœud qui dit de quel appel ou de quel module ils dépendent. Décidé : les démonstrations
d'entraînement restent sans le trait `corpus` (le même chiffre à 0,5 point près, et 7 bases mmap à ouvrir dans chaque ouvrier) ;
`formes_proches` n'est pas branché (il faut un nœud déjà écrit pour en chercher la forme ; au moment de la valeur, le nœud n'existe pas).

**La décomposition de l'écart avec les 80,4 % de M1** (sur les 7 108 valeurs neuves du dev) : M1 compte (c3) la copie depuis tout
CommitPackFT, 18,2 points — ici absente (une copie exige une source visible ou une forme du nœud en cours de création, qui n'existe pas
encore ; ce que `origine:corpus` récupère par les modules : 0,5 point) ; (e) le nom nouveau, 10,4 points — ici du texte libre par
définition ; (a2) les noms rendus visibles par le commit, 15,2 points — ici seulement quand la définition est créée AVANT la référence
dans l'ordre des opérations (les feuilles d'un appel sont créées avant celles de l'affectation qui suit : `readme` lu avant `readme = …`) ;
et M1 mesure l'existence d'une source, pas sa présence dans la fenêtre ni sa place sous la borne de candidats.

### 1.2 — Pas 2 : les démonstrations reconverties en décisions typées

**Tâches fabriquées v2** (`data/jeux/pilote/code-v2-typee/`, traits `nom_du_but, sous_tests, valeur_actuelle, typee`, 4 variantes
d'ordre, 8 ouvriers, 1 805 s dont 557 de préparation) : 1 853 tâches, 108 825 pas, **1 060 pas exclus — le compte exact des démonstrations
d'avant** (`code-v2-ordre` : 754 erreurs injectées, les fautes de frappe 'stirct' que les candidats ne portent pas) ; 4 trajectoires
différentes du jeu (les mêmes qu'avant : des comptes de pytest qui varient). Les valeurs y sont toutes pointées (aucune n'est libre : le
but les donne) ; le constructeur typé ajoute seulement des candidats (portée, fichier) aux décisions `valeur`.

**CommitPackFT** (`data/jeux/pilote/commits-typee/`, 6 000 train + 544 dev + 1 384 test fichiers de ≤ 40 opérations, 171 s) : 7 928
tâches, 212 368 pas, 5 557 exclus (5 307 avant : +250, dont ≈ 100 `lier … corps#k` des commentaires déplacés en fin de portée — leur rang
dépasse alors le rang suivant, que la grammaire du `lier` n'offre pas ; la prose est hors du chemin de toute façon), solveur à l'arbre
d'après 7 918 / 7 928 (7 912 avant). **Voies des valeurs sur les trois côtés : pointée 67 179, pointée typée 4 833, éditée 1 588, texte
libre 10 583, prose 1 222** ; décisions de morceaux 89 054 (129 563 avant : −31 %). Vocabulaire 2 194 symboles (base : celui de v2 typée).

### 1.3 — Pas 3 : l'imitation

**Tâches fabriquées v2, 0,41 M** (`pilote-code-v2typee-02m.pt`, 10 époques, 261 s, 412 320 paramètres) : dev forcé **99,659 % d'actions
justes** (99,896 % des décisions) — le même chiffre que `v2o` sans génération typée (99,659 %). Par décision (`--par-decision`) : toutes à
100 % sauf la sorte (18 197 / 18 200), `noeud / rôle:argument` 52 / 56, `rang / rôle:argument` 30 / 36 (l'ordre des arguments, comme
avant), `valeur / <inconnu>` 1 007 / 1 053 (les valeurs d'une clé de sous-but hors vocabulaire : `partie`).

**CommitPackFT, dev forcé par l'enseignant** (14 415 actions, 67 967 décisions ; 6 époques ; 0,45 M en 632 s, 2,2 M en 671 s). Lecture d'une
ligne : « morceau d'un texte libre » = à une décision de la tête texte (contexte `mot:texte`), le candidat de plus haut score est-il un des
morceaux voulus ; « valeur / attr:nom » = la valeur du nom d'un nœud créé est-elle la bonne parmi les candidats (pointés et typés).

| imitation sur le dev de CommitPackFT | 0,45 M avant (`commits-02m`) | **0,45 M typé** | 2,2 M avant | **2,2 M typé** |
|---|---|---|---|---|
| actions entièrement justes | 54,2 % | **55,0 %** | 60,3 % | **59,9 %** |
| décisions justes | 78,3 % | 78,8 % | 81,6 % | 81,6 % |
| sorte d'action | 80,9 % | 81,9 % | 84,2 % | 83,9 % |
| type d'un `créer` | 51,3 % | 53,0 % | 61,7 % | 60,2 % |
| valeur `nom` d'un nœud créé (`attr:nom`) | 60,6 % | 41,0 % (1 423) | — | 45,4 % |
| valeur `texte` d'un littéral (`attr:texte`) | — | 63,0 % (728) | — | 64,7 % |
| **morceau d'un texte libre** (`mot:texte`) | **19,1 %** | **26,4 %** (6 254) | **28,0 %** | **34,7 %** |
| morceau de prose (`mot:prose`) | — | 13,4 % (679) | — | 19,9 % |
| source d'une édition (`mot:éditer`) | — | 36,8 % (133) | — | 48,1 % |
| coupe d'une édition (`mot:coupe`) | — | 27,1 % (133) | — | 29,3 % |

Le morceau de texte libre passe de 19 à 26 % (0,45 M) et de 28 à 35 % (2,2 M) : loin de la cible > 80 %. La valeur `nom` d'un nœud créé
tombe de 60,6 à 41,0 % : la liste a maintenant jusqu'à 382 candidats (portée, fichier, bibliothèque) au lieu de ~100, et le réseau de
0,45 M ne distingue pas le bon nom parmi 160 noms de portée dont il ne voit que les jetons. Les 4 833 pointages typés des démonstrations
sont donc payés deux fois : ils retirent du texte libre, mais le pointage lui-même est appris à 41–45 %. L'édition de littéral (133 cas
au dev) est apprise à moitié (la source) et au quart (la coupe).

### 1.4 — Pas 4 : les boucles fermées

**Tâches fabriquées v2 (367 : dev 173 + test 194), pilote 0,41 M typé, imitation seule, chemin direct** (`code_boucle`, 8 ouvriers,
503 s) : **320 / 367** — dev 152 / 173, test 168 / 194 ; paramètre 110 / 110, renommage 87 / 87, remplacement 31 / 33, nom mort 40 / 40,
faute 43 / 82, ordre 9 / 15 ; 0 action hors du masque, 0 refusée par l'environnement. Les chiffres comparables d'avant : imitation seule
0,41 M **311** (PLAN-REFLEXION §15.2), avec l'imitation corrective 322, avec le renforcement 325. **Pas de régression au niveau comparable
(+9) ; la chaîne corrections + renforcement n'est PAS refaite** (les corrections `code-v2o-corrections-1` portent le trait `[nom_du_but]`
seul et ne se mélangent pas aux nouvelles démonstrations ; la refaire = une boucle sur le train + le correcteur + un réentraînement,
≈ 1 h ; le renforcement ne gagnait rien de mesurable, §15.10). Les deux traits reportés (`sous_tests`, `valeur_actuelle`) sont dans ces
démonstrations ; la faute reste à 43 / 82 (le solveur : 45).

**Pas 5, l'équivalence des correctifs** : la même boucle sur les 367 tâches avec `python -m pilote.code_correcteur boucle --correctifs
precedent,masque -- …` (les deux trous bouchés à l'exécution par `code_correcteur.appliquer_correctifs`) : **320 / 367, famille par
famille identique, 0 trajectoire différente sur 367** (actions comparées une à une). Les correctifs reportés dans `code_boucle.agir_rapide`
(vecteur du premier candidat de même clé, indice gardé) et `code_etat._cibles_du_role` (nœud déjà placé exclu) rendent donc le chemin
direct équivalent ; `appliquer_correctifs` reste utilisable mais n'est plus nécessaire.

**Les vrais commits, pilote 0,45 M typé** (`code_commits_boucle`, contrôle neutre, 300 s au plus par fichier, 8 ouvriers ; Cortex 137 s,
CommitPackFT 278 s). Les colonnes « avant » sont celles du rapport des commits (`2026-11-01-pilote-commits.md` §1.6–1.8), même protocole,
même partage ; « ast non trivial » = l'arbre du fichier rendu est celui d'après ET l'arbre d'avant n'était pas déjà celui d'après (un
commit de commentaires, que « ne rien changer » réussit, ne compte pas).

| | Cortex dev (50 commits, 172 fichiers) | Cortex test (50, 159) | CommitPackFT dev (544) | CommitPackFT test (1 384) |
|---|---|---|---|---|
| (1) pytest vert (commits avec tests) | **0 / 42** (avant 0 / 39) | **0 / 42** (0 / 40) | — | — |
| (2) commits à arbre identique | 0 / 50 | 0 / 50 | — | — |
| (3) fichiers à arbre identique · dont **non triviaux** | 0 · 0 | 1 · **0** | 4 · **0** (avant 6 · 1) | 9 · **1** (10 · 0) |
| (4) faible : diffère et compile | **147 (85,5 %)** (avant 91 : 53,8 %) | **129 (81,1 %)** (85 : 54,8 %) | 442 (81,3 %) (433 : 65,6 %) | 1 112 (80,3 %) (1 133 : 64,7 %) |
| bon endroit | **152 (88,4 %)** (102 : 60,4 %) | **143 (89,9 %)** (115 : 74,2 %) | 474 (87,1 %) (600 : 90,9 %) | 1 230 (88,9 %) (1 568 : 89,6 %) |
| bonne fonction | 90 (52,3 %) (55 : 32,5 %) | 80 (50,3 %) (56 : 36,1 %) | 377 (69,3 %) (416 : 63,0 %) | 967 (69,9 %) (1 106 : 63,2 %) |
| bon fichier (commit) / bonne fonction sur tous | 40 / 11 (16 / 4) | 38 / 8 (13 / 3) | — | — |
| actions hors du masque / refusées | **0** / 1 (0 / 50) | **0** / 0 (0 / 15) | 0 / 0 (1 / 1 670) | 1 / 160 (0 / 2 404) |
| pas par fichier (médiane) | 69 (182) | 78 (188) | 48 (76) | 46 (86) |
| coût d'un pas (ms, médiane) ; réseau / état / fenêtre | **4,9** (28,3) ; 45 / 36 / 16 % | 4,7 (26,6) | **4,3** (14,7) ; 50 / 34 / 14 % | 4,3 (14,8) |

Ce que la génération typée change à la conduite du 0,45 M : moitié moins de pas, **le coût d'un pas divisé par 3 à 6** (4,3 à 4,9 ms au
lieu de 15 à 28 : la décision de valeur n'a plus ≈ 600 morceaux à relire et à scorer, elle a au plus 382 candidats typés et le texte libre
n'est pris que pour 12,7 % des valeurs), 30 points de « faible » et 15 à 28 points de « bon endroit » de plus sur Cortex, 200 fois moins
de refus de takalaya sur CommitPackFT dev — le 0,45 M typé se conduit comme le 2,2 M d'avant. **Mais l'issue ne change pas : 0 pytest
vert sur 84, 0 arbre identique sur 100 commits de Cortex, 1 commit réel non trivial sur 1 928 fichiers de CommitPackFT** (avant : 3 sur
2 410). Les noms écrits dans les `créer` acceptés qui existent dans le texte d'après : **24,8 %** (3 651 / 14 740 sur les 1 928 fichiers ;
0,45 M d'avant 20,8 %, 2,2 M d'avant 34,8 %).

**Pilote 2,2 M typé** (`pilote-commits-typee-2m.pt`, imitation 59,9 %) — Cortex (75 s à 8 ouvriers) : **pytest 0 / 42 et 0 / 42, 0 arbre
identique sur 100 commits** ; faible 153 / 172 (89,0 %) et 144 / 159 (90,6 %) (2,2 M d'avant : 88,2 / 88,4 %) ; bon endroit 161 (93,6 %) et
150 (94,3 %) (90,5 / 92,9 %) ; bonne fonction 116 (67,4 %) et 99 (62,3 %) (61,5 / 68,4 %) ; bon fichier 45 / 50 et 48 / 50 (44 / 45) ;
0 action hors du masque, 0 refusée ; pas médiane 23 et 31 (53 / 49) ; coût d'un pas 10,3 ms (15,9), réseau 60 %.

**Pilote 2,2 M typé, CommitPackFT** (1 530 s à 8 ouvriers) : arbres identiques 4 (dev) et 8 (test), **dont 3 + 4 = 7 réussites réelles non
triviales sur 1 928 fichiers** (2,2 M d'avant : 2 + 0 sur 2 410 ; 0,45 M typé : 0 + 1) — toutes des littéraux dictés par le message
(`'1.0.3'`, `0.12.0`, `0.1.2`, `8080`, un classifieur retiré, une indentation JSON, un cas de test retiré : 8 à 14 pas chacune) ; faible
428 (78,7 %) et 1 095 (79,1 %) ; bon endroit 491 (90,3 %) et 1 233 (89,1 %) ; bonne fonction 413 (75,9 %) et 971 (70,2 %) ; hors masque 1 et
5 ; refusées par takalaya 1 383 (dev : des `lier` répétés sur quelques fichiers) et 105 ; pas médiane 36 et 32 ; arrêtées par le temps 4 et 7.
Noms écrits présents dans le texte d'après : **31,9 %** (3 684 / 11 539 ; 2,2 M d'avant 34,8 %, mais sur 23 942 noms écrits : le typé en
écrit moitié moins).

### 1.5 — Trois trajectoires réelles, lues

**(a) La réussite non triviale** — `commit:8f34840:poc/server.py` (CommitPackFT test), « Change default port to 8080 », 12 pas : `lire
#2275` (le fichier), `ouvrir_sous_tâche modifier_portée #2275 partie=server.py`, `lire #2275 corps#17` (l'instruction `app.run(…)`), `lire
#2533 valeur` (l'appel), `lire #2532 mot_clé#2` (l'argument `port`), `lire #2526 valeur` (le littéral), **`<op> copier $1 #2523 texte="8080"
</op>`** — le texte `"8080"` pointé d'un seul choix : le mot du message `8080` proposé comme littéral (`origine:message`) ; avant P1, c'était
quatre morceaux assemblés —, `<op> remplacer #2523 $1 </op>`, `essayer`, `rendre fait`, `lancer_tests`, `rendre fait`. Arbre identique. La
même famille que les trois réussites d'avant (un littéral de `setup.py` dicté par le message).

**(b) Au bon endroit, les bons noms, pas le bon code** — `commit:54d66df:poc/cortex/graph_takalaya.py` (Cortex dev), « Ingestion : les
entités (ingestion/entites.py) — suites de noms propres fusionnées… », 7 opérations de référence, 16 pas : le pilote lit la classe
`GrapheTakalaya` (`lire #2302 corps#13`), ouvre la sous-tâche sur elle (la portée que la référence touche : bon endroit, bonne fonction),
crée dans la méthode #2785 `nom=limite` (origine portée : un paramètre visible), `attribut nom=_entites` (origine fichier : un attribut du
fichier), un appel, une `instruction_expression`, descend dans un `si` → `renvoi` → `liste`, copie la liste avec un élément de plus et
remplace — un code grammaticalement juste, qui compile, fait de noms qui existent, mais qui n'est pas celui du commit.

**(c) Le texte libre qui reste** — `commit:8a4b576:poc/workshops/models.py` (CommitPackFT dev), « Check price exists before using it »,
51 pas : dans la méthode `approximate_euro_price`, le pilote crée `self._price` quatre fois (`nom=self` : origine portée ; `nom=_price` :
origine fichier, l'attribut existe dans le fichier), un appel `self._price(self._price)`, puis `essayer`, `rendre fait`, rouvre la même
sous-tâche… Les valeurs sont justes une à une (24,8 % des noms écrits existent dans le texte d'après) ; la composition ne l'est pas.

(les sections suivantes sont remplies au fil du travail)

## 2. Le journal du travail

- 20 h 10 — lecture des documents, de `code_etat.py`, `code_texte.py`, `code_commits*.py`, `code_boucle.py`, de l'environnement
  (`reflexion/environnement.py`) et du pont Python de takalaya (`version_calque_members`, `resolve_name`, `calque_path`).
- 20 h 30 — `code_typee.py` écrit ; essai sur le petit fichier des tests des commits : `os` pointé (portée), `path` pointé (`dir(os)`),
  `"Bonjour! "` édité depuis `"Bonjour "`, `# fin` par ⟨prose⟩ et déplacé en fin de portée, `total_vus` par ⟨texte⟩ puis pointé (neuf).
- 20 h 45 — première mesure sur le dev (14 s, 8 ouvriers) : pointée typée 89, texte 1 129 ; les deux défauts ci-dessus trouvés et corrigés.
- 21 h 00 — mesure corrigée : pointée typée 525, éditée 134, texte 803. Commit `91430ab`. Démonstrations des tâches fabriquées v2
  (`code-v2-typee`) puis des commits (`commits-typee`) lancées, 8 ouvriers, `poc/lancer.sh`.

- 21 h 12 — démonstrations v2 typées finies (1 853 tâches, 1 657 s dont 557 de préparation ; 108 825 pas) : **165 pas exclus de plus**
  qu'avant (1 225 contre 1 060) — `nom=kwargs` (141) et `nom=args` (24), les noms des enveloppes de la famille remplacement : les
  constantes du vocabulaire (182 `val:nom=…` dans v2, en ordre alphabétique, `kwargs` au rang 105) passaient après les candidats typés
  (portée 160 + fichier 96) et la borne de 256 les coupait. Corrigé : l'ordre est but, visibles, constantes, typés ; les typés gardent au
  moins 96 places (`RESERVE_TYPEE`) ; `CANDIDATS_MAX` 256 → 384 (`code_etat.py`). Les deux jeux de démonstrations sont relancés (v2 puis
  commits, 8 ouvriers). Commit `0a6b587`. Les 'stirct' / 'vebreux' absents des candidats sont les fautes de frappe injectées (comme avant).

- 21 h 44 — démonstrations v2 typées refaites (`code-v2-typee`, 1 805 s) : 108 825 pas, **1 060 exclus — exactement le compte des
  démonstrations d'avant** (754 erreurs injectées, les fautes de frappe 'stirct'…) ; 4 trajectoires différentes du jeu (les mêmes
  comptes de pytest variables qu'avant). Entraînement 0,41 M lancé (10 époques, comme `v2o`). Démonstrations des commits en cours.

## 3. Ce qui reste

1. **Le format d'actions de P3** : la cible typée nœud par nœud avec l'origine de chaque feuille (`poc/trous/`) est exactement ce que
   `suivre_typee` lit ; brancher le `JeuDeTrous` sur `ConstructeurTypee` pour entraîner à 2 / 8 / 30 M sur 1 M de trous.
2. **L'ordre des opérations de référence** (`code_python.differences.operations`) : une référence est souvent créée avant la définition qui
   la rend visible (`readme` lu avant `readme = …`) ; créer les définitions d'abord rendrait `origine:neuf` effective pour les (a2) de M1
   (15 points sur le dev).
3. **Le type des objets** : `log.info`, `bill.user.userprofile` restent du texte libre parce que le type de la variable n'est pas connu ;
   une inférence légère (la variable liée à l'appel d'un module : `log = logging.getLogger()`) ou les valeurs d'exécution de P4.
4. **Apprendre le pointage parmi 382 candidats** : la valeur `nom` d'un nœud créé est juste à 41 % (60,6 % avant sur ~100 candidats) ;
   un ordre fixe des origines, ou un trait « le candidat est un mot du message / existe dans le fichier » sur la ligne du candidat.
5. **La chaîne corrections + renforcement** sur `code-v2-typee` (≈ 1 h : boucle sur le train, `code_correcteur`, réentraînement) pour
   comparer à 325 et non à 311 ; non refaite ici.
6. Les `lier … corps#k` des commentaires déplacés en fin de portée dépassent le rang suivant (≈ 100 pas exclus sur 212 368) : proposer les
   rangs jusqu'au plus haut rang de la base plus les déliés.
7. La mesure du pas 1 doit être lue avec le compte des candidats : « pointée typée » ne compte que les valeurs qu'aucun candidat du but,
   visible ou constant ne portait déjà ; les deux chiffres (42,8 % puis 36,4 %) viennent du même dev, avant et après le passage des
   constantes devant les typés — voir §1.1.

## 5. Commits (dépôt Cortex)

- `91430ab` — `code_typee.py`, les retouches de `code_etat.py`, `code_texte.py`, `code_boucle.py`, `code_commits_*.py`,
  `code_demonstrations.py`, 6 tests.
- `ac1e6c7` — ordre des candidats, natifs courants, rapport §0–§1.
- `0a6b587` — constantes avant les typés avec une réserve, `CANDIDATS_MAX` 384, juge « non trivial », `--par-decision`, test des correctifs.
- `84472b8` — origine corpus derrière le trait `corpus`, remesure, décomposition de l'écart.
- puis les commits du rapport (§1.2–§1.5), de PLAN-INTELLIGENCE §4 P1 et de PLAN-REFLEXION §19.

## 4. Ce qu'il faut à takalaya

- Les noms visibles depuis un calque en une requête : aujourd'hui `Origines.portee` fait une requête `version_calque_members` par type de
  symbole et par calque du chemin (5 types × profondeur), puis les natifs à part ; une API `visible_names(version, calque)` qui rend
  (nom, nœud, type) dans l'ordre de résolution éviterait ces 10 à 20 appels par pas et donnerait l'ordre exact de `resolve_name`.
- La résolution d'un nom neuf : `version_resolve_name(v, "logging", calque)` ne trouve pas un `nom_importé` créé dans la version (rendu
  `None`) ; `module_d_un_objet` se rabat sur « le nom est un module de la bibliothèque standard ». Une dénotation des symboles neufs dans
  la version rendrait la portée exacte.
