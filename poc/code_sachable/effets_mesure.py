"""I1, la mesure : pour chaque appel de bibliothèque d'une référence de MBPP, le rang de l'opération réelle dans `operations_pour`.

À quoi ça sert : le calque des effets (`effets.py`) ne sert au raisonnement que si, connaissant la valeur avant et la valeur voulue, il
met l'opération qu'il faut parmi les premières. On le vérifie sur les pas des solutions de référence de MBPP (validation pour régler,
test pour mesurer).

Exemple réel (MBPP 12, `sort_matrix(M)`, référence `result = sorted(M, key=sum)`) : la référence instrumentée tourne sur ses trois tests ;
l'appel `sorted` est enregistré trois fois — entrée `[[1, 2, 3], [2, 4, 5], [1, 1, 1]]`, sortie `[[1, 1, 1], [1, 2, 3], [2, 4, 5]]`, etc. —
avec la clé `sum`. `operations_pour_couples` sur ces trois couples rend `sorted(A, key=sum)` au rang 1 : l'opération (`builtins.sorted`)
est au rang 1, et avec ses arguments (`key=sum`) aussi.

Ce qu'il fait :
1. `instrumenter(code)` : chaque appel `f(a, b, k=c)` du code de référence devient `_i1_appel(site, f, a, b, k=c)` (analyse par `ast`, le
   code n'est pas exécuté ici) ;
2. le programme instrumenté et les assertions de la tâche tournent dans le bac (`_i1_lancer`) ; chaque appel dont la cible est une
   opération de la bibliothèque (pas une fonction de la référence ni un lambda) est enregistré au plus 3 fois par site : nom de
   l'opération, entrées (receveur compris) écrites en source, mots-clés, sortie, receveur après une méthode qui modifie ;
3. pour chaque site mesurable (toutes les entrées et la sortie s'écrivent en source), deux questions à `operations_pour_couples` :
   - « valeurs données » : toutes les valeurs d'arguments de l'appel sont données comme entrées (le `' '` de `s.split(' ')` aussi) ;
   - « principale seule » : seule l'entrée principale (receveur d'une méthode, sinon l'argument que `PRIMAIRE` désigne) est donnée ; les
     autres arguments doivent venir des littéraux de la spécification (`tache['litteraux']`) ou de la réserve `LITTERAUX_PAR_DEFAUT` ;
   chaque question est posée sur tous les couples du site (« plusieurs couples ») et sur le premier seul (« un couple ») ;
4. le rang : position de la première proposition dont l'opération est celle de la référence (« opération ») ; et de la première qui a
   aussi ses arguments (variante `key=` / `reverse=`, fonctions passées, toutes les places tenues par des entrées : « avec arguments »).
Couverture à 1 / 5 / 20, par sorte d'opération. Un appel hors du catalogue compte comme raté.

Commande : `python -m code_sachable.effets_mesure --cote validation` (puis `--cote test`).
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.effets import (CLES, FONCTIONS, PRIMAIRE, SORTIE, Effets, catalogue, relire)  # noqa: E402
from code_sachable.effets_bac import AIDE  # noqa: E402

LITTERAUX_PAR_DEFAUT = [0, 1, 2, -1, " ", "", ","]
MORCEAUX = 120
SEUILS = (1, 5, 20)


class _Instrumenter(ast.NodeTransformer):
    def __init__(self):
        self.sites = 0
        self.textes: dict[int, str] = {}

    def visit_Call(self, n: ast.Call):
        i = self.sites
        self.sites += 1
        try:
            self.textes[i] = ast.unparse(n)[:120]
        except Exception:  # noqa: BLE001
            self.textes[i] = "?"
        self.generic_visit(n)
        return ast.copy_location(ast.Call(func=ast.Name("_i1_appel", ast.Load()), args=[ast.Constant(i), n.func, *n.args],
                                          keywords=n.keywords), n)


def instrumenter(code: str) -> tuple[str, dict[int, str]]:
    """Le code dont chaque appel passe par `_i1_appel`, et le texte de chaque site. Exemple : `return sorted(M, key=sum)` →
    `return _i1_appel(0, sorted, M, key=sum)`, sites {0: 'sorted(M, key=sum)'}."""
    arbre = ast.parse(code)
    ins = _Instrumenter()
    arbre = ins.visit(arbre)
    ast.fix_missing_locations(arbre)
    return ast.unparse(arbre), ins.textes


def tracer(tache: dict, bac) -> dict:
    """Exécute la référence instrumentée sur les assertions de la tâche dans le bac ; rend {tests, rec, sites} ou {erreur}."""
    try:
        code, textes = instrumenter(tache["code"])
    except (SyntaxError, RecursionError) as e:
        return {"erreur": f"analyse:{type(e).__name__}"}
    programme = AIDE + "\n" + (tache.get("setup") or "") + "\n" + code
    exprs = [f"_i1_lancer({tache['tests']!r})"] + [f"_i1_m({k})" for k in range(MORCEAUX)]
    ancien = bac.delai
    bac.delai = 5.0
    try:
        rep = bac.appels(programme, exprs, delai_programme=5.0)
    finally:
        bac.delai = ancien
    if not isinstance(rep, list):
        return {"erreur": f"programme:{rep}"}
    if rep[0][0] != "valeur":
        return {"erreur": f"lancer:{rep[0]}"}
    texte = "".join(ast.literal_eval(r[1]) for r in rep[1:] if r[0] == "valeur")
    try:
        d = json.loads(texte)
    except ValueError:
        return {"erreur": "json"}
    d["sites"] = textes
    return d


def _nom_fonction(nom: str) -> str | None:
    """Le nom d'une fonction passée en argument, dans le vocabulaire de `FONCTIONS` / `CLES` : 'builtins.sum' → 'sum'."""
    if nom is None or nom == "lambda":
        return None
    court = nom[len("builtins."):] if nom.startswith("builtins.") else nom
    return court if court in FONCTIONS or court in CLES else None


def _fonctions_ecrites(texte: str) -> dict:
    """Les fonctions écrites dans le texte d'un appel, lues par `ast` : {'key': 'x[1]'} pour `sorted(a, key=lambda t: t[1])`,
    {0: 'x % 2 == 0'} pour `filter(lambda n: n % 2 == 0, a)` (position de l'argument)."""
    from code_sachable.effets import nom_de_cle
    try:
        n = ast.parse(texte, mode="eval").body
    except SyntaxError:
        return {}
    if not isinstance(n, ast.Call):
        return {}
    sortie = {}
    for k in n.keywords:
        if k.arg == "key":
            c = nom_de_cle(k.value, CLES)
            if c in CLES:
                sortie["key"] = c
    decalage = 1 if isinstance(n.func, ast.Attribute) and not _est_module(n.func.value) else 0
    for i, a in enumerate(n.args):
        if isinstance(a, (ast.Lambda, ast.Call)):
            c = nom_de_cle(a, FONCTIONS)
            if c in FONCTIONS:
                sortie[i + decalage] = c
    return sortie


def _est_module(n: ast.AST) -> bool:
    return isinstance(n, ast.Name) and n.id in ("math", "re", "collections", "itertools", "heapq", "bisect", "string", "functools",
                                                 "operator", "statistics")


def sites_de_la_trace(trace: dict) -> list[dict]:
    """Regroupe les enregistrements par site : {site, texte, op, couples [(entrées src, types, sortie src)], fonctions, variante,
    mesurable, raison}."""
    par_site: dict[int, list] = defaultdict(list)
    for r in trace.get("rec", []):
        par_site[r[0]].append(r)
    sortie = []
    for site, recs in sorted(par_site.items()):
        i, nom, entrees, mots, t, s_r, apres, lie = recs[0]
        d = {"site": site, "texte": trace["sites"].get(str(site), trace["sites"].get(site, "?")), "op": nom, "lie": lie,
             "couples": [], "mesurable": True, "raison": ""}
        # la forme de l'appel : sorte de chaque argument positionnel (valeur ou fonction nommée), variante des mots-clés
        forme = []
        for x in entrees:
            forme.append(("v",) if x[0] == "v" else ("f", _nom_fonction(x[1])))
        variante = []
        for k, x in sorted(mots.items()):
            if k == "key":
                cn = _nom_fonction(x[1]) if x[0] == "f" else None
                variante.append(f"k:{cn}" if cn in CLES else "k:?")
            elif k == "reverse" and x[0] == "v" and x[2] == "True":
                variante.append("r")
            elif k == "reverse" and x[0] == "v" and x[2] == "False":
                pass
            else:
                variante.append(f"?{k}")
        variante.sort(key=lambda v: (v != "r", v))
        ecrites = _fonctions_ecrites(d["texte"])
        if "k:?" in variante and ecrites.get("key"):
            variante = [f"k:{ecrites['key']}" if v == "k:?" else v for v in variante]
        forme = [("f", ecrites.get(k)) if f == ("f", None) and ecrites.get(k) else f for k, f in enumerate(forme)]
        d["forme"] = forme
        d["variante"] = "+".join(sorted([v for v in variante if v != "r"]) + (["r"] if "r" in variante else []))
        for r in recs:
            _, _, ent, _, t, s_r, apres, _ = r
            sortie_src = apres if apres is not None else s_r
            vals = [x for x in ent if x[0] == "v"]
            if sortie_src is None or any(x[2] is None for x in vals):
                d["mesurable"] = False
                d["raison"] = "valeur non écrivible" if sortie_src is not None else "sortie non écrivible"
                continue
            d["couples"].append({"entrees": [x[2] for x in vals], "types": [x[1] for x in vals], "sortie": sortie_src,
                                 "type_sortie": "list" if apres is not None and t == "NoneType" else t})
        if d["couples"]:
            d["mesurable"] = True
        if not any(f[0] == "v" for f in forme):
            d["couples"], d["mesurable"], d["raison"] = [], False, "sans entrée"
        # même types d'un couple à l'autre (sinon on garde ceux du premier)
        if d["couples"]:
            t0 = d["couples"][0]["types"]
            d["couples"] = [c for c in d["couples"] if c["types"] == t0]
        sortie.append(d)
    return sortie


def _rangs(props: list, site: dict, positions_entrees: list[int]) -> tuple[int | None, int | None]:
    """(rang de l'opération, rang avec arguments) dans la liste rangée, 1 = premier ; None si absente."""
    r_op = r_arg = None
    for k, p in enumerate(props, 1):
        if p.op != site["op"]:
            continue
        if r_op is None:
            r_op = k
        if r_arg is None and p.variante == site["variante"] and _memes_arguments(p.positions, site["forme"], positions_entrees):
            r_arg = k
        if r_op is not None and r_arg is not None:
            break
    return r_op, r_arg


def _memes_arguments(positions: tuple, forme: list, positions_entrees: list[int]) -> bool:
    """Les places de la proposition sont celles de l'appel : une fonction au même nom aux places 'f', et aux places 'v' l'entrée qui
    y était (dans « principale seule », les autres places 'v' peuvent être des littéraux)."""
    if len(positions) != len(forme):
        return False
    j = 0
    for p, f in zip(positions, forme):
        if f[0] == "f":
            if p[0] != "f" or f[1] is None or p[1] != f[1]:
                return False
        else:
            attendu = positions_entrees[j] if j < len(positions_entrees) else None
            j += 1
            if attendu is not None and not (p[0] == "e" and p[1] == attendu):
                return False
            if attendu is None and p[0] not in ("l", "e"):
                return False
    return True


def mesurer_site(E: Effets, site: dict, litteraux: list, bac, mode: str, plusieurs: bool) -> dict:
    """Pose la question pour un site et rend les rangs. `mode` : 'donnees' | 'principale'."""
    couples_src = site["couples"] if plusieurs else site["couples"][:1]
    n_v = len(couples_src[0]["entrees"])
    if mode == "donnees":
        garde = list(range(n_v))
    else:
        ops = _OPS.get(site["op"])
        prim = PRIMAIRE.get(site["op"], 0)
        # l'index de l'entrée principale parmi les arguments valeur
        places_v = [k for k, f in enumerate(site["forme"]) if f[0] == "v"]
        garde = [places_v.index(prim)] if prim in places_v else [0]
        del ops
    couples, sources = [], []
    for c in couples_src:
        try:
            ent = [relire(c["entrees"][j]) for j in garde]
            s = relire(c["sortie"])
        except (ValueError, SyntaxError, TypeError):
            return {"erreur": "relecture"}
        couples.append((ent, s))
        sources.append(([c["entrees"][j] for j in garde], c["sortie"]))
    props = E.operations_pour_couples(couples, k=0, litteraux=litteraux, bac=bac, sources=sources)
    if mode == "donnees":
        positions_entrees = list(range(n_v))
    else:
        positions_entrees = [0 if j == garde[0] else None for j in range(n_v)]
    r_op, r_arg = _rangs(props, site, positions_entrees)
    tete = [p.texte for p in props[:3]]
    return {"rang_op": r_op, "rang_arg": r_arg, "proposees": len(props), "tete": tete,
            "exactes_en_tete": sum(1 for p in props if p.toutes_exactes)}


_OPS: dict = {}


def sorte_de(op: str | None) -> str:
    o = _OPS.get(op)
    if o is None:
        return "hors catalogue"
    return o.sorte


def mesurer(cote: str, limite: int | None = None, journal=print) -> dict:
    from code_sachable.bac import Bac
    from code_sachable.taches import lire
    _OPS.update({o.nom: o for o in catalogue()})
    E = Effets()
    taches = [t for t in lire("mbpp-full") if t["cote"] == cote and t.get("reference_verte")]
    if limite:
        taches = taches[:limite]
    chemin = SORTIE / f"mesure-{cote}.jsonl"
    t0 = time.time()
    bilan_traces: Counter = Counter()
    with chemin.open("w", encoding="utf-8") as fh, Bac() as bac:
        for n, t in enumerate(taches):
            trace = tracer(t, bac)
            if "erreur" in trace:
                bilan_traces[trace["erreur"].split(":")[0]] += 1
                fh.write(json.dumps({"id": t["id"], "erreur": trace["erreur"]}, ensure_ascii=False) + "\n")
                continue
            bilan_traces["tracée" if all(x == "vert" for x in trace["tests"]) else "tests non verts"] += 1
            litteraux = []
            for x in t.get("litteraux", []):
                try:
                    v = ast.literal_eval(x)
                except (ValueError, SyntaxError):
                    continue
                if len(repr(v)) <= 30 and v not in litteraux:
                    litteraux.append(v)
            litteraux = litteraux[:15] + [v for v in LITTERAUX_PAR_DEFAUT if v not in litteraux]
            for site in sites_de_la_trace(trace):
                ligne = {"id": t["id"], "site": site["site"], "texte": site["texte"], "op": site["op"], "sorte": sorte_de(site["op"]),
                         "variante": site["variante"], "forme": site["forme"], "couples": len(site["couples"]),
                         "mesurable": bool(site["couples"]), "raison": site["raison"]}
                if site["couples"]:
                    for mode in ("donnees", "principale"):
                        for plusieurs in (True, False):
                            cle = f"{mode}-{'plusieurs' if plusieurs else 'un'}"
                            try:
                                ligne[cle] = mesurer_site(E, site, litteraux, bac, mode, plusieurs)
                            except Exception as e:  # noqa: BLE001
                                ligne[cle] = {"erreur": f"{type(e).__name__}: {e}"[:200]}
                fh.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            if (n + 1) % 25 == 0:
                journal(f"  {n + 1} / {len(taches)} tâches, {time.time() - t0:.0f} s")
    bilan = bilan_de(chemin)
    bilan["traces"] = dict(bilan_traces)
    bilan["durée_s"] = round(time.time() - t0, 1)
    (SORTIE / f"mesure-{cote}.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


def bilan_de(chemin: Path) -> dict:
    """Couverture à 1 / 5 / 20 : sur tous les sites d'appel de bibliothèque (non mesurables et hors catalogue comptés ratés) et sur les
    sites mesurables seulement ; par sorte d'opération ; pour chaque question (mode × couples) et chaque rang (opération, avec
    arguments)."""
    lignes = [json.loads(l) for l in chemin.open(encoding="utf-8")]
    sites = [x for x in lignes if "site" in x]
    bilan = {"tâches": len({x["id"] for x in lignes}), "sites": len(sites), "mesurables": sum(x["mesurable"] for x in sites),
             "hors_catalogue": sum(x["sorte"] == "hors catalogue" for x in sites),
             "non_mesurables_raisons": dict(Counter(x["raison"] for x in sites if not x["mesurable"])),
             "par_sorte_sites": dict(Counter(_famille(x["sorte"]) for x in sites).most_common())}
    for q in ("donnees-plusieurs", "donnees-un", "principale-plusieurs", "principale-un"):
        for rang in ("rang_op", "rang_arg"):
            cle = f"{q}/{rang}"
            tous = Counter()
            mes = Counter()
            par_sorte: dict[str, Counter] = defaultdict(Counter)
            for x in sites:
                r = (x.get(q) or {}).get(rang)
                fam = _famille(x["sorte"])
                par_sorte[fam]["n"] += 1
                for s in SEUILS:
                    ok = r is not None and r <= s
                    tous[s] += ok
                    if x["mesurable"]:
                        mes[s] += ok
                    par_sorte[fam][s] += ok
            n_tous, n_mes = len(sites), bilan["mesurables"]
            bilan[cle] = {"tous": {s: round(100 * tous[s] / max(1, n_tous), 1) for s in SEUILS},
                          "mesurables": {s: round(100 * mes[s] / max(1, n_mes), 1) for s in SEUILS},
                          "par_sorte": {f: {"n": c["n"], **{s: round(100 * c[s] / max(1, c["n"]), 1) for s in SEUILS}}
                                        for f, c in sorted(par_sorte.items(), key=lambda kv: -kv[1]["n"])}}
    return bilan


def _famille(sorte: str) -> str:
    return sorte if sorte.startswith(("méthode", "natif", "hors")) else "module:" + sorte.split(":", 1)[1] if ":" in sorte else sorte


def main() -> None:
    from code_sachable.effets import borner_memoire
    borner_memoire()
    p = argparse.ArgumentParser()
    p.add_argument("--cote", default="validation")
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--bilan-seul", action="store_true")
    a = p.parse_args()
    if a.bilan_seul:
        print(json.dumps(bilan_de(SORTIE / f"mesure-{a.cote}.jsonl"), ensure_ascii=False, indent=1))
        return
    b = mesurer(a.cote, a.limite)
    print(json.dumps(b, ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
