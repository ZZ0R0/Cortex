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

## 8.4 — La discussion sur la polyvalence : les réponses de l'utilisateur (28 octobre 2026) `✅`

Préparation (état de l'art chiffré, mesures, objections) : `docs/recherche/polyvalence-preparation.md`.

1. **La cible de la première version : le code.** L'agent modifie et compose du code Python dans les calques de takalaya.
2. **L'écriture du code : monde B, opérations sur les nœuds.** Le modèle voit les nœuds avec leurs informations (type, parties, et leur
   **nom**) et écrit des opérations dans une version (`version_replace`, création, retrait…) ; takalaya rend le texte. Le modèle peut être
   entraîné à **nommer ou renommer** les nœuds créés après les opérations. Conséquence : une règle de rendu par type du schéma (73 types de
   `schéma:python`), en données dans le calque du type, pour écrire le texte d'un nœud neuf (aujourd'hui `NoText`).
3. **Les capacités de structure de takalaya (calques, schémas, règles, versions, rendu) ne s'appliquent pas au langage naturel.** Elles
   servent tout ce qui a une structure définissable : documents, XML, code, dossiers, coffres Obsidian, arborescences de fichiers,
   commandes Linux. Structurer une biographie ou un paragraphe n'a aucun sens. **Abandonnés** : le plan de paragraphe rangé dans le calque
   d'un type d'article, et l'ingestion de la prose « en calques d'articles » (lecture de §8.3 point 7 par l'assistant, retirée). La prose
   reste ce qu'elle est : des faits dans la base (vocabulaire `schéma:prose`, D84), lus par le lecteur V2 et les règles d'ingestion.
4. **Les résultats des exécuteurs** (calculs `duration`, `compare`, résultats des tests, types relevés par la trace) **sont des faits**
   écrits dans la version de la conversation, avec leur provenance (quel exécuteur, sur quelle version), relisibles au tour suivant et
   rembobinés avec la version — pas un texte `<r>` oublié après la réponse.

---

# 9. Le modèle d'interaction minimal : réalisation et mesures (27 octobre 2026, au soir)

`✅` fait · `🔸` proposé · `⬜` ouvert. Chantier 3 du §6, sous la forme minimale décidée au §8.3 (points 1 à 3), codé par l'assistant
(sous-agent). Code : `poc/intellect/requetes.py`, `interaction_trajectoires.py`, `interaction_modele.py`, `interaction_entrainer.py`,
`poc/mesures/interaction_mesurer.py` ; tests `poc/tests/test_requetes.py`, `test_interaction_trajectoires.py`, `test_interaction_modele.py`,
`test_interaction_mesurer.py` (et la base minuscule `base_interaction.py`). Sorties : `poc/data/jeux/interaction/`, `poc/data/modeles/
interaction.pt` (= v3), `poc/data/mesures/interaction.*`, les lectures `poc/mesures/interaction.jugements.tsv`.

## 9.1 — De quoi on parle `✅`

**Le modèle d'interaction** est UN réseau qui remplace le marcheur et l'interface générative pour répondre à une question : il lit la
question, écrit des requêtes à takalaya, lit ce que takalaya répond, et écrit la phrase de réponse. Tout passe dans un seul texte, où
quatre balises (des jetons du vocabulaire) séparent qui écrit quoi : `<user>` … `</user>` la question ; `<q>` … `</q>` une requête, écrite
par le réseau ; `<r>` … `</r>` le résultat, écrit par takalaya pendant la génération ; `<say>` … `</say>` la phrase, écrite par le réseau.
Exemple réel (dev de 2Wiki, base canonique `2wiki-contextes.rkyv`, modèle v3) :

```
<user> Who is the paternal grandmother of Mervyn Tuchet, 4Th Earl Of Castlehaven? </user>
<q> resolve Mervyn Tuchet, 4Th Earl Of Castlehaven </q> <r> #139215 Mervyn Tuchet, 4th Earl of Castlehaven </r>
<q> follow #139215 father </q> <r> #139121 Mervyn Tuchet, 2nd Earl of Castlehaven (1) </r>
<q> follow #139121 mother </q> <r> #139255 Lucy Mervyn (3) </r>
<say> Mervyn Tuchet, 4th Earl of Castlehaven's paternal grandmother is Lucy Mervyn: Mervyn Tuchet, 4th Earl of Castlehaven's father is
Mervyn Tuchet, 2nd Earl of Castlehaven, whose mother is Lucy Mervyn. </say>
```

`#139215` est l'id du nœud dans takalaya ; « (3) » est le compte de la valeur (le nombre de lectures de l'ingestion qui l'ont écrite).
**La perte d'entraînement ne porte jamais sur la question ni sur un `<r>`** : le réseau n'est jamais récompensé pour prédire un fait, il
apprend à demander et à dire. **La boucle d'inférence** : le réseau génère jusqu'à `</q>` ; la requête est exécutée sur la base ;
` <r> … </r> ` est ajouté au texte ; le réseau reprend ; il s'arrête sur `</say>`.

## 9.2 — Le témoin (étape 0) `✅`

**Le juge, le même pour tous les systèmes** (`interaction_mesurer.juger`), appliqué à la phrase rendue : une phrase qui dit « I don't know »
est un *refus* ; elle est *exacte* si elle écrit tous les mots porteurs de la réponse du jeu (ou la même date ; « Yes » / « No » en tête
pour une question fermée ; pour une comparaison, dans la proposition de décision avant le premier « : » ; la parenthèse finale du titre
tolérée : « Femme Like U » pour « Femme Like U (Donne-Moi Ton Corps) »), et n'est pas un refus.
**« La base a le chemin »** : la trajectoire de référence (§9.4 : la politique écrite, avec les relations des preuves de 2Wiki) finit sur
la bonne réponse — 8 510 des 12 576 questions du dev. Un refus est **justifié** si cette trajectoire finit sur un fait absent (2 175) ou
sur deux valeurs à égalité de compte (1 008) — les deux cas de « je ne sais pas » du PLAN-INTELLECT §8.5.7 —, **injustifié** sinon.
**La fidélité**, par la relecture de l'interface v2 (`interface_verifier.Verificateur`) avec pour entrée les faits que le système a lus :
(a) *mot hors des faits* — un nom propre, une date, un nombre de la phrase qui ne vient ni des faits lus ni de la question (le critère
« 0 mot factuel hors des `<r>` ») ; (b) *règles v2* — les règles nommées de la relecture (nom composé, lieu non donné, conclusion
contredite…) ; (c) *fait relu* — un fait que le lecteur V2 relit dans la phrase et que les faits ne portent pas. Le bruit de (b) et (c) est
mesuré sur la politique écrite, dont les phrases de gabarit ne disent que les faits par construction : 4,2 % et 10,8 % — ce sont des
fausses alertes du juge, pas des inventions.

**Les deux témoins** : *compose + interface v2* (le programme écrit à la main ; il lit aussi les titres des paragraphes de contexte de
2Wiki pour choisir l'entité ; sa trace mise en phrase par l'interface v2) ; *marcheur + interface v2* (le marcheur réentraîné le 27 octobre
sur la base canonique, sa recette de référence : relation puis cible, départ sur la question, démonstrations guidées, faisceau 8,
vérificateur, refus sous 0,25 ; 6,3 M de paramètres, 2 595 s ; **il apprend sur 70 % du dev** : seul son test, les 2 474 questions de
`marcheur.au_test`, est propre). Sa mesure à lui (réponse = texte du nœud d'arrêt, alias compris) : test 72,3 %, 185 refus dont 71 où la
base n'avait pas le chemin, précision quand il répond 77,1 %, éditabilité 73 / 100. Avec le juge commun, sur le même test : le tableau
du §9.6.

## 9.3 — La convention des requêtes (étape 1) `✅`

`requetes.Executeur` exécute cinq appels, une liste fermée ; toute autre forme rend un texte d'erreur (`error: malformed query`,
`error: unknown relation "presenter"`, `error: unknown #4399` — un id qui n'est apparu dans aucun résultat précédent : le réseau ne peut
citer que ce qu'il a lu), jamais une exception :

1. `resolve <texte>` — les nœuds (au plus 4) que le texte d'une entité désigne, par les règles de la couverture (`Resolveur` : clé
   d'article avec parenthèse, forme du titre, lemmes, canoniques des alias), plus les clés d'articles homonymes de même forme.
2. `follow #id <relation>` — les valeurs de la relation (au plus 5), du plus compté au moins compté. La relation est un nom de 2Wiki
   (Wikidata), traduit en rôles de takalaya par la table du banc d'ingestion (`RELATIONS_TAKALAYA` : `director` → `direct{patient: film,
   agent: X}`, `mother` → `parent{enfant: S, mere: X}`…) ; le nœud est étendu à ses graphies (`alias`, `dans`, et `precise` / `generalise`
   quand il n'a rien) ; deux graphies d'une même valeur sont regroupées, comptes additionnés (« Xi'an, Shaanxi (1) » et « Xi'an (1) » font
   « Xi'an, Shaanxi (2) », pas une égalité).
3. `compare #a #b` — l'ordre de deux dates ou de deux durées : `#235932 24 February 1963 > #239454 13 February 1890`.
4. `same #a #b` — `yes` / `no` : même nœud, une graphie de l'autre, ou le même pays (gentilés compris, `compose.meme_pays`).
5. `duration #a #b` — la durée entre deux dates, sous un repère de session : `$1 69 years` (pour « Who lived longer »).

**Pourquoi des appels `compare` / `same` plutôt que le réseau qui lit deux valeurs** : comparer « 12 June 1516 » et « 1517 », ou savoir que
« American » et « United States » sont le même pays, est un calcul ou une table — un savoir. Le réseau n'apprend que quoi comparer et que
« first / earlier / older » prend le côté `<`. **Pourquoi la forme séparée par des blancs** (`resolve Brown Sugar (1931 Film)` plutôt que
`resolve("Brown Sugar (1931 Film)")`) : le tokeniseur colle le guillemet au mot (« ("Br », « own ») alors que la question écrit « ␣Brown » ;
recopier un nom de la question doit être une copie de jetons identiques. La forme d'appel reste acceptée. **Le rendu des noms** : la base
garde les noms en minuscules (« xawery żuławski ») ; l'exécuteur les écrit dans la graphie lue dans le corpus ingéré (le titre de
l'article, sinon la forme la plus fréquente du texte : `Graphies`, 1,33 M de formes pour 2wiki-tout, construites en 215 s).

## 9.4 — Le jeu de trajectoires (étape 2) `✅`

`interaction_trajectoires.py` écrit, pour chaque question de 2Wiki, la trajectoire d'une **politique écrite** — ce que le réseau imite :
`resolve` du texte de l'entité tel que la question l'écrit ; `follow` des relations de la chaîne de preuves de 2Wiki (les relations
seulement : chaque `<r>` est ce que la base rend) ; au premier bond, si le premier candidat n'a aucune valeur, le suivant (l'essai vide
reste dans la trajectoire) ; à chaque bond la valeur la plus comptée ; aucune valeur ou deux valeurs à égalité en tête → refus qui nomme ce
qui manque (« The composer of Bad Man's River is Tony Duhig, but I don't know where Tony Duhig died. ») ; deux entités : les deux chaînes
puis `compare` ou `same` ; la phrase par le gabarit (`interface_questions.phrase_de_reponse`) sur les faits lus, avec les noms tels que
`<r>` les écrit.

**Train** (2Wiki train sur `2wiki-tout.rkyv`, 167 454 questions, aucune du dev) : 167 078 trajectoires — juste 125 421, faux 12 442,
refus 29 215 (manque 18 548, égalité 10 667), 376 hors politique (« Which film has more directors ») — en 5 min sur 24 processus ; toutes
gardées sauf les hors politique (la politique ne dépend pas de la réponse du jeu) : 165 410 suites, 31,8 M de jetons, dont 14,25 M
comptés par la perte ; 1 % des questions (crc32) en validation. **Dev de référence** (le dev sur la base canonique, même politique) :
juste 8 510, faux 815, manque 2 175, égalité 1 008, hors politique 68.

## 9.5 — Le modèle (étape 3) `✅`

Un transformeur décodeur entraîné de zéro : d = 512, 8 couches, 8 têtes, couche cachée 2 048, positions rotatives (RoPE), plongements
partagés avec la sortie ; tokeniseur BPE au niveau de l'octet, 16 000 entrées, les huit balises en jetons spéciaux, **les chiffres un par
un** (`#81234` → 6 jetons : recopier un id est une copie de chiffres). **33,4 M de paramètres.** Génération gloutonne, par lots de 256,
cache des clés et valeurs ; le contexte finit toujours par l'espace qui précède `<q>` (dans le flux d'entraînement ce jeton n'est pas
compté : sans lui, la première version continuait la question au lieu d'écrire `<q>`).

- **v1** (trajectoires seules) : 8 époques, 1 566 s, 171 000 jetons/s, perte de validation 0,0019 (99,98 % des jetons comptés justes).
- **v3, le modèle gardé** (`interaction.pt`) : la même recette de zéro sur trajectoires + dialogues (§9.7 : 236 512 suites, 43,0 M de
  jetons), 8 époques, 1 984 s, perte de validation 0,0015, 10,2 Go de carte. (v2 = v1 continuée 3 époques sur le mélange : dialogues
  équivalents, mais −1,2 point sur les questions à un tour ; abandonnée.)
- Inférence : 12 576 questions en 287 s, 4,29 requêtes par question en moyenne.

## 9.6 — Les mesures (étape 4) `✅`

Chiffres bruts d'abord ; le témoin marcheur sur le dev entier est optimiste (80 % de ces questions sont ses questions d'entraînement), sa
ligne propre est le test (2 474). Les quatre colonnes de droite sont sur le même ensemble que leur ligne.

| dev entier (12 576) | exact | exact sur chemin (8 510) | refus : justifiés / injustifiés | précision quand il répond | mot hors des faits |
|---|---|---|---|---|---|
| compose + interface v2 | 7 993 (63,6 %) | 7 596 (89,3 %) | 2 662 / 968 | 89,3 % | 0,04 % |
| marcheur + interface v2 (optimiste) | 9 735 (77,4 %) | 8 048 (94,6 %) | 676 / 182 | 83,1 % | 0,05 % |
| politique écrite (le plafond de l'imitation) | 8 398 (66,8 %) | 8 370 (98,4 %) | 3 174 / 0 | 89,3 % | 0,04 % |
| **modèle d'interaction v3** | **8 330 (66,2 %)** | **8 274 (97,2 %)** | **3 152 / 129** | **89,6 %** | **0,44 %** |

| test du marcheur (2 474, jamais vues par lui) | exact | exact sur chemin (1 665) | refus : justifiés / injustifiés | précision quand il répond |
|---|---|---|---|---|
| compose + interface v2 | 1 552 (62,7 %) | 1 480 (88,9 %) | 548 / 192 | 89,5 % |
| marcheur + interface v2 | **1 799 (72,7 %)** | 1 551 (93,2 %) | 149 / 36 | 78,6 % |
| modèle d'interaction v3 | 1 637 (66,2 %) | **1 623 (97,5 %)** | **632 / 28** | **90,2 %** |

| `dev.sachable` (8 947 : tous les faits en base, justes et lus) | exact | refus : justifiés / injustifiés |
|---|---|---|
| compose + interface v2 | 7 454 (83,3 %) | 459 / 697 |
| marcheur + interface v2 (optimiste) / sur son test ∩ sachable (1 733) | 8 158 (91,2 %) / 1 541 (88,9 %) | 69 / 98 · 13 / 25 |
| modèle d'interaction v3 / sur le test du marcheur ∩ sachable | 7 975 (89,1 %) / 1 548 (89,3 %) | 501 / 68 · 99 / 17 |

**Ce que disent ces chiffres.** (1) Le modèle imite la politique écrite presque sans écart : sur 12 508 questions où elle a une trajectoire,
12 138 ont exactement les mêmes requêtes et la même phrase, 113 les mêmes requêtes et une autre phrase (un nom rare recopié de travers :
« Melfordpied » pour « Millepied » en v1 ; une répétition sans fin, « käbibibi… »), 257 d'autres requêtes (161 une autre relation, surtout
les rares : « presenter », « has part » ; 77 un texte d'entité recopié de travers : « resolve Alex I » pour « Alex Matthiessen »). Requêtes
mal formées : 48 sur ≈ 53 950. (2) **Sur le test propre du marcheur, le modèle est 6,5 points sous lui en exact** (66,2 contre 72,7 %), **et
au-dessus partout ailleurs** : exact sur chemin 97,5 contre 93,2 %, précision quand il répond 90,2 contre 78,6 %, refus justifiés 632
contre 149, sur les questions sachables 89,3 contre 88,9 %. L'écart d'exact vient de la politique, pas du réseau (la politique écrite fait
66,8 %) : sur ce test, 117 questions où la trajectoire de référence n'a pas le fait, 91 où elle a deux valeurs à égalité et 27 où la
valeur la plus comptée n'est pas celle du jeu sont répondues juste par le marcheur seul (à l'inverse, 88 questions dont la base a le
chemin sont répondues juste par le modèle seul) — le marcheur départage les égalités (« Julian Richards (1) ; Fangoria (1) » : le réalisateur est la personne, pas le
magazine) et il passe par des rôles hors de la table (`parent` sans sexe pour une mère, `generalise`, un alias) ; le modèle refuse, comme
le §8.5.7 le demande. Le repli `parent` pour mère et père, essayé dans la politique, donne +29 justes et +22 faux sur le dev de
référence : gardé hors. (3) Fidélité : 0,44 % des phrases ont un mot hors des faits lus (55 sur 12 576 : des noms recopiés de travers),
contre 0,04 % pour les gabarits ; règles v2 4,2 % et fait relu 11,0 %, au niveau du bruit mesuré sur les gabarits (4,2 et 10,8 %).

**L'éditabilité** (`interaction_mesurer.py editabilite`) : 100 questions à une entité de `dev.sachable` auxquelles le modèle répond juste ;
dans une copie de la base (`…/scratchpad/2wiki-contextes.edite-v3.rkyv`, la canonique n'est pas touchée), la valeur du dernier fait lu est
changée (une date + 10 ans ; un nom → la valeur de la même relation lue pour une autre de ces questions) par les gestes de l'éditabilité du
marcheur (lien remis à 0 et réécrit, ou événement remis à 0 et recréé) ; mêmes questions, même modèle, sans réentraînement :
**98 / 100 suivent** (v1 : 99) — « Chuck Berry … who was born in St. Louis, Missouri » devient « … who was born in Düsseldorf, Germany » ;
1 « reste » est un artefact du compte (le nom ancien « George I, Prince of Anhalt-Dessau » est inclus dans le sujet « George III, Prince of
Anhalt-Dessau ») ; 1 « autre » (refus après la modification). **Le marcheur, sur les 100 mêmes modifications** : 75 suivent (73 des 97 qu'il
répondait juste).

**Les 100 réponses lues** (`poc/mesures/interaction.jugements.tsv` : tirage graine 3 sur le dev entier, trajectoire complète, jugement et
note ; lues sur v1, 99 sont identiques en v3, la 100e rejugée) : **60 justes fondées, 27 refus justifiés, 10 fausses par la base, 2 phrases
mal écrites (réponse juste), 1 refus injustifié (erreur du modèle), 0 fausse par le modèle, 0 juste par hasard.** Les fausses par la base :
la valeur la plus comptée est la mauvaise (Paul Bern : « Dorothy Millette (3) ; Jean Harlow (2) ») ou mal lue (« Kedah » pour un père,
« grammy award for »). Les mal écrites : un nom sans graphie dans le corpus reste en minuscules (« thomas onslow 2nd baron onslow of clandon
park surrey ») ; une valeur coupée par l'ingestion (« Mitau (Jelgava »). L'erreur du modèle : « Who is the mother of Infante Philip, Duke Of
Calabria? » → `follow #92035 mother` → `none` → refus, alors que la chaîne de 2Wiki (father → spouse) est en base. Le juge automatique se
trompe 3 fois sur ces 100 (« US » contre « United States », « La Riera de Gaià » contre « Riera de Gaià, Catalonia ») : les chiffres
automatiques sont légèrement sous-estimés, pour tous les systèmes.

## 9.7 — Les dialogues à deux tours (étape 5) `✅`

**Ce que c'est** : depuis une question composée de 2Wiki à deux relations (r1, r2), un premier tour qui demande r1 (« Who directed
Polish-Russian War (Film)? ») et un second qui demande r2 sur la personne du premier tour sans la nommer (« And who is the mother of the
director? »). Le second tour est posé après la réponse du modèle lui-même (son texte entier et ses repères de session, pas la référence) :
pour répondre, il doit reprendre l'id lu au premier tour. Exemple réel (v3) :

```
… <say> The director of Polish-Russian War is Xawery Żuławski. </say>
<user> And who is the mother of the director? </user> <q> follow #57 mother </q> <r> #80 Małgorzata Braunek (2) </r>
<say> Xawery Żuławski's mother is Małgorzata Braunek. </say>
```

Jeu : 71 807 dialogues du train (sur 167 454 questions ; 95 647 n'ont pas la forme : une autre relation, ou le premier tour sans réponse
en base), 4 672 du dev. Mesures sur les 4 672 du dev : **v3 — premier tour exact 93,8 % ; second tour exact 2 426 (51,9 %), exact sur
chemin 2 416 / 2 489 (97,1 %), refus 1 682 (1 668 justifiés, 14 injustifiés), 100 % des seconds tours sans `resolve` (l'id du premier tour
est repris), 20 requêtes mal formées.** Le témoin sans dialogues dans l'entraînement (v1) : premier tour 9,0 %, second tour 0,1 % (il n'a
jamais vu une question à une seule relation). Le second tour exact (51,9 %) est borné par la base : la politique écrite y fait 2 489
(53,3 %).

## 9.8 — Ce qui reste `⬜`

1. **L'écart d'exact avec le marcheur (6,5 points sur son test) est dans la politique** : le départage des égalités par la nature des
   valeurs (une personne contre un magazine) et les rôles hors de la table. *Le départage est fait en monde B (§9.10) : l'écart passe à
   5,9 points ; il reste les rôles hors de la table.* Les deux demandent une décision : le §8.5.7 dit « je ne sais
   pas » à l'égalité ; un départage par le type des valeurs (la nature du nœud dans takalaya) serait une règle de l'exécuteur, mesurée
   comme le repli `parent`.
2. **Les relations rares** (161 trajectoires où le réseau choisit une autre relation) et les noms longs recopiés de travers : plus de
   questions pour les relations rares (les questions générées depuis takalaya, `poc/jeux/generer.py`), ou un pointeur de copie.
3. **Les questions hors des tournures de 2Wiki** : le modèle n'a vu que les gabarits de 2Wiki et ceux des dialogues ; une question écrite
   autrement n'est pas mesurée. MuSiQue (relations différentes) est la mesure suivante.
4. **Le renforcement** (§6.4 temps 3) n'est pas fait : l'imitation suffit à atteindre la politique (97,2 % d'exact sur chemin) ; c'est la
   politique qu'il faut améliorer, et la récompense de takalaya (réponse juste, refus justifié) le permettrait sans réécrire la politique
   à la main.
5. **takalaya V3** : l'exécuteur lit l'API actuelle (`Archive` / `Takalaya`) ; le passage aux calques changera `resolve` et `follow`, pas la
   convention.

## 9.9 — Le décodage et l'entraînement accélérés (28 octobre 2026) `✅`

**De quoi on parle.** *Le décodage* est la boucle qui fait écrire le modèle jeton par jeton (§9.1 : générer jusqu'à `</q>`, exécuter
la requête, ajouter `<r> … </r>`, reprendre). *Le cache des clés et valeurs* garde, pour chaque jeton déjà lu, ce que l'attention en a
calculé, pour ne pas le recalculer au jeton suivant. L'audit (`docs/recherche/audit-optimisation.md`, n° 6) avait mesuré que l'ancienne
boucle faisait surtout autre chose que calculer : une copie de la carte vers le processeur par conversation et par pas (`int(suivant[b])`,
jusqu'à 256 par pas), un cache recopié en entier à chaque pas (`torch.cat`), des lots fixes de 256 conversations qui attendent la plus
longue (37 % des jetons calculés utiles), et tout le texte repassé dans le réseau après chaque `<r>`.

**Ce qui a changé** (`interaction_modele.Interacteur.repondre` ; l'ancienne boucle gardée en témoin, `repondre_par_segments`) :
1. *des places* : 256 conversations sur la carte à la fois ; dès qu'une conversation finit, la suivante prend sa place ;
2. *un cache alloué une fois* : 256 places × 649 colonnes × 8 couches, au lieu d'un `torch.cat` par pas ;
3. *le préremplissage incrémental* : après un `<r>`, le texte entier est re-tokenisé comme avant (c'est la garantie que le flux se découpe
   comme à l'entraînement), mais seuls les jetons après le plus long préfixe commun avec le contenu du cache repassent dans le réseau —
   d'ordinaire ` <r> … </r> ` ; le même mécanisme sert quand une place reçoit une nouvelle conversation (« <user> Who is the … » est
   commun à beaucoup de questions) ;
4. *les arrêts lus par paquets* : 8 pas sans regarder les jetons, puis une seule copie vers le processeur ; les pas faits après un
   `</q>` ou un `</say>` sont jetés ;
5. *des graphes CUDA* : les 8 pas d'un paquet sont enregistrés une fois et rejoués d'un seul appel (≈ 1 600 lancements de noyaux
   devenus 1), un graphe par palier de longueur de cache lue (96, 160 … 544, 649 colonnes : l'attention ne lit que le palier qui couvre
   la conversation la plus longue). Mêmes noyaux, même ordre, mêmes nombres.

**Ce qui n'a pas été fait, et pourquoi.** Le noyau d'attention reste celui de l'ancienne boucle (`scaled_dot_product_attention` à
mémoire efficace, masque explicite) : il calcule des tuiles de 64 requêtes pour 1 seule (84 % du temps d'un pas, 543 µs par couche à 256
places et 649 colonnes, mesuré au profileur), mais un autre noyau (attention écrite à la main, « flash » à longueurs variables) donnerait
d'autres arrondis en bf16, donc d'autres sorties aux quasi-égalités, et la consigne était de ne changer aucune sortie.

**Les chiffres** (dev entier, 12 576 questions, modèle v3, même processus, carte libre) :
- ancienne boucle : 228,8 s, pic de la carte 6,0 Go (`nvidia-smi`) ; nouvelle : **39,2 s (× 5,8), 4,9 Go** ; l'exécuteur des requêtes
  (takalaya + spaCy, sur le processeur) en prend 17 s sur 53 922 requêtes. (L'audit parlait de 272 s et 12,9 Go : mesuré pendant une
  évaluation qui faisait tourner aussi la relecture.)
- **identité des sorties : 12 574 / 12 576 conversations identiques caractère pour caractère** (requêtes, résultats, phrase) à celles de
  l'ancienne boucle et au fichier `interaction.v3.jsonl`. Les 2 autres (« Who is Ibrahim Shah Of Selangor's paternal grandfather? »,
  « What nationality is Dalfi D'Alvernha's father? ») sont des générations dégénérées (« 7th�حه 7th�حه … » jusqu'à la borne de 200
  jetons) où deux jetons sont à égalité de logit à l'arrondi bf16 près : **l'ancienne boucle elle-même change ces deux sorties** quand on
  change seulement la composition de ses lots (lot de 2 questions : les deux changent ; fenêtre de 256 décalée de 100 questions : la
  première change). Ce ne sont pas des sorties stables du modèle.
- test `test_la_nouvelle_boucle_rend_les_memes_conversations` : sur le processeur (float32), un réseau au hasard, plus de questions que
  de places, deux réglages de places et de paquets : conversations identiques à l'ancienne boucle.

**L'entraînement** (`interaction_entrainer.py`), les trois points de l'audit pour l'entraînement (D7–D9) plus le chargeur :
- *D7* : la couche de sortie (16 000 logits par jeton) n'est calculée que pour les jetons que la perte compte (45 %) ; la perte est la
  même entropie croisée moyenne ; les positions comptées sont calculées sur le processeur avec le lot (pas de `nonzero` qui attend la
  carte) ;
- *D8* : `is_causal=True` sans masque explicite (le noyau « flash »), les cosinus et sinus des positions rotatives calculés une fois par
  passage au lieu de 16 ; `--compiler` : `torch.compile` du corps du réseau ;
- *le chargeur* : un fil prépare les 3 lots suivants en mémoire épinglée pendant que la carte calcule ;
- *D9* : `--patience N` arrête quand la perte de validation n'a pas baissé depuis N époques (le modèle d'interaction progressait encore
  à la 8e époque : non employé ici).

Débit mesuré sur la recette v3 (200 pas, carte libre, 24 000 jetons par lot) : ancien code 172 700 jetons/s et 10,3 Go ; `is_causal`
180 900 ; + D7 198 900 et 7,4 Go ; + chargeur 225 300 ; + compilation **263 400 jetons/s (× 1,52), 7,4 Go** ; + positions rotatives en
table : +7 et +14 % sur deux paires A/B (carte partagée avec un autre agent). Entraînement de contrôle (recette v3 entière, code nouveau) :
8 époques en 1 435 s au lieu de 1 984, **perte de validation 0,00151 (v3 : 0,00152)**. Le remplissage des lots ne fait que 1,9 % des jetons
calculés : l'emballage des séquences n'a pas été fait. × 2 non atteint : le pas compilé est limité par les produits de matrices bf16 (la
carte n'attend jamais le processeur au profileur) ; le reste demanderait de changer la recette. Détail et chiffres :
`docs/rapports-agents/2026-10-28-plan1-modele-vitesse-et-egalites.md`.

## 9.10 — Les égalités en monde B (décision de l'utilisateur, 28 octobre 2026) `✅`

**De quoi on parle.** Une *égalité* : `follow #id relation` rend plusieurs valeurs au même compte le plus haut ; exemple réel :
`follow #42510 director` (The Last Horror Movie) → `#42499 Julian Richards (1) ; #42514 Fangoria (1)`. En monde A (§9.4, PLAN-INTELLECT
§8.5.7), la politique refuse. **Monde B, décidé** : départager *seulement par la nature des valeurs*, refuser sinon — Julian Richards est
une personne, la question attend un réalisateur → Julian Richards ; « China (1) ; Eastern Jin Dynasty (1) » pour une nationalité : deux
pays → refus.

**La nature d'une valeur** (`requetes.Executeur.nature`) : la base n'a pas de type d'entité (`est→` ne mène qu'à « notion ») ; la nature est
lue, dans l'ordre : date → rien ; table des pays (`compose.pays_canonique`) → country ; tête du nom (« eastern jin dynasty » → country,
« university of bergen » → organization, « … 2nd earl of castlehaven » → person) ; têtes des liens `identite` (« bob seger →identite→
musician » → person) ; rôles de profil de personne (naissance, mort, parenté, mariage) seulement si au plus 2 dates de naissance et 2 de
mort (l'ingestion écrit la naissance d'une personne sur le lieu de la phrase : « montevideo » porte 6 dates de naissance). La nature
attendue vient de la relation (director → person ; country of citizenship → country ; place of birth → place ou country ; educated at →
organization ; award received → award ; cause of death et dates : pas de départage). **La forme pour le modèle** : la nature affichée dans
le résultat de `follow`, après le compte (`#42499 Julian Richards (1) person ; #42514 Fangoria (1)`) — l'information est là où le modèle
décide, sans requête de plus ; +2,3 % de jetons. **La règle** (`interaction_trajectoires.valeur_retenue`, `--egalites strict`) : à
égalité, seules restent les valeurs dont la nature lue est attendue ; une seule → prise ; sinon refus. La variante « souple » (retirer
seulement les natures contraires) faisait 20 justes / 33 fausses sur le dev contre 116 / 61 : écartée. Réglage fait sur le train seul.

**Les chiffres** (modèle de zéro, recette v3 sur les jeux du monde B ; `interaction.pt` = monde B, v3 gardé en `interaction.v3.pt`) :
dev entier exact **8 414 (66,9 %) contre 8 330 (66,2 %)** ; test propre du marcheur 1 652 (66,8 %) contre 1 637 (marcheur 1 799, 72,7 %) ;
dev.sachable 7 972 contre 7 975 ; précision quand il répond 88,9 contre 89,6 % ; refus justifiés / injustifiés (chacun dans son monde)
2 938 / 176 contre 3 152 / 129 ; éditabilité 98 / 100 (inchangée) ; dialogues, second tour 52,2 % contre 51,9 % ; plafond de la politique
8 521 contre 8 398. **Sur les 1 008 égalités du monde A** : la politique en départage 216 (125 justes, 66 fausses, 25 finissent ailleurs en
refus) ; **le modèle en répond 182, dont 117 justes et 65 fausses**, et refuse les 826 autres ; 100 lues à la main
(`poc/mesures/interaction.egalites-mondeB.jugements.tsv`) : 12 justes, 78 refus justifiés, 5 refus injustifiés, 2 fausses (la bonne
valeur sans nature lisible), 1 fausse par le bond suivant, 1 par le modèle, 1 phrase mal écrite. **Les natures fausses** (un lieu ou une
chaîne lus personne) ne donnent une réponse fausse que dans 1 cas sur 100 lus ; la cause n° 1 des départages faux est **la bonne valeur
sans nature lisible** (valeur mal coupée par l'ingestion : « of bob dylan » ; nom sans tête parlante : « Eastern Han »). Détail :
`docs/rapports-agents/2026-10-28-plan1-modele-vitesse-et-egalites.md`.

---

# 10. L'analyseur Python : réalisation et mesures (27 octobre 2026, au soir)

`✅` fait · `🔸` proposé · `⬜` ouvert. Chantier 2 du §5, côté Cortex, codé par l'assistant (sous-agent, décision de l'utilisateur du
27 octobre). L'API de takalaya V3 n'étant pas installée dans le `.venv` de Cortex (point convenu, CLAUDE.md point 7 a), l'analyseur
écrit vers une **liste d'opérations neutre** qui se traduit une à une en appels de l'API V3 (§10.9).

## 10.1 — Ce qui existe `✅`

Le paquet `poc/code_python/` (10 modules, 27 tests dans `poc/tests/test_code_python_*.py`, un fichier de test par module) :

- `operations.py` : le format des opérations (une par ligne de jsonl) et `Index`, qui les relit pour les lectures (parties, arêtes
  entrantes et sortantes, dénotations par calque, étendues, texte source) ;
- `schema.py` : le schéma `schéma:python`, écrit comme opérations ; `portee.py` : la résolution des noms, qui lit ses règles dans le
  schéma ; `analyseur.py` : dépôt → opérations ;
- `rendu.py` : opérations + texte source → fichier, et les modifications ; `modification.py` : la modification essayée dans une copie
  de `poc/` avec ses tests ;
- `verifier.py` : les opérations contre le schéma, et la portée contre le bytecode de Python ;
- `questions.py`, `repondeur.py` : les 300 questions et le répondeur direct ; `historique.py` : le jeu des modifications git ;
  `lecture.py` : l'affichage lisible pour la relecture à la main.

Sorties (non versionnées) : `poc/data/code_python/<projet>/` (`schema_python.jsonl`, `_projet.jsonl`, `fichiers/<chemin>.jsonl`,
`rapport.json`), `questions.jsonl`, `repondeur.json`, `modifications.json` ; `poc/data/jeux/code/modifications_git.jsonl`.

## 10.2 — Le format des opérations `✅`

Ce qui est écrit, sur l'exemple de `est_date` (poc/ingestion/dates.py, lignes 162-165) :

```python
def est_date(base: str) -> bool:
    """« d:1899-12-06 » est une date ; …"""
    return FORME_DATE.fullmatch(base) is not None
```

1. Un **calque** par portée : `{"op": "creer_calque", "id": 42374, "parent": 41611, "type": "fonction", "nom": "est_date"}` (41611 est
   le calque du fichier dates.py, lui-même membre du calque du dossier `ingestion`, membre de `poc`, membre du projet).
2. Un **nœud** par morceau de syntaxe, créé après ses parties (post-ordre), avec ses parties rangées (F5) :
   `{"op": "creer_noeud", "id": 42385, "calque": 42374, "type": "appel", "parties": [["fonction", 42383], ["argument#1", 42384]]}`.
3. Les parties d'un calque par `lier` : `est_date —paramètre#1→ 42378`, `—retour→ 42379` (l'annotation `bool`), `—corps#1→` la
   docstring, `—corps#2→` le `return`.
4. Les **renvois** (F8) par `lier` : l'occurrence `FORME_DATE` lue (nœud 42382) `—référence→ 324503`, le symbole FORME_DATE du fichier ;
   l'occurrence `base` `—référence→ 42378`, le paramètre.
5. Les **dénotations** par calque (F2) : `{"op": "denoter", "etiquette": "base", "noeud": 42378, "calque": 42374}` ;
   `FORME_DATE` est dénoté dans le calque du fichier, pas dans celui d'`est_date` : la résolution le trouve en remontant.
6. Une **étendue** par nœud venu du texte (F7) : `{"op": "etendue", "noeud": 42374, "fichier": 41611, "debut": 10354, "fin": 10670,
   "ligne": 162, "ligne_fin": 165}` ; le texte source du fichier dans `texte_source`.

Volume : dates.py (713 lignes) = 12 209 opérations (81 calques, 4 754 nœuds, 2 465 liens, 291 dénotations, 4 617 étendues) ; poc/
entier (180 fichiers) = 862 521 opérations, 339 650 nœuds, 5 458 calques, 99 Mo de jsonl.

## 10.3 — Le schéma et la portée `✅`

**Le schéma** déclare 73 types (les 63 classes `ast` d'instructions, d'expressions et de motifs de Python 3.13 y sont toutes, test à
l'appui — plusieurs classes partagent un type : `For` et `AsyncFor` sont `boucle_pour` —, plus `nom`, `variable`, `commentaire`,
`natif`, `module_externe`, `membre_externe` et les calques), 54 rôles de structure et de renvoi (`référence`, `appelle`, `importe`,
`attribut_de`, `hérite` pour les renvois), 961 rôles de rang créés à la demande (`argument#1…argument#37`, `corps#1…`, chacun avec
`base` et `rang`), les règles `contient` et `partie` (quel rôle sur quel type, vers quelle
famille, ordonné ou non), et les **règles de résolution** : `portee`, `invisible_depuis_l_interieur {classe}`,
`evalue_dans_l_englobant` (décorateurs, défauts, annotations, bases, source de la première clause d'une compréhension),
`lie_dans_l_englobant` (le `:=` dans une compréhension), `declaration` (`global`, `nonlocal`), `ordre_de_resolution`, `implicite`.
`portee.py` lit ces règles dans le schéma : retirer la règle de classe des opérations change la résolution (test
`test_les_regles_sont_des_donnees`).

**La vérification par le bytecode.** Python, en compilant un fichier, décide lui-même où vit chaque nom : `LOAD_FAST` (local),
`LOAD_DEREF` (variable d'une fonction englobante), `LOAD_GLOBAL` (fichier ou natif lu depuis une fonction), `LOAD_NAME` (fichier ou
classe lus dans leur propre corps). Pour chaque occurrence résolue, `verifier.py` compare la famille d'instruction que la résolution
implique à celle que Python a émise, à la position exacte de l'instruction quand elle existe, sinon pour ce nom dans ce code.
Résultat sur poc/ (180 fichiers) : **102 833 occurrences vérifiées, dont 77 439 à la position exacte, 0 désaccord** ; tests de
takalaya : 1 163, 0 désaccord. Ignorées : 9 952 dans des annotations que Python ne compile pas, 145 `x: int` sans valeur, 203 noms
implicites (`__name__`, `__doc__`), 10 déclarations. Le test qui prouve que le contrôle n'est pas vide : sans la règle de classe, il
compte 2 désaccords sur le fichier d'essai. Les opérations contre le schéma : **0 violation** sur 864 667 opérations.

Ce que la résolution fait, en chiffres : 113 175 occurrences de noms, **toutes résolues** (97 243 vers un symbole du dépôt, 15 729
vers un natif, 203 implicites) ; 2 466 noms importés, tous résolus (1 390 vers un fichier ou un symbole du dépôt, 1 076 vers un module
externe classé bibliothèque standard / installé / compilé dans le dossier) ; 26 091 appels : 6 831 vers une fonction ou une classe du
dépôt, 6 615 natifs, 2 790 externes, **9 855 non résolus (37,8 %)**, dont 9 633 méthodes d'une valeur dont le type n'est pas connu
statiquement (`liste.append`, `FORME_DATE.fullmatch`, `self.reseau.relations`), 100 attributs d'instance, 66 variables, 46 paramètres.

## 10.4 — L'aller-retour `✅`

Le rendu d'un nœud = les octets du texte source entre ses parties, intercalés avec le rendu de chaque partie ; les feuilles (`nom`,
`littéral`, `commentaire`) sont rendues depuis leurs attributs, pas depuis le texte. L'aller-retour vérifie donc à la fois que les
étendues s'emboîtent, que chaque feuille porte le bon texte, et que chaque nœud est atteint. **180 fichiers de poc/ et
takalaya/code/tests/python/test_takalaya.py : 181 / 181 identiques octet pour octet**, 0 défaut d'emboîtement, 0 nœud non atteint.
Cas difficiles couverts par test : f-strings imbriquées et concaténées avec un commentaire entre deux morceaux, décorateurs avec
espaces, `async`, `match`, `except … as`, continuation par `\`, identifiants accentués. Un test corrompt une opération (un nom, une
étendue) et l'aller-retour échoue : le contrôle n'est pas vide.

## 10.5 — La modification `✅`

- **Le motif de FORME_DATE** : le nœud littéral `r"d:\d{4}-\d{2}-\d{2}"` (trouvé par les opérations : symbole FORME_DATE → son
  affectation → `re.compile(…)` → `argument#1`) remplacé par `r"d:\d{4}(-\d{2}-\d{2})?"` : 3 octets ajoutés, rien hors du nœud,
  compile. Dans une copie de poc/ : `tests/test_dates.py` **1 échec, 8 réussis** — le test
  `test_est_date_refuse_un_nom_au_prefixe_de_date` affirme `not est_date("d:1899")`, l'ancien contrat ; avec une seconde opération qui
  remplace ce nœud `not est_date("d:1899")` par `est_date("d:1899")` : **9 / 9**.
- **Le `n` local d'est_annee renommé `nombre`** : ses 3 occurrences changent, le `n` d'est_jour (même nom, autre portée) ne bouge pas,
  compile, `test_dates.py` 9 / 9.
- **500 variables locales tirées au hasard** (graine 20261027, parmi 11 246) : 500 / 500 ne changent que leurs occurrences, 500 se
  compilent, 500 gardent la même partition (la réanalyse range chaque occurrence dans le même symbole), **479 sont le même programme au
  bytecode près** ; les 21 autres ne se comparent pas par le bytecode (une compréhension de liste de la même fonction lie le même nom :
  Python 3.13 la met dans le code de la fonction, PEP 709, et les deux variables y partagent une case).
- Erreur trouvée en chemin et corrigée : renommer `_` en `__renomme` dans une méthode crée un nom que Python transforme en
  `_Classe__renomme` ; l'opération `renommer` refuse désormais un nom en `__x` sous une classe, un mot-clé, un non-identifiant.

## 10.6 — Les 300 questions et le répondeur direct `✅`

300 questions en anglais sur poc/, 9 sortes, graine 20261027 (état du dépôt noté dans `questions.etat.json` : la réserve de sujets
suit le dépôt) : callers 37, callees 37, params 37, assigned 35, readers 35, defines 35, importers 35, bases 14 (14 classes seulement
ont une base), defline 35. Exemple : « Which functions read the module-level name `FORME_DATE` defined in `poc/ingestion/dates.py`? ».
Le corrigé est calculé sur le modèle en mémoire de l'analyseur ; le **répondeur direct**, qui ne lit que les opérations : **300 / 300**.
Les deux lisant le même travail, un troisième calcul, sur `ast` seul (sans l'analyseur), refait le corrigé des 6 sortes qui s'y
prêtent : 191 / 191 concordent. Les sortes callers, callees, readers dépendent de la résolution, contrôlée par le bytecode (§10.3) et
par la relecture (§10.8).

## 10.7 — Le jeu des modifications git `✅`

`git log` du dépôt Cortex : 120 commits touchent des .py ; **100 modifient au moins une fonction** (une fonction existe des deux côtés
et son texte propre — ses fonctions internes retirées — a changé) ; les 20 autres n'ajoutent que des fichiers ou ne touchent que des
tests. Les 100 : 606 fonctions modifiées, 993 ajoutées, 6 supprimées ; 84 commits ont des tests (428 fonctions de test, avec la
commande pytest qui les lance). Chaque ligne : sha, parent, date, message, fichiers, fonctions (avant, après, lignes), fonction
principale, tests. 5,3 Mo dans `poc/data/jeux/code/modifications_git.jsonl`.

## 10.8 — La relecture à la main `✅`

30 fichiers d'opérations tirés au hasard (graine 20261027, `lecture.py`) : pour chacun, les calques et leurs dénotations, les
imports et leur cible, 14 occurrences non locales tirées au hasard (fonction englobante, fichier, import, classe), 8 appels, 3
étendues, chacun avec la ligne de source et la ligne de sa cible. Lus en entier ; une quarantaine de cas vérifiés contre le source
quand la ligne affichée ne suffisait pas (fermetures à deux niveaux dans tracer_fait.py, classe interne sautée dans
`construire_reseau`, `from . import corpus as corpus_mod`, imports dans une fonction, défaut lu dans le calque de la classe) :
**aucune résolution fausse**. Erreurs trouvées pendant tout le chantier, toutes corrigées : `x: int` sans valeur traité comme une
affectation (le bytecode n'en a pas : contexte `annotation` désormais) ; le nom en `__x` au renommage (§10.5) ; deux erreurs du
vérificateur lui-même (le nom qualifié d'un générateur dans un générateur, l'ordre de deux générateurs sur la même ligne). Une limite
levée : une variable liée une fois à un nom ou un attribut connu (`lire = Lecteur.lire`) est suivie comme alias (+7 appels résolus).

## 10.9 — Ce qui reste pour brancher sur l'API V3 `⬜`

Le pont Python de takalaya (`code/src/python.rs`, étape 11 finie) offre les appels ; la traduction, opération par opération :

| opération | appel V3 |
|---|---|
| `declarer_schema`, `declarer_type`, `declarer_role` | `declare_schema(nom)`, `declare_type(schema, nom)`, `declare_role(schema, nom)` |
| rôle de rang `argument#k` | `ranked_role(argument, k)` |
| `declarer_regle` | `add_rule(source, rôle_de_règle, cible)` (règles `contient`, `partie` ; les règles de résolution sont à écrire en nœuds) |
| `creer_calque` | `create_calque(parent, type, nom)` |
| `creer_noeud` | `compound_in(calque, type, parties, 1)` ; une feuille : `intern_in_calque(calque, texte, type)` |
| `lier` (partie d'un calque, renvoi) | `accumulate(de, rôle, vers, 1)` (D62 : des liens, jamais des parties) |
| `denoter` | `denote_in_calque(calque, étiquette, nœud)` ; `import *` : `import_calque(calque, importé)` |
| `etendue`, `texte_source` | `set_span(nœud, fichier, début, fin)`, `set_source(fichier, texte)` |
| `remplacer`, `renommer` | `open_version(fichier)` puis `version_replace(v, ancien, nouveau)` (un par occurrence pour renommer), `render_source(fichier, v)` |

Les points à régler avant le branchement, mesurés :

1. `✅` (27 octobre 2026 au soir : takalaya D74, la partie `octet` ; voir §10.10) **L'occurrence.** `compound_in` est hash-consé : deux composés de même forme dans le même calque sont un seul nœud (l'ancrage
   D64 ne distingue que des calques différents), et `span` garde une étendue par nœud. Sur poc/, **151 590 nœuds sur 316 920 (47,8 %)**
   ont la forme d'un autre nœud du même calque : 97 302 occurrences de noms sur 113 175 (le `b` lu deux fois dans `calcul`), 26 546
   littéraux sur 55 889, 3 481 appels sur 26 091. Fusionnés, ils perdraient leurs étendues, donc le rendu et le renommage.
   `🔸` Proposé : une partie `à: <octet de début>` dans le squelette des nœuds venus du texte (un nombre est un nœud, D45 ; au plus
   ≈ 100 000 nombres distincts, la taille du plus grand fichier) — l'occurrence devient unique, `matching` sur la forme sans cette partie
   retrouve toujours les lignes semblables (subsomption, D47). Autre voie : des nœuds-occurrences non hash-consés (`put_in`).
2. `✅` (27 octobre 2026 au soir : takalaya D75, les règles `invisible_depuis` et `puis` ; voir §10.10) **Les règles de Python dans
   `resolve_name`.** `resolve_name(texte, calque)` (takalaya `calque.rs`, `resolve_scoped`, lu le
   27 octobre) remonte TOUT le chemin des calques, avec leurs imports, puis la base. Deux règles de Python n'y sont pas : (a)
   `invisible_depuis_l_interieur {classe}` — sans elle, le `a` lu dans une méthode rendrait le `a` de la classe ; (b) `arret
   {fichier}` — après le fichier, Python va aux natifs, pas au dossier ni au projet ; il faudra un `import_calque(fichier, natifs)`
   (le calque `python:natifs` est un frère du dossier, pas un ancêtre) ou les natifs dénotés plus haut. D'ici là, les renvois
   `référence` écrits par l'analyseur font foi.
3. `🔸` **Les règles de résolution comme nœuds** : elles sont des données dans les opérations, à écrire en nœuds et arêtes du calque de
   schéma (`add_rule` ne couvre que des triplets source → cible). Fait pour les deux que `resolve_name` lit (D75) ; les autres
   (`evalue_dans_l_englobant`, `declaration`, `implicite`, `lie_dans_l_englobant`) sont appliquées par l'analyseur à l'écriture (où il
   ancre une occurrence, où il écrit une dénotation) : `resolve_name` n'en a pas besoin (§10.10, 0 désaccord).
4. `⬜` **Les appels non résolus (37,8 %)** : des méthodes de valeurs dont le type n'est pas connu sans inférence de types ; hors de ce
   chantier.
5. `🔸` **L'installation du module V3 dans le `.venv`**, au point convenu, puis un traducteur `vers_v3.py` qui rejoue les opérations
   et refait l'aller-retour par `render_source` (cible : 181 / 181 comme ici). Le traducteur est fait (§10.10), sans installer : il
   charge le `.so` construit depuis `poc/data/code_python/v3/takalaya.so`. L'installation reste au point convenu.

## 10.10 — Le branchement sur takalaya V3 `✅` (27 octobre 2026, au soir)

Codé par l'assistant (sous-agent). `poc/code_python/vers_v3.py` rejoue les opérations jsonl de l'analyseur dans un objet `Takalaya` V3,
par le pont Python, puis refait chaque mesure des §10.3 à §10.6 en ne lisant que la base V3. Le module V3 n'est pas installé dans le
`.venv` (un autre chantier tourne sur les bases de l'ancien format) : `charger_takalaya_v3()` charge le `.so` par son chemin
(`ExtensionFileLoader`), sans toucher à `sys.modules` — l'ancien module et le V3 vivent dans le même processus (vérifié par
`pytest tests/test_couverture.py tests/test_code_python_v3.py tests/test_parente.py`, 14 verts) ; `import takalaya` rend toujours
`.venv/.../site-packages/takalaya.so`, sans `occurrence_in`.

**Ce que deviennent les opérations**, sur un exemple : la lecture `n` d'`est_annee` (octet 4180 de `poc/ingestion/dates.py`)
`{"op": "creer_noeud", "type": "nom", "attributs": {"nom": "n", "contexte": "lecture"}}` + son `etendue` devient
`occurrence_in(est_annee, nom, [(attribut:nom, «n»), (attribut:contexte, «lecture»)], dates.py, 4180, 4181)` : chaque attribut est une
partie vers une notion (son texte) ou un nombre ; la partie `octet` (D74) sépare cette lecture de celle de l'octet 4206 sans se
projeter. Un nœud sans étendue (une variable, un natif, un module externe) passe par `compound_in`. `lier` → `accumulate` ; `denoter`
→ `denote_in_calque` ; `creer_calque` → `create_calque` (un nom déjà pris dans le parent — deux `<listcomp>` dans une fonction, jamais
un nom que Python lie — devient `<listcomp>@<octet>` : 1 131 cas) ; les règles (des nœuds depuis takalaya D79, point 2 ci-dessous) :
`partie` → `accepte{au_plus: 1}` / `ordonné` dans le type, `vers` dans le rôle ; `contient` → `contient` dans le type, complète ;
`invisible_depuis_l_interieur {classe}` → `invisible_depuis{calque}` dans `classe` ; `arret {fichier}` → `puis{python:natifs}` dans
`fichier`, le calque des natifs rangé dans `schéma:python` (D75).

**Chiffres** (`poc/data/code_python/v3/rapport.json` ; `cd poc && ../.venv/bin/python -m code_python.vers_v3`) :

| mesure | résultat |
|---|---|
| opérations rejouées (180 fichiers de `poc/` + `test_takalaya.py`) | 873 682, en 4,8 s ; 0 erreur de schéma ; +317 Mo de mémoire pendant la traduction |
| nœuds venus du texte (`occurrence_in`) | 320 038, **0 fusionné** ; sans l'octet (`compound_in`) : 88 628 fusionnés |
| la base | 432 197 ids ; 157,7 Mo sur le disque (le jsonl : 104,2 Mo) ; `load` 0,48 s et +216 Mo ; `Archive.open` 0,7 ms et +0,1 Mo |
| aller-retour (`render_source`, et le rendu par les feuilles lues dans la base) | **181 / 181** identiques octet pour octet ; 0 défaut d'emboîtement, 0 nœud non atteint |
| portée : `resolve_name` contre les renvois `référence` | **0 désaccord** sur 114 339 occurrences (97 446 + 1 126 vers un symbole, 15 729 + 38 vers un natif) ; sans les règles de D75 : 15 768 désaccords |
| les 300 questions, par les lectures V3 | **300 / 300** (callers 37, callees 37, params 37, assigned 35, readers 35, defines 35, importers 35, bases 14, defline 35) |
| le motif de FORME_DATE par une version posée sur `dates.py` | rendu = rendu de l'analyseur, 3 octets ajoutés, rien hors du littéral, compile, `tests/test_dates.py` 1 échec / 8 (l'ancien contrat, §10.5) ; `rewind_version` → fichier identique |
| le renommage du `n` d'`est_annee` par une version | 3 occurrences neuves, rendu = rendu de l'analyseur, rien d'autre, compile, `tests/test_dates.py` 9 / 9 ; `rewind_version` → identique |
| les deux, consolidés par `fold_into` | le texte de la base = le rendu de l'analyseur ; le littéral neuf et les trois `nombre` à leur place, étendues (4150, 4156), (4185, 4191), (4216, 4222) |

Les lectures du répondeur V3 (`RepondeurV3`) : un calque par son chemin = `resolve_name` étage par étage depuis le projet (gardé si son
parent est le bon) ; « qui appelle » = `sources_in_family(cible, stats, appelle)` ; les paramètres = les liens `paramètre#1…` du
calque ; « assigné où » = les liens entrants `référence` du symbole dont l'attribut `contexte` est une liaison, puis `span_line` ;
« quels fichiers importent » = `matching(nom_importé, {attribut:module_résolu: «module»})` ; les bases = les liens `base#k` et leurs
étendues.

**Tests** : `poc/tests/test_code_python_v3.py` (6 tests, sautés si le `.so` manque) sur un petit dépôt — le vrai `dates.py` et un
fichier où une méthode `Schema.hacher` lit le `hacher` importé (le cas réel de `lecteur_paragraphe.py`, ligne 173), des natifs, une
classe dans une classe : le chargement à côté de l'ancien module, la traduction et l'aller-retour, les trois `n` d'`est_annee` (trois
nœuds, compte par forme 3, plus de 500 fusions sans l'octet), la portée (0 désaccord ; sans les règles, les natifs et `hacher`), 45
questions générées, les deux modifications.

**Ce qui reste** :
1. `✅` **Un type et un rôle de même nom** (cas, commentaire, fonction, gestionnaire, nom, paramètre) — fait le 27 octobre 2026
   (takalaya D76, décision de l'utilisateur : la nature fait partie de l'identité d'une entrée du schéma, pas de sous-calques) :
   `declare_type(S, "paramètre")` et `declare_role(S, "paramètre")` rendent deux nœuds sous le même nom ; `schema_type`,
   `schema_role`, `resolve_name_as` disent la nature ; `resolve_name_in("vocabulaire", "paramètre", S)` sans nature lève
   `TakalayaError` (`AmbiguousName`). Le contournement `rôle:<nom>` est retiré de `vers_v3.py` ; mêmes chiffres (873 682 opérations,
   0 erreur, 181 / 181, 0 désaccord, 300 / 300).
2. `✅` **`T →contient→ T`** (un dossier contient des dossiers, une fonction des fonctions) — fait le 27 octobre 2026 dans la nuit
   (takalaya D79 à D85, décision de l'utilisateur : des règles et des réservés propres à chaque type d'objet). **Une règle est un
   nœud** : le composé `règle{sorte: contient, cible: fonction, dans: fonction}` rangé dans le calque du type `fonction` ; les arêtes
   partent de la règle, aucune n'est réflexive (D13 intact). `vers_v3.py` écrit désormais toutes les règles `contient` de
   `schéma:python`, réflexives comprises (`regle(type, sorte, cible, au_plus=…)`, `add_rule` rend l'id de la règle-nœud) ; « une au
   plus » devient `accepte{cible: R, au_plus: 1}` (l'ancienne sorte `unique` n'existe plus) ; **une famille ne se développe qu'en ses
   types de sorte `nœud`** (un calque contenu se nomme : la famille `structure` contient `dossier`, `fichier` et `projet`, qu'elle
   laissait ranger dans une fonction ; `schema.py` `contient_type` suit la même règle). Les réservés de takalaya passent de 69 à 38
   (D84 : `invisible_depuis` 29, `puis` 30, `octet` 14 ; le vocabulaire de la prose devient des données de `schéma:prose`).
   **Mesuré** (`rapport.json` du 27 octobre 2026 à 23 h 50) : 873 682 opérations, 0 erreur de schéma (0 violation), **1 550
   règles-nœuds** ; traduction 4,0 s contre 4,7 s avec le module d'avant (trois passes chacun, en alternance : le cache des règles
   résolues de takalaya, D86) ; 433 716 ids (432 197 avant : les règles sont des nœuds) ; 158,0 Mo sur le disque ; aller-retour
   **181 / 181** ; portée **0 désaccord** sur 114 339 occurrences (0,80 s contre 0,84 s) ; **300 / 300** questions ; après les deux
   modifications : 181 / 181, 0 désaccord, 300 / 300. Un dossier, un fichier mis dans une fonction sont refusés (`TypeNotContained`),
   une fonction dans une fonction passe (`poc/tests/test_code_python_v3.py`, `test_les_regles_sont_des_noeuds_completes`).
3. `✅` **Après `fold_into`, l'arbre suit le texte** — fait le 27 octobre 2026 (takalaya D78, côté takalaya : c'est l'invariant « l'arbre
   = le texte »). `version_replace` reconstruit les composés qui entourent l'ancien nœud dans le texte, jusqu'au calque (la comparaison
   `1000 <= n <= 2100`, le `and`, le `return` d'`est_annee`) ; les anciens restent connus, à compte 0, sans étendue, sans liens, leur
   projection retirée du profil ; `corps#k` vise le `return` neuf. `vers_v3.py` : le renvoi `référence` de l'occurrence renommée est
   recopié sur la neuve, la dénotation `nombre` écrite après `fold_into` ; `parcours_de_l_arbre` (l'arbre sans les étendues) : 0 ancien
   atteint (3 avant D78, et 1 pour le motif de FORME_DATE), 3 + 1 neufs atteints (0 avant) ; après modification, 181 / 181
   identiques par les feuilles, portée lue sur l'arbre 0 désaccord sur 114 339 occurrences, 300 / 300 questions
   (`rapport.json`, clés « arbre après fold_into (D78) » et « après modification »).
4. `⬜` L'installation du module V3 dans le `.venv` et la reconstruction des bases, au point convenu (CLAUDE.md, point 7 a).

---

# 11. Le chantier du code, monde B (28 octobre 2026)

`✅` fait · `🔸` proposé · `⬜` ouvert. Codé par l'assistant (sous-agent), sur processeur seulement (la carte graphique sert à un autre
entraînement), en suivant les réponses de l'utilisateur du §8.4.

## 11.1 — Ce qui a été décidé, et ce que ça demande `✅`

**Monde B, sur un cas.** Pour ajouter un paramètre `strict` à `est_date` (`poc/ingestion/dates.py`), le modèle n'écrit pas la ligne
`def est_date(base: str, strict: bool=False) -> bool:` ; il écrit des **opérations sur des nœuds** — « crée un `paramètre` dont le
`nom` est `strict`, l'`annotation` `bool`, le `défaut` `False` ; range-le en `paramètre#2` d'`est_date` » — dans une **version** (une
pile de changements posée sur le calque du fichier, takalaya D69, qu'on rend, teste, consolide ou jette). **takalaya écrit le texte**.
Trois pièces en découlent, une par étape de ce chantier :
1. **une règle de rendu par type**, en données dans le schéma : comment s'écrit un `paramètre`, un `si`, un `appel` (§11.2 ; takalaya
   D87 à D91) ;
2. **un jeu de modifications réelles écrites en opérations** : ce que le modèle apprendra à produire (§11.3) ;
3. **une convention en texte** pour ce que le modèle lit (la vue d'un nœud) et écrit (`<op> … </op>`), et l'exécuteur qui l'applique
   (§11.4) ;
4. **les exécuteurs qui écrivent des faits** : le résultat des tests, les types relevés par une trace d'exécution, rangés dans la
   version de la tâche avec leur provenance (§11.5 ; §8.4 point 4).

## 11.2 — La règle de rendu par type (étape 1) `✅`

**Ce que c'est.** Un **gabarit** est un texte court rangé dans le calque d'un type de `schéma:python` (une règle-nœud de sorte `rendu`,
takalaya D87) qui dit comment écrire un nœud de ce type depuis ses parties. Celui de `paramètre` :
`{nom}[: {annotation}][={défaut}]` (plus les `*`, `**`, `/` et `*,` selon l'attribut `sorte`) : `[ … ]` n'est écrit que si la partie
nommée existe. Celui de `opération_binaire` déclare la priorité de chaque opérateur (`+` 13, `*` 14) : `(1 + 2) * 3` reçoit ses
parenthèses parce que le contexte de l'opérande gauche de `*` (14) dépasse la priorité de `+` (13) — la règle d'`ast.unparse`. Le
langage des gabarits est décrit dans takalaya D88 ; les 73 gabarits de Python sont dans `poc/code_python/schema.py` (`GABARITS`),
écrits dans la base par `vers_v3.py` ; le moteur de takalaya (`render.rs`) ne connaît aucun mot de Python. Un schéma JSON et un schéma
XML, écrits par leurs seuls gabarits, sont rendus par le même moteur (takalaya T11.30).

**Ce que takalaya rend** (D89) : un nœud existant garde son texte source octet pour octet ; un nœud neuf est écrit par son gabarit ; un
nœud existant dont la version a changé les parties (un lien `paramètre#2` ajouté à `est_date`) est **réécrit au plus près** : le texte
source est recopié partout où rien n'a changé, et la partie neuve écrite à côté avec le séparateur du gabarit. Après `fold_into`,
chaque nœud écrit a l'étendue de son texte (D90), ce qui permet une seconde modification sur un nœud né dans la première.

**Ce qu'il a fallu ajouter à l'analyseur** (attributs, pour que la règle ait ce qu'il faut) : le préfixe et le guillemet d'une f-string
(`f"`), le texte d'un morceau de f-string quand deux chaînes sont collées (`texte_fstring`), `multiligne` pour deux chaînes collées sur
deux lignes (écrites entre parenthèses), `étoile` pour `except*`, `asynchrone` pour `async for` et `async with`.

**Mesures** (`cd poc && ../.venv/bin/python -m code_python.rendu_regles`, sortie `data/code_python/v3/rendu_regles.json` ; 186 fichiers :
185 de `poc/` au 28 octobre 2026, plus `takalaya/code/tests/python/test_takalaya.py`) :
- **(a) le sens** : chaque fichier écrit par les SEULES règles (`render_rules`, aucun texte source) a **le même arbre `ast` que
  l'original : 186 / 186**. **Le texte** : 127 / 186 fichiers sont identiques caractère pour caractère à `ast.unparse` du même fichier
  (littéraux écrits comme dans la source : un littéral s'écrit par son texte, `"x"` reste `"x"`). Les 59 autres ne diffèrent que dans
  des f-strings : les 74 lignes qui diffèrent contiennent toutes une f-string (la référence recopie la f-string de la source ; la règle
  écrit deux f-strings collées en une seule, et ses expressions intérieures par les règles : `{sum((p for p in x))}`). Rendu des 186
  fichiers : 0,63 s.
- **(b) ce que le rendu perd de la mise en forme** : sur 55 950 lignes de l'original, 14 361 (25,7 %) ne se retrouvent pas telles quelles
  dans le rendu par les règles : 3 475 lignes vides (le rendu met une ligne vide avant un `def`, l'original deux), 1 866 lignes de
  commentaire seul (aucun gabarit n'écrit les commentaires), 9 020 lignes de code dont la mise en forme change (une instruction coupée
  sur plusieurs lignes réécrite sur une, un commentaire en fin de ligne perdu, des parenthèses ou des espaces normalisés).
  C'est ce que coûterait d'écrire tout un fichier par les règles ; une modification ne réécrit que les nœuds neufs (point c).
- **(c) `est_date` modifiée par les seules opérations** (aucun texte donné ; chaque nœud neuf est une occurrence neuve, takalaya D91) :
  le paramètre `strict: bool=False` et l'instruction `if strict:` / `assert isinstance(base, str)` (un `si`, une `assertion`, un `appel`
  neuf, leurs `nom` avec leur renvoi `référence` vers le paramètre et les natifs). `render_source` ne change que la ligne du `def` et
  ajoute les deux lignes ; **le fichier compile ; `tests/test_dates.py` : 9 passed** ; la base ne voit rien pendant la version ; une
  version qui ajoute le paramètre puis `rewind_version` : le fichier identique octet pour octet ; après `fold_into`, l'étendue du
  paramètre neuf est `strict: bool=False`, celle de l'appel `isinstance(base, str)` ; une version qui retire les deux ajouts rend le
  fichier d'origine.

**Le choix d'écriture `🔸`** : les gabarits suivent `ast.unparse` ; deux écarts avec le code du dépôt (PEP 8) se changent dans les
données sans une ligne de Rust : `strict: bool = False` (unparse écrit `bool=False`) et deux lignes vides avant un `def` de premier
niveau (unparse en met une). À trancher par l'utilisateur.

## 11.3 — Le jeu de modifications en opérations (étape 2) `✅`

**Ce que c'est.** Chaque fichier modifié d'un commit est analysé avant et après (`analyseur.py`) : deux arbres. `differences.py` apparie
leurs nœuds à la manière de GumTree (Falleri 2014) — d'abord les calques de même type et de même nom qualifié, puis les sous-arbres
identiques (même empreinte, au moins deux nœuds), puis un parent avec le nœud d'avant qui contient le plus de ses descendants appariés
(Dice ≥ 0,5), puis sous chaque paire les enfants identiques, de même rôle, de même rôle général. Ce qui n'est pas apparié est **créé** ;
ce qui est apparié et a changé (étiquette ou enfants) est créé à neuf et **remplacé** à sa place (takalaya reconstruit les parents, D78) ;
les parties d'un calque sont **liées** ou **déliées** ; une occurrence `nom` dont seul le nom change est **renommée**. Déterministe : tout
est parcouru dans l'ordre du texte. Puis les opérations sont rejouées dans une version posée sur le fichier d'avant et `render_source` est
comparé au texte d'après octet pour octet.

**Un cas réel** (CommitPackFT, dépôt `capybaralet/fuel`, licence MIT, `setup.py`, « Add fuel-download to installed scripts ») :
`scripts=['bin/fuel-convert']` → `scripts=['bin/fuel-convert', 'bin/fuel-download']` ; trois opérations, rejouées par les seules règles :

    <op> créer $1 littéral dans=#1931 texte='bin/fuel-download' sorte=str </op>
    <op> créer $2 liste dans=#1931 élément#1:#2134 élément#2:$1 contexte=lecture </op>
    <op> remplacer #2136 $2 </op>

La liste neuve est écrite au plus près (D89) : `#2134` (le littéral d'avant) garde son texte, le séparateur `, ` vient du gabarit.

**Trois niveaux d'exactitude.** (1) **par les seules règles** : les opérations sans aucun texte ; (2) **avec les textes des nœuds neufs** :
le haut d'un morceau neuf que la règle n'écrit pas comme le texte d'après porte son texte (lignes vides avant lui et commentaire de fin de
ligne compris) — c'est la mise en forme que les règles perdent, pas une information que le modèle aurait à écrire ; (3) **avec la mise en
forme** : en plus, le plus petit nœud existant qui contient le premier écart reçoit son texte d'après (jusqu'au fichier entier).

**Chiffres** (`cd poc && ../.venv/bin/python -m code_python.jeu_operations --source git|commitpackft`, sorties
`data/jeux/code/operations_<source>.jsonl` et `.resume.json`) :
- **git** (les 100 commits de `modifications_git.jsonl`, 331 fichiers modifiés) : **331 / 331 rejoués octet pour octet**, 100 / 100
  commits ; par les seules règles 23 fichiers, avec les textes des nœuds neufs 114, avec mise en forme 194. Opérations par commit :
  médiane 720, moyenne 1 212, max 9 318 (ces commits ajoutent 993 fonctions : chaque nœud d'un code neuf est un `créer`) ; par sorte :
  créer 92 115, lier 17 398, délier 7 678, remplacer 1 620, créer_calque 1 523, texte 433, renommer 380, attribut 10. Textes donnés :
  6,0 Mo sur 10,9 Mo de fichiers d'après, dont 4,3 Mo pour 111 fichiers où l'écart restait dans le texte du fichier (un commentaire en fin
  de dernière ligne d'une fonction, des lignes vides entre deux fonctions : hors de l'étendue de tout nœud). **Tests exécutables** : 84
  commits ont des tests ; lancés dans une copie de `poc/` à l'état du commit (`git archive`, sans `data/`), **ceux de 82 / 84 passent**.
- **CommitPackFT Python** (Muennighoff 2023, `bigcode/commitpackft`, `data/python/data.jsonl`, 56 025 commits d'un fichier, 132 Mo,
  téléchargé le 28 octobre 2026 dans `data/jeux/code/commitpackft/` avec son `MANIFEST.json`) : gardés les dépôts à licence permissive
  (mit 26 394, bsd-3-clause 9 827, apache-2.0 9 819, bsd-2-clause 2 975, isc 543, unlicense 389, cc0-1.0 205 : 50 152) ; écartés agpl-3.0
  4 380, lgpl-2.1 821, mpl-2.0 528, artistic-2.0 85, epl-1.0 31, inconnue 28, et 12 004 commits qui créent, renomment ou vident le fichier.
  Sur 38 148 fichiers : 3 054 non analysables (du Python 2), 363 erreurs (des cas de l'analyseur et du traducteur : un nom pris deux fois
  dans un calque, un attribut vide), **34 731 / 35 094 rejoués octet pour octet (99,0 %)** — **14 609 par les seules règles (41,6 %)**,
  6 052 avec les textes des nœuds neufs, 14 070 avec mise en forme ; opérations par commit : médiane 10, moyenne 23, max 427 ; 157 s sur 20
  processus. Textes donnés : 17,4 Mo sur 32,1 Mo (7,9 Mo dans 8 502 fichiers où le fichier entier a dû être donné).
- **Tests exécutables de CommitPackFT** : aucun (un fichier sans son dépôt) : 0 %.

## 11.4 — Ce que le modèle lit et écrit (étape 3) `✅`

`poc/code_python/convention.py`. **La vue d'un nœud** (profondeur bornée, voisins utiles), lue sur la vraie base :

    #3742 fonction est_date « def est_date(base: str) -> bool: » [dates.py:162-165]
      nom: #3745 nom « est_date »
      paramètre#1: #3750 paramètre « base: str »
        nom: #3747 nom « base »
        annotation: #3749 nom « str »
      retour: #3752 nom « bool »
      corps#1: #3756 instruction_expression « """« d:1899-12-06 » est une date ; « d:ream » (le groupe D:… »
      corps#2: #3768 renvoi « return FORME_DATE.fullmatch(base) is not None »
      appelé par : #6353 l. 396 dans <listcomp> ; #7769 l. 501 dans <genexpr>@32466 ; #9067 l. 610 dans <listcomp>
      lit : str #2103 (natif) ; bool #2107 (natif) ; FORME_DATE #2175 (variable)

**Les opérations en texte** : `<op> verbe arguments </op>`, un nœud existant `#id`, un neuf `$k`, une partie `rôle:nœud`, un attribut
`clé=valeur` (nu si c'est un mot, en JSON sinon) ; l'exécuteur en texte (`ExecuteurTexte`) applique chacune dans la version et rend
`ok $3 = #50123` ou `erreur : $9 inconnu`, `erreur : opération illisible …`, ou le refus du schéma (comme `requetes.py`).
**Preuve** : chaque modification rejouée des deux jeux est écrite en texte, relue (le même dict), puis rejouée par l'exécuteur en texte
dans une version neuve jusqu'au texte d'après : **git 331 / 331, CommitPackFT 34 731 / 34 731** (14,5 et 64,8 millions de caractères
d'opérations).

## 11.5 — Les exécuteurs qui écrivent des faits (étape 4) `✅`

`poc/code_python/executeurs.py`, `traceur_types.py`. **Les faits** sont des composés d'un schéma en données, `schéma:exécution` : une
`tâche` (un calque racine) contient des `résultat_de_test{test, nom_du_test, verdict, exécuteur, version, empreinte}`, des
`type_observé{site, receveur, appelé, exécuteur: trace, version, empreinte}` et des `type_déduit{site, receveur, exécuteur:
règles:schéma:python, règle}`, écrits dans la version de la tâche (`open_version(None)`) ; l'empreinte est celle des textes rendus par la
version (16 chiffres hexadécimaux). Chaque sorte de fait a sa règle de rendu : un fait relu s'écrit
`tests/test_apercu.py::test_echantillon_a_graine_fixe : réussi (pytest, version 0)` ou `re.Pattern à l'appel PARENTHESE_FINALE.sub("",
texte) (trace, version 0)`.

**Mesures** (un instantané de `poc/`, analysé et rejoué dans une base V3 de 481 125 ids ; la suite de tests tracée par `sys.monitoring` :
`1 failed, 449 passed, 22 skipped` en 48 s) : 472 résultats de test, 18 845 types observés (19 967 sites d'appel exécutés, 18 913
appariés à l'étendue exacte d'un nœud `appel`), 1 556 types déduits par les règles. **Part des appels non résolus de la forme
`objet.méthode(…)` typés** : dans le code (hors tests), 9 948 appels : **trace 5 171 (52,0 %), règles 1 498 (15,1 %), l'une ou l'autre
5 740 (57,7 %)** ; dans les tests, 1 482 : trace 1 379 (93,0 %), règles 58. **Accord** quand les deux typent : 980 / 985 (deux
`pathlib.Path` relevés `_io.TextIOWrapper`, trois `dict` relevés `defaultdict`, une sous-classe). Les règles statiques sont des données
de `schema.py` (`TYPES_STATIQUES` : la forme d'une expression, les natifs qui rendent un type, l'annotation d'un paramètre, une variable
liée une fois, les méthodes qui rendent un type). **L'invalidation** : la version ajoute `strict=False` à `est_date` ; le type relevé sur
son site (`FORME_DATE.fullmatch(base)`, `re.Pattern`) est retiré (18 845 → 18 844 types valides) ; les tests de `test_dates.py` relancés
sur cette version écrivent 9 faits « réussi » d'une autre empreinte (`542d3bf9…` contre `fd78ff9d…`) ; `rewind_version` rétablit le type
et retire les 9 résultats ; `fold_into` garde 20 873 faits dans la base.

## 11.6 — Ce qui reste avant d'entraîner le modèle `⬜`

1. `🔸` **Le style des gabarits** (à trancher par l'utilisateur) : les deux jeux existent et sont mesurés (§11.8).
2. `✅` **Les commentaires et les lignes vides** : des nœuds du bloc (§11.7).
3. `⬜` **La cible d'entraînement** : les opérations sans texte (niveau 1) ; le jeu les a pour 22 213 fichiers de CommitPackFT et 67 de git
   (par les seules règles) ; il manque l'entrée du modèle (le message du commit, la vue des nœuds concernés) mise en forme, et la mesure
   (la part des modifications dont les tests passent).
4. `✅` Les 363 erreurs de CommitPackFT, le `dans→` d'une fonction déplacée, la portée des nœuds neufs (§11.9).
5. `✅` L'invalidation par dépendance (§11.9).
6. `✅` (§11.10) Un élément ajouté à une liste écrite sur plusieurs lignes prend le séparateur de la source ; un nœud existant sous un
   parent neuf garde sa priorité et suit son indentation. `✅` (§11.12) Un nœud NEUF trop large est coupé par sa règle ; `🔸` couper ou
   non (la mesure : couper fait perdre des fichiers identiques sur CommitPackFT et git).

## 11.7 — Les commentaires et les lignes vides, nœuds du bloc `✅` (28 octobre 2026)

**Ce que c'est.** Trois types de `schéma:python` (famille `mise_en_forme`), éléments des blocs (`corps`, `sinon`, `finalement`) à leur
rang, avec leur gabarit en données : `commentaire` (une ligne qui ne porte qu'un commentaire ; `colonne` s'il n'est pas à
l'indentation du bloc), `commentaire_de_fin` (le commentaire d'une fin de ligne : après l'instruction de la ligne, ou premier élément du
bloc dont c'est l'en-tête), `ligne_vide{lignes: n}` (une suite de lignes vides ; son étendue est son texte, takalaya D107). Exemple : une
fonction neuve `def g(a):  # neuve` / `    # le calcul` / `    b = a + 1  # un de plus` / *(vide)* / `    return b` / `    # fin`
s'écrit par les seules opérations, octet pour octet. Un commentaire après la dernière instruction d'une fonction va au corps de la
fonction s'il est à son indentation (la fonction s'étend jusqu'à lui), sinon au bloc qui l'englobe. Les commentaires d'une expression sur
plusieurs lignes restent des parties `commentaire#k` qu'aucun gabarit n'écrit (103 lignes de poc/).

**Chiffres** (`jeu_operations.py`, `rendu_regles.py`, style `unparse`) :
- CommitPackFT (35 094 fichiers analysables) : par les seules règles **14 609 (41,6 %) → 22 213 (63,3 %)** ; textes des nœuds neufs
  6 052 → 5 053 ; mise en forme 14 070 → 7 828 ; erreurs **363 → 0** ; fichiers à texte entier donné **8 502 (7,9 Mo) →
  1 853 (1,8 Mo)** ; octets de texte donnés 17,4 → 9,5 Mo sur 32,5 ; nœuds créés par les opérations : 17 966 `ligne_vide`, 10 008
  `commentaire`, 886 `commentaire_de_fin`.
- git (331 fichiers des 100 commits de Cortex) : par les seules règles **23 → 67** ; textes 114 → 57 ; mise en forme 194 → 207 ;
  fichiers entiers **111 (4,3 Mo) → 9 (0,34 Mo)** ; octets de texte 6,0 → 2,4 Mo sur 10,9.
- poc/ écrit par les seules règles (224 fichiers) : même arbre `ast` 224 / 224 ; identiques à l'original 17 ; lignes perdues 9 232 /
  66 284 (13,9 %, contre 14 361 / 55 950 = 25,7 % avant) : vides **3 475 → 0**, commentaires seuls **1 866 → 103**, instructions
  coupées sur plusieurs lignes 6 031, autres 3 098.
- `vers_v3.py` : aller-retour 224 / 224, portée 0 désaccord sur 145 410 occurrences, 300 / 300 questions.

**Défauts trouvés et corrigés en chemin** : l'appariement prenait la première de deux lignes vides identiques (maintenant : celle dont
les voisins sont appariés) ; un `for` décalé dont un appel intérieur change était écrit deux fois (les `remplacer` viennent maintenant
après les liens des calques, un `délier` vise le nœud lié dans la base) ; takalaya D107 (blancs, saut de tête, `version_set` exact).

## 11.8 — Le style d'écriture : deux jeux de données `🔸` (à trancher par l'utilisateur)

**De quoi on parle.** Le style dit comment takalaya écrit un nœud NEUF (un nœud existant garde son texte) : (1) l'espace autour du `=`
d'un défaut annoté, (2) les lignes vides qu'une définition (`def`, `class`) met devant elle quand l'élément qui la précède n'est ni une
ligne vide ni un commentaire. L'analyseur ne range une `ligne_vide` devant une définition que si elle diffère du style : le style change
donc aussi ce que le modèle doit écrire. `schema.STYLES`, sélection par `--style` ou `CORTEX_STYLE_PYTHON` ; le défaut reste `unparse`.

**Les deux mondes, sur ce qu'on aurait.**
- **`unparse`** (aujourd'hui) : `def est_date(base: str, strict: bool=False)` ; une ligne vide avant chaque définition. Deux fonctions de
  premier niveau séparées par deux lignes vides portent un nœud `ligne_vide{lignes: 2}` entre elles.
- **`pep8`** : `def est_date(base: str, strict: bool = False)` ; deux lignes vides avant une définition de premier niveau, une dans une
  classe : entre deux fonctions de premier niveau, aucun nœud.

| mesure (même instantané, mêmes commits) | `unparse` | `pep8` |
|---|---|---|
| poc/ (224 fichiers, 66 284 lignes) : lignes que les règles ne redonnent pas | 9 232 | **8 806** (−426, des `x: int = 0`) |
| poc/ : nœuds `ligne_vide` rangés | 3 901 | **1 846** |
| CommitPackFT (35 564 fichiers d'après) : identiques à l'original par les règles | 11 284 | 11 300 |
| CommitPackFT : lignes perdues / 1 129 615 | 265 906 | 265 872 |
| CommitPackFT : nœuds `ligne_vide` rangés | 147 679 | **129 644** |
| jeu git : fichiers par les seules règles / 331 | 67 | 70 |
| jeu git : textes des nœuds neufs / mise en forme | 57 / 207 | 137 / **124** |
| jeu git : `ligne_vide` créés par les opérations | 558 | **154** |
| jeu git : octets de texte donnés | 2,38 Mo | **1,88 Mo** |
| jeu CommitPackFT : fichiers par les seules règles / 35 094 | 22 213 | 22 295 |
| jeu CommitPackFT : `ligne_vide` créés par les opérations | 17 966 | 16 243 |
| jeu CommitPackFT : octets de texte donnés / fichiers à texte entier | 9,53 Mo / 1 853 | 9,11 Mo / 1 691 |

**La question** : quel style takalaya écrit-il pour le code neuf du modèle ? Le code de Cortex suit PEP 8 (le style `pep8` y retire
2 055 nœuds de lignes vides et 426 lignes réécrites) ; sur CommitPackFT les deux sont presque égaux (peu d'annotations de type dans ce
code de 2012 à 2020).

## 11.9 — Les cas non traités `✅` (28 octobre 2026)

- **Les 363 erreurs de CommitPackFT** (toutes corrigées, un test chacune, `tests/test_code_python_erreurs.py`) : 308 « le nom désigne
  déjà » (deux `def number` d'une propriété et de son setter, ou un import de secours et une définition du même nom : le calque prend son
  nom suivi de son octet) ; 24 « nom de notion vide » (`from .. import api` au-delà de la racine : le nom relatif garde ses points) ; 19
  « lien réflexif » (`from subprocess import *` dans `…/subprocess.py` : sauté) ; 7 `IndexError` (la marque U+FEFF : 3 octets sur la ligne
  1) ; 4 `RecursionError` (`json.py` qui importe `json` : la profondeur suit la chaîne) ; 1 `TokenError` (des `\r` seuls : non
  analysable).
- **Le `dans→` d'une fonction déplacée** : l'opération `déplacer` (takalaya D108, `version_move_calque`) ; 24 dans le jeu git, 332 dans
  CommitPackFT ; test : une méthode sortie de sa classe a, après `fold_into`, le fichier pour parent et s'y résout.
- **La portée des nœuds neufs** (`portee_neuve.py`, takalaya D108 `version_denote_in_calque`, `version_resolve_name`) : chaque nom neuf
  liant reçoit son symbole (le paramètre, le nom importé, sinon une variable) dénoté dans son calque ; chaque nom neuf, son renvoi
  `référence→` ; une lecture existante qu'une liaison neuve ombre est résolue de nouveau. Mesure : les modifications rejouées par les
  seules règles, consolidées, comparées à l'analyse du texte d'après (même étendue, même symbole décrit par type, nom, chemin) :
  **git 825 / 836 occurrences neuves justes (témoin sans portée : 0 / 836), existantes 60 350 / 60 437 ; CommitPackFT 53 698 / 56 774
  neuves (94,6 %), 548 836 / 556 102 existantes (98,7 %), 316 lectures existantes ombrées réécrites.** Tous les natifs du langage sont
  dans `python:natifs` (un `isinstance` neuf trouve le sien).
- **L'invalidation par dépendance** (`executeurs.py`, `invalider_par_dependance`) : quand une version change `f`, les types relevés chez
  ses appelants, de proche en proche (le renvoi `appelle→`), sont retirés. Sur poc/, la modification d'`est_date` : 1 type retiré sur
  son site, puis **1 975 par dépendance** dans 179 fonctions (distance 1 : 516, 2 : 995, 3 : 325, 4 : 121, 5 : 10, 6 : 8). Test : la
  chaîne `nettoyer` ← `lire` ← `main`. Ouvert : la profondeur à garder (tout le graphe d'appel retire 10 % des 19 492 types relevés pour
  un paramètre ajouté) ; une distance 1 en retirerait 516.

## 11.10 — Le rendu au plus près, la portée, la vitesse `✅` (28 octobre 2026)

Rapport : `docs/rapports-agents/2026-10-28-chantier-code-rendu-et-vitesse.md` ; takalaya D117 à D123.
- **La vitesse** (sorties identiques octet pour octet, mesuré en alternance) : jeu de modifications −25 % (git) et −34 % (CommitPackFT) ;
  `version_occurrence_in` 62 → 9 µs (D117) ; `render_rules` sans régression (1,6 µs par nœud, 3 ms par fichier ; le 1,51 s venait de la
  charge).
- **La réécriture au plus près garde la forme de la source** (D121, D122) : séparateurs d'une liste sur plusieurs lignes, bords (une
  parenthèse de n-uplet), indentation d'un bloc déplacé, priorité d'une partie existante sous un parent neuf. Rendu par les seules
  opérations : CommitPackFT 25 879 / 35 094 fichiers identiques au texte d'après (73,7 %, contre 63,3 %), erreurs de syntaxe 2 122 → 384 ;
  git 92 / 331 (contre 67).
- **Les liens de structure d'une version** (D120, avec D114) : un composé ne reçoit pas de lien de structure (créer le neuf puis
  remplacer) ; une projection n'est pas une partie. Un générateur seul argument prend les parenthèses de l'appel.
- **La portée des nœuds neufs** : 99,3 % des occurrences neuves de CommitPackFT justes (94,6 %) — `renommer_calque` (D123), appariement dans
  le calque correspondant, paramètres liés d'abord, noms implicites, `global`. `🔸` à trancher : un nom lié deux fois (une `variable`, comme
  l'analyseur, ou le premier symbole).

## 11.11 — Le déterminisme de l'analyse, les rendus faux, les f-strings exactes `✅` (28 octobre 2026)

Rapport : `docs/rapports-agents/2026-10-28-chantier-code-determinisme-et-fstrings.md` ; takalaya D125 à D127.
- **Le déterminisme** : la catégorie d'un module importé (`bibliothèque standard`, `installé`, `introuvable`, `compilé dans le dossier`)
  ne vient plus de `importlib.util.find_spec` (qui voyait le dossier courant, `poc/data/`, et les chercheurs de setuptools) mais d'une
  liste figée versionnée, `poc/code_python/modules_connus.json` (refaite par `python -m code_python.analyseur --figer-modules`), et de la
  racine déclarée du projet ; les liaisons des noms `global` vont au fichier dans l'ordre du texte (pas celui d'un ensemble, qui suit
  `PYTHONHASHSEED`). Preuve : l'analyse de poc/ (un même instantané) et des 38 148 fichiers de CommitPackFT lancée depuis `poc/`, depuis
  une copie du code sans `data/`, depuis un dossier qui contient des paquets `utils/`, `tests/`…, avec trois graines et deux ordres
  d'import : 0 fichier différent (avant : 38, 1 125 et 11).
- **Les rendus faux par les seules opérations** (`code_python/sens_du_rendu.py`) : CommitPackFT erreurs de syntaxe 258 → 58, autre sens
  110 → 38, identiques 25 879 → 26 621. L'analyseur note ce que `ast` ne dit pas : les parenthèses d'une classe vide, d'un `from … import
  (…)`, d'un n-uplet ; `sinon_bloc` (`else:` + `if` contre `elif`) ; l'étendue d'un paramètre couvre son `*`, `**`, `*, `, `, /`.
  takalaya D125 (les blancs d'une partie retirée ou remplacée), D126 (un nœud recopié dans un autre contexte — mode, voisins,
  indentation — est réécrit).
- **Les f-strings exactes** : leurs morceaux bruts entre les `{…}`, les blancs, le `=`, les parenthèses et la conversion implicite d'une
  valeur formatée, le guillemet de fin, les chaînes collées sur deux lignes ; écrites exactement par leurs seules règles : poc/ 1 865 →
  1 992 sur 2 001, CommitPackFT 497 → 545 sur 550 (le reste : les blancs d'une expression dans les accolades).

## 11.12 — Un nœud neuf trop large est coupé par sa règle `✅` codé · `🔸` le choix (28 octobre 2026)

takalaya D127 : `{?≤N}…{:}…{;}` (la branche « alors » gardée si elle tient dans N colonnes ; `≤` : la plus longue ligne du fichier ;
`≤N+` : au moins N), `{R¶PAS¶SÉP}` (un élément par ligne), `{⇤}` + `{R⇥SÉP}` (remplie, continuée sous le premier élément). Les gabarits
de Python (`schema._coupee`) coupent un appel, une liste, des paramètres, un `from … import` neufs ; le style donne la largeur (`unparse` :
`79+` ; `pep8` : `79` ; `None` : jamais) et la forme (`alignée`, la forme de 914 des 976 appels coupés de poc/ ; `accrochée`, celle de
black). **Mesure** (fichiers identiques au texte d'après par les seules opérations) : style `unparse` CommitPackFT 26 621 sans coupure →
26 447 coupée, git 95 → 96 ; style `pep8` CommitPackFT 26 628 → 26 281, git 103 → 78 ; poc/ écrit par les seules règles, lignes perdues
8 870 → 8 390. **La question** (`🔸`) : couper les nœuds neufs ou non — les sources de CommitPackFT et de Cortex gardent souvent des lignes
plus longues que 79 colonnes.


## 11.13 — Le pilote sur les vrais commits : lire la demande, écrire du code neuf `✅` mesuré (1ᵉʳ novembre 2026)

Détail : `docs/PLAN-REFLEXION.md` §17 ; rapport `docs/rapports-agents/2026-11-01-pilote-commits.md`. Le pilote du monde B (§11.4 : il écrit
des `<op>` dans une version, takalaya rend le texte) reçoit le message d'un vrai commit et la base du fichier d'avant, jamais le texte
d'après, et est jugé par le protocole du témoin sans takalaya (pytest du commit, arbre `ast` identique, fichier qui diffère et compile).
Deux capacités ajoutées : **les mots du message sont des éléments pointables** de l'état (et un trait dit si un nœud visible porte un mot du
message) ; **une tête texte** écrit une valeur neuve par morceaux — d'abord pointés (message, noms visibles), sinon des jetons d'un
alphabet de 676, chaque morceau masqué par ce que takalaya accepte (identifiant, littéral conforme à sa `sorte`, nom pas déjà pris).
Résultat (0,45 M et 2,2 M) : il va au bon endroit (90 %), fait compiler un fichier changé (65 à 88 %), 0 action hors du masque, mais
**3 commits réels non triviaux sur 2 410** (CommitPackFT, des littéraux de `setup.py` dont le message donne le mot) et **0 pytest vert sur
79** (Cortex ; plafond des fichiers `M` seuls : 54 / 84 ;
borne de l'environnement avec le solveur : 17 / 79). Le maillon faible : le morceau de texte libre (19 % justes) — 60 % des valeurs neuves
d'un commit ne sont ni dans le message ni dans le fichier. Mesuré aussi : ce que couvriraient la recopie (37 à 66 %), les jetons libres
(34 à 60 %, 4 jetons en médiane) et la recherche de code de même forme (52 à 62 % des nœuds composés copiables à ≤ 2 changements).
