#!/usr/bin/env python3
"""Phase 5 — générer des questions à réponse connue depuis la base takalaya.

    .venv/bin/python poc/jeux/generer.py --base poc/data/takalaya/simple.rkyv --minimum 3 --sortie poc/data/jeux/genere/simple.jsonl

À quoi ça sert : le seul jeu de questions qui parle le langage de takalaya (PLAN-INTELLECT §1.1). On prend un événement lu au moins
`minimum` fois, par exemple `build{agent: army, patient: dam}` ×5, on masque une partie, et on obtient une question dont la
réponse est connue : masquer `agent` donne « Who can build the dam? » → `army`, chemin : l'événement lui-même. Il sert à vérifier
le répondeur sans modèle (phase 5), puis à entraîner l'intellect (phase 7).

Ce qu'il fait : parcourt tous les ids de la base ; garde les composés dont la tête est un verbe, lus au moins `minimum` fois, avec
au moins deux parties parmi les rôles qu'on sait mettre en phrase (agent, patient, lieu, instrument, temps, beneficiaire, origine,
destination) et sans négation ; pour chaque partie masquable, une question en anglais par une règle par rôle (le mot interrogatif
du rôle masqué, le verbe à l'infinitif après « can » pour éviter la conjugaison, les autres parties avec leur préposition) ; écrit
une ligne JSON par question : question, réponse, verbe, parties restantes, rôle masqué, compte, id du composé.

Limite connue : les questions sont en anglais mécanique (« Who can build the dam? », « Where can the cat eat the mouse? ») ; c'est
voulu : elles doivent surtout se réanalyser exactement comme le corpus.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

# le mot interrogatif d'un rôle masqué, et la préposition qui introduit un rôle gardé
INTERROGATIFS = {"agent": "Who", "patient": "What", "lieu": "Where", "temps": "When", "instrument": "With what",
                 "beneficiaire": "To whom", "origine": "From where", "destination": "To where"}
PREPOSITIONS = {"agent": "", "patient": "", "lieu": "in", "temps": "during", "instrument": "with", "beneficiaire": "to",
                "origine": "from", "destination": "to"}
ORDRE = ["patient", "beneficiaire", "lieu", "origine", "destination", "instrument", "temps"]


def phrase(verbe: str, parties: dict[str, str], masque: str) -> str:
    """La question en anglais, par une règle par rôle.

    Exemple : `phrase("build", {"agent": "army", "patient": "dam"}, "agent")` → « Who can build the dam? » ;
    `phrase("eat", {"agent": "cat", "patient": "mouse", "lieu": "kitchen"}, "lieu")` → « Where can the cat eat the mouse? ».
    Ce qu'elle fait : le mot interrogatif du rôle masqué ; « can » puis le verbe à l'infinitif ; le sujet (« the X ») s'il est gardé ;
    puis les autres parties gardées, chacune avec sa préposition, dans un ordre fixe.
    """
    restes = {r: m for r, m in parties.items() if r != masque}
    sujet = f" the {restes['agent']}" if "agent" in restes else ""
    debut = f"{INTERROGATIFS[masque]} can{sujet} {verbe}"
    complements = []
    for role in ORDRE:
        if role in restes:
            prep = PREPOSITIONS[role]
            complements.append(f"{prep} the {restes[role]}".strip())
    return (debut + (" " + " ".join(complements) if complements else "") + "?").replace("  ", " ")


def generer(base, minimum: int, maximum: int | None = None, graine: int = 0) -> list[dict]:
    """Les questions d'une base, mélangées (pour que `--maximum` ne garde pas les seuls premiers ids)."""
    verbe_nature = base.vocabulary_id("verbe")
    non, polarite = base.vocabulary_id("non"), base.vocabulary_id("polarité")
    roles_connus = {base.vocabulary_id(r): r for r in INTERROGATIFS}
    roles_connus = {k: v for k, v in roles_connus.items() if k is not None}
    questions: list[dict] = []
    for node_id in range(1, base.allocated()):
        if not base.is_compound(node_id):
            continue
        compte = base.compound_count(node_id) or 0
        if compte < minimum:
            continue
        tete = base.head(node_id)
        if tete is None or not base.has_nature(tete, verbe_nature):
            continue
        parties_brutes = base.parts(node_id)
        if any(r == polarite and p == non for r, p in parties_brutes):
            continue
        parties: dict[str, str] = {}
        ok = True
        for role_id, part_id in parties_brutes:
            role = roles_connus.get(role_id)
            if role is None or base.is_compound(part_id) or role in parties:
                ok = False
                break
            nom = base.name(part_id)
            if nom is None:
                ok = False
                break
            parties[role] = nom
        if not ok or len(parties) < 2:
            continue
        verbe = base.name(tete)
        for masque in parties:
            questions.append({
                "question": phrase(verbe, parties, masque), "reponse": parties[masque], "verbe": verbe,
                "parties": {r: m for r, m in parties.items() if r != masque}, "role_masque": masque,
                "compte": compte, "compose": node_id,
            })
    random.Random(graine).shuffle(questions)
    return questions[:maximum] if maximum else questions


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--minimum", type=int, default=3, help="compte minimal d'un événement pour en faire des questions")
    p.add_argument("--maximum", type=int, default=None, help="nombre maximal de questions (mélangées)")
    p.add_argument("--sortie", type=Path, required=True, help="le fichier .jsonl")
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    base = takalaya.Takalaya.load(str(args.base))
    questions = generer(base, args.minimum, args.maximum)
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(args.sortie, "w", encoding="utf-8") as f:
        for q in questions:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    print(f"{len(questions):,} questions (événements lus ≥ {args.minimum} fois) en {time.time() - t0:.0f} s → {args.sortie}")
    for q in questions[:8]:
        print(f"  {q['question']:<60} → {q['reponse']}   (×{q['compte']})")


if __name__ == "__main__":
    main()
