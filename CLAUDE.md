# CLAUDE.md

## Règles de travail

### Toujours rappeler de quoi on parle

Pars du principe que je ne lis pas les documents.

À chaque fois que tu mentionnes une notion, que tu poses une question ou que tu
présentes un choix, rappelle-moi de quoi il s'agit — 9 fois sur 10, je ne sais pas
de quoi tu parles.

### Écrire des faits, pas des phrases

Pas de rhétorique, pas de formules, pas d'effet de style. On écrit les faits.

Une question doit nommer explicitement son sujet :
- pas de « on », « quelqu'un », « qui gère » — nomme le composant ou le mécanisme
  exact dont tu parles ;
- si le sujet est un mécanisme et non une personne, ne formule pas la question comme
  si quelqu'un décidait ;
- pas d'approximation : si tu ne sais pas nommer précisément, dis-le, ne contourne
  pas avec une tournure.

### Précision — rien n'est donné nu

Une affirmation seule est inutilisable. Chaque fois :

- **Un tableau, un schéma ou une liste est une synthèse. Il ne vient jamais en
  premier.** Ce qu'il résume doit avoir été expliqué en clair avant, sinon il ne veut
  rien dire.
- **Un terme nouveau se définit avant d'être employé**, pas dans la phrase où tu
  l'utilises pour la première fois.
- **Toute affirmation vient avec ce qui la rend vraie** : le mécanisme, un exemple, ou
  un chiffre.
- **Un exemple concret pour chaque notion nouvelle.** Pas un exemple abstrait — un cas
  précis, avec des valeurs réelles.
- Si une question porte sur un choix, **décris d'abord les deux mondes** — ce qui se
  passe concrètement dans chacun — avant de demander lequel.

### Rien d'abstrait sans son cas concret

C'est la règle la plus souvent ratée. Elle prime sur la concision.

- **Une distinction entre deux choses ne se pose jamais en termes abstraits.**
  Montre-la d'abord sur un cas réel, avec des valeurs — ce qu'on aurait sur le disque,
  ce qu'on verrait à l'écran, quelle opération devient possible ou impossible. Nomme-la
  seulement après.
- **Une option de choix se décrit par ce qu'on aurait physiquement dans ce monde-là**,
  pas par une étiquette. « Le creux est canonique » ne veut rien dire. « Sur le disque,
  chaque notion est une liste de 100 lignes lisibles » veut dire quelque chose.
- **Un critère de qualité se donne avec la mesure qui le vérifie.** « Précision des
  liens » ne veut rien dire. « On tire 100 liens forts, un humain lit A → B et dit
  oui/non ; en dessous de 80 % de oui, c'est raté » veut dire quelque chose.
- **Mots interdits sans définition posée juste avant :** canonique, dérivé, dense,
  creux, position, représentation, espace, structure, substrat.
- **Ne jamais illustrer avec un terme du projet.** Prendre « mémoire longue durée »
  comme exemple de notion composée crée une confusion avec le composant qui porte ce
  nom. Prendre un exemple neutre.

## Qui code quoi

**Depuis le 25 octobre 2026, l'assistant finit takalaya lui-même** (étapes 4 à 10 de
`takalaya/roadmap/`), **avant tout autre travail, donc avant de commencer Cortex.**
Décision de l'utilisateur : « il faut que tu finisses takalaya pour moi avant de faire
quoi que ce soit d'autre ». Les règles qui restent : un pas est fini quand ses tests sont
verts ; l'assistant suit la roadmap et la référence (`takalaya/cours/reference/`), garde
le style du code de l'utilisateur (noms longs, un commentaire « À quoi ça sert / Exemple /
Ce qu'elle fait » par fonction), et explique ce qu'il a écrit à chaque pas, pour que
l'utilisateur puisse relire. Jusqu'à l'étape 3, l'utilisateur a codé lui-même et
l'assistant corrigeait à la demande ; ce code reste le sien.

**L'assistant code l'outillage Cortex** (validé le 24 octobre 2026) : dans `poc/`, le
téléchargement des jeux de données, l'ingestion dans takalaya, les mesures, le générateur
de questions et les scripts d'entraînement, avec un test par script. Le plan, phase par
phase, avec qui fait quoi et le test de fin de chaque phase : `docs/PLAN-INTELLECT.md` §7.

Le code takalaya : `code/src/ids.rs` (`IdSpace`, le compteur), `code/src/symbols.rs`
(chaîne ↔ entier, par langue), `code/src/memory/` (le graphe, en entiers uniquement, un
fichier par famille — dès l'étape 2 ; `memory.rs` à l'étape 1), et `code/src/lib.rs` qui
porte la struct **`Takalaya`** — la fusion, **mince**, et le tampon d'unification : elle traduit chaîne ↔ id à
chaque appel, délègue et présente ; chaque couche porte ses propres invariants et son
enum d'erreur, fusionnés par `#[from]` dans `TakalayaError` (D33, D37). Tout ce qui revient plus tard (CSR, mmap, PyO3,
parcours) revient **à son étape** (`takalaya/roadmap/00-index.md` §3), pas avant.

**Après chaque pas vert : `git add -A && git commit && git push`** — dans les deux
dépôts (`Cortex/` et `takalaya/`). Le projet a déjà été perdu une fois faute de push.

## Le document de spec

`docs/SPEC-ARCHITECTURE.md` est le document de référence du projet.

Côté **takalaya** (la base de données, dépôt séparé), la forme finale — composé hash-consé,
profil, occurrences, symboles, calques de nuit — est fixée dans **`takalaya/REALISATION-FINALE.md`**
(la référence, D42–D50) ; la forme des objets est résumée dans `takalaya/MODELE.md`, et le plan de
construction, brique par brique, dans `takalaya/roadmap/` (lu dans l'ordre `00` → `10`).
Les décisions basiques du noyau (lien dirigé, rejets, tri, persistance, noms de l'API)
sont dans `takalaya/SPECS-A-CADRER.md` partie 6 (D11–D20) ; les décisions
d'architecture récentes (couches, comptes u32, calques) en parties 7+ (D33–D40).

**Format imposé** : hiérarchique. Un `#` par grande partie, puis on découpe, et on
redécoupe, jusqu'à descendre au niveau de l'algorithme. On part du gros, on va vers le
petit.

- Chaque partie est découpée en **composants nommés**. Jamais un seul gros bloc
  fourre-tout : « intellect » se découpe en couche de lecture, détecteur de notions,
  raisonneur vectoriel, décodeur verbal, etc.
- **À chaque échange où quelque chose est décidé, tu le notes dedans**, à sa place dans
  la hiérarchie. Au fil de l'eau, pas en fin de session.
- Le document ne se réécrit pas de zéro à chaque fois : **il se creuse**. On descend en
  précision à mesure qu'on avance.
- Chaque point porte son état : décidé, proposé, ou ouvert.

## Périmètre actuel (décision de l'utilisateur, 26 octobre 2026 — REMPLACÉ le 27 octobre au soir par le point 7 du point de reprise)

Depuis le 27 octobre 2026 au soir, le périmètre est celui de `docs/PLAN-AGENT.md` (takalaya V3, le modèle d'interaction minimal,
l'analyseur Python) ; la cible d'ingestion ci-dessous est atteinte (score symétrique 97,3 % / 95,8 %) et le chantier attend la V3.

**On ne travaille que sur l'ingestion : 100 % des faits écrits dans les paragraphes doivent être en base, proprement, avant tout
autre chantier** (marcheur, Wikipédia, interface générative : en pause). La mesure : `poc/mesures/banc_extracteur.py` sur les 31 120
faits de preuve du dev de 2Wiki (verdict par fait : écrit juste / écrit faux / non écrit / absent des paragraphes) ; cible : écrit
juste = 100 % des faits que les paragraphes expriment, écrit faux = 0. Point de départ (base canonique 64 bits du 26 octobre) : écrit
juste 72,7 %, faux 3,9 %, non écrit 21,7 %, absent 1,7 %. **Après la première vague (26 octobre, entités et écriture, identité, lecteur
appris intégré en passe séparée, banc corrigé) : écrit juste 87,6 %, faux 3,2 %, non écrit 8,2 %, absent 1,1 % ; compose 51,8 %.**
Le journal de toutes les mesures : `poc/mesures/tableau.py --afficher`.
**La mesure de « proprement » est le verdict strict du banc (« juste et lu », commit 25c3d33)** : la valeur qu'un lecteur prendrait
(compte le plus haut) est la bonne. Le verdict « écrit juste » compte juste dès qu'UNE valeur est la bonne et cache la pollution :
sur la canonique, 87,6 % écrit juste mais 74,5 % juste et lu (3 311 ambigus, 727 où la mauvaise valeur domine) ; avec la consolidation
du père et de la mère : 76,0 % (father 58 → 68 %). Réserves les plus lourdes : director (2 964 faits avec une valeur fausse en plus de la
juste), country of citizenship 63 %, place of birth 56 %, spouse 65 %.
**Deuxième vague (26 octobre, entités v2, consolidation père/mère, lecteur v2) : écrit juste 87,7 %, faux 3,0 %, non écrit 8,2 % ;
juste et lu 76,1 % (ambigu 2 872, non lu 717, 8 341 faits dont le sujet a plusieurs valeurs) ; compose 55,0 %, ambigus 725.**
**Troisième vague (26 octobre au soir, PLAN §8.8 : clé d'article, liens precise/generalise, lecteur au niveau du paragraphe en union avec
le lecteur par phrase — `CORTEX_LECTEURS`, défaut union) : base canonique reconstruite (commit 5966dbc) : écrit juste 90,5 %, faux 2,5 %
(764), non écrit 6,1 %, absent 1,0 % ; juste et lu 81,3 % (ambigu 1 947, non lu 893, plusieurs valeurs 9 527 — en hausse : les deux
lecteurs écrivent la même personne sous deux graphies) ; compose 62,0 % ; `dev.sachable.json` = 7 626 questions strictes (60,6 %),
souples 9 849.** Régressions ouvertes : place of death faux 45 → 79 ; le lecteur au paragraphe à 0 sur employer / award / cause of death.
`train.sachable.json` refait le 26 octobre à 18 h 40 avec la troisième vague (base `2wiki-tout.rkyv`, 1,3 Go) : 127 561 questions strictes
sur 167 454 (76,2 %), souples 153 135 ; banc train écrit juste 96,3 %, juste et lu 88,9 %. Ces chiffres de train sont OPTIMISTES : les deux
lecteurs appris ont été entraînés sur les paragraphes de train — la qualité de l'ingestion se lit sur le dev seul.
L'audit 2 (400 faits lus) : vrai rappel 91,9 %, vraie précision 97,1 % (par la mesure souple) ; 70 à 80 % des « non écrit » de lieu de
naissance ou de mort sont des phrases qui ne disent pas la relation. Pourquoi c'est le levier : une question demande deux ou trois faits, donc
0,73² ≈ 53 % des questions ont tous leurs faits — c'est le plafond observé du marcheur, qui convertit déjà 78 % de ce que la base permet.
Les agents de ce chantier tournent sur Opus ; attribution des commits : `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
**Le corrigé d'ingestion hors de 2Wiki (décision de l'utilisateur, 26 octobre 2026 au soir)** : seuls 2Wiki (213 258 faits train, 31 120
dev) et MuSiQue (17 946 train, 2 304 dev) ont des faits rattachés à leur texte ; HotpotQA, NQ-open, TriviaQA n'ont que question / réponse,
PopQA et SimpleQuestions des faits sans texte. Décidé : **le jeu d'entraînement V2 des lecteurs = Wikipédia anglais entier aligné sur le
dump Wikidata complet** (un fait Wikidata du sujet entre au corrigé quand son objet est écrit dans une phrase de l'article ; bruit mesuré
par un audit lu, filtré par relation ; partage par article 98/1/1 ; articles des évaluations — dev 2Wiki, dev MuSiQue, validation
HotpotQA, sujets PopQA — exclus du train). La correction à la main sert au test, pas à l'entraînement (1 500 h pour 213 000 faits).
Sorties : `poc/data/jeux/wikidata/`, `poc/data/jeux/wikidata-aligne/` ; PLAN §8 « Le jeu V2 Wikipédia × Wikidata ».
## POINT DE REPRISE — état au 27 octobre 2026, matin

1. **Base canonique** (`poc/data/takalaya/2wiki-contextes.rkyv`, main 6eb11a8 : homonymes §8.8.5, valeurs fausses §8.10, non écrit
   §8.11, métiers §8.14, ingestion 95 §8.15, **lecteur V2 au paragraphe en union avec le lecteur par phrase §8.16**) : écrit juste 28 559
   (91,8 %), faux 586, non écrit 1 739, absent 236 ; juste et lu 26 966 (86,7 %) ; compose 63,9 %. **Score d'ingestion exact (décidé par
   l'utilisateur, cible 95 % : écrit juste / faits que les paragraphes disent ; `poc/mesures/faits_dits.jugements.tsv`, calculé par le
   banc) : dits clairement 96,8 % (28 559 / 29 502), avec partiels 95,9 % (28 559 / 29 778) — CIBLE ATTEINTE.** Banc :
   `poc/data/mesures/banc_extracteur.canonique8.*`. Option `--valeurs-vraies` du banc (§8.13). Témoin V1 :
   `CORTEX_LECTEUR_PARAGRAPHE_DOSSIER=lecteur_paragraphe` ; ancienne canonique gardée en `2wiki-contextes.avant-v2.rkyv`.
2. **Jeux sachables refaits avec le V2** : `dev.sachable.json` 8 947 questions strictes sur 12 576 (71,1 %), souples 10 195 ;
   `train.sachable.json` 138 833 sur 167 454 (82,9 %, optimiste : les lecteurs ont vu train), souples 152 614. Base de train :
   `2wiki-tout.rkyv` (1,4 Go, passe V2 faite).
3. **Ce qui reste sur 2Wiki** : faits dits non écrits (règle absente, rôle faux des lecteurs, fusion, coréférence) ; pollution (ambigu
   1 101, non lu 476, plusieurs valeurs 7 228) surtout par le lecteur par phrase — le retirer de l'union divise la pollution par deux
   mais coûte 570 écrits justes (proposé, non décidé) ; nationalités modernes pour des États anciens.
4. **Hors de 2Wiki** : lecteur V2 F1 0,899 sur le test Wikipédia (26 relations du V1 ; V1 0,686), 0,839 sur ses 100 relations ;
   wikidata-test juste et lu 76,6 % (relations de 2Wiki), relations apprises écrit juste 68,8 % ; **précision lue hors corrigé 70 %
   (28/40), cible 90 % non tenue** (personnage pris pour acteur, nombres coupés à la virgule, lignes de catégories). Jeu V2 :
   `poc/data/jeux/wikidata-aligne/` ; dump `poc/data/jeux/wikidata/` (43,6 Go, à supprimer seulement avec l'accord de l'utilisateur).
   Disque : 1,3 To libres (25 %) depuis la suppression de Static-AV le 27 octobre 2026.
5. **Fait le 27 octobre 2026 (décision de l'utilisateur) : l'interface générative v1** (PLAN §8.6) — modèle encodeur-décodeur de 52,6 M
   entraîné de zéro (`poc/data/modeles/interface_generative.pt`, 15 époques en 65 min, meilleur à l'époque 8) sur 535 379 paires faits →
   phrase du jeu V2 filtrées pour la fidélité (4,5 % des phrases ; 0 ajout sur 50 lues) et 165 708 questions de 2Wiki train écrites par
   gabarit ; chaque phrase relue (mots + lecteur V2), sinon la suivante du faisceau, sinon le gabarit. Test V2 : chrF 92,6, invention
   3,5 % avant relecture → 0,7 % après, gabarit 3,4 % ; 200 questions du dev (compose) : réponse dans la phrase 141 / 141, refus 57 / 59
   quand la trace n'a pas de réponse ; lu 60 + 40 : 2 inventions (un morceau du nom du sujet pris pour un lieu ou un sujet), 3 omissions,
   3 mal écrites. Point d'entrée `poc/intellect/interface_generative.py` (`mettre_en_phrase`), `compose.py --phrase`.
   Essais à la main de l'assistant (27 octobre après-midi) : la relecture laisse passer « Warsaw, France » (fait fabriqué par
   juxtaposition), un nom coupé (« Halaevalu Mataʻaho »), un « Yes » que les faits écrits contredisent ; gabarit de refus agrammatical.
6. **Fait le 27 octobre 2026 au soir (décision de l'utilisateur)** : (a) **les mesures honnêtes** (PLAN §8.17) — 300 « écrit juste » et
   100 « écrit faux » lus : **score d'ingestion symétrique dits clairement 97,3 % [96,0 ; 97,7], avec partiels 95,8 % [94,3 ; 96,3]**
   (l'asymétrique disait 96,8 / 95,9 : les deux biais se compensent) ; brut 91,8 % (28 559 / 31 120), premier chiffre du banc et du
   journal ; vraie précision 93,1 % ; des 100 faux, 27 non dits, 23 même entité sous un autre nom (défaut du banc), 11 preuve de 2Wiki
   fausse. **Lecteur V2 sans filtre : F1 0,729 (P 0,875, R 0,625) au lieu de 0,839** ; des 100 faits retirés par le filtre, 43 dits,
   23 partiels, 34 bruit. Journal : colonne cause (base / banc / mêlé) ; 887 à 1 231 des +3 773 « juste et lu » venaient du banc.
   (b) **L'interface générative v2** (PLAN §8.6.7, `interface_generative.pt` = v2, v1 gardé en `.v1.pt`) : 18 règles de relecture
   (juxtaposition, nom coupé, conclusion contredite → la phrase dit la conclusion des faits et le désaccord avec le répondeur est rendu,
   sans verbe, mot hors des faits, date / agent / métier / sexe / lieu prêtés…), jeu refiltré 527 600 paires, réentraîné (perte dev
   0,1576) ; test : invention avant / après relecture 7,0 / 1,9 %, gabarit 7,0 % ; 173 phrases lues : 0 invention, 0 déformation,
   5 mal écrites, 11 omissions ; éditabilité 48 / 50 lus ; marcheur au gabarit 48,5 % (ses sauts « closest » et rôles bruts).
7. **NOUVELLE DIRECTION, validée par l'utilisateur le 27 octobre 2026 au soir** (`docs/PLAN-AGENT.md`, §8.3 pour ses réponses ;
   `takalaya/V3.md`, validé en entier) : un agent qui converse et, à terme, code dans les calques de takalaya. Trois chantiers lancés
   en sous-agents le 27 au soir :
   (a) **takalaya V3** (Rust, assistant) — calques imbriqués : calque = nœud, portée par dénotation écrite dans un calque, vocabulaire
   par corpus (calque de schéma), règles comme données, rang dans le rôle, clé élargie (rôle d'id > 2²⁴), étendues et rendu, versions
   posées sur un calque ; ordre F6 → F1/F8 → F2/F5 → F3/F4 → F10/F7 → F9/F11 ; `takalaya/roadmap/11-calques-imbriques.md`, D61+.
   **Le nouveau module n'est installé dans le `.venv` de Cortex qu'à un point convenu** (le format d'archive change : toutes les bases à
   reconstruire).
   (b) **le modèle d'interaction minimal** (`poc/intellect/`) — UN modèle pour lire la demande, interroger takalaya par requêtes en
   texte (`<q>…</q>`, résultats `<r>…</r>` écrits par takalaya, jamais appris) et générer la phrase ; remplace marcheur + interface ;
   l'ingestion (lecteur V2, règles) reste à part ; **taille minimale (≤ 50 M), pas de préentraînement long** tant que la conception
   n'est pas prouvée (décision de l'utilisateur) ; témoin d'abord : le marcheur sur `dev.sachable.json`.
   **(b) fait le 27 octobre au soir** (PLAN-AGENT §9, commits ccc335a, 869a9b2, d37c48c) : `requetes.py` (resolve, follow, compare,
   same, duration ; forme `follow #317 director`), 167 078 trajectoires de train exécutées, décodeur 33,4 M (`data/modeles/interaction.pt`
   = v3, trajectoires + dialogues, 33 min). Dev entier : exact 66,2 % (compose + interface v2 63,6 %), exact sur chemin 97,2 %, précision
   89,6 %, refus justifiés 3 152 / injustifiés 129 ; dev.sachable 89,1 % ; éditabilité 98/100 (marcheur 75) ; 100 lues : 60 justes, 27
   refus justifiés, 10 fausses par la base, 0 fausse par le modèle. Sur le test propre du marcheur : 66,2 % contre 72,7 % — écart de la
   POLITIQUE imitée (plafond 66,8 %, refus à l'égalité §8.5.7), pas du réseau. Dialogues à deux tours : second tour exact 51,9 %, sur
   chemin 97,1 %. Ouverts : départage des égalités (décision de l'utilisateur), rôles hors table (parent, generalise, alias), MuSiQue.
   (c) **l'analyseur Python** (Cortex, `ast` + `tokenize`) — aller-retour exact sur `poc/` et `takalaya/code/src/`, 300 questions sur le
   code avec leur corrigé ; écrit vers des opérations neutres en attendant l'API V3.
   ~~L'ingestion de prose attend le passage en calques d'articles (V3 F2).~~ **Retiré le 28 octobre (PLAN-AGENT §8.4)** : les capacités
   de structure de takalaya ne s'appliquent pas au langage naturel (seulement documents, XML, code, dossiers, coffres Obsidian,
   arborescences, commandes Linux) ; la prose reste des faits. **Cible de la première version : le code, en monde B** (le modèle voit les
   nœuds avec leur nom et écrit des opérations dans une version ; takalaya rend le texte par une règle de rendu par type ; le modèle peut
   nommer / renommer) ; les résultats des exécuteurs sont des faits dans la version de la conversation. Anglais ; Python pour le code.
   **(a) fait le 27 octobre au soir** (takalaya 84c14b2 → 9c31440, D61–D73, `roadmap/11-calques-imbriques.md`) : 155 tests verts,
   10 de performance verts, clippy 0, Python 8/8 ; fichiers +12 à +17 %, ingestion +8 à +11 % (clé de 12 octets) ; 11 noms réservés
   ids 56–66 (`dans`, `type`, `importe`, `rang`, `calque`, `alias`, `contient`, `accepte`, `vers`, `unique`, `ordonné`) — Cortex emploie
   déjà `dans`, `contient`, `alias` comme liens comptés (sans collision ; une partie `dans` d'un futur événement serait lue comme un
   ancrage). **Bascule NON faite** : tous les `.rkyv` actuels sont illisibles par le module V3, ids décalés de +11 ; procédure : installer
   `libtakalaya.so` dans le `.venv`, reconstruire `2wiki-contextes` et `2wiki-tout` (renommer l'ancien d'abord), recalculer ce qui garde
   des ids, banc (attendu 28 559) et pytest — seulement quand rien ne lit `poc/data/takalaya/`.
   **(c) fait le 27 octobre au soir** (`poc/code_python/`, PLAN-AGENT §10, commits c764770 → bde414c) : aller-retour 181/181, 0 violation
   du schéma, portée = bytecode sur 104 000 occurrences, 300/300 questions, 100 commits de modifications (`poc/data/jeux/code/`) ; appels
   non résolus 37,8 % (méthodes sur valeur de type inconnu). Ouvert pour le branchement V3 : 47,8 % des nœuds ont la forme d'un autre du
   même calque et fusionneraient par `compound_in` (une seule étendue par nœud) ; `resolve_name` ne saute pas la classe et ne va pas aux
   natifs après le fichier. **Corrigé et branché le 27 au soir** (takalaya 5458e40, c362383 : D74 `occurrence_in`, partie réservée
   `octet` non projetée ; D75 règles `invisible_depuis` / `puis` ; 157 tests ; Cortex d2d3bfd `poc/code_python/vers_v3.py`, V3 chargé
   par son chemin depuis `poc/data/code_python/v3/takalaya.so`, pas par le `.venv`) : 873 682 opérations en 4,8 s, 0 fusion, aller-retour
   181/181 depuis les feuilles, portée 0 désaccord sur 114 339, 300/300 questions, versions FORME_DATE et renommage justes. Ouverts : un
   type et un rôle de même nom (contourné par `rôle:paramètre`), règle `T →contient→ T` refusée par D13, arbre non mis à jour après
   `fold_into` (texte juste, parents périmés). **Suite le 27 au soir** : D76 (la nature fait partie de l'identité d'une entrée de
   schéma : type `paramètre` ≠ rôle `paramètre`) et D78 (après un remplacement, les parents sont reconstruits : l'arbre suit le texte)
   codés, 159 tests ; D77 (exception à D13) annulé. **Décidé par l'utilisateur (27 au soir), à coder** : (1) un type est un calque qui
   contient ses propres règles et valeurs ; (2) une règle est un nœud (composé `règle {sorte, cible, au_plus, au_moins…}` rangé dans le
   calque du type) et non une arête — `fonction` contient `fonction` sans arête réflexive ; (3) `reserved.rs` réduit au noyau que le
   moteur exécute (calques, squelette, sortes de règle), le vocabulaire de la prose (polarité, temps, comparateurs…) passe en données
   dans `schéma:prose`, lu par la nuit et la comparaison à travers le schéma. Exigences : extensible sans Rust (un schéma inconnu du
   code), déterministe (octet pour octet), granulaire (chaque règle a son id, versionnable). Ensuite : discussion sur la polyvalence de
   takalaya (code, génération de paragraphes) ; audit d'optimisation lancé en parallèle.
   **Fait le 28 octobre** (takalaya 3197681, a397151, fd18fb8 ; D79–D86 ; Cortex f1c6f0c) : règle = nœud `règle{sorte, cible, au_moins,
   au_plus, pour}` rangé dans le calque du type ; types et rôles = calques (valeurs propres, rôles propres à un type) ; héritage par
   `est→` (plus proche gagne, même étage → la plus stricte) ; 9 sortes (contient, accepte, ordonné, vers, parmi, invisible_depuis, puis,
   par_tête, office) ; noyau réservé 38 noms (premier mot = id 39) ; la prose (polarité, temps, comparateurs, natures…) en données dans
   `schéma:prose`, créé au premier `event` ; offices (négation, hyperonyme, supérieur, inférieur, axe, mesure) lus par la nuit, `fill`,
   `compare`. 166 tests, prose rejouée identique caractère pour caractère, perf ≤ +7 % (T2.19 +15 % par les aides de test). Python :
   1 550 règles-nœuds, 0 violation, 181/181, 300/300 ; dossier dans fonction refusé. **Bascule Cortex toujours à faire** (`prose()` avant
   `vocabulary_id("polarité")`). Rapports : `docs/recherche/audit-optimisation.md` (goulots : spaCy nom par nom 78 % du banc, tables
   Large jamais gelées 394 µs → 0,5 µs, 5 programmes en `load`, nuit 48 Go, ingestion 12 ouvriers sur 80, Wikipédia ~50 h → ~8–10 h) et
   `docs/recherche/polyvalence-preparation.md`.

8. **Validé le 28 octobre 2026 : `docs/PLAN-REFLEXION.md`** — le modèle d'interaction actuel est un petit LM classique (ne travaille ni
   n'écrit dans un calque, contexte = fenêtre de 640 jetons, une seule base, boucle sur un rail, aucune récursion) ; cible : la réflexion
   a lieu DANS takalaya (tâche = calque, essai = version, résultat = fait, sous-problème = sous-calque ; le réseau pilote). Quatre plans
   dans l'ordre : (1) optimisation maximale puis bascule V3 unique, (2) plusieurs calques (conversation, tâche, provenance, requêtes
   génériques), (3) réflexion récursive (sous-tâches, essayer / rembobiner, tests en faits), (4) modèle sur mesure (nœud = pointeur,
   actions permises données par les règles-nœuds, taille mesurée). Égalités du modèle : monde B (départage par la nature seulement).
   Agents en cours le 28 octobre : optimisation Python, modèle (décodage + égalités), chantier du code monde B (étapes 1–4).

9. **Nuit du 27 au 28 octobre** (rapports complets : `docs/rapports-agents/2026-10-28-*.md`) : modèle d'interaction — décodage
   228,8 s → 39,2 s (12 574 / 12 576 identiques), entraînement ×1,52 à ×1,63 (1 984 → 1 435 s), égalités en monde B (nature affichée
   dans `follow`, règle stricte) : dev exact 66,9 % (v3 66,2 %), `interaction.pt` = monde B, v3 gardé en `.v3.pt` ; chantier du code
   étapes 1–4 (D87–D91 rendu par gabarit ; 186/186 même arbre ast ; CommitPackFT 34 731 / 35 094 rejoués) ; second audit (13 goulots :
   `Mot` gelé 92 % de la relecture des parts, NUMA +27 à +34 %, jemalloc, lots du lecteur V2 à 7 000 jetons ; puissance de la carte
   inutile). Décisions en attente de l'utilisateur : style des gabarits (ast.unparse ou PEP 8), lots du lecteur V2, dépendances et
   réglages système (`docs/rapports-agents/2026-10-28-reglages-systeme-a-faire.md`).

10. **BASCULE V3 FAITE le 28 octobre 2026 à 06 h 36** (`docs/rapports-agents/2026-10-28-plan1-bascule-v3.md`) : le `.venv` charge
   takalaya V3 (`--profile dist`, allocateur système ; l'ancien gardé en `site-packages/takalaya.so.avant-v3` et
   `poc/data/v3/module-ancien/`) ; `2wiki-contextes.rkyv` / `2wiki-tout.rkyv` sont V3 (anciennes en `*.avant-v3.*`, 36 renommages dans
   `poc/data/v3/echange.journal`) ; banc 28 559 identique fait par fait, `compose` et trajectoires identiques au renommage d'ids près
   (+49 à +51) ; `interaction.pt` réentraîné sur V3 : dev exact 67,0 %, éditabilité 99/100 (ancien : `interaction.avant-v3.pt`) ;
   `poc/cortex/transition_v3.py` (closests(n, k), sources_all(n, limite), prose()) ; écriture par lots plus lente (événements à
   ~6,5 µs dans takalaya), donc derrière `CORTEX_ECRITURE_PAR_LOTS=1`. Illisibles par V3 : les autres `.rkyv` (variantes, wikipedia-p*,
   simple ; `musique-dev` et `wikidata-test` à reconstruire). Ensuite lancés : plan 2 (calques de conversation et de tâche, requêtes
   génériques), coût d'écriture d'un événement dans takalaya.
   **Module du `.venv` mis à jour** : 8792818 (09 h 57), 51bc74f (10 h 21), puis **5c0eeda (12 h 38, par l'assistant)** — D132 tables
   sauvées triées (load → save = mêmes octets), D133–D136 ; anciens gardés en `site-packages/takalaya.so.<commit>` ; après échange :
   pytest 591 verts, banc 28 559, `2wiki-contextes` rechargée puis resauvée identique. Écrivain de l'ingestion en lots nommés
   (`write_batch`) par défaut (`CORTEX_ECRITURE=un_a_un` pour le témoin) ; ingestion à un processus = parallèle = canonique.

11. **1er novembre 2026 — le pilote sur les vrais commits** (`docs/rapports-agents/2026-11-01-pilote-commits.md`, PLAN-REFLEXION §17,
   PLAN-AGENT §11.13, commits 7f70e27 → 507ce76 ; `poc/pilote/code_commits*.py`, `code_demande.py`, `code_texte.py`) : la demande
   (mots du message de commit) est pointable dans l'état ; la tête texte écrit un morceau à la fois (pointé ou jeton d'un alphabet de 676,
   masqué par ce que takalaya accepte). Protocole partagé avec le témoin : `poc/data/jeux/code/partage-commits-20261101.json` (50 dev /
   50 test Cortex, 42 avec tests) + CommitPackFT (660 dev / 1 750 test). **Résultat : 0 pytest vert sur 79 et 0 arbre identique sur 100
   commits de Cortex (plafond « vrais textes posés » 24 / 42 et 30 / 42) ; sur CommitPackFT, 3 commits réels non triviaux réussis sur
   2 410 fichiers (littéraux de `setup.py` donnés par le message) ; bon endroit 90 %, fichier changé et compilant 80–88 %, 0 action hors
   masque ; imitation 54,2 % (0,45 M) / 60,3 % (2,2 M) d'actions justes, morceau de texte libre 19 / 28 %.** Cause : 60 % des valeurs
   neuves d'un commit ne sont ni dans le message ni dans le fichier d'avant ; l'écriture lettre à lettre est le maillon faible. Défauts
   trouvés : « arbre identique » compte les commits de commentaires (ne rien changer : 18 / 665 et 55 / 1 755) ; le contrôle
   `appliquer_commit` de la réflexion fuit la cible (octet du premier écart) ; `CLES_DE_PORTEE` sans `déplacer`.
   **Le témoin sans takalaya** (`docs/rapports-agents/2026-11-01-temoin-sans-takalaya.md`, commit 9e7d0dd, `poc/temoin/`, 17 tests) : un
   petit modèle de langue ordinaire (0,41 / 2,1 / 33,6 M, entraîné de zéro sur CommitPackFT) lit le message et le fichier d'avant, écrit
   des éditions « lignes d'avant → lignes d'après » par morceau de 512 jetons ; même juge, même partage que le pilote. **Résultat : 0 / 42
   + 0 / 42 pytest et 0 commit à arbre identique sur Cortex pour les trois tailles (comme « ne rien changer ») ; CommitPackFT texte identique
   6 / 14 / 13 sur 1 723 (numéros de version dictés par le message), arbre identique 34–41 contre 53 pour « ne rien changer ».** Le témoin
   casse plus qu'il ne corrige (plus de la moitié des fichiers touchés ne compilent plus, 6 000 à 13 000 jetons écrits par fichier) ; la
   taille n'aide pas (le 33,6 M apprend le train par cœur dès la 5ᵉ époque). **Sur les 100 commits de Cortex, aucun système ne réussit :
   cette mesure ne sépare pas takalaya du texte.** Suite lancée le 1er novembre à 15 h 50 : le témoin texte sur les tâches fabriquées du
   plan 3 (où le pilote réussit 325 / 367) et sur les commits les plus simples.
   **Témoin sur les tâches fabriquées, fait (1er novembre, `2026-11-01-temoin-taches-fabriquees.md`, PLAN-REFLEXION §18, commits 21d046d →
   fefc2bf, `poc/temoin/taches.py`, `mesurer_taches.py`, 20 tests) : à taille égale (0,41 M) le pilote réussit 325 / 367 tâches du jeu v2
   (dev 173 + test 194, familles paramètre, renommage, remplacement, faute, nom mort, ordre) et le témoin 31 — exactement « ne rien
   changer » (les 31 noms vivants de nom mort) ; le meilleur témoin (2,1 M, 40 époques) 51, puis 41 à 100 époques ; hors nom mort :
   pilote 294 / 336, témoin 20. Le témoin reçoit la liste des fichiers touchés (favorisé) ; sa réussite chute avec le nombre d'endroits à
   changer (paramètre : 4 / 15 à N = 1, 0 / 23 à N ≥ 8 ; pilote 110 / 110) ; il ne refait que 40 de ses 120 tâches de train (pilote
   915 / 973). Commits simples (valeurs neuves toutes dans le message ou le fichier) de CommitPackFT test, 310 fichiers : témoin 2,1 M 3,
   pilote 0 — bruit. PREMIÈRE MESURE QUI SÉPARE : takalaya gagne nettement quand le but est donné et qu'il faut trouver tous les
   endroits ; sur les vrais commits, rien ne sépare encore.**
   **`docs/PLAN-INTELLIGENCE.md` (proposé le 1er novembre, 16 h, sur demande de l'utilisateur : isoler ce qui rend les grands modèles
   aptes à coder et le transposer dans takalaya à petite taille)** : sept ingrédients (connaissance des bibliothèques → calques de code ;
   contexte long → calque de travail ; génération par la grammaire → créer un nœud du type accepté par la règle-nœud, trous remplis par
   pointage et copie de forme ; hypothèse / tests / retour → K versions, tests en faits, démonstrations de mutation-réparation ;
   valeurs d'exécution en faits ; demande → famille + clés + tests comme spécification ; préentraînement → remplissage de trous au
   niveau des nœuds) ; taille 5 à 30 M à mesurer ; pas M1, M2 (faits), **P1 à P5 validés par l'utilisateur le 1er novembre à 17 h** (avec sa
   conversation sur la mécanique des grands modèles, retenue en §6 : brouillon externe = calque de tâche, action `noter` ; renforcement
   vérifiable seulement là où il y a de la marge ; boucle tester / lire l'erreur / corriger). **Lancés à 17 h : P1 génération typée
   (Fable, `poc/pilote/`), P2 base de connaissance de code (Opus, `poc/connaissance/`, bases `code-*.rkyv`), P4 volet environnement
   (Opus, `poc/reflexion/`, jeu `reflexion-v3`) ; P3 attend P2, P5 attend P1 et P4.** Rapports : `2026-11-01-plan-intelligence-p*.md`.
   **P2 fait (21 h, `2026-11-01-plan-intelligence-p2-connaissance.md`, commits 02110de → 49199a8, `poc/connaissance/`, 7 tests)** : 7 bases
   `poc/data/takalaya/code-{stdlib,tiers-1..4,commitpackft,cortex}.rkyv` (7,9 Go, 22 M d'ids ; stdlib 549 fichiers + 110 talons de
   modules C ; 131 paquets tiers sur 140, 104 téléchargés dans `poc/data/corpus/paquets/`, 5,27 M lignes ingérées ; CommitPackFT
   35 581 fichiers d'avant ; déterministe octet pour octet) avec index `code-*.index/` (formes, mots, `fichiers.json` = côté du partage) ;
   `recherche.py` : `resoudre_import` 0,026 ms (22 / 22), `chercher` 0,19 ms, `formes_proches` 2,4 ms médiane (384 / 406 ont une forme
   proche). **M1 après P2 : 81,3 % dev (ancrée 77,0), 83,0 % test (78,9), 79,2 % Cortex (76,2) : +1 à 2 points seulement** — les noms
   encore irréductibles sont surtout des modules du dépôt du commit, absents de CommitPackFT (cloner les 1 342 dépôts dev / test), et des
   attributs d'objets de type inconnu. Le 90,9 % sur Cortex avec la base Cortex n'est pas un résultat (fuite). **Lancés à 21 h : P3
   données (Opus, `poc/trous/`, 1 M de trous côté train) et un agent takalaya (Fable, D137–D141 : lectures de calque sur `Archive(s)`,
   index des formes, `search_words`, ordre de `parts()`, `in_calque` ; module NON installé dans le `.venv` avant un point convenu).**
   **P3 données fait (21 h 50, `2026-11-01-plan-intelligence-p3-donnees.md`, commits 9f051bc, d5db110, `poc/trous/`, 6 tests)** : un trou = un
   sous-arbre retiré du corps d'une fonction du corpus (sortes appel, condition, boucle, affectation, argument, retour, expression ; 1 à
   12 nœuds), cible typée nœud par nœud avec l'origine de chaque feuille (portée, import, copie, littéral, nom nouveau, irréductible) ;
   **1 023 500 trous en 268 s (444 700 au rang ≤ 3 : le corpus n'a que 148 540 fonctions d'au moins 3 instructions)**, 236 Mo, graine
   20261101, déterministe ; contrôle octet pour octet 10 000 / 10 000 contre les bases ; sources côté train seulement (Cortex et dev / test
   CommitPackFT exclus, aussi comme sources de copie) ; partage 98 / 1 / 1 par fichier : train 1 014 046, dev 4 466, test 4 988, 0 fuite.
   **Borne (trous reconstructibles sans lettre libre) 94,8 % ; copie ancrée 89,9 % ; sans copie 62,1 %** ; CommitPackFT 85,8 %, stdlib et
   tiers 95,8 à 97,4 % ; irréductible = 70 % chaînes neuves. Lecteur `JeuDeTrous` 10 200 trous / s avec état (texte à trou, site, portée,
   candidats) ; ids `pointé` globaux `base << 40 | id`. **P3-b (entraînement 2 / 8 / 30 M) attend le format d'actions de P1.**
   **takalaya D137–D146 faits (1er novembre, 22 h ; takalaya f4f5566, f683905 ; rapport `2026-11-01-takalaya-lectures-archive.md` ;
   208 tests, clippy 0, Python 17 / 17 ; format `.rkyv` inchangé, toutes les bases lisibles)** : D137 `Archives` porte les lectures de
   calque (entrées de schéma traduites par le nom entre bases, `localize_entry`) ; D138 la forme (`form_key`, `form_leaves`, `FormIndex`
   sauvé à côté de la base, 24 octets / composé ; stdlib 797 859 composés en 656 ms, `nodes_of_form` 2 µs) ; D139 `search_words` (331 ms
   la première fois puis 1,7 ms) ; D140 `parts_ordered` ; D141 `in_calque_many` ; D142 `visible_names(from, excluded)` et
   `version_visible_names` (267 noms en 136 µs) ; D143 partiel : **P1 doit appeler `version_denote_in_calque` après la création d'un
   `nom_importé`** (office réservé `office_nom` au prochain changement de format) ; D144 `nodes_at` (1,3 µs) ; D145 versions sur une
   `Archive` : estimé une journée, NON codé (à décider) ; D146 exclusion d'un sous-arbre. **Module NON installé** : `.so` dans
   `takalaya/code/target/dist/libtakalaya.so` ; installation (ancien → `takalaya.so.5c0eeda`) quand plus rien ne lit `poc/data/takalaya/`,
   puis pytest 591, banc 28 559, `2wiki-contextes` resauvée identique (sha256 `77cdb015e7a6bc63`, déjà vérifié avec ce `.so`).
   **P1 génération typée fait (1er novembre, 22 h 40 ; `2026-11-01-plan-intelligence-p1-generation-typee.md`, PLAN-REFLEXION §19, commits
   91430ab → 7ea2b36 ; `poc/pilote/code_typee.py` neuf, `ConstructeurTypee` ; 45 tests `-k pilote`)** : à la décision « valeur », candidats
   par origine (portée, neuf, fichier, bibliothèque par `dir(module)`, mot du message, corpus derrière le trait `corpus`), puis ⟨éditer⟩ un
   littéral, puis ⟨texte⟩ / ⟨prose⟩ ; correctifs `precedent` et `masque` reportés dans `code_boucle` / `code_etat` (équivalence vérifiée :
   320 = 320, 0 trajectoire différente ; `code_correcteur boucle` n'est plus nécessaire). **Chiffres** : pas de texte convertis en pointage
   ou édition 36,4 % (cible 80 ; copie de forme non branchable à une valeur non encore écrite, nom nouveau = texte par définition,
   références créées avant leur définition dans les opérations de référence) ; imitation CommitPackFT : morceau libre 19,1 → 26,4 %
   (0,45 M), 28,0 → 34,7 % (2,2 M) ; tâches fabriquées 0,41 M imitation seule 320 / 367 (avant 311 ; corrections + RL non refaits) ;
   **Cortex 100 commits : toujours 0 pytest, 0 arbre identique**, mais faible 85 % (54 avant), bon endroit 88–94 % (60–74), pas 69 (182),
   **4,9 ms par pas (28,3)** ; CommitPackFT non trivial 7 / 1 928 (2,2 M ; 2 / 2 410 avant), littéraux dictés par le message. Lecture : la
   génération typée tient là où la valeur existe de visible ; ce qui manque est la composition (ordre des opérations, type des objets,
   noms et chaînes neuves, copie de forme → P3 / F4).
   **`docs/PLAN-FUSION.md` (proposé le 1er novembre à 22 h, après le constat de l'utilisateur : couplage réseau ↔ takalaya trop faible)** :
   l'unité d'échange devient le nœud et son vecteur (vecteur de base = attribut du nœud dans un fichier `<base>.rkyv.vecteurs` lu en
   mmap ; vecteur d'activation dans la version de la tâche), voisinage par lots, réseau = propagation sur le graphe réel (k tours,
   attention par rôle), sortie = écriture, rien recalculé entre deux pas ; paramètres du réseau indépendants de la taille de la base
   (0,5 à 5 M) ; pas F0 à F6. **F1 takalaya fait (23 h 05 ; takalaya 79d5a03 → f4f0983, D147–D149, 214 tests, Python 19 / 19 ;
   `2026-11-01-plan-fusion-f1-takalaya.md`)** : D147 vecteurs (1 M × 128 : save 256 ms, 256 Mo ; ouverture 29 µs ; 2 000 vecteurs
   71 µs), D148 `neighbors` / `neighbors_packed` (2 000 composés 0,35 ms ; 2 000 fonctions riches avec entrantes 7,5 ms), D149 versions
   sur une `Archive` (`open_version` 208 ns, `version_occurrence_in` 192 µs, `version_operations` à rejouer à la place de `fold_into`).
   **MODULE INSTALLÉ dans le `.venv` le 1er novembre à 23 h 10** (ancien en `site-packages/takalaya.so.5c0eeda` ; remplacement atomique
   par `mv`, les processus déjà lancés gardent l'ancien) ; `2wiki-contextes` resauvée identique (`77cdb015e7a6bc63`) ; banc 28 559 identique ; pytest 582 verts (le seul rouge,
   `test_reflexion_p4::test_faits_d_erreur_sur_un_test_rouge`, est le travail en cours de P4, signalé). **F0 + F2 lancés à 22 h 50 (Fable, `poc/pilote/code_graphe.py`)** : ablation des traits, puis encodeur par propagation.
   **P4 environnement fait (2 novembre, 00 h 50 ; `2026-11-01-plan-intelligence-p4-environnement.md`, PLAN-REFLEXION §20, PLAN-INTELLIGENCE §4 P4,
   commits fc4168d → 1eaf162, 427855b ; `poc/reflexion/`, jeu `poc/data/jeux/reflexion-v3/` : 4 327 tâches, 158 030 pas, 3 h 50 à 8 ouvriers ;
   27 tests `-k reflexion` verts)** : (1) action `noter <hypothèse|étape|valeur_retenue|à_vérifier> <#n|$k|-> <valeur>` → fait `note{sorte, cible,
   valeur}` dans la version de la tâche, jamais rembobiné, section NOTES de la fenêtre ; solveur 330 / 368 au v2 et au v3 (mêmes tâches), 1 797 /
   1 797 trajectoires identiques au v2 une fois les `noter` retirés, 1,94 note par tâche (faute 3,82), 1,05 ms le pas ; (2) trace d'un test rouge en
   faits par un greffon pytest (`erreur_de_test` avec `cible` et `site` pointant la base, `cadre_d_erreur` ≤ 8, `valeur_locale` ≤ 20) : 9 313 /
   9 814 `lancer_tests` rouges tracés ; **la ligne fautive est dans les faits pour 999 / 2 400 réparations (41,6 %)** : 89 % quand la mutation lève
   une exception, 0,3 % pour une condition niée (seul le test est dans la trace) ; pytest du greffon 730 ms médiane ; (3) famille `réparation` : six
   mutations prouvées par `ast` sur 946 fonctions atteintes par un test rapide, 3 998 candidates, **2 400 détectées (60,0 %)**, solveur **2 383 /
   2 400 (99,3 %)**, 21,2 s la tâche (analyse de la base mutée) ; (4) `essais(env, joueurs)` : K versions (sous-calque `essai:i`, fait « fait |
   échec », premier vert gardé) ; ouvrir 0,1–0,2 ms, jeter 0,01 ms, tester 1,3–15,5 s (≈ 10 ms par empreinte) ; (5) défauts corrigés : `déplacer`
   11ᵉ verbe (tâches de commit) → Cortex 100 / 100 commits complets ; `appliquer_commit` ne rend que réussi / échoué ; `IndexError` = borne de 80 pas
   à la racine → `env.borne(cadre)` (80 sous-tâche, 1 500 racine) ; solveur guidé des 100 commits : exceptions 79 → 0, **pytest verts 17 → 34 sur
   84 (plafond 54)**, arbres identiques 243 / 324 → 281 / 331 ; 45 fichiers dépassent encore 1 500 pas. Le test rouge de la suite complète venait
   de deux projets de test au même dossier temporaire (cache pytest ; corrigé 427855b). Interface pour le pilote : `SORTES_DU_PILOTE_V3` (21 + `noter`
   + `op:déplacer`), `TYPES_VISIBLES` (`note`, `erreur_de_test`, `cadre_d_erreur`, `valeur_locale`), `env.notes`, `env.erreurs_du_cadre`, but
   `réparer`, joueur `solveurs.joueur_de_correction`. À takalaya : version posée sur la tête d'une autre (un essai ne voit pas les notes de la
   tâche), partie de fait qui suit la vie de sa cible après rembobinage ; D137–D149 non branchés (`Archive.open_version` éviterait de réanalyser
   `poc/` à chaque tâche mutée : 15–20 s, la moitié de la génération). **F3 (erreurs et notes propagées) n'attend plus que F2.**
   **F0 + F2 faits en partie (2 novembre, 01 h 20, arrêt propre pour redémarrage de la machine ; `2026-11-01-plan-fusion-f0-f2-propagation.md`,
   PLAN-FUSION §4, PLAN-REFLEXION §21, commits 58d1d9a → 72a008e ; `poc/pilote/code_graphe.py` neuf, 5 tests ; 50 tests `-k pilote` verts)** :
   **F0 l'ablation** sur les 367 tâches fabriquées (pilote 0,41 M typé, imitation seule) : (a) tel quel 320 ; (b) sans les traits à la main 300
   (faute 43 → 33, ordre 9 → 5) ; (c) sans les noms 299 (faute 30, ordre 3) — les traits portent 20 tâches, toutes dans la faute et l'ordre.
   **F2 l'encodeur par propagation** (calque de travail = voisinage réel de takalaya, 99 nœuds / 390 arêtes par pas en médiane, 3 tours, attention
   par rôle, aucun trait écrit à la main) : g04m 0,49 M 305 (10 époques) → 312 (20 époques, imitation 99,71 %) ; **g2m 2,18 M : 321 / 367
   (faute 45 / 82 = le solveur, remplacement 33 / 33, ordre 6 / 15), au-dessus du pilote à traits (320) ; cible 325 manquée de 4** ; 0 action hors
   du masque. **Coût du pas 10,5 ms en numpy** (état du pilote 3,3 = construction Python du calque, réseau 5,4, fenêtre 1,2 ; 20–23 ms en torch
   sous charge) contre 4,9 de référence : **cible ≤ 6 ms non tenue**. La propagation incrémentale recalcule 97 % des nœuds (la fenêtre change de
   nœud à chaque `lire`) et coûte plus que la complète (10,4 vs 7,1 ms) → complète par défaut. `neighbors_packed` (D148) : lectures 80× plus
   rapides (29 µs vs 2 320) mais pas de gain au total (le coût est côté Python) ; D147 `vectors_*` non branché. Courbe k à l'imitation seulement
   (k = 1 / 2 / 3 / 5 : 99,19 / 98,86 / 99,35 / 99,25 %, bruit). **NON FAIT (reprise après redémarrage, commandes exactes au rapport §4
   point 0)** : les 100 commits de Cortex et CommitPackFT avec le pilote à graphe (code prêt : `EtatDemandeGraphe`,
   `code_commits_demonstrations --graphe`), la courbe k en boucle fermée, les 84 tâches du train perdues (rôle de parent sans nom, corrigé,
   démonstrations non refaites), corrections + renforcement sur le graphe. À takalaya : `node_lines(ids)` (type, rôle, rang, profondeur, comptes,
   nom en un appel : premier coût du pas) ; arête « même nom » par `resolve_name` / `search_words` pour l'ordre des arguments. **Suite prévue (en
   pause, décision de l'utilisateur, 2 novembre 01 h 15) : reprise des commits F2, puis F3 (notes et erreurs de P4 propagées, jeu `reflexion-v3`)
   et F4 (choix de la copie sur les trous).** **Reprise le 2 novembre à 01 h 30 (« tu peux redémarrer le travail ») : trois agents Fable
   en parallèle, 6 ouvriers chacun — suite de F2 (commits réels au pilote à graphe, courbe k ; `2026-11-02-plan-fusion-f2-commits.md`), F3
   (`2026-11-02-plan-fusion-f3-erreurs-notes.md`), F4 (`2026-11-02-plan-fusion-f4-copie-trous.md`).**
   **F4 fait (2 novembre, 03 h 15 ; `2026-11-02-plan-fusion-f4-copie-trous.md`, PLAN-FUSION §4 F4 ✅, PLAN-REFLEXION §23 ; commits 4fe6dd8 →
   9ade83e ; `poc/pilote/code_trous.py`, `code_trous_reseau.py`, `code_trous_mesurer.py`, 4 tests ; démonstrations `poc/data/jeux/pilote/trous-graphe/`
   7,8 Go sur 99 978 trous de train / 239 736 pas ; modèles `pilote-trous-{g04m,g2m}.pt`)** : un trou = trois pas du pilote à graphe (squelette sous
   le masque du schéma, feuilles par pointage, candidats de copie comme nœuds avec arêtes `copie:fichier|dépôt|corpus`, calque 320 nœuds / 355
   arêtes en médiane, ≤ 24 candidats). **Plafond des candidats sans réseau : dev 79,0 %, test 77,4 % (borne P3 94,9 / 95,1 ; règle « premier
   candidat » 74,6 / 70,8)** : l'écart à la borne est dans l'ENSEMBLE des candidats (copie non ancrée, chaînes d'attributs, méthodes des natifs),
   la marge laissée au choix appris est de 4 à 7 points. **Boucle fermée g2m 1,95 M : arbre identique dev 24,2 % / test 20,4 %** ; sans lettre
   libre 25,5 / 21,4 (témoin sans copie 24,8 / 20,0 ; témoin règle 25,7 / 21,2) ; au squelette du corrigé (choix des feuilles seul) 38,3 / 32,4
   (sans copie 35,7 / 28,8 ; **règle 39,2 / 33,8**) ; g04m 21,5 / 17,2. Feuilles justes par origine (g2m dev, squelette du corrigé) : portée 62,6 %
   (plafond 97,2), **copie 24,0 % (règle 32,3, sans copie 14,4, plafond 69,5)**, import 19,2 (plafond 73,6), nom nouveau 55,9. Imitation 8 époques :
   g2m décisions justes 86,3 %, pas justes 50,0 ; écart train / dev +2,8 / +5,5 (g04m +0,8 / +1,2) : pas de mémorisation, courbes encore montantes.
   **Lecture : la copie dans le calque apporte +2,6 à +3,6 points de trous, mais le choix appris ne bat pas la règle du premier candidat (−0,9
   point) ; le maillon faible est le squelette deviné (43 % justes, ≤ 8 % dès 7 nœuds) et QUELLE définition visible va à une feuille (62,6 % pour
   un plafond de 97) — sous-déterminé par le contexte, ce que la borne de P3 ne mesure pas.** Par sorte (squelette juste g2m dev) : expression
   68,2, argument 63,6, retour 37,0, condition 28,6, appel 26,6, affectation 25,1, boucle 11,1. Coût : 6 ms la construction, 134 ms le trou en
   boucle fermée (g2m, processeur), 355 s l'époque. Non fait : 500 000 trous (condition « bat nettement les témoins » non remplie), ⟨éditer⟩ de
   littéral (compté texte), copie non ancrée classée par fréquence, `EtatGraphe` de F2 non réutilisé (lié à l'environnement de la réflexion).
   À takalaya : valeur la plus fréquente à chaque place d'une forme, `node_lines(ids)`, `visible_names` avec membres de classe et paramètres,
   borne par nœud sur les entrantes de `neighbors_packed` (14 M d'arêtes pour 60 trous sur un natif). Incident : 6 ouvriers à 8,3 Go (listes de
   candidats), arrêté par pid, corrigé par tranches de 256 trous.
   **F2 fin, le pilote à graphe sur les vrais commits (2 novembre, 06 h 35 ; `2026-11-02-plan-fusion-f2-commits.md`, PLAN-FUSION §4 F2 état final,
   PLAN-REFLEXION §21.5–21.6 ; commits e98ad1b → bfd4e32, aucun fichier de code ; 57 tests `-k pilote` verts ; modèles
   `pilote-commits-graphe-{g04m,g2m}.pt`)** : démonstrations `commits-graphe` identiques aux typées (7 928 tâches, 212 368 pas : le graphe change
   l'état, pas les actions) ; imitation dev CommitPackFT g04m 57,3 % (typé 55,0), g2m 62,4 % (typé 59,9), texte libre égal. **Vrais commits : NON,
   le pilote à graphe ne fait pas mieux** — Cortex 0 pytest / 84 et 0 arbre identique / 100 aux deux tailles (comme les typés) ; conduite moins
   bonne à taille égale : faible 62,8 · 66,0 % (typé 85,5 · 81,1), bon endroit 65,1 · 69,2 % (88,4 · 89,9), g2m 74,4 · 78,0 / 64,0 · 57,9 ;
   actions refusées 259 (g04m) et 1 449 (g2m) contre 1 et 0 ; fichiers rendus = avant 101 / 331 (typé 30) ; pas 12,9 et 20,3 ms (4,9 et 10,3).
   CommitPackFT (≤ 40 opérations) : non triviaux g04m 0 · 0 (typé 0 · 1), g2m 2 · 2 (typé 3 · 4 ; numéros de version dictés par le message) ;
   bon endroit égal (85–88 %). **Où ça casse** : (1) boucles d'actions que la liste à traits ne produit pas — `délier` une à une les instructions
   (40 990 contre 1 339 ; 115 fichiers Cortex sur 331), `créer` le même nœud jusqu'à la borne de 80 pas puis `rembobiner` (743 des 834 fichiers
   inchangés), `lire` sans écrire (531 955 au g2m) : après chaque action l'état ressemble à l'état d'avant et le réseau rechoisit la même sorte ;
   (2) la valeur recopiée est celle déjà en place (89 fichiers ; trait `valeur_actuelle` absent, la propagation ne compare pas les jetons) ;
   (3) le masque offre des actions hors de la sous-tâche (`délier` hors du sous-arbre de la version 1 511 refus ; `lier` à `au_plus` 774) ;
   (4) le bon frère à lire (`install_requires` au lieu de `version`) : le g2m l'apparie, pas le g04m ; (5) 60 % des valeurs neuves hors message et
   fichier, inchangé. **Courbe k en boucle fermée (g04m 10 époques, 367 tâches)** : k = 1 303 (ordre 1 / 15), k = 2 305, k = 3 305, k = 5 314
   (faute 42, remplacement 31) ; gain sûr = ordre + remplacement entre k = 1 et k ≥ 2 ; k = 5 reste sous g2m k = 3 (321). Les 84 tâches du train
   retrouvées : imitation 99,82 %, **boucle 312 inchangée**. À takalaya : jointure « même texte / même nom » rendue comme arête (`search_words` /
   `form_key`), sous-arbre de la version comme filtre de `neighbors`, `node_lines(ids)` (construction du calque = 47–56 % du pas). Non fait :
   corrections + renforcement sur le graphe, g2m 20 époques, correction des boucles d'actions et des deux trous de masque ; `code_entrainer.py`
   sans `--familles` ne garde que paramètre / renommage / remplacement (signalé §7.7).
   **takalaya D150–D154 faits (2 novembre, 07 h 30 ; takalaya 691670d, 626abd0, 63e1c3e ; Cortex 4f1873f ; `2026-11-02-takalaya-lectures-calque.md`,
   SPECS partie 26, roadmap pas 24, PLAN-FUSION §5 ; 219 tests Rust, clippy 0, Python 20 / 20 ; format `.rkyv` inchangé)** : D150 `node_lines(nodes,
   structure_roles, attribute_roles, name_roles, depth_type, version)` → trois `bytes` uint32 (14 colonnes par nœud : id, type, drapeaux, parent,
   rôle, rang, profondeur, calque, parties, degré entrant, nœud du nom, fichier, début, fin ; attributs (rôle, valeur) ; offsets) + `names(nodes)` :
   2 000 composés 1,67 ms en Rust, **1,15 ms depuis Python (cible < 1 ms non tenue, mesurée sous charge)** ; D151 `name_keys`, `same_name_edges(_packed)`
   (500 × 500 : 265 µs), `nodes_with_name(text, within)` (« version » 359 nœuds en 6 µs) ; D152 `neighbors(_packed)(…, within=racine)` et
   `version_neighbors` (12 fonctions filtrées par leur fichier 6,5 µs ; cas défavorable 2 000 fonctions / un fichier 9,0 ms) ; D153
   `incoming_limit` par nœud + `incoming_counts` (`NoneType` 10 540 entrantes → 16 en 1,3 µs) ; D154 `form_place_values(index, key, place,
   fixed_roles, k)` (2 000 composés 0,83 ms). Rétrocompatible. **Module dist construit (`takalaya/code/target/dist/libtakalaya.so`, sha256
   0df8ab27…) INSTALLÉ dans le `.venv` le 2 novembre à 08 h 55** (ancien gardé en `site-packages/takalaya.so.f4f0983`, `mv` atomique ; après
   échange : pytest 677 verts / 11 sautés, banc 28 559 identique, 97,3 % / 95,8 % symétrique). Côté Cortex à brancher : `VoisinageTakalaya` / `ligne_de_noeud` sur `node_lines` + `names`, `code_trous._lire` sur
   `incoming_limit`, l'arête « même nom » dans `_etendre`.
   **F3 fait, les erreurs et les notes propagées (2 novembre, 08 h 50 ; `2026-11-02-plan-fusion-f3-erreurs-notes.md`, PLAN-FUSION §4 F3,
   PLAN-REFLEXION §22 ; commits dfe1e58 → 4766407 ; `poc/pilote/code_graphe_erreurs.py` neuf, 3 tests ; `-k "pilote or reflexion"` 82 verts ;
   jeu `poc/data/jeux/pilote/code-v3-graphe/` 4,3 Go, modèles `pilote-code-v3graphe-{g04m,g2m,g2m-sansfaits}.pt`)** : chaque fait de P4 (`note`,
   `erreur_de_test`, `cadre_d_erreur`, `valeur_locale`) est un nœud du calque de travail avec une ligne typée et des arêtes nommées (`cible`, `site`,
   `cadre#k`, `locale#k`, but → `note#k` / `erreur#k`) ; le pilote écrit `noter` (2 notes par tâche, comme le solveur). Démonstrations 120 801 pas
   (2 297 exclus), imitation g04m 96,9 %, g2m 97,5 %. **Boucle fermée g2m (2,29 M) : faute 44 / 82 (F2 45 ; CIBLE 60 NON ATTEINTE), les 367 → 314
   (F2 321 ; ordre 0 / 15 : dès qu'une erreur est dans le calque le pilote joue la forme de la réparation, 21 211 pas de réparation contre 1 866
   d'ordre au train), réparation 154 / 673 (22,9 % ; dev 80 / 316, test 74 / 357 ; solveur 99,3 %) ; g04m 36 / 82, 311, 124 / 673.** Par mutation
   : condition niée 40 / 105, comparaison 35 / 94, renvoi 14 / 63, booléen 15 / 76, argument supprimé 50 / 268, constante 0 / 67 (il écrit la
   valeur actuelle) ; la ligne fautive dans les faits ne change rien (19,4 % avec, 25,7 % sans). Ablation (mêmes démonstrations, aucune arête vers
   un fait) : 42 / 82 et 143 / 673 (−2, −11 : dans le bruit d'une graine), mais 43 « rendu fait » à tort contre 16 — l'arête but → erreur porte
   « ce cadre a encore une erreur », pas la valeur à écrire. **Pourquoi 23 %** : 93 % des échecs sont UN essai (les démonstrations du solveur
   n'ont qu'un essai, il connaît la mutation) ; la valeur à écrire n'est pas dans le code, la trace ne la porte qu'en valeur locale ; la trace
   d'une faute fabriquée s'arrête au `assert` du test ; une note juste n'est pas relue (`texte=1` noté, `texte=3` écrit). Coût du pas 8,9 ms
   médiane (état 4,6, réseau 3,2, fenêtre 1,3 ; p95 250 ms sous charge sur les fenêtres de 400–500 nœuds). Non fait : démonstrations à notes
   refaites avec `valeurs_de_note` corrigé (596 notes exclues en moins) et réentraînement, seconde graine, politique d'essai (K essais de P4),
   poids des familles. À takalaya : `version_neighbors` sur la `Takalaya` chargée (les faits vivent dans la version, l'archive mmap ne les voit
   pas : 3 à 30 appels Python par fait et par pas), arête « même nom / même valeur » entre valeurs locales / notes et nœuds du code, `node_lines`
   pour les faits (26 des 54 ms d'état sur 11 pas).
   **takalaya D155–D159 faits (2 novembre, 13 h ; takalaya f8d7501, 53c28e0, 0b04f67 ; Cortex 1d47954 ; `2026-11-02-takalaya-lectures-reflexion.md`,
   SPECS partie 27, roadmap pas 25, PLAN-FUSION §5 ; 224 tests Rust, clippy 0, Python 21 / 21 ; format `.rkyv` inchangé)** : D155 voisinage et
   lignes d'une version de la base CHARGÉE, faits de P4 compris (`version_neighbors(_packed)`, `version_node_lines`, `version_names`,
   `version_name_keys`, `version_nodes_with_name`, mot-clé `version=`) — un pas du pilote en quatre appels : **346 µs** (avant les deux corrections
   du moteur trouvées en mesurant, le pli lisait toute la table entrante et recopiait la sortante : 7,0 + 16,9 ms) ; D156 noms vus par une version
   et `name_key_of_text` (44 ns) ; D157 `node_lines` complété (`incoming_roles` = QUATRIÈME `bytes`, `short_texts`, drapeaux NEW / REPLACED /
   TOUCHED ; tableau de correspondance avec `ligne_de_noeud` au rapport §1) ; D158 `fork_version` par copie (3 µs après `commit_version` ; la
   version liée estimée deux jours, non codée) ; D159 `version_parts_alive` / `version_dead_parts` (une partie de fait suit la vie de sa cible
   après `rembobiner`, 4 µs pour 10 faits). `in_calque_many` EST dans le module dist ; c'est le module gelé `poc/data/reflexion/takalaya-b25387d/`
   chargé par `poc/reflexion/module.py` qui n'a ni `neighbors` ni `node_lines`. **Module dist construit (sha256 e44438c9…), NON installé** : à
   installer quand les chaînes c3 (F2 corrections) et P5 (essais) ne lisent plus les bases, puis pytest et banc 28 559 ; côté Cortex à brancher :
   `VoisinageTakalaya` sur `version_neighbors` de la base chargée, `ligne_de_noeud` par le tableau §1, `memes_noms` par `name_keys(version=)`,
   `branche()` par `fork_version`, faits morts retirés par `version_dead_parts` à chaque `rembobiner`, et le commit gelé de la réflexion.
   **P5 réflexion par essais, code fait (2 novembre, 12 h 55 ; commit a9d972f ; `poc/reflexion/solveur_bruite.py`, `poc/pilote/code_essais*.py`
   neufs, 4 tests ; `-k "pilote or reflexion"` 91 verts)** : solveur bruité (un essai FAUX plausible d'abord, `lancer_tests`, `lire #erreur2`,
   `rembobiner`, essai juste), notes pointables (la valeur d'une note n'était PAS un candidat : « texte=1 » entier, jamais « 1 » ; relecture avant
   correction 70,8 % g04m, 75,0 % g2m des écritures qui suivent une note juste), constante écrite nue (`texte=2`, pas `"2"` : 217 pas de F3 exclus
   pour cela), poids des familles (`plafond:N` / `egal`), boucle à K essais (`--essais-max`, `--k-versions`). Mesures en cours (fin 18–20 h).
   **F2 corrections fait (2 novembre, 14 h 45 ; `2026-11-02-plan-fusion-f2-corrections.md`, PLAN-FUSION §4 « F2 corrections » ✅, PLAN-REFLEXION §24 ;
   commits 2becade → 7ccab97 ; 5 tests ; modèles `pilote-code-v2graphe-c{1,2,3}-g04m.pt`, `-c3-g2m.pt`, `pilote-commits-graphe-c*.pt` ; démonstrations
   `code-v2-graphe-c1..c3`, `commits-graphe-c1..c3`, 3,6 Go chacune)** : cinq corrections de la boucle de contrôle, chacune derrière un trait de
   l'état — `controle` (bit D_ECRIT sur les nœuds écrits par la version, historique du cadre sur la ligne d'état, arêtes `écrit` / `vu` ; après
   4 `délier` identiques l'état F2 était un point fixe), `valeur_actuelle` réparé (ne marquait jamais un littéral entier : « 3 » contre 3), masque
   filtré au sous-arbre de la version et aux rôles non pleins, `noms` (arêtes `même_nom` par D151 et `message` d'un mot vers tout le calque),
   `code_entrainer` sans `--familles` = toutes (aucune mesure antérieure faussée). **Résultat par round (g04m 0,5 M) : 367 → 312 (F2) / 312 (masque
   seul) / 318 (c1) / 317 (c2) / 316 (c3) ; g2m c3 326 / 367 (F2 321, traits 320, CIBLE 325 ATTEINTE ; ordre 10 / 15, faute 46 / 82).** Cortex
   100 commits : **pytest 0 / 84 et arbre identique 0 / 100 à tous les rounds et aux deux tailles** ; conduite g04m : faible 64 → 80 %, bon endroit
   67 → 79–83 %, bonne fonction 39 → 56 % (au-dessus du typé 52), refus 259 → 0, `délier` 40 990 → 2 783 (c1) / 3 778 (c3), `créer` 11 012 →
   2 035, rendus = avant 96 → 8, fichiers à 1 500 pas 93 → 44 ; prix : ne compile pas 17 → 61 (les écritures aboutissent, la valeur est fausse).
   g2m c3 : refus 1 449 → 0, `délier` 23 140 → 674, à 1 500 pas 86 → 6, ne compile pas 22 → 8, mais bon endroit 64 → 38 % (il ouvre une fonction
   que le message ne nomme pas). CommitPackFT ≤ 40 ops non triviaux : g2m c3 5 / 1 923 (F2 4, typé 2,2 M 7), littéraux dictés par le message ;
   cas `setup.py 3073a03` : F2 lisait `install_requires`, c3 g04m lit `version` mais recopie « 1.0.0 » (valeur en place), c3 g2m écrit « 1.0.3 ».
   **Lecture : la boucle de contrôle n'était pas ce qui sépare 0 de 1 sur les vrais commits** ; reste faux : valeurs neuves hors message / fichier,
   copie sans changement (9 fichiers), choix du nœud au `copier`, portée quand le message ne nomme rien. Coût du pas 11,5 ms (367). Non fait :
   `node_lines` branché (→ agent branchement D155), marquage de la copie sans changement, boucle `lier` du g04m, seconde graine.
   **Décidé par l'utilisateur le 2 novembre au soir : le tuteur** (`docs/PLAN-CODE-CONTRAINTES.md`, `docs/PLAN-TUTEUR.md`) : à chaque pas,
   takalaya rend une liste fermée d'options avec un score (schéma, types, comptes du corpus, historique, exécution, état de la tâche), le
   réseau choisit, une vérification confirme ; juge de chaque tuteur sans réseau = couverture à 1 / 5 / 20 et taille de liste. 92 cas (code 40
   « logique », texte 26 « cohérent », réflexion 26 « créatif ») ; interface commune `poc/tuteurs/__init__.py`, mesures dans
   `poc/data/mesures/tuteurs/<partie>-<n>.json` ; huit agents Opus lancés à 22 h 15 (G1–G8, worktrees, ≤ 2 processus, attente si < 10 Go
   libres), plus C0 + C1 (successions, types). Mesuré avant : après `v = re.match(...)` → `.group` 88 % ; `Popen` → `.communicate` 68 % ;
   `.encode()` → `.decode` 74 % (15 805 fichiers).
   **C0 + C1 faits (2 novembre, 22 h 50 ; `2026-11-02-plan-code-c0-c1-successions-types.md`, commits c2f9bda → 24e6197 ; `poc/connaissance/
   arbres.py`, `successions.py`, `typage.py`, 7 tests)** : C0 = 3,6 M de successions comptées côté train (46 582 fichiers ; arbres relus par
   `node_lines` en 28 s), base `poc/data/connaissance/successions/successions.rkyv` (88 Mo, 200 511 contextes, 509 925 liens `suivi_de`) ;
   couverture top-1 / 5 / 20 sur CommitPackFT test : instruction suivante 41,8 / 78,4 / 92,7 % (grammaire sans ordre 4 / 20 / 80 au niveau du
   type d'instruction), usage d'une variable 39,6 / 66,9 / 81,7, méthode après méthode 37,1 / 61,8 / 79,6 ; l'ordre 2 n'apporte que 0 à 5
   points. C1 = typeshed de Pylance (752 modules stdlib, 4 425 tiers) + 13 091 modules tiers relus, base `types.rkyv` (134 Mo, 665 026 faits) ;
   **appels typés 51,4 / 52,7 % CommitPackFT, 73,6 % Cortex (cible 80 non tenue)** — objets de type inconnu 21–25 %, imports inconnus 8–9 %.
   **G6 tuteurs texte (génération, dialogue) faits (commit 1d562eb)** : mot suivant restreint 74,6 / 97,0 / 99,3 % (vocabulaire entier 7,6 /
   28,6 / 48,8), liste 207 mots contre 270 214 ; **décidé par l'utilisateur : la variante « cohérente » (valeur reliée par un fait à ce qui est
   écrit) est une pénalité de score, pas un filtre dur** (en filtre dur, recompté : 76 inventions sur 375 exclues, 19 phrases propres sur 4 890 refusées) ;
   facteur par défaut 0,01 (commit 4b0565e) : 0 des 46 inventions restantes dans les 5 premières options (33 sans pénalité), couverture −0,08 point.
   **Tuteurs, premiers résultats (2 – 3 novembre ; rapports `2026-11-02-tuteurs-g*.md`, mesures `poc/data/mesures/tuteurs/`)** :
   forts — relation d'une question 97,2 % en tête (sans tuteur 38,2), suite des relations sachant le saut précédent 97,8 % (5,6), pronom
   94,2 % (la personne de l'article, pas la plus récente : règle du plan fausse), mot suivant 74,6 / 97,0 / 99,3 % sur 207 mots, appels à
   revisiter 81,0 / 99,0 %, ordre d'un commit (G1b : lectures avant définition 2 185 → 0, séquences dont chaque état compile 1 331 → 1 725
   / 1 755), où modifier sur Cortex 39,3 / 80,4 % (ordre du fichier 10,3 / 37,2), budget (les 157 tâches P5 à la borne repérées au pas 200),
   vérification avant de rendre (271 / 445 « fait » à tort attrapés), plan pas à pas 90,1 % (15,1), valeur attendue d'un test par exécution
   99,7 % (12,9). Faibles — noms neufs (fonction 1,7 %), chaînes (59 % absentes de la liste), cohérence des faits (+75 « juste et lu » sur
   26 966 ; les « écrit faux » échappent aux alertes), choix entre K essais (rien ne bat « filtre puis log-probabilité »). **Résultat négatif
   qui oriente (G2b) : le tuteur des feuilles combiné au réseau F4 (produit, coupe) ne change pas l'arbre identique (24,2 → 24,1 %) — les deux
   se trompent aux mêmes endroits (le tuteur n'a raison seul que sur 6,4 % des feuilles) ; un tuteur aide le réseau seulement s'il apporte une
   information que le réseau ne voit pas (types : signe « nom compatible » +7 à +11 points sur la forme rendue ; exécution ; historique).**
   **P3-b fait (3 novembre ; `2026-11-02-plan-intelligence-p3b-trous-formes.md`, PLAN-REFLEXION §27 ; dernier commit ca606c7 ; modèles
   `pilote-trous-p3b-*.pt`)** : copie de forme = pointer un sous-arbre déjà écrit de même squelette (plafond : bon squelette parmi 28 proposés
   79,7 % dev, 97,2 % quelque part, 25,8 % pour 7–12 nœuds). Courbe arbre identique dev / test : F4 g2m 24,2 / 20,4 ; g2m scindé 100 k 26,0 /
   21,0 ; **g2m scindé 300 k 27,9 / 23,5 (squelette 49,1 / 46,7)** ; g8m scindé 300 k 27,7 / 23,0 — **le volume aide, la taille non** (g30m
   non lancé) ; pas de mémorisation (écart ≤ 2 points). Maillon faible : le choix de la forme (pointée une fois sur deux quand elle est
   proposée ; 306 / 333 erreurs = une autre forme du même fichier). Commits, bon endroit donné : valeurs neuves produites Cortex 127 / 6 941
   (F4 64), CommitPackFT 52 / 2 651 (F4 44) — ce qui manque est la valeur (chaîne, attribut, nom neuf ; le pilote de trous ne lit pas le
   message), pas la forme.
   **G7 tuteurs diagnostic faits (3 novembre ; `2026-11-02-tuteurs-g7_reflexion_diagnostic.md`)** sur les 674 réparations dev + test : où
   chercher (ligne) 68,4 / 94,8 / 99,6 % (ordre de la trace 51,9 / 78,2) ; sorte de mutation 59,9 / 98,4 % ; liste des corrections 33,7 /
   72,0 / 90,9 % parmi 188 (juste présente 99,1 %) ; test qui sépare deux hypothèses 78,0 % (mais 48 % des paires n'ont aucun test qui
   sépare) ; déjà essayé : P5 g04m refait un essai raté dans 322 tâches, dont 315 échouent. Négatifs : l'intention du test (noms français,
   code anglais), le raisonnement à rebours (les mutations agissent par le contrôle). Incident 00 h 48 : pytest à 25 Go (lecteur V2) arrêté par
   l'agent ; règles ajoutées (fichiers de tests à modèles exclus, `RLIMIT_AS` 12 Go, attente < 10 Go).
   **takalaya D160–D175 faits (3 novembre ; takalaya 804c30a, ec0ea39 ; Cortex e393cdd ; `2026-11-03-takalaya-lectures-tuteurs.md`, SPECS
   partie 28, PLAN-TUTEUR §8 ; `code/src/tutors.rs` ; 234 tests, Python 22 / 22 ; format inchangé, `2wiki-contextes` resauvée identique)** :
   56 demandes des tuteurs recensées (25 servies, 11 déjà couvertes, 16 côté Cortex, 4 estimées). D160 `callers` lit aussi les liens comptés
   `appelle` (226 appelants en 35 µs, avant 0) ; D161 `source_of` ; D162 vérifié (natifs complets) ; D163 `find_in` ; D164 `links_top` (41 µs
   contre 2 168 en Python) ; D165 `name_uses` ; D166 `unread_names` ; D167 `form_place_values_where` ; D168 `sequence_form_key` ; D169 clé de
   nom souple ; D170 couverture des tests en liens `exécute` + Ochiai ; D171 `version_write_key` (essais identiques) ; D172 `relation_values` ;
   D173 `attached_values` ; D174 `structure_parents` ; D175 défaut `FLAG_NEW` corrigé. **Module dist (sha256 1d487d74…) NON installé** ; après
   installation `callers` change de comportement pour `poc/`. Branchement côté Cortex non fait.
   **C2 + C3 faits (3 novembre ; `2026-11-02-plan-code-c2-c3-sachable-solveur.md`, dernier commit 7c00f9e ; `poc/code_sachable/`, 27 tests)** :
   MBPP (CC BY 4.0, 974 tâches) et HumanEval (MIT, 164) téléchargés, bac d'exécution sans réseau (`unshare -rn`, 2 Go) ; protocole A (énoncé +
   3 assertions visibles, assertions « challenge » qui jugent ; 0 littéral des tests qui jugent dans la spécification ; la fuite vue par G4b
   venait de son protocole). **Couverture des solutions de référence de MBPP test par les listes des tuteurs : 19,8 / 69,7 / 87,6 % à N = 20 /
   100 / ∞** (l'équivalent des 91,8 % de 2Wiki ; HumanEval 84,1 % à ∞) ; ce qui manque à ∞ : un littéral (regex, constantes). Solveur sans
   réseau (meilleur d'abord dans les listes, 524 programmes / s) : 10 000 programmes → 73 verts, **38 justes par différence (7,6 %)** ; sans
   l'ordre des tuteurs 0 programme complet. Démonstrations du solveur sur MBPP train : 23 justes seulement (corps d'1–2 instructions).
   **Réessai filtré par les tests, fait (3 novembre ; `2026-11-02-plan-reflexion-k-essais-commits.md`, PLAN-REFLEXION §26 ; `code_kessais.py`,
   `code_critique.py`)** : idée de l'utilisateur (réessayer jusqu'à ce que le filtre tranche). **Cortex : 0 / 84 pytest, 0 / 100 arbre
   identique à K = 1, 2, 4, 8** (borne : 7 fichiers sur 331 ont toutes leurs valeurs pointables ; les 114 filtres verts sont des fichiers que
   les tests ne lisent pas). **CommitPackFT ≤ 40 ops, g2m T 0,7 : 5 (sans tirage) → 11 justes à K = 8 avec la règle « filtre puis plus forte
   probabilité » ; un filtre exact en garderait 18** ; le filtre « compile » ne sépare rien (1 912 coïncidences sur 1 923). Critique appris
   (7 041 paramètres) : ne bat pas la règle (15 contre 18). Conclusion : produire des essais justes (valeurs composées comme `'bin/' +
   'fuel-download'`, noms neufs), plus choisir entre eux.
   **Tuteurs dans le pilote des commits, fait (3 novembre ; `2026-11-03-tuteurs-dans-le-pilote-commits.md`, PLAN-REFLEXION §28 ;
   `poc/pilote/code_tuteurs.py`)** : **0 / 84 pytest et 0 / 100 arbre identique dans tous les cas.** Ordre du cas 18 dans les démonstrations
   (lectures avant définition 2 430 → 0 ; la règle 5 casse l'imitation, variante sans elle) : g04m ne compile pas 61 → 38, bonne fonction
   −10 points ; g2m moins bon partout. A priori « où modifier » sans réentraîner : g2m bon endroit 38,4 / 44,7 → 43,6 / 49,7 % ; g04m −3
   points. Masque des règles exactes v3 : nom lu non lié 111 → 76 (g04m), 79 → 25 (g2m), ne compile pas 61 → 53 ; le masque « appels » fait
   boucler jusqu'à la borne quand le pilote ne sait pas réécrire les appels.
   **C4 fait, le marcheur sur le code (3 novembre ; `2026-11-03-plan-code-c4-marcheur.md` ; `poc/code_sachable/marcheur.py`…)** : démonstrations
   = références de MBPP rejouées choix par choix dans les listes des tuteurs (748 / 971 tâches ; 26 choix en médiane ; le choix de la référence
   au rang 1 de sa liste 47 %, dans les 5 premiers 77 %). Réseau 2,9 M, choix guidé 51,4 % (tuteur seul 47,6 ; gain sur les noms et
   littéraux). **MBPP test justes, B = 32 : marcheur 11, tuteur seul 11, témoin texte de même taille 1** (B = 128 : 15 / 14) — la liste fermée
   ordonnée bat le texte ; le choix appris n'ajoute presque rien en boucle fermée ; solveur C3 à 10 000 programmes 38. Renforcement sans effet
   (16 tâches de train vertes sur 372). Suites désignées : tuteur de structure qui lit l'énoncé (« sort » → `sorted`), trait « déjà écrit »
   restreint aux locales, score du réseau dans la recherche meilleur d'abord du solveur.
   **P3-c fait (3 novembre ; `2026-11-03-plan-intelligence-p3c-volume-forme-valeur.md`, PLAN-REFLEXION §29 ; modèle
   `pilote-trous-p3c-g2m-1m-s.pt`)** : **le million de trous atteint la cible — arbre identique 32,3 / 27,3 % dev / test** (300 k 27,9 / 23,5 ;
   535 k 29,2 / 24,7), squelette 53,5 / 50,8, forme juste pointée 61,7 / 58,8 % ; 2 époques seulement, pas de plateau ni de mémorisation.
   Traits sur les formes (fréquence, C0, C1) : aucun gain (le réseau les a déjà appris, comme G2b). Mots du message de commit : valeurs neuves
   produites Cortex 127 → 172 / 6 941, CommitPackFT 52 → 86 / 2 651, trous entièrement produits 58 → 84 et 24 → 56 (règles M2 feuille vide,
   M4 renommage ; réglées en partie sur le test de CommitPackFT : réserve). Valeurs composées (`'bin/fuel-download'`) : 11 valeurs couvertes,
   0 produite. 78 % des valeurs du message tombent dans un trou au squelette faux.
   **C4 suite faite (3 novembre ; `2026-11-03-plan-code-c4b-enonce-recherche.md`, dernier commit 4bb51ae ; `poc/code_sachable/enonce.py`,
   `recherche.py`)** : **tuteur qui lit l'énoncé** (mots de l'énoncé → éléments du corps, comptés sur MBPP train et 82 425 docstrings du
   corpus) : exprimable à N = 20 / 100 : 19,8 / 69,7 → 34,5 / 76,5 % ; **solveur MBPP test justes à 10 / 100 / 1 000 / 10 000 programmes :
   10 / 16 / 27 / 38 → 12 / 25 / 42 / 54** ; HumanEval 5 → 8 ; MBPP 17 trouvé au 45ᵉ programme au lieu du 3 259ᵉ. Marcheur réentraîné sur ces
   listes, B = 32 : 14–17 justes (tuteur seul 8–10) — le choix appris sert enfin. Score du réseau dans la recherche (λ = 1) : 41 → 45 à 1 000
   programmes, +7 verts dégénérés (le réseau ne distingue pas juste et dégénéré). Trait « déjà écrit » local : sans effet (la cause de
   `sorted(sorted)` est le nom de paramètre `M`). Juge par différence trop indulgent (MBPP 12, 45, 95, 252 faux comptés justes). Défaut de C4
   corrigé : le dédoublonnage par le texte seul jetait les `return a ⊕ b`.
   **C4c pas 1 (3 novembre, 13 h, commit 52d3ca4) : juge strict par propriétés** (≥ 200 entrées par tâche, 972 références justes) ;
   rejugés : solveur de l'énoncé 54 → 45 justes (49 après lecture), C3 38 → 32, recherche + réseau 45 → 35. **P3-d** : le million à 3 / 4
   époques → arbre identique dev 33,2 / 33,6 % (2 époques 32,3) ; la règle « premier candidat » 34,6 % reste devant le choix appris.
   **Décidé par l'utilisateur le 3 novembre après-midi : `docs/PLAN-RAISONNEMENT.md`** — rendre Cortex intelligent en le calant sur les
   pratiques des grands modèles de 2026 (récompense vérifiable, calcul au moment de répondre, récompense par étape, outils dans la boucle,
   distillation de la recherche, données synthétiques, vote, mémoire de cas, abstractions apprises, courbes d'échelle), chez nous avec une
   connaissance explicite dans takalaya : le programme doit prévoir l'effet d'une action, viser un but en valeurs, vérifier, apprendre.
   **À faire AVANT LA FIN DU 3 NOVEMBRE** (lancés vers 15 h) : I1 calque des effets (bibliothèque standard exécutée, « qu'est-ce qui
   transforme A en B ? ») ; I2 recherche dirigée par les valeurs (exécuter le programme partiel à chaque pas) ; I3 fonctions apprises (calque
   `appris`) ; I4 fabrique de tâches (≥ 10 000 tâches avec juge) ; C6 dès que C4c rend la main.
   **C4c fait (3 novembre, 15 h 30 ; `2026-11-03-plan-code-c4c-juge-degeneres.md` ; `juge_strict.py`, `critique.py`)** : juge strict (250
   entrées tirées par tâche, 972 références justes) ; MBPP test justes ancien → strict : solveur de l'énoncé à 10 000 54 → 45, C3 38 → 32,
   recherche + réseau à 1 000 45 → 35 (sans réseau 34 : le réseau n'ajoute plus rien), marcheur C4 suite B = 32 17 → 14, témoin texte 1 → 1 ;
   ordre des systèmes inchangé. Lecture des 26 rejets : 13 vraiment faux, 13 rejetés à tort (références de MBPP fautives hors des tests,
   entrées hors du domaine de l'énoncé) ; limite : domaine des chaînes inconnu. Critique (régression logistique, 16 traits) : 0 juste de plus à
   budget égal (les justes manquent : 59 / 108 tâches vertes n'ont aucun vert juste) ; en filtre « répondre seulement si p > 0,5 » : 108 réponses
   dont 45 justes (42 %) → 61 dont 39 (64 %). Gabarit : 81 / 135 vus à leur place mais mal rangés (rang médian 126) ; étages à 50 % : couverture
   N = 20 34,5 → 44,9 % mais solveur ±2.
   **I4 fait, la fabrique de tâches (3 novembre ; `2026-11-03-raisonnement-i4-fabrique.md` ; `poc/code_sachable/fabrique.py`)** : **11 476
   tâches valides** (objectif 10 000) = 3 056 fonctions du corpus côté train (sur 203 705 lues : pures, courtes, déterministes, non triviales) +
   8 420 variantes de MBPP train (334 tâches distinctes) ; 3 visibles + ~40 cachées + oracle de ~263 entrées par tâche ; solveur de l'énoncé à
   100 programmes : 10,2 % justes (31,8 % à profondeur ≤ 5, 3,3 % au-delà de 40). Réserve : domaine tiré parfois trop étroit (7 / 30 tâches du
   corpus lues acceptent un programme qui ne fait pas ce que dit l'énoncé).
   **I1 fait, le calque des effets (3 novembre ; `2026-11-03-raisonnement-i1-effets.md` ; `poc/code_sachable/effets.py`, base
   `poc/data/raisonnement/i1-effets/effets.rkyv`, 2,3 Mo)** : 300 opérations de la bibliothèque (398 variantes avec arguments simples)
   exécutées dans le bac sur 213 entrées → 22 473 couples, 28 propriétés (croissant, même contenu, filtré…) ; `operations_pour(A, B)` :
   **l'opération de la référence de MBPP test au rang ≤ 1 / 5 / 20 : 86,4 / 90,9 / 91,5 %** (toutes valeurs d'argument données), 75,1 /
   80,5 / 85,2 % (entrée principale seule) ; MBPP 12 : `sorted(A, key=sum)` au rang 1 sur les trois couples. Réserve : v2 corrigée après
   lecture des échecs de test (v1 89,8 % à 5). Manque : opérateurs, compositions, lambdas libres. Incident 15 h 15 (`range(10**12)` mise en
   liste, 44 Go) corrigé.
   **I3 fait, les fonctions apprises (3 novembre ; `2026-11-03-raisonnement-i3-fonctions-apprises.md` ; `abstractions.py`, base
   `appris.rkyv`)** : 88 fonctions apprises vérifiées (sur MBPP train, solutions justes du solveur, corpus ; exemple `appris_91_list(p0, p1) =
   list(map(lambda b0: b0 ** p0, p1))`) ; choix des références de MBPP test −1,6 % ; solveur de l'énoncé au juge strict 35 → 38 à 1 000, 45 →
   46 à 10 000 (MBPP 447 `cube_nums` gagné grâce à `appris_91_list`). **Effet petit : peu de répétition entre entraînement et test** (5,7 %
   des expressions de test partagent un morceau économisant ≥ 2 choix). Réserve : le juge strict ne tire ni tabulation ni fin de ligne
   (MBPP 451 compté juste à moitié).
   **I2 fait, la recherche dirigée par les valeurs (3 novembre, 19 h 40 ; `2026-11-03-raisonnement-i2-recherche-valeurs.md` ;
   `recherche_valeurs.py`)** : exécuter le début du programme à chaque instruction complète, ranger par l'écart au but, couper les branches
   mortes, I1 branché ; **MBPP test au juge strict 8 / 20 / 35 / 45 → 14 / 27 / 46 / 52 à 10 / 100 / 1 000 / 10 000 programmes** (meilleur
   chiffre du jour ; trouvé plus tôt : médiane 151 → 53,5 programmes) ; HumanEval 7 → 8 ; prix ×2,8 en temps ; verts dégénérés encore 56 %.
   **C6 tours 0–1** : 33 à 1 000 (base 35) ; tour 1 : 93 démonstrations du corpus. **Pourquoi le niveau reste bas (analyse du 3 novembre au
   soir)** : (1) écrire nœud par nœud = 26 choix médians pour 2 lignes, la recherche explose (résout 31,8 % à ≤ 5 choix, 3,3 % au-delà de
   40) ; (2) 56 % des verts sont dégénérés et la recherche s'arrête au premier ; (3) le réseau n'a appris que sur 372 tâches et la boucle
   commence à peine ; (4) les valeurs ne sont vues qu'au niveau du corps ; (5) les effets ne composent pas. **Lancés à 20 h 15** : I5 écrire par
   lignes + composer les effets ; I6 choisir le bon vert par accord sur entrées tirées ; suite d'I2 (valeurs dans les boucles et
   sous-expressions) ; C6 tour 2 avec la recherche d'I2.
   **Décidé par l'utilisateur le 3 novembre à 20 h 45 : l'échéance de minuit est LEVÉE ; méthode « concevoir puis une seule passe de
   tests »** — les agents codent leurs pièces (tests unitaires + fumée sur ≤ 20 tâches de validation, marque « PRÊT POUR LA PASSE »), puis
   l'agent d'assemblage fait UNE passe : réglage sur MBPP validation, MBPP test entier (base, combinaison, chaque pièce seule), HumanEval.
   Conception précisée par l'utilisateur : génération HYBRIDE (gabarits de ligne ET nœud par nœud dans la même liste, choix du gabarit aidé
   par l'exécution) ; compositions = parcours récursif dans le calque des effets ; « une batterie de tests » générée par le système (I6).
   **Décisions de conception de l'utilisateur, 3 novembre 20 h 45 (PLAN-RAISONNEMENT §5, corrigent le §4)** : (1) gabarits et nœud par
   nœud COOPÈRENT sur le même programme partiel (contraintes dans les deux sens), pas de relais ; (2) vérifier ligne par ligne contre des
   valeurs intermédiaires concrètes (traces de la référence à l'entraînement, valeurs prédites au moment de répondre) — pièce I7 ; (3) les
   compositions passent par les NŒUDS COMPOSÉS de takalaya (un composé = un seul pas) ; (4) décomposer directement toutes les références
   connues (3 056 fonctions de la fabrique, corpus, MBPP train) en démonstrations ; (5) batterie de tests et coopération imbriquées.
   (Ancien :) **Échéance de l'utilisateur : un modèle assemblé et mesuré à minuit le 3 novembre** (PLAN-RAISONNEMENT §4 : les cinq leviers —
   granularité, recherche guidée par l'exécution, connaissance composée, distillation de la recherche, vérification par accord ; la taille
   n'en est pas un). Agent d'assemblage lancé à 20 h 30 (`systeme.py`, réglage sur MBPP validation, mesure finale sur MBPP test entier à
   1 000 programmes au juge strict après 22 h 30, contre la base d'I2 = 46) ; I5, I6, I2, C6 doivent pousser une version utilisable avant 22 h 30.
   **P5 fait, la réflexion par essais (3 novembre, 20 h 45 ; `2026-11-02-plan-intelligence-p5-reflexion-essais.md`, PLAN-REFLEXION §25 ;
   modèle retenu `pilote-essais-v5-g2m-aucun.pt`)** : corrections (a) pas de l'essai faux hors de la perte, (a') l'essai faux note sa valeur
   fausse, (b) fait `essai_raté` + masque, (c) « fait » seulement après un test vert, (d) `noeud inexistant` traité. **Réparation 154 → 180 /
   673 (26,7 %, cible > 40 % non atteinte)**, seconds essais identiques 118 → 2, 51 réussites après un essai raté ; faute 41 / 82 (cible 60),
   ordre 1 / 15, les 367 309 (F3 314) ; 357 réparations vont à la borne de 1 500 pas (ne sait pas s'arrêter). Mesures arrêtées à 20 h 45
   (méthode « une passe »).
   **Pièces de la passe unique, prêtes le 3 novembre vers 23 h** : I5 (compositions d'effets en deux sauts : validation 7 → 13 justes devant
   I2 ; gabarits de ligne en coopération : rien de mesurable sur 20 tâches ; bases `lignes.rkyv`, `compositions.rkyv`), I7 (traces de 3 776
   références, 160 833 pas ; prédicteur de propriétés AUC 0,51 = rien ; juge de ligne appris AUC 0,85), I6 (batterie), I2 (+ correctif
   bb843af), C6 (**la boucle ne fait pas monter MBPP** : validation 8 justes pour la base et tous les tours ; la recherche ne trouve sur MBPP
   train presque rien que les références ne contenaient déjà ; le corpus fait baisser le choix guidé 53,9 → 52,1 % ; le gain d'I2 + I1 reste dans
   la recherche, il ne passe pas dans le réseau ; tête de valeur AUC 0,62 ; réseau retenu = la base `marcheur-code-c4b-enonce-anonyme`).
   Passe unique lancée vers 23 h 10 par l'agent d'assemblage.
   **PASSE UNIQUE FAITE (3 novembre 23 h 11 → 4 novembre 03 h 34 ; `2026-11-03-assemblage-minuit.md` ; `poc/code_sachable/systeme.py`)** —
   MBPP test (499 tâches, 1 000 programmes, juge strict, accord d'I6 actif) : **base I2 48 ; + compositions d'effets (I5) 75** (31 gagnées,
   4 perdues, 70 justes dès 10 programmes) ; + I1 59 ; + lignes 50 ; + I3 48 ; + blocs 48 ; + I7 46 ; combinaison B (I3 + blocs + lignes +
   compositions + I7) 75 pour 2,1 fois le calcul ; marcheur de C6 sur processeur 29 (borne de temps) ; réunion compositions ∪ I1 = 89 tâches
   (pas un système : rien ne dit lequel croire). Ancien juge : compositions 94, B 97. HumanEval strict : base 6, compositions 9. **Meilleur
   système à coût égal : base + compositions d'effets, 75 / 499 au juge strict (15,0 %), contre 32 le matin du 3 novembre (solveur C3).**
   64 % des verts des compositions sont faux au juge strict ; l'accord d'I6 n'apporte que +1 à +2.
   **Lot 2 (concours entre propositions : compositions, appels d'I1, composés de takalaya, départagés sans la référence) et sa passe unique
   (4 novembre, 04 h 47 → 05 h 41 ; `2026-11-04-raisonnement-lot2.md`, `2026-11-04-passe-lot2.md`)** : **MBPP test au juge strict : témoin
   (compositions) 76 → lot 2 94, + accord 96** ; contrôle de recopie (sans les composés de MBPP train) 94 = 94 → le gain ne vient pas de la
   recopie ; ancien juge 113 / 115 ; HumanEval 9 → 7 (le réglage fait sur MBPP ne se transporte pas : un seul exemple dans la docstring). Gain
   = sources ajoutées 73 → 91 + départage 91 → 94. **Meilleur système : 96 / 499 (19,2 %) avec l'accord, 94 sans pour moitié moins de calcul**
   (3 novembre matin : 32).
   **Lot 3 (départage appris, exemples de l'énoncé à part, batterie riche, refus) et sa passe (4 novembre, 08 h 09 → 08 h 57 ;
   `2026-11-04-raisonnement-lot3.md`, `2026-11-04-passe-lot3.md`)** : MBPP test juge strict : témoin lot 2 95, **lot 3 97** (+2, dans le
   bruit ; MBPP 502 corrigé d'un écart de 0,01), + refus 96 avec verts faux 137 → 103 (35 sans réponse dont 34 étaient faux) ; contrôle de
   recopie 94. **HumanEval : 7 → 11 justes stricts (4 gagnées, 0 perdue), verts faux 30 → 21** — le transport hors de MBPP fonctionne.
   Défaut trouvé : le trait « littéral d'exemple » a un poids appris positif (MBPP 272 `x[2]` choisi contre `x[-1]`).
   **P3-d fait (4 novembre ; `2026-11-03-plan-intelligence-p3d-volume.md`, PLAN-REFLEXION §30 ; modèle `pilote-trous-p3d-g2m-2m-4e.pt`)** :
   2 612 845 trous neufs de rang 8 à 30 (côté train, sans fuite), 1 M de démonstrations en plus ; arbre identique dev / test : 1 M × 2 32,3 /
   27,3 ; 1 M × 4 33,6 / 28,7 ; 2 M × 2 33,5 / 28,5 ; **2 M × 4 35,7 / 31,3** (squelette 57,2 / 54,9) — à calcul égal, le second million vaut
   deux passes de plus sur le premier ; ~+1,7 point par doublement du calcul, pas de plateau ni de par cœur. Commits, bon endroit donné : Cortex
   185 / 6 941 valeurs produites (P3-c 172), CommitPackFT 107 / 2 651 (86) — le transfert reste petit (chaînes et noms neufs). Restent : 1 M × 8
   (diversité à calcul égal), de nouvelles fonctions (2,6 M lignes de paquets non ingérés).
   **Lot 4 (4 novembre ; `2026-11-04-raisonnement-lot4.md`)** : diagnostic des tâches sans aucun vert (train 185 / 372, validation 52 / 90 ;
   surtout des expressions de quelques lignes, pas des boucles ; pour 152 le bon choix est offert mais au-delà du rang 20) ; corps entiers comme
   nœuds composés (26 / 185 justes, mais 24 sont des recopies de MBPP train : 2 sans elles) ; boucles vérifiées tour par tour (9 / 185) ;
   concours de MBPP train 72 → 111 justes (validation croisée) ; fumée validation sans vert 0 → 3 justes. **Passe de test du lot 4 lancée à
   11 h 35, ARRÊTÉE à 11 h 45 par l'utilisateur (« stop, commit et push, on arrête là »)** : aucun chiffre de test du lot 4.
   **État à l'arrêt (4 novembre, 11 h 45)** : meilleur système mesuré = lot 3, MBPP test 97 / 499 au juge strict (94 sans recopie),
   HumanEval 11 / 70 ; aucun calcul ne tourne. **Push GitHub refusé depuis le 4 novembre au matin** (« Permission denied (publickey) » :
   la clé `~/.ssh/id_ed25519` n'est pas lue depuis l'environnement de l'assistant) — les derniers commits sont locaux, à pousser à la main.
   **À FAIRE, liste tenue par l'assistant (3 novembre)** : (1) C6, la boucle d'auto-amélioration (décidée, PLAN-CODE-CONTRAINTES), dès que
   C4c rend la main ; (2) installer dans le `.venv` le module takalaya D155–D175 (construit, non installé) à un point où rien ne lit les
   bases, puis pytest et banc 28 559 ; (3) brancher les lectures D160–D175 dans les tuteurs (rapport `2026-11-03-takalaya-lectures-tuteurs.md`
   §3) ; (4) brancher les tuteurs de réflexion G7 / G8 (budget, vérification avant de rendre, essai déjà raté, où chercher) dans le pilote de
   réparation quand P5 rend la main ; (5) lien `dans` des lieux et fait `sexe` dans la base 2Wiki (données prêtes, G5b / G6) ; (6) le
   tuteur « question à l'humain » quand la valeur n'est dans aucune liste. **Décidé par l'utilisateur le 3 novembre 2026** : (a) CommitPack n'est pas pris en
   entier (trop lourd) : un seul langage, Python — c'est déjà la partie employée (`commitpackft-python`, 56 025 commits, 130 Mo) ; pas de
   clonage en masse des dépôts ; (b) les anciennes bases sont supprimées (14 h 30) : 85 fichiers, 25 Go (variantes de `2wiki-contextes`,
   `2wiki-tout.avant-*`, variantes de `wikidata-test` et `musique-dev`, `2wiki-marcheur*`, `simple_2000`, `wikipedia/*.rkyv`, plongements
   des bases supprimées ; liste dans `poc/data/takalaya/bases-supprimees-20261103.txt`) ; restent `2wiki-contextes`, `2wiki-tout`,
   `musique-dev`, `wikidata-test`, les 7 `code-*` (11 Go). Les scripts anciens dont la base par défaut était une variante supprimée
   (`2wiki-contextes.precisions`, `.coref2`, `musique-dev.v2`) doivent recevoir `--base`. Toujours en attente : dump Wikidata (43,6 Go),
   scratch 26 Go.
   C0 + C1 quand le type est connu (35–47 % des cas) : attestés puis type 43,8 / 79,9 / 87,8 % (type seul sans ordre 4,2 / 20,1 / 58,8).
   **M1 et M2 mesurés
   (`2026-11-01-mesures-couverture-familles.md`, `poc/mesures/couverture_code.py`, `familles_commits.py`, 9 tests)** : valeurs neuves
   atteignables sans lettre libre (portée, bibliothèque, copie de forme, message, nom nouveau) **80,4 % dev / 81,6 % test / 78,8 % Cortex
   (seuil 85 % non atteint ; copie « ancrée » 75,5 %)** ; l'irréductible (19,6 %) est à 67 % des chaînes, littéraux édités, commentaires et
   docstrings ; noms pointables à 98 % ; fichiers entièrement couverts 39 % (CommitPackFT), 2,4 % (Cortex). Familles : 12 sortes
   dominantes couvrent 80 % des 2 000 commits ; les familles du plan 3 en couvrent 2,0 % ; le verbe du message ne fixe pas la sorte.
   Conséquences inscrites au plan : P1 ajoute l'édition de littéral et une tête de prose hors chemin critique ; P2 ingère aussi les
   paquets tiers et les modules du dépôt.
   **Pilote 2Wiki sans la table, fin (1er novembre, `2026-11-01-pilote-generique-suite.md`, PLAN-REFLEXION §16.7–16.10, commits e5a87aa →
   489401f)** : alias entrants comme sortie `alias←` (follow exprimables 99,27 → 99,66 %), sorties de graphie non regroupées, refus
   décidé sur les comptes de la sortie suivie (`politique_generique.py`, `ExecuteurPolitique`), relecture des dialogues avec les noms de
   la table (« fait relu absent » 54 → 3,1 %, artefact du juge), 100 / 100 fiches de provenance justes. **Résultat : dev 66,8 % (table
   67,5 %, plafond sans table 67,6 %), refus injustifiés 295 (table 108) ; cible non atteinte, ce qui manque est l'imitation du réseau
   (221 refus où les deux politiques répondent), plus les sorties ni la politique.** Modèle : `pilote-generique-politique-1m.pt`.
   La mesure d'éditabilité cumule les 100 modifications dans une même copie (`mesures/interaction_mesurer.py`, à corriger).
   **Pilote code, graines et dégradation v1 (1er novembre, `2026-11-01-pilote-code-v1-et-graines.md`, PLAN-REFLEXION §15.7–15.10, commit
   53c2aae)** : la dégradation v1 venait d'une même valeur proposée par deux candidats (symbole connu et attribut lu) : à l'imitation le
   vecteur transmis est celui du premier candidat, en boucle fermée celui de l'argmax (31 % des pas sur v1) ; plus un trou du masque (un
   nœud déjà placé reproposé). **Correctifs `precedent,masque` (`code_correcteur.py`) : v1 2mc 207 → 217, v2 325 → 325 ; toute boucle du
   pilote sur le code doit passer par `python -m pilote.code_correcteur boucle --correctifs precedent,masque -- …` tant que
   `code_boucle.agir_rapide` et `code_etat._cibles_du_role` ne sont pas corrigés.** Renforcement sur trois graines (367 tâches) :
   imitation 318,0 ± 5,3 → renforcé 320,0 ± 2,6, gain +2,0 ± 2,6, p = 0,24 : **pas de gain démontré** (le +3 du 28 octobre est dans le
   bruit). Famille faute : 34 des 39 échecs sont aussi ceux du solveur ; 5 au pilote (traits manquants dans `code_etat.py` : « valeur
   égale à la valeur actuelle », « sous poc/tests/ »). p95 du pas : l'état (4,7 ms aux pas `lire`), pas le réseau ; fusion des appels
   du réseau −6 % médiane, 0 différence au bit près, proposée non appliquée. **Règle de ressources
   (incidents du 1er novembre, 13 h 40 et 14 h 15)** : tout calcul parallèle lancé par un agent passe par `poc/lancer.sh` (OMP /
   OPENBLAS / MKL_NUM_THREADS=1) et se borne à 8 ouvriers quand d'autres agents calculent — 48 ouvriers de renforcement à 1,9 Go ont mis la
   machine à 49 Go de swap ; 23 ouvriers sans borne de fils ont porté la charge à 325.

## Reprise — état au 25 octobre 2026

**Où est le code.** takalaya vit DANS Cortex : `/home/zyx/Documents/Cortex/takalaya/` (dépôt git séparé, ignoré par le `.gitignore`
de Cortex ; remote `git@github.com:ZZ0R0/takalaya.git`). Déplacé là le 27 octobre 2026 au soir (décision de l'utilisateur ; il était
côte à côte depuis le reclonage du 25 octobre). Si `takalaya/` manque, le recloner à cet endroit. Les chemins entre les deux dépôts sont
relatifs (`takalaya/code/tests/calques.rs` lit `../../poc`). L'identité git des deux dépôts est locale (`ZYX <zyx@3X1F.home>`,
comme les commits précédents) ; il n'y a pas d'identité globale sur cette machine.

**takalaya est codé en entier côté Rust, le 25 octobre 2026**, sauf le pas 4 de l'étape 10 (la bascule du POC, côté Cortex, voir
ci-dessous). `cargo test` (sans argument) compile et passe : 135 tests, 0 échec, 10 ignorés (26 octobre 2026) — les 9 ignorés sont les tests de
performance, lancés par `cargo test --release --test <fichier> -- --ignored --nocapture` et verts (T5.7 46 µs ; T8.7 pli 3,5 ms contre
1,3 ms ; T8.19 nuit sur 100 000 événements 1,8 s ; T8.12 ouverture mmap 0,3 ms ; T10.9 400 000 liens 0,16 s). `cargo clippy` 0 avec et
sans `--features python`. Le pont Python : `cargo build --release --features python && cp target/release/libtakalaya.so
tests/python/takalaya.so && python3 tests/python/test_takalaya.py` → 7/7 (Python 3.13, sans maturin). Décisions D1 à D59 dans
`takalaya/SPECS-A-CADRER.md` ; l'état par étape dans `takalaya/SPECS-GLOBALES.md` §4 et `takalaya/roadmap/00-index.md` §3.

**Ce qui a été codé le 25 octobre 2026** (par l'assistant, décision de l'utilisateur) : étape 4 (`lib.rs`, `memory/columns.rs`),
étape 5 (`layer.rs` : le trait `Read` ; `walk.rs` : step, trace, proximity, motifs, compare, plan, fill), pont Python (`python.rs`,
derrière la feature `python`, D59), étape 7 (`symbols.rs`, `lib.rs` : langues, formes, son), étape 8 (`layer.rs` : calques, vue, pli,
consolidation ; `night.rs` : la nuit ; `archive.rs` : l'archive mmap), étape 9 (`export.rs`), étape 10 pas 1 et 2 (PMI vivant,
familles libres).

**Ce qui reste : le pas 4 de l'étape 10, côté Cortex** (`takalaya/roadmap/10-integration-cortex.md`, « Pas 4 ») : faire pointer
`poc/cortex/graph.py` et `poc/cortex/comptage.py` sur le module `takalaya`, puis T10.4 (les quatre démonstrations de `penser.py`
donnent les mêmes sorties qu'avec `graphe.npz`), T10.5, T10.6, et retirer le `.npz`. **Bloqué sur ce portable** : `poc/data/` (la
base V0, `graphe.npz`, 289 441 notions) n'y est pas et spaCy n'est pas installé. Ce pas se fait avec la phase 0 du plan
(`docs/PLAN-INTELLECT.md` §7 : environnement, serveur).

**Phase 0 de Cortex faite le 25 octobre 2026** : `.venv/` à la racine de Cortex (`requirements.txt` ; lancer les scripts avec
`.venv/bin/python`, les tests avec `cd poc && ../.venv/bin/python -m pytest tests -q`) ; `poc/jeux/telecharger.py <nom>` et
`poc/jeux/verifier.py` (catalogue dans `poc/jeux/catalogue_jeux.py` — pas `catalogue.py`, ce nom est pris par un paquet de spaCy) ;
les jeux dans `poc/data/jeux/<nom>/` avec un `MANIFEST.json` chacun : `2wiki` (192 606 questions) et `wikipedia-simple` (241 787
articles) sont téléchargés et vérifiés. `preshed` est épinglé < 3.0.14 (sinon spaCy ne charge aucun modèle). Les licences vérifiées :
`docs/PLAN-INTELLECT.md` §3.5.

**Phases 3, 4 et 5 de Cortex faites le 25 octobre 2026**, sur le serveur : `poc/ingestion/vers_takalaya.py` (ingestion ; les
règles d'entités dans `poc/ingestion/entites.py`, les dates dans `dates.py`, les règles par relation dans `poc/ingestion/regles/`
— `parente.py`, `lieux.py`, auto-importées), `poc/mesures/couverture.py` (la couverture, résolution stricte par défaut),
`poc/mesures/editabilite.py` (le test §4.3 : 99 / 100), `poc/jeux/generer.py`, `poc/intellect/sans_modele.py`, `ancres.py`,
`compose.py` (le répondeur composé pour 2Wiki) ; `poc/penser.py` tourne sur takalaya (`cortex/graph_takalaya.py`). Les bases :
`poc/data/takalaya/2wiki-contextes.rkyv` (= la v10 du 25 octobre au soir ; les `.vN.rkyv` sont les étapes intermédiaires) et
`simple.rkyv` (Wikipédia simplifié — **à refaire** : ses parts d'analyse sont de l'ancien format, sans forme écrite et avec les
titres décalés, voir ci-dessous). **Le résultat qui décide** (`docs/PLAN-INTELLECT.md` §4.1 et §7.4) : la couverture stricte des
triplets de 2Wiki est passée de 5,1 % à **76,8 %** le 25 octobre 2026 (base canonique = la quatrième campagne de l'extracteur :
une graphie canonique par fait + liens `alias`, rôle `dans` pour l'englobant d'un lieu ; `alias` et `dans` comptent pour zéro saut
dans `couverture.py` ;
le rôle « temps » était un mot réservé de takalaya, renommé **« moment »** : tout lecteur doit employer ce nom) ; le programme à la
main `compose.py` fait **35,2 %** sur les 12 576 questions de 2Wiki — ce n'est PAS la mesure du modèle, c'est la borne de la base ; la politique à pointeur bat la règle de 2,6 points sur les questions générées (92,2 % contre
89,6 %), et l'objectif par récompense n'apporte rien de plus (92,1 %). **Deux défauts de chaîne, corrigés le 25 au soir, valaient plus
que toutes les règles** : (1) `cortex/corpus.py::fichier` perdait une ligne quand la frontière d'une part tombait sur un début de
ligne, donc 59 % des documents recevaient le titre de l'article précédent ; (2) le cache d'analyse ne gardait pas la forme écrite
(« Destinies » relu « destiny »), donc les titres n'étaient jamais retrouvés dans la phrase. Toute part d'analyse écrite avant ces
deux corrections est à refaire (`rm -rf poc/data/analyse/<source>` puis relancer l'ingestion). La boucle de mesure : réanalyse +
réingestion des contextes de 2Wiki en 2 min 20 (machine libre), `couverture.py` en 80 s, `compose.py --jeu dev.json` en 40 s.

**L'ingestion est parallèle depuis le 25 octobre au soir** (`--processus-ingestion N`, plafond utile ~24 : les ouvriers calculent
les opérations, le principal seul écrit, ~150 000 opérations/s ; base identique octet pour octet au séquentiel) ; `--analyse-seulement`
s'arrête après les parts ; `--parts-max N` n'ingère que les N premières parts (titres alignés) ; les lots spaCy sont bornés à
100 000 caractères (`analyse.CARACTERES_PAR_LOT`, sinon les ouvriers montent à 3,3 Go). Mémoire du principal pendant l'ingestion :
~3,8× la taille du fichier final ; Wikipédia anglais entier ne tient pas dans 62 Go → **par étapes** : d'abord `--parts-max 20
--sortie poc/data/takalaya/wikipedia-p20.rkyv` et lire `memoire_principal_pic_mo` dans le rapport, puis caler N (estimation 45 à 90
parts par base). L'archive mmap de takalaya (étape 8, `archive.rs`) est la voie pour une base plus grande que la mémoire : à exposer
au pont Python quand on y arrive.

**takalaya en pointeurs rkyv 64 bits depuis le 26 octobre 2026** (commit `6401349`) : une base de plus de 2 Go se sauve (en 32 bits,
20 parts de Wikipédia ≈ 3,6 Go paniquaient à la sauvegarde : « number too small to fit in target type »). **Tout `.rkyv` écrit avant
est illisible par le nouveau module** : à reconstruire depuis les parts d'analyse (2wiki-contextes 2 min, 2wiki-tout 2 min 15 s,
Wikipédia par étapes). Le module 64 bits est INSTALLÉ dans le `.venv` depuis le 26 octobre (avec l'archive mmap complète, D60 : classes Python
`Archive.open(chemin)` et `Archives.open([chemins])`, toutes les lectures du marcheur sans charger la base — ouverture 23 µs, 0 octet
résident, ids 64 bits `base << 40 | id` pour plusieurs bases, vocabulaire des rôles accordé par le nom) ; les bases canoniques sont
reconstruites en 64 bits. Mesure sur 4 parts de Wikipédia :
24 231 articles, 2,0 M d'événements, 730 Mo, principal 4,1 Go au pic (≈ 1 Go de mémoire par part).

**Wikipédia anglais : analyse spaCy TERMINÉE le 26 octobre 2026** (512 parts, 27 Go, `poc/data/analyse/wikipedia/`, nouveau format avec
forme écrite et frontières justes : à ne jamais refaire) ; l'ingestion se fait par étapes (`--parts-max`), première mesure de mémoire
sur 20 parts en cours (`wikipedia-p20.rkyv`).

**Wikipédia anglais** (6 407 814 articles, `poc/data/corpus/wikipedia.txt`, 19 Go) : exporté le 25 octobre au soir ; analyse spaCy
relancée avec le nouveau cache en 20 processus (`vers_takalaya.py --source wikipedia --processus 20`, journal dans le scratchpad de
la session) ; compter plusieurs heures d'analyse puis l'ingestion à un seul cœur (à paralléliser, PLAN §7.4). Ne pas relancer en
double : vérifier `ps aux | grep vers_takalaya` ; **ne jamais `pkill -f` avec un motif qui apparaît dans sa propre ligne de
commande** (ça a tué le shell de l'assistant une fois).

**Vocabulaire décidé par l'utilisateur le 25 octobre 2026 : « interface générative »** = la couche qui met en phrase la réponse
(ce que les documents appelaient « le petit modèle de langue », « le micro-LLM », « le LLM ») ; elle ne sait rien, elle verbalise ce
que takalaya et la politique ont trouvé. Employer ce nom partout désormais (PLAN §2.4, pièce 5). État (27 octobre 2026) : codée et mesurée — un
modèle de 52,6 M entraîné de zéro, chaque phrase relue par le lecteur V2, repli au gabarit (`poc/intellect/interface_generative.py`, PLAN §8.6).

**La thèse, rappelée par l'utilisateur le 25 octobre au soir : c'est le cortex qui apprend à parcourir takalaya**, pas takalaya
qui répond par un programme écrit à la main. `compose.py` et `sans_modele.py` sont des programmes à chemin écrit par nous : ils
mesurent (couverture, plafond 25,3 % sur 2Wiki), ils ne démontrent rien. La pièce apprise se code en **marcheur** (`poc/intellect/
marcheur.py` : depuis le nœud de départ, choisir parmi les sorties que takalaya offre, s'arrêter sur la réponse ; démonstrations = plus
courts chemins trouvés dans la base, puis renforcement) — PLAN §2.4.

**Le marcheur appris existe (25 octobre 2026 au soir, `poc/intellect/marcheur.py`, `entrainer_marcheur.py`, `depart.py`, PLAN §7.4
« Le marcheur appris »)** : le réseau (6,2 M de paramètres) choisit à chaque pas parmi les sorties que takalaya offre depuis le nœud
courant — d'abord la RELATION (couple verbe/rôle ou rôle de lien, ~13 par pas), puis la CIBLE (~3,5) : c'est le `matching` à trou du
§2.4 —, plus « répondre ici », des sauts `closest`/`step` (gardés, rien de mesurable), et pour deux entités une décision apprise
(même id, alias, signe des valeurs, plongements ; plus aucune logique de compose). Démonstrations = plus courts chemins (≤ 2 pas)
trouvés dans la base par recherche en largeur vers la réponse connue ; imitation puis REINFORCE sur la carte. Départ = les entités
lues dans la question seule (`depart.py`, plus de titres de contexte). **Sur 2 474 questions de test de 2Wiki, base à alias
(extracteur2) : 47,5 % exact (46,7 % sans compter les alias du nœud d'arrêt), 35,0 % fondées (juste ET arrêté sur le bon nœud), contre
34,4 % pour le programme à la main sur les mêmes questions ; borne (un chemin ≤ 2 existe) 64,9 %. Éditabilité 91 / 100.** Échecs :
pas de chemin dans la base 38 %, mauvais pas du réseau 34 % (sous-entraîné pour le choix à deux niveaux : la perte baisse encore à
20 époques), coïncidences 13 %. **Repris en main par l'assistant dans la nuit du 25 au 26 octobre** (décision de l'utilisateur) : démonstrations guidées par les
preuves, liens génériques marqués, voisinage des cibles, recherche en faisceau (B = 8), vérificateur par contraste et refus sous
seuil (PLAN §7.4 « Le marcheur repris en main ») ; les erreurs par cas de figure : `poc/data/jeux/2wiki/dev.json.marcheur.erreurs.md`.

**Le monde A est validé (25 octobre 2026, `docs/PLAN-INTELLECT.md` §2.4)** : pas de modèle de langue entraîné de zéro ; un lecteur
déterministe (spaCy + extracteur, k lectures), des plongements de notions calculés depuis les PMI de takalaya, une politique à pointeur
(~10 M de paramètres) qui choisit des actions takalaya et désigne la réponse, entraînée par imitation puis renforcement (récompense
takalaya) ; sortie non générative (render + gabarits).

**Ordre des travaux de l'assistant, deux chantiers en parallèle : 1. l'extracteur** — les 691 réponses fausses de `compose.py`
(précision), puis « sans chemin » sur director (2 037) et father (1 060) ; **2. le monde A** — la politique entraînée sur les traces
de `compose.py` (les sauts takalaya sur 2Wiki). En fond : l'analyse puis l'ingestion de Wikipédia anglais, et la réanalyse de
Wikipédia simplifié.

**Les machines.** Cette machine EST le serveur (nom `S3RV3R`, vérifié le 25 octobre 2026) : 40 cœurs (80 fils), 62 Go de
mémoire, RTX 5070 Ti 16 Go, pilote NVIDIA 615, Python 3.13. Pas de SSH à confirmer : on travaille dessus directement. Le disque
système est plein à 89 % (199 Go libres sur 1,8 To le 25 octobre 2026) : vérifier la place avant chaque téléchargement de corpus.
