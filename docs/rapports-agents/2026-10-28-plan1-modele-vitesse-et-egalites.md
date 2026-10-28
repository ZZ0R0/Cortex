# Plan 1 — modèle d'interaction : vitesse (décodage, entraînement) et égalités en monde B (28 octobre 2026)

Agent : sous-agent « modèle » (décodage + égalités). État : **en cours** — l'entraînement du monde B tourne ; les mesures du monde B
(§3.4) sont à venir. Ce fichier est tenu à jour au fil du travail.

## 1. Chiffres bruts

**Le décodage** (le modèle d'interaction v3, 33,4 M de paramètres, qui écrit ses requêtes et sa phrase jeton par jeton) sur le dev entier
de 2Wiki (12 576 questions), même processus, carte libre :

| | ancienne boucle | nouvelle boucle |
|---|---|---|
| durée | 228,8 s | **39,2 s (÷ 5,8)** |
| pic de mémoire de la carte (`nvidia-smi`) | 6,0 Go | 4,9 Go |
| sorties identiques à `interaction.v3.jsonl` | 12 576 | **12 574** (les 2 autres : §2.3) |

**L'entraînement** (recette v3 : trajectoires + dialogues, `jetons-v2`, 24 000 jetons par lot, 8 époques) :

| variante (200 pas, carte libre sauf mention) | jetons/s | carte |
|---|---|---|
| ancien code (masque explicite, logits de tous les jetons) | 172 700 | 10,3 Go |
| + `is_causal` (noyau « flash ») | 180 900 | 10,3 Go |
| + D7 (couche de sortie sur les seuls jetons comptés) | 198 900 | 7,4 Go |
| + chargeur en fil (mémoire épinglée) | 225 300 | 7,4 Go |
| + `torch.compile` du corps | **263 400 (× 1,52)** | 7,4 Go |
| + positions rotatives en table (A/B alterné, carte partagée avec un autre agent) | +7 % et +14 % sur deux paires | 7,4 Go |

Entraînement complet de contrôle (même recette, code nouveau, compilé) : **8 époques en 1 435 s au lieu de 1 984 s**, 167 s par époque au
lieu de 246 (les époques 1, 7 et 8 ralenties par mes générations de trajectoires sur le processeur), **perte de validation 0,00151 (v3 :
0,00152)** ; par époque : 0,0246 / 0,0172 / 0,0117 / 0,0101 / 0,0057 / 0,0038 / 0,0021 / 0,0015 (v3 : 0,0260 / 0,0168 / 0,0112 / 0,0104 /
0,0056 / 0,0038 / 0,0019 / 0,0015). **La cible du coordinateur (× 2 en jetons/s) n'est pas atteinte : × 1,52 carte libre** (§2.5 :
pourquoi).

**Les égalités, monde B** — une *égalité* : `follow #id relation` rend plusieurs valeurs au même compte le plus haut (le *compte* est le
nombre de lectures de l'ingestion qui ont écrit la valeur). Exemple réel : `follow #42510 director` (le film The Last Horror Movie) →
`#42499 Julian Richards (1) ; #42514 Fangoria (1)`. En monde A (le modèle v3), la politique refuse. En monde B (décision de
l'utilisateur), elle départage par la nature des valeurs seulement. Sur la politique écrite (celle que le modèle imite), dev de 2Wiki :

| | monde A | monde B (règle stricte) |
|---|---|---|
| justes | 8 510 | 8 635 (+125) |
| fausses | 815 | 881 (+66) |
| refus « manque » / « égalité » | 2 175 / 1 008 | 2 195 / 797 |
| égalités départagées | 0 | 192 sur 1 008 : 125 justes, 66 fausses, 21 manque au bond suivant, 5 nouvelle égalité |

Sur le train (2wiki-tout, 167 078 questions, aucune du dev) : 10 667 égalités en monde A ; 2 640 départagées en monde B, 1 746 justes,
527 fausses (précision 76,8 %, contre 91,0 % pour les réponses ordinaires de la politique : 125 427 justes, 12 436 fausses).

## 2. Le décodage

### 2.1 De quoi on parle

*Le décodage* est la boucle d'inférence : le réseau génère jusqu'à `</q>`, la requête est exécutée sur la base, ` <r> … </r> ` est ajouté,
le réseau reprend, il s'arrête sur `</say>`. *Le cache des clés et valeurs* garde, pour chaque jeton déjà lu, ce que l'attention en a
calculé. L'audit (`docs/recherche/audit-optimisation.md` n° 6) avait relevé : une copie carte → processeur par conversation et par pas
(`int(suivant[b])`), un cache recopié en entier à chaque pas (`torch.cat`), des lots fixes de 256 qui attendent leur conversation la plus
longue, tout le texte repassé dans le réseau après chaque `<r>`.

### 2.2 Ce qui a été fait (commit 78c0f78)

`poc/intellect/interaction_modele.py`, `Interacteur.repondre` ; l'ancienne boucle gardée sous `repondre_par_segments` (témoin) :
1. **des places** : 256 conversations sur la carte ; une conversation finie cède sa place à la suivante ;
2. **un cache alloué une fois** (256 places × 649 colonnes × 8 couches, 1,4 Go) ;
3. **le préremplissage incrémental** : après un `<r>`, le texte est re-tokenisé en entier comme avant, mais seuls les jetons après le
   plus long préfixe commun avec le cache de la place repassent dans le réseau (d'ordinaire ` <r> … </r> `) ;
4. **les arrêts lus par paquets de 8 pas** : une seule copie carte → processeur par paquet ;
5. **des graphes CUDA** : les 8 pas d'un paquet enregistrés une fois et rejoués (≈ 1 600 lancements de noyaux → 1), un graphe par palier
   de longueur de cache lue (96, 160 … 544, 649) ;
6. les cosinus et sinus des positions rotatives en table, le masque des jetons interdits en `index_fill_` (pas de copie depuis le
   processeur, obligatoire dans un graphe).

Étapes mesurées (3 000 questions) : cache + places + paquets sans graphe 14,0 s (dont 3,1 s de préremplissage, 8,5 s de lancement des
pas : le pas coûtait ≈ 6 ms quelle que soit la taille, donc limité par le processeur) ; avec graphes par palier 11,6 s (rejeux 4,9 s,
préremplissage 2,2 s, exécuteur 1,2 s, Python 3,2 s). 512 places au lieu de 256 : 11,3 s pour 2 fois la mémoire → 256 gardé.

### 2.3 La preuve d'identité

12 574 / 12 576 conversations identiques caractère pour caractère (requêtes, résultats, phrase). Les 2 autres :
« Who is Ibrahim Shah Of Selangor's paternal grandfather? » et « What nationality is Dalfi D'Alvernha's father? » — des générations
dégénérées (« 7th�حه 7th�حه … » jusqu'à la borne de 200 jetons) où deux jetons ont le même logit à l'arrondi bf16 près. **L'ancienne
boucle elle-même change ces deux sorties** quand on change seulement la composition de ses lots : lot de 2 questions → les deux changent ;
fenêtre de 256 questions décalée de 100 → la première change. Ce ne sont pas des sorties stables du modèle. Test ajouté :
`test_la_nouvelle_boucle_rend_les_memes_conversations` (processeur, float32, réseau au hasard, plus de questions que de places : identique).
Revérifié après les changements du réseau (commit c97d198) : 0 différence sur 1 024 questions.

### 2.4 Ce qui n'a pas été fait dans le décodage, et pourquoi

Le noyau d'attention reste celui de l'ancienne boucle (`scaled_dot_product_attention` à mémoire efficace avec masque) : il calcule des
tuiles de 64 requêtes pour 1 seule et prend 84 % du pas (543 µs par couche à 256 places et 649 colonnes, profileur). Un autre noyau
(attention écrite à la main, « flash » à longueurs variables) donnerait d'autres arrondis bf16, donc d'autres sorties aux quasi-égalités :
contraire à la consigne « aucune sortie changée ». `torch.compile(mode="reduce-overhead")` (D5) : remplacé par les graphes CUDA écrits à la
main, qui gardent les mêmes noyaux (la compilation fusionne les opérations et change les arrondis).

### 2.5 L'entraînement (commit c97d198)

`poc/intellect/interaction_entrainer.py` et le réseau :
- **D7** : les logits (16 000 par jeton) ne sont calculés que pour les jetons que la perte compte (44,4 % des jetons) ; même entropie
  croisée moyenne ; les positions comptées sont calculées sur le processeur avec le lot ;
- **D8** : `is_causal=True` sans masque (noyau « flash ») ; `--compiler` : `torch.compile(reseau.corps, dynamic=True)` ;
- **D5** (pour l'entraînement) : cosinus / sinus des positions rotatives lus dans une table calculée une fois (mêmes valeurs) ; ils
  prenaient 4,7 % du temps de la carte ;
- **le chargeur** : un fil prépare 3 lots d'avance en mémoire épinglée ;
- **D9** : `--patience N` (arrêt quand la perte de validation n'a pas baissé depuis N époques) ; non employé : le modèle progresse encore
  à la 8e époque (meilleure époque = 8 dans les deux entraînements) ;
- **l'emballage des séquences** : non fait — le remplissage ne fait que **1,9 %** des jetons calculés (43,84 M calculés pour 42,99 M réels
  sur une époque), car les lots sont déjà rangés par longueur.
Essais écartés : compiler aussi la couche de sortie et la perte → 25 000 jetons/s (recompilation à chaque pas, le nombre de jetons comptés
change) ; `max-autotune` : pas de configuration Triton valide pour la carte (mémoire partagée insuffisante).
**Pourquoi pas × 2** : au profileur, le pas compilé est limité par la carte (« Command Buffer Full » : le processeur attend la carte) ; les
produits de matrices bf16 (noyaux cutlass) en font l'essentiel ; 263 400 jetons/s ≈ 5 × 10¹³ opérations/s, environ 60 % de la crête
estimée. Le reste à gagner demanderait de changer la recette (lots plus gros, autre précision) : pas fait.

### 2.6 Carte partagée

Le brief disait que j'étais seul sur la carte ; ce n'était pas le cas : un autre agent y a fait tourner `passe_a.py` (lecteur V2, ≈ 4 Go)
puis `pilote/entrainer.py` (≈ 4,5 Go) pendant mes mesures. Les chiffres « carte libre » ci-dessus ont été pris quand `nvidia-smi` ne
montrait que moi ; les A/B de la table des positions rotatives ont été faits carte partagée, en alternance. Un reste de ma session coupée
(un shell orphelin qui lançait `bench_train.py`) a été trouvé et s'est arrêté seul.

## 3. Les égalités : monde B

### 3.1 La nature d'une valeur : d'où elle se lit

La base n'a pas de type propre pour les entités : `est→` (famille « nature ») pointe seulement vers « notion ». Les signaux trouvés,
lus par `Executeur.nature` (`poc/intellect/requetes.py`), dans cet ordre (le premier qui répond gagne) :
1. une date → rien (le texte le dit déjà ; deux dates à égalité ne se départagent pas) ;
2. la table des pays de `compose.pays_canonique` (« china », « pakistan », « american- » une fois le tiret de la base retiré) → country ;
3. la tête du nom (le dernier mot, ou le mot avant « of / in / for ») : « eastern jin dynasty » → country, « university of bergen » →
   organization, « river indus » → place, « mervyn tuchet 2nd earl of castlehaven » → person ;
4. les liens `identite` (« X is a Y » lu par l'ingestion), la nature la plus comptée : « bob seger →identite→ musician, singer » → person ;
   « bengal →identite→ region » → place ;
5. un rôle de profil de personne (naissance, mort, lieu de naissance ou de mort, parenté, mariage) → person, seulement si le nœud a au
   plus 2 dates de naissance et 2 dates de mort distinctes.
Les natures : person, country, place, organization, award, work. La nature attendue vient de la relation suivie (déterministe) :
director, father, mother, spouse, child, sibling, composer, producer, editor, creator → person ; performer, founded by → person ou
organization ; country of citizenship, country of origin, country → country ; place of birth / death / burial → place ou country ;
educated at, employer → organization ; award received → award ; cause of death, les dates : pas de départage.

**Ce que le marcheur utilisait** : aucune nature explicite ; il départageait par ses plongements appris (PMI de takalaya).

### 3.2 La forme pour le modèle

La nature est **affichée dans le résultat de `follow`**, après le compte : `#42499 Julian Richards (1) person ; #42514 Fangoria (1)`.
Pourquoi cette forme plutôt qu'une requête `nature #id` : l'information est là où le modèle prend la décision (il recopie l'id de la valeur
retenue dans la requête suivante ou dans la phrase) ; pas de requête de plus ni de décision « quand demander » à apprendre ; coût : 1 à 3
jetons par valeur (« Ġcountry », « Ġp erson », « Ġor gan ization »), +2,3 % de jetons au total. L'exécuteur ne l'affiche que si on le lui
demande (`Executeur(natures=True)`) ; le modèle sauvé note `natures: True`, les mesures le lisent ; le v3 garde l'ancienne forme.

### 3.3 La règle et ses deux variantes

Dans la politique écrite (`interaction_trajectoires.valeur_retenue`) : à égalité en tête, **stricte** = seules restent les valeurs dont la
nature lue est une nature attendue ; une seule reste → prise ; sinon refus (et refus si les 5 valeurs montrées sont toutes à égalité :
d'autres, cachées, peuvent l'être aussi). **Souple** (mesurée à côté) = seules sont retirées les valeurs d'une autre nature lue ; une valeur
sans nature reste. Les deux exemples de l'utilisateur : Julian Richards (person) / Fangoria (rien de lisible : son seul `identite` est
« version ») → strict : Julian Richards ; souple : refus. China / Eastern Jin Dynasty (deux country) → refus dans les deux.

Mesuré sur le dev (avant le réglage du §3.3 bis) : strict 192 départagées, 116 justes, 61 fausses ; souple 58 départagées, 20 justes, 33
fausses → **strict retenu**. Le mode « refus » reproduit exactement l'oracle du monde A (8 510 / 2 175 / 815 / 1 008 / 68).

**§3.3 bis — le réglage, fait sur le train seulement** (40 départages faux lus) : la lecture par les rôles de personne était bruitée —
l'ingestion écrit la naissance d'une personne sur le lieu de la phrase (« montevideo » porte 6 dates de naissance, « rock » 5, « documentary
film » une naissance et un lieu de naissance) ; « grammy award best new artist » était lu personne par sa tête « artist » ; « Mannerist »,
« Palestinian », « Officer of the » personnes par le suffixe de métier. Corrigé : rôles en dernier et avec la condition des 2 dates ; tête
coupée aussi avant « for » ; la règle des suffixes de métier seulement pour les liens `identite`, pas pour le nom propre ; nom normalisé
avant la table des pays. Train : précision des départages 76,0 % → 76,8 %.

Ce qui reste faux après réglage (40 lus sur le train), par cause :
- **la bonne valeur n'a pas de nature lisible** et l'autre en a une : « Nora Brockstedt (2) person ; Anita Thallaug (2) » ; « Floyd (2)
  person ; Bruce Springsteen (2) » ; des valeurs mal coupées par l'ingestion (« of bob dylan », « bruce springsteen and the ») n'ont jamais
  de nature — c'est la faiblesse propre de la règle stricte ;
- **une nature fausse dans la base** : « Kushboo (1) work ; Sun TV (1) person » (une actrice lue œuvre, une chaîne lue personne), « King
  John (5) work » ;
- **la valeur retenue est plausible mais la réponse du jeu passe par un autre fait faux** (« same country » où l'autre côté est faux).

### 3.4 Le modèle du monde B — à venir

Jeux régénérés (sans écraser ceux du monde A) : `poc/data/jeux/interaction/train.mondeB.jsonl.gz` (167 078 : juste 127 173, faux 12 963,
manque 18 766, égalité 8 176), `train.dialogues.mondeB.jsonl.gz`, `dev.oracle.mondeB.jsonl.gz`, `dev.dialogues.mondeB.jsonl.gz` ; jetons
`jetons-mondeB` (237 317 suites, 43,98 M jetons, même tokeniseur que v3). Entraînement de zéro lancé (recette v3, code accéléré) :
`poc/data/modeles/interaction.mondeB.pt`, journal `interaction.mondeB.log`. v3 gardé : `interaction.v3.pt` (= `interaction.pt` actuel).

## 4. Ce qui reste

- les mesures du monde B (§3.4) : dev entier, test du marcheur (2 474), dev.sachable, refus justifiés / injustifiés, précision,
  éditabilité 100, dialogues ; les 1 008 égalités : répondues, justes, 100 lues à la main (tsv) ;
- PLAN-AGENT §9 : sous-sections §9.9 (vitesse) et §9.10 (monde B) à écrire.

## 5. Commits

- 78c0f78 — la boucle de décodage (places, cache alloué, préremplissage incrémental, arrêts par paquets, graphes CUDA), test d'égalité ;
- c97d198 — l'entraînement accéléré (D7, D8, D5 table, compilation, chargeur en fil, `--patience`), `natures` dans le modèle sauvé ;
- 23f3a9d — monde B : la nature des valeurs, la règle de la politique, les mesures `--oracle` et `egalites`, les tests.
