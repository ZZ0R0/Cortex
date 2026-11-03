# I4 de PLAN-RAISONNEMENT : la fabrique de tâches (3 novembre 2026)

Agent : I4 (Opus). Code neuf : `poc/code_sachable/fabrique.py` ; test : `poc/tests/test_raisonnement_fabrique.py` (7 tests). Données :
`poc/data/raisonnement/i4-fabrique/`. Aucun fichier existant de `poc/code_sachable/` n'a été modifié ; rien dans `takalaya/`,
`poc/pilote/`, `poc/reflexion/`, `CLAUDE.md`, `docs/PLAN-RAISONNEMENT.md`.

État : EN COURS (chiffres complétés au fil de l'eau).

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
  booléennes), au plus 95 % et au moins 3 entrées de la sortie rare (règle du troisième passage) ;
- la sortie n'est pas égale à un argument sur plus de 90 % des entrées (sinon : « rend un argument presque toujours ») ;
- elle a 3 assertions visibles courtes (appel et sortie de 160 caractères au plus), de sorties distinctes quand c'est possible (un
  prédicat en montre deux), prises d'abord parmi les appels de départ et les proches ;
- et 20 à 40 assertions cachées (600 caractères au plus ; pour un prédicat, jusqu'à 5 de la sortie rare d'abord) ;
- et la référence passe ses propres assertions dans le bac (contrôle final).

L'**énoncé** = la première phrase de la docstring (`enonce.premiere_phrase`), ou, sans docstring, le nom de la fonction en mots (`_cmp` →
« cmp », `camel_to_snake` → « camel to snake »), marqué `enonce_source = "nom"`.

### 1.2 Source 2 : les variantes de MBPP train

Pour chaque tâche de MBPP **train** (372 à référence verte ; jamais validation, test ni prompt) : 250 entrées tirées des appels de ses
tests (`entrees_generees`), l'oracle de la référence, puis jusqu'à 26 **variantes** : chacune a 3 assertions visibles **neuves** (jamais
un appel écrit dans MBPP ; jamais un appel déjà montré par une autre variante de la même tâche), de sorties distinctes quand c'est
possible, prises parmi les entrées proches d'abord, et 20 à 40 cachées. L'énoncé est celui de MBPP. L'identifiant :
`i4/mbpp-variante/<numéro MBPP>/v<k>`.
