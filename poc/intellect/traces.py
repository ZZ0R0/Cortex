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

from cortex.transition_v3 import premiers_proches  # noqa: E402
from intellect.sans_modele import Repondeur, normaliser  # noqa: E402


def candidats_de(rep: Repondeur, lecture: dict) -> tuple[list[dict], list[dict], dict | None]:
    """Les candidats d'une lecture : l'action `matching` (élargie par `closests` si vide), les composés trouvés, le vote de la règle."""
    base = rep.base
    verbe_id = base.id(lecture["verbe"])
    role_ids = {r: base.vocabulary_id(r) for r in set(lecture["parties"]) | {lecture["attendu"]}}
    parties_ids = [(role_ids[r], base.id(m)) for r, m in lecture["parties"].items() if role_ids[r] is not None]
    attendu_id = role_ids[lecture["attendu"]]
    actions = []
    trouves = rep.composes(verbe_id, parties_ids) if attendu_id is not None else []
    actions.append({"action": "matching", "verbe": verbe_id, "parties": parties_ids, "resultats": len(trouves)})
    if not trouves and parties_ids:
        for i, (role_id, part_id) in enumerate(parties_ids):
            for proche, score in premiers_proches(base, part_id, 5):
                essai = list(parties_ids)
                essai[i] = (role_id, proche)
                trouves = rep.composes(verbe_id, essai)
                actions.append({"action": "matching_elargi", "remplace": part_id, "par": proche, "similarite": round(score, 3), "resultats": len(trouves)})
                if trouves:
                    break
            if trouves:
                break
    candidats, votes = [], Counter()
    for e in trouves:
        part = base.part(e, attendu_id) if attendu_id is not None else None
        compte = base.compound_count(e) or 1
        candidats.append({"compose": e, "rendu": base.render(e), "compte": compte,
                          "partie": None if part is None else {"id": part, "nom": base.name(part)}})
        if part is not None and not base.is_compound(part):
            votes[part] += compte
    choix = None
    if votes:
        meilleur, n = votes.most_common(1)[0]
        choix = {"id": meilleur, "nom": base.name(meilleur), "votes": n}
    return actions, candidats, choix


def tracer(rep: Repondeur, question: str, reponse_attendue: str | None = None) -> dict:
    """La trace d'une question : ses lectures (la plus probable d'abord), chacune avec son action, ses candidats et le vote de la
    règle ; le choix de la règle est celui de la PREMIÈRE lecture qui a un vote (ce que `sans_modele.py` fait) ; `juste` le compare
    à la réponse attendue ; `recuperable` dit si la bonne réponse est parmi les candidats d'une lecture quelconque."""
    base = rep.base
    trace: dict = {"question": question, "attendu": reponse_attendue, "lectures": [], "choix": None, "juste": False, "recuperable": False}
    lectures = rep.lectures(question)
    if not lectures:
        trace["raison"] = "aucun verbe connu"
        return trace
    attendu_norm = normaliser(reponse_attendue or "")
    for lecture in lectures:
        actions, candidats, choix = candidats_de(rep, lecture)
        role_ids = {r: base.vocabulary_id(r) for r in set(lecture["parties"]) | {lecture["attendu"]}}
        trace["lectures"].append({
            "verbe": {"id": base.id(lecture["verbe"]), "nom": lecture["verbe"]},
            "parties": [{"role": r, "role_id": role_ids[r], "id": base.id(m), "nom": m} for r, m in lecture["parties"].items()],
            "attendu": {"role": lecture["attendu"], "role_id": role_ids[lecture["attendu"]]}, "interrogatif": lecture.get("interrogatif"),
            "fusion": lecture.get("fusion"), "actions": actions, "candidats": candidats, "vote": choix})
        if trace["choix"] is None and choix is not None:
            trace["choix"] = choix
        if reponse_attendue and any(c["partie"] and normaliser(c["partie"]["nom"] or "") == attendu_norm for c in candidats):
            trace["recuperable"] = True
    if trace["choix"] is not None and reponse_attendue:
        trace["juste"] = normaliser(trace["choix"]["nom"] or "") == attendu_norm
    elif trace["choix"] is None:
        trace["raison"] = "aucun candidat"
    # compatibilité : la première lecture au premier niveau (l'ancien format)
    premiere = trace["lectures"][0]
    trace["lecture"] = {k: premiere[k] for k in ("verbe", "parties", "attendu", "interrogatif")}
    trace["actions"], trace["candidats"] = premiere["actions"], premiere["candidats"]
    return trace


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, required=True, help="un .jsonl de generer.py")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    rep = Repondeur(base)
    questions = [json.loads(l) for l in open(args.jeu, encoding="utf-8") if l.strip()]
    if args.limite:
        questions = questions[: args.limite]
    sortie = Path(str(args.jeu) + ".traces.jsonl")
    justes = n_candidats = recuperables = 0
    with open(sortie, "w", encoding="utf-8") as f:
        for q in questions:
            tr = tracer(rep, q["question"], q["reponse"])
            tr["compose_source"] = q.get("compose")
            justes += tr["juste"]
            recuperables += tr["recuperable"]
            n_candidats += sum(len(l["candidats"]) for l in tr["lectures"])
            f.write(json.dumps(tr, ensure_ascii=False) + "\n")
    n = len(questions)
    print(f"{n:,} traces · règle juste {justes / n:.1%} · récupérable par une lecture {recuperables / n:.1%} · "
          f"{n_candidats / n:.1f} candidats par question (toutes lectures) · {time.time() - t0:.0f} s → {sortie}")


if __name__ == "__main__":
    main()
