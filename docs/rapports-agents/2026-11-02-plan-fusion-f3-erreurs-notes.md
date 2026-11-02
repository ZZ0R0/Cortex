# PLAN-FUSION F3 — les faits d'erreur et les notes de P4 comme nœuds du calque de travail (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 2 novembre à 01 h 30 par le coordinateur. Périmètre : `poc/pilote/code_graphe_erreurs.py` (neuf), ajouts dans
`poc/pilote/code_graphe.py`, `code_etat.py`, `code_demonstrations.py`, `code_entrainer.py`, `code_boucle.py` ; `poc/tests/test_pilote_code_graphe_erreurs.py`.
Rien dans `takalaya/`, `poc/trous/`, `poc/connaissance/` ; `poc/reflexion/` non modifié.

**De quoi on parle.** Le pilote à graphe (F2, `code_graphe.py`) lit à chaque pas un CALQUE DE TRAVAIL : les nœuds de takalaya que la
fenêtre montre, leurs voisins (parent, parties, calque, fichier, appelants) et les arêtes réelles entre eux ; un réseau propage trois tours
de messages le long des arêtes, puis décide. P4 (`poc/reflexion/`, 1ᵉʳ novembre) a donné à l'environnement de réflexion des FAITS nouveaux
dans le calque de la tâche : `note{sorte, cible, valeur}` (écrit par l'action `noter`), et, quand un test est rouge, `erreur_de_test{test,
exception, message, obtenu, attendu, fichier, ligne, fonction, cible, site}`, `cadre_d_erreur{rang, fichier, ligne, fonction, cible, site}`
(≤ 8 par erreur), `valeur_locale{nom, valeur}` (≤ 20). Avant F3, le pilote à graphe voyait une erreur comme une ligne de texte de la fenêtre
(son type était un symbole inconnu, ses 16 premiers jetons = le chemin du test), et ses parties `cible` / `site` / `cadre#k` / `locale#k`
n'étaient des arêtes qu'avec un rôle inconnu. F3 : chaque fait de P4 devient un nœud du calque avec une ligne propre (type, sorte de note,
rang du cadre, nom, texte = message / valeur), ses parties deviennent des arêtes nommées (`cible`, `site`, `cadre#k`, `locale#k`), le but du
cadre est relié à ses notes et à ses erreurs (`note`, `erreur`), et le pilote gagne l'action `noter`.

## 0. Chiffres bruts

(les sections 1 à 6 expliquent chaque chiffre)

**Démonstrations** `code-v3-graphe` (gel `c62cd72` = le jeu v3 de P4, traits `typee,graphe,erreurs`, train + dev, 6 ouvriers, 2 h 25) : 3 642
tâches dont **2 042 / 2 042 réparations refaites** depuis le jsonl ; **120 801 pas, 2 297 exclus (1,9 %)** — erreur injectée 670, `noter` valeur
absente 596 (la liste des valeurs coupée à 384 : corrigé après coup, §2), `noter` clé `rang` 75 (4 paires : corrigé), `copier` d'un entier 217
(limite de P1), fautes de frappe des variantes 208. Calque d'un pas de réparation : 64 nœuds, 214 arêtes, **10 faits en médiane (67 au plus)**.

**Imitation** (dev forcé, 22 131 pas) : `g04m` 0,53 M **96,93 %** ; `g2m` 2,29 M **97,50 %** ; `g2m` ablation `sans_aretes_de_faits` **97,00 %**.

**Boucle fermée** (dev + test, 6 ouvriers, numpy ; réussite = juge ET texte d'origine) :

| | faute / 82 (cible 60, F2 g2m 45) | les 367 (F2 g2m 321) | réparation dev / 316 | réparation test / 357 | réparation total / 673 (solveur 99,3 %) |
|---|---|---|---|---|---|
| `g04m` F3 | **36** | **311** (ordre 8 / 15) | 55 (17,4 %) | 69 (19,3 %) | **124 (18,4 %)** |
| `g2m` F3 | **44** | **314** (ordre **0 / 15**, le reste 270 / 270) | 80 (25,3 %) | 74 (20,7 %) | **154 (22,9 %)** |
| `g2m` ablation (faits sans arêtes) | **42** | — | 75 (23,7 %) | 68 (19,0 %) | **143 (21,2 %)** |

Réparation `g2m` par mutation : condition niée 40 / 105, comparaison 35 / 94, renvoi 14 / 63, booléen 15 / 76, argument supprimé 50 / 268,
constante 0 / 67 ; ligne fautive dans les faits : oui 59 / 304 (19,4 %), non 95 / 369 (25,7 %). 93 % des échecs : un seul essai puis
`rendre échec`. **Ce que les arêtes des faits apportent (ablation, même réseau, mêmes démonstrations) : +2 fautes, +11 réparations (+1,6
point), et 16 « rendues fait mais fausses » au lieu de 43** — l'ordre de grandeur du bruit d'une graine d'entraînement (F2 : ± 2,6 sur 367).

**Coût du pas** : sur une réparation profilée (un processus) **8,9 ms médiane, p95 14,3** (état 4,6, réseau 3,2, fenêtre 1,3) — comme F2 (10,5) ;
en boucle sous charge (6 ouvriers + entraînement + deux agents) 18 à 19 ms médiane, p95 250 à 270 (les fenêtres de la faute).

**Non fait** : les démonstrations des familles à notes refaites avec le constructeur corrigé (lancées puis arrêtées : les 6 ouvriers à la
chaîne des boucles) ; le réentraînement sur ces démonstrations ; une seconde graine ; l'ablation sur `g04m` et sur les autres familles.

## 1. Le branchement (ce qui est codé)

### 1.1 — Où en était F2 devant un fait de P4

Dans `EtatGraphe` (F2), un fait visible de la fenêtre (une ligne `#2147483660 erreur_de_test …` de la section ERREURS) était déjà un
élément pointable : `Etat._construire` en fait une ligne par `ligne_de_noeud`, et `_etendre` lit ses parties par `env.parties(n)` →
`parties_visibles` (cible, site, cadre#k, locale#k), donc les cadres et les valeurs locales entraient déjà dans le calque comme voisins.
Mais : (a) le symbole de type `type:erreur_de_test` n'était pas dans le vocabulaire (`amorcer` ne prend que les types de `schéma:python`) →
l'inconnu (1) ; (b) le texte court était le rendu coupé à 60 caractères (« erreur_de_test tests/test_voisinage.py::test_une_autre_… ») :
les 16 jetons ne disaient que le chemin du test, jamais l'exception ni les valeurs ; (c) les rôles `cadre`, `locale` n'étaient pas des
symboles d'arête (`amorcer_graphe` : rôles du schéma + `ROLES_DE_TACHE`) → arêtes de rôle 0 (inconnu) ; (d) un cadre d'erreur ajouté comme
voisin n'avait pas ses propres parties (`cible`, `site`) : `_etendre` ne descend pas dans les voisins ; (e) les notes et les erreurs
absentes de la fenêtre (une 3ᵉ erreur, une 5ᵉ note) n'étaient nulle part ; (f) rien ne reliait le but du cadre à ses erreurs et à ses
notes ; (g) `noter` n'était pas une sorte du constructeur (`SORTES_CONNUES`, `SORTES_DU_PILOTE` gelée à 21).

### 1.2 — Ce que F3 ajoute (`poc/pilote/code_graphe_erreurs.py`)

- `EtatGrapheErreurs(EtatGraphe)` : `ligne_de_fait(n)` pour tout nœud de `env.visibles` — symboles `type:<fait>` et `note:<sorte>` (ou le
  rôle d'arrivée), catégories (rang du cadre / de la locale, nombre de parties), nom = `env.nom_de` (le test, la fonction du cadre, le nom de
  la variable, la sorte de la note), texte = « exception message obtenu X attendu Y » / « fichier l. ligne » / la valeur locale / la valeur de
  la note, en 16 jetons du BPE du pilote (comme les noms des nœuds du code). `_lier_les_faits_de_p4` : but du cadre → ses notes (`note#k`,
  les 8 dernières) et ses erreurs (`erreur#k`, 3 au plus) ; puis, en largeur depuis chaque fait du calque, ses parties (`cible`, `site`,
  `cadre#k` ≤ 8, `locale#k` ≤ 12), y compris celles d'un cadre. Un fait ajouté comme voisin est pointable par sa ligne (`index_du_noeud`).
  `indices_de_faits` : les lignes qui sont des faits (écrites dans chaque pas de démonstration sous la clé `faits`).
- `ConstructeurErreurs(ConstructeurTypee)` : les sortes du jeu v3 (`SORTES_DU_PILOTE_V3`, `noter` en plus des 21 ; `op:déplacer` non écrit) ;
  `noter` en quatre décisions : `mode` (la sorte : `note:hypothèse`…), `cible` (les éléments typés du masque `permis["noter"]["cibles"]`, ou
  « - »), puis au plus 3 fois `clé` (parmi 16 clés fermées, `argument#1…#4` avec leur rang ; une clé n'est proposée que si elle a au moins une
  valeur) et `valeur` (`valeurs_d_un_mot(clé)` : les valeurs du but, les noms des nœuds visibles, les constantes `val:clé=valeur` du train —
  les paires des notes du train sont comptées dans le vocabulaire), puis FIN. `cles_de_noter` relit l'action d'un solveur en clés.
- `amorcer_erreurs` : les symboles neufs (4 types, 4 rôles d'arête × 2, `sorte:noter`, 4 sortes de note, 16 clés).
- Le jeu v3 côté pilote : `taches_de_reparation_du_jeu` refait les 2 400 tâches `réparation` depuis les lignes du jsonl (le texte muté par
  `mutations_de` — même sorte, même ligne, même octet → même preuve) ; `controle_de_reparation` refait les tests cassés par `recherche.tuer`
  (deux pytest en cache) dans l'ouvrier.
- Ablation `sans_aretes_de_faits` : `_arete` refuse toute arête dont une extrémité est un fait ; à l'entraînement, `retirer_les_aretes_de_faits`
  fait le même retrait sur les arêtes d'un pas gardé (`compacter`, par les indices `faits`). Les lignes ne changent pas.

Ajouts (en ajout seulement) : `code_etat.cles_de_l_action` (`noter`), `ABLATIONS`, `TRAITS` ; `code_graphe.etat_de` (trait `erreurs`) ;
`code_demonstrations` (`valeurs_du_jeu` compte les paires des notes, `vocabulaire_du_jeu(erreurs=)`, `en_tableaux` écrit `faits`,
`constructeur_de` → `ConstructeurErreurs`, `EnregistreurDuPilote.noter`, `monde_de_la_tache` pour la réparation, `preparer("v3")`, `--jeu v3`,
`--splits`) ; `code_entrainer.compacter` (l'ablation) ; `code_boucle` (`--jeu v3`, vocabulaire `code-v3-graphe`).

### 1.3 — Le calque avant / après sur une tâche de réparation réelle

Tâche du dev v3 `réparation:poc/ingestion/regles/voisinage.py:autre_parente.parente:217:comparaison:15613` : dans `parente(k)`, la
comparaison `m.gouverneur == k` a été mutée en `!=` ; le test `tests/test_voisinage.py::test_une_autre_parente_accolee` échoue par
`AssertionError assert None == 'brother'` (la trace ne passe que par le test : « ligne fautive dans la trace » = non). Le solveur joue 14 pas :
`lancer_tests`, `lire #erreur`, `noter hypothèse #parente fonction_fautive=parente`, cinq `lire` pour descendre au site, `noter valeur_retenue
#210990 opérateur===`, `copier`, `remplacer`, `lancer_tests`, `essayer`, `rendre fait`. Avec le MÊME vocabulaire (celui de F3, pour isoler la
structure), le calque de travail à chaque pas :

| pas | action | F2 `EtatGraphe` : nœuds / arêtes | F3 `EtatGrapheErreurs` : nœuds / arêtes | faits dans le calque |
|---|---|---|---|---|
| 3 | `lire #210952 corps#2` | 45 / 144 | 45 / 148 | 6 (1 erreur, 1 cadre, 3 locales, 1 note) |
| 4 | `lire #211002 condition` | 49 / 170 | 49 / 178 | 6 |
| 7 | `lire #210996 opérande#1` | 49 / 176 | 49 / 184 | 6 |
| 8 | `noter valeur_retenue #210990 opérateur===` | 46 / 160 | 46 / 168 | 6 |
| 9 | `copier $1 #210990 opérateurs#1="=="` | 47 / 164 | 47 / 174 | 7 (+ la 2ᵉ note) |
| 13 | `rendre fait` | 48 / 168 | 48 / 176 | 7 |

Même nombre de nœuds (les parties d'un fait de la fenêtre étaient déjà des voisins en F2, §1.1) ; +4 à +10 arêtes : `erreur#1` du but vers
l'erreur, `note#k` du but vers chaque note, et les parties du cadre (ici le cadre est le test lui-même : `cible` → `test_une_autre_parente_
accolee`, `site` → l'assertion `assert v.autre_parente(mots, k) == "brother"`). Ce qui change le plus n'est pas le compte : c'est le CONTENU
des lignes (type connu, texte = « AssertionError assert None == 'brother' obtenu None attendu 'brother' », « titre = 'Robin Gibb' »,
« k = 10 ») et le rôle des arêtes (`cadre#1`, `locale#1…3` au lieu de l'inconnu). Extrait lisible du calque au pas 8 (46 nœuds, les faits
marqués) :

    0 #210952 fonction parente « def parente(k: int) -> str | None: »
    1 #2147483667 note hypothèse « hypothèse : fonction_fautive=parente — #210952 fon » [fait P4]
    2 #2147483660 erreur_de_test tests/test_voisinage.py::test_une_autre_parente_accolee [fait P4]
    3 #210990 comparaison « m.gouverneur != k »            ← le site muté, nœud en cours
    …
   33 #487741 fonction test_une_autre_parente_accolee      34 #487775 assertion « assert v.autre_parente(mots, k) == "brother" »
   35 #2147483661 cadre_d_erreur test_une_autre_parente_accolee « 1. poc/tests/test_voisinage.py l. 51 » [fait P4]
   36 #2147483662 valeur_locale titre « titre = 'Robin Gibb' »   37 valeur_locale mots « mots = [Mot(…) »   38 valeur_locale k « k = 10 »
    arêtes : 11 (but) →erreur#1→ 2 ; 11 →cible#1→ 0 ; 1 →cible→ 0 ; 2 →cible→ 33 ; 2 →site→ 34 ; 2 →cadre#1→ 35 ; 2 →locale#1→ 36 ;
    2 →locale#2→ 37 ; 2 →locale#3→ 38 ; 35 →cible→ 33 ; 35 →site→ 34 ; 0 →corps#2→ 9 ; 9 →condition→ 10 ; … (168 arêtes avec les inverses)

Aucun pas exclu sur cette tâche (les 14 pas sont dans la grammaire du pilote, les deux `noter` compris) ; le solveur rend « fait », texte
d'origine retrouvé. Tests : `poc/tests/test_pilote_code_graphe_erreurs.py` (3 : les faits et la note sont des nœuds typés et reliés ; `noter`
est une sorte, se relit, se rejoue, tout choix finit dans le masque ; l'ablation retire exactement les arêtes des faits).

## 2. Les démonstrations

**De quoi on parle.** Une démonstration est un pas du solveur écrit à la main, rejoué dans l'environnement gelé du jeu (ici le gel
`gel-c62cd72`, celui du jeu v3 : il contient P4), et lu en état du pilote (le calque de travail : lignes, arêtes, indices des faits) et en
décisions (pour chaque décision de l'action, les candidats permis et ceux que le solveur a pris). Un pas est EXCLU quand l'action du solveur
n'est pas exprimable par le constructeur (une valeur qu'aucun candidat ne porte), ou quand c'est l'erreur injectée elle-même.

`code-v3-graphe` (traits `typee,graphe,erreurs`, train + dev, 6 ouvriers, 2 h 25 dont 820 s de préparation) : 3 642 tâches (les 1 927 du v2
hors test et hors commits, 56 variantes d'ordre, **2 042 réparations refaites depuis le jsonl : 2 042 / 2 042**, 0 sans texte muté) ;
**120 801 pas (train 98 076, dev 22 725), 2 297 exclus (1,9 %)**, 1 exception (une réparation dont le cache de pytest ne rend plus de test
cassé), 10 trajectoires différentes du jeu (des `lancer_tests` dont le détail change avec le cache). Pas par famille (train) : paramètre
31 434, faute 30 149, réparation 21 211, remplacement 7 807, renommage 4 680, ordre 1 866, nom mort 929. Notes jouées (train) : réparation
3 450, paramètre 1 110, faute 728, remplacement 300, renommage 291, ordre 83, nom mort 78 ; **5 955 pas `noter` gardés sur 6 040**.
Le calque d'un pas de réparation : 64 nœuds et 214 arêtes en médiane (229 et au plus), **10 faits en médiane, 67 au plus** (une erreur, ses
cadres, ses 12 premières valeurs locales, les notes).

Les exclus, par raison : erreur injectée 670 (paramètre, comme avant) ; **`noter` : valeur absente 444 (réparation), 129 (faute), 15
(paramètre), 8 (ordre) — la liste des valeurs était coupée à 384 et les constantes du train (`val:fonction_fautive=…`, des centaines de noms
de fonctions) passaient avant les noms visibles : le nom de la fonction examinée n'y tenait plus** ; `noter` : clé `rang` absente 75 (ordre :
la note `premier=source rang=1 second=cible rang=2` a 4 paires et une clé qui revient ; le constructeur en acceptait 3 et une clé une fois) ;
`copier` valeur `"1"` / `"0"` absente 217 (la mutation `constante` : la valeur d'un entier n'est ni une constante du vocabulaire ni un nom
visible — la même limite que P1 sur les nombres, hors de F3) ; `créer` `stirct` 83 + `vebreux` 14 et `renommer` 78 + 33 (les fautes de frappe
des variantes à erreur injectée, comme avant). Côté dev : 314 des 632 notes de réparation exclues (les noms de fonctions du dev ne sont pas
des constantes du train : seuls les noms visibles pouvaient les porter).

Correction (04 h 20, commit après dfe1e58) : `ConstructeurErreurs.valeurs_de_note` range les candidats dans l'ordre valeurs du but, noms
visibles, constantes, attributs visibles (puis coupe à 384) ; 4 paires, une clé peut revenir. Les décisions du réseau se font sur les vecteurs
des candidats (pas sur leur position) : un modèle entraîné sur les démonstrations déjà faites joue avec le constructeur corrigé. Les
démonstrations des trois familles à notes (faute, ordre, réparation) sont refaites en parallèle (`code-v3-graphe-notes`) pour mesurer ce que
la correction rend.

## 3. Les mesures

### 3.1 — L'imitation (dev forcé : à chaque pas du solveur, le réseau refait-il son choix ?)

Trois réseaux entraînés sur `code-v3-graphe` (96 373 pas de train, 7 familles, 10 époques, 3 tours, carte partagée à 0,3) ; le dev : 22 131
pas, 75 826 décisions. Le dev de F2 n'avait ni réparation ni notes : les chiffres ne se comparent pas à ses 99,3–99,7 %.

| réseau | paramètres | dev actions justes | dev décisions justes | s / époque | décisions faibles (justes / total) |
|---|---|---|---|---|---|
| `g04m` (d 48, 3 tours) | 532 560 | **96,93 %** (époque 9) | 99,04 % | 119 | `partie_lue` 1 955 / 2 135, `valeur / clé:fonction_fautive` 23 / 132, `valeur / clé:argument` 29 / 88, `valeur / attr:nom` 950 / 1 040 |
| `g2m` (d 128, 3 tours) | 2 288 896 | **97,50 %** (époque 10) | 99,24 % | 117 | `partie_lue` 1 963 / 2 135, `fonction_fautive` 40 / 132, `argument` 32 / 88 |
| `g2m` ablation `sans_aretes_de_faits` | 2 288 896 | **97,00 %** | 99,08 % | 117 | `cible` 5 614 / 5 677 (g2m : ≥ 5 652), `fonction_fautive` 36 / 132, `argument` 28 / 88 |

Lecture. (1) Les paramètres montent de 2 183 552 (F2) à 2 288 896 : le vocabulaire a 2 232 symboles au lieu de 1 457 (les constantes
`val:…` des notes et des réparations) et 8 rôles d'arête de plus. (2) Ce que le réseau rate : `partie_lue` (quelle partie ouvrir par `lire` :
la descente vers le site, 8 % d'erreurs — avant F2 c'était 97 %+ : la réparation descend dans des fonctions jamais vues et le choix de la partie
n'est pas dicté par le but), et la VALEUR des notes `fonction_fautive=…` (23 à 40 / 132 : le nom de la fonction, une valeur libre parmi des
centaines de constantes du train et les noms visibles — la décision n'a pas d'importance pour le code, la note n'est qu'un brouillon) et
`argument#k=…` (le nom de l'argument retiré, 29 à 32 / 88). (3) L'ablation coûte 0,5 point d'actions justes à taille égale, concentrés sur la
décision `cible` (le nœud que `lire` ou `noter` vise : sans arête but → erreur, l'erreur à lire au pas 1 est moins bien désignée).

### 3.2 — La boucle fermée

**De quoi on parle.** Le pilote joue seul dans l'environnement réel (`code_boucle`, `--jeu v3`, 6 ouvriers, numpy, 600 s par tâche au plus) ;
le juge relance les vérifications de la racine sur le code que la version rend ; pour une réparation, réussie = les tests cassés repassent,
aucun autre ne casse, ET le texte redevient l'original (`critere`, comme pour la faute). Tâches : les 367 fabriquées (dev 173 + test 194 : les
mêmes qu'en F2) et les 673 réparations dev + test du v3 (316 + 358 ; une exclue : le cache de pytest ne rend plus de test cassé pour sa mutation).

**`g04m` (0,53 M, imitation 96,93 %)** — 1 041 tâches en 6 388 s (chaîne en parallèle d'autres agents) ; 0 action hors du masque ; 1 491
actions refusées par l'environnement sur le test (toutes sur des réparations : `lire` d'une partie déjà ouverte, un `copier` hors de la
règle).

| famille | dev | test | total | F2 g04m 10 ép. | F2 g04m 20 ép. | F2 g2m |
|---|---|---|---|---|---|---|
| paramètre | 58 / 58 | 52 / 52 | **110 / 110** | 109 | 110 | 110 |
| renommage | 41 / 41 | 45 / 46 | 86 / 87 | 86 | 87 | 87 |
| remplacement | 12 / 12 | 21 / 21 | **33 / 33** | 28 | 32 | 33 |
| nom mort | 12 / 12 | 26 / 28 | 38 / 40 | 37 | 40 | 40 |
| **faute** | 24 / 41 | 12 / 41 | **36 / 82** | 40 | 36 | 45 |
| ordre | 5 / 9 | 3 / 6 | **8 / 15** | 5 | 7 | 6 |
| **les 367** | 152 / 173 | 159 / 194 | **311 / 367** | 305 | 312 | 321 |
| **réparation** | 55 / 316 (17,4 %) | 69 / 357 (19,3 %) | **124 / 673 (18,4 %)** | — | — | — |

Réparation par mutation (dev + test) : condition niée **47 / 105 (44,8 %)**, comparaison 32 / 94 (34,0 %), booléen 8 / 76 (10,5 %), constante
7 / 67 (10,4 %), renvoi 6 / 63 (9,5 %), **argument supprimé 24 / 268 (9,0 %)**. Selon que la ligne fautive est dans les faits d'erreur :
**non 90 / 369 (24,4 %), oui 34 / 304 (11,2 %)** — le croisement montre que c'est la mutation qui décide, pas la trace : « oui » est à 80 %
des arguments supprimés (24 / 243 ; 0 / 25 quand la trace n'y est pas), et les familles qui réussissent (condition niée 47 / 105, comparaison
32 / 91) n'ont presque jamais la ligne dans la trace (0 / 3 pour les 3 comparaisons tracées). Le pilote joue 13 pas en médiane (le solveur
12,3) et 2,07 notes par tâche (le solveur 2) : il refait la FORME de la trajectoire du solveur.

**Pourquoi 18 % — le profil des échecs** (549 réparations ratées) : dans 93 % des cas (509) le pilote joue exactement UN essai — descend au
site qu'il croit fautif, écrit une correction (2 ou 3 opérations), `lancer_tests` échoue, `rembobiner`, `rendre échec` — et n'en tente pas de
second (les trajectoires du solveur n'ont qu'un essai : il connaît la mutation). Dans 40 cas il tente un 2ᵉ essai (3 `lancer_tests`), 4
rendent « fait » à tort. La réussite est donc la probabilité de deviner site ET valeur en un coup. Ce que la trace apporte quand elle pointe
la ligne (`site` de l'erreur → l'appel muté, 89 % des arguments supprimés) ne suffit pas : il faut encore le NOM de l'argument retiré
(`créer $1 nom nom=…`), qui n'est écrit nulle part dans le code d'après — il n'est visible que si la variable locale du point d'échec le porte
(`valeur_locale nom`) ou si c'est un paramètre de la fonction ; à l'imitation `valeur / clé:argument` est à 29 / 88 et la valeur du `créer`
qui suit est la même décision. Pour les mutations de valeur (comparaison, booléen, constante, renvoi), la trace ne dit que le test : le pilote
doit choisir parmi toutes les comparaisons / opérateurs / littéraux de la fonction.

**`g2m` (2,29 M, imitation 97,50 %)** — 1 041 tâches en 3 335 s ; 0 action hors du masque, 0 refusée.

| famille | dev | test | total | F2 g2m (321) | g04m F3 |
|---|---|---|---|---|---|
| paramètre | 58 / 58 | 52 / 52 | **110 / 110** | 110 | 110 |
| renommage | 41 / 41 | 46 / 46 | **87 / 87** | 87 | 86 |
| remplacement | 12 / 12 | 21 / 21 | **33 / 33** | 33 | 33 |
| nom mort | 12 / 12 | 28 / 28 | **40 / 40** | 40 | 38 |
| **faute** | 26 / 41 | 18 / 41 | **44 / 82** | 45 | 36 |
| ordre | 0 / 9 | 0 / 6 | **0 / 15** | 6 | 8 |
| **les 367** | 149 / 173 | 165 / 194 | **314 / 367** | 321 | 311 |
| **réparation** | 80 / 316 (25,3 %) | 74 / 357 (20,7 %) | **154 / 673 (22,9 %)** | — | 124 |

Réparation par mutation (g2m) : condition niée 40 / 105 (38,1 %), comparaison 35 / 94 (37,2 %), renvoi 14 / 63 (22,2 %), booléen 15 / 76
(19,7 %), **argument supprimé 50 / 268 (18,7 %)** (g04m : 9,0 %), **constante 0 / 67** (g04m 7 : le g2m écrit toujours la valeur actuelle ou
une constante voisine) ; ligne fautive dans les faits : oui 59 / 304 (19,4 %), non 95 / 369 (25,7 %). 1,99 note par tâche, 12 pas en médiane.

**La faute : 44 / 82 — cible du plan 60 / 82 non atteinte** (F2 g2m 45, le solveur 45) : les faits d'erreur ne changent rien à la faute, et pour
une raison lisible : sur 300 fautes du v3, la ligne fautive n'est dans la trace que pour les fautes qui lèvent une exception ; les fautes
fabriquées (opérateur inversé, `+` ↔ `-`, `and` ↔ `or`) rendent une valeur fausse, et la trace s'arrête au `assert` du test. Ce que le réseau
voit de l'erreur, c'est le test et ses locales — ce qu'il voyait déjà, en texte, dans le retour de `lancer_tests`. Le solveur à la main (45) n'y
arrive pas mieux : il examine les fonctions appelées une à une (34 des 39 échecs du pilote d'avant sont les siens, rapport F2 §2.6).

**L'ordre : 0 / 15 — une régression de F3** (F2 g2m 6 / 15, g04m F3 8 / 15). Deux lectures (dev) : `ordre:poc/cortex/marche.py:_voisins` —
`lancer_tests` échoue (le contrôle : « 2 sur 3 dans le mauvais ordre » ; pytest aussi : 1 test cassé → P4 écrit une `erreur_de_test`) ; le pilote
LIT L'ERREUR, note `hypothèse … fonction_fautive=…`, descend à un appel, note `argument#2=f`, et joue la correction d'un ARGUMENT SUPPRIMÉ
(`créer $1 nom … copier +argument#2:$1 … remplacer`) : la forme de la réparation (1 726 tâches de train) a recouvert celle de l'ordre (27 tâches
+ 56 variantes) dès qu'un nœud d'erreur est dans le calque. `ordre:…modification.py:essayer` — pas d'erreur de test (pytest vert), le pilote
renomme le même nom, teste, rembobine, 500 fois jusqu'à la borne de 1 500 pas. Le `g04m`, moins ajusté, garde 8 / 15. C'est un effet du
déséquilibre des familles dans le train (réparation 21 211 pas, ordre 1 866) que F2 n'avait pas : à corriger par le poids des familles ou par
des démonstrations d'ordre qui ont vu une erreur de test (le solveur d'ordre ne lit jamais l'erreur).

Le coût d'un pas (§6) : **19,4 ms médiane en boucle (état du pilote 8,8, réseau 5,0, fenêtre 1,8), p95 267 ms** — contre 10,5 ms (p95 22) en
F2 : l'état du pilote est passé de 3,3 à 8,8 ms en médiane et surtout à 233 ms au p95 ; profilé en §6.

## 4. L'ablation

**De quoi on parle.** Le même réseau `g2m`, les mêmes démonstrations, mais à l'entraînement comme en boucle toute arête qui touche un fait de
P4 est retirée (`sans_aretes_de_faits` : `compacter` retire les arêtes dont une extrémité est dans `faits` ; `EtatGrapheErreurs._arete` les
refuse). Les faits restent des lignes du calque (type, nom, texte en jetons) reliées seulement au résumé : « le fait comme texte, sans
propagation ». Sur le cas du §1.3, le calque passe de 168 à 158 arêtes au pas 8 (les 5 arêtes de l'erreur, celle de la note, celles du but,
avec leurs inverses) ; les 46 lignes sont identiques.

| | imitation (dev actions justes) | faute / 82 | réparation / 673 | rendues « fait » mais fausses (réparation) | ligne fautive dans les faits : oui / non |
|---|---|---|---|---|---|
| `g2m` avec les arêtes | 97,50 % | 44 | 154 (22,9 %) | 16 | 59 / 304 (19,4 %) · 95 / 369 (25,7 %) |
| `g2m` sans les arêtes des faits | 97,00 % | 42 | 143 (21,2 %) | **43** | 54 / 304 (17,8 %) · 89 / 369 (24,1 %) |

Lecture. (1) Les arêtes des faits valent +11 réparations et +2 fautes : un écart de l'ordre du bruit d'une graine (le renforcement de P1
mesurait ± 2,6 tâches sur 367 entre graines) ; la mesure ne prouve pas un gain. (2) Un effet net et lisible : sans les arêtes, le pilote rend
« fait » 43 fois alors que ses tests sont rouges (16 avec) — ce que l'arête `erreur#k` du but vers l'erreur du dernier `lancer_tests` porte,
c'est l'information « ce cadre a encore une erreur », et le réseau la lit mieux par l'arête que par la ligne de texte. (3) Par mutation,
l'écart est sur la comparaison (35 → 27) et le booléen (15 → 13), les mutations de VALEUR où la trace ne pointe pas la ligne ; sur l'argument
supprimé (la trace pointe le site) 50 → 47. Donc : l'arête `site` de l'erreur vers l'instruction fautive n'est pas ce qui manque — quand elle est
là (304 tâches), le pilote réussit 19 % avec et 18 % sans ; ce qui manque est la VALEUR à écrire (le nom de l'argument retiré : `valeur /
clé:argument` 32 / 88 à l'imitation) et la politique (un seul essai).

## 5. Cinq trajectoires lues

Toutes du dev, boucle `g04m`, famille réparation (les ids disent la mutation : `…:ligne:sorte:octet`).

**(a) Réussie — `voisinage.py:autre_parente.parente:217:condition_niée:15609`** (11 pas). La condition `if any(…)` avait reçu un `not`. Le
pilote lance les tests (1 rouge : `test_une_autre_parente_accolee`, `AssertionError assert None == 'brother'`), lit l'erreur, note
`hypothèse #parente fonction_fautive=analyser` (la VALEUR de la note est fausse — `analyser` n'est pas la fonction ; la note ne change rien au
code), descend `corps#2` → `condition` (une `opération_unaire`), note `valeur_retenue #opération_unaire négation=retirer` (juste), copie
l'opérande et remplace l'opération unaire par lui, `lancer_tests` ok, `essayer`, `rendre fait`. Le texte redevient l'original. C'est
exactement la trajectoire du solveur, décisions comprises.

**(b) Réussie — `entites.py:_titre_approche_en_tete:985:argument_supprimé:68612`** (13 pas). Six tests rouges ; la trace passe par la ligne
mutée (`site` de l'erreur → l'appel). Le pilote lit l'erreur, note (valeur fausse : `__init__`), descend `condition` → `gauche` → `droite`
(l'appel), note `valeur_retenue #appel argument#1=mots` (faux : le nom retiré est `nouveaux`), puis `créer $1 nom nom=nouveaux
contexte=lecture` (JUSTE : la décision `valeur` du `créer` trouve le bon nom alors que la note disait `mots`), `copier +argument#1:$1`,
`remplacer`, tests verts. Lecture : la note n'est pas lue par le pilote pour décider ; la bonne valeur vient de l'état (ici `nouveaux` est un
paramètre visible de la fonction).

**(c) Échouée — `voisinage.py:autre_parente.parente:217:comparaison:15613`** (le cas du §1.3 : `==` → `!=`, la trace ne passe que par le
test). Le pilote descend `corps#2` → `condition` (l'appel `any(…)`), note `négation=ajouter`, COPIE L'APPEL SANS CHANGEMENT (`copier $1
#210997`, 0 changement) et le remplace par sa copie — une correction qui ne change rien ; `lancer_tests` échoue, `rembobiner`, `rendre échec`.
Mauvais site (l'appel au lieu de la comparaison deux niveaux plus bas) et mauvaise sorte de correction (la condition niée au lieu de
l'opérateur), un seul essai.

**(d) Échouée — `…:217:booléen:15613`** (`and` → `or` dans la compréhension). Le pilote va à `corps#3` (le `return`) → `valeur` →
`condition` (une comparaison `dernier in MOTS…`) et écrit `opérateurs#1="<="` (une comparaison `in` changée en `<=` : la mutation la plus
fréquente du train, sur un site qui n'est pas le muté) ; échec, rembobine, rend échec. Le pilote a appris la forme « descendre vers une
comparaison et inverser l'opérateur », pas à lire QUELLE expression le test accuse (la trace ne le dit pas : seul `assert … == 'brother'`).

**(e) Échouée — `…:216:constante:15571`** (`-1` → `-3`… : le littéral `1` du `[-1]` était devenu `3` ; la trace : le test). Le pilote
descend juste jusqu'au littéral muté (`valeur` → `alors` → `indice` → `opérande` → `littéral`), note `texte=1` (JUSTE : la valeur à
remettre), puis écrit `copier $1 #littéral texte=3` — la valeur ACTUELLE au lieu de celle qu'il vient de noter (la décision `valeur / attr:texte`
prend la constante la plus probable, `3` : le défaut `valeur_actuelle` de P1 §15.8, que le trait du même nom corrigeait dans le pilote à
traits et que le graphe ne porte pas). Un cas où la NOTE avait la bonne réponse et où le pilote ne l'a pas relue : la note est un nœud
relié au site (`cible`), mais le réseau n'a pas appris à préférer la valeur que porte le texte de la note — 3 450 démonstrations de notes
de réparation, et dans toutes la valeur notée est aussi celle écrite ensuite.

## 6. Le coût du pas

Deux mesures, à ne pas confondre. **(a) En boucle fermée** (6 ouvriers, en parallèle d'un entraînement sur la carte et de deux autres agents,
charge 12 à 20) : `g04m`, 1 041 tâches, pas hors `lancer_tests` — **total 19,4 ms médiane (dev) / 18,2 (test), p95 267 / 250 ms** ; état du
pilote 8,8 ms médiane (78 % du total), réseau 5,0, fenêtre et masque 1,8, exécution 0,3. F2 mesurait 10,5 ms (p95 22) en numpy à charge 3–5 sur
les seules tâches fabriquées : la charge et les tâches diffèrent, les deux chiffres ne se comparent pas directement. **(b) Sur UNE tâche,
profilée** (`cProfile`, un processus `nice`, la réparation `voisinage.py:parente:217:comparaison`, 11 pas, 46 à 49 nœuds, 160 à 184 arêtes,
6 faits) : **total 8,9 ms médiane, p95 14,3, max 14,6** ; fenêtre et masque 1,3, **état du pilote 4,6 (p95 7,7)**, réseau 3,2 (p95 4,6),
exécution 0,2. Où va l'état (54 ms sur 11 pas) : `_etendre` 34 ms (les parties de chaque nœud : `env.parties` 18 ms, `parties_de` de
`code_python.convention` 14 ms pour 162 appels), `_ajouter_voisin` 26 ms dont `ligne_de_noeud` 24 ms (`lu` 21 ms : 3 005 appels, 504
`_lire`), les décisions du constructeur 16 ms (`sortes_permises` 10 ms : la première décision des 17 sortes) ; les faits eux-mêmes
(`ligne_de_fait`, `_lier_les_faits_de_p4`) ne pèsent pas plus qu'un nœud de code chacun. Lecture : sur une tâche de réparation, le pas F3 coûte
ce que coûtait le pas F2 (10,5 ms médiane, état 3,3) à ± 2 ms — les nœuds de faits sont 6 à 10 sur 50 à 70 ; le p95 de la boucle (250 ms)
vient des fenêtres de la faute (fonctions de 60 lignes et 16 appelants, 400 à 500 nœuds, comme en F2) et de la charge, pas des faits.

## 7. Le journal du travail

- 01 h 30 — lecture : PLAN-FUSION §2.3, §2.4, §4 F3 ; rapport F2 (§2, §4 point 6) ; rapport P4 (§2, §3, §4, §7) ; `code_graphe.py`,
  `code_etat.py`, `code_demonstrations.py`, `code_boucle.py`, `code_entrainer.py`, `code_typee.py`, `reflexion/environnement.py` (visibles,
  `action_noter`, `ecrire_les_traces`), `reflexion/solveurs.py` (`solveur_reparation`), `reflexion/taches.py` (`mutations_de`,
  `preparer_reparation`), `reflexion/jeu.py`. Machine : charge 0,2, 39 Go libres, carte 246 Mo / 16 Go ; un autre agent (F2 commits)
  tourne à 6 ouvriers.
- 01 h 45 — `code_graphe_erreurs.py` écrit, les ajouts dans les cinq modules du pilote ; essai de fumée sur la réparation
  `voisinage.py:autre_parente.parente:217` (§1.3) : 0 pas exclu, calque F2 et F3 comparés pas à pas. 3 tests neufs verts. Démonstrations v3
  lancées (train + dev, 6 ouvriers, traits `typee,graphe,erreurs`, variantes d'ordre 4, sortie `code-v3-graphe`) ; tests `-k "pilote or
  reflexion"` lancés à côté. Commit dfe1e58.
- 04 h 12 — démonstrations finies (§2) ; 04 h 20 : correction des valeurs de note, 3 entraînements lancés sur la carte (g04m, g2m, g2m
  ablation `sans_aretes_de_faits` ; 10 époques, 3 tours, 7 familles), démonstrations faute / ordre / réparation relancées avec le constructeur
  corrigé (6 ouvriers).
- 04 h 50 — entraînements finis (§3.1) ; les démonstrations relancées (faute / ordre / réparation, constructeur corrigé) ARRÊTÉES après leur
  préparation pour laisser les 6 ouvriers à la chaîne des boucles (règle : 6 ouvriers au plus) ; chaîne lancée : g04m (7 familles, 1 041 tâches
  dev + test), g2m (idem), g2m ablation (faute + réparation). Les tâches de réparation refaites sont gardées en pickle (préparation d'une
  boucle 820 s → ~3 min).
- 06 h 22 — boucle g04m finie (1 h 46) : 367 → 311, faute 36 / 82, réparation 124 / 673 (§3.2) ; cinq trajectoires lues (§5) ; profil
  du coût d'un pas lancé sur une réparation (§6) ; boucle g2m en cours.
- 07 h 18 — boucle g2m finie (56 min) : 367 → 314, faute 44 / 82, ordre 0 / 15 (régression lue), réparation 154 / 673 ; boucle de
  l'ablation (faute + réparation) en cours.
- 08 h 42 — boucle de l'ablation finie (1 h 24, sous charge) : faute 42 / 82, réparation 143 / 673, 43 « fait » à tort (§4). Rapport
  complété (§0, §4, §8, §9, §10), PLAN-FUSION §4 F3, PLAN-REFLEXION §22. Fin du chantier à 08 h 50.
- Constat de départ : le gel des démonstrations F2 (`code-v2-graphe`, HEAD du jeu v2 `43544ba`) ne contient pas P4 (`fc4168d`, 1ᵉʳ
  novembre 20 h 33) ; le jeu v3 (`reflexion-v3`, HEAD `c62cd72`) le contient : F3 se joue sur un gel neuf `gel-c62cd72`. Les lignes du
  jsonl v3 n'ont pas `textes_modifiés` ni `contrôle` (retirés à l'écriture, `jeu.py` l. 130) : le texte muté se refait par
  `taches.mutations_de` (déterministe : même sorte, même ligne, même octet), les tests cassés par `recherche.tuer` (pytest en cache).

## 8. Ce qui reste

1. **La politique d'essai** : 93 % des réparations ratées sont un seul essai puis `rendre échec`. Les trajectoires du solveur n'ont qu'un essai
   (il connaît la mutation) ; un pilote qui, après un `lancer_tests` rouge, revient au site ou en essaie un autre n'a aucune démonstration. Ce
   que P4 a préparé : `essais(env, joueurs)` (K versions, la première verte gardée) — à brancher sur le pilote (K tirages à température), ou
   des démonstrations à solveur bruité (`solveur_reparation(corrections=[False, True])` existe : une correction fausse, l'échec, la juste).
2. **La valeur à écrire** : le nom de l'argument retiré (`argument#k=…`, 32 / 88 à l'imitation ; `créer nom nom=…` idem), l'entier d'une
   constante (0 / 67 au `g2m` : il écrit la valeur actuelle ; le trait `valeur_actuelle` de P1 §15.8 n'existe pas dans le graphe — une arête
   « même valeur » entre le candidat et l'attribut actuel du site la remplacerait), l'opérateur inverse. La trace d'erreur n'y aide que si la
   valeur locale la porte (`valeur_locale nom`) : à relier par une arête « même nom » (takalaya `search_words`), comme pour l'ordre (F2 §4.2).
3. **La régression de l'ordre (0 / 15 au `g2m`)** : le déséquilibre des familles (réparation 21 211 pas, ordre 1 866) ; poids par famille à
   l'entraînement, ou des démonstrations d'ordre où le solveur lit l'erreur de test au lieu de l'ignorer. Le `g04m` garde 8 / 15.
4. **Les démonstrations refaites avec le constructeur corrigé** (`valeurs_de_note` : 596 notes exclues en moins) : lancées puis arrêtées
   (`code-v3-graphe-notes`, `--familles faute,ordre,réparation`), à relancer (≈ 2 h à 6 ouvriers) puis réentraîner ; une seconde graine pour
   borner le bruit des écarts de l'ablation.
5. **La faute (44 / 82, cible 60)** : les faits d'erreur ne portent la ligne fautive que pour une exception ; pour une valeur fausse il faut les
   valeurs rendues par les fonctions que le test appelle (P4 §9.2 : `sys.setprofile` dans le greffon) ou la localisation par spectre.
6. Le `copier` d'un littéral entier (`"1"`, `"0"` absents : 217 + 30 pas exclus) : l'édition de littéral de P1 n'est pas branchée dans le
   `copier` des tâches fabriquées.
7. 1 491 actions refusées par l'environnement au `g04m` (test) : `lire` d'une partie déjà ouverte, `copier` hors règle — le masque de `lire
   #fait rôle` et de `copier` ne tient pas compte de ce qui est déjà ouvert.

## 9. Ce qu'il faut à takalaya

Rien n'a bloqué ; consigné :
- **Les faits d'une version dans `neighbors_packed`** : les faits de P4 vivent dans la version de la tâche (ids ≥ 2³¹) ; `VoisinageTakalaya`
  (D148, archive mmap de la base) ne les voit pas et tout passe par l'environnement (`env.parties` → `parties_visibles` : 3 à 30 appels Python
  par fait et par pas). `version_neighbors(v, ids)` sur la `Takalaya` chargée (pas seulement sur une `Archive`, D149) rendrait les parties
  `cible` / `site` / `cadre#k` / `locale#k` et la ligne du fait en une lecture.
- **Une arête « même nom » / « même valeur »** rendue par takalaya (`search_words` / `resolve_name` sur le texte d'une valeur locale ou d'une
  note, `nodes_of_form` sur un littéral) : c'est ce qui relierait `valeur_locale nom = 'a'` au paramètre `nom`, et la note `texte=1` au
  littéral à remettre — les deux valeurs que le pilote rate (§8.2).
- **`node_lines(ids)`** (déjà au rapport F2 §5) : les lignes de base des nœuds ET des faits (type, rôle, rang, nom, texte) en un appel —
  `_ajouter_voisin` + `lu` sont 26 ms sur 54 ms d'état pour 11 pas (§6).

## 10. Commits (dépôt Cortex, tous poussés)

- `dfe1e58` — pas 1 : `code_graphe_erreurs.py` (`EtatGrapheErreurs`, `ConstructeurErreurs`, `cles_de_noter`, tâches de réparation du jeu v3,
  `controle_de_reparation`, ablation), ajouts dans `code_etat`, `code_graphe`, `code_demonstrations`, `code_entrainer`, `code_boucle` ; 3 tests.
- `13a611e` — `bilan_reparation` (par mutation, par ligne fautive) ; rapport §1 ; tests `-k "pilote or reflexion"` 78 verts, 11 sautés.
- `abe9d16` — démonstrations v3 faites ; `valeurs_de_note` (noms visibles avant les constantes), 4 paires, clé répétable ; `--familles`.
- `924f555` — tâches de réparation refaites gardées en pickle ; rapport §2 ; g04m entraîné.
- `4dbc01f` — boucle g04m : 311 / 367, réparation 124 / 673 ; cinq trajectoires ; rapport §3.1, §3.2, §5.
- `309b817` — boucle g2m : 314 / 367, réparation 154 / 673, régression de l'ordre ; coût du pas ; rapport §6.
- le dernier commit — l'ablation (143 / 673, 42 / 82), §0, §4, §8, §9 ; PLAN-FUSION §4 F3 ; PLAN-REFLEXION §22.

Données (non versionnées) : `poc/data/jeux/pilote/code-v3-graphe/` (train.pkl 3,3 Go, dev.pkl 1,0 Go, vocabulaire 2 232 symboles,
`taches_de_reparation.*.pkl`) ; modèles `poc/data/modeles/pilote-code-v3graphe-{g04m,g2m,g2m-sansfaits}.pt` ; mesures
`poc/data/mesures/pilote.v3graphe-*.boucle.dev-test.{json,trajectoires.pkl}`, `pilote.code-v3graphe-*.entrainement.json`.
