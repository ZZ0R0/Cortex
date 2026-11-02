# Les tuteurs du code dans le pilote des commits (3 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé le 2 novembre au soir (minuit passé) par le coordinateur. Périmètre : `poc/pilote/code_tuteurs.py` (neuf),
`poc/pilote/code_boucle.py`, `code_commits_boucle.py`, `code_commits_demonstrations.py` (crochets), `poc/tests/test_pilote_code_tuteurs.py`,
ce rapport, une section de `docs/PLAN-REFLEXION.md`. Rien dans `takalaya/`, `poc/reflexion/`, `poc/tuteurs/` (importés seulement),
`poc/pilote/code_essais*.py`. Ressources : machine chargée (7 Go libres hors cache, 25 Go disponibles ; la carte prise à 82 % par un autre
entraînement au départ, libre à 00 h 10) ; 4 ouvriers au plus, `poc/lancer.sh`.

## De quoi on parle

**Le pilote des commits.** Un petit réseau (0,5 M de paramètres pour le `g04m`, 2,2 M pour le `g2m`) lit le message d'un vrai commit
(« Change version number to '1.0.3' ») et le fichier d'avant, rangé dans takalaya ; il agit pas à pas dans une version du fichier : `lire`
une partie (`lire #2399 mot_clé#2`), ouvrir une sous-tâche sur une fonction (`ouvrir_sous_tâche modifier_portée #2760`), `copier` un nœud
avec un changement (`copier $1 #2281 texte='1.0.3'`), `remplacer` un nœud par un autre, `lier` / `délier` une partie d'un calque. Chaque
action est une suite de **décisions** ; à chaque décision le **constructeur** (`code_etat.Constructeur`) offre une liste fermée de candidats
(les nœuds visibles qu'un rôle accepte, les valeurs d'un attribut…) et le réseau en note chacun ; le plus haut score est choisi. La version
de référence est le `c3` du chantier « F2 corrections » (traits `controle`, `valeur_actuelle`, `noms` : rapport
`2026-11-02-plan-fusion-f2-corrections.md`).

**Ce qui est mesuré** (le protocole de F2, le même juge que le témoin sans takalaya) :
- sur les **100 commits de Cortex** (331 fichiers modifiés, 50 commits dev / 50 test, jamais vus à l'entraînement) : **pytest vert** (84
  commits ont des tests), **arbre identique** (le fichier rendu a le même arbre `ast` que le texte d'après), **faible** (le fichier rendu
  diffère de l'avant et s'analyse), **bon endroit** (une fonction ou classe de premier niveau que la référence touche a été visée),
  **bonne fonction** (les lignes changées tombent dans une unité que la référence change), **ne compile pas** (le rendu ne s'analyse plus
  par `ast.parse`), **refusées** (actions que l'environnement refuse), **ms par pas** ;
- sur **CommitPackFT ≤ 40 opérations** (dev 544 fichiers, test 1 384) : les mêmes, plus **non triviaux** (arbre identique alors que l'arbre
  d'avant différait de celui d'après).
- une mesure ajoutée ici : **lit un nom non lié** — le rendu lit un nom que rien ne lie (ni le fichier, ni les natifs) et que l'avant ne
  lisait pas : à l'exécution, `NameError`. Sur le `g04m` c3, 111 fichiers de Cortex sur 331 (exemple : `poc/tests/test_sans_modele.py` lit
  `FAMILLES`, `Repondeur`, `generer`, `phrase`, jamais importés).

**Un tuteur** (PLAN-TUTEUR §1) : une fonction qui, à un pas, rend une liste d'options avec un score tiré de ce que la base sait ; il a été
mesuré sans réseau par son groupe (G1, G1 b, G3). Ici, pour la première fois, trois tuteurs entrent dans la boucle du pilote, chacun derrière
une option, mesurés séparément.

(sections suivantes remplies au fil des mesures)
