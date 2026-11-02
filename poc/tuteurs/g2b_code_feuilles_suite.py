"""La suite du groupe G2 (PLAN-TUTEUR §5 technique 3, « a priori × réseau ») : le tuteur aide-t-il le réseau ?

À quoi ça sert : G2 a construit le tuteur du cas 6 (`g2_code_feuilles.tuteur_variable` : quelle définition visible va à une feuille d'un
trou) ; il fait 42,5 % en tête sur les 8 090 feuilles « portée » du dev, moins que le réseau g2m de F4 (62,6 %), mais garde le bon nom dans
ses 20 premiers 91,9 fois sur 100. Ce module mesure la combinaison SANS réentraîner : à chaque feuille du pas 2 du pilote (pointer une
définition visible ou ⟨ailleurs⟩), le choix devient

    score(candidat) = log p_réseau(candidat) + λ · log p_tuteur(valeur du candidat)

ou bien la COUPE : le réseau ne choisit que parmi les candidats dont la valeur est dans les k premiers du tuteur (plus ⟨ailleurs⟩).

Exemple (dev, celery `trace_task`, feuille `argument#1` de `task.__trace__(⟨?⟩, …)`) : si le réseau donne `task` 0,41, `uuid` 0,30 et le
tuteur `uuid` 0,25, `task` 0,24, alors à λ = 1 : log 0,30 + log 0,25 = −2,59 < log 0,41 + log 0,24 = −2,32 → `task` reste choisi ; le tuteur
ne retourne le choix que s'il sépare nettement les deux noms.

Ce que le module fait :
1. `sorte_de_feuille` : la sorte d'une feuille (référence, définition, constante, attribut…) lue sur le squelette seul (pas sur la cible) ;
2. `TuteurDuTrou` : le tuteur du cas 6 rejoué pour une feuille d'un squelette en cours de remplissage (les feuilles d'avant sont celles que
   le pilote a CHOISIES, pas celles du corrigé) ;
3. `Politique` et `choisir` : la règle de combinaison ;
4. `balayer` : le pas 2 joué en boucle fermée au squelette du corrigé par le réseau g2m de F4, pour une grille de politiques à la fois
   (l'encodage du calque est partagé, le décodeur est rejoué par politique) ;
5. `boucle` : la boucle fermée complète de F4 (`code_trous_mesurer.jouer_trou`) et de P3-b (`code_trous_formes.jouer_trou_formes`) avec
   le pas 2 combiné (on remplace `code_trous_mesurer.jouer_feuilles` dans chaque ouvrier) — l'effet sur l'arbre identique.

Commandes (depuis `poc/`) :
    ../.venv/bin/python -m tuteurs.g2b_code_feuilles_suite a-priori              # comptes de l'a priori du cas 6 (40 000 trous de train)
    ../.venv/bin/python -m tuteurs.g2b_code_feuilles_suite balayer --cote dev    # la grille λ / coupe, pas 2 au squelette du corrigé
    ../.venv/bin/python -m tuteurs.g2b_code_feuilles_suite boucle --modele f4 --cote dev --politique combine
"""

from __future__ import annotations

import argparse
import ast
import copy
import json
import keyword
import math
import pickle
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from tuteurs import g2_code_feuilles as g2  # noqa: E402

DONNEES = RACINE_POC / "data" / "tuteurs" / "g2b_code_feuilles_suite"
BASES_DE_CODE = RACINE_POC / "data" / "takalaya"
MODELES = {"f4": RACINE_POC / "data" / "modeles" / "pilote-trous-g2m.pt",
           "p3b": RACINE_POC / "data" / "modeles" / "pilote-trous-p3b-g2m-100k-s.pt"}
CONTEXTES_DE_DEFINITION = {"écriture", "définition", "paramètre", "capture"}
SORTES_DU_TUTEUR = ("référence", "définition", "constante", "attribut")
PLANCHER = 1e-4                       # probabilité du tuteur pour une valeur qu'il ne propose pas


# ═══════════════════════════════ la sorte d'une feuille, lue sur le squelette ═══════════════════════════════

def sorte_de_feuille(sq: list[dict], i: int, cle: str) -> str:
    """La sorte de la feuille `cle` du nœud i d'un squelette, sans la cible (la règle de `mesures.couverture_code.sorte_de_valeur`).

    À quoi ça sert : le tuteur du cas 6 range les candidats selon la sorte (une constante → `None` / `True` / `False` ; un attribut →
    les membres de la classe ; une référence → les noms visibles et les natifs) ; dans la boucle fermée, le squelette est celui du pilote.
    Exemple : nœud `nom {contexte: écriture}` → "définition" ; `littéral {sorte: NoneType}` → "constante" ; `attribut {lecture}` → "attribut".
    Ce qu'elle fait : lit le type et les attributs du nœud (et le type du parent pour une chaîne isolée).
    """
    n = sq[i]
    t, a = n["type"], n.get("attributs", {})
    if t == "littéral":
        s = a.get("sorte")
        if s in ("bool", "NoneType", "Ellipsis"):
            return "constante"
        if s in ("int", "float", "complex"):
            return "nombre"
        return "chaîne"
    if cle == "module":
        return "module"
    if t == "nom_importé":
        return "définition" if cle == "alias" else "nom importé"
    if t == "nom":
        ctx = a.get("contexte")
        if ctx == "importation":
            return "nom importé"
        return "définition" if ctx in CONTEXTES_DE_DEFINITION else "référence"
    if t == "paramètre":
        return "définition"
    if t == "attribut":
        return "définition" if a.get("contexte") in CONTEXTES_DE_DEFINITION else "attribut"
    if t == "argument_nommé":
        return "mot-clé"
    return "autre"


# ═══════════════════════════════ le tuteur du cas 6 rejoué sur un squelette en cours ═══════════════════════════════

_ARCHIVES: dict[str, object] = {}


def archive(base: str):
    """L'archive mmap d'une base de code (`code-<base>.rkyv`), ouverte une fois par processus."""
    if base not in _ARCHIVES:
        import takalaya as tk
        _ARCHIVES[base] = tk.Archive.open(str(BASES_DE_CODE / f"code-{base}.rkyv"))
    return _ARCHIVES[base]


class TuteurDuTrou:
    """Le tuteur du cas 6 pour les feuilles d'UN trou, sur un squelette que le pilote remplit.

    À quoi ça sert : `g2.contexte_de_feuille` lit les feuilles d'avant dans la cible du trou ; dans la boucle fermée, les feuilles d'avant
    sont celles que le pilote a choisies (une définition, ou rien si ⟨ailleurs⟩). On fabrique donc une cible « vue » : le squelette, chaque
    feuille avec sa sorte lue sur le squelette et la valeur choisie (ou `None`).
    Exemple : squelette `appel{fonction: nom, argument#1: nom}`, feuille 0 choisie `len` → la feuille 1 reçoit le contexte « appelé `len` ».
    Ce qu'elle fait : l'analyse du trou (la fonction et le fichier hors du trou, `g2.AnalyseDuTrou`) une fois ; puis, par feuille,
    `options(sq, i, j)` → {nom: score} (ou `None` quand la sorte n'est pas de celles du tuteur), mis en cache par (i, j, valeurs d'avant).
    """

    def __init__(self, trou: dict, comptes, jeu, sortes=SORTES_DU_TUTEUR):
        self.trou = dict(trou)
        table = jeu.table(trou["base"], trou["fichier"]) or {}
        self.trou["_noms du fichier"] = table.get("noms", [])
        octets = (archive(trou["base"]).source(trou["fonction"]["fichier_calque"]) or "").encode("utf-8")
        hors = (octets[:trou["trou"]["début"]] + octets[trou["trou"]["fin"]:]).decode("utf-8", "replace")
        self.analyse = g2.AnalyseDuTrou(trou, hors)
        self.comptes = comptes
        self.sortes = sortes
        self._cache: dict[tuple, dict | None] = {}

    def options(self, sq: list[dict], i: int, j: int) -> dict[str, float] | None:
        cle_ = sq[i]["feuilles"][j]["clé"]
        sorte = sorte_de_feuille(sq, i, cle_)
        if sorte not in self.sortes:
            return None
        avant = tuple(fe.get("valeur") for k in range(i + 1) for jj, fe in enumerate(sq[k]["feuilles"]) if k < i or jj < j)
        cle_cache = (i, j, avant)
        if cle_cache in self._cache:
            return self._cache[cle_cache]
        vue = []
        for k, n in enumerate(sq):
            vue.append({"type": n["type"], "rôle": n["rôle"], "attributs": n.get("attributs", {}), "enfants": n["enfants"],
                        "feuilles": [{"clé": fe["clé"], "valeur": fe.get("valeur"), "sorte": sorte_de_feuille(sq, k, fe["clé"])}
                                     for fe in n["feuilles"]]})
        t = dict(self.trou)
        t["cible"] = vue
        ctx = g2.contexte_de_feuille(t, i, j, True, self.analyse)
        opts = {o.valeur: o.score for o in g2.tuteur_variable(ctx, self.comptes)}
        self._cache[cle_cache] = opts
        return opts


# ═══════════════════════════════ la règle de combinaison ═══════════════════════════════

@dataclass(frozen=True)
class Politique:
    """Une façon de combiner le réseau et le tuteur à une décision du pas 2.

    À quoi ça sert : la grille mesurée par `balayer`, puis la politique retenue jouée par `boucle`.
    Exemple : Politique("λ=1", lam=1.0) : score = log p_réseau + 1 · log p_tuteur ; Politique("coupe 10", coupe=10) : le réseau ne voit que
    les candidats dont la valeur est dans les 10 premiers du tuteur, plus ⟨ailleurs⟩ ; Politique("tuteur seul", seul=True).
    Champs : `lam` (λ) ; `tau` (température du tuteur : p_tuteur = softmax(score / tau) sur ses options) ; `alpha` (la probabilité que le
    tuteur donne à ⟨ailleurs⟩, qu'il ne connaît pas) ; `coupe` (k ou None) ; `seul` (le tuteur choisit, le réseau ne sert pas) ;
    `sortes` (les sortes de feuille où le tuteur intervient).
    """

    nom: str
    lam: float = 0.0
    tau: float = 1.0
    alpha: float = 0.1
    coupe: int | None = None
    seul: bool = False
    sortes: tuple = SORTES_DU_TUTEUR


def log_probas_du_tuteur(opts: dict[str, float], tau: float) -> dict[str, float]:
    """softmax(score / tau) sur les options du tuteur, en log. Exemple : {"a": 2, "b": 0} à tau 1 → {"a": −0,13, "b": −2,13}."""
    if not opts:
        return {}
    noms = list(opts)
    s = np.asarray([opts[n] for n in noms], np.float64) / tau
    s -= s.max()
    lp = s - math.log(np.exp(s).sum())
    return dict(zip(noms, lp.tolist()))


def rangs_du_tuteur(opts: dict[str, float]) -> dict[str, int]:
    """Le rang (0 = premier) de chaque option, par score décroissant puis par nom (stable)."""
    return {n: r for r, (n, _) in enumerate(sorted(opts.items(), key=lambda kv: (-kv[1], str(kv[0]))))}


def choisir(pol: Politique, s_reseau: np.ndarray, valeurs: list, opts: dict[str, float] | None, sorte: str | None = None) -> int:
    """L'indice choisi parmi les candidats d'une décision du pas 2.

    `s_reseau` : les scores bruts du réseau (le dernier candidat est ⟨ailleurs⟩) ; `valeurs` : la valeur de chaque candidat (`None` pour
    ⟨ailleurs⟩) ; `opts` : les options du tuteur ({nom: score}) ou `None` s'il n'intervient pas à cette feuille.
    Exemple : réseau [2,0 ; 1,7 ; 0,1] sur (`task`, `uuid`, ⟨ailleurs⟩), tuteur {uuid: 1,21 ; task: 1,23 ; …}, λ = 1 → indice 1 si le tuteur
    sépare assez `uuid` de `task` après softmax ; avec λ = 0, indice 0.
    """
    s = np.asarray(s_reseau, np.float64)
    if opts is None or (sorte is not None and sorte not in pol.sortes) or (pol.lam == 0 and pol.coupe is None and not pol.seul):
        return int(np.argmax(s))
    if pol.seul:
        rang = rangs_du_tuteur(opts)
        meilleurs = [(rang[v], k) for k, v in enumerate(valeurs) if v is not None and v in rang]
        return min(meilleurs)[1] if meilleurs else len(valeurs) - 1
    if pol.coupe is not None:
        rang = rangs_du_tuteur(opts)
        permis = np.asarray([v is None or (v in rang and rang[v] < pol.coupe) for v in valeurs])
        s = np.where(permis, s, -np.inf)
    if pol.lam:
        lp_r = s - s[np.isfinite(s)].max()
        lp_r = lp_r - math.log(np.exp(lp_r[np.isfinite(lp_r)]).sum())
        lt = log_probas_du_tuteur(opts, pol.tau)
        plancher = math.log(PLANCHER)
        t = np.asarray([math.log(pol.alpha) if v is None else lt.get(v, plancher) for v in valeurs])
        s = lp_r + pol.lam * t
    return int(np.argmax(s))


GRILLE = ([Politique("réseau seul"), Politique("tuteur seul", seul=True)]
          + [Politique(f"λ={lam} α={a}", lam=lam, alpha=a) for lam in (0.25, 0.5, 1.0, 2.0) for a in (0.02, 0.2)]
          + [Politique(f"λ={lam} τ=3", lam=lam, tau=3.0, alpha=0.2) for lam in (0.5, 1.0, 2.0)]
          + [Politique(f"coupe {k}", coupe=k) for k in (5, 10, 20)]
          + [Politique(f"λ={lam} α=0.2 sans attribut", lam=lam, alpha=0.2, sortes=("référence", "définition", "constante"))
             for lam in (0.5, 1.0)])


# ═══════════════════════════════ l'a priori du cas 6 (comptes sur des trous de train) ═══════════════════════════════

def preparer_a_priori() -> None:
    """Les comptes de l'a priori du tuteur 6 (valeur par rôle et type du parent), sur 40 000 trous de TRAIN de P3 — exactement ceux de
    G2 (`g2_code_feuilles_banc.mesurer_variable`, graine « cas6-comptes ») ; écrits une fois dans `DONNEES/a-priori-cas6.pkl`."""
    from tuteurs import g2_code_feuilles_banc as banc
    debut = time.perf_counter()
    pour_compter, _ = banc.feuilles_de_portee("train", limite=40_000, graine="cas6-comptes", sans_contexte=True)
    comptes = banc.comptes_de_feuilles(pour_compter)
    DONNEES.mkdir(parents=True, exist_ok=True)
    with (DONNEES / "a-priori-cas6.pkl").open("wb") as f:
        pickle.dump({k: dict(v) for k, v in comptes.t.items()}, f)
    print("a priori", len(pour_compter), "feuilles de train", round(time.perf_counter() - debut, 1), "s", flush=True)


def charger_a_priori():
    with (DONNEES / "a-priori-cas6.pkl").open("rb") as f:
        return g2.Comptes.depuis_dict(pickle.load(f))


# ═══════════════════════════════ le pas 2 au squelette du corrigé, une grille de politiques ═══════════════════════════════

def cloner_decodeur(d):
    """Un décodeur qui partage l'encodage du calque (H) mais a sa propre suite de décisions."""
    c = object.__new__(type(d))
    c.__dict__.update(d.__dict__)
    c.sortes, c.contextes, c.noeuds, c.precedents = list(d.sortes), list(d.contextes), list(d.noeuds), list(d.precedents)
    return c


def _origine_fine(fe: dict) -> str:
    if fe["origine"] == "littéral":
        return "littéral édité" if fe.get("sous") == "édité" else "littéral égal"
    return fe["origine"]


def _ouvrier_balayer(args) -> list[dict]:
    """Un ouvrier de `balayer` : pour chaque trou, le calque et l'encodage une fois, puis le pas 2 joué par chaque politique."""
    chemin_modele, numeros, politiques = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous import AILLEURS, CalqueDeTrou, Monde, squelette_de_la_cible
    from pilote.code_trous_reseau import Decodeur, charger_modele
    monde = Monde()
    v = monde.vocabulaire
    reseau, _ = charger_modele(Path(chemin_modele), "cpu")
    roles_max = reseau.config["roles_d_arete"] - 1
    comptes = charger_a_priori()
    sortie = []
    for debut in range(0, len(numeros), 128):
        for trou in monde.jeu.lire(numeros[debut:debut + 128]):
            try:
                cible = trou["cible"]
                calque = CalqueDeTrou(monde, trou)
                sq0 = squelette_de_la_cible(cible)
                for n in sq0:
                    for fe in n["feuilles"]:
                        for k in ("cible", "origine", "sous"):
                            fe.pop(k, None)
                calque.poser_squelette(sq0)
                dec0 = Decodeur(reseau, calque.lignes(), calque.aretes_tableau(), roles_max, "cpu")
                tut = TuteurDuTrou(trou, comptes, monde.jeu)
                places = [(i, j) for i, n in enumerate(sq0) for j in range(len(n["feuilles"]))]
                feuilles_r = []
                for p, pol in enumerate(politiques):
                    sq = copy.deepcopy(sq0)
                    dec = cloner_decodeur(dec0)
                    remplies: list[int] = []
                    for i, j in places:
                        fe = sq[i]["feuilles"][j]
                        lignes = calque.candidats_visibles(remplies)
                        cands = [(k, 0, 0) for k in lignes] + [(-1, AILLEURS, 0)]
                        s, V = dec.scores(v.id("décision:feuille"), v.id(f"clé:{fe['clé']}"), sq[i]["ligne"], cands)
                        valeurs = [calque.noeuds[k].valeur for k in lignes] + [None]
                        sorte = sorte_de_feuille(sq, i, fe["clé"])
                        besoin = pol.seul or pol.lam or pol.coupe is not None
                        opts = tut.options(sq, i, j) if besoin and sorte in pol.sortes else None
                        k = choisir(pol, s, valeurs, opts, sorte)
                        dec.precedents.append(V[k])
                        fc = cible[i]["feuilles"][j]
                        if k < len(lignes):
                            fe["valeur"] = valeurs[k]
                            remplies.append(sq[i]["ligne"])
                        juste = fe.get("valeur") is not None and fe["valeur"] == fc["valeur"]
                        visible = fc["valeur"] in set(valeurs[:-1])
                        decision_juste = juste or (k == len(lignes) and not visible)
                        enr = {"p": p, "origine": _origine_fine(fc), "sorte": sorte, "sorte cible": fc["sorte"], "juste": juste,
                               "décision juste": decision_juste, "visible": visible}
                        if p == 0:
                            o_t = tut.options(sq, i, j) if sorte in SORTES_DU_TUTEUR else None
                            enr["rang tuteur"] = rangs_du_tuteur(o_t).get(fc["valeur"]) if o_t else None
                            enr["candidats"] = len(valeurs)
                        feuilles_r.append(enr)
                sortie.append({"numéro": int(trou["numéro"]), "id": trou["id"], "feuilles": feuilles_r})
            except Exception as e:  # noqa: BLE001
                sortie.append({"numéro": int(trou["numéro"]), "id": trou["id"], "erreur": repr(e)[:300], "feuilles": []})
    return sortie


def resumer_balayage(resultats: list[dict], politiques: list[Politique]) -> dict:
    """Par politique : feuilles « portée » justes (couverture à 1 du choix), toutes les décisions du pas 2 justes, par sorte et par origine ;
    trous dont toutes les décisions du pas 2 sont justes."""
    def pc(a, b):
        return round(100 * a / b, 2) if b else 0.0
    sortie = {"trous": len(resultats), "erreurs": sum(1 for r in resultats if r.get("erreur"))}
    base = [f for r in resultats for f in r["feuilles"] if f["p"] == 0]
    sortie["accord sorte (squelette) / sorte (cible)"] = pc(sum(f["sorte"] == f["sorte cible"] for f in base), len(base))
    portee0 = [f for f in base if f["origine"] == "portée"]
    rangs = [f["rang tuteur"] for f in portee0]
    sortie["tuteur hors boucle, feuilles portée"] = {
        "feuilles": len(portee0), **{f"à {k}": pc(sum(1 for r in rangs if r is not None and r < k), len(portee0)) for k in (1, 5, 10, 20)}}
    par_pol = {}
    for p, pol in enumerate(politiques):
        fs = [f for r in resultats for f in r["feuilles"] if f["p"] == p]
        portee = [f for f in fs if f["origine"] == "portée"]
        d = {"feuilles portée justes %": pc(sum(f["juste"] for f in portee), len(portee)),
             "décisions du pas 2 justes %": pc(sum(f["décision juste"] for f in fs), len(fs)),
             "feuilles portée": len(portee), "décisions": len(fs)}
        d["portée par sorte"] = {s: pc(sum(f["juste"] for f in portee if f["sorte"] == s), sum(1 for f in portee if f["sorte"] == s))
                                 for s in sorted({f["sorte"] for f in portee})}
        d["décisions justes par origine"] = {o: pc(sum(f["décision juste"] for f in fs if f["origine"] == o), sum(1 for f in fs if f["origine"] == o))
                                             for o in sorted({f["origine"] for f in fs})}
        trous_ok = 0
        for r in resultats:
            ff = [f for f in r["feuilles"] if f["p"] == p]
            trous_ok += bool(ff) and all(f["décision juste"] for f in ff)
        d["trous au pas 2 entièrement juste %"] = pc(trous_ok, len(resultats))
        d["politique"] = asdict(pol)
        par_pol[pol.nom] = d
    sortie["politiques"] = par_pol
    return sortie


def balayer(cote: str = "dev", ouvriers: int = 2, nombre: int | None = None, politiques: list[Politique] | None = None,
            nom: str | None = None) -> dict:
    """Le pas 2 du pilote de F4 (g2m) au squelette du corrigé, en boucle fermée, pour chaque politique de la grille ; écrit
    `DONNEES/<nom>.json` (et `.feuilles.jsonl` pour relire)."""
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    politiques = politiques or GRILLE
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote, rang_max=3)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        morceaux = pool.map(_ouvrier_balayer, [(str(MODELES["f4"]), p, politiques) for p in parts if p])
    resultats = sorted((r for m in morceaux for r in m), key=lambda r: r["numéro"])
    s = resumer_balayage(resultats, politiques)
    s["secondes"] = round(time.perf_counter() - t0, 1)
    s["côté"] = cote
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = nom or f"balayage-{cote}"
    (DONNEES / f"{nom}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    with (DONNEES / f"{nom}.feuilles.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in s.items() if k != "politiques"}, ensure_ascii=False), flush=True)
    for n, d in s["politiques"].items():
        print(f"{n:32s} portée {d['feuilles portée justes %']:6.2f}  décisions {d['décisions du pas 2 justes %']:6.2f}  "
              f"trous {d['trous au pas 2 entièrement juste %']:6.2f}", flush=True)
    return s


def cas_concrets_combinaison(cote: str = "dev", nombre: int = 400, pol: Politique | None = None, garder: int = 2) -> list[dict]:
    """Des feuilles réelles où la combinaison change le choix du réseau (une où elle corrige, une où elle casse) : les 5 premiers du
    réseau (probabilités), les 5 premiers du tuteur (probabilités après softmax), le choix de chacun, l'attendu."""
    import torch
    from pilote.code_trous import AILLEURS, CalqueDeTrou, Monde, squelette_de_la_cible
    from pilote.code_trous_reseau import Decodeur, charger_modele
    torch.set_num_threads(1)
    pol = pol or POLITIQUES_NOMMEES["λ=0.25 α=0.02"]
    monde = Monde()
    v = monde.vocabulaire
    reseau, _ = charger_modele(MODELES["f4"], "cpu")
    roles_max = reseau.config["roles_d_arete"] - 1
    comptes = charger_a_priori()
    trouves = {"corrige": [], "casse": []}
    numeros = monde.jeu.selection(cote, rang_max=3)[:nombre]
    for trou in monde.jeu.lire(numeros):
        cible = trou["cible"]
        calque = CalqueDeTrou(monde, trou)
        sq = squelette_de_la_cible(cible)
        for n in sq:
            for fe in n["feuilles"]:
                for k in ("cible", "origine", "sous"):
                    fe.pop(k, None)
        calque.poser_squelette(sq)
        dec = Decodeur(reseau, calque.lignes(), calque.aretes_tableau(), roles_max, "cpu")
        tut = TuteurDuTrou(trou, comptes, monde.jeu)
        remplies: list[int] = []
        for i, n in enumerate(sq):
            for j, fe in enumerate(n["feuilles"]):
                lignes = calque.candidats_visibles(remplies)
                cands = [(k, 0, 0) for k in lignes] + [(-1, AILLEURS, 0)]
                s, V = dec.scores(v.id("décision:feuille"), v.id(f"clé:{fe['clé']}"), sq[i]["ligne"], cands)
                valeurs = [calque.noeuds[k].valeur for k in lignes] + [None]
                sorte = sorte_de_feuille(sq, i, fe["clé"])
                opts = tut.options(sq, i, j) if sorte in pol.sortes else None
                k_r = int(np.argmax(s))
                k_c = choisir(pol, s, valeurs, opts, sorte)
                attendu = cible[i]["feuilles"][j]["valeur"]
                if cible[i]["feuilles"][j]["origine"] == "portée" and opts and valeurs[k_r] != valeurs[k_c]:
                    sorte_cas = "corrige" if valeurs[k_c] == attendu else "casse" if valeurs[k_r] == attendu else None
                    if sorte_cas and len(trouves[sorte_cas]) < garder:
                        p = np.exp(s - s.max())
                        p /= p.sum()
                        lt = log_probas_du_tuteur(opts, pol.tau)
                        texte = trou["texte_avec_trou"]
                        pos = trou["position"]
                        trouves[sorte_cas].append({
                            "trou": trou["id"], "chemin": trou["chemin"], "fonction": trou["fonction"]["nom"],
                            "texte autour": texte[max(0, pos - 200):pos + 80], "texte retiré": trou["texte_supprimé"],
                            "feuille": f"{cible[i]['type']}@{cible[i]['rôle']}", "attendu": attendu,
                            "réseau": [(str(valeurs[x]) if valeurs[x] is not None else "⟨ailleurs⟩", round(float(p[x]), 3)) for x in np.argsort(-p)[:5]],
                            "tuteur": [(nn, round(math.exp(lp), 3)) for nn, lp in sorted(lt.items(), key=lambda kv: -kv[1])[:5]],
                            "choix réseau": valeurs[k_r], "choix combiné": valeurs[k_c]})
                dec.precedents.append(V[k_c])
                if k_c < len(lignes):
                    fe["valeur"] = valeurs[k_c]
                    remplies.append(sq[i]["ligne"])
        if all(len(x) >= garder for x in trouves.values()):
            break
    (DONNEES / "cas-concrets-combinaison.json").write_text(json.dumps(trouves, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(trouves, ensure_ascii=False, indent=1))
    return trouves


def ecrire_mesure_combinaison() -> dict:
    """La mesure 106 (« a priori × réseau » sur le cas 6) depuis `balayage-dev.json` et `balayage-test.json`, plus les boucles fermées
    complètes si elles ont été jouées (`boucle-*.json`)."""
    from tuteurs import ecrire_mesure
    dev = json.loads((DONNEES / "balayage-dev.json").read_text(encoding="utf-8"))
    test = json.loads((DONNEES / "balayage-test.json").read_text(encoding="utf-8"))

    def ligne(d):
        return {n: {"feuilles portée justes %": p["feuilles portée justes %"], "décisions du pas 2 justes %": p["décisions du pas 2 justes %"],
                    "trous au pas 2 entièrement juste %": p["trous au pas 2 entièrement juste %"]} for n, p in d["politiques"].items()}
    boucles = {}
    for f in sorted(DONNEES.glob("boucle-*.json")):
        b = json.loads(f.read_text(encoding="utf-8"))
        boucles[f.stem] = {k: b["tout"][k] for k in ("trous", "squelette juste", "modèle : arbre identique", "modèle : sans lettre libre",
                                                     "oracle : modèle : arbre identique", "oracle : modèle : sans lettre libre")}
    retenue = "λ=0.25 α=0.02"
    mesure = {"exemples": dev["politiques"][retenue]["feuilles portée"],
              "réseau seul, à 1 (dev / test)": [dev["politiques"]["réseau seul"]["feuilles portée justes %"],
                                                test["politiques"]["réseau seul"]["feuilles portée justes %"]],
              "tuteur seul, à 1 (dev / test)": [dev["politiques"]["tuteur seul"]["feuilles portée justes %"],
                                                test["politiques"]["tuteur seul"]["feuilles portée justes %"]],
              f"combiné {retenue}, à 1 (dev / test)": [dev["politiques"][retenue]["feuilles portée justes %"],
                                                       test["politiques"][retenue]["feuilles portée justes %"]]}
    details = {"jeu": "feuilles « portée » des trous de P3 (dev 4 466 trous, test 4 988), pas 2 du pilote g2m de F4 joué en boucle fermée au "
                      "squelette du corrigé ; λ réglé sur le dev, mesuré sur le test",
               "dev": ligne(dev), "test": ligne(test), "tuteur hors boucle (dev)": dev["tuteur hors boucle, feuilles portée"],
               "tuteur hors boucle (test)": test["tuteur hors boucle, feuilles portée"], "boucles fermées complètes": boucles}
    ecrire_mesure("code", 106, "a priori × réseau : le tuteur du cas 6 combiné au réseau g2m de F4", mesure, details)
    return mesure


# ═══════════════════════════════ la boucle fermée complète, pas 2 combiné ═══════════════════════════════

_COURANT: dict = {}


def _installer_combinaison(pol: Politique, comptes, jeu) -> None:
    """Dans un ouvrier : remplace `code_trous_reseau.Decodeur` par un décodeur dont les décisions « feuille » (pas 2) suivent `pol`, et
    `code_trous_mesurer.jouer_feuilles` par une enveloppe qui dit au décodeur quel squelette et quel calque il remplit. Le reste (pas 1,
    pas 3, verdicts) est le code de F4 / P3-b tel quel."""
    from pilote import code_trous_mesurer as ctm
    from pilote import code_trous_reseau as ctr
    original_dec = ctr.Decodeur
    original_jf = ctm.jouer_feuilles

    class DecodeurCombine(original_dec):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.contexte_de_remplissage = _COURANT.get("actif")
            self.feuille_courante = 0

        def choisir(self, sorte, contexte, noeud, candidats):
            ctxr = self.contexte_de_remplissage
            if ctxr is None or sorte != ctxr["id feuille"]:
                return super().choisir(sorte, contexte, noeud, candidats)
            calque, sq, places, tut = ctxr["calque"], ctxr["sq"], ctxr["places"], ctxr["tuteur"]
            i, j = places[self.feuille_courante]
            self.feuille_courante += 1
            s, V = self.scores(sorte, contexte, noeud, candidats)
            valeurs = [calque.noeuds[l].valeur if l >= 0 else None for l, _, _ in candidats]
            fe_sorte = sorte_de_feuille(sq, i, sq[i]["feuilles"][j]["clé"])
            opts = tut.options(sq, i, j) if fe_sorte in pol.sortes and (pol.seul or pol.lam or pol.coupe is not None) else None
            k = choisir(pol, s, valeurs, opts, fe_sorte)
            self.precedents.append(V[k])
            return k

    def jouer_feuilles_combine(monde, reseau, calque, sq, cible, roles_max, appareil, sq_juste, sq_strict, comptes_):
        trou = calque.trou
        if _COURANT.get("id") != trou["id"]:
            _COURANT["id"] = trou["id"]
            _COURANT["tuteur"] = TuteurDuTrou(trou, comptes, jeu)
        _COURANT["actif"] = {"calque": calque, "sq": sq, "places": [(i, j) for i, n in enumerate(sq) for j in range(len(n["feuilles"]))],
                             "tuteur": _COURANT["tuteur"], "id feuille": monde.vocabulaire.id("décision:feuille")}
        try:
            return original_jf(monde, reseau, calque, sq, cible, roles_max, appareil, sq_juste, sq_strict, comptes_)
        finally:
            _COURANT["actif"] = None

    ctr.Decodeur = DecodeurCombine
    ctm.jouer_feuilles = jouer_feuilles_combine


def _ouvrier_boucle(args) -> list[dict]:
    modele, numeros, pol = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_mesurer import VARIANTES
    from pilote.code_trous_reseau import charger_modele
    if modele == "p3b":
        from pilote.code_trous_formes import jouer_trou_formes, monde_p3b
        monde = monde_p3b()
    else:
        from pilote.code_trous import Monde
        monde = Monde()
    comptes = charger_a_priori()
    _installer_combinaison(pol, comptes, monde.jeu)
    from pilote import code_trous_mesurer as ctm
    reseau, _ = charger_modele(MODELES[modele], "cpu")
    roles_max = reseau.config["roles_d_arete"] - 1
    trous = []
    for debut in range(0, len(numeros), 512):
        trous += monde.jeu.lire(numeros[debut:debut + 512])
    trous.sort(key=lambda t: (t["base"], t["fichier"]))
    sortie = []
    for trou in trous:
        try:
            if modele == "p3b":
                r = jouer_trou_formes(monde, reseau, trou, roles_max, "cpu", True, True)
            else:
                r = ctm.jouer_trou(monde, reseau, trou, roles_max, "cpu")
        except Exception as e:  # noqa: BLE001
            r = {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"], "erreur": repr(e)[:200],
                 "reconstructible": trou["reconstructible"], "squelette juste": False, "squelette strict": False, "voie": "erreur",
                 "forme proposée": False, "témoin première forme": False,
                 "verdicts": {k: {"strict": False, "sans lettre libre": False, "feuilles justes": 0, "feuilles": 0, "par origine": {}} for k in VARIANTES},
                 "comptes": {}, "ms": {}}
        r["numéro"] = int(trou["numéro"])
        r.pop("squelette", None)
        sortie.append(r)
    return sortie


POLITIQUES_NOMMEES: dict[str, Politique] = {p.nom: p for p in GRILLE}


def boucle(modele: str, cote: str, politique: Politique, ouvriers: int = 2, nombre: int | None = None) -> dict:
    """La boucle fermée complète (pas 1 du réseau, pas 2 combiné, pas 3 de F4 ; et les mêmes au squelette du corrigé) ; rend le résumé de
    `code_trous_mesurer.resumer` (ou `code_trous_formes.resumer_mesure`) ; écrit `DONNEES/boucle-<modele>-<politique>-<cote>.json`."""
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        morceaux = pool.map(_ouvrier_boucle, [(modele, p, politique) for p in parts if p])
    resultats = sorted((r for m in morceaux for r in m), key=lambda r: r["numéro"])
    if modele == "p3b":
        from pilote.code_trous_formes import resumer_mesure
        s = resumer_mesure(resultats)
    else:
        from pilote.code_trous_mesurer import resumer
        s = resumer(resultats)
    s["secondes"] = round(time.perf_counter() - t0, 1)
    s["politique"] = asdict(politique)
    s["modèle"] = str(MODELES[modele])
    s["côté"] = cote
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = f"boucle-{modele}-{politique.nom.replace(' ', '_').replace('=', '')}-{cote}{'-' + str(nombre) if nombre else ''}"
    (DONNEES / f"{nom}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with (DONNEES / f"{nom}.trous.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps({k: r.get(k) for k in ("numéro", "id", "squelette juste", "verdicts", "erreur")}, ensure_ascii=False, default=str) + "\n")
    t = s["tout"]
    print(nom, json.dumps({k: t[k] for k in ("trous", "squelette juste", "modèle : arbre identique", "modèle : sans lettre libre",
                                             "oracle : modèle : arbre identique", "oracle : modèle : sans lettre libre")}, ensure_ascii=False),
          round(s["secondes"]), "s", flush=True)
    return s


# ═══════════════════════════════ cas 21 et 37 avec les types de C1 (`connaissance/typage.py`) ═══════════════════════════════

TYPES_PATH = ("pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "pathlib.WindowsPath", "pathlib.PurePosixPath",
              "pathlib.PureWindowsPath")
PRODUITS_QUALIFIES = {"bool": "builtins.bool", "int": "builtins.int", "float": "builtins.float", "complex": "builtins.complex",
                      "str": "builtins.str", "bytes": "builtins.bytes", "list": "builtins.list", "dict": "builtins.dict",
                      "set": "builtins.set", "tuple": "builtins.tuple", "type": "builtins.type", "generator": "typing.Generator"}
TOUR_NUMERIQUE = {"builtins.bool": ("builtins.int", "builtins.float", "builtins.complex"), "builtins.int": ("builtins.float", "builtins.complex"),
                  "builtins.float": ("builtins.complex",)}


def parcourir_avec_portee(arbre: ast.Module, module: str, visite) -> None:
    """Chaque nœud du fichier avec sa pile de portées (module, fonctions englobantes) et sa classe qualifiée, comme
    `typage.Analyse._parcourir` : `visite(nœud, pile, classe)`."""
    def aller(n, pile, classe):
        for e in ast.iter_child_nodes(n):
            if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                visite(e, pile, classe)
                aller(e, pile + [e], classe)
            elif isinstance(e, ast.ClassDef):
                q = f"{classe}.{e.name}" if classe else f"{module}.{e.name}"
                aller(e, pile, q if len(pile) == 1 or classe else None)
            else:
                visite(e, pile, classe)
                aller(e, pile, classe)
    aller(arbre, [arbre], None)


def mro_large(ix, t: str) -> set[str]:
    """Les classes dont `t` est un sous-type, tour numérique comprise (`bool` → `int` → `float` → `complex`)."""
    m = set(ix.mro(t)) if t in ix.classes else {t}
    for x in list(m):
        m |= set(TOUR_NUMERIQUE.get(x, ()))
    return m


def compatible(ix, valeur: set[str], attendu: set[str]) -> bool:
    """Une valeur d'un des types `valeur` est-elle acceptée par l'annotation `attendu` ? Exemple : ({builtins.bool}, {builtins.int}) →
    vrai ; ({builtins.str}, {pathlib.Path}) → faux."""
    return any(mro_large(ix, t) & attendu for t in valeur)


def forme_permise_c1(ix, annotation: str | None, types_annotation: set[str], accepte_none: bool, forme: str) -> bool:
    """La règle exacte du cas 21 élargie par C1 : la règle de G2 (`g2.forme_permise`, annotations natives), puis, quand l'annotation se
    résout en classes connues de l'index (`-> Path`, `-> np.ndarray`, `-> "Foo"`), une forme qui produit à coup sûr un natif que ces
    classes n'acceptent pas sort. Exemple : `-> Path` et `littéral:str` → faux ; `-> Path` et `appel` → vrai (type inconnu)."""
    if annotation is not None and not g2.forme_permise(annotation, forme):
        return False
    produit = g2.TYPES_DES_FORMES.get(forme)
    if produit is None or not types_annotation:
        return True
    if any(t not in ix.classes or t in ("builtins.object",) or t.startswith("typing.") or t.startswith("_typeshed.")
           for t in types_annotation):
        return True
    for p in produit:
        if p == "None":
            if accepte_none:
                return True
            continue
        q = PRODUITS_QUALIFIES.get(p)
        if q is None or compatible(ix, {q}, types_annotation):
            return True
    return False


class TypesDeFonction:
    """Ce que C1 dit d'une fonction annotée, pour le cas 21 : les classes de l'annotation de retour, et deux signes lus HORS de
    l'instruction `return` : un nom local (paramètre ou variable liée avant) dont le type est accepté par l'annotation ; un appel du corps
    dont le retour est accepté.

    Exemple (Cortex) : `def charger(chemin: Path) -> Path: p = chemin.with_suffix(".rkyv"); …; return p` → types {pathlib.Path}, nom
    compatible : oui (`chemin`, `p`), appel compatible : oui (`chemin.with_suffix`).
    """

    def __init__(self, an, f, pile: list, classe: str | None):
        self.an, self.f, self.pile, self.classe = an, f, pile + [f], classe
        ix = an.ix
        self.types = set(ix.types_de(f.returns, an.module, classe)) if f.returns is not None else set()
        texte_ann = ast.unparse(f.returns) if f.returns is not None else ""
        self.accepte_none = "None" in texte_ann or "Optional" in texte_ann
        self._noms: list[tuple[tuple, set[str]]] | None = None
        self._appels: list[tuple[tuple, set[str], set[int]]] | None = None

    def _types_des_noms(self):
        an, ix = self.an, self.an.ix
        sortie = []
        for nom, liaisons in an.locaux(self.f).items():
            for fin, sorte, noeud in liaisons:
                try:
                    if sorte == "param":
                        t = set(ix.types_de(noeud.annotation, an.module, self.classe)) if noeud.annotation is not None else set()
                    elif sorte == "valeur":
                        t = an.type_de(noeud, self.pile, self.classe)
                    elif sorte == "annotation" and noeud is not None:
                        t = set(ix.types_de(noeud, an.module, self.classe))
                    else:
                        t = set()
                except RecursionError:
                    t = set()
                if t:
                    sortie.append((fin, t))
        return sortie

    def _types_des_appels(self):
        sortie = []
        for n in g2.noeuds_du_corps(self.f):
            if isinstance(n, ast.Call):
                try:
                    v = set(self.an.appel(n, self.pile, self.classe).valeur)
                except RecursionError:
                    v = set()
                if v:
                    sortie.append(((n.lineno, n.col_offset), v, {id(x) for x in ast.walk(n)}))
        return sortie

    def signes(self, retour: ast.Return) -> tuple[str, str]:
        """(nom compatible, appel compatible) pour ce `return` : "oui" / "non", ou "inconnu" si l'annotation ne se résout pas."""
        if not self.types:
            return "inconnu", "inconnu"
        if self._noms is None:
            self._noms = self._types_des_noms()
            self._appels = self._types_des_appels()
        ix = self.an.ix
        pos = (retour.lineno, retour.col_offset)
        dans_retour = {id(x) for x in ast.walk(retour)}
        nom = any(fin <= pos and compatible(ix, t, self.types) for fin, t in self._noms)
        appel = any(p < pos and not (ids & dans_retour) and compatible(ix, v, self.types) for p, v, ids in self._appels)
        return ("oui" if nom else "non"), ("oui" if appel else "non")


def evenements_c1(an, texte: str) -> dict[str, list]:
    """Les événements des cas 21 et 37 d'un fichier analysé par C1 (`typage.Analyse`).

    21 : pour chaque `return valeur` d'une fonction annotée, le contexte de G2 ({annotation}) plus les classes de l'annotation et les deux
    signes de `TypesDeFonction` ; l'attendu est la forme (`g2.forme_de_retour`).
    37 : chaque `x.attr` lu (et `x / …`) dans une fonction dont l'objet est un `Path` — par la règle locale de G2 (`types_path_de_la_fonction`)
    OU par le type que C1 infère (`self.racine` posé `Path(…)` dans `__init__`, retour annoté `-> Path` d'une fonction du dépôt ou de
    typeshed) ; le contexte dit par quelle voie (`voie` : « G2 » ou « C1 seul ») et la production (`producteur`).
    """
    arbre = an.arbre
    ix = an.ix
    ev: dict[str, list] = {"21": [], "37": []}
    fonctions = {}
    path_g2: dict[int, dict[str, str]] = {}

    def visite(n, pile, classe):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fonctions[id(n)] = (n, pile, classe)
    parcourir_avec_portee(arbre, an.module, visite)
    # C1 ne type pas `self.x = racine` quand `racine` est un paramètre annoté (le membre est lu hors de la méthode) : complété ici.
    self_par_classe: dict[str, dict[str, set[str]]] = defaultdict(dict)
    for f, pile, classe in fonctions.values():
        if classe is None:
            continue
        params = {a.arg: a.annotation for a in f.args.posonlyargs + f.args.args + f.args.kwonlyargs if a.annotation is not None}
        for n in g2.noeuds_du_corps(f):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Attribute) \
                    and isinstance(n.targets[0].value, ast.Name) and n.targets[0].value.id == "self" \
                    and isinstance(n.value, ast.Name) and n.value.id in params:
                try:
                    t = set(ix.types_de(params[n.value.id], an.module, classe))
                except RecursionError:
                    t = set()
                if t:
                    self_par_classe[classe].setdefault(n.targets[0].attr, t)
    for f, pile, classe in fonctions.values():
        corps = g2.noeuds_du_corps(f)
        ann = g2.annotation_normale(f.returns)
        tf = TypesDeFonction(an, f, pile, classe)
        for n in corps:
            if isinstance(n, ast.Return) and n.value is not None and ann is not None:
                nc, ac = tf.signes(n)
                ev["21"].append(({"annotation": ann, "types": sorted(tf.types), "accepte None": tf.accepte_none, "nom compatible": nc,
                                  "appel compatible": ac, "ligne": n.lineno}, g2.forme_de_retour(n.value)))
        types_path = g2.types_path_de_la_fonction(f, corps)
        path_g2[id(f)] = types_path
        pile_f = pile + [f]
        for n in corps:
            objet, attendu = None, None
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, (ast.Name, ast.Attribute)):
                objet, attendu = n.value, n.attr
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and isinstance(n.left, (ast.Name, ast.Attribute)):
                objet, attendu = n.left, "/"
            if objet is None:
                continue
            if isinstance(objet, ast.Attribute) and not (isinstance(objet.value, ast.Name) and objet.value.id == "self"):
                continue
            if isinstance(objet, ast.Name) and objet.id in types_path:
                ev["37"].append(({"producteur": types_path[objet.id], "voie": "G2", "types": ["pathlib.Path"], "ligne": n.lineno}, attendu))
                continue
            try:
                t = an.type_de(objet, pile_f, classe)
            except RecursionError:
                t = set()
            complete = False
            if not t and isinstance(objet, ast.Attribute) and classe is not None:
                t = self_par_classe.get(classe, {}).get(objet.attr, set())
                complete = bool(t)
            if not t or not all(set(mro_large(ix, x)) & {"pathlib.PurePath"} for x in t):
                continue
            if isinstance(objet, ast.Attribute):
                prod = "self.x (paramètre annoté)" if complete else "self.x"
            else:
                liaison, _ = an.lier(objet.id, (objet.lineno, objet.col_offset), pile_f)
                sorte = liaison[1] if liaison and liaison[0] != "symbole" else "symbole"
                prod = {"param": "paramètre annoté", "valeur": "retour annoté", "annotation": "variable annotée",
                        "avec": "with"}.get(sorte, "C1")
            ev["37"].append(({"producteur": prod, "voie": "C1 seul", "types": sorted(t), "ligne": n.lineno}, attendu))
    return ev


def module_pour(base: str, chemin: str) -> str:
    from connaissance import typage
    if base == "commitpackft" or base == "cortex":
        return typage.module_du_fichier(base, chemin)
    return typage.module_du_chemin(chemin.split("/", 1)[1])


def analyser_un_fichier(index, base: str, chemin: str, texte: str):
    """`typage.Analyse` d'un fichier seul, dans un index de projet où ce fichier est un module (ses classes et `self.x` sont connus)."""
    from connaissance import typage
    ix = index.projet()
    module = module_pour(base, chemin)
    ix.ajouter_module(module, texte, "dépôt", chemin.endswith("__init__.py"))
    return typage.Analyse(ix, module, texte)


def passe_c1(limite_train: int = 8000, journal=print) -> dict:
    """La passe C1 : les fichiers de dev et de test du partage de P3 (comme G2) et ceux de Cortex donnent les exemples ; `limite_train`
    fichiers de train (ceux qui contiennent `->`, tirés par hachage) donnent les comptes du cas 21 avec les signes de C1. Un seul
    processus (l'index de C1 : 2,1 Go). Écrit `DONNEES/c1-{comptes,exemples}.pkl`."""
    import warnings
    import takalaya as tk
    from connaissance import typage
    from tuteurs import Exemple
    from tuteurs import g2_code_feuilles_banc as banc
    warnings.simplefilter("ignore")
    t0 = time.perf_counter()
    index = typage.construire_index(lambda s: None)
    journal(f"index C1 {time.perf_counter() - t0:.0f} s")
    prep = np.load(banc.PREPARATION)
    taches = []
    for b in banc.BASES_SOURCES:
        autorise, cote = prep[f"{b}|autorise"], prep[f"{b}|cote"]
        for i in range(len(autorise)):
            if autorise[i]:
                taches.append((b, i, int(cote[i])))
    train = sorted((t for t in taches if t[2] == 0), key=lambda t: g2.h64(f"c1:{t[0]}:{t[1]}"))
    autres = [t for t in taches if t[2] != 0]
    archives, fichiers = {}, {}
    comptes = g2.Comptes()
    exemples: dict[str, dict[str, list]] = {"dev": defaultdict(list), "test": defaultdict(list), "cortex": defaultdict(list)}
    stats = Counter()
    lus_train = 0
    mros: dict[str, list[str]] = {t: index.mro(t) for t in list(PRODUITS_QUALIFIES.values()) + list(TYPES_PATH) if t in index.classes}

    def noter_mro(ix, ctx):
        for t in ctx.get("types", []):
            if t not in mros and t in ix.classes:
                mros[t] = ix.mro(t)

    def lire(b, i):
        if b not in archives:
            archives[b] = tk.Archive.open(str(banc.BASES_DE_CODE / f"code-{b}.rkyv"))
            fichiers[b] = json.loads((banc.BASES_DE_CODE / f"code-{b}.index" / "fichiers.json").read_text(encoding="utf-8"))
        f = fichiers[b][i]
        return f, archives[b].source(f["calque"]) or ""
    for b, i, cote in autres + train:
        if cote == 0 and lus_train >= limite_train:
            break
        f, texte = lire(b, i)
        if cote == 0 and "->" not in texte:
            continue
        try:
            an = analyser_un_fichier(index, b, f["chemin"], texte)
            ev = evenements_c1(an, texte)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            stats["illisibles"] += 1
            continue
        if cote == 0:
            lus_train += 1
            for ctx, att in ev["21"]:
                comptes.compter("21c1", ("c1", ctx["annotation"], ctx["nom compatible"], ctx["appel compatible"]), att)
                comptes.compter("21c1", ("signes", ctx["nom compatible"], ctx["appel compatible"]), att)
                stats["21 train"] += 1
        else:
            nom = "dev" if cote == 1 else "test"
            for t, l in ev.items():
                for j, (ctx, att) in enumerate(l):
                    exemples[nom][t].append((g2.h64(f"{b}:{f['chemin']}:{t}:{j}"), Exemple(ctx, att, f"{b}:{f['chemin']}:{ctx['ligne']}")))
                    noter_mro(an.ix, ctx)
        stats[f"fichiers {('train', 'dev', 'test')[cote]}"] += 1
    journal(f"dev / test / train lus {dict(stats)} {time.perf_counter() - t0:.0f} s")
    a = tk.Archive.open(str(banc.BASES_DE_CODE / "code-cortex.rkyv"))
    tous = json.loads((banc.BASES_DE_CODE / "code-cortex.index" / "fichiers.json").read_text(encoding="utf-8"))
    analyses = typage.analyser_projet(index, a, tous, "cortex", {f["calque"] for f in tous})
    for f in tous:
        an = analyses.get(f["calque"])
        if an is None:
            continue
        try:
            ev = evenements_c1(an, a.source(f["calque"]) or "")
        except RecursionError:
            continue
        for t, l in ev.items():
            for j, (ctx, att) in enumerate(l):
                exemples["cortex"][t].append((g2.h64(f"cortex:{f['chemin']}:{t}:{j}"), Exemple(ctx, att, f"cortex:{f['chemin']}:{ctx['ligne']}")))
                noter_mro(an.ix, ctx)
    sortie = {c: {t: banc.plafonner_par_fichier([e for _, e in sorted(l, key=lambda x: x[0])[:banc.PLAFOND_PAR_TUTEUR]])
                  for t, l in d.items()} for c, d in exemples.items()}
    DONNEES.mkdir(parents=True, exist_ok=True)
    with (DONNEES / "c1-comptes.pkl").open("wb") as fo:
        pickle.dump({k: dict(v) for k, v in comptes.t.items()}, fo)
    with (DONNEES / "c1-exemples.pkl").open("wb") as fo:
        pickle.dump(sortie, fo)
    (DONNEES / "c1-mro.json").write_text(json.dumps(mros, ensure_ascii=False), encoding="utf-8")
    stats["secondes"] = round(time.perf_counter() - t0, 1)
    (DONNEES / "c1-passe.json").write_text(json.dumps(dict(stats), ensure_ascii=False, indent=1))
    journal(json.dumps(dict(stats), ensure_ascii=False))
    return sortie


class IndexLeger:
    """Ce que le tuteur 21 avec C1 lit de l'index au moment de la mesure, sans recharger les 2,1 Go : les MRO des classes rencontrées
    (écrites par `passe_c1` dans les exemples) — ici reconstruites depuis un dictionnaire {classe: mro}."""

    def __init__(self, mros: dict[str, list[str]]):
        self.classes = set(mros)
        self._mro = mros

    def mro(self, t: str) -> list[str]:
        return self._mro.get(t, [t])


def tuteur_forme_de_retour_c1(contexte: dict, comptes_g2, comptes_c1, ix, poids=(1.0, 0.3, 0.1, 0.05), exclusion: bool = True,
                              signes: bool = True) -> list:
    """Cas 21 avec les types de C1.

    Exemple (Cortex) : `-> Path`, un paramètre `chemin: Path` visible → `nom` monte (signe « nom compatible »), `littéral:str`,
    `f-chaîne`, `comparaison` sortent (règle exacte de C1 : un `Path` n'est pas un `str` ni un `bool`).
    Ce qu'elle fait : score = repli sur (annotation, nom compatible, appel compatible) compté au train avec C1, puis (annotation) de G2,
    puis (signes seuls), puis toutes annotations ; ne garde que les formes que `forme_permise_c1` permet.
    """
    c = contexte
    score: Counter = Counter()
    niveaux = []
    if signes:
        niveaux.append((poids[0], comptes_c1.lire("21c1", ("c1", c["annotation"], c["nom compatible"], c["appel compatible"]))))
    niveaux.append((poids[1], comptes_g2.lire("21", ("annotation", c["annotation"]))))
    if signes:
        niveaux.append((poids[2], comptes_c1.lire("21c1", ("signes", c["nom compatible"], c["appel compatible"]))))
    niveaux.append((poids[3], comptes_g2.lire("21", ("tout",))))
    for w, cnt in niveaux:
        total = sum(cnt.values())
        if total:
            for v, n in cnt.items():
                score[v] += w * n / total
    types = set(c.get("types", []))
    sortie = {}
    for f in set(g2.FORMES_DE_RETOUR) | set(score):
        ok = forme_permise_c1(ix, c["annotation"], types, c.get("accepte None", True), f) if exclusion else g2.forme_permise(c["annotation"], f)
        if ok:
            sortie[f] = score.get(f, 0.0)
    return g2.options_triees(sortie, "types")


def tuteur_chemin_c1(contexte: dict, comptes_g2, ix) -> list:
    """Cas 37 avec C1 : les membres du type inféré (un `PurePath` n'a ni `exists` ni `open`), rangés par les comptes de G2."""
    membres = set(g2.MEMBRES_PATH)
    types = contexte.get("types") or ["pathlib.Path"]
    if all("pathlib.Path" not in mro_large(ix, t) for t in types):
        membres = {m for m in membres if m in PUREPATH_PUBLICS} | {"/"}
    score = g2.repli(comptes_g2, "37", contexte, poids=(1.0, 0.3))
    return g2.options_triees({m: score.get(m, 0.0) for m in membres}, "types")


PUREPATH_PUBLICS = {m for m in dir(__import__("pathlib").PurePath) if not m.startswith("_")}


def mesurer_c1() -> dict:
    """Cas 21 et 37, avant (G2) / après (C1), sur les mêmes exemples (dev, test, Cortex)."""
    from tuteurs import couverture, ecrire_mesure
    from tuteurs import g2_code_feuilles_banc as banc
    comptes_g2 = banc.charger_comptes()
    with (DONNEES / "c1-comptes.pkl").open("rb") as f:
        comptes_c1 = g2.Comptes.depuis_dict(pickle.load(f))
    with (DONNEES / "c1-exemples.pkl").open("rb") as f:
        exemples = pickle.load(f)
    with (DONNEES / "c1-mro.json").open() as f:
        ix = IndexLeger(json.load(f))
    sortie = {}
    for cote, d in exemples.items():
        e21 = d.get("21", [])
        r21 = {"exemples": len(e21),
               "avant : G2": couverture(lambda c: g2.tuteur_forme_de_retour(c, comptes_g2), e21),
               "après : C1 (règle + signes)": couverture(lambda c: tuteur_forme_de_retour_c1(c, comptes_g2, comptes_c1, ix), e21),
               "C1 règle seule": couverture(lambda c: tuteur_forme_de_retour_c1(c, comptes_g2, comptes_c1, ix, signes=False), e21),
               "C1 signes seuls": couverture(lambda c: tuteur_forme_de_retour_c1(c, comptes_g2, comptes_c1, ix, exclusion=False), e21),
               "témoin G2 (toutes formes)": couverture(lambda c: g2.temoin_forme_de_retour(c, comptes_g2), e21)}
        resolus = [e for e in e21 if e.contexte["types"]]
        r21["annotation résolue par C1"] = len(resolus)
        r21["sur les annotations résolues : avant"] = couverture(lambda c: g2.tuteur_forme_de_retour(c, comptes_g2), resolus)
        r21["sur les annotations résolues : après"] = couverture(lambda c: tuteur_forme_de_retour_c1(c, comptes_g2, comptes_c1, ix), resolus)
        hors_natifs = [e for e in resolus if g2.ACCEPTE.get(e.contexte["annotation"]) is None]
        r21["annotations hors table de G2 (Path, ndarray, classes du dépôt…)"] = len(hors_natifs)
        r21["hors table : avant"] = couverture(lambda c: g2.tuteur_forme_de_retour(c, comptes_g2), hors_natifs)
        r21["hors table : après"] = couverture(lambda c: tuteur_forme_de_retour_c1(c, comptes_g2, comptes_c1, ix), hors_natifs)
        r21["signes"] = dict(Counter((e.contexte["nom compatible"], e.contexte["appel compatible"]) for e in e21).most_common())
        r21["signes"] = {f"{a}/{b}": n for (a, b), n in r21["signes"].items()}
        e37 = d.get("37", [])
        g = [e for e in e37 if e.contexte["voie"] == "G2"]
        neufs = [e for e in e37 if e.contexte["voie"] == "C1 seul"]
        r37 = {"exemples (avant : règle locale de G2)": len(g), "exemples (après : G2 ∪ C1)": len(e37), "C1 seul": len(neufs),
               "producteurs C1 seul": dict(Counter(e.contexte["producteur"] for e in neufs)),
               "tuteur G2, exemples de G2": couverture(lambda c: g2.tuteur_chemin(c, comptes_g2), g),
               "tuteur G2, exemples C1 seul": couverture(lambda c: g2.tuteur_chemin(c, comptes_g2), neufs),
               "tuteur C1, exemples C1 seul": couverture(lambda c: tuteur_chemin_c1(c, comptes_g2, ix), neufs),
               "tuteur C1, tous": couverture(lambda c: tuteur_chemin_c1(c, comptes_g2, ix), e37),
               "témoin alphabétique, C1 seul": couverture(lambda c: g2.temoin_chemin(c), neufs)}
        sortie[cote] = {"21": r21, "37": r37}
        print(cote, "21", {k: v["couverture"] for k, v in r21.items() if isinstance(v, dict) and "couverture" in v}, flush=True)
        print(cote, "37", {k: (v["couverture"] if isinstance(v, dict) and "couverture" in v else v) for k, v in r37.items()}, flush=True)
    (DONNEES / "mesures-c1.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    ecrire_mesure("code", 121, "forme rendue selon le type de retour, avec les types de C1", sortie["dev"]["21"]["après : C1 (règle + signes)"],
                  {"jeu": "les `return` des fonctions annotées des fichiers de dev du partage de P3 ; test et Cortex à part",
                   "comptes": "G2 (annotation) + 8 000 fichiers de train relus avec C1 (annotation × signes)",
                   **{c: v["21"] for c, v in sortie.items()}})
    ecrire_mesure("code", 137, "membres d'un Path, objets typés par C1 (self.x, retour annoté)", sortie["cortex"]["37"]["tuteur C1, exemples C1 seul"],
                  {"jeu": "attributs lus sur un objet que C1 type `Path` ; Cortex (annoté) ; dev et test du partage de P3",
                   **{c: v["37"] for c, v in sortie.items()}})
    return sortie


# ═══════════════════════════════ cas 10 : les noms neufs d'un commit, avec les mots du message ═══════════════════════════════

CPF_DONNEES = RACINE_POC / "data" / "jeux" / "code" / "commitpackft" / "data.jsonl"
CPF_PARTAGE = RACINE_POC / "data" / "jeux" / "temoin" / "partage-commitpackft-20261101.json"
CORTEX_PARTAGE = RACINE_POC / "data" / "jeux" / "code" / "partage-commits-20261101.json"
RE_MOT = re.compile(r"[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]*")


def sans_accents(mot: str) -> str:
    """`modèle` → `modele` (les identifiants de Cortex s'écrivent sans accents)."""
    return "".join(c for c in unicodedata.normalize("NFKD", mot) if not unicodedata.combining(c))


def mots_du_message(message: str) -> tuple[list[str], list[str]]:
    """(mots utiles du message, identifiants écrits tels quels dans le message).

    Exemple : « Add `load_config` helper and retry on timeout » → (["add", "load", "config", "helper", "retry", "timeout"],
    ["load_config"]). Les mots vides (`the`, `de`, `pour`…) sortent ; les accents sont retirés (`modèle` → `modele`).
    Ce qu'elle fait : les mots de la première ligne d'abord, puis du reste ; un identifiant « écrit tel quel » contient `_` ou une majuscule
    interne (`load_config`, `getConfig`) ou est entre accents graves."""
    texte = message.strip()
    premiere, _, reste = texte.partition("\n")
    ids = []
    for m in re.findall(r"`([^`]+)`", texte):
        for x in RE_MOT.findall(m):
            ids.append(sans_accents(x))
    mots = []
    for bloc in (premiere, reste):
        for x in RE_MOT.findall(bloc):
            xs = sans_accents(x)
            if ("_" in xs.strip("_") or re.search(r"[a-z][A-Z]", xs)) and xs.isidentifier():
                ids.append(xs)
            for m in g2.decouper_identifiant(xs):
                if m not in g2.MOTS_VIDES and len(m) > 1 and not m.isdigit():
                    mots.append(m)
    return list(dict.fromkeys(mots)), list(dict.fromkeys(ids))


def style_des_noms(noms: list[str]) -> str:
    """« serpent » (`charger_base`) ou « chameau » (`chargerBase`) : le style majoritaire des noms du fichier."""
    chameau = sum(1 for n in noms if re.search(r"[a-z][A-Z]", n) and "_" not in n.strip("_"))
    serpent = sum(1 for n in noms if "_" in n.strip("_"))
    return "chameau" if chameau > serpent else "serpent"


def joindre(mots: list[str], style: str, prefixe: str = "") -> str:
    if style == "chameau":
        corps = mots[0] + "".join(m.capitalize() for m in mots[1:]) if mots else ""
        if prefixe:
            p = prefixe.rstrip("_")
            return ("_" if prefixe.startswith("_") and p.lstrip("_") else "") + p.lstrip("_") + corps[:1].upper() + corps[1:] if p.lstrip("_") else prefixe + corps
        return corps
    return prefixe + "_".join(mots)


@dataclass(frozen=True)
class PoidsMessage:
    """Les poids du tuteur « nom neuf avec le message » (réglés sur des commits de TRAIN de CommitPackFT)."""

    identifiant: float = 3.0       # un identifiant écrit tel quel dans le message
    mot: float = 1.0               # préfixe du fichier + un mot du message
    deux: float = 1.5              # préfixe + deux mots consécutifs du message
    trois: float = 1.0             # préfixe + trois mots consécutifs
    corps: float = 0.8             # bonus quand le mot du message est aussi un mot du corps (10 b) ou de l'appel (10 a)
    base: float = 1.0              # poids des scores du tuteur de G2 (normalisés à [0, 1])


def candidats_du_message(message: str, prefixes: dict[str, float], style: str, mots_contexte: set[str], poids: PoidsMessage,
                         premiers: int = 8) -> dict[str, float]:
    """Les noms fabriqués depuis le message : identifiants écrits, préfixe + 1, 2 ou 3 mots consécutifs (dans l'ordre du message,
    les `premiers` mots seulement), dans le style du fichier. Exemple : message « Add retry on timeout », préfixes {"": 1, "_": 0,3},
    style serpent → {"retry_timeout": …, "retry": …, "_retry": …, "timeout": …}."""
    mots, ids = mots_du_message(message)
    mots = mots[:premiers]
    score: dict[str, float] = {}

    def ajouter(nom: str, s: float) -> None:
        if nom.isidentifier() and not keyword.iskeyword(nom):
            score[nom] = max(score.get(nom, 0.0), s)
    for k, i in enumerate(ids[:6]):
        ajouter(i, poids.identifiant * (1.0 - 0.1 * k))
    total = sum(prefixes.values()) or 1.0
    for p, wp in prefixes.items():
        part = wp / total
        for k, m in enumerate(mots):
            rang = 1.0 - 0.06 * k
            bonus = poids.corps if m in mots_contexte else 0.0
            ajouter(joindre([m], style, p), part * (poids.mot + bonus) * rang)
            if k + 1 < len(mots):
                b2 = poids.corps * ((m in mots_contexte) + (mots[k + 1] in mots_contexte)) / 2
                ajouter(joindre([m, mots[k + 1]], style, p), part * (poids.deux + b2) * rang)
            if k + 2 < len(mots):
                ajouter(joindre(mots[k:k + 3], style, p), part * poids.trois * rang)
    return score


def prefixes_du_fichier(soeurs: list[str], fichier_de_test: bool) -> dict[str, float]:
    """Les préfixes des fonctions sœurs (`charger_`, `_`, `test_`, `get`…), comptés ; le préfixe vide toujours permis."""
    prefixes: Counter = Counter()
    for s in soeurs:
        if s.startswith("__") and s.endswith("__"):
            continue
        prive = "_" if s.startswith("_") else ""
        if "_" in s.strip("_"):
            m = s.lstrip("_").split("_")
            prefixes[prive + m[0] + "_"] += 1
        else:
            mots = g2.decouper_identifiant(s)
            prefixes[prive + (mots[0] + "_" if len(mots) > 1 else "")] += 1
    if fichier_de_test:
        prefixes["test_"] += 3
    prefixes[""] += 0.5
    return dict(prefixes.most_common(6))


def _normaliser(opts: list) -> dict[str, float]:
    if not opts:
        return {}
    haut = max(o.score for o in opts) or 1.0
    bas = min(o.score for o in opts)
    return {o.valeur: (o.score - bas) / ((haut - bas) or 1.0) for o in opts}


def tuteur_nom_de_fonction_message(contexte: dict, comptes, poids: PoidsMessage = PoidsMessage()) -> list:
    """Cas 10 b avec la demande : le nom d'une fonction neuve d'un commit, par les mots du message et les conventions du fichier.

    Exemple (CommitPackFT) : message « Add get_user_by_email helper », sœurs `get_user`, `get_group` → `get_user_by_email` (écrit tel quel),
    puis `get_user_email`, `get_email`…
    Ce qu'elle fait : les candidats de G2 (`tuteur_nom_de_fonction` : préfixes des sœurs × mots du corps), normalisés à [0, 1] et pondérés par
    `poids.base`, plus les candidats du message (`candidats_du_message`) ; une même valeur additionne ses scores. Liste bornée à 60.
    """
    base = _normaliser(g2.tuteur_nom_de_fonction(contexte, comptes))
    mots_contexte = {x for m in contexte["mots du corps"] for x in g2.decouper_identifiant(m)} | \
        {x for p in contexte["paramètres"] for x in g2.decouper_identifiant(p)}
    style = style_des_noms(contexte["sœurs"])
    msg = candidats_du_message(contexte.get("message", ""), prefixes_du_fichier(contexte["sœurs"], contexte.get("fichier de test")), style,
                               mots_contexte, poids)
    score = Counter({k: poids.base * v for k, v in base.items()})
    for k, v in msg.items():
        score[k] += v
    return g2.options_triees(score, "historique", 60)


def tuteur_nom_de_variable_message(contexte: dict, comptes, poids: PoidsMessage = PoidsMessage()) -> list:
    """Cas 10 a avec la demande : la variable neuve qui reçoit un appel, par les comptes de G2, les noms tirés de l'appel et les mots du
    message (sans préfixe : une variable locale n'en prend pas). Exemple : `⟨?⟩ = requests.get(url)`, message « Retry the download on
    timeout » → `response` (comptes), `download`, `retry_download`…"""
    base = _normaliser(g2.tuteur_nom_de_variable(contexte, comptes))
    mots_appel = set(g2.decouper_identifiant(g2.dernier(contexte["appelé"])))
    msg = candidats_du_message(contexte.get("message", ""), {"": 1.0}, contexte.get("style", "serpent"), mots_appel, poids)
    score = Counter({k: poids.base * v for k, v in base.items()})
    for k, v in msg.items():
        score[k] += v
    return g2.options_triees(score, "historique", 40)


def noms_neufs_d_un_commit(avant: str, apres: str, chemin: str, message: str) -> dict[str, list]:
    """Les événements 10 a / 10 b du fichier d'après dont le nom attendu n'est écrit nulle part dans le fichier d'avant (un nom NEUF du
    commit), avec le message dans le contexte. Exemple : avant sans `retry_download`, après `def retry_download(url): …` → un exemple
    10 b d'attendu `retry_download`."""
    ev = g2.evenements_du_fichier(apres, chemin)
    if not ev:
        return {}
    ids_avant = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", avant))
    style = style_des_noms(list(ids_avant | set(re.findall(r"def\s+([A-Za-z_]\w*)", apres))))
    sortie: dict[str, list] = {"10a": [], "10b": []}
    for t in ("10a", "10b"):
        for ctx, attendu in ev.get(t, []):
            if attendu in ids_avant or attendu.startswith("__"):
                continue
            ctx = dict(ctx)
            ctx["message"] = message
            ctx["style"] = style
            if t == "10b":
                ctx["sœurs"] = [s for s in ctx["sœurs"] if s in ids_avant]    # les fonctions déjà là, pas les autres neuves
            sortie[t].append((ctx, attendu))
    return sortie


def exemples_commitpackft(parts=("train", "dev", "test"), limite_train: int | None = 3000) -> dict[str, dict[str, list]]:
    """Les noms neufs des commits de CommitPackFT, par côté du partage par dépôt du témoin (train / dev / test) ; au train, au plus
    `limite_train` commits (tirés par hachage) pour régler les poids."""
    from tuteurs import Exemple
    partage = json.loads(CPF_PARTAGE.read_text())
    cote = {}
    for p in parts:
        ids = partage[p]
        if p == "train" and limite_train:
            ids = sorted(ids, key=lambda i: g2.h64(f"g2b:{i}"))[:limite_train]
        for i in ids:
            cote[i] = p
    sortie = {p: {"10a": [], "10b": []} for p in parts}
    with CPF_DONNEES.open() as f:
        for i, ligne in enumerate(f):
            if i not in cote:
                continue
            enr = json.loads(ligne)
            ev = noms_neufs_d_un_commit(enr["old_contents"], enr["new_contents"], enr["new_file"], enr["message"])
            for t, l in ev.items():
                for ctx, att in l:
                    sortie[cote[i]][t].append(Exemple(ctx, att, f"CommitPackFT {cote[i]} ligne {i} {enr['new_file']} « {enr['message'][:60]} »"))
    return sortie


def exemples_cortex_commits() -> dict[str, dict[str, list]]:
    """Les noms neufs des 100 commits de Cortex tenus à part (`partage-commits-20261101.json`, 50 dev / 50 test) : fichier d'avant au
    parent, d'après au commit (`git show`)."""
    import subprocess
    from tuteurs import Exemple
    partage = json.loads(CORTEX_PARTAGE.read_text())
    sortie = {p: {"10a": [], "10b": []} for p in ("dev", "test")}

    def montrer(rev: str, chemin: str) -> str:
        r = subprocess.run(["git", "-C", str(RACINE_POC.parent), "show", f"{rev}:{chemin}"], capture_output=True)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    for p in ("dev", "test"):
        for c in partage[p]:
            for chemin in c["fichiers_M"]:
                if not chemin.endswith(".py"):
                    continue
                avant, apres = montrer(c["parent"], chemin), montrer(c["sha"], chemin)
                ev = noms_neufs_d_un_commit(avant, apres, chemin, c["message"])
                for t, l in ev.items():
                    for ctx, att in l:
                        sortie[p][t].append(Exemple(ctx, att, f"Cortex {p} {c['sha7']} {chemin} « {c['message'][:60]} »"))
    return sortie


def regler_poids_message(exemples_10b: list, exemples_10a: list, comptes) -> PoidsMessage:
    """Descente coordonnée (couverture à 1 + à 5 / 2) sur des commits de TRAIN de CommitPackFT, pour les deux tuteurs ensemble."""
    from tuteurs import couverture

    def mesure(pw):
        a = couverture(lambda c: tuteur_nom_de_fonction_message(c, comptes, pw), exemples_10b)["couverture"]
        b = couverture(lambda c: tuteur_nom_de_variable_message(c, comptes, pw), exemples_10a)["couverture"]
        return (a["1"] + a["5"] / 2) * len(exemples_10b) + (b["1"] + b["5"] / 2) * len(exemples_10a)
    pw = PoidsMessage()
    meilleur = mesure(pw)
    for _ in range(2):
        for champ in ("identifiant", "mot", "deux", "trois", "corps", "base"):
            v0 = getattr(pw, champ)
            for v in (v0 * 0.5, v0 * 2, v0 + 0.5, max(0.0, v0 - 0.5)):
                essai = PoidsMessage(**{**asdict(pw), champ: v})
                m = mesure(essai)
                if m > meilleur + 1e-9:
                    meilleur, pw = m, essai
        print("réglage", round(meilleur, 2), asdict(pw), flush=True)
    return pw


def mesurer_cas10() -> dict:
    """Le cas 10 sur les commits tenus à part : G2 seul (conventions + corps) contre G2 + mots du message, poids réglés au train."""
    from tuteurs import couverture, ecrire_mesure
    from tuteurs import g2_code_feuilles_banc as banc
    debut = time.perf_counter()
    comptes = banc.charger_comptes()
    cpf = exemples_commitpackft()
    cor = exemples_cortex_commits()
    pw = regler_poids_message(cpf["train"]["10b"], cpf["train"]["10a"], comptes)
    jeux = {"CommitPackFT dev": cpf["dev"], "CommitPackFT test": cpf["test"], "Cortex dev": cor["dev"], "Cortex test": cor["test"],
            "CommitPackFT train (réglage)": cpf["train"]}
    sortie = {"poids réglés (train CommitPackFT)": asdict(pw)}
    for nom, ex in jeux.items():
        r = {}
        for t, avec, sans in (("10b", tuteur_nom_de_fonction_message, g2.tuteur_nom_de_fonction),
                              ("10a", tuteur_nom_de_variable_message, g2.tuteur_nom_de_variable)):
            e = ex[t]
            r[t] = {"exemples": len(e), "G2 seul": couverture(lambda c: sans(c, comptes), e),
                    "G2 + message": couverture(lambda c: avec(c, comptes, pw), e),
                    "message seul": couverture(lambda c: avec(c, comptes, PoidsMessage(**{**asdict(pw), "base": 0.0})), e)}
            print(nom, t, len(e), {k: v["couverture"] for k, v in r[t].items() if isinstance(v, dict)}, flush=True)
        sortie[nom] = r
    concrets = []
    for e in cpf["dev"]["10b"]:
        opts = tuteur_nom_de_fonction_message(e.contexte, comptes, pw)[:5]
        if any(o.valeur == e.attendu for o in opts):
            concrets.append({"provenance": e.provenance, "message": e.contexte["message"][:200], "sœurs": e.contexte["sœurs"][:8],
                             "options": [(o.valeur, round(o.score, 3)) for o in opts], "attendu": e.attendu,
                             "G2 seul": [o.valeur for o in g2.tuteur_nom_de_fonction(e.contexte, comptes)[:5]]})
            if len(concrets) >= 3:
                break
    sortie["cas concrets"] = concrets
    sortie["secondes"] = round(time.perf_counter() - debut, 1)
    DONNEES.mkdir(parents=True, exist_ok=True)
    (DONNEES / "mesures-cas10-commits.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    ecrire_mesure("code", 110, "nom d'une fonction neuve d'un commit, avec les mots du message",
                  sortie["CommitPackFT dev"]["10b"]["G2 + message"],
                  {"jeu": "noms neufs (absents du fichier d'avant) des commits de CommitPackFT dev (dépôts tenus à part) ; test et Cortex à part",
                   "comptes": "G2 (fichiers de train du partage de P3) ; poids du message réglés sur 3 000 commits de train de CommitPackFT",
                   **{k: v for k, v in sortie.items() if k != "cas concrets"}, "cas concrets": concrets})
    return sortie


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="commande")
    sp.add_parser("a-priori")
    sp.add_parser("cas10")
    pc = sp.add_parser("passe-c1")
    pc.add_argument("--limite-train", type=int, default=8000)
    sp.add_parser("mesurer-c1")
    sp.add_parser("mesure-106")
    sp.add_parser("cas-concrets")
    b = sp.add_parser("balayer")
    b.add_argument("--cote", default="dev")
    b.add_argument("--ouvriers", type=int, default=2)
    b.add_argument("--nombre", type=int, default=None)
    b.add_argument("--politiques", nargs="*", default=None)
    b.add_argument("--nom", default=None)
    bo = sp.add_parser("boucle")
    bo.add_argument("--modele", choices=tuple(MODELES), default="f4")
    bo.add_argument("--cote", default="dev")
    bo.add_argument("--politique", default="réseau seul")
    bo.add_argument("--ouvriers", type=int, default=2)
    bo.add_argument("--nombre", type=int, default=None)
    a = p.parse_args()
    if a.commande == "a-priori":
        preparer_a_priori()
    elif a.commande == "passe-c1":
        import warnings
        warnings.filterwarnings("ignore")
        passe_c1(a.limite_train)
    elif a.commande == "mesurer-c1":
        mesurer_c1()
    elif a.commande == "cas-concrets":
        cas_concrets_combinaison()
    elif a.commande == "mesure-106":
        print(json.dumps(ecrire_mesure_combinaison(), ensure_ascii=False))
    elif a.commande == "cas10":
        import warnings
        warnings.filterwarnings("ignore", category=SyntaxWarning)
        mesurer_cas10()
    elif a.commande == "balayer":
        pols = [POLITIQUES_NOMMEES[n] for n in a.politiques] if a.politiques else None
        balayer(a.cote, a.ouvriers, a.nombre, pols, a.nom)
    elif a.commande == "boucle":
        boucle(a.modele, a.cote, POLITIQUES_NOMMEES[a.politique], a.ouvriers, a.nombre)


if __name__ == "__main__":
    main()
