# Brief — cadrage d'une architecture d'IA à couches segmentées

> Document destiné à Claude Code.
> **Objectif : m'aider à cadrer et à mettre en mots ma pensée** sur ce projet.
> Ce n'est pas une demande d'implémentation.

---

## Comment je veux qu'on travaille ensemble

**Ton rôle** : m'aider à **définir et exprimer** ma pensée en texte. Je sais ce que je
veux mais je ne l'ai pas encore formulé précisément. Tu es là pour m'aider à le sortir,
pas pour décider à ma place.

**Ce que j'attends de toi**
- Poser des questions qui font émerger la spécification que j'ai en tête.
- Nommer les concepts / technos existants quand ce que je décris en a déjà un
  (avec les références, pour que je vérifie).
- Me dire franchement quand une idée bute sur un mur technique réel — mais **en
  expliquant le mécanisme**, pas en assénant.
- Structurer ce qu'on cadre au fil de l'eau dans des documents markdown.

**Ce que je ne veux pas**
- Que tu répètes en boucle un point que j'ai déjà écarté.
- Que tu rabattes ce que je dis vers une solution standard que tu connais bien,
  alors que je décris autre chose.
- Que tu codes avant qu'on ait cadré.
- Que tu insistes sur la fiabilité / la sécurité comme axe central : ce n'est pas
  le sujet de ce projet.

**Méthode** : une partie à la fois. On cadre, on écrit, on valide, on passe à la
suivante.

---

## La thèse du projet

Un LLM est de la mémoire intelligente — des connexions neuronales. Mais il n'est
**ni auditable, ni éditable, ni modifiable, ni customisable**.

Je veux **séparer dans des technologies distinctes** ce qui est aujourd'hui fondu dans
un seul bloc de poids :

1. **Mémoire long terme** — le savoir
2. **Mémoire court terme** — le contexte
3. **Réflexion** — l'intelligence, auto-ajustable selon le problème

---

## Ma critique de l'architecture actuelle

### 1. Tout charger en VRAM est absurde
~2/3 des paramètres d'un transformer dense sont les FFN, et c'est là que vit le savoir
factuel (cf. ROME/MEMIT). On charge un dictionnaire entier en VRAM pour n'en toucher que
quelques entrées par token.

### 2. Les experts changent le savoir, pas la réflexion
Le MoE route par token, **uniquement sur les FFN**. Il sélectionne du *stockage*, jamais
une *méthode*. L'attention — le mécanisme le plus proche d'un raisonnement — reste
**partagée et identique** quel que soit l'expert.

→ Un MoE ne change **jamais de circuit**, seulement de mémoire.
Chez l'humain, une compétence différente mobilise des **types de réflexion** et des
**zones** différentes, pas seulement un savoir différent.

### 3. La VRAM gaspillée mange le contexte
Poids et cache KV se disputent la même mémoire. Chaque Go de poids résident = un Go de
contexte perdu.

---

## L'architecture cible

```
┌─ NOYAU (VRAM, petit, permanent) ──────────────┐
│  attention + couches de raisonnement          │
│  ne contient PAS le savoir factuel            │
└───────────────────────────────────────────────┘
        ↕ interroge          ↕ charge à la demande
┌─ MÉMOIRE LONGUE (disque/RAM) ─┐  ┌─ COMPÉTENCES ──┐
│  datastore vectoriel froid    │  │  LoRA hot-swap  │
│  donnée passive, pas des      │  │  par domaine    │
│  poids actifs                 │  │                 │
└───────────────────────────────┘  └────────────────┘
        ↕
┌─ MÉMOIRE COURTE (gérée) ──────────────────────┐
│  contexte hiérarchisé, paginé, priorisé       │
└───────────────────────────────────────────────┘
```

**Gain visé** : noyau petit → **la VRAM libérée va au contexte**. Le rapport actuel est
inversé.

---

## État des trois couches

### Couche 1 — Mémoire long terme ✅ sur la bonne voie

**Direction retenue : mémoire froide vectorisée.** Vectoriser le savoir **sans conserver
le texte** — ni compressé ni décompressé. De la donnée passive.

Références :
- **Memory Layers at Scale** (Meta 2024), **product-key memories** (Lample et al.) :
  mémoire clé-valeur de millions d'entrées, clés ET valeurs = vecteurs, aucun texte
  stocké, lookup creux par token. Battent les modèles denses à compute équivalent.
- **kNN-LM** (Khandelwal) : variante **sans entraînement**, datastore construit par
  simple passe avant.
- **RETRO** (DeepMind) : RETRO-7B égalait GPT-3-175B sur certaines tâches.

Trois mesures qui décident de la faisabilité :

1. **Granularité** — par token = datastore gigantesque (plus lourd que le texte) ;
   par notion/chunk = ~3–6 Ko par entrée, gérable. Le gain n'apparaît qu'à granularité
   grossière.
2. **Entraînement** — valeurs apprises (Memory Layers) = entraînement requis ;
   valeurs récupérées (kNN-LM, RETRO) = **aucun entraînement**.
3. **Qui consomme** — si c'est le modèle : un vecteur suffit ✅ ; si c'est un humain :
   un vecteur n'est pas lisible ⚠️ → on perd l'auditabilité, qui était le cœur de la thèse.

> **Arbitrage à trancher** : mémoire vectorielle pure = machine-lisible, pas
> humain-lisible. Les deux ne peuvent pas être le même objet.

### Couche 2 — Mémoire court terme (contexte) ⬜ À CADRER

Intention : que le contexte soit **plus intelligent** qu'une fenêtre plate.
Pistes existantes à explorer avec moi : **MemGPT** (pagination hiérarchique),
**Infini-attention**, **Titans** (Google).

### Couche 3 — Réflexion auto-ajustable ⬜ À CADRER

Intention : plusieurs **formes d'intelligence configurables**, pas une seule.
Le système doit s'auto-adapter au type de problème — changer de *circuit*, pas
seulement de savoir.
Piste existante : **LoRA / adapters hot-swap** + un **routeur** qui décide lequel charger.

---

## Le plan de travail en deux phases

### PHASE 1 — Le projet idéal (moyens illimités)

**But** : définir les spécificités du modèle d'IA idéal **selon moi**, sans aucune
contrainte de coût, de matériel ou de faisabilité immédiate.

On cadre, couche par couche :
- ce que chaque couche **doit faire** ;
- comment elles **communiquent** entre elles ;
- ce qui rend l'ensemble **auditable, éditable, customisable** ;
- les arbitrages de conception et pourquoi je tranche dans un sens.

**Ordre** : couche 2 (court terme) → couche 3 (réflexion) → assemblage global.
(La couche 1 est déjà bien avancée, à consolider seulement.)

**Livrable** : un document de spécification de l'architecture idéale.

### PHASE 2 — Réduction / POC

**But** : étude de faisabilité en situation réelle, sur du **matériel basique**.

- Que garde-t-on de la phase 1 ? Que sacrifie-t-on ?
- Qu'est-ce qui est faisable **sans aucun entraînement** ?
- Quel est le plus petit système qui démontre la thèse ?

Contexte matériel : RTX 5070 Ti (16 Go VRAM), Debian, stack d'inférence locale déjà
en place (ik_llama.cpp / DeepSeek).

Éléments déjà identifiés comme faisables sans entraînement :

| Brique | Entraînement ? | Note |
|---|---|---|
| datastore vectoriel froid (kNN-LM) | non | meilleur point d'entrée |
| contexte hiérarchisé / paginé | non | ingénierie d'inférence |
| LoRA hot-swap + routeur | non | adapters par domaine existent déjà |
| noyau vraiment vidé de son savoir | **oui, lourd** | contournement : *ajouter* la mémoire froide à un petit modèle au lieu de lui retirer la sienne |

**Livrable** : un document de faisabilité + la spec du POC minimal.

---

## Par où on commence

**Phase 1, couche 2 : la mémoire court terme.**

Commence par me poser des questions pour faire sortir ce que j'ai en tête — ne me
propose pas une solution avant qu'on ait défini ce que je veux que cette couche fasse.
