# PLAN — les données, et l'intellect qui interroge takalaya

> Ouvert le 24 octobre 2026, à la suite de la discussion « Architecture du projet LLM » (`docs/Architecture du projet LLM.pdf`).
> Ce document choisit les jeux de données et fixe comment comparer les façons de brancher un modèle de langage sur takalaya.
> Il complète `SPEC-ARCHITECTURE.md` §3 (l'intellect), §5.6.8 (le corpus) et §5.10 (la frontière).

`✅` décidé · `🔸` proposé · `⬜` ouvert. Tout ce document est **proposé** tant que l'utilisateur ne l'a pas validé point par
point.

---

# 1. Ce qu'on garde de la discussion, et ce qu'on écarte

## 1.1 — Gardé

- `🔸` **Deux flux de données séparés.**
  - **Remplir takalaya** est une ingestion déterministe : on lit un corpus, on en extrait des composés, on compte. Aucun
    entraînement.
  - **Entraîner l'intellect** (le « pseudo-LLM ») est un autre problème, avec d'autres données.

  Un même jeu peut servir aux deux, mais pas pour la même raison.
- `🔸` **Le savoir factuel vit dans takalaya, pas dans les poids.** L'intellect apprend la langue, et à interroger la base. Cette
  propriété ne se suppose pas, elle se mesure : c'est le test d'éditabilité (§4.3).
- `🔸` **Un jeu d'entraînement généré depuis takalaya.** On prend un composé connu, on masque une partie, et on obtient une
  question à réponse vérifiable. Exemple : à partir de `build{agent: army, patient: dam}`, la question « qui construit le
  barrage ? » a pour réponse army, et pour chemin `fill`.
- `🔸` **Mesurer l'apport de la base** : on pose la même question avec et sans les faits de takalaya, et on compare.

## 1.2 — Écarté

- **Les calques imbriqués comme unité de portée d'un programme.** Un calque est une pile de différences qu'on jette ou qu'on
  consolide (`takalaya` étape 8). Une portée de programme se représente déjà par des composés hash-consés :
  `variable{nom: b, portée: fonction{nom: calcul, fichier: script.py}}`. On n'ajoute rien à takalaya pour le code.
- **« Takalaya ingère les poids du LLM »** : un graphe de comptes entiers n'est pas dérivable. Un gradient ne le traverse pas.
- **Les chiffres de la discussion qui ne s'appuient sur rien** : « 99 % du savoir dans la base », « un 1B surclasse un 14B ».
  On les remplace par des mesures (§4).

---

# 2. Les quatre façons de brancher l'intellect sur takalaya

## 2.1 — Les deux questions que chaque façon tranche

Brancher un modèle de langage sur takalaya pose deux questions indépendantes :

- **A — comment le modèle demande.** Il écrit une requête lisible, ou un vecteur interne est traduit en notions.
- **B — comment les faits reviennent.** En texte (des triplets), en vecteurs calculés par un réseau de graphe, en un vecteur
  symbolique unique, ou directement dans les couches d'attention.

Les quatre concepts de la discussion sont quatre combinaisons de ces deux choix.

| Concept | A — la demande | B — le retour | Cohérent avec takalaya ? |
|---|---|---|---|
| **C2 — requêtes symboliques** | le modèle écrit `step`/`fill` en clair | triplets en texte | **oui** : utilise les primitives de l'étape 5 telles quelles, et chaque requête est lisible |
| **C1 — réseau de graphe (GNN)** | comme C2 | le sous-graphe est encodé par un petit réseau de graphe en quelques vecteurs | **oui**, comme variante du retour de C2 ; la demande reste lisible |
| **C3 — vecteurs symboliques (VSA)** | comme C2 | le sous-graphe est replié en un vecteur par des opérations fixes (liaison rôle ⊗ valeur, superposition) | **en partie** : comme encodage du retour, oui ; comme stockage, non, car un vecteur de dimension d ne superpose qu'un nombre de faits proportionnel à d |
| **C4 — attention branchée** | un vecteur interne est traduit en notions | les faits entrent dans l'attention à chaque couche | **le moins** : architecture sur mesure, entraînement instable, et la demande n'est plus lisible |

## 2.2 — Peut-on toutes les tester ? Oui, sur un même banc

Les quatre partagent tout sauf A et B. Un seul banc d'essai les compare :

- **les mêmes questions** (§3.3), **la même base** takalaya, **le même modèle de départ** ;
- on ne change que le module de demande et le module de retour ;
- on mesure les critères du §4.

L'ordre, du moins cher au plus cher :

1. **C2** d'abord. Il ne demande aucune architecture nouvelle : le modèle apprend à écrire des requêtes et à lire des triplets.
   Il sert de référence pour tous les autres.
2. **C3**, ensuite, comme second encodage du retour. Il est peu coûteux, puisque l'encodage est un calcul fixe, sans
   entraînement.
3. **C1**, comme troisième encodage du retour. Il faut entraîner un petit réseau de graphe.
4. **C4**, seulement si C1 ou C3 battent C2 nettement sur la justesse sans perdre l'éditabilité.

---

# 3. Les jeux de données

Critères, repris de `SPEC-ARCHITECTURE.md` §5.6.8 : anglais d'abord, licence ouverte, format texte exploitable sans traitement
au cas par cas. Les licences marquées *à vérifier* sont celles que je n'ai pas pu confirmer sur la page officielle.

## 3.1 — Pour remplir takalaya (ingestion)

| Jeu | Taille | Licence | Rôle | Quand |
|---|---|---|---|---|
| **Wikipédia anglais simplifié** (`wikimedia/wikipedia`, `20231101.simple`) | ~250 000 articles | CC BY-SA | rodage de la chaîne d'ingestion ; déjà utilisé par le POC | tout de suite |
| **Wikipédia anglais** (`wikimedia/wikipedia`, `20231101.en`) | ~6,4 M articles | CC BY-SA | **le corpus principal** : il porte les faits interrogés par les jeux de questions du §3.3, qui sont tous construits sur Wikipédia | après le rodage |
| **Wikidata, triplets « truthy »** | ~8 milliards de triplets, ~39 Go (novembre 2025) | CC0, *à vérifier* | **une vérité de référence** pour mesurer ce que l'extracteur capte ; un sous-ensemble (les entités présentes dans Wikipédia) peut aussi semer les natures (`is_a`) | pour l'évaluation |
| **WordNet** | ~117 000 entrées | licence WordNet (permissive) | les catégories des mots (hyperonymes → natures) | avec Wikipédia |
| **ConceptNet 5** | ~34 M assertions | CC BY-SA 4.0, *à vérifier* | le sens commun que Wikipédia n'écrit pas (« un couteau sert à couper ») | après |
| **FineWeb-Edu** (`sample-10BT`) | 10 milliards de tokens | ODC-BY | passage à l'échelle ; déjà prévu par le POC | plus tard |
| **Wikipédia français** | ~2,6 M articles | CC BY-SA | la deuxième langue (`takalaya` étape 7) | étape 7 |
| **Python-Edu** (partie code du SmolLM-Corpus) | ~4 milliards de tokens | ODC-BY ; le code est à récupérer depuis Software Heritage | le premier langage de programmation, pour le lecteur de code | plus tard |

## 3.2 — Pour entraîner et mesurer l'extracteur (texte → composés)

L'extracteur est la partie de Cortex qui transforme une phrase en composés. Il faut des phrases annotées pour le mesurer.

| Jeu | Taille | Licence | Ce qu'il annote |
|---|---|---|---|
| **Universal Dependencies, English EWT** | ~16 000 phrases | CC BY-SA 4.0 | la syntaxe : qui dépend de qui |
| **QA-SRL Bank 2.0** | ~250 000 paires question-réponse sur ~64 000 phrases | *à vérifier* | les rôles, exprimés en questions (« qui construit ? » → army) : la forme la plus proche de nos composés en accès libre |
| **Le catalogue de takalaya** (`SPECS-GLOBALES.md` §6), annoté à la main | ~200 phrases à écrire | le nôtre | les cas difficiles : négation, enchâssement, quantification |

Écartés : **PropBank / OntoNotes** et **AMR**, les références du domaine, sont distribués sous licence payante par le LDC.

## 3.3 — Pour entraîner l'intellect

L'intellect doit apprendre trois choses, et chacune a sa source.

| Ce qu'il apprend | Jeu | Taille | Licence | Pourquoi ce jeu |
|---|---|---|---|---|
| **la langue** (préentraînement) | **FineWeb-Edu** dédupliqué (dans le SmolLM-Corpus) | ~220 milliards de tokens disponibles ; on en prend 10 à 20 | ODC-BY | texte éducatif filtré ; il a servi aux petits modèles SmolLM |
| | **Cosmopedia v2** | ~28 milliards de tokens | ODC-BY | manuels synthétiques : beaucoup d'explications par token |
| | **TinyStories** | ~500 M tokens | *à vérifier* | les essais à 30 M paramètres, pour vérifier la chaîne en quelques heures |
| **à interroger la base** | **le jeu généré depuis takalaya** (§1.1) | autant qu'on veut | le nôtre | le seul jeu qui parle le langage de requête de takalaya |
| | **2WikiMultihopQA** | ~192 000 questions | Apache-2.0 | ses preuves sont des **triplets** sur Wikipédia : chaque question donne directement le chemin attendu dans takalaya |
| | **HotpotQA** | ~112 000 questions | CC BY-SA 4.0 | deux à trois paragraphes à croiser par question |
| | **MuSiQue** | ~25 000 répondables, ~50 000 en tout | CC BY 4.0 | questions composées pas à pas, plus des questions sans réponse : le modèle doit aussi apprendre à dire « la base ne le sait pas » |
| **à converser** | **FLAN** (collection d'instructions) | des millions d'exemples | Apache-2.0, *à vérifier* | instructions variées, sous une licence ouverte |

Écartés : les jeux d'instructions générés avec les modèles d'OpenAI (OpenOrca, Alpaca), dont les conditions d'usage limitent
l'entraînement de modèles concurrents.

---

# 4. Ce qu'on mesure

## 4.1 — La couverture de la base (avant tout modèle)

C'est la première mesure, et elle ne demande aucun modèle de langage. Pour chaque question de 2WikiMultihopQA, on prend ses
triplets de preuve, par exemple `(Inception, director, Christopher Nolan)`, et on vérifie que le chemin existe dans takalaya
après l'ingestion de Wikipédia.

- **Ce qu'on obtient** : le pourcentage de faits utiles que l'extracteur a captés.
- **Pourquoi d'abord** : si takalaya ne contient que 40 % des chemins, aucun intellect ne dépassera 40 % de bonnes réponses en
  s'appuyant sur elle. Cette mesure dit où porter l'effort : sur l'extracteur ou sur l'intellect.
- `⬜` **Seuil** : à fixer après la première mesure.

## 4.2 — La justesse des réponses

Sur les jeux de développement du §3.3, la part de réponses exactes (*exact match*), pour chaque concept du §2.

## 4.3 — L'éditabilité : la thèse du projet

On choisit 100 faits utilisés par des questions auxquelles le système répond juste. On modifie chacun à la main dans takalaya,
par exemple le réalisateur d'*Inception* devient « X », et on repose les questions.

- **Réussi** si la réponse suit la modification dans au moins 95 cas sur 100.
- En dessous, le modèle répond depuis ses poids : il a appris le fait au lieu d'apprendre à le chercher.

## 4.4 — Le coût

Pour chaque concept : temps de réponse, VRAM occupée, nombre d'appels à takalaya par question.

---

# 5. Le matériel, et la taille de l'intellect

La machine : 2 × Xeon Gold 6138 (40 cœurs), 64 Go de RAM, RTX 5070 Ti (16 Go de VRAM).

Les estimations ci-dessous supposent environ 20 tokens d'entraînement par paramètre, un coût de 6 × paramètres × tokens
opérations, et un débit effectif de l'ordre de 60 TFLOPS. Ce débit est une hypothèse, à mesurer sur la carte.

| Taille | Tokens | Durée estimée du préentraînement | Mémoire d'entraînement | Usage |
|---|---|---|---|---|
| 30 M | 0,6 milliard | moins d'une heure | < 1 Go | vérifier la chaîne |
| 125 M | 2,5 milliards | quelques heures | ~2 Go + activations | comparer les concepts du §2 |
| 500 M | 10 milliards | ~6 jours | ~8 Go + activations | le candidat |
| 1 milliard | 20 milliards | ~3 semaines | ~16 Go + activations : ne tient pas sans déport vers la RAM | seulement si 500 M ne suffit pas |

`🔸` **Les concepts se comparent à 125 M**, où un essai complet tient en une journée. On ne monte en taille que le concept
retenu.

---

# 6. L'ordre des travaux

1. **takalaya étapes 4 et 5** (en cours) : la portée et les primitives `step` et `fill`. Les questions ne peuvent pas s'écrire
   sans elles.
2. **Avancer le pont Python** (étape 10, pas 3) juste après l'étape 5, pour que le POC de Cortex puisse écrire dans takalaya.
   `⬜` À valider : c'est une modification de l'ordre de la roadmap de takalaya.
3. **Ingérer Wikipédia simplifié dans takalaya**, puis Wikipédia anglais.
4. **Mesurer la couverture** (§4.1) avec 2WikiMultihopQA. Pas de modèle de langage à cette étape.
5. **Écrire le générateur de questions** depuis takalaya (§1.1).
6. **Préentraîner un 30 M**, puis un 125 M, sur FineWeb-Edu.
7. **Banc d'essai** : C2, puis C3, puis C1 (§2.2), mesurés selon le §4.
8. **Monter le concept retenu à 500 M**, et passer le test d'éditabilité.
