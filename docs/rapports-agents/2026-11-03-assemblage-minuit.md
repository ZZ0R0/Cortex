# L'assemblage du système Cortex (3 novembre 2026, pas « assemblage-minuit »)

Agent : assemblage (Opus). Code neuf : `poc/code_sachable/systeme.py` ; test : `poc/tests/test_raisonnement_systeme.py`. Données :
`poc/data/raisonnement/assemblage-minuit/` (un `.jsonl` par mesure, un `.bilan.json`). Rien de modifié dans les modules des autres
(`recherche_valeurs.py`, `recherche_blocs.py`, `effets.py`, `abstractions.py`, `accord.py`, `compositions.py`, `lignes.py`, `boucle.py`,
`juge_strict.py`) : `systeme.py` les importe.

État : **fait** — lanceur, fumées, puis la passe unique de tests (décision de l'utilisateur à 20 h 45 : d'abord tout concevoir, puis une
seule passe de tests ; l'échéance de minuit est levée), lancée à 23 h 11 quand la dernière pièce (C6) a été marquée « PRÊT POUR LA
PASSE », finie le 4 novembre à 03 h 40.

**Chiffres bruts** (les termes sont définis aux §0 à §4). MBPP test, 499 tâches, protocole A, 1 000 programmes et 90 s par tâche, juge
strict de C4c, vert choisi par l'accord d'I6 (entre parenthèses : le premier vert de la même recherche, sans l'accord) :
- base (recherche par les valeurs d'I2) : **48 (46)** ; ancien juge 55 (54) ; strict corrigé par la lecture 52 (50) ;
- **meilleure pièce seule : les compositions d'effets d'I5, 75 (74)** ; ancien juge 94 (93) ; lecture 80 (78) ;
- meilleure combinaison retenue sur la validation (B : I3 + suite d'I2 + gabarits de ligne d'I5 + compositions d'I5 + I7 + accord) :
  **75 (75)** ; ancien juge 97 (95) ; lecture 80 (79) ; 2,4 fois le temps des compositions seules ;
- les autres pièces seules ajoutées à la base : I1 59 (60), gabarits de ligne 50 (47), fonctions apprises d'I3 48 (46), suite d'I2 48
  (46), I7 46 (44) ; le moteur à réseau de C6, sur le processeur : 29 ;
- HumanEval (70 tâches à exemples), juge strict : base 6, compositions 9, combinaison B 9.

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
4. **`--lignes`, `--compositions K`** (I5, `lignes.py`, `compositions.py`) : par le solveur d'I5 (`lignes.solveur_i5`). `--lignes` : au trou d'instruction, des **gabarits de ligne**
   (une instruction entière déjà vue dans les solutions d'entraînement, dont les choix de structure sont fixés et les noms laissés en
   trous : `for ⟨cible⟩ in range(1, ⟨nom⟩ + 1): ⟨nom⟩.append(⟨nom⟩)`) sont offerts à côté des formes. `--compositions K` : les K
   premières expressions de 1 à 3 opérations qui rendent les sorties attendues (MBPP 112 → `return (diameter + height) * 2`) sont
   essayées d'abord, après celles d'I1. Avec `--blocs` : `solveur_i5` construit sa classe sur `recherche_valeurs.solveur_valeurs`, qu'il
   importe au moment de l'appel ; pendant cet appel seulement, ce nom est remplacé par `recherche_blocs.solveur_blocs` (`moteur_i5`), et la
   classe d'I5 se pose sur le moteur des blocs.
5. **`--accord`** (I6, `accord.py`) : la recherche ne s'arrête plus au premier vert ; derrière l'enveloppe `BacQuiContinue` d'I6, chaque
   vert est relevé puis rendu « rouge » à la recherche, qui continue jusqu'au budget dans le même ordre. Les verts sont exécutés sur ~110
   entrées tirées sans la référence. Règle par défaut d'I6 (« batterie », depuis 79f378b) : d'abord, seuls restent les verts qui
   contredisent le moins une **batterie** d'assertions écrites par le système depuis l'énoncé et les trois tests (type de la sortie,
   permutation, ordre croissant, sans doublon, minimum / maximum…) ; puis les verts sont groupés par comportement (mêmes sorties partout) ;
   le groupe retenu est celui qui a le plus de variantes d'écriture distinctes, puis celui dont un programme emploie le plus de mots de
   l'énoncé, puis le plus tôt trouvé ; dans le groupe, le programme le plus simple. Le choix est refait à chaque budget
   (10, 100, 1 000) parmi les verts trouvés jusque-là. Parce que l'ordre de la recherche est le même jusqu'au premier vert, **une mesure
   avec `--accord` donne aussi la colonne « premier vert » = la même composition sans l'accord** : la passe n'a pas à mesurer deux fois.
   Deux réglages de l'assemblage : (a) l'enveloppe d'I6 telle quelle gardait pour elle l'écriture `bac.delai = 0,2 s` de la recherche par
   les valeurs (les débuts de programme auraient tourné avec 0,5 s) : l'écriture de `delai` est renvoyée au vrai bac ; (b) au plus 200
   verts par tâche sont exécutés pour l'accord (borne de temps).
6. **`--reseau <modèle>`** (C6, `boucle.py`) : la recherche à réseau de C4 suite / C6 (`boucle.RechercheBoucle` : meilleur d'abord, score
   log p_tuteur + 1 · log p_réseau du marcheur) est un AUTRE moteur, qui n'exécute aucun début de programme ; rien d'I2 ne s'y pose, et
   `--effets`, `--blocs`, `--compositions`, `--accord` y sont refusés. Seul `--appris` s'y branche (par `boucle._environnement_et_tuteurs`).
   Le réseau tourne sur le processeur (consigne commune : pas de carte graphique ; C6 passait par la carte).
7. **`--verif-lignes`** (I7, `verif_lignes.py`) : chaque ligne exécutée est notée aussi par l'accord entre la valeur qu'elle produit et
   les propriétés qu'une ligne à cette place devrait produire (« même longueur que l'entrée », « liste »…, prédites par une table apprise
   sur les valeurs ligne par ligne des références d'entraînement) ; posée par `verif_lignes.brancher`, en dernier, devant toute autre classe.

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
- **La règle de choix, écrite au rapport avant de voir ces chiffres** : une pièce entre dans la combinaison si, sur la validation, ses
  justes stricts à 1 000 programmes ne sont pas sous ceux de la base, et à égalité si ses justes à 100 programmes ne le sont pas non plus ;
  l'accord entre si sa colonne bat ou égale celle du premier vert. Avec 90 tâches et ~7 justes, un écart d'une tâche est du bruit : la
  règle écarte seulement une pièce qui perd. Appliquée : aucune pièce n'est sous la base à 1 000 programmes, ni à 100 ; toutes entrent,
  l'accord aussi (égal). Deux combinaisons sont mesurées sur la validation : A = toutes les pièces ; B = toutes sauf I1, parce que dans le solveur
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

## 4. La passe unique : MBPP test entier (499 tâches, protocole A, 1 000 programmes, 90 s par tâche)

Heures : 00 h 23 → 03 h 20 (le 4 novembre). Neuf mesures, chacune à 4 ouvriers, trois ou quatre à la fois (16 processus de calcul au
plus ; aux relevés, 23 à 31 Go de mémoire disponibles) : combinaison B, base et compositions lancées ensemble (00 h 27 – 00 h 29), puis I1, I7,
gabarits de ligne, suite d'I2, I3 au fur et à mesure des places libres ; le moteur à réseau de C6 à part, 00 h 23 → 03 h 19. Aucune
tâche de MBPP test n'a servi au réglage : le choix de B, et de toutes les options, est celui de la validation (§3).

Lecture de la ligne « + compositions » : 208 tâches ont un vert dans les 1 000 premiers programmes ; le vert choisi par l'accord est
juste au juge strict pour 75 (70 dès les 10 premiers programmes) ; le premier vert, sans l'accord, l'est pour 74 ; la base a 48.

| système (tous avec `--accord` sauf C6) | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 (accord) | premier vert : justes stricts | strict corrigé par la lecture (accord / premier) | ancien juge (accord / premier) | s par tâche (médiane) | calcul total (s) |
|---|---|---|---|---|---|---|---|
| base (I2) | 19 / 51 / 93 | 15 / 28 / **48** | 14 / 27 / 46 | 52 / 50 | 55 / 54 | 9,5 | 9 421 |
| + `--effets 5` (I1) | 62 / 83 / 116 | 38 / 45 / **59** | 38 / 45 / 60 | 64 / 65 | 69 / 71 | 10,5 | 9 892 |
| + `--appris` (I3) | 19 / 51 / 92 | 15 / 28 / **48** | 14 / 27 / 46 | 52 / 50 | 55 / 54 | 11,6 | 10 247 |
| + `--blocs` (suite d'I2) | 20 / 50 / 93 | 15 / 27 / **48** | 14 / 26 / 46 | 52 / 50 | 55 / 54 | 11,5 | 11 801 |
| + `--lignes` (I5) | 24 / 50 / 92 | 18 / 29 / **50** | 17 / 28 / 47 | 54 / 51 | 58 / 57 | 13,3 | 12 525 |
| + `--compositions 5` (I5) | 184 / 194 / 208 | 70 / 73 / **75** | 72 / 74 / 74 | 80 / 78 | 94 / 93 | 12,0 | 10 466 |
| + `--verif-lignes` (I7) | 19 / 53 / 89 | 15 / 30 / **46** | 14 / 29 / 44 | 50 / 48 | 53 / 52 | 12,6 | 14 579 |
| **combinaison B** (I3 + blocs + lignes + compositions + I7) | 184 / 194 / 206 | 71 / 73 / **75** | 72 / 74 / 75 | 80 / 79 | 97 / 95 | 29,0 | 22 102 |
| moteur à réseau de C6 (processeur, sans accord) | 15 / 38 / 57 | 9 / 22 / **29** | — | 34 | 35 | 90,4 | 41 797 |

- **La base est reproduite** : premier vert 14 / 27 / 46 justes stricts à 10 / 100 / 1 000 programmes, les chiffres d'I2 (14 / 27 / 46,
  mesurés à 10 000 programmes et lus à 1 000, autre jour, autre charge).
- **Les compositions d'I5 font +27 justes stricts sur la base (48 → 75), +26 à l'ancien juge, +28 au strict corrigé par la lecture.**
  31 tâches gagnées, 4 perdues (§5.2). Des 32 tâches que B gagne sur la base, 30 sont aussi gagnées par les compositions seules.
- **La combinaison B n'ajoute rien aux compositions seules au juge strict** (75 = 75 ; 2 gagnées, MBPP 191 et 234, 2 perdues, MBPP 95 et
  418), +3 à l'ancien juge, pour 2,1 fois le calcul (22 102 s contre 10 466). Le meilleur système mesuré est donc, à égalité, B ou les
  compositions seules ; à coût égal, **les compositions seules**.
- I1 seul : +11 (48 → 59). Ses 13 gains sont des appels de bibliothèque du premier programme (`math.degrees(radian)`, MBPP 214 ;
  `heapq.nlargest(n, list1)`, MBPP 232 ; `collections.Counter(str1)`, MBPP 332 ; `statistics.mode(nums)`, MBPP 362). 14 justes d'I1 ne sont
  pas dans ceux des compositions : la réunion des justes des compositions et d'I1 compte 89 tâches. Ce n'est PAS un système mesuré (il
  faudrait savoir, sans la référence, lequel des deux croire) ; c'est ce que la combinaison A a perdu en essayant I1 d'abord sur la
  validation (§3) — l'ordre « compositions d'abord, puis I1 » n'a pas été mesuré.
- Gabarits de ligne : +2 (48 → 50 ; 3 gagnées dont MBPP 341 `v1 = sorted(s)` / `v2 = tuple(v1)` / `return v2`, 1 perdue, MBPP 171). I3 :
  48 (MBPP 447 gagnée par `appris_91_list(3, nums)`, MBPP 230 perdue). Suite d'I2 : 48, les mêmes tâches que la base. I7 : 46 (−2 : MBPP 106
  et 168, trouvées par la base aux 571ᵉ et 153ᵉ programmes, plus atteintes : la recherche est 33 % plus lente et range autrement).
- **L'accord d'I6** : +2 sur la base (46 → 48 : MBPP 12 et 404, §5.1), +1 sur les compositions (74 → 75, mais par 8 gagnées et 7 perdues),
  0 sur B, −1 sur I1 (60 → 59). Avec les compositions, les verts sont nombreux (208 tâches à vert, dont 133 où le vert rendu est faux) et le
  critère « le groupe qui a le plus de variantes d'écriture » est trompé par les compositions qui écrivent un même comportement faux de
  plusieurs façons : MBPP 232, le premier vert `return sorted(list1, reverse=True)[:n]` (juste) est remplacé par
  `return (2 * sorted(list1, reverse=True))[:n]` (faux).
- Les dégénérés (verts faux au juge strict) : base 45 sur 93 (48 %) ; compositions 133 sur 208 (64 %). Les compositions trouvent un vert
  dès le premier programme pour 184 tâches, mais une expression de 1 à 3 opérations qui rend les trois sorties attendues est souvent
  fausse ailleurs (MBPP 249, §5.2).
- **Le moteur à réseau de C6 sur le processeur : 29** — 437 tâches sur 499 s'arrêtent sur la borne de 90 s avant les 1 000 programmes ;
  C6 avait 35 sur la carte. Ce chiffre ne mesure pas le marcheur à budget égal ; il dit que, sans la carte, ce moteur n'est pas
  utilisable à 90 s par tâche.
- Erreur : MBPP 55 lève `OverflowError: int too large to convert to float` dans les compositions d'I5 (hors de leur garde) ; comptée non
  résolue, dans les compositions et dans B.

## 5. Deux cas concrets (MBPP test)

### 5.1 Un succès : MBPP 108, trouvé au premier programme par les compositions

« Write a function to merge multiple sorted inputs into a single sorted iterator using heap queue algorithm. »,
`def merge_sorted_list(num1, num2, num3):`, assertion visible `merge_sorted_list([25, 24, 15, 4, 5, 29, 110], [19, 20, 11, 56, 25, 233,
154], [24, 26, 54, 48]) == [4, 5, 11, 15, 19, 20, 24, 24, 25, 25, 26, 29, 48, 54, 56, 110, 154, 233]` ; référence : trier chaque liste,
`heapq.merge`, `list(...)`. **La base** n'a aucun vert en 1 000 programmes : un corps de trois instructions avec `heapq.merge` est hors de
sa portée, et aucun début de programme ne rapproche des trois sorties (une liste de 18 nombres triés). **Les compositions** partent des valeurs de départ (les trois listes) et
exécutent des chaînes d'opérations sur les entrées des tests : deux concaténations puis `sorted`, trois opérations, rendent exactement les
sorties attendues. Premier programme essayé :
`return sorted(num1 + num3 + num2)`, vert, juste au juge strict (même valeur que la référence sur ~260 entrées tirées : trier la
concaténation de trois listes donne la même liste que fusionner trois listes triées).

L'accord aussi a un succès net, sur la base : MBPP 404 (« minimum de deux nombres », `def minimum(a, b):`, tests `minimum(1, 2) == 1`,
`minimum(-5, -4) == -5` et une troisième). Le premier vert de la recherche est `return a + 0` (le premier argument est le plus petit
dans les tests visibles) ; derrière l'enveloppe d'I6, la recherche continue et trouve `return min(a, b)` au 285ᵉ programme ; sur les entrées
tirées, la batterie garde « minimum » (la sortie est l'un des arguments et n'est pas plus grande que l'autre) : `return a + 0` la contredit
(il rend 7 pour `minimum(7, -3)`), et `return min(a, b)` est rendu, juste.

### 5.2 Un échec : MBPP 249, un vert des compositions prend la place du juste de la base

« Write a function to find the intersection of two arrays using lambda function. », `def intersection_array(array_nums1, array_nums2):`,
assertions `intersection_array([1, 2, 3, 5, 7, 8, 9, 10], [1, 2, 4, 8, 9]) == [1, 2, 8, 9]` et deux autres ; référence
`list(filter(lambda x: x in array_nums1, array_nums2))` — les éléments de la SECONDE liste, dans son ordre. **La base** trouve au 54ᵉ
programme `v2 = [v1 for v1 in array_nums2 if v1 in array_nums1]` / `return v2`, juste. **Les compositions** essayent d'abord
`return [x for x in array_nums1 if x in array_nums2]` (les éléments de la PREMIÈRE liste) : sur les trois tests, les deux listes sont
triées et l'intersection a le même ordre des deux côtés, donc ce programme est vert ; sur les entrées tirées du juge strict où l'ordre
des deux listes diffère, il rend un autre ordre : faux. Le premier vert arrête la recherche ; avec l'accord, la recherche continue jusqu'au
budget, et l'accord garde ce programme. Ce qui le trancherait : l'énoncé ne le dit pas (« intersection of two arrays ») ; seule la référence le dit.
Les 3 autres pertes des compositions sont de la même sorte (MBPP 101 `arr[k - (n + 1)]`, MBPP 118 `string.split()` contre
`string.split(' ')`, MBPP 230 `char.join(str1.split())` contre `str1.replace(' ', char)`) : une expression courte, verte sur les trois
tests, différente de la référence sur un cas que les tests n'ont pas.

## 6. HumanEval en contrôle (70 tâches à exemples, mêmes bornes, 4 ouvriers ; 03 h 01 → 03 h 34)

| système (avec `--accord`) | verts à 10 / 100 / 1 000 | justes stricts à 10 / 100 / 1 000 (accord) | premier vert : justes stricts | ancien juge (accord) | s par tâche (médiane) |
|---|---|---|---|---|---|
| base (I2) | 4 / 8 / 14 | 4 / 6 / **6** | 4 / 6 / 6 | 6 | 8,7 |
| + `--compositions 5` | 28 / 30 / 32 | 9 / 9 / **9** | 8 / 8 / 8 | 13 | 10,5 |
| combinaison B | 28 / 31 / 31 | 9 / 9 / **9** | 8 / 8 / 8 | 13 | 21,8 |

Même sens que MBPP, sur un jeu que ni les tuteurs, ni les compositions, ni le choix de B n'ont vu : 6 → 9 au juge strict (HumanEval 27
`return string.swapcase()`, HumanEval 42 `return [x + 1 for x in l]`, HumanEval 45 `return a / 2 * h`, tous au premier programme), 6 → 13 à
l'ancien juge ; B = les compositions seules. L'accord y gagne HumanEval 28 (`return ''.join(strings)` au 2ᵉ programme, au lieu de
`return ''.join(sorted(strings))`, faux). (I2 avait aussi 6 justes stricts sur HumanEval à 1 000 programmes.)

## 7. La lecture

1. **Une seule pièce change le chiffre : les compositions d'effets d'I5** (48 → 75 sur MBPP test, 6 → 9 sur HumanEval, 7 → 14 sur la
   validation). Elles essaient d'abord, avant toute recherche, des expressions de 1 à 3 opérations calculées sur les entrées des tests :
   une valeur, pas une fréquence. Le gain est au PREMIER programme (70 justes dès 10 programmes contre 15) : la recherche par les valeurs
   ne trouve en plus que ce qu'elle trouvait déjà.
2. **Les autres pièces, ajoutées seules à la base, déplacent 0 à 2 tâches** (I1 mis à part : +11, du même genre que les compositions — un
   appel de bibliothèque essayé d'abord). Les gabarits de ligne, la suite d'I2, les fonctions apprises, la vérification ligne par ligne
   agissent DANS la recherche ; leurs effets se compensent (une tâche gagnée, une perdue) ou se paient en temps (I7 : −2 parce que plus
   lent).
3. **La combinaison n'additionne pas** : B = compositions seules (75), pour 2,1 fois le calcul. Ce que B ajoute dans la recherche agit
   sur les tâches que les compositions ne résolvent pas, et n'y résout presque rien de plus en 1 000 programmes et 90 s.
4. **Le défaut qui reste est le choix du vert** : 64 % des verts des compositions sont faux au juge strict ; la réunion des justes des
   compositions et d'I1 compterait 89 tâches, sans savoir lequel croire. L'accord d'I6 ne sépare pas assez : quand les verts sont
   nombreux, le groupe « le plus écrit » n'est pas le bon (MBPP 232, MBPP 249). Le plafond n'est plus dans la recherche mais dans la
   lecture de l'énoncé : ce qui distingue `sorted(list1, reverse=True)[:n]` de `(2 * sorted(list1, reverse=True))[:n]` est la
   simplicité ; ce qui distingue l'intersection dans l'ordre de la première liste de celle de la seconde n'est nulle part dans la tâche.
5. Le moteur à réseau de C6 n'a pas de place dans ce système sans la carte (29 sur le processeur, 437 tâches arrêtées sur le temps).

## 8. Ce qui n'est pas entré, et pourquoi

- **I1 dans la combinaison** : mesuré dans A sur la validation, il y fait perdre MBPP 518 (sa proposition `math.isqrt(num)`, fausse, est
  essayée avant la composition juste) ; écarté de B. L'ordre inverse (compositions d'abord) demanderait de modifier `lignes.solveur_i5`
  (non modifiable par ce pas) ou d'écrire l'ordre dans `systeme.py` : non fait.
- **Le moteur à réseau de C6** : un autre moteur (il n'exécute aucun début de programme), rien d'I2 ne s'y pose ; mesuré seul.
- Non mesurés sur MBPP test : la combinaison A, les réglages λ, la règle d'accord « premier » contre « batterie » autrement que par la
  colonne « premier vert ». HumanEval : seulement base, compositions et B.
- `emploie appris` (nombre de verts qui appellent une fonction apprise) n'est pas relevé quand l'accord est actif (le programme passe par
  `resoudre_avec_accord`) : 0 dans les bilans, faux ; MBPP 447 en emploie une.

## 9. À takalaya

- Les compositions d'I5 se rangent comme nœuds composés (décision de l'utilisateur, point 3) : le gain mesuré ici (une expression entière
  choisie en un pas, ses effets exécutés une fois) est l'argument pour que la table des compositions vive dans les bases `code-*.rkyv`
  (formes D138, `form_place_values`) plutôt qu'en Python.
- Le choix du vert a besoin de faits que la tâche ne donne pas : la fréquence d'un comportement dans le corpus (« l'intersection garde
  l'ordre de la seconde liste » est-il plus fréquent ?) serait une lecture du calque des effets par comportement, pas par texte.

## 10. Fichiers et commits

- `poc/code_sachable/systeme.py` (le lanceur ; `construire`, `resoudre_avec_accord`, `moteur_i5`, `moteur_reseau`), test
  `poc/tests/test_raisonnement_systeme.py` (2 verts).
- Mesures : `poc/data/raisonnement/assemblage-minuit/` — `fumee-*` (20 tâches de validation), `val-*` (validation), `test-*` (MBPP test),
  `he-*` (HumanEval) ; chaque `.jsonl` garde par tâche le vert choisi à 10 / 100 / 1 000 programmes (`par_budget`) et le premier vert
  (`premier`), jugés.
- Commits : 2ac9827, 5bdeb36, cdfd60d, 2a4c32f, 5b21ddf, d99908b, afa5835, 0564e4b, 1b3df5e, 5d28006, 5e9abbf, et celui de ce rapport.
