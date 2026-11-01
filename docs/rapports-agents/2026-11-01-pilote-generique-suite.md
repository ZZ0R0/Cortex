# Le pilote de 2Wiki sans la table, suite (1er novembre 2026) — rapport de l'agent

Suite de `docs/rapports-agents/2026-10-28-plan4-pilote-sorties-generiques.md` (plans 2 et 4 de `docs/PLAN-REFLEXION.md` ; conception et
mesures en §16.7 et suivants). Code : `poc/pilote/sorties.py`, `etat.py`, `demonstrations.py`, `mesurer.py` ; tests
`poc/tests/test_pilote_sorties.py`. Fichier tenu au fil du travail.

Rappel de ce dont on parle. Le **pilote** est le petit réseau (≈ 2 M de paramètres) qui répond aux questions de 2Wiki en DÉSIGNANT des
actions sur takalaya (résoudre un morceau de la question, suivre une sortie d'un nœud, comparer deux nœuds, répondre, refuser), puis écrit
la phrase en recopiant des noms de nœuds. **La table** est la liste figée de 28 relations de 2Wiki (`director`, `mother`…) que le pilote
v2 (`pilote-calques-1m.pt`) suivait ; chacune cache des règles écrites à la main (par exemple : le nœud étendu à toutes ses graphies). **Les
sorties génériques** sont ce que la base a vraiment pour un nœud : ses rôles de lien (`naissance`, `alias`…) et chaque couple (verbe, rôle)
d'un composé où il tient un rôle (`direct/patient/agent` : le film est le patient d'un `direct`, la valeur est l'agent, le réalisateur).
Le pilote sans table (`pilote-generique-1m.pt`) n'a que ces sorties. Il apprend en imitant **la politique écrite** (le programme
`intellect/interaction_trajectoires.py`) dont chaque `follow` de la table est **converti** en sorties génériques.

## Chiffres bruts

| mesure (dev de 2Wiki, 12 576 questions, monde B) | v2, avec la table | sans table (28 oct.) | **sans table + alias entrants (pas 1)** |
|---|---|---|---|
| pas `follow` non vides de la politique exprimés en sorties génériques | — | 99,27 % (204 non exprimables) | **99,66 %** (94 non exprimables) |
| démonstrations du dev converties (sur 12 508 avec la table) | 12 508 | 12 304 | **12 414** |
| plafond de l'imitation : la politique rejouée en actions pointées, exact | 8 521 (67,8 %) | 8 411 (66,9 %) | **8 478 (67,4 %)** |
| plafond : exact sur chemin / précision / refus (tous justifiés) | 98,3 % / 88,8 % / 2 983 | 97,1 % / 87,4 % / 2 947 | 97,8 % / 88,3 % / 2 972 |

(Le tableau du pilote réentraîné est ajouté au pas 2.)

## 1. Pas 1 — les alias entrants comme sorties (fait)

**Le cas.** « Who is Judith Of Poland's paternal grandfather? » : la politique suit le père de Judith, « bolesław iii wrymouth duke of
poland » (#98935), puis son père. La base n'écrit ce père que sous une autre graphie, « bolesław iii wrymouth » : `bolesław iii wrymouth
→parent/enfant/pere→ boleslaw`. La table y arrivait parce qu'elle étend en cachette chaque nœud à toutes ses graphies (`Banc.etendre` : les
nœuds reliés par `alias` dans les deux sens, et l'englobant `dans`). Sans la table, le pilote ne voit que les sorties du nœud.

Deux défauts empêchaient d'y arriver par les sorties :
1. **L'alias entrant n'était pas une sortie.** Un lien `A →alias→ B` est un lien de A ; B ne le voit pas. Exemple de la base des tests :
   « poland →alias→ polish » ; « polish » n'avait aucune sortie vers « poland ».
2. **Les valeurs d'une sortie de graphie étaient regroupées.** Suivre une sortie regroupe les graphies d'une même valeur (« Xi'an, Shaanxi
   (1) ; Xi'an (1) » → une valeur), ce qui est voulu pour un lieu ou une personne. Mais les valeurs de `alias` sont TOUTES des graphies du
   nœud : #98935 a trois alias, « bolesław iii wrymouth duke poland » (2), « bolesław iii wrymouth » (2), « bolesław iii wrymouth duke »
   (2) ; regroupés, `follow alias` ne rendait que le premier (au compte 6), et le père, écrit sous le deuxième, restait hors d'atteinte.

**Ce qui a changé** (`pilote/sorties.py`) :
- une sortie **`alias←`** : les nœuds qui pointent vers le nœud par `alias`, lus dans les 200 premières sources du nœud (`SOURCES_MAX`, la
  borne de `couverture.gratuits`), chacun avec le compte du lien ; présentée au réseau en deux noms, « alias » et « entrant » (le réseau
  lit un nom comme la moyenne de ses jetons : « alias entrant » en un seul nom serait proche de « alias ») ; le nœud atteint porte en
  second nom « alias entrant » ;
- `alias←` est une graphie (`GRAPHIES`), placée en dernier : la conversion l'essaie après `alias`, `generalise`, `precise`, `dans`, donc
  les conversions qui passaient déjà par une autre graphie ne changent pas ;
- les sorties de graphie (`alias`, `alias←`, `generalise`, `precise`, `dans`) ne sont plus regroupées : chaque graphie est une valeur.
- Le nombre de sorties présentées reste borné à 48 (`alias←` en est une, rangée par son compte comme les autres).

**Mesure** (conversion du dev, `data/jeux/pilote/generique-entrants/dev.resume.json`) : des 27 903 pas `follow` non vides de la politique,
27 330 sont exprimés en une sortie, 485 en deux (alias 151, generalise 160, precise 132, alias← 39, dans 3), 94 ne le sont pas : **99,66 %**
(avant 99,27 %). Les 94 restants, par raison : la table additionne plusieurs sorties ou graphies 39 (avant 85), sortie au-delà des 48
présentées 33 (34), valeur dans une sortie mais pas en tête 14 (14), graphie que le nœud n'a pas en sortie (deux pas de graphie) 8 (71).
Démonstrations du dev : **12 414** (avant 12 304 ; la table 12 508) : +110, dont 39 par `alias←` et le reste par les graphies non regroupées.
Plafond de l'imitation (la politique rejouée en actions pointées, phrase rendue depuis les pointeurs, même juge, monde B) : **8 478 exactes
(67,4 %)** contre 8 411 (66,9 %) avant et 8 521 (67,8 %) avec la table ; refus 2 972, tous justifiés.

Test : `test_l_alias_entrant_est_une_sortie` (« polish » a la sortie `alias←` vers « poland » ; « united states » a trois alias non
regroupés ; deux noms « alias » / « entrant »).

## Ce qui reste

- Pas 2 : la politique écrite sur les comptes des sorties génériques, régénération, réentraînement, mesures.
- Pas 3 : la relecture des dialogues avec les noms de la table.
- Pas 4 : les 100 fiches de provenance.

## Commits

- (pas 1) `alias←`, graphies non regroupées, test, rapport, PLAN-REFLEXION §16.7.
