"""Le banc des tuteurs G3, côté historique de Cortex (cas 11 et 12) et côté réparations de `reflexion-v3` (cas 14).

À quoi ça sert : les sous-commandes `cortex` et `reparation` de `g3_code_historique_banc.py`.
Exemple : `cd poc && ../.venv/bin/python -m tuteurs.g3_code_historique_banc cortex`.
Ce qu'il fait :
- `cortex` : lit `git log` du dépôt (lecture seule) ; les 100 commits de `partage-commits-20261101.json` sont les exemples ; pour chacun,
  les comptes ne viennent que des commits ANTÉRIEURS qui ne sont pas parmi les 100 (aucune fuite de l'avenir ni des exemples).
- `reparation` : relit chaque fichier muté à l'instantané `ae2d2a5` du jeu (git show), refait la mutation sur l'arbre, et mesure le
  tuteur du cas 14 sur dev + test, comptes sur le train (partage par fichier du jeu : aucun fichier commun).
"""

from __future__ import annotations

import ast
import copy
import gzip
import json
import statistics
import subprocess
from collections import Counter
from pathlib import Path

from tuteurs import Exemple, Option, couverture, ecrire_mesure
from tuteurs import g3_code_historique as g3

POC = Path(__file__).resolve().parent.parent
RACINE = POC.parent
PARTAGE_CORTEX = POC / "data" / "jeux" / "code" / "partage-commits-20261101.json"
REFLEXION = POC / "data" / "jeux" / "reflexion-v3"
SORTIE = POC / "data" / "tuteurs" / "g3_code_historique"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=RACINE, capture_output=True, text=True, check=True).stdout


def historique() -> list[dict]:
    """Les commits du dépôt, du plus ancien au plus récent : {sha, parent, message, fichiers: [(statut, chemin)]}."""
    brut = git("log", "--reverse", "--no-merges", "--name-status", "--format=@@@%H%x01%P%x01%B%x02")
    commits = []
    for bloc in brut.split("@@@")[1:]:
        tete, _, reste = bloc.partition("\x02")
        sha, parents, message = tete.split("\x01", 2)
        fichiers = []
        for ligne in reste.strip().splitlines():
            morceaux = ligne.split("\t")
            if len(morceaux) >= 2:
                fichiers.append((morceaux[0][0], morceaux[-1]))
        commits.append({"sha": sha, "parent": parents.split()[0] if parents.strip() else None, "message": message.strip(),
                         "fichiers": fichiers})
    return commits


def _egal_dans(v, attendu):
    return v in attendu


def _rappel_a(tuteur, exemples, k=5):
    """Part moyenne des fichiers attendus présents dans les k premières options."""
    parts = []
    for e in exemples:
        top = {o.valeur for o in sorted(tuteur(e.contexte), key=lambda o: -o.score)[:k]}
        parts.append(len(top & e.attendu) / len(e.attendu))
    return statistics.fmean(parts) if parts else 0.0


def cmd_cortex():
    partage = json.loads(PARTAGE_CORTEX.read_text())
    tenus = {c["sha"]: (part, c) for part in ("dev", "test") for c in partage[part]}
    commits = historique()
    co = g3.TuteurCoChangements([])
    fichiers_dem = g3.TuteurFichiersDeLaDemande()
    tables = {g: json.loads((SORTIE / f"tables11-{g}.json").read_text()) for g in ("fin", "portée")}
    ou = {g: g3.TuteurOuModifier(tables[g], g) for g in tables}
    ex12, ex12_py, ex11f, ex11u = [], [], [], {"fin": [], "portée": []}
    t12 = {"tuteur": [], "a priori": [], "ordre": []}
    stats = Counter()
    for c in commits:
        if c["sha"] in tenus:
            part, ref = tenus[c["sha"]]
            arbre = git("ls-tree", "-r", "--name-only", c["parent"]).split("\n")
            existants = [f for f in arbre if f]
            modifies = sorted({f for s, f in c["fichiers"] if s == "M"})
            prov = f"Cortex {part} {c['sha'][:7]}"
            # cas 12 : après une écriture dans A (un fichier modifié), les autres fichiers modifiés du commit ; les options sont
            # figées tout de suite, avec les comptes du moment (les commits antérieurs hors des 100)
            for a in modifies:
                autres = set(modifies) - {a}
                if autres:
                    ex12.append(Exemple(_figer_12(co, a, existants), autres, f"{prov} {a}"))
                autres_py = {f for f in autres if f.endswith(".py")}
                if a.endswith(".py") and autres_py:
                    ex12_py.append(Exemple(_figer_12(co, a, [f for f in existants if f.endswith(".py")]), autres_py, f"{prov} {a}"))
            # cas 11, fichier : parmi les fichiers .py existants
            py_mod = {f for f in ref["fichiers_M"] if f.endswith(".py")}
            if py_mod:
                ctx = {"message": c["message"], "fichiers": [f for f in existants if f.endswith(".py")]}
                ex11f.append(Exemple(ctx, py_mod, prov))
                ex11f[-1].contexte["options"] = fichiers_dem(ctx)        # figées avec les comptes du moment
                ex11f[-1].contexte["a_priori"] = [Option(f, fichiers_dem.fichier[f], "historique") for f in ctx["fichiers"]]
            # cas 11, unité dans le fichier
            for f in sorted(py_mod):
                try:
                    avant = git("show", f"{c['parent']}:{f}")
                    apres = git("show", f"{c['sha']}:{f}")
                except subprocess.CalledProcessError:
                    stats["fichier illisible"] += 1
                    continue
                for g in ("fin", "portée"):
                    try:
                        unites = g3.unites_du_texte(avant, g)
                    except SyntaxError:
                        stats["non analysable"] += 1
                        continue
                    touchees = g3.unites_touchees(avant, apres, unites)
                    if touchees:
                        ex11u[g].append(Exemple({"message": c["message"], "texte": avant, "unites": unites}, touchees, f"{prov} {f}"))
            continue
        # un commit ordinaire : il nourrit l'historique
        changes = [f for s, f in c["fichiers"]]
        co.ajouter(changes)
        fichiers_dem.ajouter(c["message"], [f for s, f in c["fichiers"] if s in "MA"])
        stats["commits d'historique"] += 1
    # ── mesures du cas 12 (options figées au moment de chaque commit)
    fige = lambda ctx: ctx["options"]                                   # noqa: E731
    fige_ap = lambda ctx: ctx["a_priori"]                               # noqa: E731
    fige_ordre = lambda ctx: [Option(f, -k, "schéma") for k, f in enumerate(sorted(ctx["fichiers_liste"]))]  # noqa: E731
    r12 = {}
    for nom, exs in (("tous les fichiers", ex12), (".py seulement", ex12_py)):
        r12[nom] = {"tuteur": couverture(fige, exs, egal=_egal_dans),
                    "témoin a priori (fréquence de changement, sans A)": couverture(fige_ap, exs, egal=_egal_dans),
                    "témoin ordre alphabétique": couverture(fige_ordre, exs, egal=_egal_dans),
                    "part moyenne des fichiers attendus dans les 5 premiers": _rappel_a(fige, exs),
                    "témoin a priori : part dans les 5 premiers": _rappel_a(fige_ap, exs),
                    "fichiers candidats (médiane)": statistics.median(len(e.contexte["fichiers_liste"]) for e in exs) if exs else 0}
    ecrire_mesure("code", 12, "co-changements (historique git de Cortex)", r12["tous les fichiers"]["tuteur"],
                  {"jeu": "100 commits tenus à part de Cortex (partage-commits-20261101.json) : un exemple par fichier modifié A, attendu = "
                          "les autres fichiers modifiés du commit", "comptes": "commits antérieurs, hors des 100", "détail": r12,
                   "stats": stats})
    _ecrire("mesure12.json", r12)
    print(json.dumps(r12, ensure_ascii=False, indent=1))
    # ── mesures du cas 11 sur Cortex
    ordre_f = lambda ctx: [Option(f, -k, "schéma") for k, f in enumerate(sorted(ctx["fichiers"]))]  # noqa: E731
    r11 = {"fichier parmi les .py du dépôt": {
        "tuteur": couverture(fige, ex11f, egal=_egal_dans),
        "témoin a priori (fichiers les plus changés)": couverture(fige_ap, ex11f, egal=_egal_dans),
        "témoin ordre alphabétique": couverture(ordre_f, ex11f, egal=_egal_dans),
        "part moyenne des fichiers attendus dans les 5 premiers": _rappel_a(fige, ex11f),
        "chemin du fichier écrit dans le message": sum(1 for e in ex11f if any(f in e.contexte["message"] for f in e.attendu)) / max(1, len(ex11f))}}
    for g in ("fin", "portée"):
        exs = ex11u[g]
        r11[f"unité dans le fichier, grain {g}"] = {
            "tuteur (tables de CommitPackFT, messages anglais)": couverture(ou[g], exs, egal=_egal_dans),
            "témoin ordre du fichier": couverture(lambda ctx: [Option(u.cle, -k, "schéma") for k, u in enumerate(ctx["unites"])], exs,
                                                  egal=_egal_dans),
            "unités par fichier (médiane)": statistics.median(len(e.contexte["unites"]) for e in exs) if exs else 0}
    _ecrire("mesure11-cortex.json", r11)
    print(json.dumps(r11, ensure_ascii=False, indent=1))
    return r11, r12


def _figer_12(co, ecrit: str, fichiers: list[str]) -> dict:
    """Le contexte d'un exemple du cas 12 avec les options du tuteur et des témoins calculées avec les comptes du moment."""
    return {"ecrit": ecrit, "options": co({"ecrit": ecrit, "fichiers": fichiers}),
            "a_priori": [Option(f, co.seul[f], "historique") for f in fichiers if f != ecrit],
            "fichiers_liste": [f for f in fichiers if f != ecrit]}


# ═══════════════════════════════════════════ cas 14 : réparations de reflexion-v3 ═══════════════════════════════════════════

def _definition(arbre: ast.AST, qualifie: str):
    """La définition `A.b.c` (classes et fonctions emboîtées) dans un module."""
    noeuds = [arbre]
    cible = None
    for nom in qualifie.split("."):
        cible = None
        for n in noeuds:
            for x in ast.iter_child_nodes(n):
                if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and x.name == nom:
                    cible = x
                    break
            if cible:
                break
        if cible is None:
            return None
        noeuds = [cible]
    return cible if isinstance(cible, (ast.FunctionDef, ast.AsyncFunctionDef)) else None


def muter(definition, texte: str, mutation: dict):
    """Refait la mutation de P4 sur une copie de l'arbre de la fonction (repère : octet de début du nœud)."""
    octets = texte.encode("utf-8")
    debuts = [0] + [k + 1 for k, ch in enumerate(octets) if ch == 10]
    f = copy.deepcopy(definition)
    s = mutation["sorte"]
    for n in g3._noeuds_propres(f):
        if not hasattr(n, "lineno"):
            continue
        o = debuts[n.lineno - 1] + n.col_offset
        if s == "condition_niée":
            if isinstance(n, (ast.If, ast.While)) and debuts[n.test.lineno - 1] + n.test.col_offset == mutation["début"]:
                n.test = ast.UnaryOp(op=ast.Not(), operand=n.test) if mutation["nouveau"] == "not" else n.test.operand
                return f
            continue
        if o != mutation["début"]:
            continue
        if s == "comparaison" and isinstance(n, ast.Compare):
            n.ops[0] = g3.COMPARAISONS_INVERSES[type(n.ops[0])]()
            return f
        if s == "booléen" and isinstance(n, ast.BoolOp):
            n.op = ast.Or() if isinstance(n.op, ast.And) else ast.And()
            return f
        if s == "argument_supprimé" and isinstance(n, ast.Call):
            # des appels enchaînés commencent au même octet : celui dont l'argument au rang est le nom retiré
            i = mutation["rang"] - 1
            if i < len(n.args) and isinstance(n.args[i], ast.Name) and n.args[i].id == mutation["nom"]:
                n.args.pop(i)
                return f
            continue
        if s == "constante" and isinstance(n, ast.Constant) and type(n.value) is int:
            n.value = int(mutation["nouveau"])
            return f
        if s == "renvoi" and isinstance(n, ast.Name):
            n.id = mutation["nouveau"]
            return f
    return None


def taches_de_reparation(part: str, textes: dict) -> list[dict]:
    sortie = []
    for l in gzip.open(REFLEXION / f"{part}.jsonl.gz", "rt"):
        d = json.loads(l)
        if d["famille"] != "réparation":
            continue
        chemin = d["fichier"]
        if chemin not in textes:
            try:
                textes[chemin] = git("show", f"{INSTANTANE}:{chemin}")
            except subprocess.CalledProcessError:
                textes[chemin] = None
        texte = textes[chemin]
        if texte is None:
            continue
        definition = _definition(ast.parse(texte), d["fonction"])
        if definition is None:
            continue
        mutee = muter(definition, texte, d["mutation"])
        if mutee is None:
            continue
        origine = ast.dump(definition)
        juste = None
        m = d["mutation"]
        for c in g3.corrections_candidates(mutee):
            if c["sorte"] != m["sorte"] or c["ligne"] != m["ligne"] or (c["sorte"] == "argument_supprimé" and c["nom"] != m["nom"]):
                continue
            if ast.dump(g3.appliquer_correction(mutee, c)) == origine:
                juste = c
                break
        lignes = {cad["ligne"] for t in d["trace"] for cad in t.get("cadres", []) + ([t["point"]] if t.get("point") else [])
                  if cad.get("fichier") == chemin and definition.lineno <= cad["ligne"] <= definition.end_lineno}
        sortie.append({"id": d["id"], "mutee": mutee, "signature": g3.signature_d_erreur(d["trace"]), "lignes": sorted(lignes),
                       "juste": g3.cle_de_correction(juste) if juste else None, "sorte": d["mutation"]["sorte"],
                       "ligne fautive dans la trace": d["ligne fautive dans la trace"]})
    return sortie


INSTANTANE = "ae2d2a56aee00df2130924a02166dc6d6bcde662"


def cmd_reparation():
    textes: dict = {}
    train = taches_de_reparation("train", textes)
    tenues = {p: taches_de_reparation(p, textes) for p in ("dev", "test")}
    stats = {"train": len(train), "train sans correction retrouvée": sum(1 for t in train if t["juste"] is None)}
    tables = g3.compter_tables_correction([(t["mutee"], t["signature"], t["lignes"], t["juste"], t["sorte"]) for t in train if t["juste"]])
    tut = g3.TuteurCorrectionErreur(tables)
    exemples = []
    for p, ts in tenues.items():
        stats[p] = len(ts)
        stats[f"{p} sans correction retrouvée (absente de la liste)"] = sum(1 for t in ts if t["juste"] is None)
        for t in ts:
            exemples.append(Exemple({"definition": t["mutee"], "signature": t["signature"], "lignes_trace": t["lignes"],
                                     "sorte": t["sorte"], "trace": t["ligne fautive dans la trace"]}, t["juste"] or "∅", f"reflexion-v3 {p} {t['id']}"))

    def ordre(ctx):
        return [Option(g3.cle_de_correction(c), -k, "schéma") for k, c in enumerate(g3.corrections_candidates(ctx["definition"]))]

    def sorte_seule(ctx):
        sig = ctx["signature"]
        return [Option(g3.cle_de_correction(c), tut.p_sorte(sig, c["sorte"]), "historique")
                for c in g3.corrections_candidates(ctx["definition"])]
    r = {"tuteur": couverture(tut, exemples), "témoin ordre de la fonction (toutes les corrections)": couverture(ordre, exemples),
         "témoin sorte selon la signature seulement": couverture(sorte_seule, exemples)}
    for s in sorted({e.contexte["sorte"] for e in exemples}):
        sous = [e for e in exemples if e.contexte["sorte"] == s]
        r[f"sorte {s}"] = {"tuteur": couverture(tut, sous), "témoin": couverture(ordre, sous)}
    for v in (True, False):
        sous = [e for e in exemples if e.contexte["trace"] is v]
        r[f"ligne fautive dans la trace = {v}"] = {"tuteur": couverture(tut, sous)}
    ecrire_mesure("code", 14, "correction selon la signature d'erreur (réparations de reflexion-v3)", r["tuteur"],
                  {"jeu": "réparations de reflexion-v3, dev + test (partage par fichier du jeu)", "comptes": "réparations du train (1 726)",
                   "détail": r, "stats": stats})
    _ecrire("mesure14.json", {"r": r, "stats": stats, "tables": tables})
    print(json.dumps({"stats": stats, **r}, ensure_ascii=False, indent=1)[:6000])
    return r


def _ecrire(nom, obj):
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / nom).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str))


COMMANDES = {"cortex": cmd_cortex, "reparation": cmd_reparation}
