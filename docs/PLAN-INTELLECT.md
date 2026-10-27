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
| **à répondre comme un LLM est mesuré** (questions ouvertes, sans contexte, réponse courte ; fiches §3.5.1) | **NQ-open** | 91 535 questions (train 87 925, validation 3 610), 4,7 Mo, téléchargé le 26 octobre 2026 | CC BY-SA 3.0 ✅ | de vraies questions tapées dans Google, réponses courtes trouvées dans Wikipédia anglais : le jeu « livre fermé » que GPT-3, PaLM et Llama rapportent |
| | **TriviaQA** (unfiltered, sans contexte) | 109 767 (train 87 622, validation 11 313, test 10 832 sans réponse), 38 Mo, téléchargé | Apache-2.0 ✅ (code et données, dépôt mandarjoshi90/triviaqa) | questions de quiz, réponse avec alias (« Sunset Boulevard », « Sunset Blvd. ») : le second jeu « livre fermé » des LLM |
| | **PopQA** | 14 267 questions, 5,2 Mo, téléchargé | MIT (dépôt) ; données sans licence propre ⚠️ | engendré depuis Wikidata avec la popularité (vues Wikipédia) de chaque sujet : mesure le rappel d'une base sur les entités rares, celles qu'un LLM oublie |
| | **WebQuestions** | 5 810 (train 3 778, test 2 032), 0,4 Mo, téléchargé | ⚠️ aucune licence | questions Google, réponses Freebase libellées : petit, ancien, utile pour comparer aux systèmes à base de connaissances |
| | **SimpleQuestions** | 108 442 (train 75 910, valid 10 845, test 21 687), 15 Mo après suppression des sous-graphes, téléchargé | CC BY 3.0 ✅ | une question = un triplet Freebase ; les réponses sont des identifiants `/m/…` : demande la table Freebase → Wikidata avant usage |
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

### 3.5.1 — Les jeux de référence des modèles de langue (26 octobre 2026)

**De quoi il s'agit.** Quand un article sur un modèle de langue dit « notre modèle fait 29 % sur NQ et 71 % sur TriviaQA », il parle
de jeux de questions précis : une question en anglais, une ou plusieurs réponses acceptées, pas de texte fourni avec la question (le
modèle répond « livre fermé », de mémoire), et un score = la part de questions dont la réponse produite contient une des réponses
acceptées (« exact match » après normalisation : minuscules, ponctuation et articles retirés). Notre cas est le même, à une différence
près : la mémoire est takalaya (remplie depuis Wikipédia anglais du 1er novembre 2023), pas des poids. Pour nous comparer aux LLM, il
faut donc les mêmes jeux, dans la même condition « sans contexte ». Les sept jeux ci-dessous sont ceux que demandait l'utilisateur ;
chaque fiche a été établie en lisant la page officielle, la fiche Hugging Face d'origine et les fichiers téléchargés (les champs et
les comptes sont ceux lus sur le disque, pas ceux de l'article).

Trois mots définis avant usage. **Ouvert** : la question arrive seule ; aucun paragraphe n'est donné, la réponse doit venir de la base
(ou de la mémoire du modèle). Le contraire, **avec contexte**, donne avec la question les paragraphes qui contiennent la réponse
(HotpotQA « distractor » donne 10 paragraphes dont 2 utiles). **Alias** : les autres façons d'écrire la même réponse, acceptées comme
justes (« Sunset Boulevard », « Sunset Blvd. », « West Sunset Boulevard »). Un jeu sans alias n'accepte qu'une chaîne (« yes », « Paris »).
**Réponse-titre** : une réponse qui est, lettre pour lettre, le titre d'un article de Wikipédia anglais (« Scorpio » oui, « 14 December
1972 UTC » non) ; c'est ce que notre base peut rendre par une entité, mesuré par `poc/jeux/apercu.py` (§3.5.2).

**Natural Questions, version ouverte (`nq-open`)** — Google, Kwiatkowski et al. 2019 ; version ouverte de Lee et al. 2019.
- Licence : **CC BY-SA 3.0** ✅ — fiche `google-research-datasets/nq_open` sur Hugging Face : « All of the Natural Questions data is
  released under the CC BY-SA 3.0 license » (https://huggingface.co/datasets/google-research-datasets/nq_open), même licence sur la page
  officielle https://ai.google.com/research/NaturalQuestions.
- Taille : **4,7 Mo** (deux fichiers parquet). Le jeu complet, avec les pages HTML de Wikipédia, fait 58 Go sur Hugging Face
  (`google-research-datasets/natural_questions`, 307 373 + 7 830 exemples) : on ne le prend pas.
- Comptes : train **87 925**, validation **3 610** (le test officiel est caché) ; total 91 535.
- Format : parquet, `question` (une chaîne, en minuscules, sans point d'interrogation : « when was the last time anyone was on the
  moon »), `answer` (liste de 1 à 25 chaînes : « 14 December 1972 UTC », « December 1972 »).
- Source de la réponse : les « réponses courtes » (≤ 5 mots) annotées sur la page Wikipédia anglais que Google renvoyait pour la
  question ; la version ouverte est alignée sur l'instantané Wikipédia du 20 décembre 2018 (Lee et al. 2019). Nos articles datent du
  1er novembre 2023 : les faits qui ont changé entre 2018 et 2023 (« who is the governor of X ») seront comptés faux chez nous.
- Alias : **non**. Les éléments de la liste sont les réponses de plusieurs annotateurs (une bonne réponse différente chacun : « Bobby
  Scott » et « Bob Russell » ont écrit la chanson à deux) ou des découpages différents de la même réponse ; une seule suffit.
- Ouvert : **oui**, par construction (le contexte a été retiré).

**TriviaQA (`triviaqa` = unfiltered sans contexte ; `triviaqa-rc` = rc sans contexte)** — Université de Washington, Joshi et al. 2017.
- Licence : **Apache-2.0** ✅ pour le code **et les données** — README du dépôt https://github.com/mandarjoshi90/triviaqa : « The Apache
  2.0 License applies to both the code and the data ». La page officielle (http://nlp.cs.washington.edu/triviaqa/) ajoute que
  l'université ne détient pas le droit d'auteur des questions (écrites par des sites de quiz) ni des documents. La fiche Hugging Face
  `mandarjoshi/trivia_qa` affiche « unknown » : c'est le dépôt qui fait foi.
- Taille : **38 Mo** pour `unfiltered.nocontext`, **64 Mo** pour `rc.nocontext` (parquet, Hugging Face). Les versions avec le texte des
  preuves font 2,7 Go (rc) et 3,3 Go (unfiltered) ; le miroir complet 34,8 Go : on ne les prend pas.
- Comptes : **unfiltered** train **87 622**, validation **11 313**, test **10 832** (test sans réponse : le miroir y met « <unk> ») ;
  **rc** train **138 384**, validation **17 944**, test **17 210** — dans rc, une question est répétée une fois par document de preuve
  (95 000 questions distinctes pour 173 538 lignes).
- Format : parquet, `question` (une phrase de quiz, avec indices : « Which Lloyd Webber musical premiered in the US on 10th December
  1993? »), `answer` : `value` (« Sunset Boulevard »), `aliases` (liste), `normalized_aliases`, `type` (« WikipediaEntity », « Numerical »,
  « FreeForm »…), `matched_wiki_entity_name`. `triviaqa-rc` ajoute `entity_pages.title` (les titres des pages Wikipédia de preuve).
- Source de la réponse : la réponse est celle du site de quiz ; les alias viennent des redirections et pages d'homonymie de
  Wikipédia anglais (pages récupérées en 2017 ; pas de date d'instantané publiée). Le partage **unfiltered** garde toutes les questions
  dont le moteur de recherche a trouvé une page (le réglage « livre fermé » des LLM) ; **rc** ne garde que celles où la réponse a été
  retrouvée dans une page Wikipédia ou web (le réglage « lecture »).
- Alias : **oui** (en moyenne 3 à 5 par question).
- Ouvert : **oui** dans les configurations `nocontext` que nous prenons.

**HotpotQA (`hotpotqa`)** — Yang et al. 2018.
- Licence : **CC BY-SA 4.0** ✅ — https://hotpotqa.github.io/ : « distributed under a CC BY-SA 4.0 License » ; même étiquette sur la fiche
  Hugging Face `hotpotqa/hotpot_qa`.
- Taille : **359 Mo** pour la configuration « distractor » (train + validation, parquet, Hugging Face). Les fichiers officiels (train
  535 Mo, dev distractor 44 Mo, dev fullwiki 45 Mo, test fullwiki 46 Mo) sont sur curtis.ml.cmu.edu, qui ne répondait pas le 26 octobre
  2026 : on a pris le miroir Hugging Face, qui contient les mêmes exemples.
- Comptes : train **90 447**, validation **7 405** (distractor) ; la configuration « fullwiki » a les mêmes plus un test de 7 405 sans
  réponse.
- Format : parquet, `id`, `question`, `answer` (une chaîne), `type` (« bridge » : A → B → réponse ; « comparison » : « Were Scott Derrickson
  and Ed Wood of the same nationality? » → « yes »), `level` (easy / medium / hard), `supporting_facts` (titres et numéros de phrases),
  `context` (10 paragraphes : titre + phrases).
- Source de la réponse : les premiers paragraphes de Wikipédia anglais, instantané du **1er octobre 2017** ; réponse écrite par un
  annotateur en lisant deux paragraphes.
- Alias : **non** (une seule chaîne) ; un quart environ des réponses sont « yes » / « no ».
- Ouvert : **les deux**. « distractor » fournit les 10 paragraphes ; « fullwiki » pose la même question sans paragraphe (il faut les
  retrouver dans tout Wikipédia) : c'est ce réglage qui correspond à notre cas — on ignore la colonne `context`.

**MuSiQue (`musique`)** — Trivedi et al. 2022.
- Licence : **CC BY 4.0** ✅ — https://github.com/StonyBrookNLP/musique : « distributed under a CC BY 4.0 License » (fichier LICENSE
  CC-BY-4.0 du dépôt). Le miroir Hugging Face `dgslibisey/MuSiQue` ne porte pas d'étiquette.
- Taille : **271 Mo** (deux fichiers jsonl : MuSiQue-Ans train et dev). Le zip officiel est sur Google Drive (pas d'adresse HTTP stable,
  pas de reprise) : on a pris le miroir.
- Comptes : MuSiQue-Ans train **19 938**, dev **2 417** (le test de 2 459 est sans réponse, absent du miroir). D'après l'article,
  MuSiQue-Full (avec les questions sans réponse) fait 39 876 / 4 834 / 4 918 ; non téléchargé.
- Format : jsonl, `question`, `answer`, `answer_aliases` (liste, souvent vide), `question_decomposition` (2 à 4 sous-questions avec leur
  réponse : « Who is the spouse of the Green performer? » → « Green » est de Steve Hillage → sa compagne est Miquette Giraudy),
  `paragraphs` (20, dont 2 à 4 de preuve), `answerable`.
- Source de la réponse : les paragraphes de HotpotQA, 2WikiMultihopQA et Zero-shot RE, donc Wikipédia anglais (2017 à 2020 selon la
  source).
- Alias : **oui**, mais rares (la liste `answer_aliases` est vide pour la plupart des questions).
- Ouvert : **non par défaut** (20 paragraphes fournis) ; se joue en ouvert en ignorant `paragraphs`, comme HotpotQA.

**WebQuestions (`webquestions`) et WebQuestionsSP (non téléchargé)** — Berant et al. 2013 (Stanford) ; Yih et al. 2016 (Microsoft).
- Licence : **⚠️ aucune licence explicite** pour les deux. Fiche Hugging Face `stanfordnlp/web_questions` : « unknown » ; la page SEMPRE
  de Stanford (https://nlp.stanford.edu/software/sempre/) ne répondait pas le 26 octobre 2026. WebQSP : page de téléchargement
  https://www.microsoft.com/en-us/download/details.aspx?id=52763, aucune licence nommée, seulement les conditions d'utilisation
  générales de Microsoft ; le ReadMe demande de citer l'article. Usage interne pour mesurer ; pas de redistribution.
- Taille : WebQuestions **0,4 Mo** (parquet) ; WebQSP 4,2 Mo (zip, lien de téléchargement dynamique sur microsoft.com, pas d'adresse
  fixe : pas mis au catalogue).
- Comptes : WebQuestions train **3 778**, test **2 032** ; WebQSP **4 737** questions avec leur requête SPARQL complète (train 3 098,
  test 1 639) plus 1 073 partiellement annotées.
- Format : WebQuestions : `url` (page Freebase du sujet), `question` (« what does jamaican people speak? »), `answers` (liste de libellés
  Freebase : « Jamaican Creole English Language », « Jamaican English » — plusieurs valeurs = une réponse à plusieurs éléments, pas des
  alias). WebQSP : JSON avec `RawQuestion`, `Parses` (SPARQL, entité sujet, réponses en identifiants Freebase `m/…` + libellé).
- Source de la réponse : **Freebase** (base fermée en 2016), libellée par des annotateurs Mechanical Turk. Les entités Freebase se
  convertissent en Wikidata par la table publiée par Google (`fb2w`).
- Alias : **non**.
- Ouvert : **oui**.

**PopQA (`popqa`)** — Mallen et al. 2023 (« When Not to Trust Language Models »).
- Licence : **MIT pour le dépôt** https://github.com/AlexTMallen/adaptive-retrieval ; **aucune licence propre aux données** ⚠️ (ni dans le
  dépôt, ni sur la fiche Hugging Face `akariasai/PopQA`). Les réponses et alias sont des libellés Wikidata (CC0).
- Taille : **5,2 Mo** (un seul fichier `test.tsv`).
- Comptes : **14 267** questions, un seul partage (le jeu sert à évaluer, pas à entraîner).
- Format : TSV, `subj`, `prop` (16 relations : occupation, place of birth, genre, father, country, producer, director, capital of,
  screenwriter, composer, color, religion, sport, author, mother, capital), `obj`, `s_uri` / `o_uri` (Wikidata), `s_wiki_title` /
  `o_wiki_title` (**les titres Wikipédia du sujet et de la réponse**), `s_pop` / `o_pop` (vues mensuelles de la page Wikipédia), `question`
  (gabarit : « What is George Rankin's occupation? »), `possible_answers` (liste JSON : libellé + alias Wikidata).
- Source de la réponse : **Wikidata** (triplets), avec la popularité tirée de Wikipédia. Le but du jeu : montrer que les LLM ratent les
  entités à peu de vues (s_pop < 1 000) ; une base n'a pas ce défaut si l'article existe — c'est exactement ce que nous voulons mesurer.
- Alias : **oui** (`possible_answers`).
- Ouvert : **oui**.

**SimpleQuestions (`simplequestions`)** — Facebook, Bordes et al. 2015.
- Licence : **CC BY 3.0** ✅ — fichier `LICENSE.txt` dans l'archive (« Copyright (c) 2015-present, Facebook, Inc. … Attribution 3.0
  Unported ») et README : « This data set is released under a Creative Commons v3.0 license ». Archive officielle :
  https://www.dropbox.com/s/tohrsllcfy7rch4/SimpleQuestions_v2.tgz?dl=1 (423 Mo).
- Taille : **15 Mo** une fois extraite et débarrassée des sous-graphes Freebase FB2M (0,9 Go) et FB5M (2,4 Go), des triplets
  d'identifiants sans libellé (clé `supprimer` du catalogue).
- Comptes : train **75 910**, valid **10 845**, test **21 687** ; total 108 442.
- Format : texte tabulé, 4 colonnes : sujet (`www.freebase.com/m/04whkz5`), relation (`www.freebase.com/book/written_work/subjects`),
  objet (`www.freebase.com/m/01cj3p`), question (« what is the book e about »).
- Source de la réponse : **Freebase**, identifiants seulement. Sans la table Freebase → Wikidata → titre Wikipédia, aucune réponse
  n'est comparable à un texte : la mesure des réponses-titres vaut 0 par construction. La version Wikidata (askplatypus ; dépôt
  injoignable le 26 octobre 2026, miroir `rvashurin/wikidata_simplequestions`, 7 Mo, identifiants Q…) a le même défaut.
- Alias : **non**.
- Ouvert : **oui**.

**Synthèse** (ce qui précède, en une ligne par jeu ; « téléchargé » = dans `poc/data/jeux/<nom>/` avec son `MANIFEST.json`, vérifié par
`verifier.py` le 26 octobre 2026) :

| Jeu (nom au catalogue) | Licence | Sur le disque | Questions (train / validation / test) | Ouvert | Alias | Réponse tirée de |
|---|---|---|---|---|---|---|
| NQ-open (`nq-open`) | CC BY-SA 3.0 ✅ | 4,7 Mo | 87 925 / 3 610 / — | oui | non (réponses de plusieurs annotateurs) | Wikipédia anglais (20 déc. 2018) |
| TriviaQA unfiltered (`triviaqa`) | Apache-2.0 ✅ | 38 Mo | 87 622 / 11 313 / 10 832 sans réponse | oui | oui | sites de quiz ; alias Wikipédia (2017) |
| TriviaQA rc (`triviaqa-rc`) | Apache-2.0 ✅ | 64 Mo | 138 384 / 17 944 / 17 210 sans réponse (lignes) | oui | oui | idem, réponse retrouvée dans une page |
| PopQA (`popqa`) | MIT dépôt, données sans licence ⚠️ | 5,2 Mo | — / — / 14 267 | oui | oui | Wikidata, popularité Wikipédia |
| HotpotQA distractor (`hotpotqa`) | CC BY-SA 4.0 ✅ | 359 Mo | 90 447 / 7 405 / — | non (10 paragraphes) ; oui en ignorant `context` | non | Wikipédia anglais (1er oct. 2017) |
| MuSiQue-Ans (`musique`) | CC BY 4.0 ✅ | 271 Mo | 19 938 / 2 417 / — | non (20 paragraphes) ; oui en ignorant `paragraphs` | oui, rares | Wikipédia anglais via HotpotQA, 2Wiki, Zero-shot RE |
| WebQuestions (`webquestions`) | aucune ⚠️ | 0,4 Mo | 3 778 / — / 2 032 | oui | non | Freebase (libellés) |
| WebQSP (non téléchargé) | aucune ⚠️ | 4,2 Mo | 3 098 / — / 1 639 | oui | non | Freebase (identifiants + libellés, SPARQL) |
| SimpleQuestions (`simplequestions`) | CC BY 3.0 ✅ | 15 Mo | 75 910 / 10 845 / 21 687 | oui | non | Freebase (identifiants seulement) |

**Lequel est le plus proche de notre cas** (ouvert, Wikipédia anglais, factuel, réponse courte) — l'ordre, et pourquoi :

1. **NQ-open.** Les quatre critères sont remplis par construction : la question est seule ; la réponse a été lue dans un article de
   Wikipédia anglais ; elle fait au plus 5 mots. Les questions sont de vraies questions d'utilisateurs, donc la distribution des sujets
   est celle qu'un vrai usage produirait, pas celle d'un gabarit. C'est le jeu « livre fermé » que les articles de LLM rapportent le
   plus (GPT-3 : 29,9 % ; PaLM 540B : 39,6 %, en exact match). Deux limites : pas d'alias (une réponse écrite autrement qu'un annotateur
   compte faux), et un décalage de cinq ans entre son Wikipédia (2018) et le nôtre (2023).
2. **TriviaQA unfiltered.** Ouvert, réponse courte, **avec alias** — c'est la seule des trois à les donner, et c'est ce qui rend la mesure
   honnête quand notre base rend « Sunset Blvd. ». Les réponses sont à 90 % des entités (type « WikipediaEntity »), donc des titres
   potentiels. Limite : la réponse vient d'un site de quiz, pas de Wikipédia ; une partie des questions porte sur des faits que
   Wikipédia n'écrit pas (« What star sign is Jamie Lee Curtis? » : la date de naissance y est, le signe non — il faut un calcul). Les
   LLM le rapportent autant que NQ (GPT-3 : 71,2 %).
3. **PopQA.** Ouvert, réponse courte, alias, et **la popularité de chaque sujet** : on peut tracer notre justesse par tranche de vues
   (10–100, 100–1 000, …) et la comparer aux courbes publiées pour les LLM, qui s'effondrent sous 1 000 vues. Les colonnes
   `s_wiki_title` et `o_wiki_title` donnent directement l'article de départ et l'article d'arrivée : la question devient un chemin
   vérifiable dans takalaya (sujet → relation → objet), comme pour 2Wiki. Limite : 16 relations et des questions de gabarit (« What is
   X's occupation? »), donc rien sur la variété de la langue ; et pas de licence propre aux données.

   Puis, à distance : **HotpotQA** et **MuSiQue** (Wikipédia, réponses courtes, mais conçus avec contexte ; en ouvert, ce sont des jeux
   de parcours à plusieurs pas, comme 2Wiki, pas des jeux de rappel — HotpotQA sans alias et avec un quart de « yes / no ») ;
   **WebQuestions** (ouvert et court, mais 5 810 questions, Freebase, sans licence) ; **SimpleQuestions** et **WebQSP** (réponses en
   identifiants Freebase : inutilisables avant une conversion Freebase → Wikidata → titre).


### 3.5.2 — La part des réponses qui sont des titres d'articles (`poc/jeux/apercu.py`, 26 octobre 2026)

**La mesure.** Notre base répond par une entité, et une entité y naît d'un article de Wikipédia anglais, désigné par son titre. Si la
réponse attendue d'une question est, lettre pour lettre, un titre d'article (« Andorra », « Nicolas Cage », « Qin dynasty »), la base
peut en théorie la rendre en désignant cet article ; si la réponse attendue n'est le titre de rien (« 10 episodes », « May 20, 1902 »,
« five decades », « the Cambrian explosion » — l'article s'appelle « Cambrian explosion »), il faudra autre chose qu'une entité : un
nombre, une date, un rendu en mots. La part de questions dont **au moins une réponse acceptée** est un titre est donc le **plafond** de
ce qu'un répondeur « par entité-titre » peut atteindre sur ce jeu, pas ce que takalaya rend aujourd'hui. Le script charge les
6 407 814 titres de `poc/data/corpus/wikipedia.titres.txt` (instantané du 1er novembre 2023) dans un ensemble, lit chaque jeu avec un
lecteur propre à son format, et compte par partage. Deux colonnes : **titre exact** (la chaîne telle quelle) et **à la casse près**
(« sunset boulevard » compte). Les réponses « yes » / « no » sont comptées à part et exclues des titres : les articles « Yes » et « No »
existent et gonflaient la colonne « casse » de 2Wiki de 36 % à 69 %. Les lignes de test sans réponse (TriviaQA, 2Wiki) sont hors du
dénominateur.

| Jeu | Questions avec réponse | yes / no | Réponse = titre exact | À la casse près |
|---|---|---|---|---|
| TriviaQA rc (`triviaqa-rc`) | 156 328 | 0 | **75,4 %** | 77,6 % |
| PopQA (`popqa`) | 14 267 | 0 | **73,0 %** | 87,2 % |
| TriviaQA unfiltered (`triviaqa`) | 98 935 | 0 | **69,2 %** | 71,2 % |
| WebQuestions (`webquestions`) | 5 810 | 0 | **64,6 %** | 67,0 % |
| MuSiQue-Ans (`musique`) | 22 355 | 0 | **44,4 %** | 46,1 % |
| HotpotQA (`hotpotqa`) | 97 852 | 6,1 % | **42,0 %** | 45,3 % |
| NQ-open (`nq-open`) | 91 535 | 0 | **40,6 %** | 44,4 % |
| 2WikiMultihopQA (`2wiki`) | 180 030 | 32,7 % | **30,5 %** | 36,3 % |
| SimpleQuestions (`simplequestions`) | 108 442 | 0 | 0 (identifiants Freebase) | 0 |

**Ce que ça dit.**
- **TriviaQA et PopQA sont des jeux d'entités** : 7 réponses sur 10 sont un article. Sur TriviaQA, les alias font le travail (la
  réponse « Connecticut » vient avec 40 écritures, dont le titre) ; sur PopQA, l'écart entre 73 % et 87 % vient des libellés Wikidata en
  minuscules (« politician », « horror film ») alors que l'article s'écrit « Politician », « Horror film » : la comparaison devra ignorer la
  casse, ou passer par `o_wiki_title`, qui donne directement le titre.
- **NQ-open est à 41 %** : les vraies questions demandent pour moitié un nombre, une date, un épisode, une expression (« 10 episodes »,
  « September 2016 », « Rubber Room »). C'est le jeu le plus proche de notre cas, et c'est aussi celui qui montre que l'entité-titre ne
  suffit pas : la moitié des réponses attendues demande le rendu d'une **valeur** (date, nombre, chaîne) portée par un lien de la base,
  pas la désignation d'un article. Ce point rejoint le § 7.4 (dates mal découpées) et le § 8.
- **2Wiki est à 31 % hors yes/no** parce que ses réponses sont souvent des nationalités ou des dates (« Polish », « American »,
  « November 12, 1972 ») et qu'un tiers des questions sont des comparaisons à réponse « yes » / « no ». Son plafond par entité est le plus
  bas des jeux Wikipédia : les 30 % de couverture stricte du § 7.4 se lisent à cette aune.
- **HotpotQA et MuSiQue (42 et 44 %)** : réponses mêlées (entités, nombres, durées : « five decades », « one »), avec 6 % de yes/no
  pour HotpotQA. Leur valeur est le parcours à plusieurs pas, pas le rappel.
- **SimpleQuestions reste à 0 tant qu'on n'a pas la table Freebase → Wikidata** (`fb2w`, publiée par Google, ~2,4 M lignes) puis
  Wikidata → titre Wikipédia (les liens de site du dump). À faire seulement si ce jeu entre dans une mesure.

**Conséquence pour les mesures (§4.2).** Le banc « livre fermé » prend **NQ-open (validation, 3 610)**, **TriviaQA unfiltered
(validation, 11 313)** et **PopQA (14 267, par tranche de `s_pop`)**, avec la règle de score des LLM (exact match normalisé sur une des
réponses acceptées), et rapporte à côté la part de réponses-titres de chaque jeu, pour lire le score contre son plafond.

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
entités de la question — soit les titres du contexte de 2Wiki présents dans la question, la béquille ; soit, depuis `intellect/depart.py`,
la question seule — résolus en notions par le `Resolveur` de `couverture.py`) et les plongements (`plongements.py`, ~100 000 notions à ≥ 3
liens, 5 s sur la carte). Les actions offertes à un nœud, sans règle : chaque lien de profil `→rôle→ cible` (`links_typed`, 71 rôles par
`roles()` ; un lien à compte 0 n'est pas une sortie — la façade garde les comptes nuls visibles, D15, c'est le marcheur qui les ignore) et
chaque événement où le nœud est **partie** (pas seulement la tête ; un événement à `compound_count` 0 n'est pas une sortie) → chacune des
autres parties avec son rôle ; plus « répondre ici » ; pour une question à deux entités, une marche par entité puis un pas de décision à
quatre actions (`entite_1`, `entite_2`, `oui`, `non`). H = 4 pas. Le réseau : 6,17 M de paramètres (d = 256 ; deux couches d'attention sur
[l'état, les 32 mots de la question en plongements + une table hachée apprise de 8 192 cases, l'historique des rôles et verbes suivis, la
relation en cours de choix] ; deux couches de décodeur où les actions regardent cette mémoire ; un score par action).

**Les démonstrations viennent de la base, pas d'une règle** : une recherche en largeur sur les mêmes sorties, de l'entité à la réponse (le
but : la même comparaison que `meme_reponse` — une date par sa valeur, un pays par son nom canonique — et, depuis la base à alias, le
nœud OU l'un de ses alias dans les deux sens) ; pour une comparaison, le sous-but de chaque marche est lu dans les preuves de 2Wiki
(`evidences`) et la bonne décision est l'entité dont le titre est la réponse. Les chemins de 3 et 4 pas sont presque tous des coïncidences
par des hubs (`→conjonction→`, `→possession→`, « film » à 17 613 sorties) : les démonstrations d'imitation sont les chemins ≤ 2 et **la
borne se lit à ≤ 2 pas**. Les chemins fréquents (un événement traversé = un pas) : compositional `patient→agent(direct) ·
→lieu_naissance→` 251, `· →nationalite→` 152, `· patient→lieu(bear)` 88 ; inference `enfant→pere(parent) · enfant→pere(parent)` 75 ;
comparison `→naissance→ ‖ →naissance→` 527, `→publication→ ‖ →publication→` 387, `→pays→ ‖ →pays→` 250 ; bridge `patient→agent(direct) ·
→naissance→` des deux côtés 509. Entraînement : imitation (moins le log de la probabilité totale des bonnes sorties) puis REINFORCE
(récompense 1 si le texte d'arrêt est la réponse, −0,02 par pas, ligne de base mobile, perte d'imitation mêlée) ; test = 2 474 questions
(20 % par crc32 du texte) ; le marcheur part de l'entité, marche seul, s'arrête. **Lire les comparaisons avec prudence** : tirer l'entité au
sort donne 50 % ; la mesure **« fondée »** (juste ET chaque marche arrêtée sur le but de sa démonstration) est celle qui compte.

**Deux bases, les mêmes réglages (mode plat, K = 64, 12 époques + 6 de REINFORCE)** — la v10 (`2wiki-contextes.rkyv`, couverture stricte
66,5 %) puis la base de la troisième campagne de l'extracteur (`2wiki-contextes.extracteur.rkyv`, couverture 72,9 % ; le rôle « temps »
était un mot réservé et tous les événements qui le portaient étaient refusés, il s'appelle « moment ») :

| mesure (test, 2 474 questions) | base v10 | base extracteur |
|---|---|---|
| borne : un chemin ≤ 2 pas existe | 37,0 % | **47,8 %** |
| marcheur, réponses exactes · fondées | 41,3 % · 26,6 % | **46,0 % · 32,5 %** |
| compose (le programme à la main) sur les mêmes questions | 27,6 % | 34,7 % |
| compositional : marcheur exact (fondées) · compose | 17,5 (15,3) · 12,3 | 23,4 (19,9) · 16,1 |
| inference | 12,1 (9,0) · 6,2 | 11,5 (6,5) · 11,8 |
| comparison | 74,2 (47,3) · 54,1 | 77,3 (56,4) · 62,0 |
| bridge_comparison | 66,7 (35,3) · 39,8 | 73,8 (45,0) · 53,0 |
| échecs : base (sans chemin + coïncidences) · hors des K · le marcheur | 66 % · 13 % · 13 % | 55 % · 19 % · 20 % |
| éditabilité sur 100 (suivent / restent / autres) | 79 / 14 / 7 | 84 / 11 / 5 |

Quand la couverture monte de 10,8 points, le marcheur la suit sans qu'on écrive une ligne (exact +4,7, fondées +5,9), mais moins vite que
compose (+7,1) : la part des échecs due au marcheur passe de 13 % à 20 %, celle de la coupure à K de 13 % à 19 % — avec plus de faits par
nœud, 64 sorties en cachent davantage.

**Le monde 1 complété (décision de l'utilisateur, le soir du 25 octobre) : quatre changements, chacun mesuré seul** contre 46,0 / 32,5 /
borne 47,8 sur la base extracteur, mêmes réglages (12 + 6 époques) :

| changement | borne ≤ 2 | exact | fondées | ce qui bouge dans les échecs | éditabilité |
|---|---|---|---|---|---|
| référence (plat, K = 64) | 47,8 % | 46,0 % | 32,5 % | sans chemin 475 · hors K 256 · mauvais pas 232 · décision 28 | 84 / 11 / 5 |
| 1. `matching` à deux niveaux (la relation, puis la cible) | **59,1 %** | 47,0 % | **33,8 %** | **hors K 256 → 76** ; mauvais pas 232 → 372 ; sans chemin 475 → 544 | 79 / 17 / 4 |
| 2. sauts `closest` + `step` (≤ 8 cibles chacun) | 50,5 % | 46,9 % | 33,1 % | sans chemin 475 → 474 ; 446 questions sur 12 576 gagnent un chemin par saut, presque aucune n'est convertie | 72 / 17 / 11 |
| 3. décision apprise (même id, alias, signe, plongements ; rien de compose) | 47,8 % | 47,3 % | 32,6 % | décision fausse 28 → 28 | 83 / 11 / 6 |
| 1 + 2 + 3, 20 époques | 63,4 % | 46,4 % | 33,7 % | hors K 54 · mauvais pas 439 · sans chemin 536 | 68 / 21 / 11 |

Ce que chaque changement dit. **(1)** La relation d'abord lève la coupure : à un pas, le réseau voit en moyenne 11,4 relations (contre 64
sorties mélangées) puis 3,3 cibles au second niveau ; la borne gagne 11 points et « hors des K » tombe de 256 à 76. Mais le réseau ne
convertit pas encore cette borne : la perte d'imitation est à 0,648 après 12 époques (0,183 en mode plat) et « mauvais pas » monte de 232 à
372 — deux choix par pas, c'est deux fois plus d'occasions de se tromper, et le second niveau est rarement exercé (3,3 cibles). « Sans
chemin » monte aussi (475 → 544) : le budget de la recherche en largeur (400 000 arcs) est atteint plus souvent quand chaque relation d'un
hub garde 64 cibles — c'est la mesure qui perd, pas la base. **(2)** Les sauts ne servent presque à rien : 446 questions (3,5 %) gagnent un
chemin par `closest` / `step` dans les démonstrations, mais au test « pas de chemin dans la base » ne bouge pas (475 → 474) — l'action est
gardée dans l'ensemble, elle ne convertit pas 1 % des questions sans chemin direct. **(3)** La décision sans compose fait exactement aussi
bien (28 décisions fausses dans les deux cas) : l'égalité des pays par table n'apportait rien que le même id, l'alias et les plongements ne
donnent pas. **(1+2+3)** à 20 époques : la perte baisse encore à chaque époque (1,143 → 0,674 à 12 → 0,580 à 20, ~0,01 par époque), le
réseau est sous-entraîné pour le choix à deux niveaux ; l'exact ne gagne pas (46,4 %), les fondées un peu (33,7 %).

**La base à graphies canoniques (`2wiki-contextes.extracteur2.rkyv` : ≈ 88 000 faits jumeaux retirés, 31 914 liens `alias` — « ireland
→alias→ irish » —, 1 997 liens `dans` — « plainfield new jersey →dans→ new jersey » ; figée en `2wiki-marcheur2.rkyv`), tout activé (1 + 2 +
3, 20 époques)** : un alias ne coûte pas un pas (le but est atteint par le nœud ou l'un de ses alias, dans les deux sens, dans la recherche
en largeur comme à l'évaluation ; `dans` est un lien ordinaire). Borne ≤ 2 : **65,4 %** sur les 12 576 (compositional 52,0 %, inference
31,1 %, comparison 88,0 %, bridge 85,1 % ; hors des K 341, sans chemin 2 595, par saut 601), 64,9 % sur le test. Test : **exact 47,5 %**
(46,7 % sans compter les alias du nœud d'arrêt), **fondées 35,0 %**, compose 34,4 % ; par type : comparison 79,7 (56,8) · compose 62,0 ·
borne 88,8 ; bridge 76,7 (52,3) · 53,5 · 87,3 ; compositional 22,5 (20,6) · 15,5 · 49,8 ; inference 17,0 (10,8) · 10,2 · 29,7. Échecs
(1 298) : sans chemin 496, **mauvais pas 439 (34 %)**, coïncidence 3–4 pas 163, entité absente 75, hors des K 57, arrêt trop tôt 23,
décision fausse 22, arrêt trop tard 20. 13,1 relations offertes par pas, 3,5 cibles au second niveau ; 82 653 pas de démonstration ;
imitation 1 045 s + REINFORCE sur la RTX 5070 Ti ; la perte baisse encore à l'époque 20 (0,611). **Les alias bruités** : « john coleman
→alias→ ireland », « king ireland →alias→ ireland » sont dans la base ; compter juste par alias dans les deux sens ajoute 0,8 point
(46,7 → 47,5), à relire côté ingestion. **Éditabilité sur 100 : 91 suivent, 1 reste, 8 autres** (était 84 / 11 / 5 sur la base
extracteur, 68 / 21 / 11 avec tout activé) : les « restent » dus aux faits jumeaux (« dutch » à côté de « netherlands », « hollywood » à
côté de « hollywood california ») ont disparu ; le seul qui reste (`diego lerman →nationalite→ argentina` retiré → « buenos aires
argentina », son lieu de naissance) et les 8 « autres » sont un autre fait de la même personne (`alejandra guzmán enfant→pere(parent)
enrique guzmán` retiré → `silvia pinal`, sa mère).

**Le départ sans la béquille** (`intellect/depart.py::entites_de_la_question`, la question seule, option `--depart question`) : sur les
2 474 questions de test, **exact 47,5 % (strict 46,7 %), fondées 35,0 %, refus 74** — les mêmes chiffres qu'avec les titres du contexte (4
questions ont des entités différentes, 2 474 questions résolues en 24 s). C'est la mesure honnête, et elle ne coûte rien.

**Ce que ça décide.** La thèse tient : le chemin n'est plus écrit, le marcheur l'apprend depuis la base, fait mieux que le programme à la
main en exact (47,5 contre 34,4 %) et en fondé (35,0 contre 34,4 %), 91 réponses sur 100 suivent un fait changé sans réentraînement, et il
part de la question seule. Ce qui le borne maintenant : la base (sans chemin + coïncidences : 51 % des échecs), puis **lui-même (mauvais
pas 34 %)** — le choix à deux niveaux est sous-entraîné (la perte baisse encore) : la suite est plus d'époques et un lot plus grand, pas une
autre architecture ; la coupure à K n'est plus que 4 % des échecs. Les sauts `closest` / `step` restent dans l'ensemble d'actions mais ne
rapportent rien de mesurable. Façade : `roles()`, `links_typed`, `set_compound_count` employés ; il manque encore l'id d'un document par son
titre. Fichiers : `dev.json.marcheur.tout2.{pt,json,test.jsonl,test.question.jsonl}` (base extracteur2, tout activé) ; `.relations`, `.sauts`,
`.decision`, `.tout` (les quatre changements seuls et ensemble sur la base extracteur) ; `.v10.*` (la première base) ; les démonstrations en
cache `dev.json.marcheur.demos.<mode>[.sauts].jsonl`. Tests : `tests/test_marcheur.py`, 6 verts (sorties, départ, recherche en largeur,
apprentissage + marche, décision, relations + sauts + décision apprise), 93 verts sur `poc/tests`.

**Au plateau de validation, et la largeur du réseau (la nuit du 25 au 26 octobre 2026 ; base extracteur2, tout activé, départ sur la
question seule — la seule mesure rapportée désormais).** Trois parts par crc32 du texte : test = exactement les 2 474 questions de
`au_test` (crc32 % 5 == 0), validation = 10 % (crc32 % 10 == 1, 1 263 questions), entraînement = 70 % (8 839 questions, 71 668 pas de
démonstration) ; l'arrêt se décide sur les fondées de validation (patience 5 époques), jamais sur le test ; le pas d'apprentissage est divisé
par 2 quand la validation stagne 2 époques (`ReduceLROnPlateau`) ; lot 512 ; le meilleur état par la validation est rejoué sur le test.
Le renforcement (REINFORCE, 8 époques, lot 96 questions, pas d'apprentissage ÷ 3) vient après le plateau et garde lui aussi le meilleur
état de validation : il est **mesuré seul** (test avant / après).

| réseau | plateau (époque) | validation fondées | test après imitation seule : exact (strict) · fondées | test après renforcement : exact (strict) · fondées | éditabilité /100 | carte |
|---|---|---|---|---|---|---|
| d = 256, 2 couches (6,2 M) | 8 | 37,9 % | 44,8 (44,2) · 34,7 | **47,0 (46,6) · 34,6** | **98 / 0 / 2** | 3,6 Go |
| d = 512, 2 couches (19,9 M) | 12 | 38,4 % | **46,1 (45,5) · 35,0** | (voir la ligne suivante, relancé) | — | 7,1 Go |
| d = 256, 4 couches (9,9 M) | 9 | 37,8 % | 45,6 (45,2) · 34,1 | 46,7 (46,2) · 34,7 | 97 / 0 / 3 | 6,6 Go |

La courbe (d = 256, 2 couches) : perte 1,570 → 1,038 → 0,944 → 0,907 → 0,881 → 0,859 → 0,837 → 0,816 (époque 8, le meilleur) → … →
0,708 (époque 14) ; fondées de validation 17,0 → 25,7 → 26,5 → 25,9 → 27,7 → 28,7 → 36,2 → 36,6 → **37,8** (époque 9 du premier passage ;
37,9 à l'époque 8 du second) puis 37,3 · 34,0 · 37,4 · 33,1 · 35,6 : la perte d'entraînement baisse encore quand la validation plafonne —
le réseau commence à apprendre les démonstrations par cœur, les 12 à 20 époques fixes d'avant étaient trop. Le plateau est à **53 % de la
borne** (34,7 / 64,9) : élargir (d = 512) ou approfondir (4 couches) ne déplace pas le plateau (35,0 et 34,1 fondées sur le test : le
bruit), seul le point d'arrêt change (époque 12 contre 8). Le renforcement après le plateau : +0,7 point de fondées sur la validation
(37,9 → 38,6), sur le test **exact +2,2 (44,8 → 47,0), fondées −0,1** — il règle la décision des comparaisons (la part « exact » qui n'est
pas « fondée »), pas la marche. Compose sur les mêmes questions : 34,4 %. Les échecs (d = 256, après renforcement, 1 311) : sans chemin
491, **mauvais pas 436 (33 %)**, coïncidence 3–4 pas 161, entité absente 74, hors des K 60, décision fausse 53, arrêt trop tard 17. Par type :
comparison 76,4 (54,8) · compose 62,0 ; bridge 78,5 (53,2) · 53,5 ; compositional 23,0 (20,9) · 15,5 ; inference 13,9 (8,4) · 10,2.
**L'éditabilité monte à 98 / 100** (0 restent) : les seuls « autres » sont un autre fait de la même personne.

**Le rendement de la carte.** Pendant ces entraînements, la carte était à 14 % d'utilisation : l'époque était bornée par Python
(`np.stack` + transfert de chaque lot, à chaque époque). Corrigé : tous les exemples sont empilés une fois en tenseurs résidents sur la carte
(float16 pour les gros tableaux : 71 668 pas ≈ 3,4 Go pour les actions), un lot = une permutation d'indices et une conversion float16 →
float32 sur la carte. Mesuré sur un essai de 3 924 pas : l'époque passe de ≈ 5 s à **1 s** ; sur les 71 668 pas, l'époque de calcul pur
descend à quelques secondes et c'est la **validation** (la marche de 1 263 questions, en Python) qui devient le coût fixe par époque. Le
profil d'une époque et de l'épreuve est dans TensorBoard (`poc/data/journaux/marcheur/<run>`, serveur sur le port 6006 : perte, fondées et
exact de validation, pas d'apprentissage, temps par époque, mémoire de la carte, `eta_minutes`, récompense du renforcement) et dans le
`.json` du run : pendant l'imitation, **aucun appel takalaya** (les tenseurs sont prêts) ; à l'épreuve, par question, le temps se répartit
en appels takalaya (les sorties d'un nœud hors cache), encodage Python des états, calcul sur la carte — les chiffres du run final sont donnés
avec l'étape grande base ci-dessous. Deux entraînements en parallèle sur la carte faisaient déborder la mémoire au renforcement (REINFORCE
garde le graphe de toutes les marches du lot : 256 questions → 7,4 Go par processus) : un seul entraînement à la fois, lot de renforcement
96, et le modèle d'imitation est sauvé avant le renforcement.

**La quatrième campagne de l'extracteur (la nuit du 25 au 26 octobre 2026) : une graphie par fait, les autres en `alias`.** Point de
départ : la base canonique de la troisième campagne (couverture stricte 72,9 %, compose 35,0 % — 4 399 — avec 548 réponses fausses, lecteurs
passés à « moment »). Le mal : l'ingestion écrivait le même fait sous plusieurs graphies — `bono →nationalite→ ireland` ET `→nationalite→
irish` (et `america`, `u.s.` pour les États-Unis) ; `tim sullivan →lieu_naissance→ plainfield new jersey` ET `→ plainfield` ET `→ new
jersey` ; un parent sous six graphies (« king edward iv of england », « edward iv », …) en six événements `parent`. Le test d'éditabilité du
marcheur ratait 11 / 100 pour cela (on modifie un jumeau, l'autre répond encore). Décidé et fait :
- **le pays en nom de pays** (`lieux._liens_pays`) : `X →nationalite→ ireland`, et `ireland →alias→ irish` ; pour les États-Unis
  `united states →alias→ american | america | u.s.` ; « u.s. » et « usa » sont des pays ;
- **le lieu le plus précis en chaîne entière** (`lieux._liens_lieu`) : `X →lieu_naissance→ plainfield new jersey`, `plainfield new jersey
  →alias→ plainfield` (la même ville écrite court), `plainfield new jersey →dans→ new jersey` (l'englobant : un nouveau rôle, pas un alias — New
  Jersey n'est pas Plainfield) ; la forme sans tirets en alias ;
- **le parent sous sa forme la plus longue** (`parente.canonique`, `emettre`) : un seul événement `parent{enfant: X, pere: king edward iv of
  england}`, et `king edward iv of england →alias→ edward iv of england | king edward iv england | edward iv england | king edward iv |
  edward iv` ; la forme courte « Peter I » (retirée des événements à la troisième campagne : un carrefour) revient comme alias ;
- **une seule date de naissance et une seule de mort par personne** dans un document (`dates._une_seule_par_personne`) : « (March 25, 1926 –
  April 9, 1996) » puis « died … on April 8, 1996 » ne donnent plus que la parenthèse (−470 liens `mort`, −123 `naissance`).

Comptés dans la base (liens distincts par rôle, `allocated()` × `links`) : alias 15 032 → **31 914** (+16 882), `dans` 1 997 (nouveau) ;
nationalite 59 464 → 21 422 (−38 042), pays 36 124 → 13 749 (−22 375), lieu_naissance 14 941 → 9 742 (−5 199), lieu_mort 6 024 → 4 663
(−1 361), mort 15 364 → 14 894 ; événements écrits 335 188 → 314 152 (−21 036 événements `parent` / `conjoint` / `frere_soeur` jumeaux).
**88 000 faits jumeaux retirés, 18 900 liens `alias` / `dans` écrits à leur place.**

Dans la même campagne (la suite de la troisième) : « Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon » (le
participe pend au complément de « from » : le film est le patient — `entites.propager_sujet_relatives`) ; « Hugh of Nesle (d. after 1305),
son of John IV, Count of Soissons, and his wife Marguerite of Rumigny » (un fragment sans verbe : « son » apposé à « d. », apposé au nom qui
ouvre le document — c'est l'article ; « his wife » est l'épouse du père, le « of Rumigny » accroché à « wife » est à Marguerite) ; « the
eldest son and heir- apparent of King Philip II » (le « of » pend au modifieur coordonné) ; « Duke of Bourbon and Marie » (un coordonné d'un
mot qui n'est pas un lieu connu ni un royaume — `ROYAUMES` — est une personne, pas la suite du duché) ; « Her father was the son of John I »
n'écrit plus `parent{isabella, pere: john i}` (l'attribut qui est lui-même un nom de parenté n'est pas fouillé : John I est le père du père).

| | canonique (3e campagne) | `2wiki-contextes.extracteur2.rkyv` | la même, si le résolveur suivait `alias` et `dans` |
|---|---|---|---|
| couverture stricte des 31 120 triplets | 72,9 % (22 687) | 71,6 % (22 278) | **76,2 %** (23 722) |
| director | 80 % (6 091) | 80 % (6 100) | 81 % |
| father / mother / spouse | 53 % / 54 % / 52 % | 45 % / 48 % / 47 % | **60 % / 63 % / 63 %** |
| country of citizenship | 84 % | 83 % | 87 % |
| place of birth / death | 57 % / 46 % | 57 % / 46 % | 70 % / 58 % |
| publication date / date of death | 83 % / 87 % | 83 % / 87 % | 83 % / 87 % |
| compose (même code) | 35,0 % (4 399), 548 fausses | 34,9 % (4 383), **493 fausses** | — |

**Ce que la baisse dit, et la proposition.** Father, mother et spouse baissent de 7 à 8 points parce que la preuve de 2Wiki nomme le parent
sous une graphie qui est maintenant un alias (« Edward IV of England » quand la phrase dit « King Edward IV of England », « Peter I » pour
« Peter I, Duke of Bourbon ») : le chemin enfant → événement → graphie canonique → alias fait trois sauts, et la mesure s'arrête à deux. Le
fait est dans la base, une fois, sous une graphie, avec ses alias : c'est ce qui était décidé. La mesure avec les alias et les englobants
suivis gratuitement (`CheminsAlias`, dans le scratchpad : les notions reliées par `alias` dans les deux sens ou par `dans` comptent pour une
seule) donne 76,2 % — 3,3 points de plus que la base à jumeaux. **Proposition** : le `Resolveur` de `couverture.py` résout une entité en sa
notion canonique en suivant `alias` à rebours (« irish » → « ireland », « edward iv » → « king edward iv of england »), ou `Chemins.voisins`
compte `alias` et `dans` pour zéro saut ; la couverture mesurée redevient alors ce que la base contient. Compose à code égal : −16 justes
(father saut vide 1 343 → 1 410 : il lit une graphie que l'alias porte maintenant), +55 réponses fausses en moins (548 → 493 : plus de
deuxième date de mort, plus de nationalité à deux valeurs) ; director saut vide 482 → 462. Tests : `test_lieux.py`, `test_parente.py`,
`test_oeuvres.py`, `test_dates.py` adaptés (les alias développés par `_aplatir` ; aucun événement jumeau toléré) ; 89 verts sur `poc/tests`.
**Reste** : les 1 189 réalisateurs sans chemin (analyses cassées par « black- and- white », titres à chiffres refusés par `comptage.forme_utile`
— hors de l'extracteur) ; father 1 268 dont 258 sans paragraphe ; la graphie canonique des nobles à titre de tête (« king philip ii of spain »
quand Wikipédia écrit « Philip II of Spain ») — la bonne règle demande la liste des titres que Wikipédia garde (« Prince », « Sir »,
« Archduke ») et de ceux qu'il retire (« King », « Emperor », « Pope »).

**Suite, décidée sur ce rapport (26 octobre 2026) : les alias comptent pour zéro saut, et extracteur2 devient la canonique.** Fait dans
`mesures/couverture.py` : le `Resolveur` ramène une entité à ses canoniques en suivant `alias` à rebours, transitivement (« Irish » →
`irish` ET `ireland` ; « Edward IV of England » → `king edward iv of england` ; toutes les canoniques s'il y en a plusieurs, la notion directe
d'abord — `depart.py` et le marcheur prennent le premier id) ; `Chemins.gratuits` : une notion vaut ses alias (les deux sens) et ses
englobants (`dans`, vers l'englobant seulement), et `voisins` / `relies` traversent cet ensemble sans compter de saut ; `--sans-alias` mesure
comme avant. Dans `intellect/compose.py` : `pays()` suit `dans` depuis le lieu de naissance quand aucun pays n'est écrit (« plainfield new
jersey →dans→ new jersey » → États-Unis) ; `meme_reponse(obtenu, attendu, base)` accepte une graphie liée par `alias` à l'attendu, dans les
deux sens (`meme_par_alias` ; les autres appelants — marcheur, éditabilité — passent sans base et ne changent pas).

| mesure avec alias et `dans` à zéro saut | canonique (3e campagne, à jumeaux) | **extracteur2** (devenue canonique) |
|---|---|---|
| couverture stricte | 74,3 % (23 131) | **76,8 %** (23 915) |
| questions entièrement couvertes / ancres | 49,7 % / 78,3 % | 53,8 % / 81,2 % |
| director | 80 % (6 102) | 81 % (6 115) |
| father / mother / spouse | 59 % / 60 % / 61 % | **61 % / 64 % / 64 %** |
| country of citizenship / origin | 85 % / 87 % | 89 % / 91 % |
| place of birth / death | 57 % / 46 % | **71 % / 60 %** |
| publication date / date of death | 84 % / 87 % | 84 % / 87 % |
| compose (code du soir → code avec alias) | 35,0 % (4 399), 548 fausses | 34,9 % (4 383), 493 → **35,2 % (4 424), 459 fausses** |

Sous la même mesure, la base sans jumeaux couvre 2,5 points de plus que la base à jumeaux (les alias relient ce que les jumeaux dupliquaient,
et « irish » ne coûte plus un saut) ; le compte des « sans chemin » passe de 6 720 (ancienne mesure) à 5 083. Compose : −89 réponses fausses
par rapport à la canonique du soir (548 → 459) pour +25 justes ; father « saut vide » 1 343 → 1 410 reste (le lecteur de `compose.py` lit un
seul événement `parent` par graphie canonique : c'est le résolveur de ses sauts intermédiaires qui devra suivre `alias`, comme la mesure).
`2wiki-contextes.rkyv` = extracteur2 (copie par fichier temporaire + `mv`, avec `.couverture.*`, `.rapport.json`, et le `.jsonl` de compose).
Tests : `test_couverture.py::test_alias_a_zero_saut`, `test_compose.py::test_meme_reponse_par_alias`, `test_lieux.py` adapté ; **91 verts**.

**Les alias bruités (26 octobre 2026, retour du marcheur : « john coleman →alias→ ireland », et compter juste par alias lui ajoutait
0,8 point — donc des alias reliaient des entités différentes).** 200 liens `alias` tirés au hasard dans la canonique (31 914 liens), lus un
par un : **172 relient la même entité (86 %), 12 des entités différentes (6 %), 16 sont des graphies douteuses (8 %)**. Les 12 faux et leur
source : 9 viennent de `entites.ramener_sujet_au_titre` quand le sujet de la première phrase n'est qu'une PARTIE du titre d'un article qui
parle d'autre chose (« death of carlo giuliani →alias→ carlo giuliani », « list of artists from brooklyn → brooklyn », « media in pueblo
colorado → pueblo », « italy in the eurovision song contest 2017 → italy », « a woman's triumph → triumph », « tonight's the night → night »,
« 2017–18 bahraini king's cup → cup », « the ex wife of my life → ex- wife », « rfk must die → assassination ») ; 1 de l'alias entre
parenthèses pris sur un qualificatif que la fusion des noms avait écarté (« on the streets( French: Dans les rues) → french ») ; 1 du nom de
naissance de la parenthèse biographique qui était un lieu (« michael baden powell (born Sinoia, Rhodesia, 11 December 1940) → sinoia
rhodesia ») ; 1 d'une désignation de parenté réduite à un titre (« sovereign countess of rethel → sovereign »). Les 16 douteux : des
désignations tronquées ou salies (« louis of piedmont → louis of », « elizabeth bacon → elizabeth bacon c. », « count john of saint pol d. »,
« prince william henry duke of gloucester and edinburgh → prince william duke »), des titres pris pour des personnes (« king france →
france », « king bohemia → bohemia »), des noms de langue collés (« deseo → deseo spanish »), des post-nominales (« george sutherland
leveson gower 3rd duke of sutherland → kg frs »), deux personnes dans une forme (« charles v france and joanna of bourbon »).

Corrigé à la source : `entites.alias_plausible` (un alias a deux mots au moins ; s'il est inclus dans le titre, le titre ne doit ajouter que
des titres de personne ou une queue « of X » — « edward iv » pour « King Edward IV of England » oui, « carlo giuliani » pour « Death of Carlo
Giuliani » non) et `entites.nettoyer_alias` (post-nominales, noms de langue, mois, abréviations « c. » retirés en bout ; écriture non latine
refusée), appliqués au sujet de la première phrase et à l'alias entre parenthèses ; `dates._est_un_nom_de_personne` (le nom de naissance a
deux mots, n'est pas un lieu connu ni un mois) ; `parente._forme_propre` (une forme ne finit pas par « of » ni « c. », n'est pas un titre
seul, ne contient pas « daughter of » ni deux personnes), `_nom_propre` (un titre + un royaume, « king france », n'est pas une personne ;
« sovereign », « titular » sont des titres). Sur 200 alias tirés dans la base réingérée (`2wiki-contextes.extracteur3.rkyv`, 27 850 liens
alias, −4 064) : **184 même entité (92 %), 2 entités différentes (1 % : « duchess louise frederikke née countess → née », « margrave meissen
and mathilde of bavaria → meissen mathilde bavaria »), 14 douteux (7 % : un lieu ou une traduction collés — « james madalena → james roger
madalena sr jemez pueblo », « the scarlet bazaar → scarlet bazaar french la kermesse rouge » —, des formes tronquées)**.

| mesure finale (alias à zéro saut) | extracteur2 (canonique) | extracteur3 |
|---|---|---|
| alias justes / faux / douteux sur 200 | 86 % / 6 % / 8 % | **92 % / 1 % / 7 %** |
| couverture stricte | 76,8 % (23 915) | 76,4 % (23 774) |
| father / mother / spouse | 61 % / 64 % / 64 % | 60 % / 63 % / 62 % |
| director / country of citizenship / place of birth | 81 % / 89 % / 71 % | 80 % / 89 % / 71 % |
| compose | 35,2 % (4 424), 459 fausses | 35,2 % (4 427), 459 fausses |

La couverture perd 141 triplets (−0,4 point), sur father, mother et spouse (94 perdus et 14 gagnés sur father, mother, director et
publication, lus un par un) : dix sur vingt-cinq lus n'ont pas le fait dans leur paragraphe (« Charles I → Philip V », « Mary Tudor →
Elizabeth of York ») — ils étaient couverts par un alias-carrefour d'une autre page, pas par le texte ; les autres sont des alias d'un seul mot
(« frederick » pour « Frederick I, Landgrave of Hesse-Homburg » quand la preuve dit « Frederick ») ou des formes que `_forme_propre` retire,
que la mesure comptait justes. Compose ne bouge pas (+3 justes, mêmes fausses). Base proposée comme canonique : extracteur3 (alias à 92 %
justes contre 86 %, couverture −0,4 point dont une part de coïncidences, compose égal). Tests : `test_oeuvres.py::test_alias_plausibles` ;
89 verts hors marcheur.

**Les entités de départ sans le contexte (25 octobre 2026, `poc/intellect/depart.py`).** Le marcheur partait d'une béquille : sa classe
`Depart` (`marcheur.py`) cherche dans la question les **titres des paragraphes de contexte** que 2Wiki livre avec chaque question — une
question posée à la main n'a pas cette liste. `depart.entites_de_la_question(question, base, resolveur)` rend les entités depuis le texte
seul, `[(texte tel qu'écrit, id de la notion ou None)]` dans l'ordre : « Who is the mother of the director of film Polish-Russian War
(Film)? » → `[("Polish-Russian War (Film)", 283)]` ; « Which film came out first, Aanaval Mothiram or Heroes Of The Street? » →
`[("Aanaval Mothiram", 10381), ("Heroes Of The Street", 10392)]` ; « Who is Blanche Of Portugal (1259–1321)'s paternal grandmother? » →
`[("Blanche Of Portugal (1259–1321)", 9384)]`. Trois pistes, mesurées chacune contre la méthode par titres sur les 12 576 questions du dev
(base `2wiki-contextes.rkyv`, accord = mêmes ids dans le même ordre) : **(a) la casse de titre** — 2Wiki écrit chaque mot d'une entité avec
une majuscule (« Heroes Of The Street », « Adam'S Rib », « 3Rd Prince Of Wagram ») et les mots du gabarit en minuscules ; le possessif ajouté
par le gabarit est « 's » (s minuscule : « Lothair Ii's mother ») alors qu'un « 'S » majuscule est dans le titre ; une suite de mots à
majuscule initiale (un signe seul la continue : « Ingrid – Die Geschichte Eines Fotomodells », « Plunkett & Macleane » ; un mot qui commence
par un signe aussi : « $1,000,000 », « '56 », « 'Arkansaw' », « ʻAhomeʻE ») s'arrête sur un mot en minuscule ou un « 's » final ; chaque suite
est résolue par le `Resolveur` de `couverture.py` comme dans `Depart`, avec un second essai « Couldn't » pour « Couldn'T » : **99,8 % d'accord
exact** (12 547 / 12 576 ; par type : compositional 99,9, inference 99,9, bridge_comparison 99,8, comparison 99,4 ; 0,1 % avec une entité en
trop, 0,2 % avec une manquante), 6,7 ms par question (la méthode par titres : 7,6 ms ; le temps est dans le résolveur, pas dans le
découpage). **(b) la base seule** — la plus longue fenêtre de 1 à 8 mots dont `base.id(forme_du_titre(fenêtre))` existe, sans la casse, en
refusant les fenêtres qui commencent ou finissent par un mot du gabarit (« film », « director », « mother » sont des notions) : 87,8 %
(bridge_comparison 78,3 % : « The Last Coupon » → « Last » + « Coupon » quand le titre entier n'est pas une notion). **(c) spaCy** —
les noms propres fusionnés par `fusionner_noms_propres` : 34,0 % (« Heroes Of The Street » → « heroes » + « street » ; « Polish-Russian War »
→ « war film »). La combinaison retenue : la casse ; sans aucune suite en casse de titre (question écrite en minuscules), spaCy puis la base
(« who directed polish-russian war? » → `polish russian war`). Redécouper par la base une suite que le résolveur ne trouve pas a été mesuré
et retiré : 98,8 → 96,2 % (« Red 2 (Film) », absent de la base, devenait « Red » ; la méthode par titres garde l'entité avec None, ce qui vaut
mieux qu'un faux départ). **Les 29 désaccords restants** : 22 sont des erreurs de la méthode par titres — un titre court du contexte trouvé
comme sous-chaîne de la question : « Movie (disambiguation) » dans « movies » (14), « LE », « IL », « TO », « Me » dans d'autres mots (6),
« The Child » dans « the child of Mutnofret », « Hi (song) » dans « child » ; 1 où la casse trouve une entité de plus et juste (« Listen...
Tanks! » et « Snow Patrol ») ; 2 où elle en trouve de trop sur des questions longues (« … who joined the band in 2006 » → « 2006 ») ;
4 où elle est moins bonne (« Railroadin' » perd son apostrophe finale ; « La Tour, Prends Garde ! » non résolu ; « I'Ll Be Yours » résolu à
une notion fausse par les lemmes du résolveur, deux fois). À brancher dans le marcheur : remplacer `Depart.entites(question, contexte)` par
`entites_de_la_question(question, base, resolveur)` — même type de sortie. Rapports : `dev.json.depart.{casse,base,spacy,combinee}.json` ;
`tests/test_depart.py` (3 tests : la casse sur les phrases pièges, base et combinaison sur une base minuscule, la mesure) ; 89 verts.

**L'ingestion parallèle (25 octobre 2026, `poc/ingestion/vers_takalaya.py`, option `--processus-ingestion`).** L'ingestion (passe 1
`compter_groupes`, passe 2 `ingerer`) tournait sur un seul cœur Python. **Le profil**, sur les contextes de 2Wiki (54 957 paragraphes,
23,6 Mo de texte, 512 parts d'analyse), mesuré pendant que l'entraînement du marcheur occupait 27 cœurs (charge 41) : séquentiel 141,9 s
(groupes 17,6 s + ingestion 122,3 s), dont **(a) la relecture des parts gzip 18,0 s (13 %)**, **(b) les règles et l'extraction 107,2 s
(79 %)** — `operations_du_document` : dates, noms propres, titre, pronoms, groupes, règles par relation, triplets ; les points chauds
sont `entites._refaire_indices` (21,6 s de temps propre sous cProfile), `fusionner_titre`, `fusionner_groupes_contigus`, `_decoder` —, et
**(c) les écritures takalaya 10,3 s (8 %)** pour 1 547 601 opérations (150 000 par seconde : `accumulate`, `event`, `intern`, en Rust).
**Le découpage** : `Ingestion.document` est séparé en `operations_du_document(mots, titre, groupes, lg_max)` — une fonction sans la base,
qui rend des tuples sérialisables `("lien", source, rôle, cible)`, `("lien_date", porteur, rôle, date)`, `("document",)` (la provenance :
`intern_in` du titre), `("evenement", verbe, [(rôle, mot), …], nié)`, `("ecartes", n)` — et `Ingestion.appliquer(operations, titre)`, qui
les écrit dans le même ordre d'appels à la base que l'ancienne méthode. N ouvriers (`mp.Pool`, fork) lisent chacun des parts entières
(`_travail_operations`) ; la part k reçoit ses titres `titres[d_k : d_k + n_k]`, `n_k` étant compté à la passe 1 (`compter_groupes_parallele`
rend aussi le nombre de documents par part) ; le processus principal écrit les résultats dans l'ordre des parts et des documents
(`_resultats_en_ordre` : au plus 2 tâches par ouvrier soumises d'avance, sinon `Pool.imap` laisse les ouvriers prendre toute l'avance et les
opérations de toutes les parts s'empilent dans la mémoire du principal). **La base est identique** : pour 3, 6, 12 et 24 processus, le
fichier `.rkyv` sauvé est le même octet pour octet que le séquentiel (`cmp`) — mêmes ids dans le même ordre —, donc même rapport
(314 152 événements, 1 035 285 liens, 123 350 liens de dates, 380 752 notions, 1 522 716 liens de profil, 715 198 ids), couverture stricte
76,8 % (23 915 / 31 120) et ancres 81,2 % sur les deux bases, compose 35,2 % (4 424 justes) sur les deux. **Le gain** (groupes + ingestion) :
1 processus 141,9 s ; 3 : 52,0 s ; 6 : 32,2 s (×4,4) ; 12 : 14,2 s (×10) ; 24 : 11,7 s (×12) — à 24 la passe 2 fait 9,4 s, c'est le temps de
l'écrivain seul : **la nouvelle limite est le processus unique qui écrit, ~150 000 opérations par seconde.** Mémoire : un ouvrier 73 Mo au
pic (passe 2), 29 Mo (passe 1) ; le principal 650 Mo (la base). **Extrapolation à Wikipédia anglais** (19,4 Go de texte, 822 fois les
contextes de 2Wiki ; les estimations précédentes comptaient en articles, or un article de Wikipédia anglais fait 3,0 Ko contre 1,1 Ko dans le
simplifié) : séquentiel 12 h (à la densité d'opérations de Wikipédia simplifié, 44 000 par Mo) à 32 h (à celle des contextes de 2Wiki,
65 000 par Mo, mesurée sous charge) ; parallèle, temps ≈ max((a + b) / N, écrivain) soit **6 processus 3,3 à 4,8 h ; 20 processus 1,5 à
2,4 h ; 40 processus pareil** (l'écrivain : 0,40 à 0,44 s par Mo). Au-delà de ~20 ouvriers, le temps ne baisse plus. **Le risque qui reste**
: la mémoire du principal — la base des contextes (170 Mo sur disque) occupe 650 Mo ; celle du simplifié fait 950 Mo sur disque ;
Wikipédia anglais en fait 74 fois le texte, la base ne tiendra probablement pas dans 62 Go : à vérifier sur les 100 premières parts avant
d'ingérer tout, et à traiter (seuil de groupe, `--limite`, ou la base sur disque côté takalaya). Test : `tests/test_ingestion.py::
test_ingestion_parallele_donne_la_meme_base` (2 parts, 2 processus, fichiers identiques) ; 92 verts.
**La mémoire des ouvriers spaCy** (`cortex/analyse.py`) : les ouvriers de l'analyse de Wikipédia passaient de 1,3 Go à 2,5 Go (un à 3,4 Go)
en une heure. Ce n'est pas le vocabulaire : sur 20 000 articles du simplifié, `nlp.vocab.strings` passe de 709 118 à 923 167 chaînes et la
mémoire résidente ne bouge pas (1 145 → 1 066 Mo) ; `nlp.memory_zone()` (spaCy 3.8) ramène les chaînes à 709 118 et ne change rien à la
mémoire (1 133 Mo). **C'est le lot soumis à `nlp.pipe`** : 16 morceaux de 40 000 caractères au plus (`LONGUEUR_MAX`), donc jusqu'à 640 000
caractères analysés ensemble, et la mémoire du parseur est proportionnelle à cette taille. Mesuré sur les 200 articles les plus longs des
20 000 premiers de Wikipédia anglais (82 000 caractères en moyenne) : pic de mémoire résidente **3 329 Mo** avec 16 morceaux par lot,
1 950 Mo avec 4, et glibc ne rend pas toujours la mémoire ensuite — un ouvrier garde le pic du plus gros lot qu'il a rencontré, d'où la
croissance avec le temps. **La parade** : un budget de caractères par lot, `CARACTERES_PAR_LOT` = 100 000 (`_lots` : au plus 16 morceaux
ET 100 000 caractères) — pic **1 668 Mo** sur les mêmes 200 articles (1 934 Mo avec 160 000), vitesse −11 % sur ces articles extrêmes et
inchangée sur les courts (16 par lot comme avant) ; l'analyse des 1 500 premiers articles est identique octet pour octet avec et sans le
budget, donc les 280 parts déjà analysées restent valables. `processus_pour_analyse` compte 1,8 Go par ouvrier (2,4 avant) : **24 processus
d'analyse** sur la machine libre (41 Go au pire si les 24 pics coïncident, 31 Go en régime à 1,3 Go) ; **24 processus d'ingestion** (au-delà,
l'écrivain borne). La reprise de Wikipédia (232 parts d'analyse restantes, ~2 h à 24 processus — 20 en faisaient 100 par heure —, puis les
deux passes) : `.venv/bin/python poc/ingestion/vers_takalaya.py --source wikipedia --processus 24 --processus-ingestion 24`.
**Ingérer par étapes (25 octobre 2026, même fichier)** : `--analyse-seulement` s'arrête après les parts (rien n'est ingéré) ; `--parts-max N`
fait lire aux deux passes les N premières parts seulement — les parts sont des plages d'octets consécutives du corpus, donc les N premières
parts sont les premiers documents et leurs titres les premières lignes du fichier de titres (`parts_a_lire`) ; `--sortie` nomme la base.
Vérifié sur les contextes de 2Wiki, `--parts-max 100` (10 833 documents sur 54 957, 5 s à 6 processus) : les titres de la langue « doc »
dans la base sont exactement les 10 833 premiers titres du corpus (10 833 présents, les 2 000 suivants absents), 61 129 événements,
215 192 liens, 96 656 notions, 165 418 ids, 38 Mo sur disque ; `couverture.py` tourne dessus : 21,0 % (6 542 / 31 120) avec un cinquième des documents (76,8 % avec tous), ancres 69,2 %. Quand toutes les parts sont là, le bassin spaCy
n'est plus ouvert (chaque ouvrier chargeait le modèle, 1,2 Go et 10 s, pour rien). **La mémoire du principal** est dans le rapport JSON
(`memoire_principal_pic_mo` = `ru_maxrss`, `memoire_principal_fin_mo` = VmRSS) : contextes de 2Wiki, 100 parts 176 Mo au pic (base de
38 Mo sur disque), 512 parts 650 Mo (170 Mo) ; au chargement (`Takalaya.load`), la base résidente fait 2,0 fois le fichier (simplifié :
950 Mo sur disque → 1 917 Mo, pic 3 728 Mo pendant le chargement ; contextes : 170 → 348 Mo, pic 671). **Estimation par part de Wikipédia
anglais** (37,9 Mo de texte par part) : le principal coûte 3,8 fois la taille du fichier pendant l'ingestion, et le fichier fait 3,6 Mo par
Mo de texte dans le simplifié (950 / 262) ou 7,2 dans les contextes (170 / 23,6) — soit **0,5 à 1,0 Go de mémoire du principal par part**
(linéaire, donc pessimiste : les notions saturent, les liens non) ; avec 45 Go pour le principal, 45 à 90 parts par base, c'est-à-dire
Wikipédia anglais en 6 à 12 bases de `--parts-max`. À caler sur la mesure réelle : lancer `--parts-max 20` et lire `memoire_principal_pic_mo`.

**La base 2wiki-tout (25 octobre 2026, `poc/data/takalaya/2wiki-tout.rkyv`).** Pour multiplier par dix les démonstrations du marcheur :
tous les paragraphes de contexte de 2Wiki, dev PUIS train (source `2wiki-tout` de `vers_takalaya.py` ; `exporter_contextes_2wiki` lit les
fichiers dans l'ordre, un à la fois — `train.json` fait 708 Mo —, avec un seul ensemble de titres vus : un titre du train déjà dans le dev
n'est pas réécrit ; dev en premier, pour que `--parts-max` sur les premières parts redonne les documents du dev). **384 857 paragraphes**
(54 957 du dev + 329 900 nouveaux du train), même seuil de groupe que `2wiki-contextes` (3). Construction : export 11 s ; analyse spaCy
**512 parts en 510 s à 8 processus** ; passe 1 13 s et passe 2 **94 s à 16 processus** (380 623 groupes retenus ; ouvrier au plus 375 Mo :
l'index des groupes est six fois plus gros que sur le dev) ; sommeil 3 s ; **total 638 s**. La base : 1 940 805 événements (1 781 942
distincts), 6 268 316 liens, 776 686 liens de dates, 1 879 555 notions, 8 146 974 liens de profil, 3 747 488 ids ; **908 Mo sur disque** ;
**principal 3 351 Mo au pic**, 2 477 Mo à la fin (3,7 fois le fichier : conforme au ratio de 3,8 mesuré sur les contextes du dev). Mesures
sur le dev avec cette base : **couverture stricte 77,8 % (24 214 / 31 120)** contre 76,8 % avec la base du dev seul (les paragraphes du dev
sont dedans, et les 330 000 du train ajoutent des chemins) ; questions entièrement couvertes 55,4 % (53,8 avant) ; ancres 72,4 %
(8 662 / 11 969 — le dénominateur monte de 10 375 à 11 969 : plus d'entités de questions sont présentes, la part à portée baisse de
81,2 %) ; `couverture.py` 480 s (130 s sur la base du dev : base cinq fois plus grosse et plus connectée) ; **compose 35,2 % (4 429 justes)**
contre 4 424 (`dev.json.compose.2wiki-tout.jsonl`), 101 s. Test : `test_exporter_contextes_2wiki_plusieurs_fichiers` ; 95 verts.
**Reconstruite avec les règles commitées en `2d1f9f8`** (alias plausibles, nom de naissance ≠ lieu, formes propres de parenté ; la
première construction avait pu lire des règles non commitées) : analyse gardée, 135 s (passe 1 15 s, passe 2 110 s à 12 processus),
écrite en `2wiki-tout.v2.rkyv` puis déplacée par `mv` sur `2wiki-tout.rkyv` (un lecteur voit l'ancienne ou la nouvelle, jamais un
fichier à moitié écrit). Avant → après : événements 1 940 805 → 1 940 348, liens 6 268 316 → 6 240 563 (−27 753 : les alias filtrés),
notions 1 879 555 → 1 868 862, liens de profil 8 146 974 → 8 119 520, 2 486 liens refusés (réflexifs), 908 → 905 Mo, principal au pic
3 351 → 3 324 Mo ; sur le dev : couverture 77,8 % → **77,2 % (24 031 / 31 120)** (moins d'alias = moins de sauts gratuits ; toujours
au-dessus des 76,8 % de la base du dev seul), questions entièrement couvertes 55,4 → 54,3 %, ancres 72,4 → 71,8 % (8 574 / 11 945),
compose 4 429 → **4 432 justes** (35,2 %). `2wiki-tout.rkyv` est depuis cette version celle des règles commitées.

**Wikipédia anglais par étapes (26 octobre 2026, `poc/ingestion/wikipedia_par_etapes.py`, `vers_takalaya.py --parts-debut`).** L'analyse
spaCy de Wikipédia anglais est complète : 512 parts, 27 Go, dans `poc/data/analyse/wikipedia/`. La base entière ne tient pas en mémoire
pendant l'ingestion (mesuré par étapes : 4 parts → principal 4,1 Go au pic ; 24 parts → 18,8 Go), donc **22 bases de 24 parts**
(`poc/data/takalaya/wikipedia/wikipedia-00.rkyv` … `wikipedia-21.rkyv`, la dernière de 8 parts), que `takalaya.Archives` lit ensuite comme
une seule (D60). **L'alignement des titres** : `--parts-debut K` avec `--parts-max N` ingère les parts K..K+N−1 ; les titres de ces parts
commencent à la ligne d_K = n_0 + … + n_{K−1} du fichier de titres, les n_k venant d'un cache `comptes.json` dans le dossier des parts
(`comptes_par_part` : les lignes de chaque part gzip, comptées sur les octets, 16 processus, 59 s pour les 512 parts) ; la somme des 512
comptes est **6 407 814 = le nombre de lignes du fichier de titres**, et la passe 1 de chaque base revérifie ses comptes contre le cache (une
différence arrête l'ingestion). Les parts sont inégales (1 763 à 23 449 documents : des plages d'octets égales, des articles de longueur
variable) ; les 24 premières font 210 030 documents. **Le script** construit les bases l'une après l'autre, chacune dans un sous-processus
(la mémoire du principal est rendue entre deux bases), saute une base dont le `.rapport.json` existe (reprise), s'arrête avant une base si
la mémoire disponible est sous 8 Go ou le disque libre sous 20 Go, et écrit `journal.jsonl` (durées, mémoires, tailles). Seuil de groupe
20 par base (le régime du simplifié : une base fait 910 Mo de texte, 3,5 fois le simplifié ; 200 valait pour le corpus entier).
**La première base** (`wikipedia-00`, parts 0–23, 12 processus) : 210 030 documents, 173 493 groupes retenus (76 s), **11 744 348
événements** (10 426 894 distincts), 34 748 103 liens, 4 716 083 notions, en 1 059 s d'ingestion, **1 197 s en tout** ; **4,86 Go sur
disque** ; **principal 18 816 Mo au pic**, ouvrier jusqu'à 2 815 Mo (il garde toutes les opérations d'une part de 12 500 longs articles
avant de les renvoyer). Vérifié : `takalaya.Archive.open(wikipedia-00.rkyv)` ouvre la base sans la charger (0,00 s, 10 Mo de RSS),
`id("paris")` = 7114, `links_typed` rend 5 033 liens en 1,2 ms (`paris →destination→ move` 224, `paris →lieu→ die` 187, `→lieu→ live`
155, `→lieu→ bear` 145). **Estimation** : les parts sont des plages d'octets égales, donc ~20 min par base : **22 bases ≈ 7 h 20**,
**≈ 103 Go sur disque** — le disque (1,8 To, 110 Go libres au lancement) finira à ~10–20 Go libres : le garde-fou à 20 Go arrêtera
probablement le script avant la ou les deux dernières bases ; libérer de la place (les anciennes versions `2wiki-contextes.v1…v10`,
`.extracteur*`, `simple.v1` dans `poc/data/takalaya/`) puis relancer la même commande reprend là où il s'est arrêté. Commande lancée le
26 octobre 2026 à 02:15, **arrêtée à la base 01 par un manque de mémoire GPU** : la règle du lecteur appris (`regles/lecteur_appris.py`,
arrivée à 01:56) charge un modèle torch sur la carte dans chaque ouvrier d'ingestion (12 × 690 Mo) à côté d'un entraînement qui en
occupait 7,8 Go sur 15,6 ; la base 00 avait été construite SANS ce lecteur (son modèle `poc/data/modeles/lecteur.pt` n'existait pas
encore à 01:55 : « pas de modèle, la règle n'écrit rien » dans ses 12 ouvriers). Pour que les 22 bases soient homogènes et sans carte
graphique partagée, relance à 02:40 avec `--sans-lecteur` (`CORTEX_SANS_LECTEUR=1` hérité par les sous-processus, noté dans chaque ligne
de `journal.jsonl`) : `nohup .venv/bin/python poc/ingestion/wikipedia_par_etapes.py --sans-lecteur > poc/data/takalaya/wikipedia/
par_etapes.log &`. Une campagne AVEC le lecteur appris est une autre série de bases, à lancer quand la carte est libre (ou avec
`CORTEX_LECTEUR_APPAREIL=cpu`, vitesse à mesurer). Tests : `test_parts_debut_titres_alignes_par_le_cache`,
`test_wikipedia_par_etapes_tranches`.

**Le marcheur repris en main (nuit du 25 au 26 octobre 2026, décision de l'utilisateur : « plusieurs chemins en parallèle, garder le
meilleur, et une option quand la base n'a pas le fait »).** Le diagnostic, conservé dans `poc/data/jeux/2wiki/dev.json.marcheur.erreurs.md`
(127 cas de figure = type 2Wiki + chaîne de relations des preuves, taux de réussite de chacun, échecs lus un par un avec le chemin
attendu) : sur 1 299 échecs du test, 610 sans chemin dans la base — et le marcheur **répondait quand même** (« film school » pour un lieu
de naissance absent, par `agent→origine(graduate)`) —, 429 un mauvais pas, dont 358 au premier pas **là où la démonstration était
elle-même une coïncidence** (le pays du film pour la nationalité du réalisateur ; un saut `closest` en un pas ; un lien générique
`→patient→` vers le verbe), 55 un chemin juste mais une réponse fausse (décision), 23 un arrêt au mauvais moment. Les comparaisons de
dates sont au plafond de la base (89–100 % des cas où le chemin existe) ; « father → place of death » à 17 %.

Les quatre pièces ajoutées, chacune formelle et testée (`test_marcheur.py`, 8 tests) :
1. **Démonstrations guidées par les preuves** (`--demos guidees`, défaut) : un plus court chemin par bond de la chaîne de preuves de
   2Wiki (« Polish-Russian War → director → Xawery Żuławski → mother → … »), mis bout à bout ; plus de coïncidence dans l'imitation ;
   les replis (plus court chemin vers la réponse) ne servent qu'à la borne. 6 549 des 12 576 questions ont une démonstration guidée ;
   la borne ≤ 4 pas passe de 65,4 % à 63,3 %. Rien de la chaîne n'est employé à l'épreuve.
2. **Liens génériques marqués et voisinage des cibles** : un lien de profil d'un rôle hors `ROLES_FAITS` (`→agent→ age`, `→possession→
   father`) porte un trait « générique » ; chaque cible porte 160 cases qui disent quels rôles partent d'elle (liens) et quels rôles elle
   tient dans ses événements — le réseau voit, avant d'y aller, qu'un réalisateur a ou non une sortie `lieu_naissance`. Les sauts
   `closest` / `step` ne sont plus employés.
3. **Recherche en faisceau** (`--faisceau B`, B = 8) : B chemins par marche avancent ensemble, chaque chemin propose ses B meilleures
   actions, les enfants sont coupés à B par log-probabilité cumulée, un chemin qui dit « répondre ici » devient un candidat. Le réseau
   propose, il ne tranche plus.
4. **Le vérificateur et le refus** : une tête `verif` lit la case « répondre ici » du nœud d'arrêt et donne la probabilité que ce soit la
   réponse ; entraînée **par contraste** sur les candidats du faisceau des questions d'entraînement, étiquetés juste / faux (ce que
   l'imitation ne montre jamais : les mauvais chemins), le reste du réseau gelé ; le meilleur candidat par ce score ; **refus** sous un
   seuil calé sur la validation (gain = justes − 0,5 × faux, la même valeur que la récompense du renforcement, passée à +1 / 0 / −0,5).
   Deux mesures nouvelles : la précision quand il répond, et les refus justifiés (refus quand la base n'a pas le chemin).

Mesures en cours sur la même base et le même test que 47,5 / 35,0 : « guidees » (1 seul, pièces 1–2) et « faisceau » (pièces 1–4),
journaux TensorBoard du même nom.

**Le banc de l'extracteur (26 octobre 2026, §8.1.1 et §8.1.2 ; `poc/mesures/banc_extracteur.py`, `poc/mesures/tableau.py`,
`poc/tests/test_banc_extracteur.py`, 5 tests).** La couverture dit si deux entités sont reliées en deux sauts ; le banc dit, pour chacun des
31 120 faits de preuve de dev, si la base a le fait **avec le bon rôle** (table `RELATIONS_TAKALAYA`, lue dans la base : director →
`direct{patient: film, agent: X}`, date of birth → lien `naissance` ou `bear{…, moment}`, father → `parent{enfant: S, pere | parent: X}`,
place of birth → `lieu_naissance` ou `bear{…, lieu}`, country of citizenship → `nationalite`, country → `pays`, spouse → `conjoint`, etc.),
et sinon retrouve la phrase du paragraphe qui le porte (le paragraphe dont le titre est le sujet, une phrase qui contient l'objet — le sujet
y est souvent un pronom ; sinon toute phrase avec les deux noms ; une date est reconnue par son année et le nom de son mois). Quatre verdicts
sur la base canonique `2wiki-contextes.rkyv`, en 102 s : **écrit juste 72,3 %** (22 511), **écrit faux 3,8 %** (1 174 : un fait de ce rôle vers
un autre objet — pour mother, seul `mere` compte, un `parent` vers le père n'est pas une mère fausse), **non écrit 22,2 %** (6 896 : la phrase
existe, rien de ce rôle dans la base), **absent des paragraphes 1,7 %** (539). Une graphie différente compte juste et à part (« John Stuart »
pour `john stuart lord mount stuart`, par alias, canonique, ou titre du contexte qui contient les mots du nom : 1 620 faits, dont 649 pères).
Par relation (juste / faux / non écrit / absent) : director 78 / 2 / 19 / 0 % (7 592) ; date of birth 91 / 1 / 7 / 1 % ; father 72 / 4 / 19 / 6 % ;
date of death 86 / 1 / 13 / 1 % ; publication date 79 / 3 / 18 / 0 % ; country of citizenship 75 / 5 / 19 / 1 % ; **place of birth 51 / 10 /
38 / 2 %** ; spouse 65 / 8 / 24 / 4 % ; mother 63 / 4 / 25 / 7 % ; **place of death 29 / 11 / 56 / 4 %** ; country of origin 77 / 4 / 18 / 0 % ;
**country 48 / 2 / 50 / 0 %** ; performer 55 / 12 / 31 / 1 % ; composer 18 / 12 / 68 / 2 % ; educated at 19 / 22 / 58 / 1 % ; employer 1 / 5 /
92 / 2 % ; cause of death 4 / 5 / 83 / 8 %. **Les causes des 6 896 « non écrit »** (base · phrase) : les deux entités sont des notions et rien
ne les relie, le sujet nommé dans la phrase (2 931 : « Wearing Velvet Slippers… is a 1970 Burmese film directed by Maung Wunna » — l'objet
du jeu est « Wunna », le groupe est lu autrement) ; les deux notions, rien ne les relie, le sujet implicite (1 806 : « Born in Galați, his
parents were… » — la coréférence et le participe sans verbe) ; reliées par un autre rôle (583 + 262 : « written by David Lynch, who also
intended to direct it » donne `write{…}`, pas `direct` ; « Caterina Sforza →nationalite→ italy » pour un lieu de mort à Florence) ; le
sujet n'est pas une notion (342 + 127 + 122 : « 45 Fathers », « Keïta! l'Héritage du griot » — chiffres, ponctuation, guillemets) ;
l'objet n'est pas une notion (208 + 159 : « Fukuoka », « Chuck Schumer » absents du vocabulaire) ; la date absente de la base (146 + 20 :
« (– 3 August 979) »). L'alignement est par les noms : un « non écrit » peut être une phrase qui ne fait que citer l'objet (« Brooklyn
Bridge » pour un lieu de naissance), donc « non écrit » est une borne haute des manques de l'extracteur et « absent » une borne basse.
**Les questions du test sans chemin (§8.1.2)** : dans `dev.json.marcheur.demos.2wiki-marcheur2.relations.guidees.jsonl`, 916 des 2 474
questions du test (`au_test`) ont une démonstration nulle (726 n'en ont aucune) — pas 797 ; les démonstrations ont été calculées sur
`2wiki-marcheur2.rkyv` (la copie de l'ancienne canonique), le banc lit la canonique `2wiki-contextes.rkyv`. Classées par leurs faits, la
première classe qui s'applique : **extracteur 75,7 %** (617 un fait non écrit, 76 un fait écrit faux), **plafond du jeu 7,8 %** (71 : un fait
absent des paragraphes — « The Tiger: An Old Hunter's Tale → South Korea »), tous écrits juste sous une graphie différente 10,5 % (96 : le
marcheur n'a pas atteint l'alias), tous écrits juste même graphie 6,1 % (56 : base différente ou recherche bornée). Par type : compositional
352 non écrit / 50 faux / 43 graphie / 41 plafond / 17 juste ; inference 86 / — / 47 / 24 / 36 ; comparison 98 / 3 / 3 / 2 / 3. Le dénominateur
« possible » du marcheur doit donc retirer ~8 % de ces 916, pas plus : le reste est à l'extracteur. **Le journal** : `tableau.py` lit les
rapports (couverture `.json`, compose `.jsonl`, banc `.json`, marcheur `.json`) et ajoute une ligne à `poc/data/mesures/journal.jsonl`
(date, commit, base, couverture totale et par relation principale, compose justes / fausses, banc écrit juste par relation, marcheur exact /
fondées / borne / précision quand il répond / refus justifiés / éditabilité) ; `--afficher` imprime les dix dernières. Première ligne
(commit cb3b2b8, base 2wiki-contextes) : couverture 76,4 %, compose 35,2 %, banc 72,3 %, marcheur « guidees » exact 48,2 %, fondées 37,6 %,
borne 62,8 %, précision quand il répond 49,7 %, refus justifiés 74 / 74, éditabilité 93 / 100.

**Le banc tracé (26 octobre 2026 ; `poc/mesures/tracer_fait.py`, `poc/mesures/audit_banc.py`, jugements versionnés dans
`poc/mesures/audit_banc.jugements.tsv`, résultats dans `poc/data/mesures/audit_banc.jsonl/.json/.txt` ; `tests/test_tracer_fait.py` 5 tests, `tests/test_audit_banc.py` 3,
`tests/test_banc_extracteur.py` +1).** Le banc ci-dessus
aligne un fait et une phrase par les noms : la phrase « He moved to Brooklyn » contient l'objet d'un fait (X, place of birth, Brooklyn) sans
dire que X y est né. Ses quatre verdicts sont donc des bornes, pas la vérité. Deux outils la donnent. **Le traceur** (`tracer_fait.tracer`)
rejoue l'ingestion réelle sur le paragraphe du fait — les mots analysés relus dans `poc/data/analyse/2wiki-contextes/`, puis chaque étape
d'`operations_du_document` dans son ordre (dates, noms propres, titre, pronoms, sujet au titre, identité, groupes, relatives,
coréférence, règles, extracteur, écriture dans une base neuve qui ne contient que ce paragraphe) — et rend la première étape où le fait
disparaît : *spaCy* (spaCy a coupé la phrase en deux, le sujet dans l'une, l'objet dans l'autre), *fusion* (l'objet ou le sujet écrit en
entier n'est jamais un seul mot : « The Rug Maker's Daughter » devient `rug maker` + `daughter`), *coréférence* (le sujet n'est pas nommé, ou
nommé autrement, et aucun mot n'est ramené à lui : « Un giorno da leoni (internationally released as A Day for Lionhearts) is a 1961 film
directed by Nanni Loy »), *règle* (les deux sont des mots de la même phrase de l'arbre, et rien ne les relie), *rôle* (relié par un autre
rôle : la date de « Franny Griffiths( 1 July 1966, Liverpool, England) » écrite `moment`, pas `naissance`), *écriture* (produit puis
écarté : `forme_utile` refuse « holocaust 2000 », un chiffre), *résolution* (écrit sous une graphie que le banc ne cherche pas), *rejeu ≠
base* (le code actuel l'écrit, la base canonique ne l'a pas). Le rejeu est vérifié contre `operations_du_document` lui-même (identique sur
les 203 faits tracés). **L'audit** (`audit_banc.py`) tire 300 « non écrit », 100 « écrit faux » et 100 « écrit juste » (graine 26, verdicts
du banc sur la base canonique avant correction : juste 22 616, faux 1 211, non écrit 6 753, absent 540) ; chaque fiche a été lue (le fait, la
phrase, ce que la base contient) et jugée : oui = la phrase dit le fait ; partiel = par inférence (« born in Paris, France » pour une
nationalité) ; non = la phrase cite l'objet sans dire le fait. Pour « écrit faux », la justification porte une étiquette : [juste] (la bonne
valeur sous une autre graphie : « arthur » pour Prince Arthur, Duke of Connaught), [manque] (le banc a pris le fait d'une autre entité —
« william » pour William II, Duke of Jülich — ou un événement qui ne dit pas la relation — `serve{patient: prison sentence}` pour un
employeur), [hors] (la base suit le texte, la preuve du jeu diffère : « directed by Gaston Quiribet » quand le jeu dit Gerald Ames),
partiel [homonyme] (la valeur d'un autre film du même titre : le *Kiss Kiss Bang Bang* de 1966).
**Ce que l'audit trouve.** Parmi les « non écrit », **73,8 % sont de vrais manques** [68,6 ; 78,5] (203 oui, 37 partiel, 60 non) ; 13 des
« non » d'abord lus étaient dits par une AUTRE phrase du paragraphe que celle montrée (« Compton was the second son of George Compton, 4th
Earl » après « he married Frances, the widow of George Compton ») : jugés oui ou partiel, et le banc corrigé. Parmi les « écrit faux »,
**28 % sont vraiment faux** [20,1 ; 37,5] (20 oui — dont `die{lieu: car crash}`, `die{lieu: age}`, `bear{lieu: branch}`, un père
« prussian general » —, 16 partiel dont 12 homonymes), 16 % sont justes sous une autre graphie, 39 % sont des manques (le fait d'une autre
entité ou d'un événement voisin), 9 % hors. Parmi les « écrit juste », **99 % sont justes** (98 oui ; 2 partiels : la valeur portée par un mot
générique, `william →lieu_naissance→ dillenburg` pour William the Silent, `direct{patient: girl}` pour *He's My Girl*). **Le vrai rappel**
(la part des faits que les paragraphes disent et que la base a juste : J / (J + F + M), J = Σ compte du banc × part « juste », F et M de même,
la part « hors » sortie) **= 78,7 %** [77,2 ; 80,0] (bootstrap stratifié, 2 000 tirages) ; **la vraie précision** (J / (J + F), parmi les
faits que la base écrit pour ce sujet et ce rôle, la part de justes) **= 97,6 %** [95,9 ; 98,7]. En nombres : ≈ 22 584 justes, ≈ 565 faux,
≈ 5 555 manques sur ≈ 28 704 faits exprimés (et non 31 120 : 540 sont absents des paragraphes, ≈ 1 880 « non écrit » ou « écrit faux » ne sont
pas dits par le paragraphe ou contredisent la preuve). Le banc brut disait 72,7 % de justes et 94,9 % de précision (22 616 / 23 827). **La cible « 100 % » se lit donc : rappel 78,7 → 100
%, ≈ 5 550 faits à faire entrer, et ≈ 565 faux à retirer.**
**Les pertes par étape** (les 203 « non écrit » jugés oui, tracés ; × 6 753 / 300 = 22,5 pour l'estimé sur la base) : règle 83 (41 %, ≈ 1 870),
fusion 40 (20 %, ≈ 900), coréférence 37 (18 %, ≈ 830), rôle 18 (9 %, ≈ 405), écriture 12 (6 %, ≈ 270), spaCy 6 (3 %), rejeu ≠ base 6 (3 %),
résolution 1. Par relation (spaCy / fusion / coréférence / règle / rôle / écriture / résolution / rejeu) : director 3 / 17 / 19 / 21 / 3 / 8 / 0 /
0 (71) ; publication date 0 / 5 / 3 / 6 / 2 / 3 / 1 / 0 (20) ; father 0 / 7 / 0 / 10 / 0 / 0 / 0 / 0 (17) ; country 0 / 1 / 1 / 11 / 0 / 0 / 0 / 0 (13) ;
mother 0 / 1 / 0 / 9 / 3 / 0 / 0 / 0 (13) ; date of birth 0 / 1 / 2 / 0 / 3 / 0 / 0 / 3 (9) ; date of death 1 / 0 / 1 / 1 / 3 / 0 / 0 / 3 (9) ; spouse
1 / 1 / 0 / 5 / 1 / 0 / 0 / 0 (8) ; composer 0 / 0 / 3 / 4 / 0 / 0 / 0 / 0 (7) ; les 13 autres relations 0 à 5 chacune (la table entière, avec deux
exemples par case : `audit_banc.txt`). Les cinq pertes les plus lourdes : règle × director (21, ≈ 470 : « … film released by RKO Radio
Pictures, directed by J. Walter Ruben » — `directed` rattaché à RKO, la propagation du sujet s'arrête au premier participe) ; coréférence ×
director (19, ≈ 430 : le titre original ou un alias en sujet, « Adieu Bonaparte or Bonaparte in Egypt (translit. Weda'an Bonapart) is a 1985
film directed by Youssef Chahine », ou un sujet coupé en tête de phrase, « a.k.a. 5 Masters Of Death is a 1974 … film directed by Chang
Cheh ») ; fusion × director (17, ≈ 380 : les titres à apostrophe, deux-points ou tiret coupés — « Devil's Playground », « L' eroe sono io »,
« Outside the Three- Mile Limit ») ; règle × country (11, ≈ 250 : « a tributary of the river Lăpuș in Romania », « in Brisbane, …,
Queensland, Australia » — le pays en fin de chaîne de lieux) ; règle × father et mother (19, ≈ 430 : « Eochu Uairches, son of Lugaid Íardonn »
en apposition, « He was born in Bergen as the son of … », « by his third wife Świętosława of Poland »).
**Les corrections qu'elles appellent, et qui les porte.** *Règle* (≈ 1 870) : la propagation du sujet à travers les participes enchaînés
(released by X, directed by Y ; produced by…, directed by), « son / daughter of X » en apposition et après « as », « wife / queen consort of
X », « by his wife X », le pays en fin d'une suite de lieux, « graduate of », « faculty member at », « recipient of » — **le lecteur appris**
(§8.3.2 : il lit la paire d'entités dans la phrase, quelle que soit la forme de l'arbre ; sa base `2wiki-contextes.lecteur` passe la
couverture de 76,9 à 85,2 %). *Fusion* (≈ 900) : les titres à apostrophe possessive, deux-points, tiret espacé, « L' » ; la suite de lieux
collée en un nom (« stony rapids saskatchewan canada ») ; le père et le fils du même nom confondus en un mot (« george compton ») —
**entités / écriture** (`fusionner_titre`, `fusionner_noms_propres`) et **identité** pour les homonymes de famille. *Coréférence* (≈ 830) :
le sujet de la première phrase sous son titre original ou son nom de naissance (« Gérard Oury (born Max-Gérard Houry Tannenbaum; … ) »), un
nom partiel (« The center », « Small », « Audley »), un sujet implicite hors de la première phrase (« The music score was by Arthur Benjamin »)
— **identité** (alias du titre : « born X », « a.k.a. », « released as ») et **entités** (`ramener_sujet_au_titre`, `ramener_references`).
*Rôle* (≈ 405) : la parenthèse biographique collée au nom ou suivie d'un lieu (« Griffiths( 1 July 1966, Liverpool » → `moment`) — **entités /
écriture** (`dates.py`) ; « died of a heart attack » en `possession`, « his queen Supayalat » en `possession` — **lecteur appris**.
*Écriture* (≈ 270) : `forme_utile` écarte tout nom qui contient un chiffre (« Taken 2 », « Scream 3 », « Long Vacations of 36 ») —
**entités / écriture** (un titre d'article ou un nom propre fusionné doit passer). *Rejeu ≠ base* (6, des dates de parenthèse) : déjà écrits
par le `dates.py` en cours (non commité) ; la prochaine réingestion les rattrape. Les ≈ 565 faux : surtout un lieu de mort qui n'est pas un
lieu (`car crash`, `plane crash`, `age`, `ground`) et un père mal rattaché — **entités / écriture** (un rôle `lieu` doit être un nom propre)
et **identité**.
**Les corrections du banc** (`banc_extracteur.py`, mesurées sur la même base) : un numéro régnal ou ordinal différent sépare deux noms
(`numeros_differents` : « Frederick II » ≠ « frederick iii of sicily ») ; la valeur écrite compte juste sous une graphie plus courte ou plus
longue (`objet_apparente` : « lwów lviv », « king abel denmark », « arthur ») ; « écrit faux » ne compte que les faits d'un porteur qui a tous
les mots du sujet (`sujet_specifique` : plus « william », « henry », « the original kings of comedy ») ; « écrit faux » ne compte plus
`write` pour composer, `serve` / `join` / `work` pour employer, `receive` / `win` pour award, `form` / `start` / `create` pour founded by
(`tetes_strictes`) ; la phrase est celle qui contient l'objet ET un mot de la relation (`DECLENCHEURS` : « son of », « born », « buried »…),
à défaut la première ; une année à zéros (« 0010 » du nouveau `dates.py`) s'aligne sur « 10 BC ». Résultat : sur la base canonique, en 111 s, **écrit juste 72,7 → 73,2 %** (22 770), **écrit faux 3,9 → 2,9 %** (911), non écrit
21,7 → 22,2 % (6 911), absent 1,7 % (528) ; 148 « faux » passent à juste, 153 à non écrit, 8 « juste » à non écrit (des numéros
différents : le père de Louis IV, Count of Chiny lu sur Louis II), et 231 « non écrit » montrent maintenant la phrase qui dit le fait. Le
vrai rappel et la vraie précision ci-dessus sont estimés sur les verdicts d'avant correction (ceux de l'échantillon lu) ; les questions du
test sans chemin (§8.1.2) : extracteur 73,7 %, plafond du jeu 7,8 %.

**Les entités et l'écriture (26 octobre 2026 ; `poc/cortex/comptage.py`, `poc/ingestion/dates.py`, `poc/ingestion/entites.py`,
`poc/ingestion/regles/lieux.py`, `poc/ingestion/vers_takalaya.py`, `poc/tests/test_ecriture.py`, 13 tests) — décidé.** Le but : qu'aucun
fait lu dans la phrase ne se perde avant la base. *Ce qui se perdait à l'écriture*, compté opération par opération sur l'ingestion de
2wiki-contextes : takalaya refusait 359 liens (tous « lien réflexif » : un alias X → X posé par l'identité) et tronquait 500 événements à
8 parties (« Time Bandits … starring » neuf acteurs : le neuvième perdu) ; l'ingestion écartait en silence, par `forme_utile` (« pas de
chiffre »), 3 126 dates de naissance ou de mort (« alexandre louis philippe marie berthier 4th prince of wagram →naissance→ 1883-07-20 »),
416 dates de publication (« 45 fathers →publication→ 1937 »), 2 289 liens de lieu ou de pays, 2 945 alias de parenté, 2 738 triplets dont
la source est le titre de l'article. *Après* : 0 refus de takalaya (le lien réflexif est compté à part, `liens_reflexifs_ignores`, 342 ;
chaque refus est désormais compté par son message avec trois exemples, `refus_par_motif` du rapport), 493 événements découpés et 15
tronqués (plus de 8 parties de rôles tous différents), triplets écartés 69 874 → 51 541 (ce qui reste : pronoms et mots de moins de 3
lettres, ordinaux seuls « 9th », réflexifs « film →conjonction→ film »). *La mesure* : témoin et variante ingérés coup sur coup, sans
lecteur, le témoin par `CORTEX_SANS_CORRECTION=<noms>` (`comptage.correction_active` ; les noms sont dans `vers_takalaya.CORRECTIONS`),
banc de l'extracteur par fait (écrit juste / écrit faux), toutes les mesures refaites après la correction des parts (24bb165). Les
corrections, chacune contre son témoin :
- **chiffres** (`comptage.est_nom_a_chiffres`) : un titre d'article du corpus qui contient un chiffre (2 612 sur 2wiki ; tous les titres du
  corpus, déclarés une fois par `vers_takalaya.main`) ou un nom suivi d'un titre de noblesse numéroté (« james cecil 4th earl of
  salisbury ») est une notion ; « 9th », « 2nd duke », « 99 » restent écartés : juste +442, faux −23 (director +154, date of death +90,
  publication +77, date of birth +51) ;
- **titres** (`entites.fusionner_titre` compare les mots sans ponctuation, `mots_comparables`) : « Diagnosis: Death », « Strangers'
  Meeting », « My General's Women », « Help! Help! Police! » deviennent une notion ; « (Otto) » garde « otto » : +350, −25 ;
- **sujet_copule** (`entites._sujet_de_la_copule_au_titre`) : le titre écrit avant la première copule, le sujet de la copule est un autre nom
  propre → il prend la forme du titre, l'ancien nom devient alias (« Adieu Bonaparte or Bonaparte in Egypt (translit. Weda'an Bonapart)
  is », « Gérard Oury( born Max-Gérard Houry Tannenbaum; …) was », « Violette, Lady Gardiner(…), known professionally as Muriel Box,
  was ») ; la copule sans sujet prend le titre (« Wearing Velvet Slippers under a Golden Umbrella (Pronounced as …) is a 1970 Burmese film
  directed by Maung Wunna »), sauf si elle est l'auxiliaire d'un verbe dont le titre est déjà sujet (« Laurent Tirard( born …) is ») :
  +264, 0 ;
- **colles** (`dates.reparer_nombres_colles`) : « 1926- », « 1916may », « 1914–2001 », « 110210 » (« 1102 – 10 ») redeviennent des mots
  séparés (comptés sur les contextes : 2 832 intervalles, 1 720 tirets collés, 354 année+jour, 51 année+mois) : +180, −10 ;
- **titre_approche** (`entites._titre_approche_en_tete`) : « For Love of an Enemy is » sous « For the Love of an Enemy », « Unity railway
  station is » sous « Unity station » : +15, 0 ;
- **annees** : années de 32 à 999 après un mois (« 3 August 979 »), un ou deux nombres juste après le sujet (« Josephus (37 – 100) ») :
  +5, +8 — les « faux » sont presque tous justes (« Josephus →naissance→ 0037 » : le banc ne lit pas une année seule sous 1000,
  `analyser_date_texte("37")` reste `None` parce que `supervision_distante` compte sur « 851 » → rien) ;
- **marques** (« (d. 20 March 851) » est une mort) : +2, 0 ; **decoupe** : +1, 0 ; **nommant** (après « better known as », pas de lieu :
  « madame pasca →lieu_mort→ alix marie pasquier ») : −1, −13 ;
- **lieux_communs** (`vers_takalaya.lieu_plausible` : le `lieu` de bear / die / bury qui n'est pas un lieu devient `circonstance` ;
  « family », « line », « time »… ajoutés aux non-lieux de `regles/lieux.py`) : −3, −58 (place of death faux 90 → 48) ;
- **alias_sortie** (`entites.alias_de_la_premiere_phrase` : « (released in the US as Lulu the Tool) » → alias du titre, deux mots au
  moins) : +6, 0.
*Essayés et retirés* : un alias pour chaque chaîne de lieux fusionnée (« okemah oklahoma →alias→ okemah ») et pour chaque nom sans son
titre (« emperor shizong →alias→ shizong ») — +123 et +14 justes au banc, mais faux : la mesure suit `alias` dans les deux sens, « paris
france → paris ← paris texas » rend deux villes identiques, « haile gerima →nationalite→ ethiopia » comptait juste pour « United States »,
la couverture passait de 18 s à 400 s sur 1 000 questions et ses triplets « de longueur 0 » (sujet et objet confondus) de 6 à 62. Les
chaînes que `regles/lieux.py` pose déjà pour un lieu de naissance ou de mort ont le même défaut, en plus petit (ouvert, côté banc :
l'alias d'un lieu ne devrait pas être traversé vers un autre englobant). **Le total**, témoin toutes corrections coupées → variante, même
état de l'arbre : banc écrit juste 73,3 → **77,2 %** (22 815 → 24 027), faux 2,93 → **2,57 %** (912 → 799), non écrit 22,1 → 18,8 % ;
couverture stricte 77,0 → **81,0 %** ; compose 36,4 → **42,4 %** (4 575 → 5 334 sur 12 576). *Ce qui reste, côté entités* : la date
seule sans marque dans la parenthèse (« Thietmar (II) (– 3 August 979) » : le tiret est perdu par l'analyse, la date devient `moment` ; 249
parenthèses « (– date) » contre 494 « (date) » dans les contextes, d'où pas de règle par défaut), les titres coupés autrement que par la
ponctuation (« Holocaust 2000 (also released as The Chosen…) » : « the chosen » lu comme verbe), les objets fusionnés dans un nom plus
long (« okemah oklahoma », « representative chuck schumer » : 111 des 348 objets « pas une notion » — à traiter par l'identité,
pas par un alias).
*Deuxième vague (même jour, audit 2 af9eb19 ; commit c443914, 16 tests) — décidé.* Mesurée sans lecteur : avec lui, une correction qui
change les mots change les candidats, et la règle du lecteur signale des candidats sans prédiction (la passe de lecture est à relancer
après ces corrections). Chacune contre son témoin : **pays_lieu** (`lieux._pays_par_la_premiere_phrase` : la première phrase d'un article
de lieu ou d'organisation, « Pleshkovo is a rural locality … Altai Krai, Russia », « Glött is a river of Bavaria, Germany », donne
`pays` ; pas pour une personne ni une œuvre) +187 / +7, country écrit juste 321 → 499 ; **reste_du_nom** (« Abner Benaim (Panamá,
1971) » : le lieu que la fusion colle au nom n'est plus effacé par `ramener_sujet_au_titre`) +23 / −9 ; **partition** (« The original
music score was composed by Michel Colombier » → le film) +21 / +1 ; **lieu_avant_date** (« (Latacunga, 1903 – Caracas, 2002) » : la forme
symétrique seulement ; sans elle +6 / +15, « →lieu_naissance→ lady stafford ») +8 / −3 ; **ce_film** (« This film was … directed by »)
+5 / 0 ; **cause_mort** (`die{possession: attack}` → `die{cause: attack}`) +5 / 0. Ensemble, témoin des six → variante : banc écrit
juste 24 026 → 24 273 (78,0 %), faux 800 → 795 ; couverture 80,7 → 81,2 % ; compose 42,4 → 43,6 % (5 337 → 5 485). Pas traité :
`possession` pour « his queen Gaudiosa » (le conjoint : règle de parenté), les vrais faux du lecteur (≈ 304 dans l'audit 2).

**Le banc tracé, deuxième vague (26 octobre 2026 ; base canonique reconstruite avec entités, écriture, identité et lecteur appris :
juste 27 250, faux 982, non écrit 2 552, absent 336 ; `audit_banc.py --vague 2`, jugements dans `poc/mesures/audit_banc2.jugements.tsv`,
résultats dans `poc/data/mesures/audit_banc2.jsonl/.json/.txt`).** Le traceur ne recopie plus `operations_du_document` : il l'appelle
lui-même, avec chaque fonction d'étape et chaque règle enveloppées le temps de l'appel pour garder ce qu'elles produisent (les opérations
tracées sont celles de l'ingestion : vérifié sur les 122 faits tracés). Il rejoue le lecteur appris comme l'ingestion : la règle lit les
prédictions de la part du paragraphe (`lecteur/partNNNN.jsonl.gz`), la part posée dans `_CONTEXTE_INGESTION["part_en_cours"]` ; sans
modèle ni carte. Le tirage : 250 « non écrit » par relation, au prorata des « non écrit » du banc, 15 au moins pour chacune des dix relations
les plus lourdes (place of death 56, place of birth 40, mother 18, director 16, employer, country of citizenship, place of burial, composer,
educated at, country 15 chacune, les autres relations 30), et 150 « écrit faux » au hasard (graine 26) ; chaque fiche pèse le compte de sa
strate sur ses fiches lues (571 / 56 pour place of death) ; le taux « écrit juste » est repris de la première vague (99 %). Les 400 fiches
ont été lues une par une, mêmes jugements et mêmes étiquettes. **Ce que l'audit trouve.** Parmi les « non écrit », **55,6 % sont de vrais
manques** [50,3 ; 60,8] (122 oui, 30 partiel, 98 non) ; mais la part varie de tout au tout par relation : director 94 %, country 97 %, mother
89 %, employer 80 %, composer 77 %, educated at 73 %, autres 75 %, contre country of citizenship 40 %, place of death 30 %, place of burial 27 %,
place of birth 20 %. **Pour les lieux, la plupart des « non écrit » sont des phrases qui ne disent pas la relation** : place of death 39 non
+ 1 partiel sur 56 (70 % hors : « Gershwin moved to Hollywood », « Born at Eyüp Palace, Constantinople », « buried in Saint Thomas, Brno ») ;
place of birth 29 non + 6 partiel sur 40 (72 % non, 80 % en comptant les partiels pour moitié : « He died in St. Petersburg », « a Hong Kong
film director », la parenthèse « (1427 – 24 February 1475, Pforzheim) » qui ne donne que le lieu de mort) ; l'agent du lecteur estimait 20 sur
24 (83 %) sur le dev de la supervision. Parmi les « écrit faux », **54,0 % sont vraiment faux** [46,7 ; 61,7] (77 oui, 8 partiel), 18,7 %
justes sous une autre graphie (« sultan abdülaziz ottoman empire », « tenth duke francesco », « qing empire »), 17,3 % des manques (la valeur
d'une autre entité, ou une autre valeur vraie : Germany pour Robert Siodmak), 10 % hors (« born at Huddersfield » quand le jeu dit Leeds).
**Vrai rappel 91,9 %** [90,4 ; 93,1] (72,7 → 78,7 % estimé à la première vague) ; **vraie précision 97,1 %** [95,5 ; 98,2] ; ≈ 27 161
justes, ≈ 803 faux, ≈ 1 589 manques sur ≈ 29 553 faits exprimés. Vrais manques estimés par relation (compte × part) : autres ≈ 480,
place of death ≈ 170, mother ≈ 165, director ≈ 155, employer ≈ 105, place of birth ≈ 80, country ≈ 75, composer ≈ 65, educated at ≈ 55,
country of citizenship ≈ 50, place of burial ≈ 25.
**Les vrais manques par étape** (122 tracés, pondérés) : coréférence 34 (≈ 375), règle 36 (≈ 320), fusion 27 (≈ 305), rôle 23 (≈ 245),
spaCy 1, écriture 1 ; plus de « rejeu ≠ base » ni de « résolution ». Par relation (fusion / coréférence / règle / rôle) : place of death 3 / 2 /
6 / 5 ; mother 6 / 1 / 4 / 4 ; director 6 / 8 / 1 / 0 ; country 2 / 1 / 7 / 4 ; employer 0 / 0 / 8 / 2 ; composer 0 / 8 / 1 / 1 ; educated at 2 / 2 / 5 /
1 (la table entière et deux exemples par case : `audit_banc2.txt`). *Coréférence* (≈ 375) : « This film was written by Nino Stresa and
directed by Giuseppe Vari », « Created by producer Mark Burnett … », « The original music score was composed by Michel Colombier » — le
sujet implicite hors de la première phrase, « the film », « this film » ; un nom partiel (« semko », « jack ») ; un autre nom en sujet
(« born to King Mindon Min and Queen of Alenandaw (… Hsinbyumashin) ») — **entités** (`ramener_references`) et **identité**. *Règle* (≈ 320) :
« Jakab Industries was an Australian coachbuilder » (le pays d'une société par l'adjectif), « a Swiss architect and professor at the École
Polytechnique Fédérale de Lausanne », « a queen of the Mauryan Emperor, Ashoka », « He died in a car crash near Rake, West Sussex » (le lieu
après le lieu commun écarté), « after learning her craft under Suhasini » — **lecteur appris**, et `lieux.py` pour l'adjectif de pays.
*Fusion* (≈ 305) : l'objet collé à la suite de lieux (« santa cruz department bolivia », « old burying ground halifax nova scotia »), le
titre coupé (« Joan of France » → `joan` + `france`), un nom effacé par `ramener_sujet_au_titre` (« Abner Benaim (Panamá, 1971) » : Panamá
disparaît à cette étape ; « Dispatch (also known as 911 Nightmare) ») — **entités / écriture**. *Rôle* (≈ 245) : le lecteur écrit le parent à
l'envers (« His son …, Lamberto Bava » → `parent{enfant: mario bava, pere: lamberto bava}`), `direct` pour un compositeur (*Durval Discos*),
`nationalite` pour la parenthèse de naissance (« Luis de la Cerda (France, 1291 – …) ») ; l'extracteur écrit `possession` pour « his queen
Gaudiosa », « by his chief khatun Börte », `die{possession: heart attack}`, `put{lieu: Pharnacia}` (« put to death at ») — **lecteur
appris** et extracteur.
**Les vrais faux par source** (le rejeu du paragraphe de la phrase, la règle qui émet l'autre valeur ; jugés oui, partiel pour moitié ;
estimé × 982 / 150) : lecteur appris 46,5 (≈ 305), autre paragraphe 15,5 (≈ 100), `lieux.regle` 10 (≈ 65), parenthèse 6 (≈ 40), extracteur,
`oeuvres.regle`, dates 1 chacun. Par relation, le lecteur : father 13,5 (le père écrit avec la mère — « daughter of Constance, … Duchess of
Brittany, and her third husband Guy of Thouars » → `pere: constance` —, la grand-mère, l'oncle, le sujet lui-même), country of citizenship 9
(`bengal`, `england`, `france`, `uganda`), place of birth 4 (`festival paris cinéma`, `future`, `rouge`), director 4,5 (un acteur ou le
narrateur : `john payne`, `j. edgar hoover`) ; `lieux.regle` et la parenthèse : place of birth 12 sur 21 — le lieu de mort de la
parenthèse pris pour le lieu de naissance (« Amalie Auguste (Munich, 13 November 1801 – Dresden, 8 November 1877) » → `lieu_naissance →
dresden` ; « (Latacunga, 1903 – Caracas, 2002) » → `caracas`) — **entités / écriture** (`dates.liens_de_la_parenthese`, `lieux.py`) ; le
lecteur : **un parent doit être d'une génération au-dessus et du sexe du rôle, un lieu doit être un lieu** — **lecteur appris**.

**La supervision distante (§8.3.1, la nuit du 25 au 26 octobre 2026 : `poc/jeux/supervision_distante.py`,
`tests/test_supervision_distante.py`, données dans `poc/data/jeux/2wiki/supervision/`).** Le lecteur appris (§8.3.2) est un classifieur
« phrase avec deux entités marquées → relation ou aucune » ; il lui faut des phrases étiquetées. On les tire des faits de preuve de 2Wiki
sans les lire : pour le fait (Polish-Russian War, director, Xawery Żuławski), on cherche dans les paragraphes de la question la phrase
qui contient le sujet et l'objet — « Polish-Russian War is a 2009 Polish film directed by Xawery Żuławski » — et on suppose qu'elle dit la
relation. Un exemple = la phrase, le titre de l'article, le sujet et l'objet avec leurs positions en caractères, la relation, la source
(train ou dev), la question. **Les tolérances** : le sujet écrit (189 167 cas sur train), ou un pronom he/she/it dans l'article du sujet
(16 890), ou sous-entendu — le titre — dans la première phrase de l'article ou dans une phrase de `supporting_facts` (36 449 : « Charles
Peckham Day( born February 9, 1976) is an American actor » pour le sujet « Charlie Day ») ; l'objet écrit tel quel (181 573), par une date
sous une autre écriture (50 813 : « May 13, 1877 » / « 13 May 1877 » / « 1877 », comparées par `analyser_date_texte`, les années de 3
chiffres en plus), par l'adjectif du pays (5 980 : « American » pour « United States », tables `PAYS_DE_L_ADJECTIF` et `pays_canonique`
lues), par le nom court quand il ne désigne que lui dans le paragraphe (2 275 : « Bradbury »), sans titre de noblesse (509). **Les
négatifs** : dans la phrase d'un positif, un autre nom propre ou une autre date, qui n'est fait de preuve de ce sujet nulle part dans 2Wiki
(toutes les paires des 410 000 faits sont retenues à la première passe), un au plus par positif, relation « aucune ». Les relations
gardées : les 26 à ≥ 200 faits (train + dev) ; écartées creator 117, editor 85, presenter 73, has part 32, place of detention 13, student of
13, doctoral advisor 8, manufacturer 5. `train.json` (708 Mo) est lu en flux par blocs de 16 Mo (`lire_questions`) : 194 s en tout à 4
processus (première passe 39 s, train 140 s, dev 15 s).

**Le résultat** : train 242 506 positifs et 177 143 négatifs (250 Mo), dev 28 316 et 18 279 (jamais mélangés : dev est l'évaluation de
8.3.2). Par relation sur train : director 62 418, country of citizenship 36 104, country 33 010, date of birth 26 354, country of origin
17 857, publication date 12 837, date of death 12 300, father 8 569, place of birth 6 958, performer 6 702, spouse 5 066, composer 5 048,
mother 2 475, place of death 2 255, inception 719, educated at 590, occupation 568, award received 469, founded by 394, cause of death 390,
producer 306, sibling 269, employer 250, place of burial 208, child 195, publisher 195. **La part des faits de preuve sans aucune phrase**
(une mesure du jeu lui-même) : 2,3 % sur train, 3,8 % sur dev ; par relation, place of burial 20,5 %, father 16,6 %, mother 16,2 %, spouse
13,2 %, sibling 11,1 %, contre director 1,1 %, les dates 1,2 à 1,3 %, country 0,2 %. Deux causes lues sur dev : le contexte n'a pas
d'article du sujet sous la graphie de la preuve (« Alexander » pour « Alexander, Count Palatine of Zweibrücken » : le fait n'est écrit
que dans l'article du père, sans le nom du fils), et — corrigé — le nom court du sujet pris dans le père du même nom (« Benjamin Lewis
Vulliamy … his father Benjamin Vulliamy » : la recherche du sujet évite maintenant la position de l'objet ; father est passé de 18,2 % à
16,6 % de faits sans phrase sur train, 17,1 % à 14,3 % sur dev).

**L'audit, trois lectures de 100 positifs et 50 négatifs tirés au sort, chacune suivie d'un filtre mesuré sur le fichier entier.**
Lecture 1 (première construction) : positifs 87 / 100, négatifs 38 / 50. Les positifs faux : la nationalité d'un réalisateur lue sur la
phrase du film (« Zero Days is a 2016 American documentary film directed by Alex Gibney » : 37,5 % des positifs « country of citizenship »
venaient d'un autre article que celui du sujet) et le pays cité en passant (« umpired the match between Australia and South Africa »). Les
négatifs faux : l'année d'une œuvre (« is a 2019 comedy film » : c'est la date de publication — 40 053 des 52 992 négatifs-dates, 76 %),
« produced by Oliver Morosco » (producer), la parenthèse biographique, « December 30, 1958 in Brooklyn » (lieu de mort). Filtres : les trois
relations de pays ne se lisent que dans l'article du sujet ; un candidat négatif annoncé par un déclencheur (« son of », « his mother, »,
« produced by », « born », une parenthèse, un tiret, « is a … <année> <œuvre> ») est écarté. Lecture 2 : positifs 92 / 100, négatifs
45 / 50. Les positifs faux : la nationalité par pronom hors phrase de preuve (« He was president of the Royal Society of New Zealand » :
7 099 exemples, 4 faux sur 5 lus → écartés), le père dont le nom est un morceau du nom complet du sujet (« Michael Joseph Jackson » → « Joseph
Jackson » : 89 exemples, tous faux → écartés). Lecture 3 : **positifs 94 / 100, négatifs 44 / 50**. Les positifs faux qui restent : une
phrase qui cite le sujet et le pays sans dire la relation (« its U.S. theatrical run » pour le pays d'origine, « MNS candidate from Mumbai
North West » pour le lieu de naissance : 4 sur 6), une phrase cassée par le découpage de 2Wiki. Les négatifs faux qui restent : la région
dans le lieu de naissance (« born in St Austell, Cornwall » : 3 sur 6 → la fenêtre de « born » élargie à six mots, « interred » ajouté :
2 754 négatifs de moins), le second nom d'une coordination (« produced by Arthur A. Jacobs and Marc Frederic », « duo Sumitra Bhave – Sunil
Sukthankar »), « ashes were interred … at Columbarium of Memory » à huit mots du déclencheur. Après ces derniers filtres, 20 positifs
father / mother relus : 18 justes (« the heir-apparent to Emperor Aurangzeb » pris pour un père ; « Samsam al-Dawla » pris par le nom court
« al-Dawla »). **Ce que ça dit pour 8.3.2** : les positifs sont à ≈ 94 % justes, le bruit restant est le bruit classique de la supervision
distante (les deux noms sans la relation), surtout sur les relations de pays ; les négatifs sont « faciles » par construction (tout candidat
annoncé par un déclencheur a été retiré) : la précision du lecteur sur ces candidats-là ne se mesurera pas ici mais sur le banc 8.1.1.
Le mode de sujet (`sujet_mode`), la façon de reconnaître l'objet (`appariement`) et l'appartenance à `supporting_facts` (`phrase_de_preuve`)
sont dans chaque ligne : le lecteur pourra s'entraîner sur le sous-ensemble sûr (sujet écrit, phrase de preuve) et se mesurer sur le reste.

**Mesures de la nuit du 25 au 26 octobre, marcheur repris en main** (base extracteur2, test 2 474 questions, départ sur la question) :
démonstrations guidées + liens génériques + voisinage, marche gloutonne : **48,2 % exact / 37,6 % fondées**, éditabilité 93 / 100 (avant :
47,5 / 35,0 / 84). Le même modèle au faisceau 8 choisi par la probabilité seule : 49,0 / 38,6. L'alias gratuit : borne ≤ 4 pas 63,3 → 65,5 %,
modèle 47,5 / 37,3 (dans le bruit : la borne gagnée n'est pas convertie). Le renforcement n'apporte rien sur le test (état d'imitation
gardé) : retiré des passages. Le vérificateur v1 (oui/non par candidat, tronc gelé, 98 540 candidats dont 13,4 % justes) ne juge pas mieux
que la probabilité (validation 46,8 / 32,7 contre 46,6 / 35,0) ; comme filtre de refus, précision 48 % → 69 % en refusant 1 172 questions
sur 2 474 (718 justifiées : la base n'avait pas le chemin ; 454 non), exact 38,5 %, éditabilité 62 / 100 (le refus après édition compte
« autre »). Remplacé par le vérificateur v2 (classement par marche avec « aucun », traits du chemin), en mesure. Deux défauts corrigés :
le cache des démonstrations ne distinguait pas l'alias gratuit (indices de sorties faux : 46,6 % au lieu de 49,3) ; le vérificateur
empilait 140 000 états sur la carte (16 Go) → en flux. Vitesse : encodage Python par question au faisceau 158 → 40 ms (cache des blocs
par nœud), validation 269 → 8 s (gloutonne pendant l'imitation).

**L'identité des entités (26 octobre 2026, §8.2.1 ; `poc/ingestion/identite.py`, `poc/tests/test_identite.py`, une ligne dans
`vers_takalaya.operations_du_document`).** Le mal mesuré : une personne existe dans takalaya sous plusieurs graphies (« charles joel saunders » /
« charles saunders », « king edward iv of england » / « edward iv »), les règles écrivent `parent{enfant: X, pere: Y}` vers la graphie Y lue dans
la phrase, et la biographie de Y (naissance, lieu de naissance) est sur la graphie de SON article : le marcheur arrive sur un père sans biographie
(« father → place of birth » : 3 justes sur 22 possibles). La graphie canonique était la plus longue (`parente.canonique`), pas celle de l'article.
Fait : **(1) un index des articles** (`identite.Index`) : forme normalisée → forme canonique (= `entites.forme_du_titre`, ce que la base appelle
déjà le titre) → titre, par niveau — 0 le titre normalisé ; 1 les formes dérivées sûres (coupure à la première virgule si la suite est un titre
apposé ou un ordinal : « Siemowit III, Duke of Masovia » → « siemowit iii », pas « Plainfield, New Jersey » → « plainfield » ; la forme régnale
« philip ii of spain » → « philip ii », « sigismund iii vasa » → « sigismund iii » ; sans le titre de personne devant quand le reste désigne une
personne : « Prince Alexander of Liechtenstein » → « alexander of liechtenstein », pas « King Kung Fu » → « kung fu ») ; 2 sans le deuxième prénom
(« Charles Joel Saunders » → « charles saunders »). Deux titres de même forme canonique (« Charles Saunders (director) » et « (footballer) ») sont
UNE entrée, comme dans la base. Sauvé en tableaux numpy (un bloc d'octets trié et ses décalages, recherche dichotomique), relu par mmap — donc
partagé entre les ouvriers de l'ingestion sans copie. Les 384 857 titres de `2wiki-tout` : 353 742 canoniques, 407 152 formes, construits en 6 s,
chargés en 5 ms (`poc/data/corpus/2wiki-tout.identite/`). **Le monde** : le même index sur les 6 407 814 titres de Wikipédia (5 753 476 canoniques,
5 804 666 formes de niveau ≤ 1, 87 s, 580 Mo sur le disque, sous-dossier `monde/`), qui ne sert pas à rattacher mais à voir qu'une mention est
ambiguë même quand le corpus ingéré n'a qu'un candidat : « richard ii » ne mène qu'à « Richard II, Duke of Normandy » dans 2wiki-tout, mais le
monde a aussi Richard II of England, of Capua, of Gaeta — la mention n'est pas rattachée ; une page « X (disambiguation) » ou un homonyme entre
parenthèses (« Richard Long (courtier) ») compte aussi, sauf pour un nom régnal (« Edward IV (play) » est une œuvre sur le roi). Le dump HF de
Wikipédia (20231101.en) manque des titres : « Louis XIV », « Patrick Stewart », « Matilda of Boulogne » n'y sont pas (la page « (disambiguation) »
y est) ; les redirections (`enwiki-latest-redirect.sql.gz`, 150 Mo, plus `page.sql.gz`, 2 Go, pour les titres des ids) ne sont pas prises.
**(2) Le rattachement d'une mention** (`rattacher`, `rattacher_detail`) : la mention telle quelle, puis sans son titre de personne devant ou
derrière (« king edward iv of england » → « edward iv of england » ; « charles i duke » → « charles i »), puis sans son deuxième prénom ; une
variante garde deux mots au moins (« prince max » ne donne pas « max ») ; à chaque essai, les candidats de l'index au meilleur niveau : un seul →
lui ; plusieurs → l'article courant s'il en fait partie, sinon rien. Les gardes, chacune posée sur une famille d'erreurs lue dans un échantillon :
une mention qui est le début du titre de l'article courant suivi d'un titre, d'un ordinal, d'une particule ou d'un numéral romain est l'article
(« johann christoph » dans « Johann Christoph Bach », « humphrey i » dans « Humphrey I de Bohun » — mais pas « kansas city » dans « Kansas City
Stomp ») ; une mention qui complète un mot de parenté (« his father John Barrymore », « the cousin of Sir Paul Methuen », « born to X and Y », le
mot de parenté jusqu'à quatre gouverneurs plus haut) n'est jamais l'article courant ; une mention suivie d'un ordinal, d'un numéral, d'un titre ou
d'un « of X » non rattaché est tronquée (« son of walter aston [1st lord aston of forfar] » dans l'article du 2e lord) : laissée à la règle de
parenté ; le deuxième prénom ne se retire que vers l'article courant (« frank baden powell » n'est pas « Frank Powell ») ; un titre entre
parenthèses (« Richard Cayley (Royal Navy officer) ») n'est atteint que par la mention exacte ; les titres civils (« mr. », « chief », « general »)
sont retirés sans servir à chercher (« mr. beverly hills » n'est pas l'actrice) ; les titres sexués doivent s'accorder (« prince michael of kent »
n'est pas « Princess Michael of Kent »). **(3) Dans l'ingestion**, après la fusion des noms propres et du titre et avant les groupes connus : chaque
nom propre, ou suite « nom propre of nom propre » (« king edward iv » + « of » + « england »), rattaché prend pour base la canonique ; la suite est
fusionnée en un mot ; le titre de personne retiré reste un mot NOUN devant le nom (« king »), pour que `parente._titre_devant` lise encore le sexe
(`pere`, et `mere` pour l'autre parent) ; la graphie d'origine est un lien `alias` depuis la canonique, une fois par document. L'index est choisi
par `CORTEX_IDENTITE` (un dossier, ou `sans` pour mesurer sans ; absent : l'index de 2wiki-tout s'il existe) ; les tests tournent sans identité
(`poc/tests/conftest.py`) et `test_identite.py` pose le sien.

Mesuré sur les 54 957 paragraphes de `2wiki-contextes` (`identite.py --mesurer`, 74 s) : 739 671 mentions examinées ; 290 459 (39 %) sont déjà
la canonique ; **3 464 changent de graphie** (1 826 par une forme dérivée du titre, 1 120 par le titre de personne retiré, 167 les deux, 353 par le
deuxième prénom dans l'article courant) ; 394 207 ne sont pas rattachées : 320 628 inconnues de l'index (des personnes, lieux, œuvres sans
article dans 2wiki-tout : 81 %), 27 968 homonymes dans le monde, 4 994 d'un seul mot, 2 062 deuxièmes prénoms hors de l'article, 1 901 ambiguës
dans le corpus, 304 titres désambiguïsés ; 51 541 suites incomplètes. **Les 200 rattachements lus un par un** (tirage graine 1 ; trois échantillons
précédents à 82 %, 93,5 % et 93,5 % ont chacun donné les gardes ci-dessus) : **196 justes (98,0 %), 3 faux, 1 douteux** — les faux : « prince
michael of kent » → sa femme et « lady william paget » → son mari (d'où la règle du sexe, 4 rattachements retirés dans tout le corpus), « the
secret service series » → le film « Secret Service of the Air » ; le douteux : « baroness burdett-coutts » → l'article « Burdett Coutts ». Cible
≥ 95 % : atteinte. Deux bases réingérées avec le même code (la coréférence de §8.2.2 incluse, non commitée au moment de la mesure ; 3 ouvriers,
42 s) : `2wiki-contextes.sans-identite.rkyv` (`CORTEX_IDENTITE=sans`) et `2wiki-contextes.identite.rkyv`.

| sans identité → avec | sans | avec |
|---|---|---|
| notions / liens `alias` / liens de profil / événements | 376 920 / 27 855 / 1 516 628 / 313 912 | 374 983 / 27 044 / 1 513 758 / 314 011 |
| couverture stricte (31 120 triplets, alias à zéro saut) | 76,78 % (23 893) | **77,05 % (23 977)** |
| questions entièrement couvertes / ancres | 53,7 % / 81,4 % | 54,2 % / 81,5 % |
| father / mother / spouse | 59,7 % / 63,2 % / 62,7 % | **60,6 % / 64,5 % / 63,1 %** |
| sibling / child / date of birth / country of citizenship | 62,3 / 49,5 / 92,6 / 89,0 % | 64,2 / 50,5 / 92,9 / 89,4 % |
| director / place of birth / place of death | 80,7 / 71,6 / 60,1 % | 80,7 / 71,5 / 59,9 % |
| compose (`--jeu dev.json`) | 35,4 % (4 446), 459 fausses | **36,2 % (4 555)**, 485 fausses |
| compose : inference / compositional / bridge_comparison | 215 / 919 / 1 379 | 275 / 952 / 1 389 |
| compose : « saut vide : father » / « mother » | 1 409 / 502 | 1 357 / 472 |

Les notions baissent de 1 937 (des graphies fusionnées dans leur canonique) et les alias de 811 : la règle de parenté n'écrit plus d'alias pour
une graphie déjà canonique, l'identité en écrit au plus 3 464. Compose : 124 questions gagnées (40 « saut vide : father », 23 « mother », 16
comparaisons, 9 « mort », 9 « lieu_die », 8 « naissance » : le fait est maintenant sur le nœud qui porte la biographie), 15 perdues — 5 réponses
fausses (« aunt of Elisabeth, Countess of Vermandois » : « william aigret » au lieu d'Eleanor of Aquitaine), 3 « ambigu : father / mother » (deux
événements `parent` coexistent, l'un vers la canonique, l'autre vers une graphie que l'identité n'a pas rattachée), 7 « saut vide » (le fait est
passé sur la canonique, le lecteur de `compose.py` lit l'autre graphie). Rien ne baisse hors place of birth / death (−2 chacun) et les 26 réponses
fausses de plus. **Ce qui reste** : les 81 % de mentions inconnues de l'index (l'index de Wikipédia entier comme index principal, et non seulement
comme monde, les couvrirait en partie — à mesurer avec le même protocole) ; les 28 000 homonymes du monde et les 51 500 suites incomplètes, laissés
à la graphie la plus longue de la règle de parenté ; les redirections de Wikipédia ; les titres absents du dump HF. Tests : `test_identite.py`
(3 tests : les formes d'un titre et les variantes d'une mention ; l'index — exact, sans parenthèse, dérivée, ambiguïté, un seul mot, sauvegarde et
rechargement, monde, sexe ; l'ingestion d'un paragraphe où le père est écrit « Edward IV » puis « King Edward IV of England » dans l'article
« Richard of Shrewsbury, Duke of York » : `parent{…, pere: edward iv of england}` et l'alias) ; 128 verts sur `poc/tests`.

**Suite (26 octobre 2026, nuit) — trois corrections.** Protocole : un instantané du code de `poc/` (le même pour toutes les variantes, seuls
`identite.py` et `regles/parente.py` changent), ingestion sans lecteur appris (`CORTEX_SANS_LECTEUR=1`, la carte est à l'agent du lecteur), le
nombre de documents vérifié à 54 957 (une première série était fausse : les fichiers de prédictions du lecteur à la racine des parts doublaient
les parts, 1 127 376 documents), puis le banc corrigé (`banc_extracteur.py`, commit 7dc9d6c), `couverture.py`, `compose.py`. Témoin T = sans
identité ; H = `identite.py` et `parente.py` du commit 66c5a3c avec leur index ; V = l'état ci-dessous.
- **(1) L'ordinal et la marque de génération distinguent deux personnes.** Le défaut : « Alexandre Berthier, 3rd Prince of Wagram » donnait la
  forme « alexandre berthier » (coupure à la virgule), le même nœud que son père le 2e prince — des chemins de longueur 0 père → fils. Fait :
  aucune forme dérivée ne retire un ordinal (« 3rd »), un numéral (« II ») ou une marque de génération (« Jr. », « Senior », « the Younger /
  Elder ») ; une mention suivie d'une telle marque est tronquée (« pieter brueghel [the elder] », laissée à la règle de parenté) ; une mention
  n'est jamais l'article courant quand il ne lui manque qu'un ordinal (« stephen moore » n'est pas « Stephen Moore, 1st Earl Mount Cashell »).
  La forme coupée (« john grey » pour « John Grey, 1st Baron Grey of Codnor ») est gardée au **niveau 3** : jamais une cible, seulement la preuve
  que le nom en désigne plusieurs (« sir john grey » n'est plus rattaché à l'article « John Grey » : compose répondait 1459 pour la mort du père
  d'Edmund Grey, 1er comte de Kent, au lieu de 1439). Dans la règle de parenté, un morceau du titre suivi d'un ordinal que le titre n'a pas
  n'est plus l'article : « Compton was the second son of George Compton, 4th Earl of Northampton » (article du 6e comte) écrivait enfant =
  parent, donc rien ; maintenant `parent{george compton 6th earl…, pere: george compton 4th earl of northampton}`. **Chemins de longueur 0 :
  T 38, H 51, V 38** — ce que la base avait sans identité.
- **(2) Un seul événement de parenté par parent.** `parente.canonique` prend la désignation qui est le titre d'un article
  (`identite.canonique_connue`) : « edward iv of england king of england » → « edward iv of england », les autres en `alias`. Trois gardes,
  chacune posée sur une mesure : un mot seul n'est jamais pris (sans elle, « charles » devenait le père de tous les Charles : compose 487 → 519
  fausses, « ambigu : father » 63 → 72) ; une forme plus courte n'est prise que si les désignations plus longues ne lui ajoutent que des titres
  (« john grey 1st baron grey of codnor » ne devient pas « john grey ») et si le nom n'a pas d'homonyme dans l'index ou le monde. Effet propre,
  mesuré contre la même identité sans `canonique_connue` : compose +12 justes, +7 fausses, « ambigu : father » 65 → 66, chemins de longueur 0
  41 → 38. **Les « ambigu : father / mother » ne tombent pas** (T 63 / 13, H 62 / 15, V 66 / 15) : les 6 nouveaux sont des événements
  contradictoires déjà écrits, que le rattachement amène sur le même nœud (« engelbert count of nevers » : mère « elizabeth of nevers » et
  « elisabeth countess of never », la seconde lemmatisée ; « louis xii of france » : un `pere: marie of cleves` écrit dans un autre article).
- **(3) Wikipédia entier comme index principal : écarté.** Index des 6 407 814 titres plus ceux de 2wiki-tout (5 784 730 canoniques, 97 s) :
  4 790 rattachements au lieu de 3 156 sur 2wiki-contextes (+1 715, « inconnue » 317 209 → 119 790). Lus à la main sur 200 des rattachements
  en plus : **environ 125 justes (≈ 62 %)**, cible 95 %. Les faux : les noms régnaux nus (« king henry ii » → la page « Henry II », que le dump
  HF garde sans « (disambiguation) » : une trentaine), « lady margaret hamilton » → l'actrice, « dr. john watson » → un homonyme, « part iv » →
  « Part IV of the Albanian Constitution ». En base : chemins de longueur 0 47 (au lieu de 38). L'index reste celui de 2wiki-tout, avec
  Wikipédia comme monde.

| même instantané | T (sans identité) | H (66c5a3c) | V |
|---|---|---|---|
| banc écrit juste / faux | 23 663 / 846 | 23 652 / 859 | **23 694 / 853** |
| banc father juste / faux | 2 372 / 59 | 2 330 / 67 | **2 374 / 62** |
| banc mother / spouse (juste / faux) | 734 / 31 · 777 / 73 | 752 / 35 · 774 / 73 | 752 / 35 · 773 / 73 |
| banc child / sibling (juste / faux) | 48 / 4 · 67 / 4 | 48 / 4 · 67 / 4 | 48 / 4 · 67 / 4 |
| chemins de longueur 0 / couverture stricte | 38 / 79,62 % | 51 / 79,83 % | **38** / 79,78 % |
| compose justes / fausses | 5 000 / 476 | 5 096 / 502 | **5 125 / 509** |

Contre la cible : écrit faux baisse contre H (859 → 853) mais pas contre T (846 → 853 : mother +4, father +3) ; écrit juste monte sur
father (+2) et mother (+18), pas sur spouse (−4), child et sibling (égaux). Compose : +125 justes, +33 fausses contre T. Les 40 fausses
nouvelles, classées (`fausses.py` de la session) : 17 sont la bonne personne sous une graphie à titres que la comparaison refuse (« peter i
duke of bourbon » pour « Peter I », « louis x france king france »), 18 un fait d'aval faux (le lieu ou la date du parent maintenant atteint :
« dresden » pour Munich), 5 étaient justes dans T — 2 « aunt » (la sœur rendue est l'autre : William Aigret au lieu d'Eleanor of Aquitaine), 3
où la réponse est la même mais l'alias qui la validait a changé de nœud. L'index par défaut (`poc/data/corpus/2wiki-tout.identite/`) est
reconstruit avec ce code (404 672 formes, monde 6 270 457). Tests : `test_identite.py` (ordinaux, générations, niveau 3, `canonique_connue`),
`test_parente.py` (le cas Compton).

**Le lecteur intégré (26 octobre 2026, §8.3.2 ; `poc/ingestion/passe_lecteur.py`, `regles/lecteur_appris.py`, `lecteur.py`,
`entrainer_lecteur.py`, `jeux/supervision_distante.py --declencheurs`, `tests/test_lecteur.py` ; commits ccc74f8, 33be982).** Décidé.
*Le défaut* : la règle du lecteur appris chargeait le modèle sur la carte dans chacun des 12 ouvriers de l'ingestion (690 Mo chacun) ; la
base Wikipédia-01 s'est arrêtée sur `CUDA out of memory`. *Ce qui est fait* : **une passe de lecture séparée**. Pour une source, 7 ouvriers
sur le processeur refont, part par part, le chemin exact de l'ingestion jusqu'à la règle (`operations_du_document`, mêmes groupes nominaux,
mêmes titres) et rendent les candidats que la règle soumettrait (une paire sujet / objet dans une phrase : « pervert » / « jonathan yudis ») ;
UN processus tient le modèle sur la carte, les prédit par lots et écrit `<parts>/lecteur/partNNNN.jsonl.gz` — une ligne par candidat :
document, phrase, sujet, objet, relation la plus probable, confiance, et une empreinte (blake2b de 8 octets du titre, de la phrase en jetons
et des deux étendues) ; les seuils par relation vont dans `lecteur/seuils.json`. Les fichiers sont dans un sous-dossier : à la racine,
`part0000.lecteur.jsonl.gz` était lu comme une part d'analyse (1 024 « parts » au lieu de 512 pendant quelques minutes). Pendant l'ingestion,
la règle ne charge plus aucun modèle : elle recalcule les candidats de son paragraphe, retrouve chaque prédiction par son empreinte dans le
fichier de la part en cours (une ligne dans `vers_takalaya._travail_operations` : `_CONTEXTE_INGESTION["part_en_cours"]`), applique le seuil,
écrit au format des règles ; sans fichier, elle n'écrit rien et le dit une fois ; un candidat sans prédiction est compté et dit par part.
Deux tours, parce que `ramener_references` se sert des faits déjà lus : le tour 2 refait le chemin avec les prédictions du tour 1 ; sur
2wiki-contextes il trouve 0 candidat nouveau, et l'ingestion n'en signale aucun manquant. *Débit* : 2wiki-contextes, 512 parts, 54 957
documents, 1 072 788 candidats (169 978 phrases) en 38 s au tour 1 (carte 19 s, 56 427 candidats/s), tour 2 27 s ; 26 Mo de prédictions.
Wikipédia, 7 parts (50 715 documents) : 8 424 788 candidats (1 095 972 phrases) en 863 s, dont 127 s sur la carte — 0,49 part/min, donc
≈ 17 h 30 pour les 512 parts à 7 ouvriers ; le goulot est le chemin de l'ingestion lui-même (0,73 s par document sur les 300 premiers de
part0000, dont 7 % pour la règle du lecteur et 34 % pour `lieux._dependants`), pas la carte. Une campagne Wikipédia doit passer part par
lot de 24 (`--parts-debut`, `--parts-max`), comme `wikipedia_par_etapes.py`, pour que les groupes nominaux soient ceux de l'ingestion.
**Les relations faibles, par les données** : *les déclencheurs sûrs* — dans les paragraphes de train (hors phrases déjà étiquetées, hors toute
phrase d'un paragraphe de dev), une phrase de l'article d'une personne dont le sujet est l'article (nom écrit, pronom, première phrase) et où
un nom propre suit immédiatement « born in », « died in/at », « buried in », « his mother, », « son of A and B » (A père, B mère), « his
brother », « his son », « studied at », « graduated from », « worked for » (objet d'organisation seulement), « music composed by » : 28 398
positifs (place of birth 14 202, educated at 2 873, place of death 2 721, sibling 2 184, composer 1 639, child 1 610, father 1 239, mother 857,
place of burial 715, employer 358), 114 s à 7 processus. Deux audits de 50 par relation lus à la main. Lecture 1 : les objets coupés
(« [Cairo] University », « [Mexico] City »), « died in 1910, and is buried in Belfast » pris pour le lieu de mort, « He married X, daughter of
A and B » (B est la mère de X), « works by Scriabin » pris pour un employeur. Filtres : l'objet prolongé de sa tête (University, School, City,
Cemetery…), l'écart entre le déclencheur et l'objet sans « and / buried / born », aucun nom propre entre le sujet et un déclencheur de parenté,
« married » interdit avant « daughter of ». Lecture 2 (après filtres) : child 48 / 50, composer 48, educated at 46, place of birth 48, place of
death 49, place of burial 46, sibling 48, mother 47 (2 ordres inversés « daughter of María … and Carlos »), father 43 (3 inversés, 4 objets
« Puerto Rican », « Sultan », « Kurdish », « Manager » — filtrés ensuite), employer 41 (personnes, objets coupés — restreint ensuite aux noms
d'organisation : 535 → 358). *Les candidats* : à l'ingestion, « born in St Austell, Cornwall » est UN mot `st austell cornwall`
(`fusionner_noms_propres` relie l'apposition), alors que la preuve ne marque que « St Austell » : à l'entraînement, l'objet d'un lieu couvre
maintenant sa chaîne « , Région, Pays » (`lecteur.fin_de_la_chaine_de_lieux`). **F1 par relation sur dev, petit modèle avant → après**
(avant réévalué avec les chaînes) : place of birth 0,686 → 0,706, place of death 0,545 → 0,580, child 0,508 → 0,582, employer 0,405 → 0,469,
place of burial 0,436 → 0,467, sibling 0,532 → 0,538, educated at 0,765 → 0,773, mother 0,788 → 0,789, composer 0,775 → 0,769 ; micro 0,920 →
0,921. Les chaînes seules (sans déclencheurs) : child 0,386, employer 0,417 — le gain de ces deux-là vient des déclencheurs. Le rappel sur dev
reste bas parce que dev est lui-même de la supervision distante : sur 24 « place of birth / death » de dev manqués, lus, 20 phrases ne disent
pas la relation (« she led a quiet life in Florence », « king of Babylon »). MiniLM (0,933 micro) reste à 1,2 point : pas de bascule (la règle
était > 3 points). Le modèle installé : `poc/data/modeles/lecteur.pt` = `lecteur.petit.v2.pt`. **De bout en bout**, 2wiki-contextes, même
arbre, coup sur coup, 7 processus (8 au plus sur la machine partagée) : témoin sans lecteur (`CORTEX_SANS_LECTEUR=1`) → avec la passe.
*Banc* : écrit juste 24 150 → 27 333 (77,6 → 87,8 %), écrit faux 689 → 906, non écrit 5 826 → 2 547 ; par relation (juste) director 85,0 →
96,2 %, father 74,8 → 89,5, spouse 65,6 → 88,5, country 49,8 → 84,8, performer 60,1 → 85,9, composer 21,8 → 55,7, educated at 34,5 → 52,2,
country of citizenship 79,9 → 88,7, country of origin 83,6 → 91,2, place of birth 54,3 → 64,0, mother 65,6 → 75,6, cause of death 6,4 → 35,9,
place of death 32,5 → 35,0, place of burial 27,6 → 29,5, employer 4,7 → 10,1, child 45,8 → 46,7, sibling 64,2 → 67,0. Les faux montent surtout
sur father (61 → 147), country of citizenship (41 → 108), place of birth (109 → 164), composer (1 → 24) : une part sont des graphies (« Erik »
pour « Erik the Red », « holy roman emperor henry iii »), d'autres de vraies erreurs (« Inanna » comme père, « born Daniel Faid Hamidou » pris
pour un lieu — filtré, comme un nom de mois). Les seuils calés à 95 et 97 % de précision sur la validation (au lieu de 90 %) : juste 27 052 /
faux 844, puis 26 834 / 795 — la hausse des faux ne disparaît pas sans perdre la moitié du gain ; gardé 90 %. Restreindre la nationalité aux
pays connus (`lieux.PAYS`) : 143 justes de moins pour 15 faux de moins, retiré. Sur les 28 exemples « règle » de `audit_banc.txt`, le lecteur
en écrit 18 juste (« directed by J. Walter Ruben », « son of Lugaid Íardonn », « Świętosława of Poland », « Lăpuș in Romania »), 2 faux.
*Couverture stricte* : 84,2 → 88,9 % des triplets, questions entières 66,7 → 75,9 %. *Compose* (`dev.json`, 12 576 questions) : justes 5 336 →
6 519 (42,4 → 51,8 %), fausses 505 → 869 ; « saut vide : father » 1 326 → « ambigu : father » 1 475 — le lecteur écrit plusieurs pères pour un
même enfant (graphies non rattachées, ou un faux), et compose refuse ; c'est le prochain levier, côté identité. **Ouvert** : la cible « juste ≥
90 % par relation » n'est atteinte que pour director, dates, country of origin ; « faux sans hausse » n'est pas tenu (+217).

**Le lecteur intégré, deuxième vague (26 octobre 2026, commit ca7063d).** Décidé. *L'évaluation propre* : dev de la supervision est lui-même
étiqueté à distance ; 60 positifs par relation faible lus à la main (`poc/data/jeux/2wiki/supervision/dev.propre.jsonl`, champ
`dit_la_relation`) : la phrase dit la relation pour place of birth 30 / 60, place of death 29, place of burial 18, mother 56, employer 50,
composer 47, educated at 46 ; 30 faux positifs par relation lus (prédits par l'un des deux modèles, étiquette de dev autre) : vrais pour
place of birth 11 / 30, place of death 22 / 24, burial 7 / 7, mother 25 / 30, composer 11 / 30. F1 propre (précision corrigée par ces
deux lectures, rappel sur les positifs qui disent la relation), petit / MiniLM v2 (33,8 M de paramètres, 135 Mo, 4 446 phrases/s contre
27 596) : place of birth 0,858 / 0,786, place of death 0,649 / 0,549, burial 0,714 / 0,756, mother 0,709 / 0,823, employer 0,148 / 0,077,
composer 0,876 / 0,890, educated at 0,606 / 0,722 ; moyenne 0,651 / 0,658 (+0,7 point, sous les 2 points demandés) : **MiniLM non retenu**
(il gagne sur mother et educated at, perd sur les lieux ; sur Wikipédia il coûterait ≈ 70 h de carte). *Les faux lus* (40 par relation sur la
canonique) : father — 5 viennent des règles, 5 graphies de la bonne personne, 9 morceaux de nom (« 1st prince », « duke archipelago »),
4 le sujet lui-même (« vermudo iii » père de « bermudo iii »), 17 vraies erreurs ; place of birth — 101 / 170 existent sans lecteur, ceux du
lecteur sont des non-lieux (« collins english dictionary », « dor », « antony », « new york times ») ; director — l'analyse coupe « black-
and- white » en deux phrases et le vrai réalisateur n'est le candidat d'aucune paire, le lecteur en écrit un autre. *Corrigé* : la phrase
coupée au tiret est recollée (`lecteur.phrases_recollees`) ; à l'écriture (`relation_corrigee`) : le sens (« his son X » lu father →
child), le sexe (titre, ou prénom compté dans les pères et mères de train : `lexiques.json`, `supervision_distante.py --lexiques`),
le lieu après in / at / near / from et connu (lexique de 18 397 lieux de train, `lieux.LIEUX_CONNUS`, tête de lieu ou type de division),
le pronom (« he » sujet d'un director, « it » d'un father : non), l'objet fait de titres ou d'ordinaux, le sujet carrefour (un mot, ou titre
+ un mot, sauf le titre de l'article), la génération dans une même lignée (le père d'« adolf iii » n'est pas de rang ≥ 3). Mesurés et retirés :
nationalité restreinte aux pays du lexique (32 justes de moins pour 8 faux de moins), objet de personne qui ressemble à un lieu (21 justes de
moins, 2 faux de plus), objet contenu dans le nom du sujet (justes en baisse). La passe refait tout quand le code d'ingestion change
(empreinte des `.py`). *Bout en bout*, HEAD 3e27a67 avec la consolidation, témoin `CORTEX_SANS_LECTEUR=1` → lecteur, coup sur coup, 0
candidat sans prédiction : banc juste 24 273 → 27 289 (78,0 → 87,7 %), faux 795 → 932, non écrit 5 593 → 2 553 ; father 74,6 → 87,9 %
(faux 65 → 173), mother 65,4 → 75,3 (36 → 49), country of citizenship 76,5 → 87,0 (106 → 145), place of birth 54,6 → 62,2 (105 → 117),
place of death 34,1 → 36,4 (45 → 45), composer 29,8 → 60,3 (2 → 21) ; compose justes 5 485 → 6 923 (43,6 → 55,0 %), fausses 512 → 854.
La consolidation met à 0 10 057 faits « père » avec le lecteur contre 149 sans : le lecteur écrit encore plusieurs pères par sujet — c'est
la précision du père qui reste le premier chantier. **Ouvert.**

**La consolidation (26 octobre 2026 ; `poc/ingestion/consolidation.py`, `tests/test_consolidation.py`, une ligne dans `vers_takalaya.main`
après l'ingestion et avant `base.sleep()`).** Décidé pour le père et la mère ; mesuré et non retenu pour les dates et les lieux. *Le
problème, sur un cas* : la base canonique 2wiki-contextes donne à `joan ii of navarre` cinq pères — `louis x`, `louis x france`,
`louis x france king france` (trois graphies du même homme), `philip v` et `joan` (deux erreurs de lecture, la seconde est le sujet lui-même) ;
le répondeur composé refuse alors de choisir : « ambigu : father » sur 1 475 questions du dev, « ambigu : mother » sur 71. *La mesure
d'abord* — un sujet « à plusieurs valeurs » a deux valeurs ou plus à compte non nul pour une relation qui n'en admet qu'une : père 10 295
sujets sur 22 240, mère 1 045 / 5 604, naissance 1 825 / 31 810, mort 3 090 / 24 945, publication 6 789 / 24 598, lieu de naissance
1 911 / 10 844, lieu de mort 629 / 3 910 ; nationalité 6 082 / 31 269 et pays 4 097 / 20 364 (là, plusieurs valeurs sont souvent vraies :
`otto von habsburg` a six nationalités ; non consolidés). Échantillons de 50 lus (tirés au hasard, graine 1) : *père* — 7 seulement des
graphies de la même personne (`gundioc` / `gundioc of burgundy`), 28 avec au moins une valeur fausse (`louis of lower lorraine` : `charles duke
of lower lorraine` au compte 2, `louis`, `king lothair`, `hugh capet`), 15 sujets qui ne sont pas une personne mais un carrefour (`duke savoy`,
`berlin`, `solicitor`, `laodice` : plusieurs hommes sous une notion), 0 avec deux pères vrais ; *mère* — 21 graphies (`renée saint- cyr` /
`renée saint cyr`), 23 fausses, 6 carrefours ; *naissance* — 3 dates compatibles (1892 et 1892-06-20), 26 incompatibles pour une personne,
21 carrefours (`president` : 37 dates) ; *mort* — 10 compatibles, 22 incompatibles, 18 carrefours ; *publication* — 5 compatibles, ≈ 20
fausses, ≈ 25 œuvres homonymes (`wuthering heights` : 1920, 1948, 1959) ; *lieu de naissance* — ≈ 12 une chaîne et son maillon ou son
englobant (`winnipeg manitoba` et `canada`), 3 graphies (`berlin` / `berlin-`), ≈ 30 fausses (`district`, `mary montagu`), 5 carrefours ;
*nationalité* (30 lus) — 18 légitimes ou État et nation, 8 fausses (`citadel`, `cavalier`), 4 carrefours. **Les règles**, pour chaque sujet
et relation à plusieurs valeurs. Les valeurs sont rangées en *grappes* : une valeur maximale et ses formes réduites (pour une personne, une
graphie dont les mots sont dans ceux de la maximale, après `identite.normaliser` ; pour une date, la même moins précise). (a) *graphies* :
dans une grappe, une seule valeur reste lue — `identite.canonique_connue`, sinon la plus longue — et les autres passent à compte 0 avec un
lien `canonique →alias→ autre` (pas d'alias vers un mot seul : « john →alias→ » ferait de tous les John un seul homme). (b) *dates* : la
plus précise reste. (c) *choix* entre grappes incompatibles : une grappe faite seulement de fragments du nom du sujet perd (`robert count`
et `robert` pour père de `robert count of eu` : le sujet mal lu ; mais `george nevill` reste candidat pour `george nevill 12th baron
bergavenny`, un père porte souvent le nom du fils) ; puis celle écrite dans l'article du sujet (provenance de l'événement dont le titre a la
forme du sujet ; un lien de profil n'a pas de provenance) ; puis la plus comptée (le compte de la maximale plus celui de ses graphies de
deux mots ou plus) ; à égalité, toutes restent. Un sujet dont les événements viennent de deux articles homonymes (`philip of ibelin` :
« (died 1318) », « (died 1304) », « (1180–1227) ») n'est pas tranché. Rien n'est supprimé : les perdants sont à compte 0 (`set_compound_count`,
`replace`), visibles, ignorés des lecteurs. **Chaque règle seule**, appliquée à la base canonique chargée (banc écrit juste / faux ; compose
justes / fausses / ambigus ; avant : banc 27 250 / 982, father 2 865 / 148 ; compose 6 519 / 869 / 1 546) : graphies sur père et mère →
banc 27 244 / 993 (father 2 855 / 158), compose 6 525 / 848 / 1 519 ; dates sur naissance, mort, publication → banc inchangé, compose
6 517 / 872 / 1 546 ; choix sur père et mère → banc 27 220 / 1 007 (father 2 837 / 173), compose 6 809 / 988 / 813 ; choix sur les dates →
banc juste −24, compose inchangé (il lit déjà la date la plus comptée) ; choix sur les lieux → banc juste −27, compose −3. D'où le défaut :
graphies, dates et choix, sur le père et la mère seulement (`CORTEX_CONSOLIDATION_RELATIONS` rouvre les autres). Le score de la règle (c),
mesuré en trois versions (père et mère, banc father juste / compose justes / ambigus) : somme de toute la grappe et des événements
`parent{parent: …}` du même nom 2 803 / 6 890 / 551 ; le compte de la maximale plus ses graphies de deux mots 2 825 / 6 813 / 750 (gardé) ;
le plus grand compte de la grappe 2 834 / 6 742 / 1 013. Les événements `parent` (sexe inconnu) ne comptent pas : c'est souvent la mère
(`caterina sforza` faisait perdre `girolamo riario`). **De bout en bout**, 2wiki-contextes réingéré coup sur coup dans le même état de l'arbre
(mêmes comptes à l'ingestion : 436 807 événements, 1 119 993 liens), 6 processus, témoin `CORTEX_SANS_CONSOLIDATION=1` → consolidé (14 549
faits de père et 974 de mère mis à 0, 4 s) : *banc* écrit juste 27 342 → 27 303, écrit faux 915 → 951 (father 2 866 / 140 → 2 824 / 176,
mother 873 / 49 → 877 / 48, les autres relations inchangées à ±1) ; *compose* justes 6 630 → 6 931 (+301), fausses 795 → 865 (+70),
ambigus 1 532 → 733 (father 1 443 → 687, mother 89 → 46). **Ce que le banc peut et ne peut pas montrer** : il dit « écrit juste » dès
qu'UNE valeur de la base est la bonne, et « écrit faux » seulement quand aucune ne l'est. Sur les 982 faux de la canonique, 587 n'ont qu'une
valeur (fausse) et 395 en ont plusieurs, toutes fausses : une consolidation, qui ne garde que des valeurs déjà écrites, ne peut faire baisser
aucun des deux ; elle ne peut que déplacer des « juste » vers « faux » quand elle met le bon père à 0. Les pères perdus, lus (36, la même règle appliquée à la canonique) : 8 sont la
même personne sous une graphie que le banc ne rapproche pas (`guang emperor yiwu` gardé pour « Lü Guang », `charles ii of navarre` pour
« Charles the Bad », `sixth mughal emperor aurangzeb`) ; 13 sont un prénom seul que le banc acceptait (`raoul` pour « Raoul I of
Lusignan », `stefan`, `louis`) battu par un nom complet faux ; 2 sont des carrefours (`charles i`, `otto iii`) ; 13 sont un vrai père battu
par un faux plus compté (`amrita singh`, la mère, écrite deux fois comme père de `sara ali khan` ; `prussian general` au compte 2). Les fiches de l'audit 2 (`audit_banc2.jsonl`, 27 « écrit
faux » de père et de mère) : la consolidation n'en change le verdict d'aucune — 21 n'ont qu'une valeur (`inanna` pour père d'`enheduanna`) ;
des 6 autres, `stratonice of macedon` perd seulement `stratonice` (un fragment du sujet) et garde à égalité `stratonice of syria` (la mère
écrite père) et `seleucus ii callinicus` ; les 5 dernières restent à égalité. **Ouvert** : la cible « faux et ambigus divisés
par deux sans perte de justes » est tenue pour les ambigus (÷ 2,09) et les justes du répondeur (+301), pas pour le banc (juste −39, faux +36) ;
le levier suivant est la source des pères faux eux-mêmes (le lecteur appris pour 46 % des vrais faux selon l'audit 2), pas leur choix après coup.

**La clé d'article (26 octobre 2026, §8.8 étape 1 ; `entites.cle_d_article`, `cle_du_sujet`, `declarer_cles_partagees` ;
`vers_takalaya.operations_a_la_cle` ; `couverture.cles_du_contexte`, `est_lien_d_homonyme` ; `tests/test_cle_article.py`, 5 tests) — décidé.**
*Le défaut, sur un cas* : `forme_du_titre` retire la parenthèse finale, et c'est cette forme qui est le nœud de l'article ; les quatre articles
« The Uninvited Guest (1923 film) », « (1924 film) », « (1925 film) », « (2004 film) » étaient le nœud `the uninvited guest`, qui portait huit
réalisateurs (Ralph Ince, George Dewhurst, Max Mack… au compte 2 chacun) ; le banc disait « juste ambigu » pour George Dewhurst. Dans les
contextes du dev, 3 431 articles partagent ainsi 1 453 formes courtes. *La mesure d'abord*, sur la canonique (verdicts du banc
`banc_extracteur.canonique3.faits.jsonl`) : 8 341 faits ont un sujet à plusieurs valeurs ; 803 d'entre eux (9,6 %) ont pour sujet une forme
courte partagée — 418 « juste ambigu », 112 « juste non lu », 273 « juste et lu » ; director 332, country of origin 84, publication date 80,
father 67. Trente lus (graine 1) : dans 24, une valeur fausse est celle d'un homonyme (Şah Sultan, trois filles de trois sultans, avec leurs
trois pères ; « Liam Lynch » musicien américain et républicain irlandais ; « John Carpenter » né en 1948 et en 1729, l'archevêque ; « Princess
Elisabeth of Saxe-Altenburg (1826–1896) » et « (1865–1927) », deux femmes sous une forme) ; dans 6, les autres valeurs sont des fautes de
lecture (« Mill Run » →pays→ `south branch`, « Howe House » →pays→ `cambridge massachusetts`). *La règle* : quand deux titres ou plus du
corpus ingéré ont la même forme courte (`declarer_cles_partagees`, sur tous les titres, une fois dans `main` puis dans chaque ouvrier), le
nœud de chacun de ces articles est son titre complet, `the uninvited guest (1923 film)` (`cle_du_sujet` ; un titre nu, « John Carpenter »
à côté de « John Carpenter (archbishop of Dublin) », garde `john carpenter`) ; la forme courte reçoit `fame →alias→ fame (1936 film)` vers
chaque clé : c'est un nœud partagé. Toute la chaîne (fusion du titre, pronoms, sujet au titre, identité, règles, lecteur appris,
extracteur) continue d'écrire `forme_du_titre(titre)` — c'est sous cette forme qu'elle trouve le titre dans le texte et que les règles
reconnaissent le sujet — et `operations_a_la_cle` remplace, à la fin d'`operations_du_document`, chaque nom égal à la forme courte par la
clé (liens, dates, parties d'événements ; pas les verbes ni les rôles) : les candidats du lecteur appris ne changent pas (0 candidat sans
prédiction), la passe de lecture n'est pas à refaire. Une mention dans un AUTRE article (« He directed Fame ») reste sur la forme courte,
puisque deux articles s'y disputent ; l'identité (`identite.py`) la rattache déjà à l'article courant s'il en fait partie, et la
substitution la porte alors sur la clé. Un titre seul de sa forme (« Gas (1981 film) ») garde la forme courte : la clé complète n'y
séparerait rien et éloignerait ses mentions de sa biographie (essayé en idée, pas mesuré). Un mot commun de même forme dans l'article
(« rose to fame » dans « Fame (1936 film) ») suit la substitution : 51 des 3 431 articles, compté sur les parts d'analyse. *Les lecteurs*
(`couverture.Resolveur`, que le banc, `compose.py` et `depart.py` emploient) : un nom à parenthèse se résout d'abord en sa clé complète ;
`resoudre_dans_le_contexte` lit aussi les titres des paragraphes de la question — le titre que la question écrit en entier (« … director of
film Follow Your Heart (1936 Film)? », 2 122 questions du dev ont une parenthèse), sinon tous les homonymes du contexte, le titre nu en tête ;
pour le banc, un sujet qui est l'objet d'une preuve précédente (« Gerald Drummond », père de « Gerald Drummond (Athlete) ») prend les homonymes
que la question NE cite pas ; un objet est cherché sous sa clé et sous sa forme courte (les mentions y restent : « written by Prince » pour
« Prince (musician) ») ; si la clé du sujet n'a pas le fait, le banc relit avec le nœud partagé (juste à graphie différente). Un lien
d'homonyme (`est_lien_d_homonyme` : la cible est la source suivie d'une parenthèse) n'est jamais traversé comme une graphie : ni par
`Chemins.gratuits`, ni par `Resolveur.canoniques`, ni par `compose.meme_par_alias` dans le sens court → clé (sinon `fame` redonnerait les deux
films). `compose.py` reçoit les titres du contexte et la question (`titres_contexte`, `question_en_cours`), pour la résolution des noms
seulement ; sur une base sans clé, tout se résout comme avant. *La mesure*, même état de l'arbre, 2wiki-contextes réingéré coup sur coup
(8 processus, 25 s), témoin `CORTEX_SANS_CORRECTION=cle_article` (`2wiki-contextes.cle-temoin.rkyv`, identique à la canonique : 422 875
événements, consolidation père 10 057 / mère 837) → variante (`2wiki-contextes.cle.rkyv` : 291 071 notions contre 288 429, 1 120 444 liens
contre 1 117 805, consolidation 10 138 / 842) : *banc* écrit juste 27 289 → 27 286 (87,69 → 87,68 %), écrit faux 932 → 922, **juste et lu
23 684 → 23 945 (76,11 → 76,94 %)**, ambigus 2 872 → 2 673, non lus 717 → 652, **faits dont le sujet a plusieurs valeurs 8 341 → 8 057** ;
par relation, juste et lu : director 84,5 → 86,7 % (plusieurs valeurs 3 021 → 2 893), country of origin 66,8 → 68,3 %, performer 63,4 →
65,3 %, mother 65,5 → 66,6 %, date of birth 95,8 → 96,1 %, father 69,0 → 69,5 %, publication date 86,1 → 86,4 % ; country 70,9 → 70,6 %
(−2) ; place of birth, place of death, educated at inchangés. Sur les 1 034 faits « écrit juste » dont le sujet est une forme partagée :
juste et lu 504 → 743 (48,7 → 71,9 %). Les trois « écrit juste » perdus étaient justes par l'homonyme : « The Three from the Filling Station
(1955 film) » →pays→ `germany` venait du film de 1930 (le sien écrit `west germany`), « North River (Cacapon River) » →pays→ `united states`
d'une autre North River (la sienne lit `cacapon`). *compose* justes 6 923 → **7 009** (55,0 → 55,7 %), fausses 854 → 812, ambigus 725 → 668
(« ambigu : father » 681 → 639) ; 121 questions gagnées, 35 perdues — dont 12 « saut vide : comparaison » et 8 « saut vide : lieu_bear » :
le réalisateur est une mention dans l'article du film (`charles davis`), forme courte partagée, et sa biographie est sur la clé de son article ;
et des coïncidences (« Shadow of the Law (1926 film) » n'a pas de réalisateur dans son paragraphe, celui du film nu de 1930 répondait). *Couverture*
stricte 87,1 → 86,9 % (27 097 → 27 037) : les chemins qui passaient par la fusion. **Ouvert** : (1) une mention d'un homonyme dans un autre
article reste sur le nœud partagé — la lier à la bonne clé est l'étape 3 (§8.8 : le candidat dont le paragraphe confirme la relation) ; (2)
531 des 803 faits mesurés ont encore plusieurs valeurs (la relecture par le nœud partagé, et de vraies fautes de lecture que la fusion
masquait par le vote des homonymes : « Laram Quta (Sud Yungas) » →pays→ `bolivia` 1 contre une fausse 1, quand les cinq Laram Quta donnaient
`bolivia` 5) ; (3) la canonique `2wiki-contextes.rkyv` et `2wiki-tout.rkyv` ne sont pas reconstruites (la variante est à côté) ; 2wiki-tout a
49 977 articles en 19 064 formes partagées.

**Les liens precise / generalise (26 octobre 2026, §8.8 étape 2 ; `poc/ingestion/precisions.py`, `tests/test_precisions.py`, 12 tests, une
ligne dans `vers_takalaya.main` après la consolidation et avant `base.sleep()` ; témoin `CORTEX_SANS_PRECISIONS=1`) — décidé, précision à
reprendre.** *Le défaut, sur un cas* : l'article du 3e prince de Wagram écrit son père `napoléon alexandre berthier` ; la biographie du père
est sous `napoléon alexandre berthier 2nd prince of wagram` ; la question « grand-père paternel » demande deux faits « father » à la suite,
le premier arrive sur le nœud court, qui n'a pas de père : la chaîne est coupée. *La règle* : la base garde les deux nœuds et écrit
`court →precise→ long` et `long →generalise→ court` (compte 1) ; passer de l'un à l'autre est un lien de profil ordinaire, que le marcheur voit
dans ses sorties. Les noms sont les notions en minuscules, sans parenthèse (clés et formes partagées de l'étape 1 exclues), d'au moins deux
mots, qui ont un lien et ne sont pas une tête d'événement ; ils sont comparés en *mots de graphie* (sans casse, accents, apostrophes,
ponctuation ni « of » : « catherine de' medici » = « catherine de medici »). Six règles, chacune coupable seule (`CORTEX_PRECISIONS=…`) :
*graphie* (mêmes mots de graphie) ; *titres* (mêmes mots sans les titres, titres de l'un dans ceux de l'autre, mêmes rangs : « walter iv
brienne » / « count walter iv brienne ») ; *debut* (le court commence le long et la suite est un titre de personne : « 2nd prince of
wagram », « earl of carrick », « of groby », ou un lieu après un nom de roi) ; *fin* (le mot avant le court est un titre ou un métier :
« supreme leader kim jong un ») ; *milieu* (les deux : « sir henry vane tempest 2nd baronet ») ; *intercale* (le long n'ajoute que des
initiales : « william wellman » / « william a. wellman »). *Les limites* : deux mots porteurs au moins dans le court (ni titre, ni particule,
ni rang : « björk », « clovis ii » jamais) ; un rang différent jamais (le motif `RANG` est celui de `marcheur.RANG_DE_NOM`, vérifié par un
test), ni une marque de génération ou un numéral de règne juste après le court (« john smith jr », « louis philippe i ») ; un court dont les
longs portent des rangs différents (« henry nevill » → 6th et 9th baron) relié à aucun (145 courts) ; au plus 3 cibles par court (mesuré sur
les 295 coupures du marcheur, `dev.sachable.coupures.jsonl` : K = 1 → 53 reliées, 2 → 57, 3 → 59, 4 et 8 → 59 ; à 8, « maria anna » allait
vers huit femmes différentes) ; pas de court → long → autre court (`emboites`) ; hors graphie : un fait de personne sur l'un des deux
(sans `nationalite`, que l'ingestion donne aussi aux universités), le court n'est ni un lieu, ni une description visée par trois `identite`,
ni un carrefour (trois années de naissance), ni un territoire (ce qui suit un « of » : « saxe wittenberg ») ; années de naissance ou de
mort qui se contredisent → non (« barbara of brandenburg » 1464 / « … duchess of brieg » 1527) ; pour debut, fin, milieu, intercale, pas un
prénom suivi d'un territoire (« isabella france » → « … queen of navarre » : la mention parlait de la reine d'Angleterre) ; pour debut, un
court qui a ses propres dates seulement vers un long qui en partage une (« adam duncan » 1904–1965 → « … 1st viscount duncan »). Chaque
limite vient d'une erreur lue dans trois tirages de 100 paires (graines 1 à 3). *La mesure*, même état de l'arbre (HEAD 6e7b585), 2wiki-
contextes réingéré coup sur coup, 8 processus (24 s), témoin `2wiki-contextes.precisions-temoin.rkyv` → variante
`2wiki-contextes.precisions.rkyv` (mêmes 422 875 événements, 1 120 444 liens, consolidation père 10 138 / mère 842) : **6 072 paires**
écrites en 4 s (graphie 2 382, titres 1 461, debut 1 656, fin 237, milieu 180, intercale 156), donc 12 144 liens. *Précision lue*, 100 paires
tirées au hasard (graine 4, règles figées) : 90 la même entité, 4 incertaines (« thomas de beauchamp » → « … 11th earl of warwick », il y en a
plusieurs), 6 fausses — « romeo juliet » (un album de 1959) / « romeo+ juliet » (le film de 1996), « john wyndham » (le romancier) / « sir
john wyndham », « sir robert peel » (le premier ministre) → « … 1st baronet » (son père), « robert rankin » → « sir robert rankin 1st
baronet », « elisabeth dorothea » → « … of hesse darmstadt » (une autre princesse), « yaza datu kalaya » → un long qui fusionne deux
personnes : **90 à 94 %, la cible 95 % n'est pas tenue** ; les fautes restantes sont des homonymes qu'aucun indice de nom ne sépare — seul le
paragraphe dit de qui il s'agit (étape 3). *La chaîne continue* (`precisions.VerificateurDeChaine`, `--chaines` : depuis le sujet de la première
preuve résolu dans le contexte, chaque bond de `marcheur.chaine_de_preuves` cherché parmi les faits de la relation — la table du banc — du
nœud atteint, sinon de ses voisins `alias`, sinon de ses voisins `precise` / `generalise` ; un vérificateur simple, plus strict que l'outil de
démonstrations guidées) sur les 6 557 questions de `dev.sachable.json` : témoin 6 010 (91,7 %) → **6 144 (93,7 %), +134 questions, 0 perdue**
— inference 445 → 504 (65,4 → 74,1 %), compositional 1 629 → 1 692 (85,8 → 89,1 %), bridge_comparison 1 827 → 1 839, comparison 2 109 inchangé ;
136 sauts `precise` employés ; les gains par règle : graphie 68, fin 19, titres 13, debut 10, intercale 7, milieu 2, par un nœud intermédiaire 15.
Sur les 295 coupures que l'outil du marcheur a classées (`dev.sachable.coupures.jsonl`), 60 ont désormais un lien direct entre le nœud atteint
et le porteur : graphie 30 / 42, nom plus long 22 / 68, nom plus court 6 / 18, autre 2 / 17. *Le banc ne bouge pas* : écrit juste 27 286,
faux 922, juste et lu 23 945, 0 fait de verdict changé sur 31 120 (les liens ne sont pas des faits). *Coupures qui restent*, par classe
(vérificateur) : premier bond 223 (le départ ne porte pas la première preuve : « Archibald Acheson, 4th Earl of Gosford » → father) ; nom plus court
105 (« charles davis » contre la clé `charles davis (actor)` : l'étape 3 ; « brophy » contre « philip brophy » : un mot seul ; « princess mathilde
sophie of oettingen oettingen » contre « … and oettingen spielberg » : la suite n'est pas un titre) ; nom plus long 45 (« ottoman sultan murad ii »
contre « sultan murad ii » : « ottoman » n'est pas un titre ; « rev. george thomas orlando bridgeman » : le titre de tête n'est pas un métier ;
« fredi ystävät fredi friends » contre « fredi » : un mot seul) ; autre 20 (« duke wenceslaus » contre « wenceslaus i of zator ») ; sans porteur 19 ;
graphie 1 (« eleanor castile » / « eleanor of castile » : `eleanor of castile` porte des liens d'homonymes vers « … (died 1244) » et
« … (disambiguation) », un nœud de l'étape 1 que la passe ne touche pas, par décision). Les mots seuls (« björk », « heraclius », « wiley » : 20 des 68 « nom plus long ») restent hors de portée par décision.
**Ouvert** : (1) la précision (90 à 94 %) — les homonymes ne se séparent que par le paragraphe (étape 3) ; (2) en composés imbriqués plutôt
qu'en liens, si le marcheur montre que le saut sert ; (3) la canonique et 2wiki-tout ne sont pas reconstruites avec les liens.

**Les démonstrations guidées réparées (26 octobre 2026, §8.8 étape 4 ; `poc/intellect/marcheur.py`, `entrainer_marcheur.py`, 5 tests de
plus dans `test_marcheur.py`).** *Ce que c'est* : une démonstration guidée est le chemin que l'imitation montre au marcheur ; elle suit la
chaîne de preuves de 2Wiki bond par bond dans la base (« Ronnie Rocket → director → David Lynch », puis « David Lynch → place of birth →
Missoula, Montana »), un plus court chemin de ≤ 2 pas par bond. *La mesure* : les 6 557 questions de `dev.sachable.json` (tous les faits de
preuve écrits justes et lus sans ambiguïté), base canonique `2wiki-contextes.rkyv`, départ par les titres, alias gratuit ; deux taux par
question : « chemin » (une démonstration existe, guidée ou repli vers la réponse) et « preuves » (la démonstration guidée existe pour chaque
entité). *Avant* : chemin 5 976 (91,1 %), preuves 5 487 (83,7 %) ; 1 070 questions sans démonstration guidée. *Les causes*, la première que
l'ancien code rencontre en rejouant chaque question, et combien la correction en répare :
1. **Le but trop strict** (430, 386 réparées) : `But` comparait par `normaliser`, qui supprime le tiret (« Alain Robbe-Grillet » →
   « alain robbegrillet », la base écrit `alain robbe grillet`) ; un lieu sans ses englobants n'était pas reconnu ; 2Wiki abrège l'objet que
   l'article écrit en entier (« Davao » pour `davao city`, « Tisch » pour `tisch school arts`, « Grammy » pour `grammy award nomination`).
   Correction : trois niveaux (`exact` : nom égal avec ou sans tiret, date par valeur, pays canonique ; `defaut` : l'ancien, plus le tiret ;
   `large` : plus `meme_lieu`, `meme_personne`, et un nom qui commence par l'attendu). Un bond essaie l'exact et le large, le plus court
   d'abord, l'exact d'abord à longueur égale ; le bond suivant départage (recherche en profondeur sur les bonds, `bonds_possibles`).
2. **La chaîne de preuves coupée** (429, 344 réparées) : la chaîne se lisait à l'égalité stricte des noms, or 2Wiki écrit le sujet d'un
   fait comme la première phrase de son article : « Philip V » (objet de spouse) puis « Philip V of Spain » (sujet de father) ; le titre
   « Clara Novello », le sujet « Clara Anastasia Novello ». Correction : `ressemblance_de_noms` (même nom, ou les mots porteurs de l'un
   inclus dans l'autre ; une initiale vaut un mot qui commence par elle ; deux rangs sans rang commun s'excluent — « 1st Earl » contre
   « 2nd Earl » ; depuis un objet, deux mots au moins, sinon « Hungarian » se prolongeait dans « Hungarian Rhapsody (1979 film) ») ; pour une
   question à une entité, la chaîne s'arrête sur la réponse, et à défaut les preuves sont prises dans leur ordre (« Charles VII of Naples »
   puis « Charles III of Spain » : le même roi) — `chaine_de_la_question`.
3. **Le titre pris dans un mot, la réponse à parenthèse** (21, 21) : `Depart.titres_dans` trouvait le titre « LE » dans « released » et
   « Movie (disambiguation) » dans « movies » ; `finale_attendue` ôtait la parenthèse du titre mais pas de la réponse (« 1990-Sick (Get 'Em
   All) »). Correction : frontières de mot ; titre et réponse comparés avec et sans parenthèse.
4. **La coupure à R_MAX = 64 relations** (11, 11) : `david lynch` a 68 relations ; `→lieu_naissance→ missoula montana` (compte 1) tombait
   derrière 64 relations plus comptées, presque toutes `→agent→ verbe`. Correction : au-delà de R_MAX, les liens de fait (ROLES_FAITS) passent
   d'abord, puis les événements, puis les liens génériques ; l'ordre des relations gardées reste celui des comptes.
5. **Le mauvais nœud d'arrivée** (7, 7) : le bond « performer → Björk » arrive sur `björk` et sur `icelandic musician björk` ; le bond suivant
   partait toujours du premier chemin trouvé, et les bonnes sorties du bond menaient aux deux. Correction : le bond suivant essaie chaque
   nœud d'arrivée (le nom exact d'abord), et le bond précédent est recalculé vers celui qui a servi.
6. **La coupure à K = 64 cibles par relation** (6, 1) et **le bond sans chemin de ≤ 2 pas** (166, 9) : des coupures de la base (ci-dessous).

*Après* (même base, même script) : **chemin 6 311 (96,2 %), preuves 6 262 (95,5 %)** ; l'écart chemin − preuves passe de 489 à 49 questions.
Par type, chemin / preuves, avant → après : comparison 98,9 / 98,9 → 99,9 / 99,9 % (2 113) ; bridge_comparison 99,4 / 95,9 → 99,8 / 99,0 %
(1 865) ; **compositional 83,5 / 69,3 → 92,8 / 91,3 %** (1 899) ; **inference 65,7 / 43,2 → 85,0 / 84,1 %** (680). 779 des 1 070 réparées ;
4 « réussites » d'avant ne réussissent plus et elles étaient fausses : la chaîne lue à l'égalité stricte s'arrêtait au réalisateur, le bond de
la date n'était jamais vérifié (`william wellman`, le fait est sur `william a. wellman`). Contrôle de la qualité : la part des démonstrations
guidées qui passent par un lien générique reste 0,8 % (85 sur 10 230 marches, contre 73 sur 9 472). Le cache des démonstrations de
`entrainer_marcheur.py` porte le suffixe `.d2` (un cache d'avant n'est pas relu) ; un modèle entraîné avant voit d'autres indices de
relations sur les nœuds de plus de 64 relations : à réentraîner.

*Ce qui reste : 295 questions, des coupures de la base*, classées par le premier bond qui échoue (liste :
`poc/data/jeux/2wiki/dev.sachable.coupures.jsonl`, champ `apres`). Côté sujet — le nœud atteint par le bond précédent ne porte pas le fait,
un autre nœud le porte (trouvé parmi les sources et les événements de l'objet, par les mots du nom) :
- **nom plus long** (68 : le nœud atteint contient le nom du porteur) : `highness prince yi seok` / `yi seok` (father → Prince Yi Kang) ;
  `supreme leader kim jong un` / `kim jong un` (father → Kim Jong-il) ; `lalla latifa hammou` / `lalla latifa` (place of birth → Khenifra) ;
- **graphie** (42) : `catherine de medici` / `catherine de' medici` (place of birth → Florence) ; `archduke leopold salvator austria` /
  `archduke leopold salvator of austria` (mother) ; `david nevins jr.` / `david nevins jr` (place of birth → Boston) ;
- **homonyme ou autre valeur** (33 : le nœud atteint porte la relation, vers une autre valeur) : `przemysław of toszek` (father → Casimir I
  of Oświęcim ; porteur ressemblant `przemysław of oświęcim`) ; `ferdinand philippe duke of orléans` (mother → Maria Amalia of Naples and
  Sicily) ; `grand duchess kira kirillovna of russia` (mother → Victoria Melita) ;
- **nom plus court** (18 : le nœud atteint est contenu dans le nom du porteur) : `william wellman` / `william a. wellman` (date of birth) ;
  `eleanor aragon` / `eleanor of aragon queen of portugal` (father → Ferdinand I) ; `susan cullen ward` / `susan barbara cullen ward` (date
  of death).
Côté objet — le nœud atteint a la relation, mais l'objet n'est pas une notion sous la graphie de 2Wiki (76) :
- **objet plus court dans la base** (57) : `beatrice of provence` →epoux→ `charles i` (Charles I of Naples) ; `christopher o'neill` →
  `princess madeleine` ; `fritz wendhausen` → `königstein` (Königstein im Taunus) ;
- **objet plus long dans la base** (7) : `surender reddy` → `jammikunta karimnagar telangana` (Karimnagar) ; `enrique cahen salaberry` →
  `premio ace award best cinema director` (ACE Award) ; `catherine elisabeth of brunswick lüneburg` → un groupe nominal fusionné qui
  commence par `magnus ii duke brunswick lüneburg` ;
- **fait absent du nœud atteint** (12 + 58 sans porteur ressemblant = 70) : `jerzy skolimowski` et `xawery żuławski` (educated at → National
  Film School in Łódź) ; `kaneto shindō` (place of birth → Hiroshima, preuve au sujet « Shindo ») ; `margaret beaufort countess of richmond`
  (educated at → St John's College).
**Ouvert** : (1) ces 295 questions sont « sachables » au sens du banc, qui juge chaque fait isolément en résolvant son sujet par son nom ; la
chaîne demande que le nœud atteint soit ce sujet — c'est la matière des étapes 1 à 3 de §8.8 (« nom plus long / plus court » : les liens
`précise` / `généralise` ; « homonyme » : la clé d'article et le lecteur au niveau du paragraphe) ; (2) une démonstration garde toutes les sorties
d'un plus court chemin, y compris une coïncidence de même longueur à côté du fait (« Tiger Cage (film) » : pour le père du réalisateur
`yuen woo ping`, à côté de `enfant→pere(parent)`, `agent→patient(direct)` vers `yuen siu tien`) ; le niveau large et les bonds de deux pas
ne sont pas filtrés par le rôle que la relation de 2Wiki attend.

**Le lecteur au niveau du paragraphe (26 octobre 2026, §8.8 étape 3 ; `poc/jeux/supervision_paragraphe.py`, `poc/ingestion/lecteur_paragraphe.py`,
`poc/ingestion/entrainer_lecteur_paragraphe.py`, `tests/test_lecteur_paragraphe.py` 9 tests ; jeu dans `poc/data/jeux/2wiki/supervision_paragraphe.v5/`,
modèle `poc/data/modeles/lecteur_paragraphe.pt`, rapport `lecteur_paragraphe.rapport.txt`).** Proposé ; entraîné et mesuré seul, pas encore
branché sur l'ingestion (la clé des nœuds d'article change en parallèle, §8.8 étape 1). *Le problème, sur un cas* : dans l'article « Il ladro di
Bagdad (film) », la phrase « This film was written by Nino Stresa and directed by Giuseppe Vari » ne nomme pas le film ; le lecteur actuel juge
une paire (sujet, objet) dans UNE phrase, après les règles qui fusionnent les noms et ramènent les pronoms ; si « This film » n'est pas ramené
au titre, aucune paire (film, Giuseppe Vari) n'existe. Le lecteur au niveau du paragraphe lit l'article entier et apprend les trois étapes que
les règles faisaient.
*Le jeu* (`supervision_paragraphe.py`, 3 min à 10 processus) : chaque paragraphe distinct de 2Wiki (titre + texte) reçoit l'union des faits de
preuve de toutes les questions qui le citent (un paragraphe sert à des centaines de questions) ; un fait est gardé quand son sujet (le titre,
ou un nom écrit) et son objet se retrouvent dans le texte, par les appariements de la supervision distante (`chercher_objet` et ses morceaux :
nom entier, sans parenthèse, sans titre de noblesse, pays par l'adjectif, nom court unique, dates sous toutes leurs écritures). Les mentions :
celles du titre (et le nom qui ouvre la première phrase : « Charles Peckham Day( born … » pour « Charlie Day » ; le nom de famille quand tous
les noms qui le contiennent sont le titre : « Menzel » dans « Adolph Menzel »), celles des noms des faits, puis les autres noms propres
(recollés : « Orry- Kelly », « James Tuchet, 5th Baron Audley », « Caliph al-Walid I »), dates et adjectifs de pays, puis les pronoms (dans
l'article d'une personne, ceux du sexe le plus fréquent → le titre ; « it » → le titre ailleurs) et les descriptions (« the film », « this
movie » seulement quand le nom est celui de l'œuvre de l'article : « the play » dans l'article d'un film n'est pas le titre). Les paires
d'entités ignorées (ni fait ni négatif) : connues comme fait de preuve ailleurs dans train, ou annoncées (« born … in Warsaw », « son of »).
Plus les 28 398 faits des déclencheurs sûrs (§7.4, « Le lecteur intégré »), qui donnent les relations rares. Comptes : **train 166 959
paragraphes, 213 258 faits** (dont 38 129 « coréférence », 26 826 « fusion »), 2,05 M mentions de noms, 436 000 dates, 409 000 pronoms,
69 000 descriptions ; validation (un paragraphe de train sur 20, par le hachage du titre) 8 853 / 11 270 ; **dev 23 809 paragraphes,
27 701 faits** (5 909 coréférence, 6 761 fusion), jamais mélangé ; un paragraphe de train dont le texte est aussi un paragraphe de dev est
écarté. Les deux marques : *coréférence* = aucune phrase qui contient l'objet ne nomme le sujet (« He is the son of … ») ; *fusion* = objet (ou
sujet autre que le titre) de trois mots ou plus, ou avec une liaison (« Joan of France »), ou suivi de « , Nom » (« Santa Cruz Department,
Bolivia »).
*L'architecture* (la plus simple qui fait les trois choses) : UN encodeur de jetons (6 couches d'attention, d = 384, 512 jetons, fenêtres
recouvrantes de 128 au-delà) parce que les trois décisions ont besoin du même contexte ; trois têtes parce que leurs sorties n'ont pas la même
forme — (a) une étiquette BIO par jeton et par genre (nom, date, pronom, description) : la fusion est apprise ; (b) pour chaque mention, un
score contre chaque mention précédente (48 au plus) et le titre, « nouvelle entité » à 0 (classement d'antécédents) ; (c) pour chaque paire
ordonnée d'entités, 26 sigmoïdes par paire de mentions (les 8 plus proches) réunies par logsumexp. Jeton = table hachée du mot (32 768) +
plongement takalaya figé (la table du lecteur actuel, 18 419 mots) + forme (Majuscule, chiffres, ponctuation) + segment (titre / texte) +
position. 24,9 M de paramètres appris, 111 Mo. Perte : entropie croisée des étiquettes + antécédents + entropie binaire des faits ; les positifs
d'une relation rare pèsent √(46 800 / n) (plafond 10 : place of burial, award received) ; une paire « country » n'apprend pas que « country
of origin » est faux (2Wiki emploie l'un pour l'autre) ; au plus 24 + 24 négatifs tirés par paragraphe.
*La mesure* (`entrainer_lecteur_paragraphe.juger`) : un fait de preuve est *trouvé* quand le lecteur écrit sa relation avec le bon sujet (le
titre, ou le nom) et le bon objet (noms comparés par leurs écritures, dates par leurs composantes) ; un fait écrit est *jugé* quand sa case
(sujet, relation) porte un fait de preuve du paragraphe — juste si l'objet est le bon, faux sinon ; une case que 2Wiki ne met pas en preuve
(« starring Y, Z » quand aucune question ne demande d'acteur) n'est pas jugée. Le lecteur actuel est lu dans ses prédictions sur
2wiki-contextes (`analyse/2wiki-contextes/lecteur/partNNNN.jsonl.gz`, ses seuils), sur les mêmes 23 809 paragraphes : les candidats que
l'ingestion lui soumet, avant `relation_corrigee`. Les seuils du nouveau lecteur sont calés sur la validation pour une précision ≥ 90 %
**par case de preuve** (la même règle de jugement) ; calés sur toutes les paires (les acteurs non mis en preuve comptés faux), avec un plancher de 0,1, ils montaient à 0,96–0,99 pour
performer, spouse, mother, country of origin, et le F1 micro du même modèle (v2) était 0,783 au lieu de 0,811 (par case, plancher 0,5).
*Les résultats sur dev* (27 701 faits de preuve, 23 809 paragraphes ; nouveau / actuel) : **micro P 0,877 / 0,655, R 0,759 / 0,693, F1 0,814 /
0,674** ; *cas coréférence* (5 909) F1 **0,639 / 0,478** (P 0,717 / 0,445, R 0,576 / 0,516) ; *cas fusion* (6 761) F1 **0,636 / 0,428** (P 0,748 /
0,408, R 0,554 / 0,449). F1 par relation (faits) : director (7 797) 0,912 / 0,766 ; date of birth (3 867) 0,979 / 0,977 ; father (2 692) 0,598 /
0,386 ; publication date (2 388) 0,911 / 0,867 ; date of death (1 944) 0,954 / 0,921 ; country of citizenship (1 821) 0,769 / 0,453 ; place of
birth (1 168) 0,565 / 0,375 ; spouse (1 045) 0,572 / 0,494 ; mother (939) 0,633 / 0,419 ; country of origin (817) 0,695 / 0,521 ; country (739)
0,942 / 0,612 ; place of death (711) 0,319 / 0,211 ; performer (441) 0,772 / 0,682 ; composer (276) 0,664 / 0,584 ; educated at (212) 0,283 /
0,167 ; inception (144) 0,700 / 0,641 ; place of burial (114) 0,227 / 0,229 ; employer (103) 0 / 0,083 ; sibling (93) 0,595 / 0,167 ; award
received (87) 0 / 0,232 ; child (80) 0,417 / 0,048 ; founded by (69) 0,420 / 0,029 ; cause of death (50) 0 / 0,103 ; producer (44) 0,508 / 0,167 ;
publisher (40) 0,314 / 0,286. Le gain vient de la précision (+22 points : le lecteur actuel écrit plusieurs pères, plusieurs réalisateurs, des
noms collés « st austell cornwall ») plus que du rappel (+6,6). *Les étapes* : v1 (sans déclencheurs ni poids, seuils ≥ 0,5 sur toutes les
paires) 0,776 — place of death R 0,007, mother 0,146, child 0 ; v2 (+ déclencheurs, + poids des positifs) 0,783, puis 0,811 avec le calage par
case ; v5 (+ descriptions limitées, noms recollés, nom de famille du titre, 8 époques) 0,814 — le petit modèle plafonne sur ces données (la
validation ne bouge plus entre les époques 6 et 8). *Les faux qui restent, lus sur father* : la chaîne des générations (« daughter of Boite mac
Cináeda, son of Cináed III » → Cináed III écrit père), le père de la mère (« daughter of Edward Stanley »), la graphie de 2Wiki (« Viscount
Morpeth » pour George Howard, 9th Earl of Carlisle).
*Le regroupement, lu sur 100 paragraphes de dev* (tirés au sort, graine 26 ; jugements dans
`poc/data/modeles/lecteur_paragraphe.regroupement_lu.txt`) : **75 paragraphes sans erreur** ; 473 mentions rattachées au titre (200 noms, 219
pronoms, 54 descriptions), **14 fausses** (pronoms 2 / 219 : « his wife » du père ; descriptions 1 / 54 : « the film series » ; « Luke », le
personnage, dans l'article du film *Cool Hand Luke* ; la ville dans « The Road to Jenin ») ; 30 pronoms laissés sans entité, tous à bon droit
(une autre personne) ; 138 autres entités à plusieurs mentions, 10 fausses (« Serge » et « Charlotte Gainsbourg », « Mountain View » et « Street
View ») ; 11 scissions — un autre nom du titre laissé à part (« also known as John E. Ince », le nom de naissance « Nagercoil Sudalaimuthu
Krishnan », « Don Shebib »).
*Vitesse et taille* : 577 paragraphes/s sur la carte (dev : 23 809 en 41 s, lots de 64 triés par longueur), soit ≈ 3 h pour 6,4 M de
paragraphes de la longueur de ceux de 2Wiki (un article entier de Wikipédia est plus long) ; 24,9 M de paramètres appris, 111 Mo ; entraînement 8 époques en 32 min (lots de 32, 6 ouvriers de chargement).
**Ouvert** : (1) l'intégration à l'ingestion — faite, voir le paragraphe suivant ; (2) les relations rares (employer, award received, cause of
death, place of burial, educated at : moins de 400 faits de train chacune) et place of death (R 0,22) ; (3) la précision sur dev reste sous
90 % pour father (0,61), place of birth (0,70), spouse (0,69), place of death (0,56), alors que les seuils la donnent à 90 % sur la validation —
dev est un autre tirage de questions (2 692 faits father sur 27 701 dans dev, 5 760 sur 213 258 dans train) ; (4) MiniLM n'est pas essayé : au niveau de la phrase
il ne gagnait que 0,7 à 1,2 point pour 6 fois moins de débit (§7.4, « Le lecteur intégré, deuxième vague »), et le plafond observé ici tient aux
étiquettes (graphies de 2Wiki, chaînes de générations) plus qu'à la taille.

**Le lecteur au niveau du paragraphe, branché sur l'ingestion (26 octobre 2026 ; `poc/ingestion/passe_lecteur_paragraphe.py`,
`poc/ingestion/regles/lecteur_paragraphe.py`, `regles/lecteur_appris.ecrit_par_la_phrase`, une ligne dans `vers_takalaya.operations_du_document` ;
`tests/test_lecteur_paragraphe.py` 10 tests).** Décidé : mode « union ». *La passe* : un seul processus sur la carte lit le texte brut de
chaque document (`data/corpus/<source>.txt`, aligné sur les parts par `comptes.json`) et écrit `lecteur_paragraphe/partNNNN.jsonl.gz` (une ligne
par document : ses faits dès 0,3 de confiance) et `lecteur_paragraphe/seuils.json` (seuils et précision de validation par relation) ;
2wiki-contextes : 54 957 documents, 192 483 faits gardés, 89 s. Pas d'ouvriers : ce lecteur ne refait pas le chemin de l'ingestion (pas de
spaCy, pas de règles), aucun document ne peut le figer. *L'écriture* (la règle, dans les ouvriers de l'ingestion, document retrouvé par son
titre dans la part en cours) : l'entité 0, ou une entité qui s'écrit comme le titre → `forme_du_titre(titre)`, que `operations_a_la_cle`
change en clé d'article ; une autre entité → sa mention la plus longue sous la forme de `forme_du_titre`, rattachée par `identite.rattacher_detail`
quand l'identité tranche (la graphie lue en `alias`) ; une date → `d:…` ; un adjectif de pays → `lieux._liens_pays` ; le format est celui du
lecteur par phrase (`lecteur_appris.ecrire`), avec ses filtres de nom (`objet_compatible`, `parente_possible`, sexe du prénom, `est_un_lieu`).
La règle n'est pas donnée à `ramener_references` (attribut `sans_references`, la ligne de `vers_takalaya`) : ses faits changeraient les mots, donc
les candidats du lecteur par phrase prédits d'avance. *Les cinq bases*, même arbre, coup sur coup (`CORTEX_LECTEURS`), banc strict sur dev
(31 120 faits), compose sur 12 576 questions, questions strictes (`jeu_sachable.py`), chaîne continue avec `precise` sur le jeu sachable fixe
(6 717 questions) :
- *phrase* (le témoin = la base canonique) : juste 27 286, faux 922, **juste et lu 23 945 (76,9 %)**, plusieurs valeurs 8 057 ; compose
  7 009 justes / 812 fausses ; strictes 6 717 ; chaîne 6 278 (93,5 %) ;
- *paragraphe seul* : juste 27 451, faux 779, juste et lu 24 890 (80,0 %), plusieurs valeurs 5 670 ; compose 7 553 / 801 ; strictes 7 331 ;
  chaîne 6 113 (91,0 %) ;
- **union** (chacun écrit tout) : juste 28 164, **faux 764**, **juste et lu 25 307 (81,3 %)**, plusieurs valeurs 9 527 ; **compose 7 792
  (62,0 %) / 897** ; **strictes 7 626 (60,6 %)** ; chaîne 6 338 (94,4 %) ;
- *arbitrage* (une relation dont la précision de validation est ≥ 90 % sur au moins 30 paires va au paragraphe seul ; la validation donne
  ≥ 90 % à toutes celles qui ont assez de paires, l'arbitrage ne rend au lecteur par phrase que award received, cause of death, employer,
  founded by, producer, publisher) : juste 27 490, faux 769, juste et lu 24 923 (80,1 %) ; compose 7 553 / 801 ; strictes 7 363 ; chaîne 91,5 % ;
- *priorité par case* (le lecteur par phrase n'écrit que les cases (sujet, relation) que le paragraphe laisse vides) : juste 28 006, faux 859,
  juste et lu 25 085 (80,6 %) ; compose 7 750 / 955 ; strictes 7 469 ; chaîne 93,8 % — une case remplie à tort par le paragraphe bloque la
  bonne valeur du lecteur par phrase.
L'union gagne +1 362 « juste et lu » (+4,4 points) et fait baisser le faux du banc (922 → 764) ; elle augmente les sujets à plusieurs
valeurs (+1 470) et les réponses fausses de compose (+85, pour +783 justes). Par relation, témoin → union (juste / faux) : director 7 331 / 98
→ 7 505 / 44 ; father 2 816 / 172 → 2 872 / 149 ; mother 870 / 47 → 981 / 38 ; country of citizenship 1 866 / 142 → 1 928 / 125 ; spouse
1 053 / 67 → 1 092 / 46 ; place of birth 1 024 / 117 → 1 087 / 106 ; country 602 / 25 → 649 / 6 ; composer 158 / 20 → 191 / 16 ; child 50 / 14 →
64 / 12 ; sibling 70 / 5 → 87 / 2 ; **place of death 369 / 45 → 426 / 79** (le faux monte : le paragraphe écrit le lieu où la personne a vécu).
Bases : `poc/data/takalaya/2wiki-contextes.lp-{phrase,paragraphe,union,arbitrage,priorite}.rkyv`, bancs `poc/data/mesures/banc_extracteur.lp-*`.
**Ouvert** : la base canonique n'est pas refaite (à faire avec `CORTEX_LECTEURS=union`, le défaut, après `passe_lecteur_paragraphe.py`) ; la
consolidation devrait réduire les 9 527 sujets à plusieurs valeurs (les deux lecteurs écrivent la même personne sous deux graphies) ;
place of death, à resserrer côté paragraphe (seuil ou filtre de lieu).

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

---

**La coréférence au-delà des pronoms (26 octobre 2026, §8.2.2 ; `entites.ramener_references`, appelée dans `operations_du_document` après
`propager_sujet_relatives` ; `poc/tests/test_entites_coreference.py`, 10 tests sur des paragraphes réels).** Avant : seuls « he / she / it »
sujets et « his / her / its » possessifs étaient ramenés au titre (`ramener_pronoms`). **Le comptage** sur les 54 957 paragraphes du dev
(202 051 phrases) : **168 sujets de phrase sur 1 000 sont un nom commun défini** — « the film » 1 552 fois encore non ramené (989 dans un
paragraphe sans phrase « X is a … film », 170 parce que `ramener_pronoms` tourne AVANT `ramener_sujet_au_titre` et ne voit pas encore la
copule : « The Working Class Goes to Heaven( released in the US as Lulu the Tool) is a 1971 … film »), « his father » 786, « his brother »
547, « his son » 442, « the song » 368, « the band » 239, « his husband / her wife » 456, « the couple » 217, « the company » 214 ; **75 noms de
famille seuls sujets sur 1 000 phrases** (15 148 ; 11 200 où le nom complet est le titre : « Hamasaki moved to Tokyo », « Lincoln married
Mary Eunice Harlan »), 210 sur 1 000 toutes positions. **Les cas, chacun une fonction, chacun mesuré seul** contre un témoin ingéré au même
pipeline juste avant (`2wiki-contextes.coref0b.rkyv` : couverture 76,6 % = 23 854 triplets ; compose 36,1 % = 4 539 justes, 485 fausses) —
une première série de mesures était faussée : `identite.py` changeait entre deux ingestions (les mêmes 46 questions perdues quel que soit le
cas), d'où le témoin refait d'un seul tenant :
- **(d) le nom de famille seul → le titre** (`ramener_nom_de_famille`, 13 300 remplacements) : titres de 2 à 4 mots sans chiffre, virgule ni
  « of » (« Richard of Shrewsbury, Duke of York » finit par un lieu), dernier mot en majuscule et pas un nom commun (`PAS_UN_NOM_DE_FAMILLE` :
  « Wheeling High School »), article pas une œuvre ; le titre gagne même quand un autre nom du paragraphe finit pareil (sur 15 cas ambigus
  lus, 14 renvoyaient au titre — « Lincoln » après « Abraham Lincoln » et « Mary Todd Lincoln » est Robert Todd Lincoln) ; le seul faux lu,
  « his brother Savile », est épargné (nom seul apposé à un mot de parenté possédé). **+82 triplets (76,6 → 76,9 %)** : spouse 745 → 756,
  educated at 47 → 57, place of burial 49 → 57, employer 25 → 31, director 6 111 → 6 120, date of birth 4 617 → 4 625 ; **compose +12 justes,
  0 perdue, 485 fausses inchangées**. Gardé.
- **(a)+(e) « the <type du titre> » → le titre** (`types_du_titre`, `ramener_type`, 2 806 remplacements) : le type est la tête de chaque
  attribut de la première copule dont le sujet est le titre (« Telus Communications is a Canadian national telecommunications company » →
  company ; « was a Polish film director » → director : « the director died during the shoot » est Leszczyński) ou un mot de la parenthèse
  (« Jessamine (band) ») ; « the <type> » nu (son seul dépendant est « the »), sujet, objet ou complément ; 12 remplacements lus sur 12 justes.
  **+41 triplets** (inception 69 → 82, director +7, publication date +7), **compose +3 justes, 0 perdue**. Gardé.
- **(c) « his father / mother / wife / husband » → le parent déjà écrit** (`ramener_parents`, 336 remplacements) : la règle de parenté est
  rejouée sur le préfixe du paragraphe (les phrases d'avant), il faut un seul nom pour le rôle ; « his father Thadu » (apposition) et « his
  father was <Nom> » sont laissés à la règle de parenté. Mesuré (première série, même dérive pour tous les cas) : **−27 triplets, −22
  justes** ; 10 remplacements lus sur 12 justes, les deux faux héritent d'un événement de parenté faux (« pere: roman catholic »). Écarté
  (`CORTEX_COREF=type,parent,famille` pour le rejouer).
- **(d′) le nom seul → les autres noms vus dans le paragraphe** (`famille_vus`, 13 234 remplacements de plus) : 7 lus sur 12 justes — les lieux
  fusionnés par la virgule (« Ada, Oklahoma » → « oklahoma » devient « ada oklahoma »), un homonyme (« Barclay » → le frère). **+6 fausses.**
  Écarté.
- **(a′) « the film » dans un paragraphe sans copule** (`sans_copule`, 140 remplacements, 10 lus sur 12 justes) : trop peu pour mesurer ; la
  première série montrait +253 triplets, mais 125 d'entre eux étaient des chemins de longueur 0 entre un père et son fils de même titre
  (« 3rd Prince of Wagram » / « 2nd Prince of Wagram ») — un rattachement d'`identite.py` à cette heure-là, pas cette règle. Écarté (à
  remesurer avec 8.2.1 stabilisé).
- **(b) « the couple », « they »** : 217 « the couple » (140 avec un `conjoint` connu dans le paragraphe, mais les verbes portés — « had N
  children » 102, divorce, separate, move — ne sont aucune relation de 2Wiki) ; « they » 2 961 fois, 4 après un `conjoint`. Rien d'écrit.

**Défaut : `type,famille`**, mesuré d'un tenant contre un témoin refait (`coref0e`, après la bascule de takalaya en pointeurs 64 bits qui rend
les anciens `.rkyv` illisibles) : **couverture 76,6 → 77,0 % (23 852 → 23 979, +127 triplets)** — director 6 110 → 6 129, inception 69 → 82,
publication date 1 807 → 1 818, spouse 745 → 756, educated at 47 → 57, place of burial 49 → 57, award received 30 → 36 ; **compose 36,3 → 36,5 %
(4 569 → 4 586 : +17 justes, 0 perdue), fausses 518 → 517**. Ce qui reste : les 989 « the film » des paragraphes sans copule (le type de l'article viendra de l'index 8.2.1 — le
titre « Invasion of the Neptune Men » est un film, le paragraphe ne le dit pas) ; « his brother / son / daughter » (1 500 sujets) ; le nom
de famille des titres à « of » ou virgule (4 596 + 2 808 titres) ; « the album » dans l'article d'une chanteuse (la dernière œuvre nommée).

# 8. Le plan pour un système solide (26 octobre 2026, à la demande de l'utilisateur : « pas de triche, du solide »)

**Le constat chiffré qui fonde ce plan.** Sur le test de 2Wiki (2 474 questions), le marcheur fait 49 % ; la base ne permet que 63 % (un
chemin existe) ; sur les cas où le chemin existe, le marcheur est à 78 %, et à 95 % sur les comparaisons. Le maillon faible est la lecture
du texte : 76 % des faits de preuve sont dans la base, donc 55 % des questions ont tous leurs faits. L'extracteur est une cascade de règles
sur l'arbre spaCy ; ses manques mesurés : arbres faux (tirets, casse de titre, noms nobles à virgules), tournures non couvertes (fragments
sans verbe, coordinations), coréférence limitée à he/she, entités sans identité (une personne = plusieurs graphies, les faits dispersés
entre elles), faits absents des paragraphes fournis (258 pères), contradictions non arbitrées. Chaque chantier ci-dessous porte un état
(**proposé** tant que l'utilisateur n'a pas tranché), sa mesure de fin, et qui le fait.

## 8.1 — Instrumentation d'abord : savoir exactement pourquoi un fait manque

- **8.1.1 Le banc de l'extracteur par phrase** (`poc/mesures/banc_extracteur.py`) : pour chaque fait de preuve de dev, la phrase du
  paragraphe qui le contient (alignement par les noms des deux entités), et le verdict : *écrit juste* / *écrit faux* (autre objet) /
  *non écrit* / *fait absent des paragraphes*. Sortie : une table par relation (les quatre verdicts en %), et pour les « non écrit » un
  échantillon lu avec l'arbre spaCy. Mesure de fin : la table existe, recalculée à chaque commit de l'extracteur. — assistant, 1 jour.
- **8.1.2 Les 797 questions sans chemin du test**, classées par le banc (absent des paragraphes / non lu / mal lu / graphie) : la part
  « absent des paragraphes » est le plafond du jeu lui-même, à retirer du dénominateur « possible ». — même outil.
- **8.1.3 Un tableau de bord de la chaîne** (`poc/mesures/tableau.py`) : à chaque commit, une ligne JSON (couverture par relation,
  précision des alias sur 200, compose, borne du marcheur, marcheur exact / fondées / précision quand il répond / refus justifiés,
  éditabilité) écrite dans `poc/data/mesures/journal.jsonl`, et TensorBoard pour les entraînements. Plus aucun chiffre rapporté sans
  cette ligne. — assistant, ½ jour.

## 8.2 — L'identité des entités : un nœud par article, les mentions rattachées

- **8.2.1 L'index des articles** : les 6,4 M de titres Wikipédia (déjà exportés) deviennent un index « forme normalisée → titre », avec
  les redirections si on les récupère (le dump en a) ; chaque mention de nom propre d'un paragraphe est rattachée au titre le plus
  probable (exact, puis sans parenthèse, puis par la forme longue du sujet de l'article, puis par les alias déjà écrits). Le nœud canonique
  d'une personne est son titre d'article ; toute autre graphie est un `alias`. Mesure de fin : sur 200 mentions tirées au sort, ≥ 95 % de
  rattachements justes (lecture humaine) ; le marcheur « alias gratuit » ne gagne plus rien (aujourd'hui 44 / 841). — agent, 2 jours.
- **8.2.2 La coréférence au-delà des pronoms** : « the film », « the couple », « his father », « the director » ramenés à l'entité du
  paragraphe (le sujet de l'article, ou la dernière entité du type demandé) ; une règle d'abord, mesurée par le banc 8.1.1 sur les
  faits « non écrit » qu'elle récupère. — agent, 1 jour.

## 8.3 — L'extracteur appris pour les relations typées (le changement de fond)

- **8.3.1 La supervision distante** : depuis 2Wiki train (167 454 questions, ≈ 300 000 triplets de preuve avec leurs paragraphes), un
  jeu de phrases étiquetées : (phrase, entité sujet, entité objet, relation) quand les deux entités sont dans la phrase, « aucune »
  sinon ; une vingtaine de relations (director, date of birth/death, place of birth/death, father, mother, spouse, child, sibling,
  country, country of citizenship/origin, publication date, performer, composer, educated at, employer, award received, inception…).
  Mesure de fin : la taille par relation et un échantillon lu (≥ 90 % d'étiquettes justes sur 100). — agent, 1 jour.
- **8.3.2 Le lecteur appris** (`poc/ingestion/lecteur.py`) : un classifieur (phrase avec les deux entités marquées → relation ou aucune),
  petit (un encodeur de phrase ouvert et léger ou spaCy + traits, à comparer), entraîné sur 8.3.1, qui écrit dans takalaya les mêmes
  liens et événements que les règles (mêmes rôles, mêmes formats). Les règles restent pour les relations non typées (l'extracteur
  général). Arbitrage quand règle et lecteur se contredisent : provenance + compte, le lecteur gagne au-dessus d'un seuil de confiance.
  Mesure de fin : couverture stricte des faits de preuve sur dev ≥ 90 % par relation typée, précision ≥ 90 % (banc 8.1.1), sans baisse
  des autres relations. — assistant + agent, 3 jours.
- **8.3.3 Les contradictions** : deux dates de mort, deux pères : la règle « parenthèse biographique d'abord » généralisée en un
  arbitrage par provenance (l'article de la personne gagne), les perdants gardés à compte 0 (visibles, non lus). — agent, ½ jour.

## 8.4 — Les bases

- **8.4.1 `2wiki-tout` v3** avec 8.2 + 8.3 : la base d'entraînement du marcheur (contextes de train + dev). Mesure : couverture dev ≥ 90 %.
- **8.4.2 Wikipédia anglais par étapes** (`--parts-max`), avec l'archive mmap de takalaya exposée au pont Python quand une base ne tient
  plus en mémoire (étape 8 de takalaya). Mesure : les 12 576 questions du dev de 2Wiki posées sur la base Wikipédia (pas les contextes) :
  c'est le test « monde réel ».

## 8.5 — Le marcheur

- **8.5.1 Le modèle de référence** = faisceau 8 + vérificateur + refus (en mesure ce soir). Protocole d'évaluation fixé : trois chiffres
  à chaque fois — sur toutes les questions ; sur celles dont la base a le chemin (le score du modèle) ; refus justifiés sur les autres.
- **8.5.2 Les données d'entraînement** : les 167 454 questions de train avec leurs chaînes de preuves (démonstrations guidées) sur
  2wiki-tout ; puis des questions générées depuis takalaya (`poc/jeux/generer.py`, formats des règles), en nombre illimité, pour apprendre
  le geste et non les faits ; puis un second jeu à sauts multiples (HotpotQA ou MuSiQue, licence à vérifier) pour mesurer la
  généralisation hors des tournures de 2Wiki.
- **8.5.3 L'alias gratuit dans la marche** : les sorties des alias d'un nœud offertes avec les siennes (pas de pas pour changer de
  graphie), jusqu'à ce que 8.2 rende ça inutile.
- **8.5.4 Les démonstrations à trois bonds** (grand-père par le père, lieu de mort du père du réalisateur) : H = 4 déjà, démonstrations
  guidées sans limite de bonds, budget de recherche relevé.
- **8.5.5 L'échelle** : quand la borne dépasse 85 %, d = 512 et plus d'époques, mesuré par la validation ; le renforcement gardé seulement
  s'il gagne sur le test.
- **8.5.6 Les erreurs restantes du modèle** (rôle mother/father confondu, →agent→ au lieu de →lieu_naissance→, arrêts) suivies par
  `dev.json.marcheur.erreurs.md` recalculé à chaque passage ; cible : ≥ 90 % sur les questions dont la base a le chemin.
- **8.5.7 Répondre « je ne sais pas »** (décidé par l'utilisateur le 26 octobre 2026 au soir). Trois cas, vus depuis la base, sans corrigé :
  (1) le fait est en base avec une valeur (ou une valeur plus comptée que les autres) → répondre ; (2) le fait n'y est pas — « What
  nationality is Geodeung of Geumgwan Gaya's mother? » : aucun lien `mere` pour Geodeung, aucun paragraphe ne la nomme → **« je ne sais
  pas »** ; (3) plusieurs valeurs à égalité de compte (deux pères à 1 chacun) → **« je ne sais pas »**, pas de tirage. La base ne sait
  jamais qu'un fait est faux, seulement qu'elle ne l'a pas : la réponse n'est jamais « il n'en a pas ». Conséquence pour l'entraînement :
  les questions écartées de `train.sachable.json` (39 893 non strictes sur 167 454) ne sont pas jetées ; celles dont un fait manque en base
  servent d'exemples dont la sortie attendue est « je ne sais pas ». Mesures : précision quand il répond, refus justifiés (la base n'avait
  pas le fait), refus injustifiés (elle l'avait, sans égalité). État : décidé ; à coder quand le marcheur reprend.

## 8.6 — L'interface générative (décidé par l'utilisateur le 27 octobre 2026 ; état : **fait**, v2 mesurée et lue le 27 octobre au soir, §8.6.7)

**De quoi on parle.** L'interface générative est la couche qui met en phrase ce que takalaya et le répondeur (`compose.py`, le
marcheur) ont trouvé. Elle ne sait rien : elle reçoit des faits (sujet, relation, objet) et, pour une question, la question et la
réponse, et elle écrit une phrase anglaise qui ne dit que ces faits. Exemple réel (dev de 2Wiki, trace de `compose.py`) : la question
« Who is the mother of the director of film Polish-Russian War? », les faits (Polish-Russian War, director, Xawery Żuławski) et
(Xawery Żuławski, mother, Małgorzata Braunek) → « The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata
Braunek. ». Avant ce chantier, la sortie était la réponse seule (« małgorzata braunek »). Code : `poc/intellect/interface_jeu.py`
(le jeu), `interface_questions.py` (les gabarits, le refus, le jeu de questions), `interface_modele.py` (le réseau), `interface_entrainer.py`,
`interface_verifier.py` (la relecture), `interface_generative.py` (le point d'entrée), `poc/mesures/interface_mesurer.py` ; tests
`test_interface_*.py` (7 fichiers, 30 tests). Branché sur `compose.py --phrase`.

### 8.6.1 — Les décisions (décidé par l'utilisateur, 27 octobre 2026)

- **Un petit modèle entraîné de zéro**, pas un modèle de langue existant : un modèle préentraîné apporte ses propres connaissances, donc
  des inventions. Encodeur-décodeur, tokeniseur à nous.
- **Entrée** : la question éventuelle, la réponse (`<a>`), une marque de mention du sujet (`<m> nom`, ou le pronom écrit `<m> he` pour
  les phrases d'entraînement qui l'emploient), puis les faits `<f> sujet <r> relation <o> objet` ; une date en AAAA, AAAA-MM ou AAAA-MM-JJ
  (la précision écrite) ; « ? » pour un objet inconnu. **Sortie** : une phrase.
- **Filtre de fidélité du jeu, obligatoire** ; **relecture de chaque phrase produite**, la phrase rejetée au moindre fait ajouté, la
  suivante du faisceau essayée, à défaut le gabarit ; **« je ne sais pas » nomme ce qui manque** (§8.5.7), jamais « il n'en a pas ».

### 8.6.2 — Le jeu faits → phrase (fait ; `poc/data/jeux/interface/`)

- **La source** : le jeu V2 (§8.12) lu à l'envers. Pour chaque phrase d'un article, ses faits Wikidata alignés deviennent l'entrée et
  la phrase la sortie. Le problème : une phrase de Wikipédia dit presque toujours plus que ses faits alignés (« … was a Norwegian military
  officer and government official » : « government official » n'est pas un fait aligné). Appris sur elle, le modèle apprendrait à
  ajouter.
- **Le filtre** (`juger_phrase`) : seuls les faits gardés par le filtre du jeu V2 couvrent la phrase (leur forme écrite, le sujet tiers,
  le sujet : son nom ou une suite de ses mots, « Quinn » pour « Wayne Quinn ») ; puis trois réductions sûres — une parenthèse sans rien
  de couvert est retirée (« Respect (Regwoupman Sitwayen Pou Espwa) is a political party in Haiti. » → « Respect is a political party
  in Haiti. »), un dernier élément coordonné non couvert est retiré (« an American actor and singer » → « an American actor »), un
  qualifiant non couvert juste avant un nom commun couvert est retiré (« a German medieval chronicler » → « a German chronicler » ;
  jamais un ordinal, un superlatif, une négation, une quantité) ; enfin le reste ne doit contenir **aucun chiffre, aucun mot à
  majuscule, et que des mots-outils ou des mots de relation admis pour les relations présentes** (« born » seulement avec une date ou un
  lieu de naissance). Les mots de sorte du reste (« district », « film », « footballer ») qui nomment l'objet d'un fait instance of /
  occupation / genre du sujet dans Wikidata sont réalignés (ajoutés à l'entrée). Une date est prise telle que la phrase l'écrit (« 31
  December 1901 » quand Wikidata n'a que 1901) ; une forme qui contient deux années (« 1895–1972 ») rejette la phrase.
- **Résultat** : train **535 379 paires gardées sur 11 914 884 phrases (4,5 %)**, dev 5 354, test 5 548, eval-externes 17 531 (3,6 %).
  Rejets du train : mot hors de la liste 4,94 M, nom propre hors des faits 2,86 M, sujet absent de la phrase 1,90 M, aucun fait gardé
  0,95 M, chiffre hors des faits 0,71 M. 3,06 faits par phrase (1 fait : 126 000 ; 2 : 108 457 ; 3 : 108 607 ; 4 : 107 051) ; relations
  les plus fréquentes : occupation 268 032, date of birth 188 841, country 187 445, instance of 180 262, country of citizenship 160 856.
- **Lu** : 50 paires gardées tirées au sort, **0 ajout sur 50** ; une phrase sans sujet (« Is a stadium in Aizuwakamatsu… », le nom
  japonais perdu à l'export du corpus) → règle « sujet non retrouvé » ajoutée et jeu reconstruit.
- **Le jeu de questions** (`interface_questions.py`) : le jeu V2 n'a pas de phrases de réponse. Elles sont écrites par gabarit depuis les
  preuves du train de 2Wiki (167 419 questions : la chaîne vraie, la réponse) ; une sur cinq est tronquée au hasard (un saut et la suite
  en « ? ») et sa sortie est le refus : 33 486 refus. 1 % des questions (1 711, par hachage) tenues à l'écart pour la validation. Les
  gabarits : par relation, la proposition (« {S} was born in {O} »), la relative (« who was born in {O} »), le groupe nominal (« the
  director of {S} ») et la question indirecte (« where {S} was born ») ; une comparaison commence par la décision (« The Mask of Fu Manchu
  came out first: … »), une inférence par la relation dérivée (« X's paternal grandfather is A: … »). **Conséquence** : sur les questions,
  le modèle a appris ces gabarits ; la langue « libre » ne vient que du jeu V2.

### 8.6.3 — Le modèle et l'entraînement (fait)

- Tokeniseur BPE au niveau de l'octet, 16 000 entrées, appris sur 400 000 paires du train (un nom se découpe pareil à l'entrée et à la
  sortie : le décodeur apprend à le recopier). Transformeur encodeur-décodeur, normalisation avant chaque bloc, d = 512, 8 têtes, 6 + 6
  couches, plongements partagés : **52,6 M de paramètres**. Données : 701 087 paires (535 379 du jeu V2 + 165 708 questions), jetons en
  int16 (`jetons/`, 171 Mo pour tout le dossier).
- RTX 5070 Ti, bf16, AdamW 7·10⁻⁴, montée sur 2 000 pas puis cosinus, lots de 24 000 jetons, 4 chargeurs, lissage 0,1 :
  **15 époques, 22 980 pas, 3 901 s** (254 s par époque, 185 000 à 193 000 jetons/s). Perte de validation (sans lissage) : 0,293 (époque
  1), 0,209 (2), 0,183 (3), 0,175 (4), 0,167 (5), **0,162 (8, le meilleur, gardé dans `interface_generative.pt`)**, puis remontée à
  0,180 (15) : sur-apprentissage après l'époque 8. TensorBoard : `poc/data/journaux/interface/v1`.

### 8.6.4 — La relecture (fait ; `interface_verifier.py`)

- **Les mots** : chaque nom propre, nombre et date de la phrase doit venir de l'entrée (une suite des mots d'une valeur, un gentilé :
  « Norwegian » pour Norway, une date de même année, et de même mois et jour quand la phrase les écrit) ; un nom abîmé (« érèse
  Sanchez-Schmid » pour « Thérèse ») est une invention.
- **Le lecteur V2** (`lecteur_paragraphe_v2.pt`) relit la phrase, proposition par proposition, avec pour titre chaque sujet nommé dans
  la proposition ; un fait lu dont l'objet n'est pas une valeur de l'entrée, ou qui relie deux valeurs par une relation qu'aucun fait ne
  porte (« who is a citizen of Sokuluk District » quand Sokuluk District est le lieu de naissance), est une invention. Tolérés, parce que
  le lecteur s'y trompe sans que la phrase n'ajoute rien : les relations de lieu et de sorte entre deux valeurs de l'entrée, les
  relations inverses (father / child), le fait prêté au titre quand le vrai sujet est écrit entre les deux (« X's father is Selim II,
  whose mother is Hürrem Sultan »).
- **Les défauts d'écriture** (rejet aussi) : répétition (« Norfolk, Norfolk », sauf un nom de l'entrée : « New York, New York »), phrase
  tronquée (« Agalliu is a. »), mot manquant (« USS Protector was a of the United States Navy. », appris des références où l'export
  du corpus a perdu un mot : 388 paires du train ont « a of »), sujet non nommé, une relation de parenté dite plus souvent que l'entrée
  ne la donne (« Frederick of Arborea's mother is Eleanor, whose father is Eleanor »).
- **Fausses alertes** : la même relecture sur les phrases de référence du test trouve une invention dans 3,1 % (bruit d'alignement du
  jeu V2 compris : « born … in Uruguay » aligné comme nationalité) ; les défauts « sujet non nommé » y montent à 15,8 % parce que les
  références emploient « He » (l'entrée de mesure demande le nom).

### 8.6.5 — Les mesures (fait ; `poc/data/mesures/interface.mesures.{json,txt}`, `interface.<partage>.jsonl`)

« Avant » = la première phrase du faisceau (5 phrases) ; « après » = la phrase que l'interface rend (la première vérifiée qui omet le
moins, sinon le gabarit). Le rappel écrit = part des faits de l'entrée dont l'objet est écrit dans la phrase ; le rappel relu = part que
le lecteur V2 relit. L'invention = part des phrases où la relecture trouve au moins une invention.

| | test (5 548 phrases, 16 985 faits) | eval-externes (17 531, 68 983) |
|---|---|---|
| chrF avant / après / gabarit seul | 92,6 / 91,6 / 64,6 | 88,8 / 88,1 / 62,2 |
| BLEU avant / après / gabarit seul | 86,6 / 82,4 / 20,1 | 80,5 / 76,1 / 18,0 |
| rappel écrit avant / après | 98,2 / 99,0 % | 95,8 / 97,7 % |
| rappel relu avant / après (références : 69,0 / 71,3 %) | 68,3 / 68,8 % | 68,0 / 69,2 % |
| invention avant / après (références : 3,1 / 4,6 %) | 3,5 / 0,7 % | 5,8 / 0,7 % |
| défaut d'écriture avant / après | 3,3 / 0,1 % | 4,7 / 0,2 % |
| première phrase du faisceau / 2e à 5e / gabarit | 92,0 / 4,6 / 3,4 % | 85,4 / 10,0 / 4,7 % |
| identique à la référence | 57,0 % | 42,9 % |

L'invention « après » (0,7 %) est celle des phrases de gabarit que la relecture rejette à tort (le gabarit ne dit que les faits).

**Les questions** (200 questions du dev de 2Wiki tirées au sort, hors « gabarit inconnu ») :
- traces de `compose.py` : 141 complètes, 59 incomplètes ; la phrase contient la réponse de la trace **141 / 141**, la réponse attendue
  **127 / 127** quand la trace est juste ; refus quand la trace n'a pas de réponse **57 / 59** (96,6 % ; les 2 autres ont tous leurs faits mais compose n'a pas rendu de réponse :
  l'interface dit les faits), refus quand la trace a la réponse 0 ; vérifiée
  97 % ; modèle 96,5 %, gabarit 3,5 %.
- marches du marcheur (`dev.json.marcheur.tout2.test.jsonl`, rôles takalaya traduits en relations par `ROLE_RELATION`, les autres gardés
  tels quels) : 193 complètes ; réponse de la marche dans la phrase 99,5 % ; vérifiée 89 % ; modèle 72,5 %, gabarit 24 % (les rôles sans
  relation, « →possession », « ~closest~ », sont hors de ce que le modèle a vu).

**Lu** (`poc/data/mesures/interface.jugements.tsv`, sorties de la version finale) : **30 du test + 30 de eval-externes : 53 fidèles, 3
omettent** (deux acteurs d'une distribution, un lieu), **2 inventent** (« Keşan had a population of 356 » pour Kozköy, Keşan : un
morceau du nom du sujet pris pour le sujet ; « located in Newcomb, New Mexico » tiré du nom « Newcomb High School », la référence dit la
même chose), **2 mal écrites** (« was a United States Navy . », « was released in 1953 and starring »). **40 réponses : 39 fidèles à la
trace** (dont 11 refus qui nomment ce qui manque, et 2 où la trace de compose est fausse : la phrase dit la trace), **1 mal écrite**
(« the Bag Man »). Exemples : « Thomas of Woodstock, 1st Duke of Gloucester's paternal grandmother is Isabella of France: Thomas of
Woodstock, 1st Duke of Gloucester's father is Edward III of England, whose mother is Isabella of France. » ; « The director of Bollywood
Calling is Nagesh Kukunoor, but I don't know which award Nagesh Kukunoor received. ».

### 8.6.6 — Ouvert (mis à jour par la v2, §8.6.7)

- **Fait par la v2** : les deux inventions lues de la v1 (« Keşan had a population of 356 » ; « located in Newcomb, New Mexico ») sont
  rejetées (nom coupé ; morceau du nom du sujet écrit comme un lieu) ; le jeu sans « a of » ni « At the , » et le modèle réentraîné ; le
  test d'éditabilité fait.
- **Ouvert** : le jeu n'applique pas encore les règles de relecture ajoutées après sa construction (sexe non donné, métier prêté, agent
  prêté, lieu non donné, juxtaposition pour une valeur qui n'est pas un lieu) : la relecture des références du test en trouve 6,8 %
  (« Yang Yang (born 24 August 1976 in Jiamusi…) » sans fait de lieu de naissance ; « Sumska was married to actor Vyacheslav Sumsky » pour
  le métier de Sumska). Le prochain entraînement doit filtrer le jeu par la relecture entière.
- **Ouvert** : les questions à un saut (« Who is X's mother? ») ne sont toujours pas dans le jeu de questions.
- **Ouvert** : le marcheur. Ses sauts sans relation Wikidata (« ~closest~ », « →possession », « agent→lieu(bear) ») ne se convertissent
  pas en faits existants : « closest » est un saut de proximité, pas un fait ; « →agent Die » est un rôle d'événement sur un verbe mal lu.
  Sur 200 marches, 80 en ont au moins un ; sur les 48 marches passées au gabarit par la v1, 38. La v2 les envoie toutes au gabarit (la
  phrase dit le rôle tel quel) : le modèle les traduisait en relation connue (« who is a citizen of Turlock, California » pour
  « agent→lieu(bear) »), ce que la relecture ne peut pas vérifier. Gabarit du marcheur : 24 % → 48,5 %.
- **Ouvert** : la trace de compose ne garde que le premier pays d'une personne ; compose répond « yes » à « same country » dès qu'un pays
  est commun aux deux listes (`pays_tous`). D'où des désaccords (Lothar Mendes : Germany dans la trace, « yes » rendu) ; la trace devrait
  porter le pays commun.

### 8.6.7 — La v2 (27 octobre 2026 au soir ; état : **fait**, mesurée et lue)

**De quoi on parle.** Les essais du 27 octobre (23 phrases écrites par la v1 à partir de faits donnés à la main et de 14 questions du dev
de 2Wiki passées par `compose.py`) ont trouvé des phrases fausses que la relecture laissait passer, et des phrases mal écrites. La v2 :
des règles de relecture nouvelles, le jeu refiltré, le modèle réentraîné, puis les mesures et la lecture à la main.

#### 8.6.7.1 — Les règles de relecture ajoutées (`interface_verifier.py` ; une phrase qui en enfreint une est rejetée, la suivante du faisceau est essayée, à défaut le gabarit)

Chaque règle avec la phrase réelle qui l'a fait poser (v1 → v2) :

- **Juxtaposition** (`juxtapositions`) : « A, B » (ou « A in B » pour un lieu A) où B est l'objet d'un fait de lieu ou de pays et aucun fait
  ne met A dans B. Faits (Marie Curie, place of birth, Warsaw), (Marie Curie, country of citizenship, France), (Marie Curie, spouse,
  Pierre Curie) : « Curie was born in Warsaw, France, married to Pierre Curie. » (fait lire Varsovie en France) → « Marie Curie was born
  in Warsaw and is a citizen of France, and Marie Curie's spouse is Pierre Curie. » (gabarit). Admis : un fait (A, country / located in /
  location / dans / part of, B) ; A et B situent tous deux le même sujet (« S is in A, B » quand l'entrée a S located in A et S country
  B) ; une liste (deux objets du même sujet par la même relation) ; « A, B » écrit dans une seule valeur (« Los Angeles, California »).
- **Nom coupé** (`noms_coupes`) : le sujet de chaque fait et l'objet d'une relation de personne (father, spouse, director…) de deux mots ou
  plus doivent être écrits en entier au moins une fois, avant toute reprise courte. « Camus was born on 7 November 1913. » → « Albert Camus
  was born on 7 November 1913. » ; « Halaevalu Mataʻaho's spouse is … » → « Halaevalu Mataʻaho ʻAhomeʻe's spouse is … ». Décidé : la
  partie avant la virgule compte comme nom entier quand la partie après est un seul mot (le lieu qui départage un titre : « Kozköy » pour
  « Kozköy, Keşan », « Andersonville » pour « Andersonville, Georgia ») ; un titre après la virgule fait partie du nom (« John Stafford »
  seul ne nomme pas John Stafford, 1st Earl of Wiltshire : il y a d'autres John Stafford). Les lieux et les pays sont exemptés comme
  objets (« United States » pour « United States of America »). Un morceau du nom écrit après « in / at / from / near » n'est pas une
  reprise : « Newcomb High School is a high school located in Newcomb, New Mexico » est rejetée.
- **Conclusion contredite** (`conclusion_contredite`, `interface_questions.conclusion_des_faits`) : pour une comparaison, la décision écrite
  (« Yes » / « No », le nom choisi) doit être celle que les faits donnent (deux pays égaux, gentilés et alias compris, `compose.meme_pays` ;
  la date la plus ancienne pour first / earlier / older, la plus récente pour later / more recently / younger ; rien pour lived longer,
  more directors, ou quand une chaîne ne finit pas sur un pays). **Décidé : quand la réponse du répondeur contredit ses propres faits,
  la phrase dit la conclusion des faits, et le désaccord est rendu** (champ `desaccord` de `mettre_en_phrases`, `phrase_desaccord` dans
  les traces de `compose.py --phrase`). Pourquoi : une phrase lue seule doit être juste d'un bout à l'autre ; comparer deux valeurs
  écrites dans la phrase n'est pas un savoir ; le désaccord n'est pas caché, il est compté. Exemple (essais, dev de 2Wiki) : « Are director
  of film Ladies' Man (1931 Film) and director of film The Darling Of The Rich both from the same country? », compose « yes », faits Germany
  / United States : « Yes: … » → « No: The director of Ladies' Man is Lothar Mendes, who is a citizen of Germany, and … John G. Adolfi, who
  is a citizen of United States. », `desaccord` = {yes → no}. Le prix : quand le fait de la base est faux, la conclusion l'est aussi (« No:
  David Wants to Fly is from Sieveking… » : Sieveking est un nom de personne lu comme pays ; l'attendu est « yes »).
- **Sans verbe** (`sans_verbe`) et **année sans nom** (`mot_manquant`) : « Paris, Japan. » pour (Paris, country, Japan) → « Paris is in
  Japan. » ; « The Third Man is a 1949 directed by Carol Reed. » → « The Third Man was released in 1949 and was directed by Carol Reed. »
  (« a 1949 film directed by » est aussi rejetée : voir le mot hors des faits).
- **Mot hors des faits** (`mots_hors_des_faits`) : la règle du filtre du jeu appliquée à la phrase produite — un mot en minuscules doit
  être un mot-outil, un mot d'une relation présente, un mot des gabarits ou d'une valeur. Lu : « The Azerbaijan basic is a semi-presidential
  repcra. », « Enrique Fernando was born in saxophonist. ». Conséquence : « film » sans fait « instance of film » est une sorte ajoutée.
- **Date prêtée** (`dates_pretees`) : une date de l'entrée écrite pour un autre sujet (le dernier sujet daté nommé avant elle). Lu dans les
  réponses : « … and the Bag Man was released in 1970. » (2014 dans les faits), vérifiée par la v1.
- **Agent prêté** (`agents_pretes`) : l'agent d'un participe (« written / directed / produced / composed by », « starring ») doit être
  l'objet de la relation du participe. Lu : « Attack Force is a … film written and directed by Michael Keusch » (le scénariste est Steven
  Seagal) → « … directed by Michael Keusch and written by Steven Seagal. ».
- **Métier prêté** (`metiers_pretes`) et **sexe non donné** (`genres_inventes`) : « Fred Rains was the father of the actor Claude Rains »
  pour (Fred Rains, child, Claude Rains), (Fred Rains, occupation, actor) → « Fred Rains' child is Claude Rains and Fred Rains is an actor. »
  (gabarit). Lu aussi : « Asunción Balaguer is the father of the actress Teresa Rabal » (une femme ; la relation child ne dit pas le sexe).
  Admis : le mot de la relation présente (« mother » pour un fait mother) et les mots de la question.
- **Nom composé** (dans `relire_mots`) : deux morceaux de deux valeurs collés en un nom. Lu : « … father is Prince Arthur, Duke of
  Connaught, and Princess Arthur, Duke of Connaught. ».
- **Lieu fabriqué** (`lieu_fabrique`, `lieux_non_atteints`) : un lieu écrit pour un sujet que les faits d'inclusion n'y mènent pas. Lu dans
  l'éditabilité : « Al-Qurna District is a district of the Basra Governorate » quand l'entrée met Al-Qurna dans Võru County ; « Zentbach
  is a river of Upper Franconia, Bavaria » quand rien ne met Zentbach dans Upper Franconia.
- **Répétition** : un fait dit deux fois (« Francis Dundas is a citizen of United Kingdom, and Francis Dundas is a citizen of United
  Kingdom. »), une valeur écrite plus de fois que les faits ne la portent (« … Demi Moore, Bruce Willis, …, Demi Moore », « Paris is
  located in Paris, Japan »).
- **Le pays toléré** : un fait de lieu ou de sorte lu entre deux valeurs de l'entrée n'est plus toléré que si le vrai sujet est nommé dans
  la même proposition, ou si un fait relie déjà les deux valeurs. Lu : « The director of Prisoner of Paradise is Stuart Sender, who is in
  Canada » (Canada est le pays de l'autre film).
- **Les rôles bruts du marcheur au gabarit** (`relation_brute`), voir §8.6.6.
- **Le refus sans aucun fait** (`question_indirecte_du_texte`) : « I don't know where the director of film Zorbek died was. » → « I don't
  know where the director of film Zorbek died. ». Sur les 12 576 questions du dev de 2Wiki : 0 repli « the answer to the question … » ;
  100 refus lus (un par forme de question tirée au sort) : 100 grammaticaux. Les formes : WH + is/was (+ participe final), WH + did/does
  (le verbe conjugué), le mot interrogatif sujet (« who died first, A or B »), les questions fermées (« whether … »), « Where was the place
  of burial of X » → « where X is buried ».
- Corrigés au passage : le « İ » turc (`cle` le coupait : « İkinci » relu « i kinci », une invention à tort) ; le gabarit des relations en
  « of » (« The capital of of Magnolia… » → « Magnolia, Arkansas is the capital of Columbia County, Arkansas ») ; la décision d'une
  comparaison sans le type de la question.

#### 8.6.7.2 — Le jeu et le modèle v2

- `interface_jeu.py` refiltré avec les règles de l'époque (mot manquant, sans verbe, juxtaposition, nom coupé) : train **527 600** paires
  (v1 535 379 ; rejets nouveaux : mot manquant 3 032, sans verbe 2 047, juxtaposition 1 407, nom coupé 206 ; sujet non retrouvé 15 269),
  test 5 481, eval-externes 17 335, dev 5 280 ; 0 « a of », 0 « At the , ». Une juxtaposition est d'abord réalignée depuis Wikidata (le
  fait (Aarhus, country, Denmark) ajouté à l'entrée quand Wikidata le porte : P17, P131, P276, P706), écartée sinon.
- **La marque de mention « court »** : 41 663 références n'écrivent le sujet qu'en partie (« Korzybski studied… » pour Alfred Korzybski) ;
  leur entrée dit `<m> court`, et l'interface demande toujours `<m> nom` : le modèle v2 écrit le nom entier (« Albert Camus was born… » au
  premier rang du faisceau ; la v1 écrivait « Camus » aux trois premiers rangs).
- Tokeniseur v1 gardé ; même réseau (52,6 M) ; 9 époques, lots de 16 000 jetons (la carte est partagée : 10 Go au lieu de 15), taux
  6·10⁻⁴ ; meilleure perte de validation **0,1576 à l'époque 7** (la v1 sur le même dev : 0,1605). `interface_generative.pt` = la v2 ;
  la v1 gardée en `interface_generative.v1.pt`.

#### 8.6.7.3 — Les mesures (`poc/data/mesures/interface.mesures.{json,txt}` ; clés « · v1 » pour le modèle v1 avec la relecture v2)

« Avant » = la première phrase du faisceau relue ; « après » = la phrase rendue ; l'invention « après » est celle des gabarits que la
relecture rejette à tort (le gabarit ne dit que les faits). Trois colonnes : la v1 telle que publiée (§8.6.5 : ancien test, anciennes
règles) ; le modèle v1 relu par les règles v2 sur le nouveau test ; la v2.

| test (5 481 phrases) | v1 publiée | modèle v1, règles v2 | v2 |
|---|---|---|---|
| invention avant relecture | 3,5 % | 6,9 % | 7,0 % |
| invention après | 0,7 % | 2,4 % | 1,9 % |
| défaut d'écriture avant | 3,3 % | 18,7 % | 4,4 % |
| gabarit | 3,4 % | 15,4 % | 7,0 % |
| chrF avant / après | 92,6 / 91,6 | 92,7 / 87,6 | 92,4 / 89,1 |

| eval-externes (17 335) | v1 publiée | modèle v1, règles v2 | v2 |
|---|---|---|---|
| invention avant / après | 5,8 / 0,7 % | 9,8 / 1,2 % | 10,1 / 1,1 % |
| gabarit | 4,7 % | 14,6 % | 7,6 % |
| chrF avant / après | 88,8 / 88,1 | 88,9 / 86,5 | 89,7 / 87,6 |

Ce que disent ces chiffres : les règles v2 trouvent deux fois plus d'inventions dans la première phrase du faisceau (3,5 → 7,0 %) — ce
sont surtout des sexes non donnés (« the son of »), des métiers prêtés et des lieux non donnés, que la v1 laissait passer ; elles en
trouvent aussi dans les références (fausses alertes et bruit du jeu : 3,1 → 6,8 % sur le test). Le modèle v2 abaisse le défaut
d'écriture de 18,7 à 4,4 % (le nom entier) et le gabarit de 15,4 à 7,0 % à règles égales. Le chrF « après » baisse (91,6 → 89,1) parce
que plus de phrases sortent au gabarit et que le nom entier s'écarte des références qui écrivent « Camus ».

**Questions** (200 du dev de 2Wiki, même tirage) : compose — réponse de la trace dans la phrase 141 / 141, réponse attendue 127 / 127,
refus 57 / 59, vérifiée 93 % (v1 publiée 97 %), gabarit 7,5 % (3,5 %), désaccords 0 dans ce tirage (2 dans les 14 essais : Lothar
Mendes, Sieveking) ; marcheur — réponse de la marche 191 / 193, vérifiée 81,5 % (89 %), gabarit 48,5 % (24 %, les rôles bruts), désaccords 2.

**Éditabilité de la phrase** (`interface_mesurer.py editabilite`, `interface.editabilite.jsonl`) : 50 paires du test ; dans chacune l'objet
d'un fait (qui n'apparaît dans aucun autre fait) est remplacé par l'objet de la même relation pris dans une autre paire (« Milko Kelemen,
date of birth, 1924-03-30 » → « 1972-05-04 » : « Milko Kelemen (4 May 1972 – 8 March 2018) was a Croatian composer. »). Compte
automatique : la nouvelle valeur dite et l'ancienne absente **45 / 50** (v1 : 47) ; lu : 3 des 5 restants sont des artefacts du compte
(l'ancienne valeur « district » est un mot du nom « Al-Qurna District », « national park » de « Biriwal Bulga National Park », «
census-designated place » d'un fait parasite du jeu) ; les 2 autres écrivent la nouvelle valeur par son seul nom de tête (« a gewog »
pour « gewog of Bhutan », « a township » pour « township of Iowa »). Aucune phrase ne dit l'ancienne valeur du fait modifié.

#### 8.6.7.4 — La lecture à la main (`poc/data/mesures/interface.jugements.v2.tsv`, colonnes jugement_v2 et note_v2)

173 phrases lues : les 100 fiches de la v1 reproduites (60 sorties de faits, 40 réponses), 50 nouvelles tirées au sort (20 du test, 20 de
eval-externes, 10 réponses), les 23 essais. **0 invention, 0 déformation lue** ; 5 mal écrites ; 11 omissions ; 157 fidèles.

- 60 sorties de faits : 50 fidèles, 7 omettent (un fait dont l'objet est déjà écrit pour une autre relation : le scénariste ou le directeur
  de la photographie qui est aussi le réalisateur, 4 fois ; « rock band » pour progressive rock ; Piazza della Signoria ; work location), 3 mal écrites (« USS Protector
  was a United States Navy . », « La mujer desnuda (1953) is starring … », « The 00 Schneider – … » ). Les 2 inventions de la v1
  (Keşan, Newcomb) : « Kozköy has a population of 356. » ; Newcomb au gabarit.
- 40 réponses : 40 fidèles à la trace (dont 11 refus qui nomment ce qui manque et 2 traces fausses dites telles quelles) ; la mal écrite
  de la v1 (« the Bag Man ») et sa date prêtée sont parties au gabarit.
- 50 nouvelles : 46 fidèles, 4 omettent.
- 23 essais : 21 fidèles, 2 mal écrites (« Emperor Shizong (Yelü Ruan » : la valeur de la trace est coupée ; « the Three from the
  Filling Station » : l'article du titre en minuscule).
- Exemples : « Albert Camus was born on 7 November 1913. » ; « Marie Curie was born in Warsaw and is a citizen of France, and Marie
  Curie's spouse is Pierre Curie. » ; « The Third Man was released in 1951 and was directed by Orson Welles. » (après modification) ;
  « Una prostituta … came out first: Una prostituta … was released in 1970 and The Bag Man was released in 2014. » ; « Fred Rains' child
  is Claude Rains and Fred Rains is an actor. ».

## 8.7 — Le rythme

Chaque chantier : tests verts, mesure de fin dans `journal.jsonl`, commit, push, une ligne dans §7.4. Les chantiers 8.1, 8.2 et 8.3.1
peuvent partir en parallèle (agents sur des fichiers disjoints), l'assistant garde 8.3.2 et 8.5. Ordre proposé : 8.1 → 8.2.1 + 8.3.1 →
8.3.2 → 8.4.1 → 8.5.2 → 8.4.2.

## 8.8 — L'identité des entités et les chaînes coupées (décidé avec l'utilisateur le 26 octobre 2026 après-midi)

**Le constat.** Sur les 6 557 questions du dev dont tous les faits sont écrits justes et lus sans ambiguïté, 5 976 (91,1 %) ont une
chaîne continue dans la base, 5 487 (83,7 %) une chaîne qui suit les preuves bond par bond ; au total **5 976 questions sur 12 576
sont « au vert » (47,5 %)**. Les coupures, paire de faits par paire : 547 où les deux faits sont sur le même nœud (un défaut de l'outil
de démonstrations guidées, pas de la base), ≈ 325 vraies coupures d'identité (le nœud atteint n'est pas celui qui porte le fait suivant :
`napoléon alexandre berthier` contre `napoléon alexandre berthier 2nd prince of wagram`), 137 non lues par le script. Et un défaut
nouveau : **la clé d'un article retire la parenthèse de son titre**, donc « Thomas Jefferson » et « Thomas Jefferson (film) » sont le
même nœud — 3 431 articles fusionnés en 1 453 nœuds dans les contextes du dev, 49 977 en 19 064 dans 2wiki-tout (13 %).

**Décidé (l'utilisateur : « le lecteur doit comprendre de quelle entité il s'agit et le propager » ; « les composés s'imbriquent, et
passer d'un nom à un nom plus long qui le contient est un saut »), dans cet ordre :**
1. **La clé d'un article est son titre complet** (parenthèse comprise) ; la forme courte devient un nœud partagé relié par `alias` à
   chaque homonyme. Mesure : sujets à plusieurs valeurs, verdict strict. *Fait le 26 octobre (§7.4 « La clé d'article ») : juste et lu
   76,11 → 76,94 %, faits à plusieurs valeurs 8 341 → 8 057, écrit juste 27 289 → 27 286, compose 6 923 → 7 009.*
   *Changé le 26 octobre au soir (point 5) : la forme courte est reliée à chaque clé par `precise` (et la clé à elle par `generalise`),
   plus par `alias` — « fame » et « fame (1936 film) » ne sont pas la même chose écrite autrement.*
2. **Les liens `précise` / `généralise`** entre noms (le saut entre un nom et un nom plus long qui le contient) : au moins deux mots
   dans le nom court, un rang différent (2nd / 3rd, II / III) ne se relie jamais, pas de passage court → long → autre court, nombre de
   cibles borné. D'abord en liens (sans changer takalaya) ; en composés imbriqués si la mesure montre que le saut sert. Mesure : les
   ≈ 325 coupures, la part au vert.
   *Fait le 26 octobre (§7.4 « Les liens precise / generalise ») : 6 072 paires (12 144 liens) ; chaîne continue sur le jeu sachable 6 010 →
   6 144 (+134, 0 perdue ; inference 65,4 → 74,1 %, compositional 85,8 → 89,1 %) ; 60 des 295 coupures du marcheur reliées ; banc
   inchangé ; précision lue 90 à 94 % (cible 95 % non tenue).*
3. **Le lecteur au niveau du paragraphe** : regroupe les mentions d'une entité dans l'article (titre, pronoms, nom de famille, « the
   film »), lie l'entité à un article par le contexte (le candidat dont le paragraphe confirme la relation en retour), écrit chaque fait sur
   le nœud lié. Mesure : banc strict, coupures.
4. **L'outil de démonstrations guidées** réparé (les 547 chaînes continues qu'il ne trouve pas). Mesure : l'écart « un chemin existe » /
   « suit les preuves » se ferme.
Les étapes 1, 3 et 4 partent en parallèle ; la 2 après la 1. La mesure « au vert » par question entre au banc.

5. **Les homonymes absorbés par les alias** (décidé le 26 octobre au soir ; règle : `alias` veut dire « la même chose écrite
   autrement », il ne relie jamais deux entités distinctes ; fait).
   - *Le constat.* Le banc, la couverture et le marcheur traversent `alias` sans compter de saut. Sur la base canonique (commit a1526b4),
     2 840 faits sont « juste ambigu » ou « juste non lu » ; pour 1 088 d'entre eux, la valeur fausse la plus comptée est portée par un
     AUTRE sujet que celui qui porte la juste. Exemple : « Henry IV of France », mère : la base écrit `henry iv of france →alias→ henry iv`
     (sa forme courte) ; douze autres noms longs ont le même alias (`emperor henry iv`, `henry iv of castile`…) ; le nœud `henry iv` porte
     `agnes of poitou`, la mère de l'empereur, et le banc la lisait à égalité avec Jeanne d'Albret.
   - *Les chemins, chiffrés sur les 1 088* (script de diagnostic, provenance de chaque alias par instrumentation de l'ingestion) :
     **747 par une heuristique du banc**, `titres_apparentes` — un titre du contexte qui ressemble au nom est ajouté au sujet, même quand le
     sujet a son propre paragraphe (« Juan Carlos (footballer, born 1965) » pour « Juan Carlos Gumucio », « The Condemned 2 » pour « The
     Condemned ») ; **98 par `cles_du_contexte`**, qui rendait tous les homonymes quand la question n'en cite aucun (« naked hearts (1916
     film) » de Rupert Julian pour « Naked Hearts » d'Édouard Luntz) ; **47 par le résolveur**, qui ajoutait la suite des lemmes même
     quand elle nomme autre chose (« A Dream or Two Ago » → `dream`, « The Iron Man » → `iron man`) ; **174 par un `alias` de la base vers
     un nom court partagé** — écrit par la consolidation 73, la règle de parenté 53, l'identité 25, le sujet au titre 17, la première phrase
     13 ; **0 par le lien de la clé d'article** (déjà écarté par `couverture.est_lien_d_homonyme`) ; 22 autres (le sujet résolu lui-même).
   - *Ce qui est fait.* Ingestion : `ingestion/homonymes.py`, une passe après la consolidation et avant les précisions — un nom court dont
     deux voisins par `alias` qui le contiennent ne peuvent pas être la même personne (mots porteurs non inclus l'un dans l'autre, ou rangs
     différents : `henry iv`, `james tuchet`, `kim jong`, `ada` pour « ada oklahoma » et « ada ohio ») perd ces alias ; deux nœuds qui sont
     chacun l'article d'un titre différent du corpus aussi (`henry ford` / `henry ford ii`, `wrong turn` / `wrong turn 5: bloodlines`) ;
     l'alias passe à 0 et `court →precise→ long`, `long →generalise→ court` sont écrits quand le court est contenu dans le long. Sur
     2wiki-contextes : 4 094 alias retirés sur 33 472 (nœud partagé 3 971, deux articles 123), 4 036 paires precise/generalise ; par
     provenance : parenté 2 292, consolidation 907, lieux 287, lecteur appris 279, identité 248, sujet au titre 201, première phrase 102.
     Témoin : `CORTEX_SANS_HOMONYMES=1`. Le lien de la clé d'article devient `precise` / `generalise` (`CORTEX_SANS_CORRECTION=cle_precise`
     pour le témoin ; sans effet mesurable au banc). Banc : `titres_apparentes` ne rend rien quand le nom a son propre paragraphe, et parmi
     plusieurs titres les plus proches (score de mots partagés) ; la partie avant la virgule égale au nom compte (« Henry III, Holy Roman
     Emperor » pour « Henry III ») ; `cles_du_contexte` rend le titre nu seul quand il est dans le contexte (255 faits sur 256 du dev ont
     leur bonne valeur sur le titre nu) ; le résolveur n'ajoute plus une suite de lemmes d'un seul mot ni privée de l'article de tête ;
     `Chemins.gratuits` ignore un lien de compte 0 ; « i », « v », « x » sont des numéros dans `mots_de_contenu`.
   - *Mesuré* (base `2wiki-contextes.homonymes.rkyv`, banc corrigé ; entre parenthèses le banc corrigé seul sur la base canonique) : écrit
     juste 28 164 → 28 160 (28 182) ; écrit faux 764 → 749 (741) ; **juste et lu 25 307 → 26 294, 81,3 → 84,5 %** (26 194) ; ambigu 1 947 →
     1 290 ; non lu 893 → 559 ; plusieurs valeurs 9 527 → 8 253 ; questions strictement sachables 7 626 → 8 418 (`dev.sachable.json` pas
     réécrit). Par relation, juste et lu : director 91,3 → 95,9 %, publication date 88,8 → 97,1 %, father 74,6 → 77,8 %, mother 74,5 →
     79,6 %, spouse 71,7 → 74,5 %. 30 faits corrigés lus à la main : 30 lisent la valeur de la preuve. Chaîne continue sur
     `dev.sachable.json` (7 626 questions), tous sauts permis : 7 191 → 7 234 (sauts par alias seuls : 7 132 → 7 108, directs 7 031 → 7 026 ; les alias devenus
     precise). Compose : 7 792 → 7 780 (62,0 → 61,9 %) — les 12 perdues donnaient la même réponse, jugée juste avant par une chaîne
     d'alias à travers un nœud partagé (« thomas butler » pour « James Butler, 3rd Earl of Ormond » par `earl ormond`). Le nouveau faux
     de la passe (+8 au banc corrigé) : 7 sur 10 lus étaient justes avant par absorption (« william » pour « William the Silent »,
     « holy roman emperor » pour « Charles V »).
   - *Essayé et rejeté* : retirer aussi tout alias vers un nom d'un seul mot porteur (`CORTEX_HOMONYMES=…,ambigu`) — 9 491 alias retirés,
     écrit juste 28 182 → 25 977, faux 741 → 2 912 (les adjectifs de nationalité, « american » → « united states », en sont).
   - *Ouvert* : le marcheur (`Marcheur.alias`) suit les alias dans les deux sens sans écarter les liens d'homonymes ; sur la nouvelle base,
     les 4 094 alias retirés et les 2 639 liens de clé deviennent des sorties `precise` / `generalise` ordinaires (un pas, à apprendre) —
     à mesurer quand le marcheur reprend. `compose.meme_par_alias` mêle les deux sens et lit les alias de compte 0 vers l'avant.

## 8.9 — Le banc hors de 2Wiki : l'ingestion sur les paragraphes de MuSiQue (26 octobre 2026 au soir, état : **fait**, mesure seulement)

**La question.** Les lecteurs appris (le lecteur par phrase et le lecteur au paragraphe, §8.3) sont entraînés sur 2Wiki, et les règles
ont été écrites en lisant 2Wiki. Le banc de 2Wiki (§8.1.1) mesure donc l'ingestion sur les paragraphes qu'elle connaît. Ce banc pose la
même question sur des paragraphes qu'elle n'a jamais vus : ceux du dev de MuSiQue (un autre jeu de questions à plusieurs sauts, construit
sur Wikipédia ; ses sous-questions « SUJET >> relation » sont des triplets de Wikidata alignés sur un paragraphe par T-REx).

- **La chaîne mesurée** (commit 2898c02, rien de modifié dans l'ingestion) : la source `musique-dev` de `vers_takalaya.py` (21 100
  paragraphes distincts par (titre, texte), 17 629 titres ; un même titre revient avec plusieurs paragraphes, jusqu'à 42), l'index
  d'identité `poc/data/corpus/musique-dev.identite` (ses titres, avec le monde de Wikipédia, comme celui de 2wiki-tout), puis l'analyse
  (31 s), le lecteur par phrase (337 944 prédictions), le lecteur au paragraphe (38 974 faits, 33 s), l'ingestion (12 s) :
  `poc/data/takalaya/musique-dev.rkyv`, 93 Mo, 150 854 notions, 143 476 événements distincts.
- **Le banc** (`poc/mesures/banc_musique.py`, test `poc/tests/test_banc_musique.py`) : les 2 304 sous-questions à triplet du dev, « #k »
  remplacé par la réponse du pas k, comptées en faits distincts (1 315 : MuSiQue pose plusieurs questions sur la même chaîne). Une relation
  de la table du banc de 2Wiki (20 relations communes, mêmes noms de Wikidata) reçoit le verdict de `Banc` (écrit juste, juste et lu, écrit
  faux, non écrit) ; une autre relation (« located in the administrative territorial entity », « author »…) reçoit le critère générique :
  « relié non typé » si un lien ou un événement quelconque relie directement le sujet et l'objet. À part : sujet non résolu, objet non
  résolu, objet absent du paragraphe de support. Sorties : `poc/data/mesures/banc_musique.{json,txt,faits.jsonl,libres.jsonl}`.
- **Résultats, faits distincts.** Relations de 2Wiki (640) : écrit juste 59 %, juste et lu 51 %, écrit faux 5 %, non écrit 30 %, sujet
  non résolu 4 %, objet non résolu 2 %. Autres relations (675) : relié non typé 31 %, non relié 57 %, sujet non résolu 6 %, objet non
  résolu 5 %. Par relation : performer 83 % juste (151 faits), place of birth 68 % (97), country 73 % (85), spouse 36 % (45), place of
  death 31 % (26), creator 10 % (29), employer 19 % (21) ; located in the administrative territorial entity 13 % relié (143), author 75 %
  (53), cast member 79 % (33), member of sports team 38 % (42), headquarters location 31 % (29).
- **La comparaison avec 2Wiki**, relations communes, faits distincts dont l'objet est écrit dans le texte (2Wiki :
  `banc_extracteur.homonymes.faits.jsonl`) : écrit juste 89 % sur 2Wiki contre 59 % sur MuSiQue ; juste et lu 81 % contre 52 %. Le
  mélange des relations n'est pas le même : 2Wiki repondéré par les effectifs de MuSiQue donne 77 % et 66 %. **Hors de 2Wiki, à relation
  égale, l'ingestion perd environ 18 points d'écrit juste et 14 de juste et lu.** Les écarts les plus nets : spouse 93 → 36 %, father 92 →
  50 %, country of citizenship 90 → 44 % (juste et lu 74 → 8 % : les Soviétiques ont « russia » ET « ussr » ou « soviet union », la
  première domine), country 99 → 73 %. Tenus : performer 92 → 83 %, place of birth 64 → 69 %, director 99 → 100 % (9 faits).
- **L'audit lu** (`poc/mesures/audit_musique.py`, jugements `poc/mesures/audit_musique.jugements.tsv`, 60 faits, graine 26) :
  - 25 « non écrit » : **10 vrais manques (40 %)** ; les 15 autres sont des paragraphes qui citent les deux noms sans dire la relation
    (« Live from Austin, TX is Eric Johnson's first live album » pour un lieu de naissance ; une distribution de film pour un mariage) —
    l'alignement de T-REx, plus bruité que celui de 2Wiki. Les vrais manques : 6 sur 10 sont une œuvre « by X » (« the debut studio album by
    the American actor David Hasselhoff », « an oil painting by … Titian ») qu'aucune règle ne lit en performer ou creator, et que le
    lecteur par phrase écrit deux fois sous un autre rôle (`direct{agent: laura knight}` pour un tableau, `violante →pays→ titian`) ;
  - 10 « écrit faux » : 4 vraiment faux (3 écrits par le lecteur par phrase : « norair sisakian →nationalite→ president », « claudia
    cardinale →lieu_naissance→ gela sicily », le titre « Liza and David » pour épouse ; 1 par le lecteur au paragraphe : le librettiste pour
    compositeur), 5 où la base a une autre valeur vraie ou la bonne sous une autre graphie (« soviet union » pour USSR), 1 homonyme (deux
    albums « Crazy Love » sur un nœud : un seul titre au corpus, donc pas de clé à parenthèse) ;
  - 25 « non relié » (autres relations) : **22 vrais manques (88 %)**, dont 19 ont la même forme : la phrase est « S est un N + complément »
    et le complément reste sur le nom N au lieu de monter au sujet S (« Campbell is a city in Santa Clara County », « a municipality
    located in the province of Zaragoza, Aragon » → `locate{lieu: province}`, « She is a fellow of the ACM », « an American television
    sitcom that aired on NBC », l'apposition « the Scottish reformer, John Knox » → `write{agent: scottish reformer}`).
  - Corrigé par l'audit, relations de 2Wiki : rappel ≈ 375 / (375 + 0,40 × 194 + 0,6 × 34) ≈ 79 % (2Wiki : 91,9 %, §8.1) ; autres
    relations, au critère non typé : ≈ 206 / (206 + 0,88 × 387) ≈ 38 %.
- **La pollution, que le banc ne voit pas** (`poc/mesures/audit_musique.pollution.tsv`) : le banc ne juge que les faits du corrigé. 30
  événements `direct{…}` de la base tirés au sort : **2 justes (7 %)** — 29 sont écrits par le lecteur par phrase (« direct{agent: sean
  patrick flanery, patient: jane two} » pour un roman, un acteur et son rôle, un père et son fils) ; la base en a 9 074 pour 21 100
  paragraphes, surtout non cinématographiques. 30 `parent{…}` : 11 justes sur 29 jugés (38 %) ; écrits par le lecteur par phrase seul : 1
  juste sur 13 ; avec la règle de parenté `parente.regle` parmi les sources : 9 sur 11. **Le lecteur par phrase, hors de 2Wiki, écrit
  surtout du faux** : il a appris sur des paires d'entités de 2Wiki (films, biographies) et n'a pas vu de paires sans relation de ce type.
- **Les sous-questions libres** (1 505 distinctes, mesure faible : la réponse est une notion reliée directement à une entité nommée de la
  sous-question) : reliée 26 %, non reliée 31 %, aucune entité résolue 28 %, réponse non résolue 15 %.
- **Ce qu'il faudrait pour couvrir les relations hors des vingt** (proposé, non décidé) : (1) une règle générale de l'attribut — dans
  « S est un N <prép> Y », écrire S →<rôle de la préposition>→ Y (`dans` pour « in » vers un lieu, comme la chaîne à virgules le fait déjà),
  et ramener l'apposition à virgule au nom propre : c'est 19 des 22 vrais manques lus ; (2) une règle « œuvre by X » (album, painting,
  novel, opera by X → un rôle d'auteur que performer, creator, composer, author lisent selon le type de l'œuvre) : 6 des 10 vrais manques
  typés ; (3) des négatifs hors domaine pour le lecteur par phrase (paires d'entités de MuSiQue ou de Wikipédia sans relation), avant
  toute ingestion de Wikipédia : sans eux, la précision de `direct` mesurée ici est 7 % ; (4) pour les relations typées hors des vingt
  (headquarters location, member of sports team, record label, operator…), la supervision distante de §8.3.1 sur MuSiQue train (19 938
  questions) — en filtrant l'alignement de T-REx, dont 60 % des « non écrit » lus ne disent pas la relation. Mesure de fin de chacun : ce
  banc, relancé (`banc_musique.py`, 15 s) ; journal : `tableau.py --banc poc/data/mesures/banc_musique.famille2wiki.json`.

## 8.10 — Les valeurs fausses sur le bon sujet : les erreurs de lecture (26 octobre 2026 au soir, état : **fait** ; l'ordre des mesures ci-dessous)

**De quoi on parle.** Un fait de preuve est « pollué » quand la base a la bonne valeur ET une fausse au moins aussi comptée sur le même
nœud sujet (banc strict : « juste ambigu » / « juste non lu »), ou seulement une fausse (« écrit faux »). Exemple : Alix de Montmorency,
père : la base avait `bouchard v de montmorency` (juste) et `baldwin iv count of hainaut` (faux), un compte chacun ; la phrase dit « Her
parents were Bouchard V de Montmorency and Laurette, daughter of Baldwin IV, Count of Hainaut » — Baldwin IV est le père de la mère.
Le §8.8 point 5 traite le cas où la fausse est portée par un AUTRE sujet (homonymes absorbés par `alias`) ; ici, le même sujet.

**La provenance (mesurée).** Instrumentation de l'ingestion (diagnostic, base `2wiki-contextes.lecture-diag.rkyv` identique octet pour
octet à la canonique) : chaque opération utile au banc reçoit sa source (règle, lecteur par phrase, lecteur au paragraphe, extracteur, dates,
parenthèse). Sur la base canonique (commit a1526b4) : 2 495 faits pollués sur le même sujet (1 752 ambigus ou non lus, 743 écrits faux).
Source principale de la valeur fausse : lecteur par phrase 1 961 faits (toutes relations, y compris autre sujet), règle des lieux 540,
lecteur au paragraphe 490, dates 371, extracteur 86, parenthèse 78, parenté 67. Par relation et motif (classement automatique sur la phrase
source, contrôlé par lecture) :
- country of citizenship 477 : surtout des nationalités doubles réelles (« Canadian-American », « Hungarian-born American »,
  « Russian and Soviet ») — 2Wiki n'en garde qu'une, au hasard : sur les 64 faits du dev en « X-born Y », la preuve dit Y 40 fois, X 24 fois ;
  73 « lieu d'action » du lecteur par phrase (« moved to France », « ambassador to Poland ») ; **pas corrigé** (écrire les deux est vrai) ;
- father 447 : autre parenté accolée (« older brother Barry », « his third son, Aurangzeb ») ≈ 170, parent d'un autre — grand-parent,
  beau-parent (« Laurette, daughter of Baldwin IV », « by his wife Cordula, daughter of Albert III ») ≈ 100, la mère prise pour le père
  (« the son of Angela de' Rossi and her second husband Alessandro Vitelli ») ≈ 25, personnes quelconques du paragraphe (lecteur par phrase) ;
- director 262 : coréalisateurs réels 36, acteur / producteur / auteur pour réalisateur (« The film stars Sanjeev Kumar », « produced by
  Al Christie », « based on Ken Bruen's novel ») ≈ 85, réalisateur d'une autre version (« remade in 1991 by Martin Scorsese ») 15 ;
- spouse 237 : mariages multiples réels (Billy Joel, Jacques Rivette) ≈ 120 ; **pas corrigé** ;
- place of birth 221 : la ville et son englobant écrits comme deux lieux (« born in Xi'an, Shaanxi in the People's Republic of China »,
  « in Glen Cove, Long Island, New York ») ≈ 80, graphies de chaîne 23 ;
- place of death 141 : le lecteur au paragraphe écrit un lieu du paragraphe sans phrase de mort (George Gershwin → Paris, « An American in
  Paris » ; Gerald Ames → London, « born in Blackheath, London ») : 81.

**La régression place of death (45 → 79 faux, phrase → union).** 39 faits faux nouveaux (25 distincts) ; tous écrits par le lecteur au
paragraphe, aucun d'une phrase qui dise la mort. Après la correction : 27 ne sont plus écrits, 10 restent (Bigas Luna → Barcelona, le lieu de
naissance de la parenthèse non retrouvé ; Peter Godfrey → London).

**Ce qui est fait** (`poc/ingestion/regles/voisinage.py`, appelé par les deux lecteurs ; `regles/lieux.py` ; témoins par
`CORTEX_SANS_CORRECTION`, inscrits dans `vers_takalaya.CORRECTIONS` ; `tests/test_voisinage.py`, 7 tests) — empêcher l'écriture, pas filtrer
en aval :
1. `voisinage_parente` — un père ou une mère lu n'est pas écrit quand l'objet est le parent d'un autre (« X, daughter of O » avec X un nom
   propre autre que le sujet, nommé comme parent ou conjoint ; « grandson / sister / wife of O ») ou accolé à une autre parenté (« brother
   Barry », « His uncle was Bartolomeo Ruspoli ») ; le lecteur au paragraphe, qui n'a pas de positions, est jugé sur TOUTES les mentions de
   l'objet dans le paragraphe (une seule mention neutre suffit à garder le fait) ;
2. `voisinage_sexe` — quand le prénom ne dit pas le sexe : « A and her (second) husband B » → A mère ; « son of A and B » avec le sexe de B
   connu → A de l'autre sexe ; un titre ou « wife » / « husband » accolé ;
3. `voisinage_realisateur` — un réalisateur lu dont la première fonction à gauche est une autre (« starring », « produced by », « edited
   by », « remade by ») n'est pas écrit, sauf dans une grappe qui contient la réalisation (« written, directed and starring X », « directed
   by and starring X ») ou quand l'objet est sujet de « directed » ;
4. `voisinage_lieu` — un lieu de mort lu n'est écrit que si une phrase qui le nomme parle de mort (die, death, kill…) ou s'il touche la
   deuxième date de la parenthèse biographique (« (1226/30 in Santpoort – 3 June 1285 in Velsen) ») ; essayé aussi pour le lieu de
   naissance : 28 justes perdus, 0 faux retiré — pas appliqué ;
5. `lieu_englobant` — dans la règle des lieux, un lieu trouvé par un autre lieu (son coordonné, son apposition, l'objet de son « in » /
   « of », « the poorest part of Hamburg ») n'est plus une deuxième valeur du rôle : il devient l'englobant `dans` du premier
   (`xi'an shaanxi →dans→ republic china`) ; le banc et la couverture remontent `dans` sans coût. Essayé et retiré : la même chose dans les
   deux lecteurs appris (+3 juste et lu, +3 faux : la racine de la chaîne est parfois un nom de naissance fusionné).

**Mesuré** (base `2wiki-contextes.lecture.rkyv` contre un témoin construit dans le même état du code, les cinq corrections coupées ;
témoin = la base des homonymes du §8.8 point 5) : écrit juste 28 160 → 28 109 (−51, −0,16 point) ; **écrit faux 749 → 699** ; **juste et
lu 26 294 → 26 422 (84,49 → 84,90 %)** ; ambigu 1 290 → 1 165 ; non lu 559 → 505 ; compose 7 780 → 7 827 (61,9 → 62,2 %), réponses
fausses 909 → 850. Par relation, juste et lu : father 2 499 → 2 585, place of birth 970 → 1 011, director 7 278 → 7 289, mother 921 → 920,
place of death 367 → 358 (faux 75 → 48). Apport de chaque correction coupée seule (juste / faux / juste et lu) : parente +5 / −17 / +75 ;
englobant +5 / −5 / +45 ; réalisateur −20 / +2 / +11 ; sexe +1 / −1 / +9 ; lieu de mort −43 / −28 / −13. Les justes perdus par le lieu de
mort et le réalisateur sont des valeurs devinées que la phrase ne dit pas (« Gershwin moved to Hollywood » pour le lieu de mort ;
« edited by Edith Carlmar », « starring Matt Reaves », « produced by Al Christie » pour le réalisateur). 30 faits devenus « juste et lu »
lus à la main : 19 corrections de lecture (grand-parents et beaux-parents retirés : Heraclius II pour Solomon II d'Iméréthie, Richard
Henry Cox pour Charles Mills ; la mère prise pour le père : Izabela Czartoryska ; producteurs retirés : Charles H. Schneer pour 20 Million
Miles to Earth ; lieux sans mort : Arduin of Ivrea → Rome), 5 englobants (Gu Changwei → `republic china`, André Grétry → `belgium`,
Pharoahe Monch → `jamaica` sous Queens), 1 retrait d'une bonne graphie (Sibyllenort, l'autre nom de Szczodre), 5 sans valeur retirée (la
consolidation du père choisit autrement quand une valeur fausse disparaît).

**Ouvert** : la nationalité double (un fait de 2Wiki sur trois des « pollués » restants) — rien à corriger côté lecture, c'est une
question de verdict ; les personnes quelconques que le lecteur par phrase écrit père ou réalisateur (« Ravi Chopra … was an Indian film
producer » père d'Aditya Chopra) — sans motif dans la phrase, la voie est le réentraînement ; les mariages multiples réels (spouse).

## 8.11 — Les faits « non écrit » : ce que les paragraphes disent, et ce que l'ingestion en perd (26 octobre 2026 au soir)

**De quoi on parle.** Le banc (`banc_extracteur.py`) range un fait de preuve en « non écrit » quand une phrase du contexte contient les
deux noms et que la base n'a rien du rôle attendu pour le sujet. Sur la base `2wiki-contextes.homonymes.rkyv` (commit 0dee32a) : 1 913
faits (1 566 distincts). Un fait est **connaissable** si sa phrase, avec son paragraphe (un pronom qui renvoie au sujet compte), dit la
relation telle que le jeu la pose : « He was executed by firing squad in Pest » dit le lieu de mort de Lajos Batthyány ; « Nemtsov
criticized … the Sochi Olympics » ne dit pas que Boris Nemtsov est né à Sotchi.

**Le constat (lecture, état : mesuré).** 520 faits distincts lus (703 occurrences) : 281 tirés au hasard par relation parmi ceux que les
audits 1 et 2 n'avaient pas lus, plus les 239 jugements de ces audits dont le fait est encore « non écrit » ; jugements dans
`poc/mesures/audit_non_ecrit.jugements.tsv`. Extrapolé par relation, pondéré par les occurrences (intervalle bootstrap à 95 %) : **646
faits dits clairement [570 – 721], 882 avec les « partiel » [812 – 959]** — soit 34 % à 46 % des 1 913 ; le reste, 1 030 à 1 270, est
cité sans être dit, et doit rester non écrit. Par relation (dits / avec partiels) : lieu de mort 18 / 23 % (84 / 109 faits), lieu de
naissance 9 / 18 % (42 / 80), employeur 73 / 93 % (95 / 121), mère 84 / 94 % (81 / 91), lieu d'inhumation 13 / 16 %, nationalité 20 /
73 %, père 50 %, études 59 / 72 %, compositeur 13 / 44 %, cause de mort 63 / 100 %, distinction 80 / 90 %, réalisateur 75 / 83 %.
Par sous-cause du banc : « aucun lien direct » 35 / 47 % dits, « reliés par un autre rôle » 26 / 43 % seulement (la plupart sont des
nationalités lues comme lieu de naissance, des rôles de lecteur faux), « le sujet n'est pas une notion » 88 %, « la date n'est pas dans
la base » 83 %.

**Les causes chiffrées (état : mesuré).** `tracer_fait.tracer` sur les 260 faits lus « oui » ou « partiel » (336 occurrences) : **règle
102** (les deux noms sont dans la même phrase de l'arbre, aucune règle ne les relie — « professor at the University of Virginia »,
« daughter of Philip II by Audata », « dying of pneumonia »), **fusion 59** (un nom coupé ou absorbé : « Mimar Sinan University » et « Fine
Arts » séparés au « of », « Academy Award » et « Best Documentary Short Subject », et le sujet nommé autrement que l'article — « Infante
D. Pedro, Duke of Coimbra » pour l'article « Peter, Duke of Coimbra »), **rôle 54** (une opération relie les deux, sous un autre rôle :
`execute`, `slay`, `assassinate` au lieu de `die` ; et surtout des lecteurs appris — `direct{agent: sam white, patient: encino}`,
`conjoint` pour une mère, `parent{pere: mike ashley}` pour une société), **coréférence 32** (« Rivera, along with six others, died … » non
ramené à « Jenni Rivera »), spaCy 8, écriture 3, résolution 2. Contrôle de la part « nom » : sur 159 faits « non écrit » dont le sujet est
nommé dans la question autrement que le titre de son article, 84 sont écrits justes sous ce titre — seul le nom manque (banc rejoué avec
le titre pour sujet, base intermédiaire).

**Ce qui est fait (état : décidé et fait, 26 octobre 2026 au soir ; un témoin `CORTEX_SANS_CORRECTION=<nom>` par correction).**
1. `lieux._mort_donnee_ou_accidentelle` (`mort_donnee`) : le lieu d'une mort que `die` ne porte pas — un verbe de mort donnée AU PASSIF
   (`execute`, `kill`, `slay`, `assassinate`, `murder`, `behead`, `hang`… ; « put to death »), y compris sous son complément d'agent
   (« executed by firing squad in Pest ») ; l'événement de la mort (« died in a plane crash near Monterrey », « died from a heart attack in
   San Diego ») ; « where » (« moved to Florence, where he died » : un lieu connu ou le complément d'un verbe de déplacement, jamais une
   personne) ; « was found dead at … ». Garde-fous : un film (`parente._titre_est_une_oeuvre`) ne reçoit pas la mort d'un personnage ; un
   titre, une langue ou un nom annoncé par « courtesy name » n'est pas un lieu (`_nom_qui_n_est_pas_un_lieu`).
2. `parente._parents_par_qui` (`mere_par`) : l'autre parent que la phrase ne coordonne pas — « daughter of Philip II by Audata », « by his
   second marriage to Mariam Tsitsishvili » (avec possesseur : « Electress … by marriage to Rupert I » est son mariage à elle), « and his
   queen / mistress / khatun, Y », « and a wealthy heiress, Sibyl de Neufmarché » ; jamais sur « one of the children of » (l'enfant n'est pas
   nommé) ni sur un nom fusionné avec « wife » ou « daughter ».
3. `regles/carriere.py` (`carriere`) : `work{agent: P, lieu: O}` (« professor / fellow / correspondent / faculty member at / for / of O »,
   « taught at O ») ; `study{agent: P, lieu: O}` (« a B.A. from O », « a graduate of O », « his alma mater, O », « After graduating from O »
   sans sujet propre) ; `receive{agent: P, patient: D}` (« the recipient of D », « was awarded D », « was inducted into D »). Garde-fous :
   pas un pays, pas une personne (« clerk for Circuit Judge Henry Friendly »), pas une discipline (« Chair of the Department of Sociology »),
   pas un nom coupé (« Institut d'études politiques de Paris » lu « paris », « Rain or Shine »), pas un mot générique seul (« news », « high
   school », « prize »), « fellow » seulement d'un établissement d'enseignement (« Fellow of the Royal Society of Medicine » est une
   distinction).
4. `regles/deces.py` (`cause_deces`) : `die{agent: P, cause: C}` — « dying of pneumonia » (sujet par remontée), « died after a short
   illness », « died after suffering a stroke », « due to complications from a stroke », « his death by euthanasia », « executed by firing
   squad ». Une cause seulement après le verbe, jamais « complication » ou « consequences » seuls.
5. `ingestion/autres_noms.py` (`autres_noms`) : les autres noms de l'article, lus dans les mots bruts (avant fusion) de sa première phrase,
   écrits en `alias` de la clé — le sujet qui ouvre la phrase et ses désignations (« infante d. pedro duke of coimbra »), « born X », « known
   as X » (chaque coordonné à part), un nom après un nom de langue (« Croatian: Jelena Zrinska »), et pour une œuvre son titre dans une autre
   langue (« El Cantar de mi ciudad », « Pasaporte a Río »). Pas « styled X » ni un titre de pairie seul (« Earl Gower » a été porté par le
   père et le fils : en faire l'alias du fils rendait juste, au banc, un père faux).
6. `dates.annees_anciennes_apres_le_sujet` (`annees_designation`) : la désignation « of X » du sujet est sautée (« Oda of Metz (ca. 910 – …) »),
   un nombre devant une date complète est une année (« Ma Xisheng (899 – August 15, 932) »), « after 823 » ; `dates.annees_anciennes_de_la_mort`
   (`annees_mort`) : « (died 834) », « (d. c. 998) », « killed in 802 » ; « (r. 405–420) » n'est jamais une mort. La parenthèse ne prend plus
   pour lieu un titre ou un nom annoncé (« formally Crown Prince Yin »).
7. Tests : `test_carriere.py`, `test_deces.py`, `test_autres_noms.py`, et un test par forme dans `test_lieux.py`, `test_parente.py`,
   `test_dates.py` (238 verts).

**Mesuré** (base `2wiki-contextes.non-ecrit.rkyv` ; témoin reconstruit du même arbre sans ces changements, identique octet pour octet à
`2wiki-contextes.homonymes.rkyv`) : **non écrit 1 913 → 1 754** ; **écrit juste 28 160 → 28 380** (90,5 → 91,2 %) ; **écrit faux 749 →
732** ; absent des paragraphes 298 → 254 ; **juste et lu 26 294 → 26 496** (84,5 → 85,1 %) ; compose 7 780 → 7 805 (61,9 → 62,1 %). Par
relation, écrit juste : employeur 15 → 59, études 146 → 169, cause de mort 33 → 48, lieu de mort 429 → 460, mère 985 → 1 006, père 2 866
→ 2 896, réalisateur 7 504 → 7 520, distinction 79 → 85, date de mort 2 514 → 2 524. **Avec le voisinage du §8.10** (rebasé sur le commit 997e606), contre un témoin au même code où ces sept corrections sont retirées
(`CORTEX_SANS_CORRECTION=mort_donnee,mere_par,carriere,cause_deces,autres_noms,annees_designation,annees_mort`, qui redonne exactement le
banc de 997e606) : non écrit 2 019 → 1 854, écrit juste 28 109 → 28 331, écrit faux 699 → 687, absent 293 → 248, **juste et lu 26 422 →
26 626 (84,9 → 85,6 %)**, compose 7 828 → 7 854 (62,2 → 62,5 %) ; 249 tests verts. Ce que chaque correction apporte (base complète moins elle, `CORTEX_SANS_CORRECTION=<nom>`, en écrit juste / juste et lu / écrit faux) :
`autres_noms` +86 / +70 / −7 (et « absent des paragraphes » 290 → 254 : le nom de la question atteint enfin l'article) ; `carriere` +72 /
+73 / −2 ; `mort_donnee` +29 / +25 / −8 ; `cause_deces` +15 / +15 / +1 ; `mere_par` +10 / +11 / 0 ; `annees_designation` et `annees_mort`
+8 / +8 / −1. Les 260 faits connaissables lus : 57 écrits justes (81 occurrences). Revers : 9 faits « juste et lu » deviennent « juste ambigu » (une seconde valeur vraie — « Andover Theological Seminary »
pour Nathan Lord — ou un alias qui rapproche deux homonymes : « abu kalijar marzuban ») ; 2 « non écrit » deviennent « écrit faux »
(la valeur écrite est celle de la phrase, la preuve en dit une autre : « illness » pour « edema », West Point pour « Army »).

**Précision lue.** 60 faits devenus « écrit juste », tirés au hasard : 57 lisent la valeur de la phrase ; les 3 autres — « paris » pour
l'Institut d'études politiques, un père « Earl Gower » atteint par un titre de courtoisie, un grand-père écrit en parent (fait antérieur,
rendu atteignable par un alias) — : les deux premiers sont corrigés (garde-fous des points 3 et 5). Sur les opérations nouvelles de tout
le corpus (quatre lectures de 50 à 87 opérations tirées sur 1 500 à 2 000 documents, chaque erreur de forme corrigée avant la suivante ; la
dernière, 60 opérations alias compris) : 52 justes et bien écrites, 7 justes mais sous un nom coupé par la fusion (« new york new haven »
pour le « New York, New Haven and Hartford Railroad », « inns » pour « Inns of Court », « a.k.a the legend of bigfoot » — ce dernier écarté
depuis), 1 fausse (« died … from the Manchu Plain Yellow Banner Fuca clan » lu comme une cause — « from » n'accepte plus qu'une maladie).
La cible de 95 % est tenue sur les faits du banc (57 / 60), pas encore sur les noms écrits (52 / 60) ; les erreurs restantes connues
viennent d'un pronom mal ramené en amont (« he » de Dafydd ramené à « Emma of Anjou » : `lieu_mort england`) ou d'une ville prise pour
employeur (« secretary at Turin »).

**Ouvert.** (a) La coréférence (32 des 260 lus) ; (b) la fusion des noms à « of » — établissements, distinctions (« Mimar Sinan
University » / « Fine Arts ») — dans `entites.fusionner_noms_propres` ; (c) les parenthèses dont la ponctuation est perdue par le cache
d'analyse (« (Moscow – , Bugulma) », « (b. Kraków, … – d. Poznań, …) ») : il faudrait le texte brut ; (d) les rôles faux des lecteurs appris
(l'autre chantier) ; (e) les 1 030 à 1 270 « non écrit » que la phrase ne dit pas : le banc devrait les classer à part (« cité sans être
dit ») pour que la cible « 100 % des faits dits » se lise.

## 8.12 — Le jeu V2 Wikipédia × Wikidata : le corrigé d'ingestion fabriqué par alignement (décidé par l'utilisateur le 26 octobre 2026 au soir ; état : **fait** — préparé et mesuré, aucun lecteur entraîné, l'ingestion n'est pas modifiée)

**La décision.** Les lecteurs appris (§8.3) n'ont vu que 2Wiki ; hors de 2Wiki ils écrivent surtout du faux (§8.9 : 2 événements `direct`
justes sur 30 dans la base de MuSiQue). Leur jeu d'entraînement V2 est un corrigé d'ingestion fabriqué sur TOUT Wikipédia anglais à partir
de TOUT Wikidata, par alignement à distance (la méthode de T-REx, 2Wiki, MuSiQue) : pour chaque article (sujet S, son élément Wikidata Q),
chaque fait Wikidata (Q, relation r, objet O) est cherché dans le texte de l'article ; trouvé, il entre au corrigé avec sa phrase et son
paragraphe ; pas trouvé, le texte ne le dit pas et il reste dehors. Exemple réel (partage train) : « Adolph Frederik Munthe (12 July 1817 –
7 September 1884) was a Norwegian military officer and government official. » ; Wikidata : date of birth 1817-07-12, date of death
1884-09-07, country of citizenship Norway (gentilé « Norwegian »), occupation military officer → quatre faits alignés, chacun avec sa
position dans la phrase ; la phrase suivante, « He was the Norwegian Minister of the Army … », n'aligne pas Norway une deuxième fois :
« Norwegian » y est dans le nom propre plus long « Norwegian Minister ».

### 8.12.1 — Les données (étapes 1 et 2)

- **Le dump** : `wikidata-20261023-truthy-BETA.nt.bz2` (le « latest-truthy » du 24 octobre 2026, `dateModified` 2026-10-23T09:01:41Z),
  43 585 365 041 octets, SHA-1 publié par Wikimedia vérifié (159a2ed3…), licence **CC0 1.0** (écrite dans l'en-tête même du dump :
  `cc:license <…/publicdomain/zero/1.0/>`). « Truthy » = les seules déclarations de meilleur rang, en N-Triples (`wdt:P19`), sans
  qualificatifs ni références. Téléchargé en 43 min (8 connexions, miroir accum.se + serveur de Wikimedia, ~17 Mo/s ; une connexion seule
  au serveur de Wikimedia donnait 3,8 Mo/s), `poc/jeux/telecharger.py wikidata` (source « http-fichiers » du catalogue, par morceaux de
  128 Mio avec reprise), `poc/data/jeux/wikidata/` avec son `MANIFEST.json`.
- **Ce que le dump n'a pas** (vérifié en lisant son début en flux) : les liens élément → article (sitelinks) et la précision des dates (une
  année seule y est écrite « 1971-01-01 »), et l'unité des quantités. Les liens viennent des tables de Wikipédia anglais du 1er octobre
  2026 : `page` (2,4 Go : titre ↔ numéro de page), `page_props` (484 Mo : numéro → élément, propriété `wikibase_item`) et `redirect`
  (188 Mo). Les types des 14 016 propriétés et leurs libellés anglais : une requête SPARQL (`extrait/proprietes.tsv`) — 10 683 sont des
  identifiants externes (VIAF, GND…), jamais écrits dans une phrase, écartés avec les URL, fichiers, coordonnées ; les propriétés de service
  (catégories, modèles, portails, « described by source ») aussi : 2 863 propriétés gardées.
- **Nos titres reliés** (`poc/jeux/wikidata_extraire.py titres`, 21 min) : **6 362 632 des 6 407 814 titres du corpus (99,3 %)** —
  6 132 940 directement, 229 692 par une redirection (l'article a été renommé depuis l'instantané du 1er novembre 2023), 44 932 sans page
  aujourd'hui (supprimées), 250 pages sans élément. 7 243 673 articles anglais ont un élément.
- **Le dump lu en flux** (`wikidata_extraire.py dump`, jamais décompressé sur disque) : 1 072 Go décompressés en 27 min 30 s (645 Mo/s) —
  `indexed_bzip2` (24 fils) verse le flux dans 48 cases de mémoire partagée, 40 ouvriers lisent chacun un morceau de 64 Mio (la première
  version passait les morceaux par les tuyaux du bassin et plafonnait à 150 Mo/s). Sur 1 744 017 434 déclarations, **74 560 619 gardées**
  (sujet à article anglais, propriété d'un type qu'une phrase peut écrire : élément, date, quantité, chaîne, texte), 113 907 695 libellés
  et 15 848 034 alias anglais (`@en`, et `@mul`, le libellé « toutes langues » des noms de personnes depuis 2024).
- **La base** `poc/data/jeux/wikidata/wikidata_enwiki.sqlite` (5,1 Go, 8 min, `wikidata_extraire.py base`) : 70 573 275 faits (sans les
  propriétés de service), 17 289 417 écritures (libellé L, alias A, titre T, gentilé D par P1549 : « Polish » pour la Pologne) des
  10 274 273 éléments utiles (sujets ou objets), et `titre_unique` : 6 665 035 titres d'article qui ne sont le nom d'aucun autre élément à
  article et pas une page d'homonymie — le seul cas où un nom écrit hors des faits du sujet désigne une entité sans ambiguïté.

### 8.12.2 — L'alignement (étape 3, `poc/jeux/wikidata_aligner.py`)

Par article, en 512 parts sur 40 processus (8 min) :
- **paragraphes et phrases** : le corpus exporté a remplacé chaque saut de ligne par une espace ; deux espaces ou plus séparent deux
  morceaux ; un morceau sans ponctuation de fin est recollé au suivant s'il continue la phrase (« William Grut (17 September 1914  – 20
  November 2012) was… »), sinon écarté (titre de section, liste, ligne des catégories « 1984 births Living people People from Yeongju » :
  sur l'essai de 60 articles, les catégories alignaient « instance of: human » sur « people ») ;
- **le sujet** : titre, libellé, alias, le nom de famille seul dans l'article d'une personne, « he » / « she » selon le sexe Wikidata (P21) ;
- **l'objet** : un élément par son libellé, ses alias, son titre, son gentilé — pas une occurrence comprise dans un nom propre plus long
  (« Warsaw » dans « University of Warsaw ») ; une date par les dates écrites (une année seule seulement si la phrase l'annonce : « born »,
  parenthèse, « is a 1986 film ») ; une quantité de 100 ou plus (ou à décimales) par son nombre ; la première occurrence de l'article ;
- **non cherchés** : le sexe, le prénom, le nom de famille, « instance of: human » (P21, P735, P734, P31 = Q5) ;
- **entre tiers** : deux entités résolues d'une même phrase (objet d'un fait du sujet, ou titre unique) et un fait Wikidata entre elles ;
- **les négatifs** (« aucune relation », demandés en cours de route) : deux entités résolues d'une même phrase sans aucun fait Wikidata
  entre elles, dans aucun sens ; pour une paire qui a un fait, les autres relations sont négatives par construction (le format liste les
  relations de la paire).

**Résultats** (`poc/data/jeux/wikidata-aligne/stats.json`) : 55 806 698 faits Wikidata des articles reliés cherchés, **21 783 605 alignés
sur le sujet (39,0 %)**, 7 132 605 entre tiers, 20 885 801 négatifs ; 5 429 593 articles ont au moins un fait ; 9 895 662 paragraphes alignés.
Par relation (alignés / cherchés) : occupation 1 771 926 / 3 164 494 (56 %), instance of 1 557 736 (33 %), country 1 470 190 (69 %), date
of birth 1 409 396 (82 %), country of citizenship 1 214 067 (72 %), located in the administrative territorial entity 981 131 (66 %), place
of birth 783 411 (59 %), date of death 705 259 (85 %), educated at 630 893 (65 %), sport 485 495 (47 %), member of sports team 471 126
(41 %), publication date 392 276 (75 %), place of death 321 211 (64 %), cast member 319 956 (33 %), performer 204 359 (88 %), employer
200 146 (68 %), director 136 038 (80 %) ; 1 952 relations ont au moins un fait aligné.

**Les deux motifs du banc MuSiQue** (§8.9), comptés sur tous les faits alignés : « S est un N <préposition> Y » (« Campbell is a city in
Santa Clara County ») **1 598 077** — located in the administrative territorial entity 467 029, country 192 703, contains the administrative
territorial entity 167 653, country of citizenship 45 018, headquarters location 28 771 ; « <œuvre> by X » (« an oil painting by Titian »,
« a 1933 film directed by ») **293 220** — director 72 886, performer 25 498, author 24 839, country of origin 23 867, screenwriter 19 055.

### 8.12.3 — Le bruit mesuré, les filtres (étape 4, `poc/mesures/audit_wikidata.py`)

- **Première vague** (`poc/mesures/audit_wikidata.vague1.jugements.tsv`) : 300 faits tirés (8 par relation pour les 30 plus fréquentes, 60
  relations rares) et 100 négatifs, lus un par un : « la phrase dit-elle la relation ? ». **Bruit 21 %** (63 non, 28 douteux, 209 oui) :
  fait du sujet nommé dans la phrase 10 %, repris par un pronom 27 %, absent 29 % ; **entre tiers 35 %** (« an American thrash metal band »
  n'est pas l'origine du thrash metal) ; au-dessus de 20 % : place of death 6 sur 8 (« was born in Belgrade »), languages spoken 6 sur 8
  (« a Russian former ice hockey player » est une nationalité), country of origin 4, shares border with 4, sport 3, subclass of 3.
  **Négatifs : 17 faux sur 100** — 16 sur 28 quand un côté est le sujet (« He worked for … Fox Film » : Wikidata n'a pas l'employeur),
  1 sur 72 entre tiers.
- **Les filtres** (`wikidata_aligner.garder`, `garder_negatif`) : le sujet nommé ou repris dans la phrase ; des mots par relation (lieu
  de naissance : born / birth / native ; lieu de mort : died / death / killed / buried ; langue : language / spoke / wrote / translated ;
  études, sport, parenté, mariage, inhumation, cause de mort, « has part » ; employeur : un mot de métier ; métier : « is a / was a / became /
  as » juste avant ; équipe : pas « against », « manager » juste avant ; pays d'origine : pas un gentilé suivi de singer / band / director) ;
  entre tiers, seulement l'appartenance d'un lieu dite par une chaîne (« Chennai, Tamil Nadu, India ») ; les négatifs du sujet écartés.
- **Deuxième vague, version filtrée** (`audit_wikidata.vague2.jugements.tsv`) : 150 faits gardés et 50 négatifs gardés, tirés ailleurs.
  **Bruit 6,7 %** (10 non, 18 douteux, 122 oui ; relations fréquentes 5 %, rares 13 %) ; **négatifs faux 6 %** (3 sur 50 : « Zepho was an
  angel », « Her Imperial Highness », « organised by the AVC » ; 4 douteux). Les filtres employeur et pays d'origine ont été ajoutés
  d'après cette vague (« earned her Ph.D. at Stanford » pour un employeur) : sur l'échantillon même, 4,8 %.
- **Les deux versions sont gardées** : chaque fait et chaque négatif porte `garde_par_filtre`. Version filtrée : 17 405 037 faits du sujet,
  1 650 496 entre tiers, 15 371 580 négatifs.

### 8.12.4 — Les partages (étape 5)

Par article, hachage blake2b du titre : 1 sur 100 en dev, 1 sur 100 en test, le reste en train. **`eval-externes`** : tout article dont le
titre est un paragraphe de contexte du dev de 2Wiki (54 957 titres), du dev de MuSiQue (17 629), de la validation de HotpotQA (66 581), ou un
sujet de PopQA (12 244) — 147 240 titres, dont 20 341 absents de notre corpus sous ce nom (renommés : 18 179 retrouvés par l'API de
Wikipédia), soit 144 121 éléments ; un article du corpus dont l'élément est exclu y va aussi, sous un autre titre. Comptes (articles / faits,
dont gardés / négatifs, dont gardés / paragraphes) :

| partage | articles | faits | gardés | négatifs | gardés | paragraphes |
|---|---|---|---|---|---|---|
| train | 5 193 970 | 27 221 116 | 18 020 396 | 19 437 839 | 14 250 712 | 9 355 906 |
| dev | 52 995 | 276 086 | 182 563 | 196 908 | 144 370 | 95 235 |
| test | 52 636 | 275 660 | 182 874 | 196 376 | 144 005 | 94 645 |
| eval-externes | 129 992 | 1 143 348 | 669 700 | 1 054 678 | 832 493 | 349 876 |

Sorties (`poc/data/jeux/wikidata-aligne/<partage>/`, 6,1 Go) : `faits-partNNNN.jsonl.gz` (un fait par ligne : titre, qid du sujet, rang du
paragraphe et de la phrase, la phrase, relation et Pid, objet {qid, libellé} ou {valeur}, la forme écrite, sa position, sorte sujet / tiers,
sujet dans la phrase, motifs, `garde_par_filtre`), `negatifs-partNNNN.jsonl.gz`, `paragraphes-partNNNN.jsonl.gz` (le format de
`supervision_paragraphe.py`, entité 0 = le titre, plus `negatifs` : triplets [h, t, gardé] explicites — les paires non listées ne sont PAS
des négatifs — et, dans chaque fait, le Pid et le drapeau du filtre après les sept champs habituels).

### 8.12.5 — L'avant-goût (étape 6)

20 000 articles du partage test tirés par un hachage stable de leur titre (`poc/jeux/wikidata_source_test.py`), en source `wikidata-test`
de l'ingestion (`vers_takalaya.py`, une entrée sans export : le corpus est écrit d'avance), 61 Mo de texte, 105 055 faits alignés. La
chaîne commitée au moment de la mesure (commit ebde885 de main pour les lecteurs et l'ingestion) : index d'identité
`poc/data/corpus/wikidata-test.identite` (ses titres, avec le monde de Wikipédia), analyse spaCy (96 s), lecteur par phrase (1 934 854
candidats, 6 min), lecteur au paragraphe (`--lot 4` : par 64 articles entiers la carte manque de mémoire ; 12 401 documents lus, 107 594
faits, 7 min 40 s), ingestion (193 s) : `poc/data/takalaya/wikidata-test.rkyv`, 469 Mo, 855 153 événements distincts, 564 977 notions. Le
banc (`poc/mesures/banc_wikidata.py`, le verdict du banc de MuSiQue sur chaque fait aligné gardé par le filtre, contexte = son paragraphe ;
`poc/data/mesures/wikidata-test.banc.{json,txt,faits.jsonl}`) : **63 830 faits du sujet jugés**.

- **Relations de 2Wiki** (33 117 faits, 27 relations de la table) : **écrit juste 80,4 %, juste et lu 66,9 %**, écrit faux 7,9 %, non écrit
  4,5 %, absent du paragraphe 5,7 % (l'objet a été aligné par un alias ou un gentilé que le banc ne tolère pas : « footballer » pour
  « association football player »), objet non résolu 1,3 %. Par relation (écrit juste / juste et lu) : date of birth 99,0 / 98,5 % (5 117),
  date of death 99,2 / 97,9 %, country 94 / 82 %, country of citizenship 94 / 80 %, publication date 95 / 89 %, director 94 / 89 %, country of
  origin 94 / 82 %, spouse 90 / 62 %, place of burial 87 / 76 %, father 86 / 72 %, place of birth 83 / 71 % (2 016), place of death 80 / 71 %,
  inception 71 / 71 % (non écrit 29 %), performer 71 / 52 %, composer 71 / 54 %, child 65 / 39 %, sibling 66 / 51 %, mother 65 / 53 %, educated
  at 64 / 34 % (faux 18 %), employer 50 / 49 % (non écrit 35 %), cause of death 48 / 40 %, occupation 47 / 16 % (5 912 faits ; « faux » 30 % :
  la base a un AUTRE métier vrai — une personne en a plusieurs, le verdict strict ne le sait pas), award received 41 / 34 %, creator 21 %
  (non écrit 70 %), producer 20 % (non écrit 67 %).
- **Autres relations** (30 713 faits) : **relié non typé 36,7 %**, non relié 39,3 %, objet non résolu 12,2 %, absent du paragraphe 11,7 %.
  Par relation (relié non typé) : taxon rank 88 %, country for sport 96 %, point in time 66 %, cast member 65 %, parent taxon 62 %, instance of
  42 %, located in the administrative territorial entity 21 % (non relié 66 %), sport 12 % (non relié 82 %), member of sports team 31 %.
- Comparaison : sur MuSiQue (§8.9) les relations de 2Wiki faisaient 59 % écrit juste et 51 % juste et lu, les autres 31 % reliées ; ici
  80 / 67 % et 37 %. Le mélange n'est pas le même : ici les dates de naissance et de mort, le pays et la nationalité — la première phrase — font la moitié des faits de la table (16 512 sur 33 117).

### 8.12.6 — Ce qui reste pour entraîner le lecteur V2 (ouvert)

- **Le lecteur V2 n'est pas entraîné** (hors du périmètre de ce chantier). Pour l'entraîner : (1) choisir les relations qu'il apprend —
  le lecteur actuel connaît 26 relations (`ingestion/lecteur.RELATIONS`), le jeu en a 1 952 alignées ; une relation hors de la table n'a
  pas de rôle takalaya (décision à prendre : les 26 + « autre », ou les N plus fréquentes avec un rôle chacune) ; (2) adapter
  `ingestion/entrainer_lecteur_paragraphe.py` au format V2 : les négatifs sont EXPLICITES (`negatifs`, triplets [h, t, gardé]) — l'ancien
  format prenait toute paire non listée pour « aucune », ce qui serait faux ici (une paire d'entités non résolues n'est pas un négatif) ;
  les entités ont un `qid` (None pour un nom propre non résolu) ; les pronoms ne sont posés que pour une personne de sexe connu, sans les
  descriptions (« the film ») de la V1 ; (3) le volume : 18 millions de faits gardés en train, dominés par occupation, instance of, country,
  date of birth — un tirage équilibré par relation est à décider ; (4) la longueur : un paragraphe d'article est plus long qu'un paragraphe
  de 2Wiki (la passe au paragraphe a manqué de mémoire par 64 articles) ; (5) valider sur `dev` (182 563 faits gardés), mesurer sur
  `test` et sur `eval-externes` (2Wiki dev, MuSiQue dev, HotpotQA validation, PopQA, jamais vus).
- **Pas mesuré** : le rappel de l'alignement (un fait dit par le texte mais écrit sous une forme qu'aucun libellé ni alias ne donne : « the
  Big Apple ») — il faudrait lire des phrases de faits non alignés ; le bruit des relations rares après filtre (13 % sur 30 lus) repose sur
  peu de lectures ; les « douteux » (12 % de la deuxième vague) sont surtout des nationalités prises pour l'origine, l'équipe nationale ou la
  langue.
- **Place** : 53 Go libres après tout (le dump bz2 43,6 Go et les tables enwiki 3,1 Go gardés pour refaire la base ; `extrait/dump/` 3,5 Go,
  la base SQLite 5,1 Go, le jeu aligné 6,1 Go).

## 8.13 — Deux défauts de mesure des bancs : le nom de l'objet et l'autre valeur vraie (26 octobre 2026 au soir ; état : **fait**, mesure seulement)

Décision de l'utilisateur : corriger deux défauts de MESURE, sans rendre les bancs plus indulgents — un banc ne doit jamais compter juste un
fait que la base ne permet pas de lire. Aucune base n'est reconstruite, l'ingestion n'est pas touchée. Code : `poc/mesures/valeurs_vraies.py`
(nouveau : lecture de `wikidata_enwiki.sqlite`), `banc_extracteur.py`, `banc_musique.py`, `banc_wikidata.py` ; tests
`poc/tests/test_valeurs_vraies.py` ; audit `poc/mesures/audit_valeurs_vraies.jugements.tsv`.

### 8.13.1 — Défaut A : l'objet cherché sous son seul libellé Wikidata (décidé, fait)

Le cas : Betinho (footballer, born 1993) a pour métier Q937857, libellé « association football player ». Son article dit « a Portuguese
footballer » ; l'alignement (§8.12.2) a trouvé l'objet sous la forme « footballer » ; la base écrit `betinho →identite→ portuguese
footballer`. Le banc cherchait « association football player » dans le paragraphe, ne le trouvait pas → « absent du paragraphe ». De même
Naheed Shabbir, actor (le texte : « Pakistani television actress »), Trenor W. Park, businessperson (« businessman »).

La correction : le banc du jeu V2 cherche l'objet sous trois familles de noms. (1) Le libellé, la **forme trouvée** par l'alignement et le
titre de l'article de l'objet : même tolérance que le libellé avant (`objet_apparente` : « portuguese footballer » contient « footballer »).
(2) Les **alias** et le gentilé Wikidata : seulement si la valeur de la base est exactement l'alias ET qu'une phrase du contexte l'écrit
(« player » est un alias de Q937857 ; sans cette règle toute valeur « player » serait juste), et jamais un alias qui est le titre d'un autre
article (sauf page d'homonymie). (3) « Absent du paragraphe » seulement si ni le libellé, ni la forme trouvée, ni le titre n'y sont écrits.

### 8.13.2 — Défaut B : l'autre valeur vraie comptée fausse (décidé, fait)

Le cas : William Trager (Q2580792) a étudié à Rutgers ET à Harvard. La base a `study{agent: william trager, lieu: rutgers university}` ; le
fait demandé est Harvard → « écrit faux », alors que la valeur écrite est vraie. Bohdan Smoleń (« comedian, singer and actor ») : la base a
comedian, le fait demande actor.

La correction ne change AUCUN verdict existant ; elle ajoute, à côté :
- pour un « écrit faux », `faux_valeurs_vraies` : **« autre valeur vraie seulement »** si TOUTES les valeurs fausses de la base pour ce rôle
  sont d'autres valeurs Wikidata du sujet pour la même propriété (P69 pour educated at) ; **« vraiment faux »** dès qu'une seule ne l'est pas
  (Smoleń : `identite→ comedian` est vrai, `identite→ member` ne l'est pas → vraiment faux) ;
- pour un « écrit juste », `strict_valeurs_vraies` : **« juste et lu parmi les valeurs vraies »** si la valeur la plus comptée est la bonne OU
  une autre valeur vraie (Iceman, film de 2017 : la preuve dit Italy ×1, la base lit Germany ×2 et Austria ×2, coproduction des trois selon
  Wikidata) ; le strict « juste et lu » reste rapporté tel quel.
- La reconnaissance d'une valeur de la base comme autre valeur vraie est plus stricte que « écrit juste » (`nomme_la_valeur`) : la forme égale,
  ou tous les mots de la valeur dans le nom de la base avec au plus deux de plus (« lawyer » dans « american lawyer ») ; un nom plus court
  ne suffit jamais (« university » n'est pas Harvard University) ; un alias, exact seulement ; un composé (une date) jamais.
- 2Wiki est relié à Wikidata par ses `evidences_id` (16 791 faits ; 14 005 faits n'en ont pas), à défaut par le titre du paragraphe du sujet
  (13 548), 781 sans lien. Les deux liens se contredisent sur 660 des 15 174 faits qui ont les deux (4,3 % : titres qui désignent aujourd'hui
  un autre article, qid échangés dans 2Wiki pour Robert Florey et Bertrand Blier). Garde-fou : les valeurs Wikidata d'un fait ne servent que
  si l'objet demandé est lui-même parmi elles (par qid ou par nom) — 20 216 faits ; 566 « objet absent de Wikidata » ne sont pas reclassés.

### 8.13.3 — Les mesures (fait)

Sur `wikidata-test` (base `poc/data/takalaya/wikidata-test.rkyv`, la même qu'en §8.12.5 ; `poc/data/mesures/wikidata-test.banc-v2.*`),
les 33 117 faits des relations de 2Wiki : écrit juste **80,4 → 84,5 %**, absent du paragraphe 1 878 → **0** (tous les objets d'élément sont
écrits sous leur forme trouvée), écrit faux 2 627 → 2 855 (des faits autrefois « absents » ont maintenant leur phrase), non écrit 1 484 →
1 725, juste et lu 66,9 → 69,7 %, juste et lu parmi les valeurs vraies **71,4 %**. Des 2 855 écrit faux : 327 autre valeur vraie seulement,
2 528 vraiment faux, dont 813 où la base a aussi une autre valeur vraie à côté de la fausse. Occupation (5 912) : écrit juste 46,7 → 61,7 %,
absent 1 131 → 0, écrit faux 1 744 → 1 906 (211 autre valeur vraie seulement, 1 695 vraiment faux dont 648 mêlés), juste et lu 16,4 → 24,6 %,
parmi les valeurs vraies 25,6 %. Ce qui reste vraiment faux sur occupation : des valeurs `identite` qui ne sont pas des métiers (« member »,
« part », « know », « convenient », « stage name »). Educated at : écrit faux 383 dont 85 autre valeur vraie ; juste et lu 36,9 %, parmi les
valeurs vraies 49,9 %.

Sur 2Wiki (base canonique `2wiki-contextes.rkyv`, verdicts identiques à `banc_extracteur.canonique6` fait pour fait ;
`poc/data/mesures/banc_extracteur.canonique6-valeurs-vraies.*`) : des 687 écrit faux, **26** ne sont que d'autres valeurs vraies, 597 sont
vraiment faux, 64 sans valeurs Wikidata (dates, sujets non reliés, objet absent de Wikidata) ; des 1 180 juste ambigu, **96** deviennent
lus parmi les valeurs vraies ; des 508 juste non lu, **112** (et 1 devient ambigu). Juste et lu 85,6 % → parmi les valeurs vraies 86,2 %.
L'hypothèse « un tiers des pollués sont des doubles nationalités » ne tient pas : country of citizenship a 123 écrit faux dont 3 autres
valeurs vraies — la base y écrit surtout un pays moderne pour un État ancien (Poland pour le Polish–Lithuanian Commonwealth, Italy pour le
royaume ostrogoth) ou un pays de naissance ; les 139 father faux et 260 ambigus n'ont aucune autre valeur vraie (un seul père).

Le jeu sachable (`jeu_sachable.py`, inchangé : le filtre reste sur le strict) : 8 674 questions strictes sur 12 576 avec la base canonique
actuelle ; avec la variante il en ferait **8 797** (+123 : 46 bridge_comparison, 43 comparison, 30 compositional, 4 inference) ; souples
9 990.

Audit (40 cas reclassés lus à la main, 20 par défaut, `audit_valeurs_vraies.jugements.tsv`) : A, 19 justes, 1 douteux (Maggie Siff,
television actor écrit « actress » : c'est l'alignement du corrigé qui pose l'égalité) ; B, 18 justes, 2 corrigés par la lecture elle-même :
Lewis Milestone (« Russia », alias de l'Empire russe mais titre de la Russie → règle des alias titres d'un autre article) et The Cat's Meow
(Germany absent des pays d'origine Wikidata → garde-fou de l'objet confirmé). Aucun cas indulgent après ces deux corrections.

## 8.14 — Les métiers dans l'ingestion : le gentilé collé, la liste lue jusqu'au premier, la qualité prise pour une sorte (26 octobre 2026 au soir ; état : **fait**)

Trois défauts d'ingestion trouvés sur le jeu V2 (§8.12) ; tous passaient par le lien `identite` que l'extracteur écrit pour « S is a N »
(`cortex/extraction.normaliser_copules` : le sujet de la copule reçoit `cop_sujet`, donc `S →identite→ N`). Code : `poc/cortex/extraction.py`
(`sujets_des_attributs_coordonnes`, `_attribut_de_sorte`, `Triplet.coordonne_a`, rôle `qualite`), `poc/ingestion/regles/lieux.py`
(`metier_sans_gentile`, `designe_une_fonction`, `membre_de_liste_admis`, `GENTILES_QUI_QUALIFIENT`), `poc/ingestion/vers_takalaya.py`
(`identites_sans_gentile`, cinq noms de témoin dans `CORRECTIONS`) ; tests `poc/tests/test_metiers.py` (14, phrases de wikidata-test).

### 8.14.1 — Le gentilé collé au métier (décidé, fait ; témoins `metier_sans_gentile`, `gentile_qualifiant`)

- **Le cas.** « Trenor William Park … was an American lawyer, political figure, and businessman » : la fusion des groupes récurrents fait un
  seul nœud « american lawyer » (seuil 3 sur wikidata-test) et la base écrivait `trenor w. park →identite→ american lawyer` ; aucun lien
  vers « lawyer ». De même `betinho →identite→ portuguese footballer`, `naheed shabbir →identite→ pakistani television actress`.
- **La décision.** Le lien `identite` va vers le métier sans le gentilé de tête : `→identite→ lawyer`, `→identite→ television actress`. Le
  qualificatif non national reste dans le nœud (« television actress », « film director », « baseball player » sont des métiers de
  Wikidata ; écrire `television →qualifie→ actress` mettrait le qualificatif sur le nœud partagé « actress », pas sur la personne). La
  nationalité n'est pas à ajouter : la règle de l'attribut (`_nationalite_et_pays_par_l_attribut`) l'écrit déjà depuis le même groupe —
  mesuré : 2 549 des 2 561 liens `identite` à gentilé du sujet d'un article ont `→nationalite→` le pays dans le même article ; les 12 autres
  sont des « Spanish-language telenovela », « English word », où le gentilé n'est pas une nationalité.
- **Où.** Sur les opérations d'un document, à la fin (`identites_sans_gentile`) : les deux bouts de chaque lien `identite`, quelle que soit sa
  source (copule, apposition, « occupation » du lecteur appris).
- **Seulement devant un métier** (`designe_une_fonction` : la tête est dans `PERSONNES`, `FONCTIONS_EN_PLUS`, ou finit en -er, -or, -ist,
  -ian, -ess, -ant, -man… sans être une chose de `CHOSES`, un gentilé, un nom en -ness). « italian surname », « english word », « chinese
  film » restent entiers.
- **Le gentilé qui qualifie autre chose** (`GENTILES_QUI_QUALIFIENT` : american / canadian football, australian rules, french / english
  horn, british museum / library, dominican friar / order…, et tout groupe qui contient « league ») : ni retiré du métier, ni nationalité
  écrite (`nationalites_du_texte`, et `_nationalites_du_mot` quand l'analyse a laissé « american » seul devant « football player »). Coût
  mesuré sur wikidata-test : 203 liens `nationalite` et 42 `pays` de moins, presque tous vrais (des joueurs de football australien
  australiens) ; au banc, 4 faits « country of citizenship » passent d'écrit juste à non écrit. C'est la règle demandée (le texte ne dit
  pas la nationalité), pas un gain de mesure ; le témoin `gentile_qualifiant` la retire.
- **Lu** : 40 réécritures tirées au hasard : 40 gentilés étaient bien des nationalités (« mexican singer songwriter », « french male
  cyclist ») ; 3 qualifiaient une ligue (« english football league player ») → la garde « league » ajoutée.

### 8.14.2 — La liste d'attributs lue jusqu'au premier élément (décidé, fait ; témoins `attributs_coordonnes`, `liste_en_nmod`)

- **Le cas.** « Bogdan Smoleń … was a Polish comedian, singer and actor » → seulement `→identite→ comedian`. `normaliser_copules` fait de
  l'attribut la racine (gouverneur -1) ; ses coordonnés en héritent (`propager_coordinations`) et ne produisent aucun triplet. Variante :
  « a composer, pianist, violinist, and music teacher » est lu par spaCy `composer` en `nmod` de `music teacher`, les deux autres en `conj` de
  `composer` → seul « music teacher ».
- **La décision.** Chaque nom commun coordonné à l'attribut reçoit le même lien que le premier : le sujet de la copule est recopié sur lui
  (comme `propager_sujets` le fait pour les verbes). Lu sur la phrase avant normalisation (« he was a member … and was featured in … » coordonne
  `featured` à la copule, pas à `member`).
- **Les gardes**, chacune lue sur un faux : sujet nom propre, pas « it » (« It is unclear whether … wound pain, development of fistulae ») ;
  liste liée par « and » seulement ; pas de copule existentielle ou inversée ; pas de membre pluriel après un attribut singulier ni de membre à
  possessif (« Mrs Neaves is a widow and her three unmarried daughters live with her », « a field study of severe thunderstorms and their
  damaging winds ») ; un membre qui suit un complément prépositionnel de l'attribut doit avoir son article (« the son of Jérôme Bonaparte and
  a nephew of Napoleon I » oui, « the chord of a rectangular wing with the same area and span » non) ; rien après une proposition `acl` /
  `relcl` de l'attribut. Puis l'ingestion n'écrit que les listes de métiers ou de sortes de choses (`membre_de_liste_admis` : « artist,
  portrait and figurative painter » → painter, pas portrait ; « a village and municipality » oui ; « station and hub » non) — l'extracteur
  marque le membre (`Triplet.coordonne_a`), l'ingestion décide.
- **Les autres rôles par le même chemin** : vérifiés, déjà justes par `propager_coordinations` (« directed by John Smith and Jane Doe »,
  « starring A, B and C », « studied at the University of Paris and Harvard University », « written by Paul Simon and Art Garfunkel ») ; la
  nationalité d'une liste d'attributs passe déjà par `_famille`. Les noms propres qui contiennent « and » (« Marks and Spencer », « Romeo and
  Juliet ») ne sont pas touchés : l'attribut et ses membres doivent être des noms communs.
- **Lu** : trois tirages de 40 liens ajoutés, un par version des gardes : 57 %, puis 77 %, puis **38 / 40 (95 %)** — les deux faux restants
  héritent d'un sujet déjà faux (« daniel d. bruce united states marine →identite→ explorer », ligne d'une liste de personnalités) ou d'un
  attribut mal lu (« reality television ») ; les 22 sujets personnes du deuxième tirage étaient tous justes.

### 8.14.3 — La qualité prise pour une sorte (décidé, fait ; témoin `identite_non_attribut` ; demandé par l'agent du banc)

- **Le cas.** Sur le banc à jour (§8.13), 1 695 métiers « vraiment faux », dont 648 où la base a AUSSI un métier vrai mais une valeur
  `identite` qui n'en est pas un : member 109, married 62, able 57, active 54, know 38, part 29, old 29, son 14, stage name 6…
- **La décision.** Ce que la copule dit du sujet sans dire de quelle sorte il est s'écrit `S →qualite→ V`, plus `identite` : un attribut
  qui n'est pas un nom (« was married », « is known as », « was most notable ») — sauf l'adjectif à article indéfini, employé comme nom
  (« an Israeli academic ») — et un nom de rapport suivi de « of » / « to » (`NOMS_DE_RAPPORT` : member, part, son, daughter, native,
  graduate, recipient, name… : « a member of the Kabaret Tey », « the son of Y »). Le lien reste dans la base, sous son vrai nom.
- **Lu** : 40 déplacements tirés au hasard (`identite` → `qualite`), 40 justes (insufficient, brother, part, necessary, married, member,
  found member, liberal party member…). Sur wikidata-test 27 730 liens `identite` deviennent `qualite`.

### 8.14.4 — Les mesures (avant = les cinq témoins coupés, même arbre, même banc commité 22ab263)

Bases : `poc/data/takalaya/{wikidata-test,2wiki-contextes,musique-dev}.metiers.rkyv` (les témoins `.metiers-temoin` reproduisaient les
canoniques au compte près, puis ont été supprimés). Verdicts : `poc/data/mesures/wikidata-test.metiers{,-temoin}.banc.*`,
`banc_extracteur.metiers{,-temoin}.*`, `banc_musique.metiers{,-temoin}.*`.

- **wikidata-test, relations de 2Wiki (33 117 faits)** : écrit juste **84,5 → 86,7 %** (27 976 → 28 696), écrit faux 8,6 → 6,2 % (2 855 →
  2 060 ; vraiment faux 2 481 → 1 745), juste et lu 69,7 → 70,4 %, parmi les valeurs vraies 71,4 → 73,1 %, non écrit 5,2 → 5,5 %.
- **occupation (5 912)** : écrit juste **61,7 → 74,0 %** (3 648 → 4 372), écrit faux 32,2 → 18,8 % (vraiment faux 1 695 → 959), juste et lu
  24,6 → 28,6 %, non écrit 4,4 → 5,8 % (84 faits passent de faux à non écrit : la seule valeur était une qualité). Le reste du « juste
  ambigu » : une personne a plusieurs métiers et la base les compte une fois chacun ; le strict prend la plus comptée.
- country of citizenship 4 155 → 4 151 écrit juste (les 4 footballeurs australiens), country inchangé ; autres relations : relié non typé
  44,9 → 45,1 % (des `identite` vers « third baseman », « mayor », « live album »).
- Faits perdus (écrit juste → autre chose), toutes relations : **4** sur wikidata-test, les 4 footballeurs australiens (`gentile_qualifiant`) ;
  une version intermédiaire en perdait 3 de plus (« an Israeli academic » lu ADJ par spaCy, passé en `qualite`) : d'où la règle de l'article.
- **2Wiki** (`2wiki-contextes`, 31 120 faits) : écrit juste 28 331 → **28 334**, écrit faux 687 → **681**, juste et lu 26 626 → 26 621 (7 faits
  d'occupation deviennent ambigus : Colin Will a maintenant poet ET publisher), compose 62,5 % → 62,4 % (7 854 → 7 852).
- **MuSiQue** (`musique-dev`, 1 315 faits) : verdicts identiques fait pour fait (aucun fait d'occupation).

### 8.14.5 — Ce qui reste (ouvert)

- Les sujets faux hérités : les lignes de catégories de Wikipédia restées dans le texte de wikidata-test (« 1983 births 21st-century American
  male singers … » donne `century american guitarist →identite→ male guitarist`), les titres de section collés au nom (« economy magnolia »).
- « Juste et lu » d'occupation reste à 29 % : la lecture stricte d'une relation à plusieurs valeurs vraies n'a pas de sens (à mesurer par
  « parmi les valeurs vraies », §8.13) ; et des métiers écrits sous un autre mot que Wikidata (« attorney » pour lawyer).
- « male » / « former » / « professional » devant le métier (« male television actor », « former professional footballer ») ne sont pas
  retirés ; les gentilés au milieu du groupe non plus (« african american actor »).

## 8.15 — Le score d'ingestion exact, et les faits que les paragraphes disent sans que la base les ait (27 octobre 2026 dans la nuit ; état : **fait**)

**De quoi on parle.** L'objectif fixé par l'utilisateur est « 95 % d'ingestion sur 2Wiki » : le nombre de faits de preuve « écrit juste » (la
bonne valeur est dans la base, même avec une fausse à côté) divisé par le nombre de faits que les paragraphes DISENT. Un fait « non écrit »
du banc (§8.1.1) a une phrase qui contient ses deux noms, mais elle peut ne pas dire le fait : « Nemtsov criticized … the Sochi Olympics »
contient « Sochi » sans dire que Boris Nemtsov y est né. Jusqu'ici ce dénominateur était extrapolé de 520 « non écrit » lus (§8.11 : 29 650 à
29 870 faits dits, score 94,8 à 95,6 %).

### 8.15.1 — La mesure exacte (décidé par l'utilisateur, fait)

- **La règle.** Chaque « non écrit » reçoit un jugement lu : `oui` (la phrase porteuse, avec son paragraphe, dit la relation telle que 2Wiki
  la pose ; un pronom qui renvoie au sujet compte), `partiel` (à moitié ou par inférence : « killed by an arrow while besieging Viseu » pour
  le lieu de mort, « Queen of Germany » pour la nationalité), `non` (l'objet est cité sans que le fait soit dit : « an American film
  director » pour un lieu de naissance). Le score « dits clairement » = écrit juste / (écrit juste + écrit faux + non écrit `oui`) ; « avec
  partiels » ajoute les `partiel` au dénominateur. Les « absent des paragraphes » sont dehors ; les « écrit faux » restent dedans (la base a
  écrit une valeur pour ce rôle). Un fait est identifié par `sujet|relation|objet|titre` (le titre du paragraphe porteur, qui ne dépend que
  du jeu) ; un fait jugé garde son jugement ; un « non écrit » jamais jugé est compté à part (« non jugé »), jamais deviné — le banc donne
  alors aussi la borne basse qu'aurait le score s'il était dit.
- **La lecture.** Les 1 504 faits distincts « non écrit » de la base canonique6 : 448 avaient un jugement des trois audits du §8.11 (796
  jugements repris, avec leur titre) ; les 1 056 autres ont été lus en 8 lots de 132 (un agent par lot, chaque jugement écrit après lecture de
  la phrase porteuse, de son paragraphe et du paragraphe du sujet ; 20 jugements tirés au hasard relus : tous conformes à la règle).
  Fichier : `poc/mesures/faits_dits.jugements.tsv` (1 852 jugements). Les cas difficiles tranchés : « (Mexico City, 1909-1995) » partiel pour
  le lieu de mort ; « raised in X » partiel pour la naissance ; « assassinated in X » partiel, « executed in X » oui (comme « executed … in
  Pest ») ; un homonyme que 2Wiki confond (le paragraphe dit le fait sous le nom du sujet) : oui.
- **Le score exact de la base canonique6** (commit 67820dc ; 1 854 occurrences « non écrit » : 544 `oui`, 321 `partiel`, 989 `non`) :
  **dits clairement 28 331 / 29 562 = 95,8 %, avec partiels 28 331 / 29 883 = 94,8 %** — dans l'intervalle extrapolé. Par relation (dits
  clairement) : réalisateur 99,2 %, date de naissance 99,8 %, père 94,4 %, nationalité 93,4 %, lieu de naissance 88,8 % (341 « non écrit »
  non dits sur 497), mère 90,3 %, **lieu de mort 78,1 %** (383 non dits sur 520), employeur 50,4 %, études 76,1 %, distinction 73,9 %.
- **Les outils.** `poc/mesures/faits_dits.py` (le score sur un fichier de verdicts, `--fiches` : les « non écrit » sans jugement à lire,
  `--consolider`) ; `banc_extracteur.py --jugements-dits` (par défaut ce fichier : section INGESTION EXACTE du `.txt`, bloc
  `ingestion_exacte` du `.json`) ; colonne `ingé.` de `tableau.py` ; `tracer_fait.py --dits` (tous les faits dits non écrits). Tests :
  `poc/tests/test_faits_dits.py`.

### 8.15.2 — Les causes, sur tous les faits dits et non écrits (mesuré)

`tracer_fait.py --dits` sur les 730 faits distincts jugés `oui` ou `partiel` (base métiers = main, commit 8cf0d7e), en `oui` + `partiel` :
**règle 160 + 121** (les deux noms dans la même phrase de l'arbre, aucune règle ne les relie), **rôle 94 + 77** (une opération les relie
sous un autre rôle ; surtout les lecteurs appris, l'autre chantier), **fusion 99 + 39** (dont 32 `oui` : un nom coupé au « of » ou au « 's »
— « University of Bergen », « National Artist of the Philippines », « St John's College » — et 29 où le sujet est nommé autrement que le
titre), **coréférence 79 + 32** (dont une quinzaine de souverains nommés par leur prénom : « Gerhard died … in Düsseldorf »), spaCy 16 + 6,
écriture 4 + 1, résolution 2. Par relation, en `oui` : mère 25 règle (la mère coordonnée au titre du père, « Her parents were A and B »,
« from his second marriage with Y »), employeur 19 règle (« Professor of economics at X »), lieu de mort 18 règle et 15 rôle (la
parenthèse « (– Saronno, 1355) » lue naissance : le cache d'analyse a perdu le tiret ; « born in X and died there »), date de sortie 11
(« a film from 1943 », « a film which was released … on 26 November 1999 »).

### 8.15.3 — Les corrections (décidé et fait ; un témoin `CORTEX_SANS_CORRECTION=<nom>` chacune)

Apport mesuré de chacune (base complète moins elle, en écrit juste / écrit faux / juste et lu) :
1. `noms_au_de` (+5 / −3 / +2, et la condition des suivantes) — `entites.fusionner_noms_au_de`, après `fusionner_noms_propres` : un nom
   propre dont la tête est un établissement, une distinction ou un édifice (`TETES_A_COMPLEMENT` : university, college, order, hall, basilica,
   bank…) suivi de « of » (« the » permis) et d'un nom propre complément de ce « of » devient un mot : « university of bergen », « member of
   the order of the british empire » ; « St John 's College » de même (`TETES_APRES_POSSESSIF`) ; la discipline coordonnée reste
   (« china university of political science and law ») ; les noms propres et « and » contigus à gauche qui en dépendent (« rock and roll
   hall of fame »). Pas les personnes (« Constance of Austria » : la parenté lit son « of »), ni les titres (« Duke of York »), ni les lieux
   (« Kingdom of Hungary »), ni les batailles (`lieux._est_lieu` refuse « battle »). Gardes ajoutées après lecture : un nom d'établissement
   n'est ni un lieu (« a graduate from the University of Wisconsin » donnait un lieu de naissance), ni le porteur d'une paire de dates
   (« Edinburgh College of Art (1963–67) » donnait une naissance et une mort au collège), ni une personne de la parenté (« a brother of the
   Order of St. John of Jerusalem »).
2. **Les lecteurs appris et l'extracteur gardent la préparation d'avant** (pas de témoin à part). Les prédictions des lecteurs sont
   calculées d'avance sur les mots (`passe_lecteur.py`, empreinte des mots de la phrase et des étendues) ; toute retouche de la préparation
   les perdait (« member of the Gospel Music Hall of Fame » : 3 faits justes perdus ; avec le prénom, « Zita married … » : 5). Ils reçoivent
   donc la préparation sans `fusionner_noms_au_de` ni le prénom (`vers_takalaya._preparer(nouvelles=False)`, calculée seulement quand une
   de ces étapes agit) ; `tracer_fait` rejoue la même chose.
3. `carriere_plus` (+18 / −2 / +16) — `carriere._carriere_plus` : la distinction conférée par un verbe de nomination au passif (« Ferguson was
   appointed a Member of the Order of Canada », « declared a National Artist of the Philippines », « named a "State Artist" » ; le nom porte un
   mot de distinction : « appointed Governor of Texas » n'en est pas une) ; « an inductee of D », « a member of the X Hall of Fame » ; les études
   « matriculated at X », « entered Jesus College », « his education at X », « a student at X » (pas « students » : « when they were students
   at » parle des parents) ; l'employeur derrière la discipline du métier (« adjunct professor of songwriting at Point University »). Le
   porteur n'est jamais un nom de métier étiqueté nom propre (« Assistant Director »).
4. `parenthese_brute` (+10 / −10 / +14) — le cache d'analyse a perdu la ponctuation : « Matteo II Visconti (– Saronno, 29 September 1355) »
   y est [matteo ii visconti, saronno, 29 september 1355], et la règle des lieux prenait Saronno pour la naissance. L'ouvrier reçoit
   maintenant la ligne brute de chaque document (`decalages_des_parts` : le décalage en octets de chaque part dans le corpus ;
   `_CONTEXTE_INGESTION["texte_en_cours"]`) ; `lieux_par_la_parenthese_brute` coupe la parenthèse biographique au tiret
   (`moities_de_la_parenthese`) et remet chaque lieu du sujet du bon côté (seulement après le tiret → mort, seulement avant → naissance),
   sauf marque contraire (« (– born in 1946 in Khenifra) »). Deux faits « écrit juste » perdus, fidèles au texte : « Friedrich Kettler (… 1569
   in Mitau – 1642) » dit la naissance à Mitau, la preuve de 2Wiki la mort ; « Elizabeth Fox (1771 – London, November 1845) » l'inverse.
5. `mort_la_meme` (+8 / 0 / +8) — `lieux._lieu_du_meme_endroit` : « born in Houston, Texas, and died there », « born in Calcutta and died in
   the same city », « A resident of Paramus, New Jersey, Olsen … died there » (le dernier lieu de vie de la même phrase) ; « born in Mitau,
   where he also died » (`_lieu_du_where` accepte « bear ») ; « died … in a tournament in Düsseldorf » (tournoi, duel, siège).
6. `publication_oeuvre` (+8 / 0 / +8) — `dates._oeuvre_datee` : « is a Portuguese film comedy from 1943 » (la date pend à la copule), « the
   title of an Austrian film of 1935 » ; la relative de l'attribut (« a … film which was released … on 26 November 1999 » : l'année allait à
   « film ») et celle du réalisateur (« directed by Mubasher Lucman which was released ») vont à l'œuvre ; jamais au sujet d'un verbe qui a
   un objet (« Charles issued a new Church Order »). Essayé et retiré : le verbe coordonné sans sujet prenant celui du verbe dont il dépend
   (« Jay-Z … subsequently released his debut album in 1996 » donnait l'année à Jay-Z).
7. `mere_par_mariage` (+7 / −1 / +6) — `parente` : « daughter of Emperor Henry III from his second marriage with Agnes of Poitou » (« from »,
   seulement « his » : « son of Gruoch, from her first marriage to Gille Coemgáin » est le mariage de la mère) ; « and his empress Sophia » ;
   « Her parents were Judith of Kleve and Waleran IV » (les deux attributs coordonnés).
8. `parente_apposee` (+7 / −1 / +6) — `parente._parente_apposee` : « She is a granddaughter of Francis Ford Coppola, the daughter of Gian-Carlo
   Coppola » — l'analyse appose « daughter » à Francis Ford Coppola ; l'enfant est le sujet de « granddaughter ».
9. `mere_apres_titre` (+3 / −1 / +2) — `parente._absorber` : « son of George Godolphin Osborne, 10th Duke of Leeds and Lady Katherine Frances
   Lambton » : la mère est coordonnée au titre apposé au père ; seulement une personne de titre féminin, sans parenté à elle (« Lord High
   Treasurer of England », « sister of Edmund FitzAlan, 9th Earl » ne sont pas la mère).
- **Essayé et retiré** : un parent d'un seul mot complément de « son of » (« the son of Valerian and Mariniana » : +6 au banc, mais dans le
  corpus environ 15 justes pour 9 faux lus : « Turki I bin Abdulaziz » coupé en « turki », « daughter of castellan and voivode Stanisław »,
  « Cuilén (Mediaeval Gaelic …) », « Montferrat ») ; **le prénom du titre** (`entites.ramener_prenom`, cas « prenom » de la coréférence, hors
  défaut, `CORTEX_COREF=type,famille,prenom` pour l'essayer) : +2 au banc, et des faits faux rattachés au sujet (« Adelolf was the father of …
  an illegitimate son named Baldwin (died 973) » : une mort en 973 pour Adelolf) ; ses gardes restent écrites (un homonyme numéroté ou « Barbara
  of Saxe-Wittenberg » dans l'article de Barbara of Brandenburg ne sont pas le sujet).

### 8.15.4 — Les mesures (fait)

Base `poc/data/takalaya/2wiki-contextes.ingestion95.rkyv` ; témoin (les neuf corrections coupées) identique octet pour octet à la base de main
(`2wiki-contextes.metiers.rkyv`). Banc `poc/data/mesures/banc_extracteur.ingestion95.*`. Écrit juste 28 334 → **28 394** (+60) ; écrit faux
681 → **667** ; non écrit 1 857 → 1 813 (dont dits `oui` 544 → 494) ; juste et lu 26 621 → **26 679** (85,5 → 85,7 %) ; compose 62,4 → 62,6 %
(7 852 → 7 877). **Score d'ingestion exact : dits clairement 95,9 → 96,1 % (28 394 / 29 555), avec partiels 94,8 → 95,0 % (28 394 /
29 876)** ; 10 non jugés (borne basse 96,0 / 95,0 %). Par relation (dits clairement) : lieu de mort 78,2 → 81,5 % (écrit juste 415 → 432),
distinction 73,9 → 83,5 % (85 → 96), études 76,1 → 78,9 % (169 → 176), mère 90,3 → 91,0 % (1 001 → 1 010), père 94,4 → 94,7 %, date de sortie
99,2 → 99,5 % ; employeur 50,4 → 49,6 % (59 → 58 : « Stanford » n'est plus reconnu dans « stanford graduate school of business », nom plus
long que ce que le banc tolère — la valeur écrite est juste). Journal : `tableau.py --afficher` (deux lignes, « §8.15 avant / après »).

- **Hors de 2Wiki** (bases à moi, même code) : MuSiQue (`musique-dev.ingestion95`, `banc_musique.ingestion95.*`) verdicts identiques fait pour
  fait sauf un « juste et lu » devenu ambigu (Matt Cohen, University of Toronto) ; wikidata-test (`wikidata-test.ingestion95.banc.*`) écrit
  juste 28 696 → 28 791, écrit faux 2 060 → 2 052, objet non résolu 4 952 → 4 818 (les noms d'établissement et de distinction sont des
  notions), juste et lu 23 303 → 23 308 ; relations de 2Wiki 86,7 → 86,9 %.
- **La précision lue.** (a) 40 faits du banc devenus « écrit juste » : 39 lisent la valeur de la phrase ; le quarantième (« son of Charles I
  of Albret » écrit `pere: charles`) venait du parent d'un seul mot, retiré. (b) Les opérations nouvelles de tout le corpus (celles que la base
  a avec les corrections et pas sans, sur 4 000 à 7 000 documents tirés), huit tirages de 40 lus au fil des corrections : 34, 33, 34, 30, 35,
  33, 34 justes, puis **38 / 40 sur le dernier tirage, après les gardes** ; les deux fautes : « named the House of Blues/Sirius' Emerging
  Artist of the month » écrit `receive{patient: emerge artist}` (nom coupé), « Emeritus Professor at the University of Texas at Austin »
  écrit `work{lieu: austin}`. Chaque faute des tirages précédents a donné une garde ou le retrait de la correction (voir 8.15.3).

### 8.15.5 — Ce qui reste pour 100 % des faits dits (ouvert)

688 faits distincts dits et toujours non écrits (412 `oui`, 276 `partiel`) : règle 140 + 121, rôle 83 + 78, fusion 88 + 38, coréférence 79 +
32, spaCy 16 + 6, écriture 4 + 1, résolution 2. Les leviers, par poids : (a) la coréférence par le prénom et par un autre nom que le titre
(« Bergling died by suicide in Muscat » dans l'article Avicii) — elle demande un extracteur qui ne rattache pas au sujet des événements d'une
autre personne ; (b) les rôles des lecteurs appris (lecteur V2) ; (c) les règles par relation qui restent (lieu de mort 141 dits non écrits,
employeur 61, lieu de naissance 49) ; (d) les « partiel » sont des inférences : la règle « ne jamais écrire un fait que la phrase ne dit pas »
les laisse non écrits, le score « avec partiels » plafonne donc en dessous de 100 %.

## 8.16 — Le lecteur V2 : le lecteur au niveau du paragraphe appris sur le jeu Wikipédia × Wikidata (27 octobre 2026 ; état : **fait**, intégré par défaut)

**De quoi on parle.** Le « lecteur au niveau du paragraphe » (§7.4, `poc/ingestion/lecteur_paragraphe.py`) lit un paragraphe entier et
rend des faits entre ses entités : pour « Theodor Caroli was the son of Eva Maria Simoniusin and Andreas Caroli », il rend (Theodor
Caroli, mother, Eva Maria Simoniusin) et (Theodor Caroli, father, Andreas Caroli). Le lecteur V1 a appris sur les paragraphes de 2Wiki
(166 959 paragraphes, 26 relations). Le lecteur V2 est le même réseau, appris sur le jeu V2 (§8.12 : des paragraphes de tout Wikipédia
anglais et les faits Wikidata que leur texte écrit) plus le jeu V1, avec 100 relations. Code : `lecteur_paragraphe.py` (le `Schema`,
l'encodage des lignes V2), `entrainer_lecteur_paragraphe.py` (`--v2`, `--caler-v2`, `--mesurer-v2`), `passe_lecteur_paragraphe.py`,
`regles/lecteur_paragraphe.py` (`ROLES_V2`), `mesures/relations_v2.py` (la table du banc), `mesures/audit_lecteur_v2.py` (les lectures) ;
tests `test_lecteur_paragraphe.py` (20), `test_relations_v2.py`, `test_audit_lecteur_v2.py`. Modèle : `poc/data/modeles/lecteur_paragraphe_v2.pt`
(666 Mo ; `lecteur_paragraphe.pt`, le V1, n'est pas touché).

### 8.16.1 — Les relations apprises et leur rôle dans takalaya (décidé : option B, N = 100)

- **Les 100 relations** sont les plus fréquentes parmi les faits gardés par le filtre du dev V2 (country 20 087 faits … facet of 163 : les
  100 font 92,9 % des faits ; les 26 font 76,1 %). Un fait d'une autre relation (« taxon common name ») est la classe « autre » : appris
  (la paire n'est pas « aucune »), jamais écrit. Les 26 relations du V1 sont toutes parmi les 100, sous leur nom ; « founder », le libellé
  Wikidata actuel de P112, est renommé « founded by ». Trois sortes d'objet : un nom ; une date (10 relations : date of birth, date of death,
  publication date, inception, point in time, start of work period, start time, date of official opening, end time, dissolved…) ; une
  valeur (population, un nombre ; un genre de mention « valeur » est ajouté).
- **L'écriture des 26 relations du V1 est inchangée** (`lecteur_appris.ecrire`, les rôles que lit `banc_extracteur.RELATIONS_TAKALAYA`), sauf
  occupation : `S →identite→ métier`. Raison : `identite` est déjà la relation de définition « S est un N » que l'extraction écrit
  (`cortex/extraction.py`, `cop_sujet`) et que §8.14 nettoie ; « Anna Kournikova is a Russian former professional tennis player » donne
  `anna kournikova →identite→ tennis player`. Pour la même raison instance of (« Pelișor is a castle ») et subclass of vont aussi vers
  `identite`.
- **Les 74 relations nouvelles** (`regles/lecteur_paragraphe.ROLES_V2`, écrites seulement quand le `seuils.json` des prédictions dit
  « schema v2 ») :
  - un lien `S →rôle→ O` ; les rôles existants repris là où le sens est le même : located in the administrative territorial entity →
    `dans` (l'englobant d'un lieu, déjà écrit par la règle des lieux et remonté sans coût par le banc et la couverture) ; point in time →
    `moment` ;
  - un lien et son inverse quand la relation va du contenant au contenu : contains the administrative territorial entity et contains
    settlement → `S →contient→ O` et `O →dans→ S` (« Province of La Spezia contains Vezzano Ligure » écrit aussi `vezzano ligure →dans→
    province of la spezia`) ; has part(s) → `comprend` et `partie_de` ; shares border with → `voisin` dans les deux sens ;
  - un événement quand la base écrit déjà ce fait ainsi : cast member → `star{agent: acteur, patient: film}` (la forme de « starring X ») ;
    author et screenwriter → `write{agent, patient}` (« written by X ») ; creator → `create{agent, patient}` ;
  - un rôle nouveau, nom court en français, pour les autres : member of sports team `equipe`, taxon rank `rang_taxon`, sport `sport`, genre
    `genre`, position played `poste`, position held `fonction`, location `situe`, parent taxon `taxon_parent`, participant in `participe`,
    member of political party `parti`, field of work `domaine`, headquarters location `siege`, form of creative work `forme`, member of
    `membre_de`, record label `label`, country for sport `pays_sportif`, named after `nomme_d_apres`, work location `lieu_travail`,
    participated in conflict `conflit`, heritage designation `classement`, start of work period et start time `debut`, operator
    `exploitant`, population `population`, league or competition `ligue`, historic county `comte_historique`, owned by `proprietaire`,
    instrument `instrument`, date of official opening `ouverture`, residence `residence`, end time et dissolved… `fin`, platform
    `plateforme`, military branch `armee`, languages spoken… et writing language `langue_de` (« langue » est un mot réservé de takalaya,
    comme « temps »), original broadcaster `diffuseur`, notable work `oeuvre_notable`, main subject `sujet`, applies to jurisdiction
    `juridiction`, sports discipline competed in `discipline`, place of publication `lieu_publication`, sports season… `saison_de`, part of
    the series `serie`, manufacturer `fabricant`, single taken from the album `extrait_de`, connecting line `ligne`, location of formation
    `lieu_formation`, religion or worldview `religion`, follows `suit`, distributed by `distributeur`, developer `developpeur`, capital
    `capitale`, mouth of the watercourse `embouchure`, has use `usage`, located in/on physical feature `situe_sur`, significant event
    `evenement_notable`, competition class `categorie`, student of `eleve_de`, different from `different_de`, facet of `facette_de`.
- **Le banc** : `banc_wikidata.py --relations-v2` inscrit ces 74 relations dans la table du banc (`mesures/relations_v2.py`) : elles sont
  jugées typées (« écrit juste » si le rôle attendu relie le sujet à l'objet), dans une famille à part, « relations apprises (V2) ».

### 8.16.2 — Les données de l'entraînement (décidé, fait)

- **Les étiquettes V2.** Une ligne du jeu V2 ne liste que des paires sûres : ses faits et ses négatifs. Une paire non listée n'apprend
  rien (dans le V1, toute paire non listée était « aucune »). Un fait que le filtre n'a pas gardé (`garde_par_filtre` faux, bruit 21 % à
  l'audit) ne compte ni pour ni contre sa relation. Trois défauts de ce jeu, vus sur l'essai et après la première époque, corrigés :
  1. **aucun négatif du sujet** : le filtre a écarté tous les négatifs dont un côté est le sujet (40 parts du dev : 9 658 négatifs gardés, aucun
     avec le sujet ; 3 194 avec le sujet, aucun gardé)
     — sans eux, le lecteur écrivait (Anna Kournikova, sports discipline competed in, « FHM ») à 0,8. Remis en **négatifs faibles**
     (poids 0,3) : les négatifs non gardés, et le sujet avec chaque nom propre non résolu de l'article (un objet d'un fait Wikidata du sujet
     sous ce nom aurait été résolu) ;
  2. **une date n'y est marquée que quand elle est un fait** : le lecteur lisait « In 2002, she also placed first » comme start of work
     period 2002 à 0,99. Chaque date écrite et non alignée devient une mention et un négatif du sujet (pas une année déjà marquée ; pas les
     nombres : la population écrite est souvent un recensement plus ancien que Wikidata) ;
  3. **les mots que V2 ne marque jamais** (chiffres, mois, pronoms, « the film ») n'ont pas d'étiquette de mention ; dans une ligne V1, les
     noms communs non plus (2Wiki ne marque pas « politician » : avant cette correction, occupation était à rappel 0 sur l'essai).
- **Le tirage équilibré par époque** (`tirage_equilibre`) : une relation dont le train a moins de 40 000 faits prend tous ses paragraphes ;
  les autres paragraphes sont pris dans un ordre tiré au sort tant qu'ils apportent un fait d'une relation sous 40 000 ; plus 10 % de
  paragraphes sans fait. Une époque = 2,1 millions de paragraphes sur 9,36 millions, 5,58 millions de faits ; country passe de 2 millions de
  faits à 346 000 (il accompagne les autres), facet of en garde 14 781 ; le poids d'un positif est √(max / effectif), entre 1 et 10. Plus le
  train V1 deux fois par époque (333 918 paragraphes), pour ne pas régresser sur 2Wiki.
- **La lecture en flux** : 16 ouvriers lisent les parts gz et assemblent les lots (au plus 96 paragraphes et 16 384 jetons de lot ×
  longueur) ; l'index du train (9 355 906 paragraphes) se calcule en 18 s.

### 8.16.3 — L'entraînement

- Le réseau : d = 512, 8 couches, 8 têtes, table hachée de 262 144 seaux (V1 : 384, 6, 6, 32 768) — 162 millions de paramètres appris,
  dont 134 millions pour la table. bf16, AdamW, taux 3·10⁻⁴ en montée sur 2 % puis cosinus sur les paragraphes vus. Sur la RTX 5070 Ti :
  958 paragraphes/s au premier essai, **1 290 avec `index_select`** au lieu de l'indexation `m[i]` (dont le gradient triait les indices :
  29 % du temps de la carte), 1 400 à 1 500 dans la course, 8 Go de la carte.
- **5 époques, 12 165 106 paragraphes, 2 h 23 min** (1 649 à 1 755 s par époque) ; reprise après l'époque 1 (correction 1 ci-dessus).
  TensorBoard : `poc/data/journaux/lecteur_v2/v2`. La perte des faits, moyenne de 1 000 pas : 1,82 au départ, 0,48 fin de l'époque 1,
  0,32 (2), 0,21 (3), 0,24 (4), 0,20 (5) ; mentions 0,43 → 0,06, regroupement 0,25 → 0,026. Validation (structure donnée, seuil 0,5) :
  rappel des jetons de mention V2 0,935 → 0,955, antécédent juste 0,984 → 0,990 ; faits V1 (2Wiki) P 0,909 → 0,975, R 0,923 → 0,924.
- **Le calage des seuils** (précision 90 % sur le dev V2, parts paires, 30 000 paragraphes, et la validation V1) : compter chaque négatif
  faible comme un faux mettait mother à 2,0 (jamais écrit) et father, spouse, sibling, child entre 0,98 et 1,0. Lu : sur 31 négatifs
  faibles que le modèle met au-dessus de 0,8 (mother, spouse, father, founded by), **28 sont des faits vrais** que Wikidata n'a pas
  (« son of Eva Maria Simoniusin and Andreas Caroli »). Un négatif faible compte donc 0,1 faux au calage (`POIDS_FAUX_FAIBLE`) : mother
  0,886, father 0,625, spouse 0,501 ; founded by reste à 2,0.

### 8.16.4 — Le lecteur seul (F1 micro, P / R, V2 contre V1 sur les mêmes paragraphes, `lecteur_paragraphe_v2.mesures.txt`)

| jeu | paragraphes | V2, 100 relations | V1 | V2, les 26 du V1 | V1, les 26 |
|---|---|---|---|---|---|
| test V2 | 72 085 | **0,839** (0,876 / 0,804) | 0,457 | **0,899** | 0,686 |
| dev V2 | 72 164 | 0,838 | 0,455 | 0,899 | 0,685 |
| eval-externes (64 parts) | 32 593 | **0,799** | 0,482 | 0,869 | 0,687 |
| 2Wiki dev | 23 761 | — | — | **0,845** (0,910 / 0,788) | 0,815 (0,878 / 0,760) |
| MuSiQue dev (triplets) | 1 183 | 0,612 | 0,297 | 0,674 | 0,496 |

Par relation (test V2, F1 V2 / V1) : country 0,946 / 0,669, occupation 0,860 / 0, located in 0,790, instance of 0,786, country of
citizenship 0,917 / 0,798, educated at 0,767 / 0,382, place of birth 0,904 / 0,819, performer 0,896 / 0,351, place of death 0,876 /
0,652, spouse 0,907 / 0,760, director 0,970 / 0,948 ; faibles : field of work 0,214, country for sport 0,249, work location 0,092,
location 0,418. Sur 2Wiki : father 0,723 / 0,601, mother 0,649 / 0,633, spouse 0,657 / 0,575, child 0,665 / 0,417 ; perdus : founded by 0 /
0,424 (seuil 2,0), producer 0,240 / 0,508.

### 8.16.5 — Dans la chaîne : les bancs (chaque base construite au même état du code ; témoin = lecteur V1)

La passe du V2 écrit dans `analyse/<source>/lecteur_paragraphe_v2/` ; un document de plus de 3 000 caractères (un article de Wikipédia) est
lu paragraphe par paragraphe, découpé comme le jeu V2 (sans titres de section, listes, catégories : un article entier faisait manquer de
mémoire la carte, et sa ligne des catégories écrivait des faits faux) ; un objet sans mot (« the », « 45 » de « 1:45.009 ») n'est pas
gardé. 2wiki-contextes 163 s, musique-dev 52 s, wikidata-test 282 s. Trois façons de combiner les deux lecteurs (`CORTEX_LECTEURS`) : union
(chacun écrit tout), paragraphe (le lecteur par phrase n'écrit rien), priorité (le lecteur par phrase ne remplit que les cases vides).

| | témoin (V1, union) | **V2, union** | V2, paragraphe seul | V2, priorité¹ |
|---|---|---|---|---|
| 2Wiki écrit juste | 28 394 | **28 559** | 27 989 | 28 360 |
| 2Wiki écrit faux | 667 | **586** | 533 | 669 |
| 2Wiki juste et lu | 26 679 | **26 966** | 26 659 | 26 762 |
| 2Wiki faits à plusieurs valeurs | 7 401 | 7 228 | 3 866 | 4 557 |
| compose (12 576 questions du dev) | 62,6 % | **63,9 %** | — | — |
| wikidata-test, relations de 2Wiki : écrit juste / juste et lu / faux | 86,9 / 70,4 / 6,2 % | **93,7 / 76,6 / 2,5 %** | 91,9 / 76,2 / 2,7 % | 93,1 / 76,4 / 2,8 % |
| wikidata-test, relations apprises (25 984 faits) : écrit juste / juste et lu / faux | 13,4 / 9,5 / 4,8 % | **68,8 / 44,5 / 5,5 %** | 68,8 / 44,5 / 5,5 % | 68,8 / 44,5 / 5,5 % |
| MuSiQue, relations de 2Wiki (640) : écrit juste | 60 % | **67 %** | 65 % | 66 % |
| MuSiQue, autres relations (675) : relié non typé | 30 % | **52 %** | 49 % | 52 % |

¹ mesuré au commit 512f26d (avant la fusion des corrections d'ingestion du §8.15) ; les autres colonnes au code de la fusion (e72cb34 + ce
chantier). Le témoin y redonne la base canonique du §8.15 (juste et lu 26 679, 85,7 %).

Par relation sur 2Wiki (témoin → V2 union, juste et lu) : father 2 613 → 2 721 (faux 137 → 112), place of birth 1 016 → 1 047, spouse
905 → 940, place of death 404 → 430, country of origin 576 → 601, child 51 → 66 ; founded by 41 → 24.

### 8.16.6 — Ce qu'il écrit hors du corrigé (lu, `poc/mesures/audit_lecteur_v2.jugements.tsv`)

- **40 faits du lecteur V2 tirés au sort hors de 2Wiki** (au-dessus de leur seuil, avant les filtres de la règle) : **28 justes (70 %)**
  — wikidata-test 16 / 20, MuSiQue 12 / 20. **La cible de 90 % n'est pas tenue.** Les 12 faux : un pays de diffusion pris pour l'origine
  (« broadcast in … Bulgaria »), un personnage pris pour un acteur (Peter Pan dans Hook), un genre pris pour une distinction (« rock band
  Green Day »), le mari d'une autre (Douglas Fairbanks pour Sam De Grasse), le mauvais label, « American » pris pour un lieu, un fait vrai
  que le paragraphe ne dit pas (Roosevelt Island dans Manhattan), deux nombres coupés (« 46,644 » lu 644, « March 24 » lu 24), une ligne
  de catégories d'un article court lu entier, deux sujets faux (la commission pour le député, Kosovo pays de la Voïvodine).
- **La pollution de la base musique-dev** (bases au commit 512f26d), 30 événements `direct{…}` tirés au sort par base : témoin **8 / 30 justes**, V2 union 8 / 30,
  **V2 sans le lecteur par phrase 20 / 30** ; la base V2 union a 8 497 événements `direct`, la base sans lecteur par phrase 2 083. 30
  `parent{…}` de la base V2 union : 11 justes, 18 faux, 1 incertain (§8.9 : 11 / 29). Les faux de l'union sont ceux du lecteur par phrase
  (« direct{agent: rosetta, patient: matt lanter} » pour une distribution, « parent{enfant: zhen zhen, pere: su lin} » pour deux pandas
  frères et sœurs).

### 8.16.7 — La décision (règle donnée : changer le défaut si 2Wiki ne régresse pas — juste et lu ≥ 26 626, faux ≤ 687 — et si wikidata-test gagne)

- **Le défaut de l'ingestion devient le lecteur V2, en union** : 2Wiki juste et lu 26 966, faux 586 ; wikidata-test gagne sur toutes les
  familles. `regles/lecteur_paragraphe.dossier_des_predictions` lit `lecteur_paragraphe_v2/` quand la passe V2 a été faite pour la source,
  sinon `lecteur_paragraphe/` (2wiki-tout, wikipedia n'ont pas encore de passe V2) ; `CORTEX_LECTEUR_PARAGRAPHE_DOSSIER=lecteur_paragraphe`
  redonne le témoin V1. La passe prend le modèle V2 par défaut. Les bases canoniques `2wiki-contextes.rkyv`, `musique-dev.rkyv`,
  `wikidata-test.rkyv` sont reconstruites ainsi (= les bases `.v2.rkyv`) ; les précédentes sont gardées en `.avant-v2.rkyv`, les
  témoins V1 au même code en `.temoin.rkyv`.
- **Le lecteur par phrase dans l'union** (proposé, pas décidé) : le retirer (mode paragraphe) divise par deux les faits à plusieurs valeurs
  de 2Wiki (7 228 → 3 866), fait passer `direct` de 8 à 20 justes sur 30 hors de 2Wiki, et l'écrit faux de 586 à 533 ; il coûte 570 faits
  écrits justes sur 2Wiki et 307 « juste et lu » (26 966 → 26 659 : au-dessus du seuil de la règle, 26 626, mais sous le témoin au même
  code, 26 679 ; country of citizenship −87, director −88, educated at −16, inception −15). À retirer quand ces relations sont reprises par le V2 ; d'ici là l'union reste, parce que la règle de décision
  porte sur 2Wiki.

### 8.16.8 — Ouvert

- La précision des faits du V2 hors corrigé (70 % lus) : des négatifs du sujet plus sûrs que les négatifs faibles (le jeu V2 n'en a pas
  de gardés) ; le tokeniseur coupe « 46,644 » ; un article court est encore lu entier, catégories comprises ; founded by et producer
  restent sous le V1 sur 2Wiki.
- 2wiki-tout et wikipedia : la passe V2 n'est pas faite ; tant qu'elle manque, la règle lit les prédictions V1 de ces sources.
- Le banc de MuSiQue n'a pas l'option `--relations-v2` (ses relations hors des 26 restent jugées « relié non typé »).
- Le calage compte pour 0,1 faux un négatif faible au-dessus du seuil, d'après 31 lus ; à vérifier relation par relation.

## 8.17 — Mesures honnêtes : le « dit » jugé des deux côtés, le chiffre brut d'abord, le lecteur V2 sans filtre, la part du banc (27 octobre 2026 ; état : **fait**, mesure seulement)

**De quoi on parle.** L'utilisateur a relevé que le score d'ingestion « exact » du §8.15 (96,8 % = 28 559 / 29 502) était calculé par un
filtre asymétrique : le jugement « le paragraphe dit-il ce fait ? » n'avait été posé que sur les faits que la base n'a pas (« non écrit »).
Un « non écrit » dont la phrase ne dit pas le fait sortait du dénominateur ; un « écrit juste » dont la phrase ne dit pas le fait restait
au numérateur (exemple du problème : le paragraphe cite « Warsaw » sans dire « né à », une règle écrit `lieu_naissance: warsaw`, la preuve
de 2Wiki dit Warsaw → compté juste et dit). Les « écrit faux » comptaient tous comme dits. Quatre mesures décidées par l'utilisateur ; aucune
base n'est reconstruite, l'ingestion n'est pas touchée. Code : `poc/mesures/echantillon_dits.py`, `echantillon_filtre_v2.py`,
`banc_extracteur.py`, `tableau.py`, `ingestion/entrainer_lecteur_paragraphe.py` ; tests `poc/tests/test_mesures_honnetes.py` (9).

### 8.17.1 — Le score d'ingestion symétrique (fait)

- **Le tirage.** 300 « écrit juste » et 100 « écrit faux » tirés au hasard (graine 27, `random.Random(27)` puis 28) parmi les verdicts du banc
  sur la base canonique `2wiki-contextes.rkyv` (verdicts identiques à `banc_extracteur.canonique8` fait pour fait). Chaque fiche a été lue :
  la phrase porteuse, son paragraphe, le paragraphe du sujet, et le contexte entier quand le banc ne trouvait pas de phrase (7 justes sur
  300 : « Philip I of Nassau-Wiesbaden » écrit « …-Idstein » dans le texte). Jugements : `poc/mesures/echantillon_dits.jugements.tsv`
  (une ligne par fait, avec le texte qui le dit). `dit` suit la règle du §8.15 (oui / partiel / non) ; `origine` dit d'où vient la valeur.
- **Ce qu'on a lu.** Écrit juste : dit oui 286 (95,3 %, Wilson 92,3–97,2 %), partiel 13, non 1 ; origine : lecture 289, inférence 8
  (« English filmmaker » pour British, « Canadian-born » pour Canadian), **chance 3** — « Seconds » écrit `compose{agent: bono}` quand le
  paragraphe dit seulement que Bono chante (non dit) ; Bud Roper, père « elmo roper inc. » (l'entreprise, juste au banc par la graphie) ;
  « Aldri annet enn bråk … edited by Edith Carlmar » écrit réalisatrice. Écrit faux : dit oui 51, partiel 22, **non 27** ; la valeur écrite
  est vraiment fausse 53 fois (Imaad Shah : mère « naseeruddin shah », son père), **la même entité sous un autre nom ou plus précise 23 fois**
  (Mapy Cortés écrite « maría del pilar cordero », Billie Eilish née à « highland park » de Los Angeles : défaut du banc), une autre valeur
  vraie 13 fois (« So Much Love » interprétée par Ben E King), et **la preuve de 2Wiki est fausse 11 fois** (Glenn Tryon : « born in
  Juliaetta, Idaho », 2Wiki dit Orlando, la base suit le texte).
- **La formule.** J = 28 559 écrit juste, F = 586 écrit faux, NE = 357 « non écrit » jugés oui (276 partiels, 133 jamais jugés).
  Faits dits = J × (part des justes dits) + F × (part des faux dits) + NE ; numérateur = J × (part des justes dits ET d'origine autre que
  chance). Intervalle à 95 % : les parts tirées 20 000 fois dans leur loi de Jeffreys.

| score (base canonique du 27 octobre) | numérateur / dénominateur | valeur |
|---|---|---|
| **brut** : écrit juste / faits de preuve | 28 559 / 31 120 | **91,8 %** |
| strict : juste et lu / faits de preuve | 26 966 / 31 120 | 86,7 % |
| asymétrique §8.15, dits clairement | 28 559 / 29 502 | 96,8 % |
| **symétrique, dits clairement** | 27 131 / 27 882 | **97,3 %** [96,0 ; 97,7] |
| asymétrique §8.15, avec partiels | 28 559 / 29 778 | 95,9 % |
| **symétrique, avec partiels** | 28 273 / 29 525 | **95,8 %** [94,3 ; 96,3] |
| symétrique, borne basse (133 non jugés comptés dits) | | 96,8 % / 95,3 % |
| vraie précision : (juste ET dit ET lu) / faits écrits (juste + faux) | 27 131 / 29 145 ; avec partiels 28 273 / 29 145 | 93,1 % [90,0 ; 95,0] ; 97,0 % [95,1 ; 97,7] |

- **Ce que ça dit.** Le filtre asymétrique n'a pas gonflé ce score-là : il retirait du numérateur des « écrit juste » mal dits (14 sur 300),
  mais il comptait dits tous les « écrit faux », dont 27 sur 100 ne le sont pas (souvent parce que la preuve de 2Wiki est fausse). Les deux
  erreurs se compensent : symétrique avec partiels 95,8 % contre 95,9 %. Le chiffre brut reste 91,8 % ; la cible « 95 % des faits dits »
  tient avec partiels sur le point estimé, pas sur la borne basse de l'intervalle (94,3 %).

### 8.17.2 — Le chiffre brut d'abord (fait)

- `banc_extracteur.py` : le `.txt` commence par « BRUT (le premier chiffre) : écrit juste 28,559 / 31,120 faits de preuve = 91.8% », puis
  le strict, puis les scores rapportés aux faits dits, chacun avec son numérateur et son dénominateur (`tete_des_chiffres`) ; le `.json`
  commence par le bloc `brut` ; `--echantillon-dits` (par défaut le `.tsv` ci-dessus) ajoute le bloc `ingestion_symetrique`. Rapport :
  `poc/data/mesures/banc_extracteur.canonique8-sym.*`.
- `tableau.py --afficher` : les colonnes sont, dans l'ordre, la cause (8.17.4), `brut (juste/faits)` (« 28559/31120 91.8% »), `lu✓`,
  `ingé.asym/dits` (« 96.8%/29502 »), `ingé.sym/dits` (« 97.3%/27882 »), puis couverture, compose, marcheur.

### 8.17.3 — Le lecteur V2 sans filtre (fait)

- **De quoi on parle.** Le F1 du lecteur V2 sur le test du jeu V2 (0,839, §8.16.4) ne compte que les faits gardés par `garde_par_filtre`
  (§8.12.3) : 170 364 faits sur 72 085 paragraphes. Sans filtre, tous les faits alignés comptent : 246 405 faits sur 88 620 paragraphes
  (`entrainer_lecteur_paragraphe.py --mesurer-v2 --jeux test,test-sans-filtre --sortie-mesures …`, `corrige_v2(filtre=False)` ; résultat
  `poc/data/modeles/lecteur_paragraphe_v2.sans-filtre.mesures.*`).
- **Les chiffres.** 100 relations : filtré F1 0,839 (P 0,876, R 0,804), **sans filtre F1 0,729 (P 0,875, R 0,625)** ; les 26 relations du V1 :
  0,899 → **0,803** (P 0,913, R 0,885 → 0,716). Le lecteur trouve 17 175 des 76 041 faits retirés (22,6 %). Par relation, la chute est la
  plus forte où le filtre retire le plus : place of death 0,876 → 0,478, shares border with 0,667 → 0,249, languages spoken 0,425 → 0,060,
  country 0,946 → 0,789, country of origin 0,903 → 0,684 ; presque nulle sur les dates (date of birth 0,981 → 0,978).
- **Les retirés lus** (`echantillon_filtre_v2.py`, graine 27, 100 parmi 76 041, `poc/mesures/filtre_v2.jugements.tsv`) : **dit 43**
  [Wilson 33,7 ; 52,8 %], **partiel 23**, **bruit 34** [25,5 ; 43,7 %]. Dits que le filtre a retirés : la parenthèse biographique sans
  « died » (« (28 March 1908 in Oldendorf – 4 August 1985 in East Berlin) »), le sujet nommé autrement que le titre (« De Jesús was born …
  in Santa Cruz, Manila » dans l'article Huseng Batute ; « The 1964 Soviet Chess Championship was the 32nd edition of USSR Chess
  Championship »), les chaînes de lieux entre tiers (« in the district of Gros-de-Vaud in the canton of Vaud in Switzerland »). Bruit :
  une nationalité alignée sur une langue (« an English footballer » → languages spoken English), « from the Solomon Islands » pour un lieu
  de mort, un wikitexte de taxobox. **Le filtre a donc retiré une majorité de faits que la phrase dit (66 % au moins à moitié)** : le
  0,839 est mesuré sur les formulations faciles ; le 0,729 compte comme manqués environ un tiers de faits retirés qui sont du bruit. Sur
  les faits retirés que la phrase dit au moins à moitié (≈ 50 000), le lecteur en trouve au plus 34 %.

### 8.17.4 — La part du banc et la part de la base dans le journal (fait)

- **De quoi on parle.** Une ligne du journal (`poc/data/mesures/journal.jsonl`) peut monter parce que la base a changé ou parce que le banc
  a été corrigé. Chaque ligne porte maintenant `cause` : « base » (même code de banc), « banc » (même base), « mêlé » (les deux),
  « identique ». Calculée par empreintes (`empreintes.base` : le contenu du `.rkyv` ; `empreintes.banc` : le contenu des fichiers
  `CODE_DU_BANC`, jugements compris) contre la dernière ligne de la même base ; `--cause` la force.
- **Les lignes passées** (`CAUSES_DU_JOURNAL`, `tableau.py --completer`) : établies en rejouant le banc de chaque commit (`git archive`) et le
  banc actuel sur les bases gardées dans `poc/data/takalaya/` (25 bancs). Les bases identifiées : e4ca1fd = `coref2`, canonique3 =
  `cle-temoin`, canonique4 = `cle`, canonique5 = `lp-union`, canonique6 = `non-ecrit`, canonique7 = `ingestion95`.

| vague (ligne du journal) | cause | part du banc (même base) | part de la base |
|---|---|---|---|
| 5021fb0 canonique (72,7 → 87,6 % écrit juste) | mêlé | écrit juste +152, faux −298 (bancs 7dc9d6c + 723e64c rejoués sur `coref2`) | écrit juste +4 482 |
| ca7063d banc strict | banc | le verdict « juste et lu » est créé | 0 |
| 3e88e7d canonique3 | base | 0 | juste +39, juste et lu +491 |
| 3743535 clé d'article | mêlé | 0 sur l'ancienne base ; +24 juste / +271 lu sur la nouvelle | −3 / +261 (banc nouveau) ou −27 / −10 (banc ancien) |
| 5966dbc lecteur au paragraphe | base | 0 | juste +878, juste et lu +1 362 |
| 0dee32a homonymes (81,3 → 84,5 % juste et lu) | mêlé | **juste et lu +887** (+18 juste) sur la base canonique5 ; +960 dans l'autre ordre | +100 (−22 juste) ; +27 dans l'autre ordre |
| 67820dc canonique6 | base | 0 | juste +171, juste et lu +332 |
| 8cf0d7e / 6907193 métiers, ingestion 95 | base | 0 (le banc actuel redonne la canonique6 à l'identique) | juste +63, juste et lu +53 |
| **667f75a / cb6e27f lecteur V2 (la dernière vague)** | **base** | **0** (le banc actuel redonne canonique7 et canonique8 fait pour fait) | **juste +165, juste et lu +287, ingé. 96,1 → 96,8 %** |

- **Au total**, du verdict strict (ca7063d, juste et lu 23 193 = 74,5 %) à la canonique du 27 octobre (26 966 = 86,7 %) : +3 773 faits juste et
  lu, dont **887 à 1 231 viennent de corrections du banc** (homonymes, clé d'article ; 24 à 33 %) et 2 542 à 2 886 de la base. Avec le banc
  actuel sur toutes les bases (même mesure partout), canonique3 → canonique8 : juste et lu 24 453 → 26 966 (+2 513, la base seule), écrit
  juste 27 312 → 28 559 (+1 247). L'écrit juste depuis le 26 octobre au matin (e4ca1fd, 22 615) : +5 944, dont environ +170 à +190 par le
  banc.

### 8.17.5 — Ouvert

- Les 133 « non écrit » jamais jugés de la canonique (la borne basse 96,8 / 95,3 % les compte dits) ; le banc ne relie pas une valeur plus
  précise ou renommée à la preuve (23 « écrit faux » sur 100 sont la même entité : les compter justes donnerait 97,7 % / 96,2 %).
- Un seul lecteur (l'assistant) a posé les 500 jugements ; un second lecteur sur 50 d'entre eux mesurerait l'accord.
- Le jeu V2 : le filtre retire 43 % de faits dits ; un filtre qui ne retire que le bruit (les nationalités alignées sur des langues, les
  lieux sans verbe de naissance ou de mort hors parenthèse) donnerait un test ni facile ni bruité.
