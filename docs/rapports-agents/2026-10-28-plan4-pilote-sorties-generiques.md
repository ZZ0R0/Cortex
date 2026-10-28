# Plan 4 × plan 2 : le pilote de 2Wiki sans la table figée (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §2.2 (« `follow` passe par une table figée de relations de 2Wiki »), §5 point 5 (des requêtes génériques à
la place de la table), §9, §14 ; conception et mesures en §16 du même document. Code : `poc/pilote/sorties.py` (neuf), `etat.py`,
`demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`, `mesurer.py` ; tests `poc/tests/test_pilote_sorties.py` (5). Ce fichier est
tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **en cours** — pas 1 (les sorties génériques, la conversion, sa couverture), pas 2 (la valeur notée) et pas 3 (les bornes de
longueur) faits ; l'entraînement sans table et ses mesures en cours.

## Chiffres bruts

| mesure | résultat |
|---|---|
| pas `follow` non vides de la politique (dev, 27 903) exprimés en sorties génériques | **99,27 %** : 27 324 en une sortie (97,9 %), 375 en deux (une graphie puis une sortie, 1,3 %), 204 non exprimables (0,7 %) |
| même liste de valeurs que la table / même valeur en tête, autre liste | 26 888 / 436 des 27 324 |
| démonstrations du dev converties | 12 304 (la table : 12 508 ; 204 perdues, une par `follow` non exprimable) |
| éléments lus par question (moyenne, 2 000 questions du dev) | 122,6 sans table (48 sorties au plus par nœud) ; 108,5 avec la table |
| valeur notée finie à une limite de phrase (modèle v2, sans réentraînement) : 500 conversations de 20 tours | affirmations **1 000 / 1 000** (avant 999), tour final **491 / 500** (avant 490), provenance citée juste **500 / 500** (avant 499) ; 2 phrases changées sur 10 000 tours, toutes deux de la conversation 1000351 |
| bornes de longueur relevées (intervalle 48 → 64 jetons, question 96 → 128) | coût : 0 intervalle résoluble de plus sur 819 questions de code (21 044), temps de `permis` inchangé (6,1 ms contre 6,5 ms) ; questions de code refaites avec le v2 : **identiques** (0 requête ni phrase changée), 716 / 719 à un calque, 100 / 100 à deux |

## 1. De quoi on parle

**La table figée.** Sur la prose de 2Wiki, le pilote v2 (`pilote-calques-1m.pt`) suit une relation en choisissant parmi 28 noms (`director`,
`mother`, `date of birth`…) que le banc d'ingestion traduit en rôles de takalaya (`mesures.banc_extracteur.RELATIONS_TAKALAYA`). Chaque nom
cache des règles écrites à la main. Exemple réel : `follow #108 mother` (Xawery Żuławski) rend « Małgorzata Braunek (2) » parce que la table
dit « mother = un composé `parent` où le sujet est `enfant`, la valeur `mere` (strict) ou `parent` (seulement s'il n'y a aucun `mere`) », et
parce que l'exécuteur étend d'abord le nœud à ses graphies (les nœuds reliés par `alias` dans les deux sens et par `dans`, filtrés par la
ressemblance des noms), puis, s'il n'a rien, à ses noms plus longs ou plus courts (`precise`, `generalise`).

**Les sorties génériques.** Sans la table, les sorties d'un nœud sont ce que la base a pour lui (`pilote/sorties.py`) :
- chaque **rôle de lien** du nœud : `naissance` (sa date de naissance), `lieu_naissance`, `nationalite`, `alias`, `generalise`, `dans`… ;
- chaque **couple (verbe, rôle)** d'un composé où le nœud tient un rôle, écrit `tête/rôle du nœud/autre rôle`. Exemple réel : le film
  « Polish-Russian War » (#367) est le `patient` d'un composé `direct` dont l'`agent` est Xawery Żuławski : sa sortie est
  `direct/patient/agent`, et la suivre rend Xawery Żuławski (3).

Xawery Żuławski a 27 sorties ; les premières par compte : `agent` (15), `direct/agent/patient` (9), `enfant` (6), `naissance` (5),
`lieu_naissance` (4), `nationalite` (3), `epoux` (3), `parent/enfant/pere` (3)…, puis `parent/enfant/mere` (2). Suivre une sortie rend ses
valeurs de la plus comptée à la moins comptée, les graphies d'une même valeur regroupées (« Xi'an, Shaanxi (1) ; Xi'an (1) » → une valeur) ;
rien d'autre : pas d'extension aux graphies (suivre `alias` est une action du pilote), aucune préférence entre rôles.

## 2. Le détail

### 2.1 Pas 1 — les sorties, la conversion, la couverture (fait)

**Combien de sorties présenter.** Un nœud de 2Wiki en a de quelques-unes à plusieurs centaines (« United States » : 32 rôles de lien, 610
couples). Les sorties sont présentées de la plus comptée à la moins comptée, au plus K. Mesure sur le dev : la sortie que la politique veut
(celle dont la valeur en tête est la valeur de la table) est au rang < 16 dans 95,9 % des pas, < 32 dans 99,4 %, < 40 dans 99,8 %. Choix :
K = 48 (sur 2 000 questions du dev, 7 pas sur 4 400 veulent une sortie au-delà) ; coût : 122,6 éléments lus par question au lieu de 114,7
à K = 32 et de 108,5 avec la table.

**La conversion des démonstrations.** La politique écrite (`interaction_trajectoires.py`) suit la table. Chaque `follow #n R` de ses
trajectoires est rejoué en sorties génériques :
1. une sortie présentée de n qui porte R (la « carte » de R, lue dans la table : ses rôles de lien et chaque (tête, rôle du sujet, rôle de
   l'objet) de ses événements ; `director` → {`direct/patient/agent`} ; `mother` → {`parent/enfant/mere`, `parent/enfant/parent`}) et dont
   la valeur en tête est celle de la table ; les sorties strictes de la table d'abord (`parent/enfant/pere` avant `parent/enfant/parent`
   pour father — la première version les prenait dans l'ordre des comptes et choisissait le parent sans sexe 190 fois sur 2 788 ; corrigé) ;
2. sinon une **graphie** (`alias`, `generalise`, `precise`, `dans`) de n, puis une sortie de la carte depuis la graphie : deux actions ;
3. sinon la trajectoire n'est pas convertie (comptée avec sa raison).

La carte ne sert qu'à convertir et à mesurer : le pilote ne la voit jamais. Ce qui remplace chaque relation (dev, 27 699 pas convertis) :
`director` → `direct/patient/agent` (7 474) ; `date of birth` → `naissance` (4 762), `bear/patient/moment` (13) ; `father` →
`parent/enfant/pere` (2 786), `parent/enfant/parent` (2) ; `date of death` → `mort` (2 351) ; `publication date` → `publication`
(2 168) ; `country of citizenship` → `nationalite` (1 737) ; `spouse` → `conjoint/epoux/epoux` (1 066), `marry/agent/patient` (23) ;
`place of birth` → `lieu_naissance` (910), `bear/patient/lieu` (34) ; `mother` → `parent/enfant/mere` (861) ; `educated at` →
`study/agent/lieu` (123) et 4 autres couples.

**La couverture** (dev, `data/jeux/pilote/generique/dev.resume.json`) : des 30 118 pas `follow` de la politique, 2 216 rendent « none »
(sautés, comme avec la table : le masque les interdit d'avance) ; des 27 903 autres, 27 324 sont exprimés en une sortie (97,9 %), 375 en
deux (alias 118, generalise 153, precise 101, dans 3), 204 ne le sont pas (0,7 %). Les 204, par raison :
- 85 « la table mêle plusieurs sorties ou plusieurs graphies » : la valeur en tête de la table additionne les comptes de plusieurs sorties
  (`study/agent/lieu` + `graduate/agent/origine` pour educated at) ou de plusieurs graphies, et aucune sortie seule ne la met en tête ;
- 71 « la valeur vient d'une graphie que le nœud n'a pas en sortie » : la table étend le nœud par les `alias` dans les deux sens ; un
  alias ENTRANT (« john the fearless duke of burgundy » est l'alias d'un autre nœud) n'est pas une sortie du nœud ;
- 34 « la sortie de la carte est au-delà des 48 sorties présentées » ;
- 14 « la valeur est dans une sortie de la carte, pas en tête ».
Par relation : place of birth 42, father 38, country of citizenship 20, mother 20, date of death 17, place of death 17, date of birth 14,
educated at 14. Exemples réels : « Who is the mother-in-law of Lollia Paulina? » (Caligula → Claudia Antonia : la table la trouve par une
graphie de « caligula ») ; « What nationality is Anne Of Burgundy's father? » (la table additionne England (1) et France (1) sur plusieurs
graphies).

Les comptes ne sont pas ceux de la table : la table additionne les sorties et les graphies. Effets mesurés sur le dev : même liste de
valeurs 26 888 / 27 324, même tête et autre liste 436 ; l'égalité en tête (deux valeurs au même compte, qui fait refuser la politique)
diffère dans 232 pas. La décision de la politique (répondre, refuser) est gardée telle quelle.

Les conversations et les dialogues : `recall director` de la politique relit, sans la table, le fait le plus récent dont la relation est
une sortie de la carte de director (les faits du tour portent le nom de la sortie suivie, `direct/patient/agent`) ; la clé d'un fait
présenté au réseau commence par le nom de sa sortie (« direct patient agent : Polish-Russian War »). Conversations du dev : 9 851 tours
convertis (la table : 9 972), phrase de la référence rendue depuis les pointeurs pour chacun.

**Ce que le réseau voit, sans la table** : aucun élément de relation de la table (la table présentait ses 28 relations comme éléments à
chaque état, et le sac de relations de chaque nœud) ; un nœud porte ses sorties (chacune un élément, son nom en jetons : « direct patient
agent », « lieu naissance ») et, comme second nom, la sortie par laquelle il a été atteint. Le réseau, les sortes d'action, le masque, la
phrase, les natures du monde B (un trait) sont ceux du v2.

### 2.2 Pas 2 — la valeur notée finit à une limite de phrase (fait)

**Le défaut** : `note` désigne deux intervalles de la question, la clé et la valeur ; rien ne contraignait la fin de la valeur. Conversation
1000351 du dev, tour 1 : « My favourite film is You'Ve Got To Walk It Like You Talk It Or You'Ll Lose That Beat. » ; le pilote v2 notait
« You'Ve Got To Walk It Like You Talk It Or You » (coupé devant « 'Ll ») ; au tour 20 il relisait ce fait et écrivait « (y:ou told me at turn
1) » — le seul défaut de provenance des 500 conversations.

**La règle** (`Etat.fins_de_valeur`, déterministe) : la valeur ne peut finir que sur un jeton suivi d'une limite de phrase ou de syntagme
(« . », « , », « ; », « : », « ! », « ? ») ou sur le dernier jeton. Dans cette question, la seule fin permise est « Beat » ; « You » (suivi de
« ' ») ne l'est pas. Le pilote (`_decider`) ne propose que les débuts qui ont une fin permise à moins de 64 jetons, puis ces fins ;
l'entraînement applique le même masque aux démonstrations qui portent la liste (`fins2`). Les 1 112 valeurs notées des conversations du
dev finissent toutes devant le « . » final : la règle n'en exclut aucune.

**La mesure** (modèle v2 inchangé, seule la règle ajoutée ; `pilote.calques-1m.note.conversations.jsonl`) : 2 phrases changent sur les
10 000 tours, les deux de la conversation 1000351 : au tour 1, « Noted: your favourite film is You'Ve Got To Walk It Like You Talk It Or
You'Ll Lose That Beat. » ; au tour 20, « Your favourite film is You'Ve Got To Walk It Like You Talk It Or You'Ll Lose That Beat (you told me at
turn 1). The director of You've Got to Walk It Like You Talk It or You'll Lose That Beat is Peter Locke. » Affirmations 1 000 / 1 000, tour
final exact 491 / 500 (la politique : 492), relu 500 / 500, provenance citée juste 500 / 500.

### 2.3 Pas 3 — les bornes de longueur (fait)

`QUESTION_MAX` (les jetons de la question lus par le réseau) était 96, `ETENDUE_MAX` (les jetons d'un intervalle désigné) 48. Mesures sur la
base de code (`code-et-tests.rkyv`, 8 095 noms distincts de calques) : le nom le plus long fait 44 jetons
(`test_chaque_fichier_ecrit_par_les_seules_regles_a_le_sens_et_le_texte_d_unparse`), 6 noms dépassent 32 jetons, aucun 48 ; la question de
code la plus longue fait 95 jetons (train : 82). Les bornes ne bloquaient donc encore aucun nom de cette base, à 1 et 4 jetons près.

Relevées à 64 et 128 (la table des positions en a 160). Coût : sur les 819 questions de code du dev et du test, `Etat.permis` (que domine
le calcul des intervalles résolubles) au premier pas et après le premier `resolve` : 21 044 intervalles résolubles dans les deux cas, 6,1 ms
par question à 64 contre 6,5 ms à 48 (même processus, mesures alternées : bruit). La séquence ne change pour aucune question existante.
Questions de code refaites avec le v2 : identiques (0 requête ni phrase changée sur 819) ; familles à un calque 716 / 719, deux calques
100 / 100.

Le seul échec du v2 qui n'est pas un échec de la politique (« What are the parameters of `test_chaque_fichier_…_d_unparse` (defined in
`poc/tests/test_code_python_rendu_regles.py`)? », 95 jetons) ne vient pas des bornes : le nom (44 jetons) et la question tiennent dedans ;
le pilote résout « texte » (un mot du nom entre deux « _ ») ; la question est plus longue que toutes celles de l'entraînement (82 au plus).

## 3. Ce qui reste

- L'entraînement sans table et les mesures du dev entier, des refus, de l'éditabilité, des dialogues, des conversations (en cours).
- Les sorties hors table (parent sans sexe, generalise, alias) : apportent-elles des réponses justes ? (à mesurer).

## 4. Les commits

- (ce commit) — `sorties.py`, conversion générique, masque de la valeur notée, bornes 64 / 128, tests (5), ce rapport.
