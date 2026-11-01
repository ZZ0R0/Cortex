#!/usr/bin/env python3
"""La politique écrite qui décide sur les comptes des sorties génériques (PLAN-REFLEXION §16.8) : les trajectoires de
`intellect/interaction_trajectoires.py`, mêmes options, mêmes sorties, mais chaque `follow` d'une relation de la table exécuté par
`sorties.ExecuteurPolitique`.

    cd poc && ../.venv/bin/python pilote/politique_generique.py --jeu data/jeux/2wiki/dev.json --base data/takalaya/2wiki-contextes.rkyv \\
        --corpus data/corpus/2wiki-contextes --egalites strict --sortie data/jeux/pilote/generique-politique/dev.oracle.jsonl.gz

À quoi ça sert : le pilote sans la table imite la politique écrite. Jusqu'ici, la politique décidait de refuser (« I don't know » : deux
valeurs au même compte en tête, PLAN-INTELLECT §8.5.7 ; monde B : départage par la nature seulement) sur les comptes de la TABLE, qui
additionne plusieurs sorties et plusieurs graphies du nœud ; le pilote, lui, voit les comptes de la seule sortie qu'il suit. Exemple de
désaccord : la table rend « A (2) ; B (1) » (A écrit sous deux graphies), la sortie suivie « A (1) ; B (1) » — la politique répondait A,
le pilote voit une égalité. Ici la politique est la même fonction (importée, pas modifiée), seul l'exécuteur change : elle prend ses
décisions sur les valeurs et les comptes de la sortie générique que la conversion choisira (`sorties.chemin_de_la_valeur`).

Ce qu'elle fait : remplace l'initialisation des ouvriers de `interaction_trajectoires` (qui crée un `requetes.Executeur`) par une qui crée
un `sorties.ExecuteurPolitique`, et ajoute à chaque trajectoire les comptes de chemins de l'exécuteur pendant sa construction
(`politique_generique` : une sortie, deux sorties, aucune, égalités qui diffèrent de la table). Le résumé (`<sortie>.resume.json`) est celui
de `interaction_trajectoires`, plus ces comptes additionnés (`<sortie>.politique.json`).
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

import intellect.interaction_trajectoires as it  # noqa: E402

_construire_de_la_politique = it._construire
REPLI = {"repli": True}         # `--sans-repli` : « none » quand aucune sortie ne met la valeur de la table en tête


def _initialiser(chemin_base: str, chemin_graphies: str, chemin_titres: str | None, egalites: str = "refus", plan2: bool = False) -> None:
    """L'initialisation d'un ouvrier de `interaction_trajectoires`, avec l'exécuteur de la politique sur les comptes génériques."""
    import takalaya
    from intellect.requetes import Graphies
    from pilote.sorties import ExecuteurPolitique
    base = takalaya.Archive.open(chemin_base)
    titres = Path(chemin_titres).read_text(encoding="utf-8").splitlines() if chemin_titres else []
    it.EGALITES["mode"] = egalites
    it._TRAVAIL["ex"] = ExecuteurPolitique(base, Graphies.depuis_fichier(Path(chemin_graphies)), titres=titres,
                                           natures=egalites != "refus", chemins=plan2, generiques=plan2, repli=REPLI["repli"])


def _construire(q) -> dict:
    """La trajectoire de `interaction_trajectoires._construire`, avec les chemins pris par l'exécuteur pendant sa construction."""
    ex = it._TRAVAIL["ex"]
    ex.comptes.clear()
    t = _construire_de_la_politique(q)
    t["politique_generique"] = dict(ex.comptes)
    return t


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--sans-repli" in args:
        args.remove("--sans-repli")
        REPLI["repli"] = False
    it._initialiser = _initialiser
    it._construire = _construire
    it.main(args)
    sortie = Path(args[args.index("--sortie") + 1])
    total = Counter()
    with gzip.open(sortie, "rt", encoding="utf-8") as f:
        for ligne in f:
            t = json.loads(ligne)
            total.update(t.get("politique_generique") or {})
            for tour in t.get("tours") or []:
                total.update(tour.get("politique_generique") or {})
    chemin = Path(str(sortie).replace(".jsonl.gz", ".politique.json"))
    chemin.write_text(json.dumps(dict(sorted(total.items())), indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(dict(sorted(total.items())), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
