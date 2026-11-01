# P2 de PLAN-INTELLIGENCE : la base de connaissance de code (1ᵉʳ novembre 2026)

Agent : P2 de `docs/PLAN-INTELLIGENCE.md` §4 (Opus). Code : `poc/connaissance/` (`sources.py`, `inventaire.py`, `paquets.py`,
`talons.py`, `ingerer.py`, `recherche.py`), `poc/mesures/couverture_corpus.py` ; tests `poc/tests/test_connaissance.py`.
Rapport tenu au fil du travail (état : en cours).

## 0. De quoi il s'agit, sur un cas

**Une valeur neuve** (définition de M1, rapport `2026-11-01-mesures-couverture-familles.md` §0) est un texte qu'un commit écrit dans un
nœud qu'il crée : un nom de variable, d'attribut, de module, un littéral. Exemple réel (CommitPackFT ligne 16420, « Print out errors to
log ») : le commit écrit `log = logging.getLogger(__name__)` ; `getLogger` est une valeur neuve.

**Pointable** veut dire : la valeur est le nom d'un nœud qui existe déjà dans une base takalaya, et le pilote peut désigner ce nœud au
lieu d'écrire les lettres. Avant P2, `getLogger` n'était le nom d'aucun nœud (la bibliothèque standard n'était dans aucune base) ; M1 le
comptait en (b) par introspection de l'interpréteur (`dir(logging)`), pas par une base. Après P2, `resoudre_import("logging",
"getLogger")` rend le nœud `fonction getLogger` de la base `code-stdlib.rkyv` (fichier `logging/__init__.py`, ligne 2129).

**Copiable** veut dire : un sous-arbre déjà écrit dans une base a la même **forme** (même type de nœud, mêmes attributs non textuels comme
`contexte=lecture`, mêmes rôles rang compris, à toute profondeur) et ne diffère que par au plus 2 feuilles de texte. Exemple :
`logging.getLogger(name)` (3 feuilles : `logging`, `getLogger`, `name`) se copie en `logging.getLogger(__name__)` en changeant une feuille.
La copie est **ancrée** quand la source partage, en plus de la valeur cherchée, au moins une autre feuille.

## 1. Chiffres bruts

### 1.1 L'inventaire (`poc/connaissance/inventaire.py`, `data/connaissance/inventaire.json`, 7 s)

| source | fichiers | lignes | ce qui est pris |
|---|---|---|---|
| bibliothèque standard (`/usr/lib/python3.13`) | 549 `.py` + 110 modules écrits en C | 283 914 | tout, hors `test/`, `idlelib/`, `turtledemo/` ; un talon par module en C (§2.2) |
| paquets tiers | 131 paquets gardés sur 140 demandés | 7 476 021 au total ; 4 876 394 ingérées | les 200 noms tiers les plus importés par CommitPackFT, plus ceux de Cortex (§2.3) |
| CommitPackFT, fichiers d'avant du partage du témoin | 38 148 (35 567 en Python 3) | 1 100 000 | tous les côtés (train 33 115, dev 673, test 1 779 analysables), un projet par dépôt (19 195 dépôts) |
| Cortex `poc/` | 280 | 85 125 | tout, hors `poc/data` |

Les noms tiers les plus importés par les 38 148 fichiers d'avant de CommitPackFT (nombre de fichiers) : django 5 773, setuptools 3 887,
flask 1 099, pytest 1 006, numpy 902, requests 647, rest_framework 529, sqlalchemy 323, nose 288, mock 242. 6 048 noms tiers distincts ;
10 752 imports nomment un module du même dépôt (local, pas tiers).

**L'estimation, puis la mesure.** L'inventaire estimait la taille d'une base d'après `cortex-poc.rkyv` (2 263 octets de base par ligne de
source : faux, cette base date d'un `poc/` plus petit). Mesuré sur la bibliothèque standard : **1 150 octets de base par ligne**, et le
processus qui écrit monte à **5,8 × la taille de la base** au pic (il garde les opérations de l'analyseur en mémoire, plus la base).
Une seule base des 4,9 millions de lignes tierces demanderait ≈ 5,6 Go de base et ≈ 20 Go au processus qui écrit : plus que le plafond de
20 Go de cet agent. D'où trois bases tierces de moins de 1,7 million de lignes chacune (`ingerer.parties_tiers`), ouvertes ensemble.

### 1.2 Les bases construites

| base | fichiers | lignes | taille | ids | durée | principal au pic | un ouvrier au pic | index |
|---|---|---|---|---|---|---|---|---|
| `code-stdlib.rkyv` | 644 (dont 96 talons) | 286 366 | 330 Mo | 1 004 511 | 75 s (8 ouvriers) | 1,9 Go | 3,0 Go | 41 Mo |
| `code-tiers-1.rkyv` (26 paquets, django → wtforms) | 3 228 | 1 625 048 | 1 612 Mo | 4 741 306 | 99 s (6 ouvriers) | 5,3 Go | 2,3 Go | 224 Mo |

**Déterminisme** : deux ingestions de la bibliothèque standard donnent la même base octet pour octet et le même index (13 fichiers sur
13 identiques ; `data/connaissance/determinisme/verdict.txt`). Un premier essai ne l'était pas : le talon de `_ctypes` écrivait des adresses
mémoire (`_memmove_addr = 140219408533440`), qui changent à chaque processus ; elles sont maintenant écrites `...`.

(suite au fil du travail)
