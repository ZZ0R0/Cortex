# PLAN-RAISONNEMENT — rendre Cortex intelligent : prévoir, viser, vérifier, apprendre

Décidé par l'utilisateur le 3 novembre 2026 après-midi (« développe l'idée selon les normes actuelles des LLM et pousse l'intelligence
à fond, consigne tout et ajoute dans ce qui sera fait avant la fin de la journée »). Prolonge `docs/PLAN-CODE-CONTRAINTES.md` (C0–C6) et
`docs/PLAN-TUTEUR.md`. État de chaque point : décidé (à faire), en cours, fait.

# 1. Le constat

## 1.1 Ce que le programme sait faire, ce qu'il ne sait pas

Le programme (un réseau de 2 à 3 M de paramètres qui choisit une option dans les listes de takalaya) répond à « quelle option vient
d'habitude ici ? », pas à « quelle option produit ce que je veux ? ». Mesures :
- il propose `return x // 383` pour `is_woodall` (passe les 3 tests visibles par hasard) et `sorted(M, key=sorted)` pour « trier les
  lignes par leur somme » ;
- son choix appris vaut à peine mieux que la fréquence (51,4 % contre 47,6 % pour le tuteur seul, choix guidé sur MBPP) ;
- la taille n'aide pas (7,4 M = 2 M sur les trous) ; le volume aide (300 k → 1 M de trous : 27,9 → 32,3 % ; 4 époques 33,6 %) ;
- le calcul au moment de répondre aide : solveur à 10 / 100 / 1 000 / 10 000 programmes → 12 / 25 / 42 / 54 justes (juge ancien ; 45 au
  juge strict à 10 000).

## 1.2 Ce qui rend les grands modèles performants en 2026, et l'équivalent chez nous

Chaque ligne : la pratique, ce qu'elle fait, ce qu'elle devient dans Cortex.
1. **Pré-entraînement massif** : le modèle compresse des milliers de milliards de mots et en tire un modèle implicite de ce que font
   les choses. Chez nous : la connaissance est EXPLICITE dans takalaya (faits, types, successions, et désormais effets), et le réseau
   apprend à choisir sur des millions de pas (trous, tâches) — on ne compresse pas le monde dans les poids.
2. **Récompense vérifiable (RLVR)** : les modèles de raisonnement sont entraînés par renforcement sur des problèmes dont la réponse se
   vérifie (maths, code avec tests). Chez nous : le juge strict (≥ 200 entrées par tâche) et des dizaines de milliers de tâches fabriquées.
3. **Calcul au moment de répondre** (« réfléchir plus longtemps ») : le modèle explore, se trompe, revient en arrière, se vérifie avant
   de répondre ; plus il réfléchit, mieux il répond. Chez nous : la recherche dans les listes, les versions de takalaya (essayer,
   rembobiner), le carnet d'hypothèses ; la courbe budget → justes est déjà mesurée.
4. **Récompense par étape** (process reward model) : un second modèle note chaque étape du raisonnement, pas seulement la réponse
   finale, pour couper tôt les mauvaises branches. Chez nous : l'estimation de valeur du programme partiel (probabilité qu'il finisse
   juste), entraînée sur les issues de la recherche.
5. **Outils** : le modèle exécute du code, cherche, observe le résultat avant de continuer. Chez nous : le bac d'exécution et takalaya ;
   l'exécution doit entrer DANS chaque pas (voir les valeurs intermédiaires), pas seulement à la fin.
6. **Distillation de la recherche** (AlphaZero, itération d'experts, STaR) : la recherche trouve mieux que le réseau seul ; le réseau
   apprend à imiter la recherche, puis la recherche part du réseau amélioré. Chez nous : C6, la boucle d'auto-amélioration.
7. **Données synthétiques** : les modèles récents s'entraînent sur des problèmes générés puis filtrés par un vérificateur. Chez nous :
   la fabrique de tâches (fonctions du corpus exécutées sur des entrées générées, mutations).
8. **Vote et accord** (self-consistency) : tirer plusieurs réponses, garder celle sur laquelle elles s'accordent. Chez nous : entre K
   programmes qui passent les tests visibles, garder celui dont les sorties s'accordent avec le plus d'autres sur des entrées générées.
9. **Mémoire et recherche d'exemples** : retrouver un cas proche déjà résolu et s'en servir de modèle. Chez nous : les tâches résolues
   rangées dans takalaya, retrouvées par la forme de l'énoncé et des tests.
10. **Abstractions apprises** (bibliothèque, DreamCoder) : les morceaux qui reviennent deviennent des fonctions nommées ; chaque notion
    apprise raccourcit les solutions suivantes. Chez nous : un calque de fonctions apprises dans takalaya.
11. **Courbes d'échelle** : mesurer comment la qualité monte avec les données, la taille, le calcul de recherche, et investir là où la
    pente est la plus forte. Chez nous : volume et calcul de recherche montent, taille non — on investit dans les deux premiers.

# 2. La cible : un programme qui raisonne sur les effets

## 2.1 Le cycle d'une tâche — décidé

1. **Comprendre le but en valeurs** : l'énoncé et les tests donnent des couples entrée → sortie attendue (MBPP 12 : `[[0, 5], [1, 1]]` →
   `[[1, 1], [0, 5]]`).
2. **Proposer** : les tuteurs (grammaire, types, successions, énoncé) et le calque des effets donnent les options.
3. **Simuler** : chaque programme partiel est exécuté sur les entrées ; on voit la valeur obtenue.
4. **Évaluer** : on compare la valeur obtenue et la valeur attendue (même contenu dans un autre ordre → une permutation → `sorted` ; la
   clé doit donner 2 pour `[1, 1]` et 5 pour `[0, 5]` → `sum`) ; l'estimation de valeur note la branche.
5. **Revenir en arrière** si la branche est morte (versions de takalaya).
6. **Vérifier** avant de rendre : juge strict sur entrées générées, accord entre candidats.
7. **Apprendre** : la solution vérifiée devient une démonstration ; ses morceaux communs deviennent des fonctions apprises.

## 2.2 Les pas — décidés, dans l'ordre de dépendance

- **I1 — le calque des effets** : exécuter les fonctions et méthodes de la bibliothèque standard (et les natifs) sur des entrées
  générées par type ; ranger dans takalaya les couples entrée → sortie et les propriétés tirées (même longueur, même contenu, ordre
  croissant, change le type, rend un booléen…) ; lecture « quelles opérations transforment A en B ? ». Mesure : part des pas des
  références de MBPP où l'opération nécessaire est dans les 5 / 20 premières réponses à cette question.
- **I2 — la recherche dirigée par les valeurs** : le solveur exécute le programme partiel à chaque pas et range les options par l'écart
  entre valeur obtenue et valeur attendue, avec le calcul des effets ; plus la valeur de branche. Mesure : MBPP test justes au juge strict
  à budget 100 / 1 000 / 10 000 (aujourd'hui 45 à 10 000), HumanEval en contrôle.
- **I3 — les fonctions apprises** : extraire des solutions vérifiées (références de MBPP train, solveur, fonctions du corpus) les
  sous-programmes qui reviennent, les ranger comme fonctions nommées dans un calque `appris`, les offrir comme options. Mesure :
  profondeur (nombre de choix) des solutions de référence de MBPP test avant / après, justes au juge strict.
- **I4 — la fabrique de tâches** : des dizaines de milliers de tâches avec juge (fonctions du corpus côté train exécutées sur des entrées
  générées, sorties enregistrées ; mutations ; variantes de MBPP train), classées par difficulté (profondeur), pour C6 et pour le
  renforcement. Mesure : nombre de tâches valides, part résolue par le solveur actuel par tranche de difficulté.
- **C6 — la boucle d'auto-amélioration** (déjà décidée) : avec I1–I4, plus l'estimation de valeur par étape et l'accord entre
  candidats ; distillation de la recherche dans le réseau, tour après tour, du plus facile au plus dur. Mesure : MBPP test justes au juge
  strict, tour après tour.

## 2.3 Ce qui sera fait avant la fin du 3 novembre — décidé

Lancés dans l'après-midi du 3 novembre : I1, I2, I3, I4 en parallèle (quatre agents, modules neufs, ≤ 2 processus chacun) ; C6 dès
que C4c rend la main. Objectifs du soir : I1 couverture mesurée ; I2 premier chiffre au juge strict ; I3 profondeur mesurée ; I4 au moins
10 000 tâches valides ; consignés dans CLAUDE.md et ici.

# 3. Le même principe pour le texte et la réflexion — proposé

- **Texte** : le marcheur de 2Wiki raisonne déjà sur des faits (relations) ; l'équivalent des effets est la vérification d'une réponse
  par le chemin inverse et par la cohérence des faits (tuteurs G5).
- **Réflexion** : prédire l'effet d'une correction avant de lancer les tests (G8 : verdict prédit à 98,6 %) ; comparer la valeur obtenue
  et la valeur attendue d'un test rouge (G4b : la valeur au `return` désigne la bonne variable 71,2 % du temps).

# 4. Les cinq leviers et l'échéance de minuit (décidé le 3 novembre 2026, 20 h 30)

Demande de l'utilisateur : les 5 leviers principaux pour que le modèle performe, et « un modèle correct avec des résultats corrects d'ici
minuit ». Classement de l'assistant, fondé sur les mesures du jour :
1. **La granularité des actions** (architecture de la génération) : écrire par lignes à trous au lieu de nœud par nœud (26 choix médians
   pour 2 lignes ; 31,8 % résolu à ≤ 5 choix, 3,3 % au-delà de 40) — I5.
2. **La recherche guidée par l'exécution** (calcul au moment de répondre) : la plus forte hausse mesurée (35 → 46 à 1 000) ; la pousser
   dans les boucles et les sous-expressions — suite d'I2.
3. **La connaissance composée** : effets composés, opérateurs, compréhensions (I1 ne trouve qu'un appel) — I5.
4. **La méthode d'entraînement** : distiller la recherche dans le réseau sur des milliers de tâches vérifiées (372 tâches aujourd'hui ;
   le réseau n'ajoute plus rien au juge strict) — C6 tour 2 avec la recherche d'I2.
5. **La vérification et le choix** : accord entre candidats sur entrées tirées (56 % de verts dégénérés ; plafond mesuré par C4c : un vert
   juste n'existe que pour une partie des tâches vertes) — I6.
**Ce qui n'est pas un levier aujourd'hui** : la taille du réseau (7,4 M = 2 M sur les trous ; le témoin texte de 33,6 M apprend par cœur).
**Échéance de minuit** : un agent d'assemblage compose à partir de 22 h 30 ce qui est poussé (`poc/code_sachable/systeme.py`), règle sur
MBPP validation, mesure sur MBPP test entier à 1 000 programmes au juge strict, contre la base d'I2 (46) dans les mêmes conditions.

# 5. Décisions de conception de l'utilisateur (3 novembre 2026, 20 h 45) — elles corrigent le §4

1. **Gabarits et nœud par nœud COOPÈRENT, ils ne prennent pas le relais l'un de l'autre.** Pas de « on essaie un gabarit, sinon on retombe
   sur le nœud par nœud ». Les deux travaillent sur le même programme partiel en même temps : un gabarit (une ligne ou une expression à
   trous) propose une ossature par le haut ; chaque choix de nœud par le bas réduit les gabarits encore compatibles, et chaque gabarit
   retenu fixe des nœuds. Le score d'une option de nœud tient compte des gabarits compatibles avec elle, et le score d'un gabarit tient
   compte des nœuds déjà posés. Exemple : après `for ⟨x⟩ in ⟨L⟩:` posé nœud par nœud, les gabarits de corps compatibles (`if … :
   acc.append(x)`, `acc += x`) remontent ; si le gabarit `acc.append(x)` est retenu, son nœud `append` est posé d'un coup et les trous
   restants se remplissent nœud par nœud.
2. **Vérifier ligne par ligne contre quelque chose de concret, pas contre la seule sortie finale.** En général il y a une bonne manière
   d'arriver au but : chaque ligne doit produire la bonne valeur intermédiaire. Source de ces valeurs : à l'entraînement, la référence
   exécutée ligne par ligne (trace des valeurs intermédiaires) ; au moment de répondre, des valeurs intermédiaires attendues prédites
   (réseau appris sur ces traces, et calque des effets remonté depuis la sortie). On compare des VALEURS, pas des textes, pour qu'une
   écriture équivalente passe.
3. **Les compositions passent par les NŒUDS COMPOSÉS de takalaya**, comme pour le texte : un composé (`sorted(set(A))`, une ligne
   entière) est un seul nœud, donc un assemblage complexe se choisit en un seul pas ; ses feuilles se remplissent ensuite. Les composés
   existent déjà dans les bases `code-*.rkyv` (formes D138, `nodes_of_form`, `form_place_values`, et D160–D175 `sequence_form_key`,
   `links_top`). On s'en sert au lieu de tables recalculées en Python ; les effets d'un composé (exécuté une fois) se rangent sur le composé.
4. **Les données** : toutes les tâches dont la référence est connue (les 3 056 fonctions de la fabrique, les fonctions courtes du corpus, MBPP
   train) se décomposent DIRECTEMENT en démonstrations (comme C4 l'a fait pour MBPP train), avec leur trace de valeurs par ligne — on
   n'attend pas que la recherche les trouve. La boucle sert ensuite à ajouter ce que la recherche trouve en plus.
5. **La batterie de tests et la coopération du point 1 sont imbriquées** : les propriétés attendues (batterie d'I6) et les valeurs
   intermédiaires attendues (point 2) guident à chaque pas le choix entre gabarits et nœuds.

Correction d'un chiffre de l'assistant : le marcheur n'a pas vu que 372 tâches ; il a été entraîné sur les références décomposées de MBPP
train (278 tâches décomposées), 69 fonctions du jeu de C2 et 1 886 fonctions courtes du corpus (C4). Les 11 476 tâches de la fabrique
(3 056 programmes distincts) datent du 3 novembre, 17 h, et n'étaient pas encore décomposées : c'est corrigé par le point 4.
Nouvelle pièce : I7, vérifier ligne par ligne (`traces.py`, `verif_lignes.py`).
