"""C2, second jeu : des fonctions courtes du corpus avec des entrées / sorties enregistrées par exécution.

À quoi ça sert : MBPP ne compte que 974 tâches ; le corpus de P2 / P3 (bibliothèque standard, paquets tiers, CommitPackFT) contient des
milliers de petites fonctions dont les tests donnent des ENTRÉES. On exécute la fonction sur ces entrées (dans le bac : processus fils,
sans réseau, borné en temps) et on enregistre les sorties : la fonction devient une tâche spécifiée comme une tâche de MBPP
(signature + assertions `assert f(entrée) == sortie`).

Exemple réel visé (doctest de la bibliothèque standard, `stdlib/colorsys.py` n'en a pas ; `stdlib/textwrap.py` non plus) : une fonction
`def f(x):` dont la docstring contient `>>> f(3)` puis `9` donne l'entrée `f(3)` ; le bac rend `9` ; la tâche a le test
`assert f(3) == 9`, et l'attendu écrit dans le doctest (`9`) sert de contrôle (accord / désaccord).

Ce qu'il fait :
1. **candidates** : les fonctions de premier niveau d'un module (pas les méthodes), corps de 15 lignes au plus (docstring, lignes vides
   et commentaires non comptés), synchrones, sans `yield`, `global`, `nonlocal`, sans décorateur, au moins un paramètre positionnel ;
2. **entrées** tirées de LEURS tests : (a) les exemples de doctest de la docstring de la fonction et de celle du module
   (`>>> f(…)`), (b) les appels `f(…)` des fichiers de test du même projet (un fichier `test_*.py` ou sous un dossier `tests/`) qui
   importent `f` ou appellent `module.f` ; seuls les appels dont tous les arguments sont des littéraux (`ast.literal_eval`) sont pris ;
   l'attendu est pris quand l'appel est dans `assert f(…) == attendu`, `assertEqual(f(…), attendu)` ou un doctest ;
3. **exécution** dans le bac : un mini-module = les imports absolus du module, ses constantes de premier niveau (affectations d'un
   littéral), les fonctions du même module que la fonction appelle (de proche en proche), puis la fonction ; chaque entrée est évaluée,
   la sortie gardée si c'est un littéral relisible (`repr` relu par `ast.literal_eval` à l'identique) ; sinon l'entrée est écartée ;
4. une fonction sans entrée gardée est écartée.
Le côté de chaque fonction est celui de son fichier (train de P3, p3-dev, p3-test, cpft-…) : la couverture ne se lit honnêtement que sur
les côtés tenus à part (les gabarits sont comptés sur le côté train).
"""

from __future__ import annotations

import ast
import doctest
import json
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

warnings.filterwarnings("ignore", category=SyntaxWarning)
SORTIE = RACINE_POC / "data" / "connaissance" / "c2c3"
BASES = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")
LIGNES_MAX = 15
ENTREES_MAX = 12                # entrées gardées par fonction


def lignes_du_corps(f: ast.FunctionDef, lignes: list[str]) -> int:
    """Les lignes du corps hors docstring, lignes vides et commentaires."""
    corps = f.body[1:] if (f.body and isinstance(f.body[0], ast.Expr) and isinstance(f.body[0].value, ast.Constant)
                           and isinstance(f.body[0].value.value, str)) else f.body
    if not corps:
        return 0
    n = 0
    for i in range(corps[0].lineno - 1, f.end_lineno):
        s = lignes[i].strip() if i < len(lignes) else ""
        if s and not s.startswith("#"):
            n += 1
    return n


def est_candidate(f: ast.AST, lignes: list[str]) -> bool:
    if not isinstance(f, ast.FunctionDef) or f.decorator_list or not (f.args.posonlyargs or f.args.args):
        return False
    if lignes_du_corps(f, lignes) > LIGNES_MAX or lignes_du_corps(f, lignes) == 0:
        return False
    for n in ast.walk(f):
        if isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await, ast.Global, ast.Nonlocal)):
            return False
        if n is not f and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return False
    return True


def module_du_chemin(chemin: str) -> str:
    """`stdlib/json/decoder.py` → `json.decoder` ; `tiers/django/utils/__init__.py` → `django.utils` ; CommitPackFT : chemin du dépôt."""
    morceaux = chemin.split("/")[1:] if chemin.split("/")[0] in ("stdlib", "tiers") else chemin.split("/")[1:]
    if not morceaux:
        return ""
    morceaux[-1] = morceaux[-1][:-3] if morceaux[-1].endswith(".py") else morceaux[-1]
    if morceaux[-1] == "__init__":
        morceaux = morceaux[:-1]
    return ".".join(morceaux)


def est_fichier_de_test(chemin: str) -> bool:
    nom = chemin.rsplit("/", 1)[-1]
    return nom.startswith("test_") or nom.endswith("_test.py") or "/tests/" in chemin or "/test/" in chemin


def _litteral(n: ast.AST):
    return ast.literal_eval(n)


def appel_litteral(c: ast.Call) -> str | None:
    """Le texte de l'appel si tous ses arguments sont des littéraux (et pas trop longs), sinon None."""
    try:
        for a in c.args:
            if isinstance(a, ast.Starred):
                return None
            _litteral(a)
        for k in c.keywords:
            if k.arg is None:
                return None
            _litteral(k.value)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None
    args = [ast.unparse(a) for a in c.args] + [f"{k.arg}={ast.unparse(k.value)}" for k in c.keywords]
    texte = ", ".join(args)
    return texte if len(texte) <= 300 else None


def entrees_de_doctest(docstring: str, nom: str) -> list[tuple[str, str | None]]:
    """Les entrées `(arguments, attendu)` d'un doctest : `>>> f(3)` puis `9` → ("3", "9")."""
    sortie = []
    try:
        exemples = doctest.DocTestParser().get_examples(docstring or "")
    except ValueError:
        return []
    for ex in exemples:
        try:
            e = ast.parse(ex.source.strip(), mode="eval").body
        except SyntaxError:
            continue
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == nom:
            args = appel_litteral(e)
            if args is None:
                continue
            attendu = ex.want.strip() or None
            if attendu is not None:
                try:
                    ast.literal_eval(attendu)
                except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                    attendu = None
            sortie.append((args, attendu))
    return sortie


def appels_dans_un_test(texte: str) -> dict[tuple[str, str], list[tuple[str, str | None]]]:
    """Les appels à des fonctions importées dans un fichier de test : {(module, nom): [(arguments, attendu ou None)]}."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return {}
    noms: dict[str, tuple[str, str]] = {}
    modules: dict[str, str] = {}
    for n in ast.walk(arbre):
        if isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                noms[a.asname or a.name] = (n.module, a.name)
                modules[a.asname or a.name] = f"{n.module}.{a.name}"      # `from pkg import mod` : mod.f(…)
        elif isinstance(n, ast.Import):
            for a in n.names:
                modules[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
    attendus: dict[int, str] = {}
    for n in ast.walk(arbre):
        paire = None
        if isinstance(n, ast.Assert) and isinstance(n.test, ast.Compare) and len(n.test.ops) == 1 and isinstance(n.test.ops[0], ast.Eq):
            paire = (n.test.left, n.test.comparators[0])
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("assertEqual", "assertEquals") \
                and len(n.args) >= 2:
            paire = (n.args[0], n.args[1])
        if paire:
            for a, b in (paire, paire[::-1]):
                if isinstance(a, ast.Call):
                    try:
                        ast.literal_eval(b)
                        attendus[id(a)] = ast.unparse(b)
                    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                        pass
    sortie: dict = defaultdict(list)
    for n in ast.walk(arbre):
        if not isinstance(n, ast.Call):
            continue
        cle = None
        if isinstance(n.func, ast.Name) and n.func.id in noms:
            cle = noms[n.func.id]
        elif isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id in modules:
            cle = (modules[n.func.value.id], n.func.attr)
        if cle is None:
            continue
        args = appel_litteral(n)
        if args is not None:
            sortie[cle].append((args, attendus.get(id(n))))
    return sortie


def mini_module(arbre: ast.Module, f: ast.FunctionDef) -> str:
    """Les imports absolus, les constantes de premier niveau et les fonctions du module que `f` appelle (de proche en proche), puis `f`."""
    fonctions = {n.name: n for n in arbre.body if isinstance(n, ast.FunctionDef)}
    voulues, pile = {f.name}, [f]
    while pile:
        g = pile.pop()
        for n in ast.walk(g):
            if isinstance(n, ast.Name) and n.id in fonctions and n.id not in voulues:
                voulues.add(n.id)
                pile.append(fonctions[n.id])
    lus = {n.id for g in voulues for n in ast.walk(fonctions.get(g, f)) if isinstance(n, ast.Name)}
    morceaux = []
    for n in arbre.body:
        if isinstance(n, ast.Import) or (isinstance(n, ast.ImportFrom) and not n.level and n.module != "__future__"):
            noms = [a for a in n.names if (a.asname or a.name.split(".")[0]) in lus]
            if noms:                                   # seulement les imports dont la fonction lit un nom
                n = ast.Import(names=noms) if isinstance(n, ast.Import) else ast.ImportFrom(module=n.module, names=noms, level=0)
                morceaux.append(ast.unparse(n))
        elif isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) for t in n.targets):
            try:
                ast.literal_eval(n.value)
                morceaux.append(ast.unparse(n))
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                pass
        elif isinstance(n, ast.FunctionDef) and n.name in voulues and n.name != f.name:
            morceaux.append(ast.unparse(n))
    morceaux.append(ast.unparse(f))
    return "\n".join(morceaux) + "\n"


def collecter(base: str, journal=print) -> list[dict]:
    """Les fonctions candidates d'une base avec leurs entrées (doctests + fichiers de test du même projet), avant exécution."""
    import takalaya as tk
    from connaissance.sources import BASES as DOSSIER_BASES
    from connaissance.successions import charger_preparation, cotes_des_fichiers
    a = tk.Archive.open(str(DOSSIER_BASES / f"code-{base}.rkyv"))
    fichiers = json.loads((DOSSIER_BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))
    cotes = cotes_des_fichiers(base, SimpleNamespace(fichiers=fichiers), charger_preparation())
    textes = {f["calque"]: a.source(f["calque"]) or "" for f in fichiers}
    appels_par_projet: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    for f in fichiers:
        if est_fichier_de_test(f["chemin"]):
            for cle, liste in appels_dans_un_test(textes[f["calque"]]).items():
                appels_par_projet[f["projet"]][cle].extend(liste)
    # les fichiers de test des paquets, sur le disque (les bases de P2 ne les ont pas ingérés) : roues extraites et site-packages
    n_disque = 0
    if base.startswith("tiers"):
        for projet in sorted({f["projet"] for f in fichiers}):
            for racine in dossiers_du_projet(projet):
                for p in sorted(racine.rglob("*.py"))[:20000]:
                    rel = p.relative_to(racine).as_posix()
                    if not est_fichier_de_test("/" + rel) or p.stat().st_size > 500_000:
                        continue
                    n_disque += 1
                    for cle, liste in appels_dans_un_test(p.read_text(encoding="utf-8", errors="replace")).items():
                        appels_par_projet[projet][cle].extend(liste)
    candidates = []
    for f in fichiers:
        texte = textes[f["calque"]]
        if est_fichier_de_test(f["chemin"]):
            continue
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        lignes = texte.splitlines()
        module = module_du_chemin(f["chemin"])
        doc_module = ast.get_docstring(arbre) or ""
        for n in arbre.body:
            if not est_candidate(n, lignes):
                continue
            entrees = entrees_de_doctest(ast.get_docstring(n) or "", n.name) + entrees_de_doctest(doc_module, n.name)
            sources = Counter({"doctest": len(entrees)})
            for (mod, nom), liste in appels_par_projet.get(f["projet"], {}).items():
                if nom == n.name and (mod == module or module.endswith("." + mod.rsplit(".", 1)[-1]) or mod.endswith(module)
                                      or mod == module.rsplit(".", 1)[0]):
                    entrees += liste
                    sources["fichier de test"] += len(liste)
            if not entrees:
                continue
            vues, uniques = set(), []
            for args, attendu in entrees:
                if args not in vues:
                    vues.add(args)
                    uniques.append((args, attendu))
            candidates.append({
                "id": f"corpus/{base}/{f['chemin']}::{n.name}", "base": base, "chemin": f["chemin"], "projet": f["projet"],
                "cote": cotes.get(f["calque"], "?"), "entree": n.name, "parametres": [x.arg for x in n.args.posonlyargs + n.args.args],
                "code": ast.unparse(n), "programme": mini_module(arbre, n), "docstring": ast.get_docstring(n) or "",
                "entrees": uniques[:ENTREES_MAX], "sources_des_entrees": dict(sources),
                "lignes": lignes_du_corps(n, lignes),
            })
    journal(f"{base} : {len(fichiers)} fichiers, {n_disque} fichiers de test lus sur le disque, {len(candidates)} fonctions courtes "
            f"avec au moins une entrée tirée de leurs tests")
    return candidates


def dossiers_du_projet(projet: str) -> list[Path]:
    """Où sont les fichiers d'un paquet tiers sur le disque : la roue extraite (`data/corpus/paquets/<projet>/<projet>`) et le dossier
    de site-packages du `.venv`."""
    from connaissance.sources import PAQUETS_TELECHARGES, SITE_PACKAGES
    sortie = []
    for p in (PAQUETS_TELECHARGES / projet / projet, SITE_PACKAGES / projet):
        if p.is_dir():
            sortie.append(p)
    return sortie


def chemins_d_import(t: dict) -> list[str]:
    """Le dossier à mettre dans `sys.path` du fils pour qu'un paquet téléchargé (non installé) s'importe : `data/corpus/paquets/<projet>`."""
    from connaissance.sources import PAQUETS_TELECHARGES
    p = PAQUETS_TELECHARGES / t["projet"]
    return [str(p)] if t["base"].startswith("tiers") and (p / t["projet"]).is_dir() else []


def executer(candidates: list[dict], journal=print) -> list[dict]:
    """Évalue chaque entrée dans le bac ; garde les paires (entrée, sortie littérale) ; contrôle l'attendu quand il est écrit."""
    from code_sachable.bac import Bac
    from code_sachable.taches import litteraux_et_types
    gardees = []
    bilan = Counter()
    bac = Bac(delai=2.0)
    try:
        for i, c in enumerate(candidates):
            if i % 100 == 99:                       # un fils neuf de temps en temps : les paquets importés s'accumulent
                bac._arreter()
            appels = [f"{c['entree']}({args})" for args, _ in c["entrees"]]
            res = bac.appels(c["programme"], appels, chemins_d_import(c), delai_programme=15.0)
            if isinstance(res, str):
                bilan[f"module : {res}"] += 1
                continue
            paires, accords, desaccords = [], 0, 0
            for (args, attendu), (etat, valeur) in zip(c["entrees"], res):
                bilan[f"entrée : {etat}"] += 1
                if etat != "valeur":
                    continue
                if attendu is not None:
                    try:
                        if ast.literal_eval(attendu) == ast.literal_eval(valeur):
                            accords += 1
                        else:
                            desaccords += 1
                            continue
                    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                        pass
                paires.append((args, valeur))
            if not paires:
                bilan["fonction écartée : aucune sortie littérale"] += 1
                continue
            tests = [f"assert {c['entree']}({a}) == {v}" for a, v in paires]
            lit, types, elements = litteraux_et_types(tests, c["entree"], c["docstring"])
            t = {k: c[k] for k in ("id", "base", "chemin", "projet", "cote", "entree", "parametres", "code", "docstring", "lignes",
                                   "sources_des_entrees")}
            prefixe = c["programme"][: len(c["programme"]) - len(c["code"]) - 1]
            t.update({"jeu": "corpus-io", "enonce": c["docstring"].split("\n\n")[0], "tests": tests, "tests_caches": [],
                      "setup": prefixe, "litteraux": [repr(v) for v in lit], "types_parametres": types, "types_elements": elements,
                      "attendus_accord": accords, "attendus_desaccord": desaccords, "analysable": True})
            gardees.append(t)
            bilan["fonction gardée"] += 1
    finally:
        bac._arreter()
    journal(f"exécution : {dict(bilan)}")
    return gardees


def main() -> None:
    t0 = time.perf_counter()
    SORTIE.mkdir(parents=True, exist_ok=True)
    toutes = []
    for base in BASES:
        toutes += collecter(base)
    gardees = executer(toutes)
    # une seule tâche par texte de fonction (la même fonction copiée dans deux projets)
    vues, uniques = set(), []
    for t in gardees:
        if t["code"] not in vues:
            vues.add(t["code"])
            uniques.append(t)
    chemin = SORTIE / "taches-corpus-io.jsonl"
    with chemin.open("w", encoding="utf-8") as f:
        for t in uniques:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    bilan = {"candidates": len(toutes), "gardées": len(gardees), "uniques": len(uniques),
             "par côté": dict(Counter(t["cote"] for t in uniques)), "par base": dict(Counter(t["base"] for t in uniques)),
             "paires par fonction": dict(sorted(Counter(min(len(t["tests"]), 5) for t in uniques).items())),
             "sources": dict(sum((Counter(t["sources_des_entrees"]) for t in uniques), Counter())),
             "attendus en accord": sum(t["attendus_accord"] for t in uniques),
             "attendus en désaccord (paire écartée)": sum(t["attendus_desaccord"] for t in uniques),
             "secondes": round(time.perf_counter() - t0)}
    (SORTIE / "taches-corpus-io.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
