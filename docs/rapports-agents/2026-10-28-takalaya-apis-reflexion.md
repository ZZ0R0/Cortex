# takalaya : les APIs qui manquent à l'environnement de réflexion récursive (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §6 (plan 3) et §10.10 (les APIs consignées par l'agent de l'environnement) ; le rapport de cet agent :
`docs/rapports-agents/2026-10-28-plan3-environnement-recursif.md` §2.6. Code : takalaya, arbre de travail `/home/zyx/Documents/takalaya-api`
(branche `api`, rebasée sur `main` avant chaque push vers `main`). Décisions : `takalaya/SPECS-A-CADRER.md` partie 17 (D109 et
suivantes) ; tests Rust : `takalaya/code/tests/reflexion.rs` (T11.50 et suivants) ; pont Python : `takalaya/code/src/python.rs`, test
`test_reflexion` de `code/tests/python/test_takalaya.py`. Les défauts de RENDU (parenthèses d'un générateur, lien ajouté à un composé non
rendu) sont confiés à un autre agent : pas touchés ici.

Le cas qui sert d'exemple : la tâche « ajouter à `double` un paramètre `strict` et passer `strict=False` à chacun de ses appelants » ;
`quadruple` contient `return double(double(x))` ; chaque appel est une sous-tâche. L'environnement ouvre deux versions par tâche : la
**version du code** (posée sur le calque du projet ; un essai = son étape ouverte, `essayer` = `commit_version`, `rembobiner` =
`rewind_version`) et la **version de la tâche** (posée sur `réflexion:tâches` ; elle reçoit les faits : but, retours, résultats).

## 1. Les chiffres bruts

- Pas 1 (D109 à D111, takalaya `c189030`) : `cargo test` 179 verts, 0 échec, 16 ignorés (les tests de performance) ; clippy 0 avec et
  sans `--features python` ; `test_takalaya.py` 14/14 (dont `test_reflexion`). Aucun chemin existant modifié (fonctions ajoutées
  seulement) : pas de mesure de performance pour ce pas.
- Pas 2 (D114, D115, takalaya `6d9d00b`) : `cargo test` 181 verts, 16 ignorés ; clippy 0 / 0 ; `test_takalaya.py` 14/14. Un test
  existant adapté (T11.27b : il posait dans une version un lien `statut` sur une recette, que seules les étapes acceptent ; D114 le
  refuse, le test le pose sur une étape et vérifie le refus sur la recette). Cortex `poc/tests -k "code_python or reflexion"` sur `poc/`
  au commit HEAD (`git archive`, greffon pytest qui charge mon `.so`) : 81 verts avec mon `.so`, 82 avec l'original — les deux échecs sont
  `test_pytest_sur_les_textes_rendus` (échoue aussi avec l'original dans la copie extraite) et `test_le_module_v3_ne_remplace_pas_l_ancien`
  (il vérifie le chemin du `.so` : artefact du greffon).
- Pas 3 (D112, D113, D116, takalaya `ede3324`) : `cargo test` 184 verts, 16 ignorés ; clippy 0 / 0 ; `test_takalaya.py` 14/14 ; Cortex
  `-k "code_python or reflexion or pilote"` sur `poc/` au commit HEAD : 91 verts, les deux mêmes échecs qu'avec l'original.
- **D112 sur l'environnement réel** (60 tâches paramètre et renommage, instantané `ae2d2a56aee0`, 490 042 ids) : ids propres sans
  rechargement, **60 / 60 trajectoires identiques** à celles des tâches jouées seules ; ids de la base sans rechargement, 1 / 60. Temps,
  les deux modes en alternance tâche par tâche dans le même processus : **36,9 s → 14,5 s pour les 60 tâches (÷ 2,5)** ; médianes :
  rechargement 0,356 s, tâche avec rechargement 0,213 s, tâche sans rechargement 0,192 s (charge de la machine 12 à 37).
- Fin (takalaya `4a0d05f`, rebasé sur le pas 16 d'un autre agent, D117 à D120) : `cargo test` 186 verts, 0 échec, 17 ignorés ; clippy
  0 avec et sans `--features python` ; `test_takalaya.py` 14/14. **Performance, en alternance avec `8176ef2`** (charge 30 à 73) : T8.19
  nuit, cinq passes, médianes 893 ms contre 921 ms (après un chemin court : la table de traduction de la consolidation n'est lue que si
  elle n'est pas vide — avant ce chemin, 1 007 ms contre 888 ms) ; MOY.3 nuit, quatre passes dont deux dans l'ordre inverse, 38,0 / 44,7
  / 33,9 / 39,0 s contre 36,1 / 38,1 / 37,1 / 64,1 s (dans le bruit, l'écart suit l'ordre de passage) ; T8.7 (pli) et T11.34
  (`occurrence_in`) dans le bruit ; même empreinte de la base après MOY.3 des deux côtés (`2d7cd2ee1789a6f3`).
- **D116** : `exits` 4,3 µs par nœud contre 15,1 µs pour le même calcul en Python (×3,5), 0,17 ms contre 0,65 ms pour un nœud de 2 048
  occurrences.

## 2. Ce qui est fait, API par API (le nom exact côté Python)

### 2.1 Lire un nœud à travers une version (D109) — demande 1

Ce qui manquait : `links_typed(double)` lit la base ; le lien `double →paramètre#2→ p` écrit dans la version n'y est pas, et aucune
lecture de version ne rendait les liens comptés d'un nœud. L'environnement gardait chaque lien ajouté ou retiré (`Etape.liens` dans
`poc/reflexion/environnement.py`) et le type et le calque de chaque nœud neuf (`Neuf`).

Ajouté (toutes lisent le pli de la version, comme `version_parts`) :
- `m.version_links_typed(v, n)` → `[(rôle, cible, compte)]`, trié comme `links_typed` (compte décroissant, puis rôle, cible) ; un lien
  délié (compte 0) n'est pas rendu ;
- `m.version_links_in_family(v, n, famille, rôle)` → `[(cible, compte)]` ; `m.version_sources_in_family(v, cible, famille, rôle)` →
  `[sources]` (les lecteurs d'un symbole, occurrences neuves comprises) ;
- `m.version_head(v, n)`, `m.version_is_compound(v, n)`, `m.version_exists(v, n)` ;
- `m.version_calque_parent(v, n)`, `m.version_calque_path(v, n)`, `m.version_calque_type(v, n)`, `m.version_is_calque(v, n)` ;
- `m.version_name(v, n)` : le nom donné à `version_create_calque` (la base ne le connaît qu'après `fold_into`), sinon le nom de la base.

Exemple vérifié (T11.50) : la version crée `triple` dans `b.py`, la lie en `corps#3`, délie `double` de `corps#1` :
`version_links_typed(v, b.py)` contient `(corps#3, triple, 1)` et plus `(corps#1, double, 1)` ; `version_calque_path(v, triple) =
[triple, b.py]` ; sur la base, `calque_path(triple) = [triple]`, `calque_type(triple)` rien.

### 2.2 Le parent de structure (D110) — demande 2

`m.structure_parent(n)` (la base) et `m.structure_parent(n, v)` (à travers la version `v`) → `(parent, rôle)` ou `None`. Le parent est
lu dans la table entrante de `n` : un composé vivant qui a `n` en partie (hors tête, ancrage `dans`, `octet`), ou le calque où `n` est
rangé s'il le vise par un lien compté (`corps#k`, `paramètre#k`). Un renvoi (`référence`, `appelle`) part d'une occurrence, pas du calque
de sa cible : il n'est pas pris pour un parent. S'il y a plusieurs candidats, celui dont l'étendue englobe le nœud au plus près. Un mot
(ni composé ni calque) n'a pas de parent.

Exemple vérifié (T11.51), `return double(double(x))` : l'appel intérieur → (appel extérieur, `argument#1`) ; l'appel extérieur →
(`return`, `valeur`) ; le `return` → (`quadruple`, `corps#1`) ; le paramètre `x` (visé par la lecture de `x` en `référence`) →
(`quadruple`, `paramètre#1`) ; `quadruple` → (`b.py`, `corps#2`) ; le mot `x` → `None`. Dans la version, l'appel intérieur remplacé par
`double(y)` : l'appel neuf → (appel extérieur reconstruit, `argument#1`) ; l'ancien appel → `None`. Ce que ça remplace côté Cortex :
`Monde.parent` (l'index construit fichier par fichier, ≈ 20 s pour `poc/`, et faux pour un nœud neuf).

### 2.3 Revenir à une étape gardée (D111) — demande 3

`m.version_step_count(v)` → le nombre d'étapes gardées ; `m.rewind_to(v, k)` jette tout ce qui a été écrit après l'étape `k` (les étapes
gardées au-delà et l'étape ouverte) ; `k` au-delà des étapes gardées lève `TakalayaError` (« la version … n'a que … étapes gardées »).
Usage : `k = m.version_step_count(v)` à l'ouverture d'une sous-tâche, `m.rewind_to(v, k)` à son échec. Exemple vérifié (T11.52) : trois
étapes gardées et une écriture ouverte, `rewind_to(v, 1)` rend le texte de l'étape 1 ; la fonction créée à l'étape 3 ne se résout plus.

### 2.4 Les ids d'une version jetée (D112) — demande 4

Le défaut, mesuré : sans rechargement de la base, la même tâche jouée après une autre crée `$1 = #490406` au lieu de `$1 = #490159` (la
fenêtre change). Rendre les ids d'une version jetée casserait un invariant : pendant la tâche, la base reçoit aussi des ids (chaque mot
neuf que l'environnement interne pour un fait, chaque nombre d'octet de naissance d'une occurrence neuve) ; remettre le compteur en
arrière donnerait leurs ids à d'autres nœuds. Décidé : **un espace d'ids propre à la version**, renuméroté à `fold_into`.

- `m.open_version(calque, own_ids=True)` : les nœuds neufs de la version prennent leurs ids dans une plage à elle (2³¹ + place·2²⁴, 127
  places, 16 777 216 ids par version) ; la base n'en prête aucun. Sans `own_ids`, rien ne change (les nœuds gardent leur id après
  `fold_into` : `rendu_regles.py` et `vers_v3.py` relisent `m.span(parametre)` après le versement).
- Le numéro d'une version est désormais le plus petit libre : après `m.drop_version(1)`, l'ouverture suivante rend 1 (les fenêtres
  montrent « version du code 1 »). Toutes les versions sont concernées.
- `m.fold_into_ids(v)` → `(réunions, [(id de version, id de la base)])` : la table de renumérotation ; `m.fold_into(v)` rend les réunions
  comme avant. L'octet de naissance d'une occurrence neuve est renuméroté aussi (une occurrence versée reste distincte de toute autre).
- `m.version_has_own_ids(v)`. Dans une version, un id n'est jamais redonné (un nœud d'une étape jetée par `rewind_to` n'existe plus,
  `version_exists` rend faux) ; une version jetée rend sa place et ses ids à la suivante.

**Mesuré sur l'environnement réel** (copie de `poc/` au commit HEAD de Cortex, instantané `ae2d2a56aee0`, 490 042 ids, 60 tâches
paramètre et renommage sans pytest, script `mesure_ids.py` du dossier temporaire de la session) : (B) ids propres, les 60 tâches à la
suite sans rechargement : **60 / 60 trajectoires identiques** (action, retour, fenêtre, éléments, caractère pour caractère) à celles des
mêmes tâches jouées seules après un rechargement ; (C) témoin, versions ordinaires sans rechargement : 1 / 60. Le rechargement que B
supprime : en alternance tâche par tâche (script `mesure_temps.py`), 36,9 s → 14,5 s pour les 60 tâches, ÷ 2,5 (médianes : rechargement
0,356 s, tâche 0,213 s avec rechargement, 0,192 s sans).
Verdicts égaux dans les trois modes (52 / 60 « fait » ; les 8 autres demandent pytest, que ces passes ne lancent pas).

Ce que l'environnement de Cortex doit changer pour en profiter : `Journal` et `Environnement` ouvrent leurs versions avec
`own_ids=True`, et `Monde.recharger` n'est plus appelé avant chaque tâche.

### 2.5 Une version posée sur une version (D113) — demande 5

Décidé : **pas nécessaire**. La raison, sur le cas : la racine et ses sous-tâches modifient le même code l'une après l'autre (la tâche
parente attend sa sous-tâche) ; verser une version fille dans sa mère revient à garder les étapes écrites au-dessus du repère pris à
l'ouverture, et la jeter revient à `m.rewind_to(v, repère)` (D111). Le même résultat sans pli à deux étages, sans double point d'attache,
sans recopie au versement. Posée sur deux calques : non plus — la version de la tâche n'est jamais rembobinée (le fait « le contrôle a
échoué sur #446043 » doit survivre au retour arrière de l'essai fautif). Ce que ça retire à l'environnement : la discipline « essai vide
pour ouvrir ou rendre » ; à l'ouverture d'une sous-tâche : `m.commit_version(v)` puis `k = m.version_step_count(v)`, à son échec
`m.rewind_to(v, k)`. Vérifié (T11.56) : racine (étape 1), sous-tâche 1 (étape 2), sous-tâche 2 (étapes 3 et 4) en échec :
`rewind_to(v, 2)` rend exactement le texte d'après la sous-tâche 1.

### 2.6 Les règles vérifiées sur un lien (D114) — demande 6

Ce qui manquait : `lier #appel corps#1 #return` rendait `ok` ; seules les parties d'un composé neuf étaient vérifiées. Le point à régler :
séparer un lien de structure (`corps#k`, `mot_clé#k`, `paramètre#k`) d'un renvoi (`référence`, `appelle`, `hérite`), sans que takalaya
connaisse ces noms. Le critère retenu est dans les données : un rôle de structure est la cible d'au moins une règle `accepte` ou
`ordonné` (« `appel` accepte `mot_clé` ») ; un renvoi n'est la cible d'aucune (l'analyseur ne déclare de règle que pour les rôles de
sorte « structure », `code_python/schema.py`).

Ce qui est vérifié, à travers la version, par `m.version_accumulate` et `m.version_set` (compte positif ; délier ne se vérifie pas) : la
cible du bon type (`vers`) pour tout rôle ; pour un rôle de structure, comme pour une partie du type de la source : non accepté
(`RoleNotAccepted`), ordonné sans rang (`RankRequired`), borne haute (`TooMany`), propre à un autre type. Un rôle hors du schéma de la
source (un lien `assoc`) et un renvoi passent comme avant. Un refus lève `TakalayaError` et n'écrit rien. Exemple vérifié (T11.54) :
`double →paramètre#2→ p` passe ; `double →paramètre→ p` : « le type … demande un rang » ; `double →paramètre#2→ return` : « la cible …
n'a pas le type attendu » ; `appel →corps#1→ return` : « le type … n'accepte pas le rôle … » ; un second `appel →fonction→` : « … 1 fois au
plus (2 écrites) » ; `lecture →référence→ paramètre` passe.

Décidé : la base (`accumulate`) n'est pas vérifiée. Raison : elle est écrite par l'analyseur (aller-retour 181/181) à 150 000
opérations par seconde ; c'est le modèle qui écrit dans une version. Complété ensuite par un autre agent (takalaya D120, pas 16) : un
lien d'un rôle de structure posé sur un COMPOSÉ (`appel →mot_clé#1→ argument_nommé`) est refusé (`PartOfACompound` : « créer le composé
neuf, puis remplacer ») ; et la borne haute ne compte plus les projections (D44).

### 2.7 Un fait d'un autre schéma dans un calque (D115) — demande 7

Les deux voies : (a) adopter le rôle dans un second schéma — un nœud aurait deux `dans`, ce que l'arbre des calques interdit ; (b)
importer un schéma — choisi. `m.import_schema(schéma_réflexion, schéma_exécution)` pose l'arête `importe→` de la portée (D65) : un
calque de réflexion emploie alors les rôles d'exécution, les règles de ces rôles restent celles d'exécution, leurs noms se résolvent
depuis réflexion. L'import a un sens (exécution n'emploie pas les rôles de réflexion) et n'est pas transitif. Exemple vérifié (T11.55) :
avant l'import, `résultat_de_test{nom_du_test, verdict}` dans `tâche:1` lève « rôle … refusé dans le calque … » ; après, il passe et
`render_rules` écrit « test_double : ok » par le gabarit d'exécution, dans la base comme dans une version. Côté Cortex :
`TYPES_DE_FAITS["résultat_de_test"]` et les rôles redéclarés dans `SchemaReflexion` peuvent être remplacés par
`m.import_schema(self.schema, schéma_exécution)`.

### 2.8 Les sorties d'un nœud en un appel (D116) — demande ajoutée (le pilote du plan 4, découverte 1)

Le besoin : à chaque pas, le pilote présente au réseau les relations qu'un nœud peut vraiment suivre (`Disponibles.calculer`,
`poc/pilote/etat.py` : ~4 ms par nœud en Python sur `2wiki-tout`). Ajouté : **`m.exits(n, version=None, limit=None)`** (la base, ou à
travers la version `version`) et **`Archive.exits(n, limit=None)`** (l'archive mappée, sans charger) → `(liens, événements)` :
- `liens = [(rôle, cibles, compte)]` : chaque rôle de lien compté du nœud, le nombre de cibles vivantes et la somme des comptes (la
  projection des événements, D44, y figure : `army →agent→ build 4`) ;
- `événements = [(tête, rôle, autre_rôle, composés, compte)]` : les composés vivants de cette tête où le nœud tient `rôle` et une autre
  partie `autre_rôle` (`(build, agent, patient, 2, 4)` : army est l'agent de deux `build` qui ont un patient, comptes 3 + 1) ; l'ancrage
  `dans` et l'`octet` ne sont pas des sorties ;
- `limit` : au plus les `limit` premiers composés par id (la borne `OCCURRENCES_MAX` du pilote).
takalaya rend la matière ; quelle sortie est quelle relation (`(direct, patient, agent)` = `director` vu depuis le film) reste la table de
Cortex. Ce que `Disponibles._faits` ferait avec : un appel `exits(s, limit=OCCURRENCES_MAX)` par sujet étendu, puis sa table
`liens` / `tetes` appliquée aux clés rendues (au lieu de `links` par rôle, `occurrences_all`, `head`, `parts`, `compound_count`).

Vérifié : T11.57, égalité nœud par nœud avec le calcul naïf qui lit chaque composé de la base un par un (sans le miroir), sur la base, à
travers une version (faits ajoutés et retirés, liens ajoutés et retirés) et dans l'archive ; Python `test_reflexion`. **Le coût**
(script `mesure_exits.py`, base de prose de la forme de 2Wiki : 20 000 personnes, 110 000 événements, liens `assoc`, `alias`, `dans` ;
égalité vérifiée sur 2 500 nœuds tirés) : le même calcul écrit en Python avec les lectures une par une du pont **15,1 µs par nœud,
`exits` 4,3 µs** (×3,5) ; un lieu chargé de 2 048 occurrences (bornées à 400) : 0,65 ms contre 0,17 ms. Non mesurable sur `2wiki-tout` :
la base est au format d'avant la V3, que ce module ne lit pas (bascule non faite) ; les ~4 ms de Cortex comprennent aussi
l'extension aux graphies (`alias`) et la table des 28 relations, qui restent côté Cortex.

### 2.9 Les noms côté Python, en résumé (pour l'agent qui les emploiera)

Ce qui précède les explique ; voici la liste, par demande. Toutes sur `m` = `tk.Takalaya` (le module chargé par son chemin), sauf
`Archive.exits`.
- Demande 1 (D109) : `version_links_typed(v, n)`, `version_links_in_family(v, n, famille, rôle)`, `version_sources_in_family(v, cible,
  famille, rôle)`, `version_head(v, n)`, `version_is_compound(v, n)`, `version_exists(v, n)`, `version_calque_parent(v, n)`,
  `version_calque_path(v, n)`, `version_calque_type(v, n)`, `version_is_calque(v, n)`, `version_name(v, n)`.
- Demande 2 (D110) : `structure_parent(n)` ; `structure_parent(n, v)` à travers une version → `(parent, rôle)` ou `None`.
- Demande 3 (D111) : `version_step_count(v)`, `rewind_to(v, k)`.
- Demande 4 (D112) : `open_version(calque, own_ids=True)`, `fold_into_ids(v)` → `(réunions, [(id de version, id de la base)])`,
  `version_has_own_ids(v)` ; le numéro d'une version jetée est redonné.
- Demande 5 (D113) : rien de neuf — `commit_version`, `version_step_count`, `rewind_to`.
- Demande 6 (D114) : rien de neuf à appeler — `version_accumulate` et `version_set` (compte positif) lèvent `TakalayaError` quand un lien
  viole une règle du schéma.
- Demande 7 (D115) : `import_schema(schéma, schéma_importé)`.
- Demande ajoutée (D116) : `exits(n, version=None, limit=None)` et `Archive.exits(n, limit=None)` → `(liens, événements)`.

## 3. Ce qui reste

1. **Côté Cortex (pas fait ici : ce chantier ne touche que takalaya)** — l'environnement (`poc/reflexion/`) peut retirer ses
   contournements : `Etape.liens` et `Neuf` (→ `version_links_typed`, `version_calque_type`, `version_calque_path`, `version_name`) ;
   `Monde.parent` et `indexer_les_parents` (→ `structure_parent(n, v)`) ; la discipline « essai vide » (→ `version_step_count` +
   `rewind_to`) ; `Monde.recharger` avant chaque tâche (→ `open_version(…, own_ids=True)` pour les deux versions) ; les rôles et le gabarit
   de `résultat_de_test` redéclarés (→ `import_schema(schéma:réflexion, schéma:exécution)`). Le pilote (`poc/pilote/etat.py`) peut
   calculer `Disponibles` sur `exits`. Ces changements demandent le `.so` de la branche dans `poc/data/code_python/v3/` (non remplacé ici :
   un autre agent s'en sert) ; `exits` côté pilote demande en plus la bascule V3 des bases de prose.
2. **Les défauts de rendu** (la parenthèse d'un générateur) : confiés à l'autre agent ; le lien de structure sur un composé est réglé par
   son D120 (refusé).
3. **D114 sur la base** : non vérifié par choix (coût sur l'ingestion) ; à reprendre si le modèle écrit un jour directement dans la base.
4. **Les règles d'attributs de `schéma:python` viennent du code analysé** (constat de l'agent du plan 3) : D114 refuse désormais aussi, dans
   une version, un lien d'attribut qu'aucun nœud de ce type ne portait dans le code analysé (comme la création le refusait déjà).

## 4. Commits

- takalaya `c189030` — D109 à D111, T11.50 à T11.52, `test_reflexion` (Python).
- takalaya `6d9d00b` — D114, D115, T11.54, T11.55, T11.27b adapté.
- takalaya `ede3324` — D112, D113, D116, T11.53, T11.56, T11.57.
- takalaya `4a0d05f` — le chemin court de la consolidation (la nuit au niveau d'avant), les mesures dans la spec, la roadmap 11 (pas 15).
- Cortex : ce rapport (`f296aa9`, `b009aba`, `15e48eb`, et le commit final).
