#!/usr/bin/env python3
"""Le jeu des questions qui croisent deux calques (plan 2 de `docs/PLAN-REFLEXION.md`, §5, test de fin (a)) : le calque du code de
`poc/` et le calque des résultats de ses tests, rangés dans une même base takalaya.

    cd poc && ../.venv/bin/python intellect/deux_calques.py construire     # la base (≈ 25 s)
    cd poc && ../.venv/bin/python intellect/deux_calques.py questions      # les questions et leurs trajectoires (≈ 1 min)

À quoi ça sert : « Which test covers the function that reads `FORME_DATE` (defined in `poc/ingestion/dates.py`), and did it pass? » ne se
répond ni par le code seul (il ne dit pas si le test est passé), ni par les résultats seuls (ils ne disent pas quelle fonction lit
`FORME_DATE`). La trajectoire passe d'un calque à l'autre, par les requêtes génériques de `requetes.Lecteur` :

    <q> resolve poc/ingestion/dates.py </q> <r> #98871 [poc › ingestion › dates.py] fichier </r>
    <q> resolve FORME_DATE in #98871 </q> <r> #98901 [poc › ingestion › dates.py] variable FORME_DATE </r>
    <q> readers #98901 </q> <r> #99932 [poc › ingestion › dates.py › est_date] fonction </r>
    <q> callers #99932 in poc/tests </q> <r> #441685 [poc › tests › test_dates.py › test_est_date_…] fonction </r>
    <q> facts #441685 in résultats pytest </q> <r> #490302 [résultats pytest] tests/test_dates.py::test_est_date_… : réussi (pytest, version 0) </r>
    <say> est_date reads FORME_DATE. It is covered by test_est_date_… (passed). </say>

**La base** (`data/calques/code-et-tests.rkyv`) : `poc/` à l'instantané `ae2d2a5` (celui de la réflexion, `reflexion.monde.instantane`),
analysé par `code_python` et écrit par le module du `.venv` (`reflexion.monde.monde_du_poc`), plus un calque racine `résultats pytest`
(type `tâche` de `schéma:exécution`, `code_python.executeurs.Faits`) qui contient un fait `résultat_de_test{test: <la fonction de test>,
nom_du_test, verdict, exécuteur: pytest, version: 0, empreinte}` par test de `pytest tests` lancé sur une copie de l'instantané
(`data/calques/pytest/junit.xml` : 449 réussis, 10 échoués, 25 sautés, 74 s). Les faits sont versés dans la base (`fold_into`) : ils y
restent.

**Les deux familles** (la réponse de chacune lit les deux calques) :
- `couvre` : « Which test covers the function that reads `X` (defined in `F`), and did it pass? » — X une variable du niveau d'un module
  hors de `tests/`, lue par une seule fonction ; cette fonction appelée par au moins un test qui a un résultat ;
- `verdicts` : « Did the tests that call `f` (defined in `F`) pass? » — f une fonction hors de `tests/` appelée par au moins un test qui a
  un résultat.
Les tests montrés sont les 2 premiers (par id) ; la phrase les nomme avec leur verdict (passed, failed, skipped).

**Le partage** : par le fichier de la variable ou de la fonction visée (sha256 du chemin : 0 → test, 1 → dev, le reste → train), comme les
jeux de la réflexion (un fichier et ses fonctions d'un seul côté).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER = RACINE_POC / "data" / "calques"
BASE = DOSSIER / "code-et-tests.rkyv"
JUNIT = DOSSIER / "pytest" / "junit.xml"
SORTIE = RACINE_POC / "data" / "jeux" / "calques"
SHA = "ae2d2a56aee0"
NOM_DES_RESULTATS = "résultats pytest"
RACINES_MUETTES = {"cortex-poc"}
TESTS_MONTRES = 2
VERDICTS_ANGLAIS = {"réussi": "passed", "échoué": "failed", "sauté": "skipped", "erreur": "error"}
GABARITS = {
    "couvre": "Which test covers the function that reads `{nom}` (defined in `{chemin}`), and did it pass?",
    "verdicts": "Did the tests that call `{nom}` (defined in `{chemin}`) pass?",
    # les familles à un calque (le code seul) : elles n'entrent pas dans le test (a) ; elles apprennent au modèle à recopier des noms de
    # code jamais vus (544 questions à deux calques sur ~150 fichiers ne suffisaient pas : « resolve poc/ingestion/tableau.py » pour
    # `entites.py`, un chemin du train recopié à la place du chemin de la question)
    "appelants": "Which functions call `{nom}` (defined in `{chemin}`)?",
    "lecteurs": "Which functions read `{nom}` (defined in `{chemin}`)?",
    "paramètres": "What are the parameters of `{nom}` (defined in `{chemin}`)?",
}
DEUX_CALQUES = ("couvre", "verdicts")


def partage(chemin: str) -> str:
    """Le côté d'un fichier : « test », « dev » ou « train » (sha256 du chemin, dernier chiffre sur 10 : 0, 1, le reste)."""
    k = int(hashlib.sha256(chemin.encode()).hexdigest(), 16) % 10
    return "test" if k == 0 else "dev" if k == 1 else "train"


def verdicts_de_junit(chemin: Path = JUNIT) -> dict[str, str]:
    """« tests/test_dates.py::test_x » → « réussi » / « échoué » / « sauté » / « erreur », lus dans le junit de pytest."""
    sortie = {}
    for cas in ET.parse(chemin).getroot().iter("testcase"):
        fichier = cas.get("classname", "").replace(".", "/") + ".py"
        etat = "réussi"
        for enfant in cas:
            if enfant.tag in ("failure", "error", "skipped"):
                etat = {"failure": "échoué", "error": "erreur", "skipped": "sauté"}[enfant.tag]
        sortie[f"{fichier}::{cas.get('name')}"] = etat
    return sortie


def construire(chemin: Path = BASE) -> dict:
    """La base du code et des résultats (voir l'en-tête). Rend le résumé (aussi écrit en `.json` à côté)."""
    import takalaya
    from code_python.executeurs import Faits
    from reflexion.monde import DOSSIER as DOSSIER_REFLEXION, instantane, monde_du_poc
    t0 = time.time()
    sha, dossier = instantane(SHA)
    monde = monde_du_poc(takalaya, dossier, sha)
    m = monde.m
    faits = Faits(monde.t, NOM_DES_RESULTATS)
    v = m.open_version(faits.tache)
    compte, sans_noeud = Counter(), 0
    for nom, verdict in sorted(verdicts_de_junit().items()):
        fichier, _, fonction = nom.partition("::")
        test = None
        try:
            test = monde.repondeur.calque("poc/" + fichier, fonction.split("[")[0])
        except KeyError:
            sans_noeud += 1
        faits.ecrire(v, "résultat_de_test", test=test, nom_du_test=nom, verdict=verdict, exécuteur="pytest", version=0, empreinte=sha[:12])
        compte[verdict] += 1
    m.commit_version(v)
    m.fold_into(v)
    m.save(str(chemin))
    resume = {"instantané": sha, "ids": m.allocated(), "fichiers": len(monde.fichiers), "tests": dict(compte),
              "tests sans fonction dans la base": sans_noeud, "secondes": round(time.time() - t0, 1), "base": str(chemin),
              "dossier de la réflexion": str(DOSSIER_REFLEXION)}
    chemin.with_suffix(".json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    return resume


def charger(chemin: Path = BASE):
    """(base chargée, lecteur générique) ; la base est chargée (`load`) pour que `render_rules` écrive les lignes des faits."""
    import takalaya
    from intellect.requetes import Lecteur
    base = takalaya.Takalaya.load(str(chemin))
    return base, Lecteur(base, "poc", racines_muettes=RACINES_MUETTES)


def chemin_du_fichier(lec, n: int) -> str:
    """« poc/ingestion/dates.py » : les noms des calques au-dessus de n jusqu'au fichier compris, sans la racine muette."""
    noms = []
    for c in lec.b.calque_path(n):
        if lec.type_de(c) in ("fichier", "dossier") and lec.b.name(c):
            noms.append(lec.b.name(c))
    return "/".join(reversed(noms))


class Politique:
    """La politique écrite (ce que le modèle imite) sur une question à deux calques : les requêtes exécutées par le lecteur, la phrase par
    gabarit ; chaque `<r>` est le texte que le lecteur rend."""

    def __init__(self, lec) -> None:
        from intellect.requetes import Session
        self.lec = lec
        self.session = Session()
        self.appels: list[tuple[str, str]] = []

    def demander(self, requete: str):
        r = self.lec.executer(requete, self.session)
        self.appels.append((requete, r.texte))
        return r

    def texte(self, question: str, say: str) -> str:
        morceaux = [f"<user> {question} </user>"] + [f"<q> {q} </q> <r> {r} </r>" for q, r in self.appels] + [f"<say> {say} </say>"]
        return " ".join(morceaux)


def trajectoire(lec, q: dict) -> dict:
    """La trajectoire d'une question (voir l'en-tête) : {question, famille, texte, say, reponse, issue, appels, attendu}."""
    p = Politique(lec)
    fichier = p.demander(f"resolve {q['chemin']}").valeurs
    if not fichier:
        return {**q, "issue": "manque"}
    cible = p.demander(f"resolve {q['nom']} in {fichier[0].repere}").valeurs
    if not cible:
        return {**q, "issue": "manque"}
    fonction = cible[0]
    if q["famille"] in ("appelants", "lecteurs", "paramètres"):
        requete = {"appelants": f"callers {cible[0].repere}", "lecteurs": f"readers {cible[0].repere}",
                   "paramètres": f"follow {cible[0].repere} paramètre"}[q["famille"]]
        r = p.demander(requete)
        if not r.valeurs:
            return {**q, "issue": "manque"}
        noms = [v.texte.split()[-1] if q["famille"] == "paramètres" else nom_de_fonction(v) for v in r.valeurs]
        plus = int(m.group(1)) if (m := re.search(r"\(\+(\d+)\)$", r.texte)) else 0
        liste = noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " and " + noms[-1]
        debut = {"appelants": f"The functions that call {q['nom']}", "lecteurs": f"The functions that read {q['nom']}",
                 "paramètres": f"The parameters of {q['nom']}"}[q["famille"]]
        say = f"{debut}: {liste}" + (f", and {plus} more." if plus else ".")
        return {**q, "texte": p.texte(q["question"], say), "say": say, "reponse": noms, "appels": p.appels,
                "issue": "juste" if noms == q["attendu"] else "faux"}
    if q["famille"] == "couvre":
        lecteurs = p.demander(f"readers {cible[0].repere}").valeurs
        if len(lecteurs) != 1:
            return {**q, "issue": "manque"}
        fonction = lecteurs[0]
    tests = p.demander(f"callers {fonction.repere} in poc/tests").valeurs
    if not tests:
        return {**q, "issue": "manque"}
    lus = []
    for t in tests[:TESTS_MONTRES]:
        r = p.demander(f"facts {t.repere} in {NOM_DES_RESULTATS}")
        verdict = next((v for v in VERDICTS_ANGLAIS if f" : {v} (" in r.texte), None)
        lus.append((nom_de_fonction(t), verdict))
    nom_f = nom_de_fonction(fonction)
    dits = [f"{t} ({VERDICTS_ANGLAIS[v]})" if v else f"{t} (no result)" for t, v in lus]
    liste = dits[0] if len(dits) == 1 else ", ".join(dits[:-1]) + " and " + dits[-1]
    if q["famille"] == "couvre":
        say = f"{nom_f} reads {q['nom']}. It is covered by {liste}."
    else:
        say = f"The tests that call {nom_f}: {liste}."
    reponse = [(t, VERDICTS_ANGLAIS.get(v, "no result")) for t, v in lus]
    return {**q, "texte": p.texte(q["question"], say), "say": say, "reponse": reponse, "appels": p.appels,
            "issue": "juste" if reponse == [tuple(x) for x in q["attendu"]] else "faux"}


def rang_de(nom: str) -> int:
    """« paramètre#2 » → 2."""
    return int(nom.partition("#")[2] or 0)


def nom_de_fonction(v) -> str:
    """Le nom d'une fonction rendue : le dernier morceau de son chemin (« … › est_date » → « est_date »)."""
    return (v.chemin or "").split(" › ")[-1] or v.texte


def questions(lec) -> list[dict]:
    """Les questions des deux familles, avec leur corrigé calculé sur la base par les lectures directes (pas par la trajectoire) : les
    tests (3 premiers par id) et leurs verdicts lus dans les faits du calque des résultats."""
    b = lec.b
    resultats = lec.par_chemin(NOM_DES_RESULTATS)
    dossier_tests = lec.par_chemin("poc/tests")
    role_test = lec.roles["test"]
    role_verdict = lec.roles["verdict"]

    def verdict_de(t: int) -> str | None:
        for f in lec.faits_dans(t, resultats):
            x = b.part(f, role_verdict)
            if x is not None and b.part(f, role_test) == t:
                return b.name(x)
        return None

    def tests_de(f: int) -> list[tuple[str, str]]:
        tests = [t for t in lec.appelants(f) if dossier_tests in b.calque_path(t)]
        return [(b.name(t), VERDICTS_ANGLAIS.get(verdict_de(t), "no result")) for t in tests[:TESTS_MONTRES]]

    sortie = []
    fonctions_vues = set()
    from intellect.requetes import LISTE_MAX
    role_parametre = [r for nom, r in lec.roles.items() if nom.startswith("paramètre#")]
    for i in range(1, b.allocated()):
        # les familles à un calque : toute fonction du niveau d'un fichier de `poc/` (tests compris), toute variable du niveau d'un module
        type_1 = lec.type_de(i)
        if type_1 in ("fonction", "variable") and b.name(i) and "@" not in (b.name(i) or ""):
            chemin_1 = chemin_du_fichier(lec, i)
            fichier_1 = lec.par_chemin(chemin_1) if chemin_1.startswith("poc/") else None
            if fichier_1 is not None and b.resolve_name(b.name(i), fichier_1) == i and \
                    (type_1 == "variable" or b.calque_parent(i) == fichier_1):
                familles = []
                if type_1 == "fonction":
                    appelants = lec.appelants(i)
                    if appelants:
                        familles.append(("appelants", [b.name(x) for x in appelants[:LISTE_MAX]]))
                    params = sorted((rang_de(lec.nom_du_role(r)), c) for r, c, k in b.links_typed(i) if r in role_parametre and k > 0)
                    noms_p = [b.name(c) for _, c in params if b.name(c)]
                    if noms_p:
                        familles.append(("paramètres", noms_p))
                else:
                    lecteurs = lec.lecteurs(i)
                    if lecteurs:
                        familles.append(("lecteurs", [b.name(x) for x in lecteurs[:LISTE_MAX]]))
                for famille, attendu in familles:
                    sortie.append({"question": GABARITS[famille].format(nom=b.name(i), chemin=chemin_1), "famille": famille,
                                   "nom": b.name(i), "chemin": chemin_1, "fonction": b.name(i), "attendu": attendu,
                                   "partage": partage(chemin_1), "type": f"code:{famille}"})
        type_ = lec.type_de(i)
        if type_ not in ("fonction", "variable") or b.is_compound(i) and type_ == "fonction":
            continue
        chemin = chemin_du_fichier(lec, i)
        if not chemin.startswith("poc/") or chemin.startswith("poc/tests/"):
            continue
        nom = b.name(i)
        if not nom or "@" in nom:
            continue
        fichier = lec.par_chemin(chemin)
        if fichier is None or b.resolve_name(nom, fichier) != i:
            continue                     # le nom ne se résout pas depuis le fichier vers ce nœud : pas une question bien posée
        if type_ == "variable":
            lecteurs = lec.lecteurs(i)
            if len(lecteurs) != 1:
                continue
            attendu = tests_de(lecteurs[0])
            famille, f = "couvre", lecteurs[0]
        else:
            if i in fonctions_vues or b.calque_parent(i) != fichier:
                continue
            fonctions_vues.add(i)
            attendu = tests_de(i)
            famille, f = "verdicts", i
        if not attendu or all(v == "no result" for _, v in attendu):
            continue
        sortie.append({"question": GABARITS[famille].format(nom=nom, chemin=chemin), "famille": famille, "nom": nom, "chemin": chemin,
                       "fonction": b.name(f), "attendu": attendu, "partage": partage(chemin), "type": f"code:{famille}"})
    return sortie


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("commande", choices=["construire", "questions"])
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--sortie", type=Path, default=SORTIE)
    args = p.parse_args(argv)
    if args.commande == "construire":
        print(json.dumps(construire(args.base), indent=1, ensure_ascii=False))
        return
    t0 = time.time()
    _, lec = charger(args.base)
    qs = questions(lec)
    args.sortie.mkdir(parents=True, exist_ok=True)
    resume = {"questions": len(qs), "par famille": dict(Counter(q["famille"] for q in qs)), "par partage": {}, "issues": {}}
    for part in ("train", "dev", "test"):
        choisies = [q for q in qs if q["partage"] == part]
        resume["par partage"][part] = dict(Counter(q["famille"] for q in choisies))
        issues: Counter = Counter()
        with gzip.open(args.sortie / f"code.{part}.jsonl.gz", "wt", encoding="utf-8") as f:
            for q in choisies:
                tr = trajectoire(lec, q)
                issues[tr["issue"]] += 1
                f.write(json.dumps(tr, ensure_ascii=False) + "\n")
        resume["issues"][part] = dict(issues)
    resume["secondes"] = round(time.time() - t0, 1)
    (args.sortie / "code.resume.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
