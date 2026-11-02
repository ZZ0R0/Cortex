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

(au fil du travail)

## 2. Les démonstrations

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
- Constat de départ : le gel des démonstrations F2 (`code-v2-graphe`, HEAD du jeu v2 `43544ba`) ne contient pas P4 (`fc4168d`, 1ᵉʳ
  novembre 20 h 33) ; le jeu v3 (`reflexion-v3`, HEAD `c62cd72`) le contient : F3 se joue sur un gel neuf `gel-c62cd72`. Les lignes du
  jsonl v3 n'ont pas `textes_modifiés` ni `contrôle` (retirés à l'écriture, `jeu.py` l. 130) : le texte muté se refait par
  `taches.mutations_de` (déterministe : même sorte, même ligne, même octet), les tests cassés par `recherche.tuer` (pytest en cache).

## 8. Ce qui reste

## 9. Ce qu'il faut à takalaya

## 10. Commits
