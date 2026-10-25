#!/usr/bin/env python3
"""Les traces du répondeur par règles : les exemples d'imitation de la politique (PLAN-INTELLECT §2.4, pièce 4).

    .venv/bin/python poc/intellect/traces.py --base poc/data/takalaya/simple.rkyv --jeu poc/data/jeux/genere/simple.jsonl

À quoi ça sert : la politique (pièce 3) apprend d'abord par imitation ce que le répondeur par règles (`sans_modele.py`) sait faire. Une
trace est le déroulé complet d'une question : la lecture (le verbe, les parties connues, le rôle attendu), l'action takalaya
(`matching`, avec ou sans élargissement par `closests`), les candidats rendus (chaque composé trouvé, son compte, sa partie au rôle
attendu), le candidat choisi, et si la réponse est juste. Là où les règles réussissent, la trace est un exemple positif ; là où elles
échouent, elle est gardée avec `juste: false` : la politique saura qu'il fallait faire autre chose (élargir, renoncer, autre lecture).

Exemple : « Who can build the dam? » → lecture `{verbe: build, parties: {patient: dam}, attendu: agent}` ; action `matching(build,
[(patient, dam)])` ; candidats `[{compose: 61, rendu: "build{agent: army, patient: dam}", compte: 5, partie: army}, {compose: 62, …
beaver, compte: 1}]` ; choix `army` ; `juste: true`.

Ce qu'il écrit : `<jeu>.traces.jsonl`, une trace par question, et un résumé (nombre de traces, taux de réussite, nombre moyen de
candidats). Toutes les notions sont données par id ET par nom : la politique travaille sur les ids (et leurs plongements), l'humain lit
les noms.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.sans_modele import Repondeur, normaliser  # noqa: E402


def tracer(rep: Repondeur, question: str, reponse_attendue: str | None = None) -> dict:
    """La trace d'une question : lecture, action, candidats, choix, verdict."""
    base = rep.base
    rq = rep.requete(question)
    trace: dict = {"question": question, "attendu": reponse_attendue, "lecture": None, "actions": [], "candidats": [], "choix": None, "juste": False}
    if rq is None:
        trace["raison"] = "aucun verbe connu"
        return trace
    verbe_id = base.id(rq["verbe"])
    role_ids = {r: base.vocabulary_id(r) for r in set(rq["parties"]) | {rq["attendu"]}}
    parties_ids = [(role_ids[r], base.id(m)) for r, m in rq["parties"].items() if role_ids[r] is not None]
    attendu_id = role_ids[rq["attendu"]]
    trace["lecture"] = {"verbe": {"id": verbe_id, "nom": rq["verbe"]},
                        "parties": [{"role": r, "role_id": role_ids[r], "id": base.id(m), "nom": m} for r, m in rq["parties"].items()],
                        "attendu": {"role": rq["attendu"], "role_id": attendu_id}, "interrogatif": rq.get("interrogatif")}
    trouves = rep.composes(verbe_id, parties_ids) if attendu_id is not None else []
    trace["actions"].append({"action": "matching", "verbe": verbe_id, "parties": parties_ids, "resultats": len(trouves)})
    if not trouves and parties_ids:
        for i, (role_id, part_id) in enumerate(parties_ids):
            for proche, score in base.closests(part_id)[:5]:
                essai = list(parties_ids)
                essai[i] = (role_id, proche)
                trouves = rep.composes(verbe_id, essai)
                trace["actions"].append({"action": "matching_elargi", "remplace": part_id, "par": proche, "similarite": round(score, 3), "resultats": len(trouves)})
                if trouves:
                    break
            if trouves:
                break
    votes: Counter[int] = Counter()
    for e in trouves:
        part = base.part(e, attendu_id) if attendu_id is not None else None
        compte = base.compound_count(e) or 1
        trace["candidats"].append({"compose": e, "rendu": base.render(e), "compte": compte,
                                   "partie": None if part is None else {"id": part, "nom": base.name(part)}})
        if part is not None and not base.is_compound(part):
            votes[part] += compte
    if votes:
        meilleur, _ = votes.most_common(1)[0]
        trace["choix"] = {"id": meilleur, "nom": base.name(meilleur), "votes": votes[meilleur]}
        if reponse_attendue is not None:
            trace["juste"] = normaliser(base.name(meilleur) or "") == normaliser(reponse_attendue)
    else:
        trace["raison"] = "aucun candidat" if not trouves else "aucun candidat au rôle attendu"
    return trace


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, required=True, help="un .jsonl de generer.py")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    base = takalaya.Takalaya.load(str(args.base))
    rep = Repondeur(base)
    questions = [json.loads(l) for l in open(args.jeu, encoding="utf-8") if l.strip()]
    if args.limite:
        questions = questions[: args.limite]
    sortie = Path(str(args.jeu) + ".traces.jsonl")
    justes = n_candidats = 0
    with open(sortie, "w", encoding="utf-8") as f:
        for q in questions:
            tr = tracer(rep, q["question"], q["reponse"])
            tr["compose_source"] = q.get("compose")
            justes += tr["juste"]
            n_candidats += len(tr["candidats"])
            f.write(json.dumps(tr, ensure_ascii=False) + "\n")
    n = len(questions)
    print(f"{n:,} traces · justes {justes / n:.1%} · {n_candidats / n:.1f} candidats par question · {time.time() - t0:.0f} s → {sortie}")


if __name__ == "__main__":
    main()
