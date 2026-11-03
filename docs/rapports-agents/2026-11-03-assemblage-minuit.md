# L'assemblage du système Cortex (3 novembre 2026, pas « assemblage-minuit »)

Agent : assemblage (Opus). Code neuf : `poc/code_sachable/systeme.py` ; test : `poc/tests/test_raisonnement_systeme.py`. Données :
`poc/data/raisonnement/assemblage-minuit/` (un `.jsonl` par mesure, un `.bilan.json`). Rien de modifié dans les modules des autres
(`recherche_valeurs.py`, `recherche_blocs.py`, `effets.py`, `abstractions.py`, `accord.py`, `compositions.py`, `lignes.py`, `boucle.py`,
`juge_strict.py`) : `systeme.py` les importe.

État : lanceur écrit, fumées faites ; **la passe unique de tests attend que toutes les pièces soient marquées « PRÊT POUR LA PASSE »**
(changement de méthode décidé par l'utilisateur à 20 h 45 : d'abord tout concevoir, puis une seule passe de tests ; l'échéance de minuit
est levée). Aucune mesure sur MBPP test n'a été lancée par ce pas.

## 0. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles.
Cas réel, MBPP 514 (validation) : « Write a function to find the summation of tuple elements in the given tuple list. »,
`def sum_elements(test_tup):`, assertion visible `sum_elements((7, 8, 9, 1, 10, 7)) == 42`. Un programme est **vert** quand il passe les
trois assertions ; il est **juste** quand le juge strict de C4c le déclare juste (le programme et la référence rendent la même valeur sur
~260 entrées tirées) ; l'**ancien juge** compare sur des entrées voisines des tests et sur les assertions cachées. Le **budget** = le
nombre de programmes complets essayés (exécutés avec les assertions visibles) avant le vert rendu.

**La base** = la recherche dirigée par les valeurs d'I2 (`recherche_valeurs.solveur_valeurs`, λ = 4, λ_o = 4) : à chaque instruction
complète du corps, le début du programme est exécuté sur les entrées visibles, la valeur de chaque variable est comparée à la sortie
attendue, et la file de la recherche est rangée par cet écart ; les débuts qui lèvent une exception sont coupés avec toutes leurs suites.
MBPP 514 : `return tuple(test_tup)` n'est pas offert (il rend un n-uplet, l'attendu est un nombre) ; `return sum(test_tup)` est le premier
programme essayé, vert et juste.

## 1. Le lanceur : `systeme.py`

`python -m code_sachable.systeme lancer [options]` construit un moteur de recherche (`construire(options, budget, temps)`) et le passe sur
un jeu ; chaque vert rendu est jugé par les deux juges, plus le « strict corrigé par la lecture » de C4c (`juge_strict.juste_a_la_lecture`,
une liste de tâches dont la lecture humaine a corrigé le juge strict). Chaque option branche une pièce :

1. **`--effets K`** (I1, `effets.py`) : avant la recherche, le calque des effets reçoit les couples (entrée, sortie attendue) des
   assertions visibles et propose des appels de bibliothèque qui les transforment l'une en l'autre ; ses K premières propositions exactes
   (filtrées par I2 : aucune qui recopie un littéral des tests, aucune quand les trois sorties sont des booléens) deviennent des programmes
   `return <proposition>` essayés d'abord, comptés dans le budget. MBPP 12 : `return sorted(M, key=sum)` est le premier programme.
2. **`--appris`** (I3, `abstractions.py`) : les 88 fonctions apprises (des morceaux qui reviennent dans des solutions vérifiées de MBPP
   train, écrits en fonction : `def appris_3_even(p0): return sum(b0 for b0 in p0 if b0 % 2 == 0)`) entrent dans les listes de gabarits
   comme options `appris:<nom>`. I3 ne les branchait que sur le solveur de l'énoncé (`abstractions.solveur_appris`) ; ici le même
   branchement (trois méthodes : `_constructible`, `_modele`, et le texte rendu) est refait en **mélange** (`_AvecAppris`, une classe posée
   devant celle du moteur) pour se poser sur le solveur par les valeurs. Une différence de fond : la recherche par les valeurs exécute des
   DÉBUTS de programme ; elle découpe le texte rendu à la première ligne (`def f(...)`), donc les définitions des fonctions apprises ne
   peuvent pas être mises en tête du texte. Elles vont dans le `setup` des exécutions (les 88 définitions, ~35 Ko), et PAS dans le `setup`
   que lit la portée au départ de la tâche : sinon leurs 88 noms deviendraient des variables offertes aux trous de nom. Le programme rendu
   commence par les seules définitions qu'il emploie.
3. **`--blocs`** (suite d'I2, `recherche_blocs.py`) : un autre moteur, sous-classe du premier — les valeurs aussi à l'intérieur d'une
   boucle dont le corps est encore partiel (`v1 = []` / `for v2 in nums:` / `v1.append(v2 * v2)` → `v1` = `[1, 4, 9]` pour `nums = [1, 2,
   3]`), et la valeur d'un `return` dont il ne manque que des mots-clés (`return sorted(M, key=⟨?⟩)` exécuté comme `sorted(M)`).
4. **`--lignes`, `--compositions K`** (I5, `lignes.py`, `compositions.py` ; non poussés à l'heure de ce rapport, branchés sur leur
   interface documentée) : par le solveur d'I5 (`lignes.solveur_i5`). `--lignes` : au trou d'instruction, des **gabarits de ligne**
   (une instruction entière déjà vue dans les solutions d'entraînement, dont les choix de structure sont fixés et les noms laissés en
   trous : `for ⟨cible⟩ in range(1, ⟨nom⟩ + 1): ⟨nom⟩.append(⟨nom⟩)`) sont offerts à côté des formes. `--compositions K` : les K
   premières expressions de 1 à 3 opérations qui rendent les sorties attendues (MBPP 112 → `return (diameter + height) * 2`) sont
   essayées d'abord, après celles d'I1. Avec `--blocs` : `solveur_i5` construit sa classe sur `recherche_valeurs.solveur_valeurs`, qu'il
   importe au moment de l'appel ; pendant cet appel seulement, ce nom est remplacé par `recherche_blocs.solveur_blocs` (`moteur_i5`), et la
   classe d'I5 se pose sur le moteur des blocs.
5. **`--accord`** (I6, `accord.py`) : la recherche ne s'arrête plus au premier vert ; derrière l'enveloppe `BacQuiContinue` d'I6, chaque
   vert est relevé puis rendu « rouge » à la recherche, qui continue jusqu'au budget dans le même ordre. Les verts sont exécutés sur ~110
   entrées tirées sans la référence ; ils sont groupés par comportement (mêmes sorties partout) ; le groupe retenu est celui qui a le plus
   de variantes d'écriture distinctes, puis celui dont un programme emploie le plus de mots de l'énoncé, puis le plus tôt trouvé ; dans le
   groupe, le programme le plus simple (règle `accord_formes_relecteur`, la règle par défaut d'I6). Le choix est refait à chaque budget
   (10, 100, 1 000) parmi les verts trouvés jusque-là. Parce que l'ordre de la recherche est le même jusqu'au premier vert, **une mesure
   avec `--accord` donne aussi la colonne « premier vert » = la même composition sans l'accord** : la passe n'a pas à mesurer deux fois.
   Deux réglages de l'assemblage : (a) l'enveloppe d'I6 telle quelle gardait pour elle l'écriture `bac.delai = 0,2 s` de la recherche par
   les valeurs (les débuts de programme auraient tourné avec 0,5 s) : l'écriture de `delai` est renvoyée au vrai bac ; (b) au plus 200
   verts par tâche sont exécutés pour l'accord (borne de temps).
6. **`--reseau <modèle>`** (C6, `boucle.py`) : la recherche à réseau de C4 suite / C6 (`boucle.RechercheBoucle` : meilleur d'abord, score
   log p_tuteur + 1 · log p_réseau du marcheur) est un AUTRE moteur, qui n'exécute aucun début de programme ; rien d'I2 ne s'y pose, et
   `--effets`, `--blocs`, `--compositions`, `--accord` y sont refusés. Seul `--appris` s'y branche (par `boucle._environnement_et_tuteurs`).
   Le réseau tourne sur le processeur (consigne commune : pas de carte graphique ; C6 passait par la carte).

Un `MemoryError` sur une tâche (C6 l'a vu vers la 260ᵉ tâche : les caches des tuteurs grossissent dans un même processus) vide les caches
connus du moteur et refait la tâche une fois.

## 2. Les fumées (20 premières tâches de MBPP validation, 1 000 programmes, 90 s par tâche, 2 ouvriers)

Une fumée vérifie que la composition tourne de bout en bout (recherche, deux juges, bilan) sans erreur ; sur 20 tâches elle ne mesure
rien. Les 20 tâches : MBPP 511 à 530. Toutes les compositions trouvent les mêmes deux justes stricts (MBPP 514 « somme des éléments d'un
n-uplet », `return sum(test_tup)` ; MBPP 517 « plus grand positif d'une liste ») ; aucune erreur.

Lecture de la ligne `--effets 5` : 6 tâches ont un vert dans les 1 000 premiers programmes, dont 5 venus d'un programme d'I1 essayé avant
la recherche ; 2 justes au juge strict, 3 à l'ancien juge ; 6,2 s par tâche en médiane.

| composition | verts à 10 / 100 / 1 000 | justes stricts | ancien juge | secondes par tâche (médiane) | calcul total (s) |
|---|---|---|---|---|---|
| base | 3 / 3 / 4 | 2 / 2 / 2 | 3 / 3 / 3 | 6,4 | 232 |
| `--appris` | 3 / 3 / 4 | 2 / 2 / 2 | 3 / 3 / 3 | 8,7 | 252 |
| `--blocs` | 3 / 3 / 4 | 2 / 2 / 2 | 3 / 3 / 3 | 7,9 | 285 |
| `--effets 5` | 5 / 5 / 6 | 2 / 2 / 2 | 3 / 3 / 3 | 6,2 | 206 |
| `--accord` (et sa colonne « premier vert ») | 3 / 3 / 4 | 2 / 2 / 2 (premier : 2 / 2 / 2) | 3 / 3 / 3 | 9,4 | 307 |
| `--reseau marcheur-code-c4b-enonce-anonyme` (C6, autre moteur, sur le processeur) | 3 / 3 / 3 | 2 / 2 / 2 | 3 / 3 / 3 | 90,5 | 1 594 |
| `--lignes` (I5, état du 3 novembre 20 h 50) | 3 / 3 / 4 | 2 / 2 / 2 | 3 / 3 / 3 | 9,7 | 467 |
| `--compositions 5` (I5, même état) | 4 / 4 / 5 | 3 / 3 / 3 | 4 / 4 / 4 | 7,0 | 234 |
| `--accord`, règle « batterie » (I6 après 79f378b) | 3 / 3 / 4 | 2 / 2 / 2 (premier : 2 / 2 / 2) | 3 / 3 / 3 | 8,8 | 285 |
| `--lignes --compositions 5` (I5 marqué prêt, 0599a79 : gabarits en coopération) | 4 / 4 / 5 | 3 / 3 / 3 | 4 / 4 / 4 | 10,3 | 271 |
| `--verif-lignes` (I7 marqué prêt, 6fa18bf) | 3 / 3 / 4 | 2 / 2 / 2 | 3 / 3 / 3 | 6,8 | 341 |
| `--verif-lignes --accord --appris` | 3 / 3 / 4 | 2 / 2 / 2 (premier : 2 / 2 / 2) | 3 / 3 / 3 | 12,9 | 379 |
| tout : `--lignes --blocs --compositions 5 --effets 5 --appris --accord` | 5 / 5 / 6 | 2 / 2 / 2 (premier : 2 / 2 / 2) | 3 / 3 / 3 | 33,7 | 750 |

- `--effets 5` : 5 verts d'I1 sur 20 tâches, aucun juste de plus — c'est le défaut déjà relevé par I2 (sur trois sorties attendues, une
  opération de bibliothèque peut passer sans être la bonne).
- `--accord` : toutes les tâches vont jusqu'au budget (19 fins « budget », 1 « pops » contre 15 + 4 verts + 1 pour la base) ; +32 % de
  calcul (307 s contre 232).
- `--lignes` : 122 835 lignes posées par des gabarits sur les 20 tâches ; mêmes verts que la base, calcul ×2 (467 s contre 232).
- `--compositions 5` : 18 programmes de compositions essayés avant la recherche, 4 verts par eux ; un juste de plus que la base, MBPP 518
  (« racine carrée d'un nombre parfait »). Une fumée de 20 tâches ne mesure pas : c'est un cas, pas un gain.
- tout ensemble : les pièces se composent sans erreur (dans un même programme partiel : débuts exécutés dans les blocs, lignes posées,
  compositions et propositions d'I1 essayées d'abord, verts gardés pour l'accord). MBPP 518, juste avec `--compositions 5` seul, ne l'est
  plus : les propositions d'I1 passent avant les compositions et l'accord ne rattrape pas le choix. Calcul ×3,2 (750 s contre 232), dont
  une tâche (MBPP 517) arrêtée sur la borne de 90 s. Sur MBPP test, la combinaison complète coûterait ~3 h au mur à elle seule.
- `--reseau` : sur le processeur, la moitié des tâches s'arrêtent sur la borne de 90 s avant les 1 000 programmes (médiane 90,5 s,
  7 fois le calcul de la base) ; sur MBPP test il prendrait ~6 h au mur avec 2 ouvriers et n'y essaierait pas 1 000 programmes par tâche.
  Mesuré ainsi, il ne serait pas comparable aux chiffres de C6 (sur la carte). À trancher avant la passe : la carte pour ce seul moteur,
  ou la validation seulement.
- Test unitaire : `tests/test_raisonnement_systeme.py`, 2 verts (noms des compositions, refus d'une option qui ne se pose pas sur le moteur
  à réseau ; MBPP 514 avec les fonctions apprises sur le solveur par les valeurs, sans nom `appris_…` dans la portée).

## 3. La passe unique : le réglage sur MBPP validation (90 tâches, 1 000 programmes, 90 s par tâche)

Heures : toutes les pièces prêtes à 23 h 11 (ligne de C6) ; phase de validation lancée à 23 h 11 (deux mesures à la fois, 2 ouvriers
chacune), puis à partir de 23 h 47 à 4 ouvriers par mesure et jusqu'à 16 processus (accord du coordinateur : la machine était vide).

Chaque mesure a été lancée avec `--accord` : la colonne « justes stricts » est le vert choisi par l'accord d'I6 (règle « batterie ») ;
la colonne « premier vert » est la même recherche sans l'accord. Lecture de la ligne `--compositions 5` : 32 tâches ont un vert dans les
1 000 premiers programmes ; 14 ont un vert juste au juge strict (13 dès les 10 premiers programmes) ; la base en a 7.

| composition (toutes avec `--accord`) | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 | premier vert : justes stricts | ancien juge | s par tâche (médiane) |
|---|---|---|---|---|---|
| base (I2) | 8 / 10 / 13 | 6 / 7 / 7 | 6 / 7 / 7 | 7 / 8 / 8 | 8,2 |
| + `--effets 5` (I1) | 11 / 14 / 16 | 7 / 8 / 8 | 7 / 8 / 8 | 8 / 9 / 9 | 9,3 |
| + `--appris` (I3) | 8 / 10 / 14 | 6 / 7 / 7 | 6 / 7 / 7 | 7 / 8 / 8 | 9,9 |
| + `--blocs` (suite d'I2) | 8 / 10 / 13 | 6 / 7 / 7 | 6 / 7 / 7 | 7 / 8 / 8 | 10,8 |
| + `--lignes` (I5) | 6 / 11 / 13 | 4 / 7 / 7 | 4 / 7 / 7 | 5 / 8 / 8 | 15,1 |
| + `--compositions 5` (I5) | 27 / 29 / 32 | **13 / 14 / 14** | 13 / 14 / 14 | 15 / 16 / 16 | 12,9 |
| + `--verif-lignes` (I7) | 8 / 11 / 14 | 6 / 7 / 8 | 6 / 7 / 8 | 7 / 8 / 9 | 13,5 |

Le strict corrigé par la lecture de C4c est égal au juge strict sur toutes ces lignes (la liste de C4c ne contient aucune tâche de
validation qui change ici).

- **Les compositions d'I5 doublent les justes** : 7 → 14, aucune tâche perdue. Les 7 gagnées sont toutes le PREMIER programme essayé,
  une expression de 1 à 3 opérations trouvée en exécutant les opérations sur les entrées des assertions : MBPP 588 (« différence entre le
  plus grand et le plus petit d'une liste ») `return max(nums) - min(nums)` ; MBPP 554 `return [x for x in list if x % 2 != 0]` ; MBPP 557
  `return string.swapcase()` ; MBPP 581 (« aire de surface d'une pyramide à base carrée ») `return (b + (s + s)) * b` ; MBPP 518
  `return math.sqrt(max(num, 0))` ; MBPP 538 ; MBPP 560. La base n'a de vert sur aucune des sept.
- I1 (`--effets 5`) : +1 (MBPP 557, `return string.swapcase()`, que les compositions trouvent aussi) ; I7 (`--verif-lignes`) : +1 (MBPP 567,
  « la liste est-elle triée », `return sorted(list1) == list1` au 936ᵉ programme) ; I3, la suite d'I2 et les gabarits de ligne : mêmes 7
  justes que la base (les gabarits de ligne en perdent 2 à 10 programmes, aucun à 100 et 1 000).
- **L'accord d'I6 ne change aucun choix sur la validation** : sa colonne est égale à celle du premier vert sur les 7 lignes. Il coûte
  ~30 % de calcul (toutes les tâches vont jusqu'au budget).
- Application de la règle fixée d'avance (§4) : aucune pièce n'est sous la base à 1 000 programmes, ni à 100 ; toutes entrent, l'accord
  aussi (égal). Deux combinaisons sont mesurées sur la validation : A = toutes les pièces ; B = toutes sauf I1, parce que dans le solveur
  d'I5 les propositions d'I1 sont essayées AVANT les compositions et que la fumée « tout » a perdu MBPP 518 par là (§2).

| combinaison (avec `--accord`) | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 | premier vert : justes stricts | ancien juge | s par tâche (médiane) |
|---|---|---|---|---|---|
| A : `--effets 5 --appris --blocs --lignes --compositions 5 --verif-lignes` | 28 / 31 / 33 | 12 / 13 / 13 | 12 / 13 / 13 | 14 / 15 / 15 | 34,5 |
| B : A sans `--effets 5` | 27 / 30 / 32 | **13 / 14 / 14** | 13 / 14 / 14 | 15 / 16 / 16 | 34,5 |
| moteur à réseau de C6 (`--reseau marcheur-code-c4b-enonce-anonyme`, processeur, sans accord) | 6 / 9 / 11 | 4 / 6 / 8 | — | 5 / 7 / 9 | 90,4 |

- A perd MBPP 518 contre les compositions seules : la première proposition d'I1, `return math.isqrt(num)`, est verte aux trois
  assertions (les trois nombres sont des carrés parfaits) et fausse au juge strict ; elle passe avant `return math.sqrt(max(num, 0))` des
  compositions. B, sans I1, garde les 14 justes des compositions.
- B ne fait pas mieux que les compositions seules (les mêmes 14 tâches) et coûte 2,7 fois le temps (34,5 s par tâche en médiane contre
  12,9) : MBPP 567, gagnée par I7 seul au 936ᵉ programme, n'est plus atteinte dans B (la recherche est plus lente et s'arrête plus tôt sur
  les 90 s).
- **Retenu pour MBPP test : B** (« la meilleure combinaison » : la plus haute sur la validation, à égalité avec les compositions seules,
  qui sont mesurées aussi comme pièce seule). Fin de la validation : 00 h 27.
- Le moteur à réseau de C6 sur le processeur : 76 tâches sur 90 s'arrêtent sur les 90 s avant les 1 000 programmes ; 8 justes au juge
  strict (ceux de la base plus MBPP 567), le même chiffre que C6 sur la carte. Il est mesuré sur MBPP test (à part, 4 ouvriers, lancé à
  00 h 23) comme pièce seule ; ce n'est pas une option posée sur la base (autre moteur), il n'entre dans aucune combinaison.

## 4. La passe unique : le plan

Ce qui la déclenche : toutes les pièces marquées « PRÊT POUR LA PASSE » dans leur rapport et poussées (I2 et sa suite : prêtes ; I5
lignes et compositions — conception changée par l'utilisateur à 20 h 45 : gabarits et nœuds coopèrent, compositions par les nœuds composés
de takalaya —, I6 accord, I7 vérification ligne par ligne (`verif_lignes.py`, option `--verif-lignes`, branchée par `verif_lignes.brancher`), C6
marcheur réentraîné sur toutes les références connues ; état à 22 h 40 : I5, I6, I7 marqués prêts entre 21 h 40 et 22 h 05 et fumés, C6 en attente). Bornes communes : 1 000 programmes par tâche, 90 s par
tâche, 2 ouvriers par mesure, deux mesures à la fois (4 processus de calcul), lancées seulement si `free -m` montre ≥ 16 Go disponibles
(`paires.sh` dans le dossier de travail du pas).

1. **Réglage sur MBPP validation (90 tâches)** : base, et chaque pièce seule ajoutée à la base (`--effets 5`, `--appris`, `--blocs`,
   `--lignes`, `--compositions 5`, `--verif-lignes`), toutes avec `--accord` — chaque mesure donne ainsi la pièce sans l'accord (colonne « premier vert »)
   et la pièce avec l'accord ; plus le moteur à réseau de C6 avec son dernier marcheur. **Règle de choix, fixée avant de voir les
   chiffres** : une pièce entre dans la combinaison si, sur la validation, ses justes stricts à 1 000 programmes ne sont pas sous ceux de
   la base ; à égalité, si ses justes stricts à 100 programmes ne le sont pas non plus. L'accord entre si sa colonne bat ou égale la
   colonne « premier vert » de la même mesure. La validation n'a que 90 tâches et ~7 justes : un écart d'une tâche est du bruit, la règle
   le dit — elle écarte seulement une pièce qui perd.
2. **MBPP test entier (499 tâches, protocole A)**, dans la même passe et deux par deux : base (+ accord), chaque pièce seule ajoutée à la
   base (+ accord), la meilleure combinaison (+ accord) ; juge strict, ancien juge, strict corrigé par la lecture.
3. **HumanEval** (70 tâches à exemples) en contrôle : base et meilleure combinaison.

Coût estimé (fumées : 10 à 15 s de calcul par tâche) : ~1 h 15 au mur par paire de mesures sur MBPP test, ~4 h pour les 7 mesures du
point 2. Le moteur à réseau de C6 sur le processeur est ~5 fois plus lent (fumée : §2) : sur MBPP test, ~5 h à lui seul ; il n'est prévu
que sur la validation, sauf décision contraire (son meilleur chiffre, mesuré par C6 sur MBPP test avant le changement de méthode : 35
justes stricts à 1 000 programmes, sous la base, 46).
