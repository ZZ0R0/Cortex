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
