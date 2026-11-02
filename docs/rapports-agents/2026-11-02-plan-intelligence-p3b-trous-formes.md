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

## Journal

- 18 h 00 — reprise. L'agent précédent avait lancé une table « site → formes les plus fréquentes » (`prior_sites.py`), jamais écrite : refaite dans
  `TableDesSites` (110 s sur 1 014 046 trous du train, 73 sites, 65 169 formes vues, 1 344 gardées : 64 par site).
- 18 h 10 — plafond dev (13 s à 4 ouvriers) et test (13 s). Contrôle de la forme 9 454 / 9 454.
- 18 h 12 — l'action `copier_forme` codée ; démonstrations du dev : 4 466 trous en 40 s à 4 ouvriers, **5 Ko par trou** compressé (F4 : 76 Ko non
  compressé), forme juste proposée 3 560 / 4 466 (79,7 %, comme le plafond). Lancées : test, puis le train en trois tranches de 100 000 (le même tirage que
  F4 : les 100 000 premiers sont ses trous).
