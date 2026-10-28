# Plan 2 — plusieurs calques, utilisés intelligemment (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §5 (le plan 2 et son test de fin) ; conception dans la section « Plan 2, réalisation » du même document.
Code : `poc/intellect/requetes.py`, `poc/intellect/conversation.py`, `poc/intellect/interaction_*.py`, `poc/mesures/interaction_mesurer.py`.
Ce fichier est tenu au fil du travail (règle de `docs/rapports-agents/README.md`).

État : en cours.

## Chiffres bruts

| vérification | résultat |
|---|---|
| graphies (`Graphies.indexer_texte`) : deux constructions de `2wiki-contextes`, `PYTHONHASHSEED` 1 et 2 | **identiques** (`cmp`), 266 770 clés, 32 à 34 s chacune |
| plongements (`plongements.calculer`, processeur, 8 fils) : deux calculs dans deux processus | **identiques octet pour octet** (ids et vecteurs) ; 10,0 s au lieu de ~3 à 4 s sur la carte |
| `musique-dev.rkyv` reconstruite en V3 | banc : 0 verdict différent du témoin (code actuel + ancien module) ; 1 verdict sur 2 304 différent du banc V2 du 27 octobre (code changé depuis) |
| `wikidata-test.rkyv` reconstruite en V3 | banc : 0 verdict différent du témoin ; relations de 2Wiki juste et lu 76,5 % (V2 du 27 : 76,6 %), relations apprises 68,8 / 44,5 % (identiques) |

## 1. Les correctifs trouvés par la bascule

### 1.1 Les graphies, déterministes

**De quoi on parle.** Les *graphies* d'une base (`<base>.graphies.json`) disent comment écrire un nom que la base garde en minuscules :
`xawery żuławski` → « Xawery Żuławski ». Pour les noms sans titre d'article, `Graphies.indexer_texte` lit le texte du corpus et garde la
forme écrite la plus fréquente. Deux noms de la base qui n'ont que des particules de différence (`maria of molina`, `maria molina`)
partagent une clé « sans particules » ; le premier nom rencontré la prend. Les noms étaient parcourus dans l'ordre d'un `set` de chaînes,
qui change à chaque processus (Python tire le hachage des chaînes au lancement) : le représentant changeait d'une construction à l'autre.

**Corrigé** (`requetes.py`, `indexer_texte`) : `for n in sorted(noms_de_la_base)`. **Preuve** : deux constructions des graphies de
`2wiki-contextes` lancées en même temps avec `PYTHONHASHSEED=1` et `PYTHONHASHSEED=2` rendent le même fichier (`cmp`, sha256
`04f38aa9…7dbbe`, 266 770 clés, 32,4 et 33,9 s).

**Le fichier canonique n'est pas remplacé** : `poc/data/takalaya/2wiki-contextes.graphies.json` (267 150 clés) est celui que toutes les
trajectoires et le modèle emploient ; il a été construit sur une base plus ancienne (816 clés présentes dans l'un seulement, 163 valeurs
différentes : « de guzman » → « De Guzman » dans le fichier canonique, « Guzmán. The » dans la construction d'aujourd'hui). Le remplacer
changerait des phrases ; ce n'est pas l'objet du correctif.

### 1.2 Les plongements, déterministes

**De quoi on parle.** Les *plongements* (`plongements.py`, fichier `<base>.plongements.npz`) donnent un vecteur de 128 nombres par notion,
tiré d'une décomposition en valeurs singulières de la matrice des liens (`torch.svd_lowrank`, une méthode à départ aléatoire). Le marcheur
les lit. Avec la graine posée, deux calculs sur la carte ne rendaient pas les mêmes vecteurs.

**Ce qui a été mesuré** (2wiki-contextes : 132 912 notions, 2 293 396 valeurs ; empreinte sha256 des vecteurs) :

| calcul | deux lancements identiques ? | durée de la décomposition |
|---|---|---|
| carte, matrice COO (l'ancien défaut) | non | 0,4 à 1,2 s |
| carte, COO, `torch.use_deterministic_algorithms(True)` | non (le mode ne refuse pas l'opération et ne la rend pas déterministe) | 0,4 s |
| carte, matrice CSR | non | 0,4 s (7,4 s au premier appel) |
| processeur, COO, fils par défaut | oui dans un processus, mais | 21 à 23 s |
| processeur, CSR, 1 fil | **oui**, d'un processus à l'autre | 18 à 22 s |
| processeur, CSR, 4 fils / 8 fils | **oui** à nombre de fils égal ; 1, 4 et 8 fils donnent trois résultats différents | 9,6 à 10,2 s / 7,7 à 8,8 s |

La cause sur la carte : le produit d'une matrice creuse par une matrice pleine additionne par opérations atomiques, dans un ordre qui
change d'un lancement à l'autre. Sur le processeur, l'ordre des additions dépend du découpage entre fils, pas du lancement.

**Corrigé** (`plongements.calculer`) : par défaut sur le processeur, en CSR, avec un nombre de fils fixé dans le code
(`FILS_DU_CALCUL = 8`, et pas lu sur la machine) ; la carte reste possible (`--appareil cuda`, non déterministe). **Preuve** : deux
calculs complets dans deux processus (`plongements.py --recalculer --sortie …`, l'un avec `PYTHONHASHSEED=7`) rendent les mêmes ids et
les mêmes vecteurs, octet pour octet. **Coût** : 10,0 s de bout en bout (matrice 2,5 s + décomposition) au lieu d'environ 3 à 4 s sur la
carte.

**Ce que la mesure a montré en plus** : la variation d'un calcul sur la carte à l'autre (même graine) est petite à côté de celle qui vient
de la graine. Recoupement des 10 plus proches voisins sur 500 notions tirées (graine 0) :
- carte, graine 0, contre carte, graine 0 relancée : 0,947 ;
- processeur, graine 0, contre processeur, graine 1 : **0,80** ;
- processeur, graine 0, contre carte, graine 0 : 0,789 (les deux générateurs aléatoires ne tirent pas les mêmes nombres : c'est un
  changement de graine).
Les plongements à 128 dimensions et 6 itérations ne sont donc fixés par les données qu'à 80 % de leurs 10 plus proches voisins. Le
fichier canonique `2wiki-contextes.plongements.npz` (calculé sur la carte par la bascule) n'est pas remplacé : le marcheur témoin le lit.

### 1.3 Les bases `musique-dev` et `wikidata-test` en V3

**De quoi on parle.** Ces deux bases servent aux bancs d'ingestion hors de 2Wiki (MuSiQue : 2 304 sous-questions à triplet ; Wikidata : 63 830
faits alignés sur 20 000 articles). Écrites par l'ancien module, elles étaient illisibles par le V3 installé dans le `.venv`.

**Fait** : les anciens fichiers renommés (`musique-dev.avant-v3.{rkyv, rapport.json, txt}`, `wikidata-test.avant-v3.…`, rien supprimé),
puis `poc/lancer.sh .venv/bin/python poc/ingestion/vers_takalaya.py --source musique-dev --sortie poc/data/takalaya/musique-dev.rkyv`
(et `wikidata-test`) : parts d'analyse et prédictions en cache, 1 min 30 s pour les deux. Bancs relancés dans
`poc/data/mesures/lecteur_v2/banc_musique.v3.*` et `banc_wikidata.v3.*` (`--relations-v2`, comme le banc V2).

**Le témoin** (pour séparer l'effet du module de celui du code changé depuis le 27 octobre) : les deux bases reconstruites avec le code
d'aujourd'hui et l'ancien module (`PYTHONPATH=poc/data/v3/module-ancien`), dans le dossier temporaire de la session, et leurs bancs.

| banc | V2 (27 octobre, ancien module) | témoin (code d'aujourd'hui, ancien module) | **V3** |
|---|---|---|---|
| MuSiQue, triplets : écrit juste / juste et lu | 426 / 381 sur 1 315 | 425 / 380 | **425 / 380** |
| MuSiQue : verdicts différents de la V3 | 1 sur 2 304 | **0** | — |
| Wikidata, relations de 2Wiki (33 117) : écrit juste / juste et lu / faux | 93,7 / 76,6 / 2,5 % | 93,7 / 76,5 / 2,5 % | **93,7 / 76,5 / 2,5 %** |
| Wikidata, relations apprises (25 984) : écrit juste / juste et lu / faux | 68,8 / 44,5 / 5,5 % | 68,8 / 44,5 / 5,5 % | **68,8 / 44,5 / 5,5 %** |
| Wikidata : verdicts différents de la V3 | 22 sur 63 830 | **0** | — |

Les lignes qui diffèrent entre le témoin et la V3 (10 pour MuSiQue, 200 pour Wikidata) ne diffèrent que par le fait cité en témoin
(`base`) : le même défaut que celui du banc de 2Wiki (rapport de la bascule V3 §3 : un `set` d'ids parcouru, dont l'ordre suit les ids).
Exemple : `parent{enfant: king louis xiii france, mere: marie de medici}` cité d'un côté, `parent{enfant: louis xiii of france, …}` de
l'autre, pour le même verdict. **La V3 ne change aucun verdict** ; l'écart au banc du 27 octobre (1 et 22 verdicts) vient du code de
l'ingestion modifié depuis.

## Commits

(au fil du travail)
