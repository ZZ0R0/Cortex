"""C4c, pas 2 : le critique, qui range les programmes verts d'une tâche pour faire passer le juste avant le dégénéré.

À quoi ça sert : le solveur et le marcheur s'arrêtent au premier programme **vert** (il passe les 3 assertions visibles) ; une partie de
ces verts sont **dégénérés** (ils passent les tests visibles sans faire ce que l'énoncé demande). Cas réel, MBPP 20 (« check if the given
number is woodball », tests `is_woodall(383) == True`, `(254) == False`, `(200) == False`) : `return x // 383` rend 1, 0, 0, égaux à True,
False, False pour Python. Le critique laisse la recherche continuer jusqu'au budget, garde tous les verts, et choisit parmi eux.

Ce qu'il lit d'un vert, sans jamais exécuter la référence (le critique ne voit que ce que voit le solveur : l'énoncé, la signature, les
tests visibles) :
- le programme exécuté sur les entrées tirées des tests (`juge_strict.entrees_generees`, même tirage que le juge strict, mais toutes les
  entrées, pas seulement celles où la référence rend une valeur) : part des entrées où il lève une exception ; part des valeurs rendues
  du même type que les valeurs attendues des tests visibles (`x // 383` rend des entiers 0, 1, 2…, les tests attendent des booléens) ;
  part de valeurs distinctes ;
- l'accord avec les autres verts de la même tâche (part des entrées où deux verts rendent la même valeur ; taille de sa classe de
  comportement — l'idée du regroupement d'AlphaCode) ;
- le texte : nombre de nœuds, d'instructions, part des paramètres lus, littéraux « magiques » (un nombre ou une chaîne pris dans les tests
  visibles et absent de l'énoncé, comme 383) ;
- la recherche : log-score du programme, ordre d'arrivée parmi les verts.
Un modèle linéaire (régression logistique) est entraîné sur les verts de MBPP train étiquetés par le juge strict (juste = 1) ; à
l'évaluation, parmi les verts trouvés dans le budget, le critique prend celui de plus haut score.

Commandes (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.critique collecter --cote train --budget 1000 --ouvriers 3
    ./lancer.sh ../.venv/bin/python -m code_sachable.critique etiqueter --fichier verts-solveur-enonce-train-b1000
    ./lancer.sh ../.venv/bin/python -m code_sachable.critique mesurer
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.juge_strict import DONNEES, MESURES, _executer, entrees_generees, juger_strict, lire_oracle  # noqa: E402

DELAI_TRAITS = 0.5
NOMS_TRAITS = ["exception", "exception proche", "type attendu", "distincts", "accord moyen", "classe", "seul", "noeuds (log)",
               "instructions", "paramètres lus", "magiques", "magiques grands", "logp", "ordre parmi les verts (log)", "essayés (log)",
               "constante"]


# ═══════════════════════════════ 1. la collecte des verts ═══════════════════════════════

def _ouvrier_collecte(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.bac import Bac
    from code_sachable.enonce import solveur_enonce, tuteurs_enonce
    from code_sachable.listes import ComptesDomaine
    from code_sachable.recherche import _taches
    from code_sachable.taches import lire
    taches = _taches("mbpp-full", a["cote"], a.get("limite"))
    if a.get("seulement_verts_de"):
        # seulement les tâches où une recherche déjà faite a trouvé un vert (la recherche est déterministe : les autres n'en ont pas
        # dans le même budget)
        garder = {r["id"] for r in (json.loads(l) for l in open(a["seulement_verts_de"], encoding="utf-8")) if r.get("resolu")}
        taches = [t for t in taches if t["id"] in garder]
    codes_train = [(t["id"], t["code"]) for t in lire("mbpp-full") if t["cote"] == "train"]
    T = tuteurs_enonce()
    S = solveur_enonce(T, "tuteurs", a["budget"], a["temps"])
    S.verts_max = a["verts_max"]
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            if a["cote"] == "train":
                # les comptes du domaine (solutions de MBPP train) refaits sans la tâche : sa propre référence n'y entre pas
                T.domaine = ComptesDomaine([c for i, c in codes_train if i != t["id"]])
                T._cache.clear()
                S._listes.clear()
            try:
                r = S.resoudre(t, bac, t["tests"])
            except Exception as x:  # noqa: BLE001 — une erreur du moteur sur une tâche n'arrête pas l'ouvrier
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:200], "verts": []}
            r.pop("choix", None)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def _ouvrier_faisceau(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    import torch
    from code_sachable.bac import Bac
    from code_sachable.entrainer import _environnement, charger
    from code_sachable.marcheur import Politique, faisceau
    from code_sachable.recherche import _taches
    torch.set_num_threads(2)
    dev = torch.device("cpu")
    pol = Politique(charger(a["nom"], dev), dev)
    env = _environnement("enonce")
    taches = _taches("mbpp-full", a["cote"], a.get("limite"))
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            try:
                candidats = faisceau(env, t, pol, a["largeur"])
            except (RecursionError, ValueError, KeyError, IndexError) as x:
                f.write(json.dumps({"id": t["id"], "erreur": str(x)[:200], "verts": []}, ensure_ascii=False) + "\n")
                continue
            progs = [p for _, p, _ in candidats]
            res = bac.tester(progs, t["tests"], t.get("setup", "")) if progs else []
            verts = [{"essayes": i + 1, "programme": p, "logp": round(candidats[i][0], 3)}
                     for i, (p, (etat, _)) in enumerate(zip(progs, res)) if etat == "vert"]
            f.write(json.dumps({"id": t["id"], "largeur": a["largeur"], "candidats": len(progs), "essayes_total": len(progs),
                                "resolu": bool(verts), "essayes": verts[0]["essayes"] if verts else len(progs), "verts": verts},
                               ensure_ascii=False) + "\n")
            f.flush()


def collecter(a: dict) -> Path:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    if a["source"] == "solveur":
        nom = a["sortie"] or f"verts-solveur-enonce-{a['cote']}-b{a['budget']}"
        cible = _ouvrier_collecte
    else:
        nom = a["sortie"] or f"verts-faisceau-{a['nom']}-{a['cote']}-B{a['largeur']}"
        cible = _ouvrier_faisceau
    ctx = mp.get_context("spawn")
    chemins = [str(DONNEES / f"{nom}.part{r}.jsonl") for r in range(a["ouvriers"])]
    procs = [ctx.Process(target=cible, args=(r, a["ouvriers"], a, c)) for r, c in enumerate(chemins)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda x: x["id"])
    sortie = DONNEES / f"{nom}.jsonl"
    with sortie.open("w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    n_verts = sum(len(x.get("verts") or []) for x in lignes)
    print(json.dumps({"fichier": str(sortie), "tâches": len(lignes), "tâches avec un vert": sum(1 for x in lignes if x.get("verts")),
                      "verts": n_verts, "secondes": round(time.perf_counter() - t0)}, ensure_ascii=False), flush=True)
    return sortie


# ═══════════════════════════════ 2. les traits d'un vert (sans la référence) ═══════════════════════════════

def _sorte_de_valeur(v) -> str:
    if v is None:
        return "none"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "nombre"
    return type(v).__name__


def sortes_attendues(tache: dict) -> Counter:
    """Les sortes des valeurs attendues dans les tests visibles : `assert f(x) == True` → bool ; `assert f(x) == [1, 2]` → list ;
    `assert f(x)` ou `assert not f(x)` → bool ; `math.isclose(f(x), 2.5)` → nombre."""
    c: Counter = Counter()
    for t in tache.get("tests") or []:
        try:
            arbre = ast.parse(t)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if isinstance(n, ast.Assert):
                test = n.test
                if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is)):
                    for cote_ in (test.comparators[0], test.left):
                        try:
                            c[_sorte_de_valeur(ast.literal_eval(cote_))] += 1
                            break
                        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                            continue
                elif isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id == tache["entree"]:
                    c["bool"] += 1
                elif isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                    c["bool"] += 1
                elif isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "isclose":
                    c["nombre"] += 1
    return c


def _litteraux_du_programme(programme: str) -> list:
    sortie = []
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return sortie
    for n in ast.walk(arbre):
        if isinstance(n, ast.Constant) and not isinstance(n.value, bool) and n.value is not None:
            sortie.append(n.value)
    return sortie


def _litteraux_des_tests(tache: dict) -> set:
    vus = set()
    for t in tache.get("tests") or []:
        try:
            arbre = ast.parse(t)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if isinstance(n, ast.Constant) and not isinstance(n.value, bool) and n.value is not None:
                vus.add(repr(n.value))
    return vus


def traits_statiques(tache: dict, programme: str) -> dict:
    """Les traits lus dans le texte du programme. Exemple (MBPP 20, `return x // 383`) : 1 instruction, paramètres lus 1 / 1,
    magiques 1 (383 est dans `is_woodall(383) == True` et pas dans l'énoncé), magiques grands 1 (|383| > 10)."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return {"noeuds": 0, "instructions": 0, "params": 0.0, "magiques": 0, "magiques_grands": 0}
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef)), None)
    corps = f.body if f else arbre.body
    noeuds = sum(1 for _ in ast.walk(arbre))
    instr = sum(1 for st in corps for n in ast.walk(st) if isinstance(n, ast.stmt))
    lus = {n.id for n in ast.walk(arbre) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    params = [p.lstrip("*") for p in tache["parametres"]]
    part = sum(1 for p in params if p in lus) / len(params) if params else 1.0
    enonce = tache.get("enonce", "").lower()
    des_tests = _litteraux_des_tests(tache)
    magiques, grands = 0, 0
    for v in _litteraux_du_programme(programme):
        if v in (0, 1, 2, -1, "", " ") or repr(v) not in des_tests:
            continue
        if str(v).lower() in enonce:
            continue
        magiques += 1
        if isinstance(v, (int, float)) and abs(v) > 10 or isinstance(v, str) and len(v) > 1:
            grands += 1
    return {"noeuds": noeuds, "instructions": instr, "params": part, "magiques": magiques, "magiques_grands": grands}


def _empreinte(e: str, v: str) -> str:
    return hashlib.blake2b(f"{e}:{v}".encode(), digest_size=6).hexdigest()


def comportements(tache: dict, verts: list[dict], bac) -> tuple[list[str], list[list[str]], list[list[str]]]:
    """Chaque vert exécuté sur toutes les entrées tirées des tests (pas seulement celles où la référence rend une valeur) :
    (niveaux des entrées, empreintes des résultats par vert, sortes des valeurs rendues par vert)."""
    from code_sachable.juge_strict import _relire
    entrees = entrees_generees(tache)
    appels = [a for a, _ in entrees]
    niveaux = [n for _, n in entrees]
    empreintes, sortes = [], []
    for v in verts:
        res = _executer(bac, (tache.get("setup") or "") + "\n" + v["programme"], appels, DELAI_TRAITS)
        empreintes.append([_empreinte(e, x) for e, x in res])
        sortes.append([_sorte_de_valeur(_relire(x)) if e == "valeur" else ("?" if e == "non_littéral" else "!") for e, x in res])
    return niveaux, empreintes, sortes


def traits(tache: dict, verts: list[dict], niveaux: list[str], empreintes: list[list[str]], sortes: list[list[str]],
           indices: list[int]) -> np.ndarray:
    """La matrice des traits des verts `indices` (ceux trouvés dans le budget), l'accord étant compté entre ces verts seulement."""
    attendues = sortes_attendues(tache)
    proches = [i for i, n in enumerate(niveaux) if n in ("test", "voisin", "proche")]
    lignes = []
    for rang_vert, k in enumerate(indices):
        s = sortes[k]
        n = len(s) or 1
        exc = sum(1 for x in s if x == "!") / n
        exc_p = sum(1 for i in proches if s[i] == "!") / (len(proches) or 1)
        valeurs = [x for x in s if x not in ("!", "?")]
        type_ok = (sum(1 for x in valeurs if attendues.get(x)) / len(valeurs)) if (valeurs and attendues) else 0.5
        emp = [e for e, x in zip(empreintes[k], s) if x not in ("!",)]
        distincts = len(set(emp)) / (len(emp) or 1)
        constante = 1.0 if len(set(emp)) <= 1 else 0.0
        autres = [j for j in indices if j != k]
        if autres:
            accords = [sum(1 for a, b in zip(empreintes[k], empreintes[j]) if a == b) / (len(empreintes[k]) or 1) for j in autres]
            accord = float(np.mean(accords))
            classe = (1 + sum(1 for a in accords if a == 1.0)) / (1 + len(autres))
        else:
            accord, classe = 1.0, 1.0
        st = traits_statiques(tache, verts[k]["programme"])
        lignes.append([exc, exc_p, type_ok, distincts, accord, classe, 0.0 if autres else 1.0, math.log1p(st["noeuds"]),
                       st["instructions"], st["params"], st["magiques"], st["magiques_grands"], verts[k].get("logp", 0.0),
                       math.log1p(rang_vert), math.log1p(verts[k]["essayes"]), constante])
    return np.array(lignes, dtype=np.float64)


# ═══════════════════════════════ 3. l'étiquetage (juge strict) et le calcul des comportements ═══════════════════════════════

def etiqueter(fichier: str, verts_max_par_tache: int = 40) -> Path:
    """Pour chaque tâche d'un fichier de verts : le verdict du juge strict de chaque vert (l'étiquette) et ses comportements sur les
    entrées tirées (les traits) ; écrit `<fichier>.etiquete.jsonl`, une ligne par tâche."""
    from code_sachable.bac import Bac
    from code_sachable.juge_strict import _taches_du_jeu
    taches = {t["id"]: t for t in _taches_du_jeu("mbpp-full")}
    oracle = lire_oracle("mbpp-full")
    entree = DONNEES / f"{fichier}.jsonl"
    sortie = DONNEES / f"{fichier}.etiquete.jsonl"
    t0 = time.perf_counter()
    with Bac(delai=1.0) as bac, sortie.open("w", encoding="utf-8") as f:
        for l in entree.open(encoding="utf-8"):
            r = json.loads(l)
            verts = (r.get("verts") or [])[:verts_max_par_tache]
            if not verts or r["id"] not in taches:
                continue
            t = taches[r["id"]]
            for v in verts:
                j = juger_strict(t, v["programme"], bac, oracle[r["id"]])
                v["verdict_strict"] = j["verdict"]
                v["juste_strict"] = j["juste_strict"]
            niveaux, empreintes, sortes = comportements(t, verts, bac)
            f.write(json.dumps({"id": r["id"], "essayes_total": r.get("essayes_total"), "verts": verts, "niveaux": niveaux,
                                "empreintes": empreintes, "sortes": sortes}, ensure_ascii=False) + "\n")
            f.flush()
    print(json.dumps({"fichier": str(sortie), "secondes": round(time.perf_counter() - t0)}, ensure_ascii=False), flush=True)
    return sortie


def lire_etiquetes(fichiers: list[str]) -> list[dict]:
    return [json.loads(l) for f in fichiers for l in (DONNEES / f"{f}.etiquete.jsonl").open(encoding="utf-8")]


# ═══════════════════════════════ 4. le modèle et la mesure ═══════════════════════════════

class Critique:
    """Une régression logistique sur les traits (centrés, réduits), pénalité L2. `score(X)` : plus haut = plus probablement juste."""

    def __init__(self, l2: float = 1e-2):
        self.l2 = l2
        self.w = None
        self.mu = None
        self.sd = None

    def ajuster(self, X: np.ndarray, y: np.ndarray, poids: np.ndarray | None = None, pas: int = 3000, lr: float = 0.1) -> "Critique":
        self.mu = X.mean(0)
        self.sd = X.std(0) + 1e-6
        Z = np.hstack([(X - self.mu) / self.sd, np.ones((len(X), 1))])
        w = np.zeros(Z.shape[1])
        p_ = poids if poids is not None else np.ones(len(X))
        p_ = p_ / p_.sum()
        for _ in range(pas):
            q = 1 / (1 + np.exp(-Z @ w))
            g = Z.T @ ((q - y) * p_) + self.l2 * np.r_[w[:-1], 0.0]
            w -= lr * g
        self.w = w
        return self

    def score(self, X: np.ndarray) -> np.ndarray:
        Z = np.hstack([(X - self.mu) / self.sd, np.ones((len(X), 1))])
        return Z @ self.w

    def etat(self) -> dict:
        return {"l2": self.l2, "w": self.w.tolist(), "mu": self.mu.tolist(), "sd": self.sd.tolist(), "traits": NOMS_TRAITS}


class RegleDeLaClasse:
    """Le témoin sans apprentissage : le vert de la plus grande classe de comportement (les verts qui rendent la même valeur sur toutes
    les entrées tirées), à égalité le premier trouvé."""

    def score(self, X: np.ndarray) -> np.ndarray:
        i = NOMS_TRAITS.index("classe")
        return X[:, i] - 1e-6 * np.arange(len(X))


def _indices_dans_budget(x: dict, budget: int) -> list[int]:
    return [k for k, v in enumerate(x["verts"]) if v["essayes"] <= budget]


def donnees(etiquetes: list[dict], budget: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Traits, étiquettes et poids (1 / nombre de verts de la tâche : chaque tâche pèse autant) des verts trouvés dans le budget."""
    X, y, w = [], [], []
    for x in etiquetes:
        ind = _indices_dans_budget(x, budget)
        if not ind:
            continue
        M = traits(x["_tache"], x["verts"], x["niveaux"], x["empreintes"], x["sortes"], ind)
        for r, k in enumerate(ind):
            X.append(M[r])
            y.append(1.0 if x["verts"][k]["juste_strict"] else 0.0)
            w.append(1.0 / len(ind))
    return np.array(X), np.array(y), np.array(w)


def choisir(critique: Critique | None, x: dict, budget: int) -> int | None:
    """L'indice du vert choisi dans le budget : le premier trouvé (sans critique) ou celui de plus haut score."""
    ind = _indices_dans_budget(x, budget)
    if not ind:
        return None
    if critique is None:
        return ind[0]
    M = traits(x["_tache"], x["verts"], x["niveaux"], x["empreintes"], x["sortes"], ind)
    return ind[int(np.argmax(critique.score(M)))]


def evaluer(critique: Critique | None, etiquetes: list[dict], budgets=(10, 100, 1000, 10_000)) -> dict:
    """Justes au juge strict par budget : premier vert (sans critique) / vert choisi par le critique / au moins un vert juste (plafond)."""
    sortie = {}
    for b in budgets:
        premier, choisi, plafond, verts_b = 0, 0, 0, 0
        for x in etiquetes:
            ind = _indices_dans_budget(x, b)
            if not ind:
                continue
            verts_b += 1
            premier += bool(x["verts"][ind[0]]["juste_strict"])
            plafond += any(x["verts"][k]["juste_strict"] for k in ind)
            if critique is not None:
                choisi += bool(x["verts"][choisir(critique, x, b)]["juste_strict"])
        sortie[b] = {"tâches avec un vert": verts_b, "premier vert juste": premier, "vert du critique juste": choisi,
                     "plafond (un vert juste existe)": plafond}
    return sortie


def abstention(critique: Critique, etiquetes: list[dict], budget: int, seuils=(0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)) -> dict:
    """Le critique comme filtre : le vert choisi n'est rendu que si sa probabilité d'être juste (sigmoïde du score) dépasse le seuil ;
    sinon la tâche reçoit « pas de réponse ». Pour chaque seuil : réponses rendues, justes, fausses."""
    choix = []
    for x in etiquetes:
        ind = _indices_dans_budget(x, budget)
        if not ind:
            continue
        M = traits(x["_tache"], x["verts"], x["niveaux"], x["empreintes"], x["sortes"], ind)
        s = critique.score(M)
        k = int(np.argmax(s))
        choix.append((1 / (1 + math.exp(-s[k])), bool(x["verts"][ind[k]]["juste_strict"]), x["id"]))
    sortie = {}
    for t in seuils:
        rendus = [c for c in choix if c[0] >= t]
        sortie[t] = {"rendues": len(rendus), "justes": sum(c[1] for c in rendus), "fausses": sum(not c[1] for c in rendus)}
    sortie["probabilités"] = sorted(((round(p, 3), j, i) for p, j, i in choix), reverse=True)
    return sortie


def _abstention_croisee(train: list[dict], budget: int, l2: float) -> dict:
    """L'abstention mesurée sur l'entraînement par validation croisée en 5 parts (chaque tâche jugée par un critique qui ne l'a pas vue)."""
    total: dict = {}
    for k in range(5):
        app = [x for i, x in enumerate(train) if i % 5 != k]
        tenu = [x for i, x in enumerate(train) if i % 5 == k]
        Xa, ya, wa = donnees(app, budget)
        if len(set(ya.tolist())) < 2:
            continue
        ab = abstention(Critique(l2).ajuster(Xa, ya, wa), tenu, budget)
        for t, v in ab.items():
            if t == "probabilités":
                continue
            d = total.setdefault(t, {"rendues": 0, "justes": 0, "fausses": 0})
            for c in d:
                d[c] += v[c]
    return total


def _avec_taches(etiquetes: list[dict]) -> list[dict]:
    from code_sachable.juge_strict import _taches_du_jeu
    taches = {t["id"]: t for t in _taches_du_jeu("mbpp-full")}
    for x in etiquetes:
        x["_tache"] = taches[x["id"]]
    return etiquetes


def mesurer(a: dict) -> dict:
    """Entraîne le critique sur les verts de train (budget d'entraînement), règle la pénalité sur la validation, mesure sur test."""
    # MBPP validation n'a que 11 tâches avec un vert : elle rejoint l'entraînement, et la pénalité est réglée par validation croisée
    # en 5 parts, les tâches (pas les verts) étant réparties entre les parts
    train = _avec_taches(lire_etiquetes(a["train"] + list(a.get("validation") or [])))
    tests = {f: _avec_taches(lire_etiquetes([f])) for f in a["test"]}
    X, y, w = donnees(train, a["budget_train"])
    resultat = {"verts d'entraînement": len(y), "justes parmi eux": int(y.sum()), "tâches d'entraînement": len(train),
                "tâches d'entraînement avec un vert juste et un vert faux": sum(
                    1 for x in train if any(v["juste_strict"] for v in x["verts"]) and not all(v["juste_strict"] for v in x["verts"]))}
    meilleur = None
    for l2 in (1e-3, 1e-2, 1e-1, 1.0):
        ev = 0
        for k in range(5):
            app = [x for i, x in enumerate(train) if i % 5 != k]
            tenu = [x for i, x in enumerate(train) if i % 5 == k]
            Xa, ya, wa = donnees(app, a["budget_train"])
            if len(set(ya.tolist())) < 2:
                continue
            ev += evaluer(Critique(l2).ajuster(Xa, ya, wa), tenu, (a["budget_train"],))[a["budget_train"]]["vert du critique juste"]
        resultat[f"validation croisée l2={l2}"] = ev
        if meilleur is None or ev > meilleur[0]:
            meilleur = (ev, l2)
    resultat["validation croisée, premier vert"] = evaluer(None, train, (a["budget_train"],))[a["budget_train"]]["premier vert juste"]
    c = Critique(meilleur[1]).ajuster(X, y, w)
    resultat["l2 retenu"] = meilleur[1]
    resultat["poids"] = dict(zip(NOMS_TRAITS + ["biais"], [round(v, 3) for v in c.w.tolist()]))
    for f, ets in tests.items():
        resultat[f] = evaluer(c, ets)
        regle = evaluer(RegleDeLaClasse(), ets)
        for b in regle:
            resultat[f][b]["vert de la plus grande classe juste (témoin sans apprentissage)"] = regle[b]["vert du critique juste"]
        for b in (1000, 10_000):
            resultat[f][f"abstention (budget {b})"] = abstention(c, ets, b)
    resultat["abstention, validation croisée (budget d'entraînement)"] = _abstention_croisee(train, a["budget_train"], meilleur[1])
    if a.get("ablation"):
        # chaque trait retiré à son tour (remplacé par sa moyenne d'entraînement) : ce que le critique perd sans lui
        abl = {}
        for i, nom in enumerate(NOMS_TRAITS):
            c2 = Critique(c.l2)
            c2.mu, c2.sd, c2.w = c.mu, c.sd, c.w.copy()
            c2.w[i] = 0.0
            abl[nom] = {f: evaluer(c2, ets, (1000,))[1000]["vert du critique juste"] for f, ets in tests.items()}
        resultat["ablation (budget 1000)"] = abl
    (DONNEES / "critique.json").write_text(json.dumps(c.etat(), ensure_ascii=False, indent=1), encoding="utf-8")
    MESURES.mkdir(parents=True, exist_ok=True)
    nom = a.get("sortie") or "critique"
    (MESURES / f"{nom}.bilan.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resultat, ensure_ascii=False, indent=1), flush=True)
    return resultat


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("collecter")
    x.add_argument("--source", choices=("solveur", "faisceau"), default="solveur")
    x.add_argument("--cote", default="train")
    x.add_argument("--budget", type=int, default=1000)
    x.add_argument("--verts-max", type=int, default=40)
    x.add_argument("--temps", type=float, default=90.0)
    x.add_argument("--nom", default="marcheur-code-c4b-enonce-locaux")
    x.add_argument("--largeur", type=int, default=32)
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--ouvriers", type=int, default=3)
    x.add_argument("--sortie", default=None)
    x.add_argument("--seulement-verts-de", default=None, help="fichier de résultats : ne refaire que les tâches qui y ont un vert")
    x = sous.add_parser("etiqueter")
    x.add_argument("--fichier", required=True)
    x = sous.add_parser("mesurer")
    x.add_argument("--train", nargs="+", required=True)
    x.add_argument("--validation", nargs="*", default=[])
    x.add_argument("--test", nargs="+", required=True)
    x.add_argument("--budget-train", type=int, default=1000)
    x.add_argument("--ablation", action="store_true")
    x.add_argument("--sortie", default=None)
    a = vars(p.parse_args())
    if a["commande"] == "collecter":
        collecter(a)
    elif a["commande"] == "etiqueter":
        etiqueter(a["fichier"])
    else:
        mesurer(a)


if __name__ == "__main__":
    main()
