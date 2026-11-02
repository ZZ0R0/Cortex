"""Le module takalaya de la réflexion : celui de `main` à un commit fixé, construit dans `data/reflexion/takalaya-<commit>/` (pas celui de
`data/code_python/v3/`, que la bascule V3 remplacera).

À quoi ça sert : l'environnement emploie les APIs de takalaya ajoutées pour lui (rapport `docs/rapports-agents/
2026-10-28-takalaya-apis-reflexion.md` §2.9) — les versions à ids propres (`open_version(calque, own_ids=True)`, D112), `rewind_to`
(D111), `structure_parent` (D110), les lectures d'un nœud à travers une version (D109), `import_schema` (D115). Celui de
`data/code_python/v3/` change quand un autre chantier l'installe ; celui-ci est fixé à un commit de takalaya `main` : `b25387d` (D135 :
`structure_parent` rend aussi le nom, l'annotation de retour, les décorateurs d'une fonction et les bases d'une classe), qui contient
`8792818`, le module du jeu v2 (la coupure des gabarits D131 et les rendus D125, D126 que `code_python/` à `28cf6cd` emploie) ; le jeu v2
rejoué avec `b25387d` rend les mêmes trajectoires (rapport `docs/rapports-agents/2026-10-28-plan3-structure-parent.md`).

Ce qu'elle fait : `charger()` charge `takalaya-b25387d/takalaya.so` par son chemin (`code_python.vers_v3.charger_takalaya_v3`) ; rien
s'il manque. Le construire : cloner takalaya, `git checkout b25387d`, `cd code && cargo build --release --features python`, copier
`target/release/libtakalaya.so` à ce chemin.

**Le passage au module courant (2 novembre 2026, branchement D155–D159)** : la variable d'environnement `CORTEX_TAKALAYA_REFLEXION`, quand
elle porte le chemin d'un `.so`, remplace le module gelé par celui-là — le module D155–D159 (`takalaya/code/target/dist/libtakalaya.so`),
qui lit les mêmes bases (format `.rkyv` inchangé) et a les lectures par lots du pilote à graphe (`version_neighbors`, `node_lines`,
`name_key_of_text`, `fork_version`, `version_dead_parts`). Le module n'est pas installé dans le `.venv` ; la variable permet de le mesurer
sans toucher aux chaînes qui lisent le module gelé. Exemple : `CORTEX_TAKALAYA_REFLEXION=/chemin/takalaya.so python -m pilote.code_boucle …`.
"""

from __future__ import annotations

from pathlib import Path

from code_python.analyseur import RACINE_POC

COMMIT_DE_TAKALAYA = "b25387d"
CHEMIN = RACINE_POC / "data" / "reflexion" / f"takalaya-{COMMIT_DE_TAKALAYA}" / "takalaya.so"


VARIABLE = "CORTEX_TAKALAYA_REFLEXION"


def chemin_demande() -> Path | None:
    """Le `.so` que `CORTEX_TAKALAYA_REFLEXION` désigne (voir l'en-tête), ou rien si la variable est vide ou absente."""
    import os
    chemin = os.environ.get(VARIABLE)
    return Path(chemin) if chemin else None


def charger():
    """Le module takalaya de la réflexion (voir l'en-tête) — celui de `CORTEX_TAKALAYA_REFLEXION` s'il est donné, sinon le gelé —, ou rien
    s'il n'est pas construit."""
    from code_python.vers_v3 import charger_takalaya_v3
    return charger_takalaya_v3(chemin_demande() or CHEMIN)
