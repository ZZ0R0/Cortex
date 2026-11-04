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

## 4.3 — La bascule V3, une seule fois `✅` fait le 28 octobre 2026 (échange à 06 h 36 ; `docs/rapports-agents/2026-10-28-plan1-bascule-v3.md`)
Installer le module V3 dans le `.venv`, reconstruire `2wiki-contextes` et `2wiki-tout`, passer les cinq programmes à `Archive.open`
(`requetes.py`, `compose.py`, `marcheur.py`, `banc_extracteur.py`, `interaction_trajectoires.py`), refaire banc, trajectoires, modèle.
Fait : module V3 (`--profile dist`, origin/main 6d9d00b) dans le `.venv` ; `2wiki-contextes` et `2wiki-tout` reconstruites (deux
constructions identiques, banc 28 559, 31 120 verdicts identiques ; `compose` et trajectoires identiques au renommage d'ids près) ;
anciens fichiers gardés en `….avant-v3.…` ; modèle réentraîné : dev 67,0 % (avant 66,9 %), éditabilité 99/100. `load` −35 à −50 %,
mémoire −33 %. L'écriture par lots (D101) mesurée plus lente sur 2Wiki : employée seulement sur demande (`CORTEX_ECRITURE_PAR_LOTS=1`).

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

**État (28 octobre 2026)** : réalisé, conception et mesures au §13. Points 2, 4, 5 faits (conversation rangée dans takalaya, chemin de
calque sur chaque nœud rendu, requêtes génériques à côté de la table de 2Wiki) ; point 3 (un calque par tâche, une version par hypothèse)
fait pour le code par l'environnement du plan 3 (§10.2), pas refait pour la prose (§13.8). Le test de fin : §13.6 (modèle texte : 79 / 100,
491 / 500 / 500, 94 / 100) ; porté dans le pilote au §14 (100 / 100, 490 / 500 / 499, 100 / 100).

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

**Résultat** : un pilote de 0,63 M à 6,74 M de paramètres fait 66,3 à 66,5 % sur le dev entier (v3 : 66,2 % avec 33,4 M), 0 action mal
formée par construction, 108 éléments lus et 29,6 pas par question (v3 : 201 jetons lus, 91 écrits) ; la courbe de taille est plate de
0,63 M à 39,5 M et casse à 0,25 M (53,8 %).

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
| 02m (d 32, 2 couches) | 245 671 | 6 768 (53,8 %) | 6 632 (77,9 %) | 2 494 / 494 | 70,6 % | 0,02507 |
| 05m (d 64, 3 couches) | 627 079 | 8 333 (66,3 %) | 8 279 (97,3 %) | 3 138 / 119 | 89,4 % | 0,00552 |
| 1m (d 128, 4 couches) | 1 894 279 | 8 368 (66,5 %) | 8 318 (97,7 %) | 3 156 / 93 | 89,7 % | 0,00391 |
| 5m (d 256, 5 couches) | 6 739 975 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 147 / 107 | 89,7 % | 0,00463 |
| 15m (d 384, 7 couches) | 17 489 671 | 8 365 (66,5 %) | 8 318 (97,7 %) | 3 146 / 104 | 89,7 % | 0,00497 |
| 33m (d 512, 10 couches) | 39 455 239 | 8 380 (66,6 %) | 8 335 (97,9 %) | 3 158 / 98 | 89,9 % | 0,00499 |

**Ce que dit la courbe** : elle casse entre 0,25 M (53,8 %) et 0,63 M (66,3 %, déjà au-dessus des 66,2 % de v3) et elle est plate de
0,63 M à 39,5 M (66,3 → 66,6 %) — sur cette tâche, le choix d'action est assez simple pour qu'un réseau de moins d'un million de paramètres
imite la politique écrite à quelques dizaines de questions près. La taille n'achète rien au-delà ; la limite est la politique imitée
(66,7 %). Plus de la moitié des 0,63 M sont les plongements des jetons (6 000 × 64) : le réseau proprement dit pèse ~0,2 M.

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

# 10. Plan 3, l'environnement (28 octobre 2026) `✅` fait · mesures en §10.8

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant, processeur seul. Code : `poc/reflexion/` ; tests :
`poc/tests/test_reflexion_environnement.py` ; données : `poc/data/jeux/reflexion/` ; rapport : `docs/rapports-agents/
2026-10-28-plan3-environnement-recursif.md`. Ce chantier construit l'ENVIRONNEMENT où le pilote du plan 4 réfléchira, et les
trajectoires de démonstration ; il n'entraîne aucun modèle.

## 10.1 — De quoi on parle, sur un cas `✅`

La tâche : « ajouter à la fonction `double` un paramètre `strict` (mot-clé seul, sans défaut) et passer `strict=False` à chacun de ses
appelants ». Dans un petit projet de test, `double` a 4 appels : deux dans `somme` (`pkg/a.py`), deux emboîtés dans `quadruple`
(`return double(double(x))`, `pkg/b.py`). Ce qui se passe dans takalaya :
1. le calque `tâche:N` (type `tâche` de `schéma:réflexion`) est créé ; son but est un fait de ce calque, que takalaya écrit par le
   gabarit du type `but:ajouter_paramètre` : « ajouter le paramètre « strict » (mot-clé seul, sans défaut) à #1915 fonction double
   « def double(x): » [poc › pkg › a.py › double] fichier #1901 et passer strict=False à chacun de ses appelants » ;
2. le solveur écrit trois opérations (un `nom`, un `paramètre`, le lien `paramètre#2`) dans la version du code ; `essayer` garde cet
   essai (étape 1) ; `appelants #1915` écrit 4 faits `à_faire` dans le calque de la tâche ;
3. pour chaque appel, une sous-tâche : le sous-calque `sous-tâche:k`, son but « passer strict=False à l'appel #1974 » ; dedans, un appel
   neuf (parties recopiées, plus le mot-clé) remplace l'ancien ; `lancer_tests` relit le fichier rendu et écrit le fait « contrôle : ok —
   1 appels justes » ; `essayer` ; `rendre fait` écrit UN fait `résultat` dans `tâche:N` et ferme la sous-tâche ;
4. à la racine, `lancer_tests` : contrôle (chaque site passe `strict=False`, `def double(x, *, strict):`), compilation, pytest ; puis
   `rendre fait`. Le texte rendu de `pkg/b.py` est `return double(double(x, strict=False), strict=False)`.

## 10.2 — La tâche est un calque, l'essai est une étape d'une version `✅` (`environnement.py`)

**Deux versions par tâche.**
- La **version du code** est posée sur le calque du projet (`cortex-poc`) ; elle reçoit les opérations `<op>`. Un **essai** est son étape
  ouverte : `essayer` la gèle (`commit_version`), `rembobiner` la jette (`rewind_version`). Toutes les sous-tâches écrivent dans cette même
  version, l'une après l'autre : deux versions sont deux piles qui ne se voient pas (D69), et la sous-tâche du 3ᵉ appelant doit voir le
  paramètre ajouté par la racine.
- La **version de la tâche** est posée sur le calque `réflexion:tâches` ; elle reçoit `tâche:N`, ses sous-calques et tous les faits
  (but, retours, `à_faire`, `résultat`, `vérification`, `résultat_de_test`). Elle n'est jamais rembobinée. Pourquoi : quand un essai
  échoue et qu'on le jette, le fait « contrôle : échec — 1 sur 1 : #10121 l. 432 (étape 3 de la version 7) » doit rester ; c'est ce que le
  solveur relit pour corriger. Avec une seule version, `rembobiner` jetterait ce fait avec l'essai.

**La discipline qui remplace les versions emboîtées** : `ouvrir_sous_tâche` et `rendre` exigent un essai vide (gardé ou jeté) ; ainsi un
`rembobiner` dans une sous-tâche ne jette que l'essai de cette sous-tâche. (Une version posée sur une version, versée dans la parente à
`rendre`, ferait la même chose sans discipline : API manquante, §10.10.)

**La base ne change pas d'une tâche à l'autre** : les deux versions sont jetées à la fin ; la base est sauvée une fois (`base.rkyv`) et
rechargée avant chaque tâche (0,6 s pour `poc/` entier, 490 000 ids), parce que takalaya ne rend pas les ids d'une version jetée : sans
rechargement, la deuxième tâche d'un processus aurait d'autres ids que la même tâche jouée en premier. Avec : la même tâche rend la même
trajectoire, fenêtre comprise, caractère pour caractère (test `test_determinisme`).

**Le schéma de la réflexion** (`schéma:réflexion`, données, aucune ligne de Rust) : les types `tâche`, `sous_tâche`, `tâches`, les faits
`retour`, `résultat`, `à_faire`, `vérification`, `résultat_de_test` (le gabarit de `code_python/executeurs.py`) et dix types de but
`but:<sorte>`, chacun avec son gabarit de rendu (D87). Les **sous-buts permis** sont des règles-nœuds `contient` de ce schéma :
`but:ajouter_paramètre contient but:mettre_à_jour_appel`, `but:remplacer_appels contient but:créer_enveloppe, but:remplacer_dans_fichier`,
`but:remplacer_dans_fichier contient but:remplacer_appel`, `but:renommer_symbole contient but:renommer_dans`, `but:appliquer_commit
contient but:modifier_portée` : takalaya dit quelle sous-tâche une tâche peut ouvrir.

## 10.3 — Les actions `✅`

Liste fermée de 10 sortes ; un nœud se désigne par un repère de la fenêtre (`#id`, ou `$k` pour un nœud créé par la tâche) :

| action | ce qu'elle fait | exemple |
|---|---|---|
| `lire #n` / `lire #n rôle` / `lire $k` | la vue de n (ou de sa partie de ce rôle) devient le nœud en cours | `lire #42374 corps#30` |
| `appelants #f [in #c] [fichiers]` | les appels de f (liens `appelle`) écrits comme faits `à_faire` (un par appel, ou un par fichier) | `appelants #1915` |
| `lecteurs #s [in #c] [portées]` | les occurrences du symbole s (liens `référence`), en `à_faire` (une par occurrence ou par portée) | `lecteurs #5193 portées` |
| `chercher <nom> in #c` | `resolve_name` depuis le calque c (la portée) | `chercher double in #2002` |
| `<op> … </op>` | une opération de `code_python/convention.py` dans l'essai | `<op> remplacer #1974 $5 </op>` |
| `ouvrir_sous_tâche <but> #cible clé=valeur…` | un sous-calque, son but ; la fenêtre passe dedans | `ouvrir_sous_tâche mettre_à_jour_appel #1974 nom=strict valeur=False` |
| `rendre fait\|échec` | un fait `résultat` dans la tâche parente ; ferme la sous-tâche (à la racine : la tâche est rendue) | `rendre fait` |
| `essayer` / `rembobiner` | garder / jeter l'essai en cours | |
| `lancer_tests` | contrôle du but, compilation, pytest à la racine ; chaque vérification est un fait | |

Bornes : profondeur 3 ; 80 pas par (sous-)tâche ; 1 500 pas en tout. Au-delà, seuls `rendre` et `rembobiner` restent. `lire #n rôle` et
`lire $k` ont été ajoutés pour les commits : une opération de commit vise un nœud profond (une partie de la 30ᵉ instruction d'une
fonction) que la fenêtre ne montre pas ; on y descend partie par partie depuis un nœud visible, jamais par un id que la fenêtre n'a pas
montré.

## 10.4 — Ce que voit la fenêtre `✅` (`fenetre.py`)

Sept sections, chacune bornée par construction (lignes et largeur fixées) : TÂCHE (le but de chaque cadre de la pile, 160 caractères au
plus), ÉTAT (profondeur, pas, étape, essai), À FAIRE (le compte des `à_faire` qui restent et les 3 premiers), RENDU (le compte des
sous-tâches rendues, faites et en échec, et les 3 derniers résumés), NŒUD (la vue du nœud en cours : 12 lignes au plus), RETOURS (les 4
derniers), VUS (12 nœuds vus récemment, une courte ligne chacun : ce qui reste pointable). Le nombre de sous-tâches finies n'agrandit pas
la fenêtre : il n'en montre que le compte et les 3 dernières ; le reste est dans le calque de la tâche. Chaque ligne de fait est écrite par
takalaya (`render_rules`, le gabarit du type de fait). Une fenêtre réelle (jeu final, tâche `paramètre:poc/mesures/erreurs_marcheur.py:cas_de_figure:faute`, pas 23, 971 jetons, 1 542
caractères : le contrôle vient d'échouer sur la faute de frappe injectée `stirct`, le pas suivant est `rembobiner`) :

    TÂCHE
      0 ajouter le paramètre « strict » (mot-clé seul, sans défaut) à #383359 fonction cas_de_figure « def cas_de_figure(q: dict, d: dict | None) -> str: » [poc › …
      1 passer strict=False à l'appel #446043 appel « cas_de_figure(q, d) » [poc › tests › test_erreurs_marcheur.py › test_cas_et_pas] fichier #445966
    ÉTAT profondeur 1/3 · pas 6 dans la tâche, 22 en tout (bornes 80, 1500) · version du code 1, étape 2 · essai : 4 écritures
    NŒUD
    #446043 appel « cas_de_figure(q, d, stirct=False) » [poc › tests › test_erreurs_marcheur.py › test_cas_et_pas]
      remplacé dans la version par #490222
      attributs : résolution=interne
      calque : #445984 fonction test_cas_et_pas
      dans : #446047 comparaison (gauche)
      fonction: #446039 nom cas_de_figure « cas_de_figure »
      argument#1: #446040 nom q « q »
      argument#2: #446042 nom d « d »
    RETOURS
      <op> créer $7 argument_nommé dans=#445984 valeur:$6 nom=stirct </op> → ok : $7 = #490216 (pas 19)
      <op> créer $8 appel dans=#445984 fonction:#446039 argument#1:#446040 argument#2:#446042 mot_clé#1:$7 résolution=interne </op> → ok : $8 = #490222 (pas 20)
      <op> remplacer #446043 $8 </op> → ok (pas 21)
      lancer_tests → échec : contrôle : échec — 1 sur 1 : #446043 l. 11 ; compilation : ok — 2 fichiers (pas 22)
    VUS #490209 littéral « False » ; #490173 appel « cas_de_figure(q, d, strict=False) » ; #490167 argument_nommé strict « strict=False » ; #490161 littéral « False » ; #383622 appel « cas_de_figure(q, d, strict=False) » ; #490137 paramètre strict « *, strict » ; #490131 nom strict « strict »

**Les éléments** : chaque repère de la fenêtre, dans l'ordre, avec type, nom, rôle (celui par lequel la vue le montre), chemin de calque,
neuf ou non, calque ou non : la liste parmi laquelle le pilote pointe. La vue d'un nœud donne le **chemin de calque** (`[poc › pkg › a.py ›
somme]`), le calque où il est rangé (`calque : #1955 fonction somme`, ce qu'un `dans=` désigne), son parent (`dans : #1980 opération_binaire
(opérande#1)`), ses attributs, ses parties, et pour un calque la ligne `rangs : corps#1–#53, paramètre#1–#2` (la place d'une partie neuve).

## 10.5 — Le masque `✅`

À chaque pas, `Environnement.permis(éléments)` rend, par sorte d'action, les éléments qu'elle peut viser. La grammaire vient des
règles-nœuds de `schéma:python`, lues une fois (`Grammaire`, écrite dans `grammaire.json`) : `contient` (ce qu'un calque peut recevoir :
`fonction` contient 40 types), `accepte` / `ordonné` (les rôles d'un type et leur borne : `appel` accepte `fonction` au plus 1, `argument`
et `mot_clé` ordonnés), `vers` (les types qu'un rôle vise : `mot_clé` vise `argument_nommé`…). L'état dit le reste : `lire_partie` (les
rôles du nœud en cours), `remplacer` (un nœud de la base par un nœud neuf de la même famille : expression, instruction, motif, structure),
`renommer` (un `nom`), `délier` (les liens présents d'un calque), `ouvrir_sous_tâche` (les sous-buts que les règles `contient` de
`schéma:réflexion` permettent, et les éléments du bon type de cible), `rendre` (essai vide), `essayer` / `rembobiner` (essai non vide),
`lancer_tests` (la version a changé depuis le dernier lancement dans ce cadre). Le nom de `chercher` est du texte.

**Vérifié contre takalaya** : une création hors de la grammaire est refusée par takalaya (« le type argument_nommé n'accepte pas le rôle
corps », « la cible #97413 du rôle valeur n'a pas le type attendu ») ; mais un `lier` sur un composé ne l'est pas (§10.10) : le masque
l'interdit (seuls les calques reçoivent `lier`).

## 10.6 — Les vérifications `✅` (`controles.py`)

`lancer_tests` lit le texte que takalaya rend à travers la version, jamais l'état de l'environnement :
- **le contrôle du but** : `ast` sur le fichier rendu ; l'appel visé est le k-ième appel nommé `double` du fichier (k calculé à la création
  sur le texte d'origine) ; il doit avoir le mot-clé `strict=False` une fois ; pour un renommage, `tokenize` : autant d'identifiants qu'à
  l'origine, ceux des occurrences écrits avec le nouveau nom, les autres inchangés ; pour un commit : le fichier rendu = le texte d'après,
  octet pour octet ; un échec nomme les sites : « 1 sur 5 : #9842 l. 415 » ;
- **la compilation** de chaque fichier touché ;
- **pytest** à la racine : les fichiers de test qui touchent ou importent un module touché (3 au plus, chacun ≤ 15 s mesuré seul sur
  l'instantané ; les 5 fichiers lents — `test_marcheur`, `test_interaction_modele`… — jamais), lancés dans une copie de l'instantané où
  chaque fichier touché est écrit tel que la version le rend ; « ok » quand aucun test qui réussit sur l'original n'échoue ; gardé par
  empreinte des textes (le même texte, le même verdict).

## 10.7 — Les tâches et les solveurs `✅` (`taches.py`, `solveurs.py`)

Familles : paramètre (N appelants de 1 à 30, une sous-tâche par appelant), renommage (variable
locale : une portée ; variable de module : une sous-tâche par portée), remplacement (une sous-tâche pour l'enveloppe, une par fichier
appelant, et dans chacune une par appel : profondeur 2), commit (les opérations de `differences.rejouer`, une sous-tâche par portée, 15
opérations au plus). Erreurs injectées : `faute_de_frappe` (le mot-clé `stirct`, l'occurrence `n_rx`, l'appel `f_enveloppe_` : le contrôle
de la sous-tâche échoue, le solveur rembobine et refait) et `appelant_oublié` (une sous-tâche sautée : le contrôle de la racine nomme
l'appel, le solveur ouvre la sous-tâche manquante). Partage train / dev / test par fichier (sha256 du chemin : 8/1/1).


## 10.8 — Les mesures `✅` (jeu final : `cd poc && ../.venv/bin/python -m reflexion.jeu --sha ae2d2a5… --processus 8`)

L'instantané : `poc/` au commit `ae2d2a5` (`git archive`, 490 042 ids dans la base V3). 1 461 tâches, 73 659 pas ; 272 s avec les
résultats de pytest déjà gardés (la première passe, où chaque pytest tournait : 1 568 s sur 8 processus) ; 1,35 Go au plus par ouvrier.

**La réussite du solveur écrit à la main** (la référence ; « réussie » = le dernier `lancer_tests` de la racine passe : contrôle,
compilation, aucun test cassé) :

| famille | tâches | réussies |
|---|---|---|
| paramètre (N de 1 à 30) | 735 | 731 (99,5 %) |
| renommage | 398 | 398 |
| remplacement (profondeur 2) | 199 | 199 |
| commit (fichiers de ≤ 150 opérations des commits qui ont des tests) | 129 | 129 |

**Par N** (famille paramètre, sans erreur injectée) : N = 1 : 59/60 ; 2 : 60/60 ; 3 : 60/60 ; 4 : 71/71 ; 5 : 49/49 ; 6 : 34/35 ; 7 à 30 :
toutes (7 : 20, 8 : 12, 9 : 6, 10 : 13, 11 : 11, 12 : 4, 13 : 7, 15 : 3, 16 : 4, 17 : 3, 18 : 3, 20 : 2, et une tâche à 14, 19, 22, 24, 25,
29, 30). Les 4 échecs ne dépendent pas de N : (1) N = 6, `declarer_noms_a_chiffres(forme_du_titre(t) for t in …)` — un générateur seul argument ;
avec le mot-clé, le rendu au plus près écrit `f(x for x in y, strict=False)`, une erreur de syntaxe (le générateur doit alors être entre
parenthèses ; la règle de rendu ne le sait pas) ; (2) N = 1, `poser_politique_memoire` : `tests/test_execution.py::test_fixer_noeud_dans_un_processus_enfant`
casse (la fonction est passée à un processus enfant, ce que le filtre par les mentions du nom ne voit pas). Chacun a sa variante à erreur.

**La récursion tient de N = 1 à N = 30**, et **la fenêtre ne grandit pas** : le maximum par tâche, en jetons du tokeniseur du modèle
d'interaction (BPE 16 000), selon N : N = 1 : 1 149 (60 tâches, 17 pas en moyenne) ; 2–3 : 1 402 (30 pas) ; 4–7 : 1 669 (53 pas) ; 8–15 :
1 675 (103 pas) ; 16–30 : 1 671 (187 pas). Sur tout le jeu : médiane 984 jetons, p95 1 381, **maximum 1 867 jetons (3 120 caractères)** ;
la borne par construction (chaque section à son plus long) est d'environ 4 700 caractères. Profondeur : 1 pour paramètre et commit, 0 ou 1
pour renommage, 2 pour remplacement (la borne est 3). Pas par tâche : médiane 44 (paramètre), 16 (renommage), 43 (remplacement), 119
(commit) ; maximum 378 (commit), 284 (paramètre N = 30).

**Les erreurs injectées** : lues dans le retour de `lancer_tests` 452 / 452 (le contrôle de la tâche les voit toutes) ; corrigées 450 /
452 (les 2 restantes sont les deux tâches impossibles ci-dessus) : faute de frappe dans un appel 153/154 (rembobinées : 154), appelant
oublié 150/151 (le contrôle de la racine nomme l'appel, la sous-tâche manquante est ouverte), faute dans un renommage 98/98, dans un
remplacement 49/49. **pytest seul les aurait vues 282 fois sur 452 (62 %)** : 91/151, 104/154, 59/98, 28/49 — le reste touche du code
qu'aucun test rapide n'exécute ; le contrôle propre à la tâche est donc nécessaire.

**Le coût d'un pas** (la fenêtre, le masque, la lecture de l'action, son exécution dans takalaya, l'écriture des faits ; 66 622 pas hors
`lancer_tests`) : **médiane 1,41 ms, p95 2,62 ms, maximum 36,8 ms ; 66 205 / 66 622 (99,4 %) sous 5 ms** (la cible du plan 1). La part de
chaque morceau : fenêtre 52,8 % (médiane 0,72 ms), masque 29,7 % (0,43 ms), exécution takalaya 8,2 % (18 µs ; p95 0,37 ms), écriture des
faits 4,2 % (50 µs), lecture de l'action 3,2 %. Ce qui l'a divisé par 2,4 (médiane 3,4 → 1,4 ms ; p95 38 → 2,6 ms ; maximum 979 → 37 ms) :
le texte court d'un nœud lu dans la source quand la version n'a rien touché dessous (rendre un fichier entier pour sa première ligne
coûtait jusqu'à 1 s), une invalidation fine de ces textes, l'index des parents fait une fois. **`lancer_tests`** à part : contrôle médiane
11 ms (p95 58 ms), compilation 16 ms (p95 49 ms) ; pytest, quand il tourne vraiment, médiane 1,2 s, p95 16 s (première passe).

**Le masque** : 73 062 / 73 659 pas dans le masque (99,19 %) — paramètre 99,94 %, renommage 100 %, remplacement 99,67 %, commit 96,77 %.
Les pas hors du masque : 511 `lire #n` d'un nœud qu'aucune navigation ne rejoint (un nœud d'un commit sans parent connu dans la base :
une fonction déplacée, un nœud remplacé), et des `créer` dont une partie n'est plus dans la fenêtre (un appel de plus de 9 arguments dont la
vue ne montre pas tout). **Déterminisme** : deux passes complètes, avec une autre répartition des tâches entre les 8 processus, rendent les
mêmes 1 332 trajectoires fabriquées (56 919 pas), action, retour, fenêtre et éléments compris, caractère pour caractère.

## 10.9 — Le jeu pour le pilote `✅` (`poc/data/jeux/reflexion/`, `reflexion/lecture.py`)

`train.jsonl.gz` (1 102 trajectoires, 15,7 Mo), `dev.jsonl.gz` (171), `test.jsonl.gz` (188) ; le partage se fait par fichier (le fichier
de la fonction visée, ou celui du commit) : un fichier et toutes ses fonctions sont d'un seul côté. Une ligne = une trajectoire : `id`,
`famille`, `N`, `erreur`, `fichier`, `fonction`, `verdict`, et `pas`, chacun avec `fenêtre` (le texte), `éléments` (repère, type, nom, rôle,
chemin de calque, neuf, calque : la liste où l'on pointe), `permis` (le masque, en indices d'éléments), `action` (le texte), `pointée`
(`gabarit` où chaque repère est ⟨k⟩, `pointeurs`, `absents`), `dans_le_masque`, `retour`, `profondeur`, `cadre`, `jetons`, `coût_µs`.
`grammaire.json` : les sortes d'action, les buts et leurs sous-buts, les bornes, et la grammaire de `schéma:python` (contient, rôles,
vers, familles). `reflexion/lecture.py` rend chaque pas en exemple de décision pour un encodeur du pilote : la sorte parmi 17 (`lire`,
…, `op:créer`, `op:remplacer`…), le masque des sortes, le gabarit et les pointeurs — c'est la même forme que l'état du pilote sur 2Wiki
(`pilote/etat.py` : des éléments pointés, un masque calculé par takalaya), pour le code.

## 10.10 — Les APIs de takalaya qui manquent `⬜` (consignées ; `takalaya/` n'est pas touché par ce chantier)

1. **Lire les liens d'un nœud à travers une version** (`version_links_typed(v, n)`) : sans elle, l'environnement garde ce que la version a
   ajouté ou retiré (`Etape.liens`) pour que la vue montre le `paramètre#2` neuf d'une fonction.
2. **Le type et le chemin de calque d'un nœud créé dans une version** (`version_head`, `version_calque_path`) : `calque_path` rend
   `[nœud]`, `calque_type` rend rien ; l'environnement garde le type et le calque de chaque nœud neuf.
3. **Le parent de structure d'un nœud** (`parent(n)` → (parent, rôle)) : l'environnement construit un index, fichier par fichier
   (≈ 20 s pour `poc/`).
4. **Une version posée sur une version** (la sous-tâche aurait la sienne, versée dans celle de la parente à `rendre`, jetée à l'échec), ou
   posée sur deux calques (le code et la tâche) : aujourd'hui deux versions et une discipline (essai vide pour ouvrir ou rendre).
5. **Revenir à une étape gelée** (`rewind_to(v, étape)`) : `rewind_version` ne jette que l'étape ouverte.
6. **Les ids d'une version jetée ne sont pas rendus** : deux tâches de suite dans un processus n'auraient pas les mêmes ids ; contourné en
   rechargeant la base avant chaque tâche (0,6 s).
7. **Les règles des liens** : `version_accumulate` sur un composé n'est ni rendu ni refusé (le rôle non accepté, la cible hors `vers`
   passent) ; seules les créations sont vérifiées. Le masque l'interdit ; takalaya pourrait le refuser.
8. **Les faits d'un autre schéma dans un calque** : un `résultat_de_test` de `schéma:exécution` est refusé dans un calque de
   `schéma:réflexion`, et `adopt_in_schema` refuse un rôle déjà rangé ailleurs ; redéclaré ici sous le même nom.
9. **La parenthèse d'un générateur** : le rendu au plus près d'un appel `f(x for x in y)` qui reçoit un mot-clé écrit
   `f(x for x in y, strict=False)` (erreur de syntaxe) ; la règle de rendu de l'appel (D88) devrait parenthéser un générateur qui n'est
   plus seul argument.

Côté Cortex (consigné pour le chantier du code) : les règles d'attributs de `schéma:python` viennent du code analysé
(`vers_v3.regles_d_attributs`), pas du langage — dans un projet sans argument nommé, `argument_nommé{nom}` est refusé ; et l'analyseur est
importé vivant depuis `poc/code_python/` (modifié par un autre chantier pendant ce travail : la même archive a donné 489 867 puis 490 042
ids quand les commentaires sont devenus des nœuds) : le résumé du jeu note le commit de l'analyseur.

## 10.11 — Ce qui reste `⬜`

1. Le modèle : le pilote du plan 4 entraîné par imitation sur ce jeu, puis renforcement (récompense : le dernier `lancer_tests` de la
   racine), et la courbe de taille. Ce chantier ne fait que l'environnement et les données.
2. Des tâches dont le solveur n'est pas un oracle : ici chaque solveur connaît la réponse (le site à changer, les opérations du commit) ;
   la fenêtre en montre assez pour qu'elle soit lisible (99,2 % des pas dans le masque), mais aucune tâche ne demande de chercher.
3. Les APIs du §10.10 ; la bascule V3 du `.venv` (le `.so` est chargé par son chemin).
4. Des familles de plus : ajouter un test, extraire une fonction, déplacer (l'opération `déplacer` de D108).

# 11. Plan 3, les tâches de recherche (28 octobre 2026) `✅` fait · mesures en §11.7

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant, processeur seul. Code : `poc/reflexion/recherche.py` (les
trois familles, leurs solveurs), plus `environnement.py`, `controles.py`, `monde.py`, `solveurs.py`, `fenetre.py`, `jeu.py` ; tests :
`poc/tests/test_reflexion_recherche.py`, `test_reflexion_masque.py` ; données : `poc/data/jeux/reflexion-v2/` (le jeu v1 du §10 n'est
pas réécrit) ; rapport : `docs/rapports-agents/2026-10-28-plan3-taches-de-recherche.md`.

## 11.1 — De quoi on parle, sur un cas `✅`

Dans les familles du §10, le solveur connaît la réponse : « ajouter `strict` à `double` » dit la fonction, les appelants sont listés, et
chaque opération est écrite d'avance. Une **tâche de recherche** ne dit ni où agir ni quoi écrire. Le cas du test
`test_la_faute_trouvee_apres_deux_impasses`, sur un petit projet :

- le code juste : `decale(x, pas)` rend `x + pas` ; `suite` fait une liste de `decale` ; `somme_suite` additionne la suite (`s = s + v`) ;
  le test `test_somme` vérifie `somme_suite(10, 3, 2) == 36` ;
- la faute injectée (dans le texte de la base, tirée par hachage) : `return x - pas` ; le test rend 24 au lieu de 36 ;
- le but que voit le solveur : « le test « tests/test_calc.py::test_somme » échoue : trouver la fonction fautive (hors de tests/) et la
  corriger » ; rien ne nomme `decale` ;
- ce que fait le solveur (39 pas) : il lance les tests (l'échec est lu), demande les fonctions que le test appelle (`appelés`), examine
  `somme_suite` — il y inverse `s + v` en `s - v`, relance le test, qui échoue encore : il rembobine (impasse 1) —, puis `suite` (rien à
  inverser : impasse 2), puis `decale`, au troisième cran d'appel, où inverser `x - pas` fait passer le test. Le texte rendu redevient
  l'original octet pour octet.

Une **impasse** est une sous-tâche rendue en échec ou un essai rembobiné : elle reste dans la trajectoire et dans le calque de la tâche
(le fait « sous-tâche:2 : échec »), et le pilote l'apprend comme un pas normal.

## 11.2 — Les trois familles `✅` (`recherche.py`)

### 11.2.1 — La faute (but `corriger_test`)

**La faute** : un opérateur inversé par le tableau `INVERSES`, une involution — `<` ↔ `<=`, `>` ↔ `>=`, `==` ↔ `!=`, `is` ↔ `is not`,
`in` ↔ `not in`, `+` ↔ `-`, `and` ↔ `or`, `True` ↔ `False`. Elle vise un membre de la fonction (rangé dans son calque : pas une
compréhension emboîtée) : une comparaison à un seul opérateur, une addition ou une soustraction, un `and` / `or` à deux opérandes, un
booléen. Le texte muté est prouvé : `ast.parse` du texte muté = l'arbre d'origine avec cet opérateur changé, sinon la faute est écartée.

**Le tirage** : les fonctions de `poc/` hors de `tests/` qu'un test d'un fichier rapide (≤ 15 s seul) atteint en au plus 3 crans du graphe
d'appels, dans l'ordre d'un hachage ; une faute par fonction (le site tiré par hachage parmi ses membres inversables) ; 900 candidates.
**Gardée** si pytest, lancé sur les fichiers de test qui l'atteignent avec le texte muté, casse au moins un test qui réussit sur
l'original, ET si l'un des tests cassés atteint la fonction par le graphe d'appels (sinon le solveur, qui cherche par ce graphe, ne
pourrait la trouver qu'au hasard). Le but nomme le test cassé le plus proche (le cran le plus petit). **La base** est celle du texte muté
(`monde.monde_modifie`, 15 s) : la vue, le texte court et le rendu montrent la faute.

**Le solveur** (la largeur d'abord) :
1. `lancer_tests` : le contrôle dit « 1 sur 1 échouent encore (tests.test_calc::test_somme) », pytest nomme le test cassé avec son
   repère ; si la trace de l'échec passe par des fonctions hors de `tests/` (une exception levée dans la fonction fautive), elles sont
   écrites comme faits `à_faire` de la racine, la plus profonde d'abord ;
2. `appelés #test` : les fonctions que le test appelle, en `à_faire` ;
3. tant qu'il en reste et qu'au plus 8 fonctions ont été examinées : la première `à_faire`, examinée dans une sous-tâche
   `examiner_fonction` — une fonction de `tests/` est rendue en échec tout de suite (la faute est hors de tests/) ; sinon cinq `membres`
   (les comparaisons, les `+`, les `-`, les `and`/`or`, les booléens), puis chaque membre essayé dans une sous-sous-tâche
   `essayer_correction` (au plus 25 par fonction) : `<op> copier $k #site opérateurs#1="<=" </op>`, `<op> remplacer #site $k </op>`,
   `lancer_tests` — gardé (`essayer`, `rendre fait`) si les tests cassés passent et qu'aucun autre ne casse, rembobiné sinon ;
4. une fonction examinée sans correction : ses fonctions appelées s'ajoutent à la file (`appelés #f`), tant que le cran est sous 3 ;
5. à la racine, `lancer_tests` puis `rendre fait` (ou `rendre échec` si rien n'a été trouvé dans les bornes).

**Le contrôle** d'un essai, d'un examen et de la racine (`controle_tests_casses`) : les tests que la faute cassait, lancés seuls par leur
identifiant pytest (une seconde au lieu du fichier) ; s'ils passent, les fichiers de test entiers (aucun test cassé). **Mesuré à part**
(jamais montré au solveur) : la fonction corrigée est-elle la fautive, le texte redevient-il l'original — une inversion ailleurs peut faire
passer les tests (une faute « équivalente »).

### 11.2.2 — Le nom mort (but `retirer_si_mort`)

Le but : « « tirer_cas » ne serait lu nulle part : vérifier ses lecteurs ; s'il est mort, le retirer avec ses imports ». **Les noms** :
les fonctions, classes et variables du niveau d'un module hors de `tests/`, sans homonyme dans `poc/` (sinon « le nom est écrit ailleurs »
ne dirait rien), une fonction ou une classe sans décorateur, une variable dont chaque écriture est une instruction du module à une seule
cible. **La vérité** (connue de la fabrique, pas du solveur) : « appelé » (des appels résolus), « lu » (un lecteur hors de son propre
corps, ou un import qui a un lecteur), « mort » (le nom n'est écrit que dans sa définition et ses imports), « écrit ailleurs » (aucun
lecteur résolu, mais le nom est écrit : `calc.CACHE` dans un autre module). Gardés : tous les morts et écrits ailleurs, 60 lus, 30 appelés.

**Le solveur** : `lecteurs #s` (les occurrences et, depuis ce plan, les imports) ; pour chaque site une sous-tâche `vérifier_lecteur`,
rendue `lu` ou `non_lu` : une définition, une écriture, une lecture dans le corps du nom lui-même → `non_lu` ; une autre lecture → `lu` ;
un import → ses propres lecteurs, chacun vérifié un cran plus bas. Un `lu` : la racine est rendue sans rien écrire. Aucun : le retrait,
dans un seul essai — chaque import (le nom retiré de son `import_depuis` par `copier … -importé#2`, ou l'instruction déliée du fichier),
puis la définition (`délier #fichier corps#k #s`) —, `lancer_tests` (le contrôle : plus aucun identifiant du nom dans `poc/`, compilation,
pytest), et `essayer` ou `rembobiner`.

### 11.2.3 — L'ordre des arguments (but `corriger_ordre`)

Le but : « deux appelants de #f passent « source » et « cible » dans le mauvais ordre : les trouver et les corriger ». **Les fonctions** :
au moins 3 appelants ; une paire de paramètres positionnels telle que chaque appel passe aux deux places des arguments qui portent les
noms des deux paramètres (le même nom, ou ce nom en tête ou en fin : `ma_source` va à `source`), et pas l'inverse. Deux appels tirés par
hachage reçoivent les deux arguments échangés (dans le texte de la base). **Le solveur** : les rangs des deux paramètres lus dans la vue
de la définition ; `appelants #f` ; chaque appel vérifié dans une sous-tâche `vérifier_appel` : échangé (`copier $k #a argument#1:#y
argument#2:#x`, `remplacer`, `lancer_tests`) si l'argument au rang du premier porte le nom du second et réciproquement, laissé sinon.

### 11.2.4 — « Ajouter un paramètre quand des appelants passent par `**kwargs` » `⬜` non faite

Aucune fonction de `poc/` n'est appelée avec `**x` par un appel que l'analyseur résout vers elle : les 93 lignes de `poc/` qui écrivent
`**` dans un appel sont des dictionnaires (`{**f, …}`) ou des appels externes (`takalaya.Takalaya("en", **FAMILLES)`). La famille
demanderait d'écrire ces appelants dans une base modifiée (des enveloppes `g(**kw)` fabriquées) : pas fait.

## 11.3 — Les actions ajoutées `✅`

| action | ce qu'elle fait | exemple |
|---|---|---|
| `appelés #f` | les fonctions que les appels de f désignent (liens `appelle`), en faits `à_faire`, dans l'ordre du premier appel ; une classe appelée compte par son `__init__` ; le retour compte les appels sans cible (méthode sur une valeur de type inconnu) | `appelés #2353` → « 1 fonctions appelées écrites comme faits à_faire ; 0 appels sans cible connue » |
| `membres #c type [clé=valeur]` | les nœuds de ce type rangés dans le calque c (`version_calque_members`), filtrés par un attribut, en `à_faire`, dans l'ordre du texte | `membres #2284 opération_binaire opérateur=-` |
| `<op> copier $k #n [rôle:nœud] [+rôle#r:nœud] [-rôle#r] [clé=valeur] </op>` | un nœud neuf du type de n, dans le même calque, fait des parties et des attributs de n avec ces changements (remplacer ou ajouter une partie, l'insérer au rang r, la retirer, changer un attribut) ; l'environnement l'écrit en `créer` complet pour l'exécuteur | `<op> copier $1 #2393 opérateur=- </op>` |
| `rendre lu` / `rendre non_lu` | les deux verdicts d'une vérification de lecteur, en plus de `fait` / `échec` | |

`lecteurs #s` voit aussi les imports : un `nom_importé` relié à s par `importe` (`from pkg.calc import inutile`). À la racine d'une
tâche `corriger_test`, `lancer_tests` écrit la trace de l'échec (les fonctions hors de `tests/` qu'elle nomme) comme faits `à_faire`.
Les sous-buts : `corriger_test contient examiner_fonction`, `examiner_fonction contient essayer_correction`, `retirer_si_mort contient
vérifier_lecteur`, `vérifier_lecteur contient vérifier_lecteur` (une règle-nœud d'un type vers lui-même, sans arête réflexive : D79),
`corriger_ordre contient vérifier_appel`.

## 11.4 — Le masque, remonté `✅`

Les 597 pas hors du masque du jeu v1, classés (rapport §2.2) : 511 `lire #n` d'un nœud qu'un commit a délié de son parent avant de le
relier ailleurs (aucune vue ne le montrait plus) ; 80 `créer` qui recopient toutes les parties d'un nœud plus grand que sa vue (un appel de
12 arguments, un `import_depuis` de 7 noms, un dictionnaire de 20 clés) ; 3 `lancer_tests` relancés sans modification ; 3 `créer` dont le
calque était sorti des VUS pendant la navigation. Les corrections :
1. **la ligne « déliés »** de la vue d'un calque (« déliés : #2617 (corps#26) », 3 lignes au plus) ;
2. **l'opération `copier`** (§11.3) : modifier un nœud ne demande plus de désigner chacune de ses parties ; le solveur des commits écrit
   en `copier` chaque `créer` suivi d'un `remplacer` du même nœud (la différence par rôle de rang, par `difflib` ; la copie est vérifiée :
   son extension redonne exactement les parties et les attributs du `créer`, sinon le `créer` reste) ;
3. le solveur paramètre ne relance plus `lancer_tests` sans modification ; la navigation rend visibles les nœuds de la base, puis les
   neufs, puis le calque, et recommence si l'un est sorti ;
4. un nœud neuf désigné par son nom (`lire $22`) reste `$22` dans le gabarit, pas ⟨?⟩.

Ce qui reste hors du masque est la borne de la fenêtre : une opération qui désigne plus de nœuds neufs que les 12 VUS n'en montrent (un
commit ajoute 30 éléments à une liste en une copie). Mesures : §11.7.

## 11.5 — Le jeu v2 `✅` (`poc/data/jeux/reflexion-v2/`)

Même format que le v1 (§10.9), donc lisible par `reflexion/lecture.py` (`exemples(split, JEU_V2)`) et par le pilote : une ligne = une
trajectoire ; chaque pas avec sa fenêtre, ses éléments, son masque, l'action en gabarit et pointeurs. En plus pour la recherche :
`vérité` (nom mort), `N` (le cran de la faute, le nombre de lecteurs, le nombre d'appelants), et `issue` (fonction corrigée = fautive,
texte d'origine retrouvé, nom retiré, décision juste). Le partage train / dev / test se fait par fichier (sha256 du chemin, 8/1/1) : pour
une faute, le fichier de la fonction fautive ; pour un nom mort, celui du nom ; pour l'ordre, celui de la définition. Un fichier et toutes
ses fonctions sont d'un seul côté ; le résumé le vérifie (`partage, recouvrements` : 0 fichier et 0 fonction en commun). `grammaire.json`
porte les sortes (12), les verbes (9 : `copier` en dernier), les buts et sous-buts.

## 11.6 — Les APIs de takalaya adoptées `✅` (takalaya `main` `4a0d05f`)

**Le module** : construit depuis `main` dans `poc/data/reflexion/takalaya-4a0d05f/takalaya.so`, chargé par `reflexion/module.py`
(`charger()`) ; celui de `poc/data/code_python/v3/` n'a pas ces APIs. Ce qui a changé dans l'environnement, et ce que ça retire :

| API (décision takalaya) | ce qu'elle remplace | preuve |
|---|---|---|
| `open_version(calque, own_ids=True)` (D112) | la base sauvée et rechargée avant chaque tâche (0,4 à 0,6 s) | trajectoires identiques sans rechargement |
| `version_head`, `version_calque_type`, `version_is_calque`, `version_calque_parent`, `version_parts`, `version_name`, `version_exists` (D109) | la table `Neuf` (type, calque, parties, attributs, nom de chaque nœud créé) | identiques ; les parties d'un nœud neuf montrées dans l'ordre rôle puis rang |
| `structure_parent` (D110) | l'index des parents (30,5 s pour `poc/`) | 0 différence sur 374 408 nœuds, 0,7 s |
| `version_step_count`, `rewind_to` (D111, D113) | la discipline « essai vide pour ouvrir ou rendre » | identiques ; le masque permet `rendre` et `ouvrir_sous_tâche` à tout pas |
| `import_schema` (D115) | les rôles de `résultat_de_test` redéclarés dans `schéma:réflexion` | identiques |

**Les nouvelles règles** : `ouvrir_sous_tâche` garde l'essai en cours s'il n'est pas vide et note le nombre d'étapes gardées ; `rendre
échec` revient à cette étape (même si la sous-tâche a gardé des essais entre-temps) ; `rendre fait` garde l'essai en cours. Les ids d'un
nœud neuf sont ceux de la version : `$1 = #2147483649`.

**Ce qui n'est pas adopté** :
- ~~`structure_parent` seul : il ne rend rien pour une partie qu'un calque vise alors qu'elle est rangée dans le calque au-dessus (le nom
  d'une fonction, son annotation de retour, ses décorateurs, les bases d'une classe : 4 992 nœuds de `poc/`) ; `Monde.parent` les cherche
  par un lien entrant de ces rôles ;~~ **adopté le 28 octobre** (takalaya D135, §11.9) : le complément est retiré ;
- `version_links_typed` à la place de `Etape.liens` : après un `remplacer` dans une instruction, il montre l'instruction reconstruite par
  takalaya (D78, un id neuf) là où la vue montre celle de la base et « remplacé dans la version par » ; l'adopter changerait les vues
  (369 lectures sur 2 852 dans les tests).

**Ce que le module a montré** (il vérifie les règles sur un lien écrit dans une version, D114) : un attribut sans règle est refusé —
l'enveloppe des remplacements n'écrit plus `asynchrone=False` (aucune fonction de `poc/` n'est asynchrone), le masque vérifie les
attributs de `créer_calque` ; et `code_python/differences.py` (`créer_calque`, ligne 437) est refusé pour 6 des 18 commits d'un
échantillon : ces commits sont écartés (`ouvert` pour l'agent de `code_python/`).

## 11.7 — Les mesures `✅` (jeu v2 final : `cd poc && ./lancer.sh ../.venv/bin/python -m reflexion.jeu --sha ae2d2a5 --processus 8`)

L'instantané `poc/` à `ae2d2a5` analysé par `code_python/` au commit `28cf6cd` (base de 490 099 ids), module takalaya `8792818`, module
des tests `4fafc2f49b3a` (pytest importe ce module figé : celui du `.venv` a changé pendant le travail, et un verdict gardé en cache ne
vaut que pour le module qui l'a produit) ; 1 927 tâches, 1 926 trajectoires (train 1 416, dev 240, test 270), 124 838 pas, 78 min sur 8
processus.

**La recherche** (réussie = le dernier `lancer_tests` de la racine passe ; pour le nom mort, la décision suit la vérité) :

| famille | tâches | réussies | pas (médiane / max) | impasses (médiane / max) | profondeur | fenêtre max (jetons) |
|---|---|---|---|---|---|---|
| faute | 300 | 232 (77,3 %) | 73 / 925 | 18 / 294 | 2 | 1 871 |
| nom mort | 118 | 118 | 8 / 63 | 0 / 1 | 1 ou 2 | 1 585 |
| ordre | 42 | 42 | 17 / 49 | 0 | 1 | 1 732 |

Une **impasse** = une sous-tâche rendue en échec ou un essai rembobiné. **Faute, par cran d'appel depuis le test** : 1 → 152 / 157,
2 → 69 / 111, 3 → 11 / 32 ; la fonction corrigée est la fautive dans 228 cas, le texte redevient l'original dans 212 (16 corrections
« équivalentes » : une autre inversion fait aussi passer les tests) ; fonctions examinées 3 (médiane), 8 au plus ; inversions essayées 10
(médiane), 143 au plus. **Nom mort, par vérité** : mort 25 / 25 retirés, lu 60 / 60 et appelé 30 / 30 gardés, écrit ailleurs 3 / 3
retirés puis rembobinés. **Ordre** : les deux appels échangés trouvés et corrigés dans les 42, le texte redevient l'original.

**Les familles du §10** : paramètre 733 / 735, renommage 403 / 403, remplacement 199 / 199, commits 129 / 129 (1 écarté :
`renommer_calque`, une opération neuve de `code_python/`) ; erreurs injectées corrigées 456 / 457.

**Le masque** : **124 836 / 124 838 pas (99,998 %)** ; v1 : 99,19 % (commits 96,77 %) ; commits v2 15 408 / 15 410, toutes les autres
familles 100 %.

**La fenêtre** : médiane 1 038 jetons, p95 1 565, maximum 1 886. **Le coût d'un pas** (hors `lancer_tests`) : médiane 1,50 ms, p95
2,92 ms, 99,3 % sous 5 ms ; v1 : 1,41 / 2,62 ms (la fenêtre a les lignes « déliés », le masque trois sortes de plus).

**Le partage** : par fichier (le fichier de la fonction fautive, du nom, de la définition) ; 0 fichier et 0 fonction en commun entre
train, dev et test (mesuré par le résumé).

**La preuve des retraits** (§11.6) : deux passes du même échantillon avec le même module, avant et après : 234 trajectoires des
familles du §10 (9 796 pas) et 176 des familles de recherche (4 752 pas) ont les mêmes actions, retours, éléments et verdicts ; 2
fenêtres d'un commit diffèrent par l'affichage d'un attribut en liste d'un nœud neuf (`opérateurs=['==']` → `opérateurs#1===`) ; le
masque diffère par construction (`rendre`, `ouvrir_sous_tâche` permis à tout pas).

**Le déterminisme** : une seconde passe des familles de recherche (200 trajectoires, 9 084 pas, 6 processus au lieu de 8) redonne le
jeu pas pour pas : 0 différence (action, retour, fenêtre, éléments, masque, verdict).

## 11.8 — Ce qui reste `⬜`

1. Le pilote entraîné sur le v2 (imitation, puis renforcement) ; la courbe de taille sur ces tâches.
2. Les fautes au-delà des bornes (68 / 300, surtout aux crans 2 et 3) ; les corrections équivalentes (16).
3. La famille « `**kwargs` » (des appelants fabriqués dans une base modifiée).
4. ~~`renommer_calque` dans la découpe des commits.~~ Fait le 28 octobre (§11.9, jeu v2.1).

## 11.9 — Deux points repris : le parent de structure (takalaya D135) et `renommer_calque` `✅` (rapport `docs/rapports-agents/2026-10-28-plan3-structure-parent.md`)

**Le parent de structure.** Dans `def f(x) -> int:`, le nom `f`, l'annotation `int`, les décorateurs et, pour une classe, les bases sont
rangés dans le FICHIER — la portée où Python les évalue — et la fonction les vise par un lien de structure (`f →retour→ int`). D110 ne les
voyait pas ; `Monde.parent` les complétait par une liste de noms de rôles. Décidé (D135) : la correction est dans takalaya —
`structure_parent` retient aussi un calque qui vise le nœud par un rôle de structure (la cible d'une règle `accepte` ou `ordonné`, D114 ; un
renvoi comme `hérite` n'en est pas un). Ranger ces nœuds dans la fonction (côté analyseur) est écarté : `resolve_name` chercherait
l'annotation et les décorateurs dans la mauvaise portée, et la base changerait. Mesuré sur `poc/` (490 099 ids) : 5 019 parents neufs, ceux
que le complément trouvait ; 0 changé. Le module de la réflexion est `takalaya-b25387d` ; le jeu v2 rejoué avec lui, sans complément, dans un
arbre propre : 1 926 trajectoires, 124 838 pas, 0 différence (action, retour, fenêtre, éléments, masque, issue).

**`renommer_calque` dans les commits.** Le commit écarté du v2 (`c744608`, `poc/tests/test_ecriture.py`) renomme la fonction
`test_noms_contenus_chaines_et_titres` en `test_alias_de_sortie` (takalaya D123) et réécrit son corps. La découpe range l'opération dans la
portée du calque renommé (`taches.CLES_DE_PORTEE`) ; `renommer_calque` est le 10ᵉ verbe (`environnement.VERBES`, en dernier : la 21ᵉ sorte
du pilote, `op:renommer_calque`) ; le masque le permet sur les fonctions et classes de la base visibles, dans une tâche de commit seulement
(comme `texte`) ; la vue et le chemin montrent le nom neuf (`version_name`). **Le jeu v2.1** (`poc/data/jeux/reflexion-v2.1/`, le v2
n'est pas touché) : les familles du v2 reprises telles quelles, la famille commit régénérée — 130 / 130 réussies, 0 écarté ; le commit neuf :
92 pas, tous dans le masque, le texte rendu = le texte d'après, pytest vert ; les 129 autres identiques au v2 pas pour pas, sauf le masque
qui a la clé `renommer_calque` en plus (vide sur 4 712 pas) ; 1 927 trajectoires (train 1 417, dev 240, test 270), 124 928 / 124 930 pas
dans le masque. Un échantillon de 240 tâches des autres familles rejouées avec ce code : 17 024 pas, 0 différence avec le v2.

# 12. Plan 4, le pilote sur le code (28 octobre 2026) `✅` fait · mesures en §12.6

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Code : `poc/pilote/code_gel.py`, `code_etat.py`,
`code_demonstrations.py`, `code_modele.py`, `code_entrainer.py`, `code_boucle.py` ; tests `poc/tests/test_pilote_code.py` (6) ; données
`poc/data/jeux/pilote/code/` ; modèles `poc/data/modeles/pilote-code-<taille>.pt` ; mesures `poc/data/mesures/pilote.code-*` ; journal
complet : `docs/rapports-agents/2026-10-28-plan4-pilote-code.md`. `poc/reflexion/`, `poc/code_python/`, `takalaya/` non modifiés.

**Résultat** : en boucle fermée (le pilote agit seul, le juge relance contrôle, compilation et pytest), le pilote de 2,2 M réussit **215 des
224 tâches** de dev et de test du jeu v1 (96,0 % ; le solveur écrit à la main : 224) et **308 des 367** du jeu v2 avec les tâches de
recherche (solveur : 330), avec **0 action hors du masque** par construction ; paramètre
109 / 110 (N de 1 à 30), renommage 81 / 81, remplacement 25 / 33. Repris après une erreur injectée qu'il voit échouer, il la corrige
103 fois sur 104. La courbe de taille est **plate de 0,4 M à 27 M** (213 à 215 réussies). Sur 2Wiki, le monde B des égalités : 1,9 M,
8 499 exacts (67,6 %) contre 8 414 pour le modèle d'interaction du monde B (33,4 M).

## 12.1 — De quoi on parle, sur un cas `✅`

La tâche (train, N = 5) : « ajouter le paramètre `strict` (mot-clé seul, sans défaut) à `nouvelle_portee` (poc/code_python/analyseur.py)
et passer `strict=False` à chacun de ses 5 appelants ». Le solveur du plan 3 (§10.7) la résout par des actions écrites en texte. Le
**pilote** la résout seul : à chaque pas, l'environnement (§10) lui présente l'état et la liste de ce qui est permis ; le pilote ne fait
que CHOISIR, et l'action est écrite à partir de ses choix. Exemple : dans la sous-tâche du 1ᵉʳ appelant, l'action « créer l'appel neuf »
(un appel de 4 arguments qui reçoit le mot-clé) est faite de 18 choix :

    sorte      op:créer        parmi les sortes que le masque permet à ce pas
    calque     #6347 __init__  parmi les éléments où `créer` est permis (les calques visibles)
    type       appel           parmi les 70 types que la règle `contient` du type `fonction` accepte (schéma:python)
    partie     rôle fonction   parmi les rôles que la règle `accepte` du type `appel` donne, ses attributs, FIN
    nœud       #6690           parmi les éléments visibles dont le type est dans la règle `vers` du rôle `fonction`
    partie     rôle argument   (le rang `argument#1` n'est pas choisi : c'est le suivant)
    nœud       #6693           …
    …          (3 arguments de plus, le mot-clé neuf $4)
    partie     attribut résolution
    valeur     interne         parmi les valeurs du but, les noms et attributs des nœuds visibles, les valeurs connues de la clé
    partie     FIN

L'action écrite : `<op> créer $5 appel dans=#6347 fonction:#6690 argument#1:#6693 … mot_clé#1:$4 résolution=interne </op>` — la même
que celle du solveur. Un id jamais montré, un rôle que le type n'accepte pas, une partie d'un type que le rôle refuse, une sorte que le
masque interdit : aucun n'est exprimable.

## 12.2 — L'environnement gelé `✅` (`code_gel.py`, adaptateur)

Le jeu v1 (`data/jeux/reflexion/`) a été écrit par `poc/reflexion/` au commit `9f51f22` ; depuis, ce dossier et `poc/code_python/` ont
changé (nouvelles actions, analyseur modifié : d'autres ids). L'adaptateur dépaquette ces deux paquets au commit `9f51f22` dans
`data/jeux/pilote/code/gel-9f51f22/poc/`, copie le module takalaya V3 du jeu, lie `data` et `.venv` ; les démonstrations et la boucle
fermée tournent sur ce gel. Vérifié : 490 042 ids (comme le jeu), les 1 332 tâches fabriquées identiques, et **les 1 332 trajectoires des
solveurs rejouées redonnent le jeu action et retour identiques sur 56 919 pas**. Les tests tournent sur l'environnement vivant (pour ne pas
changer ce que voient les tests de `poc/reflexion/` dans la même session pytest) ; le constructeur sait aussi écrire ses actions neuves
(`copier`, `appelés`, `membres`, verdicts `lu` / `non_lu`).

## 12.3 — L'état et la grammaire des actions `✅` (`code_etat.py`)

**L'état** est une suite d'éléments, pas un texte : les nœuds de la fenêtre (`observer()["éléments"]`, dans leur ordre) et les nœuds
neufs qu'elle ne montre plus ; le but de chaque cadre de la pile et chacune de ses valeurs (« nom = strict ») ; l'état de la tâche
(profondeur, pas, étape, écritures de l'essai, testé ou non) ; le compte des sites à faire et des sous-tâches rendues ; les 4 derniers
retours (sorte de l'action, verdict, verdict de chaque vérification pour `lancer_tests`, mots de l'erreur) ; les 3 derniers résultats
rendus (une sous-tâche finie = un élément). Un nœud porte : son type, son nom et son texte court en jetons (BPE de 4 000 appris sur les
sources), son rôle et son rang dans la vue du nœud en cours, s'il est la cible d'un cadre, un site à faire, nommé par un retour en échec,
vu récemment, et sa **provenance** (dans le fichier de la cible du cadre ? de la cible racine ?) — ajoutée après la première boucle
fermée (§12.6).

**La grammaire** (`Constructeur`) : une machine qui, pour la sorte choisie, propose à chaque décision la liste des candidats permis,
lus dans l'environnement (le masque `permis`, les règles-nœuds de `schéma:python` : `contient`, `accepte` / `ordonné` avec `au_plus`,
`vers` ; les sous-buts de `schéma:réflexion` ; les parties des nœuds à travers la version), et finit toujours sur une action complète.
Les sortes : `lire` (cible, puis une partie ou FIN), `appelants` / `lecteurs` (cible, mode SEUL / in / fichiers|portées, calque),
`chercher` (nom, calque), `ouvrir_sous_tâche` (sous-but, cible, puis des clés et leurs valeurs), `rendre` (verdict), `essayer`,
`rembobiner`, `lancer_tests`, et les opérations `créer`, `créer_calque`, `lier` (source, rôle, rang : avant une partie présente ou après
la dernière, nœud), `délier` (source, lien présent), `remplacer` (ancien, nouveau de la même famille), `renommer` (nœud, nom), plus
`copier`, `appelés`, `membres` pour l'environnement vivant. Pas de texte libre : un nom neuf d'une tâche fabriquée est une valeur du but,
pointée ; une valeur d'attribut est une valeur du but, un nom ou un attribut d'un nœud visible, ou une valeur connue de la clé (vue au
moins 2 fois dans le train : `sorte=bool`, `contexte=lecture`, `nom=args`…). Au plus 24 parties par action.

**La lecture des démonstrations** (`code_demonstrations.py`) : chaque action du solveur est lue en clés (`("noeud", 6690)`,
`("type", "appel")`…) et rejouée dans le constructeur ; la cible d'une décision est l'ensemble des candidats qui portent la clé
(« False » du but et « False » connu sont deux candidats de même clé). Exclus de l'imitation (comptés) : l'erreur injectée elle-même (la
faute de frappe, ou, pour un appelant oublié, les pas de la racine qui passent outre) — ses suites restent ; les pas qu'aucun candidat
n'exprime.

## 12.4 — Le réseau `✅` (`code_modele.py`)

Un encodeur (transformeur) sur les éléments de l'état ; un décodeur causal sur les décisions de l'action, qui lit l'encodeur ; UNE tête :
le score d'un candidat est le produit scalaire de la requête de la décision et du vecteur du candidat (l'élément encodé, le symbole, le
rang, ou la ligne d'un nœud hors de l'état). La décision d'avant entre dans la suivante par le vecteur du candidat choisi. Aucune sortie
n'a la taille d'un vocabulaire : un type, un rôle ou un sous-but nouveau est un candidat de plus. Chaque pas est lu seul : la fenêtre de
l'environnement est bornée, l'état du pilote aussi (au plus 32 nœuds de la fenêtre mesurés). Perte : −log de la probabilité totale des candidats
cibles, par décision. Inférence gloutonne, déterministe. Une décision à un seul candidat ne passe pas par le décodeur.

## 12.5 — Les deux restes du prototype sur 2Wiki `✅`

1. **Le possessif** (`pilote/pilote.py`, `possessifs`) : une règle de rendu ; la marque collée à un nom recopié par pointeur est
   réécrite d'après sa dernière lettre (« Antiochus X Eusebes » + « 's » → « Antiochus X Eusebes' »).
2. **Le monde B des égalités** : la nature de chaque valeur de `follow` (`requetes.Executeur.nature` : person, country, place,
   organization, award, work) est un trait du nœud (`etat.GENRES_DE_VALEUR`, trait `genre` du réseau) — l'information est là où le pilote
   décide, comme pour le modèle d'interaction (PLAN-AGENT §9.10) ; démonstrations : les trajectoires du monde B ; un modèle d'avant ce
   trait se charge avec sa table à zéro (mêmes sorties).

## 12.6 — Les mesures `✅`

Les tâches : celles du jeu v1 (§10.7) ; les commits sont tenus hors de l'imitation — la fenêtre d'un commit ne dit pas le texte
d'après (le but : « appliquer à X le commit « message » »), aucun pilote ne peut en déduire les opérations — et mesurés à part : **0 / 31**
(dev et test), 0 action hors du masque. Ce que mesurent les boucles : l'environnement gelé `9f51f22`, la copie du module takalaya du jeu
(sha256 `00470be1…`), pytest avec le module de l'instantané (`takalaya.so.avant-v3`) et un cache amorcé d'avant le changement du `.venv`
(05 h 10 : 4 tests de l'instantané échouent avec le nouveau module) ; toutes les boucles ont été refaites ainsi, nombres identiques ;
chaque tâche tourne dans son propre processus, tué après 900 s (un `compile()` de l'environnement sur un rendu pathologique d'un commit
raté ne rendait pas la main). Les variantes à erreur injectée ne sont pas jouées en boucle fermée telles quelles (même but, même base :
le pilote, qui ne fait pas l'erreur exprès, ferait la même chose que sur la tâche de base) ; elles servent à la reprise (ci-dessous).

**Les démonstrations** : 56 919 pas rejoués ; 1 111 exclus (≈ 1 080 erreurs injectées, ≈ 30 trous de la grammaire : un appel de plus de
9 arguments que la vue ne montre pas en entier, 3 `lancer_tests` du solveur hors du masque). Train 41 827 pas, dev 7 768 (paramètre,
renommage, remplacement).

**L'imitation** (dev forcé par l'enseignant) : actions entièrement justes 99,88 à 99,97 % selon la taille.

**La boucle fermée** (224 tâches ; le solveur : 224) — pilote 2,2 M :

| | dev | test | ensemble |
|---|---|---|---|
| réussies | 103 / 107 | 112 / 117 | **215 / 224** |
| paramètre / renommage / remplacement | 58/58, 37/37, 8/12 | 51/52, 44/44, 17/21 | 109/110, 81/81, 25/33 |
| actions hors du masque / refusées par takalaya | 0 / 0 | 0 / 0 | **0** / 0 (7 avant la correction des attributs ordonnés) |
| ses propres erreurs (un `lancer_tests` en échec) / réussies quand même | 7 / 3 | 8 / 3 | 15 / 6 |
| profondeur atteinte (0 / 1 / 2) | 14 / 81 / 12 | 21 / 75 / 21 | |
| état : éléments au plus ; fenêtre : jetons médiane, max | 32 ; 1 149, 1 817 | 31 ; 1 085, 1 802 | |

- **Par N** : paramètre réussi pour chaque N de 1 à 30 présent au dev et au test, sauf une tâche à N = 11 ; sur le train (tâches vues),
  316 / 320 de N = 1 à 29. La récursion tient : la fenêtre et l'état ne grandissent pas avec N.
- **Les échecs** (lus pas à pas contre le solveur) : 5 recopies d'un `import_depuis` de 7 noms ou plus (une partie sautée, doublée, ou un
  `commentaire#1` oublié : le fichier ne s'analyse plus) ; 4 fichiers appelants où le pilote ne fait pas `chercher` (l'import de
  l'enveloppe) — la provenance de fichier ajoutée à l'état ne l'a pas réglé ; 1 appel de 11 arguments recopié incomplet.
- **Les corrections** : une erreur que le pilote a faite lui-même est corrigée dans 6 tâches sur 15 ; le cas lu (rapport §2.10) : un
  import oublié dans un fichier, que le contrôle de la racine nomme (« import manquant dans poc/code_python/modification.py ») — le pilote
  rouvre la sous-tâche de ce fichier, fait `chercher`, écrit l'import, et la racine passe. C'est la conduite apprise sur l'appelant oublié
  (ouvrir la sous-tâche que la racine nomme), appliquée à une autre erreur. Les autres erreurs (une syntaxe cassée par une recopie) ne
  sont pas corrigées : aucune démonstration ne corrige une erreur de cette sorte (le pilote rembobine, refait la même recopie, ou rend
  « échec »).
- **La reprise après une erreur injectée** (le solveur fait l'erreur et `lancer_tests` la révèle ; le pilote reprend) : **103 / 104**.
- **Les pas** (médiane) : paramètre 50, renommage 16, remplacement 61 (le solveur : 44, 16, 43) ; 4 remplacements ratés errent jusqu'à la
  borne de 1 500 pas.
- **Le coût d'un pas** (hors `lancer_tests`, processeur, un fil) : médiane 32 ms ; réseau 70 % (19 ms : 4,5 ms d'encodeur et 2,9 ms par
  décision de décodeur, 4,9 décisions par pas), état du pilote 18 %, fenêtre et masque 10 %, exécution takalaya 2 % (0,56 ms). La carte
  n'aide pas (de petits appels : le lancement domine). Le levier est le nombre d'appels (décodeur à cache, pas de plusieurs tâches en
  lot), pas la taille.

**La courbe de taille** (même recette ; boucle fermée sur les 224 tâches) :

| configuration | paramètres | réussies | paramètre / renommage / remplacement | ses erreurs / réussies quand même | réseau par pas |
|---|---|---|---|---|---|
| 02m (d 48) | 0,41 M | 213 | 107 / 81 / 25 | 12 / 1 | 8,8 ms |
| 05m (d 64) | 0,71 M | **215** | 110 / 81 / 24 | 9 / 0 | 15,2 ms |
| 2m (d 128) | 2,23 M | **215** | 109 / 81 / 25 | 15 / 6 | 19,0 ms |
| 7m (d 256) | 9,15 M | 214 | 109 / 81 / 24 | 10 / 0 | 46,4 ms |
| 17m (d 384) | 27,1 M | 212 | 108 / 81 / 23 | 12 / 0 | 116,9 ms |

Plate dès 0,4 M : sur ces tâches comme sur 2Wiki (§9.5), la taille dépend des choix, pas du savoir, et les choix sont simples ; ce qui
manque est dans les démonstrations (aucune ne montre comment corriger une recopie cassée) et dans l'environnement gelé (pas de `copier`).

**2Wiki** (dev entier, 12 576 questions ; avant la bascule V3) :
- le possessif : à requêtes égales, phrases différentes de la référence 422 → 103 ; exact inchangé (8 365, pilote 5 M) ;
- le monde B des égalités, pilote 1,9 M : exact **8 499 (67,6 %)** (modèle d'interaction monde B, 33,4 M : 8 414, 66,9 % ; politique
  imitée : 8 521) ; exact sur chemin 97,7 % ; refus justifiés / injustifiés 2 941 / **82** (176) ; précision 89,0 % ; 0 action mal formée ;
  mêmes requêtes que la politique 12 341 / 12 508 ; sur les 1 008 égalités du monde A : 198 répondues, 122 justes, 76 fausses (modèle
  d'interaction : 182, 117, 65).
- **Après la bascule V3** (06 h 36) : les démonstrations du monde B reconverties sur les bases V3 sont identiques une à une à celles
  d'avant (dev 12 508 / 12 508, train 167 073 / 167 073 : elles ne portent aucun id) ; le même modèle remesuré sur la base V3 et l'oracle V3 :
  **8 499 (67,6 %), mêmes chiffres** ; 11,6 ms par question. Référence V3 du modèle d'interaction réentraîné : 67,0 %.


**Le jeu v2** (tâches de recherche, `data/jeux/reflexion-v2/`, gel `43544ba`, module de la réflexion `8792818`) : démonstrations
107 583 pas (4 trajectoires sur 1 797 différentes du jeu : des comptes de pytest qui varient), 1 060 exclus (920 erreurs injectées) ;
imitation 2,2 M, dev forcé 99,68 % ; boucle fermée sur 367 tâches (juge : vérifications de la racine ET `issue_de` pour la recherche —
pour un nom mort, la décision juste) :

| famille | pilote 2,2 M | solveur |
|---|---|---|
| paramètre / renommage | 110 / 110, 87 / 87 | 110, 87 |
| remplacement | 29 / 33 (v1 : 25) | 33 |
| faute injectée à trouver | 38 / 82 | 45 |
| nom mort | 40 / 40 | 40 |
| arguments échangés | 4 / 15 | 15 |
| ensemble | **308 / 367 (83,9 %)** | 330 |

0 action hors du masque. `copier` règle la recopie longue (remplacement 25 → 29). Sur la faute, 30 des 44 échecs sont des tâches que le
solveur rate aussi ; l'ordre (~30 tâches à l'imitation) reste mal appris (mauvais rangs rétablis).

## 12.7 — Ce qui reste `⬜`

1. **Le jeu v2** : fait (308 / 367) ; restent l'ordre (4 / 15), la faute (38 contre 45), la courbe de taille sur v2, le jeu v2.1.
2. **Corriger ses propres erreurs** : 6 / 15. Des démonstrations de correction depuis les états où le pilote s'est trompé (le solveur
   reprenant après `rembobiner`, une imitation corrective), ou le renforcement avec le juge pour récompense.
3. **La grammaire** : les attributs ordonnés (`opérateurs#1`, 7 refus), le texte libre d'un nom neuf (aucune tâche fabriquée n'en
   demande : le nom est dans le but ; il en faudra pour les commits et la recherche).
4. **Le coût d'un pas** : 32 ms au lieu de < 5 ms ; le réseau en prend 70 %.
5. **Sur V3** : `exits` (D116) pour `Disponibles` (2Wiki) quand le module du `.venv` l'aura ; les démonstrations du monde A
   (`data/jeux/pilote/v2/`) sont d'avant la bascule.

# 13. Plan 2, réalisation (28 octobre 2026) `✅` fait · mesures en §13.6

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Code : `poc/intellect/conversation.py` (neuf),
`poc/intellect/requetes.py` (`Lecteur`, options `chemins` / `generiques` de `Executeur`), `poc/intellect/deux_calques.py` (neuf),
`poc/intellect/interaction_trajectoires.py`, `interaction_modele.py`, `interaction_entrainer.py`, `poc/mesures/interaction_mesurer.py` ;
tests `poc/tests/test_conversation.py` (8). Données : `poc/data/calques/` (bases), `poc/data/jeux/calques/` (jeux). Rapport tenu au fil du
travail : `docs/rapports-agents/2026-10-28-plan2-calques.md`.

## 13.1 — De quoi on parle, sur un cas `✅`

Une conversation de 20 tours. Au tour 1, l'utilisateur écrit « My sister is called Paule. » ; aux tours 2 à 19, il pose des questions de
2Wiki (« Who directed Nanon (1938 Film)? », « And where did the director die? »…) ; au tour 20 : « What is my sister called? ». Le texte des
20 tours fait ≈ 3 000 jetons ; la fenêtre du modèle en lit 440 (640 moins la place de ce qu'il écrit). Avant le plan 2, le tour 1 était
perdu. Au plan 2 :
- la conversation est un **calque** de takalaya, `conversation:N`, rangé sous la racine `conversations` ; chaque tour est un **sous-calque**
  `tour:k` ; une **version** est ouverte sur le calque de la conversation, et tout ce que la conversation établit y est écrit — la base n'en
  voit rien tant que la version n'est pas versée ;
- au tour 1, le modèle écrit `<q> note my sister = Paule </q>` ; takalaya écrit le fait `affirmation{clé: my sister, valeur: Paule, tour: 1,
  exécuteur: user}` dans `tour:1` et rend `@1 [conversation › tour 1 · user] my sister = Paule` (la ligne est écrite par la règle de rendu du
  type de fait, D87) ;
- à chaque tour, chaque `follow`, `compare`, `same`, `duration` exécuté est écrit comme fait du tour, avec sa provenance (le tour, l'exécuteur,
  la requête, la base) ;
- au tour 20, la fenêtre ne contient que `<user> What is my sister called? </user>` ; le modèle écrit `<q> recall my sister </q>` ; takalaya
  rend le fait du tour 1 ; la phrase dit « Your sister is called Paule (you told me at turn 1). ».

## 13.2 — La conversation rangée dans takalaya `✅` (`conversation.py`)

**Le schéma** `schéma:conversation`, en données (aucune ligne de Rust ; une conversation est un conteneur de faits et de tours, pas une
structuration de phrases, PLAN-AGENT §8.4 point 3) : types de calque `conversations`, `conversation`, `tour` ; trois types de fait, chacun avec
sa règle de rendu :

| type de fait | qui l'écrit | parties | ligne rendue (exemple réel) |
|---|---|---|---|
| `affirmation` | `note clé = valeur` (l'utilisateur) | clé, valeur, tour, exécuteur, rang | `my sister = Paule` |
| `résultat` | l'exécuteur, après un `follow` (une par valeur) | sujet, nœud_sujet, relation, valeur, nœud, base, requête, tour, exécuteur, rang | `#367 [2wiki] Polish-Russian War · director · #108 [2wiki] Xawery Żuławski` |
| `calcul` | l'exécuteur, après `compare`, `same`, `duration` | requête, résultat, tour, exécuteur, rang | `compare #2790 #3028 → #2790 28 August 1921 > #3028 8 April 1904` |

**Un tour = une étape de la version** : `nouveau_tour` garde l'étape du tour précédent (`commit_version`) et crée `tour:k` dans la version
(`version_create_calque`) ; `rembobiner(k)` revient à la fin du tour k (`rewind_to`, au nombre d'étapes noté à l'ouverture du tour k + 1) ;
`fermer` jette la version (`drop_version`), `verser` la verse dans la base (`fold_into`). Un fait se désigne par `@k`, son rang dans la
conversation, pas par son id (dix chiffres que le modèle recopierait pour rien) ; la liste des faits est relue dans les calques des tours à
chaque lecture (`version_calque_members`, `version_parts`, `render_rules` à travers la version), pas gardée à côté.

**`recall <mots>`** : les faits dont la clé (affirmation : la clé ; résultat : le sujet et la relation ; calcul : la requête) contient tous
les mots, du tour le plus récent au plus ancien et, dans un tour, dans l'ordre d'écriture (la valeur la plus comptée d'abord), 3 au plus ;
les nœuds des faits relus deviennent citables (`follow #108 mother` après `recall director`). Exemple réel (dev, tour 14 d'une
conversation) : `recall director` rend les réalisateurs lus aux tours 13, 9 et 3, celui du tour 13 en premier. **La fenêtre ne garde que le
tour en cours** : à chaque tour, les repères lus aux tours précédents sont oubliés (`Session.nouveau_tour`) ; un id n'est citable que s'il
a été relu dans le calque.

## 13.3 — Le chemin de calque et les requêtes génériques `✅` (`requetes.py`)

**Chaque nœud rendu porte son chemin de calque** : les calques qui le contiennent, du plus haut au plus proche (le nœud lui-même s'il est un
calque à membres), sans la racine du projet. Exemples réels : `#99934 [poc › ingestion › dates.py › est_date] fonction` ; `#98903 [poc ›
ingestion › dates.py] variable FORME_DATE` ; `#490302 [résultats pytest] tests/test_dates.py::test_est_date_… : réussi (pytest, version 0)` ;
`#367 [2wiki] Polish-Russian War` (la prose de 2Wiki n'a pas de calque : le chemin est le nom de la base) ; `@1 [conversation › tour 1 ·
user]` (un fait de la conversation : son chemin relatif à la conversation, puis son exécuteur).

**Les requêtes génériques** (`Lecteur`, toute base, tout schéma ; la table des 28 relations de 2Wiki reste un raccourci de `follow`) :

| requête | ce qu'elle rend | exemple réel |
|---|---|---|
| `exits #n` | les sorties réelles : rôles de lien (rangs regroupés) et `tête/rôle/autre` des composés où n tient un rôle, comptées | `exits #367` → `pays 2 (4) ; direct/patient/agent 1 (3) ; patient 1 (3) ; publication 1 (3) ; …` |
| `follow #n <sortie> [in …]` | les valeurs d'une sortie quelconque | `follow #367 direct/patient/agent` → `#108 [2wiki] Xawery Żuławski (3)` ; `follow #99934 paramètre` → `#99938 [poc › ingestion › dates.py › est_date] paramètre base (1)` |
| `members #c [type]`, `parts #n`, `path #n`, `type_of #n` | membres d'un calque, parties d'un composé, calques au-dessus, type | `members #98873 fonction` → les fonctions de `dates.py` |
| `rules_of #t` | les règles-nœuds d'un type (D79–D86) | `rules_of #74` → `#1649 contient affectation ; … (+66)` |
| `callers #f [in …]`, `readers #s [in …]` | les fonctions qui appellent f, qui lisent le nom s (4 au plus) | `callers #99934 in poc/tests` → `#441685 [poc › tests › test_dates.py › test_est_date_refuse_un_nom_au_prefixe_de_date] fonction` |
| `resolve <nom> in #c`, `resolve <a/b/c.py>` | un nom par la portée d'un calque ; un calque par son chemin | `resolve FORME_DATE in #98873` |
| `facts #n in …` | les faits d'un calque où n tient une partie, rendus par takalaya | `facts #441685 in résultats pytest` → `#490302 [résultats pytest] tests/test_dates.py::test_… : réussi (pytest, version 0)` |
| `recall <mots>`, `note <clé> = <valeur>`, `facts` | la conversation (§13.2) | `recall my sister` |

**La portée** `in …` prend un repère lu (`in #3255`) ou un chemin de calque (`in poc/tests`, `in résultats pytest`) : un calque connu par son
nom n'a pas à être résolu d'abord. **Compatibilité** : sans les options `chemins` et `generiques` (le défaut), `Executeur` rend exactement
les sorties d'avant ; le pilote (`poc/pilote/etat.py`, `demonstrations.py`, `mesurer.py`) l'emploie ainsi et n'est pas touché.

**Pour le pilote (plan 4)** : chaque requête générique est un appel de `requetes.Lecteur` (`Lecteur(base, nom_de_base,
racines_muettes=…).executer(texte, Session())`) qui rend un `Resultat` avec ses `valeurs` (des `Valeur` : repère, nœud, texte, chemin, compte)
— la même forme que `resolve` et `follow` aujourd'hui ; les sorties d'un nœud (`Lecteur.sorties(n)` : `[(nom, cibles, compte)]`) sont la
liste que le pilote peut présenter comme éléments pointables (une sortie = un élément, la leçon du §9.5). `exits` de takalaya (D116) fait le
même calcul en Rust, mais le module du `.venv` est à 6d9d00b, qui ne l'a pas : `Lecteur.sorties` le refait en Python.

## 13.4 — La base à deux calques `✅` (`deux_calques.py`)

`poc/data/calques/code-et-tests.rkyv` (491 044 ids, 22 s) : `poc/` à l'instantané `ae2d2a5` (celui de la réflexion), analysé par
`code_python` et écrit par le module du `.venv` ; plus un calque racine `résultats pytest` (type `tâche` de `schéma:exécution`) qui contient
un fait `résultat_de_test{test: <la fonction de test>, nom_du_test, verdict, exécuteur: pytest, version: 0, empreinte}` par test de `pytest
tests` lancé sur une copie de l'instantané (449 réussis, 10 échoués, 25 sautés, 74 s : l'instantané est d'avant la bascule V3, des tests
de l'ingestion y échouent sous le module V3). Les faits sont versés dans la base.

**Le jeu** : 644 questions de deux familles, chacune lit les deux calques — `couvre` (206) : « Which test covers the function that reads
`FORME_DATE` (defined in `poc/ingestion/dates.py`), and did it pass? » ; `verdicts` (438) : « Did the tests that call `commits` (defined in
`poc/code_python/historique.py`) pass? ». Partage par le fichier de la cible (sha256 : train 544, dev 68, test 32). La politique écrite :
`resolve` du fichier, `resolve <nom> in #fichier`, (`readers`), `callers … in poc/tests`, `facts #test in résultats pytest` pour les 2
premiers tests, la phrase par gabarit (« est_date reads FORME_DATE. It is covered by test_est_date_… (passed). ») ; elle réussit les 644.

## 13.5 — La fenêtre `✅` (`interaction_modele.fenetre_du_texte`, `interaction_entrainer.exemples_d_un_texte`)

Quand le tour en cours dépasse la fenêtre (440 jetons), les échanges les plus anciens du tour (`<q> … </q> <r> … </r>`, chacun en entier)
sortent ; la question reste. Avant, un texte trop long était coupé par la gauche (la question sortait la première). Un tour qui tient est lu
tel quel, comme avant. À l'entraînement, un tour trop long devient plusieurs exemples, chacun avec la fenêtre que le modèle aurait à ce pas,
la perte ne comptant que les cibles de ce pas (test `test_la_fenetre_garde_la_question`).

## 13.6 — Les mesures `✅`

**Le modèle du plan 2** : `poc/data/modeles/interaction.plan2-e12.pt` (tokeniseur `interaction.plan2.tokeniseur.json`), la recette de la V3
(33,4 M de paramètres) de zéro, 12 époques (2 700 s, carte partagée), sur 387 445 suites (64,1 M de jetons) : les trajectoires de 2Wiki
avec chemins de calque, les tours des dialogues et des conversations de 20 tours (chacun une suite), le jeu de code répété 6 fois. Un
premier modèle à 8 époques sans les familles de code à un calque (`interaction.plan2.pt`) est décrit dans le rapport. **Le modèle en
service (`interaction.pt`, V3) n'est pas remplacé** : le plan 2 reste 0,25 point sous lui sur le dev à une question (ligne 1).

| mesure (dev de 2Wiki, base canonique, juge et oracle de la V3) | V3 (`interaction.pt`) | plan 2 |
|---|---|---|
| dev entier (12 576) : exact | 8 427 (67,0 %) | 8 395 (66,8 %) |
| exact sur chemin / précision quand il répond | 96,9 % / 89,0 % | 96,6 % / 88,7 % |
| refus justifiés / injustifiés | 2 941 / 164 | 2 951 / **159** |
| mot hors des faits / requêtes mal formées | 0,49 % / 35 | 0,72 % / 35 |
| éditabilité (100 faits changés) | 99 / 100 | **99 / 100** |
| dialogues (4 740), second tour : exact / sur chemin | 2 470 (52,1 %) / 96,6 % — le premier tour **dans la fenêtre** | 2 451 (51,7 %) / 96,4 % — le premier tour **relu dans le calque** (`recall` : 100 %) |

**Le témoin** : l'ancien modèle avec tout le code du plan 2 (options éteintes) redonne ses 12 576 conversations du dev à l'identique.
**L'écart de 32 questions** : 85 perdues, 53 gagnées ; 63 des perdues ont des requêtes que la politique n'écrit pas (une recopie abîmée
en fin de comparaison, « resolve The Rewal » pour « The Rewrite » ; une autre relation au second bond) ; mêmes requêtes que la politique :
12 176 contre 12 231.

**Le test de fin du §5** :
- **(a) les questions qui croisent deux calques** (code + résultats de tests, fichiers jamais vus à l'entraînement) : **dev 48 / 68, test
  31 / 32 (79 / 100)** ; la politique : 100 / 100. Exemple réel (dev) : « Which test covers the function that reads `TITRES_CIVILS` (defined
  in `poc/ingestion/identite.py`), and did it pass? » → `resolve poc/ingestion/identite.py`, `resolve TITRES_CIVILS in #138377`, `readers
  #138388` (→ `variantes_de_la_mention`), `callers #140842 in poc/tests`, `facts #449049 in résultats pytest`, `facts #449158 in résultats
  pytest` → « variantes_de_la_mention reads TITRES_CIVILS. It is covered by test_formes_du_titre (passed) and test_index_et_rattachement
  (passed). » Les 21 échecs : la recopie d'un nom de code jamais vu (14 à la deuxième requête : « resolve PRONOMS_OSSESSIFS », « resolve
  poc/ingestion/ingestionpedia_par_etapes.py ») ; 8 des 21 viennent du seul fichier `entites.py`. Les familles à un calque (appelants,
  lecteurs, paramètres) : dev 390 / 479, test 206 / 240. La recopie par pointeur du pilote (plan 4, §9.3) retirerait ce défaut par
  construction.
- **(b) les conversations de 20 tours** (500 du dev ; 2 652 à 4 582 jetons par conversation, moyenne 3 457, contre 440 de fenêtre ; un tour
  au plus 490) : **tour final exact 491 / 500 (la politique : 492), relu dans le calque 500 / 500, provenance citée juste 500 / 500**. Les
  affirmations écrites justes 999 / 1 000, les corrections 112 / 112 (le rappel rend la plus récente : « Actually, my brother is called
  Hortense » au tour 17 → « Your brother is called Hortense (you told me at turn 17). ») ; les questions de 2Wiki posées au milieu : 66,8 %
  (le dev entier : 66,8 %) ; les seconds tours des dialogues au milieu : 51,6 %.
- **(c) la provenance sur 100 réponses lues** (`poc/mesures/plan2.provenance.jugements.tsv` : 30 tours finals, 20 autres tours des
  conversations, 25 seconds tours de dialogue, 25 questions à deux calques ; graine 5) : **94 provenances justes, 1 fausse, 5 réponses
  sans valeur** (phrases cassées par une recopie ratée : rien n'y est affirmé). La fausse (question à deux calques, `ENTRE_MOTS`) : la phrase
  présente `fusionner_groupes_contigus`, la fonction lue par `readers` dans le calque du code, comme un test « no result », et cite un test
  sans le verdict lu dans le calque des résultats. 75 / 75 justes sur la conversation et les dialogues ; 19 / 20 sur les questions de code
  qui affirment une valeur. La cible de 100 % n'est pas tenue sur le code.

## 13.7 — Ce qui manque à takalaya `⬜` (consigné ; `takalaya/` n'est pas touché par ce chantier)

1. **`exits` dans le module du `.venv`** : D116 (`exits`, `Archive.exits`) est au commit ede3324 ; le `.venv` porte 6d9d00b, qui ne l'a pas.
   `Lecteur.sorties` refait le calcul en Python (liens par `links_typed`, composés par `occurrences_all`, `head`, `parts`, `compound_count`).
   Installer un module ≥ ede3324 dans le `.venv` le remplacerait (même forme de sortie, aux noms de rôles près).
2. **`render_rules` sur une archive** : `Archive` n'a pas `render_rules` ; la base à deux calques est donc chargée (`Takalaya.load`,
   0,3 s, 491 044 ids) pour que la ligne d'un fait soit écrite par takalaya ; sur une archive, `Lecteur.ligne_de_fait` écrit ses parties.
3. **Le parent d'un calque sur une archive par le nom** : `resolve <chemin>` cherche les racines en parcourant tous les ids une fois
   (`calque_type`, `calque_parent`, `calque_members` : ≈ 0,15 s pour 491 044 ids) ; une liste des calques racines (`root_calques()`) éviterait
   ce parcours.
4. **Les ids d'une version jetée** : sans `own_ids` (D112, absent de 6d9d00b), chaque conversation fermée laisse ses ids alloués dans la
   base des conversations ; sans effet sur les sorties (un fait se désigne par `@k`), mais la base grandit (un processus de fabrication du
   train ouvre ≈ 10 000 conversations).

## 13.8 — Ce qui reste `⬜`

1. Le pilote (plan 4, `poc/pilote/`, un autre agent) : prendre `Lecteur.sorties` et les requêtes génériques comme éléments pointables (§13.3) ;
   une conversation de plusieurs tours = un état qui relit le calque, pas qui continue l'état du tour précédent.
2. Le rappel par sens, pas par mots : `recall director` cherche le mot « director » ; « And who is the mother of the filmmaker? » demanderait
   que le modèle traduise lui-même « filmmaker » en relation (appris seulement sur les gabarits de 2Wiki).
3. La réponse d'un tour comme fait : le rappel rend la valeur la plus comptée du `follow` lu, pas la valeur que la phrase a retenue après
   un départage par la nature (11 dialogues du dev sur 4 740) ; écrire la valeur retenue demande que la phrase soit liée à un nœud.
4. Les tâches (§5 point 3) : un calque par tâche, une version par hypothèse, est le fait de l'environnement du plan 3 (`poc/reflexion/`,
   §10.2) pour le code ; ce chantier ne le refait pas pour la prose (une question de 2Wiki n'a pas d'hypothèse à rembobiner).

# 14. Plan 2 porté dans le pilote (28 octobre 2026) `✅` fait · mesures en §14.6

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Code : `poc/pilote/etat.py`, `demonstrations.py`,
`modele.py`, `entrainer.py`, `pilote.py`, `mesurer.py` ; tests `poc/tests/test_pilote_calques.py` (7). Démonstrations
`poc/data/jeux/pilote/calques/` (`fabriquer.sh`) ; modèles `poc/data/modeles/pilote-calques-<taille>.pt`. `poc/intellect/` n'est pas
modifié (il est importé : `conversation.py`, `requetes.py`, `deux_calques.py`). Journal : `docs/rapports-agents/2026-10-28-plan4-pilote-calques.md`.

## 14.1 — De quoi on parle, sur un cas `✅`

Le plan 2 fait dans le modèle texte (§13) réussit 79 questions à deux calques sur 100 ; les 21 échecs sont tous des noms recopiés de
travers : le modèle doit ÉCRIRE `resolve TITRES_CIVILS in #138377`, et il écrit « resolve PRONOMS_OSSESSIFS ». Le pilote (§9) ne recopie
rien : il désigne. Ce chantier lui donne ce que le plan 2 a donné au modèle texte, chaque fois sous forme d'éléments qu'il pointe.

Le cas de la conversation (dev, conversation n° 1000000, tour 20, « Who directed my favourite film? ») :
- le modèle texte écrit `recall my favourite film`, puis `resolve The Fj Holden` (il recopie le titre lu dans le fait) ;
- le pilote voit les 43 faits des tours 1 à 19, chacun un élément (son tour, son exécuteur, sa clé et sa valeur en jetons) ; il POINTE le
  fait `@1 [conversation › tour 1 · user] my favourite film = The Fj Holden` ; ce fait devient deux slots, le texte « The Fj Holden » et le
  tour « 1 » ; `resolve` pointe le slot de texte (le titre n'est pas dans la question) ; `follow director` ; la phrase recopie quatre
  pointeurs : « Your favourite film is [The Fj Holden] (you told me at turn [1]). The director of [The FJ Holden] is [Michael Thornhill]. »
  Le tour cité est donc celui du fait relu, par construction.

Le cas du code (« Which test covers the function that reads `TITRES_CIVILS` (defined in `poc/ingestion/identite.py`), and did it pass? ») :
`resolve` d'un intervalle de la question (le chemin), portée « sans » ; `resolve` d'un intervalle (`TITRES_CIVILS`), portée = le slot du
fichier ; `readers` du slot de la variable ; `callers` du slot de la fonction, portée = le calque présenté `poc/tests` ; `facts` du slot de
chaque test, portée = le calque présenté `résultats pytest` ; la phrase recopie le nom de la fonction, des tests, et le verdict de chaque
fait lu (« passed »). Aucun nom n'est écrit lettre par lettre.

## 14.2 — La conversation dans l'état `✅` (`etat.py`)

**Les faits sont des éléments** : au début de chaque tour, les faits des tours précédents sont relus dans les calques `tour:k` de la
conversation (`Conversation.faits`, dans la version) ; chacun est présenté (élément `G_FAIT`, né avant toute décision) par : la sorte qui
l'a écrit (`note` pour une affirmation de l'utilisateur, `follow`, `compare`, `same`, `duration`), l'écart de tour (tour en cours − tour
du fait), son rang dans son tour, sa relation (un `résultat`), sa clé en jetons (la clé d'une affirmation, le sujet d'un résultat, la
requête d'un calcul) et sa valeur en jetons (second nom). Au plus 96 (au tour 20 du dev : 44 en moyenne, 62 au plus).

**`recall` = pointer un fait** (la tête du premier argument, sur les éléments `G_FAIT`) ; la requête enregistrée est `recall @k` et le
résultat est la ligne du fait écrite par takalaya avec son chemin (`@1 [conversation › tour 1 · user] my favourite film = The Fj Holden`).
Ses nœuds deviennent des slots : la valeur d'une affirmation (nature « texte »), le tour (nature « tour »), le sujet et la valeur d'un
résultat (deux nœuds de 2Wiki, suivables, citables par `follow`). Un fait déjà relu n'est plus permis.

**`note` = deux intervalles de la question** (la clé, la valeur ; une note par tour) ; la valeur notée devient un slot de texte, que la
phrase recopie (« Noted: your sister is called [Paule]. »).

**`resolve` d'un slot de texte** : la tête du début d'intervalle pointe soit un jeton de la question, soit un slot de texte (la valeur
d'une affirmation relue).

**La phrase** : le tour ne se recopie que juste après « turn », pour que la provenance citée soit celle du fait relu.

## 14.3 — Les lectures génériques dans l'état `✅` (`etat.py`, `SortiesGeneriques`)

- **Les sorties d'un nœud d'une base à calques** sont celles que takalaya rend : `exits` (D116), chaque rôle rangé ramené à son rôle
  général par `general_role` (`corps#1`, `corps#2` → `corps`), un composé où le nœud tient un rôle écrit `tête/rôle/autre`
  (`résultat_de_test/test/verdict`). Chacune est un élément (`G_SORTIE`, son nom en jetons), comme les relations de la table de 2Wiki ;
  `follow` en pointe une. Vérifié : même liste que `Lecteur.sorties` (Python) sur 615 nœuds tirés de la base à deux calques, et sur tous les
  nœuds de la petite base des tests.
- **Les sortes d'action à arguments pointés** : `callers`, `readers` (un slot qui a des appelants / des lecteurs — deux drapeaux lus dans
  la base —, puis une portée), `facts` (un slot, puis une portée obligatoire), `members` (un slot qui est un calque), `parts` (un composé),
  `path` (un slot). La politique écrite n'emploie ni `members`, ni `parts`, ni `path` : ces trois sortes sont permises et exécutables,
  jamais démontrées.
- **La portée** (une tête de plus) : « sans portée » (un élément `G_SANS`), un calque présenté d'avance (`G_CALQUE` : les racines de
  `root_calques` qui ne sont ni muettes ni des schémas, puis les dossiers sous les racines ; sur la base à deux calques : `résultats pytest`,
  `poc`, `poc/code_python` … `poc/tests`, `poc/ingestion/regles` : 11 calques), ou un slot qui est un calque à membres. La requête écrite garde la forme de la
  politique : `callers #f in poc/tests`, `resolve FORME_DATE in #98873`.
- **Le fait d'un calque lu par `facts`** devient un slot (nature « fait », sa ligne rendue par takalaya) ; la phrase en recopie la partie
  qu'une phrase dit, par une règle de rendu (`résultat_de_test` → son `verdict`, « réussi » → « passed ») — comme le possessif (§12.5),
  takalaya donne la valeur et une règle l'écrit. Le verdict ne se recopie qu'entre parenthèses, et seulement le fait lu pour le test
  recopié juste avant.
- **La provenance de chaque nœud** : son chemin de calque en jetons (second nom : « poc › ingestion › dates.py › est_date ») et sa racine
  (un trait). Un nœud venu d'un fait relu porte la racine « conversation » et l'écart de tour du fait.
- Un « (+3) » d'une liste coupée devient un slot nombre, recopié seulement devant « more ».

## 14.4 — Ce qui ne change pas `✅`

Sur la prose de 2Wiki hors conversation, l'état, le masque, les blocs et la séquence sont ceux d'avant (aucun élément neuf ; les traits
neufs valent 0). Un modèle d'avant le plan 2 se charge (`modele.adapter_etat` : tables agrandies complétées par des zéros, sortes neuves à
−10⁴) : sur 3 000 questions du dev, `pilote-1m-mondeB.pt` rend avec le nouveau code les mêmes requêtes et les mêmes phrases que l'ancien
code (corrigé du seul défaut ci-dessous), 3 000 / 3 000.

**Un défaut du pilote d'avant, corrigé** : la phrase avec cache (`Pilote._phrases`, celle des mesures) ne donnait pas le trait « genre »
(monde B) d'un nœud recopié, alors que l'entraînement le donne. 39 phrases sur 3 000 changent avec `pilote-1m-mondeB.pt` ; celles lues
sont réparées (avant : « Louis, Grand Dauphin's spouse is Louis, Grand Dauphin, whose father is Louis, Grand Dauphin » ; après : « Maria
Luisa of Savoy's spouse is Philip V of Spain, whose father is Louis, Grand Dauphin »).

## 14.5 — Les démonstrations `✅` (`demonstrations.py --mode tours | code`)

Les trajectoires de la politique du plan 2 (`data/jeux/calques/`) rejouées et traduites en actions pointées ; chaque conversation (ou
dialogue) est rejouée dans une conversation neuve rangée dans takalaya, un tour après l'autre, pour que les faits relus soient ceux que le
pilote a lui-même écrits. `recall <mots>` devient le pointeur vers le fait que la politique relit en premier. Contrôle : la phrase de la
référence rendue depuis les pointeurs.

| jeu | tours (enregistrements) | couverture du masque hors pas vides | phrase rendue = référence |
|---|---|---|---|
| conversations du train (6 000 × 20 tours, `2wiki-tout`) | 119 849 | 100,0 % | 119 849 / 119 849 |
| dialogues du train (les 80 000 premières lignes : 34 581 dialogues) | 69 162 | 99,999 % (1 intervalle, 1 `recall` vide) | 69 162 / 69 162 |
| conversations du dev (500 × 20) | 9 972 | 100,0 % | 9 972 / 9 972 |
| code train / dev / test | 3 885 / 547 / 272 | 100,0 % (0 résultat différent de la référence) | 3 885 / 547 / 272 |

Les pas vides sautés sont, comme au §9.4, des `follow` vers une relation que le nœud n'a pas (le masque l'interdit d'avance).

**Trois règles de masque ajoutées après la première mesure** (lues sur les échecs du point de l'époque 4, 88 / 100 questions à deux
calques ; chacune : takalaya dit ce qui est permis) :
1. dans une base à calques, **`resolve` n'est permis que sur un intervalle que takalaya résout** sous une portée permise (`Etat.resolubles` :
   SANS → `Lecteur.par_chemin`, un calque → `resolve_name`), qui ne coupe aucun mot de la question et contient une lettre — « resolve
   poc/tests/test_code_py » (un chemin coupé, 6 questions), « resolve p in #490071 » (« p » de « p|ar|ame|ters ») ne sont plus exprimables ;
2. **le verdict d'un fait ne se recopie qu'après le nœud pour lequel il a été lu** (`pilote.copiables`) — le pilote ne peut plus écrire
   « _preparer (passed) » avec le verdict lu pour un autre test ;
3. **un `facts` qui ne rend rien produit un slot « no result »** rattaché au nœud lu (12 exemples de « (no result) » seulement au train :
   l'absence lue est recopiée comme une valeur).

**Un défaut de mes démonstrations, corrigé** : un nom d'une lettre (le paramètre `r`) n'était pas découpé en pointeur (la règle des
2 caractères de la prose) ; 105 des 1 156 questions « paramètres » du train écrivaient leur premier paramètre en jeton, et le pilote v1
écrivait « g » pour « graphe » (18 échecs). Dans une base à calques, un nom se recopie dès 1 caractère ; v2 entraîné sur ces démonstrations.

## 14.6 — Les mesures `✅`

**Le modèle** : `poc/data/modeles/pilote-calques-1m.pt` (v2), 1 990 799 paramètres (d 128, 4 couches, la taille de la référence), de zéro,
8 époques (≈ 20 min, carte partagée), 375 930 démonstrations : 2Wiki monde B 167 073, tours de conversations 119 849, tours de dialogues
69 162, code 3 885 répété 6 fois. Même tokeniseur que le pilote de 2Wiki (6 000 entrées). `pilote-calques-1m.v1.pt` : le premier,
entraîné avant la correction des noms d'une lettre et du « no result ».

| test de fin du §5 | modèle texte du plan 2 (33,4 M, §13.6) | **pilote v2 (2,0 M)** |
|---|---|---|
| (a) questions à deux calques, dev + test (fichiers jamais vus) | 79 / 100 (dev 48 / 68, test 31 / 32) | **100 / 100** (68 / 68, 32 / 32) ; la politique : 100 |
| (a) familles à un calque (appelants, lecteurs, paramètres) | 596 / 719 | **716 / 719** (2 échecs de la politique elle-même : liste coupée à 8 ; 1 nom de 44 jetons) |
| (a) mêmes requêtes que la politique / requêtes mal formées | — | 547 / 547 au dev, 271 / 272 au test / **0** |
| (b) 500 conversations de 20 tours : tour final exact | 491 / 500 | 490 / 500 (v1 : 492) ; la politique : 492 |
| (b) relu dans le calque / provenance citée juste | 500 / 500 · 500 / 500 | **500 / 500 · 499 / 500** (v1 : 500 / 500) |
| (b) affirmations / corrections écrites justes | 999 / 1 000 · 112 / 112 | 999 / 1 000 · 112 / 112 (v1 : 1 000 / 1 000) |
| (c) provenance, 100 réponses lues (`poc/mesures/pilote-calques-1m.provenance.jugements.tsv`) | 94 justes, 1 fausse, 5 sans valeur | **100 justes** |

**Les échecs du (b)** : les 8 tours finals que la politique rate aussi (3 manques, 3 faux de la base, 2 égalités), plus deux : la
conversation 1000351, où le pilote a noté au tour 1 une valeur coupée (« You'Ve Got To Walk It Like You Talk It Or You » pour un titre de 14
mots qui continue par « 'Ll Lose That Beat ») — au tour 20 il relit bien ce fait, mais la phrase bâtie sur la valeur abîmée se casse (« (y:ou
told me at turn 1) ») : c'est le seul défaut de provenance des 500 ; et une conversation où le pilote refuse le réalisateur d'un film relu.
Le relu dans le calque est 500 / 500 : `recall` est un fait pointé, jamais des mots.

**Les fiches du (c)** (même tirage que pour le modèle texte : graine 5, 30 tours finals, 20 autres tours, 25 seconds tours de dialogue,
25 questions à deux calques) : chaque valeur de chaque phrase est dans une ligne lue dont le chemin est le bon — le tour cité est celui du
fait relu, et le bon (les 4 corrections des 30 finals comprises : tours 10, 3, 2, 17) ; le sujet d'un second tour est relu dans
`[conversation › tour k · follow]` du tour précédent ; chaque verdict vient de `facts` dans `[résultats pytest]` pour ce test, et les 4
« (no result) » d'un `facts → none` lu pour ce test. 10 réponses que le juge compte fausses ont une provenance juste (« MMani C. Kappan »,
« MBS », « Disease » : la valeur est fausse ou inattendue, mais elle vient de la base). Réserve : le tirage ne contient pas la conversation
1000351.

**La non-régression sur le dev de 2Wiki** (12 576 questions, base canonique, oracle du monde B, même juge) :

| | référence `pilote-1m-mondeB.pt` (corrigée du genre, §14.4) | pilote v1 | **pilote v2** |
|---|---|---|---|
| exact | 8 502 (67,6 %) | 8 496 (67,6 %) | 8 493 (67,5 %) |
| exact sur chemin / précision | 97,7 % / 89,0 % | 97,7 % / 89,0 % | 97,6 % / 89,1 % |
| refus justifiés / injustifiés | 2 944 / 80 | 2 933 / 95 | 2 941 / 108 |
| mots hors des faits / défauts d'écriture | 0,13 % / 15,47 % | 0,10 % / 15,48 % | 0,11 % / 15,71 % |
| mêmes requêtes que la politique (12 508) | 12 341 | 12 307 | 12 326 |
| actions mal formées | 0 | 0 | 0 |
| éditabilité (100 faits changés, natures données) | 99 / 100 | 100 / 100 | 99 / 100 |

Le pilote qui sait aussi converser et lire le code perd 9 questions du dev (−0,07 point) et refuse à tort 28 fois de plus. Le dev reste au
niveau de la politique imitée (66,7 % en monde A, §9.4 ; la référence du monde B est elle-même à 19 questions de sa politique).

**Un second point de taille**, `pilote-calques-05m.pt` (654 863 paramètres, d 64, 3 couches, même recette) : deux calques 100 / 100,
familles à un calque 716 / 719 (mêmes échecs) ; conversations : tour final 489 / 500, relu 499 / 500, provenance 498 / 500 ; dev de 2Wiki
8 474 (67,4 %), refus injustifiés 142. Le code ne bouge pas avec la taille ; la conversation et le dev perdent un peu à 0,65 M.

**Les dialogues à deux tours** (4 740 du dev, le second tour relu dans le calque) : second tour exact 2 481 (52,3 %), sur chemin 97,6 %,
refus injustifiés 8, relu par `recall` 100 % (modèle texte du plan 2 : 2 451, 51,7 %, sur chemin 96,4 %). Le pilote d'avant ne prenait pas
les dialogues en charge (§9.7 point 1).

**Le coût** : 107,95 éléments lus et 29,6 pas du réseau par question du dev (comme la référence) ; 30 ms par question (carte et processeur
partagés avec d'autres entraînements ; la référence, remesurée plus tôt dans la journée sous une autre charge : 14 ms — les deux ne se
comparent pas) ; une
conversation de 20 tours ≈ 4 400 jetons de texte, dont aucun n'est relu : chaque tour lit sa question et au plus 96 faits.

## 14.7 — Ce que ça apprend `🔸` proposé

1. **La recopie était le défaut du modèle texte, le pointeur le retire** : 79 → 100 sur les questions à deux calques, 596 → 716 / 719 sur
   les familles à un calque, avec 17 fois moins de paramètres.
2. **Les échecs restants sont des intervalles** (la valeur notée coupée, le nom de 44 jetons) : l'intervalle de la question est le seul
   choix du pilote qui ressemble encore à une recopie. Pour un nom de la base, takalaya le contraint (intervalle résoluble) ; pour une
   valeur dite par l'utilisateur, rien ne le contraint — une règle possible : une valeur notée finit à une limite de phrase (proposé, non
   fait).
3. **Les règles de masque de la phrase** (verdict à sa place, tour après « turn ») font de la provenance une propriété de construction,
   pas un apprentissage ; la même idée s'applique à toute valeur dont takalaya sait de quel nœud elle a été lue.

## 14.8 — Ce qui reste `⬜`

1. `members`, `parts`, `path` sont permis et exécutés mais jamais démontrés (la politique écrite ne les emploie pas) : à essayer avec des
   tâches qui en ont besoin.
2. Les sorties génériques ne sont présentées que pour une base à calques ; sur la prose de 2Wiki, la table des 28 relations reste le
   raccourci (les `exits` de la prose ajouteraient des éléments que la politique n'emploie pas).
3. `QUESTION_MAX` (96 jetons) et `ETENDUE_MAX` (48) bornent les noms de code les plus longs (le nom de 44 jetons).
4. La taille : deux points ; la courbe complète n'est pas refaite.

# 15. Plan 4, le pilote sur le code : vitesse, correction de ses erreurs, renforcement (28–30 octobre 2026) `✅` fait · mesures en §15.5

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Suite du §12. Journal complet :
`docs/rapports-agents/2026-10-28-plan4-pilote-code-renforcement.md`. Code : `poc/pilote/code_rapide.py` (inférence pas à pas),
`code_vitesse.py` (banc du réseau), `code_correcteur.py` (imitation corrective), `code_renforcer.py` (renforcement) ; `code_etat.py`,
`code_boucle.py`, `code_demonstrations.py`, `code_entrainer.py` modifiés. Jeu : v2 (le v2.1 ne diffère que par un commit, hors de
l'imitation). Les sous-sections sont écrites au fil du travail (§15.1 et suivantes).

## 15.1 — Le coût d'un pas `✅` (`code_rapide.py`, `code_etat.py`)

**De quoi on parle** : un pas = l'environnement rend la fenêtre et le masque, le pilote en fait son état, le réseau choisit l'action
décision par décision, l'environnement l'exécute (hors `lancer_tests`). Avant : 18,1 ms médiane (2,2 M ; 60 tâches du dev v2, 4 ouvriers),
dont 11,7 ms de réseau — `PiloteCode.scorer` refaisait tout le décodeur sur toutes les décisions déjà prises à chaque décision.

Fait (mêmes poids, mêmes choix) :
1. le décodeur garde ses clés et valeurs (l'attention est causale) ; les clés et valeurs de l'attention croisée sur l'état une fois par
   pas ; le plongement d'une ligne de l'état gardé d'un pas à l'autre ; une décision forcée entre dans le décodeur avec la suivante ;
2. la même inférence en numpy (`RapideNumpy`) : pour un réseau de d = 48, un appel torch coûte 5 à 30 µs, le calcul moins d'une ; les
   produits en numpy (OpenBLAS), la norme, GELU et softmax par torch sur la mémoire du tableau, l'affine des normes replié dans la couche
   linéaire qui suit ; deux candidats identiques calculés une fois (même score, l'argmax prend le premier) ;
3. l'état : ce qui ne change pas pour un nœud de la base (type, fichier, appelants, nom, parties dans la base, attributs) lu une fois par
   tâche ; un nœud neuf une fois par génération de la version (elle ne change qu'aux retours arrière, quand des ids sont rendus) ; le
   constructeur garde ses décisions et ses listes le temps du pas ; les jetons d'un retour long lus sur un préfixe (vérifié : 0
   différence sur 19 885 textes) ;
4. le plus petit modèle qui tient le score (§15.2) : 0,41 M.

**Vérifié** : 0 trajectoire différente sur v1 (224 tâches, 13 553 pas) et sur v2 (367 tâches, 32 316 pas) entre l'ancienne et la nouvelle
voie à poids égaux. **Mesure** (mêmes 60 tâches, mêmes conditions) : 2,2 M 18,1 → 8,05 ms ; **0,41 M 5,56 ms** (p95 10,2) : réseau 2,1,
état du pilote 1,4, fenêtre et masque 1,26 (l'environnement gelé), exécution 0,27. La cible de 5 ms (§4.5) n'est pas tenue de 0,6 ms ;
banc du réseau seul (machine calme) : 0,41 M 1,43 ms par pas.

## 15.2 — La courbe de taille sur v2 `✅`

0,41 M 311, 0,71 M 316, 2,2 M 308, 9,2 M 314 réussies sur 367 (solveur 330) : plate. Retenu : 0,41 M (d 48, 2 + 1 couches).

## 15.3 — Les arguments échangés `✅` (`code_etat.nom_du_but`, `code_demonstrations.variantes_d_ordre`)

Un trait de nœud : son nom est-il une valeur du but du cadre (« debut » et `premier=debut`), ou la porte-t-il comme mot (« texte_source » et
`premier=texte`) ; et 56 tâches d'ordre de plus au train (la même fabrique, deux autres appels échangés). Ordre 7 → 9 / 15.

## 15.4 — Corriger ses propres erreurs : l'imitation corrective `✅` (`code_correcteur.py`)

Les états d'erreur sont ceux du pilote sur le train (la boucle gloutonne en donne 4 hors faute : il connaît le train ; des tirages à
température 1,5 en donnent 124 épisodes) ; la trajectoire est rejouée jusqu'au `lancer_tests` en échec, le correcteur joue ce que le
solveur ferait de là (rembobiner et refaire la sous-tâche ; la rendre « échec » et la rouvrir si elle a gardé des écritures ou a été
ouverte sans ses arguments ; à la racine, ouvrir la sous-tâche que le contrôle nomme). 161 corrections sur 328 états, 2 241 pas. Le pilote
réentraîné avec : 322 / 367 (ordre 12 / 15) ; **ses erreurs hors faute rattrapées 1 / 8 → 8 / 13** (graine 1 : 307 → 319, 2 / 14 →
4 / 11). Une deuxième itération (corrections tirées du modèle corrigé) : 316, rien n'en est gardé. Sur v1 (sans `copier`), la même
chaîne dégrade : 215 → 207 / 224 (l'appel recopié reçoit le mot-clé plusieurs fois) — expliqué et corrigé en §15.7 (218).

## 15.5 — Le renforcement `✅` (`code_renforcer.py`)

Récompense : 1 si le juge déclare la tâche réussie, moins 0,001 par pas. 175 tâches du train (ratées ou à erreur hors faute, et 100
réussies), 6 tirages chacune (température 1,5, graine sha256 par tâche, itération et tirage : rejouable) ; avantage = récompense moins la
moyenne des autres tirages de la tâche ; mise à jour sur le processeur (rejouable), ancrée par la perte d'imitation. **Premier essai, avec
les avantages négatifs : le dev forcé de l'imitation tombe de 99,71 à 91,56 % en une itération — arrêté.** Retenu : seulement les tirages
d'avantage positif (le pilote s'imite là où un de ses tirages a fait mieux), une passe, taux 3e-5. Trois itérations : tirages réussis
60,1 → 62,9 %, dev forcé 99,55 % ; **en glouton, train 904 → 915 / 973, dev + test 322 → 325 / 367 (0 perdue), remplacement 33 / 33** —
de l'ordre de l'écart entre deux graines, mesuré sur une seule. Modèle final : `data/modeles/pilote-code-v2ocr-02m.pt`.

**Bilan du pilote final** (0,41 M, v2) : 325 / 367 (solveur 330 ; départ 2,2 M : 308) ; ses erreurs rattrapées 51 / 93 (départ 41 / 100),
hors faute 8 / 11 (départ 3 / 18) ; pas 5,01 ms médiane (départ 18,1) ; 0 action hors du masque.

## 15.6 — Ce qui reste `⬜`

1. Le pas : 5,01 ms médiane, 8,3 p95 ; réseau 2,0 ms (le nombre d'appels), état 1,25, environnement gelé 1,45 (hors de ce chantier).
2. ~~Le renforcement sur une seconde graine~~ (trois graines : +2,0 ± 2,6, §15.10) ; la faute (43 / 82, solveur 45 ; §15.8).
3. Le correcteur ne sait pas remonter au cadre fautif quand l'erreur est hors du cadre où le test échoue (167 états sur 328).
4. ~~L'imitation corrective sur v1 (§15.4).~~ Expliquée et corrigée (§15.7).

## 15.7 — La dégradation sur v1 expliquée : le vecteur du choix précédent `✅` (1ᵉʳ novembre 2026, `code_correcteur.appliquer_correctifs`)

Journal : `docs/rapports-agents/2026-11-01-pilote-code-v1-et-graines.md`. **Le constat** (§15.4) : réentraîné avec l'imitation
corrective, le 2,2 M de v1 passe de 215 à 207 / 224 ; dans les 11 tâches perdues (toutes « paramètre »), l'appel neuf reçoit le mot-clé
neuf trois ou neuf fois (`mot_clé#1:$4 mot_clé#2:$4 mot_clé#3:$4`, « keyword argument repeated »). **Ce n'est pas le correcteur** : aucune
des 6 208 actions de correction (ni des 183 000 des démonstrations v1 et v2) ne place deux fois le même nœud.

**La cause, sur un cas** (test, `raison_hors_masque`, pas 10) : après `résolution=interne`, la décision « une partie de plus ou FIN »
donne FIN 0,73 (2m) mais `mot_clé` 0,76 (2mc), alors que l'état est identique ligne pour ligne à celui de la démonstration et qu'en
forçage les deux modèles donnent FIN sur les 3 835 décisions de ce genre. La valeur `interne` est portée par deux candidats (le symbole
connu `val:résolution=interne` et l'attribut lu sur l'appel visible) ; l'imitation fait entrer dans la décision suivante le vecteur de la
PREMIÈRE cible (`code_entrainer.assembler`, `cibles[0]`), la boucle fermée celui que l'argmax prend — ici l'autre (probabilité 1,000).
Sur v1, l'argmax tombe sur une autre cible que la première dans **4 506 des 7 402** décisions à plusieurs cibles (31 % des pas) ; sur v2,
2 945 sur 8 145 (8 % des pas). La décision qui suit voit un vecteur jamais vu ; les corrections n'ont rien appris de faux, elles ont
déplacé un point que rien ne tenait. Le **masque** laissait passer l'erreur : `_cibles_du_role` propose un nœud déjà placé dans l'action.

**Corrigé** (à l'exécution ; à reporter dans `code_boucle` / `code_rapide` / `code_etat`, rapport §5) : le vecteur qui entre dans la
décision suivante est celui du premier candidat de même clé (« précédent ») ; un nœud déjà placé n'est plus une cible (« masque »).
**Mesuré** : v1 2mc 207 → **218** (précédent ; paramètre 110 / 110 ; 0 perdue contre le 2m), 217 avec le masque en plus (la 218ᵉ était
une réussite fausse du juge : un sixième argument en trop que pytest ne voit pas) ; v1 2m 215 → 215 ; v2 pilote final **325 → 325**
(38 trajectoires changent : `sorte=bool` écrit comme le solveur ; les 45 actions à nœud répété disparaissent).

## 15.8 — La famille faute : ce qui manque `🔸` proposé

Des 39 échecs du pilote final (43 / 82), 34 sont des tâches que le solveur rate aussi (28 fautes hors des bornes de 8 fonctions, 6
corrections « équivalentes ») : l'imitation ne peut pas faire mieux que la recherche imitée. 5 sont au pilote seul : 3 mauvais inverses
écrits, 2 fonctions hors de `tests/` abandonnées. Sur toutes les inversions, le pilote écrit une autre valeur que le solveur dans 8 % des
essais (214 / 2 649 au dev et au test), le plus souvent la valeur ACTUELLE recopiée (le site porte `+`, il écrit `+`). Les démonstrations
ne manquent pas (3 882 inversions au train) ; deux traits manquent dans l'état (`code_etat.py`, non modifié) : sur le candidat `valeur`
d'un `copier`, « égale à la valeur actuelle de cette clé sur la source » ; sur un nœud, « son fichier est sous `poc/tests/` ».

## 15.9 — Le p95 du pas : l'état du pilote, pas le réseau `🔸` proposé

Les pas au-dessus du p95 (8,3 ms) sont surtout des `lire` et des `ouvrir_sous_tâche` (105 sur 136) : la fenêtre change de nœud, l'état du
pilote y coûte 4,7 ms (1,3 ailleurs) — `ligne_de_noeud` refait ~19 lignes par pas et relit `env.parties` 8 fois par pas,
`sortes_permises` calcule la première décision des 15 sortes (profil d'une boucle fermée, 994 pas). La fusion des appels du réseau à
nombres identiques (`torch.layer_norm` et `gelu` natifs au lieu de leurs enveloppes, `np.clip` évité, le décodeur d'une décision sans
masque) : 0 décision différente au bit près sur 6 873, 0 trajectoire différente sur 60 tâches, −6 % du réseau en médiane et −8,6 % au p95
(machine calme), soit 2 à 4 % du pas ; proposée pour `code_rapide.py`, non appliquée. Le levier du p95 est dans `code_etat.py` (garder la ligne d'un nœud tant que sa
version et sa vue n'ont pas changé). Rapport : `docs/rapports-agents/2026-11-01-pilote-code-v1-et-graines.md` §6.

## 15.10 — Le renforcement sur trois graines : pas de gain démontré `✅` mesuré

Même recette qu'en §15.5 (175 tâches du train, 6 tirages à température 1,5, avantages positifs seuls, 3 itérations), avec les correctifs du
§15.7 dans toutes les boucles et une perte qui compte la probabilité de la clé tirée (tous ses candidats) : dev + test, imitation
corrective → renforcé, graine 0 : 322 → 322, graine 1 : 320 → 321, graine 2 : 312 → 317 ; moyenne 318,0 ± 5,3 → 320,0 ± 2,6, **gain
+2,0 ± 2,6** (12 tâches gagnées dont 9 fautes, 6 perdues ; test des signes p = 0,24). Le +3 du §15.5 est dans ce bruit. Le renforcement
resserre les graines mais ne se distingue pas du bruit sur trois graines. Rapport : `docs/rapports-agents/2026-11-01-pilote-code-v1-et-graines.md` §3.

# 16. Plan 4 × plan 2 : le pilote de 2Wiki sans la table figée (28–30 octobre 2026) `✅` fait · mesures en §16.5

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Suite du §14. Code : `poc/pilote/sorties.py` (neuf),
`etat.py`, `demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`, `mesurer.py` ; tests `poc/tests/test_pilote_sorties.py` (5).
`poc/intellect/` n'est pas modifié (importé). Démonstrations `poc/data/jeux/pilote/generique/` (`fabriquer.sh`). Journal complet :
`docs/rapports-agents/2026-10-28-plan4-pilote-sorties-generiques.md`.

## 16.1 — De quoi on parle, sur un cas `✅`

Sur 2Wiki, le pilote v2 suit une relation en choisissant l'un de 28 noms (`director`, `mother`…) que la table du banc
(`RELATIONS_TAKALAYA`) traduit en rôles, avec des règles cachées : le nœud étendu à ses graphies (alias dans les deux sens, englobant
`dans`), le repli `precise` / `generalise`, les rôles stricts (`mother` = `mere`, jamais `parent`), l'union de plusieurs têtes (`educated
at` = `study`, `graduate`, `attend`…). Sans la table, les sorties d'un nœud sont celles que la base a (`sorties.SortiesDeLaProse`) : ses
rôles de lien (`naissance`, `nationalite`, `alias`…) et chaque couple (verbe, rôle) d'un composé où il tient un rôle, écrit `tête/rôle du
nœud/autre rôle`. Le film « Polish-Russian War » (#367) a la sortie `direct/patient/agent` (il est le patient d'un `direct`) ; la suivre
rend Xawery Żuławski (3), comme `follow #367 director`. Xawery Żuławski a 27 sorties, dont `parent/enfant/mere` (Małgorzata Braunek, 2) et
`parent/enfant/pere`.

## 16.2 — Les sorties et la conversion des démonstrations `✅`

- **Présentées** : les 48 plus comptées (la sortie voulue par la politique est au rang < 32 dans 99,4 % des pas du dev, < 40 dans 99,8 %) ;
  seuls les faits de compte positif comptent ; ordre déterministe (compte, nombre de valeurs, nom). **Suivre** une sortie : ses valeurs,
  la plus comptée d'abord, graphies d'une même valeur regroupées (`Executeur.regrouper`), 5 au plus. Rien d'autre : suivre `alias`,
  `generalise`, `precise`, `dans` est une action du pilote.
- **Le réseau ne voit aucune relation de la table** (ni les 28 éléments de relation, ni le sac de relations d'un nœud) ; un nœud porte ses
  sorties (un élément chacune, son nom en jetons) et, en second nom, la sortie qui l'a atteint ; un fait de conversation `résultat` a pour
  clé le nom de sa sortie puis son sujet.
- **La conversion** : chaque `follow #n R` de la politique devient une sortie de la « carte » de R (ses rôles de lien et ses (tête, rôle du
  sujet, rôle de l'objet)) dont la valeur en tête est celle de la table, les sorties strictes de la table d'abord ; sinon une graphie puis
  une sortie de la carte ; sinon la trajectoire est perdue. La carte ne sert qu'à convertir et à mesurer.
- **La couverture** (dev, 27 903 pas `follow` non vides) : 97,9 % en une sortie, 1,3 % en deux (alias 118, generalise 153, precise 101,
  dans 3), **99,27 %** au total ; 204 non exprimables (0,7 %) : la table additionne plusieurs sorties ou graphies (85), un alias entrant
  (71 : la table suit les alias dans les deux sens, un alias entrant n'est pas une sortie du nœud), sortie au-delà des 48 (34), valeur pas
  en tête (14). Même liste de valeurs que la table 26 888 / 27 324 ; égalité en tête différente 232. Démonstrations du dev : 12 304 (table
  12 508) ; conversations du dev : 9 851 tours (table 9 972).

## 16.3 — La valeur notée et les bornes de longueur `✅`

- **La valeur de `note` finit à une limite de phrase ou de syntagme** (`Etat.fins_de_valeur` : le jeton suivant est « . », « , », « ; »,
  « : », « ! », « ? », ou la question est finie) ; masque du pilote et de l'entraînement. « My favourite film is You'Ve Got To Walk It Like
  You Talk It Or You'Ll Lose That Beat. » : seule fin permise « Beat » ; la coupure du v2 (« … Or You ») n'est plus exprimable. Mesure
  avec le v2 inchangé : 2 phrases changées sur 10 000 tours (conversation 1000351), affirmations 1 000 / 1 000, tour final 491 / 500,
  provenance citée juste **500 / 500** (avant 499).
- **Les bornes** : `ETENDUE_MAX` 48 → 64, `QUESTION_MAX` 96 → 128. Le plus long nom de la base de code fait 44 jetons, la plus longue
  question 95 : les bornes ne bloquaient encore rien. Coût mesuré nul (21 044 intervalles résolubles dans les deux cas, `permis` 6,1 contre
  6,5 ms) ; questions de code refaites avec le v2 : identiques, 716 / 719 et 100 / 100. L'échec restant (95 jetons, « resolve texte ») ne
  vient pas des bornes : la question est plus longue que toutes celles de l'entraînement (82).

## 16.4 — Un défaut de présentation : deux sorties aux mêmes mots, un seul vecteur `✅` corrigé

Le réseau lit le nom d'un élément comme la moyenne des vecteurs de ses jetons, donc sans leur ordre. En un seul nom, `parent/enfant/pere`
(le père du nœud) et `parent/pere/enfant` (ses enfants) avaient le même vecteur, comme `direct/patient/agent` (le réalisateur d'un film) et
`direct/agent/patient` (les films d'un réalisateur). Le premier pilote sans table (`pilote-generique-1m.v1.pt`) a suivi `parent/pere/enfant`
717 fois sur le dev (« When did John V, Prince Of Anhalt-Zerbst's father die? » → les enfants de John V, puis « I don't know ») : 62,6 %.
Correction (`etat.jetons_de_sortie`, `modele.deux_noms`) : une sortie `tête/rôle/autre` est présentée en deux noms à deux projections,
« tête rôle du nœud » et « autre rôle » ; le nœud atteint porte « tête rôle qu'il y tient » ; l'élément d'historique d'un `follow` aussi.

## 16.5 — Les mesures `✅`

`pilote-generique-1m.pt` (1 990 799 paramètres, la recette du v2 : 367 445 démonstrations, 8 époques, gardé à l'époque 7), contre le v2
qui suit la table (`pilote-calques-1m.pt`), mêmes jeux, même juge :

| | v2, avec la table | **sans la table** |
|---|---|---|
| dev de 2Wiki (12 576, monde B) : exact | 8 493 (67,5 %) | **8 367 (66,5 %)** |
| plafond de l'imitation (la politique rejouée en actions pointées) | 8 521 (67,8 %) | 8 411 (66,9 %) |
| exact sur chemin / précision | 97,6 % / 89,1 % | 95,5 % / 88,2 % |
| refus justifiés / injustifiés | 2 941 / 108 | 2 768 / 324 |
| mots hors des faits / défauts d'écriture (relus avec les noms de la table) | 0,11 % / 15,71 % | 0,16 % / 16,12 % |
| éditabilité | 99 / 100 | **100 / 100** |
| dialogues : second tour exact / sur chemin | 52,3 % / 97,6 % | 50,4 % / 93,0 % |
| 500 conversations : tour final / relu / provenance citée juste | 491 / 500 / 500 | 492 / 500 / 500 |
| code : deux calques / à un calque | 100 / 100 · 716 / 719 | 100 / 100 · 716 / 719 |
| actions mal formées | 0 | 0 |

Lecture : sans la table, le pilote perd 1 point sur le dev (126 questions) ; 102 des 221 questions perdues sont des trajectoires que les
sorties du nœud ne peuvent pas exprimer (la table trouvait la valeur par un alias entrant ou en additionnant plusieurs sorties), 119 des
erreurs du réseau, surtout des refus. Il en gagne 95. La conversation, le code et l'éditabilité ne bougent pas. Les défauts d'écriture
mesurés d'abord à 73 % étaient un artefact du juge (il compte « director » contre des faits nommés `direct/patient/agent`).

**Les sorties hors table** (parent sans sexe, graphies, rôles hors de toute carte) : sur la base seule, là où la politique bute au dernier
pas (1 696 questions), elles proposent 75 valeurs dont 17 justes ; dans les réponses du pilote, elles apportent une vingtaine de réponses
justes que le v2 n'avait pas et en perdent 62 que le v2 avait. Elles ne sont pas le levier sur cette base.

## 16.6 — Ce qui reste `⬜`

1. Présenter les liens entrants d'un rôle comme sorties (`alias←`) : les 71 trajectoires du dev que la table résout par un alias entrant.
2. Une politique écrite sur les sorties génériques (ses égalités et ses refus calculés sur les comptes que le pilote voit, et non sur ceux
   de la table) : les refus injustifiés (324) viennent de décisions imitées sur d'autres comptes.
3. La relecture des dialogues avec les noms de la table ; les 100 fiches de provenance pour ce modèle.


## 16.7 — Les alias entrants comme sorties `✅` (1er novembre 2026 ; `docs/rapports-agents/2026-11-01-pilote-generique-suite.md`)

Le cas : « Who is Judith Of Poland's paternal grandfather? ». Le père de Judith est le nœud « bolesław iii wrymouth duke of poland » ; la
base n'écrit le père de celui-ci que sous une autre graphie, « bolesław iii wrymouth ». La table y arrivait en étendant le nœud à toutes ses
graphies (alias dans les deux sens) ; les sorties ne le permettaient pas, pour deux raisons : un lien `A →alias→ B` n'est pas une sortie de
B ; et les valeurs de `alias` étaient regroupées comme des graphies d'une même valeur, donc `follow alias` ne rendait qu'un des trois alias.

- **`alias←`** (`sorties.ALIAS_ENTRANT`) : les nœuds qui pointent vers le nœud par `alias` (200 premières sources lues, comme
  `couverture.gratuits`) ; une sortie comme une autre (rangée par son compte parmi les 48 présentées) ; deux noms « alias » / « entrant » ;
  graphie essayée en dernier par la conversion.
- **Les sorties de graphie ne sont plus regroupées** (`alias`, `alias←`, `generalise`, `precise`, `dans`) : chaque graphie est une valeur.
- Mesure (dev) : `follow` exprimés 99,27 % → **99,66 %** (non exprimables 204 → 94 ; « graphie absente » 71 → 8) ; démonstrations
  12 304 → **12 414** (table 12 508) ; plafond de l'imitation 8 411 (66,9 %) → **8 478 (67,4 %)** (table 8 521, 67,8 %).

## 16.8 — La politique écrite sur les comptes des sorties génériques `✅` (1er novembre 2026)

Le cas : « What is the place of birth of the performer of song Down Ass Bitch? ». La table rend pour Ja Rule « Hollis, Queens (3) ; Queens,
New York (2) » (elle additionne deux graphies) et la politique répond Hollis ; la sortie `lieu_naissance`, la seule que le pilote voit, rend
« Hollis, Queens (2) ; Queens, New York (2) » : une égalité. Le pilote imitait donc des réponses là où il voit une égalité, et des refus là
où il voit une seule valeur (« Whitehorse Manor Junior School » : la table « April 2011 (1) ; September 2014 (1) », la sortie « April 2011
(1) ») — cause probable des refus injustifiés (324 contre 108 avec la table).

- `sorties.chemin_de_la_valeur` : la recherche du chemin de sorties qui met en tête la valeur de la table (une sortie de la carte, les
  strictes d'abord ; sinon une graphie puis une sortie), commune à la conversion et à la politique.
- `sorties.ExecuteurPolitique` : `follow #n <relation de la table>` rend les valeurs de ce chemin avec leurs comptes ; la politique
  (`interaction_trajectoires`, importée telle quelle) décide dessus : égalité stricte → refus, départage par la nature seulement (monde B).
  Aucun chemin vers la valeur de la table : le premier chemin de la carte qui rend une valeur, sinon « none ».
- `pilote/politique_generique.py`, `data/jeux/pilote/generique-politique/fabriquer.sh` : les six jeux de trajectoires et leurs conversions.
- Dev (monde B) : juste 8 616 (table 8 635), manque 2 266 (2 195), égalité 764 (797), faux 862 (881) ; démonstrations du dev 12 508, chaque
  `follow` exprimé ; plafond de l'imitation **8 502 (67,6 %)** (table 8 521, 67,8 %).
- **v1** (toutes les trajectoires converties) : dev 66,0 %, refus injustifiés 465. Le pilote ne suivait plus les graphies : la politique
  générique enseignait ~1 700 refus (train) là où la table trouvait une valeur en étendant le nœud à toutes ses graphies et où deux sorties
  n'y arrivent pas — des états que le pilote ne distingue pas de ceux où suivre une graphie réussit.
- **v2** (`pilote-generique-politique-1m.pt`) : ces trajectoires écartées de la conversion (`demonstrations.la_table_a_une_valeur` ; train
  1 650, dev 63) ; même recette (`--accumulation 2` : la part de carte de 0,25 manquait pour un lot). Mesures en §16.10.
- En route : le trait `parent` de l'élément d'historique d'un `recall` (l'indice du fait relu + 1) dépassait sa table (66) dans deux tours du
  train (fait n° 65) ; borné (`modele.Encodeur.sequence`), aucune démonstration d'avant changée.

## 16.9 — La relecture des dialogues avec les noms de la table `✅`

`mesurer.py relire-dialogues` (comme `relire` pour les questions, §16.5) : les faits lus renommés par la relation de la table que leur sortie
porte. Dialogues du dev, second tour, `pilote-generique-1m.pt` : fait relu absent des faits 54,09 % → **3,08 %** (table 1,81 %), invention
54,37 % → 3,54 % (2,22 %), défauts d'écriture 37,59 % → 31,84 % (31,50 %) ; exact inchangé (2 389). Le « fait relu » à 54 % était un artefact
du juge.

# 17. Plan 4, le pilote sur les vrais commits : lire la demande, écrire du code neuf (1ᵉʳ novembre 2026) `✅` fait · mesures en §17.5

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Suite des §12 et §15 (le pilote sur le code : 325 / 367 tâches
fabriquées, **0 / 31 vrais commits**). Code : `poc/pilote/code_commits.py` (le jeu, le contrôle neutre, le juge, le solveur guidé par le
message), `code_demande.py` (la demande dans l'état), `code_texte.py` (la tête texte et la mesure de couverture),
`code_commits_demonstrations.py`, `code_commits_boucle.py` ; tests `poc/tests/test_pilote_commits.py` (7) ; démonstrations
`poc/data/jeux/pilote/commits/` ; modèles `poc/data/modeles/pilote-commits-*.pt` ; mesures `poc/data/mesures/pilote.commits-*`. Journal
complet : `docs/rapports-agents/2026-11-01-pilote-commits.md`. Le protocole est celui du témoin sans takalaya (`poc/temoin/`, rapport
`2026-11-01-temoin-sans-takalaya.md` §0) : mêmes jeux, mêmes partages (graine 20261101), mêmes critères.

## 17.1 — De quoi on parle, sur un cas `✅`

Le commit `b5a049b` de CommitPackFT (dépôt `setup.py`) a pour message « Update do version 0.1.1 which should hopefully trigger automatic
pypi deployment » ; le fichier d'avant contient `version='0.1'`. Le pilote reçoit le message et la base takalaya du fichier d'avant —
jamais le texte d'après — et doit rendre un fichier dont l'arbre `ast` est celui d'après. Ce qu'il a fait, seul (0,45 M de paramètres,
12 pas) : `lire #2274` (le fichier), `ouvrir_sous_tâche modifier_portée #2274 partie=setup.py`, `lire #2274 corps#9` (l'appel `setup(…)`),
`lire #2471 valeur`, `lire #2470 mot_clé#2` (l'argument `version`), `lire #2385 valeur` (le littéral `'0.1'`), `<op> copier $1 #2382
texte='0.1.1' </op>` — le texte `'0.1.1'` assemblé par la tête texte à partir des morceaux « 0 », « 1 », « 1 » du message et des jetons
« ' », « . » —, `<op> remplacer #2382 $1 </op>`, `essayer`, `rendre fait`, `lancer_tests`, `rendre fait`. Arbre identique. C'est la seule
réussite non triviale sur 2 410 fichiers de CommitPackFT (§17.5) : le cas montre la mécanique, pas un résultat.

## 17.2 — La demande dans l'état `✅` (`code_demande.py`)

Le but d'un commit est « appliquer à #2274 le commit « message » » : le seul endroit nommé est le fichier. `EtatDemande` ajoute à l'état
du §12.3 : (1) **chaque mot du message** (forme d'identifiant ou nombre, 24 au plus, les mots vides en dernier) comme un élément « valeur du
but » de clé `message`, avec sa position et, s'il se résout dans la base depuis le fichier (`resolve_name`), le type du nœud trouvé et le
symbole `mot:résolu` ; comme toute valeur du but, un mot est un candidat partout où une valeur s'écrit (`chercher <mot> in #fichier`,
`nom=<mot>`, `partie=<mot>`, un morceau d'un texte libre) ; (2) **un trait par nœud visible** (catégorie 11 de sa ligne) : son nom est un
mot du message (1), en porte un comme morceau `_` ou en tête / fin (2), ou le contient (3). Le solveur qui fait les démonstrations
(`solveur_commit_demande`) va à la portée par `chercher <mot> in #fichier` quand le nom de la portée est un mot du message et se résout.

**Ce que le message dit de l'endroit** : la portée touchée (fonction ou classe de premier niveau) est nommée dans le message pour 6,7 %
des portées du dev de CommitPackFT (55 / 817) et 2,6 % de celles de Cortex (24 / 909). Le message désigne rarement la fonction.

## 17.3 — La tête texte `✅` (`code_texte.py`)

Une valeur d'attribut à texte libre (`nom`, `texte`, `module`, `alias`, `lie`, le nom d'un calque, le nom neuf d'un `renommer`, le nom
cherché) peut être le candidat **⟨texte⟩**, qui ouvre une suite de décisions de la même forme que les autres (choisir un candidat, une seule
tête, §12.4) : chaque candidat est un MORCEAU — (a) pointable : un mot du message, le nom d'un nœud visible, le texte d'un littéral visible
(96 au plus) ; (b) un jeton du BPE du pilote parmi un **alphabet** de 676 jetons (les 448 plus fréquents dans les valeurs neuves du train
plus chaque caractère) ; puis FIN. Chaque morceau est **masqué** par ce que takalaya acceptera : un identifiant reste un identifiant, le
nom d'un `nom_importé` ou un `module` est pointé, le `texte` d'un littéral suit sa `sorte` (une chaîne s'ouvre et se ferme par le même
guillemet, un `int` est des chiffres, un `bool` est `True` ou `False`), le nom d'un calque neuf n'est pas déjà pris dans son parent
(`Executeur.nom_pris`), au plus 24 morceaux. La `sorte` d'un littéral est choisie avant son `texte` (les attributs des démonstrations sont
réordonnés : la même opération pour takalaya). Une démonstration est découpée EN LIGNE : à chaque décision, parmi les candidats permis, le
plus long morceau qui est un préfixe de ce qui reste (un morceau pointé avant un jeton de même longueur). (c) **La recherche de code de même
forme** est mesurée (`formes_copiables`) : pour un nœud neuf composé, un nœud du même type et des mêmes rôles existe-t-il dans le fichier
avec au plus 2 parties ou attributs différents (un `copier` à 2 changements) ? Elle n'est pas encore jouée par le pilote.

**Ce que couvrent (a), (b), (c) sur les opérations de référence** (`python -m pilote.code_texte`) : CommitPackFT dev, 7 108 valeurs
neuves : mot du message tel quel 6,0 %, identifiant ou littéral du fichier d'avant tel quel 31,3 %, composition de 2–3 morceaux 2,8 %,
**jetons libres 59,8 %** (médiane 4 jetons, moyenne 7,3) ; Cortex dev + test, 62 290 valeurs : 4,3 / 60,0 / 2,2 / 33,5 % (médiane 4,
moyenne 13,4 : des docstrings). (c) : 52,2 % des 2 065 nœuds neufs composés de 297 fichiers du dev de CommitPackFT sont copiables à ≤ 2
changements (`attribut`, `affectation`, `instruction_expression`…), 61,8 % sur Cortex (13 073 composés de 116 fichiers). Les parts (a)
sont des bornes hautes : « identifiant du fichier » compte tout le fichier, le pilote ne pointe que la fenêtre.

## 17.4 — Le jeu, le contrôle neutre, le juge `✅` (`code_commits.py`)

Une tâche par fichier `M` ; le monde est la base du fichier d'avant seul (`reflexion.taches.tache_de_commit`). Le contrôle du but
`appliquer_commit` de la réflexion compare le rendu au texte d'après (« diffère à l'octet 2769 ») : une fuite ; remplacé, dans le
processus qui joue, par la compilation seule ; aucun pytest dans la boucle. Le juge, après la tâche : (1) pytest du commit (copie de
`poc/` à l'état d'avant, fichiers produits posés, tests du commit à l'état d'après, `-p no:cacheprovider`, 600 s) ; (2) tous les
fichiers `M` à arbre identique ; (3) par fichier ; (4) faible : diffère et compile ; bon endroit, bonne fonction (unités changées). Les
démonstrations : 6 000 fichiers du train de CommitPackFT (≤ 40 opérations) + dev 660 + test 1 750 ; 212 102 pas, 129 563 décisions de
texte, 2,5 % de pas exclus (`op:texte` de mise en forme, `op:attribut`, `op:renommer_calque`).

## 17.5 — Les mesures `✅`

**Les plafonds et les références** (Cortex, dev 50 / test 50) : plafond `M` seuls (les vrais textes d'après des `M` posés par le juge) :
pytest vert **24 / 42 et 30 / 42** — les tests importent souvent un module que le commit CRÉE (statut `A`, que personne n'écrit) ; ne rien
changer : 0 arbre identique ; le solveur qui connaît les opérations, dans le même environnement : fichiers à arbre identique Cortex
127 / 169 et 116 / 155 (les bornes de pas de l'environnement sur des fichiers de 800 opérations), commits 25 / 50 et 26 / 50, pytest 6 / 39
et 11 / 40 ; CommitPackFT **657 / 660 et 1 749 / 1 750**.

**L'imitation** (0,45 M, 6 époques) : dev forcé **54,2 % d'actions justes**, 78,3 % des décisions (tâches fabriquées : 99,7 %) ; par
décision : partie 97 %, cible d'un `lire` 87 %, nœud 79 %, type 51 %, **morceau d'un texte libre 19,1 %** (2 233 des 2 489 morceaux du dev
sont des jetons seuls, trouvés 16,6 % ; 256 pointables, trouvés 40,6 %). **Modèle de 2,2 M** (`pilote-commits-2m.pt`) : 60,3 % d'actions
justes, morceau de texte 28,0 %, type 61,7 %.

**La boucle fermée** (0,45 M, contrôle neutre, 300 s par fichier) :

| | Cortex dev | Cortex test | CommitPackFT dev | CommitPackFT test |
|---|---|---|---|---|
| fichiers | 169 | 155 | 660 | 1 750 |
| (1) pytest vert | **0 / 39** | **0 / 40** | — | — |
| (2) commits à arbre identique | 0 / 50 | 0 / 50 | — | — |
| (3) fichiers à arbre identique | **0** | **0** | **6** (5 triviales : l'arbre d'avant est celui d'après, un commit de commentaires) | **10** (10 triviales) |
| (4) faible : diffère et compile | 91 (53,8 %) | 85 (54,8 %) | 433 (65,6 %) | 1 133 (64,7 %) |
| bon endroit | 102 (60,4 %) | 115 (74,2 %) | 600 (90,9 %) | 1 568 (89,6 %) |
| bonne fonction | 55 | 56 | 416 (63,0 %) | 1 106 (63,2 %) |
| actions hors du masque / refusées par takalaya | 0 / 50 | 0 / 15 | 1 / 1 670 | 0 / 2 404 |
| pas par fichier (médiane) | 182 | 188 | 76 | 86 |
| coût d'un pas (ms, médiane) ; réseau / état / fenêtre | 28,3 ; 50 / 39 / 10 % | 26,6 | 14,7 ; 48 / 40 / 10 % | 14,8 |
| **2,2 M** : (3) arbres identiques dont non triviaux · (4) faible · bon endroit · bonne fonction · pas | 0 · 149 (88 %) · 153 · 104 · 53 | 0 · 137 (88 %) · 144 · 106 · 49 | **5 dont 2** · 521 (79 %) · 599 · 482 · 46 | **5 dont 0** · 1 405 (80 %) · 1 560 · 1 271 · 49 |
| ne rien changer : (3) arbres identiques | 0 | 0 | 18 / 665 | 55 / 1 755 |

Les textes écrits par la tête texte (CommitPackFT, 112 841 valeurs dans des `créer` acceptés) : 5 601 constantes, 171 mots du message,
107 069 assemblés dont **13 870 (13,0 %) existent dans le texte d'après** ; le reste est des suites de jetons sans sens (`_3`, `"0"`,
`encoding_8_8`). Trajectoires réelles, en entier : rapport §1.6–1.7.

**Lecture.** Les deux capacités sont construites et le pilote s'en sert dans le bon sens — il va au bon endroit 90 % du temps, il change
et fait compiler 80 à 88 % des fichiers (2,2 M), 0 action hors du masque — mais il **n'écrit pas le bon code** : 3 commits réels non
triviaux sur 2 410 (CommitPackFT, 0,45 M et 2,2 M ensemble ; tous trois une mise à jour d'un littéral de `setup.py` dont le message donne
le mot), 0 pytest vert sur 79 (Cortex), contre un plafond de 54 / 84 et une borne de l'environnement de 17 / 79. La taille change la
conduite (moitié moins de pas, 200 fois moins de refus), pas l'issue. Le point
dur est la tête texte à 0,45 M (un morceau sur cinq) et, derrière elle, le fait qu'un message de commit ne dit presque jamais le texte à
écrire : 60 % des valeurs neuves ne sont ni dans le message ni dans le fichier. Comparer au témoin de même taille quand ses chiffres seront
là (`2026-11-01-temoin-sans-takalaya.md` §1).

## 17.6 — Ce qui reste `⬜`

1. **Un désaccord à écrire avec le témoin** : le critère (2)/(3) « arbre identique » est satisfait par « ne rien changer » sur un commit de
   commentaires ou de mise en forme (21 fichiers du dev et 56 du test de CommitPackFT, 2 de Cortex test) ; compter à part, ou exiger en plus
   « diffère de l'avant » (le texte, pas l'arbre).
2. La tête texte : la taille (2,2 M en cours), un alphabet de morceaux plus longs (les 4 000 jetons, ou les identifiants du fichier entier
   comme morceaux pointables, pas seulement la fenêtre), et (c) jouer `copier` depuis un nœud de même forme (une création composée sur deux).
3. L'endroit : `chercher` est appris mais rarement joué (46 fois sur 192 500 pas du dev) parce que les démonstrations l'emploient rarement
   (6,7 % des portées) ; une démonstration qui cherche chaque mot résolu du message avant d'agir.
4. Le coût d'un pas : 15 à 28 ms (≈ 600 candidats par décision de texte, relus par l'état et par le réseau) contre 5 ms sur les tâches
   fabriquées ; les `lier` répétés que takalaya refuse (1 670 refus sur le dev).
5. L'environnement : `reflexion.taches.CLES_DE_PORTEE` ignore `déplacer` (17 fichiers exclus) ; les bornes de pas sur les commits de
   Cortex (le solveur lui-même n'atteint que 75 % des fichiers).

## 16.10 — Les mesures du pilote sur la politique générique, et ce qui reste `✅` / `⬜`

`pilote-generique-politique-1m.pt` (v2) contre la table et le pilote sans table du §16.5, mêmes jeux, même juge (refus justifiés au sens de
l'oracle de la table) :

| | table | sans table (§16.5) | **v2** |
|---|---|---|---|
| dev : exact | 8 493 (67,5 %) | 8 367 (66,5 %) | **8 402 (66,8 %)** |
| plafond de l'imitation | 8 521 (67,8 %) | 8 411 (66,9 %) | 8 502 (67,6 %) |
| exact sur chemin / précision | 97,6 % / 89,1 % | 95,5 % / 88,2 % | 95,8 % / 88,0 % |
| refus justifiés / injustifiés | 2 941 / 108 | 2 768 / 324 | 2 735 / 295 |
| éditabilité | 99 / 100 | 100 / 100 | 99 / 100 (le 100e suit une autre modification de la même copie) |
| dialogues : second tour exact / fait relu absent (noms de la table) | 52,3 % / 1,81 % | 50,4 % / 3,08 % | 50,4 % / 2,91 % |
| 500 conversations : tour final / relu / provenance | 491 / 500 / 500 | 492 / 500 / 500 | 491 / 500 / 500 |
| code : deux calques / un calque | 100 / 100 · 716 / 719 | 100 / 100 · 716 / 719 | 100 / 100 · 717 / 719 |
| 100 fiches de provenance (graine 5) | 100 justes | 100 justes | 100 justes |

Lecture : la cible (67,5 % sans la table) n'est pas atteinte ; le plafond l'est presque (67,6 %), l'écart est l'imitation (100 questions
sous le plafond ; 221 refus là où les deux politiques répondent, le dernier `follow` étant un parent ou un conjoint, la politique continuant
souvent par une graphie). Ouvert `⬜` : le renforcement ; des démonstrations qui essaient la graphie avant de refuser ; des chemins à trois
sorties (les 63 « none » du dev) ; la courbe de taille sans table ; une mesure d'éditabilité sans modifications cumulées.

# 18. Takalaya contre texte, à taille égale, sur les tâches fabriquées : le témoin texte (1ᵉʳ novembre 2026) `✅` fait

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Rapport complet :
`docs/rapports-agents/2026-11-01-temoin-taches-fabriquees.md`. Code : `poc/temoin/taches.py`, `poc/temoin/mesurer_taches.py` ; tests
`poc/tests/test_temoin_taches.py` (3). `poc/pilote/`, `poc/reflexion/` non modifiés.

**De quoi on parle.** Sur les 100 vrais commits de Cortex, le pilote (§17) et le témoin texte (un petit modèle de langue sans takalaya,
rapport `2026-11-01-temoin-sans-takalaya.md`) font tous les deux 0 : la mesure ne sépare rien. Ici, le témoin joue les **367 tâches
fabriquées** où le pilote réussit 325 (§15.5 ; jeu v2, dev 173 + test 194, sans commits ni variantes à erreur), avec **le juge du pilote**
(contrôle du but, compilation, pytest des fichiers de test de la tâche, issue juste pour faute / ordre / nom mort), appliqué au texte que
le témoin écrit. Le témoin lit la demande en anglais (gabarit : « Add keyword-only parameter `strict` (no default) to `valeur_en_texte`
and pass `strict=False` at every call. Defined in poc/code_python/convention.py. ») et **le texte de chaque fichier touché** (ce qui le
favorise : le pilote doit trouver les fichiers et les sites) ; il écrit des éditions « lignes d'avant → lignes d'après » par morceau de
512 jetons, fenêtre 2 048 (la forme du témoin des commits). Entraîné de zéro sur les 973 tâches de train du jeu plus 3 759 tâches des mêmes
fabriques sur les fichiers du train ; textes d'après rendus par le solveur rejoué (998 / 998 suites d'actions identiques au jeu).

**La comparaison, par famille** (réussies / tâches, dev + test ; témoins : calendrier court 20–30 époques, calendriers longs 40 et 100
époques pour le 2,1 M, 60 pour le 0,41 M) :

| famille | pilote 0,41 M | témoin 0,41 M (30 ; 60 ép.) | témoin 2,1 M (20 ; 40 ; 100 ép.) | ne rien changer | solveur (plafond) |
|---|---|---|---|---|---|
| paramètre | 110 / 110 | 0 ; 0 | 1 ; 13 ; 6 | 0 | 110 |
| renommage | 87 / 87 | 0 ; 0 | 0 ; 3 ; 1 | 0 | 87 |
| remplacement | 33 / 33 | 0 ; 0 | 0 ; 4 ; 2 | 0 | 33 |
| faute | 43 / 82 | 0 ; 0 | 0 ; 0 ; 1 | 0 | 45 |
| nom mort | 40 / 40 | 31 ; 31 | 31 ; 31 ; 31 | 31 | 40 |
| ordre | 12 / 15 | 0 ; 0 | 0 ; 0 ; 0 | 0 | 15 |
| **toutes** | **325 / 367** | **31 ; 31** | **32 ; 51 ; 41** | **31** | **330** |

Par côté : pilote dev 154 / 173, test 171 / 194 ; témoin 2,1 M (40 ép., le meilleur) 16 et 35 ; (100 ép.) 16 et 25 ; « ne rien changer » 11 et 20. Les 31 noms morts
« réussis » par chaque témoin sont les 31 noms vivants (garder est la bonne décision, comme pour « ne rien changer ») ; hors d'eux,
**pilote 294 / 336, meilleur témoin 20 / 336**. Le texte d'après posé et le plafond de la forme du témoin font 367 / 367 : le témoin
n'est limité ni par sa forme de sortie ni par la fenêtre. **La réussite du témoin chute avec le nombre de sites** (paramètre, 2,1 M à 40
époques : N = 1, 4 / 15 ; N = 2–3, 8 / 34 ; N = 4–7, 1 / 38 ; N ≥ 8, 0 / 23 ; renommage : 0 des 41 variables locales) ; celle du pilote non
(110 / 110 de N = 1 à 30). Site par site, le meilleur témoin écrit juste 189 des 594 appels et 80 des 110 définitions. Ce que takalaya
donne au pilote et pas au témoin : la liste exacte des sites (`appelants`, `lecteurs`), une sous-tâche par site contrôlée, les tests
lancés pendant la tâche et la trace de l'échec (faute : pilote 43 / 82, témoin 0).

**Les commits les plus simples** (toutes leurs valeurs neuves sont un mot du message ou un identifiant / littéral du fichier d'avant ;
mesures existantes, rien rejoué) : Cortex — 4 fichiers sur 331, aucun commit entier ; tous les systèmes 0. CommitPackFT test, fichiers dont
l'arbre change (310) : témoin 2,1 M 3, 33,6 M 2, 0,41 M 0, pilote 0 (ses 3 réussites sont au dev de CommitPackFT, non mesuré par le
témoin) — de l'ordre du bruit.

**Réponse à « takalaya booste-t-il vraiment le code ? »** Sur les tâches où le but est donné et où il faut trouver tous les sites et les
changer sans rien casser, oui, nettement : à taille égale (0,41 M), 325 contre 31 (les 31 de « ne rien changer ») ; contre un témoin cinq
fois plus gros et entraîné plus longtemps (2,1 M, 40 époques), 325 contre 51. Sur les commits réels, où
il faut deviner du code neuf depuis un message, ni l'un ni l'autre ne réussit encore : la question reste ouverte là.

# 19. Plan 4, le pilote sur le code : la génération typée (PLAN-INTELLIGENCE P1, 1ᵉʳ novembre 2026) `✅` fait · mesures en §19.4

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant. Rapport complet :
`docs/rapports-agents/2026-11-01-plan-intelligence-p1-generation-typee.md`. Code : `poc/pilote/code_typee.py` (neuf) ; `code_etat.py`,
`code_texte.py`, `code_boucle.py`, `code_demonstrations.py`, `code_commits_demonstrations.py`, `code_commits_boucle.py`, `code_commits.py`,
`code_entrainer.py` modifiés ; tests `poc/tests/test_pilote_code_typee.py` (6). Démonstrations : `poc/data/jeux/pilote/code-v2-typee/`,
`commits-typee/` ; modèles `pilote-code-v2typee-02m.pt`, `pilote-commits-typee-02m.pt`, `pilote-commits-typee-2m.pt`.

## 19.1 — De quoi on parle, sur un cas `✅`

Le commit CommitPackFT 8f34840 (« Change default port to 8080 », `server.py`) change `port=8000` en `port=8080`. Avant P1, le pilote descendait
jusqu'au littéral puis l'écrivait par morceaux (« " », « 80 », « 80 », « " », FIN : quatre décisions de texte libre, chacune apprise à un sur
cinq). Avec P1, à la décision « valeur », le mot du message `8080` est proposé entre guillemets comme littéral (`origine:message`) : un seul
choix, `<op> copier $1 #2523 texte="8080" </op>`. Le même principe pour un `nom` : les symboles visibles depuis le calque (`origine:portée` :
variables, paramètres, fonctions, imports, natifs employés), les noms que la tâche vient de créer (`origine:neuf`), les noms que les nœuds
du même type du fichier d'avant portent (`origine:fichier`), `dir(module)` pour l'attribut d'un module standard importé
(`origine:bibliothèque` : `logging.getLogger`), et avec le trait `corpus` les membres d'un module tiers ou du dépôt dans les bases de P2.
Un littéral peut aussi être ÉDITÉ (⟨éditer⟩ : une source de même sorte, une coupe après k jetons, la fin par morceaux : `'0.2.0.dev0'` →
`'0.2.0.dev` + `1'`). Le texte libre (⟨texte⟩) reste le dernier candidat ; un commentaire n'a que ⟨prose⟩, et les commentaires passent en
fin de portée dans les démonstrations.

## 19.2 — Ce qui change dans le pilote `✅`

Un candidat typé hors de la fenêtre porte sa propre ligne pour le réseau (`Candidat.ligne_hors` : genre valeur, symboles `origine:…` et
`type:…`, jetons du nom). L'ordre des candidats de valeur fixe ce qui survit à la borne (`CANDIDATS_MAX` 256 → 384) : but, visibles,
constantes, typés (≥ 96 places). Deux traits reportés dans l'état (§15.8) : `sous_tests` (le fichier du nœud est sous tests/, catégorie 2
+ 32), `valeur_actuelle` (dans un `copier`, le candidat égal à la valeur déjà portée par la source a le rang 1). Les deux correctifs du
§15.7 sont dans le code : `code_etat._cibles_du_role` exclut les nœuds déjà placés, `code_boucle.agir_rapide` transmet le vecteur du
premier candidat de même clé.

## 19.3 — Ce que les démonstrations deviennent `✅`

CommitPackFT dev (544 fichiers, 6 312 valeurs d'attribut texte) : pointée comme avant 4 795, pointée typée 358, éditée 134, texte libre
780, prose 78 → **36,4 % des anciens pas de texte deviennent un pointage ou une édition** (37,9 % hors prose ; +0,5 point avec le corpus).
Décisions de morceaux −27 à −31 %. Tâches fabriquées v2 : 1 060 pas exclus, le compte exact d'avant. L'écart avec les 80,4 % de M1 : la
copie depuis tout le corpus (18 points : il faut un nœud déjà écrit pour en chercher la forme), le nom nouveau (10 points : du texte libre
par définition), les références créées avant leur définition dans l'ordre des opérations (`readme` lu avant `readme = …`), et la fenêtre.

## 19.4 — Les mesures `✅`

- **Imitation** : tâches fabriquées 0,41 M dev forcé 99,659 % (identique à `v2o`) ; CommitPackFT 0,45 M actions justes 54,2 → 55,0 %,
  morceau de texte libre **19,1 → 26,4 %** ; 2,2 M 60,3 → 59,9 %, morceau **28,0 → 34,7 %** ; la valeur `nom` d'un nœud créé 60,6 → 41,0 %
  (la liste a jusqu'à 382 candidats au lieu de ~100) ; source d'une édition 37–48 %, coupe 27–29 %. Cible > 80 % non atteinte.
- **Boucle fermée, tâches fabriquées** : 0,41 M typé, imitation seule, **320 / 367** (imitation seule d'avant 311 ; corrections + renforcement
  325, chaîne non refaite) ; 0 hors masque ; `code_correcteur boucle --correctifs precedent,masque` = chemin direct (320, 0 trajectoire
  différente sur 367).
- **Boucle fermée, vrais commits, 0,45 M typé** : Cortex **0 pytest vert sur 84, 0 arbre identique sur 100 commits** ; faible 54 → 85 %,
  bon endroit 60 → 88 %, bonne fonction 33 → 52 %, pas 182 → 69, **coût d'un pas 28 → 4,9 ms** ; CommitPackFT dev + test **1 réussite
  réelle non triviale sur 1 928 fichiers** (3 sur 2 410 avant), faible 80 %, bon endroit 88 %, 0 à 1 hors masque. Noms écrits présents
  dans le texte d'après : 24,8 % (20,8 % avant à 0,45 M). **2,2 M typé** : Cortex 0 pytest, 0 arbre identique, faible 89–91 %, bon endroit
  94 %, pas 23–31 à 10,3 ms ; CommitPackFT **7 réussites réelles non triviales sur 1 928** (2 sur 2 410 avant : des littéraux dictés par le
  message, `'1.0.3'`, `0.12.0`, `8080`), bon endroit 90 %, noms écrits justes 31,9 %.

**Lecture.** La génération typée fait ce qu'elle promet là où la valeur existe quelque part de visible (portée, fichier, message) : le pilote
de 0,45 M se conduit comme le 2,2 M d'avant pour 6 fois moins de temps par pas, et un tiers des anciens pas de texte disparaissent. Elle
ne change pas l'issue : le code d'un commit n'est pas une suite de valeurs justes une à une mais une composition, et ce qui manque est
(a) l'ordre des opérations de référence (la référence avant la définition), (b) le type des objets (`log.info` : le type de `log` inconnu),
(c) les noms nouveaux et les chaînes neuves (irréductibles sans le message), (d) la copie de forme, qui demande P3 (remplissage de trous :
la forme cible est connue) plutôt qu'une génération partie par partie.

## 19.5 — Ce qui reste `⬜`

1. Le format d'actions de P3 : une cible typée nœud par nœud avec l'origine de chaque feuille — c'est exactement `suivre_typee` ; brancher le
   `JeuDeTrous` sur `ConstructeurTypee` (les origines sont les mêmes : portée, import, copie, littéral, nom nouveau).
2. L'ordre des opérations de référence : créer les définitions avant les références qui les lisent (`differences.operations`), pour que
   `origine:neuf` couvre les (a2) de M1 (15 points).
3. Le type des objets (variables liées à un appel de module) : une inférence légère dans l'analyseur, ou les faits d'exécution de P4.
4. La chaîne corrections + renforcement sur `code-v2-typee` (≈ 1 h) pour comparer à 325 et non à 311.
5. Les `lier … corps#k` des commentaires déplacés en fin de portée dépassent le rang suivant (≈ 100 pas exclus) : proposer les rangs
   jusqu'au plus haut rang de la base + les déliés.
6. takalaya : `visible_names(version, calque)` en une requête ; `version_resolve_name` sur un nom importé créé dans la version.

# 20. P4, le volet environnement : noter, la trace d'erreur en faits, la réparation, K versions (1ᵉʳ–2 novembre 2026) `✅` fait

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant (PLAN-INTELLIGENCE §2.4, §2.5, §6.1, §6.3, §4 P4). Code :
`poc/reflexion/` (`environnement.py`, `controles.py`, `fenetre.py`, `taches.py`, `solveurs.py`, `recherche.py`, `jeu.py`, `lecture.py`,
`greffons/trace_reflexion_pytest.py`) ; tests `poc/tests/test_reflexion_p4.py` (5) ; jeu `poc/data/jeux/reflexion-v3/` (le v2 et son gel
`43544ba` intacts) ; journal complet : `docs/rapports-agents/2026-11-01-plan-intelligence-p4-environnement.md`.

## 20.1 — `noter` `✅`

Une 13ᵉ sorte d'action : `noter <hypothèse|étape|valeur_retenue|à_vérifier> <#n|$k|-> <valeur>` écrit un fait `note{sorte, cible, valeur}`
dans le calque du cadre, dans la version de la tâche (jamais rembobinée). La note est un élément de la fenêtre (section NOTES, 4
dernières), pointable, lisible par `lire`. Les solveurs écrivent leur plan en notes (faute : `noter hypothèse #f fonction_fautive=decale`
avant chaque examen ; paramètre : `noter valeur_retenue #f nom=strict valeur=False`). Mesuré sur le v3 : réussite du solveur sur les 368
tâches dev + test 330, comme le v2 ; les 1 797 trajectoires hors commits identiques au v2 une fois les notes retirées ; 1,94 note par tâche.

## 20.2 — La trace d'un test rouge en faits `✅`

Pour chaque test rouge (3 au plus par `lancer_tests`), pytest relancé sur ce test avec un greffon : un fait `erreur_de_test` (exception,
message, obtenu / attendu d'une comparaison, point d'échec, nœuds `cible` = fonction et `site` = instruction), un fait `cadre_d_erreur`
par cadre dans le projet, un fait `valeur_locale` par variable locale du point d'échec (20, 200 caractères). Section ERREURS de la fenêtre.
La ligne fautive est dans les faits pour 41,6 % des réparations (89 % quand une exception est levée, 0,3 % pour une condition niée : une
valeur fausse n'a que le test dans sa trace). Coût : médiane 730 ms de pytest, 16 ms d'écriture.

## 20.3 — La famille réparation `✅`

Six mutations prouvées par `ast` (comparaison, `and`/`or`, argument supprimé, constante ± 1, renvoi d'une autre variable, condition niée)
sur les 946 fonctions qu'un test rapide atteint ; but `réparer` (« après une modification de #f, le test … échoue : lire l'erreur et
corriger la fonction ») ; solveur : `lancer_tests`, `lire` l'erreur, `noter hypothèse`, aller au site, `noter valeur_retenue`, corriger,
`lancer_tests`, `essayer`, `rendre fait`. 3 998 candidates, 2 400 détectées (60 %), 2 383 réussies (99,3 %) ; partage par fichier.

## 20.4 — K versions : `essais(env, joueurs)` `✅`

Un essai = une version du code ouverte sur le calque du projet + un sous-calque `essai:i` de la tâche ; tests de racine après chaque
trajectoire ; la première qui passe devient la version de la tâche, les autres sont jetées. Ouvrir 0,1–0,2 ms, jeter 0,01 ms ; le coût
est pytest (1,3 à 15,5 s neuf, 10 ms gardé) ; deux passes identiques.

## 20.5 — Défauts corrigés `✅`

`CLES_DE_PORTEE` a `déplacer` (11ᵉ verbe, tâches de commit) : 17 fichiers exclus → 0 ; le contrôle de `appliquer_commit` ne dit plus
que réussi / échoué ; la racine d'une tâche n'a que la borne totale (1 500), une sous-tâche de commit est rouverte à 55 pas,
l'enregistreur ne lève plus `IndexError` : solveur guidé sur les 100 commits de Cortex, exceptions 79 → 0, fichiers à arbre identique
243 / 324 → 281 / 331, pytest verts 17 → 34 / 84 (plafond 54). `lecture.SORTES_DU_PILOTE` gelée aux 21 sortes du v2 ;
`SORTES_DU_PILOTE_V3` ajoute `noter` et `op:déplacer`.

## 20.6 — Ce qui reste `⬜`

1. Brancher dans le pilote (P1) : `noter`, les faits visibles, le but `réparer`, `essais` (interface : rapport §7).
2. Localiser une valeur fausse (valeurs rendues par les fonctions que le test appelle, ou spectre des lignes exécutées).
3. Les 45 commits de Cortex au-delà de 1 500 pas : couper la tâche.
4. Le renforcement sur « tests verts » avec `essais`, sur la faute et la réparation.

# 21. PLAN-FUSION F0 et F2 : l'ablation des traits, l'encodeur par propagation sur le graphe (1ᵉʳ–2 novembre 2026) `✅` fait · mesures en §21.4

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par un sous-agent de l'assistant (Fable). Rapport complet :
`docs/rapports-agents/2026-11-01-plan-fusion-f0-f2-propagation.md`. Code : `poc/pilote/code_graphe.py` (neuf) ; `code_etat.py`,
`code_entrainer.py`, `code_demonstrations.py`, `code_boucle.py`, `code_demande.py`, `code_commits_boucle.py`, `code_commits_demonstrations.py`,
`code_rapide.py` modifiés ; tests `poc/tests/test_pilote_code_graphe.py` (5). Démonstrations : `poc/data/jeux/pilote/code-v2-graphe/`,
`commits-graphe/` ; modèles `pilote-code-v2graphe-g04m-k{1,2,3,5}.pt`, `-g04m-k3-e20.pt`, `-g2m-k3.pt`, `pilote-commits-graphe-g04m.pt`.

## 21.1 — De quoi on parle, sur un cas `✅`

Le pilote sur le code (§12) voit, à chaque pas, une LISTE de lignes : une par nœud de la fenêtre, faite de traits écrits à la main (« cible
du cadre courant », « dans le fichier de la racine », « son nom est une valeur du but »…), sans lien entre les lignes. **F0** mesure ce que
valent ces traits : le même pilote (0,41 M) réentraîné sans eux. **F2** remplace la liste par un calque de travail : sur la tâche « ajouter
`strict` à `valeur_en_texte` », les 15 éléments pointables d'avant (10 nœuds, le but et ses 2 valeurs, l'état, un retour) plus 39 voisins lus
dans takalaya (les 31 instructions du fichier, le dossier, les 7 sites d'appel, le nom du paramètre) et 204 arêtes réelles (`corps#k`,
`paramètre#1`, `dans`, `fichier`, `appelle`, `cible`, `valeur_de`, `courant`, `nomme`, chacune avec son inverse). Chaque nœud porte seulement
ce que takalaya dit de lui (type, rôle sous le parent, rang, profondeur, nombre de parties et d'appelants, nom, texte) ; le contexte passe par
les arêtes. Le réseau : 3 tours de propagation (attention par rôle d'arête, 4 têtes), puis le décodeur et les têtes de §12.4.

## 21.2 — F0, l'ablation `✅`

Sans les traits (type, rôle, position, rang, nom et masque seulement) : **300 / 367** (tel quel 320) — faute 43 → 33, ordre 9 → 5, renommage
87 → 84, remplacement 31 → 28 ; paramètre et nom mort inchangés. Sans les noms (jetons remplacés par un jeton unique) : **299** (faute 30, ordre
3 ; renommage 87 / 87 et paramètre 110 / 110 inchangés : rien n'y demande de lire un nom). Les traits ne sont pas le plafond mais portent
20 tâches, toutes dans la faute et l'ordre.

## 21.3 — F2, ce qui est construit `✅`

`EtatGraphe` (le calque de travail : mêmes éléments pointables, mêmes indices, le `Constructeur` inchangé ; une partie à ouvrir pointe sur sa
ligne propagée) ; deux voisinages interchangeables — `VoisinageEnvironnement` (les lectures de l'environnement, en cache) et
`VoisinageTakalaya` (`neighbors_packed`, D148 : une lecture par pas, 34 nœuds → 329 arêtes en 29 µs contre 2 320 µs, graphes identiques) ;
`Vecteurs` (les vecteurs par nœud et par tour, gardés d'un pas à l'autre, rembobinables) ; `Propagation`, `PiloteGraphe` (0,49 M à d = 48,
2,18 M à d = 128) ; `RapideGraphe` (torch, complet ou incrémental) et `RapideGrapheNumpy` (numpy, segments triés). Aucun trait écrit à la main
dans l'encodeur ; masque et espace d'actions de P1 inchangés (0 action hors du masque sur toutes les boucles).

## 21.4 — Les mesures `✅`

- **Imitation** (dev forcé, référence 99,659 %) : `g04m` 3 tours 99,346 % à 10 époques, **99,709 % à 20** ; `g2m` 99,511 % ; courbe k à 10
  époques : 99,19 / 98,86 / 99,35 / 99,25 (k = 1, 2, 3, 5) — des écarts de l'ordre du bruit d'entraînement.
- **Boucle fermée, 367 tâches, sans aucun trait** : `g04m` 10 époques **305** (faute 40 / 82, ordre 5 / 15, nom mort 37 / 40) ; **`g2m` 321**
  (paramètre 110 / 110, renommage 87 / 87, remplacement 33 / 33, nom mort 40 / 40, **faute 45 / 82** — le solveur : 45 —, ordre 6 / 15) :
  au-dessus du pilote à traits (320), cible 325 non atteinte de 4 ; `g04m` 20 époques (imitation 99,71) : 312 — la taille compte plus que
  l'imitation sur la faute.
- **Coût d'un pas** : 20 à 23 ms en boucle en torch (charge 12 à 15), **10,5 ms en numpy** (état du pilote 3,3, réseau 5,4, charge 3 à 5) ;
  cible ≤ 6 ms non tenue ; référence 4,9. La propagation incrémentale recalcule 97 % des nœuds (la fenêtre change de nœud à chaque `lire`) et coûte plus que
  la complète (10,4 contre 7,1 ms) : la complète est le défaut. Voisinage takalaya : lectures 80 fois plus rapides, pas plus vite au total
  (le coût est dans la construction Python du calque).
- **Les vrais commits** (Cortex 100 commits, CommitPackFT dev / test) et la courbe k en boucle : joués le 2 novembre après le redémarrage,
  §21.5.

## 21.5 — Fin de F2 : les vrais commits et la courbe k (2 novembre, 01 h 30 → 06 h) `✅`

Rapport : `docs/rapports-agents/2026-11-02-plan-fusion-f2-commits.md`. Même protocole que P1 (§19) : 100 commits de Cortex (42 + 42 avec tests),
CommitPackFT dev 544 / test 1 384 fichiers de ≤ 40 opérations, juge commun (pytest, arbre identique non trivial, faible, bon endroit).

- **Démonstrations** `commits-graphe` : 7 928 tâches, 212 368 pas, 5 557 exclus — exactement les comptes des typées (le graphe change l'état, pas
  les actions) ; 209 s à 6 ouvriers ; 3,7 Go.
- **Imitation** (dev CommitPackFT, 6 époques) : `g04m` 0,53 M **57,3 %** d'actions justes (0,45 M typé 55,0), `g2m` 2,29 M **62,4 %** (2,2 M
  typé 59,9) ; sorte, type, nom pointé +1 à 3 points ; texte libre égal (25,9 / 34,9 % contre 26,4 / 34,7).
- **Vrais commits : 0 pytest / 84 et 0 commit à arbre identique / 100 (Cortex) pour `g04m` et `g2m` ; CommitPackFT ≤ 40 op. : 0 fichier non
  trivial au `g04m`, 4 au `g2m`** (P1 : 1 au 0,45 M typé, 7 au 2,2 M typé ; tous des numéros de version dictés par le message : `'1.0.3'`, `0.1.1`,
  `0.12.0`, « candidate 9 », 8 à 12 pas). Conduite : Cortex faible 62,8 / 66,0 (`g04m`) et 74,4 / 78,0 % (`g2m`) contre 85,5 / 81,1 et 89,0 / 90,6
  (typé) ; bon endroit 65 / 69 et 64 / 58 % contre 88 / 90 et 94 / 94 ; CommitPackFT faible `g04m` 45,4 / 50,4 % (81,2 / 80,3), `g2m` 73,4 / 73,5 %
  (79,3 / 79,4), à bon endroit égal (85,6 / 87,5 et 88,0 / 87,6 contre 87,1 / 88,9 et 90,9 / 89,4) ; fichiers rendus identiques à l'avant 101
  (Cortex, typé 30) et 259 / 575 (CommitPackFT `g04m`, typé 48 / 131) ; `g2m` 371 fichiers à la borne de 1 500 pas sur CommitPackFT (typé 62 : une
  boucle de `lire`) ; refus 259 et 1 449 (typé 1 et 0) ; pas 12,9 à 21 ms (typé 4,9 à 10).
- **Où ça casse** (lu) : (1) boucles d'actions — `délier` une à une les instructions du fichier (`carriere.py` : 1 342 `délier` jusqu'à 1 500
  pas ; 115 fichiers sur 331), `créer` le même nœud 80 fois puis `rembobiner` (743 des 834 fichiers inchangés de CommitPackFT) ; (2) la valeur
  recopiée est celle en place (`copier $1 #2252 texte='/login'` → `remplacer #2252 $1` ; 89 fichiers) ; (3) actions hors de la sous-tâche offertes
  par le masque (`délier` hors du sous-arbre de la version 1 511 refus, `lier … nom` 21) ; (4) le mauvais frère à lire (`install_requires` au lieu
  de `version=` pour « Change version number to '1.0.3' » au `g04m` ; le `g2m` lit `mot_clé#2 version` et réussit en 10 pas : la taille rend
  l'appariement nom du nœud ↔ mot du message).
- **Courbe k en boucle fermée** (`g04m` 10 époques, 367 tâches) : k = 1 **303** (ordre 1 / 15, remplacement 26 / 33, 9,0 ms par pas), k = 2
  **305** (ordre 6 / 15, 10,7 ms), k = 3 **305** (ordre 5 / 15, 20 ms en torch), k = 5 **314** (ordre 4 / 15, remplacement 31 / 33, faute 42 / 82,
  14,2 ms) : monte avec k de 11 tâches au plus, la faute n'est pas monotone (40 / 33 / 40 / 42) ; le gain sûr est ordre + remplacement entre k = 1
  et k ≥ 2 ; k = 5 reste sous le `g2m` k = 3 (321). **Pas 5** : les 84 tâches du train perdues refaites (`code-v2-graphe-84`, 74 275 pas de
  train, 0 exception, vocabulaire identique) ; `g04m` 20 époques : imitation 99,82 % (99,71 sans elles) ; **boucle 312 / 367 : 312 ne bouge
  pas** (faute 40, remplacement 29, ordre 6 : le bruit d'un entraînement).
- **Réponse à la question posée** : le pilote à graphe ne fait PAS mieux que le pilote à traits sur les vrais commits ; il fait moins bien en
  conduite, à issue égale (0). Ce qui manque est ce qui manquait à P1 (60 % des valeurs neuves hors du message et du fichier) plus deux
  informations que les traits donnaient et que trois tours de propagation ne retrouvent pas : « cette valeur est déjà là » et « ce nœud est hors
  de ma sous-tâche » — deux jointures que takalaya peut rendre comme arêtes du calque.

## 21.6 — Ce qui reste `⬜`

1. Le coût d'un pas : la construction du calque côté takalaya (`node_lines(ids)` à côté de `neighbors_packed`), un calque stable sur la tâche
   (pour que l'incrémental serve), moins de tours quand la fenêtre est petite.
2. L'ordre des arguments (6 / 15) : une arête « même nom » (jointure par takalaya) entre une valeur du but et les nœuds qui portent ce nom.
3. ~~Refaire `code-v2-graphe` sans les 84 tâches perdues du train et réentraîner ; la courbe k en boucle fermée~~ (faits, §21.5) ; corrections +
   renforcement sur le graphe ; les boucles d'actions et les deux jointures (« même texte », « sous-arbre de la version ») de §21.5.
4. F3 : les faits d'erreur et les notes de P4 comme nœuds du calque (déjà pointables quand la fenêtre les montre) sur le jeu v3.

# 23. PLAN-FUSION F4 : le choix de la copie appris sur les trous de P3 (2 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-02-plan-fusion-f4-copie-trous.md`

## 23.1 — De quoi on parle, sur un cas `✅`

Un **trou** (P3, PLAN-INTELLIGENCE §2.7) : une fonction du corpus dont un sous-arbre de 1 à 12 nœuds est retiré ; la tâche est de le recréer.
Cas réel (CommitPackFT, `EmilStenstrom__nephele/providers/output/terminal.py`, `Provider.output`) : `print("\n".join(text))` retiré ; la cible typée
dit `appel → nom print (portée / natif), appel → attribut join (import), littéral "\n" (copie / corpus), nom text (portée)`. F4 pose ce trou comme
**trois pas du pilote à graphe** (F2) : (1) le **squelette** — 21 décisions sous le masque du schéma (`appel` parmi 22 types d'expression,
`fonction` parmi ses 4 rôles, `contexte=lecture` parmi 8 valeurs… FIN) ; (2) les **feuilles visibles** — 4 décisions à 202 candidats (159 natifs
du dépôt, 12 définitions, 31 littéraux, ⟨ailleurs⟩) : `print` → le natif, `text` → la variable, `join` et `"\n"` → ⟨ailleurs⟩ ; (3) la **copie** —
17 sous-arbres de même forme ancrés sur `print` et `text` (34 nœuds ajoutés au calque, reliés par `copie:corpus` et `même_place`) : 11 candidats
portent `join`, aucun ne porte `"\n"` (copie non ancrée : l'échantillon de 400 formes `X.Y` ne la contient pas).

## 23.2 — Ce qui est construit `✅`

`code_trous.py` : `CalqueDeTrou` (la fonction lue dans l'archive par `calque_members` + une lecture `neighbors_packed` SORTANTE — les entrantes
d'un natif font 14 millions d'arêtes pour 60 trous —, la marque du trou, `visible_names` avec exclusion du sous-arbre (D142 / D146), les membres de la
classe, 48 littéraux du fichier, le squelette posé, les candidats de copie par `Corpus.egalites` ancrées sur les feuilles connues avec le masque de
P3 (train seul : aucune fuite), les membres de module par `Corpus.module`), `Regles` (le schéma comme masque : `FAMILLE_VISEE`,
`parties_du_schema` ; attributs décidés = portés par ≥ 2 % des nœuds du type et ≤ 40 valeurs), `Vocabulaire` (344 symboles, 131 rôles d'arête), les
décisions des trois pas, les démonstrations compactes (int16 / int32, par tranches). `code_trous_reseau.py` : `PiloteTrous` (lignes → 3 tours de
`Propagation` → décodeur causal à attention croisée ; candidat = vecteur du nœud + symbole + rang ; g04m 408 816, g2m 1 948 672 paramètres),
entraînement, `Decodeur` pas à pas. `code_trous_mesurer.py` : boucle fermée, témoins (sans copie, règle du premier candidat), variantes au
squelette du corrigé, plafond des candidats, lecture de trous. 6 ms par trou pour construire les trois pas ; 100 000 trous → 239 736 pas en
2 × 228 s à 6 ouvriers (8,3 Go).

## 23.3 — Les mesures `✅`

- **Plafond des candidats (sans réseau, squelette et feuilles visibles du corrigé)** : dev **79,0 %** des trous sans lettre libre, test 77,4 (borne P3
  94,9 / 95,1) ; règle du premier candidat 74,6 / 70,8. Par origine (dev) : portée atteignable 97,2 %, copie 69,5 (36,9 visible + 32,6 copiable),
  import 73,6, littéral égal 89,7. **La marge du choix appris est de 4 à 7 points ; l'écart à la borne (16 à 18 points) est dans l'ensemble des
  candidats** (copie non ancrée, chaînes d'attributs, méthodes des natifs).
- **Imitation** (8 époques, lot 64) : g2m dev décisions justes 86,3 %, pas justes 50,0 (squelette 43,8, feuilles 49,0, copie 69,1) ; g04m 85,1 / 46,1.
  Écart train / dev : g2m +2,8 décisions / +5,5 pas ; g04m +0,8 / +1,2 : pas de mémorisation (le témoin texte de 33,6 M apprenait par cœur).
- **Boucle fermée, g2m (dev / test)** : squelette juste 43,4 / 40,5 % ; arbre identique 24,2 / 20,4 ; sans lettre libre 25,5 / 21,4 (sans copie
  24,8 / 20,0 ; règle 25,7 / 21,2). **Au squelette du corrigé** : sans lettre libre 38,3 / 32,4 (sans copie 35,7 / 28,8 ; règle 39,2 / 33,8) ;
  feuilles de portée justes 62,6 % (plafond 97), de copie 24,0 (règle 32,3, sans copie 14,4, plafond 69,5), d'import 19,2 (règle 22,8). g04m :
  21,5 / 17,2 arbre identique ; 34,3 / 29,6 au squelette du corrigé.
- **Lecture** : la copie dans le calque apporte +2,6 à +3,6 points de trous et +10 points de feuilles de copie ; **le choix appris ne bat pas la
  règle du premier candidat** (−0,9 point de trous, −8 points de feuilles de copie) ; le maillon faible est le pointage des feuilles visibles
  (quelle variable va ici : 62,6 % justes) et le squelette (43 %) — deviner un code retiré est sous-déterminé par le contexte, ce que la borne de P3
  ne mesure pas (elle suppose la valeur voulue connue).
- **Coût** : 134 ms par trou en boucle fermée (g2m, processeur, 6 ouvriers : construction 4, squelette 43, feuilles 22, copie et témoins ~60) ;
  g04m 66 ms ; calque 320 nœuds / 355 arêtes en médiane (841 / 938 au plus) ; entraînement 355 s par époque (g2m), 287 (g04m).

## 23.4 — Ce qui reste `⬜`

1. Le pointage des feuilles visibles : le modèle ne sait pas QUELLE variable va à une place ; les arêtes `référence` des autres occurrences
   (où `text` est lu ailleurs), les types statiques (`attribut:résolution`), plus d'époques (les courbes montent encore à 8).
2. Les candidats : classement des formes non ancrées par fréquence des feuilles (un index « valeur la plus fréquente à chaque place d'une
   forme » dans takalaya ou P2) ; chaînes d'attributs (`os.path.join`) ; méthodes des types natifs ; paramètres nommés des fonctions du fichier.
3. La mesure séparée du choix de copie : les 1 998 feuilles de copie du dev, candidats du corrigé, modèle contre règle, par nombre de candidats.
4. 500 000 trous et F5 (vecteurs de base appris puis gelés) : non lancés — la condition du plan (le choix appris dépasse nettement les témoins)
   n'est pas remplie.

# 22. PLAN-FUSION F3 : les faits d'erreur et les notes de P4 comme nœuds du calque de travail (2 novembre 2026) `✅` fait · mesures en §22.3

Rapport : `docs/rapports-agents/2026-11-02-plan-fusion-f3-erreurs-notes.md`. Code : `poc/pilote/code_graphe_erreurs.py` (neuf), ajouts dans
`code_graphe.py`, `code_etat.py`, `code_demonstrations.py`, `code_entrainer.py`, `code_boucle.py` ; `poc/tests/test_pilote_code_graphe_erreurs.py` (3).

## 22.1 — De quoi on parle, sur un cas `✅`

Réparation du dev v3 `voisinage.py:autre_parente.parente:217` (`==` muté en `!=`) : après `lancer_tests`, l'environnement de P4 a écrit dans le
calque de la tâche un fait `erreur_de_test` (`AssertionError assert None == 'brother'`, obtenu `None`, attendu `'brother'`, point d'échec
`test_voisinage.py l. 51`), un `cadre_d_erreur` et trois `valeur_locale` (`titre = 'Robin Gibb'`, `mots = […]`, `k = 10`). En F2, ce fait était
une ligne de la fenêtre au type inconnu, au texte = le chemin du test, aux parties de rôle inconnu. En F3 : un nœud à ligne typée (type, nom = le
test, texte = l'exception, le message, l'obtenu et l'attendu en 16 jetons) relié par `cible` à la fonction du point d'échec, `site` à
l'assertion, `cadre#1`, `locale#1…3`, et le but `réparer` relié à lui par `erreur#1` ; la note du pilote `hypothèse : fonction_fautive=parente`
est un nœud relié au but (`note#1`) et à la fonction (`cible`). Au pas 8 : 46 nœuds, 168 arêtes (F2 : 46 et 160), 6 faits.

## 22.2 — Ce qui est construit `✅`

`EtatGrapheErreurs` (lignes de faits, arêtes des faits, notes et erreurs des cadres de la pile même hors fenêtre, `indices_de_faits`) ;
`ConstructeurErreurs` (`noter` en 4 décisions : sorte, cible, paires clé = valeur, FIN ; les 22 sortes du jeu v3) ; `cles_de_noter` ; les tâches de
réparation du jeu v3 refaites depuis le jsonl (texte muté par `mutations_de`, tests cassés par `recherche.tuer`) ; ablation
`sans_aretes_de_faits`. Démonstrations `code-v3-graphe` : 3 642 tâches, 120 801 pas, 2 297 exclus (dont 596 notes dont la valeur était hors des
384 candidats : corrigé par `valeurs_de_note`, démonstrations non refaites).

## 22.3 — Les mesures `✅`

- **Imitation** (dev 22 131 pas, réparation et notes compris) : g04m 96,93 %, g2m 97,50 %, g2m sans arêtes de faits 97,00 %.
- **Boucle fermée** : g2m — les 367 : **314** (F2 321 ; paramètre, renommage, remplacement, nom mort 270 / 270 ; **faute 44 / 82**, cible
  60 non atteinte, F2 45, solveur 45 ; **ordre 0 / 15**, régression : la forme de la réparation recouvre celle de l'ordre dès qu'un nœud
  d'erreur est dans le calque) ; **réparation 154 / 673 (22,9 %)**, solveur 99,3 % ; par mutation : condition niée 40 / 105, comparaison
  35 / 94, renvoi 14 / 63, booléen 15 / 76, argument supprimé 50 / 268, constante 0 / 67 ; ligne fautive dans les faits : 19,4 % avec,
  25,7 % sans — c'est la mutation qui décide. g04m : 311 / 367, faute 36, ordre 8, réparation 124 / 673.
- **Ablation** (g2m, mêmes lignes, aucune arête vers un fait) : faute 42, réparation 143 / 673 (−11, de l'ordre du bruit d'une graine), mais
  43 « rendues fait » à tort contre 16 : l'arête but → erreur porte « ce cadre a encore une erreur ».
- **Pourquoi 23 %** : 93 % des échecs sont UN essai (site + correction devinés, test rouge, `rembobiner`, `rendre échec`) ; le solveur n'a
  qu'un essai dans ses démonstrations ; la valeur à écrire (nom de l'argument retiré 32 / 88 à l'imitation, entier d'une constante) n'est
  pas dans le code et la trace ne la porte qu'en valeur locale.
- **Coût du pas** : 8,9 ms médiane (p95 14,3) sur une réparation profilée (état 4,6, réseau 3,2) — comme F2 ; 18 à 19 ms en boucle sous charge.

## 22.4 — Ce qui reste `⬜`

1. La politique d'essai : brancher `essais` de P4 (K tirages) ou des démonstrations à solveur bruité (`corrections=[False, True]`).
2. La valeur à écrire : une arête « même nom / même valeur » rendue par takalaya entre valeurs locales / notes et nœuds du code.
3. Le poids des familles (ordre 0 / 15) ; les démonstrations à notes refaites ; une seconde graine ; l'ablation sur g04m.
4. La faute : les valeurs rendues par les fonctions appelées par le test (P4 §9.2) — la trace d'une valeur fausse ne porte pas la ligne.

# 24. PLAN-FUSION « F2 corrections » : la boucle de contrôle du pilote à graphe (2 novembre 2026) `✅` fait · rapport `2026-11-02-plan-fusion-f2-corrections.md`

## 24.1 — De quoi on parle, sur un cas `✅`

F2 (§21) avait montré que le pilote à graphe se conduit MOINS bien que le pilote à traits sur les vrais commits, par des boucles d'actions.
Cas : `commit:6907193:poc/ingestion/regles/carriere.py` — au pas 21 le pilote ouvre `modifier_portée carriere.py`, puis joue `<op> délier #2472
corps#7 #2542 </op>`, `corps#6`, `corps#5`… 1 342 fois jusqu'à la borne de 1 500 pas. Après le 4ᵉ `délier`, l'état ne change plus (les quatre
derniers retours lus sont les mêmes, le seau du nombre de parties aussi) : un point fixe, le réseau rechoisit la même sorte. Même famille : `créer`
le même nœud jusqu'à la borne de 80 puis `rembobiner` (90 fichiers « écrit puis jeté »), la valeur en place recopiée (`copier $1 #2252 texte='/login'`
sur un littéral `'/login'`), des `délier` hors du sous-arbre de la version refusés (1 511), le mauvais frère lu (`install_requires` pour `version=`).

## 24.2 — Ce qui est construit `✅`

Dans `poc/pilote/code_graphe.py`, `code_etat.py`, `code_entrainer.py`, `code_commits_demonstrations.py` ; 5 tests
(`test_pilote_code_graphe_corrections.py`). Chaque correction est derrière un trait de l'état (gardé avec le modèle), pour que F2, F3 et F4 voient
ce qu'ils ont appris : **`controle`** — `D_ECRIT` sur la ligne d'un nœud écrit par la version (créé, remplacé, bout d'un lien lié ou délié, renommé,
déplacé) ; la ligne d'état porte la dernière sorte jouée dans le cadre, sa série d'affilée et son total (en seaux : l'état n'est plus un point fixe
avant 1 024 répétitions) ; arêtes `écrit` (état → nœuds écrits, rang 1 ouvert / 2 gardé) et `vu` (état → 12 derniers visités, rang = âge) ;
**`valeur_actuelle`** (le trait de P1 §15.8, réparé : il ne marquait jamais un littéral entier) ; **`noms`** — arêtes `même_nom` entre nœuds de même
nom ou même texte de littéral (≤ 8 par clé ; takalaya D151 `name_keys` par `VoisinageTakalaya.memes_noms`, ou le nom / texte court), arêtes
`message` d'un mot vers TOUS les nœuds du calque. Le masque, sans trait : sources de `lier` / `délier` / `remplacer` / `renommer` et calque de `créer`
dans le sous-arbre où la version est posée, liens de `délier` idem, rôles à `au_plus` retirés de `lier`. `Etat.ligne` gardée par tâche (−10 % de
construction). Démonstrations refaites par round (`code-v2-graphe-c1..c3`, `commits-graphe-c1..c3`), modèles `pilote-code-v2graphe-c{1,2,3}-g04m`,
`pilote-code-v2graphe-c3-g2m`, `pilote-commits-graphe-c{1,2,3}-g04m`, `pilote-commits-graphe-c3-g2m`.

## 24.3 — Les mesures `✅`

Round par round (une correction de plus à chaque round ; `g04m` 0,50 M ; détail et tableau au rapport §0) :
- **masque seul** (modèles F2 sans réentraînement) : 367 → 312 (identique), Cortex refusées 259 → 3, conduite inchangée — le refus n'était pas la cause.
- **`controle`** : 367 → 318 ; Cortex `délier` 40 990 → 2 783, `créer` 11 012 → 2 035, « écrit puis jeté » 90 → 0, rendus identiques 96 → 15, pas par
  fichier 87 → 22, faible 64 / 66 → 83 / 79 %, bon endroit 67 / 70 → 80 / 84 %, bonne fonction 39 / 43 → 56 / 61 % (typé 52 / 51) ; une boucle `lier`
  apparaît (3 fichiers à 1 300) ; `carriere.py` : 104 pas, `lire` jusqu'au littéral, `copier` / `remplacer`, 0 refus — mais la valeur écrite est le mot
  `96` du message.
- **+ `valeur_actuelle`** : 367 → 317 ; fichiers identiques par une valeur recopiée 15 → 9 (`entrainer_marcheur.py` : `copier $1 #3077` sans changement
  → `copier $1 #3040 texte="0"`), à 1 500 pas 54 → 35, la boucle `lier` disparaît.
- **+ `noms`** : 367 `g04m` 316 (ordre 9 / 15), **`g2m` 326 / 367 (faute 46, ordre 10 / 15, remplacement 33 / 33 ; cible 325 atteinte, F2 321, traits
  320)** ; Cortex `g2m` : refusées 1 449 → 0, `délier` 23 140 → 674, pas 171 → 16, faible 75 / 79 → 84 / 86 %, **bon endroit 64 / 59 → 38 / 45 %**
  (il ouvre une fonction que le message ne nomme pas) ; CommitPackFT ≤ 40 op. `g2m` **5 non triviaux** (F2 4, typé 2,2 M 7 : des littéraux dictés
  par le message), `g04m` bonne fonction 76 / 79 % (typé 69 / 70), rendus identiques 834 → 59 ; `setup.py 3073a03` : le `g04m` lit maintenant
  `mot_clé#2 version` (F2 : `#14 install_requires`) mais recopie `'1.0.0'` ; le `g2m` écrit `'1.0.3'` (arbre identique).
- **Cortex : pytest 0 / 84 et arbre identique 0 / 100 à tous les rounds et pour toutes les tailles.** Prix : les fichiers qui ne compilent plus montent
  (Cortex `g04m` 17 → 61 ; CommitPackFT 147 → 462) — avant, un fichier bouclait ou était rembobiné, il restait compilable.
- Coût du pas : 11,5 ms sur les 367 (F2 11,8) ; 19 à 23 ms sur Cortex sous charge (un entraînement et 8 ouvriers en parallèle).

## 24.4 — Ce qui reste `⬜`

La boucle de contrôle n'était pas ce qui sépare 0 de 1 sur les vrais commits : la conduite du graphe est au niveau du pilote à traits (au-dessus sur
« bonne fonction »), l'issue ne bouge pas. Ce qui reste faux : les valeurs neuves hors message / fichier (60 %, M1) ; la copie SANS changement (`copier`
puis FIN ; 9 fichiers) et la valeur en place encore prise par le `g04m` malgré le rang 1 ; le choix du nœud ou du rang au `copier` (ordre) et de la
portée quand le message ne nomme rien (`g2m` : bon endroit 38 %) ; la boucle `lier` du `g04m`. D150 `node_lines` non branché (il manque une colonne
« appelants » et le texte court). Mesure suivante qui sépare : les commits simples (valeurs dans le message ou le fichier), où le `g2m` fait 5 / 1 923.

# 25. PLAN-INTELLIGENCE P5 : la réflexion par essais sur la réparation (2–3 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-02-plan-intelligence-p5-reflexion-essais.md`

## 25.1 — De quoi on parle, sur un cas `✅`

Une **réparation** : une fonction de `poc/` a reçu une mutation (le littéral `1` de `[-1]` changé en `3` dans `voisinage.py:parente`), un
test devient rouge ; le pilote doit lire l'erreur et remettre le texte d'origine. En F3, le pilote ne jouait qu'UN essai : il descend au
site, écrit une correction, le test reste rouge, il rend « échec » (93 % de ses échecs). P5 lui apprend le second essai : relire l'erreur,
jeter l'essai (`rembobiner`), en écrire un autre — et ne pas refaire le même.

## 25.2 — Ce qui est construit `✅`

`reflexion/solveur_bruite.py` (un essai faux plausible avant le juste, sa note fausse, marqué hors de la perte) ; `pilote/code_essais*.py` :
la valeur d'une note pointable (trait `notes_pointables`), le fait `essai_raté{cible, valeur_écrite}` et le masque des écritures ratées
(`essais_rates`, `masque_essais_rates`), `rendre fait` après un test vert (`rendre_sur_vert`), les refus du gel (« noeud inexistant ») rendus
comme actions refusées, les traits d'état limités à la réparation (`traits_de_la_tache`), le poids des familles (`plafond:N`, `egal`), la
borne d'essais et les K versions en boucle fermée ; démonstrations `essais-v3` → `essais-v5` ; 9 tests.

## 25.3 — Les mesures `✅`

| | F3 `g2m` | P5 `g2m` plafond (2 nov.) | **v5d `g2m` aucun (3 nov.)** | cible |
|---|---|---|---|---|
| réparation | 154 / 673 | 105 | **180 (26,7 %)** | > 269 |
| réussies après un essai raté | 0 | 56 | **51** | |
| seconds essais identiques | 2 / 3 | 31 / 282 | **2 / 511** | |
| « rendu fait » à tort | 16 | 25 | 61 (tous à test vert) | |
| faute | 44 / 82 | 27 | **41** | ≥ 60 |
| ordre | 0 / 15 | 8 | **1** | ≥ 6 |
| les 367 | 314 | 295 | **309** | ≥ 321 |

Borne d'essais (`g2m` aucun v5d, réparation) : 1 → 129, 2 → 159, 3 → 162, sans borne 180 (357 tâches à 1 500 pas). Lu en cours de route :
apprendre l'essai faux fait imiter « parfois une correction fausse » (premier essai vert 170 → 64) ; le retirer de la perte sans lui donner la
note de l'essai juste fait abandonner au premier test rouge (435 / 673) ; donner aux familles non réparation un trait d'état absent de leurs
démonstrations casse le remplacement (0 / 33).

## 25.4 — Ce qui reste `⬜`

Savoir s'arrêter (357 tâches à la borne sans `--essais-max`) ; l'ordre (1 / 15) et la faute (41 / 82) sous leurs cibles ; « état trop
grand » (14) ; le masque des essais à plusieurs écritures ; K versions non mesuré. **PRÊT POUR LA PASSE : `pilote-essais-v5-g2m-aucun.pt`**,
options au rapport §7.

# 26. Le réessai filtré par les tests sur les vrais commits (2–3 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-02-plan-reflexion-k-essais-commits.md`

## 26.1 — De quoi on parle, sur un cas `✅`

Idée de l'utilisateur : le pilote à graphe corrigé (§24, `g2m` c3) va au bon endroit d'un commit mais écrit une valeur fausse ; le dépôt a un
filtre exact (ses tests) et takalaya ouvre K versions pour K essais (§20). Donc : tirer K trajectoires (chaque choix tiré selon softmax(score / T)),
chacune dans sa version, filtrer chaque fichier rendu, garder le premier vert. Cas : `cea8c10 setup.py`, « Increment version to 0.2.1 » —
au choix le plus probable (T = 0) le pilote rend le fichier inchangé ; à T = 0,7, l'essai 6 sur 8 écrit `copier #2258 texte='0.2.1'` (arbre identique),
l'essai 2 écrit `'0.1'`, les essais 3 et 5 recopient `'0.2'`. CommitPackFT n'a pas de tests : son filtre est « compile et diffère de l'avant ».

## 26.2 — Ce qui est construit `✅`

`poc/pilote/code_kessais.py` : la BORNE (un fichier est couvert quand toutes ses valeurs neuves sont un mot du message, un identifiant ou un
littéral du fichier d'avant, un natif, un attribut d'un module importé), les K essais (chacun dans un processus fils tué à 90 s : des pas de
l'environnement ne rendaient pas la main), le filtre (pytest du commit avec les autres fichiers du commit à leur texte d'après ; cache disque des
verdicts), le juge (arbre identique ; pour un commit de Cortex, pytest avec tous les fichiers gardés), `--relire` (lecture croisée avec la borne),
la règle `garde_log_proba` (parmi les verts, la trajectoire la plus probable). `poc/pilote/code_critique.py` : un critique de 7 041 paramètres
(43 traits : rendu, trajectoire, log-probabilités et accord des K essais), partage par commit. 3 tests (`test_pilote_kessais.py`).

## 26.3 — Les mesures `✅`

- **Borne** : Cortex 7 fichiers couverts sur 331, **0 commit** ; CommitPackFT ≤ 40 op. 561 / 1 928 (522 / 1 852 non triviaux) ; simples 420 / 420.
- **Cortex** (`g2m` T = 0,7 et 1,0, `g04m` T = 0,7 ; K = 1, 2, 4, 8) : **pytest 0 / 84, arbre identique 0 / 100 partout** ; 0 essai non trivial juste
  sur 7 944 ; filtre vert 96 → 114 fichiers, toutes des coïncidences dans les 114 fichiers où pytest passe déjà avec le fichier d'avant.
- **CommitPackFT ≤ 40, non triviaux justes, `g2m`** : choix le plus probable 5 ; filtre « compile » 6 à tout K ; **règle filtre + log-probabilité
  11 à K = 8, T = 0,7** ; un essai juste parmi K (filtre parfait) 6 → 8 → 12 → **18** ; T = 1,0 : 11 / 15 ; T = 0,5 : 8 / 16. `g04m` : 1 → 4 → 7.
  Simples (test 318) : 0 → 1 (règle) → 3 (parfait).
- **Critique** : CommitPackFT test (`g2m` T = 0,7) 4 contre la règle 5 (parfait 10) ; aire ROC 0,91, précision 7,5 %, rappel 27,5 % ; Cortex : 0 pytest
  évité par l'ordre (2 068 → 2 070), −28 % en garde (1 489 pytest, 164 verts sur 165, tous des coïncidences).

## 26.4 — Ce qui reste `⬜`

Le réessai choisit, il ne produit pas : la valeur absente des origines pointables (1 330 / 1 852 fichiers de CommitPackFT, 324 / 331 de Cortex ;
`78497a5` : `'bin/fuel-download'` = `bin/` du fichier + `fuel-download` du message) reste hors d'atteinte quel que soit K. Sur les fichiers couverts,
le pilote ne tire la bonne valeur en 8 essais que 15 fois sur 522. Suite naturelle : renforcement sur CommitPackFT avec la règle comme récompense
douce et le filtre parfait comme plafond (§6.2 de PLAN-INTELLIGENCE) ; essais qui se lisent (l'erreur ou la note de l'essai i vue par l'essai
i + 1 : `fork_version`, absent du module gelé) ; valeurs composées (P3-b, §27).

# 27. PLAN-INTELLIGENCE P3-b : la copie de forme sur les trous, puis sur les vrais commits (2 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-02-plan-intelligence-p3b-trous-formes.md`

## 27.1 — De quoi on parle, sur un cas `✅`

Un trou (P3) est un sous-arbre de 1 à 12 nœuds retiré du corps d'une fonction. Le pilote de F4 refait son **squelette** (l'arbre sans les textes)
décision par décision, puis pointe les **feuilles** (les textes). Exemple : dans `GeoHashLocation.__init__` (elasticsearch), `if ⟨TROU⟩:` dont le
corrigé est `geohash is not DEFAULT` ; F4 construit `geohash is not None` (squelette faux : un littéral au lieu d'un nom). P3-b ajoute une décision
« forme » : le pilote pointe un sous-arbre déjà écrit de même forme — ici `_name is not DEFAULT`, plus haut dans le fichier, au même site — qui pose
les trois nœuds d'un coup ; les feuilles `geohash`, `DEFAULT` sont ensuite pointées comme dans F4.

## 27.2 — Ce qui est construit `✅`

`code_trous_formes.py` : la table des sites (73 sites, 1 014 046 trous du train), les candidats de forme (≤ 28 : 12 du fichier, 16 de la table), la
décision « forme » dans le calque du pas 1 (genre de nœud « forme », arêtes `forme:fichier|corpus`, `forme_de`, `même_forme`), la variante
**scindée** (la construction de F4 apprise sur tous les trous, comme une suite à part), les démonstrations compactes (5 Ko par trou ; 300 000 trous
du train) et la boucle fermée. `code_trous_commits.py` : le trou posé dans le fichier d'AVANT d'un vrai commit, au sous-arbre qui porte la valeur
neuve (Cortex : base des fichiers d'avant à part) ; une insertion devant un nœud conservé n'est pas un remplacement.

## 27.3 — Les mesures `✅`

- Plafond : forme juste proposée 79,7 % dev / 79,1 % test (quelque part : 97,2 %).
- Arbre identique dev / test (F4 `g2m` 24,2 / 20,4 ; règle « premier candidat » 25,1 / 20,5 ; borne 94,9 / 95,1) : `g2m` 100 000 26,1 / 19,8,
  scindé 26,0 / 21,0, **scindé 300 000 27,9 / 23,5** ; `g8m` scindé 100 000 25,2 / 20,2, 300 000 27,7 / 23,0 (la taille n'aide pas). Squelette juste : 43,4 / 40,5 (F4) → 47,2 / 45,1 → **49,1 /
  46,7**. Feuilles à l'oracle (`g2m` 300 000, dev) : portée 68,0 % (F4 62,6), copie 29,3 (24,0), import 24,2 (19,2), nom nouveau 55,9 (55,9).
- Choix de la forme : juste pointée une fois sur deux quand elle est proposée ; 306 erreurs sur 333 lues = une autre forme du fichier au même site.
- Vrais commits, le bon endroit donné : valeurs neuves produites Cortex 127 / 6 941 (F4 64), CommitPackFT 52 / 2 651 (F4 44) ; 11 % des valeurs de
  Cortex et 31 % de CommitPackFT tombent dans un trou.

## 27.4 — Ce qui reste `⬜`

Le `g30m` n'est pas lancé (seuil +5 points non atteint : `g8m` 300 000 à +3,5 / +2,6) ; plus de trous (la courbe du volume monte encore). Des candidats du dépôt et
du corpus classés par ressemblance avec le contexte (le trou de 7 à 12 nœuds : 26 % proposés pour 81 % existants). Pour les commits : lire le message
dans le calque du trou (`'order'` y est écrit) et écrire une chaîne ou un nom neuf ; un trou plus grand qu'une fonction existante.

# 28. Les tuteurs du code entrent dans le pilote des commits (3 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-03-tuteurs-dans-le-pilote-commits.md`

De quoi on parle : un **tuteur** (PLAN-TUTEUR §1) rend, à un pas, une liste d'options notées par ce que takalaya sait ; jusqu'ici les tuteurs
du code (G1, G1 b, G3) étaient mesurés sans réseau. Ici trois d'entre eux entrent dans la boucle du pilote à graphe des commits (le c3 de §24,
traits `controle,valeur_actuelle,noms`), chacun derrière une option, mesurés séparément sur les 100 commits de Cortex (331 fichiers) et sur
CommitPackFT ≤ 40 opérations. Code : `poc/pilote/code_tuteurs.py` ; options `code_commits_demonstrations --ordre-tuteur [sans_regle_5]`,
`code_commits_boucle --priori-lambda λ`, `--masque grammaire,bloc,lié,appels` ; 3 tests (`tests/test_pilote_code_tuteurs.py`).

## 28.1 — L'ordre d'un commit (G1 b cas 18) dans les démonstrations `✅`

Les démonstrations rejouent les opérations de référence dans l'ordre du tuteur (définition avant lecture : `import json` avant
`json.dumps(…)`). Lectures créées avant leur définition 2 430 → 0 sur 7 928 tâches ; la règle 5 du tuteur (les `lier` d'un corps avant les
`délier`) rend le rang d'un `lier corps#k` illisible (imitation 90,1 → 36,0 %) : variante sans la règle 5 (imitation 59,3 %, c3 59,9 ; valeur
d'un nom 43,6 → 49,0 %). Cortex, `g04m` : **ne compile pas 61 → 32 (complet) / 38 (sans règle 5)**, faible +4 à +9 points, bonne fonction −10
points ; `g2m` sans règle 5 : moins bien que le c3 partout (ne compile pas 8 → 52). pytest 0 / 84, arbre identique 0 / 100 pour tous.

## 28.2 — Où modifier (G3 cas 11) comme a priori × réseau `✅`

Score du réseau + λ · log(U · p(portée)) à la cible d'`ouvrir_sous_tâche` et à la partie lue du fichier, sans réentraînement. CommitPackFT
dev (`g2m`, λ = 1) : bon endroit 88,1 → 88,8 %, bonne fonction 61,9 → 62,9 % (2 portées par fichier : peu à départager). Cortex `g2m`, λ = 1 :
bon endroit 38,4 · 44,7 → **42,4 · 45,9 %**, bonne fonction 22,7 · 28,9 → **27,3 · 30,8 %**, faible 84,3 · 86,2 → 89,5 · 84,9 % ; 370 choix
changés sur 1 876 décisions jugées ; λ = 3 (retenu sur CommitPackFT dev : bon endroit 179 → 184, bonne fonction 118 → 126 sur 200 fichiers) :
bon endroit **43,6 · 49,7 %**. Au `g04m` (qui allait déjà au bon endroit 8 fois sur 10), λ = 1 fait PERDRE 3 points de bon endroit et 2 à 10 de
bonne fonction (un choix sur trois changé). Cas : `commit:9de0e41:poc/intellect/sans_modele.py`, le `g2m` ouvrait `evaluer`, avec l'a priori
`Repondeur` (la portée de la référence, 7,48 contre 4,25 au tuteur).

## 28.3 — Les tuteurs exacts de G1 comme masque `✅`

Trois versions (v1 → v3) ; la v3 traite les impasses en amont (une source de `remplacer` sans nouveau permis n'est pas proposée). Cortex
`g04m` : **ne compile pas 61 → 53, lit un nom non lié 111 → 76** ; `g2m` : 8 → 9, 79 → 25 ; conduite à ±2 points ; le masque `appels` n'a servi
qu'à bloquer `rendre fait` jusqu'à la borne quand le pilote ajoutait un paramètre sans savoir réécrire les appels. Le masque retire l'erreur
visible, pas l'intention fausse (`nom=_5` devient `nom=__spec__`).

## 28.4 — Ce qui reste `⬜`

Aucun branchement ne fait passer un pytest ni un arbre identique sur Cortex : l'issue reste bornée par les valeurs neuves (§24.5, 60 % hors du
message et du fichier). À essayer : le score du tuteur « où modifier » comme trait de la ligne d'état et un réentraînement (l'a priori seul
gagne 4 points de bon endroit au `g2m`) ; l'ordre sans règle 5 combiné à l'a priori ; une règle de takalaya qui refuse à l'écriture un état qui
ne s'analyse plus, au lieu d'une règle Python par forme d'erreur (§28.3 : 53 fichiers restants, 13 formes).

# 29. PLAN-INTELLIGENCE P3-c : le volume, le choix de la forme, la valeur du message (3 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-03-plan-intelligence-p3c-volume-forme-valeur.md`

## 29.1 — De quoi on parle, sur un cas `✅`

Le pilote de trous de P3-b (§27) refait un sous-arbre retiré d'une fonction en pointant une **forme** déjà écrite (son squelette), puis les
**feuilles** (ses textes). Il fait 27,9 % d'arbres identiques au dev. P3-b désignait trois leviers : le **volume** (la courbe montait de 100 000 à
300 000 trous), le **choix de la forme** (la forme juste proposée n'est pointée qu'une fois sur deux) et la **valeur** sur les vrais commits.
Cas réel du troisième : le commit « Use order in all sponsors view query » insère `'order'` dans `order_by('packages', 'id')` ; le pilote pose la
bonne forme (une chaîne) mais n'écrit rien, car `'order'` n'est que dans le message du commit, qu'il ne lit pas.

## 29.2 — Ce qui est construit `✅`

`code_trous_message.py` : les candidats du message (noms, chaînes dans les guillemets du fichier, nombres, versions, renommages « X -> Y » /
« Y instead of X »), la feuille vide remplie (M2), le renommage appliqué (M4), la feuille pointée favorisée (M1, sans gain) ; sur le cas, M2 écrit
`'order'`. `code_trous_traits.py` : les traits des candidats de forme (fréquence au site, compte dans le fichier, même rang, succession C0, type
C1), un diagnostic par classement linéaire, le complément des démonstrations sans les refaire, la boucle fermée avec traits (crochet
`apres_formes` de `jouer_trou_formes`), et le tirage du million (rang ≤ 3 puis rang 4 à 7).

## 29.3 — Les mesures `✅`

- **Volume** (`g2m` scindé ; arbre identique dev / test) : 300 000 trous 27,9 / 23,5 → 535 000 29,2 / 24,7 → **1 000 000 32,3 / 27,3** (cible
  ≥ 30 % au dev atteinte) ; squelette 49,1 → 53,5 ; forme juste pointée quand elle est proposée 56,3 → 61,7 % ; aucun écart train / dev.
- **Traits sur les formes** : rien (classement linéaire 54,6 → 54,8 % ; réentraîné 27,5 / 22,9). Le réseau a déjà appris ce que disent la
  fréquence, le compte, le rang et la succession ; C1 ne couvre que 5 % des trous du corpus.
- **Message du commit** (le bon endroit donné ; valeurs neuves produites) : CommitPackFT 52 → 84 / 2 651 (`g2m` 300 000) et 86 (`g2m` 1 000 000) ;
  Cortex 127 → 133 / 6 941, et 172 avec le million. Trous de commit entièrement produits : Cortex 58 → 84, CommitPackFT 24 → 56.

## 29.4 — Ce qui reste `⬜`

Le million à 3 époques et le `g8m` sur le million (la courbe du volume monte encore ; à 300 000 la taille n'aidait pas). Le message comme nœuds
appris du calque : il faut des démonstrations avec un message, que les trous de P3 n'ont pas (le réseau de P3-b ne pointe jamais un nœud de genre
inconnu, M3). 78 % des valeurs que le message écrit tombent dans un trou au squelette faux : sur les commits, le squelette reste le premier
maillon. Et 89 % des valeurs neuves de Cortex sont hors de portée d'un trou (fonctions neuves entières).

# 30. PLAN-INTELLIGENCE P3-d : la courbe du volume — époques, 2 M de trous, transfert aux commits (3–4 novembre 2026) `✅` fait · rapport `docs/rapports-agents/2026-11-03-plan-intelligence-p3d-volume.md`

## 30.1 — De quoi on parle, sur un cas `✅`

Le pilote de trous (§27, §29) refait un sous-arbre retiré d'une fonction. P3-c l'a entraîné sur 1 000 000 de trous, 2 époques : il fait 32,3 %
d'arbres identiques au dev, et la courbe montait encore. Le jeu de P3 ne tire que 7 trous par fonction. Le **rang** d'un trou est sa place dans le
tirage de sa fonction. Exemple : une fonction qui a 2 `return`, 4 appels et 30 noms donne aux rangs 1 à 3 un retour, un appel et un nom ; aux
rangs 8 et suivants, presque seulement des noms.

## 30.2 — Ce qui est construit `✅`

- `trous/generer.py --rang-min 7 --train-seulement` : les trous de rang 8 à 30 des mêmes fonctions du train, écrits à part
  (`poc/data/trous/rangs-8-plus/`, 2 612 845 trous). Le test `test_trous_p3d.py` vérifie trois choses : aucune fuite vers le dev ou le test,
  le déterminisme, et que ce sont bien les rangs 8+ du même tirage.
- `pilote/code_trous_volume.py` : le tirage au prorata des sortes du jeu de P3, puis les démonstrations par tâches de 5 000 trous (ouvriers bornés
  à 6 Go de mémoire privée, reprise après arrêt), puis la scission en flux (pic 4,9 Go au lieu de 8 à 11).
- `code_trous_reseau.py` : un modèle sauvé à chaque époque, et plusieurs préfixes de fichiers d'entraînement.

## 30.3 — Les mesures `✅`

- **Arbre identique dev / test** :
  - 1 M × 2 époques : 32,3 / 27,3 ;
  - 1 M × 4 : 33,6 / 28,7 ;
  - 2 M × 2 : 33,5 / 28,5 (même nombre de pas que 1 M × 4 : le supplément vaut deux passes de plus) ;
  - **2 M × 4 : 35,7 / 31,3** (squelette 57,2 / 54,9 ; forme juste pointée quand elle est proposée 65,9 / 63,5 %).

  Pas de plateau : +1,7 point par doublement du calcul. À 4 époques, le million commence à être appris par cœur (décisions justes train 89,1 %
  contre dev 88,5), le 2 M non (89,6 contre 89,4).
- **Vrais commits** (le bon endroit donné, avec les règles du message M2 / M4 de §29) :
  - Cortex : 172 → **185** valeurs neuves produites sur 6 941, trous entièrement produits 84 → 88 ;
  - CommitPackFT ≤ 40 opérations : 86 → 107 sur 2 651 (le 1 M × 4 fait déjà 107), trous entièrement produits 56 → 64.

## 30.4 — Ce qui reste `⬜`

- Le volume est arrêté à 2 M (décision du coordinateur). Il reste trois pistes :
  - 1 M × 8 époques, le témoin strict de la diversité à calcul égal ;
  - de nouvelles fonctions plutôt que de nouveaux trous des mêmes fonctions : les paquets téléchargés non ingérés (2,6 M lignes), qui demandent
    une base ajoutée sans renuméroter CommitPackFT ;
  - plus de calcul sur le 2 M (6 ou 8 époques), puisque le 2 M n'est pas encore appris par cœur.
- Sur les commits, le gain des trous (+3,4 points) se retrouve à peine (2,7 % des valeurs neuves de Cortex). La valeur neuve d'un commit est
  surtout une chaîne ou un nom neuf, que le pilote ne sait pas écrire.
