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

(en cours)

### 2.5 Une version posée sur une version (D113) — demande 5

(en cours)

### 2.6 Les règles vérifiées sur un lien (D114) — demande 6

(en cours)

### 2.7 Un fait d'un autre schéma dans un calque (D115) — demande 7

(en cours)

## 3. Ce qui reste

(en cours)

## 4. Commits

- takalaya `c189030` — D109 à D111, T11.50 à T11.52, `test_reflexion` (Python).
