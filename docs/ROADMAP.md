# Feuille de route — de l'existant au prototype utilisable

> Repères pour avancer. Chaque jalon dit : **ce qu'il contient**, **ce qui devient
> testable**, **ce qui reste à concevoir**.
> Le découpage en sous-problèmes vient après, jalon par jalon.

**La cible**

> Tu poses une question en langage naturel, le système répond en langage naturel, et
> tu peux **ouvrir sa mémoire, corriger un fait, voir la réponse changer.**

---

# V0 — où on en est

| | |
|---|---|
| **Contenu** | Graphe de 289 441 notions d'un seul mot · liens d'association pondérés, non typés · marcheur (diffusion + chaîne, 4 curseurs) · éditeur |
| **Testable** | Les 4 démonstrations de 1.3 tournent. 3/3 critères calculés de l'étape 3.3 passent, ~87/100 à la lecture humaine |
| **Utilisable par** | personne. La sortie est une chaîne de mots |

**Ce que V0 prouve déjà, et ce n'est pas rien :** on modifie un nombre, la sortie change,
sans réentraînement. Aucun LLM ne peut le faire.

**Ce qui bloque l'usage :** trois manques, dans cet ordre de dépendance.

---

# V1 — le graphe devient structurellement complet

Deux jalons. Le premier est bon marché et corrige des défauts visibles ; le second est le
gros morceau du projet.

## V1.a — Les notions composées

| | |
|---|---|
| **Contenu** | `machine learning`, `water polo`, `united states` deviennent **un** nœud au lieu de deux ou trois |
| **Pourquoi maintenant** | C'est le moins cher, et ça corrige des défauts qu'on voit à l'œil : `water` dérive vers `polo` parce que « water polo » n'existe pas comme notion |
| **Testable** | — combien de notions composées apparaissent, et combien sont réelles à la lecture<br>— `water` ne dérive plus vers le sport<br>— on rejoue la mesure de 3.3 et on compare |
| **À concevoir** | La règle de détection. Deux signaux à combiner (5.6.2) : **récurrence** (statistique, déjà calculable — c'est ta règle de 2.3.3) et **grammaticalité** (groupe nominal). Seuil à fixer |
| **Ordre de grandeur** | quelques heures de conception, reconstruction de 15 min |

## V1.b — Les liens typés

| | |
|---|---|
| **Contenu** | Au lieu de `chat ─0,8─ manger`, obtenir `manger --agent--▶ chat` avec des rôles (agent, patient, instrument, lieu) |
| **Pourquoi c'est le cœur** | C'est **le centre du projet** (5.6.5), et ça débloque le cinquième curseur : suivre les associations donne l'intuition, suivre les rôles donne le raisonnement structuré. Sans lui, « plusieurs formes d'intelligence » reste une variation de réglage |
| **Testable** | — des triplets existent et sont justes à la lecture<br>— la marche dirigée peut répondre à « qui a fait quoi »<br>— les profils de curseurs produisent enfin des pensées de **nature** différente, pas juste de longueur |
| **À concevoir** | **Beaucoup.** Voir la liste ci-dessous |
| **Ordre de grandeur** | le poste le plus lourd de toute la feuille de route |

### Ce qui reste à concevoir pour V1.b

| # | Question | Pourquoi elle bloque |
|---|---|---|
| 1 | **Quelle source d'extraction** — LLM, extraction ouverte classique, graphe existant, ou dérivation depuis les co-occurrences | décide du coût en heures de GPU et de la qualité |
| 2 | **La contrainte d'origine unique** (2.4.3) : association et rôles doivent venir d'une même source, ou l'une dériver de l'autre | interdit de plaquer un graphe tout fait à côté du nôtre |
| 3 | **Le vocabulaire de rôles** — jeu restreint retenu (2.4.5), mais lequel exactement | décide de ce que l'extracteur doit produire |
| 4 | **Le budget** — 6,4 M articles sur une seule RTX 5070 Ti | peut rendre l'extraction par LLM irréaliste |

*(Recherche en cours pour éclairer 1 et 4.)*

---

# V2 — le système parle

C'est le jalon qui rend le prototype **utilisable**.
→ Cahier des charges : `JALON-V2-DECODEUR-VERBAL.md`

`✅` **Décidé : décodeur verbal. La voie hybride avec un LLM local est écartée.**

**La raison :** dans la voie hybride, la fluidité vient du modèle de langue, donc c'est
lui qui pense la formulation. Un LLM en sortie réintroduit exactement la boîte noire que
le projet cherche à démonter. La chaîne doit rester auditable de bout en bout.

**Ce que ça coûte :** rien n'existe à la granularité notion — SONAR, l'espace inversible
de Meta, est au niveau phrase.

**Ce qui rend l'objectif atteignable malgré tout :** le décodage doit rendre ce que la
construction du graphe a délibérément jeté — la flexion, les mots outils, l'ordre des
mots. Il existe une famille d'approches conçue exactement pour ça, **sans réseau de
neurones et sans entraînement** : la réalisation de surface par grammaire, qui part
d'une structure (sujet, verbe, objet, compléments) et produit une phrase. Or un chemin
typé **est** cette structure. À vérifier au moment du « comment ».

---

# V3 et au-delà — reporté, pour mémoire

| Jalon | Débloqué par |
|---|---|
| Mémoire courte (index de notions, poids, éviction, archive, rembobinage) | l'existence d'un raisonneur qui la sollicite |
| Raisonnement appris (familles 3, 4, 5) | un budget d'entraînement |
| Auto-modification de la mémoire et de l'intellect | la méthode par cas d'usage, déjà retenue |
| Indépendance à la langue | les nœuds partagés entre langues |

---

# L'ordre, et pourquoi

```
V0 ────▶ V1.a ────▶ V1.b ────▶ V2 ────▶ prototype utilisable
         notions     liens      décodeur
         composées   typés      verbal
         (bon        (le cœur   (rend la chose
          marché)     du projet) manipulable)
```

**Pourquoi V1.a avant V1.b :** bon marché, corrige des défauts visibles, et l'extracteur
de V1.b travaillera sur des notions déjà bien découpées plutôt que sur des mots isolés.

**Pourquoi V1.b avant V2 :** sans rôles, le décodeur recevrait une liste de mots et
n'aurait rien à mettre en phrase. Il lui faut une structure — qui fait quoi à quoi. La
faisabilité de V2 dépend donc directement de V1.b, pas seulement sa qualité.

---

# Ce qui reste entre l'extracteur et le POC

Deux composants sortent presque gratuitement de l'extracteur. C'est le résultat le plus
utile de ce cadrage.

## La couche de lecture est l'extracteur, appliqué à une phrase

Elle doit transformer **une question** en chemin de vecteurs ; l'extracteur transforme
**du texte de corpus** en notions et rôles. **C'est la même opération**, seule la
destination change.

```
« The cat ate the mouse »   →  (cat, agent, eat) (mouse, patient, eat)  →  compté dans le graphe
« Who ate the mouse ? »     →  (?, agent, eat)   (mouse, patient, eat)  →  passé au raisonneur
```

## Le décodeur verbal est la table des rôles, lue à l'envers

L'extracteur fait `texte → (notion, rôle, notion)`. Le décodeur fait l'inverse, avec la
**même table** : `agent` + verbe actif → position sujet.

Et les trois choses que le décodeur doit restituer — flexion, mots outils, ordre — sont
exactement les trois que l'extracteur consomme. D'où l'exigence de zéro perte
d'information (3bis du jalon extracteur) : sans elle, le décodeur n'aurait rien à
restituer.

## Le reste

| | Coût |
|---|---|
| Raisonneur sur liens typés — étendre le marcheur existant | modeste, le squelette tourne |
| Décodeur verbal — table inversée + règles de production | à concevoir, **sans entraînement** |
| Mémoire courte | `✅` **hors POC** — voir ci-dessous |
| Raisonnement appris (familles 3, 4, 5) | hors POC, demande un budget d'entraînement |

## Rien à entraîner, rien à construire côté transformer

| Composant | Transformer ? |
|---|---|
| Extracteur | on en **utilise** un — l'analyseur grammatical, entraîné par d'autres. On ne l'entraîne pas |
| Couche de lecture | le même |
| Raisonneur familles 1-2 | non — parcours de graphe |
| Décodeur par grammaire | non |
| Raisonneur familles 3-5 | oui, **et c'est ce qui est reporté** |

---

# Décisions prises sur la suite

| # | Décision | Statut |
|---|---|---|
| 1 | **Zéro perte d'information de la phrase vers le chemin** — conçu pour ça dès le départ | `✅` tranché, voir 3bis du jalon extracteur |
| 2 | Classe de questions traitées par le POC | `⬜` on part du plus simple, on juge au test |
| 3 | Une phrase par chemin ou par réponse | `⏸` reporté — dépendra du modèle de raisonnement |
| 4 | **Mémoire courte** | `⏸` **hors POC.** On en parle une fois le POC complet **et** les cinq modèles de raisonnement réalisés avec leurs combinaisons |

---

# Les cahiers des charges

| Jalon | Fichier | État |
|---|---|---|
| V1.a | `JALON-V1A-NOTIONS-COMPOSEES.md` | le « quoi » est écrit, le « comment » reste à faire |
| V1.b | `JALON-V1B-LIENS-TYPES.md` | idem |
| V2 | `JALON-V2-DECODEUR-VERBAL.md` | idem |
