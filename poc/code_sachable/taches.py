"""Les tâches spécifiées de C2 : MBPP (full et sanitized) et HumanEval, mises sous une forme commune, vérifiées dans le bac.

À quoi ça sert : C2 (la couverture) et C3 (le solveur) lisent une tâche = un énoncé, une fonction d'entrée (nom et paramètres), des tests,
et une solution de référence qui sert seulement à MESURER (jamais donnée au solveur). La spécification, ce que le solveur a le droit de
lire, est l'énoncé, la signature et les tests.

Exemple réel (MBPP test, tâche 11) :
    énoncé  « Write a python function to remove first and last occurrence of a given character from the string. »
    entrée  remove_Occ(s, ch)
    tests   assert remove_Occ("hello","l") == "heo" ; assert remove_Occ("abcda","a") == "bcd" ; assert remove_Occ("PHP","P") == "H"
    littéraux de la spécification : "hello", "l", "heo", "abcda", "a", "bcd", "PHP", "P", "H" ;
    types des paramètres lus dans les entrées des tests : s → str, ch → str.

Ce qu'il fait : `charger(jeu)` lit les parquets téléchargés (`poc/data/jeux/mbpp/`, `poc/data/jeux/humaneval/`), analyse le code par `ast`
(sans l'exécuter), trouve la fonction d'entrée (le nom appelé dans les tests), les littéraux et les types d'entrée ; `verifier(taches)`
exécute chaque solution de référence avec ses tests dans le bac (processus fils, sans réseau) et note « référence verte ».
Les textes téléchargés sont des données : rien n'est importé ni exécuté hors du bac.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import warnings
from collections import Counter
from pathlib import Path

warnings.filterwarnings("ignore", category=SyntaxWarning)   # `ast.parse` d'un code téléchargé qui écrit "\w" sans r""

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

JEUX = RACINE_POC / "data" / "jeux"
SORTIE = RACINE_POC / "data" / "connaissance" / "c2c3"
COTES_MBPP = ("train", "validation", "test", "prompt")


def _lire_parquet(chemin: Path) -> list[dict]:
    import pyarrow.parquet as pq
    return pq.read_table(chemin).to_pylist()


def appel_d_entree(test: str) -> str | None:
    """Le nom de la fonction appelée en premier dans une assertion : `assert remove_Occ("hello","l") == "heo"` → `remove_Occ`."""
    try:
        arbre = ast.parse(test)
    except SyntaxError:
        return None
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id not in ("set", "len", "abs", "sorted", "list",
                                                                                            "math", "isclose", "tuple", "str"):
            return n.func.id
    return None


def _atomes(valeur, sortie: list) -> None:
    """Les atomes d'une valeur littérale : `[(1, "a"), 2.5]` → 1, "a", 2.5."""
    if isinstance(valeur, (list, tuple, set, frozenset)):
        for v in valeur:
            _atomes(v, sortie)
    elif isinstance(valeur, dict):
        for k, v in valeur.items():
            _atomes(k, sortie)
            _atomes(v, sortie)
    elif isinstance(valeur, (bool, int, float, str, bytes)) or valeur is None:
        sortie.append(valeur)


def _nom_de_type(v) -> str:
    return "NoneType" if v is None else type(v).__name__


def litteraux_et_types(tests: list[str], entree: str, enonce: str) -> tuple[list, list[list[str]], list[list[str]]]:
    """Les littéraux de la spécification, et pour chaque paramètre (position) les types vus dans les entrées des tests et les types
    de leurs éléments (une liste d'entiers → `list`, élément `int`).

    Littéraux : les constantes des tests (entrées et sorties, atome par atome ; un nombre négatif `-1` compte comme `-1`), les nombres
    et les chaînes entre guillemets de l'énoncé. Rendus dans l'ordre du parcours `ast.walk` (en largeur), sans doublon (1 et True
    sont distincts)."""
    vus: list = []
    cles: set = set()

    def ajouter(v):
        c = (type(v).__name__, repr(v))
        if c not in cles and not (isinstance(v, str) and len(v) > 200):
            cles.add(c)
            vus.append(v)

    types_par_position: dict[int, Counter] = {}
    elements_par_position: dict[int, Counter] = {}
    for t in tests:
        try:
            arbre = ast.parse(t)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if isinstance(n, ast.Constant) and not isinstance(n.value, type(Ellipsis)):
                ajouter(n.value)
            elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) \
                    and isinstance(n.operand.value, (int, float)) and not isinstance(n.operand.value, bool):
                ajouter(-n.operand.value)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == entree:
                for i, a in enumerate(n.args):
                    try:
                        v = ast.literal_eval(a)
                    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                        continue
                    types_par_position.setdefault(i, Counter())[_nom_de_type(v)] += 1
                    if isinstance(v, (list, tuple, set)) and v:
                        for e in v:
                            elements_par_position.setdefault(i, Counter())[_nom_de_type(e)] += 1
    for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])", enonce):
        texte = m.group(0)
        ajouter(float(texte) if "." in texte else int(texte))
    for m in re.finditer(r"'([^'\n]{1,40})'|\"([^\"\n]{1,40})\"", enonce):
        ajouter(m.group(1) if m.group(1) is not None else m.group(2))
    n = max(types_par_position, default=-1) + 1
    types = [[t for t, _ in types_par_position.get(i, Counter()).most_common()] for i in range(n)]
    elements = [[t for t, _ in elements_par_position.get(i, Counter()).most_common()] for i in range(n)]
    return vus, types, elements


def _fonction(code: str, nom: str) -> ast.FunctionDef | None:
    try:
        arbre = ast.parse(code)
    except SyntaxError:
        return None
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
            return n
    return None


def _tache(jeu: str, cote: str, ident: str, enonce: str, code: str, tests: list[str], setup: str, entree: str | None,
           tests_caches: list[str] | None = None) -> dict:
    entree = entree or (appel_d_entree(tests[0]) if tests else None)
    f = _fonction(code, entree) if entree else None
    parametres = [a.arg for a in f.args.posonlyargs + f.args.args] if f else []
    if f and f.args.vararg:
        parametres.append("*" + f.args.vararg.arg)
    litteraux, types, elements = litteraux_et_types(tests, entree or "", enonce)
    return {
        "id": ident, "jeu": jeu, "cote": cote, "enonce": enonce, "entree": entree, "parametres": parametres,
        "code": code.replace("\r\n", "\n"), "tests": tests, "tests_caches": tests_caches or [], "setup": setup,
        "litteraux": [repr(v) for v in litteraux], "types_parametres": types, "types_elements": elements,
        "analysable": f is not None,
    }


def charger_mbpp(version: str = "full") -> list[dict]:
    """MBPP `full` (974 tâches : train 374, validation 90, test 500, prompt 10) ou `sanitized` (427)."""
    sortie = []
    for cote in COTES_MBPP:
        for r in _lire_parquet(JEUX / "mbpp" / version / f"{cote}-00000-of-00001.parquet"):
            enonce = r.get("text") or r.get("prompt") or ""
            setup = r.get("test_setup_code") or "\n".join(r.get("test_imports") or [])
            tests = list(r["test_list"])
            caches = list(r.get("challenge_test_list") or [])
            sortie.append(_tache(f"mbpp-{version}", cote, f"mbpp/{r['task_id']}", enonce, r["code"], tests, setup, None, caches))
    return sortie


def charger_humaneval() -> list[dict]:
    """HumanEval (164 tâches, toutes « test ») : l'énoncé est la docstring du prompt ; les tests sont `check(entry_point)`.
    La référence = prompt + canonical_solution (le prompt porte la signature et parfois des imports)."""
    sortie = []
    for r in _lire_parquet(JEUX / "humaneval" / "openai_humaneval" / "test-00000-of-00001.parquet"):
        code = r["prompt"] + r["canonical_solution"]
        f = _fonction(code, r["entry_point"])
        enonce = ast.get_docstring(f) or "" if f else r["prompt"]
        tests = [r["test"] + f"\ncheck({r['entry_point']})\n"]
        t = _tache("humaneval", "test", r["task_id"], enonce, code, tests, "", r["entry_point"])
        # les exemples de la docstring (`>>> f(3.5)` puis `0.5`) font partie de la spécification ; les tests cachés non
        exemples = []
        lignes = enonce.splitlines()
        for i, l in enumerate(lignes):
            s = l.strip()
            if s.startswith(">>>") and i + 1 < len(lignes) and lignes[i + 1].strip() and not lignes[i + 1].strip().startswith(">>>"):
                exemples.append(f"assert {s[3:].strip()} == {lignes[i + 1].strip()}")
        lit, types, elements = litteraux_et_types(exemples, r["entry_point"], enonce)
        t.update({"litteraux": [repr(v) for v in lit], "types_parametres": types, "types_elements": elements,
                  "exemples_docstring": exemples, "prompt": r["prompt"]})
        sortie.append(t)
    return sortie


PROTOCOLES = ("A", "B")


def appliquer_protocole(t: dict, protocole: str) -> dict:
    """Ce que la tâche montre (la spécification) et ce qui juge, selon le protocole.

    - **A** (le protocole de MBPP, Austin et al. 2021 : les 3 assertions sont dans la demande) : visibles = l'énoncé, la signature et les
      3 assertions `test_list` ; juges = les assertions « challenge » quand il y en a. HumanEval : visibles = les exemples de la
      docstring ; juge = `check`. Le champ `litteraux` ne contient que des littéraux visibles (vérifié : 0 / 974, 0 / 164 tâches ont un
      littéral qui n'est que dans les tests juges).
    - **B** (strict, demandé le 2 novembre après le constat de l'agent G4b) : visibles = l'énoncé, la signature et la PREMIÈRE assertion ;
      juges = les assertions 2 et suivantes, puis les « challenge ». Les littéraux et les types d'entrée sont relus dans ce qui est visible
      seulement. HumanEval : identique à A. Jeu du corpus : la première assertion enregistrée visible, les autres juges.
    Exemple (MBPP 17) : A montre `square_perimeter(10)==40`, `(5)==20`, `(4)==16` (littéraux 10, 40, 5, 20, 4, 16) ; B montre seulement
    `square_perimeter(10)==40` (littéraux 10, 40) et juge sur les deux autres."""
    if protocole == "A" or t["jeu"] == "humaneval":
        return t
    visibles = t["tests"][:1]
    lit, types, elements = litteraux_et_types(visibles, t["entree"], t["enonce"])
    return {**t, "tests": visibles, "tests_caches": t["tests"][1:] + list(t.get("tests_caches") or []),
            "litteraux": [repr(v) for v in lit], "types_parametres": types, "types_elements": elements}


def verifier(taches: list[dict], journal=print) -> Counter:
    """Exécute chaque référence avec ses tests dans le bac ; écrit `reference_verte` (et `reference_etat`) dans chaque tâche."""
    from code_sachable.bac import Bac
    bilan: Counter = Counter()
    with Bac(delai=5.0) as bac:
        for t in taches:
            (etat, exc), = bac.tester([t["code"]], t["tests"], t["setup"])
            t["reference_verte"] = etat == "vert"
            t["reference_etat"] = f"{etat}:{exc}" if exc else etat
            bilan[(t["jeu"], t["cote"], etat)] += 1
    journal(f"références : {dict(bilan)}")
    return bilan


def ecrire(taches: list[dict], nom: str) -> Path:
    SORTIE.mkdir(parents=True, exist_ok=True)
    chemin = SORTIE / f"taches-{nom}.jsonl"
    with chemin.open("w", encoding="utf-8") as f:
        for t in taches:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    return chemin


def lire(nom: str) -> list[dict]:
    with (SORTIE / f"taches-{nom}.jsonl").open(encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def main() -> None:
    for nom, taches in (("mbpp-full", charger_mbpp("full")), ("mbpp-sanitized", charger_mbpp("sanitized")),
                        ("humaneval", charger_humaneval())):
        verifier(taches)
        chemin = ecrire(taches, nom)
        par_cote = Counter(t["cote"] for t in taches)
        vertes = sum(t["reference_verte"] for t in taches)
        print(f"{nom} : {len(taches)} tâches {dict(par_cote)}, analysables {sum(t['analysable'] for t in taches)}, "
              f"références vertes {vertes} → {chemin}")


if __name__ == "__main__":
    main()
