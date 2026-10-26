#!/usr/bin/env python3
"""L'avant-goût du jeu V2 (PLAN-INTELLECT §8.11, étape 6) : 20 000 articles du partage test, en source `wikidata-test` de l'ingestion.

    .venv/bin/python poc/jeux/wikidata_source_test.py --articles 20000

À quoi ça sert : mesurer la chaîne d'ingestion actuelle (analyse spaCy, lecteurs, `vers_takalaya.py`) sur des articles entiers de Wikipédia
qu'elle n'a jamais vus, avec pour corrigé les faits Wikidata alignés de ces articles. Le banc (`mesures/banc_wikidata.py`) juge ensuite
chaque fait aligné contre la base ingérée.

Exemple : un article du partage test, « Theron Strinden » (Q7783291), avec 9 faits alignés (date of birth « May 26, 1919 », country of
citizenship « American », occupation « politician », sibling « Earl Strinden »…) → une ligne de `data/corpus/wikidata-test.txt` (le texte
de l'article tel que dans `wikipedia.txt`), une ligne de `wikidata-test.titres.txt`, et ses 9 faits dans
`data/jeux/wikidata-aligne/wikidata-test.faits.jsonl`.

Ce qu'il fait : lit les faits alignés du partage test (`wikidata-aligne/test/faits-part*.jsonl.gz`), classe les articles qui en ont par le
hachage de leur titre (un tirage stable), garde les `--articles` premiers, relit leurs textes dans `wikipedia.txt` (par leur rang, pris dans
`extrait/titres_qid.tsv`) et écrit les trois fichiers, dans l'ordre du corpus. Ne touche à rien d'autre : la source s'ingère ensuite par
`vers_takalaya.py --source wikidata-test` (le corpus déjà écrit n'est pas réexporté).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from jeux.wikidata_aligner import CORPUS, EXTRAIT, SORTIE  # noqa: E402

CORPUS_TEST = RACINE_POC / "data" / "corpus" / "wikidata-test.txt"
TITRES_TEST = RACINE_POC / "data" / "corpus" / "wikidata-test.titres.txt"
FAITS_TEST = SORTIE / "wikidata-test.faits.jsonl"


def cle_de_tirage(titre: str) -> int:
    """L'ordre stable du tirage : le hachage blake2b du titre, avec un sel différent de celui du partage (sinon le tirage serait corrélé au
    partage lui-même). Exemple : « Theron Strinden » → un entier de 64 bits, toujours le même."""
    return int(hashlib.blake2b(("tirage:" + titre).encode("utf-8"), digest_size=8).hexdigest(), 16)


def choisir_articles(faits_par_titre: dict[str, list[dict]], nombre: int) -> list[str]:
    """Les `nombre` titres de plus petite clé de tirage. Exemple : ({"B": […], "A": […]}, 1) → le titre dont la clé est la plus petite."""
    return sorted(faits_par_titre, key=cle_de_tirage)[:nombre]


def construire(nombre: int = 20000, sortie: Path = SORTIE, corpus: Path = CORPUS, extrait: Path = EXTRAIT) -> dict:
    """Écrit le corpus, les titres et les faits de la source `wikidata-test` ; rend les comptes."""
    faits_par_titre: dict[str, list[dict]] = defaultdict(list)
    for chemin in sorted((sortie / "test").glob("faits-part*.jsonl.gz")):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                faits_par_titre[x["titre"]].append(x)
    choisis = set(choisir_articles(faits_par_titre, nombre))
    rangs = {}
    with open(extrait / "titres_qid.tsv", encoding="utf-8") as f:
        for ligne in f:
            rang, titre, _, _ = ligne.rstrip("\n").split("\t")
            if titre in choisis and titre not in rangs:
                rangs[titre] = int(rang)
    voulus = {r: t for t, r in rangs.items()}
    ecrits = 0
    with open(corpus, encoding="utf-8") as entree, open(CORPUS_TEST, "w", encoding="utf-8") as c, \
            open(TITRES_TEST, "w", encoding="utf-8") as t, open(FAITS_TEST, "w", encoding="utf-8") as fa:
        for rang, ligne in enumerate(entree):
            titre = voulus.get(rang)
            if titre is None:
                continue
            c.write(ligne if ligne.endswith("\n") else ligne + "\n")
            t.write(titre + "\n")
            for x in faits_par_titre[titre]:
                fa.write(json.dumps(x, ensure_ascii=False) + "\n")
            ecrits += 1
            if ecrits == len(voulus):
                break
    return {"articles_test_avec_faits": len(faits_par_titre), "articles_ecrits": ecrits,
            "faits": sum(len(faits_par_titre[t]) for t in choisis)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--articles", type=int, default=20000)
    a = p.parse_args(argv)
    print(json.dumps(construire(a.articles), ensure_ascii=False))


if __name__ == "__main__":
    main()
