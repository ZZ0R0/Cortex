# Chantier du code, monde B — le rendu et la vitesse (28 octobre 2026)

Agent : sous-agent de l'assistant (Opus), processeur seulement. Suite de `2026-10-28-chantier-code-monde-b-suite.md` (« Ce qui reste »).
Rapport tenu au fil du travail. takalaya : branche `rendu` (arbre `/home/zyx/Documents/takalaya-rendu`), décisions **D116 à D119** dans
`takalaya/SPECS-A-CADRER.md` partie 17 (D109 à D115 ont été pris pendant ce travail par l'agent des APIs de la réflexion).

**De quoi on parle.** En monde B, le modèle écrit des opérations sur des nœuds ; takalaya écrit le texte par une règle de rendu (un
gabarit par type, `poc/code_python/schema.py`). Trois mesures servent ici :
- **le rendu par les seules règles** (`render_rules`) : un fichier entier écrit par les gabarits, sans aucun texte source — la mesure de
  ce que les règles savent écrire ;
- **le jeu de modifications** (`jeu_operations.py`) : chaque fichier modifié d'un commit (100 commits de Cortex, « git » : 331 fichiers ;
  CommitPackFT : 38 148 fichiers) analysé avant et après, apparié, écrit en opérations, rejoué dans une version de takalaya jusqu'au texte
  d'après octet pour octet ;
- **`vers_v3.py`** : poc/ entier rejoué dans une base V3, aller-retour, portée, 300 questions.

## 1. Les chiffres bruts

### 1.1 — Pas 1 : la vitesse (sorties identiques octet pour octet)

| mesure | avant | après |
|---|---|---|
| `render_rules` des 224 fichiers de poc/ (412 743 nœuds à étendue), médiane de 3 × 5 passes, en alternance | 0,667 s | (inchangé, voir §2.1) |
| … par nœud / par fichier | 1,62 µs / 2,98 ms | — |
| jeu git (331 fichiers) : somme des secondes de rejeu / temps du mur sur 20 processus | 194,3 s / 19,5 s | **146,3 s / 10,5 s** (−25 % / −46 %) |
| jeu CommitPackFT (38 148 fichiers) : somme / mur sur 20 processus | 980,3 s / 50,6 s | **644,3 s / 33,6 s** (−34 %) |
| `version_occurrence_in` (jeu git, par appel) | 62 µs | **9,3 µs** |
| déclarer `schéma:python` dans une base neuve (une par fichier du jeu) | 5,3–5,8 ms | **4,0 ms** |
| sorties du jeu (331 + 38 148 fichiers, sans le champ « secondes ») | — | **identiques** (voir §2.4 pour le seul écart, qui vient de la référence) |

## 2. Le détail

### 2.1 — Le rendu par les seules règles : pas de régression, l'écart venait de la charge

Le rapport précédent donnait 1,51 s pour les 224 fichiers de poc/ (charge ~45) contre 0,63 s pour 186 fichiers à l'étape 1. Mesuré en
alternance sur la même machine (trois tours, cinq passes chacun, médianes ; charge 6 à 20 ; `poc/lancer.sh`) avec deux binaires de
takalaya (`aff246e`, l'étape 1, et `8176ef2`, le main d'avant ce travail), deux analyseurs (Cortex `065af4d`, sans commentaires ni lignes
vides comme nœuds, et l'actuel) et deux instantanés de sources (poc/ à `065af4d` : 187 fichiers ; poc/ d'aujourd'hui : 224) :

| | analyseur | module | sources | médiane | nœuds | µs / nœud | ms / fichier |
|---|---|---|---|---|---|---|---|
| A | 065af4d | aff246e | 187 | 0,530 s | 342 418 | 1,55 | 2,84 |
| B | 065af4d | 8176ef2 | 187 | 0,520 s | 342 418 | 1,52 | 2,78 |
| C | actuel | 8176ef2 | 187 | 0,554 s | 345 726 | 1,60 | 2,96 |
| D | actuel | 8176ef2 | 224 | 0,667 s | 412 743 | 1,62 | 2,98 |
| E | 065af4d | 8176ef2 | 224 | 0,674 s | 408 842 | 1,65 | 3,01 |
| F | 065af4d | aff246e | 224 | 0,695 s | 408 842 | 1,70 | 3,10 |

Lecture : A et B rendent le même texte (même empreinte) dans le même temps : les changements du moteur (D106, D107) ne coûtent rien.
C contre B : les commentaires et lignes vides devenus nœuds (3 308 `ligne_vide`, 1 038 `commentaire_de_fin`) ajoutent 6 % (8 % d'octets
rendus en plus). D contre C : 224 fichiers au lieu de 187 (+19 % de nœuds). Le coût par nœud est stable (1,5 à 1,7 µs). Le 1,51 s venait de
la charge de la machine (et de la boucle de mesure de `rendu_regles.py`, qui chronomètre aussi `ast.parse` et `difflib`).
Le plus lent : `marcheur.py` (12 138 nœuds) 21 ms. Le profil natif du rendu (py-spy `--native`, module construit avec pointeurs de cadre)
place 34 % du temps dans `type_of` (relu à chaque `template_of`) ; un cache des types par nœud dans le moteur a été essayé : aucun gain
mesurable en alternance (0,63 contre 0,62–0,64 s), retiré.

### 2.2 — Le jeu de modifications : d'où venait le temps

Profil du jeu git (60 fichiers, cProfile puis py-spy natif) : `version_occurrence_in` 30 % (62 µs par appel), puis l'analyse des deux
textes, la déclaration du schéma dans chaque base, la preuve de la convention en texte (`jetons` caractère par caractère). Sur
CommitPackFT (des fichiers courts), la déclaration du schéma prenait 28 % (3 238 règles par base, la table des offices relue après
chaque règle), `operations_du_schema` et `Schema.depuis` recalculés deux fois par fichier, `importlib.util.find_spec` 7 810 fois.

Ce qui a été changé :
- **takalaya D116** : le résolveur d'une version est servi par le cache de la base tant que la version n'a écrit aucune règle (ni fait
  de nature depuis un nœud de la base) ; T11.43 (la même version modifie sa règle : la vérification suivante la lit), T11.44 (perf) ;
- **takalaya D117** : le cache de lecture (la table des offices) ne tombe que pour une règle `office` ou `parmi` ;
- **takalaya D118** : `add_rules`, les règles d'un schéma par lots (`declarer` vide le lot avant chaque rôle neuf : mêmes ids) ;
- **Cortex** : `convention.jetons` par expressions (vérifié sur 128 613 opérations et 200 000 textes au hasard) ; l'analyseur calcule les
  débuts de ligne par `bytes.find` et les colonnes d'une ligne ASCII sans encoder (vérifié sur 8 228 fichiers) ; `differences.py`
  mémorise les étiquettes et le texte encodé d'un arbre, compare les textes par blocs (`premier_ecart`), retire une recherche
  quadratique (`renommer`) ; `vers_v3.valeur` mémorise le nœud de chaque valeur d'attribut ; `operations_du_schema` calcule une fois par
  style ce qui ne dépend pas des rangs ; `schema_du_style` ; `module_installe` (find_spec une fois par module et par processus).

### 2.3 — Le coût par étape, après (CommitPackFT, 1 500 fichiers, un processus)

| étape | avant | après |
|---|---|---|
| total | 27,05 s | 19,25 s |
| analyse des deux textes (`arbre_du_fichier`) | 11,48 s | 6,20 s |
| la base d'avant (`traduire_operations`, dont la déclaration du schéma) | 9,40 s (7,59) | 7,51 s (5,87) |
| la preuve en texte (`rejouer_en_texte`) | 2,02 s | 1,87 s |
| le rejeu des opérations, l'appariement, les opérations | 1,86 s | 1,67 s |

### 2.4 — L'identité des sorties, et un défaut de déterminisme trouvé

Les deux jeux sont rejoués par le code et le module d'avant (référence) et d'après, dans le même environnement : git **331 / 331
identiques**, CommitPackFT **38 147 / 38 148** (le champ « secondes » retiré). Deux pièges trouvés en chemin :
- **L'analyse dépend des modules importables** : la catégorie d'un module externe (`categorie_de_module`) passe par
  `importlib.util.find_spec`, qui voit le dossier du code (`poc/` contient `data/`, `ingestion/`…) : `from data import X` est « installé »
  depuis `poc/`, « introuvable » ailleurs, et les ids de la base changent d'un cran. Les références ont donc été faites dans un arbre
  complet (`git archive HEAD poc`).
- **Le fichier qui diffère** (`setuptools/tests/test_test.py`, `import distutils.log`) : `find_spec("distutils")` passe par le
  `DistutilsMetaFinder` de setuptools, dont la réponse dépend de ce que le processus a déjà importé ; la référence, faite dans un
  processus ouvrier qui avait traité d'autres fichiers, diffère de l'ancien code relancé seul (2355 contre 2356, l'ancien code seul donne
  comme le nouveau). La mémoire par processus (`module_installe`) garde la première réponse : un défaut de déterminisme qui existait déjà,
  à corriger en remplaçant `find_spec` par une recherche sans effet de bord (`importlib.machinery.PathFinder`) — ce qui changerait les
  sorties des fichiers qui importent `distutils` ; laissé tel quel, signalé.

## 3. Les décisions

- **D116**, **D117**, **D118** (takalaya, ci-dessus).

## 4. Ce qui reste

(en cours : les instructions écrites sur plusieurs lignes, la portée, les deux défauts du plan 3)

## 5. Commits

- takalaya (branche `rendu`) : pas 16 (D116 à D118).
- Cortex : le pas 1 (vitesse) et ce rapport.
