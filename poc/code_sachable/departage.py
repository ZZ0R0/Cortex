"""Lot 3 de PLAN-RAISONNEMENT, point 1 : le DÉPARTAGE APPRIS des verts du concours, et le refus.

À quoi ça sert. Le concours du lot 2 (`concours.py`) départage les verts d'une tâche par un ORDRE FIXE de critères : le moins de violations
de la batterie, la sorte attendue, pas de littéral recopié, le moins d'exceptions, puis, entre les classes, le plus haut relecteur (mots de
l'énoncé dans les noms appelés), le plus petit coût, le moins de constantes hors énoncé, la plus grande masse. Un critère placé avant un
autre l'emporte toujours, quelle que soit la force de l'autre. MBPP 502 (« find remainder of two numbers », `def find(n, m):`, tests
`find(3, 3) == 0`, `find(10, 3) == 1`, `find(16, 5) == 1`) : `math.remainder(n, m)` (I1) a le relecteur 1 (« remainder ») et `n % m` le
relecteur 0 ; le relecteur passe avant tout le reste, `math.remainder` est rendu ; il est faux (`math.remainder(7, 4)` = −1.0, `7 % 4` = 3),
alors que `n % m` est aussi un composé vu dans 17 fonctions d'entraînement et coûte autant. Ici, chaque classe de verts reçoit un SCORE,
une somme pondérée de ses traits, dont les poids sont appris sur des classes dont on connaît le verdict.

Définitions, sur des cas réels.
- **Une classe** (comme au lot 2) : les verts d'une tâche qui rendent les mêmes valeurs sur les 200 entrées tirées sans la référence.
- **Les traits d'une classe** (`caracteristiques`, liste `NOMS`) : ceux du lot 2 (violations de la batterie d'I6, sorte attendue,
  littéral recopié, exceptions, relecteur, coût, constantes hors énoncé, masse, fréquence du corpus, sources) et ceux du lot 3
  (`traits_lot3`) : violations de la **batterie riche** sur les **entrées cohérentes** et part des exceptions sur ces entrées
  (`batterie_riche.py`) ; **invariance** (la sortie change quand la liste en argument est retournée alors que l'énoncé annonce un
  agrégat) ; **accord sur les entrées tirées** (pour chaque entrée, la part des AUTRES classes qui rendent la même valeur que la classe,
  moyennée sur les entrées : une classe qui ne diffère de la plupart des autres que sur quelques entrées a un accord haut) ; **littéral
  d'exemple** (le programme écrit un littéral des exemples absent de l'énoncé sans exemples : `max(7.5, a - h)` pour HumanEval 45) ;
  nombre d'assertions visibles. Chaque trait est aussi donné RELATIVEMENT à la tâche (coût − plus petit coût de la tâche ; relecteur −
  plus haut relecteur de la tâche…) : c'est la différence entre classes d'une même tâche qui départage.
- **Le score** (`choisir`) : s(c) = w · x(c), x = les traits standardisés ; la classe de plus haut score est rendue, et dans la classe le
  programme le plus simple (le moins de nœuds). Les poids w sont appris par un **logit conditionnel** : sur chaque tâche d'entraînement à
  au moins deux classes dont une juste, la probabilité softmax des classes justes est maximisée (pénalité L2). Une seconde régression
  logistique (pointwise, même traits) donne P(juste | classe), pour le refus (`SEUIL_REFUS`).
- **Les données** : les classes de verts de MBPP TRAIN (372 tâches, bases sans les références de MBPP train) et d'un échantillon de la
  fabrique d'I4 (tâches du corpus, base des composés sans les fonctions de la fabrique), chacune en deux formes : telle quelle (trois
  assertions) et **à un exemple** (`exemples.tache_a_un_exemple` : la forme de HumanEval). Le verdict de chaque classe est celui du juge
  strict de C4c (≥ 200 entrées, comparaison à la référence). Collecte : `collecter` (commande `collecter`).
- **Le refus** (`est_refuse`, lot 3 point 3) : un vert qui contredit la batterie riche sur une entrée cohérente, ou (tâche à un seul
  exemple) qui écrit un littéral de l'exemple absent de l'énoncé, est retiré ; si aucun vert ne reste, la tâche n'a pas de réponse. Le
  refus par les exceptions (`batterie_riche.SEUIL_EXCEPTIONS`) est coupé par défaut.

INTERFACE :
- `traits_lot3(tache, tr, comp, bac, programmes, entrees)` : ajoute à chaque vert de `tr` (traits du lot 2, `concours.traits`) les clés
  « vriches », « exc_coh », « coherentes », « invariance », « accord », « litt_exemple », « n_tests ».
- `est_refuse(trait) -> bool`
- `choisir(tr, regle="appris") -> (indice dans tr | None, P(juste) du gagnant)` : « appris » = le modèle `MODELE` ; « appris:<chemin> » =
  un autre fichier de poids.
- `BacQuiRefuse(bac, tache)` : l'enveloppe du bac pour la recherche d'I2 sous `--refus` (un vert refusé lui est rendu rouge).
- Commandes : `python -m code_sachable.departage collecter --jeu mbpp-train|mbpp-validation|fabrique [--un-exemple] [--limite N]` ;
  `… entrainer` (validation croisée par tâche sur tout ce qui est collecté côté entraînement, écrit `MODELE`) ;
  `… valider` (la validation de MBPP : règle du lot 2 contre le score appris, recomposé devant la recherche d'I2).
Option qui l'active : `systeme.py lancer --concours --departage appris` (avec `--refus` pour le refus).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot3"
MODELE = DONNEES / "departage.json"
SEUIL_REFUS: float | None = None          # P(juste) du gagnant sous laquelle il est refusé (None : pas de refus par le score)
FABRIQUE_ECHANTILLON = 700                # tâches du corpus de la fabrique prises pour la collecte (graine fixe, voir `taches_de_la_fabrique`)


# ═══════════════════════════════ 1. les traits du lot 3 ═══════════════════════════════

def _accords(cles: list[list[str]]) -> list[float]:
    """Par programme, l'accord moyen de sa classe avec les autres classes (voir l'en-tête) ; 1 quand il n'y a qu'une classe."""
    par_classe: dict = {}
    for i, c in enumerate(cles):
        par_classe.setdefault(tuple(c), []).append(i)
    classes = list(par_classe)
    if len(classes) < 2:
        return [1.0] * len(cles)
    n = min(len(c) for c in classes) if classes else 0
    acc = {}
    for c in classes:
        if n == 0:
            acc[c] = 1.0
            continue
        s = 0.0
        for k in range(n):
            s += sum(1 for d in classes if d is not c and d[k] == c[k]) / (len(classes) - 1)
        acc[c] = s / n
    return [acc[tuple(c)] for c in cles]


def litteral_d_exemple(tache: dict, programme: str) -> int:
    """Le nombre de littéraux du programme (hors 0, 1, chaîne vide, booléens) écrits dans les assertions visibles ou les exemples, et
    absents de l'énoncé (sans ses exemples). HumanEval 45 : `max(7.5, a - h)` → 1 ; `a / 2 * h` → 0."""
    import ast
    from code_sachable.exemples import litteraux_des_exemples
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 0
    lit = set(tache.get("litteraux_exemples") or litteraux_des_exemples(tache))
    enonce = (tache.get("enonce") or "").lower()
    n = 0
    for c in ast.walk(arbre):
        if isinstance(c, ast.Constant) and not isinstance(c.value, bool) and c.value not in (0, 1, "", None):
            if repr(c.value) in lit and str(c.value).lower() not in enonce:
                n += 1
    return n


def traits_lot3(tache: dict, tr: list[dict], comp: dict, bac, programmes: list[str], entrees: list) -> list[dict]:
    """Ajoute les traits du lot 3 à chaque vert (même ordre que `programmes` et `comp`) ; voir l'en-tête."""
    from code_sachable import batterie_riche as br
    from code_sachable.concours import comportements_lot
    masque = br.masque_coherent(tache, comp["appels"])
    vr = br.violations_riches(tache, comp, masque=masque)
    ec = br.exceptions_coherentes(comp, masque)
    acc = _accords(comp["cles"])
    inv = [0] * len(tr)
    appels_p, origine = br.entrees_permutees(tache, entrees or [])
    if appels_p and programmes:
        try:
            cp = comportements_lot(tache, programmes, bac, [(a, "permutée") for a in appels_p])
            inv = [br.violations_d_invariance(comp["cles"][j], cp["cles"][j], origine) for j in range(len(programmes))]
        except Exception:  # noqa: BLE001 — l'invariance n'est qu'un trait
            pass
    n_tests = len(tache.get("tests") or [])
    attendu = br.type_commun_attendu(tache)
    for j, x in enumerate(tr):
        x.update(vriches=vr[j], exc_coh=round(ec[j], 4), coherentes=sum(masque), invariance=inv[j], accord=round(acc[j], 4),
                 litt_exemple=litteral_d_exemple(tache, programmes[j]), n_tests=n_tests,
                 type_ecart=round(br.ecart_de_type(tache, comp["valeurs"][j], attendu), 4))
    return tr


def completer_traits(ligne: dict) -> dict:
    """Une ligne collectée avant l'ajout d'un trait (« type_ecart ») : le trait recalculé sur les valeurs gardées de chaque classe
    (coupées à 160 caractères ; une valeur coupée n'est pas comptée)."""
    from code_sachable import batterie_riche as br
    det = ligne.get("details") or []
    if not det or all("type_ecart" in x for x in det):
        return ligne
    t = {"entree": None, "tests": ligne.get("tests") or [], "enonce": ligne.get("enonce")}
    if t["tests"]:
        import ast
        try:
            a = ast.parse(t["tests"][0]).body[0].test
            f = a.left if isinstance(a, ast.Compare) else a
            t["entree"] = f.func.id if isinstance(f, ast.Call) and isinstance(f.func, ast.Name) else None
        except Exception:  # noqa: BLE001
            pass
    attendu = br.type_commun_attendu(t) if t["entree"] else None
    for x in det:
        c = (ligne.get("classes") or {}).get(str(x["classe"]))
        x.setdefault("type_ecart", round(br.ecart_de_type(t, c["valeurs"], attendu), 4) if c and attendu else 0.0)
    return ligne


def est_refuse(x: dict) -> bool:
    """Le refus d'un vert par ses traits du lot 3 (voir l'en-tête ; seuils de `batterie_riche`)."""
    from code_sachable import batterie_riche as br
    if "vriches" not in x:
        return False
    return ((br.REFUS_PAR_BATTERIE and x["vriches"] > 0) or x["exc_coh"] > br.SEUIL_EXCEPTIONS
            or (br.REFUS_LITTERAL_UN_EXEMPLE and x.get("n_tests", 3) <= 1 and x.get("litt_exemple", 0) > 0))


# ═══════════════════════════════ 2. les traits d'une classe ═══════════════════════════════

NOMS = ("viol>0", "viol_rel", "vriche>0", "type_ok", "magique", "cst", "cst_rel", "exc", "exc_rel", "exc_coh", "relu", "relu_rel",
        "relu_max", "cout", "cout_rel", "cout_min", "masse_rel", "log_membres", "n_sources", "src_compositions", "src_effets",
        "src_composes", "src_recherche", "freq_mots", "freq_connu", "freq_ordre", "ordre", "accord", "accord_rel", "invariance>0",
        "rang_rel", "litt_ex", "type_ecart", "type_ecart_rel", "un_ex*cst", "un_ex*litt_ex", "un_ex*cout_rel", "un_ex*relu_rel",
        "un_ex*masse_rel", "un_ex*accord_rel", "relu_rel*effets", "log_compte_corpus", "relu>0*effets")


def classes_de(tr: list[dict]) -> list[list[int]]:
    """Les indices des verts de chaque classe, dans l'ordre de leur premier vert."""
    par: dict = {}
    for k, x in enumerate(tr):
        par.setdefault(str(x["classe"]), []).append(k)
    return list(par.values())


def caracteristiques(tr: list[dict]) -> tuple[list[list[int]], list[list[float]]]:
    """(classes, traits de chaque classe dans l'ordre de `NOMS`) pour les verts `tr` d'une tâche."""
    cl = classes_de(tr)
    n = len(tr)

    def agg(ks):
        xs = [tr[k] for k in ks]
        return {
            "viol": min(x["violations"] for x in xs),
            "vriche": min(x.get("vriches", 0) for x in xs),
            "type_ok": any(x["type_ok"] for x in xs),
            "magique": all(x["magique"] for x in xs),
            "cst": min(x.get("constantes", 0) for x in xs),
            "exc": min(x["exceptions"] for x in xs),
            "exc_coh": min(x.get("exc_coh", x["exceptions"]) for x in xs),
            "relu": max(x.get("relecteur", 0) for x in xs),
            "cout": min(x["cout"] for x in xs),
            "masse": sum(2.0 ** -min(x["cout"], 30) for x in xs),
            "membres": len(xs),
            "sources": {s for x in xs for s in x["sources"]},
            "freq": max((tuple(x["frequence"]) + (0, 0, 0))[:3] for x in xs),
            "compte": max((tuple(x["frequence"]) + (0, 0, 0))[1] for x in xs),
            "ordre": any(x.get("ordre", 1) for x in xs),
            "accord": max(x.get("accord", 1.0) for x in xs),
            "inv": min(x.get("invariance", 0) for x in xs),
            "rang": min(ks) / max(1, n - 1),
            "litt": min(x.get("litt_exemple", 0) for x in xs),
            "un_ex": int(xs[0].get("n_tests", 3) <= 1),
            "tecart": min(x.get("type_ecart", 0.0) for x in xs),
        }

    a = [agg(ks) for ks in cl]
    mv = min(x["viol"] for x in a)
    mc = min(x["cst"] for x in a)
    me = min(x["exc"] for x in a)
    mr = max(x["relu"] for x in a)
    mco = min(x["cout"] for x in a)
    mm = max(x["masse"] for x in a) or 1.0
    ma = max(x["accord"] for x in a)
    mt = min(x["tecart"] for x in a)
    X = []
    for x in a:
        cout = min(x["cout"], 12)
        cout_rel = min(x["cout"] - mco, 6)
        relu_rel = x["relu"] - mr
        cst = min(x["cst"], 3)
        litt = min(x["litt"], 3)
        masse_rel = x["masse"] / mm
        accord_rel = x["accord"] - ma
        u = x["un_ex"]
        X.append([
            float(x["viol"] > 0), math.log1p(x["viol"]) - math.log1p(mv), float(x["vriche"] > 0), float(x["type_ok"]),
            float(x["magique"]), cst, min(x["cst"] - mc, 3), x["exc"], x["exc"] - me, x["exc_coh"], min(x["relu"], 3), relu_rel,
            float(relu_rel == 0), cout, cout_rel, float(cout_rel == 0), masse_rel, math.log1p(x["membres"]), len(x["sources"]),
            float("compositions" in x["sources"]), float("effets" in x["sources"]), float("composes" in x["sources"]),
            float("recherche" in x["sources"]), min(x["freq"][0], 5), float(x["freq"][1] > 0), float(x["freq"][2] > 0),
            float(x["ordre"]), x["accord"], accord_rel, float(x["inv"] > 0), x["rang"], litt, x["tecart"], x["tecart"] - mt,
            u * cst, u * litt, u * cout_rel,
            u * relu_rel, u * masse_rel, u * accord_rel, relu_rel * float("effets" in x["sources"]),
            math.log1p(max(0, x["compte"])), float(x["relu"] > 0 and "effets" in x["sources"])])
    return cl, X


# ═══════════════════════════════ 3. le modèle ═══════════════════════════════

_MODELES: dict = {}


def charger(chemin: Path | str | None = None) -> dict | None:
    chemin = Path(chemin or MODELE)
    if str(chemin) not in _MODELES:
        _MODELES[str(chemin)] = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None
    return _MODELES[str(chemin)]


def _sigmoide(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, z))))


def scores(modele: dict, X: list[list[float]]) -> tuple[list[float], list[float]]:
    """(score de choix, P(juste)) de chaque classe."""
    mu, sd = modele["moyennes"], modele["ecarts"]
    w, v, b = modele["poids_choix"], modele["poids_proba"], modele["biais_proba"]
    s, p = [], []
    for x in X:
        z = [(xi - m) / e for xi, m, e in zip(x, mu, sd)]
        s.append(sum(wi * zi for wi, zi in zip(w, z)))
        p.append(_sigmoide(b + sum(vi * zi for vi, zi in zip(v, z))))
    return s, p


def filtres_du_lot2(tr: list[dict]) -> list[int]:
    """Les indices des verts que les FILTRES de la règle du lot 2 gardent (chacun n'écarte que s'il reste un vert) : le moins de
    violations de la batterie d'I6, la sorte attendue, pas de littéral recopié, les exceptions à moins de 5 points de la plus petite
    part. Le score appris (avec `filtres`) ne départage que ces verts : il remplace l'ORDRE des critères entre classes, pas les filtres."""
    from code_sachable.concours import EXCEPTIONS_ECART
    ind = list(range(len(tr)))

    def filtre(f):
        nonlocal ind
        g = [k for k in ind if f(k)]
        ind = g or ind
    m = min(tr[k]["violations"] for k in ind)
    filtre(lambda k: tr[k]["violations"] == m)
    filtre(lambda k: tr[k]["type_ok"])
    filtre(lambda k: not tr[k]["magique"])
    me = min(tr[k]["exceptions"] for k in ind)
    filtre(lambda k: tr[k]["exceptions"] < me + EXCEPTIONS_ECART)
    return ind


def preparer(tr: list[dict], filtres: bool) -> tuple[list[int], list[list[int]], list[list[float]]]:
    """(indices gardés dans `tr`, classes en indices de `tr`, traits des classes) — après les filtres du lot 2 si `filtres`."""
    garde = filtres_du_lot2(tr) if filtres else list(range(len(tr)))
    sous = [tr[k] for k in garde]
    cl, X = caracteristiques(sous)
    return garde, [[garde[k] for k in ks] for ks in cl], X


def choisir(tr: list[dict], regle: str = "appris") -> tuple[int | None, float]:
    """(indice dans `tr` du vert rendu, P(juste) de sa classe) par le score appris ; sans modèle écrit, la règle du lot 2 (P = 1)."""
    if not tr:
        return None, 0.0
    if regle.startswith("appris4"):
        from code_sachable.departage_lot4 import choisir as choisir4      # lot 4 : traits et contraintes de signe en plus
        return choisir4(tr, regle)
    chemin = regle.split(":", 1)[1] if ":" in regle else None
    m = charger(chemin)
    if m is None:
        from code_sachable.concours import REGLE, departager_traits
        return departager_traits(tr, REGLE), 1.0
    _, cl, X = preparer(tr, bool(m.get("filtres")))
    s, p = scores(m, X)
    i = max(range(len(cl)), key=lambda c: (s[c], -cl[c][0]))
    k = min(cl[i], key=lambda k: (tr[k]["noeuds"], k))
    return k, p[i]


def _standardiser(X):
    import numpy as np
    X = np.asarray(X, dtype=float)
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-9] = 1.0
    return mu, sd


def ajuster(taches: list[dict], l2: float = 0.3, iterations: int = 600, l2_proba: float = 0.3, garder: tuple | None = None) -> dict:
    """Les poids du logit conditionnel (choix) et de la régression logistique (P(juste)) sur `taches` = [{"X": [[…]], "y": [0/1]}].
    `garder` : les noms des traits employés (les autres ont un poids nul) ; None : tous."""
    import numpy as np
    tout = [x for t in taches for x in t["X"]]
    mu, sd = _standardiser(tout)
    d = len(mu)
    masque = np.array([1.0 if garder is None or n in garder else 0.0 for n in NOMS])
    Z = [(np.asarray(t["X"], float) - mu) / sd * masque for t in taches]
    Y = [np.asarray(t["y"], float) for t in taches]
    # le choix : seulement les tâches à au moins 2 classes et au moins une juste
    utiles = [(z, y) for z, y in zip(Z, Y) if len(y) >= 2 and y.sum() > 0 and y.sum() < len(y)]
    w = np.zeros(d)
    m1, m2 = np.zeros(d), np.zeros(d)
    pas = 0.05
    for it in range(1, iterations + 1):
        g = l2 * w
        for z, y in utiles:
            s = z @ w
            s = s - s.max()
            e = np.exp(s)
            p = e / e.sum()
            q = (p * y) / max((p * y).sum(), 1e-12)          # la loi des classes justes sous le modèle
            g -= (z.T @ (q - p))
        g /= max(1, len(utiles))
        m1 = 0.9 * m1 + 0.1 * g
        m2 = 0.999 * m2 + 0.001 * g * g
        w -= pas * (m1 / (1 - 0.9 ** it)) / (np.sqrt(m2 / (1 - 0.999 ** it)) + 1e-8)
    # la probabilité : régression logistique sur toutes les classes
    Zt = np.vstack(Z) if Z else np.zeros((0, d))
    Yt = np.concatenate(Y) if Y else np.zeros(0)
    v, b = np.zeros(d), 0.0
    m1, m2, mb1, mb2 = np.zeros(d), np.zeros(d), 0.0, 0.0
    for it in range(1, iterations + 1):
        p = 1 / (1 + np.exp(-(Zt @ v + b)))
        gv = Zt.T @ (p - Yt) / max(1, len(Yt)) + l2_proba * v / max(1, len(Yt)) * 50
        gb = float((p - Yt).mean()) if len(Yt) else 0.0
        m1 = 0.9 * m1 + 0.1 * gv
        m2 = 0.999 * m2 + 0.001 * gv * gv
        mb1 = 0.9 * mb1 + 0.1 * gb
        mb2 = 0.999 * mb2 + 0.001 * gb * gb
        v -= pas * (m1 / (1 - 0.9 ** it)) / (np.sqrt(m2 / (1 - 0.999 ** it)) + 1e-8)
        b -= pas * (mb1 / (1 - 0.9 ** it)) / (math.sqrt(mb2 / (1 - 0.999 ** it)) + 1e-8)
    return {"noms": list(NOMS), "moyennes": [float(x) for x in mu], "ecarts": [float(x) for x in sd],
            "poids_choix": [float(x) for x in w], "poids_proba": [float(x) for x in v], "biais_proba": float(b),
            "l2": l2, "iterations": iterations, "taches_choix": len(utiles), "classes": int(len(Yt)),
            "garder": list(garder) if garder else None}


# ═══════════════════════════════ 4. l'enveloppe du bac pour le refus dans la recherche ═══════════════════════════════

class BacQuiRefuse:
    """À quoi ça sert : refuser un vert de la recherche d'I2 sans modifier son code (lot 3, `--refus` sans l'accord).
    Exemple : la recherche trouve `v1 = a + 0` / `return v1` pour « find minimum of two numbers » ; il contredit « minimum » sur une entrée
    cohérente : il est rendu « rouge » à la recherche, qui continue, et la raison est notée dans `refus`.
    Ce qu'elle fait : tant que `actif` est faux (pendant le concours), tout passe au vrai bac ; ensuite, `tester` exécute les tests sans
    arrêt au premier vert, et chaque vert qui n'est pas dans `acceptes` passe par `batterie_riche.verdict_de_refus` (200 entrées tirées).
    Le reste (`appels`, `delai`…) est délégué au vrai bac."""

    def __init__(self, bac, tache: dict):
        object.__setattr__(self, "_refus_interne", bac)
        object.__setattr__(self, "_tache", tache)
        object.__setattr__(self, "actif", False)
        object.__setattr__(self, "acceptes", set())
        object.__setattr__(self, "refus", [])

    def __getattr__(self, nom):
        return getattr(self._refus_interne, nom)

    def __setattr__(self, nom, v):
        if nom in ("actif", "acceptes", "refus"):
            object.__setattr__(self, nom, v)
        else:
            setattr(self._refus_interne, nom, v)

    def tester(self, programmes, tests, setup="", arret_au_premier_vert=False):
        bac = self._refus_interne
        if not self.actif:
            return bac.tester(programmes, tests, setup, arret_au_premier_vert=arret_au_premier_vert)
        res = bac.tester(programmes, tests, setup, arret_au_premier_vert=False)
        from code_sachable.batterie_riche import verdict_de_refus
        sortie = []
        for p, (etat, typ) in zip(programmes, res):
            if etat == "vert" and p not in self.acceptes:
                try:
                    v = verdict_de_refus(self._tache, p, bac)
                except Exception:  # noqa: BLE001 — un refus qui échoue n'écarte pas le vert
                    v = {"refus": False}
                if v["refus"]:
                    self.refus.append(v["raison"])
                    sortie.append(("rouge", "vert refusé (lot 3)"))
                    continue
                self.acceptes.add(p)
            sortie.append((etat, typ))
            if arret_au_premier_vert and etat == "vert":
                break                  # comme le vrai bac : la liste s'arrête au premier vert (accepté)
        return sortie


# ═══════════════════════════════ 5. la collecte (développement : MBPP train, validation, fabrique) ═══════════════════════════════

def taches_de_la_fabrique(n: int = FABRIQUE_ECHANTILLON, debut: int = 0) -> list[dict]:
    """n tâches du corpus de la fabrique d'I4 dont la référence s'écrit en une expression (`exprimable`), dans l'ordre d'une empreinte
    de leur identifiant (graine fixe)."""
    from code_sachable.fabrique import lire_taches
    ts = [t for t in lire_taches("corpus") if t.get("exprimable") and t.get("reference_verte", True)]
    ts.sort(key=lambda t: hashlib.blake2b(("lot3:" + t["id"]).encode(), digest_size=8).hexdigest())
    return ts[debut:debut + n]


def _taches_du_jeu(jeu: str, limite: int | None, ids: list[str] | None) -> list[dict]:
    from code_sachable.recherche_valeurs import _taches
    if jeu == "fabrique":
        ts = taches_de_la_fabrique()
    elif jeu.startswith("mbpp-"):
        ts = _taches("mbpp-full", jeu.split("-", 1)[1], None)
    else:
        raise ValueError(jeu)
    if ids:
        ts = [t for t in ts if t["id"] in set(ids)]
    return ts[:limite]


def _oracle(jeu: str, ids: set) -> dict:
    if jeu == "fabrique":
        from code_sachable.fabrique import lire_oracles
        return lire_oracles(ids)
    from code_sachable.juge_strict import lire_oracle
    return lire_oracle("mbpp-full")


def _empreinte(c: str) -> str:
    return hashlib.blake2b(c.encode(), digest_size=5).hexdigest()


def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.recherche_valeurs import _borner_memoire
    _borner_memoire()
    import code_sachable.compositions as cm
    from code_sachable import composes
    from code_sachable.bac import Bac
    from code_sachable.concours import concourir, est_vert
    from code_sachable.exemples import tache_a_un_exemple
    from code_sachable.juge_strict import juger_strict
    jeu = a["jeu"]
    if jeu == "mbpp-train":
        cm._CONNUES[:] = [{}]                                # ni les compositions justes de MBPP train
        composes.utiliser_base(composes.CHEMIN_SANS_MBPP)    # ni les gabarits pris dans ses références
    elif jeu == "fabrique":
        composes.utiliser_base(composes.CHEMIN_SANS_FABRIQUE)
    ts = [t for k, t in enumerate(_taches_du_jeu(jeu, a.get("limite"), a.get("ids"))) if k % ouvriers == rang]
    oracle = _oracle(jeu, {t["id"] for t in ts})
    with Bac(delai=0.5) as bac, gzip.open(chemin, "wt", encoding="utf-8") as f:
        for t in ts:
            t_juge = t
            if a.get("un_exemple"):
                t = tache_a_un_exemple(t)
                if t is None:
                    continue
            ligne = {"id": t_juge["id"], "jeu": jeu, "un_exemple": bool(a.get("un_exemple")),
                     "exemples_a_part": not a.get("sans_exemples_a_part")}
            # lot 4 : les sources « corps » et « boucles » (la tâche elle-même retirée ; pour la fabrique, aussi le texte de son corps,
            # que le corpus court de C4 recopie sous un autre identifiant)
            exclure = {t_juge["id"]}
            if a.get("k_corps") and jeu == "fabrique":
                from code_sachable.corps import corps_d_une_fonction
                x = corps_d_une_fonction(t_juge.get("code") or "", t_juge["entree"])
                if x:
                    exclure.add(x[0])
            try:
                c = concourir(t, bac, a["k_compositions"], a["k_effets"], a["k_composes"], 200, garder_comp=True,
                              exemples_a_part=not a.get("sans_exemples_a_part"), traits_lot3=True,
                              k_corps=int(a.get("k_corps") or 0), k_boucles=int(a.get("k_boucles") or 0), exclure=exclure)
            except Exception as x:  # noqa: BLE001
                ligne["erreur"] = f"{type(x).__name__}: {x}"[:300]
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                continue
            verdicts = {}
            for x in sorted(c["details"], key=lambda d: (d["noeuds"], d["rang_global"])):
                if x["classe"] in verdicts:
                    continue
                p = c["proposes"][x["rang_global"]]["programme"]
                try:
                    js = juger_strict(t_juge, p, bac, oracle[t_juge["id"]]) if t_juge["id"] in oracle else {"juste_strict": None}
                except Exception as er:  # noqa: BLE001
                    js = {"juste_strict": None, "erreur": str(er)[:100]}
                verdicts[x["classe"]] = js.get("juste_strict")
            comp = c.get("comp") or {}
            classes = {}
            for j, x in enumerate(c["details"]):
                x["juste_strict"] = verdicts.get(x["classe"])
                x["classe"] = str(x["classe"])
                if x["classe"] not in classes and comp:
                    classes[x["classe"]] = {"cles": [_empreinte(k) for k in comp["cles"][j]],
                                            "valeurs": [(v[:160] if isinstance(v, str) else None) for v in comp["valeurs"][j]]}
            ligne.update(proposes=[{k: p[k] for k in ("source", "sources", "rang", "cout", "programme")} for p in c["proposes"]],
                         verts=c["verts"], details=c["details"], secondes=c["secondes"], stats=c["stats"],
                         appels=[x[:300] for x in (comp.get("appels") or [])], classes=classes, enonce=t.get("enonce"),
                         tests=t.get("tests"))
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            f.flush()


def nom_de_collecte(a: dict) -> str:
    return (a.get("sortie") or f"concours-{a['jeu']}" + ("-un-exemple" if a.get("un_exemple") else "")
            + ("-sans-exemples-a-part" if a.get("sans_exemples_a_part") else "") + (f"-l{a['limite']}" if a.get("limite") else ""))


def collecter(a: dict) -> Path:
    import multiprocessing as mp
    global DONNEES
    if a.get("dossier"):                         # lot 4 : la collecte écrite ailleurs (`data/raisonnement/<dossier>/`)
        DONNEES = RACINE_POC / "data" / "raisonnement" / a["dossier"]
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = nom_de_collecte(a)
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        ch = str(DONNEES / f"{nom}.part{r}.jsonl.gz")
        chemins.append(ch)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, ch))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    lignes = []
    for ch in chemins:
        with gzip.open(ch, "rt", encoding="utf-8") as f:
            lignes.extend(json.loads(l) for l in f)
    lignes.sort(key=lambda r: r["id"])
    sortie = DONNEES / f"{nom}.jsonl.gz"
    with gzip.open(sortie, "wt", encoding="utf-8") as f:
        for r in lignes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for ch in chemins:
        Path(ch).rename(ch + ".fait")          # gardés, renommés (consigne : rien n'est supprimé dans poc/data)
    return sortie


def lire_collecte(chemin: Path) -> list[dict]:
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        return [completer_traits(json.loads(l)) for l in f]


# ═══════════════════════════════ 6. l'entraînement et sa mesure ═══════════════════════════════

K_DEFAUT = {"compositions": 20, "effets": 5, "composes": 10}


def verts_retenus(ligne: dict, k: dict | None = K_DEFAUT) -> list[dict]:
    """Les traits des verts d'une ligne collectée dont le proposé est de rang ≤ k dans sa source (la configuration 20 / 5 / 10)."""
    out = []
    for x in ligne.get("details") or []:
        p = ligne["proposes"][x["rang_global"]]
        if k is None or (p["source"] in k and p["rang"] <= k[p["source"]]):
            out.append(dict(x, sources=[s for s in p["sources"] if k is None or s in k]))
    return out


def exemple_d_entrainement(tr: list[dict], filtres: bool = False) -> dict | None:
    if not tr or any(x.get("juste_strict") is None for x in tr):
        return None
    _, cl, X = preparer(tr, filtres)
    y = [int(bool(tr[ks[0]]["juste_strict"])) for ks in cl]
    return {"X": X, "y": y, "cl": cl}


def _plis(groupes: list[str], k: int = 5) -> list[int]:
    return [int(hashlib.blake2b(("pli:" + g).encode(), digest_size=4).hexdigest(), 16) % k for g in groupes]


def evaluer_regles(lignes: list[dict], modele_par_ligne, refus: bool = False) -> dict:
    """Par sous-ensemble (jeu, un exemple ou non) : tâches à vert, plafond, justes de la règle du lot 2, justes du score appris
    (`modele_par_ligne(i)` = le modèle à appliquer à la ligne i, celui du pli qui ne l'a pas vue) ; verts rendus faux de chacun."""
    from code_sachable.concours import REGLE, departager_traits
    out: dict = defaultdict(Counter)
    gagnees: dict = defaultdict(lambda: {"gagnées": [], "perdues": []})
    for i, r in enumerate(lignes):
        tr = verts_retenus(r)
        if not tr or any(x.get("juste_strict") is None for x in tr):
            continue
        cle = f"{r['jeu']}{' à un exemple' if r.get('un_exemple') else ''}"
        o = out[cle]
        o["tâches à vert"] += 1
        o["plafond"] += any(x["juste_strict"] for x in tr)
        j = departager_traits(tr, REGLE)
        o["règle du lot 2"] += bool(tr[j]["juste_strict"])
        o["règle du lot 2 : faux"] += not tr[j]["juste_strict"]
        m = modele_par_ligne(i)
        if m is not None:
            _, cl, X = preparer(tr, bool(m.get("filtres")))
            s, p = scores(m, X)
            c = max(range(len(cl)), key=lambda c: (s[c], -cl[c][0]))
            o["appris"] += bool(tr[cl[c][0]]["juste_strict"])
            o["appris : faux"] += not tr[cl[c][0]]["juste_strict"]
            ja, jr_ = bool(tr[cl[c][0]]["juste_strict"]), bool(tr[j]["juste_strict"])
            if ja != jr_:
                gagnees[cle]["gagnées" if ja else "perdues"].append(r["id"])
        if refus:
            jr = departager_traits(tr, REGLE, refus=True)
            if jr is None:
                o["règle + refus : refusées"] += 1
                o["règle + refus : refusées justes perdues"] += bool(tr[j]["juste_strict"])
            else:
                o["règle + refus"] += bool(tr[jr]["juste_strict"])
                o["règle + refus : faux"] += not tr[jr]["juste_strict"]
    return {k: dict(v, **({"appris contre la règle": gagnees[k]} if k in gagnees else {})) for k, v in out.items()}


def chemins_d_entrainement() -> list[Path]:
    return sorted(p for p in DONNEES.glob("concours-*.jsonl.gz") if ".part" not in p.name and "validation" not in p.name
                  and "sans-exemples-a-part" not in p.name)


def entrainer(l2: float = 0.3, plis: int = 5, ecrire: bool = True, garder: tuple | None = None, filtres: bool = False) -> dict:
    """La validation croisée par tâche (plis par identifiant de tâche : une tâche et sa forme à un exemple sont dans le même pli) sur
    toutes les collectes d'entraînement, puis le modèle final sur tout, écrit dans `MODELE`."""
    lignes = [r for ch in chemins_d_entrainement() for r in lire_collecte(ch) if "erreur" not in r]
    groupes = [r["id"] for r in lignes]
    pli = _plis(groupes, plis)
    exemples = [exemple_d_entrainement(verts_retenus(r), filtres) for r in lignes]
    modeles = []
    for f in range(plis):
        modeles.append(dict(ajuster([e for e, p in zip(exemples, pli) if e is not None and p != f], l2=l2, garder=garder),
                            filtres=filtres))
    cv = evaluer_regles(lignes, lambda i: modeles[pli[i]], refus=True)
    final = dict(ajuster([e for e in exemples if e is not None], l2=l2, garder=garder), filtres=filtres)
    final["validation croisée"] = cv
    final["collectes"] = [p.name for p in chemins_d_entrainement()]
    if ecrire:
        DONNEES.mkdir(parents=True, exist_ok=True)
        MODELE.write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
        _MODELES.clear()
    return final


RECHERCHE_VALIDATION = RACINE_POC / "data" / "raisonnement" / "assemblage-minuit" / "val-base.jsonl"


def valider(chemin_concours: Path, chemin_recherche: Path = RECHERCHE_VALIDATION, configurations: tuple | None = None,
            budget: int = 1000) -> dict:
    """MBPP validation RECOMPOSÉE sans relancer la recherche (comme `concours.combiner`) : pour chaque configuration (règle, refus), le
    gagnant du concours collecté si la règle en rend un ; sinon le premier vert de la recherche d'I2 (fichier `chemin_recherche`, la
    recherche seule du 3 novembre), au rang r + (nombre de proposés) ≤ budget ; sous `refus`, ce vert de la recherche passe par
    `batterie_riche.verdict_de_refus` (exécuté ici). Le report du lot 2 (`differer` : un gagnant qui viole la batterie d'I6 attend la
    recherche) est appliqué comme dans le système. Rend par configuration : justes stricts, verts rendus faux, refusées, et les tâches
    justes."""
    from code_sachable.bac import Bac
    from code_sachable.batterie_riche import verdict_de_refus
    from code_sachable.concours import REGLE, departager_traits
    from code_sachable.exemples import tache_a_un_exemple, vue_du_concours
    from code_sachable.recherche_valeurs import _taches
    configurations = configurations or ((REGLE, False), (REGLE, True), ("appris", False), ("appris", True))
    lignes = {r["id"]: r for r in lire_collecte(chemin_concours) if "erreur" not in r}
    un_ex = any(r.get("un_exemple") for r in lignes.values())
    rech = {}
    for l in open(chemin_recherche, encoding="utf-8"):
        r = json.loads(l)
        rech[r["id"]] = r
    taches = {t["id"]: t for t in _taches("mbpp-full", "validation", None)}
    refus_recherche: dict = {}
    out = {}
    with Bac(delai=0.5) as bac:
        for regle, refus in configurations:
            o = Counter()
            justes = []
            for tid, r in sorted(rech.items()):
                c = lignes.get(tid) or {}
                tr = verts_retenus(c) if c else []
                n = len(c.get("proposes") or [])
                j = departager_traits(tr, regle, refus) if tr else None
                premier = r.get("premier") if r.get("resolu") else None
                vert_r = None
                if premier is not None and premier["essayes"] + n <= budget and not un_ex:
                    vert_r = premier          # une tâche à un exemple : la recherche d'I2 n'a pas été relancée sur cette forme
                if vert_r is not None and refus:
                    if tid not in refus_recherche:
                        t = taches[tid]
                        t = vue_du_concours(tache_a_un_exemple(t) if un_ex else t)
                        refus_recherche[tid] = verdict_de_refus(t, vert_r["programme"], bac)["refus"]
                    if refus_recherche[tid]:
                        o["recherche refusée"] += 1
                        vert_r = None
                rendu = None
                if j is not None and tr[j]["violations"] > 0 and vert_r is not None:
                    rendu = ("recherche", bool(vert_r.get("juste_strict")))          # le report du lot 2
                elif j is not None:
                    rendu = ("concours", bool(tr[j].get("juste_strict")))
                elif vert_r is not None:
                    rendu = ("recherche", bool(vert_r.get("juste_strict")))
                elif tr and refus:
                    o["refusées"] += 1
                if rendu is None:
                    continue
                o["verts rendus"] += 1
                o[f"justes par {rendu[0]}"] += rendu[1]
                o["justes"] += rendu[1]
                o["faux"] += not rendu[1]
                if rendu[1]:
                    justes.append(tid)
            out[f"{regle}{' + refus' if refus else ''}"] = dict(o, taches_justes=justes)
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("collecter")
    c.add_argument("--jeu", required=True, choices=("mbpp-train", "mbpp-validation", "fabrique"))
    c.add_argument("--un-exemple", action="store_true")
    c.add_argument("--sans-exemples-a-part", action="store_true", help="témoin : le concours lit l'énoncé avec ses exemples (lot 2)")
    c.add_argument("--limite", type=int, default=None)
    c.add_argument("--ids", default=None)
    c.add_argument("--k-compositions", type=int, default=20)
    c.add_argument("--k-effets", type=int, default=5)
    c.add_argument("--k-composes", type=int, default=10)
    c.add_argument("--ouvriers", type=int, default=2)
    c.add_argument("--sortie", default=None)
    c.add_argument("--k-corps", type=int, default=0, help="lot 4 : candidats criblés des corps entiers (source « corps »)")
    c.add_argument("--k-boucles", type=int, default=0, help="lot 4 : boucles vertes gardées (source « boucles »)")
    c.add_argument("--dossier", default=None, help="lot 4 : dossier de sortie sous data/raisonnement/ (défaut : lot3)")
    e = sous.add_parser("entrainer")
    e.add_argument("--l2", type=float, default=0.3)
    e.add_argument("--plis", type=int, default=5)
    e.add_argument("--sans-ecrire", action="store_true")
    e.add_argument("--garder", default=None, help="noms des traits employés, séparés par des virgules (défaut : tous)")
    e.add_argument("--filtres", action="store_true", help="les filtres de la règle du lot 2 d'abord, le score entre les classes restantes")
    v = sous.add_parser("valider")
    v.add_argument("concours", help="collecte du concours sur MBPP validation (`collecter --jeu mbpp-validation`)")
    v.add_argument("--recherche", default=str(RECHERCHE_VALIDATION))
    v.add_argument("--seuil-refus", type=float, default=None)
    a = vars(p.parse_args())
    if a["commande"] == "valider":
        import code_sachable.departage as module      # lancé par `-m`, ce fichier est `__main__` : le seuil se pose sur le module importé
        module.SEUIL_REFUS = a["seuil_refus"]
        print(json.dumps(valider(Path(a["concours"]), Path(a["recherche"])), ensure_ascii=False, indent=1))
        return
    if a["commande"] == "collecter":
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        t0 = time.perf_counter()
        s = collecter(a)
        print(s, f"{time.perf_counter() - t0:.0f} s")
        print(json.dumps(evaluer_regles(lire_collecte(s), lambda i: charger(), refus=True), ensure_ascii=False, indent=1))
    elif a["commande"] == "entrainer":
        m = entrainer(a["l2"], a["plis"], not a["sans_ecrire"], tuple(a["garder"].split(",")) if a["garder"] else None, a["filtres"])
        print(json.dumps({k: m[k] for k in ("validation croisée", "taches_choix", "classes", "collectes")}, ensure_ascii=False,
                         indent=1))
        print(json.dumps(dict(zip(m["noms"], [round(x, 3) for x in m["poids_choix"]])), ensure_ascii=False))


if __name__ == "__main__":
    main()
