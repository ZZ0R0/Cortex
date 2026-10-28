"""Les exécuteurs qui écrivent des faits (PLAN-AGENT §8.4 point 4, §11.5) : le résultat des tests et les types relevés par une trace
d'exécution, écrits comme faits dans la version de la tâche, avec leur provenance ; et les règles statiques simples du schéma.

À quoi ça sert : quand le modèle de Cortex modifie du code dans une version, il doit savoir ce que l'exécution en dit — « le test
`test_est_date_refuse_un_nom_au_prefixe_de_date` échoue sur cette version », « `x` était un `str` à l'appel `x.split()` ». Ces résultats ne
sont pas un texte `<r>` oublié après la réponse : ce sont des **faits** de takalaya, des composés rangés dans le calque de la tâche,
écrits dans la version (une écriture de la version : `rewind_version` les oublie avec le reste, `fold_into` les garde), avec ce qui les a
produits (l'exécuteur), sur quoi (le numéro de la version, et l'empreinte des textes rendus), relisibles au tour suivant.

**Le vocabulaire des faits** est un schéma en données, `schéma:exécution` (aucune ligne de Rust) :
- `tâche` (un calque racine : la tâche ou la conversation) ;
- `résultat_de_test{test: <la fonction de test>, nom_du_test: «tests/test_dates.py::test_x», verdict: «réussi»|«échoué»|«sauté»|«erreur»,
  exécuteur: «pytest», version: 3, empreinte: «9f2c…»}` ;
- `type_observé{site: <l'appel>, receveur: «builtins.str», appelé: «builtins.str.split», exécuteur: «trace», version, empreinte}` ;
- `type_déduit{site, receveur, exécuteur: «règles:schéma:python», règle: «littéral»}` (les règles statiques, `schema.TYPES_STATIQUES`).
Chaque type de fait a sa règle de rendu (takalaya D87) : `m.render_rules(fait)` écrit
`tests/test_dates.py::test_x : réussi (pytest, version 3)`.

**L'invalidation** : quand une version modifie une fonction, les types relevés sur ses sites d'appel ne valent plus (ils ont été
observés sur l'ancien code) : `invalider(fonction)` les retire dans la version (`version_retire`, takalaya D91) ; `rewind_version` les
rétablit. **Par dépendance** (§11.9) : `invalider_par_dependance({f})` retire aussi ceux des fonctions qui appellent `f`, de proche en
proche (le type de `x = f()` vient de `f`).

Lancement : `cd poc && ../.venv/bin/python -m code_python.executeurs` (écrit `data/code_python/v3/executeurs.json`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from code_python.analyseur import RACINE_POC, Projet
from code_python.modification import copier_poc
from code_python.schema import TYPES_STATIQUES
from code_python.vers_v3 import DOSSIER_V3, RepondeurV3, Traducteur, charger_takalaya_v3, construire

SCHEMA_EXECUTION = "schéma:exécution"
TYPES_DE_FAITS = {
    "résultat_de_test": "{nom_du_test} : {verdict} ({exécuteur}, version {version})",
    "type_observé": "{receveur} à l'appel {site} ({exécuteur}, version {version})",
    "type_déduit": "{receveur} à l'appel {site} ({exécuteur} : {règle})",
}
ROLES_DE_FAITS = ["test", "nom_du_test", "verdict", "exécuteur", "version", "empreinte", "site", "receveur", "appelé", "règle"]
VERDICTS = {"passed": "réussi", "failed": "échoué", "skipped": "sauté", "error": "erreur"}


class Faits:
    """Les faits d'exécution d'une tâche, écrits dans une version (le calque de la tâche, `schéma:exécution`).

    Exemple : `f = Faits(t, "tâche 1")` ; `v = t.m.open_version(None)` ; `f.ecrire(v, "type_observé", site=appel,
    receveur="builtins.str", …)` rend l'id du fait.
    """

    def __init__(self, t: Traducteur, nom_de_la_tache: str):
        self.t, self.m = t, t.m
        m = self.m
        self.schema = m.declare_schema(SCHEMA_EXECUTION)
        self.types = {nom: m.declare_type(self.schema, nom) for nom in ["tâche", *TYPES_DE_FAITS]}
        self.roles = {nom: m.declare_role(self.schema, nom) for nom in ROLES_DE_FAITS}
        rendu = m.vocabulary_id("rendu")
        for nom, gabarit in TYPES_DE_FAITS.items():
            if not m.rules_of(self.types[nom]):
                m.add_rule(self.types[nom], rendu, pour=m.intern(gabarit))
        self.tache = m.create_calque(None, self.types["tâche"], nom_de_la_tache)

    def valeur(self, x) -> int:
        if isinstance(x, int) and not isinstance(x, bool):
            return self.m.number(str(x))
        return self.m.intern(str(x))

    def ecrire(self, version_ouverte: int, sorte: str, /, **parties) -> int:
        """Un fait dans la version : un composé de tête `sorte` ancré dans le calque de la tâche ; une partie nœud (`site`, `test`) vise le
        nœud, une partie valeur une notion (un texte) ou un nombre (la version)."""
        roles = []
        for role, x in parties.items():
            if x is None:
                continue
            noeud = x if role in ("site", "test") else self.valeur(x)
            roles.append((self.roles[role], noeud))
        fait, _ = self.m.version_compound_in(version_ouverte, self.tache, self.types[sorte], roles, 1)
        return fait

    def lire(self, version: int, sorte: str | None = None) -> list[int]:
        """Les faits valides (compte > 0) de la tâche vus par la version, d'une sorte ou de toutes, par id."""
        type_ = self.types[sorte] if sorte else None
        return [f for f in self.m.version_calque_members(version, self.tache, type_) if (self.m.version_compound_count(version, f) or 0) > 0]

    def partie(self, fait: int, role: str, version: int | None = None):
        """La partie d'un fait, lue à travers la version (un fait écrit dans la version n'est pas dans la base)."""
        parties = self.m.version_parts(version, fait) if version is not None else self.m.parts(fait)
        return next((n for r, n in parties if r == self.roles[role]), None)

    def invalider(self, version: int, fonction: int, sorte: str = "type_observé") -> int:
        """Les faits de cette sorte dont le site est dans la fonction (son calque ou un calque qu'elle contient) ne valent plus dans la
        version ; rend leur nombre."""
        n = 0
        for fait in self.lire(version, sorte):
            site = self.partie(fait, "site", version)
            if site is not None and fonction in self.m.calque_path(site):
                self.m.version_retire(version, fait)
                n += 1
        return n


    def appelants(self, fonctions: set[int], profondeur_max: int = 50) -> dict[int, int]:
        """Les fonctions dont un appel vise, directement ou de proche en proche, une des fonctions données (le renvoi `appelle→` de
        l'analyseur) ; rend {fonction: distance} (0 pour les fonctions données, 1 pour leurs appelants directs…).

        Exemple : `lire` appelle `nettoyer`, `main` appelle `lire` : `appelants({nettoyer})` → {nettoyer: 0, lire: 1, main: 2}.
        """
        m, t = self.m, self.t
        appelle = t.role("appelle")
        distance = {f: 0 for f in fonctions}
        front = list(fonctions)
        while front:
            suivant = []
            for f in front:
                if distance[f] >= profondeur_max:
                    continue
                for appel in m.sources_in_family(f, t.stats, appelle):
                    englobante = next((c for c in m.calque_path(appel) if t.type_de(c) in ("fonction", "lambda")), None)
                    if englobante is not None and englobante not in distance:
                        distance[englobante] = distance[f] + 1
                        suivant.append(englobante)
            front = suivant
        return distance

    def invalider_par_dependance(self, version: int, fonctions: set[int], sorte: str = "type_observé") -> dict:
        """L'invalidation par dépendance (PLAN-AGENT §11.9) : un type relevé à un appel dans `g` peut dépendre d'une fonction que `g`
        appelle (`x = f()` puis `x.split()` : le type de `x` vient de `f`) ; quand la version change `f`, les faits des fonctions modifiées
        ET de leurs appelants, de proche en proche, sont retirés. Rend {retirés, par distance, fonctions touchées}.

        Exemple : la version change `nettoyer` ; le type relevé à `texte.split()` dans `lire` (qui appelle `nettoyer`) est retiré.
        """
        distance = self.appelants(fonctions)
        par_distance = Counter()
        for fait in self.lire(version, sorte):
            site = self.partie(fait, "site", version)
            if site is None:
                continue
            chemin = self.m.calque_path(site)
            touchees = [distance[c] for c in chemin if c in distance]
            if touchees:
                self.m.version_retire(version, fait)
                par_distance[min(touchees)] += 1
        return {"retirés": sum(par_distance.values()), "par distance": dict(sorted(par_distance.items())),
                "fonctions touchées": len(distance)}


def empreinte(textes: dict[str, str]) -> str:
    """L'empreinte des textes rendus d'une version (16 chiffres hexadécimaux) : ce sur quoi un exécuteur a tourné."""
    h = hashlib.sha256()
    for chemin in sorted(textes):
        h.update(chemin.encode())
        h.update(b"\0")
        h.update(textes[chemin].encode("utf-8"))
    return h.hexdigest()[:16]


# ═══════════════════════════════ l'instantané : une copie de poc/, sa base, ses tests ═══════════════════════════════

class Instantane:
    """Une copie de `poc/` (sans `data/`), son analyse, sa base V3 : la trace et les tests tournent sur exactement les octets que la base
    connaît (le dépôt change pendant que d'autres agents y travaillent)."""

    def __init__(self, tk, dossier: Path):
        self.dossier = dossier
        self.copie = copier_poc(dossier)
        config = {"racine": dossier, "dossier": "poc", "modules": "poc", "exclus": ["poc/data"]}
        debut = time.perf_counter()
        projet = Projet("cortex-poc", config).analyser()
        self.t, self.mesure = construire(tk, {"cortex-poc": projet.operations()})
        self.mesure["analyse et base (s)"] = round(time.perf_counter() - debut, 1)
        self.repondeur = RepondeurV3(self.t, "cortex-poc")
        self.fichiers = {chemin: self.repondeur.fichier_par_chemin(chemin) for chemin in projet.fichiers}

    def textes(self, version: int | None) -> dict[str, str]:
        """Le texte de chaque fichier tel que la version le voit."""
        return {chemin: self.t.m.render_source(fichier, version) for chemin, fichier in self.fichiers.items()}

    def lancer_pytest(self, version: int | None, cibles: list[str], trace: bool, delai: int = 1800) -> dict:
        """pytest dans une copie de la copie où chaque fichier est écrit tel que la version le voit ; rend les verdicts par test (junit), la
        trace (si demandée), la dernière ligne, la durée."""
        dossier = Path(tempfile.mkdtemp(prefix="executeur-", dir=self.dossier))
        try:
            copie = dossier / "poc"
            shutil.copytree(self.copie, copie)
            textes = self.textes(version) if version is not None else {}
            for chemin, texte in textes.items():
                (copie / chemin.removeprefix("poc/")).write_text(texte, encoding="utf-8")
            junit, sortie_trace = dossier / "junit.xml", dossier / "trace.json"
            options = ["-p", "code_python.traceur_types"] if trace else []
            env = {**os.environ, "TRACEUR_RACINE": str(copie), "TRACEUR_SORTIE": str(sortie_trace)}
            debut = time.perf_counter()
            processus = subprocess.run([str(RACINE_POC.parent / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                        *options, f"--junitxml={junit}", *cibles], cwd=copie, capture_output=True, text=True,
                                       timeout=delai, env=env)
            duree = time.perf_counter() - debut
            verdicts = {}
            if junit.exists():
                for cas in ET.parse(junit).getroot().iter("testcase"):
                    fichier = cas.get("file") or (cas.get("classname", "").replace(".", "/") + ".py")
                    nom = f"{fichier}::{cas.get('name')}"
                    etat = "passed"
                    for enfant in cas:
                        if enfant.tag in ("failure", "error", "skipped"):
                            etat = {"failure": "failed"}.get(enfant.tag, enfant.tag)
                    verdicts[nom] = etat
            appels = json.loads(sortie_trace.read_text()) if trace and sortie_trace.exists() else []
            lignes = processus.stdout.strip().splitlines()
            return {"verdicts": verdicts, "trace": appels, "copie": str(copie), "pytest": lignes[-1] if lignes else processus.stderr[-300:],
                    "secondes": round(duree, 1)}
        finally:
            shutil.rmtree(dossier, ignore_errors=True)


# ═══════════════════════════════ les exécuteurs ═══════════════════════════════

def executeur_tests(inst: Instantane, faits: Faits, version: int, cibles: list[str], resultat: dict | None = None) -> dict:
    """Les tests d'une version, écrits comme faits `résultat_de_test` (le test : la fonction de test dans la base, si elle s'y trouve)."""
    resultat = resultat or inst.lancer_pytest(version, cibles, trace=False)
    marque = empreinte(inst.textes(version))
    compte = Counter()
    for nom, etat in sorted(resultat["verdicts"].items()):
        chemin, _, fonction = nom.partition("::")
        test = None
        try:
            test = inst.repondeur.calque("poc/" + chemin.removeprefix("poc/"), fonction.split("[")[0])
        except KeyError:
            pass
        faits.ecrire(version, "résultat_de_test", test=test, nom_du_test=nom, verdict=VERDICTS.get(etat, etat), exécuteur="pytest",
                     version=version, empreinte=marque)
        compte[VERDICTS.get(etat, etat)] += 1
    return {"tests": dict(compte), "pytest": resultat["pytest"], "secondes": resultat["secondes"]}


def sites_d_appel(inst: Instantane) -> dict[tuple[str, int, int], int]:
    """Les appels de la base par (fichier, début, fin) en octets : la clé que la trace donne."""
    t = inst.t
    sites = {}
    for chemin, fichier in inst.fichiers.items():
        for noeud in t.noeuds_du_fichier[fichier]:
            if t.type_de(noeud) == "appel":
                e = t.m.span(noeud)
                if e is not None:
                    sites[(chemin, e[1], e[2])] = noeud
    return sites


def executeur_trace(inst: Instantane, faits: Faits, version: int, resultat: dict) -> dict:
    """Les types relevés par la trace des tests, écrits comme faits `type_observé` rattachés au site d'appel (appariement à l'étendue
    exacte : la position de l'instruction d'appel, en octets, est l'étendue du nœud `appel`)."""
    sites = sites_d_appel(inst)
    lignes_cache: dict[str, list[int]] = {}

    def debuts(chemin: str) -> list[int]:
        if chemin not in lignes_cache:
            octets = (inst.copie / chemin.removeprefix("poc/")).read_bytes()
            lignes_cache[chemin] = [0] + [i + 1 for i, o in enumerate(octets) if o == 10]
        return lignes_cache[chemin]

    marque = empreinte(inst.textes(version))
    copie = Path(resultat["copie"])
    compte = Counter()
    for cle, releve in resultat["trace"]:
        position = releve["position"]
        if not position or position[0] is None or position[2] is None:
            continue
        fichier_execute = Path(cle.split("|")[0])
        try:
            chemin = "poc/" + str(fichier_execute.relative_to(copie))
        except ValueError:
            continue
        if chemin not in inst.fichiers:
            continue
        l1, l2, c1, c2 = position
        d = debuts(chemin)
        site = sites.get((chemin, d[l1 - 1] + c1, d[l2 - 1] + c2))
        compte["sites exécutés"] += 1
        if site is None:
            continue
        compte["sites appariés"] += 1
        faits.ecrire(version, "type_observé", site=site, receveur=releve["receveur"] or "(fonction)", appelé=releve["appelé"],
                     exécuteur="trace", version=version, empreinte=marque)
    return dict(compte)


def type_statique(t: Traducteur, noeud: int, profondeur: int = 0) -> tuple[str, str] | None:
    """Le type de la valeur d'une expression par les règles statiques du schéma (`TYPES_STATIQUES`) : (type, règle) ou rien.

    Exemple : un littéral de sorte `str` → (« builtins.str », « littéral ») ; `noms` lié une seule fois par `noms = sorted(x)` →
    (« builtins.list », « variable ← natif sorted »).
    """
    if profondeur > 6:
        return None
    m, regles = t.m, TYPES_STATIQUES
    type_ = t.type_de(noeud)
    if type_ in regles["par_type"]:
        return regles["par_type"][type_], type_
    if type_ == "littéral":
        sorte = t.attribut(noeud, "sorte")
        return (regles["littéral_par_sorte"][sorte], "littéral") if sorte in regles["littéral_par_sorte"] else None
    if type_ == "compréhension":
        sorte = t.attribut(noeud, "sorte")
        return (regles["compréhension_par_sorte"][sorte], "compréhension") if sorte in regles["compréhension_par_sorte"] else None
    if type_ == "appel":
        fonction = m.part(noeud, t.role("fonction"))
        if fonction is not None and t.type_de(fonction) == "nom":
            for symbole, compte in m.links_in_family(fonction, t.stats, t.role("référence")):
                if compte > 0 and t.type_de(symbole) == "natif" and t.attribut(symbole, "nom") in regles["natifs_qui_rendent"]:
                    return regles["natifs_qui_rendent"][t.attribut(symbole, "nom")], f"natif {t.attribut(symbole, 'nom')}"
        if fonction is not None and t.type_de(fonction) == "attribut":
            objet = m.part(fonction, t.role("objet"))
            dessous = type_statique(t, objet, profondeur + 1) if objet is not None else None
            methode = t.attribut(fonction, "nom")
            if dessous is not None and methode in regles["méthodes_qui_rendent"].get(dessous[0], {}):
                return regles["méthodes_qui_rendent"][dessous[0]][methode], f"méthode {dessous[0]}.{methode}"
        return None
    if type_ == "nom":
        for symbole, compte in m.links_in_family(noeud, t.stats, t.role("référence")):
            if compte <= 0:
                continue
            sorte_du_symbole = t.type_de(symbole)
            if sorte_du_symbole == "paramètre":
                annotation = m.part(symbole, t.role("annotation"))
                if annotation is not None and t.type_de(annotation) == "accès_indicé":
                    annotation = m.part(annotation, t.role("objet"))
                nom = t.attribut(annotation, "nom") if annotation is not None and t.type_de(annotation) == "nom" else None
                if nom in regles["annotations"]:
                    return regles["annotations"][nom], "annotation du paramètre"
            elif sorte_du_symbole == "variable":
                ecritures = [o for o in m.sources_in_family(symbole, t.stats, t.role("référence"))
                             if t.attribut(o, "contexte") == "écriture"]
                if len(ecritures) == 1:
                    affectations = [c for c, _ in m.callers(ecritures[0], t.role("cible")) if t.type_de(c) == "affectation"]
                    if len(affectations) == 1:
                        valeur = m.part(affectations[0], t.role("valeur"))
                        dessous = type_statique(t, valeur, profondeur + 1) if valeur is not None else None
                        if dessous is not None:
                            return dessous[0], f"variable ← {dessous[1]}"
        return None
    return None


def executeur_regles(inst: Instantane, faits: Faits, version: int) -> dict[int, tuple[str, str]]:
    """Les règles statiques sur chaque appel non résolu de la forme `objet.méthode(…)` : le type du receveur, écrit comme fait
    `type_déduit` ; rend site → (type, règle)."""
    t = inst.t
    deduits = {}
    for (_, _, _), site in sorted(sites_d_appel(inst).items()):
        if t.attribut(site, "résolution") != "non_résolu":
            continue
        fonction = t.m.part(site, t.role("fonction"))
        if fonction is None or t.type_de(fonction) != "attribut":
            continue
        objet = t.m.part(fonction, t.role("objet"))
        trouve = type_statique(t, objet) if objet is not None else None
        if trouve is not None:
            deduits[site] = trouve
            faits.ecrire(version, "type_déduit", site=site, receveur=trouve[0], exécuteur="règles:schéma:python", règle=trouve[1])
    return deduits


# ═══════════════════════════════ les mesures ═══════════════════════════════

def mesurer(tk, temporaire: Path) -> dict:
    """La suite de tests de `poc/` tracée sur un instantané ; les faits écrits dans la version d'une tâche ; la part des appels non
    résolus typée par la trace, par les règles, par l'une des deux ; l'accord des deux ; l'invalidation par une modification d'`est_date` ;
    les tests de `test_dates.py` relancés sur la version modifiée ; `rewind_version`."""
    dossier = Path(tempfile.mkdtemp(prefix="executeurs-", dir=temporaire))
    try:
        inst = Instantane(tk, dossier)
        t, m = inst.t, inst.t.m
        faits = Faits(t, "tâche : les exécuteurs")
        v = m.open_version(None)
        bilan: dict = {"base": {k: inst.mesure[k] for k in ("analyse et base (s)", "ids_alloues")}}
        resultat = inst.lancer_pytest(v, ["tests"], trace=True)
        bilan["pytest tracé"] = {"ligne": resultat["pytest"], "secondes": resultat["secondes"]}
        bilan["exécuteur tests"] = executeur_tests(inst, faits, v, ["tests"], resultat)
        bilan["exécuteur trace"] = executeur_trace(inst, faits, v, resultat)
        deduits = executeur_regles(inst, faits, v)
        m.commit_version(v)
        # la part des appels non résolus typée par chaque exécuteur (code et tests séparés)
        observes = {}
        for fait in faits.lire(v, "type_observé"):
            receveur = m.name(faits.partie(fait, "receveur", v))
            observes[faits.partie(fait, "site", v)] = receveur
        part = Counter()
        accord = Counter()
        for (chemin, _, _), site in sites_d_appel(inst).items():
            if t.attribut(site, "résolution") != "non_résolu":
                continue
            fonction = m.part(site, t.role("fonction"))
            if fonction is None or t.type_de(fonction) != "attribut":
                continue
            cote = "tests" if chemin.startswith("poc/tests/") else "code"
            part[f"{cote} : appels non résolus « objet.méthode »"] += 1
            trace = observes.get(site) not in (None, "(fonction)")
            regle = site in deduits
            part[f"{cote} : typés par la trace"] += trace
            part[f"{cote} : typés par les règles"] += regle
            part[f"{cote} : typés par l'une ou l'autre"] += trace or regle
            if trace and regle:
                accord["les deux"] += 1
                accord["d'accord"] += observes[site] == deduits[site][0]
                if observes[site] != deduits[site][0] and len(accord) < 40:
                    accord[f"désaccord {deduits[site][0]} / {observes[site]}"] += 1
        bilan["part des appels non résolus typés"] = dict(part)
        bilan["accord trace / règles"] = dict(accord)
        bilan["faits écrits"] = {s: len(faits.lire(v, s)) for s in TYPES_DE_FAITS}
        exemple = next(iter(faits.lire(v, "résultat_de_test")), None)
        bilan["un fait relu"] = m.render_rules(exemple, v) if exemple else None
        exemple = next((f for f in faits.lire(v, "type_observé") if m.name(faits.partie(f, "receveur", v)) == "re.Pattern"), None)
        bilan["un type relu"] = m.render_rules(exemple, v) if exemple else None
        # l'invalidation : une modification d'est_date dans la même version retire les types relevés sur ses sites
        est_date = inst.repondeur.calque("poc/ingestion/dates.py", "est_date")
        avant = len(faits.lire(v, "type_observé"))
        sites_est_date = [f for f in faits.lire(v, "type_observé") if est_date in m.calque_path(faits.partie(f, "site", v))]
        from code_python.rendu_regles import Ecrivain
        ecrivain = Ecrivain(t, v)                       # le paramètre `strict: bool=False` ajouté à est_date (PLAN-AGENT §11.2, c)
        defaut = ecrivain.noeud(est_date, "littéral", [], {"texte": "False", "sorte": "bool"})
        parametre = ecrivain.noeud(est_date, "paramètre", [("nom", ecrivain.nom(est_date, "strict", "paramètre")), ("défaut", defaut)],
                                   {"nom": "strict", "sorte": "positionnel"})
        m.version_accumulate(v, est_date, t.role("paramètre#2"), parametre, 1)
        invalides = faits.invalider(v, est_date)
        bilan["invalidation"] = {"types relevés dans est_date": len(sites_est_date), "retirés par la modification": invalides,
                                 "types valides avant / après": [avant, len(faits.lire(v, "type_observé"))]}
        # par dépendance (§11.9) : les types relevés chez les appelants d'est_date, de proche en proche
        bilan["invalidation par dépendance"] = faits.invalider_par_dependance(v, {est_date})
        bilan["invalidation par dépendance"]["types valides après"] = len(faits.lire(v, "type_observé"))
        bilan["exécuteur tests sur la version modifiée"] = executeur_tests(inst, faits, v, ["tests/test_dates.py"])
        verdicts = [m.name(faits.partie(f, "version", v)) for f in faits.lire(v, "résultat_de_test")]
        bilan["provenance : faits par version"] = dict(Counter(verdicts))
        bilan["provenance : empreintes des résultats de test"] = dict(Counter(m.name(faits.partie(f, "empreinte", v))
                                                                              for f in faits.lire(v, "résultat_de_test")))
        bilan["la ligne modifiée"] = next(l for l in m.render_source(inst.fichiers["poc/ingestion/dates.py"], v).splitlines()
                                         if l.startswith("def est_date"))
        m.rewind_version(v)
        bilan["rewind_version"] = {"types valides": len(faits.lire(v, "type_observé")),
                                   "résultats de test": len(faits.lire(v, "résultat_de_test"))}
        m.fold_into(v)
        bilan["fold_into : faits dans la base"] = len([f for f in m.calque_members(faits.tache) if (m.compound_count(f) or 0) > 0])
        return bilan
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="les exécuteurs qui écrivent des faits (PLAN-AGENT §11.5)")
    parser.add_argument("--temporaire", type=Path, default=Path(tempfile.gettempdir()))
    arguments = parser.parse_args()
    bilan = mesurer(charger_takalaya_v3(), arguments.temporaire)
    DOSSIER_V3.mkdir(parents=True, exist_ok=True)
    (DOSSIER_V3 / "executeurs.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
