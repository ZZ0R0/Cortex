# takalaya — les lectures demandées par les tuteurs (D160 à D175), 3 novembre 2026, nuit

Agent : Opus (takalaya). Commande : lire les sections « À takalaya » des treize rapports des tuteurs (C0, G1, G1b, G2, G2b, G3, G4, G4b, G5, G5b,
G6, G7, G8), dresser la liste complète des demandes, puis coder dans l'ordre : les défauts signalés, les lectures qui servent le plus de tuteurs,
les faits de la réflexion, le texte, le reste (estimé). Décisions dans `takalaya/SPECS-A-CADRER.md` partie 28, roadmap
`takalaya/roadmap/11-calques-imbriques.md` pas 26. Rien dans `poc/`, `CLAUDE.md`, `counter.py` n'est modifié ; **le module n'est PAS installé dans
le `.venv`** (§6). **Le format `.rkyv` ne change pas** : les sept bases `code-*.rkyv`, `2wiki-contextes.rkyv`, `2wiki-tout.rkyv`,
`connaissance/successions/successions.rkyv` et `connaissance/types/types.rkyv` s'ouvrent avec le module neuf ; `2wiki-contextes.rkyv` rechargée puis
resauvée donne le même fichier (sha256 `77cdb015e7a6bc63…`).

**De quoi on parle.** Un *tuteur* (`docs/PLAN-TUTEUR.md`) : à un pas du travail de Cortex, takalaya rend une liste fermée d'options avec un score,
le réseau choisit. Exemple réel : après `m = re.match(...)`, `group` 88 %, `groups` 7 %, `end` 4 %. Les 92 tuteurs du 2 novembre lisaient presque
tout en Python (`ast` sur les sources, JSON à côté), faute de lectures takalaya ; ce chantier écrit ces lectures dans takalaya.

## 0. Chiffres bruts

- `cargo test` : **234 verts, 26 ignorés** (224 → 234 : T11.93 à T11.101 et T11.103 ; T11.102 ignoré, de mesure) ; `cargo clippy --all-targets`
  **0** avec et sans `--features python` ; `python3 tests/python/test_takalaya.py` **22 / 22** (21 → 22 : `test_lectures_tuteurs`).
- Mesures (T11.102, release, archives mappées, machine à charge 17 à 20, plusieurs agents à côté ; meilleur de 3 à 15 tours) :
  - **D160** `callers(cle, appelle)` sur `code-cortex.rkyv` : **226 appelants en 35 µs** (avant : 0) ;
  - **D161** `source_of` de 2 000 fonctions : 2,25 Mo de texte en 1,6 ms ;
  - **D164** `links_top` sur le contexte d'ordre 0 de C0 (`contexte{sorte: b.}` de `connaissance/successions/successions.rkyv`, **9 994 liens**) :
    **41 µs** depuis Python (`.shape` 1 910, `.dtype` 1 362, `.update` 1 285, `.get` 1 252, `.ndim` 1 128), contre **2 168 µs** pour
    `links_in_family` + le tri en Python ; en Rust seul, sur une base chargée de 9 994 liens : 50 µs contre 333 µs ;
  - **D165** `name_uses` du paramètre de `cle` : 2 usages (lignes 136 et 139) en 31 µs ;
  - **D166** `unread_names` sur les 4 051 fonctions de `code-cortex` : **554 noms jamais lus sur 34 871 noms propres**, 1,9 s (0,47 ms par fonction) ;
  - **D168** les fenêtres de deux instructions de toutes les fonctions : 25 186 fenêtres, 18 972 formes, **8 048 fenêtres d'une forme vue au moins
    deux fois**, 656 ms ;
  - **D169** `named_in_order` de `vers_takalaya.py` (113 573 octets) : 4 203 noms en 3,6 à 5,0 ms ; `nodes_with_loose_name("ID")` 3,6 ms ;
  - **D170** `reachers(cle, appelle, 3)` : 217 calques (101 au cran 1) en 144 µs ;
  - **D171** `version_write_key` d'une version d'une écriture sur `code-cortex.rkyv` chargée : 0,8 µs ;
  - **D172** `relation_values` (« cleopatra iv », « christopher nolan », father) sur `2wiki-contextes.rkyv` : antiochus ix cyzicenus, compte 1, 1
    article, en 9 µs ; **D173** `attached_values` de ces deux sujets : 132 valeurs en 20 µs ;
  - **D174** `structure_parents` de 2 000 nœuds de `code-cortex` : 1 593 avec parent, 529 µs.
- Module dist construit : `takalaya/code/target/dist/libtakalaya.so` (sha256 `1d487d7468b9f5cd2f06a21a2eece5d468b173b466e08697bd92005c42af479c`),
  **NON installé** (§6).

## 1. La liste complète des demandes

Chaque demande : le groupe qui la fait, le tuteur (numéro du cas de `PLAN-TUTEUR.md` §2 code, §3 texte, §4 réflexion), puis ce qu'elle est
devenue : **D1xx** (codée ici), **existe** (une lecture takalaya la fait déjà), **Cortex** (une écriture de l'ingestion ou de C1, rien à changer
dans takalaya), **estimé** (non codé, §4).

**C0** (`2026-11-02-plan-code-c0-c1-successions-types.md` §5, tuteurs code 2, 3, 4) :
1. les k plus forts liens d'un nœud dans un rôle, triés (`links_in_family` rendait 9 994 liens non triés) → **D164** ;
2. `find` d'un composé rangé dans un calque exige la partie `dans` → **D163** `find_in` ;
3. la place d'un calque dans le corps absente de `node_lines` (une fonction a pour parent son calque) → **D174** `structure_parents` (une colonne de
   plus changerait la forme de `node_lines`) ;
4. un office « rend » / « accepte » lisible par les règles-nœuds pour filtrer par type → **estimé** (§4).

**G1** (`…-tuteurs-g1_code_regles.md` §4, code 1, 8, 9, 18, 20, 23, 25, 27, 31, 33, 34, 38) :
5. le calque `python:natifs` ne contiendrait que les natifs employés par le dépôt (cas 27) → **D162**, vérifié faux ;
6. `Archive.source(calque)` vide pour une fonction ou une classe, les étendues sont en octets → **D161** `source_of` ;
7. `callers(cible, rôle)` vide alors que `sources_in_family` trouve l'arête `appelle` (cas 8) → **D160** ;
8. un fait « peut rendre None » par fonction, et pour les méthodes des natifs (cas 23) → **Cortex** (C1) ;
9. les types des objets (cas 23, 31, 34, 38) → **Cortex** (C1) ;
10. les comptes des cas 8 a, 9, 18, 20, 23, 25, 31, 33, 38 dans un calque de comptes → **existe** (`compound_in` + `accumulate`, lus par D163 + D164).

**G1b** (`…-g1b_code_regles_suite.md` §7, code 18, 21, 27) :
11. `None` / `MaybeNone` gardés dans `rend`, une arête par surcharge → **Cortex** (C1, `types.rkyv`) ;
12. l'ordre des opérations comme règle de la version (une lecture d'un nom que rien ne lie, un calque sans corps, un corps vidé ; cas 18) → **estimé**
    (les lectures existent : D165, D168) ;
13. rendre seulement le calque touché (233 séquences en 470 s) → **existe** (`render_node(calque, version)`, D89 / D133 ; mesuré §4 : le rendu
    n'est pas le coût) ;
14. toutes les lectures qui résolvent vers un nœud (les renommages) → **D165** `name_uses`.

**G2** (`…-g2_code_feuilles.md` §4, code 6, 7, 10, 21, 24, 26, 28, 29, 30, 32, 36, 37) :
15. `form_place_values` avec une feuille fixée (l'appelé) et des calques exclus (cas 7) → **D167** ;
16. le nombre de lectures et de liaisons d'un nom, avec leurs lignes, dans un calque, hors d'un sous-arbre (cas 6 : « lié et jamais lu ») → **D165**,
    **D166** ;
17. l'ordre des noms dans un calque (`task → uuid`) → **D169** `named_in_order` ;
18. le type `Path` d'une variable (cas 37) → **Cortex** (C1).

**G2b** (`…-g2b_code_feuilles_suite.md` §6, code 21) :
19. un office « type rendu » sur les nœuds de code (le seul signe de G2b qui gagne : +7 à +11 points à 1) → **estimé** (le même que la demande 4).

**G3** (`…-g3_code_historique.md` §8, code 11, 12, 13, 14, 17, 40) :
20. les unités d'un fichier (fonctions, classes, instructions de module avec leur étendue) en un appel (cas 11) → **existe** (`calque_members(fichier)`
    puis `node_lines`, D150 : deux appels) ;
21. le diff de deux versions en unités touchées (cas 11) → **existe** en partie (`FLAG_TOUCHED`, D157 ; `version_operations` d'une version
    d'archive, D149) ;
22. les commits comme faits, « fichiers co-changés avec A, comptés, avant la date D » (cas 12) → **Cortex** (données) ; la lecture des k plus
    co-changés est **D164** ; « avant la date D » demande un calque par période (une donnée) ;
23. une table forme d'avant → gabarits d'après, consolidée la nuit (cas 13, 17) → **Cortex** (données ; la clé de forme existe, D138) ;
24. « nom mort » : un nom posé sans lecture dans la portée (cas 14) → **D166** ;
25. `form_key` sur une suite d'instructions sœurs, index par fenêtre (cas 40) → **D168**.

**G4** (`…-g4_code_execution.md`, code 15, 16, 19, 22, 35, 39) :
26. la forme d'un corps, pour comparer des branches sœurs (cas 19) → **D168** ;
27. les constantes comparées à un nom, par projet (cas 22) → **existe** (`nodes_with_name`, D151, puis `structure_parents`, D174 : deux appels) ;
28. l'arête « teste » entre une fonction de test et la fonction exercée (cas 16) → **Cortex** (l'écrire) ; lue par **D170** `reachers` ;
29. les clés lues / écrites par fonction (cas 39) → **existe** (`form_place_values_where` sur la forme `accès_indicé`, D167, `within = fonction`) ;
30. les entiers d'un fichier comptés (cas 15) → **D167** (`within = fichier`).

**G4b** (`…-g4b_code_execution_suite.md`, code 15, 16, 19) :
31. les entiers d'un fichier comptés (cas 15) → **D167** ;
32. des faits `valeur_au_retour {fonction, nom, valeur}` (mutation `renvoi`) → **Cortex** (le greffon de P4) ;
33. une clé de nom normalisée (`DefaultValue`, `default_value`, `DEFAULT_VALUE` → la même clé ; cas 19) → **D169** ;
34. les appels d'une fonction dans les tests, avec leurs arguments littéraux (cas 16) → **D160** `callers` + `form_leaves` (D138) ; l'arête « teste »
    → **Cortex**.

**G5** (`…-g5_texte_lecture.md` §5, texte 1 à 5, 14 à 19, 23, 24) :
35. la provenance des liens de profil (9 056 valeurs sur 21 229 sans article ; cas 24) → **estimé** (au prochain changement de format) ;
36. un fait `nature` posé à l'ingestion (cas 2, 4, 16) → **Cortex** ;
37. un fait `genre` (cas 4, 9) → **Cortex** ;
38. les valeurs d'une relation avec comptes et provenance en un appel → **D172** ;
39. l'arête `dans` des homonymes de lieux (`paris texas`) → **Cortex**.

**G5b** (`…-g5b_texte_lecture_suite.md` §5, texte 15, 17, 18) :
40. un lien `dans` pour chaque lieu (5 876 lieux sur 9 532 n'en ont pas) → **Cortex** ;
41. les signaux d'un fait en un appel (compte des valeurs, graphies, chemin inverse, dates des deux bouts) → **D172** + **D173** ;
42. le numéro Wikidata sur les nœuds → **Cortex** (une dénotation dans une langue « wikidata » : `denote` existe).

**G6** (`…-g6_texte_generation.md`, texte 6 à 13, 20 à 22, 25, 26) :
43. le fait de sexe (cas 9) → **Cortex** ;
44. les valeurs rattachées par un fait à un ensemble de nœuds (cas 8 « cohérent ») → **D173** ;
45. les formes par langue (cas 12) → **existe** (`form_of`) ; aucune base ne la remplit (**Cortex**) ;
46. la nature dans le résultat de `resolve` (cas 10, 25) → **Cortex** (`resolve` est la requête de `poc/intellect/requetes.py`) ;
47. un drapeau « est un article » contre les nœuds de lemmes (cas 10) → **Cortex** (un article de la base de 2Wiki est un calque : `calque_type`).

**G7** (`…-g7_reflexion_diagnostic.md`, réflexion 2 à 5, 14 à 20) :
48. le spectre comme faits : « le test t exécute le nœud n », pour quatre tuteurs (2, 14, 17 b, 19) → **D170** ;
49. les hypothèses de correction comme options du schéma (« valeurs permises à cette place ») → **existe** (`effective_rules`, D79 ;
    `visible_names`, D142) ;
50. les noms morts (écrit, jamais lu), par version (cas 2, 3) → **D166** ;
51. le graphe des imports (cas 20) → **existe** (`imports_of`, l'arête réservée `importe`) ;
52. les essais ratés comme faits filtrants (cas 4) → **D171** (la clé) + **Cortex** (le fait `essai`).

**G8** (`…-g8_reflexion_pilotage.md` §3, réflexion 1, 6 à 13, 21 à 26) :
53. les faits d'essai `{écritures, verdict}` interrogeables par leur forme (r7, r21, r22) → **D171** ;
54. la couverture d'un test, `reachers(f, "appelle", 3, within=tests)` (r6) → **D170** ;
55. le parent structurel en lot (r12) → **existe** (`node_lines`, D150 ; `structure_parents`, D174) — absent du module GELÉ de la réflexion
    (`takalaya-b25387d`), une décision Cortex ;
56. les comptes par (famille, sorte) comme calque (r1, r7, r24, r25) → **existe** (`compound_in` + `accumulate` ; `find_in` D163, `links_top` D164).

En chiffres : 56 demandes ; **25 servies par une décision de ce chantier** (D160 à D174 ; plusieurs demandes par décision), 11 par une lecture
qui existait déjà, 16 sont des écritures de Cortex (rien à changer dans takalaya), 4 estimées et non codées (§4) ; D175 est un défaut trouvé en route.

## 2. Les décisions, le cas concret, l'API Python

La fixture des tests (`takalaya/code/tests/lectures_tuteurs.rs`) : `a.py` = « def f(x):\n    return x\nf(x)\nf(x)\nf(x)\n », `b.py` = « f(x)\n » ;
chaque appel de `f` porte le lien `appel →appelle→ f` ; le symbole `x` (paramètre de `f`) a deux usages, sa déclaration (octet 6, contexte
« paramètre ») et sa lecture (octet 21, « lecture ») ; `y` est écrit (octet 14), jamais lu ; `c.py` = « DEFAULT_VALUE = 'é'\ndef
g(default_value):\n    return default_value\n » ; `test_a` (rouge) exécute `gg` et `h`, `test_b` (vert) exécute `gg` ; un fait
`parent{enfant: cleopatra iv, pere: antiochus ix}` compté 2, provenance `b.py`, et `cleopatra iv →pays→ egypt` compté 3.

### Les défauts

- **D160 `callers` lit aussi les liens comptés.** L'appel `cle(texte)` est écrit `appel{fonction: nom «cle», argument#1: …}` (la partie `fonction`
  est l'occurrence du nom) et `appel →appelle→ cle` (lien compté) ; `callers(cle, appelle)` rendait `[]`. Maintenant : les composés à ce rôle ∪ les
  sources vivantes d'un lien compté de ce rôle (compte > 0, composé non retiré), sauf la projection D44 vers un type du schéma. Fixture :
  `callers(f, appelle)` = les 4 appels et celui de `gg` ; `callers(appel_type, fonction)` = `[]`. Python : `m.callers(f, appelle)` (sans changement
  de signature). **Effet de bord** : un lien de profil de prose `john →agent→ born` fait de `john` un « appelant » de `born` par `agent` ; aucun
  lecteur de `poc/` n'appelle `callers` sur la prose (`code_python/questions.py`, `executeurs.py`, `vers_v3.py` : sur `cible` et des composés).
- **D161 `source_of(nœud)`.** Le texte tranché en OCTETS : `m.source_of(f)` = « def f(x):\n    return x\n » ; le littéral `'é'` (octets 16 à 20) =
  « 'é' » ; `source(f)` reste `None`. Sur `Takalaya`, `Archive`, `Archives`.
- **D162 `python:natifs` : vérifié faux.** 159 natifs = `dir(builtins)` (Python 3.13) dans `code-cortex`, `code-stdlib`, `code-commitpackft`,
  `code-tiers-4` ; `visible_names(main)` en rend 157 depuis ce calque, `__doc__` et `__name__` depuis le fichier `bench.py` (l'ombre). Le nom
  attendu d'un trou qui « fuit » se retire par `visible_names(nœud, excluded=[trou])` (D146).
- **D163 `find_in(calque, tête, parties)`** : `m.find_in(projet, parent, [(pere, anti), (enfant, cleo)])` = le fait ; `m.find(…)` = `None`.
  Sur la base de C0 : `find_in(successions, contexte, [(sorte, b.)])` rend le contexte d'ordre 0.
- **D175 `FLAG_NEW` d'une version sans ids propres** (trouvé en codant D171) : deux `version_occurrence_in` de suite → la première perdait `FLAG_NEW`
  (64) dans `version_node_lines`, parce que l'octet de naissance de la seconde est une notion que la base apprend et que le magasin dense tient alors
  pour existant tout id plus petit. Corrigé (`born_in_version`) ; T11.103.

### Les lectures du code

- **D164 `links_top(source, famille, rôle, k)`** : `a.links_top(contexte, stats, suivi_de, 5)` → `[(.shape, 1910), (.dtype, 1362), …]` ; `version=`
  sur `Takalaya`.
- **D165 `name_uses(symboles, reference_role, context_role, through_roles=, within=, excluded=, version=)`** → `[(symbole, occurrence, contexte,
  fichier, octet, ligne)]`. Fixture : `[(x, déclaration, «paramètre», a.py, 6, 1), (x, lecture, «lecture», a.py, 21, 2)]` ; `through_roles=[importe]`
  ajoute la lecture de `g` dans `b.py`. C'est « toutes les lectures qui résolvent vers ce nœud » (G1b) : filtrer `contexte == lecture`.
- **D166 `unread_names(calque, reference_role, context_role, read_contexts, excluded=, version=)`** → `[(texte, symbole, nombre d'usages)]` : les
  noms de la portée propre qui ont des usages et aucun en lecture. Fixture : `[("y", y, 1)]` ; la lecture de `x` retirée dans une version :
  `[("x", x, 1), ("y", y, 1)]` (l'argument retiré de G7). Un symbole sans aucun usage n'est pas rendu.
- **D167 `form_place_values_where(index, clé, place, fixed_roles, k=, sample=, conditions=, within=, excluded=)`** : `conditions=[(0, open)]` remet
  l'appelé que la clé de forme abstrait ; `within=fichier` : les entiers de ce fichier (G4 cas 15) ; `excluded=[dev, test]`.
- **D168 `sequence_form_key(nœuds, fixed_roles)`, `body_window_keys(parent, rôle_du_corps, largeur, fixed_roles)`** → `(enfants, clés des
  fenêtres)` : deux branches de même forme, deux blocs à factoriser.
- **D169 `loose_name_keys`, `loose_key_of_text`, `nodes_with_loose_name(texte, within, name_roles=)`, `named_in_order(calque, name_roles=)`** :
  `DEFAULT_VALUE`, `default_value`, `DefaultValue` → une clé ; la suite des noms d'une fonction dans l'ordre du texte.
- **D174 `structure_parents(nœuds, version=)`** sur `Archive` (et `Takalaya`) : la place d'un nœud (`(f, corps#1)`), par lots.

### Les faits de la réflexion

- **D170 — la couverture en faits.** Stockage décidé : un lien compté `test →exécute→ nœud` (compte = nombre de passages), écrit par Cortex dans la
  base ou dans la version de la tâche (`version_accumulate`) ; le rôle `exécute` est à déclarer dans le schéma de Cortex. Lectures :
  `spectrum_scores(nœuds, exécute, rouges, version=)` → `[(nœud, rouges, verts, Ochiai)]` triés (fixture : `h` 1,0 ; `gg` 0,707) ;
  `reachers(f, appelle, crans, within=)` → `[(calque, cran)]` (fixture : `[(a.py, 1), (b.py, 1), (gg, 1), (test_a, 2)]`, `within=test_a` →
  `[(test_a, 2)]`).
- **D171 — `version_write_key(v)`** → `(clé, nombre d'écritures)` : même clé pour deux essais qui écrivent la même chose, quels que soient leurs
  ids neufs et leurs `commit_version` ; Cortex écrit `essai{clé: «…», verdict: «échec»}` dans la version de la tâche et le cherche par `find_in`.
  Sur `Takalaya` et `Archive`.

### Le texte

- **D172 `relation_values(sujets, rôles_de_lien, [(tête, rôles_sujet, rôles_objet)], limit=)`** → `[(valeur, sujet, événement ou None, rôle,
  compte, provenance)]` : fixture `[(egypt, cleo, None, pays, 3, []), (anti, cleo, fait, pere, 2, [b.py])]`. C'est la lecture de `faits_du_role` du
  banc ; la table `RELATIONS_TAKALAYA` devient la liste des règles.
- **D173 `attached_values(nœuds, roles=, limit=)`** → `[(depuis, via, vers, compte)]` ; `via` = le rôle d'un lien ou l'id de l'événement.

## 3. Correspondance avec le Python des tuteurs (pour le branchement, non fait)

- G1 `g1_code_regles.py` : `(b.a.source(f) or "").encode()[début:fin]` → `a.source_of(nœud)` ; les appels connus d'une fonction (arêtes entrantes
  `appelle`) → `a.callers(f, appelle)`.
- G2 (cas 6, `ast` sur le texte du trou) → `a.name_uses(symboles, référence, attribut:contexte, excluded=[trou])`.
- G3 cas 14, G7 cas 2 et 3 → `m.unread_names(fonction, référence, attribut:contexte, [lecture], version=v)`.
- G4b cas 19 → `a.nodes_with_loose_name(constante, fichier, [attribut:nom])`.
- G7 (spectre en JSON) → écrire `m.version_accumulate(v, test, exécute, nœud, passages)` puis `m.spectrum_scores(nœuds, exécute, rouges, version=v)`.
- G8 r6 (largeur d'abord sur `appelle`) → `a.reachers(f, appelle, 3, within=calque_des_tests)`.
- G8 r7, r21, r22 et G7 cas 4 → `m.version_write_key(essai)`.
- G5 `LecteurTakalaya.valeurs` → `a.relation_values(sujets, liens, règles, limit=OCCURRENCES_MAX)` ; G6 `valeurs_atteignables` → `a.attached_values(dits)`.
- C0 → `a.links_top(contexte, stats, suivi_de, k)` et `a.find_in(calque, contexte, parties)`.

## 4. Ce qui n'est pas fait

- **L'office « rend » / « accepte »** (C0, G2b) : deux offices neufs déclarés en données dans `schéma:python` et une lecture « ce candidat rend-il
  le type que cette place accepte ? » — environ une journée sans changement de format ; il faut d'abord que C1 écrive les liens `rend` dans la base
  de code. Non codé.
- **La vérification de l'ordre des opérations à l'écriture d'une version** (G1b cas 18) : les trois contrôles se lisent avec D165 et D168 ; un
  `version_check(v)` qui rend la liste des fautes : une demi-journée. Non codé.
- **Rendre seulement le calque touché** (G1b) : la lecture existe (`render_node(calque, version)`). Mesuré sur `code-cortex.rkyv` chargée, une
  version qui remplace un nom dans `ecrire_nommees` de `vers_takalaya.py` (113 573 octets) : `render_source` du fichier **0,9 ms**, `render_node` de la
  fonction **0,86 ms**. Le rendu de takalaya ne fait donc pas les 2 s par séquence de G1b (470 s / 233) : le coût est côté Cortex (l'analyse `ast`
  du fichier entier après chaque opération, à vérifier par G1b).
- **La provenance des liens de profil** (G5) : la provenance n'existe que pour un composé ; une table par lien dans l'archive = au prochain
  changement de format (ou l'ingestion écrit ces valeurs en événements).
- **Une 15ᵉ colonne « parent de place » dans `node_lines`** (C0) : changerait la forme lue par Cortex ; remplacée par l'appel D174.
- `links_top` n'a pas de `version=` sur `Archive` ; `name_uses` / `unread_names` / `spectrum_scores` / `reachers` / `relation_values` ne sont pas sur
  `Archives` (plusieurs bases) : seul `source_of` et `callers` (D160, par délégation) y sont.
- `unread_names` compte les noms jetables (`_`) comme jamais lus : sur `code-cortex`, une part des 554 (`main` : `_` ×2) ; le filtre est à Cortex.
- Le branchement côté Cortex (§3) : hors commande.

## 5. Journal

- 01 h 20 : lecture de `CLAUDE.md`, `PLAN-TUTEUR.md`, SPECS parties 24 à 27, roadmap pas 22 à 25, le rapport D155–D159, les treize sections « À
  takalaya ». Vérification sur les bases (module de test d'avant) : `callers(cle, appelle)` = 0 pour 226 sources ; `source(f)` = `None` ;
  `python:natifs` = 159 / 159.
- 01 h 40 à 02 h 05 : `tutors.rs`, les façades, les versions ; T11.93 à T11.101 ; deux corrections en route : `callers` d'une version gardait un
  appel retiré (le lien `appelle` d'un composé retiré reste) ; `version_write_key` différait entre deux essais égaux (l'octet de naissance d'une
  occurrence neuve, puis la règle « neuf = absent de la base », fausse dans le magasin dense) → D175 trouvé et corrigé (T11.103).
- 02 h 10 : pont Python, `test_lectures_tuteurs` (22 / 22), clippy 0 ; commit `804c30a`.
- 02 h 20 : T11.102 sur `code-cortex.rkyv` et `2wiki-contextes.rkyv` ; mesure de `render_node` ; module dist ; vérification des bases avec le dist
  (toutes ouvertes ; `2wiki-contextes` resauvée identique) ; mesure C0 sur `successions.rkyv` ; SPECS partie 28, roadmap pas 26 (commit `ec0ea39`).

## 6. Installation du module (NON faite)

Le module dist est construit : `takalaya/code/target/dist/libtakalaya.so` (sha256 `1d487d7468b9f5cd2f06a21a2eece5d468b173b466e08697bd92005c42af479c`).
Plusieurs agents lisent `poc/data/takalaya/` : rien n'est installé. Quand plus rien ne lit les bases, depuis `/home/zyx/Documents/Cortex` :

```
cp .venv/lib/python3.13/site-packages/takalaya.so .venv/lib/python3.13/site-packages/takalaya.so.avant-d160   # garder l'ancien
cp takalaya/code/target/dist/libtakalaya.so /tmp/takalaya.so.neuf && mv /tmp/takalaya.so.neuf .venv/lib/python3.13/site-packages/takalaya.so   # atomique
cd poc && ../.venv/bin/python -m pytest tests -q          # attendu : les mêmes verts qu'avant l'échange
../.venv/bin/python mesures/banc_extracteur.py …          # attendu : écrit juste 28 559
```

Ce qui change pour `poc/` : `callers` rend en plus les sources des liens comptés du rôle (D160) ; `version_node_lines` lève `FLAG_NEW` sur des
nœuds neufs qu'il oubliait (D175). Toutes les autres lectures sont neuves.

## 7. Les commits

- takalaya : `804c30a` (D160 à D175, le code, les tests Rust et Python) ; `ec0ea39` (SPECS partie 28, roadmap pas 26).
- Cortex : ce rapport et la section 8 de `docs/PLAN-TUTEUR.md` (une ligne par décision).
