# C2 et C3 de PLAN-CODE-CONTRAINTES : le jeu « sachable » du code et le solveur sans réseau (2 novembre 2026, nuit)

Agent : C2 puis C3 de `docs/PLAN-CODE-CONTRAINTES.md` (Opus). Code : `poc/code_sachable/` (`bac.py`, `fils_bac.py`, `taches.py`,
`corpus_io.py`, `gabarits.py`, `listes.py`, `couverture.py`, `solveur.py`) ; tests `poc/tests/test_code_sachable.py` (6),
`poc/tests/test_code_solveur.py` (2). Données : `poc/data/jeux/mbpp/`, `poc/data/jeux/humaneval/` (téléchargées),
`poc/data/connaissance/c2c3/` (tâches, comptes, couvertures, résultats du solveur, démonstrations). Rien dans `takalaya/`, les bases
`code-*.rkyv`, `successions.rkyv`, `types.rkyv` n'a été modifié ; ces bases sont seulement lues (mmap).

## 0. De quoi il s'agit, sur un cas

**Une tâche spécifiée** est une fonction à écrire dont on donne trois choses : un énoncé, une signature, des tests. Cas réel (MBPP,
tâche 17 du test) :

```
énoncé     « Write a function to find the perimeter of a square. »
signature  def square_perimeter(a):
tests      assert square_perimeter(10)==40 ; assert square_perimeter(5)==20 ; assert square_perimeter(4)==16
```

La solution de référence (`return 4*a`) ne sert qu'à mesurer ; le solveur ne la voit jamais. La **spécification** — ce qu'un système a le
droit de lire — est l'énoncé, la signature et les tests. Les **littéraux de la spécification** sont les constantes qu'on y lit : ici
`10, 40, 5, 20, 4, 16` (le `4` de la solution y est, par chance : c'est une entrée du troisième test).

**Écrire un corps = une suite de choix**, chacun dans une liste fermée que donne un tuteur (`docs/PLAN-TUTEUR.md`). Pour `return 4*a` :

1. la **forme courte** de l'instruction (C0, la sorte (c) des successions : le type de l'instruction et le type de ses enfants directs) :
   `renvoi{valeur:opération_binaire}`, choisie dans la liste de C0 pour le contexte « début d'un corps de fonction » ;
2. le **gabarit** de l'expression rendue — l'expression dont on a vidé les feuilles : `4*a` a le gabarit
   `BinOp[*](left=Constant:int,right=Name)`, écrit en code `⟨int⟩ * ⟨nom⟩` ; il est choisi dans la liste des gabarits comptés à la
   place `Return.value` (la place = le type du parent et le champ) ;
3. chaque **feuille** : le littéral `4` (liste : les entiers de la spécification, puis les entiers fréquents du corpus), le nom `a`
   (liste : les noms visibles — paramètres, variables déjà liées, natifs comme `len`) ;
4. la **fin du bloc** (`⟨fin⟩`, dans la liste de C0).

Un **pas** est une instruction (à toute profondeur de bloc ; la ligne `def` est donnée). `return 4*a` fait 1 pas et 5 choix.

**La couverture** (C2) : pour chaque solution de référence, on rejoue ses choix et on cherche le **rang** de chacun dans la liste de son
tuteur (rang 1 = premier). Une solution est **exprimable à N** quand tous ses choix sont dans les N premiers de leur liste ; **en au plus
k pas** quand elle a de plus au plus k instructions. C'est l'équivalent, pour le code, de « le fait est écrit dans la base » pour 2Wiki
(76,8 % puis 91,8 % des faits) : si le choix juste n'est pas dans la liste, aucun réseau qui choisit dans la liste ne peut écrire la
solution. Le **jeu sachable** est l'ensemble des tâches exprimables (fichiers `sachable-<variante>-<jeu>.json`, aux coupes 20, 100, ∞).

**Le solveur** (C3) : il énumère les corps en prenant chaque choix dans la liste du tuteur, du plus probable au moins probable (produit
des scores des choix), exécute chaque programme complet avec les tests dans un processus fils, et s'arrête au premier vert. Le
**budget** est le nombre de programmes essayés.

## 1. Les jeux (C2, pas 1 et 2)

### 1.1 MBPP et HumanEval

- **Provenance et licence, vérifiées le 2 novembre 2026 avant le téléchargement** : MBPP (*Mostly Basic Python Problems*, Austin et al.
  2021, Google Research) — dépôt Hugging Face `google-research-datasets/mbpp`, révision `4bb6404f`, fiche « license: cc-by-4.0 », section
  « Licensing Information : CC-BY-4.0 » ; même licence dans le dépôt d'origine `google-research/google-research/mbpp`. HumanEval (Chen et
  al. 2021, OpenAI) — `openai/openai_humaneval`, révision `7dce6050`, fiche « license: mit », section « MIT License ». Entrées ajoutées
  au catalogue (`poc/jeux/catalogue_jeux.py`), téléchargées par `poc/jeux/telecharger.py mbpp humaneval` dans `poc/data/jeux/mbpp/` et
  `poc/data/jeux/humaneval/` avec leur `MANIFEST.json` (sommes SHA-256). 0,35 Mo et 0,08 Mo.
- **Tailles** : MBPP full 974 tâches (train 374, validation 90, test 500, prompt 10), chacune avec 3 assertions visibles et, pour une
  partie, des assertions « challenge » (cachées) ; MBPP sanitized 427 (train 120, validation 43, test 257, prompt 7), relue à la main par
  les auteurs ; HumanEval 164 (une fonction `check` par tâche ; les exemples de la docstring `>>> f(…)` forment la spécification, `check`
  le contrôle).
- **Les données sont traitées comme non fiables** : aucune ligne téléchargée ne s'exécute dans le processus qui la lit. Le **bac**
  (`bac.py`) lance un fils `python -s -P fils_bac.py` sous `unshare -rn` (nouvel espace de noms réseau : aucune interface ; vérifié par le
  test : `socket.create_connection(("1.1.1.1", 80))` lève `OSError`), dans un dossier temporaire vide, mémoire bornée à 2 Go, fichiers à
  10 Mo, `PYTHONHASHSEED=0`, un minuteur par programme et par test ; le protocole passe par un tube à part (ce que le code écrit sur
  stdout / stderr va à `/dev/null`). Un fils qui ne répond pas est tué et le lot rejoué programme par programme. Débit : 20 000
  programmes / s sur des fonctions triviales.
- **Références vérifiées dans le bac** : MBPP full 972 / 974 vertes (les 2 rouges, tâches 367 et 927, ont des tests qui lisent une
  variable `root` jamais définie : défaut du jeu), sanitized 427 / 427, HumanEval 164 / 164. Fichiers `taches-<jeu>.jsonl` : énoncé,
  entrée, paramètres, tests, tests cachés, littéraux de la spécification, types des paramètres lus dans les entrées des tests
  (`remove_Occ("hello","l")` → `s : str`, `ch : str`).

### 1.2 Ce que la tâche montre et ce qui juge : deux protocoles

Le 2 novembre au soir, l'agent G4b a signalé que le champ `litteraux` des tâches contient les littéraux des 3 assertions de MBPP : pour
son tuteur, qui écrit l'assertion 2 en tenant l'assertion 2 à part, c'était une fuite (couverture des arguments 39,8 % au lieu de 27,3 %).
Ce qui fait une fuite dépend de ce que la tâche est censée montrer. Deux protocoles, décrits sur MBPP 17 :

- **protocole A** (celui de MBPP, Austin et al. 2021 : les 3 assertions sont écrites dans la demande) — la tâche montre l'énoncé, la
  signature et `square_perimeter(10)==40`, `(5)==20`, `(4)==16` ; littéraux visibles 10, 40, 5, 20, 4, 16 ; le solveur filtre par les 3
  assertions ; ce qui juge, ce sont les assertions « challenge » de MBPP quand la tâche en a. **Vérifié : dans ce protocole le champ ne
  contient aucun littéral caché** — 0 tâche MBPP sur 974 n'a un littéral qui ne soit que dans ses assertions « challenge », 0 HumanEval
  sur 164 un littéral qui ne soit que dans `check` (le champ de HumanEval est relu dans les seuls exemples de la docstring) ;
- **protocole B** (strict, demandé par le coordinateur) — la tâche montre l'énoncé, la signature et la PREMIÈRE assertion seulement
  (`square_perimeter(10)==40` : littéraux 10, 40 ; type de `a` lu dans `10`) ; le solveur filtre par elle ; les assertions 2 et 3, puis les
  « challenge », jugent. Sous A, 952 tâches MBPP sur 974 ont dans leur champ un littéral que B ne montre pas. HumanEval : B = A. Jeu du
  corpus : la première assertion enregistrée visible, les autres jugent.

**Protocole retenu** : les deux sont mesurés ; **A reste le protocole principal** (c'est celui de MBPP et des chiffres publiés, et il ne
voit aucun test juge), **B est le contrôle** : il dit ce que vaut le système quand les tests qui jugent ne sont pas ceux qui filtrent, et
il attrape les programmes dégénérés qui ne passent que les tests visibles (§3). `taches.appliquer_protocole`, option `--protocole` de
`couverture.py` et `solveur.py`.

### 1.3 Le jeu tiré du corpus (fonctions courtes avec entrées / sorties enregistrées)

**Ce qu'on prend** : les fonctions de premier niveau d'un module (pas les méthodes), au plus 15 lignes de corps (docstring, lignes vides
et commentaires non comptés), sans `yield` / `global`, sans décorateur, avec au moins un paramètre positionnel, des bases stdlib,
tiers-1 à 4 et CommitPackFT. **Les entrées viennent de leurs propres tests** : les exemples de doctest de la fonction ou du module
(`>>> f(3)` puis `9`), et les appels `f(…)` à arguments littéraux des fichiers de test du même projet — ceux des bases et, pour les
paquets tiers, ceux du disque (roues extraites `poc/data/corpus/paquets/<projet>/`, `site-packages` : 5 286 fichiers de test lus). La
fonction est exécutée dans le bac sur chaque entrée, avec un mini-module (les imports qu'elle lit, les constantes de premier niveau, les
fonctions du module qu'elle appelle) ; la sortie est gardée si c'est un littéral relisible ; l'attendu écrit dans le test, quand il y en
a un, sert de contrôle.

**Résultat** (`taches-corpus-io.jsonl`, 107 s) : 846 fonctions candidates ont au moins une entrée ; **255 tâches gardées** (doublons de
texte retirés), 1 385 entrées tirées des tests (315 de doctests, 1 070 de fichiers de test) ; **466 attendus écrits en accord avec la
sortie enregistrée, 4 en désaccord** (paire écartée). Une fonction sur 3,3 seulement est gardée : 253 mini-modules ne s'exécutent pas
(96 modules absents, 46 `ImportError`, 93 `NameError` sur un nom du module non repris, 18 autres) ; 336 fonctions n'ont aucune sortie
littérale (791 entrées lèvent une exception — des appels écrits dans un `assertRaises` —, 209 rendent un objet non littéral). Par côté : **248 côté train, 7 tenues à part** (p3-dev 3, p3-test 4) : le partage de P3 est par
fichier, et les fichiers de test qui donnent les entrées sont presque tous dans des paquets du côté train. Paires par fonction : 1 → 95
fonctions, 2 → 51, 3 → 34, 4 → 20, 5 et plus → 55.

Trois tâches du jeu, telles qu'écrites :

- `twisted/python/compat.py::cmp` (7 entrées du fichier de test) : `if a < b: return -1 / elif a == b: return 0 / else: return 1` ;
  `assert cmp('a', 'a') == 0`, `assert cmp(1, 1) == 0` ;
- `sklearn/tree/_export.py::_rgb_to_hexstring` : `return '#%02x%02x%02x' % tuple(rgb)` ; `assert _rgb_to_hexstring((0, 255, 0)) == '#00ff00'` ;
- `stdlib/_pydecimal.py::_decimal_lshift_exact` (doctest) : `assert _decimal_lshift_exact(3, 4) == 30000`.

**Limite** : 255 tâches dont 7 tenues à part : ce jeu sert d'entraînement (démonstrations pour C4), pas de mesure honnête — ses gabarits
ont été comptés sur les mêmes fichiers.

## 2. La couverture (C2, pas 3)

### 2.1 Les listes des tuteurs

Chaque sorte de choix a sa liste (`listes.py`, classe `Tuteurs`). Les comptes viennent du **côté train du corpus** (46 570 fichiers : la
bibliothèque standard, les paquets tiers et CommitPackFT train, le même côté que C0), sauf mention.

- **instruction** : la liste de C0 (`Successions.attestes("c", …)`, base `successions.rkyv`), repli contexte 2 → 1 → 0 ;
- **gabarit** : comptés par `ast` sur les 1 658 703 instructions des 273 003 fonctions du corpus (`gabarits.py`, 92 s, 2 processus) :
  270 216 gabarits distincts de 16 nœuds au plus, **95 356 vus au moins deux fois** (les seuls gardés), à 71 places. Contrôle : la forme
  courte calculée par `ast` est identique à celle de C0 pour les 77 116 instructions de Cortex. Quand le gabarit entier n'est pas dans la
  liste, l'**étage** (le gabarit d'un seul nœud, enfants en trous : `BinOp[+](left=?,right=?)`, 4 817 distincts) puis un gabarit par
  trou ;
- **nom lu** : paramètres et variables liées avant (le plus récent d'abord), noms globaux (imports, fonctions de la solution, noms du
  contexte donné), natifs rangés par leur compte à cette place ; la part de chaque groupe à une place est comptée (à `Call.func`, les
  natifs et les globaux dominent ; à `Call.args`, les locaux) ;
- **attribut** : C0 (b.) si la valeur vient d'un appel (`m = re.match(…)` → `.group` d'abord), C0 (a) après une méthode, les attributs
  comptés d'un module (`math.⟨?⟩`), puis C1 (`types.rkyv` : les membres du type de la valeur, hérités compris, rangés par leur fréquence
  dans le corpus) ; le type d'un paramètre vient des entrées des tests (`s` reçoit `"hello"` → `builtins.str`), celui d'une variable de
  l'expression qui la produit (`t = s.strip()` → `builtins.str`, par le `rend` de `str.strip`) ;
- **littéral** : ceux de la spécification de la sorte demandée (score 0,5 partagé), puis les 30 plus fréquents du corpus ;
- **mot-clé**, **opérateur augmenté**, **module importé** (les modules de la bibliothèque standard, comptés), **nom importé** ;
- **nom écrit** : une variable neuve, toujours permise (rang 1).

Trois **variantes** : `corpus` (ce qui précède) ; `corpus+demande` (un nom qui ressemble à un mot de l'énoncé ou du nom de la fonction
passe devant : « maximum » ou `max_of_nth` → `max` ; « reverse » → `reversed`) ; `corpus+demande+mbpp-train` (les mêmes comptes faits
aussi sur les 374 solutions de MBPP train, mêlés à moitié : MBPP n'écrit pas comme Django). **Pour cette dernière, seule la partie test
de MBPP est une mesure honnête** (les solutions de train sont dans les comptes) ; tous les chiffres MBPP ci-dessous sont sur le test.

### 2.2 Chiffres bruts

**Par k, MBPP full test (499 tâches à référence verte), variante `corpus+demande+mbpp-train`.** Lecture de la ligne k = 2 : 30,7 % des
solutions ont au plus 2 instructions ; 8,6 % ont au plus 2 instructions ET tous leurs choix dans les 20 premiers de leur liste ; 28,3 %
ont au plus 2 instructions et tous leurs choix quelque part dans la liste.

| k | au plus k pas | exprimable à N = 5 | N = 20 | N = 100 | N = ∞ |
|---|---|---|---|---|---|
| 1 | 6,2 | 0,0 | 1,8 | 5,2 | 6,0 |
| 2 | 30,7 | 0,2 | 8,6 | 22,2 | 28,3 |
| 3 | 44,1 | 0,6 | 12,4 | 33,3 | 40,7 |
| 4 | 51,7 | 1,0 | 14,2 | 38,3 | 46,5 |
| 5 | 63,3 | 1,2 | 17,4 | 45,7 | 55,3 |
| 6 | 69,9 | 1,2 | 18,0 | 50,3 | 61,3 |
| 7 | 75,6 | 1,2 | 18,6 | 54,1 | 66,1 |
| 8 | 81,6 | 1,2 | 19,2 | 57,7 | 71,5 |
| tous | 100 | 1,2 | **19,8** | **69,7** | **87,6** |

(Une solution exprimable compte 17 choix en médiane ; 4 pas en médiane.)

**Toutes les variantes et tous les jeux, k quelconque** (exprimable à N = 20 / 100 / ∞, en %) :

| jeu (côté) | tâches | corpus | corpus+demande | corpus+demande+mbpp-train |
|---|---|---|---|---|
| MBPP full (test) | 499 | 4,4 / 57,3 / 84,6 | 5,0 / 58,1 / 84,6 | **19,8 / 69,7 / 87,6** |
| MBPP sanitized (test) | 257 | 6,2 / 61,1 / 84,4 | 6,6 / 61,1 / 84,4 | 25,3 / 70,8 / 87,5 |
| HumanEval | 164 | 4,3 / 54,3 / 79,3 | 5,5 / 56,1 / 79,3 | 11,6 / 67,1 / 84,1 |
| corpus (toutes) | 255 | 7,5 / 33,7 / 41,6 | 7,5 / 33,7 / 41,6 | 9,4 / 31,8 / 42,7 |

**Les jeux sachables** (MBPP full test, variante principale) : **99 tâches à N = 20, 348 à N = 100, 437 à N = ∞** sur 499 (fichier
`sachable-corpus+demande+mbpp-train-mbpp-full.json`, qui liste aussi les tâches de train).

**Par sorte de choix** (MBPP full test ; rang du choix de la référence ; « taille » = taille médiane de la liste offerte). Lecture de la
ligne « nom lu » : 5 013 noms lus dans les 499 solutions ; le nom de la référence est le premier de la liste 28,8 % du temps, dans les 5
premiers 79,9 %, dans les 20 premiers 98,1 %, quelque part 99,9 % ; la liste compte 127 noms en médiane.

| sorte | choix | top-1 | top-5 | top-20 | dans la liste | taille | top-1 / 5 / 20, variante `corpus` |
|---|---|---|---|---|---|---|---|
| instruction (C0) | 2 731 | 22,6 | 59,9 | 89,6 | 100 | 516 | 10,3 / 44,3 / 79,3 |
| fin de bloc (C0) | 1 364 | 96,5 | 99,9 | 100 | 100 | 462 | 94,9 / 99,0 / 99,9 |
| gabarit (entier) | 3 996 | 62,7 | 74,0 | 79,7 | 89,5 | — | 55,7 / 68,6 / 75,9 |
| nom lu | 5 013 | 28,8 | 79,9 | 98,1 | 99,9 | 127 | 35,7 / 84,4 / 95,8 |
| nom écrit | 1 472 | 100 | 100 | 100 | 100 | 1 | — |
| attribut (C0 + C1) | 222 | 30,6 | 64,4 | 91,0 | 98,2 | 345 | 32,4 / 64,4 / 89,2 |
| littéral | 1 836 | 35,2 | 78,5 | 92,3 | 94,0 | 41 | 32,5 / 72,1 / 91,9 |
| mot-clé | 15 | 80,0 | 100 | 100 | 100 | 111 | 80,0 / 100 / 100 |
| opérateur augmenté | 150 | 76,7 | 88,7 | 100 | 100 | 13 | 76,7 / 88,7 / 100 |
| module importé | 90 | 24,4 | 68,9 | 88,9 | 100 | 500 | 0,0 / 2,2 / 50,0 |
| nom importé | 28 | 28,6 | 78,6 | 92,9 | 100 | 26 | 25,0 / 75,0 / 92,9 |

(« gabarit » : la part des expressions dont le gabarit ENTIER est à ce rang ; une expression dont le gabarit entier manque peut encore
passer par l'étage — d'où 89,5 % « dans la liste » pour le gabarit entier, mais 2 solutions seulement sur 499 dont le premier manque
à N = ∞ est un gabarit.)

**Le premier choix qui manque** quand la solution n'est pas exprimable (MBPP full test, variante principale) : **à N = ∞, 62 solutions
sur 499 ; 54 fois un littéral**, 3 un attribut, 2 un gabarit, 2 un nom lu, 1 une classe (non prise en charge). **À N = 20, 400
solutions : 153 fois un gabarit, 146 une instruction**, 51 un littéral, 35 un nom, 9 un module, 6 un attribut. Les littéraux manquants
sont des expressions régulières (`'[a-z][^a-z]*'`, `'^[a-z]+_[a-z]+$'`), des approximations de π (`3.1415`), des constantes de
l'énoncé écrites autrement (`26` lettres, `180` degrés) : ni dans la spécification, ni parmi les 30 constantes fréquentes du corpus.

### 2.3 Trois cas concrets (MBPP test, variante principale)

**Cas 1 — un littéral absent (le cas le plus fréquent).** Tâche 15, « Write a function to split a string at lowercase letters. » ;
référence (2 pas) : `import re` puis `return re.findall('[a-z][^a-z]*', text)`. Tous les choix sont dans leurs listes sauf la chaîne
`'[a-z][^a-z]*'` : la spécification ne contient que les mots des tests (`'AbCd'`, `'bC'`, `'d'`, `'Python'`, `'y'`…) et le corpus n'a pas
cette expression régulière parmi ses chaînes fréquentes. Aucun tuteur de comptes ne la donnera : il faut la composer (lettre à lettre ou
par un tuteur des expressions régulières).

**Cas 2 — un attribut d'un module mal connu.** Tâche 124, « get the angle of a complex number » ; référence : `import cmath`,
`cn=complex(a,b)`, `angle=cmath.phase(a+b)`, `return angle`. Le module `cmath` est rare dans le corpus : ses attributs comptés
(`attributs_de_module["cmath"]`) ne contiennent pas `phase`, et la liste des attributs ne lit pas encore les fonctions d'un module dans
C1 (`types.rkyv` a `cmath.phase`, mais pas de lien « membre de module »). `phase` manque.

**Cas 3 — un nom jamais défini (défaut de la référence).** Tâche 218, « minimum operations required to make two numbers equal » ; la
référence appelle `swap(A,B)`, défini nulle part (la branche n'est jamais exécutée par les tests). Le nom n'est dans aucune liste : le
tuteur des noms ne propose que ce qui est visible, et c'est juste.

Un cas exprimable, pour comparaison : tâche 14, « find the volume of a triangular prism », `return ((l * b * h) / 2)` : 1 pas, choix
aux rangs instruction 10 / 516, noms 3, 2, 1 / 126, littéral `2` au rang 4 / 40, fin de bloc 1 ; le gabarit entier de
`(l*b*h)/2` n'est pas dans la liste, l'étage `BinOp[/](left=?,right=?)` l'est : 9 choix à N = ∞, 11 à N = 20.

### 2.4 Avant / après le protocole strict (B)

Les chiffres des §2.2–2.3 sont sous le protocole A. Sous B, seuls changent les littéraux de la spécification (ceux de la première
assertion) et les types des paramètres (lus dans la première assertion). MBPP full test, exprimable à N = 20 / 100 / ∞ :

| variante | A (3 assertions visibles) | B (1 assertion visible) |
|---|---|---|
| corpus | 4,4 / 57,3 / 84,6 | 4,6 / 55,5 / 82,2 |
| corpus+demande | 5,0 / 58,1 / 84,6 | 5,2 / 56,3 / 82,2 |
| corpus+demande+mbpp-train | **19,8 / 69,7 / 87,6** | **19,0 / 67,9 / 85,6** |

Jeux sachables (MBPP test, variante principale) : 99 / 348 / 437 sous A → 95 / 339 / 427 sous B. Littéraux de la référence dans la liste :
94,0 % → 92,7 % ; leur rang s'améliore (top-5 78,5 → 83,2 %) parce que la liste compte moins de littéraux de spécification qui se font
concurrence. HumanEval et MBPP sanitized : identiques à 0,1 point près (HumanEval ne change pas de protocole ; sur sanitized les littéraux
des assertions 2 et 3 ne servaient à aucune solution exprimable). Jeu du corpus : 41,6 → 40,0 % à N = ∞. **La fuite, au sens de B, valait
2 points de couverture.**

### 2.5 Lecture

1. **Le plafond est haut, la liste est longue.** 87,6 % des solutions de MBPP test sont faites de choix offerts (84,6 % sans aucun compte
   de MBPP) — le pendant des 91,8 % de faits écrits de 2Wiki. Mais à 20 options par choix, il n'en reste que 19,8 % (4,4 % sans MBPP
   train) : une solution compte ~17 choix, et il suffit d'un seul hors des 20 premiers. 2Wiki avait ~13 relations puis ~3,5 cibles par
   pas sur 2 pas ; ici il y a 17 choix dont les listes font 40 à 500 options.
2. **Les deux maillons faibles à N = 20 sont l'instruction et le gabarit**, pas les feuilles : noms 98,1 %, littéraux 92,3 %, attributs
   91,0 % au top-20 ; instruction 89,6 %, gabarit entier 79,7 %. Les comptes de MBPP train (374 solutions seulement) font passer
   l'instruction au top-5 de 44,3 à 59,9 % et la couverture à N = 20 de 4,4 à 19,8 % : le style du domaine compte plus que la taille du
   corpus.
3. **Ce qui manque à N = ∞ est du texte neuf**, comme pour les commits (60 % des valeurs neuves hors de vue) mais beaucoup plus rare :
   54 solutions sur 499 ont un littéral absent, surtout des expressions régulières et des constantes physiques.
4. **Les mots de la demande aident peu** (+0,6 point à N = 20 et N = 100) : ils font monter `max`, `sorted`, `heapq`, mais font aussi
   descendre les paramètres (nom lu top-1 35,7 → 28,8 %).
5. **Le jeu du corpus est plus dur** (41,6 % à N = ∞) : ses fonctions lisent des attributs d'objets de type inconnu (`.splitext`,
   `.as_posix`), des noms d'exception de leur paquet (`StatisticsError`), des littéraux propres (`'!L'`, `'ascii'`).

## 3. Le solveur sans réseau (C3)

### 3.1 Comment il cherche

Le solveur (`solveur.py`) écrit la fonction choix par choix, avec les mêmes sortes de choix que la couverture : forme de l'instruction
(C0), gabarit d'expression (ou étage), noms, attributs (C0 + C1), littéraux, mots-clés, opérateur augmenté, module importé, fin de bloc.
Chaque liste est **coupée** à ses N premières options (instruction 10, gabarit 10, nom 8, attribut 8, littéral 8, mot-clé 4) et le score
d'une option est sa part dans la liste coupée. Un état partiel garde la pile des trous à remplir dans l'ordre d'évaluation (la source
d'une compréhension avant sa variable, l'objet avant son attribut) et la portée (ce qui est lié, avec les types connus). La recherche est
**meilleur d'abord** sur la somme des log-scores, paresseuse (l'option i + 1 d'un état n'entre dans la file qu'au moment où l'option i en
sort) : les programmes complets sortent exactement par score décroissant. Chaque programme complet et nouveau est exécuté avec les tests
qui filtrent, par lots de 64, dans le bac ; on s'arrête au premier vert. Bornes : 6 instructions, 2 blocs imbriqués, 2 étages par
expression, 10 000 programmes, 60 s par tâche. Un programme avec une instruction sans effet (docstring, `pass`) n'est pas proposé.
Débit mesuré : **524 programmes essayés par seconde** (génération + exécution), 16 s par tâche non résolue.

**Le budget** est le nombre de programmes complets distincts essayés avant le premier vert (10, 100, 1 000, 10 000).

**Le juge.** Un programme qui passe les tests qui filtrent peut être dégénéré. Cas réel (MBPP 20, `is_woodall`, tests
`is_woodall(383) == True`, `(254) == False`, `(200) == False`) : le solveur trouve en 443 essais `v1 = x // 383` puis `return v1`, qui
rend 1, 0, 0 — égaux à True, False, False pour Python. Deux juges : (1) les tests qui jugent selon le protocole (§1.2) ; (2) **le juge par
différence** (`juge.py`) : le programme et la référence sont exécutés sur des entrées voisines de celles des tests visibles (un argument
changé à la fois : un entier k → k − 1, k + 1, 2k, 0, k + 7 ; une chaîne retournée, doublée… ; 9 à 40 entrées) ; « juste par
différence » quand le programme rend la même valeur que la référence sur toutes (au moins 3 comparées). `is_woodall(384)` : la
référence rend False, `384 // 383` rend 1 → dégénéré. Le juge par différence n'est pas une preuve : `maximum_Sum` (MBPP 23) trouvé sous
la forme `sum(max(list1))` — le max lexicographique des sous-listes — passe toutes les entrées voisines mais n'est pas juste en général.

### 3.2 Chiffres bruts

**MBPP full test, protocole A (les 3 assertions filtrent), variante principale, 499 tâches.** Lecture de la colonne 1 000 : 38 tâches ont
un programme vert parmi les 1 000 premiers essayés ; 27 de ces programmes sont justes par différence.

| | budget 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| vert aux 3 assertions | 10 | 19 | 38 | **73** (14,6 %) |
| juste par différence | 10 | 16 | 27 | **38** (7,6 %) |

Les 73 verts : 38 justes par différence, 34 dégénérés, 1 indécidable. Seuls 2 des 73 avaient des assertions « challenge » (1 verte).
Médiane : 2,3 s pour une tâche résolue. Par jeu sachable (§2.2) : sur les 99 tâches exprimables à N = 20, 29 vertes / 20 justes ; sur les
348 exprimables à N = 100, 60 / 35 ; sur les 437 exprimables à N = ∞, 68 / 35 ; sur les 62 non exprimables, 5 vertes / 3 justes (une
autre solution que la référence, plus courte : `sorted(nums)` pour « pancake sort »).

**Avec et sans l'ordre des tuteurs** (les 50 premières tâches de MBPP test ; mêmes sortes de choix ; « grammaire » = les listes de ce que
la grammaire et la portée permettent — formes attestées à la place, tous les noms visibles et natifs, tous les membres du type —, 60 à
200 options par liste, scores égaux) :

| ordre | vert à 10 / 100 / 1 000 / 10 000 | juste par différence à 10 000 | programmes complets produits |
|---|---|---|---|
| tuteurs (meilleur d'abord) | 1 / 2 / 5 / 10 | 7 | 10 000 par tâche en 16 s |
| grammaire, meilleur d'abord | 0 / 0 / 0 / 0 | 0 | **0** : 600 000 expansions sans un seul programme complet |
| grammaire, au hasard (30 s par tâche) | 0 / 0 / — / — (au plus 122 programmes) | 0 | 96 par tâche en médiane (69 à 122) en 30 s ; 1 731 descentes rendent un texte invalide |

Avec des scores égaux, la recherche meilleur d'abord devient une recherche en largeur : tous les états à 3 choix (60³ = 216 000) passent
avant le premier programme complet, qui en demande au moins 5. Le tirage au hasard dans les mêmes listes produit des programmes, mais la
plupart des descentes meurent (un trou sans option : un littéral d'une sorte absente, un nom non lié).

**Protocole B** (la première assertion seule filtre ; les assertions 2, 3 et les « challenge » jugent), les 150 premières tâches de MBPP
test, comparées au protocole A sur les mêmes tâches :

| | budget 10 | 100 | 1 000 | 10 000 |
|---|---|---|---|---|
| A : vert aux 3 assertions | 4 | 7 | 16 | 27 |
| A : juste par différence | 4 | 7 | 12 | 19 |
| B : vert à la première assertion | 11 | 44 | 89 | 122 |
| B : vert aussi aux assertions qui jugent | 4 | 7 | 10 | **13** |
| B : juste par différence | 4 | 8 | 12 | 15 |

Sous B, le premier programme qui passe la première assertion est le plus souvent une constante gardée par une condition triviale
(`if h is not None: return 240` pour `find_Volume`) : les littéraux de l'unique assertion visible sont dans la liste et le chemin est
court. 122 verts à l'assertion visible, 13 justes aux assertions qui jugent. Sous A, la même recherche trouve 19 programmes justes par
différence sur ces 150 tâches : **avec une seule assertion visible, le solveur perd un tiers de ses justes, parce qu'il s'arrête sur la
première constante qui passe.**

### 3.3 Deux cas concrets

**Une tâche résolue — MBPP 12, « sort a given matrix in ascending order according to the sum of its rows », `def sort_matrix(M):`.**
Programme trouvé au 784ᵉ essai, `return sorted(M, key=sum)` (la référence écrit `result = sorted(M, key=sum)` puis `return result`).
Le chemin, avec pour chaque choix son rang dans la liste offerte et la taille de la liste coupée :

1. instruction `renvoi{valeur:appel}` : rang 3 / 10 (devant : `affectation{cible:nom,valeur:appel}` et
   `affectation{cible:nom,valeur:littéral}` ; la docstring, première au corpus, est retirée comme instruction sans effet) ;
2. gabarit de la valeur à `Return.value`, racine `Call` : `Call(func=Name,args=Name,keywords=keyword(value=Name))` (« ⟨nom⟩(⟨nom⟩,
   ⟨mot-clé⟩=⟨nom⟩) ») : rang 7 / 10 ;
3. le nom appelé à `Call.func` : `sorted`, rang 2 / 8 (le mot « sort » de l'énoncé et du nom `sort_matrix` le fait monter) ;
4. l'argument : `M`, rang 1 / 8 (le paramètre) ;
5. le mot-clé de `sorted` : `key`, rang 1 / 4 (comptés : `key` puis `reverse`) ;
6. la valeur du mot-clé à `keyword.value` : `sum`, rang 3 / 8 ;
7. la fin du corps : `⟨fin⟩`, rang 1 / 10 (permise : un `return` avec valeur est écrit).

Log-score −10,03 ; 783 programmes de score plus haut ont été essayés avant, dont `return sorted(M)` : vert aux deux premières assertions
(l'ordre lexicographique y coïncide avec l'ordre des sommes), rouge à la troisième (`[[5,8,9],[6,4,3],[2,1,4]]`). C'est ce programme que le
protocole B rend au 2ᵉ essai.

**Une tâche non résolue — MBPP 14, « find the volume of a triangular prism », `def find_Volume(l,b,h):`, référence
`return ((l * b * h) / 2)`.** La tâche est exprimable à N = 20 (§2.3), mais pas trouvée en 10 000 programmes. Ce qui manque : le gabarit
entier de `(l*b*h)/2` n'est pas compté (il n'est pas dans la table de la place `Return.value`) ; il faut passer par l'étage
`BinOp[/](left=?,right=?)` (score 0,1 × part de l'étage), puis un gabarit pour `l*b*h` à la place `BinOp.left`, puis le littéral `2` (rang
4 / 8), et l'instruction `renvoi{valeur:opération_binaire}` est au rang 9 / 10. Chaque passage par un étage coûte un facteur ~10 au
score : plus de 10 000 programmes de deux instructions plus probables passent avant. Sous B, le solveur rend `if h is not None: return 240`
(la constante du test visible) au 2 227ᵉ essai — dégénéré.

### 3.4 Les démonstrations (pour C4)

Le solveur a été lancé sur les 372 tâches de MBPP train (références vertes), protocole A, avec les comptes de MBPP train **refaits sans
la tâche résolue** (`--sans-la-tache` : sinon sa propre solution est dans les comptes) ; sans ces comptes du tout, il en trouvait 2 sur
les 50 premières, avec eux 5. Résultat : vert à 10 / 100 / 1 000 / 10 000 essais : **10 / 22 / 39 / 62** ; justes par différence
8 / 15 / 20 / **23** (36 dégénérés, 3 indécidables). Fichiers : `poc/data/connaissance/c2c3/demonstrations-mbpp-full-train.jsonl`
(les 62, chacune avec son verdict) et `demonstrations-mbpp-full-train-justes.jsonl` (les 23 justes). Une démonstration = l'énoncé, la
signature, les tests, le programme, et le chemin des choix : à chaque pas, la sorte du trou, l'option prise, son rang dans la liste
offerte et la taille de la liste. Exemple (MBPP 624, « convert the given string to upper case », 23ᵉ essai) :
`renvoi{valeur:appel}` 3 / 10 → `Call(func=Attribute(value=Name))` 6 / 10 → `string` 1 / 8 → `upper` 1 / 8 → `⟨fin⟩` 1 / 10, soit
`return string.upper()`. Les 23 justes ont 1 instruction (17) ou 2 (6), 5 choix en médiane (5 à 12) ; 98 de leurs 154 choix sont au rang
1. Le juge par différence en laisse passer deux douteux (MBPP 899 `if n is not None: return True`, MBPP 900
`string.startswith('5-2345861')` : la référence rend la même valeur sur toutes les entrées voisines). **C'est peu pour entraîner C4** :
les démonstrations par recherche ne couvrent que les corps d'une ou deux instructions ; les autres viendront des solutions de référence
rejouées choix par choix (la couverture de C2 donne ce chemin pour 80,6 % des tâches de train avec les seuls comptes du corpus).

### 3.5 Lecture

1. **L'ordre des tuteurs est ce qui rend la recherche possible.** Sans ordre, la même grammaire ne produit pas un programme complet en
   600 000 expansions, et tirée au hasard dans les mêmes listes elle ne trouve rien en 30 s par tâche ; avec l'ordre, 10 000 programmes en 16 s et 38 tâches justes sur 499 (7,6 %), dont 10 au premier lot de 10.
2. **Le solveur est très en dessous du plafond.** 437 tâches sont faites de choix offerts, 348 avec des choix tous dans les 100 premiers ;
   il en résout justement 35. Une solution compte ~17 choix : même à 10 options par liste, le nombre de programmes possibles est très au-delà
   de 10 000. C'est exactement la place du réseau (C4) : choisir dans la liste là où le compte ne départage pas.
3. **Les tests visibles ne suffisent pas à juger** : la moitié des programmes verts sous A (34 / 73) sont dégénérés ; sous B, 109 sur 122.
   Un solveur sans réseau prend le premier programme qui passe ; les constantes de la spécification sont dans la liste des littéraux, donc
   les programmes-constantes sont courts et probables. Pour C4, les démonstrations ne gardent que les programmes justes par différence, et
   la récompense doit venir d'assertions que le filtre n'a pas vues.

## 4. Ce qui n'est pas fait

- **Le solveur sur HumanEval et sur le jeu du corpus** : non lancé (temps de calcul ; la couverture, elle, est mesurée).
- **La comparaison sans ordre à budget égal sur les 499 tâches** : faite sur les 50 premières (meilleur d'abord sans ordre et tirage au
  hasard) ; le protocole B sur les 150 premières seulement.
- **Les gabarits ne sont pas rangés dans takalaya** : comptés par `ast` dans un `pickle` (`gabarits.pkl`, 15 Mo) ; la forme courte est
  identique à celle de C0 (vérifié), mais les gabarits entiers ne sont pas les formes de l'index D138 (P3-b `code_trous_formes.py` lit des
  formes de takalaya ; je ne l'ai pas branché : ses formes sont celles des trous, pas des instructions de premier niveau).
- **C1 n'a pas de lien « membre de module »** : `cmath.phase` existe dans `types.rkyv` mais la liste des attributs d'un module ne lit que
  les attributs comptés (cas 2 du §2.3).
- **Les types génériques** (`list[int]`) : le type d'élément vient des entrées des tests pour les paramètres, pas des annotations.
- **Le juge par différence** ne prouve rien : deux faux « justes » repérés à la lecture (MBPP 23, 899).
- **Le jeu du corpus** est petit (255) et presque tout côté train (248) : pas une mesure, un jeu d'entraînement.
- **Le tirage au hasard** est lent (≈ 2 programmes complets / s : la plupart des descentes meurent sur un trou sans option).

## 5. À takalaya

1. **Ranger les gabarits comme des formes comptées par place** : un composé `gabarit{place, racine}` et des liens comptés vers les formes,
   comme les successions de C0 — et une lecture « les k formes les plus comptées à cette place dont la racine est de tel type » (le tri et
   le filtre sur la racine sont en Python aujourd'hui).
2. **Un lien « membre de » pour les modules dans le calque des types** (`cmath.phase →membre_de→ module:cmath`).
3. **Le solveur passe environ un quart de son temps (profil sur MBPP 11, 3 000 programmes : `appliquer` 2,7 s sur 10,3 s) à fabriquer
   et recopier des états partiels** (dictionnaire des trous remplis, pile, portée) : une version de
   takalaya par état partiel (D149 : `open_version` 208 ns, rembobiner) remplacerait la copie, et la portée viendrait de
   `version_visible_names`.

## 6. Fichiers, commandes, commits

- Code : `poc/code_sachable/` — `bac.py` + `fils_bac.py` (exécution isolée), `taches.py` (tâches, protocoles A / B), `corpus_io.py`
  (jeu du corpus), `gabarits.py` (comptes par `ast`), `listes.py` (les tuteurs), `couverture.py` (C2), `solveur.py` (C3), `juge.py`.
- Commandes (depuis `poc/`) : `../.venv/bin/python jeux/telecharger.py mbpp humaneval` ; `./lancer.sh ../.venv/bin/python -m
  code_sachable.taches` (vérifie les références, 1 min) ; `… -m code_sachable.corpus_io` (107 s) ; `… -m code_sachable.gabarits
  --ouvriers 2` (92 s) ; `… -m code_sachable.couverture [--protocole B]` (1 min les 3 variantes × 4 jeux) ; `… -m code_sachable.solveur
  --jeu mbpp-full --cote test --ordre tuteurs|grammaire|hasard [--protocole B] [--limite N]` (16 s par tâche non résolue) ;
  `… --cote train --sans-la-tache` (démonstrations) ; `… -m code_sachable.juge <résultats>.jsonl [--demonstrations …]`.
- Données : `poc/data/jeux/mbpp/`, `poc/data/jeux/humaneval/` ; `poc/data/connaissance/c2c3/` — `taches-*.jsonl`, `gabarits*.pkl`,
  `couverture-*.jsonl`, `couverture[-B].bilan.json`, `sachable-*.json`, `solveur-*.jsonl` (+ `.bilan.json`, `.juge.json`),
  `demonstrations-mbpp-full-train[-justes].jsonl`.
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k "sachable or solveur or connaissance"` → 27 verts (7 C2, 3 C3, les autres
  de C0 / C1 / P2).
- Commits : 0c6cf60 (C2 pas 1 : jeux, bac, tâches), 5357b3d (C2 pas 2 : jeu du corpus, gabarits), b88cf45 (C2 pas 3 et C3 : listes,
  couverture, solveur), 8278a61 (rapport C2), 4cf65b1 (protocoles A / B), 37c529b (juge par différence, démonstrations sans la tâche),
  f197243 (rapport : protocoles), puis celui de ce rapport (C3, ordre au hasard).
