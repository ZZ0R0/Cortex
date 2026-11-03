# I4 de PLAN-RAISONNEMENT : la fabrique de tâches (3 novembre 2026)

Agent : I4 (Opus). Code neuf : `poc/code_sachable/fabrique.py` ; test : `poc/tests/test_raisonnement_fabrique.py` (7 tests). Données :
`poc/data/raisonnement/i4-fabrique/`. Aucun fichier existant de `poc/code_sachable/` n'a été modifié ; rien dans `takalaya/`,
`poc/pilote/`, `poc/reflexion/`, `CLAUDE.md`, `docs/PLAN-RAISONNEMENT.md`.

État : fait. Objectif du soir tenu : 11 476 tâches valides (3 056 du corpus, 8 420 variantes de MBPP train).

## 0. De quoi il s'agit

**Une tâche** (au sens de C2, `poc/code_sachable/taches.py`) : un énoncé en anglais, une signature (le nom de la fonction et ses
paramètres), des assertions qui la spécifient, et une **référence** (un programme juste) qui ne sert qu'à mesurer. Exemple réel, MBPP 17 :
énoncé « Write a function to find the perimeter of a square », signature `square_perimeter(a)`, assertions
`assert square_perimeter(10) == 40` (et deux autres), référence `return 4 * a`. Le solveur (`recherche.py`, `solveur.py`) lit l'énoncé, la
signature et les 3 assertions **visibles** ; il écrit un programme ; le programme est **vert** quand il passe les visibles ; il est
**juste** quand le juge le dit (voir plus bas).

**Le besoin** : la boucle d'auto-amélioration C6 (la recherche trouve des programmes justes, le réseau apprend à les imiter, la recherche
repart du réseau amélioré) consomme des tâches à juge. MBPP train n'en a que 374 (372 à référence verte). I4 en fabrique d'autres.

**Les deux juges** :
- **l'ancien juge** (`entrainer.juger_reponse`) : le programme passe les assertions cachées (pour MBPP : les « challenge » ; ici : les
  20 à 40 assertions cachées de la tâche) ET le juge par différence (`juge.py` : la référence et le programme comparés sur ~30 entrées
  voisines de celles des tests, un entier k → k − 1, k + 1, 2k…) ;
- **le juge strict** (C4c, `juge_strict.juger_strict`) : le programme rend la même valeur que la référence sur toutes les entrées de la
  **table de l'oracle** de la tâche (≥ 200 entrées tirées quand le domaine le permet : 250 tirées, gardées celles où la référence rend
  deux fois la même valeur). La fabrique écrit cette table pour chaque tâche (`oracle-*.jsonl.gz`, même format que C4c).

## 1. Ce que fait la fabrique

### 1.1 Source 1 : les fonctions du corpus

**Le corpus** : les bases de code de P2 (`poc/data/takalaya/code-*.rkyv`), côté **train** du partage de P3 seulement (le côté de chaque
fichier vient de `connaissance.successions.cotes_des_fichiers` : les fichiers p3-dev, p3-test, cpft-dev, cpft-test et « exclu » sont
sautés — 3 497 fichiers). Bases lues : `stdlib`, `tiers-1` à `tiers-4` (paquets de `poc/data/corpus/paquets/` et du `.venv`) et le côté
train de `commitpackft` (la consigne exclut le dev / test de CommitPackFT, pas son train ; ses tâches sont comptées à part). Jamais
`cortex`.

**Les candidates** (par l'arbre `ast`, sans rien exécuter) :
- une fonction de premier niveau, ou une méthode d'une classe de premier niveau **qui ne lit pas son objet** (`@staticmethod`, ou premier
  paramètre `self` / `cls` jamais lu : il est retiré) ; décorateurs permis seulement `staticmethod`, `lru_cache`, `cache` (retirés) ;
- courte : corps de 15 lignes au plus hors docstring et commentaires (`corpus_io.lignes_du_corps`), sans `yield`, `global`, `nonlocal`,
  `with`, sans fonction ni classe imbriquée, au moins un paramètre positionnel ;
- **non triviale** : elle rend quelque chose, et pas seulement une constante (`return "1.0"`), un nom (`return x`), un attribut
  (`return obj.name`) ou ses arguments emballés (`return (a,)`, règle ajoutée après le premier passage, appliquée au nettoyage) ;
- **pure par l'arbre** : chaque nom lu est un paramètre, une variable locale, un natif permis (pas `open`, `print`, `eval`, `exec`, `id`,
  `hash`, `globals`, `setattr`…), une constante du module (un littéral, ou une expression qui n'appelle que des natifs et des modules purs :
  `_RE = re.compile(r"\s+")`), une autre fonction du module elle-même pure (de proche en proche), ou un module pur (`math`, `re`,
  `string`, `itertools`, `functools`, `collections`, `json`, `struct`, `hashlib`, `unicodedata`, `os.path` pour ses fonctions de texte… ;
  pas `os`, `time`, `random`, `sys`, `socket`) ; aucun attribut qui lit l'horloge, le hasard ou le système (`now`, `time`, `random`,
  `getenv`, `listdir`, `exists`, `abspath`…) ; aucune constante du module modifiée (`CACHE[x] = …`, `L.append(…)`).

La référence d'une tâche = la fonction (annotations retirées : elles nomment souvent des classes du projet) ; le **préambule** (`setup`) =
les imports lus, les constantes lues et les fonctions du module appelées, dans l'ordre du fichier. Le tout s'exécute seul dans le bac.
Les candidates de même texte (la même fonction copiée dans deux projets) sont dédoublonnées.

**Les entrées de départ** (3 appels qui marchent) :
1. les exemples de la docstring (`>>> f(3)`), quand ils s'exécutent (53 fonctions) ;
2. sinon des **essais** : pour chaque paramètre obligatoire (4 au plus), une liste de sortes de la plus probable à la moins probable —
   l'annotation (`n: int` → entier ; `items: list[str]` → liste de chaînes ; `Optional[float]` → flottant), la valeur par défaut
   (`sep=","` → chaîne), le nom (`n`, `count`, `width`, `*_size` → entier ; `text`, `name`, `path`, `*_name` → chaîne ; `items`,
   `values`, `seq` → liste ; `d`, `mapping`, `headers` → dictionnaire ; `is_*`, `strict` → booléen ; un pluriel → liste de chaînes),
   puis les 13 sortes connues (entier, chaîne, liste d'entiers, flottant, liste de chaînes, booléen, dictionnaire chaîne → entier, n-uplet
   d'entiers, liste de flottants, octets, matrice d'entiers, ensemble d'entiers, None). Les 16 combinaisons de plus petit rang total sont
   essayées, 3 valeurs chacune (petits entiers, chaînes ordinaires comme `"hello world"`, `"foo_bar"`, `"a,b,c"`, `"path/to/file.txt"`…),
   dans le bac ; la première combinaison qui rend une valeur littérale sur ses 3 appels, et pas trois fois la même, donne les appels de
   départ.
3. Un **rattrapage** (second passage, sur les fonctions écartées au premier pour une raison qui tient aux entrées) : 64 combinaisons, 4
   valeurs chacune, 6 sortes de plus (nombre écrit en chaîne, liste de paires, dictionnaire chaîne → chaîne, phrase, liste de nombres en
   chaînes, n-uplet de chaînes), et la combinaison gardée est celle dont les sorties sont les plus variées.

**Les 250 entrées** : à partir des appels de départ, `juge_strict.entrees_generees` (le générateur du juge strict de C4c) lit le schéma de
chaque argument et tire 250 appels, moitié proches (même domaine), moitié larges, par mutation d'un appel de départ ou par tirage du
schéma ; graine = l'identifiant de la tâche.

**L'oracle** : la référence est exécutée sur les 250 appels, puis une seconde fois dans l'ordre inverse ; un appel est gardé quand elle y
rend deux fois la même valeur littérale (relue par `ast.literal_eval`) ; une seule différence entre les deux exécutions → la fonction est
**non déterministe** et écartée (c'est la vérification de la pureté par l'exécution). Une exception ou un délai (0,5 s) = hors du domaine.

**La tâche** est gardée quand :
- au moins 23 entrées sont dans le domaine (3 visibles + 20 cachées) ;
- ses sorties varient : au moins 3 valeurs distinctes et la plus fréquente sur au plus 85 % des entrées ; pour un prédicat (sorties
  booléennes), au plus 95 % et au moins 3 entrées de la sortie rare (règle ajoutée pour le dernier passage du corpus, `corpus-predicats`,
  et les passages `mbpp-variantes-c` et `-v20` ; avant : 85 % pour tous) ;
- la sortie n'est pas égale à un argument sur plus de 90 % des entrées (sinon : « rend un argument presque toujours ») ;
- elle a 3 assertions visibles courtes (appel et sortie de 160 caractères au plus), de sorties distinctes quand c'est possible (un
  prédicat en montre deux : correctif ajouté après le premier passage, qui écartait tous les prédicats ici ; refait par
  `corpus-reprise` et `mbpp-variantes-b`), prises d'abord parmi les appels de départ et les proches ;
- et 20 à 40 assertions cachées (600 caractères au plus ; pour un prédicat, jusqu'à 5 de la sortie rare d'abord, dans les mêmes passages
  que la règle des 95 %) ;
- et la référence passe ses propres assertions dans le bac (contrôle final).

L'**énoncé** = la première phrase de la docstring (`enonce.premiere_phrase`), ou, sans docstring, le nom de la fonction en mots (`_cmp` →
« cmp », `camel_to_snake` → « camel to snake »), marqué `enonce_source = "nom"`.

### 1.2 Source 2 : les variantes de MBPP train

Pour chaque tâche de MBPP **train** (372 à référence verte ; jamais validation, test ni prompt) : 250 entrées tirées des appels de ses
tests (`entrees_generees`), l'oracle de la référence, puis jusqu'à 26 **variantes** : chacune a 3 assertions visibles **neuves** (jamais
un appel écrit dans MBPP ; jamais un appel déjà montré par une autre variante de la même tâche), de sorties distinctes quand c'est
possible, prises parmi les entrées proches d'abord, et 20 à 40 cachées. L'énoncé est celui de MBPP. L'identifiant :
`i4/mbpp-variante/<numéro MBPP>/v<k>`.

### 1.3 La difficulté

**La profondeur** d'une tâche = le nombre de **choix** de sa référence dans les listes des tuteurs (la méthode de C2, `couverture.Mesureur`,
avec le tuteur de l'énoncé, celui du solveur) : une instruction, un gabarit d'expression (ou un étage puis un gabarit par trou), une
feuille (nom, attribut, littéral, mot-clé), une fin de bloc. Exemple : `def _ul(txt): return '<ul>' + txt + '</ul>'` (nltk) a peu de choix
(une instruction `return`, un gabarit `⟨…⟩ + ⟨…⟩ + ⟨…⟩`, trois feuilles) ; `quick_sort` (10 lignes, trois compréhensions) en a plus de 40.
Tranches : ≤ 5, 6–10, 11–20, 21–40, > 40 choix. On note aussi **exprimable à N = 20** : tous les choix de la référence sont parmi les 20
premières options de leur liste (C2).

**La part résolue** : sur un échantillon (au plus 300 tâches par source et par tranche, graine 20261103), le solveur de l'énoncé de C4b
(`enonce.solveur_enonce`, le mode `recherche.py --mode solveur --tuteur enonce`, sans réseau) à **100 programmes**, filtré par les 3
assertions visibles ; un vert est jugé par l'ancien juge et par le juge strict (table de l'oracle de la tâche).

## 2. Les chiffres

### 2.1 Combien de tâches

**11 476 tâches valides** (objectif du soir : 10 000) : **3 056 du corpus** (3 056 fonctions distinctes) et **8 420 variantes de MBPP
train** (334 tâches de MBPP distinctes ; 25,2 variantes par tâche en moyenne). Sans CommitPackFT train : 2 497 du corpus, 10 917 en tout.
Chaque tâche a 3 assertions visibles et 21 à 40 cachées (médiane 40) ; sa table d'oracle a 24 à 318 entrées (médiane 263) ; 10 156 tâches
(88,5 %) ont au moins 200 entrées d'oracle.

Contrôle sur les 9 830 tâches écrites avant le dernier passage (puis 400 tirées au hasard rejouées dans un bac neuf) : 0 assertion visible
aussi cachée, 0 tâche à moins de 20 cachées, 0 variante qui montre un appel écrit dans MBPP, 0 appel visible montré par deux variantes de
la même tâche ; la référence passe toutes ses assertions 400 fois sur 400.

**Le corpus, de la fonction à la tâche.** L'arbre a vu 203 705 fonctions et méthodes dans les fichiers côté train ; il en écarte la
plupart avant toute exécution : méthodes qui lisent leur objet 87 069, méthodes décorées 27 833, fonctions longues, générateurs ou
imbriquées 20 198 (+ 8 180 méthodes), ne rendent rien 12 792, importent un module impur 11 812, décorées 11 446, lisent un nom libre
4 973 (classe ou import relatif du projet), autres impuretés ~7 000, triviales 1 610. Restent **9 863 candidates, 9 448 de texte
distinct**. L'exécution en garde **3 346** en quatre passages (premier 2 844 ; rattrapage 289 ; prédicats à 3 visibles 135 ; prédicats
jusqu'à 95 % 78), puis le nettoyage retire 290 triviales (`return (a,)`, des fonctions « dispatcher » de numpy) : **3 056**.
Raisons d'écart restantes, sur les 9 448 : aucune combinaison de sortes ne s'exécute 3 094 (la fonction attend un objet : `repo.head.ref`,
`cargs[-1]._obj`, un itérateur), sorties presque constantes 1 500, rend un argument presque toujours 850, moins de 23 entrées dans le
domaine 259, rend une valeur non littérale 217, plus de 4 paramètres obligatoires 138, le module ne s'exécute pas 25, **non déterministe
2**. Par base : stdlib 350, tiers-1 586, tiers-2 648, tiers-3 590, tiers-4 323, CommitPackFT train 559. Énoncé tiré de la docstring
1 294, du nom 1 762. Entrées de départ : essais 2 507, rattrapage 493, doctest 56.

**Les variantes de MBPP train** : 334 des 372 tâches donnent au moins une variante ; les 38 autres n'ont pas assez de sorties variées sur
les entrées tirées (prédicats où une sortie fait plus de 95 % : `is_woodall` sur des entiers tirés) ou d'entrées neuves.

### 2.2 Par tranche de profondeur

La profondeur médiane est de 18 choix pour le corpus, 23 pour les variantes de MBPP. « Exprimable à N = 20 » = tous les choix de la
référence sont dans les 20 premières options de leur liste ; « à N = ∞ » = quelque part dans la liste.

| source | tranche (choix) | tâches | exprimables N = 20 | exprimables N = ∞ |
|---|---|---|---|---|
| corpus | ≤ 5 | 256 | 128 (50,0 %) | 197 (77,0 %) |
| corpus | 6–10 | 696 | 271 (38,9 %) | 515 (74,0 %) |
| corpus | 11–20 | 731 | 143 (19,6 %) | 442 (60,5 %) |
| corpus | 21–40 | 745 | 82 (11,0 %) | 381 (51,1 %) |
| corpus | > 40 | 628 | 17 (2,7 %) | 250 (39,8 %) |
| variantes MBPP | ≤ 5 | 52 | 52 (100 %) | 52 (100 %) |
| variantes MBPP | 6–10 | 719 | 468 (65,1 %) | 572 (79,6 %) |
| variantes MBPP | 11–20 | 2 853 | 2 053 (72,0 %) | 2 801 (98,2 %) |
| variantes MBPP | 21–40 | 2 741 | 1 913 (69,8 %) | 2 420 (88,3 %) |
| variantes MBPP | > 40 | 2 055 | 1 217 (59,2 %) | 1 847 (89,9 %) |

Les variantes de MBPP sont bien plus exprimables que le corpus parce que les tuteurs (variante `corpus+demande+mbpp-train` de C2)
comptent les références de MBPP train : ces tâches sont « vues » par les listes. Le corpus ne l'est pas.

### 2.3 La part résolue par le solveur à 100 programmes

Échantillon : 300 tâches tirées par source et par tranche (toutes quand il y en a moins : 256 et 52), 2 708 tâches. Solveur de
l'énoncé, 100 programmes, 60 s au plus par tâche ; 0,41 s par tâche en médiane ; 1 597 s de calcul (2 ouvriers, 14 min). « Vertes » = un
programme passe les 3 visibles ; « justes (strict) » = juste au juge strict ; entre parenthèses, l'ancien juge.

| tranche (choix) | corpus : tâches | vertes | justes strict (ancien) | variantes MBPP : tâches | vertes | justes strict (ancien) | les deux : justes strict |
|---|---|---|---|---|---|---|---|
| ≤ 5 | 256 | 82 | 72 = 28,1 % (70) | 52 | 26 | 26 = 50,0 % (26) | 98 / 308 = 31,8 % |
| 6–10 | 300 | 37 | 30 = 10,0 % (29) | 300 | 50 | 32 = 10,7 % (32) | 62 / 600 = 10,3 % |
| 11–20 | 300 | 48 | 36 = 12,0 % (36) | 300 | 29 | 25 = 8,3 % (25) | 61 / 600 = 10,2 % |
| 21–40 | 300 | 36 | 24 = 8,0 % (26) | 300 | 25 | 10 = 3,3 % (10) | 34 / 600 = 5,7 % |
| > 40 | 300 | 28 | 11 = 3,7 % (13) | 300 | 33 | 9 = 3,0 % (9) | 20 / 600 = 3,3 % |
| toutes | 1 456 | 231 | 173 = 11,9 % (174) | 1 252 | 163 | 102 = 8,1 % (102) | 275 / 2 708 = 10,2 % |

Ce que montrent ces chiffres :
1. **La profondeur classe bien la difficulté** : 31,8 % de justes à ≤ 5 choix, 10 % de 6 à 20, 5,7 % de 21 à 40, 3,3 % au-delà, sur les
   deux sources. Pour C6 (« du plus facile au plus dur »), la tranche ≤ 5 est le point de départ : 308 tâches dont un tiers est déjà
   résolu sans réseau.
2. **Les 102 variantes de MBPP justes viennent de 17 tâches de MBPP seulement** (sur 311 tirées) : le solveur résout toujours les mêmes
   tâches faciles (`tuple_to_set`, `count_list` …) sous des tests différents. Les variantes multiplient les exemples d'une tâche, pas les
   tâches. Les 173 justes du corpus sont 173 fonctions distinctes.
3. **Le juge strict et l'ancien juge s'accordent presque partout ici** (275 contre 276) : les assertions cachées (40) font déjà le gros du
   travail. Il y a 4 « justes » de l'ancien juge que le strict refuse (`like_num` de spaCy pour le suédois et le thaï : `text.isdigit()`
   rend False sur `'1.3'` alors que la référence retire les points d'abord) et 3 dans l'autre sens (le juge par différence compare des
   entrées hors du domaine de la référence, que le strict retire).
4. **Le solveur rend des verts dégénérés** : 394 vertes, 275 justes ; 110 vertes échouent aux cachées (les 3 visibles ne suffisent pas,
   comme en C4c).

### 2.4 Temps et mémoire

Collecte des candidates (lecture des 6 bases, `ast`) 105 s, un processus. Premier passage 639 s à 2 ouvriers (9 448 fonctions, 135 ms
par fonction en moyenne ; 22 ms en moyenne sur un échantillon de 200 fonctions de stdlib et tiers-1 mesuré à part, 4,4 s) ; rattrapage 531 s, reprise 11 s, prédicats 111 s, un ouvrier ; variantes
1 022 + 292 + 82 + 912 s, un processus ; profondeur 968 s, un processus ; solveur 14 min à 2 ouvriers. Pic de mémoire : 26 Mo pour un
ouvrier de la fabrique, 24 Mo pour un fils du bac, 279 Mo pour un ouvrier du solveur (tuteurs compris) ; borne `RLIMIT_DATA` 6 Go
jamais approchée. Disque : 38 Mo (17 morceaux de tâches, 17 tables d'oracle, écartées, bilans). Pour 11 476 tâches, un peu plus d'une
heure de calcul à un ou deux processus.

## 3. Trois cas réels

### 3.1 Une tâche du corpus (gardée)

`torch/_meta_registrations.py::round_up` (base tiers-2, côté train). La fonction du paquet :

```python
def round_up(x, y):
    """Rounds up x to nearest multiple of y"""
    return (x + y - 1) // y * y
```

Elle passe l'arbre (elle ne lit que ses paramètres). Pas de doctest : les sortes viennent des noms, `x` et `y` → entier ou flottant ; la
première combinaison (entier, entier) rend 3 valeurs distinctes sur ses 3 essais. 250 entrées tirées autour de ces essais ; la référence
rend la même valeur deux fois sur 272 entrées gardées (celles où `y = 0` lèvent `ZeroDivisionError` et sortent du domaine). La tâche :
- énoncé (docstring) : « Rounds up x to nearest multiple of y » ;
- signature `round_up(x, y)` ;
- visibles : `assert round_up(1000, 4) == 1000`, `assert round_up(7, 2) == 8`, `assert round_up(7, 10) == 10` ;
- 40 cachées, dont `assert round_up(21, 6) == 24`, `assert round_up(7, 9) == 9`, `assert round_up(18, -20) == 0` ;
- table de l'oracle : 272 entrées (pour le juge strict) ; profondeur 8 choix (tranche 6–10), pas exprimable à N = 20.

### 3.2 Une fonction écartée, et pourquoi

`stdlib/threading.py::_newname` :

```python
from itertools import count as _count
_counter = _count(1).__next__
def _newname(name_template):
    return name_template % _counter()
```

L'arbre la laisse passer : `_counter` est une constante du module dont l'expression n'appelle que `itertools`, un module pur. C'est
l'exécution qui l'écarte : trois appels identiques `_newname('Thread-%d')` dans une même exécution rendent `'Thread-1'`, `'Thread-2'`,
`'Thread-3'` (le compteur est un état caché) ; la seconde exécution, dans l'ordre inverse, rend d'autres valeurs aux mêmes appels →
« non déterministe ». Une seule autre fonction sur 9 448 a été écartée ainsi (`create_html_diff` de CommitPackFT : `difflib.HtmlDiff`
numérote ses ancres avec un compteur de classe). La raison d'écart la plus fréquente reste « aucune combinaison de sortes ne s'exécute »
(3 094) : `_current_reflog_ref(repo)` de GitPython lit `repo.head.ref`, aucune valeur littérale n'a d'attribut `head`.

### 3.3 Un défaut de la fabrique : un domaine trop étroit (audit de 30 tâches résolues)

`kombu/utils/time.py::maybe_s_to_ms` : « Convert seconds to milliseconds, but return None for None », référence
`return int(float(v) * 1000.0) if v is not None else v`. Les essais ont trouvé des entiers (`v` → entier), les 250 entrées tirées sont
donc toutes entières ; le solveur rend `return v * 1000` au 81ᵉ programme, et ce programme est **juste au juge strict** : sur des
entiers il rend la même chose que la référence. Sur `0.5` ou `None` il serait faux (500.0 au lieu de 500 ; exception au lieu de None).

Sur 30 tâches du corpus résolues tirées au hasard et lues : 23 programmes font ce que dit la référence sur ses entrées naturelles
(`radd`, `cubic`, `' '.join(command)`, `seq.reverse(); return seq`…) ; **7 sont acceptés parce que le domaine tiré est plus étroit que
la fonction** : `split_identifier` (aucune chaîne tirée ne contient `"."` → `return ('', identifier)`), `_quote_ddl_expr` (sorte
trouvée : entier, la branche des chaînes n'est jamais exercée → `str(element)`), `_plain_int` (`int(value)` : aucune entrée avec `+` ou
`_`), `_make_float` (`float(string)` : aucune virgule), `safe_quote` (`quote(s)` : aucun `/`), `like_num` (aucune fraction),
`_heapreplace_max` (la tâche ne juge que la valeur rendue, pas le tas modifié → `return heap[0]`). Ces tâches restent **cohérentes**
(le juge est la table, et la table est juste), mais leur énoncé décrit plus que ce que les tests imposent : un apprenant de C6 y apprend
le comportement du domaine, pas celui de l'énoncé.

## 4. Lecture

1. **L'objectif du soir est tenu : 11 476 tâches valides**, toutes avec 3 visibles, 21 à 40 cachées et une table d'oracle (≥ 200
   entrées pour 88,5 %). Mais il est tenu par les variantes : **3 056 fonctions distinctes du corpus, 334 tâches distinctes de MBPP**.
   Les variantes changent les tests, pas le programme à écrire ; le solveur résout 102 variantes qui viennent de 17 tâches de MBPP.
2. **Le rendement du corpus est faible et a une cause claire** : 203 705 fonctions et méthodes → 9 448 candidates pures et courtes → 3 056
   tâches. Le premier filtre est l'objet : 87 069 méthodes lisent `self`, et un tiers des candidates restantes attend un objet que le
   tirage de littéraux ne sait pas construire.
3. **La profondeur sépare bien la difficulté** : de 31,8 % de justes à ≤ 5 choix à 3,3 % au-delà de 40, sur les deux sources. À
   profondeur égale, le corpus est plus dur que les variantes à ≤ 5 choix (28 % contre 50 % de justes) et plus facile au-delà de 10
   (12 % contre 8 % à 11–20, 8 % contre 3 % à 21–40 : le domaine étroit du §3.3 y aide le solveur) ; il est beaucoup moins
   « exprimable » (21 % contre 68 % à N = 20) : les listes des tuteurs sont faites avec MBPP train.
4. **La sorte trouvée par essai n'est pas toujours la sorte voulue** : `quick_sort('123')` (une chaîne pour une liste),
   `make_quoted_pairs(-3)` (un entier pour une chaîne). La tâche reste vraie, mais elle est étroite (§3.3 : 7 / 30 résolues acceptées par
   un domaine trop étroit). Le levier : lire les sortes dans les appels réels de la fonction dans son paquet et dans ses tests (C2 l'a fait
   pour 255 fonctions, `corpus_io.py`), et tirer plusieurs combinaisons de sortes par fonction (une union de schémas).

## 5. Non fait

- **Les mutations** (PLAN-RAISONNEMENT I4 les cite) : changer un opérateur ou une constante d'une référence donne une autre fonction, mais
  son énoncé ne la décrit plus ; non fait.
- Les appels réels de la fonction dans les fichiers de test de son paquet comme entrées de départ (C2 `corpus_io.py` le fait pour 255
  fonctions) : les essais par sorte les remplacent ici ; c'est le premier levier contre le domaine étroit (§3.3).
- Le dédoublonnage par comportement : la même fonction à deux versions d'un dépôt de CommitPackFT (`kalekundert__kbkdna` et
  `kalekundert__kbkdna@2`, `dna.py::reverse`) donne deux tâches ; le dédoublonnage est fait sur le texte seul.
- Les effets de bord ne sont pas jugés (une fonction qui modifie son argument et rend autre chose : seule la valeur rendue compte).
- Le solveur sur toutes les tâches (2 708 tirées sur 11 476) ; le solveur avec réseau (λ > 0) et les budgets 1 000 / 10 000.
- HumanEval en contrôle : sans objet ici (aucune tâche de HumanEval n'entre dans la fabrique, aucune de MBPP test non plus).

## 6. À takalaya

Rien n'a été écrit dans `takalaya/`. Besoins notés :
- un index des fonctions **pures** par base (le verdict de l'arbre et de l'exécution comme fait sur le nœud de la fonction), pour ne pas
  refaire la collecte ;
- les **appels réels** d'une fonction dans sa base (les sites d'appel et les valeurs littérales qui y sont passées), lus par
  `nodes_with_name` / `neighbors` : ce sont les meilleures entrées de départ, et la sorte de chaque paramètre ;
- ranger les tâches fabriquées et leurs tables comme faits (tâche → fonction de la base, entrée → sortie), pour que la recherche
  d'exemples (pratique 9 du plan) les retrouve.

## 7. Fichiers, commandes, commits

- Code : `poc/code_sachable/fabrique.py` (neuf). Test : `poc/tests/test_raisonnement_fabrique.py` (7 tests : pureté acceptée et refusée,
  triviales, méthodes sans objet, sortes et combinaisons, construction d'une tâche et prédicats, une fonction de bout en bout dans le bac
  avec une non déterministe écartée).
- Données (`poc/data/raisonnement/i4-fabrique/`) : `taches-<passage>-<morceau>.jsonl.gz` (17 morceaux, 11 476 tâches ; passages
  `corpus-r0`, `corpus-r1`, `corpus-rattrapage-r0`, `corpus-reprise-r0`, `corpus-predicats-r0`, `mbpp-variantes`, `mbpp-variantes-b`,
  `mbpp-variantes-c`, `mbpp-variantes-v20`), `oracle-<même nom>.jsonl.gz` (une table par tâche, format de C4c), `ecartees-*.jsonl.gz`
  (id, raison), `candidates-corpus.jsonl.gz` (9 448 candidates), `bilan*.json`, `solveur-b100.jsonl` (2 708 résultats) ; `abandonnes/` :
  deux passages interrompus (un défaut du choix des cachées des prédicats, corrigé puis refait), gardés à part, non lus.
- Lecture : `fabrique.lire_taches(source)` (générateur ; `source` = « corpus » ou « mbpp-variantes ») et `fabrique.lire_oracles(ids)` ;
  champs d'une tâche de C2 plus `source`, `enonce_source`, `profondeur`, `pas`, `exprimable_20`, `exprimable`, `tranche`,
  `entrees_oracle`, `origine` (variantes). Le solveur : `solveur_enonce(T, "tuteurs", 100, 60).resoudre(t, bac, t["tests"])` ; le juge
  strict : `juge_strict.juger_strict(t, programme, bac, lire_oracles({t["id"]})[t["id"]])`.
- Commandes (depuis `poc/`, par `./lancer.sh ../.venv/bin/python -m code_sachable.fabrique …`) : `corpus --ouvriers 2`, `corpus
  --ouvriers 1 --rattrapage`, `corpus --ouvriers 1 --reprise` (deux fois : 3 visibles, puis prédicats à 95 %), `variantes --par-tache 20`,
  `variantes --par-tache 20 --sans-variante` (deux fois), `variantes --par-tache 26 --debut 20`, `profondeur`, `solveur --par-tranche 300
  --ouvriers 2`, `bilan`.
