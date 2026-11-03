"""Le juge par différence : un programme trouvé par le solveur est-il juste, ou ne passe-t-il les tests visibles que par hasard ?

À quoi ça sert : sous le protocole A, la plupart des tâches de MBPP test n'ont pas d'assertions « challenge » (cachées) ; un programme qui
passe les 3 assertions visibles peut être dégénéré. Cas réel (MBPP 20, `is_woodall`, tests `is_woodall(383) == True`,
`is_woodall(254) == False`, `is_woodall(200) == False`) : le solveur trouve `return x // 383`, qui rend 1, 0, 0 — égaux à True, False,
False pour Python — et qui n'a rien d'un test de nombre de Woodall.

Ce qu'il fait : il prend les appels de la fonction d'entrée écrits dans les tests visibles, fabrique des entrées voisines (un argument
changé à la fois : un entier k → k − 1, k + 1, 2k, 0, k + 7 ; une chaîne → retournée, doublée, sans son premier caractère, en majuscules ;
une liste ou un n-uplet → retourné(e), sans son dernier élément, doublé(e) ; un booléen → sa négation), exécute la référence et le
programme dans le bac sur chacune, et compare les valeurs rendues là où la référence rend un littéral. Verdict : « juste par différence »
quand le programme rend la même valeur que la référence sur toutes les entrées comparées (au moins 3), « dégénéré » s'il diffère sur une,
« indécidable » s'il y a moins de 3 entrées comparables.
"""

from __future__ import annotations

import ast


def _variantes(v) -> list:
    if isinstance(v, bool):
        return [not v]
    if isinstance(v, int):
        return [v - 1, v + 1, 2 * v, 0, v + 7]
    if isinstance(v, float):
        return [v + 0.5, 2 * v, v - 1.25]
    if isinstance(v, str):
        return [v[::-1], v + v, v[1:], v.upper()] if v else ["a", "ab"]
    if isinstance(v, (list, tuple)):
        t = type(v)
        return [t(reversed(v)), v[:-1], v + v] if v else [t([1]), t([2, 1])]
    return []


def entrees_voisines(tests: list[str], entree: str, maximum: int = 40) -> list[str]:
    """Les textes des appels voisins : `assert f(3, "ab") == 1` → `f(2, 'ab')`, `f(4, 'ab')`, …, `f(3, 'ba')`, …"""
    vus, sortie = set(), []
    for t in tests:
        try:
            arbre = ast.parse(t)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == entree) or n.keywords:
                continue
            try:
                args = [ast.literal_eval(a) for a in n.args]
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                continue
            for i, a in enumerate(args):
                for w in _variantes(a):
                    texte = f"{entree}({', '.join(repr(x) for x in args[:i] + [w] + args[i + 1:])})"
                    if texte not in vus and len(texte) < 2000:
                        vus.add(texte)
                        sortie.append(texte)
    return sortie[:maximum]


def juger(tache: dict, programme: str, bac) -> dict:
    """{"verdict": juste par différence | dégénéré | indécidable, "comparées": n, "différences": [appel, …]}."""
    appels = entrees_voisines(tache["tests"] + list(tache.get("tests_caches") or []), tache["entree"])
    setup = tache.get("setup") or ""
    ref = bac.appels(setup + "\n" + tache["code"], appels)
    prog = bac.appels(setup + "\n" + programme, appels)
    if isinstance(ref, str) or isinstance(prog, str):
        return {"verdict": "indécidable", "comparées": 0, "différences": []}
    comparees, differences = 0, []
    for appel, (er, vr), (ep, vp) in zip(appels, ref, prog):
        if er != "valeur":
            continue
        comparees += 1
        egal = False
        if ep == "valeur":
            try:
                egal = ast.literal_eval(vr) == ast.literal_eval(vp)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                egal = vr == vp
        if not egal:
            differences.append(appel)
    verdict = "indécidable" if comparees < 3 else ("dégénéré" if differences else "juste par différence")
    return {"verdict": verdict, "comparées": comparees, "différences": differences[:3]}


def main() -> None:
    """Juge les programmes verts d'un fichier de résultats du solveur ; écrit `<fichier>.juge.json`."""
    import argparse
    import json
    from collections import Counter
    from code_sachable.bac import Bac
    from code_sachable.taches import SORTIE, appliquer_protocole, lire
    p = argparse.ArgumentParser()
    p.add_argument("resultats")
    p.add_argument("--jeu", default="mbpp-full")
    p.add_argument("--demonstrations", default=None, help="fichier de démonstrations à annoter (dans data/connaissance/c2c3)")
    args = p.parse_args()
    taches = {t["id"]: t for t in lire(args.jeu)}
    chemin = SORTIE / args.resultats
    verdicts = {}
    with Bac(delai=1.0) as bac:
        for l in chemin.open(encoding="utf-8"):
            r = json.loads(l)
            if r["resolu"]:
                verdicts[r["id"]] = {**juger(appliquer_protocole(taches[r["id"]], "A"), r["programme"], bac), "essayes": r["essayes"],
                                     "vert_aux_tests_caches": r.get("vert_aux_tests_caches")}
    bilan = Counter(v["verdict"] for v in verdicts.values())
    if args.demonstrations:
        # les démonstrations reçoivent le verdict ; un second fichier ne garde que les programmes justes par différence
        dem = SORTIE / args.demonstrations
        lignes = [json.loads(l) for l in dem.open(encoding="utf-8")]
        with dem.open("w", encoding="utf-8") as f, \
                (dem.parent / dem.name.replace(".jsonl", "-justes.jsonl")).open("w", encoding="utf-8") as g:
            for d in lignes:
                d["verdict"] = verdicts.get(d["id"], {}).get("verdict")
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
                if d["verdict"] == "juste par différence":
                    g.write(json.dumps(d, ensure_ascii=False) + "\n")
    (chemin.parent / (chemin.name + ".juge.json")).write_text(json.dumps({"bilan": dict(bilan), "verdicts": verdicts},
                                                                         ensure_ascii=False, indent=1), encoding="utf-8")
    print(dict(bilan))


if __name__ == "__main__":
    main()
