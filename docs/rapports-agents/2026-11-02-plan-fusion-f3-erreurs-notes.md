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

(remplis au fil du travail ; les sections 1 à 6 expliquent chaque chiffre)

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

## 4. L'ablation

## 5. Cinq trajectoires lues

## 6. Le coût du pas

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
- Constat de départ : le gel des démonstrations F2 (`code-v2-graphe`, HEAD du jeu v2 `43544ba`) ne contient pas P4 (`fc4168d`, 1ᵉʳ
  novembre 20 h 33) ; le jeu v3 (`reflexion-v3`, HEAD `c62cd72`) le contient : F3 se joue sur un gel neuf `gel-c62cd72`. Les lignes du
  jsonl v3 n'ont pas `textes_modifiés` ni `contrôle` (retirés à l'écriture, `jeu.py` l. 130) : le texte muté se refait par
  `taches.mutations_de` (déterministe : même sorte, même ligne, même octet), les tests cassés par `recherche.tuer` (pytest en cache).

## 8. Ce qui reste

## 9. Ce qu'il faut à takalaya

## 10. Commits
