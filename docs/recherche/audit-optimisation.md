# Audit d'optimisation — Cortex + takalaya (27 octobre 2026, au soir)

Lecture seule : rien n'a été modifié dans `Cortex/`, `Cortex/takalaya/` ni `poc/data/`. Rien n'a été commité. La carte graphique n'a pas été
utilisée. Tout ce qui a été compilé ou écrit l'a été dans le dossier temporaire :
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti/`.

- La version de takalaya **installée** dans le `.venv` (fichier daté du 26 octobre, 01 h 45) correspond au commit `3c60a04`, c'est-à-dire
  la V2. Elle est copiée dans `opti/tk2/`.
- Le **dernier commit** du dépôt est la V3 (`3197681`). Il est copié dans `opti/tk/`.
- Le dépôt V3 était en cours de modification par un autre agent pendant l'audit : la copie est celle du commit, pas des fichiers
  modifiés.

**Notation.** **[mesuré]** veut dire chronométré ou compté pendant cet audit, ou lu dans un rapport ou un journal existant. **[estimé]**
veut dire calculé, avec le calcul donné.

**Charge de la machine** (`uptime`, sur 80 fils) :
- de 0,4 à 3 pendant les mesures de takalaya et du pont ;
- 42 pendant la mesure de la nuit : c'est cette mesure elle-même ;
- de 1,3 à 15 pendant les mesures de l'ingestion et des modèles (un autre agent évaluait le modèle v3 sur la carte).

## 0. Les mots employés

Ce rapport emploie les mots suivants. Chacun a un exemple tiré de `2wiki-contextes.rkyv`, la base canonique : 270 Mo, 910 955 nœuds,
412 038 notions.

- **Table d'un nœud.** Chaque nœud a deux listes d'arêtes : sa table *sortante* et sa table *entrante*. La table entrante est la
  copie miroir des arêtes qui arrivent au nœud.
  - Une table d'au plus 8 arêtes est rangée en **Small** : un tableau trié, d'un seul tenant en mémoire.
  - Au-delà de 8 arêtes, elle devient **Large** : un arbre B (`BTreeMap`), c'est-à-dire des blocs de 11 clés reliés par des pointeurs.
  - Dans la base canonique : 52 651 tables sortantes Large et 37 510 tables entrantes Large. Elles portent 4,55 M arêtes sur 7,96 M,
    soit 57 %. [mesuré]
- **Tranche.** La partie d'une table qui a une même famille et un même rôle. Exemple : dans la table entrante de `direct`, la tranche
  du rôle `kind` contient les 70 026 événements dont `direct` est le verbe. La tranche du rôle `origine` n'en contient qu'un.
- **Moyeu.** Un nœud dont la table est très grande. Dans la base canonique :
  - 12 nœuds ont plus de 10 000 sources ;
  - `direct` en a 56 270, `parent` 41 793, `date` 38 082, `united states` 13 671.
  - La somme des carrés des degrés entrants vaut 1,07 × 10¹⁰. [mesuré]
- **Charger ou ouvrir une base.**
  - **Charger** (`Takalaya.load`) : lire tout le fichier et reconstruire en mémoire les tableaux, les arbres et les tables de
    hachage.
  - **Ouvrir en archive** (`Archive.open`) : projeter le fichier en mémoire (mmap) et lire les octets en place, sans rien
    reconstruire.
- **Vue et pli.** Une vue est une base partagée avec des calques posés dessus (les versions de la V3). Lire à travers une vue, c'est
  « plier » : additionner, pour chaque arête, la base et chaque calque.
- **Passes de l'ingestion.** La reconstruction d'une base se fait en trois passes :
  - **passe A** : le lecteur par phrase (`passe_lecteur.py`) ;
  - **passe B** : le lecteur V2 au paragraphe (`passe_lecteur_paragraphe.py`) ;
  - **passe C** : l'ingestion elle-même (`vers_takalaya.py`). Des ouvriers calculent les opérations, et le processus principal est
    le seul à les écrire dans takalaya.

## 1. Les 10 premiers goulots, chiffres bruts

Ils sont classés par gain rapporté à l'effort. Chaque goulot est d'abord expliqué ; le tableau qui les résume vient après.

**1. spaCy est lancé sur un nom à la fois.** C'est un défaut : `mesures/couverture.py:179`, la fonction `lemmes()`.
- `resoudre()` passe chaque nom d'entité, par exemple « The Uninvited Guest », dans le modèle `en_core_web_lg` complet, analyseur
  syntaxique compris. Il le fait document par document, et le cache qui évite de refaire un même nom ne dure pas d'un lancement à
  l'autre.
- Ce que cela coûte, sur 2 000 questions du dev [mesuré] :
  - `banc_extracteur.py` : 15,5 s sur 19,9 s sont dans `lemmes()`, soit 78 % ;
  - l'exécuteur des requêtes du modèle d'interaction : 36 s sur 42,6 s, soit 85 % ;
  - `compose.py` : 7,7 s sur environ 9 s, sous le profileur.
- La part du pont Python dans ces programmes ne fait que 3 % (banc) et 4 % (compose). [mesuré]
- Les remèdes, mesurés sur 3 000 noms :
  - `nlp.pipe` par lots de 256 passe de 2,27 ms à 0,22 ms par nom, soit 10,3 fois plus vite, avec des lemmes identiques ;
  - retirer l'analyseur syntaxique fait gagner 18 % ;
  - un cache des lemmes sur disque éviterait de tout refaire à chaque mesure, puisque le dev est rejoué à chaque fois.
- Gain : le banc passerait d'environ 117 s à environ 30 s sur les 12 576 questions [estimé]. Effort faible.
- Risque : vérifier que `pos_`, la catégorie grammaticale employée par le filtre, est la même par lots qu'un à la fois.

**2. `regles/carriere.py:334` : un coût qui croît comme le carré de la longueur du document.** C'est un défaut.
- La ligne `sans_sujet = not any(x.gouverneur == k … for x in mots)` est évaluée pour chaque mot `k`, avant le test « ce mot est-il
  un verbe d'études ? » de la ligne 335. Cela fait n² comparaisons par document.
- Sur Wikipédia, un document est un article entier. Le coût par mot passe de 53 µs (moins de 200 mots) à 329 µs (plus de 5 000 mots).
  [mesuré]
- Sur 3 articles de 1 700 à 2 400 mots, cette seule ligne prend 2,0 s sur 3,1 s. [mesuré]
- En faisant le test du verbe d'abord, les opérations du document sont 1,9 fois plus rapides, et identiques (`avant == apres` est
  vrai). [mesuré, essai hors dépôt]
- Effort : une ligne. Risque : nul, la base reste identique.

**3. La passe A fait un second tour qui ne trouve rien.** C'est un défaut : `ingestion/passe_lecteur.py:47`, `TOURS = 2`.
- Le second tour refait tout le chemin de l'ingestion et trouve 0 candidat nouveau, sur les trois sources mesurées.
- Il coûte 158 s sur les 380 s de la passe A de 2wiki-tout, et 171 s sur 363 s pour wikidata-test, soit 42 à 47 % de la passe.
  [mesuré, rapports `seuils.json`]
- Effort : passer à un tour, ou s'arrêter quand un tour n'ajoute rien. Risque : nul tant que le second tour rend 0.

**4. Les grandes tables ne sont jamais gelées avant `save`.** C'est un défaut : `memory/adj.rs:187` (`freeze`), qui n'est appelé que
dans les tests.
- « Geler » une table, c'est convertir sa forme Large (l'arbre B) en tableau trié. Sans cela, une table Large reste un arbre B dans
  le fichier.
- Or l'arbre B archivé de rkyv 0.8 ne sait pas lire une plage de clés. `memory/archived.rs:60-66` lit donc une tranche en parcourant
  toute la table (`iter().skip_while().take_while()`).
- Exemple mesuré sur `direct`, pour lire la tranche `origine`, qui ne contient qu'une arête :
  - **394 µs en archive** ;
  - 0,5 µs sur la base chargée.
- Sur une copie gelée de la même base, cette lecture en archive tombe à **0,5 µs**, soit 790 fois plus vite. [mesuré]
- Le gel a d'autres effets, mesurés :
  - il prend 89 ms pour toute la base ;
  - le fichier passe de 270 à 247 Mo (−8,5 %) ;
  - `load` passe de 0,94 à 0,54 s (−42 %) ;
  - la mémoire d'une base chargée passe de 433 à 354 Mo (−18 %).
- Effort : environ 5 lignes (geler dans `save` ou dans `sleep`). Risque : les octets du fichier changent une fois, mais restent
  déterministes.
- C'est la condition du goulot n° 5.

**5. Tous les programmes qui lisent la base la chargent en entier, au lieu de l'ouvrir en archive.** C'est un défaut :
`intellect/requetes.py:508`, `compose.py:890`, `marcheur.py:1786`, `banc_extracteur.py:1028`, `interaction_trajectoires.py:415`.
- Pour `2wiki-contextes` [mesuré] :
  - `Takalaya.load` : 0,90 s et 433 Mo ;
  - `Archive.open` : 0,04 ms et 0 Mo.
- Pour `2wiki-tout`, `load` prend 4,8 s et 1,7 Go [mesuré, branche modèles]. Les 16 processus qui génèrent les trajectoires en
  gardent donc 16 copies, soit environ 27 Go [estimé : 16 × 1,7 Go]. En archive, ils partageraient les mêmes pages du fichier.
- Ce que coûte un appel en archive [mesuré] :
  - +15 à +60 % par appel : `is_compound` 0,31 → 0,47 µs, `id` 0,37 → 0,59 µs ;
  - c'est négligeable, puisque le pont ne fait que 3 à 4 % du temps des programmes.
- Effort faible, une fois le n° 4 fait. Risque : les méthodes d'écriture n'existent pas sur `Archive` ; il faut le vérifier dans
  chaque programme.

**6. La boucle de décodage du modèle d'interaction fait surtout autre chose que calculer.** C'est un défaut :
`intellect/interaction_modele.py`.
- **(a) Une copie par conversation et par pas** (lignes 221-223) : `int(suivant[b])` force une synchronisation avec la carte, jusqu'à
  256 fois par pas.
- **(b) Le cache des clés et valeurs grossit par `torch.cat`** (lignes 114-117). Ce cache garde, pour chaque jeton déjà lu, ce que
  l'attention en a calculé ; ici il est recopié en entier à chaque pas. Pendant l'évaluation de v3, la carte occupait **12,9 Go pour
  un modèle de 33,4 M paramètres** [mesuré, `nvidia-smi`], alors que le cache utile ne fait que 1,34 Go [estimé].
- **(c) Un lot attend sa conversation la plus longue** : seuls 37 % des jetons calculés sont utiles [mesuré, recompte exact sur les
  12 576 flux]. Le préremplissage, c'est-à-dire le passage dans le réseau du texte déjà écrit avant de générer, est refait environ 4
  fois : 10,0 M jetons calculés pour 2,53 M nécessaires.
- Gain : l'évaluation du dev passerait de 272 s à 40-60 s, et environ 10 Go seraient libérés sur la carte [estimé].
- Effort : 1 ligne pour (a), environ 30 lignes pour (b), moyen pour (c). Risque : aucun en décodage glouton (le choix du jeton le
  plus probable à chaque pas) ; comparer les 12 576 réponses.

**7. `save` construit tout le fichier en mémoire avant de l'écrire.** C'est un défaut : `takalaya/code/src/lib.rs:707` (V3) et `:642`
(V2), `to_bytes` suivi de `write`.
- Le tampon grandit par doublement : l'ancien et le nouveau coexistent au moment de chaque copie.
- Sur wikipedia-00 (fichier de 4,86 Go), le pic du processus principal est de 18,8 Go, dont environ 9,3 Go dus à ce tampon [mesuré
  et décomposé par la branche ingestion].
- Le chargement fait aussi une copie inutile : `lib.rs:716-718` recopie le fichier dans un tampon aligné. Mesuré : 102 ms de copie
  pour 107 ms de lecture.
- Remède : sérialiser directement dans le fichier (`to_bytes_in` avec un écrivain sur fichier), et lire par mmap.
- Gain : environ −9 Go de pic par base de Wikipédia. Effort faible à moyen. Risque : nul, les octets sont les mêmes.

**8. La nuit utilise une mémoire qui croît comme le carré des degrés.** C'est un défaut : `night.rs`, `similarity` et `alias`.
- Pour chaque notion, `similarity` parcourt les sources de chacune de ses cibles. Une notion reliée à un moyeu paie donc tout le
  moyeu.
- `alias()` garde, pour chaque notion riche, la liste complète de ses candidats (14 555 en moyenne, mesuré par `closests`) dans
  `similar_by_node`. Il n'en garde pas seulement les meilleurs.
- Sur la base canonique de 270 Mo [mesuré] :
  - `compute_aliases` : 28 s réelles et 1 712 s de processeur ;
  - `night()` : 107 s réelles et 5 371 s de processeur ;
  - **le pic de mémoire monte à 48 Go**, sur une machine qui en a 62.
- La nuit n'est pas appelée par l'ingestion (`sleep()` ne recalcule que le PMI, en 0,24 s). Mais elle est inutilisable au-delà de
  2Wiki.
- Remède :
  - ne garder que les k meilleurs candidats par notion (un tas borné) ;
  - ne garder que ceux au-dessus du seuil ;
  - plafonner la tranche d'un moyeu.
- Gain : mémoire divisée par 100 ou plus [estimé : 50 candidats gardés au lieu de 14 555]. Effort faible à moyen.

**9. La passe C n'utilise que 12 des 80 fils.** C'est un bridage devenu défaut : `vers_takalaya.py:963-985`.
- Une tâche est une part entière, soit 1 763 à 23 449 articles. L'ouvrier rend toutes ses opérations en un seul envoi, et culmine à
  2,8 Go [mesuré sur wikipedia-00].
- D'où `PROCESSUS_INGESTION = 12` (`wikipedia_par_etapes.py:46`).
- De plus, `processus_pour_ingestion` suppose 0,6 Go par ouvrier : sans option explicite, il lancerait 56 ouvriers, soit 157 Go.
- Remède : des tâches d'environ 1 000 documents, rendues dans l'ordre.
- Gain : 36 à 48 ouvriers ; une base de 24 parts passerait d'environ 1 060 s à environ 300 s, une fois le n° 2 fait [estimé].
- Effort moyen. Risque : garder l'ordre d'écriture « part, puis document » ; vérifier par `cmp` du `.rkyv`, et le test
  `test_ingestion_parallele_donne_la_meme_base` existe.

**10. Le lecteur V2 n'occupe qu'une petite part de la carte.** C'est un défaut : `lecteur_paragraphe.py:871-1000`.
- Un seul processus fait tout en série : lire, coder les jetons, passer le réseau, puis trois copies `.cpu().numpy()` par lot. Les
  lots sont de 64.
- Débit : 71 articles/s, soit 61 000 jetons/s [mesuré, rapports]. Pour Wikipédia entier, cela fait 6,4 M ÷ 71 ≈ 25 h [estimé].
- Remède : préparer les entrées en parallèle du réseau, et faire des lots bornés par le nombre de jetons.
- Gain : 5 à 10 fois [estimé ; l'occupation de la carte n'a pas pu être mesurée, la carte étant interdite]. Effort moyen.

**Résumé des dix** (la synthèse des points ci-dessus) :

| n° | où | défaut ou bridage | chiffre | gain | effort |
|---|---|---|---|---|---|
| 1 | `couverture.py:179` | défaut | spaCy = 78 à 85 % du temps du banc et de l'exécuteur | ×4 sur le banc et l'exécuteur | faible |
| 2 | `carriere.py:334` | défaut | ×1,9 sur les opérations d'un article de Wikipédia | ×1,9, sorties identiques | 1 ligne |
| 3 | `passe_lecteur.py:47` | défaut | tour 2 = 42 à 47 % de la passe A, 0 candidat | −45 % sur la passe A | trivial |
| 4 | `adj.rs:187` jamais appelé | défaut | une tranche en archive : 394 µs → 0,5 µs | ×790, load −42 %, fichier −8,5 % | 5 lignes |
| 5 | 5 programmes `Takalaya.load` | défaut | 0,9 à 4,8 s et 0,43 à 1,7 Go par processus | −27 Go sur les trajectoires | faible |
| 6 | `interaction_modele.py` | défaut | 37 % de jetons utiles ; 12,9 Go pour 33 M paramètres | 272 s → 40-60 s, −10 Go | 1 à 30 lignes |
| 7 | `lib.rs:707` | défaut | 9,3 Go sur un pic de 18,8 Go | −9 Go de pic | faible à moyen |
| 8 | `night.rs` | défaut | 48 Go de pic pour une base de 270 Mo | ÷100 en mémoire | faible à moyen |
| 9 | `vers_takalaya.py:963` | bridage devenu défaut | 12 ouvriers sur 80 fils, 2,8 Go chacun | ×3,5 sur la passe C | moyen |
| 10 | `lecteur_paragraphe.py:871` | défaut | 71 articles/s, 25 h pour Wikipédia | ×5 à ×10 | moyen |

**Hors des dix, mais mesurés.** Le détail suit dans les parties.
- `closests` rend tous ses candidats, triés, alors que ceux qui l'appellent n'en gardent que 5 : 2,55 ms par appel, 14 555 résultats
  en moyenne.
- Le pli à travers une vue reconstruit et hache toute la table : 13,1 ms contre 1,47 ms sur un moyeu de 100 000 sources.
- Les options de compilation ne font gagner que 3 à 8 %.
- `occurrence_in` (V3) coûte 8,5 µs par appel.
- La clé V3 de 12 octets ajoute environ 12 % au fichier.
- L'écrivain unique est un plancher d'environ 40 min pour Wikipédia.

## 2. Partie 1 — takalaya (Rust)

### 2.1 Disposition mémoire [mesuré par un test ajouté dans la copie `opti/tk2`]

**La taille des pièces.** Un nœud est une struct `Node` de 72 octets : deux `Adj` de 32 octets chacune, plus une marge de 8 octets.

| | V2 (installée) | V3 (commit) |
|---|---|---|
| `Key` (la clé d'une arête) | 8 octets (`famrole` u32 + `node` u32) | 12 octets (`family` u8 + `role` u32 + `node` u32) |
| une arête sortante (clé + compte + PMI) | 16 octets | 20 octets (+25 %) |
| une arête entrante (clé + compte) | 12 octets | 16 octets (+33 %) |

**La base canonique, en mémoire.**
- 910 955 nœuds, soit 66 Mo de `Node`.
- 3,41 M arêtes en tables Small, soit 52 Mo.
- 4,55 M arêtes en tables Large, soit 60 Mo si on les mettait à plat. En arbre B, elles coûtent plus : les blocs de l'arbre ne sont
  remplis qu'en partie et portent des pointeurs.
- Une fois chargée, la base occupe 433 Mo pour un fichier de 270 Mo, soit 1,6 fois le fichier.

**Où passe le chargement** (0,94 s au total) :
- lire le fichier : 107 ms ;
- le recopier dans un tampon aligné : 102 ms ;
- désérialiser, c'est-à-dire reconstruire les arbres B et les tables de hachage : 856 ms.

**Ce que coûte une `Adj` de 32 octets.** Une `Adj` est un enum `Small(Vec)` / `Large(BTreeMap)`. Elle pourrait tenir en 24 octets, ou
le nœud pourrait porter un seul tableau. Le gain serait de 16 octets × 910 955 nœuds, soit 15 Mo, environ 3,5 % de la base chargée
[estimé]. C'est un gain faible.

**Les arbres B coûtent aussi en lecture.** Lire les 100 000 sources d'un moyeu synthétique sur la base prend 1,47 ms, soit 15 ns par
élément [mesuré, test `audit_pli` dans la copie V3]. Deux causes :
- le parcours d'un arbre B saute d'un bloc à l'autre ;
- chaque tranche passe par un itérateur alloué sur le tas (`Box<dyn Iterator>`, `adj.rs:144`).

Un tableau trié se lirait à environ 2 ns par élément [estimé]. La structure en lignes compressées (CSR) prévue dans la roadmap est le
remède à terme.

**La clé V3 de 12 octets est un bridage volontaire (D61).** Elle permet un rôle d'id supérieur à 2²⁴.
- Elle ajoute 4 octets à chacune des 7,96 M arêtes, sortantes et entrantes : environ +32 Mo sur 270 Mo, soit **+12 % de fichier et
  de mémoire** [estimé].
- Une solution qui garderait 8 octets : numéroter les rôles dans une table à part, sur 24 bits ; la base canonique n'a que 131 rôles.
  Elle changerait le format.
- Effort élevé, gain modéré : à ne reprendre que si la mémoire de Wikipédia devient la limite.

### 2.2 Tri et recherche

- Chaque lecture de liste retrie son résultat par compte (`sorted_by_count`). Exemple : `sources_all(direct)` agrège 56 270 sources
  dans une table de hachage, puis les trie. Cela prend 9,4 ms sur la base chargée et 12,8 ms en archive, conversion Python comprise
  [mesuré].
- Les programmes ne gardent souvent que le début de la liste, par exemple `sources_all(n)[:200]` dans `compose.py:870` et
  `couverture.py:161`.
- Un paramètre `limite` (un tri partiel) éviterait de trier et de convertir le reste.
- `links_all` et `sources_all` rendent l'ordre d'une table de hachage FxHash avant le tri. Cet ordre est déterministe, puisque Fx n'a
  pas de graine aléatoire.

### 2.3 Hash-consing

Le hash-consing est le mécanisme qui garantit qu'un composé n'existe qu'une fois. Ici, il passe par une table « empreinte sur 64 bits →
id », avec vérification du squelette (`compound.rs:250`). Le squelette d'un composé est sa tête et ses parties, triées.

Mesures sur le pont [mesuré] :

| opération | coût |
|---|---|
| `event` à 3 parties, composé neuf | 3,2 µs |
| `event` à 3 parties, composé déjà vu (le compte augmente) | 2,7 µs |
| `T2.19`, le même `event` en Rust pur | 1,74 µs |

L'écart entre le pont et Rust vient surtout de la conversion de la liste Python des parties.

Le cas « déjà vu » refait beaucoup de travail :
- il recalcule la tête (`head`) et les parties (`parts()`, qui alloue un tableau) ;
- puis il refait chaque projection, c'est-à-dire 3 liens dans la famille comptée, chacun avec deux recherches et le recalcul de
  `z_alpha`.

Le hash-consing lui-même n'est pas un goulot.

### 2.4 Tables de symboles (`symbols.rs`)

**Chaque étiquette est stockée deux fois** : `labels[i].text` et la clé de `by_string`, soit deux allocations par nom. S'y ajoute
`of_notion`, une table de hachage qui donne pour chaque notion un tableau alloué à part.
- Coût : environ 150 à 200 octets par étiquette [estimé], soit environ 70 Mo pour 412 093 étiquettes, et environ 0,8 Go pour une base
  de Wikipédia de 4,4 M notions.
- Remède : un tableau indexé par id à la place de `of_notion`, et une table de hachage d'indices à la place des chaînes recopiées.
- Gain : environ −40 % [estimé]. Effort moyen.

**`nearest` (`symbols.rs:327` au commit V3) parcourt toutes les étiquettes** de longueur L ± d. Pour chacune, il calcule une
distance de Levenshtein qui alloue une ligne de tableau par caractère : c'est un coût linéaire dans le vocabulaire. `nearest` n'est
appelé par aucun programme de `poc/` aujourd'hui : rien à faire tant que c'est le cas.

### 2.5 La nuit (`night.rs`)

Mesurée sur la base canonique (voir le goulot n° 8). Le mécanisme :
- `similarity` parcourt, pour chaque arête de la famille comptée de la notion, toute la tranche entrante de la cible ;
- le travail total est la somme, sur les cibles, de (taille de la tranche)², soit 1,07 × 10¹⁰ comparaisons pour les degrés entrants
  (l'ordre de grandeur) ;
- rayon parallélise sur les 80 fils : 5 371 s de processeur pour 107 s réelles ;
- `alias()` garde `similar_by_node` en entier : 48 Go de pic.

**Les autres fonctions de la nuit, à la lecture du code :**
- `exceptions` croise chaque schéma avec chaque composé nié : coût en (nombre de schémas) × (nombre de composés niés) ;
- `merge_aliases` reconstruit toute la base sur un seul fil ;
- `global_pmi_update` est séquentiel mais linéaire : 0,24 s, ce n'est pas un goulot.

**Parallélisme et déterminisme.** `par_iter().collect()` garde l'ordre des résultats, et les tables FxHash itèrent dans un ordre
déterministe. La nuit est donc reproductible.

### 2.6 Vues et pli (`layer.rs`) — à traiter avant que la V3 lise tout à travers des calques

**Comment une vue lit.** `Fold::merged_out` et `merged_in` (`layer.rs:316-342`) :
- construisent un `FxHashSet` de toutes les clés de la base et de chaque calque, le trient, puis appellent `fold_out` pour chaque clé ;
- `head()`, `parts()` et `links_typed()` à travers une vue passent tous par là (`layer.rs:406+`) : chercher la tête d'un composé
  matérialise toute sa table.

**Mesure** [test `audit_pli`, copie V3] : un moyeu de 100 000 sources, et une vue avec un seul calque qui ne contient qu'une seule
arête.

| lecture | base | vue | rapport |
|---|---|---|---|
| sources du moyeu | 1,47 ms | 13,1 ms | ×9 |
| une arête ponctuelle | 34 ns | 70 ns | ×2 |

**Remède :**
- fusionner les tableaux triés au lieu de hacher (les tables sont déjà triées) ;
- lire directement dans la base quand aucun calque ne touche le nœud ;
- donner à `head` et `part` à travers une vue une recherche ponctuelle (`fold_out` sur la clé de tête).

Gain ×5 à ×10 sur les lectures de moyeux [estimé]. Effort moyen.

**Le test de performance `T8.7` ne voit pas ce problème** : il ne mesure que des lectures ponctuelles (1,8 ms puis 3,8 ms pour 20 000
lectures).

### 2.7 Les écritures de la V3 (`version.rs:729`, `occurrence_in`)

Mesure : 8,5 µs par appel, 320 038 appels pour 2,71 s pendant `vers_v3` [mesuré, branche modèles].

Le mécanisme, lu dans le code :
- `check_calque` est appelé 3 fois et `check_compound` 2 fois. La seconde fois, c'est par `compound_in`, qui refait les deux
  vérifications.
- `check_compound_rules` recalcule à chaque appel le schéma du calque et 3 listes de règles par type de tête (`rule_targets`, qui
  alloue un tableau à chaque fois). Ces règles ne changent pas d'une occurrence à l'autre.
- `start.to_string()` est cherché par nom (`id`), puis de nouveau par `number` ; `find` est appelé, puis `compound` refait un `find`.
- Il y a 4 copies `to_vec()` des parties.

Remède :
- garder en cache les règles par (type de calque, type de tête) ;
- vérifier une seule fois ;
- passer l'id de l'octet directement.

Gain environ ×2 [estimé]. **Ce code est en cours de réécriture** (D79–D85, les règles deviennent des nœuds) : à faire après.

### 2.8 Archive mmap (`archive.rs`, rkyv 64 bits)

- L'ouverture prend 0,04 ms et ne rend aucun octet résident [mesuré].
- Au-delà de 64 Mio, le fichier n'est pas validé (`access_unchecked`) : c'est un choix de sûreté, pas un coût.
- Le défaut majeur est celui du goulot n° 4 : la lecture d'une tranche dans une table Large archivée parcourt toute la table.
- `T8.23` dit « +77,6 Mo résidents après 2 000 nœuds lus » : ce sont des pages du fichier (le noyau en lit 16 à la fois à chaque
  faute de page), partagées entre processus et rendues à la demande. Ce n'est pas une allocation.

### 2.9 Options de compilation

**Ce qui est réglé aujourd'hui.** `Cargo.toml` n'a pas de section `[profile.release]`. Le profil par défaut s'applique donc :
`opt-level=3`, sans LTO (l'optimisation entre les modules au moment de l'édition des liens), `codegen-units=16`, `panic=unwind`, et
un processeur générique.

**Essai.** J'ai recompilé avec `lto=fat`, `codegen-units=1`, `panic=abort` et `-C target-cpu=native`, puis lancé chaque test de
performance 3 fois [mesuré].

| test | défaut | optimisé | gain |
|---|---|---|---|
| T1.18 (ingestion de 2 M liens) | 1,39–1,43 s | 1,32–1,34 s | −5 % |
| T10.9 (écriture avec PMI vivant) | 194–197 ms | 179–183 ms | −8 % |
| T8.19 (nuit) | 2,08 s | 1,96–1,99 s | −5 % |
| T5.7 (step) | 29–41 µs | 26–27 µs | (dispersé) |
| T1.21 (relecture) | 487–515 ms | 461–485 ms | −5 % |

T1.19, T2.19 et T8.23 ne bougent pas.

- Gain de 3 à 8 %, pour un effort trivial (5 lignes dans `Cargo.toml`).
- Risque : avec `target-cpu=native`, le binaire n'est pas portable sur une autre machine. Ce n'est pas un problème sur le serveur.
- La base reste identique : Rust ne fusionne pas les multiplications et les additions flottantes de lui-même.

### 2.10 Ce que disent les tests de performance existants

Résultats de `cargo test --release --test X -- --ignored`, sur la copie V3 [mesuré] :
- T1.18 : 1,4 s pour 100 000 notions et 2 M liens ;
- T1.19 : 4,1 µs par lecture ;
- T1.20 : 35 µs ;
- T1.21 : écriture 262 ms, relecture 490 ms, pour 122 Mo ;
- T2.19 : matching 215 µs ;
- T5.7 : 36 µs ;
- T8.7 : 1,9 ms puis 3,9 ms ;
- T8.19 : 2,08 s ;
- T8.23 : ouverture 21 µs ;
- T10.9 : 195 ms.

**Ce que ces tests ne voient pas** (un bridage de la mesure) :
- Les bases y sont synthétiques et uniformes : 20 liens par notion, aucun moyeu. La base réelle a 12 moyeux de plus de 10 000 sources.
  Aucun des défauts n° 4, n° 8 et 2.6 n'y apparaît.
- Les seuils sont lâches (moins de 1 ms, moins de 30 s) : une régression d'un facteur 10 passe.
- T1.19 (4,1 µs pour 20 liens) mesure surtout l'allocation des chaînes de l'API par noms (`links_all_s`), pas la lecture.

**Proposition :** un test de performance sur une base à moyeux (loi de puissance), avec un journal des temps.

## 3. Partie 2 — Le pont Python (`python.rs`)

### 3.1 Coût d'un appel [mesuré, `opti/pont/bench_pont.py`, 100 000 ids tirés, base canonique]

| appel | archive | base chargée |
|---|---|---|
| `allocated()` : la traversée seule | 0,061 µs | 0,061 µs |
| `is_compound` | 0,47 µs | 0,31 µs |
| `head` | 0,35 µs | 0,29 µs |
| `name` | 0,37 µs | 0,29 µs |
| `id(nom)` | 0,59 µs | 0,37 µs |
| `links_typed` | 0,58 µs | 0,49 µs |
| `render` | 1,5 µs | 1,3 µs |

Pour comparer :
- une méthode Python pure coûte 0,048 µs, et `dict.get` 0,044 µs ;
- la traversée PyO3 elle-même est donc presque gratuite : 0,061 µs ;
- ce qui coûte, c'est la recherche dans la base et la construction de la liste rendue, environ 50 à 70 ns par tuple. Exemple :
  `links(united states, rôle)` rend 429 éléments en 28,8 µs.

Pour les écritures, voir 2.3 (`event` 3,2 µs). S'y ajoutent `accumulate` 0,76 µs, `intern` 0,83 µs pour un nom neuf et 0,24 µs pour un
nom existant, `add_provenance` 0,29 µs.

### 3.2 Nombre d'appels par question [mesuré, `opti/pont/compter_appels.py`, un mandataire qui compte, 2 000 questions du dev]

**`compose.py`** : 71 appels par question.
- Ce sont surtout `weight` (17), `compound_count` (16), `head` (13), `name` (7) et `id` (6).
- 0,26 s dans le pont sur 6,65 s au total, soit **4 %**.

**`banc_extracteur.py`** : 220 appels par question.
- Ce sont surtout `weight` (56), `compound_count` (36), `head` (35) et `is_compound` (24).
- 0,60 s dans le pont sur 18,6 s, soit **3 %**.

**L'exécuteur des requêtes** (`requetes.py`) : 0,79 ms par requête, dont `resolve` 2,15 ms en moyenne. Ce temps est presque tout pris
par spaCy (voir le goulot n° 1) [mesuré, branche modèles].

**Conclusion : le pont n'est pas le goulot des lectures.** Une API par lots ferait gagner au plus ces 3 à 4 %. Elle reste utile dans
deux cas :
- **pour l'écrivain de l'ingestion.** Il fait environ 540 000 écritures/s, soit 1,85 µs chacune, dont environ 78 % dans le code Python
  qui prépare les appels [mesuré, branche ingestion]. Pour Wikipédia, cela fait un plancher d'environ 40 min d'écriture plus 9 min de
  désérialisation des opérations reçues, en série [estimé]. Ce plancher ne deviendra la limite qu'une fois le n° 9 fait. Une méthode
  `apply_ops(liste)` donnerait environ ×3 [estimé].
- **pour les lectures qui rendent de grandes listes** : `closests` (2,55 ms, 14 555 résultats, dont 5 sont gardés : `traces.py:48`,
  `sans_modele.py:187`, `plongements.py:129`), `sources_all` sur un moyeu (9 à 13 ms), `occurrences(direct, kind)` (70 026 ids,
  1,6 à 2,4 ms). Un paramètre `k` ou `limite` côté Rust, ou des ids rendus sous forme d'octets ou d'un tableau numpy, éviterait de
  créer des dizaines de milliers d'objets Python.

### 3.3 Le verrou de Python (GIL) et le chargement

- Aucune méthode ne relâche le verrou global de Python, le GIL (pas de `allow_threads` ni de `detach`). `load` (0,9 à 4,8 s),
  `save`, `night` (107 s) et `sleep` bloquent donc tous les fils Python du processus.
- Ce n'est pas un problème aujourd'hui : les programmes n'emploient que des processus. Ce le serait si l'exécuteur et le modèle
  devaient se recouvrir dans un même processus.
- Remède : `py.allow_threads` sur `load`, `save`, `night`, `sleep` et `matching`. Effort faible.
- Le chargement complet au lieu de l'archive : voir le goulot n° 5. Il faut faire le n° 4 d'abord, sinon les lectures de tranches dans
  les moyeux en archive coûtent jusqu'à 394 µs.

## 4. Partie 3 — L'ingestion (rapport de la branche ingestion, chiffres repris)

**Ce que coûte une reconstruction de 2wiki-tout** : 1 339 s au total.
- passe A : 380 s, dont 158 s pour le tour 2 inutile ;
- passe B : 785 s ;
- passe C : 174 s.

La passe C, l'ingestion au sens strict, ne fait que 13 % du total. [mesuré, rapports]

**Les goulots**, en plus des n° 2, 3, 9 et 10 :

- **Passe A** (`passe_lecteur.py:250`, 7 processus par défaut ; `:132`).
  - Chaque document parcourt trois fois `operations_du_document` : au tour 1, au tour 2 et dans la passe C.
  - La carte ne travaille que 16 à 34 % de la passe : 69 s sur 206 s.
  - Remède : un tour et 36 ouvriers ; à terme, un serveur unique sur la carte, alimenté par les ouvriers de la passe C.
  - Pour Wikipédia : de 17 h 30 à environ 2,6 h, une fois la carte devenue la limite [estimé].
- **Copies Python dans le processus principal** (`vers_takalaya.py:640, 778, 1157, 1161, 1184`).
  - `evenements_distincts` est un `set` de tous les ids d'événements, qui ne sert qu'à son `len()` : 862 Mo pour 10,4 M ids.
  - Le fichier des titres de Wikipédia (6,4 M lignes) est lu trois fois par base : 490 Mo, plus 490 Mo, plus 556 Mo.
  - Environ 2,4 Go par base au total.
  - Remède : un compteur, et ne lire que les titres de la tranche. Effort faible.
- **La mémoire du principal, « 3,8 fois le fichier final »**, se décompose ainsi :
  - la base en mémoire : 1,59 fois le fichier ;
  - le tampon de `save` : 1,91 fois le fichier (voir le n° 7) ;
  - les copies Python ci-dessus.
  - Total sur wikipedia-00 : 7,7 + 2,4 + 9,3 ≈ 19,4 Go estimés, contre 18,8 Go mesurés.
- **La préparation des documents** (`_preparer`, `vers_takalaya.py:349`) : environ 67 % du temps des opérations, une fois le n° 2 fait.
  - `mots_comparables` refait une regex par mot : 687 000 appels.
  - `re.sub` est appelé 2,39 M fois avec un motif écrit en chaîne, ce qui coûte 1,6 s de recherche dans le cache des regex.
  - `_refaire_indices` reconstruit des dataclasses gelées 12 002 fois.
  - `lieux._dependants` (`lieux.py:450`) parcourt tout le document à chaque appel : encore un terme quadratique.
  - Remède : précompiler les regex et calculer ces index une fois par document. Gain ×1,3 à ×1,6 [estimé]. Risque : nul si on compare
    les opérations.
- **L'empreinte du code** (`passe_lecteur.py:57-67`) est un blake2b de tous les fichiers de `poc/ingestion/` et `poc/cortex/`. Toute
  modification, même sans effet sur la sortie, comme le n° 2, fait refaire toute la passe A, soit 17 h 30 sur Wikipédia.
- **L'analyse spaCy** est déjà faite pour Wikipédia et n'est pas à refaire.
  - Elle a pris 82 h de processeur, soit 5 h 49 réelles à 20 processus ; un cœur traite 66 000 caractères/s.
  - Composants actifs : `tok2vec`, `tagger`, `parser`, `attribute_ruler` et `lemmatizer` ; `ner` et `senter` sont coupés.
  - `attribute_ruler` prend 23 % du temps : c'est anormal, à creuser.
  - La mémoire limite le nombre de processus : 1,8 Go chacun, donc 26 au plus.
- **Le format des parts d'analyse** est du texte gzip.
  - Il occupe 1,53 octet par caractère source : 27 Go pour 19 Go de texte.
  - Relire une part prend 22,7 s, et chaque campagne relit chaque part 4 fois, soit environ 13 h de processeur parallélisables.
  - Un format binaire en colonnes serait environ 10 fois plus rapide à lire [estimé]. Gain faible à moyen.

**Wikipédia anglais (512 parts).** Une seule base sur 22 est construite : wikipedia-00, 210 030 articles, 4,86 Go, 1 197 s, pic de
18,8 Go, sans les lecteurs.
- **En l'état** : passe A environ 17 h 30, plus passe B environ 25 h, plus passe C environ 9 h, soit **environ 50 h**.
- **Après les n° 2, 3, 7 et 9, l'arrêt des copies Python et le n° 10** : **environ 8 à 10 h** [estimé].
- **Ce qui l'empêche, en plus du temps** :
  - aucune prédiction des lecteurs n'existe encore pour Wikipédia ;
  - wikipedia-01 n'a jamais abouti (manque de mémoire sur la carte avec 12 copies du lecteur, puis un journal qui s'arrête à 40 000
    documents) ;
  - l'index d'identité par défaut est celui de 2Wiki (`identite.py:69`).
- **Disque** : environ 107 Go pour les 22 bases [estimé].

## 5. Partie 4 — Apprentissage et inférence des modèles (rapport de la branche modèles, chiffres repris)

**Les mesures.**
- Évaluation du modèle d'interaction v1 : 272 s pour 12 576 questions, soit 21,6 ms par question. Pour comparer : le marcheur prend
  2 248 s, `compose` 47 s, l'interface générative 421 s.
- Entraînement v1 : 33,4 M paramètres, 8 époques en 1 566 s, 158 000 à 176 000 jetons/s, 10,2 Go sur la carte.
- Le rendement de la carte à l'entraînement est d'environ 40 à 50 % [estimé : 6 × 33,4 M × 176 000 = 3,5 × 10¹³ opérations par
  seconde, contre une crête bf16 d'environ 88 TFLOPS déduite de la fiche technique].
- Conséquence pour `PLAN-AGENT.md` §6.3 : le tableau des durées suppose 6 × 10¹³ opérations utiles par seconde, alors que le débit
  mesuré est de 3,5 × 10¹³. Les durées annoncées (125 M : 9 h ; 350 M : 3 jours) sont donc trop courtes d'environ 1,7 fois.

**Les goulots, en plus du n° 6 :**
- **D5. Les lancements de calculs dominent le pas de décodage.**
  - Environ 200 lancements de calculs sur la carte (« noyaux ») par pas.
  - Les cosinus et sinus des positions rotatives (RoPE) sont recalculés 16 fois par passage (`interaction_modele.py:90-97`).
  - Le masque d'attention est reconstruit à chaque pas (`:139-146`).
  - Remède : un graphe de calcul enregistré une fois et rejoué (`torch.compile(mode="reduce-overhead")`) avec un cache fixe. Gain ×2
    à ×3 sur le pas [estimé].
- **D7. La couche de sortie est calculée sur tous les jetons**, alors que la perte n'en compte que 45 % (`interaction_entrainer.py:141`).
  Gain environ 13 % du calcul et 2 Go de mémoire [estimé]. Effort : environ 10 lignes.
- **D8. Pas de `torch.compile`, et pas le noyau d'attention le plus rapide.** Un masque explicite est toujours passé (`:118`, `:139`),
  ce qui interdit le noyau « flash » ; `is_causal=True` suffirait à l'entraînement. Gain ×1,2 à ×1,4 [estimé].
- **D9. L'interface générative a tourné 7 époques de trop.** La meilleure perte de dev est atteinte à l'époque 8 sur 15, donc 30 min
  perdues [mesuré]. Remède : arrêter quand la perte de dev ne baisse plus.
- **D10. La recherche en faisceau de l'interface** (`interface_modele.py:157-231`) recopie le cache à chaque pas et garde les entrées
  finies dans le lot. Priorité basse : le modèle d'interaction remplace l'interface.
- **Le tokeniseur** : `encode` d'un texte à la fois, alors que `encode_batch` est 8,3 fois plus rapide [mesuré]. Le gain disparaît si
  le cache est gardé entre les segments.
- **Le découpage par morceaux** : couper le flux après `</q>` et `</r>` donne les mêmes jetons que le flux entier, sur 12 576 flux sur
  12 576 [mesuré]. La raison de tout re-tokeniser à chaque requête tombe donc.
- **Les bridages volontaires** : au plus 50 M paramètres et pas de préentraînement long ; la génération s'arrête à chaque `<q>` pour
  que takalaya écrive `<r>` ; la relecture de l'interface.
- **Ce qui est déjà bien** : l'entraînement du lecteur V2 (chargement en flux, bf16, AdamW fusionné, lots bornés à 16 384 jetons) ;
  des jeux d'entraînement binaires (jetons en uint16 ou int16, projetés en mémoire).

## 6. Partie 5 — code_python (rapport de la branche modèles, chiffres repris)

**La chaîne complète** (`cortex-poc` plus `takalaya-tests`) prend environ 16 s sur un seul fil [mesuré] :
- analyse : 5,88 s ;
- relecture du jsonl : 3,14 s ;
- traduction V3 (`construire`) : 5,82 s, soit 150 000 opérations/s ;
- sauvegarde : 1,0 s.

Dans la traduction, `occurrence_in` prend 2,71 s (voir 2.7).

**Les goulots :**
- **C1. Le passage par le jsonl** (`operations.py:117-137`) : 3,1 s. Remède : passer les opérations en mémoire quand l'analyse et la
  traduction tournent dans le même processus.
- **C2. La conversion caractère → octet de chaque jeton** (`analyseur.py:89-93`) ré-encode le début de la ligne, pour 544 748 jetons.
  Une ligne ASCII n'en a pas besoin. Gain environ 1,5 s, pour 3 lignes.
- **C3. Un seul fil pour 183 fichiers indépendants** : 4,5 s à gagner [estimé]. Il faudrait des ids renumérotés dans l'ordre des
  chemins pour garder un jsonl identique.
- **C5. Environ 3,6 µs de Python par opération** (`vers_v3.py:241-319`) : c'est le même sujet que l'API par lots du pont.

## 7. Partie 6 — Le système

**Le disque.** Le système est sur un Samsung 870 EVO SATA de 2 To.
- Débit mesuré en lecture séquentielle directe : **553 MB/s** (`dd` avec `O_DIRECT`, 2 Go).
- Conséquences :
  - relire les 27 Go de parts d'analyse prend au moins 49 s à froid ;
  - charger une base de Wikipédia de 4,86 Go prend au moins 9 s à froid ;
  - les 107 Go de Wikipédia ne tiennent pas dans les 62 Go de mémoire, donc des lectures en archive iront chercher des pages sur le
    disque, à environ 100 µs l'une sur ce type de disque [estimé, fiche technique].
- `sdb`, un SSD SAS de 447 Go, n'est ni partitionné ni monté. `sda` contient une partition NTFS (Windows) : à ne pas toucher. Utiliser
  `sdb` comme disque de travail est une décision de l'utilisateur.
- La partition d'échange (swap, 64 Go) est sur le même disque : un pic comme celui de la nuit (48 Go) pousserait la machine à
  échanger.

**La mémoire.**
- La mesure de la nuit a occupé 48 Go sur 62 pendant environ 2 min. Je ne l'ai pas relancée.
- Les grands pics ordinaires sont `save` (n° 7) et la passe C (n° 9).

**Python 3.13.5 avec GIL.** L'exécuteur, l'analyseur et les règles ne tournent que sur un fil. Les remèdes passent par des lots et
des processus. La version sans GIL (3.13t) est déconseillée : il faudrait reconstruire pour elle PyO3, spaCy et thinc.

**Les dépendances.**
- torch 2.11 + CUDA 12.8, triton installé : `torch.compile` est donc utilisable.
- tokenizers 0.23 (écrit en Rust) ; pyarrow installé.
- orjson et msgspec ne sont pas installés : orjson accélérerait la relecture des jsonl, typiquement de 2 à 3 fois [non mesuré].
- `preshed` est épinglé sous 3.0.14 (une contrainte connue de spaCy).

**Les formats.** Les jeux d'entraînement sont déjà binaires. Les parts d'analyse sont en texte gzip (voir la partie 3), les opérations
de code_python en jsonl (C1), et les résultats des mesures en jsonl, ce qui ne gêne pas.

**Le disque, côté données.** `poc/data/takalaya/` occupe 24 Go, dont environ 80 bases d'essai. C'est du ménage, pas un goulot. Il
reste 1,3 To libres.

## 8. Bridages volontaires et défauts

**Les bridages volontaires**, c'est-à-dire des choix de conception qui coûtent :
- la clé de 12 octets (D61) : environ +12 % de fichier et de mémoire ;
- l'écrivain unique, qui garantit la base identique octet pour octet : environ 540 000 écritures/s, plancher d'environ 40 min pour
  Wikipédia ;
- les bases de 24 parts ;
- spaCy `lg` sur le processeur ;
- les parts en texte gzip ;
- le lecteur V2 dans un seul processus (une seule copie sur la carte) ;
- au plus 50 M paramètres ;
- l'arrêt de la génération à chaque requête ;
- la relecture de l'interface ;
- la validation de l'archive coupée au-delà de 64 Mio ;
- une seule opération par appel au pont (pour la lisibilité).

**Les défauts** :
- les n° 1 à 8 et le n° 10 ;
- `closests` sans paramètre k ;
- le pli par table de hachage (2.6) ;
- la double vérification dans `occurrence_in` ;
- `cout_go = 0.6`, faux pour Wikipédia ;
- `evenements_distincts` et les titres lus trois fois ;
- les regex non compilées ;
- l'empreinte de tout le code ;
- le GIL jamais relâché ;
- des tests de performance sans moyeux.

## 9. Plan d'optimisation, dans l'ordre

Chaque étape dit comment vérifier que le résultat ne change pas.

1. **`carriere.py:334`**, le test du verbe avant le `any`. Une ligne. Vérifier que les opérations sont égales (`operations_identiques`)
   et le `.rkyv` aussi (`cmp`).
2. **Passe A à un seul tour.** Vérifier que le compte des candidats ajoutés au tour 2 est nul, sur 2wiki-tout.
3. **spaCy dans `couverture.lemmes`** : `nlp.pipe` par lots là où le code a des lots (l'exécuteur des requêtes : les 256 requêtes d'un
   tour), un cache des lemmes sur disque partout, et `disable=["parser"]` si `pos_` reste identique. Vérifier que le banc et
   `compose` donnent le même résultat question par question.
4. **Geler les tables avant `save`** (takalaya, une fois le chantier des règles D79–D85 posé). Reconstruire les bases. Vérifier
   `T8.23`, et que les lectures sont égales entre une base chargée et une base ouverte en archive.
5. **Les programmes passent à `Archive.open`** : requetes, compose, banc, marcheur, trajectoires. Vérifier les mêmes sorties sur le
   dev.
6. **Le modèle d'interaction** : `suivant.tolist()` (D1), un cache alloué une fois (D2), les conversations finies retirées du lot
   (D4), puis le cache gardé entre segments (D3). Vérifier que les 12 576 réponses du dev sont identiques.
7. **`save` écrit directement dans le fichier, et `load` sans copie** (takalaya). Vérifier que le fichier est identique octet pour
   octet.
8. **La passe C** : un compteur au lieu de l'ensemble, les titres de la tranche seulement, `cout_go` à 2,8 Go, puis des tâches
   d'environ 1 000 documents et 36 à 48 ouvriers. Vérifier par `cmp` du `.rkyv` et par `test_ingestion_parallele_donne_la_meme_base`.
9. **La nuit** : garder les k meilleurs candidats par notion, plafonner les moyeux. Vérifier les alias et les arêtes ≈ avant et après
   sur la base canonique, avec la nuit lancée seule sur la machine.
10. **Le lecteur V2 (passe B)** : préparation en parallèle, lots bornés par les jetons. Vérifier le banc et mesurer l'occupation de
    la carte quand elle est libre.
11. **Les lectures de grandes listes** : `closests(k)`, `sources_all(limite)`, et ids rendus en octets pour les moyeux ; relâcher le
    GIL sur `load`, `save`, `night` et `sleep`.
12. **Le pli V3** : fusionner des tableaux triés au lieu de hacher, et des recherches ponctuelles pour `head` et `part` à travers une
    vue ; ajouter un test de performance sur un moyeu.
13. **`[profile.release]`** : `lto="fat"`, `codegen-units=1`, et `target-cpu=native` dans `.cargo/config.toml`. Gain de 3 à 8 %, sans
    risque pour la base.
14. **L'entraînement** : D7 (la couche de sortie sur les jetons comptés), D8 (`is_causal`, `torch.compile`), D9 (l'arrêt anticipé).
    Corriger le débit de base de `PLAN-AGENT.md` §6.3.
15. **Le reste, d'effort moyen** : la préparation de l'ingestion (regex, index), l'empreinte par candidat, `occurrence_in` (après
    D79–D85), code_python C1 à C3, l'API d'écriture par lots, le format binaire des parts. À reprendre seulement si une mesure les
    remet en tête.

## 10. Fichiers

Tous dans `/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti/`.

**Le pont et takalaya :**
- `pont/bench_pont.py` (`.out`) : coût par appel et degrés ;
- `pont/bench_tranche.py` (`.out`) : tranches en archive et en base chargée ;
- `pont/bench_gelee.py` : base gelée contre base d'origine ;
- `pont/compter_appels.py` : appels par question ;
- `pont/prof_compose.py` ;
- `pont/bench_sleep.py`, `pont/bench_nuit.py`, `pont/bench_ecriture.py`.

**Les copies de takalaya :**
- `tk2/` : la V2 installée, avec `src/audit.rs`, le test de disposition mémoire ;
- `tk/` : la V3 au commit, avec `tests/audit_pli.rs` et `tests/audit_tailles.rs` ;
- `perf-defaut.txt` et `perf-lto.txt` : les tests de performance, 3 passages, avant et après les options de compilation ;
- `2wiki-contextes.gelee.rkyv` : la base gelée, 247 Mo, à supprimer après lecture.

**Les branches :**
- `ingestion/` : `profil_operations.py`, `temps_par_document.py`, `essai_carriere.py`, `bench_spacy.py`, `bench_lp.py`,
  `memoire_python.py`, `memoire_save.py` ;
- `modeles/` : `bench_executeur.py`, `prof_resolve.py`, `spacy_bench.py`, `gaspillage.py`, `decoupe.py`, `tok_bench.py`,
  `prof_vers_v3.py`, `prof_analyseur.py`.
