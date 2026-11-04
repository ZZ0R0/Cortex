"""Lot 4 de PLAN-RAISONNEMENT, point 4 (et le départage des sources neuves) : le score appris du lot 3 avec des CONTRAINTES DE SIGNE et
des traits en plus.

À quoi ça sert. À la passe du lot 3, MBPP 272 (« rear element extraction from list of tuples records », trois tests sur des triplets)
a été perdu : `[x[2] for x in test_list]` (faux sur un tuple de 2 ou 4 éléments) a battu `[x[-1] for x in test_list]` (juste). Une
des causes : le trait « littéral d'exemple » (le programme écrit un littéral des assertions visibles absent de l'énoncé ; le 2 de
`x[2]` est aussi celui de `(2, 'Varsha', 20)`) a reçu un poids POSITIF (+0,48 en unités standardisées) sur les tâches à trois
assertions : recopier un nombre des tests y rapportait des points (+1,20 pour `x[2]`). Ici :
- **la contrainte de signe** : les poids des traits « littéral d'exemple », « littéral d'exemple sur une tâche à un exemple » et
  « indice littéral » sont tenus ≤ 0 pendant l'apprentissage (gradient projeté : après chaque pas, un poids positif est ramené à 0) ;
- **un trait séparé, « indice littéral »** (`indice_litteral`) : le nombre d'indices entiers écrits en dur, de valeur absolue ≥ 2, qui ne
  sont pas des nombres de l'énoncé (`x[2]` → 1 ; `x[-1]`, `x[0]`, `x[1]` → 0). Un tel indice dit « la position 2 », qui ne vaut que pour
  la forme des tests ; un `-1` dit « le dernier », qui vaut pour toute longueur. MBPP 272 : 1 pour `x[2]`, 0 pour `x[-1]` ;
- **les sources neuves du lot 4** : « corps » (`corps.py`) et « boucles » (`boucles.py`) ont leur trait de source, et un programme de
  plusieurs instructions son nombre d'instructions relatif à la tâche (le coût du lot 2 vaut 99 pour tout corps qui n'est pas `return E`).

Définitions, sur des cas réels.
- **Les traits d'une classe** : les 43 de `departage.NOMS` (lot 3) et `NOMS_LOT4` : « indice_litt » (le plus petit des membres),
  « src_corps », « src_boucles » (un membre vient de cette source), « instr » (le plus petit nombre d'instructions des membres, borné à
  12), « instr_rel » (instr − le plus petit de la tâche, borné à 6), « seule_source_neuve » (la classe ne vient QUE des sources neuves).
- **Les deux modèles** (fichier `data/raisonnement/lot4/departage.json`) : comme au lot 3 (logit conditionnel pour le choix,
  régression logistique pour P(juste)), contraintes de signe `NEGATIFS`. « anciennes » : les 14 traits du lot 3 et l'indice littéral
  (`GARDER_ANCIENNES`), appris sur les classes des sources du lot 3 seules ; « complet » : tous (`GARDER`), appris sur toutes les classes.
- **La priorité** (règle « appris4 ») : s'il existe un vert des sources du lot 3, le modèle « anciennes » choisit parmi ceux-là seuls ;
  sinon le modèle « complet » choisit parmi les verts des sources neuves. Pourquoi : en validation croisée sur MBPP train, un seul score
  sur toutes les classes (« appris4-ensemble ») rend 108 justes contre 111 pour la priorité et 111 pour la règle du lot 2 ; les sources
  neuves gagnent surtout là où rien d'autre n'est vert. Avec `--corps` ou `--boucles`, un gagnant venu des seules sources neuves attend
  en plus la recherche d'I2 (`concours.solveur_concours`, réserve) : une tâche où le lot 3 trouvait un vert garde ce vert.
- **Les données** : les collectes du lot 3 sur la fabrique (telle quelle et à un exemple) et les collectes du lot 4 sur MBPP train
  (telle quelle et à un exemple) avec les sources « corps » et « boucles » (`departage.py collecter --jeu mbpp-train --k-corps 300
  --k-boucles 12 --dossier lot4`) ; à défaut des collectes du lot 4, celles du lot 3 sur MBPP train.

INTERFACE :
- `traits_texte(tache, programme) -> {"indice_litt", "instructions"}` (appelé par `concours.traits` pour chaque vert).
- `caracteristiques(tr) -> (classes, X)` (X dans l'ordre de `NOMS4`).
- `choisir(tr, regle="appris4") -> (indice | None, P(juste))` (appelé par `departage.choisir` quand la règle commence par « appris4 ») ;
  « appris4-ensemble » : un seul score sur tous les verts ; « appris4:<chemin> » lit un autre fichier de poids.
- `entrainer(l2=1.0, plis=5, ecrire=True)` : validation croisée par tâche, puis le modèle final ; `comparer()` : lot 3 contre lot 4 sur les
  mêmes plis.
- Ligne de commande : `python -m code_sachable.departage_lot4 entrainer` ; `… cas` (les contributions sur des cas écrits à la main).
Option : `systeme.py lancer --concours … --departage appris4`.
"""

from __future__ import annotations

import ast
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable import departage as d3  # noqa: E402

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot4"
MODELE = DONNEES / "departage.json"
NOMS_LOT4 = ("indice_litt", "src_corps", "src_boucles", "instr", "instr_rel", "seule_source_neuve")
NOMS4 = tuple(d3.NOMS) + NOMS_LOT4
# les 14 traits retenus au lot 3, et ceux du lot 4
GARDER_ANCIENNES = ("viol_rel", "vriche>0", "magique", "cst_rel", "exc_rel", "relu_rel", "cout_rel", "masse_rel", "freq_connu", "litt_ex",
                    "accord_rel", "type_ecart_rel", "un_ex*litt_ex", "un_ex*cst", "indice_litt")
GARDER = GARDER_ANCIENNES + tuple(n for n in NOMS_LOT4 if n != "indice_litt")
NEGATIFS = ("litt_ex", "un_ex*litt_ex", "indice_litt")
SOURCES_NEUVES = ("corps", "boucles")


# ═══════════════════════════════ 1. les traits ═══════════════════════════════

def indice_litteral(enonce: str, programme: str) -> int:
    """Le nombre d'indices entiers en dur de valeur absolue ≥ 2 (`x[2]`, `x[-3]`, bornes de tranche comprises) qui ne sont pas des
    nombres écrits dans l'énoncé. `[x[2] for x in L]` → 1 ; `[x[-1] for x in L]` → 0."""
    from code_sachable.compositions import constantes_de_l_enonce
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 0
    enonce_n = set(constantes_de_l_enonce(enonce or ""))
    n = 0

    def valeur(e):
        if isinstance(e, ast.Constant) and type(e.value) is int:
            return e.value
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub) and isinstance(e.operand, ast.Constant) \
                and type(e.operand.value) is int:
            return -e.operand.value
        return None

    for s in ast.walk(arbre):
        if not isinstance(s, ast.Subscript):
            continue
        morceaux = [s.slice] if not isinstance(s.slice, ast.Slice) else [s.slice.lower, s.slice.upper]
        for m in morceaux:
            v = valeur(m) if m is not None else None
            if v is not None and abs(v) >= 2 and str(abs(v)) not in enonce_n:
                n += 1
    return n


def nombre_d_instructions(programme: str) -> int:
    """Les instructions du corps de la fonction (imports exclus), à toute profondeur : `return E` → 1."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 1
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef)), None)
    if f is None:
        return 1
    return max(1, sum(1 for st in f.body for n in ast.walk(st) if isinstance(n, ast.stmt)
                      and not isinstance(n, (ast.Import, ast.ImportFrom))))


def signes_de_constantes(programme: str) -> int:
    """Le nombre de constantes numériques écrites avec un signe moins (`x[-1]` → 1) : le coût du lot 2
    (`compositions.nombre_d_operations`) compte ce signe comme une opération ; `x[-1]` coûtait donc une opération de plus que `x[2]`."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 0
    return sum(1 for n in ast.walk(arbre) if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub)
               and isinstance(n.operand, ast.Constant) and type(n.operand.value) in (int, float))


def cout_d_un_corps(programme: str) -> int:
    """Le coût d'un corps de plusieurs instructions, comparable à celui d'une expression : les opérations de toutes ses instructions
    (`compositions.nombre_d_operations`) plus une par instruction au-delà de la première. Le coût du lot 2 vaut 99 pour tout corps qui
    n'est pas `return E` (après réduction) : `acc = 0` / `for v in L:` / `acc += v * v` / `return acc` → 99 au lot 2, 1 + 3 = 4 ici."""
    from code_sachable.compositions import nombre_d_operations
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 99
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef)), None)
    if f is None:
        return 99
    corps = [st for st in f.body if not isinstance(st, (ast.Import, ast.ImportFrom))]
    return nombre_d_operations(ast.Module(body=corps, type_ignores=[])) + max(0, nombre_d_instructions(programme) - 1)


def traits_texte(tache: dict, programme: str) -> dict:
    return {"indice_litt": indice_litteral(tache.get("enonce", ""), programme), "instructions": nombre_d_instructions(programme),
            "signes": signes_de_constantes(programme), "cout_corps": cout_d_un_corps(programme)}


def completer(ligne: dict) -> dict:
    """Une ligne collectée sans les traits de texte du lot 4 : ils sont calculés sur le programme de chaque vert."""
    for x in ligne.get("details") or []:
        if "cout_corps" not in x:
            p = ligne["proposes"][x["rang_global"]]["programme"]
            x.update(traits_texte({"enonce": ligne.get("enonce") or ""}, p))
    return ligne


def caracteristiques(tr: list[dict]) -> tuple[list[list[int]], list[list[float]]]:
    """Les traits du lot 3 calculés avec le coût corrigé (un signe moins sur une constante n'est pas une opération : `x[-1]` coûte
    autant que `x[2]`), puis ceux du lot 4 (`NOMS_LOT4`)."""
    tr = [dict(x, cout=max(0, x["cout"] - x.get("signes", 0)) if x["cout"] < 99 else min(x.get("cout_corps", 99), 99)) for x in tr]
    cl, X = d3.caracteristiques(tr)
    extra = []
    for ks in cl:
        xs = [tr[k] for k in ks]
        srcs = {s for x in xs for s in x["sources"]}
        extra.append({"indice": min(x.get("indice_litt", 0) for x in xs), "corps": float("corps" in srcs),
                      "boucles": float("boucles" in srcs), "instr": min(min(x.get("instructions", 1) for x in xs), 12),
                      "neuve": float(bool(srcs) and srcs <= set(SOURCES_NEUVES))})
    mi = min(e["instr"] for e in extra) if extra else 1
    for x, e in zip(X, extra):
        x.extend([min(e["indice"], 3), e["corps"], e["boucles"], e["instr"], min(e["instr"] - mi, 6), e["neuve"]])
    return cl, X


# ═══════════════════════════════ 2. le modèle ═══════════════════════════════

_MODELES: dict = {}


def charger(chemin: Path | str | None = None) -> dict | None:
    chemin = Path(chemin or MODELE)
    if str(chemin) not in _MODELES:
        _MODELES[str(chemin)] = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None
    return _MODELES[str(chemin)]


def _score(m: dict, tr: list[dict]) -> tuple[int, float]:
    cl, X = caracteristiques(tr)
    s, p = d3.scores(m, X)
    i = max(range(len(cl)), key=lambda c: (s[c], -cl[c][0]))
    return min(cl[i], key=lambda k: (tr[k]["noeuds"], k)), p[i]


def choisir(tr: list[dict], regle: str = "appris4") -> tuple[int | None, float]:
    """(indice dans `tr` du vert rendu, P(juste) de sa classe).
    « appris4 » (la PRIORITÉ) : s'il y a un vert des sources du lot 3 (compositions, effets, composés, recherche), le modèle « anciennes »
    (les 14 traits du lot 3 et l'indice littéral, contrainte de signe, signe moins gratuit, appris sur les classes de ces sources seules)
    choisit parmi eux seuls ; sinon le modèle « complet » (tous les traits, dont ceux des sources neuves) choisit parmi les verts des
    sources neuves. « appris4-ensemble » : le modèle « complet » sur tous les verts. Sans modèle écrit : le score du lot 3.
    « …:<chemin> » : un autre fichier de poids."""
    if not tr:
        return None, 0.0
    m = charger(regle.split(":", 1)[1] if ":" in regle else None)
    if m is None:
        return d3.choisir(tr, "appris")
    if not regle.split(":", 1)[0].endswith("-ensemble"):
        vieux = [k for k, x in enumerate(tr) if not set(x["sources"]) <= set(SOURCES_NEUVES)]
        if vieux:
            k, p = _score(m["anciennes"], [tr[k] for k in vieux])
            return vieux[k], p
    return _score(m["complet"], tr)


def ajuster(taches: list[dict], l2: float = 1.0, iterations: int = 600, garder: tuple = GARDER, negatifs: tuple = NEGATIFS) -> dict:
    """Comme `departage.ajuster`, avec les poids de `negatifs` tenus ≤ 0 (gradient projeté) pour le choix ET pour P(juste)."""
    import numpy as np
    tout = [x for t in taches for x in t["X"]]
    mu, sd = d3._standardiser(tout)
    dim = len(mu)
    masque = np.array([1.0 if n in garder else 0.0 for n in NOMS4])
    neg = np.array([n in negatifs for n in NOMS4])
    Z = [(np.asarray(t["X"], float) - mu) / sd * masque for t in taches]
    Y = [np.asarray(t["y"], float) for t in taches]
    utiles = [(z, y) for z, y in zip(Z, Y) if len(y) >= 2 and 0 < y.sum() < len(y)]
    w = np.zeros(dim)
    m1, m2 = np.zeros(dim), np.zeros(dim)
    pas = 0.05
    for it in range(1, iterations + 1):
        g = l2 * w
        for z, y in utiles:
            s = z @ w
            s = s - s.max()
            e = np.exp(s)
            p = e / e.sum()
            q = (p * y) / max((p * y).sum(), 1e-12)
            g -= (z.T @ (q - p))
        g /= max(1, len(utiles))
        m1 = 0.9 * m1 + 0.1 * g
        m2 = 0.999 * m2 + 0.001 * g * g
        w -= pas * (m1 / (1 - 0.9 ** it)) / (np.sqrt(m2 / (1 - 0.999 ** it)) + 1e-8)
        w[neg & (w > 0)] = 0.0
    Zt = np.vstack(Z) if Z else np.zeros((0, dim))
    Yt = np.concatenate(Y) if Y else np.zeros(0)
    v, b = np.zeros(dim), 0.0
    m1, m2, mb1, mb2 = np.zeros(dim), np.zeros(dim), 0.0, 0.0
    for it in range(1, iterations + 1):
        p = 1 / (1 + np.exp(-(Zt @ v + b)))
        gv = Zt.T @ (p - Yt) / max(1, len(Yt)) + 0.3 * v / max(1, len(Yt)) * 50
        gb = float((p - Yt).mean()) if len(Yt) else 0.0
        m1 = 0.9 * m1 + 0.1 * gv
        m2 = 0.999 * m2 + 0.001 * gv * gv
        mb1 = 0.9 * mb1 + 0.1 * gb
        mb2 = 0.999 * mb2 + 0.001 * gb * gb
        v -= pas * (m1 / (1 - 0.9 ** it)) / (np.sqrt(m2 / (1 - 0.999 ** it)) + 1e-8)
        b -= pas * (mb1 / (1 - 0.9 ** it)) / (math.sqrt(mb2 / (1 - 0.999 ** it)) + 1e-8)
        v[neg & (v > 0)] = 0.0
    return {"noms": list(NOMS4), "moyennes": [float(x) for x in mu], "ecarts": [float(x) for x in sd],
            "poids_choix": [float(x) for x in w], "poids_proba": [float(x) for x in v], "biais_proba": float(b), "l2": l2,
            "iterations": iterations, "taches_choix": len(utiles), "classes": int(len(Yt)), "garder": list(garder),
            "negatifs": list(negatifs)}


# ═══════════════════════════════ 3. les données, l'entraînement, la comparaison ═══════════════════════════════

PARTIEL = DONNEES / "concours-mbpp-train-un-exemple.partiel.jsonl.gz"


def chemins_d_entrainement() -> list[Path]:
    """Les collectes du lot 4 sur MBPP train si elles existent (sinon celles du lot 3), et celles du lot 3 sur la fabrique ; plus
    `PARTIEL` (une collecte du lot 4 arrêtée avant la fin : ses tâches remplacent celles du lot 3 pour le modèle « complet » seulement)."""
    lot3 = d3.DONNEES
    out = [lot3 / "concours-fabrique.jsonl.gz", lot3 / "concours-fabrique-un-exemple.jsonl.gz"]
    for nom in ("concours-mbpp-train.jsonl.gz", "concours-mbpp-train-un-exemple.jsonl.gz"):
        out.append(DONNEES / nom if (DONNEES / nom).exists() else lot3 / nom)
    if not (DONNEES / "concours-mbpp-train-un-exemple.jsonl.gz").exists():
        out.append(PARTIEL)
    return [p for p in out if p.exists()]


def _exemple(tr: list[dict]) -> dict | None:
    if not tr or any(x.get("juste_strict") is None for x in tr):
        return None
    cl, X = caracteristiques(tr)
    return {"X": X, "y": [int(bool(tr[ks[0]]["juste_strict"])) for ks in cl], "cl": cl}


def _k_retenus(ligne: dict) -> dict:
    k = dict(d3.K_DEFAUT)
    if any(p["source"] == "corps" for p in ligne.get("proposes") or []):
        k["corps"] = 10 ** 6
    if any(p["source"] == "boucles" for p in ligne.get("proposes") or []):
        k["boucles"] = 10 ** 6
    return k


def lignes_d_entrainement() -> list[dict]:
    out = []
    for ch in chemins_d_entrainement():
        for r in d3.lire_collecte(ch):
            if "erreur" not in r:
                r["_collecte"] = ch.parent.name + "/" + ch.name
                out.append(completer(r))
    return out


def evaluer(lignes: list[dict], modele_par_ligne, sans_neuves: bool = False) -> dict:
    """Par collecte : tâches à vert, plafond, justes de la règle du lot 2, du score du lot 3 (son modèle écrit, appris sur ces mêmes
    collectes du lot 3 : optimiste) et du score du lot 4 (le modèle du pli qui n'a pas vu la tâche) ; `sans_neuves` : les verts des
    sources neuves retirés (la comparaison à sources égales)."""
    from code_sachable.concours import REGLE, departager_traits
    out: dict = defaultdict(Counter)
    ecarts: dict = defaultdict(lambda: {"gagnées": [], "perdues": []})
    m3 = d3.charger()
    for i, r in enumerate(lignes):
        tr = d3.verts_retenus(r, _k_retenus(r))
        if sans_neuves:
            tr = [x for x in tr if not set(x["sources"]) <= set(SOURCES_NEUVES)]
        if not tr or any(x.get("juste_strict") is None for x in tr):
            continue
        cle = r["_collecte"]
        o = out[cle]
        o["tâches à vert"] += 1
        o["plafond"] += any(x["juste_strict"] for x in tr)
        j = departager_traits(tr, REGLE)
        o["règle du lot 2"] += bool(tr[j]["juste_strict"])
        if m3 is not None:
            vieux = [x for x in tr if not set(x["sources"]) <= set(SOURCES_NEUVES)]
            if vieux:
                _, cl3, X3 = d3.preparer(vieux, False)
                s3, _ = d3.scores(m3, X3)
                c3 = max(range(len(cl3)), key=lambda c: (s3[c], -cl3[c][0]))
                o["score du lot 3 (sources du lot 3)"] += bool(vieux[cl3[c3][0]]["juste_strict"])
        m = modele_par_ligne(i)
        if m is not None:
            _MODELES["__pli__"] = m
            k, _ = choisir(tr, "appris4:__pli__")
            ja = bool(tr[k]["juste_strict"])
            ke, _ = choisir(tr, "appris4-ensemble:__pli__")
            o["score du lot 4, ensemble"] += bool(tr[ke]["juste_strict"])
            o["score du lot 4"] += ja
            o["score du lot 4 : faux"] += not ja
            jr = bool(tr[j]["juste_strict"])
            if ja != jr:
                ecarts[cle]["gagnées" if ja else "perdues"].append(r["id"])
        o["tâches avec un vert des sources neuves"] += any(set(x["sources"]) & set(SOURCES_NEUVES) for x in tr)
    return {k: dict(v, **({"lot 4 contre la règle du lot 2": ecarts[k]} if k in ecarts else {})) for k, v in out.items()}


def entrainer(l2: float = 1.0, plis: int = 5, ecrire: bool = True, garder: tuple = GARDER, negatifs: tuple = NEGATIFS) -> dict:
    """Les deux modèles (voir `choisir`) : « anciennes » sur les classes des sources du lot 3 seules, « complet » sur toutes ; validation
    croisée par tâche (plis du lot 3), puis les modèles finaux, écrits dans `MODELE`."""
    lignes = lignes_d_entrainement()
    pli = d3._plis([r["id"] for r in lignes], plis)
    exemples, exemples_a = [], []
    partiel = {r["id"] for r in lignes if r["_collecte"].endswith(PARTIEL.name)}
    for r in lignes:
        tr = d3.verts_retenus(r, _k_retenus(r))
        du_partiel = r["_collecte"].endswith(PARTIEL.name)
        remplace = (not du_partiel and r["id"] in partiel and "un-exemple" in r["_collecte"])
        exemples.append(None if remplace else _exemple(tr))
        exemples_a.append(None if du_partiel else _exemple([x for x in tr if not set(x["sources"]) <= set(SOURCES_NEUVES)]))

    def deux(f):
        return {"anciennes": ajuster([e for e, p in zip(exemples_a, pli) if e is not None and p != f], l2=l2,
                                     garder=GARDER_ANCIENNES, negatifs=negatifs),
                "complet": ajuster([e for e, p in zip(exemples, pli) if e is not None and p != f], l2=l2, garder=garder,
                                   negatifs=negatifs)}

    modeles = [deux(f) for f in range(plis)]
    cv = evaluer(lignes, lambda i: modeles[pli[i]])
    final = deux(-1)
    final["validation croisée"] = cv
    final["collectes"] = sorted({r["_collecte"] for r in lignes})
    if ecrire:
        DONNEES.mkdir(parents=True, exist_ok=True)
        MODELE.write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
        _MODELES.clear()
    return final


def cas_272() -> dict:
    """Le cas MBPP 272 de la passe du lot 3, écrit à la main (aucune tâche de test n'est lue) : deux classes, `[x[2] for x in L]` et
    `[x[-1] for x in L]`, avec les traits relevés par la passe (§6.2 de son rapport) ; rend le score de chaque classe sous le modèle du
    lot 3 et sous celui du lot 4."""
    base = {"violations": 0, "type_ok": True, "magique": False, "exceptions": 0.0, "frequence": (0, 0, 0), "ordre": 1, "noeuds": 9,
            "sources": ["compositions"], "relecteur": 0, "vriches": 0, "exc_coh": 0.0, "coherentes": 100, "invariance": 0,
            "accord": 0.5, "n_tests": 3, "type_ecart": 0.0, "instructions": 1, "signes": 0}
    x2 = dict(base, classe="a", cout=2, constantes=1, litt_exemple=1, indice_litt=1, rang_global=0)
    x2b = dict(x2, rang_global=1)
    xm1 = dict(base, classe="b", cout=3, constantes=0, litt_exemple=0, indice_litt=0, rang_global=2, signes=1)
    tr = [x2, x2b, xm1]
    out = {}
    m3 = d3.charger()
    if m3 is not None:
        cl, X = d3.caracteristiques(tr)
        out["lot 3"] = dict(zip(["x[2]", "x[-1]"], [round(v, 3) for v in d3.scores(m3, X)[0]]))
    m4 = charger()
    if m4 is not None:
        cl, X = caracteristiques(tr)
        a = m4["anciennes"]
        out["lot 4"] = dict(zip(["x[2]", "x[-1]"], [round(v, 3) for v in d3.scores(a, X)[0]]))
        out["poids lot 4 (litt_ex, un_ex*litt_ex, indice_litt)"] = [round(a["poids_choix"][NOMS4.index(n)], 3) for n in NEGATIFS]
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    e = sous.add_parser("entrainer")
    e.add_argument("--l2", type=float, default=1.0)
    e.add_argument("--sans-ecrire", action="store_true")
    e.add_argument("--sans-contrainte", action="store_true")
    sous.add_parser("cas")
    a = p.parse_args()
    if a.commande == "entrainer":
        r = entrainer(l2=a.l2, ecrire=not a.sans_ecrire, negatifs=() if a.sans_contrainte else NEGATIFS)
        print(json.dumps({"validation croisée": r["validation croisée"],
                          "poids": {nom: {n: round(w, 3) for n, w in zip(NOMS4, r[nom]["poids_choix"]) if w}
                                    for nom in ("anciennes", "complet")}}, ensure_ascii=False, indent=1))
    else:
        print(json.dumps(cas_272(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
