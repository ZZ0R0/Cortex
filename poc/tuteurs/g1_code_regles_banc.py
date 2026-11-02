"""Le banc des tuteurs du groupe G1 (code, règles et flux de données) : comptes côté train, exemples tenus à part, mesure sans réseau.

À quoi ça sert : chaque tuteur de `g1_code_regles.py` et `g1_code_regles_takalaya.py` est jugé par deux nombres (PLAN-TUTEUR §1.2) : la
couverture à 1 / 5 / 20 et la taille de la liste, sur des exemples que les comptes n'ont jamais vus, à côté d'un témoin naïf (la liste
sans le tuteur).

Le partage (aucune fuite : ce qui sert à compter n'est jamais ce qui sert à mesurer) :
- **train** (compté) : les fichiers du côté `train` des bases `code-*.rkyv` — CommitPackFT train (partage du témoin par DÉPÔT, graine
  20261101 : aucun dépôt du dev ou du test n'y est), la bibliothèque standard et les paquets tiers hors des côtés dev / test de P3 (partage
  98 / 1 / 1 par fichier, `data/jeux/trous/preparation.npz`) ; un fichier de train qui est une autre version d'un fichier de dev ou de
  test est exclu (`connaissance.successions.cotes_des_fichiers`, la même règle que C0) ;
- **tenus à part** (mesurés) : CommitPackFT dev (`cpft-dev`, 673 fichiers) et test (`cpft-test`, 1 779), les fichiers du côté test de
  P3 dans la bibliothèque et les paquets (`p3-test`), et Cortex `poc/` (`cortex`, 290 fichiers, base `code-cortex.rkyv`).
Le texte de chaque fichier est lu dans sa base (`Archive.source(calque du fichier)`), comme ses arbres.

Exemple : `cd poc && ./lancer.sh ../.venv/bin/python -m tuteurs.g1_code_regles_banc comptes --ouvriers 2` puis
`… g1_code_regles_banc mesurer` → `data/mesures/tuteurs/code-<n>.json` et `data/tuteurs/g1_code_regles/cas-concrets.json`.
"""

from __future__ import annotations

import argparse
import json
import pickle
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

import numpy as np  # noqa: E402

from tuteurs import Exemple, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g1_code_regles as g  # noqa: E402

DONNEES = RACINE_POC / "data" / "tuteurs" / "g1_code_regles"
BASES = RACINE_POC / "data" / "takalaya"
BASES_DU_CORPUS = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft", "cortex")
TENUS_A_PART = ("cpft-dev", "cpft-test", "p3-test", "cortex")
GRAINE = 20261102
N_MAX = 20_000            # exemples mesurés par cas et par côté (tirés au hasard, graine fixe)


def journal(texte: str) -> None:
    print(time.strftime("%H:%M:%S"), texte, flush=True)


# ═══════════════════════════════ les fichiers et leurs côtés ═══════════════════════════════

def cotes_de_la_base(base: str) -> dict[int, str]:
    """calque du fichier → côté (train, cpft-dev, cpft-test, p3-dev, p3-test, cortex, exclu), la règle de C0
    (`connaissance.successions.cotes_des_fichiers`) sans relire les arbres."""
    from connaissance.successions import charger_preparation, cotes_des_fichiers

    class _A:
        pass
    a = _A()
    a.fichiers = json.loads((BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))
    return cotes_des_fichiers(base, a, None if base == "cortex" else charger_preparation())


def fichiers_du_cote(cotes_voulus: set[str]) -> list[tuple[str, int, str, str]]:
    """[(base, calque, chemin, côté)] des fichiers des côtés voulus, dans l'ordre des bases puis de `fichiers.json`."""
    sortie = []
    for base in BASES_DU_CORPUS:
        if not (BASES / f"code-{base}.rkyv").exists():
            continue
        fichiers = json.loads((BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))
        cotes = cotes_de_la_base(base)
        for f in fichiers:
            c = cotes.get(f["calque"])
            if c in cotes_voulus:
                sortie.append((base, f["calque"], f["chemin"], c))
    return sortie


_ARCHIVES: dict = {}


def texte_du_fichier(base: str, calque: int) -> str | None:
    import takalaya as tk
    if base not in _ARCHIVES:
        _ARCHIVES[base] = tk.Archive.open(str(BASES / f"code-{base}.rkyv"))
    return _ARCHIVES[base].source(calque)


# ═══════════════════════════════ les comptes (côté train) ═══════════════════════════════

def _ouvrier_init() -> None:
    g.utiliser(bibliotheque=g.Bibliotheque())


def _compter_lot(lot: list) -> dict:
    C = g.Comptes()
    for base, calque, chemin, _ in lot:
        texte = texte_du_fichier(base, calque)
        if not texte:
            continue
        try:
            F = g.Fichier(texte, chemin)
        except (SyntaxError, ValueError, RecursionError):
            C.divers["fichiers illisibles"] += 1
            continue
        try:
            g.compter_fichier(F, C)
            compter_natifs(F, C)
        except RecursionError:
            C.divers["fichiers trop profonds"] += 1
    return C.etat()


def compter_natifs(F, C) -> None:
    """La fréquence des natifs lus (`len`, `print`, `isinstance`) : le score des natifs du cas 27."""
    import ast
    for n in ast.walk(F.arbre):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in g.NATIFS:
            C.t["27-natifs"][("tout",)][n.id] += 1


def commande_comptes(ouvriers: int, limite: int | None) -> None:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    fichiers = fichiers_du_cote({"train"})
    if limite:
        random.Random(GRAINE).shuffle(fichiers)
        fichiers = fichiers[:limite]
    journal(f"train : {len(fichiers)} fichiers")
    lots = [fichiers[i:i + 100] for i in range(0, len(fichiers), 100)]
    C = g.Comptes()
    t0 = time.time()
    with mp.get_context("fork").Pool(ouvriers, initializer=_ouvrier_init) as pool:
        for i, etat in enumerate(pool.imap_unordered(_compter_lot, lots)):
            C.fusionner(g.Comptes.depuis(etat))
            if i % 20 == 0:
                journal(f"lots {i + 1} / {len(lots)} ({time.time() - t0:.0f} s)")
    journal(f"comptés : {dict(C.divers)}")
    catalogue = g.catalogue_des_paires(C.listes.pop("9", []))
    journal(f"paires : {len(catalogue['paires'])} éléments ont un partenaire")
    with open(DONNEES / "comptes-ast.pkl", "wb") as f:
        pickle.dump({"comptes": C.etat(), "paires": catalogue}, f)
    journal(f"écrit {DONNEES / 'comptes-ast.pkl'}")


def charger_comptes() -> tuple:
    with open(DONNEES / "comptes-ast.pkl", "rb") as f:
        d = pickle.load(f)
    return g.Comptes.depuis(d["comptes"]), d["paires"]


# ═══════════════════════════════ les cas 1 et 27 (arbres de takalaya) ═══════════════════════════════

def commande_takalaya() -> None:
    """Cas 1 : les comptes de grammaire sur le train de chaque base, les pas tenus à part tirés au hasard. Cas 27 : les lectures de noms
    tenues à part (CommitPackFT dev / test, Cortex) avec leur contexte (`visible_names`). Une base ouverte à la fois."""
    from connaissance.arbres import ArbreDeBase
    from connaissance.successions import preparer_fichiers
    from tuteurs import g1_code_regles_takalaya as gt
    C, _ = charger_comptes()
    natifs = C.get("27-natifs", ("tout",)) or Counter()
    comptes1: dict = defaultdict(Counter)
    tenus1: dict[str, list] = defaultdict(list)
    tenus27: dict[str, list] = defaultdict(list)
    grammaire = None
    rng = np.random.default_rng(GRAINE)
    for base in BASES_DU_CORPUS:
        t0 = time.time()
        A = ArbreDeBase(base)
        G = gt.Grammaire(A.a)
        grammaire = grammaire or G
        cotes = cotes_de_la_base(base)
        masques = preparer_fichiers(A, cotes)
        if "train" in masques:
            ev = gt.evenements_1(A, G, masques["train"])
            for k, v in gt.comptes_1(A, ev).items():
                comptes1[k].update(v)
            journal(f"{base} : {len(ev)} pas de train ({time.time() - t0:.0f} s)")
        for cote in TENUS_A_PART:
            if cote not in masques:
                continue
            ev = gt.evenements_1(A, G, masques[cote])
            if len(ev) > N_MAX:
                ev = ev[rng.choice(len(ev), N_MAX, replace=False)]
            tenus1[cote] += [(c, a, f"{base}") for c, a in gt.exemples_1(A, ev)]
            if base in ("commitpackft", "cortex"):
                P = gt.Portee(A)
                L = P.lectures(masques[cote])
                if len(L) > 5000:
                    L = L[np.sort(rng.choice(len(L), 5000, replace=False))]
                for n in L.tolist():
                    try:
                        ctx = P.contexte(n, natifs)
                    except Exception:
                        continue
                    tenus27[cote].append((ctx, A.nom(n), f"{base} fichier #{int(A.fichier[n])} octet {int(A.debut[n])}"))
            journal(f"{base} {cote} : cas 1 {len(tenus1[cote])}, cas 27 {len(tenus27[cote])}")
        del A
    with open(DONNEES / "takalaya.pkl", "wb") as f:
        pickle.dump({"comptes1": dict(comptes1), "tenus1": dict(tenus1), "tenus27": dict(tenus27)}, f)
    journal("écrit takalaya.pkl")


# ═══════════════════════════════ les exemples tenus à part (ast) ═══════════════════════════════

def commande_exemples() -> None:
    """Les événements des fichiers tenus à part, par cas et par côté (tirés au hasard au-delà de N_MAX)."""
    C, paires = charger_comptes()
    g.utiliser(C, g.Bibliotheque(), paires)
    tenus: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    fichiers = fichiers_du_cote(set(TENUS_A_PART))
    journal(f"tenus à part : {Counter(c for *_, c in fichiers)}")
    illisibles = Counter()
    violations18 = Counter()
    for i, (base, calque, chemin, cote) in enumerate(fichiers):
        texte = texte_du_fichier(base, calque)
        if not texte:
            continue
        try:
            F = g.Fichier(texte, chemin)
            evs = g.evenements_du_fichier(F)
        except (SyntaxError, ValueError, RecursionError):
            illisibles[cote] += 1
            continue
        m = g.module_18(F)
        if m is not None:
            violations18[cote + " modules"] += 1
            violations18[cote + " violations"] += g.violations_18(m)
        for cas, liste in evs.items():
            for ctx, att in liste:
                tenus[cote][cas].append((ctx, att, chemin))
        if i % 500 == 0:
            journal(f"{i} / {len(fichiers)}")
    rng = random.Random(GRAINE)
    sortie = {}
    for cote, par_cas in tenus.items():
        sortie[cote] = {}
        for cas, liste in par_cas.items():
            if len(liste) > N_MAX:
                liste = rng.sample(liste, N_MAX)
            sortie[cote][cas] = liste
    with open(DONNEES / "exemples-ast.pkl", "wb") as f:
        pickle.dump({"tenus": sortie, "illisibles": dict(illisibles), "violations18": dict(violations18)}, f)
    journal(f"écrit exemples-ast.pkl ; illisibles {dict(illisibles)} ; règle 18 {dict(violations18)}")


# ═══════════════════════════════ la mesure ═══════════════════════════════

def _ex(liste: list, filtre=None, attendu=None) -> list[Exemple]:
    sortie = []
    for ctx, att, prov in liste:
        if filtre is not None and not filtre(ctx, att):
            continue
        sortie.append(Exemple(ctx, attendu(att) if attendu else att, prov))
    return sortie


def _membre(option, attendu) -> bool:
    return option in attendu


def _court(o) -> dict:
    v = o.valeur
    return {"valeur": v if isinstance(v, (str, int, float)) else repr(v), "score": round(float(o.score), 4), "source": o.source}


def cas_concret(tuteur, exemples: list[Exemple], rng: random.Random, filtre=None, decrire=None) -> dict | None:
    """Un exemple tiré au hasard (graine fixe) : son contexte décrit, la liste rendue (5 premières options) et l'attendu."""
    candidats = [e for e in exemples if filtre is None or filtre(e)]
    if not candidats:
        return None
    e = rng.choice(candidats)
    options = sorted(tuteur(e.contexte), key=lambda o: -o.score)
    att = e.attendu
    return {"provenance": e.provenance, "contexte": decrire(e.contexte) if decrire else e.contexte,
            "attendu": sorted(att)[:12] if isinstance(att, frozenset) else att, "taille": len(options),
            "options": [_court(o) for o in options[:5]]}


def mesurer_un(nom: str, tuteur, temoins: dict, par_cote: dict[str, list[Exemple]], egal=None, principal: str = "cpft-test") -> dict:
    """La couverture du tuteur et de chaque témoin, sur chaque côté tenu à part."""
    sortie = {"tuteur": {}, "témoins": {t: {} for t in temoins}}
    for cote, exemples in par_cote.items():
        if not exemples:
            continue
        t0 = time.time()
        sortie["tuteur"][cote] = couverture(tuteur, exemples, egal=egal)
        sortie["tuteur"][cote]["ms_par_appel"] = round(1000 * (time.time() - t0) / max(1, len(exemples)), 3)
        for t, f in temoins.items():
            sortie["témoins"][t][cote] = couverture(f, exemples, egal=egal)
    m = sortie["tuteur"].get(principal) or next(iter(sortie["tuteur"].values()), {})
    journal(f"{nom} : {json.dumps({c: v['couverture'] for c, v in sortie['tuteur'].items()}, ensure_ascii=False)} ; taille "
            f"{m.get('taille_liste')} ; témoins "
            f"{json.dumps({t: {c: v['couverture'] for c, v in d.items()} for t, d in sortie['témoins'].items()}, ensure_ascii=False)}")
    return sortie


def ecrire(numero: int, nom: str, resultat: dict, details: dict, principal: str = "cpft-test") -> None:
    mesure = resultat["tuteur"].get(principal) or next(iter(resultat["tuteur"].values()))
    details = {"jeu principal": principal if principal in resultat["tuteur"] else next(iter(resultat["tuteur"])),
               "partage": "train = côté train des bases code-*.rkyv (CommitPackFT par dépôt, stdlib et tiers hors dev / test de P3) ; "
                          "tenus à part = CommitPackFT dev / test, P3 test, Cortex", "tous les côtés": resultat, **details}
    ecrire_mesure("code", numero, nom, mesure, details)


def commande_mesurer(cas_voulus: set[str] | None = None) -> None:
    C, paires = charger_comptes()
    g.utiliser(C, g.Bibliotheque(), paires)
    with open(DONNEES / "exemples-ast.pkl", "rb") as f:
        E = pickle.load(f)
    tenus = E["tenus"]
    rng = random.Random(GRAINE)
    concrets = {}
    if (DONNEES / "cas-concrets.json").exists():
        concrets = json.loads((DONNEES / "cas-concrets.json").read_text(encoding="utf-8"))

    def voulu(c: str) -> bool:
        return cas_voulus is None or c in cas_voulus

    def cotes(cas: str, filtre=None, attendu=None) -> dict[str, list[Exemple]]:
        return {c: _ex(tenus.get(c, {}).get(cas, []), filtre, attendu) for c in TENUS_A_PART if tenus.get(c, {}).get(cas)}

    imports = C.get("8a-témoin", ("tout",)) or Counter()
    g.TEMOINS["8a"] = [g.Option(x, v, "comptes") for x, v in imports.most_common(1000)]

    if voulu("8"):
        par = cotes("8a")
        r = mesurer_un("8a import", g.tuteur_import, {"imports les plus fréquents": g.temoin_import}, par)
        bib = cotes("8a", filtre=lambda c, a: not c["relatif"])
        r_bib = mesurer_un("8a import (non relatifs)", g.tuteur_import, {"imports les plus fréquents": g.temoin_import}, bib)
        concrets["8a"] = cas_concret(g.tuteur_import, par.get("cpft-test", []), rng,
                                     filtre=lambda e: e.contexte["usage"].startswith("attribut:"))
        details = {"sans les imports relatifs": r_bib, "cas concret": concrets["8a"]}
        if (DONNEES / "cas8b.json").exists():
            details["b : les appels à revisiter quand une fonction gagne un paramètre"] = json.loads(
                (DONNEES / "cas8b.json").read_text(encoding="utf-8"))
        ecrire(8, "conséquences obligatoires d'une écriture (a : l'import qu'impose un nom)", r, details)

    if voulu("9"):
        cat = paires["paires"]
        par = cotes("9")
        declencheurs = cotes("9", filtre=lambda c, a: (c["sorte"], c["élément"]) in cat)
        r = mesurer_un("9 paires (déclencheurs)", g.tuteur_paires, {"éléments les plus fréquents": g.temoin_paires}, declencheurs,
                       egal=_membre)
        r_tout = mesurer_un("9 paires (tout élément)", g.tuteur_paires, {"éléments les plus fréquents": g.temoin_paires}, par,
                            egal=_membre)
        fortes = cotes("9", filtre=lambda c, a: (c["sorte"], c["élément"]) in cat and cat[(c["sorte"], c["élément"])][0][1] >= 0.3
                       and cat[(c["sorte"], c["élément"])][0][2] >= 10)
        r_fortes = mesurer_un("9 paires (paires fortes : P ≥ 0,3 et lift ≥ 10)", g.tuteur_paires,
                              {"éléments les plus fréquents": g.temoin_paires}, fortes, egal=_membre)
        extraits = {f"{k[0]}:{k[1]}": [(b, round(p, 3), round(l, 1), n) for b, p, l, n in v[:5]] for k, v in cat.items()
                    if k[1] in ("acquire", "setUp", "open", "connect", "start", "begin", "__enter__", "mkdtemp", "Popen", "cursor",
                                "setUpClass", "urlopen", "socket", "fork", "lock")}
        concrets["9"] = cas_concret(g.tuteur_paires, declencheurs.get("cpft-test", []), rng)
        ecrire(9, "les paires qui vont ensemble", r, {"tout élément (A sans partenaire compris)": r_tout,
                                                       "paires fortes (premier partenaire P ≥ 0,3 et lift ≥ 10)": r_fortes,
                                                       "déclencheurs au catalogue": len(cat), "cas concret": concrets["9"],
                                                       "extraits du catalogue (B, P(B après A | A), lift, portées)": extraits})

    if voulu("18"):
        par = cotes("18")
        r = mesurer_un("18 ordre", g.tuteur_ordre, {"toutes les instructions restantes": g.temoin_ordre}, par)
        permis = {}
        for c, exemples in par.items():
            permis[c] = sum(e.attendu in g.permis_18(e.contexte["module"], e.contexte["écrites"]) for e in exemples) / len(exemples)

        def decrire18(c):
            instr = c["module"]["instructions"]
            return {"genres déjà écrits (4 derniers)": [instr[j]["genre"] for j in c["écrites"]][-4:],
                    "restantes (indice, genre, noms liés)": [(j, instr[j]["genre"], sorted(instr[j]["lie"])[:3])
                                                             for j in range(len(instr)) if j not in set(c["écrites"])][:12]}
        concrets["18"] = cas_concret(g.tuteur_ordre, par.get("cpft-test", []), rng, filtre=lambda e: len(e.contexte["écrites"]) >= 3,
                                     decrire=decrire18)
        ecrire(18, "l'ordre des opérations (premier niveau d'un module)", r,
               {"attendu permis par la règle": permis, "violations de la règle dans les vrais fichiers": E["violations18"],
                "violations au train": {k: v for k, v in C.divers.items() if k.startswith("18")}, "cas concret": concrets["18"]})

    if voulu("20"):
        par = cotes("20")
        r = mesurer_un("20 fin", g.tuteur_fin, {"P(fin | longueur)": g.temoin_fin}, par)
        r_fins = mesurer_un("20 fin (vraies fins)", g.tuteur_fin, {"P(fin | longueur)": g.temoin_fin},
                            cotes("20", filtre=lambda c, a: a == "finir"))
        r_suites = mesurer_un("20 fin (avant la fin)", g.tuteur_fin, {"P(fin | longueur)": g.temoin_fin},
                              cotes("20", filtre=lambda c, a: a == "continuer"))
        concrets["20"] = cas_concret(g.tuteur_fin, par.get("cpft-test", []), rng, filtre=lambda e: e.contexte["non_lus"] > 0)
        ecrire(20, "la fin du travail (corps d'une fonction)", r,
               {"aux vraies fins": r_fins, "avant la fin": r_suites,
                "comptes du train": {k: v for k, v in C.divers.items() if k.startswith("20")}, "cas concret": concrets["20"]})

    if voulu("23"):
        par = cotes("23")
        r = mesurer_un("23 garde", g.tuteur_garde, {"répartition globale": g.temoin_garde}, par)
        r_rn = mesurer_un("23 garde (producteur qui peut rendre None)", g.tuteur_garde, {"répartition globale": g.temoin_garde},
                          cotes("23", filtre=lambda c, a: c["rend_none"] is True))
        r_g = mesurer_un("23 garde (premier usage = garde ou condition)", g.tuteur_garde, {"répartition globale": g.temoin_garde},
                         cotes("23", filtre=lambda c, a: a != "usage direct"))
        repartition = {c: {str(k): v for k, v in Counter(e.contexte["rend_none"] for e in ex).items()} for c, ex in par.items()}
        concrets["23"] = cas_concret(g.tuteur_garde, par.get("cpft-test", []), rng,
                                     filtre=lambda e: e.contexte["dernier"] in ("match", "search", "get", "find", "first"))
        ecrire(23, "la garde avant usage", r, {"producteur qui peut rendre None (lu dans son corps)": r_rn,
                                                "premier usage = garde ou condition": r_g,
                                                "fait None (vrai / faux / inconnu) par côté": repartition, "cas concret": concrets["23"]})

    if voulu("25"):
        par_a = cotes("25", attendu=lambda a: a[0])
        r_a = mesurer_un("25a init", g.tuteur_accumulateur_init, {"formes les plus fréquentes": g.temoin_accumulateur_init}, par_a)
        par_b = cotes("25", attendu=lambda a: a[1])
        r_b = mesurer_un("25b usage", g.tuteur_accumulateur_usage, {"usages les plus fréquents": g.temoin_accumulateur_usage},
                         par_b)
        presents = {c: sum(1 for e in v if e.attendu != "absent") / len(v) for c, v in par_a.items() if v}
        apres = {c: sum(1 for e in v if e.attendu != "aucun") / len(v) for c, v in par_b.items() if v}
        concrets["25"] = cas_concret(g.tuteur_accumulateur_init, par_a.get("cpft-test", []), rng,
                                     filtre=lambda e: e.contexte["manière"] in ("add", "[k]=", "+=:str"))
        concrets["25b"] = cas_concret(g.tuteur_accumulateur_usage, par_b.get("cpft-test", []), rng)
        ecrire(25, "le triplet de l'accumulateur (a : l'initialisation)", r_a,
               {"b : le premier usage après la boucle": r_b, "initialisation présente dans la portée": presents,
                "usage après la boucle présent": apres, "cas concret": concrets["25"], "cas concret b": concrets["25b"]})

    if voulu("31"):
        r = mesurer_un("31 code réel (fausses alertes)", g.tuteur_muter_ou_rendre, {"tel quel d'abord": g.temoin_muter_ou_rendre},
                       cotes("31"))
        alertes = Counter(e.contexte["méthode"] + " (" + e.contexte["place"] + ")" for e in cotes("31").get("cpft-test", [])
                          if max(g.tuteur_muter_ou_rendre(e.contexte), key=lambda o: o.score).valeur != "tel quel")
        r_mut = {}
        for mut in ("sorted→sort", "x = x.m()→x.m()", "x.m()→x = x.m()"):
            r_mut[mut] = mesurer_un(f"31 mutation {mut}", g.tuteur_muter_ou_rendre, {"tel quel d'abord": g.temoin_muter_ou_rendre},
                                    cotes("31-mutations", filtre=lambda c, a, m=mut: c["mutation"] == m))
        tout_mut = cotes("31-mutations")
        r_tm = mesurer_un("31 mutations (toutes)", g.tuteur_muter_ou_rendre, {"tel quel d'abord": g.temoin_muter_ou_rendre}, tout_mut)
        concrets["31"] = cas_concret(g.tuteur_muter_ou_rendre, tout_mut.get("cpft-test", []), rng,
                                     filtre=lambda e: e.contexte["mutation"] == "x.m()→x = x.m()")
        ecrire(31, "muter ou rendre (erreurs fabriquées : réparation)", r_tm,
               {"code réel (attendu « tel quel » : 1 − fausses alertes)": r, "par mutation": r_mut, "cas concret": concrets["31"],
                "fausses alertes de cpft-test, par méthode (les 15 premières)": dict(alertes.most_common(15))})

    if voulu("33"):
        par = cotes("33", filtre=lambda c, a: bool(c["parents"]))
        r = mesurer_un("33 signature (parent connu)", g.tuteur_signature, {"comptes du nom seul": g.temoin_signature}, par)
        r_tout = mesurer_un("33 signature (toute méthode d'une classe à bases)", g.tuteur_signature,
                            {"comptes du nom seul": g.temoin_signature}, cotes("33"))
        r_si = mesurer_un("33 signature (parent connu, hors __dunder__)", g.tuteur_signature, {"comptes du nom seul": g.temoin_signature},
                          cotes("33", filtre=lambda c, a: bool(c["parents"]) and not c["méthode"].startswith("__")))
        egale = {c: sum(1 for e in v if e.attendu == e.contexte["parents"][0]) / len(v) for c, v in par.items() if v}
        concrets["33"] = cas_concret(g.tuteur_signature, par.get("cpft-test", []), rng,
                                     filtre=lambda e: not e.contexte["méthode"].startswith("__"))
        ecrire(33, "la signature héritée", r, {"toute méthode d'une classe à bases": r_tout, "hors __dunder__": r_si,
                                                "signature = celle du parent le plus proche": egale, "cas concret": concrets["33"]})

    if voulu("34"):
        par = cotes("34")
        r = mesurer_un("34 attributs de self", g.tuteur_attributs_self, {"attributs du fichier": g.temoin_attributs_self}, par)
        r_c = mesurer_un("34 (bases toutes connues)", g.tuteur_attributs_self, {"attributs du fichier": g.temoin_attributs_self},
                         cotes("34", filtre=lambda c, a: not c["classe"]["bases_inconnues"]))
        concrets["34"] = cas_concret(g.tuteur_attributs_self, par.get("cpft-test", []), rng,
                                     decrire=lambda c: {"posés dans __init__": sorted(c["classe"]["init"])[:8],
                                                        "méthodes et noms de classe": sorted(c["classe"]["méthodes"])[:8],
                                                        "hérités (nombre)": len(c["classe"]["hérités"])})
        ecrire(34, "les attributs de self", r, {"classes dont toutes les bases sont connues": r_c, "cas concret": concrets["34"]})

    if voulu("38"):
        par = cotes("38")
        r = mesurer_un("38 await", g.tuteur_await, {"part globale": g.temoin_await}, par)
        r_c = mesurer_un("38 await (coroutine connue)", g.tuteur_await, {"part globale": g.temoin_await},
                         cotes("38", filtre=lambda c, a: c["coroutine"] is True))
        r_a = mesurer_un("38 await (appels attendus)", g.tuteur_await, {"part globale": g.temoin_await},
                         cotes("38", filtre=lambda c, a: a == "await"))
        sources = {c: dict(Counter(e.contexte["source"] for e in v)) for c, v in par.items()}
        concrets["38"] = cas_concret(g.tuteur_await, par.get("cpft-test", []) or par.get("p3-test", []), rng,
                                     filtre=lambda e: e.attendu == "await")
        ecrire(38, "await et les coroutines", r, {"coroutine connue (fichier ou bibliothèque)": r_c, "appels attendus": r_a,
                                                   "d'où vient le fait coroutine": sources, "cas concret": concrets["38"]})

    if voulu("1") or voulu("27"):
        from tuteurs import g1_code_regles_takalaya as gt
        import takalaya as tk
        with open(DONNEES / "takalaya.pkl", "rb") as f:
            T = pickle.load(f)
        G = gt.Grammaire(tk.Archive.open(str(BASES / "code-stdlib.rkyv")))
        gt.utiliser_1(T["comptes1"], G)
        if voulu("1"):
            par = {c: _ex(v) for c, v in T["tenus1"].items()}
            temoins = {"grammaire seule": gt.temoin_grammaire_seule, "tout le vocabulaire": gt.temoin_vocabulaire}
            r = mesurer_un("1 grammaire", gt.tuteur_grammaire, temoins, par)
            r_n = mesurer_un("1 grammaire (un nœud, pas ⟨fin⟩)", gt.tuteur_grammaire, temoins,
                             {c: [e for e in v if e.attendu != gt.FIN] for c, v in par.items()})
            concrets["1"] = cas_concret(gt.tuteur_grammaire, par.get("cpft-test", []), rng,
                                        filtre=lambda e: e.contexte["type"] == "appel" and e.contexte["rôle"] == "argument")
            ecrire(1, "le nœud suivant permis par la grammaire", r, {"attendu = un nœud (pas ⟨fin⟩)": r_n,
                                                                       "cas concret": concrets["1"]})
        if voulu("27"):
            par = {c: _ex(v) for c, v in T["tenus27"].items()}
            r = mesurer_un("27 portée", gt.tuteur_portee, {"identifiants du fichier et natifs": gt.temoin_portee}, par)
            concrets["27"] = cas_concret(gt.tuteur_portee, par.get("cpft-test", []), rng,
                                         decrire=lambda c: {"visibles (nom: étage)": dict(list(c["visibles"].items())[:12]),
                                                            "nombre de visibles": len(c["visibles"])})
            ecrire(27, "la portée", r, {"cas concret": concrets["27"]})

    (DONNEES / "cas-concrets.json").write_text(json.dumps(concrets, ensure_ascii=False, indent=1, default=str), encoding="utf-8")



# ═══════════════════════════════ cas 8 (b) : les appels à revisiter (sans comptes : tout commit peut le mesurer) ═══════════════════════════════

def _git(*args: str) -> str:
    import subprocess
    return subprocess.run(["git", *args], cwd=RACINE_POC.parent, capture_output=True, text=True, check=False).stdout


def _qualifies(arbre) -> dict[str, object]:
    """Chaque `def` d'un arbre par son nom qualifié (`Classe.methode`, `f.g` pour une fonction imbriquée)."""
    import ast
    sortie = {}

    def visiter(n, chemin):
        for c in ast.iter_child_nodes(n):
            if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = ".".join(chemin + [c.name])
                if not isinstance(c, ast.ClassDef):
                    sortie.setdefault(q, c)
                visiter(c, chemin + [c.name])
            else:
                visiter(c, chemin)
    visiter(arbre, [])
    return sortie


def _appels_par_portee(arbre, nom: str) -> dict[str, list]:
    """Les appels de `nom` rangés par la fonction qui les contient (nom qualifié ; « <module> » au premier niveau)."""
    import ast
    from tuteurs.g1_code_regles_takalaya import appels_par_nom
    sortie: dict[str, list] = defaultdict(list)
    for q, f in _qualifies(arbre).items():
        for n in appels_par_nom(f, nom):
            sortie[q].append(ast.dump(n))
    # un appel d'une fonction imbriquée est aussi compté dans la fonction qui la contient : on ne garde que la plus profonde
    for q in sorted(sortie, key=len, reverse=True):
        for q2 in list(sortie):
            if q2 != q and q.startswith(q2 + ".") and sortie[q2][:len(sortie[q])] == sortie[q]:
                sortie[q2] = sortie[q2][len(sortie[q]):]
    hors = [ast.dump(n) for n in appels_par_nom(arbre, nom)]
    dans = sum(len(v) for v in sortie.values())
    if len(hors) > dans:
        sortie["<module>"] = hors[:len(hors) - dans]
    return {q: v for q, v in sortie.items() if v}


def commande_cas8b() -> None:
    """Cas 8 (b), deux jeux. CommitPackFT (tous les côtés : ce tuteur n'a aucun compte, rien ne peut fuir) : une fonction du fichier gagne
    un paramètre et des appels du fichier changent ; le tuteur lit les appels dans takalaya. Cortex (les 100 commits du partage du
    témoin, plusieurs fichiers par commit) : les appels sont cherchés par `ast` dans tout `poc/` au commit parent."""
    import ast
    from connaissance.recherche import Corpus
    from connaissance.sources import lignes_commitpackft, partage_commitpackft
    from tuteurs import g1_code_regles_takalaya as gt
    corpus = Corpus(["commitpackft"])
    base = corpus.bases[0]
    appels = gt.Appels(base)
    calque_de = {f["numero"]: f["calque"] for f in base.fichiers if "numero" in f}
    cotes = partage_commitpackft()
    lignes = lignes_commitpackft(set(cotes))
    exemples_cpft = []
    for k in sorted(lignes):
        l = lignes[k]
        if k not in calque_de:
            continue
        for s in gt.sites_changes(l["old_contents"], l["new_contents"]):
            arbre = ast.parse(l["old_contents"])
            ctx = {"lignes takalaya": appels.lignes(calque_de[k], s["fonction"]),
                   "lignes du même nom": sorted({n.lineno for n in gt.appels_par_nom(arbre, s["fonction"])}),
                   "lignes avec un appel": sorted({n.lineno for n in ast.walk(arbre) if isinstance(n, ast.Call)}),
                   "fonction": s["fonction"], "avec défaut": s["avec défaut"]}
            for ligne in s["lignes changées"]:
                exemples_cpft.append(Exemple(ctx, ligne, f"CommitPackFT ligne {k} ({cotes[k]}) {l['new_file']} : {s['fonction']} "
                                                          f"gagne {s['ajoutés']}"))
    journal(f"8b CommitPackFT : {len(exemples_cpft)} appels changés")
    r = {"CommitPackFT (tous côtés)": couverture(gt.tuteur_appels_a_revisiter, exemples_cpft),
         "témoin CommitPackFT (chaque ligne avec un appel)": couverture(gt.temoin_appels_a_revisiter, exemples_cpft)}
    sans_defaut = [e for e in exemples_cpft if not e.contexte["avec défaut"]]
    r["CommitPackFT, paramètre sans défaut"] = couverture(gt.tuteur_appels_a_revisiter, sans_defaut)
    r["CommitPackFT : part des appels changés trouvés par takalaya seul"] = (
        sum(e.attendu in e.contexte["lignes takalaya"] for e in exemples_cpft) / max(1, len(exemples_cpft)))
    r["CommitPackFT : précision de la liste (appels changés / taille)"] = (
        len(exemples_cpft) / max(1, sum(len(set(e.contexte["lignes takalaya"]) | set(e.contexte["lignes du même nom"]))
                                       for e in {id(e.contexte): e for e in exemples_cpft}.values())))
    exemple = next((e for e in exemples_cpft if len(e.contexte["lignes du même nom"]) >= 2), exemples_cpft[0] if exemples_cpft else None)
    if exemple is not None:
        r["cas concret CommitPackFT"] = {"provenance": exemple.provenance, "attendu": exemple.attendu,
                                         "options": [(o.valeur, round(o.score, 4), o.source) for o in
                                                     sorted(gt.tuteur_appels_a_revisiter(exemple.contexte), key=lambda o: -o.score)[:5]],
                                         "taille": len(gt.tuteur_appels_a_revisiter(exemple.contexte))}

    # Cortex : 100 commits, plusieurs fichiers
    partage = json.loads((RACINE_POC / "data" / "jeux" / "code" / "partage-commits-20261101.json").read_text(encoding="utf-8"))
    commits = {c["sha"]: c for c in [json.loads(x) for x in (RACINE_POC / "data" / "jeux" / "code" / "modifications_git.jsonl")
                                     .open(encoding="utf-8")]}
    cache: dict = {}

    def arbre_de(sha: str, chemin: str):
        if (sha, chemin) not in cache:
            texte = _git("show", f"{sha}:{chemin}")
            try:
                cache[(sha, chemin)] = ast.parse(texte) if texte else None
            except (SyntaxError, ValueError):
                cache[(sha, chemin)] = None
        return cache[(sha, chemin)]

    exemples_cortex = []
    for cote in ("dev", "test"):
        for fiche in partage[cote]:
            c = commits.get(fiche["sha"])
            if c is None:
                continue
            p, s = c["parent"], c["sha"]
            modifies = [f["chemin"] for f in c["fichiers_py"] if f["statut"] == "M"]
            tous = [x for x in _git("ls-tree", "-r", "--name-only", p, "poc/").split() if x.endswith(".py")]
            for fn in c["fonctions"]:
                if fn["sorte"] != "modifiée":
                    continue
                aa, ab = arbre_de(p, fn["fichier"]), arbre_de(s, fn["fichier"])
                if aa is None or ab is None:
                    continue
                fa, fb = _qualifies(aa).get(fn["nom_qualifie"]), _qualifies(ab).get(fn["nom_qualifie"])
                if fa is None or fb is None:
                    continue
                ajoutes = [x for x in gt.parametres(fb) if x not in gt.parametres(fa)]
                if not ajoutes:
                    continue
                nom = fn["nom_qualifie"].split(".")[-1]
                changes = set()
                for y in modifies:
                    ya, yb = arbre_de(p, y), arbre_de(s, y)
                    if ya is None or yb is None:
                        continue
                    pa, pb = _appels_par_portee(ya, nom), _appels_par_portee(yb, nom)
                    for q, v in pa.items():
                        if q in pb and len(pb[q]) == len(v) and pb[q] != v:
                            changes.add((y, q))
                if not changes:
                    continue
                options = []
                for y in [fn["fichier"]] + [x for x in tous if x != fn["fichier"]]:
                    ya = arbre_de(p, y)
                    if ya is None:
                        continue
                    options += [(y, q) for q in _appels_par_portee(ya, nom)]
                ctx = {"lignes takalaya": [], "lignes du même nom": options, "lignes avec un appel": options}
                for ch in sorted(changes):
                    exemples_cortex.append(Exemple(ctx, ch, f"Cortex {s[:7]} ({cote}) : {fn['nom_qualifie']} gagne {ajoutes}"))
    journal(f"8b Cortex : {len(exemples_cortex)} fonctions appelantes changées")
    r["Cortex (100 commits du partage, fonctions appelantes)"] = couverture(gt.tuteur_appels_a_revisiter, exemples_cortex)
    if exemples_cortex:
        e = exemples_cortex[0]
        r["cas concret Cortex"] = {"provenance": e.provenance, "attendu": e.attendu, "taille": len(e.contexte["lignes du même nom"]),
                                   "options": [o.valeur for o in sorted(gt.tuteur_appels_a_revisiter(e.contexte),
                                                                         key=lambda o: -o.score)[:5]]}
    r["exemples"] = {"CommitPackFT": len(exemples_cpft), "Cortex": len(exemples_cortex)}
    (DONNEES / "cas8b.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    journal(json.dumps({k: (v["couverture"] if isinstance(v, dict) and "couverture" in v else v) for k, v in r.items()
                        if not k.startswith("cas concret")}, ensure_ascii=False, default=str))


def main() -> None:
    p = argparse.ArgumentParser(description="le banc des tuteurs G1")
    p.add_argument("commande", choices=["comptes", "takalaya", "exemples", "cas8b", "mesurer"])
    p.add_argument("--ouvriers", type=int, default=2)
    p.add_argument("--limite", type=int, default=None, help="comptes : seulement N fichiers de train (essai)")
    p.add_argument("--cas", nargs="*", default=None)
    a = p.parse_args()
    if a.commande == "comptes":
        commande_comptes(a.ouvriers, a.limite)
    elif a.commande == "takalaya":
        commande_takalaya()
    elif a.commande == "exemples":
        commande_exemples()
    elif a.commande == "cas8b":
        commande_cas8b()
    else:
        commande_mesurer(set(a.cas) if a.cas else None)


if __name__ == "__main__":
    main()
