# P3-c de PLAN-INTELLIGENCE — les trois leviers désignés par P3-b : la valeur, le choix de la forme, le volume (3 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, lancé le 3 novembre 2026 à 00 h 20. Périmètre : `poc/pilote/code_trous_message.py` (neuf, levier 3), `poc/pilote/code_trous_traits.py`
(neuf, levier 2), un crochet de 3 lignes dans `poc/pilote/code_trous_formes.py` (`jouer_trou_formes(…, apres_formes=None)` : sans crochet, le
comportement de P3-b est inchangé) ; tests `poc/tests/test_pilote_code_trous_message.py`, `test_pilote_code_trous_traits.py`. Rien dans `takalaya/`,
`poc/pilote/code_commits*.py`, `poc/tuteurs/`, `poc/reflexion/`. Données `poc/data/jeux/pilote/trous-p3c/` ; modèles `poc/data/modeles/pilote-trous-p3c-*.pt` ;
mesures `poc/data/mesures/pilote.trous-p3c-*`.

## 0. De quoi on parle

**Un trou** (P3) : une fonction du corpus dont on a retiré un sous-arbre de 1 à 12 nœuds ; le pilote doit le recréer. **Le pilote de P3-b**
(`code_trous_formes.py`) le fait en trois pas : (1) le **squelette** (l'arbre sans ses textes), en POINTANT une **forme** déjà écrite (un
sous-arbre de même squelette : 12 du fichier, 16 de la table « site → formes fréquentes » du train) ou en le construisant décision par décision ;
(2) les **feuilles** (les textes : noms, littéraux), pointées parmi les noms visibles ; (3) les feuilles restantes copiées d'un sous-arbre de même
forme. Le meilleur modèle de P3-b, le `g2m` scindé entraîné sur 300 000 trous (1,96 M de paramètres), fait **27,9 % d'arbres identiques au dev,
23,5 % au test**.

**Les trois leviers que P3-b a désignés**, dans l'ordre où ce chantier les traite :

3. **La valeur sur les vrais commits.** Le bon endroit d'un commit donné, le pilote de trous produit 127 des 6 941 valeurs neuves de Cortex et 52
   des 2 651 de CommitPackFT. Une **valeur neuve** est un texte écrit par le commit sur un nœud créé ou renommé. Cas réel (CommitPackFT,
   `wafer/sponsors/views.py`, message « Use order in all sponsors view query ») : `order_by('packages', 'id')` devient
   `order_by('packages', 'order', 'id')` ; le pilote pose la bonne forme (un `littéral {str}`) mais n'écrit rien : `'order'` n'est ni un nom
   visible ni dans un candidat de copie. Le mot `order` est dans le message, que le pilote de trous ne lit pas.
2. **Le choix de la forme.** Quand la forme juste est proposée, le pilote la pointe une fois sur deux ; 306 de ses 333 erreurs lues pointent une
   autre forme du même fichier au même site.
1. **Le volume.** De 100 000 à 300 000 trous, l'arbre identique du `g2m` scindé monte de 26,0 à 27,9 % au dev ; la taille du réseau n'aide pas
   (`g8m` 300 000 : 27,7 %).

## 1. Levier 3 — les mots du message de commit

### 1.1 Ce qui est construit, sur le cas « Use order in all sponsors view query »

`code_trous_message.py` fabrique des **candidats du message** : des textes tirés du message du commit, chacun avec un score, rangés par
**sorte de feuille** — la sorte est lue sur le squelette posé : la feuille `texte` d'un `littéral {str}` attend une « chaîne », celle d'un
`littéral {int}` un « nombre », la feuille `nom` d'un `nom` ou d'un `attribut` un « nom ». Pour le message « Use order in all sponsors view query »
et un fichier à guillemets simples : chaînes `'order'` (1,5), `'sponsors'`, `'view'`, `'query'` ; noms `order`, `sponsors`, `order_sponsors`…
Les mots vides et les verbes de commit (`use`, `add`, `fix`, `rename`, `all`…) sortent. Un **renommage** écrit dans le message est reconnu
par trois motifs : « Rename column -> col », « Change 'check' to 'passes' », « Test the volume rather than series » / « Use shutil instead of
os.rename » ; le nouveau nom passe en tête des candidats, l'ancien en sort.

Le réseau de P3-b n'est pas réentraîné (le `g2m` scindé 300 000). Les candidats sont donnés au pilote de quatre façons :

- **M2, la feuille vide remplie** : après les trois pas, une feuille que le pilote a laissée vide (⟨ailleurs⟩ au pas 2, ⟨texte⟩ au pas 3 —
  « il faudrait écrire des lettres ») reçoit le premier candidat du message de sa sorte qui n'est pas déjà écrit dans le trou. Sur le cas : le
  pilote pose la forme `littéral {str}`, laisse la feuille vide ; M2 y écrit `'order'` → **la valeur neuve est produite à sa place**. Une feuille
  vide est fausse de toute façon : M2 ne peut pas faire perdre un arbre identique.
- **M4, le renommage appliqué** : une feuille écrite par le pilote dont la valeur est l'ancien nom d'un renommage du message prend le nouveau.
  Cas réel (CommitPackFT, « Rename column -> col for consistency with row ») : le pilote pointe le nom visible `column` ; M4 écrit `col`.
- **M1, la feuille pointée favorisée** : au pas 2, le décodeur ajoute λ × (score du message) à la log-probabilité d'un nom visible qui est un
  candidat du message. Réglé sur CommitPackFT dev seul (λ = 0,5 / 1 / 2 / 4) : 17 valeurs produites à tout λ (17 sans M1) ; sur Cortex il en fait
  perdre 5. **Retenu : non** (`--variante base`, le défaut).
- **M3, les chaînes du message posées comme littéraux du fichier** (pseudo-nœuds de genre 4 au plus près du trou, que le réseau peut pointer) :
  le réseau ne les pointe jamais — résultat identique au pilote seul, au chiffre près. **Retenu : non.**

Deux corrections du rang des candidats dans M2, trouvées en lisant les échecs : un nom déjà écrit dans le fichier d'avant compte ×0,6 (s'il était
visible, le pilote l'aurait pointé ; « Store a timeout value on the TaskWrapper » : feuille `self.⟨?⟩`, `timeout` passe devant `TaskWrapper`) ;
sous un `attribut`, un nom à majuscule ×0,3.

### 1.2 La mesure

Le protocole de `code_trous_commits` (P3-b §4) : les fichiers de Python des commits, le bon endroit donné (le sous-arbre qui porte la valeur neuve
devient un trou dans le fichier d'avant) ; une valeur est **produite à sa place** quand le squelette du trou est juste et que la feuille de cette
valeur a le bon texte. Mêmes trous que P3-b (CommitPackFT ≤ 40 opérations : 1 509 trous, 2 651 valeurs ; Cortex : 3 331 trous, 6 941 valeurs).

| | valeurs produites (pilote de P3-b) | avec M2 + M4 | trous entièrement produits : avant → après |
|---|---|---|---|
| CommitPackFT dev | 17 / 784 | **21** | 7 → 11 |
| CommitPackFT test | 35 / 1 867 | **63** | 17 → 44 |
| CommitPackFT dev + test | 52 / 2 651 | **84** | 24 → **55** |
| Cortex dev | 55 / 2 922 | **58** | 26 → 29 |
| Cortex test | 72 / 4 019 | **75** | 32 → 35 |
| Cortex dev + test | 127 / 6 941 | **133** | 58 → **64** |

(Version finale du module, avec les versions et les chaînes composées de §1.4 ; arbre identique : CommitPackFT 24 → 54, Cortex 58 → 63.)
Par sorte de valeur (CommitPackFT dev + test, produites avant → après) : attribut 2 → 12, chaîne 0 → 9, définition 4 → 10, référence 37 → 44 ;
Cortex : chaîne 2 → 7, attribut 2 → 3. Le **plafond du message** — une valeur neuve écrite telle quelle parmi les candidats du message, quelle que
soit sa place — est de 433 valeurs sur 2 651 (CommitPackFT) et 432 sur 6 941 (Cortex).

**Réserve sur la mesure** : les motifs de renommage et les deux corrections de rang des noms ont été trouvés en lisant 25 échecs de CommitPackFT
dev et test mêlés ; le test de CommitPackFT n'est donc pas tenu à part pour ces règles (il l'est pour le réseau). Une troisième règle, pour les
chaînes — un mot déjà écrit entre guillemets ailleurs dans le fichier compte ×2 (`"alias"`, une clé du code), le premier mot du message ×0,5
(`"Extracteur"`, le composant) —, a été trouvée en lisant les échecs de Cortex (§1.3) ; avant elle, Cortex faisait 130 valeurs et 61 trous, sans
avoir été lu : c'est le chiffre tenu à part. CommitPackFT ne bouge pas avec cette règle (83 / 54).

### 1.3 Pourquoi pas plus

Sur les 433 valeurs de CommitPackFT présentes dans le message : **339 sont dans un trou dont le squelette est faux** (la valeur ne peut pas être
« à sa place ») ; sur les 94 restantes, 41 sont produites, 36 sont à une feuille que le réseau a REMPLIE d'un autre nom visible (« Change to use
logging and set log level to INFO » : le pilote pointe `log`, le corrigé est `logging`, M1 ne retourne pas ce choix), 17 à une feuille vide où
M2 a écrit un autre mot du message. Sur Cortex, le message est en français et décrit le but (« Extracteur, quatrième campagne : une graphie par
fait, les autres en alias… ») : 315 des 432 valeurs du message sont dans un squelette faux, et quand la feuille est vide M2 écrivait le premier
mot (`"Extracteur"`) au lieu de `"alias"` (45 chaînes) — d'où la règle des chaînes de §1.2.

**Ce que coûte M2** : sur CommitPackFT, M2 écrit 1 142 feuilles (367 au dev, 775 au test) dont la plupart sont fausses. Elles étaient vides, donc
déjà fausses pour le juge ; mais dans un vrai fichier, un texte faux compile et passe inaperçu là où une feuille vide se voit. Un pilote qui
écrit dans un dépôt doit marquer ces feuilles « devinées par le message » (c'est la voie `message` des sorties).

### 1.4 Les chaînes composées d'un morceau du fichier et d'un mot du message (demande du coordinateur, 3 novembre)

**Ce que c'est.** Une partie des valeurs neuves est COMPOSÉE : un morceau des chaînes voisines et un jeton du message. Cas réel (commit `78497a5`,
`setup.py`, « Add fuel-download to installed scripts ») : `scripts=['bin/fuel-convert', 'bin/fuel-info']` reçoit `'bin/fuel-download'` = le
préfixe `bin/` des sœurs + le jeton `fuel-download` du message. `CandidatsDuMessage.composes(sœurs)` : les **sœurs** sont les chaînes écrites à
moins de 300 octets du trou dans le fichier d'avant ; on garde les préfixes (finis par un séparateur `/._-:`) et les suffixes (commencés par un
séparateur) partagés par au moins deux sœurs, les trois plus longs ; chaque jeton du message (avec ses séparateurs : `fuel-download`, `0.2.1`,
`--parts-max`) est collé entre eux, le recouvrement écrit une fois (`bin/fuel-` + `fuel-download` → `bin/fuel-download`). Sur le cas :
premier candidat composé `'bin/fuel-download'`. Les versions du message (« Increment version to 0.2.1 » → `'0.2.1'`) passent en tête des chaînes.

**Combien de valeurs neuves elles couvrent.** CommitPackFT : 312 trous ont des chaînes composées ; **5 valeurs neuves** non produites par le
pilote seul sont parmi elles (sur 2 651 ; ex. « Fix cli argument name for repository path » → `'--repository'`, « Change get min, max value method »
→ `'price_max'`). Cortex : 682 trous, **6 valeurs** (`"--processus-ingestion"`, `"--parts-max"`, `"--parts-debut"`… : des options de ligne de
commande nommées dans le message). **Aucune n'est produite** : dans ces 11 cas le squelette est faux ou M2 choisit un autre candidat. Placées
devant les mots seuls (score 3,5 puis 1,58), elles faisaient perdre une valeur par source (83 → 82, 134 → 133) sans en gagner ; elles sont
rangées après les candidats simples (les chiffres du tableau §1.2 sont ceux de cette version).

## 2. Levier 2 — des traits sur les candidats de forme

### 2.1 Les traits, sur un cas

**La décision « forme »** du pas 1 : le pilote choisit parmi les ≤ 28 formes proposées, ou ⟨construire⟩. Cas réel du dev (P3-b §3.3,
networkx, `Graph.add_edges_from`) : `datadict = ⟨TROU⟩(v, self.edge_attr_dict_factory())`, retiré `self._adj[u].get` ; la forme juste est le
candidat n° 2 du fichier, le pilote prend une forme plus petite du même site. Le réseau voit chaque forme comme un petit sous-arbre relié à la
marque du trou par une arête `forme:fichier` ou `forme:corpus` dont le rang est sa place dans sa provenance. `code_trous_traits.py` calcule pour
chaque candidat des **traits** que le réseau ne voit pas (valeurs en seaux de puissances de 2 : 0 absent, 1 pour 1, 2 pour 2–3, 3 pour 4–7…) :

- `table` : combien de trous du train ont cette forme à ce site (la table des sites : au site `appel | argument`, `nom{lecture}` des dizaines
  de milliers de fois) ;
- `fichier` : combien de nœuds du fichier ont cette forme au même site (le réseau ne voit que le plus proche) ;
- `même_rang` : la source occupe-t-elle le même rang que le trou (`argument#2` pour un trou `argument#2`) — la racine posée porte le rôle du trou ;
- `succession`, `succession2` (C0) : pour un trou qui est une instruction (un tiers des trous : 734 sur 2 500 au dev), combien de fois, au
  corpus d'entraînement, une instruction de cette forme courte suit l'instruction d'avant (ordre 1) ou les deux d'avant (ordre 2) à cette place.
  Exemple (test du module) : dans `def f(y): x = g(y); if x: …`, le contexte d'ordre 1 du `if` est `affectation{cible:nom,valeur:appel}|fonction.corps` ;
- `type`, `nom_compatible` (C1) : le type attendu à la place (annotation de retour pour `return ⟨?⟩`, annotation du paramètre d'une fonction
  résolue pour un argument) contre le type produit par la source de la forme ; pour une forme `nom`, existe-t-il un nom lié avant le trou de
  type compatible (le signe de G2b).

### 2.2 Le diagnostic, avant tout entraînement

**Ce qu'on mesure.** Avant de réentraîner, une question moins chère : les traits départagent-ils les formes mieux que le réseau seul ? Pour
2 500 trous du dev et 5 000 trous du train **que le réseau n'a jamais vus** (rangs 300 000 à 305 000 du tirage de P3-b), on lit le score du
réseau (`g2m` scindé 300 000) pour chaque candidat de la décision « forme », et les traits. Un classement linéaire (une softmax sur les
candidats d'un trou, ⟨construire⟩ compris) est appris sur les 5 000 trous de train neufs, mesuré au dev. Trois classements : le réseau seul ; le
réseau **recalé** (son score mis à l'échelle, un biais sur ⟨construire⟩ et sur « forme du fichier ») ; le réseau recalé + les traits.

| classement | dev : décision « forme » juste (2 500 trous) | dev : forme juste pointée quand elle est proposée (1 992 trous) |
|---|---|---|
| réseau seul | 58,08 % | 54,62 % |
| réseau recalé | 58,16 | 54,82 |
| réseau recalé + traits sans C1 (`table`, `fichier`, `même_rang`, `succession`, `succession2`) | 57,84 | 54,82 |
| réseau recalé + tous les traits | 57,84 | 54,82 |

**Lecture : les traits n'apportent rien au choix de la forme** (±0,3 point). Le réseau, entraîné sur 300 000 trous, a déjà appris ce que disent
la fréquence au site, le compte dans le fichier, le rang et la succession : la même leçon que G2b pour les feuilles. Un premier classement, appris
sur les seuls trous dont la forme juste est proposée, donnait +8 points — un artefact : sans les trous où ⟨construire⟩ est juste, il apprenait à
ne jamais construire.

**C1** couvre trop peu : sur 2 500 trous du dev, 132 (5,3 %) ont un type attendu connu (le corpus de P3 est peu annoté) ; parmi les formes justes
de ces trous, 50 sont « compatibles » et 18 « incompatibles » (C1 se trompe une fois sur quatre) ; et l'analyse de C1 coûte 9 Go par ouvrier et
150 ms par trou (12 h pour 300 000 trous à deux ouvriers). Le premier calcul avait un défaut (le paramètre d'une fonction appelée jamais lu :
`Symbole.noeuds`, pas `noeud`) : 18 trous couverts, corrigé, 132.

### 2.3 Le réentraînement avec les traits (sans C1)

**Comment.** Les traits des 300 000 trous de P3-b, du dev et du test sont calculés à part (`code_trous_traits calculer` : 1 722 s à deux
ouvriers pour le train, 18 s pour le dev) puis posés dans les démonstrations scindées de P3-b sans les refaire (`completer` : dans chaque pas 1,
une arête `trait:<nom>` de la marque vers la racine de chaque forme, rang = la valeur ; 600 000 pas 1 complétés, 0 écart entre le nombre de formes
et le nombre de traits). Le vocabulaire de P3-b reçoit 14 symboles d'arête à la fin (les ids de P3-b ne bougent pas). Même réseau (`g2m`, 1,97 M de
paramètres), mêmes 3 époques que le `g2m` 300 000 scindé de P3-b (4 128 s) ; en boucle fermée, les mêmes traits sont posés par un crochet
(`jouer_trou_formes(…, apres_formes=…)`).

| | `g2m` 300 000 scindé (P3-b) dev / test | `g2m` 300 000 scindé + traits dev / test |
|---|---|---|
| imitation : pas justes au dev (meilleure époque) | 55,6 % | 56,0 % |
| squelette juste | 49,1 / 46,7 | **50,0 / 48,0** |
| **arbre identique** | **27,9 / 23,5** | 27,5 / 22,9 |
| règle « premier candidat » : arbre identique | 29,2 / 23,9 | 29,0 / 23,7 |
| oracle (squelette du corrigé) : arbre identique | 38,8 / 34,6 | 38,8 / 33,6 |
| **forme juste pointée quand elle est proposée** (3 560 / 3 944 trous) | 56,3 / 53,8 | **57,2 / 54,5** |
| squelette juste, trous de 4–6 nœuds | 30,4 / 30,9 | 33,4 / 31,3 |
| squelette juste, trous de 7–12 nœuds | 8,3 / 11,0 | 11,2 / 12,9 |

**Lecture.** Les traits font gagner un peu de squelette (+0,9 / +1,3 point), surtout sur les trous de 4 à 12 nœuds, et un peu de choix de la forme
(+0,9 / +0,7) ; l'arbre identique baisse de 0,4 / 0,6 point (les squelettes gagnés sont ceux des gros trous, dont les feuilles sont rarement toutes
justes ; et les petits trous perdent 0,8 point de squelette). Tout est dans l'écart d'un réentraînement à l'autre. **Le levier 2 ne gagne pas :
le million de trous (levier 1) est fait sans traits.** Cela confirme le diagnostic de §2.2 : quand la forme juste est proposée et que le pilote en
pointe une autre, ce qui manque n'est ni la fréquence, ni le compte, ni la succession, ni (là où il est connu) le type.

## 3. Levier 1 — le volume : un million de trous

### 3.1 Les démonstrations

**Le tirage.** Les trous d'entraînement de P3 sont rangés par **rang** : le rang d'un trou est sa place parmi les trous tirés dans la même fonction
(P3 en tire jusqu'à 7 par fonction ; les 3 premiers forment le jeu principal). Les 300 000 trous de P3-b sont les premiers du jeu principal (rang
≤ 3) mélangé à la graine 20261101. Ce jeu n'a que **435 246** trous côté train (le rapport de P3 disait 444 700 : c'est avec le dev et le test). Le
million est donc : les 435 246 trous de rang ≤ 3 (dont les 300 000 de P3-b), puis **564 754** trous de rang 4 à 7 (mélangés à la même graine).
Un trou de rang 4 à 7 vient d'une fonction qui a déjà ses trois premiers trous dans le jeu : c'est un autre sous-arbre de la même fonction.

**Le coût.** `code_trous_traits demonstrations` (le format compact de P3-b) : 700 000 trous en 9 tranches (`train-d` à `train-l`), 2 à 3 ouvriers
(7 à 8 Go chacun : la machine était à 20 Go libres), 3 h 30 en tout (≈ 2 000 s par tranche de 100 000 à 3 ouvriers) ; puis la variante scindée
(`scinder`), 15 min. Disque : 3,5 Go (compactes) + 3,9 Go (scindées) dans `poc/data/jeux/pilote/trous-p3c/`. Exclus : 0,02 % des trous (une
décision sans candidat juste, comme P3-b).

### 3.2 La courbe

Même réseau (`g2m` scindé, 1,97 M de paramètres), même juge (`code_trous_formes`, boucle fermée, dev 4 466 trous, test 4 988). Les époques :
3 pour 300 000 (P3-b), 2 pour 535 000 et pour 1 000 000 (le budget : 6 967 s et 10 319 s de carte, partagée avec d'autres entraînements).

| trous d'entraînement | époques (pas vus) | imitation : pas justes au dev | squelette juste dev / test | **arbre identique dev / test** | règle « premier candidat » | oracle (squelette du corrigé) | forme juste pointée quand proposée |
|---|---|---|---|---|---|---|---|
| F4 (100 000, squelette deviné) | 8 | — | 43,4 / 40,5 | 24,2 / 20,4 | 25,1 / 20,5 | 36,2 / 30,2 | — |
| 300 000 (P3-b) | 3 (3,1 M) | 55,6 % | 49,1 / 46,7 | 27,9 / 23,5 | 29,2 / 23,9 | 38,8 / 34,6 | 56,3 / 53,8 |
| 535 246 (rang ≤ 3 + 100 000 de rang 4) | 2 (3,6 M) | 56,9 % | 51,3 / 48,7 | 29,2 / 24,7 | 30,8 / 24,9 | 39,5 / 35,0 | 58,8 / 56,5 |
| **1 000 000** | 2 (6,8 M) | **59,8 %** | **53,5 / 50,8** | **32,3 / 27,3** | 33,5 / 27,0 | 43,6 / 38,5 | **61,7 / 58,8** |

**La cible (≥ 30 % au dev) est atteinte : 32,3 %** (+4,4 points sur P3-b, +8,1 sur F4) ; au test 27,3 % (+3,8 ; +6,9 sur F4). Par tranche de taille
(dev ; 300 000 → 1 000 000) : squelette juste 1–3 nœuds 68,5 → 72,4, 4–6 nœuds 30,4 → 36,3, 7–12 nœuds 8,3 → 11,2 ; arbre identique 1–3 44,6 →
49,7, 4–6 6,9 → 11,9, 7–12 1,1 → 2,5. **Feuilles justes par origine** à l'oracle (dev ; 300 000 → 1 000 000) : portée 68,0 → 71,9 %, copie 29,3 →
35,5, import 24,2 → 33,9, littéral égal 15,8 → 20,0, nom nouveau 55,9 → 55,9, irréductible 2,3 → 1,9 (8 090, 1 998, 504, 165, 59, 258 feuilles).
**Écart train / dev** (décisions justes à la dernière époque) : 87,4 % contre 87,8 % au 1 000 000 — aucune mémorisation ; la courbe n'est pas saturée
(dev « pas justes » : 55,6 → 56,9 → 59,8, et la 2ᵉ époque du million montait encore de 3,2 points). Coût en boucle fermée : 109 ms par trou en
médiane (processeur, un fil ; P3-b 155 ms, mesurée sous une charge différente).

La règle « premier candidat » au pas 3 (prendre la feuille du premier candidat de copie au lieu du choix appris) reste devant au dev (33,5 contre
32,3) et passe derrière au test (27,0 contre 27,3) : avec le volume, le choix appris de la copie rattrape la règle.

### 3.3 Le million sur les vrais commits (le bon endroit donné)

Le protocole de §1.2, avec le `g2m` 1 000 000 au lieu du `g2m` 300 000 :

| | pilote seul : valeurs produites | pilote + M2 + M4 | trous entièrement produits (seul → + M2 / M4) | arbre identique (seul → + M2 / M4) |
|---|---|---|---|---|
| Cortex, `g2m` 300 000 (P3-b) | 127 / 6 941 | 133 | 58 → 64 | 58 → 63 |
| **Cortex, `g2m` 1 000 000** | **167** | **172** | **79 → 84** | 76 → 81 |
| CommitPackFT, `g2m` 300 000 | 52 / 2 651 | 84 | 24 → 55 | 24 → 54 |
| **CommitPackFT, `g2m` 1 000 000** | **55** | **86** | **27 → 56** | 26 → 54 |

Sur Cortex, le volume fait plus que le message (+40 valeurs, surtout des références : 100 → 131 ; nombres 7 → 11, attributs 2 → 7) ; sur
CommitPackFT, c'est l'inverse (le message +31, le volume +3).

## 4. Les trois leviers, avant / après

| | avant (P3-b, `g2m` 300 000 scindé) | après |
|---|---|---|
| arbre identique dev / test | 27,9 / 23,5 % | **32,3 / 27,3 %** (levier 1 : 1 000 000 de trous) ; levier 2 seul : 27,5 / 22,9 |
| squelette juste dev / test | 49,1 / 46,7 | **53,5 / 50,8** (levier 1) ; levier 2 : 50,0 / 48,0 |
| forme juste pointée quand elle est proposée, dev / test | 56,3 / 53,8 | **61,7 / 58,8** (levier 1) ; levier 2 : 57,2 / 54,5 |
| valeurs neuves produites, Cortex | 127 / 6 941 | **172** (1 000 000 + message) ; message seul : 133 |
| valeurs neuves produites, CommitPackFT ≤ 40 ops | 52 / 2 651 | **86** (1 000 000 + message) ; message seul : 84 |
| trous de commit entièrement produits, Cortex / CommitPackFT | 58 / 24 | **84 / 56** |

**Ce que ça dit.** (1) Le volume est le levier qui paie : ×3,3 trous → +4,4 points d'arbre identique au dev, +4,1 de squelette, +5,4 de forme
juste pointée, et la courbe monte encore. (2) Le choix de la forme n'est pas aidé par des traits calculés à la main (fréquence, compte, rang,
succession C0, type C1) : le réseau les a déjà appris, comme G2b l'avait trouvé pour les feuilles ; c'est le volume qui l'améliore (56,3 → 61,7 %).
(3) Le message du commit apporte des valeurs que rien d'autre ne donne (chaînes, attributs, nouveaux noms d'un renommage) : CommitPackFT 52 → 84
valeurs ; mais 78 % des valeurs que le message écrit sont dans un trou au squelette faux, et sur Cortex le message décrit le but, pas la valeur.

## 5. Non fait, et pourquoi

1. **Le million à 3 époques** (comme P3-b à 300 000) : 2 époques faute de carte (≈ 5 000 s par époque, carte partagée). La 2ᵉ époque montait encore.
2. **Le `g8m` sur le million** : P3-b a montré que la taille n'aide pas à 300 000 ; à 1 000 000 la question se repose (non testée).
3. **C1 dans les démonstrations** : 5 % des trous couverts, 9 Go par ouvrier, 12 h pour 300 000 trous (§2.2).
4. **Le message dans le réseau** (des nœuds « mot du message » appris) : il faudrait des démonstrations avec message, que les trous de P3 n'ont pas ;
   M3 montre que le réseau de P3-b ne pointe pas un nœud qu'il n'a jamais vu à l'entraînement.

## Journal

- 00 h 20 — lecture ; liens `poc/data`, `takalaya`, `.venv` posés dans l'arbre de travail (sans le `.venv`, 14 tests de `-k pilote` échouaient :
  ils lancent `<racine>/.venv/bin/python`).
- 00 h 25 – 00 h 50 — levier 3 : `code_trous_message.py`, variantes M1 / M2 / M3 / M4 ; réglage de λ sur CommitPackFT dev.
- 00 h 35 – 01 h 15 — levier 2 : `code_trous_traits.py`, diagnostic (2 500 + 5 000 trous, avec et sans C1), classement linéaire.
- 00 h 50 – 05 h 20 — levier 1 : 700 000 démonstrations (9 tranches), scission.
- 01 h 20 – 02 h 00 — traits des 300 000 trous (1 722 s) et complément des démonstrations ; 02 h 00 – 03 h 00 — `g2m` 300 000 + traits (4 128 s) ;
  03 h 00 – 03 h 40 — mesures (dev 881 s à un ouvrier).
- 03 h 05 — message du coordinateur : chaînes composées (§1.4).
- 03 h 40 – 05 h 30 — `g2m` 535 000 (6 967 s) ; 05 h 35 – 08 h 25 — `g2m` 1 000 000 (10 319 s) ; mesures.
- Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m pilote.code_trous_message --source commitpackft|cortex --split dev,test
  --ouvriers 4 [--modele …]` ; `… -m pilote.code_trous_traits diagnostic|classement|calculer|completer|demonstrations|mesurer …` ;
  entraînement : `-m pilote.code_trous_reseau --taille g2m --train "train-[a-l]s" --epoques 2 --dossier data/jeux/pilote/trous-p3c --dev devs`.
- Modèles : `poc/data/modeles/pilote-trous-p3c-g2m-300k-t.pt` (traits), `-535k-s.pt`, `-1m-s.pt` ; mesures `poc/data/mesures/pilote.trous-p3c-*`.
