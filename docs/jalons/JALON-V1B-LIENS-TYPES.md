# Jalon V1.b — Les liens typés

> **Ce que ça doit faire.** Le « comment » vient après.
> C'est le centre du projet (5.6.5 de SPEC-POC).

---

# 1. L'objectif, en une phrase

**Un lien doit dire ce qu'il relie, pas seulement qu'il relie.**

Aujourd'hui : `chat ─0,8─ manger` — les deux vont ensemble, on ne sait pas comment.
Après : `manger --agent--▶ chat` — le chat est celui qui mange.

---

# 2. Ce qui doit exister à la fin

| | |
|---|---|
| **Deux sortes de liens qui cohabitent** (2.4.3) | l'**association** — permanente, non typée, ce qu'une notion *est* · le **chemin** — typé, transitoire, ce qui *se passe* |
| **Un vocabulaire de rôles** | jeu restreint, façon PropBank : agent, patient, instrument, lieu, temps, manière, attribut (2.4.5) |
| **Un extracteur** | produit les rôles depuis le texte, ou depuis la sortie de ce qui produit déjà les associations |
| **Des chemins parcourables** | `chat ─▶ manger ─▶ souris` avec un rôle à chaque traversée |

---

# 3. Ce qui doit être vrai — critères vérifiables

## 3.1 — Les triplets sont justes

On tire 100 relations typées au hasard, on les lit une par une :

```
manger  --agent--▶    chat        oui / non
manger  --patient--▶  souris      oui / non
```

**Seuil à fixer, ordre de grandeur 80 %** — même protocole que le critère 2 de l'étape
3.3, celui qui a détecté le balisage de tableau.

## 3.2 — La relation est un nœud, pas une étiquette d'arête

`manger` doit être **le nœud `manger`**, présent dans le graphe au même titre que
`chat` (2.4.1). Le chemin passe *par* lui.

**Comment on vérifie :** `manger` existe dans la liste des notions et a ses propres liens.

## 3.3 — Le rôle rend le chemin indépendant de l'ordre des mots

Deux phrases d'ordres différents disant la même chose doivent produire **le même objet** :

```
« le chat mange la souris »        (sujet-verbe-objet)
« la souris est mangée par le chat » (passif, ordre inversé)
```

**Comment on vérifie :** on donne les deux au système, on compare les chemins produits.

## 3.4 — Le cinquième curseur devient opérationnel

C'est le test qui compte le plus, parce qu'il porte le pilier « intelligence
configurable ». Aujourd'hui le curseur « types de liens suivis » n'a rien à sélectionner.

Après V1.b, deux réglages doivent produire des pensées de **nature** différente sur la
même question :

| Réglage | Ce qu'il doit produire |
|---|---|
| suivre les liens d'**association** seuls | l'intuition, l'analogie — ce qui vient à l'esprit |
| suivre les liens de **rôle** seuls | le raisonnement structuré — qui fait quoi à quoi |

**Comment on vérifie :** même question, les deux réglages, on lit les deux sorties. Si
elles se ressemblent, V1.b n'a rien apporté au pilier.

## 3.5 — Les détours fonctionnent

`« le chat mange la souris bleue qui court »` doit produire une ramification, pas une
chaîne (2.4.4) :

```
chat ─▶ manger ─▶ souris
                    │
              ┌─────┴─────┐
            bleue       court
```

## 3.6 — L'origine est unique

`✅` Contrainte de conception déjà tranchée (2.4.3) : **association et rôles viennent
d'une même origine**, ou l'un dérive de la sortie de l'autre.

**Ce que ça interdit :** prendre un graphe de relations tout fait et le plaquer à côté du
graphe d'associations construit sur notre corpus. Deux sources indépendantes produiraient
deux graphes sans rapport.

**Comment on vérifie :** toute relation typée doit relier des notions qui existent déjà
dans le graphe d'associations.

---

# 4. Ce que ça débloque

| Pour | Effet |
|---|---|
| **V2** | le décodeur reçoit une **structure** (qui fait quoi) au lieu d'une liste de mots. Sans rôles, il n'aurait rien à mettre en phrase |
| **Le pilier « intelligence configurable »** | c'est le seul jalon qui le rende démontrable |
| **La marche dirigée** | pouvoir répondre à « qui a fait quoi », pas seulement « à quoi ça fait penser » |

---

# 5. Hors périmètre, explicitement

| Ce qui n'est **pas** dans V1.b | Où ça va |
|---|---|
| Rendre une phrase lisible | V2 |
| Le raisonnement appris (familles 3, 4, 5) | V3, demande un budget d'entraînement |
| La mémoire courte | V3 |
| L'indépendance à la langue | V3 |
| Promouvoir un chemin fréquent en nœud | écarté pour l'instant (2.4.7) |

---

# 6. Ce que la recherche a tranché

## 6.1 — La méthode : compter des triplets au lieu de paires

`✅` **On passe la clé du compteur de `(a, b)` à `(a, lien, b)`, en gardant
l'information mutuelle locale.**

**Ce que « lien » désigne :** l'étiquette de dépendance syntaxique. Un analyseur en
dépendances lit une phrase et rend, pour chaque mot, de quel autre mot il dépend et à
quel titre.

```
« Le soldat lit un livre »
    soldat --nsubj--▶ lit          →  triplet (soldat, sbj_tr, lire)
    livre  --obj--▶   lit          →  triplet (livre, obj, lire)
```

**Le changement dans le code est minuscule : la clé du compteur gagne un champ.** Tout le
reste — la répartition en tranches, la parallélisation, la mesure, l'élagage — est déjà
écrit et ne bouge pas.

## 6.2 — Pourquoi ça satisfait la contrainte d'origine unique, littéralement

Le même comptage se lit de deux façons :

| Lecture | Résultat |
|---|---|
| **on somme sur tous les liens** | `soldat ─ lire` non typé — **exactement le graphe actuel** |
| **on tranche par lien** | `soldat --sbj_tr--▶ lire`, `livre --obj--▶ lire` |

`✅` **Une source, deux sorties. Il n'y a pas d'alignement à faire parce qu'il n'y a
jamais eu deux graphes.** C'est la définition littérale de la contrainte de 2.4.3.

Formulation des auteurs du cadre de référence : *« the Distributional Memory framework
extracts distributional information **once and for all** from the corpus, in the form of
a set of weighted **word-link-word** tuples arranged into a third-order tensor. Different
matrices are then generated from the tensor… »*

## 6.3 — La mesure retenue était déjà la bonne

`✅` **La Distributional Memory** (Baroni & Lenci, prix Test-of-Time ACL 2020) emploie
exactement l'**information mutuelle locale**, valeurs négatives ramenées à zéro, et pour
exactement la raison qu'on avait constatée seuls sur `water → aquifer` — citation des
auteurs : *« a heuristic variant of pointwise MI to avoid its bias towards overestimating
the significance of low frequency events »*.

Le choix fait empiriquement en 3.2.4 est celui du cadre de référence.

**Chiffres du cadre, sur 2,83 G tokens — très proche de nos 3,13 G :**

| Variante | Types de liens | Triplets non nuls | Tenseur |
|---|---|---|---|
| DepDM | 796 | ~110 M | — |
| TypeDM | 25 336 | ~130 M | **1,1 Go** |

Qualité : SemEval-2007 classification de relations **F 66,4**, devant les systèmes
supervisés spécialisés du concours. Faiblesse connue : analogies SAT 42,4 % contre 56,1
pour une méthode dédiée.

## 6.4 — Le coût

`✅` **2,7 heures sur 32 processus CPU. Le GPU ne sert toujours pas.**

spaCy `en_core_web_lg` : 10 014 mots/s par processus. Sur 3,13 G de mots bruts :

| Processus | Temps |
|---|---|
| 16 | 5,4 h |
| 32 | **2,7 h** |
| 48 | 1,8 h |

Contre 14 min 29 s aujourd'hui : facteur 11 à 22. On passe d'un quart d'heure à une
demi-journée, pour tout le pilier « intelligence configurable ».

## 6.5 — Le vocabulaire de rôles

`✅` **VerbAtlas — 466 frames, exactement 26 rôles.**

PropBank est écarté : son inventaire réel est ouvert (ARG0–ARG7, plus les variantes C- et
R-, plus 22 types ARGM), ce qui contredit la cible « jeu restreint » de 2.4.5.

---

# 7. Ce qui est définitivement écarté, et pourquoi

## 7.1 — Typer le graphe actuel après coup : impossible

**Le mécanisme.** Le compteur enregistre, pour `chat` et `manger` vus dans la même
fenêtre, un nombre. Ce nombre est **symétrique par construction** — `n(chat, manger)` et
`n(manger, chat)` comptent les mêmes occurrences.

Or `manger --agent--▶ chat` et `chat --agent--▶ manger` sont deux affirmations
différentes dont une seule est vraie. Elles doivent donc se distinguer par quelque chose.
Ce quelque chose n'est nulle part dans le fichier : les deux directions ont, au bit près,
la même valeur.

**Un classifieur ne peut pas récupérer une information qui n'a jamais été écrite.** Ce
n'est pas un défaut de méthode ni un manque de données : la clé du compteur a jeté la
direction au moment du comptage.

**La mesure qui le prouve.** Roller, Kiela & Nickel 2018, table 2 — prédiction de la
direction d'une relation sur BLESS :

| Méthode | Exactitude |
|---|---|
| **similarité cosinus** (fenêtres symétriques) | **0,00** |
| motifs de Hearst orientés | **0,96** |

Pas « faible » : zéro. La différence tient à ce qui a été compté — un motif comme
*« animals such as cats »* enregistre un sens de lecture, une fenêtre non.

**Le précédent chiffré.** TransOMCS fait exactement cette conversion (graphe de
co-occurrence ASER → relations typées ConceptNet) : 18,48 M triplets, précision **de
37,5 % à 85,7 %** selon la relation, les auteurs qualifiant eux-mêmes les données de
*« quite noisy »*. Notre critère 3.1 exige 80 %. Cette voie échoue sur la majorité des
relations.

## 7.2 — Fusionner un graphe externe : écarté par la contrainte, pas par la licence

Wikidata est le meilleur candidat côté licence — 122,5 M items, 1,65 G déclarations,
**CC0**. ConceptNet, DBpedia et YAGO 4.5 sont en partage à l'identique et
contamineraient le graphe à la redistribution.

Mais quelle que soit la licence, **un graphe externe est une seconde origine**. Ses
relations ne viennent pas de notre corpus et **ne peuvent donc pas justifier nos poids** :
on ne pourrait pas répondre à « pourquoi ce lien pèse 0,8 » en montrant le lien typé.

`✅` À traiter comme une couche déclarée séparément, jamais fondue.

## 7.3 — Les autres extracteurs : réalisables mais coûteux, et ils font perdre la couverture

| Source | Temps pour 6,4 M articles | Réserve |
|---|---|---|
| **Comptage (a, lien, b)** | **2,7 h, sans GPU** | — |
| DetIE | 1,3 – 2,3 j | |
| ReLiK | 3 – 6 j | |
| OpenIE6 | 29 – 52 j | dépendances figées à Python 3.6 |
| Étiquetage de rôles AllenNLP | 64 – 116 j | projet archivé fin 2022 |
| Extraction par LLM | 37 – 55 **jours-H100**, ou 9–20 k$ | hors budget |

Tous ces systèmes **peuvent** satisfaire la contrainte d'origine unique, mais seulement
en jetant le graphe actuel et en recalculant l'association depuis leurs sorties. Or ils
n'émettent un triplet que là où ils reconnaissent une structure, tandis que le graphe
actuel a un lien pour toute paire vue 5 fois. **La couverture chuterait, et le critère 1
de l'étape 3.3 — 90 % des mots d'un texte ont un nœud — serait directement menacé.**

## 7.4 — Trois avertissements sur les chiffres publiés

À garder en tête si on compare des systèmes plus tard :

- **Les F1 CaRB de l'extraction ouverte sont optimistes d'environ 26 points** face à un
  scoreur au niveau du fait. Un système « à 52 » n'est pas bon un triplet sur deux.
- **Le Smatch surestime l'AMR** : un modèle à 84 Smatch tombe à 14-15 % sur les étiquettes
  jamais vues, et des experts humains n'acceptent que **62 %** des sorties.
- **Les LLM sont mauvais en rôles sémantiques** : 40,42 F1 contre plus de 91 pour les
  modèles supervisés. Cinquante points d'écart.

---

# 8. Ce qui reste à concevoir

| # | Question ouverte |
|---|---|
| 1 | **Quel jeu de liens de dépendance garder** — DepDM en compte 796, TypeDM 25 336. Lequel, et faut-il les regrouper ? |
| 2 | **Comment passer des étiquettes de dépendance aux 26 rôles VerbAtlas** — ce ne sont pas les mêmes objets |
| 3 | **Où le rôle est stocké** — il n'est pas un nœud (2.4.6) |
| 4 | **Le point d'entrée d'un chemin** — commence-t-il toujours au même type de nœud |
| 5 | **La taille du tenseur** — 130 M triplets non nuls chez DM ; combien chez nous, et tient-il en RAM ? |
