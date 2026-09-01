# Jalon V2 — Le décodeur verbal

> **Ce que ça doit faire.** Le « comment » vient après.
> C'est le jalon qui rend le prototype **utilisable**.

---

# 1. L'objectif, en une phrase

**Le système doit rendre une phrase qu'un humain lit, sans qu'un LLM la produise.**

Entrée : un chemin de notions portant des rôles.
Sortie : une phrase en langage naturel.

```
chat --agent--▶ manger --patient--▶ souris
        ↓
« le chat mange la souris »
```

---

# 2. La contrainte qui définit ce jalon

`✅` **Aucun LLM dans la boucle.** La voie hybride — le graphe alimente un modèle de
langue local qui fournit la phrase — est **écartée**.

**Pourquoi c'est structurant :** dans la voie hybride, la fluidité vient du LLM, donc
c'est lui qui pense la formulation. Le projet perdrait ce qui fait sa thèse : que la
chaîne entière soit auditable de bout en bout. Un LLM en sortie réintroduit exactement la
boîte noire qu'on cherche à démonter.

**Ce que ça coûte :** le décodeur est à construire, et rien n'existe à la granularité
notion — SONAR, l'espace inversible de Meta, est au niveau **phrase** (3.6 de
SPEC-ARCHITECTURE).

---

# 3. Ce qui doit être vrai — critères vérifiables

## 3.1 — La sortie est une phrase, pas une liste

```
V0 aujourd'hui :  water ──▶ polo ──▶ player ──▶ football
V2 attendu     :  une phrase grammaticale
```

**Comment on vérifie :** un humain lit 50 sorties et dit, pour chacune, si c'est une
phrase française ou anglaise correcte. Seuil à fixer.

## 3.2 — La phrase dit ce que le chemin disait

Le décodeur ne doit **rien ajouter** que le chemin ne contenait pas. C'est le point qui
sépare ce jalon d'une génération par LLM : un modèle de langue comble les trous avec ce
qu'il sait ; le décodeur, lui, ne doit exprimer que la structure reçue.

**Comment on vérifie :** on prend 50 chemins, on lit les phrases, et on vérifie que
chaque élément de la phrase correspond à un nœud ou un rôle du chemin. Toute information
supplémentaire est un échec.

## 3.3 — La modification reste visible de bout en bout

C'est la cible de la feuille de route, et elle doit tenir **avec** le décodeur en place :

```
[1]  tu poses une question       → réponse en langage naturel
[2]  tu ouvres le graphe, tu corriges un fait
[3]  tu reposes la même question → la réponse a changé
```

**Comment on vérifie :** c'est la démonstration 2 de V0, rejouée avec des phrases au lieu
de chaînes de mots.

## 3.4 — La trace reste affichable

La phrase est pour l'humain ; **le chemin reste consultable à côté**. C'est la propriété
« la trace est le raisonnement » (3.5.6.2), et elle ne doit pas se perdre au décodage.

**Comment on vérifie :** toute réponse doit pouvoir afficher le chemin qui l'a produite.

---

# 4. Ce que ça débloque

| Pour | Effet |
|---|---|
| **L'usage** | c'est le seul jalon après lequel quelqu'un peut se servir du système |
| **Le jugement** | on peut enfin juger la qualité du raisonnement sur des phrases, pas sur des chaînes de mots dont personne ne sait dire si elles sont bonnes |
| **La thèse** | la chaîne complète devient auditable de bout en bout, sans boîte noire |

---

# 5. Hors périmètre, explicitement

| Ce qui n'est **pas** dans V2 | Où ça va |
|---|---|
| Générer plusieurs formulations d'un même chemin | plus tard, si utile |
| Le style, le ton, la longueur | plus tard |
| Les langues autres que celle du corpus | V3 |
| Le raisonnement lui-même | V1.b le fournit, V2 ne fait que l'exprimer |

---

# 6. Ce qui reste à concevoir

| # | Question ouverte | Ce qu'elle décide |
|---|---|---|
| 1 | **Quelle famille de décodeur** — réalisation par grammaire, table de patrons, ou modèle entraîné | tout le reste, et le besoin ou non d'entraîner |
| 2 | **Faut-il entraîner ?** Si oui, quel budget sur une seule RTX 5070 Ti | la faisabilité |
| 3 | **La flexion** — le décodeur doit rendre « mange », pas « manger ». Or la lemmatisation a justement effacé cette information | à récupérer d'une façon ou d'une autre |
| 4 | **Les mots de liaison** — ils ont été retirés au comptage. Une phrase en a besoin | même problème que 3 |
| 5 | **L'ordre des mots** — le chemin est indépendant de l'ordre (c'est voulu), la phrase ne peut pas l'être | il faut le réintroduire au décodage |

## 6 bis — Une piste, à ne pas confondre avec une décision

Les questions 3, 4 et 5 disent la même chose : **le décodage doit rendre ce que la
construction du graphe a délibérément jeté** — la flexion, les mots outils, l'ordre.

Il existe une famille d'approches conçue exactement pour ça, sans réseau de neurones et
sans entraînement : la **réalisation de surface par grammaire**, qui part d'une structure
(sujet, verbe, objet, compléments) et produit une phrase grammaticale. Or un chemin typé
**est** cette structure.

`🔸` À vérifier au moment du « comment ». Noté ici parce que ça rend l'objectif de ce
jalon atteignable sans entraînement — donc l'écartement du LLM tenable, et non un vœu.


---

# Ajout du 31 août 2026 — le « comment », première passe

Le mécanisme est cadré dans `SPEC-ARCHITECTURE.md` **3.6.5** (les cinq pas : ordre par
gabarit de langue, mots par étiquette, flexion par histogramme majoritaire, mots outils
par traits, accord par le calque de surface) et **3.6.6** (le nœud sans mot dans la
langue de sortie : emprunt → paraphrase par genre et différence → le dire).

Ce que ce jalon doit encore produire (`⬜`, point ouvert n°26 de la SPEC) : les
**gabarits** par langue (l'ordre des rôles), les **tables de flexion**, et la liste des
**mots outils** par trait — avec leur source (règles écrites à la main d'abord ; le
corpus peut fournir les tables de flexion comme il a fourni la lemmatisation, SPEC-POC
3.2.4).
