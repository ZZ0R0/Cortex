"""La transition de Cortex vers takalaya V3 (plan 1 §4.3 de `docs/PLAN-REFLEXION.md`) : le même code tourne avec les deux modules.

À quoi ça sert : pendant la bascule, deux modules `takalaya` existent — l'ancien (installé dans le `.venv`, lu par les programmes qui
tournent encore sur les bases de l'ancien format) et le V3 (`poc/data/v3/module/takalaya.so`, chargé par `PYTHONPATH`). Les appels qui
changent entre les deux passent par ici :
- `premiers_proches(base, n, k)` : les k premiers de `closests(n)`. V3 (D95) : `closests(n, k)` rend le début exact de la liste entière sans
  la construire (191 645 candidats triés pour en garder 5, sur un moyeu) ; l'ancien : `closests(n)[:k]`.
- `premieres_sources(base, n, limite)` : de même pour `sources_all(n, limite)`.
- `preparer_la_prose(base)` : V3 (D84) : le vocabulaire de la prose (`polarité`, `non`, `verbe`…) est un schéma de données, créé à la
  première phrase écrite ; avant, `vocabulary_id("polarité")` rend rien. L'ancien module l'a en noms réservés (ids 11, 36…).
- `ecrit_par_lots()` : V3 (D101) a `event_batch` et `accumulate_batch` (un appel par lot au lieu de quatre par événement).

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
    """Vrai si l'écrivain de l'ingestion écrit par lots (`event_batch`, `accumulate_batch`, D101).

    `CORTEX_ECRITURE_UN_A_UN=1` force l'écriture un à un même en V3 : c'est le témoin de la preuve d'identité (les deux écritures donnent
    la même base octet pour octet). Exemple : base V3, variable absente → vrai ; base de l'ancien module → faux."""
    return hasattr(base, "event_batch") and os.environ.get("CORTEX_ECRITURE_UN_A_UN") != "1"
