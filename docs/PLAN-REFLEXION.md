# PLAN-REFLEXION — le modèle qui réfléchit dans takalaya

Validé par l'utilisateur le 28 octobre 2026 (« on valide ça »). Ce document fixe le diagnostic du modèle d'interaction actuel, la cible, et
les quatre plans d'action, chacun avec son test de fin. Il complète `docs/PLAN-AGENT.md` (§8.4 : les décisions sur la polyvalence ; §9 :
le modèle d'interaction ; §10 : l'analyseur Python). États : `✅` décidé / fait, `🟡` proposé, `⬜` ouvert.

# 1. Les décisions du 28 octobre 2026 `✅`

1. **Le chantier du code en monde B est lancé** (PLAN-AGENT §8.4) : règle de rendu par type, commits rejoués en opérations, la vue des
   nœuds et les opérations `<op>` en texte, les exécuteurs (tests, trace des types) qui écrivent des faits. Étapes 1 à 4, processeur seul.
2. **L'optimisation côté Python est lancée** (audit `docs/recherche/audit-optimisation.md`, points 1, 2, 3, 9, 10) ; règle : la base
   produite reste identique octet pour octet, le banc redonne 28 559 « écrit juste ».
3. **Les égalités du modèle d'interaction : monde B.** Une égalité = `follow` rend plusieurs valeurs au même compte le plus haut (1 008
   questions du dev). Monde B : départager **seulement par la nature des valeurs**, refuser sinon. « Julian Richards (1) ; Fangoria (1) »
   pour une question qui attend une personne → Fangoria est un magazine → Julian Richards. « China (1) ; Eastern Jin Dynasty (1) » pour un
   pays → deux pays → refus. Lancé avec l'optimisation du décodage du modèle.
4. **Les quatre plans ci-dessous (§4 à §7) et leur ordre (§8).**

# 2. Le diagnostic : le modèle d'interaction actuel n'est pas conçu pour takalaya `✅`

## 2.1 — Ce qu'il est

Un petit modèle de langue classique : transformeur décodeur, 8 couches, largeur 512, vocabulaire BPE 16 000, 33,4 M de paramètres
(`poc/intellect/interaction_modele.py`, `poc/data/modeles/interaction.pt`). La taille a été choisie à vue (≤ 50 M), pas mesurée sur la
tâche. Fenêtre : 640 jetons (`LONGUEUR_MAX`).

Les seules adaptations à takalaya : le protocole `<q>` / `<r>` (le modèle écrit une requête en texte, `requetes.py` l'exécute et insère la
réponse) ; la perte masquée sur `<r>` (il n'apprend aucun fait : éditabilité 98 / 100) ; les ids découpés chiffre par chiffre pour être
recopiés (`#98144` = 6 jetons).

## 2.2 — Ce que ça implique

- **Un nœud n'est qu'une suite de chiffres** : le modèle ne connaît ni son type, ni son calque, ni ses parties.
- **Il ne choisit pas parmi ce que takalaya offre** : il recopie chiffres et noms de relation (48 requêtes mal formées sur 53 950).
- **Il ne voit pas takalaya** : `follow` passe par une table figée d'une trentaine de relations de 2Wiki
  (`mesures.banc_extracteur.RELATIONS_TAKALAYA` : `director` → `direct{patient, agent}`) ; aucun autre lien de la base n'est suivable.
- Réflexion et génération sont un seul réseau (décision du 27 octobre), mais par un seul flux de texte, pas par un couplage pensé.

## 2.3 — Les cinq questions de l'utilisateur, et les réponses

1. **Travaille-t-il sa réponse dans un calque ?** Non : tout est dans sa fenêtre de texte ; rien n'est écrit dans takalaya, il ne fait que
   lire.
2. **Le contexte est-il sauvé dans un calque ?** Non : au second tour d'un dialogue, il relit le premier dans sa fenêtre ; au-delà de 640
   jetons, le début est perdu. La V3 sait ranger une conversation dans une version (test T11.16, Paule / Paulette) ; il ne s'en sert pas.
3. **Travaille-t-il sur plusieurs calques en sachant lequel est quoi ?** Non : une seule base, l'ancien module (sans calques), aucune
   provenance dans les résultats.
4. **Boucle-t-il ?** Oui, mais sur un rail : 4,29 requêtes par question en moyenne, chaque résultat revient avant la suivante ; il imite une
   politique écrite à la main au chemin fixe (résoudre, suivre une ou deux relations, comparer) : il ne cherche pas de faits annexes, ne
   vérifie pas, n'essaie pas d'autre piste, ne revient pas en arrière.
5. **Itère-t-il récursivement ?** Non : pas de sous-problème, pas d'écriture dans une version, donc aucun retour sur ce qu'il modifie
   (règle violée, compilation, tests). Pour le code, c'est le manque le plus grave.

# 3. La cible : la réflexion a lieu DANS takalaya `✅`

Aujourd'hui le modèle réfléchit comme un LLM, dans sa fenêtre, et takalaya est un annuaire. La cible est l'inverse :

- la tâche est un **calque** ; chaque essai est une **version** de ce calque ; chaque résultat est un **fait** écrit dans la version ;
  chaque sous-problème est un **sous-calque** ;
- le réseau est le **pilote** : il voit l'état que takalaya lui présente, choisit l'action suivante parmi celles que les règles du schéma
  permettent, lit le retour ;
- sa fenêtre reste petite pendant que la réflexion, rangée dans la base, n'a pas de borne.

# 4. Plan 1 — optimiser le système au maximum `✅`

Source : `docs/recherche/audit-optimisation.md`. Le pont Python ↔ Rust n'est pas le goulot (0,3 à 0,6 µs par appel, 3 à 4 % du temps).

## 4.1 — Déjà lancé `✅`
- Python : spaCy par lots + cache des lemmes (fait, 2c097aa), `carriere.py` (fait, 491a8eb), un seul tour de la passe des lecteurs,
  ingestion sur 80 fils par tâches d'environ 1 000 documents, lecteur V2 par lots.
- Modèle : la boucle de décodage (fait, 78c0f78 : cache alloué une fois).

## 4.2 — takalaya `✅` lancé le 28 octobre dans un arbre de travail git séparé (`/home/zyx/Documents/takalaya-opti`, branche `opti`, rebasée sur `main` avant chaque push), pour ne pas attendre le chantier du code ; `lib.rs` et `python.rs` en dernier, après le push du chantier du code
1. Geler les tables Large avant la sauvegarde (`memory/adj.rs:187` ; la tranche `origine` de `direct` : 394 µs → 0,5 µs ; fichier −8,5 %).
2. `save` qui écrit directement sur le disque, `load` sans copie (~9 Go de plus au pic sur une part de Wikipédia).
3. La nuit avec les k meilleurs candidats (aujourd'hui 14 555 par notion, 48 Go sur 2Wiki).
4. `closests(k)`, `sources_all(limite)`.
5. La lecture à travers les calques par fusion de tableaux triés (13,1 ms contre 1,47 ms sur la base seule pour un moyeu).
6. Relâcher le GIL pendant `load`, `save`, `night`, `sleep` ; `[profile.release]` (LTO, codegen-units = 1 : 3 à 8 %).
7. Des tests de performance sur des bases réelles, avec moyeux (les actuels ne voient aucun des défauts trouvés).

## 4.3 — La bascule V3, une seule fois `🟡`
Installer le module V3 dans le `.venv`, reconstruire `2wiki-contextes` et `2wiki-tout`, passer les cinq programmes à `Archive.open`
(`requetes.py`, `compose.py`, `marcheur.py`, `banc_extracteur.py`, `interaction_trajectoires.py`), refaire banc, trajectoires, modèle.

## 4.4 — Nouveau, imposé par les plans 3 et 4 `🟡`
Un **budget par pas de réflexion** (une action du modèle + son exécution dans takalaya + les vérifications), parce que la réflexion
récursive multiplie les pas.

## 4.4 bis — L'entraînement et l'exécution du modèle `✅` (priorité rappelée par l'utilisateur le 28 octobre : « diviser par deux le temps
de run du modèle et de takalaya, et donc d'entraînement »)
- Avant tout réentraînement : D7 (couche de sortie sur les seuls jetons comptés, ~13 % du calcul), D8 (`is_causal` pour le noyau flash,
  `torch.compile`, ×1,2 à ×1,4 estimé), D5 (graphe de décodage enregistré, ×2 à ×3 sur le pas estimé), D9 (arrêt anticipé), emballage
  des séquences si le remplissage gaspille. Cible : débit d'entraînement ×2, évaluation du dev ÷ 4 ou mieux, perte et sorties inchangées.
  Point de départ mesuré : 158 000 à 176 000 jetons/s, rendement de la carte 40 à 50 % ; dev en 272 s.
- Le gain le plus gros attendu est dans le nombre de jetons, pas dans les noyaux : un id coûte 6 jetons, un nom de relation plusieurs ;
  le plan 4 (nœud = pointeur, action choisie dans une liste) raccourcit chaque trajectoire. À mesurer par le prototype : jetons par question.

## 4.5 — Fini quand
- base identique octet pour octet (`cmp`), banc 28 559, mêmes réponses sur le dev ;
- Wikipédia anglais ingéré en 8 à 10 h (aujourd'hui ~50 h, estimé) ;
- un pas de réflexion coûte moins de 5 ms hors exécution des tests (cible proposée, à confirmer par la mesure).

# 5. Plan 2 — plusieurs calques, utilisés intelligemment `✅`

1. La bascule V3 (§4.3), préalable.
2. **Un calque par conversation**, un sous-calque par tour : ce que l'utilisateur affirme (« ma sœur s'appelle Paule ») et les résultats des
   calculs y sont des faits (PLAN-AGENT §8.4 point 4).
3. **Un calque par tâche** ; chaque hypothèse est une version, gardée ou rembobinée.
4. **Chaque nœud rendu porte son chemin de calque** : `#42374 [poc › ingestion › dates.py › est_date] fonction` ; les requêtes prennent une
   portée : `in #calque`.
5. **Des requêtes génériques pour tout schéma**, à la place de la table figée de 2Wiki : `members`, `parts`, `path`, `callers`,
   `resolve … in`, `rules_of`, `type_of`.

**Fini quand** : (a) questions qui croisent deux calques réussies (ex. « quel test couvre la fonction qui lit `FORME_DATE` ? » : calque
du code + calque des résultats de tests) ; (b) après 20 tours de conversation (bien au-delà de 640 jetons), un fait dit au tour 1 est
retrouvé en le relisant dans le calque ; (c) provenance juste à 100 % sur 100 réponses lues.

# 6. Plan 3 — la réflexion récursive avec takalaya `✅`

## 6.1 — La boucle
Le modèle écrit une action → takalaya l'exécute dans la version de la tâche → les vérifications reviennent comme faits (règles du schéma,
rendu, compilation, tests) → le modèle continue.

## 6.2 — Les actions à ajouter
- `ouvrir sous-tâche <but>` : un sous-calque où se résout le sous-problème ; `rendre <résultat>` écrit un seul fait dans la tâche
  parente — c'est la récursion ;
- `essayer` / `rembobiner` : revenir en arrière ;
- `lancer tests` ;
- une borne de profondeur et de nombre de pas : la boucle reste déterministe.

## 6.3 — Ce que voit la fenêtre
Le but, la vue du nœud en cours, les k derniers retours, un fait-résumé par sous-tâche terminée — pas tout l'historique.

## 6.4 — Les données
Trajectoires récursives produites par des solveurs écrits à la main sur des tâches fabriquées : « renommer `n` partout où il est lu » ;
« ajouter un paramètre à `est_date` et mettre à jour chaque appelant » (une sous-tâche par appelant) ; tâches à erreur injectée (lire
l'échec d'un test, corriger). Plus les commits rejoués en opérations avec le retour des tests. Puis renforcement, récompense : les tests
passent.

## 6.5 — Fini quand
(a) « mettre à jour N appelants » : le taux de réussite tient de N = 1 à N = 30 (la récursion tient) ; (b) tâches à erreur injectée :
part corrigée après lecture de l'échec ; (c) la fenêtre ne déborde jamais, quelle que soit la longueur de la tâche.

# 7. Plan 4 — un modèle fait pour takalaya `✅`

1. **Un nœud est un pointeur, pas des chiffres** : le modèle reçoit chaque nœud comme un vecteur calculé depuis takalaya (type, nom, rôle,
   calque) et désigne un nœud en pointant parmi ceux présents. Un id invalide est impossible par construction.
2. **takalaya dit ce qui est permis à chaque pas** : les règles-nœuds (D79–D86 : rôles acceptés par un type, contenu permis d'un calque,
   noms visibles par la portée) produisent la liste des actions autorisées ; le modèle ne choisit que là-dedans. Les règles de takalaya
   deviennent la grammaire du modèle.
3. **Un seul réseau, trois sorties** : choisir l'action (liste fermée), pointer un nœud, écrire du texte (seulement les noms et la phrase
   finale).
4. **La taille se mesure** : le modèle ne stocke aucun savoir, sa taille dépend de la difficulté des choix ; courbe 5 / 15 / 33 / 50 M sur
   les mêmes tâches, on garde le point où elle s'aplatit.
5. **Entraînement** : imitation des solveurs du plan 3, puis renforcement avec la récompense de takalaya (réponse juste, tests verts, règles
   respectées), peu cher parce que takalaya exécute en microsecondes.

**Fini quand** : sur le même dev de 2Wiki, au moins les 66,2 % actuels avec moins de paramètres et moins de jetons ; 0 action mal formée
par construction ; sur les tâches de code du plan 3, mieux que le modèle texte actuel.

# 8. L'ordre `✅`

1. Plan 1 (en cours), puis la bascule V3.
2. Plan 2 (demande la bascule).
3. Plans 3 et 4 construits ensemble : l'architecture du plan 4 est faite pour la boucle du plan 3 ; le chantier du code en monde B en est la
   première application, et ses étapes 1 à 4 (rendu par type, commits en opérations, vue des nœuds et `<op>`, exécuteurs en faits) leur
   servent directement.

# 9. Plan 4, prototype : le pilote sur 2Wiki (28 octobre 2026) `✅` fait · mesures en §9.5

Réalisé par l'assistant (sous-agent), sur la tâche déjà mesurée (le dev de 2Wiki), pour comparer au modèle d'interaction actuel (v3,
PLAN-AGENT §9). Code neuf seulement : `poc/pilote/` (`etat.py`, `jetons.py`, `demonstrations.py`, `modele.py`, `entrainer.py`,
`pilote.py`, `mesurer.py`) ; tests `poc/tests/test_pilote_etat.py`, `test_pilote_demonstrations.py`, `test_pilote_modele.py` (10 tests).
Modèles `poc/data/modeles/pilote-<taille>.pt` ; démonstrations `poc/data/jeux/pilote/v2/` ; mesures `poc/data/mesures/pilote.*`. Le
journal complet du travail : `docs/rapports-agents/2026-10-28-plan4-prototype-pilote.md`.

## 9.1 — De quoi on parle `✅`

**Le pilote** est un réseau qui répond à une question en CHOISISSANT des actions dans une liste que takalaya calcule, au lieu d'écrire des
requêtes en texte. Comparaison sur une question réelle du dev (« Who is the mother of the director of film Polish-Russian War (Film)? ») :

- le modèle actuel écrit, jeton par jeton, `follow #57 mother` — six jetons pour l'id (`#`, `5`, `7`…), un nom de relation recopié ; il
  peut écrire `#58` (un id jamais lu, rejeté par l'exécuteur) ou `mothr` ;
- le pilote voit trois nœuds présentés par takalaya — slot 0 « Polish-Russian War » (venu de `resolve`), slot 1 « Xawery Żuławski » (venu de
  `follow director` depuis le slot 0, compte 3), et pour le slot 1 une liste de SORTIES, une par relation qu'il a réellement dans la base
  (mother, father, date of birth, place of birth…) ; il choisit « follow », puis « slot 1 », puis la sortie « mother ». Il n'existe aucun
  moyen d'exprimer `#58` ou une relation que le nœud n'a pas.

Les mêmes cinq appels que le modèle actuel (`resolve`, `follow`, `compare`, `same`, `duration`, exécutés par `requetes.Executeur` : mêmes
valeurs, mêmes comptes, mêmes graphies), plus `answer` et `refuse`.

## 9.2 — Ce que takalaya présente et permet `✅` (`etat.py`)

**L'état présenté au réseau** est une suite d'ÉLÉMENTS, pas un texte :
1. les jetons de la question (BPE de 6 000 entrées, la ponctuation isolée pour qu'un intervalle de jetons se relise exactement) ;
2. les 28 relations que l'exécuteur sait suivre, chacune par son descriptif en jetons (« date of birth : naissance bear moment » — le nom et
   les rôles de takalaya qui la portent) ; aucune relation n'a de paramètre propre : une relation nouvelle est un élément de plus ;
3. pour chaque action faite : un élément d'historique (sa sorte, la relation, ses arguments, la décision rendue : « < », « yes », « vide »)
   et les nœuds rendus — chacun un vecteur calculé depuis takalaya : nature (entité, date, durée), nom (moyenne des jetons), relation et
   action d'arrivée, rang dans le résultat, compte (8 tranches), égalité avec le premier, son slot, le slot de son parent ;
4. pour chaque nœud, **une SORTIE par relation qu'il a dans la base** ;
5. un élément de décision par pas, puis la phrase en cours.

**Les actions permises** (`Etat.permis`), calculées à chaque pas : `follow` d'un nœud présent vers l'une de ses sorties (pas déjà suivie) ;
`compare` de deux dates ou de deux durées ; `same` de deux entités (deux slots du même nœud compris : deux chaînes qui finissent sur
« Germany ») ; `duration` de deux dates ; `resolve` d'un intervalle d'au plus 48 jetons de la question ; `answer` après au moins une action ;
`refuse` toujours ; au-delà de 12 actions (le budget du §4.4), seulement `answer` et `refuse`.

**Les relations disponibles d'un nœud** = celles pour lesquelles `Executeur.suivre` rend au moins une valeur (mêmes règles : graphies
`alias` / `dans`, repli `precise` / `generalise`, rôles stricts). Par 28 appels de `suivre`, 80 ms par nœud sur `2wiki-tout` (18 h pour le
train) ; `Disponibles.calculer` rend la même chose en un passage sur les liens et les occurrences du nœud, 4 ms (identique sur 405 nœuds du
train et sur tous les nœuds de la base des tests). Un nœud du train a typiquement 6 à 18 relations disponibles sur 28.

**Ce que le masque n'est pas encore** : la liste des 28 relations reste la table de 2Wiki (`RELATIONS_TAKALAYA`) ; seule leur présence
est lue dans la base. Les requêtes génériques du plan 2 (`members`, `parts`, `rules_of`…) et les règles-nœuds D79–D86 n'entrent pas dans ce
prototype (base sans calques : la bascule V3 n'est pas faite).

## 9.3 — Le réseau `✅` (`modele.py`)

Un transformeur (normalisation avant chaque bloc, positions apprises pour la question et la phrase), **trois sorties** lues sur l'élément de
décision du pas : (1) la sorte, parmi 7, masquée ; (2) le pointeur — le premier nœud, puis le second sachant le premier, puis la sortie du
nœud choisi, ou l'intervalle de la question (début puis fin) — chaque fois masqué ; (3) la phrase : à chaque position, un jeton du
vocabulaire OU un nœud présent (recopier « Xawery Żuławski » = un choix ; ses lettres viennent de takalaya au rendu).

**L'attention par pas** : chaque élément porte le pas où il est né et ne voit que les éléments nés au plus tard au même pas ; une trajectoire
entière s'entraîne en un passage sans qu'une décision voie l'avenir (test `test_pas_d_avenir`). La phrase est causale, avec cache des clés et
valeurs à l'inférence (même sortie que sans cache, test).

## 9.4 — Les démonstrations et la couverture du masque `✅` (`demonstrations.py`)

Les trajectoires de référence du modèle actuel (la politique écrite, `interaction_trajectoires.py` : train sur `2wiki-tout`, aucune question
du dev) rejouées sur la base et traduites en actions pointées. **Couverture** (une action de la référence est-elle dans ce que takalaya
permet à ce pas ?) :

| | pas de référence | dans le masque | hors du masque : résultat vide ou erreur (sautés) | hors du masque, autre (trou) |
|---|---|---|---|---|
| train (167 078 trajectoires) | 722 528 | 703 924 (97,4 %) | 18 599 | 5 pas, 5 trajectoires perdues (99,999 % hors sautés) |
| dev (12 508) | 53 795 | 51 594 (95,9 %) | 2 201 | 0 (100,0 % hors sautés) |

Les pas sautés sont, par construction, ceux que le masque interdit d'avance : la référence essaie `follow` d'une relation sur le premier
candidat et reçoit `none` (17 173 au train), ou une relation que l'exécuteur ne porte pas (« presenter », 106) ; le pilote apprend à pointer
directement le candidat qui a la relation, ou à refuser. Le seul trou trouvé était le mien : un `resolve` limité à 24 jetons (99 titres plus
longs : « Una Prostituta Al Servizio Del Pubblico E In Regola Con Le Leggi Dello Stato ») — limite portée à 48.

**Le plafond de l'imitation** (la politique rejouée en actions pointées, sa phrase rendue depuis les pointeurs, même juge) : dev exact
8 386 (66,7 %), exact sur chemin 98,2 %, refus 3 173 / 0 — la politique écrite en texte fait 8 398 (66,8 %).

## 9.5 — Les mesures `✅`

Même dev entier (12 576 questions), même base canonique, même juge (`interaction_mesurer.juger` / `resumer`), même oracle
(`dev.oracle.jsonl.gz`, monde A des égalités) que le modèle actuel v3 (PLAN-AGENT §9.6). Pilote = `pilote-5m.pt` (version 2, avec sorties).

| dev entier (12 576) | modèle actuel v3 | pilote 5 M |
|---|---|---|
| paramètres | 33,4 M | **6,74 M** |
| exact | 8 330 (66,2 %) | **8 365 (66,5 %)** |
| exact sur chemin (8 510) | 8 274 (97,2 %) | **8 318 (97,7 %)** |
| refus justifiés / injustifiés | 3 152 / 129 | 3 147 / **107** |
| précision quand il répond | 89,6 % | 89,7 % |
| mot hors des faits | 0,44 % | **0,10 %** |
| requêtes par question | 4,29 | 4,12 |
| requêtes ou actions mal formées | 48 | **0, par construction** |
| `dev.sachable` (8 947) exact | 7 975 (89,1 %) | **8 017 (89,6 %)** |
| test du marcheur (2 474) exact | 1 637 (66,2 %) | **1 646 (66,5 %)** |
| éditabilité (100 faits changés, sans réentraînement) | 98 / 100 | **99 / 100** |
| lu par question | 201,1 jetons | **108,0 éléments** |
| pas du réseau par question | 90,9 jetons écrits | **29,6** (5,1 décisions + 24,5 positions de phrase) |
| temps par question | 3,1 ms (après l'optimisation du décodage, 78c0f78) | 11,4 ms (carte partagée) |

Le plafond de l'imitation est 66,7 % (§9.4) : le pilote 5 M est à 21 questions de la politique qu'il imite. Le « 100e » de l'éditabilité
suit aussi la nouvelle valeur (« … whose father is Siemowit III, Duke of Masovia ») : le juge le compte « reste » parce que l'ancienne
valeur « Louis III, Count of Chiny » partage ses mots porteurs avec le père affiché « Louis IV, Count of Chiny ».

**La version 1 et pourquoi elle a été remplacée.** En version 1, les relations disponibles d'un nœud n'étaient données que par la moyenne
de leurs descriptifs dans le vecteur du nœud : dev 8 360 (66,5 %) mais précision 86,4 %, refus justifiés 2 773 seulement. Sur ses 738
conversations aux requêtes différentes de la politique, 342 étaient des « manque » où la relation demandée n'existe pas pour ce nœud (« Where
does the director of film Man At Bath work at? » : pas d'`employer` en base) et où le pilote suivait une AUTRE relation permise (`country of
citizenship`) puis répondait. La moyenne de 6 à 18 descriptifs ne laisse pas lire l'absence d'une relation précise. En version 2, chaque
relation disponible est un élément (une sortie) : l'absence d'`employer` est l'absence d'un élément ; 167 conversations aux requêtes
différentes au lieu de 738, précision 89,7 %.

**La courbe de taille** (même recette, 8 époques, lots de 128 ; « 1m », « 5m »… sont des noms de configuration, les paramètres comptent
tout, plongements compris) :

| configuration | paramètres | exact | exact sur chemin | refus j. / inj. | précision | perte de validation |
|---|---|---|---|---|---|---|
| 1m (d 128, 4 couches) | 1 894 279 | 8 368 (66,5 %) | 8 318 (97,7 %) | 3 156 / 93 | 89,7 % | 0,00391 |
| 5m (d 256, 5 couches) | 6 739 975 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 147 / 107 | 89,7 % | 0,00463 |
| 15m (d 384, 7 couches) | 17 489 671 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 146 / 104 | 89,7 % | 0,00497 |

**Ce que dit la courbe** : elle est plate dès 1,9 M — sur cette tâche, le choix d'action est assez simple pour qu'un réseau de 1,9 M imite
la politique écrite à 21 questions près. La taille n'achète rien ici ; la limite est la politique imitée (66,7 %). Les points plus petits
(0,5 M, 0,2 M) et le 33 M : §9.7.

**Les erreurs qui restent (5 M)** : 167 conversations aux requêtes différentes de la politique (12 341 / 12 508 identiques ; v3 : 12 251).
422 conversations aux mêmes requêtes et à une autre phrase, presque toutes le possessif : « Antiochus X Eusebes's » où la référence écrit
« Antiochus X Eusebes' » — la forme dépend de la dernière lettre du nom pointé, que le vecteur du nœud ne porte pas ; le juge n'est pas
touché. C'est une règle de rendu (takalaya rend le possessif d'un nœud), pas une affaire de taille.

## 9.6 — Ce que le prototype apprend pour les plans 3 et 4 `🟡` proposé

1. **Tout ce que takalaya permet doit être un élément, pas un résumé** (la leçon de la version 1, §9.5) : une relation que le nœud a est
   une sortie ; pour le code, une règle-nœud (D79–D86) qui accepte un rôle, un nom visible par la portée, un enfant permis d'un calque
   seront chacun un élément pointable. Un masque qui n'est qu'appliqué à la sortie ne suffit pas : le réseau doit VOIR ce qui est permis
   pour savoir quand rien ne convient (refuser, ou ouvrir une sous-tâche).
2. **La taille dépend des choix, pas du savoir** : 1,9 M suffit pour imiter une politique à chemin fixe sur 2Wiki. La courbe est à
   refaire sur les tâches de code du plan 3 ; rien n'indique qu'il faille partir de 33 M.
3. **Pour la récursion (plan 3), ce qui manque au pilote** :
   - les sortes `ouvrir sous-tâche`, `rendre`, `essayer`, `rembobiner`, `lancer tests` : une ligne de plus chacune dans la tête des sortes,
     et leurs arguments sont des pointeurs (un nœud de la tâche, une version) — la forme du réseau ne change pas ;
   - un état qui ne grandit pas sans borne : aujourd'hui l'état est TOUT ce qui a été lu depuis la question (108 éléments en moyenne, 13
     décisions au plus). L'attention par pas (chaque élément ne voit que ce qui est né avant lui) permet de garder les clés et valeurs d'un
     pas à l'autre (comme pour la phrase) et de remplacer une sous-tâche finie par UN élément (son fait-résumé, §6.3) ;
   - des démonstrations d'une autre forme : des solveurs écrits à la main (§6.4) ; la conversion de ce prototype (rejouer, traduire en
     pointeurs, mesurer la couverture) s'applique telle quelle.
4. **Pour les calques (plan 2, V3), ce qui manque** :
   - la liste des relations est encore la table de 2Wiki ; seule la présence d'une relation est lue dans la base. Avec la V3, les sorties
     d'un nœud viennent des règles de son type (les rôles qu'il accepte) et des requêtes génériques (`members`, `parts`, `path`…) ;
   - `Disponibles` est écrit en Python sur l'API actuelle (4 ms par nœud, ~2 ms par question au dev) : c'est un appel que takalaya doit
     rendre lui-même (« les sorties de ce nœud »), en Rust ;
   - le vecteur d'un nœud n'a pas son calque : un trait de plus (le calque comme élément pointable) suffit à la provenance (§5 point 4) ;
   - le rendu par règle : le possessif (« Eusebes' ») montre qu'une phrase faite de pointeurs a besoin d'un rendu de takalaya pour la
     morphologie du nom pointé — la même chose que la règle de rendu par type du monde B du code.

## 9.7 — Ce qui reste `⬜`

1. Les dialogues à deux tours (PLAN-AGENT §9.7) : l'interface `sessions` / `prefixes` n'est pas prise en charge par le pilote (un second
   tour = un état qui continue celui du premier ; pas codé).
2. Le monde B des égalités (§1 point 3, la nature des valeurs) : le pilote imite le monde A ; la nature d'une valeur serait un trait de plus
   du nœud.
3. Le renforcement (récompense de takalaya) : l'imitation atteint la politique ; pour la dépasser, il faut le renforcement ou une meilleure
   politique.
4. Le temps par question (11,4 ms contre 3,1 ms pour v3 après son optimisation) : la préparation des états en Python et `resolve`
   (9,3 s sur 39,5 s pour 512 questions au processeur) dominent ; le lanceur `poc/lancer.sh` (un fil) ralentit la boucle (146 → 228 s).
5. MuSiQue et les questions hors des tournures de 2Wiki : non mesurés.
