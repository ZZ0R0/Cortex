# Lot 2 de PLAN-RAISONNEMENT : composer les propositions sans qu'elles se nuisent (4 novembre 2026)

Agent : lot 2 (Opus). Code neuf : `poc/code_sachable/concours.py` (le concours des propositions et leur départage),
`poc/code_sachable/composes.py` (les composés de takalaya proposés en un pas). Modifiés, l'ancien comportement gardé derrière les options
existantes (§2) : `compositions.py`, `juge_strict.py`, `lignes.py`, `systeme.py`. Test : `poc/tests/test_raisonnement_concours.py`
(6 tests ; la suite `-k "sachable or solveur or marcheur_code or raisonnement"` : 74 verts, 3 sautés). Données :
`poc/data/raisonnement/lot2/`. Rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`.

Méthode (règle de l'utilisateur du 3 novembre, 20 h 45) : AUCUNE mesure sur MBPP test ni sur HumanEval. Le réglage est fait sur MBPP
train (372 tâches, données de développement, avec des bases SANS les références de MBPP train, §6.1), puis vérifié sur MBPP validation
(90 tâches) ; une fumée du système complet tourne sur les 20 premières tâches de validation. La passe de test sera lancée une seule fois
par l'agent d'assemblage.

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10` (`systeme.py lancer`, fichiers `concours.py` et
`composes.py`) ; variante à mesurer aussi si le calcul le permet : la même avec `--accord`.**

## 0. Chiffres bruts

Les termes sont définis au §1 ; « juste » = juste au juge strict de C4c.

1. **MBPP validation, recomposé sans relancer la recherche** (le concours devant la recherche d'I2 ; la recherche d'I2 relue dans son
   fichier du 3 novembre ; 1 000 programmes) : recherche d'I2 seule 7 justes ; compositions d'I5 seules (5, premier vert, l'équivalent
   de `--compositions 5`) 14 ; I1 essayé avant les compositions (l'ordre de la combinaison A de la passe) 12 ; compositions puis I1
   (`--ordre-effets compositions`) 14 ; **concours 5 / 5 / 5 : 17 ; concours 20 / 5 / 10 (la configuration proposée) : 18**, 0 tâche
   perdue contre la recherche seule. Le plafond des proposés (une tâche où au moins un proposé vert est juste) est 17 ; le concours le
   tient ; la 18ᵉ vient de la recherche. Ces chiffres sont avec les compositions tolérantes du §6 ; avec les compositions de la passe :
   compositions seules 13 (la passe, qui relançait la recherche, a mesuré 14 ; la montée est bornée en temps et MBPP 560 n'y est pas
   retrouvé ici), concours 20 / 5 / 10 : 17.
2. **MBPP train** (372 tâches, proposés seuls, sans recherche ; bases sans MBPP train) : compositions seules 47 justes, I1 seul 22,
   composés seuls 28 ; la **réunion** des justes des compositions et d'I1 (premier vert de chacune) 57, la réunion des trois 70 ; **le
   concours rend 71 justes** (règle retenue, k = 20 / 5 / 10), pour un plafond de 82 ; le premier vert dans l'ordre des sources en rend 64.
3. **Fumée du système complet** (20 premières tâches de validation, 1 000 programmes, 90 s, 2 ouvriers) : 4 justes (MBPP 514, 517, 518,
   529 ; la passe : compositions 3, base 2), 0 erreur, 224 s de calcul (compositions de la passe : 234 s), 6,3 s par tâche en médiane.
   Avec `--accord` : 3 justes, 345 s ; MBPP 518, faux dans cette fumée, rejoué après la correction de la règle (§4.4) : juste.
4. **Corrections** : l'`OverflowError` de MBPP 55 venait du juge strict (`juge_strict.egal`), pas des compositions : corrigée, et toute
   exception d'un juge sous l'accord est maintenant attrapée ; le compteur `emploie appris` est posé sous l'accord (§2).

## 1. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles.
Un programme est **vert** quand il passe les trois assertions ; **juste** quand le juge strict de C4c le déclare juste (même valeur que la
référence sur ~260 entrées tirées).

**Un proposé** : un corps `return <expression>` essayé AVANT la recherche, venu d'une **source** :
- « compositions » (I5, `compositions.propositions_de_retour`) : une expression de 1 à 3 opérations (4 par la rencontre au milieu)
  trouvée en exécutant des opérations sur les entrées des assertions. MBPP 581 (validation) : `(b + (s + s)) * b`.
- « effets » (I1) : un appel de bibliothèque que le calque des effets trouve exact sur les trois couples (entrée, sortie attendue).
  MBPP 518 (validation, « racine carrée d'un carré parfait ») : `math.isqrt(num)`.
- « composés » (nouveau, §5) : une expression vue dans les fonctions d'entraînement, rangée comme nœud composé de takalaya, instanciée
  avec les paramètres de la tâche. MBPP train 696 : `[x + y for x, y in zip(list1, list2)]`.

**Le défaut constaté à la passe du 4 novembre** : les sources se nuisent quand on les met bout à bout. Dans l'ordre de la passe (I1, puis
les compositions), le premier vert est rendu ; sur MBPP 518, `math.isqrt(num)` d'I1 est vert aux trois assertions (les trois nombres sont
des carrés parfaits) et faux au juge strict ; il passe avant `math.sqrt(max(num, 0))` des compositions, juste. Sur MBPP test, la réunion
des justes des compositions (75) et d'I1 (59) compte 89 tâches.

**Le concours** (`concours.concourir`) : tous les proposés des trois sources sont essayés sur les assertions visibles ; leurs verts sont
exécutés sur 200 entrées tirées sans la référence (le générateur du juge strict appliqué aux seules assertions visibles, autre graine,
`accord.entrees_sans_reference`) ; deux verts qui rendent les mêmes valeurs sur ces entrées forment **une classe**. Le gagnant est choisi
par une règle de départage (§4) qui n'emploie que l'énoncé, les assertions visibles et ces entrées. MBPP 518 : 22 verts, 10 classes ;
`math.isqrt(num)` est dans la classe de `math.sqrt(num) // 1` (entiers), `math.sqrt(max(num, 0))` dans une autre ; le gagnant est le
second (§7.1).

## 2. Les corrections (point 1 du lot)

### 2.1 MBPP 55 : `OverflowError: int too large to convert to float`

MBPP 55 (« t-nth term of geometric series », `def tn_gp(a, n, r):`) : la première composition verte est `a * r * r ** (a + 2)`. Sur les
entrées tirées du juge strict (grands entiers), elle rend un entier de milliers de chiffres ; la référence rend un flottant (`math.pow`) ;
`juge_strict.egal` appelait `math.isinf(a)` sur l'entier, qui lève `OverflowError`. Sous l'accord, le juge est appelé dans
`systeme.resoudre_avec_accord`, sans garde : l'erreur marquait la tâche entière « non résolue ». Trouvé en rejouant le programme rendu
dans le juge (trace : `juge_strict.py`, `egal`, ligne `math.isinf(a)`), sans lire le verdict.

Corrections :
- `juge_strict.egal` : sur `OverflowError` (et pour la branche des complexes), l'égalité exacte de Python (`10 ** 400 == 1e300` →
  False, sans conversion). Le verdict ne change pour aucun cas qui ne levait pas (test `test_raisonnement_concours_juge_entier_trop_grand`).
- `systeme.resoudre_avec_accord` : une exception d'un juge est attrapée ; le vert est compté faux, `verdict_strict` = « erreur du juge »,
  le message gardé dans `erreur_juge`.
- `compositions.py` : l'évaluation des propositions sur les entrées tirées (le filtre d'ambiguïté d'I5) est bornée à 50 ms par
  proposition et par entrée, et une valeur hors des bornes de `__ok` (entier de plus de 18 chiffres, liste de plus de 300 éléments) y
  compte comme une erreur (`__eval_borne`) ; avant, `a * r * r ** (a + 2)` sur une entrée tirée à grands exposants pouvait bloquer tout
  l'appel du fils jusqu'à sa borne de 9 s, et la tâche perdait toutes ses compositions.

### 2.2 Le compteur des fonctions apprises sous l'accord

`_AvecAppris.resoudre` posait `emploie_appris` sur le premier vert ; sous l'accord, le vert rendu est choisi dans
`resoudre_avec_accord`, qui ne le posait pas (bilans de la passe : 0, alors que MBPP 447 en emploie une). Le compteur est maintenant
posé (ou retiré) sur le vert choisi au plus grand budget.

## 3. L'ordre seul : compositions d'abord, puis I1 (point 2, première partie)

`lignes.solveur_i5(…, ordre_effets="compositions")`, option `--ordre-effets compositions` de `systeme.py` : les compositions sont essayées
avant les propositions d'I1. Défaut « i1 » = l'ordre de la passe (inchangé). Recomposé sur la validation : 14 justes (« i1 » : 12 ;
MBPP 514 et 518 perdus quand I1 passe d'abord). C'est un ordre, pas un départage : un vert faux des compositions passe encore avant un
juste d'I1.

## 4. Le concours et sa règle de départage (points 2 et 3)

### 4.1 Les traits d'un vert, sur des cas

Chaque vert reçoit, sans la référence :
- **violations** : le nombre de (propriété, entrée tirée) où sa sortie contredit la batterie d'I6 (`accord.batterie` : les propriétés que
  l'énoncé annonce et que les trois tests confirment). MBPP 404 (test, cité par I6) : `return a` viole « minimum » sur `minimum(8, 2)`.
- **sorte attendue** : au moins 90 % de ses sorties ont la sorte des sorties attendues (`accord.type_attendu_respecte`).
- **littéral recopié** : il contient un littéral des tests absent de l'énoncé (`accord.recopie_un_litteral`, `x // 383`).
- **exceptions** : la part des 200 entrées tirées où il lève. MBPP 518 : `math.sqrt(num)` lève sur 28 % (nombres négatifs),
  `math.sqrt(max(num, 0))` sur 0 %.
- **relecteur** (`concours.relecteur`, nouveau) : combien de mots distincts des noms qu'il appelle l'énoncé écrit, les noms coupés en mots
  (`bisect_left` → bisect, left). MBPP train 736 (« locate the left insertion point ») : `bisect.bisect_left(a, x)` → 1,
  `bisect.bisect_right(a, x)` → 0. Celui d'I6 (`accord.noms_de_l_enonce`) ne coupe pas les noms et donne 0 aux deux.
- **coût** : le nombre d'opérations de l'expression rendue (`compositions.nombre_d_operations` ; un vert de la recherche est d'abord
  ramené à sa forme réduite d'I6 : `v2 = E` / `return v2` → `return E`).
- **constantes hors énoncé** (`concours.constantes_hors_enonce`) : les nombres du corps qui ne sont ni 0, ni 1, ni écrits dans l'énoncé.
  MBPP train 764 (« count numeric values in a given string ») : `max(1, 10 // len(str))` → 1 ; `len([x for x in str if x.isdigit()])` → 0.
- **masse de la classe** : Σ 2^−coût de ses membres. Un comportement que plusieurs expressions courtes distinctes écrivent pèse plus.
  MBPP train 814 (aire d'un losange) : la classe de `p * q / 2` contient `p * q / 2`, `p / 2 * q`, `q / 2 * p`, `p * (q / 1) / 2`.
- **fréquence du corpus pour l'énoncé** : si l'expression est un composé du calque (§5), (mots de la tâche partagés avec les noms des
  fonctions où il apparaît, compte, compte dans le même ordre de lecture des paramètres).

### 4.2 La règle retenue, « relecteur_cout_constantes_masse »

Chaque filtre n'écarte que s'il reste un vert : (1) le moins de violations ; (2) la sorte attendue ; (3) pas de littéral recopié ; (4) les
exceptions : ne gardent que les verts à moins de 5 points de la plus petite part (une entrée tirée peut être hors du domaine : une
exception de plus sur 200 ne compte pas). Puis, entre les classes, dans cet ordre : le plus haut relecteur, le plus petit coût, le moins de
constantes hors énoncé, la plus grande masse, la fréquence du corpus, le rang dans l'ordre des sources. Dans la classe : le programme qui a
le moins de nœuds.

**Le report** (`differer`, actif par défaut, sans l'accord) : un gagnant qui viole la batterie n'est pas rendu tout de suite ; la recherche
d'I2 tourne avec le budget restant, et le gagnant n'est rendu que si elle ne trouve aucun vert. Raison mesurée sur MBPP train : 15
gagnants violent la batterie, 14 sont faux.

### 4.3 Le réglage, sur MBPP train (372 tâches, proposés seuls)

Lecture de la dernière ligne : sur les 372 tâches, 162 ont au moins un proposé vert parmi les 20 premières compositions, les 5
premières propositions d'I1 et les 10 premiers composés ; 82 ont au moins un vert juste (le plafond) ; rendre le premier vert dans l'ordre compositions → effets →
composés en donne 64 justes ; la règle d'I6 (« batterie » puis le premier) 65 ; la règle retenue 71.

| sources | k | tâches à vert | plafond | premier | batterie (I6) | « concours » (sources d'abord) | règle retenue |
|---|---|---|---|---|---|---|---|
| compositions | 5 | 139 | 50 | 47 | 48 | 46 | 48 |
| effets (I1) | 5 | 42 | 30 | 22 | 23 | 23 | 24 |
| composés | 5 | 41 | 30 | 28 | 28 | 28 | 28 |
| compositions + effets | 5 / 5 | 148 | 64 | 53 | 54 | 55 | 56 |
| compositions + composés | 5 / 5 | 159 | 68 | 62 | 63 | 60 | 65 |
| les trois | 5 / 5 / 5 | 162 | 77 | 64 | 65 | 65 | 70 |
| les trois | 20 / 5 / 10 | 162 | 82 | 64 | 65 | 65 | **71** |

- La première règle écrite (« concours » : le nombre de SOURCES distinctes de la classe d'abord) ne gagne rien : deux sources qui rendent
  un même comportement faux sont fréquentes (MBPP train 814 : `(p - q) ** 2` est à la fois une composition et un composé, et passe devant
  `p * q / 2`). Le relecteur et le coût d'abord gagnent 5 tâches sur le premier vert (64 → 69) ; la masse en ajoute 2 (71) ; les
  constantes 0 sur train (elles tranchent MBPP 518 sous l'accord, §4.4). Avec les compositions de la passe (sans la tolérance du §6) : premier
  61, règle retenue 67, plafond 78.
- Variantes essayées sans gain sur train : exceptions avant la batterie, sans le filtre des exceptions (71 = 71), la fréquence du corpus
  avant le coût (−3), la masse seule (68).
- Gagnées par la règle retenue contre le premier vert (k = 20 / 5 / 10) : MBPP train 611, 632, 693, 697, 736, 764, 786, 805, 847, 892 ;
  perdues : 814, 827 (§7.2), 948.
- Ce que le concours ne rend pas sur train alors qu'un juste existe (11 tâches) : surtout des paires que rien de la tâche ne sépare
  (`string.split()` contre `string.split(' ')`, MBPP train 708 ; `string.count(char)` contre `list(string).count(char)` qui diffèrent
  quand `char` a plusieurs lettres, 666 ; `statistics.mode` contre `list1[0]` pour « l'élément le plus fréquent », 658).

### 4.4 Sous l'accord

Avec `--accord` (I6), la recherche continue jusqu'au budget ; les verts du concours (relevés par `accord.BacQuiContinue` aux rangs 1 à n)
et ceux de la recherche (source « recherche ») sont départagés par la même règle (`concours.choisir_avec_accord`), au lieu de la règle
d'I6. Fumée : MBPP 518 rendait d'abord `math.sqrt(max(2, num))`, faux (les classes de `max(num, 0)`, `max(num, 1)` et `max(num, 2)` étaient
à égalité de relecteur, de coût et de masse, et l'ordre des compositions n'est pas le même d'un tirage à l'autre : la montée est bornée en
temps) ; le critère des constantes hors énoncé, ajouté alors, rend `math.sqrt(max(0, num))`, juste.

## 5. Les compositions par les nœuds composés de takalaya (point 4, décision 3 de l'utilisateur)

### 5.1 Ce qu'est un composé proposé, sur un cas

**Un gabarit composé** (`composes.gabarit_d_expression`) = une sous-expression d'une fonction d'entraînement dont tous les noms libres
sont des paramètres de la fonction, des natifs purs (`len`, `sorted`, `sum`, `zip`…) ou des modules de la bibliothèque standard (`math`,
`re`, `collections`…), qui contient au moins une opération et au plus 10. Les paramètres sont renommés A, B, C dans l'ordre où l'expression
les lit ; les variables liées (compréhension, lambda) x, y, z. Exemple : une fonction de la fabrique d'I4
`def list_intersection(l1, l2): return [v for v in l1 if v in l2]` donne `[x for x in A if x in B]`. Une méthode qui modifie son receveur
(`A.sort()`), un itérateur rendu nu (`map(…)`), un paramètre réaffecté dans le corps sont écartés.

**Les sources, toutes côté entraînement** : les références de MBPP train et prompt (382), les 12 000 fonctions courtes du corpus de C4
(lues par C4 dans les bases `code-*.rkyv`, côté train de P3), les 3 056 fonctions du corpus de la fabrique d'I4. Un gabarit est gardé s'il
revient dans au moins 2 fonctions, ou s'il vient de MBPP train. Résultat : **2 168 gabarits** (1 657 à une entrée, 433 à deux, 78 à trois ;
281 de plus de 3 opérations) ; sans MBPP train (base de réglage) : 1 843. Construction : 6 s.

**Rangés dans takalaya** (`composes.construire`, base `poc/data/raisonnement/lot2/composes.rkyv`, calque `composés`) : un gabarit = un
nœud composé `composé{forme: forme:<texte>}` de compte = nombre de fonctions ; liens comptés `mot` (mots des noms des fonctions où il
apparaît), `source`, `arité`, `coût`, `module`, `ordre` (l'ordre dans lequel ces fonctions lisent leurs paramètres rapporté à la signature :
« 01 » pour `[x for x in a if x in b]` dans `intersection(a, b)`). Relu une fois par processus (`composes.gabarits`).

**Proposer à une tâche** (`composes.candidats_composes`) : chaque gabarit d'arité ≤ nombre de paramètres reçoit chaque affectation
injective de A, B… aux paramètres ; toutes les instances (1 657 à 4 180 par tâche) sont exécutées dans le bac, un appel de 50 ms au plus
chacune, en 0,1 à 0,2 s ; celles qui rendent les trois sorties attendues sont rangées par (paramètres laissés de côté, mots de la tâche
partagés, compte, coût). Un composé choisi est UN pas, quel que soit son nombre d'opérations.

### 5.2 Ce que les composés apportent

Sur MBPP train (sans MBPP train dans la base), les composés seuls ont un vert juste sur 30 tâches ; sur 13 d'entre elles, aucune autre
source n'en a. Exemples : `[x + y for x, y in zip(list1, list2)]` (MBPP train 696, 728, 729 : une compréhension sur deux listes, hors de
l'ensemble fixé des compositions), `re.findall('[A-Z][^A-Z]*', text)` (647, 956 : un motif de regex du corpus), `[test_tup[x:x + N] for x
in range(0, len(test_tup), N)]` (921, 5 opérations), `number * (number + 1) * (2 * number + 1) / 6` (935, 6 opérations), `list(dict.fromkeys(l
or []))` (932). Des verts justes venus des composés, 42 coûtent 1 opération, 16 deux, 11 trois, 4 au-delà.

Sur MBPP validation (base complète), 2 des 17 justes du concours viennent des composés seuls, et 6 autres sont proposés aussi par un
composé (`sum(test_tup)`, `max(list1)`, `max(nums) - min(nums)`…). Les deux premiers, MBPP 542 (`re.sub('[ ,.]', ':', text)`) et 563
(`re.findall('"(.*?)"', text)`), **viennent d'un composé vu seulement dans MBPP train** : MBPP a des
tâches presque identiques entre ses parts (« replace spaces, commas, or dots with a colon » existe dans train). C'est permis par le
protocole (la connaissance de train est permise, comme la table `compositions.rkyv` d'I5), mais c'est une recopie du train, pas une
composition : le même effet jouera sur MBPP test.

### 5.3 Pourquoi pas les formes D138 directement

La forme d'un composé de `code-*.rkyv` (D138, `form_key`, `nodes_of_form`) abstrait toutes ses feuilles, noms appelés compris
(`sorted(set(a))` et `list(map(b))` ont la même forme), et une compréhension est un calque dont la forme ne lit pas le contenu
(`[x for x in a if x in b]` et `[f(y) for y in a]` ont la même forme). Une forme D138 ne s'instancie donc pas en expression exécutable.
Les textes ont été lus par la source des fonctions (D161 ; le jeu court de C4 a été lu ainsi), et rangés comme composés d'un calque à
nous.

## 6. Les compositions tolérantes aux entrées tirées (point 3)

### 6.1 Le défaut

Pendant la montée, I5 calcule chaque expression sur les entrées visibles ET sur 4 entrées tirées ; une opération qui lève sur UNE entrée
tirée retirait l'expression. MBPP train 623 (« n-th power of each element of a list ») : `[x ** n for x in nums]` lève sur une entrée tirée
où n > 64 (`__pow` borne l'exposant) ; elle était retirée, et seules restaient des écritures détournées, de 3 opérations
(`[x ** n for x in tuple(nums)]`, `[x ** n for x in [x for x in nums if x]]`).

### 6.2 La correction

`compositions.composer(…, tolerer_tirees=True)` (`tol` dans le fils) : sur une entrée tirée, l'échec vaut une valeur d'erreur `__ERR`
(et toute opération sur `__ERR` aussi) ; seules les entrées visibles doivent réussir. Défaut `False` = le comportement de la passe ;
le concours l'active (`concours.TOLERER_TIREES = True`). MBPP train 623 : `[x ** n for x in nums]` revient au 2ᵉ rang. Effet : compositions
seules sur train 43 → 47 justes ; le concours sur train 67 → 71 ; sur la validation, 17 → 18.

## 7. Deux cas concrets

### 7.1 Un succès : MBPP 518 (validation), « find the square root of a perfect number »

`def sqrt_root(num):`, trois assertions sur des carrés parfaits (`sqrt_root(4) == 2`…). Le concours a 22 proposés verts : 20
compositions (`math.sqrt(num)`, `math.sqrt(num) // 1`, `math.sqrt(max(num, 0))`, `max(1, math.sqrt(num))`…), `math.isqrt(num)` d'I1,
`int(math.sqrt(num))` des composés ; 10 classes sur les 200 entrées tirées. Le départage : aucune violation (la batterie est vide) ; les
exceptions écartent les classes qui lèvent sur 28 % des entrées (nombres négatifs : `math.sqrt(num)`, `math.isqrt(num)`) ; restent les
classes de `math.sqrt(max(num, 0))`, `math.sqrt(max(num, 1))`, `math.sqrt(max(num, 2))`, de même coût (2) ; les constantes hors énoncé
écartent la troisième ; les deux premières ont la même masse (un membre chacune) et l'ordre des compositions rend la première. Rendu : `return math.sqrt(max(num, 0))`, juste. Dans l'ordre de la passe
(I1 d'abord), `math.isqrt(num)` était rendu, faux.

### 7.2 Un échec : MBPP train 827, « sum a specific column of a list in a given list of lists »

`def sum_column(list1, C):`. Deux verts : `sum([x[C] for x in list1])` (juste) et `(2 + (2 ^ C)) * len(list1)` (une coïncidence sur les trois
tests). Le juste lève `IndexError` sur 34 % des entrées tirées (la colonne C n'existe pas dans les lignes tirées ; la référence lève
aussi, et le juge strict ne compte pas ces entrées) ; le faux ne lève jamais. Le filtre des exceptions garde le faux. Un critère qui
distingue « lève parce que l'entrée est hors du domaine » de « lève parce que le programme est faux » demanderait le domaine de la
fonction, que la tâche ne donne pas ; retirer le filtre des exceptions laisse le total inchangé sur train (71) : il garde 827 et perd
893.

### 7.3 MBPP 249 (test, cité par la mission) : l'ordre de la seconde liste

Le rapport de la passe : `[x for x in array_nums1 if x in array_nums2]` (composition, vert, faux) passe avant le juste de la recherche
`[v1 for v1 in array_nums2 if v1 in array_nums1]`. La mission demandait de préférer la forme la plus fréquente du corpus pour l'énoncé.
**Le corpus d'entraînement dit le contraire** : le gabarit `[x for x in A if x in B]` revient dans 6 fonctions (dont `intersection(a, b)` et
`list_intersection(l1, l2)` de la fabrique), et toutes lisent leurs paramètres dans l'ordre de la signature (motif « 01 »), c'est-à-dire
l'ordre de la PREMIÈRE liste. La fréquence du corpus est rangée (`ordre`, §5.1) et entre dans la règle, mais elle choisirait l'écriture
fausse pour MBPP 249. Ce qui pourrait le trancher : sous l'accord, le vert de la recherche (forme réduite `return [v1 for v1 in array_nums2
if v1 in array_nums1]`, coût 2) entre dans la classe de l'écriture juste et augmente sa masse ; non mesuré (MBPP 249 est dans test).

## 8. La lecture

1. **Mettre les sources ensemble ET départager rapporte plus que chacune et plus que leur réunion** : sur train, compositions 47,
   réunion compositions ∪ I1 57, réunion des trois sources 70, concours 71 ; sur la validation, compositions 14, concours 18. Le gain vient
   pour l'essentiel de l'ajout de sources (premier vert des trois : 64 sur train, contre 47) et ensuite du départage (+7).
2. **Ce qui départage, ce sont des traits du programme, pas le vote** : le relecteur (les mots de l'énoncé dans les noms appelés) et la
   plus petite composition. Compter les sources qui s'accordent ne marche pas plus que les variantes d'I6 : deux sources petites et
   voisines (compositions et composés) tombent ensemble sur la même coïncidence.
3. **Les composés de takalaya apportent des expressions qu'aucune montée pas à pas n'atteint** (zip, regex, formules de 5 à 6 opérations),
   choisies en un pas. Sur la validation, une partie de leur gain est une recopie de MBPP train (tâches presque identiques entre les
   parts) : à lire comme telle sur test.
4. **Le reste est hors de portée de la tâche** : des paires que seule la référence sépare (MBPP 249 côté test, 708 et 666 côté train), et
   des tâches où aucun proposé vert n'est juste (sur train, 80 tâches à vert sans aucun juste parmi 162).
5. **Le juge de ligne d'I7 n'entre pas dans le départage** : un proposé est un corps `return E` d'une seule ligne, et le juge d'I7 note une
   ligne par les propriétés de sa valeur sur les entrées VISIBLES ; tous les verts d'une tâche y ont la même valeur (la sortie attendue),
   donc le même score. Il servirait sur les valeurs intermédiaires d'une expression (le `tuple(nums)` de `[x ** n for x in tuple(nums)]`) :
   non fait.

## 9. Non fait

- Aucune mesure sur MBPP test ni HumanEval (règle de la passe unique). Les chiffres de validation sont recomposés (le concours devant le
  fichier de la recherche d'I2 du 3 novembre, borne prudente comme `compositions.combiner`), sauf la fumée de 20 tâches.
- La variante `--accord` n'a été vérifiée que sur 20 tâches de validation ; son effet sur MBPP 249 n'est pas mesurable sans test.
- Le juge de ligne d'I7 sur les valeurs intermédiaires d'une composition (§8.5).
- Les gabarits composés à trous (`sum(⟨f(x)⟩ for x in A if ⟨p(x)⟩)`, une feuille remplie par une composition) : seuls les composés clos
  sur les paramètres sont proposés.
- Les composés lus dans tout le corpus des bases `code-*.rkyv` (ici : 15 056 fonctions déjà extraites par C4 et I4, pas les millions de
  fonctions des bases).
- Sur la machine libre, une collecte sur train prend 35 min à 2 ouvriers (le juge strict de chaque classe compris) ; la consigne de
  2 processus de calcul a été tenue.

## 10. À takalaya

- Une forme qui garde les noms appelés et lit le contenu d'une compréhension (une variante de `form_key` avec la tête des appels et le
  corps des calques de compréhension) : les gabarits composés pourraient alors venir de `nodes_of_form` sur les bases entières au lieu
  d'un calque rempli par Python (§5.3).
- Un composé « à trous » (une place libre `⟨?⟩` comme partie) et `nodes_of_form` sur un gabarit partiel : les composés compatibles avec un
  préfixe (la coopération de la décision 1) liraient takalaya au lieu d'une table.
- Ranger les effets d'un composé exécuté (le lien `vert_juste` est déclaré dans le schéma du calque, pas encore rempli) : sur quelles
  tâches d'entraînement il est vert et juste.

## 11. Fichiers et commits

- `poc/code_sachable/concours.py` (`concourir`, `departager_traits`, `solveur_concours`, `choisir_avec_accord`, `combiner`, commandes
  `collecter`, `regles`, `combiner`) ; `poc/code_sachable/composes.py` (`construire`, `gabarits`, `candidats_composes`, commande
  `construire [--sans-mbpp]`, `essayer`).
- Modifiés : `compositions.py` (`tolerer_tirees`, `__eval_borne`), `juge_strict.py` (`egal`), `lignes.py` (`ordre_effets`), `systeme.py`
  (`--concours`, `--composes`, `--ordre-effets`, `--dossier`, `moteur_concours`, juge gardé et `emploie_appris` sous l'accord, compteur
  « vert par le concours »).
- Données (`poc/data/raisonnement/lot2/`) : `composes.rkyv`, `composes-sans-mbpp.rkyv` ; collectes `concours-mbpp-full-train-c20-e10-n10-
  sans-connues.jsonl` (compositions tolérantes) et `…-strictes.jsonl`, `concours-mbpp-full-validation-c20-e10-n10.jsonl` et `…-strictes.jsonl`
  (chaque vert avec ses traits et le verdict du juge strict de sa classe) ; fumées `fumee-concours-n20.*`, `fumee-concours-accord-n20.*`,
  `fumee-concours-accord-518.*`. Deux fichiers partiels d'une collecte arrêtée par moi-même (ma propre sortie, avant la base sans MBPP)
  ont été effacés de ce dossier.
- Commits : 5ebba6a, 68483ae, acd64b4, et celui de ce rapport.

## 12. Pour la passe

**PRÊT POUR LA PASSE : `--concours --compositions 20 --effets 5 --composes 10`**, fichiers `poc/code_sachable/concours.py`,
`poc/code_sachable/composes.py` (base `poc/data/raisonnement/lot2/composes.rkyv`, construite ; `compositions.rkyv` d'I5 lue comme avant).
Commande : `./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.systeme lancer --cote test --budget 1000 --ouvriers 4
--concours --compositions 20 --effets 5 --composes 10 --sortie test-concours`. Réglée sur MBPP train et vérifiée sur MBPP validation
(18 justes recomposés contre 14 pour les compositions seules). Variante, si le calcul le permet : la même avec `--accord` (≈ +50 % de
calcul sur la fumée). Les justes à 10 programmes baissent par construction (les ~25 proposés sont tous comptés avant le gagnant) ; le
chiffre à comparer est celui à 1 000.
