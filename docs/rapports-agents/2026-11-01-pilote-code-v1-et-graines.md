# Plan 4, le pilote sur le code : la dégradation sur v1, le renforcement sur deux graines, la faute, le p95 du pas (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

Suite de `2026-10-28-plan4-pilote-code-renforcement.md` (pilote final `poc/data/modeles/pilote-code-v2ocr-02m.pt`, 0,41 M : 325 / 367 sur
v2). Plan : `docs/PLAN-REFLEXION.md` §15. Fichiers de ce chantier : `poc/pilote/code_correcteur.py`, `poc/pilote/code_renforcer.py`,
`poc/tests/test_pilote_code_correctifs.py` (neuf) ; modèles `poc/data/modeles/pilote-code-*graine*` ; mesures
`poc/data/mesures/pilote.code-*`. Un autre agent travaille en même temps sur les autres fichiers `poc/pilote/code_*.py` : ils ne sont pas
modifiés ici ; ce qu'il faudrait y changer est écrit en §5.

## 1. Les chiffres bruts

**1. La dégradation sur v1 (§2).** Cause : à une décision dont plusieurs candidats portent la même clé (une valeur proposée deux fois :
le symbole connu et l'attribut lu sur un nœud visible), le vecteur qui entre dans la décision suivante est, à l'imitation, celui de la
PREMIÈRE cible, et en boucle fermée celui du candidat que l'argmax prend — un autre dans 4 506 des 7 402 décisions de ce genre sur v1
(dev + test, forçage). La décision suivante voit alors un vecteur jamais vu à l'entraînement. Le trou du masque (le même nœud placé deux
fois dans une action) laisse l'erreur s'écrire. **Le correcteur n'écrit jamais deux fois le même nœud** (0 sur 6 208 pas de correction).
Boucle fermée (224 tâches v1, 367 v2 ; « précédent » = le vecteur de la première cible de même clé, « masque » = un nœud déjà placé n'est
plus une cible) :

| pilote | sans correctif | précédent | masque | précédent + masque |
|---|---|---|---|---|
| v1, 2,2 M (`pilote-code-2m.pt`) | 215 | 215 | | 215 |
| v1, 2,2 M + imitation corrective (`pilote-code-2mc.pt`) | 207 | **218** | 206 | **217** |
| v2, pilote final 0,41 M (`pilote-code-v2ocr-02m.pt`) | 325 | **325** | | **325** |

v1 2mc + précédent : paramètre 99 → **110 / 110**, remplacement 27 / 33 ; contre le 2m : 3 gagnées, **0 perdue**. Le masque seul ne
répare pas (le pilote place alors un AUTRE nœud du bon type) ; avec le précédent il coûte une tâche sur v1 (§2.6). Sur v2, le
précédent change 38 trajectoires (le pilote écrit maintenant `sorte=bool` après `texte=False`, comme le solveur), aucune issue ; le
masque retire les 45 actions à nœud répété (5 tâches d'ordre), aucune issue.

## 2. La dégradation sur v1 : la cause

### 2.1 — Ce qu'on observe

Le jeu v1 (gel `9f51f22`) : 224 tâches de dev et de test, trois familles (paramètre, renommage, remplacement). Le pilote de 2,2 M
(`pilote-code-2m.pt`) en réussit 215 en boucle fermée ; le même réentraîné avec les 6 208 pas de l'imitation corrective
(`pilote-code-2mc.pt`) en réussit 207 : **11 tâches perdues, 3 gagnées**. Les 11 perdues sont toutes de la famille paramètre (ajouter le
paramètre `strict` à une fonction et passer `strict=False` à chaque appel), et toutes divergent du 2m au même endroit : l'appel neuf de la
première sous-tâche `mettre_à_jour_appel`. Exemple (test, `paramètre:poc/pilote/demonstrations.py:raison_hors_masque`, pas 10) :

    2m  : <op> créer $5 appel dans=#409122 fonction:#409229 argument#1:#409230 argument#2:#409231 argument#3:#409232 mot_clé#1:$4 résolution=interne </op>
    2mc : <op> créer $5 appel dans=#409122 fonction:#409229 argument#1:#409230 argument#2:#409231 argument#3:#409232 mot_clé#1:$4 mot_clé#2:$4 mot_clé#3:$4 résolution=interne </op>
          → lancer_tests : échec — compilation : poc/pilote/demonstrations.py l. 183 : keyword argument repeated: strict

`$4` est le nœud neuf `strict=False` (un `argument_nommé`). Le 2mc le place trois fois ; après `rembobiner`, il refait la même action, 5
fois, puis s'égare jusqu'à 186 pas. Sur les 11 tâches : 9 écrivent `$4` trois fois, 2 neuf fois (`cas_de_coreference`, `trace_test`).

### 2.2 — Ce que le correcteur écrit : jamais deux fois le même nœud

Compté sur les actions (un nœud = un `#id` ou un `$k` après `:` ou `=`) : **aucune** des 42 678 actions des démonstrations v1 (train), des
6 208 pas de corrections v1, des 74 275 démonstrations v2 et des 3 614 pas de corrections v2 ne place deux fois le même nœud. Les 100
appels à plusieurs mots-clés des corrections v1 (21 %, contre 148 / 3 052 = 5 % dans les démonstrations) sont tous justes : un mot-clé
déjà présent dans l'appel d'origine (`mot_clé#1:#X`) plus le neuf (`mot_clé#2:$k`). Ils sont plus fréquents parce que les états d'erreur
viennent de tirages à température 1,5 du 2m : 348 des 892 états d'erreur sont des « keyword argument repeated » (le 2m tiré répète le
mot-clé 1 192 fois sur le train), et le correcteur en corrige 346. **Le correcteur n'écrit pas l'erreur.**

### 2.3 — Où le réseau se trompe : la décision qui suit `résolution=interne`

Sonde (le pas 10 de la tâche ci-dessus rejoué, probabilité de chaque candidat à chaque décision, inférence de la boucle fermée) : les deux
pilotes choisissent `fonction`, les trois `argument`, `mot_clé#1:$4`, puis l'attribut `résolution`, puis sa valeur `interne`. La décision
suivante (« une partie de plus, ou FIN ») :

| pilote | FIN | `raison` | `mot_clé` (rang 2) |
|---|---|---|---|
| 2m | 0,732 | 0,250 | 0,016 |
| 2mc | 0,233 | 0,005 | **0,762** |

Dans les démonstrations et les corrections, `résolution` est TOUJOURS suivi de FIN (2 882 appels sur 2 882 au train, 391 sur 391 dans les
corrections). L'état du pilote à ce pas est identique ligne pour ligne à celui de la démonstration de la même tâche (24 lignes de 40
entiers). En forçage (la décision d'avant donnée par la démonstration), sur les 3 835 décisions « après résolution » de train + dev + test,
les deux modèles choisissent FIN 3 835 fois (probabilité de `mot_clé` < 1e-4). **La même décision, sur le même état, est juste en forçage
et fausse en boucle fermée** : ce qui diffère est l'entrée du décodeur.

### 2.4 — La cause : le vecteur du choix précédent n'est pas celui de l'entraînement

La valeur `interne` de `résolution` est portée par DEUX candidats : le symbole connu `val:résolution=interne` (candidat 4) et l'attribut
lu sur l'appel visible qu'on remplace (candidat 16, élément 1 de l'état). Les deux écrivent la même action. À l'imitation, la perte compte
la probabilité des deux (la cible est la clé), et le vecteur qui entre dans la décision suivante est celui de la PREMIÈRE cible
(`code_entrainer.assembler` : `choisi = cibles[0]`, le candidat 4). En boucle fermée, `code_boucle.agir_rapide` y met le vecteur du
candidat que l'argmax prend : les deux pilotes donnent 1,000 au candidat 16 et 0,000 au candidat 4. La décision qui suit `résolution`
reçoit donc un vecteur qu'elle n'a JAMAIS vu à l'entraînement ; ce qu'elle en fait n'est pas appris — le 2m tombe sur FIN (0,73, avec déjà
0,25 sur `raison`), le 2mc sur `mot_clé` (0,76). Les corrections ne lui ont rien appris de faux : elles ont déplacé un point qui n'était
tenu par rien.

Combien de décisions sont touchées (forçage, sur les démonstrations de dev et de test) :

| jeu, pilote | décisions à plusieurs cibles | l'argmax sur une autre cible que la première | pas touchés |
|---|---|---|---|
| v1, 2m | 7 402 | **4 506** | 4 363 / 13 981 (31 %) |
| v1, 2mc | 7 402 | 4 626 | 4 434 |
| v2, final (0,41 M) | 8 145 | 2 945 | 2 703 / 34 292 (8 %) |
| v2, corrections graine 1 | 8 145 | 2 989 | 2 831 |

Toutes sont des décisions `valeur` (une valeur du but, une valeur connue, l'attribut d'un nœud visible : « False » du but et « False »
connu). Dans 31 % des pas de v1, au moins une décision suit un vecteur jamais vu à l'entraînement.

### 2.5 — Le trou du masque qui laisse passer l'erreur

`Constructeur._cibles_du_role` (`code_etat.py`) propose comme cible d'un rôle tout nœud visible du bon type, même s'il est déjà placé dans
l'action en cours ; et un rôle reste proposé tant qu'il a une cible. Le pilote peut donc écrire `mot_clé#1:$4 mot_clé#2:$4`. Le même trou
sur v2 : `copier $1 #88257 argument#2:#88254 argument#3:#88254` (le même nœud aux deux rangs échangés ; pilote final, 45 actions dans 5
tâches d'ordre). Dans l'arbre d'un fichier Python, un nœud n'a qu'un parent ; aucune démonstration ne le fait (§2.2). C'est un trou de
la grammaire du pilote, pas de takalaya (takalaya accepte qu'un composé ait deux fois la même partie ; c'est le rendu et la compilation
qui échouent).

### 2.6 — La correction et sa preuve

Les deux trous sont dans des fichiers d'un autre chantier (`code_boucle.py`, `code_rapide.py`, `code_etat.py`). Ils sont bouchés à
l'exécution par `code_correcteur.appliquer_correctifs("precedent,masque")` (options `--correctifs` de `code_correcteur.py` et de
`code_renforcer.py` ; la boucle fermée : `python -m pilote.code_correcteur boucle --correctifs precedent,masque -- <arguments de
code_boucle>`), et le changement à reporter dans ces fichiers est écrit en §5.

- **précédent** : les vecteurs rendus par `scorer` sont remplacés, pour chaque candidat, par celui du premier candidat de même clé. Les
  scores, donc le choix, ne changent pas ; seule l'entrée de la décision suivante devient celle de l'entraînement. Le tirage du
  renforcement (`code_renforcer.tireur`) rend le premier candidat de même clé, pour que la trace garde le candidat dont le vecteur est
  entré dans la décision suivante.
- **masque** : `Constructeur._cibles_du_role` ne propose plus un nœud déjà choisi dans l'action en cours (le calque, la source, chaque
  partie) ; un rôle dont toutes les cibles sont prises n'est plus proposé.

Tests (`poc/tests/test_pilote_code_correctifs.py`, sur l'environnement gelé, 3 verts) : sans le correctif, le mot-clé neuf de l'appel de
`double` est une cible d'un `mot_clé#2` (le trou existe), avec, il ne l'est plus, et l'action du solveur se lit toujours entière ; à la
décision de la valeur `interne` (deux candidats de même clé), les scores sont les mêmes avec et sans, et le vecteur de chaque candidat
devient celui du premier de sa clé ; le tirage rend le premier de sa clé.

**Preuve, v1** (boucle fermée, 224 tâches, gel `9f51f22`) : 2mc + précédent **218 / 224** (paramètre 110 / 110, renommage 81 / 81,
remplacement 27 / 33 ; ses erreurs hors faute 9, rattrapées 3) ; avec le masque en plus 217 ; le 2m d'avant les corrections, avec les
correctifs, 215 (18 trajectoires différentes, aucune issue changée). **Preuve, v2** (367 tâches, gel `43544ba`) : le pilote final avec
les deux correctifs **325 / 367**, les mêmes 325 tâches.

**Ce que coûte le masque sur v1** (2mc, précédent + masque : 217 au lieu de 218) : la tâche `paramètre:poc/code_python/modification.py:
meme_programme`. L'appel a 5 arguments ; le solveur écrit `argument#1:#42442 … argument#5:#42449 mot_clé#1:$7`. Le pilote ajoute un
sixième argument dans les deux cas : sans le masque `argument#6:#42446` (le même nœud que `argument#3`), et le juge déclare la tâche
réussie (contrôle « 1 appels justes », compilation, pytest passent : aucun test n'appelle cette ligne avec ces arguments) ; avec le
masque `argument#6:#42450` (l'appel qu'on remplace), et le contrôle échoue (« 3 appels nommés meme_programme au lieu de 2 »). La tâche
« gagnée » sans le masque est une réussite fausse du juge, pas une recopie juste.

**Retenu pour la suite** (graines, §3) : les deux correctifs. Le précédent est la correction de la cause ; le masque rend impossible
une action qu'aucune démonstration ne fait et qui ne compile jamais sauf par coïncidence de noms.
