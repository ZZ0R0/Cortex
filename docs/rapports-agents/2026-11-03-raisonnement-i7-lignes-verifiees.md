# I7 de PLAN-RAISONNEMENT : vérifier chaque ligne contre une valeur intermédiaire (3 novembre 2026, soir)

Agent : I7 (Opus). Code neuf : `poc/code_sachable/traces.py` (les traces de référence), `poc/code_sachable/verif_lignes.py` (le
prédicteur, le juge de ligne, le vérificateur dans la recherche, la fumée). Tests : `poc/tests/test_raisonnement_traces.py` (4),
`poc/tests/test_raisonnement_verif_lignes.py` (4). Données : `poc/data/raisonnement/i7-lignes-verifiees/`. Aucun module existant modifié
(`recherche_valeurs.py`, `recherche_blocs.py`, `effets.py`, `accord.py`, `lignes.py`, `compositions.py`, `boucle.py`, `systeme.py`) ;
rien dans `takalaya/`, `poc/pilote/`, `poc/reflexion/`. Aucune mesure sur MBPP test ni HumanEval (règle de 20 h 45).

## 0. Chiffres bruts

(rempli plus bas, §2 à §4)

## 1. De quoi il s'agit

**Le défaut visé** (décision 2 de l'utilisateur, 20 h 45) : la recherche d'I2 (`recherche_valeurs.py`) exécute chaque début de programme
sur les entrées visibles et range la branche par la proximité de ses variables à la SORTIE FINALE. Une ligne intermédiaire juste peut
être loin de la sortie. Cas réel, MBPP 18 (`remove_dirty_chars("probasscurve", "pros")` doit rendre `'bacuve'`) : la référence commence
par `count = get_char_count_array(second_string)` (une liste de 256 compteurs), puis `str_list = str_to_list(string)` (la liste des 12
caractères) ; ni l'une ni l'autre ne ressemble à `'bacuve'` (proximité d'I2 : 0, sorte différente). L'utilisateur veut que chaque ligne
soit vérifiée contre la valeur intermédiaire qu'elle doit produire, et que la comparaison porte sur des VALEURS, pas des textes
(`v1 = E` puis `return v1` doit passer comme `return E`).

**Trois pièces** :
1. **les traces de référence** (`traces.py`) : chaque référence connue côté entraînement est exécutée dans le bac, instruction par
   instruction, sur les entrées de ses tests ; après chaque instruction, la valeur de chaque nom écrit et ses propriétés sont
   enregistrées ;
2. **le prédicteur de valeur intermédiaire** (`verif_lignes.Predicteur`) : à partir de l'énoncé, des exemples visibles et du programme
   partiel, la probabilité de chaque propriété de la valeur que la prochaine ligne produit ; plus la **remontée** (une opération connue
   mène-t-elle de cette valeur à la sortie ?) ;
3. **le vérificateur de ligne** (`verif_lignes.AvecVerifLignes`, `brancher`) : dans la recherche, chaque ligne exécutée est notée par
   l'accord entre sa valeur réelle et la valeur attendue ; s'y ajoutent un **juge de ligne** appris (`JugeDeLigne`, §4.2) et la batterie
   d'I6 sur les verts.

## 2. Les traces de référence

### 2.1 Ce qu'une trace contient

Cas réel, MBPP 12 (`sort_matrix`, référence `result = sorted(M, key=sum)` puis `return result`), entrée
`[[1, 2, 3], [2, 4, 5], [1, 1, 1]]`, sortie attendue `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]` :
- pas 1, instruction 0, sorte « après » : `result` = `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`, sorte « l » (liste), longueur 3, empreinte
  `f704fae849a0`, code des propriétés `111100-01110100--` ;
- pas 2, instruction 1, sorte « retour » : `__ret`, même valeur, même empreinte.

**Le code des propriétés** : un caractère par propriété (« 1 » vraie, « 0 » fausse, « - » ne s'applique pas), dans l'ordre de
`traces.PROPRIETES`. Ce sont les relations de la valeur v à la sortie attendue y de la même entrée (égale ; même sorte ; même longueur ;
même contenu dans un autre ordre ; élément de y ; contient y ; **à un pas** de y) et à l'entrée principale a (égale à un argument ; même
longueur ; même contenu ; sous-ensemble ; élément de a) et des propriétés propres (croissante, décroissante, vide, ≥ 0, entier). Elles
reprennent celles d'I1 (`effets.PROPRIETES` : même contenu, croissant, élément de l'entrée…) et d'I6 (permutation, appartenance,
compte ≥ 0). Le code ci-dessus se lit : égale à la sortie, même sorte, même longueur, même contenu que la sortie ; pas un élément de y ;
pas égale à un argument ; même longueur et même contenu que M (une permutation de M) ; croissante au sens de Python (les lignes
`[1, 1, 1] ≤ [1, 2, 3] ≤ [2, 4, 5]`), pas décroissante, pas vide.

**« À un pas »** (la remontée par le calque des effets) : une des 38 opérations à un argument de `OPS_UN_PAS` (prises dans le catalogue
d'I1 : `len`, `sum`, `max`, `sorted`, `''.join`, `[::-1]`, `set`, `str`…) rend exactement y à partir de v. Exemple :
`v = [3, 1, 2]`, `y = 6` → vraie, par `sum`.

**Une boucle** : pour `acc = []` / `for x in nums: acc.append(x * x)` / `return acc` sur `nums = [1, 2, …, 8]`, la trace compte
`{"0a": 1, "1t": 8, "2a": 8, "1f": 1, "3r": 1}` (8 tours, 8 exécutions de `append`) ; les 6 premières exécutions de chaque instruction
sont écrites, les suivantes comptées ; le pas « fin de bloc » (`1f`) porte l'accumulateur entier `[1, 4, 9, 16, 25, 36, 49, 64]`.
Une fonction récursive (`fact(5)`) n'écrit que les pas de son exécution la plus extérieure (test `test_raisonnement_traces_boucle_et_recursion`).

Les propriétés sont calculées DANS le fils du bac par un seul texte Python (`traces.AIDE_PROPRIETES`), le même pour les traces et pour la
recherche : une ligne de la recherche et une ligne de la référence sont comparées par les mêmes codes et les mêmes empreintes (celle
d'I2, `recherche_valeurs.AIDE.__emp`), donc sur des valeurs.

### 2.2 Ce qui a été tracé

Format (pour C6) décrit en tête de `traces.py` : `traces-<source>.jsonl.gz`, une ligne par programme (`instructions`, puis
`executions` avec leurs `pas`). Lecture : `traces.lire_traces(source)`, `traces.lire_proprietes(code)`.

| source | programmes | entrées tracées | pas écrits | références sans exception |
|---|---|---|---|---|
| MBPP train + prompt | 382 | 1 144 | 10 334 | 380 |
| MBPP validation | 90 | 270 | 3 221 | 90 |
| fabrique d’I4 (fonctions du corpus) | 3 056 | 39 728 | 144 700 | 3 050 |
| corpus-io de C2 (fonctions courtes à entrées) | 248 (16 en erreur) | 710 | 2 578 | 231 |

Lecture de la ligne « fabrique d'I4 » : les 3 056 programmes distincts de la fabrique, chacun sur ses 3 entrées visibles et au plus 10
cachées (39 728 exécutions), ont donné 144 700 pas écrits ; 52 exécutions finissent sur une exception. Temps : 91 s pour tout, un
processus. Premier passage : 49 programmes de la fabrique et 22 de corpus-io en `MemoryError` au chargement — le fils du bac gardait la
mémoire d'une référence précédente (borne 2 Go) ; corrigé par un second essai sur un fils neuf (1 seul second essai au deuxième passage).
Restent en erreur dans corpus-io : 8 sans entrée lisible, 8 dont le module de contexte manque (`ModuleNotFoundError`).

**Les fonctions courtes du corpus de C4** (`corpus-court`, 12 000 fonctions) n'ont aucune entrée (aucun test) : elles ne se tracent pas
sans en générer ; celles qui ont pu en recevoir sont exactement les 3 056 de la fabrique d'I4 (même critère, entrées générées et
pureté vérifiée par I4). Non tracées : les 8 420 variantes de MBPP train de la fabrique (mêmes programmes que MBPP train, autres
entrées).

## 3. Le prédicteur de valeur intermédiaire

(à compléter)

## 4. Le vérificateur de ligne dans la recherche

(à compléter)
