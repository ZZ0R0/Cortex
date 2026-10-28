"""La transition de Cortex vers takalaya V3 (plan 1 §4.3 de `docs/PLAN-REFLEXION.md`) : le même code tourne avec les deux modules.

À quoi ça sert : pendant la bascule, deux modules `takalaya` existent — l'ancien (installé dans le `.venv`, lu par les programmes qui
tournent encore sur les bases de l'ancien format) et le V3 (`poc/data/v3/module/takalaya.so`, chargé par `PYTHONPATH`). Les appels qui
changent entre les deux passent par ici :
- `premiers_proches(base, n, k)` : les k premiers de `closests(n)`. V3 (D95) : `closests(n, k)` rend le début exact de la liste entière sans
  la construire (191 645 candidats triés pour en garder 5, sur un moyeu) ; l'ancien : `closests(n)[:k]`.
- `premieres_sources(base, n, limite)` : de même pour `sources_all(n, limite)`.
- `preparer_la_prose(base)` : V3 (D84) : le vocabulaire de la prose (`polarité`, `non`, `verbe`…) est un schéma de données, créé à la
  première phrase écrite ; avant, `vocabulary_id("polarité")` rend rien. L'ancien module l'a en noms réservés (ids 11, 36…).
- `ecrit_par_lots()` : V3 (D101) a `event_batch` et `accumulate_batch` (un appel par lot au lieu de quatre par événement) ; employés
  seulement sur demande (`CORTEX_ECRITURE_PAR_LOTS=1`) : mesurés plus lents que l'écriture un à un sur les documents de 2Wiki.
- `ecrit_par_lots_nommes()` : takalaya D129 a `write_batch` (les mots donnés par leur nom, résolus par takalaya à leur place : les ouvriers
  construisent les lots sans la base) ; `CORTEX_ECRITURE=write_batch` le demande.

Exemple : `premiers_proches(base, base.id("paris"), 5)` → `[(1234, 0.81), …]` (5 couples au plus) avec l'un ou l'autre module.
Le module en service se reconnaît à `Takalaya.event_batch` (D101 ; l'ancien module n'en a pas). Un seul module `takalaya` par processus.
"""
from __future__ import annotations

import os
from functools import cache


@cache
def est_v3() -> bool:
    """Vrai si le module `takalaya` importé est le V3 (il a `event_batch`, D101). Exemple : sous `PYTHONPATH=poc/data/v3/module` → vrai."""
    import takalaya
    return hasattr(takalaya.Takalaya, "event_batch")


def premiers_proches(base, noeud: int, k: int) -> list[tuple[int, float]]:
    """Les k premiers de `closests(noeud)` (score décroissant). Exemple : `premiers_proches(base, 812, 5)` → 5 couples (id, score) au plus.
    Ce qu'elle fait : V3 : `closests(noeud, k)` (le début exact de la liste entière, D95) ; l'ancien module : la liste entière coupée."""
    return base.closests(noeud, k) if est_v3() else base.closests(noeud)[:k]


def premieres_sources(base, cible: int, limite: int) -> list[tuple[int, int]]:
    """Les `limite` premières de `sources_all(cible)` (compte décroissant). Exemple : `premieres_sources(base, 367, 200)`.
    Ce qu'elle fait : V3 : `sources_all(cible, limite)` (D95) ; l'ancien module : la liste entière coupée."""
    return base.sources_all(cible, limite) if est_v3() else base.sources_all(cible)[:limite]


def preparer_la_prose(base) -> None:
    """Crée le schéma de la prose d'une base V3 s'il manque (D84), pour que `vocabulary_id("polarité")`, `("non")`… rendent un id.

    Exemple : sur une base neuve V3, `vocabulary_id("non")` rend rien ; après `preparer_la_prose(base)`, il rend 61. Sur l'ancien module ou
    sur une archive (lecture seule, la prose y est déjà si la base a des phrases) : rien. Ce qu'elle fait : `base.prose()` s'il existe."""
    prose = getattr(base, "prose", None)
    if prose is not None:
        prose()


def ecrit_par_lots(base) -> bool:
    """Vrai si l'écrivain de l'ingestion écrit par lots (`event_batch`, `accumulate_batch`, D101) : seulement en V3 et sur demande,
    `CORTEX_ECRITURE_PAR_LOTS=1`.

    Pourquoi pas par défaut (mesuré le 28 octobre 2026, `docs/rapports-agents/2026-10-28-plan1-bascule-v3.md` §5) : sur 2wiki-contextes
    (2 193 452 opérations), `appliquer` passe 19,2 à 19,9 s un à un et 21,1 à 21,8 s par lots. Les lots sont petits (4,2 liens et 2,4
    événements par appel en moyenne : un mot neuf ou un changement de sorte force l'écriture du lot), un événement coûte ~6,5 µs dans
    takalaya lui-même dont ~0,9 µs d'appels évités par un lot de 4, et `accumulate_batch` de 4 coûte 1,4 µs par lien contre 1,2 pour
    `accumulate` (la liste de tuples construite en Python coûte plus que l'appel évité). Les deux écritures donnent la même base, octet pour
    octet. Exemple : base V3, variable absente → faux ; `CORTEX_ECRITURE_PAR_LOTS=1` → vrai ; base de l'ancien module → faux."""
    return hasattr(base, "event_batch") and os.environ.get("CORTEX_ECRITURE_PAR_LOTS") == "1"


def ecrit_par_lots_nommes(base) -> bool:
    """Vrai si l'écrivain de l'ingestion écrit par lots NOMMÉS (`write_batch`, takalaya D129) : les ouvriers de la passe 2 traduisent les
    opérations de chaque document en opérations de lot où les mots, les rôles, les titres et les dates sont donnés par leur nom
    (`vers_takalaya.operations_nommees`), et l'écrivain principal fait un `write_batch` par tâche (~1 000 documents).

    Exemple : module sans `write_batch` → faux ; `CORTEX_ECRITURE=write_batch` et un module D129 → vrai ; variable absente → faux.
    Ce qu'elle fait : lit `CORTEX_ECRITURE` (« write_batch » ou « un_a_un ») et vérifie que la base a `write_batch`."""
    return hasattr(base, "write_batch") and os.environ.get("CORTEX_ECRITURE") == "write_batch"
