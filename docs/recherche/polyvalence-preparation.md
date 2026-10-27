# Préparation : la polyvalence de takalaya pour le code et pour les paragraphes en anglais

Écrit le 27 octobre 2026 au soir. Lecture et mesures seulement : aucun fichier des dépôts n'a été modifié, rien n'a été commité, la
carte graphique n'a pas servi (les tests ont tourné avec `CUDA_VISIBLE_DEVICES=""`). Scripts et sorties dans ce dossier
(`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/discussion/`).

**La vision discutée, rappelée.** Une boucle commune au code et à la prose :
1. lire (l'analyseur Python ou le lecteur de prose écrit des calques) ;
2. interroger takalaya ;
3. proposer une modification dans une **version** (le calque qu'on peut jeter ou consolider, takalaya V3) ;
4. rendre le texte ;
5. vérifier (code : réanalyse, compilation, tests ; prose : relecture) ;
6. consolider ou rembobiner.

takalaya porte la structure, les règles et la mémoire ; le modèle (≤ 50 M de paramètres) choisit parmi ce que takalaya offre et met
en mots.

---

# 1. Les chiffres qui comptent le plus

1. **Il n'existe presque pas de paragraphes de Wikipédia fidèles à leurs faits.**
   - Le filtre de l'interface générative garde une phrase seulement si ses faits alignés couvrent tout son contenu. Il garde 535 379
     phrases du train, soit 4,5 %.
   - Si on exige que toutes les phrases d'un paragraphe passent ce filtre, il reste **5 335 paragraphes de 2 ou 3 phrases** (5 308
     de 2, 27 de 3) sur 9,36 M de paragraphes alignés.
   - Conséquence : un modèle qui écrit des paragraphes ne peut pas apprendre sur des paragraphes entiers fidèles. Le paragraphe doit
     être composé : plan, puis phrases fidèles, puis pronoms.

2. **Le plan d'une introduction de biographie est très régulier ; le reste de l'article ne l'est pas.**
   - Le jeu V2 contient 1,67 M de biographies (sujet Wikidata P31 = Q5, c'est-à-dire « humain »). On y prend l'ordre de première
     mention des 12 relations les plus fréquentes.
   - Sur les 1,26 M qui en ont au moins 3, l'accord avec l'ordre de consensus est fort : **tau de Kendall moyen 0,824**, contre 0,001
     pour un ordre tiré au hasard. **64,6 %** des biographies suivent exactement le consensus. Le tau vaut 1 quand l'ordre est
     identique, 0 quand il est au hasard.
   - Exemple : la date de naissance précède la date de mort dans 99,0 % des cas (dans la même phrase pour 97,1 %, « (born 1952 – died
     2001) »).
   - Hors du paragraphe 0, les paires de relations ne suivent le consensus que dans **63,6 %** des cas, alors que le hasard donne 50 %.
   - **Seuls 28,9 % des paragraphes d'une biographie portent au moins un fait Wikidata aligné**, contre 97,6 % pour le paragraphe
     d'introduction (mesure sur 3 863 biographies).
   - Conséquence : un « plan par type » appris est sûr pour l'introduction. Pour le corps de l'article, les faits Wikidata ne disent
     presque rien du contenu.

3. **Côté code, une contrainte sur les noms vaut beaucoup plus qu'une contrainte de grammaire, surtout pour un petit modèle.**
   - Le masque par serveur de langage (Monitor-Guided Decoding, 2023) fait passer la compilation de CodeGen-350M de 52,4 % à 65,4 %.
     Avec ce masque, CodeGen-350M dépasse text-davinci-003 sans masque.
   - La contrainte de types en TypeScript (Mündler 2025) retire 57 % des erreurs de compilation de Gemma-2B ; la contrainte de syntaxe
     seule n'en retire que 9 %.
   - La grammaire seule (SynCode 2024) fait passer le pass@1 de CodeGen-350M de 6,8 % à 6,9 % : la syntaxe ne corrige pas le sens.

4. **Un modèle de moins de 50 M ne fait pas de la synthèse de code générale.**
   - Codex-12M, 25M et 42M font 2,0 %, 3,2 % et 5,1 % sur HumanEval (Chen 2021), après 100 milliards de jetons de Python.
   - Les usages démontrés sous 100 M sont étroits : réparation de syntaxe (BIFI, environ 10 M, 90,5 % des fichiers réparés) et
     complétion de ligne filtrée par analyse statique (JetBrains, 100 M, en production).
   - Conséquence : l'agent de code ≤ 50 M doit choisir des opérations et des noms que takalaya propose. Il n'écrit pas d'algorithmes
     libres.

5. **La recherche structurée profite surtout aux petits modèles.**
   - DraCo (flux de données) : CodeGen-350M passe de 2,81 à 13,02 % de correspondance exacte, au-dessus de StarCoder-15,5B sans
     recherche (8,71 %).
   - RepoCoder : CodeGen-350M avec recherche (43,1 %) dépasse GPT-3.5 sans recherche (40,6 %).
   - Le graphe de portée de takalaya est exactement ce type de contexte.

6. **Une trace d'exécution des tests existants donne un type observé à 59,7 % des appels non résolus du code de `poc/`** (4 744 sur
   7 951, hors fichiers de test).
   - Rappel : un appel non résolu est un appel dont l'analyseur ne connaît pas la cible, comme `liste.append`.
   - Les tests atteignent 74,5 % des fonctions (1 273 sur 1 708). La suite tourne en 30,7 s sur processeur.
   - 61,7 % des types observés sont des natifs (str, dict, list, Match, set, Pattern, bytes, Counter) : une inférence locale
     simple les trouverait sans doute aussi (non mesuré).

7. **Taille d'une base de code dans takalaya : environ 48 fois le source.**
   - 3,30 Mo de Python (`poc/`) font une base V3 de 157,7 Mo.
   - Avec 1,3 To libres, on loge au plus environ 27 Go de source, si tout le disque y passait. C'est un tiers de The Stack v1 Python
     permissif dédupliqué (80 Go).
   - « Des milliers de dépôts » (environ 1 Go de source) tiennent : environ 48 Go.

8. **Le format d'interaction actuel imite déjà sa politique presque parfaitement.** Le modèle de 33,4 M atteint 97,2 % d'exact sur
   chemin, après 165 410 trajectoires. L'ordre de grandeur des données pour apprendre une politique de requêtes est donc environ
   10⁵ trajectoires. Pour les modifications de code, il existe :
   - 100 commits utilisables dans Cortex ;
   - 56 025 commits Python dans CommitPackFT, 22 602 dans EditPackFT après filtrage ;
   - 6,19 M de commits Python bruts dans CommitPack.

---

# 2. État de l'art, point par point

Les chiffres viennent de deux recherches web faites par des sous-agents le 27 octobre 2026. Chaque chiffre a été lu sur l'article
lui-même ; les exceptions sont marquées « non vérifié ».

## 2.1 Le décodage contraint pour le code

**Ce que c'est.** À chaque jeton que le modèle écrit, un outil externe met à zéro la probabilité des jetons interdits. Exemple : après
`chemin.`, si `chemin` est un `Path`, seuls les attributs de `Path` restent possibles.

- **Monitor-Guided Decoding** (Agrawal et al. 2023, arXiv 2306.10763). Un serveur de langage (le mécanisme de l'autocomplétion d'un
  éditeur) donne les identifiants valides après `x.`. Complétion de méthodes Java au niveau du dépôt.
  - Compilation : CodeGen-350M 52,43 → 65,37 % ; SantaCoder-1.1B 59,97 → 73,03 % ; text-davinci-003 62,66 → 74,26 %.
  - Premier identifiant juste, CodeGen-350M : 76,94 → 83,80 %.
  - Correspondance au code attendu (préfixe exact) : seulement 26,86 → 28,69 %.
- **Synchromesh** (Poesia et al. 2022, arXiv 2201.11227). La contrainte porte sur la syntaxe, la portée et les types.
  - SQL (Spider), précision à l'exécution : GPT-3 13B 16 → 20 % ; Codex 56 → 61 %, puis 64 % avec le choix des exemples.
  - Requêtes valides : 43 → 72 %.
  - Coût : +8 % de temps.
  - Les auteurs écrivent que la contrainte retire les erreurs d'implémentation (colonne inexistante), pas les erreurs de conception.
- **PICARD** (Scholak et al. 2021, arXiv 2109.05093), texte vers SQL. Correspondance exacte : T5-Base 57,2 → 65,8, au-dessus de
  T5-Large sans contrainte (65,3). Requêtes inutilisables (T5-3B) : 12 → 2 %.
- **SynCode** (Ugare et al. 2024, arXiv 2403.01632), grammaire Python seule.
  - Erreurs de syntaxe de CodeGen-350M sur HumanEval : 271 → 15.
  - pass@1 : 6,8 → 6,9 %.
- **Type-constrained decoding** (Mündler et al. 2025, arXiv 2504.09246), TypeScript.
  - 94 % des erreurs de compilation sont des erreurs de type.
  - Gemma-2-2B : 103 → 44 erreurs (−57 %) ; la contrainte de syntaxe seule fait −9 %.
  - pass@1 : +3,5 % relatif en synthèse, +37 % en réparation.
  - Coût : +39 à +52 % de temps.
- **Grammar-Aligned Decoding** (Park et al. 2024, arXiv 2405.21047). Masquer jeton par jeton déforme la distribution : les sorties
  restent grammaticales, mais leurs probabilités ne sont plus celles du modèle. Leur correctif, ASAp, ramène la divergence vers 0.
- **IterGen** (Ugare et al. 2025, arXiv 2410.07295), contrainte avec retour arrière. Spider, Qwen2.5-0.5B : 27,9 % (grammaire seule)
  → 34,3 %.

**Ce que ça dit de la vision.** Le monde C est confirmé : un texte contraint aux noms visibles. Le gain relatif est le plus fort pour
les petits modèles, et le graphe de portée de takalaya (`resolve_name`, 0 désaccord sur 114 339 occurrences) fournit exactement le
masque. Ce qui le limite : il corrige les noms, pas la logique (SynCode, Synchromesh), et il déforme la distribution (GAD).

**Implication pour ≤ 50 M.** Le masque doit porter sur les préfixes de jetons, car un identifiant fait plusieurs jetons BPE ; on le
construit avec un arbre des préfixes des noms visibles. Le retour arrière d'IterGen est le pendant de « rembobiner la version ».

## 2.2 Générer un arbre de syntaxe ou générer du texte

**Ce que c'est.** Générer par arbre de syntaxe (AST), c'est émettre une suite de règles, comme « Appel → fonction arguments ». Générer
du texte, c'est émettre une suite de caractères.

- **TranX** (Yin & Neubig 2018, arXiv 1810.02720), précision exacte sur Django :
  - séquence vers séquence 45,1 % ;
  - TranX 73,7 % ;
  - CoNaLa environ 24,3 BLEU (non vérifié).
- **TreeGen** (Sun et al. 2020, arXiv 1911.09983), HearthStone : 31,8 % de programmes identiques, contre 22,7 % pour ASN (Rabinovich
  2017). Le test compte environ 66 cartes (non vérifié).
- **Structural Language Models** (Alon et al. 2020, arXiv 1910.00577), **15 M de paramètres**, complétion d'expression en Java :
  18,04 % contre 14,23 % pour un Transformer de 11,8 M. La structure apporte +3,8 points à taille égale.
- **Le texte reprend la main** avec le préentraînement : Norouzi 2021 fait 81,03 % sur Django ; BART fait 30,55 BLEU sur CoNaLa
  (Orlanski 2021).
- **GrammarCoder** (Liang et al. 2025, arXiv 2503.05507), 1,3B, mêmes données. Texte : 43,9 % HumanEval ; règles de grammaire :
  63,4 %. L'article donne deux valeurs (63,4 et 65,9).

**Ce que ça dit de la vision.** Le monde B (des opérations sur nœuds) a de bons arguments à petite taille et avec peu de données,
c'est-à-dire notre régime. Il demande en revanche une règle de rendu pour chaque type de nœud (la piste 1 de la vision). Le monde C
garde le texte et laisse l'analyseur refaire l'arbre ; il est moins coûteux à construire.

## 2.3 La génération de code augmentée par recherche

- **RepoCoder** (Zhang 2023, arXiv 2303.12570), complétion de ligne : CodeGen-350M 29,56 → 43,06 % ; GPT-3.5 sans recherche
  40,56 %.
- **CoCoMIC** (Ding 2022, arXiv 2212.10007), CodeGen-350M avec le contexte inter-fichiers trouvé par analyse statique :
  - correspondance exacte 15,97 → 21,39 ;
  - les identifiants du code attendu présents dans le contexte passent de 75 à 96 %.
- **DraCo** (Cheng 2024, arXiv 2405.19782), recherche par flux de données, CrossCodeEval Python : CodeGen-350M 2,81 → 13,02 ;
  StarCoder-15,5B sans recherche 8,71.
- **RepoFusion** (Shrivastava 2023, arXiv 2306.10998) : CodeT5-base de 220 M, 66 à 77 % de succès, au niveau de StarCoderBase-15,5B,
  qui est 70 fois plus gros.
- **CodeRAG-Bench** (Wang 2024, arXiv 2406.14497) : au niveau du dépôt, les gains sont limités par la qualité de ce qu'on retrouve.

**Ce que ça dit de la vision.** C'est le point le plus favorable : les gains les plus forts viennent de la recherche par structure
(graphe, flux de données), pas par ressemblance de texte. takalaya donne en plus le masque de 2.1.

## 2.4 Les plus petits modèles qui codent

- **Codex** (Chen 2021, arXiv 2107.03374), HumanEval pass@1 :

  | Codex | pass@1 |
  |---|---|
  | 12M | 2,00 % |
  | 25M | 3,21 % |
  | 42M | 5,06 % |
  | 85M | 8,22 % |
  | 300M | 13,17 % |
  | 679M | 16,22 % |
  | 12B | 28,81 % |

  Ils sont entraînés sur 159 Go de Python.
- **Autres points** : PolyCoder-160M 2,13 % ; CodeParrot-110M 3,80 % ; CodeT5+-220M 12,0 % ; CodeGen-350M-mono 12,8 % ;
  Qwen2.5-Coder-0.5B 28,0 %.
- **phi-1** (Gunasekar 2023, arXiv 2306.11644) : phi-1-small (350 M) fait 45 % et phi-1 (1,3B) 50,6 %, avec 7 milliards de jetons
  « qualité manuel », dont une partie synthétique. Rien de publié sous 100 M avec cette recette.
- **Tâches étroites** :
  - BIFI (Yasunaga 2021, arXiv 2106.06600) : un Transformer de 4 couches répare 90,5 % des fichiers Python qui ne s'analysent pas,
    avec l'analyseur comme juge.
  - JetBrains Full Line Completion (Semenkin 2024, arXiv 2405.08704) : 100 M, en local, suggestions filtrées par inspection
    statique (références non résolues, types, nombre d'arguments) ; le filtre ne coûte qu'1 % des suggestions utiles.
  - CanItEdit (Cassano 2023, arXiv 2312.12450), modification sur instruction : EditCoder-1.3B fait 26,67 %, après affinage sur les
    22 602 commits d'EditPackFT ; DeepSeekCoder-1.3B fait 17,90 % sans cet affinage.

**Ce que ça dit de la vision.** Elle est contredite si l'agent doit écrire des fonctions neuves non triviales. Elle tient si l'agent
compose des opérations proposées par takalaya et des noms visibles, et si la vérification (tests, compilation) juge à sa place.

## 2.5 Les corpus Python à licence permissive

- **The Stack v1** (Kocetkov 2022, arXiv 2211.15533), Python :
  - toutes licences : 737,89 Go ;
  - permissif : 190,73 Go ;
  - permissif dédupliqué : 80,38 Go (15,03 M fichiers).
- **The Stack v2** (Lozhkov 2024, arXiv 2402.19173), Python dédupliqué : 233,29 Go (56,93 M fichiers).
  - Un champ `license_type` vaut `permissive` ou `no_license` : il faut filtrer.
  - Le contenu se télécharge chez Software Heritage, et un téléchargement en masse demande un accord.
- **CodeSearchNet** (Husain 2019, arXiv 1909.09436) : 503 502 fonctions Python avec documentation, 1 156 085 au total.
- **CommitPack / CommitPackFT** (Muennighoff 2023, OctoPack, arXiv 2308.07124), licences permissives :
  - CommitPack Python : 6 189 601 commits, 234 Go ;
  - CommitPackFT Python : 56 025 exemples, 132,7 Mo, chacun avec l'ancien contenu, le nouveau et le message.
  - Les licences de CommitPackFT comprennent aussi agpl-3.0 et lgpl-2.1 : à filtrer si on veut du strictement permissif.
- **Instances d'agent** :
  - SWE-bench train : 19 000 instances, sans environnement exécutable ;
  - SWE-Gym : 2 438 instances exécutables ;
  - SWE-smith : 50 000 instances sur 128 dépôts, environ 295 Go d'environnements.

## 2.6 Les agents de code et l'exécution

- **SWE-Gym** (arXiv 2412.21139) : Qwen2.5-Coder-7B passe de 1,0 à 10,0 % sur SWE-bench Lite avec 491 trajectoires ; à 32B, 15,3 %.
  **SWE-smith** : 7B fait 15,2 % sur SWE-bench Verified. Aucune preuve trouvée d'un agent utile de ce type sous 1B.
- **LEVER** (Ni 2023, arXiv 2302.08468) : un vérificateur appris (T5-base) note les programmes d'après leur exécution, de +6,6 à
  +17,3 % ; jusqu'à +30 % pour les générateurs faibles.
- **Inférence de types** :
  - TypeT5 (Wei 2023, arXiv 2303.09564) : 81,4 % de précision, contre 54 % pour Typilus et HiTyper ;
  - TypeWriter : F1 0,64 sur les types de retour ;
  - pas de chiffre publié trouvé pour MonkeyType, qui infère les types par exécution.

**Ce que ça dit de la vision.** Elle est confirmée : l'exécution sert de juge après coup (LEVER, BIFI). Les types par trace
d'exécution (piste 3) n'ont pas de mesure publiée de référence ; notre mesure (§3.4) est donc à faire nous-mêmes.

## 2.7 Des faits au texte (data-to-text), à petite taille

- **WebNLG 2017**. Les domaines « unseen » sont absents de l'entraînement.
  - Un seq2seq entraîné de zéro (ADAPT) fait 60,6 BLEU sur les domaines vus et **10,5** sur les domaines unseen.
  - Les règles (UPF-FORGe) tiennent : 40,9 et 35,7.
- **T5 sur WebNLG** (Kale & Rastogi 2020, arXiv 2005.10433) : T5-Small (60 M) fait 52,0 BLEU au total, T5-Large (770 M) 57,1.
  L'écart est surtout sur unseen : 38,8 contre 52,8.
- **WebNLG 2020**, jugement humain de correction : les systèmes à règles égalent les meilleurs neuronaux (FORGe 93,8 contre Amazon
  93,5) ; ils perdent en fluidité (84,8 contre 90,8).
- **E2E** (Dušek 2020, arXiv 1901.07931). Taux d'erreur sémantique : gabarits (TUDA) 0,00 %, meilleur neuronal (Slug) 1,26 %.
  Sur 50 références lues, 9 ajoutent un attribut et 11 en omettent un.
- **WikiBio** (Lebret 2016). 62 % des références contiennent une information absente de l'infobox (Dhingra 2019) ; seules 32 % sont
  entièrement fidèles (Rebuffel 2022).
- **ToTTo** (Parikh 2020) : fidélité humaine de BERT-to-BERT 76,2 %, contre 93,6 % pour un humain.
- **DART** (Nan 2021) : T5-base n'est fidèle que dans 54 % des cas, contre 81 % pour les références.
- **KELM / TekGen** (Agarwal 2021, arXiv 2010.12688), tout Wikidata mis en phrases.
  - 16,09 M triplets alignés sur 7,98 M phrases, avec la même règle d'alignement que notre jeu V2.
  - T5-large ; un exemple du papier : avec seulement les dates d'une personne, le modèle écrit « was an Albanian actor ».

**Ce que ça dit de la vision.** Le levier principal est la propreté du jeu d'entraînement, plus que la taille du modèle. Notre filtre
(4,5 % des phrases gardées, 0 ajout sur 50 lues) est le bon mécanisme. Le repli au gabarit est justifié : c'est le seul système à
0 % d'erreur sémantique sur E2E.

## 2.8 Les chaînes planification → réalisation

**Ce que c'est.** On décide d'abord quels faits dire, dans quel ordre et groupés en quelles phrases (le plan) ; un réseau écrit
ensuite les phrases (la réalisation).

- **Moryossef, Goldberg & Dagan 2019** (« Step-by-step », arXiv 1904.03396). Le plan est symbolique, la réalisation neuronale. Sur
  440 triplets lus :
  - omis : 6 contre 41 pour le neuronal de bout en bout ;
  - ajoutés : 3 contre 29 ;
  - le réalisateur suit l'ordre du plan dans 100 % des phrases.
- **Castro Ferreira et al. 2019** (arXiv 1908.09022). Pipeline en cinq étapes (ordre, découpage, lexicalisation, expressions
  référentielles, réalisation) contre bout en bout :
  - BLEU 51,7 contre 31,9 ;
  - unseen : 38,6 contre **6,3**.
  - Les étapes d'ordre et de découpage apprises s'effondrent hors domaine : précision 0,10 et 0,13.
- **Puduppully & Lapata 2021** (macro-plan, arXiv 2102.02723) : précision des relations écrites 97,6 %, et 81,3 % sans le plan.
- **PlanGen** (Su 2021, arXiv 2108.13740), 140 M. Avec le plan exact : BLEU 54,4 ; avec le plan prédit : 49,1. La qualité du plan
  pèse plus que celle du réalisateur.
- **AggGen** (Xu 2021, arXiv 2106.05580). Taux d'erreur sémantique sur E2E : 2,70 % ; 7,65 % sans ordre, 10,11 % sans agrégation
  (le regroupement de plusieurs faits dans une phrase).

**Ce que ça dit de la vision.** La piste 5 est confirmée : sélection, plan, agrégation, pronoms, réalisation, relecture. C'est
l'architecture la plus fidèle mesurée, et la seule qui tienne hors domaine. Un plan appris par type d'article doit avoir un repli
pour un type nouveau (l'ordre de consensus, ou le gabarit).

## 2.9 Les articles et l'ordre des faits

- **Barzilay & Lee 2004** (modèles de contenu par HMM), ordre des phrases mesuré par le tau de Kendall : finance 0,98 ; séismes
  0,81 ; accidents 0,44.
- **Sauper & Barzilay 2009** : gabarits de sections par catégorie (acteurs, maladies) ; ROUGE-1 0,41 contre 0,39 sans gabarit. Sur
  15 articles mis sur Wikipédia, aucun n'a été supprimé.
- **Liu 2018** (WikiSum, arXiv 1801.10198) : introductions écrites depuis les sources, ROUGE-L 38,8. Gros modèles.
- **Aucune mesure publiée trouvée de la régularité de l'ordre des faits dans les biographies Wikipédia.** Notre mesure (§3.2) comble
  ce manque : 0,824 dans l'introduction, du niveau des domaines réguliers de Barzilay & Lee.

## 2.10 La fidélité et l'invention

- **Mesures** : la vérification par inférence textuelle (Dušek & Kasner 2020, arXiv 2011.10819) fait F1 0,903 sur E2E et 0,784 sur
  WebNLG.
- **Controlled hallucinations** (Filippova 2020, arXiv 2010.05873). Chaque exemple d'entraînement porte un jeton qui dit son niveau
  de bruit ; à la génération, on demande « propre ».
  - BiLSTM minuscule (état caché de 128).
  - Fidélité humaine sur WikiBio : 51 → 76 %, couverture inchangée.
  - Ne garder que les 20 % d'exemples les plus propres : fidèle, mais peu informatif.
- **Rebuffel 2022** (arXiv 2102.02810) : 76,6 % de fidélité, et 86,1 % pour la base filtrée, qui écrit des phrases plus courtes.

**Implication.** Le jeton de bruit est la manière connue d'utiliser les 95 % de phrases que notre filtre rejette sans apprendre à
inventer. Il marche à quelques millions de paramètres.

## 2.11 TinyStories et BabyLM : la taille minimale pour un anglais fluide

- **TinyStories** (Eldan & Li 2023, arXiv 2305.07759), vocabulaire d'environ 1 500 mots de base, notes de GPT-4 sur 10 :
  - largeur 64 sur 12 couches : grammaire 6,19, cohérence 4,75 ;
  - largeur 256 sur 8 couches (moins de 10 M) : 7,72 et 8,02 ;
  - largeur 768 sur 8 couches : 8,62 et 9,34 ;
  - une seule couche : la cohérence plafonne à 7,47 ;
  - GPT-2 small (125 M), entraîné sur tout le web : 5,40 et 4,32.
- **BabyLM 2023** : avec 10 M de mots, le gagnant fait 0,80 sur BLiMP, un test de jugements grammaticaux ; Llama-2-70B fait 0,84.

**Implication.** La grammaire s'obtient sous 10 M de paramètres quand le vocabulaire est fermé. Notre cas encyclopédique a un
vocabulaire ouvert, mais les noms et les valeurs sont recopiés depuis les faits, ce qui le referme en partie. La profondeur (8 couches
ou plus) tient la cohérence entre phrases. Aucune mesure n'a été trouvée pour un domaine encyclopédique à cette taille.

## 2.12 La coréférence et les expressions référentielles

**Ce que c'est.** La coréférence consiste à savoir que « he » et « Alan Shepard » désignent la même personne. Le score est le F1
CoNLL-2012 sur OntoNotes.

| Modèle | F1 | Paramètres |
|---|---|---|
| F-coref (Otmazgin 2022, arXiv 2209.04280), distillé | 78,5 | 91 M |
| Maverick base (Martinelli 2024, arXiv 2407.21489) | 81,4 | 223 M |
| LingMess | 81,4 | 590 M |
| Maverick large | 83,6 | 504 M |

F-coref traite 2 800 documents en 25 s sur V100. Aucun modèle de moins de 50 M avec un score publié n'a été trouvé ; le F1 du modèle
expérimental de spaCy n'est pas publié.

**L'autre sens, choisir le mot qui désigne** (expressions référentielles) : NeuralREG (Castro Ferreira 2018) choisit l'expression
exacte dans 74 % des cas, contre 53 % pour « toujours le nom ». Hors domaine, il tombe à **0,07** contre 0,50.

**Implication.** Côté écriture, une règle suffit et ne s'effondre pas : le nom complet à la première phrase, puis le pronom accordé
au sexe Wikidata. Côté relecture d'un paragraphe, un F-coref (91 M) est hors du budget du modèle unique, mais la relecture est à part,
comme le lecteur V2.

---

# 3. Nos mesures (lecture seule)

## 3.1 Le jeu V2 : faits par paragraphe et par phrase (`poc/data/jeux/wikidata-aligne/`, train entier : 512 parts)

**Ce que contient le jeu.** Un paragraphe y est listé dès qu'il porte au moins un fait Wikidata aligné : 9 355 906 paragraphes,
27,2 M faits. Un fait est « gardé » quand le filtre anti-bruit du jeu V2 l'accepte : 18,0 M sur 27,2 M.

Nombre de faits gardés par paragraphe :

| faits gardés | 0 | 1 | 2 | 3 | 4 | 5+ |
|---|---|---|---|---|---|---|
| tous les paragraphes listés | 1 867 584 (20,0 %) | 3 209 512 (34,3 %) | 1 562 269 (16,7 %) | 1 103 809 (11,8 %) | 747 890 (8,0 %) | 864 842 (9,2 %) |
| biographies (3 968 752 paragraphes) | 474 752 | 1 422 330 | 676 731 | 561 403 | 435 467 | 398 069 |

- **Paragraphes avec au moins 2 faits gardés : 4 278 810**, dont 2 071 670 de biographies ; avec au moins 3 : 2 716 541. Ce sont les
  paires « faits → paragraphe » brutes.
- **Mais les phrases sans fait sont nombreuses.** Dans les paragraphes qui ont au moins un fait gardé, seules 47,5 % des phrases en
  portent un (8 975 984 sur 18 908 730). Les paragraphes dont toutes les phrases portent au moins un fait sont 2 820 808, dont
  2 325 049 d'une seule phrase : il en reste **495 759 de 2 phrases ou plus**. Une phrase qui porte un fait n'est pas pour autant
  entièrement couverte.
- **Avec le filtre strict de l'interface générative** (la phrase ne dit rien d'autre que ses faits, `poc/data/jeux/interface/
  train.jsonl.gz`, 535 379 phrases) :
  - 517 483 paragraphes ont au moins une phrase gardée ; 507 443 n'en ont qu'une ;
  - paragraphes entièrement gardés : 129 035 d'une phrase, **5 308 de 2 phrases, 27 de 3**.
- **L'agrégation est la règle.** Une phrase qui porte des faits gardés en porte 1 dans 55,6 % des cas, 2 dans 22,1 %, 3 dans 12,3 %,
  4 ou plus dans 10,0 %.
- **La mention du sujet**, pour les expressions référentielles :
  - sur les 16,4 M faits gardés de sujet, le sujet est écrit par son nom dans 77,2 % des phrases et par un pronom dans 22,8 % ;
  - dans les 527 600 phrases de l'interface : nom 76,7 %, nom court 7,9 %, « he » 7,4 %, « it » 6,4 %, « she » 1,5 %.
- **La part des paragraphes de prose qui ont un fait.** Mesure sur les articles des parts 0 et 256, relus dans le corpus avec la même
  découpe que l'aligneur :
  - biographies : 9 561 paragraphes sur 33 057 (28,9 %) ; introduction alignée dans 3 769 sur 3 863 (97,6 %) ;
  - autres articles : 14 402 sur 90 026 (16,0 %) ; introduction alignée dans 94,0 %.

Scripts : `mesure_paragraphes.py` (sortie `mesure_paragraphes.512.json`), `paragraphes_fideles.py`, `paragraphes_totaux2.py`.

## 3.2 L'ordre des relations dans les biographies (1 671 591 biographies du train, faits gardés)

**La méthode.** Pour chaque biographie, chaque relation est placée à sa première mention dans l'article (position en caractères). Le
« cœur » est formé des 12 relations les plus fréquentes : date of birth, occupation, country of citizenship, date of death, place of
birth, educated at, sport, member of sports team, position played, position held, employer, place of death.

Séquences complètes les plus fréquentes (toutes relations confondues) :
1. date of birth > country of citizenship > occupation (64 129) ;
2. date of birth > date of death > country of citizenship > occupation (40 233) ;
3. date of birth > occupation (38 528) ;
4. date of birth > date of death > occupation (33 481) ;
5. occupation (33 292) ;
6. country of citizenship > occupation (31 178) ;
7. date of birth > date of death (24 093) ;
8. date of birth (16 510) ;
9. date of birth > country of citizenship > occupation > participant in (16 335) ;
10. country of citizenship (14 132).

Paires (sur les biographies qui ont les deux relations) :

| a, b | biographies | a avant b | même phrase |
|---|---|---|---|
| date of birth, date of death | 571 514 | 99,0 % | 97,1 % |
| date of birth, place of birth | 443 333 | 97,0 % | 30,5 % |
| date of birth, educated at | 310 315 | 99,6 % | 2,5 % |
| country of citizenship, occupation | 838 393 | 84,2 % | 85,6 % |
| date of death, place of death | 89 410 | 95,9 % | 9,9 % |
| educated at, occupation | 272 784 | 5,2 % | 2,1 % |
| educated at, place of birth | 155 624 | 6,9 % | 15,2 % |
| educated at, employer | 71 429 | 50,7 % | 19,5 % |
| member of sports team, sport | 86 494 | 43,6 % | 23,0 % |

- **L'ordre de consensus**, calculé par la règle de Copeland (chaque relation compte les relations qu'elle précède le plus souvent) :
  date of birth, date of death, country of citizenship, occupation, position played, position held, place of birth, sport, member of
  sports team, educated at, employer, place of death.
- **L'accord avec ce consensus**, sur les 1 257 731 biographies qui ont au moins 3 relations du cœur :
  - tau moyen 0,824 ; un ordre mélangé au hasard donne 0,001 ;
  - 64,6 % ont l'ordre exact du consensus ;
  - 84,7 % ont un tau ≥ 0,6.
- **Entre phrases seulement** (dans une même phrase, l'ordre relève de la syntaxe) :
  - 88,2 % des 4 752 254 paires de relations dans deux phrases différentes suivent le consensus ;
  - hors du paragraphe 0, **63,6 %** des 552 464 paires, quand le hasard donne 50 % ;
  - sur les 349 405 biographies qui ont au moins 3 phrases porteuses : tau 0,66, ordre exact 52,1 %.
- **Où tombe la première mention.** Dans le paragraphe 0 : date of birth 97,7 %, occupation 95,8 %, date of death 96,1 %, country
  of citizenship 88,6 %. Seulement 31,5 % pour place of birth, 12,2 % pour educated at, 13,7 % pour place of death.

**Ce que ça dit.** Un plan par type est apprenable, ou même écrivable en donnée, pour l'introduction : environ 3 phrases, presque
toujours dans le même ordre. Le corps de l'article n'est pas planifiable à partir des faits Wikidata : ces faits n'y sont presque pas
(28,9 % des paragraphes), et quand ils y sont, leur ordre est proche du hasard. Réserve : « country of citizenship » est souvent aligné
sur un gentilé (« American »), et les faits sont ceux du filtre du jeu V2.

Scripts : `ordre_bios.py`, `ordre_bios_inter.py` ; sorties `ordre_bios.json`, `ordre_bios_inter.json`, `sequences_bios.512.jsonl.gz`.

## 3.3 Le code : ce qui existe, ce qu'il faudrait, où le trouver

- **Ce qui existe** :
  - `poc/data/code_python/` (254 Mo) : les opérations de l'analyseur pour 180 fichiers de `poc/` (862 521 opérations, 339 650 nœuds)
    et `test_takalaya.py` ; la base V3 `v3/cortex-poc.rkyv` (157,7 Mo) ; 300 questions ; deux démonstrations de modification ;
  - `poc/data/jeux/code/modifications_git.jsonl` (5,3 Mo) : 100 commits de Cortex qui modifient une fonction, avec 606 fonctions
    modifiées, 993 ajoutées et 6 supprimées ; 84 de ces commits ont des tests (428 fonctions de test).
  - Les dépôts comptent 217 commits (Cortex) et 108 (takalaya).
- **Combien il en faudrait.** Pour un modèle de 33 M entraîné de zéro, le seul point mesuré chez nous est le modèle d'interaction :
  165 410 trajectoires lui suffisent pour imiter sa politique à 97,2 %. Les points publiés :
  - EditCoder-1.3B, préentraîné, gagne +8,8 points sur CanItEdit avec 22 602 commits ;
  - SWE-Gym fait passer un 7B de 1 à 10 % avec 491 trajectoires.

  Estimation : **10⁴ à 10⁵ modifications** dont le résultat est vérifiable (tests ou compilation). 100 commits locaux ne suffisent
  pas. Les modifications synthétiques générées dans takalaya sont illimitées : renommages (500 sur 500 justes, §10.5), changements de
  littéral, ajout d'un paramètre. Les commits réels d'EditPackFT (22 602) et de CommitPackFT Python (56 025) servent au test et au
  réalisme. CommitPack Python (6,19 M commits, 234 Go) sert si on filtre les commits qui ne touchent qu'une fonction.
- **Où trouver du Python permissif** : The Stack v1 permissif dédupliqué (80,4 Go), The Stack v2 filtré sur `license_type =
  permissive`, CodeSearchNet (1,16 M fonctions), CommitPackFT (§2.5).
- **Disque** : `/` fait 1,8 To, avec 411 Go utilisés et **1,3 To libres (25 %)**. Avec le rapport de 48 entre base et source, 10 Go de
  source donnent environ 480 Go de base.

## 3.4 Les appels non résolus et la trace d'exécution des tests

**La méthode.** `poc/` a été copié sans `data/` dans ce dossier. La suite pytest y a tourné sur processeur (433 réussis, 1 échec,
`test_voisinage.py::test_le_sexe_par_le_voisinage`, 7 sautés, 30,7 s). Un greffon note par `sys.monitoring` (PEP 669) chaque site
d'appel exécuté, sa position en octets et le type du receveur, ainsi que chaque fonction entrée.

L'appariement avec les nœuds `appel` de l'analyseur se fait à l'étendue exacte (octets de début et de fin). Il porte sur les 176
fichiers inchangés depuis l'analyse : 4 fichiers modifiés après coup sont exclus (`analyseur.py`, `interaction_mesurer.py`,
`interaction_trajectoires.py`, `requetes.py`).

| | code (hors tests) | fichiers de test |
|---|---|---|
| fonctions atteintes | 1 273 / 1 708 (74,5 %) | 536 / 536 |
| sites d'appel exécutés | 12 201 / 20 291 (60,1 %) | 4 396 / 4 429 |
| appels non résolus | 7 951 (dont 7 780 « attribut d'une valeur inconnue ») | 1 342 |
| … exécutés, donc typés par la trace | **4 744 (59,7 %)** | 1 332 (99,3 %) |

- Par raison, en code : attribut d'une valeur inconnue 4 606 sur 7 780 ; attribut d'instance 89 sur 91 ; paramètre 27 sur 44 ;
  variable 20 sur 34.
- **Les types observés.** Sur les 5 770 sites des 60 types les plus fréquents :
  - natifs : str 1 200, dict 1 033, list 723, Match 229, set 169, Pattern 127, bytes 50, Counter 31 ; en tout **61,7 %** ;
  - la classe `Takalaya` du module Rust : 754 ;
  - les classes du projet : `Graphe` 66, `Index` 62, `RepondeurCompose` 62…
- **Limites.** Un site ne garde que le premier type vu (le site est désactivé après) : le polymorphisme n'est pas mesuré. Les
  sous-processus lancés par les tests ne sont pas tracés. Un type observé vaut pour le test qui l'a produit, pas comme garantie
  statique.

Outils : `outils/traceur_appels.py` (le greffon), `outils/apparier_trace.py` ; sorties `trace_appels.json`, `trace_appariee.json`,
`pytest_trace.log`.

---

# 4. Les objections les plus fortes, et ce qui les mesurerait

1. **Les données de paragraphes fidèles n'existent pas.**
   - Le fait : 5 335 paragraphes de plusieurs phrases passent le filtre strict ; 71 % des paragraphes de biographie n'ont aucun fait
     Wikidata.
   - Le risque : ce que le corps d'un article dit (une carrière, un événement) n'est pas dans les faits, donc un paragraphe généré
     sera une liste de faits mise en phrases.
   - La mesure : relire 1 000 paragraphes du corps de biographies avec le lecteur V2 (100 relations, et pas seulement Wikidata).
     Compter la part des phrases dont chaque mot porteur vient d'un fait lu par takalaya. Si cette part reste sous 20 %, le
     paragraphe « complet » est hors d'atteinte par la seule voie des faits.

2. **Un modèle de moins de 50 M n'écrit pas de logique de code.**
   - Le fait : Codex-42M fait 5 % sur HumanEval ; la contrainte de grammaire n'ajoute rien au pass@1 (SynCode).
   - La mesure : les 606 fonctions modifiées de `modifications_git.jsonl`. On donne au modèle le message du commit et l'ancienne
     fonction ; on compte la part dont les tests du commit passent après la modification. Seuil à fixer avec l'utilisateur, par
     exemple 30 % sur les modifications d'une seule fonction.

3. **Le masque aux noms visibles ne couvre pas les attributs.**
   - Le fait : 37,8 % des appels sont non résolus, surtout `valeur.méthode`. La trace en type 59,7 % ; il reste 40 % des appels non
     résolus du code sans type, donc sans masque.
   - La mesure : sur 500 lignes tirées du code, la part des jetons d'identifiant que le masque C contraint (nom visible ou attribut
     d'un type connu), et la taille moyenne de l'ensemble permis.

4. **Le masque déforme le modèle** (GAD 2024) **et un identifiant fait plusieurs jetons BPE.**
   - La mesure : comparer, sur 1 000 complétions de ligne, le décodage masqué glouton et le décodage masqué avec retour arrière
     (version jetée puis réessai). Critères : compilation, et identité avec le code attendu.

5. **La règle de rendu par type ne reproduit pas la mise en forme.** Le code neuf n'a pas d'étendue : son rendu vient des règles
   (`{nom}: {annotation} = {défaut}`), alors que le texte existant garde ses espaces, ses commentaires et ses coupures de ligne.
   - La mesure : sur les 181 fichiers, rendre chaque fonction par les seules règles, sans étendue. Compter (a) les rendus
     identiques à `ast.unparse` (le sens), (b) les lignes de différence avec le texte d'origine (le bruit de mise en forme qu'un
     commit contiendrait).

6. **La vérification de la prose est faible au niveau du paragraphe.**
   - Le fait : les 18 règles et le lecteur V2 relisent une phrase. Aucune règle ne vérifie l'ordre, la cohérence, ni à qui renvoie
     un pronom ; les fausses alertes de la relecture sur les gabarits sont déjà de 4,2 % (règles) et 10,8 % (fait relu).
   - La mesure : 100 paragraphes générés, lus à la main, en comptant les inventions, les omissions, les pronoms ambigus et l'ordre
     fautif. On les compare aux mêmes faits rendus phrase par phrase au gabarit.

7. **Un seul modèle de 50 M pour les requêtes, la prose et le code partage sa capacité.**
   - Le fait : le modèle d'interaction v2 (v1 continué sur un mélange) a perdu 1,2 point sur les questions à un tour.
   - La mesure : la même recette sur le mélange requêtes + paragraphes + code, comparée à trois modèles séparés de même taille, tâche
     par tâche.

8. **L'échelle de takalaya pour l'analogie sur des milliers de dépôts.**
   - Le fait : la base fait 48 fois le source. 1 Go de Python donne environ 48 Go de base, et environ 130 M d'ids (432 197 ids pour
     3,3 Mo).
   - La mesure : analyser 100 dépôts de CommitPackFT, puis mesurer la taille de la base, le temps d'ouverture par `Archive`, et le
     temps d'une requête `matching` de forme sur le tout.

9. **Les types par trace sont observés, pas prouvés, et deviennent faux après une modification.**
   - La mesure : relancer la trace après chacune des 100 modifications du jeu git, et compter les sites dont le type observé change.

---

# 5. Les questions à trancher avec l'utilisateur

Chaque option est décrite par ce qu'on aurait concrètement. L'exemple est le même pour toutes : la ligne `return 1000 <= n <= 2100`
d'`est_annee` (`poc/ingestion/dates.py`, ligne 52), où l'on veut remplacer `n` par `nombre`.

**Q1. Comment l'agent écrit-il du code ?**
- **Monde A, texte libre réanalysé.** Le modèle écrit `return 1000 <= nombre <= 2100` en jetons libres. L'analyseur relit le
  fichier dans une version. Si `nombre` n'existe pas dans `est_annee`, seule la compilation ou un test l'apprend, après coup.
- **Monde B, opérations sur nœuds.** Le modèle écrit `version_replace(#occurrence_4180, nom{nom: nombre})` ; takalaya rend le texte
  par la règle de rendu du type `nom`. Il faut une règle de rendu par type (73 types), et le modèle ne voit jamais le texte qu'il
  produit.
- **Monde C, texte contraint.** Le modèle écrit du texte. À chaque identifiant, takalaya (`resolve_name` depuis le calque
  d'`est_annee`) donne les noms visibles (`n`, `base`, `est_date`, `FORME_DATE`, `re`, les natifs…) et les autres jetons sont
  masqués. La réanalyse fait ensuite la version.
- **Ce que dit la littérature** : C est le mieux mesuré pour les petits modèles (MGD, PICARD). B gagne à petite taille sans
  préentraînement. A est le plus faible. Un hybride C, puis réanalyse dans une version, puis tests, puis rembobinage au besoin,
  correspond à IterGen.

**Q2. D'où viennent les types des valeurs, qui permettent de résoudre `liste.append` et de masquer après le point ?**
- **Trace d'exécution.** Un calque « exécution » porte pour chaque site un fait « receveur observé = builtins.list », avec pour
  provenance le test qui l'a produit. Il couvre 59,7 % des appels non résolus du code de `poc/`, coûte 31 s par passage et devient
  faux après une modification (objection 9).
- **Inférence statique locale.** Des règles du schéma, par exemple « un littéral `[]` est une list » ou « `re.compile` rend un
  Pattern ». Elle couvrirait sans doute une bonne part des 61,7 % de natifs (non mesuré), sans exécuter.
- **Les deux**, la trace servant à mesurer l'inférence.

**Q3. Sur quoi s'entraîne le modèle qui écrit des paragraphes ?**
- **Paragraphes entiers fidèles** : 5 335 paires. C'est trop peu.
- **Paragraphes composés** : le plan (l'ordre de consensus par type, appris sur 1,67 M de biographies), puis une phrase par groupe de
  faits (535 379 paires fidèles), puis les pronoms par règle. Le modèle ne voit jamais un paragraphe entier à l'entraînement ; la
  cohérence entre phrases vient du plan et des règles.
- **Paragraphes bruités avec un jeton de bruit** (Filippova) : les 495 759 paragraphes multi-phrases dont chaque phrase porte un
  fait, chacun marqué de sa part de contenu non couvert. À la génération, on demande « propre ». Le modèle voit des paragraphes
  réels, mais il a vu des ajouts.

**Q4. Où vit le plan par type ?**
- **En donnée dans le calque du type** (« biographie : date of birth > date of death > country of citizenship > occupation > place
  of birth… », avec le regroupement dans la même phrase). Il est éditable à la main, comme les règles de Python, et il est vrai dans
  64,6 % des biographies.
- **Appris par le modèle.** Plus souple, mais les étapes d'ordre apprises s'effondrent hors domaine (précision 0,10, Castro Ferreira
  2019).

**Q5. Un modèle ou plusieurs ?** Un seul modèle de 50 M pour les requêtes, la prose et le code, ou un modèle par sorte de texte qui
partage la convention `<q>` / `<r>`. Le coût de l'un unique est à mesurer (objection 7).

**Q6. La coréférence en relecture.** F-coref (91 M, F1 78,5) en dehors du budget de 50 M, à côté du lecteur V2, ou des règles
(pronom accordé au sexe Wikidata, nom au premier emploi), qui ne relisent que ce qu'on a écrit soi-même.

**Q7. Les résultats des calculs externes** (piste 6 ; `compare` et `duration` existent déjà dans `requetes.py`) :
- comme texte `<r>` éphémère, comme aujourd'hui ;
- ou comme faits écrits dans la version de la conversation, avec pour provenance l'exécuteur. Dans ce cas, ils sont relisibles au
  tour suivant et rembobinés avec elle.
