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

(à compléter au fil des pas ; les sections 1 à 4 expliquent chaque chiffre)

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

(à écrire : une fonction mutée réelle du dev, la trajectoire F3 du pilote, la démonstration bruitée)

### 1.3 — Les mesures

(part des démonstrations à ≥ 2 essais, longueur, pas exclus)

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

(part des écritures qui reprennent la note, démonstrations et boucle fermée)

## 3. Pas 3 — le poids des familles

`poc/pilote/code_essais_entrainer.py` (neuf) : le train est assemblé de `code-v3-graphe` (toutes les familles sauf la réparation) et de
`essais-v3` (la réparation du solveur bruité), avec le vocabulaire étendu ; à chaque époque l'ordre des pas est tiré PAR FAMILLE
(`ordre_par_famille`) : `aucun` (tout, mélangé : `code_entrainer`), `plafond:N` (au plus N pas par famille, sans remise, tirés à neuf à
chaque époque), `egal` (chaque famille le même nombre de pas, avec remise pour les petites). Aucune tâche retirée.

(mesures : les 367 par famille, la réparation / 673, g04m puis g2m)

## 4. Pas 4 — la boucle fermée avec K essais

`poc/pilote/code_essais_boucle.py` (neuf) : `PiloteEssais` (l'état et le constructeur du trait `notes_pointables` ; `--essais-max K` : au-delà
de K essais ratés — un `lancer_tests` en échec après une écriture — seules `rembobiner` et `rendre` restent) ; `--k-versions K` : K trajectoires
tirées dans K versions (`reflexion.environnement.essais`, P4 §5), la première verte gardée. Vérifié : `EtatGrapheErreurs` relit
`env.erreurs_du_cadre[cadre]` à chaque construction et `action_lancer_tests` REMPLACE cette liste à chaque `lancer_tests` (environnement
l. 1246) : les faits du nouvel essai sont ceux du calque au pas suivant (la fenêtre, section ERREURS, lit la même liste : `fenetre.py` l. 183).

(mesures : réparation avec 1, 2, 3 essais ; coût du pas et par tâche)

## 5. Le journal du travail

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

## 6. Ce qui n'a pas été fait

(à compléter)

## 7. À takalaya

(à compléter)

## 8. Commits

(à compléter)
