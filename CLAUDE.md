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

**L'utilisateur code takalaya lui-même.** L'assistant ne livre pas l'implémentation de
`takalaya/code/src` : il transforme le concept en **marche à suivre** (signature,
algorithme en prose, idiome Rust pour le piège prévisible), il écrit les **tests** qui
définissent le contrat, et il **corrige le code de l'utilisateur à sa demande** (« corrige
mon pas 4 »), en expliquant chaque correction. Un pas est fini quand ses tests sont verts.
La marche à suivre courante : `takalaya/roadmap/04-portee-traces.md` ; le contrat :
`takalaya/code/tests/scope.rs`.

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

## Reprise — état au 24 octobre 2026

**takalaya.** Les étapes 1, 2 et 3 sont codées et vertes : `cargo test --lib` 18,
`--test takalaya` 20, `--test roles` 10, `--test compounds` 12, `--test reification` 7,
`cargo clippy` 0. `cargo test` sans argument ne compile pas, et c'est normal : les fichiers
de `code/tests/` des étapes 4 à 10 appellent des fonctions qui n'existent pas encore. On
lance les tests fichier par fichier. Décisions D1 à D59 dans `takalaya/SPECS-A-CADRER.md`.
**Prochain pas de l'utilisateur : l'étape 4** (`roadmap/04-portee-traces.md`), puis la 5,
puis le pont Python (D59 : avant les étapes 7, 8 et 9).

**Cortex.** Le plan validé est `docs/PLAN-INTELLECT.md` §7. **Prochain pas de
l'assistant : la phase 0** (vérifier les licences, écrire `poc/jeux/telecharger.py` et
`verifier.py`, monter l'environnement). Les entraînements se font sur le serveur
(ML350, RTX 5070 Ti), pas sur le portable. Le POC existant (`poc/`, spaCy
`en_core_web_lg`, parts reprises) est le point de départ de l'ingestion.

**Les machines.** Le portable n'a pas de carte NVIDIA. L'accès SSH au serveur est à
confirmer au début de la phase 0.
