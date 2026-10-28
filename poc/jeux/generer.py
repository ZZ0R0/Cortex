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

# le mot interrogatif d'un rôle masqué, la préposition qui introduit un rôle gardé, et la préposition qui reste en fin de question
# quand le rôle est masqué (« Where does the name come from? »)
INTERROGATIFS = {"agent": "Who", "patient": "What", "lieu": "Where", "moment": "When", "instrument": "What",
                 "beneficiaire": "Who", "origine": "Where", "destination": "Where"}
PREPOSITIONS = {"agent": "", "patient": "", "lieu": "in", "moment": "during", "instrument": "with", "beneficiaire": "to",
                "origine": "from", "destination": "to"}
TRAINANTES = {"instrument": "with", "beneficiaire": "to", "origine": "from", "destination": "to"}
ORDRE = ["patient", "beneficiaire", "lieu", "origine", "destination", "instrument", "moment"]


def phrase(verbe: str, parties: dict[str, str], masque: str) -> str:
    """La question en anglais, par une règle par rôle — écrite pour que spaCy la réanalyse comme le corpus.

    Exemple : `phrase("build", {"agent": "army", "patient": "dam"}, "agent")` → « Who can build the dam? » ;
    `phrase("eat", {"agent": "cat", "patient": "mouse", "lieu": "kitchen"}, "lieu")` → « Where does the cat eat the mouse? » ;
    `phrase("come", {"agent": "name", "origine": "latin"}, "origine")` → « Where does the name come from? ».
    Ce qu'elle fait : l'agent masqué → « Who can <verbe> <compléments>? » ; un autre rôle masqué → « <interrogatif> does the <agent>
    <verbe> <compléments>[ <préposition traînante>]? » : « does » force la lecture du verbe comme verbe, et la préposition qui reste
    en fin de phrase dit quel rôle manque. Les compléments gardés, chacun avec sa préposition, dans un ordre fixe.
    """
    restes = {r: m for r, m in parties.items() if r != masque}
    complements = []
    for role in ORDRE:
        if role in restes:
            complements.append(f"{PREPOSITIONS[role]} the {restes[role]}".strip())
    fin = " ".join(complements)
    if masque == "agent":
        corps = f"Who can {verbe}" + (f" {fin}" if fin else "")
    else:
        corps = f"{INTERROGATIFS[masque]} does the {restes['agent']} {verbe}" + (f" {fin}" if fin else "")
        if masque in TRAINANTES:
            corps += f" {TRAINANTES[masque]}"
    return corps + "?"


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
        if not ok or len(parties) < 2 or "agent" not in parties:
            continue  # sans agent, la question n'a pas de sujet (« Where can release the browser? ») : on ne la pose pas
        verbe = base.name(tete)
        for masque in parties:
            questions.append({
                "question": phrase(verbe, parties, masque), "reponse": parties[masque], "verbe": verbe,
                "parties": {r: m for r, m in parties.items() if r != masque}, "role_masque": masque,
                "compte": compte, "compose": node_id,
            })
    questions = sans_ambiguite(questions)
    random.Random(graine).shuffle(questions)
    return questions[:maximum] if maximum else questions


def sans_ambiguite(questions: list[dict]) -> list[dict]:
    """Une question, une réponse : quand plusieurs événements donnent la même question avec des réponses différentes, on garde la
    réponse la plus comptée, et seulement si elle est seule en tête.

    Exemple : `kill{agent: earthquake, patient: people}` ×14 et `kill{agent: bombing, patient: people}` ×2 font tous deux « Who can
    kill the people? » : on garde `earthquake` (×14) et on écarte `bombing` ; à égalité (2 et 2), la question est écartée.
    Ce qu'elle fait : regroupe par (question), trie chaque groupe par compte décroissant, garde le premier s'il n'est pas à égalité
    avec le second ; les candidats écartés sont notés dans `autres` pour mémoire.
    """
    groupes: dict[str, list[dict]] = {}
    for q in questions:
        groupes.setdefault(q["question"], []).append(q)
    gardees = []
    for groupe in groupes.values():
        groupe.sort(key=lambda q: -q["compte"])
        if len(groupe) > 1 and groupe[0]["compte"] == groupe[1]["compte"]:
            continue
        q = dict(groupe[0])
        q["autres"] = {x["reponse"]: x["compte"] for x in groupe[1:]}
        gardees.append(q)
    return gardees


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--minimum", type=int, default=3, help="compte minimal d'un événement pour en faire des questions")
    p.add_argument("--maximum", type=int, default=None, help="nombre maximal de questions (mélangées)")
    p.add_argument("--sortie", type=Path, required=True, help="le fichier .jsonl")
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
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
