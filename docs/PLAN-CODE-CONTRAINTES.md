# PLAN-CODE-CONTRAINTES — écrire du code comme on répond à 2Wiki

Proposé le 2 novembre 2026 au soir, **validé par l'utilisateur le 2 novembre 2026** (« oui mais ce n'est pas seulement ça » : il valide le
parcours typé et y ajoute les contraintes de succession). Chaque point porte son état : décidé, proposé, ouvert.

# 1. Le constat qui motive ce plan

## 1.1 Pourquoi 2Wiki marche — décidé (constat mesuré)

« Qui est le père du réalisateur d'Inception ? » : départ `Inception` (lu dans la question), relation `director` → `Christopher Nolan`,
relation `father` → `Brendan Nolan`, arrêt. Trois conditions, chacune mesurée :
- la réponse est déjà un nœud de la base (91,8 % des faits nécessaires sont écrits) : le réseau désigne, il n'écrit pas ;
- le choix est petit à chaque pas (~13 relations, puis ~3,5 cibles) ;
- on connaît la réponse pour s'entraîner : démonstrations = plus courts chemins vers la réponse, puis récompense.
Résultat : 67 % exact sur le dev, 97 % exact quand le chemin existe.

## 1.2 Pourquoi le code n'en profite pas — décidé (constat mesuré)

La tâche « reproduire un commit depuis son message » ne remplit pas la première condition : 60 % des valeurs neuves ne sont ni dans le
message ni dans le fichier ; sur Cortex 7 fichiers sur 331 ont toutes leurs valeurs visibles ; aucun système ne réussit (pilote 0 / 84
pytest, témoin texte 0 / 84). Là où la tâche détermine la réponse (les 367 tâches fabriquées), takalaya gagne : 326 contre 31.
**Conséquence décidée : la mesure principale du code devient une tâche spécifiée (signature + tests), l'équivalent de `dev.sachable.json`.**

# 2. Les trois couches de contraintes, de la plus dure à la plus souple

Écrire du code = à chaque pas, choisir l'élément suivant dans une liste fermée que takalaya donne, ordonnée ; le réseau choisit dans cette
liste, les tests tranchent.

## 2.1 Ce qui est permis par la grammaire — décidé (existe)

Les règles-nœuds de takalaya (D79–D86 : 1 550 règles pour Python) : après `def` vient un nom, des paramètres, un corps ; `return` seulement
dans une fonction. Le masque du pilote les applique déjà (0 action hors du masque depuis P1).

## 2.2 Ce qui est permis par les types — décidé (à construire, pas C1)

Une fonction est un nœud relié par `accepte` aux types de ses paramètres et par `rend` à son type de retour ; une méthode par `méthode_de`
à son type. Source : typeshed (662 fichiers de la bibliothèque standard présents sur la machine, fournis avec jedi), annotations des
paquets tiers, valeurs observées à l'exécution des tests (faits `valeur_locale` de P4). Exemple : `str` a 45 méthodes publiques, dont 19
rendent un `str` ; `def slug(titre: str) -> str` avec le test `slug(" Hello World ") == "hello-world"` se parcourt
`titre → strip → lower → replace(" ", "-")`, les deux littéraux pris dans le test (comparaison entrée / sortie).

## 2.3 Ce qui est attesté dans le corpus : les successions comptées — décidé (idée de l'utilisateur, à construire, pas C0)

Ce qui suit quoi dans du vrai code, compté, rangé dans takalaya comme des liens comptés entre nœuds (comme les comptes de la prose).
Mesure faite le 2 novembre au soir sur 15 805 fichiers (bibliothèque standard + 104 paquets tiers, script `successeurs.py`) :
- variable affectée par `re.match(...)` : usage suivant `.group` 88 % (56 cas, 4 successeurs distincts) ;
- variable affectée par `subprocess.Popen(...)` : `.communicate` 68 %, `.wait` 14 % (59 cas, 8 distincts) ;
- variable affectée par `re.compile(...)` : `.match` 41 %, `.search` 24 %, `.sub` 16 % (250 cas, 10 distincts) ;
- `x.encode(...)` suivi de `.decode` 74 % (100 cas, 11 distincts) ; `x.strip()` suivi de `.split` 32 %, `.lower` 22 % (371 cas, 19 distincts) ;
- après une définition de fonction dans un corps de classe : une autre définition 88 %, une affectation 4 % (244 122 cas).
Trois sortes de successions : (a) méthode enchaînée après méthode ; (b) usage d'une variable après l'instruction qui l'a produite (le
producteur fait office de type, même sans type déclaré) ; (c) instruction ou forme après instruction ou forme dans un corps. Le contexte
d'une succession = la forme du nœud précédent et le rôle de la place (D138 index des formes, D154 `form_place_values` en sont déjà une
partie : la valeur la plus fréquente à chaque place d'une forme).
Ce que ça change : la liste offerte au réseau est ordonnée par compte ; l'inattesté reste possible mais derrière. C'est explicitement ce
qu'un grand modèle de langue apprend implicitement (la suite probable), ici au niveau des nœuds, lisible, comptable, modifiable.
Ouvert : l'ordre du contexte (1 ou 2 éléments précédents) et le repli quand le contexte est rare (comme un modèle n-gramme à repli).

## 2.4 Les gabarits pour le contrôle — décidé (existe en partie, P3-b)

Une forme déjà écrite aux feuilles vides (`for x in xs: if ⟨cond⟩: acc.append(⟨expr⟩)`) : choisir un gabarit, puis remplir ses trous par
pointage. P3-b : la forme du corrigé est parmi 28 candidats pour 79,7 % des trous du dev, quelque part pour 97,2 %.

# 3. Les pas, dans l'ordre, avec la mesure qui décide

- **C0 — calque des successions** (proposé, à lancer) : calculer depuis les bases `code-*.rkyv` (22 M d'ids, arbres déjà ingérés) les trois
  sortes de successions comptées, les ranger dans takalaya. Mesure : sur du code tenu à part (CommitPackFT dev, fichiers de Cortex), part
  des éléments suivants qui sont dans les k premiers attestés (k = 1, 5, 20), par sorte ; c'est l'équivalent de la couverture de 2Wiki.
- **C1 — calque des types** (proposé) : typeshed, annotations des tiers, `valeur_locale` ; relations `accepte`, `rend`, `méthode_de`,
  opérateurs. Mesure : part des appels du corpus résolus vers un nœud typé (cible 80 %).
- **C2 — jeu sachable du code** (proposé) : MBPP (licence à vérifier) et fonctions du corpus avec entrées / sorties enregistrées.
  Mesure : part des corps exprimables en ≤ k pas (successions, types, gabarits) avec des littéraux pris dans la spécification.
- **C3 — solveur sans réseau** (proposé) : énumération ordonnée par les successions, filtrée par les tests. Borne + démonstrations.
- **C4 — marcheur sur le code** (proposé) : le réseau de 2Wiki / du pilote sur ces listes ; imitation puis récompense par les tests ;
  mesure MBPP test contre le témoin texte de même taille.
- **C5 — branchement dans le pilote** (proposé) : les 367, les commits simples, les trous de P3-b (squelette deviné 43–47 % aujourd'hui).
