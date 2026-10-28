#!/usr/bin/env python3
"""Le banc de l'ingestion sur le corrigé V2 : les faits Wikidata alignés de la source `wikidata-test`, contre sa base ingérée (PLAN §8.12).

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

Depuis le 26 octobre 2026 au soir (PLAN §8.13, sauf `--valeurs-vraies -`) : l'objet est aussi cherché sous la forme que l'alignement a
trouvée dans le texte et sous ses alias (« footballer » pour « association football player » : le fait n'est plus « absent du paragraphe ») ;
les valeurs « fausses » qui sont d'autres valeurs vraies du sujet selon Wikidata sont comptées à part (`écrit faux · autre valeur vraie
seulement`, `juste et lu parmi les valeurs vraies`), à côté des verdicts.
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
from mesures.valeurs_vraies import BASE_WIKIDATA, ValeursVraies  # noqa: E402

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


def formes_trouvees(faits: list[dict]) -> dict[tuple[str, str], dict[int, list[str]]]:
    """Les formes sous lesquelles l'alignement a trouvé chaque objet dans l'article de chaque sujet : {(titre, pid) : {qid : [formes]}}.

    À quoi ça sert : une autre valeur vraie du sujet (défaut B, PLAN §8.13) se reconnaît aussi sous la forme que SON article écrit — Naheed
    Shabbir est « actress » (forme trouvée de Q33999 actor dans son article) ; la base écrit `naheed shabbir →identite→ pakistani television
    actress` ; pour le fait « model », cette valeur est l'autre valeur vraie « actor », reconnue par « actress » (un alias seul serait exact).
    Exemple : [{titre: "Naheed Shabbir", pid: "P106", objet: {qid: "Q33999"}, forme: "actress"}, …] → {("Naheed Shabbir", "P106"): {33999:
    ["actress"]}, …}. Tous les faits du sujet comptent, même ceux que le filtre écarte : la forme reste écrite dans l'article.
    """
    out: dict[tuple[str, str], dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for f in faits:
        if f.get("sorte") != "sujet" or "qid" not in f.get("objet", {}):
            continue
        q = int(f["objet"]["qid"][1:])
        formes = out[(f["titre"], f["pid"])][q]
        if f["forme"] not in formes:
            formes.append(f["forme"])
    return out


def noms_et_valeurs(fait: dict, valeurs, formes: dict) -> dict:
    """Les compléments du corrigé d'un fait (PLAN §8.13) : {noms_objet, exacts_objet, valeurs_vraies}, à ajouter à la sous-question.

    Exemple : (Betinho (footballer, born 1993), occupation, Q937857 « association football player », forme « footballer ») →
    {noms_objet: ["footballer"], exacts_objet: ["football player", "footballer", "player", …], valeurs_vraies: [les autres métiers de Q4711980]}.
    Ce qu'elle fait : pour un objet élément, la forme trouvée et le titre de l'article de l'objet (tolérés comme le libellé), ses alias et
    gentilés (exacts) ; pour une relation de la table du banc de 2Wiki, les autres valeurs vraies du sujet pour la même propriété
    (`ValeursVraies.valeurs_du_pid`), chacune augmentée des formes que l'article du sujet écrit pour elle (`formes_trouvees`, tolérées).
    Une valeur (date, nombre) n'a pas de compléments.
    """
    from mesures.banc_extracteur import RELATIONS_TAKALAYA
    if "qid" not in fait["objet"]:
        return {}
    q_objet = int(fait["objet"]["qid"][1:])
    noms = valeurs.noms(q_objet)
    sortie = {"noms_objet": [fait["forme"]] + [n for n in noms["tolerants"] if n != fait["objet"].get("libelle")],
              "exacts_objet": list(noms["exacts"])}
    if fait["relation"] in RELATIONS_TAKALAYA:
        autres = valeurs.valeurs_du_pid(int(fait["qid_sujet"][1:]), int(fait["pid"][1:]), sauf=q_objet)
        if autres is not None:
            du_texte = formes.get((fait["titre"], fait["pid"]), {})
            autres = [{**a, "tolerants": a["tolerants"] + [f for f in du_texte.get(a["qid"], []) if f not in a["tolerants"]]} for a in autres]
        sortie["valeurs_vraies"] = autres
    return sortie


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


CLES_VALEURS_VRAIES = ("écrit faux · autre valeur vraie seulement", "écrit faux · vraiment faux", "écrit faux · sans valeurs Wikidata",
                       "juste et lu parmi les valeurs vraies", "juste ambigu → juste et lu parmi les valeurs vraies",
                       "juste non lu → juste et lu parmi les valeurs vraies", "juste non lu → juste ambigu")


def est_un_verdict(cle: str) -> bool:
    """Une clé des comptes qui est un verdict (et pas un compte annexe : strict, valeurs vraies) — la somme de ces clés est le nombre de faits."""
    return not cle.startswith("strict:") and cle != "juste et lu" and cle not in CLES_VALEURS_VRAIES


def mesurer(base, faits: list[dict], valeurs=None, tous_les_faits: list[dict] | None = None,
            nouvelles: frozenset[str] | set[str] = frozenset()) -> dict:
    """Les verdicts de tous les faits, par relation et par famille ; rend {global, par_famille, par_relation, faits}.

    Avec `valeurs` (`valeurs_vraies.ValeursVraies`, PLAN §8.13) : l'objet est aussi cherché sous la forme que l'alignement a trouvée et sous
    ses alias (défaut A : « footballer » pour « association football player ») ; les valeurs « fausses » qui sont d'autres valeurs vraies du
    sujet sont comptées à part (défaut B : `écrit faux · autre valeur vraie seulement`, `juste et lu parmi les valeurs vraies`).
    `tous_les_faits` : les faits alignés, filtre compris, dont on lit les formes trouvées (`formes_trouvees`) ; par défaut `faits`.
    `nouvelles` : les relations inscrites par `--relations-v2` (`relations_v2.inscrire`, PLAN §8.16), jugées typées et comptées dans leur
    famille à part."""
    banc = BancMusique(base)
    textes = paragraphes_des_faits(faits)
    formes = formes_trouvees(tous_les_faits if tous_les_faits is not None else faits) if valeurs is not None else {}
    par_relation: dict[str, Counter] = defaultdict(Counter)
    par_famille: dict[str, Counter] = defaultdict(Counter)
    sortie_faits = []
    for fait in faits:
        texte = textes.get((fait["titre"], fait["paragraphe"]), fait["phrase"])
        question, sq = question_du_fait(fait, texte)
        if valeurs is not None:
            sq.update(noms_et_valeurs(fait, valeurs, formes))
        v = banc.verdict(question, sq)
        if fait["relation"] in nouvelles:
            from mesures.relations_v2 import FAMILLE_V2
            v["famille"] = FAMILLE_V2
        comptes = (par_relation[fait["relation"]], par_famille[v["famille"]])
        par_relation[fait["relation"]]["strict:" + str(v.get("strict", ""))] += 1
        for c in comptes:
            c[v["verdict"]] += 1
            if v["verdict"] == "écrit juste" and v.get("strict") == "juste et lu":
                c["juste et lu"] += 1
            if valeurs is not None and v["famille"] == FAMILLE_2WIKI:
                if v["verdict"] == "écrit faux":
                    c["écrit faux · " + v.get("faux_valeurs_vraies", "sans valeurs Wikidata")] += 1
                if v["verdict"] == "écrit juste" and v.get("strict"):
                    sv = v.get("strict_valeurs_vraies", "juste et lu parmi les valeurs vraies" if v["strict"] == "juste et lu" else v["strict"])
                    if sv == "juste et lu parmi les valeurs vraies":
                        c[sv] += 1
                    if sv != v["strict"] and v["strict"] != "juste et lu":
                        c[f"{v['strict']} → {sv}"] += 1
        sortie_faits.append({"titre": fait["titre"], "qid_sujet": fait.get("qid_sujet"), "relation": fait["relation"], "pid": fait.get("pid"),
                             "objet": sq["triplet"][2], "qid_objet": fait["objet"].get("qid"), "forme": fait.get("forme"),
                             "verdict": v["verdict"], "strict": v.get("strict", ""), "base": v.get("base", [])[:2], "phrase": fait["phrase"],
                             "famille": v["famille"],
                             **{k: v[k] for k in ("strict_valeurs_vraies", "faux_valeurs_vraies", "faux_autres_vraies", "faux_valeurs", "precision") if k in v},
                             **({"autres_valeurs_vraies": [a["tolerants"][:1] for a in sq["valeurs_vraies"]][:8]}
                                if sq.get("valeurs_vraies") else {})})
    return {"faits": len(faits), "par_famille": {k: dict(v) for k, v in par_famille.items()},
            "par_relation": {k: dict(v) for k, v in sorted(par_relation.items(), key=lambda x: -sum(n for c, n in x[1].items() if est_un_verdict(c)))},
            "verdicts": sortie_faits}


def lisible(rapport: dict) -> str:
    """Le résumé : par famille, puis par relation (les 40 plus fréquentes), en pourcentages du nombre de faits ; les comptes des valeurs
    vraies (PLAN §8.13) à part, en nombre."""
    lignes = [f"{rapport['faits']:,} faits alignés jugés"]
    for famille, c in rapport["par_famille"].items():
        n = sum(v for k, v in c.items() if est_un_verdict(k))
        lignes.append(f"\n{famille} : {n:,} faits — " + ", ".join(f"{k} {100 * v / n:.1f} %" for k, v in sorted(c.items(), key=lambda x: -x[1])
                                                              if k not in CLES_VALEURS_VRAIES))
        vv = {k: c[k] for k in CLES_VALEURS_VRAIES if c.get(k)}
        if vv:
            lignes.append("   valeurs vraies : " + ", ".join(f"{k} {v:,}" + (f" ({100 * v / n:.1f} %)" if k == "juste et lu parmi les valeurs vraies" else "")
                                                         for k, v in vv.items()))
    lignes.append("")
    for relation, c in list(rapport["par_relation"].items())[:40]:
        n = sum(v for k, v in c.items() if est_un_verdict(k))
        verdicts = {k: v for k, v in c.items() if not k.startswith("strict:") and k not in CLES_VALEURS_VRAIES}
        ligne = f"{relation[:45]:<45} {n:>6,} : " + ", ".join(f"{k} {100 * v / n:.0f} %" for k, v in sorted(verdicts.items(), key=lambda x: -x[1]))
        vv = [f"{k.replace('écrit faux · ', 'faux·')} {c[k]:,}" for k in CLES_VALEURS_VRAIES if c.get(k)]
        lignes.append(ligne + (" | " + ", ".join(vv) if vv else ""))
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--faits", type=Path, default=FAITS)
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--tous", action="store_true", help="aussi les faits que le filtre écarte")
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--valeurs-vraies", type=Path, default=BASE_WIKIDATA,
                   help="wikidata_enwiki.sqlite (PLAN §8.13 : noms de l'objet et autres valeurs vraies) ; « - » : le banc d'avant, libellé seul")
    p.add_argument("--relations-v2", action="store_true", help="juger typées les 74 relations du lecteur V2 (mesures/relations_v2.py)")
    a = p.parse_args(argv)
    import takalaya

    tous = [json.loads(l) for l in open(a.faits, encoding="utf-8")]
    faits = [f for f in tous if f["sorte"] == "sujet" and (a.tous or f["garde_par_filtre"])][: a.limite]
    valeurs = None if str(a.valeurs_vraies) == "-" else ValeursVraies(a.valeurs_vraies)
    debut = time.time()
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(a.base))
    nouvelles: set[str] = set()
    if a.relations_v2:
        from mesures.banc_extracteur import RELATIONS_TAKALAYA
        from mesures.relations_v2 import inscrire
        nouvelles = inscrire(RELATIONS_TAKALAYA)
    rapport = mesurer(base, faits, valeurs, tous, nouvelles)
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
