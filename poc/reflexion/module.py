"""Le module takalaya de la réflexion : celui de `main` à un commit fixé, construit dans `data/reflexion/takalaya-<commit>/` (pas celui de
`data/code_python/v3/`, que la bascule V3 remplacera).

À quoi ça sert : l'environnement emploie les APIs de takalaya ajoutées pour lui (rapport `docs/rapports-agents/
2026-10-28-takalaya-apis-reflexion.md` §2.9) — les versions à ids propres (`open_version(calque, own_ids=True)`, D112), `rewind_to`
(D111), `structure_parent` (D110), les lectures d'un nœud à travers une version (D109), `import_schema` (D115). Celui de
`data/code_python/v3/` change quand un autre chantier l'installe ; celui-ci est fixé au commit du jeu v2 (8792818, takalaya `main` quand le jeu a été fait :
la coupure des gabarits D131 et les rendus D125, D126 que `code_python/` à `28cf6cd` emploie).

Ce qu'elle fait : `charger()` charge `takalaya-8792818/takalaya.so` par son chemin (`code_python.vers_v3.charger_takalaya_v3`) ; rien
s'il manque. Le construire : cloner takalaya, `git checkout 8792818`, `cd code && cargo build --release --features python`, copier
`target/release/libtakalaya.so` à ce chemin.
"""

from __future__ import annotations

from code_python.analyseur import RACINE_POC

COMMIT_DE_TAKALAYA = "8792818"
CHEMIN = RACINE_POC / "data" / "reflexion" / f"takalaya-{COMMIT_DE_TAKALAYA}" / "takalaya.so"


def charger():
    """Le module takalaya de la réflexion (voir l'en-tête), ou rien s'il n'est pas construit."""
    from code_python.vers_v3 import charger_takalaya_v3
    return charger_takalaya_v3(CHEMIN)
