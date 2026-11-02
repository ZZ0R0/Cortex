# Tuteurs G2 b — la suite de G2 : le tuteur aide-t-il le réseau ? (2 novembre 2026, nuit)

Agent : suite du groupe G2 de `docs/PLAN-TUTEUR.md` (Opus). Code : `poc/tuteurs/g2b_code_feuilles_suite.py` (importe
`g2_code_feuilles.py`) ; tests `poc/tests/test_tuteurs_g2b_code_feuilles_suite.py` (5 verts). Mesures : `poc/data/mesures/tuteurs/code-{106,121,137,110}.json` ;
données : `poc/data/tuteurs/g2b_code_feuilles_suite/` (balayages, boucles fermées, passe C1, cas 10). Aucun réseau entraîné ; le réseau g2m de F4 et
celui de P3-b sont seulement INTERROGÉS, sur le processeur (la carte n'a pas servi). Rien n'a été modifié dans `takalaya/`, `poc/pilote/`,
`poc/connaissance/`, ni dans le code de G2.

## 0. De quoi on parle

**Le pilote de F4** recrée un trou de P3 (un sous-arbre retiré d'une fonction) en trois pas : (1) le squelette (types et rôles des nœuds),
(2) pour chaque feuille du squelette, pointer une définition visible au site ou répondre ⟨ailleurs⟩, (3) copier les feuilles restantes d'un
sous-arbre de même forme. Le choix du pas 2 est fait par un réseau (g2m, 1,95 M de paramètres) qui donne un score à chacun des ~200 candidats.

**Le tuteur du cas 6** (G2, `tuteur_variable`) range les mêmes noms visibles par des signes lus hors du trou (un paramètre jamais lu ailleurs,
le nom lu juste avant, l'ordre des noms dans la signature, l'a priori par rôle compté au train).

**La question** : le principe « takalaya propose, le réseau choisit » (PLAN-TUTEUR §5 technique 3) — donner au réseau l'a priori du tuteur —
améliore-t-il le choix, sans réentraîner ? Deux façons de combiner, à chaque feuille :

- **le produit** : score(c) = log p_réseau(c) + λ · log p_tuteur(valeur de c). p_réseau est la probabilité que le réseau donne au candidat
  (softmax de ses scores) ; p_tuteur est la softmax des scores du tuteur (température τ), avec un plancher 10⁻⁴ pour une valeur qu'il ne
  propose pas, et une probabilité α pour ⟨ailleurs⟩ (que le tuteur ne connaît pas). λ = 0 : le réseau seul.
- **la coupe à k** : le réseau ne choisit que parmi les candidats dont la valeur est dans les k premiers du tuteur (⟨ailleurs⟩ reste permis).

Exemple, sur le cas réel de G2 (dev, celery `trace_task`, l'appel `task.__trace__(⟨?⟩, args, kwargs, request)`) : si le réseau donne `task`
0,41 et `uuid` 0,30, et le tuteur `uuid` 0,25 et `task` 0,24, alors à λ = 1 : log 0,30 + log 0,25 = −2,59 < log 0,41 + log 0,24 = −2,32 →
`task` reste choisi ; il faut que le tuteur sépare nettement les deux noms pour retourner le choix.

**Couverture à 1** d'un choix = part des feuilles où la valeur choisie est la bonne. Elle est mesurée en **boucle fermée** : chaque feuille est
remplie par le choix fait (pas par le corrigé), le décodeur du réseau et le tuteur voient les feuilles d'avant telles qu'elles ont été choisies.

## 1. Les chiffres bruts

**1 a. Le pas 2 au squelette du corrigé (feuilles « portée » des trous de P3 : 8 090 au dev, 9 122 au test).** λ réglé sur le dev, mesuré sur
le test. « Décisions justes » : toutes les feuilles du pas 2 (valeur juste, ou ⟨ailleurs⟩ quand la valeur n'est pas visible).

| politique | dev : feuilles portée justes | dev : décisions justes | dev : trous au pas 2 justes | test : feuilles portée | test : décisions | test : trous |
|---|---|---|---|---|---|---|
| réseau seul (g2m de F4) | **62,0 %** | **69,1 %** | **49,0 %** | **60,7 %** | **69,3 %** | **45,5 %** |
| tuteur seul (son premier parmi les candidats du réseau) | 37,5 | 41,8 | 19,8 | 41,2 | 41,7 | 21,0 |
| produit λ = 0,25, α = 0,02 (le meilleur au dev) | 62,1 | 68,9 | 48,3 | 60,8 | 69,3 | 45,5 |
| produit λ = 0,5, α = 0,02 | 62,0 | 68,6 | 47,8 | | | |
| produit λ = 1, α = 0,02 | 61,0 | 66,9 | 45,8 | 59,0 | 66,8 | 42,4 |
| produit λ = 2, α = 0,02 | 56,7 | 62,2 | 41,0 | | | |
| produit λ = 1, τ = 3 | 61,2 | 67,9 | 47,1 | | | |
| coupe aux 5 premiers du tuteur | 55,9 | 63,9 | 41,7 | | | |
| coupe aux 10 premiers | 60,1 | 66,9 | 45,9 | 59,9 | 68,2 | 44,3 |
| coupe aux 20 premiers | 61,2 | 67,7 | 47,5 | 59,9 | 68,2 | 44,3 |

Le tuteur hors boucle (son classement, sans choisir) sur les mêmes feuilles : dev 36,2 / 75,4 / 86,1 / 91,4 % à 1 / 5 / 10 / 20 ; test 40,7 /
79,4 / 87,9 / 92,3. (G2 mesurait 42,5 % à 1 au dev avec les feuilles d'avant du CORRIGÉ ; ici ce sont celles que le réseau a choisies.)

**1 b. La boucle fermée complète (le squelette du réseau, puis pas 2 combiné à λ = 0,25, puis pas 3) : arbre identique** (§2.4).

| | F4 g2m dev / test | P3-b g2m scindé dev / test |
|---|---|---|
| réseau seul (rapports F4, P3-b) | 24,2 / 20,4 % | 26,0 / 21,0 % |
| pas 2 combiné au tuteur | 24,1 / 20,3 % | 26,0 / 21,2 % |

**1 c. Les types de C1 dans les cas 21 et 37 ; le message de commit dans le cas 10.** (Expliqués en §3 et §4.)

| cas | jeu | exemples | avant (G2) à 1 / 5 / 20 | après à 1 / 5 / 20 | taille médiane avant → après |
|---|---|---|---|---|---|
| 21 forme rendue selon `-> type` | dev | 572 | 41,6 / 82,3 / 94,6 | **49,0** / 83,6 / 94,2 | 52 → 30 |
| 21 | test | 507 | 44,8 / 83,6 / 96,4 | **49,9** / 84,8 / 96,3 | 50 → 31 |
| 21 | Cortex | 2 929 | 35,0 / 79,6 / 98,8 | **46,5** / 81,2 / 98,9 | 40 → 31 |
| 21, annotations hors de la table de G2 (`Path`, `ndarray`, classes du dépôt) | dev | 230 | 57,0 / 93,0 / 99,1 | 64,3 / 94,8 / 98,7 | 80 → 29 |
| 21, idem | Cortex | 578 | 21,5 / 74,2 / 98,3 | **43,9** / 77,2 / 99,0 | 80 → 33 |
| 37 membres d'un `Path` : exemples trouvés | Cortex | 373 → **518** (+145 typés par C1) | | | |
| 37, les 145 typés par C1 seul, tuteur de G2 | Cortex | 145 | | 48,3 / 69,0 / 91,7 | 66 |
| 37, idem, tuteur restreint au type de C1 | Cortex | 145 | | 48,3 / 62,8 / 72,4 | |
| 37 | dev / test | 4 → 4 ; 6 → 13 | | test, 7 neufs : 42,9 / 42,9 / 85,7 | |
| 10 b nom d'une fonction neuve d'un commit | CommitPackFT dev | 149 | 1,3 / 6,0 / 12,8 | 2,0 / 7,4 / **18,1** | 12 → 42 |
| 10 b | CommitPackFT test | 382 | 1,8 / 5,8 / 11,0 | 2,9 / **12,8** / **19,4** | 13 → 37 |
| 10 b | Cortex (100 commits) | 253 + 231 | 0,4 / 3,2 / 5,9 ; 0,9 / 1,7 / 4,3 | 0,8 / 5,1 / 7,9 ; 0,9 / 2,6 / 4,3 | 50 → 60 |
| 10 a variable neuve `x = appel(…)` d'un commit | CommitPackFT dev | 60 | 15,0 / 50,0 / 55,0 | 16,7 / 48,3 / 53,3 | 25 → 35 |
| 10 a | CommitPackFT test | 228 | 16,2 / 28,1 / 30,7 | 16,2 / 25,0 / 32,5 | 30 → 39 |
| 10 a | Cortex | 153 + 211 | 2,0 / 4,6 / 4,6 ; 2,4 / 5,2 / 8,5 | 2,0 / 6,5 / 7,8 ; 2,4 / 5,2 / 9,5 | 30 → 40 |

## 2. Le tuteur combiné au réseau (cas 6, mesure 106)

### 2.1 Comment c'est mesuré

`balayer` joue le pas 2 du pilote g2m de F4 au squelette du corrigé, en boucle fermée, sur tous les trous de dev (4 466) puis de test (4 988),
pour 18 politiques à la fois : le calque et son encodage par le réseau sont calculés une fois par trou ; le décodeur (qui dépend des choix
d'avant) est rejoué par politique. Le tuteur est celui de G2, tel quel (`tuteur_variable`, poids `POIDS_VARIABLE`, a priori recompté sur les
mêmes 40 000 trous de train que G2, graine « cas6-comptes ») ; il reçoit un squelette dont les feuilles d'avant sont celles CHOISIES, et la
sorte de chaque feuille lue sur le squelette (`sorte_de_feuille` : d'accord avec la sorte de la cible pour 99,94 % des feuilles du dev).
Il intervient aux feuilles de sorte référence, définition, constante, attribut. 518 s pour le dev à deux ouvriers.

### 2.2 Ce que ça donne

**Le tuteur n'aide pas le réseau.** Le meilleur produit au dev (λ = 0,25, α = 0,02) fait 62,1 % contre 62,0 % au réseau seul ; au test
60,8 contre 60,7 : +0,1 point, dans le bruit. Dès λ = 1 le produit baisse (61,0 ; 59,0 au test), à λ = 2 il perd 5 points ; la coupe aux 5
premiers du tuteur perd 6 points, aux 20 premiers 0,8 point. Sur toutes les décisions du pas 2 (portée et autres), le réseau seul est le
meilleur (69,1 %) : le tuteur pousse vers un nom visible là où ⟨ailleurs⟩ était juste (feuilles « nom nouveau » : 86 % justes au réseau
seul, 83 % à λ = 0,25, 54 % à λ = 1).

**Pourquoi : les erreurs du tuteur et du réseau ne se complètent presque pas.** Sur les 8 090 feuilles portée du dev, réseau seul contre
tuteur seul :

| | tuteur juste | tuteur faux |
|---|---|---|
| réseau juste | 2 518 (31,1 %) | 2 499 (30,9 %) |
| réseau faux | **518 (6,4 %)** | 2 555 (31,6 %) |

Un choisisseur parfait entre les deux ferait 68,4 % (62,0 + 6,4) : c'est le plafond de toute combinaison des deux PREMIERS choix. Et quand
le réseau se trompe (3 073 feuilles), le bon nom est au rang 1 du tuteur 590 fois, aux rangs 2–5 1 267 fois, 6–20 671 fois, au-delà 509, absent
36 : le tuteur « garde le bon dans ses 20 premiers » surtout là où le réseau a déjà raison. Ce que le tuteur sait (proximité, nom jamais lu,
ordre de la signature, a priori par rôle), le réseau l'a déjà appris de ses 100 000 trous de train : les deux voient les mêmes signes.

### 2.3 Cas concrets (λ = 0,25, α = 0,02 ; `cas-concrets-combinaison.json`)

**Où le tuteur corrige.** Django, `contrib/flatpages/middleware.py`, `process_response` : `return ⟨TROU⟩` (retiré : `flatpage(request,
request.path_info)`), feuille `argument#1` de l'appel `flatpage`. Réseau : `response` 0,518, `request` 0,261, `self` 0,101, `settings`
0,077 ; tuteur : `self` 0,505, `request` 0,434, `response` 0,009. Le tuteur sait que `response` vient d'être lu juste avant (et qu'on le
rend plus haut tel quel), le réseau non : log 0,261 + 0,25 · log 0,434 > log 0,518 + 0,25 · log 0,009 → `request` (juste).

**Où le tuteur casse.** torch, `cuda/__init__.py`, `_raw_device_count_nvml` : `dev_count = c_int(-1)` puis `⟨TROU⟩` puis `if rc != 0:` ;
retiré `rc = nvml_h.nvmlDeviceGetCount_v2(byref(dev_count))`, feuille `cible#1`. Réseau : `rc` 0,425, `dev_count` 0,384, `nvml_h` 0,186 ;
tuteur : `byref` 0,603, `dev_count` 0,039, `rc` 0,022 (son signe « lié juste avant » pousse `dev_count`, et `byref` est un a priori de
rôle mal placé) → le produit choisit `dev_count` (faux). `rc` est lu juste après le trou (`if rc != 0`), comme plus haut après sa première
affectation : le réseau en tient compte, le tuteur range `rc` troisième.

### 2.4 La boucle fermée complète (arbre identique)

**Comment.** Le branchement est simple : dans chaque ouvrier, `code_trous_reseau.Decodeur` est remplacé par un décodeur dont les seules
décisions « feuille » (pas 2) suivent la politique, et `code_trous_mesurer.jouer_feuilles` par une enveloppe qui lui dit quel squelette et
quel calque il remplit (`_installer_combinaison`) ; le pas 1, le pas 3 et les verdicts sont le code de F4 et de P3-b tels quels. Contrôle :
le squelette juste est identique au rapport de F4 / P3-b au dixième de point (43,4 / 40,5 ; 47,2 / 45,1). Politique jouée : celle réglée au
dev (λ = 0,25, α = 0,02). Un ouvrier, 14 à 16 min par côté.

| | F4 g2m dev | F4 g2m test | P3-b g2m scindé dev | P3-b g2m scindé test |
|---|---|---|---|---|
| arbre identique, réseau seul (rapports F4 et P3-b) | 24,2 % | 20,4 % | 26,0 % | 21,0 % |
| **arbre identique, pas 2 combiné** | **24,1 %** | **20,3 %** | **26,0 %** | **21,2 %** |
| sans lettre libre : seul → combiné | 25,5 → 25,4 | 21,4 → 21,4 | 27,1 → 27,2 | 22,6 → 22,9 |
| au squelette du corrigé, arbre identique : seul → combiné | 36,2 → 35,4 | 30,2 → 29,9 | 37,3 → 37,1 | 31,7 → 31,8 |
| feuilles portée justes au squelette du corrigé (avec pas 3) | 62,6 → 62,7 | 62,0 → 62,1 | 65,2 → 65,8 | 64,2 → 64,9 |

**Lecture.** Sur l'arbre identique, l'effet est de −0,1 à +0,2 point : nul. Les feuilles de portée gagnent 0,1 à 0,7 point, mais les trous
entièrement justes ne bougent pas : quand le tuteur retourne un choix juste, une autre feuille ou le squelette du même trou est souvent
faux. **Réponse à la question : avec un vrai réseau déjà entraîné sur 100 000 trous, « takalaya propose (le tuteur du cas 6), le réseau
choisit » n'apporte rien à l'arbre identique ; la liste du tuteur n'est pas une coupe sûre (aux 20 premiers, −0,8 point) parce que le
réseau sait déjà ranger mieux que lui.**

## 3. Les types de C1 dans les cas 21 et 37 (mesures 121 et 137)

### 3.1 De quoi on parle

**C1** (`poc/connaissance/typage.py`, rapport `2026-11-02-plan-code-c0-c1-successions-types.md`) est l'inférence de types de Cortex : un index
de 18 268 modules (typeshed, paquets tiers relus) et, pour un fichier, `Analyse.type_de(expression)` → l'ensemble des classes qualifiées
possibles (`pathlib.Path`, `builtins.str`, `torch.Tensor`). Ce chantier l'appelle sur chaque fichier de dev et de test du partage de P3 (961
fichiers), sur 5 914 fichiers de train qui contiennent `->` (pour compter), et sur les 290 fichiers de Cortex (analysés ensemble, comme un
projet). Index 64 s, passe 253 s, un seul processus (2,1 Go).

### 3.2 Cas 21 — la forme de l'expression rendue selon `-> type`

**Ce que C1 ajoute, en deux morceaux.**

1. **La règle exacte élargie.** G2 n'exclut une forme que pour les annotations de sa table (`bool`, `int`, `str`, `list`…). C1 résout
   l'annotation en classes : `-> Path` → {`pathlib.Path`} ; une forme qui produit à coup sûr un natif que ces classes n'acceptent pas sort
   (sous `-> Path` : `littéral:str`, `f-chaîne`, `comparaison`, `constante:None` sauf `Optional`). La liste passe de 52 à 30 formes en médiane.
2. **Deux signes lus hors de l'instruction `return`** : « nom compatible » — un paramètre ou une variable liée avant le `return` a un type
   que l'annotation accepte ; « appel compatible » — un appel du corps, avant le `return`, rend un tel type. Les comptes (forme | annotation,
   nom compatible, appel compatible) viennent des 67 824 `return` annotés des 5 914 fichiers de train ; repli sur les comptes de G2.

**Cas concret** (dev, celery `utils/nodenames.py` l. 48, `-> Queue`, C1 : `kombu.entity.Queue`, un nom visible de type `Queue`) : avant,
`appel` (0,516), `nom` (0,510), `attribut`… sur 80 formes ; après, `nom` (1,202), `appel` (0,193), `attribut`, `indice`, `binop:Add` sur
29 ; attendu `nom` (rang 2 → 1). Second cas (dev, torch `distributed/checkpoint/optimizer.py` l. 212, `-> LoadPlan`, aucun nom de ce type
visible) : avant `nom` 0,61 puis `appel` 0,42 ; après `appel` 1,17 puis `nom` 0,20 ; attendu `appel`.

**Mesure.** Dev 41,6 → 49,0 % à 1 ; test 44,8 → 49,9 ; Cortex 35,0 → 46,5 ; à 5 et 20 presque inchangés. Le gain vient des SIGNES (signes
seuls : 49,1 au dev) ; la règle élargie seule fait 42,8 (+1,2) mais coupe la liste de 52 à 30 sans perdre de bons (à 20 : 94,4 contre 94,6).
Sur Cortex, annotations hors de la table de G2 (578 `return`) : 21,5 → 43,9 %. C1 résout l'annotation pour 83 % des `return` du dev
(477 / 572) et 98 % de Cortex. Répartition des signes au dev : non / non 291, oui / non 172, inconnu 95, non / oui 8, oui / oui 6 — le signe
« appel compatible » est rare hors de Cortex (C1 ne type qu'un appel sur deux sur CommitPackFT).

### 3.3 Cas 37 — les membres d'un `Path`

**Avant**, G2 ne reconnaissait un `Path` que par une règle locale : une variable de la fonction dont toutes les affectations produisent un
`Path` (`Path(x)`, `p / "a"`, `p.parent`) ou un paramètre annoté `Path`. **Après**, tout objet que C1 type `Path` : une variable affectée par
un appel dont le retour est annoté `-> Path` (dans le dépôt ou typeshed), `self.x` posé par un `Path` (C1) ou par un paramètre annoté
(complété ici : C1 ne type pas `self.x = racine` quand `racine` est un paramètre), une variable annotée.

**Cas concret** (Cortex, `poc/jeux/wikidata_aligner.py` l. 866, une variable annotée `Path`, inconnue de la règle de G2) : options du tuteur
`/` (0,060), `exists` (0,035), `name`, `parent`, `is_file` ; attendu `/`, rang 1.

**Mesure.** Exemples trouvés : Cortex 373 → 518 (+145 : 132 par retour annoté, 6 variables annotées, 5 `self.x`, 2 paramètres) ; test 6 →
13 ; dev 4 → 4. Sur les 145 neufs de Cortex, le tuteur de G2 fait 48,3 / 69,0 / 91,7 (témoin alphabétique 48,3 / 48,3 / 66,9). La variante
qui restreint les membres au type de C1 (un `PurePath` n'a ni `exists` ni `mkdir`) fait PIRE (72,4 à 20) : C1 type `PurePath` des objets qui
sont des `Path` (`Path.cwd() / x`, `p.with_suffix(…)` : la méthode est écrite `-> Self` dans `PurePath` et C1 rend la classe où elle est
écrite) — défaut de C1 noté au §6.

**Lecture.** C1 ne change pas le classement des membres (le compte du train fait le travail) ; il élargit les endroits où le tuteur s'applique
(+39 % d'exemples sur Cortex). Hors de Cortex, les `Path` restent rares (13 au test).

## 4. Le cas 10 avec les mots du message de commit (mesure 110)

**De quoi on parle.** Un nom **neuf** d'un commit : une fonction (`def f`, 10 b) ou une variable à sa première liaison `x = appel(…)` (10 a)
écrite dans le fichier d'après et absente du fichier d'avant. G2 les mesurait sur des fichiers sans demande ; ici, le contexte porte le
message du commit. **Le tuteur avec le message** ajoute aux candidats de G2 (préfixes des fonctions sœurs × mots du corps) les noms fabriqués
du message : les identifiants écrits tels quels (`load_config`, `getConfig`, entre accents graves), et préfixe du fichier + un, deux ou trois
mots consécutifs du message (mots vides retirés, accents retirés : `modèle` → `modele`), dans le style du fichier (serpent ou chameau). Six
poids (identifiant, un mot, deux, trois, bonus si le mot est aussi dans le corps, poids de G2) réglés par descente coordonnée sur 3 000 commits
de TRAIN de CommitPackFT (874 noms neufs) ; réglés : identifiant 3,0, un mot 1,5, deux 0,75, trois 0,75, corps 0,2, G2 4,0.

**Les jeux.** CommitPackFT dev et test : le partage par dépôt du témoin (`partage-commitpackft-20261101.json` : 665 + 1 755 fichiers, dépôts
jamais vus au train) ; Cortex : les 100 commits tenus à part (`partage-commits-20261101.json`, fichiers modifiés, `git show`). Les comptes de
G2 (fichiers de train du partage de P3) n'incluent aucun de ces fichiers.

**Cas concret** (CommitPackFT dev, l. 29642, `app/views.py`, message « Add route for admin panel », sœurs `blog`, `archive`, `detail` ;
nom neuf `admin`) : avec le message `add` (1,50), `route` (1,41), **`admin`** (1,32), `panel`, `add_route` ; G2 seul : `file`, `send` —
`admin` n'est dans aucune de ses options. Second cas (l. 37670, « Replace pre-commit test patch decorators with setUp/tearDown ») : `setUp`
et `tearDown` (écrits tels quels dans le message) passent aux rangs 2 et 4.

**Mesure.** 10 b, CommitPackFT test (382 noms) : 1,8 / 5,8 / 11,0 → 2,9 / **12,8** / **19,4** ; le bon nom est présent dans la liste 12,0 → 26,2 %.
Dev (149) : 1,3 / 6,0 / 12,8 → 2,0 / 7,4 / 18,1. Cortex (484 noms sur 100 commits) : 0,4–0,9 % à 1, ≤ 8 % à 20, avant comme après : les
noms de Cortex sont longs et précis (`noms_neufs_d_un_commit`, `cas_concrets_combinaison`), leurs mots sont rarement dans le message, qui
décrit le but (« Métiers dans l'ingestion (PLAN §8.14) : métier sans gentilé… »). 10 a : aucun gain (16,2 → 16,2 à 1 au test) — une variable
locale prend le nom de ce qu'elle reçoit (`response = requests.get(…)`), que les comptes de G2 donnent déjà, pas un mot de la demande.

**Lecture.** Le message double la couverture à 5 et à 20 des fonctions neuves de CommitPackFT, mais à 1 on reste sous 3 % : un nom de
fonction est une décision de sens que la demande ne dicte qu'une fois sur quatre (présence 26 %).

## 5. Non fait, et pourquoi

1. **Réentraîner le réseau avec le tuteur en entrée** (le tuteur comme trait du calque, ou la perte pondérée par l'a priori) : hors consigne
   (pas d'entraînement). La table 2 × 2 du §2.2 dit qu'il y a au plus 6,4 points à prendre, et le réseau a déjà les signes du tuteur.
2. **λ par sorte de feuille** : la grille ne règle qu'un λ commun (avec une variante « sans attribut ») ; les sortes « constante » et
   « mot-clé » sont inchangées à tout λ, « attribut » monte (3,2 → 8,3 % à λ = 1) mais sur 494 feuilles où le réseau est presque toujours faux.
3. **Cas 37 hors de Cortex** : 13 exemples au test, 4 au dev — trop peu pour une mesure.
4. **Cas 10 sur les commits de Cortex** : mesuré (§4), mais sans gain : la donnée qui manque est la démarche (un plan, une docstring écrite
   avant le nom), pas le message.

## 6. À takalaya, à C1

1. **À C1 : `-> Self` hérité.** `Path.with_suffix`, `Path.cwd`, `p / x` sont écrits dans `PurePath` avec `-> Self` ; C1 rend `PurePath` (la
   classe où la méthode est écrite) quand l'objet n'est pas une variable déjà typée `Path`. Conséquence : 132 objets de Cortex typés
   `PurePath` au lieu de `Path`. Il faut porter le type du récepteur à travers `Self` (C1 le fait pour les méthodes, pas pour un appel de
   classe `Path.cwd()` ni pour l'opérateur `/`).
2. **À C1 : `self.x = paramètre annoté`** n'est pas typé (le membre est lu hors de la méthode, sans sa portée) : complété ici en Python
   (`evenements_c1`), à porter dans `Index._lire_le_corps_de_la_fonction`.
3. **À takalaya** : un office « type rendu » sur les nœuds de code (le pilote verrait le signe « nom compatible » du cas 21 dans le calque,
   comme une arête nom → type) ; c'est le seul signe de ce chantier qui apporte un gain net (+7 à +11 points à 1).

## 7. Journal et commits

- 23 h 00 — lecture (consignes, rapports G2, F4, P3-b, C1), liens `poc/data` et `takalaya` posés dans le worktree.
- 23 h 07 — a priori du cas 6 recompté (40 000 trous de train, 72 596 feuilles, 218 s).
- 23 h 17 — balayage du dev (18 politiques, 519 s) ; 23 h 22 — test (6 politiques, 242 s).
- 23 h 23 — cas 10 (commits de CommitPackFT et de Cortex) ; 23 h 25 — passe C1 (253 s), mesures 21 / 37.
- 23 h 30 → 01 h 10 — boucles fermées complètes (F4 dev 837 s, P3-b dev, F4 test, P3-b test ; un ouvrier chacune) ; cas concrets.
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m tuteurs.g2b_code_feuilles_suite a-priori` ; `… balayer --cote dev` ;
  `… balayer --cote test --politiques "réseau seul" "λ=0.25 α=0.02" …` ; `… boucle --modele f4|p3b --cote dev|test --politique "λ=0.25 α=0.02"` ;
  `… passe-c1` puis `… mesurer-c1` ; `… cas10` ; `… cas-concrets` ; `… mesure-106`.
- Commits : `89b3d40` (code et tests), puis celui de ce rapport.
