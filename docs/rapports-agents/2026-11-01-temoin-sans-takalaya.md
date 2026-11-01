# Le témoin sans takalaya sur les vrais commits (1ᵉʳ novembre 2026) — rapport de l'agent, tenu au fil du travail

**De quoi on parle.** Le pilote (`docs/PLAN-REFLEXION.md` §12, `poc/pilote/code_*.py`) modifie du code en choisissant des actions dans
takalaya ; sur les commits réels de Cortex il fait 0 / 31 aujourd'hui. Le **témoin** est un petit modèle de langue ordinaire, qui ne voit
que du texte et ne touche jamais takalaya : il lit le message d'un commit et le fichier d'avant, et écrit la modification en texte. Il est
entraîné de zéro sur CommitPackFT (des commits de GitHub d'un seul fichier, avec leur message) et mesuré sur les mêmes commits de Cortex
que le pilote, avec le même juge. Si le pilote fait mieux que le témoin de même taille, l'écart est ce qu'apporte takalaya sur la partie
difficile du code (deviner une modification depuis un message, sans démonstration de la tâche).

Code : `poc/temoin/` ; tests `poc/tests/test_temoin_*.py` ; données `poc/data/jeux/temoin/` ; modèles `poc/data/modeles/temoin-*` ;
mesures `poc/data/mesures/temoin.*`. `poc/pilote/`, `poc/reflexion/`, `poc/code_python/`, `poc/intellect/`, `takalaya/` non modifiés
(`code_python.jeu_operations.paquets_git` et `intellect.interaction_modele.construire_reseau` sont importés, pas modifiés).

## 0. Protocole (le même pour le pilote et pour le témoin)

### 0.1 — La tâche

Un **commit de Cortex** = un sha du jeu `poc/data/jeux/code/modifications_git.jsonl` (100 commits). Ses **fichiers à modifier** = les
`.py` de statut `M` (présents avant et après) : 331 fichiers en tout, ceux de `poc/data/jeux/code/operations_git.jsonl`, lus par
`code_python.jeu_operations.paquets_git` (`git show parent:chemin` et `git show sha:chemin`).

- **Entrée** : la première ligne du message du commit (coupée à 200 caractères, comme `paquets_git`) + le texte d'AVANT de chacun de ses
  fichiers `M`, et la liste de ces fichiers (comme le but du pilote, « appliquer à X le commit « message » »). Jamais le texte d'après.
- **Sortie** : le texte de chacun de ces fichiers après modification. Les fichiers que le commit CRÉE (statut `A`) ne sont pas demandés :
  ni le témoin ni le pilote ne les écrivent ; leur absence est comptée dans le plafond (§0.3).
- Exemple réel : commit `dcff5a6`, message « Phase 3 : poc/ingestion/vers_takalaya.py (export, analyse spaCy par parts, …) + test ;
  Triplet.position dans l'extracteur », fichier à modifier `poc/cortex/extraction.py` (25 036 octets après) ; le commit crée aussi
  `poc/ingestion/vers_takalaya.py` et `poc/tests/test_ingestion.py`, que personne n'écrit.

### 0.2 — Les critères de réussite, du plus fort au plus faible

1. **pytest vert** (les 84 commits qui ont des tests) : dans une copie de `poc/` à l'état d'AVANT (`git archive <parent> poc`, sans
   `data/`), on pose les fichiers produits, puis les fichiers de test que nomme la commande pytest du commit (champ `tests[].commande`),
   pris à l'état d'APRÈS (ce sont le juge, pas la réponse) ; on lance cette commande avec `.venv/bin/python -m pytest -q -p
   no:cacheprovider`, délai 600 s ; vert = code de retour 0.
2. **commit à arbre identique** : chaque fichier produit compile (`ast.parse`, Python 3.13) et `ast.dump` du produit = `ast.dump` du texte
   d'après, pour TOUS les fichiers `M` du commit (`ast.dump` ignore lignes, colonnes et commentaires).
3. **fichier à arbre identique** : le même critère, compté par fichier (331 fichiers).
4. **mesure faible** : le fichier produit diffère du texte d'avant et compile.

Mesures d'accompagnement : part des sorties qui compilent ; **bon fichier** = le fichier produit diffère de l'avant (tous les fichiers
demandés doivent changer) ; **bonne fonction** = les lignes d'avant que la sortie change tombent dans au moins une des unités que la
référence change (unité = la fonction ou classe la plus intérieure qui contient la ligne, ou « module ») — et part des unités changées par
la sortie qui sont aussi changées par la référence ; longueur produite (jetons et octets de la modification).

Sur **CommitPackFT** (un fichier par commit, pas de dépôt, donc pas de tests) : critères 3 (= 2) et 4, sur le partage test.

### 0.3 — Les plafonds et les références basses

- **Plafond `M` seuls** : les vrais textes d'après des fichiers `M` posés par le même juge (critère 1) ; c'est le mieux qu'un modèle qui
  n'écrit que les fichiers `M` puisse faire. **Plafond du commit entier** : `git archive <sha> poc` (82 / 84, résumé du jeu).
- **Ne rien changer** : le texte d'avant rendu tel quel.
- **Copier le diff le plus proche** : sans modèle ; le commit de CommitPackFT train dont le message est le plus proche (cosinus TF-IDF
  des mots du message) ; ses éditions (§0.5) appliquées au fichier visé quand leur texte d'avant s'y trouve.

### 0.4 — Les partages

- **Cortex** : `poc/temoin/partage.py`, graine 20261101, publié dans `poc/data/jeux/code/partage-commits-20261101.json` : 50 dev, 50
  test, tirés séparément parmi les commits avec tests (84 → 42 / 42) et sans tests (16 → 8 / 8) ; chaque commit garde tous ses fichiers.
  Aucun commit de Cortex n'est vu à l'entraînement.
- **CommitPackFT** : pas de partage dans `operations_commitpackft.resume.json` ; tiré par dépôt (le premier nom du champ `repos`) avec la
  graine 20261101 : 5 % des dépôts en test, 2 % en dev (arrêt de l'entraînement), le reste en train ; liste dans
  `poc/data/jeux/temoin/partage-commitpackft-20261101.json`. Fichiers : ceux de `operations_commitpackft.jsonl` (38 148 à licence
  permissive, fichier ni créé ni renommé ni vidé) ; la mesure de test ne garde que ceux que Python 3.13 analyse.

### 0.5 — La forme de la sortie du témoin (choisie pour le favoriser)

**Pourquoi pas le fichier entier.** Un fichier `M` de Cortex fait en médiane 19 morceaux de 512 jetons (moyenne 29, max 90 ; le
tokeniseur du témoin, appris sur CommitPackFT, fait 2,2 octets par jeton sur le code de Cortex) : aucun petit modèle ne lit ni ne recopie
un tel fichier d'un bloc. Un fichier de CommitPackFT, lui, fait au plus 2 937 caractères avant (médiane 653).

**La forme retenue** (`poc/temoin/editions.py`) : le fichier d'avant est coupé en **morceaux** de lignes entières, au plus 512 jetons
chacun. Pour chaque morceau, le modèle lit `<chemin> chemin <msg> message <code> morceau <edit>` et écrit des **éditions**
`<old> lignes d'avant <new> lignes d'après </e>`, puis `<fin>` (un morceau à ne pas toucher : `<fin>` seul). Chaque édition est posée sur
le texte d'avant : son ancien est cherché au début d'une ligne à partir du début du morceau (puis de la fin de l'édition précédente du
même morceau), et remplacé. Le modèle n'a donc à recopier que les lignes qu'il change.

Exemple réel (CommitPackFT, `capybaralet/fuel`, `setup.py`, « Add fuel-download to installed scripts ») : un morceau ; sortie attendue
`<old>    scripts=['bin/fuel-convert'],\n<new>    scripts=['bin/fuel-convert', 'bin/fuel-download'],\n</e><fin>`.

**Les éditions de référence** sont tirées de `difflib` ligne à ligne ; une insertion pure prend la ligne d'au-dessus comme ancrage ; un
ancien qui apparaît plus tôt dans le morceau est allongé d'une ligne jusqu'à être trouvé à sa place. Vérifié : appliquées au texte d'avant,
elles redonnent le texte d'après **octet pour octet sur les 331 fichiers de Cortex et sur les 35 513 + 738 fichiers de CommitPackFT train
et dev** (0 référence inexacte).

**La fenêtre** : 2 048 jetons par morceau, lus + écrits : chemin ≤ 24, message ≤ 64, morceau ≤ 512, le reste (≥ 1 440) pour les éditions.
Le modèle d'interaction s'arrête à 1 024 positions ; avec 1 024, seuls 21 commits de Cortex sur 100 ont des éditions de référence qui
tiennent dans la fenêtre ; avec 2 048, 62 (fichiers : 137 → 268 sur 331). C'est **le plafond de la forme** : 38 commits de Cortex ont un
morceau dont les éditions dépassent 1 440 jetons (une fonction neuve de 200 lignes) ; aucun témoin de cette forme ne peut les réussir.

**L'entraînement** : chaque fichier de CommitPackFT train est coupé deux fois, en morceaux de 512 et de 160 jetons, pour que le modèle
voie aussi des morceaux à ne pas toucher (un fichier de CommitPackFT tient presque toujours en un morceau, un fichier de Cortex en fait
une vingtaine). Jeu (`poc/temoin/jeu.py`) : 110 830 exemples dont 35 813 sans édition, 28,9 M jetons dont 7,9 M d'éditions (la perte ne
porte que sur ceux-là) ; dev 2 320 exemples. Tokeniseur : BPE au niveau de l'octet de 4 096 jetons, la recette du modèle d'interaction,
appris sur CommitPackFT train seul (aucun texte de Cortex).

**Le message** : les messages de Cortex sont en français, ceux de CommitPackFT en anglais ; le témoin n'a jamais lu de français. C'est la
condition du pilote aussi (il n'a jamais vu de commit), mais le pilote, lui, n'apprend rien des mots du message.

## 1. Les chiffres bruts

**Le résultat** : sur les 100 commits de Cortex, **aucun témoin (0,41 M, 2,1 M, 33,6 M) ne réussit un seul commit**, quel que soit le
critère fort : pytest vert 0 / 42 au dev et 0 / 42 au test pour les trois tailles ; commit à arbre identique 0 / 50 et 0 / 50 ; fichier à
arbre identique 0 / 331, sauf un fichier au test pour le 33 M, que le modèle n'a pas touché (un commit qui ne change que des commentaires :
« ne rien changer » le réussit aussi). Le pilote fait 0 / 31 sur ses commits : **sur la partie difficile (deviner la modification depuis le
message), ni le témoin ni le pilote ne font mieux que « ne rien changer »** ; cette mesure ne sépare donc pas encore takalaya du texte.
Sur les 1 723 fichiers du test de CommitPackFT, la langue et la forme d'entraînement des témoins, ils écrivent la bonne modification à
l'octet près 6 (0,41 M), 14 (2,1 M) et 13 (33,6 M) fois, presque toutes des changements de numéro de version (§1.2) ; au critère « arbre
identique » ils font MOINS que « ne rien changer » (36, 34, 41 contre 53) : ils changent des fichiers dont le vrai commit ne touchait que
les commentaires.

**Déterminisme** : deux passes de génération complètes, sorties identiques fichier par fichier (texte produit et éditions écrites) :
172 / 172, 159 / 159 et 1 723 / 1 723 pour chacune des trois tailles.

**Ce que disent les colonnes.** « pytest vert » : les tests du commit passent (§0.2, 1). « commit arbre identique » : tous les fichiers du
commit ont l'arbre `ast` d'après. « fichier arbre identique » : par fichier. « texte identique » : le fichier produit est le texte d'après
à l'octet près. « faible » : le fichier a changé et compile. « bon fichier (changé) » : le fichier demandé a changé. « bonne fonction » :
au moins une des fonctions ou classes changées est aussi changée par le vrai commit. « unités justes / touchées » : sur toutes les unités
que le système a changées, combien le vrai commit change aussi. « jetons écrits » : la médiane par fichier et le total (un fichier de
Cortex fait une vingtaine de morceaux, chacun lu et répondu). « deux passes » : fichiers identiques entre deux générations.


**cortex-dev**

| système | paramètres | pytest vert | commit arbre identique | fichier arbre identique | texte identique | faible | compile | bon fichier (changé) | bonne fonction | unités justes / touchées | jetons écrits (méd., total) | deux passes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rien | — | 0 / 42 | 0 / 50 | 0 / 172 | 0 | 0 | 172 | 0 | 0 | 0 / 0 | 0, 0 | — |
| voisin | — | 0 / 42 | 0 / 50 | 0 / 172 | 0 | 13 | 172 | 13 | 5 | 5 / 13 | 0, 0 | — |
| temoin-04m | 0.41 M | 0 / 42 | 0 / 50 | 0 / 172 | 0 | 45 | 78 | 139 | 73 | 104 / 570 | 11112, 2745275 | 172 / 172 |
| temoin-2m | 2.11 M | 0 / 42 | 0 / 50 | 0 / 172 | 0 | 60 | 74 | 158 | 112 | 204 / 1004 | 11928, 3205524 | 172 / 172 |
| temoin-33m | 33.62 M | 0 / 42 | 0 / 50 | 0 / 172 | 0 | 67 | 79 | 160 | 90 | 159 / 925 | 6447, 1480886 | 172 / 172 |
| plafond-forme | — | 12 / 42 | 30 / 50 | 139 / 172 | 139 | 165 | 172 | 165 | 165 | 439 / 439 | 0, 0 | — |
| plafond | — | 24 / 42 | 50 / 50 | 172 / 172 | 172 | 172 | 172 | 172 | 172 | 469 / 469 | 0, 0 | — |

**cortex-test**

| système | paramètres | pytest vert | commit arbre identique | fichier arbre identique | texte identique | faible | compile | bon fichier (changé) | bonne fonction | unités justes / touchées | jetons écrits (méd., total) | deux passes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rien | — | 0 / 42 | 0 / 50 | 2 / 159 | 0 | 0 | 159 | 0 | 0 | 0 / 0 | 0, 0 | — |
| voisin | — | 0 / 42 | 0 / 50 | 2 / 159 | 0 | 12 | 159 | 12 | 7 | 7 / 12 | 0, 0 | — |
| temoin-04m | 0.41 M | 0 / 42 | 0 / 50 | 0 / 159 | 0 | 55 | 81 | 133 | 73 | 115 / 524 | 9739, 2390734 | 159 / 159 |
| temoin-2m | 2.11 M | 0 / 42 | 0 / 50 | 0 / 159 | 0 | 63 | 73 | 149 | 117 | 241 / 1005 | 13005, 2815988 | 159 / 159 |
| temoin-33m | 33.62 M | 0 / 42 | 0 / 50 | 1 / 159 | 0 | 68 | 75 | 152 | 95 | 175 / 903 | 6343, 1332531 | 159 / 159 |
| plafond-forme | — | 18 / 42 | 32 / 50 | 129 / 159 | 129 | 156 | 159 | 156 | 156 | 465 / 465 | 0, 0 | — |
| plafond | — | 30 / 42 | 50 / 50 | 159 / 159 | 159 | 159 | 159 | 159 | 159 | 487 / 487 | 0, 0 | — |

**commitpackft-test**

| système | paramètres | fichier arbre identique | texte identique | faible | compile | bon fichier (changé) | bonne fonction | unités justes / touchées | jetons écrits (méd., total) | deux passes |
|---|---|---|---|---|---|---|---|---|---|---|
| rien | — | 53 / 1723 | 0 | 0 | 1723 | 0 | 0 | 0 / 0 | 0, 0 | — |
| voisin | — | 56 / 1723 | 4 | 132 | 1704 | 151 | 106 | 110 / 156 | 0, 0 | — |
| temoin-04m | 0.41 M | 36 / 1723 | 6 | 623 | 1583 | 763 | 564 | 576 / 813 | 51, 702957 | 1723 / 1723 |
| temoin-2m | 2.11 M | 34 / 1723 | 14 | 1068 | 1578 | 1213 | 894 | 939 / 1360 | 58, 662764 | 1723 / 1723 |
| temoin-33m | 33.62 M | 41 / 1723 | 13 | 958 | 1621 | 1060 | 779 | 819 / 1200 | 59, 545623 | 1723 / 1723 |
| plafond-forme | — | 1723 / 1723 | 1723 | 1723 | 1723 | 1723 | 1723 | 2425 / 2425 | 0, 0 | — |
| plafond | — | 1723 / 1723 | 1723 | 1723 | 1723 | 1723 | 1723 | 2425 / 2425 | 0, 0 | — |

### 1.1 — Ce qu'on lit

- **Le témoin écrit beaucoup et casse le fichier.** Sur Cortex, il change 139 à 160 des 172 fichiers du dev, mais plus de la moitié
  des fichiers produits ne compilent plus (78, 74, 79 compilent sur 172). Il écrit 6 000 à 13 000 jetons par fichier (médiane) ; la
  plupart de ses éditions ont un ancien qu'il a inventé (introuvable dans le morceau : rien n'est posé) ; celles qui se posent dupliquent
  une ligne, ou recopient une ligne en la déformant (une parenthèse perdue, un mot fusionné).
- **Le bon endroit, parfois, par hasard ou par le message.** Bonne fonction : 73 / 172 (0,41 M), 112 (2,1 M), 90 (33,6 M) au dev ; mais
  les unités changées ne sont justes que 18 % (104 / 570), 20 % (204 / 1 004), 17 % (159 / 925) du temps. « Copier le diff le plus
  proche » a la précision la plus haute (5 / 13) parce qu'il ne pose presque rien.
- **La taille n'aide pas sur Cortex** : de 0,41 M à 33,6 M, 0 réussite partout ; « faible » 45 → 60 → 67, « compile » 78 → 74 → 79. Sur
  CommitPackFT, le 2,1 M est le meilleur pour « faible » (1 068) et « texte identique » (14) ; le 33,6 M apprend le train par cœur dès sa
  5ᵉ époque (§2.4) et ne fait pas mieux (13).
- **Le plafond de la forme** (un témoin parfait dans cette forme de sortie) : pytest 12 / 42 et 18 / 42, commits à arbre identique 30 et 32
  sur 50 ; le plafond `M` seuls, 24 / 42 et 30 / 42. La forme ne limite donc pas les témoins mesurés : ils sont à 0, loin de ces plafonds.
- **Temps** (carte partagée avec l'entraînement du 33 M et les mesures des autres témoins) : une passe sur Cortex dev, 4 949 morceaux,
  672 s (0,41 M), 1 314 s (2,1 M), 3 188 s (33,6 M) ; mesure complète avec deux passes et pytest : 53 min, 101 min, 189 min.

### 1.2 — Trois sorties réelles (témoin 2,1 M)

1. **Une qui compile, au bon endroit, fausse** — commit `e7fa741` (dev), `poc/intellect/entrainer_politique.py`, message « Politique :
   objectif « récompense » (--objectif recompense : -log de la probabilité totale des cases justes, REINFORCE … ». Le vrai commit change,
   entre autres, la ligne d'import `from intellect.politique import CANDIDATS_MAX, Encodeur, Politique, charger_traces, lots  # noqa: E402`
   (il y ajoute `perte_recompense`). Le témoin écrit 6 éditions sur 6 morceaux (3 345 jetons) ; 2 se posent, dont celle-ci, dans le même
   bloc d'imports :

       <old>\nfrom intellect.plongements import Plongements  # noqa: E402\n
       <new>\nfrom intellect.plongements import Plongements  # noqa: E402\nfrom intellect.plongements import Plongements  # noqa: E402\n

   La ligne est doublée : le fichier compile, l'unité touchée (« module ») est celle de la référence, mais rien de ce que dit le message
   n'est fait. C'est la conduite la plus fréquente du témoin sur Cortex.
2. **Une juste** — CommitPackFT test, `albert12132/templar`, `setup.py`, « Change version to 1.0.0.dev4; not ready for official release
   yet » : `<old>    version='1.0.0.dev3',\n<new>    version='1.0.0.dev4',\n</e><fin>` — le texte d'après à l'octet près. Les
   14 réussites du 2,1 M sur CommitPackFT sont de cette sorte : 11 changements de version (`VERSION = (0, 2, 0)` → `(0, 2, 1)`, `'0.12.0b'`
   → `'0.12.0'`…), une ligne de classifieur retirée (« Remove trove classifier for python 3.5 »), un `long_description_content_type`
   ajouté, un `install_requires` ajouté — des commits où le message dit le texte à écrire.
3. **Une fausse qui ne compile pas** — commit `f31c99b` (test), `poc/tests/test_dates.py`, message « Ingestion : la parenthèse
   biographique lue par la position (dates.parenthese_du_sujet : naissance, m… ». Une des éditions posées :

       <old>    titres = ["Charles Saunders (director)", "Madame Pasca", "Blind Shaft"]\n
       <new>    titres = ["Charles Saunders (director, "Madame Pasca", "Blind Shaft"]\n

   La recopie perd `)"` : le fichier ne s'analyse plus. Le même défaut sur le même fichier au commit `e1751f7`.

## 2. Le journal du travail

### 2.1 — 11 h 40, l'état de départ

GPU libre (246 Mo sur 16 Go), 1,2 To libres sur le disque, charge 0,4. Le pilote : 0 / 31 commits (dev et test du jeu v1).

### 2.2 — Les partages et le jeu

`poc/temoin/partage.py` : Cortex 50 dev (42 avec tests, 172 fichiers `M`) / 50 test (42 avec tests, 159 fichiers `M`) ; CommitPackFT par
dépôt : 17 853 dépôts train (35 513 fichiers), 383 dev (738), 959 test (1 897). Le test de CommitPackFT mesuré : 1 723 fichiers — 143
écartés parce que Python 3.13 ne les analyse pas (du Python 2), **31 écartés parce qu'ils sont le doublon exact (même avant, même après) d'un
fichier du train** : le même commit dans deux copies d'un dépôt rangées sous deux noms (le partage par premier nom de dépôt ne les sépare
pas).

### 2.3 — Les plafonds et les références basses

- **Plafond du commit entier** (`git archive <sha> poc`, aujourd'hui) : **78 / 84** commits verts (le résumé du jeu disait 82 / 84 le
  28 octobre ; le module takalaya du `.venv` a changé depuis). Rouges : 1f6565a, 54d66df, 8cf0d7e, 997e606, c335b48, dcff5a6 (un test
  en échec chacun).
- **Plafond `M` seuls** (les vrais textes d'après des fichiers `M`, sans les fichiers créés par le commit) : **dev 24 / 42, test 30 / 42**.
  Les 12 + 12 autres commits ont besoin d'un fichier qu'ils créent (un module neuf que le test importe) : aucun système qui n'écrit que
  les fichiers `M` ne peut les réussir — le pilote pas plus que le témoin.
- **Plafond de la forme** (les éditions de référence de chaque morceau, sauf celles qui dépassent la fenêtre de 2 048 jetons) : fichiers à
  arbre identique dev 139 / 172, test 129 / 159 ; CommitPackFT 1 723 / 1 723.
- **Ne rien changer** : pytest 0 / 42 et 0 / 42 ; fichiers à arbre identique dev 0, test 2 (deux commits qui ne changent que des
  commentaires dans un fichier), CommitPackFT 53 / 1 723 (des commits qui ne changent que commentaires ou mise en forme : le critère
  « arbre identique » les donne à qui ne fait rien).
- **Copier le diff le plus proche** : pytest 0 / 42 et 0 / 42 ; il ne change que 13 + 12 fichiers de Cortex (les anciens de son voisin
  ne s'y trouvent presque jamais), dont 5 + 7 dans une bonne unité ; CommitPackFT : 56 / 1 723 à arbre identique (3 de plus que « rien »),
  4 textes identiques, 151 fichiers changés dont 106 dans une bonne unité.

### 2.3 bis — Les 4 commits passés de vert à rouge au plafond « commit entier » (82 / 84 le 28 octobre → 78 / 84)

Le 28 octobre, `tests exécutables` du résumé du jeu git donnait c335b48 et 997e606 rouges ; ils le sont toujours. Les 4 nouveaux rouges,
relancés seuls (`git archive <sha> poc`, la commande du commit avec `-x --tb=short`, module takalaya actuel du `.venv`) :

| commit | test en échec | première ligne d'erreur |
|---|---|---|
| dcff5a6 | `test_ingestion.py::test_evenements_negation_et_liens` (l. 38) | `assert nie is not None and t.is_negated(nie)` → `E   assert (None is not None)` |
| 54d66df | le même test | la même ligne |
| 1f6565a | `test_ecriture.py::test_refus_comptes_par_motif` (l. 119) | `E   AssertionError: {}` (`ing.lien("cat", "polarité", "dog")` n'est plus refusé) |
| 8cf0d7e | `test_ingestion.py::test_ingestion_parallele_donne_la_meme_base` | `ingestion/vers_takalaya.py:644: e = self.base.event(…)` → `E   TypeError: 'NoneType' object cannot be interpreted as an integer` (`while processing 'parts'`) |

**La cause, la même pour les quatre : un test d'un ancien commit qui dépend d'une API changée, pas une régression.** Depuis takalaya
D79–D86 (28 octobre), le vocabulaire de la prose (`polarité`, `non`…) n'est plus réservé dans le noyau : il est rangé dans le calque
`schéma:prose`, créé au premier `event` ou par `prose()`. Vérifié sur le module actuel : `Takalaya("en", **FAMILLES).vocabulary_id("polarité")`
→ `None` avant `prose()`, `42` après (`non` : `None` puis `61`). Le code de ces anciens commits lit `vocabulary_id("polarité")` avant tout
événement (dcff5a6, 54d66df : dans le test ; 8cf0d7e : `Ingestion.__init__`, l. 513, donc une partie `(None, None)` passée à `event`) ;
et 1f6565a attend un refus de takalaya parce que `polarité` était un rôle réservé qui n'acceptait que son vocabulaire — ce n'est plus un
rôle réservé, le lien est accepté. CLAUDE.md (point 7 du point de reprise) consigne déjà cette conséquence (« `prose()` avant
`vocabulary_id("polarité")` »). Ces 4 commits restent dans la mesure : ils sont rouges pour tous les systèmes, plafonds compris.

### 2.4 — Les témoins entraînés (12 h 05)

- `temoin-04m` (0,41 M) : 40 époques (cosinus complet), 14 min, perte dev 1,269, jetons justes au dev 75,1 % (forcé par l'enseignant).
- `temoin-2m` (2,11 M) : arrêt à l'époque 15 (patience 3), meilleur à l'époque 12 : perte dev 1,098, jetons justes 77,7 %.
- `temoin-33m` (33,6 M) : lots de 12 288 jetons, lr 6e-4 ; arrêté à l'époque 6 (patience 2) en 32 min, **meilleur à l'époque 4**
  (perte dev 1,039, jetons justes 78,7 %). Il apprend le train par cœur dès l'époque 5 : perte train 0,77 → 0,58 → 0,39 pendant que la
  perte dev remonte 1,039 → 1,066 → 1,149. Le modèle mesuré est celui de l'époque 4. Journal `poc/data/mesures/temoin.entrainement-33m.log`.
- 12 h 12 : les deux premières mesures (lancées à 11 h 57 et 12 h 01) avançaient trop lentement — un lot de 64 morceaux tournait
  jusqu'au bout de la fenêtre dès qu'UNE ligne ne s'arrêtait pas. Arrêtées ; la génération retire maintenant les lignes finies du lot
  toutes les 16 positions (mêmes sorties que la version d'avant sur 60 fichiers de CommitPackFT, vérifié) et écrit son avancement.
  Relancée à 12 h 12 en un seul processus : `temoin.mesurer --systemes temoin-04m temoin-2m --pytest --deux-passes`, journal
  `poc/data/mesures/temoin.mesure-04m-2m.log` (4 949 morceaux pour Cortex dev, par passe).

## 3. Ce qui reste

1. **La mesure ne sépare pas encore takalaya du texte** : témoin et pilote sont à 0 sur les commits de Cortex. Pour départager, il faut
   une partie du jeu où l'un des deux réussit : les commits les plus simples (un changement de valeur dit dans le message, comme ceux que
   le témoin réussit sur CommitPackFT), ou les tâches fabriquées du plan 3 (où le pilote fait 325 / 367) jouées aussi par un témoin texte.
2. Le témoin est entraîné sur des messages anglais et mesuré sur des messages français ; un témoin qui verrait des commits de Cortex à
   l'entraînement (les 1 200 autres commits du dépôt, hors des 100) serait plus juste pour lui — non fait.
3. Le 33,6 M sur-apprend dès l'époque 5 : plus de données (CommitPackFT entier, toutes licences permissives : 50 152 au lieu de 35 513)
   ou un abandon (dropout) à l'entraînement — non fait ; rien n'indique qu'il passerait de 0 à plus sur Cortex.
4. Les 4 commits passés au rouge (§2.3 bis) : tests d'anciens commits qui demandent `vocabulary_id("polarité")` avant `prose()` ; pas
   une régression.

## 4. Commits (dépôt Cortex)

49fbf2f (protocole) · 69916cd (partages) · 713986b (éditions, jeu, réseau, entraînement, génération,
mesure) · 65c526a (plafond de la forme, tableau) · eb82e62 (§2.3 bis) · 1105669, bbfded8 (génération compactée, avancement) · et le commit de ce rapport
final.
