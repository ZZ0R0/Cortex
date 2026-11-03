# C6 de PLAN-RAISONNEMENT : la boucle d'auto-amélioration (3 novembre 2026)

Agent : C6 (Opus). Code neuf : `poc/code_sachable/boucle.py` ; test : `poc/tests/test_raisonnement_boucle.py`. Données :
`poc/data/raisonnement/c6-boucle/` (un dossier par tour) ; modèles `poc/data/modeles/marcheur-code-c6-tour<k>.pt`. Rien d'existant n'a
été modifié dans `poc/code_sachable/`.

État : en cours.

## 0. De quoi il s'agit

**La tâche** (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions. Un
programme est **vert** quand il passe les trois assertions ; il est **juste** quand le **juge strict** de C4c le déclare juste : la
référence et le programme sont exécutés sur ≥ 200 entrées tirées (MBPP 12 : `sort_matrix([[6, 17, -5], [14, -17, 20, -8, -14], [-12]])`)
et rendent partout la même valeur. Un vert qui n'est pas juste est **dégénéré** (MBPP 20 : `return x // 383` passe les trois tests de
`is_woodall`).

**La recherche** (C4 suite, `recherche.RechercheReseau`) : meilleur d'abord dans les listes du tuteur de l'énoncé ; à chaque trou du
programme partiel, chaque option reçoit le score log p_tuteur + λ · log p_réseau (λ = 1), où p_réseau est la sortie du **marcheur** (un
réseau de 2,9 M de paramètres qui lit l'énoncé, les tests, le programme partiel et les options). Elle exécute les programmes complets
dans l'ordre du score jusqu'au premier vert ou jusqu'au budget (1 000 programmes). Réglage de la mesure de référence de C4c (35 justes
au juge strict sur MBPP test) : marcheur `marcheur-code-c4b-enonce-anonyme` (paramètres écrits p1, p2… pour le réseau), bornes de C3
(6 instructions, 2 blocs imbriqués, 2 étages), 90 s par tâche. La boucle garde exactement ce réglage ; le test
`test_raisonnement_boucle_recherche_rejeu_et_passage` vérifie que la recherche de la boucle rend le même programme au même rang que
celle de C4 suite (MBPP 141 au 2ᵉ programme, MBPP 127 au 16ᵉ), et la reproduction a été vérifiée sur 6 tâches (mêmes rangs, mêmes
programmes).

**Une démonstration** : un programme écrit comme la suite des choix qui le construisent dans les listes (MBPP 141 : trou d'instruction →
`renvoi{valeur:appel}` ; trou d'expression → `Call(func=Name,args=Name)` ; nom appelé → `sorted` ; argument → `nums` ; trou
d'instruction → `⟨fin⟩`), avec, à chaque choix, la liste offerte et le rang de l'option prise. Le marcheur apprend à mettre l'option prise
au premier rang. Jusqu'ici, ses démonstrations étaient les références de MBPP train décomposées (278 tâches sur 372 ; les 94 autres
ont une référence qui sort des listes) et 72 fonctions du corpus.

**Un tour de la boucle** (itération d'experts : la recherche trouve, le juge vérifie, le réseau apprend de la recherche, la recherche
repart du réseau amélioré) :
1. la recherche tourne sur des tâches d'ENTRAÎNEMENT, en mode « tous les verts » : elle ne s'arrête pas au premier vert, elle continue
   jusqu'au budget et garde jusqu'à 40 verts ;
2. chaque vert passe au juge strict ; seuls les justes restent ;
3. les justes les plus courts (au plus 2 par tâche, au plus 2 choix de plus que le plus court) sont rejoués choix par choix : ce sont les
   nouvelles démonstrations ;
4. le marcheur est réentraîné de zéro (même réseau, même graine, 30 époques) sur les références décomposées + toutes les
   démonstrations trouvées aux tours 0..k ;
5. mesure : MBPP test (499 tâches), la même recherche à 1 000 programmes avec le réseau du tour, premier vert jugé par le juge strict.

**Pas de fuite** : la boucle ne cherche que sur MBPP train et sur les tâches de la fabrique I4 ; `verifier_sans_fuite` lève si une
démonstration trouvée vient de MBPP test, de validation ou de HumanEval ; la fabrique n'est acceptée que si chaque variante de MBPP vient
d'une tâche de MBPP train (`preparer_tranches`). Les démonstrations de MBPP test du fichier de C4 suite ne servent qu'à la mesure guidée
(`entrainer.partager` les met à part), comme pour le réseau de base.

## 1. Tour 0 : la recherche de base sur MBPP train

### 1.1 La collecte (MBPP train, 372 tâches, 1 000 programmes, « tous les verts », 2 ouvriers, 67 min)

Le marcheur de base (`marcheur-code-c4b-enonce-anonyme`) cherche sur chaque tâche de MBPP train ; les comptes du tuteur sont refaits sans
la référence de la tâche (sa propre solution n'est pas dans les listes). Lecture de la ligne « 1 000 » : 58 tâches ont un vert parmi
les 1 000 premiers programmes ; le premier vert est juste au juge strict pour 29 ; 32 ont au moins un vert juste (le plafond).

| budget | tâches avec un vert | premier vert juste (strict) |
|---|---|---|
| 10 | 20 | 15 |
| 100 | 35 | 22 |
| 1 000 | 58 | 29 |

- 593 verts en tout, 308 justes au juge strict ; 10 tâches mêlent justes et dégénérés, 26 n'ont que des dégénérés (MBPP 605 « nombre
  premier » : `v1 = num & 1` ; MBPP 667 : `return 2` ; MBPP 741 : `return s == 'aaa' and s == s`).
- **47 démonstrations nouvelles sur 32 tâches**, 6 choix en médiane. **28 des 32 tâches avaient déjà leur référence décomposée** : la
  boucle n'y ajoute qu'une seconde écriture (MBPP 624 : la référence de C4 suite plus `v1 = string.upper()` / `return v1`). **4 tâches
  sont nouvelles** (la référence sortait des listes) : MBPP 635 et 940 (« heap sort » → `return sorted(iterable)`), MBPP 789
  (`v1 = s * l`), MBPP 800 (`text.replace(' ', '')`).
- Défaut de la sélection : la seconde démonstration d'une tâche est parfois une écriture inutilement longue (`sorted(sorted(iterable))`,
  2 choix de plus que `sorted(iterable)`) ; gardée (juste au juge strict), elle est rare (15 sur 47).

### 1.2 Le réseau du tour 0

Réentraîné de zéro sur 403 démonstrations d'entraînement (356 de base + 47), même graine, 30 époques (meilleure : 14ᵉ). Choix guidé
(part des pas où l'option de rang 1 du réseau est celle de la référence) : MBPP validation 53,85 → 54,04 %, MBPP test 51,82 → 52,17 %.
