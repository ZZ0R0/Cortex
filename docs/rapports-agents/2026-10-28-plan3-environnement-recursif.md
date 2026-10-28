# Plan 3, l'environnement de la réflexion récursive (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §6 (plan 3) ; la conception et les mesures sont en §10 de ce document. Code : `poc/reflexion/` (monde,
environnement, fenêtre, contrôles, tâches, solveurs, jeu, lecture) ; tests : `poc/tests/test_reflexion_environnement.py` (9 verts,
`cd poc && ../.venv/bin/python -m pytest tests -q -k reflexion`) ; données : `poc/data/jeux/reflexion/` (ignoré par git). Processeur seul,
aucun modèle entraîné. `takalaya/`, `poc/code_python/`, `poc/pilote/` non modifiés.

## 1. Les chiffres bruts (jeu final, instantané `poc/` à `ae2d2a5`, base V3 de 490 042 ids)

- **1 461 tâches, 73 659 pas** ; train 1 102 trajectoires, dev 171, test 188 (partage par fichier) ; 272 s sur 8 processus avec les
  résultats de pytest gardés (1 568 s la première fois) ; 1,35 Go au plus par processus.
- **Réussite du solveur écrit à la main** (dernier `lancer_tests` de la racine vert : contrôle, compilation, aucun test cassé) :
  paramètre 731 / 735 (99,5 %), renommage 398 / 398, remplacement (profondeur 2) 199 / 199, commit 129 / 129.
- **Par N appelants** (paramètre, sans erreur) : N = 1 : 59/60, 2 : 60/60, 3 : 60/60, 4 : 71/71, 5 : 49/49, 6 : 34/35, 7 à 30 : 100 % (20,
  12, 6, 13, 11, 4, 7, 1, 3, 4, 3, 3, 1, 2, 1, 1, 1, 1, 1 tâches). Les deux échecs ne viennent pas de N (§3, points 1 et 2).
- **La fenêtre ne grandit pas avec la tâche** : maximum par tâche, en jetons (tokeniseur BPE 16 000 du modèle d'interaction), N = 1 : 1 149
  (17 pas en moyenne) ; 2–3 : 1 402 (30) ; 4–7 : 1 669 (53) ; 8–15 : 1 675 (103) ; 16–30 : 1 671 (187). Tout le jeu : médiane 984, p95
  1 381, **maximum 1 867 jetons, 3 120 caractères** (borne par construction ≈ 4 700 caractères).
- **Erreurs injectées** : lues 452 / 452, corrigées 450 / 452 (faute de frappe dans un appel 153/154, appelant oublié 150/151, faute dans
  un renommage 98/98, dans un remplacement 49/49 ; les 2 restantes sont les deux tâches impossibles) ; **pytest seul en aurait vu 282 / 452
  (62 %)**.
- **Profondeur** : 1 (paramètre, commit), 0 ou 1 (renommage), 2 (remplacement) ; borne 3. **Pas par tâche** : médiane 44 / 16 / 43 / 119,
  maximum 284 (paramètre N = 30), 378 (commit).
- **Coût d'un pas** (fenêtre + masque + lecture de l'action + exécution takalaya + écriture des faits, hors `lancer_tests`) : **médiane
  1,41 ms, p95 2,62 ms, maximum 36,8 ms ; 99,4 % sous 5 ms** (66 205 / 66 622). Parts : fenêtre 52,8 %, masque 29,7 %, takalaya 8,2 %,
  faits 4,2 %, lecture 3,2 %. `lancer_tests` : contrôle 11 ms (médiane), compilation 16 ms, pytest réel 1,2 s (médiane), 16 s (p95).
- **Masque** : 99,19 % des pas dans le masque (paramètre 99,94 %, renommage 100 %, remplacement 99,67 %, commit 96,77 %).
- **Déterminisme** : deux passes complètes, répartition différente entre processus : 1 332 / 1 332 trajectoires fabriquées identiques
  (56 919 pas : action, retour, fenêtre, éléments).

## 2. Détail

### 2.1 De quoi on parle

La tâche « ajouter un paramètre `strict` à `f` et le passer à chaque appelant » est le calque `tâche:N` de `schéma:réflexion` ; son but
est un fait de ce calque, que takalaya écrit par un gabarit ; chaque appel à mettre à jour est un sous-calque `sous-tâche:k` avec son
propre but ; `rendre fait` écrit UN fait `résultat` dans la tâche parente. Les opérations vont dans la **version du code** (posée sur le
calque du projet) ; l'**essai** est son étape ouverte, `essayer` la garde, `rembobiner` la jette. Tous les retours sont des faits de la
**version de la tâche**, qui n'est jamais rembobinée : le fait « le contrôle a échoué sur l'appel #446043 » reste après qu'on a jeté
l'essai fautif. Le détail (pourquoi deux versions, la discipline de l'essai vide, la base rechargée avant chaque tâche) : PLAN-REFLEXION
§10.2.

### 2.2 Une trajectoire réelle à sous-tâches et à erreur corrigée, en entier

`paramètre:poc/mesures/erreurs_marcheur.py:cas_de_figure:faute` (train, N = 2) : ajouter `strict` à `cas_de_figure` ; dans la 2ᵉ
sous-tâche, le solveur écrit exprès `stirct` ; le contrôle de la sous-tâche nomme l'appel ; le solveur rembobine et refait. Profondeur
entre crochets.

      1 [0] lire #383359
            → ok : fonction cas_de_figure
      2 [0] <op> créer $1 nom dans=#383359 nom=strict contexte=paramètre </op>
            → ok : $1 = #490131
      3 [0] <op> créer $2 paramètre dans=#383359 nom:$1 nom=strict sorte=mot_clé_seul </op>
            → ok : $2 = #490137
      4 [0] <op> lier #383359 paramètre#3 $2 </op>
            → ok
      5 [0] essayer
            → ok : essai gardé (3 écritures) : étape 1
      6 [0] appelants #383359
            → ok : 2 appelants écrits comme faits à_faire
      7 [0] ouvrir_sous_tâche mettre_à_jour_appel #383622 nom=strict valeur=False
            → ok : sous-tâche:1 ouverte (profondeur 1)
      8 [1] lire #383622
            → ok : appel
      9 [1] <op> créer $3 littéral dans=#383487 texte=False sorte=bool </op>
            → ok : $3 = #490161
     10 [1] <op> créer $4 argument_nommé dans=#383487 valeur:$3 nom=strict </op>
            → ok : $4 = #490167
     11 [1] <op> créer $5 appel dans=#383487 fonction:#383619 argument#1:#383620 argument#2:#383621 mot_clé#1:$4 résolution=interne </op>
            → ok : $5 = #490173
     12 [1] <op> remplacer #383622 $5 </op>
            → ok
     13 [1] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     14 [1] essayer
            → ok : essai gardé (4 écritures) : étape 2
     15 [1] rendre fait
            → ok : sous-tâche:1 rendue : fait
     16 [0] ouvrir_sous_tâche mettre_à_jour_appel #446043 nom=strict valeur=False
            → ok : sous-tâche:2 ouverte (profondeur 1)
     17 [1] lire #446043
            → ok : appel
     18 [1] <op> créer $6 littéral dans=#445984 texte=False sorte=bool </op>
            → ok : $6 = #490209
     19 [1] <op> créer $7 argument_nommé dans=#445984 valeur:$6 nom=stirct </op>
            → ok : $7 = #490216
     20 [1] <op> créer $8 appel dans=#445984 fonction:#446039 argument#1:#446040 argument#2:#446042 mot_clé#1:$7 résolution=interne </op>
            → ok : $8 = #490222
     21 [1] <op> remplacer #446043 $8 </op>
            → ok
     22 [1] lancer_tests
            → échec : contrôle : échec — 1 sur 1 : #446043 l. 11 ; compilation : ok — 2 fichiers
     23 [1] rembobiner
            → ok : essai jeté (4 écritures)
     24 [1] <op> créer $6 littéral dans=#445984 texte=False sorte=bool </op>
            → ok : $6 = #490242
     25 [1] <op> créer $7 argument_nommé dans=#445984 valeur:$6 nom=strict </op>
            → ok : $7 = #490247
     26 [1] <op> créer $8 appel dans=#445984 fonction:#446039 argument#1:#446040 argument#2:#446042 mot_clé#1:$7 résolution=interne </op>
            → ok : $8 = #490253
     27 [1] <op> remplacer #446043 $8 </op>
            → ok
     28 [1] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 2 fichiers
     29 [1] essayer
            → ok : essai gardé (4 écritures) : étape 3
     30 [1] rendre fait
            → ok : sous-tâche:2 rendue : fait
     31 [0] lancer_tests
            → ok : contrôle : ok — 2 appels justes ; compilation : ok — 2 fichiers ; pytest : ok — réussi 1
     32 [0] rendre fait
            → ok : tâche rendue : fait

La fenêtre au pas 23 (juste avant `rembobiner`) — 971 jetons, 1 542 caractères ; la vue de l'appel montre son texte tel que la version le
rend (avec `stirct`), et le retour de l'échec :

    TÂCHE
      0 ajouter le paramètre « strict » (mot-clé seul, sans défaut) à #383359 fonction cas_de_figure « def cas_de_figure(q: dict, d: dict | None) -> str: » [poc › …
      1 passer strict=False à l'appel #446043 appel « cas_de_figure(q, d) » [poc › tests › test_erreurs_marcheur.py › test_cas_et_pas] fichier #445966
    ÉTAT profondeur 1/3 · pas 6 dans la tâche, 22 en tout (bornes 80, 1500) · version du code 1, étape 2 · essai : 4 écritures
    NŒUD
    #446043 appel « cas_de_figure(q, d, stirct=False) » [poc › tests › test_erreurs_marcheur.py › test_cas_et_pas]
      remplacé dans la version par #490222
      attributs : résolution=interne
      calque : #445984 fonction test_cas_et_pas
      dans : #446047 comparaison (gauche)
      fonction: #446039 nom cas_de_figure « cas_de_figure »
      argument#1: #446040 nom q « q »
      argument#2: #446042 nom d « d »
    RETOURS
      <op> créer $7 argument_nommé dans=#445984 valeur:$6 nom=stirct </op> → ok : $7 = #490216 (pas 19)
      <op> créer $8 appel dans=#445984 fonction:#446039 argument#1:#446040 argument#2:#446042 mot_clé#1:$7 résolution=interne </op> → ok : $8 = #490222 (pas 20)
      <op> remplacer #446043 $8 </op> → ok (pas 21)
      lancer_tests → échec : contrôle : échec — 1 sur 1 : #446043 l. 11 ; compilation : ok — 2 fichiers (pas 22)
    VUS #490209 littéral « False » ; #490173 appel « cas_de_figure(q, d, strict=False) » ; #490167 argument_nommé strict « strict=False » ; #490161 littéral « False » ; #383622 appel « cas_de_figure(q, d, strict=False) » ; #490137 paramètre strict « *, strict » ; #490131 nom strict « strict »

Le masque à ce pas (indices dans les éléments de la fenêtre ; `rendre` est interdit, l'essai n'est pas vide) :

    {"rendre": false, "essayer": true, "rembobiner": true, "lire": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], "lire_partie": {"1": ["fonction", "argument#1", "argument#2"]}, "lire_partie_de": [0, 1, 2, 3, 4, 5, 9, 11, 12, 14, 15], "lire_neuf": ["$1", "$2", "$3", "$4", "$5", "$6", "$7", "$8"], "appelants": [0, 4], "lecteurs": [0, 4], "chercher": [0, 2, 4], "créer": [0, 2, 4], "créer_calque": [0, 2, 4], "lier": [0, 2, 4], "délier": {"0": [["paramètre#3", 15]], "2": [["corps#6", 4]]}, "remplacer": {"5": [3, 10, 11, 13, 16], "6": [3, 10, 11, 13, 16], "7": [3, 10, 11, 13, 16], "8": [3, 10, 11, 13, 16]}, "renommer": [6, 7, 8], "attribut": [1, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], "lancer_tests": false, "texte": [], "ouvrir_sous_tâche": {}, "sortes": ["lire", "appelants", "lecteurs", "chercher", "essayer", "rembobiner", "op"]}

Le pas 26 en pointeurs (l'appel neuf : chaque repère est un élément présent) :

    {"gabarit": "<op> créer $5 appel dans=⟨3⟩ fonction:⟨5⟩ argument#1:⟨6⟩ argument#2:⟨7⟩ mot_clé#1:⟨9⟩ résolution=interne </op>", "pointeurs": [3, 5, 6, 7, 9], "absents": []}

### 2.3 Une trajectoire réelle où l'erreur est un appelant oublié

`paramètre:poc/intellect/depart.py:fermer:oubli` (train, N = 3) : le solveur saute exprès l'appel #234127 ; le `lancer_tests` de la
racine le nomme (et pytest casse `tests.test_depart::test_decoupage_par_la_casse`) ; le solveur ouvre la sous-tâche manquante.

      1 [0] lire #234011
            → ok : fonction fermer
      2 [0] <op> créer $1 nom dans=#234011 nom=strict contexte=paramètre </op>
            → ok : $1 = #490131
      3 [0] <op> créer $2 paramètre dans=#234011 nom:$1 nom=strict sorte=mot_clé_seul </op>
            → ok : $2 = #490137
      4 [0] <op> lier #234011 paramètre#1 $2 </op>
            → ok
      5 [0] essayer
            → ok : essai gardé (3 écritures) : étape 1
      6 [0] appelants #234011
            → ok : 3 appelants écrits comme faits à_faire
      7 [0] ouvrir_sous_tâche mettre_à_jour_appel #234067 nom=strict valeur=False
            → ok : sous-tâche:1 ouverte (profondeur 1)
      8 [1] lire #234067
            → ok : appel
      9 [1] <op> créer $3 littéral dans=#233942 texte=False sorte=bool </op>
            → ok : $3 = #490163
     10 [1] <op> créer $4 argument_nommé dans=#233942 valeur:$3 nom=strict </op>
            → ok : $4 = #490169
     11 [1] <op> créer $5 appel dans=#233942 fonction:#234066 mot_clé#1:$4 résolution=interne </op>
            → ok : $5 = #490175
     12 [1] <op> remplacer #234067 $5 </op>
            → ok
     13 [1] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     14 [1] essayer
            → ok : essai gardé (4 écritures) : étape 2
     15 [1] rendre fait
            → ok : sous-tâche:1 rendue : fait
     16 [0] ouvrir_sous_tâche mettre_à_jour_appel #234138 nom=strict valeur=False
            → ok : sous-tâche:2 ouverte (profondeur 1)
     17 [1] lire #234138
            → ok : appel
     18 [1] <op> créer $6 littéral dans=#233942 texte=False sorte=bool </op>
            → ok : $6 = #490211
     19 [1] <op> créer $7 argument_nommé dans=#233942 valeur:$6 nom=strict </op>
            → ok : $7 = #490217
     20 [1] <op> créer $8 appel dans=#233942 fonction:#234137 mot_clé#1:$7 résolution=interne </op>
            → ok : $8 = #490223
     21 [1] <op> remplacer #234138 $8 </op>
            → ok
     22 [1] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     23 [1] essayer
            → ok : essai gardé (4 écritures) : étape 3
     24 [1] rendre fait
            → ok : sous-tâche:2 rendue : fait
     25 [0] lancer_tests
            → échec : contrôle : échec — 1 sur 3 : #234127 l. 130 ; compilation : ok — 1 fichiers ; pytest : échec — 1 tests cassés (tests.test_depart::test_decoupage_par_la_casse) ; réussi 2, échoué 1
     26 [0] lire #234127
            → ok : appel
     27 [0] ouvrir_sous_tâche mettre_à_jour_appel #234127 nom=strict valeur=False
            → ok : sous-tâche:3 ouverte (profondeur 1)
     28 [1] lire #234127
            → ok : appel
     29 [1] <op> créer $9 littéral dans=#233942 texte=False sorte=bool </op>
            → ok : $9 = #490268
     30 [1] <op> créer $10 argument_nommé dans=#233942 valeur:$9 nom=strict </op>
            → ok : $10 = #490274
     31 [1] <op> créer $11 appel dans=#233942 fonction:#234126 mot_clé#1:$10 résolution=interne </op>
            → ok : $11 = #490280
     32 [1] <op> remplacer #234127 $11 </op>
            → ok
     33 [1] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     34 [1] essayer
            → ok : essai gardé (4 écritures) : étape 4
     35 [1] rendre fait
            → ok : sous-tâche:3 rendue : fait
     36 [0] lancer_tests
            → ok : contrôle : ok — 3 appels justes ; compilation : ok — 1 fichiers ; pytest : ok — réussi 3
     37 [0] rendre fait
            → ok : tâche rendue : fait

### 2.4 Une trajectoire de profondeur 2 (remplacement)

`remplacement:poc/pilote/demonstrations.py:slot_du_repere` (test, N = 3) : l'enveloppe créée à la fin du fichier par 18 opérations, puis le
fichier appelant (le même ici : pas d'import), puis un appel par sous-sous-tâche.

      1 [0] lire #408392
            → ok : fonction slot_du_repere
      2 [0] appelants #408392 fichiers
            → ok : 3 appelants dans 1 fichiers ; 1 fichiers écrits comme faits à_faire
      3 [0] ouvrir_sous_tâche créer_enveloppe #408392 ancien=slot_du_repere nouveau=slot_du_repere_enveloppe
            → ok : sous-tâche:1 ouverte (profondeur 1)
      4 [1] lire #408189
            → ok : fichier demonstrations.py
      5 [1] <op> créer_calque $1 fonction dans=#408189 nom=slot_du_repere_enveloppe asynchrone=False </op>
            → ok : $1 = #490143
      6 [1] <op> créer $2 nom dans=#408189 nom=slot_du_repere_enveloppe contexte=définition </op>
            → ok : $2 = #490149
      7 [1] <op> lier $1 nom $2 </op>
            → ok
      8 [1] <op> créer $3 nom dans=$1 nom=args contexte=paramètre </op>
            → ok : $3 = #490157
      9 [1] <op> créer $4 paramètre dans=$1 nom:$3 nom=args sorte=étoile </op>
            → ok : $4 = #490163
     10 [1] <op> créer $5 nom dans=$1 nom=kwargs contexte=paramètre </op>
            → ok : $5 = #490169
     11 [1] <op> créer $6 paramètre dans=$1 nom:$5 nom=kwargs sorte=double_étoile </op>
            → ok : $6 = #490175
     12 [1] <op> lier $1 paramètre#1 $4 </op>
            → ok
     13 [1] <op> lier $1 paramètre#2 $6 </op>
            → ok
     14 [1] <op> créer $7 nom dans=$1 nom=slot_du_repere contexte=lecture </op>
            → ok : $7 = #490185
     15 [1] <op> créer $8 nom dans=$1 nom=args contexte=lecture </op>
            → ok : $8 = #490191
     16 [1] <op> créer $9 étoilé dans=$1 valeur:$8 contexte=lecture </op>
            → ok : $9 = #490197
     17 [1] <op> créer $10 nom dans=$1 nom=kwargs contexte=lecture </op>
            → ok : $10 = #490203
     18 [1] <op> créer $11 argument_nommé dans=$1 valeur:$10 </op>
            → ok : $11 = #490209
     19 [1] <op> créer $12 appel dans=$1 fonction:$7 argument#1:$9 mot_clé#1:$11 </op>
            → ok : $12 = #490215
     20 [1] <op> créer $13 renvoi dans=$1 valeur:$12 </op>
            → ok : $13 = #490221
     21 [1] <op> lier $1 corps#1 $13 </op>
            → ok
     22 [1] <op> lier #408189 corps#50 $1 </op>
            → ok
     23 [1] lancer_tests
            → ok : contrôle : ok — ok ; compilation : ok — 1 fichiers
     24 [1] essayer
            → ok : essai gardé (18 écritures) : étape 1
     25 [1] rendre fait
            → ok : sous-tâche:1 rendue : fait
     26 [0] ouvrir_sous_tâche remplacer_dans_fichier #408189 ancien=slot_du_repere nouveau=slot_du_repere_enveloppe
            → ok : sous-tâche:2 ouverte (profondeur 1)
     27 [1] appelants #408392 in #408189
            → ok : 3 appelants écrits comme faits à_faire (dans #408189)
     28 [1] ouvrir_sous_tâche remplacer_appel #408552 ancien=slot_du_repere nouveau=slot_du_repere_enveloppe
            → ok : sous-tâche:3 ouverte (profondeur 2)
     29 [2] lire #408552
            → ok : appel
     30 [2] <op> renommer $21 #408546 slot_du_repere_enveloppe </op>
            → ok : $21 = #490269
     31 [2] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     32 [2] essayer
            → ok : essai gardé (1 écritures) : étape 2
     33 [2] rendre fait
            → ok : sous-tâche:3 rendue : fait
     34 [1] ouvrir_sous_tâche remplacer_appel #408625 ancien=slot_du_repere nouveau=slot_du_repere_enveloppe
            → ok : sous-tâche:4 ouverte (profondeur 2)
     35 [2] lire #408625
            → ok : appel
     36 [2] <op> renommer $22 #408619 slot_du_repere_enveloppe </op>
            → ok : $22 = #490298
     37 [2] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     38 [2] essayer
            → ok : essai gardé (1 écritures) : étape 3
     39 [2] rendre fait
            → ok : sous-tâche:4 rendue : fait
     40 [1] ouvrir_sous_tâche remplacer_appel #408636 ancien=slot_du_repere nouveau=slot_du_repere_enveloppe
            → ok : sous-tâche:5 ouverte (profondeur 2)
     41 [2] lire #408636
            → ok : appel
     42 [2] <op> renommer $23 #408628 slot_du_repere_enveloppe </op>
            → ok : $23 = #490324
     43 [2] lancer_tests
            → ok : contrôle : ok — 1 appels justes ; compilation : ok — 1 fichiers
     44 [2] essayer
            → ok : essai gardé (1 écritures) : étape 4
     45 [2] rendre fait
            → ok : sous-tâche:5 rendue : fait
     46 [1] lancer_tests
            → ok : contrôle : ok — 3 appels justes ; pas d'import à écrire ; compilation : ok — 1 fichiers
     47 [1] rendre fait
            → ok : sous-tâche:2 rendue : fait
     48 [0] lancer_tests
            → ok : contrôle : ok — 3 appels justes ; compilation : ok — 1 fichiers ; pytest : ok — réussi 6
     49 [0] rendre fait
            → ok : tâche rendue : fait

### 2.5 Découvertes et erreurs trouvées

1. **Un générateur seul argument casse le rendu au plus près** : `declarer_noms_a_chiffres(forme_du_titre(t) for t in lignes)` reçoit le
   mot-clé et takalaya écrit `declarer_noms_a_chiffres(forme_du_titre(t) for t in lignes, strict=False)` — une erreur de syntaxe (le
   générateur doit être entre parenthèses quand il n'est plus seul). La règle de rendu de l'appel ne le sait pas (D88). 2 des 4 échecs.
2. **Une fonction passée à un processus enfant** (`poser_politique_memoire`) : le filtre « chaque mention du nom est un appel, la
   définition ou un import » la laisse passer ; pytest casse `test_fixer_noeud_dans_un_processus_enfant`. 2 des 4 échecs ; un vrai défaut
   de la tâche, vu par les tests, pas par le contrôle.
3. **Les règles d'attributs de `schéma:python` viennent du code analysé**, pas du langage (`vers_v3.regles_d_attributs`) : dans un projet
   sans argument nommé, `argument_nommé{nom: strict}` est refusé ; sans `*args`, `étoilé{contexte}` aussi. Sur `poc/` entier rien ne manque.
4. **Un fait doit employer les rôles du schéma de son calque** : un `résultat_de_test` de `schéma:exécution` est refusé dans `tâche:N`
   (« rôle refusé dans le calque »), et `adopt_in_schema` refuse un rôle rangé ailleurs ; redéclaré dans `schéma:réflexion`.
5. **Un lien ajouté à un composé n'est ni rendu ni refusé** : `lier #appel mot_clé#1 $2` rend `ok`, le texte ne change pas, et ni le rôle
   non accepté ni la cible hors `vers` ne sont refusés. Un appel se modifie en créant l'appel neuf puis `remplacer`.
6. **Les commits sans navigation sortaient du masque** (18 à 48 % des pas) : une opération vise une partie profonde que la fenêtre ne
   montre pas. Ajoutés : `lire #n rôle` (depuis tout élément visible) et `lire $k` ; le solveur remonte les parents jusqu'à un élément
   visible puis redescend. Avec des sous-tâches de 8 opérations, les 129 commits passent (96,77 % des pas dans le masque).
7. **Le coût d'un pas venait du rendu, pas de takalaya** : rendre un fichier entier pour la première ligne de sa vue coûtait jusqu'à
   979 ms. Texte court lu dans la source quand la version n'a rien touché dessous, invalidation fine, index des parents fait une fois :
   médiane 3,4 → 1,4 ms, p95 38 → 2,6 ms, maximum 979 → 37 ms. L'exécution takalaya elle-même : 18 µs (médiane).
8. **pytest sans cible lance tout `tests/`** (dont des fichiers qui entraînent un réseau sur 20 cœurs) : arrêté. Chaque fichier de test est
   mesuré seul une fois ; les 5 de plus de 15 s (`test_marcheur`, `test_interaction_modele`, `test_lecteur`, `test_pilote_modele`,
   `test_politique`) ne sont jamais lancés ; une tâche sans fichier rapide n'a pas de pytest.
9. **Imposer `OMP_NUM_THREADS=2` à pytest cassait `tests/test_execution.py`** (il vérifie justement les variables que
   `cortex/execution.py` pose) : retiré.
10. **L'analyseur est importé vivant** : `poc/code_python/` a changé pendant le travail (les commentaires et les lignes vides devenus des
    nœuds, 6e546ed) : la même archive a donné 489 867 puis 490 042 ids. Les processus ouvriers héritent maintenant du monde du principal
    (fork), et le résumé du jeu note le commit de l'analyseur.
11. **pytest ne voit que 62 % des erreurs injectées** : le contrôle propre à chaque tâche est nécessaire comme signal de récompense.

### 2.6 APIs takalaya manquantes (consignées ; détail en PLAN-REFLEXION §10.10)

1. `version_links_typed(v, n)` : les liens d'un nœud vus à travers une version.
2. `version_head(v, n)`, `version_calque_path(v, n)` : le type et le chemin d'un nœud créé dans une version.
3. `parent(n)` → (parent de structure, rôle).
4. Une version posée sur une version (ou sur deux calques) : la sous-tâche aurait sa propre version, versée dans la parente à `rendre`.
5. `rewind_to(v, étape)`.
6. Les ids d'une version jetée ne sont pas rendus (contourné : la base rechargée avant chaque tâche, 0,6 s).
7. Les règles vérifiées aussi sur un lien (aujourd'hui seulement à la création d'un composé).
8. Un fait d'un autre schéma dans un calque (ou l'adoption d'un rôle d'un autre schéma).
9. La parenthèse d'un générateur qui n'est plus seul argument, dans le rendu de l'appel.

## 3. Ce qui reste

1. Entraîner le pilote du plan 4 sur ce jeu (imitation, puis renforcement avec le dernier `lancer_tests` de la racine en récompense) ;
   `reflexion/lecture.py` rend chaque pas en exemple de décision (sorte parmi 17, masque des sortes, gabarit, pointeurs).
2. Des tâches où le solveur n'est pas un oracle (chercher, pas seulement exécuter) ; des familles de plus (ajouter un test, extraire une
   fonction, déplacer).
3. Les APIs du §2.6 ; la bascule V3 du `.venv`.

## 4. Commits

- aef24c6 — le code de l'environnement, des tâches, des solveurs, du jeu ; 8 tests.
- de491ef — la première version de ce rapport ; les fichiers de test mesurés seuls ; l'empreinte de pytest canonique.
- 617fe96 — coût d'un pas divisé ; pytest jamais sans cible ; tests lents des commits écartés.
- e744dee — la lecture du jeu pour le pilote ; 9 tests.
- fc9f13c — remplacement limité aux fonctions de premier niveau ; commits en sous-tâches de 8 opérations ; aucune variable de fils
  imposée à pytest.
- 340b2a4 — lire une partie depuis tout élément visible ; les ouvriers héritent du monde du principal.
- le commit de PLAN-REFLEXION §10 et de cette version du rapport.
