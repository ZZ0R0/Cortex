# Plan 3, l'environnement de la réflexion récursive (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §6 (plan 3) ; conception et mesures reprises en §10 de ce document. Code : `poc/reflexion/` ; tests :
`poc/tests/test_reflexion_environnement.py`. Tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

## Chiffres bruts (état courant)

*(en cours : le jeu complet tourne ; les chiffres viennent de `data/jeux/reflexion/resume.json`)*

## De quoi on parle

Le modèle actuel réfléchit dans sa fenêtre de texte et ne fait que lire takalaya. Le plan 3 met la réflexion DANS takalaya, sur du code :
- **la tâche est un calque** : « ajouter `strict` à `double` et mettre à jour ses 4 appelants » est le calque `tâche:N` de `schéma:réflexion` ;
  son but est un fait de ce calque, rendu par un gabarit de takalaya (« ajouter le paramètre « strict » (mot-clé seul, sans défaut) à
  #1915 fonction double … ») ;
- **chaque sous-problème est un sous-calque** : « passer strict=False à l'appel #1974 » est `sous-tâche:1`, rangée dans `tâche:N` ;
  quand elle est finie, `rendre fait` écrit UN fait `résultat` dans la tâche parente et la ferme ;
- **chaque essai est une étape d'une version du code** : les opérations `<op>` vont dans l'étape ouverte de la version posée sur le
  calque du projet ; `essayer` la garde (`commit_version`), `rembobiner` la jette (`rewind_version`) ;
- **chaque retour est un fait** : le résultat de chaque action, des contrôles, de la compilation et de pytest, écrit dans la version de la
  tâche avec le pas, l'étape et la version du code (et pour pytest l'empreinte des textes rendus).

## Détail

### Conception (résumé ; le détail est en PLAN-REFLEXION §10)

1. **Deux versions par tâche.** La version du code (posée sur le calque du projet) reçoit les opérations ; la version de la tâche (posée sur
   le calque `réflexion:tâches`) reçoit le calque `tâche:N`, ses sous-calques et tous les faits. Pourquoi deux : quand le solveur rembobine
   un essai qui a échoué, le fait « le contrôle a échoué : #10121 l. 432 » doit rester — c'est ce qu'il relit pour corriger. Une seule
   version jetterait ce fait avec l'essai.
2. **Une seule version du code pour toute la tâche** : deux versions sont deux piles qui ne se voient pas (D69) ; la sous-tâche du
   3ᵉ appelant doit voir le paramètre que la racine a ajouté. Les sous-tâches écrivent donc l'une après l'autre dans la même version ;
   ouvrir une sous-tâche et la rendre exigent un essai vide (gardé ou jeté), pour qu'un `rembobiner` dans une sous-tâche ne jette que son
   propre essai.
3. **La base ne change jamais d'une tâche à l'autre** : les deux versions sont jetées à la fin ; la base est sauvée une fois et rechargée
   avant chaque tâche (0,6 s pour `poc/` entier) : la même tâche rend les mêmes ids, octet pour octet, quel que soit le processus.

### Découvertes et erreurs trouvées

1. **Les règles d'attributs de `schéma:python` viennent du code analysé, pas du langage** (`vers_v3.regles_d_attributs`) : dans un projet
   sans aucun argument nommé, takalaya refuse de créer `argument_nommé{nom: strict}` (« le type argument_nommé n'accepte pas le rôle
   attribut:nom ») ; même chose pour `étoilé{contexte}`. Sur `poc/` entier, rien ne manque ; sur un petit projet, il manque des règles.
   Correction proposée : les règles d'attributs écrites depuis `ATTRIBUTS_AST` (le schéma), pas depuis les nœuds vus.
2. **Un fait rangé dans un calque doit employer les rôles du schéma de ce calque** : un `résultat_de_test` de `schéma:exécution` écrit
   dans un calque `tâche` de `schéma:réflexion` est refusé (« rôle refusé dans le calque ») et `adopt_in_schema` refuse un rôle déjà
   rangé ailleurs (`AlreadyInCalque`). Contourné : `résultat_de_test` redéclaré dans `schéma:réflexion`, même nom, même gabarit.
3. **Un lien ajouté à un composé ne se rend pas** : `lier #appel mot_clé#1 $2` (sur un appel, qui est un composé) rend `ok` mais le texte
   ne change pas — seuls les liens d'un calque (fonction, fichier) sont des parties rendues. Un appel se modifie en créant un appel neuf
   (ses parties recopiées, plus la neuve) puis `remplacer`. takalaya ne refuse pas non plus ce lien (ni le rôle non accepté, ni la cible
   hors `vers`) : les règles ne sont vérifiées qu'à la création d'un composé.
4. **La fenêtre bornée ne suffit pas aux commits sans navigation** : une opération de commit vise souvent un nœud profond, absent de la
   fenêtre ; sans moyen d'y aller, 18 à 48 % des pas des commits étaient hors du masque. Ajouté : `lire #n rôle` (descendre d'une partie
   depuis le nœud en cours) et `lire $k` ; le solveur remonte les parents jusqu'à un nœud visible puis redescend : 0 à 1 pas hors du masque
   sur 5 commits sur 6 essayés.
5. **Les fichiers de test lourds** : un `lancer_tests` qui touchait `tests/test_marcheur.py` a pris 11 cœurs pendant des minutes ; les
   fichiers de test sont maintenant mesurés seuls une fois, et ceux de plus de 15 s ne sont jamais lancés par `lancer_tests`.

### APIs takalaya manquantes (consignées, `takalaya/` non touché)

1. `version_links_typed(v, nœud)` (ou `version_links(v, nœud, rôle)`) : les liens d'un nœud vus à travers une version. Sans elle,
   l'environnement garde lui-même ce que la version a ajouté ou retiré (`Etape.liens`) pour que la vue montre `paramètre#2` neuf.
2. `version_calque_path(v, nœud)` et `version_head(v, nœud)` (le type) d'un nœud créé dans une version : `calque_path` rend `[nœud]`,
   `calque_type` rend rien. L'environnement garde le type et le calque de chaque nœud neuf (`Neuf`).
3. `parent(nœud)` → (parent de structure, rôle) : l'environnement construit un index fichier par fichier (`Monde.parent`).
4. Une version posée sur plusieurs calques (le projet ET le calque de la tâche), ou une version posée sur une version (la sous-tâche aurait
   sa propre version, versée dans celle de la parente à `rendre`) : aujourd'hui deux versions séparées et une discipline (essai vide pour
   ouvrir ou rendre).
5. `rewind_to(v, étape)` : revenir à une étape gelée, pas seulement jeter l'ouverte.
6. Les ids d'une version jetée ne sont pas rendus : deux tâches de suite dans le même processus n'ont pas les mêmes ids ; contourné par le
   rechargement de la base.

## Ce qui reste
- le jeu complet et ses mesures ; PLAN-REFLEXION §10 ; trajectoires réelles dans ce rapport.

## Commits
- aef24c6 — le code de l'environnement, des tâches, des solveurs, du jeu, et 8 tests.
