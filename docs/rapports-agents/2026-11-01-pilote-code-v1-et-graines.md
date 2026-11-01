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

**2. Le renforcement sur trois graines (§3)** — dev + test, 367 tâches, avec les correctifs et la perte sur la clé tirée :

| graine | 0 | 1 | 2 | moyenne ± écart-type |
|---|---|---|---|---|
| imitation corrective | 322 | 320 | 312 | 318,0 ± 5,3 |
| + renforcement (3 itérations) | 322 | 321 | 317 | 320,0 ± 2,6 |
| gain | 0 | +1 | +5 | **+2,0 ± 2,6** (12 tâches gagnées, 6 perdues ; test des signes p = 0,24) |

Le renforcement n'apporte pas de gain démontrable au-delà du bruit entre graines ; il resserre les graines (relève la plus faible) et ses
gains sont dans la faute (9 des 12).

**3. La famille faute (§4)** : des 39 échecs du pilote final, 34 sont aussi des échecs du solveur (28 fautes hors des 8 fonctions
examinées, 6 corrections « équivalentes ») ; 5 sont au pilote seul : 3 mauvais inverses écrits (sur toutes les inversions, 214 / 2 649 =
8 % fausses, le plus souvent la valeur actuelle recopiée), 2 fonctions hors de `tests/` abandonnées. Les démonstrations ne manquent pas ;
deux traits manquent dans l'état (proposés pour `code_etat.py`).

**4. Le p95 du pas (§6)** : il vient de l'état du pilote (Python) aux pas `lire` / `ouvrir_sous_tâche` (4,7 ms contre 1,3), pas des
appels du réseau. La fusion des appels du réseau à nombres identiques : 0 décision différente au bit près (6 873), 0 trajectoire
différente (60 tâches × 4 passes) ; réseau −6 % en médiane, −8,6 % au p95 (machine calme), soit 2 à 4 % du pas. Proposée pour
`code_rapide.py`, non appliquée.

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

## 3. Le renforcement sur trois graines

**De quoi on parle.** Deux entraînements de la même recette (mêmes démonstrations, même nombre d'époques) ne donnent pas le même pilote :
les poids de départ et l'ordre des lots sont tirés par une graine. Le 28 octobre, l'imitation corrective donnait 322 / 367 (graine 0) et
319 (graine 1), et le renforcement +3 (322 → 325) sur la graine 0 seulement : on ne savait pas si +3 dépasse l'écart entre deux graines.

**Le protocole.** Pour chaque graine g ∈ {0, 1, 2} : le pilote de l'imitation corrective (0,41 M ; démonstrations `code-v2-ordre` + les
2 241 pas de corrections `code-v2o-corrections-1` comptés deux fois, 10 époques, lots de 128 ; graine 0 = `pilote-code-v2oc-02m.pt`,
graine 1 = `pilote-code-v2oc-02m-g1.pt` du 28 octobre, graine 2 = `pilote-code-v2oc-02m-graine2.pt` entraîné ici, sur la carte comme
les deux autres) ; sa boucle fermée sur dev + test (367 tâches) et sur le train (973, pour choisir les tâches du renforcement) ; le
renforcement de la même recette que le 28 octobre (les tâches du train ratées ou à erreur hors faute + 100 réussies tirées par la graine,
6 tirages par tâche à température 1,5, seuls les avantages positifs, une passe, taux 3e-5, ancre d'imitation sur démonstrations et
corrections, 3 itérations ; graines des tirages sha256 de « tâche:itération:tirage:g ») ; la boucle fermée du pilote renforcé
(`pilote-code-graines-v2ocr-02m-graine<g>.pt`). **Toutes les boucles et tous les tirages avec les deux correctifs du §2** (le renforcement
de la graine 0 est donc refait). Les corrections sont les mêmes pour les trois graines (tirées du pilote d'imitation de la graine 0),
comme pour la graine 1 du 28 octobre.

**Un premier essai écarté** (graine 0, 12 h 37 – 13 h 10). Avec le correctif « précédent », le tirage rendait le PREMIER candidat de la
clé tirée et la trace ne gardait que lui comme cible. La perte de renforcement (−avantage × log π) poussait alors la probabilité de ce
seul candidat — souvent proche de 0, la masse étant sur l'autre candidat de la même clé (au cas du §2.4 : 0,000 contre 1,000) : perte de
renforcement 0,098 à l'itération 1 (0,026 le 28 octobre), dev forcé de l'imitation 99,71 → 99,40 % (99,60 le 28 octobre). Corrigé
(`code_renforcer.cibles_des_pas`) : la trace garde tous les candidats de la clé tirée, la perte compte la probabilité de la clé (comme
l'imitation), et le premier est celui dont le vecteur entre dans la décision suivante. Les trois graines sont faites avec cette version.

**Arrêt pour la mémoire (13 h 39, demande du coordinateur).** Les deux renforcements (graines 0 et 1, 16 ouvriers chacun, ~1,9 Go
résidents par ouvrier) et les deux boucles de départ de la graine 2 tournaient en même temps que trois entraînements d'autres agents :
62 / 64 Go employés, 49 Go d'échange, 1 Go disponible. Arrêtés tous les quatre (par pid) ; relancés en série, 8 ouvriers au plus
(`serie.sh` : renforcement de la graine 1, sa boucle, renforcement de la graine 0, sa boucle, boucles de départ de la graine 2, son
renforcement, sa boucle). Coût : ~27 min de la première itération de chaque renforcement (aucune itération n'était finie) et ~27 min des
boucles de la graine 2 ; la série dure plus longtemps (moitié moins d'ouvriers, une étape à la fois). Les graines des tirages ne
dépendent pas du nombre d'ouvriers : les épisodes sont les mêmes (sauf ceux qu'arrête la borne de 300 s par épisode, qui dépend de
la charge). À 14 h 52, machine calme (charge 10, 41 Go disponibles) : les boucles de départ de la graine 2 (8 ouvriers) tournent à côté
du renforcement en cours (8 ouvriers) ; jamais deux renforcements à la fois.

**Résultats** (dev + test, 367 tâches, boucles fermées avec les deux correctifs) :

| graine | imitation corrective (dev / test) | renforcé (dev / test) | gain | tâches gagnées / perdues | tirages réussis par itération | dev forcé de l'imitation, départ → it. 3 |
|---|---|---|---|---|---|---|
| 0 | 322 (154 / 168) | 322 (154 / 168) | 0 | 4 / 4 | 643, 656, 662 sur 1 050 | 99,71 → 99,52 % |
| 1 | 320 (153 / 167) | 321 (154 / 167) | +1 | 2 / 1 | 601, 611, 586 sur 996 | 99,44 → 99,34 % |
| 2 | 312 (153 / 159) | 317 (155 / 162) | +5 | 6 / 1 | 631, 659, 619 sur 1 038 | 99,29 → 99,15 % |
| **moyenne ± écart-type** | **318,0 ± 5,3** | **320,0 ± 2,6** | **+2,0 ± 2,6** | 12 / 6 | | |

Par côté : dev 153,3 ± 0,6 → 154,3 ± 0,6 ; test 164,7 ± 4,9 → 165,7 ± 3,2. Les tâches gagnées sont surtout des fautes (9 des 12), les
perdues sont de toutes les familles. Sur les 18 tâches dont l'issue change, 12 gagnées et 6 perdues : test des signes, p = 0,24 (bilatéral).

**Conclusion.** Le renforcement apporte en moyenne +2 tâches sur 367 (+0,5 point), avec un écart de 2,6 entre graines ; il ne dépasse pas
le bruit de façon démontrable (p = 0,24, trois graines). Ce qu'il fait de façon visible : il resserre les graines (écart 5,3 → 2,6) en
relevant la plus faible (312 → 317), et ses gains sont dans la faute, la famille où l'imitation est la plus loin du solveur. Le +3 du 28
octobre (322 → 325, graine 0, sans les correctifs) est dans ce bruit : la même graine, refaite avec les correctifs et la perte sur la clé,
donne 0. Les tirages réussis ne montent pas régulièrement d'une itération à l'autre (graines 1 et 2 : la troisième redescend) et le dev
forcé de l'imitation baisse de 0,1 à 0,2 point : trois itérations à taux 3e-5 restent un petit pas. Pour conclure dans un sens ou l'autre il
faudrait plus de graines ou plus d'itérations, sur un ensemble de tâches plus grand que les 82 fautes du dev et du test.

## 4. La famille faute : les 39 échecs du pilote final

**De quoi on parle.** Une tâche faute : un opérateur d'une fonction de `poc/` a été inversé (`<` ↔ `<=`, `+` ↔ `-`, `in` ↔ `not in`,
`and` ↔ `or`, `True` ↔ `False`…) ; un test échoue ; le but nomme le test. Le solveur lance les tests, liste les fonctions que le test
appelle, et les examine en largeur (au plus 8 fonctions, 3 crans d'appel) : dans chacune, il essaie d'inverser chaque opérateur (une
sous-sous-tâche par essai : `copier` le nœud avec l'opérateur inverse, `remplacer`, `lancer_tests`, garder ou rembobiner). Réussie (le
juge) = les tests passent ET la fonction corrigée est la fautive ET le texte redevient l'original. Le pilote final (0,41 M, avec ou sans
les correctifs : mêmes 43) en réussit 43 sur 82 ; le solveur 45 sur 83 (une tâche du pilote, `faute:poc/ingestion/lecteur.py:
entree_du_jeu:248`, n'a pas d'homologue dans le jeu : 81 tâches communes).

**Classement des 39 échecs** (dev + test, trajectoires lues contre celles du solveur, noms neufs `$k` ramenés à `$`) :

| cas | tâches | ce qui se passe |
|---|---|---|
| le solveur échoue aussi : la fautive hors des bornes | 28 | le solveur examine 8 fonctions sans trouver. La recherche du pilote est la même, essai pour essai, dans 1 seule ; ailleurs elle s'en écarte et échoue aussi : un mauvais inverse écrit (14), plus de 8 fonctions examinées — il ne tient pas la borne (9), une fonction de `tests/` examinée au lieu d'être rendue en échec (2), un arrêt plus tôt (2) |
| le solveur échoue aussi : une correction « équivalente » | 6 | la bonne fonction, mais une autre inversion fait passer les tests ; le texte ne redevient pas l'original (le juge le compte faux, pour les deux) |
| **le pilote seul : il écrit le mauvais inverse** | 3 | `regles_actives` : `opérateurs#1="!="` au lieu de `"not in"` ; `encoder` : `opérateur=+` au lieu de `-` ; `parent_appose` : `"not in"` au lieu de `in` — l'essai sur le site fautif échoue, il passe au suivant |
| **le pilote seul : il abandonne une fonction hors de tests/** | 2 | `interface_generative.modele`, `verificateur` : `ouvrir_sous_tâche examiner_fonction #261184` puis tout de suite `rendre échec` — ce que le solveur ne fait que pour une fonction de `tests/` |
| hors du jeu du solveur | 1 | `entree_du_jeu:248` |

Le pilote réussit 2 tâches que le solveur rate. **34 des 39 échecs sont ceux du solveur** : le pilote imite sa recherche, il ne peut pas
faire mieux qu'elle par l'imitation ; les 28 « hors des bornes » demanderaient d'examiner plus de 8 fonctions (une autre stratégie, dans
le solveur et l'environnement de `poc/reflexion/`), les 6 « équivalentes » de préférer, parmi les inversions qui font passer les tests,
celle que rien d'autre ne contredit (le juge connaît le texte d'origine, le pilote non).

**Ce qui manque, pour les 5 du pilote seul.**

1. *Le mauvais inverse* — mesuré sur toutes les inversions écrites : le pilote final écrit une autre valeur que le solveur au même site
   dans **214 essais sur 2 649** au dev et au test (8 %, 51 tâches touchées), et 196 sur 3 872 au train (5 %). Les plus fréquentes
   (juste → écrite) : `-` → `+` (21), `"not in"` → `"!="` (20), `"<"` → `"<="` (17), `or` → `and` (15), `"not in"` → `in` (11) :
   le plus souvent, **il recopie la valeur actuelle de l'opérateur** (le site porte `+`, il écrit `+` : l'essai ne change rien). Les
   démonstrations ne manquent pas (3 882 inversions au train, chaque valeur au moins 61 fois). Ce qui manque est un trait : la valeur
   candidate est-elle la valeur actuelle de l'attribut du nœud qu'on copie, ou son inverse (la table `INVERSES` de
   `reflexion/recherche.py`) ? Aujourd'hui le réseau doit le lire en comparant les jetons de deux éléments (comme l'ordre des arguments
   avant le trait « nom du but », rapport du 28 octobre §2.6). Proposition (dans `code_etat.py`, pas dans mes fichiers) : un drapeau
   sur le candidat `valeur` d'un `copier` — « égale à la valeur actuelle de cette clé sur la source » — et un second — « inverse de
   cette valeur » si la table est jugée un savoir permis au pilote (c'est la règle de la fabrique des fautes ; le premier drapeau seul
   est générique et suffit à écarter la recopie).
2. *L'abandon d'une fonction hors de tests/* — le solveur décide par le chemin du calque de la fonction (`dans_les_tests` : il commence
   par `poc › tests`) ; la ligne d'un nœud dans l'état du pilote ne porte pas ce chemin (les traits de provenance disent « dans le
   fichier de la cible du cadre / de la racine », pas « sous tests/ »). L'erreur va dans les deux sens : 2 fonctions hors de `tests/`
   abandonnées (les 2 échecs du pilote seul), 2 fonctions de `tests/` examinées (`est_le_sujet`, `promouvoir_appositions`, des tâches
   que le solveur rate aussi). Proposition (dans `code_etat.py`) : un trait de nœud « son fichier est sous `poc/tests/` ».

Une démonstration de plus n'y changerait rien : les deux cas sont présents des centaines de fois au train ; ce qui manque est
l'information dans l'état. Ces deux traits changent les lignes de l'état, donc demandent de refaire les démonstrations et
l'entraînement (comme le trait « nom du but ») : non faits ici (fichiers d'un autre chantier).

## 5. Ce qu'il faudrait changer dans les fichiers d'un autre chantier

Ces changements ne sont pas appliqués (fichiers `code_boucle.py`, `code_rapide.py`, `code_etat.py` d'un autre agent) ; les deux premiers
sont en vigueur à l'exécution par `code_correcteur.appliquer_correctifs` (§2.6), qu'on retire une fois reportés.

1. **`code_boucle.Pilote.agir_rapide`** (et `agir`, la voie lente) — le vecteur du choix précédent : après le choix `i` d'une décision
   `d`, prendre `j = next(k for k, x in enumerate(d.candidats) if x.cle == d.candidats[i].cle)` ; `precedent = V[j]` ; et, quand
   `choisir` est donné (renforcement, tirages), garder `j` dans `trace["choix"]` (l'imitation de ce pas fera entrer le vecteur de `j`).
   `c.choisir(i)` ne change pas (même clé, même action). Équivalent : `code_correcteur` remplace les lignes de `V` dans `scorer`.
2. **`code_etat.Constructeur._cibles_du_role`** — le masque : retirer de la liste (après le cache par rôle) les nœuds déjà choisis dans
   l'action (`{c.cle[1] for c in self.choix if c.cle[0] == "noeud"}`) ; la condition « le rôle a une cible » de la phase 3 de `créer` et
   de la phase 1 de `copier` lit alors la liste filtrée.
3. **`code_etat`, deux traits** (§4) : sur le candidat `valeur` d'un `copier`, « égale à la valeur actuelle de cette clé sur la source » ;
   sur la ligne d'un nœud, « son fichier est sous `poc/tests/` ». Ils changent les lignes de l'état : démonstrations et entraînement à
   refaire.
4. **`code_rapide`** — la fusion des appels (§6).

## 6. Le p95 du pas

**De quoi on parle.** Un pas = l'environnement rend la fenêtre et le masque, le pilote en fait son état (`code_etat.Etat`, les listes du
`Constructeur`), le réseau choisit l'action décision par décision (`code_rapide`), l'environnement l'exécute. Mesure du 30 octobre (60
tâches du dev v2, 4 ouvriers) : total médiane 5,01 ms, **p95 8,3 ms**.

**Ce qui fait le p95** (les 136 pas au-dessus du p95 de cette mesure, contre les 2 569 autres) : ce sont surtout des `lire` (62) et des
`ouvrir_sous_tâche` (43) — des pas où la fenêtre change de nœud ; l'état du pilote y coûte **4,7 ms** (1,3 ailleurs) et le réseau 4,6
(2,2), pour 5,5 décisions (4,1). Profil d'une boucle fermée dans un seul processus (12 tâches du dev, 994 pas, cProfile) : dans
`agir_rapide` (11,1 ms par pas sous le profileur), `Etat.__init__` 4,0 ms dont `ligne_de_noeud` 2,9 (19 lignes refaites par pas, qui
appellent `env.parties` 8 fois par pas : 2,7 ms), `sortes_permises` 1,9 ms (la première décision de chacune des 15 sortes), le réseau
(`pas` 1,8 + `scorer` 2,2) ~4 ms. **Le levier du p95 est l'état du pilote (Python, `code_etat.py`), pas le nombre d'appels du réseau.**

**La fusion des appels du réseau** (proposée pour `code_rapide.py`, non appliquée ; prototype mesuré par substitution à l'exécution) :

1. `_norme` : `torch.layer_norm(x, (d,), None, None, eps, False)` au lieu de `F.layer_norm` (son enveloppe Python) — même noyau ;
2. `_gelu` : `torch._C._nn.gelu` au lieu de `F.gelu` — même noyau ;
3. `PasNumpy._vecteurs` : `np.minimum(np.maximum(rang, 0), RANGS - 1)` au lieu de `np.clip` (l'enveloppe Python `_clip`, ~18 µs) ;
4. `PasNumpy.requete` pour une seule décision (P = 1, le cas courant) : ni masque ni `np.tril`.

Mesures : **0 décision différente au bit près** (scores et vecteurs) sur 6 873 décisions de 2 000 pas du dev v2 ; boucle fermée sur 60
tâches du dev, deux fois avec et deux fois sans, en alternance : **0 trajectoire différente** (3 104 pas, 58 / 60 chaque fois). Le gain :
réseau seul, temps processeur du fil, 6 tours alternés sur 2 000 pas, machine à une charge de 80 à 140 (d'autres chantiers) : médiane
3 100 → 3 027 µs (−2,4 %), p95 7 120 → 6 757 (−5 %) ; en temps réel, sur une machine à charge 25 à 45 : médiane 3 503 → 3 243 µs
(−7 %) ; **machine calme (charge 14), 6 tours alternés sur 2 000 pas : médiane 1 794 → 1 686 µs (−6 %), p95 3 832 → 3 504 (−8,6 %),
moyenne 2 034 → 1 901 (−6,5 %)** (un second banc, 4 tours sur 1 000 pas : −5,3 % / −7,0 % / −5,7 %). En boucle fermée la charge (33 à 130 pendant les quatre passes) domine tout : le total y varie de 5,9 à 15,2 ms d'une passe à
l'autre ; le rapport réseau / fenêtre-et-masque (qui retire la charge commune) passe de 1,80 et 1,59 (sans) à 1,75 et 1,40 (avec).
**Conclusion : la fusion à nombres identiques ôte 6 à 9 % du réseau, soit 2 à 4 % du pas (le réseau est ~40 % du pas) ; elle ne règle pas le p95.**
Fusionner davantage (la norme, l'attention et le GELU écrits autrement, un encodeur d'une couche) change les nombres au dernier chiffre
ou le modèle, donc des trajectoires : hors de la consigne.

**Propositions pour le p95** (dans `code_etat.py`, non appliquées) : garder la ligne entière d'un nœud tant que ni la version (ses
parties) ni la vue (son rôle et son rang dans le nœud en cours) n'ont changé, au lieu de la refaire chaque pas (19 lignes, 8 lectures
`env.parties` par pas) ; calculer la première décision d'une sorte seulement quand le masque la permet et qu'elle n'est pas triviale.

## 7. Ce qui reste

1. **Reporter les correctifs** dans `code_boucle.py` (vecteur du choix précédent, et la trace du tirage avec tous les candidats de la clé),
   `code_etat.py` (masque : un nœud déjà placé n'est plus une cible) — puis retirer `code_correcteur.appliquer_correctifs` ; d'ici là,
   toute boucle fermée du pilote sur le code doit passer par `python -m pilote.code_correcteur boucle --correctifs precedent,masque --`.
2. **La faute** : les deux traits (§4) — démonstrations et entraînement à refaire ; au-delà, les 34 échecs partagés avec le solveur
   demandent une autre recherche (plus de 8 fonctions, un choix parmi les corrections équivalentes), dans `poc/reflexion/`.
3. **Le renforcement** : pas de gain démontré sur trois graines (+2 ± 2,6) ; plus de graines, plus d'itérations, ou plus de tâches de
   faute avant de le garder dans la chaîne.
4. **Le p95** : la ligne d'un nœud gardée tant que sa version et sa vue n'ont pas changé (`code_etat.py`) ; la fusion du réseau (§6).
5. **Le juge** : sur v1, `meme_programme` passe le juge avec un argument en trop (§2.6) — le contrôle d'un appel mis à jour ne compare
   pas ses arguments à ceux d'origine.
6. **Les pas aux cibles non accordées** du renforcement (0 à 1 161 par itération) : ce sont les épisodes arrêtés par une exception (un
   appel de `choisir` sans pas enregistré) ; leurs pas reprennent alors la cible seule du choix. À aligner par épisode si on renforce plus.

## 8. Commits (dépôt Cortex)

369a691 (cause, correctifs, tests) · f2f73c9 (preuve v1 / v2) · 012a5fd (la réussite fausse du juge) · 6c8747d (§4 faute) · 4e47c03,
5adce8a (PLAN-REFLEXION §15.7, §15.8) · 2c9c4c7 (§5) · 21e20a5 (protocole des graines) · 4477679, 3163819, fbdbd3e (p95, §15.9) ·
9f82daf (perte du renforcement sur la clé tirée, test) · cc07d06, 61f6eb4, 8cc8b8a (essai écarté, arrêt pour la mémoire, file) ·
fe1842d, 823d7eb (graines 1 et 0) · et le commit de ce rapport final.

Fichiers : `poc/pilote/code_correcteur.py` (correctifs, sous-programme `boucle`), `poc/pilote/code_renforcer.py` (`--correctifs`, cibles de la
clé tirée), `poc/tests/test_pilote_code_correctifs.py` (4 tests). Modèles : `poc/data/modeles/pilote-code-v2oc-02m-graine2.pt`,
`pilote-code-graines-v2ocr-02m-graine{0,1,2}.pt`. Mesures : `poc/data/mesures/pilote.code-graines-*` (boucles des graines, journaux de
renforcement, vitesse), `pilote.code-2m{,c}.boucle-{precedent,masque,precedent-masque}.dev-test.*`,
`pilote.code-v2ocr-02m.boucle-precedent{,-masque}.dev-test.*`.
