"""Lot 4 de PLAN-RAISONNEMENT, point 1 : le DIAGNOSTIC des tâches sans aucun vert, sur MBPP TRAIN et VALIDATION (jamais test).

À quoi ça sert. À la passe du lot 3 (MBPP test, 1 000 programmes, 90 s), 265 tâches sur 499 n'ont reçu AUCUN programme vert (un programme
est vert quand il passe les trois assertions visibles). Le départage et le refus ne jouent que sur les 234 autres. Avant d'écrire une
pièce neuve, ce module dit, sur les tâches d'entraînement et de validation qui sont dans le même cas, (1) quelle FORME a la référence
(combien d'instructions, de boucles, de conditions, récursion, fonctions d'aide, imports) et (2) ce qui manque aux listes de la recherche
(le choix de la référence qui n'est pas offert, ou offert trop bas), comme C2 / I5 l'ont fait.

Définitions, sur des cas réels.
- **Une tâche sans vert** : aucun proposé du concours du lot 3 (20 compositions d'I5, 5 appels d'I1, 10 composés de takalaya ; collecte
  `lot3/concours-mbpp-<côté>.jsonl.gz`, bases SANS les références de MBPP train pour le côté train) n'est vert, ET la recherche d'I2 à
  1 000 programmes n'a trouvé aucun vert (`c6-boucle/tour2/collecte-i2-mbpp.resultats.jsonl` pour train,
  `i2-recherche-valeurs/valeurs-mbpp-full-validation-b1000-lam4-lamo4.jsonl` pour validation). MBPP train 602 (« find the first repeated
  character in a given string ») : 0 proposé vert, recherche au budget sans vert.
- **La forme de la référence** (`forme`) : sur la fonction d'entrée, le nombre d'instructions à toute profondeur (la ligne `def` exclue),
  les boucles `for` / `while`, la profondeur de boucles imbriquées, les `if`, la récursion (la fonction s'appelle elle-même), les fonctions
  d'aide (autres `def` du code), les classes, les imports, les compréhensions. MBPP train 602 :
  `for index, c in enumerate(str1): if str1[:index + 1].count(c) > 1: return c` puis `return "None"` → 4 instructions, 1 boucle, 1 `if`.
- **Le patron** (`patron`, une seule étiquette par tâche, la première qui s'applique dans l'ordre de `PATRONS`) : « aide ou classe » (le
  code définit autre chose que la fonction d'entrée), « récursion », « une expression » (`return E`, imports permis), « suite sans
  boucle » (affectations puis `return`, aucune boucle ni condition), « conditions sans boucle », « boucle de recherche » (une boucle qui
  contient un `return` : MBPP 602), « boucle à accumulateur » (une seule boucle `for`, sans boucle dedans, des initialisations avant, un
  `return` après, sans `return` dans la boucle : `s = 0` / `for x in L: s += x * x` / `return s`), « boucles imbriquées », « while », autre.
- **Ce qui manque aux listes** (les démonstrations de C4, `connaissance/c4/demonstrations-mbpp-full-train+validation+prompt+test.jsonl`,
  dont SEULES les lignes de train et de validation sont lues) : la référence rejouée choix par choix dans les listes du tuteur ; pour chaque
  choix, le rang de l'option de la référence. Une tâche est « non décomposée » quand un choix est absent de toute liste (`raison`) ; sinon
  on relève son pire rang et le nombre de choix au-delà du rang 20.

INTERFACE :
- `taches_sans_vert(cote) -> (sans, avec, toutes)` : les identifiants des tâches sans vert, avec vert, et les tâches (dict).
- `forme(code, entree) -> dict` ; `patron(f) -> str` ; `details_de_boucle(code, entree) -> dict | None` (init, itérable, mise à jour,
  condition, retour d'une boucle à accumulateur).
- `diagnostic(cotes=("train", "validation")) -> dict` (écrit `data/raisonnement/lot4/diagnostic.json`).
- Ligne de commande : `python -m code_sachable.diagnostic_lot4` (quelques secondes ; aucune exécution de code).
"""

from __future__ import annotations

import ast
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

RAIS = RACINE_POC / "data" / "raisonnement"
SORTIE = RAIS / "lot4"
DEMOS_C4 = RACINE_POC / "data" / "connaissance" / "c4" / "demonstrations-mbpp-full-train+validation+prompt+test.jsonl"
CONCOURS = {"train": RAIS / "lot3" / "concours-mbpp-train.jsonl.gz", "validation": RAIS / "lot3" / "concours-mbpp-validation.jsonl.gz"}
RECHERCHE = {"train": RAIS / "c6-boucle" / "tour2" / "collecte-i2-mbpp.resultats.jsonl",
             "validation": RAIS / "i2-recherche-valeurs" / "valeurs-mbpp-full-validation-b1000-lam4-lamo4.jsonl"}
PATRONS = ("aide ou classe", "récursion", "une expression", "suite sans boucle", "conditions sans boucle", "boucle de recherche",
           "boucle à accumulateur", "boucles imbriquées", "while", "autre")


# ═══════════════════════════════ 1. les tâches sans vert ═══════════════════════════════

def taches_sans_vert(cote: str) -> tuple[list[str], list[str], dict]:
    """(sans vert, avec vert, {id: tâche}) du côté `cote` (« train » ou « validation » ; « test » est refusé)."""
    if cote not in ("train", "validation"):
        raise ValueError("le diagnostic ne lit que train et validation")
    from code_sachable.departage import K_DEFAUT, verts_retenus
    from code_sachable.recherche_valeurs import _taches
    toutes = {t["id"]: t for t in _taches("mbpp-full", cote, None)}
    verts = set()
    with gzip.open(CONCOURS[cote], "rt", encoding="utf-8") as f:
        for l in f:
            r = json.loads(l)
            if str(r.get("un_exemple")) in ("True", "true"):
                continue
            if verts_retenus(r, K_DEFAUT):
                verts.add(r["id"])
    for l in RECHERCHE[cote].open(encoding="utf-8"):
        r = json.loads(l)
        if r.get("resolu") or r.get("verts"):
            verts.add(r["id"])
    sans = sorted(i for i in toutes if i not in verts)
    return sans, sorted(i for i in toutes if i in verts), toutes


# ═══════════════════════════════ 2. la forme de la référence ═══════════════════════════════

def _fonction(code: str, entree: str):
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return None, None
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == entree), None)
    return arbre, f


def _profondeur_boucles(n: ast.AST, d: int = 0) -> int:
    m = d
    for c in ast.iter_child_nodes(n):
        if isinstance(c, (ast.For, ast.While)):
            m = max(m, _profondeur_boucles(c, d + 1))
        elif not isinstance(c, (ast.FunctionDef, ast.Lambda)):
            m = max(m, _profondeur_boucles(c, d))
    return m


def forme(code: str, entree: str) -> dict:
    """La forme de la référence (voir l'en-tête). `{"lisible": False}` si le code ne s'analyse pas."""
    arbre, f = _fonction(code, entree)
    if f is None:
        return {"lisible": False}
    corps = [s for s in f.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant)
                                       and isinstance(s.value.value, str))]
    instr = [n for s in corps for n in ast.walk(s) if isinstance(n, ast.stmt)]
    autres = [n for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n is not f]
    internes = [n for n in instr if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    imports = [n for n in arbre.body + instr if isinstance(n, (ast.Import, ast.ImportFrom))]
    appelle = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == entree for s in corps for n in ast.walk(s))
    sans_imports = [s for s in corps if not isinstance(s, (ast.Import, ast.ImportFrom))]
    return {"lisible": True, "instructions": len(instr),
            "for": sum(isinstance(n, ast.For) for n in instr), "while": sum(isinstance(n, ast.While) for n in instr),
            "profondeur_boucles": _profondeur_boucles(f), "if": sum(isinstance(n, ast.If) for n in instr),
            "return": sum(isinstance(n, ast.Return) for n in instr), "recursion": appelle,
            "aides": len(autres) + len(internes), "classes": sum(isinstance(n, ast.ClassDef) for n in autres + internes),
            "imports": sorted({a.name.split(".")[0] for n in imports for a in n.names} |
                              {n.module.split(".")[0] for n in imports if isinstance(n, ast.ImportFrom) and n.module}),
            "comprehensions": sum(isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))
                                  for s in corps for n in ast.walk(s)),
            "une_expression": len(sans_imports) == 1 and isinstance(sans_imports[0], ast.Return) and sans_imports[0].value is not None,
            "return_dans_boucle": any(isinstance(m, ast.Return) for n in instr if isinstance(n, (ast.For, ast.While))
                                      for m in ast.walk(n)),
            "niveau0": [type(s).__name__ for s in sans_imports]}


def patron(fm: dict) -> str:
    """L'étiquette de forme (voir l'en-tête), dans l'ordre de `PATRONS`."""
    if not fm.get("lisible"):
        return "autre"
    if fm["aides"]:
        return "aide ou classe"
    if fm["recursion"]:
        return "récursion"
    if fm["une_expression"]:
        return "une expression"
    boucles = fm["for"] + fm["while"]
    if not boucles:
        return "suite sans boucle" if not fm["if"] else "conditions sans boucle"
    if fm["while"]:
        return "while"
    if fm["profondeur_boucles"] >= 2:
        return "boucles imbriquées"
    if fm["return_dans_boucle"]:
        return "boucle de recherche"
    if fm["for"] == 1:
        return "boucle à accumulateur"
    return "autre"


def _sorte_init(e: ast.expr) -> str:
    if isinstance(e, ast.Constant):
        return "chaîne vide" if e.value == "" else ("0" if e.value == 0 else ("1" if e.value == 1 else f"constante {type(e.value).__name__}"))
    if isinstance(e, ast.List) and not e.elts:
        return "[]"
    if isinstance(e, ast.Dict) and not e.keys:
        return "{}"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and not e.args:
        return e.func.id + "()"
    if isinstance(e, ast.Subscript):
        return "élément d'un paramètre"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name):
        return f"appel {e.func.id}"
    return type(e).__name__


def _sorte_iterable(e: ast.expr, params: list[str]) -> str:
    if isinstance(e, ast.Name):
        return "paramètre" if e.id in params else "variable locale"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name):
        if e.func.id == "range":
            a = e.args
            if len(a) == 1 and isinstance(a[0], ast.Call) and isinstance(a[0].func, ast.Name) and a[0].func.id == "len":
                return "range(len(P))"
            return f"range à {len(a)} argument(s)"
        return f"{e.func.id}(…)"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute):
        return f".{e.func.attr}(…)"
    return type(e).__name__


def _sorte_maj(s: ast.stmt, accs: set) -> str | None:
    if isinstance(s, ast.AugAssign) and isinstance(s.target, ast.Name) and s.target.id in accs:
        return f"acc {type(s.op).__name__}= E"
    if isinstance(s, ast.Assign) and len(s.targets) == 1:
        c = s.targets[0]
        if isinstance(c, ast.Name) and c.id in accs:
            v = s.value
            if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in ("max", "min"):
                return f"acc = {v.func.id}(acc, E)"
            if isinstance(v, ast.BinOp):
                return f"acc = acc {type(v.op).__name__} E"
            return "acc = E"
        if isinstance(c, ast.Subscript) and isinstance(c.value, ast.Name) and c.value.id in accs:
            return "acc[k] = E"
    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Attribute) and \
            isinstance(s.value.func.value, ast.Name) and s.value.func.value.id in accs:
        return f"acc.{s.value.func.attr}(E)"
    return None


def details_de_boucle(code: str, entree: str) -> dict | None:
    """Pour une référence « boucle à accumulateur » : {init: [sortes], itérable, mises à jour: [sortes], condition: bool, retour}.
    MBPP train `def sum_square(L): s = 0 / for x in L: if x % 2: s += x * x / return s` → init ['0'], itérable « paramètre », mises à
    jour ['acc Add= E'], condition True, retour « acc »."""
    _, f = _fonction(code, entree)
    if f is None:
        return None
    params = [a.arg for a in f.args.args]
    corps = [s for s in f.body if not isinstance(s, (ast.Import, ast.ImportFrom))
             and not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    i = next((k for k, s in enumerate(corps) if isinstance(s, ast.For)), None)
    if i is None:
        return None
    avant, boucle, apres = corps[:i], corps[i], corps[i + 1:]
    accs = {t.id for s in avant if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)}
    init = [_sorte_init(s.value) for s in avant if isinstance(s, ast.Assign)]
    maj, cond = [], False
    for s in ast.walk(boucle):
        if isinstance(s, ast.If):
            cond = True
        if isinstance(s, ast.stmt) and s is not boucle:
            m = _sorte_maj(s, accs)
            if m:
                maj.append(m)
    ret = "?"
    if apres and isinstance(apres[-1], ast.Return) and apres[-1].value is not None:
        v = apres[-1].value
        if isinstance(v, ast.Name) and v.id in accs:
            ret = "acc"
        elif any(isinstance(n, ast.Name) and n.id in accs for n in ast.walk(v)):
            ret = "f(acc)"
        else:
            ret = "autre"
    return {"init": init, "accumulateurs": len(accs), "iterable": _sorte_iterable(boucle.iter, params), "mises_a_jour": maj,
            "condition": cond, "retour": ret, "instructions_apres": len(apres), "cible_tuple": isinstance(boucle.target, ast.Tuple)}


# ═══════════════════════════════ 3. ce qui manque aux listes ═══════════════════════════════

def demonstrations_c4(ids: set) -> dict:
    """{id: {ok, raison, sorte_manquante, rangs: [(sorte, rang)]}} pour les tâches `ids` (train et validation seulement : une ligne de
    test n'est jamais décodée)."""
    out = {}
    for l in DEMOS_C4.open(encoding="utf-8"):
        tete = l[:600]
        if '"cote": "train"' not in tete and '"cote": "validation"' not in tete:
            continue
        d = json.loads(l)
        if d["id"] not in ids or d.get("cote") not in ("train", "validation"):
            continue
        out[d["id"]] = {"ok": d["ok"], "raison": d.get("raison"), "sorte_manquante": d.get("sorte_manquante"),
                        "rangs": [(p["sorte"], (p["cible"] + 1) if p.get("cible") is not None and p["cible"] >= 0 else None)
                                  for p in d["pas"]]}
    return out


def cause_de_liste(d: dict | None) -> str:
    """La cause principale côté listes : « absente : <sorte> », « niveau du module », une borne, ou le pire rang par tranche."""
    if d is None:
        return "non rejouée par C4"
    if not d["ok"]:
        r = d["raison"] or "?"
        if "absente" in r:
            return f"absente de la liste : {d.get('sorte_manquante') or '?'}"
        return r
    pire = max((r for _, r in d["rangs"] if r), default=1)
    if pire <= 5:
        return "tous les choix au rang ≤ 5"
    if pire <= 20:
        return "pire choix au rang 6–20"
    return "pire choix au-delà du rang 20"


# ═══════════════════════════════ 4. le diagnostic ═══════════════════════════════

def diagnostic(cotes: tuple = ("train", "validation"), ecrire: bool = True) -> dict:
    out = {}
    for cote in cotes:
        sans, avec, toutes = taches_sans_vert(cote)
        demos = demonstrations_c4(set(sans) | set(avec))
        par_patron = Counter()
        par_patron_avec = Counter()
        par_cause = Counter()
        cause_par_patron = defaultdict(Counter)
        choix = defaultdict(list)
        instr = defaultdict(list)
        boucles = Counter()
        exemples = defaultdict(list)
        imports = Counter()
        au_dela_20 = Counter()
        for i in avec:
            t = toutes[i]
            par_patron_avec[patron(forme(t["code"], t["entree"]))] += 1
        for i in sans:
            t = toutes[i]
            fm = forme(t["code"], t["entree"])
            p = patron(fm)
            par_patron[p] += 1
            c = cause_de_liste(demos.get(i))
            par_cause[c] += 1
            cause_par_patron[p][c] += 1
            if fm.get("lisible"):
                instr[p].append(fm["instructions"])
                imports.update(fm["imports"])
            d = demos.get(i)
            if d and d["ok"]:
                choix[p].append(len(d["rangs"]))
                for s, r in d["rangs"]:
                    if r and r > 20:
                        au_dela_20[s] += 1
            if len(exemples[p]) < 4:
                exemples[p].append(i)
            if p == "boucle à accumulateur":
                b = details_de_boucle(t["code"], t["entree"])
                if b:
                    boucles[("init " + "+".join(b["init"][:2]) if b["init"] else "sans init")] += 1
                    boucles["itérable " + b["iterable"]] += 1
                    for m in set(b["mises_a_jour"]) or {"aucune mise à jour reconnue"}:
                        boucles["mise à jour " + m] += 1
                    boucles["condition" if b["condition"] else "sans condition"] += 1
                    boucles["retour " + b["retour"]] += 1

        def med(xs):
            xs = sorted(xs)
            return xs[len(xs) // 2] if xs else None

        out[cote] = {"tâches": len(toutes), "sans vert": len(sans), "avec vert": len(avec),
                     "sans vert par patron": dict(par_patron.most_common()),
                     "avec vert par patron": dict(par_patron_avec.most_common()),
                     "sans vert par cause des listes": dict(par_cause.most_common()),
                     "cause par patron": {p: dict(c.most_common()) for p, c in cause_par_patron.items()},
                     "instructions (médiane) par patron": {p: med(v) for p, v in instr.items()},
                     "choix (médiane) par patron": {p: med(v) for p, v in choix.items()},
                     "choix au-delà du rang 20, par sorte": dict(au_dela_20.most_common()),
                     "imports (tâches sans vert)": dict(imports.most_common()),
                     "boucles à accumulateur : détails": dict(boucles.most_common()),
                     "exemples par patron": dict(exemples), "ids sans vert": sans}
    if ecrire:
        SORTIE.mkdir(parents=True, exist_ok=True)
        (SORTIE / "diagnostic.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    d = diagnostic()
    for cote, x in d.items():
        print(cote, json.dumps({k: v for k, v in x.items() if k != "ids sans vert"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
