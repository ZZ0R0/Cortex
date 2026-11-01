# PLAN-INTELLIGENCE P4, volet environnement : noter, la trace d'erreur en faits, la réparation, K versions (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé à 17 h par le coordinateur. Périmètre : `poc/reflexion/*.py`, `poc/tests/test_reflexion_*.py` ; ni `poc/pilote/` (P1),
ni `poc/connaissance/` (P2), ni `poc/code_python/`, ni `takalaya/`. Données neuves : `poc/data/jeux/reflexion-v3/` (le v2 et son gel
`43544ba` ne sont pas réécrits).

**De quoi on parle.** L'environnement de réflexion (`poc/reflexion/`, PLAN-REFLEXION §10–§11) est l'endroit où le pilote (le petit réseau
qui choisit des actions dans takalaya) travaille sur du code : une tâche est un calque de takalaya, un essai est une étape d'une version
du code, chaque résultat (un test, une vérification) est un fait écrit dans le calque de la tâche. P4 (PLAN-INTELLIGENCE §2.4, §6.3) veut
la boucle « essayer, tester, lire l'erreur, corriger ». Ce chantier donne à l'environnement ce qu'il faut pour cette boucle ; le pilote
(P1) branchera ensuite les actions et les faits nouveaux (§ « interface pour le pilote »).

## 1. Les chiffres bruts

(rempli au fil du travail ; voir les sections suivantes pour ce que chaque chiffre mesure)

## 2. L'action `noter` (PLAN-INTELLIGENCE §6.1)

## 3. La trace d'un test rouge en faits (§6.3 b, §2.5)

## 4. La famille réparation (§2.4 b)

## 5. K versions par tâche : `essais` (§2.4 a)

## 6. Les défauts corrigés

Les trois défauts viennent du rapport du pilote sur les commits (`2026-11-01-pilote-commits.md` §0.3, §1.2). La mesure avant / après est
la même que la sienne : le **solveur guidé** (`pilote/code_commits.py --solveur`, qui connaît les opérations de référence d'un commit et
les joue dans l'environnement de la réflexion, puis le même juge) sur les 100 commits de Cortex du partage (`partage-commits-20261101.json`,
50 dev, 50 test) et sur CommitPackFT dev + test. C'est la borne haute de l'environnement : ce qu'un pilote parfait obtiendrait. Le code du
pilote n'est pas modifié ; seuls `reflexion/taches.py`, `controles.py`, `environnement.py`, `solveurs.py` le sont. Avant : les fichiers
`data/mesures/pilote.commits-*.solveur.dev-test.json` du pilote (1ᵉʳ novembre après-midi) ; après : mêmes commandes, sorties dans le
scratchpad.

### 6.1 — `CLES_DE_PORTEE` sans `déplacer`

**Le défaut.** Un commit qui sort une méthode de sa classe produit l'opération `déplacer` (takalaya D108 : un calque existant rangé sous un
autre parent). La découpe d'un commit en sous-tâches range chaque opération dans la « portée » (la fonction ou la classe de premier niveau
qu'elle touche) en lisant le nœud que nomme une clé de l'opération (`taches.CLES_DE_PORTEE`) ; `déplacer` n'y était pas : `KeyError:
'déplacer'`, et le fichier était exclu du protocole. Exemple : `commit:4bcf991:poc/mesures/couverture.py`.

**Corrigé.** `CLES_DE_PORTEE["déplacer"] = "calque"` (la portée où était le calque déplacé) ; `déplacer` devient le 11ᵉ verbe d'opération
(`environnement.VERBES`, en dernier : les indices du jeu v2 ne bougent pas), permis dans une tâche de commit seulement (comme `texte`) ;
le masque donne, pour chaque fonction ou classe de la base visible, les calques visibles (fichier, classe, fonction) où la ranger.

| | Cortex dev + test | CommitPackFT dev + test |
|---|---|---|
| fichiers exclus (`KeyError: 'déplacer'`) avant → après | 7 → **0** | 10 → **0** |
| fichiers jugés avant → après | 324 → 331 | 2 410 → 2 420 |
| commits complets (tous leurs fichiers `M` jugés) avant → après | 94 / 100 → **100 / 100** | — |
| des fichiers ajoutés, arbre identique | — (voir 6.3) | 10 / 10 |

### 6.2 — Le contrôle de `appliquer_commit` qui révélait la cible

**Le défaut.** Le contrôle d'une tâche de commit compare le fichier rendu au texte d'après ; en cas d'échec il disait « le rendu diffère
du texte d'après à l'octet 2769 » : l'endroit de la cible, que le pilote lisait dans le retour de `lancer_tests`. Le pilote des commits
contournait en remplaçant le contrôle, dans son processus, par une compilation seule (`installer_controle_neutre`).

**Corrigé** (`controles.controle_commit`) : « réussi : le rendu est le texte d'après du commit » ou « échoué : le rendu n'est pas le texte
d'après du commit », rien d'autre. Mesure : sur un rendu faux, le nombre de positions différentes que le détail peut nommer passe de « la
longueur du fichier » (un octet par écart possible) à 0 ; le détail a deux valeurs possibles. Test : `test_defauts_corriges`. Le
contournement du pilote reste valable (il ne fait que compiler) ; P1 peut le retirer s'il veut le bit « identique ou non ».

### 6.3 — L'`IndexError` sur les commits longs, et la borne de 80 pas

**Le défaut, lu sur un cas** (`commit:997e606:poc/ingestion/regles/lieux.py`, 388 opérations, 69 portées). La racine d'une tâche de
commit ouvre une sous-tâche par portée ; chaque ouverture, et chaque lecture qui mène à la portée suivante, est un pas **de la racine**.
Au pas 795, la racine en était à 85 pas : la borne de 80 pas par (sous-)tâche refusait `ouvrir_sous_tâche` (« borne de pas atteinte »),
le solveur rendait la tâche en échec, puis jouait encore `lancer_tests` ; l'enregistreur lisait le coût de tests de ce `lancer_tests`
refusé (`env.couts_tests[-1]` sur une liste vide) : `IndexError`. Trois causes, trois corrections :
1. **l'enregistreur** (`solveurs.Enregistreur.faire`) ne lit le coût de tests que si le `lancer_tests` a vraiment tourné ;
2. **la racine n'a plus que la borne totale** (`Environnement.borne` : 80 pas pour une sous-tâche, 1 500 pour la racine ; la fenêtre dit
   « bornes 1500, 1500 » à la racine) — la borne de 80 sert à arrêter une sous-tâche qui tourne en rond, pas une racine qui délègue ;
3. **une sous-tâche de commit près de sa borne** (55 pas) est gardée, rendue « fait » et rouverte sur la même portée avant l'opération
   suivante (`solveurs.relancer_si_borne`, appelée par `rendre_visibles`, que le solveur guidé du pilote emploie aussi) ; et `texte_de_copie`
   rend « pas de copie » au lieu de lever `KeyError: '$1171'` quand une opération d'avant n'a pas créé ce nœud.

| solveur guidé, Cortex (100 commits, dev + test) | avant | après 1–2 (+ 6.1) | après 1–3 |
|---|---|---|---|
| fichiers jugés | 324 | 331 | 331 |
| exceptions (`IndexError`, `KeyError: '$k'`) | 79 (63 + 16) | 12 (`KeyError: '$k'`) | **0** |
| fichiers à arbre identique | 243 (75,0 %) | 280 | **281 (84,9 %)** |
| commits à arbre identique (tous les fichiers `M`) | 51 | 68 | **69** |
| pytest verts (commits avec tests ; plafond 54) | 17 / 79 lancés | 33 / 84 | **34 / 84** |
| fichiers qui touchent encore une borne | 81 | — | 51, dont 45 à la borne totale de 1 500 pas |

Ce qui reste (§9) : 45 fichiers ont plus d'opérations que 1 500 pas n'en permettent (des fonctions entières ajoutées : 600 opérations et
plus, chacune avec sa navigation). Les relever demanderait de couper la tâche (un commit = plusieurs tâches) plutôt que de relever la borne.

## 7. Interface pour le pilote (ce que P1 doit brancher)

## 8. Ce qu'il faut à takalaya

## 9. Ce qui reste

## 10. Commits
