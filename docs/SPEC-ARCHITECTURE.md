# SPEC — Architecture d'IA à couches segmentées

> Document de référence du projet. Il se creuse à chaque échange : on part du gros, on
> descend vers le petit, jusqu'à l'algorithme.
> Phase 1 — le projet idéal, moyens illimités.

**État de chaque point :**
`✅` décidé · `🔸` proposé, en attente de validation · `⬜` ouvert ·
`⏸` volontairement reporté après le POC

---

# 1. Vue d'ensemble

## 1.1 — Les trois parties

Le modèle est découpé en trois technologies distinctes, là où un LLM classique les fond
dans un seul bloc de poids.

| Partie | Rôle | Relatif à |
|---|---|---|
| **Intellect** | la réflexion | le modèle |
| **Mémoire court terme** | le contexte de travail | le projet |
| **Mémoire longue durée** | le savoir | le modèle |

`✅` Cette répartition du contenu est celle des LLM classiques. Elle n'est pas remise en
cause.

## 1.2 — Disposition physique

| Emplacement | Contenu |
|---|---|
| **VRAM** — mémoire de la carte graphique, rapide, limitée (16 Go sur RTX 5070 Ti) | l'intellect + la mémoire court terme |
| **RAM ou disque** | la mémoire longue durée |

`✅` Décidé.

## 1.3 — Le flux complet

```
texte humain
    │
    ▼
┌─────────────────────────────────────────────┐
│ INTELLECT — couche de lecture               │
│ traduit le SENS en suite de vecteurs        │
│ (jamais 1 mot = 1 vecteur)                  │
└─────────────────────────────────────────────┘
    │
    ▼  vecteurs
┌─────────────────────────────────────────────┐
│ INTELLECT — raisonneur vectoriel            │
│ pense en vecteurs, pas en mots              │
└─────────────────────────────────────────────┘
    │         ▲
    │         │ interroge / est nourri
    │    ┌────┴──────────────┬──────────────────┐
    │    │ MÉMOIRE COURTE    │ MÉMOIRE LONGUE   │
    │    │ (VRAM)            │ (RAM/disque)     │
    │    └───────────────────┴──────────────────┘
    ▼  vecteurs
┌─────────────────────────────────────────────┐
│ INTELLECT — décodeur verbal                 │
│ traduit les vecteurs en mots                │
└─────────────────────────────────────────────┘
    │
    ▼
texte humain
```

`✅` **On travaille en vecteurs du début à la fin.** Le texte n'existe qu'aux deux
extrémités, face à l'humain.

`✅` La traduction texte → vecteurs **n'est pas 1 pour 1**. Un mot ne donne pas un
vecteur. C'est le sens qui est traduit.

---

# 2. La représentation — la notion

Cette partie est transverse : les trois parties du modèle manipulent le même objet.

## 2.1 — Définition

`✅` **Une notion est une idée.** Concrètement : un mot, ou un ensemble de mots.

- `mémoire` est une notion
- `longue` est une notion
- `durée` est une notion
- `mémoire longue durée` est **une** notion, distincte des trois précédentes

`✅` Contre-exemple : « je suis là » n'est pas une notion. Toute suite de mots n'en est
pas une.

`✅` La notion n'est **pas** le token.

> **Token** : unité de découpe technique du texte, environ 4 caractères. Un mot long est
> coupé en plusieurs tokens. C'est un artefact d'implémentation, pas une unité de sens.

## 2.2 — Le vecteur d'une notion

`✅` **Une notion est représentée par ses liens pondérés vers d'autres notions.**

Forme : une liste de paires `(poids, identifiant de la notion cible)`.

Exemple concret, tiré de « robin aime les maths car c'est une science » :

```
math = [ (0.8, id:science), (0.6, id:calcul), (0.3, id:physique) ]
```

`✅` **On ne garde que les liens forts.** Dans la phrase d'exemple, aucun lien n'est
créé vers `une`, `car`, `les`, ni même `aime`. Le but est de ne pas alourdir l'espace.

### 2.2.1 — Ce que c'est géométriquement

Si chaque dimension de l'espace **est une notion**, alors `math` est un vecteur nul
partout sauf sur trois dimensions.

> **Vecteur creux** : vecteur dont presque toutes les valeurs sont nulles. On ne stocke
> que les non-nulles, sous forme de paires (dimension, valeur).

C'est donc un vecteur creux **dont les dimensions portent des noms**.

### 2.2.2 — Conséquence : l'auditabilité est récupérée

L'arbitrage posé au début du projet — *« mémoire vectorielle pure = machine-lisible, pas
humain-lisible, les deux ne peuvent pas être le même objet »* — **ne tient plus.**

- Un vecteur dense de 1 024 dimensions est illisible : aucune dimension ne signifie quoi
  que ce soit isolément.
- Un vecteur à dimensions nommées se lit en clair : « math est lié à science à 0,8 ».
  Un humain le lit et **peut le modifier** : changer un poids, couper un lien, en
  ajouter un.
- La recherche par proximité fonctionne aussi bien sur des vecteurs creux que denses.

`✅` C'est l'auditabilité et l'éditabilité de la thèse d'origine, obtenues sans rien
retirer à la machine.

### 2.2.3 — Points ouverts

`✅` **D'où viennent les poids de liens ?** Les sources sont en 5.6.3 ; la **formule** (poids dirigé, score de chemin par combinaison harmonique) est en **5.6.9**.

`⬜` **Où passe le seuil du « lien fort » ?** C'est lui qui décide de la taille de
l'espace.

### 2.2.4 — Ce qui est stocké sur une notion, et ce qui ne l'est pas

`✅` **Un seul objet est stocké : la liste de liens.** Pour la notion `guitare`, sur le
disque :

```
guitare → musique   0,81
guitare → corde     0,64
guitare → ampli     0,52
guitare → bois      0,31
```

*(Précision du 01/09, D38 takalaya : les `0,81` sont la lecture pondérée — le PMI,
recalculé par sommeil ; ce qui est stocké par lien est un **compte** entier de
co-occurrences. L'humain peut lire et éditer les deux — le compte directement, le
PMI via le compte.)*

Une centaine de lignes. Un humain les lit et peut en corriger une. ~800 octets par
notion. Sur 500 000 notions : **~400 Mo pour tout le graphe.**

`✅` **Ce qui n'est PAS stocké : une liste de nombres anonymes.** Un modèle neuronal, à
qui on fait lire un mot, sort une liste de plusieurs centaines de nombres dont aucun ne
signifie quoi que ce soit isolément — ni lisible, ni corrigeable par un humain, et ~3 Ko
par notion.

**Raison du rejet, dans l'ordre :**

1. **Trop lourd** — quatre fois la taille du graphe entier, pour une notion.
2. **Pas adapté à la tâche** — ce format sert à mesurer une ressemblance, pas à porter
   une structure qu'on inspecte et qu'on modifie.
3. **Il supprimerait l'éditabilité** — on pourrait afficher « guitare est proche de
   musique à 0,81 », mais si l'humain corrige ce nombre, il n'y a nulle part où l'écrire.

`✅` **Ce qu'on perd, assumé :** si le corpus écrit toujours `voiture` et jamais
`automobile`, leurs deux listes n'ont aucune ligne commune et le système les croit sans
rapport. Une liste de nombres aurait rapproché les deux ; la liste de liens ne le fait
pas.

### 2.2.5 — La question que ça reporte : adapter le transformer à ce format

Le raisonneur est prévu sur une base transformer (3.5). Un transformer calcule sur des
listes de nombres denses, pas sur des listes de liens nommés.

`⬜` **Comment faire fonctionner un transformer sur ce format est à cadrer le moment
venu.** Distinction à garder claire quand on y viendra :

- **le stockage reste la liste de liens** — c'est acquis, ce n'est pas rediscuté ;
- **le calcul, lui, peut avoir besoin de densifier temporairement** pour tourner, sans
  que rien de dense ne soit jamais écrit sur le disque.

Ce sont deux choses différentes. Rejeter le stockage dense n'interdit pas un calcul qui
densifie en mémoire le temps d'une opération.

## 2.3 — Les groupes de notions

`✅` **Un groupe de notions obtient son propre point** — sa propre position, son propre
poids, et la liste des identifiants de ses composants.

`mémoire longue durée` est un point à part entière, qui référence `mémoire`, `longue`,
`durée`.

### 2.3.1 — Pourquoi un point et pas seulement un lien renforcé

L'alternative écartée était : ne pas créer de point, mais renforcer les liens entre les
trois notions existantes.

Elle casse la fonction d'adressage. Celle-ci ne fait qu'une chose : comparer des
distances entre **positions**. Un lien n'a pas de position, il n'y a rien à comparer.

Cas concret — l'intellect cherche « comment le modèle retient sur plusieurs mois » :

| Solution | Résultat |
|---|---|
| Lien renforcé | remonte `mémoire` (0,31), `durée` (0,44), `longue` (0,61), noyés parmi tous les autres points sur la mémoire. Le concept cherché n'est **pas** dans le classement, il n'est pas un point. Il faut ensuite parcourir les liens — une deuxième opération, sur une autre structure. |
| Point composite | remonte `mémoire longue durée` à 0,12, en tête, en **une** opération. |

`✅` Le point composite contient déjà l'information du lien, puisqu'il porte les
identifiants de ses composants. Il donne le lien **et** l'adressabilité.

### 2.3.2 — Les liens d'un point composite

`✅` Les liens de `guitare électrique` **ne sont pas la combinaison** des liens de
`guitare`, `électrique`. Combiner trois listes de sens sans rapport donne une liste qui
ne désigne rien.

`✅` **Ils sont comptés sur l'expression elle-même**, traitée comme une unité : où
apparaît « guitare électrique », et à côté de quoi. Exactement la même opération que pour
une notion d'un seul mot.

C'est le prolongement direct de 2.2.4 : il n'y a qu'une sorte d'objet stocké sur une
notion, et il se construit de la même façon quelle que soit la longueur de la notion.

### 2.3.3 — Quels groupes deviennent des points

Toute suite de mots voisins ne peut pas devenir un point : une phrase de 20 mots
contient 190 paires et 1 140 triplets.

`🔸` **Proposition : un groupe devient une notion quand il se répète.**

- « mémoire longue durée » apparaît **1 fois** → aucun point. Trois notions voisines.
- « mémoire longue durée » apparaît **14 fois** → le groupe obtient son point.

Cette règle n'introduit aucun principe nouveau : elle réutilise le poids déjà spécifié
en 4.2.

Conséquence : **les notions composites ne sont pas découpées à l'avance, elles se créent
à l'usage.** La carte des concepts se construit toute seule pendant le travail. C'est la
feature « la mémoire s'enrichit elle-même », appliquée ici.

`⬜` En attente de validation.

## 2.4 — Les chemins

`✅` **Une phrase n'est pas un ensemble de notions, c'est un parcours entre elles.**

« Le chat mange la souris » contient trois notions — `chat`, `manger`, `souris` — et
s'exprime comme :

```
chat ──▶ manger ──▶ souris
```

`✅` **C'est le chemin qui porte le mouvement de la réflexion.** L'ordre n'est pas une
numérotation de positions : c'est la succession des points parcourus.

`✅` Les chemins existent **à deux niveaux simultanés** : le chemin des mots individuels,
et le chemin des groupes de notions.

### 2.4.1 — La relation est un nœud, pas une arête étiquetée

`✅` `manger` n'est pas un type de lien. C'est **le nœud `manger`**, présent dans le
graphe au même titre que `chat`. Le chemin **passe par lui**.

Conséquence de conception : **tout est nœud.** Il n'y a pas de vocabulaire d'arêtes à
part, pas de second type d'objet dans le système.

### 2.4.2 — Le rôle est encodé à la traversée

`✅` À chaque point traversé, un **marqueur de rôle** est encodé sur place, pour dire ce
que ce nœud fait dans le chemin.

```
(chat, agent) ──▶ (manger, prédicat) ──▶ (souris, patient)
```

**Pourquoi c'est nécessaire :** sans rôle, le chemin n'est qu'une succession, et l'ordre
des mots de la langue d'entrée contamine la réflexion.

```
français  : « le chat mange la souris »  ──▶  chat ─▶ manger ─▶ souris
japonais  : « 猫が ネズミを 食べる »       ──▶  chat ─▶ souris ─▶ manger
```

Mêmes trois notions, ordre différent — le japonais place le verbe en dernier. Avec les
rôles encodés, les deux produisent **le même objet**. L'ordre de surface disparaît, la
structure du sens reste.

Forme équivalente connue, à vérifier : c'est exactement la construction d'**AMR —
Abstract Meaning Representation** (Banarescu et al., 2013), un graphe du sens conçu pour
être indépendant de la syntaxe de surface, où le verbe est un nœud et les rôles sont
portés autour de lui. Voisin également du **triplet RDF** (sujet, prédicat, objet).

### 2.4.3 — Deux sortes de liens dans le système

Elles ne se stockent pas au même endroit et n'ont pas la même forme.

| Sorte | Exemple | Ce qu'il porte | Durée |
|---|---|---|---|
| **Lien d'association** — c'est le vecteur de la notion (2.2) | `math ──0.8──▶ science` | un poids, pas de type | permanent, définit ce qu'une notion **est** |
| **Lien de chemin** — c'est la pensée en cours | `(manger, prédicat) ──▶ (souris, patient)` | un rôle typé | transitoire, définit ce qui **se passe** |

`✅` **Les deux sortes viennent d'une origine unique.** Le lien de chemin est un lien
d'association **davantage travaillé** — le travail en question étant l'établissement du
rôle et de l'implication d'une notion vis-à-vis d'une autre.

Deux formes admises : un seul modèle produit les deux, ou le second est produit à partir
de la sortie du premier.

**Conséquence sur la construction du graphe :** on ne peut pas prendre une source pour
les liens d'association et une autre, indépendante, pour les liens de chemin. Deux
sources sans rapport produiraient deux graphes sans rapport. Voir 5.6.

### 2.4.4 — Le chemin n'est pas linéaire : les détours

`✅` **Un chemin peut se ramifier.** Tous les nœuds d'une phrase ne sont pas sur la
ligne principale.

« Le chat mange la souris bleue qui court » ne donne **pas** :

```
chat ─▶ manger ─▶ souris ─▶ bleue ─▶ court        ❌
```

mais :

```
chat ─▶ manger ─▶ souris
                    │
              ┌─────┴─────┐
              ▼           ▼
            bleue       court
```

`✅` `bleue` et `court` ne prolongent pas l'action, ils **qualifient** `souris`. Ce sont
des **détours** : on quitte la ligne principale, on précise, on revient.

`✅` Un détour reste un chemin. Il n'est pas d'un autre type — même objet, branché
ailleurs.

`✅` Usage visé au-delà de la qualification : les **définitions**. Un détour est
l'endroit où l'on précise ce qu'un nœud veut dire, sans interrompre la pensée
principale.

`✅` **Le parcours reste réel.** La structure est un graphe, mais elle est lue dans un
ordre — c'est ce parcours qui porte le mouvement de la réflexion. C'est l'écart avec
AMR, qui est un graphe statique sans ordre de lecture.

`⬜` Y a-t-il un point d'entrée canonique dans le chemin — la ligne principale
commence-t-elle toujours au même type de nœud ?

### 2.4.5 — Le vocabulaire des rôles

`✅` **Jeu restreint, pour l'instant.** ~25 rôles universels du type **PropBank** —
agent, patient, instrument, lieu, temps, manière, attribut.

L'alternative écartée à ce stade : **FrameNet**, plusieurs centaines de rôles propres à
chaque type de situation. Plus précis, mais lourd à construire et à maintenir, et rien
ne dit encore qu'on en a besoin.

### 2.4.6 — Le marqueur de rôle n'est pas un nœud

`✅` **Décidé : non.** Le rôle est une annotation portée par la traversée, pas un point
dans l'espace des notions.

**Pourquoi** — un rôle a une propriété qu'aucune notion n'a : **il est universel**.
`agent` intervient dans tous les chemins du système. Ça casse trois mécanismes :

| Mécanisme | Ce qui se passe si `agent` est un nœud |
|---|---|
| **Vecteur d'association** (2.2) | `agent` serait lié à *toutes* les notions. Un nœud lié à tout ne discrimine rien : son vecteur devient dense au lieu de creux, et il ne porte aucune information. |
| **Poids de rétention** (4.2) | utilisé à chaque pensée, son poids serait maximal en permanence. Le mécanisme ne veut plus rien dire pour lui. |
| **Adressage par proximité** (4.5) | proche de tout, donc utile pour rien. Il polluerait tous les résultats de recherche. |

**Le principe qui en sort :** *le rôle n'est pas du contenu, c'est de la structure.*
Une notion répond à « de quoi je parle ». Un rôle répond à « quelle place ceci occupe
dans la pensée ». Mélanger les deux met un marqueur universel dans un espace dont toute
la valeur vient de sa capacité à distinguer.

Parallèle : dans un transformer, l'encodage de position n'est pas un token. C'est une
information structurelle transportée à côté. Le rôle est de même nature.

`✅` **L'auditabilité est préservée sans en faire un nœud** : le vocabulaire des rôles
reste une liste courte, lisible, versionnée et modifiable par un humain. Elle est juste
hors de l'espace des notions.

### 2.4.7 — Un chemin qui se répète ne devient pas un nœud

`✅` **Écarté pour l'instant.** La règle de 2.3.3 appliquée aux chemins donnerait des
pensées composées de pensées. C'est cohérent, mais c'est de la complexité dont l'utilité
n'est pas encore mesurable.

À ne pas confondre avec les détours (2.4.4), qui sont acquis : un détour **branche** un
chemin sur un nœud, il ne le **promeut** pas en nœud.

## 2.5 — La polysémie

`✅` **Deux apparitions du même mot sont la même notion** — sauf si elles sont
regroupées dans une notion plus grande.

`✅` **Les sens ne sont pas séparés en notions distinctes. Ils sont séparés par le
chemin.**

Cas concret, les deux sens de `mémoire` :

```
mémoire + carte + graphique  ─▶  mémoire + carte graphique  ─▶  mémoire carte graphique
mémoire + longue  + durée    ─▶  mémoire + longue durée     ─▶  mémoire longue durée
```

Même point de départ, même découpage, deux trajectoires. Le sens vient du mouvement, pas
d'une duplication du nœud.

`✅` Conséquence : l'index des notions reste petit — un seul `mémoire` — pendant que le
sens se démultiplie par les chemins.

`✅` **Amendement du 4 septembre 2026 (D49) — ⚠️ touche la lettre de 2.5, pas son esprit.**
« Un mot = une notion » tient **dans une langue** : les deux sens de `souris` (animal,
périphérique) sont séparés par le chemin (`chat + court` / `clavier + cliquer`). Il casse
**entre langues** : `avocat` (fr) se dit `lawyer` **ou** `avocado` (en). Si `avocat` est
un seul id, alors `lawyer` et `avocado` dénotent le même id — un corpus anglais fondrait
« tribunal, loi, plaider » et « fruit, vert, guacamole » dans un seul nœud. Proposition
(2.6.6) : une notion se **scinde** quand ses étiquettes dans une autre langue, ou ses
propres voisins, partitionnent son voisinage en amas disjoints. L'étiquette `(fr, "avocat")`
dénote alors **deux** ids, et la lecture française choisit par le chemin — le sens vient
toujours du mouvement (esprit de 2.5), mais il y a deux ids (lettre amendée). La scission
est une opération de nuit, tracée : « avocat scindé en avocat/1 {tribunal, loi} et
avocat/2 {fruit, guacamole}, preuve : anglais ». Son inverse, la **fusion** (`voiture`
et `auto` ont le même voisinage → même notion), est la même opération à l'envers.

## 2.6 — L'indépendance de la langue

`✅` **Le nœud est indépendant de la langue.** `pomme de terre` et `potato` sont **un
seul nœud**, pas deux.

### 2.6.1 — Le problème que ça résout

Les correspondances entre langues ne sont pas 1 pour 1 au niveau du mot :

| Français | Anglais | Rapport |
|---|---|---|
| pomme de terre | potato | 3 mots ↔ 1 mot |
| il y a | there is | 3 ↔ 2 |
| dépaysement | *(rien)* | 1 ↔ 0 |

Et la structure entière peut changer — fait linguistique documenté (typologie de Talmy) :

- anglais : « he **swam across** the river » — le verbe porte la manière
- français : « il a **traversé** la rivière **à la nage** » — le verbe porte la direction

**Au niveau du mot le rapport est 3:1 ; au niveau de la notion il est 1:1.** C'est la
fonction même de l'abstraction en notions, pas un effet de bord.

### 2.6.2 — Ce que ça donne dans la chaîne

```
texte français ──▶ vecteurs ──▶ notions ──▶ nœud 4471 ─┐
                                                        ├──▶ réflexion (sans langue)
texte anglais  ──▶ vecteurs ──▶ notions ──▶ nœud 4471 ─┘
                                                              │
                                                              ▼
                                                     décodeur verbal
                                                   (choisit la langue de sortie)
```

`✅` **Aucune étape de traduction en langue pivot n'est nécessaire.** L'architecture
`texte → traduction → vecteurs` a été écartée : elle ajoute une étape lossy, lente, et un
point de panne. La capacité inter-langue n'est pas perdue sans elle — elle est **située
dans le nœud** plutôt que dans une étape de traduction.

> **Interlangue** : une représentation du sens qui n'appartient à aucune langue. Chaque
> langue possède des *lexicalisations* qui pointent vers les mêmes nœuds. Le nœud `4471`
> est le concept ; « pomme de terre » et « potato » sont deux étiquettes posées dessus.

### 2.6.3 — Références à vérifier

Ce sont exactement cette structure de données, déjà construites :

- **ConceptNet** (Speer et al., 2017) — réseau sémantique multilingue, ~300 langues.
  Nœuds = concepts, arêtes **pondérées**, même concept étiqueté dans toutes les langues.
- **BabelNet** (Navigli) — ~500 langues, concepts partagés entre langues sous forme de
  *synsets*.

### 2.6.4 — Point ouvert

`⬜` **Quel mécanisme décide que « pomme de terre » et « potato » désignent le même
nœud ?** Les ressources ci-dessus le fournissent pour le vocabulaire courant ; rien ne le
fournit pour un vocabulaire de domaine.

### 2.6.5 — Le multilingue en mémoire, concrètement

`✅` **Cadrage du 31 août 2026.** Une fois le graphe en mémoire :

```
nœud 8812 :  liens → { sentiment 0,7 ; voyage 0,5 ; étranger 0,6 }
étiquettes : FR → "dépaysement"        EN → (rien)
nœud 4471 :  liens → { légume 0,8 ; cuisine 0,6 ; champ 0,4 }
étiquettes : FR → "pomme de terre"     EN → "potato"
```

- **Le rapport 3↔1 ne coûte rien** : l'étiquette est une chaîne, un ou trois mots ; la
  table de lexicalisation de l'ingestion la reconnaît et rend l'id.
- **Le rapport 1↔0 ne gêne ni la lecture ni le raisonnement** : une question anglaise
  peut *atteindre* le nœud 8812 par ses liens (proximité, marche) sans qu'aucun mot
  anglais ne le désigne. Le nœud manque d'étiquette, pas d'existence. Le manque ne se
  paie qu'à la **sortie** — traité en 3.6.6 (chaîne de replis).
- **La structure inversée entre langues** (*swam across* / *traversé à la nage*) est
  absorbée par les rôles : même chemin stocké, la répartition verbe/complément est une
  affaire de réalisation de surface (3.6.5), par langue.

**Conséquence** (le schéma 2.6.2, redit) : un savoir ingéré depuis un corpus anglais est
directement interrogeable en français dès que les étiquettes françaises existent — même
graphe, autre table en entrée, autres règles en sortie. Aucune traduction pivot.

**Côté takalaya (V3, rendu gratuit par D8)** : la table de symboles passe de `id → nom`
à `(id, langue) → nom`. Rien d'autre ne bouge.

### 2.6.6 — Le symbole final : notions, étiquettes, langues, grammaires `✅`

`✅` **Cadrage du 4 septembre 2026**, consigné le soir même (D48, D49 ; réalisation :
`takalaya/REALISATION-FINALE.md` §3). **Retenu : le monde B, amendé** — les étiquettes
sont des entrées de `Symbols` (par langue, avec leur liste `dénote`), **pas des nœuds
du graphe** ; « un calque lexical par langue » = un fichier de `Symbols` par langue.
Raison (D48 amendée) : garder le graphe purement sémantique et le contrat de l'étape 1
intact. Tout le reste de B (synonymie = partage, Levenshtein sur les formes, `to_text`
par langue) tient tel quel.

**La même phrase dans quatre langues, et ce qui est stocké.**

```
fr  « le chat bleu court après la souris verte »
en  "the blue cat runs after the green mouse"
de  „die blaue Katze läuft der grünen Maus hinterher"
ja  「青い猫が緑のネズミを追いかけている」          (SOV, particules が/を pour les rôles, pas d'article,
                                                     pas de nombre, ている = en cours)
```

Stocké : **un** nœud, `courir#1 { agent : chat bleu#1, après : souris verte#1 }`, compte
4 — le squelette est fait d'ids de notions, pas de mots, donc les quatre phrases se
dédupliquent (D1bis) sur le même événement. Ce qui diffère par langue :

- les **étiquettes** (2.6.5) ;
- les **traits de surface** (B4.2) : fr/en/de marquent le défini, de marque le cas (datif),
  ja ne marque ni l'article ni le nombre → l'histogramme japonais est simplement vide ;
- la **surface** (B4.6) : le texte, par langue → `surface[(courir#1, fr)]`, `[(courir#1, ja)]` ;
- les **colonnes de portée** (B4.1) sont remplies par des marqueurs différents pour la
  même valeur : aspect « en cours » vient de « depuis » (fr), de « is running » (en), de
  「ている」 (ja). Valeur stockée identique.

**La thèse qui rend le « multigrammaire » gratuit** (Jakobson : les langues diffèrent par
ce qu'elles *obligent* à marquer, non par ce qu'elles *peuvent* dire). Les colonnes
creuses de l'étape 4 — négation, temps, aspect, modalité, quantification, définitude,
nombre, cas, registre, évidentialité — sont l'**inventaire des significations
grammaticales**. Chaque langue en remplit un sous-ensemble : le turc marque
l'évidentialité (-mış = « on dit que ») → colonne modalité/rapport ; le russe marque
l'aspect perfectif → colonne aspect ; le japonais marque le registre (honorifique) →
colonne registre ; le chinois ne marque rien de tout ça → colonnes vides. **L'extracteur
(3.3) d'une langue est la seule chose qui connaît sa grammaire** ; takalaya ne voit
jamais une grammaire. Multigrammaire = N extracteurs, un stockage.

**Les trois étages du symbole.**

| étage | clé | exemple | ce qu'il porte |
|---|---|---|---|
| **notion** | id (u32), **sans texte** (D8) | 4711 | les liens, les colonnes |
| **lemme** | (langue, chaîne canonique) | (fr, "chat") → 4711 ; (en, "cat") → 4711 ; (ja, "猫") → 4711 ; **(en, "chat") → 9034** | le compte (fois où la chaîne a dénoté l'id), un registre |
| **forme** | (langue, chaîne fléchie) | (fr, "chats") →forme{pluriel}→ (fr, "chat") ; (fr, "court") →forme{3ᵉ pers., présent}→ (fr, "courir") ; (de, "der grünen Maus") →forme{datif, fém.}→ (de, "Maus") | les traits de flexion |

L'homonymie **entre** langues est séparée par la clé : (fr, "chat") et (en, "chat") sont
deux étiquettes. Les synonymes sont des étiquettes de la même notion avec des comptes :
(fr, "voiture") → 4802 : 12 400 ; (fr, "bagnole") → 4802 : 310 {registre : familier}.

**Deux mondes pour ranger les étiquettes.**

*Monde A — la table (2.6.5 tel quel, étendu).* `Symbols` devient `(langue, chaîne) →
Vec<id>` plus une table de formes par langue `(langue, forme) → (lemme, traits)`. Sur le
disque : deux tables plates par langue. Simple ; mais flexion, traduction, synonymie sont
des **relations** recodées à la main hors du graphe, avec leurs propres index.

*Monde B — le calque lexical (proposé).* Une étiquette est un **nœud** (id 88 012 pour
(fr, "chat")) dans un **calque par langue** (`fr`, `en`, `ja`, `rust`…), relié par des
arêtes ordinaires :

```
(fr,"chat")#88012  →dénote→  4711            12 400
(fr,"chats")#88013 →forme{pluriel}→ #88012     3 100
(fr,"chat")#88012  →traduit→ (en,"cat")#91004  9 800     ← compte = fois vus alignés
(fr,"bagnole")     →dénote→  4802               310      registre : familier
```

Sur le disque : un fichier de calque par langue (`fr.rkyv`, `rust.rkyv`), mappable,
chargeable et déchargeable indépendamment ; le graphe des notions ne contient **aucune
chaîne**. Une seule machinerie : `closests` entre étiquettes (deux mots qui dénotent les
mêmes notions sont synonymes — mesuré, pas déclaré) ; **Levenshtein de chaînes** sur les
formes pour un mot inconnu (« chattes » est à une édition de « chats » → lemme candidat
`chat`) ; `to_text` en langue L = suivre `dénote` à rebours dans le calque L, prendre le
compte maximal. Coût : les étiquettes et les notions partagent l'espace `u32` — 100
langues × 1 M de formes = 100 M, sur 4 milliards. **Recommandation : B.** D8 est respecté
à la lettre : la notion n'a jamais de texte, seule l'étiquette en a.

**Lire et écrire, dans le monde B.** *Lire* : forme → lemme → notions candidates (une ou
plusieurs, cf. 2.5 amendé) → désambiguïsation par conductance avec le contexte de la
phrase (« souris » avec {chat, court} → 5120, avec {clavier, cliquer} → 5121). *Écrire* :
notion → lemme de L au compte maximal → forme choisie par les traits de l'événement
(B4.2 : nombre, temps) en suivant `forme` à rebours → si aucune étiquette en L : la
chaîne de replis 3.6.6.

**Les langues qui ne sont pas des langues.** Rust, Python, SQL, la notation
mathématique, une formule chimique : chacune a une grammaire (un extracteur) et un calque
lexical ; **les notions sont communes**. `open#12` a une surface en `rust`
(`let f = File::open(path)?;`), une en `python` (`f = open(path)`), une en `fr` (« on
ouvre le fichier »). La génération 3.6.1 en langue cible = décoder dans le calque cible.
Une surface manquante en `python` se comble par analogie depuis `rust` (2.8.5) : **porter
du code, c'est combler un trou**. La colonne surface est donc indexée par (événement,
langue).

**L'alignement entre langues, sans dictionnaire.** Deux corpus, deux langues, aucun texte
parallèle : au départ, deux graphes (fr-`chat` ≠ en-`cat`). Ancres gratuites : nombres,
dates, noms propres, identifiants de code, formules, emprunts, et les **liens interlangues
de Wikipédia** (des millions de paires). Puis propagation : deux notions non alignées
dont les voisins *déjà alignés* coïncident (le ratio de 2.8.5) sont fusionnées ; on itère.
C'est l'hypothèse d'isomorphisme des espaces lexicaux (Conneau et al. 2018), sur un
graphe lisible : chaque fusion garde ses ancres comme preuve. Opération de nuit → calque
`alignement`, jetable, reconstructible.

**Ce que ça impose au noyau** — rien de nouveau *dans* `Memory` (ids, arêtes typées,
colonnes creuses), mais : (1) les ids d'étiquettes dans le même espace que les notions ;
(2) un calque par langue — D39/D40 le donnent ; (3) l'opération **alias/fusion** (id → id,
résolue à la lecture, matérialisée la nuit) et son inverse la **scission** ; (4) la surface
et les traits de surface indexés par (cible, langue) ; (5) `Symbols` devient le calque
lexical — la table `id → nom` de l'étape 1 est le cas particulier « une langue, lemmes
seulement ».

## 2.7 — La décomposition phonétique parallèle

`🔸` **Proposé — reformulé par l'assistant à partir de la discussion ; à corriger si
l'intention est autre.**

En même temps que le chemin de sens (2.4), chaque phrase produit **une seconde
décomposition, phonétique** : la phrase découpée selon sa forme sonore, pas selon son
sens. Les deux courent **en parallèle** sur la même phrase.

> **Décomposition phonétique** : la suite des sons de la phrase, alignée sur ses mots de
> surface. C'est le pendant sonore du chemin — de même qu'une notion composée regroupe
> ses composants (2.3), la phrase se décompose ici en composants **sonores** au lieu de
> composants de sens.

### 2.7.1 — Pourquoi en parallèle, pas après

`✅` **Le chemin de sens abandonne la surface.** Il est construit pour être indépendant
de la langue (2.6) : l'ordre des mots, les marques d'accord, l'orthographe en sont
retirés. Or l'**accord grammatical** — le pluriel réparti sur l'article, le nom et le
verbe — est précisément un fait de surface. Le chemin de sens seul ne peut donc pas le
porter.

Extraire la phonétique **en même temps** garde la forme de surface alignée sur le sens
au moment de l'extraction. Faite après coup, sur un chemin déjà abstrait, l'information
d'accord n'est plus reconstituable : on ne sait plus quels mots la portaient.

Cas concret — « the cats are running » :

```
chemin de sens :  cat →agent→ run              (nombre : pluriel)
phonétique     :  /ðə  kæts  ɑːɹ  ˈɹʌnɪŋ/
                       cats ↔ are ↔ -ing : accord de pluriel réparti sur trois mots
```

Le chemin de sens ne retient que « pluriel » ; la décomposition phonétique retient
**quels mots portent l'accord et comment**.

### 2.7.2 — Ce que ça permet

- **Lier le vocabulaire par le son** — deux mots de forme sonore proche deviennent
  voisins phonétiques : `night` / `knight`, `sea` / `see`. C'est l'objectif premier.
- **Gérer l'accord et l'orthographe** que le chemin de sens abandonne — c'est ce qui
  impose l'extraction phonétique *pendant* l'extraction de sens, pas ensuite.

### 2.7.3 — Ça ne casse pas l'origine unique (2.4.3)

L'interdit de 2.4.3 — ne pas mélanger deux sources indépendantes — **ne s'applique pas
ici.** La décomposition phonétique n'est pas une source externe (un dictionnaire de
rimes) : c'est une **seconde lecture de la même phrase**, tirée du même corpus. La
proximité sonore entre deux mots se calcule sur leurs formes issues du corpus, pas sur
un apport extérieur.

### 2.7.4 — Points ouverts

`⬜` **Rapport avec les traits de surface** (nombre, temps, flexion). La décomposition
phonétique est-elle le mécanisme qui *produit* ces traits, ou un calque distinct posé à
côté ?

`⬜` **D'où vient la forme phonétique** — règles de transcription, dictionnaire de
prononciation, ou modèle graphème→phonème. Détail d'ingestion, côté Cortex, anglais
d'abord (le corpus est anglais).

## 2.8 — L'abstraction : lue, pas construite

`✅` **Décidé le 30 août 2026, en remplacement de l'hypothèse précédente** (« calques de
hauteur d'abstraction »). Cette section garde la trace de l'hypothèse abandonnée, dit
pourquoi, puis pose ce qui la remplace.

### 2.8.1 — L'hypothèse abandonnée

Elle disait : le graphe d'instances (`cat →eat→ mouse`, vu 100 000 fois) est auditable
mais « bête » ; pour réfléchir, on **dérive au-dessus** des nœuds abstraits — des
**schémas** `[animal] →eat→ [food]` (hauteur 2) — reliés aux instances par un lien
`couvre`, et les notions à leurs types par `is-a` (`cat →is-a→ animal`). Raisonner =
monter vers le schéma, l'appliquer (`lynx` est un animal, donc `lynx →eat→ [food]`),
redescendre. Justification donnée : « c'est la profondeur du transformer, rendue
explicite ».

**Pourquoi c'est abandonné — trois raisons :**

1. **L'analogie avec les couches d'un transformer ne tient pas.** Ce qu'on sait des
   couches (interprétabilité, superposition de features) : elles ne forment pas une
   taxonomie `chat → animal → être vivant`. Chaque couche *contextualise* davantage ;
   l'abstraction y est distribuée et mélangée, pas rangée en niveaux nommés. L'analogie
   justifiait plusieurs **passes de calcul**, pas une hiérarchie `is-a`.
2. **C'est l'IA symbolique des années 1980–2000, dont la limite est connue.** Cyc,
   WordNet, ConceptNet, les règles minées (AMIE, AnyBURL) généralisent de façon
   **cassante**. Cas concret : `[bird] →fly→` couvre 10 000 instances ;
   `penguin →is-a→ bird` ; le schéma prédit que les pingouins volent. Il faut alors des
   exceptions, des règles d'exceptions… et l'inventaire ne finit pas. Le point dur —
   **quels schémas induire** — était justement laissé `⬜` (ancien 2.8.7). Tout le
   mécanisme reposait sur sa partie non résolue.
3. **La généralisation existe déjà, sans rien ajouter.** Les nœuds sont des vecteurs
   creux : la similarité entre deux notions se calcule **même sans lien entre elles**
   (3.5.7.3). Voir 2.8.2, point 2.

### 2.8.2 — Où est l'abstraction maintenant : trois endroits, tous lisibles

**1. Les schémas sont dans le corpus. On les lit, on ne les induit pas.**

Comment sait-on qu'un combat se décide au poids, aux griffes, à la vitesse ? On l'a
**lu** : « in a fight, the heavier animal usually wins », « claws and teeth are an
animal's weapons ». Ce savoir est du texte comme le reste ; l'ingestion le stocke
comme n'importe quelle phrase :

```
fight#3  →decided_by→ weight     (poids 1 200)
fight#3  →decided_by→ strength   (poids 900)
fight#3  →decided_by→ speed      (poids 400)
claw     →is_a→ weapon           weapon →gives→ advantage    advantage →in→ fight
```

`fight →decided_by→ weight` **est** le schéma « un combat se décide au poids » — un lien
ordinaire, avec un poids, une provenance, corrigeable. Rien à induire. Et le `is_a` qui
reste est celui que produit la **copule** (*« a lynx is a feline »*, catalogue A4) : un
rôle parmi les autres, pas un lien inter-hauteur.

Conséquence assumée : **si le corpus n'a jamais expliqué comment un combat se décide, le
système ne peut pas répondre.** Comme un humain qui n'en aurait jamais entendu parler.
Un LLM est dans le même cas ; il a simplement lu davantage, et on ne voit pas quoi.

**2. L'analogie est un curseur continu, pas un étage.**

```
lynx → {forest 3.0, prey 2.0, fur 4.0, claw 2.0}     ← jamais vu avec "eat"
cat  → {fur 5.0, claw 3.0, mouse 4.0, eat 6.0}
wolf → {forest 4.0, prey 5.0, pack 3.0, eat 5.0}
closest(lynx, k=2) = [cat, wolf]                       ← voisins communs : fur, claw, forest, prey
```

« Que fait un lynx ? » → rien sur `lynx` → on regarde ce que font ses plus proches →
`eat` ressort chez les deux. `lynx →eat→ [food]`, sans schéma, sans `is-a`. Et la trace
le dit : « lynx ≈ cat (26,0), lynx ≈ wolf (22,0), tous deux →eat ». Le **niveau
d'abstraction** est le curseur `k` : `k = 0`, on ne regarde que `lynx` ; `k = 3`, ce qui
lui ressemble ; `k = 50`, très abstrait, très flou. Continu, réglable, sans taxonomie.
(Levy & Goldberg, 5.6.3 : le graphe PMI contient déjà ce qu'un plongement apprend.)

**3. Les règles générales sont une table de motifs de chemin** — définie en 3.5.11.5.
« Ce qui ressemble à un chasseur chasse » n'est pas un schéma stocké ; c'est la
confiance accordée au motif `(≈, agent)`.

### 2.8.3 — Ce qu'on garde de l'ancien 2.8 : les calques d'aspect

`✅` Un seul axe de calques reste, l'**aspect** : le sens (2.4), le **son** (2.7), la
**quantité** (nombres, unités, dates). Chacun est une lecture parallèle du même corpus,
portée par une étiquette sur les nœuds/liens — même machinerie.

`✅` **La quantité remonte en priorité.** La forme de raisonnement « comparaison »
(3.5.11.6) lit des quantités (`lynx →weight→ 20 kg`, `cheetah →weight→ 50 kg`). Elle est
nécessaire dès le raisonneur, pas en fin de roadmap. Côté stockage : une colonne creuse
`(source, rôle) → (valeur, unité)` sur l'arête.

### 2.8.4 — Ce que ça retire, et ce que ça laisse ouvert

- **Retiré** : la colonne `hauteur`, les liens `couvre`, l'induction des schémas, la
  navigation monter/descendre (ex-2.8.6), l'étape 6 de la roadmap takalaya.
- **Une porte reste ouverte, sans coûter un type** : si une généralisation revient
  souvent et qu'un humain la valide (« oui, les félins chassent »), elle peut être
  **matérialisée** comme un nœud ordinaire avec ses liens — c'est la densification à
  l'usage de 5.4. Un schéma devient un *cache de généralisations validées*, jamais un
  prérequis du raisonnement.

---

### 2.8.5 — L'abstraction dérivée : combler les trous `✅`

`✅` **Cadrage du 4 septembre 2026**, consigné le soir même (D50 ; réalisation :
`takalaya/REALISATION-FINALE.md` §4–5 — algorithmes, seuils, mesures M1–M3).
**⚠️ Amende 2.8.4** (généralisations matérialisées seulement « si un humain les valide ») :
elles sont **dérivées automatiquement la nuit**, dans un calque jetable, avec leur
provenance ; un schéma de niveau 0 et une phrase générique lue sont le même nœud.

**Le cas, avec des valeurs.**

```
manger#1 { agent chat,      patient souris }   340
manger#7 { agent renard,    patient lapin  }    80
manger#9 { agent carnivore, patient rongeur }   25     ← « les carnivores mangent des rongeurs », lu
chat →is_a→ félin 900        félin →is_a→ carnivore 300
renard →is_a→ canidé 400     canidé →is_a→ carnivore 280
souris →is_a→ rongeur 200
```

Question : « le renard mange-t-il la souris ? » = chemin à trou
`manger#? { agent renard, patient souris }`. Absent.

**Quatre façons de combler — une seule unité, la conductance (D21).**

1. *Lecture* : exact → rien.
2. *Latérale* — **le ratio** : `closests(renard)` = chat 0,71 (voisins communs :
   carnivore, chasse, queue, nuit, poil…), loup 0,64, chien 0,52. Substituer renard par
   chat : le chemin `renard ≈0,71 chat → manger#1 ← souris` — série (harmonique) de la
   similarité et du compte 340.
3. *Montée* : `renard →is_a→ canidé →is_a→ carnivore → manger#9 ← rongeur ←is_a← souris` —
   un chemin de longueur 5, chaque arête avec son compte → conductance série, faible mais
   non nulle.
4. *Schéma dérivé* (fabriqué la nuit) : les 12 événements `manger{X, Y}` avec X is_a
   carnivore et Y is_a rongeur (chat/souris, chouette/mulot, belette/campagnol…) alignés
   → un nœud `manger{[carnivore], [rongeur]}` de compte 12, avec ses 12 instances en
   provenance → à la montée, un coup direct au lieu du chemin 3.

Les chemins 2, 3, 4 sont **en parallèle** : leurs conductances s'additionnent. Puis la
vérification négative : existe-t-il `¬manger{renard, souris}` ou `¬manger{canidé,
rongeur}` ? Non → rien ne coupe. Réponse : « oui, probablement », **avec la trace** —
« renard ≈ chat (0,71), qui mange des souris (340) ; renard est un carnivore, les
carnivores mangent des rongeurs (25), la souris est un rongeur ; 12 cas semblables ».

**Le ratio, défini.**

- *Entre deux notions* : `s(a, b) = 2 · closest(a, b) / m_out(a)` — le score harmonique
  de D21 normalisé par le score de `a` avec lui-même (`Σ c/2 = m_out(a)/2`), donc dans
  [0, 1] ; `d = 1 − s`. Exemple : closest(renard, chat) = 380, m_out(renard) = 1 070 →
  s = 0,71. Asymétrique, comme les liens.
- *Entre deux squelettes* (événements ou groupes) : **le même `closests`, sur la famille
  des structures** (D51, 05/09 : il n'y a plus d'algorithme dédié). Deux composés sont proches
  s'ils partagent des parties dans le même rôle — l'harmonique de D21 sur
  `courir{agent chat bleu, après souris verte}` et `courir{agent loup, après lapin}` passe
  par les substitutions `chat bleu ≈ loup`, `souris verte ≈ lapin` lues dans la famille
  dérivée (`≈`) : c'est une conductance à deux pas, pas une distance d'édition.
- *L'abstraction de deux squelettes* = pour chaque rôle, le plus proche ancêtre `is_a`
  commun s'il existe (chat, loup → carnivore ; souris, lapin → petit mammifère), sinon
  l'amas {chat, loup} lui-même. **C'est le schéma.** Son *niveau* = le nombre de pas
  `is_a` montés (chat → félin → carnivore : 2). Le niveau n'est jamais stocké : il se lit.

**Où vivent les abstractions.** La nuit fabrique des **calques dérivés** — `pmi`
(D38.5), `schémas`, `alignement` (2.6.6), `alias`, `exceptions` — jamais dans la base,
toujours reconstructibles, chaque entrée portant ses instances : corriger une instance
corrige le schéma à la nuit suivante. **Le jour lit, la base ne contient que du lu.**
C'est 2.8.2 (« on ne les induit pas ») rendu compatible avec l'induction : elle existe,
mais elle est jetable et auditable.

**Spécifique bat général.** `voler{[oiseau]}` (schéma, 5 000) ; `¬voler{pingouin}` (40).
« Le pingouin vole-t-il ? » : un événement **nié** à un niveau plus spécifique (distance
`is_a` plus courte au sujet) **coupe** les chemins qui passent par le niveau général ;
à niveau égal, ratio oui/non des comptes. La nuit calcule les exceptions et les pose :
`pingouin →exception→ voler{[oiseau]}` — le jour, c'est une lecture, pas une recherche.

**Quelle abstraction est fiable — la table des motifs, apprise.** Toutes les relations
n'héritent pas : `mange` se transfère par `is_a` (≈ 0,9) ; `habite` (≈ 0,4) ;
`s'appelle` (0). La table des motifs (D24, 3.5.11.5) porte, par (relation, motif), une
confiance — **apprise par prédiction masquée** : on cache 1 000 arêtes connues
`X →r→ Y`, on tente de les re-deviner par chaque motif, on compte les réussites ; la
précision au premier rang par (r, motif) est la confiance. C'est le test #24 généralisé,
et **la mesure de tout le système d'abstraction** : « 1 000 arêtes `mange` masquées ;
en dessous de 60 % retrouvées au premier rang, l'abstraction ne marche pas ». La nuit
apprend, le jour lit.

**D'autres trous, même mécanique.**
- *abduction* — « qu'est-ce qui mange des souris ? » : le trou est l'agent ;
- *proportion* — « chat : souris :: renard : ? » : x tel que `manger{renard, x}` aligne
  au mieux `manger{chat, souris}` → lapin, poule (les patients réels de renard, triés par
  ressemblance à souris) — le `roi − homme + femme` des plongements, mais lisible ;
- *séquence* — « et après ? » : `attraper →sequence→ manger` chez les événements voisins ;
- *trous en chaîne* : deux substitutions en série multiplient les conductances → la
  confiance chute vite, ce qui est correct ;
- *surface* — porter du code d'un calque à l'autre (2.6.6) ;
- *inter-langue* — un trou posé en français comblé par une preuve lue en japonais : même
  nœud, ou notions alignées ;
- *instance jamais vue* — « chat bleu » : les effets lus de `bleu` sont projetés ; s'il n'y
  en a pas, l'attribut est vu mais inutilisé, et la trace le dit (3.5.11.7).

**Le calque de question.** Les substitutions (`renard ≈ chat`) et hypothèses sont des
arêtes **virtuelles** : la question **ouvre un calque** (D40) — `adds { renard →≈→ chat }`
avec la similarité ramenée à l'échelle des comptes —, raisonne en lisant la vue, jette le
calque à la fin. Aucune structure spéciale pour « les arêtes de la question » : c'est le
même calque qui sert au chat (4.6). L'échelle exacte de la similarité en compte `u32` est
un détail d'étape 5.

**Ce que ça impose au noyau** — rien de structurel. Des opérations : `alias` (2.6.6) ;
les événements niés comme **coupures** (colonne B4.1, lue par le parcours) ; les nœuds
de schéma = des squelettes composés dont les participants sont des classes — le même
`compound()` que les événements et les groupes (MODELE §7) ; la table des motifs (étape
5) ; le banc de prédiction masquée (#24) ; les travaux de nuit comme calques (étape 8).

# 3. L'intellect

`✅` L'intellect **parle en langage humain mais réfléchit en vecteurs**.

Il se découpe en quatre composants.

## 3.1 — Couche de lecture (texte → vecteurs)

**Rôle :** transformer une suite de mots en chemin de vecteurs brut.

`✅` **Ce n'est pas une traduction 1 pour 1.** Un mot ne produit pas un vecteur.

`✅` Sa sortie est le **chemin brut** — l'équivalent, dans ce système, de ce qu'est une
suite de tokens dans un LLM classique. C'est la matière première sur laquelle tous les
composants suivants travaillent.

`✅` **Tout se fait ensuite au niveau des vecteurs.** Aucun composant en aval ne revient
au texte.

`⬜` Le rapport entre nombre de mots en entrée et nombre de vecteurs en sortie n'est pas
défini.

## 3.2 — Détecteur de notions

**Rôle :** décider ce qui est une notion et ce qui n'en est pas une.

C'est lui qui distingue « je suis là » (pas une notion) de « mémoire longue durée » (une
notion).

`✅` **Il opère sur les vecteurs, pas sur le texte.** Il reçoit le chemin brut de 3.1 et
en extrait les notions.

`⬜` **Conséquence : les outils existants ne s'appliquent pas.** Le découpage en groupes
nominaux est une tâche classique du traitement du langage, résolue et outillée — mais
elle travaille sur du **texte**. Placé sur les vecteurs, le détecteur est à construire.

## 3.3 — Extracteur de rôles

**Rôle :** déterminer, pour chaque nœud traversé, son rôle dans le chemin — agent,
prédicat, patient, instrument, lieu…

`✅` **Il consomme les mots de liaison.** Ce sont eux qui encodent les rôles :

- « le chat mange **la** souris » → `chat` = agent
- « le chat est mangé **par la** souris » → `chat` = patient

Mêmes notions, même ordre apparent ; seul « par » distingue les deux.

`✅` **Il n'y a pas d'étape d'épuration séparée.** L'extraction lit les mots de liaison
pour en déduire les rôles, et sa sortie ne les contient pas. Ils disparaissent comme
produit de l'opération, pas par une suppression ultérieure.

`✅` **Contrainte d'ordre qui en découle :** rien ne peut supprimer un mot de liaison
avant que son information ait été lue. Le mécanisme ci-dessus le garantit par
construction.

`⬜` Composant à construire. Voir 2.4.4 pour le vocabulaire des rôles, non arrêté.

## 3.4 — Agrégateur de groupes

**Rôle :** décider quand plusieurs notions voisines forment une notion composite, et
créer le point correspondant.

`🔸` Règle de déclenchement proposée : la répétition (voir 2.3.3).

`⬜` En attente de validation.

## 3.5 — Raisonneur vectoriel

**Rôle :** penser. Il opère uniquement sur des nœuds et des chemins, jamais sur du texte.

### 3.5.1 — Entrée et sortie

| | |
|---|---|
| **Reçoit** | le chemin produit par la couche de lecture — nœuds, rôles, détours |
| **A accès à** | la mémoire courte (index des notions, 4.1.2) et la mémoire longue (5) |
| **Produit** | un chemin — la réponse, ou la suite de la pensée |
| **Ne touche jamais** | du texte |

### 3.5.2 — Le parallèle avec un transformer

**Ce n'est pas un rejet de l'architecture transformer. C'est le même calcul, avec le
graphe sorti des poids.**

Un transformer fait exactement deux choses par couche :

**1. L'attention.** Pour chaque position, il calcule une similarité avec toutes les
autres positions, la normalise, et fait une somme pondérée de leurs valeurs.
Mécaniquement : **il construit un graphe pondéré complet sur les positions, puis il
agrège dessus.** Ce graphe est rebâti de zéro à chaque couche, à chaque passe, et n'est
jamais stocké.

**2. Le FFN** (les deux matrices qui suivent l'attention). C'est une **mémoire
clé-valeur** — démontré par Geva et al., 2021, *Transformer Feed-Forward Layers Are
Key-Value Memories* : les lignes de la première matrice servent de clés confrontées à
l'entrée, celles de la seconde sont les valeurs récupérées. C'est là que vivent ~2/3 des
paramètres d'un transformer dense.

> **Une couche de transformer = agréger sur un graphe, puis consulter une mémoire.
> Répété N fois.**
>
> **Le raisonneur = parcourir un graphe, puis interroger la mémoire. Répété.**

**C'est la même forme.** Toute la différence est dans ce que le projet cherche :

| | Transformer | Raisonneur |
|---|---|---|
| Le graphe | recalculé à chaque passe, jamais stocké, illisible | **stocké, persistant, lisible, éditable** |
| Les arêtes | scores dérivés des poids | poids explicites |
| Étendue du parcours | tous les nœuds, à chaque couche, uniformément | sélectif |
| La mémoire | les FFN, ~2/3 des paramètres, résidents en VRAM | externe, sur disque |
| Nombre d'étapes | **fixe** = nombre de couches, quel que soit le problème | **variable** |

### 3.5.3 — Les opérations élémentaires

#### 3.5.3.1 — Activation d'entrée

Les nœuds nommés par le chemin entrant deviennent actifs, avec une valeur d'activation.

#### 3.5.3.2 — Propagation

L'activation se diffuse par les **liens d'association** (2.2). Un nœud qui dépasse un
seuil devient actif à son tour.

Exemple chiffré : `math` activé à 1,0. `science` lié à 0,8 reçoit 0,8 ; `physique` lié à
0,3 reçoit 0,3. Seuil à 0,5 → `science` s'active, `physique` non.

C'est cette opération qui produit « ce qui vient à l'esprit ».

Références : **Collins & Loftus, 1975** (propagation d'activation) ; forme calculatoire
moderne : **Personalized PageRank**.

#### 3.5.3.3 — Traversée

Passer d'un nœud au suivant en suivant le chemin. **C'est là qu'est le raisonnement.**

Référence directe : **TransE** (Bordes et al., 2013) — une relation est une
**translation** dans l'espace vectoriel : `vecteur(départ) + vecteur(relation) ≈
vecteur(arrivée)`. Se déplacer le long d'une relation revient donc à **additionner un
vecteur**. Le chemin `chat → manger → souris` est littéralement une suite de
translations. La métaphore du mouvement a déjà une forme mathématique publiée.

Références sur le parcours comme raisonnement : **MINERVA** (Das et al., ICLR 2018,
*Go for a Walk and Arrive at the Answer*) — un agent qui marche dans un graphe de
connaissances pour répondre à une question ; **DeepPath** (Xiong et al., 2017), même
famille.

#### 3.5.3.4 — Interrogation de la mémoire

À chaque étape, les nœuds actifs adressent la mémoire longue (4.5). Ce qui remonte
enrichit l'ensemble actif.

Références : **GraphRAG** (Microsoft, 2024) — combine parcours de graphe et recherche
vectorielle ; **DNC — Differentiable Neural Computer** (Graves et al., Nature 2016) —
mémoire externe dotée d'une *matrice de liens temporels* qui enregistre l'ordre des
écritures pour permettre un parcours séquentiel. Cette matrice est très proche du chemin.

#### 3.5.3.5 — Extension du chemin

Le raisonneur produit le nœud suivant. C'est l'étape de génération, et c'est là que vit
le problème du choix multiple (3.5.7).

#### 3.5.3.6 — Arrêt

Un transformer s'arrête après N couches, toujours. Le raisonneur a besoin d'un critère.

Références : **Adaptive Computation Time** (Graves, 2016) ; **PonderNet** (Banino et al.,
2021) — apprendre quand s'arrêter.

`⏸` **Reporté après le POC.** Le critère est à définir **pour chaque type de
raisonnement** — il n'y en aura pas un seul commun. On ne le cadre pas maintenant.

### 3.5.4 — La politique de parcours

**C'est le cœur du raisonneur.** Elle décide, à chaque étape, quel nœud vient ensuite.
Tout le reste du composant est de la plomberie autour d'elle.

#### 3.5.4.1 — Les deux régimes

**Diffusion — sans cible.** Les nœuds d'entrée sont activés, l'activation se propage par
les liens d'association, et **ce qui s'allume est la pensée**. Personne ne vise rien.

- Produit : l'association libre, l'analogie, l'idée qui surgit.
- Ne peut pas : répondre à une question précise. Le système dit seulement ce qui lui
  vient.

**Recherche dirigée — avec cible.** Une région cible existe, et chaque pas réduit la
distance à cette région.

- Produit : la déduction, la réponse à une question, la vérification d'une relation.
- Ne peut pas : divaguer utilement. Le système ne trouve que ce qu'il cherchait.

`✅` **Les deux régimes sont voulus.**

`✅` **Leur mise en synergie est reportée après la réalisation du POC.** Décision
explicite : on ne cadre pas maintenant ce qui fait passer d'un régime à l'autre.

#### 3.5.4.2 — Comment une cible existe alors qu'on cherche la réponse

Objection immédiate au régime dirigé : on ne connaît pas la cible, c'est justement ce
qu'on cherche.

**On ne connaît pas le nœud, mais on connaît la région.** « La capitale de la France » ne
nomme aucun nœud connu, mais désigne un endroit précis de l'espace : l'intersection de
`capitale` et de `France`. Le parcours se dirige vers cette région.

C'est l'arithmétique vectorielle classique (`roi − homme + femme ≈ reine`), formalisée
par **TransE** : `départ + relation ≈ arrivée`. **Aucun entraînement nécessaire.**

#### 3.5.4.3 — Les cinq familles

**Famille 1 — heuristique fixe.** Suivre le lien de poids le plus élevé.

| | |
|---|---|
| Besoin | rien |
| Sait faire | l'association immédiate |
| Ne sait pas faire | **sortir de l'évidence.** Va toujours au voisin le plus banal, donc ne produit jamais d'inférence non triviale |

**Famille 2 — recherche guidée par le but.** À chaque pas, choisir le voisin qui minimise
la distance à la région cible.

| | |
|---|---|
| Besoin | une cible exprimable comme région de l'espace. **Rien à entraîner** |
| Forme algorithmique | recherche best-first / A\*, où l'heuristique est la distance vectorielle |
| Sait faire | répondre à une question dont la cible est spécifiable, vérifier une relation, trouver un chemin entre deux nœuds |
| Ne sait pas faire | traiter une question dont la cible n'est pas exprimable géométriquement |

**Famille 3 — renforcement.** Un agent apprend quels liens mènent aux bonnes réponses.

| | |
|---|---|
| Besoin | entraînement **et** un signal de récompense — des paires question/réponse |
| Sait faire | **l'inférence multi-sauts non triviale.** C'est le seul de la liste qui apprend à faire des détours utiles |
| Référence | **MINERVA** (Das et al., ICLR 2018) · **DeepPath** (Xiong et al., 2017) |

**Famille 4 — passage de messages.** Chaque nœud agrège l'état de ses voisins par une
fonction apprise ; on répète K fois.

| | |
|---|---|
| Besoin | entraînement |
| Sait faire | intégrer un voisinage entier d'un coup plutôt qu'un chemin. Robuste, parallélisable |
| Ne sait pas faire | **produire un chemin explicite.** L'information se mélange dans les états de nœuds, la trace se perd |
| Conséquence à connaître | sous cette famille seule, la propriété « la trace est le raisonnement » (3.5.6.2) n'est pas disponible |
| Référence | **Gilmer et al.**, 2017 |

**Famille 5 — attention sur l'ensemble actif.** Un transformer prend l'ensemble des nœuds
actifs et choisit le suivant.

| | |
|---|---|
| Besoin | entraînement, mais réutilise une architecture éprouvée |
| Sait faire | pondérer **tout l'ensemble actif d'un coup** — ce que les familles 1 et 2 ne font pas, elles ne regardent que les voisins du nœud courant |
| Conserve | le chemin explicite, donc l'auditabilité |

#### 3.5.4.4 — Ce qui est retenu

`✅` **Phase 1 : les cinq familles sont ouvertes, l'entraînement est autorisé.** La
contrainte « zéro entraînement » était **matérielle** — une seule RTX 5070 Ti — pas
conceptuelle. Elle n'a pas à peser sur le cadrage du système idéal.

`✅` **Phase 2 : le POC retombera naturellement sur les familles 1 et 2.** Le dégraissage
se fera de lui-même.

`✅` **Aucune famille n'est écartée.** Plusieurs mécanismes seront à faire travailler en
synergie, et **ce sont les tests réels qui révéleront lesquels et comment** — pas un
arbitrage sur le papier à ce stade.

`✅` **Phase 2 : le POC ne réalisera qu'une version minimale**, qui retombera
naturellement sur les familles 1 et 2. Le reste est conservé pour la suite, pas
abandonné.

#### 3.5.4.5 — Les combinaisons possibles

Les familles ne s'excluent pas. Combinaisons notées, sans arbitrage :

| Combinaison | Ce que ça donne |
|---|---|
| **3 + 5** — marcheur entraîné dont la politique regarde tout l'ensemble actif au lieu des seuls voisins du nœud courant | inférence apprise + choix pondéré sur tout le contexte + chemin explicite conservé |
| **2 + 3** — recherche dirigée par la géométrie, affinée par une politique apprise | l'heuristique gratuite sert de garde-fou à la politique |
| **1 + 2** — association par défaut, recherche dirigée quand une cible existe | la version que le POC atteindra sans entraînement |
| **4 en support** — passage de messages pour préparer l'ensemble actif, marcheur pour produire le chemin | l'auditabilité est conservée parce que le chemin reste produit par le marcheur |

**Note sur le cache KV dans les combinaisons contenant de l'attention :** un cache KV
existe pour éviter de recalculer sur une longue suite de tokens. Si l'attention porte sur
l'ensemble actif — quelques dizaines de nœuds, renouvelé à chaque pas — il n'y a rien à
mettre en cache. La présence d'attention n'implique donc pas mécaniquement la présence
d'un cache.

#### 3.5.4.6 — Les deux substrats possibles, et ce qu'ils changent en aval

Les familles reposent sur deux substrats différents. **Les deux sont conservés** ; ce
tableau documente ce que chacun implique pour la partie 4, pour qu'aucune des deux
branches ne soit perdue.

| | **Substrat A** — marcheur de graphe pur (familles 1, 2, 3) | **Substrat B** — attention sur une suite (famille 5, forme transformer) |
|---|---|---|
| Cache KV | aucun | oui |
| Poids de rétention alimenté par | **la fréquence de traversée** | le score d'attention accumulé (H2O) |
| Piège du puits d'attention (4.2.5) | **disparaît** — artefact du softmax, absent d'une marche | à traiter |
| Positions RoPE | **inutiles** — l'ordre est déjà dans le chemin | nécessaires |
| Rembobinage sélectif (4.4.1) | **exact** | approximatif |
| MLA (partie 6) | sans objet | applicable |

`✅` **Deux propriétés qui n'existent que sous le substrat A, à conserver comme
acquises de cette branche :**

1. Un poids alimenté par la **fréquence de traversée** correspond plus directement à la
   spécification d'origine — « plus une notion est utilisée, plus elle est dense » — que
   le score d'attention. Et il fait disparaître le piège du puits d'attention.
2. Le **rembobinage sélectif devient exact** au lieu d'approximatif, puisqu'il n'y a plus
   de position figée dans le vecteur à fausser.

`⬜` **La partie 4 n'est écrite que pour le substrat B.** Elle est à compléter avec la
variante substrat A — pas à remplacer.

### 3.5.5 — Les formes d'intelligence configurables

**C'est le pilier fondateur du projet, et l'architecture y répond.**

Critique d'origine : *« un MoE ne change jamais de circuit, seulement de mémoire »*.

`✅` **Dans un graphe, une forme d'intelligence est une politique de parcours.** Une
politique est une **méthode**, pas un stockage. En changer change le circuit.

Cinq réglages, tous portant sur le parcours du même graphe :

| Réglage | Un extrême | L'autre |
|---|---|---|
| **Profondeur / largeur** | en profondeur : longues chaînes → déduction | en largeur : beaucoup de voisins → association, analogie |
| **Seuil d'activation** | bas : beaucoup de nœuds actifs → pensée diffuse, créative | haut : peu de nœuds → pensée focalisée |
| **Types de liens suivis** | liens d'association seuls → intuition | liens de chemin et rôles → raisonnement structuré |
| **Nombre de sauts** | court → réponse immédiate | long → raisonnement multi-étapes |
| **Critère d'arrêt** | tôt → rapide | tard → exhaustif |

`✅` **Conséquence : le LoRA hot-swap devient inutile.** Les documents d'origine
prévoyaient de charger des modules de compétence dans les poids. Ce n'est plus
nécessaire : changer de forme d'intelligence ne charge rien, ne décharge rien, et est
instantané. Le circuit est une politique, pas un jeu de paramètres.

`⏸` **Reporté après le POC.** Ce qui règle ces cinq curseurs, et selon quoi, reste à
définir. Les curseurs eux-mêmes sont acquis ; leur pilotage ne se cadre pas maintenant.

### 3.5.6 — Deux propriétés obtenues gratuitement

#### 3.5.6.1 — Le calcul s'adapte au problème

Un transformer exécute exactement N couches quelle que soit la question : « 2+2 » et une
démonstration difficile coûtent le même calcul. Le raisonneur prend autant d'étapes que
nécessaire.

`✅` C'est l'« intelligence auto-ajustable selon le problème » de la thèse d'origine,
obtenue **structurellement**, sans mécanisme dédié.

#### 3.5.6.2 — La trace est le raisonnement

Le chemin parcouru **est** l'explication.

Différence avec l'existant : le raisonnement en chaîne de pensée d'un LLM est du texte
**généré**, qui n'est pas garanti correspondre au calcul réellement effectué — c'est
documenté (Turpin et al., 2023, *Language Models Don't Always Say What They Think*).

Ici le parcours **est** le calcul. Le lire, c'est lire le raisonnement, pas une
reconstruction après coup.

`✅` C'est une auditabilité que les LLM actuels ne peuvent pas offrir.

### 3.5.7 — Les trois difficultés réelles

#### 3.5.7.1 — Ce qui choisit le pas suivant est l'intelligence elle-même

Une marche au hasard dans un graphe n'est pas un raisonnement. Quelque chose doit choisir
le pas suivant, et **ce quelque chose est le cœur du composant.**

Dans tous les systèmes existants, ce choix est **appris** : MINERVA l'apprend par
renforcement, les réseaux à passage de messages apprennent la fonction d'agrégation
(**Gilmer et al., 2017**).

Sans entraînement, il ne reste que des heuristiques — suivre le lien le plus fort. Ça
marche pour l'association, pas pour le raisonnement.

**C'est ici que la contrainte « zéro entraînement » coûte le plus cher.** La phase 1
(moyens illimités) le résout : on entraîne la politique de parcours. La phase 2 ne le
résout pas.

#### 3.5.7.2 — Le pas suivant a plusieurs réponses valables

Reporté depuis la couche 2. Dans un LLM, résolu par une distribution de probabilité sur
un vocabulaire fini ; dans un espace continu, cette distribution n'existe pas.

Deux éléments de réponse sont déjà en place :

1. **Côté sortie, c'est réglé** (3.6) : le décodeur verbal fait l'échantillonnage à la
   dernière étape.
2. **Côté raisonnement** : **Coconut** (Hao et al., Meta, déc. 2024) rapporte qu'un
   vecteur continu peut encoder **plusieurs pas suivants alternatifs en même temps** et
   différer le choix — les auteurs décrivent le comportement comme un parcours en
   largeur. **Ne pas choisir immédiatement est donc une capacité, pas un défaut.**

#### 3.5.7.3 — Le graphe ne raisonne que sur ce qu'il contient

Arbitrage classique entre symbolique et neuronal. Un transformer généralise à des
combinaisons jamais vues parce que sa représentation est continue. Un graphe explicite
est fragile là où il est creux.

**Atténuation déjà présente dans le design** : les nœuds sont des vecteurs (2.2), donc
une similarité est calculable entre deux nœuds **même si aucun lien ne les joint**. Le
graphe n'est pas purement symbolique. Ça adoucit le problème sans l'effacer.

### 3.5.8 — Le raisonneur écrit-il dans le graphe pendant qu'il pense ?

`✅` **Tous les raisonneurs n'en ont pas besoin.** Ce n'est pas une propriété du
composant, c'est une capacité que certains types de raisonnement auront et d'autres non.

`✅` **Les premiers raisonneurs testés n'en auront probablement pas besoin.** Écarté du
périmètre du POC.

`⏸` À envisager ensuite, avec deux pistes notées :

- **Écrire dans la mémoire court terme** plutôt que dans le graphe de savoir. Ce que le
  raisonneur produit en marchant est du transitoire, pas du savoir acquis.
- **Un calque par chat dans la mémoire courte** — voir 4.6.

### 3.5.9 — Un chemin à la fois, ou plusieurs en parallèle ?

`🔸` **Probablement parallèle**, mais ça dépend du type de raisonnement employé.

`⏸` **Reporté après le POC.** Cohérent avec le constat de Coconut (3.5.7.2) : un vecteur
continu peut porter plusieurs pas alternatifs en même temps.

### 3.5.10 — Points reportés de cette partie

| Question | Section | Statut |
|---|---|---|
| Le critère d'arrêt, par type de raisonnement | 3.5.3.6 | ⏸ après POC |
| Ce qui règle les cinq curseurs | 3.5.5 | ⏸ après POC |
| Ce qui fait passer du régime diffusion au régime dirigé | 3.5.4.1 | ⏸ après POC |
| L'écriture dans le graphe pendant la pensée | 3.5.8 | ⏸ après POC |
| Chemins parallèles | 3.5.9 | ⏸ après POC |
| Le mécanisme complet (chemins partiels, six formes, table des motifs) | **3.5.11** | ✅ cadré le 30/08/2026 |

### 3.5.11 — Le mécanisme complet : comment ça réfléchit

`✅` **Cadrage du 30 août 2026.** Cette section descend jusqu'à l'algorithme. Elle
remplace ce que 2.8 promettait (l'abstraction) par ce qui existe réellement : une
recherche sur des chemins, guidée par une table lisible.

#### 3.5.11.1 — Une question est un chemin à trou

Le raisonneur ne reçoit pas du texte mais un chemin (3.1) avec un ou plusieurs nœuds
**inconnus**. Trois questions, trois formes :

```
« Who ate the mouse ? »        →  (?, agent, eat)  (mouse, patient, eat)
« What does a lynx hunt ? »    →  (lynx, agent, hunt)  (?, patient, hunt)
« Is Paris in Europe ? »       →  (paris, ?, europe)          ← le trou est sur la relation
```

Réfléchir = **remplir le trou avec un nœud, et pouvoir dire pourquoi.**

#### 3.5.11.2 — Le cas stocké : une lecture, pas une réflexion

`(?, agent, eat)` + `(mouse, patient, eat)` : les événements où `mouse` est patient →
`eat#1`, `chase#3` ; on garde ceux dont le verbe est `eat` ; on lit leur agent → `cat`
(100 000). Trace : `mouse →patient→ eat#1 ←agent← cat`. C'est une **requête** — mais
c'est la brique : une opération transforme un chemin partiel en chemin plus complet.

#### 3.5.11.3 — L'état : des chemins partiels scorés

> **Chemin partiel** : un nœud atteint depuis le départ, avec la **profondeur** (nombre
> de pas), le **score** (5.6.9.2, combinaison harmonique des poids traversés) et **d'où
> l'on vient** (pour remonter la trace). En code : `{ node, depth, score, from }`.

L'état de la recherche est un ensemble de chemins partiels. Au départ, un seul :
`[lynx]`, profondeur 0, score ∞ (aucune arête traversée).

#### 3.5.11.4 — Opération, étape, curseurs, politique

> **Opération** : une lecture de la mémoire qui, appliquée à un chemin partiel, produit
> des chemins partiels plus longs. Elle ne **choisit** rien.

| Opération | Ce qu'elle fait au chemin partiel | Ce qui la justifie |
|---|---|---|
| `Follow(rôle)` | prolonge par un lien de ce rôle (tous rôles si `*`) | un fait lu |
| `Closest(k)` | remplace le nœud courant par un des `k` nœuds qui lui ressemblent | une analogie |
| `Diffuse` | ajoute ce qui s'allume autour (3.5.3.2) | une association |
| `Compare(dimension)` | ordonne deux nœuds sur une dimension (quantité ou ordre stocké) | une comparaison |

> **Curseurs** : les réglages d'une recherche (3.5.5) — `largeur` (chemins partiels
> gardés à chaque pas), `profondeur` maximale, `seuil` de score, `k` de l'analogie.
>
> **Étape** : une opération **et** ses curseurs. `Étape { Diffuse, largeur 8, profondeur 4 }`
> = associer largement ; `Étape { Follow(*), largeur 3, profondeur 12 }` = déduire en chaîne.
>
> **Politique** = une suite d'étapes. **Une forme d'intelligence est une politique** —
> c'est 3.5.5 rendu concret. Changer de forme d'intelligence ne charge rien : on change
> la suite d'étapes.

#### 3.5.11.5 — Un pas de recherche, déroulé

`(lynx, agent, hunt)`, `(?, patient, hunt)` — rien de stocké sur `lynx` et `hunt`.
Largeur 2. Un pas = prendre les meilleurs chemins partiels, leur appliquer chaque
opération de l'étape, scorer, garder les `largeur` meilleurs.

```
pas 0 :  [lynx]                                                    —

pas 1 :  Follow(*)   lynx →assoc→ forest                           3,0
         Follow(*)   lynx →assoc→ prey                             2,0
         Closest(2)  lynx ≈ cat                                    2,6
         Closest(2)  lynx ≈ wolf                                   2,2
         → gardés : [lynx→forest] 3,0   [lynx≈cat] 2,6

pas 2 :  depuis [lynx→forest] : forest →assoc→ tree        1/(1/3,0 + 1/4,0) = 1,71   ← s'éloigne de la cible
         depuis [lynx≈cat]    : cat →agent→ hunt#7 ←patient← mouse   1/(1/2,6 + 1/6,0) = 1,81   ← touche la cible
         → gardés : [lynx≈cat→hunt#7←mouse] 1,81   [lynx→forest→tree] 1,71

arrêt :  un chemin bouche le trou — `mouse` remplit (?, patient, hunt).
```

**Réponse : `mouse`. Trace : `lynx ≈ cat (2,6) ; cat →agent→ hunt#7 ←patient← mouse (6,0)`.**
Un humain lit et sait ce qui a été fait : une analogie, puis un fait. S'il juge
l'analogie mauvaise, il baisse un poids dans `lynx` ou `cat`, et la réponse change.

En régime dirigé (3.5.4.1), le score d'un chemin partiel est multiplié par sa
**proximité à la région cible** (`hunt` + `patient`) : `forest → tree` est plausible mais
s'éloigne, `cat → hunt#7` touche. C'est un best-first (A*) sur des chemins — le
**Path Ranking Algorithm** (Lao & Cohen, 2010) ; MINERVA fait la même chose avec une
politique apprise.

#### 3.5.11.6 — La table des motifs : ce qui fait la différence entre chercher et réfléchir

Avec les seuls poids, le classement est naïf : `lynx →assoc→ forest →assoc→ hunter
→agent→ hunt#9 ←patient← deer` a de bons poids partout et répond `deer`. Rien ne dit
que `assoc, assoc, agent` est une chaîne **moins fiable** que `≈, agent`.

> **Motif de chemin** : la suite des rôles traversés, sans les nœuds. `(≈, agent)`,
> `(identité, identité)`, `(assoc, assoc, agent)`.

`✅` Un objet de plus, petit et lisible — **la table des motifs** :

```
(≈, agent)                  0,80   ← analogie puis fait : fiable
(identité, identité)        0,90   ← A est un B, B est un C : transitif
(possession, possession)    0,70   ← la capitale de la France, le pays de …
(decided_by, attribut)      0,85   ← la dimension d'un pivot, puis la valeur (comparaison)
(assoc, assoc, agent)       0,15   ← trois associations : presque du hasard
```

Score d'un chemin partiel = score harmonique × **confiance du motif**. Le chemin
`assoc, assoc, agent` tombe, `≈, agent` monte. C'est **une politique de parcours écrite
en clair** — une trentaine de lignes qu'un humain lit et corrige, comme le graphe.

`🔸` **Elle s'apprend à l'usage** : une réponse validée renforce le motif de son chemin,
une réponse refusée l'affaiblit. C'est la famille 3 (renforcement, 3.5.4.3) réduite à
une table éditable au lieu d'un réseau. PRA l'apprend par régression sur des milliers de
motifs ; à notre échelle, des motifs de longueur ≤ 3, posés à la main puis ajustés,
suffisent pour commencer.

#### 3.5.11.7 — Les six formes de raisonnement

> **Forme de raisonnement** : une procédure générique, écrite une fois, en clair, qui
> enchaîne des étapes selon la **forme de la question**. La question la sélectionne.

| Forme | Forme de la question | Étapes | Exemple |
|---|---|---|---|
| **lecture** | le trou est stocké | `Follow` × 1 | qui a mangé la souris |
| **composition** | deux faits bout à bout | `Follow` × n, table des motifs | Paris en Europe, via `capital-of` puis `in` |
| **analogie** | rien de stocké sur le sujet | `Closest` puis `Follow` | que chasse un lynx |
| **comparaison** | « qui gagne / lequel est plus » | pivot, projection, `Compare`, agrégation (ci-dessous) | lynx contre guépard |
| **cause** | pourquoi / que se passe-t-il ensuite | `Follow(cause)`, `Follow(sequence)` (E4) | pourquoi le match est annulé |
| **procédure** | comment faire / fais-moi | `Follow(requires)`, `Follow(sequence)` en arbre, puis réalisation (3.6.1) | la moyenne d'une colonne CSV |

**La comparaison, déroulée** — parce que c'est celle qui montre d'où vient
l'« intelligence » :

```
question :  fight#? ←agent← lynx, ←agent← cheetah, →winner→ ?

pas 1 — trouver sur quoi ça se décide :  Follow(decided_by) depuis fight
        → weight (1 200), strength (900), speed (400), weapon (700)
pas 2 — projeter chaque adversaire sur chaque dimension :  Follow(attribut)
        lynx →weight→ 20 kg      cheetah →weight→ 50 kg
        lynx →speed→ 80 km/h     cheetah →speed→ 110 km/h
        lynx →has→ claw, tooth   cheetah →has→ claw, tooth
        lynx →strength→ (rien)   cheetah →strength→ (rien)           ← inconnu, on le dit
pas 3 — comparer :  Compare
        weight   50 > 20     → cheetah  (× 1 200)
        speed    110 > 80    → cheetah  (× 400)
        weapon   claw = claw → égalité  (× 700)
        strength inconnu
pas 4 — agréger :  cheetah 1 600 · lynx 0 · égalité 700 · inconnu 900
```

**Réponse : le guépard, sur le poids et la vitesse ; égalité sur les armes ; force
inconnue.** Dix lignes, chacune contestable : « le poids compte moins que
l'agressivité » → on baisse `fight →decided_by→ weight`, on ajoute `aggressiveness`, et la
réponse change.

**« Rien en commun » n'est pas un obstacle** — lynx contre Terminator : à aucun moment
on n'a comparé les adversaires entre eux. On les a **projetés sur les dimensions du
pivot** `fight`. `terminator →weight→ 180 kg`, `→has→ gun, metal skeleton`,
`→attribut→ indestructible`. Sur `weapon`, `gun` contre `claw` ne sont pas des nombres :
`Compare` cherche un **ordre stocké** (catalogue C7, *« X is deadlier than Y »*) par un
chemin borné — `gun →deadlier_than→ knife`, `claw →is_a→ blade ≈ knife` → `gun > claw`.
Si personne n'a jamais écrit qu'une arme à feu bat une lame, la dimension reste
**inconnue et la réponse le dit**. Le système **dégrade en « je ne sais pas »**, pas en
aplomb. C'est ce qui le sépare d'un LLM.

**Les modificateurs d'instance** `🔸` (cadrage du 31 août 2026) — « un Terminator
**endommagé** ». Le modificateur est un **détour** (2.4.4) porté par le chemin de la
question, pas par le savoir : le graphe garde le Terminator général, la question
construit une instance locale `terminator#q →attribut→ damaged`. La forme comparaison
gagne un pas, entre la projection et la comparaison :

```
pas 3 — modificateurs : pour chaque détour de l'instance (damaged),
        Follow depuis `damaged` :  damage →decreases→ function (840), strength (410)
        → les dimensions strength, durability, speed passent à « réduite, ampleur inconnue »
pas 4 — comparer :  weight 180 > 20 → terminator ; weapon gun > claw → terminator ;
                    durability : indestructible mais RÉDUIT → inconnu ; speed : RÉDUIT → inconnu
```

Réponse : « le Terminator sur le poids et l'armement ; robustesse et vitesse réduites
par les dommages, sans mesure — si la mobilité est touchée, l'avantage vitesse passe au
lynx. » Trois propriétés : l'effet du modificateur est **lu** (`damage →decreases→ …`
vient du corpus, comme `decided_by`) ; la réduction est **qualitative** (le corpus ne
chiffre pas « endommagé ») ; un modificateur que le corpus n'a jamais relié à rien est
**vu mais inutilisé, et la trace le dit**.

#### 3.5.11.8 — D'où vient l'intelligence : trois endroits, tous lisibles

| Ce qu'il faut | Où c'est | Qui l'a mis là |
|---|---|---|
| **sur quoi** se décide un combat | le graphe (`fight →decided_by→ …`) | le corpus — des humains l'ont écrit |
| les **valeurs** de chaque adversaire | le graphe (attributs, quantités, ordres C7) | le corpus |
| la **procédure** « dimensions, projection, comparaison, agrégation » | une forme de raisonnement, code Cortex | nous, une fois |
| la **confiance** dans un enchaînement | la table des motifs | nous, puis l'usage |

**Ce qui est de la réflexion** dans 3.5.11.5 : la **composition** (un fait nouveau sort de
faits anciens), le **choix** (plusieurs suites possibles, une préférée sur un critère
réglable), la **trace** (le chemin retenu est le raisonnement, pas sa reconstruction).
**Ce qui n'en est pas** : le système ne *sait* pas que « ce qui ressemble à un chasseur
chasse ». Il a trouvé un chemin et l'a classé. C'est de l'inférence par la structure,
pas par la règle — à peu de choses près ce qu'un transformer fait, sauf qu'ici le motif
est visible.

#### 3.5.11.9 — Les limites, énoncées

`✅` Assumé :
- **Les formes de raisonnement sont finies et écrites à la main.** Une question qui
  demande une forme absente (un contrefactuel : « qui aurait gagné si le lynx avait été
  plus lourd ») n'a rien. Un LLM a, dans ses poids, des milliers de formes implicites ;
  ici six, explicites, vérifiables. Faire **émerger** des formes nouvelles est la famille
  3–5 avec entraînement, et aucune version auditable n'en existe. C'est le prix de la
  thèse, pas un défaut corrigeable.
- **Pas de déduction longue fiable** (5 sauts et plus) avec une table de motifs. Elle
  fait, lisiblement, ce que V0 ne fait pas : composer deux ou trois faits et justifier
  le choix.
- **Rien sans corpus** : le savoir de *comment on raisonne sur un sujet* est du texte à
  ingérer, comme le reste.

#### 3.5.11.10 — Le test qui valide, avant d'écrire du code

`🔸` Sur la base V0 (289 441 notions, Python) : tirer 100 notions, masquer pour chacune
son lien le plus fort, demander à `Closest` + `Follow` de le **prédire** ; un humain lit
les 100 prédictions. **≥ 60 % de sensées** → la généralisation par proximité tient sur
du réel. Une après-midi de Python (`poc/cortex/marche.py` a déjà `_proximite`), un
chiffre au lieu d'une hypothèse.

#### 3.5.11.11 — Quand la question manque de précision

`🔸` **Cadrage du 31 août 2026.** Deux cas, deux détections — mécaniques, parce que
« inconnu » est ici une **valeur explicite**, pas un blanc que le modèle comble :

- **Le pivot est ambigu.** « Qui gagne entre un lynx et un guépard ? » — gagne à quoi ?
  Le pivot (`fight` ? `race` ?) est choisi par diffusion depuis les notions de la
  question ; deux pivots à scores proches (`fight` 0,61, `race` 0,58) = ambiguïté
  **détectée par un chiffre**.
- **Une dimension décisive est inconnue.** `durability` pèse 900 dans `decided_by` et
  vaut « inconnu » (cas du Terminator endommagé). Règle : si le poids cumulé des
  dimensions inconnues dépasse celui des dimensions tranchées, pas de réponse ferme.

Dans les deux cas, deux conduites — **un curseur, pas un mécanisme nouveau** :

1. **Répondre conditionnellement**, en montrant le trou : « en supposant un combat : … ;
   à la course, le guépard sans débat ».
2. **Poser une question en retour** — et elle est gratuite : le trou est déjà un chemin
   à trou (`terminator#q →attribut→ damaged →decreases→ ?`), exactement la forme que le
   décodeur (3.6) sait verbaliser. Poser une question = décoder un trou au lieu de le
   remplir.

Un LLM tranche l'imprécision en devinant, sans signaler qu'il a deviné. Ici la détection
est un seuil sur des valeurs visibles, et le choix conditionnel/question est une
politique réglable. `⬜` Les seuils (écart de pivots, part d'inconnu tolérée) se règlent
au test.

## 3.6 — Décodeur verbal (vecteurs → texte)

**Rôle :** traduire les vecteurs en mots, à la toute dernière étape.

`✅` Ce découpage **résout** le problème d'échantillonnage ci-dessus pour la sortie : le
décodeur étant lui-même un générateur de mots avec sa distribution classique,
l'échantillonnage est réintroduit à la dernière étape, là où il sert. Il n'a pas à
exister dans l'espace vectoriel.

`✅` Propriété qui en découle : **le raisonnement est déterministe, l'expression varie.**
Les deux ne sont plus pilotés par le même réglage, contrairement aux LLM actuels.

`✅` À granularité mot, décoder revient à **choisir dans un vocabulaire fini** — pas à
générer une phrase. C'est nettement plus simple que ce qu'a dû faire LCM, qui travaille
à la phrase.

`⬜` **Le décodeur est à construire.** SONAR, l'espace inversible de Meta, est au niveau
phrase ; rien d'équivalent n'existe au niveau mot / notion.

`🔸` **Plan de repli buildable :** un **petit LLM conditionné sur le chemin de notions**
sert de décodeur — les notions et leurs rôles sont l'entrée, il émet le texte fluide. Il
fait **l'expression, jamais la pensée** (3.5.11). Ça découple raisonnement déterministe
(vecteurs) et expression variable (le petit modèle) — ce que 3.6 veut déjà — et dé-risque
le plus gros ⬜ avec de l'existant. Le décodeur n'a pas besoin d'être auditable : ce qu'il
met en mots l'est déjà (le chemin).

### 3.6.1 — Générer = la forme « procédure », puis une réalisation de surface

`✅` **Cadrage du 30 août 2026.** Prémisse à corriger d'abord : la comparaison
lynx/guépard (3.5.11.7) n'était pas non plus « contenue dans la base ». Le nœud
« guépard gagne » n'existait nulle part ; il a été **assemblé**. Générer, c'est le même
assemblage — plus long, et avec une étape de plus à la fin : mettre le résultat en
surface (une phrase, ou du code).

**Ce qu'un LLM fait quand il « crée ».** Écrire une fonction qui lit un CSV et rend la
moyenne d'une colonne : il a lu la doc du langage, des tutoriels, mille dépôts. Il
**recombine** des fragments vus, dans un ordre appris, avec une colle syntaxique
apprise. La création est une recombinaison à grande échelle, non traçable. La question
n'est donc pas « comment créer ? » mais **« comment recombiner de façon lisible ? »**

**Le déroulé — « écris-moi la moyenne d'une colonne d'un CSV ».** Le corpus a lu la doc
et des tutoriels ; l'ingestion a stocké des **procédures** — famille E4 du catalogue
(`sequence`, `requires`, `condition`, `cause`) :

```
mean_col#3 →requires→ read_rows#12 (fichier)
read_rows#12 →sequence→ parse_field#7 (ligne, colonne) →sequence→ to_number#5
mean#9 →requires→ sum      mean#9 →requires→ count
sum#5 →sequence→ add#22 (valeur, accu) →sequence→ divide#8 (accu, count)
```

*Pas 1 — le plan.* La forme « procédure » part du but `mean_col(fichier, colonne)`, suit
`requires` puis `sequence` jusqu'aux événements sans sous-étapes, et produit un **arbre
ordonné** :

```
mean_col(fichier, colonne)
├── read_rows
│   ├── open fichier
│   ├── boucle : lire une ligne
│   └── parse_field (ligne, colonne) → to_number
├── sum
│   └── boucle : add (valeur, accu)
└── divide (accu, count)
```

Un chemin dans le graphe. Lisible, contestable (« tu as oublié l'en-tête » → on ajoute
`read_rows#12 →sequence→ skip_header`).

*Pas 2 — la réalisation.* Chaque feuille est un événement qui, dans le corpus, était
accompagné de **code**. Le POC garde déjà le texte de surface sur les nœuds
(`SPEC-POC.md` 1.2). Pour un événement de code, la surface est son **fragment** :

```
open#12       →surface→ « let f = File::open(path)?; »                     provenance : doc std
parse_field#7 →surface→ « let champ = ligne.split(',').nth(colonne)?; »    provenance : tuto csv
```

Le décodeur colle les fragments dans l'ordre de l'arbre en **unifiant les variables**
(le `f` ouvert au pas 1 est celui lu dans la boucle). Chaque ligne du résultat porte
**d'où elle vient** (5.9) — ce qu'aucun LLM ne peut dire, et qui compte pour du code
(licence, confiance).

*Pas 3 — la vérification.* On compile, on lance. Une erreur (`type mismatch : &str vs
f64`) redevient une **question** (« que faut-il pour convertir ? » → `champ.parse::<f64>()`,
chemin `requires`), et on boucle. Le chemin qui a compilé se renforce (5.7).

### 3.6.2 — La vraie difficulté : la colle

Le plan et les fragments sont des lectures de graphe. Ce qui est **dur** : faire que dix
fragments écrits par dix personnes forment un programme cohérent — mêmes noms, mêmes
types, gestion d'erreurs partout ou nulle part. Un LLM fait ça sans effort parce qu'il
a appris la colle sur des millions de programmes entiers. Ici la colle est
**procédurale** : des fragments à trous (`open(?path, ?flags)`), une unification des
trous par les rôles (`?fd` du `open` = `?fd` du `read`), une vérification externe (le
compilateur). C'est la synthèse de programmes par récupération : ça marche sur du court
et structuré, ça se dégrade sur du long.

`✅` Dit honnêtement : **le code sortira raide, pas fluide.** Correct si les fragments le
sont, traçable ligne par ligne, sans le style. Le repli `🔸` ci-dessus (un petit LLM
conditionné sur le chemin) est exactement pour ça : le plan et les fragments restent
auditables ; la mise en forme est déléguée à un modèle qui **n'a pas le droit de
décider**, seulement de polir.

### 3.6.3 — Ce que ça peut créer, et ce que ça ne peut pas

- **Peut** : toute recombinaison de procédures et de fragments **lus**. La moyenne CSV,
  si la doc et deux tutoriels sont dans le corpus. La même fonction *avec* une contrainte jamais vue
  ensemble (« et loggue en JSON ») : une branche de plus dans l'arbre, prise ailleurs.
  C'est là que la recombinaison produit du **jamais vu** — même mécanisme qu'un LLM.
- **Ne peut pas** : inventer une notion absente du graphe (un nouveau protocole
  cryptographique). Un LLM non plus, en pratique.
- **Ne peut pas** : inventer une nouvelle *forme* de raisonnement (3.5.11.9). La forme
  « procédure » est écrite par nous, une fois ; elle est générique — code, recette,
  montage : tout ce qui a des `sequence`/`requires`.

### 3.6.4 — Ce que ça demande au stockage — peu

| Besoin | Où | État |
|---|---|---|
| liens `sequence`, `requires`, `condition`, `cause` | rôles ordinaires (E4) | au catalogue ; **remonter** leur extraction côté extracteur |
| la surface d'un événement (texte, code) | une colonne creuse `événement → chaîne` | à ajouter à takalaya, même machinerie que les histogrammes |
| la provenance par fragment | 5.9 | prévue |
| le parcours en arbre (`requires`/`sequence` jusqu'aux feuilles) | primitive de parcours | à ajouter |
| l'unification, la réalisation, la vérification | **Cortex** | très long terme |

### 3.6.5 — La réalisation d'une phrase : cinq pas mécaniques

`🔸` **Cadrage du 31 août 2026** — le « comment » du principe déjà posé (« la table des
rôles de l'extracteur, lue à l'envers », ROADMAP) : l'extracteur consomme flexion, mots
outils et ordre pour produire des rôles ; le décodeur consomme des rôles pour reproduire
flexion, mots outils et ordre. Déroulé sur une trace de réponse :

```
la trace  :  (chat, agent) → (manger#3, prédicat) → (souris, patient)
les traits (histogrammes famille H) :  temps {passé: 82 %}, défini_agent {oui}, défini_patient {oui}

pas 1 — l'ordre     : le gabarit de la langue. FR/EN = sujet-verbe-objet → agent, prédicat, patient.
pas 2 — les mots    : l'étiquette de chaque nœud dans la langue de sortie (2.6.5).
pas 3 — la flexion  : le trait majoritaire → FR « a mangé » / EN « ate » (table de flexion).
pas 4 — les mots outils : défini → FR « le/la », EN « the ».
pas 5 — l'accord    : le calque de surface/phonétique porte qui s'accorde avec quoi.

FR : « le chat a mangé la souris »        EN : « the cat ate the mouse »
```

Aucune génération libre : cinq pas, chacun lisant une donnée stockée (rôles, étiquettes,
histogrammes). **C'est la raison d'être de la famille H et du zéro-perte** : tout ce que
le décodeur restitue a été conservé quelque part, sinon il n'aurait rien à dire. Les
détours se rendent en épithètes ou relatives (`mouse : blue` → « la souris bleue ») ; un
événement enchâssé en complétive (« … croient **que** la terre se réchauffe ») — la
structure de la trace **est** le plan de la phrase. Détail du jalon :
`docs/jalons/JALON-V2-DECODEUR-VERBAL.md`.

### 3.6.6 — Le nœud sans mot dans la langue de sortie

`🔸` Le cas `dépaysement` → anglais (2.6.5, rapport 1↔0). Chaîne de replis, dans
l'ordre, chacun lisible :

1. **Emprunter** l'étiquette d'une autre langue : « a feeling of *dépaysement* » — ce que
   l'anglais fait réellement avec ce mot ;
2. **Paraphraser par les liens** — le sens du nœud *est* sa liste de liens : son `is_a`
   le plus fort donne le **genre**, ses liens distinctifs la **différence** :
   `8812 is_a feeling` + `{abroad, scenery-change}` → « the feeling of being somewhere
   unfamiliar ». Une définition par genre et différence, lue dans le graphe, auditable ;
3. Ni étiquette ni liens exploitables : **le dire** — « [notion 8812, sans nom anglais] ».
   Visible, jamais masqué.

## 3.7 — Auto-modification de l'intellect

`✅` L'intellect peut se modifier et s'améliorer lui-même.

`⬜` **Mécanisme entièrement à définir.**

**Méthode retenue :** lister les cas d'usage concrets, puis en déduire les conditions.
Ce mécanisme ne se définit pas dans le vide.

---

# 4. La mémoire court terme

Elle a **deux fonctions distinctes** : servir de surface d'adressage vers la mémoire
longue, et retenir ce qui compte.

> ⚠️ **Cette partie n'est écrite que pour le substrat B** — attention sur une suite. Les
> positions RoPE, l'éviction H2O, le cache KV et la compression MLA en dépendent. Elle a
> été rédigée avant que le raisonneur soit cadré (3.5).
>
> **La variante substrat A — marcheur de graphe pur — reste à écrire.** Le tableau
> 3.5.4.6 liste ce qui change : le poids passe à la fréquence de traversée, le puits
> d'attention disparaît, les positions RoPE deviennent inutiles, et le rembobinage
> sélectif devient exact.
>
> Les deux variantes sont à conserver côte à côte, pas à arbitrer.

## 4.1 — Les deux structures

Le contexte est **deux structures simultanées**, pas une.

### 4.1.1 — Structure 1 : la suite ordonnée

**Ce que c'est :** le contexte tel que le raisonneur le traite. Une liste de vecteurs
dans l'ordre d'arrivée.

**Ce qui identifie un élément :** sa position, rien d'autre. Le mot `mémoire` en
position 12 et en position 340 sont **deux éléments sans rapport** dans cette structure.
Elle ne sait pas qu'il s'agit du même mot.

**Où elle vit :** en VRAM. C'est elle qui occupe la place.

### 4.1.2 — Structure 2 : l'index des notions

**Ce que c'est :** une liste de notions. **Une entrée par notion, pas une par
apparition.** Chaque entrée contient trois choses : la position de la notion dans
l'espace, son poids, et la liste des positions de la structure 1 où elle apparaît.

**Ce qui identifie un élément :** l'identité de la notion.

**À quoi elle sert :** porter le poids, décider l'éviction, adresser la mémoire longue.

**Où elle vit :** à côté, et elle est petite — un vecteur creux, un nombre, une liste
d'entiers par entrée.

### 4.1.3 — Exemple complet

Session où le mot `mémoire` apparaît aux positions 12, 47, 203, 340.

- **Structure 1** : quatre vecteurs distincts. Celui de la position 12 ignore la suite
  de la session ; celui de la position 340 la connaît.
- **Structure 2** : **une seule entrée** `mémoire`, un poids, la liste `[12, 47, 203, 340]`.

Déroulé :
1. Le raisonneur consulte la position 203 → le poids de l'entrée `mémoire` monte.
2. Cinq mille mots plus loin sans reconsultation → le poids est passé sous le seuil.
3. Les **quatre positions sortent ensemble** de la VRAM et partent à l'archive.

### 4.1.4 — Écart avec un LLM classique

Un LLM classique possède les deux étages, mais perd le second en route :

| Étage | Structure | Identité |
|---|---|---|
| Table d'embedding (entrée) | une ligne par token du vocabulaire — `mémoire` = ligne 42 317, lue à chaque apparition | **présente** |
| Cache KV (calcul) | une entrée par position, vecteurs divergents dès la première couche d'attention, aucun lien conservé | **perdue** |

`✅` **Un LLM classique commence avec l'identité et la dissout au premier calcul
d'attention.** Rien ne la rétablit ensuite — un transformer n'en a plus besoin.

`✅` **La structure 2 maintient cette identité vivante pendant tout le calcul.** C'est
l'écart de fond avec l'existant.

## 4.2 — Le poids de rétention

### 4.2.1 — Nature

`✅` Un **nombre séparé**, stocké à côté de la notion. Ni la norme du vecteur, ni le
score d'attention brut.

### 4.2.2 — Alimentation

`✅` **L'usage.** Plus une notion est utilisée, plus son poids est élevé.

`✅` Il est alimenté par le **score d'attention accumulé**.

> **Score d'attention** : à chaque mot produit, le modèle calcule pour chaque élément
> passé un nombre disant combien il le consulte à cet instant. Additionné dans le temps,
> il donne « combien cet élément a servi ».

### 4.2.3 — Décroissance

`✅` Le poids **décroît**, indexé sur le nombre de mots produits depuis la dernière
utilisation de la notion. Il n'y a pas d'horloge dans un modèle ; le temps se compte en
mots produits.

Accumulation + décroissance = une **moyenne mobile exponentielle**, mécanisme employé
par la famille H2O.

`⬜` **Vitesse de décroissance non fixée.** Objectif visé : qu'elle s'auto-adapte à la
VRAM libre et au besoin instantané de l'utilisateur.

- s'adapter à la VRAM libre : ingénierie simple, le seuil suit un niveau de remplissage ;
- s'adapter au besoin instantané : non défini, relève de la méthode par cas d'usage.

### 4.2.4 — Ce qu'il contrôle

`✅` **La rétention uniquement.** Ni la lecture, ni le taux de compression.

### 4.2.5 — Deux pièges documentés à traiter

- **Le biais d'âge.** Un élément ancien a eu plus de temps pour accumuler. Sans
  correction, l'accumulation brute classe les vieux au-dessus des neufs indépendamment
  de leur utilité. La décroissance de 4.2.3 corrige en partie.
- **Le puits d'attention** (*attention sink*). Les tout premiers éléments du contexte
  reçoivent une attention énorme **quel que soit leur contenu** : le calcul doit répartir
  une somme fixe et déverse le surplus sur les premières positions. Ce n'est pas de
  l'importance, c'est un artefact. `✅` **À exclure explicitement du calcul du poids.**

## 4.3 — L'éviction

`✅` **Base : H2O, redessiné pour les notions.** Trois écarts avec la version publiée :

1. Le score est **agrégé par notion**, et **normalisé par sa taille** — sinon une notion
   longue accumule mécaniquement plus d'attention et gagne toujours.
2. L'éviction porte sur **l'ensemble des positions** de la notion. Elle survit entière
   ou disparaît entière.
3. **L'éviction ne détruit pas** — elle écrit dans l'archive. H2O jette ; cette version
   déplace.

`✅` Un cache classique ne peut pas faire le point 2 : il ne connaît que des positions,
donc il peut évincer la position 12 en gardant la 340, coupant un concept en deux.

## 4.4 — L'archive et le rembobinage

`✅` Ce qui sort du cache est **archivé, pas détruit**. Objectif : revenir à un état
antérieur du contexte, typiquement après une divagation.

### 4.4.1 — Deux opérations, deux exactitudes

> Chaque vecteur du cache porte sa **position inscrite dedans** au moment de son calcul
> (mécanisme RoPE, standard sur les modèles récents). Un vecteur calculé en position
> 5 000 encode « je suis en position 5 000 ». Le replacer ailleurs fausse ses distances.

| Opération | Exactitude |
|---|---|
| **Rembobiner vers un état antérieur complet** — tranche continue depuis le début, positions inchangées | **exacte** |
| **Réinjecter une notion isolée déjà évincée** dans le contexte courant | **approximative** — contournement documenté : renuméroter les positions selon le rang dans le cache (StreamingLLM) |

### 4.4.2 — Faisabilité : la taille

Le cache d'un LLM 7B standard pèse ~0,5 Mo par token. Une session de 100 000 tokens
produit ~50 Go. Non archivable.

**MLA ramène ça à quelques Go** — DeepSeek-V2 annonce ~93 % de cache en moins.

`✅` Le choix de MLA rend le rembobinage praticable ; sans MLA il ne l'est pas.

### 4.4.3 — Point ouvert

`⬜` **Le rembobinage détruit-il ce qui a été produit pendant la divagation ?**
Deux options : retour sec, ou versement du produit utile de la divagation dans la
mémoire longue avant le retour. La seconde touche le mécanisme d'auto-modification.

## 4.5 — L'adressage vers la mémoire longue

`✅` Le contexte, vectorisé, sert à interroger la mémoire longue durée. La proximité
géométrique vaut pertinence.

`✅` **Ce n'est pas un mécanisme de compression.** L'objectif n'est pas d'économiser de
la place — c'est de retrouver. Le coût en espace est accepté.

### 4.5.1 — La contrainte qui pèse sur tout le reste

**Deux vecteurs ne sont comparables que s'ils ont été produits par le même encodeur.**

> Un espace vectoriel n'a pas de géométrie universelle. Deux systèmes qui vectorisent le
> même texte produisent des vecteurs sans relation entre eux : la distance entre les
> deux ne veut rien dire.

Trois façons d'y répondre, une seule tient sans entraînement :

| Forme | Entraînement |
|---|---|
| **Même producteur** — la mémoire longue est construite en faisant passer un corpus dans le même modèle | **aucun** ✅ |
| Projection apprise entre deux espaces | oui ❌ |
| Ré-encodage du contexte par l'outil qui a bâti la mémoire | aucun, mais exige de conserver le texte ❌ |

`⬜` **Le texte brut a-t-il le droit d'exister sur disque, hors VRAM ?** Si oui, la
troisième voie se rouvre et la qualité d'adressage augmente nettement.

## 4.6 — Calque par chat

`✅` **Mécanisme cadré le 01/09/2026 — voir 5.11** (le calque ouvert d'une
conversation est exactement ceci). La mémoire longue durée porte un calque **par
projet** ; la mémoire courte porte un calque **par chat** — même espace, chaque
portée étant un calque de la pile.

Usage envisagé : c'est là que le raisonneur écrirait ce qu'il produit en marchant (3.5.8)
— du transitoire, propre à une conversation, qui n'a pas à entrer dans le savoir.

`⏸` **Reporté après le POC.**

---

# 5. La mémoire longue durée

## 5.1 — Les trois magasins

| Magasin | Portée | Durée | Emplacement |
|---|---|---|---|
| Contexte (cache actif) | projet | court | VRAM |
| **Archive de contexte** | projet | long | disque |
| Base de savoir | modèle | long | disque |

## 5.2 — Un seul espace géométrique

`✅` Les trois magasins **partagent un seul espace**. L'archive n'est pas un troisième
espace : ce sont des points supplémentaires dans le même espace, distingués par une
**étiquette de portée**. C'est un calque.

**Deux conséquences :**

- Une recherche remonte d'un coup ce que le modèle sait **et** ce qui a été dit plus tôt
  dans le projet, classés par la même mesure. La frontière entre les deux est une
  étiquette, pas une architecture.
- `✅` **L'étiquette est obligatoire.** Sans elle, le contenu du projet contamine la base
  de savoir, et on perd la capacité d'auditer ou d'éditer l'un sans l'autre.

`✅` **Réalisation (01/09/2026, takalaya D39/D40)** : l'étiquette n'est pas une colonne
posée sur chaque nœud/lien — elle est **réifiée** : chaque portée est un **calque**
(5.11), et appartenir à la portée, c'est être dans ce calque. Jeter la portée = jeter
le calque, en un geste.

## 5.3 — Ce que porte chaque point

L'espace d'adressage est commun, **les charges attachées diffèrent** :

| Type de point | Charge |
|---|---|
| Base de savoir | le savoir |
| Archive de contexte | son vecteur **plus les vecteurs de cache bruts** des positions concernées — sans eux, rien à restaurer au rembobinage |

## 5.4 — Densification

`✅` Le système peut **créer** de nouvelles notions, pas seulement en consulter. C'est ce
qui permet aux groupes de notions d'apparaître à l'usage (2.3.3).

`⬜` Mécanisme à définir.

## 5.5 — Auto-modification

`✅` La mémoire longue durée peut se modifier et s'enrichir elle-même.

`⬜` **Mécanisme entièrement à définir.**

**Méthode retenue :** lister les cas d'usage concrets, puis en déduire les conditions.

---

## 5.6 — La construction du graphe

**C'est le cœur du projet.** Le raisonnement peut se faire sans rien entraîner ; le
graphe, lui, doit être construit, et il n'y a pas de solution évidente.

### 5.6.0 — Ce que « sans entraînement » veut dire ici

`✅` **« Je n'entraîne rien » — pas « aucun modèle entraîné n'intervient ».** Employer un
extracteur ou un modèle déjà entraînés par d'autres ne coûte rien.

La vraie contrainte est le **budget de calcul sur une RTX 5070 Ti**, pas la présence de
réseaux de neurones.

### 5.6.1 — Deux problèmes distincts

| | Question | Méthodes |
|---|---|---|
| **Les nœuds** | quelles notions existent | 5.6.2 |
| **Les arêtes** | qui est lié à qui, à quel poids | 5.6.3 |

### 5.6.2 — Les nœuds

| Méthode | Ce qu'elle attrape | Coût |
|---|---|---|
| **Vocabulaire** — toute forme lemmatisée au-dessus d'un seuil de fréquence | ~200 k à 500 k notions d'un seul mot sur un gros corpus anglais | comptage |
| **Découpage grammatical** | les groupes bien formés, **quelle que soit leur fréquence** — « la grande maison rouge » est attrapée même vue une seule fois | outillé, rapide |
| **Détection statistique de groupes** | les groupes qui **reviennent**, quelle que soit leur grammaire — « prendre le taureau par les cornes » est attrapée, et ce n'est pas un groupe nominal | comptage + PMI |
| **Inventaire existant** (WordNet ~117 k entrées, ConceptNet) | des notions déjà curées | téléchargement |

`✅` **Les deux méthodes du milieu ne font pas la même chose.** L'une teste la grammaire,
l'autre la récurrence. Elles attrapent des ensembles différents. L'usage courant exige
les deux à la fois : un groupe doit être grammatical **et** récurrent.

`✅` **La règle 2.3.3 — un groupe devient une notion quand il se répète — est la
troisième méthode.** Elle existe et s'appelle détection de collocations. Elle est
disponible immédiatement.

`✅` **POC V1 : vocabulaire seul.** Les groupes arrivent en V2.

### 5.6.3 — Les arêtes : les sources

> **PMI — information mutuelle ponctuelle.** Mesure si deux notions apparaissent ensemble
> **plus souvent que le hasard ne le prédirait**. Formule : `log( P(a,b) / (P(a)·P(b)) )`.
> Deux notions indépendantes donnent 0. On ne garde que les valeurs positives, ce qui
> rend le résultat **naturellement creux**.

| Source | Coût | Produit | Limite |
|---|---|---|---|
| **A — co-occurrence (PMI)** | une passe de comptage, pas de GPU, parallélisable | liens d'association **non typés**, pondérés, entièrement auditables | `médecin–hôpital` ressort fort, mais on ne sait pas **pourquoi** |
| **B — graphes existants** (ConceptNet ~36 types de relations, WordNet, Wikidata) | téléchargement | relations **typées et curées** | vocabulaire figé, ne couvre pas un domaine |
| **C — extraction par un LLM** | **une inférence par morceau de corpus** — plusieurs ordres de grandeur au-dessus du comptage | relations typées, canoniques, adaptées au domaine. Meilleure qualité | le coût mord dès qu'on veut un gros corpus. C'est la méthode de **GraphRAG** (Microsoft, 2024) |
| **D — extraction ouverte classique** (Stanford OpenIE, ReVerb) | entre A et C, tourne sur CPU | relations typées en **forme de surface** — « was born in » — non canonisées | bruité, exige un regroupement des relations équivalentes |

`✅` **Résultat qui compte sur la source A :** Levy & Goldberg (2014) ont démontré que
word2vec, en apprenant, **factorise implicitement une matrice PMI décalée**. Le comptage
gratuit approche donc ce qu'un modèle entraîné apprend.

`✅` **Écarté : l'extraction depuis les poids d'attention d'un modèle.** Les poids
d'attention ne sont pas des indicateurs fiables de relation sémantique — débat documenté
(*Attention is not Explanation*, Jain & Wallace, 2019). Le comptage PMI est moins cher et
mieux fondé.

### 5.6.4 — Le problème des mots de liaison

PMI compte tout, y compris `the`, `of`, `and`, qui co-occurrent avec tout.

`✅` **Le filtrage est trivial** — c'est une liste fermée d'environ 150 mots en anglais,
retirés avant comptage. **Ce n'est pas là qu'est l'obstacle.**

### 5.6.5 — Le composant central du projet

`✅` **Le modèle d'extraction des nœuds** — celui qui produit, depuis du texte brut, les
notions, les groupes de notions, et leurs arêtes.

`✅` **C'est le centre du projet.** Tout le reste en dépend : sans lui, les nœuds se
limitent au vocabulaire et les arêtes à des statistiques non typées.

`✅` **À développer juste après le POC V1, ou pendant.**

`✅` **Contrainte d'origine unique** (2.4.3) : ce modèle doit produire **les deux sortes
de liens**, ou produire l'association puis en dériver le chemin. On ne peut pas prendre
la source A pour l'association et la source B pour les relations typées — deux sources
indépendantes produiraient deux graphes sans rapport.

### 5.6.6 — Ce que « graphe solide » veut dire

Critères d'acceptation, avec la mesure qui les vérifie. Les seuils sont à fixer, la
procédure est exécutable telle quelle.

| Ce qu'on veut | Comment on le mesure | Ordre de grandeur du seuil |
|---|---|---|
| **Les notions cherchées existent** | tirer 100 mots au hasard dans un texte du domaine, compter combien ont un nœud | 90 % |
| **Un lien fort est un vrai lien** | tirer 100 liens parmi les plus forts, les lire un par un — « guitare → corde » : oui ou non | 80 % de oui |
| **Les liens distinguent** | prendre 50 nœuds, comparer leurs 20 liens les plus forts à ceux d'un nœud tiré au hasard, compter les liens communs | plus de 5 communs = le graphe ne distingue plus rien |
| **Pas de déchet** | prendre les 1 000 nœuds les plus liés, compter les mots outils dedans | plus de 0 après filtrage = le filtre a raté |

`⬜` **Le risque principal est le biais de fréquence** : les mots très fréquents
co-occurrent avec tout. PMI est conçu pour le corriger, mais il ne le corrige pas
parfaitement et devient instable sur les paires rares. Des variantes traitent ce défaut,
à choisir au moment de l'implémentation.

### 5.6.7 — La taille

- 500 000 nœuds × 100 liens forts × 8 octets ≈ **400 Mo**
- en poussant à 5 millions de nœuds et 200 liens : **~8 Go**

`✅` **Le graphe tient en RAM.** La mémoire longue durée n'a pas besoin d'être sur
disque — elle peut être résidente, ce qui supprime la latence d'accès disque du design.

### 5.6.8 — Le corpus

`✅` Critères retenus : anglais intégral · licence ouverte ou non commerciale · déjà au
format texte exploitable, sans traitement au cas par cas · le plus gros possible, à
affiner ensuite.

`✅` **Validé le 24 octobre 2026** (`docs/PLAN-INTELLECT.md` §3.1) : Wikipédia anglais simplifié pour le rodage,
Wikipédia anglais comme corpus principal, Wikidata (triplets « truthy ») comme vérité de référence pour mesurer l'extracteur,
WordNet et ConceptNet pour les catégories et le sens commun, FineWeb-Edu pour le passage à l'échelle. Les licences marquées *à vérifier* dans le plan sont confirmées en phase 0.

### 5.6.9 — La formule du poids, et le score d'un chemin

`✅` **Cadrage du 30 août 2026.** Deux objets distincts, à ne pas confondre : le **poids
d'une arête** (ce que l'ingestion écrit) et le **score d'un chemin** (ce que le
raisonneur calcule quand deux nœuds ne sont pas voisins directs).

#### 5.6.9.1 — Le poids d'une arête est dirigé

`✅` `w(a→b) ≠ w(b→a)`. Implémenté dans `poc/cortex/comptage.py::calculer_poids` :

```
w(a→b) = log c(a,b) + log Z − log m(a) − α·log m(b)        α = 0,75
```

où `c(a,b)` est le compte de co-occurrences, `m(·)` la marge (fréquence totale), `Z` la
normalisation, et `α` un lissage appliqué **à la marge du contexte seulement** (comme
SGNS/word2vec). D'où `w(a→b) − w(b→a) = (1−α)·(log m(b) − log m(a))`.

Cas concret : `guitare` (10 000 occurrences), `musique` (500 000) →
`w(guitare→musique)` dépasse `w(musique→guitare)` de `0,25 × log 50 ≈ 0,98`. Le lien va
plus fort **du rare vers le fréquent** : « guitare implique musique » plus que l'inverse.
takalaya le stocke tel quel (décision D11, lien dirigé). Seuls les poids `> 0` sont
gardés (le PMI négatif ou nul n'est pas un lien).

#### 5.6.9.2 — Le score d'un chemin est une combinaison harmonique

Quand `a` et `b` ne sont pas voisins, leur lien réel s'estime par les **chemins** qui
les relient. Deux règles, empruntées aux réseaux électriques (le poids joue le rôle
d'une **conductance**) :

- **En série** — un chemin `a → x → b` a pour score
  `1 / (1/w(a→x) + 1/w(x→b))`. Propriétés : dominé par le **maillon le plus faible** ;
  **décroît** avec la longueur ; un chemin de longueur 1 a pour score son poids
  (cohérent) ; reste **dans l'unité du PMI** quelle que soit la profondeur — là où un
  produit de poids change d'échelle à chaque saut.
- **En parallèle** — plusieurs chemins de `a` vers `b` **s'additionnent**. Deux chemins
  indépendants renforcent.

Cas concret, sur les valeurs du test T1.8 de takalaya :

```
math → {science 2 ; calcul 3}     physique → {science 4 ; calcul 1}     (des comptes, D38)

via science :  1 / (1/2 + 1/4) = 1,33
via calcul  :  1 / (1/3 + 1/1) = 0,75
score(math, physique) = 1,33 + 0,75 = 2,08          (le produit donnait 11 — une autre unité)
```

C'est la **conductance effective** entre deux nœuds (Doyle & Snell, *Random Walks and
Electric Networks* ; « resistance distance », Klein & Randić 1993). La forme exacte
compte tous les chemins (résolution d'un laplacien) ; la forme utilisée ici — somme sur
les chemins **énumérés** jusqu'à une profondeur bornée (curseur) — est l'approximation
standard, suffisante et calculable pendant la recherche : le chemin partiel de 3.5.11.3
porte ce score et le met à jour à chaque pas.

`✅` Conséquence pour takalaya : `closest` (proximité par voisins communs) devient le
cas **profondeur 2** de cette formule, avec l'harmonique à la place du produit. Les
tests T1.8/T1.9 sont à réécrire dans ce sens (décision à prendre côté takalaya).

`⬜` Ouvert : le score d'un chemin en régime dirigé multiplie ce score par la proximité
à la région cible (3.5.11.5) et par la confiance du motif (3.5.11.6) — la forme exacte
de la multiplication (produit simple, ou pondérée) se règle au test.

## 5.7 — La consolidation court → long (passe nocturne)

Comment le contenu de la mémoire courte (contexte, chat) devient du savoir permanent.

### 5.7.1 — Le modèle : hybride nocturne

`✅` **Décidé.** Trois régimes, pas un :

- **le jour** : la mémoire courte accumule — le contexte, ce que le raisonneur produit
  en marchant (3.5.8), les échanges. Portée `chat` ou `projet`.
- **la nuit** : une passe par lots verse dans le savoir ce qui mérite d'être retenu.
- **rarement** : une ré-ingestion complète depuis le corpus (refonte, nettoyage).

### 5.7.2 — Consolider = promouvoir la portée

`✅` **Ce n'est pas un mécanisme neuf.** Un chemin du jour a la portée `chat`/`projet`
(5.2). Consolider, c'est **re-étiqueter sa portée en `modèle`** et le **fusionner** —
les chemins de même structure se confondent, leurs poids s'additionnent — avec le chemin
de portée `modèle` de même structure, s'il existe.

Cas concret — pendant un chat, on dit « Pluto n'est plus une planète » :

```
le jour :  Pluto →patient→ reclassify   portée : chat     poids 1
la nuit :  (retenu) → portée : modèle, fusionné au chemin modèle de même structure
```

Consolider réutilise donc deux mécanismes déjà posés : la portée (5.2) et la fusion
pondérée des chemins identiques. Rien de neuf à concevoir côté mécanique.

### 5.7.3 — Ce qui reste ouvert : la politique de sélection

`⬜` **Quels chemins du jour méritent la promotion ?** Tout le transitoire n'a pas à
devenir du savoir (4.6). C'est la forme concrète de la densification (5.4) et de
l'auto-modification (5.5), jusqu'ici sans mécanisme. **C'est une politique côté Cortex**,
pas une mécanique de stockage.

`✅` **La passe nocturne est le mécanisme d'apprentissage-par-l'usage principal** — elle
unifie ce que 3.7 et 5.5 décrivaient séparément : l'usage alimente les poids (4.2), la
nuit les verse dans le savoir.

### 5.7.4 — Conséquence pour le magasin (à spécifier côté takalaya)

`✅` La consolidation exige de **charger le savoir, y fusionner, réécrire** — donc une
forme sérialisée qui se **désérialise en structures modifiables** puis se réécrit, plutôt
qu'un bloc plat en lecture seule. Le choix concret de bibliothèque relève des specs
takalaya, pas d'ici.

## 5.8 — La révision de croyance et le temps

`🔸` **Proposé.** Le graphe accumule des faits pondérés par fréquence. Quand un fait neuf
**contredit** un ancien (négation, ou valeur d'attribut changée), les deux coexistent — la
valeur de vérité fait partie de l'identité du chemin (2.5, catalogue famille C). Mais
**rien ne tranche à la lecture**, et la fréquence n'est pas la vérité.

Cas concret :

```
Pluton →identité→ planète        poids 50 000   (vieux corpus)
Pluton →non-identité→ planète    poids    200   (récent)
```

À « Pluton est-elle une planète ? », le poids brut répond **oui** — faux.

`🔸` **Le timecode.** Chaque chemin (ou chaque incrément de poids) porte une **date**. La
lecture n'utilise plus le seul poids, mais **le poids pondéré par la récence** : un fait
récent qui contredit un ancien peut le supplanter sans qu'on efface l'ancien (il reste
auditable, daté). `⬜` La règle exacte (courbe de récence, seuil de supplantation, arête
explicite `remplace`, ou correction humaine qui écrase) est à concevoir.

`✅` **Rien n'est détruit.** Comme l'éviction (4.3) et la consolidation (5.7), la révision
**déplace ou annote**, elle n'efface pas. L'historique daté reste lisible.

## 5.9 — La provenance

`🔸` **Proposé.** Chaque lien porte un poids, mais pas **d'où il vient**. Pour une base
qu'un humain **vérifie et corrige** (2.2.2), la traçabilité est nécessaire : `guitare
→associé→ corde 0,64` — tirée de quelles phrases, quelle source ?

`🔸` Attacher à un lien (ou à un incrément) une **référence de source** — au minimum un
identifiant de document. Ça sert deux fois : l'audit (remonter au texte d'origine) et la
révision de croyance (5.8 : la fiabilité de source pèse dans l'arbitrage). Lié au point
ouvert #12 (le texte brut a-t-il droit au disque).

## 5.10 — La frontière Cortex ↔ takalaya

> **takalaya** = la base de données qui réalise cette partie 5 (dépôt séparé,
> `takalaya/`). **Cortex** = tout le reste : l'ingestion (`poc/ingerer.py`,
> `poc/cortex/comptage.py`), le raisonneur (`poc/penser.py`), le décodeur.
> Cette section dit **qui fait quoi** des deux côtés de la frontière, pour qu'aucune
> opération ne soit faite deux fois, ni aucune fois.

### 5.10.1 — Ce que Cortex envoie à takalaya

`✅` Des liens à plat `(source, cible, poids)`, où source et cible sont des **chaînes
déjà normalisées**. Exemple concret, tiré de l'ingestion actuelle : la phrase *« The
Cats eat mice »* donne à takalaya `("cat", "eat", 1.0)` et `("mouse", "eat", 1.0)` —
pas `("Cats", …)`, pas `("mice", …)`.

`✅` **Toute la normalisation est côté Cortex, avant l'envoi** (décision takalaya
D16) : minuscules, lemmatisation (`cats` → `cat`), filtrage des ~150 mots outils
(5.6.4). takalaya stocke `"Math"` et `"math"` comme deux notions distinctes ; si
Cortex laisse passer les deux, c'est un bug d'ingestion, pas de stockage.

### 5.10.2 — Ce que takalaya fait du poids

`✅` takalaya **additionne** ce qu'il reçoit (`accumulate(s, rôle, c, n)`, D56 : le rôle est un argument) et **remplace** sur ordre
humain (`replace`). Il ne transforme pas le poids.

`🔸` **Le passage compte → PMI reste côté Cortex** jusqu'à l'étape 10 de takalaya.
Aujourd'hui `comptage.py::calculer_poids` calcule l'information mutuelle locale
(`log(compte) + log Z − log marge(a) − log marge(b)^α`) **après** avoir compté, sur
les tableaux entiers. Deux mondes possibles pour la suite :

- Cortex compte en Python, calcule le PMI, et envoie à takalaya les poids **finaux**
  (`accumulate` reçoit un PMI, pas un compte). Simple ; mais chaque nouveau document
  oblige à recalculer tout le PMI avant d'écrire.
- takalaya reçoit les **comptes bruts** (`accumulate(…, 1.0)` par co-occurrence) et
  offre une **lecture PMI** calculée à la demande depuis les comptes et les marges.
  L'accumulation devient incrémentale (un document de plus = quelques `accumulate`),
  et le compte brut reste lisible à côté du PMI.

`✅` **Tranché le 1ᵉʳ septembre 2026 (takalaya D38) : le second monde.** takalaya
stocke les **comptes bruts** (`u32` — le négatif et NaN deviennent impossibles par le
type, et l'ingestion est incrémentale) ; la transformation compte → PMI est une
**lecture** côté takalaya (`pmi(a, b) -> f32`, avec ses marges maintenues à
l'écriture — étape 10), doublée d'un **cache par sommeil** (D38.5) :
`Edge.pmi`, un `f32` rangé **dans l'arête, à côté du compte** — même ligne de cache,
un seul accès — recalculé à chaque consolidation et rempli à l'écriture pour les
arêtes du jour (marges vivantes). La dérive entre deux sommeils est de l'ordre de
10⁻³ (tout passe par des logarithmes de sommes énormes). Le cache voyage dans le
fichier jetable, jamais dans le canonique (comptes purs, déterministes).

`✅` *(17 octobre 2026, takalaya D58.)* **Cortex crée sa base, et choisit ses familles.** Une
arête de takalaya est rangée sous un octet de famille. takalaya sert quatre fonctions de famille :
les parties d'un composé, les occurrences comptées (marge, PMI, `closests`), les natures
(« est un verbe »), les déductions de la nuit. Quel octet porte chacune, c'est Cortex qui le
décide, une fois, à la création : `Takalaya("fr", structure=0, stats=1, nature=2, derived=3)`.
Les quatre numéros sont sauvés dans la base, et takalaya les y relit ; aucun n'est écrit dans son
code. Pour les quatre fonctions, Cortex n'écrit jamais un numéro de famille : `accumulate`,
`event`, `weight` choisissent la leur. Les autres octets sont des familles libres, que Cortex peut
inventer (une provenance en 4 : `accumulate_in_family(document, 4, cite, mot, 1)`) et que
takalaya range sans les interpréter : ni marge, ni PMI.

### 5.10.3 — Ce que takalaya rend à Cortex

`✅` *(Amendé le 5 octobre 2026, takalaya D56.)* Cortex **résout** chaque mot en notion
(`intern(texte)`, `id(texte)`, `candidates(langue, texte)` quand une chaîne en désigne
plusieurs, `role(nom)`, `vocabulary_id(nom)`), puis **écrit et lit par ids**, le rôle
toujours explicite : le poids d'un lien `weight(s, rôle, c)` ou tous rôles `weight_all(s, c)`,
les liens `links(s, rôle)` / `links_all(s)`, les notions proches `closests(s)`, les comptes.
Les entiers sortent donc de takalaya : ce sont les notions désambiguïsées. La chaîne ne revient
qu'à l'affichage (`name(id)`, `render(id)`, `to_text()`). *(Ancienne rédaction : « des chaînes
en entrée et en sortie, les entiers ne sortent jamais » — elle contredisait 5.10.5 et
`candidates`.)*

### 5.10.4 — Ce qui remplace quoi, à l'étape 10

| Aujourd'hui (Cortex, Python) | Demain (takalaya, Rust) |
|---|---|
| `graphe.npz` (CSR numpy : `debuts`, `cibles`, `poids`) + `vocab` | un fichier `.rkyv` (D18) |
| `graphe.txt` (forme lisible) | `to_text()` |
| `Graphe.lire(forme)` | `links(source)` |
| `Graphe.modifier(forme, cible, poids)` | `replace(source, target, weight)` |
| pas d'équivalent | `closest(notion, k)` |

### 5.10.5 — L'API de la forme finale (4 septembre 2026, D42–D50)

Ce que Cortex appelle — **résoudre**, puis tout par ids (takalaya D56) :

| appel | ce qu'il fait | où |
|---|---|---|
| `intern(texte)`, `id(texte)`, `role(nom)`, `vocabulary_id(nom)` | résoudre une chaîne en notion (la seule entrée des chaînes) | étape 2 |
| `accumulate(s, rôle, c, n)`, `replace`, `weight(s, rôle, c)`, `weight_all(s, c)`, `links(s, rôle)`, `links_all(s)`, `closests(s)`, `pmi(s, rôle, c)` | le profil, rôle explicite | étape 2 |
| `compound(tête, [(rôle, partie)], n)`, `event(verbe, parties)`, `group(nom, parties)` | hash-consing ; un fait lu dans une phrase passe par `event` | étape 2 |
| `matching(tête?, parties, interdites, natures)` | la subsomption : les composés qui contiennent la question | étape 2 |
| `occurrences(notion, rôle)`, `parts(id)`, `is_top_level(id)`, `depth(id)` | lire la structure | étapes 2–3 |
| `number(texte)`, `quantity(unité, nombre, cmp?)`, `mean_quantity(s, rôle)` | les nombres | étape 4 |
| `set_surface(id, langue, texte)`, `surface(id, langue)`, `add_trait`, `compound_at/from` | colonnes creuses | étape 4 |
| `candidates(langue, texte)` | les notions qu'une chaîne dénote — Cortex désambiguïse | étape 7 |
| `resolve(id)` | l'alias du jour | étape 8 |
| `open_layer`, `freeze`, `consolidate`, les calques de nuit | D40, D50 | étape 8 |

La politique reste à Cortex : quand poser `assoc` entre co-participants, quand ancrer un
individu (`contexte`), quelle lecture d'une ambiguïté stocker, quel candidat choisir.

## 5.11 — Les calques : la mémoire courte est une surcouche de la longue

`✅` **Cadrage du 1ᵉʳ septembre 2026** (takalaya D39/D40). Cette section fixe la
relation physique entre les magasins de 5.1 : la mémoire courte n'est pas un espace à
part — c'est un empilement de **calques** posés sur la mémoire longue.

### 5.11.1 — La règle d'inscriptibilité : une position, pas un attribut

`✅` On ne configure pas un calque en « lisible » ou « inscriptible ». La règle :
**dans chaque contexte de travail (une conversation, l'ingestion d'un document), il
existe au plus UN calque ouvert — le sommet de sa pile — et lui seul reçoit des
écritures. Tout le reste est gelé, définitivement.** Écrire « dans » un calque gelé
n'existe pas ; on écrit par-dessus, dans son propre calque ouvert.

C'est la règle de git (les commits sont immuables, seule la copie de travail s'écrit)
et d'overlayfs (N couches basses en lecture seule, une couche haute en écriture).
Côté takalaya, la règle est tenue **par les types**, pas par un drapeau vérifié à
l'exécution : un calque gelé est partagé (`Arc`), et le partage rend l'écriture
inobtenable ; geler **consomme** le calque ouvert (D40).

### 5.11.2 — La forme d'un calque : deux tables de deltas

`✅` Un calque porte deux tables, toutes deux de la même forme que la mémoire
elle-même (la machinerie unique) :

- **les ajouts** (`adds`) — des comptes qui s'**additionnent** à ce qu'il y a dessous ;
- **les écrasements** (`sets`) — des comptes qui **masquent** ce qu'il y a dessous.

**Pourquoi deux, et pas une.** Les comptes stockés sont des entiers non signés (D38) :
un delta purement additif ne peut jamais **baisser** une valeur du dessous. Cas
concret : la base dit `guitare → corde 12 400` ; « couper ce lien » (le mettre à 0)
exigerait d'ajouter −12 400 — impossible en entier non signé. L'écrasement est donc
une table à part : `sets { guitare → corde = 0 }`.

### 5.11.3 — La lecture est un pli, du haut vers le bas

`✅` Lire une valeur à travers une pile de calques : on descend du sommet vers la
base en **sommant les ajouts** ; au premier **écrasement** rencontré, on s'arrête —
sa valeur, plus les ajouts déjà accumulés au-dessus de lui. Si on atteint la base
sans écrasement : la base plus tous les ajouts.

```
base           :  guitare → corde 12 400
calque v1 gelé :  adds { corde +3, luthier +2 }
calque v2 gelé :  sets { luthier = 0 }
calque v3 OUVERT: adds { micro +1 }

vue : corde 12 403 · luthier 0 (le sets de v2 masque le +2 de v1) · micro 1
```

### 5.11.4 — Les chaînes de versions

`✅` Un document est une **chaîne** de calques : chaque version est un calque gelé
posé sur la précédente, la version courante est le calque ouvert.

- **nouvelle version** = geler le calque courant, en ouvrir un neuf par-dessus ;
- **rembobiner** (4.4) = jeter le calque ouvert — retour instantané à la version
  précédente, la base n'a jamais bougé ;
- **auditer** = lire une vue arrêtée à v1 — l'historique complet reste lisible ;
- **tasser** une chaîne devenue longue = la consolidation (5.11.6) rejoue v1..vN en
  un seul calque gelé équivalent.

Chaque version ne stocke que son delta — c'est le gain de place de l'analogie git.

### 5.11.5 — Les agrégats sont des vues, pas des stockages

`✅` Un « calque global » (un projet, la vue centrale) n'existe pas physiquement :
c'est une **vue** — une liste ordonnée de calques gelés à plier, plus au plus un
calque ouvert à soi.

```
vue doc#7    = [base, doc7v1, doc7v2] + v3 ouvert
vue projet A = [base, doc7v1, doc7v2, doc9v1]        ← une liste, rien de stocké
vue centrale = [base, tous les calques gelés retenus]
```

- **La synergie multi-fils** : chaque raisonneur (chaque fil d'exécution) tient sa
  vue et lit à travers ; tout le gelé est partagé par référence comptée — zéro
  copie, zéro verrou. Deux conversations incluent les mêmes calques gelés sans se
  voir : leurs calques ouverts sont à elles.
- **Le prix** : une lecture de vue coûte autant d'accès que la pile est profonde.
  Quand le pli devient trop profond, on **matérialise** : la consolidation fusionne
  la liste en un calque gelé unique, qui remplace ses sources dans les vues.

### 5.11.6 — La consolidation est la même mécanique à tous les étages

`✅` Un seul mouvement, du haut vers le bas de l'arbre : **ouvert → gelé → fusionné
par étage → base**. Rejouer les deltas d'une liste de calques dans un calque (ou une
base) neuf, c'est la même fonction partout — tasser une chaîne de versions, matérialiser
un projet, et la **passe nocturne** (5.7) qui verse le retenu dans la mémoire longue.
La nuit, la nouvelle base est construite **à côté** pendant que les lecteurs lisent
l'ancienne, puis le pointeur **bascule atomiquement** — aucun lecteur bloqué, jamais.
(C'est la structure d'un arbre LSM, cours takalaya 3 §5, appliquée aux calques.)

### 5.11.7 — Le seul point d'écriture partagée restant : la table de symboles

`✅` Les calques isolent les liens, mais la table chaîne ↔ entier reste **commune**
(les ids doivent être les mêmes dans tous les calques, sinon les deltas ne parlent
pas des mêmes nœuds). Deux conversations qui rencontrent des mots nouveaux écrivent
donc dans la même table. Elle est petite et en ajout seul : un verrou
lecteurs-multiples/écrivain-unique suffit, pris seulement à l'apparition d'un mot
**nouveau** — rare en régime établi.

### 5.11.8 — Ouvert

`🔸` **Conflit d'écrasements entre calques frères** d'une même vue (deux documents
qui écrasent la même arête) : l'ordre de la liste décide (le dernier gagne), et la
consolidation le signale. Les ajouts, eux, sont commutatifs — aucun conflit possible.

`🔸` **Profondeur d'empilement au POC** : deux niveaux (base + document + chat)
suffisent ; la généralisation en arbre est la même mécanique.

---

# 6. Ce qui est donné par le choix du modèle

**MLA et DSA ne sont pas des options qu'on active. Ce sont des propriétés
architecturales décidées à l'entraînement du modèle.**

- **MLA — Multi-head Latent Attention** (DeepSeek-V2, 2024 ; repris dans V3/R1).
  Compresse le cache en un vecteur latent. Les matrices de compression sont des poids
  entraînés.
- **DSA — DeepSeek Sparse Attention** (V3.2-Exp, sept. 2025). Un composant entraîné
  attribue un score à chaque élément passé ; seuls les ~2 048 meilleurs sont lus.

« Je veux MLA » se traduit par « j'utilise un modèle DeepSeek ». Ce n'est pas une brique
à spécifier, c'est un choix de modèle.

`✅` **Piège sur MLA :** son vecteur latent est optimisé pour **reconstruire** les
valeurs de l'attention, pas pour placer les notions proches côte à côte. Sa géométrie
n'est pas une géométrie de sens. **Il ne sert pas de vecteur d'adressage.** MLA compresse
le cache, l'adressage utilise un autre vecteur. Deux usages, deux vecteurs, compatibles
mais séparés.

---

# 7. Base de départ et phases

## 7.1 — LCM, retravaillé

`✅` Partir de l'architecture Meta et la retravailler.

> **LCM — Large Concept Models** (Meta AI, décembre 2024). Le modèle ne manipule pas de
> tokens : il prédit le vecteur de l'unité suivante. Le texte n'apparaît qu'aux deux
> extrémités. Il travaille dans **SONAR** (Meta, 2023), espace d'embedding livré **avec
> son décodeur**, sur ~200 langues.

**Ce qu'on garde :** le principe — tout est vecteur, le token disparaît, la traduction en
mots ne subsiste qu'à la dernière couche.

**Ce qu'on change :** l'unité. LCM travaille à la phrase, ici c'est la notion.
Conséquence : SONAR ne convient pas, le décodeur verbal est à construire (3.6).

## 7.2 — Sur la dé-vectorisation

L'affirmation « on ne peut pas repasser d'un vecteur au texte » est **fausse** :

- **vec2text** (Morris et al., EMNLP 2023) reconstruit le texte d'origine à partir du
  seul vecteur : ~92 % de textes de 32 tokens reconstruits exactement. C'est traité comme
  une faille de confidentialité dans la littérature sécurité — preuve que l'information
  est bien dans le vecteur.
- Un espace peut être **inversible par construction** s'il est livré avec son décodeur
  (cas de SONAR).

C'est lossy, ça dégrade avec la longueur, ça coûte un décodeur — mais ça marche.

## 7.3 — Le fork phase 1 / phase 2

| | Espace de travail | Mémoire lisible par l'humain | Entraînement |
|---|---|---|---|
| **Phase 1 — l'idéal** | espace de notions à dimensions nommées | **oui, par construction** | oui |
| **Phase 2 — le POC** | espace interne d'un LLM standard (kNN-LM) | non | aucun |

Ce n'est pas un choix à trancher : c'est la phase 1 et la phase 2.

---

# 8. Points ouverts

| # | Question | Section | Bloque |
|---|---|---|---|
## 8.1 — Ouverts, à traiter

| # | Question | Section | Bloque |
|---|---|---|---|
| 1 | **La partie 4 en variante substrat A** (marcheur pur) — écrite seulement pour le substrat B | 3.5.4.6 | la moitié de la mémoire courte |
| 2 | Le détecteur de notions, sur vecteurs — les outils existants travaillent sur du texte | 3.2 | toute la représentation |
| 3 | L'extracteur de rôles — composant à construire | 3.3 | l'indépendance à la langue |
| 4 | ~~D'où viennent les poids de liens~~ — **tranché** : poids dirigé, score de chemin harmonique | 5.6.9 | — |
| 5 | Seuil du « lien fort » | 2.2.3 | la taille de l'espace |
| 6 | Quel mécanisme identifie deux lexicalisations au même nœud | 2.6.4 | le vocabulaire de domaine |
| 7 | La règle de création des groupes (répétition ?) — à valider | 2.3.3 | l'agrégateur |
| 8 | Point d'entrée canonique dans un chemin | 2.4.4 | la couche de lecture |
| 9 | Le décodeur verbal — à construire, rien n'existe à cette granularité | 3.6 | la sortie |
| 10 | Rapport mots en entrée / vecteurs en sortie de la couche de lecture | 3.1 | la couche de lecture |
| 11 | Le rembobinage détruit-il le produit de la divagation | 4.4.3 | l'archive |
| 12 | Le texte brut a-t-il le droit d'exister sur disque | 4.5.1 | la qualité d'adressage |
| 13 | Mécanisme de densification | 5.4 | la création de notions |
| 14 | Mécanismes d'auto-modification (intellect et mémoire longue) | 3.7, 5.5 | deux features |
| 15 | Rapport de la décomposition phonétique avec les traits de surface ; d'où vient la forme phonétique | 2.7.4 | l'accord et le lien phonétique |
| 16 | Politique de sélection de la consolidation nocturne — quoi promouvoir | 5.7.3 | l'apprentissage par l'usage |
| 17 | ~~Induction des schémas d'abstraction~~ — **supprimé** : les schémas sont lus dans le corpus, l'abstraction est un curseur + une table de motifs | 2.8 | — |
| 18 | Règle de révision de croyance — récence, supplantation, timecode | 5.8 | la vérité dans le temps |
| 19 | Forme de la provenance sur un lien | 5.9 | l'auditabilité complète |
| 20 | ~~Le passage compte → PMI~~ — **tranché** : comptes bruts `u32` stockés, PMI en lecture (takalaya D38) | 5.10.2 | — |
| 21 | La forme exacte du score dirigé : harmonique × proximité à la cible × confiance du motif | 5.6.9.2, 3.5.11.6 | le classement des chemins |
| 22 | L'extraction des liens de procédure (`sequence`, `requires`, `condition`, `cause`, E4) par l'extracteur — nécessaire à la forme « procédure » et à la génération | 3.6.1 | la génération |
| 23 | La table des motifs : valeurs initiales, et la règle d'ajustement à l'usage | 3.5.11.6 | la qualité du raisonnement |
| 24 | Le test de prédiction masquée sur V0 (≥ 60 %) — à exécuter | 3.5.11.10 | la validation de l'analogie |
| 25 | Les seuils d'imprécision (écart de pivots, part d'inconnu tolérée) et le curseur conditionnel/question | 3.5.11.11 | le comportement face au flou |
| 26 | Les gabarits et tables de flexion par langue du décodeur (source : règles ? corpus ?) | 3.6.5 | la réalisation |

- **27.** (04/09) Les seuils de la nuit — `is_a` PMI ≥ 1,0 et 3 parents, support ≥ 3,
  chaîne ≤ 3, fusion à 0,9, scission à 0,1, masquage à 60 % — sont des **premières
  valeurs** ; M1–M3 (`REALISATION-FINALE.md` §4) les ajustent sur le vrai corpus.
- **28.** (04/09) L'index ordonné sur `numeric` pour les intervalles (`Compare`, étape 5).
- **29.** (24/10) Comment l'intellect interroge takalaya : quatre façons comparées sur un même banc (requêtes symboliques,
  réseau de graphe, vecteurs symboliques, attention branchée), et les jeux de données — `PLAN-INTELLECT.md`. Le plan et
  les jeux sont validés (24/10) ; le choix entre les façons reste ouvert, tranché par le banc d'essai (phase 7).

## 8.2 — Volontairement reportés après le POC

| Question | Section |
|---|---|
| Le critère d'arrêt, par type de raisonnement | 3.5.3.6 |
| Ce qui règle les cinq curseurs des formes d'intelligence | 3.5.5 |
| Ce qui fait passer du régime diffusion au régime dirigé | 3.5.4.1 |
| L'écriture dans le graphe pendant la pensée | 3.5.8 |
| Chemins parallèles | 3.5.9 |
| ~~Le calque par chat en mémoire courte~~ — mécanisme cadré (5.11) ; reste l'usage exact | 4.6, 5.11 |
| Vitesse de décroissance du poids et son auto-adaptation | 4.2.3 |
| Visualisateur de graphes — audit du savoir + trace de raisonnement | à cadrer |

**Méthode retenue pour les points 10 et 11 :** lister les cas d'usage concrets, puis en
déduire les conditions. Ces mécanismes ne se définissent pas dans le vide.

---

# 9. Références à vérifier

| Sujet | Référence |
|---|---|
| Concepts en nœuds, liens pondérés, propagation | **Collins & Loftus**, 1975 — *A spreading-activation theory of semantic processing* |
| Graphe du sens indépendant de la syntaxe, verbe en nœud, rôles autour | **AMR — Abstract Meaning Representation** — Banarescu et al., 2013 |
| Jeu de rôles sémantiques restreint | **PropBank** |
| Jeu de rôles large, propre à chaque situation | **FrameNet** |
| Réseau sémantique multilingue à arêtes pondérées | **ConceptNet** — Speer et al., 2017 |
| Concepts partagés entre ~500 langues | **BabelNet** — Navigli |
| Typologie des langues à cadrage verbal / satellitaire | **Talmy** |
| Les FFN d'un transformer sont une mémoire clé-valeur | **Geva et al.**, EMNLP 2021 — *Transformer Feed-Forward Layers Are Key-Value Memories* |
| Relation = translation dans l'espace vectoriel (`départ + relation ≈ arrivée`) | **TransE** — Bordes et al., 2013 |
| Raisonner en marchant dans un graphe de connaissances | **MINERVA** — Das et al., ICLR 2018 · **DeepPath** — Xiong et al., 2017 |
| Calcul sur graphe par passage de messages | **Gilmer et al.**, 2017 — *Neural Message Passing* |
| Mémoire externe avec matrice de liens temporels | **DNC** — Graves et al., Nature 2016 |
| Parcours de graphe + recherche vectorielle | **GraphRAG** — Microsoft, 2024 |
| Apprendre quand s'arrêter de calculer | **ACT** — Graves, 2016 · **PonderNet** — Banino et al., 2021 |
| La chaîne de pensée textuelle n'est pas fidèle au calcul réel | **Turpin et al.**, 2023 — *Language Models Don't Always Say What They Think* |
| Propagation d'activation, forme calculatoire | **Personalized PageRank** |
| Vecteurs creux à dimensions nommées, interprétables | **SPLADE**, 2021 |
| Chemin sujet → prédicat → objet | **triplets RDF** |
| Modèle opérant sur des vecteurs de sens | **LCM** — Meta, déc. 2024 |
| Espace inversible avec décodeur | **SONAR** — Meta, 2023 |
| Inversion vecteur → texte | **vec2text** — Morris et al., EMNLP 2023 |
| Raisonnement en espace continu | **Coconut** — Hao et al., Meta, déc. 2024 |
| Mémoire externe sans entraînement | **kNN-LM** — Khandelwal et al., ICLR 2020 |
| Mémoire externe par chunks | **RETRO** — Borgeaud et al., DeepMind, 2022 |
| Mémoire clé-valeur entraînée | **Memory Layers at Scale** — Meta, 2024 |
| Localisation/édition d'un fait dans les poids | **ROME / MEMIT** — Meng et al. |
| Éviction de cache par score d'attention | **H2O** — Zhang et al., NeurIPS 2023 |
| Persistance de l'importance | **Scissorhands** — Liu et al., NeurIPS 2023 |
| Puits d'attention | **StreamingLLM** — Xiao et al., ICLR 2024 |
| Dilution de l'attention en contexte long | **Lost in the Middle** — Liu et al., 2023 |
| Compression du cache | **MLA** — DeepSeek-V2, 2024 |
| Attention creuse | **DSA** — DeepSeek-V3.2-Exp, sept. 2025 |
| Mining de règles lisibles sur graphes de connaissances | **AMIE** — Galárraga et al., 2013 · **AnyBURL** — Meilicke et al., 2019 |
| Induction de règles logiques depuis des exemples | **Programmation logique inductive (ILP)** |
| Structures de connaissance — l'idée derrière la donnée | **Scripts** — Schank & Abelson, 1977 |
