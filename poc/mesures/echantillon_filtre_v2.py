#!/usr/bin/env python3
"""Les faits du test du jeu V2 que le filtre a retirés, tirés au hasard pour être lus (mesures honnêtes, 27 octobre 2026 ; PLAN §8.17).

    .venv/bin/python poc/mesures/echantillon_filtre_v2.py --fiches poc/data/mesures/filtre_v2.fiches.jsonl     # tirer
    .venv/bin/python poc/mesures/echantillon_filtre_v2.py                                                         # compter les jugements

À quoi ça sert : le F1 du lecteur V2 sur le test (0,839, PLAN §8.16.4) est mesuré sur les seuls faits gardés par `garde_par_filtre`
(§8.12.3 : le sujet nommé ou repris dans la phrase, des mots par relation — « born » pour le lieu de naissance…). Le filtre retire un tiers
des faits alignés. S'il retire surtout du bruit d'alignement (« was born in Belgrade » alignée sur le lieu de MORT parce que Wikidata dit
Belgrade pour les deux), il a raison ; s'il retire des phrases qui disent le fait sous une forme que ses mots ne connaissent pas (« He
passed away in Belgrade »), il a retiré des cas difficiles et gonflé le score. Ce module tire N faits retirés (graine notée) parmi les 100
relations du lecteur, avec leur phrase et leur paragraphe ; chaque fiche lue reçoit un jugement dans `filtre_v2.jugements.tsv` : `dit`
(la phrase, avec son paragraphe, dit le fait), `partiel` (à moitié, par inférence), `bruit` (elle ne le dit pas : l'objet y est pour une
autre raison).
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

DOSSIER = RACINE_POC / "data" / "jeux" / "wikidata-aligne"
JUGEMENTS = RACINE_POC / "mesures" / "filtre_v2.jugements.tsv"
JUGEMENTS_ADMIS = ("dit", "partiel", "bruit")
GRAINE = 27


def faits_retires(partage: str = "test", dossier: Path = DOSSIER) -> list[dict]:
    """Les faits du partage dont `garde_par_filtre` est faux et dont la relation est l'une des 100 du lecteur V2 (renommée comme à
    l'entraînement : « founder » → « founded by »). Exemple : (Ajax the Lesser, participated in conflict, Trojan War), « He was the leader
    of the Locrian contingent during the Trojan War. », retiré."""
    from ingestion.lecteur_paragraphe import SCHEMA_V2
    renommer = dict(SCHEMA_V2.renommer)
    sortie = []
    for chemin in sorted((dossier / partage).glob("faits-part*.jsonl.gz")):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                if x.get("garde_par_filtre"):
                    continue
                r = renommer.get(x["relation"], x["relation"])
                if r in SCHEMA_V2.indice_relation and r != SCHEMA_V2.autre:
                    x["relation"] = r
                    sortie.append(x)
    return sortie


def paragraphes(cles: set, partage: str = "test", dossier: Path = DOSSIER) -> dict:
    """Le texte des paragraphes voulus, par (titre, rang du paragraphe)."""
    sortie = {}
    for chemin in sorted((dossier / partage).glob("paragraphes-part*.jsonl.gz")):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                if (x["titre"], x["paragraphe"]) in cles:
                    sortie[(x["titre"], x["paragraphe"])] = x["texte"]
    return sortie


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--partage", default="test")
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--graine", type=int, default=GRAINE)
    p.add_argument("--fiches", type=Path, default=None)
    p.add_argument("--jugements", type=Path, default=JUGEMENTS)
    a = p.parse_args(argv)
    if a.fiches:
        retires = faits_retires(a.partage)
        tires = random.Random(a.graine).sample(retires, a.n)
        textes = paragraphes({(x["titre"], x["paragraphe"]) for x in tires}, a.partage)
        with open(a.fiches, "w", encoding="utf-8") as f:
            for k, x in enumerate(tires):
                objet = x["objet"].get("libelle") or x["objet"].get("valeur")
                sujet = (x.get("sujet_tiers") or {}).get("nom") or x["titre"]     # un fait entre tiers a son propre sujet
                f.write(json.dumps({"id": f"fv-{k:03d}", "titre": x["titre"], "sujet": sujet, "relation": x["relation"], "objet": objet, "forme": x.get("forme"),
                                    "sorte": x.get("sorte"), "sujet_dans_la_phrase": x.get("sujet_dans_la_phrase"), "phrase": x["phrase"],
                                    "paragraphe": textes.get((x["titre"], x["paragraphe"]), "")}, ensure_ascii=False) + "\n")
        print(f"{len(retires):,} faits retirés par le filtre (100 relations) ; {a.n} tirés (graine {a.graine}) → {a.fiches}")
        return
    c, par_relation = Counter(), {}
    for ligne in a.jugements.read_text(encoding="utf-8").splitlines():
        if not ligne.strip() or ligne.startswith("#"):
            continue
        ident, relation, jugement = ligne.split("\t")[:3]
        if jugement not in JUGEMENTS_ADMIS:
            raise ValueError(f"{ident} : jugement « {jugement} »")
        c[jugement] += 1
        par_relation.setdefault(relation, Counter())[jugement] += 1
    n = sum(c.values())
    print(f"{n} faits retirés lus : dit {c['dit']} ({c['dit'] / n:.0%}), partiel {c['partiel']}, bruit {c['bruit']} ({c['bruit'] / n:.0%})")
    for r, x in sorted(par_relation.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"  {r:<40} " + ", ".join(f"{k} {x[k]}" for k in JUGEMENTS_ADMIS if x[k]))


if __name__ == "__main__":
    main()
