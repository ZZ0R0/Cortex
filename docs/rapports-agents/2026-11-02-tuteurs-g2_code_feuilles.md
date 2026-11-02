# Tuteurs G2 — code, remplir les feuilles (2 novembre 2026, soir)

Agent : G2 de `docs/PLAN-TUTEUR.md` §7 (Opus). Cas du code 6, 7, 10, 21, 24, 26, 28, 29, 30, 32, 36, 37. Aucun réseau entraîné.
Code : `poc/tuteurs/g2_code_feuilles.py` (les tuteurs et la lecture des fichiers), `poc/tuteurs/g2_code_feuilles_banc.py` (comptes, exemples,
mesures) ; tests `poc/tests/test_tuteurs_g2_code_feuilles.py` (12 verts). Mesures : `poc/data/mesures/tuteurs/code-{6,7,10,21,24,26,28,29,30,32,36,37}.json` ;
données : `poc/data/tuteurs/g2_code_feuilles/` (comptes 15 Mo, exemples, `mesures.json`, `mesures-cas6.json`, `unites-train.json`,
`cas-concrets.json`). Rien n'a été modifié dans `takalaya/`, `poc/data/takalaya/`, `poc/tuteurs/__init__.py`, ni chez les autres groupes.

## 0. Ce qui est mesuré, sur un cas

**Une feuille** est un morceau de texte final d'un arbre de code : un nom (`fichier`), un littéral (`"rb"`), un opérateur (`is not`), une
borne (`len(x) - 1`), un nom d'exception (`ValueError`). **Un tuteur** rend, à la place d'une feuille, une liste fermée d'options avec un
score. Cas réel (dev, `selenium/webdriver/common/devtools/v156/network.py` l. 3283) : la comparaison `x ⟨?⟩ None` ; le tuteur 29 rend
`is not` (0,68), `is` (0,64), `==` (0,0016), `!=` (0,0005) — quatre options au lieu des dix opérateurs ; l'attendu est `is not`, au rang 1.

**Couverture à k** : part des exemples où l'attendu est dans les k premières options. Ici l'attendu est au rang 1 : l'exemple compte pour
la couverture à 1, à 5 et à 20. **Taille de la liste** : le nombre d'options (ici 4). **Présent** : l'attendu est quelque part dans la liste.

**Le témoin** est la liste sans le tuteur : ce que la grammaire, le type ou le vocabulaire permettent, rangé sans l'intelligence du tuteur
(décrit cas par cas). Ici : les dix opérateurs rangés par fréquence globale, `in` d'abord ; l'attendu y est au rang 6.

**D'où viennent les exemples, et pourquoi rien ne fuit.** Les fichiers sources des bases takalaya `code-*.rkyv` (stdlib, tiers-1 à 4,
CommitPackFT train) sont lus par `Archive.source` (mmap) ; chacun a un côté fixé par P3 (`data/jeux/trous/preparation.npz`, hachage
du texte) : 98 % train, 1 % dev, 1 % test ; les fichiers de dev / test du témoin CommitPackFT et les talons sont exclus partout. Une même
fonction (`evenements_du_fichier`, module `ast`) lit chaque fichier et rend, par tuteur, des paires (contexte, attendu) ; sur un fichier de
**train**, les paires sont **comptées** ; sur un fichier de **dev** ou de **test**, elles deviennent les **exemples**. Troisième jeu tenu à
part : la base **Cortex** (`code-cortex.rkyv`, le code de `poc/`, 290 fichiers), jamais comptée. Au plus 6 000 exemples par tuteur et par
côté (les plus petits hachages), puis **au plus 30 par fichier** : sans ce plafond, un seul fichier généré (`elasticsearch/dsl/types.py`,
467 fois `if x is not DEFAULT`) faisait 16 % du dev du cas 29. Passe sur le corpus : 47 527 fichiers en 205 s, 2 ouvriers ; 46 582 de
train comptés, 461 de dev, 484 de test lus ; 6 563 fichiers ne s'analysent pas (Python 2 de CommitPackFT). Le cas 6 se mesure sur les
trous de dev / test de P3 (mêmes fichiers de dev / test).

## 1. Les chiffres bruts

Lecture d'une ligne : « 29, dev, 1 529 exemples, 52,7 / 93,0 / 99,9, liste 8, témoin 25,5 / 82,7 / 100 (10) » — sur 1 529 comparaisons de
fichiers de dev, l'opérateur écrit est le premier de la liste du tuteur 52,7 fois sur 100, dans ses 5 premiers 93,0 fois ; la liste a 8
options en médiane ; le témoin (dix opérateurs par fréquence globale) met le bon en premier 25,5 fois sur 100.

| cas | jeu | exemples | tuteur, couverture à 1 / 5 / 20 (%) | présent (%) | taille médiane | témoin, à 1 / 5 / 20 (%) | taille témoin |
|---|---|---|---|---|---|---|---|
| 6 variable → feuille (trous P3) | dev | 8 090 | 42,5 / 77,2 / 91,9 | 99,6 | 179 | 14,6 / 53,3 / 71,8 (proximité seule) | 179 |
| 6 | test | 9 122 | 49,1 / 80,9 / 92,9 | 99,3 | 178 | 17,0 / 56,6 / 73,2 | 178 |
| 6, places d'argument seules | dev | 1 989 | 43,2 / 85,4 / 97,0 | | 185 | 13,0 / 52,8 / 69,7 | 185 |
| 7 littéral à une place d'appel | dev | 2 859 | 26,4 / 44,7 / 52,7 | 54,7 | 40 | 7,9 / 23,5 / 36,5 (littéraux du fichier) | 22 |
| 7, nombres, `None`, booléens | dev | 787 | 55,7 / 84,2 / 90,2 | 92,0 | 40 | 17,9 / 52,2 / 67,7 | 27 |
| 7, chaînes | dev | 2 061 | 15,3 / 29,8 / 38,6 | 40,7 | 40 | 4,2 / 12,6 / 24,7 | 21 |
| 7 | test | 3 019 | 25,6 / 42,7 / 51,6 | 54,1 | 40 | 8,3 / 21,0 / 32,4 | 24 |
| 7 | Cortex | 4 511 | 22,3 / 40,4 / 51,0 | 55,9 | 40 | 6,9 / 24,6 / 43,1 | 48 |
| 10 a nom d'une variable neuve (`x = appel(…)`) | dev | 1 395 | 16,6 / 33,1 / 37,6 | 38,6 | 16 | — | — |
| 10 a | test | 1 366 | 22,9 / 38,1 / 44,6 | 46,0 | 16 | — | — |
| 10 a | Cortex | 4 500 | 6,2 / 18,4 / 20,9 | 21,1 | 4 | — | — |
| 10 b nom d'une fonction neuve | dev | 1 713 | 1,7 / 7,2 / 13,5 | 16,2 | 29 | 0 / 0 / 0 (identifiants du corps) | 7 |
| 10 b | test | 1 866 | 1,7 / 6,8 / 12,9 | 15,6 | 27 | 0 / 0 / 0 | 7 |
| 10 b | Cortex | 3 276 | 0,9 / 3,9 / 8,1 | 11,0 | 50 | 0 / 0 / 0 | 13 |
| 21 forme rendue selon `-> type` | dev | 572 | 42,0 / 81,8 / 94,8 | 95,6 | 52 | 35,3 / 75,5 / 92,5 (toutes formes) | 80 |
| 21 | test | 507 | 44,6 / 83,6 / 96,4 | 97,8 | 50 | 26,8 / 72,4 / 90,1 | 80 |
| 21 | Cortex | 2 929 | 35,2 / 79,0 / 98,6 | 99,3 | 40 | 10,8 / 48,1 / 91,2 | 80 |
| 24 a itérable d'un `for` | dev | 466 | 10,9 / 25,3 / 36,7 | 45,1 | 60 | 2,8 / 17,8 / 30,0 (noms visibles) | 20 |
| 24 a | test | 496 | 11,1 / 22,8 / 34,3 | 43,1 | 60 | 6,9 / 14,9 / 26,0 | 27 |
| 24 a | Cortex | 2 684 | 5,4 / 19,3 / 30,3 | 35,9 | 60 | 1,3 / 8,8 / 20,4 | 27 |
| 24 b variable de boucle | dev | 466 | 23,6 / 38,2 / 44,8 | 47,2 | 30 | — | — |
| 24 b | test | 496 | 25,4 / 35,1 / 43,3 | 47,8 | 30 | — | — |
| 24 b | Cortex | 2 684 | 4,9 / 9,5 / 26,0 | 29,2 | 30 | — | — |
| 26 exceptions attrapées (une des attrapées) | dev | 194 | 50,5 / 78,4 / 87,1 | 88,1 | 40 | 17,0 / 56,2 / 79,4 (visibles, fréquence) | 74 |
| 26 | test | 172 | 45,9 / 74,4 / 88,4 | 90,1 | 40 | 12,2 / 52,9 / 74,4 | 74 |
| 26 | Cortex | 188 | 64,4 / 87,2 / 92,6 | 96,8 | 40 | 48,9 / 72,9 / 76,6 | 74 |
| 28 unités dans les noms | **train** | 764 | 14,7 / 46,6 / 72,3 | 74,5 | 33 | 11,6 / 39,9 / 70,0 (proximité seule) | 33 |
| 28 | dev + test + Cortex | 10 + 6 + 13 | 10 / 90 / 90 ; 33 / 50 / 83 ; 8 / 54 / 100 | | 18–42 | 40 / 80 / 90 ; 17 / 33 / 83 ; 8 / 69 / 92 | |
| 29 opérateur de comparaison | dev | 1 529 | 52,7 / 93,0 / 99,9 | 99,9 | 8 | 25,5 / 82,7 / 100 (fréquence globale) | 10 |
| 29 | test | 1 565 | 56,2 / 94,8 / 99,9 | 99,9 | 8 | 28,9 / 84,7 / 100 | 10 |
| 29 | Cortex | 4 005 | 56,6 / 94,6 / 100 | 100 | 8 | 44,1 / 81,4 / 100 | 10 |
| 30 borne d'indice décalée d'un cran | dev | 618 | 82,4 / 100 / 100 | 100 | 3 | 47,7 / 100 / 100 (ordre fixe) | 3 |
| 30 | test | 691 | 77,6 / 100 / 100 | 100 | 3 | 47,9 / 100 / 100 | 3 |
| 30 | Cortex | 3 623 | 77,0 / 99,9 / 99,9 | 99,9 | 3 | 48,8 / 99,9 / 99,9 | 3 |
| 32 constante nommée du module | dev | 50 | 86,0 / 100 / 100 | 100 | 2 | 6,0 / 94,0 / 100 (littéral d'abord) | 3 |
| 32 | test | 87 | 62,1 / 100 / 100 | 100 | 2 | 23,0 / 94,3 / 100 | 5 |
| 32 | Cortex | 649 | 68,0 / 100 / 100 | 100 | 2 | 28,8 / 82,9 / 100 | 5 |
| 36 style de mise en forme des chaînes | dev | 599 | 77,1 / 100 / 100 | 100 | 4 | 56,3 / 100 / 100 (fréquence au train) | 4 |
| 36 | test | 705 | 75,2 / 100 / 100 | 100 | 4 | 41,0 / 100 / 100 | 4 |
| 36 | Cortex | 2 350 | 83,4 / 100 / 100 | 100 | 4 | 83,6 / 100 / 100 | 4 |
| 36 b champ `{x}` d'une f-chaîne | dev | 288 | 18,1 / 76,4 / 95,8 | 96,9 | 10 | 7,6 / 43,8 / 86,8 (alphabétique) | 10 |
| 36 b | test | 254 | 20,1 / 79,1 / 98,8 | 98,8 | 10 | 9,1 / 51,6 / 96,9 | 10 |
| 36 b | Cortex | 1 708 | 8,7 / 63,6 / 93,2 | 97,7 | 19 | 5,1 / 28,2 / 73,1 | 19 |
| 37 membre d'une variable `Path` | Cortex | 373 | 48,5 / 65,7 / 83,1 | 100 | 66 | 49,6 / 49,6 / 61,4 (alphabétique) | 66 |
| 37 | dev + test | 4 + 6 | 0 / 75 / 75 ; 33 / 33 / 50 | 100 | 66 | 0 / 0 / 50 ; 33 / 33 / 33 | 66 |

Ce que le tableau dit en gros : les tuteurs à **liste courte et règle exacte** (29, 30, 32, 36) retirent presque tout le travail (le bon
est dans les 5 premiers 93 à 100 fois sur 100, liste de 2 à 8) ; ceux qui **rangent des noms visibles** (6, 36 b, 24 a) mettent le bon dans
les 5 premiers 64 à 86 fois sur 100 mais dans une liste longue ; les tuteurs de **noms neufs** (10 a, 10 b, 24 b) et de **chaînes** (7)
sont faibles : la valeur n'est souvent écrite nulle part avant.

## 2. Chaque tuteur

### 2.1 Cas 6 — quelle définition visible va à une feuille (`tuteur_variable`)

**De quoi on parle.** Dans un trou de P3 (un sous-arbre retiré d'une fonction, à recréer), au **squelette du corrigé** (les types et les
rôles des nœuds sont donnés ; il reste à choisir les feuilles), une feuille d'origine « portée » est un nom déjà visible au site : une
variable passée en argument, l'objet d'un attribut (`⟨x⟩.join`), un appelé (`⟨isinstance⟩(…)`), une cible réaffectée. F4 a mesuré le
réseau g2m sur ce choix : **62,6 % juste, pour un plafond de 97,2 %** (les 8 090 feuilles « portée » du dev ; c'est exactement notre jeu).

**Ce que fait le tuteur.** (1) Exact, selon la sorte de feuille : une constante → `None` / `True` / `False` ; un attribut de `self` → les
membres de la classe ; une référence → noms liés dans la fonction, lus, des fonctions englobantes, du fichier, plus les natifs.
(2) Pour chaque candidat, des signes lus **hors du trou** (la fonction avec la marque remplacée par un nom neutre, analysée par `ast` ; le
fichier sans les octets du trou) : un nom **lié et jamais lu** ailleurs doit être lu quelque part, souvent dans le trou ; le nom **lié juste
avant** ; le nom **lu juste après** ; l'**ordre des noms** ailleurs dans le texte (dans la signature `task, uuid, args`, `uuid` suit `task`) ;
`x.attr` déjà écrit quand l'attribut du parent est `attr` ; `self` quand `self.attr` existe dans le fichier ; la ressemblance au mot-clé
(`dst=` ↔ `destination`) ; l'**appelé lui-même** exclu de ses arguments (`str(⟨str⟩)`) ; un **nom lu après le trou et lié nulle part
avant** doit être défini dans le trou (signe fort pour une cible) ; un a priori par rôle compté sur 40 000 trous de **train** (`self`
comme objet, `isinstance`, `len` comme appelés). (3) Score = somme pondérée ; les 27 poids sont réglés sur 3 000 autres trous de
**train** (descente coordonnée sur la couverture à 1 : 47,6 % au réglage), puis figés (`POIDS_VARIABLE`).

**Cas concret** (dev, celery `trace_task`, `tiers-1:2546`) : la fonction `def trace_task(task, uuid, args, kwargs, request=None, **opts)`
dont le trou est l'instruction `return task.__trace__(uuid, args, kwargs, request)` ; feuille `argument#1` de l'appel `task.__trace__`.
Liste rendue (5 premières) : `task` (1,23), `uuid` (1,21), `request` (1,16), `args` (1,00), `kwargs` (0,92) ; attendu `uuid`, rang 2 (les feuilles suivantes `args`, `kwargs` sont aux rangs 3 et 4 de leur propre liste). Second cas (dev, `tiers-3:3850`, `object.__setattr__(_contexts[name]['proxy'], '_obj', ⟨?⟩)` dans `for name, instance in self.items()`) : `instance` (5,52), `self` (0,96), `name` (0,89) ; attendu `instance`, rang 1 — lié par le `for` et jamais lu ailleurs ; attendu `uuid`. `uuid`, `args`, `kwargs` sont des paramètres jamais lus hors du trou.

**Mesure.** Dev : 42,5 / 77,2 / 91,9 à 1 / 5 / 20 ; test 49,1 / 80,9 / 92,9. Sans les feuilles déjà écrites du trou (squelette seul : l'attribut du parent et
l'appelé inconnus) : 34,3 / 75,8 / 91,8 (dev). Témoins : la proximité seule (dernier nom lu avant la marque d'abord) 14,6 / 53,3 / 71,8 ; la règle
exacte par ordre alphabétique 1,1 / 7,5 / 13,8. Par sorte de feuille (dev, à 1) : référence (6 541) 41,7 %, définition (704) 48,3 %, attribut de `self` (494) 29,4 %, constante (303) 69,3 %, mot-clé (47) 27,7 % ; à 5 : 75,6 / 85,5 / 75,3 / 100 / 53,2.

**Lecture.** Le tuteur **ne bat pas le réseau à 1** (42,5 % contre 62,6 %) : l'information qui manque est dans le sens du code (quelle
variable porte la donnée qu'il faut ici), pas dans des signes de surface. Mais il range le bon dans les 5 premiers 77,2 fois sur 100 et
dans les 20 premiers 91,9 fois, sur une liste de 179 en médiane : couper la liste à 20 garde 91,9 % des bons pour une liste 9 fois
plus courte. Usage proposé : le tuteur comme a priori (technique §5.3 « a priori × réseau ») et comme coupe de la liste, pas comme choix.

### 2.2 Cas 7 — le littéral à une place d'appel (`tuteur_litteral`)

**De quoi on parle.** Dans `open(p, ⟨?⟩)`, la place est (appelé `open`, position 1) ; dans `json.dumps(x, indent=⟨?⟩)`, (appelé
`json.dumps`, mot-clé `indent`). Le tuteur rend les littéraux comptés au train à cette place (appelé exact, puis son dernier nom, puis le
mot-clé seul), puis les littéraux du fichier. Le témoin est ce que le pilote voit aujourd'hui : les littéraux du fichier, par fréquence.

**Cas concret** (dev, astropy `cosmology/_src/flrw/w0wacdm.py` l. 95) : `Parameter(…, fvalidate=⟨?⟩)` → `'float'` (10,89), `'non-negative'`
(10,28), `'scalar'` (10,28), `'_inv_efunc_scalar'` (0,09)… ; attendu `'float'`, rang 1. Le témoin propose `None`, `0`, `'_inv_efunc_scalar'`…

**Mesure et lecture.** En tout 26,4 / 44,7 / 52,7 (témoin 7,9 / 23,5 / 36,5). **Nombres, `None`, booléens : 55,7 / 84,2 / 90,2** (témoin
17,9 / 52,2 / 67,7). Chaînes : 15,3 / 29,8 / 38,6 ; l'attendu n'est même pas dans la liste pour 59 % des chaînes : ce sont des messages
(`'PROBLEM: Reloaded tagger gave different results'`), des noms propres (`maintainer='Jeremy Hooke'`), des routes (`'/logout'`) — la valeur
n'existe nulle part avant. D154 `form_place_values` n'a pas servi (voir §4).

### 2.3 Cas 10 — le nom d'une chose neuve

**10 a, la variable qui reçoit le résultat d'un appel, à sa première liaison** (`tuteur_nom_de_variable`). Comptes du train (appel exact,
puis dernier nom) + noms tirés de l'appel (`charger_config` → `config`). Cas concret (dev, `selenium/…/network.py` l. 537) :
`⟨?⟩ = dict()` → `d` (11,02), `json` (10,82), `kwargs`, `params`, `options` ; attendu `json`, rang 2. Mesure : dev 16,6 / 33,1 / 37,6 ;
Cortex 6,2 / 18,4 / 20,9 — les noms de Cortex sont français (`comptes = Counter()`) et le train est anglais.

**10 b, le nom d'une fonction** (`tuteur_nom_de_fonction`). Préfixes des fonctions sœurs (`charger_`, `_repr_`, `get_`) × mots du corps,
des paramètres et de la docstring ; `test_<appelé>` dans un fichier de test. Cas concret (dev, astropy `table/meta.py`) : sœurs
`_repr_odict`, `get_yaml_from_table`…, corps `dtype`, `shape`, `col` → `_repr_col`, `get_col`, `_repr_dtype`, `get_dtype` ; attendu
`_get_variable_length_array_shape` (absent). Mesure : 1,7 / 7,2 / 13,5 (dev) ; présent 16,2 %. **Lecture** : un nom de fonction est une
décision de sens ; le tuteur ne sert qu'à imposer la convention (préfixe), le reste doit venir de la demande (mots du message).

### 2.4 Cas 21 — le type de retour impose la forme rendue (`tuteur_forme_de_retour`)

**De quoi on parle.** La **forme** d'une expression rendue est son nœud de tête : `comparaison` (`x == 1`), `appel:isinstance`, `non`,
`f-chaîne`, `liste`, `appel` (un appel quelconque, type inconnu)… (1) Exact : une forme qui produit à coup sûr un type que l'annotation
n'accepte pas sort de la liste (`-> bool` : `f-chaîne`, `liste`, `littéral:str` sortent ; `appel` reste, son type est inconnu).
(2) Compte : fréquence au train de chaque forme sous cette annotation. Cas concret (dev, torch `masked/_ops.py` l. 1769) : `-> Tensor`
→ `appel` (0,64), `nom` (0,23), `attribut`, `binop:Mult`, `binop:Div` ; attendu `appel`. Mesure : dev 42,0 / 81,8 / 94,8, liste 52
(témoin, toutes formes par fréquence globale : 35,3 / 75,5 / 92,5, liste 80) ; Cortex 35,2 / 79,0 / 98,6 contre 10,8 / 48,1 / 91,2.

### 2.5 Cas 24 — la boucle

**24 a, l'itérable** (`tuteur_iterable`) : noms visibles (paramètres, liés ou lus avant, `self.x` du fichier) × les 12 gabarits les plus
fréquents du train (`{n}`, `{n}.items()`, `enumerate({n})`, `range(len({n}))`…), score = part du gabarit × proximité × pluriel. Cas
concret (dev, nltk `parse/dependencygraph.py` l. 830) : `graphs` (0,46), `DependencyGraph`, `conll_data2`, `entry` ; attendu `graphs`.
Mesure : 10,9 / 25,3 / 36,7 (témoin noms seuls 2,8 / 17,8 / 30,0) ; présent 45 % : la moitié des itérables sont des appels
(`os.listdir(p)`, `range(new_values.ndim - 1)`) qu'aucun gabarit à un nom ne produit.

**24 b, la variable de boucle** (`tuteur_variable_de_boucle`) : comptes du train (gabarit + nom de base, nom de base, gabarit) + singulier
du nom de base (`fichiers` → `fichier`, `entries` → `entry`, `journaux` → `journal`). Cas concret (dev, torch `_fsdp_state.py` l. 317) :
`for ⟨?⟩ in self._state_ctx.all_states` → `state` (11,20), `all_state`, `_all_states` ; attendu `state`. Mesure : dev 23,6 / 38,2 / 44,8 ;
Cortex 4,9 / 9,5 / 26,0 : 52 % des boucles de Cortex ont un itérable complexe (`⟨autre⟩`) et une cible en n-uplet (`(role, partie)`) ;
quand l'itérable est un nom au pluriel, le singulier français marche (`titres` → `titre`, `noms` → `nom`).

### 2.6 Cas 26 — les exceptions qu'un `try` attrape (`tuteur_exceptions`)

(1) Exact : une exception native, un nom du fichier, ou `module.X` dont `module` est importé (`requests.HTTPError` sans import de
`requests` sort). (2) Compte : P(exception | appel du corps) au train, sommée sur les appels du corps. Cas concret (dev, IPython
`lib/pretty.py` l. 142) : corps qui appelle `sorted` → `TypeError` (0,38), `Exception` (0,35), `ValueError`, `IndexError`, `OSError` ;
attendu `Exception`, rang 2 (`sorted` lève `TypeError` sur des éléments incomparables : le tuteur a la bonne idée, le code a choisi large).
Mesure (une des exceptions attrapées) : dev 50,5 / 78,4 / 87,1 (témoin 17,0 / 56,2 / 79,4) ; la première attrapée : 42,3 / 72,2 / 83,0.

### 2.7 Cas 28 — les unités portées par les noms (`tuteur_unites`)

**De quoi on parle.** Le dernier morceau d'un nom après `_` peut être une unité : `delai_ms`, `timeout_s`, `taille_mo`. À côté d'un tel
nom (`delai_ms + ⟨?⟩`, `f(timeout_s=⟨?⟩)`, `duree_ms = ⟨?⟩`), le tuteur range les noms visibles : même unité d'abord, même dimension avec
sa conversion (`attente_s * 1000`), sans unité ensuite, autre dimension exclue. Il n'utilise aucun compte : il se mesure donc aussi sur le
train sans fuite. Cas concret (Cortex, `jeux/wikidata_aligner.py` l. 570) : `mentions_s + ⟨?⟩` → `faits_s`, `pronoms_s`, `formes_s` ;
attendu `pronoms_s`, rang 2.

**Mesure et lecture.** Train (764 cas) : 14,7 / 46,6 / 72,3 contre 11,6 / 39,9 / 70,0 pour la proximité seule : gain faible. Les unités
écrites dans les noms sont rares (29 cas tenus à part en tout) et **ambiguës** : dans le cas concret, `_s` est un pluriel, pas des
secondes ; les 11 « mélanges sans conversion » trouvés au train sont tous des faux positifs (`c_h` = une hauteur, `shh_min` = un minimum,
Cortex `compte_min`). Le tuteur aide surtout parce qu'un même suffixe désigne des noms de même famille. À garder comme vérification
(signaler un mélange réel), pas comme tuteur de choix ; retirer `_h`, `_min`, `_s` seuls de la table si on le branche.

### 2.8 Cas 29 — l'opérateur de comparaison (`tuteur_operateur`)

(1) Exact : `x is 0`, `x is "a"` lèvent un `SyntaxWarning` depuis Python 3.8 → `is` / `is not` sortent dès qu'un côté est un littéral
nombre ou chaîne ; à `None` ou un booléen, seuls `is`, `is not`, `==`, `!=` (les deux derniers ÷ 10, PEP 8) ; à une collection écrite,
`in`, `not in`, `==`, `!=`. (2) Compte : formes des deux côtés au train (`len()` à `0`, nom à nom…). Cas concret au §0. Mesure : dev
52,7 / 93,0 / 99,9, liste 8 (témoin 25,5 / 82,7 / 100, liste 10).

### 2.9 Cas 30 — les bornes d'indices (`tuteur_borne`)

**De quoi on parle.** Une réparation d'erreur d'un cran : la borne écrite est fausse de ±1. Pour la mesurer, chaque borne réelle des
fichiers de dev (argument de `range`, indice, bornes de tranche) est décalée d'un cran (+1 ou −1, tiré par hachage) ; le tuteur reçoit la
borne décalée et rend {borne − 1, borne, borne + 1} rangées par la fréquence au train de leur forme (`len(N) - 1`, `-1`, `0`, `N + 1`) à
ce site. Cas concret (dev, selenium `websocket_connection.py` l. 34) : tranche `x[⟨0⟩:]` reçue (vraie : `x[1:]`) → `1` (0,41), `0` (0,06),
`-1` (0,02) ; attendu `1`. Mesure : dev 82,4 % à 1 (témoin à ordre fixe 47,7 %), liste de 3.

### 2.10 Cas 32 — la constante nommée du module (`tuteur_constante`)

(1) Exact : seules les constantes du module (`NOM_EN_MAJUSCULES = littéral` au niveau du module) de valeur **égale**, plus l'option
« garder le littéral ». (2) Compte : usages de chaque constante par son nom dans le fichier hors du site, littéraux égaux écrits, a priori
du train par sorte de valeur. Cas concret (Cortex, `intellect/politique.py` l. 102) : la valeur `4`, constantes `PARTIES_MAX = 4`,
`LECTURES_MAX = 4`, `CANDIDATS_MAX = 64`, `DIM = 128` → `PARTIES_MAX` (7,33), `LECTURES_MAX` (5,33), `⟨littéral⟩` (1,35) ; attendu
`PARTIES_MAX`. Mesure : dev 86,0 % à 1 (n = 50), test 62,1 (87), Cortex 68,0 (649) ; témoin « littéral d'abord » 6 à 29 %.

### 2.11 Cas 36 — le format de chaîne du fichier (`tuteur_style_de_format`, `tuteur_champ_de_format`)

**36, le style** : f-chaîne, `%`, `.format`, `+`, rangés par leur part dans le fichier hors du site (+ 0,1 × part au train). Cas concret
(dev, `datasets/fingerprint.py` l. 327) : fichier à 22 f-chaînes → `f` (1,05), `%`, `+`, `format` ; attendu `f`. Mesure : dev 77,1 % à 1
(témoin, fréquence au train : 56,3) ; Cortex 83,4 = témoin 83,6 (Cortex n'écrit que des f-chaînes : rien à gagner).
**36 b, le champ** `{x}` d'une f-chaîne : les noms visibles par proximité. Dev 18,1 / 76,4 / 95,8 contre 7,6 / 43,8 / 86,8 alphabétique.

### 2.12 Cas 37 — les chemins (`tuteur_chemin`)

Une variable est un `Path` quand toutes ses affectations produisent un `Path` (`Path(…)`, `p / "a"`, `p.parent`, `p.with_suffix(…)`) ou
quand c'est un paramètre annoté `Path` (`types_path_de_la_fonction`). Sur elle, le tuteur rend les membres publics de `pathlib.Path` et `/`
(exact), rangés par les comptes du train selon la production. Cas concret (Cortex, `intellect/interface_entrainer.py` l. 216) : paramètre
annoté `Path` → `/` (0,25), `parent`, `name`, `exists`, `suffix` ; attendu `with_suffix` (rang 9). Mesure : Cortex (373) 48,5 / 65,7 /
83,1 contre 49,6 / 49,6 / 61,4 ; 10 cas seulement en dev + test (le train n'a que 806 usages de `Path` typés). Le mélange `str` / `Path`
(une variable `Path` passée à `os.path.*` ou concaténée à une chaîne) : 12 cas au train, 0 tenu à part — non mesurable.

## 3. Non fait, et pourquoi

1. **Cas 28 et 37 mesurés sur peu d'exemples tenus à part** (29 et 383 avec Cortex) : le corpus a peu d'unités dans les noms et peu de
   `Path` typés par affectation. Donnée qui manque : les attributs `self.x` de type `Path` et les retours annotés `-> Path` (inférence de
   type entre fonctions, C1 de PLAN-CODE-CONTRAINTES).
2. **Cas 10 sans les mots du message de commit** (le plan les cite) : les jeux de trous et de fichiers n'ont pas de message. À brancher
   sur les commits de CommitPackFT (G3).
3. **Cas 7 sans `form_place_values` (D154)** : sa clé de forme abstrait toutes les feuilles, l'appelé compris (`open(p, "r")` et
   `f(x, "r")` ont la même forme), et il compte toute la base, fichiers de dev compris. Les comptes du cas 7 sont faits en Python sur les
   mêmes bases (`Archive.source`), côté train seulement.
4. **Cas 6 au-dessous du réseau à 1.** Pas d'entraînement ici (consigne). Les poids sont 27 nombres réglés sur des trous de train.
5. **Exemples de dev par fichier, pas par fonction** : les fichiers de dev des paquets tiers sont du même paquet que des fichiers de train
   (partage de P3 par le texte du fichier) ; Cortex sert de contrôle hors paquet.

## 4. À takalaya

1. **`form_place_values` avec une feuille fixée et des calques exclus** : « à la place 2 des appels dont la feuille 0 est `open`, hors des
   fichiers de dev / test » — c'est exactement le cas 7 ; aujourd'hui la clé de forme abstrait l'appelé.
2. **Lectures « lié / lu » d'un nom dans un calque, hors d'un sous-arbre** (`D146` exclut un sous-arbre de `visible_names` ; il faut aussi
   le nombre de lectures et de liaisons et leurs lignes) : le signe le plus fort du cas 6 (« lié et jamais lu ») est calculé en Python
   par `ast` sur le texte du trou.
3. **L'ordre des noms dans un calque** (la suite des identifiants hors mots-clés, `task → uuid`) : `parts_ordered` (D140) donne l'ordre
   des parties d'un nœud, pas la suite des noms d'une fonction.
4. **Le type `Path` d'une variable** (cas 37) : une lecture « type produit par ce nœud » (C1) rendrait le cas 37 exact au lieu d'heuristique.

## 5. Commits

`b4d35be` (code, banc, 12 tests), `29662e3` (rapport, poids finals), puis celui de cette ligne.
