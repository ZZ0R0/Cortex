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
4. **`--compositions K`** (I5, `compositions.py`, non poussé à l'heure de ce rapport ; branché sur son interface documentée) : les K
   premières expressions de 1 à 3 opérations qui rendent les sorties attendues (`compositions.propositions_de_retour` ; MBPP 112 →
   `return (diameter + height) * 2`) sont ajoutées après celles d'I1 dans les programmes essayés d'abord (mélange `_AvecCompositions`).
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
7. **`--lignes`** (I5, `lignes.py`) : non poussé ; l'option lève `PieceAbsente` tant que le branchement n'est pas écrit.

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

- `--effets 5` : 5 verts d'I1 sur 20 tâches, aucun juste de plus — c'est le défaut déjà relevé par I2 (sur trois sorties attendues, une
  opération de bibliothèque peut passer sans être la bonne).
- `--accord` : toutes les tâches vont jusqu'au budget (19 fins « budget », 1 « pops » contre 15 + 4 verts + 1 pour la base) ; +32 % de
  calcul (307 s contre 232).
- Test unitaire : `tests/test_raisonnement_systeme.py`, 2 verts (noms des compositions, refus d'une option qui ne se pose pas sur le moteur
  à réseau ; MBPP 514 avec les fonctions apprises sur le solveur par les valeurs, sans nom `appris_…` dans la portée).

## 3. La passe unique (prévue)

(à remplir)
