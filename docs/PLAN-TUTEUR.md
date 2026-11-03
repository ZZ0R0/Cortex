# PLAN-TUTEUR — takalaya propose, le réseau choisit

Proposé le 2 novembre 2026 au soir, à la demande de l'utilisateur : « donner un tuteur tout au long du processus de code et de réflexion à
Cortex en utilisant takalaya, pour qu'il puisse restreindre son travail de calcul au simple choix parmi les options proposées ». Prolonge
`docs/PLAN-CODE-CONTRAINTES.md` (grammaire, types, successions comptées, gabarits). **Validé par l'utilisateur le 2 novembre 2026 au
soir** (« trouve-moi deux fois plus de cas … ensuite consigne et lance tous les agents » : code logique, texte cohérent, réflexion créative) :
92 cas (code 40, texte 26, réflexion 26), répartis entre huit agents (§7). État de chaque cas : décidé (à construire et mesurer).

# 1. Le principe

## 1.1 Ce qu'est un tuteur

À un pas donné du travail, takalaya rend une **liste fermée d'options**, chacune avec un **score** tiré de ce que la base sait ; le réseau
choisit dans la liste ; une **vérification** confirme ou infirme. Cas réel (mesuré le 2 novembre sur 15 805 fichiers Python) : après
`m = re.match(...)`, la liste est `group` 88 %, `groups` 7 %, `end` 4 %, `groupdict` 2 % — quatre options au lieu de toutes les méthodes du
résultat. Le réseau ne génère pas `group`, il le désigne.

## 1.2 Les deux nombres qui jugent un tuteur, mesurés sans réseau

- **Couverture à k** : sur des exemples tenus à part, part des pas où la bonne option est dans les k premières de la liste.
- **Taille de la liste** : nombre d'options offertes. 2Wiki : ~13 relations puis ~3,5 cibles, couverture des faits 91,8 % — c'est ce qui
  rend le marcheur facile.
Un tuteur dont la couverture à 5 est haute avec une liste courte retire presque tout le travail au réseau.

## 1.3 D'où viennent les scores

- **Le schéma** : règles-nœuds (ce qui est permis), exact.
- **Les types** : ce que la valeur accepte et rend, exact quand déclaré.
- **Les comptes du corpus** : ce qui se fait, en fréquence.
- **L'historique** : commits passés (avant → après), trajectoires passées de Cortex (réussies, ratées).
- **L'exécution** : valeurs observées pendant les tests.
- **L'état de la tâche** : ce qui a déjà été écrit, essayé, noté.

# 2. Les cas de figure — le code

1. **Le nœud suivant permis par la grammaire** (existe) : après `def nom(` vient un paramètre ou `)` ; règles-nœuds, masque du pilote.
2. **La méthode suivante sur une valeur** (C0 a) : `x.strip()` → `split` 32 %, `lower` 22 % (371 cas, 19 suites).
3. **L'usage d'une variable après sa production** (C0 b) : `p = subprocess.Popen(...)` → `p.communicate` 68 %, `p.wait` 14 %. Le
   producteur sert de type sans type déclaré.
4. **L'instruction suivante dans un corps** (C0 c) : après `with open(chemin) as f:`, la première instruction du corps — à compter.
5. **Le gabarit à choisir** (P3-b) : la forme du corrigé est parmi 28 formes proposées pour 79,7 % des trous du dev.
6. **Quelle variable va dans quel argument** : `shutil.copy(⟨src⟩, ⟨dst⟩)` avec `source`, `destination`, `n` visibles ; score = type
   compatible + ressemblance du nom de la variable au nom du paramètre + appariements attestés. Maillon faible mesuré en F4 : 62,6 % pour un
   plafond de 97.
7. **Le littéral à une place** (D154 `form_place_values`) : `open(p, ⟨?⟩)` → `"r"`, `"w"`, `"rb"` ; `json.dumps(x, indent=⟨?⟩)` → `2`, `4` ;
   `encoding=⟨?⟩` → `"utf-8"`.
8. **Les conséquences obligatoires d'une écriture** (exact) : écrire `json.loads` impose `import json` ; ajouter un paramètre impose de
   visiter chaque appel (la famille paramètre, 110 / 110). Le tuteur donne la liste des endroits suivants.
9. **Les paires qui vont ensemble** : `open` → `close` ou `with` ; `acquire` → `release` ; `setUp` → `tearDown` ; un `self.x` lu dans une
   méthode → posé dans `__init__`. Écrire l'un propose l'autre.
10. **Le nom d'une chose neuve** : conventions du fichier (fonctions `charger_base`, `charger_jeu` → un nouveau chargeur `charger_<mot>`) ;
    tests `test_<fonction>` ; mots du message.
11. **Où modifier, depuis la demande** : mots du message → nœuds de même nom (D151) + fichiers que ces mots ont touchés dans l'historique.
    Cas du 2 novembre : « Change version number to '1.0.3' » → `mot_clé version` de `setup.py`.
12. **Ce qui change avec quoi** (co-changements, historique git) : quand un fichier source change, son fichier de test change dans N % des
    commits ; après une écriture dans A, proposer B.
13. **Les transformations attestées d'une forme** (paires avant → après des commits du train) : `d[k]` → `d.get(k)` ; `except:` →
    `except Exception:` ; `assertEquals` → `assertEqual`. La modification suivante est choisie parmi celles vues sur cette forme.
14. **La correction selon la signature d'erreur** : (type d'exception, forme du nœud fautif) → corrections attestées. `TypeError: 'NoneType'
    object is not subscriptable` sur `r[0]` → garde `if r is None`. Source : les 2 400 mutations détectées de P4 et leurs traces.
15. **La valeur tirée de l'exécution** (existe en partie, P4 / P5) : `assert f(2) == 1` rouge avec obtenu 3 → le littéral `1` et les
    valeurs locales deviennent candidats.
16. **Le test à écrire pour une fonction** : la forme des tests des fonctions sœurs du même fichier de test, avec le nom et les arguments de
    la nouvelle.
17. **L'API qui remplace une API** : remplacements vus dans les commits (`os.popen` → `subprocess.run`).
18. **L'ordre des opérations** : une définition avant ses usages, les imports en tête ; dans un commit, créer la définition avant les
    références (défaut constaté en P1).
19. **L'analogie entre branches sœurs** : `if mode == "a": … elif mode == "b": …` → une nouvelle branche `elif mode == "c":` de même forme,
    la feuille qui diffère comme trou.
20. **La fin du travail** : type de retour atteint, chaque paramètre lu (un paramètre jamais lu est rare : à compter), obligations des cas
    8 et 9 soldées, tests verts.
21. **Le type de retour impose la dernière expression** : `-> bool` → l'expression rendue est une comparaison, un `isinstance`, un `in`,
    un `not`, un `all` / `any` ; les formes qui ne produisent pas de booléen sortent de la liste.
22. **L'exhaustivité des cas** : `mode` est comparé à `"a"` et `"b"` ici, et à `"a"`, `"b"`, `"c"` ailleurs dans le projet → proposer la
    branche manquante `"c"` (valeurs vues pour cette variable dans tout le projet).
23. **La garde avant usage** : une valeur qui peut être `None` (fonction qui rend `None` sur un chemin, `dict.get`, `re.match`) → avant
    `.group` ou `[0]`, proposer `if m is None` ou `if m:` (flux de données).
24. **La variable de boucle et son itérable** : `for ⟨x⟩ in ⟨xs⟩` → itérables = collections visibles ; nom de la variable = singulier de
    la collection (`fichiers` → `fichier`, `lignes` → `ligne`), forme attestée.
25. **Le triplet de l'accumulateur** : un `acc.append(…)` dans une boucle impose `acc = []` avant la boucle et un usage de `acc` après
    (initialiser, accumuler, rendre).
26. **Les exceptions qu'un appel peut lever** : dans un `try` qui contient `int(s)` et `json.loads(t)`, les `except` proposés sont
    `ValueError`, `json.JSONDecodeError` (exceptions attestées après ces appels), pas `KeyError`.
27. **La portée** (exact, D142 `visible_names`) : seuls les noms visibles à cet endroit ; un nom qui en masque un autre est signalé.
28. **Les unités portées par les noms** : `delai_ms + attente_s` → proposer la conversion (`attente_s * 1000`) ; suffixes `_ms`, `_s`,
    `_mo`, `_go` lus dans les noms.
29. **L'opérateur de comparaison selon la valeur** : `x ⟨op⟩ None` → `is` / `is not` ; `len(x) ⟨op⟩ 0` → `==`, `>` ;
    `isinstance` plutôt que `type(x) ==` (comptes du corpus).
30. **Les bornes d'indices** : `range(len(x))`, `range(1, len(x))`, `x[-1]`, `x[:-1]` → variantes de bornes proposées ensemble pour une
    réparation (erreur d'un cran).
31. **Muter ou rendre** : `x = x.sort()` est faux (`list.sort` rend `None`) → si le résultat est affecté, proposer `sorted(x)` ; si
    l'instruction est seule, la méthode qui modifie ; `str.replace` rend toujours une nouvelle chaîne.
32. **La constante nommée du projet** : le littéral `512` alors que le module définit `TAILLE_LOT = 512` → proposer le nom.
33. **La signature héritée** : redéfinir `run` dans une sous-classe → copier la signature du parent (relation `est→` de takalaya).
34. **Les attributs de `self`** : dans une méthode, `self.⟨?⟩` → attributs posés dans `__init__` et les autres méthodes, rangés par usage
    dans la classe.
35. **La docstring qui suit la signature** : paramètres documentés = paramètres déclarés ; squelette de docstring au style du projet
    (« À quoi ça sert / Exemple / Ce qu'elle fait » dans takalaya).
36. **Le format de chaîne du fichier** : f-chaîne, `%` ou `.format` selon le fichier ; les champs = variables visibles.
37. **Les chemins** : une variable produite par `Path(...)` → méthodes de `Path` (`/`, `.exists()`, `.parent`) ; mélanger `str` et `Path`
    impose une conversion.
38. **`await` et les coroutines** : dans un `async def`, un appel à une fonction coroutine impose `await` (exact par le type).
39. **La symétrie lecture / écriture** : `charger_x` lit les clés `"a"`, `"b"` d'un JSON → `sauver_x` écrit les mêmes clés.
40. **La factorisation de doublons** : deux blocs de même forme (index des formes) → proposer une fonction dont les feuilles qui diffèrent
    deviennent les paramètres.

# 3. Les cas de figure — le texte

1. **Le nœud désigné par une mention** (existe en partie : alias, homonymes) : « Nolan » → nœuds nommés Nolan, rangés par compte et par
   liens avec les autres entités du paragraphe.
2. **La relation entre deux entités lues** : (personne, lieu) restreint aux relations du schéma entre ces types (naissance, mort,
   nationalité) ; le verbe (« né à ») départage par compte.
3. **La relation demandée par une question** : mot → relation, comptes appris (« réalisateur », « directed » → `director`).
4. **Le référent d'un pronom** : « il » → personnes déjà nommées de sexe masculin (fait `sexe`), la plus récente d'abord.
5. **Le format d'une date ou d'un nombre** : formats attestés pour la langue et la relation.
6. **Les faits à dire dans la réponse** : ceux du chemin parcouru, dans l'ordre attesté dans les phrases du corpus.
7. **Le gabarit de phrase d'une relation** : (X, `director`, Y) → « X was directed by Y », « Y directed X » ; comptes tirés des 535 379
   paires faits → phrase du jeu V2.
8. **Le mot suivant de la phrase générée** : restreint aux mots des faits, aux mots outils et aux suites attestées. Aujourd'hui l'interface
   générative relit après coup (inventions 7,0 % → 1,9 %) ; le tuteur empêcherait l'invention avant.
   **Décidé par l'utilisateur le 2 novembre 2026 au soir : la variante « cohérente » (une valeur n'est admise que si un fait la relie à ce
   qui est déjà écrit) est une PÉNALITÉ DE SCORE, pas un filtre dur** : la valeur non reliée reste dans la liste, rangée plus bas ; mesure G6
   en filtre dur (recompté) : 76 inventions sur 375 exclues, 19 phrases propres sur 4 890 refusées. Facteur par défaut 0,01 : aucune des
   46 inventions restantes dans les 5 premières options (33 sans pénalité), couverture des références −0,08 point (texte-108).
9. **L'accord** : « elle est née » si le fait `sexe` dit féminin.
10. **La question de clarification** : deux homonymes à comptes proches → « Lequel : le film de 2010 ou le roman ? », options = nœuds.
11. **Le refus justifié** : aucun chemin → « je ne sais pas » en nommant le fait manquant ; l'option est dans la liste au lieu d'une
    réponse devinée (295 refus injustifiés au pilote sans table).
12. **La langue** : la forme d'un symbole dans la langue demandée (symboles par langue de takalaya).
13. **L'acte de dialogue suivant** : répondre, demander, confirmer, corriger ; une correction (« non, l'autre ») → options = candidats
    écartés au tour précédent.
14. **La cohérence des dates** : une personne née en 1970 ne meurt pas en 1965 ; une lecture qui contredit un fait déjà en base est
    marquée, pas écrite telle quelle.
15. **La cohérence des lieux** : « Paris » chez une personne dont les autres lieux sont au Texas → `Paris, Texas` d'abord (l'englobant
    `dans` doit s'accorder avec les autres faits).
16. **La cohérence des types** : l'objet de `director` est une personne, celui de `place of birth` un lieu ; un candidat d'un autre type
    sort de la liste, à la lecture comme à la réponse.
17. **L'unicité** : une relation à une seule valeur (`au_plus` 1 : père, lieu de naissance) qui en reçoit une deuxième → conflit,
    départagé par compte ou signalé.
18. **Les relations inverses** : lire « X est le père de Y » propose aussi « Y a pour père X » ; une réponse se vérifie par l'inverse.
19. **Le même nom dans un document** : après « Christopher Nolan », « Nolan » plus loin désigne la même personne, pas un autre Nolan.
20. **Le connecteur entre deux phrases** : choisi par la relation entre les faits (deux dates qui se suivent → « puis » ; deux valeurs
    opposées → « mais » ; une cause → « donc »).
21. **La forme de réponse selon la question** : une question oui / non → « Oui, … » / « Non, … » ; une comparaison → le nom du gagnant puis
    les deux valeurs ; une question « qui » → un nom de personne.
22. **La comparaison fermée** : « Lequel est sorti en premier ? » → la réponse est l'un des deux nommés, et la phrase dit les deux dates.
23. **La négation** : « X n'est pas né à Y » → fait de polarité négative (`schéma:prose`) à la lecture ; le générateur ne laisse jamais
    tomber le « ne … pas ».
24. **Les sources en désaccord** : deux articles disent deux dates → « selon A … selon B », la provenance dans les options.
25. **L'ellipse d'un tour au suivant** : « et sa femme ? » → le sujet est l'entité de la réponse précédente.
26. **Les titres d'œuvres et les noms propres** : copiés tels quels depuis le nœud, jamais paraphrasés ni traduits (option unique).

# 4. Les cas de figure — la réflexion

1. **Le plan d'une tâche selon sa famille** : bibliothèque de plans tirés des trajectoires réussies, comptés. « Réparer un test rouge » →
   lire l'erreur, aller au cadre, noter, essayer, tester.
2. **L'endroit où chercher d'abord** : cadres de la trace rangés par probabilité d'être fautifs. P4 : la ligne fautive est dans la trace
   89 % des fois quand la mutation lève une exception, 0,3 % pour une condition niée → alors proposer la fonction testée, pas le test.
3. **Les hypothèses selon la signature d'erreur** : signature → sorte de mutation, comptée sur les 2 400 mutations de P4 (`AssertionError`
   avec deux entiers → constante ou comparaison ; `NoneType` → renvoi supprimé).
4. **Ce qui a déjà été essayé** : les faits « essai raté » retirent l'option (P5 : 118 seconds essais identiques au premier).
5. **Le cas résolu qui ressemble** : tâche passée de même forme d'erreur (index des formes) → sa correction en premier candidat.
6. **Le test à lancer d'abord** : les tests qui couvrent le nœud modifié (faits de couverture), les plus rapides d'abord (1,3 à 15 s par
   lancement aujourd'hui).
7. **Le budget** : distribution des pas pour la famille → abandonner ou demander au-delà du p95 (P5 : 157 tâches à la borne de 1 500 pas).
8. **Explorer ou agir** : une option à 88 % → agir ; une liste plate → K essais ou question.
9. **La question à l'humain** : quand aucune option de la liste ne passe la vérification (60 % des valeurs neuves des commits sont hors de
   vue) → demander en nommant la valeur : « Quelle valeur pour `version` ? ».
10. **Ce qu'il faut noter** : les valeurs qui, dans les trajectoires réussies, ont été écrites plus tard.
11. **Le choix entre K essais** : filtre, puis plus forte probabilité, puis critique (réessai filtré : 11 justes contre 6 au filtre seul).
12. **La décomposition en sous-tâches** : N endroits à changer → une sous-tâche par endroit, liste exacte (cas 8 du code).
13. **La vérification avant de rendre** : 2Wiki → le chemin inverse ; code → relancer les tests couvrants.
14. **L'entrée qui sépare deux hypothèses** : deux corrections candidates → proposer l'entrée de test sur laquelle elles donnent des
    résultats différents, et ne lancer que celle-là.
15. **L'avocat du contraire** : pour une réponse choisie, takalaya présente la meilleure option concurrente et le fait qui les départage ;
    ce fait se vérifie avant de rendre.
16. **Réduire le cas qui échoue** : couper l'entrée en deux, garder la moitié qui échoue, recommencer (réduction par moitiés) jusqu'au plus
    petit cas.
17. **Changer de point de vue** : bloqué dans la fonction → regarder ses appelants (avec quelles valeurs ils l'appellent) ou l'intention du
    test (son nom, `test_rend_vide_si_absent`).
18. **L'analogie lointaine** : une tâche de même forme résolue dans une autre base (un autre projet, une autre famille) → sa démarche
    proposée.
19. **Le raisonnement à rebours** : partir de la valeur attendue par le test (`1`) et proposer les nœuds qui peuvent la produire, en
    remontant le flux de données.
20. **La bissection dans l'historique** : le test passait à la version A, échoue à la version B → proposer la version du milieu
    (versions de takalaya), recommencer.
21. **Le carnet d'hypothèses** : chaque hypothèse est un fait avec un état (proposée, testée, réfutée, confirmée) et ses preuves ; la
    suivante est celle qui apporte le plus d'information pour le moindre coût (compte × durée du test).
22. **La prédiction avant l'action** : écrire ce qu'on attend (« après ce changement, `test_a` passe, `test_b` reste vert ») comme fait,
    puis comparer ; une surprise invalide l'hypothèse qui la prédisait.
23. **Les invariants** : propriétés qui doivent tenir (sortie triée, longueur conservée, aller-retour `charger(sauver(x)) == x`) → les
    proposer comme vérifications.
24. **La leçon tirée d'une réussite** : après une réparation réussie, la règle « signature → correction » est ajoutée au catalogue, au
    niveau choisi parmi : cette fonction, cette forme, ce type d'erreur.
25. **La confiance par sorte de décision** : le tuteur tient le taux de réussite de Cortex par sorte (choix d'argument 62,6 %) ; dans une
    sorte faible, il ajoute d'office une vérification.
26. **Le relecteur** : une fois fini, les remarques de relecture attestées pour la forme écrite (variable inutilisée, test manquant,
    docstring absente) sont proposées comme dernières actions.

# 5. Les techniques de probabilisation, takalaya et au-delà

1. **Comptes avec repli** : contexte rare → contexte plus court → type → grammaire (modèle n-gramme de nœuds, lissage de Kneser-Ney).
2. **PMI** (takalaya l'a) : ranger par association plutôt que par fréquence brute, pour ne pas toujours proposer le plus courant.
3. **A priori × réseau** : score final = log du compte du tuteur + score du réseau ; le réseau n'apprend que la correction (produit
   d'experts).
4. **Propagation de contraintes** : types, définition avant usage, obligations, appliqués avant tout score (exact).
5. **Le plus proche contexte** : quand le contexte exact n'a pas de compte, les contextes de même forme (index des formes, `search_words`).
6. **Faisceau et recherche arborescente** sur les options du tuteur, les tests comme récompense.
7. **Calibration par l'entropie** de la liste : décide agir, essayer K fois ou demander.
8. **Le tuteur qui s'efface** : d'abord la première option imposée, puis le réseau libre de la contredire ; mesurer quand il la bat.
9. **L'enrichissement par l'usage** : chaque réussite de Cortex ajoute ses comptes au calque (consolidation de nuit).
10. **L'exécution partielle comme oracle** : exécuter la fonction incomplète sur les entrées des tests pour connaître les valeurs du
    moment, donc la liste suivante.
11. **L'accord entre sources** : grammaire, types, successions, historique d'accord → confiance haute ; en désaccord → explorer.

# 6. Par où commencer

Chaque échec mesuré a son tuteur :

| Échec mesuré | Chiffre | Tuteur |
|---|---|---|
| Squelette deviné (trous) | 43–47 % justes | 2.4, 2.5, 2.19 |
| Quelle variable dans quel argument | 62,6 % (plafond 97) | 2.6, 2.7 |
| Premier essai de réparation | 66 / 673 verts (P5) | 4.2, 4.3, 2.14 |
| Seconds essais identiques | 118 | 4.4 |
| Valeurs neuves des commits | 60 % hors de vue | 4.9, 2.12, 2.13 |
| Refus injustifiés (2Wiki sans table) | 295 | 3.10, 3.11 |

Premier pas décidé : **le banc des tuteurs** — chaque tuteur construit, puis mesuré sans réseau (couverture à 1 / 5 / 20, taille de
liste) sur des exemples tenus à part. Il range les tuteurs par gain attendu avant tout entraînement.

# 7. La répartition entre agents (décidé le 2 novembre 2026 au soir)

Interface commune : `poc/tuteurs/__init__.py` (`Option`, `Exemple`, `couverture`, `ecrire_mesure`) ; chaque mesure écrite dans
`poc/data/mesures/tuteurs/<partie>-<numéro>.json`. Chaque agent écrit ses propres fichiers (`poc/tuteurs/<groupe>.py`,
`poc/tests/test_tuteurs_<groupe>.py`, son rapport) ; aucun ne modifie ce plan (consolidé par l'assistant).

| Agent | Cas |
|---|---|
| (en cours) C0 + C1 | code 2, 3, 4 ; types |
| (en cours) P3-b | code 5 |
| G1 code, règles et flux de données | code 1, 8, 9, 18, 20, 23, 25, 27, 31, 33, 34, 38 |
| G2 code, remplir les feuilles | code 6, 7, 10, 21, 24, 26, 28, 29, 30, 32, 36, 37 |
| G3 code, historique des commits | code 11, 12, 13, 14, 17, 40 |
| G4 code, exécution et tests | code 15, 16, 19, 22, 35, 39 |
| G5 texte, lecture et cohérence des faits | texte 1, 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 23, 24 |
| G6 texte, génération et dialogue | texte 6, 7, 8, 9, 10, 11, 12, 13, 20, 21, 22, 25, 26 |
| G7 réflexion, diagnostic | réflexion 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 20 |
| G8 réflexion, pilotage | réflexion 1, 6, 7, 8, 9, 10, 11, 12, 13, 21, 22, 23, 24, 25, 26 |

# 8. Les lectures takalaya des tuteurs (3 novembre 2026)

Les demandes des sections « À takalaya » des rapports C0 et G1 à G8 (56 demandes, la liste et ce que chacune est devenue :
`docs/rapports-agents/2026-11-03-takalaya-lectures-tuteurs.md` §1), codées dans takalaya (`code/src/tutors.rs`, `SPECS-A-CADRER.md` partie 28),
format `.rkyv` inchangé, module dist construit et NON installé. Une ligne par décision :

- **D160** `callers(cible, rôle)` lit aussi les liens comptés du rôle : `callers(cle, appelle)` = 226 appelants sur `code-cortex.rkyv` (avant : 0) — G1 cas 8, G4b cas 16.
- **D161** `source_of(nœud)` : le texte d'une fonction tranché en octets dans son fichier — G1.
- **D162** `python:natifs` vérifié complet (159 = `dir(builtins)` sur quatre bases) ; le nom attendu se retire par `visible_names(…, excluded=[trou])` — G1 cas 27.
- **D163** `find_in(calque, tête, parties)` : un composé rangé dans un calque — C0.
- **D164** `links_top(source, famille, rôle, k)` : le contexte d'ordre 0 de C0 (9 994 liens) en 41 µs contre 2 168 µs en Python — C0 cas 2, 3, 4 ; G3 cas 12.
- **D165** `name_uses(symboles, …)` : chaque usage d'un symbole avec son contexte et sa ligne, à travers `importe`, dans / hors de sous-arbres, par version — G1b cas 18, G2 cas 6.
- **D166** `unread_names(calque, …)` : les noms écrits jamais lus (554 sur 34 871 dans `code-cortex`), par version — G1 cas 20, G3 cas 14, G7 cas 2 et 3.
- **D167** `form_place_values_where` : feuilles fixées (l'appelé), `within`, `excluded` — G2 cas 7, G4 cas 15, G4b cas 15.
- **D168** `sequence_form_key`, `body_window_keys` : la forme d'une suite d'instructions ; 8 048 fenêtres de deux instructions d'une forme répétée dans `code-cortex` — G3 cas 40, G4 cas 19.
- **D169** la clé de nom souple (`DEFAULT_VALUE` = `default_value`), `named_in_order` — G4b cas 19, G2 point 3.
- **D170** la couverture en faits (`test →exécute→ nœud`), `spectrum_scores` (Ochiai), `reachers(f, appelle, crans, within)` — G7 cas 2, 14, 17 b, 19 ; G8 r6.
- **D171** `version_write_key(v)` : la même clé pour deux essais qui écrivent la même chose — G7 cas 4 ; G8 r7, r21, r22.
- **D172** `relation_values` : les valeurs d'une relation avec comptes et provenance en un appel — G5, G5b.
- **D173** `attached_values` : les valeurs rattachées par un fait à ce qui est déjà dit — G6 cas 8.
- **D174** `structure_parents` par lots sur l'archive : la place d'un calque dans le corps — C0 point 2, G8 r12.
- **D175** défaut corrigé : `FLAG_NEW` d'un nœud né dans une version sans ids propres.
- Estimé, non codé : l'office « rend » / « accepte » (C0, G2b cas 21, une journée), la vérification de l'ordre des opérations (G1b cas 18, une
  demi-journée), la provenance des liens de profil (G5 cas 24, au prochain changement de format) ; « rendre seulement le calque touché » existe
  (`render_node`, 0,86 ms contre 0,9 ms pour le fichier entier : le coût de G1b est ailleurs).
