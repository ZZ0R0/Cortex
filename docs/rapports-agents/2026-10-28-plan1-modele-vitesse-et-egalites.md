# Plan 1 — modèle d'interaction : vitesse (décodage, entraînement) et égalités en monde B (28 octobre 2026)

Agent : sous-agent « modèle » (décodage + égalités). État : **fait** (sauf ce qui est listé au §5). Ce fichier a été tenu à jour au fil du
travail ; le PLAN-AGENT en porte le résumé (§9.9 vitesse, §9.10 monde B).

## 1. Chiffres bruts

**Le décodage** (le modèle d'interaction, 33,4 M de paramètres, qui écrit ses requêtes et sa phrase jeton par jeton) sur le dev entier de
2Wiki (12 576 questions), modèle v3, même processus, carte libre :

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
| le tout, un banc pris carte libre (§2.7) | **280 800 (× 1,63)** | 7,4 Go |

Entraînement complet de contrôle (même recette, code nouveau, compilé) : **8 époques en 1 435 s au lieu de 1 984 s**, 167 s par époque au
lieu de 246, **perte de validation 0,00151 (v3 : 0,00152)** ; par époque : 0,0246 / 0,0172 / 0,0117 / 0,0101 / 0,0057 / 0,0038 / 0,0021 /
0,0015 (v3 : 0,0260 / 0,0168 / 0,0112 / 0,0104 / 0,0056 / 0,0038 / 0,0019 / 0,0015). **Cible du coordinateur (× 2 en jetons/s) non
atteinte : × 1,52 à × 1,63 carte libre** (§2.5, §2.7).

**Les égalités, monde B.** Une *égalité* : `follow #id relation` rend plusieurs valeurs au même compte le plus haut (le *compte* = le nombre
de lectures de l'ingestion qui ont écrit la valeur). Exemple réel : `follow #42510 director` (le film The Last Horror Movie) → `#42499 Julian
Richards (1) ; #42514 Fangoria (1)`. Monde A (v3) : refus. Monde B (décision de l'utilisateur) : départage par la nature des valeurs
seulement, refus sinon. Le modèle du monde B (`interaction.pt` désormais ; v3 gardé en `interaction.v3.pt`) contre v3, mêmes questions :

| | v3 (monde A) | **monde B** |
|---|---|---|
| dev entier (12 576) : exact | 8 330 (66,2 %) | **8 414 (66,9 %)**, +84 |
| test propre du marcheur (2 474) : exact | 1 637 (66,2 %) | **1 652 (66,8 %)**, +15 (marcheur 1 799, 72,7 %) |
| dev.sachable (8 947) : exact | 7 975 (89,1 %) | 7 972 (89,1 %), −3 |
| précision quand il répond (dev entier) | 89,6 % | 88,9 % |
| refus justifiés / injustifiés, chacun selon son monde | 3 152 / 129 | 2 938 / 176 |
| refus justifiés / injustifiés, oracle du monde A pour les deux | 3 152 / 129 | 2 982 / 132 |
| exact sur chemin, chacun selon son monde | 8 274 / 8 510 (97,2 %) | 8 352 / 8 635 (96,7 %) |
| mot hors des faits lus | 0,44 % | 0,60 % |
| requêtes par question / mal formées | 4,29 / 48 | 4,30 / 44 |
| éditabilité (100 faits changés dans une copie de la base) | 98 suivent | **98 suivent**, 0 reste, 2 autres |
| dialogues, second tour exact | 2 426 / 4 672 (51,9 %) | 2 472 / 4 740 (52,2 %) ; sur chemin 96,5 % (A 97,1 %) ; 100 % sans `resolve` |
| politique écrite imitée (plafond) : exact dev entier | 8 398 (66,8 %) | 8 521 (67,8 %) |
| durée de l'évaluation du dev (nouvelle boucle) | 39,2 s, carte libre | 71 s, carte partagée avec un autre entraînement |

**Les 1 008 égalités du monde A** (questions du dev dont la trajectoire de référence A finit sur une égalité) :
- la politique du monde B en départage 216 : 125 justes, 66 fausses, 20 finissent sur un fait absent au bond suivant, 5 sur une nouvelle
  égalité ; les 792 autres restent des refus (les valeurs à égalité ont la même nature, ou aucune n'a de nature lisible) ;
- **le modèle du monde B en répond 182 : 117 justes, 65 fausses ; il en refuse 826.** Sur les 216 que la politique départage, le modèle en
  répond juste 102, faux 46, et en refuse 68 ;
- **100 lues à la main** (`poc/mesures/interaction.egalites-mondeB.jugements.tsv`, tirage graine 3) : 12 justes fondées, 78 refus
  justifiés, 5 refus injustifiés (dont 3 qui évitent une réponse fausse de la politique), 2 fausses parce que la bonne valeur n'a pas de
  nature lisible, 1 fausse par un autre fait (le bond suivant), 1 fausse par le modèle, 1 phrase mal écrite (§3.5).

## 2. Le décodage et l'entraînement

### 2.1 De quoi on parle

*Le décodage* est la boucle d'inférence : le réseau génère jusqu'à `</q>`, la requête est exécutée sur la base, ` <r> … </r> ` est ajouté,
le réseau reprend, il s'arrête sur `</say>`. *Le cache des clés et valeurs* garde, pour chaque jeton déjà lu, ce que l'attention en a
calculé. L'audit (`docs/recherche/audit-optimisation.md` n° 6) avait relevé : une copie carte → processeur par conversation et par pas
(`int(suivant[b])`), un cache recopié en entier à chaque pas (`torch.cat`), des lots fixes de 256 qui attendent leur conversation la plus
longue, tout le texte repassé dans le réseau après chaque `<r>`.

### 2.2 Ce qui a été fait (commits 78c0f78, puis la classe `Moteur`)

`poc/intellect/interaction_modele.py`, `Interacteur.repondre` ; l'ancienne boucle gardée sous `repondre_par_segments` (témoin) :
1. **des places** : 256 conversations sur la carte ; une conversation finie cède sa place à la suivante ;
2. **un cache alloué une fois** (256 places × 649 colonnes × 8 couches, 1,4 Go) ;
3. **le préremplissage incrémental** : après un `<r>`, le texte est re-tokenisé en entier comme avant (`encode_batch` sur toutes les
   places qui reprennent), mais seuls les jetons après le plus long préfixe commun avec le cache de la place repassent dans le réseau
   (d'ordinaire ` <r> … </r> `) : c'est « le cache gardé entre segments » ;
4. **les arrêts lus par paquets de 8 pas** : une seule copie carte → processeur par paquet ;
5. **des graphes CUDA** (D5) : les 8 pas d'un paquet enregistrés une fois et rejoués (≈ 1 600 lancements de noyaux → 1), un graphe par
   palier de longueur de cache lue (96, 160 … 544, 649) ; positions rotatives en table, masque des jetons interdits par `index_fill_` ;
6. **la classe `Moteur`** (second audit §1.11) : un groupe de places avec son cache et ses graphes ; `repondre(…, groupes=2)` en fait
   tourner deux en alternance (la carte décode l'un pendant que le processeur exécute les requêtes de l'autre). **Mesuré, sans gain** :
   4 096 questions, carte partagée : 1 groupe de 256 places 21,6 s, 2 groupes de 256 21,8 s, 1 groupe de 512 22,2 s ; 2 048 questions :
   2 groupes de 128 places 19,0 s contre 14,6 s (un paquet de 128 places coûte presque autant à la carte qu'un paquet de 256). Raison :
   l'exécuteur ne prend plus que 2,5 s sur 21,6 (12 %) depuis le cache des lemmes sur disque de l'agent d'optimisation (le second audit
   comptait 43 s sur 280). Défaut : 1 groupe.

Étapes mesurées (3 000 questions) : cache + places + paquets sans graphe 14,0 s (3,1 s de préremplissage, 8,5 s de lancement des pas : un
pas coûtait ≈ 6 ms quelle que soit la taille, limité par le processeur) ; avec graphes par palier 11,6 s (rejeux 4,9 s, préremplissage
2,2 s, exécuteur 1,2 s, Python 3,2 s). 512 places au lieu de 256 : 11,3 s pour 2 fois la mémoire → 256 gardé.

### 2.3 La preuve d'identité

12 574 / 12 576 conversations identiques caractère pour caractère (requêtes, résultats, phrase). Les 2 autres : « Who is Ibrahim Shah Of
Selangor's paternal grandfather? » et « What nationality is Dalfi D'Alvernha's father? » — des générations dégénérées (« 7th�حه 7th�حه … »
jusqu'à la borne de 200 jetons) où deux jetons ont le même logit à l'arrondi bf16 près. **L'ancienne boucle elle-même change ces deux
sorties** quand on change seulement la composition de ses lots : lot de 2 questions → les deux changent ; fenêtre de 256 décalée de 100
questions → la première change. Test : `test_la_nouvelle_boucle_rend_les_memes_conversations` (processeur, float32, réseau au hasard, plus
de questions que de places, 1 ou 2 groupes : identique). Revérifié après chaque changement : 0 différence sur 1 024, 1 sur 2 048, 2 sur
4 096 (les deux mêmes).

### 2.4 Ce qui n'a pas été fait dans le décodage, et pourquoi

Le noyau d'attention reste celui de l'ancienne boucle (`scaled_dot_product_attention` à mémoire efficace avec masque) : il calcule des
tuiles de 64 requêtes pour 1 seule et prend 84 % du pas (543 µs par couche à 256 places et 649 colonnes, profileur). Un autre noyau donnerait
d'autres arrondis bf16, donc d'autres sorties aux quasi-égalités : contraire à la consigne « aucune sortie changée ».
`torch.compile(mode="reduce-overhead")` : remplacé par les graphes CUDA écrits à la main, qui gardent les mêmes noyaux (la compilation
fusionne les opérations et change les arrondis).

### 2.5 L'entraînement (commit c97d198)

- **D7** : les logits (16 000 par jeton) ne sont calculés que pour les jetons que la perte compte (44,4 % des jetons) ; même entropie
  croisée moyenne ; les positions comptées sont calculées sur le processeur avec le lot ;
- **D8** : `is_causal=True` sans masque (noyau « flash ») ; `--compiler` : `torch.compile(reseau.corps, dynamic=True)` ;
- **D5** (entraînement) : cosinus / sinus des positions rotatives lus dans une table calculée une fois (mêmes valeurs) ; ils prenaient
  4,7 % du temps de la carte ;
- **le chargeur** : un fil prépare 3 lots d'avance en mémoire épinglée ;
- **D9** : `--patience N` ; non employé : la meilleure époque est la 8e dans les trois entraînements ;
- **l'emballage des séquences** : non fait — le remplissage ne fait que **1,9 %** des jetons calculés (43,84 M calculés pour 42,99 M réels
  sur une époque), les lots étant déjà rangés par longueur.
Écartés : compiler aussi la couche de sortie et la perte → 25 000 jetons/s (recompilation à chaque pas) ; `max-autotune` : pas de
configuration Triton valide pour la carte. **Pourquoi pas × 2** : au profileur, le pas compilé est limité par la carte (« Command Buffer
Full » : le processeur attend la carte) ; les produits de matrices bf16 en font l'essentiel ; 263 400 jetons/s ≈ 5 × 10¹³ opérations/s,
environ 60 % de la crête estimée. Le reste demanderait de changer la recette (lots plus gros, autre précision) : pas fait.

### 2.6 Second audit : fils et nœud NUMA (§1.8, §1.3)

`OMP_NUM_THREADS=1` et `OPENBLAS_NUM_THREADS=1` (posés avant le premier import de numpy dans `interaction_entrainer.py`,
`interaction_mesurer.py`, `interaction_trajectoires.py`) et `fixer_pres_de_la_carte()` (les fils 20–39 et 60–79 du nœud 1, celui de la
carte, au début des programmes d'entraînement et de mesure). A/B alterné, 4 096 questions du dev, v3, carte et cœurs partagés avec un autre
entraînement : temps au mur 26,1 et 30,0 s avant, 30,2 et 31,0 s après (pas de gain au-delà du bruit) ; **temps de processeur 65,5 et
67,5 s avant, 42,7 et 43,7 s après (−35 %)** : le processeur rendu aux autres agents. Entraînement : voir §2.7. Aucun résultat ne change
(mêmes sorties).

### 2.7 A/B de l'entraînement (fils et NUMA)

Banc de 150 pas compilés, recette v3, deux paires alternées, carte partagée avec l'entraînement d'un autre agent : avant 166 400 puis
280 800 jetons/s, après 184 900 puis 244 700 jetons/s ; temps de processeur 93,1 puis 83,7 s avant, 99,2 puis 69,3 s après. La charge de
l'autre agent sur la carte domine : **aucun effet mesurable des fils et du nœud au-delà du bruit**. La mesure à 280 800 jetons/s, prise
quand la carte était libre, donne le débit du pipeline actuel avec la table des positions rotatives : **× 1,63 sur l'ancien code
(172 700)**, toujours sous la cible × 2.

### 2.8 Carte partagée

Le brief disait que j'étais seul sur la carte ; ce n'était pas le cas : un autre agent y a fait tourner `passe_a.py` (lecteur V2, ≈ 4 Go)
puis `pilote/entrainer.py` (4,5 à 4,9 Go) pendant mes mesures. Les chiffres « carte libre » ont été pris quand `nvidia-smi` ne montrait que
moi ; les autres sont des A/B alternés. Mes entraînements prennent 7,4 Go : avec l'autre agent, il restait 3 à 4 Go libres (moins des 6 Go
demandés). Un reste de ma session coupée (un shell orphelin qui lançait `bench_train.py`) a été trouvé et s'est arrêté seul.

## 3. Les égalités : monde B

### 3.1 La nature d'une valeur : d'où elle se lit

La base n'a pas de type propre pour les entités : `est→` (famille « nature ») pointe seulement vers « notion ». Le marcheur, lui, ne lisait
aucune nature : il départageait par ses plongements appris (PMI de takalaya). Les signaux trouvés, lus par `Executeur.nature`
(`poc/intellect/requetes.py`), dans cet ordre (le premier qui répond gagne) :
1. une date → rien (le texte le dit déjà ; deux dates à égalité ne se départagent pas) ;
2. la table des pays de `compose.pays_canonique` (« china », « pakistan », « american- » une fois le tiret de la base retiré) → country ;
3. la tête du nom (le dernier mot, ou le mot avant « of / in / for ») : « eastern jin dynasty » → country, « university of bergen » →
   organization, « river indus » → place, « mervyn tuchet 2nd earl of castlehaven » → person ;
4. les liens `identite` (« X is a Y » lu par l'ingestion), la nature la plus comptée : « bob seger →identite→ musician, singer » → person ;
5. un rôle de profil de personne (naissance, mort, lieu de naissance ou de mort, parenté, mariage) → person, seulement si le nœud a au plus
   2 dates de naissance et 2 dates de mort distinctes.
Natures : person, country, place, organization, award, work. La nature attendue vient de la relation suivie (déterministe) : director,
father, mother, spouse, child, sibling, composer, producer, editor, creator → person ; performer, founded by → person ou organization ;
country of citizenship / of origin, country → country ; place of birth / death / burial → place ou country ; educated at, employer →
organization ; award received → award ; cause of death et les dates : pas de départage.

### 3.2 La forme pour le modèle

La nature est **affichée dans le résultat de `follow`**, après le compte : `#42499 Julian Richards (1) person ; #42514 Fangoria (1)`.
Pourquoi plutôt qu'une requête `nature #id` : l'information est là où le modèle décide (il recopie l'id de la valeur retenue dans la
requête suivante ou la phrase) ; pas de requête de plus ni de « quand demander » à apprendre ; coût : 1 à 3 jetons par valeur (« Ġcountry »,
« Ġp erson », « Ġor gan ization »), +2,3 % de jetons. L'exécuteur ne l'affiche que sur demande (`Executeur(natures=True)`) ; le modèle sauvé
note `natures: True`, les mesures le lisent ; v3 garde l'ancienne forme.

### 3.3 La règle, ses deux variantes, le réglage

Dans la politique écrite (`interaction_trajectoires.valeur_retenue`), à égalité en tête : **stricte** = seules restent les valeurs dont la
nature lue est attendue ; une seule reste → prise ; sinon refus (et refus si les 5 valeurs montrées sont toutes à égalité). **Souple** =
seules sont retirées les valeurs d'une autre nature lue ; une valeur sans nature reste. Les deux exemples de l'utilisateur : Julian Richards
(person) / Fangoria (rien de lisible : son seul `identite` est « version ») → strict : Julian Richards ; souple : refus. China / Eastern
Jin Dynasty (deux country) → refus dans les deux. Dev, avant réglage : strict 192 départagées, 116 justes, 61 fausses ; souple 58, 20
justes, 33 fausses → **strict retenu**. Le mode « refus » reproduit exactement l'oracle du monde A (8 510 / 2 175 / 815 / 1 008 / 68).

**Réglage, fait sur le train seulement** (40 départages faux lus) : la lecture par les rôles de personne était bruitée — l'ingestion écrit
la naissance d'une personne sur le lieu de la phrase (« montevideo » porte 6 dates de naissance, « rock » 5, « documentary film » une
naissance et un lieu de naissance) ; « grammy award best new artist » était lu personne par sa tête « artist » ; « Mannerist »,
« Palestinian », « Officer of the » par le suffixe de métier. Corrigé : rôles en dernier avec la condition des 2 dates ; tête coupée aussi
avant « for » ; suffixes de métier seulement pour les liens `identite` ; nom normalisé avant la table des pays. Train (2wiki-tout) :
précision des départages 76,0 % → 76,8 % (1 746 justes, 527 fausses sur 2 640), contre 91,0 % pour les réponses ordinaires de la
politique (125 427 justes, 12 436 fausses).

### 3.4 Trajectoires réelles (modèle du monde B, dev)

Départagées :
```
<user> What is the place of birth of the director of film The Last Horror Movie? </user> <q> resolve The Last Horror Movie </q>
<r> #42510 The Last Horror Movie </r> <q> follow #42510 director </q> <r> #42499 Julian Richards (1) person ; #42514 Fangoria (1) </r>
<q> follow #42499 place of birth </q> <r> #42502 Newport, South Wales, Monmouthshire (3) </r>
<say> The director of The Last Horror Movie is Julian Richards, who was born in Newport, South Wales, Monmouthshire. </say>   (attendu : Newport)

<user> Who is the child of the performer of song La Voix (Song)? </user> <q> resolve La Voix (Song) </q> <r> #494713 La voix </r>
<q> follow #494713 performer </q> <r> #494697 Malena Ernman (1) person ; #494717 Philipp Kirkorov (1) ; #494719 Anna Netrebko (1) </r>
<q> follow #494697 child </q> <r> #494700 Greta Thunberg (1) person </r>
<say> The performer of La voix is Malena Ernman, whose child is Greta Thunberg. </say>   (attendu : Greta Thunberg)

<user> What nationality is Shebah Ronay's husband? </user> <q> resolve Shebah Ronay </q> <r> #879174 Shebah Ronay </r>
<q> follow #879174 spouse </q> <r> #879108 Jonathan Yeo (3) person </r> <q> follow #879108 country of citizenship </q>
<r> #367 United Kingdom (1) country ; #1824 President (1) person </r>
<say> Shebah Ronay's spouse is Jonathan Yeo, who is a citizen of the United Kingdom. </say>   (attendu : British)
```
Refusée (l'exemple de l'utilisateur) :
```
<user> Which country Sima Maoying's father is from? </user> <q> resolve Sima Maoying </q> <r> #710828 Sima Maoying </r>
<q> follow #710828 father </q> <r> #710717 Emperor Gong of Jin (3) person </r> <q> follow #710717 country of citizenship </q>
<r> #614 China (1) country ; #258787 Eastern Jin Dynasty (1) country </r>
<say> Sima Maoying's father is Emperor Gong of Jin, but I don't know which country Emperor Gong of Jin is a citizen of. </say>
```
Natures fausses visibles sans conséquence : « Palm Springs, California (2) person » (un lieu lu personne par les rôles), « President (1)
person ».

### 3.5 Les 100 égalités lues

Jugements (`poc/mesures/interaction.egalites-mondeB.jugements.tsv`, colonnes jugement et note) : 12 justes fondées (dont 1 que le juge
automatique compte fausse : il coupe au « : » de « Iris: The Movie ») ; 78 refus justifiés ; 5 refus injustifiés — Brearley School et
Primetime Emmy Award (le départage de la politique était juste ; « Emmys » attendu, le juge des trajectoires disait faux) ; Robert Saudek
Associates, First Bulgarian Empire, Valborg Fleming (le départage de la politique aurait été faux : « CBS » et « South » lus personnes,
« Ivar Fleming », le bon, sans nature) ; 2 fausses parce que la bonne valeur n'a pas de nature lisible (« Eastern Han » sans « dynasty » →
China ; « Harman-Ising Productions » sans nature → « Team », valeur mal lue de nature organisation) ; 1 fausse par un autre fait (Robin Gibb
bien départagé, son père lu « Barry-Maurice-Robin ») ; 1 fausse par le modèle (deux organisations à égalité, il répond « University ») ;
1 phrase mal écrite (comparaison à égalité 2016 / 17 June 2016 sans conclusion ni « I don't know », comptée exacte par le juge à tort).

**Les natures fausses dans la base qui donnent une réponse fausse au lieu d'un refus** : sur les 100 lues, 1 (« Team » : une valeur mal
coupée par l'ingestion dont la tête dit organisation) ; 2 autres auraient fait répondre faux la politique et le modèle a refusé (« CBS »,
« South » lus personnes). Sur 40 départages faux du train lus : 2 nettes (« Sun TV » lu personne, « Kushboo » lue œuvre ; « King John » lu
œuvre). La cause la plus fréquente des départages faux n'est pas la nature fausse mais **la bonne valeur sans nature lisible** (une valeur
mal coupée par l'ingestion, « of bob dylan », « bruce springsteen and the », « Australia( AO », ou un nom sans tête parlante, « Eastern
Han », « Roskilde ») : la règle stricte prend alors l'autre valeur.

### 3.6 Jeux et modèles

Jeux (sans écraser ceux du monde A) : `poc/data/jeux/interaction/train.mondeB.jsonl.gz` (167 078 : juste 127 173, faux 12 963, manque
18 766, égalité 8 176), `train.dialogues.mondeB.jsonl.gz`, `dev.oracle.mondeB.jsonl.gz` (juste 8 635, manque 2 195, faux 881, égalité 797),
`dev.dialogues.mondeB.jsonl.gz` (4 740) ; jetons `jetons-mondeB` (237 317 suites, 43,98 M jetons, même tokeniseur que v3). Modèle :
`poc/data/modeles/interaction.mondeB.pt` = `interaction.pt` (8 époques, 1 487 s, carte partagée, perte de validation 0,00194 sur ses
propres données) ; v3 = `interaction.v3.pt`. Mesures : `poc/data/mesures/interaction.mondeB.*`, `interaction.oracle-mondeB.jsonl`.

## 4. Ce que disent ces chiffres

- Le monde B gagne 84 réponses exactes sur le dev entier (+0,7 point) et 15 sur le test propre du marcheur, et perd 0,7 point de
  précision : la politique départage 216 égalités sur 1 008 avec 58 % de justes (125 / 216) — le reste des égalités oppose deux valeurs de
  même nature (deux personnes, deux pays) et reste refusé, comme le veut la règle.
- L'écart au marcheur sur son test reste de 5,9 points (66,8 contre 72,7 %) : il ne venait qu'en partie des égalités.
- Le modèle imite moins bien le départage que le reste : il refuse 68 des 216 égalités que la politique départage (le comportement nouveau
  est rare dans le train : 2 640 trajectoires sur 167 078).

## 5. Ce qui reste

- la bonne valeur sans nature lisible (cause n° 1 des départages faux) : une tête parlante ou un `identite` manque ; les valeurs mal
  coupées par l'ingestion (« of bob dylan ») sont un défaut de l'ingestion ;
- les relations de date : une valeur qui n'est pas une date (« Year ») pourrait être écartée — non fait (hors de la règle « nature ») ;
- l'entraînement : × 2 non atteint sans changer la recette ;
- le noyau d'attention du décodage (84 % du pas) : un noyau plus rapide changerait les sorties aux quasi-égalités ;

## 6. Commits

- 78c0f78 — la boucle de décodage (places, cache alloué, préremplissage incrémental, arrêts par paquets, graphes CUDA), test d'égalité ;
- c97d198 — l'entraînement accéléré (D7, D8, D5 table, compilation, chargeur en fil, `--patience`), `natures` dans le modèle sauvé ;
- 23f3a9d — monde B : la nature des valeurs, la règle de la politique, les mesures `--oracle` et `egalites`, les tests ;
- 6d60038 — PLAN-AGENT §9.9 ;
- 1f5853c — la classe `Moteur` et l'alternance de deux groupes, `OMP_NUM_THREADS=1`, `fixer_pres_de_la_carte`, les 100 égalités lues,
  ce rapport, PLAN-AGENT §9.10.
