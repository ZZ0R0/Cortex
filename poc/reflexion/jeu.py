"""Le jeu de trajectoires de la réflexion récursive et ses mesures (PLAN-REFLEXION §6.5, §10.7–10.8, §11).

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m reflexion.jeu --sha ae2d2a5 --processus 8` (processeur seul). Le jeu v3
(`data/jeux/reflexion-v3/`, le défaut depuis le 1ᵉʳ novembre 2026, P4) a les familles du v2 rejouées par des solveurs qui écrivent leur
plan en notes (`noter`), les traces des tests rouges en faits, et la famille `réparation` (mutation puis réparation, `taches.py`) ; le jeu
v2 (`data/jeux/reflexion-v2/`, les familles du §10 et les trois familles de recherche du §11) et le v1 (`data/jeux/reflexion/`) ne sont
jamais réécrits. `--sans-notes --sortie …` rejoue le v2 tel quel (la preuve de non-régression).

Ce qu'il fait :
1. l'instantané de `poc/` au commit demandé (HEAD par défaut) et sa base V3, construite une fois et héritée par les ouvriers (fork) ;
   chaque tâche ouvre ses versions à ids propres (takalaya D112) : la même tâche rend les mêmes ids quel que soit ce qui a tourné avant
   dans le processus, sans recharger la base ;
2. les tâches : famille paramètre (toutes celles de N ≥ 4, au plus 60 par N de 1 à 3), renommage (150 variables locales, 150 de module),
   remplacement (150), avec leurs variantes à erreur injectée ; commit (chaque fichier modifié de ≤ 150 opérations des commits qui ont
   des tests) ;
3. chaque tâche jouée par son solveur dans un processus ouvrier ; chaque trajectoire écrite, dans l'ordre des tâches, dans
   `data/jeux/reflexion/<train|dev|test>.jsonl.gz` (le partage par fichier : `taches.partage`) ;
4. les mesures : réussite par famille et par N (1 → 30), erreurs injectées corrigées (et si pytest les aurait vues), pas, profondeur,
   taille de fenêtre (caractères, jetons), coût d'un pas par morceau, coût de `lancer_tests`, couverture du masque ; écrites dans
   `data/jeux/reflexion/resume.json`, avec la grammaire (`grammaire.json`) que le pilote lit.

**Le format d'une ligne** (une trajectoire) : `id`, `famille`, `split`, `N`, `erreur`, `fichier`, `fonction`, `verdict` (« fait » /
« échec »), `pas` : la liste des pas, chacun avec `fenêtre` (le texte), `éléments` (les repères pointables : repère, type, nom, rôle,
chemin, neuf, calque), `permis` (le masque, indices dans `éléments`), `action` (le texte), `pointée` (`gabarit` où chaque repère est ⟨k⟩,
`pointeurs`, `absents`), `dans_le_masque`, `retour`, `profondeur`, `cadre`, `caractères`, `jetons`, `coût_µs`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing
import resource
import statistics
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from code_python.analyseur import RACINE_POC
from reflexion.monde import DOSSIER, instantane

SORTIE = RACINE_POC / "data" / "jeux" / "reflexion-v3"
PAR_N_PETIT = 60
LOCALES, MODULE, REMPLACEMENTS = 150, 150, 150

_ETAT: dict = {}


def memoire_mo() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


# ═══════════════════════════════ la sélection des tâches ═══════════════════════════════

def selection(index) -> list[dict]:
    """Les tâches fabriquées gardées (voir l'en-tête), chacune avec ses variantes à erreur ; dans l'ordre famille, id."""
    from reflexion.taches import taches_parametre, taches_remplacement, taches_renommage, tirage
    sortie = []

    def avec_variantes(toutes: list[dict], gardees: set[str]) -> list[dict]:
        return [t for t in toutes if t["id"].split(":faute")[0].split(":oubli")[0] in gardees]

    parametres = taches_parametre(index)
    bases = [t for t in parametres if t["erreur"] is None]
    gardees = {t["id"] for t in bases if t["N"] >= 4}
    for n in (1, 2, 3):
        de_n = sorted((t for t in bases if t["N"] == n), key=lambda t: tirage(t["id"], 10 ** 9))[:PAR_N_PETIT]
        gardees |= {t["id"] for t in de_n}
    sortie += avec_variantes(parametres, gardees)
    renommages = taches_renommage(index, locales_max=LOCALES)
    bases = [t for t in renommages if t["erreur"] is None]
    gardees = {t["id"] for t in bases if t["portée"] == "locale"}
    gardees |= {t["id"] for t in sorted((t for t in bases if t["portée"] == "module"), key=lambda t: tirage(t["id"], 10 ** 9))[:MODULE]}
    sortie += avec_variantes(renommages, gardees)
    remplacements = taches_remplacement(index)
    bases = sorted((t for t in remplacements if t["erreur"] is None), key=lambda t: tirage(t["id"], 10 ** 9))[:REMPLACEMENTS]
    sortie += avec_variantes(remplacements, {t["id"] for t in bases})
    return sortie


# ═══════════════════════════════ l'ouvrier ═══════════════════════════════

def jouer(tache: dict) -> bytes:
    """Une tâche jouée par son solveur ; rend la trajectoire en JSON compressé (zlib). Une exception hors du solveur (la préparation : le
    rejeu d'un commit, la base modifiée) écarte la tâche, avec sa raison (une exception de takalaya ne passe pas d'un processus à
    l'autre)."""
    try:
        return jouer_sans_garde(tache)
    except Exception as erreur:  # noqa: BLE001 — compté dans le résumé (« exclues »)
        return zlib.compress(json.dumps({"id": tache["id"], "famille": tache["famille"],
                                         "exclue": f"{type(erreur).__name__}: {str(erreur)[:300]}"}, ensure_ascii=False).encode())


def jouer_sans_garde(tache: dict) -> bytes:
    from reflexion.controles import lanceur
    from reflexion.environnement import Environnement
    from reflexion.solveurs import resoudre
    tk = _ETAT["tk"]
    debut = time.perf_counter()
    if tache["famille"] in ("faute", "ordre", "réparation"):   # une base où le texte a la faute (les arguments échangés, la mutation)
        from reflexion import recherche as R
        from reflexion.monde import monde_modifie
        from reflexion.taches import preparer_reparation
        index = _ETAT["index"]
        monde = monde_modifie(tk, _ETAT["dossier"], _ETAT["sha"], tache["textes_modifiés"])
        tache = {"faute": R.preparer_faute, "ordre": R.preparer_ordre, "réparation": preparer_reparation}[tache["famille"]](monde, tache)
        from reflexion.controles import DELAI_DE_RECHERCHE
        tests = lanceur(_ETAT["dossier"], tache["cibles_pytest"], {**{c: index.textes[c] for c in tache["touchés"]}, **tache["textes_modifiés"]},
                        {c: index.textes[c] for c in tache["touchés"]}, delai=DELAI_DE_RECHERCHE)
    elif tache["famille"] == "commit":
        from reflexion.taches import tache_de_commit
        r = tache_de_commit(tk, tache["paquet"])
        if r is None:
            return zlib.compress(json.dumps({"id": tache["id"], "famille": "commit", "exclue": "rejeu sans texte d'après"}).encode())
        monde, tache = r
        copie = DOSSIER / "commits" / tache["sha"][:12]
        tests = lanceur(copie, tache["cibles_pytest"], {})
    else:
        monde, index = _ETAT["monde"], _ETAT["index"]
        tests = lanceur(_ETAT["dossier"], tache["cibles_pytest"], {c: index.textes[c] for c in tache["touchés"]})
    preparation = time.perf_counter() - debut
    env = Environnement(monde, {**tache, "avec_traces": _ETAT.get("notes", True)}, lanceur_de_tests=tests)
    try:
        r = resoudre(env, tache, avec_notes=_ETAT.get("notes", True))
        issue = issue_de(env, tache)
    finally:
        env.fermer()
    ligne = {k: v for k, v in tache.items() if k not in ("contrôle", "morceaux", "paquet", "but", "textes_modifiés", "atteignants", "avec_traces")}
    ligne["issue"] = issue
    ligne.update({"but": {k: v for k, v in tache["but"].items()}, "verdict": r["verdict"], "fini": r["fini"], "exception": r["exception"],
                  "secondes": r["secondes"], "préparation (s)": round(preparation, 2), "mémoire max (Mo)": round(memoire_mo()),
                  "pas": r["pas"]})
    return zlib.compress(json.dumps(ligne, ensure_ascii=False).encode("utf-8"))


def issue_de(env, tache: dict) -> dict:
    """Ce que la trajectoire a fait du code, lu dans le texte rendu avant de jeter la version (une mesure, jamais montrée au solveur) :
    pour une faute, la fonction corrigée (celle dont l'examen est rendu « fait ») est-elle la fautive, et le texte redevient-il l'original ;
    pour l'ordre, le texte redevient-il l'original ; pour un nom mort, est-il retiré, et la décision suit-elle la vérité."""
    import ast
    from reflexion.controles import definit, rendu
    famille = tache["famille"]
    if famille == "faute":
        examens = [f for f in env.journal.membres(env.journal.racine, "résultat") if env.journal.valeur(f, "verdict") == "fait"
                   and env.journal.partie(f, "site") != tache["but"]["cible"]]
        corrigee = env.journal.partie(examens[0], "site") if examens else None
        return {"fonction corrigée = fautive": corrigee == tache["vérité"]["fonction"],
                "texte d'origine": rendu(env, tache["fichier"]) == _ETAT["index"].textes[tache["fichier"]]}
    if famille == "ordre":
        return {"texte d'origine": all(rendu(env, c) == _ETAT["index"].textes[c] for c in tache["textes_modifiés"])}
    if famille == "réparation":
        return {"texte d'origine": all(rendu(env, c) == _ETAT["index"].textes[c] for c in tache["textes_modifiés"])}
    if famille == "nom_mort":
        retire = not definit(ast.parse(rendu(env, tache["fichier"])), tache["fonction"])
        return {"retiré": retire, "décision juste": retire == (tache["vérité"] == "mort")}
    return {}


# ═══════════════════════════════ les mesures ═══════════════════════════════

def quantiles(valeurs: list[float]) -> dict:
    if not valeurs:
        return {}
    v = sorted(valeurs)
    return {"médiane": v[len(v) // 2], "p95": v[min(len(v) - 1, int(len(v) * 0.95))], "max": v[-1], "moyenne": round(sum(v) / len(v), 1),
            "n": len(v)}


class Mesures:
    """Les compteurs tenus pendant l'écriture du jeu (une trajectoire à la fois, sans tout garder en mémoire)."""

    def __init__(self):
        self.par_famille = defaultdict(Counter)
        self.par_n = defaultdict(Counter)
        self.erreurs = defaultdict(Counter)
        self.pas = defaultdict(list)
        self.profondeur = defaultdict(Counter)
        self.caracteres, self.jetons = [], []
        self.couts = defaultdict(list)
        self.couts_tests = defaultdict(list)
        self.masque = Counter()
        self.raisons = Counter()
        self.sortes = Counter()
        self.split = Counter()
        self.exceptions = []
        self.exclues = []
        self.echecs = []
        self.memoire = 0
        self.recherche = defaultdict(lambda: defaultdict(list))   # famille → mesure → valeurs (une par tâche)
        self.issues = defaultdict(Counter)
        self.par_verite = defaultdict(Counter)
        self.fichiers_par_split = defaultdict(set)
        self.fonctions_par_split = defaultdict(set)
        self.notes = defaultdict(list)                # famille → notes par tâche (P4)
        self.sortes_de_notes = Counter()
        self.reparation = defaultdict(Counter)        # sorte de mutation → tâches, réussies, texte d'origine
        self.secondes = defaultdict(list)             # famille → secondes par tâche (préparation + solveur)
        self.erreurs_ecrites = Counter()              # les faits d'erreur écrits par lancer_tests (P4)

    def ajouter(self, t: dict) -> None:
        if t.get("exclue"):
            self.par_famille[t["famille"]]["exclues"] += 1
            self.exclues.append((t["id"], t["exclue"]))
            return
        f = t["famille"]
        reussi = t["verdict"] == "fait"
        self.par_famille[f]["tâches"] += 1
        self.par_famille[f]["réussies"] += reussi
        self.split[(t["split"], f)] += 1
        if t["exception"]:
            self.exceptions.append((t["id"], t["exception"]))
        elif not reussi and len(self.echecs) < 40:
            dernier = next((p["retour"] for p in reversed(t["pas"]) if p["sorte"] == "lancer_tests"), "")
            self.echecs.append((t["id"], dernier[:300]))
        if f in ("paramètre", "remplacement", "renommage") and t["erreur"] is None:
            self.par_n[(f, t["N"])]["tâches"] += 1
            self.par_n[(f, t["N"])]["réussies"] += reussi
        if t["erreur"]:
            e = self.erreurs[(f, t["erreur"])]
            e["tâches"] += 1
            e["corrigées"] += reussi
            tests = [p for p in t["pas"] if p["sorte"] == "lancer_tests"]
            premier_echec = next((p for p in tests if not p["retour"].startswith("ok")), None)
            e["échec lu"] += premier_echec is not None
            e["rembobiner"] += any(p["sorte"] == "rembobiner" for p in t["pas"])
            temoin = next((p["pytest_témoin"] for p in tests if "pytest_témoin" in p), None)
            if temoin is not None:
                e["pytest lancé sur l'erreur"] += 1
                e["pytest l'a vue"] += not temoin["ok"]
            elif premier_echec is not None and "pytest : " in premier_echec["retour"]:
                e["pytest lancé sur l'erreur"] += 1
                e["pytest l'a vue"] += "pytest : échec" in premier_echec["retour"]
        self.fichiers_par_split[t["split"]].add(t.get("fichier"))
        self.fonctions_par_split[t["split"]].add((t.get("fichier"), t.get("fonction")))
        if f in ("faute", "nom_mort", "ordre"):
            pas = t["pas"]
            ouvertures = [p["action"].split()[1] for p in pas if p["sorte"] == "ouvrir_sous_tâche"]
            rendus = [p for p in pas if p["sorte"] == "rendre" and p["profondeur"] > 0]
            mesure = self.recherche[f]
            mesure["pas"].append(len(pas))
            mesure["impasses (sous-tâches rendues échec + rembobinages)"].append(
                sum(1 for p in rendus if p["action"] == "rendre échec") + sum(1 for p in pas if p["sorte"] == "rembobiner"))
            mesure["rembobinages"].append(sum(1 for p in pas if p["sorte"] == "rembobiner"))
            mesure["profondeur"].append(max((p["profondeur"] for p in pas), default=0))
            mesure["fenêtre jetons (max)"].append(max((p["jetons"] for p in pas), default=0))
            mesure["lancer_tests"].append(sum(1 for p in pas if p["sorte"] == "lancer_tests"))
            if f == "faute":
                mesure["fonctions examinées"].append(ouvertures.count("examiner_fonction"))
                mesure["inversions essayées"].append(ouvertures.count("essayer_correction"))
                mesure["cran de la faute"].append(t.get("N", 0))
            if f == "nom_mort":
                mesure["lecteurs vérifiés"].append(ouvertures.count("vérifier_lecteur"))
                self.par_verite[t.get("vérité")]["tâches"] += 1
                self.par_verite[t.get("vérité")]["décision juste"] += bool(t.get("issue", {}).get("décision juste"))
                self.par_verite[t.get("vérité")]["retiré"] += bool(t.get("issue", {}).get("retiré"))
            if f == "ordre":
                mesure["appels vérifiés"].append(ouvertures.count("vérifier_appel"))
            for k, v in (t.get("issue") or {}).items():
                self.issues[f][k] += bool(v)
            self.issues[f]["tâches"] += 1
        notes = [p for p in t["pas"] if p["sorte"] == "noter"]
        self.notes[f].append(len(notes))
        for p in notes:
            self.sortes_de_notes[p["action"].split()[1]] += 1
        self.secondes[f].append(t.get("secondes", 0) + t.get("préparation (s)", 0))
        for p in t["pas"]:
            if p["sorte"] == "lancer_tests" and "coût_tests_µs" in p:
                c = p["coût_tests_µs"]
                self.erreurs_ecrites["lancer_tests"] += 1
                self.erreurs_ecrites["lancer_tests rouges"] += not p["retour"].startswith("ok")
                self.erreurs_ecrites["lancer_tests tracés (greffon lancé ou gardé)"] += "traces (pytest)" in c and c["traces (pytest)"] > 0
                self.couts_tests["traces (pytest)"].append(c.get("traces (pytest)", 0)) if c.get("traces (pytest)") else None
                self.couts_tests["traces (faits)"].append(c.get("traces (faits)", 0)) if c.get("traces (faits)") else None
        if f == "réparation":
            r = self.reparation[t.get("mutation", {}).get("sorte", "?")]
            r["tâches"] += 1
            r["réussies"] += reussi
            r["texte d'origine"] += bool((t.get("issue") or {}).get("texte d'origine"))
            r["ligne fautive dans la trace"] += bool(t.get("ligne fautive dans la trace"))
        self.pas[f].append(len(t["pas"]))
        self.profondeur[f][max((p["profondeur"] for p in t["pas"]), default=0)] += 1
        self.memoire = max(self.memoire, t.get("mémoire max (Mo)", 0))
        for p in t["pas"]:
            self.caracteres.append(p["caractères"])
            self.jetons.append(p["jetons"])
            self.masque["pas"] += 1
            self.masque["dans le masque"] += p["dans_le_masque"]
            self.masque[f"{f} : pas"] += 1
            self.masque[f"{f} : dans le masque"] += p["dans_le_masque"]
            self.masque["pointeurs absents"] += len(p["pointée"]["absents"])
            if not p["dans_le_masque"]:
                self.raisons[p["raison"].split(" : #")[0].split(" : $")[0]] += 1
            self.sortes[p["sorte"]] += 1
            c = p["coût_µs"]
            if p["sorte"] == "lancer_tests":
                for k, v in p.get("coût_tests_µs", {}).items():
                    if not k.startswith("traces"):
                        self.couts_tests[k].append(v)
                self.couts["pas lancer_tests, hors tests"].append(c["fenêtre"] + c["masque"] + c["lecture"] + c["faits"])
                continue
            total = c["fenêtre"] + c["masque"] + c["total action"]
            self.couts["pas (fenêtre + masque + action + faits)"].append(total)
            for k in ("fenêtre", "masque", "lecture", "takalaya", "faits"):
                self.couts[k].append(c[k])
            self.couts[f"pas {p['sorte']}"].append(total)

    def resume(self) -> dict:
        couts = {k: quantiles(v) for k, v in self.couts.items()}
        total = sum(self.couts["pas (fenêtre + masque + action + faits)"]) or 1
        parts = {k: round(100 * sum(self.couts[k]) / total, 1) for k in ("fenêtre", "masque", "lecture", "takalaya", "faits")}
        sous_5ms = sum(1 for v in self.couts["pas (fenêtre + masque + action + faits)"] if v < 5000)
        return {
            "familles": {f: {**c, "réussite %": round(100 * c["réussies"] / max(1, c["tâches"]), 1)} for f, c in sorted(self.par_famille.items())},
            "réussite par N": {f"{f} N={n}": f"{c['réussies']}/{c['tâches']}" for (f, n), c in sorted(self.par_n.items())},
            "erreurs injectées": {f"{f} : {e}": dict(c) for (f, e), c in sorted(self.erreurs.items())},
            "pas par tâche": {f: quantiles(v) for f, v in self.pas.items()},
            "profondeur max par tâche": {f: dict(sorted(c.items())) for f, c in self.profondeur.items()},
            "fenêtre caractères": quantiles(self.caracteres), "fenêtre jetons": quantiles(self.jetons),
            "coût d'un pas (µs)": couts, "part du coût d'un pas (%)": parts,
            "pas sous 5 ms": f"{sous_5ms}/{len(self.couts['pas (fenêtre + masque + action + faits)'])}",
            "coût de lancer_tests (µs)": {k: quantiles(v) for k, v in self.couts_tests.items()},
            "masque": dict(self.masque), "hors du masque, raisons": dict(self.raisons.most_common(20)),
            "actions": dict(self.sortes.most_common()), "partage": {f"{s} {f}": n for (s, f), n in sorted(self.split.items())},
            "exceptions": self.exceptions[:20], "exclues": self.exclues[:40], "échecs (dernier lancer_tests)": self.echecs, "mémoire max d'un ouvrier (Mo)": self.memoire,
            "recherche": {f: {k: quantiles(v) for k, v in m.items()} for f, m in sorted(self.recherche.items())},
            "recherche, issues": {f: dict(c) for f, c in sorted(self.issues.items())},
            "nom mort, par vérité": {v: dict(c) for v, c in sorted(self.par_verite.items())},
            "notes par tâche (P4)": {f: {"moyenne": round(sum(v) / max(1, len(v)), 2), "max": max(v, default=0), "tâches": len(v)}
                                    for f, v in sorted(self.notes.items())},
            "sortes de notes": dict(self.sortes_de_notes),
            "réparation, par sorte de mutation": {k: dict(c) for k, c in sorted(self.reparation.items())},
            "traces des tests rouges (P4)": dict(self.erreurs_ecrites),
            "secondes par tâche": {f: quantiles(v) for f, v in sorted(self.secondes.items())},
            "partage, recouvrements": {f"{a} ∩ {b}": {"fichiers": len((self.fichiers_par_split[a] & self.fichiers_par_split[b]) - {None}),
                                                      "fonctions": len(self.fonctions_par_split[a] & self.fonctions_par_split[b])}
                                       for a, b in (("train", "dev"), ("train", "test"), ("dev", "test"))},
        }


def tuer_dans_l_ouvrier(candidat: dict) -> dict:
    from reflexion.recherche import tuer
    return tuer(candidat, _ETAT["dossier"], _ETAT["index"].textes)


def tuer_et_tracer_dans_l_ouvrier(candidat: dict) -> dict:
    """Une mutation candidate (famille réparation) soumise aux tests (`recherche.tuer`) ; si elle casse un test, sa trace (`controles.tracer`
    sur les 3 premiers tests cassés) et deux mesures : la ligne mutée est-elle un cadre de la trace ? la fonction mutée en est-elle un ?"""
    from reflexion.controles import DELAI_DE_RECHERCHE, TESTS_TRACES, identifiant_pytest, tracer
    from reflexion.recherche import tuer
    debut = time.perf_counter()
    tuee = tuer(candidat, _ETAT["dossier"], _ETAT["index"].textes)
    tuee["secondes (tuer)"] = round(time.perf_counter() - debut, 2)
    if tuee["cassés"]:
        fichiers = _ETAT["index"].monde.fichiers
        trace = tracer(_ETAT["dossier"], candidat["textes_modifiés"], [identifiant_pytest(n, fichiers) for n in tuee["cassés"][:TESTS_TRACES]],
                       delai=DELAI_DE_RECHERCHE)
        cadres = [c for e in trace["erreurs"] for c in e.get("cadres", [])]
        tuee["trace"] = trace["erreurs"]
        tuee["ligne fautive dans la trace"] = any(c["fichier"] == candidat["fichier"] and c["ligne"] == candidat["mutation"]["ligne"]
                                                  for c in cadres)
        tuee["fonction fautive dans la trace"] = any(c["fichier"] == candidat["fichier"] and c["fonction"] == candidat["fonction"]
                                                     for c in cadres)
        tuee["secondes (trace)"] = round(trace["µs"] / 1e6, 2)
    return tuee


def taches_de_reparation(index, processus: int, nombre: int | None = None) -> tuple[list[dict], dict]:
    """La famille réparation (P4, `taches.py`) : les mutations candidates soumises aux tests dans des ouvriers ; gardées celles qui cassent
    au moins un test, avec leur trace. Rend (tâches, bilan : candidates et tuées par sorte, ligne et fonction fautives dans la trace,
    secondes)."""
    from reflexion import recherche as R
    from reflexion.taches import candidats_reparation, tache_de_reparation
    debut = time.perf_counter()
    graphe = R.Graphe(index)
    candidats = candidats_reparation(index, graphe)
    compte, par_sorte, secondes = Counter(), defaultdict(Counter), defaultdict(list)
    sortie = []
    with multiprocessing.get_context("fork").Pool(processus) as pool:
        for candidat, tuee in zip(candidats, pool.imap(tuer_et_tracer_dans_l_ouvrier, candidats, chunksize=1)):
            sorte = candidat["mutation"]["sorte"]
            compte["candidates"] += 1
            par_sorte[sorte]["candidates"] += 1
            secondes["tuer"].append(tuee.get("secondes (tuer)", 0))
            if not tuee["cassés"]:
                continue
            compte["tuées (un test rouge au moins)"] += 1
            par_sorte[sorte]["tuées"] += 1
            par_sorte[sorte]["ligne fautive dans la trace"] += bool(tuee.get("ligne fautive dans la trace"))
            par_sorte[sorte]["fonction fautive dans la trace"] += bool(tuee.get("fonction fautive dans la trace"))
            secondes["trace"].append(tuee.get("secondes (trace)", 0))
            if nombre is None or len(sortie) < nombre:
                sortie.append(tache_de_reparation(candidat, tuee, index.monde.fichiers))
            if compte["candidates"] % 200 == 0:
                print(f"  réparation : {dict(compte)} · {time.perf_counter() - debut:.0f} s", flush=True)
            if nombre is not None and len(sortie) >= nombre:
                break
    bilan = {**compte, "fonctions atteintes par un test rapide": len(graphe.par_fonction), "par sorte": {k: dict(v) for k, v in par_sorte.items()},
             "secondes par candidate (tuer)": quantiles(secondes["tuer"]), "secondes par trace": quantiles(secondes["trace"]),
             "secondes": round(time.perf_counter() - debut)}
    print(f"réparation : {json.dumps(bilan, ensure_ascii=False)[:600]}", flush=True)
    return sortie, bilan


def taches_de_recherche(index, processus: int, familles: list[str] | None, fautes: int | None = None) -> list[dict]:
    """Les tâches de recherche (PLAN-REFLEXION §11, `recherche.py`) : les fautes candidates soumises aux tests dans des ouvriers (celles
    qu'un test rapide voit, et dont le test nommé atteint la fonction par le graphe d'appels, jusqu'à `FAUTES`) ; les noms morts ; l'ordre
    des arguments. Rend aussi, dans `_ETAT["bilan de la fabrique"]`, ce que la fabrique a vu et écarté."""
    from reflexion import recherche as R
    sortie, bilan = [], {}
    if familles is None or "faute" in familles:
        debut = time.perf_counter()
        graphe = R.Graphe(index)
        candidats = R.candidats_faute(index, graphe)
        garde = fautes or _ETAT.get("fautes") or R.FAUTES
        compte = Counter()
        with multiprocessing.get_context("fork").Pool(processus) as pool:
            for candidat, tuee in zip(candidats, pool.imap(tuer_dans_l_ouvrier, candidats, chunksize=1)):
                compte["candidates"] += 1
                if not tuee["cassés"]:
                    compte["aucun test cassé"] += 1
                    continue
                tache = R.tache_de_faute(candidat, tuee, index.monde.fichiers)
                if tache is None:
                    compte["test cassé hors du graphe d'appels"] += 1
                    continue
                compte["gardées"] += 1
                sortie.append(tache)
                if compte["gardées"] >= garde:
                    break
        bilan["faute"] = {**compte, "fonctions atteintes par un test rapide": len(graphe.par_fonction),
                          "candidates fabriquées": len(candidats), "secondes": round(time.perf_counter() - debut)}
        print(f"fautes : {dict(compte)} ({bilan['faute']['secondes']} s)", flush=True)
    if familles is None or "nom_mort" in familles:
        noms = R.candidats_nom_mort(index)
        bilan["nom_mort"] = dict(Counter(t["vérité"] for t in noms))
        sortie += noms
    if familles is None or "ordre" in familles:
        ordres = R.candidats_ordre(index)
        bilan["ordre"] = {"tâches": len(ordres)}
        sortie += ordres
    if (familles is None and _ETAT.get("notes", True)) or (familles and "réparation" in familles):
        reparations, bilan["réparation"] = taches_de_reparation(index, processus, _ETAT.get("reparations"))
        sortie += reparations
    _ETAT["bilan de la fabrique"] = bilan
    return sortie


# ═══════════════════════════════ le tout ═══════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(description="le jeu de trajectoires de la réflexion récursive (PLAN-REFLEXION §10)")
    parser.add_argument("--sha", default=None, help="le commit de l'instantané de poc/ (HEAD par défaut)")
    parser.add_argument("--processus", type=int, default=8)
    parser.add_argument("--limite", type=int, default=None, help="au plus ce nombre de tâches (essai)")
    parser.add_argument("--sans-commits", action="store_true")
    parser.add_argument("--familles", default=None, help="seulement ces familles, séparées par des virgules (essai)")
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument("--fautes", type=int, default=None, help="au plus ce nombre de fautes gardées (essai ; défaut recherche.FAUTES)")
    parser.add_argument("--sans-notes", action="store_true", help="les solveurs sans notes ni traces en faits : le jeu v2 tel quel")
    parser.add_argument("--reparations", type=int, default=None, help="au plus ce nombre de tâches réparation gardées")
    parser.add_argument("--ids", type=Path, default=None, help="seulement les tâches dont l'id est dans ce fichier (une par ligne)")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    from code_python.jeu_operations import JEUX
    from reflexion.module import charger
    from reflexion.environnement import grammaire_de, schema_de, BUTS, SOUS_BUTS, SORTES, VERBES, PROFONDEUR_MAX, PAS_MAX, PAS_MAX_PAR_TACHE
    from reflexion.monde import monde_du_poc
    from reflexion.taches import Index, paquets_de_commits, partage
    from reflexion import fenetre as F
    tk = charger()
    sha, dossier = instantane(arguments.sha)
    monde = monde_du_poc(tk, dossier, sha)
    index = Index(monde)
    from reflexion.controles import durees_des_tests
    from reflexion.taches import DUREE_MAX_D_UN_TEST, FICHIERS_LENTS
    index.durees = durees_des_tests(dossier, [c.removeprefix("poc/") for c in index.tests], processus=4)
    index.durees.update({c: max(index.durees.get(c, 0), 10 * DUREE_MAX_D_UN_TEST) for c in FICHIERS_LENTS})
    lents = sorted(c for c, d in index.durees.items() if d > DUREE_MAX_D_UN_TEST)
    print(f"durées des {len(index.durees)} fichiers de test mesurées ; lents (> 15 s, jamais lancés) : {lents}", flush=True)
    taches = selection(index)
    print(f"instantané {sha[:12]} : {monde.mesure['ids_alloues']} ids, {len(taches)} tâches fabriquées ({time.perf_counter() - debut:.0f} s)",
          flush=True)
    if not arguments.sans_commits:
        for p in paquets_de_commits(JEUX / "modifications_git.jsonl"):
            instantane(p["sha"], DOSSIER / "commits")
            p["cibles_pytest"] = [c for c in p["cibles_pytest"] if c.split("::")[0] not in lents]     # les fichiers lents : jamais
            taches.append({"id": f"commit:{p['sha'][:7]}:{p['chemin']}", "famille": "commit", "split": partage(p["chemin"]), "paquet": p,
                           "erreur": None, "N": 0, "fichier": p["chemin"]})
    familles = arguments.familles.split(",") if arguments.familles else None
    _ETAT.update(tk=tk, monde=monde, index=index, dossier=dossier, sha=sha, fautes=arguments.fautes, notes=not arguments.sans_notes,
                 reparations=arguments.reparations)
    taches += taches_de_recherche(index, arguments.processus, familles)
    if familles:
        taches = [t for t in taches if t["famille"] in familles]
    if arguments.ids:
        voulus = set(arguments.ids.read_text(encoding="utf-8").split("\n"))
        taches = [t for t in taches if t["id"] in voulus]
    if arguments.limite:
        taches = taches[:: max(1, len(taches) // arguments.limite)][:arguments.limite]
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    g = grammaire_de(monde.t)
    s = schema_de(monde.t)
    (arguments.sortie / "grammaire.json").write_text(json.dumps({
        "sortes d'action": list(SORTES), "verbes d'opération": list(VERBES), "buts": BUTS,
        "sous-buts (règles contient de schéma:réflexion)": {k: s.sous_buts(monde.m, k) for k in SOUS_BUTS},
        "bornes": {"profondeur": PROFONDEUR_MAX, "pas": PAS_MAX, "pas par tâche": PAS_MAX_PAR_TACHE, "lignes de vue": F.LIGNES_DE_VUE,
                   "retours montrés": F.RETOURS_MONTRES, "résumés montrés": F.RESUMES_MONTRES, "à faire montrés": F.A_FAIRE_MONTRES,
                   "vus montrés": F.VUS_MONTRES, "largeur": F.LARGEUR},
        "schéma:python": g.en_json()}, ensure_ascii=False, indent=1), encoding="utf-8")
    mesures = Mesures()
    fichiers = {s: gzip.open(arguments.sortie / f"{s}.jsonl.gz", "wt", encoding="utf-8") for s in ("train", "dev", "test")}
    comptes = Counter()
    # les ouvriers héritent du monde du principal (fork) : même analyse, mêmes ids que `base.rkyv` — l'analyseur est importé vivant
    # depuis `poc/code_python/`, qu'un autre chantier modifie : une analyse refaite dans un ouvrier pourrait ne plus donner les mêmes ids
    with multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
        for k, brut in enumerate(pool.imap(jouer, taches, chunksize=1)):
            t = json.loads(zlib.decompress(brut))
            mesures.ajouter(t)
            if not t.get("exclue"):
                fichiers[t["split"]].write(json.dumps(t, ensure_ascii=False) + "\n")
                comptes[t["split"]] += 1
            if (k + 1) % 50 == 0:
                print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s", flush=True)
    for f in fichiers.values():
        f.close()
    from reflexion.monde import git
    resume = {"instantané": sha, "ids de la base": monde.mesure["ids_alloues"],
              "code de l'analyseur": {"HEAD": git("rev-parse", "HEAD").strip(),
                                      "modifié dans l'arbre de travail": git("status", "--short", "poc/code_python").split()}, "tâches": len(taches), "trajectoires": dict(comptes),
              "fichiers de test trop lents (jamais lancés)": lents, "fabrique de la recherche": _ETAT.get("bilan de la fabrique"),
              "secondes": round(time.perf_counter() - debut), **mesures.resume()}
    (arguments.sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in resume.items() if k not in ("coût d'un pas (µs)",)}, ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
