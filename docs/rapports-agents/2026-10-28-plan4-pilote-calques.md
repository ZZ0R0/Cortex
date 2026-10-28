# Plan 4 × plan 2 : le pilote dans les calques (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin), §9 (le pilote sur 2Wiki), §13 (le plan 2 fait dans le modèle texte) ;
conception et mesures en §14 du même document. Code : `poc/pilote/etat.py`, `demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`,
`mesurer.py` ; tests `poc/tests/test_pilote_calques.py`. Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **en cours** (pas 1 à 3 faits ; v1 mesuré ; v2 en entraînement, puis ses mesures et les 100 fiches de provenance).

## Chiffres bruts (état courant)

| vérification | résultat |
|---|---|
| tests `-k pilote` | 21 réussis, 7 sautés (ceux du pilote sur le code, sans leurs données dans l'arbre de test), dont `test_pilote_calques.py` 7 / 7 |
| témoin : un modèle d'avant le plan 2 (`pilote-1m-mondeB.pt`) avec le nouveau code, 3 000 questions du dev | requêtes et phrases **identiques 3 000 / 3 000** à l'ancien code corrigé d'un seul défaut (ci-dessous) ; 2 961 / 3 000 identiques à l'ancien code tel quel |
| conversion des 20 premières conversations du dev (399 tours) | couverture du masque hors pas vides **100 %** ; phrase de la référence rendue depuis les pointeurs **399 / 399** |
| conversion des 547 questions de code du dev | couverture **100 %** (1 766 pas, 0 hors masque, 0 résultat différent) ; phrase rendue depuis les pointeurs **547 / 547** |
| démonstrations du plan 2 (`data/jeux/pilote/calques/`) | conversations du train 119 849 tours, dialogues du train 69 162 tours, conversations du dev 9 972, code 3 885 / 547 / 272 ; couverture hors pas vides 100 % (dialogues 99,999 %) ; phrase de la référence rendue depuis les pointeurs : **tous** |
| référence remesurée avec la correction du genre (`pilote-1m-mondeB.pt`, dev entier, oracle du monde B) | exact **8 502 (67,6 %)** (avant la correction : 8 499) ; sur chemin 97,7 % ; refus justifiés / injustifiés 2 944 / 80 (2 941 / 82) ; défauts d'écriture 15,47 % (15,78 %) ; éditabilité (monde B, natures données à l'exécuteur) **99 / 100** |
| entraînement `pilote-calques-1m.v1` (1 990 799 paramètres, d 128, 4 couches) | 375 930 démonstrations (2Wiki monde B 167 073, conversations 119 849, dialogues 69 162, code 3 885 × 6), 3 274 de validation ; 8 époques de 136 à 229 s (carte partagée), meilleure validation à l'époque 6 (0,00446) |
| **v1, mesuré avec les règles du §2.3** (intervalle résoluble, verdict à sa place, « no result ») | (a) deux calques **100 / 100** (dev 68 / 68, test 32 / 32 ; modèle texte 79) ; familles à un calque : 700 / 719 (dev 465 / 479, test 235 / 240 ; modèle texte 390 / 479, 206 / 240) (paramètres 240 / 258 : le premier paramètre écrit « g » pour « graphe », §2.4) ; mêmes requêtes que la politique 547 / 547 (dev), 271 / 272 (test) · (b) 500 conversations : tour final exact **492 / 500** (politique 492), relu **500 / 500**, provenance **500 / 500** ; affirmations 1 000 / 1 000, corrections 112 / 112 · dev 2Wiki **8 496 (67,6 %)**, refus injustifiés 95 · éditabilité **100 / 100** · dialogues : second tour 2 483 (52,4 %), relu dans le calque 100 % |
| entraînement `pilote-calques-1m` (v2 : les démonstrations de code refaites, §2.3, §2.4) | en cours |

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

## 2. Le détail - `6c2d6a8` — pas 1 : l'état, le masque, le réseau, la conversion, 7 tests.
- `dafeaf0` — entraînement sur plusieurs jeux, mesures du plan 2.
- `cf7ad3c` — PLAN-REFLEXION §14 (conception, démonstrations).
- `15663ad` — rapport, `editabilite` transmet `--natures`.
- `b454887` — intervalles résolubles, verdict à sa place, « no result » ; test 8 / 8.
- `8a82026` — un nom de code d'une lettre se recopie.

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
La référence de 67,6 % est donc à remesurer avec la correction (pas 4).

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
1 caractère ; les 1 156 démonstrations recopient maintenant leur premier paramètre. L'entraînement v2 (en cours) part de ces démonstrations.

## 3. Ce qui reste

- Pas 3 : l'entraînement (taille petite d'abord : 05m puis 1m).
- Pas 4 : les trois tests de fin du §5 (a, b, c), la non-régression sur le dev de 2Wiki et l'éditabilité.

## 4. Les commits

- `6c2d6a8` — pas 1 : l'état, le masque, le réseau, la conversion, 7 tests.
- `dafeaf0` — entraînement sur plusieurs jeux, mesures du plan 2.
- `cf7ad3c` — PLAN-REFLEXION §14 (conception, démonstrations).
- `15663ad` — rapport, `editabilite` transmet `--natures`.
- `b454887` — intervalles résolubles, verdict à sa place, « no result » ; test 8 / 8.
- `8a82026` — un nom de code d'une lettre se recopie.
