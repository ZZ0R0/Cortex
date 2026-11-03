# PLAN-INTELLIGENCE P5, la réflexion par essais : démonstrations à essais ratés, relecture des notes, poids des familles, K essais (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

De quoi on parle. La **réparation** est une famille de tâches du jeu v3 (rapport P4 §4) : une fonction de `poc/` a reçu une mutation (un `==`
changé en `!=`, un argument retiré d'un appel, un entier ± 1…), un test devient rouge ; la tâche est de lire l'erreur et de remettre le texte
d'origine. Le **pilote à graphe** est le réseau de 0,5 M (`g04m`) ou 2,3 M (`g2m`) paramètres qui choisit chaque action dans l'environnement
de réflexion (PLAN-FUSION F2, F3). Le **solveur** est le programme écrit à la main qui connaît la mutation et produit les démonstrations.

Le constat de départ (rapport F3, `2026-11-02-plan-fusion-f3-erreurs-notes.md` §3.2, §5, §8) : le pilote répare **154 / 673** fonctions mutées
du dev + test (22,9 %) quand le solveur en répare 99,3 % ; **93 % des échecs sont UN seul essai** (le pilote descend à un site qu'il croit fautif,
écrit une correction, `lancer_tests` échoue, `rembobiner`, `rendre échec`) — parce que ses démonstrations viennent d'un solveur qui ne se
trompe jamais ; une note juste n'est pas relue (`noter valeur_retenue texte=1`, puis `copier … texte=3`) ; la famille ordre est passée de
6 / 15 à 0 / 15 au `g2m` (21 211 pas de réparation contre 1 866 d'ordre au train).

Références à battre, à taille égale : F3 `g04m` faute 36 / 82, les 367 → 311, réparation 124 / 673 ; F3 `g2m` 44 / 82, 314, 154 / 673 ;
solveur 2 383 / 2 400. Cibles : réparation > 40 % (> 269 / 673), faute ≥ 60 / 82, ordre ≥ 6 / 15, les 367 ≥ 321, 0 action hors du masque.

## 0. Chiffres bruts

(les sections 1 à 4 expliquent chaque chiffre ; réparation = dev + test, 673 tâches ; les 367 = les tâches fabriquées dev + test)

**Démonstrations** `essais-v3` (§1.3) : 2 042 réparations, **983 bruitées (48,1 %), toutes à deux essais** (825 « mauvaise correction au bon
site », 187 « mauvais site »), 28 écartées (l'essai faux passait les tests) ; 31 540 pas, 293 exclus (0,9 %) ; longueur médiane 19 actions
bruitée, 12 non bruitée ; 24,1 % des décisions « valeur » d'une écriture pointent une note ou une locale.

**Imitation** (dev forcé, 23 357 pas) : `g04m` plafond 93,80 % (réparation 87,4, faute 92,7) ; `g04m` aucun 97,10 % (réparation 89,4, faute
98,8) ; `g2m` plafond 95,19 % (réparation 88,0, faute 95,1).

**Boucle fermée `g04m` plafond** (§3.2) : **réparation 103 / 673 (15,3 %)** (F3 `g04m` 124) ; faute **9 / 82** (36) ; ordre **3 / 15** (8) ;
**les 367 : 277** (311). Tâches à ≥ 2 essais écrits 445 / 673 (F3 66) ; réussies après un essai raté 47 (F3 0) ; tests verts au premier essai
66 (F3 132) ; second essai identique au premier 118 / 445 ; borne de 1 500 pas 157 (F3 43) ; « rendu fait » à tort 119 (F3 8). **Relecture des
notes : 81 / 83 = 97,6 %** (F3 70,8 %), mais 84 notes justes au lieu de 108. Pas : 20,0 ms médiane (dev), 35,1 (test), état du pilote 78 à
82 % ; 10 228 s la boucle (F3 6 388).

**Boucle fermée `g2m` plafond** (§3.3) : réparation **105 / 673** (F3 `g2m` 154) ; faute **27 / 82** (44) ; ordre **8 / 15** (0) ; les 367 :
**295** (314) ; tests verts au premier essai 64 (F3 170) ; 56 réussites au second essai ; second essai identique 31 / 282 ; borne 24 ; rendu
fait à tort 25 (16) ; 0 exception ; relecture des notes 92 / 92.

**Boucle fermée `g04m` aucun** (§3.4 ; réparation, ordre, faute) : réparation **145 / 673 (21,5 %)** (F3 `g04m` 124) ; faute **43 / 82**
(36) ; ordre **1 / 15** (8) ; tests verts au premier essai 95 ; 68 réussites après un essai raté ; second essai identique 94 / 434 ; borne 57 ;
rendu fait à tort 99 ; exceptions 26 (16 « état trop grand », 7 `noeud inexistant`).

**Corrections (a)(a')(b)(c)(d) + filtre des traits par famille, `g2m` aucun v5d** (§5.7, modèle retenu) : réparation **180 / 673
(26,7 %)** (F3 `g2m` 154, P5 `g2m` 105) ; faute **41 / 82** (44) ; ordre **1 / 15** (0) ; les 367 **309** (314) ; tests verts au premier essai
146 ; **51 réussites après un essai raté** ; seconds essais identiques **2 / 511** (P5 118 / 445) ; borne 357 (le pilote ne s'arrête plus) ;
rendu fait à tort 61, tous avec un test vert ; exceptions 14 (12 tuées au délai), 0 `noeud inexistant`. `g04m` aucun v5d : réparation 149,
faute 16, ordre 0, les 367 283. `g2m` plafond v5d : 170, 18, 2, 290. **Borne d'essais** (`g2m` aucun v5d, réparation) : 1 → 129, 2 → 159,
3 → 162, sans borne 180. **K = 2 versions : non mesuré** (arrêté à la décision « une seule passe de tests »). **PRÊT POUR LA PASSE** : §7.

## 1. Pas 1 — les démonstrations à essais ratés

### 1.1 — Ce qui est construit

`poc/reflexion/solveur_bruite.py` (neuf ; rien n'est modifié dans `solveurs.py`) : `solveur_reparation_bruite(rec, tache, part, essais_faux_max,
forcer)`. Pour une part réglée des tâches (`part` = 0,5 : fixée par sha256 de l'id, `bruitee`), il joue d'abord un essai FAUX plausible, puis
l'essai juste. Un essai faux plausible est l'une des deux erreurs que le pilote fait vraiment (rapport F3 §5 c, d, e) :

- **le mauvais site** (`sites_de_meme_type`, `mutation_du_mauvais_site`) : un autre nœud du même type que le site muté, dans l'étendue de la
  fonction (une autre comparaison, un autre littéral entier, une autre opération booléenne), corrigé de la même forme (son opérateur inversé,
  sa constante + 1) ; choisi deux fois sur trois quand il en existe un, tiré par sha256 ;
- **la mauvaise correction au bon site** (`ops_de_correction(juste=False)` de P4 : l'autre opérateur, la constante de l'autre côté, un autre
  rang d'argument, une copie sans changement d'une condition ; pour un renvoi, le renommage vers un AUTRE nom de la fonction —
  `noms_de_la_fonction` — et non vers « nouveau_ », un nom que la fenêtre ne montre jamais, donc hors de la grammaire du pilote).

La trajectoire bruitée : `lancer_tests` (échec) ; `lire #erreur` ; `noter hypothèse` ; aller au site faux ; la correction ; `lancer_tests`
(échec) ; **`lire #erreur2`** (la première erreur du nouveau test rouge : le retour d'information, dans la fenêtre avant la décision suivante) ;
`rembobiner` ; aller au site juste (`aller_au_site` : `aller_a` puis `lire #site` si le site n'est pas le nœud en cours — après un
`rembobiner`, le site est souvent encore dans la fenêtre sans que sa vue soit ouverte, et l'opérande d'une négation sortait du masque) ;
`noter valeur_retenue` ; la correction ; `lancer_tests` (ok) ; `essayer` ; `rendre fait`. Si la correction fausse PASSE les tests (une
coïncidence : `borne(10, 2)` et `borne(2, 10)` donnent le même total), la tâche est rendue « fait » par l'environnement mais ÉCARTÉE des
démonstrations (elle apprendrait une mauvaise valeur) ; comptée.

Une différence avec le solveur de P4 pour toutes les tâches, bruitées ou non : la constante s'écrit NUE (`copier … texte=2`, pas `texte="2"`).
Les deux donnent le même littéral dans takalaya (vérifié sur le petit projet : attributs `sorte=int, texte=2`, rendu identique, tests verts),
mais seule la nue est dans la grammaire typée du pilote (`fin_permise` exige un entier pour un littéral `int`) : 217 pas de F3 étaient exclus
pour cela, et la mutation `constante` était à 0 / 67 au `g2m`.

`poc/pilote/code_essais_demonstrations.py` (neuf) : rejoue les tâches de réparation du jeu v3 (train + dev) avec ce solveur, dans le même gel
`c62cd72` que F3 (`code_demonstrations.preparer("v3")` ; le module neuf est chargé par son chemin, `code_essais.solveur_bruite`, parce que le
gel met son propre `reflexion/` en tête de `sys.path`), chaque pas lu par `code_essais.EnregistreurEssais` ; les autres familles ne sont pas
rejouées (leurs démonstrations `code-v3-graphe` restent valables : mêmes ids de symboles, voir §2).

### 1.2 — Un cas concret, avant / après

La tâche du dev v3 `réparation:poc/ingestion/regles/voisinage.py:autre_parente.parente:216:constante:15571` : dans `parente(k)`, le littéral
`1` de `[-1]` a été changé en `3` ; deux tests de `tests/test_voisinage.py` deviennent rouges (`test_le_pere_de_la_mere_n_est_pas_le_pere`…) ;
la trace s'arrête au test (la ligne mutée n'est pas dans les faits).

**Avant — le pilote F3 `g2m` en boucle fermée (14 pas, rendu « échec »)** :

    lancer_tests → échec : contrôle : échec — 2 sur 2 échouent encore
    lire #2147483660 → ok : erreur_de_test tests/test_voisinage.py::test_le_pere_de_la_mere_n_est_pas_le_pere
    noter hypothèse #210952 fonction_fautive=champ_ordonne          (valeur fausse, sans effet sur le code)
    lire #210980 valeur → lire #210979 alors → lire #210977 indice → lire #210976 opérande → littéral   (la descente est JUSTE)
    noter valeur_retenue #210975 texte=1                            (la valeur à remettre est JUSTE)
    <op> créer $1 nom dans=#210952 nom=m contexte=lecture </op>      (un nom inutile)
    <op> copier $2 #210975 multiligne="2" </op>                      (le mauvais attribut : `multiligne` au lieu de `texte`)
    <op> remplacer #210975 $2 </op>
    lancer_tests → échec : 2 sur 2 échouent encore
    rembobiner → rendre échec                                        (UN essai, puis l'abandon)

Le pilote avait tout : le site et la valeur, dans sa propre note. Il a écrit autre chose, le test a dit non, et il n'a rien retenté : aucune de
ses 3 450 démonstrations de notes ne montrait un second essai.

**Après — la démonstration du solveur bruité pour cette tâche** (tirée « bruitée » par sha256 de son id ; relevé exact de
`data/jeux/pilote/essais-v3/trajectoires.jsonl`, 19 actions, deux essais) :

    lancer_tests ; lire #2147483660 (l'erreur) ; noter hypothèse #210952 fonction_fautive=parente
    lire #210980 valeur → #210979 alors → #210977 indice → #210976 opérande        (la descente jusqu'au littéral muté)
    <op> copier $1 #210975 texte=3 </op> ; <op> remplacer #210975 $1 </op>           (ESSAI FAUX : « mauvaise correction » = la valeur actuelle 3)
    lancer_tests (échec) ; lire #2147483696 (la nouvelle erreur) ; rembobiner
    lire #210975 ; noter valeur_retenue #210975 texte=1                              (la note de la valeur juste)
    <op> copier $4 #210975 texte=1 </op> ; <op> remplacer #210975 $4 </op>           (ESSAI JUSTE : la valeur lue dans la note)
    lancer_tests (ok) ; essayer ; rendre fait

Et le pilote `g04m` P5 en boucle fermée sur la même tâche (13 pas, réussie) : la même descente, `noter valeur_retenue #210975 texte=1`, puis
`copier $1 #210975 texte=1` — la valeur de SA note —, tests verts au premier essai. C'est l'effet du pas 2 (§2) sur ce cas ; le pas 1 n'a pas
servi ici.

### 1.3 — Les mesures

**Les démonstrations** (`data/jeux/pilote/essais-v3/resume.json` ; 6 ouvriers, 8 018 s, finies à 14 h 33) : les 2 042 réparations du train +
dev du v3, rejouées une à une dans le gel `c62cd72` ; **983 tirées bruitées (48,1 % ; part demandée 0,5), toutes à 2 essais** ; 1 012 essais
faux joués : **825 « mauvaise correction au bon site »** (799 rouges, 26 verts par coïncidence) et **187 « mauvais site »** (185 rouges, 2
verts) — le mauvais site n'existe que si la fonction a un autre nœud du même type que le site muté, d'où la part faible ; **28 tâches écartées
parce que l'essai faux passait les tests** (exemple du type : `borne(10, 2)` et `borne(2, 10)` donnent le même total) ; 19 échecs du solveur,
1 exception (le cache de pytest ne rend plus de test cassé). **31 540 pas (train 26 702, dev 4 838), 293 exclus (0,9 %)** — presque tous une
valeur hors de la grammaire du pilote (un nom de natif `str`, `dict`, `len` à `créer`, un nom local à `noter` absent des candidats) ; F3 excluait
2 297 pas sur 120 801 (1,9 %), dont 217 copies d'entier que l'écriture nue de la constante rend maintenant exprimables. **Longueur médiane :
19 actions pour une trajectoire bruitée, 12 pour une non bruitée.** Sur les 7 324 décisions « valeur » d'une écriture, **1 765 (24,1 %) visent
une note ou une locale** (`note:argument` 728, `note:opérateur` 520, `note:texte` 245, `note:nom` 178, `locale:nom` 91, `locale:valeur` 3) :
c'est la part des écritures où la démonstration « pointe la note » (§2.2).

**Ce que l'imitation en retient** (dev forcé, 23 357 pas, toutes familles) : la réparation est la famille la moins bien imitée — **87,4 %
d'actions justes au `g04m`, 88,0 % au `g2m`, 89,4 % au `g04m` sans poids** (F3 : ~97 % toutes familles confondues). Ce n'est pas un défaut
d'apprentissage : sur une tâche bruitée, l'essai faux (son site, sa valeur) est tiré par sha256 de l'id, donc rien dans l'état ne le prédit ;
le réseau apprend une MOYENNE — au premier essai, « parfois une correction fausse ». La boucle fermée (§3) montre ce que coûte cette moyenne.

## 2. Pas 2 — la relecture des notes

### 2.1 — Pourquoi la note n'était pas relue

Sur le cas F3 §5 e (`…voisinage.py:autre_parente.parente:216:constante:15571`, le littéral `1` de `[-1]` muté en `3`) : le pilote note
`valeur_retenue #littéral texte=1` (juste) puis écrit `copier $2 #littéral texte=3`. La note est bien un nœud du calque (F3), mais sa VALEUR
n'est pas un candidat de la décision `valeur / attr:texte` : `Constructeur._valeurs_des_visibles` fait de la note un candidat `attr:valeur` au
texte « texte=1 » (la paire entière), jamais « 1 ». Le `1` ne pouvait venir que de la constante du train `val:texte=1` — une ligne sans lien
avec la note ; le réseau prenait la constante la plus probable, `3`.

### 2.2 — Ce qui est construit (`poc/pilote/code_essais.py`, trait `notes_pointables`)

- `ConstructeurEssais.valeurs(clé)` : en TÊTE des candidats d'une décision `valeur` d'une opération, la valeur de chaque paire `clé=valeur` des
  notes du calque (la dernière note d'abord), portée par la LIGNE de la note (élément = sa ligne, symbole `note:<clé>`), sous les écritures que
  l'opération attend (`2` et `"2"` pour un texte, `"=="` et `["=="]` pour un opérateur de comparaison, le mot nu pour un nom) ; et le nom et la
  valeur de chaque `valeur_locale` de la trace (`locale:nom`, `locale:valeur`) — ce que F3 §8.2 demandait : relier `valeur_locale nom = 'a'`
  au paramètre `nom`. La clé de note nourrit la clé d'opération par `CLES_DE_NOTE_VERS_VALEUR` (`texte` ← texte / valeur / ancien / nouveau ;
  `nom` ← nom / argument#k / … ; `opérateurs#k` ← opérateur).
- `EtatGrapheEssais` : une arête `même_valeur` d'une note (ou d'une locale, ou de l'obtenu / attendu d'une erreur) vers les nœuds du calque
  dont la clé de nom (`code_graphe.cle_de_nom` : le nom d'un nœud nommé, le texte court d'un littéral) est l'une de ses valeurs — la jointure
  « même texte » de takalaya D151 (`name_keys`), en Python ici (`VoisinageTakalaya.memes_noms` n'existe que pour les nœuds de la base, pas pour
  les faits de la version de la tâche : §« À takalaya »).
- Pourquoi « en tête » : `suivre` (l'imitation) vise TOUS les candidats de même clé et transmet le vecteur du PREMIER ; `agir_rapide` (la
  boucle fermée) transmet celui du premier candidat de même clé que l'argmax (`premier_de_meme_cle`). La note en premier → le vecteur transmis
  est celui de la note, et la démonstration « pointe la note » sans que le solveur change.
- Le vocabulaire : les symboles neufs (`note:<clé>` × 16, `locale:nom`, `locale:valeur`, `arête:même_valeur` et son inverse) sont ajoutés EN
  FIN du vocabulaire F3 (`vocabulaire_etendu`) : les ids existants ne bougent pas, les démonstrations F3 des autres familles restent lisibles.

### 2.3 — Les mesures

**La mesure.** Sur les réparations du dev + test (673) où le pilote a écrit une note `valeur_retenue` qui porte la BONNE valeur (celle que la
mutation a retirée : l'opérateur, l'entier, le nom), la part des tâches dont la PREMIÈRE écriture qui suit la note (`copier … texte=` /
`opérateurs#1=` / `opérateur=`, `créer nom nom=`, `renommer`) écrit cette valeur (`scratchpad/essais/relecture_notes.py`, sur les
`trajectoires.pkl` des boucles).

**Avant (F3)** : `g04m` — 108 tâches avec une note juste, 106 suivies d'une écriture, **75 (70,8 %)** écrivent la valeur notée ; `g2m` — 138,
136, **102 (75,0 %)**. Un quart des fois, le pilote note la bonne valeur et écrit autre chose (le cas §1.2).

**Après — `g04m` P5 (plafond 8 000)** : **84 tâches avec une note juste, 83 suivies d'une écriture, 81 (97,6 %)** écrivent la valeur notée
(F3 `g04m` : 75 / 106, 70,8 %). La relecture est réglée : quand le pilote a la bonne valeur dans sa note, il l'écrit. Exemple (§1.2) :
`noter valeur_retenue #210975 texte=1` puis `copier $1 #210975 texte=1`, tests verts au premier essai, là où F3 écrivait `texte=3`.

Mais le nombre de tâches où la note est JUSTE baisse : 84 au lieu de 108. La relecture ne crée pas la bonne valeur ; elle la transmet. Et
le pilote P5 note beaucoup plus (19,3 notes par réparation au lieu de 2,07) parce qu'il refait la même note à chaque essai répété (§3.2).
Sur l'ensemble de la boucle, 26 730 des 60 139 décisions « valeur » d'une écriture (44 %) ont pris une note ou une locale, dont 23 135 la clé
`note:argument` (la note `argument#k=…` d'un argument supprimé).

## 3. Pas 3 — le poids des familles

`poc/pilote/code_essais_entrainer.py` (neuf) : le train est assemblé de `code-v3-graphe` (toutes les familles sauf la réparation) et de
`essais-v3` (la réparation du solveur bruité), avec le vocabulaire étendu ; à chaque époque l'ordre des pas est tiré PAR FAMILLE
(`ordre_par_famille`) : `aucun` (tout, mélangé : `code_entrainer`), `plafond:N` (au plus N pas par famille, sans remise, tirés à neuf à
chaque époque), `egal` (chaque famille le même nombre de pas, avec remise pour les petites). Aucune tâche retirée.

**Ce que `plafond:8000` fait concrètement.** Le train compte 102 295 pas : paramètre 30 728, faute 30 020, réparation 26 459, remplacement
7 774, renommage 4 602, ordre 1 783, nom mort 929. Avec `aucun`, une époque voit les 102 295 pas. Avec `plafond:8000`, une époque en voit
38 088 : 8 000 de paramètre, 8 000 de faute, 8 000 de réparation (tirés à neuf à chaque époque), et tous ceux des quatre petites familles.
La part de l'ordre passe de 1,7 % à 4,7 % des pas d'une époque ; celle de la faute de 29 % à 21 %, et chaque pas de faute est vu 2,7 fois moins.

### 3.1 — L'imitation (dev forcé, 23 357 pas, 10 époques)

Le `g04m` plafond : **93,80 %** d'actions justes (époque 9) — faute 92,7, ordre 89,1, réparation 87,4, paramètre 98,9, remplacement 99,5,
renommage 100, nom mort 98,4 ; 407 s. Le `g04m` aucun : **97,10 %** — **faute 98,8**, ordre 85,7, réparation 89,4 ; 739 s. Le `g2m` plafond :
**95,19 %** — faute 95,1, ordre 90,9, réparation 88,0 ; 482 s. Lecture : le plafond achète +3,4 points d'imitation sur l'ordre (85,7 → 89,1)
et en coûte 6,1 sur la faute (98,8 → 92,7) ; à 10 époques, voir 2,7 fois moins chaque pas de faute ne suffit plus à l'apprendre (les fautes
sont les trajectoires les plus longues : 200 pas en médiane en boucle).

### 3.2 — La boucle fermée, `g04m` plafond (1 040 tâches dev + test, 6 ouvriers, 10 228 s, finie à 17 h 51)

| famille | dev | test | total | F3 `g04m` | cible |
|---|---|---|---|---|---|
| paramètre | 58 / 58 | 52 / 52 | 110 / 110 | 110 | |
| renommage | 41 / 41 | 46 / 46 | 87 / 87 | 86 | |
| remplacement | 11 / 12 | 17 / 21 | 28 / 33 | 33 | |
| nom mort | 12 / 12 | 28 / 28 | 40 / 40 | 38 | |
| **faute** | 4 / 41 | 5 / 41 | **9 / 82** | 36 | ≥ 60 |
| **ordre** | 3 / 9 | 0 / 6 | **3 / 15** | 8 | ≥ 6 |
| **les 367** | 129 / 173 | 148 / 194 | **277 / 367** | 311 | ≥ 321 |
| **réparation** | 50 / 316 (15,8 %) | 53 / 357 (14,8 %) | **103 / 673 (15,3 %)** | 124 (18,4 %) | > 269 |

Réparation par mutation (dev + test ; entre parenthèses F3 `g04m`) : condition niée 35 / 105 (47), comparaison 17 / 94 (32), argument
supprimé 30 / 268 (24), constante 10 / 67 (7), booléen 7 / 76 (8), renvoi 4 / 63 (6). Ligne fautive dans les faits : oui 43 / 304 (14,1 %),
non 60 / 369 (16,3 %). 0 action hors du masque ; 5 actions refusées par l'environnement.

**Résultat : tout recule sauf la relecture des notes.** Réparation 124 → 103, faute 36 → 9, ordre 8 → 3, les 367 311 → 277. Trois causes,
lues dans les trajectoires (`scratchpad/essais/profil.py`, `essais_repetes.py`, `comparer.py`, sur les `trajectoires.pkl` de F3 et de P5) :

1. **Le premier essai est deux fois moins souvent juste : tests verts au premier essai 132 / 673 en F3, 66 / 673 en P5.** Le pilote a appris
   la moyenne des démonstrations (§1.3) : au premier essai, une fois sur deux, une correction fausse. Exemple : `voisinage.py:normaliser:67:
   booléen:6738` (un `or` muté en `and`). F3 descend à l'`opération_booléenne`, note `opérateur=or`, écrit `or` : vert. P5 fait la même
   descente, note `opérateur=and` — la valeur ACTUELLE, une « copie sans changement », l'essai faux le plus fréquent des démonstrations
   (825 « mauvaises corrections au bon site ») —, écrit `and`, rouge, `rembobiner`, `rendre échec`. Les pas des essais faux sont dans la perte
   d'imitation : `code_essais_entrainer` ne les distingue pas des pas justes.
2. **Le second essai existe, mais il est souvent le même : 445 réparations (66 %) ont au moins deux essais écrits (F3 : 66) ; sur les 445 dont
   le premier essai a échoué, 118 refont au second exactement les mêmes opérations, 327 font autre chose, et 38 de ces 327 rendent les tests
   verts au second essai.** Rien dans l'état ne marque « cette correction a déjà échoué » : après `rembobiner`, le texte redevient celui
   d'avant l'essai, la note `valeur_retenue` reste (elle n'est jamais rembobinée), et le réseau rechoisit la même correction — 157 tâches vont
   ainsi jusqu'à la borne de 1 500 pas (F3 : 43). Exemple : `interface_generative.py:valeur_normalisee:71:condition_niée:3721` — le pilote
   descend à un littéral `1` qui n'est pas le site, `copier texte=1` (inchangé), rouge, `rembobiner`, puis rejoue `lire #261344`, `noter
   texte=1`, `copier texte=1`… cinq fois au moins, jusqu'à la borne.
3. **« Rendu fait » à tort : 119 réparations (F3 : 8), dont 103 avec les tests encore rouges** (55 avant la borne, 48 à la borne). Dans les
   démonstrations, `rembobiner` est suivi d'un second essai qui finit par `rendre fait` ; le réseau a appris `rembobiner … rendre fait` sans
   l'essai vert entre les deux.

Plus deux défauts d'exécution neufs : **38 réparations finies en exception** (F3 : 2), dont 30 `noeud inexistant` — le pilote lit un nœud créé
dans un essai (`lire #2164260870`, le `$1` d'un `créer`), puis `rembobiner` le détruit et l'état du pas suivant le relit (à corriger côté
`EtatGrapheEssais` : retirer du calque les nœuds d'un essai jeté) ; 3 « état trop grand » (161 éléments).

**Ce qui progresse, et sur quoi.** Tâche par tâche contre F3 `g04m` : 50 réparations réussies par les deux, 74 par F3 seul, **53 par P5
seul** ; des 103 réussites P5, **47 viennent après au moins un essai raté** (36 au deuxième essai, 5 au troisième, 6 au-delà) — 24 des 53
« P5 seul », 23 des 50 communes. Ce sont les tâches que le pas 1 visait ; F3 n'en réussissait aucune ainsi (93 % de ses échecs étaient un
seul essai). Les 29 autres « P5 seul » passent au premier essai (la relecture de la note, §2.3, ou un autre choix du réseau). Un cas réel, `poc/mesures/audit_banc.py:etiquette`, ligne 152 : `return m.group(1) if m else ""`, la mutation a changé
`group(1)` en `group(2)` ; deux tests de `tests/test_audit_banc.py` deviennent rouges ; la trace s'arrête au test.

    F3 g04m (11 pas, échec) :
      lire #348963 alors → lire #348961 argument#1 → littéral          (le bon site : le 2 de group(2))
      noter valeur_retenue #348960 texte=1                              (la bonne valeur)
      copier $1 #348960 texte=2 ; remplacer                             (écrit la valeur actuelle : la note n'est pas relue)
      lancer_tests → échec ; rembobiner ; rendre échec                  (un seul essai)

    P5 g04m (20 pas, réussie) :
      lire #348963 autrement → littéral ""                              (le mauvais site : la branche else)
      noter valeur_retenue #348962 texte=1 ; copier $1 #348962 texte="1" ; remplacer     (essai 1 : "" devient "1")
      lancer_tests → échec ; lire #2147483686 (la nouvelle erreur) ; rembobiner
      lire #348939 corps#3 → valeur → alors → argument#1 → littéral    (redescend, par l'autre branche)
      noter valeur_retenue #348960 texte=1 ; copier $1 #348960 texte=1 ; remplacer       (essai 2 : group(1))
      lancer_tests → ok ; essayer ; rendre fait

Les deux pas de P5 sont visibles : le second essai (pas 1) et la valeur notée écrite (pas 2).

### 3.3 — La boucle fermée, `g2m` plafond (1 040 tâches dev + test, 6 ouvriers, 8 309 s, finie à 20 h 09)

Le `g2m` est le même pilote à graphe que le `g04m` avec 2,3 M de paramètres au lieu de 0,5 M, entraîné sur les mêmes démonstrations
(`essais-v3`, poids `plafond:8000`, 10 époques). Les mêmes lectures qu'au §3.2 (`code_graphe_erreurs`, `relecture_notes.py`, `profil.py`,
`essais_repetes.py`, `comparer.py` contre F3 `g2m`, `pilote.v3graphe-g2m.boucle.dev-test.trajectoires.pkl`).

| famille | dev | test | total | F3 `g2m` | P5 `g04m` |
|---|---|---|---|---|---|
| paramètre | 58 / 58 | 51 / 52 | 109 / 110 | 110 | 110 |
| renommage | 41 / 41 | 46 / 46 | 87 / 87 | 87 | 87 |
| remplacement | 11 / 12 | 13 / 21 | 24 / 33 | 33 | 28 |
| nom mort | 12 / 12 | 28 / 28 | 40 / 40 | 40 | 40 |
| **faute** | 11 / 41 | 16 / 41 | **27 / 82** | 44 | 9 |
| **ordre** | 4 / 9 | 4 / 6 | **8 / 15** | 0 | 3 |
| **les 367** | 137 / 173 | 158 / 194 | **295 / 367** | 314 | 277 |
| **réparation** | 54 / 316 | 51 / 357 | **105 / 673 (15,6 %)** | 154 (22,9 %) | 103 |

Réparation par mutation (dev + test ; entre parenthèses F3 `g2m`) : condition niée 39 / 105 (40), comparaison 15 / 94 (35), argument supprimé
32 / 268 (50), constante 8 / 67 (0), booléen 3 / 76 (15), renvoi 8 / 63 (14). Ligne fautive dans les faits : oui 42 / 304, non 63 / 369.
0 action hors du masque, 0 refusée, **0 exception** (F3 `g2m` 2 ; P5 `g04m` 38).

**Ce qui va dans le sens voulu.** L'ordre passe de **0 / 15 à 8 / 15** (cible ≥ 6 atteinte) : c'est le poids `plafond:8000` qui rend à
l'ordre sa part du train (§3) ; les 8 sont des tâches que F3 `g2m` ratait toutes. La relecture des notes est complète : **92 tâches avec une note
juste, 92 suivies d'une écriture, 92 (100 %)** écrivent la valeur notée (F3 `g2m` 102 / 136, 75,0 %). **56 réparations réussissent au second
essai** (F3 `g2m` : 0 ; elles n'ont qu'un essai). Seconds essais identiques au premier : **31 sur 282** tâches à deux essais ou plus (P5
`g04m` 118 / 445) ; borne de 1 500 pas : **24** (P5 `g04m` 157, F3 `g2m` 1).

**Ce qui recule.** La réparation (154 → 105) et la faute (44 → 27). La première cause du §3.2 se lit ici en entier : **tests verts au
premier essai 64 / 673 (F3 `g2m` 170)**. Les 105 réussites P5 se répartissent en 49 au premier essai et 56 au second ; F3 en avait 154 au
premier. Le premier essai vert perd 106 tâches (170 → 64), le second essai en rend 56 : le solde est −50. Et 342 réparations ratées n'ont qu'UN essai (le pilote rend
« échec » après un premier essai faux, comme F3) : la moitié des démonstrations montre un second essai, l'autre moitié n'en montre pas, le
réseau imite les deux. « Rendu fait » à tort : 25 réparations (F3 `g2m` 16, P5 `g04m` 119). Tâche par tâche contre F3 `g2m` : réparation
61 réussies par les deux, 93 par F3 seul, 44 par P5 seul ; faute 18 / 26 / 9.

Un cas qui montre ce que la correction (b) doit éviter, lu chez F3 `g2m` sur `ordre:poc/ingestion/entites.py:ramener_nom_de_famille`
(deux appels de la fonction écrits dans le mauvais ordre) : après deux sous-tâches justes, le pilote écrit `<op> renommer $2 #119640 titre
</op>`, `lancer_tests` → « échec : 0 appels nommés », `rembobiner`, puis rejoue **exactement** `renommer $2 #119640 titre` cinq fois et plus,
jusqu'à la borne de 1 500 pas. P5 `g2m` réussit cette tâche en 21 pas (quatre sous-tâches `vérifier_appel`, deux réécritures, tests verts).

Coût du pas (dev, médiane) : 30,3 ms (état du pilote 8,5, réseau 13,5) ; médiane des tâches 49,9 ms par pas.

### 3.4 — La boucle fermée, `g04m` aucun (réparation, ordre, faute : 770 tâches, 6 ouvriers, 6 505 s, finie à 21 h 58)

Le `g04m` « aucun » est le même réseau de 0,5 M entraîné sur les mêmes démonstrations (`essais-v3`) SANS poids de famille : chaque époque
voit les 102 295 pas, la faute 2,7 fois plus souvent qu'avec `plafond:8000` (imitation dev 97,10 %, faute 98,8 %). Seules les trois familles
que le poids touche sont rejouées (les quatre autres sont à 110 / 87 / 33 / 40 ou presque à toutes les tailles).

| famille | dev | test | total | F3 `g04m` | P5 `g04m` plafond | P5 `g2m` plafond |
|---|---|---|---|---|---|---|
| **faute** | 27 / 41 | 16 / 41 | **43 / 82** | 36 | 9 | 27 |
| **ordre** | 1 / 9 | 0 / 6 | **1 / 15** | 8 | 3 | 8 |
| **réparation** | 73 / 316 | 72 / 357 | **145 / 673 (21,5 %)** | 124 (18,4 %) | 103 | 105 |

**C'est la meilleure réparation au `g04m`, et au-dessus de F3 `g04m` (124)** ; la faute aussi (43 contre 36). Le poids `plafond:8000` est
donc la cause du recul de la faute (43 → 9 au `g04m`) et d'une grande part de celui de la réparation (145 → 103) ; il ne sert que l'ordre
(1 → 3 au `g04m`, 8 au `g2m`). Réparation par mutation (F3 `g04m` entre parenthèses) : comparaison 36 / 94 (32), condition niée 40 / 105 (47),
argument supprimé 34 / 268 (24), constante 13 / 67 (7), booléen 6 / 76 (8), renvoi 16 / 63 (6). Tâche par tâche contre F3 `g04m` : 71 réussies
par les deux, 74 par P5 aucun seul, 53 par F3 seul ; faute 33 / 10 / 3.

Les essais : tests verts au premier essai **95** (F3 132, P5 plafond 66) ; **68 réussites après un essai raté** (60 au deuxième, 3 au
troisième, 5 au-delà) ; 434 réparations à deux essais ou plus, dont 94 où le second est identique au premier ; 57 à la borne de 1 500 pas ;
relecture des notes 103 / 104 (99,0 %). Les trois causes du §3.2 sont là, plus faibles : **« rendu fait » à tort 99** (F3 8) — la cause (c) ne
vient donc pas du poids ; **26 exceptions** : 7 `noeud inexistant` (la note sur un `$k`, §5.4), **16 « état trop grand : 161 éléments »** —
un essai qui crée des nœuds sans les placer (`copier $141 $12 nom=mots`, `copier $142 $12 nom=mots`… jusqu'à `$145`) : chaque `$k` vivant est
une ligne de l'état, la borne de 160 est dépassée ; 1 tuée au délai, 1 argument illisible.

Lecture : sans poids, la répétition d'une faute (200 pas en médiane) est assez vue pour être imitée ; l'ordre, 1,7 % des pas, ne l'est pas.
Les modèles corrigés (§5.5) sont donc entraînés avec les deux poids, `aucun` et `plafond:8000`.

## 4. Pas 4 — la boucle fermée avec K essais

`poc/pilote/code_essais_boucle.py` (neuf) : `PiloteEssais` (l'état et le constructeur du trait `notes_pointables` ; `--essais-max K` : au-delà
de K essais ratés — un `lancer_tests` en échec après une écriture — seules `rembobiner` et `rendre` restent) ; `--k-versions K` : K trajectoires
tirées dans K versions (`reflexion.environnement.essais`, P4 §5), la première verte gardée. Vérifié : `EtatGrapheErreurs` relit
`env.erreurs_du_cadre[cadre]` à chaque construction et `action_lancer_tests` REMPLACE cette liste à chaque `lancer_tests` (environnement
l. 1246) : les faits du nouvel essai sont ceux du calque au pas suivant (la fenêtre, section ERREURS, lit la même liste : `fenetre.py` l. 183).

(mesures : réparation avec 1, 2, 3 essais ; coût du pas et par tâche)

## 5. Les corrections du recul (soir du 2 novembre)

Les trois causes du §3.2 et le défaut d'exécution, chacun corrigé derrière une option ou un trait, avec un test
(`tests/test_pilote_code_essais.py`, `test_a_…` à `test_d_…`). Un **trait** est un nom rangé avec les démonstrations et le modèle
(`traits.json`) : l'état et le constructeur du pilote lisent ces noms pour savoir quoi construire ; `TRAITS_CORRIGES` = les traits de P5
plus `essais_rates`, `masque_essais_rates`, `rendre_sur_vert`. Un **masque** est la liste des choix que le constructeur propose au réseau à
une décision : un choix retiré du masque ne peut pas être pris.

### 5.1 — (a) l'essai faux sort de la perte (`code_essais_entrainer --sans-essai-faux`)

Le solveur bruité pose `rec.essai_faux` pendant l'essai faux (`reflexion/solveur_bruite.py`) ; l'enregistreur l'écrit sur chaque pas
(`"essai faux"`). Sont marqués : pour un « mauvais site », la descente vers ce site et les écritures ; pour une « mauvaise correction au bon
site », les écritures seules (la descente est la juste). Ne sont PAS marqués : le `lancer_tests` rouge qui suit, la relecture de l'erreur,
`rembobiner`, tout le second essai. Avec `--sans-essai-faux`, les pas marqués ne sont pas chargés (ni au train ni au dev) : la perte
d'imitation ne contient plus « à cet état, écrire la valeur fausse ». Cas du §1.2 (le littéral `1` muté en `3`) : les deux pas
`copier $1 #210975 texte=3` et `remplacer #210975 $1` sortent de la perte ; `lancer_tests` (échec), `lire #2147483696`, `rembobiner`, la note
`texte=1` et l'essai juste restent. Sur l'essai de fumée (16 tâches), 33 pas marqués sur 267.

### 5.2 — (b) l'essai raté devient un fait, et ne se refait plus (traits `essais_rates`, `masque_essais_rates`)

`code_essais.SuiviDesEssais`, posé sur l'environnement par `installer_le_suivi` (qui enveloppe `env.agir` sur l'objet : le gel
`c62cd72` n'est pas modifié), suit les écritures de l'essai en cours de chaque cadre. Quand `rembobiner` jette un essai dont le dernier
`lancer_tests` était rouge, pour chaque `remplacer` et `renommer` de l'essai :
- un fait `essai_raté{cible, valeur_écrite}` est écrit dans le calque du cadre, dans la version de la TÂCHE (comme `note` : `rembobiner`
  ne l'efface pas) ; le type et le rôle `valeur_écrite` sont déclarés dans `schéma:réflexion` au premier usage (données) ;
- dans le calque de travail du pilote, le fait est une ligne (type `essai_raté`, texte = la valeur écrite, ex. « texte=1 »), avec une arête
  `essai_raté` du but du cadre vers lui et de lui vers le nœud visé, et des arêtes `même_valeur` vers les nœuds qui portent cette valeur ;
- la clé de l'écriture entre dans les clés bloquées du cadre. La **clé** d'une écriture est la suite de choix qui la construit
  (`code_etat.cles_de_l_action` : `copier $1 #261344 texte=1` → nœud #261344, attribut `texte`, valeur `1`, FIN), où un nœud créé dans
  l'essai (`$k`) est remplacé par la clé de l'opération qui l'a créé (les ids `$k` reviennent après `rembobiner`). Le masque
  (`ConstructeurEssais._sans_les_ecritures_ratees`) retire un candidat quand, avec lui, l'opération en cours aurait exactement la clé d'une
  écriture ratée (à FIN près) ; s'il ne restait aucun candidat, rien n'est retiré.

Ce qui est bloqué : le `remplacer` entier (cible + ce que son `$k` porte), le `renommer` (nœud + nom), et le `copier` qui a produit la valeur
quand il copiait la cible elle-même en changeant quelque chose. Une copie SANS changement n'est pas bloquée : elle sert souvent de partie à un
nœud créé (`copier $4 #210061`, puis `créer $5 opération_unaire opérande:$4 opérateur=not` — essai de fumée, une condition niée à remettre).

Cas réel (P5 `g04m`, `interface_generative.py:valeur_normalisee:71:condition_niée:3721`) : `copier $1 #261344 texte=1`, `remplacer #261344
$1`, tests rouges, `rembobiner` → fait `essai_raté{#261344, « texte=1 »}` ; au second essai, à la décision « valeur » de `copier $k #261344
texte=…`, le candidat `1` n'est plus proposé. Chez F3 `g2m` (§3.3), `renommer $2 #119640 titre` refait cinq fois aurait été arrêté au
second : la valeur `titre` du `renommer` de #119640 est bloquée.

### 5.3 — (c) `rendre fait` seulement après un test vert (trait `rendre_sur_vert`)

Dans une tâche de réparation, à la racine, le candidat « fait » de `rendre` n'est proposé que si le dernier `lancer_tests` du cadre est
vert et qu'aucune écriture ni `rembobiner` ne l'a suivi (`dernier_test_vert`, lu dans les faits `retour` du calque). Exemple : […,
`lancer_tests` → échec, `rembobiner`] → seul « échec » est proposé ; […, `lancer_tests` → ok, `essayer`] → « fait » et « échec ». Une tâche
peut encore être rendue « fait » à tort quand les tests passent sur une correction fausse (essai de fumée : `opérateur=and` écrit sur une
autre opération booléenne, tests verts, texte d'origine non retrouvé) : c'est une coïncidence des tests, pas de la règle.

### 5.4 — (d) la cible d'une note n'est jamais un nœud neuf (toujours actif)

Les 30 « noeud inexistant » de P5 `g04m` sont tous dans `noter` (pile relevée par la nouvelle clé `pile de l'exception` de
`code_boucle.episode`, rejouée sur 6 des 30 tâches) : le pilote note une valeur sur un `$k` créé dans l'essai (`lire #2164260870` puis
`noter … #2164260870`) ; le Journal du gel écrit la note dans la version de la tâche, où ce nœud de la version du CODE n'existe pas. Le
branchement D155 n'aide pas ici : sa correction (`env.morts`, D159, et `action_noter` qui rend une erreur) est dans l'environnement VIVANT,
et le jeu v3 tourne dans le gel. Correction côté pilote : quand le module takalaya n'a pas `version_dead_parts` (le module du gel, celui du
`.venv`), le constructeur retire de la décision « cible » de `noter` tout nœud d'id ≥ au premier id de version (`_cible_neuve`) ; avec le
module D159, rien n'est retiré.

### 5.5 — Première mesure : démonstrations `essais-v4`, `g04m` aucun corrigé (3 novembre, 00 h 08 → 02 h 15)

Les démonstrations `essais-v4` (6 ouvriers, 7 731 s) : les mêmes 2 042 réparations qu'`essais-v3`, avec les traits corrigés ; 1 002 essais
ratés devenus faits (0 refusé par takalaya) ; 3 083 pas marqués « essai faux » sur 31 540 ; 293 pas exclus (0,9 %, comme v3 : aucun
par les masques). Quatre modèles entraînés avec `--sans-essai-faux` (10 époques) : imitation de la réparation 91,7 % (`g04m` aucun), 90,1
(`g04m` plafond), 93,4 (`g2m` aucun), 92,4 (`g2m` plafond) — contre 87,4 à 89,4 en P5 : les pas retirés étaient les moins prévisibles.

**Boucle fermée `g04m` aucun corrigé** (1 041 tâches, 6 ouvriers, 4 520 s) :

| | P5 `g04m` aucun | corrigé (a)(b)(c)(d) | F3 `g04m` |
|---|---|---|---|
| réparation | 145 / 673 | **115 / 673** | 124 |
| tests verts au premier essai | 95 | **129** | 132 |
| réussies après un essai raté | 68 | **0** | 0 |
| après le premier essai rouge : `rembobiner`, `rendre` | 138 | **435** | — |
| seconds essais identiques au premier | 94 / 434 | **5 / 82** | 2 / 3 |
| borne de 1 500 pas | 57 | **10** | 43 |
| « rendu fait » à tort | 99 | **17** | 8 |
| exceptions (réparation) | 26 | **1** | 2 |
| faute | 43 / 82 | 34 / 82 | 36 |
| ordre | 1 / 15 | 2 / 15 | 8 |

Les corrections (b), (c), (d) font ce qu'elles visent : les seconds essais identiques tombent de 94 à 5, la borne de 57 à 10, les rendus
faits à tort de 99 à 17, les exceptions de 26 à 1 (les 5 230 essais ratés de la boucle sont devenus des faits ; le masque a retiré des
candidats 27 383 fois, dont 26 559 dans des `renommer`). La correction (a) aussi : le premier essai est vert 129 fois au lieu de 95. **Mais le
pilote ne fait plus de second essai : après son premier test rouge, il jette l'essai et rend « échec » (435 réparations sur 673).**

**Pourquoi (lu dans les démonstrations).** Dans `essais-v4`, un essai faux s'écrit SANS note (`aller au site`, écritures, `lancer_tests`
rouge) ; l'essai juste, lui, commence toujours par `noter valeur_retenue`. Le pilote corrigé, qui n'imite plus que l'essai juste, note
toujours avant d'écrire. Son état après un test rouge — « une note `valeur_retenue`, des écritures, un test rouge » — n'existe dans les
démonstrations que pour les 20 tâches que le solveur rate, qui finissent par `rembobiner`, `rendre échec`. Le pilote de P5, qui imitait
aussi l'essai faux (sans note), arrivait au test rouge dans l'état des essais faux, et y apprenait la suite : relire, rembobiner,
retenter. **Correction (a')** (`solveur_bruite.note_d_un_essai`, option `--noter-l-essai-faux` de `code_essais_demonstrations`) : l'essai
faux note d'abord SA valeur (fausse) — `noter valeur_retenue #210975 texte=3` avant `copier $1 #210975 texte=3` —, pas marqué « essai faux »
(hors de la perte) ; et les tâches que le solveur rate sont écartées des démonstrations (`--garder-les-echecs` pour les garder). Un test
(`test_a_prime_l_essai_faux_note_sa_valeur`).

**Le remplacement à 0 / 33 (et la faute) : l'état des autres familles.** Le corrigé rate les 33 remplacements (P5 `g04m` plafond 28).
Rejoué sur 8 d'entre eux : P5 `g04m` 5 / 8 avec le code d'aujourd'hui (comme dans sa boucle) ; corrigé 0 / 8, et 0 / 8 sans les traits
neufs. En rejouant la démonstration de `remplacement:…modification.py:assertion_de_d1899` pas à pas (`scratchpad/essais/diag_rempl.py`),
l'état reconstruit a les mêmes lignes que celui de la démonstration mais **4 à 8 arêtes de plus** dès la première note : les démonstrations
du remplacement (comme celles de la faute, de l'ordre, du paramètre…) viennent de F3 (`code-v3-graphe`), faites SANS le trait
`notes_pointables` ; en boucle fermée P5 leur donnait ce trait (arêtes `même_valeur` d'une note vers les nœuds de même nom, candidats de
note en tête). Au pas 7, P5 `g04m` écrit encore `créer $2 nom dans=#40109 nom=assertion_de_d1899_enveloppe` ; le corrigé écrit
`copier $2 #40133 importé#2:#40109`. **Correction** (`code_essais.traits_de_la_tache`) : les traits de l'état `notes_pointables` et
`essais_rates` ne valent que pour la réparation, la seule famille dont les démonstrations les portent ; les masques restent pour toutes.
Rejoué : corrigé 5 / 8 (P5 5 / 8). Ce défaut touchait déjà les boucles de P5 (§3.2–3.4 : remplacement 28 et 24 contre 33 en F3) ; sa
part dans leurs chiffres n'est pas mesurée.

La boucle `g2m` plafond corrigé a été arrêtée à 150 / 1 041 (état non filtré, essai faux sans note : à refaire).

### 5.6 — Seconde mesure : démonstrations `essais-v5`, état filtré par famille

Démonstrations `essais-v5` (6 ouvriers, 7 140 s) : 2 042 réparations, 973 bruitées, chaque essai faux précédé de sa note fausse ; 20 échecs
du solveur et 29 « fait par un essai faux » écartés ; 32 193 pas, 4 026 marqués essai faux, 492 exclus (1,5 % : surtout la note fausse
d'un argument supprimé qui nomme un natif — `argument#1=str` —, hors de la grammaire de `noter` ; ces pas-là sont hors de la perte de
toute façon). Imitation (10 époques, `--sans-essai-faux`) : réparation 92,1 % (`g04m` aucun), 92,9 (`g2m` aucun), 92,2 (`g2m` plafond).

**Boucle `g04m` aucun v5** (1 041 tâches, 9 679 s, finie à 08 h 22) — avant la correction complète de (d), voir plus bas :

| | P5 `g04m` aucun | corrigé v4 | **v5** | F3 `g04m` |
|---|---|---|---|---|
| réparation | 145 | 115 | **149 / 673 (22,1 %)** | 124 |
| tests verts au premier essai | 95 | 129 | **137** | 132 |
| réussies après un essai raté | 68 | 0 | **24** | 0 |
| après le premier essai rouge : relire puis `rembobiner` | 341 + 48 + 37 | 37 + 25 | **522** | — |
| seconds essais identiques au premier | 94 / 434 | 5 / 82 | **18 / 524** | 2 / 3 |
| borne de 1 500 pas | 57 | 10 | 38 | 43 |
| « rendu fait » à tort | 99 | 17 | 40 | 8 |
| exceptions (réparation) | 26 | 1 | 35 | 2 |
| faute | 43 | 34 | **16** | 36 |
| ordre | 1 | 2 | **0** | 8 |
| les 367 | — | 262 | **283** | 311 |

(a') rend le second essai : après son premier test rouge, le pilote relit l'erreur et jette l'essai (522 fois) au lieu d'abandonner ; 24
réparations réussissent au deuxième ou troisième essai ; le premier essai reste bon (137) ; remplacement 32 / 33, paramètre 110 / 110 (filtre
par famille). Mais 425 réparations vont à quatre essais ou plus sans succès, et deux défauts de (d) restaient :
1. `noter` : le filtre retirait aussi les FAITS de la tâche (une erreur, une note : leurs ids sont ceux de la version de la tâche, au-dessus
   du seuil) — 41 883 candidats retirés, 30 à 38 par tâche de faute ; le pilote notait autre chose que ce qu'il avait appris (la faute
   diverge de P5 sur la valeur d'une `noter hypothèse` dans 23 de ses 29 tâches perdues). Corrigé : seul un nœud de la version du code
   est retiré (`_cible_neuve` : id ≥ seuil ET pas dans `env.visibles`).
2. 10 `noeud inexistant` venaient de `membres` : son fait `à_faire` vise un membre créé dans l'essai (pile relevée). Corrigé dans
   l'enveloppe d'`env.agir` (`installer_le_suivi`, posée par le pilote sur toute tâche) : une exception « noeud inexistant » du gel devient
   une action refusée (« erreur : noeud inexistant … »), comme dans l'environnement vivant ; comptée (`actions refusées (noeud inexistant)`).
Restent 16 « état trop grand » (un essai qui crée plus de 160 nœuds sans les placer).

Les boucles sont refaites avec ces deux corrections (`pilote.essais-v5d-*`) : `g04m` aucun, `g2m` aucun, `g2m` plafond.

### 5.7 — Les boucles v5d (3 novembre, 08 h 25 → …)

| | F3 `g04m` | P5 `g04m` aucun | **v5d `g04m` aucun** | F3 `g2m` | P5 `g2m` plafond | **v5d `g2m` aucun** | cible |
|---|---|---|---|---|---|---|---|
| **réparation** | 124 | 145 | **149** | 154 | 105 | **180 / 673 (26,7 %)** | > 269 |
| tests verts au premier essai | 132 | 95 | 135 | 170 | 64 | 146 | |
| réussies après un essai raté | 0 | 68 | 26 | 0 | 56 | **51** | |
| tâches à ≥ 2 essais | 66 | 434 | 526 | 3 | 282 | 511 | |
| seconds essais identiques au premier | 2 | 94 | **18** | 2 | 31 | **2 / 511** | |
| borne de 1 500 pas | 43 | 57 | 43 | 1 | 24 | **357** | |
| « rendu fait » à tort | 8 | 99 | 44 | 16 | 25 | 61 | |
| exceptions (réparation) | 2 | 26 | 24 | 2 | 0 | 14 | |
| **faute** | 36 | 43 | **16** | 44 | 27 | **41** | ≥ 60 |
| **ordre** | 8 | 1 | **0** | 0 | 8 | **1** | ≥ 6 |
| **les 367** | 311 | — | 283 | 314 | 295 | **309** | ≥ 321 |

Exceptions des v5d : « état trop grand » 14 et 2, tuées au délai 7 et 12, 2 « argument illisible » ; plus aucune « noeud inexistant »
(7 069 et 1 370 actions refusées à la place, surtout `membres` répétés jusqu'à la borne). Relecture des notes 91,7 % et 97,1 %.

**`g2m` aucun v5d est la meilleure réparation mesurée : 180 / 673** (F3 `g2m` 154, +26), avec la faute au niveau de F3 (41 contre 44) et
les 367 à 309 (F3 314). Le pilote ne rend presque plus « échec » : 357 réparations vont à la borne de 1 500 pas (le pas médian d'une
réparation est 1 501) ; chaque essai raté devient un fait (19 896) et le masque retire la même écriture (497 699 candidats de `renommer`,
159 572 de `copier` retirés) : il essaie autre chose, encore et encore, sans savoir s'arrêter. 15 136 essais au-delà du premier, dont 908
identiques au précédent (6 %), 1 719 déjà joués plus tôt dans la tâche (11 % : le masque ne bloque que la dernière forme d'une écriture
ratée quand l'essai en a plusieurs). Par mutation (F3 `g2m`) : condition niée 58 / 105 (40), comparaison 42 / 94 (35), argument supprimé
41 / 268 (50), constante 19 / 67 (0), renvoi 12 / 63 (14), booléen 8 / 76 (15). Coût : 19 815 s la boucle (5 h 30, la borne).

**La faute du `g04m` (16) et l'ordre (0 et 1)** : la faute du `g04m` v5 tombe de 43 à 16 sans que l'état de la faute ait changé (filtre
par famille : état de F3) ; elle diverge de P5 sur la valeur d'une `noter hypothèse fonction_fautive=…` (23 tâches sur 29) — la tête de valeur
est partagée avec la réparation, dont les notes v5 sont plus nombreuses et pointées. Au `g2m`, la même cause ne coûte que 3 tâches. L'ordre
reste à 0–1 sans poids de famille (8 / 15 avec `plafond:8000` en P5 `g2m`).

**`g2m` plafond v5d** (1 041 tâches, 11 512 s, finie à 18 h 31) : réparation **170 / 673** (premier essai vert 148, 42 réussites après un
essai raté, seconds essais identiques 7 / 515, borne 43, rendu fait à tort 51, exceptions 17 dont 14 « état trop grand ») ; **faute 18 / 82,
ordre 2 / 15** ; paramètre 110, renommage 87, remplacement 33 / 33, nom mort 40 ; **les 367 : 290**. Le poids `plafond:8000` ne rend plus
l'ordre (8 en P5 `g2m`, 2 ici) et coûte la faute (41 → 18) : la réparation pèse plus dans `essais-v5` (32 193 pas) et ses traits d'état
aussi. **Retenu pour la suite : `g2m` aucun v5d** (réparation 180, faute 41, les 367 309).

### 5.8 — La borne d'essais et les K versions, sur `g2m` aucun v5d (réparation, 673 tâches)

`--essais-max K` : au-delà de K essais ratés dans le cadre (un `lancer_tests` rouge après une écriture), le constructeur ne propose plus que
`rembobiner` et `rendre` (§4). Sans borne, la politique décide seule (§5.7 : 357 tâches vont alors à la borne de 1 500 pas).

| essais au plus | réparation | dont au 1ᵉʳ essai | après un essai raté | borne de 1 500 pas | rendu fait à tort | secondes |
|---|---|---|---|---|---|---|
| 1 | 129 / 673 (19,2 %) | 129 | 0 | 1 | 17 | 2 166 |
| 2 | 159 / 673 (23,6 %) | 129 | 30 | 3 | 26 | 2 107 |
| 3 | 162 / 673 (24,1 %) | 129 | 33 | 12 | 35 | 2 152 |
| sans borne | 180 / 673 (26,7 %) | 129 | 51 | 357 | 61 | 19 815 (toutes familles) |

Le deuxième essai rapporte 30 réparations, le troisième 3, les essais suivants (4 à plusieurs dizaines) 18 de plus, pour neuf fois le temps.
Les « rendus faits à tort » restants ont tous un test vert (règle (c)) : la correction écrite passe les tests sans remettre le texte
d'origine (une coïncidence des tests ; ex. un `and` écrit sur une autre opération booléenne, §5.3).

**K versions : non mesuré.** `--k-versions 2 --temperature 0.7` lancé à 20 h 18 sans borne d'essais, arrêté à 20 h 35 (chaque version peut
aller à 1 500 pas : estimé 8 à 10 h), relancé avec `--essais-max 2` à 20 h 35, **arrêté par pid à 20 h 45** sur la décision de
l'utilisateur transmise par le coordinateur (« d'abord tout concevoir, puis UNE seule passe de tests ») : aucun résultat écrit (la boucle
était encore dans sa préparation).

## 6. Le journal du travail

- 11 h 50 — lecture (CLAUDE.md, PLAN-REFLEXION §20–22, PLAN-INTELLIGENCE §4 P4 et §6, rapports P4 §4 / §5 / §7 / §9, F3 §2 / §5 / §8, F2
  corrections §1 / §2) ; le code : `solveurs.py` (`solveur_reparation`, `ops_de_correction`, `joueur_de_correction`), `environnement.py`
  (`essais`, `branche`, `action_lancer_tests`, `ecrire_les_traces`, `action_noter`), `code_graphe_erreurs.py`, `code_demonstrations.py`,
  `code_entrainer.py`, `code_boucle.py`, `code_etat.py` (`_valeurs_des_visibles`, `_valeurs_de_copie`, `suivre`), `code_typee.py` (`valeurs`),
  `code_graphe.py`. Machine : charge 1,0, 45 Go disponibles, carte 1,4 Go / 16 ; l'autre agent : 8 ouvriers + un entraînement ; disque
  1,1 To libres. Tests de référence : 87 verts, 11 sautés (`-k "pilote or reflexion"`).
- 12 h 00 — `solveur_bruite.py` écrit ; essai de fumée sur le petit projet des tests P4 : les six sortes de mutation, un essai faux puis le
  juste, texte d'origine retrouvé ; deux défauts corrigés (l'opérande d'une négation hors du masque après `rembobiner` → `aller_au_site` ;
  la constante écrite en JSON `"2"` hors de la grammaire typée → nue).
- 12 h 20 — `code_essais.py`, `code_essais_demonstrations.py`, `code_essais_entrainer.py`, `code_essais_boucle.py`, 4 tests verts.
- 12 h 30 → 14 h 33 — démonstrations `essais-v3` (6 ouvriers). Chaîne en fond (`scratchpad/essais/chaine.sh`) : entraînements `g04m`
  plafond (14 h 40), `g04m` aucun (14 h 52), `g2m` plafond (15 h 00) ; boucle `g04m` plafond 15 h 00 → 17 h 51 ; puis boucle `g2m`, puis
  `g04m` aucun (réparation, ordre, faute). Arrêt de l'agent précédent (limite d'usage) ; reprise par un nouvel agent à 18 h 00.
- 18 h 00 → 18 h 30 — lecture de la boucle `g04m` (§2.3, §3.2) : `code_graphe_erreurs` par mutation, `relecture_notes.py`, et trois scripts
  de lecture neufs dans le scratchpad (`profil.py` : issue de chaque tâche ; `essais_repetes.py` : essais identiques au précédent, essai du
  premier vert ; `comparer.py` : deux boucles tâche par tâche). Pendant la chaîne, rien n'est tiré d'`origin/main` (6 commits d'avance qui
  touchent `code_graphe.py`, `code_graphe_erreurs.py`, `environnement.py`, `module.py`, importés par la chaîne) : le rapport est poussé sur la
  branche `p5-rapport`.
- 20 h 30 → 21 h 58 (2 novembre) — reprise par un troisième agent : lecture de `g2m` plafond (§3.3) ; les corrections (a)(b)(c)(d) écrites
  dans un arbre de travail séparé tiré d'`origin/main` (la chaîne importait `poc/`) ; essais de fumée (démonstrations sur 8 puis 16 tâches,
  boucle sur 6 tâches avec `--traits-en-plus`) ; un défaut du masque trouvé à la fumée (une copie sans changement, partie d'un nœud créé,
  bloquée : `copier $4 #210061` puis `créer … opérande:$4`) et corrigé ; 4 tests. 21 h 58 : fin de la chaîne ; `git pull --rebase`, push,
  branche `p5-rapport` supprimée, corrections reportées sur `main` ; lecture de `g04m` aucun (§3.4).
- 21 h 58 → 02 h 15 — démonstrations `essais-v4`, quatre entraînements, boucle `g04m` aucun corrigé (§5.5) : abandon après le premier test
  rouge (435) et remplacement à 0 / 33.
- 02 h 15 → 04 h 37 — diagnostics : P5 `g04m` 5 / 8 remplacements avec le code du jour, corrigé 0 / 8 avec ou sans traits neufs ; rejeu pas à
  pas (`diag_rempl.py`) : 4 à 8 arêtes de plus que la démonstration ; filtre des traits par famille → 5 / 8. (a') codé, 1 test ; boucle `g2m`
  plafond corrigé arrêtée à 150 / 1 041 (par pid) ; démonstrations `essais-v5`.
- 04 h 37 → 08 h 22 — trois entraînements v5, boucle `g04m` aucun v5 (§5.6) ; deux restes de (d) corrigés (note sur un fait de la tâche,
  `noeud inexistant` de `membres`) ; boucle `g2m` aucun v5 arrêtée au départ.
- 08 h 25 → 18 h 31 — boucles v5d `g04m` aucun, `g2m` aucun (5 h 30 : 357 tâches à la borne), `g2m` plafond (§5.7).
- 18 h 31 → 20 h 18 — `--essais-max 1 / 2 / 3` (§5.8). 20 h 18 : K = 2 versions sans borne d'essais lancé, arrêté à 20 h 35 (chaque version
  peut aller à 1 500 pas : estimé 8 à 10 h) ; relancé avec `--essais-max 2` dans chaque version.
- 20 h 45 — décision de l'utilisateur (par le coordinateur) : plus aucune boucle de mesure, une seule passe de tests à la fin. La boucle K = 2
  est arrêtée par pid (rien d'écrit) ; tout ce qui est mesuré plus haut est gardé dans `poc/data/mesures/pilote.essais-*`.

## 7. Ce qui n'a pas été fait

**PRÊT POUR LA PASSE : `poc/data/modeles/pilote-essais-v5-g2m-aucun.pt`, options `python -m pilote.code_essais_boucle --modele
data/modeles/pilote-essais-v5-g2m-aucun.pt --splits dev,test --processus 6` (traits du modèle : `typee, graphe, erreurs, notes_pointables,
essais_rates, masque_essais_rates, rendre_sur_vert` ; filtre par famille et (d) toujours actifs) ; variantes à passer dans la même passe :
`--familles réparation --essais-max 3` (162 / 673 mesuré, 36 min) et `--familles réparation --essais-max 2 --k-versions 2 --temperature 0.7`
(non mesuré).** Démonstrations : `poc/data/jeux/pilote/essais-v5/` ; entraînement : `code_essais_entrainer --taille g2m --poids aucun
--essais data/jeux/pilote/essais-v5 --sans-essai-faux`.

- **Les cibles** : réparation > 269 / 673 (atteint 180), faute ≥ 60 (41), ordre ≥ 6 (1 avec le modèle retenu, 2 avec `plafond`), les 367
  ≥ 321 (309). L'ordre ne revient pas : sans poids il est 1,7 % des pas, avec `plafond:8000` la faute s'effondre (18) sans que l'ordre suive.
- **Savoir s'arrêter** : sans borne, `g2m` aucun v5d mène 357 réparations à 1 500 pas (5 h 30 la boucle) ; la borne `--essais-max 3` garde
  162 des 180 en 36 minutes. Une règle apprise de l'arrêt (rendre « échec » après N essais différents ratés) n'est pas faite.
- **Les écritures ratées à plusieurs opérations** : le masque bloque la dernière forme d'un `remplacer` ; 11 % des essais au-delà du premier
  rejouent un essai plus ancien que le précédent.
- **« État trop grand »** (14 à 16 tâches par boucle) : un essai qui crée plus de 160 nœuds sans les placer ; pas de borne sur les `$k` non
  placés.
- **La faute du `g04m` v5** (16, contre 43 en P5) : cause non isolée (la tête de valeur partagée avec la réparation est l'hypothèse).
- **Les ablations** de chaque correction prise seule (a, b, c, d) : non mesurées une à une ; les options existent (`--sans-traits`,
  `--traits-en-plus`, `--sans-essai-faux`, `--noter-l-essai-faux`, `--garder-les-echecs`).
- **Les boucles de P5 (§3)** ont tourné sans le filtre des traits par famille : leurs chiffres hors réparation sont à relire avec cette réserve.

## 8. À takalaya

- **Une version posée sur la tête d'une autre et des faits qui visent un nœud de la version du code** (D158, D159) : le gel du jeu v3 a le
  module d'avant ; les tâches v3 refusent toute note ou `à_faire` sur un `$k` (7 069 actions refusées dans une boucle). Un gel v4 du jeu de
  réflexion avec le module D155–D159 rendrait ces actions possibles.
- **Le fait `essai_raté`** est déclaré par le pilote dans `schéma:réflexion` au premier usage (type, rôle `valeur_écrite`, gabarit) : à
  ranger dans le schéma de l'environnement vivant si la règle est gardée.

## 9. Commits

`main` : 180cc9f (rapport §3.2, rebasé de 3397083), a4355e1 (corrections (a)(b)(c)(d), 4 tests, §3.3), 8cbae6b (§3.4, §0), b93d134 (première
mesure, (a'), filtre par famille, 1 test), be74c37, 0134351 ((d) complété, §5.6), 17abaf5, d831ac9 (§5.7) ; puis §5.7 `g2m` plafond, §5.8,
ce journal et les plans (commits suivants).
