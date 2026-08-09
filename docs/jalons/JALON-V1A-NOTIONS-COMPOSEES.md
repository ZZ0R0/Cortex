# Jalon V1.a — Les notions composées

> **Ce que ça doit faire.** Le « comment » vient après.

---

# 1. L'objectif, en une phrase

**Une idée qui s'écrit en plusieurs mots doit être un seul nœud du graphe.**

`water polo` doit exister comme notion, distincte de `water` et de `polo`.

---

# 2. Ce qui doit exister à la fin

| | |
|---|---|
| **Un graphe** contenant des notions d'un mot **et** des notions de plusieurs mots | les deux cohabitent, les notions d'un mot ne disparaissent pas |
| **Un détecteur** qui décide ce qui est une notion composée et ce qui n'en est pas une | c'est lui qui distingue `water polo` de `the following` |
| **Des liens propres à chaque notion composée** | comptés sur l'expression elle-même, pas dérivés de ses composants (2.3.2 de SPEC-ARCHITECTURE) |

---

# 3. Ce qui doit être vrai — critères vérifiables

## 3.1 — Le découpage est juste

| Doit être **une** notion | Doit rester **plusieurs** notions |
|---|---|
| `water polo` | `the following` |
| `machine learning` | `is also` |
| `united states` | `very large` |
| `world war` | `he said` |

**Comment on vérifie :** on tire 100 notions composées au hasard, on les lit. Seuil de
réussite à fixer, ordre de grandeur 80 %.

## 3.2 — Les défauts visibles de V0 disparaissent

Deux dérives constatées, qui ont la même cause et doivent tomber ensemble :

```
V0 :  water ──▶ polo ──▶ player ──▶ football ──▶ league
V0 :  brain ──▶ tumor ──▶ cell ──▶ stem ──▶ leaf
```

`water` dérive vers le sport parce que `water polo` n'existe pas comme notion. `stem`
glisse de « stem cell » vers la tige d'une plante pour la même raison.

**Comment on vérifie :** on rejoue ces deux marches. `water` ne doit plus partir dans le
sport.

## 3.3 — La notion composée a sa propre identité

`water polo` doit avoir des liens **à elle**, pas la somme de ceux de `water` et de
`polo`. Combiner des listes de sens sans rapport donne une liste qui ne désigne rien.

**Comment on vérifie :** on lit les liens de `water polo`. Ils doivent parler de sport
aquatique, pas d'eau potable ni de sport équestre.

## 3.4 — Le graphe ne se dégrade pas ailleurs

**Comment on vérifie :** on rejoue les quatre critères de l'étape 3.3 et on compare
au graphe V0, chiffre par chiffre. Aucun ne doit reculer.

---

# 4. Ce que ça débloque

| Pour | Effet |
|---|---|
| **V1.b** | l'extracteur de rôles travaillera sur des notions correctement découpées, pas sur des mots isolés. `united states` sera un agent possible, pas deux mots séparés |
| **La lecture humaine** | le graphe devient nettement plus lisible : les entrées correspondent à des idées, pas à des fragments |

---

# 5. Hors périmètre, explicitement

| Ce qui n'est **pas** dans V1.a | Où ça va |
|---|---|
| Les rôles et les liens typés | V1.b |
| Les chemins et les détours | V1.b |
| L'indépendance à la langue | V3 |
| Un décodeur qui rende des phrases | V2 |
| Corriger l'artefact `backe` (élision) | à faire au passage, correctif connu (6.4.5 de SPEC-POC) |

---

# 6. Ce qui reste à concevoir

| # | Question ouverte |
|---|---|
| 1 | La règle de détection : deux signaux à combiner — **récurrence** (5.6.2, déjà calculable) et **grammaticalité** (groupe nominal). Faut-il les deux, ou l'un suffit-il ? |
| 2 | Le seuil de récurrence : à partir de combien d'apparitions un groupe devient-il une notion ? |
| 3 | La longueur maximale d'une notion composée : 2 mots, 3, plus ? |
| 4 | Que faire quand une notion composée en contient une autre — `united states` dans `united states army` |
| 5 | Les composants restent-ils des notions à part entière une fois le groupe créé ? |
