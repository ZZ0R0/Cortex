# SPEC — POC V1

> Réduction de `SPEC-ARCHITECTURE.md` à ce qui est réalisable en situation réelle.
> Document vivant, même format : on part du gros, on descend vers le petit.

**État de chaque point :**
`✅` décidé · `🔸` proposé, en attente de validation · `⬜` ouvert · `⏸` reporté

---

# 1. Périmètre

## 1.1 — Ce qui est gardé de la phase 1

| Élément | Référence spec |
|---|---|
| La notion comme unité | 2.1 |
| La liste de liens pondérés comme seul objet stocké | 2.2.4 |
| Le graphe lisible et éditable par un humain | 2.2.2 |
| Le raisonnement comme parcours de graphe | 3.5.3.3 |
| Les formes d'intelligence comme politiques de parcours | 3.5.5 |
| L'index des notions en mémoire courte, avec poids | 4.1.2 |

## 1.2 — Ce qui est sacrifié, et pourquoi

| Sacrifié | Raison | Ce que ça coûte |
|---|---|---|
| **« Pas de texte »** — chaque nœud porte son étiquette texte sur disque | débloque trois composants d'un coup : détecteur de notions, extracteur de rôles, décodeur verbal — tous outillés sur du texte, aucun n'existe sur vecteurs | rien structurellement : la VRAM ne contient toujours que le graphe, le raisonnement se fait toujours dessus |
| **Les notions composées** — V1 ne connaît que des notions d'un seul mot | le détecteur de groupes est le composant central, pas encore construit (5.6.5) | `guitare électrique` est deux notions au lieu d'une |
| **Les liens typés** — V1 n'a que des liens d'association non typés | seul le comptage statistique est disponible sans le modèle d'extraction | pas de rôles, donc **pas de chemins au sens de 2.4** |
| **Le raisonnement appris** — familles 3, 4, 5 | hors budget | pas d'inférence non triviale |
| **L'indépendance à la langue** | le mappage vers des nœuds partagés vient après | une seule langue |
| **L'auto-modification** | non cadrée | — |

## 1.3 — Ce que le POC démontre

1. **Le graphe est lisible** par un humain, sans outil d'interprétation.
2. **On modifie un poids, la sortie change.** C'est la démonstration centrale.
3. **Le chemin parcouru est le raisonnement** — pas une explication reconstruite après
   coup, contrairement à la chaîne de pensée d'un LLM (3.5.6.2).
4. **Les curseurs changent la nature de la pensée** — même graphe, même question,
   réglages différents, réponse d'une autre nature.

`✅` Le point 4 est le pilier fondateur du projet, et il est démontrable **sans entraîner
quoi que ce soit**.

**Réserve sur le point 4 :** sur les cinq curseurs de 3.5.5, **quatre sont actifs en
V1**. Le cinquième — « types de liens suivis » — n'a rien à sélectionner tant qu'il
n'existe qu'une sorte de lien. Il arrive avec le modèle d'extraction.

## 1.4 — Ce que le POC n'est pas

`✅` **Ce n'est pas un assistant conversationnel.** Avec des nœuds d'un seul mot, des
liens non typés et une marche non entraînée, il ne répondra à aucune question de façon
satisfaisante. C'est un démonstrateur des quatre points ci-dessus, pas un produit.

---

# 2. Contexte matériel

| | |
|---|---|
| Machine | RTX 5070 Ti — 16 Go VRAM · Debian |
| Existant | stack d'inférence locale en place (ik_llama.cpp / DeepSeek) |

`✅` **Le POC V1 n'utilise pas le GPU.** Les étapes 1 et 2 sont du comptage sur CPU, les
étapes 4 à 7 du parcours de graphe. Aucune inférence neuronale nulle part.

Deux conséquences : la V1 tourne sur n'importe quelle machine, et la 5070 Ti reste
entièrement libre pour ce qui vient après — le modèle d'extraction, puis le raisonneur.

---

# 3. Les sept étapes

## 3.0 — Le corpus

**Critères retenus** (5.6.8) : anglais intégral · licence ouverte ou non commerciale ·
déjà au format texte exploitable, sans traitement au cas par cas · le plus gros possible,
à affiner ensuite.

### 3.0.1 — Décision : deux corpus, deux rôles

`✅` **Régler les paramètres sur Wikipédia, construire le graphe final sur FineWeb-Edu.**

| Corpus | Rôle | Pourquoi |
|---|---|---|
| **Wikipédia anglais** — ~7 M articles, CC BY-SA, ~20-25 Go après extraction | **régler les 4 paramètres** de 3.1.2 et 3.2.3 | assez petit pour reconstruire le graphe et le mesurer **en boucle**, ce dont l'étape 3.3 a besoin. Coûte une passe d'extraction du wikitexte, une seule fois |
| **FineWeb-Edu** (HuggingFace, 2024) — ~1,3 T tokens, ODC-BY, déjà en texte brut | **construire le graphe final**, paramètres figés | filtré sur la qualité éducative → beaucoup moins de déchet, ce qui décide du critère 4 de l'étape 3.3 |

**Le raisonnement :** l'étape 3.3 exige d'itérer — quatre paramètres dont aucune valeur
ne se devine. Or FineWeb-Edu fait environ **250 fois Wikipédia** en nombre de tokens : ce
qu'une passe sur Wikipédia coûte en heures, FineWeb-Edu le coûte en semaines. Sans le
détour par Wikipédia, il faudrait régler quatre paramètres à l'aveugle sur un corpus
traitable une seule fois.

### 3.0.2 — Écartés

| Corpus | Raison |
|---|---|
| **FineWeb** (~15 T tokens) | non filtré — le déchet fait échouer le critère 4 de 3.3 |
| **Dolma**, **C4** | valables, mais FineWeb-Edu domine sur le rapport propreté/taille |
| **Project Gutenberg** | anglais du 19ᵉ siècle, fausserait le graphe |
| **The Pile** | licence compliquée, sous-ensembles retirés pour droits d'auteur, disponibilité fragmentée |

### 3.0.3 — Contrainte de disque, et pourquoi elle ne bloque pas

Disque disponible : **601 Go**. FineWeb-Edu intégral représente plusieurs téraoctets de
texte — il ne tient pas.

`✅` **Ce n'est pas bloquant : le corpus n'a pas besoin d'être stocké.** Le traitement est
en flux — on lit un morceau de texte, on incrémente des compteurs, on jette le texte.
Seuls les compteurs sont conservés, et ils sont petits (5.6.7 : ~400 Mo pour le graphe
final).

La contrainte réelle sur FineWeb-Edu est donc la **bande passante et le temps**, pas le
disque. Wikipédia, lui, tient très largement et sera stocké localement pour permettre les
passes répétées.

## 3.1 — Construire la liste des nœuds

| | |
|---|---|
| **Entre** | le corpus brut |
| **Sort** | une liste de notions avec leur fréquence |
| **Coût** | comptage, CPU |

### 3.1.1 — Les quatre opérations

1. **Segmentation en mots.**
2. **Lemmatisation** — `guitares` → `guitare`, `playing` → `play`. Sans ça, la même
   notion est éclatée entre ses formes et chaque forme a des comptages trop faibles pour
   être exploitables.
3. **Filtrage des mots de liaison** — liste fermée d'environ 150 mots en anglais.
4. **Seuil de fréquence** — une notion vue 3 fois donne des statistiques inutilisables.

### 3.1.2 — Décisions à prendre

`⬜` **Seuil de fréquence.** Il décide seul de la taille du graphe. À 100 occurrences
minimum sur un gros corpus, on garde l'ordre de quelques centaines de milliers de
notions ; à 10, on descend dans les millions, avec les fautes de frappe et le déchet. **À
mesurer sur le corpus retenu, pas à décider d'avance.**

`⬜` **Casse.** `Apple` et `apple` : fusionner perd la distinction entreprise/fruit, ne
pas fusionner double une partie du vocabulaire.

`⬜` **Lemmatisation.** Elle fusionne `play` / `plays` / `playing`, ce qu'on veut. Elle
fusionne aussi des emplois qu'on aurait peut-être voulu séparer.

## 3.2 — Compter les arêtes

| | |
|---|---|
| **Entre** | la liste de nœuds + le corpus |
| **Sort** | pour chaque notion, sa liste de liens pondérés |
| **Coût** | une passe, CPU, parallélisable |

### 3.2.1 — Les quatre opérations

1. **Fenêtre glissante** — pour chaque occurrence d'une notion, regarder les N mots
   autour.
2. **Comptage des paires.**
3. **Calcul du PMI** sur chaque paire.
4. **Élagage** — ne garder que les K liens les plus forts par notion.

### 3.2.2 — La taille de fenêtre décide de la nature du graphe

C'est le paramètre le plus structurant de toute l'étape.

| Fenêtre | Ce que le graphe capture | Exemple |
|---|---|---|
| **Étroite** — 2 à 5 mots | des relations de proximité grammaticale | `guitare` ↔ `électrique`, `jouer` |
| **Large** — 50 à 100 mots, ou le document entier | des relations de sujet | `guitare` ↔ `concert`, `public`, `tournée` |

**Ce ne sont pas deux réglages d'une même chose, ce sont deux graphes différents.** Le
premier dit de quoi une notion est faite, le second dans quel monde elle vit.

`⬜` Non tranché. Les deux peuvent être construits et comparés à l'étape 3.3.

### 3.2.3 — Décisions à prendre

`⬜` **Nombre de liens gardés par notion.** 50, 100, 200 ? Décide de la taille finale et
du pouvoir de discrimination (critère 3 de 3.3).

### 3.2.4 — Ce que les premières constructions ont établi

Trois défauts constatés sur le corpus de rodage, corrigés. Tous étaient prévus en
principe ; aucun n'aurait pu être réglé sans exécuter.

**1. La lemmatisation doit s'appuyer sur le corpus, pas sur des règles seules.** `✅`

Les règles de suffixe produisent des mots qui n'existent pas : `bottling` → `bottl`,
`submerging` → `submerg`, `resuming` → `resum`. Le corpus, lui, contient `bottle`,
`submerge`, `resume`.

**Règle retenue : ne jamais produire une forme que le corpus n'atteste pas.** Si la
règle sort un mot inconnu, on tente de lui rendre son « e » final ; si ça ne donne rien
de connu, on garde la forme d'origine plutôt que d'inventer. La table se construit sur
les comptages de la première passe. **Point ouvert n°3 réglé.**

**2. Le PMI brut classe les partenaires rares en tête.** `✅`

Constaté : `water → gargoyle`, `water → soapy`, tous au même poids. Ce sont des paires
vues juste assez de fois avec un mot rare.

**Correction retenue : lissage de la marginale de la cible** par une puissance
`alpha = 0,75`, ce qui réduit l'avantage mécanique des notions rares.
`alpha = 1` rend la formule d'origine. Correction standard, Levy & Goldberg (2015).

**3. Le lissage ne suffit pas — il faut changer de mesure.** `✅`

Même lissé, le PMI place `water → aquifer` en tête. **Ce n'est pas une erreur de la
mesure** : `aquifer` n'apparaît presque que près de `water`, donc l'association est
réellement forte. C'est inutile comme lien principal de `water`, parce que du point de
vue de `water`, `aquifer` reste un partenaire rare.

**Mesure retenue : l'information mutuelle locale — `n(a,b) × PMI(a,b)`.** Elle exige
d'être **à la fois distinctif et bien attesté**, là où le PMI seul ne mesure que le
distinctif.

Effet mesuré, mêmes données, seule la mesure change :

| Notion | PMI lissé seul | Information mutuelle locale |
|---|---|---|
| `water` | aquifer, aqueduct, submerged, soapy, spat | **salt, fresh, river, drink, lake, air** |
| `war` | postwar, peloponnesian, rojava, intensify | **world, civil, battle, end, vietnam** |
| `science` | lem, pseudoscience, dentistry, objectivity | **fiction, computer, mathematics, technology** |
| `city` | erlangen, legnica, safest, roundabout | **capital, york, largest, population, town** |

**Point ouvert n°6 réglé.** Les deux mesures restent disponibles en paramètre : `ppmi`
mesure le distinctif, `lmi` le distinctif attesté.

`⬜` Le comptage minimal d'une paire (`compte_min`) reste à régler par la mesure de 3.3.

## 3.3 — Mesurer le graphe — **point de décision**

| | |
|---|---|
| **Entre** | le graphe construit |
| **Sort** | un verdict chiffré : exploitable ou non |

Les quatre critères de 5.6.6, appliqués tels quels :

| Ce qu'on veut | Comment on le mesure | Ordre de grandeur du seuil |
|---|---|---|
| Les notions cherchées existent | tirer 100 mots au hasard dans un texte du domaine, compter combien ont un nœud | 90 % |
| Un lien fort est un vrai lien | tirer 100 liens parmi les plus forts, les lire un par un — « guitare → corde » : oui ou non | 80 % de oui |
| Les liens distinguent | prendre 50 nœuds, comparer leurs 20 liens les plus forts à ceux d'un nœud tiré au hasard, compter les liens communs | plus de 5 communs = échec |
| Pas de déchet | prendre les 1 000 nœuds les plus liés, compter les mots outils dedans | plus de 0 après filtrage = échec |

`✅` **C'est la seule étape qui peut tout arrêter.** Si le graphe échoue, les étapes 3.4
à 3.7 ne servent à rien et il faut passer aux sources C ou D de 5.6.3 avant d'aller plus
loin.

`✅` **Elle arrive tôt, et c'est voulu.** Le risque du projet est concentré ici.

## 3.4 — L'entrée

| | |
|---|---|
| **Entre** | une question en texte |
| **Sort** | l'ensemble des nœuds actifs de départ |

**Opération :** appliquer à la question exactement le même traitement qu'au corpus —
segmentation, lemmatisation, filtrage des mots de liaison — puis chercher chaque mot
restant dans la liste des nœuds. Ceux qui existent deviennent actifs.

`⬜` Que faire d'un mot de la question absent du graphe : l'ignorer silencieusement, ou
le signaler ?

## 3.5 — La marche

| | |
|---|---|
| **Entre** | l'ensemble actif de départ |
| **Sort** | un chemin |

### 3.5.1 — Les deux politiques à implémenter

**Famille 1 — heuristique fixe.** Depuis le nœud courant, aller vers le voisin de lien le
plus fort non encore visité. Répéter K fois.

**Famille 2 — recherche guidée.** Une région cible est définie par les autres nœuds de la
question. À chaque pas, aller vers le voisin le plus proche de cette région.

**Comment se calcule « le plus proche » entre deux listes de liens :** on compte les
notions liées que les deux listes ont en commun, pondérées par leurs poids. Deux notions
qui pointent vers les mêmes voisins sont proches. C'est calculable directement sur le
format de stockage, sans conversion.

### 3.5.2 — Les curseurs à exposer

| Curseur | Ce qu'on règle | Actif en V1 |
|---|---|---|
| Nombre de sauts | la longueur du chemin | ✅ |
| Largeur | combien de voisins sont considérés à chaque pas | ✅ |
| Seuil d'activation | à partir de quel poids un voisin entre dans l'ensemble actif | ✅ |
| Critère d'arrêt | quand la marche s'arrête | ✅ |
| Types de liens suivis | — | ❌ un seul type de lien en V1 |

## 3.6 — La sortie

**Opération :** afficher le chemin, avec les étiquettes des nœuds et les poids des liens
empruntés.

```
guitare (1,00) ─▶ corde (0,64) ─▶ vibration (0,41) ─▶ son (0,58)
```

`✅` **Cette ligne est le raisonnement**, pas un résumé de celui-ci.

## 3.7 — L'éditeur

**Opérations :** lire la liste de liens d'un nœud, modifier un poids, enregistrer,
relancer la même question.

### 3.7.1 — La démonstration

1. Poser une question, noter le chemin obtenu.
2. Ouvrir un nœud du chemin, changer un poids.
3. Reposer **exactement la même question**.
4. Le chemin est différent.

`✅` C'est le point 2 de 1.3, et c'est ce qu'aucun LLM ne peut faire : chez eux, la
connaissance est répartie dans les poids et aucune modification ciblée n'est possible
sans réentraînement.

---

# 4. Après la V1

| Version | Ce qui s'ajoute | Débloqué par |
|---|---|---|
| **V2** | les notions composées | le détecteur de groupes (5.6.2) |
| **V2** | les liens typés, donc les chemins avec rôles | **le modèle d'extraction** (5.6.5) — le centre du projet |
| **V3+** | le raisonnement appris | budget d'entraînement |

`✅` **Le modèle d'extraction est à développer juste après la V1, ou pendant.**

---

# 5. Points ouverts du POC

| # | Question | Étape | État |
|---|---|---|---|
| 1 | Le corpus | 3.0 | ✅ Wikipédia pour régler, FineWeb-Edu pour construire |
| 2 | Seuil de fréquence des nœuds | 3.1.2 | ⬜ la courbe est produite à chaque construction, reste à trancher |
| 3 | Lemmatisation | 3.1.2 | ✅ table construite sur le corpus (3.2.4) |
| 3b | Casse | 3.1.2 | ⬜ minuscules par défaut, non comparé |
| 4 | Taille de fenêtre — étroite, large, ou les deux comparées | 3.2.2 | ⬜ |
| 5 | Nombre de liens gardés par notion | 3.2.3 | ⬜ 100 par défaut, non comparé |
| 6 | Mesure d'association | 3.2.3 | ✅ information mutuelle locale (3.2.4) |
| 6b | Comptage minimal d'une paire | 3.2.3 | ⬜ 5 par défaut, à régler par 3.3 |
| 7 | Mot de question absent du graphe | 3.4 | ⬜ |
| 8 | Valeur exacte des quatre seuils de mesure | 3.3 | ⬜ |

---

# 6. Réalisation

## 6.0 — La commande

```bash
.venv/bin/python lancer.py
```

Enchaîne les étapes 3.0 à 3.2 avec les réglages tranchés. Reprend là où elle s'est
arrêtée : un corpus déjà exporté n'est pas re-téléchargé. Efface les ~160 Go de fichiers
temporaires en fin de course, sauf `--garder-travail`.

Les autres scripts servent à l'exploration, pas à la production :
`construire.py` pour faire varier un paramètre, `bench.py` pour mesurer une vitesse,
`exporter.py` pour n'exporter qu'un corpus.

## 6.3 — La lemmatisation ne tient pas à l'échelle : ce que le premier run a montré

Premier graphe construit sur Wikipédia anglais intégral — 1,79 G mots, 292 000 notions,
**20 min 21 s**. Il était **inexploitable**, et le défaut n'était visible qu'à cette
échelle.

### 6.3.1 — Le constat

Trois des cent notions les plus fréquentes étaient corrompues :

| Rang | Notion | Formée de | Problème |
|---|---|---|---|
| 11 | `unit` | united, units, uniting | **« United States » devient « unit state »** |
| 29 | `includ` | including, included | non-mot |
| 94 | `releas` | released, releases, releasing | non-mot |

**Cause :** la garde de 3.2.4 exigeait que la forme candidate apparaisse au moins 3 fois.
Sur 12 M de mots c'est un test utile ; sur **1,79 milliard**, `releas` apparaît 9 fois et
n'importe quelle suite de lettres franchit le seuil. **Un seuil absolu ne transpose pas
d'une échelle à l'autre.**

### 6.3.2 — Le résultat négatif : aucun seuil de fréquence ne suffit

Remplacer le test d'existence par un seuil de fréquence relative ne marche pas, et les
mesures le prouvent :

```
texas      → texa       0,0001   ne doit PAS fusionner
kansas     → kansa      0,0023   ne doit PAS fusionner
united     → unite      0,0054   DOIT fusionner
paris      → pari       0,0086   ne doit PAS fusionner
references → reference  0,0352   DOIT fusionner
```

`united → unite` tombe **entre** `kansas` et `paris`. Les intervalles se chevauchent :
aucune valeur ne les sépare.

### 6.3.3 — Le signal manquant : la casse

Texas, Kansas et Paris sont des **noms propres**, et le corpus le signale par la
majuscule — information détruite à la première ligne du traitement.

`✅` **Décidé : la casse est comptée pendant la passe 1.** Les notions restent en
minuscules, mais la proportion d'occurrences capitalisées est conservée. C'est le point
ouvert « casse » de 3.1.2, tranché : **minuscules pour les notions, mais on garde la
trace de la casse d'origine.**

### 6.3.4 — La casse seule ne suffit pas non plus

| Forme | Part en majuscule | Base | Ratio | Verdict |
|---|---|---|---|---|
| kansas | 100,0 % | kansa | 0,0023 | nom propre |
| london | 100,0 % | londo | — | nom propre |
| united | 98,9 % | unite | 0,0054 | nom propre **ici** |
| **references** | **98,3 %** | reference | 0,0352 | **vrai pluriel** |
| **states** | **86,7 %** | state | 1,08 | **vrai pluriel** |
| links | 0,5 % | link | — | vrai pluriel |

`references` est capitalisé à 98,3 % parce que c'est un **titre de section** dans
Wikipédia, pas parce que c'est un nom propre. La casse seule le classerait à tort.

### 6.3.5 — La règle retenue : deux signaux, quatre garde-fous

`✅` **Un nom propre est écrit en majuscule *et* sa base est quasi inexistante.** Aucun
des deux signaux ne tranche seul ; ensemble ils séparent les huit cas mesurés.

1. **Détection des noms propres** — au-delà de 80 % d'occurrences capitalisées, la base
   doit atteindre 2 % de la fréquence de la forme, sinon on ne lemmatise pas.
2. **Arrêt sur échec** — pour une forme très capitalisée, on ne teste que le candidat
   préféré. Échouer *signifie* « nom propre » ; se rabattre sur le candidat suivant
   ramène exactement l'erreur `united → unit`.
3. **Élision du « e »** — `-ed` et `-ing` font tomber un « e » final en anglais, le
   pluriel `-s` non. La règle produit `unit` dans les deux cas ; le drapeau permet de
   préférer `unite` pour `united` et `unit` pour `units`.
4. **Plancher absolu** — proportionnel à la taille du corpus, un dix-millionième du
   total. Le plancher relatif seul laisse passer n'importe quoi pour une forme source
   rare : `includs` est rare, donc son plancher est presque nul, et `includ`
   (39 occurrences) suffirait.

**Vérifié : 20 cas sur 20**, dont les huit qui avaient mis en échec chacune des versions
précédentes.

### 6.3.6 — Ce qu'il faut en retenir pour la suite

`✅` **Tout seuil absolu doit être exprimé en proportion du corpus, jamais en valeur
fixe.** Les deux défauts de cette section — la garde à 3 occurrences et le plancher
relatif seul — sont le même défaut sous deux formes : un réglage calibré à une échelle,
appliqué à une autre.

## 6.4 — Le corpus « texte brut » ne l'est pas : le balisage de tableau

Trouvé par la mesure de l'étape 3.3, et invisible autrement.

### 6.4.1 — Le constat

Le champ « texte » du jeu **wikimedia/wikipedia conserve le balisage des tableaux**.
L'hypothèse de 3.0.1 — « déjà en texte brut exploitable » — était fausse.

```
|- | bgcolor=|  | align=left| Sibylle Keupen | align=left| Independent (Green) | 39,662 |
```

Dix des 350 notions les plus fréquentes étaient du balisage, formant un amas soudé :

| Notion | Rang | Fréquence | Ses liens les plus forts |
|---|---|---|---|
| `right` | **84** | 1 889 348 | align, bgcolor |
| `center` | **106** | 1 713 587 | align, style, text |
| `align` | **107** | 1 712 897 | center, bgcolor, right |
| `style` | **161** | 1 334 261 | background, align, text |
| `class` | **184** | 1 239 105 | note, vcard, adr |
| `bgcolor` | **344** | 786 381 | align, right |

`right`, `center` et `row` sont de **vrais mots anglais** dont le sens se trouvait noyé
sous leur usage de balisage. Ce n'est donc pas seulement du bruit ajouté : c'est du
contenu réel abîmé.

### 6.4.2 — La correction

`✅` **Nettoyage à l'export**, une fois pour toutes, plutôt qu'à chaque passe.

`✅` **On retire le nom de l'attribut *et* sa valeur.** Ne retirer que le nom laisserait
`left`, `center`, `top` derrière lui — ça déplacerait le problème au lieu de le régler.

Vérifié sur les deux cas qui comptent :

```
The dog turned right and ran to the center of the room.
    -> dog turned right ran center room            les vrais mots survivent

|- | bgcolor=|  | align=left| Sibylle Keupen | align=left| Independent (Green)
    -> sibylle keupen independent green            le balisage disparaît
```

### 6.4.3 — Effet mesuré

`✅` Le nettoyage ne supprime pas les mots, **il les rend à leur sens** :

| Notion | Avant | Après | Ses liens après nettoyage |
|---|---|---|---|
| `bgcolor` | 344ᵉ · 786 k | **absente** | — |
| `colspan` | 1 898ᵉ · 162 k | 238 663ᵉ · **131** | — |
| `align` | 107ᵉ · 1,71 M | 4 635ᵉ · 51 k | — |
| `right` | 84ᵉ · 1,89 M | 174ᵉ · 1,25 M | human, civil, activist, woman, wing |
| `center` | 106ᵉ · 1,71 M | 212ᵉ · 1,13 M | research, art, medical, university |
| `style` | 161ᵉ · 1,33 M | 442ᵉ · 651 k | revival, gothic, design, architectural |
| `class` | 184ᵉ · 1,24 M | 257ᵉ · 989 k | ship, locomotive, school |

Le corpus ne perd que **0,4 % de ses mots** : seules les occurrences de balisage
disparaissent, les emplois réels restent.

### 6.4.4 — L'export était le dernier étage mono-cœur

Le nettoyage a fait tomber l'export de 20 à **6 Mo/s** : la regex s'applique à chaque
caractère de 19,6 Go, sur un seul cœur.

| Correction | Effet |
|---|---|
| Drapeau d'insensibilité à la casse retiré | **×1,8** — vérifié : 0 attribut en majuscule dans le corpus contre 2 100 en minuscules |
| Export réparti sur 16 processus | **6 → 153 Mo/s, soit ×25** |

`✅` Ce n'était pas une optimisation de confort. **FineWeb-Edu fait 250 fois Wikipédia** :
à 6 Mo/s son export aurait pris plusieurs jours. C'était un blocage pour l'étape
suivante, levé au passage.

### 6.4.5 — Un défaut résiduel, hors de portée des règles

Relevé dans l'échantillon de lecture : `leave → right`. La table d'irréguliers mappe
`left → leave`, confondant la **direction** avec le passé du verbe *to leave*.

`⬜` Aucune règle de suffixe ni statistique de fréquence ne peut voir cette différence :
il faudrait un étiqueteur grammatical. Noté, non corrigé.

### 6.4.6 — Ce qu'il faut en retenir

`✅` **Un corpus annoncé « propre » doit être mesuré, pas cru.** Le critère 2 de 3.3 —
celui qui exige une lecture humaine d'un échantillon de liens — est ce qui a révélé le
problème. Aucun des trois critères calculés ne l'a vu : ils passaient tous les trois sur
un graphe pollué par un million et demi d'occurrences de balisage.

## 6.5 — La boucle est fermée : ce que les étapes 3.4 à 3.7 montrent vraiment

`penser.py` — l'entrée, la marche, la sortie, l'éditeur. Les quatre
démonstrations de 1.3 tournent. Leur force n'est pas la même.

### 6.5.1 — Ce qui marche fort

**Démonstration 1 — le graphe est lisible.** `--lire guitar` rend `vocal, bass,
drum, acoustic, electric, keyboard`. Aucun outil d'interprétation.

**Démonstration 2 — on modifie, la sortie change.** C'est la plus forte, et la seule
qu'aucun LLM ne peut faire :

```
[1]  brain ──▶ tumor ──▶ cell ──▶ stem ──▶ leaf
[2]  on met le lien brain ─▶ tumor à zéro   (il valait 23 850)
[3]  brain ──▶ injury ──▶ suffer ──▶ loss ──▶ win
```

Un nombre changé, aucun réentraînement, la sortie est autre. `✅` **La phrase
fondatrice du projet — « une mémoire que l'humain peut consulter *et modifier* » —
est démontrée, pas seulement affirmée.**

**Démonstration 3 — le chemin est le raisonnement.** Ce qui s'affiche *est* le calcul,
pas une reconstruction après coup.

### 6.5.2 — Ce qui marche faiblement, et pourquoi

**Démonstration 4 — les curseurs changent la pensée.** Mécaniquement vrai, mais l'effet
est mince, et le diagnostic compte plus que le constat.

Deux défauts trouvés en exécutant :

1. **Le curseur `largeur` n'avait aucun effet sur une marche en chaîne.** Une chaîne
   prend toujours le lien le plus fort ; les voisins suivants ne sont jamais empruntés.
   `✅` Corrigé en implémentant le **régime de diffusion** de 3.5.4.1 — on active, ça se
   propage, ce qui s'allume est la pensée. Là, `largeur` devient réel.
2. **Même corrigé, l'écart entre profils reste faible.** Avec 100 liens par nœud et
   **une seule sorte de lien**, le voisinage d'une notion est à peu près le même quel
   que soit le parcours.

`⬜` **Le cinquième curseur — « types de liens suivis » — est celui qui ferait la
différence, et il n'a rien à sélectionner.** Suivre les liens d'association donne
l'intuition ; suivre les liens de rôle donnerait le raisonnement structuré. Tant qu'il
n'existe qu'une sorte de lien, « plusieurs formes d'intelligence » reste une variation
de réglage, pas un changement de nature.

**C'est l'argument le plus concret pour le modèle d'extraction (5.6.5) :** il ne sert pas
qu'à enrichir le graphe, il débloque le pilier « intelligence configurable ».

### 6.5.3 — La dérive par polysémie

Les marches divaguent : `brain → tumor → cell → stem → leaf` — « stem cell » puis
`stem` glisse vers la tige d'une plante. `water → polo → player → football`.

`⬜` Cause : les liens non typés n'ont pas de direction sémantique. Rien n'indique que
`stem` dans `stem cell` n'est pas `stem` de plante. Les rôles typés et les notions
composées suppriment les deux exemples ci-dessus d'un coup.

### 6.5.4 — Artefact résiduel de lemmatisation

`backe` apparaît dans les liens de `guitar` — c'est `backed`/`backing` mal réduit, le
défaut d'élision identifié en 6.4.5. Non corrigé, correctif connu : préférer le candidat
le plus fréquent plutôt que la forme en « e ».

## Journal de construction

| Date | Fait |
|---|---|
| 2026-07-19 | Chaîne 3.1 + 3.2 écrite et exécutée de bout en bout. Trois défauts de qualité constatés et corrigés (3.2.4). Premier graphe lisible obtenu. |
| 2026-07-19 | Choix de l'interpréteur et de la parallélisation tranchés sur mesure (6.1, 6.2). |
| 2026-07-19 | **Premier graphe sur Wikipédia anglais intégral** — 1,79 G mots, 292 000 notions, 20 min 21 s, 68 Go de temporaires. Corrompu par la lemmatisation ; défaut analysé et corrigé (6.3). |
| 2026-07-19 | Deuxième graphe — lemmatisation corrigée. La **mesure de l'étape 3.3** révèle le balisage de tableau resté dans le corpus (6.4). |
| 2026-07-19 | **Troisième graphe — corpus nettoyé.** 1,78 G mots · 289 441 notions · 282 168 reliées · degré moyen 31,0 · **14 min 29 s**. Les trois critères calculés de 3.3 passent. **Critère 2 en attente de lecture humaine.** |

## 6.1 — L'interpréteur : CPython, PyPy écarté

Mesuré sur 12,6 M mots, mêmes données, même code :

| Phase | CPython 1 | CPython 8 | **PyPy 1** | **PyPy 8** |
|---|---|---|---|---|
| passe 1 — formes | 8,7 s | 2,0 s | 10,0 s | 3,9 s |
| passe 2 — paires | 21,2 s | 4,4 s | **45,5 s** | 12,3 s |
| PMI + élagage | 2,5 s | 2,6 s | 4,4 s | 4,9 s |
| **TOTAL** | **32,8 s** | **9,4 s** | **60,4 s** | **21,8 s** |

`✅` **PyPy est 1,8× plus lent en mono-processus, 2,3× en parallèle.** Écarté sur mesure.

**Le mécanisme :** PyPy accélère les boucles Python interprétées. Cette chaîne n'en a
presque pas — ses points chauds sont déjà en C. La passe 2 est saturée de numpy, or sous
PyPy numpy passe par `cpyext`, la couche de compatibilité avec les extensions C, qui
coûte à chaque appel : ~6 appels par document, sur 100 000 documents. Même la passe 1 est
plus lente, parce que `re.findall` et `Counter.update` sont écrits en C dans CPython.

C'est le cas défavorable type : **on ne gagne rien là où PyPy est bon, et on paie plein
tarif là où il est mauvais.**

## 6.2 — La parallélisation : 16 processus

`✅` **Point optimal mesuré : 16 processus.** 24 donne le même temps, au-delà ça se
dégrade. Résultat final : **32,8 s → 5,8 s, soit 5,7×.**

| Phase, à 16 processus | Temps | Débit |
|---|---|---|
| passe 1 — formes | 1,2 s | 10,1 M mots/s |
| lemmatisation (séquentielle) | 0,4 s | — |
| passe 2 — paires | 2,3 s | 5,5 M mots/s |
| PMI + élagage | 1,9 s | — |
| **TOTAL** | **5,8 s** | **2,16 M mots/s** |

**Trois défauts corrigés en chemin, tous invisibles sans la mesure :**

1. **Le vocabulaire était sérialisé une fois par lot** au lieu d'une fois par processus.
   C'était le goulot principal : le temps total *augmentait* quand on ajoutait des cœurs.
   Corrigé par un initialiseur de processus. **Gain : 9,0 s → 5,8 s.**
2. **Le lecteur de corpus découpait par « une ligne sur n »**, ce qui oblige chaque lot à
   lire le fichier entier pour en jeter la quasi-totalité. Corrigé par un découpage en
   plages d'octets.
3. **L'agrégation des tranches restait séquentielle.** Les 256 tranches sont
   indépendantes par construction — une paire donnée ne peut être que dans une seule.
   Parallélisée sans aucune synchronisation.

**Une hypothèse écartée :** réduire le nombre de tranches de 256 à 64 ne change rien. La
contention n'était pas sur le nombre de fichiers.
