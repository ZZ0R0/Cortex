# Chantier du code, monde B — étapes 1 à 4 (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement (la carte graphique servait à un autre entraînement ; aucun entraînement
lancé ici). Décisions de l'utilisateur suivies : `docs/PLAN-AGENT.md` §8.4. Le détail est dans `docs/PLAN-AGENT.md` §11 ; les décisions
de takalaya, D87 à D91, dans `takalaya/SPECS-A-CADRER.md` partie 14.

**Monde B, sur un cas** : pour ajouter `strict: bool = False` à `est_date` (`poc/ingestion/dates.py`), le modèle n'écrit pas la ligne de
texte ; il écrit des opérations sur des nœuds (« crée un `paramètre` dont le `nom` est `strict`, l'`annotation` `bool`, le `défaut`
`False` ; range-le en `paramètre#2` d'`est_date` ») dans une version de takalaya (une pile de changements posée sur le calque du fichier,
qu'on rend, teste, consolide ou jette), et **takalaya écrit le texte**.

## 1. Les chiffres bruts

### Étape 1 — la règle de rendu par type

Un **gabarit** est un texte rangé dans le calque d'un type de `schéma:python` (une règle-nœud de sorte `rendu`, réservé 39) qui dit
comment écrire un nœud de ce type depuis ses parties ; celui de `paramètre` est `{nom}[: {annotation}][={défaut}]` (plus `*`, `**`, `/`,
`*,`), celui d'`opération_binaire` déclare la priorité de chaque opérateur, ce qui donne `(1 + 2) * 3`. Les 73 gabarits sont des données
(`poc/code_python/schema.py`, `GABARITS`) ; le moteur de takalaya (`render.rs`) ne connaît aucun mot de Python.

- **(a) le sens** : les 186 fichiers (185 de `poc/` à 1 h, plus `test_takalaya.py`) écrits par les **seules règles** (aucun texte source)
  ont **le même arbre `ast` que l'original : 186 / 186**.
- **(a) le texte** : **127 / 186** identiques caractère pour caractère à `ast.unparse` du même fichier (un littéral s'écrit par son texte
  source, `"x"` reste `"x"`) ; les 59 autres ne diffèrent que dans des f-strings : les 74 lignes qui diffèrent contiennent toutes une
  f-string (deux f-strings collées écrites en une ; expressions intérieures écrites par les règles : `{sum((p for p in x))}`). Écarts par
  type (le plus petit nœud fautif écrit seul) : `chaîne_formatée` 861, `littéral` 66 (morceaux de f-strings), `valeur_formatée` 1.
- **(b)** lignes de l'original que le rendu par les règles ne redonne pas : **14 361 / 55 950 (25,7 %)** = 3 475 lignes vides (une ligne
  vide avant un `def` au lieu de deux) + 1 866 lignes de commentaire seul (aucun gabarit n'écrit les commentaires) + 9 020 lignes de code
  dont la mise en forme change (une instruction coupée réécrite sur une ligne, un commentaire de fin de ligne perdu, des parenthèses
  normalisées).
- **(c)** `est_date` par les seules opérations (aucun texte donné) : `def est_date(base: str, strict: bool=False) -> bool:` et
  `if strict:` / `    assert isinstance(base, str)` (un `si`, une `assertion`, un `appel` neuf, leurs `nom` renvoyés vers le paramètre et
  les natifs) : seules ces lignes changent ; **compile ; `tests/test_dates.py` 9 passed** ; la base ne voit rien pendant la version ;
  `rewind_version` → fichier identique ; `fold_into` → l'étendue du paramètre neuf est `strict: bool=False`, celle de l'appel
  `isinstance(base, str)` ; une version qui retire les deux ajouts rend le fichier d'origine.
- **Extensibilité** : un document JSON et un document XML écrits par les seuls gabarits de leur schéma (takalaya T11.30) :
  `{"nom": "cortex", "tailles": [12, 24]}`, `<body lang="fr">` / `  <p>` / `    Bonjour` / `  </p>` / `  <br/>` / `</body>`.
- Vitesse : 0,63 s pour les 186 fichiers (1,8 µs par nœud).
- takalaya : `cargo test` **173 verts** (après deux rebases sur les commits du plan 1 d'optimisation, D92–D96), 11 ignorés ; clippy 0 avec
  et sans `--features python` ; `test_takalaya.py` 11/11 ; perf en alternance avec fd18fb8 (3 passes, médianes, charge 15–40 d'un autre
  agent) : T1.18 −2 %, T2.19 +7 %, T8.19 −4 %, T10.9 +0,3 %, T1.21 +1 / +6 %, T8.23 −5 à +2 % : dans le bruit.
- Cortex : `pytest -k code_python` **52 verts** ; `vers_v3.py` refait (195 fichiers) : aller-retour 195 / 195, portée 0 désaccord sur
  121 271 occurrences, **300 / 300** questions.

### Étape 2 — le jeu de modifications en opérations

Chaque fichier modifié est analysé avant et après ; `differences.py` apparie les nœuds (à la GumTree : calques par nom qualifié,
sous-arbres identiques, parents par descendants appariés, enfants par rôle), puis écrit les opérations (`créer`, `créer_calque`,
`renommer`, `remplacer`, `lier`, `délier`, `attribut`, `texte`), les rejoue dans une version, et compare au texte d'après octet pour octet.
Trois niveaux : **par les seules règles** ; **avec les textes des nœuds neufs** (le haut d'un morceau neuf mal écrit par la règle porte
son texte d'après, lignes vides et commentaire de fin de ligne compris) ; **avec mise en forme** (le plus petit nœud existant qui contient
le premier écart reçoit son texte d'après, jusqu'au fichier entier).

- **git** (100 commits de Cortex, 331 fichiers modifiés) : **331 / 331 octet pour octet**, 100 / 100 commits ; seules règles 23, textes des
  nœuds neufs 114, mise en forme 194 ; opérations par commit : médiane 720, moyenne 1 212, max 9 318 (les commits ajoutent 993 fonctions :
  chaque nœud neuf est un `créer`) ; créer 92 115, lier 17 398, délier 7 678, remplacer 1 620, créer_calque 1 523, texte 433, renommer
  380, attribut 10 ; textes donnés 6,0 Mo / 10,9 Mo (dont 4,3 Mo : 111 fichiers où le fichier entier a été donné). **Tests exécutables :
  84 commits ont des tests, ceux de 82 passent** à l'état du commit (`git archive`, sans `data/`).
- **CommitPackFT Python** (56 025 commits d'un fichier, 132 Mo, licence du jeu MIT, `poc/data/jeux/code/commitpackft/` + `MANIFEST.json`) :
  licences gardées mit 26 394, bsd-3-clause 9 827, apache-2.0 9 819, bsd-2-clause 2 975, isc 543, unlicense 389, cc0-1.0 205 (= 50 152) ;
  écartées agpl-3.0 4 380, lgpl-2.1 821, mpl-2.0 528, artistic-2.0 85, epl-1.0 31, inconnue 28 ; 12 004 commits qui créent, renomment ou
  vident le fichier écartés. Sur 38 148 fichiers : 3 054 non analysables (Python 2), 363 erreurs, **34 731 / 35 094 analysables rejoués
  octet pour octet (99,0 %)**, dont **14 609 par les seules règles (41,6 %)**, 6 052 avec textes des nœuds neufs, 14 070 avec mise en
  forme ; opérations par commit médiane 10, moyenne 23, max 427 ; textes 17,4 / 32,1 Mo (7,9 Mo : 8 502 fichiers entiers) ; 157 s sur 20
  processus. Tests exécutables : aucun (un fichier sans dépôt).

Exemple réel (CommitPackFT, `capybaralet/fuel`, MIT, `setup.py`, « Add fuel-download to installed scripts ») : `scripts=['bin/fuel-convert']`
→ `scripts=['bin/fuel-convert', 'bin/fuel-download']`, rejoué par les seules règles :

    <op> créer $1 littéral dans=#1931 texte='bin/fuel-download' sorte=str </op>
    <op> créer $2 liste dans=#1931 élément#1:#2134 élément#2:$1 contexte=lecture </op>
    <op> remplacer #2136 $2 </op>

### Étape 3 — ce que le modèle lit et écrit

`convention.py` : la vue d'un nœud (lue sur la vraie base) et les opérations `<op> … </op>`, exécutées par `ExecuteurTexte`, qui rend
`ok $3 = #50123` ou `erreur : …` (comme `requetes.py`). Vue d'`est_date` :

    #3742 fonction est_date « def est_date(base: str) -> bool: » [dates.py:162-165]
      nom: #3745 nom « est_date »
      paramètre#1: #3750 paramètre « base: str »
        nom: #3747 nom « base »
        annotation: #3749 nom « str »
      retour: #3752 nom « bool »
      corps#1: #3756 instruction_expression « """« d:1899-12-06 » est une date ; « d:ream » (le groupe D:… »
      corps#2: #3768 renvoi « return FORME_DATE.fullmatch(base) is not None »
      appelé par : #6353 l. 396 dans <listcomp> ; #7769 l. 501 dans <genexpr>@32466 ; #9067 l. 610 dans <listcomp>
      lit : str #2103 (natif) ; bool #2107 (natif) ; FORME_DATE #2175 (variable)

**Preuve** : chaque modification rejouée s'écrit en texte, se relit à l'identique et se rejoue par l'exécuteur en texte jusqu'au texte
d'après : **git 331 / 331, CommitPackFT 34 731 / 34 731**.

### Étape 4 — les exécuteurs qui écrivent des faits

Les faits sont des composés de `schéma:exécution` (données) rangés dans le calque d'une `tâche`, écrits dans la version de la tâche, avec
exécuteur, numéro de version et empreinte des textes rendus ; chaque sorte a sa règle de rendu : un fait relu s'écrit
`tests/test_apercu.py::test_echantillon_a_graine_fixe : réussi (pytest, version 0)` ou `re.Pattern à l'appel PARENTHESE_FINALE.sub("",
texte) (trace, version 0)`.

- Instantané de `poc/` (base V3 de 481 125 ids) ; suite de tests tracée (`sys.monitoring`) : `1 failed, 449 passed, 22 skipped` en 48 s
  → 472 `résultat_de_test`, 18 845 `type_observé` (19 967 sites exécutés, 18 913 appariés à l'étendue exacte d'un `appel`), 1 556
  `type_déduit` par les règles statiques.
- **Appels non résolus `objet.méthode(…)` du code (hors tests) : 9 948 ; typés par la trace 5 171 (52,0 %), par les règles 1 498 (15,1 %),
  par l'une ou l'autre 5 740 (57,7 %)** ; tests : 1 482 ; trace 1 379 (93,0 %), règles 58. **Accord** quand les deux typent : 980 / 985.
- **Invalidation** : la version ajoute `strict=False` à `est_date` ; le type relevé sur `FORME_DATE.fullmatch(base)` (`re.Pattern`) est
  retiré (18 845 → 18 844) ; `test_dates.py` relancé sur cette version écrit 9 faits « réussi » d'empreinte `542d3bf9…` (le reste
  `fd78ff9d…`) ; `rewind_version` rétablit le type et retire les 9 ; `fold_into` garde 20 873 faits dans la base.

## 2. Les décisions (avec leur cas)

- **D87** — une dixième sorte de règle, `rendu` (réservé 39 ; le premier mot d'une base neuve reçoit 40) : `règle{sorte: rendu, pour:
  «gabarit», dans: T}` ; un gabarit par type (le plus proche ancêtre gagne) ; vérifié à l'écriture (`BadTemplate` pour `{valuer}` dans
  `renvoi`, `TemplateTaken` pour un second gabarit). Pourquoi une sorte de règle : la règle-nœud (D79) a déjà id, compte, lecture dans une
  version, héritage, copie déterministe.
- **D88** — le langage des gabarits : parties, listes, blocs indentés, groupes `[…]`, conditions `{?…}{:}{;}`, priorités et parenthèses
  (la règle d'`ast.unparse`), modes (`elif`, indice), voisins (`/` et `*,` des paramètres). Choix d'écriture `🔸` : `ast.unparse`
  (`strict: bool=False`) plutôt que PEP 8 (`strict: bool = False`) — à trancher, une donnée.
- **D89** — un nœud existant garde son texte ; un neuf est écrit par sa règle ; un modifié est réécrit au plus près (texte source recopié
  entre les ancres). Exemple : `est_date` + `paramètre#2` → seule la ligne du `def` change.
- **D90** — `fold_into` donne une étendue à chaque nœud écrit (le neuf aussi) : une seconde version modifie un nœud né dans la première.
- **D91** — `version_create_calque` (fonction neuve, nommée à `fold_into`), `version_occurrence_in` (octet de naissance négatif : deux
  `x` neufs = deux nœuds), `version_retire`, `version_compound_count`, `version_parts`.
- Cortex : les ops en texte en français (verbes du jeu), résultats `ok …` / `erreur : …` ; faits dans `schéma:exécution` (pas de nouveau
  réservé) ; invalidation par le calque du site.

## 3. Découvertes et erreurs trouvées

- **Les projections polluent les parties d'un calque** : un calque partie d'un composé reçoit `calque →rôle→ tête` (une lambda en valeur
  d'une affectation a `valeur→ affectation`) ; le rendu écrivait `lambda partie: affectation` : 94 fichiers sur 185 changeaient de sens.
  Corrigé : le rendu saute les liens vers un type du schéma.
- **300 / 300 devenu 280 / 300** : le dépôt change pendant le travail (d'autres agents) ; questions et analyse dataient d'heures
  différentes. Refaites ensemble : 300 / 300.
- **Le traceur ne voyait pas les receveurs** (98 appels typés au lieu de 5 171) : Python 3.13 appelle `x.split()` sans lier la méthode ;
  le receveur est le premier argument. Corrigé.
- **`pathlib.Path` s'appelle `pathlib._local.PosixPath` en 3.13** : la règle statique corrigée (accord 944 → 980 / 985).
- Rendu : une partie existante sous un parent neuf perdait son saut de ligne (`…)assert …`) ; un texte donné sans blancs de tête aussi
  (`est_anneeassert`). Corrigés dans `render.rs`.
- `vers_v3.py` sur CommitPackFT : `from . import *` dans le fichier importé (lien réflexif, D13) et `import *` d'un module externe : corrigés.
- Une session parallèle a écrit en même temps que moi dans `schema.rs` (deux `check_template_rule`) ; fusionné, une seule gardée.
- Un commentaire de fin de ligne est hors de l'étendue de son nœud (dans le texte du parent) ; quand il suit la dernière instruction d'une
  fonction, il est dans le texte du fichier : d'où les fichiers entiers donnés.

## 4. Ce qui reste avant d'entraîner le modèle

1. Trancher le style des gabarits (unparse ou PEP 8) — une donnée.
2. Les commentaires et lignes vides : aucun gabarit ne les écrit ; c'est l'écart entre 41,6 % (seules règles) et 99,0 % (avec textes) sur
   CommitPackFT. Piste : l'analyseur range les commentaires parmi les instructions du bloc.
3. Mettre en forme l'entrée du modèle (message du commit + vue des nœuds concernés) et la sortie (opérations sans texte), et la mesure
   (part des modifications dont les tests passent).
4. Les 363 erreurs de CommitPackFT ; le `dans→` d'une fonction déplacée ; la portée des variables neuves ; l'invalidation par dépendance
   (une fonction appelée qui change n'invalide pas les types relevés chez ses appelants).

## 5. Commits

- takalaya `aff246e` — pas 13 (D87 à D91) : le rendu par les règles ; `8dce25b` — `version_compound_count`, `version_parts`, deux défauts de
  rendu ; `96fd03e` — ligne vide avant la partie 15.
- Cortex `065af4d` — étape 1 (gabarits, `rendu_regles.py`) ; `e1dab39` — ce rapport (première version) ; `2baf8c1` — étapes 2 et 3
  (`differences.py`, `jeu_operations.py`, `convention.py`) ; `fe81cfb` — étape 4 (`executeurs.py`, `traceur_types.py`) et PLAN-AGENT §11 ;
  le commit de cette version du rapport.
