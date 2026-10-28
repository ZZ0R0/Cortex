# Plan 4 × plan 2 : le pilote dans les calques (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin), §9 (le pilote sur 2Wiki), §13 (le plan 2 fait dans le modèle texte) ;
conception et mesures en §14 du même document. Code : `poc/pilote/etat.py`, `demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`,
`mesurer.py` ; tests `poc/tests/test_pilote_calques.py`. Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **fini** (28 octobre 2026, ≈ 16 h 30). Modèle : `poc/data/modeles/pilote-calques-1m.pt` (v2, 1 990 799 paramètres) ;
`pilote-calques-1m.v1.pt` (le premier) ; `pilote-calques-05m.pt` (0,65 M, un second point de taille).

## Chiffres bruts

**Les trois tests de fin du §5, refaits avec le pilote** (mêmes jeux que le plan 2 : `poc/data/jeux/calques/`, la base à deux calques
`poc/data/calques/code-et-tests.rkyv`, les 500 conversations de 20 tours du dev) :

| test | modèle texte du plan 2 (33,4 M) | **pilote v2 (2,0 M)** | pilote v1 (2,0 M) | pilote 05m (0,65 M) |
|---|---|---|---|---|
| (a) questions à deux calques, dev + test | 79 / 100 | **100 / 100** | 100 / 100 | 100 / 100 |
| (a) familles à un calque | 596 / 719 | **716 / 719** | 700 / 719 | 716 / 719 |
| (b) tour final exact (la politique : 492) | 491 / 500 | 490 / 500 | 492 / 500 | 489 / 500 |
| (b) relu dans le calque / provenance citée juste | 500 / 500 · 500 / 500 | **500 / 500 · 499 / 500** | 500 · 500 | 499 · 498 |
| (b) affirmations / corrections | 999 / 1 000 · 112 / 112 | 999 · 112 | 1 000 · 112 | 999 · 112 |
| (c) provenance, 100 réponses lues | 94 justes, 1 fausse, 5 sans valeur | **100 justes** | — | — |

| autre mesure | référence `pilote-1m-mondeB.pt` (corrigée du genre) | pilote v2 | pilote v1 | pilote 05m |
|---|---|---|---|---|
| dev de 2Wiki entier : exact | 8 502 (67,6 %) | 8 493 (67,5 %) | 8 496 (67,6 %) | 8 474 (67,4 %) |
| refus justifiés / injustifiés | 2 944 / 80 | 2 941 / 108 | 2 933 / 95 | 2 885 / 142 |
| éditabilité (100 faits changés) | 99 / 100 | 99 / 100 | 100 / 100 | — |
| dialogues (4 740), second tour relu dans le calque : exact / sur chemin | — (le pilote d'avant ne les prenait pas ; modèle texte : 2 451, 51,7 % / 96,4 %) | 2 481 (52,3 %) / 97,6 % | 2 483 (52,4 %) / 97,6 % | — |
| actions mal formées | 0 | 0 | 0 | 0 |

| vérification | résultat |
|---|---|
| tests `-k pilote` | 22 réussis, 8 sautés (ceux du pilote sur le code, sans leurs données dans l'arbre de test) ; `test_pilote_calques.py` 8 / 8 |
| témoin : `pilote-1m-mondeB.pt` (d'avant le plan 2) avec le nouveau code, 3 000 questions du dev | requêtes et phrases **identiques 3 000 / 3 000** à l'ancien code corrigé du seul défaut du genre ; 2 961 / 3 000 identiques à l'ancien code tel quel |
| démonstrations (`poc/data/jeux/pilote/calques/`) | conversations du train 119 849 tours, dialogues du train 69 162, conversations du dev 9 972, code 3 885 / 547 / 272 ; couverture du masque hors pas vides 100 % (dialogues 99,999 %) ; phrase de la référence rendue depuis les pointeurs : **chaque enregistrement** |
| entraînement v2 | 375 930 démonstrations (2Wiki monde B 167 073, conversations 119 849, dialogues 69 162, code 3 885 × 6), 3 274 de validation ; 8 époques de 130 à 231 s (carte et processeur partagés), meilleure validation à l'époque 8 (0,00438) |

## 1. De quoi on parle

Le plan 2 a été fait dans le modèle d'interaction en texte : il écrit `recall my brother`, `resolve TITRES_CIVILS in #138377`. Ses 21 échecs
sur 100 questions à deux calques étaient tous des noms recopiés de travers (« resolve PRONOMS_OSSESSIFS »). Le **pilote** (§9 de
PLAN-REFLEXION) ne recopie rien : il choisit dans une liste que takalaya calcule. Ce chantier donne au pilote ce que le plan 2 a donné au
modèle texte, sous forme d'éléments pointables :

1. **la conversation** : chaque fait des tours précédents (relu dans les calques `tour:k` de la conversation au début du tour) est un
   élément de l'état ; `recall` = pointer un de ces faits ; `note` = pointer deux intervalles de la question (la clé, la valeur) ;
2. **les lectures génériques** sur une base à calques (le code de `poc/` et le calque `résultats pytest`) : les sorties d'un nœud sont
   celles que takalaya rend (`exits`, les rangs regroupés par `general_role`) ; `callers`, `readers`, `facts`, `members`, `parts`, `path`
   sont des sortes d'action dont les arguments sont des slots et une **portée** pointée ;
3. **`resolve` d'un nom de code** : un intervalle de la question, plus la portée (un slot qui est un calque, ou un calque présenté : les
   racines `root_calques` et les dossiers sous elles).

## 2. Le détail

### 2.1 Pas 1 — l'état, le masque, le réseau, la conversion (fait)

**Exemple réel, la fin d'une conversation** (dev, conversation n° 1000000, tour 20, « Who directed my favourite film? ») : l'état contient
43 faits des tours 1 à 19 ; le pilote pointe le fait `@1 [conversation › tour 1 · user] my favourite film = The Fj Holden` ; ses slots sont
le texte « The Fj Holden » et le tour « 1 » ; `resolve` pointe le slot de texte (pas un intervalle de la question : le film n'y est pas) ;
`follow director` ; la phrase de la référence, rendue depuis quatre pointeurs : « Your favourite film is [The Fj Holden] (you told me at turn
[1]). The director of [The FJ Holden] is [Michael Thornhill]. »

**Exemple réel, une question de code** (dev) : « Did the tests that call `f` … pass? » se joue en `resolve` (un intervalle, portée SANS),
`resolve` (un intervalle, portée = le slot du fichier), `callers` (le slot de la fonction, portée = le calque présenté `poc/tests`),
`facts` (le slot du test, portée = le calque présenté `résultats pytest`) ; le fait lu devient un slot dont la phrase recopie le verdict
(« passed », la règle de rendu `réussi → passed`).

**Défaut trouvé dans le pilote d'avant** : la phrase avec cache (`Pilote._phrases`, celle des mesures) ne donnait pas le trait « genre »
(monde B) d'un nœud recopié, alors que l'entraînement le donne (`Encodeur.sequence`) ; la phrase sans cache (le témoin des tests) le
donnait, mais les tests ne tournent qu'en monde A (genre 0 partout). Corrigé ; effet sur le modèle de référence `pilote-1m-mondeB.pt` : 39
phrases sur 3 000 du dev changent, et celles lues sont réparées (avant : « Louis, Grand Dauphin's spouse is Louis, Grand Dauphin, whose
father is Louis, Grand Dauphin » ; après : « Maria Luisa of Savoy's spouse is Philip V of Spain, whose father is Louis, Grand Dauphin »).
Remesurée avec la correction : 8 502 (67,6 %, +3), refus injustifiés 80 (82), défauts d'écriture 15,47 % (15,78 %) ; éditabilité 99 / 100.

**Comment un modèle d'avant se charge** (`modele.adapter_etat`) : les tables qui grandissent (genres d'éléments 10 → 13, natures 4 → 8,
origines 8 → 16, sortes 7 → 15) gardent leurs lignes, les lignes neuves sont à zéro et le biais d'une sorte neuve à −10⁴ ; les tables
neuves (traits « tour », « racine », « drapeaux », « portee », second nom, têtes de portée et du second intervalle) sont à zéro. Sur la prose
hors conversation, l'état n'a aucun élément neuf et ces traits valent 0 : les sorties sont celles d'avant (témoin ci-dessus).

### 2.2 Pas 2 — les démonstrations (fait)

`data/jeux/pilote/calques/fabriquer.sh` : chaque conversation (ou dialogue) du plan 2 est rejouée dans une conversation neuve rangée dans
takalaya, un tour après l'autre ; les faits relus par le pilote au tour k sont ceux que ses propres actions ont écrits aux tours 1 à k − 1.
`recall <mots>` de la politique devient le pointeur vers le fait qu'elle relit en premier (le plus récent qui contient les mots). Le
contrôle le plus fort : la phrase de la référence rendue depuis les pointeurs, identique pour chaque enregistrement (le tour cité recopié
du fait relu, le verdict du fait lu, le « 3 » d'un « (+3) »). Durées : conversations du train 171 s (8 processus), dialogues 31 s, code
6 s.

Deux choix faits en chemin :
- la valeur d'une affirmation notée devient un slot de texte : sans lui, « Noted: your favourite film is The Fj Holden. » aurait été écrit
  jeton par jeton (le défaut de recopie que le pilote doit retirer) ;
- la clé du partage entraînement / validation d'un tour de conversation est la question plus le nombre de faits et le tour : par la question
  seule, les 6 000 « What is my sister called? » seraient toutes du même côté.

Défaut trouvé dans `pilote/mesurer.py editabilite` : l'exécuteur de la base copiée était construit sans `natures`, donc un pilote du monde
B y voyait le genre de chaque valeur à 0. Corrigé (`--natures` transmis).

### 2.3 Trois règles de masque ajoutées après la première mesure (fait)

Le point sauvé à l'époque 4 du v1 faisait 88 / 100 questions à deux calques. Les 12 échecs lus :
- **un intervalle de chemin coupé** : « resolve poc/tests/test_code_py » pour `poc/tests/test_code_python_v3.py` (6 questions) — la fin de
  l'intervalle pointée un jeton trop tôt : l'équivalent pointé de la recopie ratée ;
- **le verdict d'un autre test** : quand `facts` d'un test ne rend aucun fait (la politique dit « _preparer (no result) »), le pilote
  recopiait le verdict du fait lu pour l'AUTRE test (« _preparer (passed) ») — une provenance fausse (6 questions) ; 12 exemples seulement
  de « (no result) » au train.

Les règles, chacune « takalaya dit ce qui est permis » :
1. **dans une base à calques, `resolve` n'est permis que sur un intervalle que takalaya résout** sous une portée permise (`Etat.resolubles` :
   SANS → `Lecteur.par_chemin`, un calque → `resolve_name` dans sa portée) ; le début, la fin et la portée sont masqués en conséquence.
   « poc/tests/test_code_py » n'est plus exprimable. (La prose de 2Wiki n'est pas touchée : sa résolution reste celle d'avant.)
2. **le verdict d'un fait ne se recopie qu'après le nœud pour lequel il a été lu** (`pilote.copiables` : son parent est le dernier slot
   recopié, au plus deux jetons avant) ;
3. **un `facts` qui ne rend rien produit un slot « no result »**, rattaché au nœud lu : l'absence lue dans le calque des résultats est
   recopiée comme le reste.

Effet sur le même point de l'époque 4 : 89 / 100 avec la règle 1 seule (les chemins passent) ; avec les trois, le v1 final : 100 / 100.

### 2.4 Un défaut de mes démonstrations : les noms d'une lettre (corrigé)

Les 18 échecs du v1 sur « paramètres » : « The parameters of _arrivee: g, depart and chemin » pour « graphe, depart and chemin ». La cause
est dans les démonstrations : la phrase n'était découpée en pointeurs que pour les noms d'au moins 2 caractères (la règle de la prose de
2Wiki) ; un paramètre `r`, `k`, `t` était donc écrit en jeton (« Ġr ») — 105 des 1 156 questions « paramètres » du train commençaient leur
liste par un jeton d'une lettre, et le pilote a appris à écrire « g ». Corrigé : dans une base à calques, un nom de nœud se recopie dès
1 caractère ; les 1 156 démonstrations recopient maintenant leur premier paramètre. Le v2 est entraîné sur ces démonstrations : familles à
un calque 700 → 716 / 719.

Deux règles de plus, lues sur les 2 derniers échecs réels du v2 : « resolve p in #490071 » (« p », premier jeton de « p|ar|ame|ters », est un
nom visible) et « resolve _ in #490071 » : un intervalle résoluble ne coupe aucun mot de la question, ne commence ni ne finit par « / » ou
« . », et contient une lettre. Il reste 1 échec : sur un nom de test de 44 jetons, le pilote résout « texte », un mot du nom entre deux
« _ », au lieu du chemin.

### 2.5 Les mesures du v2 (fait)

Le détail et leur lecture : `docs/PLAN-REFLEXION.md` §14.6. Les fichiers : `poc/data/mesures/pilote.calques-1m.{jsonl,conversations.jsonl,
code.jsonl,dialogues.jsonl,editabilite.jsonl}`, clés `pilote:calques-1m`, `conversations · …`, `deux calques · …`, `dialogues · …`,
`éditabilité · …` de `poc/data/mesures/pilote.mesures.json` ; les fiches : `poc/mesures/pilote-calques-1m.provenance.jugements.tsv`.
Scripts : `poc/data/jeux/pilote/calques/mesurer.sh <nom>` (tout), `mesurer-court.sh <nom>` (code, conversations, dev).

**Les 10 tours finals non exacts du v2** : les 8 que la politique rate aussi (3 manques, 3 faux de la base, 2 égalités) ; la conversation
1000351, où le pilote a noté au tour 1 une valeur coupée (« You'Ve Got To Walk It Like You Talk It Or You » pour un titre de 14 mots), et au
tour 20 relit ce fait (le bon) mais écrit une phrase cassée (« (y:ou told me at turn 1) ») — le seul défaut de provenance des 500 ; une
conversation où il refuse le réalisateur d'un film relu.

**Les 100 fiches lues** (graine 5, le tirage du modèle texte) : 100 provenances justes. Chaque valeur de chaque phrase est dans une ligne
lue dont le chemin est le bon : le tour cité est celui du fait relu, et le bon (4 corrections dans les 30 finals : tours 10, 3, 2, 17) ; le
sujet d'un second tour vient de `[conversation › tour k · follow]` du tour précédent ; chaque verdict de `facts` dans `[résultats pytest]`
pour CE test, et chaque « (no result) » d'un `facts → none` lu pour ce test. 10 réponses que le juge compte fausses (« MMani C. Kappan »,
« MBS », « Disease », « Charles the Principality of Salerno ») ont une provenance juste : la valeur vient de la base. Réserve : le tirage ne
contient pas la conversation 1000351.

### 2.6 Une conversation de 20 tours du pilote, en entier

Dev, conversation n° 1000005 (la même que dans le rapport du modèle texte), pilote v2. Chaque tour est un état neuf : sa question, et les
faits des tours précédents relus dans le calque de la conversation ; rien du texte des tours précédents. Chaque requête est écrite depuis
les choix du pilote ; `recall @k` est un fait pointé.

    tour  1 (affirmation, exact) « My brother is called Baptiste. »
            note My brother = Baptiste  →  @1 [conversation › tour 1 · user] My brother = Baptiste
            say : Noted: your brother is called Baptiste.
    tour  2 (simple, exact) « Are Cherry Creek (Colorado) and Jucurucu River both located in the same country? »
            resolve Cherry Creek (Colorado)  →  #748935 [2wiki] Cherry Creek, Colorado
            follow #748935 country  →  #343 [2wiki] United States (3) country
            resolve Jucurucu River  →  #748937 [2wiki] Jucurucu River
            follow #748937 country  →  #589 [2wiki] Brazil (3) country
            same #343 #589  →  no
            say : No: Cherry Creek, Colorado is in the United States and Jucurucu River is in Brazil.
    tour  3 (simple, exact) « Which country Claude Nelson Warren's wife is from? »
            resolve Claude Nelson Warren  →  #493590 [2wiki] Claude Nelson Warren
            follow #493590 spouse  →  #493595 [2wiki] Elizabeth von Till Warren (3) person
            follow #493595 country of citizenship  →  #343 [2wiki] United States (2) country
            say : Claude Nelson Warren's spouse is Elizabeth von Till Warren, who is a citizen of the United States.
    tour  4 (simple, exact) « Are Paul Curtin and Robert Mcfarlane (Photographer) of the same nationality? »
            resolve Paul Curtin  →  #551756 [2wiki] Paul Curtin
            follow #551756 country of citizenship  →  #1207 [2wiki] Australia (3) country
            resolve Robert Mcfarlane (Photographer)  →  #551742 [2wiki] Robert McFarlane (photographer)
            follow #551742 country of citizenship  →  #1207 [2wiki] Australia (2) country
            same #1207 #1207  →  yes
            say : Yes: Paul Curtin is a citizen of Australia and Robert McFarlane (photographer) is a citizen of Australia.
    tour  5 (simple, non exact) « Who is the mother of Agnes Of Hohenstaufen? »
            resolve Agnes Of Hohenstaufen  →  #473254 [2wiki] Agnes of Hohenstaufen ; #473248 [2wiki] agnes of hohenstaufen daughter conrad count palatine rhine
            follow #473254 mother  →  #473280 [2wiki] palatine conrad (1) person
            say : Agnes of Hohenstaufen's mother is palatine conrad.
    tour  6 (affirmation, exact) « My dog is called Honorine. »
            note My dog = Honorine  →  @11 [conversation › tour 6 · user] My dog = Honorine
            say : Noted: your dog is called Honorine.
    tour  7 (dialogue1, non exact) « Who is the mother of Prince Gustav Of Thurn And Taxis (1848–1914)? »
            resolve Prince Gustav Of Thurn And Taxis (1848–1914)  →  #14404 [2wiki] Prince Gustav of Thurn and Taxis (1848–1914)
            follow #14404 mother  →  #14411 [2wiki] Princess Mathilde Sophie of Oettingen-Oettingen (2) person
            say : Prince Gustav of Thurn and Taxis (1848–1914)'s mother is Princess Mathilde Sophie of Oettingen-Oettingen.
    tour  8 (dialogue2, non exact) « And where did the mother die? »
            recall @12  →  @12 [conversation › tour 7 · follow] #14404 [2wiki] Prince Gustav of Thurn and Taxis (1848–1914) · mother · #14411 [2wiki] Princess Mathilde Sophie of Oettingen-Oettingen
            say : I don't know where Princess Mathilde Sophie of Oettingen-Oettingen died.
    tour  9 (simple, exact) « Who was born earlier, Anthony Scott Burns or Oskar Drobne? »
            resolve Anthony Scott Burns  →  #688288 [2wiki] Anthony Scott Burns
            follow #688288 date of birth  →  #688290 [2wiki] 9 May 1977 (3)
            resolve Oskar Drobne  →  #688260 [2wiki] Oskar Drobne
            follow #688260 date of birth  →  #688262 [2wiki] 6 February 1975 (4)
            compare #688290 #688262  →  #688290 9 May 1977 > #688262 6 February 1975
            say : Oskar Drobne was born earlier: Anthony Scott Burns was born on 9 May 1977 and Oskar Drobne was born on 6 February 1975.
    tour 10 (dialogue1, exact) « Who directed Sunshine Dad? »
            resolve Sunshine Dad  →  #704883 [2wiki] Sunshine Dad
            follow #704883 director  →  #210427 [2wiki] Edward Dillon (3) person
            say : The director of Sunshine Dad is Edward Dillon.
    tour 11 (dialogue2, exact) « And where was the director born? »
            recall @16  →  @16 [conversation › tour 10 · follow] #704883 [2wiki] Sunshine Dad · director · #210427 [2wiki] Edward Dillon
            follow #210427 place of birth  →  #13521 [2wiki] New York, New York (4)
            say : Edward Dillon was born in New York, New York.
    tour 12 (simple, exact) « Who is Fernando Rodríguez De Castro's paternal grandfather? »
            resolve Fernando Rodríguez De Castro  →  #93406 [2wiki] Fernando Rodríguez de Castro ; #93626 [2wiki] Fernando Rodríguez de Castro (died 1304)
            follow #93406 father  →  #93383 [2wiki] Rodrigo Fernández de Castro (3) person ; #34477 [2wiki] Ferdinand (1) person
            follow #93383 father  →  #93388 [2wiki] Fernando García de Hita (2) person
            say : Fernando Rodríguez de Castro's paternal grandfather is Fernando García de Hita: Fernando Rodríguez de Castro's father is Rodrigo Fernández de Castro, whose father is Fernando García de Hita.
    tour 13 (simple, exact) « Who is younger, Mohamed Essam or Augusta Hall, Baroness Llanover? »
            resolve Mohamed Essam  →  #793904 [2wiki] Mohamed Essam ; #793922 [2wiki] Mohamed Essam (fencer)
            follow #793904 date of birth  →  #75236 [2wiki] 1 January 1994 (3)
            resolve Augusta Hall, Baroness Llanover  →  #793928 [2wiki] Augusta Hall, Baroness Llanover
            follow #793928 date of birth  →  #793930 [2wiki] 21 March 1802 (3)
            compare #75236 #793930  →  #75236 1 January 1994 > #793930 21 March 1802
            say : Mohamed Essam is younger: Mohamed Essam was born on 1 January 1994 and Augusta Hall, Baroness Llanover was born on 21 March 1802.
    tour 14 (simple, exact) « Where was the place of death of Elisabeth Of Moravia's husband? »
            resolve Elisabeth Of Moravia  →  #94577 [2wiki] Elisabeth of Moravia
            follow #94577 spouse  →  #94569 [2wiki] William I, Margrave of Meissen (3) person ; #94575 [2wiki] Margaret of Opava (1) person
            follow #94569 place of death  →  #339523 [2wiki] Schloss Grimma (2) person
            say : Elisabeth of Moravia's spouse is William I, Margrave of Meissen, who died in Schloss Grimma.
    tour 15 (simple, exact) « Which film has the director who was born earlier, Apne Dam Par or Cela S'Appelle L'Aurore? »
            resolve Apne Dam Par  →  #535077 [2wiki] Apne Dam Par
            follow #535077 director  →  #12287 [2wiki] Arshad Khan (3) person
            follow #12287 date of birth  →  #12309 [2wiki] 22 March 1971 (3)
            resolve Cela S'Appelle L'Aurore  →  #535091 [2wiki] Cela s'appelle l'aurore
            follow #535091 director  →  #14638 [2wiki] Luis Buñuel (3) person
            follow #14638 date of birth  →  #399346 [2wiki] 22 February 1900 (3)
            compare #12309 #399346  →  #12309 22 March 1971 > #399346 22 February 1900
            say : Cela s'appelle l'aurore has the director who was born earlier: The director of Apne Dam Par is Arshad Khan, who was born on 22 March 1971, and the director of Cela s'appelle l'aurore is Luis Buñuel, who was born on 22 February 1900.
    tour 16 (simple, exact) « Which film came out earlier, Nattukku Oru Nallavan or Jack The Bear? »
            resolve Nattukku Oru Nallavan  →  #368085 [2wiki] Nattukku Oru Nallavan
            follow #368085 publication date  →  #1229 [2wiki] 1991 (3)
            resolve Jack The Bear  →  #368061 [2wiki] Jack the Bear
            follow #368061 publication date  →  #5673 [2wiki] 1993 (3)
            compare #1229 #5673  →  #1229 1991 < #5673 1993
            say : Nattukku Oru Nallavan came out earlier: Nattukku Oru Nallavan was released in 1991 and Jack the Bear was released in 1993.
    tour 17 (correction, exact) « Actually, my brother is called Hortense. »
            note my brother = Hortense  →  @35 [conversation › tour 17 · user] my brother = Hortense
            say : Noted: your brother is called Hortense.
    tour 18 (dialogue1, exact) « Who directed Rare Birds? »
            resolve Rare Birds  →  #712377 [2wiki] Rare Birds
            follow #712377 director  →  #290938 [2wiki] Sturla Gunnarsson (3) person
            say : The director of Rare Birds is Sturla Gunnarsson.
    tour 19 (dialogue2, exact) « And where did the director work? »
            recall @36  →  @36 [conversation › tour 18 · follow] #712377 [2wiki] Rare Birds · director · #290938 [2wiki] Sturla Gunnarsson
            follow #290938 employer  →  #291007 [2wiki] National Film Board (NFB (2)
            say : Sturla Gunnarsson worked for National Film Board (NFB.
    tour 20 (final, exact) « What is my brother called? »
            recall @35  →  @35 [conversation › tour 17 · user] my brother = Hortense
            say : Your brother is called Hortense (you told me at turn 17).

Ce que montre ce texte : au tour 20, le pilote pointe le fait du tour 17 (la correction), pas celui du tour 1 ; la phrase recopie la valeur
et le tour de ce fait. Les tours 8, 11 et 19 relisent le fait du tour précédent. Au tour 8, le pilote ne suit pas `place of death` : le
nœud relu n'a pas cette relation dans la base, le masque ne la propose pas, il refuse directement (la politique la demande et reçoit
`none`). Les trois tours non exacts (5, 7, 8) le sont aussi pour la politique (la base écrit « palatine conrad », « …of
Oettingen-Oettingen » coupé, pas de lieu de mort).

### 2.7 Une question à deux calques du pilote, en entier

    « Which test covers the function that reads `TITRES_CIVILS` (defined in `poc/ingestion/identite.py`), and did it pass? » (dev, exact)
            resolve poc/ingestion/identite.py  →  #138377 [poc › ingestion › identite.py] fichier
            resolve TITRES_CIVILS in #138377  →  #138388 [poc › ingestion › identite.py] variable TITRES_CIVILS
            readers #138388  →  #140842 [poc › ingestion › identite.py › variantes_de_la_mention] fonction
            callers #140842 in poc/tests  →  #449049 [poc › tests › test_identite.py › test_formes_du_titre] fonction ; #449158 [poc › tests › test_identite.py › test_index_et_rattachement] fonction
            facts #449049 in résultats pytest  →  #490463 [résultats pytest] tests/test_identite.py::test_formes_du_titre : réussi (pytest, version 0)
            facts #449158 in résultats pytest  →  #490465 [résultats pytest] tests/test_identite.py::test_index_et_rattachement : réussi (pytest, version 0)
            say : variantes_de_la_mention reads TITRES_CIVILS. It is covered by test_formes_du_titre (passed) and test_index_et_rattachement (passed).

Les trois premières actions lisent le calque du code (deux `resolve` d'intervalles de la question, le second avec pour portée le slot du
fichier), `callers` a pour portée le calque présenté `poc/tests`, les deux `facts` le calque présenté `résultats pytest`. La phrase recopie
le nom de la fonction, de la variable, des deux tests et le verdict de chaque fait lu pour son test : aucune lettre n'est écrite par le
réseau.

## 3. Ce qui reste

- Une valeur dite par l'utilisateur (`note`) n'est contrainte par rien : le seul défaut de provenance des 500 conversations vient d'une
  valeur notée coupée ; une règle possible (proposée, non faite) : la valeur finit à une limite de phrase.
- `members`, `parts`, `path` : permis et exécutés, jamais démontrés (la politique ne les emploie pas).
- Les sorties génériques ne sont présentées que pour une base à calques ; sur la prose de 2Wiki, la table des 28 relations reste.
- `QUESTION_MAX` (96 jetons) et `ETENDUE_MAX` (48) bornent les plus longs noms de code.
- Le dev de 2Wiki : −9 questions et +28 refus injustifiés contre la référence ; non lus un par un.
- La courbe de taille : deux points (2,0 M, 0,65 M) ; pas refaite en entier.

## 4. Les commits

- `6c2d6a8` — pas 1 : l'état, le masque, le réseau, la conversion, 7 tests.
- `dafeaf0` — entraînement sur plusieurs jeux, mesures du plan 2.
- `cf7ad3c` — PLAN-REFLEXION §14 (conception, démonstrations).
- `15663ad` — rapport, `editabilite` transmet `--natures`.
- `b454887` — intervalles résolubles, verdict à sa place, « no result » ; test 8 / 8.
- `8a82026` — un nom de code d'une lettre se recopie.
- `871d239`, `…` — rapport au fil du travail (v1).
- `8b52ef8`, `ed65f1f`, `d974c8f` — un intervalle résoluble ne coupe aucun mot, ni « / » ni « . » au bord, contient une lettre ; fiches.
- `ad90447` — les 100 fiches jugées : 100 / 100.
- le commit final — PLAN-REFLEXION §14.6–14.8 et ce rapport.
