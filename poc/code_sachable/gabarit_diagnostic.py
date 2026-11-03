"""C4c, pas 3 : pourquoi le gabarit de la référence n'est pas dans les 20 premiers de sa liste (135 tâches de MBPP test sur 499).

À quoi ça sert : le **gabarit** d'une expression est l'expression aux feuilles vidées (`sorted(M, key=sum)` →
`Call(func=Name,args=Name,keywords=keyword(value=Name))`, « ⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩) ») ; son **étage** est le gabarit d'un seul
nœud, enfants en trous (`Call(func=?,args=?,keywords=keyword(value=?))`). Une référence est **exprimable à N = 20** quand chacun de ses
choix est dans les 20 premiers de sa liste ; pour une expression, il suffit que le gabarit entier y soit, ou que l'étage y soit et que
chaque enfant le soit à son tour. Ce module rejoue les 135 références dont le premier choix manquant à N = 20 est un gabarit et dit, pour
le nœud qui manque : son rang entier et d'étage, combien de fois le corpus (C2) et MBPP train l'ont vu à cette place et à toutes les
places, et si le tuteur de l'énoncé connaît l'événement (`g:` + gabarit).

Commande (depuis `poc/`) : `../.venv/bin/python -m code_sachable.gabarit_diagnostic` → `data/connaissance/c4c/gabarit-diagnostic.jsonl`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.juge_strict import DONNEES  # noqa: E402

COUVERTURE = RACINE_POC / "data" / "connaissance" / "c4b" / "couverture-enonce-mbpp-full-énoncé-corpus.jsonl"


def diagnostiquer(T, tache: dict) -> dict | None:
    """Le nœud qui manque à N = 20 pour cette référence, avec ses comptes."""
    from code_sachable.couverture import Mesureur
    M = Mesureur(T)
    M.mesurer(tache)
    noeud = None
    for st in M.structures:
        noeud = st.manque(20)
        if noeud is not None:
            break
    if noeud is None:
        return None
    G = T.G
    D = T.domaine.G if T.domaine is not None else None
    g, et, site = noeud.gabarit, noeud.etage, noeud.site

    def total(table, cle):
        return sum(t.get(cle, 0) for t in table.values()) if cle else 0

    ac = T.assoc_corpus
    ad = T.assoc_domaine
    return {"id": tache["id"], "enonce": tache["enonce"], "code": tache["code"], "site": site, "gabarit": g, "etage": et,
            "rang entier": noeud.r_entier, "rang étage": noeud.r_etage,
            "corpus à la place": G.entiers.get(site, {}).get(g, 0) if g else 0, "corpus partout": total(G.entiers, g),
            "étage corpus à la place": G.etages.get(site, {}).get(et, 0),
            "MBPP train à la place": D.entiers.get(site, {}).get(g, 0) if (D and g) else 0,
            "MBPP train partout": total(D.entiers, g) if D else 0,
            "gabarits vus à la place": len(G.entiers.get(site, {})),
            "documents énoncé (corpus)": ac.n_e.get("g:" + g, 0) if (ac and g) else 0,
            "documents énoncé (MBPP)": ad.n_e.get("g:" + g, 0) if (ad and g) else 0,
            "relèvement": round(T.releve("g:" + g), 3) if g else None, "mots": sorted(T.mots_enonce)}


def main() -> None:
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.recherche import tache_du_protocole
    from code_sachable.taches import lire
    taches = {t["id"]: tache_du_protocole(t) for t in lire("mbpp-full")}
    ids = [r["id"] for r in (json.loads(l) for l in COUVERTURE.open(encoding="utf-8"))
           if r["manque"]["20"] and r["manque"]["20"][0] == "gabarit"]
    T = tuteurs_enonce()
    DONNEES.mkdir(parents=True, exist_ok=True)
    with (DONNEES / "gabarit-diagnostic.jsonl").open("w", encoding="utf-8") as f:
        for i in ids:
            T.pour_tache(taches[i])
            d = diagnostiquer(T, taches[i])
            if d:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(len(ids))


def mesurer_repli(reglages=((0.0, 0.9), (0.1, 0.9), (0.25, 0.9), (0.5, 0.9)), cotes=("validation", "test"), nom="couverture-repli",
                  journal=print) -> dict:
    """La couverture (exprimable à N = 20 / 100, gabarit top-1 / 5 / 20, tâches dont le premier manque à N = 20 est un gabarit) du tuteur
    de l'énoncé avec le repli des gabarits sur toutes les places (`Tuteurs.repli_places` = λ), sur MBPP validation (réglage) et test."""
    from code_sachable.enonce import mesurer_couverture, tuteurs_enonce
    from code_sachable.taches import appliquer_protocole, lire
    T = tuteurs_enonce()
    bilan = {}
    for cote in cotes:
        taches = [appliquer_protocole(t, "A") for t in lire("mbpp-full")
                  if t["cote"] == cote and t.get("analysable") and t.get("reference_verte", True)]
        for lam, part in reglages:
            T.repli_places, T.part_entiers = lam, part
            T._cache.clear()
            T._releves, T._listes_relevees = {}, {}
            m = mesurer_couverture(T, taches)
            res = m.pop("_resultats")
            manque_gabarit = sum(1 for r in res if r["manque"]["20"] and r["manque"]["20"][0] == "gabarit")
            manque_instr = sum(1 for r in res if r["manque"]["20"] and r["manque"]["20"][0] == "instruction")
            ligne = {"N = 20": m["exprimable N = 20"], "N = 100": m["exprimable N = 100"], "N = ∞": m["exprimable N = ∞"],
                     "gabarit": m["rangs"]["gabarit"], "premier manque à N = 20 : gabarit": manque_gabarit,
                     "premier manque à N = 20 : instruction": manque_instr}
            bilan[f"{cote} λ={lam} part={part}"] = ligne
            journal(f"{cote} λ = {lam}, part des entiers {part} : {json.dumps(ligne, ensure_ascii=False)}")
            with (DONNEES / f"{nom}-{cote}-{lam:g}-{part:g}.jsonl").open("w", encoding="utf-8") as f:
                for x in res:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
    (DONNEES / f"{nom}.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "repli":
        mesurer_repli()
    elif len(sys.argv) > 1 and sys.argv[1] == "etages":
        mesurer_repli(reglages=((0.0, 0.7), (0.0, 0.5), (0.25, 0.7), (0.25, 0.5)), nom="couverture-etages")
    elif len(sys.argv) > 1 and sys.argv[1] == "etages-bas":
        mesurer_repli(reglages=((0.0, 0.3), (0.0, 0.1)), cotes=("validation",), nom="couverture-etages-bas")
    else:
        main()
