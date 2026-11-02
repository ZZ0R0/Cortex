# Tuteurs G4b — suite de G4 (code, exécution et tests), 2 novembre 2026, nuit

Agent G4b de `docs/PLAN-TUTEUR.md` : suite du groupe G4 (rapport `2026-11-02-tuteurs-g4_code_execution.md`). Trois travaux : le cas 15 sur
des mutations d'entier aux sauts réalistes, le trou d'une nouvelle branche sœur lu dans sa constante (cas 19), les arguments et la valeur
attendue d'un test (cas 16). Code : `poc/tuteurs/g4b_code_execution_suite.py` (importe `tuteurs.g4_code_execution`, ne le réécrit pas) ;
greffon pytest à moi : `poc/tuteurs/greffons_g4b/retour_g4b_pytest.py` ; tests : `poc/tests/test_tuteurs_g4b_code_execution_suite.py`
(4 tests) ; mesures : `poc/data/mesures/tuteurs/code-115.json`, `code-116.json`, `code-119.json` ; données :
`poc/data/tuteurs/g4b_code_execution_suite/` (mutations candidates, mutations testées avec leurs traces, retours de la mutation `renvoi`).
Rien n'a été modifié dans `poc/reflexion/` (P5 y travaille) : l'environnement est importé tel quel.

## Ce que mesurent les chiffres

Un **tuteur** rend, à un pas du travail, une liste fermée d'options avec un score ; on le juge sans réseau sur des exemples tenus à part
dont on connaît la bonne option (l'**attendu**) :
- **couverture à k** (@1, @5, @20) : part des exemples où l'attendu est dans les k premières options ;
- **taille de la liste** (médiane) ;
- **témoin naïf** : la liste sans le tuteur (tout ce que le fichier ou la spécification montre, par fréquence ou dans l'ordre).

## Les chiffres bruts

Les lignes sont expliquées une à une dans les sections qui suivent ; le tableau les résume.

| Cas | Tuteur | Exemples | @1 | @5 | @20 | Taille médiane | Témoin @1 / @5 / @20 (taille) |
|---|---|---|---|---|---|---|---|
| 115 | entier fautif, jeu mêlé pondéré comme les vrais commits, dev + test : tuteur G4 | 501 | 35,1 % | 45,9 % | 50,4 % | 5 | 38,8 / 79,8 / 86,1 % (10) |
| 115 | — somme (exécution + entiers du fichier + voisins), poids fixés sur train | 501 | **52,0 %** | **80,8 %** | **94,7 %** | 13 | idem |
| 115 | — la même somme SANS la trace (fichier + voisins) | 501 | 49,8 % | 83,5 % | 86,7 % | 12 | idem |
| 115 | — exécution seule (G4 sans voisins) | 501 | 18,6 % | 25,7 % | 26,2 % | 1 (vide 40 %) | idem |
| 115 | sauts seuls (269 mutations tuées) : somme | 269 | 57,2 % | 89,2 % | 95,2 % | 13 | 45,7 / 88,5 / 93,7 % (10) |
| 115 | — somme sans trace | 269 | 55,8 % | 89,2 % | 93,7 % | 12 | idem |
| 115 | — tuteur G4 | 269 | 20,8 % | 32,3 % | 35,3 % | 5 | idem |
| 115 | mutation `renvoi` : variable rendue, locales au retour (greffon G4b) | 203 | 28,1 % | 80,3 % | 97,0 % | 7 | 13,8 / 80,8 / 97,5 % (7) |
| 115 | — traces avec une comparaison `==` | 52 | **71,2 %** | 92,3 % | 98,1 % | 7 | 9,6 / 80,8 / 98,1 % (7) |
| 116 | arguments d'un test (MBPP test + HumanEval) | 3 736 | 8,9 % | 27,3 % | 50,7 % | 24 | 5,8 / 18,2 / 26,4 % (4) |
| 116 | arguments d'un test (vrais fichiers de test, corpus de G4, côté mesure) | 6 635 | 36,8 % | 53,7 % | 61,9 % | 22 (vide 11 %) | 19,3 / 44,7 / 53,3 % (5) |
| 116 | valeur attendue (exécution dans le bac, `==`) | 2 553 | **99,7 %** | 99,7 % | 99,7 % | 3 | sans exécution : 12,9 / 30,5 / 33,4 % (2) |
| 119 | trou d'une branche sœur lu dans sa constante (exemples de G4) | 112 | 34,8 % | 54,5 % | 64,3 % | 277 | 0,0 / 4,5 / 24,1 % (273) |
| 119 | — règles des sœurs et variantes seules (sans le fichier) | 112 | 36,6 % | 53,6 % | 55,4 % | 7 | idem |
| 119 | — trous dont l'attendu se lit dans la constante | 54 | 61,1 % | 85,2 % | 88,9 % | 180 | — |

Lancements de pytest : 600 mutations testées (original puis muté ; l'original vient du cache de P4) en 1 489 s à 2 ouvriers (médiane 4,7 s
par mutation), 269 tracées par le greffon de P4 ; 203 lancements avec mon greffon pour la mutation `renvoi`. Bac d'exécution (C2) : 2 553
appels de fonctions MBPP / HumanEval, un fils `unshare -rn`.

## Cas 15 sur des sauts réalistes (mesure `code-115`)

**De quoi on parle.** Un test est rouge parce qu'un entier littéral du code est faux ; le tuteur 15 de G4 propose la valeur à écrire à
sa place, à partir de la trace du test rouge (le greffon pytest de P4 écrit l'exception, le message, les deux côtés d'une comparaison
`==` : `gauche` = obtenu, `droite` = attendu, et les valeurs locales du point d'échec) puis des **voisins** de la valeur actuelle (± 1,
± 2). G4 avait mesuré 86,6 % en tête, mais sur le jeu de P4 où toute mutation d'entier vaut ± 1 : les voisins seuls y faisaient 92 %,
l'apport propre de la trace n'était pas démontré.

**Les mutations construites.** Sur les 946 fonctions de `poc/` qu'un test rapide atteint (le graphe d'appels de P4,
`reflexion.recherche.Graphe`, refait sur l'instantané `ae2d2a5` de `reflexion-v3`, 81 s), chaque entier littéral du corps peut recevoir
un **saut** :
- `fois_dix` : `round(x, 4)` → `round(x, 40)` ;
- `plus_dix` : `range(3)` → `range(13)` ;
- `divise_dix` : `timeout=30` → `timeout=3` (si l'entier vaut au moins 10) ;
- `autre_litteral` : l'entier devient un autre entier écrit dans le même fichier, qui n'est pas un voisin ± 2 (tiré par hachage) ;
- `zero_un` : 0 ↔ 1 ;
- `version` : + 1 sur un entier rangé sous un nom qui contient « version », « format », « schema », « protocol » — **aucun** dans ces
  fonctions (0 candidat).
Au plus 2 mutations par fonction, de sortes différentes, chaque texte muté prouvé par `ast` (l'arbre muté = l'arbre d'origine avec ce
seul entier changé) : 1 168 candidates, testées dans l'ordre entrelacé des sortes jusqu'à la borne de 600. Une mutation est gardée si un
test qui passait sur l'original rougit (`reflexion.recherche.tuer`) ; ses 3 premiers tests cassés sont relancés avec le greffon de P4
(`reflexion.controles.tracer`).

| Sorte | Testées | Tuées | Ligne mutée dans la trace | Trace avec une comparaison |
|---|---|---|---|---|
| fois_dix | 132 | 69 | 36 | 26 |
| plus_dix | 131 | 64 | 39 | 21 |
| divise_dix | 75 | 19 | 2 | 15 |
| autre_litteral | 131 | 65 | 33 | 25 |
| zero_un | 131 | 52 | 17 | 28 |

**Le jeu mêlé, pondéré comme les vrais commits.** G4 a compté, dans les 364 vrais commits de CommitPackFT qui ne changent qu'un entier,
l'écart |nouveau − ancien| : 1 pour 123 commits, 2 pour 14, 3 à 10 pour 59, 11 ou plus pour 168. Le jeu mêlé prend les écarts de 1 dans
le jeu de P4 (284 mutations ± 1) et les écarts de 3 et plus dans ces sauts (143 + 74 ; les `zero_un` sont des écarts de 1 et restent hors
du mélange), et pèse chaque tranche comme dans les commits (l'écart 2 n'a pas d'exemple). Un chiffre du jeu mêlé = 123/350 × couverture
sur les ± 1 + 59/350 × couverture sur 3 à 10 + 168/350 × couverture sur ≥ 11.

**Le tuteur ajouté : la somme.** Le tuteur de G4 range ses sources par étages : preuves fortes de l'exécution (l'attendu d'un `==`,
l'écart reporté, les décimales d'un flottant attendu, 0,8 à 1,0), puis les voisins (0,1 à 0,25), puis les preuves faibles. Il ne propose
jamais un entier du fichier qui n'est ni voisin ni dans la trace : sur un saut `× 10`, l'ancienne valeur n'est pas dans sa liste
(@20 = 20,7 % sur `fois_dix`). `tuteur_valeur_execution_somme` additionne les sources : preuve forte gardée, preuve faible × 0,3,
+ poids × part de la valeur parmi les entiers du fichier (valeur actuelle exclue), + petit poids pour ± 1 et ± 2. Les poids sont choisis
sur la part train seule (24 réglages, critère @1 + @5 du jeu mêlé) : voisin ± 1 = 0,02, ± 2 = 0,01, fichier = 1,0, faible = 0,3 ; les
chiffres ci-dessous sont sur dev + test (partage de P4 par le chemin du fichier : `reflexion.taches.partage`).

**Cas concret.** `poc/intellect/interface_generative.py`, fonction `mettre_en_phrases`, ligne 266 : un `1` devient `10` (`fois_dix`). Le
test `tests/test_interface_generative.py::test_premiere_verifiee_puis_gabarit` rougit : `AssertionError`, comparaison gauche
`('Ruth is an impact crater and is located on astronomical body Venus.', True, 'gabarit', None)`, droite `('Ruth is an impact crater on
Venus.', True, 'modele', 1)`. Listes rendues (attendu `1`) :
- tuteur G4 : `11` (0,2, voisin), `9` (0,2, voisin), `1` (0,13, entier écrit dans l'attendu, preuve faible), `4`, `12` — rang 3 ;
- somme : `1` (0,567 : entier de l'attendu + 36 des 81 entiers du fichier valent 1), `2` (0,222, fichier), `0` (0,185), `4` (0,130,
  exécution), `3` (0,062) — rang 1 ;
- somme sans trace : `1` (0,444, fichier), `2`, `0`, `3`, `100` — rang 1 aussi : ici le fichier suffit.

**Mesure** (jeu mêlé, dev + test) : tuteur G4 @1 35,1 %, @5 45,9 %, @20 50,4 % ; somme 52,0 / 80,8 / 94,7 % ; somme sans trace
49,8 / 83,5 / 86,7 % ; exécution seule 18,6 / 25,7 / 26,2 % ; voisins seuls (G4 sans trace) 32,0 / 35,1 / 35,1 % ; témoin (entiers du
fichier par fréquence) 38,8 / 79,8 / 86,1 %. Sur toutes les parts : somme 46,9 / 81,7 / 92,1 %, sans trace 44,6 / 82,1 / 90,0 %.
Par sorte (sauts seuls, somme avec / sans trace, @1) : `fois_dix` 55,1 / 53,6 %, `plus_dix` 51,6 / 51,6 %, `divise_dix` 10,5 / 0,0 %,
`autre_litteral` 50,8 / 46,2 %, `zero_un` 92,3 / 96,2 %. Quand la preuve de l'exécution est en tête de la liste de G4 (22 mutations),
elle est juste 11 fois.

**Lecture.** (1) Sur des sauts réalistes, l'ancienne valeur est le plus souvent un entier déjà écrit dans le fichier (0, 1, 2, 100) :
le prior « entiers du fichier » porte presque toute la couverture, le tuteur de G4 (qui ne les propose pas) tombe à 35 % en tête.
(2) **L'apport propre de la trace est petit et positif en tête : + 2,2 points à @1 (52,0 contre 49,8) et + 8 points à @20 (94,7 contre
86,7), mais − 2,7 points à @5** : les preuves faibles de la trace (entiers d'un conteneur obtenu, valeurs locales) poussent de fausses
valeurs dans les 5 premières. La trace ne gagne nettement que là où le fichier ne sait rien : `divise_dix` (@1 10,5 % contre 0) et les
valeurs absentes du fichier (@20). (3) Les voisins ± 1 ne valent que pour l'écart 1 ; avec un poids de 0,02 ils restent dans les 5
premières sans passer devant le fichier. Ce qui démontrerait la trace : des tests à comparaison numérique directe (seules 105 des 269
traces ont une comparaison `==`, et l'attendu y est souvent un tuple ou un texte entier).

### La mutation `renvoi` : la variable rendue

**De quoi on parle.** La mutation `renvoi` de P4 remplace `return total` par `return x` (un autre nom de la fonction). Le greffon de P4
n'écrit que les locales du point d'échec, en général le test ; la valeur attendue (`droite`) ne peut donc pas être reliée à la variable
de la fonction qui la porte. Mon greffon `retour_g4b_pytest` (à côté, `poc/tuteurs/greffons_g4b/`) écrit, pour la fonction mutée
seulement, la valeur rendue et 20 locales à chacun de ses retours (5 au plus par test), par `sys.setprofile`. Le tuteur
`tuteur_variable_rendue` propose : une locale dont la valeur au retour égale un attendu du test (1,0), une locale de même forme que
l'attendu (même premier caractère de `repr`, 0,4), une locale qui diffère de la valeur rendue (0,2), puis les noms de la fonction dans
l'ordre (paramètres d'abord, 0,1). Le témoin : les noms de la fonction dans l'ordre, sans exécution.

**Cas concret.** `poc/intellect/interface_verifier.py`, fonction `lieux_du_sujet`, ligne 990 : `return atteints` muté en
`return sujet`. Le test `test_lieu_fabrique_pour_un_sujet_qui_a_ses_lieux` rougit : `assert 'Al-Qurna District' == ['Võru County',
'Iraq']`. Au retour, mon greffon lit `sujet = 'Al-Qurna District'`, `atteints = ['Võru County', 'Iraq']`, `faits = [...]`, `file = []`,
`x = 'Võru County'`… Liste : `atteints` (1,01, valeur égale à l'attendu), `faits` (0,41, une liste comme l'attendu), `file` (0,41), `x`
(0,21), `r` (0,21) ; attendu `atteints`, rang 1. Le témoin (noms dans l'ordre : paramètres d'abord) met `faits` puis `atteints`…

**Mesure.** Les 203 réparations `renvoi` de `reflexion-v3` (toutes les parts : le tuteur ne compte rien) relancées avec mon greffon
(539 s à 2 ouvriers, médiane 5,0 s ; retours lus pour 201). Tuteur @1 28,1 %, @5 80,3 %, @20 97,0 %, liste 7 ; témoin @1 13,8 %, @5
80,8 %, @20 97,5 %. Sur les 52 traces qui ont une comparaison `==` : **tuteur @1 71,2 %, @5 92,3 % ; témoin @1 9,6 %, @5 80,8 %.**

**Lecture.** Quand le test compare le résultat à une valeur, la valeur au retour désigne la bonne variable 71 fois sur 100 en tête
(témoin 10) : c'est l'apport propre de l'exécution le plus net de ce chantier, et il demande une donnée que le greffon de P4 n'écrivait
pas. Sans comparaison (151 traces : une exception plus loin, `TypeError`, `KeyError`), la valeur attendue n'est pas connue et le tuteur
retombe au témoin.

## Cas 19 — le trou d'une nouvelle branche sœur, lu dans sa constante (mesure `code-119`)

**De quoi on parle.** Une **chaîne de branches sœurs** (G4) est `if V == c1: … elif V == c2: … elif V == c3: …`. Quand la nouvelle
branche a la même forme qu'une sœur, ses **feuilles** (noms, attributs, constantes du corps) se recopient là où les sœurs sont d'accord ;
là où elles diffèrent, c'est un **trou**. G4 a mesuré que 48,2 % des trous se lisent dans la constante de la branche une fois normalisée
(`'DefaultValue'` → `default_value`). Le tuteur `tuteur_trou_par_constante` propose la valeur du trou :
1. **les règles des sœurs** : pour chaque sœur, quelle écriture de sa constante sa feuille contient, avec quel préfixe et quel suffixe ;
   les **écritures** (`variantes_de_constante`) sont : brute, minuscules, MAJUSCULES, serpent (`default_value`), SERPENT
   (`DEFAULT_VALUE`), collée (`defaultvalue`), chameau (`defaultValue`), Chameau (`DefaultValue`), à tirets, et les mêmes pour le dernier
   segment d'une constante pointée (`'samp.client.receiveCall'` → `receive_call`). Une règle (écriture, préfixe, suffixe) appliquée à la
   nouvelle constante, score = part des sœurs qu'elle explique ; si le fichier contient le même nom à la casse près, ce nom-là aussi
   (`LatlonOptions` produit, `LatLonOptions` écrit) ; si les sœurs ont des entiers en suite arithmétique (4, 3, 2), le terme suivant (0,4) ;
   les valeurs des sœurs elles-mêmes (0,15 × part : un trou `True` / `False`) ;
2. les feuilles du fichier dont la forme normalisée égale (0,3), contient (0,2) ou est contenue dans (0,1) celle de la constante ;
3. les écritures de la constante sans règle (0,05 / 0,02), puis toutes les feuilles du fichier par fréquence (0,01 × part).
Les feuilles du fichier sont relues dans le source, moins celles de la branche tenue à part.

**Cas concret.** `boto/cloudformation/template.py:42`, sujet `name`, branche tenue à part `elif name == 'ParameterKey':` ; sœurs de
même forme `'DefaultValue'` → `self.default_value = value`, `'Description'` → `self.description = value`. Liste : `parameter_key`
(1,061, règle serpent), `parameterkey` (0,53), `parameter-key` (0,51), `parameterKey` (0,51), `ParameterKey` (0,32, la constante dans
le fichier) ; attendu `parameter_key`, rang 1. Autre cas : `astropy/tests/test_logger.py:313`, sujet `level`, sœurs `'DEBUG'` → 4,
`'INFO'` → 3, `'WARN'` → 2, branche `'ERROR'` : `1` (0,4, suite arithmétique) en tête, attendu `1`.

**Mesure.** Les mêmes chaînes que G4 (côté « mesure » du partage par fichier, dernière branche tenue à part) : 292 chaînes, 113 à forme
sœur, 112 trous. Tuteur @1 34,8 %, @5 54,5 %, @20 64,3 % (liste 277 : le repli ferme la liste sur toutes les feuilles du fichier) ; règles
des sœurs et variantes seules (sans le fichier) @1 36,6 %, @5 53,6 %, présent 55,4 % pour une liste de 7 ; sans les règles des sœurs
@1 14,3 % ; témoin (feuilles du fichier par fréquence) @1 0 %, @5 4,5 %, @20 24,1 %. Trous lisibles dans la constante (54) : @1 61,1 %,
@5 85,2 %. L'attendu est présent ailleurs dans le fichier pour 78,6 % des trous. Toutes les chaînes du corpus (côtés compte et mesure ; le
tuteur ne compte rien) : 696 trous, @1 30,6 %, @5 49,3 %, @20 55,3 % (témoin 0,1 / 3,7 / 16,5 %). En tête, 34 des 39 justes viennent des
règles des sœurs, 5 des feuilles du fichier.

**Lecture.** La règle apprise sur deux ou trois sœurs fait l'essentiel : une liste de 7 options contient l'attendu 55 fois sur 100, et
la bonne en tête 37 fois. Les échecs : trous qui ne dérivent pas de la constante (`'U3'` → `b'abc'`, `'incorrect'` → `'yellow'`, des
entiers sans suite), constantes dont l'écriture garde une capitale que les mots ne disent pas (`'latlon'` → `LatLonOptions` quand le
fichier ne l'écrit pas ailleurs), formats (`'iso_year'` → `'EXTRACT(ISOYEAR FROM '`).

## Cas 16 — les arguments et la valeur attendue d'un test (mesure `code-116`)

**De quoi on parle.** G4 propose la forme d'un test (`aff[f] → assert==` : on affecte le résultat de l'appel, puis on compare) ; les trous
du squelette restent : les **arguments** de l'appel et la **valeur attendue**. Deux tuteurs :
- `tuteur_arguments_de_test` : pour un argument (une position, ou `kw:nom` pour un argument nommé), (1) les littéraux des **tests sœurs**
  à la même position (0,6 + 0,2 × part), (2) la **valeur par défaut** du paramètre dans la signature (0,5), (3) les littéraux des sœurs aux
  autres positions, de même type (0,3), (4) les nombres et chaînes de l'énoncé, de même type (0,25), (5) les éléments des conteneurs des
  sœurs (0,15), (6) le repli : les 20 littéraux les plus fréquents de ce type ailleurs (côté « compte », 0,01 × part) ;
- `tuteur_valeur_attendue` : la fonction est **exécutée** sur les arguments dans le bac de C2 (`code_sachable.bac` : un processus fils
  sous `unshare -rn`, sans réseau, minuteur 2 s), la valeur rendue (si elle s'écrit comme un littéral) à 1,0 ; puis les attendus des
  sœurs (0,05) et les littéraux de l'énoncé du même type (0,01).

**Les exemples.** (a) MBPP (full) côté test, 500 tâches, et HumanEval, 164 tâches (références vertes) : chaque test
`assert f(args) == attendu` est tenu à part tour à tour, les autres tests de la tâche sont ses sœurs (pour HumanEval, aussi les exemples
de la docstring, qui font partie de l'énoncé) ; le repli est compté sur MBPP train + validation + prompt. Les littéraux de l'énoncé sont
relus dans le texte de l'énoncé seul : le champ `litteraux` des tâches de C2 contient aussi ceux des tests, donc ceux du test tenu à part
(une première mesure faite avec ce champ donnait @5 39,8 % au lieu de 27,3 % : fuite corrigée). (b) Les vrais fichiers de test du corpus
de G4 côté « mesure » (paquets tiers, `poc/tests/`) : la fonction testée = `G4.fonction_testee`, l'appel tenu à part = le premier appel
de cette fonction dans le test, les sœurs = les appels de cette fonction dans les AUTRES tests du fichier, les défauts lus dans les
définitions de la fonction (5 au plus) dans les fichiers non-test du projet.

**Cas concret, arguments.** MBPP 14 `find_Volume(l, b, h)`, test tenu à part `find_Volume(3, 2, 2) == 6`, sœurs `find_Volume(10, 8, 6)` et `find_Volume(1, 2, 1)` ; pour le 2ᵉ argument la liste est `8` (0,71, sœur), `2` (0,71, sœur), `1` (0,32, autre position), `10`, `6` ; attendu `2`, rang 2. Sur un vrai fichier de test : `poc/tests/test_cle_article.py::test_operations_reecrites_sur_la_cle`, fonction `operations_a_la_cle`, 2ᵉ argument : `'Fame (1936 film)'` (0,8, le même titre que dans un test sœur), puis le repli (`'en'`, `'float32'`, `'UTF-8'`, `'x'`) ; attendu `'Fame (1936 film)'`, rang 1. Cas d'échec : MBPP 11 `remove_Occ(s, ch)`, test tenu à part `remove_Occ("hello","l") == "heo"`,
sœurs `remove_Occ("abcda","a")`, `remove_Occ("PHP","P")` ; pour le 1ᵉʳ argument la liste est `'abcda'` (0,7), `'PHP'` (0,7), `'a'`,
`'P'`, `'abc'` (repli) : `'hello'` n'y est pas — une entrée de test neuve n'est écrite nulle part.

**Cas concret, valeur attendue.** MBPP 11, appel `remove_Occ("hello", "l")` exécuté dans le bac → `'heo'` (1,0, exécution), puis les
attendus des sœurs `'bcd'`, `'H'` (0,025) ; attendu `'heo'`, rang 1.

**Mesure.** Arguments, MBPP + HumanEval (3 736 arguments littéraux ; 24 non littéraux, des objets `Pair(5, 24)`) : @1 8,9 %, @5 27,3 %,
@20 50,7 %, liste 24 ; témoin (tous les littéraux de la spécification dans l'ordre) 5,8 / 18,2 / 26,4 % ; sœurs seules 8,7 / 18,7 /
22,4 % ; MBPP 10,5 / 31,1 / 54,1 %, HumanEval 6,2 / 21,0 / 45,2 % ; appel entier (tous ses arguments dans les k premières) : 0,6 % à
k = 1, 12,4 % à k = 5, 36,0 % à k = 20. Arguments, corpus de G4 (14 940 arguments, dont 8 305 non littéraux — des variables ou des
fixtures — ; 6 635 mesurés) : @1 36,8 %, @5 53,7 %, @20 61,9 % ; avec au moins un appel sœur 42,1 / 61,0 / 70,2 % ; sœurs seules 36,5 /
50,5 / 56,5 % ; défauts seuls 2,3 % (l'argument passé égale la valeur par défaut 2,3 % des fois : un test passe rarement la valeur par
défaut) ; témoin (littéraux des appels sœurs dans l'ordre) 19,3 / 44,7 / 53,3 % ; Cortex seul (96) 7,3 / 14,6 / 17,7 % (liste vide
49 % : un test de Cortex appelle rarement deux fois la même fonction avec des littéraux). Valeur attendue (2 553 tests dont l'appel et
l'attendu sont littéraux) : @1 **99,7 %** quand on compare par `==` (le test écrit passe), 98,3 % au texte près (`240.0` rendu pour
`240` écrit : 37 cas ; un `Counter` non littéral : 6 cas ; un délai : 1) ; sans exécution (attendus des sœurs et énoncé) 12,9 / 30,5 /
33,4 %.

**Lecture.** La valeur attendue d'un test se lit en exécutant la fonction : 99,7 % contre 12,9 % sans exécution — c'est l'apport propre
de l'exécution, net. Mais c'est un test de **caractérisation** : il fige ce que la fonction rend, juste ou non ; il ne vérifie rien si la
fonction est fausse. Les arguments, eux, sont neufs dans la plupart des tests (MBPP : 27 % dans les 5 premières) ; sur les vrais
fichiers de test, la moitié des arguments littéraux répètent une valeur d'un test sœur (sœurs seules @5 50,5 %), et la signature n'aide
presque pas (2,3 %).

## Non fait

- **Cas 15, sorte `version`** : aucun entier rangé sous un nom de version dans les 946 fonctions (les versions de `poc/` sont des
  chaînes ou des constantes de module) : 0 candidat.
- **Cas 15, écart 2** : ni P4 ni ces sauts ne tirent un écart de 2 ; la tranche (14 commits sur 364) est absente de la pondération.
- **Cas 15, borne** : 600 mutations testées sur 1 168 candidates ; 269 tuées. Les 568 restantes n'ont pas été lancées (borne demandée).
- **Cas 16, valeur attendue sur les vrais fichiers de test** : non mesurée ; il faudrait importer les modules des paquets tiers dans le
  bac (dépendances, extensions compilées) ; seuls MBPP et HumanEval (fonctions autonomes) sont exécutés.
- **Cas 16, arguments non littéraux** (8 305 sur 14 940 dans le corpus : variables, fixtures, objets construits) : hors du tuteur.
- **Cas 19** : la normalisation n'invente pas les frontières de mots absentes (`latlon` → `LatLon`) ; pas de lecture des chaînes de
  format (`'iso_year'` → `ISOYEAR`).

## À takalaya

- **Entiers d'un fichier comptés** (cas 15) : la somme lit les entiers du fichier par `ast` ; `form_place_values` (D154) restreint à un
  calque fichier, ou une lecture « littéraux d'un type dans un calque, comptés », la donnerait sans relire le source.
- **Valeurs au retour d'une fonction** (mutation `renvoi`) : des faits `valeur_au_retour {fonction, nom, valeur}` dans la version de la
  tâche, à côté des `valeur_locale` de P4 (côté réflexion : le greffon de P4 pourrait écrire ce que fait `retour_g4b_pytest`).
- **Feuilles d'un fichier par forme normalisée** (cas 19) : `name_keys` / `nodes_with_name` (D151) normalisent déjà le nom ; il manque
  une clé « minuscules, lettres et chiffres » (`DefaultValue`, `default_value`, `DEFAULT_VALUE` → la même clé) pour trouver en un appel
  les noms du fichier qui reprennent la constante d'une branche.
- **Appels d'une fonction dans les tests** (cas 16) : l'arête « teste » demandée par G4, plus les arguments littéraux de chaque appel
  (position ou nom → valeur), pour lire les appels sœurs sans relire les tests.
