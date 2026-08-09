# LLM à couches segmentées — piste conservée

> Idée mise de côté pour plus tard. À reprendre après la base de savoir vectorisé.

---

## 1. La thèse

Un LLM est de la mémoire intelligente — des connexions neuronales. Mais il n'est
**ni auditable, ni éditable, ni modifiable, ni customisable**.

L'objectif : **séparer dans des technologies distinctes** ce qui est aujourd'hui fondu
dans un seul bloc de poids :

- la **mémoire longue** (savoir) — consultable et modifiable par l'humain
- l'**intelligence / réflexion** — plusieurs formes, configurables
- la **mémoire courte** (contexte) — gérée intelligemment

---

## 2. Critique de l'architecture actuelle (les trois points, tous exacts)

### 2.1 — Tout charger en VRAM est absurde
Dans un transformer dense, **~2/3 des paramètres sont les FFN**, et c'est précisément
là que vit le savoir factuel (démontré par ROME/MEMIT : les faits sont stockés dans
les MLP).

→ On charge donc un dictionnaire entier en VRAM pour n'en toucher que quelques entrées
par token. **Un cache à ~100 % de miss utile.**

### 2.2 — Les experts changent le savoir, pas la réflexion
Le MoE route **par token**, et **uniquement sur les FFN**. Il sélectionne du *stockage*,
jamais une *méthode*.

L'**attention** — le mécanisme de mise en relation, donc le plus proche d'un raisonnement —
reste **partagée et identique** quel que soit l'expert activé.

→ Un MoE ne change **jamais de circuit**, seulement de mémoire.
Chez l'humain, une compétence différente mobilise des **types de réflexion** et des
**zones** différentes, pas seulement un savoir différent.

### 2.3 — La VRAM gaspillée mange le contexte
Poids et cache KV se disputent la même mémoire.
**Chaque Go de poids résident = un Go de contexte perdu.**

---

## 3. Les briques qui existent déjà

Chaque segment a des travaux sérieux derrière. Personne ne les a assemblés en un stack
unique et cohérent — **c'est là qu'est l'espace du projet**.

| Segment | Techno réelle | Ce que ça donne |
|---|---|---|
| **Mémoire longue, externe, éditable** | **kNN-LM** (Khandelwal), **RETRO** (DeepMind), **Memory Layers at Scale** (Meta 2024) | Le savoir sort des poids → datastore clé-valeur. **Ouvrable, lisible, éditable** : on modifie, la sortie change. RETRO-7B égalait GPT-3-175B sur certaines tâches. |
| **Édition chirurgicale dans les poids** | **ROME / MEMIT** (Meng) | Localiser *où* un fait est stocké et le réécrire. Auditable à la marge. |
| **Formes d'intelligence configurables** | **LoRA / adapters**, routage d'adapters | Modules de compétence **chargeables à chaud**, quelques dizaines de Mo. = « zones du cerveau différentes selon la tâche ». |
| **Mémoire courte intelligente** | **MemGPT** (pagination hiérarchique), **Infini-attention**, **Titans** (Google) | Le contexte devient une hiérarchie gérée (actif / paginé / archivé) au lieu d'une fenêtre plate. |

---

## 4. L'architecture cible

```
┌─ NOYAU (VRAM, petit, permanent) ──────────────┐
│  attention + couches de raisonnement          │  ← 3-7B, fixe
│  ne contient PAS le savoir factuel            │
└───────────────────────────────────────────────┘
        ↕ interroge          ↕ charge à la demande
┌─ MÉMOIRE LONGUE (disque/RAM) ─┐  ┌─ COMPÉTENCES ──┐
│  datastore clé-valeur         │  │  LoRA hot-swap  │
│  LISIBLE, ÉDITABLE, VERSIONNÉ │  │  par domaine    │
└───────────────────────────────┘  └────────────────┘
        ↕
┌─ MÉMOIRE COURTE (gérée) ──────────────────────┐
│  contexte hiérarchisé, paginé, priorisé       │
└───────────────────────────────────────────────┘
```

**Gain direct** : le noyau étant petit, **la VRAM libérée va au contexte**.
Le rapport actuel est inversé.

---

## 5. Faisabilité (sur RTX 5070 Ti, en solo)

Par ordre de coût croissant :

| # | Brique | Entraînement requis ? | Statut |
|---|---|---|---|
| 1 | **Hot-swap de LoRA** | non | Faisable immédiatement. Des adapters par domaine existent déjà. Reste à construire **le routeur** qui décide lequel charger. = « formes d'intelligence configurables », version tangible. |
| 2 | **Mémoire externe kNN-LM** | **aucun** | Faisable. Construire un datastore d'états cachés ; à l'inférence, interpoler la sortie du modèle avec les k plus proches voisins. **On édite le datastore → la sortie change.** ⭐ meilleur point d'entrée |
| 3 | **Contexte hiérarchique** | non | Faisable — ingénierie autour de l'inférence, pas du ML. |
| 4 | **Noyau dégraissé de son savoir** | **oui, lourd** | Hors de portée solo. **Contournement** : prendre un petit modèle et lui *ajouter* la mémoire externe plutôt que d'en retirer le savoir. |

---

## 5 bis. La mémoire froide vectorisée (« LLM froid »)

Forme la plus forte de la couche mémoire longue : **vectoriser le savoir sans conserver
le texte** — ni compressé, ni décompressé. De la **donnée passive**, pas des poids actifs.

### Ça existe déjà
- **Memory Layers at Scale** (Meta, 2024) et **product-key memories** (Lample et al.) :
  mémoire clé-valeur de plusieurs millions d'entrées, **clés ET valeurs = vecteurs**,
  **aucun texte stocké**. À chaque token, seules quelques entrées sont lues (lookup creux).
  Ce sont des **paramètres passifs** : de la donnée qu'on consulte, pas du calcul dense
  qu'on traverse. Ces modèles battent les modèles denses à compute équivalent.
- **kNN-LM** (Khandelwal) : la variante **sans entraînement**. Une passe avant sur un
  corpus, on stocke `état caché → token suivant`.

### Les trois mesures qui décident de la faisabilité

**1. La granularité — elle décide de tout**

| Granularité | Coût | Verdict |
|---|---|---|
| par **token** (kNN-LM brut) | un vecteur toutes les ~4 lettres → datastore gigantesque (WikiText-103 ≈ 100 M d'entrées) | plus lourd que le texte |
| par **notion / chunk** | ~3–6 Ko par entrée | gérable |

→ Ne pas garder le texte **ne fait pas gagner de place** à granularité fine — ça en fait
perdre. Le gain n'apparaît qu'à **granularité grossière**.

**2. Le besoin d'entraînement**
- **valeurs apprises** (Memory Layers) : mémoire entraînée conjointement. Le plus propre,
  mais entraînement requis → hors de portée solo.
- **valeurs récupérées** (kNN-LM, RETRO) : **aucun entraînement**, datastore construit par
  simple passe avant. → à portée immédiate.

**3. Qui consomme la mémoire — l'arbitrage central**
- consommée par **le modèle** → pas besoin de texte, un vecteur suffit. ✅ le « LLM froid »
  fonctionne.
- consommée par **un humain** → un vecteur n'est pas lisible. On **perd l'auditabilité et
  l'éditabilité** qui étaient le cœur de la thèse (section 1).

> **Mémoire vectorielle pure = machine-lisible, pas humain-lisible.**
> Les deux ne peuvent pas être le même objet. Soit on garde le texte pour l'humain,
> soit on vectorise pur pour la machine. **Arbitrage à trancher.**

### Ce qui est buildable sans entraînement

| Couche | Forme | Faisable |
|---|---|---|
| **Long terme** | datastore vectoriel froid (kNN-LM) | oui, sur 7B local |
| **Court terme** | contexte hiérarchisé / paginé | oui, ingénierie d'inférence |
| **Réflexion** | noyau petit + LoRA hot-swap | oui |

Seul point exigeant un entraînement : un noyau **vraiment vidé** de son savoir.
**Contournement** : prendre un petit modèle et lui **ajouter** la mémoire froide au lieu
de lui retirer la sienne — le savoir externe prend le dessus sur ce qu'il sait mal.

### État des trois couches
- **Long terme** — sur la bonne voie (mémoire froide vectorisée, kNN-LM).
- **Court terme** — à cadrer.
- **Réflexion auto-ajustable** — à cadrer.

---

## 6. Conclusion

La critique est structurellement juste. Ce qui manque au monde n'est pas les briques —
c'est **l'assemblage**.

Et l'assemblage est à portée : **les points 1, 2 et 3 se construisent sans entraîner
quoi que ce soit**, uniquement en orchestrant l'inférence.

**Point d'entrée recommandé : le kNN-LM.** C'est le seul qui livre, en une seule brique,
la mémoire *séparée*, *consultable* et *éditable par l'humain* — le cœur de la thèse —
et il est testable sur un 7B local.
