"""Les 300 questions sur le code de poc/, en anglais, avec leur corrigé calculé par l'analyseur (PLAN-AGENT §5.3, §2.2).

À quoi ça sert : c'est le jeu de mesure de l'agent qui répond sur le code (scène 2 de PLAN-AGENT : « Which functions use FORME_DATE? »).
Le corrigé est calculé sur le modèle en mémoire de l'analyseur (les objets `Noeud` et les portées, pas les opérations) ; le répondeur
direct (`repondeur.py`) répond en ne lisant que les opérations : s'il fait 100 %, les opérations contiennent tout ce qu'il faut pour
répondre (la borne, comme `compose.py` l'est pour 2Wiki).

Les neuf sortes de questions, avec un exemple réel :
- callers   « Which functions call `est_date` (defined in `poc/ingestion/dates.py`)? » → [« poc/ingestion/dates.py::…», …]
- callees   « Which functions or classes of the repository does `est_date` in `poc/ingestion/dates.py` call? » → []
- params    « What are the parameters of `est_date` in `poc/ingestion/dates.py`, in order? » → [« base »]
- assigned  « On which lines is the variable `n` of the function `est_annee` in `poc/ingestion/dates.py` assigned? » → [62]
- readers   « Which functions read the module-level name `FORME_DATE` defined in `poc/ingestion/dates.py`? » → [«…::est_date»]
- defines   « Which file defines the class `Ingestion`? » → [« poc/ingestion/vers_takalaya.py »]
- importers « Which files import from the module `ingestion.dates`? » → [chemins]
- bases     « What are the base classes of `Graphe` in `poc/cortex/graph.py`? » → les bases telles qu'écrites
- defline   « On which line is the function `est_date` defined in `poc/ingestion/dates.py`? » → 162

Lancement : `cd poc && ../.venv/bin/python -m code_python.questions` (écrit data/code_python/questions.jsonl, graine 20261027).
"""

from __future__ import annotations

import argparse
import bisect
import json
import random
from collections import Counter
from pathlib import Path

from code_python.analyseur import SORTIE, Noeud, Projet

GRAINE = 20261027
GABARITS = {
    "callers": "Which functions call `{nom}` (defined in `{chemin}`)?",
    "callees": "Which functions or classes of the repository does `{nom}` in `{chemin}` call?",
    "params": "What are the parameters of `{nom}` in `{chemin}`, in order?",
    "assigned": "On which lines is the variable `{variable}` of the function `{nom}` in `{chemin}` assigned?",
    "readers": "Which functions read the module-level name `{variable}` defined in `{chemin}`?",
    "defines": "Which file defines the class `{nom}`?",
    "importers": "Which files import from the module `{module}`?",
    "bases": "What are the base classes of `{nom}` in `{chemin}`?",
    "defline": "On which line is the function `{nom}` defined in `{chemin}`?",
}
LIAISONS = {"écriture", "capture", "importation", "définition"}       # les contextes qui affectent un nom (ni del, ni annotation seule)
PREFIXES = {"étoile": "*", "double_étoile": "**"}


class Corrige:
    """Les réponses calculées sur le modèle de l'analyseur (objets `Noeud`, renvois, portées), sans passer par les opérations.

    Exemple : `Corrige(projet).callers(<calque est_date>)` → les fonctions (chemin::nom qualifié) qui contiennent un appel vers est_date.
    """

    def __init__(self, projet: Projet):
        self.projet = projet
        self.noeuds: dict[int, Noeud] = projet.noeuds
        self.entrants: dict[int, list[tuple[str, int]]] = {}
        for noeud in self.noeuds.values():
            for role, cible in noeud.renvois:
                self.entrants.setdefault(cible, []).append((role, noeud.id))
        self.appels_par_englobante: dict[str, list[int]] = {}
        for noeud in self.noeuds.values():
            if noeud.type == "appel":
                self.appels_par_englobante.setdefault(self.fonction_englobante(noeud.id), []).append(noeud.id)

    def chemin(self, noeud: int) -> str:
        return self.noeuds[self.noeuds[noeud].fichier].attributs["chemin"]

    def qualifie(self, calque: int) -> str:
        """« Classe.methode », « f.g » : les noms des calques fonction et classe, du fichier jusqu'au calque."""
        noms = []
        while self.noeuds[calque].type in ("fonction", "classe", "lambda", "compréhension"):
            noms.append(self.noeuds[calque].attributs["nom"])
            calque = self.noeuds[calque].calque
        return ".".join(reversed(noms))

    def fonction_englobante(self, noeud: int) -> str:
        """« chemin::nom qualifié » de la fonction (ou classe, ou « <module> ») où le nœud s'exécute : lambdas et compréhensions sautées."""
        calque = self.noeuds[noeud].calque
        while self.noeuds[calque].type in ("lambda", "compréhension"):
            calque = self.noeuds[calque].calque
        nom = "<module>" if self.noeuds[calque].type == "fichier" else self.qualifie(calque)
        return f"{self.chemin(noeud)}::{nom}"

    def ligne(self, noeud: int) -> int:
        analyse = self.projet.fichiers[self.chemin(noeud)]
        return bisect.bisect_right(analyse.debuts_lignes, self.noeuds[noeud].debut)

    def callers(self, fonction: int) -> list[str]:
        return sorted({self.fonction_englobante(a) for role, a in self.entrants.get(fonction, []) if role == "appelle"})

    def callees(self, fonction: int) -> list[str]:
        cible = f"{self.chemin(fonction)}::{self.qualifie(fonction)}"
        sortie = set()
        for appel in self.appels_par_englobante.get(cible, []):
            for role, appelee in self.noeuds[appel].renvois:
                if role == "appelle" and self.noeuds[appelee].type in ("fonction", "classe"):
                    sortie.add(f"{self.chemin(appelee)}::{self.qualifie(appelee)}")
        return sorted(sortie)

    def params(self, fonction: int) -> list[str]:
        parametres = sorted(((int(r.split("#")[1]), p) for r, p in self.noeuds[fonction].parties if r.startswith("paramètre#")))
        return [PREFIXES.get(self.noeuds[p].attributs["sorte"], "") + self.noeuds[p].attributs["nom"] for _, p in parametres]

    def assigned(self, variable: int) -> list[int]:
        return sorted({self.ligne(o) for role, o in self.entrants.get(variable, [])
                       if role == "référence" and self.noeuds[o].attributs.get("contexte") in LIAISONS})

    def alias_de(self, symbole: int) -> set[int]:
        """Les noms importés qui désignent ce symbole, directement ou par une chaîne d'imports (`from a import N` puis `from b import N`)."""
        trouves, file = set(), [symbole]
        while file:
            courant = file.pop()
            for role, alias in self.entrants.get(courant, []):
                if role == "importe" and self.noeuds[alias].type == "nom_importé" and alias not in trouves:
                    trouves.add(alias)
                    file.append(alias)
        return trouves

    def readers(self, variable: int) -> list[str]:
        symboles = {variable} | self.alias_de(variable)
        return sorted({self.fonction_englobante(o) for s in symboles for role, o in self.entrants.get(s, [])
                       if role == "référence" and self.noeuds[o].attributs.get("contexte") == "lecture"})

    def defines(self, nom: str) -> list[str]:
        return sorted({self.chemin(n.id) for n in self.noeuds.values() if n.type == "classe" and n.attributs["nom"] == nom})

    def importers(self, module: str) -> list[str]:
        return sorted({self.chemin(n.id) for n in self.noeuds.values()
                       if n.type == "nom_importé" and n.attributs.get("module_résolu") == module})

    def bases(self, classe: int) -> list[str]:
        analyse = self.projet.fichiers[self.chemin(classe)]
        bases = sorted(((int(r.split("#")[1]), b) for r, b in self.noeuds[classe].parties if r.startswith("base#")))
        return [analyse.texte(self.noeuds[b].debut, self.noeuds[b].fin) for _, b in bases]

    def defline(self, fonction: int) -> int:
        return self.ligne(dict(self.noeuds[fonction].parties)["nom"])


def generer(projet: Projet, nombre: int = 300, graine: int = GRAINE) -> list[dict]:
    """Tire `nombre` questions (réparties sur les neuf sortes), chacune avec son corrigé.

    Les sujets sont tirés parmi ceux qui ont une réponse non vide (une fonction appelée au moins une fois pour « callers »…), et dont le
    nom qualifié est unique dans son fichier (deux `def x` sous le même nom rendraient la question ambiguë).
    """
    corrige = Corrige(projet)
    hasard = random.Random(graine)
    noeuds = projet.noeuds
    cles = Counter((n.fichier, corrige.qualifie(n.id)) for n in noeuds.values() if n.type in ("fonction", "classe"))
    uniques = [n for n in noeuds.values() if n.type in ("fonction", "classe") and cles[(n.fichier, corrige.qualifie(n.id))] == 1
               and corrige.chemin(n.id).startswith("poc/")]
    fonctions = sorted((n.id for n in uniques if n.type == "fonction"))
    classes = sorted((n.id for n in uniques if n.type == "classe"))
    variables_locales = sorted(n.id for n in noeuds.values() if n.type == "variable" and not n.attributs.get("implicite")
                               and noeuds[n.calque].type == "fonction" and n.calque in set(fonctions))
    variables_du_fichier = sorted(n.id for n in noeuds.values() if n.type == "variable" and not n.attributs.get("implicite")
                                  and noeuds[n.calque].type == "fichier")
    noms_de_classe = sorted({noeuds[c].attributs["nom"] for c in classes})
    modules = sorted({n.attributs["module_résolu"] for n in noeuds.values() if n.type == "nom_importé" and n.attributs.get("module_résolu")})
    candidats = {
        "callers": [f for f in fonctions if corrige.callers(f)],
        "callees": [f for f in fonctions if corrige.callees(f)],
        "params": [f for f in fonctions if corrige.params(f)],
        "assigned": [v for v in variables_locales if corrige.assigned(v)],
        "readers": [v for v in variables_du_fichier if corrige.readers(v)],
        "defines": noms_de_classe,
        "importers": modules,
        "bases": [c for c in classes if corrige.bases(c)],
        "defline": fonctions,
    }
    sortes = list(GABARITS)
    parts = {s: nombre // len(sortes) + (1 if i < nombre % len(sortes) else 0) for i, s in enumerate(sortes)}
    manque = sum(max(0, parts[s] - len(candidats[s])) for s in sortes)       # une sorte à court de sujets (14 classes ont des bases)
    for s in sortes:
        parts[s] = min(parts[s], len(candidats[s]))
    while manque:
        for s in sortes:
            if manque and parts[s] < len(candidats[s]):
                parts[s] += 1
                manque -= 1
    questions = []
    for sorte in sortes:
        for sujet in hasard.sample(candidats[sorte], min(parts[sorte], len(candidats[sorte]))):
            questions.append(construire(corrige, sorte, sujet))
    for i, q in enumerate(questions, 1):
        q["id"] = f"code-{i:03d}"
        q["graine"] = graine
    return questions


def construire(corrige: Corrige, sorte: str, sujet) -> dict:
    """Une question : son texte (le gabarit rempli), ses arguments, son corrigé."""
    noeuds = corrige.noeuds
    if sorte in ("callers", "callees", "params", "defline", "bases"):
        arguments = {"nom": corrige.qualifie(sujet), "chemin": corrige.chemin(sujet)}
    elif sorte == "assigned":
        fonction = noeuds[sujet].calque
        arguments = {"variable": noeuds[sujet].attributs["nom"], "nom": corrige.qualifie(fonction), "chemin": corrige.chemin(fonction)}
    elif sorte == "readers":
        arguments = {"variable": noeuds[sujet].attributs["nom"], "chemin": corrige.chemin(sujet)}
    elif sorte == "defines":
        arguments = {"nom": sujet}
    else:
        arguments = {"module": sujet}
    reponse = getattr(corrige, sorte)(sujet)
    return {"sorte": sorte, "question": GABARITS[sorte].format(**arguments), "arguments": arguments, "corrige": reponse}


def main() -> None:
    parser = argparse.ArgumentParser(description="les 300 questions sur le code de poc/, avec leur corrigé")
    parser.add_argument("--nombre", type=int, default=300)
    parser.add_argument("--graine", type=int, default=GRAINE)
    parser.add_argument("--sortie", type=Path, default=SORTIE / "questions.jsonl")
    arguments = parser.parse_args()
    projet = Projet("cortex-poc").analyser()
    questions = generer(projet, arguments.nombre, arguments.graine)
    with arguments.sortie.open("w", encoding="utf-8") as sortie:
        for q in questions:
            sortie.write(json.dumps(q, ensure_ascii=False) + "\n")
    print(json.dumps(Counter(q["sorte"] for q in questions), ensure_ascii=False), len(questions), "questions →", arguments.sortie)
    import subprocess
    etat = {"commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=projet.racine, capture_output=True, text=True).stdout.strip(),
            "fichiers_analyses": len(projet.fichiers), "graine": arguments.graine, "questions": len(questions),
            "note": "le tirage est fixe par la graine, mais la réserve de sujets suit l'état du dépôt : régénérer sur un autre état "
                    "donne d'autres questions"}
    arguments.sortie.with_suffix(".etat.json").write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    accords, ecarts = Counter(), []
    for q in questions:
        independant = corrige_independant(q, projet.racine)
        if independant is not None:
            accords[q["sorte"]] += independant == q["corrige"]
            if independant != q["corrige"]:
                ecarts.append({"question": q["question"], "corrige": q["corrige"], "independant": independant})
    print("corrigé recalculé sans l'analyseur (ast seul) :", json.dumps(dict(accords), ensure_ascii=False), "écarts :", len(ecarts))
    for e in ecarts[:10]:
        print("  ", json.dumps(e, ensure_ascii=False)[:300])



def corrige_independant(question: dict, racine: Path) -> object | None:
    """Le corrigé recalculé sans l'analyseur, sur l'arbre `ast` des fichiers seulement, pour les sortes qui s'y prêtent (rien sinon).

    À quoi ça sert : le répondeur direct et le corrigé lisent tous deux le travail de l'analyseur (l'un les opérations, l'autre le modèle
    en mémoire) ; ce troisième calcul ne partage avec eux que le module `ast`. Sortes couvertes : params, defines, defline, bases,
    importers, assigned (cette dernière en suivant les règles de liaison à la main : sans descendre dans les fonctions, lambdas, classes
    et compréhensions internes, sauf `nonlocal` et `:=`).
    """
    import ast

    def arbre(chemin: str) -> tuple[ast.Module, str]:
        texte = (racine / chemin).read_text(encoding="utf-8")
        return ast.parse(texte), texte

    def definition(module: ast.Module, qualifie: str):
        noeud = module
        for nom in qualifie.split("."):
            noeud = next(n for n in ast.iter_child_nodes(noeud) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                         and n.name == nom)
        return noeud

    a, sorte = question["arguments"], question["sorte"]
    if sorte == "params":
        f = definition(arbre(a["chemin"])[0], a["nom"]).args
        return ([p.arg for p in f.posonlyargs + f.args] + (["*" + f.vararg.arg] if f.vararg else []) + [p.arg for p in f.kwonlyargs]
                + (["**" + f.kwarg.arg] if f.kwarg else []))
    if sorte == "defline":
        return definition(arbre(a["chemin"])[0], a["nom"]).lineno
    if sorte == "bases":
        module, texte = arbre(a["chemin"])
        return [ast.get_source_segment(texte, b) for b in definition(module, a["nom"]).bases]
    if sorte == "defines":
        fichiers = sorted(p for p in (racine / "poc").rglob("*.py") if "data" not in p.relative_to(racine / "poc").parts[:1]
                          and "__pycache__" not in p.parts)
        return sorted({str(p.relative_to(racine)) for p in fichiers
                       if any(isinstance(n, ast.ClassDef) and n.name == a["nom"] for n in ast.walk(ast.parse(p.read_bytes())))})
    if sorte == "importers":
        sortie = set()
        for p in (racine / "poc").rglob("*.py"):
            relatif = p.relative_to(racine / "poc")
            if relatif.parts[0] == "data" or "__pycache__" in p.parts:
                continue
            paquet = ".".join(relatif.parts[:-1]) if relatif.name == "__init__.py" else ".".join(relatif.parts[:-1])
            for n in ast.walk(ast.parse(p.read_bytes())):
                if isinstance(n, ast.Import) and any(alias.name == a["module"] for alias in n.names):
                    sortie.add(str(p.relative_to(racine)))
                elif isinstance(n, ast.ImportFrom):
                    base = paquet
                    for _ in range(max(0, n.level - 1)):
                        base = base.rsplit(".", 1)[0] if "." in base else ""
                    module = n.module or "" if n.level == 0 else ".".join(x for x in (base, n.module or "") if x)
                    if module == a["module"]:
                        sortie.add(str(p.relative_to(racine)))
        return sorted(sortie)
    if sorte == "assigned":
        fonction = definition(arbre(a["chemin"])[0], a["nom"])
        nom, lignes = a["variable"], set()

        def visiter(n, dans_fonction_interne: bool, nonlocal_ici: bool):
            for enfant in ast.iter_child_nodes(n):
                if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    declare = any(isinstance(x, ast.Nonlocal) and nom in x.names for x in ast.walk(enfant)
                                  if not isinstance(enfant, ast.Lambda))
                    visiter(enfant, True, declare)
                    continue
                if isinstance(enfant, ast.ClassDef):
                    continue
                compte = not dans_fonction_interne or nonlocal_ici
                if isinstance(enfant, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    for m in ast.walk(enfant):          # seuls les `:=` d'une compréhension lient dans la fonction
                        if isinstance(m, ast.NamedExpr) and m.target.id == nom and compte:
                            lignes.add(m.target.lineno)
                    visiter(enfant.generators[0].iter, dans_fonction_interne, nonlocal_ici)
                    continue
                if compte:
                    if isinstance(enfant, ast.Name) and enfant.id == nom and isinstance(enfant.ctx, ast.Store):
                        lignes.add(enfant.lineno)
                    elif isinstance(enfant, ast.ExceptHandler) and enfant.name == nom:
                        lignes.add(enfant.lineno)
                    elif isinstance(enfant, (ast.Import, ast.ImportFrom)):
                        for alias in enfant.names:
                            if (alias.asname or alias.name.split(".")[0]) == nom:
                                lignes.add(enfant.lineno)
                visiter(enfant, dans_fonction_interne, nonlocal_ici)

        for instruction in fonction.body:
            visiter(ast.Module(body=[instruction], type_ignores=[]), False, False)
        return sorted(lignes)
    return None


if __name__ == "__main__":
    main()
