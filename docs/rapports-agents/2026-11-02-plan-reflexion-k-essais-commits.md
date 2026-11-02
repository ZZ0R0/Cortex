# PLAN-REFLEXION §26 : le réessai filtré par les tests sur les vrais commits (2 novembre 2026) — rapport de l'agent, tenu au fil du travail

Agent : Opus, repris le 2 novembre à 18 h après un premier agent arrêté par une limite d'usage (son module non commité,
`poc/pilote/code_kessais.py`, est repris presque tel quel : la borne, les K essais, le filtre, le juge ; corrigé : un argument `tmp=` que
`code_commits.pytest_du_commit` n'a pas). Périmètre : `poc/pilote/code_kessais.py`, `poc/pilote/code_critique.py` (neufs),
`poc/tests/test_pilote_kessais.py`, ce rapport, `docs/PLAN-REFLEXION.md` §26, `docs/PLAN-INTELLIGENCE.md` §6. Ressources : 6 ouvriers,
`poc/lancer.sh` ; machine partagée (charge 8 à 11 au départ, une chaîne P5 tourne dans le dépôt principal).

**De quoi on parle.** Le pilote à graphe corrigé (`pilote-commits-graphe-c3-g2m.pt`, 2,30 M paramètres ; `-c3-g04m.pt`, 0,50 M ; rapport
`2026-11-02-plan-fusion-f2-corrections.md`) joue un commit réel fichier par fichier : il lit le message (« Change version number to '1.0.3' »),
ouvre le fichier d'avant dans takalaya et écrit des opérations (`lire`, `copier`, `remplacer`…) dans une version. Il va au bon endroit 80 à 90
fois sur 100 mais écrit une valeur fausse : sur les 100 commits de Cortex, 0 pytest vert sur 84 et 0 arbre identique sur 100. L'idée de
l'utilisateur : le dépôt a un **filtre exact**, ses tests ; takalaya sait ouvrir **K versions** (une version = une pile d'opérations posée sur
le fichier d'avant, ouverte en 0,1 ms et jetée en 0,01 ms, P4 §5). Donc : tirer K trajectoires différentes du pilote (au lieu de toujours
prendre son choix le plus probable), chacune dans sa version, passer chaque fichier rendu au filtre, garder la première qui passe.

Les mots employés plus bas :
- une **trajectoire tirée à température T** : à chaque décision, le pilote donne un score à chaque candidat ; au lieu de prendre le meilleur,
  on tire un candidat avec la probabilité softmax(score / T). T = 0,5 tire presque toujours le meilleur ; T = 1,0 suit la probabilité du réseau.
  Chaque essai i a sa graine (id du fichier, « tirage », i) : rejouable.
- une **valeur neuve** : un texte qu'un commit écrit dans un nœud qu'il crée — le `nom` d'une variable, le `texte` d'un littéral, le `module`
  d'un import (`code_texte.valeurs_neuves`). Exemple : « Change version number to '1.0.3' » crée le littéral `'1.0.3'`.
- le **filtre** : pour un fichier de Cortex, pytest du commit avec ce fichier rendu et les AUTRES fichiers modifiés du commit à leur texte
  d'après (sans cela, 78 des 84 commits à tests ayant plusieurs fichiers, le filtre d'un fichier seul serait rouge par construction) ; pour
  CommitPackFT, **il n'y a pas de tests** : le filtre est « le fichier compile et diffère du fichier d'avant », bien plus faible.
- le **juge** (jamais vu par le filtre) : l'arbre `ast` du fichier gardé est celui du vrai fichier d'après (« arbre identique ») ; pour un
  commit de Cortex, pytest avec TOUS ses fichiers gardés posés ensemble ET tous les arbres identiques.
- une **coïncidence** : filtre vert, arbre faux (les tests passent mais le fichier n'est pas celui du commit).
- le **filtre aveugle** d'un fichier : pytest est déjà vert avec le fichier d'avant inchangé (les tests du commit ne regardent pas ce fichier) :
  là le filtre ne sépare rien.

## 0. Chiffres bruts

(rempli au fil des pas)

## 1. Pas 1 — la borne

### 1.1 — Ce qu'on compte, sur un cas

Le réessai ne peut que CHOISIR entre des valeurs que le pilote sait pointer ; une valeur que le pilote devrait écrire lettre à lettre (une
chaîne neuve, un nom neuf) ne sortira pas d'un tirage. Le pilote typé (`code_typee.ConstructeurTypee`) pointe une valeur parmi ces origines :
les mots du message, les identifiants et les littéraux du fichier d'avant (sa portée et ses valeurs), les noms natifs (`len`, `None`), un
attribut d'un module de la bibliothèque standard que le fichier importe (`dir(logging)` → `getLogger`), un module connu cité dans le message.
Un fichier est **couvert** quand TOUTES ses valeurs neuves viennent de ces origines : c'est le plafond du réessai.

Cas couvert : `commit:fb7d096:poc/jeux/generer.py`, message « Lecteurs : le rôle « temps » devient « moment » (compose, editabilite, … » —
3 valeurs neuves, toutes le mot `moment` du message. Cas non couvert, à une seule valeur près : `commit:634575c:poc/tests/test_dates.py`
(« Extracteur, troisième campagne : couverture stricte 66,5 → 7… ») — la valeur neuve `"moment"` est une chaîne que ni le message ni le
fichier d'avant ne portent. Sur CommitPackFT : `commit:78497a5:setup.py` (« Add fuel-download to installed scripts ») — la valeur
`'bin/fuel-download'` n'est pas un mot du message (le mot est `fuel-download`, sans `bin/` ni guillemets) : non couvert.

La borne compte toute valeur présente dans le fichier d'avant comme pointable ; le pilote, lui, ne propose à une clé que les valeurs des nœuds
du même type (`origine:fichier`) et les symboles visibles depuis le calque (`origine:portée`) : la borne est donc un majorant.

### 1.2 — Les chiffres (`poc/data/mesures/pilote.kessais-borne.json`, 22 s)

- **Cortex, 331 fichiers modifiés de 100 commits : 7 fichiers couverts (dev 5 / 172, test 2 / 159), dont 1 sans valeur neuve ; 0 commit
  dont tous les fichiers sont couverts.** Les commits de Cortex sont gros : 62 290 valeurs neuves, 188 par fichier ; 37 288 viennent du fichier
  d'avant, 3 100 du message, 311 des natifs, 153 de la bibliothèque, **21 438 d'aucune origine (34 %)**. Les valeurs manquantes (les 12
  premières de chaque fichier, 3 248 lues) : noms de variables neufs 1 054, littéraux (chaînes, docstrings) 1 037, noms de fonctions neuves
  492, attributs 221, commentaires 275. 16 fichiers n'ont qu'une valeur manquante (une docstring ou un commentaire neuf dans 13 cas).
  **Conséquence : sur Cortex, le réessai ne peut rendre « arbre identique » qu'au plus 7 fichiers et aucun commit entier ; un pytest vert ne
  peut venir que d'une coïncidence (tests qui ne regardent pas la valeur) ; et pytest n'est vert avec les VRAIS textes d'après que pour
  54 commits sur 84 (le plafond du protocole, `pilote.commits-cortex.plafond.dev-test.json`).**
- **CommitPackFT, fichiers simples (toutes les valeurs neuves sont un mot du message ou un identifiant / littéral du fichier d'avant, et
  l'arbre change ; critère du témoin `temoin.mesurer_taches.classer_fichier`) : dev 102, test 318 — couverts par construction (420 / 420),
  dont 174 sans valeur neuve (des lignes retirées ou déplacées).** Le rapport du témoin en comptait 310 au test : 318 ici parce que le
  sous-ensemble est recalculé sur les fichiers que le pilote sait rejouer (le témoin gardait ceux que tous ses systèmes avaient mesurés).
- **CommitPackFT ≤ 40 opérations (le jeu des boucles c3 : dev 544, test 1 384) : 561 / 1 928 couverts (29,1 % ; dev 153, test 408), dont
  208 sans valeur neuve ; 534 fichiers à une seule valeur manquante.** 8 493 valeurs neuves : fichier 2 568, message 1 123, natif 206,
  bibliothèque 78, aucune 4 518 (53 %). Les manquantes : littéraux 1 736 (`'bin/fuel-download'`, `1168706`, `'templates/*.html'`), noms
  914, attributs 499, commentaires 267, modules importés 160 + 207.

## 2. Pas 2 — K essais filtrés

(en cours : chaîne lancée à 18 h 07, une mesure à la fois, 6 ouvriers ; journal
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/kessais/journaux/chaine.journal`)

## 5. Le journal du travail

- 18 h 00 : reprise ; module du premier agent copié ; `tmp=` retiré (l'argument n'existe pas dans `pytest_du_commit`) ; lien `.venv` dans le
  worktree (le juge lance `<dépôt>/.venv/bin/python`).
- 18 h 03 : la borne (§1), 22 s.
- 18 h 05 : essais à blanc (CommitPackFT 12 fichiers K = 2 : 0,7 s par fichier ; Cortex 8 fichiers K = 2 : 1,9 s par fichier, pytest du filtre
  0,4 s — ces commits sont rouges même avec les vrais textes). Ajouts : un cache disque des verdicts pytest partagé entre les mesures
  (`CORTEX_KESSAIS_CACHE`, une clé = commit + textes posés), la log-probabilité de chaque décision tirée (trait du critique, pas 3).
- 18 h 07 : chaîne des mesures lancée (g2m T = 0,7 d'abord ; puis T = 0 K = 1, T = 0,5, T = 1,0 ; puis g04m).
