# PLAN-AGENT — de Cortex qui répond à Cortex qui converse et qui code

> Écrit le 27 octobre 2026 au soir, à la demande de l'utilisateur : « lis le pdf, comprends où je veux en venir, et fais-moi un grand
> plan d'action ; le but est à terme d'avoir un agent capable d'utiliser les calques de takalaya pour coder ».
> Sources lues : `docs/Architecture du projet LLM.pdf` (la conversation du 24 octobre 2026 sur l'architecture), `ROADMAP.md`,
> `LLM-COUCHES-SEGMENTEES.md`, `SPEC-ARCHITECTURE.md` (§4.6, §5.10, §5.11), `PLAN-INTELLECT.md` (§2.4, §7 phases 6 à 8, §8),
> `takalaya/MODELE.md`, `takalaya/REALISATION-FINALE.md`, `takalaya/roadmap/08-magasins-echelle.md`, `takalaya/code/src/layer.rs`.
>
> `✅` décidé · `🔸` proposé · `⬜` ouvert. **Tout ce document est `🔸` proposé** tant que l'utilisateur ne l'a pas validé partie par partie.

---

# 1. Où l'utilisateur veut aller (lu dans le PDF)

## 1.1 — Ce que dit le PDF, dans l'ordre de la conversation

1. **Un seul système, pas trois briques bon marché.** L'utilisateur refuse « trois algorithmes distincts, ultra spécialisés, ultra
   bas coût » (un lecteur, un raisonneur, un verbalisateur) : « on perd l'effet impressionnant d'un LLM ». Il veut **un modèle qui
   entend, comprend, interroge takalaya et répond**, comme un LLM vu de l'extérieur, mais dont le savoir est dans takalaya.
2. **Pas de LLM existant avec un harnais.** Le modèle est **créé de zéro, sur mesure, et entraîné avec takalaya** (« que les deux
   soient entraînés ensemble »).
3. **Le modèle interroge takalaya au fil de sa réflexion**, plusieurs fois, comme les modèles qui exposent leur raisonnement en texte.
4. **Enregistrer les trajectoires** (question → requêtes envoyées → ce que takalaya a rendu → réponse) pour en faire les données qui
   apprennent au modèle à poser les bonnes requêtes. L'utilisateur a précisé : le but n'est **pas** de mesurer l'apport de takalaya
   (99 % du savoir est dedans), c'est de **récolter les données d'entraînement du générateur de requêtes**.
5. **takalaya V3 : les calques dynamiques et imbriqués.** Un calque porte sa propre logique (ses règles, ses rôles, ses types). Un
   projet de code est un nœud composé de type *arbre de fichiers*, qui contient des fichiers, qui contiennent des fonctions, qui
   contiennent du code, jusqu'au plus petit idiome. Les défauts relevés dans le code actuel :
   - les rôles sont fixés, pas ajustables dynamiquement ;
   - un nœud composé n'est qu'un nœud, pas un calque : il ne peut pas contenir un fichier ;
   - qualités, comparatifs… sont propres aux nœuds ;
   - on ne peut pas imbriquer un calque dans un autre (le calque du fichier A dans le calque du projet X).
6. **Des interfaces unifiées, définies par un minimum de types, obéissant à des règles** que l'on écrit à la main au début, que
   l'ingestion détecte ensuite, et que **le modèle écrit lui-même** quand il découvre un format nouveau (une nouvelle langue, un
   nouveau langage).
7. **La taille et la machine** : un modèle plus petit qu'un LLM classique, entraînable sur le serveur (40 cœurs, 62 Go, RTX 5070 Ti
   16 Go). D'abord remplir takalaya, ensuite entraîner le modèle à s'en servir.
8. **Deux sortes de données** : un corpus d'ingestion pour remplir takalaya (texte, et code), un jeu de comportement pour entraîner le
   modèle (questions multi-sauts, conversations, trajectoires).

## 1.2 — L'écart avec ce qui a été décidé ensuite, et avec ce qui existe

**Ce qui a été décidé le 25 octobre (le « monde A », `PLAN-INTELLECT.md` §2.4, `✅`)** va dans l'autre sens que le PDF : pas de modèle
de langue entraîné de zéro, un lecteur déterministe, une politique à pointeur qui choisit, une sortie par gabarits. C'était le chemin le
plus court vers une mesure ; il a donné le POC actuel. **Ce plan propose de réviser le monde A vers la vision du PDF** : c'est une
décision de l'utilisateur (§8, décision 1).

**Ce qui existe le 27 octobre 2026, pièce par pièce** — c'est exactement les trois briques que le PDF refuse :

| Pièce actuelle | Ce qu'elle fait | Taille |
|---|---|---|
| Lecteur (spaCy + règles + lecteur par phrase + lecteur V2 au paragraphe) | texte → faits en base | V2 : 162 M |
| Répondeur (`compose.py` écrit à la main, ou le marcheur appris) | question → chemin dans takalaya → valeur | marcheur : 6,2 M |
| Interface générative v2 | faits → phrase anglaise | 52,6 M |

Elles sont entraînées séparément, sur des jeux séparés, et ne savent rien les unes des autres. Une question à laquelle aucune règle de
`compose.py` ne correspond n'a pas de réponse ; une conversation (« et sa mère ? ») n'est pas possible.

**Ce qui existe côté takalaya, comparé aux défauts du PDF** (lu dans le code le 27 octobre) :

- *Rôles fixés* : **déjà levé dans takalaya.** Un rôle est un nœud quelconque (`RoleId = NodeId`, D51) et les familles sont libres
  (D58). Ce qui est fixé, c'est **Cortex** : la liste de 100 relations du lecteur V2 (`ROLES_V2`) et les règles de `poc/ingestion/regles/`.
- *Un composé ne peut pas contenir un fichier* : **vrai.** Un composé est identifié par son squelette (hash-consing, D42) ; deux
  composés de même squelette sont le même nœud, où qu'ils apparaissent. Exemple : la ligne `b = a * 2` écrite dans deux fonctions
  différentes devient **un seul** nœud `affecter{cible: b, valeur: fois{a, 2}}` ; rien ne dit dans quelle fonction elle est.
- *Calques non imbriquables* : **vrai.** Un calque aujourd'hui (`layer.rs`) est un delta sans nom ni parent dans une pile
  `View { base, frozen: Vec<Layer>, open }` ; on lit en pliant la pile de haut en bas. Exemple réel du roadmap 08 : base
  `guitare →assoc→ corde 12 400`, v1 `+3`, v2 `luthier = 0`, v3 `micro +1` → la vue lit corde 12 403, luthier 0, micro 1. Il n'y a ni
  arbre, ni portée, ni nœud qui « ouvre » un calque.
- *Les calques ne sont pas utilisés* : le pont Python n'expose pas `View` (seulement `night`), et le POC écrit tout dans la base.

---

# 2. La cible, décrite par ce qu'on verrait

## 2.1 — Trois scènes qui disent « c'est fait »

**Scène 1 — la conversation sur le savoir.**

```
utilisateur : Who directed Amélie?
cortex      : Amélie was directed by Jean-Pierre Jeunet.
utilisateur : And his mother?
cortex      : Jean-Pierre Jeunet's mother is Paulette Jeunet.
utilisateur : Actually she was called Paule.
cortex      : Noted for this conversation: Jean-Pierre Jeunet's mother is Paule Jeunet. (The base still says Paulette Jeunet.)
```

Ce qui se passe derrière : « his » est résolu par la conversation (calque de la conversation, §5.5) ; chaque fait de la réponse vient
d'un nœud de takalaya dont on donne l'id ; la correction de l'utilisateur est écrite dans le calque de la conversation, pas dans la base.

**Scène 2 — la question sur du code.** Le dépôt `poc/` est ingéré dans takalaya.

```
utilisateur : Which functions use FORME_DATE?
cortex      : One: est_date in poc/ingestion/dates.py (line 14), via FORME_DATE.fullmatch(base).
```

Derrière : `FORME_DATE` est un nœud du calque `dates.py` ; une arête `référence` vient du corps de `est_date` ; la réponse est une
lecture, pas une lecture du texte du fichier.

**Scène 3 — la modification de code.**

```
utilisateur : Make est_date also accept a bare year like "d:1899".
cortex      : I changed the pattern of FORME_DATE to d:\d{4}(-\d{2}-\d{2})? in dates.py and added a test;
              poc/tests/test_dates.py: 4 passed.
```

Derrière : le modèle a écrit des **opérations sur le calque** du fichier (remplacer le nœud du motif, ajouter une fonction de test),
takalaya a rendu le fichier en texte (le chemin inverse du parsing), les tests ont tourné, et leur résultat est revenu au modèle.

## 2.2 — Les mesures qui décident (chacune avec son seuil)

| Ce qu'on mesure | Comment | Seuil |
|---|---|---|
| Fidélité | chaque nom, date, nombre de la réponse vient d'un nœud cité par la trace ; 200 réponses lues | 0 fait inventé lu |
| Justesse sur le savoir | `dev.sachable.json` (8 947 questions, tous les faits en base) | ≥ 90 % exact |
| Refus justes | questions dont un fait manque en base | ≥ 90 % de « je ne sais pas » nommant le manque |
| Conversation | 200 dialogues de 3 à 5 tours avec reprises (« et sa mère ? ») | ≥ 85 % de tours justes |
| Éditabilité | changer 100 faits en base, reposer les questions | ≥ 95 / 100 réponses suivent |
| Aller-retour du code | parser → takalaya → texte, sur tout `poc/` et `takalaya/code/src/` | 100 % des fichiers identiques octet pour octet |
| Questions sur du code | 300 questions (qui appelle f, où x est modifiée, quel type rend g) sur nos deux dépôts, corrigé calculé par l'analyseur | ≥ 90 % |
| Modifications de code | 100 demandes de modification avec un test qui les vérifie | ≥ 60 % des tests verts, puis ≥ 80 % |
| Comparaison honnête | les mêmes tâches avec un modèle ouvert de même taille sans takalaya (SmolLM2-360M) | Cortex devant sur fidélité et éditabilité ; écart mesuré sur la langue |

---

# 3. Le principe qui rend « entraînés ensemble » possible

## 3.1 — Ce qui ne marche pas : faire passer des gradients dans takalaya

takalaya est fait de comptes entiers et d'arêtes ; on ne dérive pas un compte. « Entraîner ensemble » ne peut donc pas vouloir dire
une rétropropagation à travers la base. Le PDF le dit aussi (§ « La non-différentiabilité »).

## 3.2 — Ce qui marche : takalaya dans la boucle, des deux côtés

- **Le modèle remplit takalaya.** Quand il lit un texte (ou un fichier de code), il produit des opérations d'écriture ; c'est ce que
  font aujourd'hui le lecteur V2 et les règles. Le banc (`banc_extracteur.py`) mesure ce qu'il a écrit.
- **Le modèle interroge takalaya pendant qu'il génère.** Il écrit une requête dans son propre flux ; la boucle d'inférence l'arrête,
  takalaya l'exécute, le résultat est inséré dans le flux, le modèle continue. Exemple de flux d'entraînement (les balises sont des
  jetons du vocabulaire) :

  ```
  <user> Who is the mother of the director of Amélie? </user>
  <q> director{of: Amélie} </q> <r> Jean-Pierre Jeunet #81234 </r>
  <q> mother{of: #81234} </q> <r> Paulette Jeunet #90311 </r>
  <say> The director of Amélie is Jean-Pierre Jeunet, whose mother is Paulette Jeunet. </say>
  ```

  La perte d'entraînement ne porte **pas** sur ce qui est entre `<r>` et `</r>` (c'est takalaya qui l'a écrit) : le modèle n'apprend
  jamais à produire un fait, seulement à le demander et à le dire.
- **takalaya donne la récompense** du renforcement : la réponse est-elle celle de la base, le refus est-il justifié, le test du code
  passe-t-il.
- **Changer la base change le modèle sans le réentraîner** : la scène 1 du §2.1 avec Paulette → Paule.

## 3.3 — Le « point B » du PDF : les trajectoires comme données

L'utilisateur veut enregistrer, à chaque réponse, quelles requêtes ont été faites et quels nœuds ont servi, pour en tirer les données
qui apprennent au modèle à poser les bonnes requêtes. Concrètement, trois sources de trajectoires, de la plus sûre à la plus large :

1. **Les chemins trouvés dans la base** : pour une question dont la réponse est connue, la recherche en largeur dans takalaya trouve
   le chemin (c'est déjà ce que fait `entrainer_marcheur.py`). Le chemin devient la suite de `<q>…</q><r>…</r>`.
2. **Le corpus réécrit** (l'idée qui relie l'ingestion et le modèle). Le jeu V2 aligne chaque phrase de Wikipédia sur ses faits
   Wikidata (`poc/data/jeux/wikidata-aligne/`, 11,9 M phrases de train). On réécrit la phrase avec la requête qui donne le fait :
   « Albert Camus was born on 7 November 1913. » devient
   `Albert Camus was born on <q> date of birth{of: Albert Camus} </q> <r> 1913-11-07 </r> 7 November 1913.`
   Des millions d'exemples où le modèle apprend, **en apprenant la langue**, à demander un fait au lieu de le mémoriser. C'est ce que
   fait Toolformer (Schick et al., 2023) avec une calculatrice ; ici l'outil est takalaya et l'annotation est déjà faite.
3. **Ses propres trajectoires** : le modèle répond, chaque trajectoire est jugée par takalaya (juste, refus justifié, test vert) ; les
   bonnes sont gardées pour l'imitation, toutes servent au renforcement.

**L'attribution, mesurée à chaque réponse** (ce que le PDF appelle la différence entre les poids de la question et de la réponse) :
pour chaque nom, date, nombre de la phrase, le nœud de takalaya dont il vient. Un mot factuel sans nœud est une invention : compté,
pénalisé, et la phrase retombe sur la relecture de l'interface v2 (`interface_verifier.py`, qui sert de juge).

---

# 4. Le chantier 1 : takalaya V3, les calques en arbre (Rust, assistant, CPU)

## 4.1 — Le calque devient un objet nommé, avec un parent

Aujourd'hui : une pile anonyme. Proposé : un **arbre**. Chaque calque a un id (un nœud de takalaya, donc nommable et liable), un
parent, un **type**, et ses deltas. Lire dans un calque = plier le chemin du calque à la racine (le pli existe déjà, il suit un chemin
au lieu d'une pile).

Exemple avec des valeurs, sur `poc/ingestion/dates.py` :

```
calque #L1  type: projet     nom: Cortex/poc           parent: base
calque #L2  type: fichier    nom: ingestion/dates.py   parent: #L1
calque #L3  type: fonction   nom: est_date             parent: #L2
  dans #L2 :  FORME_DATE →est→ motif{texte: "d:\d{4}-\d{2}-\d{2}"}
  dans #L3 :  base →est→ paramètre{type: str} ;  retour →est→ appel{fonction: fullmatch, objet: FORME_DATE, args: [base]} …
```

Chercher `FORME_DATE` depuis #L3 : absent de #L3, trouvé dans #L2 → c'est la portée de Python (local, puis englobant, puis global),
obtenue par le pli et rien d'autre.

## 4.2 — Le composé qui ouvre un calque (la « porte »)

Un composé peut porter une arête `ouvre →` vers un calque. Traverser `est_date` dans le calque du fichier, c'est pouvoir entrer dans
#L3. Un fichier est ainsi un nœud du calque du projet **et** un calque lui-même : le défaut 2 du PDF (§1.2) est levé.

## 4.3 — L'identité et l'occurrence : la décision la plus importante du chantier

Le problème, sur un cas : `b = a * 2` dans `calcul()` et dans `double()`.

- **Monde 1 — l'identité reste globale, l'occurrence est dans le calque.** Il y a **un** nœud `affecter{cible: b, valeur: fois{a, 2}}`
  dans la base ; chaque calque de fonction porte une arête d'occurrence vers lui (avec sa ligne). On peut demander « où apparaît
  `b = a * 2` ? » et recevoir les deux fonctions ; c'est le hash-consing actuel (D42), qui ne bouge pas. Mais `b` est le même nœud dans
  les deux fonctions : « où b est-elle modifiée ? » mélange les deux, sauf à toujours passer par le calque.
- **Monde 2 — le nom est local au calque.** `b` dans #L3 et `b` dans le calque de `double` sont deux nœuds différents, rattachés à un
  même symbole « b » ; les deux affectations sont deux composés différents. La portée est exacte, mais on perd « ces deux lignes sont
  identiques », et la base grossit d'un nœud par nom et par portée.

**Proposé `🔸` : le monde 2 pour les noms (variables, paramètres), le monde 1 pour la forme** — un composé `forme{…}` partagé, et une
occurrence locale qui pointe vers la forme. C'est l'ancrage déjà décidé pour les individus de prose (D46, `contexte: doc42`),
généralisé : une variable est un individu de sa portée. Le même mécanisme **règle le problème des homonymes de prose** sur lequel le
chantier d'ingestion a buté (PLAN §8.8 : deux « John Stafford » dans deux articles) : chaque article est un calque, ses mentions sont
locales, l'identité entre articles est un lien `alias` établi la nuit.

## 4.4 — Le schéma d'un calque : les types et les règles sont des nœuds

Chaque type de calque déclare, **dans takalaya, comme données**, ce qu'il accepte : ses types de nœuds, ses rôles, ses règles
(qu'est-ce qui peut contenir quoi, comment un nom se résout, ce qui compte comme égal). Exemple, le schéma `python_fonction` :

```
schéma python_fonction : contient {paramètre, instruction, fonction} ; rôles {type, défaut, cible, valeur, appelle, référence} ;
                         résolution des noms : local → parent (sauf `global`/`nonlocal`) ; ordre des instructions : significatif
schéma prose_article   : contient {phrase, mention} ; rôles = les 100 relations du lecteur V2 + agent, patient, moment… ;
                         ordre des phrases : significatif ; résolution d'une mention : article → alias de la base
```

Comme ce sont des nœuds, un schéma s'édite, se versionne dans un calque, et **peut être écrit par le modèle** (chantier 5). Les
qualités et comparatifs (défaut 3 du PDF) deviennent des rôles déclarés par le schéma au lieu d'être propres aux nœuds.

## 4.5 — Ce qu'il faut coder, dans l'ordre (chaque pas fini quand ses tests sont verts)

1. `LayerId`, l'arbre (parent, type, nom), le pli le long d'un chemin ; compatibilité : une pile actuelle = un arbre en ligne.
   Test : l'exemple guitare du roadmap 08 redonne 12 403 / 0 / 1 ; le pli à 3 étages reste sous 3× la lecture simple (T8.7).
2. La porte `ouvre`, la résolution des noms par portée. Test : `FORME_DATE` depuis `est_date` résolu dans `dates.py`.
3. L'occurrence locale et la forme partagée (§4.3). Test : `b = a * 2` dans deux fonctions = 1 forme, 2 occurrences, 2 `b`.
4. Les schémas comme nœuds, et leur vérification à l'écriture (une écriture qui viole le schéma du calque est refusée, avec son erreur).
5. La persistance de l'arbre dans l'archive mmap, et le pont Python (`View`, `Layer`, l'arbre, la porte, les schémas).
6. La consolidation de nuit par sous-arbre (fermer une conversation, fusionner un calque d'article dans la base).

Les décisions s'écrivent dans `takalaya/SPECS-A-CADRER.md` (D61 et suivantes), le plan dans un `takalaya/roadmap/11-calques-arbre.md`.

---

# 5. Le chantier 2 : le parsing structuré (Python, assistant, CPU)

## 5.1 — Un format = un schéma + un analyseur + un rendu

Pour chaque format : l'**analyseur** (texte → calques et composés), le **rendu** (calques → texte), et le test d'aller-retour. Le rendu
est ce qui rend la modification de code possible (scène 3) : on modifie le graphe, on rend le texte.

## 5.2 — Les trois niveaux du PDF

1. **Écrit à la main** (maintenant) : l'arbre de fichiers, Python (par le module `ast` de la bibliothèque standard, plus les
   commentaires et la mise en page par `tokenize` pour que l'aller-retour soit exact), JSON / TOML, Markdown, Rust ensuite (par
   `tree-sitter`), et **la prose** : l'ingestion actuelle devient le format `prose_article` (article → paragraphes → phrases → composés),
   chaque article dans son calque (§4.3).
2. **Détecté à l'ingestion** : un fichier d'un format inconnu mais régulier (un CSV, un journal de serveur) → la structure répétée
   est trouvée (colonnes, champs) et un schéma est proposé. Exemple : 10 000 lignes `2026-10-27 12:22:49 INFO pas 14000 perte 1.352`
   → schéma `ligne{date, heure, niveau, message}`.
3. **Écrit par le modèle** (chantier 5) : le modèle lit des exemples d'un format nouveau et écrit le schéma et les règles d'analyse,
   dans un calque ; l'aller-retour sur les exemples est le juge.

## 5.3 — Fini quand

- Aller-retour : `poc/` et `takalaya/code/src/` entiers, 100 % des fichiers identiques octet pour octet.
- Les 300 questions sur le code (§2.2) ont leur corrigé calculé par l'analyseur, et une lecture directe de takalaya (sans modèle) en
  répond 100 % : c'est la borne, comme `compose.py` l'est pour 2Wiki.
- La prose : la base 2Wiki reconstruite en calques d'articles ne régresse pas au banc (écrit juste ≥ 28 559, juste et lu ≥ 26 966) et
  les homonymes (§8.8) baissent.

---

# 6. Le chantier 3 : le modèle unique, Cortex (PyTorch, assistant, GPU)

## 6.1 — Ce qu'il remplace

Le lecteur, le répondeur et l'interface générative deviennent **un réseau**. Ses entrées et sorties sont des suites de jetons : la
langue, les requêtes `<q>…</q>`, les résultats `<r>…</r>`, les opérations d'écriture `<w>…</w>` (ingestion, calque de conversation,
modification de code). Les pièces actuelles ne sont pas jetées : elles fabriquent ses données (§3.3) et servent de témoins.

## 6.2 — L'architecture

- Un transformeur décodeur, entraîné de zéro, vocabulaire BPE de 32 000 jetons + les jetons de takalaya.
- **Les nœuds de takalaya sont des jetons à part entière** : un nœud cité (`#81234`) est représenté par son plongement calculé depuis
  la base (décomposition des PMI, `PLAN-INTELLECT.md` §2.4 pièce 1) passé dans une petite couche apprise. Changer la base change le
  plongement, sans réentraîner. C'est le « concept 1 » du PDF (le sous-graphe rendu en vecteurs) sous sa forme la plus simple ; le
  texte du résultat reste aussi dans le flux, pour l'audit.
- La boucle d'inférence : génération → `</q>` → exécution dans takalaya (pont Python, archive mmap : 23 µs l'ouverture) → insertion
  de `<r>…</r>` → reprise. Plusieurs requêtes par réponse, sans limite fixe.

## 6.3 — La taille, et ce que la machine permet (estimations)

Mesure de référence : l'interface v1 (52,6 M) s'est entraînée à 193 000 jetons/s, soit ≈ 6 × 10¹³ opérations par seconde utiles.
Au même rendement, le coût d'un entraînement est 6 × paramètres × jetons :

| Modèle | Jetons | Calcul | Durée estimée | Mémoire (AdamW, précision mixte ≈ 16 octets/paramètre) |
|---|---|---|---|---|
| 30 M (essai de la chaîne) | 0,6 G | 1 × 10¹⁷ | 30 min | < 1 Go |
| 125 M | 2,5 G | 1,9 × 10¹⁸ | 9 h | 2 Go |
| 350 M | 7 G | 1,5 × 10¹⁹ | 3 jours | 6 Go |
| 500 M | 10 G | 3 × 10¹⁹ | 6 jours | 8 Go |
| 1 B | 20 G | 1,2 × 10²⁰ | 23 jours | 16 Go : ne tient pas sans optimiseur 8 bits ou déchargement |

**Proposé `🔸` : viser 350 M à 500 M.** C'est la phase 8 déjà écrite (`PLAN-INTELLECT.md` §7, « monter à 500 M »). **Limite
dite franchement** : un modèle de 500 M entraîné de zéro ne codera pas comme les grands modèles. La thèse à mesurer est qu'un petit
modèle qui va chercher dans takalaya fait ce qu'un modèle de même taille sans takalaya ne fait pas (fidélité, éditabilité, questions
sur un dépôt qu'il n'a jamais vu) — d'où la comparaison avec SmolLM2-360M (§2.2).

## 6.4 — L'entraînement, en quatre temps

1. **La langue** : préentraînement sur un corpus de langue sous licence ouverte (FineWeb-Edu, `PLAN-INTELLECT.md` §3.4.1) **mêlé au
   corpus réécrit** du §3.3 (2) dès le départ, pour que demander un fait soit un réflexe appris avec la langue. Fini quand : perplexité
   et HellaSwag au niveau publié pour la taille (repère SmolLM-135M / 360M).
2. **Les trajectoires** : imitation sur les chemins trouvés dans la base (2Wiki train : 167 454 questions, `train.sachable.json`
   138 833), les questions générées depuis takalaya (`poc/jeux/generer.py`, en nombre illimité), MuSiQue, puis des **dialogues** à
   plusieurs tours fabriqués depuis ces chaînes (« et sa mère ? »), et les jeux d'instructions sous licence (§3.4.2).
3. **Le renforcement** : récompense de takalaya (réponse = valeur de la base ; refus justifié ; 0 mot factuel sans nœud ; test vert
   pour le code), petit coût par requête. Algorithme : GRPO (des groupes de réponses à une même question, comparées entre elles).
4. **Le code** (chantier 4) : les mêmes trois temps sur les calques de code.

Fini quand : les seuils du §2.2 sur le savoir et la conversation, sur des questions et des articles tenus à l'écart.

---

# 7. Les chantiers 4 et 5 : l'agent qui code, puis qui étend ses formats

## 7.1 — Le chantier 4 : coder dans les calques

- **Les opérations** : `<w>` sur un calque de fichier (créer, remplacer, déplacer un nœud ; renommer un symbole = changer une
  étiquette, toutes les occurrences suivent), puis le rendu en texte, puis l'exécution des tests dans un bac à sable, dont le résultat
  revient au modèle comme un `<r>`.
- **Les données** : nos deux dépôts (questions et modifications fabriquées depuis l'historique git : chaque commit est une modification
  avec un avant et un après — les commits de takalaya et de Cortex en donnent déjà plusieurs centaines) ; puis des dépôts Python sous
  licence permissive (licences à vérifier une par une, comme `PLAN-INTELLECT.md` §3.5).
- **Fini quand** : les seuils « questions sur le code » et « modifications » du §2.2.

## 7.2 — Le chantier 5 : écrire ses propres formats

Le modèle reçoit des exemples d'un format qu'il n'a jamais vu et écrit, dans un calque, le schéma et les règles d'analyse (§5.2
niveau 3). Fini quand : sur 10 formats tenus à l'écart (journaux, configurations, un petit langage maison), l'aller-retour est exact
sur 90 % des fichiers d'exemple.

---

# 8. L'ordre, les durées, et les décisions à prendre

## 8.1 — Deux voies en parallèle, qui se rejoignent

```
voie CPU (Rust + Python)                         voie GPU (PyTorch)
  takalaya V3 — calques en arbre (§4)  ──┐         Cortex 30 M → 125 M : la chaîne, sur le savoir actuel (§6)
  parsing : prose en calques, Python (§5) ─┤         corpus réécrit (§3.3), trajectoires 2Wiki, dialogues
                                          ├──▶     Cortex 350–500 M, conversation (§6.4)
  calque de conversation (SPEC §4.6)    ──┘         puis le code (§7.1), puis ses formats (§7.2)
```

| Étape | Contenu | Durée estimée | Dépend de |
|---|---|---|---|
| 0 | Mesurer le marcheur sur `dev.sachable.json` : le témoin à battre | 1 jour | — |
| 1 | takalaya V3 pas 1 à 3 (arbre, porte, occurrences) | 2 à 3 semaines | — |
| 2 | Cortex 30 M puis 125 M avec `<q>/<r>` sur 2Wiki (sans conversation) : la boucle d'inférence marche | 2 semaines | étape 0 |
| 3 | Corpus réécrit (11,9 M phrases) + préentraînement 125 M → 350 M | 3 à 4 semaines | étape 2 |
| 4 | takalaya V3 pas 4 à 6 (schémas, archive, pont) ; la prose en calques d'articles | 3 semaines | étape 1 |
| 5 | Conversation : calque de conversation, dialogues, renforcement | 3 semaines | étapes 3 et 4 |
| 6 | Python en calques, aller-retour exact, 300 questions sur le code | 3 semaines | étape 4 |
| 7 | L'agent qui code : opérations, rendu, tests, renforcement | 4 à 6 semaines | étapes 5 et 6 |
| 8 | Les formats écrits par le modèle | 3 semaines | étape 7 |

Total : de l'ordre de **six mois** de travail, en comptant que les chiffres d'une étape changent l'étape suivante.

## 8.2 — Les décisions qui reviennent à l'utilisateur

1. **Réviser le monde A** (`PLAN-INTELLECT.md` §2.4, décidé le 25 octobre : « pas de modèle de langue entraîné de zéro ») vers un modèle
   unique entraîné de zéro avec takalaya dans la boucle. Monde actuel : trois pièces séparées, gabarits, aucune conversation. Monde
   proposé : un réseau de 350–500 M, préentraîné sur la langue (≈ 3 à 6 jours de carte par essai), qui converse.
2. **La forme des requêtes du modèle** : en texte (`<q> mother{of: #81234} </q>`, lisible, auditable, c'est le proposé) ou directement
   en vecteurs (le modèle émet un vecteur, takalaya rend les nœuds les plus proches : le « concept 3 » du PDF, plus intime, invérifiable
   à l'œil). Proposé : le texte d'abord, les vecteurs en expérience mesurée ensuite.
3. **L'identité et l'occurrence** (§4.3) : monde 1, monde 2, ou le mixte proposé.
4. **La langue** : l'anglais d'abord (tous les jeux sont en anglais) ; le français ensuite par les étiquettes par langue de takalaya
   (étape 7, déjà codée).
5. **Le sort du chantier d'ingestion de prose** : il continue en fond (précision du lecteur V2 hors de 2Wiki, F1 sans filtre 0,729)
   ou il attend que la prose passe en calques d'articles (étape 4), qui change sa façon d'écrire.

## 8.3 — Les réponses de l'utilisateur (27 octobre 2026 au soir) `✅`

1. **Un seul modèle pour l'interaction, pas pour le remplissage.** La lecture de la demande de l'utilisateur, la réflexion avec takalaya
   et la génération ne font qu'un (des pièces qui s'assemblent sont admises : lecture du prompt, puis réflexion + génération) ; **le
   générateur n'est jamais séparé de l'interaction avec takalaya**. La « lecture » au sens de l'ingestion (remplir la base : lecteur V2,
   règles) reste à part. Ce qui remplace donc le marcheur + l'interface générative ; le §6.1 se lit ainsi.
2. **Le modèle reste au strict minimum** tant que la conception n'est pas prouvée : pas de préentraînement de plusieurs jours ; la taille
   minimale qui fait fonctionner la chaîne (de l'ordre de l'interface actuelle, 50 M, ou moins). Le redimensionnement (§6.3) vient après,
   quand tout est testé et approuvé. Le §6.4 temps 1 (la langue sur FineWeb-Edu) est reporté à ce moment-là.
3. **La forme des requêtes** : une convention, au choix de l'assistant — le texte (`<q> … </q>`, `takalaya/V3.md` F12).
4. **L'identité et l'occurrence** : les composés le gèrent déjà (ancrage D46, subsomption D47) ; la question du §4.3 n'avait pas lieu
   d'être. **Les calques imbriqués gèrent tout** : l'ancre d'un composé est son calque. La conception concrète de la V3 et ses features :
   `takalaya/V3.md`.
5. **Anglais ; Python** quand on passe au code.
6. **Le parsing structuré** : chaque objet de takalaya (calque, nœud, rôle, type) appartient à son corpus — rôles `fonction`, `variable`
   pour le code, `agent`, `director` pour la prose — et les calques sont des nœuds (`takalaya/V3.md` F1, F3).
7. **L'ingestion de prose** : « ok » au §8.2 point 5 — lu par l'assistant comme : elle attend le passage de la prose en calques
   d'articles (V3 F2), qui change sa façon d'écrire.
8. Rappel de l'utilisateur : hors la V3 de takalaya, les points du PDF ont déjà leur solution (lecteur appris, marcheur, interface,
   corpus aligné, trajectoires par recherche dans la base).
