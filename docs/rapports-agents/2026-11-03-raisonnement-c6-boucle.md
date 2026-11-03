# C6 de PLAN-RAISONNEMENT : la boucle d'auto-amélioration (3 novembre 2026)

Agent : C6 (Opus). Code neuf : `poc/code_sachable/boucle.py` ; test : `poc/tests/test_raisonnement_boucle.py`. Données :
`poc/data/raisonnement/c6-boucle/` (un dossier par tour) ; modèles `poc/data/modeles/marcheur-code-c6-tour<k>.pt`. Rien d'existant n'a
été modifié dans `poc/code_sachable/`.

État : fait (boucle codée, tours 0, 1, 2 faits ; la courbe de validation ne monte pas).

**PRÊT POUR LA PASSE : --reseau poc/data/modeles/marcheur-code-c4b-enonce-anonyme.pt, poc/code_sachable/boucle.py**
(`RechercheBoucle`, ou `recherche.RechercheReseau`, tuteur de l'énoncé, λ = 1, bornes de C3). Le meilleur marcheur reste celui de
base : **aucun réseau de la boucle ne le bat** — MBPP test à 1 000 programmes, juge strict : base 35, tour 0 33 (mesures des tours 1 et
2 arrêtées par la règle de 20 h 45 ; sur leurs morceaux, égaux à la base) ; MBPP validation : base 8, tour 0 8, tour 2 (MBPP seul) 8,
références + affinage 8 — les mêmes 8 tâches ; choix guidé sur validation 53,9 % (base) contre 52,1 à 54,0 %. Le candidat de la boucle
si l'assemblage en veut un : `marcheur-code-c6-tour0.pt` (choix guidé 54,0 %, validation 8, test 33). Le gain de la recherche (I2 + I1 :
43 justes contre 32 sur MBPP train, 46 contre 35 sur MBPP test selon I2) reste dans la recherche ; il ne passe pas dans le réseau par
imitation.

## 0. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions. Un
programme est **vert** quand il passe les trois assertions ; il est **juste** quand le **juge strict** de C4c le déclare juste : la
référence et le programme sont exécutés sur ≥ 200 entrées tirées (MBPP 12 : `sort_matrix([[6, 17, -5], [14, -17, 20, -8, -14], [-12]])`)
et rendent partout la même valeur. Un vert qui n'est pas juste est **dégénéré** (MBPP 20 : `return x // 383` passe les trois tests de
`is_woodall`).

**La recherche** (C4 suite, `recherche.RechercheReseau`) : meilleur d'abord dans les listes du tuteur de l'énoncé ; à chaque trou du
programme partiel, chaque option reçoit le score log p_tuteur + λ · log p_réseau (λ = 1), où p_réseau est la sortie du **marcheur** (un
réseau de 2,9 M de paramètres qui lit l'énoncé, les tests, le programme partiel et les options). Elle exécute les programmes complets
dans l'ordre du score jusqu'au premier vert ou jusqu'au budget (1 000 programmes). Réglage de la mesure de référence de C4c (35 justes
au juge strict sur MBPP test) : marcheur `marcheur-code-c4b-enonce-anonyme` (paramètres écrits p1, p2… pour le réseau), bornes de C3
(6 instructions, 2 blocs imbriqués, 2 étages), 90 s par tâche. La boucle garde exactement ce réglage ; le test
`test_raisonnement_boucle_recherche_rejeu_et_passage` vérifie que la recherche de la boucle rend le même programme au même rang que
celle de C4 suite (MBPP 141 au 2ᵉ programme, MBPP 127 au 16ᵉ), et la reproduction a été vérifiée sur 6 tâches (mêmes rangs, mêmes
programmes).

**Une démonstration** : un programme écrit comme la suite des choix qui le construisent dans les listes (MBPP 141 : trou d'instruction →
`renvoi{valeur:appel}` ; trou d'expression → `Call(func=Name,args=Name)` ; nom appelé → `sorted` ; argument → `nums` ; trou
d'instruction → `⟨fin⟩`), avec, à chaque choix, la liste offerte et le rang de l'option prise. Le marcheur apprend à mettre l'option prise
au premier rang. Jusqu'ici, ses démonstrations étaient les références de MBPP train décomposées (278 tâches sur 372 ; les 94 autres
ont une référence qui sort des listes) et 72 fonctions du corpus.

**Un tour de la boucle** (itération d'experts : la recherche trouve, le juge vérifie, le réseau apprend de la recherche, la recherche
repart du réseau amélioré) :
1. la recherche tourne sur des tâches d'ENTRAÎNEMENT, en mode « tous les verts » : elle ne s'arrête pas au premier vert, elle continue
   jusqu'au budget et garde jusqu'à 40 verts ;
2. chaque vert passe au juge strict ; seuls les justes restent ;
3. les justes les plus courts (au plus 2 par tâche, au plus 2 choix de plus que le plus court) sont rejoués choix par choix : ce sont les
   nouvelles démonstrations ;
4. le marcheur est réentraîné de zéro (même réseau, même graine, 30 époques) sur les références décomposées + toutes les
   démonstrations trouvées aux tours 0..k ;
5. mesure : MBPP test (499 tâches), la même recherche à 1 000 programmes avec le réseau du tour, premier vert jugé par le juge strict.

**Pas de fuite** : la boucle ne cherche que sur MBPP train et sur les tâches de la fabrique I4 ; `verifier_sans_fuite` lève si une
démonstration trouvée vient de MBPP test, de validation ou de HumanEval ; la fabrique n'est acceptée que si chaque variante de MBPP vient
d'une tâche de MBPP train (`preparer_tranches`). Les démonstrations de MBPP test du fichier de C4 suite ne servent qu'à la mesure guidée
(`entrainer.partager` les met à part), comme pour le réseau de base.

## 1. Tour 0 : la recherche de base sur MBPP train

### 1.1 La collecte (MBPP train, 372 tâches, 1 000 programmes, « tous les verts », 2 ouvriers, 67 min)

Le marcheur de base (`marcheur-code-c4b-enonce-anonyme`) cherche sur chaque tâche de MBPP train ; les comptes du tuteur sont refaits sans
la référence de la tâche (sa propre solution n'est pas dans les listes). Lecture de la ligne « 1 000 » : 58 tâches ont un vert parmi
les 1 000 premiers programmes ; le premier vert est juste au juge strict pour 29 ; 32 ont au moins un vert juste (le plafond).

| budget | tâches avec un vert | premier vert juste (strict) |
|---|---|---|
| 10 | 20 | 15 |
| 100 | 35 | 22 |
| 1 000 | 58 | 29 |

- 593 verts en tout, 308 justes au juge strict ; 10 tâches mêlent justes et dégénérés, 26 n'ont que des dégénérés (MBPP 605 « nombre
  premier » : `v1 = num & 1` ; MBPP 667 : `return 2` ; MBPP 741 : `return s == 'aaa' and s == s`).
- **47 démonstrations nouvelles sur 32 tâches**, 6 choix en médiane. **28 des 32 tâches avaient déjà leur référence décomposée** : la
  boucle n'y ajoute qu'une seconde écriture (MBPP 624 : la référence de C4 suite plus `v1 = string.upper()` / `return v1`). **4 tâches
  sont nouvelles** (la référence sortait des listes) : MBPP 635 et 940 (« heap sort » → `return sorted(iterable)`), MBPP 789
  (`v1 = s * l`), MBPP 800 (`text.replace(' ', '')`).
- Défaut de la sélection : la seconde démonstration d'une tâche est parfois une écriture inutilement longue (`sorted(sorted(iterable))`,
  2 choix de plus que `sorted(iterable)`) ; gardée (juste au juge strict), elle est rare (15 sur 47).

### 1.2 Le réseau du tour 0

Réentraîné de zéro sur 403 démonstrations d'entraînement (356 de base + 47), même graine, 30 époques (meilleure : 14ᵉ). Choix guidé
(part des pas où l'option de rang 1 du réseau est celle de la référence) : MBPP validation 53,85 → 54,04 %, MBPP test 51,82 → 52,17 %.

## 2. Tour 1

### 2.1 MBPP train non résolu et variantes de la fabrique (réseau du tour 0, 300 programmes, 10 verts au plus, 1 ouvrier, 78 min)

Les tâches : les 340 tâches de MBPP train sans juste au tour 0, et une variante par tâche d'origine de la fabrique I4 (334 variantes :
même énoncé et même référence que la tâche de MBPP train, d'autres tests ; la tâche d'origine est retirée des comptes du tuteur).
Résultat : **0 des 340 tâches de MBPP train non résolues ne l'est au tour 1** ; 20 variantes ont un vert juste (MBPP 703 v0
`return x in d`, MBPP 857 v0 `[list(v1) for v1 in list1]`, MBPP 970 v0 `v1 = min(x - 0, y)`), toutes d'une tâche d'origine déjà
résolue au tour 0. Une fois dédoublonnées par tâche d'origine (au plus 2 démonstrations par origine, programmes distincts), les 72
démonstrations des tours 0 et 1 se réduisent aux mêmes 47 qu'au tour 0 : **les variantes n'apportent rien** (le réseau entraîné sur la
même donnée redonne le même choix guidé à 0,5 point près ; modèle gardé sous `marcheur-code-c6-tour1-variantes-seules`, non mesuré sur test).
Lecture : sur MBPP train, la recherche à 300 programmes avec le réseau du tour 0 ne trouve rien de neuf ; ce qui est trouvable l'a été au
tour 0. Le tour 1 est donc complété par des tâches nouvelles : les fonctions du corpus (§2.2).

### 2.2 Les fonctions du corpus (fabrique I4 ; réseau du tour 0, 300 programmes, 1 ouvrier, 29 min)

Une tâche du corpus est une fonction pure tirée d'un fichier du côté train (bibliothèque standard, paquets tiers, CommitPackFT train),
exécutée sur des entrées tirées : énoncé = première phrase de sa docstring ou son nom découpé (« np sum »), trois assertions visibles,
la table d'oracle de la fabrique pour le juge strict. Les 450 plus faciles (une sur deux dans l'ordre de profondeur, profondeur 4 à 10).
Réserve de la fabrique : le domaine tiré est parfois trop étroit (`return v * 1000` jugé juste parce que seuls des entiers ont été tirés)
— chaque juste du corpus passe donc aussi au **critique de C4c** (régression logistique sur 16 traits lus sans la référence : sorte des
valeurs rendues, exceptions, accord avec les autres verts, littéraux pris aux tests…) et n'est gardé que si sa probabilité d'être juste
est ≥ 0,5.

Résultat : 104 tâches avec un vert, premier vert juste au juge strict pour 79, au moins un juste pour 83 ; 255 verts justes, 101 notés
par le critique (les plus courts, jusqu'à la démonstration retenue), **8 refusés** ; **93 démonstrations sur 83 fonctions**. Exemples
tirés au hasard : `npSum(a, b)` → `return b + a` ; `list_intersection(list1, list2)` → `[v1 for v1 in list1 if v1 in list2]` ;
`reverse(seq)` → `seq.reverse()` / `return seq` ; `_make_float(string)` → `return float(string)` ; `_print_Float(expr)` →
`return repr(float(expr))`. Ce sont des corps courts : la recherche y réussit 18 % (83 / 450) contre 9 % (32 / 372) sur MBPP train.

## 3. Les mesures sur MBPP test (499 tâches, protocole A, 1 000 programmes, premier vert)

### 3.1 Tour 0 (`marcheur-code-c6-tour0`, 1 ouvrier, 2 h 43)

Lecture de la ligne « 1 000 » : 78 tâches ont un vert parmi les 1 000 premiers programmes ; le premier vert est juste au juge strict
pour 33 ; 38 après la lecture des rejets connus de C4c (`juge_strict.juste_a_la_lecture`) ; 43 à l'ancien juge.

| système | verts à 10 / 100 / 1 000 | juge strict 10 / 100 / 1 000 | strict corrigé par la lecture | ancien juge |
|---|---|---|---|---|
| recherche sans boucle (C4c, réseau de base) | 15 / 38 / 80 | 9 / 22 / **35** | 12 / 26 / 40 | 12 / 26 / 45 |
| tour 0 | 17 / 40 / 78 | 10 / 23 / **33** | 13 / 27 / 38 | 13 / 28 / 43 |

**Le tour 0 ne gagne rien à 1 000 programmes (35 → 33)**, +1 à 10 et 100 programmes. Une tâche gagnée : MBPP 62 (« smallest number in
a list », `v1 = min(xs)` / `return v1` au 253ᵉ programme ; introuvable à la base). Trois perdues, toutes trouvées tard par la base :
MBPP 176 (`a + c + b`, 852ᵉ à la base, plus dans les 1 000), MBPP 193 (872ᵉ), MBPP 112 (503ᵉ ; au tour 0 la recherche s'arrête à
618 programmes sur la borne de 90 s, la machine étant chargée). Écart dans le bruit d'une recherche à budget fixe : les 47
démonstrations ajoutées (12 % des démonstrations d'entraînement) déplacent l'ordre des programmes autour du 500ᵉ rang.

Incident : 12 tâches (MBPP 260 à 498, à partir de la 260ᵉ) ont levé `MemoryError` : la borne `RLIMIT_DATA` de 6 Go atteinte par les
caches des tuteurs qui grossissent d'une tâche à l'autre dans un seul processus. Aucune des 12 n'est juste à la base ; elles comptent
comme non résolues. Corrigé ensuite (caches vidés puis second essai sur `MemoryError`).

## 4. L'estimation de valeur par étape (pas 3)

**Ce qu'elle estime** : pour un programme partiel (MBPP 12 : `return sorted(M, key=⟨?⟩)`), la probabilité qu'un programme complet qui
en descend, parmi ceux que la recherche essaie, soit juste au juge strict. **Les données** : pendant la collecte, tous les verts (jugés :
1 juste, 0 faux) et un rouge sur 25 (0), avec leurs choix ; chaque programme est rejoué et chacun de ses préfixes reçoit la moyenne des
issues des programmes qui en descendent, un rouge gardé pesant pour les ~25 qu'il représente. **Le réseau** : l'encodeur du marcheur,
gelé (le passage qui range les options donne aussi l'état : jeton <cls> et jeton du trou courant, 2 × 160 nombres), et une tête de deux
couches (320 → 160 → 1, 51 000 paramètres). **Dans la recherche** : le score d'un état reçoit μ · log v ; un état dont log v est sous une
coupe est jeté (`RechercheBoucle`, `--valeur`, `--mu`, `--coupe`).

**Le premier chiffre** (tête `valeur-c6-tour2` sur l'encodeur du marcheur du tour 2, préfixes de la collecte du tour 0 sur MBPP train,
une tâche sur cinq au dev par empreinte de l'identifiant) : 104 786 préfixes d'entraînement dont 1 750 ont au moins un descendant juste,
25 701 au dev dont 483. **Aire sous la courbe ROC sur le dev : 0,62** (0,5 = hasard), très instable d'une époque à l'autre (0,52 à 0,62) :
les préfixes à issue juste viennent de 32 tâches seulement (≈ 6 au dev).

### 3.2 Tours 1 et 2 : mesures arrêtées (changement de méthode, 20 h 45)

Règle décidée par l'utilisateur à 20 h 45 : plus de mesure sur MBPP test entre les tours (une seule passe de tests à la fin, lancée par
l'agent d'assemblage) ; la boucle se suit sur MBPP validation (90 tâches). Les deux mesures de test en cours ont été arrêtées par pid,
ce qui était écrit est gardé :
- tour 1 (`marcheur-code-c6-tour1`) : 135 tâches sur 499 (MBPP 11 à 145) ; justes stricts sur ces 135 : **base 10, tour 0 10, tour 1 9** ;
  fichier `tour1/mesure-arretee-test.resultats.part0.jsonl` ;
- tour 2 sans I2 (`marcheur-code-c6-tour2-sans-i2`, avec les fonctions apprises d'I3) : 50 tâches (MBPP 11 à 60) ; **base 3, tour 0 3,
  tour 2 3** ; fichier `tour2/mesure-arretee-sans-i2.resultats.part0.jsonl`.
Sur ces morceaux, rien ne sépare les réseaux de la boucle du réseau de base.

## 5. Les références connues, décomposées directement (décision de l'utilisateur, 20 h 45)

Ce qui change : au lieu d'attendre que la recherche trouve un programme, toute tâche dont la référence est connue est décomposée
directement en démonstration (`boucle.py references`, même procédé que C4 suite pour MBPP : `demonstrations.decomposer` dans les
listes du tuteur de l'énoncé, bornes larges de l'environnement — 16 instructions, 4 blocs imbriqués). Un même programme ne compte qu'une
fois ; les 8 420 variantes de MBPP train ne sont pas reprises (elles ont le programme de leur tâche d'origine, déjà décomposée par C4
suite). Pas de filtre du domaine étroit : en imitation, la référence reste un vrai programme.

| jeu | tâches | programmes distincts | décomposées | sortie des listes | autres échecs |
|---|---|---|---|---|---|
| fonctions du corpus de la fabrique I4 (avec tests ; le rejeu doit passer ses tests visibles) | 3 056 | 2 955 | **1 486** | 1 332 | rouges aux tests 126, désaccord 9, bornes 2 |
| fonctions courtes du corpus de C4 (sans tests) | 12 000 | 11 746 | **2 049** | 9 636 | désaccord 44, illisibles 14, bornes 3 |

Les démonstrations d'entraînement passent de 356 (MBPP train décomposé + 72 fonctions du jeu du corpus de C2) + 165 trouvées par la
boucle à **≈ 4 000**. Rappel de C4 : 1 886 fonctions courtes du corpus ajoutées aux références de MBPP n'avaient rien changé au choix guidé
sur MBPP (50,5 % contre 51,4 %) — « le corpus n'écrit pas comme MBPP ».

## 6. Tour 2 : la collecte avec la recherche d'I2 (demande du coordinateur, 20 h 05)

**La recherche d'I2** (`recherche_valeurs.solveur_valeurs`, réglage par défaut λ = 4, plus I1 branché : ses 3 premières propositions
exactes sur les assertions visibles essayées d'abord) exécute le début du programme à chaque instruction complète et range les
programmes partiels par la proximité de leurs valeurs à la sortie attendue ; sans réseau. Elle s'arrête au premier vert ; un vert juste
au juge strict est décomposé dans les listes du marcheur (`demonstrations.decomposer`) pour devenir une démonstration.

**MBPP train, 372 tâches, 1 000 programmes, même exclusion de la tâche dans les comptes, 1 ouvrier, 87 min** — à comparer à la recherche
de la boucle au tour 0 (réseau de base, même budget) :

| recherche | tâches avec un vert | premier vert juste (strict) à 10 / 100 / 1 000 | dégénérés |
|---|---|---|---|
| boucle, tour 0 (réseau de base, λ = 1) | 58 | 15 / 22 / 29 (plafond 32 avec « tous les verts ») | 26 tâches sans juste |
| I2 + I1 | 83 | **31 / 38 / 43** | 40 |

43 tâches justes contre 32 ; 29 communes, 14 trouvées seulement par I2, 3 seulement par le tour 0. Mais pour la boucle, le gain en
données est faible : des 14 nouvelles, **une seule** (MBPP 688) n'avait pas déjà sa référence décomposée ; 41 démonstrations (2 justes
non décomposables : module `statistics` absent des listes).

## 7. Le choix guidé des réseaux de la boucle (MBPP validation, 2 676 pas)

« Guidé » : à chaque pas d'une référence de MBPP validation décomposée (72 tâches), le réseau reçoit l'état exact de la référence ; on
compte la part des pas où son option de rang 1 est celle de la référence. Mesure fine (2 676 pas) là où la recherche sur validation ne
compte que ~8 tâches justes. Le tuteur seul : 41,3 %.

| réseau | démonstrations d'entraînement | époques (meilleure) | choix guidé, validation | choix guidé, test (contrôle, jamais entraîné) |
|---|---|---|---|---|
| base (`marcheur-code-c4b-enonce-anonyme`) | 356 | 30 (12) | **53,85 %** | 51,82 % |
| tour 0 (+ 47 trouvées sur MBPP train) | 403 | 30 (14) | 54,04 % | 52,17 % |
| tour 1 (+ 93 fonctions du corpus trouvées) | 496 | 30 (10) | 52,99 % | 51,62 % |
| tour 2 sans I2 (+ 77 du corpus, fonctions d'I3) | 573 | 30 (7) | 52,77 % | 51,47 % |
| tour 1 + références (+ 3 535 décomposées directement) | 4 031 | 15 (7) | 52,09 % | 50,81 % |
| le même, affiné sur le style de MBPP (10 passages, pas 10⁻⁴) | 403 | 10 (8) | 52,77 % | 52,00 % |

Lecture : **chaque ajout de fonctions du corpus fait baisser le choix guidé sur MBPP** (53,9 → 52,1 % avec les 3 535 références) ;
l'affinage sur le style de MBPP en reprend une partie (52,8 %) sans revenir au niveau de base ; seules les démonstrations trouvées sur
MBPP train (tour 0) ne font pas baisser (+0,2 point, dans le bruit). Même constat que C4 avec 1 886 fonctions courtes : le corpus
n'écrit pas comme MBPP, et le réseau de 2,9 M partage sa capacité entre les deux styles.

## 8. La courbe de validation (MBPP validation, 90 tâches, 1 000 programmes, premier vert, juge strict)

La recherche est la même pour toutes les lignes (tuteur de l'énoncé + réseau, λ = 1, bornes de C3) ; seul le réseau change. Lecture
de la ligne « base » : 11 tâches ont un vert dans les 1 000 premiers programmes, 8 ont un premier vert juste au juge strict.

| réseau | données | verts | justes stricts à 10 / 100 / 1 000 | tâches justes |
|---|---|---|---|---|
| base | 356 démonstrations | 11 | 4 / 6 / **8** | 514, 517, 551, 565, 567, 569, 587, 600 |
| tour 0 | + 47 trouvées (MBPP train) | 12 | 4 / 6 / **8** | les mêmes 8 |
| tour 2, MBPP seul (`marcheur-code-c6-tour2-mbpp`) | + 62 trouvées sur MBPP train et variantes (dont 41 par I2), dédoublonnées | 12 | 4 / 6 / **8** | les mêmes 8 |
| références + affinage (`marcheur-code-c6-tour1-references-affine`) | 4 031 puis affiné sur 403 | 10 | 3 / 6 / **8** | les mêmes 8 (MBPP 567 au 296ᵉ) |

**La courbe est plate** : les mêmes 8 tâches à chaque tour ; seul leur rang bouge (MBPP 567 : 176ᵉ → 135ᵉ → 116ᵉ programme ; MBPP 551 :
203ᵉ → 292ᵉ → 170ᵉ). Sur le test (mesures arrêtées, §3) : base 35, tour 0 33 ; morceaux du tour 1 et du tour 2 égaux à la base.

## 9. Deux cas concrets

### 9.1 Une tâche gagnée par la boucle : MBPP 62 (test, tour 0) — ce qui a changé dans le réseau

« Write a python function to find smallest number in a list », `def smallest_num(xs):`. Le tour 0 la résout au 253ᵉ programme
(`v1 = min(xs)` / `return v1`, juste au juge strict) ; la base ne la trouve pas dans les 1 000. Le programme rejoué pas par pas sous les
trois réseaux (`boucle.py chemin`) : à 9 trous sur 10, l'option prise est au rang 1 de la recherche pour les trois. Le trou qui décide
est le **nom appelé** de `⟨nom⟩(xs)` : le tuteur met `min` 5ᵉ ; la probabilité du réseau pour `min` passe de 1,4 % (base) à 1,7 %
(tour 0), ce qui le fait passer du **12ᵉ au 8ᵉ rang** du score combiné — et la recherche ne garde que les **8** premiers noms à chaque
trou (`COUPES`). Au tour 2 (MBPP seul), `min` revient au 10ᵉ rang (1,5 %) : la tâche serait de nouveau coupée. Le gain tient à 0,3 point
de probabilité au bord de la coupe ; les démonstrations du tour 0 qui l'expliquent le plus directement sont MBPP 970 et 924
(`min(x, y)`, `max(y, x)`) et MBPP 62 n'y figure pas (côté test).

### 9.2 Une tâche jamais résolue : MBPP 557 (validation) — ce qui manque

« Write a function to toggle characters case in a string », référence décomposée `v1 = string.swapcase()` / `return v1` (10 choix).
Rangs de la référence sous la recherche (base / tour 2) : 9 trous au rang 1 à 4, mais l'**attribut** `swapcase` est au rang 54 sur 96
chez le tuteur, **63 (base) et 62 (tour 2)** sous le score combiné — la recherche n'en garde que les 8 premiers. Aucun réseau de la boucle
n'a vu « toggle » associé à `swapcase` (aucune démonstration de MBPP train ne l'écrit ; dans le corpus, `swapcase` est rare) : le choix
appris ne peut pas monter une option que ses données ne contiennent pas. Ce qui la résoudrait : le calque des effets d'I1, qui trouve
`A.swapcase()` en exécutant les méthodes de `str` sur les couples des tests (la sortie attendue est la chaîne aux casses inversées) —
c'est une valeur, pas une fréquence.

## 10. Lecture

1. **La boucle ne fait pas monter MBPP** : base 35 → tour 0 33 sur le test ; 8 → 8 → 8 sur la validation ; choix guidé 53,9 → 54,0 →
   53,3 %. Raison mesurée : la recherche ne trouve sur MBPP train presque rien que les références décomposées ne contenaient déjà (tour
   0 : 4 tâches nouvelles sur 32 ; I2 : 1 sur 43 ; variantes : 0). Le réseau voit les mêmes programmes une seconde fois.
2. **Le volume venu du corpus dilue le style de MBPP** : 3 535 références de fonctions du corpus (décision de l'utilisateur) font baisser
   le choix guidé de 1,8 point ; l'affinage en reprend 0,7. Même constat que C4 avec 1 886 fonctions courtes.
3. **Ce que la recherche apporte, elle l'apporte au moment de répondre** : I2 + I1 trouvent 43 justes sur MBPP train (contre 32) et 46
   sur MBPP test (I2) — mais ce gain ne passe pas dans le réseau par imitation : ce que I2 trouve en plus est surtout ce que la référence
   contenait déjà, et ce qui manque (MBPP 557 : `swapcase`) est une option mal rangée que les données ne montrent jamais.
4. **La tête de valeur** apprend peu (aire ROC 0,62 sur des préfixes de 32 tâches) ; non mesurée dans la recherche.

## 11. Non fait

- Courbe sur MBPP test au-delà du tour 0 (arrêtée par la règle de 20 h 45) ; HumanEval en contrôle (idem).
- La tête de valeur dans la recherche à budget égal (μ, coupe) : codée (`--valeur --mu --coupe`), testée (logits identiques au réseau),
  non mesurée — l'aire ROC de 0,62 ne la justifiait pas avant la passe.
- Le tour 2 sur toutes les références avec les démonstrations d'I2 (`marcheur-code-c6-tour2` avec `--references`) : arrêté à la 3ᵉ
  époque sur 15 (choix guidé 51,2 %, sous la base) au profit de la variante MBPP seul.
- La recherche d'I2 sur les 1 332 fonctions de la fabrique dont la référence sort des listes (ce que la boucle pourrait ajouter « en
  plus » des références) ; les traces de valeurs par ligne d'I7 comme cible du marcheur (pas encore poussées à 23 h).
- La relecture des rejets du juge strict sur les nouvelles réponses (la colonne « corrigé par la lecture » n'utilise que la liste de C4c).

## 12. À takalaya

- Le rang d'une option dans la liste coupée décide de tout (MBPP 62 : 12ᵉ → 8ᵉ) : une coupe par masse de probabilité plutôt qu'à un
  nombre fixe d'options par sorte serait une lecture « les options du nœud jusqu'à 95 % de la masse » à exposer côté listes.
- Les attributs d'un type (`str.swapcase`) devraient porter leurs effets (I1) comme faits du nœud de méthode, lisibles au trou
  d'attribut, au lieu d'une fréquence de corpus.

## 13. Fichiers, commandes, commits

- Code : `poc/code_sachable/boucle.py` (`RechercheBoucle` : « tous les verts », rouges échantillonnés, tête de valeur dans le même
  passage ; `rejouer` ; collecte avec juge strict, critique de C4c pour le corpus, I2 + I1 (`--i2`), fonctions apprises d'I3
  (`--appris`) ; `preparer_tranches` (fabrique par profondeur, garde contre la fuite) ; `decomposer_references` ; `entrainer_tour`
  (dédoublonnage par tâche d'origine, `--references`, `--mbpp-seul`) ; `affiner` ; tête de valeur ; `comparer`, `chemin`, `fusionner`).
  Test : `poc/tests/test_raisonnement_boucle.py` (3 tests).
- Commandes (depuis `poc/`, `./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.boucle …`) : `collecter --tour 0 --cotes
  train` ; `collecter --tour 2 --i2 --cotes train` ; `tranches` ; `references --jeu fabrique|corpus-court` ; `entrainer --tour k
  [--references] [--mbpp-seul] [--nom …]` ; `affiner --tour 1 --depart … --nom …` ; `mesurer --tour k --cotes validation --modele …` ;
  `valeur-prefixes --tour 0` ; `valeur-entrainer …` ; `chemin --id mbpp/62 --fichier … --modeles …`.
- Données : `poc/data/raisonnement/c6-boucle/` (`tour0/`, `tour1/`, `tour2/` : collectes, démonstrations, mesures ; `references/` ;
  `fabrique-tranches.jsonl.gz`) ; modèles `poc/data/modeles/marcheur-code-c6-*.pt`, `valeur-c6-tour2.pt`.
