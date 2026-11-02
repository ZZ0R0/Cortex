# PLAN-FUSION F4 — le choix de la copie appris sur les trous, avec le pilote à graphe (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre 2026 à 01 h 25 par le coordinateur. Périmètre : `poc/pilote/code_trous*.py` (neufs), `poc/tests/test_pilote_code_trous.py` ;
rien dans `takalaya/`, `poc/reflexion/`, les bases `code-*.rkyv` ; `poc/trous/`, `poc/connaissance/`, `poc/pilote/code_graphe.py` lus seulement.

**De quoi on parle.** Un **trou** (P3, `poc/trous/`) est une fonction du corpus dont on a retiré un sous-arbre (un appel, une condition, un
argument… 1 à 12 nœuds) ; la tâche est de le recréer. Le **pilote à graphe** (F2, `poc/pilote/code_graphe.py`) est un petit réseau qui lit un
calque de travail — des nœuds de takalaya reliés par leurs arêtes réelles — par propagation (3 tours d'attention par rôle d'arête), puis
décide en POINTANT un candidat. **F4** pose chaque trou comme une tâche de ce pilote, en ajoutant au calque les **candidats de copie** : des
sous-arbres déjà écrits, de même forme que le squelette à remplir, trouvés dans le fichier, le dépôt ou le corpus (`formes_proches` de P2),
et mesure si le réseau apprend à choisir le bon — contre la borne de P3 (94,8 % des trous reconstructibles sans lettre libre, 89,9 % en copie
ancrée, 62,1 % sans copie) et deux témoins.

## 0. Chiffres bruts

(à remplir au fil du travail)

## 1. Un trou comme tâche du pilote à graphe (`poc/pilote/code_trous.py`)

### 1.1 — Le cas réel, de bout en bout

Trou du dev `commitpackft:1941:1209:appel` : CommitPackFT, dépôt `EmilStenstrom__nephele`, fichier `providers/output/terminal.py`, méthode
`Provider.output`, ligne 33. La fonction avec le trou (extrait) :

```python
            plot = data.get("plot", None)
            if plot:
                text = textwrap.wrap('Plot: "' + data.get("plot", "-") + '"', width=80, initial_indent="  ", subsequent_indent="  ")
                ⟨TROU⟩
            print()
```

Le texte retiré est `print("\n".join(text))` : un `appel` au rôle `valeur` d'une `instruction_expression`, 6 nœuds, 4 feuilles de texte.
La cible de P3, nœud par nœud : `appel@valeur` → `nom@fonction {contexte=lecture}` [nom=`print`, origine portée / natif] ;
`appel@argument#1` → `attribut@fonction {lecture}` [nom=`join`, origine import / méthode d'un type natif] → `littéral@objet {sorte=str}`
[texte=`"\n"`, origine copie / corpus] ; `nom@argument#1 {lecture}` [nom=`text`, origine portée / fonction].

**Le calque de travail au pas 1 : 275 nœuds, 300 arêtes (600 avec les inverses).** Ce qu'il y a dedans :

- **268 nœuds de la base** (`genre 0`) : les 107 nœuds de la fonction `output` hors du trou (ses instructions, appels, noms, littéraux —
  lus par `calque_members` puis UNE lecture `neighbors_packed` des arêtes sortantes), la fonction, sa classe `Provider`, le fichier ; puis les
  **noms visibles au site** (`visible_names(fonction, nœuds du trou exclus)`, D142 / D146) : 5 de la fonction (`data`, `movie_data`, `plot`,
  `self`, `text`), 2 de la classe (`output`, `process_data`), 5 du fichier (`IDENTIFIER`, `OutputProvider`, `Provider`, `print_function`,
  `textwrap`), **159 natifs** (le calque `python:natifs` du dépôt : `print`, `len`, `None`…) ;
- **6 pseudo-nœuds littéraux** (`genre 4`) : les littéraux du fichier hors de la fonction (leur texte est leur valeur) ;
- **1 marque `⟨TROU⟩`** (`genre 1`), attachée à l'`instruction_expression` parent par l'arête `valeur` (le rôle du site) et par `site`.

Chaque nœud porte une ligne de 22 entiers : genre, type, rôle de structure sous son parent, un attribut (contexte, opérateur, sorte…), rang
dans le rôle, profondeur (fichier 0, classe 1, fonction 2, instruction 3…), nombre de parties (en tranches), 8 drapeaux (calque, neuf, rempli,
hors base, natif, parent du site, racine du squelette, la fonction), 6 jetons du nom, 8 jetons du texte. Aucun trait de contexte écrit à
la main : ce qu'un nœud est pour le trou passe par les arêtes (`visible:fonction`, `visible:natif`, `site`…). Les arêtes : les rôles de
structure du schéma (`corps#k`, `argument#1`, `fonction`, `objet`, `valeur`, `cible#1`…) avec leur rang, `dans` (vers le calque), `référence`
(d'un `nom` vers sa définition), `appelle`, et les arêtes propres au trou (`site`, `visible:<provenance>`, `copie:<provenance>`,
`même_place`, `rempli`, `module`, `membre`) ; chacune avec son inverse.

**Pas 1, le squelette : 21 décisions**, toutes avec un candidat juste (le masque = les règles du schéma : `FAMILLE_VISEE` pour les types
qu'un rôle accepte, `parties_du_schema` pour les rôles d'un type) :

| # | décision | contexte | candidats | attendu |
|---|---|---|---|---|
| 1 | type | rôle `valeur` | les 22 types d'expression (hors calques) | `appel` |
| 2 | enfant | type `appel` | `fonction`, `argument`, `mot_clé`, `commentaire`, FIN | `fonction` |
| 3 | type | rôle `fonction` | 22 types | `nom` |
| 4 | attr | clé `contexte` | `lecture`, `écriture`, `importation`, `capture`, `annotation`, `déclaration`, `suppression`, ⟨absent⟩ | `lecture` |
| 5 | enfant | type `nom` | FIN | FIN |
| 6 | enfant | type `appel` | `argument`, `mot_clé`, `commentaire`, FIN (`fonction` est pris : non ordonné) | `argument` |
| 7–14 | … | | le second `appel`, son `attribut` {lecture} → `littéral` {sorte : 9 valeurs + ⟨absent⟩} … | |
| 15–20 | … | | `argument` → `nom` {lecture}, FIN | |
| 21 | enfant | type `appel` | `argument`, `mot_clé`, `commentaire`, FIN | FIN |

Les attributs décidés sont ceux que ≥ 2 % des nœuds d'un type portent et qui ont ≤ 40 valeurs (inventaire sur 50 000 trous du train) :
`contexte` (nom, attribut, accès_indicé, liste, n_uplet, étoilé), `sorte` (littéral), `opérateur` (opérations), `opérateurs` (comparaison, la
liste entière comme une valeur), `parenthèses`, `simple`, `conversion`, `guillemet`, `préfixe`. `texte_fstring` (46 textes longs),
`multiligne` (1,5 %) ne sont pas décidés : un trou qui en a un ne peut pas être strictement identique (compté).

**Pas 2, les feuilles visibles : 4 décisions, 202 candidats chacune** (159 natifs + 12 définitions + 25 littéraux de la fonction + 6 du
fichier + ⟨ailleurs⟩). `print` → le natif `print` (juste) ; `join` → ⟨ailleurs⟩ (juste : rien de visible ne s'appelle `join`) ; `"\n"` →
⟨ailleurs⟩ (juste) ; `text` → la variable `text` de la fonction (juste). Le squelette est posé dans le calque (6 nœuds neufs, arêtes
`fonction`, `argument#1`, `objet`…), la racine remplace la marque.

**Pas 3, la copie : 2 décisions.** Les feuilles `print` et `text` étant connues, la forme du squelette entier (`appel{fonction: nom,
argument#1: appel{fonction: attribut{objet: littéral}, argument#1: nom}}`, empreinte `18ca6bd8f90bc196`, 4 places) est cherchée dans les six
bases avec au moins 2 places égales (`Corpus.egalites`) ; la forme du sous-arbre `attribut{objet: littéral}` (2 places, aucune connue) est
cherchée sans ancre (un échantillon de 400 nœuds par base, par id). 17 candidats sont ajoutés (34 nœuds de genre 2 avec leurs arêtes), chacun
relié au nœud du squelette par `copie:corpus` (rang = places égales) et feuille à feuille par `même_place`. La décision `join` a 18
candidats : 11 portent `join` (justes), 7 `format` ; la décision `"\n"` a 18 candidats : `''`, `" "`, `""`, `", "`, `"+"`, `'.'`…, **aucun
`"\n"`** → ⟨texte⟩ attendu. C'est le cas que la borne de P3 compte « copie non ancrée » : le générateur a trouvé `"\n".join` dans
`0compute__xtraceback/setup.py` parce qu'il connaissait la valeur ; sans la valeur, l'échantillon de 400 `X.Y` à littéral ne le contient pas.
Ce que ça dit : la copie non ancrée (94,8 − 89,9 = 4,9 points de la borne) demande un classement des candidats par fréquence de leurs
feuilles, que l'index des formes de P2 ne donne pas (§7).

Calque final : 335 nœuds, 404 arêtes ; 847 ms pour ce trou à froid (pages de l'archive), **6,0 ms en médiane à chaud sur 200 trous de dev
(p90 20 ms)**, dont `egalites` 1 à 3 ms par forme.

### 1.2 — Les trois pas, en général

- **Pas 1 (squelette)** : décisions `type` / `attr` / `feuilles` (si le type a plusieurs variantes de clés : `argument_nommé` avec ou sans nom) /
  `enfant` en profondeur d'abord, rôle par rôle jusqu'à FIN ; les enfants dans l'ordre du texte ; un rôle non ordonné déjà pris sort des
  candidats. Le nœud de chaque décision est le parent du site (le squelette n'existe pas encore dans le calque : la suite causale des décisions
  porte la structure).
- **Pas 2 (feuilles visibles)** : pour chaque feuille (ordre préfixe), candidats = définitions visibles + littéraux + feuilles déjà remplies du
  squelette (`for x in xs: f(x)` : le `x` lu pointe le `x` créé) + ⟨ailleurs⟩ ; est juste tout candidat dont la valeur (nom de la définition,
  texte du littéral) est celle de la cible ; ⟨ailleurs⟩ est juste quand aucun ne la porte. La décision porte le vecteur propagé du nœud du
  squelette qu'elle remplit.
- **Pas 3 (copie)** : seulement si une feuille est ⟨ailleurs⟩. Candidats de copie pour chaque nœud composé du squelette qui a une feuille vide
  (≤ 12 feuilles) : `egalites` ancrées sur les feuilles connues, hors du trou, hors des fichiers non autorisés (dev / test de P3, talons, autre
  version du fichier : le même masque `preparation.npz` que le générateur — donc **aucune fuite** : un candidat vient toujours d'un fichier côté
  train, ou du fichier du trou), au plus 6 du fichier, 6 du dépôt, 8 du corpus par forme, 24 par trou ; plus, pour la feuille `nom` d'un
  `attribut` dont l'objet est un nom importé (`textwrap.wrap`), les membres du module (`Corpus.module`, `calque_members`, ≤ 96). Décision par
  feuille vide : la feuille d'un candidat à la même place, un membre, ou ⟨texte⟩.

Ce que le pilote ne fait pas ici (compté comme ⟨texte⟩) : écrire ou éditer des lettres (nom nouveau, littéral édité, chaînes neuves), les
méthodes des types natifs (`", ".join` : la cible dit « import / méthode d'un type natif »), les paramètres nommés d'une fonction du fichier.

### 1.3 — Le réseau (`code_trous_reseau.py`)

`PiloteTrous` : plongement des lignes (genre, 3 symboles avec vecteur de place, rang, profondeur, parties, drapeaux, moyenne des jetons du
nom et du texte) → k = 3 tours de `code_graphe.Propagation` (attention par rôle d'arête, un nœud « résumé » qui reçoit tout) → décodeur
causal (1 ou 2 couches, attention croisée sur le calque) dont l'entrée d'une décision est : son genre (type / attr / enfant / feuilles /
feuille / copie), son contexte (le rôle à remplir, la clé de la feuille, le type dont on choisit l'enfant), le vecteur propagé du nœud
concerné, le vecteur du candidat choisi à la décision d'avant, la position → une requête ; score d'un candidat = requête · (vecteur du nœud
désigné + plongement du symbole + plongement du rang). Perte : −log de la probabilité totale des candidats justes (plusieurs définitions
peuvent porter la même valeur). Tailles : **g04m d = 48, 1 couche de décodeur : 408 816 paramètres ; g2m d = 128, 2 couches : 1 948 672**
(vocabulaire de 344 symboles, 131 rôles d'arête, 6 000 jetons).

Les démonstrations sont écrites compactes (`compacter` : lignes int16, arêtes int32, candidats int32 avec le drapeau « juste », décalages) par
tranches de 256 trous dans chaque ouvrier — un premier essai qui gardait les listes Python de candidats a monté chaque ouvrier à 8,3 Go
(50 Go pour six : arrêté à 01 h 56, la machine à 2,5 Go libres) ; en tableaux, 76 Ko par trou sur le disque (91 Mo pour 1 200 trous).

## 2. Les démonstrations (`code_trous demonstrations`, 6 ouvriers, `poc/lancer.sh`)

Tirage : les trous du jeu principal (rang ≤ 3) mélangés à la graine 20261101, les 100 000 premiers côté train (deux tranches de 50 000 :
`train-a`, `train-b`), tout le dev (4 466) et tout le test (4 988). Chaque trou donne 2 ou 3 pas (le pas 3 seulement si une feuille n'est pas
visible). Ce qui est écrit par pas : les lignes (int16), les arêtes (int32, indices de ligne, rôle d'arête, rang), les décisions (genre,
contexte, nœud) et leurs candidats (ligne ou −1, symbole, rang, juste).

| côté | trous demandés | gardés | exclus | pas | décisions | avec un pas 3 | candidats de copie | membres de module | nœuds / trou | arêtes / trou | ms / trou / ouvrier | durée |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| train | 100 000 | **99 978** | 22 | **239 736** | 1 613 189 | 40 778 (40,8 %) | 554 260 | 273 691 | 345 | 384 | 8,0–8,3 | 2 × 228 s |
| dev | 4 466 | 4 465 | 1 | 10 562 | 70 134 | 1 669 (37,4 %) | 23 150 | 17 117 | 344 | 382 | 6,8–7,3 | 19 s |
| test | 4 988 | 4 988 | 0 | 12 184 | 81 477 | 2 245 (45,0 %) | 31 662 | 13 180 | 340 | 381 | 6,9–7,4 | 23 s |

Les 23 trous exclus : une décision sans candidat juste — le type de la cible n'est pas dans la famille que `FAMILLE_VISEE` donne au rôle
(un `nom` au rôle `cible` d'un `for` est bien une expression ; les cas exclus sont des rôles de structure hors table), ou un rôle d'enfant que
`parties_du_schema` ne donne pas au type. 8,3 Go sur le disque (≈ 76 Ko par trou : les 345 nœuds × 22 colonnes, et les ~200 candidats de
chaque décision de feuille). Mémoire d'un ouvrier : ≈ 2,5 Go (les six bases en mmap, l'index du jeu, les tableaux de sa tranche).

## 3. Le plafond des candidats, sans réseau (`code_trous_mesurer plafond`)

**De quoi il s'agit.** Avant de regarder ce que le réseau apprend, on mesure ce que les candidats PERMETTENT : avec le squelette du
corrigé et les feuilles visibles du corrigé, pour chaque feuille, un candidat porte-t-il la valeur ? C'est le plafond de la boucle fermée ;
la borne de P3 (94,8 %) dit qu'une source existe quelque part dans le corpus, pas qu'elle est parmi les ≤ 24 candidats que le pilote voit.
Et le témoin **règle** (le premier candidat de copie : fichier avant dépôt avant corpus, places ancrées décroissantes) mesure ce qu'un choix
sans apprentissage donne.

| | dev (4 466 trous) | test (4 988) |
|---|---|---|
| borne P3 (reconstructibles) | 94,9 % | 95,1 % |
| **plafond des candidats, sans lettre libre** | **79,0 %** | **77,4 %** |
| règle « premier candidat », sans lettre libre | 74,6 % | 70,8 % |

Lecture : sur le dev, 79,0 % des trous ont toutes leurs feuilles pointables atteignables (visibles au pas 2, ou dans un candidat de copie ou
un membre de module au pas 3) et aucune feuille irréductible ; la règle en obtient 74,6 %. **La marge laissée au choix appris est de 4,4 points
(dev) à 6,6 points (test) ; l'écart à la borne (16 à 18 points) est dans l'ensemble des candidats, pas dans le choix.**

Par origine de feuille (dev ; test entre parenthèses) :

| origine | feuilles | visible au pas 2 | copiable ou membre au pas 3 | atteignable | règle juste |
|---|---|---|---|---|---|
| portée | 8 090 | 96,0 % (93,2) | 1,2 % | **97,2 %** (96,4) | 96,9 % |
| copie | 1 998 | 36,9 % (38,5) | 32,6 % (33,4) | **69,5 %** (71,9) | 60,5 % (63,8) |
| import | 504 | 12,5 % | 61,1 % (66,4) | **73,6 %** (79,3) | 52,8 % |
| littéral égal | 165 | 89,1 % (78,3) | 0,6 % | 89,7 % (78,3) | 89,1 % |
| littéral édité | 187 | 0 | 0 | 0 (hors de ce pas : il faut éditer) | 0 |
| nom nouveau | 59 | 64,4 % (le nom est aussi lu ailleurs) | 0 | 64,4 % | 64,4 % |
| irréductible | 258 | 3,5 % | 0 | 3,5 % | 3,5 % |

Ce que ça dit, cas par cas :
- **portée, 2,8 % non atteignables** : les sous-origines « paramètre d'une fonction du fichier » (`f(k=…)` : le mot-clé `k`, 47 feuilles du dev),
  « lu ailleurs dans la fonction » sans nœud de définition, et des membres de classe que `calque_members` ne liste pas (attributs posés par
  `self.x = …` dans une autre méthode : la variable est dans la méthode, pas dans la classe).
- **copie, 30 % non atteignables** : 36,9 % des feuilles que P3 classe « copie » sont en fait visibles (la valeur existe aussi dans la portée ou
  les littéraux — P3 classe par la première voie pour la feuille dans SON ordre, et sa portée exclut ce que la nôtre inclut) ; 32,6 % sont dans
  un candidat ancré ; les 30 % restants sont le cas `"\n".join` du §1.1 : la forme n'a pas d'ancre, et l'échantillon de 400 nœuds par base ne
  contient pas la valeur. **La règle est juste pour 60,5 % des feuilles de copie, le plafond est 69,5 % : 9 points pour l'apprentissage.**
- **import, 26 % non atteignables** : les membres d'un module ne sont cherchés que pour `attribut{objet: nom importé}` ; `os.path.join`
  (chaîne d'attributs), `from x import y` suivi d'un appel, les méthodes des types natifs (`", ".join`) ne le sont pas. **Règle 52,8 %,
  plafond 73,6 % : 21 points pour l'apprentissage** (le premier candidat de copie donne souvent un autre membre : `format` pour `join`).
- **littéral égal, 10 % non atteignables** : les littéraux du fichier sont bornés à 48 (les plus proches du trou en octets).

Par sorte de trou (dev, plafond / borne) : affectation 71,5 / 93,6 ; appel 69,3 / 92,3 ; argument 82,1 / 92,9 ; boucle 55,6 / 96,3 (27 trous) ;
condition 80,3 / 97,6 ; expression 86,3 / 97,1 ; retour 87,5 / 96,9. Les appels et les affectations (les trous à feuilles de copie et d'import)
sont les plus loin de la borne.

## 4. L'imitation (`code_trous_reseau`, carte, lot 64, 8 époques, 3 tours, les deux ensemble à 0,4 de la carte)

| réseau | paramètres | durée | perte finale | train décisions justes (en cours d'époque 8) | dev décisions justes | dev pas justes | pas 1 (squelette) | pas 2 (feuilles visibles) | pas 3 (copie) |
|---|---|---|---|---|---|---|---|---|---|
| g04m (d 48) | 408 816 | 2 294 s (287 s / époque) | 0,435 | 85,7 % | **85,1 %** | **46,1 %** (époque 7) | 39,2 % | 44,8 % | 67,8 % |
| g2m (d 128) | 1 948 672 | 2 710 s (355 s / époque) | 0,332 | 88,9 % | **86,3 %** | **50,0 %** (époque 7) | 43,8 % | 49,0 % | 69,1 % |

Un « pas juste » = toutes les décisions du pas justes, les décisions d'avant forcées sur le corrigé. Les courbes montent encore à l'époque 8
(g2m pas 1 : 35,1 → 43,8 ; pas 2 : 38,5 → 49,0 ; pas 3 : 66,3 → 69,1) : huit époques ne suffisent pas, et l'écart train / dev sur les
décisions reste petit (g2m 88,9 contre 86,3 ; g04m 85,7 contre 85,1) : **pas de mémorisation visible à cette taille sur 100 000 trous** (§4.1
pour la mesure propre).

Lecture par pas : le pas 3 (choisir la feuille d'un candidat de copie, ou ⟨texte⟩) est le plus facile (69 %) ; le pas 1 (deviner les 6 à 25
décisions du squelette d'un sous-arbre qu'on ne voit pas) et le pas 2 (deviner QUELLE définition visible va à chaque feuille) sont à 44 et 49 % :
ce sont des prédictions de code manquant, sous-déterminées par le contexte — `print(⟨?⟩)` peut recevoir `text`, `plot`, `data`… La borne de
P3 ne porte pas sur elles : elle suppose que l'on sait ce qu'on veut écrire et mesure si la valeur est atteignable par pointage. C'est pourquoi
la boucle fermée (§5) est aussi jouée **au squelette du corrigé** (variantes « oracle ») : le choix des feuilles seul.

### 4.1 — L'écart train / dev (le risque du plan : la mémorisation)

Les modèles finaux rejoués à l'imitation sur 19 930 pas du train (le fichier `train-a-0`) et sur tout le dev (10 562 pas) :

| réseau | décisions justes train / dev | pas justes train / dev | pas 1 | pas 2 | pas 3 |
|---|---|---|---|---|---|
| g04m | 85,8 / 85,0 (+0,8) | 47,3 / 46,1 (+1,2) | 39,1 / 39,2 | 46,9 / 44,8 | 68,7 / 67,8 |
| g2m | 89,1 / 86,3 (+2,8) | 55,5 / 50,0 (+5,5) | 47,2 / 43,5 | 56,5 / 49,4 | 74,0 / 69,4 |

Le 2 M commence à retenir son train (+5,5 points de pas justes), surtout aux feuilles visibles (+7) ; le 0,4 M non. Rien de comparable au
témoin texte de 33,6 M qui apprenait son train par cœur dès la 5ᵉ époque (`2026-11-01-temoin-sans-takalaya.md`) : ici les sorties sont des
pointeurs sur des nœuds, pas des lettres, et les paramètres ne portent aucun nom de nœud.

## Journal

- 01 h 25 — lecture du contexte (PLAN-FUSION, rapports P3 et F2, `trous/jeu.py`, `code_graphe.py`, `recherche.py`). Machine libre (charge 0,15,
  39 Go libres, carte 246 Mo occupés).
- 01 h 45 — `code_trous.py` écrit ; le cas réel montré (§1.1). Trois défauts corrigés : le natif `print` au-delà du plafond de 160 noms visibles
  (plafonds par provenance : 400 fonction, 160 classe / fichier / natifs) ; `texte_fstring` décidé comme un attribut (exclu : un attribut est
  décidé s'il est porté par ≥ 2 % des nœuds du type et a ≤ 40 valeurs) ; `neighbors_packed` avec les arêtes entrantes (14 millions d'arêtes
  pour 60 trous : un natif reçoit toutes les `référence` du dépôt) → sortantes seulement : 108 → 6 ms par trou.
- 01 h 52 — `code_trous_reseau.py` : 3 époques sur 300 trous de dev (processeur) : perte 1,73 → 1,07, décisions justes 63 → 69 %.
- 01 h 56 — démonstrations arrêtées : 8,3 Go par ouvrier (listes Python de candidats gardées jusqu'à la fin) ; compaction par tranches de 256
  trous ; relancées en deux tranches de 50 000.
- 02 h 05 — les candidats de copie sans ancre ne venaient que du fichier et du dépôt (donc rien pour `"\n".join`) : échantillon de 400 nœuds
  par base ajouté (par id : pas un choix) ; démonstrations relancées (train-a, train-b, dev, test).
- 02 h 19 — démonstrations faites (train 99 978 trous / 239 736 pas, dev 4 465, test 4 988 ; 8,3 Go) ; entraînements g2m et g04m lancés
  ensemble sur la carte (8 époques, lot 64, 0,4 de la carte chacun ; 6,3 Go occupés, 97 % d'utilisation).
- 02 h 35 — plafond des candidats sans réseau : dev 79,0 % (règle 74,6), test 77,4 % (règle 70,8), borne 94,9 / 95,1 (§3). Époque 1 :
  g2m 355 s, dev décisions justes 83,1 %, pas justes 41,5 % (pas 1 : 35,1, pas 2 : 38,5, pas 3 : 66,3) ; g04m 291 s, 82,1 / 38,6.
- 02 h 58 — entraînements finis : g2m dev décisions 86,3 %, pas justes 50,0 % (squelette 43,8, feuilles 49,0, copie 69,1) ; g04m 85,1 / 46,1.
  La mesure en boucle fermée est relancée avec les variantes au squelette du corrigé (premier essai sur 120 trous : au squelette du corrigé,
  modèle 37,5 % sans lettre libre, règle 38,3, sans copie 35,8 ; plafond des candidats 79 : le choix des feuilles visibles est le maillon faible).
