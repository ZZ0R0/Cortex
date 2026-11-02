# C0 et C1 de PLAN-CODE-CONTRAINTES : le calque des successions et le calque des types (2 novembre 2026, soir)

Agent : C0 puis C1 de `docs/PLAN-CODE-CONTRAINTES.md` (Opus). Code : `poc/connaissance/arbres.py`, `successions.py` (C0), `typage.py` (C1) ;
tests `poc/tests/test_connaissance_successions.py` (4), `test_connaissance_types.py` (3). Données : `poc/data/connaissance/successions/`,
`poc/data/connaissance/types/`, `poc/data/connaissance/typeshed/` (copie). Rien dans `takalaya/`, les bases `code-*.rkyv`, `poc/code_python/`
n'a été modifié ; deux bases takalaya NEUVES ont été écrites (`successions.rkyv`, `types.rkyv`).

## 0. De quoi il s'agit, sur un cas

**Le problème.** Écrire du code, pour le pilote, c'est choisir à chaque pas l'élément suivant dans une liste que takalaya lui donne. La
grammaire (les 1 550 règles-nœuds du schéma Python) dit ce qui est PERMIS : après `def` un nom, dans un corps une instruction. Elle ne dit
pas ce qui est PROBABLE. Ce chantier ajoute deux listes ordonnées :

- **une succession** (C0) est un couple « ce qui précède → ce qui suit » compté dans du vrai code. Cas réel (CommitPackFT dev,
  `BruceSherwood__vpython-jupyter/vpython/gs_version.py`, ligne 23) :

  ```python
  result = re.search('var glowscript=\{version:"(.+?)"\}', contents)
  if result:
      gs_version = result.group(1)
  ```

  Le **producteur** de la variable `result` est l'appel `re.search`. Le premier attribut lu sur `result` est `.group`. Dans le corpus
  d'entraînement, après une variable produite par `re.search`, le premier attribut lu est `.group` 115 fois, `.start` 18, `.groups` 15,
  `.end` 3, `.groupdict` 3. La liste offerte est donc `[.group, .start, .groups, .end, .groupdict, …]` et le vrai suivant est premier.

- **un type** (C1) est la classe d'une valeur, lue dans les fichiers de signatures de Python (typeshed) : `re.search` rend
  `re.Match[str] | None`, et une `re.Match` a 14 attributs publics (`end`, `endpos`, `expand`, `group`, `groupdict`, `groups`,
  `lastgroup`, `lastindex`, `pos`, `re`, `regs`, `span`, `start`, `string`). Le type dit ce qui est permis même sans exemple : `.append`
  n'en fait pas partie.

**Les trois sortes de successions** (définies dans `successions.py`) :

- (a) **méthode après méthode** : dans `s.strip().lower()`, `lower` suit `strip`. Contexte d'ordre 2 = (ce qui précède `strip` : l'objet `s`
  ou la méthode d'avant ; `strip`), ordre 1 = `strip`, ordre 0 = rien (toutes les chaînes du corpus).
- (b) **usage après producteur** : `m = re.match(...)` puis le premier usage lu de `m` dans la même portée — `.group` si c'est `m.group`,
  sinon la place de l'usage : `⟨si.condition⟩` pour `if m:`, `⟨appel.argument⟩` pour `f(m)`. (b.) est la même succession réduite au
  premier usage PAR ATTRIBUT (on saute `if m:` et on prend `m.group`) : c'est elle que le type peut juger. Contexte d'ordre 2 = le producteur
  écrit en entier (`re.match`, `self.session.get`), ordre 1 = son dernier nom (`match`), ordre 0 = rien.
- (c) **instruction après instruction** dans un corps. L'élément est la **forme courte** de l'instruction : son type et le type de chacun de
  ses enfants directs hors blocs, par exemple `x = f(y)` → `affectation{cible:nom,valeur:appel}`, `if not r:` → `si{condition:opération_unaire}`,
  `return {...}` → `renvoi{valeur:dictionnaire}` ; `⟨fin⟩` ferme le corps. La **place** est le type du parent et le rôle du bloc
  (`fonction.corps`, `classe.corps`, `si.sinon`). Contexte d'ordre 2 = (forme d'avant-avant, forme d'avant, place), ordre 1 = (forme
  d'avant, place), ordre 0 = la place.

**Le repli** (comme un modèle n-gramme) : la liste prend d'abord les éléments attestés au contexte d'ordre 2, par compte décroissant, puis
ceux de l'ordre 1 qui n'y sont pas, puis ceux de l'ordre 0. Un contexte jamais vu ne rend rien à son ordre et passe la main au suivant.

**La mesure** (l'équivalent de la couverture de 2Wiki) : sur du code qui n'a pas servi au compte, pour chaque élément suivant réel, son rang
dans la liste ; **top-k** = part des cas où il est dans les k premiers. Un top-5 de 80 % veut dire : 4 fois sur 5, le réseau n'a besoin de
regarder que 5 candidats.

**Le code tenu à part** (jamais compté) : CommitPackFT dev (647 fichiers) et test (1 739) — les fichiers d'avant des commits du partage du
témoin, moins ceux dont le texte est identique à un fichier compté ; les 290 fichiers de Cortex (`poc/`) ; le 1 % de dev et le 1 % de test
de P3 (bibliothèque standard, paquets tiers, CommitPackFT train : même distribution que le compte).

## 1. Chiffres bruts

### 1.1 C0, le calque des successions

- **Corpus compté** (côté train seulement) : 46 582 fichiers — bibliothèque standard 534, tiers-1 2 859, tiers-2 3 949, tiers-3 4 773,
  tiers-4 1 998, CommitPackFT train 32 469. Exclus du compte : les 96 talons (corps vides), CommitPackFT dev (676) et test (1 780), les
  fichiers de train qui sont une autre version d'un fichier de dev ou de test, Cortex (290), et le dev / test de P3 (1 097 fichiers : ainsi
  les trous de dev / test de P3 restent propres si P3-b lit ces successions).
- **Lecture** : les 22 M d'ids des 7 bases relus par `node_lines` (D150) en **28 s** (4 ouvriers ; tiers-3, 5,4 M d'ids : 12 s de lecture,
  23 s en tout). Rien n'est réanalysé pour C0. **Contrôle** : sur les 534 fichiers de train de la stdlib, `ast` compte 383 chaînes (a) et
  169 197 instructions + fins de corps (c) ; la lecture takalaya donne **exactement** 383 et 169 197.
- **Événements comptés** : 3 636 263 — (a) 17 838, (b) 219 147, (b.) 68 768, (c) 3 330 510.
- **Calque** `poc/data/connaissance/successions/successions.rkyv` : **200 511 contextes, 509 925 liens comptés, 98 292 notions, 88,4 Mo**,
  écrit en 2,4 s ; deux écritures donnent les mêmes octets (sha256 `2b7001baa2cde380`). Par sorte et ordre : (b) ordre 2 67 128 contextes,
  (c) ordre 2 44 541, (b) ordre 1 37 346, (b.) ordre 2 25 120, (b.) ordre 1 14 437, (a) ordre 2 6 058, (c) ordre 1 3 402, (a) ordre 1
  2 461, (c) ordre 0 15 places. À côté : 70 Mo de comptes et d'événements en `pickle` (`comptes-<base>.pkl`, `evenements-<base>.pkl`) ;
  dossier entier 152 Mo.
- **Tenu à part** (événements) : CommitPackFT dev 13 618, test 36 092 (561 et 757 retirés : texte identique à un fichier compté),
  Cortex 87 246, P3 dev + test 82 842. Mesure en 66 s.

**La couverture top-k, avec repli 2 → 1 → 0.** Lecture de la première ligne : sur CommitPackFT test, pour 32 968 instructions, la forme
courte de l'instruction réelle est la première de la liste dans 41,8 % des cas, dans les 5 premières dans 78,4 %, dans les 20 premières
dans 92,7 % ; la liste attestée au contexte trouvé compte 74 formes en médiane (115 en moyenne).

| sorte | ensemble | n | top-1 | top-5 | top-20 | jamais attesté | contexte d'ordre 2 vu | repli jusqu'à l'ordre 0 | taille médiane (moyenne) au contexte trouvé |
|---|---|---|---|---|---|---|---|---|---|
| (c) instruction | CommitPackFT test | 32 968 | 41,8 | 78,4 | 92,7 | 0,1 | 99,5 | 0,1 | 74 (115) |
| (c) | CommitPackFT dev | 12 328 | 43,7 | 79,4 | 92,9 | 0,0 | 99,6 | 0,0 | 74 (118) |
| (c) | Cortex | 77 116 | 40,9 | 64,7 | 81,5 | 0,1 | 97,8 | 0,1 | 74 (127) |
| (c) | P3 dev + test | 75 719 | 46,7 | 75,0 | 90,9 | 0,0 | 99,4 | 0,0 | 78 (135) |
| (b) usage | CommitPackFT test | 2 043 | 39,6 | 66,9 | 81,7 | 7,0 | 65,7 | 19,1 | 11 (25) |
| (b) | CommitPackFT dev | 828 | 38,6 | 67,0 | 82,1 | 5,6 | 65,8 | 16,7 | 10 (29) |
| (b) | Cortex | 7 138 | 35,2 | 64,5 | 84,9 | 7,4 | 38,1 | 47,0 | 22 (49) |
| (b) | P3 dev + test | 5 296 | 42,9 | 72,5 | 88,2 | 3,0 | 69,7 | 17,8 | 7 (25) |
| (b.) attribut | CommitPackFT test | 806 | 29,5 | 49,0 | 55,7 | 18,1 | 64,5 | 23,0 | 5 (24) |
| (b.) | CommitPackFT dev | 363 | 34,4 | 55,4 | 61,2 | 13,5 | 63,4 | 20,9 | 5 (35) |
| (b.) | Cortex | 2 007 | 20,9 | 35,1 | 46,0 | 34,4 | 37,1 | 49,8 | 9 (51) |
| (b.) | P3 dev + test | 1 481 | 28,6 | 51,9 | 60,2 | 13,1 | 63,3 | 20,8 | 5 (34) |
| (a) méthode | CommitPackFT test | 275 | 37,1 | 61,8 | 79,6 | 8,4 | 70,2 | 13,1 | 6 (12) |
| (a) | CommitPackFT dev | 99 | 32,3 | 66,7 | 72,7 | 11,1 | 66,7 | 14,1 | 4 (8) |
| (a) | Cortex | 985 | 33,3 | 62,4 | 79,7 | 4,1 | 40,0 | 20,2 | 7 (12) |
| (a) | P3 dev + test | 346 | 46,0 | 68,5 | 79,5 | 6,1 | 69,4 | 8,7 | 3 (8) |

« Jamais attesté » : le vrai suivant n'est nulle part dans la liste, même au repli jusqu'à l'ordre 0 (pour (b.), un nom d'attribut jamais lu
en premier après aucun producteur du corpus). « Repli jusqu'à l'ordre 0 » : ni le contexte d'ordre 2 ni celui d'ordre 1 n'ont été vus ; la
liste est alors celle de tout le corpus (1 712 méthodes pour (a), 8 507 usages pour (b), 9 994 attributs pour (b.)). **L'ordre 2 aide peu** :
sans lui (ordre 1 → 0), CommitPackFT test (c) 41,1 / 77,7 / 92,7, (b) 38,0 / 65,4 / 80,9, (a) 32,0 / 61,8 / 79,6 : +0,1 à +5 points au
top-1, presque rien au top-20.

**Comparaison avec ce que la grammaire permet** (sorte (c) : les règles-nœuds disent quel TYPE d'instruction un corps accepte, pas quelle
forme). Un corps accepte 24 types d'instruction (`schema.TABLE_AST`, famille « instruction » : `affectation`, `si`, `renvoi`, `fonction`…)
plus `⟨fin⟩` : N = 25. Une liste de la grammaire, sans ordre, met le vrai type dans les k premiers avec la probabilité k / N : **4 / 20 /
80 %**. La liste attestée projetée sur les types (une forme → son type ; un type prend le rang de sa première forme) : **CommitPackFT test
48,6 / 93,8 / 100 %**, dev 51,0 / 94,3 / 100, Cortex 49,7 / 90,5 / 100, P3 53,6 / 94,7 / 100. Au niveau de la forme, la « grammaire » est
l'ensemble des formes déjà vues à cette place (plusieurs centaines), sans ordre : 0,3 / 1,5 / 6,0 % contre 41,8 / 78,4 / 92,7 % pour la
liste comptée. La comparaison avec ce que le TYPE permet est faite pour (a) et (b.) au §1.2.

### 1.2 C1, le calque des types

- **Sources lues** : typeshed bibliothèque standard 752 modules, typeshed paquets tiers 4 425 modules (201 distributions), paquets tiers
  relus dans les bases 13 091 modules (763 sautés : typeshed les décrit déjà). Index : **18 268 modules, 51 957 classes, 253 480
  fonctions**, 60 à 90 s (un processus) ; mémoire au pic du programme entier 4,1 Go.
- **Le typeshed** : celui de jedi (`/usr/lib/python3/dist-packages/jedi/third_party/typeshed`, 1 311 `.pyi`, 2020) est ancien ; un typeshed
  récent était déjà sur la machine, dans l'extension Pylance 2026.4.1 de VS Code (`~/.vscode-server/extensions/ms-python.vscode-pylance-
  2026.4.1/dist/typeshed-fallback`, commit typeshed `289e5d35…`, licence Apache-2.0). **Rien n'a été installé ni téléchargé** : il est copié
  (32 Mo, avec sa licence) dans `poc/data/connaissance/typeshed/` pour ne pas dépendre de l'extension.
- **Calque** `poc/data/connaissance/types/types.rkyv` : **665 026 faits, 396 320 notions, 133,9 Mo**, 6,6 s, 0 lien refusé. Par rôle :
  `accepte` 221 683, `méthode_de` 195 355, `membre_de` 118 313 (attributs de classe et d'instance), `rend` 84 337, `hérite` 40 427,
  opérateurs : `==` 1 184, `for` (`__iter__`) 991, `[]` 942, `in` 453, `<` 282, `+` 238, `*` 135.
- **Les appels du code tenu à part rattachés à une cible typée** (cible du plan : 80 %). Un appel est **typé** quand sa cible est une classe
  (l'appel rend son instance) ou une fonction dont la signature est annotée ; « retour inféré » : la fonction n'est pas annotée mais le
  type de ses `return` est connu (`return "abc"` → `str`). Lecture de la première ligne : sur CommitPackFT dev, 4 315 appels, 51,4 %
  rattachés à une cible typée, dont 37,8 points par typeshed (bibliothèque standard).

| ensemble | appels | typés | typeshed stdlib | tiers relus | typeshed tiers | dépôt | retour inféré | résolus non typés | objet de type inconnu | nom importé inconnu | membre absent du type | autres |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CommitPackFT dev | 4 315 | **51,4** | 37,8 | 6,2 | 4,8 | 0,9 | 1,7 | 8,2 | 25,3 | 8,2 | 5,0 | 2,0 |
| CommitPackFT test | 11 880 | **52,7** | 39,1 | 8,2 | 2,7 | 1,1 | 1,6 | 7,2 | 24,8 | 9,4 | 3,9 | 2,0 |
| Cortex | 45 444 | **73,6** | 46,4 | 2,1 | 0,0 | 24,6 | 0,5 | 2,1 | 21,2 | 0,1 | 1,6 | 1,4 |

(« dépôt » : une fonction ou classe du même projet, annotée — Cortex est annoté presque partout, d'où ses 24,6 points ; 4 fichiers de
CommitPackFT sur 2 386 refusés par `ast`, du Python 2.)

**C0 + C1** (sortes (a) et (b.), où le type du PRODUCTEUR dit quels attributs sont permis). Le type est connu pour 34 à 47 % des
événements ; quand il l'est, le vrai suivant est un membre permis du type dans 88 à 100 % des cas, et la liste du type compte 25 à 47
membres en médiane. Quatre listes sur les seuls événements à type connu, puis la meilleure sur tous :

| sorte, ensemble | type connu | C1 sans ordre (k / N) | C1 rangé par fréquence | C0 attestés seuls | C0 au contexte, puis C1, puis C0 ordre 0 | tous les événements : C0 seul → C0 puis C1 |
|---|---|---|---|---|---|---|
| (b.) CommitPackFT test | 40,9 % | 4,2 / 20,1 / 58,8 | 24,3 / 66,0 / 86,0 | 43,8 / 77,5 / 81,8 | **43,8 / 79,9 / 87,8** | 29,6 / 48,9 / 55,7 → 29,6 / 49,9 / 58,1 |
| (b.) CommitPackFT dev | 38,6 % | 4,1 / 20,3 / 58,2 | 32,9 / 65,7 / 86,4 | 41,4 / 77,9 / 84,3 | **41,4 / 78,6 / 88,6** | 34,4 / 55,4 / 61,2 → 34,4 / 55,6 / 62,8 |
| (b.) Cortex | 46,7 % | 4,8 / 23,4 / 62,1 | 34,6 / 67,4 / 81,8 | 36,2 / 59,6 / 75,4 | **41,3 / 71,9 / 82,9** | 20,9 / 35,1 / 46,0 → 23,3 / 40,9 / 49,5 |
| (a) CommitPackFT test | 35,3 % | 3,6 / 17,9 / 57,8 | 20,6 / 77,3 / 95,9 | 55,7 / 80,4 / 89,7 | **55,7 / 80,4 / 95,9** | 37,1 / 61,8 / 79,6 → 37,1 / 61,8 / 81,8 |
| (a) Cortex | 42,8 % | 3,2 / 15,9 / 47,8 | 10,0 / 63,0 / 89,3 | 28,0 / 58,8 / 78,2 | **29,6 / 67,1 / 91,7** | 33,3 / 62,4 / 79,7 → 34,0 / 66,0 / 85,5 |

(chaque case : top-1 / top-5 / top-20 en %.) La quatrième variante — les attestés au contexte que le type permet d'abord — donne à 1 point
près la même chose (CommitPackFT test (b.) 46,2 / 80,5 / 88,1).

## 2. Les cas concrets

**Cas 1, (b.) attesté** — CommitPackFT dev, `BruceSherwood__vpython-jupyter/vpython/gs_version.py`, ligne 23 : `result = re.search(…)`,
`if result:`, `gs_version = result.group(1)`. Contexte d'ordre 2 : le producteur `re.search`, vu dans le corpus ; liste : `.group` (115),
`.start` (18), `.groups` (15), `.end` (3), `.groupdict` (3), puis au repli d'ordre 1 (`search`, toutes les méthodes `search`) `.span` (10),
`.get` (6). Vrai suivant `.group`, **rang 1**. En (b), le premier usage n'est pas `.group` mais `⟨si.condition⟩` (le `if result:`).
C1 : `re.search` → `stdlib/re.pyi` (typeshed-stdlib), rend `re.Match` ; `result.group(1)` → `re.Match.group`, typé.

**Cas 2, (b) producteur connu, mauvais rang** — CommitPackFT dev, `Johanu__submit_mpi/submit_mpi.py`, ligne 7 :
`process = subprocess.Popen('pestat -f', shell=True, stdout=subprocess.PIPE)` puis `process.wait()`. Liste : `.communicate` (112), `.wait`
(28), `.stdout` (27), `.poll` (7), `.stdin` (6) : vrai suivant **rang 2**. Le compte dit que `communicate` est l'usage dominant ; ici
l'auteur attend sans lire la sortie.

**Cas 3, (c) instruction** — CommitPackFT dev, `Frojd__wagtail-geo-widget/wagtailgeowidget/helpers.py`, ligne 23 :
`result = geos_ptrn.match(value)`, `if not result: return None`, puis `return {'srid': result.group(1), …}`. Contexte d'ordre 2 :
(`affectation{cible:nom,valeur:appel}`, `si{condition:opération_unaire}`, `fonction.corps`). Liste : `affectation{cible:nom,valeur:appel}`
(576), `renvoi{valeur:nom}` (299), `renvoi{valeur:appel}` (232), `si{condition:comparaison}` (211), `⟨fin⟩` (179)… Vrai suivant
`renvoi{valeur:dictionnaire}` : **rang 40** ; son TYPE `renvoi` est au **rang 2**. La forme courte sépare `return x` de `return {…}` ; le
type seul serait presque toujours dans les 5 premiers (93,8 %), la forme seulement 78,4 % du temps.

**Cas 4, C1 là où C0 ne sait rien** — Cortex, `poc/ingestion/entrainer_lecteur.py`, ligne 200 :
`planning = torch.optim.lr_scheduler.LambdaLR(optimiseur, taux)` puis `planning.step()`. Le producteur `torch.optim.lr_scheduler.LambdaLR`
n'a jamais été vu en contexte : C0 replie jusqu'à l'ordre 0 et `.step` y est au **rang 334** (`.shape`, `.dtype`, `.update`, `.get` d'abord).
C1 : l'appel est la classe `LambdaLR` (torch relu dans la base tiers-2), ses 15 membres rangés par fréquence dans le corpus commencent par
`step` : **rang 1**. Même chose sur CommitPackFT test pour `spec = inspect.getargspec(f)` puis `spec.defaults` (C0 rang 672, C1 rang 4 sur
11 : `inspect.ArgSpec`, un `NamedTuple`) et pour `integrator = ode(func).set_integrator(…).set_initial_value(y0)` puis
`integrator.integrate` (C0 rang 1 821, C1 rang 3 sur 17, `scipy.integrate._ode.ode`).

## 3. Lecture

1. **Les successions de corps (c) sont la contrainte la plus utile et la plus sûre** : jamais hors liste (0,1 %), contexte d'ordre 2 presque
   toujours vu (98–99,6 %), et le vrai TYPE d'instruction dans les 5 premiers 90 à 95 % du temps contre 20 % pour la grammaire sans ordre.
   La forme courte complète est dans les 20 premières 92,7 % du temps sur CommitPackFT, 81,5 % sur Cortex — Cortex écrit plus long et plus
   varié que le corpus (son top-5 tombe à 64,7 %).
2. **Les successions d'usage (a), (b) dépendent de la familiarité du producteur** : quand le contexte d'ordre 2 existe (65–70 % sur
   CommitPackFT, 38–40 % sur Cortex), elles sont nettes ; sinon le repli jusqu'à l'ordre 0 rend une liste de milliers de noms. Cortex a 47–50 %
   de producteurs jamais vus (`Ingestion`, `Environnement`, `takalaya.Takalaya`, `p.parse_args` avec un `p` local) : son (b.) top-20 n'est
   que 46 %.
3. **Le type seul, sans ordre, ne suffit pas** (k / N : 58 % au top-20 pour une liste médiane de 25 noms) ; **le type rangé par la fréquence
   du corpus fait presque le travail des successions** (86 % au top-20 en (b.), 96 % en (a)) ; **les deux ensemble** sont le meilleur : quand le
   type est connu, (b.) CommitPackFT test passe de 81,8 à 87,8 % au top-20, Cortex de 75,4 à 82,9 %, (a) Cortex de 78,2 à 91,7 %. C1 sert là
   où C0 ne sait rien (cas 4).
4. **Le gain sur TOUS les événements est petit** (+0 à +3,5 points au top-20) parce que le type du producteur n'est connu que 35 à 47 %
   du temps : la limite de C1 aujourd'hui est la part d'appels typés, **51 à 53 % sur CommitPackFT, 74 % sur Cortex, cible 80 % non tenue**.
5. **Pourquoi C1 n'atteint pas 80 %** (lu sur 60 appels non résolus de CommitPackFT test et 40 de Cortex) : (i) **objet de type inconnu**
   (21–25 %) — un paramètre non annoté (`request.META.get`), une variable de boucle (`for line in f: line.lstrip()`), une valeur venue d'un
   `dict` ou de `json.loads` (typeshed dit `Any`), un objet de takalaya (module compilé sans talon : `t.m.part`, `a.node_lines`), un
   gestionnaire Django (`Part.objects.all` : créé par une métaclasse) ; (ii) **nom importé inconnu** (8–9 % sur CommitPackFT) — un module du
   dépôt absent de CommitPackFT (le même constat que P2 §4.3), `url` de Django (retiré depuis Django 4), nose (`eq_`, `ok_` : paquet écarté
   pour sa licence) ; (iii) **membre absent du type** (4–5 %) — une base de classe d'un module du dépôt absent, un attribut créé à
   l'exécution ; (iv) **résolus mais non typés** (7–8 % sur CommitPackFT) — Django et les fonctions du dépôt sans annotation ni `return`
   typable.

## 4. Ce qui n'est pas fait

- **Ranger C1 dans le même calque que C0** : les deux bases sont séparées (`successions.rkyv`, `types.rkyv`) ; les nœuds de C1 sont des
  notions (le nom qualifié `re.Match.group`), pas les nœuds des bases de code (`fonction group` de `stdlib/re.py` dans `code-stdlib.rkyv`).
  Relier les deux (même nom qualifié → même nœud) est l'étape suivante pour que le pilote pointe un nœud typé.
- **La mesure C0 + C1 sur (c)** : le type ne contraint pas l'instruction suivante ; non mesuré. Sur (b) (usage non attribut) : non mesuré.
- **Les types des valeurs observées à l'exécution** (`valeur_locale` de P4) : non branchés ; ils traiteraient une partie des « objet de type
  inconnu » (variables de boucle, valeurs de `json.loads`).
- **Les génériques** : `list[str]` est réduit à `list` ; l'élément d'une boucle `for x in xs` n'est donc jamais typé.
- **Les paquets hors budget de P2** (transformers, sympy, keras…) et les modules du dépôt absents de CommitPackFT : non lus.
- **Le seuil du repli** : un contexte d'ordre 2 vu une seule fois passe devant l'ordre 1 ; un repli à la Katz (ordre 2 seulement s'il est
  vu au moins m fois) n'est pas essayé (l'ordre 2 apporte déjà peu, §1.1).
- **C1 réanalyse** : les appels du code tenu à part, leurs imports et annotations sont relus par `ast` dans le texte des fichiers lu dans les
  bases (`Archive.source`) ; le rattachement aux événements de C0 se fait par l'étendue en octets (les mêmes que la base). Les paquets
  tiers aussi sont relus par `ast` dans le texte des bases (seules leurs signatures, leurs `self.x = …` et leurs `return` sont gardés). C0,
  lui, ne réanalyse rien.

## 5. À takalaya

1. **Un compte de succession contextualisé se range proprement** : un composé `contexte{sorte, avant, méthode}` dans un calque, des liens
   comptés `suivi_de` (famille stats) ; lecture par `find` + `links_in_family` (le test relit chaque contexte de la mini-base et retrouve ses comptes à
   l'identique). Il manque deux choses : (a) **une lecture « les k plus forts liens d'un nœud dans un rôle »** — `links_in_family` rend tout,
   non trié (jusqu'à 9 994 liens pour le contexte d'ordre 0 de (b.)), le tri est en Python ; (b) **`find` d'un composé rangé dans un calque
   demande la partie `dans`** : à documenter, ou un `find_in(calque, tête, parties)`.
2. **La place d'un calque dans le corps n'est pas dans `node_lines`** : une `fonction` a pour parent son calque par `dans`, rang 0 ; sa
   place réelle (`corps#2` du fichier, ou `corps#1` d'un `si`, partie de STRUCTURE quand le parent est un composé, lien STATS quand c'est un
   calque) se lit par `neighbors_packed` sur les deux familles. Une colonne « parent de place » (le composé ou calque dont il est la partie,
   rôle et rang) éviterait ce second passage.
3. **Les types** : takalaya n'a pas de notion de type d'une valeur ; C1 la range en liens entre notions. Un office « rend » / « accepte »
   lisible par les règles-nœuds (le masque du pilote) permettrait de filtrer les candidats par type dans takalaya.

## 6. Fichiers, commandes, commits

- Code : `poc/connaissance/arbres.py` (`ArbreDeBase` : une base entière en colonnes numpy par `node_lines`), `successions.py` (C0 :
  `traiter_base`, `ecrire_calque`, `Successions.successeurs(sorte, (ctx2, ctx1, ctx0), k)`, `mesurer`), `typage.py` (C1 : `Index`,
  `Analyse`, `ecrire_calque`, `compter_appels`, `combiner`).
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m connaissance.successions --ouvriers 4` (extraction 28 s, écriture 2 s,
  mesure 66 s) ; `./lancer.sh ../.venv/bin/python -m connaissance.typage` (2 min 20 s, 4,1 Go).
- Sorties : `poc/data/connaissance/successions/` (152 Mo : `successions.rkyv` 88,4 Mo, comptes et événements, `bilan.json`,
  `journal.txt`) ; `poc/data/connaissance/types/` (`types.rkyv` 133,9 Mo, `bilan.json`) ; `poc/data/connaissance/typeshed/` (32 Mo).
- Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k connaissance` → 14 verts (4 successions, 3 types, 7 de P2).
- Commits : `c2f9bda` (le plan copié), `1555196` (C0), `e51f114` (C1), puis celui de ce rapport.

