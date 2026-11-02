# P3-b de PLAN-INTELLIGENCE — apprendre à produire la valeur : la copie de forme sur les trous (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé le 2 novembre 2026 à 18 h (reprise d'un agent arrêté au démarrage, qui n'avait rien commité). Périmètre : `poc/pilote/code_trous_formes.py`
(neuf), `poc/tests/test_pilote_code_trous_formes.py` (neuf), une modification minimale de `poc/pilote/code_trous_reseau.py` (un nombre de genres de nœud en
paramètre, défaut 5 : les modèles de F4 se chargent sans changement ; deux tailles de plus, `g8m` et `g30m`) ; rien dans `takalaya/`, `poc/trous/`,
`poc/connaissance/`, les bases `code-*.rkyv`. Données : `poc/data/jeux/pilote/trous-p3b/` ; modèles `poc/data/modeles/pilote-trous-p3b-*.pt` ; mesures
`poc/data/mesures/pilote.trous-p3b-*`.

## De quoi on parle

**Un trou** (P3, `poc/trous/`) : une fonction du corpus dont on a retiré un sous-arbre de 1 à 12 nœuds ; la tâche est de le recréer. Exemple réel du dev
(scikit-learn, `feature_extraction/image.py`, fonction `extract_patches_2d`, ligne 450) :

```python
        rng = check_random_state(random_state)
        i_s = rng.randint(⟨TROU⟩, size=n_patches)
        j_s = rng.randint(i_w - p_w + 1, size=n_patches)
```

Le texte retiré est `i_h - p_h + 1`. **Le squelette** de ce trou est l'arbre sans ses textes : une `opération_binaire {opérateur +}` dont la gauche est une
`opération_binaire {opérateur −}` de deux `nom {lecture}`, et la droite un `littéral {int}` — 5 nœuds. **Les feuilles** sont les textes : `i_h`, `p_h`, `1`.

**Le pilote de F4** (`code_trous.py`, rapport `2026-11-02-plan-fusion-f4-copie-trous.md`) fait le trou en trois pas : (1) le squelette, deviné décision par
décision (le type de la racine parmi les 22 types d'expression, chaque attribut, chaque enfant rôle par rôle jusqu'à FIN) ; (2) chaque feuille pointée parmi
les définitions visibles ; (3) les feuilles restantes copiées d'un sous-arbre de même forme du corpus. Son maillon faible est le pas 1 : **squelette juste
43,4 % au dev**, 75 % pour un trou d'un nœud, ≤ 8 % dès 7 nœuds ; arbre identique 24,2 % (dev) / 20,4 % (test) pour le `g2m`.

**Une forme** est l'empreinte d'un squelette : le type de chaque nœud, ses attributs non textuels, et pour chaque enfant son rôle (rang compris) et sa forme
— celle de `mesures.couverture_code.formes` et de l'index des formes de P2. Deux sous-arbres de même forme ne diffèrent que par leurs feuilles :
`i_h - p_h + 1` et `i_w - p_w + 1` ont la même forme.

**La copie de forme** (ce chantier) : au lieu de deviner le squelette, le pilote POINTE une forme déjà écrite. Dans l'exemple, la ligne d'en dessous,
`rng.randint(i_w - p_w + 1, …)`, a à la même place (premier argument d'un appel) un sous-arbre de la forme voulue : pointé, il donne les 5 nœuds du squelette
d'un coup ; restent les trois feuilles, au pas 2, comme dans F4.

## 1. Le plafond de la copie de forme (`code_trous_formes plafond`, sans réseau)

### 1.1 — Ce qu'on mesure

Pour chaque trou du dev (4 466) et du test (4 988), on calcule la forme du corrigé, puis on cherche où elle existe déjà :

- **fichier** : un nœud du fichier du trou, hors du sous-arbre retiré ET hors de ses ancêtres (un ancêtre contient le texte retiré : le `appel
  rng.randint(⟨TROU⟩, …)` entier ne doit pas servir de modèle). Le fichier est réanalysé par l'analyseur de Cortex (`trous.generer.arbre_du_texte` sur le
  texte lu dans la base) ; contrôle : **la forme calculée depuis la cible du jeu est celle du nœud du fichier réanalysé pour 9 454 trous sur 9 454** ;
- **fichier, même site** : un tel nœud au même **site** — même type de parent, même rôle (sans le rang). Le site de l'exemple : `appel | argument` ;
- **dépôt** : un nœud d'un autre fichier du même dépôt (index des formes de P2, nœuds composés de 1 à 12 feuilles) ;
- **corpus d'entraînement** : un nœud d'un fichier du côté train (même index ; le masque des sources de P3 : pas de dev, de test, de talon, ni d'autre
  version d'un fichier de dev ou de test) ;
- **table du site** : la **table des sites** est construite sur les 1 014 046 trous du côté train : pour chacun des 73 sites, les formes de la racine du
  trou les plus fréquentes. Exemple : au site `appel | argument`, la plus fréquente est `nom {lecture}`, puis `attribut {lecture} {objet : nom}` (17 308
  trous), puis `littéral {str}` (4 217) ;
- **candidats de l'action** : la liste réellement proposée au pilote, au plus 28 formes : 12 formes du fichier (d'abord celles au même site, puis du plus
  proche au plus loin du trou en octets), puis 16 de la table du site ; une forme n'y est qu'une fois ; seulement des racines d'un type que le rôle du site
  accepte (`FAMILLE_VISEE`), au plus 16 nœuds.

### 1.2 — Trois cas lus

1. **Dans le fichier, au même site** — l'exemple ci-dessus (`extract_patches_2d`) : la forme juste est le candidat n° 1 (le n° 0 est `random_state`, l'argument
   d'un autre appel au même site). Les 12 du fichier : `random_state`, `i_w - p_w + 1` (juste), `-1`, `(i_h, i_w, -1)`, `range(n_h)`, `i + 1`, `i_h - i`… ; la
   table ajoute `x.y`, `"…"`, `*x`, `x.y(…)`…
2. **Dans la table seulement** — IPython, `lib/pretty.py`, `_get_mro` l. 321 : `if not ⟨TROU⟩:`, retiré `hasattr(obj_class, '__mro__')` (4 nœuds, site
   `opération_unaire | opérande`). Aucun `f(x, "…")` dans le fichier ; la table du site propose `f(x, "…")` en 8ᵉ position (343 trous du train) : candidat
   n° 15.
3. **Absent des candidats** — torch, `ao/nn/quantized/functional.py`, `clamp` l. 673 : retiré `return torch.clamp(input, min_, max_)` (7 nœuds). Le fichier a
   `return torch._C._nn.hardtanh(input, min_val, max_val)` — même idée, pas même forme (une chaîne d'attributs de plus) ; la table du site `fonction | corps`
   propose surtout des affectations. La forme existe dans le corpus d'entraînement, mais rien ne la fait remonter parmi 28.

### 1.3 — Les chiffres (dev ; test entre parenthèses)

| | tout | 1–3 nœuds | 4–6 nœuds | 7–12 nœuds |
|---|---|---|---|---|
| trous | 4 466 (4 988) | 2 578 | 1 238 | 650 |
| forme dans le fichier | 78,7 % (79,3) | 93,8 | 70,7 | 34,2 |
| dont au même site | 71,2 % (72,2) | 86,7 | 60,2 | 30,5 |
| dans un autre fichier du dépôt | 52,6 % (54,1) | 40,5 ¹ | 81,0 | 46,3 |
| dans le corpus d'entraînement | 67,0 % (68,6) | 48,9 ¹ | 99,6 | 76,8 |
| quelque part (fichier, dépôt, corpus, table) | **97,2 %** (97,6) | 100,0 | 99,8 | 81,1 |
| table du site : la 1ʳᵉ forme | 30,3 % (27,1) | 50,3 | 4,6 | 0,0 |
| table du site : 16 premières | 66,2 % (66,0) | 91,2 | 48,1 | 1,4 |
| **candidats de l'action (≤ 28)** | **79,7 %** (79,1) | **97,0** | **72,0** | **25,8** |
| dont par le fichier / par la table | 67,8 / 11,9 % | 85,6 / 11,4 | 53,1 / 18,9 | 25,2 / 0,6 |

¹ Un trou d'un seul nœud (`nom`, `littéral`) n'est pas dans l'index des formes de P2 (il ne garde que les nœuds composés) : ces colonnes le comptent absent.

Par sorte (dev ; candidats de l'action / quelque part) : expression 97,1 / 99,8 ; argument 93,5 / 99,1 ; appel 77,6 / 97,1 ; condition 75,9 / 96,7 ;
retour 69,1 / 94,1 ; affectation 57,3 / 95,4 ; boucle 11,1 / 63,0 (27 trous). Par sorte et taille, les cases les plus pleines (dev) : appel 4–6 78,1 / 99,8
(415 trous) ; affectation 4–6 79,1 / 100 (425) ; affectation 7–12 23,9 / 87,3 (276) ; appel 7–12 34,3 / 83,2 (137) ; retour 7–12 30,0 / 74,5 (110) ;
condition 4–6 64,3 / 99,5 (196). Le test donne les mêmes chiffres à 2 points près (fichier `pilote.trous-p3b-plafond.{dev,test}.json`).

### 1.4 — Ce que ça dit

- Le squelette d'un trou est presque toujours déjà écrit quelque part (97 %), et dans le fichier même pour 79 % des trous. **La copie de forme peut donner
  le squelette juste pour 80 % des trous, contre 43 % deviné par F4** — si le pilote choisit la bonne parmi ~28.
- Le choix n'est pas trivial : la première forme de la table du site n'est juste que pour 30 % des trous (c'est le témoin « la forme la plus fréquente ») ;
  dans le fichier, la bonne forme est en moyenne parmi 12.
- **Le trou de 7 à 12 nœuds reste mal servi** : sa forme existe (81 %), surtout dans le corpus (77 %) et le dépôt (46 %), mais les candidats n'en portent
  que 26 % : la table du site ne garde que les formes fréquentes (1,4 % dans les 16 premières), et le fichier n'en a que 34 %. Ce qu'il faudrait : des
  candidats du dépôt (+12 points au plus sur 7–12) et du corpus classés par ressemblance avec le contexte, pas par fréquence. Non fait ici.

## 2. L'action `copier_forme` dans les trois pas du trou (`code_trous_formes.pas_du_trou_formes`)

### 2.1 — Ce que le pilote voit et décide, sur le cas de `extract_patches_2d`

**Le pas 1 commence par une décision de plus, « forme ».** Avant, le calque du pas 1 de F4 contenait la fonction à trou (ses nœuds et arêtes lus dans
la base), les noms visibles au site et la marque `⟨TROU⟩`. Maintenant chaque forme proposée y est posée comme un petit sous-arbre de nœuds d'un genre
neuf (genre 5, « forme ») : pour `i_w - p_w + 1`, cinq nœuds (`opération_binaire {+}` → `opération_binaire {−}` → `nom`, `nom` ; `littéral {int}`),
avec les textes de leur source (`i_w`, `p_w`, `1`) quand la forme vient du fichier, reliés entre eux par leurs rôles (`gauche`, `droite`). La marque
a une arête `forme:fichier` (ou `forme:corpus`) vers la racine de chaque forme, de rang = sa place dans sa provenance ; la racine d'une forme du
fichier a une arête `forme_de` vers son nœud source quand celui-ci est dans le calque (la même fonction). Le calque passe de 320 à 514 nœuds en
médiane.

Les candidats de la décision : les 28 racines de forme, et ⟨construire⟩. **Si le pilote pointe une forme, c'est le squelette : le pas 1 s'arrête
là (une décision au lieu de 9 à 25).** S'il répond ⟨construire⟩, les décisions de F4 suivent, inchangées (type, attributs, enfants jusqu'à FIN).
En démonstration, les justes sont les formes égales à celle du corrigé ; s'il n'y en a pas, ⟨construire⟩.

**Aux pas 2 et 3, la forme choisie reste dans le calque**, reliée nœud à nœud au squelette posé par une arête `même_forme` : la feuille vide `nom` à
gauche est voisine du nœud `i_w` de la source. Le reste est le pas 2 et le pas 3 de F4 (pointer une définition visible, puis copier une feuille d'un
candidat de copie).

**Le réseau** est celui de F4 (`code_trous_reseau.PiloteTrous` : propagation 3 tours, décodeur à pointeur) avec un genre de nœud de plus (paramètre
`genres`, 6 au lieu de 5) et 8 symboles d'arête de plus ; ses tailles : `g2m` 1 956 224 paramètres, `g8m` (d 256, 3 couches de décodeur, 8 têtes)
7 390 720, `g30m` (d 512, 4 couches) 30 781 952.

### 2.2 — Les démonstrations

Même tirage que F4 (trous de rang ≤ 3 mélangés à la graine 20261101) : les 100 000 premiers du train sont les trous de F4 (`train-a`), puis
`train-b` (100 000 à 200 000), `train-c` (200 000 à 300 000). Écrites par 4 ouvriers, trous rangés par fichier (une réanalyse par fichier), en
tableaux compressés : **5 Ko par trou** (F4 : 76 Ko, non compressé).

| côté | trous | pas | décisions | forme juste proposée | durée (4 ouvriers) | disque |
|---|---|---|---|---|---|---|
| dev | 4 466 | 10 564 | 40 783 | 3 560 (79,7 %) | 40 s | 22 Mo |
| test | 4 988 | 12 184 | 47 904 | 3 944 (79,1 %) | 46 s | 25 Mo |
| train-a (les trous de F4) | 99 986 (14 exclus : une décision sans candidat juste, comme F4) | 239 756 | 961 869 | 78 367 (78,4 %) | 29 min (machine chargée) | 538 Mo |

### 2.3 — La variante « scindée »

**Ce qui n'allait pas dans les démonstrations de 2.2.** Dans un pas 1, les décisions de construction de F4 (type de la racine, attributs,
enfants) ne suivent la décision « forme » que si la démonstration répond ⟨construire⟩, c'est-à-dire pour les 21 % de trous dont la forme juste
n'est pas proposée — les plus gros. Le constructeur n'apprend donc presque que sur des trous de 7 à 12 nœuds, et en boucle fermée, quand le
pilote répond ⟨construire⟩ sur un petit trou, il construit mal : **squelette juste par la voie ⟨construire⟩ 2,1 % au dev** (F4 sur les mêmes
trous : 12,5 %).

**La variante scindée** (`code_trous_formes.scinder`, option `--scinde` de la mesure et des commits) : chaque pas 1 devient deux suites de
décisions sur le même calque — (1a) la décision « forme » seule ; (1b) les décisions de construction de F4 pour TOUS les trous, comme une
suite à part (le décodeur repart de zéro). En boucle fermée, si (1a) répond ⟨construire⟩, (1b) est jouée par un décodeur neuf. Les
démonstrations scindées (`train-as`, `-bs`, `-cs`, `devs`, `tests`) sont réécrites depuis les compactes en 5 min à 4 ouvriers : 339 742 pas
pour 100 000 trous au lieu de 239 756.

## 3. La courbe : taille du réseau × nombre de trous

### 3.1 — Ce qu'on mesure, sur un cas

Le juge est celui de F4 (`code_trous_mesurer`) : le pilote joue seul les trois pas du trou, puis on compare.

- **squelette juste** : l'arbre posé a les types, attributs et rôles du corrigé. Sur `if ⟨TROU⟩:` dont le corrigé est `geohash is not DEFAULT`,
  `geohash is not None` a un squelette faux (une `comparaison` dont la droite est un `littéral` au lieu d'un `nom`) ;
- **arbre identique** : squelette juste ET chaque feuille au bon texte (`geohash`, `DEFAULT`) ;
- **règle « premier candidat »** : même squelette que le modèle, mais au pas 3 la feuille prend la valeur du premier candidat de copie au lieu du
  choix appris (le témoin de F4) ;
- **oracle** : le squelette du corrigé est posé, seul le choix des feuilles est joué — mesure le pas 2 et le pas 3 seuls ;
- **feuilles par origine** (à l'oracle) : la part des feuilles au bon texte selon d'où vient la valeur du corrigé — **portée** (un nom défini
  et visible au trou : `geohash`), **copie** (une valeur prise dans un sous-arbre de même forme ailleurs), **import**, **nom nouveau**.

Les témoins (même juge, mêmes 4 466 trous du dev et 4 988 du test) : **F4 `g2m`** (1,96 M paramètres, 100 000 trous, squelette deviné) arbre
identique **24,2 / 20,4 %**, squelette juste 43,4 / 40,5 % ; règle de F4 25,1 / 20,5 (25,7 / 21,2 est son « sans lettre libre », le chiffre que cite le rapport de F4) ; **borne** (trous reconstructibles sans lettre libre,
P3) **94,9 / 95,1 %**. Le contrôle : refait trou par trou sur le fichier de F4 (`trous-graphe.pilote-trous-g2m.*.trous.jsonl`), le `g2m` de F4
donne bien 24,2 / 20,4.

### 3.2 — Les chiffres (dev / test)

| modèle | paramètres | trous d'entraînement | squelette juste | arbre identique | règle | oracle : identique | voie forme | juste par la forme | juste par ⟨construire⟩ |
|---|---|---|---|---|---|---|---|---|---|
| F4 `g2m` (témoin) | 1,96 M | 100 000 | 43,4 / 40,5 | 24,2 / 20,4 | 25,1 / 20,5 | 36,2 / 30,2 | — | — | — |
| P3-b `g2m` | 1,96 M | 100 000 | 44,4 / 40,2 | 26,1 / 19,8 | 26,8 / 20,4 | 38,0 / 31,2 | 71,5 / 70,8 | 61,2 / 55,5 | 2,1 / 2,8 |
| P3-b `g2m` scindé | 1,96 M | 100 000 | **47,2 / 45,1** | **26,0 / 21,0** | 26,6 / 21,3 | 37,3 / 31,7 | 69,4 / 69,9 | 62,4 / 58,8 | 12,9 / 13,4 |
| P3-b `g2m` scindé (3 époques) | 1,96 M | 300 000 | **49,1 / 46,7** | **27,9 / 23,5** | 29,2 / 23,9 | 38,8 / 34,6 | 68,6 / 69,0 | 65,4 / 61,7 | 13,5 / 13,2 |
| P3-b `g8m` scindé (4 époques) | 7,39 M | 100 000 | 45,5 / 42,8 | 25,2 / 20,2 | 25,9 / 20,1 | 36,1 / 29,9 | 67,6 / 67,1 | 62,3 / 57,7 | 10,6 / 12,3 |
| P3-b `g8m` scindé (3 époques) | 7,39 M | 300 000 | 48,9 / 45,7 | 27,7 / 23,0 | 29,0 / 22,9 | 38,6 / 34,2 | 69,0 / 69,7 | 65,2 / 59,5 | 12,8 / 13,8 |

Le `g8m` à 300 000 trous (3 époques, 7 038 s ; dev « pas justes » à l'imitation 55,3 % contre 55,6 pour le `g2m`) **égale le `g2m` sans le
dépasser** : 27,7 / 23,0 contre 27,9 / 23,5. Le `g8m` à 100 000 trous a eu 4 époques (1 190 s chacune), le `g2m` 6 : à
nombre de pas égal le `g8m` reste sous le `g2m` (dev « pas justes » à l'imitation 51,6 contre 53,2 % ; il montait encore de 1,5 point à la 4ᵉ époque). Coût : 355 à 414 ms par trou en
médiane (`g2m` 141 à 155). **Le seuil du `g30m` (le `g8m` 300 000 bat F4 de ≥ 5 points d'arbre identique) n'est pas atteint : +3,5 au dev, +2,6
au test** ; le `g30m` n'est pas lancé.

Par tranche de taille du trou, `g2m` scindé contre F4 (dev ; test entre parenthèses) — squelette juste : 1–3 nœuds 66,5 contre 62,2 (63,3
contre 59,7) ; 4–6 nœuds 28,4 contre 25,4 (30,2 contre 24,5) ; 7–12 nœuds 6,8 contre 3,4 (8,4 contre 2,4). Arbre identique : 1–3 41,5 contre
38,6 (33,4 contre 33,0) ; 4–6 6,8 contre 6,5 (8,2 contre 7,1) ; 7–12 0,9 contre 0,5 (0,9 contre 0,4).

Feuilles justes par origine, à l'oracle (`g2m` scindé, dev ; F4 entre parenthèses) : portée 65,2 % (62,6), copie 28,5 % (24,0 ; règle
34,7, sans copie 15,8), import 23,0 % (19,2), nom nouveau 55,9 % (55,9). Écart entre train et dev sur les décisions (meilleure époque) : 1,8 point
(87,3 contre 85,4 %) : pas de mémorisation. Coût : 141 ms par trou en médiane (processeur, un fil), comme F4 (134).

### 3.3 — Ce que ça dit déjà

- **La copie de forme rend le squelette plus souvent juste : +3,8 points au dev, +4,6 au test** (scindé), surtout sur les trous de 4 à 12
  nœuds, ceux que F4 devinait mal. Mais **l'arbre identique ne suit qu'à moitié : +1,8 au dev, +0,6 au test**. Les squelettes gagnés sont ceux
  des gros trous, dont les feuilles (3 à 8 par trou) sont rarement toutes justes : à 4–6 nœuds, 28 % de squelettes justes donnent 7 %
  d'arbres identiques.
- **Le choix de la forme est le maillon faible de la voie « forme »** : quand la forme juste est parmi les 28 proposées (3 560 trous du dev),
  le pilote la pointe 1 934 fois (54 %), pointe une autre forme 875 fois, répond ⟨construire⟩ 751 fois (151 justes). Le témoin « première forme
  proposée » fait 35,2 % de squelettes justes : le choix appris le bat de 12 points, mais reste à 17 points du plafond de 79,7 %.
- La règle « premier candidat » égale ou bat encore le choix appris au pas 3 (26,6 contre 26,0) : comme dans F4.
- **Où le choix de la forme se trompe** (`g2m` scindé, 1 194 trous du dev dont la forme juste est proposée, parmi les 1 500 premiers ; script
  `choix_forme.py` du dossier de travail) : forme juste pointée 600 (50 %), ⟨construire⟩ 261, autre forme 333. Des 333 erreurs, **306 pointent
  une forme du fichier au même site** (la bonne y est aussi pour 241) : le pilote hésite entre deux sous-arbres voisins du même rôle ; la forme
  pointée est plus petite que la juste 172 fois, plus grande 98 fois ; la juste est classée 2ᵉ par le réseau 134 fois. Exemple (networkx,
  `Graph.add_edges_from`, `datadict = ⟨TROU⟩(v, self.edge_attr_dict_factory())`, retiré `self._adj[u].get`) : la forme juste est le candidat
  n° 2 du fichier ; le pilote prend une forme plus petite du même site (deux feuilles, `self` et rien), pas `self._adj[u].get`. Comme pour les
  feuilles dans F4, le contexte du trou ne suffit pas à départager deux formes plausibles.

## 4. Le transfert vers les vrais commits (le bon endroit donné)

### 4.1 — Ce qu'on mesure, sur un cas

Une **valeur neuve** d'un commit (M1, `mesures.couverture_code.valeurs_situees`) est un texte qui apparaît dans le fichier d'après sur un nœud
créé ou renommé par le commit. Exemple (CommitPackFT) : `parser.add_argument("--n", type=int)` devient `parser.add_argument("--n", type=int,
default=10)` ; les valeurs neuves sont `default` et `10`, sur l'`argument_nommé` créé. `code_trous_commits` en fait un trou : on remonte du nœud
de la valeur vers la racine jusqu'au premier nœud Y dont le parent existait avant le commit (apparié par `differences.apparier`) — ici
l'`argument_nommé` entier, sous l'`appel` apparié. Le trou est posé dans le fichier d'AVANT (celui de la base `code-commitpackft`, rien du
commit n'y est) sous cet appel, au rôle de Y ; la cible est Y. Le pilote de trous joue seul ; on compte, par valeur, **produite à sa place**
(squelette juste et la feuille de cette valeur au bon texte) et **écrite dans le trou** (le texte est une des feuilles écrites, à n'importe
quelle place).

**Correction faite ici** : quand le nœud d'avant qui occupe le même rôle et le même rang que Y est toujours dans l'après (apparié à un autre
nœud), Y a été INSÉRÉ devant lui, il ne le remplace pas — exemple : une instruction ajoutée en tête d'un corps de fonction, l'ancienne première
instruction passe au rang 1. Le code d'avant la retirait (un trou faux, et le nœud était souvent écarté comme « contient un calque ») ; c'est
maintenant une insertion.

### 4.2 — Les chiffres

`g2m` scindé (100 000 puis 300 000 trous) contre le `g2m` de F4, sur les mêmes trous (`code_trous_commits --scinde`, dev + test ; fichiers
`poc/data/mesures/pilote.trous-p3b-commits.{cortex,commitpackft}.dev+test.pilote-trous-p3b-g2m-100k-s.*`).

**Combien de valeurs neuves deviennent un trou.** Cortex (100 commits, 331 fichiers Python) : 62 290 valeurs neuves, **6 941 dans un trou
(11,1 %)** ; le reste est hors du périmètre du pilote de trous : 42 075 dans une fonction ou une classe neuve (un commit de Cortex ajoute surtout des
fonctions entières), 9 752 dans un sous-arbre de plus de 12 nœuds, 2 880 hors d'un corps de fonction, 558 sur le nom d'une définition. CommitPackFT
≤ 40 opérations (1 928 fichiers) : 8 493 valeurs, **2 651 dans un trou (31,2 %)** ; hors : 3 284 hors d'un corps de fonction, 1 371 dans une
définition neuve, 975 dans plus de 12 nœuds. La correction des insertions a requalifié 3 864 valeurs de Cortex et 1 951 de CommitPackFT.

| | trous | squelette juste | arbre identique | valeurs produites à leur place | écrites dans le trou | trous dont toutes les valeurs sont produites |
|---|---|---|---|---|---|---|
| Cortex — P3-b `g2m` scindé | 3 331 | 987 (29,6 %) | 37 | **101 / 6 941 (1,5 %)** | 499 | 37 |
| Cortex — P3-b `g2m` scindé, 300 000 trous | 3 331 | 1 048 (31,5 %) | 58 | **127 (1,8 %)** | 526 | 58 |
| Cortex — F4 `g2m` | 3 331 | 904 (27,1 %) | 38 | 64 (0,9 %) | 487 | 38 |
| CommitPackFT — P3-b `g2m` scindé | 1 509 | 417 (27,6 %) | 18 | **42 / 2 651 (1,6 %)** | 296 | 18 |
| CommitPackFT — P3-b `g2m` scindé, 300 000 trous | 1 509 | 434 (28,8 %) | 24 | **52 (2,0 %)** | 310 | 24 |
| CommitPackFT — F4 `g2m` | 1 509 | 382 (25,3 %) | 22 | 44 (1,7 %) | 290 | 22 |

Par sorte de valeur (Cortex, P3-b ; valeurs / produites à leur place) : référence 2 966 / 82, chaîne 1 157 / 1, définition (nom d'une variable
neuve) 864 / 5, attribut 599 / 2, commentaire 422 / 0, constante 252 / 4, nombre 223 / 6, mot-clé 211 / 1. Sur CommitPackFT : référence 935 / 34,
attribut 483 / 2, chaîne 427 / 2, nombre 104 / 0.

**Les cas lus.** Les 18 trous de CommitPackFT entièrement produits sont des simplifications où la valeur neuve est un nom déjà visible :
`isinstance(result, versions.Controller)` → `result` (« Change assertTrue(isinstance()) by optimal assert ») ; `int(row)` → `row` (« Remove useless
conversion ») ; `metdata` → `metadata` (« Correct bug with metadata ref » : la faute de frappe corrigée en pointant le nom défini). Une valeur non
produite, typique : « Use order in all sponsors view query » ajoute l'argument `'order'` ; le pilote copie la bonne forme (un `littéral {str}`,
squelette juste) mais n'écrit aucun texte — la chaîne `'order'` n'est ni dans la portée ni dans un candidat de copie, et le pilote de trous ne lit
pas le message du commit, où le mot `order` est écrit. Sur Cortex, les 101 valeurs produites sont à 81 % des références déjà visibles (`self`,
`i`, `mots`) dans un trou dont les autres valeurs ne le sont pas : `roles[i]` à la place de `parties_vec[i]`.

**Ce que ça dit.** Le bon endroit donné, le modèle de trous ne produit presque aucune valeur neuve d'un vrai commit : 1,5 % sur Cortex, 1,6 % sur
CommitPackFT au `g2m` 100 000 (1,8 et 2,0 % au `g2m` 300 000), comme F4 (0,9 et 1,7 %). Le seul gain qui suit le volume est sur Cortex : trous
entièrement produits 37 → 58 (F4 38), presque tous des références déjà visibles. La copie de forme y garde son effet sur le squelette (+2,5 points sur Cortex, +2,3 sur CommitPackFT), sans
effet sur l'arbre. Deux raisons, mesurées : (1) la valeur neuve d'un commit est d'abord une chaîne, un attribut ou un nom neuf (M1 : 60 % hors du
message et du fichier d'avant) — le pilote de trous ne sait écrire que ce qu'il pointe ; (2) 89 % des valeurs neuves de Cortex sont hors de portée
d'un trou de 12 nœuds dans une fonction existante.

## 5. Lecture

### 5.1 — Deux cas concrets

**Un trou rempli par copie de forme** (dev, elasticsearch, `dsl/types.py`, `GeoHashLocation.__init__`, l. 1160) :

```python
    def __init__(self, *, geohash: Union[str, DefaultType] = DEFAULT, **kwargs: Any):
        if ⟨TROU⟩:
            kwargs["geohash"] = geohash
        super().__init__(kwargs)
```

Le corrigé est `geohash is not DEFAULT` (3 nœuds : une `comparaison {is not}` dont la gauche et la droite sont des `nom`). F4, qui devine le
squelette décision par décision, construit `geohash is not None` : la droite devient un `littéral`, la forme la plus fréquente à cette place dans le
corpus — squelette faux. P3-b voit parmi ses candidats, en n° 0, `_name is not DEFAULT`, écrit plus haut dans le même fichier au même site (`si |
condition`) ; il le pointe, ce qui pose les 3 nœuds d'un coup, puis pointe au pas 2 les deux noms visibles `geohash` et `DEFAULT` : arbre identique
(aux `g2m` 100 000 et 300 000). Le texte copié n'est pas le texte voulu (`_name` ≠ `geohash`) : seule la forme est reprise, les feuilles sont refaites.

**Une valeur neuve de commit, produite puis non produite** (CommitPackFT, le bon endroit donné) :
- produite — « Correct bug with metadata ref », `playa/web/templatetags.py` : `'%s - %s' % (metdata['artist'], metadata['title'])` devient
  `(metadata['artist'], …)`. Le trou est le `nom` `metdata` ; le pilote pointe le paramètre visible `metadata` : valeur produite à sa place ;
- non produite — « Use order in all sponsors view query », `wafer/sponsors/views.py` : `order_by('packages', 'id')` devient
  `order_by('packages', 'order', 'id')`. Le trou est l'argument inséré ; le pilote choisit la bonne forme (un `littéral {str}` : squelette juste)
  mais n'écrit aucun texte : `'order'` n'est ni un nom visible ni dans un candidat de copie. Le mot `order` est dans le message du commit, que le
  pilote de trous ne lit pas.

### 5.2 — Les réponses

- **La copie de forme bat-elle le squelette deviné ?** Oui pour le squelette, à volume égal : `g2m` 100 000 scindé 47,2 / 45,1 % contre F4 43,4 /
  40,5 (+3,8 / +4,6 points), surtout sur les trous de 4 à 12 nœuds. **À peine pour l'arbre identique** : 26,0 / 21,0 contre 24,2 / 20,4 (+1,8 /
  +0,6). Le plafond de la copie de forme (forme juste parmi les ≤ 28 proposées) est **79,7 % au dev, 79,1 % au test** ; quand la forme juste est
  proposée, le pilote la pointe une fois sur deux (50 % sur 1 194 trous lus, `g2m` 100 000 scindé), et quand il pointe une forme elle est juste
  62 à 65 % du temps : le choix entre deux formes du même site du fichier est sous-déterminé,
  comme le choix des feuilles dans F4.
- **À quelle taille, quel volume la courbe monte-t-elle ?** Par le volume, pas par la taille (à ce budget de calcul) : `g2m` 100 000 → 300 000 :
  arbre identique 26,0 → 27,9 au dev, 21,0 → 23,5 au test, squelette 47,2 → 49,1 / 45,1 → 46,7, feuilles de portée à l'oracle 65,2 → 68,0 %. Le
  `g8m` à 100 000 trous (4 époques) reste sous le `g2m` (25,2 / 20,2), le `g8m` à 300 000 l'égale (27,7 / 23,0) : 4 fois plus de paramètres
  n'apportent rien à ce volume. Écart train / dev ≤ 2 points partout : aucune mémorisation, la courbe du
  volume n'est pas saturée. **Condition du `g30m` (300 000 + `g8m` bat F4 de ≥ 5 points)** : non remplie (+3,5 / +2,6) ; le meilleur modèle
  mesuré, le `g2m` 300 000, est à +3,7 / +3,1. Ce qui ferait monter la courbe, d'après les cas lus : plus de trous (la courbe du volume monte encore de
  ~2 points par ×3), et des candidats de forme mieux départagés, pas un réseau plus gros.
- **Les vrais commits** : le bon endroit donné, 1,8 % des valeurs neuves de Cortex et 2,0 % de CommitPackFT sont produites à leur place
  (`g2m` 300 000) ; F4 0,9 et 1,7 %. Ce qui manque n'est pas la forme : c'est la valeur — chaîne, attribut ou nom neuf, que ni la portée ni la copie ne
  contiennent, et le message du commit n'est pas dans le calque du trou. Et 89 % des valeurs neuves de Cortex sont hors de portée d'un trou de ≤ 12
  nœuds dans une fonction existante (fonctions neuves entières).

## Journal

- 18 h 00 — reprise. L'agent précédent avait lancé une table « site → formes les plus fréquentes » (`prior_sites.py`), jamais écrite : refaite dans
  `TableDesSites` (110 s sur 1 014 046 trous du train, 73 sites, 65 169 formes vues, 1 344 gardées : 64 par site).
- 18 h 10 — plafond dev (13 s à 4 ouvriers) et test (13 s). Contrôle de la forme 9 454 / 9 454.
- 18 h 12 — l'action `copier_forme` codée ; démonstrations du dev : 4 466 trous en 40 s à 4 ouvriers, **5 Ko par trou** compressé (F4 : 76 Ko non
  compressé), forme juste proposée 3 560 / 4 466 (79,7 %, comme le plafond). Lancées : test, puis le train en trois tranches de 100 000 (le même tirage que
  F4 : les 100 000 premiers sont ses trous).
- 19 h 20 – 19 h 45 — démonstrations scindées (`scinder`), `train-bs`, `train-cs`, `devs`, `tests` ; entraînements `g2m` 100 000 (8 époques,
  3 756 s), `g8m` 100 000 (arrêté après 2 époques), `g2m` 100 000 scindé (6 époques, 3 919 s) ; `g8m` 100 000 et 300 000 scindés : mémoire de la
  carte épuisée (part 0,25 et 0,4, carte partagée avec trois autres entraînements).
- 20 h 30 — reprise par un nouvel agent (l'agent précédent s'est arrêté sur une expiration d'authentification) ; les deux commits en attente
  poussés (0414315) ; mesures du `g2m` scindé (dev 222 s, test 274 s) ; `g8m` 100 000 scindé relancé (part de la carte 0,55, 4 époques), puis
  `g8m` 300 000 scindé (3 époques) ; `g2m` 300 000 scindé en cours (3 époques). Correction des insertions dans `code_trous_commits`.
- 20 h 55 — commits : Cortex 539 s, CommitPackFT 133 s (4 ouvriers) ; P3-b produit 101 / 6 941 et 42 / 2 651 valeurs (F4 64 et 44). Compte
  « trous dont toutes les valeurs sont produites » ajouté au résumé.
- 22 h 20 — `g8m` 100 000 scindé : 4 époques en 4 758 s ; mesuré (dev 25,2, test 20,2 d'arbres identiques) ; `g8m` 300 000 scindé lancé à 21 h 58.
- 22 h 30 — `g2m` 300 000 scindé : 3 époques en 6 105 s (dev « pas justes » 50,0 → 54,1 → 55,6 %) ; mesuré : dev 27,9, test 23,5 d'arbres identiques (F4 24,2 / 20,4), squelette 49,1 / 46,7 ; commits lancés avec lui.
- 22 h 42 — commits au `g2m` 300 000 scindé : Cortex 127 / 6 941 valeurs, 58 trous entièrement produits ; CommitPackFT 52 / 2 651, 24. `g8m` 300 000 : époque 1 en 2 588 s (dev « pas justes » 48,8 %).
- 00 h 17 (3 novembre) — `g8m` 300 000 scindé : 3 époques en 7 038 s ; mesuré : dev 27,7, test 23,0 (comme le `g2m` 300 000) ; `g30m` non lancé (seuil non atteint). Commits non refaits au `g8m` (il n'est pas meilleur ; machine à charge 42).
