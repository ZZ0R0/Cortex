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

Le jeu v3 (`poc/data/jeux/reflexion-v3/`, instantané `ae2d2a5` comme le v2, module de la réflexion `b25387d`, 8 ouvriers, 13 820 s) :
4 327 tâches, train 3 143 / dev 556 / test 628 trajectoires, 158 030 pas, 0 exception, 0 tâche exclue, 0 fichier et 0 fonction en commun
entre train, dev et test. Chaque chiffre ci-dessous est expliqué dans sa section.

| livrable | mesure | résultat |
|---|---|---|
| 1. `noter` | réussite du solveur sur les 368 tâches dev + test du v2 (critère du pilote) | v2 **330**, v3 avec notes **330** (mêmes tâches réussies) |
| | trajectoires du v2 rejouées avec notes : identiques une fois les pas `noter` retirés | **1 797 / 1 797** (hors commits) ; commits 129 / 129 au détail du contrôle près (§6.2) |
| | notes par tâche (moyenne, toutes familles) | **1,94** (faute 3,82 ; paramètre, remplacement, réparation 2 ; autres 1 ; commit 0) |
| 2. traces en faits | `lancer_tests` rouges tracés | 9 313 / 9 814 (les 501 autres : tests sans trace rendue — délai, collecte) |
| | ligne mutée dans les faits (cadres de la trace) | **999 / 2 400 (41,6 %)** ; 89 % quand la mutation lève une exception (argument retiré), 0,3 % pour une condition niée |
| | coût d'un `lancer_tests` rouge : pytest du greffon / écriture des faits | médiane **730 ms** / **16 ms** ; p95 5,7 s / 366 ms |
| 3. réparation | mutations détectées par les tests | **2 400 / 3 998 (60,0 %)** |
| | tâches réussies par le solveur, texte d'origine retrouvé | **2 383 / 2 400 (99,3 %)**, 2 382 |
| | temps par tâche (préparation de la base mutée + solveur) ; par candidate (tests) | médiane 21,2 s ; 3,9 s (moyenne) + trace 2,8 s |
| 4. `essais` (K = 3) | ouvrir / jeter / garder une version (5 tâches réparation réelles, 2 passes) | médiane **0,10–0,20 ms** / **0,01 ms** / **0,02–0,03 ms** |
| | tester une version : pytest neuf / gardé par empreinte | 1,3 à 15,5 s / médiane 9,4 ms |
| | déterminisme (2 passes) | 5 / 5 identiques (essai retenu, verdicts, version) |
| 5. défauts | voir §6 | exclus 17 → 0 ; exceptions 79 → 0 ; arbres identiques (Cortex) 243 → 281 ; fuite de la cible supprimée |
| masque | pas dans le masque, jeu v3 | 158 027 / 158 030 |

## 2. L'action `noter` (PLAN-INTELLIGENCE §6.1)

**De quoi on parle.** Un réseau de profondeur fixe prend une décision par pas ; pour enchaîner un raisonnement long, il lui faut un
brouillon externe : écrire un résultat intermédiaire qu'il relira aux pas suivants. Chez nous ce brouillon est le calque de la tâche.
`noter` y écrit un fait typé `note{sorte, cible, valeur}` ; le fait apparaît dans la fenêtre (section NOTES) avec son repère, il est
pointable comme un nœud du code, et `lire #note` le rend nœud en cours.

**Sur un cas réel** (jeu v3, dev, tâche `faute:poc/ingestion/entites.py:_racines:1152`, la faute à deux crans d'appel du test), le
solveur lance les tests, demande les fonctions que le test appelle, et avant d'examiner la première écrit son hypothèse :

    0 lancer_tests → échec : contrôle : échec — 1 sur 1 échouent encore (tests.test_entites_coreference::test_his_father_connu_d_avant) …
    1 appelés #445556 → ok : 4 fonctions appelées écrites comme faits à_faire ; 1 appels sans cible connue
    2 noter hypothèse #445294 fonction_fautive=prepare → ok : note #2147483674 : hypothèse
    3 ouvrir_sous_tâche examiner_fonction #445294 → ok : sous-tâche:1 ouverte (profondeur 1)

La fenêtre du pas 3 (extrait) :

    À FAIRE 4 restants sur 4
      #445294 fonction prepare « def prepare(cas): » [poc › tests › test_entites_coreference.py › prepare] fichie…
      …
    NOTES
      #2147483674 note hypothèse : fonction_fautive=prepare — #445294 fonction prepare « def prepare(cas): » [poc…
    ERREURS 1 test rouge
      #2147483663 erreur_de_test tests/test_entites_coreference.py::test_his_father_connu_d_avant : AssertionError « assert False » — poc/tests/test_entites_coreference.py l. 113 dans test_his_father_connu_d_avant
        locales : titre='James Fox-Lane', mots=[Mot(forme='Lane', base='james fox lane', categorie='PROPN', relat…

L'hypothèse est fausse ici (`prepare` est dans `tests/`, la sous-tâche est rendue en échec au pas suivant) : le solveur parcourt en
largeur et note chaque fonction qu'il examine. C'est voulu : la note dit ce que le solveur va vérifier, et le fait « sous-tâche:1 :
échec » qui suit la contredit ; un pilote qui imite apprend les deux.
**Ce que fait l'action** (`Environnement.action_noter`) : la sorte doit être une des quatre de `SORTES_DE_NOTE` (`hypothèse`, `étape`,
`valeur_retenue`, `à_vérifier`), sinon « erreur : sorte de note inconnue » ; la cible est un élément de la fenêtre ou `-` ; la valeur est
coupée à 80 caractères ; 64 notes au plus par tâche. Le fait est écrit dans la **version de la tâche**, qui n'est jamais rembobinée : une
hypothèse reste quand l'essai qu'elle a guidé est jeté (c'est ce qui la distingue d'une écriture dans le code). Le texte de la note est
rendu par takalaya (`render_rules`, gabarit du type `note` : « {sorte} : {valeur}[ — {repère}] »). Déterministe : les ids sont ceux de la
version de la tâche (`own_ids`), la même trajectoire redonne les mêmes ids.

**Les notes des solveurs** (le plan écrit avant d'agir ; toutes les valeurs sont des paires `clé=valeur` tirées du but ou des éléments
visibles) :

| famille | notes | exemple réel |
|---|---|---|
| paramètre | `valeur_retenue` sur la fonction, `étape` après `appelants` | `noter valeur_retenue #f nom=strict valeur=False` ; `noter étape #f appelants=7` |
| renommage | `valeur_retenue` sur le symbole | `noter valeur_retenue #s ancien=n nouveau=n_r` |
| remplacement | `valeur_retenue`, `étape` | `noter étape #f enveloppe=1 fichiers=3` |
| faute | une `hypothèse` par fonction examinée | `noter hypothèse #f fonction_fautive=decale` |
| nom mort | `valeur_retenue` de la décision | `noter valeur_retenue #s décision=mort` |
| ordre | `valeur_retenue` des deux paramètres | `noter valeur_retenue #f premier=source rang=1 second=cible rang=2` |
| réparation | `hypothèse` sur la fonction, `valeur_retenue` sur le site | `noter valeur_retenue #site opérateur=<` |
| commit | aucune (hors de l'imitation) | |

**Mesures.** Le v3 rejoue les 1 927 tâches du v2 avec notes. **Réussite du solveur sur les 368 tâches dev + test (sans erreur injectée,
sans commit ; critère du pilote `code_boucle.critere` : vérifications de la racine et issue juste) : 330 au v2, 330 au v3**, par famille
110 / 87 / 33 / 45 sur 83 / 40 / 15, mêmes tâches. **Les 1 797 trajectoires hors commits sont identiques à celles du v2** (actions,
retours, verdict, issue) une fois les pas `noter` retirés : écrire une note ne change rien à ce que le solveur fait du code. Les 129
commits sont identiques au détail du contrôle près (le contrôle neutre, §6.2) ; le 130ᵉ est le commit `renommer_calque` du v2.1.

| famille | tâches | notes par tâche (moyenne, max) |
|---|---|---|
| paramètre | 735 | 2, 2 |
| renommage | 403 | 1, 1 |
| remplacement | 199 | 2, 2 |
| faute | 300 | 3,82, 8 (une par fonction examinée) |
| nom mort | 118 | 1, 1 |
| ordre | 42 | 1, 1 |
| réparation | 2 400 | 2, 2 |
| commit | 130 | 0 |
| toutes | 4 327 | **1,94** ; 8 378 notes : 3 897 `valeur_retenue`, 3 547 `hypothèse`, 934 `étape` |

Coût d'un pas `noter` (fenêtre, masque, action, écriture du fait) : médiane 1,05 ms, p95 2,1 ms. La fenêtre grandit de la section NOTES
(4 lignes au plus) : jetons par pas, médiane 1 038 → 1 149, p95 1 565 → 1 801, maximum 1 886 → 2 538 (avec la section ERREURS).

## 3. La trace d'un test rouge en faits (§6.3 b, §2.5)

**De quoi on parle.** Avant ce chantier, `lancer_tests` écrivait un fait de verdict par vérification (« pytest : échec — 1 tests cassés
(tests.test_calc::test_somme #2550) ») et un fait `résultat_de_test` par test : le pilote savait QUEL test était rouge, pas POURQUOI.
Maintenant, pour chaque test rouge (3 au plus par `lancer_tests`), takalaya reçoit :
- un fait `erreur_de_test` : le test, l'exception, la première ligne du message, l'obtenu et l'attendu quand l'échec est une comparaison
  (`assert x == y` : `x` obtenu, `y` attendu), le point d'échec (fichier, ligne, fonction : le cadre le plus profond de la trace qui est
  dans le projet), et deux nœuds de la base : `cible` (la fonction qui contient la ligne) et `site` (l'instruction de la ligne) ;
- un fait `cadre_d_erreur` par cadre de la trace dans le projet (8 au plus), du test vers le point d'échec, chacun avec sa fonction ;
- un fait `valeur_locale` par variable locale du point d'échec (20 au plus, 200 caractères par valeur : `frame.f_locals`).

**Comment.** Quand le lanceur voit des tests cassés, il relance ces tests seuls (pytest, 3 identifiants au plus) avec un greffon
(`reflexion/greffons/trace_reflexion_pytest.py`, chargé par `-p`, `PYTHONHASHSEED=0`) qui écrit une ligne JSON par test rouge :
`traceback.walk_tb` pour les cadres, `f_locals` du dernier cadre dans le projet, `pytest_assertrepr_compare` pour les deux côtés d'une
comparaison. Les valeurs sont rendues sans ce qui change d'un lancement à l'autre (les adresses « at 0x… », l'ordre d'un ensemble). Le
résultat est gardé dans le cache de pytest sous une clé à part (la version du greffon y entre) : le même texte rend la même trace.

**Sur un cas fabriqué** (test `test_faits_d_erreur_sur_un_test_rouge`) : `borne(n, plafond)` réécrite `return n // (plafond - 5)` ;
`borne(3, 5)` lève ZeroDivisionError ; les faits écrits :

    #… erreur_de_test tests/test_calc.py::test_borne : ZeroDivisionError « integer division or modulo by zero » — poc/pkg/calc.py l. 6 dans borne
        locales : n=3, plafond=5
    cadres : 1. poc/tests/test_calc.py l. 5 dans test_borne ; 2. poc/pkg/calc.py l. 6 dans borne

et pour une assertion fausse (`total = total - v`) : comparateur `==`, obtenu `-2`, attendu `6`.

**Sur une tâche du jeu où l'erreur est une exception** (v3, dev, `réparation:poc/code_python/modification.py:meme_programme.substituer:140`,
l'argument `nom` retiré de `isinstance(nom, tuple)`), la fenêtre après le premier `lancer_tests`, puis la vue de l'erreur après
`lire #2147483656` :

    ERREURS 2 tests rouges
      #2147483656 erreur_de_test tests/test_code_python_modification.py::test_compréhension_en_ligne_qui_masque_le_meme_nom : TypeError « isinstance expected 2 arguments, got 1 » — poc/code_python/modification.py l. 140 dan…
        locales : nom='a', ancien='x', dans_la_portee=True, nouveau='renomme_x', substituer=<function meme_progra…
    NŒUD
    #2147483656 erreur_de_test tests/test_code_python_modification.py::test_compréhension_en_ligne_qui_masque_le_…
      attributs : test=tests/test_code_python_modification.py::test_compréhension_en_ligne_qui_masque_le_meme_nom…
      rangs : cadre#1–#5, locale#1–#5
      cible: #41183 fonction substituer « def substituer(nom): »
      site: #41211 si « if isinstance(tuple): »
      cadre#1: #2147483657 cadre_d_erreur test_compréhension_en_ligne_qui_masque_le_meme_nom « 1. poc/tests/test_…
      cadre#2: #2147483658 cadre_d_erreur meme_programme « 2. poc/code_python/modification.py l. 160 dans meme_pr…
      …
      cadre#5: #2147483661 cadre_d_erreur meme_programme.<locals>.substituer « 5. poc/code_python/modification.py…
      locale#1: #2147483662 valeur_locale nom « nom = 'a' »

Le `site` est l'instruction fautive (`if isinstance(tuple):`), un nœud de la base, pointable. **Sur une tâche faute** (§2, la faute du
`_racines`) le seul cadre dans le projet est le test (`assert False`, ligne 113) : l'erreur dit quel test et quelles valeurs locales
(`titre='James Fox-Lane'`, `mots=[…]`), pas où est la faute.

**Mesures** (jeu v3) : 19 387 `lancer_tests`, dont 9 814 rouges ; 9 313 tracés (pour les 501 autres, pytest relancé sur les seuls tests
cassés n'a pas rendu d'échec ; les causes n'ont pas été lues une à une — un test qui dépend des autres du fichier en est une possible). **La ligne fautive est dans les faits** (un
cadre de la trace a le fichier et la ligne de la mutation) pour **999 des 2 400 tâches réparation (41,6 %)** ; par sorte :

| mutation | tâches | ligne mutée dans les cadres | fonction mutée dans les cadres |
|---|---|---|---|
| argument supprimé | 905 | 805 (89 %) | 765 |
| constante ± 1 | 284 | 91 (32 %) | 97 |
| `and` ↔ `or` | 260 | 48 (18 %) | 67 |
| renvoi d'une autre variable | 203 | 43 (21 %) | 44 |
| comparaison | 357 | 11 (3 %) | 46 |
| condition niée | 391 | 1 (0,3 %) | 102 |
| toutes | 2 400 | **999 (41,6 %)** | 1 121 (46,7 %) |

Lecture : quand la mutation lève une exception (un argument manque : `TypeError`), la trace passe par la ligne ; quand elle rend une valeur
fausse (une comparaison, une condition), le test échoue sur son `assert` et la trace ne contient que le test. (« fonction mutée dans les
cadres » compte un peu moins qu'il ne faudrait : une fonction emboîtée s'appelle `f.<locals>.g` dans la trace et `f.g` dans la tâche.)
**Coût** (les `lancer_tests` rouges tracés) : le pytest du greffon, médiane 730 ms, p95 5,7 s (gardé par empreinte : 0 la seconde fois) ;
l'écriture des faits (dont la fonction et l'instruction de chaque cadre, relues dans le texte rendu), médiane 16 ms, p95 366 ms.

## 4. La famille réparation (§2.4 b)

**De quoi on parle.** Une démonstration de réparation montre au pilote la boucle « un test rouge → lire l'erreur → noter une hypothèse →
corriger → le test repasse ». Pour en fabriquer beaucoup, on casse du code qui marche : une fonction de `poc/` qu'un test rapide atteint
(le graphe d'appels, trois crans), une **mutation** d'une liste fermée, gardée si au moins un test qui passait devient rouge. Le solveur
connaît la mutation inverse.

**Les six mutations**, chacune prouvée (le texte muté se relit par `ast` en l'arbre d'origine avec ce seul changement) :
`comparaison` (`<` ↔ `<=`, `>` ↔ `>=`, `==` ↔ `!=`), `booléen` (`and` ↔ `or`), `argument_supprimé` (un argument positionnel qui est un nom
retiré d'un appel), `constante` (un entier ± 1), `renvoi` (`return x` → `return y`, `y` une autre variable locale ou un paramètre),
`condition_niée` (`if c:` ↔ `if not c:`, aussi `while`). Les corrections du solveur, en opérations de takalaya :
`copier $1 #site opérateurs#1="<"` + `remplacer` ; `copier … opérateur=and` ; `créer $1 nom … nom=depart contexte=lecture` +
`copier $2 #appel +argument#1:$1` ; `copier $1 #lit texte="3"` ; `renommer $1 #nom total` ; la condition recopiée remplace la négation, ou
une `opération_unaire` neuve (`opérateur=not`) de sa copie remplace la condition.

**Le but** (`réparer`) : « après une modification de #f fonction compte « def compte(valeurs): » […], le test « tests/test_calc.py::
test_compte » échoue : lire l'erreur et corriger la fonction ». La fonction est nommée parce que, dans l'usage réel, l'agent sait ce qu'il
vient de modifier ; l'endroit dans la fonction et la valeur à remettre se lisent dans les faits d'erreur et dans le code.

**La trajectoire du solveur**, sur le cas réel du §3 (la mutation : `isinstance(nom, tuple)` → `isinstance(tuple)`, ligne 140) :

    0 lancer_tests → échec : contrôle : échec — 2 sur 2 échouent encore (…)
    1 lire #2147483656 → ok : erreur_de_test tests/test_code_python_modification.py::test_compréhension_en_ligne_qui_masque_le_meme_nom
    2 noter hypothèse #41183 fonction_fautive=substituer → ok : note #2147483680 : hypothèse
    3 lire #41211 condition → ok : appel
    4 noter valeur_retenue #41192 argument#1=nom → ok : note #2147483683 : valeur_retenue
    5 <op> créer $1 nom dans=#41183 nom=nom contexte=lecture </op> → ok : $1 = #2164260865
    6 <op> copier $2 #41192 +argument#1:$1 </op> → ok : $2 = #2164260867
    7 <op> remplacer #41192 $2 </op> → ok
    8 lancer_tests → ok : contrôle : ok — les 2 tests qui échouaient passent ; aucun autre cassé ; compilation : ok — 1 fichiers ; pytest : ok — réussi 3
    9 essayer → ok : essai gardé (3 écritures) : étape 1
    10 rendre fait → ok : tâche rendue : fait

Le pas 3 descend au site depuis le nœud que l'erreur désigne (`site: #41211`) ; la navigation générale (`aller_a`) part de la fonction
du but et descend partie par partie.

**La fabrique** (`taches.candidats_reparation`, `jeu.taches_de_reparation`) : les 946 fonctions hors de `tests/` qu'un fichier de test rapide
atteint en 3 crans d'appel, au plus 6 mutations chacune (une sorte après l'autre, tirées par sha256), soumises aux tests dans 8 ouvriers ;
gardées dès qu'un test qui passait casse ; arrêt à 2 400 gardées (3 998 candidates soumises, 2 974 s). Partage par fichier (le fichier de
la fonction, sha256 du chemin) : train 1 726, dev 316, test 358 ; 0 fichier en commun.

| mutation | candidates | détectées (un test rouge) | réussies par le solveur | texte d'origine |
|---|---|---|---|---|
| argument supprimé | 1 172 | 905 (77,2 %) | 891 | 891 |
| condition niée | 531 | 391 (73,6 %) | 390 | 390 |
| comparaison | 797 | 357 (44,8 %) | 355 | 355 |
| constante ± 1 | 701 | 284 (40,5 %) | 284 | 284 |
| `and` ↔ `or` | 553 | 260 (47,0 %) | 260 | 259 |
| renvoi d'une autre variable | 244 | 203 (83,2 %) | 203 | 203 |
| toutes | 3 998 | **2 400 (60,0 %)** | **2 383 (99,3 %)** | 2 382 |

Les 40 % non détectées n'ont pas été lues une à une : ce sont des mutations qu'aucun test rapide qui atteint la fonction ne voit (le
test exécute la ligne sans que le changement modifie son résultat, ou ne l'exécute pas). Les 17 échecs du solveur : 14 arguments supprimés (le nom recréé
ne redonne pas le même appel : un nom de module ou d'une portée englobante, une fois un calque hors du masque), 2 comparaisons, 1
condition. Pas : 29 522, dont 29 521 dans le masque ; 12,3 pas par tâche. Temps : préparation de la base mutée (`monde_modifie`, l'analyse
de `poc/`) + solveur, médiane 21,2 s, p95 31,1 s ; à la fabrique, 3,9 s par candidate (pytest de la ligne de base et du texte muté) et
2,8 s par trace.

## 5. K versions par tâche : `essais` (§2.4 a)

**De quoi on parle.** Au lieu d'une trajectoire gloutonne, le pilote en joue K (tirées à d'autres graines, à une autre température) ;
chacune dans sa propre version du code ; on lance les tests sur chacune, on garde la première qui passe, on jette les autres. Dans
takalaya, jeter une version ne recopie rien : c'est l'avantage sur un système texte qui doit recopier le dépôt.

**Ce que fait `essais(env, joueurs)`** (`environnement.py`) : pour chaque joueur, `branche(env, i)` ouvre une version du code sur le calque
du projet (`open_version(…, own_ids=True)`) et un sous-calque `essai:i` du calque de la tâche (le but y est réécrit, les notes de la tâche
y sont visibles) ; le joueur joue ; `controles.verifier` lance contrôle, compilation et pytest sur le texte que CETTE version rend ; les
vérifications et un fait `résultat` (« essai:i : fait | échec ») sont écrits dans le calque de la tâche ; la première version qui passe
devient celle de la tâche, les autres sont jetées (`drop_version`). Déterministe : versions ouvertes et jetées dans l'ordre des joueurs.

**Sur un cas** (`test_essais_k3_la_juste_en_deuxieme`, mutation `n < plafond` → `n <= plafond` dans `borne`) : joueur 0 écrit `>`
(faux), joueur 1 écrit `<` (juste), joueur 2 faux ; résultat `{"retenu": 1}`, faits « essai:0 : échec », « essai:1 : fait », le joueur 2
n'est pas joué ; le texte rendu par la version gardée est l'original ; `lancer_tests` puis `rendre fait` à la racine ; deux passes :
mêmes ids de version, mêmes verdicts.

**Le coût d'une version, sur des tâches réelles** (5 tâches réparation de `poc/`, instantané `ae2d2a5`, `essais` avec les joueurs faux,
juste, faux ; deux passes ; un processus) : en millisecondes, par essai —

| | passe 1 (pytest neuf) | passe 2 (pytest gardé par empreinte) |
|---|---|---|
| ouvrir (version + sous-calque + but) | médiane 0,20, max 0,24 | 0,10, max 0,16 |
| jouer (navigation + 2 ou 3 opérations) | 10,4, max 35,8 | 8,0, max 9,8 |
| tester (contrôle, compilation, pytest, faits) | 635, max 15 527 | 9,4, max 42,6 |
| jeter (`drop_version`) | 0,01 | 0,01 |
| garder (la version devient celle de la tâche) | 0,03 | 0,02 |

Les 5 tâches : essai retenu 1, verdicts « échec, fait », le troisième joueur pas joué, texte rendu = l'original, deux passes identiques
(même numéro de version). **Une version coûte 0,1 à 0,2 ms à ouvrir et 0,01 ms à jeter ; tout le coût est dans les tests** (pytest neuf :
1,3 à 15,5 s ; gardé : 10 ms). K = 8 essais coûtent donc 8 pytest, pas 8 copies du dépôt.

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

Tout est dans l'environnement vivant (`poc/reflexion/`, module takalaya `b25387d` inchangé). Le gel `43544ba` n'a rien de cela : un pilote
qui veut ces actions joue sur l'environnement vivant (ou sur un gel au commit de ce chantier).

**Les sortes d'action.** `environnement.SORTES` gagne `noter` (13ᵉ, en dernier) ; `VERBES` gagne `déplacer` (11ᵉ, en dernier).
`lecture.SORTES_DU_PILOTE` est GELÉE à ses 21 sortes du v2 (le vocabulaire du pilote ne bouge pas) ; `lecture.SORTES_DU_PILOTE_V3` =
les 21 + `noter` + `op:déplacer` ; `masque_des_sortes(permis, liste)` prend la liste voulue (V3 par défaut ; ses 21 premières entrées sont
celles du v2). `code_etat.SORTES_CONNUES` les filtre aujourd'hui : rien ne casse tant qu'elles n'y sont pas ajoutées.

**`noter <sorte> <cible> <valeur>`**
- sorte : une de `SORTES_DE_NOTE` = (`hypothèse`, `étape`, `valeur_retenue`, `à_vérifier`) ;
- cible : un élément de la fenêtre (`#id` ou `$k`), ou `-` ;
- valeur : 80 caractères au plus ; les solveurs n'écrivent que des paires `clé=valeur` séparées par des blancs, avec des clés d'une petite
  liste (`nom`, `valeur`, `ancien`, `nouveau`, `appelants`, `enveloppe`, `fichiers`, `fonction_fautive`, `décision`, `premier`, `second`,
  `rang`, `opérateur`, `texte`, `argument#k`, `négation`) et des valeurs qui sont des valeurs du but, des noms d'éléments visibles ou des
  nombres : exprimables par le constructeur sans texte libre (la clé : un symbole ; la valeur : un pointage ou une valeur connue) ;
- masque : `permis["noter"] = {"sortes": [4 sortes], "cibles": [indices des éléments typés]}` ; absent au-delà de 64 notes par tâche ;
- retour : « ok : note #<id> : <sorte> » ; effet : un fait `note{sorte, valeur, cible, repère}` dans le calque du cadre courant, dans la
  version de la tâche (jamais rembobinée).

**Les faits visibles** (ce que la fenêtre montre comme des nœuds, `environnement.TYPES_VISIBLES`) : un élément de type `note`,
`erreur_de_test`, `cadre_d_erreur` ou `valeur_locale` est un fait du calque de la tâche ; son repère est son id dans la version de la tâche
(≥ 2³¹, plage distincte de celle de la version du code). Permis pour lui : `lire` (sa vue : ses valeurs en « attributs », ses parties :
`cible`, `site`, `cadre#k`, `locale#k`), `lire #fait rôle`, et comme cible de `noter`. Aucune opération ne le vise (le masque l'exclut de
`remplacer`, `copier`, `ouvrir_sous_tâche`…). Ses attributs : `ATTRIBUTS_VISIBLES[type]`.

**Les sections neuves de la fenêtre** (présentes seulement si non vides : une fenêtre sans note ni erreur est celle du v2) :
- `NOTES` : les 4 dernières notes des cadres de la pile, une ligne « #id note <rendu> » ;
- `ERREURS n tests rouges` : les 2 premiers faits `erreur_de_test` du dernier `lancer_tests` du cadre, une ligne « #id erreur_de_test
  <rendu> », puis « locales : nom=valeur, … ».

**Les traits que l'état du pilote peut lire** sans passer par le texte : `env.notes` (ids), `env.notes_visibles()`,
`env.erreurs_du_cadre[cadre.calque]` (ids), `env.visibles[id] = (type, calque)`, `env.sous_faits(erreur, "valeur_locale" |
"cadre_d_erreur")`, `env.journal.valeur(fait, rôle)` et `env.journal.partie(fait, "cible" | "site")`.

**Le but `réparer`** (famille `réparation`) : « après une modification de {repère}, le test « {nom} » échoue : lire l'erreur et corriger la
fonction » ; cible : la fonction mutée ; contrôle : celui de la faute (les tests cassés repassent, aucun autre ne casse) ; pas de
sous-but. Le juge du pilote (`code_boucle.critere`) : vérifications de la racine ET `issue["texte d'origine"]`.

**`essais(env, joueurs, arreter_au_premier=True)`** (`environnement.py`) : K joueurs, chacun une fonction `joueur(essai)` qui joue dans
l'environnement qu'on lui donne (le pilote échantillonné à une autre graine ou température, par exemple) ; rend {"retenu", "essais"}.
Après l'appel, `env` porte la version de l'essai retenu : `lancer_tests` puis `rendre fait`. Exemple de joueur :
`solveurs.joueur_de_correction(tache, juste)`.

**Les bornes** : `env.borne(cadre)` (80 pour une sous-tâche, 1 500 pour la racine) remplace `env.pas_max_par_tache` partout où il faut la
borne du cadre ; le trait « près de la borne » de `code_etat` (ligne 483) devrait lire `env.borne(cadre)`.

**Le jeu** : `data/jeux/reflexion-v3/` a le format du v2 (une ligne = une trajectoire) ; en plus : les pas `noter`, les éléments de type
`note` / `erreur_de_test` / …, `permis["noter"]`, `permis["déplacer"]` dans les tâches de commit, et pour la réparation `mutation`
(sorte, ligne, début, type, ancien, nouveau, rang, nom), `trace` (les erreurs du greffon à la fabrique), `ligne fautive dans la trace`.

## 8. Ce qu'il faut à takalaya

Rien ne bloque ; consigné (`takalaya/` n'est pas touché) :
1. **Une version posée sur plusieurs calques, ou une version qui en suit une autre** : `essais` ouvre K versions sur le calque du code,
   chacune vide ; un essai ne peut pas partir de ce que la tâche a déjà écrit (D69 : deux versions sont deux piles qui ne se voient pas).
   Pour essayer K corrections après un début commun, il faudrait « ouvrir une version sur la tête d'une autre » (une copie à écriture
   différée de sa pile) — l'équivalent du `fork` d'un processus.
2. **Rendre les ids d'une version jetée** : déjà noté au §10.10 (6) ; `essais` n'en dépend pas (les versions s'ouvrent et se jettent dans
   l'ordre des joueurs, deux passes donnent les mêmes ids), mais un pilote qui ouvrirait des versions dans un ordre variable en dépendrait.
3. **Un fait qui vise un fait d'une autre version** : la note vise un nœud du code par sa partie `cible` ; une note qui vise un nœud neuf
   d'un essai (id de la version du code) est écrite dans la version de la tâche et lue tant que la version du code vit ; après `rembobiner`,
   la cible n'existe plus et rien ne le dit. Une règle « la partie d'un fait suit la vie de sa cible » serait plus sûre.

**Le module takalaya D137–D149** (installé dans le `.venv` le 1ᵉʳ novembre à 23 h 10 ; la réflexion charge toujours `takalaya-b25387d`
par son chemin, rien n'a été rebranché) — ce que l'environnement brancherait :
- `render_node(node, version)` à la place de `convention.court` et de la tranche du texte source (la fenêtre : 55 % du coût d'un pas) ;
- `version_operations(v)` pour exporter l'essai retenu par `essais` (au lieu de garder la version vivante dans `env`) ;
- `version_visible_names(v, from, excluded)` pour `chercher` à travers la version (un nom créé par l'essai devient visible) ;
- `nodes_at` (ou équivalent ligne → nœuds) à la place de la table ligne → nœud de `controles.noeuds_du_point` (p95 366 ms à la
  construire sur un grand fichier) ;
- `Archive.open_version(calque)` (208 ns, 0 octet résident) : ouvrir les K essais sur une base en mmap, sans charger `poc/` (490 099 ids)
  dans chaque ouvrier — aujourd'hui `monde_modifie` réanalyse `poc/` pour chaque tâche à faute ou à mutation (15 à 20 s par tâche, la
  moitié du temps de génération du v3).

## 9. Ce qui reste

1. **Le pilote** (P1) : brancher `noter`, les faits d'erreur, la réparation et `essais` (§7) ; entraîner sur le v3 ; mesurer la justesse des
   notes du pilote (PLAN-INTELLIGENCE §6.1) et le gain sur les familles longues (faute, ordre).
2. **Localiser une valeur fausse** : quand le test échoue par une assertion (pas d'exception), la trace ne passe pas par la fonction
   fautive ; la ligne mutée n'est dans les faits que pour une exception (§4). Ce qui la mettrait dans les faits : les valeurs rendues par
   les fonctions du projet que le test appelle (« somme_suite(10, 3, 2) → 24 », par `sys.setprofile` dans le greffon), ou les lignes
   exécutées par le test rouge comparées à celles d'un test vert (localisation par spectre).
3. **Les commits longs** : 45 fichiers de Cortex dépassent la borne totale de 1 500 pas ; couper un commit en plusieurs tâches.
4. **Le renforcement sur « tests verts »** (P4, suite) : avec `essais`, K trajectoires tirées du pilote par tâche, la récompense = la
   réussite de l'essai ; sur les familles où l'imitation est loin du solveur (faute 43 / 82) et sur la réparation.

## 10. Commits

Dépôt Cortex : `fc4168d` (pas 1 : `noter`, traces en faits, réparation, `essais`, `déplacer`, contrôle neutre, `IndexError`, borne de la
racine ; `test_reflexion_p4.py`) · `fa4d1c2` (pas 2 : preuves à la demande, `relancer_si_borne`, `texte_de_copie`) · `fd35142` (rapport,
défauts) · `50575c5` (`SORTES_DU_PILOTE` gelée, V3) · `427855b` (clé du cache de pytest d'une copie de test) · le commit de ce rapport final,
de PLAN-INTELLIGENCE §4 P4 et PLAN-REFLEXION §20.

Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k reflexion` → 27 verts (dont `test_reflexion_p4.py`, 5 : note écrite puis
lue, faits d'erreur sur un test rouge fabriqué, une mutation détectée puis réparée, `essais` K = 3 avec la juste en 2ᵉ, défauts
corrigés). `test_pilote_code_correctifs.py::test_sur_le_gel_correctifs` était rouge à 20 h 20 pendant que P1 modifiait `pilote/code_etat.py`
(le trou du masque qu'il corrige) : sans lien avec ce chantier.

Données : `poc/data/jeux/reflexion-v3/` (`train|dev|test.jsonl.gz`, `resume.json`, `grammaire.json` ; 59 Mo), non versionnées comme les
autres jeux. Le v2 et le gel `43544ba` ne sont pas touchés.
