# PLAN-REFLEXION §26 : le réessai filtré par les tests sur les vrais commits (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, repris le 2 novembre à 18 h après un premier agent arrêté par une limite d'usage (son module non commité,
`poc/pilote/code_kessais.py`, est repris presque tel quel : la borne, les K essais, le filtre, le juge ; corrigé : un argument `tmp=` que
`code_commits.pytest_du_commit` n'a pas). Périmètre : `poc/pilote/code_kessais.py`, `poc/pilote/code_critique.py` (neufs),
`poc/tests/test_pilote_kessais.py`, ce rapport, `docs/PLAN-REFLEXION.md` §26, `docs/PLAN-INTELLIGENCE.md` §6. Ressources : 6 ouvriers,
`poc/lancer.sh` ; machine partagée (charge 8 à 11 au départ, une chaîne P5 tourne dans le dépôt principal).

**De quoi on parle.** Le pilote à graphe corrigé (`pilote-commits-graphe-c3-g2m.pt`, 2,30 M paramètres ; `-c3-g04m.pt`, 0,50 M ; rapport
`2026-11-02-plan-fusion-f2-corrections.md`) joue un commit réel fichier par fichier : il lit le message (« Change version number to '1.0.3' »),
ouvre le fichier d'avant dans takalaya et écrit des opérations (`lire`, `copier`, `remplacer`…) dans une version. Il va au bon endroit 80 à 90
fois sur 100 mais écrit une valeur fausse : sur les 100 commits de Cortex, 0 pytest vert sur 84 et 0 arbre identique sur 100. L'idée de
l'utilisateur : le dépôt a un **filtre exact**, ses tests ; takalaya sait ouvrir **K versions** (une version = une pile d'opérations posée sur
le fichier d'avant, ouverte en 0,1 ms et jetée en 0,01 ms, P4 §5). Donc : tirer K trajectoires différentes du pilote (au lieu de toujours
prendre son choix le plus probable), chacune dans sa version, passer chaque fichier rendu au filtre, garder la première qui passe.

Les mots employés plus bas :
- une **trajectoire tirée à température T** : à chaque décision, le pilote donne un score à chaque candidat ; au lieu de prendre le meilleur,
  on tire un candidat avec la probabilité softmax(score / T). T = 0,5 tire presque toujours le meilleur ; T = 1,0 suit la probabilité du réseau.
  Chaque essai i a sa graine (id du fichier, « tirage », i) : rejouable.
- une **valeur neuve** : un texte qu'un commit écrit dans un nœud qu'il crée — le `nom` d'une variable, le `texte` d'un littéral, le `module`
  d'un import (`code_texte.valeurs_neuves`). Exemple : « Change version number to '1.0.3' » crée le littéral `'1.0.3'`.
- le **filtre** : pour un fichier de Cortex, pytest du commit avec ce fichier rendu et les AUTRES fichiers modifiés du commit à leur texte
  d'après (sans cela, 78 des 84 commits à tests ayant plusieurs fichiers, le filtre d'un fichier seul serait rouge par construction) ; pour
  CommitPackFT, **il n'y a pas de tests** : le filtre est « le fichier compile et diffère du fichier d'avant », bien plus faible.
- le **juge** (jamais vu par le filtre) : l'arbre `ast` du fichier gardé est celui du vrai fichier d'après (« arbre identique ») ; pour un
  commit de Cortex, pytest avec TOUS ses fichiers gardés posés ensemble ET tous les arbres identiques.
- une **coïncidence** : filtre vert, arbre faux (les tests passent mais le fichier n'est pas celui du commit).
- le **filtre aveugle** d'un fichier : pytest est déjà vert avec le fichier d'avant inchangé (les tests du commit ne regardent pas ce fichier) :
  là le filtre ne sépare rien.

## 0. Chiffres bruts

Les termes (borne, filtre, juge, coïncidence, filtre aveugle, règle log-probabilité, critique) sont définis plus haut et en §1 à §3.

- **Plafond (la borne, §1)** : Cortex **7 fichiers couverts sur 331, 0 commit sur 100** ; CommitPackFT ≤ 40 opérations **561 / 1 928** (522 / 1 852
  non triviaux) ; CommitPackFT simples 420 / 420 par construction (dev 102, test 318).
- **Cortex, K essais filtrés par pytest (§2.2 ; `g2m` T = 0,7 et 1,0, `g04m` T = 0,7) : pytest vert 0 / 84 et arbre identique 0 / 100 à K = 1, 2,
  4, 8, pour les trois mesures.** Essai non trivial juste parmi les 8 : 0 (7 944 essais). Filtre vert (fichiers) 96 → 114 de K = 1 à K = 8
  (`g2m` T = 0,7) : **toutes des coïncidences, toutes dans les 114 fichiers à filtre aveugle.** Coût : 23 à 26 s par fichier en médiane,
  2 218 à 2 380 pytest du filtre par mesure, 30 à 33 min par mesure (6 ouvriers).
- **CommitPackFT ≤ 40 opérations, non triviaux justes (arbre identique), `g2m`, dev + test (§2.3, §2.4)** — filtre « compile et diffère »
  (pas de tests) : 6 à tout K, à T = 0,5 / 0,7 / 1,0 (5 / 6 / 6) ; **règle filtre + plus forte log-probabilité : T = 0 (sans tirage) 5 → K = 8
  T = 0,7 : 11** (T = 1,0 : 11, T = 0,5 : 8) ; **filtre parfait (un essai juste parmi K) : 6 → 8 → 12 → 18 (T = 0,7)**, 15 (T = 1,0), 16 (T = 0,5).
  Coïncidences du filtre « compile » à K = 8 : 1 912 sur 1 923 verts. `g04m` : 1 (T = 0) → 4 (règle, K = 8) → 7 (parfait).
- **CommitPackFT simples, test (318) : `g2m` 0 (K = 1) → 0 (filtre, K = 8) → 1 (règle) → 3 (parfait)** ; `g04m` 1 → 1 → 1 → 3.
- **Critique appris (§3, 7 041 paramètres)** : CommitPackFT test, mesure `g2m` T = 0,7 : critique 4 (5 avec les externes) contre règle 5, filtre 1,
  parfait 10 ; aire ROC 0,91 (0,93) ; précision 7,5 % (8,3 %) au seuil du dev, rappel 27,5 % (32,5 %) ; dev : précision 70 %, rappel 93 %
  (15 positifs). Cortex test : aire ROC 0,67, précision 38,6 %, rappel 82,5 %. **Pytest évités à K = 8 pour le même nombre de verts : 0 par
  l'ordre (2 068 → 2 070) ; en garde au seuil du dev, 2 068 → 1 489 (−28 %) pour 164 verts sur 165 — des coïncidences.**
- **Lecture (§4)** : le réessai gagne là où la valeur est visible et le tirage ne la prenait pas d'abord (`4f903a6` `INFO`, `cea8c10` `'0.2.1'`) ;
  il ne peut rien sur 1 330 / 1 852 fichiers de CommitPackFT et 324 / 331 de Cortex (une valeur neuve hors des origines pointables ;
  `78497a5` : `'bin/fuel-download'`, composée de `bin/` et du mot `fuel-download`).

## 1. Pas 1 — la borne

### 1.1 — Ce qu'on compte, sur un cas

Le réessai ne peut que CHOISIR entre des valeurs que le pilote sait pointer ; une valeur que le pilote devrait écrire lettre à lettre (une
chaîne neuve, un nom neuf) ne sortira pas d'un tirage. Le pilote typé (`code_typee.ConstructeurTypee`) pointe une valeur parmi ces origines :
les mots du message, les identifiants et les littéraux du fichier d'avant (sa portée et ses valeurs), les noms natifs (`len`, `None`), un
attribut d'un module de la bibliothèque standard que le fichier importe (`dir(logging)` → `getLogger`), un module connu cité dans le message.
Un fichier est **couvert** quand TOUTES ses valeurs neuves viennent de ces origines : c'est le plafond du réessai.

Cas couvert : `commit:fb7d096:poc/jeux/generer.py`, message « Lecteurs : le rôle « temps » devient « moment » (compose, editabilite, … » —
3 valeurs neuves, toutes le mot `moment` du message. Cas non couvert, à une seule valeur près : `commit:634575c:poc/tests/test_dates.py`
(« Extracteur, troisième campagne : couverture stricte 66,5 → 7… ») — la valeur neuve `"moment"` est une chaîne que ni le message ni le
fichier d'avant ne portent. Sur CommitPackFT : `commit:78497a5:setup.py` (« Add fuel-download to installed scripts ») — la valeur
`'bin/fuel-download'` n'est pas un mot du message (le mot est `fuel-download`, sans `bin/` ni guillemets) : non couvert.

La borne compte toute valeur présente dans le fichier d'avant comme pointable ; le pilote, lui, ne propose à une clé que les valeurs des nœuds
du même type (`origine:fichier`) et les symboles visibles depuis le calque (`origine:portée`) : la borne est donc un majorant.

### 1.2 — Les chiffres (`poc/data/mesures/pilote.kessais-borne.json`, 22 s)

- **Cortex, 331 fichiers modifiés de 100 commits : 7 fichiers couverts (dev 5 / 172, test 2 / 159), dont 1 sans valeur neuve ; 0 commit
  dont tous les fichiers sont couverts.** Les commits de Cortex sont gros : 62 290 valeurs neuves, 188 par fichier ; 37 288 viennent du fichier
  d'avant, 3 100 du message, 311 des natifs, 153 de la bibliothèque, **21 438 d'aucune origine (34 %)**. Les valeurs manquantes (les 12
  premières de chaque fichier, 3 248 lues) : noms de variables neufs 1 054, littéraux (chaînes, docstrings) 1 037, noms de fonctions neuves
  492, attributs 221, commentaires 275. 16 fichiers n'ont qu'une valeur manquante (une docstring ou un commentaire neuf dans 13 cas).
  **Conséquence : sur Cortex, le réessai ne peut rendre « arbre identique » qu'au plus 7 fichiers et aucun commit entier ; un pytest vert ne
  peut venir que d'une coïncidence (tests qui ne regardent pas la valeur) ; et pytest n'est vert avec les VRAIS textes d'après que pour
  54 commits sur 84 (le plafond du protocole, `pilote.commits-cortex.plafond.dev-test.json`).**
- **CommitPackFT, fichiers simples (toutes les valeurs neuves sont un mot du message ou un identifiant / littéral du fichier d'avant, et
  l'arbre change ; critère du témoin `temoin.mesurer_taches.classer_fichier`) : dev 102, test 318 — couverts par construction (420 / 420),
  dont 174 sans valeur neuve (des lignes retirées ou déplacées).** Le rapport du témoin en comptait 310 au test : 318 ici parce que le
  sous-ensemble est recalculé sur les fichiers que le pilote sait rejouer (le témoin gardait ceux que tous ses systèmes avaient mesurés).
- **CommitPackFT ≤ 40 opérations (le jeu des boucles c3 : dev 544, test 1 384) : 561 / 1 928 couverts (29,1 % ; dev 153, test 408), dont
  208 sans valeur neuve ; 534 fichiers à une seule valeur manquante.** 8 493 valeurs neuves : fichier 2 568, message 1 123, natif 206,
  bibliothèque 78, aucune 4 518 (53 %). Les manquantes : littéraux 1 736 (`'bin/fuel-download'`, `1168706`, `'templates/*.html'`), noms
  914, attributs 499, commentaires 267, modules importés 160 + 207.

## 2. Pas 2 — K essais filtrés

### 2.1 — Ce qui est joué, sur un cas

Pour un fichier, `code_kessais.jouer` construit le monde du fichier d'avant (`code_commits.monde_de_la_tache`), puis pour i = 0 … K − 1 :
ouvre la version `branche(env, i)`, joue une trajectoire du pilote dont chaque choix est tiré à la température T (graine (id, « tirage », i)),
rend le fichier, le juge, le filtre. Chaque essai tourne dans un **processus fils** tué au-delà de 90 s (un pas de l'environnement peut ne
jamais rendre la main : au premier lancement, quatre fichiers sont restés bloqués 20 à 57 min malgré une borne de 200 pas et de 60 s, la
borne de temps n'étant lue qu'entre deux pas). Les K essais sont tous joués et tous filtrés ; « K = k » se lit sur la même mesure : l'essai
gardé est le premier des k premiers dont le filtre est vert, sinon l'essai 0. Bornes : 200 pas par essai (les fichiers justes des boucles c3
non triviaux tenaient en 8 à 75 pas), 60 s.

Cas : `commit:c744608:poc/ingestion/regles/lieux.py` (« Entités : alias de sortie du titre ; chaînes de lieux et noms sans titre retirés »),
`g2m`, T = 0,7. Les huit essais : (0) `copier #4839 -élément#41` puis `remplacer` — retire un élément d'une liste ; (2) copie quatre chaînes
fabriquées (`"4.4.0.4.2.1.4.4"`, `"u.s.2"`…) ; (3) `copier #4878 texte="conjalias"` ; (5) `"countycha"` ; (6) renomme un nom en `Dsel` ;
(1, 4, 7) 200 pas de créations. Filtre (pytest du commit) : vert pour 0, 2, 3, 5 ; rouge pour 1, 4, 6, 7. Mais le **filtre aveugle** est vert :
avec le fichier d'avant inchangé, pytest passe déjà. Les tests du commit ne lisent pas ce fichier ; le vert des essais 0, 2, 3, 5 ne dit rien
de leur justesse. Aucun des huit n'a l'arbre du vrai fichier d'après.

### 2.2 — Cortex, `g2m`, T = 0,7, K = 8 (`pilote.kessais-commits-graphe-c3-g2m.cortex.k8-t0.7.dev-test.json`, 33 min)

331 fichiers (dev 172, test 159), 309 avec pytest, 2 648 essais, 0 exclu, 0 tué. **Pour 114 des 309 fichiers, le filtre est aveugle**
(pytest vert avec le fichier d'avant inchangé).

- **Arbre identique (fichiers) : 0 à K = 1, 2, 4, 8.** Non trivial parmi les 8 essais, même avec un filtre parfait : **0** (les 2 fichiers où un
  essai a l'arbre d'après sont des fichiers triviaux, des commits de commentaires : `catalogue_jeux.py` 1172b1e, `lecteur_paragraphe.py`
  cb6e27f).
- **Filtre vert (fichiers) : 96 à K = 1, 112 à K = 2, 112 à K = 4, 114 à K = 8 — toutes des coïncidences, et toutes dans des fichiers à
  filtre aveugle (coïncidences hors filtre aveugle : 0 à tout K).** Ce que le réessai gagne : 18 fichiers où l'essai 0 cassait un test qui
  passait avec le fichier d'avant, et où un autre essai casse moins. Il répare des dégâts, il n'écrit pas le commit.
- **Commits (le juge : tous les fichiers gardés posés ensemble) : pytest vert 0 / 84, arbre identique 0 / 100, à K = 1, 2, 4, 8** (98 pytest du
  juge). C'est ce que la borne annonçait (0 commit couvert ; 7 fichiers couverts, dont les 3 de fb7d096 : « le rôle « temps » devient
  « moment » » — les essais y écrivent `nom=chetched`, `"\"generer)/r\""`, `renommer … _occurrences` ; aucun n'écrit `moment` à la place de
  `temps`).
- Coût : 22 à 24 s par fichier en médiane (p95 71 s ; jeu 0,6 s par essai, filtre 0,7 s, p95 6,6 s) ; **2 380 pytest du filtre** (après
  dédoublonnage des textes identiques par fichier), 1 877 essais joués si l'on s'arrête au premier vert à K = 8. Pas par essai : médiane 23,
  p95 200 (la borne). Ne compile pas : 24 fichiers à K = 1, 14 à K = 8 (le filtre écarte les essais qui ne compilent pas).

- **Les deux autres mesures sur Cortex disent la même chose.** `g2m` T = 1,0 (32 min) : filtre vert 96 → 108 → 113 → 114 fichiers (K = 1, 2,
  4, 8), toutes des coïncidences dans des fichiers à filtre aveugle ; essai non trivial juste parmi 8 : 0 ; commits 0 / 84 pytest, 0 / 100
  arbre ; 2 248 pytest du filtre. `g04m` T = 0,7 (30 min) : filtre vert 86 → 103 → 107 → 113, mêmes zéros, 2 218 pytest.

**Lecture.** Sur Cortex, le réessai ne trouve rien parce qu'il n'y a rien à trouver dans ce que le pilote tire : pas un essai non trivial juste
sur 2 648. Et le filtre exact n'est exact que sur les fichiers que les tests regardent (195 / 309) : là, 0 vert à tout K.

### 2.3 — CommitPackFT ≤ 40 opérations, `g2m`, T = 0,7, K = 8 (`pilote.kessais-commits-graphe-c3-g2m.commitpackft.k8-t0.7.dev-test.json`, 60 min)

1 928 fichiers (dev 544, test 1 384), dont 1 852 non triviaux ; 15 424 essais, 0 exclu, 0 tué au délai du fichier. **Pas de tests : le filtre
est « compile et diffère de l'avant ».** Lecture par `code_kessais --relire` (`….lecture.json`).

Un cas d'abord, `commit:cea8c10:setup.py`, « Increment version to 0.2.1 (unreleased) for all further changes. » (vrai changement :
`version='0.2'` → `version='0.2.1'`). Les huit essais, avec la log-probabilité de la trajectoire (somme des log-probabilités des décisions
tirées) : (0) −15,5, écrit `'0.1.0'` dans `version` et change une ligne de classifieurs ; (1) −29,7, `'0.2)'` ; (2) −3,0, `'0.1'` ; (3) −2,7 et
(5) −2,7, recopient `'0.2'` (rendu = avant) ; (4) −23,2, change une dépendance ; **(6) −4,9, `copier #2258 texte='0.2.1'` → arbre identique** ;
(7) −4,4, `'0.2.2'`. Six essais passent le filtre (0, 1, 2, 4, 6, 7) : le filtre garde l'essai 0, faux. Le bon essai est le 7ᵉ tiré et le
3ᵉ par la log-probabilité. Un autre cas, `commit:4f903a6:ghtools/command/__init__.py`, « Change default loglevel to INFO »
(`logging.WARN` → `logging.INFO`) : l'essai 2 (−6,7) écrit `copier #2286 nom=INFO`, juste ; les essais 3, 4, 6, 7 (−2,6 à −57,7) ne changent
rien ou recopient ; 0 et 1 cassent la ligne `basicConfig` ou ajoutent `import default`. Le filtre garde l'essai 0 (il compile et diffère).

| K | 1 | 2 | 4 | 8 |
|---|---|---|---|---|
| arbre identique non trivial, essai gardé par le filtre (dev · test) | 5 · 1 = **6** | 6 | 6 | **6** |
| un essai non trivial juste parmi les K (filtre parfait) | **6** | 8 | 12 | **18** (dev 9, test 9) |
| … dont l'essai 0 est faux (ce que le réessai gagnerait) | 0 | 2 | 6 | **12** |
| filtre vert (fichiers) / coïncidences (vert, arbre faux) | 1 442 / 1 432 | 1 759 / 1 748 | 1 901 / 1 890 | 1 923 / 1 912 |
| ne compile pas (essai gardé) | 186 | 76 | 14 | 5 |
| essais joués jusqu'au premier vert | 1 928 | 2 414 | 2 651 | 2 708 |

- **Le filtre « compile » ne sépare rien** : il est vert pour 1 442 essais 0 sur 1 928, et le fichier gardé reste 6 fois juste à tout K (il
  rattrape les essais qui ne compilent pas : 186 → 5, rien d'autre).
- **Avec un filtre exact, K = 8 triple les justes non triviaux : 6 → 18.** 15 des 18 sont des fichiers couverts par la borne ; 3 sont hors de la
  borne (la borne ne compte pas `False` comme natif, ni la composition de deux mots : `87753b0 settings/const.py` « Disable pool generation by
  default », `8e5854e`, `779bc37`). Les 18 : 11 numéros de version (dont `8e5854e` `"0.0.6"` → `"0.0.8"`, nombre absent du message — « Bring
  __VERSION__ inline with latest tag » : trouvé par le tirage, pas par la lecture), 4 valeurs dictées par le message (`INFO`, `False`,
  `MAX_FLIGHTS = 10`, `'mpi4py'` ajouté à `install_requires`), 3 retraits (l'élément `'argparse'`, une classe, un bloc de migration).
- **Où il ne peut rien : 1 330 des 1 852 fichiers non triviaux ne sont pas couverts par la borne** (une valeur neuve hors des origines
  pointables) ; 522 sont couverts, et le réessai à K = 8 en rend 15 justes (2,9 %).
- Rang du premier essai juste par la log-probabilité, parmi les 8 : 0 pour 7 fichiers, 1 pour 6, 2 à 5 pour 5 — le réseau sait déjà
  souvent que c'est le bon ; c'est le tirage dans l'ordre qui le perd (le critique, §3).
- Coût : 5,1 s par fichier en médiane (p95 62 s), 0,3 s par essai (médiane ; p95 3,2 s), pas par essai médiane 20.

### 2.4 — Une règle sans apprentissage : le filtre, puis la plus forte log-probabilité

Le réseau a déjà une note pour chaque essai : la log-probabilité de sa trajectoire. Règle (`code_kessais.garde_log_proba`) : parmi les essais
que le filtre laisse passer, garder celui dont la trajectoire est la plus probable. Sur `cea8c10` elle garde l'essai 2 (−3,0, `'0.1'`, faux) ;
sur `4f903a6` elle garde l'essai 2 (−6,7, `INFO`, juste : les essais plus probables ne changent rien et sont écartés par « diffère »).

Fichiers non triviaux justes (arbre identique), CommitPackFT ≤ 40 opérations, `g2m` (dev 523 + test 1 329 = 1 852 non triviaux) :

| mesure | K = 1 | K = 2 | K = 4 | K = 8 |
|---|---|---|---|---|
| T = 0 (le choix le plus probable, sans tirage ; témoin) | **5** (4 + 1) | — | — | — |
| T = 0,7 — filtre « compile et diffère », premier vert | 6 | 6 | 6 | 6 |
| T = 0,7 — filtre puis plus forte log-probabilité | 6 | 7 | 10 | **11** (6 + 5) |
| T = 0,7 — filtre parfait (un essai juste parmi les K) | 6 | 8 | 12 | **18** (8 + 10) |
| T = 1,0 — filtre, premier vert | 6 | 6 | 6 | 6 |
| T = 1,0 — filtre puis log-probabilité | 6 | 6 | 7 | **11** (6 + 5) |
| T = 1,0 — filtre parfait | 6 | 7 | 11 | **15** (8 + 7) |
| T = 0,5 — filtre, premier vert | 5 | 5 | 5 | 5 |
| T = 0,5 — filtre puis log-probabilité | 5 | 5 | 7 | **8** (4 + 4) |
| T = 0,5 — filtre parfait | 5 | 6 | 9 | **16** (8 + 8) |
| `g04m` (0,50 M), T = 0 (témoin) | **1** | — | — | — |
| `g04m`, T = 0,7 — filtre, premier vert | 2 | 2 | 2 | 2 |
| `g04m`, T = 0,7 — filtre puis log-probabilité | 2 | 3 | 3 | **4** |
| `g04m`, T = 0,7 — filtre parfait | 2 | 3 | 4 | **7** (3 + 4) |

- **Sans aucun test, K = 8 et la règle log-probabilité doublent les justes non triviaux : 5 (T = 0) → 11.** Le filtre parfait en donnerait 18
  (T = 0,7) ou 15 (T = 1,0) : la règle prend 11 des 18.
- T = 1,0 tire plus large mais pas mieux : 15 justes parmi 8 contre 18 à T = 0,7 ; essais joués jusqu'au premier vert 2 794 contre 2 558.
  T = 0,5 tire trop serré : 16 au filtre parfait, mais la règle n'en garde que 8 (cause non lue).
  **T = 0,7 est la meilleure des trois pour les deux mesures.**
- Le petit pilote (`g04m`, 0,50 M) : 1 juste au choix le plus probable, 4 à la règle à K = 8, 7 au filtre parfait — la même forme, à un
  tiers de la hauteur du `g2m`.

**Les fichiers « simples » de CommitPackFT (dev 102, test 318 ; toutes les valeurs neuves dans le message ou le fichier d'avant ; `g2m`,
T = 0,7)** : justes non triviaux au test **0 à K = 1, 0 au filtre à K = 8, 1 à la règle log-probabilité, 3 au filtre parfait** ; au dev 3 / 3 / 3 / 3.
Simple ne veut pas dire facile : 126 des 318 n'ont aucune valeur neuve (des lignes retirées ou déplacées, que le pilote ne sait pas désigner),
et une valeur « du fichier » reste à choisir parmi tous les identifiants et littéraux du fichier.

Le `g04m` sur les simples : test 1 → 1 (filtre) → 1 (règle) → 3 (filtre parfait) à K = 8 ; dev 0 / 0 / 1 / 2.

**Cortex, règle log-probabilité** : 0 à tout K (il n'y a pas d'essai juste à choisir).

## 3. Pas 3 — le critique appris (`poc/pilote/code_critique.py`)

### 3.1 — Ce qui est construit

Un **critique** note chaque essai sans l'exécuter, pour essayer d'abord (ou seulement) les mieux notés. Ses 43 traits, en trois groupes (détail
et exemples dans l'en-tête du module) : le RENDU lu contre le fichier d'avant et le message (compile, diffère, lignes et fonctions changées,
jetons neufs et part d'entre eux qui sont un mot du message) ; la TRAJECTOIRE (pas, comptes des sortes jouées, verdict, refus) ; le TIRAGE
(log-probabilité somme / moyenne / minimum, et l'accord des K essais : part des K qui rendent le même texte ou le même arbre — sur `cea8c10`,
le texte `'0.2'` recopié par 2 essais sur 8 a un accord de 2 / 8). Réseau : 43 → 64 → 64 → 1, **7 041 paramètres**, processeur, 300 passes
sur le lot entier, entropie croisée pondérée.

**L'étiquette.** Cortex : le filtre pytest vert (ce qu'on veut prédire pour éviter des pytest) ; CommitPackFT : l'arbre identique (son filtre ne
dit rien). Les fichiers triviaux sont écartés. **Le partage, par commit** : le côté test du protocole reste le test ; les commits du côté dev sont
coupés par l'empreinte de leur sha, 4 / 5 à l'entraînement et 1 / 5 au dev. Commits : entraînement 450, dev 125, test 1 386 ; `verifier_le_partage`
contrôle qu'aucun commit n'est de deux côtés (0 fuite). Données : les 8 mesures K = 8 du pas 2 (73 880 essais) ; variante « externes » avec les
boucles c1–c3 au choix le plus probable (Cortex et CommitPackFT) et les 1 040 tâches de P5 (`pilote.essais-g04m`) — 2 826 exemples de plus à
l'entraînement. Sorties `poc/data/mesures/pilote.kessais-critique{,-externes}.json`, modèles `poc/data/modeles/pilote-kessais-critique{,-externes}.pt`.

### 3.2 — Les mesures

Sur CommitPackFT, le critique choisit l'essai à garder (le filtre « compile » ne sépare rien). Au test, pour la mesure `g2m` T = 0,7 (1 329
fichiers non triviaux, 10 ont un essai juste parmi 8) : **filtre seul 1, critique 4 (5 avec les externes), règle log-probabilité 5, filtre
parfait 10.** Sur toutes les mesures du test ensemble (5 952 fichiers × mesure, 35 avec un essai juste) : filtre 7, critique 15, règle 18,
parfait 35. Aire sous la courbe ROC des essais au test : 0,91 (0,93 avec les externes) ; au seuil choisi sur le dev, précision 7,5 % (8,3 %),
rappel 27,5 % (32,5 %) — 40 essais justes sur 47 616. Au dev (474 fichiers × mesure, 4 avec un essai juste) : filtre 2, critique 3, règle 3,
parfait 4 ; précision 70 %, rappel 93 % (15 essais positifs : trop peu pour un chiffre stable). **Le critique ne bat pas la règle
log-probabilité** : ce qu'il sait d'utile, le réseau du pilote le sait déjà.

Sur Cortex, l'étiquette (filtre vert) est presque toujours une coïncidence de fichier aveugle (§2.2). Le critique la prédit mal : aire ROC
0,67 au test, précision 38,6 %, rappel 82,5 % (1 134 positifs sur 3 768 essais). **Pytest évités pour le même nombre de verts à K = 8** (test,
les trois mesures Cortex, 441 fichiers × mesure, 165 verts) :
- en changeant seulement l'ORDRE (le mieux noté d'abord, jusqu'au premier vert) : 2 068 pytest dans l'ordre des tirages, 2 070 dans l'ordre
  du critique — **0 évité** : 1 894 des 2 068 pytest sont dépensés sur des fichiers qui n'ont aucun vert, où l'ordre ne change rien ;
- en GARDE (un essai noté sous le seuil n'est pas testé ; seuil = le plus haut qui garde tous les verts du dev) : **1 489 pytest au lieu de
  2 068 (−28 %), 164 verts sur 165** ; avec les externes : 1 697 (−18 %), 164. Mesure `g2m` T = 0,7 seule : 560 au lieu de 736 (−24 %), 55 / 55.
- Ces verts sont tous des coïncidences : la garde économise des pytest sur des réponses qui ne sont pas le commit.

## 4. Lecture

**Où le réessai gagne : la valeur est visible, le tirage ne la prend pas d'abord.** Le cas `commit:4f903a6:ghtools/command/__init__.py`,
« Change default loglevel to INFO » : avant `_log_level_default = logging.WARN`, après `logging.INFO`. Au choix le plus probable (T = 0), le pilote
rend le fichier inchangé ; l'essai 0 tiré à T = 0,7 écrit `logging.basicConfig(1)` (faux). Avec K = 8 à T = 0,7 : l'essai 2 joue `lire #2248`, `lire #2287 valeur`, `copier $1 #2286 nom=INFO`,
`remplacer #2286 $1` — 9 pas, arbre identique, log-probabilité −6,7 ; les essais 3, 4, 6, 7 (−2,6 à −57,7) recopient la valeur en place, le
filtre « diffère » les écarte ; la règle log-probabilité garde l'essai 2. `INFO` est un mot du message : la borne le compte couvert. Même
forme pour `cea8c10 setup.py` (« Increment version to 0.2.1 ») : l'essai 6 écrit `'0.2.1'`, juste, mais l'essai 2 (`'0.1'`, −3,0) est plus
probable : seul un filtre exact (des tests qui lisent la version) le garderait. Sur CommitPackFT ≤ 40, le réessai à K = 8 trouve 18 fichiers
justes non triviaux (5 au choix le plus probable, sans tirage) ; dans 12 de ces 18, l'essai 0 est faux.

**Où il ne peut rien : la valeur n'est pas parmi ce que le pilote pointe.** Le cas `commit:78497a5:setup.py`, « Add fuel-download to installed
scripts » : `scripts=['bin/fuel-convert']` → `scripts=['bin/fuel-convert', 'bin/fuel-download']`. Sept des huit essais vont au bon endroit
(la liste `scripts`), l'essai 7 ajoute même un second élément ; les valeurs écrites sont `'bin/fuel-con>=1.0.0'`, `'Universite de
Mdownload.fuel'`, `'Programming Language :: Python :: 3.8'`, `'Develop'`. La valeur `'bin/fuel-download'` est la composition de `bin/` (du
fichier) et de `fuel-download` (du message) : ni l'un ni l'autre ne se pointe tel quel, et le texte libre lettre à lettre ne l'a jamais écrite.
**Comptes : 1 330 des 1 852 fichiers non triviaux de CommitPackFT ≤ 40 (72 %) et 324 des 331 fichiers de Cortex (98 % ; 100 / 100 commits)
ont au moins une valeur neuve hors des origines pointables** — 21 438 valeurs sur Cortex (noms de variables et de fonctions neufs, chaînes,
docstrings, commentaires), 4 518 sur CommitPackFT (littéraux 1 736, noms 914, attributs 499).

**Ce que ça dit.** (1) Sur Cortex, le réessai filtré par les tests ne peut rien : 0 essai non trivial juste sur 7 944 joués (trois mesures), 0 commit
couvert par la borne, et le filtre exact n'est vert que là où il est aveugle (114 fichiers). (2) Sur CommitPackFT, le réessai triple ce qu'un
filtre exact garderait (6 → 18) et double ce que la log-probabilité garde sans aucun test (5 → 11) ; le plafond de ce que le pilote sait tirer
(18) reste très loin de la borne (522 fichiers couverts) : sur les fichiers couverts, le pilote ne tire la bonne valeur au bon endroit en 8
essais que 15 fois sur 522. (3) Un critique appris sur ces essais n'apporte rien de plus que la log-probabilité du pilote. Le levier n'est
pas de choisir mieux entre les essais mais d'en produire de justes : la valeur composée (`bin/` + `fuel-download`) et les noms neufs (M1,
P3 / F4).

## 5. Le journal du travail

- 18 h 00 : reprise ; module du premier agent copié ; `tmp=` retiré (l'argument n'existe pas dans `pytest_du_commit`) ; lien `.venv` dans le
  worktree (le juge lance `<dépôt>/.venv/bin/python`).
- 18 h 03 : la borne (§1), 22 s.
- 18 h 05 : essais à blanc (CommitPackFT 12 fichiers K = 2 : 0,7 s par fichier ; Cortex 8 fichiers K = 2 : 1,9 s par fichier, pytest du filtre
  0,4 s — ces commits sont rouges même avec les vrais textes). Ajouts : un cache disque des verdicts pytest partagé entre les mesures
  (`CORTEX_KESSAIS_CACHE`, une clé = commit + textes posés), la log-probabilité de chaque décision tirée (trait du critique, pas 3).
- 18 h 07 : chaîne des mesures lancée (g2m T = 0,7 d'abord ; puis T = 0 K = 1, T = 0,5, T = 1,0 ; puis g04m).
- 18 h 11 : arrêtée et relancée avec 200 pas et 60 s par essai (dans la boucle c3 `g2m` de CommitPackFT, les
  fichiers justes tenaient en 75 pas au plus, sauf 7 arrivés à la borne de 1 502 pas ; une passe à 1 500 pas coûtait 2 h 10 de calcul).
- 19 h 11 : arrêtée de nouveau : quatre ouvriers bloqués 20 à 57 min sur un seul fichier malgré les bornes (un pas qui ne rend pas la main).
  Chaque essai passe dans un processus fils (`os.fork` : l'ouvrier est un processus « démon » qui ne peut pas utiliser `multiprocessing`) tué
  à 90 s. Relancée à 19 h 12, Cortex d'abord.
- 19 h 45 : Cortex `g2m` T = 0,7 lu (§2.2). La chaîne est réduite (19 h 50) : sur Cortex, seulement `g2m` T = 1,0 et `g04m` T = 0,7 en plus ;
  les températures et les témoins T = 0 sur CommitPackFT.
- 20 h 45 : CommitPackFT `g2m` T = 0,7 lu (§2.3) ; `--relire` écrit la lecture croisée avec la borne (`….lecture.json`) ; la règle
  log-probabilité (§2.4).
- 3 novembre, 02 h 12 : chaîne finie (11 mesures). Critique (§3) : trois passes ; la troisième corrige le seuil de garde (pris par fichier
  toutes mesures confondues au lieu de par mesure : il perdait des verts du dev).

## 6. Ce qui n'a pas été fait

- Le filtre de Cortex est `code_commits.pytest_du_commit` (verdict vert / rouge), pas le greffon de P4 qui trace l'erreur en faits : le
  verdict suffit au filtre, la trace n'a pas été lue par le pilote (pas de réparation entre deux essais).
- Les essais ne voient pas les essais précédents (K tirages indépendants, aucune note ni erreur transmise de l'essai i à l'essai i + 1) ; le
  module takalaya de la réflexion (gelé, `b25387d`) n'a pas `fork_version` : chaque essai part d'une version vide à la racine de la tâche.
- Pas de mesure K = 16 ou plus ; pas de températures pour `g04m` hors 0,7 et 0 ; pas de jeu d'entraînement du critique pris côté « train »
  de CommitPackFT (il aurait donné plus de positifs, au prix d'un pilote qui a vu ces fichiers).
- La borne compte une valeur « du fichier » dès qu'elle y apparaît (le pilote ne propose que les valeurs des nœuds de même type) et ne compte
  pas `False` / `True` comme natifs : 3 fichiers justes sont hors de la borne.

## 7. Commits (dépôt Cortex)

9d6d759 (pas 1, module, borne) · 8587ace (essais isolés, critique) · 9178270 (pas 2 Cortex et CommitPackFT, `--relire`) · 754f277 (règle
log-probabilité) · suivants : rapport §2.4, T = 0,5 et `g04m`, critique final, PLAN-REFLEXION §26, PLAN-INTELLIGENCE §6.
