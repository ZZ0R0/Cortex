# Tuteurs G4 — code, exécution et tests (2 novembre 2026, soir)

Agent G4 de `docs/PLAN-TUTEUR.md` §7 : cas du code 15, 16, 19, 22, 35, 39. Code : `poc/tuteurs/g4_code_execution.py` ; tests :
`poc/tests/test_tuteurs_g4_code_execution.py` (8 tests) ; mesures : `poc/data/mesures/tuteurs/code-{15,16,19,22,35,39}.json` ; corpus
extrait : `poc/data/tuteurs/g4_code_execution/corpus.jsonl.gz`. Commit cc86b2f (poussé sur `main`).

## Ce que mesurent les chiffres

Un **tuteur** rend, à un pas du travail, une liste fermée d'options avec un score ; le réseau choisirait dans cette liste. On le juge
sans réseau sur des exemples tenus à part, dont on connaît la bonne option (l'**attendu**) :
- **couverture à k** (@1, @5, @20) : part des exemples où l'attendu est dans les k premières options. Exemple : @1 = 86,6 % veut dire que
  sur 284 réparations, 246 ont la bonne valeur en tête de liste ;
- **taille de la liste** : nombre d'options offertes (médiane) ;
- **témoin naïf** : la liste qu'on aurait sans le tuteur — tout ce que le vocabulaire du fichier ou du corpus permet, rangé par fréquence.
  Le gain du tuteur = sa couverture à k face à celle du témoin, pour une liste plus courte.

## Les chiffres bruts

| Cas | Tuteur | Exemples | @1 | @5 | @20 | Présent | Taille médiane | Témoin naïf @1 / @5 / @20 (taille) |
|---|---|---|---|---|---|---|---|---|
| 15 | valeur tirée de l'exécution (constante) | 284 | 86,6 % | 100 % | 100 % | 100 % | 4 | 42,6 / 94,4 / 97,2 % (10) |
| 15 | — exécution seule, sans voisins | 284 | 20,8 % | 30,6 % | 31,0 % | 31,0 % | 1 (vide 35,6 %) | — |
| 15 | — vrais commits d'un entier (CommitPackFT, sans trace) | 364 | 22,0 % | 37,6 % | 37,6 % | 37,6 % | 4 | 2,5 / 13,2 / 14,0 % (2) |
| 16 | test à écrire : noyau (appel → vérification) | 3 033 | 19,7 % | 50,8 % | 79,2 % | 88,1 % | 52 (sœurs seules : 10) | 6,6 / 32,3 / 69,7 % (716) |
| 16 | — signature du test (fixtures) | 3 033 | 74,0 % | 85,3 % | 87,8 % | 88,3 % | 51 (sœurs seules : 2) | 54,3 / 76,3 / 79,2 % (3 404) |
| 19 | forme d'une branche sœur | 292 | 32,9 % | 38,7 % | 46,6 % | 49,7 % | 52 (sœurs seules : 2) | 6,2 / 11,6 / 26,0 % (2 920) |
| 22 | constante manquante (autres fichiers du projet) | 1 534 | 28,3 % | 38,7 % | 42,7 % | 44,3 % | 3 (vide 30,5 %) | 7,9 / 22,0 / 33,4 % (464) |
| 22 | — autres fonctions, même fichier compris | 1 534 | 38,1 % | 50,0 % | 54,4 % | 56,2 % | 3 (vide 22,8 %) | — |
| 35 | style de docstring | 22 067 | 85,9 % | 100 % | 100 % | 100 % | 6 | 60,6 / 99,8 / 100 % (6) |
| 35 | paramètres documentés (liste ordonnée) | 6 086 | 86,9 % | 89,2 % | 89,2 % | 89,2 % | 1 (moyenne 1,4) | « = déclarés » 86,9 % (1) |
| 39 | clés symétriques (hors code généré) | 646 | 65,8 % | 81,1 % | 83,9 % | 83,9 % | 2 | 37,6 / 75,9 / 92,4 % (10) |

Lancements de pytest : **aucun** (le cas 15 relit les traces déjà enregistrées par le greffon de P4 dans `reflexion-v3`) ; seuls les
tests unitaires de ce chantier ont été lancés (`-k tuteurs`, 5 fois, 5 à 10 s chacun).

## Le corpus et le partage (cas 16 à 39)

Le corpus : 16 130 fichiers Python lus par `ast` — les 104 paquets tiers de `poc/data/corpus/paquets/` (2 448 fichiers de test),
la bibliothèque standard de `/usr/lib/python3.13` (sa suite de tests n'est pas installée sur la machine : aucun test stdlib) et `poc/`
(Cortex). Extraction en 2 processus, 153 s.

Le partage est **par fichier** : sha256(« projet/chemin ») modulo 100 < 80 → côté « compte », sinon côté « mesure ». Les exemples ne
viennent que des fichiers côté « mesure » ; les comptes globaux (repli du tuteur, témoin naïf) ne viennent que du côté « compte ». Les
lectures « dans le même fichier » ou « dans le même projet » excluent toujours l'élément mesuré lui-même (la fonction tenue à part, le
fichier pour le cas 22). Les cas 15 et 39 ne comptent rien (ils lisent la trace ou la fonction symétrique) : tous leurs exemples servent.

## Cas 15 — la valeur tirée de l'exécution

**De quoi on parle.** Un test est rouge parce qu'un entier écrit dans le code est faux. Le greffon pytest de P4 a écrit la trace du
test rouge : l'exception, le message, pour une assertion les deux côtés (`gauche` = la valeur obtenue, `droite` = l'attendue) et les
valeurs locales du point d'échec. Le tuteur propose la valeur à écrire à la place du littéral fautif. Ses sources, dans l'ordre :
(1) l'attendu d'un `==` (score 1,0) ; (2) le littéral déplacé de l'écart attendu − obtenu (0,9, et dans l'autre sens 0,8) — un test qui
attend 36 et obtient 24 avec un littéral 2 propose 2 + 12 = 14 ; (3) le nombre de décimales d'un attendu flottant (0,85) — `0.6667` →
4, pour `round(x, n)` ; puis les voisins du littéral (±1 à 0,2, ±2 à 0,1, départagés par leur fréquence parmi les entiers du fichier) ;
enfin les preuves faibles (obtenu, entiers écrits dans les conteneurs, longueur d'un conteneur, valeurs locales, nombres du message,
score × 0,3). **La valeur actuelle n'est jamais dans la liste** : elle vient d'échouer. C'est le défaut mesuré en P5 / F3 (constante
0 / 67 au `g2m` : le pilote réécrit la valeur actuelle).

**Cas concret.** Tâche `réparation:poc/mesures/faits_dits.py:score_ingestion.scores:139:constante:9020` : dans `round(…, 4)`, le 4 est
devenu 3 ; la trace dit `assert (9 == 9 and 0.667 == 0.6667)`, comparaison gauche `0.667`, droite `0.6667`. Liste rendue : `4` (0,86,
exécution : décimales de l'attendu + voisin, deux sources d'accord), `2` (0,2, voisin), `1` (0,135, voisin −2, fréquent dans le
fichier), `9` (0,1, entier écrit dans le message), `5` (0,1). Attendu `4`, rang 1. Sans les voisins : `4` (0,85), `9` (0,31).

**Mesure.** 284 réparations `constante` (train 217, dev 30, test 37) : @1 86,6 %, @5 100 %, liste médiane 4 ; dev + test @1 91,0 %.
Témoin naïf (les entiers du fichier muté par fréquence, valeur actuelle comprise) : @1 42,6 %, @5 94,4 %, liste médiane 10.
- L'exécution seule (sans voisins) contient l'attendu pour 31,0 % des tâches (44,2 % quand la trace porte une comparaison) ; liste vide
  35,6 % (traces sans entier : `KeyError`, `IndexError`).
- **Les voisins seuls, sans la trace, font mieux en tête : @1 92,3 %** (dev + test 91,0 %, comme le tuteur). Quand une preuve forte de
  l'exécution est en tête, elle est juste 16 fois sur 33.
- **Biais du jeu** : le générateur de mutations (`reflexion/taches.py`) tire l'ancien entier ± 1, donc les voisins couvrent 100 % par
  construction. Contrôle hors du générateur : les 364 vrais commits de CommitPackFT qui ne changent qu'un entier (arbre identique
  sinon). L'écart |nouveau − ancien| y vaut 1 pour 123 commits, 2 pour 14, 3 à 10 pour 59, 11 ou plus pour 168 (numéros de version,
  ports, délais). Les voisins ±1 / ±2 n'y couvrent que 37,6 % (@1 22,0 %).

**Lecture.** Sur le jeu de P4, le tuteur règle le défaut « valeur actuelle réécrite » (la valeur actuelle n'est jamais proposée) et
met la bonne valeur dans 4 options. Mais ce que l'exécution apporte en propre n'est pas démontré ici : sur des mutations ±1, la règle
« voisin le plus fréquent dans le fichier » suffit. Sur de vrais changements d'entier, 62 % des valeurs ne sont pas des voisins : c'est
là que l'attendu, l'écart reporté et les décimales servent — et il manque un jeu pour le mesurer (voir « non fait »). L'ordre retenu
(preuve forte devant les voisins) est celui qui ne dépend pas du générateur.

## Cas 16 — le test à écrire pour une fonction

**De quoi on parle.** Une fonction neuve doit recevoir un test. Le tuteur propose la forme de ce test, prise sur les tests des
**fonctions sœurs** = les autres fonctions testées dans le même fichier de test. La **fonction testée** d'un test = la fonction du
projet (définie dans un fichier non-test, ni native ni `assert*`) qu'il appelle le plus. La forme d'un test se lit à quatre niveaux :
- **noyau** (mesure principale) : la première instruction qui appelle la fonction testée, puis la première vérification qui suit.
  `r = tirer(...)` puis `assert r` → `aff[f] → assert_vrai` ; `self.assertEqual(f(x), 3)` → `assertEqual[f]` ;
- **réduite** et **complète** : la suite de toutes les instructions (`aff ; aff[f] ; assert== ; assert>`), consécutives égales fusionnées
  ou non ;
- **signature** : les paramètres du test (fixtures pytest ou `self`), par exemple `(tmp_path)`.
Score d'une forme = sa part parmi les sœurs (la plus proche dans le fichier d'abord à égalité), puis les 50 formes les plus fréquentes
du côté « compte » en repli. L'option se lit comme un squelette : `instancier_test("aff[f] ; assert==", "relire", ["chemin",
"strict"])` → `def test_relire(): r = relire(⟨chemin⟩, ⟨strict⟩) ; assert r == ⟨attendu⟩`.

**Cas concret.** `poc/tests/test_audit_banc.py`, fonction testée `tirer` (tenue à part) ; sœurs : `aff[f] → assert_vrai` ×3,
`aff[f] → assert<` ×1. Liste : `aff[f] → assert_vrai` (0,75), `aff[f] → assert<` (0,25), puis le repli `aff[f] → assertEqual`,
`aff[f] → ∅`, `aff[f] → assert==`. Attendu `aff[f] → assert_vrai`, rang 1. Le témoin naïf met en tête `aff[f] → assertEqual` (4 153
tests du côté compte) : le style unittest des paquets tiers, pas celui de Cortex.

**Mesure.** 3 033 exemples (une fonction testée par fichier de test côté mesure, avec au moins une sœur). Noyau : @1 19,7 %, @5 50,8 %,
@20 79,2 % (liste 52) ; sœurs seules @5 48,8 % pour une liste de 10 ; témoin @5 32,3 % (liste 716). Cortex seul (74) : @1 41,9 %,
@5 73,0 %. Signature : @1 74,0 % (témoin 54,3 %). Formes réduite et complète : @5 13,2 % et 8,7 % — trop fines.

**Lecture.** Les sœurs fixent bien les fixtures (74 % en tête) et donnent le cœur du test une fois sur deux dans 5 options ; la suite
complète des instructions d'un test n'est pas prévisible depuis ses sœurs (8,7 % @5). Le tuteur est utile au niveau du noyau et de la
signature, pas au-delà ; les trous (les arguments, l'attendu) restent à remplir par d'autres tuteurs (cas 6, 7, 15).

## Cas 19 — l'analogie entre branches sœurs

**De quoi on parle.** Une **chaîne de branches sœurs** = `if V == c1: … elif V == c2: … elif V == c3: …`, au moins 3 branches dont
chaque test compare le même sujet V à une constante (`==`, `is`, `in` ou `isinstance(V, T)`). Pour écrire une nouvelle branche, le tuteur
propose la **forme** de son corps = l'arbre `ast` dont chaque nom, attribut et constante est remplacé par « _ » ; les valeurs remplacées
sont les **feuilles**. Une fois la forme choisie, les feuilles égales dans toutes les sœurs de même forme sont recopiées, celles qui
diffèrent deviennent des trous (`feuilles_par_analogie`).

**Cas concret.** `boto/cloudformation/template.py:42`, sujet `name` : `'DefaultValue'` → `self.default_value = value`, `'Description'` →
`self.description = value`, `'NoEcho'` → `self.no_echo = bool(value)`, branche tenue à part `'ParameterKey'`. Liste :
`Assign([Attribute(Name(_),_)],Name(_))` (0,667), `Assign([Attribute(Name(_),_)],Call(Name(_),[Name(_)],[]))` (0,334), puis le repli.
Attendu = la première, rang 1. Feuilles par analogie : `self`, ⟨trou⟩, `value` ; le trou vaut `parameter_key`, qui se lit dans la
constante `'ParameterKey'`.

**Mesure.** 292 chaînes (dernière branche tenue à part) : @1 32,9 %, @5 38,7 %, @20 46,6 % ; sœurs seules : présent 38,7 % pour une
liste de 2. Témoin (formes de branches les plus fréquentes du corpus) : @1 6,2 %, @5 11,6 %. Feuilles, sur les 113 exemples dont la forme
est celle d'une sœur : 359 feuilles recopiées, **86,9 % justes** ; 23,8 % des feuilles sont des trous ; 21,4 % des trous valent la
constante de la branche (ou la contiennent), **48,2 % se lisent dans la constante une fois normalisée** (minuscules, lettres et chiffres :
`'SHA-1'` → `SHA1`, `'DefaultValue'` → `default_value`, `'1.0'` → `version_10`).

**Lecture.** Quand la nouvelle branche a la forme d'une sœur (39 %), la liste a 2 options et les feuilles se recopient à 87 % ; la moitié
des trous se remplit depuis la constante de la branche — un tuteur de trou à construire (proposer les noms du fichier qui contiennent la
constante normalisée). Dans 61 % des chaînes la dernière branche a une forme qu'aucune sœur n'a (souvent un cas particulier) : là le
tuteur n'aide pas.

## Cas 22 — l'exhaustivité des cas

**De quoi on parle.** Un **groupe de cas** = les constantes (chaîne ou entier) qu'une fonction compare à une même variable : `V == c`,
`c == V`, `V != c`, `V in ("a", "b")`, `match V: case c`. La **clé** de la variable : `mode`, `self.mode` → `mode`, `d["mode"]` →
`['mode']`. Le tuteur propose la constante manquante : celles comparées à la même clé ailleurs dans le projet, absentes d'ici ; score =
nombre de groupes d'ailleurs qui la contiennent ET partagent au moins une constante avec les présentes (+ 0,01 × nombre de groupes qui la
contiennent).

**Cas concret.** `poc/code_python/executeurs.py`, fonction `lancer_pytest`, clé `tag` : présentes `"failure"`, `"error"` ; la dernière
constante (`"skipped"`) est tenue à part. Ailleurs dans Cortex, `tag` est comparé à `"skipped"` avec `"failure"` / `"error"` dans 2
fonctions. Liste : `"skipped"` (2,02), `"equal"` (0,03). Attendu `"skipped"`, rang 1. Autre cas, `executeurs.py:type_statique`, clé
`type_` : `"nom_importé"` (3,04), `"nom"` (2,08), `"comparaison"` (2,02), `"lambda"` (2,02), `"opération_booléenne"` (2,02) ; attendu
`"nom"`, rang 2.

**Mesure.** 1 534 groupes d'au moins 2 constantes (dernière constante tenue à part), « ailleurs » = autres fichiers du projet : @1 28,3 %,
@5 38,7 %, @20 42,7 % ; liste médiane 3 ; liste vide 30,5 %. **Plafond** (la constante attendue est comparée à la même clé dans un autre
fichier) : 44,5 % — le tuteur en met 87 % dans ses 5 premières. Avec les autres fonctions du même fichier : @1 38,1 %, @5 50,0 %.
Témoin (toutes les constantes comparées dans le projet) : @1 7,9 %, @5 22,0 %, liste médiane 464.

**Lecture.** Quand la variable a déjà été comparée ailleurs au cas manquant, le tuteur le trouve presque toujours en tête (28,3 / 44,5) ;
la limite est la donnée : pour 55 % des groupes, la constante manquante n'apparaît nulle part ailleurs avec cette clé.

## Cas 35 — la docstring qui suit la signature

**De quoi on parle.** Deux décisions. (a) Le **style** de la docstring, parmi six : `cortex` (« À quoi ça sert / Exemple / Ce qu'elle
fait »), `numpy` (`Parameters` souligné de tirets), `google` (`Args:`), `sphinx` (`:param x:`), `epytext` (`@param x`), `libre` (prose
sans section). Score = part du style dans les autres fonctions du fichier + 0,1 × part dans les autres fichiers du projet + 0,01 × part
globale. L'option désigne un squelette (`squelette_docstring("google", ["a", "b"])` → `Args:\n    a: ⟨…⟩\n    b: ⟨…⟩`). (b) La
**liste des paramètres documentés**, tirée de la signature par cinq variantes : tous, sans `*args` / `**kwargs`, sans ceux qui ont un
défaut, sans les mots-clés seuls, positionnels seuls ; score = part de la variante dans les autres fichiers du projet + un a priori
(tous d'abord).

**Cas concret.** (a) `poc/ingestion/dates.py:annees_anciennes_apres_le_sujet` : les autres fonctions du fichier sont 19 `libre`, 3
`cortex` ; liste `libre` (0,964), `cortex` (0,141), `sphinx`… ; attendu `cortex`, rang 2 (le fichier est majoritairement en prose).
(b) `south/db/firebird.py:alter_column(table_name, name, field, explicit_name=…, ignore_constraints=…)`, style epytext : liste
`(table_name, name, field)` (0,697, « sans défaut », la variante du projet), puis les 5 paramètres (0,383) ; attendu les 3 premiers,
rang 1. Contre-exemple : `Crypto/Cipher/ARC2.py:new(key, mode, *args, **kwargs)` → `(key, mode, args, kwargs)` en tête, attendu
`(key, mode)`, rang 2.

**Mesure.** (a) 22 067 fonctions documentées : @1 85,9 % (témoin global 60,6 %) ; Cortex seul (889) @1 95,2 %. Répartition des
attendus : libre 13 375, sphinx 5 197, numpy 1 772, google 1 242, epytext 436, cortex 45. (b) 6 086 docstrings à section de paramètres :
@1 86,9 %, @5 89,2 % (même ensemble sans l'ordre : 88,2 / 90,6 %), liste moyenne 1,4 ; la règle seule « documentés = déclarés » : 86,9 %.

**Lecture.** Le fichier fixe le style (86 % en tête contre 61 % au témoin global). Pour les paramètres, la règle « documentés =
déclarés » tient 87 % des cas ; les variantes n'ajoutent que 2,3 points à @5 et ne changent pas la tête : la part du projet ne sait pas
quand une fonction donnée omet `*args`. Les 10,8 % restants sont des docstrings qui documentent un paramètre qui n'est pas dans la
signature (décorateurs, `**kwargs` détaillés) ou dans un autre ordre.

## Cas 39 — la symétrie lecture / écriture

**De quoi on parle.** Une **paire symétrique** = deux fonctions de la même portée (module ou classe) dont les noms ne diffèrent que
par un mot de lecture et le mot d'écriture correspondant : `from_dict` / `to_dict`, `charger_x` / `sauver_x`, `lire` / `ecrire`,
`__setstate__` / `__getstate__`, `load` / `save`, `decode` / `encode` (22 couples de mots). Les **clés lues** = chaînes en indice
(`d["a"]`), `d.get("a")`, `d.pop("a")`, `"a" in d` ; les **clés écrites** = clés d'un dict littéral, `d["a"] = …`, `dict(a=…)`,
`setdefault("a")`. Le tuteur propose la clé suivante à écrire : les clés de la fonction symétrique pas encore écrites, dans son ordre.

**Cas concret.** `poc/cortex/nodes.py`, paire `lire` / `ecrire` : `lire` lit `meta["total_occurrences"]` et `meta["reglages"]` ;
`ecrire` a déjà écrit `"taille"`. Liste : `total_occurrences` (1,0), `reglages` (0,667) ; attendu `total_occurrences`, rang 1. Témoin
(clés du fichier par fréquence) : `total_occurrences` et `reglages` à égalité (2), puis `seuil`, `notions`, `occurrences_couvertes`.

**Mesure.** 104 paires hors code généré, 646 clés à écrire (dans les deux sens) : @1 65,8 %, @5 81,1 %, @20 83,9 %, liste médiane 2 ;
témoin @1 37,6 %, @5 75,9 %, liste médiane 10. Sur les 104 paires, 51 écrivent exactement les clés lues, dans le même ordre, 75 en écrivent
un sous-ensemble. Le code généré (1 181 paires `from_json` / `to_json` du protocole DevTools de selenium) est mis à part : avec lui,
@1 98,1 % sur 11 856 clés — un chiffre qui ne mesure que le générateur de selenium.

**Lecture.** Le tuteur divise la liste par 5 et gagne 28 points en tête ; 16 % des clés écrites ne sont pas lues de l'autre côté
(métadonnées ajoutées à l'écriture : version, type). Les paires de vrai code sont rares dans le corpus (104).

## Non fait

- **Cas 15 sur de vrais bogues d'entier avec tests** : aucune donnée. Les 284 exemples sont des mutations ± 1 ; CommitPackFT a les
  vrais changements (62 % ne sont pas des voisins) mais pas de tests lancés. Donnée proposée : étendre le générateur de `reflexion-v3`
  à des sauts réalistes (× 10, + 10, valeur d'un autre littéral du fichier), et relancer les traces sur ces mutations (≈ 5 s par
  mutation d'après P4) — c'est le seul moyen de mesurer ce que l'attendu et l'écart apportent en propre.
- **Cas 15 sur `renvoi`** (rendre la mauvaise variable locale) : le greffon n'enregistre que les valeurs locales du point d'échec (le
  test), pas celles de la fonction fautive à son `return` ; la valeur attendue `droite` ne peut donc pas être reliée à la variable qui
  la porte.
- **Cas 16** : les trous (arguments, valeur attendue) ne sont ni proposés ni mesurés ; la suite de tests de la stdlib n'est pas
  installée (`python3.13-testsuite`), le corpus de tests = paquets tiers + `poc/tests/`.
- **Cas 19** : le tuteur de trou (noms du fichier qui contiennent la constante normalisée) n'est pas construit ; seul son plafond est
  mesuré (48,2 % des trous).
- **Cas 22** : seule la dernière constante du groupe est tenue à part.
- Aucun tuteur ne lit les bases `code-*.rkyv` : tout est lu par `ast` sur les sources (voir « à takalaya »).

## À takalaya

- **Forme d'un corps** (cas 19) : `form_key` / `form_leaves` (D138) existent pour un nœud ; il faut la même lecture pour une suite
  d'instructions (le corps d'une branche) afin de comparer des branches sœurs par l'index des formes au lieu de `ast.dump`.
- **Constantes comparées à un nom, par projet** (cas 22) : une lecture (clé de variable → constantes comparées, par fonction) — à
  construire sur `nodes_with_name` (D151) + le parent `comparaison` ; aujourd'hui recalculé en Python sur 16 130 fichiers.
- **Test → fonction testée** (cas 16) : une arête « teste » entre la fonction de test et la fonction du projet qu'elle exerce, et les
  sortes d'instructions d'un corps en un appel (`node_lines`, D150, donne le type par nœud ; il manque le marquage « appelle f »).
- **Clés lues / écrites par fonction** (cas 39) : les littéraux chaîne en position d'indice ou de clé de dict, par fonction, et les paires
  de fonctions dont les noms diffèrent d'un mot de lecture / écriture (`search_words`, D139).
- **Entiers d'un fichier comptés** (cas 15) : `form_place_values` (D154) restreint à un calque fichier rendrait le départage des voisins
  sans relire le source.
- **Côté réflexion (pas takalaya)** : le greffon pytest devrait aussi écrire les valeurs locales de la fonction fautive à son retour
  (`valeur_locale` du cadre appelé), pour les mutations `renvoi`.
