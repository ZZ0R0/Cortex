"""Le banc du groupe G2 (PLAN-TUTEUR §7 : code, remplir les feuilles) : compter côté train, mesurer côté dev / test, sans réseau.

À quoi ça sert : chaque tuteur de `tuteurs/g2_code_feuilles.py` est jugé par sa couverture à 1 / 5 / 20 et la taille de sa liste, sur
des exemples que ses comptes n'ont jamais vus, et comparé à un témoin (la liste sans le tuteur).

Le partage : celui de P3 (`data/jeux/trous/preparation.npz`) — chaque fichier source des bases `code-*.rkyv` (stdlib, tiers-1 à 4,
CommitPackFT train) reçoit un côté par le hachage de son texte : 98 % train, 1 % dev, 1 % test ; les fichiers de dev / test de
CommitPackFT (le partage du témoin) et les talons sont exclus partout. Les comptes ne lisent QUE les fichiers de train ; les exemples
viennent des fichiers de dev et de test. Le cas 6 se mesure sur les trous de dev / test de P3 (mêmes fichiers).

Commandes (depuis `poc/`) :
    ../.venv/bin/python -m tuteurs.g2_code_feuilles_banc compter --ouvriers 2    # ≈ 10 min ; comptes.pkl, exemples-{dev,test}.pkl
    ../.venv/bin/python -m tuteurs.g2_code_feuilles_banc mesurer                 # les cas 7 à 37 → data/mesures/tuteurs/code-*.json
    ../.venv/bin/python -m tuteurs.g2_code_feuilles_banc variable                # le cas 6 sur les trous de P3
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import pickle
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from tuteurs import Exemple, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g2_code_feuilles as g2  # noqa: E402

DONNEES = RACINE_POC / "data" / "tuteurs" / "g2_code_feuilles"
BASES_DE_CODE = RACINE_POC / "data" / "takalaya"
PREPARATION = RACINE_POC / "data" / "jeux" / "trous" / "preparation.npz"
BASES_SOURCES = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")
COTES = ("train", "dev", "test")
PLAFOND_PAR_TUTEUR = 6000      # exemples gardés par tuteur et par côté (les plus petits hachages : tirage stable)


# ═══════════════════════════════ la passe sur le corpus ═══════════════════════════════

def taches(ouvriers: int) -> list[list[tuple[str, int, int]]]:
    """Les fichiers à lire, (base, numéro dans fichiers.json, côté), répartis entre les ouvriers par tranches alternées."""
    prep = np.load(PREPARATION)
    tout = []
    for b in BASES_SOURCES:
        autorise, cote = prep[f"{b}|autorise"], prep[f"{b}|cote"]
        for i in range(len(autorise)):
            if autorise[i]:
                tout.append((b, i, int(cote[i])))
    return [tout[k::ouvriers] for k in range(ouvriers)]


def ouvrier(liste: list[tuple[str, int, int]]) -> tuple[dict, dict, dict]:
    """Lit ses fichiers dans les bases takalaya (mmap, `Archive.source`), compte le train, garde les exemples de dev / test."""
    import warnings
    import takalaya as tk
    warnings.simplefilter("ignore")
    archives, fichiers = {}, {}
    comptes = g2.Comptes()
    exemples = {1: defaultdict(list), 2: defaultdict(list)}
    stats = Counter()
    for k, (b, i, cote) in enumerate(liste):
        if b not in archives:
            archives[b] = tk.Archive.open(str(BASES_DE_CODE / f"code-{b}.rkyv"))
            fichiers[b] = json.loads((BASES_DE_CODE / f"code-{b}.index" / "fichiers.json").read_text(encoding="utf-8"))
        f = fichiers[b][i]
        texte = archives[b].source(f["calque"]) or ""
        ev = g2.evenements_du_fichier(texte, f["chemin"], pour_compter=(cote == 0))
        stats[("fichiers", COTES[cote])] += 1
        if not ev:
            stats[("illisibles", COTES[cote])] += 1
            continue
        if cote == 0:
            comptes.ajouter(ev)
        else:
            for tuteur, liste_ev in ev.items():
                for j, (contexte, attendu) in enumerate(liste_ev):
                    h = g2.h64(f"{b}:{f['chemin']}:{tuteur}:{j}")
                    exemples[cote][tuteur].append((h, contexte, attendu, f"{b}:{f['chemin']}:{contexte.get('ligne', 0)}"))
        for tuteur, liste_ev in ev.items():
            stats[(tuteur, COTES[cote])] += len(liste_ev)
        if k % 2000 == 0:
            comptes.elaguer(256)
    comptes.elaguer(256)
    for cote in exemples:
        for tuteur in exemples[cote]:
            exemples[cote][tuteur] = sorted(exemples[cote][tuteur], key=lambda x: x[0])[:PLAFOND_PAR_TUTEUR]
    return comptes.en_dict(), {c: dict(d) for c, d in exemples.items()}, dict(stats)


def compter(ouvriers: int) -> None:
    debut = time.perf_counter()
    DONNEES.mkdir(parents=True, exist_ok=True)
    listes = taches(ouvriers)
    print(f"{sum(len(x) for x in listes)} fichiers, {ouvriers} ouvriers", flush=True)
    with mp.get_context("fork").Pool(ouvriers) as pool:
        resultats = pool.map(ouvrier, listes)
    comptes = g2.Comptes()
    exemples = {1: defaultdict(list), 2: defaultdict(list)}
    stats = Counter()
    for c, e, s in resultats:
        comptes.fusionner(g2.Comptes.depuis_dict(c))
        for cote, d in e.items():
            for t, l in d.items():
                exemples[cote][t] += l
        stats.update(s)
    comptes.elaguer(256)
    with (DONNEES / "comptes.pkl").open("wb") as f:
        pickle.dump(comptes.en_dict(), f, protocol=5)
    for cote, nom in ((1, "dev"), (2, "test")):
        d = {t: [Exemple(c, a, p) for (_, c, a, p) in sorted(l, key=lambda x: x[0])[:PLAFOND_PAR_TUTEUR]]
             for t, l in exemples[cote].items()}
        with (DONNEES / f"exemples-{nom}.pkl").open("wb") as f:
            pickle.dump(d, f, protocol=5)
    stats_json = {f"{k[0]}|{k[1]}": v for k, v in sorted(stats.items())}
    stats_json["durée (s)"] = round(time.perf_counter() - debut, 1)
    (DONNEES / "passe.json").write_text(json.dumps(stats_json, ensure_ascii=False, indent=1))
    print(json.dumps(stats_json, ensure_ascii=False), flush=True)


def exemples_cortex() -> None:
    """Un troisième jeu tenu à part : la base Cortex (`code-cortex.rkyv`, le code de `poc/`), jamais comptée (elle n'est pas une source
    du partage de P3). Utile aux cas rares dans les fichiers de dev / test : `Path` (cas 37), unités (28), constantes (32)."""
    import warnings
    import takalaya as tk
    warnings.simplefilter("ignore")
    a = tk.Archive.open(str(BASES_DE_CODE / "code-cortex.rkyv"))
    fichiers = json.loads((BASES_DE_CODE / "code-cortex.index" / "fichiers.json").read_text(encoding="utf-8"))
    tous: dict[str, list] = defaultdict(list)
    n = 0
    for f in fichiers:
        texte = a.source(f["calque"]) or ""
        ev = g2.evenements_du_fichier(texte, f["chemin"])
        n += 1
        for tuteur, liste_ev in ev.items():
            for j, (contexte, attendu) in enumerate(liste_ev):
                tous[tuteur].append((g2.h64(f"cortex:{f['chemin']}:{tuteur}:{j}"), contexte, attendu,
                                     f"cortex:{f['chemin']}:{contexte.get('ligne', 0)}"))
    d = {t: [Exemple(c, x, p) for (_, c, x, p) in sorted(l, key=lambda y: y[0])[:PLAFOND_PAR_TUTEUR]] for t, l in tous.items()}
    with (DONNEES / "exemples-cortex.pkl").open("wb") as f:
        pickle.dump(d, f, protocol=5)
    print(n, "fichiers de Cortex", {t: len(l) for t, l in tous.items()}, flush=True)


def unites_sur_le_train() -> dict:
    """Le cas 28 mesuré aussi sur les fichiers de TRAIN : son tuteur n'a aucun compte (règle des suffixes d'unité + proximité), rien ne
    fuit. Un fichier n'est analysé que si son texte contient un nom à suffixe d'unité (expression régulière), pour aller vite.
    Écrit aussi les cas où deux unités de même dimension se mélangent sans conversion (`delai_ms + attente_s`)."""
    import re
    import warnings
    import takalaya as tk
    warnings.simplefilter("ignore")
    motif = re.compile(r"[a-z0-9]_(" + "|".join(sorted(g2.UNITES, key=len, reverse=True)) + r")\b", re.I)
    exemples, melanges = [], []
    archives, fichiers = {}, {}
    for liste in taches(1):
        for b, i, cote in liste:
            if cote != 0:
                continue
            if b not in archives:
                archives[b] = tk.Archive.open(str(BASES_DE_CODE / f"code-{b}.rkyv"))
                fichiers[b] = json.loads((BASES_DE_CODE / f"code-{b}.index" / "fichiers.json").read_text(encoding="utf-8"))
            f = fichiers[b][i]
            texte = archives[b].source(f["calque"]) or ""
            if not motif.search(texte):
                continue
            for contexte, attendu in g2.evenements_du_fichier(texte, f["chemin"]).get("28", []):
                e = Exemple(contexte, attendu, f"{b}:{f['chemin']}:{contexte.get('ligne', 0)}")
                exemples.append(e)
                u = g2.unite_du_nom(attendu.split()[0])
                if u and u != contexte["unité"] and g2.UNITES[u][0] == g2.UNITES[contexte["unité"]][0] and " " not in attendu:
                    melanges.append({"provenance": e.provenance, "porteur": contexte["nom porteur"], "sorte": contexte["sorte"],
                                     "autre": attendu})
    exemples = plafonner_par_fichier(exemples)
    sortie = {"exemples": len(exemples),
              "tuteur": couverture(g2.tuteur_unites, exemples), "témoin": couverture(g2.temoin_unites, exemples),
              "mélanges sans conversion": {"nombre": len(melanges), "cas": melanges[:20]}}
    (DONNEES / "unites-train.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1))
    print(json.dumps({k: (v["couverture"] if isinstance(v, dict) and "couverture" in v else v) for k, v in sortie.items()
                      if k != "mélanges sans conversion"}, ensure_ascii=False), len(melanges), flush=True)
    return sortie


def charger_comptes() -> g2.Comptes:
    with (DONNEES / "comptes.pkl").open("rb") as f:
        return g2.Comptes.depuis_dict(pickle.load(f))


def charger_exemples(cote: str) -> dict[str, list[Exemple]]:
    with (DONNEES / f"exemples-{cote}.pkl").open("rb") as f:
        return pickle.load(f)


# ═══════════════════════════════ les mesures des cas 7 à 37 ═══════════════════════════════

NUMEROS = {"7": 7, "10b": 10, "10a": 10, "21": 21, "24a": 24, "24b": 24, "26": 26, "28": 28, "29": 29, "30": 30, "32": 32, "36": 36,
           "36b": 36, "37": 37}
PRINCIPAL = {7: "7", 10: "10b", 21: "21", 24: "24a", 26: "26", 28: "28", 29: "29", 30: "30", 32: "32", 36: "36", 37: "37"}


def egal_pour(tuteur: str):
    """L'égalité option / attendu : pour le cas 26 l'attendu est la liste des exceptions attrapées, une option juste en est une."""
    if tuteur == "26":
        return lambda o, a: o in a
    return None


PLAFOND_PAR_FICHIER = 30


def plafonner_par_fichier(exemples: list[Exemple], plafond: int = PLAFOND_PAR_FICHIER) -> list[Exemple]:
    """Au plus `plafond` exemples par fichier (dans l'ordre du hachage) : un fichier généré (elasticsearch `dsl/types.py` : 467 fois
    `if x is not DEFAULT`) ne doit pas peser comme 467 fichiers."""
    vus: Counter = Counter()
    sortie = []
    for e in exemples:
        f = e.provenance.rsplit(":", 1)[0]
        if vus[f] < plafond:
            vus[f] += 1
            sortie.append(e)
    return sortie


def mesurer_un(tuteur: str, comptes: g2.Comptes, exemples: list[Exemple]) -> dict:
    fonction, temoin, nom = g2.TUTEURS[tuteur]
    exemples = plafonner_par_fichier(list(exemples))
    m = couverture(lambda c: fonction(c, comptes), exemples, egal=egal_pour(tuteur))
    sortie = {"tuteur": m}
    if temoin is not None:
        sortie["témoin"] = couverture(lambda c: temoin(c, comptes), exemples, egal=egal_pour(tuteur))
    if tuteur == "7":
        for sorte, garde in (("nombres, None, booléens", lambda a: not a.startswith(("'", '"', "b'", 'b"'))),
                             ("chaînes", lambda a: a.startswith(("'", '"'))),
                             ("chaînes courtes (≤ 12 caractères, sans espace)", lambda a: a.startswith(("'", '"')) and len(a) <= 14
                              and " " not in a)):
            sous = [e for e in exemples if garde(e.attendu)]
            sortie["tuteur, " + sorte] = couverture(lambda c: fonction(c, comptes), sous)
            sortie["témoin, " + sorte] = couverture(lambda c: temoin(c, comptes), sous)
    if tuteur == "26":
        sortie["tuteur, première exception attrapée"] = couverture(lambda c: fonction(c, comptes), exemples,
                                                                   egal=lambda o, a: o == a[0])
    return sortie


def cas_concret(tuteur: str, comptes: g2.Comptes, exemples: list[Exemple], rang: int = 0) -> dict:
    """Un exemple réel (le `rang`-ième par hachage, après ceux dont la liste est vide) : contexte court, 5 premières options, attendu."""
    fonction = g2.TUTEURS[tuteur][0]
    ex = [e for e in exemples if fonction(e.contexte, comptes)][rang]
    opts = sorted(fonction(ex.contexte, comptes), key=lambda o: -o.score)[:5]
    court = {k: (v if len(str(v)) < 160 else str(v)[:160] + "…") for k, v in ex.contexte.items()}
    return {"provenance": ex.provenance, "contexte": court, "options": [(str(o.valeur), round(o.score, 4), o.source) for o in opts],
            "attendu": ex.attendu}


def mesurer(cotes=("dev", "test", "cortex")) -> dict:
    comptes = charger_comptes()
    passe = json.loads((DONNEES / "passe.json").read_text(encoding="utf-8"))
    tout: dict[str, dict] = {}
    for cote in cotes:
        exemples = charger_exemples(cote)
        for tuteur in g2.TUTEURS:
            if tuteur not in exemples:
                continue
            debut = time.perf_counter()
            r = mesurer_un(tuteur, comptes, exemples[tuteur])
            r["secondes"] = round(time.perf_counter() - debut, 2)
            tout.setdefault(tuteur, {})[cote] = r
            print(cote, tuteur, json.dumps({k: (v["couverture"] if isinstance(v, dict) and "couverture" in v else v)
                                            for k, v in r.items()}, ensure_ascii=False), flush=True)
    dev = charger_exemples("dev")
    concrets = {t: cas_concret(t, comptes, dev[t]) for t in g2.TUTEURS if t in dev and dev[t]}
    (DONNEES / "cas-concrets.json").write_text(json.dumps(concrets, ensure_ascii=False, indent=1, default=str))
    for numero, principal in PRINCIPAL.items():
        sous = [t for t, n in NUMEROS.items() if n == numero]
        if principal not in tout:
            continue
        details = {"jeu": "fichiers de dev des bases code-*.rkyv (partage de P3 par le hachage du texte) ; test à part",
                   "comptes": "fichiers de train seulement (stdlib, tiers-1 à 4, CommitPackFT train ; talons et dev / test du témoin exclus)",
                   "exemples gardés": "les 6 000 plus petits hachages par tuteur et par côté, puis au plus 30 par fichier",
                   "événements écrits (passe)": {t: {c: passe.get(f"{t}|{c}", 0) for c in COTES} for t in sous},
                   "nom": {t: g2.TUTEURS[t][2] for t in sous},
                   "mesures": {t: tout[t] for t in sous if t in tout},
                   "cas concret": {t: concrets.get(t) for t in sous}}
        ecrire_mesure("code", numero, g2.TUTEURS[principal][2], tout[principal]["dev"]["tuteur"], details)
    (DONNEES / "mesures.json").write_text(json.dumps(tout, ensure_ascii=False, indent=1))
    return tout


# ═══════════════════════════════ le cas 6 sur les trous de P3 ═══════════════════════════════

def feuilles_de_portee(cote: str, limite: int | None = None, graine: str = "cas6", sans_contexte: bool = False):
    """Les feuilles d'origine « portée » des trous d'un côté, avec leur contexte (au squelette du corrigé), comme `Exemple`."""
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote, rang_max=3)
    if limite is not None and len(numeros) > limite:
        numeros = numeros[np.argsort([g2.h64(f"{graine}:{int(n)}") for n in numeros])[:limite]]
    import takalaya as tk
    archives = {}
    avec, sans = [], []
    for k in range(0, len(numeros), 512):
        for trou in jeu.lire(numeros[k:k + 512]):
            table = jeu.table(trou["base"], trou["fichier"]) or {}
            trou["_noms du fichier"] = table.get("noms", [])
            if trou["base"] not in archives:
                archives[trou["base"]] = tk.Archive.open(str(BASES_DE_CODE / f"code-{trou['base']}.rkyv"))
            octets = (archives[trou["base"]].source(trou["fonction"]["fichier_calque"]) or "").encode("utf-8")
            hors_du_trou = (octets[:trou["trou"]["début"]] + octets[trou["trou"]["fin"]:]).decode("utf-8", "replace")
            analyse = g2.AnalyseDuTrou(trou, hors_du_trou)
            for i, noeud in enumerate(trou["cible"]):
                for j, f in enumerate(noeud["feuilles"]):
                    if f["origine"] != "portée":
                        continue
                    prov = f"{trou['id']} feuille {i}.{j}"
                    avec.append(Exemple(g2.contexte_de_feuille(trou, i, j, True, analyse), f["valeur"], prov))
                    if not sans_contexte:
                        sans.append(Exemple(g2.contexte_de_feuille(trou, i, j, False, analyse), f["valeur"], prov))
    return avec, sans


def comptes_de_feuilles(exemples: list[Exemple]) -> g2.Comptes:
    """Les comptes du cas 6 sur des feuilles de TRAIN : valeur par (rôle, type du parent), puis par rôle (l'a priori du tuteur)."""
    c = g2.Comptes()
    for e in exemples:
        for cle in g2.cle_de_feuille(e.contexte):
            c.compter("6", cle, e.attendu)
    return c


def regler_poids(exemples: list[Exemple], tours: int = 3, comptes: g2.Comptes | None = None) -> dict:
    """Règle les poids de `tuteur_variable` sur des feuilles de TRAIN (descente coordonnée sur la couverture à 1 ; aucun réseau :
    une vingtaine de nombres). Les signes de chaque feuille sont calculés une fois (`signes_des_candidats`) ; un essai de poids est un
    produit matrice · vecteur. Les mesures de dev et de test se font ensuite avec ces poids figés."""
    cas = []
    for e in exemples:
        noms, lignes, _ = g2.signes_des_candidats(e.contexte, comptes)
        if e.attendu in noms and len(noms) > 1:
            cas.append((np.asarray(lignes, np.float64), noms.index(e.attendu)))
    n_total = len(exemples)

    def c1(w):
        v = np.asarray(w)
        juste = 0
        for m, k in cas:
            sc = m @ v
            juste += sc[k] > np.max(np.delete(sc, k))
        return juste / max(n_total, 1)
    poids = dict(g2.POIDS_VARIABLE)
    meilleur = c1(g2.vecteur_de_poids(poids))
    for _ in range(tours):
        for cle in g2.SIGNES_VARIABLE:
            for essai_valeur in sorted({0.0, poids.get(cle, 0.0) * 0.5, poids.get(cle, 0.0) * 2, poids.get(cle, 0.0) + 1,
                                        poids.get(cle, 0.0) - 1, poids.get(cle, 0.0) + 3, poids.get(cle, 0.0) - 3}):
                essai = dict(poids)
                essai[cle] = essai_valeur
                v = c1(g2.vecteur_de_poids(essai))
                if v > meilleur + 1e-4:
                    meilleur, poids = v, essai
        print("réglage", round(meilleur, 4), {k: round(x, 2) for k, x in poids.items()}, flush=True)
    return poids


def mesurer_variable() -> dict:
    debut = time.perf_counter()
    pour_compter, _ = feuilles_de_portee("train", limite=40_000, graine="cas6-comptes", sans_contexte=True)
    comptes = comptes_de_feuilles(pour_compter)
    train_avec, _ = feuilles_de_portee("train", limite=3000, graine="cas6-réglage", sans_contexte=True)
    poids = regler_poids(train_avec, comptes=comptes)
    sortie = {"poids réglés sur le train": poids, "feuilles de train pour le réglage": len(train_avec),
              "feuilles de train pour les comptes (a priori par rôle)": len(pour_compter)}
    for cote in ("dev", "test"):
        avec, sans = feuilles_de_portee(cote)
        r = {"feuilles": len(avec),
             "tuteur (feuilles d'avant connues)": couverture(lambda c: g2.tuteur_variable(c, comptes, poids), avec),
             "tuteur (squelette seul)": couverture(lambda c: g2.tuteur_variable(c, comptes, poids), sans),
             "témoin : règle exacte, ordre alphabétique": couverture(g2.temoin_variable, avec),
             "témoin : proximité seule": couverture(g2.temoin_variable_proximite, avec)}
        par_sorte = defaultdict(list)
        for e in avec:
            par_sorte[e.contexte["sorte"]].append(e)
        r["par sorte de feuille (tuteur, feuilles d'avant connues)"] = {
            s: {"feuilles": len(l), "couverture": couverture(lambda c: g2.tuteur_variable(c, comptes, poids), l)["couverture"]}
            for s, l in sorted(par_sorte.items(), key=lambda kv: -len(kv[1]))}
        args = [e for e in avec if e.contexte["rôle"].startswith("argument") or e.contexte["type du parent"] == "argument_nommé"]
        r["places d'argument seules"] = {"feuilles": len(args),
                                         "tuteur": couverture(lambda c: g2.tuteur_variable(c, comptes, poids), args),
                                         "témoin proximité": couverture(g2.temoin_variable_proximite, args)}
        sortie[cote] = r
        print(cote, json.dumps({k: (v["couverture"] if isinstance(v, dict) and "couverture" in v else v) for k, v in r.items()
                                if not k.startswith("par sorte")}, ensure_ascii=False), flush=True)
    dev_avec, _ = feuilles_de_portee("dev", limite=400)
    concrets = []
    for e in dev_avec:
        if e.contexte["rôle"].startswith("argument") and e.contexte["sorte"] == "référence":
            opts = sorted(g2.tuteur_variable(e.contexte, comptes, poids), key=lambda o: -o.score)[:5]
            concrets.append({"provenance": e.provenance, "appel": e.contexte["appel"], "rôle": e.contexte["rôle"],
                             "texte autour": e.contexte["texte"][max(0, e.contexte["position"] - 160):e.contexte["position"] + 40],
                             "options": [(o.valeur, round(o.score, 3)) for o in opts], "attendu": e.attendu})
            if len(concrets) >= 5:
                break
    sortie["cas concrets"] = concrets
    sortie["secondes"] = round(time.perf_counter() - debut, 1)
    details = {k: v for k, v in sortie.items() if k != "dev"}
    details["dev"] = {k: v for k, v in sortie["dev"].items() if k != "tuteur (feuilles d'avant connues)"}
    details["jeu"] = ("feuilles d'origine « portée » des trous de dev de P3 (rang ≤ 3), au squelette du corrigé, comme la mesure de F4 "
                      "(réseau g2m 62,6 %, plafond des candidats 97,2 %)")
    ecrire_mesure("code", 6, "quelle variable dans quel argument", sortie["dev"]["tuteur (feuilles d'avant connues)"], details)
    (DONNEES / "mesures-cas6.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("commande", choices=("compter", "cortex", "mesurer", "variable", "unites"))
    p.add_argument("--ouvriers", type=int, default=2)
    a = p.parse_args()
    if a.commande == "compter":
        compter(a.ouvriers)
    elif a.commande == "cortex":
        exemples_cortex()
    elif a.commande == "unites":
        unites_sur_le_train()
    elif a.commande == "mesurer":
        mesurer()
    else:
        mesurer_variable()


if __name__ == "__main__":
    main()
