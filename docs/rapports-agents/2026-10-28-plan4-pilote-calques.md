# Plan 4 × plan 2 : le pilote dans les calques (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin), §9 (le pilote sur 2Wiki), §13 (le plan 2 fait dans le modèle texte) ;
conception et mesures en §14 du même document. Code : `poc/pilote/etat.py`, `demonstrations.py`, `modele.py`, `entrainer.py`, `pilote.py`,
`mesurer.py` ; tests `poc/tests/test_pilote_calques.py`. Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : **en cours** (pas 1 fait : le code et ses tests).

## Chiffres bruts (état courant)

| vérification | résultat |
|---|---|
| tests `-k pilote` | 21 réussis, 7 sautés (ceux du pilote sur le code, sans leurs données dans l'arbre de test), dont `test_pilote_calques.py` 7 / 7 |
| témoin : un modèle d'avant le plan 2 (`pilote-1m-mondeB.pt`) avec le nouveau code, 3 000 questions du dev | requêtes et phrases **identiques 3 000 / 3 000** à l'ancien code corrigé d'un seul défaut (ci-dessous) ; 2 961 / 3 000 identiques à l'ancien code tel quel |
| conversion des 20 premières conversations du dev (399 tours) | couverture du masque hors pas vides **100 %** ; phrase de la référence rendue depuis les pointeurs **399 / 399** |
| conversion des 547 questions de code du dev | couverture **100 %** (1 766 pas, 0 hors masque, 0 résultat différent) ; phrase rendue depuis les pointeurs **547 / 547** |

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

## 2. Le détail (au fil du travail)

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

## 3. Ce qui reste

- Pas 2 : les démonstrations (2Wiki monde B déjà faites ; dialogues, conversations, code du plan 2), leur couverture.
- Pas 3 : l'entraînement (taille petite d'abord : 05m puis 1m).
- Pas 4 : les trois tests de fin du §5 (a, b, c), la non-régression sur le dev de 2Wiki et l'éditabilité.

## 4. Les commits

(au fil du travail)
