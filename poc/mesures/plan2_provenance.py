#!/usr/bin/env python3
"""Les fiches de provenance du plan 2 (PLAN-REFLEXION §5, test de fin (c) : « provenance juste sur 100 réponses lues »).

    cd poc && ../.venv/bin/python mesures/plan2_provenance.py --nom plan2

À quoi ça sert : une réponse du modèle dit des valeurs (« Your sister is called Paulette », « It is covered by test_x (passed) »). Sa
**provenance** est l'endroit où le modèle les a lues : la ligne `<r>` qui les contient, avec son chemin de calque — le tour et l'exécuteur
d'un fait de la conversation (`[conversation › tour 6 · user]`), la base (`[2wiki]`), le calque des résultats (`[résultats pytest]`).
La provenance est juste quand chaque valeur de la phrase vient d'une ligne lue dont le chemin est le bon : le fait dit au tour 6 (pas celui
du tour 1, corrigé depuis), le réalisateur relu au tour précédent du dialogue, le verdict lu dans le calque des résultats.

Ce qu'il fait : tire 100 réponses (graine 5) dans les mesures du modèle — 30 tours finals des conversations de 20 tours, 20 autres tours de
ces conversations, 25 seconds tours des dialogues, 25 questions à deux calques —, écrit pour chacune la question, la phrase, les lignes lues
qui portent ses valeurs (avec leur chemin), la provenance attendue, un premier verdict calculé ; la colonne `jugement` est remplie à la
main. Sortie : `poc/mesures/plan2.provenance.jugements.tsv`.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER_MESURES = RACINE_POC / "data" / "mesures"
SORTIE = RACINE_POC / "mesures" / "plan2.provenance.jugements.tsv"
COLONNES = ("n", "sorte", "question", "phrase", "lignes lues", "provenance attendue", "verdict calculé", "jugement", "note")


def lire(chemin: Path) -> list[dict]:
    return [json.loads(x) for x in open(chemin, encoding="utf-8")] if chemin.exists() else []


def lignes_qui_portent(phrase: str, appels: list) -> list[str]:
    """Les morceaux des résultats lus (séparés par « ; ») dont le nom affiché est dans la phrase, chacun avec sa requête."""
    sortie = []
    for q, r in appels:
        for morceau in r.split(" ; "):
            noms = re.findall(r"\] ([^\[\];]+?)(?: \(\d+\)| person| country| place| organization| award| work|$| ·)", morceau)
            valeurs = [v.split(" = ", 1)[-1].strip() for v in noms] + re.findall(r"= (.+)$", morceau)
            if any(v and len(v) > 2 and v in phrase for v in valeurs) or re.search(r": (réussi|échoué|sauté|erreur) \(", morceau):
                sortie.append(f"{q} → {morceau.strip()}")
    return sortie


def fiche_finale(l: dict) -> tuple[str, str]:
    attendu = l.get("provenance_attendue") or {}
    voulu = f"[conversation › tour {attendu.get('tour')} · user]"
    ok = l.get("relu") and l.get("provenance_juste") and l.get("exact")
    return voulu + " (puis [2wiki] pour le réalisateur d'un film)", "juste" if ok else "à lire"


def fiche_dialogue(l: dict, tour: int) -> tuple[str, str]:
    voulu = f"[conversation › tour {tour - 1} · follow] (le sujet relu), puis [2wiki]"
    rappel = next((r for q, r in l["appels"] if q.startswith("recall")), "")
    ok = f"[conversation › tour {tour - 1} · follow]" in rappel.split(" ; ")[0] if rappel else False
    return voulu, "juste" if ok and l.get("exact") else "à lire"


def fiche_code(l: dict) -> tuple[str, str]:
    voulu = "tests : [poc › tests › …] (callers) ; verdicts : [résultats pytest] (facts)"
    lus = " ".join(r for q, r in l["appels"] if q.startswith("facts"))
    ok = l.get("exact") and all(f"::{t} : " in lus for t, _ in l["attendu"])
    return voulu, "juste" if ok else "à lire"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--nom", default="plan2")
    p.add_argument("--graine", type=int, default=5)
    p.add_argument("--sortie", type=Path, default=SORTIE)
    args = p.parse_args(argv)
    h = random.Random(args.graine)
    conv = lire(DOSSIER_MESURES / f"interaction.{args.nom}.conversations.jsonl")
    dial = lire(DOSSIER_MESURES / f"interaction.{args.nom}.dialogues.jsonl")
    code = lire(DOSSIER_MESURES / f"interaction.{args.nom}.code.jsonl")
    finals = [l for l in conv if l["sorte"] == "final"]
    autres = [l for l in conv if l["sorte"] in ("dialogue2", "simple") and not l.get("refus")]
    choix = [("final", l) for l in h.sample(finals, min(30, len(finals)))]
    choix += [("conversation:" + l["sorte"], l) for l in h.sample(autres, min(20, len(autres)))]
    choix += [("dialogue2", l) for l in h.sample([l for l in dial if not l.get("refus")], min(25, len(dial)))]
    code = [l for l in code if l["famille"] in ("couvre", "verdicts")]      # les questions à deux calques seulement
    choix += [("code", l) for l in h.sample(code, min(25, len(code)))]
    lignes = ["\t".join(COLONNES)]
    for n, (sorte, l) in enumerate(choix, 1):
        if sorte == "final":
            voulu, verdict = fiche_finale(l)
            question, appels = l["question"], l["appels"]
        elif sorte == "dialogue2":
            voulu, verdict = fiche_dialogue(l, 2)
            question, appels = l["question_tour2"], l["appels"]
        elif sorte == "conversation:dialogue2":
            voulu, verdict = fiche_dialogue(l, l["tour"])
            question, appels = l["question"], l["appels"]
        elif sorte == "code":
            voulu, verdict = fiche_code(l)
            question, appels = l["question"], l["appels"]
        else:
            voulu, verdict = "[2wiki] (les valeurs lues par follow dans la base)", "juste" if l.get("exact") else "à lire"
            question, appels = l["question"], l["appels"]
        lus = " | ".join(lignes_qui_portent(l["phrase"], appels)) or "(aucune ligne lue ne porte une valeur de la phrase)"
        champs = [str(n), sorte, question, l["phrase"], lus, voulu, verdict, "", ""]
        lignes.append("\t".join(c.replace("\t", " ").replace("\n", " ") for c in champs))
    args.sortie.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"{len(choix)} fiches → {args.sortie}")


if __name__ == "__main__":
    main()
