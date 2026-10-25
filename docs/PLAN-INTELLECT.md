# PLAN — les données, et l'intellect qui interroge takalaya

> Ouvert le 24 octobre 2026, à la suite de la discussion « Architecture du projet LLM » (`docs/Architecture du projet LLM.pdf`).
> Ce document choisit les jeux de données et fixe comment comparer les façons de brancher un modèle de langage sur takalaya.
> Il complète `SPEC-ARCHITECTURE.md` §3 (l'intellect), §5.6.8 (le corpus) et §5.10 (la frontière).

`✅` décidé · `🔸` proposé · `⬜` ouvert.

**Validé en bloc par l'utilisateur le 24 octobre 2026** (« ok tout me va ») : la répartition du §7.1, le plan en phases du
§7.2, les jeux de données des §3.1 à §3.4, le pont Python avancé (takalaya D59). Restent ouverts : le choix entre les façons
de brancher l'intellect (§2), tranché par le banc d'essai (phase 7) ; les licences marquées *à vérifier* (phase 0).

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

## 2.3 — Une troisième façon de demander : les ancres (idée de l'utilisateur, 24 octobre 2026)

`🔸` La question A (comment le modèle demande) a une troisième réponse, proposée par l'utilisateur :

1. le modèle extrait de la question ses **ancres**, c'est-à-dire les notions clés, résolues en ids ;
2. takalaya construit le **sous-graphe qui relie ces ancres** : les chemins courts entre elles, élagués par les curseurs de
   l'étape 5 (largeur, seuil) ;
3. un **raisonneur de graphe** classe ces chemins et en tire la réponse. Ce raisonneur peut être les primitives de takalaya
   seules (score harmonique, `trace`) ou un petit réseau de graphe (C1) ;
4. le modèle met le résultat en phrase.

Exemple : « pourquoi le lynx chasse-t-il le lièvre ? » donne les ancres lynx, lièvre, chasser. takalaya rend les chemins qui les
relient, par exemple `lynx ≈ cat →agent→ hunt ←patient← hare`, avec leur score, et le meilleur chemin est la réponse et sa
justification.

**Ce que ça apporte** : le raisonnement se fait dans le graphe, sur un objet lisible ; le modèle n'a pas à apprendre une syntaxe
de requête. **Ce que ça ne couvre pas** : une question qui demande une opération, comme une comparaison (« le lynx est-il plus
lourd que le chat ? »), un comptage ou une négation, n'est pas un chemin entre ancres. Il faut alors une requête (C2). **Le risque** :
à deux sauts, le sous-graphe de trois ancres peut compter des dizaines de milliers de nœuds ; l'élagage est indispensable.

Le banc du §2.2 devient une grille de 2 × 3 : la demande (requêtes ou ancres) croisée avec le retour (texte, réseau de graphe,
vecteurs symboliques). Les ancres se testent juste après C2.

## 2.4 — Le monde A : un modèle qui pilote takalaya, pas un modèle de langue (proposé et **validé par l'utilisateur le 25 octobre 2026**)

`✅` **La demande de l'utilisateur** : le minimum d'entraînement, le modèle le plus petit possible, pas un LLM standard ; la base est
remplie d'abord, puis le modèle apprend à la conduire. Deux mondes : *A*, le modèle ne lit pas de texte libre et ne génère pas de
texte libre, il **choisit des actions** sur takalaya ; *B*, un modèle de langue qui a lu des milliards de mots (§5), instrumenté par
des requêtes en texte (§2.1). L'utilisateur privilégie A ; B n'est retenu, s'il le faut, que sous la forme d'un petit modèle ouvert
déjà entraîné (SmolLM2-360M, Qwen2.5-0.5B) réglé pour mettre en phrase, jamais pour savoir.

**L'architecture A, en cinq pièces.**

1. **Les plongements de notions, calculés depuis takalaya.** Un vecteur de 128 nombres par notion, obtenu par décomposition en valeurs
   singulières tronquée de la matrice des PMI (ce que `closests` lit) : 1,4 M de notions, 9 M de liens, quelques minutes sur la carte.
   Le vecteur est une fonction de la base : on change un fait, on recalcule, il suit. Un composé a le vecteur de sa tête et de ses
   parties par rôle. Fichier : `poc/intellect/plongements.py`.
2. **Le lecteur déterministe, à k lectures.** spaCy + l'extracteur (celui du corpus) rendent les k meilleures lectures d'une question
   en composés à trou (`direct{agent: ?, patient: polish russian war}`), emboîtement compris (`mother{of: director{of: film}}`). Ce
   sont des candidats ; la politique choisit. C'est `sans_modele.py` généralisé.
3. **La politique : un petit transformeur à pointeur.** État : la question en vecteurs, la frontière courante (≤ 50 composés ou notions,
   vecteur + compte), l'historique. Actions, ensemble fermé : `matching` avec tel trou, `follow` tel rôle, `closest`, `compare`, `fill`,
   `step` (les ancres du §2.3), **répondre** en désignant un élément de la frontière (un réseau à pointeur ne génère rien, il choisit).
   4 à 6 couches, dimension 256, ~10 M de paramètres. Fichier : `poc/intellect/politique.py`.
4. **L'entraînement sans corpus de langue.** Imitation d'abord : les traces du répondeur par règles sur les questions générées
   (`poc/intellect/traces.py`, des centaines de milliers d'exemples) ; renforcement ensuite : récompense 1 / 0 depuis takalaya (la
   réponse d'une question générée est connue par construction ; 2Wiki pour les compositions), petit coût par action. Heures, pas jours.
   Fichier : `poc/intellect/entrainer_politique.py`.
5. **La sortie — l'« interface générative » (nom décidé par l'utilisateur le 25 octobre 2026 : ce que les documents appelaient « le
   petit modèle de langue » ou « le LLM » s'appelle désormais l'interface générative ; ce n'est pas un modèle qui sait, c'est la couche
   qui met en phrase ce que takalaya et la politique ont trouvé) — non générative d'abord** : la notion ou le composé rendu par `render` et des gabarits par rôle (`generer.py` à l'envers),
   la justification est le chemin. Plus tard, au choix : un décodeur minuscule entraîné sur nos seuls chemins → phrases, ou un petit
   modèle ouvert en peau de langue (LoRA), soumis au test d'éditabilité (§4.3).

**Rappel de la thèse, posé par l'utilisateur le 25 octobre 2026 au soir, après la deuxième campagne (§7.4)** : c'est le cortex
(l'interface générative, la partie apprise) qui doit **apprendre à parcourir takalaya**, pas takalaya qui doit donner la réponse par un
programme écrit à la main. Le répondeur composé (`compose.py`) et le répondeur à un événement (`sans_modele.py`) sont des programmes
où le chemin est écrit par nous (« director puis mother ») : ils servent à deux choses seulement — mesurer que les faits sont dans la
base (couverture) et donner le plafond d'un parcours parfait sur ce que la base contient (25,3 % sur 2Wiki) — et ne démontrent rien de
la thèse. La politique à pointeur actuelle choisit parmi des candidats que la règle est allée chercher : la règle marche, la
politique montre du doigt. **Décidé** : la pièce 3 se code maintenant comme un **marcheur appris** — état = la question en vecteurs
+ le nœud courant ; actions = les sorties que takalaya offre depuis ce nœud (chaque lien de profil par rôle, chaque événement où le
nœud est partie et ses autres parties) + « répondre ici » ; apprentissage sans règle : le plus court chemin dans la base entre
l'entité de la question et la réponse connue (recherche en largeur sur takalaya) sert de démonstration, puis renforcement avec la
récompense 1/0 ; mesure : réponses exactes sur 2Wiki contre les 25,3 % du programme à la main (la borne à atteindre, puis à
dépasser), et le test d'éditabilité. Reste déterministe : la reconnaissance des entités de départ dans la question, les plongements.
Fichiers : `poc/intellect/marcheur.py`, `entrainer_marcheur.py`.

**Ce que ça unifie** : les ancres (§2.3) et les requêtes (C2) sont deux actions de la même politique ; le « raisonneur de graphe » du
§2.3 est le réseau à pointeur ; C1 devient l'encodage de la frontière. **Ce qui est à nous** : une base de comptes modifiables dont
dépendent les faits, les plongements et la récompense — changer un fait change tout, sans réentraînement.

**Ce que ça ne change pas** : la couverture (§4.1). Une politique parfaite sur 5 % des faits répond à 5 % des questions ; l'extracteur
avance en parallèle (cœurs), la politique sur la carte. **Limite assumée** : des questions bien formées sur ce que la base contient, pas
une conversation libre.

**Fini quand** : (1) les 10 voisins vectoriels de « water » recoupent `closests(water)` ; (2) 100 000 traces, taux de réussite connu ;
(3) la politique dépasse le répondeur par règles sur des questions générées tenues à l'écart, et fait mieux que 0 sur 2Wiki là où la
couverture le permet ; (4) le test d'éditabilité sur 100 faits.

# 3. Les jeux de données

Critères, repris de `SPEC-ARCHITECTURE.md` §5.6.8 : anglais d'abord, licence ouverte, format texte exploitable sans traitement
au cas par cas. **Licences vérifiées sur les pages officielles le 25 octobre 2026** (phase 0) : ✅ confirmée ; ⚠️ pas de licence explicite
pour les données (seul le dépôt de code en a une), à traiter avec prudence : usage interne pour mesurer, pas de redistribution sans
accord des auteurs. Détail des vérifications : §3.5.

## 3.1 — Pour remplir takalaya (ingestion)

| Jeu | Taille | Licence | Rôle | Quand |
|---|---|---|---|---|
| **Wikipédia anglais simplifié** (`wikimedia/wikipedia`, `20231101.simple`) | 241 787 articles, 157 Mo (téléchargé le 25 octobre 2026) | CC BY-SA 3.0 et GFDL ✅ | rodage de la chaîne d'ingestion ; déjà utilisé par le POC | tout de suite |
| **Wikipédia anglais** (`wikimedia/wikipedia`, `20231101.en`) | ~6,4 M articles, 41 fichiers, 11,6 Go | CC BY-SA 3.0 et GFDL ✅ | **le corpus principal** : il porte les faits interrogés par les jeux de questions du §3.3, qui sont tous construits sur Wikipédia | après le rodage |
| **Wikidata, triplets « truthy »** | ~8 milliards de triplets, 43,6 Go compressés (`latest-truthy.nt.bz2`, octobre 2026) | CC0 1.0 ✅ (domaine public : aucune condition) | **une vérité de référence** pour mesurer ce que l'extracteur capte ; un sous-ensemble (les entités présentes dans Wikipédia) peut aussi semer les natures (`is_a`) | pour l'évaluation |
| **WordNet** | ~117 000 entrées | licence WordNet (permissive) | les catégories des mots (hyperonymes → natures) | avec Wikipédia |
| **ConceptNet 5** | ~34 M assertions | CC BY-SA 4.0 ✅ (attribution obligatoire, partage à l'identique ; chaque arête porte la licence de sa source : CC BY 4.0 ou CC BY-SA pour celles tirées de Wiktionary et Wikipédia) | le sens commun que Wikipédia n'écrit pas (« un couteau sert à couper ») | après |
| **FineWeb-Edu** (`sample-10BT`) | 10 milliards de tokens | ODC-BY | passage à l'échelle ; déjà prévu par le POC | plus tard |
| **Wikipédia français** | ~2,6 M articles | CC BY-SA | la deuxième langue (`takalaya` étape 7) | étape 7 |
| **Python-Edu** (partie code du SmolLM-Corpus) | ~4 milliards de tokens | ODC-BY ; le code est à récupérer depuis Software Heritage | le premier langage de programmation, pour le lecteur de code | plus tard |

## 3.2 — Pour entraîner et mesurer l'extracteur (texte → composés)

L'extracteur est la partie de Cortex qui transforme une phrase en composés. Il faut des phrases annotées pour le mesurer.

| Jeu | Taille | Licence | Ce qu'il annote |
|---|---|---|---|
| **Universal Dependencies, English EWT** | ~16 000 phrases | CC BY-SA 4.0 | la syntaxe : qui dépend de qui |
| **QA-SRL Bank 2.0** | ~250 000 paires question-réponse sur ~64 000 phrases | ⚠️ aucune licence explicite pour les données ; le dépôt uwnlp/qasrl-bank est MIT (code seulement, peut-être) ; les phrases viennent de Wikipédia, Wikinews (CC BY-SA) et TQA. Écrire à l'auteur (Julian Michael) avant de redistribuer | les rôles, exprimés en questions (« qui construit ? » → army) : la forme la plus proche de nos composés en accès libre |
| **Le catalogue de takalaya** (`SPECS-GLOBALES.md` §6), annoté à la main | ~200 phrases à écrire | le nôtre | les cas difficiles : négation, enchâssement, quantification |

Écartés : **PropBank / OntoNotes** et **AMR**, les références du domaine, sont distribués sous licence payante par le LDC.

## 3.3 — Pour entraîner l'intellect

L'intellect doit apprendre trois choses, et chacune a sa source.

| Ce qu'il apprend | Jeu | Taille | Licence | Pourquoi ce jeu |
|---|---|---|---|---|
| **la langue** (préentraînement) | **FineWeb-Edu** dédupliqué (dans le SmolLM-Corpus) | ~220 milliards de tokens disponibles ; on en prend 10 à 20 | ODC-BY | texte éducatif filtré ; il a servi aux petits modèles SmolLM |
| | **Cosmopedia v2** | ~28 milliards de tokens | ODC-BY | manuels synthétiques : beaucoup d'explications par token |
| | **TinyStories** | ~500 M tokens | CDLA-Sharing 1.0 ✅ (attribution, partage à l'identique des données ; les modèles entraînés sont libres, §3.5) ; texte généré par GPT-3.5 et GPT-4 | les essais à 30 M paramètres, pour vérifier la chaîne en quelques heures |
| **à interroger la base** | **le jeu généré depuis takalaya** (§1.1) | autant qu'on veut | le nôtre | le seul jeu qui parle le langage de requête de takalaya |
| | **2WikiMultihopQA** | 192 606 questions (train 167 454, dev 12 576, test 12 576), 837 Mo | ⚠️ Apache-2.0 est la licence du dépôt Alab-NII/2wikimultihop ; les données (sur Dropbox) n'ont pas de licence explicite | ses preuves sont des **triplets** sur Wikipédia : chaque question donne directement le chemin attendu dans takalaya |
| | **HotpotQA** | ~112 000 questions | CC BY-SA 4.0 ✅ | deux à trois paragraphes à croiser par question |
| | **MuSiQue** | ~25 000 répondables, ~50 000 en tout | CC BY 4.0 ✅ | questions composées pas à pas, plus des questions sans réponse : le modèle doit aussi apprendre à dire « la base ne le sait pas » |
| **à converser** | **FLAN** (collection d'instructions) | des millions d'exemples | ⚠️ Apache-2.0 pour le code (gabarits) seulement ; les données n'ont pas de licence unique : chaque jeu source (une soixantaine) garde la sienne, certains avec des conditions non commerciales (CNN/DailyMail) | instructions variées, sous une licence ouverte |

Écartés : les jeux d'instructions générés avec les modèles d'OpenAI (OpenOrca, Alpaca), dont les conditions d'usage limitent
l'entraînement de modèles concurrents.

---

## 3.4 — Les jeux d'entraînement de modèle de langage, par phase

Le §3.3 donne le minimum. Voici l'inventaire complet, par phase d'entraînement d'un modèle de langage. Les licences sont celles
que je connais ; **chaque licence est à revérifier sur la fiche officielle avant téléchargement**.

### 3.4.1 — Préentraînement : apprendre la langue

| Jeu | Taille | Licence | Ce qu'il apporte |
|---|---|---|---|
| FineWeb-Edu | ~1 300 milliards de tokens | ODC-BY | le web filtré sur la valeur éducative ; le premier choix |
| FineWeb | ~15 000 milliards de tokens | ODC-BY | le web complet, si FineWeb-Edu manque de variété |
| DCLM-baseline | ~4 000 milliards de tokens | CC BY 4.0 | un autre filtrage du web, pour comparer |
| Cosmopedia v2 | ~28 milliards de tokens | ODC-BY | manuels et récits synthétiques |
| FineMath / OpenWebMath | ~15 à 50 milliards de tokens | ODC-BY | les mathématiques, que le web général couvre mal |
| Python-Edu, The Stack v2 | de 4 milliards à plusieurs milliers de milliards | ODC-BY / par dépôt | le code |
| Project Gutenberg (PG-19) | ~3 milliards de tokens | domaine public | des textes longs : la cohérence sur la durée |
| FineWeb-2, partie française | plusieurs dizaines de milliards de tokens | ODC-BY | le français |
| TinyStories | ~0,5 milliard de tokens | CDLA-Sharing 1.0 ✅ | vérifier la chaîne sur un modèle de 30 M |

Écartés : The Pile (sa partie Books3 a été retirée pour violation de droits d'auteur), et les corpus sans licence claire.

### 3.4.2 — Instructions : apprendre à répondre à une demande

| Jeu | Taille | Licence | Ce qu'il apporte |
|---|---|---|---|
| smoltalk (Hugging Face) | ~1 M conversations | Apache-2.0 | le mélange utilisé pour les petits modèles SmolLM2 |
| Tülu 3 SFT mixture (AI2) | ~900 000 exemples | ODC-BY | un mélange documenté, dont chaque source est listée |
| OpenAssistant (OASST1/2) | ~10 000 conversations en arbre | Apache-2.0 | écrites par des humains, en plusieurs langues dont le français |
| Dolly 15k | 15 000 instructions | CC BY-SA 3.0 | écrites par des humains |
| FLAN | des millions d'exemples | Apache-2.0 | des tâches classiques reformulées en instructions |

### 3.4.3 — Raisonnement pas à pas

| Jeu | Taille | Licence | Ce qu'il apporte |
|---|---|---|---|
| GSM8K | ~8 500 problèmes | MIT | arithmétique en plusieurs étapes, solutions rédigées |
| MATH | ~12 500 problèmes | MIT | mathématiques de compétition |
| OpenMathInstruct-2 (NVIDIA) | ~14 M solutions | CC BY 4.0 | des solutions en quantité |
| StrategyQA | ~2 800 questions | ⚠️ aucune licence explicite pour les données ; la page AI2 dit « See Repo », le dépôt eladsegal/strategyqa est MIT (code) ; zip officiel de 3,4 Mo sans fichier de licence | questions dont les étapes sont implicites (« Aristote a-t-il utilisé un ordinateur ? ») |

### 3.4.4 — Interroger une base : le cœur de notre cas

Ce sont les jeux les plus utiles, parce qu'ils apprennent exactement ce que fait C2 : transformer une question en requête sur une
base de faits.

| Jeu | Taille | Base | Ce qu'il apporte |
|---|---|---|---|
| **LC-QuAD 2.0** | ~30 000 questions | Wikidata | chaque question est accompagnée de sa requête SPARQL : une traduction question → requête, à convertir en requêtes takalaya |
| **SimpleQuestions** | ~100 000 questions | Freebase | une question, un triplet : le cas d'un seul pas |
| **WebQuestionsSP / ComplexWebQuestions** | ~4 700 / ~35 000 | Freebase | questions avec leurs requêtes, dont des compositions et des comparaisons |
| **KILT** | 11 tâches | un seul instantané de Wikipédia | questions, vérification de faits, liaison d'entités, toutes sur la même version de Wikipédia : cohérent avec notre ingestion |
| **Natural Questions** | ~300 000 questions | Wikipédia | de vraies questions posées à un moteur de recherche |
| **2WikiMultihopQA, HotpotQA, MuSiQue** | voir §3.3 | Wikipédia | les questions en plusieurs pas |

Licences, vérifiées le 25 octobre 2026 : LC-QuAD 2.0 **CC BY 4.0** ✅ (les trois dépôts figshare officiels ; le dépôt GitHub, lui, n'a
aucune licence) ; SimpleQuestions **CC BY 3.0** ✅ (fichier LICENSE de Facebook dans l'archive ; la version Wikidata d'askplatypus
reprend la même) ; WebQuestionsSP et ComplexWebQuestions **⚠️ aucune licence explicite** (seule une citation est demandée ; la page de
ComplexWebQuestions n'existe plus, le jeu se trouve en archive) ; KILT **MIT** pour le dépôt, mais ses 11 jeux gardent chacun leur
licence ; Natural Questions **CC BY-SA 3.0** ✅. Les jeux sur Freebase demandent de convertir les entités Freebase en entités Wikidata
(une table de correspondance publiée par Google existe).

### 3.4.5 — Appeler un outil

| Jeu | Taille | Licence | Ce qu'il apporte |
|---|---|---|---|
| xLAM function-calling 60k (Salesforce) | 60 000 exemples | CC BY 4.0 ✅, mais accès contrôlé (compte Hugging Face, formulaire) et déclaration « for research purposes only » à accepter | des appels de fonctions vérifiés : le format « je m'arrête, j'appelle, je reprends » |
| Glaive function-calling v2 | ~110 000 exemples | Apache-2.0 ✅ (seule l'en-tête de la fiche l'établit) | conversations avec appels d'outils |

### 3.4.6 — Préférences et renforcement

Pour l'apprentissage par renforcement, **la récompense vient de takalaya elle-même** : sur une question générée depuis la base, la
bonne réponse est connue, donc aucun jeu de préférences humaines n'est nécessaire pour cette partie. Pour la qualité de la
rédaction, HelpSteer2 (NVIDIA, ~21 000 réponses notées, CC BY 4.0) est l'option ouverte.

### 3.4.7 — Mesurer la langue du petit modèle

HellaSwag, ARC, PIQA, Winogrande, MMLU : les bancs habituels des petits modèles, pour vérifier que l'intellect sait lire et
rédiger, indépendamment de takalaya.

## 3.5 — Ce que la vérification des licences a appris (25 octobre 2026)

Trois agents ont lu les pages officielles (dépôt des auteurs, fiche Hugging Face d'origine, page de l'éditeur) pour les treize jeux
marqués « à vérifier ». Ce qui change par rapport à ce qu'on croyait :

- **Cinq jeux n'ont pas de licence pour leurs données**, seulement une licence sur le dépôt de code qui les accompagne : 2WikiMultihopQA
  (Apache-2.0), StrategyQA (MIT), QA-SRL Bank 2.0 (MIT), WebQuestionsSP et ComplexWebQuestions (rien du tout). Pour nous : on peut les
  télécharger et mesurer dessus ; on ne redistribue rien qui en dérive sans écrire aux auteurs.
- **FLAN n'a pas de licence de données** : Apache-2.0 couvre les gabarits qui génèrent les exemples ; chaque jeu source garde la sienne,
  et certains (CNN/DailyMail) sont non commerciaux. On vérifie source par source avant de s'en servir.
- **TinyStories est en CDLA-Sharing 1.0**, pas une licence Creative Commons : les données redistribuées restent sous cette licence, mais
  « les résultats » (un modèle entraîné) sont libres. Le texte a été généré par GPT-3.5 et GPT-4 ; les conditions d'OpenAI lient ses
  auteurs, pas nous.
- **xLAM est à accès contrôlé** : il faut un compte Hugging Face et accepter une déclaration « usage de recherche ».
- **KILT est MIT** pour le dépôt, mais agrège onze jeux dont chacun garde sa licence (Natural Questions : CC BY-SA 3.0).
- **Confirmés tels qu'on les croyait** : Wikidata CC0 1.0 (le dump truthy fait 43,6 Go compressés, pas 39) ; ConceptNet CC BY-SA 4.0
  (chaque arête porte la licence de sa source) ; HotpotQA CC BY-SA 4.0 ; MuSiQue CC BY 4.0 ; Glaive Apache-2.0 ; Natural Questions
  CC BY-SA 3.0 ; Wikipédia CC BY-SA 3.0 et GFDL (instantané 20231101) ; LC-QuAD 2.0 CC BY 4.0 ; SimpleQuestions CC BY 3.0.

Ce que ça change pour le plan : rien pour les phases 3 à 5 (Wikipédia et 2Wiki servent à mesurer, en interne). Pour la phase 6
(entraîner), on prend d'abord les jeux à licence claire (FineWeb-Edu, Cosmopedia, smoltalk, Tülu 3, GSM8K, MATH, MuSiQue, HotpotQA) ;
FLAN et TinyStories attendent une vérification par source.

# 4. Ce qu'on mesure

## 4.1 — La couverture de la base (avant tout modèle)

C'est la première mesure, et elle ne demande aucun modèle de langage. Pour chaque question de 2WikiMultihopQA, on prend ses
triplets de preuve, par exemple `(Inception, director, Christopher Nolan)`, et on vérifie que le chemin existe dans takalaya
après l'ingestion de Wikipédia.

- **Ce qu'on obtient** : le pourcentage de faits utiles que l'extracteur a captés.
- **Pourquoi d'abord** : si takalaya ne contient que 40 % des chemins, aucun intellect ne dépassera 40 % de bonnes réponses en
  s'appuyant sur elle. Cette mesure dit où porter l'effort : sur l'extracteur ou sur l'intellect.
- **Première mesure, le 25 octobre 2026** (`poc/mesures/couverture.py`, détail en §7.4) : sur une base construite à partir des
  paragraphes mêmes qui accompagnent les questions du jeu de développement de 2Wiki (12 576 questions, 31 120 triplets de preuve),
  **5,1 % des triplets** sont couverts avec une résolution stricte des entités et deux sauts au plus. Les causes, dans l'ordre : la
  valeur est une date ou un nombre (36 % des triplets : l'extracteur du POC écarte tout mot qui contient un chiffre), les deux
  entités sont là mais aucun chemin court ne les relie (32 %), une entité n'est pas une notion (26 %). **Décision que cette mesure
  impose (c'est ce que ce paragraphe prévoyait) : le travail porte sur l'extracteur avant l'intellect.** Le seuil pour passer à la
  phase 6 est fixé à **50 % des triplets hors dates** sur cette même base ; les dates comptent dès que l'extracteur les produit.

## 4.2 — La justesse des réponses

Sur les jeux de développement du §3.3, la part de réponses exactes (*exact match*), pour chaque concept du §2.

## 4.3 — L'éditabilité : la thèse du projet

On choisit 100 faits utilisés par des questions auxquelles le système répond juste. On modifie chacun à la main dans takalaya,
par exemple le réalisateur d'*Inception* devient « X », et on repose les questions.

- **Réussi** si la réponse suit la modification dans au moins 95 cas sur 100.
- En dessous, le modèle répond depuis ses poids : il a appris le fait au lieu d'apprendre à le chercher.

`✅` mesuré le 25 octobre 2026 (`poc/mesures/editabilite.py`, répondeur sans modèle `intellect/compose.py` à 27,6 %, base v10
`2wiki-contextes.rkyv`, façade avec `set_compound_count`) : **79 / 100 suivent**, 12 restent, 9 autres, sur six catégories de faits ;
**65 / 68 (95,6 %) sur les quatre du plan** (dates de comparaison, dates de composition, réalisateurs, lieux), les 3 échecs sont des
seconds faits contradictoires dans la base (deux dates, deux réalisateurs) ; **9 / 17 sur la parenté et 5 / 15 sur les pays**, parce
que le répondeur lit encore les arêtes et les composés mis à zéro (`parent()` et `pays_tous()` ne regardent pas les comptes) ; détail
au §7.4. Première mesure (base précédente, compose à 5 %, quatre catégories) : 99 / 100.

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

# 6. La « V3 » de takalaya : après l'intégration, et seulement ce que les mesures demandent

La discussion proposait une V3 : un arbre de calques (`parent_layer_id`), des composés qui pointent vers un calque, des rôles
déclarés par calque. `🔸` Position : **après** l'intégration, et seulement les pièces dont une mesure montre le besoin.

- **Deux de ses trois motifs n'existent pas.** Les rôles sont déjà créés à la volée (`role("parameter")`). Une portée de programme
  s'écrit déjà en composés (`variable{nom: b, portée: fonction{nom: calcul}}`, §1.2).
- **La base n'est pas à 75 %** : 3 étapes sur 9 sont codées (1 à 3). Les calques eux-mêmes sont l'étape 8.
- **Le test qui décide** : lire un fichier Python en composés, puis poser « où `x` est-il modifié ? » par `matching`. Si les
  composés suffisent, la V3 n'a pas lieu d'être. S'ils échouent, l'échec dit précisément quoi ajouter.

# 7. Le plan d'action

> Rédigé le 24 octobre 2026. Chaque phase dit **ce que fait l'assistant**, **ce que fait l'utilisateur**, et **le test qui dit
> que la phase est finie**. Les durées sont des estimations, à corriger après la première phase.

## 7.0 — Ce qu'il faut savoir sur les machines

- **Le portable** n'a pas de carte NVIDIA : un processeur graphique AMD intégré, 1,6 To de disque libre. Il sert au
  développement, aux tests et aux petites ingestions.
- **Le serveur** (ML350 Gen10, nom `S3RV3R`, 40 cœurs / 80 fils, 62 Go de RAM, RTX 5070 Ti 16 Go, Python 3.13) porte l'ingestion
  complète de Wikipédia, les mesures à l'échelle et tout l'entraînement. `✅` Confirmé le 25 octobre 2026 : l'assistant travaille
  directement dessus (les deux dépôts y sont clonés dans `/home/zyx/Documents/`). Son disque système est plein à 89 % (199 Go libres
  le 25 octobre 2026) : la place se vérifie avant chaque téléchargement.
- **Le POC actuel** (`poc/`) analyse le texte avec spaCy `en_core_web_lg`, par parts reprises en cas d'arrêt, et construit un
  graphe de 289 441 notions d'un seul mot. Son extracteur est le point de départ de l'ingestion dans takalaya : les décisions
  du `JALON-EXTRACTEUR.md` (les rôles viennent de la grammaire, les groupes de la grammaire et de la récurrence, les poids du
  comptage, rien à entraîner) sont exactement l'« ingestion déterministe » du §1.1.

## 7.1 — Qui fait quoi

`🔸` Proposé, à valider :

| Partie | Qui code | Qui écrit les tests et la marche à suivre |
|---|---|---|
| takalaya (`takalaya/code/src`), étapes 4 à 10 | **l'assistant** (décision du 25 octobre 2026 : « il faut que tu finisses takalaya pour moi avant de faire quoi que ce soit d'autre ») ; l'utilisateur relit | l'assistant |
| l'outillage Cortex : téléchargement des jeux, ingestion dans takalaya, mesures, générateur de questions, scripts d'entraînement (`poc/`) | **l'assistant** | l'assistant, avec un test par script |
| l'intellect (le modèle) | l'assistant écrit les scripts ; les lancements longs se font sur le serveur | — |

## 7.2 — Les phases

### Phase 0 — Préparer (1 semaine, en parallèle de la phase 1)

> **Faite le 25 octobre 2026, sur le serveur.** Licences vérifiées (§3.5) ; `poc/jeux/telecharger.py`, `verifier.py` et leur test
> (`poc/tests/test_jeux.py`, 5/5, sans réseau) ; `.venv` + `requirements.txt` (spaCy 3.8.16 et `en_core_web_lg` 3.8.0, `datasets`,
> `huggingface_hub`, torch 2.11 CUDA 12.8 : la RTX 5070 Ti est vue). `verifier.py --sommes` : 2wiki 192 606 questions (837 Mo),
> wikipedia-simple 241 787 articles (157 Mo). Piège rencontré : `preshed` 3.0.14 casse spaCy, épinglé à 3.0.13.

**L'assistant :**
1. vérifie sur les pages officielles chaque licence marquée *à vérifier* aux §3.1 à §3.4, et corrige le document ;
2. écrit `poc/jeux/telecharger.py` : télécharge un jeu par son nom (`2wiki`, `wikipedia-simple`, `fineweb-edu-10bt`…) dans
   `poc/data/jeux/<nom>/`, écrit un `MANIFEST.json` (source, version, licence, taille, somme de contrôle), reprend un
   téléchargement interrompu ;
3. écrit `poc/jeux/verifier.py` : relit chaque manifeste et compte les exemples ;
4. met en place l'environnement (`.venv`, `requirements.txt` ; spaCy et son modèle, `datasets`, puis `torch` sur le serveur).

**L'utilisateur :** confirme l'accès au serveur (✅ le 25 octobre 2026 : on travaille dessus) et le §7.1.

**Fini quand :** `telecharger.py 2wiki wikipedia-simple` termine, et `verifier.py` affiche 192 606 questions pour 2Wiki et
~250 000 articles pour Wikipédia simplifié.

### Phase 1 — finir takalaya : étapes 4 et 5 d'abord (1 à 2 semaines), avant tout travail Cortex

> **Faite le 25 octobre 2026** : `scope` 14/14, `walk` 15/15 + T5.7 (46 µs en release). Les étapes 7, 8, 9 et les pas 1 et 2 de la 10
> ont suivi le même jour : `cargo test` complet 130/130, 9 tests de performance verts, `cargo clippy` 0.

**L'assistant** code la portée (étape 4 : `is_negated`, `tense`, les quantités, les colonnes) puis le parcours (étape 5 :
`step`, `trace`, `compare`, `plan`, `fill`), avec les roadmaps 04 et 05 et la référence, dans le style du code existant, un
pas à la fois, chaque pas vert commité et poussé. **Rien de Cortex ne commence avant** (décision du 25 octobre 2026). Les
étapes 7, 8, 9 et le reste de la 10 suivent le pont Python, par l'assistant aussi.

**Fini quand :** `cargo test --test scope` 14/14, `cargo test --test walk` 16/16, et T5.7 en release (un `step` en ~20 µs).

### Phase 2 — Le pont Python, avancé (1 semaine) — `✅` validé (D59) et fait le 25 octobre 2026

> **Fait** : `python.rs` derrière la feature `python`, construit sans maturin (`cargo build --release --features python`, puis le `.so`
> copié en `tests/python/takalaya.so`), `test_takalaya.py` 6/6 avec Python 3.13. Il expose toute la façade, y compris le parcours
> (`Frontier`, `step`, `fill`, `compare`, `plan`), la nuit et l'export. Reste côté Cortex le pas 4 de l'étape 10 (la bascule du POC),
> qui attend `poc/data` et spaCy : phase 0.

**L'assistant** code `python.rs` (étape 10, pas 3), adapte la roadmap 10 pas 3 aux fonctions qui existent alors, et construit
le module avec `maturin` ; le test `test_takalaya.py` est déjà écrit.

**Pourquoi avant les étapes 7 à 9 :** sans le pont, Cortex (en Python) ne peut pas écrire dans takalaya, et rien de la suite ne
peut commencer. Les étapes 7 (langues), 8 (calques, nuit) et 9 (export) ne sont pas nécessaires au premier banc d'essai ; elles
se font ensuite, en parallèle des entraînements.

**Fini quand :** `python test_takalaya.py` passe 4/4 avec un module construit par `maturin`.

### Phase 3 — Ingérer Wikipédia dans takalaya (2 semaines)

> **Faite le 25 octobre 2026** (`poc/ingestion/vers_takalaya.py`, test `poc/tests/test_ingestion.py`). Wikipédia simplifié, 241 787
> articles : analyse spaCy 23 s sur 15 processus (parts gardées), ingestion dans takalaya d'abord 1 h 51 (fusion des groupes du POC,
> lente), puis ~10 min avec la fusion contiguë ; 2,04 M d'événements distincts, 9,2 M de liens, 849 000 notions, 785 Mo. Le corpus
> des paragraphes de 2Wiki (54 957) : 35 s d'ingestion, 239 000 événements distincts, 130 Mo. Wikipédia simplifié réingéré avec les
> règles d'entités (v3) : 6,5 min d'ingestion, 2,26 M d'événements distincts, 8,95 M de liens, 1,38 M de notions (les noms propres
> fusionnés en font 530 000 de plus), 950 Mo ; le répondeur sans modèle y fait 76,7 % sur 4 489 questions générées. `to_text` est remplacé par un
> échantillon lisible (`<base>.txt`) : la base entière ferait des centaines de Mo. Deux règles d'entités ajoutées devant l'extracteur
> (`poc/ingestion/entites.py`) : les suites de noms propres liées deviennent une notion, « he / she / it » renvoie au titre de
> l'article. Wikipédia anglais (11,6 Go) n'a pas été ingéré : la mesure de la phase 4 dit d'abord de corriger l'extracteur.

**L'assistant** écrit `poc/ingestion/vers_takalaya.py` : relit les parts analysées par spaCy (le format du POC), et pour chaque
phrase appelle le pont : `intern` pour les mots, `role` pour les rôles, `event(verbe, [(agent, x), (patient, y)])` pour la phrase,
`group` pour les groupes nominaux, les parties de portée pour la négation et la modalité. D'abord sur Wikipédia simplifié, sur
le portable ; puis Wikipédia anglais, sur le serveur.

**Fini quand :** la base de Wikipédia simplifié est sauvée, `to_text` est lisible, et on a mesuré trois nombres : le temps
d'ingestion, le nombre de composés, la taille du fichier. Puis la même chose pour Wikipédia anglais.

### Phase 4 — Mesurer, sans aucun modèle de langage (1 semaine)

> **Faite le 25 octobre 2026** : les deux pourcentages et la liste des 100 manques classés par cause sont dans
> `poc/data/takalaya/<base>.couverture.txt`. Résultat : **5,1 %** de triplets couverts sur la base des paragraphes de 2Wiki (strict,
> 2 sauts), 1,8 % sur Wikipédia simplifié (les entités de 2Wiki n'y sont pas) ; **ancres** : la réponse est à portée des entités de la
> question dans 44,8 % des cas mesurables (2 sauts, 50 liens par nœud). Détail et décision : §4.1 et §7.4.

**L'assistant** écrit `poc/mesures/couverture.py` : pour chaque question de 2WikiMultihopQA, prend ses triplets de preuve,
résout les deux entités par `candidates`, le prédicat par un rôle, et vérifie que l'arête ou un chemin court existe dans takalaya.
Il écrit aussi la mesure des **ancres** (§2.3) : la réponse est-elle sur un chemin court entre les entités de la question ?

**Fini quand :** on a deux pourcentages, et la liste des 100 triplets manqués les plus fréquents, classés par cause (entité
absente, rôle absent, phrase mal analysée). **C'est ce résultat qui décide de la suite** : si la couverture est basse, le travail
porte sur l'extracteur avant l'intellect.

### Phase 5 — Le générateur de questions, et la réponse sans modèle (2 semaines)

> **Faite le 25 octobre 2026** (`poc/jeux/generer.py`, `poc/intellect/sans_modele.py`, `poc/intellect/ancres.py`). Sur les questions
> générées depuis la base : 90,5 % de réponses exactes (base de 2 000 articles), 79,5 % (Wikipédia simplifié, 4 258 questions), 75,6 %
> (paragraphes de 2Wiki) ; le reste vient surtout de spaCy qui lit « What does the city copy? » comme un nom composé. Sur les vraies
> questions de 2Wiki (2 000 premières du dev) : **0 %** pour le répondeur à un événement, **0 %** pour le répondeur par ancres. C'est
> la référence à battre, et c'est cohérent avec la couverture de 5 % : on ne répond pas avec des faits qui ne sont pas dans la base.

**L'assistant** écrit :
1. `poc/jeux/generer.py` : depuis la base, des questions à réponse connue. Pour chaque composé lu au moins n fois, on masque
   une partie : `build{agent: ?, patient: dam}` → question, réponse `army`, chemin `fill`. Avec, pour chaque question, sa forme en
   anglais produite par une règle par rôle (« Who built the dam? ») ;
2. `poc/intellect/sans_modele.py` : la question est analysée par le même extracteur que le corpus (la couche de lecture **est**
   l'extracteur, `ROADMAP.md`), ce qui donne directement une requête `fill`, et la réponse est rendue par `render`.

**Fini quand :** le répondeur sans modèle rend la bonne réponse sur les questions générées (proche de 100 %, c'est une
vérification de la chaîne), et on a son score sur le jeu de développement de 2Wiki. **Ce score est la référence** que tout
modèle devra battre.

### Phase 6 — Le petit modèle de langage (3 semaines, sur le serveur)

> **Remplacée le 25 octobre 2026 par le monde A (§2.4, validé)** : pas de préentraînement de modèle de langue. La phase 6 devient :
> les plongements depuis takalaya (`plongements.py`), les traces (`traces.py`), la politique à pointeur (`politique.py`,
> `entrainer_politique.py`), imitation puis renforcement avec récompense takalaya. Le préentraînement ci-dessous ne reste qu'en option
> de secours (une peau de langue par un petit modèle ouvert déjà entraîné, §2.4 pièce 5). En parallèle : l'extracteur (§7.4).

**L'assistant** écrit `poc/intellect/preentrainer.py` (un transformeur décodeur standard, en PyTorch) et le lance : 30 M de
paramètres sur TinyStories pour vérifier la chaîne en une heure, puis 125 M sur 2,5 milliards de tokens de FineWeb-Edu.

**Fini quand :** le 125 M a une perplexité et un score HellaSwag comparables à ceux publiés pour cette taille (SmolLM-135M sert
de repère).

### Phase 7 — Le banc d'essai (4 à 6 semaines)

Sur le même 125 M, les configurations du §2.2 et §2.3, dans l'ordre :
1. **C2** : apprentissage par instructions sur les questions générées (phase 5), LC-QuAD 2.0 converti en requêtes takalaya,
   2Wiki et MuSiQue ; le modèle apprend à écrire `fill`/`step`, lit les triplets rendus, rédige ;
2. **les ancres** : le modèle n'émet que les notions clés, takalaya rend le sous-graphe, le score harmonique classe ;
3. **C3** puis **C1** comme encodages du retour.

Chaque configuration est mesurée sur la justesse (§4.2), le coût (§4.4) et, dès qu'une dépasse le répondeur sans modèle, sur
l'éditabilité (§4.3).

**Fini quand :** un tableau configurations × mesures, et une configuration retenue.

### Phase 8 — Monter à 500 M, et le test final (3 à 4 semaines)

La configuration retenue, sur un modèle de 500 M préentraîné sur 10 milliards de tokens. Le test final est celui de la cible de
`ROADMAP.md` : on pose une question, on ouvre la mémoire, on corrige un fait, la réponse change ; et le test d'éditabilité
passe à 95 sur 100.

## 7.4 — La première campagne de mesures (25 octobre 2026) : ce qu'on sait maintenant

**Ce qui a été construit et marche de bout en bout**, sur le serveur, sans aucun modèle de langage : télécharger un jeu (phase 0),
l'analyser et l'ingérer dans takalaya (phase 3), mesurer la couverture (phase 4), générer des questions depuis la base et y répondre
(phase 5), faire tourner les quatre démonstrations du POC d'origine sur takalaya (`poc/penser.py --graphe
poc/data/takalaya/simple.rkyv`). Tout est testé (`cd poc && ../.venv/bin/python -m pytest tests -q`, 30 tests).

**Les trois bases et la mesure de couverture.** La mesure a d'abord été trompeuse, puis corrigée ; les trois lignes sont gardées
pour qu'on voie l'effet de chaque réglage :

| Base | Règles d'ingestion | Résolution | Sauts | Triplets couverts | Ancres |
|---|---|---|---|---|---|
| paragraphes de 2Wiki, v1 | extracteur du POC seul | souple (mot de tête) | 3 | 52,8 % | 93,2 % |
| paragraphes de 2Wiki, v2 | + noms propres fusionnés, pronoms → titre | souple | 3 | 44,8 % | 89,5 % |
| paragraphes de 2Wiki, v3 | + fusion contiguë des groupes | **stricte** | **2** | **5,1 %** | 44,8 % |
| Wikipédia simplifié (v1) | extracteur du POC seul | stricte | 2 | 1,8 % | 53,0 % |
| Wikipédia simplifié (v3) | les trois règles d'entités | stricte | 2 | 2,8 % | 33,2 % |
| paragraphes de 2Wiki, v4 | + les dates en quantités (naissance, mort, publication, temps) | stricte | 2 | **17,8 %** | 43,2 % |
| paragraphes de 2Wiki, v5 | + le titre de l'article comme notion, le sujet propagé aux relatives | stricte (forme écrite d'abord) | 2 | 27,9 % | 45,6 % |
| paragraphes de 2Wiki, v6 | + l'année d'une œuvre quand le nom est un groupe fusionné | stricte | 2 | **30,0 %** | 45,6 % |

Lecture : avec la résolution souple, « Del Norte, Colorado » se rabat sur le mot commun « colorado », et avec trois sauts à travers
des mots très connectés (« film », « director »), presque toute paire de mots est reliée : d'où un 52 % identique sur deux bases qui
n'ont rien en commun. La mesure stricte est la bonne : elle dit que **l'extracteur du POC, réglé pour des notions communes, ne capte
presque pas les faits sur des entités nommées**.

**Les causes, par ordre de poids, avec la phrase qui les montre** (la liste complète : `2wiki-contextes.couverture.txt`) :

1. **Les dates et les nombres** (11 367 triplets, 36 %) : « Sam Newfield (December 6, 1899 – November 10, 1964) was an American
   director » — `forme_utile` écarte tout mot qui contient un chiffre. Correction : reconnaître une date (jour, mois, année) comme une
   quantité takalaya (`quantity`, étape 4) et l'attacher au sujet par un rôle `naissance` / `mort` / `publication`.
2. **Pas de chemin court entre deux entités présentes** (9 950, 32 %) : « He was born in Del Norte, Colorado » donne
   `bear{agent: j. searle dawley, lieu: del norte}` et laisse « Colorado » comme simple voisin de « Del Norte » ; « He had seven children
   by his wife, actress Maureen O'Sullivan » met l'épouse derrière « by » (rôle `moyen`) et « wife » derrière « children ».
   Correction : des règles d'extraction par relation (lieu + apposition de lieu, « son of », « wife », « directed by ») — c'est le
   JALON-EXTRACTEUR qui continue, mesuré triplet par triplet par cette liste.
3. **Une entité qui n'est pas une notion** (8 222, 26 %) : « Manoel Cândido Pinto de Oliveira GCSE, GCIH (11 December 1908…) » — la
   suite de noms propres absorbe les sigles et la parenthèse (« james searle dawley may ») ; « Weston-super-Mare » est coupé sur ses
   tirets ; un titre de film en minuscules (« Polish-Russian War ») n'est pas une suite de noms propres. Correction : couper la fusion
   sur les parenthèses et les virgules (l'analyse les a retirées : il faut garder leur position), traiter les titres entre guillemets
   comme des entités, et aligner la forme des titres d'articles sur celle du texte.

**Les deux façons de demander, sans modèle.** Le répondeur à un événement (`sans_modele.py`, la requête `matching` écrite par règles :
c'est le module « C2 » sans modèle) et le répondeur par ancres (`ancres.py`, le §2.3 sans modèle) font tous deux 0 % sur 2Wiki et
75 à 90 % sur les questions générées depuis la base. Conclusion : **la chaîne requête → takalaya → réponse fonctionne quand le fait
est dans la base** ; ce qui manque, ce sont les faits. Aucune des quatre façons de brancher un modèle (C1 à C4) n'est testable avant
la phase 6, et aucune ne sera meilleure que la couverture.

**Première correction, les dates (`poc/ingestion/dates.py`, le soir du 25 octobre)** : une date écrite devient une quantité takalaya
`date{valeur: 18991206}` rattachée par `naissance`, `mort`, `publication` ou `temps` ; la couverture stricte passe de 5,1 % à **17,8 %**,
« date of birth » de 0 à 56 %, « date of death » de 0 à 44 %. « publication date » reste à 5 % : le titre du film n'est pas une notion
(cause 3), c'est la correction suivante.

**Premier résultat du monde A (§2.4), le même soir** : la politique à pointeur (`politique.py`, 0,56 M de paramètres), entraînée 21 s
par imitation sur 3 185 traces, choisit la bonne réponse parmi les candidats de takalaya dans **95,8 %** des 710 questions générées
tenues à l'écart, contre **90,4 %** pour la règle (le vote par les comptes) ; la borne haute (la bonne réponse est parmi les
candidats) est 97,2 %. **Correction du même soir** : ces deux chiffres comptaient comme juste le refus (« aucune ») quand aucun candidat
n'était bon ; en ne comptant que les bonnes réponses désignées, sur 17 377 traces à **k lectures** (15 025 avec candidats, 2 938 au
test) : **politique 91,5 % contre règle 89,6 %** sur les questions qui ont des candidats (borne 95,4 % ; la politique refuse 4,6 % des
fois), et **79,1 % contre 77,5 %** sur toutes les questions (celles sans aucun candidat comptées fausses ; borne 82,5 %) ; entraînée sans
la case « aucune » (`--sans-refus`) : 92,2 % et 79,7 %. Le gain est
réel mais modeste : la plus grosse perte reste en amont, les questions que spaCy lit de travers et pour lesquelles aucune lecture ne
donne de candidat (17 %). C'est le « fini quand » (3) du §2.4, première moitié, acquis de justesse ; la suite est le renforcement
(récompense takalaya) et de meilleures lectures.

**Deuxième et troisième corrections, le même soir** (`entites.py` : `fusionner_titre`, `propager_sujet_relatives` ; `dates.py` : l'œuvre
en fin de groupe) : la couverture stricte monte à **30,0 %** ; par relation : director 2 → 38 %, publication date 5 → 37 %, date of
birth 56 %, date of death 45 %. Ce qui reste : « sans chemin » 15 732 (la parenté : father 6 %, mother 2 % — « son of actress Y »
passe par une notion `son` partagée par tout le corpus ; les lieux : place of birth 12 % ; la nationalité : « was an American
director » est un adjectif), « entité absente » 4 193, « valeur numérique » 1 852 (les dates sans année ou mal découpées).

**Le premier score sur 2Wiki : le répondeur composé (`intellect/compose.py`)**, sans modèle : les questions de 2Wiki sont engendrées par
une grammaire de gabarits ; un lecteur déterministe les décompose en sauts takalaya (director, naissance, mort, publication, lieu,
comparaison de deux dates). Sur les 12 576 questions du dev : **4,2 %** de réponses exactes (comparison 14 %, bridge_comparison
2,8 %, compositional 0,5 %, inference 0) ; 72 % des questions sont reconnues par un gabarit ; les échecs : une date de publication
manquante dans une comparaison (3 651), un gabarit non couvert (3 523), une entité absente (2 368), la parenté (1 345). C'est la suite
d'actions que la politique du §2.4 devra apprendre ; chaque point de couverture gagné par l'extracteur se retrouve ici.

**Ce que ça décide.** La phase suivante n'est pas la phase 6 (le modèle) mais **l'extracteur** : les trois corrections ci-dessus,
chacune mesurée par la couverture stricte sur la base des paragraphes de 2Wiki (ingestion en 35 s, mesure en 10 min : la boucle est
courte). Objectif : 50 % des triplets hors dates, puis les dates. Ensuite seulement : Wikipédia anglais, le 30 M, le 125 M, le banc.

**À noter pour la suite.** L'ingestion est à un seul cœur côté Python (extraction + écriture) : 10 min pour Wikipédia simplifié,
donc ~5 h pour Wikipédia anglais ; à paralléliser (extraire en parallèle, écrire dans takalaya en un seul processus) avant la phase
3 anglaise. Le fichier `.rkyv` de Wikipédia simplifié pèse 785 Mo pour 2 M d'événements : l'anglais fera ~20 Go, à archiver en mmap
(takalaya étape 8).

**Le renforcement de la politique (le soir du 25 octobre, `entrainer_politique.py --objectif recompense`)** : la réponse d'une question
générée est connue par construction, donc la récompense d'une case (lecture, candidat) — 1 si son candidat est la réponse attendue, 0
sinon — est connue pour toutes les cases à la fois ; la perte « récompense » est moins le log de la probabilité totale des cases justes
(`politique.perte_recompense`), l'espérance exacte de REINFORCE sans tirage au sort. Elle ne diffère de l'imitation (entropie croisée
contre la première case juste) que sur les questions où la bonne réponse revient dans plusieurs cases : 898 des 15 025 exemples (6 %).
Mesuré sur les 17 377 traces à k lectures, même coupe (12 087 apprentissage, 2 938 test, 8 époques, 15 à 21 s d'apprentissage sur la
RTX 5070 Ti, ~30 s d'encodage), évaluation honnête (la case désignée est juste si son candidat est la réponse, quelle que soit la lecture ;
le refus compte faux ; les 460 questions du test sans aucun candidat comptent fausses au global) : **imitation 91,3 % / récompense 91,9 %**
avec la case « aucune » (global 79,0 % / 79,4 % ; 157 / 149 refus), **imitation 92,2 % / récompense 92,1 %** sans elle (`--sans-refus` ;
global 79,7 % / 79,6 % ; 0 / 1 refus), la règle à 89,6 % (global 77,5 %) et la borne haute à 95,4 % (82,5 %). L'écart entre les deux
objectifs (0,1 à 0,6 point) est plus petit que l'oscillation d'une époque à l'autre d'un même entraînement (91,3 à 92,1 % pour
l'imitation) : **les deux objectifs sont indiscernables à cette taille**. Contre la règle, sur les 2 938 questions du test : la
politique (sans refus) en récupère 100 là où la règle se trompe et en perd 25 là où la règle réussit (imitation) ; 98 et 26 (récompense).
**Aucune récupération ne vient d'un changement de lecture** (0 sur 100 ; 1 sur 98) — et ce n'était pas possible : parmi les 304 échecs
de la règle au test, 170 ont la bonne réponse parmi les candidats, 168 fois dans la lecture même que la règle a choisie (118 fois au
rang 2, derrière un candidat plus compté), 2 fois seulement dans une autre lecture. Le gain de la politique est un reclassement dans la
première lecture, pas un choix de lecture ; le chiffre « 4,9 % des échecs récupérables par une autre lecture » ci-dessus compte les
questions où la bonne réponse est parmi les candidats d'une lecture quelconque, la première comprise. **Ce que ça décide** : le
renforcement par récompense exacte est en place et ne coûte rien de plus, mais il n'apportera rien tant que les lectures 2 à 4 ne
produisent pas de candidats justes que la première n'a pas ; les 2,3 points qui restent jusqu'à la borne haute (92,2 → 95,4 %) sont des
candidats de rang 2 à 8 dans la première lecture, et au-delà ce sont les 17 % de questions sans candidat (le lecteur spaCy), pas la
politique.

**Le test d'éditabilité (§4.3), sans modèle (`poc/mesures/editabilite.py`, 25 octobre 2026, deux mesures)** : on prend 100 faits, un
par question répondue juste par `compose.py`, en tournant sur les catégories de faits pour varier : la date qui tranche une comparaison
(« Who is older, A or B? » — on déplace la date de B de l'autre côté de celle de A, à dix ans), la date d'une composition (« When was
the director of film X born? » — la date +10 ans), le réalisateur (l'événement `direct{agent: X, patient: film}` — X devient un autre
réalisateur de la base dont la date ou le lieu lu ensuite change la réponse), le lieu de naissance ou de mort (le lien `lieu_naissance`
ou la partie `lieu` de l'événement `bear`), et, depuis que compose les lit, la parenté (l'événement `parent{enfant: E, pere: P}`) et le
pays (le lien `nationalite` / `pays`). Chaque fait est modifié en mémoire, jamais sauvé : un lien par `replace(source, rôle, ancien, 0)`
puis `accumulate(source, rôle, nouveau, 1)` ; un événement par `set_compound_count(ancien, 0)` puis `compound(tête, parties avec la
partie remplacée, 1)` (la méthode `set_compound_count` a été ajoutée à la façade pour ce test : avant elle, aucun moyen de baisser le
compte d'un composé). Les porteurs multiples du même fait sont traités ensemble (« jumeaux ») : le même réalisateur dans deux
événements `direct`, un lieu écrit maillon par maillon (« sydney australia », « sydney », « australia »), un pays sous ses formes
(« german », « germany »). Après chaque question, les opérations inverses, puis la base rechargée du disque à la fin (intacte).
**Première mesure** (base précédente, compose à 5 %, 630 questions justes, quatre catégories : 28 dates de comparaison, 17 de
composition, 28 réalisateurs, 27 lieux) : **99 / 100 suivent**, 1 reste. **Deuxième mesure** (base v10, compose à 27,6 %, 3 468 questions
justes, six catégories) : **79 / 100 suivent, 12 restent, 9 autres** — par catégorie : dates de comparaison 16 / 17, dates de
composition 16 / 17, réalisateurs 16 / 17, lieux 17 / 17 (soit **65 / 68, 95,6 %, sur les quatre catégories du plan**), parenté 9 / 17,
pays 5 / 15. Les 21 échecs ont trois causes, 7 chacune. (1) **Un second fait contradictoire dans la base, lu à la place** (7, dont les 3
des quatre catégories du plan) : Viktoriya Zeynep Güneş a deux dates de naissance de compte 1, `date{valeur: 20140000}` (une année de
médaille prise pour une naissance) et `date{valeur: 19980619}` ; on met 2014 à 0 et on écrit 1947 ; la seconde, à égalité de compte avec
la nouvelle, est triée d'abord et donne encore « Güneş » — dans les deux mesures ; de même Maria dalle Carceri (morte en 1323 ×2 et
1311 ×1), « Adam's Rib » (deux films sous une notion : DeMille 1923 et Cukor 1949), Lester James Peries (deux notions, « dr. lester
james peries » et « lester james peries », donc deux événements `conjoint`), et trois pays (« u.s. » n'est pas reconnu par
`pays_canonique`, qui retire le point final avant de chercher dans la table). Ce ne sont pas des réponses apprises : la base se
contredit et le répondeur lit l'autre fait. (2) **`ambigu`** (7, toute la parenté) : `compose.parent()` collecte les parents de TOUS
les événements `parent` de l'enfant sans regarder leur compte ; l'ancien, à 0, reste un candidat, le nouveau en est un autre, les deux
noms sont incompatibles → `AMBIGU` → pas de réponse ; et après annulation, le nouveau à 0 reste candidat : 12 questions ne redonnent pas
la réponse d'origine (7 parenté, 5 pays). (3) **Le répondeur ne lit pas le fait modifié** (7, tous des pays) : `pays_tous()` prend les
cibles des liens `nationalite` / `pays` à compte 0 comme les autres, et « même pays » répond oui dès qu'un pays est commun aux deux
listes ; l'ancien pays, à 0, y est toujours. **Ce que ça décide** : quand le répondeur trie par compte et prend le premier (dates,
réalisateurs, lieux), il lit la base et rien d'autre : 95,6 %, et 100 % hors contradictions de la base ; quand il collecte tout
(parenté, pays), un compte à zéro ne suffit pas à retirer un fait. Deux corrections à faire, hors de ce script : côté takalaya,
`replace(…, 0)` et `set_compound_count(…, 0)` devraient retirer l'arête de `links()` et le composé de `occurrences_all()` (un compte
nul = un fait qui n'existe plus) ; sinon, côté compose, `liens()`, `parent()` et `pays_tous()` doivent ignorer les comptes nuls. Côté
extracteur : une seule date de naissance par personne, et « u.s. » dans `pays_canonique`. La borne pour la politique entraînée du §2.4
est celle du répondeur sans modèle au même test, avec le même script (il suffit de lui passer un répondeur qui rend les `sauts`).

**La deuxième campagne de l'extracteur (le soir du 25 octobre 2026, avec trois agents en parallèle)**, chaque pas mesuré par la
couverture stricte des 31 120 triplets de 2Wiki et par le répondeur composé (`compose.py`) sur les 12 576 questions du dev :

| pas (ce qui a été corrigé, où) | couverture | compose |
|---|---|---|
| point de départ (matin : dates, titre fusionné, relatives) | 30,0 % | 5,0 % |
| le sujet de la première phrase est l'article (`entites.ramener_sujet_au_titre` : « Charles Joel Saunders (1904 – 1997) » donne la naissance à `charles saunders`, le nom long en lien `alias`) | 38,6 % | 6,8 % |
| la parenthèse biographique lue par la position (`dates.parenthese_du_sujet` : « ( 15 January 1861, Waldsassen – 24 March 1928, Partenkirchen) » → naissance, mort, lieux, nom de naissance) ; le titre fusionné sur la forme écrite ; « directed and written by Y » : participe passé = passif, agent partagé | 42,4 % | 8,8 % |
| le cache d'analyse garde la forme écrite (septième champ : « Destinies » n'est plus relu « destiny ») ; un nom à chiffre (« 45 Fathers ») est une notion avant d'être une date ; + les règles parenté et lieux des agents | 51,2 % | 12,3 % |
| **le découpage du corpus en parts perdait une ligne** quand la frontière d'octets tombait sur un début de ligne (`cortex/corpus.py::fichier`) : 59 % des documents des contextes recevaient le titre de l'article précédent ; + les règles inscrites dans la bonne liste (`charger_regles` sous `__main__`), la tête des groupes « X of Y », la virgule du titre | **66,5 %** | **25,3 %** |

Par relation sur la base finale (`2wiki-contextes.rkyv`, v10) : date of birth 91 %, country of origin 85 %, country of citizenship 84 %,
date of death 82 %, director 68 %, publication date 63 %, place of birth 56 %, father 51 %, spouse 51 %, mother 49 %, place of death
45 %. Questions dont tous les triplets sont couverts : 38,1 % (était 12,4 %). Le répondeur composé par type : comparison 53 %
(1 618 / 3 040), bridge_comparison 36 %, compositional 10 %, inference 5 %. Ses échecs restants : une date manquante dans une
comparaison 2 308, père absent 1 745, réalisateur absent 846, **réponse fausse 691** (à lire une par une : c'est la précision de
l'extracteur, pas sa couverture), mère 580, pays 519. Les règles des agents, mesurées par eux sur une base témoin sans leur règle :
parenté father 11,8 → 31,8 %, mother 6,1 → 26,1 %, spouse 16,9 → 37,4 % (événements `parent{enfant, pere|mere|parent}`,
`conjoint{epoux, epoux}`, `frere_soeur{membre, membre}`, un événement par graphie du parent) ; lieux : citizenship 21,2 → 75,9 %, place
of birth 19,3 → 45,5 %, country of origin 28,2 → 68,3 % (liens `lieu_naissance`, `lieu_mort`, `nationalite`, `pays`, l'adjectif et le
pays écrits tous deux).

**Ce que ça décide.** Les deux défauts de la chaîne (le titre décalé, la forme écrite perdue) valaient plus que toutes les règles :
ils sont corrigés à leur place et testés (`test_decoupage_en_parts_ne_perd_aucune_ligne`, `test_cache_garde_la_forme_ecrite`).
L'ingestion de Wikipédia anglais, lancée avec l'ancien cache, a été arrêtée et relancée avec le nouveau (20 processus) ; les parts de
Wikipédia simplifié (`poc/data/analyse/simple`) sont de l'ancien format (sans forme écrite, et avec le décalage des titres) : **à
refaire** avant toute mesure sur `simple.rkyv`. La suite de l'extracteur : les 691 réponses fausses (précision), puis « sans chemin »
sur director (2 037) et father (1 060). La suite du monde A : la politique entraînée sur les traces de `compose.py` (les sauts
takalaya) plutôt que sur celles du répondeur à un événement.

**La précision du répondeur composé (le soir du 25 octobre 2026) : les 691 réponses fausses lues une par une.** Une réponse fausse
est une question où `compose.py` rend un nom, une date ou « yes » / « no » que `meme_reponse` juge différent de la réponse de 2Wiki.
Les 691 de la base v10 (`dev.json.compose.2wiki-contextes.v10.jsonl`), par cause, le compte étant celui que donne le répondeur corrigé
sur la même base (la cause est lue dans les sauts et dans le paragraphe source ; pour les 376 qui restent fausses, le classement est
fait par le dernier saut et par les mots communs entre l'obtenu et l'attendu — une lecture humaine en changerait quelques-uns) :

- **(a) la base contient un fait faux, lu de travers par l'extracteur : 290.** Dates 35 (« George Andreadis (1936 – December 30, 2015) » :
  la parenthèse « année seule – date complète » donne naissance 1936-08-17 et mort 2015, le jour de la mort collé à la naissance ; Paul
  Leder a deux dates de mort, la parenthèse et « died … on April 8, 1996 »). Lieux 76 + 26 valeurs qui ne sont pas des lieux (« died at
  home » → `lieu_mort: home`, « died in a road accident », « died at age 70 », « born in the Grand Duchy of Finland » → `grand duchy`,
  « Willi Forst (born Wilhelm Anton Frohs) » → le nom de naissance en `lieu_naissance`, « Weston-super-Mare » → `mare somerset`,
  « Asnières-sur-Seine » → `sur seine`, « died in the same city » → `same city`). Pays 52 + 35 questions oui/non (le pays d'un autre
  homonyme, ou un seul des deux pays d'une personne naturalisée). Personnes 66 : **le nom coupé à la virgule** (« son of John II, Prince
  of Anhalt-Zerbst » → `pere: john ii`, et `john ii` est le carrefour de tous les Jean II : la base lui donne trois pères et une date de
  mort de 1480 pour une question dont la réponse est 1382 ; de même `henry ii`, `george ii`, `alexander ii`, `albert iv`), la mère
  écrite comme père (« son of Constantine I of Greece and Sophia of Prussia » → `pere: sophia of prussia`), l'agent qui est la tête du
  groupe et non le nom (« directed by his older brother N. T. Rama Rao » → `agent: old brother` ; « directed by his son Ravi Chopra » →
  `agent: son` ; « directed and produced by David A. Prior » → `agent: david` ; « the son of the Archbishop of Dublin and Lord
  Chancellor of Ireland, Thomas Jones » → `pere: lord chancellor ireland`), le nom de naissance comme autre notion (« Mapy Cortés (born
  María del Pilar Cordero) » : le conjoint est `maría del pilar cordero`, la question attend Mapy Cortés, rien ne relie les deux), un
  conjoint manquant (Paul Bern : Dorothy Millette dans la base, Jean Harlow attendue), le lieu de l'agent pris pour la partie
  (« Agnes … daughter of William VIII and his third wife Hildegarde of Burgundy » → `conjoint{agnes, hildegarde}`).
- **(b) la base a plusieurs valeurs et le répondeur prenait la mauvaise : 214.** Le tri par compte, à compte égal, suivait l'ordre des
  ids : « michigan » (une notion ancienne) passait devant « saginaw michigan ». Corrigé dans `compose.py` : la chaîne entière des lieux
  (le lien dont les mots contiennent ceux des autres) d'abord ; « même pays » vrai dès qu'un pays est commun aux deux listes de pays
  (une personne naturalisée en a deux) ; un pays n'est jamais un lieu de naissance quelconque (« connecticut » répondait à « which
  country ») : un État connu donne son pays (`REGION_VERS_PAYS`), sinon rien ; un agent qui n'est pas un nom (« son », « old brother » :
  `est_nom_commun`) est passé ; un père dont la base donne deux noms incompatibles est **ambigu** (`AMBIGU`, 53 cas) plutôt que choisi ;
  deux graphies compatibles (« john cecil », « john cecil 5th earl of exeter ») : la plus longue pour la réponse, la mieux documentée
  (`richesse`) pour un saut intermédiaire ; deux dates de précisions différentes dans la même année ne se comparent pas (« dates
  imprécises ») ; un prénom seul (« eleanor ») n'est pas une réponse (« nom incomplet », 12 cas : 24 de ces réponses sur 27 étaient
  fausses). Résultat sur les 214 : 157 justes, 57 sans réponse.
- **(c) la réponse est juste mais écrite autrement : 187.** 101 sont acceptées maintenant par `meme_reponse`, qui compare sans tiret
  (« yuen siu tien » / « Yuen Siu-tien »), un lieu avec ou sans ses englobants (« saginaw michigan » / « Saginaw, Michigan »,
  « hollywood california » / « Hollywood », « los angeles » / « Los Angeles, California »), une personne sans ses titres ni ses
  particules (« king talal jordan » / « Talal of Jordan » ; pas « sir thomas lawley » pour « Sir Thomas Lawley, 1st Baronet » : le 2nd
  porte le même nom), une nation du Royaume-Uni pour « British ». 86 restent refusées parce que l'une des graphies ajoute ou retire un
  mot qui change la personne ou le lieu (« king charles » / « Charles I of Naples », « davao city » / « Davao », « fougères ille » /
  « Fougères ») : les accepter accepterait aussi des homonymes.
- **(d) le gabarit est mal lu : 0 trouvé.** Les questions dont la chaîne de sauts ne suit pas les preuves de 2Wiki (« Who is the child of
  Graziano Rossi? » attend Luca Marini, par child puis sibling ; « Who is the husband of Teresa Pàmies? » par child puis father) sont des
  défauts du jeu, pas du lecteur.

Score sur dev.json, même base v10 : **25,3 % → 27,6 %** (3 182 → 3 468 justes sur 12 576), réponses fausses **691 → 418** ; les
questions oui/non 541 → 581 justes, 92 → 40 fausses. 27 questions justes avant ne le sont plus : 12 par un changement concurrent de
`entites.forme_du_titre` (le « ! » retiré du titre : « Ride, Vaquero! » ne résout plus sur la notion de la base v10, ce qui se résorbe à
la prochaine ingestion), 15 par les règles ci-dessus (un carrefour qui donnait la bonne réponse par chance : « Chris Martin » a les deux
pays). Essais mesurés et rejetés : préférer la date la plus précise (« Lucrèce Borgia » a « 1953 » et « 2009-05-26 », la précise est la
fausse) ; le mieux documenté partout (3 460 justes, 412 fausses) ou le plus long partout (3 443, 379) pour les graphies compatibles.
**Pour l'extracteur**, par ordre de poids : le nom coupé à la virgule (les carrefours `john ii`), la tête des groupes « his son X »,
« his older brother X », la parenthèse « année – date », la mère écrite en `pere`, les non-lieux après « died at/in », le nom de
naissance (« born X ») pris pour un lieu ou pour une autre personne.

**Le marcheur appris (le soir du 25 octobre 2026 : `poc/intellect/marcheur.py`, `entrainer_marcheur.py`, `tests/test_marcheur.py`) — la
pièce 3 du §2.4 sous sa forme décidée : le cortex parcourt takalaya, aucun chemin n'est écrit.** Ce qui reste déterministe : le départ (les
titres du contexte de 2Wiki présents dans le texte de la question, résolus en notions par le `Resolveur` de `couverture.py` : 95,8 % des
12 576 questions ont toutes leurs entités) et les plongements (`2wiki-marcheur.plongements.npz` : 89 708 notions à ≥ 3 liens, 5 s sur la
carte). Les actions offertes à un nœud, sans règle : chaque lien de profil `→rôle→ cible` (`links_typed`, 71 rôles par `roles()`) et
chaque événement où le nœud est **partie** (pas seulement la tête : depuis le verbe `conjoint`
on atteindrait n'importe quel époux de la base) → chacune des autres parties avec son rôle ; triées par compte, coupées à K = 64 ; plus
« répondre ici » ; pour une question à deux entités, une marche par entité puis un pas de décision à quatre actions (`entite_1`,
`entite_2`, `oui`, `non`) dont les traits sont le signe de la différence des deux valeurs et l'égalité des deux noms (`meme_pays`). H = 4
pas. Le réseau : 6,16 M de paramètres (d = 256 ; deux couches d'attention sur [l'état, les 32 mots de la question en plongements + une
table hachée apprise de 8 192 cases, l'historique des rôles et verbes suivis] ; deux couches de décodeur où les actions regardent cette
mémoire ; un score par action).

**Les démonstrations viennent de la base, pas d'une règle** : une recherche en largeur sur les mêmes sorties, de l'entité à la réponse (le
but : la même comparaison que `meme_reponse` — une date par sa valeur, un pays par son nom canonique) ; pour une comparaison, le sous-but
de chaque marche est lu dans les preuves de 2Wiki (`evidences` : El Tonto → director → Charlie Day → date of birth → « February 9, 1976 »)
et la bonne décision est l'entité dont le titre est la réponse. 12 576 questions préparées en 391 s (6 processus), en cache dans
`dev.json.marcheur.demos.jsonl`. **La borne** (un chemin existe dans la base, K sorties) : **≤ 2 pas 37,6 %** (compositional 28,3 %,
inference 23,4 %, comparison 57,6 %, bridge_comparison 41,1 %) ; ≤ 4 pas 65,6 % — mais les chemins de 3 et 4 pas sont presque tous des
coïncidences par des hubs (`→conjonction→`, `→possession→`, « film » à 17 613 sorties : « When did John V's father die? » atteint l'année
1516 par `→alias→ · epoux→epoux(conjoint) · epoux→epoux(conjoint) · →mort→`, la mort d'un autre) : les démonstrations d'imitation sont les
chemins ≤ 2 (27 787 pas encodés). Les chemins fréquents (un événement traversé = un pas) : compositional `patient→agent(direct) ·
→lieu_naissance→` 204, `· →nationalite→` 129, `· patient→lieu(bear)` 71, `· →lieu_mort→` 65 ; inference `enfant→parent(parent) ·
enfant→parent(parent)` 47, `· enfant→pere(parent)` 35, `enfant→pere(parent) · enfant→pere(parent)` 30 ; comparison `→naissance→ ‖
→naissance→` 680, `→publication→ ‖ →publication→` 419, `→pays→ ‖ →pays→` 258 ; bridge `patient→agent(direct) · →naissance→` des deux côtés
451, `· →mort→` 259. **Hors des K** : 1 362 questions (10,8 %) ont un chemin ≤ 2 avec toutes les sorties mais pas avec les 64 premières
(compositional 689, bridge 316, comparison 291) ; **sans chemin** : 3 530 (28,1 %) ; entité absente : 592 (4,7 %).

**Le score, de bout en bout, sur les 2 474 questions de test** (20 % par crc32 du texte, comme `entrainer_politique.py` ; le marcheur part
de l'entité, marche seul, s'arrête ; 12 époques d'imitation puis 6 de REINFORCE — récompense 1 si le texte d'arrêt est la réponse, −0,02
par pas, ligne de base mobile, perte d'imitation mêlée — 325 s sur la RTX 5070 Ti) : **41,3 %** de réponses exactes ; compose sur les
mêmes questions : **27,6 %** ; la borne ≤ 2 sur ces questions : 37,0 %. Par type : comparison 74,2 % (compose 54,1 %), bridge_comparison
66,7 % (39,8 %), compositional 17,5 % (12,3 %), inference 12,1 % (6,2 %). **Lire les comparaisons avec prudence** : tirer l'entité au sort
donne 50 % ; le réseau non entraîné fait déjà 17,1 % en tout et 40 % en bridge. La mesure stricte, **« fondée »** (juste ET chaque marche
arrêtée sur le but de sa démonstration) : **26,6 %** (comparison 47,3 %, bridge 35,3 %, compositional 15,3 %, inference 9,0 %) — à
égalité avec compose (27,6 %), sans un seul chemin écrit. Sur compositional et inference, 211 des 215 marches justes font 2 pas (`the fj
holden —patient→agent(direct)→ michael thornhill —→lieu_naissance→→ sydney australia ▪`). L'imitation seule donne 40,1 % (fondées 27,7 %) ;
le renforcement ajoute 1,2 point, sur la décision des comparaisons seulement. Refus : 110 (entité absente). **Les 1 452 échecs par
cause** : pas de chemin dans la base 624 (43 %), pas de chemin court — seulement une coïncidence à 3–4 pas 336 (23 %), sortie hors des K
190 (13 %), **mauvais pas 145 (10 %)**, entité absente 110 (8 %), décision fausse 35, arrêt trop tôt 5, arrêt trop tard 4. Les deux tiers
des échecs sont la base, 13 % la coupure à K, 13 % le marcheur lui-même.

**L'éditabilité du marcheur** (des questions justes du test ; le fait final — la dernière sortie de la marche — changé en mémoire : un
lien par `replace` à 0 + `accumulate` ; un événement par `set_compound_count(ancien, 0)` — la méthode ajoutée à la façade ce soir-là, il ne
pèse plus rien et n'est plus une sortie — puis `compound(parties avec la partie remplacée)` ; une date devient la même + 10 ans, une notion
devient la réponse d'une autre question du même rôle ; le marcheur est rejoué avec le modèle sauvé, puis la base remise). Première mesure,
avant `set_compound_count`, l'ancien événement restant à côté du nouveau (compte 1 contre 2) : **14 suivent, 6 restent, 0 autres** sur 20 ;
avec `set_compound_count`, les mêmes 20 : **18 suivent, 2 restent, 0 autres** ; sur **100** : **79 suivent, 14 restent, 7 autres** (liens
56 / 10 / 4, événements 23 / 4 / 3). Ce qui suit : `óskar jónasson →naissance→ 1963-06-30` → 1973-06-30, `michael thornhill
→lieu_naissance→ sydney australia` → grosvenor square london, `homi wadia epoux→epoux(conjoint) fearless nadia` → margaret ravensberg, `jake
scott enfant→pere(parent) ridley scott` → un autre père. Ce qui reste, 12 fois sur 14, est **un fait jumeau que l'édition n'a pas touché** :
la base écrit le même fait sous plusieurs graphies et l'édition n'en change qu'une — `bono →nationalite→ ireland` et `→nationalite→ irish`,
`tim sullivan →lieu_naissance→ plainfield new jersey` et `plainfield`, `diego lerman →nationalite→ argentine` et `argentina`, `gerhard vi
epoux→epoux(conjoint) margaret ravensberg` et `margaret of ravensberg` ; les 2 autres sont des chemins de coïncidence (`united kingdom
lieu→lieu(work) united states`). Les 7 « autres » : le marcheur, privé du fait, va sur un autre fait de la même personne (`albert s. rogell
→lieu_naissance→ oklahoma city` retiré → `los angeles california`, son lieu de mort ; `jacques reclus →lieu_naissance→ le fleix` → `dordogne`).

**Ce que ça décide.** La thèse tient sur ce banc : le chemin n'est plus écrit par nous, le marcheur l'apprend depuis la base et fait jeu
égal avec le programme à la main sur la mesure stricte (26,6 contre 27,6 %), mieux sur l'exact (41,3 contre 27,6 %), et 79 réponses sur
100 suivent un fait changé sans réentraînement (18 sur 20 ; les restantes tiennent à des faits jumeaux dans la base, pas au marcheur). Ce qui le borne est la base (66 % des échecs), puis la coupure à K (13 %), puis lui (13 %). La
suite du marcheur : (1) la coupure — laisser voir 128 sorties ou trier autrement que par compte ; (2) les méthodes qui manquaient à la
façade takalaya ont été ajoutées le soir même et le marcheur les emploie : `roles()` (les ids des rôles ; avant : lus par regex dans
`to_text()`, 64 Mo), `links_typed(n)` → [(rôle, cible, compte)] (avant : un `links(n, r)` par rôle ; vérifié identique sur 3 004 nœuds,
20 934 liens, et le score du modèle sauvé inchangé à la décimale : 41,31 % / 26,56 %), `set_compound_count(ev, 0)` (l'éditabilité ci-dessus)
; il manque encore l'id d'un document par son titre (`provenance` rend des ids de documents, rien ne résout « Polish-Russian War (film) »
→ 273 ; remplacé par l'article le plus fréquent dans la provenance des événements du nœud) ; (3) la décision des comparaisons (35 fausses)
et le sens « first / later » appris par la table de mots ; (4) côté ingestion, les faits jumeaux (adjectif et pays, ville et « ville,
état ») qui font qu'une édition n'en change qu'une copie. La base est figée dans `2wiki-marcheur.rkyv` (copie de la v10 : une réingestion
concurrente déplacerait les ids sous les plongements). Fichiers écrits : `dev.json.marcheur.pt`, `.marcheur.json`, `.marcheur.test.jsonl`.
Tests : `tests/test_marcheur.py`, 5 verts (sorties, départ, recherche en largeur, apprentissage + marche, décision), 80 verts sur `poc/tests`.

**La troisième campagne de l'extracteur (le soir du 25 octobre 2026) : les « sans chemin » de director, father / mother et publication
date, puis les motifs de faits faux relevés par la précision du répondeur.** Point de départ : la base v10 (couverture stricte 66,5 %,
compose 25,3 % avec le code de l'époque — 27,6 % et 418 réponses fausses avec le `compose.py` corrigé le même soir). La méthode : les
triplets manqués des quatre relations, chacun avec la phrase de son paragraphe, rejoués un par un dans la chaîne réelle (cache d'analyse,
groupes connus, règles) ; on corrige la cause la plus lourde, on réingère (105 s), on mesure.

Les causes, comptées sur les triplets manqués distincts de la v10 (director 1 831 « sans chemin », father 903, mother 357, publication date
701) :
- **Un rôle refusé par takalaya : 59 657 événements et 81 285 liens perdus.** Le rôle « temps » (`npadvmod`, « during », toute date qui
  n'est ni naissance, ni mort, ni publication) est un mot RÉSERVÉ de takalaya (`RESERVED` dans `lib.rs`, id 13, comme « polarité » et
  « aspect ») : il n'accepte qu'un mot de son vocabulaire, et chaque événement qui le portait était refusé avec « absent du vocabulaire »
  (c'était les `erreurs_evenement` du rapport d'ingestion, jamais lues). Renommé « moment » (`dates.ROLE_TEMPS`, `extraction.ROLES_*`) :
  `release{patient: the bandit buster, moment: date{valeur: 19261219}}` existe maintenant ; 228 413 → 335 188 événements, 0 refus.
  `compose.py` et `editabilite.py` lisent encore `roles["temps"]` (une ligne à changer, leurs auteurs).
- **Le titre que l'analyse ne prend pas pour le sujet : la première cause des réalisateurs sans chemin.** « Kahani Hum Sab Ki is a 1973
  … film directed by X » fait du titre un `npadvmod` ; « Say It with Sables » un `csubj` ; « Fly Away Home » un `advcl` ; « Why Does Herr
  R. Run Amok? » le sujet de « does » (et le « ? » empêchait la fusion du titre) ; « The Bloodsucker Leads the Dance » est pris pour une
  phrase dont « is » est la coordonnée ; « Night and Dawn( Spanish: La noche y el alba) » donne le sujet à l'alias ; « Lovelines » est
  lemmatisé « loveline » ; « Four's a Crowd » est coupé au « 's ». Dans tous ces cas, `propager_sujet_relatives` et les règles de dates
  cherchaient le `nsubj` de la copule et ne trouvaient rien : l'événement `direct` n'avait pas de patient, l'année pas de porteur.
  Corrigé dans `entites.py` (`_rattacher_titre_a_la_racine`, `fusionner_titre` : titre d'un mot, clitique, « ?! »).
- **Deux personnes coordonnées fusionnées en une** : « directed by Arnold Glassman, Todd McCarthy and Stuart Samuels » (la virgule est
  retirée par l'analyse) donnait le mot « arnold glassman todd mccarthy ». `fusionner_noms_propres` ne traverse plus une coordination
  entre deux noms de deux mots ou plus — mais garde les chaînes de lieux (« Del Norte, Colorado » ; « Beaverton, Oregon, United States »,
  un pays connu d'un côté).
- **Les qualificatifs fusionnés dans le nom** : « Finnish directors Pirjo Honkasalo », « Russian writer Dmitry Grigorovich », « U.S.
  President Ulysses S. Grant » (`PROFESSIONS` : nationalités et métiers) — hors du nom, dans la fusion des noms propres comme dans celle
  des groupes connus.
- **« the film » / « the album »** dans l'article d'une œuvre renvoie au titre comme « it » (`titre_est_une_oeuvre`) : « The film was
  directed by John Schlesinger », « Directed by Richard Thorpe, the film stars… » (un participe à complément d'agent est passif :
  `extraction._verbes_passifs`).
- **Un groupe connu qui avale le verbe** : « the film stars Lalita Pawar » fusionnait « film star » (ailleurs « stars » est un nom) ; la
  tête d'un groupe fusionné est maintenant un nom, et le dernier membre libre qui en est un (« the fourth and youngest child » : « child »,
  pas « youngest » — le mot de parenté disparaissait).
- **« X is a 1991 documentary film by Y »** sans verbe : nouvelle règle `regles/oeuvres.py` → `direct` / `perform` / `write` selon le mot
  d'œuvre (89 réalisateurs).
- **Publication** : l'année est reconnue quand le mot d'œuvre est dans un modifieur (« Soviet drama film adaptation », « silent film
  starring ») et quand elle est seule entre parenthèses après le titre d'une œuvre (« Mörderwerk( 1999) is Melotron's first album »).
- **Parenté** : l'auxiliaire porteur de l'attribut (« (born …) is the youngest child of » : « born » est la racine) ; la seconde personne
  coordonnée à l'apposition (« the actor Richard Harris and socialite Elizabeth Rees-Williams ») ou au verbe (« and the American actress
  Grace Kelly ») ; l'ordinal adjectif devant le titre (« George Compton, 4th Earl of Northampton ») ; l'épithète (« Edward the Elder »)
  accrochée au mot « son » ; la personne apposée au nom de parenté après un nom commun (« daughter of superstar singer Donna Summer ») ; le
  sexe lu dans la désignation (« Arnold, Duke of Guelders » → père, l'autre → mère) ; « born (in L) to Y and Z » ; « baronet », « palatine »
  comme titres.
- **Ce qui n'est pas de l'extracteur** : pour father 260 et mother 106 triplets manqués, le paragraphe du sujet n'est pas dans le jeu
  (le fait n'est écrit nulle part) ; 58 dates de publication où la preuve donne l'année (« 2012 ») et le texte la date complète (« October
  8, 2012 ») — la quantité `date{valeur: 20121008}` n'est pas `20120000`, et écrire les deux donnerait deux dates à chaque œuvre.

Les motifs de faits faux (la précision de `compose.py`, ci-dessus), traités dans la même campagne : « (1936 – December 30, 2015) » et
« 7 April 1903 – 11 August 1980 » (`detecter_dates` : l'année est à droite du mois, le jour juste à gauche ou juste à droite ; « January
25, 1881 or 1884 » : la date après « or » est une variante) ; « directed by his older brother N. T. Rama Rao » → l'agent est le nom propre
(`entites.promouvoir_appositions` : la personne apposée à un nom commun de personne prend sa place, le nom devient son apposition) ; « son
of John II, Prince of Anhalt-Zerbst » → plus de forme « john ii » seule (`parente._nom_ambigu` : un nom d'un mot ou suivi d'un numéral n'est
pas une forme d'une désignation plus longue) ; « his third wife, Hildegarde » déjà prise comme mère ne fait plus un `conjoint` avec le
titre ; « died at his home », « in a road accident », « at the age of », « World War I », « on a farm » ne sont plus des lieux
(`lieux.NON_LIEUX`) ; « Willi Forst (born Wilhelm Anton Frohs) » : le nom de naissance est un `alias`, pas un lieu, même sans date dans la
parenthèse (« Mapy Cortés (born María del Pilar Cordero) ») ; « Weston-super-Mare », « Asnières-sur-Seine » : l'interfixe entre deux noms
propres fait partie du nom (`entites.INTERFIXES`) ; la chaîne de lieux coordonnée (« in Kuh Yakhab Rural District, Dastgerdan District, …,
Iran ») est suivie jusqu'au bout par `lieux.py`.

| | v10 | finale (`2wiki-contextes.extracteur.rkyv`) |
|---|---|---|
| couverture stricte des 31 120 triplets | 66,5 % | **72,9 %** (22 687) |
| questions dont tous les triplets sont couverts | 38,1 % | 47,8 % |
| director | 68 % (2 037 sans chemin) | **80 %** (1 198) |
| publication date | 63 % (711) | **83 %** (286) |
| father / mother | 51 % (1 060) / 49 % (421) | 53 % (1 027) / 54 % (379) |
| performer / composer / inception | 26 % / 21 % / 4 % | 58 % / 34 % / 48 % |
| date of birth / death | 91 % / 82 % | 92 % / 87 % |
| compose, même `compose.py` (le corrigé du soir) | 27,6 % (3 468), 418 fausses | **34,7 %** (4 366), 539 fausses |
| événements écrits / refusés | 228 413 / 59 657 | 335 188 / 0 |

Aucune relation ne baisse sauf father entre la première et la dernière réingestion de la campagne (55 → 53 %, 1 763 → 1 697) : les 69
triplets perdus sont ceux dont la preuve de 2Wiki nomme le père par sa forme courte (« Peter I » pour « Peter I, Duke of Bourbon »,
« George II », « Siemowit IV ») — c'est la forme « carrefour » retirée pour la précision ; la décision est prise dans ce sens (un père
faux coûte plus qu'un père manquant), elle se défait en une ligne (`_nom_ambigu`). Les 539 réponses fausses contre 418 : 177 nouvelles,
51 réparées ; les nouvelles sont presque toutes des questions qui n'avaient pas de réponse (65 father, 39 director, 22 performer vides en
v10) et qui en ont maintenant une fausse par le saut suivant — un lieu de naissance faux qui existait déjà (« musical family », « sasha
fierce »), un pays au lieu d'une ville, ou une graphie longue (« władysław odonic duke of greater poland », « thomas monck mp ») que
`meme_reponse` refuse ; le taux fausses / réponses rendues est le même (10,8 % → 11,0 %). Tests : `tests/test_oeuvres.py` (11), les cas
ajoutés à `test_parente.py` et `test_dates.py` ; 83 verts sur `poc/tests`. **La suite** : les 1 041 réalisateurs encore sans chemin dont le
fait est dans le paragraphe (« a film from Island Pictures, directed by » : le participe accroché au distributeur ; « Spaceways …
black- and- white » : l'analyse casse sur les tirets) ; father 602 (« Hugh of Nesle (d. after 1305), son of » : un fragment sans verbe ;
« was the eldest son and heir-apparent of King Philip II » ; les désignations absorbant un coordonné d'un mot : « john i duke of bourbon
and marie ») ; le rôle `moment` à lire dans `compose.py`.

**Point du 25 octobre 2026, fin de soirée — où en est chaque mesure, et ce qu'elle mesure.** Trois mesures de la base et de ses
lecteurs écrits à la main (elles ne mesurent PAS le modèle) : couverture stricte **72,9 %** (base `2wiki-contextes.rkyv`, troisième
campagne de l'extracteur, dont la découverte que le rôle « temps » était un mot réservé de takalaya — 59 657 événements et 81 285 liens
refusés en silence ; renommé « moment ») ; programme à la main `compose.py` **35,0 %** (4 399 / 12 576, lecteurs sur « moment » ;
c'est la borne de ce que la base permet avec un chemin connu) ; éditabilité du programme à la main **88 / 100** (12 échecs : 7
« ambigu » — deux pères de noms incompatibles —, 4 seconds faits encore dans la base, 1 fait non relu ; les lecteurs de compose ignorent
désormais les comptes nuls, parce que takalaya garde visible un lien remis à 0, D15). **La mesure du modèle** (le marcheur, §2.4
pièce 3) : 41,3 % exact / 26,6 % strict sur le test contre 27,6 % pour le programme à la main sur les mêmes questions, éditabilité
79 / 100, sur l'ancienne base ; le réentraînement sur la nouvelle base est en cours. **Décidé par l'utilisateur** : le monde 1 (le
réseau pointe une action parmi celles que takalaya offre ; pas de génération de requête) est complété — ajouter les actions `matching`,
`closest`, `compare`, `fill`, `step` à l'ensemble fermé, retirer la béquille des titres de contexte au départ (reconnaître les entités
dans la question seule), apprendre la décision des comparaisons au lieu de l'écrire. Ingestion : les faits jumeaux (« ireland » et
« irish ») doivent devenir une graphie canonique plus des alias, pour que l'éditabilité touche le fait en une fois.

## 7.3 — Le calendrier, et les points de décision

| Phase | Durée estimée | Décision à prendre avant |
|---|---|---|
| 0 — préparer | 1 semaine | le §7.1 ; l'accès au serveur |
| 1 — finir takalaya (4 et 5 d'abord) | 1 à 2 semaines | — (l'assistant code, l'utilisateur relit) |
| 2 — pont Python | 1 semaine | avancer l'étape 10 pas 3 avant 7, 8, 9 |
| 3 — ingestion | 2 semaines | — |
| 4 — mesure de couverture | 1 semaine | — |
| 5 — générateur et répondeur sans modèle | 2 semaines | — |
| 6 — petit modèle | 3 semaines | — |
| 7 — banc d'essai | 4 à 6 semaines | — |
| 8 — 500 M | 3 à 4 semaines | selon le résultat du banc |

Soit environ cinq mois jusqu'au test final, si les phases s'enchaînent. **La phase 1 commence tout de suite et passe avant
la phase 0** ; les étapes 7, 8 et 9 de takalaya se font pendant les phases 6 et 7.
