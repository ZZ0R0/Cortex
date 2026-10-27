"""Le répondeur direct : répond aux questions sur le code en lisant les opérations seulement (ni l'arbre `ast`, ni les fichiers, ni modèle).

À quoi ça sert : c'est la borne du jeu de questions (PLAN-AGENT §5.3). Il lit la question en texte (anglais), la reconnaît par son gabarit,
et fait les lectures que takalaya V3 offrira : le calque par son chemin, les arêtes entrantes `appelle` (F8), les parties `paramètre#k`
(F5), les dénotations d'un calque (F2), les étendues (F7). S'il ne fait pas 100 %, les opérations ont un trou.

Exemple : « Which functions call `est_date` (defined in `poc/ingestion/dates.py`)? » → le calque est_date du fichier → ses arêtes
entrantes `appelle` → pour chaque appel, la fonction qui le contient (lambdas et compréhensions sautées) → « chemin::nom qualifié ».

Lancement : `cd poc && ../.venv/bin/python -m code_python.repondeur` (lit data/code_python/cortex-poc et data/code_python/questions.jsonl).
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from code_python.analyseur import SORTIE
from code_python.operations import Index, lire_dossier
from code_python.questions import GABARITS, LIAISONS, PREFIXES


def motif_du_gabarit(gabarit: str) -> re.Pattern:
    """Le gabarit « Which functions call `{nom}` … » → une expression régulière à groupes nommés."""
    morceaux = re.split(r"\{(\w+)\}", gabarit)
    motif = "".join(re.escape(m) if i % 2 == 0 else f"(?P<{m}>.+?)" for i, m in enumerate(morceaux))
    return re.compile("^" + motif + "$")


MOTIFS = {sorte: motif_du_gabarit(g) for sorte, g in GABARITS.items()}


class Repondeur:
    """Les réponses, lues dans l'index des opérations.

    Exemple : `Repondeur(Index(lire_dossier(d))).repondre("Which file defines the class `Ingestion`?")` → [« poc/ingestion/vers_takalaya.py »].
    """

    def __init__(self, index: Index):
        self.index = index
        self.parent: dict[int, int] = {}
        for noeud, parties in index.parties.items():
            for _, partie in parties:
                self.parent[partie] = noeud

    def lire(self, question: str) -> tuple[str, dict]:
        for sorte, motif in MOTIFS.items():
            trouve = motif.match(question)
            if trouve:
                return sorte, trouve.groupdict()
        raise ValueError(f"question non reconnue : {question}")

    def repondre(self, question: str):
        sorte, arguments = self.lire(question)
        return getattr(self, sorte)(**arguments)

    # --- les lectures ---

    def chemin(self, noeud: int) -> str:
        return self.index.attributs[self.index.fichier_de(noeud)]["chemin"]

    def qualifie(self, calque: int) -> str:
        idx = self.index
        noms = []
        while idx.types[calque] in ("fonction", "classe", "lambda", "compréhension"):
            noms.append(idx.noms_de_calque[calque])
            calque = idx.calque_de[calque]
        return ".".join(reversed(noms))

    def fonction_englobante(self, noeud: int) -> str:
        idx = self.index
        calque = idx.calque_de[noeud]
        while idx.types[calque] in ("lambda", "compréhension"):
            calque = idx.calque_de[calque]
        nom = "<module>" if idx.types[calque] == "fichier" else self.qualifie(calque)
        return f"{self.chemin(noeud)}::{nom}"

    def ligne(self, noeud: int) -> int:
        return self.index.etendues[noeud][3]

    def callers(self, nom: str, chemin: str) -> list[str]:
        fonction = self.index.calque(chemin, nom)
        return sorted({self.fonction_englobante(a) for a in self.index.entrants.get(fonction, {}).get("appelle", [])})

    def callees(self, nom: str, chemin: str) -> list[str]:
        idx = self.index
        fonction = idx.calque(chemin, nom)
        cible = f"{chemin}::{nom}"
        sortie = set()
        for noeud, type_ in idx.types.items():
            if type_ == "appel" and noeud in idx.sortants and idx.fichier_de(noeud) == idx.fichier_de(fonction) \
                    and self.fonction_englobante(noeud) == cible:
                for appelee in idx.sortants[noeud].get("appelle", []):
                    if idx.types[appelee] in ("fonction", "classe"):
                        sortie.add(f"{self.chemin(appelee)}::{self.qualifie(appelee)}")
        return sorted(sortie)

    def params(self, nom: str, chemin: str) -> list[str]:
        idx = self.index
        fonction = idx.calque(chemin, nom)
        parametres = sorted((int(r.split("#")[1]), p) for r, p in idx.parties[fonction] if r.startswith("paramètre#"))
        return [PREFIXES.get(idx.attributs[p]["sorte"], "") + idx.attributs[p]["nom"] for _, p in parametres]

    def assigned(self, variable: str, nom: str, chemin: str) -> list[int]:
        idx = self.index
        symbole = idx.denotations[idx.calque(chemin, nom)][variable]
        return sorted({self.ligne(o) for o in idx.entrants.get(symbole, {}).get("référence", [])
                       if idx.attributs[o].get("contexte") in LIAISONS})

    def readers(self, variable: str, chemin: str) -> list[str]:
        idx = self.index
        symbole = idx.denotations[idx.fichier_par_chemin(chemin)][variable]
        symboles, file = {symbole}, [symbole]
        while file:                                  # les noms importés qui le désignent, par chaînes d'imports
            for alias in idx.entrants.get(file.pop(), {}).get("importe", []):
                if idx.types[alias] == "nom_importé" and alias not in symboles:
                    symboles.add(alias)
                    file.append(alias)
        return sorted({self.fonction_englobante(o) for s in symboles for o in idx.entrants.get(s, {}).get("référence", [])
                       if idx.attributs[o].get("contexte") == "lecture"})

    def defines(self, nom: str) -> list[str]:
        idx = self.index
        return sorted({self.chemin(c) for c in idx.est_calque if idx.types[c] == "classe" and idx.noms_de_calque[c] == nom})

    def importers(self, module: str) -> list[str]:
        idx = self.index
        return sorted({self.chemin(n) for n, t in idx.types.items() if t == "nom_importé"
                       and idx.attributs[n].get("module_résolu") == module})

    def bases(self, nom: str, chemin: str) -> list[str]:
        idx = self.index
        classe = idx.calque(chemin, nom)
        texte = idx.textes[idx.fichier_de(classe)]
        bases = sorted((int(r.split("#")[1]), b) for r, b in idx.parties[classe] if r.startswith("base#"))
        return [texte[idx.etendues[b][1]:idx.etendues[b][2]].decode("utf-8") for _, b in bases]

    def defline(self, nom: str, chemin: str) -> int:
        fonction = self.index.calque(chemin, nom)
        return self.ligne(dict(self.index.parties[fonction])["nom"])


def main() -> None:
    parser = argparse.ArgumentParser(description="le répondeur direct sur les questions de code")
    parser.add_argument("--operations", type=Path, default=SORTIE / "cortex-poc")
    parser.add_argument("--questions", type=Path, default=SORTIE / "questions.jsonl")
    arguments = parser.parse_args()
    repondeur = Repondeur(Index(lire_dossier(arguments.operations)))
    questions = [json.loads(l) for l in arguments.questions.open(encoding="utf-8")]
    justes, par_sorte, fausses = 0, Counter(), []
    for q in questions:
        try:
            reponse = repondeur.repondre(q["question"])
        except Exception as erreur:          # noqa: BLE001 — une question sans réponse est comptée fausse, avec la raison
            reponse = f"erreur : {type(erreur).__name__}: {erreur}"
        juste = reponse == q["corrige"]
        justes += juste
        par_sorte[(q["sorte"], juste)] += 1
        if not juste:
            fausses.append({"id": q["id"], "question": q["question"], "corrige": q["corrige"], "reponse": reponse})
    bilan = {"questions": len(questions), "justes": justes, "taux": round(justes / len(questions), 4),
             "par_sorte": {s: f"{par_sorte[(s, True)]}/{par_sorte[(s, True)] + par_sorte[(s, False)]}" for s in GABARITS},
             "fausses": fausses}
    (arguments.questions.parent / "repondeur.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in bilan.items() if k != "fausses"}, ensure_ascii=False))
    for f in fausses[:10]:
        print(json.dumps(f, ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()
