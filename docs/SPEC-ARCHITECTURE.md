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

`⬜` **D'où viennent les poids de liens ?** Voir 5.6 — les sources sont détaillées là.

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

## 2.8 — Les calques : hauteur d'abstraction et aspects parallèles

`🔸` **Proposé — issu de la discussion de cadrage. C'est la réponse à « comment le savoir
devient intelligent sans cesser d'être auditable ».**

### 2.8.1 — Le problème

Les poids d'un LLM sont **intelligents** (ils généralisent) mais **pas auditables**. Le
graphe de chemins (2.4) est **auditable** mais, seul, **pas intelligent** : il ne stocke
que des instances ; le parcourir revient à suivre le poids le plus fort (bête) ou à y
ajouter du hasard (chaotique). Il manque **la profondeur** — ce qui, dans un transformer,
vient de l'empilement de couches de plus en plus abstraites.

> **Ce qui n'est PAS le manque : l'information.** Levy & Goldberg (5.6.3) ont montré que
> les plongements ≈ une factorisation de la matrice de co-occurrences — que le graphe
> possède déjà (ses poids). La matière première du premier niveau est là. Ce qui manque
> est **au-dessus**.

### 2.8.2 — La réponse : des schémas dérivés qui pointent vers le bas

`✅` **On garde la base** (les instances = la vérité auditable) et **on dérive au-dessus**
des nœuds plus abstraits — des **schémas** — induits de la masse des instances, **qui
pointent vers les instances qu'ils résument**.

> **Schéma** : un nœud abstrait qui généralise plusieurs chemins concrets et garde le
> lien vers eux. Il porte l'**idée** derrière la donnée, là où un chemin isolé ne porte
> qu'un cas.

Cas concret. Instances (hauteur 0), pondérées :

```
cat  →agent→ eat →patient→ mouse    100 000
dog  →agent→ eat →patient→ bone      40 000
wolf →agent→ eat →patient→ deer       8 000
```

Schéma dérivé (hauteur 2) :

```
[animal] →eat→ [food]     couvre { les chemins ci-dessus }
```

Ce nœud unique **garde l'idée** (« les animaux mangent »), **assemble** les triplets en
une unité réutilisable, **généralise** (`lynx` étant un animal, il prédit `lynx →eat→
[food]` jamais vu — le saut à la LLM, mais **c'est une règle lisible et vérifiable**), et
**reste auditable** (on liste ses instances et on juge, mesure 5.6.6).

`✅` **C'est la profondeur du transformer, rendue explicite.** 3.5.2 : une couche =
agréger sur un graphe + consulter une mémoire, répété N fois. Les N couches SONT les
niveaux d'abstraction, opaques. Ici chaque niveau est un **nœud lisible**.

### 2.8.3 — Un seul graphe poreux, pas des étages étanches

`✅` **Décidé.** Pas de couches séparées. Un seul graphe ; chaque nœud porte une
**hauteur d'abstraction** — un nombre : 0 = instance concrète, plus haut = plus abstrait.
**Les liens traversent les hauteurs librement** : `cat` (h0) pointe directement vers
`animal` (h1, lien `is-a`) et est atteint par le schéma `[animal] →eat→ [food]` (h2).

> **Hauteur d'abstraction** : le degré de généralité d'un nœud. Pas un étage clos — une
> étiquette sur le nœud, comme la portée (5.2).

### 2.8.4 — Une même notion vit à plusieurs hauteurs

`✅` **Décidé.** Un nœud n'est pas dupliqué par niveau. `eat` est le **même nœud** dans le
chemin concret `cat →eat→ mouse` (h0) et dans le schéma `[animal] →eat→ [food]` (h2) : il
est **référencé aux deux hauteurs**.

**Le « sauf si ».** Quand une notion abstraite est de toute façon déjà présente en bas
(comme `eat`), on ne crée **aucun lien vers elle-même** : c'est un seul nœud. Seuls des
nœuds **distincts** à des hauteurs différentes sont reliés — `cat` (h0) `is-a` `animal`
(h1). Ce qui s'abstrait, ce sont les **arguments** (`cat` → `animal`), pas forcément le
prédicat.

### 2.8.5 — Deux axes de calques, orthogonaux

Le mot « calque » recouvre deux choses ; il faut les distinguer :

- **Calque de hauteur** — même aspect, généralité croissante : instance → type → schéma
  (2.8.2).
- **Calque d'aspect** — même hauteur, dimension différente de la même entrée : le sens
  (2.4), le **son** (décomposition phonétique, 2.7), la **quantité** (nombres, unités,
  dates)… Chacun est une lecture parallèle du même corpus.

`🔸` **Le patron se généralise** : ajouter un aspect ou une hauteur ne change pas la
machinerie — toujours des nœuds, des liens typés, et deux étiquettes (hauteur, aspect).
La phonétique n'est plus un cas spécial : c'est le premier calque d'aspect.

### 2.8.6 — Le raisonnement = naviguer entre hauteurs et aspects

`✅` Le parcours (3.5) ne reste plus à plat : il **monte** (généraliser vers un schéma),
**applique** le schéma (une règle lisible), **descend** (spécialiser vers des instances),
et **change d'aspect** quand le sujet l'exige.

`✅` **Le « sélecteur de calques » est une forme d'intelligence** (3.5.5) : selon le
sujet, il lit la bonne hauteur et le bon aspect, pour n'utiliser que l'essentiel. Les
cinq curseurs de 3.5.5 s'étendent — ils sélectionnent aussi hauteur et aspect.

`✅` **L'LLM se réduit à l'expression de surface** (3.6) : mettre en mots le chemin que la
navigation a décidé. **Il ne pense pas.** L'objection « un pseudo-LLM perd l'information
et n'est pas auditable » tombe : l'essence n'est plus extraite par une boîte noire, elle
est **matérialisée** dans les calques.

### 2.8.7 — Le point ouvert central

`⬜` **Comment induire les bons schémas — « intelligemment ».** Le grand problème restant.
Des méthodes **proposent** des règles lisibles depuis un graphe : **AMIE**, **AnyBURL**
(mining de règles sur graphes de connaissances), la **programmation logique inductive**.
Mais **classer les utiles** (ni triviales, ni fausses) reste à concevoir. Voisin
conceptuel : les **frames / scripts** (Schank & Abelson ; FrameNet, partie 9).

### 2.8.8 — Le prix, assumé

`✅` **Le volume.** Instances + tous les calques = beaucoup plus qu'un LLM, car **non
compressé** — sacrifice explicite (7.3) contre l'auditabilité et la précision. `⬜` À
décider : quels calques matérialiser, lesquels calculer à la demande.

---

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
fait **l'expression, jamais la pensée** (2.8.6). Ça découple raisonnement déterministe
(vecteurs) et expression variable (le petit modèle) — ce que 3.6 veut déjà — et dé-risque
le plus gros ⬜ avec de l'existant. Le décodeur n'a pas besoin d'être auditable : ce qu'il
met en mots l'est déjà (le chemin).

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

`🔸` **Proposé, non cadré.** La mémoire longue durée porte un calque **par projet**
(l'archive de contexte, 5.2). La mémoire courte pourrait porter un calque **par chat**,
sur le même principe : même espace, étiquette de portée différente.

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

`⬜` Choix non arrêté.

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
| 4 | D'où viennent les poids de liens entre notions | 2.2.3 | la construction de l'espace |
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
| 17 | Comment induire les bons schémas d'abstraction, et lesquels matérialiser | 2.8.7, 2.8.8 | l'intelligence du savoir |
| 18 | Règle de révision de croyance — récence, supplantation, timecode | 5.8 | la vérité dans le temps |
| 19 | Forme de la provenance sur un lien | 5.9 | l'auditabilité complète |

## 8.2 — Volontairement reportés après le POC

| Question | Section |
|---|---|
| Le critère d'arrêt, par type de raisonnement | 3.5.3.6 |
| Ce qui règle les cinq curseurs des formes d'intelligence | 3.5.5 |
| Ce qui fait passer du régime diffusion au régime dirigé | 3.5.4.1 |
| L'écriture dans le graphe pendant la pensée | 3.5.8 |
| Chemins parallèles | 3.5.9 |
| Le calque par chat en mémoire courte | 4.6 |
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
