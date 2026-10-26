#!/usr/bin/env python3
"""Le banc de l'ingestion sur le corrigé V2 : les faits Wikidata alignés de la source `wikidata-test`, contre sa base ingérée (PLAN §8.11).

    .venv/bin/python poc/mesures/banc_wikidata.py --base poc/data/takalaya/wikidata-test.rkyv --sortie poc/data/mesures/banc_wikidata

À quoi ça sert : le banc de 2Wiki et celui de MuSiQue mesurent l'ingestion sur des paragraphes choisis par ces jeux ; celui-ci la mesure sur
des articles entiers de Wikipédia tirés au hasard dans le partage test du jeu V2 (`jeux/wikidata_source_test.py`), avec pour corrigé les faits
Wikidata que leur texte écrit (alignés par `jeux/wikidata_aligner.py`).

Exemple : le fait aligné (Theron Strinden, sibling, Earl Strinden), phrase « His younger brother Earl Strinden served in the North Dakota House
of Representatives. » → le verdict du banc de MuSiQue (`BancMusique.verdict`) : « écrit juste » si la base a `theron strinden →frere_soeur→
earl strinden` (sibling est une relation de la table de 2Wiki), sinon « écrit faux » / « non écrit » ; pour une relation hors de la table
(« located in the administrative territorial entity ») : « relié non typé » si un lien quelconque relie les deux, « non relié » sinon.

Ce qu'il fait : lit `wikidata-aligne/wikidata-test.faits.jsonl` ; ne garde que les faits du sujet (pas ceux entre tiers) qui passent le
filtre (`garde_par_filtre`, sauf `--tous`) ; pour chaque fait, une « question » au format de 2Wiki dont le contexte est le paragraphe du fait
découpé en phrases (pour que `Banc` résolve le sujet par la clé de l'article) et le triplet (titre, relation, objet) — l'objet est le libellé
Wikidata (un élément) ou la forme écrite (une date, un nombre) ; les verdicts par relation, par famille, écrits dans `<sortie>.json`,
`<sortie>.txt` et `<sortie>.faits.jsonl`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from mesures.banc_musique import FAMILLE_2WIKI, BancMusique, decouper_phrases  # noqa: E402

FAITS = RACINE_POC / "data" / "jeux" / "wikidata-aligne" / "wikidata-test.faits.jsonl"
PARAGRAPHES = RACINE_POC / "data" / "jeux" / "wikidata-aligne" / "test"


def objet_ecrit(fait: dict) -> str:
    """L'objet tel que le banc le cherche : le libellé Wikidata d'un élément (ou la forme écrite s'il n'en a pas), la forme écrite d'une
    valeur. Exemple : {objet: {qid: Q270, libelle: Warsaw}, forme: Warszawa} → « Warsaw » ; {objet: {valeur: 1971-12-22T…}, forme:
    « 22 December 1971 »} → « 22 December 1971 »."""
    if "qid" in fait["objet"]:
        return fait["objet"].get("libelle") or fait["forme"]
    return fait["forme"]


def question_du_fait(fait: dict, texte_paragraphe: str) -> tuple[dict, dict]:
    """Le fait sous la forme qu'attend `BancMusique.verdict` : (question au format de 2Wiki, sous-question à triplet).
    Exemple : (Theron Strinden, sibling, Earl Strinden) → ({question: "", context: [["Theron Strinden", [phrases…]]], evidences: [[…]]},
    {triplet: ("Theron Strinden", "sibling", "Earl Strinden"), titre_support, texte_support})."""
    triplet = (fait["titre"], fait["relation"], objet_ecrit(fait))
    question = {"question": "", "context": [[fait["titre"], decouper_phrases(texte_paragraphe)]], "evidences": [list(triplet)]}
    return question, {"triplet": triplet, "titre_support": fait["titre"], "texte_support": texte_paragraphe}


def paragraphes_des_faits(faits: list[dict]) -> dict[tuple[str, int], str]:
    """Le texte de chaque paragraphe cité par un fait, relu dans les fichiers `paragraphes-part*.jsonl.gz` du partage test."""
    import gzip

    voulus = {(f["titre"], f["paragraphe"]) for f in faits}
    sortie = {}
    for chemin in sorted(PARAGRAPHES.glob("paragraphes-part*.jsonl.gz")):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                cle = (x["titre"], x["paragraphe"])
                if cle in voulus:
                    sortie[cle] = x["texte"]
    return sortie


def mesurer(base, faits: list[dict]) -> dict:
    """Les verdicts de tous les faits, par relation et par famille ; rend {global, par_famille, par_relation, faits}."""
    banc = BancMusique(base)
    textes = paragraphes_des_faits(faits)
    par_relation: dict[str, Counter] = defaultdict(Counter)
    par_famille: dict[str, Counter] = defaultdict(Counter)
    sortie_faits = []
    for fait in faits:
        texte = textes.get((fait["titre"], fait["paragraphe"]), fait["phrase"])
        question, sq = question_du_fait(fait, texte)
        v = banc.verdict(question, sq)
        par_relation[fait["relation"]][v["verdict"]] += 1
        par_relation[fait["relation"]]["strict:" + str(v.get("strict", ""))] += 1
        par_famille[v["famille"]][v["verdict"]] += 1
        if v["verdict"] == "écrit juste" and v.get("strict") == "juste et lu":
            par_famille[v["famille"]]["juste et lu"] += 1
            par_relation[fait["relation"]]["juste et lu"] += 1
        sortie_faits.append({"titre": fait["titre"], "relation": fait["relation"], "objet": sq["triplet"][2], "verdict": v["verdict"],
                             "strict": v.get("strict", ""), "base": v.get("base", [])[:2], "phrase": fait["phrase"],
                             "famille": v["famille"]})
    return {"faits": len(faits), "par_famille": {k: dict(v) for k, v in par_famille.items()},
            "par_relation": {k: dict(v) for k, v in sorted(par_relation.items(), key=lambda x: -sum(n for c, n in x[1].items()
                                                                                                  if not c.startswith("strict:") and c != "juste et lu"))},
            "verdicts": sortie_faits}


def lisible(rapport: dict) -> str:
    """Le résumé : par famille, puis par relation (les 40 plus fréquentes), en pourcentages du nombre de faits."""
    lignes = [f"{rapport['faits']:,} faits alignés jugés"]
    for famille, c in rapport["par_famille"].items():
        n = sum(v for k, v in c.items() if k != "juste et lu")
        lignes.append(f"\n{famille} : {n:,} faits — " + ", ".join(f"{k} {100 * v / n:.1f} %" for k, v in sorted(c.items(), key=lambda x: -x[1])))
    lignes.append("")
    for relation, c in list(rapport["par_relation"].items())[:40]:
        n = sum(v for k, v in c.items() if not k.startswith("strict:") and k != "juste et lu")
        verdicts = {k: v for k, v in c.items() if not k.startswith("strict:")}
        lignes.append(f"{relation[:45]:<45} {n:>6,} : " + ", ".join(f"{k} {100 * v / n:.0f} %" for k, v in sorted(verdicts.items(), key=lambda x: -x[1])))
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--faits", type=Path, default=FAITS)
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--tous", action="store_true", help="aussi les faits que le filtre écarte")
    p.add_argument("--limite", type=int, default=None)
    a = p.parse_args(argv)
    import takalaya

    faits = [json.loads(l) for l in open(a.faits, encoding="utf-8")]
    faits = [f for f in faits if f["sorte"] == "sujet" and (a.tous or f["garde_par_filtre"])][: a.limite]
    debut = time.time()
    base = takalaya.Takalaya.load(str(a.base))
    rapport = mesurer(base, faits)
    rapport["duree_s"] = round(time.time() - debut, 1)
    a.sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(str(a.sortie) + ".faits.jsonl", "w", encoding="utf-8") as f:
        for v in rapport.pop("verdicts"):
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    Path(str(a.sortie) + ".json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    texte = lisible(rapport)
    Path(str(a.sortie) + ".txt").write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
