# PLAN-FUSION F0 et F2 — l'ablation des traits, puis l'encodeur par propagation sur le graphe (1ᵉʳ–2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Fable, lancé le 1ᵉʳ novembre à 22 h 50 par le coordinateur. Périmètre : `poc/pilote/*.py`, `poc/tests/test_pilote_*.py` ; rien dans
`poc/reflexion/`, `poc/connaissance/`, `poc/trous/`, `poc/code_python/`, `poc/temoin/`, `poc/intellect/`, `takalaya/`.

**De quoi on parle.** Le pilote sur le code (PLAN-REFLEXION §12, §15, §19 ; `poc/pilote/code_*.py`) est un petit réseau (0,41 M de
paramètres) qui, à chaque pas, voit l'état d'une tâche de code dans takalaya et choisit une action parmi celles que takalaya permet. Jusqu'ici
(`code_etat.Etat`), l'état est une LISTE de lignes d'entiers : une ligne par nœud de la fenêtre, faite de traits écrits à la main (le type, le
rôle, mais aussi « est la cible du cadre courant », « est dans le fichier de la racine », « son nom est une valeur du but », « nommé par un
retour en échec », la profondeur…), et rien ne relie une ligne à une autre. **F0** mesure ce que ces traits valent : le même pilote,
réentraîné sans eux. **F2** remplace la liste par un CALQUE DE TRAVAIL — des nœuds de takalaya reliés par leurs arêtes réelles — encodé par
PROPAGATION (k tours où chaque nœud reçoit les messages de ses voisins, pondérés par le rôle de l'arête), sans aucun trait écrit à la main.

Code : `poc/pilote/code_graphe.py` (neuf : `EtatGraphe`, `Voisinage` / `VoisinageEnvironnement`, `Vecteurs`, `Propagation`, `PiloteGraphe`,
`RapideGraphe`) ; `code_etat.py` (les ablations de F0 : `ABLATIONS`, `ablater_lignes`, le trait `graphe`) ; `code_entrainer.py` (`--ablation`,
`--graphe`, `--tours`, les arêtes dans `compacter` / `assembler`) ; `code_demonstrations.py` (`etat_de`, les arêtes dans `en_tableaux`, le
vocabulaire des arêtes) ; `code_boucle.py` (chargement d'un `PiloteGraphe`, `EtatGraphe`, `RapideGraphe`, rembobinage des vecteurs).
Tests : `poc/tests/test_pilote_code_graphe.py` (4).

## 0. Chiffres bruts

(Les sections 1 à 4 expliquent chaque chiffre.)

**F0 — l'ablation (367 tâches fabriquées v2 : dev 173 + test 194, pilote 0,41 M typé, imitation seule, même recette : 10 époques sur
`code-v2-typee`, 73 473 pas)**

| pilote | imitation dev forcé (actions justes) | boucle fermée 367 | paramètre | renommage | remplacement | nom mort | faute | ordre |
|---|---|---|---|---|---|---|---|---|
| (a) tel quel (P1, `pilote-code-v2typee-02m.pt`) | 99,659 % | **320** | 110 / 110 | 87 / 87 | 31 / 33 | 40 / 40 | 43 / 82 | 9 / 15 |
| (b) sans les traits à la main (`-sans-traits`) | 98,36 % (17 902 / 18 200) | **300** | 110 / 110 | 84 / 87 | 28 / 33 | 40 / 40 | 33 / 82 | 5 / 15 |
| (c) sans les noms (`-sans-noms`) | 96,59 % (17 579 / 18 200) | (en cours) | | | | | | |

(la suite au fil du travail)

## 1. F0 — l'ablation

### 1.1 — Ce qu'on retire, exactement

Une ligne de nœud (`code_etat.Etat.ligne_de_noeud`) a 40 colonnes : le genre (1), quatre symboles, douze catégories, un mot de seize
drapeaux, six jetons du nom, seize jetons du texte court. Sur un cas réel — la fonction `valeur_en_texte` de `poc/code_python/convention.py`,
cible d'une tâche « ajouter le paramètre strict » — la ligne dit : genre nœud ; symboles `type:fonction`, (rôle : rien), `but:ajouter_paramètre`
(elle est la cible d'un cadre de ce but), (verdict : rien) ; catégories position 1, rang 0, profondeur dans la vue 3 (c'est le nœud en cours),
âge du retour 0, …, profondeur du cadre 1, 6 parties, 7 appelants ; drapeaux : calque, courant, cible ici, fichier du cadre, fichier de la
racine ; puis les jetons de « valeur_en_texte » et de « def valeur_en_texte(v) -> str: ».

**(b) `sans_traits`** garde, sur les lignes de nœud : le genre, le type, le rôle, la position dans la fenêtre, le rang dans le rôle, les
drapeaux structurels (neuf, calque, remplacé, courant, caché), le nom et le texte. Disparaissent : la sorte du but dont le nœud est la cible,
le verdict du dernier retour qui le nomme, la profondeur dans la vue et le trait `sous_tests` qu'elle porte, l'âge du retour, les rangs parmi
les sites à faire / les résultats / les vus, la profondeur du cadre, le nombre de parties, le nombre d'appelants, `nom_du_but`, et les onze
drapeaux de contexte (cible ici / plus haut, calque / parent / remplaçant du courant, symbole du but, dans un échec, site du cadre, fichier du
cadre, fichier de la racine) ; et, sur les candidats d'une décision `valeur`, le rang `valeur_actuelle` (« ce candidat est la valeur que la
source porte déjà »). Les lignes qui ne sont pas des nœuds (but, valeurs du but, état de la tâche, retours, résultats) sont gardées : ce sont
les faits de la tâche, pas des traits d'un nœud. **(c) `sans_noms`** remplace tous les jetons de nom et de texte, sur toutes les lignes, par le
jeton 1 (`</say>`, jamais dans un nom) ; les symboles restent (dont les 182 constantes `val:nom=…` du vocabulaire).

L'ablation s'applique en colonnes sur les démonstrations déjà faites (`code_entrainer.compacter`) et, en boucle fermée, dans `Etat.ligne`
(trait `ablation:<nom>` gardé avec le modèle) : le réseau voit la même chose des deux côtés.

### 1.2 — Ce que ça donne

Voir le tableau du §0. Lecture de (b) : sans les traits, le pilote perd 20 tâches sur 367 (320 → 300) : 10 fautes (43 → 33 sur 82), 4 ordres
(9 → 5 sur 15), 3 renommages (87 → 84), 3 remplacements (31 → 28) ; paramètre et nom mort ne bougent pas. Les traits ne sont pas le plafond
(300 sans eux), mais ils portent 20 tâches, surtout la faute (le trait `valeur_actuelle` et « son fichier est sous tests/ », §15.8) et l'ordre
(`nom_du_but`, §15.3). C'est ce que l'encodeur par propagation doit retrouver par les arêtes.

(la suite au fil du travail)

## 2. F2 — l'encodeur par propagation

(au fil du travail)

## 3. Le journal du travail

- 22 h 50 — lecture des documents et du pilote ; F0 : `ablater_lignes` dans `code_etat.py`, `--ablation` dans `code_entrainer.py` ; les deux
  réentraînements (b) et (c) lancés sur la carte (4 min chacun), puis les trois boucles fermées en chaîne (8 ouvriers).
- 23 h 00 — `code_graphe.py` écrit ; essai de fumée sur deux tâches réelles du dev v2 (paramètre, faute) : 0 pas exclu, 54 à 486 nœuds par
  pas, 200 à 1 700 arêtes ; la propagation incrémentale rendait des vecteurs faux (écart 0,15) : un nœud absent du calque pendant un pas
  gardait un vecteur calculé avant que ses sources changent — corrigé (une entrée ne vaut que si elle a été vue au pas précédent).
- 23 h 25 — F0 (b) : 300 / 367. Tests `test_pilote_code_graphe.py` 4 / 4.

## 4. Ce qui reste

(au fil du travail)

## 5. Ce qu'il faut à takalaya

(au fil du travail)

## 6. Commits

(au fil du travail)
