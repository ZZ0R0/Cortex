"""Le banc des tuteurs G3 (code, historique des commits) : comptes côté train, exemples tenus à part, mesures sans réseau.

À quoi ça sert : construire les tables des tuteurs de `g3_code_historique.py` et écrire leurs mesures dans
`poc/data/mesures/tuteurs/code-<n>.json`.
Exemple : `cd poc && ../.venv/bin/python -m tuteurs.g3_code_historique_banc commitpackft` puis `… mesurer-commitpackft`, `… cortex`,
`… reparation`.
Ce qu'il fait, par sous-commande :
- `commitpackft` : passe sur le TRAIN de CommitPackFT (partage par dépôt `poc/data/jeux/temoin/partage-commitpackft-20261101.json`,
  2 processus) → tables des cas 11, 13, 17 et les factorisations détectées (cas 40) → `poc/data/tuteurs/g3_code_historique/`.
- `mesurer-commitpackft` : exemples du DEV et du TEST de CommitPackFT (dépôts jamais vus au train) → mesures des cas 11, 13, 17, 40.
- `cortex` : historique git de Cortex ; les 100 commits tenus à part (`partage-commits-20261101.json`) sont mesurés avec, pour comptes,
  les seuls commits antérieurs hors des 100 → cas 11 (fichier, puis unité) et cas 12.
- `reparation` : jeu `reflexion-v3` (train : 1 726 réparations pour compter ; dev 316 + test 358 pour mesurer) → cas 14.
"""

from __future__ import annotations

import ast
import copy
import gzip
import json
import pickle
import random
import statistics
import subprocess
import sys
import time
import warnings
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

from tuteurs import Exemple, Option, couverture, ecrire_mesure
from tuteurs import g3_code_historique as g3

POC = Path(__file__).resolve().parent.parent
DONNEES = POC / "data" / "jeux" / "code" / "commitpackft" / "data.jsonl"
PARTAGE_CPF = POC / "data" / "jeux" / "temoin" / "partage-commitpackft-20261101.json"
PARTAGE_CORTEX = POC / "data" / "jeux" / "code" / "partage-commits-20261101.json"
SORTIE = POC / "data" / "tuteurs" / "g3_code_historique"
LIMITE_PAIRES = 200          # au-delà, le fichier est une réécriture : ni compté ni mesuré (cas 13 / 17)
LIMITE_TEXTE = 400           # gabarit ou clé plus longs : non comptés (uniques, ils ne servent à rien)
warnings.filterwarnings("ignore", category=SyntaxWarning)   # les vieux fichiers Python 2 (« \d » hors chaîne brute)


def lignes_voulues(indices: set[int]):
    """Les enregistrements de CommitPackFT dont le numéro de ligne est dans `indices`."""
    with open(DONNEES) as f:
        for i, l in enumerate(f):
            if i in indices:
                yield i, json.loads(l)


def _analyser(enr: dict):
    try:
        ta, tb = ast.parse(enr["old_contents"]), ast.parse(enr["new_contents"])
    except (SyntaxError, ValueError, RecursionError):
        return None
    return ta, tb


def ouvrier_train(indices: list[int]) -> dict:
    """Une moitié du train : tables des cas 11 (deux grains), 13, 17 ; factorisations (cas 40)."""
    t11 = {"fin": g3.nouvelles_tables_ou_modifier(), "portée": g3.nouvelles_tables_ou_modifier()}
    t13: dict = defaultdict(Counter)
    t17: dict = defaultdict(Counter)
    facto = []
    stats = Counter()
    for i, enr in lignes_voulues(set(indices)):
        arbres = _analyser(enr)
        if arbres is None:
            stats["non analysable"] += 1
            continue
        ta, tb = arbres
        stats["fichiers"] += 1
        for grain in ("fin", "portée"):
            try:
                unites = g3.unites_du_texte(enr["old_contents"], grain)
                touchees = g3.unites_touchees(enr["old_contents"], enr["new_contents"], unites)
            except (SyntaxError, RecursionError):
                continue
            if touchees:
                g3.ajouter_aux_tables_ou_modifier(t11[grain], enr["message"], unites, touchees)
        try:
            paires = g3.paires_minimales(ta, tb, limite=LIMITE_PAIRES)
        except RecursionError:
            continue
        if len(paires) >= LIMITE_PAIRES:
            stats["réécritures"] += 1
            continue
        for x, y, _ in paires:
            try:
                g = g3.gabarit_de_transformation(x, y)
                cles = g3.cles_de_forme(x)
            except RecursionError:
                continue
            stats["paires"] += 1
            if len(g) > LIMITE_TEXTE:
                stats["gabarits trop longs"] += 1
                continue
            for cle in cles:
                if len(cle) <= LIMITE_TEXTE:
                    t13[cle][g] += 1
        ia, ib = g3.carte_des_imports(ta), g3.carte_des_imports(tb)
        for avant, apres in g3.changements_d_api(ta, tb, ia, ib, paires=paires):
            stats["changements d'api"] += 1
            for cle in g3.cles_d_api(avant):
                t17[cle][apres if cle == avant else ("·." + apres.rsplit(".", 1)[-1])] += 1
        f = g3.detecter_factorisation(enr["old_contents"], enr["new_contents"])
        if f:
            facto.append((i, f))
    return {"t11": {k: {n: dict(t) for n, t in v.items()} for k, v in t11.items()}, "t13": dict(t13), "t17": dict(t17),
            "facto": facto, "stats": stats}


def cmd_commitpackft():
    partage = json.loads(PARTAGE_CPF.read_text())
    train = sorted(partage["train"])
    moities = [train[0::2], train[1::2]]
    t0 = time.time()
    with Pool(2) as pool:
        res = pool.map(ouvrier_train, moities)
    t11 = {g: g3.nouvelles_tables_ou_modifier() for g in ("fin", "portée")}
    t13: dict = defaultdict(Counter)
    t17: dict = defaultdict(Counter)
    stats = Counter()
    facto = []
    for r in res:
        for g in t11:
            g3.fusionner_tables(t11[g], r["t11"][g])
        for k, c in r["t13"].items():
            t13[k].update(c)
        for k, c in r["t17"].items():
            t17[k].update(c)
        stats.update(r["stats"])
        facto += r["facto"]
    SORTIE.mkdir(parents=True, exist_ok=True)
    for g in t11:
        (SORTIE / f"tables11-{g}.json").write_text(json.dumps(g3.finir_tables_ou_modifier(t11[g]), ensure_ascii=False))
    with open(SORTIE / "table13.pkl", "wb") as f:
        pickle.dump({k: dict(v) for k, v in t13.items()}, f)
    with open(SORTIE / "table17.pkl", "wb") as f:
        pickle.dump({k: dict(v) for k, v in t17.items()}, f)
    (SORTIE / "factorisations-train.json").write_text(json.dumps(facto))
    stats["secondes"] = round(time.time() - t0, 1)
    stats["clés 13"] = len(t13)
    stats["clés 17"] = len(t17)
    stats["factorisations détectées (train)"] = len(facto)
    (SORTIE / "resume-train.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
    print(json.dumps(stats, ensure_ascii=False, indent=1))


# ─────────────────────────────────────────── mesures sur le dev et le test de CommitPackFT ───────────────────────────────────────────

def _temoin_ordre(contexte):
    """Témoin naïf du cas 11 : les unités du fichier dans l'ordre du texte, `<nouveau>` en dernier (aucun score)."""
    unites = contexte["unites"]
    return [g3.Option(u.cle, -k, "schéma") for k, u in enumerate(unites)]


def _temoin_a_priori(tables):
    """Second témoin du cas 11 : l'a priori seul (sorte et taille de l'unité), sans le message."""
    tut = g3.TuteurOuModifier(tables)

    def f(contexte):
        sortie = []
        for u in contexte["unites"]:
            t = g3.traits_d_unite(u, set(), set(), Counter(), len(contexte["unites"]))
            p = tut._taux("a_priori", (t["sorte"], t["taille"])) or tut._taux("sorte", t["sorte"]) or tables["base"]
            sortie.append(g3.Option(u.cle, p, "comptes"))
        return sortie
    return f


def _dans(v, attendu):
    return v in attendu


def _resume_rangs(tuteur, exemples):
    """Rang de la première unité touchée et part des unités touchées dans les 5 premières (détail des mesures)."""
    tous5 = 0
    for ex in exemples:
        opts = sorted(tuteur(ex.contexte), key=lambda o: -o.score)
        top = {o.valeur for o in opts[:5]}
        if ex.attendu <= top:
            tous5 += 1
    return tous5 / len(exemples) if exemples else 0


def cmd_mesurer_commitpackft():
    partage = json.loads(PARTAGE_CPF.read_text())
    dev, test = set(partage["dev"]), set(partage["test"])
    tables = {g: json.loads((SORTIE / f"tables11-{g}.json").read_text()) for g in ("fin", "portée")}
    with open(SORTIE / "table13.pkl", "rb") as f:
        t13 = pickle.load(f)
    # trié une fois par compte décroissant (le tuteur retrie : Timsort sur une liste déjà triée est linéaire)
    t13 = {k: dict(sorted(v.items(), key=lambda x: (-x[1], x[0]))) for k, v in t13.items()}
    with open(SORTIE / "table17.pkl", "rb") as f:
        t17 = pickle.load(f)
    ex11 = {("fin", "dev"): [], ("fin", "test"): [], ("portée", "dev"): [], ("portée", "test"): []}
    ex13 = {"dev": [], "test": []}
    ex17 = {"dev": [], "test": []}
    ex40 = []
    stats = Counter()
    for i, enr in lignes_voulues(dev | test):
        part = "dev" if i in dev else "test"
        arbres = _analyser(enr)
        if arbres is None:
            stats[f"{part} non analysable"] += 1
            continue
        ta, tb = arbres
        stats[f"{part} fichiers"] += 1
        prov = f"CommitPackFT {part}, ligne {i}, {enr['repos'].split(',')[0]} {enr['old_file']}"
        for grain in ("fin", "portée"):
            unites = g3.unites_du_texte(enr["old_contents"], grain)
            touchees = g3.unites_touchees(enr["old_contents"], enr["new_contents"], unites)
            if not touchees:
                stats[f"{part} {grain} sans unité touchée"] += 1
                continue
            ex11[(grain, part)].append(Exemple({"message": enr["message"], "texte": enr["old_contents"], "unites": unites},
                                               touchees, prov))
        paires = g3.paires_minimales(ta, tb, limite=LIMITE_PAIRES)
        if len(paires) >= LIMITE_PAIRES:
            stats[f"{part} réécritures"] += 1
        else:
            for x, y, chemin in paires[:20]:
                g = g3.gabarit_de_transformation(x, y)
                sorte = "liste" if isinstance(x, list) else ("littéral seul" if g.startswith("⟨lit") and isinstance(x, ast.Constant)
                                                             else "structure")
                ex13[part].append(Exemple({"avant": x, "sorte": sorte}, g, f"{prov} {chemin}"))
            ia, ib = g3.carte_des_imports(ta), g3.carte_des_imports(tb)
            for avant, apres in g3.changements_d_api(ta, tb, ia, ib, paires=paires):
                ex17[part].append(Exemple({"api": avant}, apres, prov))
        f = g3.detecter_factorisation(enr["old_contents"], enr["new_contents"])
        if f:
            ex40.append(Exemple({"texte": enr["old_contents"]}, f, prov))
    # ── cas 11
    resultats = {}
    for grain in ("fin", "portée"):
        tut = g3.TuteurOuModifier(tables[grain], grain)
        for part in ("dev", "test"):
            exs = ex11[(grain, part)]
            resultats[f"{grain}/{part}"] = {
                "tuteur": couverture(tut, exs, egal=_dans),
                "témoin ordre du fichier": couverture(_temoin_ordre, exs, egal=_dans),
                "témoin a priori sans le message": couverture(_temoin_a_priori(tables[grain]), exs, egal=_dans),
                "toutes les unités touchées dans les 5 premières": _resume_rangs(tut, exs),
                "unités touchées par fichier (médiane)": statistics.median(len(e.attendu) for e in exs),
            }
            # sous-ensemble : le message dicte un littéral (« version to 2.4 ») ou nomme un nœud du fichier
            nommes = [e for e in exs if g3.mots_du_message(e.contexte["message"]) & {n.lower() for u in e.contexte["unites"] for n in u.noms}]
            resultats[f"{grain}/{part}"]["message qui nomme un nœud du fichier"] = {
                "part": len(nommes) / len(exs), "tuteur": couverture(tut, nommes, egal=_dans)}
            grands = [e for e in exs if len(e.contexte["unites"]) >= 10]
            resultats[f"{grain}/{part}"]["fichiers d'au moins 10 unités"] = {
                "part": len(grands) / len(exs), "tuteur": couverture(tut, grands, egal=_dans),
                "témoin ordre du fichier": couverture(_temoin_ordre, grands, egal=_dans),
                "témoin a priori sans le message": couverture(_temoin_a_priori(tables[grain]), grands, egal=_dans)}
    principal = {k: resultats[f"fin/{k}"]["tuteur"] for k in ("dev", "test")}
    ecrire_mesure("code", 11, "où modifier, depuis la demande (CommitPackFT, unité dans le fichier)",
                  _fusion(principal), {"jeu": "CommitPackFT dev 665 + test 1 755 fichiers (dépôts tenus à part)",
                                       "comptes": "CommitPackFT train (17 853 dépôts)", "détail": resultats, "stats": stats})
    _ecrire_json("mesure11-commitpackft.json", resultats)
    print(json.dumps({k: {kk: (vv["couverture"] if isinstance(vv, dict) and "couverture" in vv else vv) for kk, vv in v.items()}
                      for k, v in resultats.items()}, ensure_ascii=False, indent=1))
    # ── cas 13
    tut13 = g3.TuteurTransformations(t13)

    def temoin13(contexte):
        cle = g3.cles_de_forme(contexte["avant"])[2]
        compte = t13.get(cle, {})
        tot = sum(compte.values()) or 1
        chemins = g3.chemins_d_avant(contexte["avant"])
        return [Option(g, c / tot, "comptes") for g, c in sorted(compte.items(), key=lambda x: -x[1])[:200]
                if g3.gabarit_applicable(g, contexte["avant"], chemins)][:50]
    tous = ex13["dev"] + ex13["test"]
    r13 = {"tuteur": couverture(tut13, tous), "témoin type seul (sans la forme d'avant)": couverture(temoin13, tous)}
    for sorte in ("structure", "littéral seul", "liste"):
        sous = [e for e in tous if e.contexte["sorte"] == sorte]
        r13[sorte] = {"part": len(sous) / len(tous), "tuteur": couverture(tut13, sous), "témoin": couverture(temoin13, sous)}
    attest = [e for e in tous if g3.cles_de_forme(e.contexte["avant"])[0] in t13]
    r13["forme d'avant exacte vue au train"] = {"part": len(attest) / len(tous), "tuteur": couverture(tut13, attest)}
    ecrire_mesure("code", 13, "transformations attestées d'une forme", r13["tuteur"],
                  {"jeu": "paires minimales avant → après, CommitPackFT dev + test (≤ 20 par fichier)", "détail": r13,
                   "comptes": "CommitPackFT train"})
    _ecrire_json("mesure13.json", r13)
    print(json.dumps(r13, ensure_ascii=False, indent=1)[:3000])
    # ── cas 17
    tut17 = g3.TuteurApiRemplacante(t17)
    globales = Counter()
    for k, c in t17.items():
        if not k.startswith("."):
            globales.update(c)

    def temoin17(contexte):
        return [Option(a, float(c), "comptes") for a, c in globales.most_common(50) if a != contexte["api"]]
    tous17 = ex17["dev"] + ex17["test"]
    r17 = {"tuteur": couverture(tut17, tous17), "témoin API les plus remplaçantes (sans l'API d'avant)": couverture(temoin17, tous17)}
    attest = [e for e in tous17 if e.contexte["api"] in t17]
    r17["API d'avant vue au train"] = {"part": len(attest) / max(1, len(tous17)), "tuteur": couverture(tut17, attest)}
    externes = [e for e in tous17 if not e.contexte["api"].startswith(("·", "self."))]
    r17["API d'un module (ni méthode d'objet ni self)"] = {"part": len(externes) / max(1, len(tous17)),
                                                          "tuteur": couverture(tut17, externes)}
    ecrire_mesure("code", 17, "l'API qui remplace une API", r17["tuteur"],
                  {"jeu": "changements d'API des paires minimales, CommitPackFT dev + test", "détail": r17, "comptes": "CommitPackFT train"})
    _ecrire_json("mesure17.json", r17)
    print(json.dumps(r17, ensure_ascii=False, indent=1))
    # ── cas 40
    r40 = mesurer_factorisation(ex40)
    print(json.dumps(r40, ensure_ascii=False, indent=1))
    with open(SORTIE / "exemples-commitpackft.pkl", "wb") as f:
        pickle.dump({"13": [(ast.unparse(e.contexte["avant"]) if not isinstance(e.contexte["avant"], list) else None, e.attendu,
                             e.provenance) for e in tous[:2000]], "17": [(e.contexte, e.attendu, e.provenance) for e in tous17],
                     "40": [(e.attendu, e.provenance) for e in ex40]}, f)


def mesurer_factorisation(ex40_dev_test):
    """Cas 40 : mesuré sur les factorisations du dev et du test, et (le tuteur n'a aucune table) sur celles du train."""
    facto_train = json.loads((SORTIE / "factorisations-train.json").read_text())
    ex_train = []
    par_ligne = dict(facto_train)
    for i, enr in lignes_voulues(set(par_ligne)):
        ex_train.append(Exemple({"texte": enr["old_contents"]}, par_ligne[i], f"CommitPackFT train, ligne {i}"))

    def temoin(contexte):
        # témoin naïf : toute paire de fonctions du fichier (deux définitions quelconques), sans la forme
        try:
            arbre = ast.parse(contexte["texte"])
        except SyntaxError:
            return []
        defs = [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        sortie = []
        for a in range(len(defs)):
            for b in range(a + 1, len(defs)):
                sortie.append(Option(((defs[a].lineno, defs[a].end_lineno), (defs[b].lineno, defs[b].end_lineno)), 0.0, "schéma"))
        return sortie
    r = {}
    for nom, exs in (("dev+test", ex40_dev_test), ("train (aucune table : le tuteur n'apprend rien du train)", ex_train)):
        params_ok = params_n = 0
        for e in exs:
            details = []
            ctx = {"texte": e.contexte["texte"], "details": details}
            opts = g3.tuteur_factorisation(ctx)
            for o, d in zip(sorted(opts, key=lambda o: -o.score), sorted(details, key=lambda d: -d[1])):
                if g3.option_de_factorisation_juste(o.valeur, e.attendu):
                    params_n += 1
                    params_ok += int(d[2] == e.attendu["parametres"])
                    break
        r[nom] = {"tuteur": couverture(g3.tuteur_factorisation, exs, egal=g3.option_de_factorisation_juste),
                  "témoin toute paire de fonctions": couverture(temoin, exs, egal=g3.option_de_factorisation_juste),
                  "nombre de paramètres juste (première option juste)": [params_ok, params_n]}
    tous = ex40_dev_test + ex_train
    ecrire_mesure("code", 40, "factorisation de doublons", couverture(g3.tuteur_factorisation, tous, egal=g3.option_de_factorisation_juste),
                  {"jeu": "commits de CommitPackFT (train + dev + test) qui ajoutent une fonction appelée ≥ 2 fois à la place de ≥ 2 blocs "
                          "retirés ; le tuteur n'a aucune table, le train sert donc aussi d'exemples", "détail": r})
    _ecrire_json("mesure40.json", r)
    return r


class _Substituer(ast.NodeTransformer):
    def __init__(self, carte):
        self.carte = carte

    def visit_Name(self, n):
        if n.id in self.carte and isinstance(n.ctx, ast.Load):
            return copy.deepcopy(self.carte[n.id])
        return n


def fabriquer_doublons(texte: str) -> list[tuple[str, list[tuple[int, int]], int]]:
    """À quoi ça sert : des exemples exacts du cas 40, faute de factorisations réelles en nombre (11 dans le train de CommitPackFT).
    Exemple : `def _log(m): print(m); f.write(m)` appelée par `_log(a)` et `_log(b)` → le texte où chaque appel est remplacé par le corps
    (`print(a); f.write(a)` puis `print(b); f.write(b)`) et la définition retirée ; l'attendu = les lignes de ces deux copies.
    Ce qu'elle fait : pour chaque fonction de 2 à 8 instructions (sans return, yield, global, définition emboîtée) appelée comme
    instruction seule au moins deux fois dans le fichier avec des arguments positionnels simples (nom, littéral, attribut), en nombre égal
    à ses paramètres (hors self) : remplace chaque appel par le corps où les paramètres sont substitués, retire la définition, réécrit le
    texte (ast.unparse) et rend (texte, lignes des copies, nombre de paramètres de la fonction retirée)."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError):
        return []
    sortie = []
    defs = [(p, n) for p in ast.walk(arbre) if isinstance(getattr(p, "body", None), list) for n in p.body if isinstance(n, ast.FunctionDef)]
    for parent, d in defs[:30]:
        corps = d.body
        if not (2 <= len(corps) <= 8) or d.args.vararg or d.args.kwarg or d.args.kwonlyargs or d.decorator_list:
            continue
        if any(isinstance(x, (ast.Return, ast.Yield, ast.YieldFrom, ast.Global, ast.Nonlocal, ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef, ast.Lambda)) for s in corps for x in ast.walk(s)):
            continue
        params = [a.arg for a in d.args.args]
        methode = bool(params) and params[0] == "self"
        if methode:
            params = params[1:]
        sites = []
        for p in ast.walk(arbre):
            for champ in ("body", "orelse", "finalbody"):
                liste = getattr(p, champ, None)
                if not isinstance(liste, list):
                    continue
                for i, s in enumerate(liste):
                    if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)):
                        continue
                    f = s.value.func
                    ok = (isinstance(f, ast.Name) and f.id == d.name and not methode) or \
                         (methode and isinstance(f, ast.Attribute) and f.attr == d.name and isinstance(f.value, ast.Name) and f.value.id == "self")
                    if ok and not s.value.keywords and len(s.value.args) == len(params) and \
                            all(isinstance(a, (ast.Name, ast.Constant, ast.Attribute)) for a in s.value.args) and \
                            not (d.lineno <= s.lineno <= d.end_lineno):
                        sites.append((p, champ, i, s))
        if len(sites) < 2:
            continue
        # le texte d'avant fabriqué : chaque site remplacé par le corps substitué, la définition retirée
        copie = ast.parse(texte)
        marques = []
        sites_c = []
        for p in ast.walk(copie):
            for champ in ("body", "orelse", "finalbody"):
                liste = getattr(p, champ, None)
                if isinstance(liste, list):
                    for i, s in enumerate(liste):
                        sites_c.append((p, champ, i, s))
        # retrouver les sites et la définition dans la copie par leurs positions
        pos_sites = {(s.lineno, s.col_offset) for _, _, _, s in sites}
        cibles = [(p, c, i, s) for p, c, i, s in sites_c if isinstance(s, ast.Expr) and (s.lineno, s.col_offset) in pos_sites]
        defc = next(((p, c, i, s) for p, c, i, s in sites_c if isinstance(s, ast.FunctionDef) and s.lineno == d.lineno), None)
        if len(cibles) != len(sites) or defc is None:
            continue
        remplacements = defaultdict(list)
        for p, c, i, s in cibles:
            carte = dict(zip(params, s.value.args))
            nouveau = [_Substituer(carte).visit(copy.deepcopy(x)) for x in corps]
            marque = ast.Expr(ast.Constant(f"⟦copie {len(marques)}⟧"))
            marques.append(len(nouveau))
            remplacements[(id(p), c)].append((i, [marque] + nouveau))
        p, c, i, _ = defc
        remplacements[(id(p), c)].append((i, []))
        objets = {}
        for p, c, i, s in sites_c:
            objets[(id(p), c)] = (p, c)
        for cle, rs in remplacements.items():
            p, c = objets[cle]
            liste = getattr(p, c)
            for i, nouveaux in sorted(rs, key=lambda x: -x[0]):
                liste[i:i + 1] = nouveaux
            if not liste:
                liste.append(ast.Pass())
        try:
            texte_marque = ast.unparse(ast.fix_missing_locations(copie))
        except Exception:
            continue
        # les lignes des copies : la marque puis len(corps) instructions ; on retire les marques du texte
        lignes = texte_marque.splitlines()
        blocs, propres, k = [], [], 0
        while k < len(lignes):
            l = lignes[k]
            if "⟦copie " in l:
                k += 1
                continue
            propres.append(l)
            k += 1
        texte_final = "\n".join(propres) + "\n"
        try:
            arbre_final = ast.parse(texte_final)
        except SyntaxError:
            continue
        # repérer les copies dans le texte final : à chaque marque, la ligne suivante (décalée du nombre de marques déjà retirées)
        retirees = 0
        for k, l in enumerate(lignes):
            if "⟦copie " in l:
                debut = k + 1 - retirees      # ligne 1-indexée de la première instruction de la copie dans le texte final
                retirees += 1
                n = marques[int(l.split("⟦copie ")[1].split("⟧")[0])]
                stmts = [s for s in ast.walk(arbre_final) if isinstance(s, ast.stmt) and s.lineno == debut]
                if not stmts:
                    break
                # la fin : la n-ième instruction sœur à partir de la première
                premier = stmts[0]
                fin = premier.end_lineno
                for p in ast.walk(arbre_final):
                    for champ in ("body", "orelse", "finalbody"):
                        liste = getattr(p, champ, None)
                        if isinstance(liste, list) and premier in liste:
                            j = liste.index(premier)
                            fin = liste[min(len(liste) - 1, j + n - 1)].end_lineno
                blocs.append((debut, fin))
        if len(blocs) == len(sites):
            sortie.append((texte_final, blocs, len(params)))
    return sortie


def cmd_doublons_fabriques():
    """Cas 40 sur des doublons fabriqués par inlining (fonctions de CommitPackFT dev + test remplacées par leurs copies)."""
    partage = json.loads(PARTAGE_CPF.read_text())
    exemples = []
    cote = {i: p for p in ("train", "dev", "test") for i in partage[p]}
    for i, enr in lignes_voulues(set(cote)):
        for texte, blocs, nparams in fabriquer_doublons(enr["old_contents"]):
            # le tuteur n'a aucune table : les fichiers d'avant des trois côtés servent d'exemples
            exemples.append(Exemple({"texte": texte}, {"blocs": blocs, "parametres": nparams},
                                    f"CommitPackFT {cote[i]} ligne {i}, fonction inlinée"))
            break
    r = {}
    params_ok = params_n = 0
    for e in exemples:
        details = []
        opts = g3.tuteur_factorisation({"texte": e.contexte["texte"], "details": details})
        for o in sorted(details, key=lambda d: -d[1]):
            if g3.option_de_factorisation_juste(o[0], e.attendu):
                params_n += 1
                params_ok += int(o[2] == e.attendu["parametres"])
                break

    def temoin(contexte):
        arbre = ast.parse(contexte["texte"])
        defs = [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        return [Option(((defs[a].lineno, defs[a].end_lineno), (defs[b].lineno, defs[b].end_lineno)), 0.0, "schéma")
                for a in range(len(defs)) for b in range(a + 1, len(defs))]
    r["tuteur"] = couverture(g3.tuteur_factorisation, exemples, egal=g3.option_de_factorisation_juste)
    r["témoin toute paire de fonctions"] = couverture(temoin, exemples, egal=g3.option_de_factorisation_juste)
    r["nombre de paramètres juste (première option juste)"] = [params_ok, params_n]
    r["copies par exemple (médiane)"] = statistics.median(len(e.attendu["blocs"]) for e in exemples) if exemples else 0
    reel = json.loads((SORTIE / "mesure40.json").read_text())
    ecrire_mesure("code", 40, "factorisation de doublons", r["tuteur"],
                  {"jeu": "doublons fabriqués : dans les fichiers d'avant de CommitPackFT dev + test, une fonction de 2 à 8 instructions "
                          "appelée ≥ 2 fois est remplacée par ses copies (paramètres substitués) et retirée ; attendu = les copies",
                   "détail": r, "factorisations réelles (trop peu pour conclure)": reel})
    _ecrire_json("mesure40-fabrique.json", r)
    with open(SORTIE / "exemple40.txt", "w") as f:
        if exemples:
            e = exemples[0]
            f.write(e.provenance + "\n" + json.dumps(e.attendu) + "\n" + e.contexte["texte"])
    print(json.dumps(r, ensure_ascii=False, indent=1))


EXCEPTION_DU_MESSAGE = r"\b([A-Z][A-Za-z]*(?:Error|Exception))\b"


def cmd_erreurs_commits():
    """Cas 14, côté commits : les commits de CommitPackFT dont le message nomme une exception (« Fix TypeError when … »). La signature
    est l'exception nommée ; le nœud fautif est le nœud d'avant de chaque paire minimale (donné, comme au cas 13). Comptes : les 322
    commits du train qui nomment une exception ; exemples : ceux du dev et du test."""
    import re
    partage = json.loads(PARTAGE_CPF.read_text())
    cote = {i: p for p in ("train", "dev", "test") for i in partage[p]}
    with open(SORTIE / "table13.pkl", "rb") as f:
        t13 = pickle.load(f)
    t13 = {k: dict(sorted(v.items(), key=lambda x: (-x[1], x[0]))) for k, v in t13.items()}
    par_exc: dict = defaultdict(Counter)
    exemples = []
    for i, enr in lignes_voulues(set(cote)):
        exc = re.findall(EXCEPTION_DU_MESSAGE, enr["message"])
        if not exc:
            continue
        arbres = _analyser(enr)
        if arbres is None:
            continue
        paires = g3.paires_minimales(*arbres, limite=LIMITE_PAIRES)
        if len(paires) >= LIMITE_PAIRES:
            continue
        for x, y, chemin in paires[:20]:
            g = g3.gabarit_de_transformation(x, y)
            if cote[i] == "train":
                for cle in g3.cles_de_forme(x):
                    par_exc[f"{exc[0]}|{cle}"][g] += 1
            else:
                exemples.append(Exemple({"avant": x, "exception": exc[0]}, g, f"CommitPackFT {cote[i]} ligne {i} « {enr['message'][:60]} »"))
    plain = g3.TuteurTransformations(t13)

    def tuteur_signature(ctx):
        # d'abord les transformations vues avec CETTE exception sur cette forme (étages 3 à 1, + 3), puis le tuteur du cas 13
        table = {cle: par_exc.get(f"{ctx['exception']}|{cle}") for cle in g3.cles_de_forme(ctx["avant"])}
        sortie, vus = [], set()
        for o in g3.TuteurTransformations({k: v for k, v in table.items() if v})(ctx):
            sortie.append(Option(o.valeur, o.score + 3.0, "historique"))
            vus.add(o.valeur)
        sortie += [o for o in plain(ctx) if o.valeur not in vus]
        return sortie[:50]
    r = {"tuteur (exception nommée + forme)": couverture(tuteur_signature, exemples),
         "témoin cas 13 sans l'exception": couverture(plain, exemples),
         "exceptions vues au train": len({k.split("|")[0] for k in par_exc})}
    _ecrire_json("mesure14-commits.json", r)
    print(json.dumps(r, ensure_ascii=False, indent=1))


def _fusion(par_part: dict) -> dict:
    """Mesure dev + test en une seule (moyenne pondérée par le nombre d'exemples)."""
    n = sum(m["exemples"] for m in par_part.values())
    out = {"exemples": n, "couverture": {}, "taille_liste": {}, "par partie": par_part}
    for k in next(iter(par_part.values()))["couverture"]:
        out["couverture"][k] = sum(m["couverture"][k] * m["exemples"] for m in par_part.values()) / n
    out["présent dans la liste"] = sum(m["présent dans la liste"] * m["exemples"] for m in par_part.values()) / n
    out["taille_liste"]["médiane"] = statistics.median([m["taille_liste"]["médiane"] for m in par_part.values()])
    out["taille_liste"]["moyenne"] = sum(m["taille_liste"]["moyenne"] * m["exemples"] for m in par_part.values()) / n
    out["liste_vide"] = sum(m["liste_vide"] * m["exemples"] for m in par_part.values()) / n
    return out


def _ecrire_json(nom: str, obj):
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / nom).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    commandes = {"commitpackft": cmd_commitpackft, "mesurer-commitpackft": cmd_mesurer_commitpackft,
                 "doublons-fabriques": cmd_doublons_fabriques, "erreurs-commits": cmd_erreurs_commits}
    try:
        from tuteurs import g3_code_historique_cortex as cx
        commandes.update(cx.COMMANDES)
    except ImportError:
        pass
    commandes[sys.argv[1]]()
