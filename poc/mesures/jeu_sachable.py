#!/usr/bin/env python3
"""Le jeu « sachable » : les questions dont tous les faits de preuve sont en base, justes, et lus sans ambiguïté.

    .venv/bin/python poc/mesures/jeu_sachable.py --jeu poc/data/jeux/2wiki/dev.json \\
        --faits poc/data/mesures/banc_extracteur.canonique3.faits.jsonl --sortie poc/data/jeux/2wiki/dev

À quoi ça sert : n'évaluer et n'entraîner le marcheur que sur ce qu'il peut savoir (décision de l'utilisateur, 26 octobre 2026). Une
question est **atteignable par logique simple** si chacun de ses faits de preuve a, au banc de l'extracteur, le verdict « écrit juste »
ET le verdict strict « juste et lu » (la valeur la plus comptée est la bonne : suivre les faits donne la réponse sans choix) ; elle est
**sachable au sens souple** si chaque fait est « écrit juste » (la bonne valeur est en base, peut-être à égalité avec une fausse).
Exemple : sur le dev de 2Wiki et la base canonique du 26 octobre, 6 557 questions strictes et 9 108 souples sur 12 576.

Ce qu'il fait : lit les verdicts fait par fait (`banc_extracteur.py --faits`, une ligne par fait, champ `q` = rang de la question dans le
jeu), les regroupe par question, et écrit `<sortie>.sachable.json` (strict) et `<sortie>.sachable-souple.json`, plus les comptes par type
de question sur la sortie standard. Une question sans fait de preuve n'est pas retenue.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def verdicts_par_question(chemin_faits: Path) -> dict[int, list[dict]]:
    """Les verdicts du banc regroupés par question (champ `q`)."""
    par_question: dict[int, list[dict]] = defaultdict(list)
    with open(chemin_faits, encoding="utf-8") as f:
        for ligne in f:
            fait = json.loads(ligne)
            par_question[fait["q"]].append(fait)
    return par_question


def classer(faits: list[dict]) -> str:
    """« strict », « souple » ou « non » pour une question, d'après les verdicts de ses faits.

    Exemple : deux faits « écrit juste », l'un « juste et lu », l'autre « juste ambigu » → « souple ».
    """
    if not faits or any(f["verdict"] != "écrit juste" for f in faits):
        return "non"
    return "strict" if all(f.get("strict") == "juste et lu" for f in faits) else "souple"


def filtrer(questions: list[dict], par_question: dict[int, list[dict]]) -> tuple[list[dict], list[dict], dict]:
    """Les questions strictes, les souples (strictes comprises), et les comptes par type."""
    strictes, souples = [], []
    comptes: dict[str, Counter] = defaultdict(Counter)
    for i, q in enumerate(questions):
        classe = classer(par_question.get(i, []))
        t = q.get("type", "?")
        comptes[t]["total"] += 1
        if classe != "non":
            souples.append(q)
            comptes[t]["souple"] += 1
        if classe == "strict":
            strictes.append(q)
            comptes[t]["strict"] += 1
    return strictes, souples, {t: dict(c) for t, c in comptes.items()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, required=True)
    p.add_argument("--faits", type=Path, required=True, help="le .faits.jsonl de banc_extracteur.py sur ce jeu")
    p.add_argument("--sortie", type=Path, required=True, help="préfixe : <sortie>.sachable.json et <sortie>.sachable-souple.json")
    args = p.parse_args(argv)
    questions = json.load(open(args.jeu, encoding="utf-8"))
    strictes, souples, comptes = filtrer(questions, verdicts_par_question(args.faits))
    json.dump(strictes, open(f"{args.sortie}.sachable.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(souples, open(f"{args.sortie}.sachable-souple.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{len(questions):,} questions · strictes {len(strictes):,} ({len(strictes) / max(1, len(questions)):.1%}) · "
          f"souples {len(souples):,} ({len(souples) / max(1, len(questions)):.1%})")
    for t, c in sorted(comptes.items()):
        print(f"  {t:<18} strictes {c.get('strict', 0):>6,} · souples {c.get('souple', 0):>6,} / {c['total']:,}")


if __name__ == "__main__":
    main()
