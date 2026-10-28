# Plan 1 — correctifs du second audit d'optimisation (28 octobre 2026)

Agent : correctifs du second audit (Opus). Source : `docs/rapports-agents/2026-10-28-plan1-audit-optimisation-2.md` (les numéros §1.n
ci-dessous sont les siens). Décision de l'utilisateur : tout ce qu'un agent peut corriger est corrigé ; ce qui demande un redémarrage, un
réglage du système ou une nouvelle dépendance est consigné dans `docs/rapports-agents/2026-10-28-reglages-systeme-a-faire.md`.

Règle de preuve : rien ne change dans les résultats (bases identiques octet pour octet par `cmp`, verdicts du banc et réponses de
`compose` identiques, pytest vert). Les sorties d'essai sont à moi (`poc/data/takalaya/opti2-*.rkyv`, le dossier temporaire de la session
`/tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/c2/`).

**Comment l'identité est prouvée sans être gêné par le travail des autres agents.** Le dossier de travail de Cortex contient des
modifications non commitées d'autres agents (`ingestion/entites.py`, `vers_takalaya.py`, `regles/*.py`…). Pour qu'une différence de base
ne puisse venir que de mon changement, je reconstruis dans deux arbres git propres (`git worktree`, au commit `HEAD`) : `arbre-avant`
(le code commité, sans mon changement) et `arbre-apres` (le même plus mon changement), avec `poc/data` en lien symbolique vers les vraies
données. Les deux bases sont comparées par `cmp` à la base canonique `poc/data/takalaya/2wiki-contextes.rkyv`.

## Chiffres bruts

| point | mesure | avant | après | preuve d'identité |
|---|---|---|---|---|
| §1.2 `Mot` | relire `wikipedia/part0000.gz` (6 032 951 mots), cœur 78 fixé, 3 paires alternées, charge 21–38 | 13,79 / 13,94 / 14,02 s | 6,86 / 7,30 / 7,35 s (÷ 1,9) | empreinte des 6 032 951 `Mot` (sept champs, `est_notion`, hachage = hachage du tuple des champs) : `7cfc73bb9be27bc0` avant et après |
| §1.2 `Mot` | relire les 512 parts de `2wiki-contextes` (3 971 897 mots) | 21,4 s (avec empreinte) | 13,5 s (avec empreinte) | empreinte `cbb93f0743398916` avant et après |
| §1.2 `Mot` | ingestion de `2wiki-contextes` (16 ouvriers) | 51,0 s réelles, 552 s de processeur, charge 42 | 62,7 s réelles, 601 s de processeur, charge 14 | les deux bases = canonique (`cmp`) ; sur cette petite base la relecture pèse peu, l'écart est le bruit des autres agents |
| §1.2 `Mot` | pytest (arbre propre + changement) | — | 474 passés, 30,0 s | — |

## 1. §1.2 — le `Mot` gelé (`poc/cortex/extraction.py`) — FAIT

**Le mécanisme.** `Mot` est la classe d'un mot analysé (forme écrite, base, catégorie, relation, gouverneur, traits, préposition). Relire
une part d'analyse (`cortex/analyse.py::_decoder`) construit un `Mot` par mot : 6 millions pour une part de Wikipédia. Une dataclass
`frozen=True` (gelée : on ne peut pas modifier un champ après la construction) remplit chaque champ par `object.__setattr__`, ce qui est
lent en Python.

**Les choix possibles, mesurés** (cœur 77 fixé, construction d'un `Mot` de sept champs, lambda comprise) :
- gelée, par mots-clés (ce qui était fait) : 1 306 ns ; gelée, positionnel : 1 016 ns ;
- non gelée avec `slots=True, unsafe_hash=True`, par mots-clés : 560 ns ; **positionnel : 280 ns** ;
- `NamedTuple` : 259 ns d'après l'audit, mais un `NamedTuple` est AUSSI un tuple : `Mot(...) == ("x", …)` devient vrai, `json.dumps` en
  ferait une liste, `dataclasses.fields` / `replace` ne marcheraient plus. Écarté : le comportement changerait.

**Ce qui a été fait.**
- `Mot` passe à `@dataclass(slots=True, unsafe_hash=True)`. `unsafe_hash=True` garde le hachage par valeur de la version gelée : c'est la
  même fonction (le hachage du tuple des sept champs, vérifié : `hash(Mot(*a)) == hash(a)` dans les deux versions). Les ensembles et les
  clés de dictionnaire se comportent pareil, l'égalité aussi (même classe, champs égaux), la représentation aussi.
- Ce qui est perdu : l'erreur `FrozenInstanceError` si un programme assigne un champ (`m.base = "x"`). Aucun code ne le fait — il lèverait
  aujourd'hui ; vérifié par `grep` dans `poc/` (aucune assignation de champ d'un `Mot`, aucun `FrozenInstanceError`, aucun
  `dataclasses.replace`/`asdict`) et par les 474 tests.
- `_decoder` construit le `Mot` en positionnel, dans l'ordre des champs (forme, base, categorie, relation, gouverneur, traits, prefixe) :
  560 → 280 ns de plus gagnées.

**Preuves.** Empreintes des `Mot` relus identiques (tableau) ; les deux bases reconstruites (`opti2-2wiki-contextes-avant.rkyv`,
`opti2-2wiki-contextes-apres.rkyv`) identiques octet pour octet à la canonique ; pytest 474 passés.

**Gain sur Wikipédia** [estimé] : la relecture d'une part passe de ~14 s à ~7 s sur un cœur ; le premier audit comptait 4 relectures par
part et par campagne : 512 × 4 × 7 s ≈ 4 h de processeur de moins par campagne.

## Ce qui reste

(tenu au fil du travail)

## Commits

(tenu au fil du travail)
